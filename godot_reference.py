"""Render unmodified source meshes, materials and Environment in a disposable Godot project."""
import os,subprocess,shutil,json
from pathlib import Path
from workspace_paths import reference_godot, scene_config
P=Path(__file__).resolve().parent
src=P/'support/scene'
D=P/'intermediate/godot'
D.mkdir(exist_ok=True)
out=P/'build/godot'
out.mkdir(exist_ok=True)
godot=reference_godot()
cfg=scene_config(src/'main.json')
cfg['output']=out.as_posix()
cfg['shots']=[q for q in cfg['shots'] if q['name'] in ['enemy','home','entrance','corridor','bathroom','briefcase','shell_compartment','health_counter']]
from machine import N
from use_policy import native,visual_actor
from copy import deepcopy
for label,t in [('empty',None),('lifted',.65)]:
 q=deepcopy(cfg['home'])
 q['name']=label
 if t is None:q['hide']=['tabletop parent/shotgun main parent','bracket selection 3d_waiver']
 else:
  a=visual_actor(native('c01_p24_a013'),t);a['kind']='weapon'
  q['actors'].append(a)
  q['hide']=['bracket selection 3d_waiver']
 cfg['shots'].append(q)
# The 3DS pauses on the *last* corridor key. Keep that out of the lighting fit.
wait=deepcopy(next(q for q in cfg['shots'] if q['name']=='corridor'))
wait['name']='corridor_wait'
wait['camera']=json.loads((P/'intermediate/rig/c01_p14_a004.json').read_bytes())['camera_frames'][-1]
cfg['shots'].append(wait)
# Fit the playing surface only from plates without any movable pieces.
for name in ['home','entrance','enemy']:
 q=deepcopy(next(s for s in cfg['shots'] if s['name']==name))
 q['hide']=['tabletop parent/shotgun main parent','bracket selection 3d_waiver','player item interaction parent','dealer hands main1','tabletop parent/shotgun segment_dealer no parent']
 for suffix in ['_clean','_clear']:
  q['name']=name+suffix
  cfg['shots'].append(deepcopy(q))
import sys
counter=next(q for q in cfg['shots'] if q['name']=='health_counter')
from ui_source import nodes
for which in (1,2,3,4):
 q=deepcopy(counter)
 q.update(name='progress_'+str(which),position=nodes[11]['props']['roundIndicatorPositions'][1 if which==4 else which]['data'])
 cfg['shots'].append(q)
shutil.copyfile(P/'intermediate/ui/endless.png',D/'endless.png')
for name in ['monitor_full','monitor_skulls','monitor_idle']:
 q=deepcopy(counter);q['name']=name;cfg['shots'].append(q)
if '--progress' in sys.argv:cfg['shots']=[s for s in cfg['shots'] if s['name'].startswith('progress_')]
if '--monitor' in sys.argv:cfg['shots']=[s for s in cfg['shots'] if s['name'].startswith('monitor_')]
if '--plates' in sys.argv:cfg['shots']=[s for s in cfg['shots'] if s['name'].endswith(('_clean','_clear'))]
if '--wait-shot' in sys.argv:cfg['shots']=[wait]
(D/'config.json').write_text(json.dumps(cfg))
for name in ['visual.gd','project.godot']:shutil.copyfile(src/'godot'/name,D/name)
s=(src/'godot/scene.gd').read_text(encoding='utf-8-sig')
s=s.replace('for variant in ["source","optimized"]:','for variant in ["source","continuous","native"]:')
s=s.replace('originals[path] if variant=="source" else reduced[path]','originals[path]')
s=s.replace('snap(shot)\n\t\t\tviewport.positional','''snap(shot)
			viewport.size=Vector2i(960,540) if variant=="native" else Vector2i(400,240)
			post.size=viewport.size
			stage("source_post")
			if shot.name.ends_with("_clear") or shot.name.ends_with("_clean"):
				for path in node_map:
					var obj=node_map[path]
					if obj is Light3D:
						if not obj.has_meta("original_shadow"):obj.set_meta("original_shadow",obj.shadow_enabled)
						obj.shadow_enabled=false if shot.name.ends_with("_clear") else obj.get_meta("original_shadow")
					if obj is MeshInstance3D and (str(path).begins_with("tabletop parent/shotgun main parent/") or str(path).begins_with("player item interaction parent/")):
						obj.visible=false
			var holder=node_map["tabletop parent/main tabletop/health counter/health counter ui parent/round indicator parent"]
			holder.visible=shot.name.begins_with("progress_")
			if holder.visible:
				var lamp=node_map["tabletop parent/main tabletop/health counter/health counter ui parent/round indicator parent/round indicator"]
				lamp.visible=true
				lamp.position=Vector3(shot.position[0],shot.position[1],shot.position[2])
				lamp.material_override.albedo_color=Color.WHITE
				if shot.name=="progress_4":
					holder.material_override=holder.material_override.duplicate()
					holder.material_override.albedo_texture=ImageTexture.create_from_image(Image.load_from_file("res://endless.png"))
			if shot.name.begins_with("monitor_"):
				var count=0 if shot.name=="monitor_idle" else 4 if shot.name=="monitor_full" else 3
				var skull=shot.name=="monitor_skulls"
				for path in node_map:
					if not str(path).contains("/health counter ui parent/"):continue
					var obj=node_map[path]
					var key=str(path).get_file()
					if key.begins_with("health UI_") or key.begins_with("lines"):obj.visible=true
					if key.begins_with("text_"):
						obj.visible=true
						if key=="text_player":obj.text="AB"
					if key.begins_with("symbol_") and obj is MeshInstance3D:
						var number=key.trim_suffix(" skull").right(1).to_int()
						obj.visible=number>0 and number<=count
						obj.set_layer_mask_value(1, (number>2 or not skull) != key.ends_with(" skull"))
			post.visible=(variant!="continuous")
			print("REF ",shot.name," ",variant," ",viewport.size," ",environment.adjustment_brightness," ",environment.adjustment_contrast," ",environment.adjustment_saturation," ",post.visible)
			viewport.positional''')
assert 'REF ' in s
if '--wait-shot' in sys.argv:s=s.replace('config.id+"_report.json"','"wait_report.json"')
if '--progress' in sys.argv:s=s.replace('config.id+"_report.json"','"progress_report.json"')
if '--monitor' in sys.argv:s=s.replace('config.id+"_report.json"','"monitor_report.json"')
if '--plates' in sys.argv:s=s.replace('config.id+"_report.json"','"plates_report.json"')
(D/'scene.gd').write_text(s)
with (D/'capture.log').open('w') as fp:
 job=subprocess.run([godot,'--path',D,'--script',D/'scene.gd','--rendering-method','forward_plus','--rendering-driver','vulkan','--position','-32000,-32000','--disable-vsync','--',D/'config.json'],creationflags=subprocess.CREATE_NO_WINDOW,env=dict(os.environ,APPDATA=str(D),LOCALAPPDATA=str(D),USERPROFILE=str(D)),timeout=180,stdout=fp,stderr=subprocess.STDOUT)
log=(D/'capture.log').read_text()
print(log[:240],log[-360:])
assert not job.returncode and 'ERROR:' not in log and log.count('REF ')==len(cfg['shots'])*3

