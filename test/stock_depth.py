"""Compare D16 geometry-only visibility on the two overhead table cameras.

Run after building the SD release. For a hypothetical frustum, pass --near 6.4.
No textures, fragment shading, other objects, GPU rounding or emulator required.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re

import numpy as np

if __package__:
    from .shared_view import lens, project, stock, table
else:
    from shared_view import lens, project, stock, table

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / 'build'
ROM = ROOT / 'romfs'
NUMBER = r'([0-9]+(?:\.[0-9]*)?(?:[eE][+-]?[0-9]+)?)'


def digest(blob):
    return hashlib.sha256(blob).hexdigest()


def inputs():
    """Check that the geometry, transforms and commands really occur in the SD executable."""
    manifest = json.loads((BUILD/'manifest.json').read_bytes())
    app = 'BuckshotRoulette.3dsx'
    binary = (BUILD/app).read_bytes()
    checks = {app: digest(binary)}
    for name in ('items.bin', 'performance.bin', 'stock.bin'):
        raw = (ROM/name).read_bytes()
        assert raw in binary, name
        checks[name] = digest(raw)
    for name, sha in checks.items():
        assert manifest[name]['sha256'] == sha, name
    for name in ('build/lenses.h', 'build/stock_detail.h', 'build/item_moves.h',
                 'build/banks.h', 'build/takes.h', 'scene_draw.h', 'items.h'):
        checks[name] = digest((ROOT/name).read_bytes())
    return checks


def models(info, detail):
    # The packed stock range contains contiguous draw commands in item order.
    # Reconstruct a surface ID per triangle without merging adjacent batches
    # that happen to share a texture.
    ranges = iter(info['levels'][detail])
    for item, triangles in zip(info['items'], stock(ROOT, detail), strict=True):
        lengths = []
        for _ in range(item['surfaces']):
            _, count, _ = next(ranges)
            assert count >= 0 and count % 3 == 0
            lengths.append(count//3)
        assert sum(lengths) == len(triangles) == item['focus' if detail else 'table']
        if item['name']=='adrenaline':assert lengths[4]==0
        surfaces = np.repeat(np.arange(len(lengths)), lengths)
        yield triangles.astype(float), surfaces
    assert next(ranges, None) is None


def fragments(xy, z):
    """Enumerate covered pixel centres and linearly interpolate 1/z."""
    first = np.maximum(np.ceil(xy.min(1)-.5).astype(int), [0, 0])
    last = np.minimum(np.floor(xy.max(1)-.5).astype(int), [319, 239])
    size = np.maximum(last-first+1, 0)
    count = size.prod(1)
    ids = np.repeat(np.arange(len(count)), count)
    offset = np.arange(len(ids)) - (count.cumsum()-count)[ids]
    x = first[ids, 0] + offset % size[ids, 0]
    y = first[ids, 1] + offset // size[ids, 0]
    p = np.column_stack([x+.5, y+.5]) - xy[ids, 0]
    a = xy[ids, 1]-xy[ids, 0]
    b = xy[ids, 2]-xy[ids, 0]

    def cross(u, v):
        return u[:, 0]*v[:, 1]-u[:, 1]*v[:, 0]

    area = cross(a, b)
    with np.errstate(divide='ignore', invalid='ignore'):
        u = cross(p, b)/area
        v = cross(a, p)/area
    valid = (area != 0) & (u >= 0) & (v >= 0) & (u+v <= 1)
    u, v, ids = u[valid], v[valid], ids[valid]
    inverse = (1-u-v)/z[ids, 0]+u/z[ids, 1]+v/z[ids, 2]
    return (y*320+x)[valid], ids, inverse


def measure(xy, z, surfaces, old, new, far, syringe):
    pixel, triangle, inverse = fragments(xy, z)

    def front(depth):
        # Stable sorting keeps submission order. GEQUAL gives depth ties
        # to the last submitted fragment, even on a different surface.
        order = np.lexsort((depth, pixel))
        px = pixel[order]
        return triangle[order[np.r_[px[:-1] != px[1:], True]]]

    ideal = front(inverse)
    assert len(ideal)
    result = Counter(pixels=len(ideal), samples=1)
    if syringe:
        # In item_adrenaline.scn subresource 4 is the orange inner core.
        result['ideal_core'] = int((surfaces[ideal] == 4).sum())
    for label, near in [('original', old), ('candidate', new)]:
        d16 = np.floor(65535*(inverse-1/far)/(1/near-1/far))
        actual = front(d16)
        result[label+'_wrong_triangle'] = int((actual != ideal).sum())
        result[label+'_wrong_surface'] = int((surfaces[actual] != surfaces[ideal]).sum())
        if syringe:
            result[label+'_visible_core'] = int((surfaces[actual] == 4).sum())
    return result


def closest_in_motion(focus, cameras):
    """Check all sampled poses. Linear interpolation cannot exceed either endpoint."""
    path = BUILD/'item_moves.h'
    minima = {}
    for key in ('takeKeys', 'placeKeys', 'liftKeys'):
        poses = table(path, key)/4096.
        if key == 'liftKeys':
            poses = poses.swapaxes(0, 1)
        assert len(poses) == len(focus) == 9
        nearest = np.inf
        for (triangles, _), group in zip(focus, poses):
            verts = triangles.reshape(-1, 3)
            transforms = group.reshape(-1, 4, 3)
            for eye, axes, _ in cameras:
                v = transforms @ axes[2]
                depth = verts @ v[:, :3].T + v[:, 3] - eye @ axes[2]
                nearest = min(nearest, float(depth.min()))
        minima[key] = nearest
    return minima


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--near', type=float, help='trial distance instead of tableNear')
    parser.add_argument('--out', type=Path, default=BUILD/'R35_stock_depth.json')
    args = parser.parse_args()
    render = (ROOT/'scene_draw.h').read_text(encoding='utf8')
    assert re.search(r'floorScene\s*=\s*C3D_RenderTargetCreateFromTex\([^;]+GPU_RB_DEPTH16\)', render)
    source = re.search(r'\btableNear\s*=\s*'+NUMBER+r'f?\s*;', render)
    if not source and args.near is None:
        parser.error('tableNear missing in scene_draw.h. Use --near for a trial.')
    configured = float(source[1]) if source else None
    near = args.near if args.near is not None else configured
    bank = (BUILD/'banks.h').read_text()
    old, far = [float(re.search(name+r'\s*=\s*'+NUMBER, bank)[1]) for name in ('nearClip', 'farClip')]
    assert 0 < old < near < far
    checks = inputs()
    info = json.loads((BUILD/'stock_detail.json').read_bytes())
    slots = np.fromfile(ROM/'items.bin', '<f4').astype(float).reshape(2, 9, 8, 4, 3)
    cameras = [lens(ROOT, name) for name in ('PAD', 'DONOR')]
    # Match prepareStock's selected-item lift, including the dealer inventory.
    lift = float(re.search(r'if\s*\(selected\)\s*m\.r\[1\]\.w\s*\+=\s*([.\d]+)f',
                           (ROOT/'items.h').read_text(encoding='utf8'))[1])
    geometry = [list(models(info, detail)) for detail in (0, 1)]
    motion = closest_in_motion(geometry[1], cameras)
    assert min(motion.values()) > near, motion
    total = Counter()
    items = {}
    samples = []
    for k, item in enumerate(info['items']):
        name = item['name']
        stats = Counter()
        for side, camera in enumerate(cameras):
            for slot, transform in enumerate(slots[side, k]):
                for detail in (0, 1):
                    triangles, surfaces = geometry[detail][k]
                    pose = transform.copy()
                    pose[3, 1] += detail*lift
                    xy, z = project(camera, pose, triangles)
                    assert near < z.min() and z.max() < far
                    # shared_view.project centres on a 400-wide recording.
                    row = measure(xy-[40, 0], z, surfaces, old, near, far, name == 'adrenaline')
                    samples.append(dict(item=name, side=side, slot=slot, detail=detail,
                                        nearest=float(z.min()), **row))
                    stats.update(row)
        items[name] = dict(stats)
        total.update(stats)
    assert total['samples'] == 288 and len(items) == 9
    assert total['original_visible_core'] == total['ideal_core'] == total['candidate_visible_core'] == 0
    for error in ('wrong_surface', 'wrong_triangle'):
        assert total['candidate_'+error] < total['original_'+error], error
    report = dict(scope='Offline single-item geometry depth only. No texture/alpha, lighting, world '
                        'occlusion or hardware rasterization. Counts are projected samples, not measured LCD errors.',
                  projection='320x240 pixel centres, both winding orders, continuous reciprocal depth '
                             'reference versus floored D16 with GEQUAL and original surface draw order.',
                  inputs=checks, original_near=old, candidate_near=near, source_near=configured,
                  trial=args.near is not None, far=far, motion_nearest=motion,
                  totals=dict(total), items=items, samples=samples)
    args.out.write_text(json.dumps(report, indent=2)+'\n', encoding='utf8')
    print('Geometry only, near', old, '->', near, dict(total))
    print('Motion minima', motion)


if __name__ == '__main__':
    main()
