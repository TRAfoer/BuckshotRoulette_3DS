"""Check the rendered Old 3DS views against the authored display and contact passes."""
import numpy as np,json,hashlib
from pathlib import Path
from PIL import Image
from scipy.ndimage import maximum_filter
P=Path(__file__).resolve().parents[1]
B=P/'build'
old=P/'test/fixtures/r21'
def recording(folder):
 info=json.loads((folder/'build/screens/showcase.json').read_bytes())
 assert info['sha256']==hashlib.sha256((folder/'intermediate/showcase.3dsx').read_bytes()).hexdigest()
 assert info['process_exit'] and not info['memory_errors'] and not info['from_sd']
 def cap(i):
  with Image.open(folder/f'build/screens/showcase_{i}.png') as im:
   assert im.size==(400,480) and im.mode=='RGB'
   assert hashlib.sha256(im.tobytes()).hexdigest()==info['screens'][str(i)],(folder.name,i)
   return np.asarray(im,dtype=np.int16)
 return info['sha256'],cap

def contact_mask(read,off,on):
 diff=read(off)-read(on)
 # The two halves differ only in the contact pass within the table area.
 assert diff[130:].min()==0 and not diff[400:].any()
 return np.any(diff>0,axis=2)

def overlap(original,current,region):
 a,b=original[region],current[region]
 before,after=int(a.sum()),int(b.sum())
 assert before>0 and after>0
 shared=int((a&b).sum())
 iou=shared/int((a|b).sum())
 recall=maximum_filter(b,size=3)[a].mean()
 precision=maximum_filter(a,size=3)[b].mean()
 # A darker table can leave a lit pixel and its shadow in the same
 # quantized band. Retain both the old footprint and its spatial detail.
 assert .82*before<=after<=1.20*before,(region,before,after)
 assert iou>.63 and shared/after>.80 and shared/before>.70,(region,shared,before,after)
 assert min(recall,precision)>.94,(region,recall,precision)
 return dict(reference=before,current=after,intersection=shared,iou=round(iou,4),
             recall_1px=round(float(recall),4),precision_1px=round(float(precision),4))

previous,baseline=recording(old)
current,cap=recording(P)
assert previous!=current
result={'capture':current,'reference':previous,'contacts':{},'display':{}}
for k,off,on in [('full',11375,11500),('sparse',11600,11725)]:
 original=contact_mask(baseline,off,on)
 shadow=contact_mask(cap,off,on)
 top=overlap(original,shadow,np.s_[130:240,:])
 bottom=overlap(original,shadow,np.s_[240:380,:])
 assert top['reference']>300 and bottom['reference']>800
 upper,lower=top['current'],bottom['current']
 assert upper>300 and lower>700
 assert shadow[240:380,160:208].sum()>250 and shadow[263:283,236:260].sum()>15
 if k=='sparse':
  assert not shadow[240:380,40:90].any() and not shadow[240:380,306:].any()
 result['contacts'][k]={'upper':upper,'lower':lower,'off':off,'on':on,
                       'overlap':{'upper':top,'lower':bottom}}
assert result['contacts']['full']['lower']>2*result['contacts']['sparse']['lower']
def glow(im):
 r,g,b=im[62:160,104:275,:3].transpose(2,0,1)
 return (g>=183)&(g>=r)&(g>=b)
for key,t in [('idle',11850),('full',11925),('skulls',12075)]:
 src=glow(np.asarray(Image.open(B/f'godot/monitor_{key}_source.png')))
 gpu=glow(cap(t))
 recall=maximum_filter(gpu,size=5)[src].mean()
 precision=maximum_filter(src,size=5)[gpu].mean()
 assert recall>.93 and precision>.93,(key,recall,precision)
 result['display'][key]=dict(t=t,recall=round(recall,4),precision=round(precision,4))
blink=[int(glow(cap(i))[65:,125:].sum())for i in range(12225,12326,25)]
assert max(blink)>50 and not min(blink)
result['blink']=blink
# Check slot placement and actual packed mesh centre, including the brass end.
import struct,re
src=P.parent/'NDS/nds_first_person_test/nitrofs_independent_layers_release/clips/use_play_load/ammo.bin'
original=np.fromfile(src,'<i4',offset=32).reshape(-1,97)[60,1:].reshape(8,12)[:,9:]/4096
raw=(B/'extras.h').read_text().split('previewPoints[8][3]=')[1].split(';')[0]
points=np.array(json.loads(raw.replace('{','[').replace('}',']')))
assert np.allclose(points,original) and np.all(np.diff(points[:,2])>.54)
with (P/'romfs/closeups.bin').open('rb') as f:
 magic,tex,draws,_=struct.unpack('<4s3I',f.read(16))
 for _ in range(tex):
  w,h=struct.unpack('<2H',f.read(4));f.seek(2*w*h,1)
 parts=np.frombuffer(f.read(12*draws),'<u4').reshape(-1,3)
 heights=[]
 for role,id,n in parts:
  pos=np.frombuffer(f.read(16*n),'<i2').reshape(-1,8)[:,:3]/1024
  if role==8:assert n==66
  if role in (6,7):
   h=pos[:,1]+points[0,1];heights.append([float(h.min()),float(h.max())])
   assert h.min()<-.71 and h.max()>-.41 and abs((h.min()+h.max())*.5-points[0,1])<.001
 assert len(heights)==4
result['heights']=heights
print(result)
(B/'table.json').write_text(json.dumps(result,indent=2))
