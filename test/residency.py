"""Validate every compacted batch, texture and runtime allocation, using the embedded assets and Old 3DS trace."""
from pathlib import Path
import numpy as np
import struct,json,re,hashlib
P=Path(__file__).resolve().parents[1]
B=P/'build';I=P/'intermediate';O=P/'romfs'
def read(file):
 return json.loads(file.read_bytes())
plan=read(B/'banks.json')
spec=plan['banks']
cfg=(B/'banks.h').read_text()
indexed=[list(map(int,r)) for r in re.findall(r'\{(\d+),(\d+),(\d+),(\d+),(\d+)\}',cfg)]
texdata=(O/'textures.bin').read_bytes()
with (I/'textures.bin').open('rb') as f:
 assert struct.unpack('<4sI',f.read(8))==(b'T3D1',len(indexed))
 cursor=0
 for j,(off,w,h,fmt,mask) in enumerate(indexed):
  assert struct.unpack('<4I',f.read(16))==(w,h,fmt,2*w*h)
  raw=f.read(2*w*h)
  assert mask==sum((1<<k) for k,b in enumerate(spec.values()) if j in b['ids'])
  if mask:
   assert off==cursor and texdata[off:off+len(raw)]==raw
   cursor+=len(raw)
 assert not f.read() and cursor==len(texdata)
config={k:int(v) for k,v in re.findall(r'#define (\w+) (\d+)',(B/'route.h').read_text())}
with (I/'route.bin').open('rb') as f:
 orig=np.fromfile(f,'<u4',config['POSES']*8).reshape(-1,8)
 packets=np.fromfile(f,'<u4',config['BATCHES']*4).reshape(-1,4)
 idx=np.fromfile(f,'<u2').astype('i')
raw=(I/'world.bin').read_bytes()
nv,ni,nd=struct.unpack_from('<3I',raw,4)
draws=np.ndarray((nd,7),'<u4',raw,offset=160,strides=(52,4))
vtx=np.frombuffer(raw,'u1',offset=160+nd*52).reshape(-1,16)
names=read(P/'support/walk/intermediate/names.json')
with (O/'scenes.bin').open('rb') as f:
 for label,b in spec.items():
  assert f.tell()==b['offset']
  rows=np.fromfile(f,'<u4',b['poses']*8).reshape(-1,8)
  actual=np.fromfile(f,'<u4',b['batches']*5).reshape(-1,5)
  verts=np.fromfile(f,'u1',b['vertices']*16).reshape(-1,16)
  ix=np.fromfile(f,'<u2',b['indices'])
  expected=orig[b['first']:b['first']+b['poses']]
  first=expected[0,6]
  rows[:,6]+=first
  assert np.array_equal(rows,expected) and set(actual[:,0])==set(b['ids'])
  assert max(ix)<len(verts) and len(np.unique(ix))==len(verts)
  for (g,a,n,k),(t,flags,actor,count,off) in zip(packets[first:first+b['batches']],actual,strict=True):
   assert a==actor and n==count and t==draws[g,0] and flags&3==draws[g,1]&3 and off%2==0
   assert bool(flags&0x80000000)==(label=="table" and g in (73,81,90,93,98,118,120,127,132,134))
   assert bool(flags&128)==(a==1 and g==136)
   assert bool(flags&16)==(a==1 and g in (69,71))
   assert bool(flags&32)==(a==1 and g==82)
   assert bool(flags&64)==(a==1 and g==117)
   if flags&64:assert flags>>8==810 and n==954
   assert bool(flags&8)==(label in ('approach','table') and g==114)
   assert bool(flags&4)==(label=='table' and all('tabletop interior device parent' in p and 'blinker' not in p for p in names[g]))
   r=vtx[idx[k:k+n]+draws[g,6]]
   s=verts[ix[off:off+n]]
   assert np.array_equal(r[:,:12],s[:,:12]) and np.array_equal(r[:,15],s[:,15])
   if not (flags&4 or a in (4,5,6,7,12)):assert np.array_equal(r,s)
   if label=='table':
    assert draws[g,2]==2 or all('Cube_120_CLUB' in p for p in names[g])
 assert not f.read()
from wells import static_check as check_wells
well_report=check_wells()
for texid,group in ((18,23),(47,29)):
 assert list(np.where(draws[:,0]==texid)[0])==[group]
 assert all(name.startswith('smoking dude/') for name in names[group])
 assert {label for label,b in spec.items() if texid in b['ids']}=={'bath','approach'}
def linear(n):
 # libctru rounds each VBO, IBO and texture separately.
 return (n+127)&~127

def extra(name):
 with (O/(name+'.bin')).open('rb') as f:
  magic,maps,draws,n=struct.unpack('<4s3I',f.read(16))
  assert magic==b'EXT5'
  size=linear(n*16)
  for _ in range(maps):
   w,h=struct.unpack('<HH',f.read(4))
   size+=linear(w*h*2);f.seek(w*h*2,1)
  assert len(f.read())==draws*12+n*16
  return size

def performance():
 art=read(B/'performance.json')
 n=int(re.search(r'ART_VERTS=(\d+)',(B/'takes.h').read_text())[1])
 with (O/'performance.bin').open('rb') as f:
  assert f.read(4)==b'AC10'
  sizes=[n*16]
  for _ in range(art['textures']):
   w,h=struct.unpack('<HH',f.read(4))
   sizes.append(w*h*2);f.seek(w*h*2,1)
  assert sum(sizes)==art['linear']
  return sum(map(linear,sizes))

# Each shared map is charged to the first room using it. Table geometry
# and performance are loaded with the form, then kept through both swaps.
def allocations():
 groups=['bath_fx','hall_fx','closeups','title','vehicle','form']
 sizes=[extra(name) for name in groups]
 roadside=int(re.search(r'BACKDROP_LINEAR_BYTES=(\d+)',(B/'backdrop_keys.h').read_text())[1])
 sizes[4]+=linear(roadside-128*64*2)+linear(128*64*2)
 form=sizes[5]
 seen=set()
 for label,slot in zip(('bath','approach','table'),(0,1,5),strict=True):
  b=spec[label]
  ids=set(b['ids'])
  maps={j:2*indexed[j][1]*indexed[j][2] for j in ids}
  assert b['textures']==sum(maps.values())
  assert b['vbo']==16*b['vertices'] and b['ibo']==2*b['indices']
  assert b['linear']==b['textures']+b['vbo']+b['ibo']
  sizes[slot]+=linear(b['vbo'])+linear(b['ibo'])+sum(linear(maps[j]) for j in ids-seen)
  seen.update(ids)
 assert sum(2*indexed[j][1]*indexed[j][2] for j in seen)==len(texdata)
 sizes[5]+=performance()
 return sizes,form

sizes,form=allocations()
max_cache=sum(sizes)-min(form,sizes[4])
baseline=read(P/'test/fixtures/r4/build/memory.json')['r3']
assert 0<=baseline-plan['r3']['linear']<512

event=re.compile(rb'R24(CACHE slot|BANK) (\d+) released (\d+) added (\d+) resident (\d+) peak (\d+)(?: free (\d+)| wait_us (\d+))?')
startup=(3,0,1,5,2,4)
def validate_trace(mode,data,run):
 heap=re.search(rb'Allocate linear heap target=\w+, size=([0-9a-fA-F]+)',data)
 assert heap and int(heap[1],16)==18*1024*1024, (mode,'linear heap')
 camera=list(map(int,re.findall(rb'R24CAM [^\n]*?free=(\d+)',data)))
 assert camera and 0<min(camera)<=max(camera)==camera[0]<=int(heap[1],16), (mode,'linear budget')
 budget=camera[0]
 # A background load can be part way through when a camera sample is
 # emitted. It must still fit the plan even between two CACHE records.
 assert budget-min(camera)<=max_cache,(mode,'transient allocation',budget-min(camera),max_cache)
 history=[];cache=[];waits=[];ready=set()
 current=high=previous=0
 active=None
 for match in event.finditer(data):
  number,released,added,resident,peak=map(int,match.group(2,3,4,5,6))
  if match[1]==b'CACHE slot':
   step=len(cache)
   expected=startup[step] if step<len(startup) else (5 if 4 in ready else 4)
   assert number==expected,(mode,'slot order',step,number,expected)
   remove=0;charge=sizes[number]
   if number==4:
    assert active==2,(mode,'form removed during signing')
    ready.remove(5);remove=form
   elif number==5 and 4 in ready:
    assert active in (3,0,1),(mode,'car removed during play')
    ready.remove(4);remove=sizes[4];charge=form
   assert (released,added)==(remove,charge),(mode,'cache delta',number,released,added,remove,charge)
   current+=added-released
   high=max(high,current)
   assert match[7] and 0<int(match[7])==budget-current,(mode,'free',number,match[7],budget-current)
   ready.add(number)
   cache.append(dict(slot=number,released=released,added=added,resident=resident,peak=peak,free=int(match[7])))
  else:
   # The first table activation after the corridor is signing. BANK deltas
   # are net changes since the last activation, including prefetches.
   active=5 if number==2 and active==1 else number
   assert 0<=number<=4 and active in ready,(mode,'bank before ready',number,sorted(ready))
   assert (released,added)==(max(previous-current,0),max(current-previous,0)),(mode,'bank delta',number)
   previous=current
   history.append([number,released,added,resident,peak])
   waits.append(int(match[8]) if match[8] else None)
  assert (resident,peak)==(current,high),(mode,'resident/peak',match[0],current,high)
 assert cache and len(cache)==data.count(b'R24CACHE '),(mode,'incomplete cache log')
 assert history and history==run['banks'] and len(history)==data.count(b'R24BANK '),(mode,'activation log')
 banks=[row[0] for row in history]
 if mode in ('normal','double','touch','campaign','marathon','extended'):
  assert banks[:5]==[3,0,1,2,2],(mode,'activation order',banks)
 if mode=='normal':
  assert len(cache)>=len(startup) and high==max_cache,(mode,'preload incomplete',cache)
 if run['outcome']:
  assert banks[-1]==(0 if run['outcome']=='washroom' else 3)
  assert 5 in ready and 4 not in ready,(mode,'form not restored')
 return dict(log=hashlib.sha256(data).hexdigest(),budget=budget,peak=high,cache_min_free=budget-high,
             camera_min_free=min(camera),events=cache,wait_us=waits)

def main():
 app='BuckshotRoulette.3dsx'
 package=read(B/'manifest.json')[app]['sha256']
 assert hashlib.sha256((B/app).read_bytes()).hexdigest()==package
 result=dict(r3=baseline,package=package,runs={},cache={},first_load_bytes=sizes,form_bytes=form,wells=well_report)
 required={'normal','double','touch'}
 for capture in sorted((B/'screens').glob('*.json')):
  mode=capture.stem
  if mode.endswith('_faults') or mode in ('labnew','showcase'):continue
  run=read(capture)
  if mode not in required and run.get('sha256')!=package:continue
  faults=read(capture.with_name(mode+'_faults.json'))
  assert run['from_sd'] and run['sha256']==faults['app']==package
  assert run['options']['citra_is_new_3ds']=='Old 3DS'
  data=(I/'az'/f'r24-{mode}.log').read_bytes()
  assert faults['log']==hashlib.sha256(data).hexdigest()
  assert run['memory_errors']==faults['errors']==0 and run['process_exit'] and faults['exited']
  report=validate_trace(mode,data,run)
  result['runs'][mode]=run['banks']
  result['cache'][mode]=report
  print(mode,'slots',[r['slot'] for r in report['events']],'peak',report['peak'],
        'free',report['cache_min_free'],'wait_us',report['wait_us'])
 assert required<=set(result['runs'])
 result['min_linear_free']=min(min(r['cache_min_free'],r['camera_min_free']) for r in result['cache'].values())
 result['peak_linear_bytes']=max(r['peak'] for r in result['cache'].values())
 (B/'memory.json').write_text(json.dumps(result,indent=2)+'\n')

if __name__=='__main__':main()
