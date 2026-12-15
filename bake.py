"""Fit static vertex light using the project's aligned, graded 400x240 shots.
The native runtime receives material maps and world vertices, no view images."""
from test_walk import *
from scipy.sparse import csr_matrix
from scipy.ndimage import gaussian_filter
OUT=P/'intermediate'
src=B/'godot'
shots=('entrance','bathroom','corridor','enemy','home')
states=(3,0,1,3,3)
for j,(name,d) in enumerate(zip(shots,states)):
 img=frame(spawn[j],choose(spawn[j],d))
 Image.fromarray(img).save(B/(name+'_old.png'))

# Restore warmth in the material responses before multiplying by the light bake.
tile=bytearray(embedded('textures.bin'))
offset=8
for j,t in enumerate(tex):
 w,h,a,size=struct.unpack_from('<4I',tile,offset);offset+=16
 if j!=0:
  rgb=t[:,:,:3].astype(float)
  y=rgb@np.array([.27,.59,.14])
  rgb=.27*rgb+.73*y[:,:,None]
  rgb=np.clip(rgb*[1.04,1.00,.96]+[15,14,14],0,255)
  m=np.array([15,15,15] if a else [31,63,31])
  r,g,b=np.rint(rgb*m/255).astype(np.uint16).transpose(2,0,1)
  z=(r<<12)|(g<<8)|(b<<4)|(t[:,:,3].astype(np.uint16)//17) if a else (r<<11)|(g<<5)|b
  t[:,:,:3]=(np.stack((r,g,b),2)*255//m).astype('uint8')
  yy,xx=np.indices((h,w))
  k=(yy//8*(w//8)+xx//8)*64
  for bit in range(3):k+=(((xx>>bit)&1)+2*((yy>>bit)&1))<<(2*bit)
  np.frombuffer(tile,dtype='<u2',count=w*h,offset=offset)[k]=z
 offset+=size
assert offset==len(tile)
(OUT/'textures.bin').write_bytes(tile)

# Fit only low-frequency light and colour. Discard outliers such as cursor brackets.
blocks=[];targets=[]
groupsMoving={69,71,80,82,117,121,136}
# The hidden playing surface and underlit prop backs require extra lighting samples.
# The held-out 960x540 reference and HUD are never sampled as textures.
from machine import mx
from use_policy import visual_actor,native
a=visual_actor(native('c01_p24_a013'),.65)
orig=json.loads((P/'support/walk/intermediate/raw.json').read_bytes())['views'][0]['draws']
m=np.eye(4);m[:3]=np.asarray(next(d['world'] for d in orig if d['path']==a['mesh_paths'][0])).T
move=mx(a['states'][0]['world_transform'])@np.linalg.inv(m)
moving=np.unique(np.hstack([ids[d[4]:d[4]+d[5]] for i,d in enumerate(draws) if i in groupsMoving]))
atRest=xyz[moving].copy()
def extraShot(lifted):
 tr=np.full((240,400,12),-1.,'f')
 if lifted:xyz[moving]=atRest@move[:3,:3].T+move[:3,3]
 ls=[j for j in choose(spawn[4],3) if lifted or j not in groupsMoving]
 img=frame(spawn[4],ls,trace=tr,graded=True)
 xyz[moving]=atRest
 return img,tr
import lenses
wait=lenses.sample('14_a004')[-1,:6].copy()
trace=np.full((240,400,12),-1.,'f')
frame(wait,choose(wait,1),trace=trace,graded=True)
valid=trace[:,:,0]>=0
target=np.asarray(Image.open(src/'corridor_wait_continuous.png').convert('RGB'),float)
blocks.append(trace[valid])
targets.append(gaussian_filter(target,(.44,.44,0))[valid])
tableGroups=[73,81,90,93,98,118,120,127,132,134]
def clean(name):
 return np.asarray(Image.open(src/(name+'_clean_continuous.png')).convert('RGB'),float)
for name in ['empty','lifted']:
 img,hit=extraShot(name=='lifted')
 target=clean('home') if name=='empty' else np.asarray(Image.open(src/'lifted_continuous.png').convert('RGB'),float)
 what=hit[:,:,11]
 keep=np.isin(what,list(groupsMoving) if name=='lifted' else tableGroups)
 targets.append(gaussian_filter(target,(.48,.48,0))[keep]+1.)
 blocks.append(hit[keep])

for j,(name,d) in enumerate(zip(shots,states)):
 target=np.asarray(Image.open(src/(name+'_continuous.png')).convert('RGB'),float)
 hit=np.full((240,400,12),-1.,'f')
 img=frame(spawn[j],choose(spawn[j],d),trace=hit)
 keep=(hit[:,:,0]>=0)
 fitted=gaussian_filter(target,(.55,.55,0))
 if name in ('enemy','entrance','home'):
  # Never use a prop silhouette or cast shadow to calibrate table lighting.
  # Blur before selecting by material, to avoid carrying dark pixels across the mask.
  desk=np.isin(hit[:,:,11],tableGroups)
  if name=='home':keep &= ~desk
  else:fitted[desk]=gaussian_filter(clean(name),(.55,.55,0))[desk]
 targets.append(fitted[keep]+.9)
 blocks.append(hit[keep])
h=np.vstack(blocks)
want=np.vstack(targets)
A=csr_matrix((h[:,3:6].ravel().astype(float),h[:,:3].ravel().astype('i'),np.arange(0,len(h)*3+1,3)),shape=(len(h),nv))
# Alternate lighting and UV albedo fits. Multiple shots and all instances
# share the same texels. Limit deviations on seams, text and high-contrast edges.
start=np.cumsum([0]+[t.shape[0]*t.shape[1] for t in tex])
idsByGroup=np.asarray([r[0] for r in draws])
tid=idsByGroup[h[:,11].astype(int)]
tx=start[tid]+h[:,10].astype(int)*np.asarray([t.shape[1] for t in tex])[tid]+h[:,9].astype(int)
unique,idx=np.unique(tx,return_inverse=True)
idx=idx.ravel()
base=np.vstack([t[:,:,:3].reshape(-1,3) for t in tex]).astype(float)
source=base[unique].copy()
surface=source.copy()
texels=surface[idx]*2.
assert (texels==h[:,6:9]*2.).all()

prior=np.clip(color[:,:3]*[.61,.53,.43]+.035,0,1)
prior[rooms==1]*=[.76,.99,1.12]
tri=ids.reshape(-1,3)
vtx=tri.ravel();other=np.roll(tri,1,axis=1).ravel()
graph=csr_matrix((np.ones(len(vtx)),(vtx,other)),shape=(nv,nv))
graph=graph+graph.T
degree=np.maximum(graph.sum(axis=1).A,1)
shade=prior.copy()
for stepnum in range(24):
 if stepnum in [6,11,15,19,23]:
  light=(A@shade)*2.
  res=want-light*texels*.5
  conf=np.minimum(1.,34./(np.max(abs(res),axis=1)+.01))**2
  for c in range(3):
   den=np.bincount(idx,weights=conf*light[:,c]**2)
   num=np.bincount(idx,weights=conf*light[:,c]*(want[:,c]-source[idx,c]*light[:,c]))
   surface[:,c]=np.clip(source[:,c]+np.clip(num/(den+.5),-42,42),0,255)
  texels=surface[idx]*2.
 residual=want-(A@shade)*texels
 weight=np.minimum(1,42/(np.abs(residual)+.01))
 denom=A.T@(weight*texels**2)
 neighbor=(graph@shade)/degree
 step=(A.T@(weight*residual*texels)+11000*(neighbor-shade)+1550*(prior-shade))/(denom+12550)
 shade=np.clip(shade+step*.85,.006,1.)
# Save only tiled material maps and vertex lighting. The source views are offline references.
base[unique]=surface
offset=8
for j,t in enumerate(tex):
 w,h,a,size=struct.unpack_from('<4I',tile,offset);offset+=16
 if j:
  rgb=base[start[j]:start[j+1]].reshape(h,w,3)
  # High-frequency luminance residuals measured on source materials. Keep
  # the fine mottling attached to UVs instead of applying screen noise.
  if j in (4,11,12,22,26,28,32,39,43,51,63,68,73):
   region=np.asarray(Image.open(src/('bathroom_continuous.png' if j in (11,28,39,43,73) else 'empty_continuous.png')).convert('RGB'),float)
   luma=region[:90,:160,1] if j in (11,28,39,43,73) else region[90:140,65:129,1]
   detail=(luma-gaussian_filter(luma,1.)).ravel()
   detail=detail[np.abs(detail)<11]
   rng=np.random.default_rng(j+20261213)
   rgb=np.clip(rgb+rng.choice(detail-detail.mean(),(h,w,1))*(.54 if j in (11,28,39,43,73) else .64),0,255)
  m=np.array([15,15,15] if a else [31,63,31])
  r,g,b=np.rint(rgb*m/255).astype(np.uint16).transpose(2,0,1)
  z=(r<<12)|(g<<8)|(b<<4)|(t[:,:,3].astype(np.uint16)//17) if a else (r<<11)|(g<<5)|b
  t[:,:,:3]=(np.stack((r,g,b),2)*255//m).astype('uint8')
  yy,xx=np.indices((h,w));k=(yy//8*(w//8)+xx//8)*64
  for bit in range(3):k+=(((xx>>bit)&1)+2*((yy>>bit)&1))<<(2*bit)
  np.frombuffer(tile,dtype='<u2',count=w*h,offset=offset)[k]=z
 offset+=size
(OUT/'textures.bin').write_bytes(tile)
# Preserve small variations left by the original AO and direct-light pass.
shade=np.rint(shade*255).astype('u1')
# Paper is parked above the set before signing. Give it its own lit stock.
for j,d in enumerate(draws):
 if d[0]==48:
  shade[d[6]:draws[j+1][6]]=[137,118,101]
color[:,:3]=shade/255.
raw=bytearray(world)
np.frombuffer(raw,'u1',count=nv*16,offset=160+52*nd).reshape(nv,16)[:,12:15]=shade
(OUT/'world.bin').write_bytes(raw[:160+nd*52+nv*16])
for j,(name,d) in enumerate(zip(shots,states)):
 img=frame(spawn[j],choose(spawn[j],d),graded=True)
 q=np.rint(np.floor(img.astype(float)*7/255)*255/7).astype('u1')
 Image.fromarray(q).save(B/(name+'_grade.png'))
for name in ['empty','lifted']:
 img,_=extraShot(name=='lifted')
 Image.fromarray(np.rint(np.floor(img.astype(float)*7/255)*255/7).astype('u1')).save(B/(name+'_grade.png'))
img=frame(wait,choose(wait,1),graded=True)
Image.fromarray(np.rint(np.floor(img.astype(float)*7/255)*255/7).astype('u1')).save(B/'corridor_wait_grade.png')
print('fit',len(want),'surface samples',nv,'vertices')
