"""Use Godot's scene lights, materials and WorldEnvironment to measure the pre-posterization response."""
from machine import *
from workspace_paths import reference_godot, scene_config
from PIL import Image
import os,subprocess,shutil
import dealer_motion_policy as dm
import use_policy as u
P0=P/'support/scene'
D=P/'intermediate/materials'
D.mkdir(exist_ok=True)
O=P/'build/materials'
O.mkdir(exist_ok=True)
cfg=scene_config(P0/'main.json')
for file in ['project.godot','visual.gd']:shutil.copyfile(P0/'godot'/file,D/file)
cfg['output']=O.as_posix()
cat=load_catalog()
surfaces={}
for m in cat['meshes']:
 if m['container']!='res://scenes/main.tscn':continue
 p=m['node_path']
 if not p.startswith(('player item interaction parent/','dealer hands main1/','dealer model parent/')) and ('dealer hand' not in p and 'briefcase' not in p and '/shell parent' not in p):continue
 for surf in m['surfaces']:
  a=surf['material'];tex=a.get('texture')
  if not tex or not a.get('source_reference'):continue
  surfaces.setdefault(tex['key'],dict(ref=a['source_reference'],path=Path(tex['image_path']).relative_to(P.parent).as_posix(),label=a.get('texture_resource'),alpha=a.get('transparency',0)))
cfg['charts']=[dict(row,name='mat%02d'%i,key=key) for i,(key,row) in enumerate(surfaces.items())]
sp='shell parent_ejecting player side'
pr=dm.scene_inputs()[1][sp+'/shell eject manager']['props']
scene=u.native('c01_p29_a001')
placement=mx(scene['mesh_frames'][-1][scene['mesh_paths'].index(sp)]['world_transform'])
center=(placement@np.array([0.,.03508,0.,1.]))[:3]
views=[]
for i,d in enumerate([(np.cos(i*np.pi/3),0.,np.sin(i*np.pi/3)) for i in range(6)]+[(0.,1.,0.),(0.,-1.,0.)]):
 back=placement[:3,:3]@d;back/=np.linalg.norm(back)
 up=placement[:3,:3]@([0.,1.,0.] if i<6 else [1.,0.,0.])
 right=np.cross(up,back);right/=np.linalg.norm(right);up=np.cross(back,right)
 cam=np.eye(4);cam[:3,:3]=np.column_stack((right,up,back));cam[:3,3]=center+back*4
 views.append(dict(index=i,camera=dm.transform_rows(cam)))
cfg.update(shell_path=sp,placement=dm.transform_rows(placement),brass=pr['mat_brass'],hide_roots=[],views=views,
 outcomes=[dict(name='live',material=pr['mat_live'],color=[1.,.28,.29]),dict(name='blank',material=pr['mat_blank'],color=[.29,.5,1.])])
s=(N/'tools/bake_shell_palette.gd').read_text()
s=s.replace('base_render_visuals.gd','visual.gd').replace('post.show()','post.hide()').replace('for f in 16:', 'for f in 6:')
s=s.replace('\tquit(0)',(P/'charts.gdpart').read_text())
(D/'render.gd').write_text(s)
(D/'config.json').write_text(json.dumps(cfg))
godot=reference_godot()
with (D/'capture.log').open('w') as fp:
 job=subprocess.run([godot,'--path',D,'--script',D/'render.gd','--rendering-method','forward_plus','--rendering-driver','vulkan','--position','-32000,-32000','--disable-vsync','--',D/'config.json'],creationflags=subprocess.CREATE_NO_WINDOW,env=dict(os.environ,APPDATA=str(D),LOCALAPPDATA=str(D),USERPROFILE=str(D)),timeout=170,stdout=fp,stderr=subprocess.STDOUT)
log=(D/'capture.log').read_text()
print(job.returncode,log[-500:])
assert not job.returncode and 'ERROR:' not in log and log.count('SHELL_BAKED')==16
assert log.count('CHART ')==len(cfg['charts'])
samples={'brass':[],'live':[],'blank':[]}
for name in ('live','blank'):
 for i in range(8):
  rgb=np.asarray(Image.open(O/f'{name}_{i}.png').convert('RGB'))
  ids=np.asarray(Image.open(O/f'{name}_{i}_id.png').convert('RGB'))
  samples['brass'].append(rgb[ids.min(2)>240])
  samples[name].append(rgb[(ids[:,:,0]>240)&(ids[:,:,1]<15)&(ids[:,:,2]<15)])
stats={}
for k,l in samples.items():
 v=np.vstack(l)
 assert len(v)>200
 stats[k]=np.percentile(v,[5,25,50,75,95],axis=0).round(2).tolist()
print(stats)
(O/'index.json').write_text(json.dumps(dict(charts=cfg['charts'],samples=stats,views=views,placement=cfg['placement']),indent=1))

