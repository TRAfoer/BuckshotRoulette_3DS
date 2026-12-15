"""Compile the project's native Godot prop, hand and head samples into shared GPU meshes + transform tracks."""
from machine import *
import use_policy as player, dealer_motion_policy as dm
from play_visual_policy import ITEM_ROWS,DEALER_CUT
from head_handoff import blend_head
from PIL import Image
import struct,hashlib,paint
from functools import lru_cache

OUT=P/'build'
bank=N/'nitrofs_independent_layers_release'
catalog=load_catalog()
textures=[];lookup={};vertices=[];surfaces=[];ranges=[(0,0)]
frames=[];commands=[];reels={};mesh_cost={};ids={}
name='res://scenes/main.tscn'

def tiled(im):
 a=np.asarray(im.convert('RGBA'),dtype=np.uint16)
 h,w=a.shape[:2];y,x=np.indices((h,w))
 k=(y//8*(w//8)+x//8)*64+sum((((x>>j)&1)+2*((y>>j)&1))<<(j*2) for j in range(3))
 r,g,b,z=a.transpose(2,0,1)
 out=np.empty(h*w,'<u2')
 out[k]=((r>>3)<<11)|((g>>3)<<6)|((b>>3)<<1)|(z>>7)
 return struct.pack('<HH',w,h)+out.tobytes()

def image_id(tx):
 key=tx['image_path'] if tx else ''
 if key not in lookup:
  # Preserve lettering, surface markings and tiny switches in the hand camera.
  detail=('phone2.png','box front','label new','texture corrected','inverter.png','no text','blister pack','handcuffs.png')
  size=(256 if any(k in tx['source_path'] for k in detail) else 128) if tx else 8
  im=paint.atlas(tx,size) if tx else Image.new('RGBA',(8,8),'white')
  lookup[key]=len(textures)
  textures.append(tiled(im.resize((size,size),Image.Resampling.LANCZOS)))
 return lookup[key]

@lru_cache(None)
def bind(path,container=name,orientation=None):
 mesh=find_mesh(container,path)
 assert mesh,path
 base=len(surfaces)
 total=0
 for j in range(len(mesh['surfaces'])):
  options=catalog['geometry'][mesh['geometry_key']]['surfaces'][j]['lods']
  budget=430 if 'dealer hand ' in path.split('/')[-1] else 300
  if container!=name:budget=152
  if path.endswith('dealer head crushed'):budget=1450 if j==0 else 475
  for level in range(len(options)):
   surf=load_surface(mesh,j,level)
   if len(surf['triangles'])<=budget:break
  inds=surf['triangles'].ravel()
  if not len(inds):continue
  pos=surf['positions'];uv=surf['uvs']
  # Quantize each surface in its own space. Fold the reconstruction into the GPU scale.
  scale=2**np.ceil(np.log2(max(.002,abs(pos).max()/32500)))
  v=np.zeros((len(pos),8),'<i2');v[:,:3]=np.rint(pos/scale);v[:,3]=1
  st=(uv-np.floor(uv.mean(axis=0)))*2048
  st[:,1]=2048-st[:,1]
  v[:,4:6]=np.rint(st).clip(-32767,32767)
  world=None if orientation is None else np.asarray(orientation).reshape(4,4)
  v.view('u1')[:,12:15]=paint.shades(surf,path,world)
  v.view('u1')[:,15]=255
  surfaces.append((image_id(surf['texture']),sum(map(len,vertices)),len(inds),float(scale)))
  vertices.append(v[inds]);total+=len(inds)//3
 k=len(ranges)
 ranges.append((base,len(surfaces)-base))
 mesh_cost[k]=total;ids[path]=k
 return k

# Head look/prop rotations pivot under the armature, several world units below the root.
node={n['path']:n['props'] for n in nodes}
arm=mx(node[dm.HEAD_RIG+'/Armature']['transform']['data'])@mx(node[dm.HEAD_SKELETON]['transform']['data'])
rig0=mx(player.idle_frames()[0]['head']['local_transforms'][dm.HEAD_RIG])
def hmat(h,bob=False):
 d=h['local_transforms']
 return mx(d[dm.HEAD_ROOT])@(mx(d[dm.HEAD_RIG]) if bob else rig0)@arm@mx(d[dm.HEAD])
# Only the independent two-second loop contributes this vertical offset.
bob=np.array([(hmat(f['head'],True)-hmat(f['head']))[:3,3] for f in player.idle_frames()])
assert np.abs(bob[:,[0,2]]).max()<1e-5 and len(bob)==60
baseHead=np.linalg.inv(hmat(player.idle_frames()[0]['head']))
def frame(h=None,actors=()):
 first=len(commands)
 if h is not None: commands.append((0,(hmat(h)@baseHead)[:3].ravel()))
 for a in actors:
  for path,st in zip(a['mesh_paths'],a['states'],strict=True):
   if path in (player.CUT_PIECE,DEALER_CUT):continue # rendered by the table segment track
   if not st['visible'] or not st.get('layers',1) or st.get('transparency',0)>=1:continue
   if not path.startswith(('player item interaction parent/','dealer hands main1/','player cuff bar/')) and path not in (dm.GRIP_LEFT,dm.GRIP_RIGHT):continue
   k=bind(path)
   commands.append((k,mx(st['world_transform'])[:3].ravel()))
 frames.append((first,len(commands)-first))
def capture(f):frame(f['head'],f['actors'])
def save(label,start,impact=0):
 n=len(frames)-start
 assert 0<n and impact<2*n,(label,n,impact)
 reels[label]=[start,n,impact]
def object_track(d):
 for f in d['frames']:capture(f)
def capture_plan(label,k):
 start=len(frames)
 plan=dm.plan_motion(dm.HAND_CLIPS[k])
 if label=='arriveCuffed':
  # The independent binding pose is still active as the return motion finishes.
  bound=dm.plan_motion(dm.HAND_CLIPS[4])['frames'][-1]['head']
  for i,f in enumerate(plan['frames'][-15:],1):
   u=i/15;f['head']=blend_head(f['head'],bound,u*u*(3-2*u))
 object_track(plan)
 save(label,start)
for i,k in enumerate([0,6,7,4,2,1,5]):
 capture_plan(['idle','arrive','arriveCuffed','bindHands','check','release','reach'][i],k)
# Handcuff hold keeps the last authored grip but lets the independent head-bob loop run.
last_hold=dm.plan_motion(dm.HAND_CLIPS[4])['frames'][-1]
import copy
start=len(frames)
for idle in player.idle_frames():
 head=copy.deepcopy(last_hold['head'])
 head['local_transforms'][dm.HEAD_RIG]=idle['head']['local_transforms'][dm.HEAD_RIG]
 frame(head,last_hold['actors'])
save('bound',start)
# These secondary clips live on a different AnimationPlayer from the dealer's hands.
for tag,k in [('playerCheck',1),('playerRelease',2)]:
 data=dm.native_sample('c01_p38_a00'+str(k))[1]
 start=len(frames)
 for states in data['mesh_frames']:
  frame(None,[dict(mesh_paths=data['mesh_paths'],states=states)])
 save(tag,start)
# Additional hand takes are in world space, including the relative movement
# of the fingers during each count. Never multiply these by the prop twice.
extra=dict(lift=dm.GUN_RAISE,insert=dm.INSERT_CLIP,ready='c01_p24_a004',
           facePlayer='c01_p24_a006',faceSelf='c01_p24_a007',
           recoverPlayer='c01_p24_a001',recoverSelf='c01_p24_a002',
           ill=dm.HAND_CLIPS[3],fly=dm.HIDDEN)
for tag,clip in extra.items():
 start=len(frames)
 p=dm.plan_motion(clip)
 if tag=='ill':
  # Release the displaced head in the hidden part of the counter pan.
  frames_ill=p['frames']
  for i in range(46,58):
   u=(i-45)/12
   frames_ill[i]['head']=blend_head(frames_ill[45]['head'],frames_ill[i]['head'],u*u*(3-2*u))
 if tag=='fly':p['frames']=p['frames'][:123]  # return branches by cuffs at 4.10 s
 object_track(p);save(tag,start)
# Alternate appearance is an independent original mesh, parented to the idle skeleton.
damaged=dm.HEAD+'/dealer head crushed'
key=bind(damaged)
base=mx(find_mesh(name,damaged)['local_transform'])
start=len(frames)
frames.append((len(commands),1))
commands.append((key,(np.linalg.inv(baseHead)@base)[:3].ravel()))
save('damaged',start)
# Transform the source item instances into the local coordinates of delivery.bin.
# Both LCDs use these meshes through intake, holding, placement and selection.
import pack_delivery as pd
manager,resources=pd.item_resources()
parent=pd.world_matrix(pd.absolute_node_path(manager['itemSpawnParent']))
take=np.frombuffer((bank/'delivery.bin').read_bytes(),'<i4',offset=208,count=9*15*12).reshape(9,15,4,3)
for i,(_,item,inst) in enumerate(pd.NAMES):
 res=resources[item]
 hand=pd.source_pose(parent,pd.vector(res['pos_inHand']),pd.vector(res['rot_inHand']),np.eye(4))
 held=np.eye(4);held[:3]=take[i,-1].T/4096
 container=f'res://instances/item_{inst}.tscn'
 nodes=[m for m in catalog['meshes'] if m['container']==container and m.get('effective_visible')]
 root=mx(next(m['world_transform'] for m in nodes if m['node_path']=='.'))
 scale=np.diag([*np.linalg.norm(root[:3,:3],axis=0),1])
 to_local=np.linalg.inv(held)@hand@scale@np.linalg.inv(root)
 first=len(commands)
 for m in nodes:
  pose=np.fromfile(P/'romfs/items.bin','<f4').reshape(2,9,8,4,3)[0,i,0]
  model=np.eye(4);model[:3]=pose.T
  k=bind(m['node_path'],container,tuple((model@to_local@mx(m['world_transform'])).ravel()))
  ids[container+'/'+m['node_path']]=k
  commands.append((k,(to_local@mx(m['world_transform']))[:3].ravel()))
 frames.append((first,len(commands)-first))
 save('stock%d'%i,len(frames)-1)
ids.pop('.',None)
print('base',reels,flush=True)
# Player items have distinct meshes before and after their authored visibility keys.
for i,(label,alias,duration,effect) in enumerate(player.ITEMS,1):
 if i==5:continue
 native=player.native(alias)
 start=len(frames)
 for j in range(round(duration*30)+1):
  if i==2 and j>=132:frame()
  else:frame(None,[player.visual_actor(native,j/30)])
 save('user%d'%i,start)
print('props',len(commands),flush=True)
# Two original look / forward tracks, independent of which hand holds a prop.
for side in ('left','right'):
 seq=dm.plan_motion(dm.HAND_CLIPS[15],side=side,grid_index=0 if side=='left' else 4)
 start=len(frames)
 for f in seq['frames'][:seq['start_frame']]:frame(f['head'])
 save('look'+side.title(),start)
localZ=np.linalg.inv(parent)[2]
slot_map=list((bank/'delivery.bin').read_bytes()[128:136])
for short,alias,i,event in ITEM_ROWS:
 sides={}
 for side in ('left','right'):
  sides[side]=dm.plan_motion(alias,side=side,grid_index=0 if side=='left' else 4)
 plan=sides['left'];prefix=plan['start_frame'];assert prefix==37
 for slot in range(16):
  grid=slot if slot<8 else 8+slot_map[slot-8]
  side='left' if grid<4 or grid>=12 else 'right'
  base=sides[side]
  pick=dm.pickup_structure(base['frames'][0]['pickup']['item'],side,slot>=8,grid)
  # Match HandManager's wrist angle to the spawn-parent local Z.
  slotPose=np.fromfile(P/'romfs/items.bin','<f4').reshape(2,9,8,4,3)[int(slot<8),i-1,slot%8,3]
  sign='right' if localZ@np.r_[slotPose,1.]>0 else 'left'
  pick['rotation']=node[dm.HAND_MANAGER]['handRot_'+sign]['data']
  start=len(frames)
  for j in range(prefix):
   a,_=dm.pickup_snapshot(pick,j/30)
   frame(None,[a])
  save('reach%d_%d'%(i,slot),start)
 start=len(frames)
 for f in plan['frames'][prefix:]:capture(f)
 anchor=next((ev['seconds'] for ev in plan['events'] if ev['name']==event),None)
 if i==6:anchor=next(ev['seconds'] for ev in plan['events'] if ev['name']=='UseMedicine_Dealer')+4.07
 effect=round(anchor*60)-prefix*2 if anchor is not None else (len(frames)-start-1)*2
 save('dealer%d'%i,start,max(effect,0))
 print(short,len(plan['frames']),effect,flush=True)

def lit(values):
 if isinstance(values,(list,tuple,np.ndarray)):return '{'+','.join(lit(v)for v in values)+'}'
 return str(values)
def header():
 out=['#pragma once','typedef struct {unsigned first,n,impact;} Take;']
 for tag in ['idle','arrive','arriveCuffed','bindHands','check','release','reach']:
  out.append('static const Take actor_'+tag+'='+lit(reels[tag])+';')
 out.append('static const float headBob[60]='+lit(bob[:,1])+';')
 out.append('static const float spawnZ[4]='+lit(localZ)+';')
 for tag in [*extra,'lookLeft','lookRight','damaged','bound','playerCheck','playerRelease']:out.append('static const Take actor_'+tag+'='+lit(reels[tag])+';')
 out.append('static const Take stockTakes[9]='+lit([reels['stock%d'%j] for j in range(9)])+';')
 empty=[0,0,0]
 out.append('static const Take userTakes[10]='+lit([reels.get('user%d'%j,empty) for j in range(10)])+';')
 out.append('static const Take dealerTakes[10]='+lit([reels.get('dealer%d'%j,empty) for j in range(10)])+';')
 out.append('static const Take pickupTakes[9][16]='+lit([[reels['reach%d_%d'%(i,k)] for k in range(16)] for i in range(1,10)])+';')
 out.append('enum { ART_MAPS=%d, ART_SURFACES=%d, ART_MESHES=%d, ART_FRAMES=%d, ART_COMMANDS=%d, ART_VERTS=%d };'%(len(textures),len(surfaces),len(ranges),len(frames),len(commands),sum(map(len,vertices))))
 return '\n'.join(out)+'\n'
(OUT/'takes.h').write_text(header())
payload=bytearray(b'AC10')
for arr in textures:payload+=arr
for row in surfaces:payload+=struct.pack('<3If',*row)
for row in ranges+frames:payload+=struct.pack('<II',*row)
for k,m in commands:
 assert np.isfinite(m).all()
 payload+=struct.pack('<I12f',k,*m)
payload+=np.concatenate(vertices).tobytes()
(P/'romfs/performance.bin').write_bytes(payload)
cost=[sum(mesh_cost.get(k,0) for k,m in commands[start:start+n])for start,n in frames]
report=dict(textures=len(textures),triangles=sum(mesh_cost.values()),peak=max(cost),frames=len(frames),commands=len(commands),meshes=len(ranges)-1,
 linear=sum(len(t)-4 for t in textures)+sum(map(len,vertices))*16,heap=len(commands)*52+len(frames)*8,bytes=len(payload),
 sha256=hashlib.sha256(payload).hexdigest(),reels=reels,paths=ids)
print({k:v for k,v in report.items() if k not in ('reels','paths')})
(OUT/'performance.json').write_text(json.dumps(report,indent=2))

