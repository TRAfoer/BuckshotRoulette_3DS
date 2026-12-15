"""Select whole original menu mesh islands and preserve their native UVs."""
from pathlib import Path
import numpy as np, json, struct
import scipy.sparse as sp
ROOT=Path(__file__).resolve().parent
def geometry(i=0):
    raw=(ROOT/'out/menu_waterfall.glb').read_bytes()
    length=struct.unpack_from('<I',raw,12)[0]
    doc=json.loads(raw[20:20+length])
    def attr(key):
        a=doc['accessors'][key];b=doc['bufferViews'][a['bufferView']]
        off=28+length+b.get('byteOffset',0)+a.get('byteOffset',0)
        dtype={5126:'<f4',5123:'<u2',5125:'<u4'}[a['componentType']]
        n={'SCALAR':1,'VEC2':2,'VEC3':3}[a['type']]
        return np.ndarray((a['count'],n),dtype=dtype,buffer=raw,offset=off,
                         strides=(b.get('byteStride',n*np.dtype(dtype).itemsize),np.dtype(dtype).itemsize))
    for m in doc['meshes'][i]['primitives']:
        p,uv,n=(attr(m['attributes'][k]) for k in ['POSITION','TEXCOORD_0','NORMAL'])
        ids=attr(m['indices']).reshape(-1,3).astype(int)
        verts,weld=np.unique(np.round(p,4),axis=0,return_inverse=True)
        ix=weld.reshape(-1)[ids]
        links=sp.coo_matrix((np.ones(ix.size), (ix.ravel(),np.roll(ix,1,axis=1).ravel())),shape=(len(verts),)*2)
        _,conn=sp.csgraph.connected_components(links,directed=False)
        sets=[]
        for group in np.unique(conn[ix[:,0]]):
            faces=ids[conn[ix[:,0]]==group]
            vi,keys=np.unique(faces.ravel(),return_inverse=True)
            sets.append((p[vi],uv[vi],n[vi],keys.reshape(-1,3)))
        yield sets

from PIL import Image
from scipy import ndimage as ndi
from functools import lru_cache
# Position in HOME Menu pixels from the centre, length, bearing, tilt,
# and index of the original material family. The three groups have
# different depth, exposure and motion so their silhouettes can overlap.
# Screen centres relative to the HOME projection. Positive Y is up.
LAYERS=[
    ('Drift',-13.,1.14,[(-104,39,76,297,38,0),(68,48,61,28,-31,1)]),
    ('Orbit',-3.,1.31,[(98,-7,82,57,36,0)])]
ATLAS=(128,128)
def cell(layer,j):
    slot=(2 if layer else j)
    return 42*slot+1,0,42,128

@lru_cache
def planes(family):
    a,r,b=geometry()
    # These two pairs share a centre line and have complete source meshes.
    parts=[a[0],r[1]] if family==0 else [a[1],b[0]]
    v=np.vstack([p[0] for p in parts])
    axis=np.linalg.svd(v-v.mean(0),full_matrices=False)[2][0]
    if (parts[0][0].mean(0)-parts[1][0].mean(0))@axis<0:axis=-axis
    u=np.cross(axis,[0.,1.,0.]);u/=np.linalg.norm(u)
    rot=np.stack([u,axis,np.cross(u,axis)],1)
    lo=(v@rot).min(0);hi=(v@rot).max(0)
    mid=.5*(lo+hi)
    size=hi[1]-lo[1]
    out=[]
    for (pos,uv,n,ids),label in zip(parts,['brass','red' if family==0 else 'blue']):
        tex=np.asarray(Image.open(ROOT/'out'/f'menu_{label}.png'))[:,:,:3]
        out.append(((pos@rot-mid)/size,uv,n@rot,ids,tex))
    return out

def project_tile(cell,yaw,tilt,family,light):
    # Raster bake an individual material on the supplied geometry. Only
    # packed positions and projective UVs remain on the 3DS. No backdrop.
    x0,y0,w,h=cell
    a,t=np.radians([yaw,tilt])
    c,s=np.cos(t),np.sin(t)
    pitch=np.array([[1,0,0],[0,c,-s],[0,s,c]])
    c,s=np.cos(a),np.sin(a)
    roll=np.array([[c,s,0],[-s,c,0],[0,0,1]])
    target=np.array([-.28,.61,.74])
    pos=[];faces=[];colors=[];height=[]
    S=2
    color=np.zeros((h*S,w*S,3),float)
    depth=np.full(color.shape[:2],-99.)
    tile=[];count=0
    visible=np.full(depth.shape,-1,dtype=int);front=[]
    for index,(p,uv,n,tri,tex) in enumerate(planes(family)):
        xyz=p@pitch.T
        world=xyz@roll.T
        normal=n@pitch.T@roll.T
        # Apply one side light in the final camera basis.
        mat=normal@target
        rim=np.maximum(0,normal@[-.74,-.09,-.69])**3
        brightness=.16+.79*np.maximum(mat,0.)+.36*rim
        highlight=np.maximum(0,normal@[-.16,.31,.937])**(14 if index==0 else 34)
        q=xyz[:,:2]*[w*2.65,-h*.86]+[w*.5,h*.5]
        q=np.clip(q,[1.,1.],[w-1.,h-1.])
        pos.extend(world);tile.extend(q+[x0,y0])
        screen=q*S
        for ids in tri:
            xy=screen[ids];z=xyz[ids,2]
            lo=np.floor(xy.min(0)).astype(int);hi=np.ceil(xy.max(0)).astype(int)
            a1,b1,c1=xy
            d=(b1[1]-c1[1])*(a1[0]-c1[0])+(c1[0]-b1[0])*(a1[1]-c1[1])
            if abs(d)<1e-5:continue
            front.append(d<0)
            faces.append(ids+count if d<0 else ids[::-1]+count)
            yy,xx=np.mgrid[lo[1]:hi[1],lo[0]:hi[0]]
            xx=xx.ravel();yy=yy.ravel()
            k=((b1[1]-c1[1])*(xx+.5-c1[0])+(c1[0]-b1[0])*(yy+.5-c1[1]))/d
            j=((c1[1]-a1[1])*(xx+.5-c1[0])+(a1[0]-c1[0])*(yy+.5-c1[1]))/d
            wt=np.column_stack([k,j,1-k-j])
            nz=wt@z
            keep=(wt.min(1)>=-1e-6)&(nz>depth[yy,xx])
            if not keep.any():continue
            x,y=xx[keep],yy[keep]
            depth[y,x]=nz[keep]
            visible[y,x]=len(faces)-1
            f=wt[keep]
            u,v=((f@uv[ids])*[tex.shape[1],tex.shape[0]]).astype(int).T
            base=tex[v%tex.shape[0],u%tex.shape[1]]
            value=base*(f@brightness[ids])[:,None]*[1.,.91,.85]
            value+=(f@highlight[ids])[:,None]*([181,156,112] if not index else [92,65,53])
            value+=(f@rim[ids])[:,None]*[52,68,89]
            # Subdue the dyed plastics and keep a narrow metal highlight.
            luma=value @ np.array([.299,.587,.114])
            amount=.68 if family else .87
            value=(value*amount+luma[:,None]*(1.-amount))*[1.,.88,.79]
            color[y,x]=value*light*(1.17 if index else 1.38)
        count+=len(p)
    # Bleed the edge one or two texels into unused atlas space for
    # bilinear filtering. The silhouette is entirely mesh-defined.
    ii=ndi.distance_transform_edt(depth==-99,return_distances=False,return_indices=True)
    aa=color[ii[0],ii[1]].reshape(h,S,w,S,3).mean((1,3))
    aa=np.clip(aa,0,255)
    rgb=(np.rint(aa/17.)*17.).clip(0,255).astype('u1')
    # Remove only back-facing triangles hidden by the source surface.
    # Retain visible inner surfaces even if they face away.
    keep=np.asarray(front)
    keep[visible[visible>=0]]=True
    return np.array(pos),np.asarray(tile)/ATLAS,np.asarray(faces)[keep],rgb

def stacks():
    atlas=np.zeros((*ATLAS[::-1],3),'u1')
    meshlist=[]
    for layer,(label,z,light,poses) in enumerate(LAYERS):
        verts=[];uvs=[];faces=[];used=0
        for j,(x,y,length,yaw,tilt,family) in enumerate(poses):
            x0,y0,w,h=cell(layer,j)
            assert 0<=x0<=ATLAS[0]-w and 0<=y0<=ATLAS[1]-h
            p,uv,ti,rgb=project_tile((x0,y0,w,h),yaw,tilt,family,light)
            atlas[y0:y0+h,x0:x0+w]=rgb
            dist=44.786-z
            size=length*dist/447.8461
            world=p*size
            # Parallel projection per island at the correct centre. Retain
            # depth so the HOME camera can separate the foreground layers.
            world[:,2]+=z
            world[:,:2]=[0,1]+(world[:,:2]+np.array([x,y])*dist/447.8461)*((44.786-world[:,2])/dist)[:,None]
            _,vi,weld=np.unique(world.round(5),axis=0,return_index=True,return_inverse=True)
            ti=weld.reshape(-1)[ti]
            abc=world[vi][ti]
            a,b,c=abc.transpose(1,0,2)
            dot=(np.cross(b-a,c-a)*([0,1,44.786]-a)).sum(1)
            ti=ti[abs(dot)>1e-5]
            rev=dot[abs(dot)>1e-5]<0
            ti[rev]=ti[rev,::-1]
            active,local=np.unique(ti.ravel(),return_inverse=True)
            vi=vi[active]
            ti=local.reshape(-1,3)
            verts.append(world[vi]);uvs.append(uv[vi]);faces.append(ti+used)
            used+=len(vi)
        meshlist.append((label,(np.vstack(verts),np.vstack(uvs),np.vstack(faces))))
    return atlas,meshlist

def save():
    atlas,meshes=stacks()
    folder=ROOT/'work/facing'
    folder.mkdir(exist_ok=True,parents=True)
    Image.fromarray(atlas).save(folder/'MenuAtlas.png')
    for label,(p,uv,f) in meshes:
        print(label,len(p),len(f))
        np.savez(folder/(label+'.npz'),p=p,uv=uv,tri=f)
if __name__=='__main__':save()
