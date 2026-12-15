"""Read-only scene audit. Resolve every track through its actual AnimationPlayer root."""
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

import numpy as np

P = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(P))
from source_data import Bin, RAW, path, scn

scene = scn('main')
nodes = scene.nodes()
lookup = {n['path']: n['index'] for n in nodes}
assert len(nodes) == len(lookup)
files = {}


def record(file):
    files[file.relative_to(RAW).as_posix()] = sha256(file.read_bytes()).hexdigest()


def exported(i):
    mapping = RAW / (scene.ext[i]['path'].removeprefix('res://') + '.remap')
    record(mapping)
    file = RAW / re.search(r'path="res://([^"]+)"', mapping.read_text())[1]
    record(file)
    return Bin(file).parse()


def resolve(root, node_path):
    for part in node_path.split(':')[0].split('/'):
        if part in ('.', ''):
            continue
        if part == '..':
            root = nodes[root]['parent']
            assert root >= 0
        else:
            root = lookup[(nodes[root]['path'] + '/' if root else '') + part]
    return root


def ancestors(i):
    while i >= 0:
        yield i
        i = nodes[i]['parent']


def visibility(i):
    chain = list(ancestors(i))
    hidden = [j for j in chain if not nodes[j]['props'].get('visible', True)]
    return dict(node=i, path=nodes[i]['path'], parent=nodes[i]['parent'],
                visible=nodes[i]['props'].get('visible', True), parents=chain[1:],
                hidden_by=hidden, initially_visible=not hidden)


def position(i):
    m = np.eye(4)
    for j in ancestors(i):
        tr = nodes[j]['props'].get('transform')
        if not tr:
            continue
        assert tr['$type'] == 'Transform3D'
        v = np.array(tr['data'])
        p = np.eye(4)
        p[:3, :3], p[:3, 3] = v[:9].reshape(3, 3), v[9:]
        m = p @ m
    return m[:3, 3].round(7).tolist()


def refs(value):
    if isinstance(value, list):
        for item in value:
            yield from refs(item)
    elif isinstance(value, dict) and 'NodePath' in value:
        yield value['NodePath']


record(path('main'))
lights = {n['index'] for n in nodes if str(n['type']).endswith('Light3D')}
env = {n['index'] for n in nodes if n['type'] == 'WorldEnvironment'}
post = {n['index'] for n in nodes if n['path'].startswith('Camera/post processing')}
parents = defaultdict(list)
for i in sorted(lights):
    for j in ancestors(nodes[i]['parent']):
        parents[j].append(i)
players = [n for n in nodes if n['type'] == 'AnimationPlayer']
resources = {i for i, r in enumerate(scene.internal) if r['type'] == 'Animation'}
external = {}
for i, r in enumerate(scene.ext):
    if r['type'] == 'Material':
        external[i] = exported(i).internal[-1]['props']

materials = {}
for i, r in enumerate(scene.internal):
    if r['type'] == 'StandardMaterial3D' and r['props'].get('emission_enabled'):
        materials[f'internal/{i}'] = r['props']
for i, props in external.items():
    if props.get('emission_enabled') or i in (199, 200):
        materials[f'external/{i}'] = dict(source=scene.ext[i]['path'], **props)


def material_id(ref):
    if isinstance(ref, dict):
        if 'SubResource' in ref:
            return f'internal/{ref["SubResource"]}'
        if 'ExtResource' in ref:
            return f'external/{ref["ExtResource"]}'


emitters = {}
blinks = []
instances = {}
for n in nodes:
    i, props = n['index'], n['props']
    if n['instance']:
        rid = n['instance']['ExtResource']
        if rid not in instances:
            sub = exported(rid)
            instances[rid] = dict(source=scene.ext[rid]['path'], instances=[],
                                  lights=[s['path'] for s in sub.nodes() if str(s['type']).endswith('Light3D')])
        instances[rid]['instances'].append(i)
    if props.get('script') == {'ExtResource': 198}:
        assert scene.ext[198]['path'].endswith('/BlinkerBranch.gd')
        blinks.append(dict(controller=i, **visibility(n['parent']), on=material_id(props['mat_1']),
                           off=material_id(props['mat_2']), delay_seconds=[props['delay_range1'], props['delay_range2']]))
    mats = {material_id(v) for k, v in props.items() if 'material' in k}
    mesh = props.get('mesh')
    if isinstance(mesh, dict) and 'SubResource' in mesh:
        src = scene.internal[mesh['SubResource']]['props']
        mats.add(material_id(src.get('material')))
        mats.update(material_id(s.get('material')) for s in src.get('_surfaces', []))
    selected = sorted(mats.intersection(materials))
    if selected:
        emitters[i] = dict(**visibility(i), materials=selected)


def post_stage(i):
    data = visibility(i)
    mat = nodes[i]['props'].get('material')
    if mat:
        data['material'] = material_id(mat)
        if 'SubResource' in mat:
            props = scene.internal[mat['SubResource']]['props']
            data['shader'] = scene.ext[props['shader']['ExtResource']]['path']
        else:
            props = external[mat['ExtResource']]
            data['source'] = scene.ext[mat['ExtResource']]['path']
        data['uniforms'] = {k: v for k, v in props.items() if k.startswith('shader_parameter/')}
    return data


def classify(target, prop, kind, keys):
    if target in lights:
        return 'light'
    if target in env:
        return 'environment'
    if target in post or 'shader_parameter/' in prop:
        return 'post_process'
    if 'emission' in prop:
        return 'emission'
    if 'shadow' in prop:
        return 'shadow'
    if target in parents:
        return 'light_parent'
    if kind == 'method' and any(a['method'] in ('BeginGame', 'AdrenalineHit', 'Toggle') for a in keys['values']):
        return 'script_cue'
    if target == 340:
        return 'screen_fade'
    if target in emitters or prop in ('layers', 'emitting') or prop.endswith('albedo_color'):
        return 'surface'
    if prop in ('color', 'modulate', 'self_modulate', 'transparency'):
        return 'other_color_or_opacity'


tracks = []
attached = set()
paths = set()
total = 0
for player in players:
    owner, pp = player['index'], player['props']
    root = resolve(owner, pp.get('root_node', {'NodePath': '..'})['NodePath'])
    for library, link in pp['libraries'].items():
        lib = link['SubResource']
        for clip, ref in scene.internal[lib]['props']['_data'].items():
            rid = ref['SubResource']
            attached.add(rid)
            anim = scene.internal[rid]['props']
            for key, value in anim.items():
                if not key.endswith('/path'):
                    continue
                total += 1
                paths.add((rid, key))
                target = resolve(root, value['NodePath'])
                prop = value['NodePath'].partition(':')[2]
                prefix = key[:-4]
                fields = {k[len(prefix):]: v for k, v in anim.items() if k.startswith(prefix)}
                category = classify(target, prop, fields['type'], fields['keys'])
                if not category:
                    continue
                # Preserve duplicate tracks, inactive tracks and RESET. Values, transitions,
                # interpolation, loop flags and Bezier handles stay in Godot source units.
                track = dict(category=category, player=owner, player_path=player['path'], root=root,
                             library=lib, library_name=library, animation=rid, clip=clip,
                             seconds=anim.get('length', 1.), loop=anim.get('loop_mode', 0),
                             speed=pp.get('speed_scale', 1.), index=int(key.split('/')[1]),
                             target=target, target_path=nodes[target]['path'], property=prop, **fields)
                if category == 'light_parent':
                    track['affects_lights'] = parents[target]
                tracks.append(track)

assert attached == resources
assert paths == {(i, k) for i in resources for k in scene.internal[i]['props'] if k.endswith('/path')}
tracked = lights | env | post | set(parents) | set(emitters) | {t['player'] for t in tracks}
bindings = []
for n in nodes:
    for field, value in n['props'].items():
        for ref in refs(value):
            if not ref or ref.startswith('/'):
                continue
            try:
                target = resolve(n['index'], ref)
            except (KeyError, AssertionError):
                continue  # Optional links outside this scene are not animation tracks.
            if target in tracked:
                bindings.append(dict(owner=n['index'], owner_path=n['path'], field=field,
                                     target=target, target_path=nodes[target]['path']))

inventory = []
for i in sorted(lights):
    props = nodes[i]['props']
    mask = props.get('light_cull_mask', 0xffffffff)
    receivers = [n['index'] for n in nodes if n['type'] in ('MeshInstance3D', 'GPUParticles3D', 'Label3D')
                 and n['props'].get('layers', 1) & mask]
    inventory.append(dict(**visibility(i), kind=nodes[i]['type'], properties=props, position_world=position(i),
                          layer_mask=mask, layer_match_count=len(receivers),
                          limited_layer_matches=receivers if len(receivers) <= 16 else None,
                          direct_tracks=[j for j, t in enumerate(tracks) if t['target'] == i],
                          parent_tracks=[j for j, t in enumerate(tracks) if i in t.get('affects_lights', [])]))

# Scene scripts can override energy, visibility and grading without an animation key.
script_effects = []
for name in ('BlinkerBranch', 'BlockoutManager', 'BpmLight', 'CameraManager', 'CrtManager', 'DeathManager',
             'EndingManager', 'IntroManager', 'ItemInteraction', 'PipelineManager'):
    file = RAW / 'scripts' / (name + '.gd')
    record(file)
    function = None
    for line, raw in enumerate(file.read_text(encoding='utf-8-sig').splitlines(), 1):
        code = raw.split('#')[0].strip()
        if code.startswith('func '):
            function = code[5:].split('(')[0]
        if re.search(r'adjustment_|\.light_energy|\.set_surface_override_material|\.HideClub\('
                     r'|objArray_club\[|mask\.visible|main_light_tabletop\.visible|main_array_(?:hide|toggle):'
                     r'|\.play\("(?:hit|looping|loop exterior|.*brightness.*|flicker pill|cut out|fade in|fade out)"', code):
            script_effects.append(dict(script=file.name, function=function, line=line, statement=code))

counts = Counter(t['category'] for t in tracks)
assert (len(lights), len(env), len(players), len(resources), len(paths), total) == (29, 1, 60, 193, 1023, 1027)
assert (counts['light'], counts['environment'], counts['light_parent']) == (36, 7, 72)
assert Counter(x['on'] for x in blinks) == {'external/199': 32, 'external/219': 80}
assert not any(item['lights'] for item in instances.values())
report = dict(
    scene=path('main').relative_to(RAW).as_posix(), sources=files,
    summary=dict(nodes=len(nodes), lights=len(lights), environment_nodes=len(env), players=len(players),
                 animations=len(resources), unique_tracks=len(paths), bound_tracks=total,
                 recorded_tracks=len(tracks), categories=counts, blinkers=len(blinks)),
    scope=['Positions and visibility describe the serialized scene before scripts and animations.',
           'Layer matches ignore distance, occlusion, visibility and external mesh instances.',
           'Each player binding is counted separately. Players 735 and 737 share a library.',
           'Script effects are selected source cues. This audit does not certify rendered pixels.'],
    lights=inventory, environment=[dict(**visibility(i), settings=scene.internal[
        nodes[i]['props']['environment']['SubResource']]['props']) for i in sorted(env)],
    post_processing=[post_stage(i) for i in sorted(post)], light_ancestors=[visibility(i) for i in sorted(parents)],
    emissive_and_switch_materials=materials, surface_bindings=list(emitters.values()), blinkers=blinks,
    instances=list(instances.values()), tracks=tracks, links=bindings, script_effects=script_effects)
out = P / 'build/main_light_inventory.json'
out.write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + '\n', encoding='utf-8', newline='\n')
print('main.scn', report['summary'])
