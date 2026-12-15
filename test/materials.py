"""Check the actual SD asset maps, their UVs and the two visible material variants."""
import json,struct
from pathlib import Path
import numpy as np
from PIL import Image
P=Path(__file__).resolve().parents[1]
B=P/'build';D=B/'materials'
meta=json.loads((D/'index.json').read_bytes())
assert len(meta['charts'])==44 and len(meta['views'])==8
assert len({c['key'] for c in meta['charts']})==len(meta['charts'])
for c in meta['charts']:
 for n in range(3):
  with Image.open(D/f"{c['name']}_{n}.png") as im:
   assert im.size==(256,256)
   im.verify()
for name in ('live','blank'):
 for d in meta['views']:
  for suffix in ('','_id'):
   with Image.open(D/f"{name}_{d['index']}{suffix}.png") as im:
    assert im.size==(256,256)
    im.verify()
def maps(f,n):
 out=[]
 for _ in range(n):
  w,h=struct.unpack('<HH',f.read(4))
  out.append(np.frombuffer(f.read(2*w*h),'<u2').reshape(h,w))
 return out
with (P/'romfs/performance.bin').open('rb') as f:
 assert f.read(4)==b'AC10'
 tex=maps(f,json.loads((B/'performance.json').read_bytes())['textures'])
 sizes={n:sum(a.shape==(n,n) for a in tex) for n in [8,128,256]}
 assert sizes[256] and sizes[128] and sum(sizes.values())==len(tex)
with (P/'romfs/closeups.bin').open('rb') as f:
 magic,count,spans,total=struct.unpack('<4sIII',f.read(16))
 assert magic==b'EXT5'
 textures=maps(f,count)
 batch=np.frombuffer(f.read(spans*12),'<u4').reshape(spans,3)
 out={}
 for role,material,n in batch:
  verts=np.frombuffer(f.read(n*16),'u1').reshape(-1,16)
  if role not in [6,7]:continue
  tex=textures[material]
  uv=verts.view('<i2')[:,4:6]
  colors=verts[:,12:15]
  metal=tex.size>64
  assert len(np.unique(colors,axis=0))>3
  if metal:
   assert len(np.unique(tex))>16 and np.ptp(uv[:,0].astype(int))>128 and np.ptp(uv[:,1].astype(int))>128
  else:assert (tex==65535).all()
  out[int(role),metal]=dict(n=int(n),distinct=len(np.unique(tex)),rgb=colors.mean(0).round(2).tolist(),levels=len(np.unique(colors,axis=0)))
 assert not f.read() and sum(batch[:,2])==total
 assert len(out)==4
 for metal in (True,False):assert out[6,metal]['n']==out[7,metal]['n']
 a,b=out[6,False]['rgb'],out[7,False]['rgb']
 assert a[0]>a[2] and b[2]>b[0]
info={'charts':len(meta['charts']),'angles':len(meta['views']),'maps':sizes,'surfaces':{str(k):v for k,v in out.items()}}
print(info)
(B/'materials.json').write_text(json.dumps(info,indent=2))

