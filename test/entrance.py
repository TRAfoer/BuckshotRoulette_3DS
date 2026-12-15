"""Tie the source tracks, actual release LCD frames and audible cues to one SD boot."""
from pathlib import Path
if __package__:from .fixture_paths import input_file
else:from fixture_paths import input_file
from hashlib import sha256
from functools import lru_cache
import json,re
import numpy as np
from PIL import Image
from entrance_audio import verify

P=Path(__file__).resolve().parents[1]
B=P/'build'
S=B/'screens'
def read(path):return json.loads(path.read_bytes())
def digest(data):return sha256(data).hexdigest()
run=read(S/'entrance.json')
sound=verify()
assert not sound['silent_intervals'],sound['silent_intervals']
assert run['options']['citra_is_new_3ds']=='Old 3DS'
assert [b[0] for b in run['banks']]==[3,0,1,2]
app=(B/'BuckshotRoulette.3dsx').read_bytes()
assert digest(app)==run['sha256']==read(B/'manifest.json')['BuckshotRoulette.3dsx']['sha256']
meshes={}
for name in ('bath_fx.bin','hall_fx.bin'):
 data=(P/'romfs'/name).read_bytes()
 assert data[:4]==b'EXT5' and data in app
 meshes[name]=digest(data)
track=read(P/'intermediate/bottle/validation.json')
header=(B/'bottle_track.h').read_bytes()
assert digest(header)==track['sha256'] and track['samples']==127
assert max(track['original_errors'].values())<1.e-5
reset=int(re.search(rb'BOTTLE_RESET=(\d+)',header)[1])
fade=header.split(b'bottleFadeIn[]={')[1].split(b'};')[0]
fade_in=np.array([float(n.rstrip(b'f')) for n in fade.split(b',')],dtype='<f4')
assert fade_in.tobytes() in app and reset==123
poses=header.split(b'bottleWorld[127][12]={')[1].split(b'};')[0]
matrix=np.array([float(n) for n in re.findall(rb'[-+0-9.]+e[-+][0-9]+(?=f)',poses)],dtype='<f4').reshape(127,3,4)
assert matrix.tobytes() in app and np.linalg.norm(matrix[0]-matrix[-1])>.1
parts=read(B/'entry_mesh.json')
assert sum(p['triangles'] for p in parts.values() if p['node']==1437)==596
assert {p['node'] for p in parts.values()}=={1437,373,368,369,362,363}
kicks=read(B/'kicks.json')
for key,sha in kicks['inputs'].items():
 assert digest(input_file(P,key).read_bytes())==sha,key

@lru_cache(12)
def frame(t):
 with Image.open(S/f'entrance_{t}.png') as src:
  im=src.convert('RGB')
  assert im.size==(400,480) and digest(im.tobytes())==run['screens'][str(t)]
  return np.asarray(im,dtype=np.int16)
def lower(t):return frame(t)[240:,40:360]
def top(t):return frame(t)[:240]
def distinct(times,area):
 return len({digest(top(t)[area].tobytes()) for t in times})
# Declining restores both meshes. Accepting removes the bottle and moves
# the complete door and its focus shadow from (222,112) to (160,120).
first,declined,accepted=map(lower,(200,650,1125))
assert np.array_equal(first,declined)
removed=int(first[:,:110].any(2).sum())
assert 3200<removed<3800 and not accepted[:,:110].any()
assert np.count_nonzero(first[96:188,54:102]>180)>1500
solo=np.zeros_like(first)
solo[8:,98:226]=first[:-8,160:288]
assert np.array_equal(solo,accepted)
actions={}
for label,grab,answer in [('no',210,385),('yes',680,860)]:
 # The camera is already parked when most of the bottle rotation takes place.
 views=distinct(range(grab+32,grab+124,2),np.s_[75:202,156:246])
 assert views>=12,views
 assert top(grab+116)[90:190,174:222].mean()>80
 assert not lower(grab+28).any() and (lower(grab+116)>180).sum()>3000
 even=answer-answer%2
 dark=min(float(top(t).mean()) for t in range(even+116,even+136,2))
 # Compare the fade against the source curve, using the same camera once
 # it has settled. Each grade encodes the lower edge of a 255/7 interval.
 # Check both the whole room and the illuminated wall away from the bottle.
 steady=top(650 if label=='no' else 1125)
 rising=top(even+166)
 expected=float(fade_in[even+166-answer-reset])
 half_step=255/14
 def relative(area):
  return float((rising[area].mean()+half_step)/(steady[area].mean()+half_step))
 wall=np.s_[:180,10:120]
 room_gain,wall_gain=relative(np.s_[:,:]),relative(wall)
 assert dark<1 and top(even+156).mean()<rising.mean()<steady.mean()
 assert rising[wall].mean()>2*rising.mean() and steady[wall].mean()>steady.mean()
 # A single newly-visible band on a dark wall can move the estimate by
 # more than one LCD refresh. Require the room and wall to track the
 # source over the next 12 ticks, with <5 ticks mean absolute error each.
 curve=[]
 for tick in range(even+166,even+179,2):
  if str(tick) not in run['screens']:continue
  rising=top(tick)
  curve.append([tick,float(fade_in[tick-answer-reset]),relative(np.s_[:,:]),relative(wall)])
 g=np.asarray(curve)
 assert len(g)>=5 and abs(room_gain-expected)<6/120,(label,curve)
 errors=abs(g[:,2:]-g[:,1:2])
 assert errors.mean(0).max()<5/120 and errors.max()<8/120,(label,curve)
 assert (np.diff(g[:,2:],axis=0)>=0).all() and (g[-1,2:]-g[0,2:]>.065).all(),(label,curve)
 actions[label]=dict(inspection_views=views,darkest_mean=dark,fade_target=expected,
                     room_gain=room_gain,wall_gain=wall_gain,curve=curve)
doors={}
for name,key,x0,x1 in [('bathroom','bath',155,233),('backroom','back',190,280)]:
 peak=sound['cues'][name+'_impact']['estimated_peak_tick']
 ref=kicks[key]
 # Blue trouser leg crosses the lower edge of the upper LCD near impact.
 # Check the actual release screens as well as the independent depth tests.
 def leg(t):
  r,g,b=top(t)[184:240,x0:x1].T
  return int(((b>r+24)&(b>g+12)).sum())
 times=range(round(peak/2)*2-16,round(peak/2)*2+18,2)
 hits=[t for t in times if leg(t)>140]
 assert len(hits)>=3 and min(abs(t-peak) for t in hits)<8,(name,hits,peak)
 views=distinct(hits,np.s_[:175,85:320])
 assert views>=3
 changes=int(np.any(top(times[0])!=top(times[-1]),axis=2).sum())
 assert changes>15000 and not any(lower(t).any() for t in hits)
 doors[name]=dict(lcd_ticks=hits,door_views=views,changed_pixels=changes,
                  rotation_degrees=ref['angle_deg'],impact_tick=peak)
report=dict(app=run['sha256'],video=run['video_sha256'],meshes=meshes,track=track,
            bottle=actions,removed_pixels=removed,doors=doors,audio=sound)
(B/'entrance.json').write_text(json.dumps(report,indent=2)+'\n')
print('SD entrance',actions,removed,doors,len(sound['cues']),'audio matches')
