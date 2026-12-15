"""Compare the actual index stream with a full-scene reference for every baked camera."""
from pathlib import Path
import sys,re
P=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(P))
import os
os.environ['R3_MAPS']='1'
from test_walk import *
config={k:int(v) for k,v in re.findall(r'#define (\w+) (\d+)',(B/'route.h').read_text())}
with (P/'intermediate/route.bin').open('rb') as f:
 rows=np.fromfile(f,'<u4',config['POSES']*8).reshape(-1,8)
 packets=np.fromfile(f,'<u4',config['BATCHES']*4).reshape(-1,4)
 ix=np.fromfile(f,'<u2').astype('i')
assert len(ix)==config['INDICES']
labels=json.loads((P/'support/walk/intermediate/names.json').read_bytes())
meta=json.loads((B/'route.json').read_text())
assert len(meta)==len(rows)
colors=np.frombuffer((P/'intermediate/world.bin').read_bytes(),'u1',nv*16,160+52*nd).reshape(nv,16)[:,12:]/255.
te=np.asarray([255,255,255,0,0,0],'u1')
scale=120/math.tan(fov*math.pi/360)
def render(v,parts):
 img=np.zeros((240,400,3),np.uint8);z=np.zeros((240,400));own=np.full((240,400),-1,'i')
 for g,tris in parts:
  texture,flags=draws[g][:2]
  raster(img,z,own,int(g)*10000,v,tris,tex[texture],flags,scale,near,far,te,None)
 return img,own
import lenses
small,broad=lenses.tableViews()
tracks=np.vstack([lenses.sample('14_a005'),lenses.sample('14_a002'),lenses.sample('14_a004'),lenses.sample('14_a004')[-1:],lenses.sample('14_a003'),small,broad,lenses.pad,lenses.donor])
np.testing.assert_array_equal(rows[:,:6].view('<f4'),tracks[:,:6])
# Recover the complete set of dynamic triangles from the desk pass.
parts=np.zeros(ni//3,dtype='u1')
first,n=rows[config['CAM_TABLE'],6:]
for g,actor,count,off in packets[first:first+n]:
 if not actor:continue
 k,l=draws[g][4:6]
 tris=ids[k:k+l].reshape(-1,3)
 subset=ix[off:off+count].reshape(-1,3)+draws[g][6]
 match={tuple(s) for s in subset}
 which=[tuple(s) in match for s in tris]
 parts[k//3:(k+l)//3][which]=actor
# Independently mask the first of the two instances in these three
# surface groups. The other bottle on the floor remains in the scene.
for g in (4,13,16):
 assert labels[g]==['restroom_CLUB/pill bottle main','restroom_CLUB/Cylinder_026']
 k,n=draws[g][4:6]
 assert n%6==0
 parts[k//3:k//3+n//6]=19
assert (parts==19).sum()==372
results=[]
for i,row in enumerate(rows):
 stage=meta[i]['stage']
 c=row[:6].view('f')
 scale=120/math.tan(float(tracks[i,6])*math.pi/360)
 first,n=row[6:]
 bm=np.empty((3,3),'f')
 app.coords(c.ctypes.data,bm.ctypes.data)
 v=np.column_stack([(xyz-c[:3])@bm.T,uv,colors])
 doors=0 if i<config['CAM_CORRIDOR'] else 1 if i<config['CAM_TABLE'] else 3
 groups=choose(c,doors,0)
 table=stage in ('table','focus','pad','donor')
 reference=[]
 for g in groups:
  if stage in ('bath','pills','exit') and g in (11,12):continue
  if stage in ('corridor','enter') and g in (110,111):continue
  if table and draws[g][2]!=2 and not any('Cube_120_CLUB' in s for s in labels[g]):continue
  if stage in ('pad','donor') and not any(s.startswith('tabletop parent/') or 'table under blocker' in s for s in labels[g]):continue
  k,l=draws[g][4:6]
  roles=parts[k//3:(k+l)//3]
  keep=(roles==0) if table else ((roles==0)|((roles>=4)&(roles<19)))
  if keep.any():reference.append((g,ids[k:k+l].reshape(-1,3)[keep].ravel()))
 actual=[]
 for g,part,count,off in packets[first:first+n]:
  if part:continue
  actual.append((g,ix[off:off+count]+draws[g][6]))
 a,owner=render(v,reference);b,_=render(v,actual)
 bad=np.any(a!=b,axis=2)
 delta=int(bad.sum())
 if delta and len([r for r in results if r['delta']])<6:print('delta',i,delta,np.unique(owner[bad]//10000),flush=True)
 results.append(dict(index=i,stage=stage,delta=delta))
 if i%240==0:print(i,flush=True)
(B/'visibility.json').write_text(json.dumps(results,indent=1))
print(len(results),'static views, changed pixels',sum(r['delta'] for r in results))
assert not any(r['delta'] for r in results)
