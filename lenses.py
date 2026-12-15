"""Convert original Godot YXZ Euler tracks to the game's +X forward convention."""
import json,numpy as np
from pathlib import Path
P=Path(__file__).resolve().parent
R=P/'intermediate/rig'
from workspace_paths import N
cfg=json.loads((R/'sockets.json').read_bytes())
def make(pos,euler,fov):
 x,y,z=euler
 return np.array([*pos,-y-np.pi/2,x,z,fov],dtype='<f4')
def socket(name):
 s=cfg['sockets'][name]
 return make(s['position'],np.deg2rad(s['rotation_degrees']),s['fov'])
def sample(key):
 rows=json.loads((R/f'c01_p{key}.json').read_bytes())['camera_frames']
 return np.stack([make(r['position'],r['euler'],r['fov']) for r in rows])
def pan(a,b):
 # CameraManager.gd interpolates Euler degrees componentwise, also on interrupted pans.
 w=1-(1-np.linspace(0,1,37)[:,None])**5
 return (a+(b-a)*w).astype('<f4')
def literal(a):
 return '{{{'+','.join('%.10g'%x for x in a[:3])+'},'+','.join('%.10g'%x for x in a[3:6])+'},%.10g}'%a[6]
keys={'HOME':'home','ENEMY':'enemy','TRAY':'shell compartment','HEALTH':'health counter','CASE':'briefcase',
      'STEAL':'enemy items','CUFF':'dealer handcuffs','CUFF_CHECK':'check handcuffs','CUFF_CLOSE':'enemy cuffs close',
      'CUT':'dealer cut shotgun','LEFT_GRID':'player item grid left','RIGHT_GRID':'player item grid right',
      'CASH':'cash briefcase','YESNO':'yes no','GROW':'grow barrel',
      'RIG':'defib setup','CONSOLE':'defib console','INSERT':'defib blade insert'}
sockets={k:socket(v) for k,v in keys.items()}
clips={'waiver':'02_a001','prize':'01_a001','drive':'51_a001','drink':'39_a003','smoke':'39_a005',
       'inspect':'39_a009','cut':'39_a007','pills':'39_a006','invert':'39_a008','phone':'39_a004','borrow':'39_a002'}
overhead=json.loads((N/'build/dual_upper/table_camera.json').read_bytes())
pad=make(overhead['camera']['position'],np.deg2rad(overhead['orientation_degrees']),overhead['camera']['fov'])
donor=pad.copy();donor[0]=np.float32(2*overhead['table_midline_x']-pad[0])
sockets.update(PAD=pad,DONOR=donor)
def write():
 src=['#pragma once','#include "../walk.h"','typedef struct {Camera cam;float fov;} Lens;',
      'enum { PAN_TICKS=%d, SHAKE_TICKS=%d };'%(round(cfg['duration']*60),round(cfg['shake'][1]*60)),
      'static const float shakeRange=%f;'%cfg['shake'][0],
      'enum Socket {'+','.join('S_'+s for s in sockets)+'};','static const Lens sockets[]={']
 for s in sockets.values():src.append(literal(s)+',')
 src.append('};')
 for name,key in clips.items():
  a=sample(key)
  src.append('#define T_'+name.upper()+' '+str(len(a)-1))
  src.append('static const Lens rig_'+name+'[]={\n'+',\n'.join(literal(r) for r in a)+'\n};')
 (P/'build/lenses.h').write_text('\n'.join(src)+'\n')
 # Touch/selection centres use physical slot origins in the same map as the real 3D views.
 poses=np.fromfile(P/'romfs/items.bin','<f4').reshape(2,9,8,12)
 pos=poses[:,:,:,9:].mean(1)
 xy=[]
 for i,eye in enumerate((pad,donor)):
  q=pos[i]-eye[:3]
  screen=np.array([160,120])+q[:,[2,0]]*[1,-1]*120/np.tan(np.deg2rad(eye[-1]/2))/(-q[:,1:2])
  xy.append(np.rint(screen).astype(int))
 xy=np.array(xy)
 assert xy.min()>12 and xy[:,:,0].max()<309
 h='static const int slotCenter[2][8][2]='+json.dumps(xy.tolist()).replace('[','{').replace(']','}')+';\n'
 (P/'build/slots.h').write_text(h)
 print('slots',xy.tolist(),flush=True)
def tableViews():
 home,enemy=sockets['HOME'],sockets['ENEMY']
 small=[*pan(enemy,home),*sample('02_a001')[::4]]
 for q in (home,enemy):
  for ox in (-.5,.5):
   for oy in (-.5,.5):
    v=q.copy();v[1]+=oy;v[2]+=ox;small.append(v)
 broad=list(small)
 for k,v in sockets.items():
  if k in ('PAD','DONOR','HOME','ENEMY'):continue
  for origin in [home,enemy]:broad.extend(pan(origin,v)[::3])
 for a,b in [('HEALTH','TRAY'),('CASE','TRAY'),('CASH','YESNO'),('STEAL','CASE'),('CUFF','CUFF_CHECK')]:
  broad.extend(pan(sockets[a],sockets[b])[::2])
 # Cover every tick of the five pans in DefibCutter.InitialSetup.
 for a,b in [('ENEMY','RIG'),('RIG','CONSOLE'),('CONSOLE','RIG'),('RIG','INSERT'),('INSERT','HOME')]:
  broad.extend(pan(sockets[a],sockets[b]))
 for name,key in clips.items():
  if name in ('drive','waiver'):continue
  samples=sample(key)
  broad.extend(samples[::6])
  broad.extend(pan(samples[-1],home)[::3])
 return np.unique(small,axis=0),np.unique(broad,axis=0)
if __name__=='__main__':write()
