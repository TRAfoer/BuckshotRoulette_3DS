"""Match the two returns to the sampled Godot silhouette on the actual Old 3DS LCDs."""
import hashlib, json, subprocess, sys
from pathlib import Path
import numpy as np
from PIL import Image
from camera_lab import traces
P=Path(__file__).resolve().parents[1]
B=P/'build'
D=P/'intermediate/recovery_ref'
old=P/'test/fixtures/r18'
def read(p):return json.loads(p.read_bytes())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def im(p):return np.asarray(Image.open(p).convert('RGB'))
def measure(folder):
 tag='r18' if folder==old else 'r24'
 b=folder/'build'
 log=(folder/f'intermediate/az/{tag}-showcase.log').read_text(errors='replace')
 run=read(b/'screens/showcase.json')
 assert run['process_exit'] and not run['memory_errors'] and run['options']['citra_is_new_3ds']=='Old 3DS'
 assert run['sha256']==sha(folder/'intermediate/showcase.3dsx')
 movie=b/run['video']
 assert run['video_sha256']==sha(movie)
 rows=traces('showcase',run,log.replace('R18CAM','R24CAM'))
 timeline=[list(map(int,row.split())) for row in (b/'showcase.tsv').read_text().splitlines()]
 def first(segment,check):
  _,start,n=timeline[segment]
  return next(r['lcd_tick'] for r in rows if start-120<r['lcd_tick']<start+n and check(r))
 starts=[first(17,lambda r:r['flags']&4)+246,first(28,lambda r:r['place']==3)]
 out=dict(app=run['sha256'],video=run['video_sha256'],starts=starts,samples=[])
 for start in starts:
  # The historical capture lacks dense PNGs. Its encoded stream is used
  # only for the regression baseline. Test the new LCDs with raw hashes.
  start=(start+3)//2*2
  if folder==old:
   rgb=subprocess.check_output(['ffmpeg','-v','error','-ss',str(start/60),'-i',str(movie),'-frames:v','67','-vf',
    'crop=800:480:0:0,scale=400:240:flags=neighbor','-pix_fmt','rgb24','-f','rawvideo','-'])
   frames=np.frombuffer(rgb,'u1').reshape(-1,240,400,3)
  def lcd(t):
   if folder==old:return frames[t//2]
   x=im(b/f'screens/showcase_{start+t}.png')
   assert hashlib.sha256(x.tobytes()).hexdigest()==run['screens'][str(start+t)]
   return x[:240]
  y,x=np.ogrid[:240,:400]
  sample=[]
  for t in range(0,133,6):
   k=min(t,120)
   r,g,bl=im(D/f'head_{k}_mask.png').transpose(2,0,1)
   mask=(g>245)&(r>215)&(bl>195)&(x>=170)&(x<226)&(y<138)
   assert 560<mask.sum()<1900
   # The bound hands cross the chin and nose for the first half second.
   # Measure the unobstructed forehead in BOTH clips for this interval.
   if t<36:
    mask&=y<80
    assert mask.sum()>220
   a=im(D/f'head_{k}_source.png')[mask]
   m=lcd(t)[mask]
   sample.append([t,round(float(a.mean()),2),round(float(m.mean()),2),int((m[:,0]>=109).sum())])
  ref,meas=np.array(sample).T[1:3]
  corr=float(np.corrcoef(ref,meas)[0,1])
  print(tag,start,'RGB at 0/1/2 s',meas[[0,10,20]],'corr',round(corr,3))
  out['samples'].append(dict(lcd_tick=start,data=sample,correlation=corr,MAE=float(abs(ref-meas).mean())))
 return out
def check(out):
 for case in out['samples']:
  _,original,lcd,bright=np.array(case['data']).T
  assert max(lcd[:7])<5 and max(bright[:7])<8,'lit too early'
  assert lcd[10]<lcd[13]<lcd[16]<lcd[20] and min(np.diff(lcd))>-3
  assert case['correlation']>.97 and case['MAE']<6
  assert max(abs(np.diff(lcd[19:])))<4
if __name__=='__main__':
 prior=measure(old)
 if '--baseline' in sys.argv:check(prior)
 assert all(min(np.array(s['data'])[:6,2])>15 for s in prior['samples'])
 new=measure(P)
 check(new)
 audit=read(B/'recovery_light.json')
 assert audit['header']==sha(B/'recovery_light.h') and audit['performance']==sha(P/'romfs/performance.bin')
 assert audit['vertices']==4098 and audit['key_count']==21
 assert all(sha(D/name)==value for name,value in audit['capture'].items())
 (B/'recovery.json').write_text(json.dumps(dict(old=prior,current=new),indent=2)+'\n')
