"""Export the original seated dealer's second head, at source and 3DS LODs.

Run python -B head.py in cia/. The PNGs are rendered by the same native
visual scene reconstruction as R22/intermediate/recovery_ref. Geometry is
in camera-oriented local axes (right, up, towards observer); no UI included.
"""
from pathlib import Path
import hashlib
import json
import math
import os
import shutil
import subprocess
import sys

sys.dont_write_bytecode=True
import numpy as np
from PIL import Image

ROOT=Path(__file__).resolve().parent
P=ROOT.parent
OUT=ROOT/'out'
W=ROOT/'work/head'
NATIVE=P/'support/scene/godot'
GODOT=reference_godot()
sys.path.insert(0,str(P))
from workspace_paths import reference_godot, scene_config
from source_data import path,scn
from full_geometry import find_mesh,load_surface,load_catalog

SIZE=1024
def sha(f):
    return hashlib.sha256(f.read_bytes()).hexdigest()

# Native source colors and the seven-step screen shader are rendered separately.
# Only the final alpha write is passed through instead of being forced opaque.
# Keeping the original shadows avoids relighting the face in an empty world.
RENDER=r'''extends "res://visual.gd"

func run():
    config=JSON.parse_string(FileAccess.get_file_as_string(OS.get_cmdline_user_args()[0]))
    source=JSON.parse_string(FileAccess.get_file_as_string(config.source_json))
    viewport=SubViewport.new()
    viewport.size=Vector2i(config.pixels,config.pixels)
    viewport.transparent_bg=true
    viewport.own_world_3d=true
    viewport.mesh_lod_threshold=0.0
    viewport.render_target_update_mode=SubViewport.UPDATE_ALWAYS
    root.add_child(viewport)
    reconstruct()
    var shot=config.shots[-1]
    apply_snapshot(shot)
    for path in shot.hide:
        if node_map.has(path):node_map[path].visible=false
    var head=node_map[config.head]
    enable_ancestors(head)
    node_map[config.normal].set_layer_mask_value(1,false)
    head.set_layer_mask_value(1,true)
    node_map[config.holder].position.x=shot.x
    node_map[config.fill].light_energy=shot.power
    for path in node_map:
        var node=node_map[path]
        if node is MeshInstance3D and node!=head:
            if node.skin!=null and node.skeleton.is_empty() and node.get_parent() is Skeleton3D:
                node.set_skeleton_path(NodePath(".."))
            if node.cast_shadow==GeometryInstance3D.SHADOW_CASTING_SETTING_OFF:
                node.layers=0
            else:
                node.cast_shadow=GeometryInstance3D.SHADOW_CASTING_SETTING_SHADOWS_ONLY
        elif node is Label3D:
            node.visible=false
    camera.global_transform=xform_rows(config.view)
    camera.keep_aspect=Camera3D.KEEP_HEIGHT
    camera.fov=config.fov
    viewport.positional_shadow_atlas_size=8192
    for i in 4:viewport.set_positional_shadow_atlas_quadrant_subdiv(i,Viewport.SHADOW_ATLAS_QUADRANT_SUBDIV_4)
    post.size=Vector2(viewport.size)
    var source_code=post.material.shader.code
    assert(source_code.contains("COLOR = vec4(col, 1.0);"))
    var transparent=Shader.new()
    # The native screen backbuffer does not retain coverage. Bind the
    # transparent scene pass separately, so black eyes remain opaque.
    transparent.code=source_code.replace("shader_type canvas_item;", "shader_type canvas_item;\nrender_mode blend_disabled;\nuniform sampler2D coverage : filter_nearest;").replace("COLOR = vec4(col, 1.0);", "COLOR = vec4(col, texture(coverage,uv).a);")
    var original=post.material
    post.material=ShaderMaterial.new()
    post.material.shader=transparent
    for prop in ["SCREEN_WIDTH","RED_COMPONENT","GREEN_COMPONENT","BLUE_COMPONENT"]:
        post.material.set_shader_parameter(prop,original.get_shader_parameter(prop))
    var world=head.global_transform
    var expected=xform_rows(config.head_world)
    assert(world.is_equal_approx(expected))
    print("HEAD ",world," CAMERA ",camera.global_transform," fov=",camera.fov)
    for variant in ["head","head_post"]:
        stage("source_post")
        post.visible=variant=="head_post"
        var until=Time.get_ticks_msec()+530
        for warm in 10:await process_frame
        while Time.get_ticks_msec()<until:
            await process_frame
            RenderingServer.force_draw(false)
        RenderingServer.force_draw(false)
        var image=viewport.get_texture().get_image()
        assert(image.get_format()==Image.FORMAT_RGBA8)
        if variant=="head":
            post.material.set_shader_parameter("coverage",ImageTexture.create_from_image(image))
        if image.save_png(config.output.path_join(variant+".png"))!=OK:
            quit(2)
            return
        print("RENDERED ",variant)
    quit(0)
'''

def render(config):
    for name in ['visual.gd','project.godot']:
        shutil.copyfile(NATIVE/name,W/name)
    (W/'head.gd').write_text(RENDER,encoding='utf-8')
    (W/'config.json').write_text(json.dumps(config),encoding='utf-8')
    env=dict(os.environ)
    env.update({k:str(W) for k in ('USERPROFILE','APPDATA','LOCALAPPDATA','TEMP','TMP')})
    with (W/'capture.log').open('w') as log:
        job=subprocess.run([GODOT,'--path',W,'--script',W/'head.gd','--rendering-method',
                            'forward_plus','--rendering-driver','vulkan','--position','-32000,-32000',
                            '--disable-vsync','--',W/'config.json'],cwd=W,env=env,stdout=log,
                           stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW,timeout=75)
    report=(W/'capture.log').read_text(encoding='utf-8',errors='replace')
    if job.returncode or 'ERROR:' in report or report.count('RENDERED ')!=2:
        raise RuntimeError(report[-2400:])
    masks=[]
    for name in ['head','head_post']:
        with Image.open(W/(name+'.png')) as im:
            assert im.mode=='RGBA' and im.size==(SIZE,SIZE)
            rgba=np.asarray(im)
            mask=rgba[:,:,3]>127
            print(name,im.getbbox(),float(mask.mean()),rgba[mask,:3].mean(0))
            assert .40<mask.mean()<.85 and not (mask[[0,-1]].any() or mask[:,[0,-1]].any())
            masks.append(mask)
    assert np.array_equal(*masks)
    for name in ['head','head_post']:
        shutil.copyfile(W/(name+'.png'),OUT/(name+'.png'))
    return dict(opaque=int(masks[0].sum()),size=SIZE)

def surfaces(mesh,lite):
    for j in range(3):
        options=load_catalog()['geometry'][mesh['geometry_key']]['surfaces'][j]['lods']
        # Same complete index buffer choice as performance.bind(), before VBO quantization.
        for level in range(len(options)):
            surf=load_surface(mesh,j,level)
            if not lite or len(surf['triangles'])<=(1450 if j==0 else 475):
                break
        yield surf

def pack(parts,pose,center,distance,scale):
    vertices=[];normals=[];tex=[];colors=[];faces=[];materials=[];offset=0
    for j,s in enumerate(parts):
        xyz=s['positions']@pose.T-center
        normal=s['normals']@np.linalg.inv(pose)
        normal/=np.linalg.norm(normal,axis=1,keepdims=True)
        # Godot front faces are clockwise. Supply right-handed, counterclockwise faces.
        tri=s['triangles'][:,[0,2,1]]
        faces.append(tri+offset)
        offset+=len(xyz)
        materials.append(np.full(len(tri),j,np.uint8))
        vertices.append(xyz);normals.append(normal)
        tex.append(s['uvs']);colors.append(s['colors'])
    xyz=np.vstack(vertices)
    projected=.5+xyz[:,:2]*[1,-1]*scale/(distance-xyz[:,2:])
    assert projected.min()>0 and projected.max()<1
    return dict(positions=xyz.astype('f4'),normals=np.vstack(normals).astype('f4'),
                triangles=np.vstack(faces).astype('i4'),material=np.concatenate(materials),
                colors=np.vstack(colors).astype('f4'),uv=np.vstack(tex).astype('f4'),
                screen_uv=projected.astype('f4'),camera_z=np.float32(distance),focal=np.float32(scale),
                lod=np.asarray([s['lod'] for s in parts],np.uint8))

def wavefront(data):
    names=['skin','teeth','eyes']
    with (OUT/'head.mtl').open('w',encoding='ascii') as mat:
        for i,name in enumerate(names):
            index=data['triangles'][data['material']==i,0]
            rgb=data['colors'][index,:3]
            assert np.ptp(rgb,axis=0).max()==0
            mat.write('newmtl '+name+'\nKd %.8f %.8f %.8f\nd 1\n'%tuple(rgb[0]))
            if not i:mat.write('map_Kd head_skin.png\n')
    with (OUT/'head.obj').open('w',encoding='ascii') as obj:
        obj.write('# main.scn #767 (material culling disabled)\nmtllib head.mtl\no dealer_head_crushed\n')
        np.savetxt(obj,data['positions'],fmt='v %.8f %.8f %.8f')
        uv=data['uv'].copy()
        uv[:,1]=1-uv[:,1]
        np.savetxt(obj,uv,fmt='vt %.8f %.8f')
        np.savetxt(obj,data['normals'],fmt='vn %.8f %.8f %.8f')
        for i,name in enumerate(names):
            obj.write('usemtl '+name+'\n')
            for tri in data['triangles'][data['material']==i]+1:
                obj.write('f '+' '.join(f'{v}/{v}/{v}' for v in tri)+'\n')

def main():
    W.mkdir(parents=True,exist_ok=True)
    OUT.mkdir(exist_ok=True)
    cfg=scene_config(P/'intermediate/recovery_ref/config.json')
    main_file=path('main')
    scene=scn('main')
    nodes=scene.nodes()
    assert cfg['hashes']['main']==sha(main_file) and cfg['head']==nodes[767]['path']
    assert nodes[767]['props']['mesh']['SubResource']==465 and cfg['recovery']
    assert cfg['shots'][-1]['name']=='head_120'
    mesh=find_mesh('res://scenes/main.tscn',cfg['head'])
    full=list(surfaces(mesh,False))
    lite=list(surfaces(mesh,True))
    skin=Path(full[0]['texture']['image_path'])
    shutil.copyfile(skin,OUT/'head_skin.png')
    # Face the seated head straight on from the original observer's horizontal
    # location, removing only the tilt and offset used to see the whole room.
    m=mesh['world_transform']
    world=np.array(m[:9]).reshape(3,3)
    camera_axes=np.asarray([[0.,0.,1.],[0.,1.,0.],[-1.,0.,0.]])
    unit=np.mean(np.linalg.norm(world,axis=0))
    pose=camera_axes@world/unit
    p=np.vstack([s['positions'] for s in full])@pose.T
    center=(p.max(0)+p.min(0))/2
    pivot=np.array(m[9:])+center@camera_axes*unit
    distance=(pivot[0]-cfg['shots'][-1]['camera']['position'][0])/unit
    camera=pivot+camera_axes[2]*distance*unit
    p-=center
    scale=.467/np.abs(p[:,:2]/(distance-p[:,2:])).max()
    cfg.update(pixels=SIZE,head_world=m,view=[*camera_axes.T.ravel(),*camera],
               fov=math.degrees(2*math.atan(.5/scale)),output=W.as_posix())
    info=dict(source=main_file.relative_to(P.parent).as_posix(),sha256=sha(main_file),path=cfg['head'],mesh=465,
              texture=full[0]['texture']['source_path'],skin_sha256=sha(skin),
              materials=[scene.internal[r]['props'] for r in (461,462,463)],
              renderer='Godot Forward+ Vulkan with native source materials and seated room lights',
              view=cfg['view'],fov=cfg['fov'],pivot=pivot.tolist(),unit=unit,
              notes=['Solid eye material uses black RGB. Mask by alpha, never by RGB.',
                     'head.png uses scene lighting and environment color correction. head_post.png also uses the source screen shader.',
                     'NPZ: right, up, toward viewer. CCW faces. Source uv and projected screen_uv have V=0 at top. OBJ has V=0 at bottom.',
                     'materials 0=skin (head_skin.png), 1=teeth, 2=eyes. colors includes diffuse tint, not illumination.',
                     'distance and focal are camera_z in model units and focal length in image widths.'])
    for name,parts in [('head',full),('head_lite',lite)]:
        data=pack(parts,pose,center,distance,scale)
        np.savez_compressed(OUT/(name+'.npz'),**data)
        if name=='head':wavefront(data)
        info[name]=dict(vertices=len(data['positions']),triangles=len(data['triangles']),
                        lod=data['lod'].tolist(),faces=np.bincount(data['material']).tolist())
        print(name,info[name],flush=True)
    info['image']=render(cfg)
    info['outputs']={f.name:sha(f) for f in OUT.glob('head*') if f.is_file() and f.name!='head.json'}
    (OUT/'head.json').write_text(json.dumps(info,indent=2)+'\n',encoding='utf-8')

if __name__=='__main__':main()
