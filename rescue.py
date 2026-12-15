"""Bake the floor-view bathroom, actor skin and rigid attachments from main.scn."""
import json
import os
import struct
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.sparse import csr_matrix

from rescue_reference import P, N, WORK, SAMPLE, digest, reference
from source_data import scn
from full_geometry import find_mesh, load_surface

os.environ['NUMBA_CACHE_DIR']=str(WORK/'numba')
from verify import raster

ROOM_NODES=[368,369,1267,*range(1408,1418),1421,1422,1423,1424,1441]
CAMERA_SCALE=120/np.tan(np.deg2rad(65.5/2))
UV=8192
ROOM_W=131072
ART_SCALE=1024
FILE=P/'romfs/rescue.bin'
HEADER=P/'build/rescue_keys.h'
REPORT=P/'build/rescue.json'

def mx(d):
    d=np.asarray(d)
    m=np.zeros((*d.shape[:-1],4,4))
    m[...,:3,:3]=d[...,:9].reshape(*d.shape[:-1],3,3)
    m[...,:3,3]=d[...,9:]
    m[...,3,3]=1
    return m

def positions(a):
    return np.column_stack((a['positions'],np.ones(len(a['positions']))))

def room_mesh(nodes,view,selection=ROOM_NODES):
    triangles=[]
    for i in selection:
        mesh=find_mesh('res://scenes/main.tscn',nodes[i]['path'])
        world=mx(mesh['world_transform'])
        for k in range(len(mesh['surfaces'])):
            a=load_surface(mesh,k,0)
            xyz=positions(a)@(view@world).T
            triangles.append(xyz[a['triangles'],:3])
    return np.concatenate(triangles)

def clip_room(triangles):
    # Keep real projected geometry well beyond the shake and stereo envelope.
    planes=np.array([[1,0,-1.30],[-1,0,-1.30],[0,1,-.72],[0,-1,-.72]])
    d=triangles@planes.T
    valid=(d.max(axis=1)>=0).all(axis=1)
    complete=(d.min(axis=1)>=0).all(axis=1)
    out=list(triangles[complete])
    for triangle in triangles[valid & ~complete]:
        poly=triangle
        for plane in planes:
            clipped=[]
            for k,b in enumerate(poly):
                a=poly[k-1]
                x,y=a@plane,b@plane
                if (x>=0)!=(y>=0):clipped.append(a+(b-a)*(x/(x-y)))
                if y>=0:clipped.append(b)
            poly=clipped
        for k in range(2,len(poly)):out.append([poly[0],poly[k-1],poly[k]])
    return np.asarray(out)

def image():
    return (np.full((240,400,3),[8,5,6],np.uint8),
            np.zeros((240,400),float),np.full((240,400),-1,np.int32))

def render(frame,points,uv,colors,indices,texture,tev,group=0,trace=None,
           focus=0,offset=0,shift=(0,0),scale=CAMERA_SCALE,clamp=False):
    # PICA uses off-axis parallel cameras. Shift the homogeneous XY
    # coordinates before the existing centre-eye CPU rasterizer divides by z.
    p=points*[1,1,-1]
    p[:,0]+=((focus-p[:,2])*offset+shift[0]*p[:,2])*200/scale
    p[:,1]+=shift[1]*120*p[:,2]/scale
    vertices=np.column_stack((p,uv,colors/255,np.ones(len(p))))
    raster(*frame,group,vertices,indices.ravel().astype('i'),texture,int(clamp)*2,
           float(scale),.05,4000.,np.asarray(tev,'u1'),trace)

def visible_room(triangles):
    # Conservative union over enlarged frusta. The lightmap keeps surrounding
    # wall texels beyond the LCD, including the edges exposed by camera shake.
    q=clip_room(triangles)
    assert (-q[:,:,2]).min()>4
    xyz=q.reshape(-1,3)
    visible=np.zeros(len(q),bool)
    tex=np.full((8,8,4),255,'u1')
    for offset in (-.0075,0,.0075):
        for shift in ((0,0),(-.007,.011),(.013,-.009)):
            frame=image()
            render(frame,xyz,np.zeros((len(xyz),2)),np.ones((len(xyz),3)),
                   np.arange(len(xyz)),tex,[255]*3+[0]*3,focus=4.,offset=offset,
                   shift=shift,scale=CAMERA_SCALE*.929)
            owner=frame[2]
            visible[owner[owner>=0]]=True
    # The centre-eye pass can miss a strip under the faucet which becomes
    # visible between pixels at another shake offset. Keep broad receivers
    # and the full wall and door geometry behind the foreground meshes.
    xy=q[:,:,:2]*CAMERA_SCALE/-q[:,:,2,None]
    edges=xy[:,1:]-xy[:,:1]
    area=.5*np.abs(edges[:,0,0]*edges[:,1,1]-edges[:,1,0]*edges[:,0,1])
    return q[visible|(area>=20)]

def quantize(a):
    rounded=np.rint(a)
    assert np.abs(rounded).max()<=32767
    return rounded.astype('<i2')

def pack_positions(p,uv,c):
    vertices=np.empty((len(p),16),'u1')
    short=vertices.view('<i2')
    short[:,:4]=quantize(p)
    short[:,4:6]=quantize(uv*UV)
    vertices[:,12:15]=np.clip(np.rint(c),0,255)
    vertices[:,15]=255
    return vertices

def pack_room(geometry):
    xyz=geometry.reshape(-1,3)
    z=-xyz[:,2:3]
    # This static geometry is stored as homogeneous (X/Z,Y/Z,-1,1/Z).
    # Keeping reciprocal depth preserves real occlusion and eye translation
    # while the floor-view lightmap interpolates linearly across each face.
    normalized=xyz/z
    uv=normalized[:,:2]*CAMERA_SCALE/[512,256]+.5
    p=np.column_stack((normalized*UV,ROOM_W/z))
    v=pack_positions(p,uv,255)
    v,ix=np.unique(v,axis=0,return_inverse=True)
    return v,np.unique(ix.reshape(-1,3),axis=0)

def rig(payload,sample):
    bones=mx(payload['poses'])
    world=mx(payload['world'])
    view=np.linalg.inv(mx(payload['camera']))
    assert bones.shape==(209,27,4,4) and payload['fov']==65.5 and payload['tracks']==11
    times=np.rint(np.asarray(sample['source_times_seconds'])*60).astype(int)
    assert len(times)==43 and times[-1]==208
    source=mx([p[0]['bone_global_poses'] for p in sample['skeleton_frames']])
    np.testing.assert_allclose(bones[times],source,atol=.001)
    for i,k in enumerate([11,16]):
        rigid=mx([p[i]['world_transform'] for p in sample['mesh_frames']])
        np.testing.assert_allclose(world@bones[times,k],rigid,atol=.0001)
    return view,bones,world

def texture565(image):
    rgb=np.asarray(image.convert('RGB'),np.uint16)
    h,w,_=rgb.shape
    q=(rgb*[31,63,31]+127)//255
    codes=(q[:,:,0]<<11)|(q[:,:,1]<<5)|q[:,:,2]
    y,x=np.indices((h,w))
    addr=(y//8*(w//8)+x//8)*64+sum((((x>>j)&1)+2*((y>>j)&1))<<(2*j) for j in range(3))
    out=np.zeros(h*w,'<u2')
    out[addr]=codes
    preview=np.full((h,w,4),255,'u1')
    preview[:,:,:3]=np.rint(q*255/[31,63,31])
    return preview,out.tobytes()

def actor_geometry(sample,view,bones,world):
    parts=[]
    for j,path in enumerate(sample['mesh_paths']):
        m=find_mesh('res://scenes/main.tscn',path)
        assert m['node_index']==[357,359,360][j]
        a=load_surface(m,0,0)
        x=positions(a)
        if j<2:
            transforms=view@world@bones[:,[11,16][j]]
            local=x[:,:3]
            animated=(x@transforms.transpose(0,2,1))[...,:3]
        else:
            binds=m['skin']['binds']
            ids=[b['resolved_bone'] for b in binds]
            assert all(sample['skeletons'][0]['bone_names'][k]==b['name'] for b,k in zip(binds,ids))
            transforms_skin=view@world@bones[:,ids]@mx([b['pose'] for b in binds])
            weights=a['weights'].astype(float)
            np.testing.assert_allclose(weights.sum(1),1,atol=.0001)
            weighted=np.zeros((len(bones),len(x),4))
            for k in range(weights.shape[1]):
                weighted+=weights[:,k,None]*np.einsum('ijkm,jm->ijk',transforms_skin[:,a['bones'][:,k]],x)
            animated=weighted[:,:,:3]/weighted[:,:,3,None]
            local=animated[0]
            transforms=None
        path=Path(a['texture']['image_path'])
        tex,data=texture565(Image.open(path).convert('RGB').resize((64,64),Image.Resampling.LANCZOS))
        uv=a['uvs']*[1,-1]+[0,1]
        # Weld UV seams only where the complete world path agrees.
        p=pack_positions(np.column_stack((local*ART_SCALE,np.ones(len(x)))),uv,0)
        packed,slots,remap=np.unique(p,axis=0,return_index=True,return_inverse=True)
        assert np.abs(animated[:,slots][:,remap.ravel()]-animated).max()<.002
        ix=remap.ravel()[a['triangles']]
        parts.append(dict(v=packed,ix=ix,tex=tex,data=data,path=path,uv=uv[slots],
                          xyz=animated[:,slots],transform=transforms,node=int(m['node_index'])))
    return parts

def fit_actor(parts,photos):
    # Fit only physical mesh vertices. The source backlight leaves an
    # almost black silhouette, with narrow warm highlights on the edges.
    lengths=[len(part['v']) for part in parts]
    total=sum(lengths)
    accum=[]
    for tick in photos:
        frame=image()
        trace=np.full((240,400,9),-1.,'f')
        offset=0
        for j,p in enumerate(parts):
            render(frame,p['xyz'][tick],p['uv'],np.ones((len(p['v']),3)),p['ix'],p['tex'],
                   [255]*3+[0]*3,j*10000,trace)
            selected=frame[2]//10000==j
            trace[selected,:3]+=offset
            offset+=len(p['v'])
        lit=np.asarray(Image.open(WORK/f'{tick}_lit.png').convert('RGB'),float)
        keep=trace[:,:,0]>=0
        if tick==0:
            floor=np.median(lit[keep],axis=0)
            assert np.all(floor==22)
        accum.append(np.c_[trace[keep],lit[keep]-floor].astype('f'))
    rows=np.concatenate(accum)
    assert rows[:,:3].min()>=0 and rows[:,:3].max()<total
    mat=csr_matrix((rows[:,3:6].ravel(),rows[:,:3].ravel().astype('i'),
                    np.arange(0,len(rows)*3+1,3)),shape=(len(rows),total))
    albedo=rows[:,6:9]*(2/255.)
    target=rows[:,9:12].clip(0,220)
    factor=np.zeros((total,3),'f')
    step=mat.T@(albedo**2)+2.
    for i in range(10):
        residual=(target-albedo*(mat@factor)).clip(-42,42)
        factor=np.clip(factor+.95*((mat.T@(residual*albedo))-.35*factor)/step,0,255)
    for part,colors in zip(parts,np.split(factor,np.cumsum(lengths)[:-1])):
        part['v'][:,12:15]=np.rint(colors)
    return int(floor[0])

def literal(values):
    return json.dumps(np.asarray(values).tolist(),separators=(',',':')).replace('[','{').replace(']','}')

def export():
    ref=reference()
    nodes=scn('main').nodes()
    sample=json.loads(SAMPLE.read_bytes())
    payload=json.loads((WORK/'poses.json').read_bytes())
    view,bones,world=rig(payload,sample)
    parts=actor_geometry(sample,view,bones,world)
    floor=fit_actor(parts,ref['photos'])
    room,room_ix=pack_room(np.concatenate((visible_room(room_mesh(nodes,view)),
                                          clip_room(room_mesh(nodes,view,[368,369,1267])))))
    bath=texture565(Image.open(WORK/'bath_lit.png'))[1]
    assert parts[0]['data']==parts[1]['data']
    textures=[bath,parts[0]['data'],parts[2]['data']]
    vbo=np.concatenate([p['v'] for p in parts]+[room])
    assert len(vbo)<65536
    ibo=[]
    spans=[]
    start=offset=0
    for p in [*parts,dict(ix=room_ix,v=room)]:
        indices=(p['ix'].ravel()+offset).astype('<u2')
        assert len(indices)%3==0 and len(indices)<65536 and indices.max()<len(vbo)
        spans.append([start,len(indices)])
        ibo.append(indices)
        start+=len(indices)
        offset+=len(p['v'])
        if start%2:ibo.append(np.array([0],'<u2'));start+=1
    assert start<65536
    ibo=np.concatenate(ibo)
    body=quantize(parts[2]['xyz']*ART_SCALE)
    moving=np.flatnonzero(np.any(body!=body[0],axis=(0,2)))
    positions,reverse=np.unique(body[:,moving].transpose(1,0,2),axis=0,return_inverse=True)
    offsets=len(parts[0]['v'])+len(parts[1]['v'])+moving
    bindings=np.column_stack((offsets,reverse.ravel()))
    transforms=np.stack([p['transform'][:,:3] for p in parts[:2]],axis=1)
    transforms=transforms.astype('<f4').reshape(-1,2,12)
    header=struct.pack('<4s3I',b'RSC1',len(vbo),len(ibo),len(transforms))
    with FILE.open('wb') as f:
        f.write(header)
        for buf in textures:f.write(buf)
        f.write(vbo.tobytes())
        f.write(ibo.tobytes())
    values=positions.transpose(1,0,2)
    matrices=',\n'.join('{'+','.join('{'+','.join(f'{x:.9g}' for x in m)+'}' for m in pair)+'}' for pair in transforms)
    align=lambda n:(n+127)&~127
    linear=align(vbo.nbytes)+align(ibo.nbytes)+sum(map(len,textures))
    out=['#pragma once','// Derived from the floor camera and revive player, main.scn.',
         f'enum {{ RESCUE_VERTS={len(vbo)}, RESCUE_INDICES={len(ibo)}, RESCUE_KEYS={len(transforms)},',
         f'       RESCUE_UV={UV}, RESCUE_W={ROOM_W}, RESCUE_S={ART_SCALE}, RESCUE_AMBIENT={floor}, RESCUE_LINEAR={linear} }};',
         f'static const unsigned short rescueRange[4][2]={literal(spans)};',
         f'static const unsigned short rescueBindings[][2]={literal(bindings)};',
         f'static const short rescueSkin[][{len(positions)}][3]={{'+',\n'.join(map(literal,values))+'};',
         'static const float rescueRigid[][2][12]={'+matrices+'};','']
    HEADER.write_text('\n'.join(out))
    report=dict(sha256=digest(FILE),header=digest(HEADER),reference=ref['inputs'],
        captures=ref['outputs'],renderer=ref['renderer'],keys=len(transforms),
        source=sample['clip'],camera=payload['camera'],fov=payload['fov'],
        ambient=floor,textures=[len(b) for b in textures],maps=[digest(p['path']) for p in parts],
        room_nodes=ROOM_NODES,room_triangles=len(room_ix),room_vertices=len(room),
        actor_nodes=[p['node'] for p in parts],actor_triangles=[len(p['ix']) for p in parts],
        actor_vertices=[len(p['v']) for p in parts],linear=linear,ranges=spans,
        skin_tracks=len(positions),moving=len(bindings),min_depth=float(min(-p['xyz'][:,:,2].max() for p in parts)),
        pose_bytes=body.dtype.itemsize*values.size+transforms.nbytes+4*len(bindings))
    REPORT.write_text(json.dumps(report,indent=2)+'\n')
    print('Rescue',len(transforms),'keys',len(positions),'skin tracks',linear,'linear bytes',spans)

if __name__=='__main__':export()
