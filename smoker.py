"""Bind idle smoking to the two resident walking meshes, retaining their UV and light data."""
from source_data import P, N, scn, path
from full_geometry import find_mesh, load_surface
from scipy.spatial import cKDTree
import numpy as np
import hashlib, json, struct

source=N/'build/full_samples/c01_p45_a002.json'
banks=P/'build/banks.json'
scenes=P/'romfs/scenes.bin'
sample=json.loads(source.read_bytes())

def matrix(row):
    m=np.eye(4)
    m[:3,:3]=np.array(row[:9]).reshape(3,3)
    m[:3,3]=row[9:]
    return m

def animate(i):
    obj=find_mesh('res://scenes/main.tscn',sample['mesh_paths'][i])
    surface=load_surface(obj,0,0)
    xyz=surface['positions']
    points=np.column_stack((xyz,np.ones(len(xyz))))
    uv=surface['uvs']*[1,-1]+[0,1]
    if i==0:
        # BoneAttachment3D already resolved this object's world transform.
        assert not obj['skin'] and obj['node_index']==1264
        return np.stack([points@matrix(f[0]['world_transform'])[:3].T
                         for f in sample['mesh_frames']]),uv
    assert obj['node_index']==1265
    binds=obj['skin']['binds']
    ids=np.array([b['resolved_bone'] for b in binds])
    assert all(sample['skeletons'][0]['bone_names'][k]==b['name'] for b,k in zip(binds,ids))
    bind=np.stack([matrix(b['pose']) for b in binds])
    weights=surface['weights']
    assert np.allclose(weights.sum(axis=1),1.,atol=.0001)
    result=[]
    for frame, in sample['skeleton_frames']:
        world=matrix(frame['skeleton_world_transform'])
        pose=np.stack([matrix(frame['bone_global_poses'][k]) for k in ids])@bind
        skin=(weights[:,:,None,None]*pose[surface['bones']]).sum(axis=1)
        result.append(np.einsum('nij,nj->ni',world@skin,points)[:,:3])
    return np.stack(result),uv

def read_bank(name):
    b=json.loads(banks.read_bytes())['banks'][name]
    with scenes.open('rb') as f:
        f.seek(b['offset']+b['poses']*32)
        batches=np.fromfile(f,'<u4',b['batches']*5).reshape(-1,5)
        vertices=np.fromfile(f,'<i2',b['vertices']*8).reshape(-1,8)
        indices=np.fromfile(f,'<u2',b['indices'])
    result={}
    for tid,count in ((18,276),(47,76)):
        groups=batches[batches[:,0]==tid]
        assert len(groups) and np.all(groups[:,2]==0) and np.all(groups[:,3]==count*3)
        used=np.unique(np.concatenate([indices[a:a+n] for n,a in groups[:,3:]]))
        assert np.array_equal(used,np.arange(used[0],used[-1]+1))
        result[tid]=(int(used[0]),vertices[used])
    return result

def export():
    scene=scn('main')
    nodes=scene.nodes()
    animator=nodes[1266]
    assert animator['path']==sample['player_path'] and animator['props']['autoplay']==sample['clip']=='idle smoking'
    library=scene.internal[animator['props']['libraries']['']['SubResource']]['props']['_data']
    clip=scene.internal[library[sample['clip']]['SubResource']]['props']
    assert clip['loop_mode']==1 and clip['length']==sample['duration']==11.5
    assert sample['source_speed_scale']==1 and sample['fps']==12 and sample['frame_count']==139
    banks_data=[read_bank(bank) for bank in ('bath','approach')]
    tracks,bindings,groups=[],[],[]
    for i,tid in enumerate((18,47)):
        slot=sample['mesh_paths'].index(nodes[(1265,1264)[i]]['path'])
        poses,uv=animate(slot)
        np.testing.assert_allclose(poses[0],poses[-1],atol=1e-5)
        base=banks_data[0][tid][1]
        assert np.array_equal(base,banks_data[1][tid][1])
        # The walk renderer welds and reorders source vertices. UVs distinguish
        # coincident positions on independent material seams.
        distances,lookup=cKDTree(np.column_stack([poses[0],uv])).query(
            np.column_stack([base[:,:3]/156.,base[:,4:6]/4096.]))
        assert distances.max()<.007
        motion=poses[:,lookup]-poses[0,lookup]
        position=np.rint(base[:,:3]+motion*156)
        assert np.abs(position).max()<32768
        position=position.astype('<i2')
        assert np.array_equal(position[0],base[:,:3])
        moving=np.flatnonzero(np.any(position!=position[0],axis=(0,2)))
        unique,mapping=np.unique(position[:,moving].transpose(1,0,2),axis=0,return_inverse=True)
        mapping=mapping.ravel()
        assert np.array_equal(unique[mapping].transpose(1,0,2),position[:,moving])
        starts=[b[tid][0]+int(moving[0]) for b in banks_data]
        groups.append(dict(node=sample['mesh_paths'][slot],texture=tid,starts=starts,vertices=len(base),
                           first=len(bindings),count=len(moving),coordinates=int(np.ptp(moving))+1,
                           tracks=len(unique),max_binding_error=float(distances.max()),
                           displacement=float(np.linalg.norm(motion,axis=2).max())))
        bindings.extend(zip(moving-moving[0],mapping+len(tracks)))
        tracks.extend(unique)
    data=np.stack(tracks).transpose(1,0,2)
    def array(a):
        return json.dumps(np.array(a).tolist(),separators=(',',':')).replace('[','{').replace(']','}')
    def rows(a):
        return ',\n'.join(map(array,a))
    geometry=[[g['starts'][0],g['starts'][1],g['coordinates'],g['first'],g['count']] for g in groups]
    out=P/'build/smoker_keys.h'
    out.write_text('\n'.join([
        '#pragma once',
        f'enum {{ SMOKER_TICKS={round(sample["duration"]*60)}, SMOKER_STEP={60//sample["fps"]} }};',
        'static const struct SmokerSpan { unsigned short bath,hall,span,first,count; } smokerSpans[]={'+rows(geometry)+'};',
        'static const struct SmokerBinding { unsigned short offset,track; } smokerBindings[]={'+rows(bindings)+'};',
        f'static const short smokerKeys[][{len(tracks)}][3]={{'+rows(data)+'};','']))
    inputs={f.relative_to(P.parent).as_posix():hashlib.sha256(f.read_bytes()).hexdigest()
            for f in (path('main'),source,banks,scenes,out)}
    report=dict(animation=sample['clip'],duration=sample['duration'],fps=sample['fps'],groups=groups,
                moving=len(bindings),tracks=len(tracks),position_bytes=data.nbytes,inputs=inputs)
    (P/'build/smoker.json').write_text(json.dumps(report,indent=2)+'\n')
    print('Idle smoking',len(bindings),'moving vertices',len(tracks),'tracks',data.nbytes,'bytes')

if __name__=='__main__':export()
