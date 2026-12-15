"""Sample EndingManager.SetupEnding with the car fill lights and original grading."""
from pathlib import Path
from workspace_paths import reference_godot, scene_config
import json,subprocess,os,shutil,hashlib,sys
from copy import deepcopy
import numpy as np
from source_data import scn,path
P=Path(__file__).resolve().parent
from street import light_track,read_vehicle,RIG,SCRIPT
D=P/'intermediate/car_ref'
D.mkdir(exist_ok=True)
S=P/'support/scene'
def read(p):return json.loads(p.read_bytes())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
main=scn('main')
nodes=main.nodes()
cfg=scene_config(S/'main.json')
cfg['output']=D.as_posix()
cfg.update(shots=[],lamp=nodes[1478]['path'])
poses=read(RIG)['camera_frames']
origin=read_vehicle()[1]
lights,info=light_track(origin)
text=SCRIPT.read_text(encoding='utf-8')
for prop,value in [('brightness','5.68'),('contrast','1.3'),('saturation','.26')]:
 assert 'adjustment_'+prop+' = '+value in text
 cfg[prop]=float(value)
for k in [0,60,120,180,240,300,360,420]:
 for t in ([0,144] if k in [0,120,240] else [0]):
  shot=deepcopy(cfg['travel'])
  camera=poses[k%len(poses)].copy()
  camera['fov']=60
  lamp=(lights[t//info['step']]+origin).tolist()
  shot.update(name=f'car_{k}_{t}',camera=camera,light=lamp)
  cfg['shots'].append(shot)
cfg['hashes']={k:sha(v) for k,v in dict(main=path('main'),script=SCRIPT,camera=RIG).items()}
(D/'config.json').write_text(json.dumps(cfg))
for n in ['visual.gd','project.godot']:shutil.copyfile(S/'godot'/n,D/n)
s=(S/'godot/scene.gd').read_text(encoding='utf-8-sig')
s=s.replace('for variant in ["source","optimized"]:','for variant in ["source","lit"]:').replace('originals[path] if variant=="source" else reduced[path]','originals[path]')

s=s.replace('snap(shot)\n\t\t\tviewport.positional','''snap(shot)
			stage("source_post")
			environment.adjustment_brightness=config.brightness
			environment.adjustment_contrast=config.contrast
			environment.adjustment_saturation=config.saturation
			post.visible=variant=="source"
			node_map[config.lamp].global_position=Vector3(shot.light[0],shot.light[1],shot.light[2])
			viewport.positional''')
(D/'scene.gd').write_text(s,encoding='utf8')
godot=reference_godot()
with (D/'capture.log').open('w') as fp:
 job=subprocess.run([godot,'--path',D,'--script',D/'scene.gd','--rendering-method','forward_plus','--rendering-driver','vulkan','--position','-32000,-32000','--disable-vsync','--',D/'config.json'],creationflags=subprocess.CREATE_NO_WINDOW,env=dict(os.environ,APPDATA=str(D),LOCALAPPDATA=str(D),USERPROFILE=str(D)),timeout=195,stdout=fp,stderr=subprocess.STDOUT)
log=(D/'capture.log').read_text()
print(log[:180],log[-200:])
assert not job.returncode and 'ERROR:' not in log and log.count('SHOT ')==len(cfg['shots'])*2
