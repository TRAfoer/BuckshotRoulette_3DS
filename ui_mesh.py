"""Pack the actual signing machine keys, casing, paper, console and choice device."""
from machine import *
from color_fit import vertex_rgb,display_rgb
from mesh_stream import add,flush,images,known
from PIL import Image
if '--form-only' not in sys.argv and '--tracks-only' not in sys.argv:
 import extra  # Full rebuild also emits the menu, vehicle and close-up banks.
catalog=load_catalog()
name='res://scenes/main.tscn'
def lit(a):
 if np.ndim(a)==0:return '%.9g'%a
 return '{'+','.join(lit(v) for v in a)+'}'
def texture(src,size):
 key=src['image_path'] if src else 'white'
 if key not in known:
  known[key]=len(images)
  images.append(Image.open(key).convert('RGB').resize((size,size),Image.Resampling.LANCZOS)
                if src else Image.new('RGB',(8,8),'white'))
 return known[key]
# All panel meshes are in the source's edit pose. Drive the animation by
# multiplying the current pose by the inverse reference basis.
def rigid(d,i,basis):
 ref=np.linalg.inv(basis)
 return [(mx(f[i]['world_transform'])@ref)[:3].ravel() for f in d['mesh_frames']]
def track(symbol,d,i,basis):
 return 'static const float '+symbol+'[][12]='+lit(rigid(d,i,basis))+';\n'
def offer_tracks():
 # extra.py stores the raised machine in two batches. The first starts with
 # the lift, followed by the hinged panel. Both keycaps follow that hinge.
 hide=sample('59_a001')
 assert hide['mesh_paths']==cash['mesh_paths'] and len(cash['mesh_paths'])==5
 counts=[]
 textures=[]
 for path in cash['mesh_paths']:
  m=find_mesh(name,path)
  surface,=catalog['geometry'][m['geometry_key']]['surfaces']
  v=load_surface(m,0,min(3,len(surface['lods'])-1))
  textures.append(v['texture']['source_path'])
  counts.append(v['triangles'].size)
 assert len(set(textures))==2 and textures[:3]==textures[:1]*3 and textures[3]==textures[4]
 poses=[]
 pivot=last(cash,1)[1:3,3]
 for d,clip in [(cash,'show'),(hide,'hide')]:
  assert d['clip']==clip
  ticks=np.rint(np.array(d['times_seconds'])*60).astype(int)
  assert ticks[0]==0 and ticks[-1]==69 and np.all(np.diff(ticks)>0)
  base=np.array(rigid(d,0,last(cash,0)))
  panel=np.array(rigid(d,1,last(cash,1)))
  # Sample the lift and hinge angle separately to preserve the rigid shape
  # through the fast tilt. Precompute the 60 Hz transforms for both eyes.
  time=np.arange(70)
  lift=np.interp(time,ticks,base[:,7])
  angle=np.interp(time,ticks,np.unwrap(np.arctan2(panel[:,9],panel[:,5])))
  c,sn=np.cos(angle),np.sin(angle)
  y=lift+(1-c)*pivot[0]+sn*pivot[1]
  z=(1-c)*pivot[1]-sn*pivot[0]
  key=np.stack([lift,c,sn,y,z],axis=1)
  expected=np.tile(np.eye(4)[:3],(70,1,1))
  expected[:,1,3]=lift
  assert np.allclose(expected[ticks].reshape(-1,12),base,atol=1e-5)
  expected[:,1,1]=expected[:,2,2]=c
  expected[:,2,1]=sn
  expected[:,1,2]=-sn
  expected[:,1,3]=y
  expected[:,2,3]=z
  for i in range(1,5):
   assert np.allclose(expected[ticks].reshape(-1,12),rigid(d,i,last(cash,i)),atol=1e-5)
  poses.append(key)
 return (f'enum {{ OFFER_BASE_VERTS={counts[0]}, OFFER_METAL_VERTS={sum(counts[:3])}, OFFER_TICKS=69 }};\n'
         'static const float offerMachine[2][OFFER_TICKS+1][5]='+lit(poses)+';\n')
def write_tracks():
 s=''
 for i,symbol in [(2,'Board'),(3,'Paper'),(61,'Hinge')]:
  assert pickup['mesh_paths'][i]==down['mesh_paths'][i]
  for d,stem in [(pickup,'up'),(down,'down')]:
   s+=track(stem+symbol,d,0 if d is down and i==3 else i,last(pickup,i))
 (P/'build/form.h').write_text(s+offer_tracks())
if '--tracks-only' in sys.argv:
 write_tracks()
 sys.exit(0)
from nds_layout import import_layout
machine_projection,coord=import_layout(N,P/'build')
def device(d,i,role):
 p=d['mesh_paths'][i]
 m=find_mesh(name,p)
 mat=d['mesh_frames'][-1][i]['world_transform']
 for j in range(len(m['surfaces'])):
  opts=catalog['geometry'][m['geometry_key']]['surfaces'][j]['lods']
  v=load_surface(m,j,0 if i in (3,5,7) else min(2,len(opts)-1))
  tx=v['texture']
  f=v['triangles'].ravel()
  xyz=v['positions']@np.array(mat[:9]).reshape(3,3).T+mat[9:]
  size=256 if tx else 8
  if tx and ('keyboard base' in tx['source_path'] or 'release form' in tx['source_path']):size=512
  colors=v['colors'][:,:3]*([120,108,95] if not tx else [126,111,95] if i==3 else [145,130,116])*(.84+.16*np.abs(v['normals'][:,1:2]))
  add(role,xyz[f],v['uvs'][f],colors[f],texture(tx,size))
for i in [2,3,*range(5,60,2),60,61,68,69,70,71,72,73,74,75]:
 device(pickup,i,31 if i==3 else 32 if i==61 else 30)

# SignatureManager.UpdateLEDArray addresses the six writers in scene order.
signature=nodes[43]['props']
led_first=33
assert len(signature['ledArray'])==6
for slot,ref in enumerate(signature['ledArray']):
 path=ref['NodePath'].removeprefix('../../')
 i=pickup['mesh_paths'].index(path)
 node=next(n for n in nodes if n['path']==path)
 assert nodes[node['parent']]['path']==pickup['mesh_paths'][61]
 local=mx(node['props']['transform']['data'])
 for d in (pickup,down):
  assert d['mesh_paths'][i]==path
  for frame in d['mesh_frames']:
   assert np.allclose(mx(frame[61]['world_transform'])@local,mx(frame[i]['world_transform']),atol=.00002)
 surface,=main.internal[node['props']['mesh']['SubResource']]['props']['_surfaces']
 material=main.internal[surface['material']['SubResource']]['props']
 assert material['emission_enabled']
 # Neutral texture, emission without the casing's normal/diffuse term.
 # The second PICA texture combiner doubles RGB at full exposure.
 assert material['emission']['data'][:3]==[0,1,0]
 color=vertex_rgb('writer')
 v=load_surface(find_mesh(name,path),0,0)
 f=v['triangles'].ravel()
 xyz=v['positions']@last(pickup,i)[:3,:3].T+last(pickup,i)[:3,3]
 add(led_first+slot,xyz[f],v['uvs'][f],color,texture(None,8))
flush('form')
screen=[machine_projection((last(pickup,2)@mx(nodes[1740]['props']['transform']['data'])@mx(nodes[i]['props']['transform']['data']))[:3,3]) for i in range(1741,1747)]
for i,c in enumerate(coord):
 assert np.max(np.abs(c-machine_projection(last(pickup,5+2*i)[:3,3])))<=5
marker=nodes[1747]['props']
assert signature['marker']['NodePath'].endswith(nodes[1747]['path'])
assert main.ext[marker['font']['ExtResource']]['path']=='res://fonts/fake receipt.otf'
assert marker['modulate']==nodes[1741]['props']['modulate']
assert marker['modulate']['data']==[0,1,0,1]
rgb=int.from_bytes(bytes(display_rgb('letters')),'big')
script=(RAW/'scripts/SignatureManager.gd').read_text(encoding='utf-8')
blink=script.split('func BlinkMarker():')[1].split('func SetupWaiver():')[0]
assert re.findall(r'marker.modulate.a = (\d)',blink)==['0','1']
off,on=[round(60*float(t)) for t in re.findall(r'create_timer\(([\d.]+),',blink)]
assert off==on==18
positions=np.array([m['data']+[1] for m in signature['posArray_marker']])
assert positions.shape==(6,4)
display=mx(nodes[1740]['props']['transform']['data'])
lower=[machine_projection((last(pickup,2)@display@p)[:3]) for p in positions]
s='#pragma once\n'
s+=f'enum {{ SIGN_LED_FIRST={led_first}, SIGN_MARKER_CHAR={ord(marker["text"])}, SIGN_MARKER_RGB=0x{rgb:06x}, SIGN_BLINK={off} }};\n'
s+='static const short displayLetters[6][2]='+lit(screen)+';\n'
s+='static const short displayMarker[6][2]='+lit(lower)+';\n'
# Upper-screen glyphs are small 3D faces in the same edit pose as the
# packed meshes. The landing and departure tracks transform both together.
assert np.allclose(mx(down['mesh_frames'][0][0]['world_transform']),last(pickup,3),atol=1.e-4)
def node_mat(i):
 return mx(nodes[i]['props']['transform']['data'])
def face(world):
 # Keep each original Label3D centre and baseline direction. Calibrate the
 # existing LCD-size font raster to one texel per pixel at the edit camera.
 # Nothing is snapped to screen coordinates during either animation.
 centre=world[:3,3]
 axes=world[:3,:2].copy()
 for axis in axes.T:
  axis/=np.linalg.norm(axis)
  delta=np.subtract(project(centre+.01*axis),project(centre-.01*axis))
  axis*=.02*8/(np.linalg.norm(delta)*240/540)
 points=centre+np.array([[-1,1],[1,1],[1,-1],[-1,-1]])@axes.T
 packed=np.rint(points*2048).astype(int)
 assert np.max(np.abs(packed))<32768
 return packed
board=last(pickup,2)@display
faces=[face(board@node_mat(i)) for i in range(1741,1747)]
for p in positions:
 cursor=node_mat(1747)
 cursor[:,3]=p
 faces.append(face(board@cursor))
for i in range(6):
 # The joined and independently animated papers share their glyph positions.
 assert np.allclose(node_mat(1546+i),node_mat(1533+i),atol=1.e-6)
 assert nodes[1546+i]['props']['font']==nodes[1533+i]['props']['font']
 faces.append(face(last(pickup,3)@node_mat(1533+i)))
s+='#ifdef __3DS__\n'
s+='static const short signFaces[18][4][3]='+lit(faces)+';\n'
s+='static const unsigned char signInk[3]='+lit(vertex_rgb('letters'))+';\n'
s+='#endif\n'
(P/'build/signkeys.h').write_text(s)
print('keys',coord,'letters',screen)
write_tracks()
