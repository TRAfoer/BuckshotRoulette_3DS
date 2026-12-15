"""Generate visibility lists and native transforms. No frame colours in the route."""
from test_walk import *
from collections import Counter
OUT=P/'intermediate'
base=P/'support/walk/intermediate'
from workspace_paths import N
samples=N/'build/full_samples'
def readclip(key):
 return json.loads((samples/('c01_p'+key+'.json')).read_bytes())
# Per-triangle membership survives reordering and vertex deduplication.
raw=json.loads((base/'raw.json').read_bytes())['views'][0]['draws']
surfaces=json.loads((base/'surfaces.json').read_bytes())
names=json.loads((base/'names.json').read_bytes())
from decks import nodes,generate,lifts
generate(P,raw)
parts=np.zeros(ni//3,'i')
for gi,ns in enumerate(names):
 mat,flags,room,door,start,n,off,*_=draws[gi]
 def role(path):
  # Bottle and its duplicate prop share draw calls. Mark the animated
  # instance only, before the visibility pass, so the sink behind it survives.
  if path=='restroom_CLUB/pill bottle main':return 19
  if '/defib cutter parent_' in path:return 18
  if path in lifts:return 16+lifts.index(path)
  if path in nodes:return 4+nodes.index(path)
  return 1 if 'shotgun main parent/' in path else 2 if path.endswith('/release form on table') else 3 if 'dealer head mesh' in path else 0
 if len(set(map(role,ns)))==1:
  parts[start//3:(start+n)//3]=role(ns[0])
  continue
 left=start//3
 available=[s for s in surfaces if s['path'] in ns and s['mat']==mat and (s['flags']&15)==(flags&15) and (not door or s['door']==(1 if door&1 else 2))]
 for path in ns:
  s=next(s for s in available if s['path']==path)
  available.remove(s)
  part=role(path)
  parts[left:left+s['triangles']]=part
  left+=s['triangles']
 assert left==(start+n)//3,(gi,left,(start+n)//3)
assert int((parts==19).sum())==372
print('actor triangles',Counter(parts),flush=True)
def mx(arr):
 m=np.eye(4);m[:3,:3]=np.array(arr[:9]).reshape(3,3);m[:3,3]=arr[9:]
 return m
def track(name,clip,path):
 initial=np.array(next(s['world'] for s in raw if s['path']==path))
 m=np.eye(4);m[:3,:]=initial.T
 data=readclip(clip);slot=data['mesh_paths'].index(path)
 matrices=[(mx(s[slot]['world_transform'])@np.linalg.inv(m))[:3].flatten() for s in data['mesh_frames']]
 return 'static const float '+name+'[][12]={\n'+''.join('{'+','.join(format(v,'.8g') for v in row)+'},\n' for row in matrices)+'};\n'
mainpath=readclip('24_a013')['mesh_paths'][0]
tracks=''.join(track(n,'24_a'+k,mainpath) for n,k in [('raisePlayer','013'),('playerOther','015'),('playerSelf','016'),('raiseDealer','009'),('restoreTable','003'),('dealerOther','006'),('dealerSelf','007')])
tracks+=''.join(track(n,'39_a'+k,mainpath) for n,k in [('drinkPose','003'),('inspectPose','009'),('cutPose','007')])
tracks+=track('contract','02_a001','signature machine2/release form on table')
(B/'motion.h').write_text(tracks)
import lenses
lenses.write()
out=lenses.sample('14_a004')
inside=lenses.sample('14_a003')
bath=lenses.sample('14_a005')
nearViews,wideViews=lenses.tableViews()
paths=[('bath',bath,lambda i:0,len(bath)),('pills',lenses.sample('14_a002'),lambda i:0,16),('exit',out,lambda i:0,16),
       ('corridor',out[-1:],lambda i:1,1),('enter',inside,lambda i:1,16),
       ('table',nearViews,lambda i:3,len(nearViews)),('focus',wideViews,lambda i:3,len(wideViews)),
       ('pad',lenses.pad[None],lambda i:3,1),('donor',lenses.donor[None],lambda i:3,1)]
areas=('table','focus','pad','donor')
# Make a clean static visibility buffer. All actors are submitted separately.
indices=ids.reshape(-1,3)
smoker=np.zeros(len(indices),bool)
for g in (23,29):
 assert all(p.startswith('smoking dude/') for p in names[g])
 k,n=draws[g][4:6]
 smoker[k//3:(k+n)//3]=True
static=(parts==0)|((parts>=4)&(parts<19))
traces=indices.copy()
traces[~static,:]=traces[~static,:1]
idx=traces.ravel()
alpha=np.zeros(len(indices),bool)
for m,flags,room,door,k,n,off,*_ in draws:
 if flags&1:alpha[k//3:(k+n)//3]=True
scale=120/math.tan(fov*math.pi/360)
basis=np.zeros((3,3),'f')
lookup=np.array([128,128,128,0,0,0],'u1')
def render(cam,ls,keep=None):
 app.coords(cam.ctypes.data,basis.ctypes.data)
 v=np.column_stack([(xyz-cam[:3])@basis.T,uv,color])
 img=np.full((240,400,3),[16,12,10],dtype=np.uint8)
 depth=np.zeros((240,400),np.float64)
 owner=np.full((240,400),-1,np.int32)
 for i in ls:
  tid,flags,sector,door,first,n,*_=draws[i]
  segment=idx[first:first+n]
  if keep is not None:segment=segment.reshape(-1,3)[keep[first//3:(first+n)//3]].ravel()
  if len(segment):raster(img,depth,owner,first//3,v,segment,tex[tid],flags,scale,near,far,lookup,None)
 return owner,img

points=[];batches=[];stream=bytearray();details=[];header=''
def emit(gi,part,arr):
 if not len(arr):return
 assert arr.min()>=0 and arr.max()<65536 and arr.size<=65535
 if len(stream)%4:stream.extend(bytes(2))
 batches.append((gi,part,arr.size,len(stream)//2))
 stream.extend(arr.astype('<u2').tobytes())
for name,poses,doorstate,size in paths:
 print('bake',name,len(poses),flush=True)
 header+=f'#define CAM_{name.upper()} {len(points)}\n#define LEN_{name.upper()} {len(poses)}\n'
 # The slot lids and central flap move only at the table. For this
 # bucket, compute visibility with the lids removed to include the well.
 if name in areas:
  static=parts==0
  traces[~static,:]=traces[~static,:1]
 else:
  # The idle skeleton changes silhouette and disappears in endless mode.
  # Measure the wall through it, then keep both complete moving meshes.
  static=((parts==0)|((parts>=4)&(parts<19)))&~smoker
  traces[static]=indices[static]
  traces[smoker]=indices[smoker,:1]
 for start in range(0,len(poses),size):
  subset=poses[start:start+size]
  refs=[];used=np.zeros(len(indices),bool);allowed=np.zeros_like(used)
  draws_in=set();order=[]
  for j,pose in enumerate(subset):
   c=pose[:6].copy()
   scale=120/math.tan(float(pose[6])*math.pi/360)
   state=doorstate(start+j)
   ls=choose(c,state,0)
   # Leave the moving doorway empty for the entire trip. Render the
   # actual hinged door in the depth buffer, including both endpoints.
   if name in ('bath','pills','exit'):ls=[g for g in ls if draws[g][3] not in (2,3)]
   if name in ('corridor','enter'):ls=[g for g in ls if draws[g][3] not in (4,5)]
   if name in areas:
    ls=[g for g in ls if draws[g][2]==2 or any('Cube_120_CLUB' in s for s in names[g])]
   if name in ('pad','donor'):
    ls=[g for g in ls if any(s.startswith('tabletop parent/') or 'table under blocker' in s for s in names[g])]
   # The desk can move. All visibility here is measured with lids removed.
   own,ref=render(c,ls)
   used[own[own>=0]]=True
   for g in ls:
    draws_in.add(g)
    k,n=draws[g][4:6]
    allowed[k//3:(k+n)//3]=True
   refs.append((c,ls,ref,state,scale))
  # Preserve neighbours at silhouettes and coplanar seams, and all transparent surfaces.
  vertexOK=np.zeros(nv,bool);vertexOK[indices[used]]=True
  keep=allowed & static & (alpha | vertexOK[indices].any(1))
  if (allowed&smoker).any():keep|=smoker
  # Each phase retains only the remote door in the static scene.
  for state in sorted(set(r[3] for r in refs)):
   startBatch=len(batches)
   actors=name in areas or (name=='enter' and subset[-1][0]>-46)
   count=Counter()
   for gi,(mat,flags,room,door,k,n,offset,*_) in enumerate(draws):
    if door and (state>>(door//2-1))&1!=door&1:continue
    sl=slice(k//3,(k+n)//3)
    for part in ([*range(4+len(nodes)),16,17,18] if name in areas else range(4)):
     if part==18 and name in ("pad","donor"):continue
     if part and (not actors or (name in ("pad","donor") and part in (2,3))):continue
     selected=(parts[sl]==part) if part else keep[sl]
     faces=indices[sl][selected]-offset
     if len(faces):
      emit(gi,part,faces)
      count[room]+=len(faces)
   for c,ls,ref,s,scale in refs:
    if s!=state:continue
    actual=render(c,ls,keep)[1]
    assert not np.any(actual!=ref),(name,start,np.sum(actual!=ref))
    points.append((*c,startBatch,len(batches)-startBatch))
    details.append(dict(stage=name,frustum=stats(ls),previous=stats(choose(c,s)),submitted=sum(count.values()),by_room=dict(count),calls=len(batches)-startBatch))
 assert len(points)==len(details)
 print(name,details[-1],flush=True)
(B/'route.h').write_text(header+f'#define POSES {len(points)}\n#define BATCHES {len(batches)}\n#define INDICES {len(stream)//2}\n')
with (OUT/'route.bin').open('wb') as f:
 for row in points:f.write(struct.pack('<6f2I',*row))
 for row in batches:f.write(struct.pack('<4I',*row))
 f.write(stream)
(B/'route.json').write_text(json.dumps(details,indent=1))
print(len(points),len(batches),len(stream))
# Both eyes use the same padded route, including while the slider is moving.
import eye_guard
eye_guard.update(eye_guard.generate())
