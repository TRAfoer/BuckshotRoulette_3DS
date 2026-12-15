"""Compare the shipped PICA inputs with the user's native floor-view scene."""
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile

import numpy as np
from PIL import Image

P=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(P))
import rescue as r
from full_geometry import find_mesh,load_surface

HOST=r'''
#include <stdint.h>
#include <string.h>
#include <stdio.h>
typedef struct {int16_t pos[4],uv[2];uint8_t color[4];} Vertex;
#include "rescue.h"
int main(int argc,char **argv){
 if(argc!=3)return 1;
 FILE *in=fopen(argv[1],"rb"),*out=fopen(argv[2],"wb");
 static Vertex mesh[RESCUE_VERTS];
 if(!in||!out||fseek(in,16+512*256*2+64*64*4,SEEK_SET)||
    fread(mesh,sizeof mesh,1,in)!=1)return 2;
 fclose(in);
 unsigned sizes[]={RESCUE_VERTS,RESCUE_INDICES,RESCUE_KEYS,RESCUE_UV,
                  RESCUE_W,RESCUE_S,RESCUE_AMBIENT,RESCUE_LINEAR};
 fwrite(sizes,sizeof sizes,1,out);
 fwrite(rescueRange,sizeof rescueRange,1,out);
 fwrite(rescueRigid,sizeof rescueRigid,1,out);
 for(unsigned t=0;t<RESCUE_KEYS+2;t++){
  rescuePose(mesh,t==RESCUE_KEYS?632:t>RESCUE_KEYS?0:t);
  fwrite(mesh,sizeof mesh,1,out);
 }
 return fclose(out);
}
'''

def read_host():
    with tempfile.TemporaryDirectory(dir=r.WORK,prefix='pose_') as temp:
        folder=Path(temp)
        source=folder/'pose.c'
        source.write_text(HOST)
        exe=folder/'pose.exe'
        out=folder/'pose.dat'
        env=dict(os.environ,TMP=temp,TEMP=temp,TMPDIR=temp)
        subprocess.run(['gcc','-std=c11','-O2','-Wall','-Wextra','-Werror',
                        '-I'+str(P),source,'-o',exe],cwd=folder,env=env,check=True)
        subprocess.run([exe,r.FILE,out],cwd=folder,env=env,check=True)
        with out.open('rb') as f:
            sizes=struct.unpack('<8I',f.read(32))
            ranges=np.fromfile(f,'<u2',8).reshape(4,2)
            rigid=np.fromfile(f,'<f4',sizes[2]*24).reshape(-1,2,3,4)
            frames=np.fromfile(f,'<i2').reshape(sizes[2]+2,sizes[0],8)
        assert np.array_equal(frames[-2],frames[-3]) and np.array_equal(frames[-1],frames[0])
        assert np.all(frames[:,:,3:]==frames[0,:,3:])
    return sizes,ranges,rigid,frames[:-2]

def texture(f,w,h):
    codes=np.fromfile(f,'<u2',w*h)
    y,x=np.indices((h,w))
    offset=(y//8*(w//8)+x//8)*64
    for b in range(3):
        offset|=((x>>b)&1)<<(b*2)
        offset|=((y>>b)&1)<<(b*2+1)
    raw=codes[offset].astype('i')
    rgba=np.full((h,w,4),255,'u1')
    for c,(bits,mask) in enumerate([(11,31),(5,63),(0,31)]):
        rgba[:,:,c]=np.rint(((raw>>bits)&mask)*255./mask)
    return rgba

def load():
    report=json.loads(r.REPORT.read_bytes())
    assert report['sha256']==r.digest(r.FILE) and report['header']==r.digest(r.HEADER)
    assert report['reference'][r.SAMPLE.name]==r.digest(r.SAMPLE)
    for n,h in report['captures'].items():assert r.digest(r.WORK/n)==h
    sizes,ranges,rigid,frames=read_host()
    n,k,t,uv,w,s,ambient,linear=sizes
    assert sizes[2:7]==(209,8192,131072,1024,22)
    assert linear==report['linear'] and linear<400*1024
    assert np.array_equal(ranges,report['ranges'])
    with r.FILE.open('rb') as f:
        assert struct.unpack('<4s3I',f.read(16))==(b'RSC1',n,k,t)
        textures=[texture(f,512,256),texture(f,64,64),texture(f,64,64)]
        assert f.read(16*n)==frames[0].tobytes()
        indices=np.fromfile(f,'<u2',k)
        assert not f.read() and indices.max()<n
    draws=[]
    for j,(start,count) in enumerate(ranges):
        assert start%2==count%3==0 and int(start)+int(count)<=k
        ix=indices[start:start+count].reshape(-1,3)
        lo,hi=int(ix.min()),int(ix.max())+1
        vertices=frames[:,lo:hi]
        xyz=vertices[:,:,:3]/(uv if j==3 else s)
        if j<2:
            xyz=xyz@rigid[:,j,:,:3].transpose(0,2,1)+rigid[:,j,:,3][:,None]
        colors=vertices[0].view('u1')[:,12:15]
        draws.append((xyz,vertices[0,:,4:6]/uv,colors,ix-lo,textures[[1,1,2,0][j]]))
    return report,draws,frames[0,lo:hi,3]/w

def native_corners(sample,slot):
    mesh=find_mesh('res://scenes/main.tscn',sample['mesh_paths'][slot])
    surf=load_surface(mesh,0,0)
    x=np.column_stack([surf['positions'],np.ones(len(surf['positions']))])
    if slot!=2:
        transforms=r.mx([row[slot]['world_transform'] for row in sample['mesh_frames']])
        xyz=x@transforms.transpose(0,2,1)
    else:
        bind=mesh['skin']['binds']
        weights=surf['weights']/surf['weights'].sum(axis=1)[:,None]
        invbind=r.mx([b['pose'] for b in bind])
        skeleton=sample['skeleton_frames']
        worlds=r.mx([frame['skeleton_world_transform'] for frame, in skeleton])
        joints=r.mx([frame['bone_global_poses'] for frame, in skeleton])
        matrices=joints[:,[b['resolved_bone'] for b in bind]]@invbind
        skin=np.einsum('fbkij,bk->fbij',matrices[:,surf['bones']],weights)
        xyz=np.einsum('fbij,bj->fbi',worlds[:,None]@skin,x)
    view=np.linalg.inv(r.mx(json.loads((r.WORK/'poses.json').read_bytes())['camera']))
    return (xyz@view.T)[:,surf['triangles'],:3]

def compare_geometry(draws):
    sample=json.loads(r.SAMPLE.read_bytes())
    ticks=np.rint(np.array(sample['source_times_seconds'])*60).astype(int)
    assert len(ticks)==43 and ticks[-1]==208
    stats=[]
    def project(x):return x[...,:2]*r.CAMERA_SCALE/-x[...,2,None]
    for slot,(xyz,uv,rgb,ix,tex) in enumerate(draws[:3]):
        expected=native_corners(sample,slot)
        actual=xyz[ticks][:,ix]
        error=np.linalg.norm(project(expected)-project(actual),axis=-1).max()
        assert error<.20,(slot,error)
        z=-xyz[:,:,2]
        disparity=np.abs((2.8/z-1)*3).max()
        assert z.min()>1.46 and disparity<3
        stats.append(dict(node=sample['mesh_paths'][slot],pixel_error=float(error),
                          max_disparity=float(disparity),triangles=len(ix)))
    return stats

def draw_room(mesh,invz,offset=0,shift=(0,0)):
    xyz,uv,colors,indices,texture=mesh
    vertices=xyz[0].copy()
    vertices[:,0]+=(2.8*invz-1)*offset*200/r.CAMERA_SCALE
    trace=np.full((240,400,9),-1.,'f')
    frame=r.image()
    r.render(frame,vertices,uv,colors,indices,texture,[128]*3+[0]*3,
             trace=trace,shift=shift,clamp=True)
    owner=frame[2]
    assert owner.min()>=0,(offset,shift,np.sum(owner<0))
    frame[1][:]=np.sum(invz[trace[:,:,:3].astype('i')]*trace[:,:,3:6],axis=2)
    assert frame[1].min()>0 and frame[1].max()<.1
    return frame

def check_lighting(draws,invz):
    for offset in [-.0075,0,.0075]:
        for dx in [-.05,-.03,0,.01,.05]:
            for dy in [-.05,-.01,0,.03,.05]:
                draw_room(draws[3],invz,offset,(dx,dy))
    room=draw_room(draws[3],invz)
    photos=json.loads((r.WORK/'source.json').read_bytes())['photos']
    rows=[]
    for t in photos:
        frame=tuple(a.copy() for a in room)
        frame[2][:]=-1
        for j in [2,0,1]:
            xyz,uv,colors,indices,tex=draws[j]
            r.render(frame,xyz[t],uv,colors,indices,tex,[255]*3+[22]*3,j*10000)
        visible=[int(np.sum(frame[2]//10000==j)) for j in range(3)]
        assert min(visible)>8000
        lit=np.asarray(Image.open(r.WORK/f'{t}_lit.png').convert('RGB'),float)
        raw=np.abs(frame[0]-lit)
        mae=raw.mean()
        assert mae<7,(t,mae)
        graded=np.rint(np.floor(frame[0].astype(float)*7/255)*255/7).astype('u1')
        ref=np.asarray(Image.open(r.WORK/f'{t}_post.png').convert('RGB'),float)
        masks=[]
        for section in (np.s_[:,:],np.s_[32:215,110:286]):
            a=graded[section].max(2)==0
            b=ref[section].max(2)==0
            masks.append(float((a&b).sum()/(a|b).sum()))
        assert min(masks)>.90,(t,masks)
        rows.append(dict(tick=t,pixels=visible,mae=float(mae),silhouette=masks))
        if t in (0,24,72,208):Image.fromarray(graded).save(r.WORK/f'preview_{t}.png')
    assert rows[0]['pixels'][2]+7000<rows[-1]['pixels'][2]
    return rows

def main():
    report,draws,invz=load()
    geometry=compare_geometry(draws)
    samples=check_lighting(draws,invz)
    result=dict(asset=report['sha256'],header=report['header'],source=r.digest(r.SAMPLE),
                geometry=geometry,room_offset_checks=75,light_samples=samples)
    (P/'build/rescue_check.json').write_text(json.dumps(result,indent=2)+'\n')
    print('Rescue, max corner error %.3f px, min silhouette IoU %.3f, max RGB MAE %.2f'%(
        max(q['pixel_error'] for q in geometry),min(min(q['silhouette']) for q in samples),
        max(q['mae'] for q in samples)))

if __name__=='__main__':main()
