"""Carry over the NDS lower machine projection and hit mesh without texture or movie data."""
from pathlib import Path
import struct, json, hashlib
import numpy as np

def import_layout(nds,build):
 bank=nds/'nitrofs_independent_layers_release'
 files={}
 def read(path):
  data=path.read_bytes()
  files[path.relative_to(nds).as_posix()]=hashlib.sha256(data).hexdigest()
  return data
 raw=read(bank/'waiver.bin')
 h=struct.unpack_from('<32I',raw)
 assert raw[:4]==b'WAV1' and h[2]==len(raw) and h[23:25]==(28,584)
 camera=np.frombuffer(raw,'<i4',13,h[15])
 fov=camera[-1]/65536
 assert fov==26
 # WAV1 coordinates use a local origin and four game units per DS unit.
 cam=camera[:12].reshape(4,3).T/4096.
 cam[:,3]=4*cam[:,3]-cam[:,:3]@[-10,4,0]
 keys=np.frombuffer(raw,'<i2',28*6,h[17]).reshape(28,6)
 keys_info=keys[:,:2]
 neighbors=np.frombuffer(raw,'u1',28*12,h[17]).reshape(28,12)[:,8:]
 tris=np.frombuffer(raw,'<i2',h[24]*6,h[18]).reshape(-1,6)
 coords=np.rint(keys[:,2:4]*(1.25/16)).astype(int)
 def place(pt):
  x,y,z=cam@np.append(pt,1)
  return np.rint([160,120]+np.array([-x,y])/z*120/np.tan(np.deg2rad(fov/2))).astype(int).tolist()
 def array(a):return json.dumps(np.asarray(a).tolist(),separators=(',',':')).replace('[','{').replace(']','}')
 header=['#pragma once','static const float keyCamera[12]='+array(cam.ravel())+';',
         'enum { KEY_FOV=%d };'%fov,'static const short signKeys[28][2]='+array(coords)+';',
         'static const short keyRanges[28][2]='+array(keys_info)+';',
         'static const unsigned char keyNeighbor[28][4]='+array(neighbors)+';',
         'static const short keyMesh[][6]='+array(tris)+';']
 upper=read(bank/'clips/delivery_idle/camera.cam')
 poses=np.frombuffer(upper,'<i4',offset=16).reshape(-1,13)
 assert len(poses)==60 and np.all(poses==poses[0])
 assert abs(np.degrees(np.arcsin(poses[0,1]/4096))-14.5)<.01
 assert poses[0,12]==65.5*65536
 (build/'nds_layout.json').write_text(json.dumps(dict(files=files,cam=cam.tolist(),fov=fov,keys=coords.tolist(),triangles=h[24],idle=poses[0].tolist()),indent=2))
 (build/'nds_layout.h').write_text('\n'.join(header)+'\n')
 return place,coords

