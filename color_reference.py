"""Render colored 3D materials with main.scn's own environment and posterizer."""
import json
import os
import shutil
import subprocess
import hashlib
from collections import Counter
from workspace_paths import reference_godot, scene_config
import numpy as np
from PIL import Image
from source_data import path
from pathlib import Path
from machine import P, pickup, nodes, main
from console_rig import rig, PARTS, KEYS
from use_policy import native, visual_actor

src = P/'support/scene'
work = P/'intermediate/color_ref'
work.mkdir(exist_ok=True)
for name in ('project.godot','visual.gd'):
    shutil.copyfile(src/'godot'/name,work/name)
shutil.copyfile(P/'color_reference.gd',work/'capture.gd')
cfg = scene_config(src/'main.json')
cfg['output'] = work.as_posix()
cfg['views'] = {s['name']:s.get('socket') for s in cfg.pop('shots')}
cfg['paths'] = [n['path'] for n in nodes]
cfg['blinks'] = [[n['parent'],n['props']['mat_1']['ExtResource']] for n in nodes
                 if n['props'].get('script')=={'ExtResource':198}]
assert len(cfg['blinks'])==112
inverter = native('c01_p39_a008')
cfg['inverter'] = dict(camera=inverter['camera_frames'][39],actors=[visual_actor(inverter,1.3)],
                       doors=[],hide_roots=cfg['home']['hide_roots'])
cfg['form'] = dict(camera=pickup['camera_frames'][-1],actors=[dict(kind='form',
    mesh_paths=pickup['mesh_paths'],states=[dict(world_transform=s['world_transform'],visible=i>=2)
    for i,s in enumerate(pickup['mesh_frames'][-1])])],doors=[],hide_roots=cfg['home']['hide_roots'])
cfg['console'] = []
for i,poses in zip(PARTS,rig(main,nodes)[0],strict=True):
    pose = poses[KEYS.index(216)]
    cfg['console'].append([i,pose[:,:3].ravel().tolist()+pose[:,3].tolist()])
(work/'scene.json').write_text(json.dumps(cfg))
godot = reference_godot()
env = dict(os.environ,**{k:str(work) for k in ('APPDATA','LOCALAPPDATA','USERPROFILE','TEMP','TMP')})
with (work/'capture.log').open('w') as log:
    job = subprocess.run([godot,'--path',work,'--script','res://capture.gd',
        '--rendering-method','forward_plus','--rendering-driver','vulkan','--position','-32000,-32000',
        '--disable-vsync','--',work/'scene.json'],env=env,creationflags=subprocess.CREATE_NO_WINDOW,
        timeout=150,stdout=log,stderr=subprocess.STDOUT)
log = (work/'capture.log').read_text(encoding='utf-8')
print(log[:400],log[-450:])
assert not job.returncode and 'ERROR:' not in log and 'COLOR DONE' in log


def sha(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def measure(on,off,channel):
    with Image.open(work/(on+'.png')) as im:
        active = np.asarray(im.convert('RGB'))
    with Image.open(work/(off+'.png')) as im:
        base = np.asarray(im.convert('RGB'))
    # Use the opaque cores, excluding antialiased strokes and small shadows.
    changed = np.any(active!=base,axis=2)
    mask = changed & (active[:,:,channel] >= (255 if channel else 182))
    color,count = Counter(map(tuple,active[mask].tolist())).most_common(1)[0]
    print(on,color,count)
    assert count>=12
    return dict(on=on,off=off,channel=channel,rgb=color,pixels=count,changed=int(changed.sum()))


samples = {
    'rack':measure('health_counter_on','health_counter_off',1),
    'deck':measure('home_on','home_off',0),
    'eyes':measure('eyes_on','eyes_off',0),
    'inverter':measure('inverter_on','inverter_off',1),
    'writer':measure('waiver_led','waiver_off',1),
    'letters':measure('waiver_text','waiver_led',1),
    'console':measure('console_on','console_off',1),
    **{str(i):measure('display_'+str(i),'payout_off',1) for i in (540,572,573,574)}
}
paths = sorted({s[k] for s in samples.values() for k in ['on','off']})
report = dict(scene=sha(path('main')),renderer=log.splitlines()[0],
              inputs={p.name:sha(p) for p in (Path(cfg['source_json']),work/'capture.gd',work/'visual.gd')},
              captures={k:sha(work/(k+'.png')) for k in paths},samples=samples)
(P/'build/surface_colors.json').write_text(json.dumps(report,indent=2)+'\n')
