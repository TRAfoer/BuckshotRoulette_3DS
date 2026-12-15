"""Native 30 Hz keyframes. Preserve the source clip durations and authored holds."""
from machine import *
from use_policy import native
raw=json.loads((P/'support/walk/intermediate/raw.json').read_bytes())['views'][0]['draws']
path=sample('24_a013')['mesh_paths'][0]
base=np.eye(4)
base[:3]=np.asarray(next(s['world'] for s in raw if s['path']==path)).T
def emit(tag,a):
 assert np.isfinite(a).all()
 return 'static const float key'+tag+'[][12]={\n'+''.join('{'+','.join(format(v,'.8g') for v in row)+'},\n' for row in a)+'};\n'
def track(tag,clip):
 data=native('c01_p'+clip)
 assert data['fps']==30
 result=''
 for suffix,p in [('',path),('Child',path+'/shotgun-forearm_003'),('Detail',path+'/shotgun-forearm_003/shotgun_bolt carrier_003')]:
  b=np.eye(4)
  b[:3]=np.array(next(r['world'] for r in raw if r['path']==p)).T
  k=data['mesh_paths'].index(p)
  a=np.array([(mx(f[k]['world_transform'])@np.linalg.inv(b))[:3].ravel() for f in data['mesh_frames']])
  result+=emit(tag+suffix,a)
 print(tag,data['clip'],len(a),round(data['duration'],3))
 return result
takes={1:'Reply',2:'Return',3:'Set',4:'Ready',5:'Recover',6:'Oppose',7:'Self',9:'Lift',
 11:'Cycle',12:'Lower',13:'Raise',14:'Place',15:'Other',16:'Own'}
text=''.join(track(tag,'24_a%03d'%j) for j,tag in takes.items())
for tag,k in [('Drink',3),('Inspect',9),('Cut',7)]:
 text+=track(tag,'39_a%03d'%k)
for key,clip in [('Toss','29_a001'),('Across','31_a001'),('Aside','31_a002')]:
 data=sample(clip) if key!='Toss' else native('c01_p29_a001')
 assert len(data['mesh_paths'])==1 and data['fps']==(30 if key=='Toss' else 12)
 text+=emit(key,np.array([mx(f[0]['world_transform'])[:3].ravel() for f in data['mesh_frames']]))
# Use the same batch for attached and loose variants. Only the transform changes.
from use_policy import BARREL,CUT_PIECE
from play_visual_policy import DEALER_CUT
import dealer_motion_policy as dm
ref=np.eye(4);ref[:3]=np.array(next(o['world'] for o in raw if o['path']==BARREL)).T
timing=[]
for tag,path_piece,data in [('User',CUT_PIECE,native('c01_p39_a007')),('Dealer',DEALER_CUT,dm.native_sample('c01_p37_a015')[1])]:
 idx=data['mesh_paths'].index(path_piece)
 states=[s[idx] for s in data['mesh_frames']]
 visible=next(i for i,s in enumerate(states) if s['visible'])
 event=next(e['keys']['times']['data'][j] for e in data['events'] for j,v in enumerate(e['keys'].get('values',[])) if isinstance(v,dict) and v.get('method')=='HideSegment')
 assert abs(visible-data['fps']*event)<1
 assert all(s['visible'] for s in states[visible:])
 timing.append('#define CUT_'+tag.upper()+'_TICK '+str(visible*2)+'u')
 text+=emit('Loose'+tag,np.array([(mx(s['world_transform'])@np.linalg.inv(ref))[:3].ravel() for s in states[visible:]]))
(P/'build/segment.h').write_text('\n'.join(timing)+'\n')
(P/'build/native.h').write_text(text)

