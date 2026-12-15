"""Compile the original held-item lamps into the AC10 actor coordinate systems."""
from source_data import P, N, RAW, Bin, scn
from color_fit import vertex_rgb
from machine import find_mesh, load_surface, mx
import io, json, hashlib, re, struct
import numpy as np

B=P/'build'
report=json.loads((B/'performance.json').read_bytes())
payload=(P/'romfs/performance.bin').read_bytes()
assert hashlib.sha256(payload).hexdigest()==report['sha256']
abi={k:int(v) for k,v in re.findall(r'ART_(\w+)=(\d+)',(B/'takes.h').read_text())}
f=io.BytesIO(payload)
assert f.read(4)==b'AC10'
for _ in range(abi['MAPS']):
 w,h=struct.unpack('<HH',f.read(4))
 f.seek(w*h*2,1)
def block(name,width):
 return np.frombuffer(f.read(4*width*abi[name]),'<u4').reshape(-1,width)
parts=block('SURFACES',4)
meshes=block('MESHES',2)
frames=block('FRAMES',2)
commands=block('COMMANDS',13)
vbo=np.frombuffer(f.read(),[('pos','<i2',4),('uv','<i2',2),('color','u1',4)])
assert len(vbo)==abi['VERTS']
scene=scn('main')
nodes=scene.nodes()
def prop(i):return nodes[i]['props']
def local(i):return mx(prop(i)['transform']['data'])
def mesh(i):return report['paths'][nodes[i]['path']]
def span(i):
 j,n=meshes[mesh(i)]
 s=parts[j:j+n]
 return int(s[0,1]),int(s[:,2].sum())
def material(i):
 res=scene.ext[prop(i)['material_override']['ExtResource']]['path']
 assert res.startswith('res://materials/')
 remap=(RAW/(res[6:]+'.remap')).read_text()
 return Bin(RAW/remap.split('res://')[1].split('"')[0]).parse().internal[-1]['props']
def track(animation,index,name):
 p=scene.internal[animation]['props']
 key=f'tracks/{index}/'
 assert p[key+'path']['NodePath'].endswith(name)
 keys=p[key+'keys']
 return np.array(keys['times']['data']),keys['values']
def animation(label):
 start,count,_=report['reels'][label]
 return [{int(row[0]):row[1:].view('<f4').reshape(3,4).astype(float)
          for row in commands[a:a+n]} for a,n in frames[start:start+count]]

# paint.atlas measured each material on an upward facing card at this position.
# Express the incident energy as a ratio to the original table lighting.
def chart_irradiance(i):
 p=prop(i)
 assert p.get('light_cull_mask',1)&1
 x=local(i)[:3,3]-[-4,.7,0]
 d=np.linalg.norm(x)
 return p['light_energy']*max(0,x[1])/d**3*max(0,1-(d/p['omni_range'])**4)**2
reference=sum(chart_irradiance(i) for i in (726,727,728,729,732,733))
assert .13<reference<.15
probes=[]
indices=[]
positions=[]
groups=[]
bounds={}
def mark(label,i):
 a,n=span(i)
 lo,hi=bounds.get(label,(len(vbo),0))
 bounds[label]=(min(a,lo),max(a+n,hi))

def bake(label,lamp,targets):
 # The lighter and drawer lamps move with a mesh. The other two lights
 # remain fixed below the respective stationary parents of the take.
 sequence=animation(label)
 p=prop(lamp)
 assert nodes[lamp]['type']=='OmniLight3D'
 color=np.array(p['light_color']['data'][:3])
 radius=p.get('omni_range',5.)
 origin=local(lamp)[:,3]
 for i in targets:
  assert prop(i).get('layers',1)&p.get('light_cull_mask',0xffffffff)
  key=mesh(i)
  lights=[]
  for frame,pose in enumerate(sequence):
   if key not in pose: continue
   if lamp in (899,784): world=pose[mesh(nodes[lamp]['parent'])]@origin
   elif lamp==948: world=(local(933)@origin)[:3]
   else: world=origin[:3]
   model=pose[key]
   basis=model[:,:3]
   scale=np.linalg.norm(basis[:,0])
   assert np.max(np.abs(basis.T@basis-np.eye(3)*scale**2))<2.e-5
   point=np.linalg.solve(basis,world-model[:,3])*scale
   lights.append((frame,point,scale))
  start=lights[0][0]
  assert [t for t,_,_ in lights]==list(range(start,start+len(lights)))
  scale=lights[0][2]
  assert max(abs(s-scale) for _,_,s in lights)<1.e-5
  xyz=np.stack([pt for _,pt,_ in lights])
  if np.ptp(xyz,axis=0).max()<.0001:xyz=xyz[:1]
  lamp_index=len(positions)
  positions.extend(xyz)
  model=find_mesh('res://scenes/main.tscn',nodes[i]['path'])
  part,n=meshes[key]
  for surface,(_,first,count,quant) in enumerate(parts[part:part+n]):
   first,count=int(first),int(count)
   quant=float(quant.view('<f4'))
   for level in range(10):
    s=load_surface(model,surface,level)
    if s['triangles'].size==count:break
   tri=s['triangles'].ravel()
   v=vbo[first:first+count]
   np.testing.assert_array_equal(np.rint(s['positions'][tri]/quant),v['pos'][:,:3])
   assert (v['color'][:,:3]==v['color'][:,:1]).all()
   # Reduce duplicated triangle corners. Only corners receiving light at
   # some point in the clip need to be touched on either LCD.
   pos=v['pos'][:,:3].astype(float)*quant*scale
   normal=s['normals'][tri].astype(float)
   active=np.zeros(len(pos),bool)
   for pt in xyz:
    vec=pt-pos
    active|=((vec**2).sum(1)<radius**2)&((vec*normal).sum(1)>0)
   grouped={}
   for idx in np.where(active)[0]:
    normal8=np.rint(normal[idx]*127).clip(-127,127).astype(int)
    shade=int(v['color'][idx,0])
    albedo=int(round(float(s['colors'][tri[idx],0])*128))
    g=(*v['pos'][idx,:3],*normal8,shade,albedo)
    grouped.setdefault(g,[]).append(int(idx))
   if not grouped:continue
   cursor=len(probes)
   for g,vertices in grouped.items():
    probes.append([len(indices),len(vertices),*g[3:]])
    indices.extend(vertices)
   groups.append([report['reels'][label][0],first,cursor,len(probes)-cursor,
                  lamp_index,len(xyz),start,quant*scale,1/radius**4,
                  (1 if lamp==899 else p['light_energy'])/reference,*color**2])
   mark(label,i)

bake('user2',899,[895,896,897,902,903,905])
bake('user7',932,[921,922])
bake('user8',948,[942,943,944,934,939])
bake('dealer8',784,[783])
for label,node in [('user8',946),('dealer2',860)]:mark(label,node)
assert len(probes)<65536 and len(indices)<65536
# Sample the actual energy curves at 60 Hz, also at half frames around ignition.
def energy(animation,index,key):
 times,values=track(animation,index,key)
 return np.interp(np.arange(2+int(times[-1]*60))/60,times,values)
flame=energy(709,19,'light_zippo flame:light_energy')
ember=energy(501,14,'emission_energy_multiplier')
ash=material(860)
assert ash['albedo_color']['data'][:3]==[0,0,0]
tip=np.rint(128*ember[:,None]*np.array(ash['emission']['data'][:3])).astype(int)
assert tip.max()<256
leds=[*range(924,932),*range(834,842)]
green=material(leds[0])['emission']['data'][:3]
assert all(prop(i)['material_override']==prop(924)['material_override'] for i in leds)
assert green==[0,1,0]
# Original 30 Hz Godot samples preserve the cubic UV animation. The source
# surface has the default UV scale baked in. Replace it with the track value.
phone=json.loads((N/'build/actions_v2_samples/c01_p39_a004.json').read_bytes())
assert phone['fps']==30 and phone['animation_resource']==708
streams={c['source_track']:c['values'] for c in phone['property_channels']}
crack=material(946)
assert crack['shading_mode']==0
a,n=span(946)
corners=vbo['uv'][a:a+n].astype(float)/2048
corners[:,1]=1-corners[:,1]
uv=corners/np.array(crack['uv1_scale']['data'][:2])
np.testing.assert_allclose(uv,np.rint(uv),atol=.002)
assert n==6
red_time,colors=track(708,11,'albedo_color')
red_tick=int(np.ceil(red_time[-1]*60))
assert colors[-1]['data']==[1,0,0,1]
uvkeys=[]
for t in range(len(streams[6])):
 shift=streams[6][t]['data'][:2]
 scale=streams[9][t]['data'][:2]
 coords=np.rint(uv)*scale+shift
 # Remove only whole texture tiles from all six corners together.
 coords-=np.floor(coords.mean(0))
 coords[:,1]=1-coords[:,1]
 uvkeys.append(np.rint(coords*2048).astype(int).ravel())
assert np.abs(uvkeys).max()<32767
assert all(max(row[0],row[2],row[3],row[4],row[5],row[6])<65536 for row in groups)
out=['#pragma once','// Generated from main.scn and AC10 '+report['sha256']]
out.append('static const LampColor inverterLed={%d,%d,%d};'%vertex_rgb('inverter'))
def literal(x):
 if isinstance(x,(float,np.floating)):return f'{x:.8e}f'
 return str(int(x))
def array(kind,name,rows):
 out.append(f'static const {kind} {name}[]={{')
 out.extend(' {'+','.join(map(literal,row))+'},' for row in rows)
 out.append('};')
def vector(kind,name,values):
 out.append(f'static const {kind} {name}[]={{')
 out.extend(' '+','.join(map(literal,values[i:i+30]))+',' for i in range(0,len(values),30))
 out.append('};')
array('LampGroup','itemGroups',groups)
array('LampPoint','itemPositions',positions)
array('LampProbe','itemProbes',probes)
vector('uint16_t','itemCorners',indices)
vector('float','itemIgnition',flame)
array('LampColor','itemEmber',tip)
array('LampSpan','itemLeds',[span(i) for i in leds])
array('LampUV','itemCrackUV',uvkeys)
array('LampRange','itemRanges',[[report['reels'][label][0],a,b-a] for label,(a,b) in bounds.items()])
out.append(f'enum {{ ITEM_TIP={span(860)[0]}, ITEM_TIP_N={span(860)[1]}, ITEM_LCD={a}, ITEM_RED={red_tick} }};')
out.append(f'_Static_assert(ART_VERTS=={len(vbo)} && ART_FRAMES=={len(frames)}, "item lighting needs matching AC10");')
(B/'item_light.h').write_text('\n'.join(out)+'\n')
print('AC10 lights:',len(groups),'surfaces,',len(probes),'unique corners,',len(indices),'indices,',len(positions),'lamp samples')
