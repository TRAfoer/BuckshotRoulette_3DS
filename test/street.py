"""Check the car's lighting curve, CPU colour updates, and graded visible pixels."""
from pathlib import Path
import hashlib, json, math, re, struct, sys
import numpy as np
from numba import njit

P = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(P))
from street import CAR, BUILD, RIG, SOURCE, SCRIPT, light_track, read_vehicle
from source_data import path
from verify import raster

# Use the same independent software rasterizer as the routed world checks.
draw_triangles = njit(cache=False)(raster.py_func)


def material_stream():
    images = []
    with CAR.open('rb') as f:
        signature,count,batches,size = struct.unpack('<4s3I',f.read(16))
        assert signature==b'EXT5'
        for _ in range(count):
            w,h = struct.unpack('<HH',f.read(4))
            y,x = np.indices((h,w))
            index = ((y//8)*(w//8)+x//8)*64
            for bit in range(3):
                index += (((x>>bit)&1)+2*((y>>bit)&1))<<(2*bit)
            z = np.fromfile(f,'<u2',w*h)[index]
            assert np.all(z&1)
            pixels = [((z>>bit)&31)*255//31 for bit in (11,6,1)]
            images.append(np.stack([*pixels,np.full_like(z,255)],axis=2).astype('u1'))
        groups = np.fromfile(f,'<u4',batches*3).reshape(-1,3)
        assert groups[:,2].sum()==size
    return groups,images


vertex,origin = read_vehicle()
groups,textures = material_stream()
raw = vertex.view('u1')[:,12:16].astype(int)
header = BUILD/'street_keys.h'
text = header.read_text()
period,step,size = map(int,re.search(r'STREET_PERIOD=(\d+),STREET_STEP=(\d+),STREET_VERTS=(\d+)',text).groups())
tint = np.array(re.search(r'streetRGB\[\]=\{(\d+),(\d+),(\d+)\}',text).groups(),int)
receivers = np.array(re.findall(r'\{(\d+),(\d+),\{(\d+),(\d+),(\d+)\}\}',text),int)
ids,curves = receivers[:,:2].T
keys = np.array([np.fromstring(line,sep=',',dtype=int)
                 for line in re.findall(r'\{([\d,]+)\}',text.split('streetKeys[]')[1])])
lights,source = light_track(origin)
assert (period,step,size)==(source['period'],source['step'],len(vertex))
assert np.array_equal(np.rint(np.array(source['rgb'])*255),tint)
assert len(keys)==len(lights) and keys.min()==0 and keys.max()<=255
assert (np.diff(ids)>0).all() and np.array_equal(receivers[:,2:],raw[ids,:3])
assert curves.min()==0 and curves.max()+1==keys.shape[1]
assert np.all(keys[0]==0) and len(ids)<len(vertex)//2
assert source['period']==300 and source['energy']==np.float32(4.115)
# A point outside the moving OmniLight radius cannot receive the direct light.
position = vertex[ids,:3]/1024.
for light,key in zip(lights,keys):
    outside = np.linalg.norm(position-light,axis=1)>source['range']+source['radius']+.002
    assert np.all(key[curves[outside]]==0)


def illuminated(t):
    k,f = divmod(t%period,step)
    power = ((keys[k]*(step-f)+keys[k+1]*f+step//2)//step)[curves,None]
    color = raw.copy()
    base = color[ids,:3]
    color[ids,:3] = np.minimum(255,base+((base*tint*power+16384)>>15))
    return color


def rendering(camera,color):
    xyz = vertex[:,:3]/1024.+origin
    frame = (xyz-camera['position'])@np.reshape(camera['basis'],(3,3)).T
    frame[:,2] *= -1
    data = np.column_stack((frame,vertex[:,4:6]/2048.,color/127.5))
    image = np.zeros((240,400,3),'u1')
    depth = np.zeros((240,400),float)
    owner = np.full((240,400),-1,np.int32)
    assert 'cam.cam.fov = 60' in SCRIPT.read_text(encoding='utf8')
    focal = 120/math.tan(math.radians(60/2))
    start = 0
    for _,texture,n in groups.astype(int):
        draw_triangles(image,depth,owner,start//3,data,np.arange(start,start+n,dtype='i'),
                       textures[texture],0,focal,camera['near'],camera['far'],
                       np.array([255,255,255,0,0,0],'u1'),None)
        start += n
    return np.floor(image.astype(float)*7/255).astype(int)


assert np.array_equal(illuminated(0),raw)
for t in range(period):
    assert np.array_equal(illuminated(t),illuminated(t+period))
    assert np.all(illuminated(t)>=raw)
camera = json.loads(RIG.read_bytes())['camera_frames']
samples = []
for tick in (0,45,75,100,125,150,175,200,225,250,275,299,300):
    # Compare the two lighting states at exactly the same authored camera pose.
    reference = rendering(camera[tick],raw)
    lit = rendering(camera[tick],illuminated(tick))
    delta = lit-reference
    assert delta.min()>=0
    changed = np.any(delta,axis=2)
    count = int(changed.sum())
    centroid = [round(float(c.mean()),1) for c in np.nonzero(changed)[::-1]] if count else None
    samples.append(dict(tick=tick,changed=count,centre=centroid,
                        channel_steps=delta.sum(axis=(0,1)).tolist()))
    print('street',tick,'lit pixels',count,'centre',centroid)
assert samples[0]['changed']==samples[-1]['changed']==0
assert 500<max(row['changed'] for row in samples)<400*240//2
assert sum(row['channel_steps'][0] for row in samples)>sum(row['channel_steps'][2] for row in samples)
# The light moves along world +X. Roof and window occlusion change which
# surfaces are reached, so screen-space centroids need not move monotonically.
assert np.all(np.diff(lights[:,0])>0)
moving = [row for row in samples if row['changed']>500]
assert np.ptp([row['centre'][0] for row in moving])>50
report = dict(source=source,vertices=len(vertex),receivers=len(ids),curves=keys.shape[1],
              bytes=keys.size+len(ids)*8+3,projected=samples,
              inputs={p.relative_to(P.parent).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()
                      for p in [path('main'),SOURCE,RIG,SCRIPT,CAR,header,P/'street.h',P/'extra.h']})
(BUILD/'street.json').write_text(json.dumps(report,indent=2)+'\n')
