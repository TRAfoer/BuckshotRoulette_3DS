"""Sample only the project's data tracks in the original engine, never executing game scripts."""
from pathlib import Path
import json,os,subprocess,sys,hashlib
from source_data import P, N, RAW, Bin
R=P/'intermediate/rig'
R.mkdir(exist_ok=True)
main=next((RAW/'.godot/exported').glob('*/*-main.scn'))
raw=Bin(main).parse()
node=raw.nodes()
d=json.load(open(N/'build/full_samples/sampler_input.json'))
c='res://scenes/main.tscn'
assert d['containers'][c]['source_sha256']==hashlib.sha256(main.read_bytes()).hexdigest()
policy=json.load(open(N/'build/full_camera_policy.json'))
for i in range(16,41):
 rec=raw.internal[i]['props']
 s=policy['sockets'][rec['socketName']]
 assert rec['fov']==s['fov'] and rec['pos']['data']==s['position'] and rec['rot']['data']==s['rotation_degrees']
assert node[16]['props']['dur']==policy['duration']
shaker=next(k for k in node if k['path']=='standalone managers/camera shaker')['props']
policy['shake']=[shaker['intensity'],shaker['duration']]
(R/'sockets.json').write_text(json.dumps(policy,indent=1))
ids=['14_a002','14_a005','14_a004','14_a003','02_a001','02_a002','01_a001','51_a001']+['39_a%03d'%i for i in range(2,10)]
d['containers']={c:d['containers'][c]}
d['aliases']=[a for a in d['aliases'] if a['id'][5:] in ids and a['container']==c]
assert len(d['aliases'])==len(ids)
for a in d['aliases']:
 a['fps']=60
 # Keep camera inheritance and ordered duplicate property tracks. The native player evaluates them.
 a['tracks']=[t for t in a['tracks'] if t['targetpath']=='Camera']
 for k in ('target_node_paths','skeleton_paths','meshes'):a[k]=[]
d['fps']=60
(R/'in.json').write_text(json.dumps(d))
(R/'project.godot').write_text('config_version=5\n[application]\nconfig/name="R11 Rig"\n')
src=(N/'tools/full_sample.gd').read_text()
src=src.replace('camera_frames.append(camera_record(camera, time))','var r = camera_record(camera, time)\n\t\tr["euler"] = arr(camera.rotation)\n\t\tcamera_frames.append(r)')
(R/'rig.gd').write_text(src)
godot=next((N.parent/'vendor/godot4.1').glob('*_console.exe'))
cmd=[godot,'--headless','--path',R,'--log-file',R/'log.txt','--script','res://rig.gd','--',R/'in.json',R]
p=subprocess.run(cmd,env=dict(os.environ,APPDATA=str(R),LOCALAPPDATA=str(R),USERPROFILE=str(R)),creationflags=subprocess.CREATE_NO_WINDOW,capture_output=True,timeout=55)
if p.returncode or b'FULL_NATIVE_EXPORT_COMPLETE' not in p.stdout:
 print(p.stderr[:1000]);raise RuntimeError('Godot sample error')
for key in ids:
 track=json.loads((R/f'c01_p{key}.json').read_bytes())
 print(key,track['clip'],track['frame_count'],track['fps'])

