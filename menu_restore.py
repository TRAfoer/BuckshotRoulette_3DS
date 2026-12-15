"""Bake the original menu shell rings into the existing EXT5 title format."""
from pathlib import Path
import numpy as np, json, struct, base64, hashlib
from PIL import Image
from functools import lru_cache
from mesh_stream import tiled
P=Path(__file__).resolve().parent
out=P/'intermediate/r28title'
from workspace_paths import N, NDS
DS=N/'nitrofs_independent_layers_release/menu3d.bin'
atlas=P/'cia/out'
poses=NDS/'.work/menu3d_2026-12-05/assets_work/source_poses.json'
source=NDS/'nds_single_player_assets/build/native_sources/c00_menu.json'
cfg=json.loads(poses.read_bytes())
scene=json.loads(source.read_bytes())
assert hashlib.sha256(source.read_bytes()).hexdigest()==cfg['source_json_sha256']
def surf(num):
 pose=next(i for i in cfg['periodic_instances'] if i['kind']==('red' if num==1 else 'blue') and i['source_mesh']==28)
 h=np.array(pose['source_shell_affine'])
 for j in (0,num):
  s=scene['resources'][28]['props']['_surfaces'][j]
  raw=base64.b64decode(s['vertex_data']['base64']); count=s['vertex_count']
  v=np.ndarray((count,3),dtype='<f4',buffer=raw,strides=(len(raw)//count,4)).astype(float)
  u=np.frombuffer(base64.b64decode(s['attribute_data']['base64']),dtype='<f4').reshape(-1,2).astype(float)
  t=np.frombuffer(base64.b64decode(s['index_data']['base64']),dtype='<u2').reshape(-1,3)
  p=(v-h[:,3])@h[:,:3]
  keep=(p[:,2]>-.001)&(p[:,2]<1.147)&(np.linalg.norm(p[:,:2],axis=1)<.195)
  sel=t[keep[t].all(axis=1)]
  yield p,u,sel

def rings(mat,detailed):
 metal,body=surf(mat)
 # The first red instance uses the original 12 radial samples. Keep the
 # narrow collar and the original body transition. Collapse coplanar seams.
 a=np.arange(12)*np.pi/6
 d=np.stack([np.cos(a),np.sin(a),a*0],1)
 w=np.array([0,0,1])
 v=[];uv=[];tags=[];nr=[]
 def ring(src,r,z):
  p,tex,t=src
  sample=d*r+w*z
  err=np.linalg.norm(p[None]-sample[:,None],axis=2)
  pts=p[err.argmin(1)]
  assert np.max(err.min(1))<.0005
  return pts
 rim0=ring(metal,.19421,0)
 rim1=ring(metal,.19421,.0396)
 neck=ring(metal,.1645,.0396)
 seam=ring(metal,.16468,.280773)
 end=ring(body,.16528,1.145288)
 for i in range(12):
  j=(i+1)%12
  for k,(r,s) in enumerate([(rim0,rim1),(rim1,neck),(neck,seam),(seam,end)]):
   if k<2 and not detailed:continue
   pts=np.array([r[i],r[j],s[j],s[i]])
   norm=np.array([d[i],d[j],d[j],d[i]]) if k!=1 else np.tile(w,(4,1))
   p,tex,t=body if k==3 else metal
   # Select the original island at UV splits through the triangle centroid.
   q=t[np.argmin(np.linalg.norm(p[t].mean(1)-pts.mean(0),axis=1))]
   dist=np.linalg.norm(p[None]-pts[:,None],axis=2)
   key=np.argmin(dist+np.linalg.norm(tex-tex[q].mean(0),axis=1)*.045,1)
   uv4=tex[key]
   if k==2 and not detailed: pts[:2]=rim0[[i,j]]
   for idx in [[0,1,2],[0,2,3]]:
    v.append(pts[idx]);nr.append(norm[idx]);uv.append(uv4[idx]);tags.append(k)
 for tag,(src,ringpts,z,ns) in enumerate([(metal,rim0,0,-w),(body,end,1.145288,w)],4):
  p,tex,t=src
  ids=np.unique(t[np.all(abs(p[t,2]-z)<.001,1)])
  ids=ids[np.linalg.norm(p[ids,:2],axis=1)>.16]
  if len(ids)!=12:
   ids=ids[np.argsort(np.linalg.norm(p[ids,:2],axis=1))[-12:]]
  key=ids[np.linalg.norm(p[ids][None]-ringpts[:,None],axis=2).argmin(1)]
  for i in range(1,11):
   tri=[0,i,i+1] if tag==5 else [0,i+1,i]
   v.append(ringpts[tri]);nr.append(np.tile(ns,(3,1)));uv.append(tex[key[tri]]);tags.append(tag)
 return np.asarray(v),np.asarray(nr),np.asarray(uv),np.asarray(tags)

def visible(xyz,shift):
 # Facing and all frustum planes vary linearly with one waterfall phase.
 # Reject only when a face cannot reach either LCD over the complete loop.
 x,y,z=xyz.transpose(2,0,1)
 n=np.cross(xyz[:,1]-xyz[:,0],xyz[:,2]-xyz[:,0])
 a=(n*xyz[:,0]).sum(1)
 f=120/np.tan(np.pi*54/360)
 def frustum(left,top,bottom):
  lo=np.zeros(len(n));hi=np.ones(len(n))
  def plane(v,r):
   r=np.broadcast_to(r,v.shape)
   positive=r>1.e-8;negative=r<-1.e-8
   lo[positive]=np.maximum(lo[positive],-v[positive]/r[positive])
   hi[negative]=np.minimum(hi[negative],-v[negative]/r[negative])
   lo[(~positive)&(~negative)&(v<0)]=2
  plane(-a,-n@shift)
  for direction in [[1,0,-left/f],[-1,0,-left/f],[0,1,bottom/f],[0,-1,-top/f]]:
   plane((xyz@direction).max(1)+.005,shift@direction)
  return hi>=lo
 return frustum(200,120,-120)|frustum(160,-120,-360)

def title():
 data=DS.read_bytes()
 h=struct.unpack_from('<32i',data)
 p=(128+h[3]*12+h[4]*10+3)&~3
 assert data[:4]==b'MNU3'
 shift=np.array(h[12:15])/4096
 templates=[[rings(2,detail),rings(1,detail)] for detail in [False,True]]
 result=[]
 for i in range(h[5]):
  inst=struct.unpack_from('<16iI20H',data,p+i*108)
  m=np.array(inst[:12]).reshape(4,3)/4096.
  pos=np.array(inst[12:15])/4096
  # LOD and horizontal clearance depend on the intersected track, not the
  # starting height of a periodic copy. No pop when phase wraps through zero.
  z_at_middle=pos[2]-pos[1]*shift[2]/shift[1]
  detailed=bool(z_at_middle>-1.94)
  v,n,uv,tag=templates[detailed][inst[16]]
  xyz=v@m[:3]+m[3]
  side=1 if pos[0]>=0 else -1
  f=120/np.tan(np.deg2rad(27))
  k=120/f
  start=-(xyz[:,:,1]+k*xyz[:,:,2])/(shift[1]+k*shift[2])
  z0=xyz[:,:,2]+start*shift[2]
  clearance=np.maximum(0,(-69*z0/f-side*xyz[:,:,0]).max())
  xyz[:,:,0]+=side*clearance
  keep=visible(xyz,shift)
  if not np.any(keep):continue
  t=tag[keep]
  result.append([i,t,xyz[keep],n[keep],uv[keep],m,inst])
 return result
def tx():
 im=Image.new('RGBA',(128,128),(0,0,0,255))
 for pos,label in [((0,0),'brass'),((64,0),'red'),((0,64),'blue')]:
  tile=Image.open(atlas/f'menu_{label}.png').convert('RGB')
  tile=tile.resize((64,64),Image.Resampling.LANCZOS)
  if label=='blue':
   c=np.asarray(tile).astype(float)
   c=(c*.22+c.mean(2,keepdims=True)*.78)*[1,.85,.78]
   tile=Image.fromarray(c.astype('u1'))
  im.paste(tile,pos)
 return im

def stream():
 groups=title()
 im=tx()
 vbo=[]
 for i,t,xyz,n,uv,m,inst in groups:
  plastic=(t==3)|(t==5)
  tc=(uv*63+.5)/128.
  tc[plastic]+=([.5,0] if inst[16] else [0,.5])
  nor=n@m[:3];nor/=np.linalg.norm(nor,axis=2,keepdims=True)
  normal=nor@[-.43,.66,.615]
  rim=np.maximum(0,nor@[.81,.46,-.35])
  spec=np.maximum(0,nor@[-.26,.38,.885])**18
  intensity=.25+.55*np.maximum(0,normal)+.26*rim**6+.53*spec
  intensity[plastic]*=.86
  colors=intensity[:,:,None]*np.array([177.,156.,159.])
  colors[t==0]*=1.18
  colors[t==1]*=.69
  buf=np.zeros((len(t)*3,8),'<i2')
  buf[:,:3]=np.rint(xyz.reshape(-1,3)*1024)
  buf[:,3]=1
  buf[:,4:6]=np.rint(tc.reshape(-1,2)*2048)
  buf[:,5]=2048-buf[:,5]
  buf.view('u1')[:,12:15]=np.rint(np.clip(colors.reshape(-1,3),0,255))
  buf.view('u1')[:,15]=255
  vbo.append(buf)
 return im,np.vstack(vbo)

def encode(baseline):
 tex,vbo=stream()
 assert baseline[:4]==b'EXT5'
 magic,count,groups,size=struct.unpack_from('<4sIII',baseline)
 assert count==groups==2 and struct.unpack_from('<HH',baseline,16)==(128,128)
 lbl=baseline[16+32772:16+2*32772]
 assert struct.unpack_from('<HH',lbl)==(128,128)
 outdata=struct.pack('<4sIII',b'EXT5',2,2,len(vbo)+6)+tiled(tex)+lbl
 outdata+=struct.pack('<6I',0,0,len(vbo),1,1,6)+vbo.tobytes()+baseline[-96:]
 return outdata

def preview(blob,phase=0):
 from verify import raster
 rgb=np.zeros((240,400,3),dtype='u1')
 depth=np.zeros((240,400));owner=np.full((240,400),-1)
 n=struct.unpack_from('<I',blob,12)[0]-6
 v=np.frombuffer(blob,'<i2',8*n,16+32772*2+24).reshape(-1,8)
 tex=np.asarray(tx())
 xyz=v[:,:3]/1024+np.array([0,-4.97021484,.787109375])*phase
 xyz[:,2]*=-1
 pts=np.column_stack([xyz,v[:,4:6]/2048,v.view('u1')[:,12:16]/255])
 raster(rgb,depth,owner,0,pts,np.arange(len(v),dtype='i'),tex,0,120/np.tan(np.deg2rad(27)),.05,100.,np.array([255]*3+[0]*3,'u1'),None)
 graded=np.rint(np.floor(rgb.astype(float)*7/255)*255/7).astype('u1')
 Image.fromarray(graded).save(out/f'preview{phase}.png')

if __name__=='__main__':
 out.mkdir(parents=True,exist_ok=True)
 blob=encode((P/'romfs/title.bin').read_bytes())
 (out/'title.bin').write_bytes(blob)
 print(len(blob))
 def digest(data):return hashlib.sha256(data).hexdigest()
 src=[DS,source,poses]+[atlas/f'menu_{k}.png' for k in ('brass','red','blue')]
 _,maps,batches,vertices=struct.unpack_from('<4sIII',blob)
 assert maps==2 and batches==2 and vertices<=23238
 q=np.frombuffer(blob,'<i2',(vertices-6)*8,16+32772*2+24).reshape(-1,8)
 # Once a point enters the upper screen, its horizontal distance from
 # the centre can only increase. The clearance includes both LCDs.
 x,y,z=q[:,:3].T/1024
 f=120/np.tan(np.deg2rad(27))
 v=np.frombuffer(DS.read_bytes(),'<i4',3,48)/4096
 start=np.maximum(0,-(y+120/f*z)/(v[1]+120/f*v[2]))
 edge=float((f*abs(x)/-(z+v[2]*start)).min())
 assert edge>68
 report=dict(sha256=digest(blob),bytes=len(blob),vertices=vertices,triangles=vertices//3,
             maps=maps,batches=batches,minimum_offset_px=edge,radial_segments=12,old_segments=6,
             shift_q12=(v*4096).astype(int).tolist(),title_texture=digest(blob[16+32772:16+2*32772]),
             title_plane=digest(blob[-96:]),sources={f.relative_to(P.parent).as_posix():digest(f.read_bytes()) for f in src})
 (out/'title.json').write_text(json.dumps(report,indent=2)+'\n')
 for phase in [0,.25,.5,.75]:preview(blob,phase)
