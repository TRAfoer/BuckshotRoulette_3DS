"""Recover both shipped face meshes and estimate shadowed incident light offline."""
from pathlib import Path
import json
import re
import sys
from functools import lru_cache
from typing import NamedTuple

import numpy as np
from scipy.spatial import cKDTree


sys.dont_write_bytecode=True
P=Path(__file__).resolve().parent
B=P/'build'
sys.path.insert(0,str(P))
from source_data import scn

def read(p):return json.loads(p.read_bytes())

class Head(NamedTuple):
    xyz:np.ndarray          # world positions before applying model[3]
    normals:np.ndarray      # approximate from the actual selected LOD
    tri:np.ndarray          # compact triangle indices
    rgb:np.ndarray          # original R23 VBO colors in [0,255] before TEV
    surface:np.ndarray      # 0=skin 1=teeth 2=eyes
    indices:np.ndarray      # VBO index for each compact vertex

def unit(v):
    return v/np.maximum(np.linalg.norm(v,axis=-1,keepdims=True),1e-9)

def normals(xyz,tri):
    face=xyz[tri]
    # Godot uses clockwise front faces. Area-weighted vertex normals.
    n=np.cross(face[:,2]-face[:,0],face[:,1]-face[:,0])
    result=np.zeros_like(xyz,dtype=float)
    for j in range(3):np.add.at(result,tri[:,j],n)
    return unit(result)

@lru_cache(None)
def table_head():
    d=read(B/'banks.json')['banks']['table']
    with (P/'romfs/scenes.bin').open('rb') as f:
        f.seek(d['offset']+32*d['poses'])
        batches=np.fromfile(f,'<u4',d['batches']*5).reshape(-1,5)
        vertices=np.fromfile(f,'<i2',d['vertices']*8).reshape(-1,8)
        ix=np.fromfile(f,'<u2',d['indices'])
    scale=float(re.search(r'posScale=([\d.]+)',(B/'banks.h').read_text())[1])
    # CAM_TABLE and CAM_FOCUS reference the same faces. Count each once.
    groups=np.unique(batches[batches[:,2]==3],axis=0)
    assert len(groups)==3
    indices=np.concatenate([ix[k:k+n] for _,_,_,n,k in groups])
    used,remap=np.unique(indices,return_inverse=True)
    tri=remap.reshape(-1,3)
    xyz=vertices[used,:3]*scale
    surface=np.full(len(used),255,'u1')
    for texture,_,_,n,k in groups:
        surf=0 if texture==57 else 1 if n==1038 else 2
        surface[np.searchsorted(used,ix[k:k+n])]=surf
    assert np.bincount(surface).tolist()==[1461,692,596]
    return Head(xyz,normals(xyz,tri),tri,vertices.view('u1')[used,12:15],surface,used)

@lru_cache(None)
def performance():
    sizes={k:int(v) for k,v in re.findall(r'ART_(\w+)=(\d+)',(B/'takes.h').read_text())}
    with (P/'romfs/performance.bin').open('rb') as f:
        assert f.read(4)==b'AC10'
        for _ in range(sizes['MAPS']):
            w,h=map(int,np.fromfile(f,'<u2',2))
            f.seek(w*h*2,1)
        def table(key,n):return np.fromfile(f,'<u4',sizes[key]*n).reshape(-1,n)
        part,mesh,frame,cmd=table('SURFACES',4),table('MESHES',2),table('FRAMES',2),table('COMMANDS',13)
        verts=np.fromfile(f,'<i2').reshape(-1,8)
    assert len(verts)==sizes['VERTS']
    return read(B/'performance.json')['reels'],part,mesh,frame,cmd,verts

def heads(take):
    reels,_,_,frame,cmd,_=performance()
    a,n,_=reels[take]
    rows=cmd[frame[a:a+n,0]]
    assert not rows[:,0].any(),take
    return rows[:,1:].copy().view('<f4').reshape(n,3,4)

@lru_cache(None)
def damaged_head():
    reels,part,mesh,frame,cmd,v=performance()
    i,n=frame[reels['damaged'][0]]
    assert n==1
    row=cmd[i]
    j,n=mesh[row[0]]
    assert n==3
    bind=row[1:].view('<f4').reshape(3,4).astype(float)
    used=[];surface=[];coords=[]
    for s,(_,start,count,scale) in enumerate(part[j:j+n]):
        used.extend(range(start,start+count))
        surface.extend([s]*int(count))
        coords.append(v[start:start+count,:3].astype(float)*scale.view('<f4'))
    indices=np.asarray(used)
    surface=np.asarray(surface)
    xyz=np.vstack(coords)@bind[:,:3].T+bind[:,3]
    tri=np.arange(len(indices)).reshape(-1,3)
    # Restore shared normals on the unindexed performance VBO, within
    # each material. Eyes remain occluders even though their tint is zero.
    _,first,inv=np.unique(np.column_stack([xyz,surface]),axis=0,return_index=True,return_inverse=True)
    inv=inv.ravel()
    normal=normals(xyz[first],inv[tri])[inv]
    assert np.bincount(surface).tolist()==[2820,1278,1380]
    return Head(xyz,normal,tri,v.view('u1')[indices,12:15],surface,indices)

@lru_cache(None)
def lights():
    nodes=scn('main').nodes()
    assert 'transform' not in nodes[725]['props']
    result=[]
    for i in [726,727,728]:
        p=nodes[i]['props']
        assert p['light_cull_mask']&1 and p['shadow_enabled']
        result.append((np.array(p['transform']['data'][9:]),p['omni_range'],p['light_energy']))
    # #734 has no layer 1. #736 reaches zero at entry tick 330 and stays
    # there. Preserve the existing arrival keys, not part of this probe.
    assert not nodes[734]['props']['light_cull_mask']&1
    return result

def visible(points,eye,faces,bias=.04):
    """Point visibility from eye via projected triangle coverage and reciprocal Z.

    points: (N,3) world-space receivers. faces: (M,3,3) world-space triangles.
    Each supplied face must be entirely in front of, or behind, the viewpoint.
    Clip any external faces crossing the plane before passing them in.
    """
    eye=np.asarray(eye,float)
    look=unit(points.mean(0)-eye)
    up=[0,1,0] if abs(look[1])<.98 else [1,0,0]
    side=unit(np.cross(look,up))
    basis=np.stack([side,np.cross(side,look),look])
    receiver=(points-eye)@basis.T
    assert receiver[:,2].min()>0
    uv=receiver[:,:2]/receiver[:,2:]
    q=(faces-eye)@basis.T
    q=q[q[:,:,2].max(1)>1e-6]
    if not len(q):return np.ones(len(points),bool)
    assert q[:,:,2].min()>1e-6,'clip external faces at light plane first'
    screen=q[:,:,:2]/q[:,:,2:]
    lo,hi=screen.min(1),screen.max(1)
    centre=(hi+lo)*.5
    # Sparse candidate search only. Occlusion itself uses real triangles.
    hits=cKDTree(uv).query_ball_point(centre,np.linalg.norm(centre-lo,axis=1)+1e-7)
    origin=screen[:,0]
    m=np.stack([screen[:,1]-origin,screen[:,2]-origin],axis=2)
    valid=abs(np.linalg.det(m))>1e-9
    inv=np.zeros_like(m)
    inv[valid]=np.linalg.inv(m[valid])
    f=np.repeat(np.arange(len(hits)),[len(q) for q in hits])
    v=np.concatenate(hits).astype(int)
    xy=np.einsum('nij,nj->ni',inv[f],uv[v]-origin[f])
    inside=(xy.min(1)>-1e-6)&(xy.sum(1)<=1+1e-6)&valid[f]
    f,v=f[inside],v[inside]
    bary=np.column_stack([1-xy[inside].sum(1),xy[inside]])
    front=1/(bary/q[f,:,2]).sum(1)
    out=np.ones(len(points),bool)
    out[v[front<receiver[v,2]-bias]]=False
    return out

def transform(head,m,bob=0):
    moved=head.xyz@m[:3,:3].T+m[:3,3]
    moved[:,1]+=bob
    return moved,unit(head.normals@np.linalg.inv(m[:3,:3]))

def estimate(points,normal,tri,blockers=None):
    """Returns two (N,) arrays: no shadows, and all submitted shadows.

    Godot-like squared range fade and inverse-square diffuse with a common
    energy factor divided out. Normalize or fit these to native captures;
    no ambient, tone map, material or seven-step posterization is modeled.
    """
    faces=points[tri]
    if blockers is not None:faces=np.concatenate([faces,blockers])
    lit=[]
    for lamp,radius,energy in lights():
        ray=lamp-points
        d=np.linalg.norm(ray,axis=1)
        lambert=np.maximum(0,(ray*normal).sum(1)/d)
        val=np.maximum(1-(d/radius)**4,0)**2*lambert/(d*d)*(energy/8.455)
        clear=visible(points,lamp,faces)
        lit.append(np.stack([val,val*clear]))
    return np.stack(lit).sum(0)

