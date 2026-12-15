"""Extract the supplied heaven.scn, c03 camera, skeleton and UI captures."""
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from source_data import Bin, P, N, RAW, path, scn
from full_deform import matrix, sampleframes_to_world
from full_geometry import load_catalog, load_surface
import mesh_stream as stream

H = P/'intermediate/heaven'
B = P/'build'
SCENE = scn('heaven')
nodes = SCENE.nodes()
matrices = [q for q in load_catalog()['meshes'] if q['container']=='res://scenes/heaven.tscn']
sources = {}
states = []
groups = []
lines = ['#pragma once']

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def source(p):
    sources[p.relative_to(P.parent).as_posix()] = sha(p)
    return p

def clip(name):
    p = source(N/f'build/full_samples/c03_p{name}.json')
    d = json.loads(p.read_bytes())
    assert d['fps']==12 and d['container']=='res://scenes/heaven.tscn'
    states.append(dict(clip=d['clip'],frames=len(d['camera_frames']),duration=d['duration']))
    return d

def literal(a):
    if np.ndim(a)==0:
        return format(a,'.9g') if isinstance(a,(float,np.floating)) else str(a)
    return '{'+','.join(literal(x) for x in a)+'}'

def emit(name,a,kind='float'):
    a=np.asarray(a)
    assert np.isfinite(a).all()
    name+=''.join('[%d]'%i for i in a.shape)
    lines.append('static const '+kind+' '+name+'='+literal(a)+';')

def transform(x,m):
    return x@m[:3,:3].T+m[:3,3]

def node(i):
    return matrix(nodes[i]['props']['transform']['data'])

def frame_rows(m):
    return m[:3].ravel()

def pack_tracks():
    # Each native basis is a world-to-camera rotation already. Convert
    # the supplied position into the fourth column before interpolation.
    for k,name in [('01_a002','Pan'),('01_a001','Idle'),('01_a004','Fly')]:
        a=clip(k)
        def view(f):
            b=np.asarray(f['basis']).reshape(3,3)
            return np.c_[b,-b@f['position']].ravel()
        emit('heaven'+name,[view(f) for f in a['camera_frames']])
        lines.append('#define HEAVEN_'+name.upper()+'_TICKS %d'%round(a['duration']*60))
        assert all(f['fov']==65.5 for f in a['camera_frames'])
    channels={q['source_track']:q['values'] for q in a['property_channels']}
    assert a['mesh_paths']==['heaven1/door left','heaven1/door right']
    emit('heavenDoor',[[frame_rows(matrix(f[i]['world_transform'])) for f in a['mesh_frames'][:29]] for i in range(2)])
    emit('heavenGrade',np.column_stack([channels[2],*[np.array([c['data'][3] for c in channels[i]]) for i in (8,6)]]))
    fade=clip('01_a003')
    emit('heavenFade',[f['data'][3] for f in fade['property_channels'][0]['values']])
    fly=clip('02_a001')
    root=np.asarray([r['data'] for r in fly['property_channels'][0]['values']])
    emit('heavenFlock',root[:68]-root[0])
    return a

def add(role,xyz,uv,rgb,tex,divisor):
    assert np.abs(xyz).max()<31.999*divisor,(role,np.abs(xyz).max())
    assert np.max(abs(uv-np.floor(uv.mean(0))))<15
    stream.add(role,xyz/divisor,uv,rgb,tex)

def texture(im):
    stream.images.append(im)
    return len(stream.images)-1

def get_tex(i,size):
    file=source(Path(load_surface(matrices[i],0)['texture']['image_path']))
    im=Image.open(file).convert('RGBA').resize((size,size),Image.Resampling.LANCZOS)
    return im

def sky_material(i):
    a=np.asarray(get_tex(i,256 if i==2 else 64),dtype=float)
    # Saturation is the one from WorldEnvironment. The fog and remaining
    # low-frequency illumination are evaluated on vertices.
    rgb=a[:,:,:3]
    grey=rgb@[.2126,.7152,.0722]
    env=SCENE.internal[2]['props']
    a[:,:,:3]=grey[:,:,None]+(rgb-grey[:,:,None])*env['adjustment_saturation']
    return Image.fromarray(a.round().clip(0,255).astype('u1'))

def baked(xyz,norm):
    light=np.zeros(len(xyz))
    for i in range(94,99):
        lamp=nodes[i]['props']
        delta=(node(93)@node(i))[:3,3]-xyz
        d2=np.maximum(1,(delta**2).sum(1))
        ndl=abs((norm*delta).sum(1)/np.sqrt(d2))
        light+=lamp['light_energy']*ndl*np.maximum(0,1-(d2/lamp['omni_range']**2)**2)**2/d2
    return np.clip((.28+np.sqrt(light)*1.15)*255,0,255)[:,None]*np.ones((1,3))

def terrain(v):
    # Tessellate each of the two original flat planes solely for the
    # distance fog. Their scale extends well outside the gate's short range.
    z=np.linspace(-1,1,17)
    xx,zz=np.meshgrid(z,z)
    pos=np.c_[xx.ravel(),np.zeros(xx.size),zz.ravel()]
    assert np.max(abs(v['positions'][:,1]))<1e-4
    ii=np.arange(xx.size).reshape(xx.shape)[:-1,:-1].ravel()
    idx=(ii[:,None]+[0,1,17,17,1,18]).ravel()
    return pos,idx

def pack_meshes(white):
    rust=texture(sky_material(2))
    square=texture(get_tex(1,128))
    budgets={2:1,3:1,4:2,5:2,6:4,7:2,13:2,44:3,45:3}
    for i,m in enumerate(matrices):
        if i==0 or 17<=i<44: continue
        assert m['node_path']!='trig_door'
        v=load_surface(m,0,budgets.get(i,0))
        world=matrix(m['world_transform'])
        pos=v['positions'];uv=v['uvs']
        ix=v['triangles'].ravel()
        a=transform(pos,world)
        n=v['normals']@np.linalg.inv(world[:3,:3])
        n/=np.maximum(1e-6,np.linalg.norm(n,axis=1)[:,None])
        role,tex,divisor=0,rust,2
        rgb=baked(a,n)
        if i in (2,3):
            role=i
            a=pos
            divisor=1
        if i==1:
            role,tex=6,square
            rgb[:]=255
        if i in (15,16):
            role,tex,divisor=1,white,16
            pos,ix=terrain(v)
            a=transform(pos,world)
            uv=np.zeros((len(a),2))
            env=SCENE.internal[2]['props']
            fog=np.linalg.norm(a-np.array([3.47932,1.009,2.00394]),axis=1)
            rgb=(1-np.exp(-fog[:,None]*env['fog_density']))**.72*255*np.array(env['fog_light_color']['data'][:3])
        if i>=44:
            role,tex,divisor=4,white,8
            env=SCENE.internal[2]['props']
            fog=np.linalg.norm(a,axis=1)
            rgb=(1-np.exp(-fog[:,None]*env['fog_density']))**.72*255*np.array(env['fog_light_color']['data'][:3])
        groups.append(dict(path=m['node_path'],triangles=len(ix)//3,role=role,lod=budgets.get(i,0)))
        add(role,a[ix],uv[ix],rgb[ix],tex,divisor)

def pack_birds():
    wing=clip('03_a001')
    pos=[];uv=[];index=[]
    for i,lod in [(17,5),(18,6),(19,7)]:
        m=matrices[i]
        v=load_surface(m,0,lod)
        j=wing['mesh_paths'].index(m['node_path'])
        key=sampleframes_to_world(v['positions'],v['bones'],v['weights'],m,wing,j)
        index.append(v['triangles'].ravel()+sum(x.shape[1] for x in pos))
        pos.append(key)
        uv.append(v['uvs'])
    pos=np.concatenate(pos,axis=1)
    order=np.concatenate(index)
    # Every placed copy shares this skeleton and animation, so only one
    # deformed mesh is streamed. The nine instance offsets stay authored.
    offsets=[]
    for i in range(9):
        m=matrix(matrices[17+3*i]['world_transform'])
        ref=matrix(matrices[17]['world_transform'])
        np.testing.assert_allclose(m[:3,:3],ref[:3,:3],atol=1e-6)
        offsets.append(m[:3,3]-ref[:3,3])
    emit('heavenBirdOffset',offsets)
    emit('heavenBirdIndex',order,'unsigned short')
    emit('heavenBirdPos',np.rint(pos*1024).astype('<i2'),'short')
    tex=texture(sky_material(17))
    add(7,pos[0,order],np.concatenate(uv)[order],np.array([114,110,108]),tex,1)
    groups.append(dict(path=wing['player_path'],role=7,triangles=len(order)//3,copies=len(offsets)))

def read_ui():
    H.mkdir(parents=True,exist_ok=True)
    for i,key in ((21,'receipt'),(22,'title')):
        name=SCENE.ext[i]['path'].split('/')[-1]
        f=source(next((RAW/'.godot/imported').glob(name+'-*.fontdata')))
        shutil.copyfile(f,H/(key+'.fontdata'))
    tr=source(next((RAW/'multiplayer/mp_localization').glob('*multiplayer24.EN.translation')))
    shutil.copyfile(tr,H/'en.translation')
    script=(P/'fonts.gd').read_text().replace('["condensed","receipt","matrix","signature"]','["title","receipt"]')
    script=script.rsplit(' quit()',1)[0]+'''
 var lang=load("res://en.translation")
 var labels={}
 for key in ["DEAD","RETRY","EXIT"]:
  labels[key]=str(lang.get_message(key))
 var out=FileAccess.open("res://labels.json",FileAccess.WRITE)
 out.store_string(JSON.stringify(labels))
 out.close()
 quit()
'''
    (H/'project.godot').write_text('config_version=5\n[application]\nconfig/name="Heaven UI"\n')
    (H/'extract.gd').write_text(script)
    exe=next((N.parent/'vendor/godot4.1').glob('*_console.exe'))
    env=dict(os.environ,USERPROFILE=str(H),APPDATA=str(H),LOCALAPPDATA=str(H),TEMP=str(H),TMP=str(H))
    subprocess.run([exe,'--headless','--path',H,'--log-file',H/'log.txt','--script','res://extract.gd'],
                   env=env,creationflags=subprocess.CREATE_NO_WINDOW,timeout=24,check=True)
    return json.loads((H/'labels.json').read_bytes())

def font(name,size):
    buf=(H/(name+'.unpacked')).read_bytes()
    for signature in [b'OTTO',b'\0\1\0\0']:
        for m in re.finditer(signature,buf):
            if m.start()<500: continue
            n=struct.unpack_from('<I',buf,m.start()-4)[0]
            if 10000<n<=len(buf)-m.start():
                return ImageFont.truetype(io.BytesIO(buf[m.start():m.start()+n]),size)
    raise ValueError(name)

def pack_labels():
    lang=read_ui()
    source(RAW/'scripts/ButtonClass.gd')
    src=(RAW/'scripts/ButtonClass.gd').read_text()
    prefix,suffix=re.search(r'adding_cursor\): t.text = "(.*?)" \+ tr\(orig\) \+ "(.*?)"',src).groups()
    # JankPreventer clears the overlay label. ButtonClass replaces each
    # actual translated string on focus. The legacy TextureRect (#53) has
    # self_modulate.a==0, so only the authored label #52 is visible.
    assert nodes[53]['props']['self_modulate']['data'][3]==0
    labels=[]
    for role,i,hover in [(10,52,False),(11,54,False),(12,54,True),(13,57,False),(14,57,True)]:
        p=nodes[i]['props']
        text=lang.get(p['text']) or p['text']
        if hover:text=prefix+text+suffix
        size=p['theme_override_font_sizes/font_size']
        f=font('title' if i==52 else 'receipt',size)
        mask=Image.new('L',(960,540))
        ImageDraw.Draw(mask).text((480,p['offset_top']),text,font=f,anchor='ma',fill=255,
                                  stroke_width=p.get('theme_override_constants/outline_size',0))
        x,y,r,b=mask.getbbox()
        mask=mask.crop((x,y,r,b))
        # Keep text at its authored size and centre. Alpha is blended
        # independently of the environment brightness.
        w,h=(256,64) if i==52 else (128,32)
        im=Image.new('RGBA',(w,h),(0,0,0,0))
        cov=mask.resize((w,h),Image.Resampling.LANCZOS)
        im.putalpha(cov)
        tex=texture(im)
        uv=np.array([[0,0],[1,0],[1,1],[0,1]])[[0,1,2,0,2,3]]
        # Orthographic positions in vertical LCD pixels.
        screen=[x,y]+uv*[r-x,b-y]
        q=(screen-[480,270])*(240/540)
        xyz=np.c_[q[:,0],-q[:,1],np.zeros(6)]
        add(role,xyz,uv,np.array([255]*3),tex,8)
        labels.append(dict(role=role,node=i,text=text,rect=[x,y,r,b]))
    return labels

def build():
    for name in ('HeavenManager','DeathManager','PipelineManager'):
        source(RAW/f'scripts/{name}.gd')
    source(path('heaven'))
    emit('heavenCenter',node(72)[:3,3])
    pack_tracks()
    white=texture(Image.new('RGB',(8,8),'white'))
    pack_meshes(white)
    pack_birds()
    labels=pack_labels()
    stream.flush('heaven')
    (B/'heaven.h').write_text('\n'.join(lines)+'\n')
    data=P/'romfs/heaven.bin'
    meta=dict(sources=sources,clips=states,groups=groups,labels=labels,
              romfs_size=data.stat().st_size,romfs_sha256=sha(data),header_sha256=sha(B/'heaven.h'))
    (B/'heaven.json').write_text(json.dumps(meta,indent=2)+'\n')
    print(labels)

if __name__=='__main__':build()
