"""Extract two authored Godot poses from the project source geometry and 30 Hz native samples."""
from pathlib import Path
import json,sys,hashlib
import numpy as np
from PIL import Image
OUT=Path(__file__).resolve().parents[1]/'intermediate/r28pose'
OUT.mkdir(parents=True,exist_ok=True)
sys.path.insert(0,str(OUT.parents[1]))
from source_data import scn,N,P,path
from workspace_paths import WORKSPACE, workspace_path
from full_geometry import load_catalog,load_surface,find_mesh,DEFAULT
from full_deform import matrix,skin_local
import dealer_motion_policy as dm
CLIP='c01_p24_a006'
SCENE='res://scenes/main.tscn'
def source_key(file):
    return workspace_path(file).relative_to(WORKSPACE).as_posix()

def unit(v):
    return v/np.maximum(np.linalg.norm(v,axis=-1,keepdims=True),1e-8)
def collect(frame, nodes):
    h=frame['head']
    root=np.eye(4)
    steps=dm.HEAD.split('/')
    for stop in range(1,len(steps)+1):
        name='/'.join(steps[:stop])
        local=h['local_transforms'].get(name,nodes[name].get('transform',{}).get('data'))
        if local:root=root@matrix(local)
    poses={dm.HEAD:root}
    for a in frame['actors']+frame['scenery_actors']:
        for name,state in zip(a['mesh_paths'],a['states']):
            if not state['visible'] or not state.get('layers',1) or state.get('transparency',0)>=1:continue
            poses[name]=matrix(state['world_transform'])
    base=dm.GUN+'/shotgun parent new'
    fore=base+'/shotgun-forearm_003'
    paths=[dm.HEAD,dm.GRIP_LEFT,dm.GRIP_RIGHT,base,base+'/shotgun cut segment',fore,fore+'/shotgun_bolt carrier_003']
    data={'xyz':[],'normal':[],'uv':[],'rgb':[],'tri':[],'part':[]}
    offset=0
    tex={}
    source=[]
    for name in paths:
        mesh=find_mesh(SCENE,name)
        pose=poses[name]
        geo=load_catalog()['geometry'][mesh['geometry_key']]
        geometry=Path(load_catalog().get('buffer_root',DEFAULT.parent))/geo['file']
        for j in range(len(mesh['surfaces'])):
            item=load_surface(mesh,j,0)
            xyz,normal=item['positions'],item['normals']
            if name==dm.HEAD:
                def skin(v):
                    return skin_local(v,item['bones'],item['weights'],mesh['skin']['binds'],h['bone_global_poses'],mesh.get('skeleton_bone_names',[]))
                xyz0=skin(xyz)
                normal=unit(skin(xyz+normal)-xyz0)
                xyz=xyz0
            num=len(source)
            mapped=xyz@pose[:3,:3].T+pose[:3,3]
            data['xyz'].append(mapped.astype('f4'))
            data['normal'].append(unit(normal@np.linalg.inv(pose[:3,:3])).astype('f4'))
            data['uv'].append(item['uvs'].astype('f4'))
            data['rgb'].append(item['colors'][:,:3].astype('f4'))
            data['tri'].append((item['triangles']+offset).astype('i4'))
            data['part'].append(np.full(len(item['triangles']),num,'u1'))
            offset+=len(xyz)
            img=item.get('texture') or {}
            rgb=np.asarray(Image.open(img['image_path']).convert('RGB')) if img else np.full((4,4,3),255,'u1')
            tex[f'tex{num}']=rgb
            source.append(dict(id=num,name=name,surface=j,geometry=source_key(geometry),lod=item['lod_kind'],
                               world=pose.tolist(),image=source_key(img['image_path']) if img else None,src=img.get('source_path'),
                               t=len(item['triangles']),v=len(xyz)))
            print(num, len(item['triangles']), mapped.min(0).round(2), mapped.max(0).round(2), rgb.shape)
    assert len(source)==11
    return {k:np.concatenate(v,0) for k,v in data.items()}|tex,source
def main():
    q=dm.plan_motion(CLIP)
    nodes={n['path']:n['props'] for n in scn('main').nodes()}
    info=dict(clip=CLIP,scene=source_key(path('main')),catalog=source_key(DEFAULT),
              sample=source_key(dm.native_sample(CLIP)[0]),frames={},
              source_files={source_key(k):v for k,v in q['source_hashes'].items()})
    for index in (0,21):
        frame=q['frames'][index]
        data,source=collect(frame,nodes)
        dest=OUT/f'pose{index:02d}.npz'
        np.savez_compressed(dest,**data)
        info['frames'][dest.name]=dict(frame=index,source_frame=frame['source_frame'],surfaces=source,
                 head=frame['head']['motions'],camera=frame['camera'],sha256=hashlib.sha256(dest.read_bytes()).hexdigest())
    (OUT/'pose.json').write_text(json.dumps(info,indent=2)+'\n')
if __name__=='__main__':main()
