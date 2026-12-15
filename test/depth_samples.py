"""Offline visibility checks for the articulated table prop.

Use the real scene indices, local animation matrices, PICA texture and both
LCD camera projections. Only the prop is rasterized. Other scene geometry,
HUD, lighting changes and rasterizer edge rules are outside the prediction.
With --screens, test that the regular normal recording actually agrees with
the nearer surfaces, and that R23 agrees with the old submission order.
"""
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT/'build'
OLD = ROOT/'test/fixtures/r23'
sys.path.insert(0, str(ROOT))
from draw_ranges import table


def sha(blob):
    return hashlib.sha256(blob).hexdigest()


def check(condition, *info):
    if not condition:
        raise ValueError(' '.join(map(str, info)))


def rows(text):
    return np.fromstring(text.replace('{', '').replace('}', '').strip().rstrip(','), sep=',')


def load():
    poses, packets, xyz, indices, lenses, names = table()
    source = (BUILD/'banks.h').read_text()
    bank = json.loads((BUILD/'banks.json').read_bytes())['banks']['table']
    at = bank['offset'] + poses.nbytes + packets.nbytes
    data = (ROOT/'romfs/scenes.bin').read_bytes()
    vertices = np.frombuffer(data, '<i2', 8*bank['vertices'], at).reshape(-1, 8)
    uv_scale = float(re.search(r'uvScale=([\d.]+)', source)[1])

    # The two overhead captures and the two upper capture ranges must use
    # the very same prop indices. Skip the replaced placeholder batches.
    packets_by_view = {}
    for first, count in np.unique(poses[:, 6:], axis=0):
        group = packets[first:first+count]
        actor = group[(group[:, 2] == 1) & ((group[:, 1] & 16) == 0)]
        packets_by_view[int(first)] = actor
    selected = packets_by_view[0]
    check(len(packets_by_view) >= 4 and all(np.array_equal(v, selected) for v in packets_by_view.values()),
          'prop draw lists differ between cameras')
    meshes = []
    for tex, flags, actor, count, start in selected.tolist():
        # The packed split point is a count of indices, not triangles.
        cut = flags >> 8 if flags & 64 else count
        check(0 < cut <= count and cut % 3 == 0, 'invalid packet split')
        ids = indices[start:start+count]
        parts = [(ids[:cut], 'Child' if flags & 32 else ''), (ids[cut:], 'Detail')]
        for subset, joint in parts:
            if len(subset):
                meshes.append((joint, xyz[subset].reshape(-1, 3, 3)))
    check(flags & 128 and sum(bool(int(f) & 128) for f in selected[:, 1]) == 1,
          'expected the final prop packet to be the animated opacity layer')
    tint = vertices.view('u1')[ids, 12:15].astype(float)
    attrs = np.column_stack((vertices[ids, 4:6]*uv_scale, tint)).reshape(-1, 3, 5)
    check(np.all(vertices.view('u1')[ids, 15] == 255), 'non-opaque vertex alpha')

    spec = rows(source.split('maps[TEXTURES]={')[1].split('};')[0]).astype(int).reshape(-1, 5)
    offset, w, h, rgba, _ = spec[tex]
    check(not rgba and w % 8 == h % 8 == 0, 'expected tiled RGB565')
    raw = np.frombuffer((ROOT/'romfs/textures.bin').read_bytes(), '<u2', w*h, offset)
    rgb = np.column_stack((raw >> 11, (raw >> 5) & 63, raw & 31))/[31, 63, 31]*255
    y, x = np.indices((h, w))
    def morton(k):
        return (k & 1) | ((k & 2) << 1) | ((k & 4) << 2)
    texture = rgb[(y//8*(w//8)+x//8)*64 + morton(x) + 2*morton(y)][::-1]

    text = (BUILD/'native.h').read_text()
    pattern = r'static const float (\w+)\[\]\[12\]=\{(.*?)\};'
    keys = {n: rows(v).reshape(-1, 3, 4) for n, v in re.findall(pattern, text, re.S)}
    camera = dict(zip(names, lenses))
    # draw_ranges.table() omits the lower lenses from its return value.
    lens_text = (BUILD/'lenses.h').read_text()
    all_lenses = rows(lens_text.split('static const Lens sockets[]={')[1].split('};')[0]).reshape(-1, 7)
    camera['S_PAD'] = all_lenses[-2]
    check(np.allclose(camera['S_PAD'][:6], poses[-2, :6].view('<f4')), 'wrong lower camera')
    metadata = dict(batches=list(packets_by_view), texture=tex, flags=flags, indices=count,
                    vertices_per_face=3, format='RGB565', texture_size=[int(w), int(h)])
    return meshes, attrs, texture, keys, camera, metadata


def place(meshes, keys, track, frame):
    faces = []
    for suffix, v in meshes:
        if track:
            m = keys[track+suffix][frame]
            v = v @ m[:, :3].T + m[:, 3]
        faces.append(v)
    return np.concatenate(faces)


def project(v, camera, width):
    yaw, pitch, roll, fov = camera[3:]
    c, t, a = np.cos([yaw, pitch, roll])
    s, p, b = np.sin([yaw, pitch, roll])
    axes = np.array([[-a*s-b*c*p, b*t, a*c-b*s*p],
                     [b*s-a*c*p, a*t, -b*c-a*s*p], [c*t, p, s*t]])
    q = (v-camera[:3]) @ axes.T
    check(q[:, :, 2].min() > .05, 'probe crosses near plane')
    q[:, :, :2] *= np.array([1, -1])*(120/np.tan(np.deg2rad(fov*.5)))/q[:, :, 2:]
    q[:, :, :2] += [width/2, 120]
    return q


def raster(q, width, attrs):
    # Simulate two submissions in parallel. GEQUAL uses reverse depth,
    # so the largest reciprocal distance is the frontmost surface.
    base = np.zeros((240, width))
    last = np.zeros_like(base)
    front = np.zeros_like(base)
    last_attr = np.zeros((240, width, 5))
    front_attr = np.zeros_like(last_attr)
    split = len(q) - len(attrs)
    for i, tri in enumerate(q):
        tx, ty, tz = tri.T
        x0, x1 = max(0, int(tx.min())), min(width, int(tx.max())+1)
        y0, y1 = max(0, int(ty.min())), min(240, int(ty.max())+1)
        if x0 >= x1 or y0 >= y1:
            continue
        yy, xx = np.ogrid[y0:y1, x0:x1]
        xx, yy = xx+.5-tx[2], yy+.5-ty[2]
        x, y = tx[:2]-tx[2], ty[:2]-ty[2]
        den = x[0]*y[1]-x[1]*y[0]
        if abs(den) < 1e-9:
            continue
        u, v = (xx*y[1]-yy*x[1])/den, (yy*x[0]-xx*y[0])/den
        valid = (u >= 0) & (v >= 0) & (u+v <= 1)
        inv = u/tz[0] + v/tz[1] + (1-u-v)/tz[2]
        tile = np.s_[y0:y1, x0:x1]
        if i < split:
            base[tile] = np.maximum(base[tile], np.where(valid, inv, 0))
            continue
        # Color-only writes can replace the last layer without replacing
        # its depth. Full writes additionally reject more distant faces.
        old = valid & (inv >= base[tile])
        new = old & (inv >= front[tile])
        weights = np.stack((u, v, 1-u-v), axis=-1)/tz
        out = (weights @ attrs[i-split])/np.maximum(inv[..., None], 1e-6)
        last_attr[tile][old] = out[old]
        front_attr[tile][new] = out[new]
        last[tile][old] = inv[old]
        front[tile][new] = inv[new]
    return (base+front) > 0, front > 0, front-last > 2e-6, last_attr, front_attr


def shade(attrs, tex):
    # Nearest texture sampling and the existing seven quantization passes.
    h, w = tex.shape[:2]
    x, y = np.floor(attrs[:, :2]*[w, h]).astype(int).T
    tinted = np.rint(tex[y % h, x % w]*attrs[:, 2:]/255)
    gain = round(.89*255)/255
    step = np.clip(np.floor(np.rint(tinted*gain*2)*7/255), 0, 7)
    return np.rint(step*255/7).astype(int)


def runs(mask):
    y, x = np.where(np.diff(np.pad(mask, ((0, 0), (1, 1))), axis=1))
    return np.column_stack((y[::2], x[::2], x[1::2])).tolist()


def samples(report):
    meshes, attrs, tex, keys, cameras, packet = load()
    report['packet'] = packet
    report['coordinates'] = 'LCD local, origin upper left. Runs are [y, x0, x1) with exclusive x1. Add (40,240) on lower LCD for normal captures.'
    report['scope'] = 'Prop self-occlusion at full opacity, neutral 2D camera, nearest texture sampling. Other scene geometry and overlays are excluded.'
    probes = [
        ('home', 'S_HOME', '', 0), ('enemy', 'S_ENEMY', '', 0),
        ('upper', 'S_HOME', 'keyRaise', 21), ('lower', 'S_PAD', 'keyRaise', 21),
        ('idle_lower', 'S_PAD', '', 0), ('moving_out', 'S_PAD', 'keyLift', 3),
        ('outside', 'S_PAD', 'keyLift', 6), ('moving_in', 'S_PAD', 'keySet', 9),
        ('returned', 'S_PAD', 'keySet', 12),
    ]
    results = report['probes'] = {}
    expected = {}
    for label, lens, track, frame in probes:
        w = 320 if lens == 'S_PAD' else 400
        q = project(place(meshes, keys, track, frame), cameras[lens], w)
        whole, part, errors, old, new = raster(q, w, attrs)
        old_rgb, new_rgb = shade(old[part], tex), shade(new[part], tex)
        wrong = errors[part]
        delta = abs(old_rgb-new_rgb).sum(1)
        y, x = np.where(part)
        order = np.argsort(-delta, kind='stable')
        points = []
        for i in order:
            if not wrong[i] or delta[i] < 70:
                continue
            if any((p['x']-x[i])**2+(p['y']-y[i])**2 < 25 for p in points):
                continue
            points.append(dict(x=int(x[i]), y=int(y[i]), color_only=old_rgb[i].tolist(),
                               nearest=new_rgb[i].tolist()))
            if len(points) == 8:
                break
        results[label] = dict(lens=lens, track=track or 'rest', key=frame, width=w,
                              prop_pixels=int(whole.sum()), packet_pixels=len(y),
                              self_overwrites=int(wrong.sum()), distinct_colors=int((delta > 8).sum()),
                              overwrite_runs=runs(errors), packet_runs=runs(part), points=points)
        expected[label] = (whole, part, wrong, old_rgb, new_rgb)
    for label in ('home', 'enemy', 'upper', 'lower'):
        probe = results[label]
        check(probe['self_overwrites'] > 0 and probe['points'], 'ineffective depth probe', label)
    n = lambda name: results[name]['prop_pixels']
    check(n('outside') == 0 < n('moving_out') < n('idle_lower')
          and 0 < n('moving_in') < n('returned'), 'lower transition visibility')
    return expected


def color_errors(image, sample):
    _, part, _, old, new = sample
    rgb = image[part].astype(int)
    return np.abs(rgb-old).sum(1), np.abs(rgb-new).sum(1)


def compare(image, sample, prior, lower=False):
    whole, part, wrong, old, new = sample
    a, b = color_errors(image, sample)
    # A single step of the 7-level palette is 36 or 37. An 8-unit L1
    # tolerance thus cannot misidentify a neighboring quantization level.
    rows = dict(packet_pixels=int(part.sum()), error_pixels=int(wrong.sum()))
    for label, diff in [('color_only', a), ('nearest', b)]:
        rows[label] = dict(matches=int((diff < 8).sum()), error_region=int((diff[wrong] < 8).sum()))
    distinct = wrong & (old != new).any(1)
    rows['distinct'] = int(distinct.sum())
    rows['prefer_color_only'] = int((a[distinct] < b[distinct]).sum())
    rows['prefer_nearest'] = int((b[distinct] < a[distinct]).sum())
    if prior and lower:
        # R23 deliberately omitted this entire model from the lower camera.
        check((b < 8).mean() < .35, 'expected the R23 lower prop to be missing', rows)
    else:
        good, alt = (a, b) if prior else (b, a)
        check((good < 8).mean() > .80 and (good[wrong] < 8).mean() > .80,
              'visible surface colors differ', rows)
        check((good[distinct] < alt[distinct]).mean() > .80,
              'occlusion order disagrees with projection', rows)
    return rows


def recorded(root, samples, prior):
    from PIL import Image

    folder = root/'build/screens'
    run = json.loads((folder/'normal.json').read_bytes())
    manifest = json.loads((root/'build/manifest.json').read_bytes())
    check(run['memory_errors'] == 0 and run['sha256'] == manifest['BuckshotRoulette.3dsx']['sha256'],
          'invalid or obsolete normal run', root)
    for name in ('scenes.bin', 'textures.bin'):
        check(sha((root/'romfs'/name).read_bytes()) == manifest[name]['sha256'], 'stale ROMFS', root, name)
    result = dict(program=run['sha256'], from_sd=run['from_sd'], captures=[])
    ticks = sorted(map(int, run['screens']))
    used = set()
    for key, target, lo, hi in [('home', 1850, 1825, 1950), ('enemy', 3075, 3000, 3250),
                                ('upper', 3300, 3250, 3425), ('upper', 3350, 3250, 3425)]:
        sample = samples[key]
        # Align to a held pose using only pixels whose colors do not
        # depend on the depth policy. The actual test uses other pixels.
        stable = (sample[3] == sample[4]).all(1)
        for t in sorted((n for n in ticks if lo <= n <= hi and n not in used), key=lambda n: abs(n-target)):
            with Image.open(folder/f'normal_{t}.png') as raw:
                image = np.array(raw.convert('RGB'))
            h = sha(image.tobytes())
            check(image.shape == (480, 400, 3) and h == run['screens'][str(t)], 'screenshot mismatch', t)
            top = image[:240]
            if (color_errors(top, sample)[0][stable] < 8).mean() >= .8:
                break
        else:
            raise ValueError(f'No aligned {key} capture near {target} in {folder}')
        used.add(t)
        stats = dict(probe=key, tick=t, raw_rgb_sha256=h, top=compare(top, sample, prior))
        if key == 'upper':
            stats['lower'] = compare(image[240:, 40:360], samples['lower'], prior, True)
        result['captures'].append(stats)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--screens', action='store_true', help='verify paired R23 and R24 normal recordings')
    args = parser.parse_args()
    report = dict(geometry_passed=False, screens_passed=None)
    for path in ('romfs/scenes.bin', 'romfs/textures.bin', 'build/banks.json', 'build/banks.h',
                 'build/lenses.h', 'build/native.h'):
        report.setdefault('sources', {})[path] = sha((ROOT/path).read_bytes())
    try:
        expected = samples(report)
        report['geometry_passed'] = True
        if args.screens:
            report['screens_passed'] = False
            report['r23'] = recorded(OLD, expected, True)
            report['r24'] = recorded(ROOT, expected, False)
            report['screens_passed'] = True
            for row in report['r24']['captures']:
                print(row['tick'], row['probe'], 'nearest/error pixels',
                      row['top']['nearest']['error_region'], '/', row['top']['error_pixels'])
                if 'lower' in row:
                    print(row['tick'], 'lower nearest/visible pixels',
                          row['lower']['nearest']['matches'], '/', row['lower']['packet_pixels'])
    finally:
        (BUILD/'depth_samples.json').write_text(json.dumps(report, indent=1)+'\n', encoding='utf-8')
    print('PASS geometry', len(expected), 'views', 'and both recordings' if args.screens else '(geometry only)')


if __name__ == '__main__':
    main()
