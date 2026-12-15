"""Same-eye static coverage check for the R24 route. Run with python -B test/eye_cull.py."""
from pathlib import Path
from hashlib import sha256
from unittest.mock import patch
import json
import math
import os
import re
import sys
import numba
import numpy as np

P = Path(__file__).resolve().parents[1]
R = P
BASE = P / 'support/walk'
OUT = P / 'build' / 'eye_cull.json'
# Use the same R24 textures and shared full mesh as test/visibility.py.
sys.dont_write_bytecode = True
sys.path.insert(0, str(R))
os.environ['R3_MAPS'] = '1'
os.environ.pop('CHECK_3DSX', None)
njit = numba.njit

def no_cache(*args, **kwargs):
    kwargs['cache'] = False
    return njit(*args, **kwargs)

with patch.object(numba, 'njit', no_cache):
    import test_walk as w

assert w.P == R
B = R / 'build'
I = R / 'intermediate'
cfg = {k: int(v) for k, v in re.findall(r'#define (\w+) (\d+)', (B/'route.h').read_text())}
with (I/'route.bin').open('rb') as f:
    rows = np.fromfile(f, '<u4', cfg['POSES']*8).reshape(-1, 8)
    packets = np.fromfile(f, '<u4', cfg['BATCHES']*4).reshape(-1, 4)
    ix = np.fromfile(f, '<u2').astype('i')
assert len(ix) == cfg['INDICES']
labels = json.loads((BASE/'intermediate/names.json').read_bytes())
world = (I/'world.bin').read_bytes()
offset = 160 + w.nd*52
assert world[:offset] == w.world[:offset]
vertices = np.frombuffer(world, 'u1', offset=offset).reshape(w.nv, 16)
original = np.frombuffer(w.world, 'u1', count=w.nv*16, offset=offset).reshape(w.nv, 16)
np.testing.assert_array_equal(vertices[:, :12], original[:, :12])
colors = vertices[:, 12:]/255.
traces = np.asarray([255, 255, 255, 0, 0, 0], 'u1')
packed = (R/'romfs/scenes.bin').read_bytes()
banks = json.loads((B/'banks.json').read_bytes())['banks']

def stream(index):
    first, count = rows[index, 6:]
    for g, role, n, start in packets[first:first+count]:
        yield int(g), int(role), ix[start:start+n] + w.draws[g][6]

# Same actor masks as R20 test/visibility.py. Static room geometry alone
# participates in both renders. The held-off default hand group is never
# drawn by scene_draw.h in the approach and table banks (banks.py flag 8).
parts = np.zeros(w.ni//3, 'u1')
for g, role, indices in stream(cfg['CAM_TABLE']):
    if role:
        first, n = w.draws[g][4:6]
        dyn = set(map(tuple, indices.reshape(-1, 3)))
        tris = w.ids[first:first+n].reshape(-1, 3)
        parts[first//3:(first+n)//3][[tuple(t) in dyn for t in tris]] = role
for g in (4, 13, 16):
    assert labels[g] == ['restroom_CLUB/pill bottle main', 'restroom_CLUB/Cylinder_026']
    first, n = w.draws[g][4:6]
    parts[first//3:first//3+n//6] = 19
assert (parts == 19).sum() == 372
assert all('dealer hands' in name for name in labels[114])
assert all(name.startswith('smoking dude/') for g in (23, 29) for name in labels[g])

def verify_packed_stream():
    """Confirm the raw route resolves to the same triangles as R20's bank file."""
    for bank in banks.values():
        lo = bank['first']
        first = int(rows[lo, 6])
        seq = packets[first:first+bank['batches']]
        src = [ix[k:k+n] + w.draws[g][6] for g, role, n, k in seq]
        pool = np.unique(np.concatenate(src))
        assert len(pool) == bank['vertices']
        at = bank['offset']
        local = rows[lo:lo+bank['poses']].copy()
        local[:, 6] -= first
        assert local.tobytes() == packed[at:at+local.nbytes]
        at += local.nbytes
        cmds = np.frombuffer(packed, '<u4', len(seq)*5, at).reshape(-1, 5)
        at += cmds.nbytes
        vb = np.frombuffer(packed, 'u1', bank['vbo'], at).reshape(-1, 16)
        np.testing.assert_array_equal(vb[:, :12], vertices[pool, :12])
        idx = np.frombuffer(packed, '<u2', bank['indices'], at+vb.nbytes)
        for (g, role, n, _), (tex, flags, actor, count, begin), triangle_ids in zip(seq, cmds, src):
            assert actor == role and count == n and tex == w.draws[g][0]
            assert bool(flags & 8) == (g == 114 and lo != 0)
            np.testing.assert_array_equal(pool[idx[begin:begin+count]], triangle_ids)


def verify_retained():
    """Every R20 packet is intact. Only additional static triangles are allowed."""
    old = P/'test/fixtures/r20'
    conf = {k:int(v) for k,v in re.findall(r'#define (\w+) (\d+)',(old/'build/route.h').read_text())}
    with (old/'intermediate/route.bin').open('rb') as f:
        before = np.fromfile(f, '<u4', conf['POSES']*8).reshape(-1,8)
        batches = np.fromfile(f, '<u4', conf['BATCHES']*4).reshape(-1,4)
        indices = np.fromfile(f, '<u2').astype('i')
    assert len(indices)==conf['INDICES']
    assert (old/'intermediate/world.bin').read_bytes()==world
    assert (old/'intermediate/textures.bin').read_bytes()==(I/'textures.bin').read_bytes()
    np.testing.assert_array_equal(rows[:,:6],before[:,:6])
    starts = np.r_[0,np.flatnonzero(np.diff(rows[:,6]))+1]
    np.testing.assert_array_equal(starts,np.r_[0,np.flatnonzero(np.diff(before[:,6]))+1])
    add = 0
    for i in starts:
        left,n = before[i,6:]
        original = {(int(g),int(a)):indices[k:k+count]+w.draws[g][6]
                    for g,a,count,k in batches[left:left+n]}
        new = {(g,a):ids for g,a,ids in stream(i)}
        assert list(original)==[key for key in new if key in original]
        for (g,actor),ids in new.items():
            if actor or i>=cfg['CAM_PAD']:
                np.testing.assert_array_equal(ids,original[g,actor])
                continue
            old_ids = original.get((g,actor),np.empty(0,'i'))
            first,m = w.draws[g][4:6]
            for source,sub in [(w.ids[first:first+m],ids),(ids,old_ids)]:
                remaining=iter(map(tuple, source.reshape(-1,3)))
                assert all(tuple(tri) in remaining for tri in sub.reshape(-1,3)), (i,g)
            add += (len(ids)-len(old_ids))//3
    verify_packed_stream()
    return dict(original_poses=len(before),original_packets=len(batches),new_packets=len(packets),
                extra_static_triangles=add)

def geometry(stage, index, hide):
    table = stage in ('TABLE', 'FOCUS')
    bath = stage in ('BATH', 'PILLS', 'EXIT')
    doors = 0 if bath else 3 if table else 1
    omit = {23, 29} if hide else set()
    if not bath:
        omit.add(114)
    # Full reference with no frustum, portal, occlusion or per-pose selection.
    # Preserve the phase's remote door state and remove the moving local door.
    ref = []
    for g, (_, _, room, door, start, n, *_) in enumerate(w.draws):
        if g in omit or (door and ((doors >> (door//2-1)) & 1) != (door & 1)):
            continue
        if (bath and g in (11, 12)) or (stage in ('CORRIDOR', 'ENTER') and g in (110, 111)):
            continue
        if table and room != 2 and not any('Cube_120_CLUB' in s for s in labels[g]):
            continue
        roles = parts[start//3:(start+n)//3]
        static = (roles == 0) if table else ((roles == 0) | ((roles >= 4) & (roles < 19)))
        if static.any():
            ref.append((g, w.ids[start:start+n].reshape(-1, 3)[static].ravel()))
    actual = [(g, ids) for g, role, ids in stream(index) if not role and g not in omit]
    return ref, actual

def render(view, groups, focal):
    rgb = np.zeros((240, 400, 3), np.uint8)
    z = np.zeros((240, 400))
    owner = np.full((240, 400), -1, 'i')
    for g, ids in groups:
        tex, flags = w.draws[g][:2]
        w.raster(rgb, z, owner, g*100000, view, ids, w.tex[tex], flags, focal,
                 w.near, w.far, traces, None)
    return rgb, z, owner

def compare(view, ref, actual, focal):
    a, za, own = render(view, ref, focal)
    b, zb, _ = render(view, actual, focal)
    bad = np.any(a != b, axis=2)
    ids, counts = np.unique(own[bad]//100000, return_counts=True)
    groups = sorted(zip(ids, counts), key=lambda p: -p[1])
    stats = dict(rgb=int(bad.sum()), depth_gap=int((za > zb+1e-5).sum()),
                 top_groups={str(k): int(v) for k, v in groups[:4]})
    return stats, za

def cameras():
    for stage, ticks in [('BATH', [0, 60, 300]), ('PILLS', [64, 126]),
                         ('EXIT', [64, 102, 200, 260]), ('CORRIDOR', [0]),
                         ('ENTER', [0, 50, 110, 187, 209, 230, 247, 276, 330])]:
        for tick in ticks:
            index = cfg['CAM_'+stage] + tick
            lens = np.append(rows[index, :6].view('<f4'), w.fov).astype('f')
            yield f'{stage}_{tick}', stage, index, lens, False
            if stage == 'CORRIDOR':
                yield 'CORRIDOR_hidden', stage, index, lens, True
    src = (B/'lenses.h').read_text()
    def lenses(name):
        text = src.split('static const Lens '+name+'[]={', 1)[1].split('};', 1)[0]
        return np.fromstring(text.replace('{', '').replace('}', '').strip().rstrip(','),
                             dtype='f', sep=',').reshape(-1, 7)
    keys = src.split('enum Socket {', 1)[1].split('}', 1)[0].split(',')
    sockets = dict(zip(keys, lenses('sockets'), strict=True))
    for key in ('HOME', 'ENEMY', 'HEALTH', 'CASE', 'TRAY', 'INSERT', 'LEFT_GRID', 'RIGHT_GRID',
                'CASH', 'YESNO', 'RIG', 'CONSOLE'):
        stage = 'TABLE' if key in ('HOME', 'ENEMY') else 'FOCUS'
        yield key, stage, cfg['CAM_'+stage], sockets['S_'+key], False
    yield 'FOCUS_ENEMY', 'FOCUS', cfg['CAM_FOCUS'], sockets['S_ENEMY'], False
    for t in (75, 174):
        yield f'WAIVER_{t}', 'TABLE', cfg['CAM_TABLE'], lenses('rig_waiver')[t], False

def inspect(name, stage, index, lens, hide, zoom=1.):
    ref, actual = geometry(stage, index, hide)
    from eye_guard import focus
    focal = 120*zoom/math.tan(float(lens[6])*math.pi/360)
    mode = 'console' if name in ('RIG','CONSOLE','INSERT') else name
    plane = focus(lens,mode) if index >= cfg['CAM_TABLE'] else 10.
    e = 1.5*plane/focal
    basis = np.empty((3, 3), 'f')
    w.app.coords(lens.ctypes.data, basis.ctypes.data)
    view = np.column_stack([(w.xyz-lens[:3]) @ basis.T, w.uv, colors])
    original_x = view[:, 0].copy()
    result = dict(stage=stage, route=index, lens=lens.tolist(), focus=plane,zoom=zoom,full_eye_offset=e,
                  triangles=[sum(ids.size for _, ids in groups)//3 for groups in (ref, actual)])
    for key, sign in [('center', 0), ('half_left', -.5), ('half_right', .5),
                      ('full_left', -1), ('full_right', 1),
                      ('left_37', -.37), ('right_37', .37), ('left_84', -.84), ('right_84', .84)]:
        # Translation along camera right and a compensating off-axis shift.
        # The projection in verify.raster is x=200+focal*x_cam/d.
        view[:, 0] = original_x + sign*e*(view[:, 2]/plane - 1)
        result[key], depth = compare(view, ref, actual, focal)
        if not sign:
            assert result[key]['rgb'] == result[key]['depth_gap'] == 0, (name, result[key])
            d = depth[depth > 0]  # Raster stores reciprocal forward distance.
            result['full_disparity_px_p01_p50_p99'] = np.percentile(3*(plane*d-1), [1, 50, 99]).round(3).tolist()
    return result


@njit(cache=True)
def missing_pixels(coords, faces, included, near, far, f, eye, focus):
    # Independent barycentric test against every static original triangle.
    # The nearest opaque surface wins. A non-selected winner cannot be
    # covered by the submitted geometry at this exact pixel and eye.
    depth = np.zeros((240,400))
    omitted = np.zeros((240,400),np.bool_)
    poly = np.empty((4,3))
    for i in range(len(faces)):
        face = faces[i]
        n = 0
        for j in range(3):
            a,b = coords[face[(j+2)%3]],coords[face[j]]
            if (a[2]>=near)!=(b[2]>=near):
                weight=(near-a[2])/(b[2]-a[2])
                for k in range(3):
                    poly[n,k] = a[k]+weight*(b[k]-a[k])
                n += 1
            if b[2]>=near:
                for k in range(3):
                    poly[n,k] = b[k]
                n += 1
        if n<3:continue
        for j in range(n):
            inv=1/poly[j,2]
            poly[j,0]=200.+f*(poly[j,0]+(1.5*eye*focus/f)*(poly[j,2]/focus-1))*inv
            poly[j,1]=120.-f*poly[j,1]*inv
            poly[j,2]=inv
        for j in range(1,n-1):
            a,b,c=poly[0],poly[j],poly[j+1]
            den=(b[1]-c[1])*(a[0]-c[0])+(c[0]-b[0])*(a[1]-c[1])
            if abs(den)<1e-7:continue
            xmin=max(0,math.ceil(min(a[0],b[0],c[0])-.5))
            xmax=min(399,math.floor(max(a[0],b[0],c[0])-.5))
            if xmax<xmin:continue
            ymin=max(0,math.ceil(min(a[1],b[1],c[1])-.5))
            ymax=min(239,math.floor(max(a[1],b[1],c[1])-.5))
            for y in range(ymin,ymax+1):
                for x in range(xmin,xmax+1):
                    da=((b[1]-c[1])*(x+.5-c[0])+(c[0]-b[0])*(y+.5-c[1]))/den
                    db=((c[1]-a[1])*(x+.5-c[0])+(a[0]-c[0])*(y+.5-c[1]))/den
                    dc=1-da-db
                    if min(da,db,dc)<0:continue
                    z=da*a[2]+db*b[2]+dc*c[2]
                    if z<depth[y,x] or z<1/far:continue
                    depth[y,x]=z
                    omitted[y,x]=not included[i]
    return omitted.sum()

@njit(cache=True,parallel=True)
def grid(xyz, positions, axes, faces, included, near, far, focals, eyes, focus, strength):
    result=np.zeros((len(positions),len(eyes)), np.int32)
    for i in numba.prange(len(positions)):
        v=np.empty_like(xyz)
        for k in range(len(xyz)):
            for j in range(3):
                v[k,j]=((xyz[k,0]-positions[i,0])*axes[i,j,0]+
                        (xyz[k,1]-positions[i,1])*axes[i,j,1]+
                        (xyz[k,2]-positions[i,2])*axes[i,j,2])
        for e in range(len(eyes)):
            result[i,e]=missing_pixels(v,faces,included,near,far,focals[i],eyes[e]*strength[i],focus[i])
    return result

def all_views():
    import lenses
    from eye_guard import focus
    numba.set_num_threads(min(numba.get_num_threads(),6))
    a,b=lenses.tableViews()
    cams=np.vstack((lenses.sample('14_a005'), lenses.sample('14_a002'), lenses.sample('14_a004'),
                    lenses.sample('14_a004')[-1:],lenses.sample('14_a003'),a,b))
    np.testing.assert_array_equal(rows[:len(cams),:6].view('<f4'),cams[:,:6])
    axes=np.empty((len(cams),3,3),'f')
    for i,c in enumerate(cams):
        w.app.coords(c.ctypes.data,axes[i].ctypes.data)
    stages=json.loads((B/'route.json').read_bytes())
    focus_list=np.array([focus(c) if i>=cfg['CAM_TABLE'] else 10. for i,c in enumerate(cams)])
    starts=np.r_[0,np.flatnonzero(np.diff(rows[:len(cams),6]))+1]
    # Match test/visibility.py's operation order at coplanar ties.
    focal=lambda cam:120/math.tan(float(cam[6])*math.pi/360)
    focals=np.array([focal(c) for c in cams])
    eyes=np.array([-1.,-.5,0.,.5,1.])
    results=np.empty((len(cams),len(eyes)),'i')
    ramp=np.empty((cfg['LEN_PILLS'],len(eyes)),'i')
    # With the optional actor removed, all surfaces behind it are tested.
    # In normal mode its two complete meshes are present in both streams.
    for first,end in zip(starts,np.r_[starts[1:],len(cams)]):
        stage=stages[first]['stage'].upper()
        source,used=geometry(stage,first,True)
        assert not any(w.draws[g][1]&1 for g,_ in source)
        faces=np.concatenate([tri for _,tri in source]).reshape(-1,3)
        actual=np.concatenate([tri for _,tri in used]).reshape(-1,3)
        retained=np.isin(faces.view('V12').ravel(),actual.view('V12').ravel())
        sl=slice(first,end)
        results[sl]=grid(w.xyz,cams[sl,:3],axes[sl],faces,retained,w.near,w.far,
                         focals[sl],eyes,focus_list[sl],np.ones(end-first))
        if stage=='PILLS':
            local=slice(first-cfg['CAM_PILLS'],end-cfg['CAM_PILLS'])
            t=np.clip((np.arange(local.start,local.stop)-42)/18.,0.,1.)
            strength=1-.55*t*t*(3-2*t)
            ramp[local]=grid(w.xyz,cams[sl,:3],axes[sl],faces,retained,w.near,w.far,
                             focals[sl],eyes,focus_list[sl],strength)
        if first in (0,989,1321,1393) or results[sl].max():
            print(stage,first,end,'miss',results[sl].sum(),results[sl].max(),flush=True)
    def summary(values):
        return dict(poses=len(values),eyes=eyes.tolist(),views=values.size,
                    missing=int(values.sum()),max_missing=int(values.max()),
                    exceptions=[dict(index=int(i),pixels=values[i].tolist())
                                for i in np.where(values.any(1))[0]])
    # A single pose can belong to multiple screens with different convergence
    # limits. Replay the explicit extra paths in director.h at 60 Hz.
    def pan(a,b):
        return lenses.pan(lenses.sockets[a],lenses.sockets[b])
    modes = {
        'console':np.vstack([pan(a,b) for a,b in [('ENEMY','RIG'),('RIG','CONSOLE'),
                      ('CONSOLE','RIG'),('RIG','INSERT'),('INSERT','HOME')]]),
        'CASE':np.vstack([pan('HOME','CASE'),pan('CASE','HOME')]),
        'CASH':np.vstack([pan('ENEMY','CASH'),lenses.sample('01_a001')])}
    reports={'top_route':summary(results),'bottle_ramp':summary(ramp)}
    for mode,seq in modes.items():
        frames=np.empty((len(seq),3,3),'f')
        for i,c in enumerate(seq):w.app.coords(c.ctypes.data,frames[i].ctypes.data)
        planes=np.array([focus(c,mode) for c in seq])
        data=grid(w.xyz,seq[:,:3],frames,faces,retained,w.near,w.far,
                  np.array([focal(c) for c in seq]),eyes,planes,np.ones(len(seq)))
        reports[mode]=summary(data)
        reports[mode]['focus_range']=[float(planes.min()),float(planes.max())]
    return reports

def main():
    retained = verify_retained()
    proof = all_views()
    print('Opaque coverage',proof,flush=True)
    views = {args[0]: inspect(*args) for args in cameras()}
    for args in cameras():
        if args[0] in ('BATH_60','EXIT_260','CORRIDOR_0','CORRIDOR_hidden','ENTER_0','HOME'):
            for zoom in (1.24,1.25):
                views[f'{args[0]}_zoom{zoom}']=inspect(*args,zoom)
    old=P/'test/fixtures/r20'
    files = [Path(__file__).resolve(), R/'test_walk.py', R/'verify.py', R/'test/visibility.py',
             B/'vis.dll', B/'banks.json', B/'lenses.h', B/'route.h', I/'route.bin', I/'textures.bin',
             I/'world.bin', R/'romfs/scenes.bin', BASE/'romfs/world.bin', BASE/'intermediate/names.json',
             R/'eye_guard.py', R/'stereo.h', R/'director.h', R/'route.py', old/'intermediate/route.bin',
             old/'build/route.h', R/'lenses.py']
    summary = {}
    for key in ('center', 'half_left', 'half_right', 'full_left', 'full_right',
                'left_37', 'right_37', 'left_84', 'right_84'):
        counts = {k:v[key]['rgb'] for k,v in views.items()}
        summary[key] = dict(views_with_delta=sum(bool(v) for v in counts.values()),
                            worst=max(counts,key=counts.get) if any(counts.values()) else None,
                            max_rgb=max(counts.values()))
    result = dict(
        resolution=[400,240],rgb_cameras=len(views),rgb_comparisons=len(views)*len(summary),
        retained=retained,opaque_coverage=proof,
        projection='Parallel eyes. Left x minus right x = slider * 3 * (focus / d - 1) px. d is camera forward distance. Entry focus 10. Desk views use stereo.h distance limits.',
        reference='R24 test_walk.py shared unpruned WLK2 triangles with R24 colors and textures. Phase masks from test/visibility.py. Excludes group 114 in approach/table. No frustum or portal rejection.',
        candidate='R24 intermediate/route.bin static lists. Verified all pose rows, vertex positions, UVs and indices against romfs/scenes.bin. Triangles per view are [reference, candidate].',
        coverage='All 2533 upper route poses use the standard focus envelope. Separate console, case and prize and the bottle ramp reports apply their screen-specific limits on the explicit pans and prize camera clip. Excludes lower LCD. Opaque coverage removes the idle actor to expose the full wall. RGB comparisons include both corridor variants, 37% and 84% slider values and selected 1.24x and 1.25x zooms.',
        metrics='Opaque coverage counts pixels whose nearest source triangle was omitted. RGB counts same-eye pre-grade differences. depth_gap counts inverse depth deficits above 1e-5. Disparity percentiles use central opaque static pixels only.',
        limitations=[
            'Static CPU tests only. Moving doors, performers, held items, desk machinery, HUD, contacts and display grading are not included.',
            'Tests discrete slider and zoom positions. Does not exhaust interrupted pans, free camera shake or time-dependent lighting.',
            'Depth ties can depend on projection rounding. During development, alternate angle evaluation at pose 1402 changed the winning source face at (216,217). Tests keep the formula in test/visibility.py.'
        ],
        sha256={f.relative_to(P.parent).as_posix(): sha256(f.read_bytes()).hexdigest() for f in files},
        summary=summary,views=views)
    OUT.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print('RGB coverage',len(views),summary)
    assert not any(row['missing'] for row in proof.values())
    assert not any(row['max_rgb'] for row in summary.values())

if __name__=='__main__':
    main()
