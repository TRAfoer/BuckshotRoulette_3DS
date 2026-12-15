"""Verify the two BlinkerBranch populations on authenticated Old 3DS LCDs."""
import argparse
from collections import Counter
from pathlib import Path
from hashlib import sha256
import json
import math
import re
import struct
import numpy as np
from PIL import Image
from scipy.ndimage import binary_dilation
from kicks import depth

P = Path(__file__).resolve().parents[1]
B = P/'build'
S = B/'screens'
RACK = np.array([219,255,219],dtype='u1')
DECK = np.array([182,109,109],dtype='u1')


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def capture(mode, app):
    run = json.loads((S/f'{mode}.json').read_bytes())
    assert run['sha256'] == digest(app)
    assert run['process_exit'] and not run['memory_errors']
    assert run['options']['citra_is_new_3ds'] == 'Old 3DS'
    assert run['from_sd'] == (mode != 'showcase')
    assert run['video_sha256'] == digest(B/run['video'])

    def read(tick):
        with Image.open(S/f'{mode}_{tick}.png') as image:
            pixels = np.asarray(image.convert('RGB'))
        assert pixels.shape == (480,400,3)
        assert sha256(pixels.tobytes()).hexdigest() == run['screens'][str(tick)]
        return pixels[:240]

    return run, read


def projection(socket):
    # Rebuild the static room in the relevant camera. The sliding lids
    # are omitted so the red mask covers all potentially exposed fragments.
    bank = json.loads((B/'banks.json').read_text())['banks']['table']
    focus = int(re.search(r'#define CAM_FOCUS (\d+)',(B/'route.h').read_text())[1])
    red = socket=='S_HOME'
    if red:
        focus = bank['first']
    data = (P/'romfs/scenes.bin').read_bytes()
    first,n = struct.unpack_from('<II',data,bank['offset']+32*(focus-bank['first'])+24)
    off = bank['offset']+32*bank['poses']
    batches = np.frombuffer(data,'<u4',5*n,off+20*first).reshape(-1,5)
    off += 20*bank['batches']
    with (P/'intermediate/world.bin').open('rb') as f:
        scale,_,_,near,far = struct.unpack_from('<5f',f.read(40),20)
    xyz = np.ndarray((bank['vertices'],3),'<i2',data,off,strides=(16,2))*scale
    indices = np.frombuffer(data,'<u2',bank['indices'],off+bank['vbo'])
    faces = np.concatenate([indices[k:k+n] for _,flags,actor,n,k in batches
                            if actor==0 and not flags&(1|8|16|32|128)]).reshape(-1,3)
    header = (B/'blink_keys.h').read_text()
    spans = re.findall(r'\{\{\d+,(\d+)\},\{\d+,(\d+)\}\}',header)
    assert len(spans)==112
    tag = np.full(len(xyz),-1)
    for i,(start,count) in enumerate(spans):
        tag[int(start):int(start)+int(count)] = i
    t = tag[faces]
    assert np.array_equal(t[:,0],t[:,1]) and np.array_equal(t[:,0],t[:,2])
    ids = range(32) if red else range(32,112)
    leds = np.isin(t[:,0],list(ids))
    lenses = (B/'lenses.h').read_text()
    index = re.search(r'enum Socket \{([^}]*)',lenses)[1].split(',').index(socket)
    line = lenses.split('static const Lens sockets[]={')[1].strip().splitlines()[index]
    x,y,z,yaw,pitch,roll,fov = map(float,re.findall(r'[-+0-9.e]+',line))
    c,s = math.cos(yaw),math.sin(yaw)
    u,p = math.cos(pitch),math.sin(pitch)
    a,b = math.cos(roll),math.sin(roll)
    basis = np.array([[-a*s-b*c*p,b*u,a*c-b*s*p],[b*s-a*c*p,a*u,-b*c-a*s*p],[c*u,p,s*u]])
    view = (xyz-[x,y,z]) @ basis.T
    focal = 120/math.tan(math.radians(fov/2))
    background = depth(view[faces[~leds]],focal,near,far)
    lights = depth(view[faces[leds]],focal,near,far)
    labels=np.full(lights.shape,-1)
    for i in ids:
        diode=depth(view[faces[t[:,0]==i]],focal,near,far)
        labels[(diode>0)&(diode>=background)&(diode>=lights)] = i
    return labels


def cadence(times, patterns):
    # A change falls between the last LCD with one state and the first LCD with
    # its opposite. Break at camera gaps long enough to hide another change.
    ticks = np.asarray(times)
    bounds, pairs = [], []
    for part in np.split(np.arange(len(ticks)), np.flatnonzero(np.diff(ticks)>100)+1):
        for row in patterns:
            flips = part[1:][np.diff(row[part].astype(int)) != 0]
            def interval(i,j):
                return int(ticks[j-1]-ticks[i]),int(ticks[j]-ticks[i-1])
            for i,j in zip(flips,flips[1:]):
                bounds.append(interval(i,j))
            for i,j,k in zip(flips,flips[1:],flips[2:]):
                if row[i]:
                    a,b = interval(i,j)
                    c,d = interval(j,k)
                    pairs.append(max(a,c)-min(b,d))
    assert bounds, 'No complete rack pulse'
    assert all(lo <= 490 and hi >= 110 for lo,hi in bounds), 'Pulse outside 2-8 seconds'
    assert all(delta <= 12 for delta in pairs), 'High and low durations disagree'
    return dict(half_cycles=len(bounds), paired_high_low=len(pairs),
                largest_lower_bound=max(lo for lo,_ in bounds),
                smallest_upper_bound=min(hi for _,hi in bounds))


def measure(socket, clips, run, read):
    labels = projection(socket)
    mask = labels>=0
    guard = np.zeros_like(mask)
    for a,b in ((0,200),(200,400)):
        y,x = np.nonzero(mask[:,a:b])
        if len(y):
            guard[y.min()-5:y.max()+6,a+x.min()-5:a+x.max()+6] = True
    # Account for the rasterizer's single-pixel rounding at silhouette edges.
    near = binary_dilation(mask,np.ones((3,3)))
    sample = guard & ~near
    assert sample.sum() > 700
    timeline = [list(map(int,r.split())) for r in (B/'showcase.tsv').read_text().splitlines()]
    frames = {}
    # Cross-bank latency shifts the clip boundaries. Accept only LCDs with
    # exactly the same surrounding rack and wall, excluding the moving pan.
    for k in clips:
        _,start,n = timeline[k]
        for t in map(int,run['screens']):
            if start-60 <= t < start+n-15 and t not in frames:
                frames[t] = read(t)
    hashes = {t:sha256(im[sample].tobytes()).hexdigest() for t,im in frames.items()}
    most = Counter(hashes.values()).most_common(1)[0][0]
    times = sorted(t for t,h in hashes.items() if h == most)
    assert len(times) >= (90 if socket == 'S_HEALTH' else 25)
    pixels = np.stack([frames[t][guard] for t in times])
    changed = np.any(pixels!=pixels[0],axis=(0,2))
    assert not np.any(changed & ~near[guard])
    assert np.sum(changed & ~mask[guard]) <= 3
    assert np.array_equal(np.unique(pixels[:,changed].reshape(-1,3),axis=0), [[0,0,0],RACK.tolist()])
    # Group projected fragments by original light. Every pixel of a diode
    # must share its clock; adjacent diodes must exhibit different clocks.
    ids = np.unique(labels[mask])
    assert len(ids) >= (60 if socket == 'S_HEALTH' else 25)
    patterns = []
    for i in ids:
        led = pixels[:,labels[guard]==i]
        assert (led == led[:,:1]).all(), (socket,i)
        assert np.all((led==0).all(axis=2) | (led==RACK).all(axis=2))
        patterns.append(led[:,0,1]==255)
    patterns = np.array(patterns)
    distinct = len(np.unique(patterns,axis=0))
    assert distinct >= len(ids)*.75, 'Equipment lights are moving together'
    bounds = cadence(times,patterns)
    if socket == 'S_HEALTH':
        assert np.array_equal(mask[guard],changed), 'Missing or misplaced LEDs'
        assert bounds['paired_high_low'] >= 20
    lit = (pixels[:,changed,1]==255).sum(axis=1)
    assert 0 < min(lit) < max(lit) < changed.sum()
    result = dict(clips=list(clips),frames=len(times),source_lights=ids.tolist(),
                  distinct_clocks=distinct,unchanged_surround=int(sample.sum()),
                  projected_pixels=int(mask.sum()),changing_pixels=int(changed.sum()),
                  exact_pixels=int((changed & mask[guard]).sum()),pulse_bounds=bounds,
                  darkest=times[int(lit.argmin())],brightest=times[int(lit.argmax())],
                  lit_pixels=dict(zip(times,lit.tolist())))
    print(socket,len(times),'LCDs,',distinct,'patterns,',result['changing_pixels'],'changing pixels,',bounds)
    return result


def showcase():
    run,read = capture('showcase',P/'intermediate/showcase.3dsx')
    health = measure('S_HEALTH',range(38,45),run,read)
    enemy = measure('S_ENEMY',[49,52],run,read)
    seen = sorted(set(health['source_lights'])|set(enemy['source_lights']))
    return dict(app=run['sha256'],video=run['video_sha256'],record=digest(S/'showcase.json'),
                visible_green_ids=seen,S_HEALTH=health,S_ENEMY=enemy)


def normal():
    run,read = capture('normal',B/'BuckshotRoulette.3dsx')
    labels = projection('S_HOME')
    mask = labels>=0
    ticks = np.arange(1820,1980,2)
    deck = np.stack([read(int(t)) for t in ticks])
    red = (deck==DECK).all(axis=3)
    # Warm wood shares the red material's quantized color. Only test spill
    # on the mounting rails directly adjacent to the projected diodes.
    lit = red[:,mask]
    black = (deck[:,mask]==0).all(axis=2)
    # A sliding lid can cover part of the panel. Use only the exposed
    # plateau for timing; neither edge of the opening counts as a blink.
    opened = (lit|black).all(axis=1) & lit.any(axis=1)
    parts = np.split(np.arange(len(ticks)),np.flatnonzero(np.diff(opened))+1)
    window = max((p for p in parts if opened[p[0]]),key=len)
    assert len(window)>=6
    rails = binary_dilation(mask,np.ones((3,3))) & ~mask
    assert not np.any(np.diff(red[window][:,rails],axis=0))
    assert not opened[:max(window[0]-3,0)].any() and not opened[window[-1]+4:].any()
    ids = np.unique(labels[mask])
    assert len(ids)==31 and mask.sum()==73
    lamps = []
    for i in ids:
        fragments = lit[window][:,labels[mask]==i]
        assert (fragments==fragments[:,:1]).all(), i
        lamps.append(fragments[:,0])
    lamps = np.array(lamps)
    active = (lamps.any(axis=1) & ~lamps.all(axis=1))
    patterns = len(np.unique(lamps[active],axis=0))
    intervals, pairs = [], []
    for pattern in lamps:
        changes = np.flatnonzero(np.diff(pattern))+1
        flips = ticks[window][changes]
        intervals.extend(np.diff(flips).tolist())
        for i,j,k in zip(changes,changes[1:],changes[2:]):
            if pattern[i]:
                pairs.append(abs((k-j)-(j-i))*2)
    # The source uses 3-6 tick holds. Two-tick LCD sampling quantizes each
    # edge independently; compare the distributions rather than one edge.
    assert active.all() and patterns>=20
    assert len(intervals)>=60 and 4<=np.median(intervals)<=6
    assert len(pairs)>=20 and np.percentile(pairs,90)<=4
    red_stats = dict(projected_pixels=int(mask.sum()),active_ids=ids[active].tolist(),
                     distinct_patterns=patterns,half_cycle_ticks=dict(Counter(intervals)),
                     paired_high_low=len(pairs),pair_error_p90=float(np.percentile(pairs,90)),
                     lit_pixels={int(ticks[j]):int(lit[j].sum()) for j in window},
                     peak=int(ticks[window][lit[window].sum(axis=1).argmax()]),
                     dim=int(ticks[window][lit[window].sum(axis=1).argmin()]))
    print('SD deck',len(window),'LCDs,',patterns,'patterns,',len(pairs),'on/off pairs')
    # Verify the second material on the SD build independently of the QA.
    mask = projection('S_HEALTH')>=0
    frames = np.stack([read(t)[mask] for t in range(2010,2200,2)])
    stable = np.all((frames==RACK).all(axis=2) | (frames==0).all(axis=2),axis=1)
    rack = frames[stable,:,1]
    assert len(rack)>=60 and np.isin(rack,[0,255]).all()
    moving = int(np.any(rack!=rack[0],axis=0).sum())
    assert moving>=12
    print('SD rack',len(rack),'LCDs,',moving,'changing pixels')
    return dict(app=run['sha256'],video=run['video_sha256'],record=digest(S/'normal.json'),
                S_HOME=red_stats,S_HEALTH=dict(frames=len(rack),changing_pixels=moving))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--normal',action='store_true',help='also check the installed SD capture')
    args = parser.parse_args()
    report = dict(keys=digest(B/'blink_keys.h'),lenses=digest(B/'lenses.h'),
                  source_post=dict(rack=RACK.tolist(),deck=DECK.tolist()),
                  scenes=digest(P/'romfs/scenes.bin'),schedule=digest(B/'showcase.tsv'),
                  showcase=showcase())
    if args.normal:
        report['normal'] = normal()
    (B/'blink_capture.json').write_text(json.dumps(report,indent=2)+'\n')
