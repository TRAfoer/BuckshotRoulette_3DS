"""Sample the original rig against its own room lights, including a head-only silhouette pass."""
from pathlib import Path
from workspace_paths import reference_godot, scene_config
import json,subprocess,os,shutil,hashlib,sys
from copy import deepcopy
import numpy as np
from source_data import N,scn,path
P=Path(__file__).resolve().parent
recovery='--recovery' in sys.argv
D=P/'intermediate'/('recovery_ref' if recovery else 'arrival_ref')
D.mkdir(exist_ok=True)
S=P/'support/scene'
def read(p):return json.loads(p.read_bytes())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
main=scn('main')
nodes=main.nodes()
cfg=scene_config(S/'main.json')
cfg['output']=D.as_posix()
base=next(q for q in cfg['shots'] if q['name']=='entrance')
cfg['shots']=[]
cam=P/'intermediate/rig/c01_p14_a003.json'
root=N/'build/dealer_motion_policy_samples/c01_p33_a002.json'
track=N/'build/full_samples/c01_p14_a003.json'
positions=np.asarray([r[0]['local_transform'][9:] for r in read(root)['node_frames']])
camera=read(cam)['camera_frames']
light=next(a['values'] for a in read(track)['property_channels'] if a['property']=='light_energy')
event=main.internal[154]['props']['tracks/8/keys']
assert event['values'][2]['method']=='BeginGame'
start=round(60*(event['times']['data'][2]+.5))
assert start==247 and len(positions)==61
assert main.internal[468]['props']['resource_name']=='dealer return to table'
assert np.allclose(positions[[0,-1]],[v['data'] for v in main.internal[468]['props']['tracks/0/keys']['values']])
assert np.ptp(positions[:,1:],axis=0).max()<1e-5
cfg['hashes']={k:sha(v) for k,v in dict(main=path('main'),root=root,camera=cam,light=track).items()}
cfg.update(head=nodes[767 if recovery else 766]['path'],normal=nodes[766]['path'],recovery=recovery,holder=nodes[762]['path'],fill=nodes[736]['path'])
for tick in sorted(set(range(0,121,6))|{82,83,84}):
 # Recovery takes place at the seated camera after the entrance fill is off.
 t=330 if recovery else min(start+tick,330)
 shot=deepcopy(base)
 shot.update(name=f'head_{tick}',camera=camera[t],x=float(np.interp(tick,np.arange(61)*2,positions[:,0])),
             power=float(np.interp(t,np.arange(67)*5,light)),hide=[nodes[i]['path'] for i in [777]]+['tabletop parent/shotgun main parent','bracket selection 3d_waiver'])
 cfg['shots'].append(shot)
(D/'config.json').write_text(json.dumps(cfg))
for n in ['visual.gd','project.godot']:shutil.copyfile(S/'godot'/n,D/n)
s=(S/'godot/scene.gd').read_text(encoding='utf-8-sig')
s=s.replace('for variant in ["source","optimized"]:','for variant in ["source","lit","mask"]:').replace('originals[path] if variant=="source" else reduced[path]','originals[path]')
s=s.replace('snap(shot)\n\t\t\tviewport.positional','''snap(shot)
			stage("source_post")
			var head=node_map[config.head]
			enable_ancestors(head)
			if config.recovery:
				# DealerIntelligence.SwapDealerMesh keeps the original parent transform.
				node_map[config.normal].set_layer_mask_value(1,false)
				head.set_layer_mask_value(1,true)
			node_map[config.holder].position.x=shot.x
			node_map[config.fill].light_energy=shot.power
			if not head.has_meta("saved"):head.set_meta("saved",[head.material_override])
			head.material_override=head.get_meta("saved")[0]
			post.visible=variant=="source"
			if variant=="mask":
				var white=StandardMaterial3D.new()
				white.shading_mode=BaseMaterial3D.SHADING_MODE_UNSHADED
				white.albedo_color=Color.GREEN
				head.material_override=white
			viewport.positional''')
(D/'scene.gd').write_text(s,encoding='utf8')
godot=reference_godot()
with (D/'capture.log').open('w') as fp:
 job=subprocess.run([godot,'--path',D,'--script',D/'scene.gd','--rendering-method','forward_plus','--rendering-driver','vulkan','--position','-32000,-32000','--disable-vsync','--',D/'config.json'],creationflags=subprocess.CREATE_NO_WINDOW,env=dict(os.environ,APPDATA=str(D),LOCALAPPDATA=str(D),USERPROFILE=str(D)),timeout=195,stdout=fp,stderr=subprocess.STDOUT)
log=(D/'capture.log').read_text()
print(log[:180],log[-200:])
assert not job.returncode and 'ERROR:' not in log and log.count('SHOT ')==len(cfg['shots'])*3
