"""Export original #766 in the matching frontal view used by head.py."""
from pathlib import Path
import json
import shutil
import sys
sys.dont_write_bytecode=True
import numpy as np
from PIL import Image
from scipy.spatial.transform import Rotation
import head as base

ROOT=Path(__file__).resolve().parent
OUT=ROOT/'out'
WORK=ROOT/'work/healthy'

def matrix(data):
    m=np.eye(4)
    m[:3,:3]=np.array(data[:9]).reshape(3,3)
    m[:3,3]=data[9:]
    return m

def palette(mesh,nodes):
    skeleton=nodes[765]['props']
    bones=[]
    for i,name in enumerate(mesh['skeleton_bone_names']):
        key='bones/'+str(i)+'/'
        assert skeleton[key+'name']==name and skeleton[key+'enabled']
        parent=skeleton[key+'parent']
        m=np.eye(4)
        m[:3,:3]=Rotation.from_quat(skeleton[key+'rotation']['data']).as_matrix()@np.diag(skeleton[key+'scale']['data'])
        m[:3,3]=skeleton[key+'position']['data']
        bones.append(m if parent<0 else bones[parent]@m)
    return np.stack([bones[b['resolved_bone']]@matrix(b['pose']) for b in mesh['skin']['binds']])

def skin(surface,rig):
    # Keep the actual normalized integer weights used by the Godot skinning pass.
    blends=(rig[surface['bones']]*surface['weights'][:,:,None,None]).sum(1)
    def transform(a):return np.einsum('nij,nj->ni',blends[:,:3,:3],a)
    return dict(surface,positions=transform(surface['positions'])+blends[:,:3,3],
                normals=transform(surface['normals']))

def main():
    WORK.mkdir(exist_ok=True,parents=True)
    OUT.mkdir(exist_ok=True)
    cfg=base.scene_config(base.P/'intermediate/recovery_ref/config.json')
    model=json.loads((OUT/'head.json').read_bytes())
    scene=base.scn('main')
    nodes=scene.nodes()
    assert cfg['hashes']['main']==model['sha256']==base.sha(base.path('main'))
    assert nodes[766]['props']['mesh']['SubResource']==459 and cfg['normal']==nodes[766]['path']
    mesh=base.find_mesh('res://scenes/main.tscn',cfg['normal'])
    rig=palette(mesh,nodes)
    full=[skin(s,rig) for s in base.surfaces(mesh,False)]
    lite=[skin(s,rig) for s in base.surfaces(mesh,True)]
    assert base.sha(Path(full[0]['texture']['image_path']))==model['skin_sha256']
    view=matrix(model['view'])
    world=matrix(mesh['world_transform'])
    pose=view[:3,:3].T@world[:3,:3]
    unit=np.linalg.norm(pose,axis=0).mean()
    pose/=unit
    xyz=np.vstack([s['positions'] for s in full])@pose.T
    center=(xyz.max(0)+xyz.min(0))/2
    pivot=world[:3,3]+view[:3,:3]@center*unit
    distance=(pivot[0]-view[0,3])/unit
    camera=pivot+view[:3,2]*distance*unit
    xyz-=center
    # Match the long side of the original portrait without stretching the face.
    with Image.open(OUT/'head_post.png') as im:
        x,y,right,bottom=im.getbbox()
        assert im.size==(base.SIZE,base.SIZE)
        target=max(right-x,bottom-y)/base.SIZE
    scale=target/np.ptp(xyz[:,:2]/(distance-xyz[:,2:]),axis=0).max()
    cfg.update(head=cfg['normal'],crushed=cfg['head'],pixels=base.SIZE,
               head_world=mesh['world_transform'],view=[*view[:3,:3].ravel(),*camera],
               fov=np.degrees(2*np.arctan(.5/scale)),output=WORK.as_posix())
    # Redirect the complete output from head.render, including caches, to this work area.
    base.W=WORK
    base.OUT=WORK/'staged'
    base.OUT.mkdir(exist_ok=True)
    swap='node_map[config.normal].set_layer_mask_value(1,false)'
    assert swap in base.RENDER
    base.RENDER=base.RENDER.replace(swap,'''node_map[config.crushed].layers=0
    head.set_skeleton_path(NodePath(".."))''')
    base.render(cfg)
    out=base.OUT/'head_post.png'
    with Image.open(out) as im:
        rect=im.getbbox()
        assert abs(max(rect[2]-rect[0],rect[3]-rect[1])-target*base.SIZE)<3
    data=base.pack(lite,pose,center,distance,scale)
    assert len(data['positions'])<2000 and set(data.keys())==set(np.load(OUT/'head_lite.npz').files)
    np.savez_compressed(OUT/'healthy_lite.npz',**data)
    shutil.copyfile(out,OUT/'healthy_post.png')
    print('healthy',rect,len(data['positions']),'vertices',np.bincount(data['material']).tolist(),
          'triangles by material, sha256',base.sha(OUT/'healthy_post.png'))

if __name__=='__main__':main()
