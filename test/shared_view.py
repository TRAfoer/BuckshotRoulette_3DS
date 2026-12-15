"""Verify the same inventory and delivery poses on both LCDs using the separate scene-test recordings."""
from pathlib import Path
import argparse, hashlib, json, re, struct
import numpy as np

P=Path(__file__).resolve().parents[1]
OLD=P/'test/fixtures/r21'
def table(path,key):
 s=path.read_text().split(key,1)[1].split('=',1)[1].split(';',1)[0]
 return np.array(json.loads(s.replace('{','[').replace('}',']')))
def digest(path):
 return hashlib.sha256(path.read_bytes()).hexdigest()

def indexed_stock(p,source):
 # A partial R35 build must fail instead of silently validating the unused AC10 vertices.
 path=p/'romfs/stock.bin'
 meta=p/'build/stock_detail.json'
 if not path.exists() and not meta.exists() and not (p/'build/stock_detail.h').exists():return None
 blob=path.read_bytes()
 info=json.loads(meta.read_bytes())
 assert info['source']==hashlib.sha256(source).hexdigest()
 assert info['sha256']==hashlib.sha256(blob).hexdigest()
 base,n,offset=info['base'],info['vertices'],info['index_offset']
 assert 0<n and 0<=base<base+n<=info['end']<=65536
 assert offset==(16*n+31)//32*32
 assert len(blob)==info['bytes']==offset+2*info['indices']<=(info['end']-base)*16
 xyz=np.ndarray((n,3),'<i2',blob,strides=(16,2))
 # Indices address the full actor VBO. Only the replacement span is in stock.bin.
 ix=np.frombuffer(blob,'<u2',offset=offset).astype(np.int32)-base
 assert ix.min()>=0 and ix.max()<n
 assert len(info['levels'])==2 and len(info['items'])==9
 return info,xyz,ix

def stock(p,detail=0):
 assert detail in (0,1)
 raw=(p/'romfs/performance.bin').read_bytes()
 assert raw[:4]==b'AC10'
 indexed=indexed_stock(p,raw)
 h=p/'build/takes.h'
 maps,parts,meshes,frames,commands,vertices=map(int,re.findall(r'ART_[A-Z]+=(\d+)',h.read_text()))
 pos=4
 for _ in range(maps):
  w,height=struct.unpack_from('<HH',raw,pos)
  pos+=4+2*w*height
 def take(dtype,n):
  nonlocal pos
  a=np.frombuffer(raw,dtype,n,pos)
  pos+=a.nbytes
  return a
 surfaces=take('<u4,<u4,<u4,<f4',parts)
 batches=take('<u4,<u4',meshes)
 spans=take('<u4,<u4',frames)
 cmd=take('<u4,(3,4)<f4',commands)
 verts=np.ndarray((vertices,3),'<i2',raw,pos,strides=(16,2))
 assert pos+16*vertices==len(raw)
 if indexed:
  info,verts,ix=indexed
  ranges=info['levels'][detail]
 for item,(frame,_,_) in enumerate(table(h,'stockTakes')):
  first,n=spans[frame]
  triangles=[]
  for mesh,m in cmd[first:first+n]:
   start,count=batches[mesh]
   if indexed:
    first_part=int(start)-info['part']
    assert 0<=first_part and first_part+count<=len(ranges)
    for k,length,scale in ranges[first_part:first_part+count]:
     triangles.append(verts[ix[k:k+length]]*np.float32(scale)@m[:,:3].T+m[:,3])
   else:
    for _,k,length,scale in surfaces[start:start+count]:
     triangles.append(verts[k:k+length]*scale@m[:,:3].T+m[:,3])
  model=np.concatenate(triangles).reshape(-1,3,3)
  if indexed:assert len(model)==info['items'][item][('table','focus')[detail]]
  yield model

def lens(p,name):
 s=(p/'build/lenses.h').read_text()
 i=re.search(r'enum Socket \{([^}]*)',s)[1].split(',').index('S_'+name)
 value=s.split('static const Lens sockets[]={')[1].strip().splitlines()[i]
 x,y,z,yaw,pitch,roll,fov=map(float,re.findall(r'[-+0-9.e]+',value))
 c,u,a=np.cos([yaw,pitch,roll])
 s,v,b=np.sin([yaw,pitch,roll])
 axes=np.array([[-a*s-b*c*v,b*u,a*c-b*s*v],[b*s-a*c*v,a*u,-b*c-a*s*v],[c*u,v,s*u]])
 return np.array([x,y,z]),axes,120/np.tan(np.deg2rad(fov/2))

def project(cam,model,item):
 eye,axes,focal=cam
 m=model.reshape(4,3)
 q=(item@m[:3]+m[3]-eye)@axes.T
 return (q[...,:2]*[focal,-focal]/q[...,2:]+[200,120]),q[...,2]

def data(p):
 lenses={name:lens(p,name) for name in ('PAD','DONOR','ENEMY','CASE')}
 models=list(stock(p))
 slots=np.fromfile(p/'romfs/items.bin','<f4').reshape(2,9,8,12)
 touch=table(p/'build/slots.h','slotCenter')
 moves=p/'build/item_moves.h'
 take=table(moves,'takeKeys')[7]/4096.
 place=table(moves,'placeKeys')[7,1]/4096.
 assert np.allclose(place[-1],slots[0,7,1]) and np.allclose(take[-1],place[0])
 return lenses,models,slots,touch,take,place

def paint(camera,matrix,model):
 import cv2
 pos,depth=project(camera,matrix,model)
 assert depth.min()>0
 mask=np.zeros((240,400),np.uint8)
 for tri in np.rint((pos-.5)*16).astype(np.int32):
  cv2.fillConvexPoly(mask,tri,1,shift=4)
 return mask.astype(bool)
def shot(p,t):
 from PIL import Image
 a=np.asarray(Image.open(p/f'build/screens/showcase_{t}.png'))
 return a.reshape(2,240,400,3)
def alter(a,b):
 return (abs(a.astype(int)-b).max(-1)>=20)

def dark(screen):
 # Dark phone casing against the empty case and table. Pure black is the
 # empty case. The contact shadow alone is mainly dull amber.
 q=screen.astype('i4').sum(-1)
 return (q>0)&(q<174)
def track_masks(lenses,models,place):
 seq=np.array([(place[t//2]+place[(t+1)//2])*.5 for t in range(29)])
 return np.stack([[paint(lenses[name],a,models[7]) for a in seq] for name in ('CASE','PAD')])
def compare(image,empty,masks,phase=None):
 changed=alter(image[0],empty[0])
 # A contact shadow can extend beyond the model. Use the casing as the
 # primary cue, with the full changed area to resolve nearby poses.
 def score(region):
  return (masks[0]&region).sum((1,2))/(masks[0]|region).sum((1,2))
 upper=dark(image[0])&changed
 iou=score(changed)
 i=int((score(upper)+.25*iou).argmax()) if phase is None else phase
 lower=dark(image[1])&alter(image[1],empty[1])
 a,b=masks[:,i]
 return i,round(float(iou[i]),3),round(float(upper[a].mean()),3),round(float(lower[b].mean()),3)

def centre(mask):
 y,x=np.where(mask)
 return np.array([x.mean(),y.mean()])

def tap(touch,point):
 d=touch+[40,0]-np.rint(point)
 inside=(abs(d)<=[23,33]).all(1)
 return int(np.where(inside,(d*d).sum(1),9999).argmin()) if inside.any() else -1

def verify_slots(lenses,models,slots,touch):
 errors=[]
 for side,name in enumerate(('PAD','DONOR')):
  for kind,model in enumerate(models):
   for index,m in enumerate(slots[side,kind]):
    a,_=project(lenses[name],m,model)
    xy=a.reshape(-1,2)
    pos=(xy.max(0)+xy.min(0))/2
    assert tap(touch[side],pos)==index,(side,kind,index,pos)
    errors.append(abs(pos-touch[side,index]-[40,0]))
 return dict(checked=len(errors),max_xy_px=np.round(np.max(errors,0),2).tolist())

def read_frames(p):
 b=p/'build'
 start={k:t for k,t,_ in (map(int,row.split()) for row in (b/'showcase.tsv').read_text().splitlines())}
 run=json.loads((b/'screens/showcase.json').read_bytes())
 assert run['sha256']==digest(p/'intermediate/showcase.3dsx')
 if (p/'romfs/stock.bin').exists():
  assert (p/'romfs/stock.bin').read_bytes() in (p/'intermediate/showcase.3dsx').read_bytes()
 assert run['process_exit'] and not run['memory_errors'] and not run['from_sd']
 def frame(t):
  image=shot(p,t)
  assert image.dtype==np.uint8 and hashlib.sha256(image.tobytes()).hexdigest()==run['screens'][str(t)]
  return image
 times=sorted(map(int,run['screens']))
 # Detect the first pickup over the black case. Derive the neighbouring
 # scene offsets from it instead of assuming a constant capture latency.
 wait=None
 for t in times:
  if not start[48]-85<=t<start[48]+90:continue
  im=frame(t)
  case=(im[0,113:148,164:232]==0).all(-1).mean()
  if case>.99:
   wait=t
  elif wait and case<.5:
   first=t
   break
 else:raise AssertionError('No phone pickup in the case')
 assert wait and 0<first-wait<=8
 offset=first-start[48]-36
 stock_frames=[min(times,key=lambda t:abs(t-(start[k]+offset+161))) for k in (36,37)]
 # At t=110 the held item starts its 28-tick placement. Retain both
 # endpoints of the measured movement when the frontend repeats an LCD.
 frames={t:frame(t) for t in times if first+68<=t<=first+104}
 report=dict(showcase=run['sha256'],wait=wait,pickup=first,full=stock_frames[0],sparse=stock_frames[1])
 return frame(wait),frames,[frame(t) for t in stock_frames],report

def delivery(p,empty,frames,masks,touch):
 rows=[]
 old=p==OLD
 # Resolve the start tick from the unoccluded upper-screen pickup. Once
 # the phone crosses the dark lid, scoring each image independently can
 # confuse neighbouring poses. A 30 Hz placement advances two ticks.
 origin=None
 if (p/'romfs/stock.bin').exists():
  seeds=[]
  for t,screen in frames.items():
   i,overlap,_,_=compare(screen,empty,masks)
   if 0<i<=7 and overlap>.9:seeds.append(t-i)
  assert len(seeds)>=2 and max(seeds)==min(seeds),seeds
  origin=seeds[0]
 for t,screen in frames.items():
  phase=None if origin is None else max(0,min(28,t-origin))
  pose,iou,a,b=compare(screen,empty,masks,phase)
  if origin is not None and 0<=t-origin<28:
   assert iou>=.62,(t,phase,'missing upper pickup',iou)
  # Match only by upper display so an absent lower mesh cannot disappear
  # from the sample set. Test the crossing and the destination separately.
  if iou<.62:continue
  match=masks[1,pose]
  assert a>.43,(t,pose,'upper casing',a)
  row=dict(tick=t,phase=pose,upper_iou=iou,upper_shell=a,lower_shell=b)
  if old:
   assert b<.20,(t,pose,'unexpected casing in R21',b)
   row['lower_change']=round(float(alter(screen[1],empty[1])[match].mean()),3)
  else:
   assert b>.43,(t,pose,'missing lower casing',b)
   c=centre(match&dark(screen[1])&alter(screen[1],empty[1]))
   error=np.linalg.norm(c-centre(match))
   assert error<3,(t,pose,'lower centre',c,error)
   row['offset_px']=round(float(error),2)
   row['touch_slot']=tap(touch[0],c)
   if pose>=16:assert row['touch_slot']==1,(t,c)
  rows.append(row)
 moving=[r for r in rows if r['phase']>0]
 assert len(moving)>=6 and min(r['phase'] for r in rows)==0 and max(r['phase'] for r in rows)>=17,rows
 if old:
  # Previously the contact shadow moved on its own underneath an empty slot.
  assert max(r['lower_change'] for r in rows)>.75
 return rows

def preserved(previous,current,mask):
 # Keep item texture detail while allowing a one-pixel raster edge.
 y,x=np.where(mask)
 same=np.zeros(len(x),bool)
 for i in range(-1,2):
  for j in range(-1,2):
   same|=(previous[y,x]==current[(y+i).clip(0,239),x+j]).all(1)
 return round(float(same.mean()),3)

def inventory(lenses,models,slots,full,sparse,empty,reference):
 report={}
 for lcd,name in enumerate(('ENEMY','PAD')):
  changed=alter(full[lcd],sparse[lcd])
  blank=alter(full[lcd],empty[lcd])
  visible=[]
  for side in (0,1):
   for slot in range(8):
    kind=(slot+side)%9
    mask=paint(lenses[name],slots[side,kind,slot],models[kind])
    if not mask.any():continue
    keep=slot in (1,6)
    delta=round(float(changed[mask].mean()),3)
    assert delta<.10 if keep else delta>.58,(lcd,side,slot,delta)
    if lcd:assert blank[mask].mean()>.61,(lcd,side,slot,'empty')
    value=dict(side=side,slot=slot,sparse=keep,difference=delta)
    if reference is not None:
     score=preserved(reference[0][lcd],full[lcd],mask)
     assert score>.54,(lcd,side,slot,'wrong model',score)
     value['detail_match']=score
     if keep:assert preserved(reference[1][lcd],sparse[lcd],mask)>.54
    visible.append(value)
  # S_ENEMY sees the dealer's eight and the player's far four slots.
  # The fixed S_PAD view includes precisely the player's eight slots.
  n=sum(v['sparse'] for v in visible)
  assert (len(visible),n)==((12,3) if not lcd else (8,2))
  report[name]=dict(full=len(visible),sparse=n,slots=visible)
 return report

def main():
 parser=argparse.ArgumentParser(description=__doc__)
 parser.add_argument('--baseline',action='store_true',help='Check R21 and the packed meshes only')
 args=parser.parse_args()
 report={}
 ref=None
 for p,label in ((OLD,'R21'),(P,'R35' if (P/'romfs/stock.bin').exists() else 'R24')):
  lenses,models,slots,touch,take,place=data(p)
  moving=list(stock(p,1)) if (p/'romfs/stock.bin').exists() else models
  checks=verify_slots(lenses,models,slots,touch)
  assert checks['checked']==144
  # Focused items are raised by .05 world units. Delivery uses the same
  # high-detail meshes but follows the authored motion without this lift.
  focused=slots.copy()
  focused[:,:,:,10]+=.05
  focus_checks=verify_slots(lenses,moving,focused,touch)
  assert focus_checks['checked']==144
  if args.baseline and p==P:break
  empty,frames,pair,run=read_frames(p)
  run['touch']=checks
  run['focus_touch']=focus_checks
  run['geometry']=dict(table=[len(m) for m in models],focus=[len(m) for m in moving])
  run['motion']=delivery(p,empty,frames,track_masks(lenses,moving,place),touch)
  run['inventory']=inventory(lenses,models,slots,*pair,empty,ref)
  report[label]=run
  report['previous_showcase' if p==OLD else 'showcase']=run['showcase']
  ref=pair
  print(label,'full / sparse',run['full'],run['sparse'],'placement frames',len(run['motion']),'touch centres',checks)
 if not args.baseline:
  assert report['previous_showcase']!=report['showcase']
  (P/'build/shared_view.json').write_text(json.dumps(report,indent=2)+'\n')

if __name__=='__main__':main()
