"""Append the two original revival rigs to the table bank without re-exporting the room."""
from pathlib import Path
import sys, struct, json, hashlib
import numpy as np
from PIL import Image
import mesh_stream as ms
from machine import sample,find_mesh,load_surface,N,P
from source_data import scn

def digest(data):return hashlib.sha256(data).hexdigest()
def pack():
    stage=scn('main')
    root,right,left,anim=stage.nodes()[771:775]
    assert root['path']=='player defib device parent'
    assert [p['props']['mesh']['SubResource'] for p in (right,left)]==[483,485]
    assert stage.internal[488]['props']['_data']=={'RESET':{'SubResource':486},'remove defib device':{'SubResource':487}}
    reset=sample('36_a000')
    pull=sample('36_a001')
    assert reset['mesh_paths']==pull['mesh_paths']==[right['path'],left['path']]
    keys=np.array([[v['world_transform'] for v in f] for f in pull['mesh_frames']])
    assert np.allclose(keys[0],[v['world_transform'] for v in reset['mesh_frames'][0]])
    assert np.isclose(pull['duration'],.8)
    times=np.array(pull['times_seconds'])*60
    # Convert row-major bases plus origin to the renderer's 3x4 convention.
    poses=np.concatenate([keys[:,:,:9].reshape(-1,2,3,3),keys[:,:,9:,None]],3)
    tracks=np.array([[np.interp(np.arange(49),times,col) for col in poses[:,side].reshape(-1,12).T] for side in (0,1)])
    xyz=tracks.transpose(0,2,1)
    assert np.max(abs(xyz[:,0]-poses[0].reshape(2,12)))<1e-5
    data=['#pragma once','static const float revivalKeys[2][49][12]={']
    for track in xyz:
        data.append('{')
        for row in track:data.append('{'+','.join('%.9g'%x for x in row)+'},')
        data.append('},')
    data.append('};')
    (P/'build/revival_keys.h').write_text('\n'.join(data)+'\n',encoding='ascii')
    assert not ms.images and not ms.blocks
    albedo=None
    for i,path in enumerate(pull['mesh_paths']):
        mesh=find_mesh('res://scenes/main.tscn',path)
        for j,lod in enumerate((2,6)):
            surf=load_surface(mesh,j,lod)
            if j==0:
                tex=surf['texture']
                if not i:
                    albedo=tex['key']
                    ms.images.extend([Image.open(tex['image_path']).convert('RGB').resize((128,128),Image.Resampling.LANCZOS),
                                      Image.new('RGB',(8,8),'white')])
                assert albedo==tex['key']
            else: assert not surf['texture']
            pos=surf['positions']
            assert abs(pos).max()<31.9
            normals=surf['normals']@keys[0,i,:9].reshape(3,3).T
            light=np.clip(normals@np.array([.35,.86,-.37]),0,1)
            color=surf['colors'][:,:3]*(.43+.57*light[:,None])*[123.,109.,95.]
            index=surf['triangles'].ravel()
            ms.add(40+i,pos[index],surf['uvs'][index],color[index],j)
    return dict(paths=pull['mesh_paths'],texture_key=albedo,samples=len(times),last_tick=48,
                keys=digest((P/'build/revival_keys.h').read_bytes()))

def append():
    report=pack()
    file=P/'romfs/closeups.bin'
    base=file.read_bytes()
    magic,maps,groups,verts=struct.unpack_from('<4sIII',base)
    assert magic==b'EXT5'
    offsets=[16]
    for j in range(maps):
        w,h=struct.unpack_from('<HH',base,offsets[-1])
        offsets.append(offsets[-1]+4+2*w*h)
    batches=list(struct.iter_unpack('<3I',base[offsets[-1]:offsets[-1]+groups*12]))
    vertices=base[offsets[-1]+groups*12:]
    assert len(vertices)==verts*16
    # A repeat run replaces only this generator's prefix-free trailing records.
    if any(r>=40 for r,_,_ in batches):
        assert [(r,n) for r,n,_ in batches[-4:]]==[(r,maps-2+i) for r in (40,41) for i in (0,1)]
        maps-=2
        batches=batches[:-4]
        vertices=vertices[:sum(b[2] for b in batches)*16]
    assert all(r<40 and n<maps for r,n,_ in batches)
    first=len(vertices)//16
    textures=base[16:offsets[maps]]+b''.join(ms.tiled(im) for im in ms.images)
    for (role,tex),arrays in ms.blocks.items():
        batches.append((role,maps+tex,sum(map(len,arrays))))
        vertices+=b''.join(a.tobytes() for a in arrays)
    assert maps+2<=28 and len(batches)<=80 and len(vertices)//16<=180000
    payload=struct.pack('<4sIII',magic,maps+2,len(batches),len(vertices)//16)+textures
    payload+=b''.join(struct.pack('<3I',*row) for row in batches)+vertices
    report.update(table=digest(payload),bytes=len(payload),added_triangles=(len(vertices)//16-first)//3)
    out=P/'intermediate/closeups-revival.bin'
    out.write_bytes(payload)
    out.replace(file)
    (P/'build/revival_geometry.json').write_text(json.dumps(report,indent=2)+'\n')
    print(report)

if __name__=='__main__':append()
