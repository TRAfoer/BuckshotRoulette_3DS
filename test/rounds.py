"""Check actual LCD captures for round state, delivery continuity and grid timing."""
from pathlib import Path
import hashlib,json
import numpy as np
from PIL import Image
from scipy.ndimage import maximum_filter
P=Path(__file__).resolve().parents[1]
B=P/'build'
S=B/'screens'
raw=lambda p:np.asarray(Image.open(p).convert('RGB'),dtype=np.int16)
def cap(t,mode='showcase'):return raw(S/f'{mode}_{t}.png')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
sd=sha(B/'BuckshotRoulette.3dsx')
qa=sha(P/'intermediate/showcase.3dsx')
assert sd!=qa
for m in ('normal','double','touch','showcase'):
 info=json.loads((S/f'{m}.json').read_bytes())
 assert info['sha256']==(qa if m=='showcase' else sd) and info['process_exit']
timeline=[list(map(int,line.split())) for line in (B/'showcase.tsv').read_text().splitlines()]
report={'sd':sd,'showcase':qa,'displays':[]}
def mask(im):
 r,g,b=im[72:139,128:204,:].transpose(2,0,1)
 return (g>=160)&(g>=r)&(g>=b)
def lamps(im):
 m=mask(im)
 return [int(m[y-74:y-69,x-130:x-125].sum()) for x,y in [(142,109),(162,116),(185,124)]]
for j in range(4):
 src=raw(B/f'godot/progress_{j+1}_source.png')
 _,start,n=timeline[41+j]
 assert n==216
 seq={t:lamps(cap(t)) for t in range(start+35,start+154,4)}
 k=j%3
 t=max(seq,key=lambda t:seq[t][k])
 gpu=mask(cap(t))
 ref=mask(src)
 recall=maximum_filter(gpu,size=5)[ref].mean()
 precision=maximum_filter(ref,size=5)[gpu].mean()
 vals=[q[k] for q in seq.values()]
 row=dict(t=t,source=lamps(src),gpu=seq[t],minimum=min(vals),recall=round(float(recall),4),precision=round(float(precision),4))
 print(row)
 assert min(vals)==0 and seq[t][k]>8 and max(x for h,x in enumerate(seq[t]) if h!=k)<5
 assert recall>.95 and precision>.95
 report['displays'].append(row)
# Check the full illuminated intervals in the SD run. A single frame
# may fall between pulses when SD and DSP startup timings change.
seq={t:lamps(cap(t,'normal')) for t in range(1920,2092,2)}
active=np.array([a[0]>8 for a in seq.values()])
beats=np.flatnonzero(active&~np.r_[False,active[:-1]])*2+1920
assert len(beats)>=3 and np.all((np.diff(beats)>=32)&(np.diff(beats)<=40)),beats
assert all(max(a[1:])<5 for a in seq.values())
report['normal_blinks']=beats.tolist()
report['normal_peak']=max(seq,key=lambda t:seq[t][0])
# While the camera finishes the pan, the case should remain in view even if
# the clip has ended. The multi-line dialogue keeps it open for another 5 s.
def lid(im):
 # The SD pan can still be in flight in the first sample. Keep the 83 x 37
 # footprint and the same coverage requirement, tracking its vertical offset.
 # During a bank read the first sample can show the fully open lid at
 # y=101 instead of y=58. Require *both* side rims along the full height
 # so another dark patch cannot pass as the 83 x 37 lid.
 dark=(im[58:148,155:238].max(2)<16).sum(1)
 spans=np.convolve(dark,np.ones(37,dtype=int),'valid')
 y=58+int(spans.argmax())
 for x in (133,243):
  assert (im[y:y+37,x:x+18].max(2)>80).any(1).all(), ('missing rim',x,y)
 report.setdefault('case_y',[]).append(y)
 return int(spans.max())
holds=[lid(cap(i,'touch')) for i in (2700,2725,2750)]
holds.extend(lid(cap(i)) for i in range(13975,14276,25))
assert min(holds)>2850,holds
report['case']=holds
def yellow(im):
 r,g,b=im.transpose(2,0,1)
 return int(((r>180)&(g>165)&(b<100)).sum())
grid=timeline[48][1]
samples={t:[yellow(c[:170]),yellow(c[240:380])] for t in range(grid-18,grid+90,2) for c in (cap(t),)}
peaks=[]
for i in range(2):
 active=np.array([s[i] for s in samples.values()])>1400
 starts=np.nonzero(active&~np.r_[False,active[:-1]])[0]
 assert len(starts)==2 and 5<=starts[1]-starts[0]<=7,(i,samples)
 # Different zooms give the two LCD grids different areas. Their peak
 # intensity must coincide even if the wider one reaches 1400 pixels first.
 stops=np.nonzero(active&~np.r_[active[1:],False])[0]
 values=np.array([s[i] for s in samples.values()])
 indices=[a+np.argmax(values[a:b+1]) for a,b in zip(starts,stops,strict=True)]
 peaks.append([list(samples)[idx] for idx in indices])
 assert 10<=peaks[-1][1]-peaks[-1][0]<=14
assert peaks[0]==peaks[1],peaks
report['grid']=peaks[0]
# Check both the normal SD dialogue and the later single-use remarks.
def line(im):
 block=im[188:220,87:314,:]
 return int((block.min(2)==255).sum()) if np.mean(block.max(2)==0)>.8 else 0
lines=[line(cap(t)) for t in (13300,13650,14050,14225,14575,14775,15075,15400)]
assert min(lines)>100 and line(cap(13475))==0,lines
assert line(cap(2350,'normal'))>100 and line(cap(2650,'normal'))>100
report['lines']=lines
print('grid',peaks,'case',min(holds),'dialogue',lines)
(B/'rounds.json').write_text(json.dumps(report,indent=2)+'\n')
