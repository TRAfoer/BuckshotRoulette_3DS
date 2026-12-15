"""Rigid diorama based on the posed hands and prop from the supplied scene."""
from pathlib import Path
import json, numpy as np
from scipy import ndimage as ndi
from scipy.spatial.transform import Rotation
from PIL import Image
from numba import njit
from functools import lru_cache
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
DATA=ROOT/'intermediate/r28pose'
WORK=HERE/'work/facing'
EYE=44.786
FOCAL=120/np.tan(np.pi/12)

@njit
def trace(xy,idx,H,W):
    depth=np.full((H,W),0.,np.float64)
    owners=np.full((H,W),-1,np.int32)
    weights=np.zeros((H,W,3),np.float64)
    for row in range(len(idx)):
        a,b,c=idx[row]
        x1,y1,q1=xy[a];x2,y2,q2=xy[b];x3,y3,q3=xy[c]
        d=(y2-y3)*(x1-x3)+(x3-x2)*(y1-y3)
        if abs(d)<.00000001:continue
        for y in range(max(0,int(min(y1,y2,y3))),min(H,int(max(y1,y2,y3))+1)):
            for x in range(max(0,int(min(x1,x2,x3))),min(W,int(max(x1,x2,x3))+1)):
                u=((y2-y3)*(x+.5-x3)+(x3-x2)*(y+.5-y3))/d
                v=((y3-y1)*(x+.5-x3)+(x1-x3)*(y+.5-y3))/d
                t=1-u-v
                if min(u,v,t)<-1e-7:continue
                z=q1*u+q2*v+q3*t
                if depth[y,x]>=z:continue
                depth[y,x]=z
                owners[y,x]=row
                weights[y,x,0]=q1*u/z;weights[y,x,1]=q2*v/z;weights[y,x,2]=q3*t/z
    return depth,owners,weights

def unit(a):return a/np.maximum(1.e-10,np.linalg.norm(a,axis=-1,keepdims=True))
@lru_cache
def data():
    name='pose21.npz'
    meta=json.loads((DATA/'pose.json').read_bytes())['frames'][name]
    import hashlib
    assert hashlib.sha256((DATA/name).read_bytes()).hexdigest()==meta['sha256']
    model=dict(np.load(DATA/name))
    mat=np.array(meta['surfaces'][5]['world'])
    basis=mat[:3,:3]@np.array([[-1,0,0],[0,0,1],[0,1,0]])
    xyz=(model['xyz']-mat[:3,3])@basis
    normals=model['normal']@basis
    return xyz,normals,model

def posed(rot=(8,18,-5),dist=9.55,shift=-3.95,wide=1.12):
    xyz,normals,m=data()
    p=xyz.copy()
    ids=np.unique(m['tri'][m['part']==3])
    p[ids]*=[1.06,1.18,1.08]
    p[ids,2]+=shift-.26
    p[:,0]*=wide
    r=Rotation.from_euler('xyz',rot,degrees=True).as_matrix()
    view=p@r.T
    n=unit(normals/[wide,1,1]@r.T)
    use=m['part']>=3
    tri=m['tri'][use];part=m['part'][use]
    d=dist-view[:,2]
    xy=view[:,:2]*[1,-1]/d[:,None]
    return xy,view,n,d,tri,part

def artwork(rot=(8,18,-5),dist=9.55,shift=-3.95,wide=1.12,S=2,save=False):
    xy,p,n,d,tri,part=posed(rot,dist,shift,wide)
    m=data()[2]
    lo=xy[tri].min((0,1));hi=xy[tri].max((0,1))
    size=np.array([256,128])
    local=(xy-lo)/(hi-lo)*(size-6)+3
    depth,owner,w=trace(np.column_stack([local*S,1/d]),tri,128*S,256*S)
    valid=owner>=0
    mat=part[owner[valid]]
    inds=tri[owner[valid]]
    def attr(a):return (a[inds]*w[valid][:,:,None]).sum(1)
    normal=unit(attr(n))
    local3=attr(data()[0])
    uv=attr(m['uv'])
    albedo=attr(m['rgb'])
    for i in range(3,11):
        use=mat==i
        tex=m['tex%d'%i]
        x,y=np.floor(uv[use]*tex.shape[1::-1]).astype(int).T
        albedo[use]*=tex[y%len(tex),x%tex.shape[1]]
    xyz=attr(p)
    V=unit([0,0,dist]-xyz)
    normal[(normal*V).sum(1)<0]*=-1
    def lam(light):return np.clip(normal@unit(np.array(light)),0,1)[:,None]
    def spec(light):return np.clip((normal*unit(unit(np.array(light))+V)).sum(1),0,1)[:,None]
    skin=mat<=4
    metal=(mat>=5)&(mat!=6)&(mat!=9)
    key=lam([-.6,1,.35])
    front=lam([.1,.5,1.])
    edge=lam([.9,-.18,-.14])
    base=albedo*(.11+key*1.18+front*.23)*[1,.85,.73]
    base+=lam([-.72,-.65,-.26])**2*[182,29,8]
    base+=edge**3*[50,108,156]
    shine=spec([-.8,.76,-.38])
    base[skin]+=(shine[skin]**8)*[131,110,93]
    base[metal]+=(shine[metal]**12)*[224,171,86]+key[metal]**3*[65,37,11]
    # Preserve the dark recessed regions. Source interior polygons are
    # two-sided and would otherwise get the exterior key as well.
    inside=(mat==8)&(local3[:,1]>.083)&(local3[:,2]<6.56)
    # Local surfaces with radii below the rim are in deep shade.
    cross=np.linalg.norm(local3[:,:2]-[-.007,.32],axis=1)
    inside&=cross<.186
    base[inside]*=.05
    ring=(mat==8)&(local3[:,2]>6.56)
    # The thin edge sees the same warm overhead and cool side spill as
    # the hand. The recessed interior falls to almost black.
    rimDir=unit(local3[ring,:2]-[-.007,.32])
    rimL=np.maximum(0,rimDir@[-.6,.8])[:,None]
    rimR=np.maximum(0,rimDir@[.92,-.5])[:,None]
    base[ring]=[60,58,56]+rimL**3*[270,193,97]+rimR**2*[52,99,153]
    glint=np.clip((local3[inside,2:]-5.85)*2,0,1)
    base[inside]+=glint**3*[39,36,36]
    # A hard key from the upper left, warm bounce at the table and a
    # blue rim on the opposite side. Keep colour bands at native LCD size.
    base[skin]=base[skin]*[1.06,.99,1.11]+key[skin]**1.9*[92,138,171]
    base[metal]*=[.95,.98,.99]
    glint=metal&~inside&~ring
    # The dealer and prop share the cold edge. Preserve the warm panel
    # on the inner side, with narrow highlights on the rounded surfaces.
    base[glint]+=np.clip(np.sin(normal[glint,1:2]*12+1.25),0,1)**6*[50,67,98]
    base[metal]+=np.maximum(0,base[metal,:1]-190)*[.03,.22,.48]
    base[metal&~inside]+=edge[metal&~inside]**2*[0,52,94]
    base[skin]+=front[skin]**2*[70,50,46]
    base[inside]+=np.maximum(0,local3[inside,2:]-5.9)*[26,37,56]
    base[metal&~inside]+=front[metal&~inside]**5*[27,45,62]
    ink=np.zeros(valid.shape)
    ink[valid]=1./depth[valid]
    crease=np.maximum(0,ink-ndi.minimum_filter(ink,size=2*S+1))
    # Darken the contact edges while leaving a rim on the foreground.
    soft=ndi.maximum_filter(ink,size=2*S+1)-ink
    diffuse=np.clip(1-crease[valid][:,None]*2.6,.12,1.)
    shade=np.maximum(0,(base-37)*1.17)
    shade[skin]=np.maximum(0,(shade[skin]-12)*1.17)*[1,.99,1.07]
    shade[skin]+=lam([-.065,.44,.95])[skin]**7*[16,43,52]
    shade+=np.minimum(1,soft[valid][:,None]*2)*np.clip(edge*1.45+.18,0,1)*[32,73,100]
    shade=shade*diffuse+np.minimum(1,soft[valid][:,None]*2)*lam([-.6,1,0])**2*[120,49,21]
    grain=np.random.default_rng(77).normal(0,12,valid.shape)[valid,None]
    base=np.maximum(0,np.floor((shade+grain)/24)*24)*[1.0,.985,.96]
    canvas=np.zeros((*valid.shape,4))
    canvas[valid,:3]=base
    canvas[valid,3]=255
    canvas=np.clip(canvas,0,255)
    edgeIdx=ndi.distance_transform_edt(~valid,return_distances=False,return_indices=True)
    canvas[:,:,:3]=canvas[tuple(edgeIdx)][:,:,:3]
    image=Image.fromarray(canvas.astype('u1')).resize(tuple(size),Image.Resampling.LANCZOS)
    if save:
        image.save(WORK/'art.png')
    return image,hi-lo,local/size,xy,d,tri,part,owner

def embed(screen,q):
    dist=1/q
    return np.column_stack([(screen-[200,120])*dist[:,None]/[FOCAL,-FOCAL]+[0,1],EYE-dist])

def visible_mesh(world,uv,tri):
    # UVs are projected from the same lens, so coincident seams can be welded.
    _,vi,inv=np.unique(world.round(5),axis=0,return_index=True,return_inverse=True)
    idx=inv.ravel()[tri]
    xyz=world[vi]
    a,b,c=xyz[idx].transpose(1,0,2)
    dot=(np.cross(b-a,c-a)*([0,1,EYE]-a)).sum(1)
    idx[dot<0]=idx[dot<0,::-1]
    idx=idx[abs(dot)>1e-5]
    idx=np.unique(idx,axis=0)
    used,ids=np.unique(idx,return_inverse=True)
    return xyz[used],uv[vi[used]],ids.reshape(-1,3)

@lru_cache
def front():
    # The original two hand meshes share a pose with the prop. The hand
    # nearer the lens is staged higher in the composition for this close-up.
    image,ratio,uv,xy,d,tri,part,owner=artwork((7,16,-7),9.0,-3.32,1.21,S=4)
    hits=np.unique(owner[owner>=0])
    tri=tri[hits]
    width=236
    topLeft=np.array([106.,75.])
    screen=topLeft+(xy-xy[tri].min((0,1)))*(width/ratio[0])
    # Linear remapping of reciprocal depth maintains visibility with the
    # fixed HOME camera and leaves room in front of the near plane.
    z=1/d
    near,far=1/(EYE-12.5),1/(EYE-1.5)
    q=far+(near-far)*(z-z[tri].min())/np.ptp(z[tri])
    # Split long projected edges so interpolation error stays subpixel.
    vert=np.column_stack([screen,q,uv])
    rows=[]
    def split(t,level):
        gap=np.roll(t,-1,0)-t
        err=np.linalg.norm(gap[:,:2],axis=1)*abs(gap[:,2])/t[:,2]*.25
        k=err.argmax()
        if level and err[k]>.47:
            a,b,c=np.roll(t,-k,0)
            m=(a+b)*.5
            split(np.array([a,m,c]),level-1)
            split(np.array([m,b,c]),level-1)
        else:rows.append(t)
    for t in vert[tri]:split(t,5)
    v=np.vstack(rows)
    world=embed(v[:,:2],v[:,2])
    mesh=visible_mesh(world,v[:,3:],np.arange(len(v)).reshape(-1,3))
    return image,mesh
