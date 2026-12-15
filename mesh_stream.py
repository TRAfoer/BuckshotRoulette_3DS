"""Shared Citro3D extra-mesh packer. No scene export on import."""
import struct
from pathlib import Path
import numpy as np
P=Path(__file__).resolve().parent
images=[];blocks={};known={}
def tiled(im):
 a=np.array(im.convert('RGBA'),dtype=np.uint16)
 h,w=a.shape[:2];y,x=np.indices((h,w))
 k=(y//8*(w//8)+x//8)*64+sum((((x>>i)&1)+2*((y>>i)&1))<<(2*i) for i in range(3))
 r,g,b,z=a.transpose(2,0,1)
 out=np.empty((h*w,),'<u2')
 out[k]=((r>>3)<<11)|((g>>3)<<6)|((b>>3)<<1)|(z>>7)
 return struct.pack('<HH',w,h)+out.tobytes()
def add(role,pos,uv,color,tex):
 key=(role,tex)
 data=np.zeros((len(pos),8),'<i2')
 data[:,:3]=np.clip(np.rint(pos*1024),-32767,32767)
 data[:,3]=1;data[:,4:6]=np.rint((uv-np.floor(uv.mean(0)))*2048)
 data[:,5]=2048-data[:,5]
 data.view('u1')[:,12:15]=np.rint(np.clip(color,0,255))
 data.view('u1')[:,15]=255
 blocks.setdefault(key,[]).append(data)
def flush(label):
 out=bytearray(struct.pack('<4sIII',b'EXT5',len(images),len(blocks),sum(len(a) for ls in blocks.values() for a in ls)))
 for im in images:out.extend(tiled(im))
 for (role,t),ls in blocks.items():
  n=sum(len(a) for a in ls)
  out.extend(struct.pack('<3I',role,t,n))
 for ls in blocks.values():
  for data in ls:out.extend(data.tobytes())
 (P/'romfs'/f'{label}.bin').write_bytes(out)
 print(label,len(images),'textures',len(blocks),'batches',len(out),'bytes')
 images.clear();blocks.clear();known.clear()
