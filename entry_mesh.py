"""Convert the original rigid local meshes; shared material calibration comes from world.bin."""
from pathlib import Path
from ui_source import nodes, P
import json, hashlib, struct, runpy
import numpy as np
from scipy.spatial import cKDTree
from PIL import Image
from full_geometry import find_mesh,load_surface
from mesh_stream import add,images,flush,known

data=(P/'intermediate/world.bin').read_bytes()
nv,ni,nd,nt,scale=struct.unpack_from('<4If',data,4)
groups=np.ndarray((nd,7),'<u4',data,offset=160,strides=(52,4))
verts=np.frombuffer(data,'<i2',offset=160+nd*52).reshape(nv,8)
report={}
def store(node,role,group_ids,resolution):
    n=nodes[node]
    mesh=find_mesh('res://scenes/main.tscn',n['path'])
    for j,binding in enumerate(mesh['surfaces']):
        surf=load_surface(mesh,j,0)
        uv=surf['uvs']
        pos=surf['positions'].astype(float)
        mat=np.array(mesh['world_transform'])
        world=pos@mat[:9].reshape(3,3).T+mat[9:]
        if node in (369,363):
            # A handle is a child of the animated door hinge.
            local=np.array(n['props']['transform']['data'])
            pos=pos@local[:9].reshape(3,3).T+local[9:]
        assert abs(pos).max()<31
        key=surf['texture']['image_path']
        if key not in known:
            known[key]=len(images)
            im=Image.open(key).convert('RGBA')
            images.append(im.resize(resolution[j],Image.Resampling.LANCZOS))
        if group_ids:
            gi=group_ids[j]
            base=verts[groups[gi,6]:groups[gi+1,6]]
            tree=cKDTree(base[:,:3]*scale)
            dist,nearest=tree.query(world)
            assert dist.max()<(.25 if node==1437 else .015),(n['path'],j,dist.max())
            color=base.view('u1')[nearest,12:15].astype(float)
        else:
            # The boot is never in the static room's light bake. Use the
            # same directional shading convention as the source prop pass.
            color=(.88+.22*abs(surf['normals'][:,1:2]))*[141,116,104]
        f=surf['triangles'].ravel()
        a=surf['colors'][:,:3]
        add(role,pos[f],uv[f],(a*color)[f],known[key])
        report[n['path']+'#'+str(j)]=dict(node=node,role=role,triangles=len(f)//3,
           material=surf['texture']['source_path'],texture=hashlib.sha256(Path(key).read_bytes()).hexdigest(),
           size=resolution[j])
for bath in (True,False):
    for node in ((368,369) if bath else (362,363)):
        store(node,1,[11 if bath else 110],[(128,256)])
    store(373,2,None,[(256,256)])
    if bath:store(1437,3,[4,16,13],[(128,128),(128,128),(256,128)])
    flush('bath_fx' if bath else 'hall_fx')
(P/'build/entry_mesh.json').write_text(json.dumps(report,indent=2))
runpy.run_path(str(P/'entry_arrival.py'))
