"""Project the moving roadside through the original car and bake light_backdrop."""
import json, hashlib, re
import numpy as np
from PIL import Image
from source_data import P, N, scn, path
from street import read_vehicle, RIG, SCRIPT, CAR, owners, build_tree, visibility
from full_geometry import find_mesh, load_surface
from mesh_stream import tiled

SOURCE=N/'build/full_samples/c01_p49_a001.json'
OUTPUT=P/'build/backdrop_keys.h'
def matrix(v):
    a=np.eye(4)
    a[:3,:3]=np.reshape(v[:9],(3,3))
    a[:3,3]=v[9:]
    return a

def source_tracks():
    scene=scn('main')
    nodes=scene.nodes()
    player=nodes[1448]['props']
    library=scene.internal[player['libraries']['']['SubResource']]['props']['_data']
    track=scene.internal[library['loop exterior']['SubResource']]['props']
    script=SCRIPT.read_text(encoding='utf8')
    assert 'animator_backdrop.play("loop exterior")' in script
    grade=[float(re.search('adjustment_'+k+r' = ([\d.]+)',script)[1])
           for k in ('brightness','contrast','saturation')]
    assert track['tracks/0/path']['NodePath']=='vehicle backdrop/Bone'
    assert track['tracks/0/type']=='position_3d' and track['loop_mode']==track['tracks/0/interp']==1
    native=json.loads(SOURCE.read_bytes())
    assert native['mesh_paths']==[n['path'] for n in nodes[1445:1448]]
    parent=matrix(nodes[1442]['props']['transform']['data'])@matrix(nodes[1443]['props']['transform']['data'])
    raw=np.reshape(track['tracks/0/keys']['data'],(3,5))
    assert (raw[:,1]==1).all() and (raw[:,3:]==0).all()
    seconds=raw[:,0]/player['speed_scale']
    shift=raw[:,2]*parent[0,0]
    assert abs(seconds[-1]-native['duration'])<1e-6
    measured=np.array([[m['world_transform'][9] for m in f] for f in native['mesh_frames']])
    error=np.abs(measured-measured[0]-np.interp(native['times_seconds'],seconds,shift)[:,None])
    assert np.array_equal(measured[-1],measured[0]) and error[:-1].max()<.0001
    lamp=nodes[1479]['props']
    assert lamp['shadow_enabled'] and lamp['light_cull_mask']&8
    center=(matrix(nodes[1449]['props']['transform']['data'])@matrix(lamp['transform']['data']))[:3,3]
    info=dict(nodes=native['mesh_paths'],clip=track['resource_name'],duration=track['length'],
              speed=player['speed_scale'],period=seconds[-1],seconds=seconds.tolist(),shift=shift.tolist(),
              sample_error=float(error[:-1].max()),light=nodes[1479]['path'],position=center.tolist(),
              rgb=lamp['light_color']['data'][:3],energy=lamp['light_energy'],radius=lamp['omni_range'],
              bias=lamp['shadow_bias'],attenuation=lamp.get('omni_attenuation',1.),grade=grade)
    return nodes,info

def exterior(nodes):
    vertices,faces,casters=[],[],[]
    atlas=Image.new('RGB',(128,64))
    for i in (1445,1446,1447):
        assert nodes[i]['props']['layers']==8
        obj=find_mesh('res://scenes/main.tscn',nodes[i]['path'])
        m=matrix(obj['world_transform'])
        for lod in (0,3):
            surface=load_surface(obj,0,lod)
            pos=surface['positions']@m[:3,:3].T+m[:3,3]
            if not lod:
                casters.append(pos[surface['triangles']])
        normal=surface['normals']@np.linalg.inv(m[:3,:3])
        normal/=np.maximum(1e-8,np.linalg.norm(normal,axis=1,keepdims=True))
        uv=surface['uvs'].copy()
        image=Image.open(surface['texture']['image_path']).convert('RGB')
        if i!=1447:
            image=image.transpose(Image.Transpose.TRANSPOSE)
            uv=uv[:,::-1]
        atlas.paste(image.resize((128,32),Image.Resampling.LANCZOS),(0,32 if i==1447 else 0))
        uv=np.clip(uv,[.5/128,.5/32],[1-.5/128,1-.5/32])
        uv[:,1]=1-(uv[:,1]+int(i==1447))*.5
        faces.append(surface['triangles'].astype(int)+sum(map(len,vertices)))
        vertices.append(np.column_stack([pos,normal,uv]))
    return np.vstack(vertices),np.vstack(faces),np.vstack(casters),atlas

def window(vertices,faces,info):
    # Visibility is baked as a union of faces. Car depth remains authoritative
    # at runtime, even when camera and scenery loops drift relative to each other.
    car,origin=read_vehicle()
    cameras=json.loads(RIG.read_bytes())['camera_frames']
    xyz=vertices[faces,:3]
    lo=xyz[:,:,0].min(1)
    hi=xyz[:,:,0].max(1)
    keep=np.zeros(len(faces),bool)
    for k in (0,180,300):
        cam=cameras[k]
        axis=np.reshape(cam['basis'],(3,3))
        axis[2]*=-1
        body=(car[:,:3]/1024+origin-cam['position'])@axis.T
        for offset in np.linspace(0,info['shift'][-1],240):
            # The left edge of the window is at x=-166.02. The emitter
            # bounds the other side. Include the whole triangle at each edge.
            valid=(hi+offset>=-167)&(lo+offset<=-145)
            strip=(xyz[valid].reshape(-1,3)+[offset,0,0]-cam['position'])@axis.T
            ids=owners(np.vstack([body,strip]).reshape(-1,3,3),cam['near'],120/np.tan(np.pi/6))
            keep[valid]|=ids[len(body)//3:]
    used,idx=np.unique(faces[keep],return_inverse=True)
    order=vertices[used,0].argsort(kind='stable')
    v=vertices[used[order]]
    ids=order.argsort()[idx].reshape(-1,3)
    return v,ids[v[ids,0].mean(1).argsort(kind='stable')]

def illuminate(v,casters,info):
    # Each vertex passes a stationary layer-8 light. A response curve indexed
    # by lateral distance replaces per-frame point lighting and shadow rays.
    center=np.array(info['position'])
    lights=np.zeros((len(v),33,3))+center
    lights[:,:,0]=v[:,0:1]-np.arange(-16,17)
    direction=lights-v[:,None,:3]
    d=np.linalg.norm(direction,axis=2)
    n=v[:,3:6].copy()
    n[n[:,2]<0]*=-1
    incidence=np.maximum(0,(direction*n[:,None,:]).sum(2)/d)
    strength=incidence*np.maximum(0,1-(d/info['radius'])**4)**2/d**info['attenuation']
    # The source uses normalized light units. Its point light conversion
    # already compensates the Lambertian 1/pi response.
    strength*=info['energy']
    # Move the lamp relative to the undeformed mesh for the shadow tests.
    tree=build_tree(casters)
    xyz=np.ascontiguousarray(v[:,:3])
    for j in range(len(v)):
        visibility(*tree,xyz[j:j+1],lights[j],strength[j:j+1],info['bias'])
    # Original environment adjustment, evaluated at mid-grey albedo. PICA
    # multiplies this tint by the mesh's own albedo texture with TEV scale 4.
    light=np.power((np.array(info['rgb'])+.055)/1.055,2.4)
    linear=strength[:,:,None]*light*np.power((.5+.055)/1.055,2.4)
    srgb=np.where(linear<.0031308,12.92*linear,1.055*np.power(linear,1/2.4)-.055)
    brightness,contrast,saturation=info['grade']
    rgb=(srgb*brightness-.5)*contrast+.5
    rgb=rgb*saturation+rgb.mean(axis=2,keepdims=True)*(1-saturation)
    # Match the mean lit guard colour of car_0_0_lit at the source camera.
    # Compare only window pixels above the first 3DS grading threshold.
    info['texel_gain']=(np.array([92.8055,66.3983,41.7632])/
                        np.array([122.7214,92.4385,66.5027])).tolist()
    tint=np.clip(np.rint(rgb*127.5*info['texel_gain']),0,255).astype('u1')
    curves,index=np.unique(tint,axis=0,return_inverse=True)
    return curves,index.ravel()

def spans(v,ids,info):
    x=v[ids,0]
    lo,hi=x.min(1),x.max(1)
    rows=[]
    for shift in range(int(info['shift'][-1])+1):
        valid=np.flatnonzero((hi+shift+1>=-167)&(lo+shift<=-145))
        start,stop=valid[0],valid[-1]+1
        group=ids[start:stop]
        a,b=group.min(),group.max()+1
        assert v[a,0]+shift-info['position'][0]>-31 and v[b-1,0]+shift+1-info['position'][0]<31
        rows.append([a,b-a,start*3,(stop-start)*3])
    return np.array(rows)

def emit():
    nodes,info=source_tracks()
    vertices,faces,casters,atlas=exterior(nodes)
    v,ids=window(vertices,faces,info)
    curves,indices=illuminate(v,casters,info)
    ranges=spans(v,ids,info)
    maxv=(int(ranges[:,1].max())+1)&~1
    maxi=(int(ranges[:,3].max())+15)&~15
    size=maxv*16+maxi*2+128*64*2
    print('backdrop',len(v),'vertices',len(ids),'faces',len(curves),'light curves',maxv,maxi,size,flush=True)
    assert len(ids)*3<65536 and len(curves)<65536 and size<=40*1024
    xyz=(v[:,:3]-info['position'])*[128,1024,1024]
    assert np.abs(xyz).max()<32767
    packed=np.rint(np.column_stack([xyz,v[:,6:]*2048,indices])).astype(int)
    def lit(x):return json.dumps(np.asarray(x).tolist(),separators=(',',':')).replace('[','{').replace(']','}')
    def rows(x):return ',\n'.join(map(lit,x))
    # Use a fractional loop rather than snapping the 384.6157 ticks to 385.
    step=round(2**32/(info['period']*60))
    start=info['seconds'][1]/info['period']
    tex=np.frombuffer(tiled(atlas),'<u2',offset=4)
    OUTPUT.write_text('\n'.join([
        '#pragma once',
        f'enum {{ BACKDROP_VERTICES={maxv}, BACKDROP_INDICES={maxi}, BACKDROP_LINEAR_BYTES={size} }};',
        f'static const unsigned backdropStep={step}u;',
        f'static const float backdropBend={start:.10g}f;',
        'static const float backdropTravel[3]='+lit(info['shift'])+';',
        'static const float backdropLamp[3]='+lit(info['position'])+';',
        'static const unsigned short backdropTexture[]={\n'+rows(tex.reshape(-1,128)).replace('{','').replace('}','')+'};',
        'static const struct BackdropPoint { short x,y,z,u,v; unsigned short curve; } backdropMesh[]={\n'+rows(packed)+'};',
        'static const unsigned short backdropFaces[]={\n'+rows(ids).replace('{','').replace('}','')+'};',
        'static const unsigned short backdropRanges[][4]={\n'+rows(ranges)+'};',
        'static const unsigned char backdropTint[][33][3]={\n'+rows(curves)+'};','']))
    sources={str(p.relative_to(P.parent).as_posix()):hashlib.sha256(p.read_bytes()).hexdigest()
             for p in (path('main'),SOURCE,RIG,SCRIPT,CAR,OUTPUT)}
    report=dict(source=info,original_faces=len(faces),retained=len(ids),peak_triangles=int(ranges[:,3].max()//3),
                vertices=len(v),linear_bytes=size,curves=len(curves),inputs=sources)
    (P/'build/backdrop.json').write_text(json.dumps(report,indent=2)+'\n')

if __name__=='__main__':emit()
