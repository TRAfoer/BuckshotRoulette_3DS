"""Recover the original open/clear transforms, including the hidden second set of panels."""
import json,struct,numpy as np

root='tabletop parent/main tabletop/'
nodes=[root+'compartments parent/compartment '+k for k in
       ['3','4','1','2','user_no lines RL','user_no lines RR','enemy_no lines FL','enemy_no lines FR']]+[root+'compartment_shells']
lifts=[root+'compartments parent/compartment '+side+'_briefcase' for side in ('enemy','user')]
def generate(P,raw):
 from workspace_paths import N as nds
 data=(nds/'nitrofs_independent_layers_release/clear.bin').read_bytes()
 fmt,version,n,commit,panels,start=struct.unpack_from('<4s5I',data)
 assert (fmt,version,n,commit,panels,start)==(b'CLR2',2,94,48,4,24)
 clear=np.frombuffer(data,'<i4',count=n*4*12,offset=24).reshape(n,4,12)
 assert np.all(clear[:,:,:9]==np.eye(3).ravel()*4096)
 assert not np.any(clear[[0,-1],:,9:])
 def clip(key):
  return json.loads((nds/f'build/actions_v2_samples/c01_p{key}.json').read_bytes())
 def initial(path):
  return np.array(next(s['world'] for s in raw if s['path']==path))
 def seq(anim,path):
  j=anim['mesh_paths'].index(path)
  return np.array([v[j]['world_transform'] for v in anim['mesh_frames']])
 opened=clip('20_a003')
 move=[]
 for path in nodes[:8]:
  original=initial(path)
  anim=seq(opened,path)
  assert np.allclose(anim[:,:9],original[:3].T.ravel(),atol=2e-5)
  disp=anim[:,9:]-original[3]
  # The source model's hidden right tray is parked lower than RESET.
  # Both starts are occluded. Enter the clip from the actual baked location.
  disp[0]=0
  move.append(disp)
 delta=np.stack(move,axis=1)
 for j,path in enumerate(nodes[:4]):
  lifted=seq(clip('20_a001'),path)[0,9:]
  assert np.allclose(initial(path)[3]+delta[-1,j],lifted,atol=.002)
 # Rig around the real hinge. Interpolate the angle instead of shearing a plate.
 hinge=initial(nodes[-1])
 angles=[]
 for key in ('19_a002','19_a001'):
  track=seq(clip(key),nodes[-1])
  rot=track[:,:9].reshape(-1,3,3)@hinge[:3]
  assert np.allclose(track[:,9:],hinge[-1]) and np.allclose(rot[:,2],[0,0,1],atol=.00001)
  angles.append(np.unwrap(np.arctan2(rot[:,1,0],rot[:,0,0])))
 assert abs(angles[0][0])<.001 and abs(np.sin(angles[1][-1]*.5))<.001
 assert abs(abs(angles[0][-1])-np.pi)<.001 and abs(abs(angles[1][0])-np.pi)<.001
 def array(a):
  return '{'+','.join(array(v) if np.ndim(v) else ('%.8g'%v) for v in a)+'}'
 # Both platforms translate independently. Body and lid use absolute
 # authored matrices. Keep off-table keys for timing, not for drawing.
 tracks=[]
 for label,key in (('caseRise','21_a002'),('caseSink','21_a001')):
  a=clip(key)
  assert a['mesh_paths'][::3][:2]==lifts
  paths=a['mesh_paths'][:6]
  keys=[]
  for i,path in enumerate(paths):
   frames=seq(a,path)
   m=np.zeros((len(frames),3,4))
   m[:,:,:3]=frames[:,:9].reshape(-1,3,3)
   m[:,:,3]=frames[:,9:]
   if i%3==0:
    base=initial(path)
    assert np.allclose(m[:,:,:3],base[:3].T,atol=.00002)
    m[:,:,:3]=np.eye(3)
    m[:,:,3]-=base[3]
    assert np.max(np.abs(m[[0,-1],:,3]))<.002
   keys.append(m.reshape(-1,12))
  arr=np.stack(keys)
  if label=='caseRise':held=arr[:,-1]
  else:
   # The source close clip starts with a different enemy lid angle.
   assert np.allclose(held[:,3::4],arr[:,0,3::4],atol=.002)
   assert np.allclose(held[[0,1,3,4,5]],arr[[0,1,3,4,5],0],atol=.002)
  tracks.append(f'static const float {label}[6][{arr.shape[1]}][12]={array(arr)};')
 (P/'build/case_tracks.h').write_text('#pragma once\n'+'\n'.join(tracks)+'\n')
 (P/'build/decks.h').write_text(f"""#pragma once
enum {{ CLEAR_FRAMES={n}, CLEAR_START={start}, CLEAR_COMMIT={commit}, SHOW_TICKS=54 }};
static const short sink[{n}][4][3]={array(clear[:,:,9:])};
static const float openDeck[{len(delta)}][8][3]={array(delta)};
static const float hinge[3]={array(hinge[3])};
static const float showAngle[]={array(angles[0])};
static const float hideAngle[]={array(angles[1])};
""")
 print('deck tracks',len(delta),len(clear),[len(a) for a in angles])

