"""Reattach main.scn BlinkerBranch material overrides to the compact room VBOs."""
import json
import re
import struct
import numpy as np
from source_data import P, RAW, Bin, scn
from color_fit import vertex_rgb

B, I, O = P/'build', P/'intermediate', P/'romfs'
W = P/'support/walk'/'intermediate'
UNIT = 64  # substeps per 60 Hz tick


def indicators():
    scene = scn('main')
    nodes = scene.nodes()
    script = 'scripts/BlinkerBranch.gd'
    source = (RAW/script).read_text()
    assert 'randf_range(delay_range1, delay_range2)' in source
    assert source.count('create_timer(delay, false).timeout') == 2
    assert re.findall(r'set_surface_override_material\(0, (mat_[12])\)', source) == ['mat_1', 'mat_2']
    branch = next(i for i, r in enumerate(scene.ext) if r['path'] == 'res://' + script)
    lamps = [n for n in nodes if n['props'].get('script') == {'ExtResource': branch}]
    meshes = [nodes[n['parent']] for n in lamps]
    assert all(n['type'] == 'MeshInstance3D' for n in meshes)
    paths = {n['path']: i for i, n in enumerate(meshes)}
    assert len(paths) == len(lamps) == 112

    def color(i):
        remap = (RAW/(scene.ext[i]['path'][6:] + '.remap')).read_text()
        asset = RAW/re.search(r'path="res://([^"]+)"', remap)[1]
        props = Bin(asset).parse().internal[-1]['props']
        channel = 'emission' if props.get('emission_enabled') else 'albedo_color'
        rgba = props[channel]['data']
        assert rgba[3] == 1
        # All lamps are on the white map. The PICA stage multiplies RGB by two.
        return tuple(round(c * 127.5) for c in rgba[:3])

    with (O/'textures.bin').open('rb') as f:
        assert f.read(128) == b'\xff' * 128
    groups = []
    for a, b, material, rgb in ((0, 32, 199, (128, 0, 0)), (32, 112, 219, (0, 128, 0))):
        data = [l['props'] for l in lamps[a:b]]
        assert all(p == data[0] for p in data)
        p = data[0]
        assert p['mat_1']['ExtResource'] == material and p['mat_2']['ExtResource'] == 200
        assert color(material) == rgb
        # The original albedo/emission enters ACES and color adjustments
        # before posterization. The raw primary is not the emitted LCD color.
        rgb = vertex_rgb('deck' if material==199 else 'rack')
        lo, hi = [round(p['delay_range' + k] * 60 * UNIT) for k in '12']
        assert 0 < lo <= hi and 2 * hi <= 65536
        groups.append((a, b, lo, hi, rgb))
    off = color(200)
    assert off == (0, 0, 0)
    return paths, lamps, groups, off


def mesh_owners(paths):
    # Recover surface boundaries before index culling. The green draw also
    # contains unrelated meshes. A draw-wide color override would tint those.
    names = json.loads((W/'names.json').read_bytes())
    surfaces = json.loads((W/'surfaces.json').read_bytes())
    original = (W.parent/'romfs/world.bin').read_bytes()
    world = (I/'world.bin').read_bytes()
    nv, ni, nd = struct.unpack_from('<3I', world, 4)
    start = 160 + nd * 52
    assert world[:start] == original[:start] and len(original) == len(world) + 2 * ni
    draws = np.ndarray((nd, 7), '<u4', world, offset=160, strides=(52, 4))
    vertices = np.frombuffer(world, 'u1', offset=start).reshape(nv, 16)
    idx = np.frombuffer(original, '<u2', offset=len(world)).astype(int)
    owner = np.full(nv, -1, int)
    for names_in_draw, draw in zip(names, draws, strict=True):
        if paths.keys().isdisjoint(names_in_draw):
            continue
        mat, flags, _, _, first, count, base = map(int, draw)
        candidates = [s for s in surfaces if s['path'] in names_in_draw
                      and s['mat'] == mat and s['flags'] & 15 == flags & 15]
        pos = first
        for path in names_in_draw:
            s = next(s for s in candidates if s['path'] == path)
            candidates.remove(s)
            end = pos + s['triangles'] * 3
            ids = np.unique(idx[pos:end] + base)
            assert (owner[ids] == -1).all(), path
            owner[ids] = paths.get(path, -2)
            pos = end
        assert pos == first + count
    assert np.bincount(owner[owner >= 0]).tolist() == [4] * 32 + [24] * 80
    return owner, draws, vertices


def bank_ranges(paths):
    owner, draws, vertices = mesh_owners(paths)
    sizes = {k: int(v) for k, v in re.findall(r'#define (\w+) (\d+)', (B/'route.h').read_text())}
    with (I/'route.bin').open('rb') as f:
        poses = np.fromfile(f, '<u4', sizes['POSES'] * 8).reshape(-1, 8)
        batches = np.fromfile(f, '<u4', sizes['BATCHES'] * 4).reshape(-1, 4)
        ix = np.fromfile(f, '<u2').astype(int)
    scenes = (O/'scenes.bin').read_bytes()
    result = {}
    for name, d in json.loads((B/'banks.json').read_bytes())['banks'].items():
        first = poses[d['first'], 6]
        projected = [ix[k:k+n] + draws[g, 6] for g, _, n, k in batches[first:first+d['batches']]]
        pool = np.unique(np.concatenate(projected))
        tags = owner[pool]
        # Confirm every triangle remap against the packed ROM before trusting
        # a vertex range. Only untextured static lamp vertices are writable.
        off = d['offset'] + 32 * d['poses']
        bs = np.frombuffer(scenes, '<u4', 5*d['batches'], off).reshape(-1, 5)
        off += bs.nbytes
        pv = np.frombuffer(scenes, 'u1', d['vbo'], off).reshape(-1, 16)
        local = np.frombuffer(scenes, '<u2', d['indices'], off + pv.nbytes)
        assert len(pool) == len(pv) == d['vertices'] < 65536
        assert np.array_equal(vertices[pool[tags >= 0]], pv[tags >= 0])
        for ids, (texture, flags, actor, n, k) in zip(projected, bs, strict=True):
            assert np.array_equal(ids, pool[local[k:k+n]])
            if (owner[ids] >= 0).any():
                assert texture == flags == actor == 0
        result[name] = []
        for i in range(len(paths)):
            ids = np.flatnonzero(tags == i)
            assert (len(ids) > 0) == (name == 'table' or (name == 'approach' and i >= 32))
            assert len(ids) < 256 and (np.diff(ids) == 1).all()
            result[name].append((int(ids[0]) if len(ids) else 0, len(ids)))
        print(name, len(np.unique(tags[tags >= 0])), 'lamps,', (tags >= 0).sum(), 'vertices')
    return result


def export():
    paths, lamps, groups, off = indicators()
    ranges = bank_ranges(paths)
    def triple(rgb):
        return '{%d,%d,%d}' % rgb
    lines = ['// From main.scn BlinkerBranch, indexed by packed bank. Generated by blink.py.',
             '#pragma once',
             'enum { BLINK_UNIT=%d, BLINK_COUNT=%d };' % (UNIT, len(lamps)),
             'static const struct BlinkGroup {unsigned short first,end,minimum,maximum; unsigned char rgb[3];} blinkGroups[]={']
    for a, b, lo, hi, rgb in groups:
        lines.append(' {%d,%d,%d,%d,%s},' % (a, b, lo, hi, triple(rgb)))
    lines.extend(['};', 'static const unsigned char blinkOff[3]=' + triple(off) + ';',
                  'static const struct BlinkRange {unsigned short start[2]; unsigned char count[2];} blinkRanges[BLINK_COUNT]={'])
    for i, lamp in enumerate(lamps):
        a, n = ranges['approach'][i]
        t, m = ranges['table'][i]
        lines.append(' {{%d,%d},{%d,%d}}, // main.scn #%d' % (a, t, n, m, lamp['index']))
    (B/'blink_keys.h').write_text('\n'.join(lines + ['};', '']), encoding='ascii', newline='\n')


if __name__ == '__main__':
    export()
