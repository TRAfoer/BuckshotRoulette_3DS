"""Check packed AC10 syringe cores on the authored item takes, then emit the safe draw exclusions.

Run after performance.py and lenses.py. No emulator or package installation is needed.
Only the opaque surfaces of the same mesh may conceal a core. Independent caps, hands
and the environment are deliberately excluded. Never apply this to the table stock.
"""
from collections import Counter
from pathlib import Path
import hashlib
import json
import math
import re
import struct

import numpy as np
from numba import njit

ROOT = Path(__file__).resolve().parents[1]
B = ROOT/'build'
FILES = ('romfs/performance.bin', 'build/performance.json', 'build/takes.h', 'build/lenses.h',
         'build/banks.h', 'stage.h', 'director.h', 'view.h', 'stereo.h', 'items.h',
         'contact.h', 'performers.h', 'scene_draw.h', 'main.c')
SOURCE = ROOT.parent/'NDS/nds_first_person_test/build/full_geometry/catalog.json'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def array(text, name):
    block = text.split(name, 1)[1].split('=', 1)[1].split(';', 1)[0]
    return np.array(json.loads(block.replace('{', '[').replace('}', ']')))


def packed():
    raw = (ROOT/'romfs/performance.bin').read_bytes()
    spec = json.loads((B/'performance.json').read_bytes())
    assert raw[:4] == b'AC10' and sha(raw) == spec['sha256']
    header = (B/'takes.h').read_text()
    sizes = {k: int(v) for k, v in re.findall(r'ART_(\w+)=(\d+)', header)}
    pos = 4
    maps = []
    for index in range(sizes['MAPS']):
        w, h = struct.unpack_from('<HH', raw, pos)
        pos += 4
        tex = np.frombuffer(raw, '<u2', w*h, pos)
        pos += tex.nbytes
        maps.append(dict(index=index, width=w, height=h, sha256=sha(tex.tobytes()),
                         opaque=bool((tex & 1).all()), white=bool((tex == 65535).all())))

    def read(name, dtype):
        nonlocal pos
        a = np.frombuffer(raw, dtype, sizes[name], pos)
        pos += a.nbytes
        return a

    parts = read('SURFACES', '<u4,<u4,<u4,<f4')
    meshes = read('MESHES', '<u4,<u4')
    frames = read('FRAMES', '<u4,<u4')
    commands = read('COMMANDS', '<u4,(3,4)<f4')
    vertices = read('VERTS', [('point', '<i2', 4), ('uv', '<i2', 2), ('rgba', 'u1', 4)])
    assert pos == len(raw)
    paths = {m: p for p, m in spec['paths'].items()
             if 'adrenaline' in p and p.startswith(('player item interaction parent/', 'dealer hands main1/'))}
    catalog = json.loads(SOURCE.read_bytes())
    scene = {m['node_path']:m for m in catalog['meshes']
             if m['container'] == 'res://scenes/main.tscn' and m['node_path'] in paths.values()}
    candidates = {}
    for m, path in paths.items():
        src = scene[path]['surfaces']
        first, count = map(int, meshes[m])
        assert len(src) == count
        if count != 5:
            continue
        material = src[-1]['material']
        color = material['albedo_color']
        assert not material.get('texture') and np.allclose(color, [1, .0912119, 0, 1])
        assert 'aehathateh.png' in src[0]['material']['texture_resource']
        points = []
        surfaces = []
        for j in range(count):
            tex, start, length, step = parts[first+j]
            span = vertices[start:start+length]
            assert maps[tex]['opaque'] and (span['rgba'][:, 3] == 255).all()
            assert length % 3 == 0 and length
            points.append(span['point'][:, :3].astype(float)*float(step))
            surfaces.append(dict(part=first+j, first_vertex=int(start), vertices=int(length),
                                 triangles=int(length)//3, vertices_sha256=sha(span.tobytes()),
                                 material=src[j]['material'].get('key'),
                                 texture=src[j]['material'].get('texture_resource'), packed=maps[tex]))
        assert surfaces[-1]['packed']['white']
        assert np.all(span['rgba'][:, 0] > 0) and np.all(span['rgba'][:, 2] == 0)
        core = surfaces[-1]
        meta = dict(mesh=m, path=path, part=core['part'], first_vertex=core['first_vertex'],
                    vertices=core['vertices'], triangles=core['triangles'], albedo=color,
                    surfaces=surfaces, takes={}, views={})
        candidates[m] = (np.concatenate(points).reshape(-1, 3, 3), meta)
    assert len(candidates) == 4
    takes = {'user9':array(header, 'userTakes')[9], 'dealer9':array(header, 'dealerTakes')[9]}
    takes.update({f'reach9_{i}':a for i, a in enumerate(array(header, 'pickupTakes')[8])})
    # Check every frame referencing these mesh IDs, including all pickup variants.
    covered = np.zeros(len(frames), bool)
    for name, take in takes.items():
        assert list(take) == spec['reels'][name]
        start, n = take[:2]
        covered[start:start+n] = True
    mask = np.isin(commands['f0'], list(candidates))
    for start, n in frames[~covered]:
        assert not mask[start:start+n].any()
    return candidates, takes, frames, commands


def lenses():
    h = (B/'lenses.h').read_text()

    def curve(label):
        block = h.split('static const Lens '+label+'[]={')[1].split('};')[0]
        return np.array([np.fromstring(s.strip().strip(',').replace('{', '').replace('}', ''), sep=',')
                         for s in block.strip().splitlines()])

    names = h.split('enum Socket {')[1].split('}')[0].split(',')
    sockets = dict(zip([s[2:] for s in names], curve('sockets'), strict=True))
    return sockets, curve('rig_borrow')


def camera(sockets, player, take, t):
    if take == 'user9':
        return player[min(t, len(player)-1)]
    enemy = sockets['ENEMY']
    if take.startswith('reach9_') and int(take.split('_')[-1]) >= 8 and t < 66:
        # Include the borrowed-item grid pan too, even for an unreachable slot.
        grid = sockets['LEFT_GRID' if (int(take.split('_')[-1]) & 3) < 2 else 'RIGHT_GRID']
        a = enemy+(grid-enemy)*(1-(1-min(t, 30)/36)**5)
        return a if t < 30 else a+(enemy-a)*(1-(1-(t-30)/36)**5)
    return enemy


def transform(points, cam):
    x, y, z, yaw, pitch, roll, fov = cam
    c, u, a = np.cos([yaw, pitch, roll])
    s, v, b = np.sin([yaw, pitch, roll])
    basis = np.array([[-a*s-b*c*v, b*u, a*c-b*s*v], [b*s-a*c*v, a*u, -b*c-a*s*v], [c*u, v, s*u]])
    q = (points-cam[:3])@basis.T
    inverse = 1/q[:, :, 2]
    return q[:, :, :2]*inverse[:, :, None]*[1, -1]*(120/np.tan(np.deg2rad(fov/2))), inverse


@njit(cache=False)
def coverage(xy, depth, width, height, split, lo, hi):
    # Both winding orders. The last part is the candidate core. All earlier
    # surfaces in this mesh write opaque depth before it, as confirmed in AC10.
    shell = np.full((height, width), -np.inf)
    core = np.full((height, width), -np.inf)
    for j in range(len(xy)):
        target = shell if j < split else core
        a, b, c = xy[j]
        x0 = max(0, math.ceil(min(a[0], b[0], c[0])-.5))
        x1 = min(width-1, math.floor(max(a[0], b[0], c[0])-.5))
        y0 = max(0, math.ceil(min(a[1], b[1], c[1])-.5))
        y1 = min(height-1, math.floor(max(a[1], b[1], c[1])-.5))
        ex, ey = b[0]-a[0], b[1]-a[1]
        fx, fy = c[0]-a[0], c[1]-a[1]
        area = ex*fy-ey*fx
        if abs(area) < 1e-10:
            continue
        for y in range(y0, y1+1):
            for x in range(x0, x1+1):
                dx, dy = x+.5-a[0], y+.5-a[1]
                u = (dx*fy-dy*fx)/area
                v = (dy*ex-dx*ey)/area
                if u < 0 or v < 0 or u+v > 1:
                    continue
                d = (1-u-v)*depth[j, 0]+u*depth[j, 1]+v*depth[j, 2]
                if lo <= d <= hi and d >= target[y, x]:
                    target[y, x] = d
    total, exposed = 0, 0
    for j in range(height):
        for i in range(width):
            if core[j, i] >= lo:
                total += 1
                if core[j, i] >= shell[j, i]:
                    exposed += 1
    return total, exposed


def measure(points, report, cam, sockets, near, far):
    split = len(points)-report['triangles']

    def check(view, xy, depth, width, height, lo, hi):
        n, visible = coverage(xy, depth, width, height, split, lo, hi)
        row = report['views'].setdefault(view, Counter())
        row.update(samples=1, covered_frames=int(n > 0), projected_core_pixels=n, visible_core_pixels=visible)

    # Centre view and both eyes at full stereo strength, plus the table view.
    for source, view in [(cam, 'top'), (sockets['PAD'], 'lower')]:
        xy, inverse = transform(points, source)
        width = 320 if view == 'lower' else 400
        assert np.all(inverse > 0) and np.all(inverse <= 1/near[view]) and np.all(inverse >= 1/far)
        xy += [width/2, 120]
        check(view, xy, inverse, width, 240, 1/far, 1/near[view])
        if view == 'top':
            stops = [('HEALTH', 2.6), ('TRAY', 3), ('YESNO', 3.2), ('CUT', 3.5), ('GROW', 3.6)]
            focus = min(10., *(np.linalg.norm(sockets[k][:3]-source[:3])+f for k, f in stops))
            for name, sign in [('left', -1), ('right', 1)]:
                eye = xy.copy()
                eye[:, :, 0] += sign*1.5*(focus*inverse-1)
                check(name, eye, inverse, width, 240, 1/far, 1/near[view])
    # contact.h uses MIN with a linear increasing height tint and no depth
    # writes. Test the lowest overlaid heights in the clipped caster slab.
    x, y, z = points.transpose(2, 0, 1)
    uv = np.stack((x+.16*y+.09136, z-.21*y-.11991), axis=-1)*(64/14)+64
    check('contact', uv, -y, 128, 128, -.65, .70)


def main():
    candidates, takes, frames, commands = packed()
    sockets, player = lenses()
    header = (B/'banks.h').read_text()
    near = dict(top=float(re.search(r'nearClip=([\d.]+)', header)[1]),
                lower=float(re.search(r'tableNear\s*=\s*([\d.]+)', (ROOT/'scene_draw.h').read_text())[1]))
    far = float(re.search(r'farClip=([\d.]+)', header)[1])
    for name, (start, n, _) in takes.items():
        for t in range(int(n)*2):
            a, count = frames[start+t//2]
            b, count2 = frames[start+min(t//2+(t % 2), n-1)]
            for j, (m, pose) in enumerate(commands[a:a+count]):
                if m not in candidates:
                    continue
                # performers.h::sampleTransform interpolates only matching commands.
                if j < count2 and commands[b+j][0] == m:
                    pose = (pose+commands[b+j][1])*.5
                local, record = candidates[m]
                curve = record['takes'].setdefault(name, dict(begin=t, end=t, ticks=0))
                curve.update(end=t, ticks=curve['ticks']+1)
                world = local@pose[:, :3].T+pose[:, 3]
                measure(world, record, camera(sockets, player, name, t), sockets, near, far)
    hidden = []
    records = []
    for _, record in candidates.values():
        views = record['views']
        assert all(views[k]['projected_core_pixels'] for k in ('top', 'left', 'right'))
        exposed = sum(row['visible_core_pixels'] for row in views.values())
        if exposed == 0:
            hidden.append(record['part'])
        record['excluded'] = exposed == 0
        records.append(record)
        print(record['mesh'], record['part'], 'poses', views['top']['samples'],
              'visible pixels', {k:v['visible_core_pixels'] for k, v in views.items()})
    hidden.sort()
    assert hidden
    generated = '#pragma once\nstatic const unsigned stockActionHidden[]={' + ','.join(map(str, hidden)) + '};\n'
    (B/'stock_action.h').write_text(generated, encoding='ascii', newline='\n')
    report = dict(scope='Offline AC10 self-occlusion for the authored action clips, geometry only. '
                       'A result applies only to these poses and cameras, not arbitrary rotations or free cameras. '
                       'No independent cap, hands, desk or background used as occluders.',
                  limitations='Approximate continuous depth at pixel centres. No PICA rounding, jitter, zoom '
                              'transients, partial stereo settings, other camera handoffs or hardware test.',
                  sampling='Every 60 Hz tick including half frames. 400x240 centre and both full stereo eyes, '
                           '320x240 PAD, plus 128x128 contact MIN geometry slab. Reach slots 8..15 include grid pans.',
                  near=near, far=far, inputs={k:sha((ROOT/k).read_bytes()) for k in FILES},
                  catalog_sha256=sha(SOURCE.read_bytes()), generated_sha256=sha(generated.encode('ascii')),
                  excluded_parts=hidden, records=sorted(records, key=lambda r:r['part']))
    (B/'R35_action_depth.json').write_text(json.dumps(report, indent=2)+'\n', encoding='utf8')
    print('Verified parts', hidden)


if __name__ == '__main__':
    main()
