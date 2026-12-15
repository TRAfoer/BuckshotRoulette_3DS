"""Share only the first 83 ticks of the original arrival take with the hallway.
The full actor library remains unloaded until play moves to the table.
"""
from pathlib import Path
import json,struct,numpy as np,re,io
meta=json.loads(Path('build/performance.json').read_bytes())
ab=dict((k,int(v)) for k,v in re.findall(r'ART_(\w+)=(\d+)',Path('build/takes.h').read_text()))
f=io.BytesIO(Path('romfs/performance.bin').read_bytes());assert f.read(4)==b'AC10'
tex=[]
for _ in range(ab['MAPS']):
 w,h=struct.unpack('<HH',f.read(4))
 tex.append((w,h,f.read(2*w*h)))
def rows(key,n):return np.frombuffer(f.read(ab[key]*n*4),'<u4').reshape(-1,n)
part,mesh,frame,cmd=rows('SURFACES',4),rows('MESHES',2),rows('FRAMES',2),rows('COMMANDS',13)
raw=f.read()
from source_data import scn
source=scn('main')
entry=source.internal[154]['props']
event=entry['tracks/8/keys']
assert event['values'][2]['method']=='BeginGame'
# RoundManager waits half a second after BeginGame. AC10 includes this
# same wait at the start of the take, before either hand is visible.
preroll=round(60*.5)
first=round(60*event['times']['data'][2])+preroll
lead=round(60*entry['length'])-first
start=meta['reels']['arrive'][0]+preroll//2
assert first==247 and lead==83 and frame[start-1,1]==1 and frame[start,1]==3
# AC10 has the exact same tiled RGBA5551 and Vertex layout as EXT5.
path=Path('romfs/hall_fx.bin')
f=io.BytesIO(path.read_bytes())
sig,nt,nb,nv=struct.unpack('<4s3I',f.read(16))
assert sig==b'EXT5' and nb==2
maps=bytearray()
for j in range(nt):
 h=f.read(4)
 w,y=struct.unpack('<HH',h)
 maps+=h+f.read(2*w*y)
blocks=bytearray(f.read(nb*12))
points=bytearray(f.read())
assert len(points)==16*nv
for m in (1,2,3,4):
 i,n=mesh[m];assert n==1
 k,o,n,sc=part[i];assert k==0 and sc.view('<f4')==1/256
 blocks.extend(struct.pack('<3I',3+m,nt,n))
 points.extend(raw[16*int(o):16*(int(o)+int(n))])
w,h,pixels=tex[0]
maps+=struct.pack('<HH',w,h)+pixels
path.write_bytes(struct.pack('<4s3I',sig,nt+1,nb+4,len(points)//16)+maps+blocks+points)
with Path('build/arrival.h').open('w') as out:
 print('#pragma once',file=out)
 print('enum {ARRIVAL_FIRST=%d,ARRIVAL_LEAD=%d,ARRIVAL_PREROLL=%d};'%(first,lead,preroll),file=out)
 print('typedef struct {unsigned hand;float m[3][12];} Arrival;',file=out)
 print('static const Arrival arrivalKeys[]={',file=out)
 for tick in range(lead+1):
  a,n=map(int,frame[start+tick//2])
  b,count=map(int,frame[start+tick//2+1])
  assert n in (1,3) and cmd[a,0]==0
  row=np.zeros((3,12),dtype='f')
  for j in range(n):
   value=cmd[a+j,1:].view('<f4')
   if tick%2 and j<count and cmd[b+j,0]==cmd[a+j,0]:
    value=(value+cmd[b+j,1:].view('<f4'))*.5
   row[j]=value
  pair=0 if n==1 else int(cmd[a+1,0])
  assert not pair or cmd[a+2,0]==pair+1
  print('{%d,{'%pair+','.join('{'+','.join('%.9g'%v for v in r)+'}' for r in row)+'}},',file=out)
 print('};',file=out)
