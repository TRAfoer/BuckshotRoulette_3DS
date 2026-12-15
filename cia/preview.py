"""Decode the packaged BNR and render its rigid tracks for an offline preview."""
from pathlib import Path
import os, struct, re, json, subprocess, wave
import numpy as np
import numba as nb
from pack import HERE,OUT,BUILD,ROOT,decompress,u,digest
from cwav import decode
W=HERE/'work/facing'
def check(prototype=False):
    if prototype:
        from pack import cbmd
        br=cbmd()
    else:
        b=(OUT/'game.cxi').read_bytes()
        ex=u(b,0x1a0)*512
        ent=next(i for i in range(ex,ex+160,16) if b[i:i+8]==b'banner\0\0')
        begin=ex+512+u(b,ent+8)
        br=b[begin:begin+u(b,ent+12)]
        assert br==(OUT/'banner.bnr').read_bytes()
    cut=u(br,132)
    rate,pcm=decode(br[cut:])
    assert rate==32000 and pcm.shape==(86400,2)
    with wave.open(str(W/'decoded.wav'),'wb') as f:
        f.setparams((2,2,rate,0,'NONE','not compressed'))
        f.writeframes(pcm.astype('<i2').tobytes())
    raw=decompress(br[u(br,8):cut])
    assert raw==(OUT/'banner.cgfx').read_bytes()
    ptr=lambda x:x+struct.unpack_from('<i',raw,x)[0]
    name=lambda x:raw[ptr(x):].split(b'\0',1)[0].decode()
    # Resolve the skeletal clip dictionary. Its scale tracks
    # carry float StepLinear64 keys, clamped at the final frame.
    a=raw.index(b'CANM')
    assert name(a+8)=='COMMON' and name(a+12)=='SkeletalAnimation'
    planned=json.loads((OUT/'animation.json').read_bytes())['tracks']
    assert set(planned)=={'Ember','Cut','Arc','Wound','Title','Orbit','Grip','Drift'}
    assert struct.unpack_from('<IfI',raw,a+16)==(0,300.,len(planned))
    table=ptr(a+28)
    curves={}
    for i in range(len(planned)):
        node=table+28+i*16
        n=name(node+8)
        bone=ptr(node+12)
        assert name(bone+4)==n and u(raw,bone+16)==5
        curves[n]={}
        for channel in range(9):
            off=bone+20+channel*4+(4 if channel>=6 else 0)
            if not u(raw,off):continue
            c=ptr(off)
            assert u(raw,c+16)==1
            d=ptr(c+20)
            assert u(raw,d+8)==196
            count=u(raw,d+12)
            tab=np.frombuffer(raw,'<f4',count*2,d+20).reshape((-1,2))
            assert np.all(np.diff(tab[:,0])>0)
            curves[n][channel]=np.interp(np.arange(301),*tab.T)
    assert set(curves)==set(planned)
    for n,track in curves.items():
        assert set(track)=={0,1,2} and set(planned[n])=={'scale'},n
        times,v=zip(*planned[n]['scale'])
        assert np.allclose(track[0],np.interp(np.arange(301),times,v),atol=.001),n
        assert np.array_equal(track[0],track[1]) and np.array_equal(track[1],track[2]),n
    windows={'Ember':(0,90),'Cut':(90,96),'Arc':(96,99),'Wound':(99,301)}
    for n in ('Orbit','Grip','Drift'):windows[n]=(96,301)
    windows['Title']=(102,301)
    for n,(start,end) in windows.items():
        for axis in [0,1,2]:
            assert np.array_equal(np.flatnonzero(curves[n][axis]>.1),np.arange(start,end)),n
        assert all(np.ptp(values[225:])<.0001 for values in curves[n].values())
    # Unswizzle the actual packed PICA RGBA4 tiles, respecting row direction.
    textures={}
    for m in re.finditer(b'\x11\x00\x00\x20TXOB',raw):
        j=m.start()
        tex=name(j+12)
        assert u(raw,j+52)==4
        px=ptr(j+56)
        h,w,size=struct.unpack_from('<III',raw,px)
        start=ptr(px+12)
        assert start%128==0 and size==w*h*2
        y,x=np.indices((h,w))
        def bits(k):return (k&1)|((k&2)<<1)|((k&4)<<2)
        loc=(y//8*w//8+x//8)*64+bits(x)+2*bits(y)
        packed=np.frombuffer(raw,'<u2',w*h,start)[loc]
        textures[tex]=np.ascontiguousarray((((packed[...,None]>>[12,8,4,0])&15)*17).astype('u1')[::-1])
    assert set(textures)=={'Ember','Cut','Arc','Wound','Shells','Grip','Title'}
    doc=json.loads((W/'scene.gltf').read_text())
    buf=(W/'scene.bin').read_bytes()
    def array(key):
        a=doc['accessors'][key];view=doc['bufferViews'][a['bufferView']]
        i=view['byteOffset'];s=buf[i:i+view['byteLength']]
        assert raw.index(s,raw.index(b'IMAG'))%128==0
        return np.frombuffer(s,'<f4' if a['componentType']==5126 else '<u2').reshape((a['count'],-1))
    scene=[]
    for m in doc['meshes']:
        n=m['name'];prim=m['primitives'][0]
        p=array(prim['attributes']['POSITION']);uv=array(prim['attributes']['TEXCOORD_0'])
        ids=array(prim['indices']).reshape(-1,3)
        assert ids.max()<len(p)
        mat=doc['materials'][prim['material']]
        k=mat['pbrMetallicRoughness']['baseColorTexture']['index']
        texture=doc['images'][doc['textures'][k]['source']]['name']
        scene.append((n,p,uv,ids,textures[texture],mat['alphaMode']=='MASK'))
    return scene,curves

@nb.njit
def draw(rgb,zbuf,points,uv,ids,tex,mask,light):
    h,w=rgb.shape[:2]
    for a,b,c in ids:
        x1,y1,q1=points[a]
        x2,y2,q2=points[b]
        x3,y3,q3=points[c]
        d=(y2-y3)*(x1-x3)+(x3-x2)*(y1-y3)
        if d>=-.00000001:continue
        for y in range(max(0,int(min(y1,y2,y3))),min(h,int(max(y1,y2,y3))+1)):
            for x in range(max(0,int(min(x1,x2,x3))),min(w,int(max(x1,x2,x3))+1)):
                u=((y2-y3)*(x+.5-x3)+(x3-x2)*(y+.5-y3))/d
                v=((y3-y1)*(x+.5-x3)+(x1-x3)*(y+.5-y3))/d
                t=1-u-v
                if min(u,v,t)<-1e-7:continue
                depth=q1*u+q2*v+q3*t
                if zbuf[y,x]>=depth:continue
                sx=((uv[a,0]*u*q1+uv[b,0]*v*q2+uv[c,0]*t*q3)/depth)*tex.shape[1]-.5
                sy=((uv[a,1]*u*q1+uv[b,1]*v*q2+uv[c,1]*t*q3)/depth)*tex.shape[0]-.5
                sx=max(0.,min(sx,tex.shape[1]-1.001))
                sy=max(0.,min(sy,tex.shape[0]-1.001))
                j,k=int(sx),int(sy)
                du,dv=sx-j,sy-k
                for ch in range(3,-1,-1):
                    pixel=(tex[k,j,ch]*(1-du)+tex[k,j+1,ch]*du)*(1-dv)+(tex[k+1,j,ch]*(1-du)+tex[k+1,j+1,ch]*du)*dv
                    if ch==3:
                        if mask and pixel<128:break
                        zbuf[y,x]=depth
                    else:rgb[y,x,ch]=min(255,round(pixel*light))

def render(scene,tracks,t,background=(234,234,234),alpha=False,eye=0.):
    rgb=np.full((240,400,3),background,np.uint8)
    zbuf=np.zeros(rgb.shape[:2])
    for n,points,uv,tri,tex,mask in scene:
        track=tracks[n];scale=track[0][t]
        positions=points.astype(float)*scale
        x,y,z=positions.T
        q=1/(44.786-z)
        # Off-axis test cameras converge at the title plane. HOME controls
        # the physical separation. The two offline views test occlusion.
        xy=np.column_stack([200+(q*(x-eye)+eye/(44.786-6))*447.8461,120-q*(y-1)*447.8461,q])
        draw(rgb,zbuf,xy,uv,tri,tex,mask,1)
    if alpha:return np.dstack([rgb,(zbuf>0).astype('u1')*255])
    return rgb

def icon():
    from PIL import Image
    scene,tracks=check(prototype=True)
    # The small launcher icon stays identical across the banner change.
    saved=ROOT/'work/r27-baseline/cia/work/facing/icon.png'
    with Image.open(saved) as tile:assert tile.size==(48,48)
    (W/'icon.png').write_bytes(saved.read_bytes())

def main():
    scene,tracks=check()
    out=BUILD/'R35_HOME_preview.mp4'
    command=['ffmpeg.exe','-y','-v','error','-f','rawvideo','-pix_fmt','rgb24','-s','400x240','-r','60','-i','-',
             '-i',str(W/'decoded.wav'),'-vf','scale=1200:720:flags=neighbor','-af','apad','-shortest','-c:a','aac','-b:a','192k',
             '-c:v','libx264','-crf','13','-pix_fmt','yuv420p','-movflags','faststart',str(out)]
    with subprocess.Popen(command,stdin=subprocess.PIPE) as proc:
        for tick in range(322):
            if tick<=300:frame=render(scene,tracks,tick,(16,13,15))
            proc.stdin.write(frame.tobytes())
            if tick in (0,48,83,89,90,91,95,96,97,98,99,101,125,180,300):
                subprocess.run(['ffmpeg.exe','-loglevel','error','-y','-f','rawvideo','-pix_fmt','rgb24','-s','400x240',
                   '-i','-','-frames:v','1',str(W/f'{tick}.png')],input=frame.tobytes(),check=True)
        proc.stdin.close();proc.wait()
    assert proc.returncode==0
    # Export the native transparent frame plus a contrast check. The two
    # backgrounds are only for viewing, never encoded into a HOME layer.
    def png(path,buffer):
        h,w,ch=buffer.shape
        subprocess.run(['ffmpeg.exe','-loglevel','error','-y','-f','rawvideo','-pix_fmt','rgba' if ch==4 else 'rgb24',
            '-s',f'{w}x{h}','-i','-','-frames:v','1',str(path)],input=buffer.tobytes(),check=True)
    final=render(scene,tracks,300,[0,0,0],True)
    png(BUILD/'R35_HOME.png',final)
    png(BUILD/'R35_themes.png',np.hstack([render(scene,tracks,300,c) for c in ([241,241,241],[23,20,21])]))
    png(BUILD/'R35_eyes.png',np.hstack([render(scene,tracks,300,(20,17,18),eye=e) for e in (-.45,.45)]))
    print('Preview',out.name,digest(out.read_bytes()))
if __name__=='__main__':main()
