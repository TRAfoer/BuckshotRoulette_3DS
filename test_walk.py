"""Execute the same C visibility/control functions used in main.c, then compare RGB."""
from verify import *
import ctypes as ct,sys
app=ct.CDLL(str(B/'vis.dll'))
ptr=ct.c_void_p;fl=ct.c_float;it=ct.c_int
app.selectDraws.argtypes=[ptr,ptr,ptr,it,it,ptr];app.selectDraws.restype=it
app.moveEye.argtypes=[ptr,it,fl,fl,fl,fl,fl];app.moveEye.restype=None
app.doorToggle.argtypes=[ptr,it];app.doorToggle.restype=it
app.coords.argtypes=[ptr,ptr];app.coords.restype=None
app.mixRgb.argtypes=[fl,it,it,fl,it,ptr];app.mixRgb.restype=None
world=embedded('world.bin')
f=io.BytesIO(world)
magic,nv,ni,nd,nt2,step,uvstep,fov,near,far=read(f,'4s4I5f')
assert magic==b'WLK2' and nt2==nt
spawn=np.frombuffer(f.read(120),'<f4').copy().reshape(5,6)
headers=ct.create_string_buffer(world[:160])
groups=ct.create_string_buffer(f.read(nd*52))
draws=[struct.unpack_from('<7I6f',groups,i*52) for i in range(nd)]
buf=f.read(nv*16)
vertex=np.frombuffer(buf,'<i2').reshape(nv,8).astype(float)
xyz=vertex[:,:3]*step;uv=vertex[:,4:6]*uvstep
color=np.frombuffer(buf,'u1').reshape(nv,16)[:,12:].astype(float)/255
ids=np.frombuffer(f.read(ni*2),'<u2').astype('int32')
bounds=np.zeros((nv,),int);rooms=np.zeros((nv,),int)
assert not f.read()
for j,(tid,flags,room,door,start,n,base,*bound) in enumerate(draws):
 end=draws[j+1][6] if j+1<len(draws) else nv
 assert start+n<=ni and n%3==0 and ids[start:start+n].max()+base<end and tid<nt
 ids[start:start+n]+=base;rooms[base:end]=room
 assert np.all(xyz[base:end]>=bound[:3]) and np.all(xyz[base:end]<=bound[3:])
def choose(eye,doors=3,portal=1):
 result=np.empty(nd,dtype=np.uint32)
 n=app.selectDraws(headers,groups,eye.ctypes.data,doors,portal,result.ctypes.data)
 assert n<=nd
 return list(map(int,result[:n]))
def frame(eye,ls,time=2.,scheme=0,flicker=0,flash=0.,raw=False,showid=False,trace=None,graded=False):
 basis=np.zeros((3,3),'f')
 app.coords(eye.ctypes.data,basis.ctypes.data)
 c=color.copy()
 lookup=np.zeros((3,6),'u1')
 for s in range(3):app.mixRgb(time,scheme,flicker,flash,s,lookup[s].ctypes.data)
 if raw:c[:,:3]=.83
 v=np.column_stack([(xyz-eye[:3])@basis.T,uv,c])
 img=np.full((240,400,3),[16,12,10],dtype=np.uint8)
 depth=np.zeros((240,400),np.float64)
 owner=np.full((240,400),-1,np.int32)
 if graded:lookup[:]=[255,255,255,0,0,0]
 if raw:lookup[:]=[128,128,128,0,0,0]
 for i in ls:
  tid,flags,sector,door,first,n,*_=draws[i]
  raster(img,depth,owner,i,v,ids[first:first+n],tex[tid],flags,120/math.tan(fov*math.pi/360),near,far,lookup[sector],trace)
 return (img,owner) if showid else img
def eye(x,z=0.,yaw=0,pitch=-.06,y=7.32):
 return np.asarray([x,y,z,yaw,pitch,0],'f')
def stats(ls):return sum(draws[i][5] for i in ls)//3
def check(tag,cam,doors,save=False):
 a=choose(cam,doors,0);b=choose(cam,doors,1)
 assert set(b)<=set(a)
 aa,owner=frame(cam,a,showid=True);bb=frame(cam,b) if a!=b else aa
 bad=np.any(aa!=bb,2)
 if save:
  Image.fromarray(bb).save(B/(tag+'.png'))
 if bad.any() and save:
  Image.fromarray(aa).save(B/(tag+'_reference.png'))
  Image.fromarray(bad.astype('u1')*255).save(B/(tag+'_error.png'))
 if save or bad.any():print(tag,doors,stats(a),stats(b),len(b),'delta',int(bad.sum()),flush=True)
 return dict(tag=tag,doors=doors,pose=cam.tolist(),frustum=stats(a),visible=stats(b),draws=len(b),delta=int(bad.sum()),missing=np.unique(owner[bad]).tolist(),covered=np.unique(owner).tolist())
def tests():
 for i,name in enumerate(('entrance','bathroom','corridor','enemy','home')):
  yield name,spawn[i],3
 for name,c in [('washdoor',eye(-152,-2.4)),('both',eye(-168,-1)),('inward',eye(-60)),('outward',eye(-19,1,np.pi)),('hall_back',eye(-93,-4,np.pi)),('corner',eye(-138,-3,.55)),('entry',eye(-38,0)),('table',eye(-16,2,0,-.46))]:
  for mask in (0,1,2,3):yield name+str(mask),c,mask
if __name__=='__main__':
 rows=[check(n,c,d,True) for n,c,d in tests()]
 print(sum(r['delta']>0 for r in rows),'differences')

