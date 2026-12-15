"""Pack the source menu, case, counter details and vehicle without any screen images."""
import struct,json,sys,numpy as np
from pathlib import Path
from color_fit import vertex_rgb
from PIL import Image
import paint
P=Path(__file__).resolve().parent
from workspace_paths import N
bank=N/'nitrofs_independent_layers_release'
sys.path.insert(0,str(N/'tools'))
from full_geometry import load_catalog,load_surface,find_mesh
catalog=load_catalog()
name='res://scenes/main.tscn'
def transform(x,m):
 return x@np.asarray(m[:9]).reshape(3,3).T+m[9:]
from mesh_stream import images,blocks,known,tiled,add,flush
def rgb(q):
 q=np.array(q,dtype=int)
 return np.stack([(q>>k)&31 for k in (0,5,10)],axis=-1)*255/31
def mnu():
 data=(bank/'menu3d.bin').read_bytes()
 h=struct.unpack_from('<32i',data)
 assert data[:4]==b'MNU3'
 v=np.frombuffer(data,'<i2',h[3]*6,128).reshape(-1,6)
 k=128+h[3]*12
 faces=np.frombuffer(data,'<u2',h[4]*5,k).reshape(-1,5)
 p=(k+h[4]*10+3)&~3
 for j in range(2):
  palette=rgb(np.frombuffer(data,'<u2',16,h[27]+16384+32*j)).astype('u1')
  index=np.frombuffer(data,'u1',8192,h[27]+8192*j)
  index=np.column_stack((index%16,index//16)).reshape(128,128)
  img=np.zeros((128,128,4),'u1');img[:,:,:3]=palette[index];img[:,:,3]=np.where((index==0)&(j==1),0,255)
  images.append(Image.fromarray(img))
 shift=np.array(h[12:15])/4096.
 for i in range(h[5]):
  inst=struct.unpack_from('<16iI20H',data,p+i*108)
  c=np.array(inst[12:15])/4096.;r=inst[15]/4096.
  d=-c[2]+r
  if d<.05 or abs(c[0])>d*.86+r or c[1]+r<-1.54*d or c[1]+shift[1]-r>d*.52:continue
  first,n,_=h[6+inst[16]*3:9+inst[16]*3]
  m=np.array(inst[:12]).reshape(4,3)/4096.
  for j,f in enumerate(faces[first:first+n]):
   face=v[f[[1,2,3] if f[0]==3 else [1,2,3,1,3,4]]]
   xyz=face[:,:3]/4096.@m[:3]+m[3]
   add(0,xyz,face[:,3:5]/2048.,rgb(inst[17+j])*.69+13,0)
 mat=np.array(h[15:27]).reshape(4,3)/4096.
 uv=np.array([[0,0],[1,0],[1,1],[0,1]])[[0,1,2,0,2,3]]
 add(1,np.column_stack([uv[:,0]*2-1,np.zeros(6),uv[:,1]*2-1])@mat[:3]+mat[3],uv,[129]*3,1)
 return shift
def texture(src,size):
 key=src['image_path'] if src else 'white'
 if key not in known:
  known[key]=len(images)
  if src:
   im=Image.open(key).convert('RGB');im=im.resize((size,size),Image.Resampling.LANCZOS)
  else:im=Image.new('RGB',(8,8),'white')
  images.append(im)
 return known[key]
def mesh(m,role,mat=None,tint=(139,114,110),bias=2,offset=0):
 for i in range(len(m['surfaces'])):
  opts=catalog['geometry'][m['geometry_key']]['surfaces'][i]['lods']
  # The coarse interior collapses the case opening to a filled quad
  # over the banknotes, blocking both the camera and the light fit.
  precise=role==2 and '/briefcase parent in vehicle' in m['node_path'] and len(m['surfaces'])==2 and ('/briefcase hinge' in m['node_path'] or m['node_path'].endswith('briefcase parent in vehicle'))
  lod=min(len(opts)-1,0 if precise else bias)
  v=load_surface(m,i,lod)
  xyz=v['positions']
  if mat is not None:xyz=transform(xyz,mat)
  xyz=xyz-offset
  if np.abs(xyz).max()>31.99:continue
  cols=v['colors'][:,:3]*tint*(.88+np.abs(v['normals'][:,1:2])*.22)
  f=v['triangles'].ravel()
  add(role,xyz[f],v['uvs'][f],cols[f],texture(v['texture'],256 if role==2 else 64))
def lit(a):
 if np.ndim(a)==0:return '%.9g'%a
 return '{'+','.join(lit(v) for v in a)+'}'
shift=mnu();flush('title')
# Offset vehicle geometry for signed-short precision.
car=np.array([-161.99,51.97,-89.64])
for m in catalog['meshes']:
 path=m['node_path']
 if m['container']==name and path.startswith('player vehicle parent/vehicle') and 'shadow catcher' not in path:
  mesh(m,2,m['world_transform'],[150,136,137],1 if path.endswith('/vehicle') else 3,car)
flush('vehicle')
case='tabletop parent/main tabletop/compartments parent/compartment user_briefcase/tabletop briefcase player/Cube_004'
for i,k in enumerate(('', '/Cylinder_001')):mesh(find_mesh(name,case+k),3+i,bias=3)
# Public display only, using project tray positions and red/blue material variants.
ammo=np.fromfile(bank/'clips/use_play_load/ammo.bin','<i4',offset=32).reshape(-1,97)
assert ammo[60,0]==255
# AMO1 stores the open tray's three basis columns followed by the slot origin.
# Use the actual axis of each recess, without lifting the display mesh above it.
instances=ammo[60,1:].reshape(8,12)/4096.
basis=instances[0,:9].reshape(3,3)
assert np.all(instances[:,:9]==basis.ravel()) and np.array_equal(basis,np.eye(3)[[2,0,1]])
points=instances[:,9:]
m=find_mesh('res://instances/shell.tscn','.')
for role,variant in [(6,'live'),(7,'blank')]:
 for j in range(2):
  v=load_surface(m,j)
  f=v['triangles'].ravel()
  xyz=v['positions']@basis
  colors,albedo=paint.shell_light(v,variant,j==0)
  if albedo is not None:
   if 'brass' not in known:
    known['brass']=len(images);images.append(albedo)
   tex=known['brass']
  else:tex=texture(None,8)
  add(role,xyz[f],v['uvs'][f],colors[f],tex)
  print(variant,j,'texture',tex,'colors',np.round(colors.min(0)),np.round(colors.max(0)))

# Dynamic display on the original rounded, sloped glass surface.
from monitor import generate,aperture
generate()
xyz,uv,tri=aperture()
images.append(Image.new('RGBA',(256,64)))
add(8,xyz[tri],uv[tri],[128]*3,len(images)-1)
choice=json.load(open(N/'build/full_samples/c01_p59_a002.json'))
for path,d in zip(choice['mesh_paths'],choice['mesh_frames'][-1]):
 mesh(find_mesh(name,path),25,d['world_transform'],bias=3)
# Original item-grid guidance meshes. They flash once during the first delivery.
for suffix in ('','3'):
 obj=find_mesh(name,'item grid indicator parent/item grid indicator'+suffix)
 v=load_surface(obj,0)
 idx=v['triangles'].ravel()
 add(9,transform(v['positions'],obj['world_transform'])[idx],v['uvs'][idx],[127,127,48],texture(None,8))
from console_rig import build_console
build_console(mesh,add,texture,images,find_mesh,load_surface,name)
from prize_rig import build_prize
build_prize(mesh,add,texture,images,find_mesh,load_surface,name)
# These two small red emitters are siblings of the machine, never part
# of its moving hierarchy. Retain their shared mesh and world positions.
from source_data import scn
stage_nodes=scn('main').nodes()
for node in stage_nodes[1524:1526]:
 assert node['parent']==1523 and node['props']['material_override']=={'ExtResource':199}
 eye=find_mesh(name,node['path'])
 assert np.allclose(eye['world_transform'],node['props']['transform']['data'])
 lods=catalog['geometry'][eye['geometry_key']]['surfaces'][0]['lods']
 v=load_surface(eye,0,min(2,len(lods)-1))
 idx=v['triangles'].ravel()
 add(39,transform(v['positions'],eye['world_transform'])[idx],v['uvs'][idx],vertex_rgb('eyes'),texture(None,8))
flush('closeups')
(P/'build/extras.h').write_text('static const float period[3]='+lit(shift)+',carOrigin[3]='+lit(car)+',previewPoints[8][3]='+lit(points)+';\n')
