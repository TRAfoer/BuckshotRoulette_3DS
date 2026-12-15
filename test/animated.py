"""Compare the cut table to the full-frustum scene while moving through the real paths."""
from pathlib import Path
import numpy as np,json,sys,re
P=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(P))
from test_walk import *
cfg={k:int(v) for k,v in re.findall(r'#define (\w+) (\d+)',(B/'route.h').read_text())}
with (P/'intermediate/route.bin').open('rb') as f:
 poses=np.fromfile(f,'<u4',cfg['POSES']*8).reshape(-1,8)
 batches=np.fromfile(f,'<u4',cfg['BATCHES']*4).reshape(-1,4)
 ix=np.fromfile(f,'<u2').astype('i')
spec=json.loads((B/'banks.json').read_bytes())['banks']['table']
with (P/'romfs/scenes.bin').open('rb') as f:
 f.seek(spec['offset']+spec['poses']*32)
 compact=np.fromfile(f,'<u4',spec['batches']*5).reshape(-1,5)
def values(name):
 line=next(l for l in (B/'decks.h').read_text().splitlines() if ' '+name+'[' in l)
 return np.array(json.loads(line.split('=')[1].strip(';').replace('{','[').replace('}',']')))
lift=values('openDeck')
sink=values('sink')/4096.
hinge=values('hinge')
base=cfg['CAM_TABLE']
import lenses
def getPose(v):
 return int(np.where(np.all(poses[:,:6].view('f')==v[:6],axis=1))[0][0])
home=getPose(lenses.sockets['HOME'])
first,n=poses[base,6:]
assert (poses[base:home+1,6:]==[first,n]).all()
streams=[]
byActor=[[] for i in range(19)]
for (g,a,count,k),(_,flags,actor,_,_) in zip(batches[first:first+n],compact[:n],strict=True):
 assert a==actor
 tri=ix[k:k+count]+draws[g][6]
 byActor[a].extend(tri)
 streams.append((g,a,tri,flags))
sets=[np.unique(v).astype(int) for v in byActor]
# No seam vertex may be shared with another independent rigid part.
for a in [*range(4,13),16,17]:
 assert all(not np.intersect1d(sets[a],sets[b]).size for b in range(19) if b!=a)
assert [len(v)//3 for v in byActor[4:13]]==[20]*8+[861]
assert [len(v)//3 for v in byActor[16:18]]==[32,20]
def caseTrack(name):
 line=next(l for l in (B/'case_tracks.h').read_text().splitlines() if ' '+name+'[' in l)
 return np.array(json.loads(line.split('=')[1].strip(';').replace('{','[').replace('}',']')))[[0,3],:,3::4]
platforms={k:caseTrack(k) for k in ('caseRise','caseSink')}
def blend(a,b,t):
 return int(np.floor(a+(b-a)*t*t*(3-2*t)+.5))
def sequence():
 for name,path in platforms.items():
  for i in range(2*path.shape[1]-1):
   yield name,i,home,lift[-1],0.,True
 for i in range(2*len(lift)-1):
  j=i//2
  yield 'open',i,home,(lift[j]+lift[j+i%2])*.5,0.,True
 for name in ('showAngle','hideAngle'):
  path=values(name)
  for i in range(2*len(path)-1):
   yield name,i,home,lift[-1],np.interp(i*.5,np.arange(len(path)),path),False
 for i,d in enumerate(sink):
  c=getPose(lenses.pan(lenses.sockets['ENEMY'],lenses.sockets['HOME'])[min(i*2,36)])
  m=lift[-1].copy();m[:4]+=d
  yield 'clear',i,c,m,0.,24<i<72
def render(parts,v):
 im=np.zeros((240,400,3),'u1');owner=np.zeros((240,400),'i');depth=np.zeros((240,400))
 for g,tri in parts:
  texture,flags=draws[g][:2]
  raster(im,depth,owner,0,v,tri,tex[texture],flags,scale,near,far,te,None)
 return im,depth
scale=120/math.tan(fov*math.pi/360)
te=np.asarray([255,255,255,0,0,0],'u1')
results=[]
for label,i,c,m,angle,moving in sequence():
 cam=poses[c,:6].view('f')
 mat=np.zeros((3,3),'f')
 app.coords(cam.ctypes.data,mat.ctypes.data)
 pos=xyz.copy()
 for a,t in enumerate(m):pos[sets[4+a]]+=t
 if label in platforms:
  for a,d in enumerate(platforms[label]):
   pos[sets[16+a]]+=(d[i//2]+d[(i+1)//2])*.5
 q=np.cos(angle);s=np.sin(angle)
 pos[sets[12]]=(pos[sets[12]]-hinge)@np.array([[q,s,0],[-s,q,0],[0,0,1]])+hinge
 v=np.column_stack([(pos-cam[:3])@mat.T,uv,color])
 allParts=[]
 for g in choose(cam,3,0):
  k,length=draws[g][4:6]
  allParts.append((g,ids[k:k+length]))
 actual=[(g,tri) for g,a,tri,f in streams if a!=2 and (moving or not ((f&4 and not (label.endswith('Angle') and i<20)) or 8<=a<12))]
 x,dx=render(allParts,v);y,dy=render(actual,v)
 delta=int(np.any(x!=y,axis=2).sum())
 depth=int((abs(dx-dy)>1e-6).sum())
 results.append(dict(clip=label,pose=i,camera=c,delta=delta,depth=depth,triangles=sum(len(t) for g,t in actual)//3))
 if (delta or depth) and i%4==0:print(label,i,delta,depth)
(B/'animated.json').write_text(json.dumps(results,indent=1))
print(len(results),'poses',sum(x['delta'] for x in results),'changed pixels',sum(x['depth'] for x in results),'depth mismatches')
assert not any(x['delta'] or x['depth'] for x in results)
