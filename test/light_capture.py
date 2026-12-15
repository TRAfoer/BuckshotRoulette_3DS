"""Observe the shipped light cycles on two LCDs, in source coordinates."""
from pathlib import Path
from hashlib import sha256
import json,sys
from PIL import Image
import numpy as np
from scipy.ndimage import binary_erosion,gaussian_filter
from scipy.signal import find_peaks
from corridor_actor import check as check_actor, MOTION

P=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(P))
from source_data import path
B=P/'build'
I=P/'intermediate'
S=B/'screens'
read=lambda p:json.loads(p.read_bytes())
digest=lambda p:sha256(p.read_bytes()).hexdigest()
app=digest(B/'BuckshotRoulette.3dsx')
inputs=read(B/'lamps.json')
assert inputs['keys']==digest(B/'lamp_keys.h')
assert inputs['world']==digest(I/'world.bin') and inputs['scenes']==digest(P/'romfs/scenes.bin')
assert inputs['main']==digest(path('main'))
for info in inputs['lights'].values():
 for name,values in info['references'].items():
  for variant in ('high','low'):
   assert values[variant]==digest(I/f'lamp_ref/{name}_{variant}.png')
def capture(mode):
 r=read(S/(mode+'.json'))
 assert r['from_sd'] and r['process_exit'] and r['sha256']==app and not r['memory_errors']
 assert r['video_sha256']==digest(B/r['video'])
 def frame(t):
  with Image.open(S/f'{mode}_{t}.png') as im:
   a=im.convert('RGB')
   assert sha256(a.tobytes()).hexdigest()==r['screens'][str(t)]
   return np.asarray(a,dtype=np.int16)
 return r,frame

run,frame=capture('club')
assert run['options']['citra_is_new_3ds']=='Old 3DS'
assert [row[0] for row in run['banks']]==[3,0,1,2]
assert run['taps']=={'46':[160,90],'210':[222,112],'1050':[160,120]}
times=list(range(max(670,run['bank_frames'][2]//2*2+14),1026,2))
lower=frame(times[0])[240:]
assert lower.std()>10
samples=[]
for t in times:
 a=frame(t)
 assert np.array_equal(a[240:],lower)
 samples.append(a[:240])
screens=np.stack(samples)
energy=screens[:,100:,135:,2].mean((1,2))
peaks=np.asarray(times)[find_peaks(energy,distance=9,prominence=3)[0]]
period=np.diff(peaks)
period_ms=float(period.mean()*1000/60)
assert len(peaks)>=10 and np.max(abs(period-24.6))<5
assert abs(period_ms-inputs['beat_ms'][0])<9
hi,lo=[times[f(energy)] for f in (np.argmax,np.argmin)]
delta=frame(hi)[:240]-frame(lo)[:240]
# Compare the lamp only on static receivers. The separate actor test checks
# movement inside the projected animation bounds and both banks after YES.
delta[MOTION]=0
assert energy.max()-energy.min()>9 and not delta[76:123,4:45].any()
assert np.any(delta,axis=2).sum()>15000 and delta.min()==0
def reference(k):return np.asarray(Image.open(I/f'lamp_ref/club_4_260_{k}.png').convert('RGB'),dtype=np.int16)
target=reference('high')-reference('low')
target[MOTION]=0
def structure(a):return gaussian_filter(a.mean(2),3).ravel()
corr=float(np.corrcoef(structure(target),structure(delta))[0,1])
lit,shadow=delta[target[:,:,2]>12].mean(0),delta[target[:,:,2]<=2].mean(0)
assert corr>.80 and lit[2]>lit[1]>lit[0] and lit[2]>8*shadow[2]
# The first 50 columns include part of the lamp footprint in the Godot
# reference. Allow one grade to cross there, and apply the shadow bound
# only to unlit pixels away from the reference's one-pixel silhouette.
edge=delta[:,:50]
edge_ref=target[:,:50]
quiet=binary_erosion(~target.any(axis=2))[:,:50]
lit_edge=edge_ref.any(axis=2)
assert quiet.mean()>.80 and lit_edge.mean()>.10
edge_shadow,edge_light=float(edge[quiet].mean()),float(edge[lit_edge].mean())
assert edge_shadow<.5 and edge_light>8*edge_shadow
assert edge.max()<=37 and 0<edge.mean()<=edge_ref.mean()
entrance,bath=capture('entrance')
for grab in (210,680):
 before=bath(grab+26)[:225,5:145].mean()
 after=bath(grab+116)[:225,5:145].mean()
 assert after<before*.35 and bath(grab+116)[96:165,186:213].mean()>80
result=dict(app=app,video=run['video_sha256'],entrance=entrance['video_sha256'],peaks=peaks.tolist(),
            corridor_actor=check_actor(['club','entrance','normal','double']),
            checked_frames=len(times),period_ms=round(period_ms,2),bright=hi,dim=lo,
            lamp_pixels=int(np.any(delta,axis=2).sum()),shadow_mean=shadow.tolist(),lit_mean=lit.tolist(),
            source_correlation=round(corr,4),lower_changed_pixels=0,
            left_strip=dict(shadow=edge_shadow,lit=edge_light,mean=float(edge.mean()),
                            source_mean=float(edge_ref.mean()),max_step=int(edge.max())))
# QA sessions use a different binary and independent scenes. Check frames
# from the vehicle and the item actions separately from release footage.
qa=read(S/'showcase.json')
assert qa['sha256']==digest(I/'showcase.3dsx')!=app and qa['process_exit']
assert qa['video_sha256']==digest(B/qa['video']) and not qa['memory_errors']
timeline=[list(map(int,line.split())) for line in (B/'showcase.tsv').read_text().splitlines()]
def scan(segment,measure):
 k,start,n=timeline[segment]
 assert k==segment
 seq={}
 for t in range(start,start+n,6):
  with Image.open(S/f'showcase_{t}.png') as image:
   pair=image.convert('RGB')
   assert sha256(pair.tobytes()).hexdigest()==qa['screens'][str(t)]
   rgb=np.asarray(pair,dtype=np.int16)[:240]
   seq[t]=float(measure(*rgb.transpose(2,0,1)))
 return seq
diodes=scan(24,lambda r,g,b: ((r==219)&(g==255)&(b==219))[96:191,100:300].sum())
red=scan(25,lambda r,g,b: ((r>=109)&(g==0)&(b==0)).sum())
post=scan(26,lambda r,g,b: (r+g+b).mean()/3)
wall=scan(26,lambda r,g,b: (r+g+b)[:70,300:].mean()/3)
restore=scan(27,lambda r,g,b: (r+g+b).mean()/3)
assert max(diodes.values())>75 and min(diodes.values())<30
assert max(red.values())>900 and min(red.values())<20
# Compare the source exposure ratio at the original onset and plateau.
# The upper-right wall stays still during the rise. Unlike the wider view
# its channels have room to brighten without clipping to white.
burst=inputs['adrenaline']
track=burst['track']
start=timeline[26][1]+burst['delay']
rise,hold=[round(t*60) for t in track['times']['data'][1:3]]
expected=track['values'][1]/track['values'][0]
def exposure(seq):
 base=np.mean([v for t,v in seq.items() if -12<=t-start<0])
 ramp=[v for t,v in seq.items() if 0<=t-start<rise]
 # Use the first half of the plateau, before the next camera motion.
 high=[v for t,v in seq.items() if rise<=t-start<(hold+rise)//2]
 assert len(ramp)>=3 and len(high)>=10 and np.all(np.diff(ramp)>0)
 assert base<ramp[0] and np.ptp(high)<255/7
 # Reconstruct the midpoint of each 7-step quantisation interval.
 gain=float((np.mean(high)+255/14)/(base+255/14))
 assert abs(gain/expected-1)<.10,(base,gain,expected)
 return gain
room_gain,wall_gain=exposure(post),exposure(wall)
assert min(post.values())<110
assert list(restore.values())[0]-list(restore.values())[-1]>60
car=qa['bank_frames'][-2]
# Top 90 rows include the separately animated roadside. Measure the
# cabin below the windows to isolate the five-second street lamp.
warm=scan(55,lambda r,g,b: (r-b)[90:].mean())
peaks_car=[]
# The first 432 ticks now include the original black hold and reveal.
# Test two peaks in the fully revealed portion before the exit fade.
for cycle in (600,900):
 window={t:y for t,y in warm.items() if cycle+20<=t-car<min(cycle+290,1072)}
 peak=max(window,key=window.get)
 assert 90<=peak-car-cycle<=190 and window[peak]-min(window.values())>1.5
 peaks_car.append(peak)
assert abs(peaks_car[1]-peaks_car[0]-300)<=25
result['showcase']=dict(app=qa['sha256'],video=qa['video_sha256'],led_peak=max(diodes.values()),
                         red_peak=max(red.values()),adrenaline_peak=round(max(post.values()),2),
                         streetlight_ticks=peaks_car,exposure_target=expected,
                         exposure_gain=room_gain,wall_gain=wall_gain)
print('Club',result)
(B/'light_capture.json').write_text(json.dumps(result,indent=2)+'\n')
