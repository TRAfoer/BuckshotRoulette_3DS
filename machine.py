from ui_source import *
import numpy as np
from full_geometry import load_catalog,load_surface,find_mesh
def sample(k):return json.loads((N/f'build/full_samples/c01_p{k}.json').read_bytes())
pickup=sample('02_a001')
down=sample('02_a002')
cash=sample('59_a002')
def mx(data):
 m=np.eye(4);m[:3,:3]=np.array(data[:9]).reshape(3,3);m[:3,3]=data[9:];return m
def last(d,i):return mx(d['mesh_frames'][-1][i]['world_transform'])
def project(point):
 c=pickup['camera_frames'][-1]
 r=np.array(c['basis']).reshape(3,3)
 q=r@(point-np.array(c['position']))
 return [480-q[0]/q[2]*420,270+q[1]/q[2]*420]
if __name__=='__main__':
 print('button rect centers',[(i,*np.round(project(last(pickup,i)[:3,3]),1)) for i in [5,7,9,11,13,15,17,19,59,3,2]])
 print('key parents',[(nodes[i]['parent'],nodes[i]['path'])for i in [1740,1741]])
 for i in [2,3,5,7,9,11,60,61,69,70,72,74]:
  p=pickup['mesh_paths'][i]
  m=find_mesh('res://scenes/main.tscn',p)
  v=load_surface(m,0)
  print(i,((v['texture']or{}).get('source_path',''))[-36:],len(m['surfaces']),np.round(v['positions'].mean(0),2))
 print('down',down['mesh_paths'][:4],down['duration'])
 print('frame data',[(i,f[1].get('visible'),f[2].get('visible'),f[3].get('visible')) for i,f in enumerate(pickup['mesh_frames']) if i%4==0])
