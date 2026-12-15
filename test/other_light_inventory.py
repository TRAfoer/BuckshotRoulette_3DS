"""Offline inventory of visual lighting in the supplied non-main scenes.

Run python -B test/other_light_inventory.py. No Godot or script execution.
Add --screens to verify the normal and options LCD recordings after capture.
Use the single-player manifest for membership, not filenames or shared UI.
Animation declarations are evidence of authored keys, not runtime playback.
"""
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

P = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(P))
from source_data import Bin, RAW

SCOPE = P.parent / 'NDS/nds_single_player_assets/build'
manifest = SCOPE / 'scope_manifest.json'
scope = json.loads(manifest.read_bytes())
sources = {c['resource']: c for c in scope['containers']}
external = {}


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def resolve(remap):
    relative = re.search(r'^path="res://([^"]+)"', remap.read_text(encoding='utf8'), re.M)[1]
    return RAW / relative


def material(b, p):
    result = {}
    for key, value in p.items():
        if key == 'script':
            continue
        if isinstance(value, dict) and 'ExtResource' in value:
            value = b.ext[value['ExtResource']]['path']
        result[key] = value
    return result


def external_info(resource):
    if resource not in external:
        path = resolve(RAW / (resource.removeprefix('res://') + '.remap'))
        b = Bin(path).parse()
        external[resource] = dict(sha256=digest(path), type=b.typ, props=material(b, b.internal[-1]['props']))
    return external[resource]


def inspect(path, b, nodes):
    result = dict(file=path.relative_to(RAW).as_posix(), sha256=digest(path), nodes=len(nodes),
                  lights=[], environments=[], particles=[], tracks=[], post=[], materials=[],
                  external_materials=[], material_nodes={}, overlays=[], scene_instances=[])
    players = defaultdict(list)
    visible = {}
    for n in nodes:
        i, name, typ, p = n['index'], n['path'], n['type'], n['props']
        visible[i] = bool(visible.get(n['parent'], True) and p.get('visible', True))
        node = dict(index=i, path=name, visible_in_scene=visible[i])
        if n['instance'] and 'ExtResource' in n['instance']:
            result['scene_instances'].append(dict(node, resource=b.ext[n['instance']['ExtResource']]['path']))
        if typ in ('OmniLight3D', 'SpotLight3D', 'DirectionalLight3D', 'PointLight2D', 'DirectionalLight2D'):
            result['lights'].append(dict(node, type=typ, props=p))
        elif typ == 'WorldEnvironment':
            idx = p['environment']['SubResource']
            result['environments'].append(dict(node, resource=idx, props=b.internal[idx]['props']))
        elif typ in ('GPUParticles3D', 'CPUParticles3D'):
            result['particles'].append(dict(node, type=typ, props=material(b, p)))
        elif typ == 'AnimationPlayer':
            for lib in p['libraries'].values():
                for clip, ref in b.internal[lib['SubResource']]['props']['_data'].items():
                    players[ref['SubResource']].append(dict(node, clip=clip, autoplay=p.get('autoplay') == clip))
        elif typ == 'ColorRect' and 'post processing/' in name:
            ref = p['material']
            if 'SubResource' in ref:
                parameters = material(b, b.internal[ref['SubResource']]['props'])
            else:
                parameters = external_info(b.ext[ref['ExtResource']]['path'])['props']
            result['post'].append(dict(node, material=parameters))
        elif typ in ('ColorRect', 'TextureRect') and any(w in name for w in ('viewblocker', 'backdrop', 'death screen')):
            result['overlays'].append(dict(node, props=material(b, p)))
    for i, r in enumerate(b.ext):
        if r['type'] in ('Material', 'ParticleProcessMaterial'):
            external_info(r['path'])
            result['external_materials'].append(r['path'])
            result['material_nodes'][r['path']] = [n['index'] for n in nodes if {'ExtResource': i} in n['props'].values()]
    result['material_count'] = sum(r['type'] == 'StandardMaterial3D' for r in b.internal)
    result['animation_count'] = sum(r['type'] == 'Animation' for r in b.internal)
    for i, r in enumerate(b.internal):
        p = r['props']
        if r['type'] == 'StandardMaterial3D' and (p.get('emission_enabled') or p.get('shading_mode') == 0):
            uses = [n['index'] for n in nodes if {'SubResource': i} in n['props'].values()]
            result['materials'].append(dict(index=i, direct_nodes=uses, props=material(b, p)))
        if r['type'] != 'Animation':
            continue
        for key, value in p.items():
            if not key.endswith('/path'):
                continue
            target = value['NodePath']
            if not re.search(r':(light_\w+|omni_range|adjustment_\w+|emission\w*|color|modulate|font_color)$', target):
                if not ('viewblocker' in target and target.endswith(':visible')):
                    continue
            prefix = key[:-4]
            keys = p[prefix+'keys']
            result['tracks'].append(dict(animation=i, players=players[i], track=int(key.split('/')[1]),
                target=target, enabled=p.get(prefix+'enabled', True), loop=p.get('loop_mode', 0),
                length=p.get('length', 1), interpolation=p.get(prefix+'interp'), update=keys.get('update'),
                seconds=keys['times']['data'], values=keys['values'], transitions=keys['transitions']['data']))
    return result


def menu_evidence(menu):
    """Match the runtime constants to source interpolation, times and targets."""
    script = RAW / 'scripts/MenuManager.gd'
    start = script.read_text(encoding='utf8').split('func Start():', 1)[1].split('\nfunc ', 1)[0]
    assert re.search(r'for\s+(\w+)\s+in\s+screens:\s*\1\.visible\s*=\s*false', start)
    assert re.search(r'\btitle\.visible\s*=\s*false', start)
    assert 'snap' in re.findall(r'animator_intro\.play\("([^"]+)"\)', start)
    assert re.search(r'for\s+(\w+)\s+in\s+waterfalls:\s*\1\.pause\(\)', start)
    assert re.search(r'create_timer\(\s*4\s*,\s*false\s*\)', start)
    tracks = {(t['animation'], t['track']): t for t in menu['tracks']}
    right, left, mask, backdrop = (tracks[pair] for pair in ((20, 0), (20, 1), (20, 2), (16, 1)))
    for t in (right, left, mask, backdrop):
        assert t['enabled'] and t['interpolation'] == 1 and t['update'] == 0
        assert all(v == 1 for v in t['transitions'])
    assert {right['target'], left['target']} == {lamp['path'] + ':light_energy' for lamp in menu['lights']}
    assert right['seconds'] == left['seconds'] == [0, 4] and right['values'] == left['values'] == [400, 0]
    assert mask['target'].endswith('/viewblocker:color') and backdrop['target'].endswith('/credits backdrop:color')
    for t, alpha in ((mask, [0, 0, 1]), (backdrop, [0, 1, 1, 0])):
        assert [c['data'] for c in t['values']] == [[0, 0, 0, a] for a in alpha]
    snap = [round(t*60) for t in mask['seconds']]
    credits = [round(t*60) for t in backdrop['seconds']]
    assert snap == [0, 216, 240] and credits[0] == 0
    header = P / 'menu_light.h'
    keys = {k: int(v) for k, v in re.findall(r'([A-Z_]+)=(\d+)', header.read_text())}
    assert [keys['MENU_BLOCK'], keys['MENU_SNAP']] == [t//4 for t in snap[1:]]
    assert [keys[k] for k in ('CREDIT_DARK', 'CREDIT_LIFT', 'CREDIT_CLEAR')] == credits[1:]
    return dict(script_sha256=digest(script), runtime_sha256=digest(header), source_ticks=snap,
                credit_ticks=credits, runtime=keys, port='Both side lights scale the baked waterfall before grading. '
                'Black overlays follow grading. The four-second source start is compressed to one second.')


def menu_screens():
    import numpy as np
    from PIL import Image
    root = P / 'build/screens'
    rom = digest(P / 'build/BuckshotRoulette.3dsx')
    logs = {k: json.loads((root / (k+'.json')).read_bytes()) for k in ('normal', 'options')}
    assert all(m['sha256'] == rom and m['process_exit'] for m in logs.values())

    def lcd(mode, tick):
        im = Image.open(root / f'{mode}_{tick}.png').convert('RGB')
        assert im.size == (400, 480) and sha256(im.tobytes()).hexdigest() == logs[mode]['screens'][str(tick)]
        a = np.asarray(im)
        return a[:240], a[240:, 40:360]

    # Hidden title and labels leave only the two frozen, graded 3D views.
    first, mid, last = [lcd('normal', t) for t in (50, 75, 100)]
    for high, half, low in zip(first, mid, last):
        assert high.mean() > half.mean() > low.mean()
        assert np.isin(half, [(i*255+3)//7 for i in range(8)]).all()
        assert not np.any(low > half), 'waterfall shifted during snap'
    # The return label is below row 216. The scrolling text has not yet
    # entered either sampled area while the backdrop darkens.
    fades = {}
    for t in (250, 275, 300, 325, 375):
        a, b = lcd('options', t)
        fades[t] = [round(float(block.mean()), 5) for block in (a, b[:216])]
    for curve in zip(*fades.values()):
        assert all(a > b for a, b in zip(curve, curve[1:])) and curve[-1] == 0, curve
    for t in (575, 625):
        top, lower = lcd('options', t)
        assert not top.any() and (lower[:216] == 255).sum() > 300
    assert lcd('options', 675)[0].any()
    return dict(rom=rom, credits_mean_rgb=fades, snap_mean_rgb=[
        [round(float(block.mean()), 5) for block in pair] for pair in (first, mid, last)])


def main():
    single, auxiliary, excluded = {}, {}, {}
    remaps = sorted(RAW.rglob('*.tscn.remap'))
    for f in remaps:
        key = 'res://' + f.relative_to(RAW).as_posix().removesuffix('.remap')
        if key.startswith('res://multiplayer/') or key == 'res://scenes/main.tscn':
            excluded[key] = 'multiplayer' if 'multiplayer/' in key else 'separate main audit'
            continue
        path = resolve(f)
        b = Bin(path).parse()
        if key == 'res://instances/player_info_segment.tscn':
            scripts = [r['path'] for r in b.ext if r['type'] == 'Script']
            assert scripts and all(r.startswith('res://multiplayer/') for r in scripts)
            excluded[key] = scripts
            continue
        row = inspect(path, b, b.nodes())
        if key in sources:
            assert row['sha256'] == sources[key]['source_sha256']
            single[key] = row
        else:
            auxiliary[key] = row
    # The only nested scene is a compressed GLB reused twice in heaven.
    # Match its cached native extraction to both source and manifest hashes.
    for key in sorted({r['resource'] for s in single.values() for r in s['scene_instances']}):
        src = sources[key]
        path = resolve(RAW / (key[6:] + '.import'))
        native = SCOPE / 'native_sources' / (src['id'] + '.json')
        assert digest(native) == src['native_json_sha256']
        d = json.loads(native.read_bytes())
        assert key == d['container'] and digest(path) == d['source_sha256'] == src['source_sha256']
        from types import SimpleNamespace
        b = SimpleNamespace(internal=d['resources'], ext=d['external'])
        single[key] = dict(inspect(path, b, d['nodes']), native_sha256=digest(native))
    assert set(single) == set(sources) - {'res://scenes/main.tscn'}
    summary = Counter(remaps=len(remaps), excluded=len(excluded), auxiliary=len(auxiliary), containers=len(single))
    for row in single.values():
        for field in ('nodes','material_count','animation_count'):
            summary[field] += row[field]
        for field in ('lights','environments','particles','tracks','post'):
            summary[field] += len(row[field])
        summary['post_visible'] += sum(t['visible_in_scene'] for t in row['post'])
        summary['non_reset_tracks'] += sum(any(a['clip'] != 'RESET' for a in t['players']) for t in row['tracks'])
        summary['unshaded'] += sum(m['props'].get('shading_mode') == 0 for m in row['materials'])
        summary['emission_flags'] += sum(bool(m['props'].get('emission_enabled')) for m in row['materials'])
    refs = {r for row in single.values() for r in row['external_materials']}
    summary['emission_flags'] += sum(bool(external[r]['props'].get('emission_enabled')) for r in refs)
    assert summary['lights'] == 7 and summary['environments'] == 2 and summary['emission_flags'] == 1
    assert all(not row['lights'] and not row['tracks'] and not row['materials']
               for key, row in single.items() if key.startswith('res://instances/'))
    doc = dict(scope_manifest_sha256=digest(manifest), summary=summary, single=single,
               menu_start=menu_evidence(single['res://scenes/menu.tscn']),
               excluded=excluded, auxiliary_not_counted=auxiliary, external_materials=external,
               notes=['Only single is counted. Reused resources count once per container.',
                      'Visibility is inherited before script changes. RESET keys are included separately.',
                      'Emission enabled alone does not imply visible radiance. Particle emission is not light.',
                      'Shared menu visual nodes are included. No multiplayer-specific scene is counted.'])
    if '--screens' in sys.argv:
        doc['menu_screens'] = menu_screens()
        print(json.dumps(doc['menu_screens']))
    target = P / 'build/other_light_inventory.json'
    target.write_text(json.dumps(doc, ensure_ascii=False, indent=2, sort_keys=True)+'\n', encoding='utf8')
    print(json.dumps(summary, sort_keys=True))


if __name__ == '__main__':
    main()
