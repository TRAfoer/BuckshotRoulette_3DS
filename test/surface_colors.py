"""Check 3D surface colors against Godot post-processing, independently of raw source tints."""
from pathlib import Path
if __package__:from .fixture_paths import input_file
else:from fixture_paths import input_file
from collections import Counter
from hashlib import sha256
import json
import struct
import sys
import re
import numpy as np
from PIL import Image

P = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(P))
from source_data import path, scn

B = P/'build'
D = P/'intermediate/color_ref'
report = json.loads((B/'surface_colors.json').read_bytes())


def digest(file):
    return sha256(file.read_bytes()).hexdigest()


assert digest(path('main'))==report['scene']
assert digest(P/'color_reference.gd')==report['inputs']['capture.gd']
source = json.loads((D/'scene.json').read_bytes())
assert digest(input_file(P, source['source_json']))==report['inputs']['c01_main.json']
assert digest(D/'visual.gd')==report['inputs']['visual.gd']
images = {}
for name,key in report['captures'].items():
    file = D/(name+'.png')
    assert digest(file)==key
    with Image.open(file) as im:
        images[name] = np.asarray(im.convert('RGB'))
    assert not (images[name]==[0,255,0]).all(axis=2).any(), name

measured = {}
for name,ref in report['samples'].items():
    active,base = images[ref['on']],images[ref['off']]
    # Count only pixels that got brighter when this particular surface
    # appeared. This excludes both the background and glyph drop shadows.
    bright = active.max(axis=2)>base.max(axis=2)
    if name in ('deck','eyes'):
        keep = bright & (active[:,:,0] > active[:,:,1])
    else:
        keep = bright & (active[:,:,1]==255)
    rgb,n = Counter(map(tuple,active[keep].tolist())).most_common(1)[0]
    assert list(rgb)==ref['rgb'] and n>=12, (name,rgb,n,ref)
    measured[name] = rgb

scene = scn('main')
nodes = scene.nodes()
env = scene.internal[source['env_id']]['props']
np.testing.assert_allclose([env['adjustment_brightness'],env['adjustment_contrast'],env['adjustment_saturation']],
                           [1.49,.8,.26],atol=1e-6)
assert env['adjustment_enabled'] and env['tonemap_mode']==3
assert [scene.internal[source['shader_id']]['props']['shader_parameter/'+c+'_COMPONENT'] for c in
        ('RED','GREEN','BLUE')]==[7]*3
assert [n['index'] for n in nodes if n['props'].get('material_override')=={'ExtResource':219}]==[
    541,550,556,557,568,*range(834,842),*range(924,932)]
assert [n['index'] for n in nodes if n['props'].get('material_override')=={'ExtResource':199}]==[1524,1525]
assert measured['deck']==measured['eyes']==(182,109,109)
assert measured['rack']==measured['inverter']==(219,255,219)
assert measured['writer']==(255,255,219)
assert {measured[k] for k in ('letters','console','540','572','573','574')}=={(219,255,182)}
for i in (540,555,572,573,574,*range(1243,1248),*range(1741,1748)):
    assert nodes[i]['props']['modulate']['data']==[0,1,0,1]
for i in range(1533,1539):
    assert nodes[i]['props']['modulate']['data']==[0,0,0,1]
for i in (84,86,89,91):
    assert nodes[i]['props']['theme_override_colors/font_color']['data']==[1,1,1,1]
assert all('modulate' not in nodes[i]['props'] for i in (744,749))
volume = scn('menu').nodes()[80]['props']['theme_override_colors/font_color']['data']
assert volume[1]>volume[0]>volume[2] and volume[3]==1


def grade(rgb):
    # Simulate the second TEV multiplier and the seven threshold passes.
    return tuple(round(min(255,2*c)*7//255*255/7) for c in rgb)


def read_mesh(key,roles):
    file = P/'romfs'/(key+'.bin')
    found = Counter()
    with file.open('rb') as f:
        magic,maps,groups,total = struct.unpack('<4sIII',f.read(16))
        assert magic==b'EXT5'
        for _ in range(maps):
            w,h = struct.unpack('<HH',f.read(4))
            f.seek(2*w*h,1)
        batches = list(struct.iter_unpack('<3I',f.read(12*groups)))
        assert sum(n for _,_,n in batches)==total
        for role,texture,n in batches:
            vertices = np.frombuffer(f.read(16*n),dtype='u1').reshape(n,16)
            if role not in roles:
                continue
            rgb, = np.unique(vertices[:,12:15],axis=0).tolist()
            assert (vertices[:,15]==255).all()
            assert grade(rgb)==measured[roles[role]], (key,role,rgb)
            found[role] += n
        assert not f.read(1)
    assert found.keys()==roles.keys()
    return dict(sha256=digest(file),vertices=found)


form = read_mesh('form',dict.fromkeys(range(33,39),'writer'))
closeups = read_mesh('closeups',dict.fromkeys(range(18,23),'console')|{39:'eyes'})
keys = (B/'blink_keys.h').read_text()
groups = re.findall(r'\{\d+,\d+,\d+,\d+,\{(\d+),(\d+),(\d+)\}\}',keys)
assert [grade(map(int,g)) for g in groups]==[measured['deck'],measured['rack']]
assert 'blinkOff[3]={0,0,0}' in keys
inverter = re.search(r'inverterLed=\{(\d+),(\d+),(\d+)\}',(B/'item_light.h').read_text())
assert grade(map(int,inverter.groups()))==measured['inverter']
letter = int(re.search(r'SIGN_MARKER_RGB=(0x\w+)',(B/'signkeys.h').read_text())[1],16)
assert tuple(letter.to_bytes(3,'big'))==measured['letters']
display = (P/'display_ui.h').read_text()
for role,ref in [('DISPLAY_LABEL','540'),('DISPLAY_RULE','rack')]:
    rgba = int(re.search(role+r'=(0x\w+)',display)[1],16)
    assert rgba & 1
    assert grade(round((rgba>>k & 31)*128/31) for k in (11,6,1))==measured[ref]
summary = dict(post_color=measured,reference=digest(B/'surface_colors.json'),form=form,
               closeups=closeups,volume_label_ungraded=volume,paper_rgb=[0,0,0],
               flat_text_rgb=[255,255,255],pure_green_reference_pixels=0)
print('Source-post check',measured)
(B/'surface_color_check.json').write_text(json.dumps(summary,indent=2)+'\n')
