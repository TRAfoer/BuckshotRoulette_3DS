"""Lighting samples have already passed through the Godot environment, but not the final 8-level quantizer."""
import json,numpy as np
from PIL import Image
from pathlib import Path
from functools import lru_cache
from workspace_paths import workspace_path
D=Path(__file__).resolve().parent/'build/materials'
data=json.loads((D/'index.json').read_bytes())
charts={c['key']:c for c in data['charts']}

@lru_cache(None)
def material_map(key,sz):
 chart=charts[key]
 name=chart['name']
 src=Image.open(workspace_path(chart['path'])).convert('RGBA')
 raw=np.asarray(src.resize((256,256),Image.Resampling.LANCZOS),float)
 lit=np.asarray([np.asarray(Image.open(D/f'{name}_{s}.png').convert('RGB'),float) for s in range(3)])
 # Split the material term and low-frequency shading, for a single immutable texture.
 rgb=.62*lit[0]+.19*lit[1]+.19*lit[2]
 # Recover high-frequency detail muted by filtering; leave fully dark texels dark.
 from scipy.ndimage import gaussian_filter
 y=raw[:,:,:3]@np.array([.27,.59,.14])
 rgb+=np.clip(y-gaussian_filter(y,1.25),-25,25)[:,:,None]*.38
 raw[:,:,:3]=np.clip(rgb,0,255)
 if not chart['alpha']:raw[:,:,3]=255
 return Image.fromarray(np.rint(raw).astype('uint8')).resize((sz,sz),Image.Resampling.LANCZOS)
def atlas(tx,size):
 assert tx['key'] in charts,tx['source_path']
 return material_map(tx['key'],size)
def shades(v,path,world=None):
 # Estimate occlusion from the one-ring. No runtime lighting or screen-space decals.
 pts=v['positions'].astype(float);n=v['normals'].astype(float)
 edges=v['triangles'].reshape(-1,3)
 a,b=edges.ravel(),np.roll(edges,1,axis=1).ravel()
 edge=pts[b]-pts[a];edge/=np.maximum(1e-8,np.linalg.norm(edge,axis=1))[:,None]
 k=np.sum(edge*n[a],axis=1)
 crease=np.bincount(a,weights=np.maximum(k-.05,0),minlength=len(n))/np.maximum(1,np.bincount(a,minlength=len(n)))
 if world is not None:
  n=n@np.linalg.inv(world[:3,:3])
  n/=np.maximum(np.linalg.norm(n,axis=1),1e-9)[:,None]
  illumination=np.clip(n@np.array([-.25,.94,-.21]),-1,1)
  shade=.74+.26*illumination
 else:
  shade=.80+.16*abs(n[:,1])-.065*n[:,0]
 if 'dealer hand' in path.split('/')[-1]:shade*=.72
 if 'dealer head crushed' in path:shade*=.63
 if 'screen' in path or 'blinker' in path:shade=np.maximum(shade,1)
 shade*=1-np.minimum(crease*.52,.35)
 return np.clip(np.rint(v['colors'][:,:3]*shade[:,None]*128),0,255)

def matrix(a):
 m=np.eye(4);m[:3,:3]=np.array(a[:9]).reshape(3,3);m[:3,3]=a[9:];return m
def shell_light(v,variant,metal):
 # Project the original multi-view material captures onto the matching mesh in local space.
 from scipy.ndimage import distance_transform_edt,gaussian_filter
 w=matrix(data['placement'])
 xyz=v['positions']@w[:3,:3].T+w[:3,3]
 normal=v['normals']@np.linalg.inv(w[:3,:3])
 normal/=np.maximum(1e-6,np.linalg.norm(normal,axis=1))[:,None]
 total=np.zeros((len(xyz),3));weights=np.zeros(len(xyz))
 for row in data['views']:
  cam=matrix(row['camera'])
  uv=((xyz-cam[:3,3])@cam[:3,:2])*[256/1.4,-256/1.4]+127.5
  x,y=np.rint(uv).clip(0,255).astype(int).T
  tag=variant+'_'+str(row['index'])
  img=np.asarray(Image.open(D/(tag+'.png')).convert('RGB'),float)
  ids=np.asarray(Image.open(D/(tag+'_id.png')).convert('RGB'))
  mask=ids.min(2)>240 if metal else ((ids[:,:,0]>240)&(ids[:,:,1]<15))
  if not mask.any():continue
  dist,nearest=distance_transform_edt(~mask,return_indices=True)
  strength=np.maximum(normal@cam[:3,2],0.)**3/(1+dist[y,x])
  # Average in the same surface only, without contaminating the rim with the background.
  blur=gaussian_filter(img[tuple(nearest)],(2,2,0))
  total+=blur[y,x]*strength[:,None];weights+=strength
 rgb=total/np.maximum(weights[:,None],1.e-6)
 rgb[weights<1e-5]=data['samples']['brass' if metal else variant][2]
 if metal:
  # Brass detail remains in its UV map. The vertices carry only the directional response.
  tex=atlas(v['texture'],128)
  avg=np.array(tex.convert('RGB'),float).mean((0,1))
  return np.clip((rgb*.82+np.array(data['samples']['brass'][3])*.18)*128/avg,24,239),tex
 # The original painted body is untextured. Keep the game's two color variants readable at LCD scale.
 color=np.array([1.,.28,.29] if variant=='live' else [.29,.5,1.])
 luma=np.mean(rgb,axis=1,keepdims=True)
 rgb=.78*rgb+.22*(color/color.mean())*np.maximum(luma,75)
 return np.clip((rgb+6)*.5,0,127.5),None

