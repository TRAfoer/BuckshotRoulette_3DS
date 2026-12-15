"""Conservatively retain triangles for the whole top LCD horizontal eye sweep."""
import json
import math
import re
from pathlib import Path
import numpy as np
from numba import njit, prange, set_num_threads, get_num_threads
import lenses
import test_walk as w

P = Path(__file__).resolve().parent
B = P/'build'
I = P/'intermediate'

@njit(cache=True)
def sweep(coords, active, triangles, original, occluders, focal, near, levels, convergence, strength=1.):
    # All horizontal eyes share a scanline. Each intersection moves by
    # slider * 1.5 * (1 - 10/d) pixels. The reciprocal depth is linear.
    floor = np.zeros((240, levels*2+1, 400))
    winner = np.full((240, levels*2+1, 400), -1, np.int32)
    poly = np.empty((4, 3))
    selected = np.zeros(len(original), np.bool_)
    span = strength
    for g in active:
        if not occluders[g]:continue
        tri = triangles[g]
        n = 0
        for i in range(3):
            a, b = coords[tri[(i+2)%3]], coords[tri[i]]
            if (a[2] < near) != (b[2] < near):
                t = (near-a[2])/(b[2]-a[2])
                for j in range(3):
                    poly[n,j] = a[j]+t*(b[j]-a[j])
                n += 1
            if b[2] >= near:
                for j in range(3):
                    poly[n,j] = b[j]
                n += 1
        if n < 3:
            continue
        min_y, max_y, min_x, max_x = 240., -1., 400., -1.
        for i in range(n):
            inv = 1./poly[i,2]
            x = 199.5+poly[i,0]*focal*inv
            y = 119.5-poly[i,1]*focal*inv
            poly[i,0] = x
            poly[i,1] = y
            poly[i,2] = inv
            swing = 1.5*abs(convergence*inv-1)*span
            min_y, max_y = min(min_y, y), max(max_y, y)
            min_x, max_x = min(min_x, x-swing), max(max_x, x+swing)
        if max_x < 0 or min_x > 399 or max_y < 0 or min_y > 239:
            continue
        for y in range(max(0, math.ceil(min_y)), min(239, math.floor(max_y))+1):
            left, right = 1e30, -1e30
            for i in range(n):
                a, b = poly[i], poly[(i+1)%n]
                if y < min(a[1], b[1]) or y > max(a[1], b[1]) or a[1] == b[1]:
                    continue
                k = (y-a[1])/(b[1]-a[1])
                x = a[0]+k*(b[0]-a[0])
                z = a[2]+k*(b[2]-a[2])
                if x < left:
                    left, zl = x, z
                if x > right:
                    right, zr = x, z
            if right < left:
                continue
            dl,dr = span*(1.5-1.5*convergence*zl)/levels, span*(1.5-1.5*convergence*zr)/levels
            for k in range(-levels,levels+1):
                a,b = left+k*dl,right+k*dr
                if a == b:continue
                lo=max(0, math.ceil(min(a,b)-1e-8))
                hi=min(399, math.floor(max(a,b)+1e-8))
                delta=(zr-zl)/(b-a)
                for x in range(lo,hi+1):
                    z=zl+(x-a)*delta
                    if z >= floor[y,k+levels,x]:
                        floor[y,k+levels,x]=z
                        winner[y,k+levels,x]=g
    for g in winner.ravel():
        if g>=0 and not original[g]:
            selected[g]=True
    return selected

@njit(cache=True, parallel=True)
def multi(xyz, origins, frames, params, active, tris, original, occluders, near):
    masks = np.empty((len(origins),len(tris)),np.bool_)
    for i in prange(len(origins)):
        coords = np.empty_like(xyz)
        for v in range(len(coords)):
            for k in range(3):
                val = 0.
                for h in range(3):
                    val += (xyz[v,h]-origins[i,h])*frames[i,k,h]
                coords[v,k] = val
        masks[i] = sweep(coords, active, tris, original, occluders, params[i,0],
                         near, int(params[i,1]), params[i,2])
    return masks

def focus(cam, mode=None):
    """Mirror the top camera's focus envelope for the selected close-ups."""
    distance = 10.
    for key, value in re.findall(r'stereoNear\(focus,eye,S_(\w+),([.\d]+)f\)', (P/'stereo.h').read_text()):
        if key in ('RIG','CONSOLE','INSERT') and mode!='console':continue
        if key in ('CASE','CASH') and mode!=key:continue
        delta = cam[:3]-lenses.sockets[key][:3]
        distance = min(distance,float(value)+float(np.linalg.norm(delta)))
    return distance

def samples(cams,lo,hi,cfg):
    jobs = []
    def add(cam,levels,zoom=1.,distance=10.):
        jobs.append((cam,120*zoom/math.tan(float(cam[6])*math.pi/360),levels,distance))
    for i in range(lo,hi):
        if i<cfg['CAM_TABLE']:
            add(cams[i], 8)
        else:
            add(cams[i], 4)
            d = focus(cams[i])
            if d<10:add(cams[i],4,distance=d)
    # The door hand-offs have separate batches even where the poses match.
    for i in (0,60,300, cfg['CAM_EXIT']-1, cfg['CAM_CORRIDOR']-1,
              cfg['CAM_CORRIDOR'], cfg['CAM_ENTER'],cfg['CAM_TABLE']-1):
        if not lo<=i<hi:continue
        for t in range(26):
            x = t/25
            add(cams[i], 12 if t in (0,25) else 4, 1+.24*x*x*(3-2*x))
        add(cams[i], 12, 1.25)
        for level in (17,23,31,39):
            add(cams[i],level)
    if lo in (cfg['CAM_TABLE'],cfg['CAM_FOCUS']):
        for key,cam in lenses.sockets.items():
            if key in ('PAD','DONOR'):continue
            if lo==cfg['CAM_TABLE'] and key not in ('HOME','ENEMY'):continue
            mode = 'console' if key in ('CONSOLE','RIG','INSERT') else key
            for zoom in (1.,1.24,1.25):
                add(cam,12,zoom,focus(cam,mode))
    if lo==cfg['CAM_FOCUS']:
        # Unlike the ordinary lens set, the console, case, and prize use
        # different convergence limits for the same spatial positions.
        def pan(a,b):
            return lenses.pan(lenses.sockets[a],lenses.sockets[b])
        for mode, paths in (
            ('console', [('ENEMY','RIG'),('RIG','CONSOLE'),('CONSOLE','RIG'),
                         ('RIG','INSERT'),('INSERT','HOME')]),
            ('CASE', [('HOME','CASE'),('CASE','HOME')]), ('CASH',[('ENEMY','CASH')])):
            for a,b in paths:
                for cam in pan(a,b):add(cam,4,distance=focus(cam,mode))
        for cam in lenses.sample('01_a001'):add(cam,4,distance=focus(cam,'CASH'))
    return jobs

def bottle_sweep(cams,lo,hi,cfg,active,tris,original,occluders):
    # stereoStrength() changes the eye spacing as the camera approaches
    # the bottle. Keep the standard set plus the entire 60 Hz ramp.
    out=np.zeros(len(original),bool)
    if lo<cfg['CAM_PILLS'] or lo>=cfg['CAM_EXIT']:return out
    basis=np.empty((3,3),'f')
    for i in range(lo,hi):
        tick=i-cfg['CAM_PILLS']
        if tick<=42:continue
        t=min(1.,(tick-42)/18.)
        strength=1-.55*t*t*(3-2*t)
        camera=cams[i]
        w.app.coords(camera.ctypes.data,basis.ctypes.data)
        xyz=(w.xyz-camera[:3])@basis.T
        focal=120/math.tan(float(camera[6])*math.pi/360)
        for levels,gain in ((8,1.),(3,1.),(1,.37),(1,.84)):
            out |= sweep(xyz,active,tris,original,occluders,focal,w.near,levels,10.,strength*gain)
    return out

def source():
    cfg = {k:int(v) for k,v in re.findall(r'#define (\w+) (\d+)', (B/'route.h').read_text())}
    with (I/'route.bin').open('rb') as f:
        rows = np.fromfile(f, '<u4', cfg['POSES']*8).reshape(-1,8)
        packets = np.fromfile(f, '<u4', cfg['BATCHES']*4).reshape(-1,4)
        ix = np.fromfile(f, '<u2').astype('i')
    assert len(ix) == cfg['INDICES']
    small, broad = lenses.tableViews()
    cams = np.vstack([lenses.sample('14_a005'), lenses.sample('14_a002'), lenses.sample('14_a004'),
                      lenses.sample('14_a004')[-1:], lenses.sample('14_a003'), small, broad])
    np.testing.assert_array_equal(rows[:len(cams),:6].view('<f4'), cams[:,:6])
    return cfg, rows, packets, ix, cams

def derive(rows, packets, ix, cfg):
    # Match the independent original visibility checker. The complete moving
    # groups are retained unchanged, and cannot serve as occlusion bounds.
    parts = np.zeros(w.ni//3, 'u1')
    first, count = rows[cfg['CAM_TABLE'],6:]
    for g, role, n, start in packets[first:first+count]:
        if not role:
            continue
        pos, total, base = w.draws[g][4:7]
        dyn = set(map(tuple, (ix[start:start+n]+base).reshape(-1,3)))
        tris = w.ids[pos:pos+total].reshape(-1,3)
        parts[pos//3:(pos+total)//3][[tuple(t) in dyn for t in tris]] = role
    for g in (4,13,16):
        pos, n = w.draws[g][4:6]
        parts[pos//3:pos//3+n//6] = 19
    assert (parts == 19).sum() == 372
    return parts

def generate():
    cfg, rows, packets, ix, cams = source()
    parts = derive(rows, packets, ix, cfg)
    tris = w.ids.reshape(-1,3)
    labels = json.loads((P/'support/walk/intermediate/names.json').read_bytes())
    occluders = np.zeros(len(tris), bool)
    group = np.zeros(len(tris), 'i')
    for g, (_,flags,room,door,k,n,*_) in enumerate(w.draws):
        sl = slice(k//3,(k+n)//3)
        group[sl] = g
        occluders[sl] = not (flags & 1 or g in (23,29,114))
    def mark(i):
        stage = 'bath' if i < cfg['CAM_CORRIDOR'] else 'approach' if i < cfg['CAM_TABLE'] else 'table'
        doors = {'bath':0, 'approach':1, 'table':3}[stage]
        valid = np.ones(len(w.draws), bool)
        for g, (_,flags,room,door,*_) in enumerate(w.draws):
            if door and ((doors >> (door//2-1)) & 1) != (door & 1):
                valid[g] = False
            if stage == 'bath' and g in (11,12) or stage == 'approach' and g in (110,111):
                valid[g] = False
            if stage == 'table' and room != 2 and not any('Cube_120_CLUB' in s for s in labels[g]):
                valid[g] = False
        fixed = (parts == 0) if stage == 'table' else (parts == 0) | ((parts >= 4) & (parts < 19))
        return np.flatnonzero(valid[group] & fixed)
    keep = {}
    # Share coincident positions across UV seams but keep the active role
    # masks. Cover one extra triangle ring around each exposed edge.
    weld=np.unique(w.vertex[:,:3],axis=0,return_inverse=True)[1]
    _,pair = np.unique(np.sort(weld[tris],axis=1),axis=0,return_inverse=True)
    set_num_threads(min(get_num_threads(),6))
    starts = np.r_[0, np.flatnonzero(np.diff(rows[:,6]))+1]
    for lo,hi in zip(starts, np.r_[starts[1:],len(rows)]):
        if lo >= cfg['CAM_PAD']:
            continue
        first,count = rows[lo,6:]
        active = mark(lo)
        original = np.zeros(len(tris), bool)
        for g,role,n,k in packets[first:first+count]:
            if role:
                continue
            pos, total, base = w.draws[g][4:7]
            batch = (ix[k:k+n]+base).reshape(-1,3)
            lookup = set(map(tuple, batch))
            full = tris[pos//3:(pos+total)//3]
            original[pos//3:(pos+total)//3] = [tuple(t) in lookup for t in full]
        result = np.zeros_like(original)
        jobs=samples(cams,lo,hi,cfg)
        frames=np.empty((len(jobs),3,3),'f')
        for i,(cam,*_) in enumerate(jobs):
            w.app.coords(cam.ctypes.data,frames[i].ctypes.data)
        positions=np.array([cam[:3] for cam,*_ in jobs])
        params=np.array([p for _,*p in jobs],float)
        result=multi(w.xyz,positions,frames,params,active,tris,original,occluders,w.near).any(0)
        result |= bottle_sweep(cams,lo,hi,cfg,active,tris,original,occluders)
        touched=np.zeros(w.nv,bool)
        touched[weld[tris[result]]]=True
        eligible=active[occluders[active]]
        adjacent=touched[weld[tris[eligible]]].sum(axis=1)
        # Keep edge neighbours without flooding meshes that only meet at
        # a single vertex.
        result[eligible[adjacent >= 2]]=True
        if lo==cfg['CAM_FOCUS']:
            # At the far wall, two coplanar overlapping faces can exchange
            # depth order in the final bit. Include their outer vertex ring.
            far=eligible[(group[eligible]==26) & (adjacent>=1)]
            result[far]=True
        # The bright lamp boxes use split normals at every edge. Retain
        # complete neighbouring facets rather than a single sub-pixel face.
        lamps=eligible[group[eligible]==30]
        touched[weld[tris[original & (group==30)]]]=True
        result[lamps[touched[weld[tris[lamps]]].any(axis=1)]]=True
        # Coincident front/back faces can exchange depth order due to a
        # rounding error. They have distinct colours and must stay together.
        shared=np.zeros(len(tris),bool)
        shared[pair[original | result]]=True
        result[eligible[shared[pair[eligible]]]]=True
        result &= ~original
        print('sweep',lo,hi,'old',original.sum(),'add',result.sum(),
              'groups',len(np.unique(group[result])),flush=True)
        keep[int(first)] = original | result
    # Deduplicate similar neighbours before banks.py interns complete index
    # packets. Only merge existing groups, never introduce a new draw call.
    for begin,end in [('CAM_BATH','CAM_CORRIDOR'),('CAM_CORRIDOR','CAM_TABLE')]:
        keys=[int(rows[i,6]) for i in starts if cfg[begin] <= i < cfg[end]]
        for _,_,_,_,pos,n,*_ in w.draws:
            sl=slice(pos//3,(pos+n)//3)
            chunk=[]
            def flush():
                if len(chunk)>1:
                    for k in chunk:keep[k][sl]=common
            for k in keys:
                group_mask=keep[k][sl]
                count=group_mask.sum()
                if chunk:
                    joint=common | group_mask
                    if not count or joint.sum()>min(minimum,count)*1.067+1:
                        flush()
                        chunk=[]
                if count:
                    minimum=min(minimum,count) if chunk else count
                    common=joint if chunk else group_mask
                    chunk.append(k)
            flush()
    return keep


def update(keep):
    """Preserve indices for each actor and re-emit static faces in source order."""
    cfg,rows,packets,ix,cams = source()
    details = json.loads((B/'route.json').read_bytes())
    starts = np.r_[0, np.flatnonzero(np.diff(rows[:,6]))+1]
    stream, draws = bytearray(), []
    for lo,hi in zip(starts, np.r_[starts[1:],len(rows)]):
        first,count = map(int, rows[lo,6:])
        old = packets[first:first+count]
        groups = {(int(g),int(a)):ix[k:k+n] for g,a,n,k in old}
        if first in keep:
            for g,(_,_,_,_,pos,n,base,*_) in enumerate(w.draws):
                flags = keep[first][pos//3:(pos+n)//3]
                if not flags.any():
                    assert (g,0) not in groups
                    continue
                indices = w.ids[pos:pos+n].reshape(-1,3)[flags].ravel()-base
                groups[g,0] = indices
        start = len(draws)
        per_room = {}
        for (g,a),arr in sorted(groups.items()):
            assert arr.min()>=0 and arr.max()<65536 and arr.size<=65535
            if len(stream)%4:stream.extend(bytes(2))
            draws.append((g,a,arr.size,len(stream)//2))
            stream.extend(arr.astype('<u2').tobytes())
            room=w.draws[g][2]
            per_room[room]=per_room.get(room,0)+arr.size//3
        rows[lo:hi,6:] = [start, len(draws)-start]
        for i in range(lo,hi):
            details[i].update(submitted=sum(per_room.values()),by_room=per_room,calls=len(draws)-start)
    header=(B/'route.h').read_text().split('#define BATCHES')[0]
    (B/'route.h').write_text(header+f'#define BATCHES {len(draws)}\n#define INDICES {len(stream)//2}\n')
    (B/'route.json').write_text(json.dumps(details,indent=1))
    (I/'route.bin').write_bytes(rows.tobytes()+np.asarray(draws,'<u4').tobytes()+stream)

if __name__ == '__main__':
    update(generate())
