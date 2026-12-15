"""Pack phase-local vertex streams, vertex-index lists and a single shared texture store."""
from pathlib import Path
import json,struct,re,io
import numpy as np
P=Path(__file__).resolve().parent
I=P/'intermediate';B=P/'build';O=P/'romfs'
config={k:int(v) for k,v in re.findall(r'#define (\w+) (\d+)',(B/'route.h').read_text())}
world=(I/'world.bin').read_bytes()
magic,nv,ni,nd,nt,ps,uvs,fov,near,far=struct.unpack_from('<4s4I5f',world)
assert magic==b'WLK2'
groups=np.ndarray((nd,7),'<u4',world,offset=160,strides=(52,4))
verts=np.frombuffer(world,'V16',offset=160+nd*52)
assert len(verts)==nv
with (I/'route.bin').open('rb') as f:
 rows=np.fromfile(f,'<u4',config['POSES']*8).reshape(-1,8)
 batches=np.fromfile(f,'<u4',config['BATCHES']*4).reshape(-1,4)
 ix=np.fromfile(f,'<u2').astype('i')
assert len(ix)==config['INDICES']
data=io.BytesIO((I/'textures.bin').read_bytes())
assert data.read(8)==struct.pack('<4sI',b'T3D1',nt)
tex=[]
for _ in range(nt):
 w,h,a,n=struct.unpack('<4I',data.read(16))
 tex.append((w,h,a,data.read(n)))
assert not data.read()
# The hold at the corridor door is a natural point for the entry bank.
ranges={'bath':0,'approach':config['CAM_CORRIDOR'],'table':config['CAM_TABLE']}
stats={}
labels=json.loads((P/'support/walk/intermediate/names.json').read_bytes())
wells={i for i,ns in enumerate(labels) if all('tabletop interior device parent' in s and 'blinker' not in s for s in ns)}
assert len(wells)==8
def lightDeck(pool,pieces):
 # Copy the calibrated light of each unlined lid to the corresponding
 # raised playing surface. In the calibration photos these are hidden.
 vb=verts[pool].copy().view('u1').reshape(-1,16)
 xyz=vb.view('<i2')[:,:3]*ps
 def part(a):
  return np.searchsorted(pool,np.unique(np.concatenate([idx for t,f,k,idx in pieces if k==a])))
 for k in range(4):
  dst,src=part(k+4),part(k+8)
  top=src[xyz[src,1]>xyz[src,1].max()-.025]
  # Match corners in X/Z after centring the two panels.
  def local(ii):
   x=xyz[ii][:,[0,2]]
   return x-(x.max(0)+x.min(0))*.5
  nearest=np.linalg.norm(local(dst)[:,None]-local(top)[None,:],axis=2).argmin(1)
  h=xyz[dst,1].max()-xyz[dst,1]
  factor=np.where(h<.028,1.,np.where(h<.18,.55,.26))
  vb[dst,12:15]=np.clip(vb[top[nearest],12:15]*factor[:,None],0,255).round()
 for t,flags,actor,idx in pieces:
  j=np.searchsorted(pool,np.unique(idx))
  if actor==12 and t==32:
   # The rotated face was below the table when the original photographs were taken.
   back=j[xyz[j,1]<-.837]
   vb[back,12:15]=np.maximum(vb[back,12:15],[138,112,107])
  if actor==12 and t==63:
   vb[j,12:15]=np.maximum(vb[j,12:15],[150,113,109])
 from well_light import calibrate
 calibrate(vb,pool,pieces,int(rows[config['CAM_TABLE'],7]))
 return vb.tobytes()
# Preserve original draw partitions after batching. The mixed group has two
# contiguous submeshes with the same material but different animation parents.
def articulated(gi,actor,indices):
 if actor!=1:return 0
 ns=labels[gi]
 if gi==136:
  assert len(ns)==1 and ns[0].endswith('/shotgun cut segment') and indices==426
  return 128
 if gi in (69,71):
  assert ns[0].endswith('/shell parent') and indices==246
  return 16  # placeholder, replaced by a version with the correct material
 if gi==82:
  assert len(ns)==1 and ns[0].endswith('forearm_003')
  return 32
 if gi==117:
  assert len(ns)==2 and ns[1].endswith('carrier_003') and indices==954
  return 64|(810<<8)
 return 0
def encode(name,lo,hi,out):
 start=out.tell()
 records=rows[lo:hi].copy()
 first=records[0,6];end=records[-1,6:].sum()
 records[:,6]-=first
 pieces=[];maps=set()
 for g,actor,n,k in batches[first:end]:
  texid,flags,room,door,_,_,base=map(int,groups[g])
  if name=='table':
   assert room!=0
   # Only shared exterior wall fragments can cross this boundary.
   if room==1:
    assert all('Cube_120_CLUB' in s for s in labels[g])
  maps.add(texid)
  hands=name in ('approach','table') and g==114
  if hands:assert all('dealer hands' in x for x in labels[g])
  receiver=0x80000000 if name=="table" and g in (73,81,90,93,98,118,120,127,132,134) else 0
  pieces.append((texid,(flags&3)|receiver|articulated(g,actor,n)|(8 if hands else 0)|(4 if name=="table" and g in wells else 0),int(actor),ix[k:k+n]+base))
 pool=np.unique(np.concatenate([p[-1] for p in pieces]))
 assert len(pool)<65536
 cache={};stream=bytearray();draw=bytearray()
 for texid,flags,actor,idx in pieces:
  local=np.searchsorted(pool,idx).astype('<u2')
  assert np.array_equal(pool[local],idx)
  blob=local.tobytes()
  if blob not in cache:
   if len(stream)%4:stream.extend(bytes(2))
   cache[blob]=len(stream)//2
   stream.extend(blob)
  draw.extend(struct.pack('<5I',texid,flags,actor,len(local),cache[blob]))
 vb=lightDeck(pool,pieces) if name=="table" else verts[pool].tobytes()
 out.write(records.tobytes()+draw+vb+stream)
 stat=dict(offset=start,first=lo,poses=hi-lo,batches=len(pieces),vertices=len(pool),indices=len(stream)//2,
           vbo=len(vb),ibo=len(stream),textures=sum(len(tex[t][3]) for t in maps),ids=sorted(maps),
           cpu_meta=records.nbytes+len(draw),stock=0)
 stat['linear']=sum(stat[k] for k in ('vbo','ibo','textures','stock'))
 stats[name]=stat

with (O/'scenes.bin').open('wb') as out:
 for (name,lo),hi in zip(ranges.items(),list(ranges.values())[1:]+[len(rows)]):
  encode(name,lo,hi,out)
header=['#pragma once',f'#define TEXTURES {nt}',f'#define BANKS {len(stats)}',
        'enum { BANK_BATH,BANK_APPROACH,BANK_TABLE,BANK_MENU,BANK_CAR };',
        f'static const float posScale={ps},uvScale={uvs},vfov={fov},nearClip={near},farClip={far};',
        'static const struct BankSpec {u32 offset,first,poses,batches,vertices,indices;} bankSpec[BANKS]={']
for name,s in stats.items():
 header.append('{'+','.join(str(s[k]) for k in ('offset','first','poses','batches','vertices','indices'))+'},')
 print(name,{k:v for k,v in s.items() if k!='ids'})
header+=['};','static const struct MapSpec {u32 offset,width,height,rgba,mask;} maps[TEXTURES]={']
with (O/'textures.bin').open('wb') as f:
 for i,(w,h,a,raw) in enumerate(tex):
  mask=sum((1<<j) for j,s in enumerate(stats.values()) if i in s['ids'])
  header.append(f'{{{f.tell()},{w},{h},{a},{mask}}},')
  if mask:f.write(raw)
header+=['};']
(B/'banks.h').write_text('\n'.join(header)+'\n')
old=P/'support/play'
r3=dict(vbo=nv*16,ibo=int(re.search(r'#define INDICES (\d+)',(old/'build/route.h').read_text())[1])*2,
        textures=sum(len(t[3]) for t in tex),stock=1986*16+920*6+32768)
r3['linear']=sum(r3.values())
assert len(world)==(old/'romfs/world.bin').stat().st_size
assert (old/'romfs/textures.bin').stat().st_size==8+16*nt+r3['textures']
print('R3',r3)
(B/'banks.json').write_text(json.dumps(dict(r3=r3,banks=stats),indent=2)+'\n')

