"""Audit all native performance spans in the actual SD payload."""
from pathlib import Path
import hashlib,struct,re,json,io
import numpy as np
if __package__:from .shared_view import indexed_stock
else:from shared_view import indexed_stock
P=Path(__file__).resolve().parents[1]
B=P/'build'
spec=json.loads((B/'performance.json').read_bytes())
blob=(P/'romfs/performance.bin').read_bytes()
assert hashlib.sha256(blob).hexdigest()==spec['sha256']
indexed=indexed_stock(P,blob)
package=(B/'BuckshotRoulette.3dsx').read_bytes()
assert blob in package
if indexed:assert (P/'romfs/stock.bin').read_bytes() in package
del package
abi=dict((k,int(v)) for k,v in re.findall(r'ART_(\w+)=(\d+)',(B/'takes.h').read_text()))
f=io.BytesIO(blob)
assert f.read(4)==b'AC10'
linear=0
for _ in range(abi['MAPS']):
 w,h=struct.unpack('<HH',f.read(4))
 assert 8<=w<=1024 and 8<=h<=1024 and not ((w-1)&w or (h-1)&h)
 linear+=2*w*h
 f.seek(w*h*2,1)
part=np.frombuffer(f.read(abi['SURFACES']*16),'<u4').reshape(-1,4)
assert all(t<abi['MAPS'] and n%3==0 and n>0 and i+n<=abi['VERTS'] for t,i,n,_ in part)
assert np.isfinite(part[:,3].view('<f4')).all() and part[:,3].view('<f4').min()>0
def spans(key,limit):
 a=np.frombuffer(f.read(abi[key]*8),'<u4').reshape(-1,2)
 assert (a.astype('int64').sum(axis=1)<=limit).all()
 return a
mesh=spans('MESHES',len(part));frame=spans('FRAMES',abi['COMMANDS'])
cmd=np.frombuffer(f.read(abi['COMMANDS']*52),'<u4').reshape(-1,13)
assert np.isfinite(cmd[:,1:].view('<f4')).all() and cmd[:,0].max()<len(mesh)
assert len(f.read())==16*abi['VERTS']
assert linear+16*abi['VERTS']==spec['linear']
cost=[int(part[a:a+n,2].sum())//3 for a,n in mesh]
by_frame=[sum(cost[k] for k in cmd[a:a+n,0]) for a,n in frame]
assert max(by_frame)==spec['peak']
r=spec['reels']
def audit_stock(info,xyz,ix):
 # The C reader overlays only the stock span, leaving every other take intact.
 header=(B/'stock_detail.h').read_text()
 constants={k:int(v) for k,v in re.findall(r'STOCK_(\w+)=(\d+)',header)}
 for key,name in [('MESH','mesh'),('PART','part'),('BASE','base'),('END','end'),
                  ('UNIQUE','vertices'),('INDEX_OFF','index_offset'),('BYTES','bytes')]:
  assert constants[key]==info[name],key
 ranges=re.findall(r'\{(\d+),(\d+),([\d.eE+-]+)f\}',header.split('stockRange',1)[1])
 levels=np.asarray(info['levels'],dtype=np.float32)
 assert np.array_equal(np.asarray(ranges,dtype=np.float32),levels.reshape(-1,3))
 trim=json.loads((B/'stock_trim.json').read_bytes())
 assert trim['stock']==info['sha256'] and trim['source']==info['source']
 for label,level in zip(('table','focus'),info['levels'],strict=True):
  counts=[x['kept'] for record in trim['items'] for x in record['levels'][label]]
  assert counts==[n//3 for off,n,scale in level]
 ids=[]
 for item,row in enumerate(info['items']):
  first,n,_=r[f'stock{item}']
  assert n==1 and by_frame[first]==row['old']
  a,count=frame[first]
  ids.extend(map(int,cmd[a:a+count,0]))
 assert ids==list(range(info['mesh'],info['mesh']+len(ids)))
 assert (np.bincount(cmd[:,0])[ids]==1).all()
 first=info['part']
 end=first+levels.shape[1]
 assert mesh[ids[0],0]==first and sum(mesh[ids[-1]])==end
 assert part[first,1]==info['base'] and sum(part[end-1,1:3])==info['end']<=abi['VERTS']
 bounds=np.asarray(re.findall(r'\{([^{}]+)\}',header.split('stockBounds[][6]={',1)[1].split('};',1)[0]))
 bounds=np.array([[float(x.rstrip('f')) for x in row.split(',')] for row in bounds])
 assert bounds.shape==(len(ids),6)
 cursor=0
 for label,ranges in zip(('table','focus'),info['levels'],strict=True):
  at=0
  for item,row in enumerate(info['items']):
   a,count=frame[r[f'stock{item}'][0]]
   triangles=0
   for k in cmd[a:a+count,0]:
    start,n=mesh[k]
    assert start==first+at
    box=bounds[int(k)-info['mesh']]
    for offset,length,scale in ranges[at:at+n]:
     assert offset==cursor+(cursor%2) and 0<=offset<=65535
     assert 0<=length<=65535 and length%3==0 and offset+length<=len(ix)
     assert np.isfinite(scale) and scale>0
     tri=xyz[ix[offset:offset+length]].reshape(-1,3,3).astype(np.int64)
     assert (np.abs(tri*scale-box[:3])<=box[3:]).all(),(item,label,k)
     area=np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0])
     assert np.any(area!=0,axis=1).all(),(item,label,k,'degenerate')
     triangles+=length//3
     cursor=offset+length
    at+=int(n)
   assert triangles==row[label]>0,(item,label,triangles)
  assert at==len(ranges)
 # Handheld copies reuse packed ranges only when their shading agrees.
 records=info['actions']
 packed=re.findall(r'\{(\d+),(\d+),(\d+),([\d.eE+-]+)f\}',header.split('roundParts[]={',1)[1].split('};',1)[0])
 assert len(packed)==len(records)==14
 assert len(set(q['part'] for q in records))==len(records)
 boxes=(B/'draw_ranges.h').read_text().split('meshBounds[ART_MESHES][6]={',1)[1].split('};',1)[0]
 boxes=np.array([[float(s.rstrip('f')) for s in line.split(',')] for line in re.findall(r'\{([^{}]+)\}',boxes)])
 visited=set()
 for row,values in zip(records,packed,strict=True):
  k,index,a,n,scale=[row[key] for key in ('mesh','part','start','count','scale')]
  assert np.array_equal(np.array([index,a,n,scale],np.float32),np.array(values,np.float32))
  start,count=map(int,mesh[k])
  assert start<=index<start+count
  assert index-start in ((0,1,2,4) if k in (46,87,90) else (0,))
  assert 0<n<=65535 and n%3==0 and a%2==0 and a+n<=len(ix)
  v=xyz[ix[a:a+n]].astype(np.int64).reshape(-1,3,3)
  assert (np.abs(v*scale-boxes[k,:3])<=boxes[k,3:]).all(),k
  assert np.any(np.cross(v[:,1]-v[:,0],v[:,2]-v[:,0])!=0,axis=1).all()
  if (a,n) in visited:continue
  assert a==cursor+(cursor%2)
  cursor=a+n
  visited.add((a,n))
 assert len(visited)==9 and cursor==len(ix)
 totals=[sum(row[key] for row in info['items']) for key in ('old','table','focus')]
 assert totals[2]>totals[1]
 print('Inventory triangles (AC10, table, focus)',*totals,'indexed bytes',info['bytes'])
if indexed:audit_stock(*indexed)
assert sum(n for _,n,_ in r.values())==abi['FRAMES']
for key,(start,n,cue) in r.items():
 assert start+n<=len(frame) and 0<=cue<2*n
 if key.startswith(('look','dealer')) or key in ['idle','arrive','arriveCuffed','bound','bindHands','release','check','ill','fly','insert','lift','ready','facePlayer','faceSelf','recoverPlayer','recoverSelf']:
  assert (cmd[frame[start:start+n,0],0]==0).all()
def heads(key):
 a,n,_=r[key]
 return cmd[frame[a:a+n,0],1:].copy().view('<f4').reshape(n,3,4)
for key in ('idle','bound'):assert np.ptp(heads(key),axis=0).max()<1e-5
for key in ('ill','fly','arrive','arriveCuffed'):
 assert np.ptp(heads(key),axis=0).max()>.0001,key
for key in ('playerCheck','playerRelease','damaged'):
 a,n,_=r[key]
 assert max(by_frame[a:a+n])>0
assert not by_frame[sum(r['playerRelease'][:2])-1]
for key,target in [('reach','lift'),('lookLeft','idle'),('lookRight','idle'),('ill','idle'),('arrive','idle'),('arriveCuffed','bound')]:
 assert np.allclose(heads(key)[-1],heads(target)[0],atol=1.e-4),key
for item in range(1,10):
 assert np.max(np.abs(heads('lookLeft')[:,:,:3]-heads('lookRight')[:,:,:3]))>.01
 assert by_frame[r[f'stock{item-1}'][0]]>0
 for pos in range(16):
  a,n,_=r[f'reach{item}_{pos}']
  assert (cmd[frame[a:a+n,0],0]!=0).all()
  assert n==37 and min(by_frame[a:a+n])>0
 for key in ['dealer%d'%item,'bindHands' if item==5 else 'user%d'%item]:
  a,n,_=r[key]
  assert max(by_frame[a:a+n])>0
print('9 items, 144 reaches,',len(frame),'frames,',len(cmd),'commands, peak per take',max(by_frame),'triangles')

