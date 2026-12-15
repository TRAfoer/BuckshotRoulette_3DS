"""Shade the original crushed model for the four lighting cues in HOME."""
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation
from scipy import ndimage as ndi
from PIL import Image
from functools import lru_cache

ROOT=Path(__file__).resolve().parent
OUT=ROOT/'out'
# Use one fixed rest pose through the light cut, including the original icon.
def basis():
    return Rotation.from_euler('xyz',[-2,1,-3],degrees=True).as_matrix()

@lru_cache(None)
def surface():
    # Light in object space. Recover normals and the material ID under
    # each texel by projecting the actual #767 faces into the UV chart.
    src=np.load(OUT/'head_lite.npz')
    base=np.asarray(Image.open(OUT/'head_post.png').convert('RGBA'))
    h,w=base.shape[:2]
    size=512
    tex=src['screen_uv'].astype(float)*size-.5
    pos=src['positions'].astype(float)
    normals=src['normals'].astype(float)
    depth=np.full((size,size),-np.inf)
    n=np.zeros((size,size,3))
    mat=np.full((size,size),-1,dtype=int)
    for ids,m in zip(src['triangles'],src['material']):
        p=tex[ids]
        x0,y0=np.maximum(np.floor(p.min(0)).astype(int),0)
        x1,y1=np.minimum(np.ceil(p.max(0)).astype(int),size-1)
        x,y=(p[:2]-p[2]).T
        det=x[0]*y[1]-x[1]*y[0]
        if abs(det)<1e-8:continue
        j,i=np.mgrid[y0:y1+1,x0:x1+1]
        xx=i.ravel()-p[2,0];yy=j.ravel()-p[2,1]
        a=(xx*y[1]-yy*x[1])/det
        b=(yy*x[0]-xx*y[0])/det
        wt=np.column_stack([a,b,1-a-b])
        z=wt@pos[ids,2]
        j=j.ravel();i=i.ravel()
        keep=(z>depth[j,i])&(wt.min(1)>=-1e-6)
        j,i=j[keep],i[keep]
        depth[j,i]=z[keep]
        n[j,i]=wt[keep]@normals[ids]
        mat[j,i]=m
    idx=tuple(ndi.distance_transform_edt(mat<0,return_distances=False,return_indices=True))
    n=n[idx]
    n/=np.maximum(np.linalg.norm(n,axis=2,keepdims=True),1e-6)
    rgb=np.array(Image.fromarray(base).resize((size,size),Image.Resampling.BOX))
    return rgb,n,mat[idx]

def shade(stage,width):
    tex,n,material=surface()
    world=n@basis().T
    src=tex[:,:,:3].astype(float)
    def diffuse(v):
        return np.clip((world@np.asarray(v))/np.linalg.norm(v),0,1)[:,:,None]
    rim=(1-np.clip(world[:,:,2:3],0,1))**2
    teeth=(material==1)[:,:,None] & (src.max(axis=2,keepdims=True)>19)
    if stage=='Ember':
        key=diffuse([-.95,.58,.14])
        edge=diffuse([.90,.28,-.5])
        rgb=src*(.19+1.2*key)*[1.12,.77,.58]
        rgb+=(.45*rim+.58)*edge*[137,25,9]
        rgb+=teeth*diffuse([-.9,-.25,.35])*[61,47,37]
    elif stage=='Cut':
        # Only reflected red from the right edge survives the electrical cut.
        rgb=src*.025+(.45+.55*rim)*diffuse([.98,.04,-.43])*[117,15,4]
        rgb+=teeth*diffuse([.8,-.4,.2])*[31,8,2]
    elif stage=='Arc':
        ray=diffuse([.5,-.55,.9])
        rgb=src*(.9+3.4*ray)*[.99,1.24,1.54]+rim*[100,124,162]
        rgb+=teeth*[158,177,181]
    elif stage=='Wound':
        key=diffuse([-.88,.54,.28])
        edge=diffuse([.85,-.18,-.36])
        rgb=src*(.205+1.85*key)*[1.20,.74,.6]
        rgb+=(.72+.5*rim)*edge*[108,46,34]+diffuse([.88,.3,-.66])*[38,76,104]
        rgb+=teeth*(.12+.81*diffuse([-.84,-.43,.45]))*[131,107,92]
        # Quantise the directional light in the material itself so that
        # teeth and skin maintain contrast under HOME bilinear filtering.
        rng=np.random.default_rng(19)
        rgb=np.floor((rgb+9+rng.normal(0,4,(*rgb.shape[:2],1)))/28)*28
        rgb+=teeth*diffuse([-.61,.24,.56])*[25,26,27]
        rgb+=diffuse([.5,-.36,-.67])**2*[71,78,117]
    else:raise ValueError(stage)
    # Black cavities from the supplied material remain unlit even in the
    # flash. The coverage channel stays independent of the RGB channels.
    rgb[src.max(axis=2)<7]=0
    rgba=np.dstack([np.clip(rgb,0,255).astype('u1'),tex[:,:,3]])
    return Image.fromarray(rgba).resize((width,width),Image.Resampling.LANCZOS)
