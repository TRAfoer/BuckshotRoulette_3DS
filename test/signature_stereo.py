"""Cross-check the 3DS signature against the Label3D nodes, moving meshes and native stereo LCD recordings."""
from pathlib import Path
import argparse, hashlib, json, struct, sys

import numpy as np
from PIL import Image
from sign_controls import check_sheet, check_keyboard, key_blocks, hard_shadow

P=Path(__file__).resolve().parents[1]
B=P/'build'
sys.path.insert(0,str(P))
from machine import pickup, down, mx, nodes

def table(name,key):
 s=(B/name).read_text().split(key,1)[1].split('=',1)[1].split(';',1)[0]
 return np.array(json.loads(s.replace('{','[').replace('}',']')))

faces=table('signkeys.h','signFaces')/2048
centres=faces.mean(1)
def gaps():
 raw=(P/'romfs/form.bin').read_bytes()
 magic,maps,n,vc=struct.unpack_from('<4sIII',raw)
 offset=16
 for i in range(maps):
  w,h=struct.unpack_from('<HH',raw,offset)
  offset+=4+2*w*h
 draws=np.frombuffer(raw,'<u4',n*3,offset).reshape(-1,3)
 vtx=np.ndarray((vc,3),'<i2',raw,offset+draws.nbytes,strides=(16,2))/1024
 role=np.repeat(draws[:,0],draws[:,2])
 for i,f in enumerate(faces):
  r=np.stack([f[1]-f[0],f[0]-f[3],np.cross(f[1]-f[0],f[0]-f[3])])
  r/=np.linalg.norm(r,axis=1)[:,None]
  tri=((vtx[role==(31 if i>=12 else 30)]-f.mean(0))@r.T).reshape(-1,3,3)
  pts=tri[:,:,:2]
  orientation=pts[:,:,0]*np.roll(pts[:,:,1],-1,axis=1)-pts[:,:,1]*np.roll(pts[:,:,0],-1,axis=1)
  inside=~((orientation>0).any(1)&(orientation<0).any(1))&(abs(orientation.sum(1))>1e-10)
  bary=np.roll(orientation[inside],-1,axis=1)/orientation[inside].sum(1)[:,None]
  z=(bary*tri[inside,:,2]).sum(1)
  yield -z.max()

def project(xyz,cam):
 r=np.asarray(cam['basis']).reshape(3,3)
 q=(xyz-np.asarray(cam['position']))@r.T
 d=-q[...,2]
 return (q[...,:2]*[1,-1]*(120/np.tan(np.deg2rad(cam['fov'])/2))/d[...,None]+[200,120]),d

def node(i):
 return mx(nodes[i]['props']['transform']['data'])

def tracks():
 # Independent original Label3D positions in each parent coordinate system.
 marker=np.array([m['data']+[1] for m in nodes[43]['props']['posArray_marker']])
 board=np.stack([node(i)[:,3] for i in range(1741,1747)])
 board=np.r_[board,marker]@node(1740).T
 paper=np.stack([node(i)[:,3] for i in range(1533,1539)])
 assert np.allclose(paper,[node(i)[:,3] for i in range(1546,1552)],atol=1e-6)
 rig=json.loads((P/'intermediate/rig/c01_p02_a001.json').read_bytes())['camera_frames']
 assert len(rig)==175
 result={}
 for data,stage,n in ((pickup,'up',174),(down,'down',104)):
  slots=[]
  errors=[]
  for label,base,ids,idx in [('Board',board,slice(0,12),2),('Paper',paper,slice(12,18),3 if data is pickup else 0)]:
   positions=np.array([base@mx(f[idx]['world_transform'])[:3].T for f in data['mesh_frames']])
   exported=table('form.h',stage+label).reshape(-1,3,4)
   packed=np.c_[centres[ids],np.ones(len(base))]@exported.transpose(0,2,1)
   assert np.max(abs(packed-positions))<.0005
   # Match the console's per-tick interpolation between recorded poses.
   for_set=[]
   for t,x in enumerate(np.linspace(0,len(positions)-1,n+1)):
    a=int(x)
    b=min(a+1,len(positions)-1)
    cam=rig[t] if data is pickup else down['camera_frames'][-1]
    def pose(p):
     xy,d=project(p[a]+(p[b]-p[a])*(x-a),cam)
     # Native horizontal LCD coordinates are reversed by PerspTilt.
     return np.column_stack((xy,3*(10/d-1)))
    expected=pose(positions)
    errors.append(np.max(abs(pose(packed)-expected)))
    for_set.append(expected)
   slots.append(for_set)
  assert max(errors)<.05
  result[stage]=np.concatenate(slots,axis=1),round(float(max(errors)),5)
 return result

def colour(points):
 return (points[...,0]==219)&(points[...,1]==255)&(points[...,2]==182)

def centre(mask,x=0,y=0):
 rows,cols=mask.nonzero()
 assert len(rows)
 return np.array([cols.mean()+x,rows.mean()+y])

def nearest(track,point):
 return np.argmin(((track[:,:2]-point)**2).sum(1))

def touch_reference():
 # Recreate the unchanged 320x240 overlay independently of either eye.
 font=table('type.h','glyph0')
 letters=table('signkeys.h','displayLetters')
 markers=table('signkeys.h','displayMarker')
 layouts={}
 for text in ('_','A','A_','AB','AB_'):
  mask=np.zeros((240,400),bool)
  for i,ch in enumerate(text):
   x,y=(markers if ch=='_' else letters)[i]
   width,*rows=font[ord(ch)-32].tolist()
   mask[y-6:y+6,40+x-width//2:40+x-width//2+width]=np.array(rows)[:,None]&(1<<np.arange(width))
  layouts[int(mask.sum())]=mask
 return layouts

def touch_ink(lower,tick):
 # During the ten-tick fade the same alpha is applied to both the
 # keycaps and the cursor over the black LCD. Recover the ink even
 # before it reaches full brightness, without using the upper frame.
 if not 1590<=tick<1608 or not lower.any():return colour(lower)
 peak=int(key_blocks(lower[:,40:360]).max())
 assert peak>0,tick
 expected=(np.array([219,255,182])*peak+127)//255
 ink=np.zeros((240,400),bool)
 display=lower[13:25,175:235]
 lit=display.any(-1)
 assert np.all(display[lit]==expected),(tick,peak,display[lit])
 ink[13:25,175:235]=lit
 return ink

def align_blinks(mode,states):
 # The two LCD transfers need not be latched at the same video callback.
 # Start after the cursor enters the upper frustum. A mismatched pair is
 # valid only between opposite synchronized states, one capture apart.
 # No geometry, colour or touch mask is inherited from an adjacent frame.
 edges=[]
 for i,(tick,upper,lower) in enumerate(states):
  if upper==lower:continue
  assert 0<i<len(states)-1,(mode,tick,'unpaired blink')
  a,b=states[i-1],states[i+1]
  assert a[0]==tick-2 and b[0]==tick+2 and a[1]==a[2]!=b[1]==b[2],(mode,tick,'blink mismatch',a,b)
  edges.append(dict(tick=tick,upper=upper,lower=lower))
 return edges

def touch_phase(mode,tick,lower,keys):
 # A blank automatic phase really is black, including the margins. Never
 # classify a residual overlay or a dim keyboard as an inactive display.
 if not lower.any():return 'black'
 assert not lower[:,:40].any() and not lower[:,360:].any(),(mode,tick,'LCD margins')
 lcd=lower[:,40:360]
 if tick<=1424:
  assert not keys,(mode,tick,'name displayed before pickup')
  check_sheet(lcd)
  return 'ready'
 assert 1590<=tick<=1694,(mode,tick,'automatic lower screen is not black')
 focus=check_keyboard(lcd,tick>=1608)
 if 1608<=tick<1640:assert focus==2,(mode,tick,'A',focus)
 if 1646<=tick<1690:assert focus==3,(mode,tick,'B',focus)
 return 'edit'

def check_touch_sequence(mode,seq):
 # READY can have ended by the first captured refresh. Keep every LCD in
 # both automatic spans black, and require an uninterrupted input phase.
 pickup=next(t for t,(phase,_) in seq.items() if phase=='black')
 edit=[t for t,(phase,_) in seq.items() if phase=='edit']
 assert 1420<=pickup<=1426 and edit,(mode,pickup,edit)
 first,printing=edit[0],edit[-1]+2
 assert 170<=first-pickup<=178 and 1690<=printing<=1696,(mode,pickup,first,printing)
 lengths=[]
 for t,(phase,keys) in seq.items():
  expected='ready' if t<pickup else 'edit' if first<=t<printing else 'black'
  assert phase==expected,(mode,t,phase,expected)
  if phase=='edit':lengths.append(0 if keys in (0,6) else 1 if keys in (34,40) else 2)
 assert lengths==sorted(lengths) and set(lengths)=={0,1,2},(mode,lengths)
 a,b=[edit[lengths.index(i)] for i in (1,2)]
 assert 1620<=a<=1626 and 1660<=b<=1666,(mode,a,b)
 # The two-letter print interval runs for 46 ticks, before the return.
 return dict(pickup_black=[pickup,first-2],edit=[first,printing-2],letters=[a,b],
             print_black=[printing,printing+44],return_black=[printing+46,max(seq)],
             checked_black=sum(p=='black' for p,k in seq.values()))

def capture(mode,amount,sha,tr):
 root=B/'stereo'/mode
 run=json.loads((root/'run.json').read_bytes())
 assert run['mode']==mode and run['sha']==sha
 assert run['options']['citra_factor_3d']==str(int(amount*100))
 assert run['options']['citra_render_3d']=='side-by-side-full'
 up=tr['up'][0][:,6]
 home=tr['up'][0][-1,:2].mean(0)
 board=tr['down'][0][:,:2].mean(1)
 paper=tr['down'][0][:,12:14].mean(1)
 layout=touch_reference()
 blinks=[]
 touch={}
 stages={'cursor':[],'display':[],'stamp':[],'board_return':[],'paper_return':[]}
 def measure(label,pair,expected):
  diff=pair[0]-pair[1]
  error=np.max(abs(pair.mean(0)-expected[:2]))
  stages[label].append([tick,diff[0],diff[1],expected[2]*amount,error])
 def sheet(label,expected):
  # Exclude the printed "Enter name" label and the base of the paper.
  u,v=expected[:2].astype(int)
  crop=top[:,v-7:v+7,u-16:u+16]
  black=(crop==0).all(-1)
  assert min(black.sum((1,2)))>38,(mode,tick,label,expected)
  pair=np.stack([centre(a,u-16,v-7) for a in black])
  measure(label,pair,expected)
 checked=0
 for tick in range(1420,1842,2):
  _,w,h,digest=run['captures'][str(tick)]
  with Image.open(root/f'{tick}.png') as im:
   assert (w,h)==im.size==(800,960) and im.mode=='RGB'
   assert hashlib.sha256(im.tobytes()).hexdigest()==digest
   top,lower=np.asarray(im)[240:720].reshape(2,240,2,400,3).transpose(0,2,1,3,4)
  checked+=1
  assert np.array_equal(*lower),(mode,tick,'split touch screen')
  if amount==0:assert np.array_equal(*top),(mode,tick,'flat')
  mask=colour(top)
  keypad=touch_ink(lower[0],tick)
  keys=int(keypad.sum())
  if keys:
   assert keys in layout and np.array_equal(keypad,layout[keys]),(mode,tick,'touch label mismatch')
   if tick>=1608:hard_shadow(lower[0],keypad,1)
  phase=touch_phase(mode,tick,lower[0],keys)
  touch[tick]=(phase,keys)
  if tick<1620:
   assert keys in (0,6),(mode,tick,keys)
   if phase=='edit':blinks.append((tick,bool(mask.any()),bool(keys)))
   if not mask.any():continue  # Off-screen or blinking.
   assert all(2<=n<=15 for n in mask.sum((1,2))),(mode,tick,keys)
   pair=np.stack([centre(a) for a in mask])
   # The underscore occupies row 12 of the 16-texel character quad.
   point=pair.mean(0)-[0,4]
   pose=nearest(up,point)
   measure('cursor',pair-[0,4],up[pose])
  elif 1666<=tick<=1700:
   assert keys in ((75,81) if phase=='edit' else (0,)) and min(mask.sum((1,2)))>56
   pair=np.stack([centre(a) for a in mask])
   measure('display',pair,home)
  elif 1750<=tick<=1772:
   sheet('stamp',paper[0])
  elif tick>=1774 and min(mask.sum((1,2)))>52:
   pair=np.stack([centre(a) for a in mask])
   x,y=pair.mean(0)
   if not 253<x<370:continue
   # Read motion phase from the visible machine. The independently animated
   # paper has to move in the opposite direction, at its own depth.
   pose=nearest(board,[x,y+1])
   measure('board_return',pair,board[pose])
   if 55<=pose<=73:sheet('paper_return',paper[pose])
 out={'frames':checked,'blink_edges':align_blinks(mode,blinks),'lower':check_touch_sequence(mode,touch)}
 for name,rows in stages.items():
  assert len(rows)>=dict(cursor=24,display=16,stamp=10,board_return=7,paper_return=6)[name],(mode,name,len(rows))
  ticks,dx,dy,target,err=np.array(rows).T
  assert np.max(err)<3,(mode,name,rows[int(np.argmax(err))])
  assert np.max(abs(dy))<.75,(mode,name,rows[int(np.argmax(abs(dy)))])
  # A one-pixel change on a thin stroke shifts its centroid. Allow half
  # a native LCD pixel on the median across the phase.
  assert np.median(abs(dx-target))<.5,(mode,name,dx,target)
  out[name]=dict(count=len(ticks),ticks=[int(ticks[0]),int(ticks[-1])],
   dx_px=round(float(np.median(dx)),3),expected_px=round(float(np.median(target)),3),
   max_vertical_px=round(float(max(abs(dy))),3),max_centre_offset_px=round(float(max(err)),3))
 if amount:
  assert out['stamp']['dx_px']>out['display']['dx_px']+.5
 return out

def main():
 parser=argparse.ArgumentParser(description=__doc__)
 parser.add_argument('--geometry',action='store_true',help='only check original tracks and packed geometry')
 parser.add_argument('--pilot',action='store_true',help='check the development executable before packaging')
 args=parser.parse_args()
 tr=tracks()
 # Positive gaps place the labels just above the packed surface, without
 # disabling depth testing or overriding the moving lid and paper carrier.
 clearance=list(gaps())
 assert len(clearance)==18 and min(clearance)>0 and max(clearance)<.005
 report={'track_max_error_px':{k:v[1] for k,v in tr.items()},
         'gap_world_units':[round(float(x),6) for x in clearance]}
 for face in [0,6]:
  font=table('type.h','glyph'+str(face))
  for ch in 'ABCDEFGHIJKLMNOPQRSTUVWXYZ_':
   width,*rows=font[ord(ch)-32].tolist()
   assert 0<width<=16 and 8-width//2+max(rows).bit_length()<=16
 if not args.geometry:
  exe=P/'intermediate/pilot.3dsx' if args.pilot else B/'BuckshotRoulette.3dsx'
  digest=hashlib.sha256(exe.read_bytes()).hexdigest()
  if not args.pilot:
   meta=json.loads((B/'manifest.json').read_bytes())
   assert meta[exe.name]['sha256']==digest
  report['sha256']=digest
  for mode,amount in [('normal',1),('half',.5),('flat',0)]:
   report[mode]=capture(mode,amount,digest,tr)
   print(mode,{k:report[mode][k]['dx_px'] for k in ('cursor','display','stamp','board_return','paper_return')},
         report[mode]['lower'])
  dst=P/'intermediate/signature_pilot.json' if args.pilot else B/'signature_stereo.json'
  dst.write_text(json.dumps(report,indent=2)+'\n')
 print('Signature tracks',report['track_max_error_px'])

if __name__=='__main__':main()
