"""Compare released LCDs to the source head region at matched points in the entrance."""
from pathlib import Path
from hashlib import sha256
import json,sys
import numpy as np
from PIL import Image
P=Path(__file__).resolve().parents[1]
D=P/'intermediate/arrival_ref'
B=(Path(sys.argv[1]).resolve() if len(sys.argv)>1 else P)/'build'
def read(p):return json.loads(p.read_bytes())
def pixels(p):return np.asarray(Image.open(p).convert('RGB'))
def digest(p):return sha256(p.read_bytes()).hexdigest()
if B==P/'build':
 sys.path.insert(0,str(P))
 from source_data import path
 audit=read(B/'arrival_light.json')
 assert audit['header']==digest(B/'arrival_light.h') and audit['scenes']==digest(P/'romfs/scenes.bin')
 assert audit['key_count']==21 and audit['vertices']==2749
 assert all(digest(D/k)==sha for k,sha in audit['capture'].items())
 n=P.parent/'NDS/nds_first_person_test/build'
 assert audit['inputs']==dict(main=digest(path('main')),
    root=digest(n/'dealer_motion_policy_samples/c01_p33_a002.json'),
    light=digest(n/'full_samples/c01_p14_a003.json'),
    camera=digest(P/'intermediate/rig/c01_p14_a003.json'))
run=read(B/'screens/club.json')
assert run['from_sd'] and run['process_exit'] and not run['memory_errors']
assert run['sha256']==digest(B/'BuckshotRoulette.3dsx')
assert run['video_sha256']==digest(B/run['video'])
assert run['taps']['1050']==[160,120]
assert [a[0] for a in run['banks']]==[3,0,1,2]
assert abs(run['bank_frames'][-1]-1380)<=3
def shot(t):
 im=pixels(B/f'screens/club_{t}.png')
 assert run['screens'][str(t)]==sha256(im.tobytes()).hexdigest()
 return im[:240]
y,x=np.ogrid[:240,:400]
def mask(t):
 r,g,b=pixels(D/f'head_{t}_mask.png').transpose(2,0,1)
 return (g>245)&(r>215)&(b>195)&(x>=170)&(x<226)&(y<138)
data=[]
for tick in range(0,121,6):
 a=pixels(D/f'head_{tick}_source.png')
 b=shot(1298+tick)
 m=mask(tick)
 assert 560<m.sum()<1900
 def stats(img):
  q=img[m]
  return dict(mean=round(float(q.mean()),2),bright=int((q[:,0]>=109).sum()),lit=round(float((q[:,0]>0).mean()),3))
 data.append(dict(t=tick,source=stats(a),lcd=stats(b)))
ref=np.array([row['source']['mean'] for row in data])
meas=np.array([row['lcd']['mean'] for row in data])
print('source',ref,'LCD',meas)
# Source starts dark. The first highlights precede the lower part of the face.
assert max(ref[:7])<1 and max(meas[:7])<5, 'premature head in dark doorway'
assert max(abs(meas-ref))<10 and np.mean(abs(meas-ref))<5
assert min(np.diff(meas))>-3 and max(np.diff(meas))<11
assert np.corrcoef(meas,ref)[0,1]>.975
assert not any(v['lcd']['bright']>4 for v in data[:7])
assert 0<meas[10]<meas[13]<meas[16]<meas[20]
# Table starts under the same camera; the source SetupWaiver has already placed the paper.
def sheet(t):return int((shot(t)[146:217,168:227,0]>180).sum())
print('paper',sheet(1378),sheet(1384))
assert min(sheet(1378),sheet(1384))>650 and abs(sheet(1378)-sheet(1384))<220
# Sample across the actual switch, including the frames not used to fit keys.
cut=[float(shot(t)[mask(83)].mean()) for t in range(1376,1390,2)]
assert max(abs(np.diff(cut)))<5 and min(np.diff(cut))>-2,cut
report=dict(seam=cut,sha256=run['sha256'],video=run['video_sha256'],samples=data,
 mean_error=float(abs(meas-ref).mean()),correlation=float(np.corrcoef(meas,ref)[0,1]))
if B==P/'build':(B/'arrival.json').write_text(json.dumps(report,indent=2)+'\n')
