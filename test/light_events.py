"""Check the new authored indicators and the two transitions on uncompressed LCDs."""
from pathlib import Path
if __package__:from .fixture_paths import input_file
else:from fixture_paths import input_file
from hashlib import sha256
import json
import numpy as np
from PIL import Image
P=Path(__file__).resolve().parents[1]
B=P/'build'
def read(p):return json.loads(p.read_bytes())
def sha(p):return sha256(p.read_bytes()).hexdigest()
def frames(mode,app):
 run=read(B/'screens'/f'{mode}.json')
 assert run['sha256']==sha(app) and not run['memory_errors'] and run['process_exit']
 def load(t):
  a=np.asarray(Image.open(B/'screens'/f'{mode}_{t}.png').convert('RGB'))
  assert run['screens'][str(t)]==sha256(a.tobytes()).hexdigest()
  return a
 return run,load
normal,frame=frames('normal',B/'BuckshotRoulette.3dsx')
assert normal['from_sd']
leds=[]
for t in range(1580,1745,2):
 r,g,b=frame(t).transpose(2,0,1)
 writer=(r==255)&(g==255)&(b==219)
 slots=[int(writer[198:208,x-5:x+5].sum()) for x in (154,168,182,197,211,225)]
 active=[i for i,n in enumerate(slots) if n>=10]
 if not leds or active!=leds[-1][1]:leds.append([t,active])
assert [s for t,s in leds]==[[],[0],[0,1],[1],[]],leds
assert 8<=leds[-1][0]-leds[-2][0]<=14
qa,frame=frames('showcase',P/'intermediate/showcase.3dsx')
timeline=[tuple(map(int,line.split())) for line in (B/'showcase.tsv').read_text().splitlines()]
_,prize,_=timeline[53]
red=[]
for t in range(prize-80,prize+200,5):
 r,g,b=frame(t)[84:95,183:217].transpose(2,0,1)
 mask=(r==182)&(g==109)&(b==109)
 if mask[:,:13].sum()>7 and mask[:,21:].sum()>7:red.append(t)
assert 65<=red[-1]-red[0]<=80 and np.all(np.diff(red)==5),red
car,table=qa['bank_frames'][-2:]
_,start,n=timeline[55]
data={}
for t in range(start,start+n,6):
 if not car+6<t<table-4:continue
 rgb=frame(t)
 data[t-car]=[round(float(rgb[:240].mean()),2),int(rgb[240:].max()),int(rgb[:240].max())]
def window(a,b):
 return np.array([v for k,v in data.items() if a<=k<=b])
assert not window(20,70).any() and not window(1260,1290).any()
assert 0<window(160,200)[:,0].mean()<window(310,350)[:,0].mean()<window(450,490)[:,0].mean()
assert window(20,424)[:,1].max()==0 and window(452,520)[:,1].max()==255
assert window(1040,1070)[:,1].max()==255
assert 90<window(1150,1170)[:,1].mean()<170 and 0<window(1220,1240)[:,1].mean()<60
vehicle=read(B/'car_light.json')
assert sha(P/'romfs/vehicle.bin')==vehicle['vehicle']
assert all(sha(P/'intermediate/car_ref'/name)==digest for name,digest in vehicle['frames'].items())
assert all(sha(input_file(P,p))==h for p,h in read(B/'backdrop.json')['inputs'].items())
assert max(b/a for a,b in vehicle['scores'][-2:])<.5
report=dict(app=normal['sha256'],showcase=qa['sha256'],writer=leds,prize=red,car=data,car_start=car)
print('Writer',leds,'red pair',red[0],red[-1],'car',car,table)
(B/'light_events.json').write_text(json.dumps(report,indent=2)+'\n')
