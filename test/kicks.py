"""Independent 400x240 depth and pose checks for the two source intro animations."""
from pathlib import Path
import base64, hashlib, json, math, re, struct, sys
import numpy as np
from numba import njit
from scipy.spatial.transform import Rotation

P = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(P))
from source_data import N, path, scn

I,B = P/'intermediate',P/'build'
width,height = 400,240
scene = scn('main')
nodes = scene.nodes()
library = nodes[374]['props']['libraries']['']['SubResource']
animations = scene.internal[library]['props']['_data']
header = (B/'kickoff.h').read_text()
inputs = [path('main'), B/'kickoff.h', B/'route.h', I/'world.bin', I/'route.bin']


def source_mesh(index):
    """Unpack the unmodified local mesh. The original surface has one XYZ per 20 bytes."""
    mesh = nodes[index]['props']['mesh']['SubResource']
    surfaces = scene.internal[mesh]['props']['_surfaces']
    assert len(surfaces)==1
    s = surfaces[0]
    assert s['format']==4119 and s['primitive']==3
    verts = base64.b64decode(s['vertex_data']['base64'])
    indices = np.frombuffer(base64.b64decode(s['index_data']['base64']),'<u2')
    assert len(verts)==20*s['vertex_count'] and len(indices)==s['index_count']
    points = np.ndarray((s['vertex_count'],3),'<f4',verts,strides=(20,4))
    assert np.allclose(np.r_[points.min(0),np.ptp(points,axis=0)],s['aabb']['data'],atol=1e-5)
    return points[indices].reshape(-1,3,3).astype(float)


def transform(values):
    return np.column_stack((np.reshape(values[:9],(3,3)),values[9:]))


def apply(points,pose):
    return points @ pose[:,:3].T + pose[:,3]


def source_poses(anim,seconds,index):
    # Independently evaluate the value tracks with SciPy's intrinsic Euler order.
    def curve(prop):
        name = nodes[index]['name']+':'+prop
        prefix = next(k[:-4] for k,v in anim.items() if k.endswith('/path') and v['NodePath']==name)
        assert anim[prefix+'enabled'] and anim[prefix+'interp']==1
        keys = anim[prefix+'keys']
        assert all(t==1 for t in keys['transitions']['data'])
        return keys['times']['data'],keys['values']
    def evaluate(prop):
        t,v = curve(prop)
        return np.stack([np.interp(seconds,t,axis) for axis in zip(*(a['data'] for a in v))],axis=1)
    initial = transform(nodes[index]['props']['transform']['data'])
    angles = evaluate('rotation')
    basis = Rotation.from_euler('YXZ',angles[:,[1,0,2]]).as_matrix()*np.linalg.norm(initial[:,:3],axis=0)
    if index==373:
        t,values = curve('visible')
        assert values==[False,True]
        first = int(np.searchsorted(seconds,t[1]))
        position = evaluate('position')
    else:
        first = 0
        position = np.broadcast_to(initial[:,3],angles.shape)
    return np.concatenate((basis,position[:,:,None]),axis=2),first,curve('rotation')[0]


def packed_poses(tag,count):
    # Decode the exported C initializers as stored float32s, including their
    # independent first/last clamps and the discrete visibility threshold.
    expression = (r'kick'+tag+r'=\{\{(\d+),(\d+),(\w+)\},\{(\d+),(\d+),(\w+)\},(\d+)\};')
    fields = re.search(expression,header).groups()
    def sequence(first,size,name):
        block = re.search(r'float '+name+r'\[\]\[12\]=\{(.*?)\};',header,re.S)[1]
        raw = np.array(re.findall(r'([-+0-9.e]+)f',block),dtype=np.float32).reshape(int(size),3,4)
        return raw[np.clip(np.arange(count)-int(first),0,len(raw)-1)].astype(float)
    return sequence(*fields[:3]),sequence(*fields[3:6]),int(fields[-1])


class Route:
    """Read the opaque static triangles actually selected for each intro pose."""
    def __init__(self):
        self.cfg = {k:int(v) for k,v in re.findall(r'#define (\w+) (\d+)',(B/'route.h').read_text())}
        world = (I/'world.bin').read_bytes()
        magic,nv,_,ng,_,scale,*_ = struct.unpack_from('<4s4I5f',world)
        assert magic==b'WLK2'
        self.groups = np.ndarray((ng,7),'<u4',world,offset=160,strides=(52,4))
        self.xyz = np.ndarray((nv,3),'<i2',world,offset=160+ng*52,strides=(16,2))*scale
        with (I/'route.bin').open('rb') as f:
            self.rows = np.fromfile(f,'<u4',8*self.cfg['POSES']).reshape(-1,8)
            self.batches = np.fromfile(f,'<u4',4*self.cfg['BATCHES']).reshape(-1,4)
            self.indices = np.fromfile(f,'<u2').astype(np.int32)
        assert len(self.indices)==self.cfg['INDICES']
        self.previous = None

    def triangles(self,stage,tick,cam):
        row = self.rows[self.cfg['CAM_'+stage]+tick]
        x,y,z = cam['euler']
        expected = [*cam['position'],-y-math.pi/2,x,z]
        assert np.allclose(row[:6].view('<f4'),expected,atol=2e-6,rtol=0)
        first,count = map(int,row[6:])
        if first!=self.previous:
            chunks = []
            for group,actor,n,k in self.batches[first:first+count]:
                _,flags,_,door,_,_,base = self.groups[group]
                # A baked copy of the active door would conceal its motion.
                assert door not in ((2,3) if stage=='EXIT' else (4,5))
                if actor==0 and not (flags&1):
                    chunks.append(self.indices[k:k+n]+int(base))
            self.geometry = self.xyz[np.concatenate(chunks)].reshape(-1,3,3)
            self.previous = first
        return self.geometry


@njit(cache=False)
def depth(view,focal,near,far):
    # Clip each triangle to the near plane, then interpolate reciprocal depth
    # at LCD pixel centres. Both sides are present in the source meshes.
    out = np.zeros((height,width))
    q = np.empty((4,3))
    for tri in view:
        count = 0
        for j in range(3):
            a,b = tri[j-1],tri[j]
            if (a[2]>=near)!=(b[2]>=near):
                ratio = (near-a[2])/(b[2]-a[2])
                for k in range(3):
                    q[count,k] = a[k]+(b[k]-a[k])*ratio
                count += 1
            if b[2]>=near:
                for k in range(3):
                    q[count,k] = b[k]
                count += 1
        if count<3:
            continue
        for j in range(count):
            q[j,2] = 1/q[j,2]
            q[j,0] = width/2+focal*q[j,0]*q[j,2]
            q[j,1] = height/2-focal*q[j,1]*q[j,2]
        for j in range(1,count-1):
            a,b,c = q[0],q[j],q[j+1]
            cross = (a[0]-c[0])*(b[1]-c[1])-(a[1]-c[1])*(b[0]-c[0])
            if abs(cross)<1e-9:
                continue
            x0 = max(0,math.ceil(min(a[0],b[0],c[0])-.5))
            x1 = min(width,math.floor(max(a[0],b[0],c[0])-.5)+1)
            y0 = max(0,math.ceil(min(a[1],b[1],c[1])-.5))
            y1 = min(height,math.floor(max(a[1],b[1],c[1])-.5)+1)
            for y in range(y0,y1):
                dy = y+.5-c[1]
                for x in range(x0,x1):
                    dx = x+.5-c[0]
                    u = (dx*(b[1]-c[1])-dy*(b[0]-c[0]))/cross
                    v = (dy*(a[0]-c[0])-dx*(a[1]-c[1]))/cross
                    w = 1-u-v
                    if min(u,v,w)>=0:
                        z = a[2]*u+b[2]*v+c[2]*w
                        if z>=1/far and z>out[y,x]:
                            out[y,x] = z
    return out


def project(cam,points):
    axes = np.reshape(cam['basis'],(3,3))
    view = (points-cam['position']) @ axes.T
    view[:,:,2] *= -1
    focal = height/2 / math.tan(math.radians(cam['fov']/2))
    return depth(view,focal,cam['near'],cam['far'])


def describe(mask,depth_map,back):
    y,x = np.nonzero(mask)
    projected = int(np.count_nonzero(depth_map))
    wall = int(np.sum((depth_map>0)&(back>depth_map)))
    box = [int(x.min()),int(y.min()),int(x.max()+1),int(y.max()+1)] if len(x) else None
    return dict(projected=projected,hidden_by_scene=wall,hidden_by_other=projected-wall-len(x),
                visible=len(x),box=box)


def analyse(route,tag,stage,source,door_idx):
    rig = I/'rig'/('c01_p14_a'+source+'.json')
    raw = N/'build/full_samples'/rig.name
    inputs.extend([rig,raw])
    camera,ref = json.loads(rig.read_bytes()),json.loads(raw.read_bytes())
    assert camera['clip']==ref['clip'] and camera['fps']==60 and ref['fps']==12
    anim = scene.internal[animations[ref['clip']]['SubResource']]['props']
    count = route.cfg['LEN_'+stage]
    assert count==len(camera['camera_frames'])==camera['frame_count']
    seconds = np.minimum(np.arange(count)/60,anim['length'])
    assert np.allclose(camera['times_seconds'],seconds,atol=1e-7,rtol=0)
    door,_,times = source_poses(anim,seconds,door_idx)
    leg,visible,_ = source_poses(anim,seconds,373)
    door_c,leg_c,show = packed_poses(tag,count)
    assert show==visible and nodes[door_idx+1]['parent']==door_idx
    difference = max(float(np.max(abs(door_c-door))),float(np.max(abs(leg_c-leg))))
    assert difference<2e-5,(stage,difference)
    assert len(ref['mesh_frames'])==len(ref['camera_frames'])==ref['frame_count']
    child = transform(nodes[door_idx+1]['props']['transform']['data'])
    parts = np.vstack((source_mesh(door_idx),apply(source_mesh(door_idx+1),child)))
    foot = source_mesh(373)
    reference_error = camera_error = 0.
    for i,t in enumerate(ref['times_seconds']):
        k = round(t*60)
        a,b = ref['camera_frames'][i],camera['camera_frames'][k]
        for field in ('position','basis'):
            camera_error = max(camera_error,float(np.max(abs(np.array(a[field])-b[field]))))
        for idx,pose in ((door_idx,door[k]),(door_idx+1,door[k]@np.vstack([child,[0,0,0,1]])),(373,leg[k])):
            slot = ref['mesh_paths'].index(nodes[idx]['path'])
            mesh = ref['mesh_frames'][i][slot]
            assert mesh['visible']==(idx!=373 or k>=visible)
            reference_error = max(reference_error,float(np.max(abs(transform(mesh['world_transform'])-pose))))
    assert camera_error<5e-4 and reference_error<2e-5,(camera_error,reference_error)

    def sweep(a):
        yaw = np.unwrap(np.arctan2(a[:,0,2],a[:,2,2]))
        return np.rad2deg(yaw-yaw[0])
    angle = sweep(door)
    assert np.max(abs(angle-sweep(door_c)))<1e-4
    start,stop = [round(t*60,4) for t in times]
    changing = np.flatnonzero(np.diff(angle)>1e-4)+1
    assert list(changing)==list(range(math.floor(start)+1,math.ceil(stop)+1))
    first,last = int(changing[0]),int(changing[-1])
    info = []
    for tick,cam in enumerate(camera['camera_frames']):
        geo = route.triangles(stage,tick,cam)
        panel = project(cam,apply(parts,door[tick]))
        shoe = project(cam,apply(foot,leg[tick])) if tick>=visible else np.zeros_like(panel)
        if not panel.any() and not shoe.any():
            continue
        back = project(cam,geo)
        panel_mask = (panel>0)&(panel>=back)&(panel>shoe)
        shoe_mask = (shoe>0)&(shoe>=back)&(shoe>=panel)
        info.append(dict(tick=tick,angle_deg=round(float(angle[tick]),5),
                         door=describe(panel_mask,panel,back),leg=describe(shoe_mask,shoe,back)))
    ranges = {}
    for key in ('door','leg'):
        occupied = [f['tick'] for f in info if f[key]['visible']>=64]
        ranges[key] = [min(occupied),max(occupied)]
    targets = {visible-1,visible,first-1,last,last+3,ranges['leg'][1],ranges['door'][1],
               max(info,key=lambda f:f['leg']['visible'])['tick'],*map(int,changing)}
    selected = [f for f in info if f['tick'] in targets]
    swing = [f for f in selected if first<=f['tick']<=last and f['door']['visible']>=64]
    assert len(swing)>=3 and max(f['leg']['visible'] for f in swing)>64
    print(stage, 'swing',start,stop,'degrees',round(float(angle[-1]),3),'visible',ranges)
    print('tick, degrees, door px, leg px',[(f['tick'],round(f['angle_deg'],2),f['door']['visible'],f['leg']['visible']) for f in selected])
    return dict(clip=ref['clip'],frames=count,full_samples=ref['frame_count'],first_leg_key=visible,
                header_max_error=difference,reference_max_error=reference_error,camera_max_error=camera_error,
                angle_deg=round(float(angle[-1]),6),duration_ticks=round(stop-start,4),
                rotation_ticks=[start,stop],visible_64px=ranges,selected=selected)


if __name__=='__main__':
    route = Route()
    report = dict(projection=[width,height],fps=60,
                  method='Source meshes and camera. Opaque static route and reciprocal-depth masks. No zoom or shake.',
                  bath=analyse(route,'Bath','EXIT','004',368),
                  back=analyse(route,'Back','ENTER','003',362))
    report['inputs'] = {p.relative_to(P.parent).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()
                        for p in inputs}
    (B/'kicks.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
