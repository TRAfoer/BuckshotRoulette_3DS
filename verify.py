"""Read back embedded data, then render on CPU to check the two submission paths."""
from pathlib import Path
import hashlib, math, struct, io, json
import numpy as np
from numba import njit
from PIL import Image
P=Path(__file__).resolve().parent
B=P/'build'
import os
rom=None
if os.environ.get('CHECK_3DSX')=='1':
 rom=(B/'BuckshotRoulette.3dsx').read_bytes()
 assert rom[:4]==b'3DSX' and (B/'mesh.shbin').read_bytes() in rom
 smdh,m,offset=struct.unpack_from('<III',rom,32)
 assert rom[smdh:smdh+4]==b'SMDH' and offset>=smdh+m
def embedded(name):
 raw=(P/'support/walk/romfs'/name).read_bytes()
 if name=='textures.bin' and os.environ.get('R3_MAPS')=='1':return (P/'intermediate'/name).read_bytes()
 if rom is None:return raw
 i=rom.index(raw,offset)
 return rom[i:i+len(raw)]
def payload(n):return io.BytesIO(embedded(n))
def read(f,fmt):return struct.unpack('<'+fmt,f.read(struct.calcsize('<'+fmt)))
f=payload('textures.bin')
tag,nt=read(f,'4sI');assert tag==b'T3D1'
tex=[]
for i in range(nt):
 w,h,a,size=read(f,'4I')
 assert size==2*w*h
 y,x=np.indices((h,w));index=(y//8*(w//8)+x//8)*64
 for shift in range(3):index+=(((x>>shift)&1)+2*((y>>shift)&1))<<(2*shift)
 z=np.frombuffer(f.read(size),'<u2')[index].astype(int)
 if a:arr=np.stack([(z>>k)&15 for k in [12,8,4,0]],-1)*17
 else:arr=np.stack([((z>>11)*255)//31,(((z>>5)&63)*255)//63,((z&31)*255)//31,np.full_like(z,255)],-1)
 tex.append(arr.astype('uint8'))
assert not f.read()
@njit(cache=True)
def raster(dst,depth,owner,group,v,ids,texture,flags,scale,near,far,tev,trace):
 # Clip against the near plane, then perspective-correct nearest texture sampling.
 t=np.empty((4,9),np.float64)
 for q in range(0,len(ids),3):
  count=0
  for j in range(3):
   a=v[ids[q+(j+2)%3]];b=v[ids[q+j]]
   if (a[2]>=near)!=(b[2]>=near):
    weight=(near-a[2])/(b[2]-a[2])
    for c in range(9):t[count,c]=a[c]+weight*(b[c]-a[c])
    count+=1
   if b[2]>=near:
    t[count]=b
    count+=1
  if count<3:continue
  for k in range(count):
   t[k,2]=1/t[k,2]
   t[k,0]=200+scale*t[k,0]*t[k,2];t[k,1]=120-scale*t[k,1]*t[k,2]
  for k in range(1,count-1):
   a=t[0];b=t[k];c=t[k+1]
   den=(b[1]-c[1])*(a[0]-c[0])+(c[0]-b[0])*(a[1]-c[1])
   if abs(den)<1e-7:continue
   for y in range(max(0,int(min(a[1],b[1],c[1]))),min(240,1+int(max(a[1],b[1],c[1])))):
    for x in range(max(0,int(min(a[0],b[0],c[0]))),min(400,1+int(max(a[0],b[0],c[0])))):
     da=((b[1]-c[1])*(x+.5-c[0])+(c[0]-b[0])*(y+.5-c[1]))/den
     db=((c[1]-a[1])*(x+.5-c[0])+(a[0]-c[0])*(y+.5-c[1]))/den
     dc=1-da-db
     if min(da,db,dc)<0:continue
     da*=a[2];db*=b[2];dc*=c[2]
     z=da+db+dc
     if z<depth[y,x] or z<1/far:continue
     da/=z;db/=z;dc/=z
     u=da*a[3]+db*b[3]+dc*c[3];w=da*a[4]+db*b[4]+dc*c[4]
     if flags&2:
      u=max(0.,min(.999999,u));w=max(.000001,min(1.,w))
     else:u%=1;w=w%1
     color=texture[texture.shape[0]-1-min(texture.shape[0]-1,int(w*texture.shape[0])),int(u*texture.shape[1])]
     alpha=1.
     if flags&1:alpha=(da*a[8]+db*b[8]+dc*c[8])*color[3]/255.
     else:depth[y,x]=z
     if alpha>.001:owner[y,x]=group+q//3
     if trace is not None and count==3 and alpha>.9 and a[2]<1/near and b[2]<1/near and c[2]<1/near:
      trace[y,x,0]=ids[q]
      trace[y,x,1]=ids[q+1]
      trace[y,x,2]=ids[q+2]
      trace[y,x,3]=da
      trace[y,x,4]=db
      trace[y,x,5]=dc
      trace[y,x,6]=color[0]
      trace[y,x,7]=color[1]
      trace[y,x,8]=color[2]
      if trace.shape[2]>9:
       trace[y,x,9]=int(u*texture.shape[1])
       trace[y,x,10]=texture.shape[0]-1-min(texture.shape[0]-1,int(w*texture.shape[0]))
       trace[y,x,11]=group
     for r in range(3):
      value=color[r]*(da*a[5+r]+db*b[5+r]+dc*c[5+r])
      value=min(255.,value*tev[r]*2./255.+tev[r+3])
      dst[y,x,r]=min(255.,max(0.,value*alpha+dst[y,x,r]*(1-alpha)+.5))

