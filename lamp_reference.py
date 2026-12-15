"""Original 3D scene with only the selected light changed for each calibration pair."""
import os,subprocess,shutil,json
from copy import deepcopy
from workspace_paths import reference_godot, scene_config
from pathlib import Path
from source_data import scn
P=Path(__file__).resolve().parent
src=P/'support/scene'
D=P/'intermediate/lamp_ref'
D.mkdir(exist_ok=True)
cfg=scene_config(src/'main.json')
cfg['output']=D.as_posix()
nodes=scn('main').nodes()
frames={j:json.loads((P/f'intermediate/rig/c01_p14_a00{j}.json').read_bytes())['camera_frames'] for j in [2,3,4,5]}
sources={s['name']:s for s in cfg['shots']}
cfg['shots']=[]
def shoot(channel,lamp,lit,dark,clip,keys,template,hide=None):
 for tick in keys:
  shot=deepcopy(sources[template])
  shot.update(name=f'{channel}_{clip}_{tick}',lamp=nodes[lamp]['path'],high=lit,low=dark,camera=frames[clip][tick],hide=hide or [])
  cfg['shots'].append(shot)
shoot('club',995,[89.195,186.24],[16,186.24],4,[115,144,162,188,215,235,260],'corridor')
shoot('club',995,[89.195,186.24],[16,186.24],3,[31,65,92,120,148,172,197],'corridor')
shoot('bottle',1438,[1.903,5],[0,5],5,[0,145,335],'bathroom')
shoot('sink',993,[33.701,39.97],[17.136,25.49],2,[0,35,50,65,85,121],'bathroom',[nodes[1437]['path']])
shoot('arrival',736,[4.785,44.598],[0,44.598],3,[216,230,247,265,286,307,330],'entrance')
(D/'config.json').write_text(json.dumps(cfg))
for name in ['visual.gd','project.godot']:shutil.copyfile(src/'godot'/name,D/name)
s=(src/'godot/scene.gd').read_text(encoding='utf-8-sig')
s=s.replace('for variant in ["source","optimized"]:','for variant in ["high","low"]:')
s=s.replace('originals[path] if variant=="source" else reduced[path]','originals[path]')
s=s.replace('snap(shot)\n\t\t\tviewport.positional','''snap(shot)
			stage("source_post")
			post.visible=false
			var light=node_map[shot.lamp]
			light.light_energy=shot[variant][0]
			light.omni_range=shot[variant][1]
			assert(light.is_visible_in_tree())
			viewport.positional''')
(D/'scene.gd').write_text(s,encoding='utf8')
godot=reference_godot()
with (D/'capture.log').open('w') as fp:
 job=subprocess.run([godot,'--path',D,'--script',D/'scene.gd','--rendering-method','forward_plus','--rendering-driver','vulkan','--position','-32000,-32000','--disable-vsync','--',D/'config.json'],creationflags=subprocess.CREATE_NO_WINDOW,env=dict(os.environ,APPDATA=str(D),LOCALAPPDATA=str(D),USERPROFILE=str(D)),timeout=195,stdout=fp,stderr=subprocess.STDOUT)
log=(D/'capture.log').read_text()
print(log[:220],log[-240:])
assert not job.returncode and 'ERROR:' not in log and log.count('SHOT ')==len(cfg['shots'])*2
