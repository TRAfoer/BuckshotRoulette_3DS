"""Bake local illumination from main.scn's moving car light; keep vehicle.bin intact."""
import json, math, re, struct
import numpy as np
from numba import njit
from source_data import P, N, RAW, scn
from full_geometry import load_catalog, load_surface

BUILD = P/'build'
CAR = P/'romfs/vehicle.bin'
RIG = P/'intermediate/rig/c01_p51_a001.json'
SOURCE = N/'build/full_samples/c01_p50_a001.json'
SCRIPT = RAW/'scripts/EndingManager.gd'


def read_vehicle():
    with CAR.open('rb') as f:
        tag,nt,ng,n = struct.unpack('<4s3I',f.read(16))
        assert tag==b'EXT5' and n<65536
        for _ in range(nt):
            w,h = struct.unpack('<2H',f.read(4))
            f.seek(2*w*h,1)
        groups = np.fromfile(f,'<u4',ng*3).reshape(-1,3)
        assert np.all(groups[:,0]==2) and groups[:,2].sum()==n
        vertex = np.fromfile(f,'<i2').reshape(n,8)
        origin = re.search(r'carOrigin\[3\]=\{([^}]+)',(BUILD/'extras.h').read_text())[1]
        return vertex, np.fromstring(origin,sep=',')


def light_track(origin):
    scene = scn('main')
    nodes = scene.nodes()
    lamp,anim = nodes[1478],nodes[1482]
    assert lamp['name']=='light_street' and lamp['parent']==anim['parent']==1449
    assert 'animator_streetlights.play("looping")' in SCRIPT.read_text(encoding='utf-8')
    props = lamp['props']
    library = anim['props']['libraries']['']['SubResource']
    sub = scene.internal[library]['props']['_data']['looping']['SubResource']
    track = scene.internal[sub]['props']
    assert track['loop_mode']==1 and track['tracks/0/interp']==1
    assert track['tracks/0/path']['NodePath']=='light_street:position'
    keys = track['tracks/0/keys']
    assert keys['times']['data']==[0,track['length']] and keys['transitions']['data']==[1,1]
    parent = nodes[lamp['parent']]['props']['transform']['data']
    world = np.array([v['data'] for v in keys['values']]) @ np.reshape(parent[:9],(3,3)).T + parent[9:]
    ref = json.loads(SOURCE.read_bytes())
    assert ref['target_node_paths']==[lamp['path']] and ref['source_speed_scale']==1
    duration = track['length']
    # Native loop wraps at 5.0 s. Keep the outgoing endpoint for the final
    # interpolation span and wrap on the same tick as the AnimationPlayer.
    step = 60//ref['fps']
    period = round(duration*60)
    assert step*ref['fps']==60 and period%step==0
    positions = np.linspace(world[0],world[1],period//step+1)
    native = np.array([row[0]['world_transform'][9:] for row in ref['node_frames']])
    assert np.allclose(native[:-1],positions[:-1],rtol=0,atol=2e-5)
    assert np.allclose(native[-1],world[0],rtol=0,atol=2e-5)
    assert props['shadow_enabled']
    info = dict(node=lamp['path'],clip=track['resource_name'],period=period,step=step,
                endpoints=world.tolist(),rgb=props['light_color']['data'][:3],
                energy=props['light_energy'],radius=props['light_size'],bias=props['shadow_bias'],
                range=props.get('omni_range',5.0),attenuation=props.get('omni_attenuation',1.0))
    return positions-origin,info


def geometry(vertex,origin,cameras):
    # Replay extra.py's source LOD and material order. Use full detail for
    # occluders, including the original shadow-only mesh omitted from the VBO.
    catalog = load_catalog()
    prefix = 'player vehicle parent/vehicle'
    textures,blocks,casters = {},{},[]
    eye = np.mean([c['position'] for c in cameras],axis=0)-origin
    for obj in catalog['meshes']:
        name = obj['node_path']
        if obj['container']!='res://scenes/main.tscn' or not name.startswith(prefix):
            continue
        transform = obj['world_transform']
        basis = np.reshape(transform[:9],(3,3))
        shift = transform[9:]-origin
        for i,record in enumerate(catalog['geometry'][obj['geometry_key']]['surfaces']):
            fine = load_surface(obj,i,0,catalog)
            casters.append((fine['positions']@basis.T+shift)[fine['triangles']])
            if 'shadow catcher' in name:
                continue
            lod = min(len(record['lods'])-1,1 if name==prefix else 3)
            if name.endswith(('/briefcase parent in vehicle','/briefcase hinge')):lod=0
            surface = load_surface(obj,i,lod,catalog)
            pos = surface['positions']@basis.T+shift
            normal = surface['normals']@np.linalg.inv(basis)
            normal /= np.maximum(1e-8,np.linalg.norm(normal,axis=1,keepdims=True))
            if surface['cull_mode']==2:
                normal[(normal*(eye-pos)).sum(axis=1)<0] *= -1
            tex = surface['texture']
            key = tex['image_path'] if tex else 'white'
            group = textures.setdefault(key,len(textures))
            idx = surface['triangles'].ravel()
            blocks.setdefault(group,[]).append(np.column_stack((pos,normal))[idx])
    points = np.vstack([np.vstack(group) for group in blocks.values()])
    assert np.array_equal((points[:,:3]*1024).round(),vertex[:,:3])
    return points,np.vstack(casters)


@njit(cache=False)
def owners(view,near,focal):
    """Conservative coverage of the packed car at the original camera poses."""
    depth = np.zeros((240,400))
    face = np.full((240,400),-1,np.int32)
    keep = np.zeros(len(view),np.bool_)
    for i in range(len(view)):
        triangle = view[i]
        if triangle[:,2].max()<=near:
            continue
        if triangle[:,2].min()<near:
            # Leave near-plane clipping to the GPU. Retain this entire face.
            keep[i] = True
            continue
        x,y,z = np.empty(3),np.empty(3),np.empty(3)
        for j in range(3):
            z[j] = 1/triangle[j,2]
            x[j] = 200+focal*triangle[j,0]*z[j]
            y[j] = 120-focal*triangle[j,1]*z[j]
        den = (x[0]-x[2])*(y[1]-y[2])-(x[1]-x[2])*(y[0]-y[2])
        if abs(den)<1e-8:
            continue
        left,right = max(0,int(x.min())),min(400,1+int(x.max()))
        top,bottom = max(0,int(y.min())),min(240,1+int(y.max()))
        for v in range(top,bottom):
            for u in range(left,right):
                dx,dy = u+.5-x[2],v+.5-y[2]
                a = (dx*(y[1]-y[2])-dy*(x[1]-x[2]))/den
                b = (dy*(x[0]-x[2])-dx*(y[0]-y[2]))/den
                c = 1-a-b
                if min(a,b,c)<0:
                    continue
                d = z[0]*a+z[1]*b+z[2]*c
                if d>=depth[v,u]:
                    depth[v,u] = d
                    face[v,u] = i
    for i in face.flat:
        if i>=0:
            keep[i] = True
    return keep


def receivers(vertex,origin,cameras):
    # Keep the union across the entire 60 Hz camera loop. The 5 s lamp
    # and the slower camera are independent; never bake a screen-space mask.
    xyz = vertex[:,:3]/1024.
    keep = np.zeros(len(vertex)//3,bool)
    for cam in cameras:
        axes = np.reshape(cam['basis'],(3,3))
        local = (xyz-(cam['position']-origin))@axes.T
        local[:,2] *= -1
        keep |= owners(local.reshape(-1,3,3),cam['near'],120/math.tan(math.radians(cam['fov']/2)))
    return np.flatnonzero(keep.repeat(3))


def build_tree(triangles):
    # Axis-aligned split tree for the offline shadow rays only.
    centers = triangles.mean(axis=1)
    boxes,order = [],[]
    def split(indices):
        xyz = triangles[indices]
        lo,hi = xyz.min(axis=(0,1)),xyz.max(axis=(0,1))
        j = len(boxes)
        boxes.append(None)
        first = len(order)
        if len(indices)<=8:
            order.extend(indices)
        else:
            axis = np.argmax(hi-lo)
            indices = indices[np.argsort(centers[indices,axis])]
            split(indices[:len(indices)//2])
            split(indices[len(indices)//2:])
        boxes[j] = [*lo,*hi,len(boxes),first,len(indices)]
    split(np.arange(len(triangles)))
    tris = triangles[order].copy()
    tris[:,1:] -= tris[:,:1]
    return np.array(boxes),tris


@njit(cache=False)
def blocked(boxes,tris,point,light,bias):
    ray = light-point
    start = bias/math.sqrt(np.dot(ray,ray))
    i = 0
    while i<len(boxes):
        box = boxes[i]
        low,high = start,1.
        for k in range(3):
            if abs(ray[k])<1e-10:
                if point[k]<box[k] or point[k]>box[k+3]:
                    high = -1
            else:
                a,b = (box[k]-point[k])/ray[k],(box[k+3]-point[k])/ray[k]
                low,high = max(low,min(a,b)),min(high,max(a,b))
        if low>high:
            i = int(box[6])
            continue
        i += 1
        if box[8]>8:
            continue
        for j in range(int(box[7]),int(box[7]+box[8])):
            a,e,f = tris[j,0],tris[j,1],tris[j,2]
            px,py,pz = ray[1]*f[2]-ray[2]*f[1],ray[2]*f[0]-ray[0]*f[2],ray[0]*f[1]-ray[1]*f[0]
            det = e[0]*px+e[1]*py+e[2]*pz
            if abs(det)<1e-10:
                continue
            x,y,z = point[0]-a[0],point[1]-a[1],point[2]-a[2]
            u = (x*px+y*py+z*pz)/det
            if u<0 or u>1:
                continue
            qx,qy,qz = y*e[2]-z*e[1],z*e[0]-x*e[2],x*e[1]-y*e[0]
            v = (ray[0]*qx+ray[1]*qy+ray[2]*qz)/det
            if v>=0 and u+v<=1 and start<(f[0]*qx+f[1]*qy+f[2]*qz)/det<1:
                return True
    return False


@njit(cache=False)
def visibility(boxes,tris,points,lights,power,bias):
    for i in range(len(points)):
        for j in range(len(lights)):
            if power[i,j]>0 and blocked(boxes,tris,points[i],lights[j],bias):
                power[i,j] = 0


def bake():
    vertex,origin = read_vehicle()
    cameras = json.loads(RIG.read_bytes())['camera_frames']
    lights,info = light_track(origin)
    points,casters = geometry(vertex,origin,cameras)
    indices = receivers(vertex,origin,cameras)
    unique,remap = np.unique(points[indices],axis=0,return_inverse=True)
    xyz = np.ascontiguousarray(unique[:,:3])
    tree = build_tree(casters)
    # Finite-radius emitter. Bake only the new diffuse contribution, retaining
    # the original albedo and both persistent fill lights in the base colours.
    power = np.zeros((len(xyz),len(lights)))
    open_power = np.zeros_like(power)
    for delta in ((0,0,0),(-1,0,0),(1,0,0),(0,-1,0),(0,1,0)):
        emitter = lights+info['radius']*np.array(delta)
        ray = emitter[None,:,:]-xyz[:,None,:]
        d = np.maximum(1e-6,np.linalg.norm(ray,axis=2))
        incidence = np.maximum(0,(ray*unique[:,None,3:]).sum(axis=2)/d)
        falloff = np.maximum(0,1-(d/info['range'])**4)**2 / d**info['attenuation']
        direct = incidence*falloff*(info['energy']/math.pi)
        open_power += direct
        visibility(*tree,xyz,emitter,direct,info['bias'])
        power += direct
    strengths = np.clip(np.rint(power*128/5),0,255).astype('u1')[remap.ravel()]
    hot = strengths.max(axis=1)>0
    indices = indices[hot]
    curves,mapping = np.unique(strengths[hot],axis=0,return_inverse=True)
    mapping = mapping.ravel()
    rgb = np.rint(np.array(info['rgb'])*255).astype(int)
    colors = vertex.view('u1')[:,12:15]
    assert 0<len(curves)<65536 and not np.any(curves[:,0])
    data = ['#pragma once',
            'enum {STREET_PERIOD=%d,STREET_STEP=%d,STREET_VERTS=%d};'%(info['period'],info['step'],len(vertex)),
            'static const unsigned char streetRGB[]={%d,%d,%d};'%tuple(rgb),
            'static const struct StreetVertex {unsigned short id,curve;unsigned char base[3];} streetVertices[]={']
    data.extend(' {%d,%d,{%d,%d,%d}},'%(i,q,*colors[i]) for i,q in zip(indices,mapping))
    data.append('};')
    data.append('static const unsigned char streetKeys[][%d]={'%len(curves))
    data.extend(' {'+','.join(map(str,row))+'},' for row in curves.T)
    data.append('};')
    (BUILD/'street_keys.h').write_text('\n'.join(data)+'\n',encoding='ascii')
    info.update(receivers=len(indices),curves=len(curves),triangles=len(casters),vertices=len(vertex),
                light_bytes=curves.size+8*len(indices)+3,
                blocked_fraction=1-float(power.sum()/open_power.sum()),
                peak_per_key=curves.max(axis=0).tolist())
    print('Street light:',len(indices),'receivers,',len(curves),'curves,',info['light_bytes'],'bytes,',
          round(info['blocked_fraction']*100,1),'% of energy occluded')
    return info


if __name__=='__main__':
    bake()
