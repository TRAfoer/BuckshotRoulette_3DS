"""Resample the supplied revival skeleton at 60 Hz under the actual bathroom lights.

The isolated Godot scene rebuilds visual nodes only. No game scripts or
autoloads run, and no frame images are copied into the game.
"""
import hashlib
import json
import os
import shutil
import subprocess
from pathlib import Path
from workspace_paths import reference_godot, scene_config

from source_data import P, N, scn, path

SOURCE = P / 'support/scene'
WORK = P / 'intermediate/rescue'
SAMPLE = N / 'build/full_samples/c01_p13_a001.json'
GODOT = reference_godot()

CAPTURE = '''extends "res://visual.gd"
func dump_matrix(x):
    return [x.basis.x.x,x.basis.y.x,x.basis.z.x,x.basis.x.y,x.basis.y.y,x.basis.z.y,x.basis.x.z,x.basis.y.z,x.basis.z.z,x.origin.x,x.origin.y,x.origin.z]

func capture(tag):
    for mode in ["lit","post"]:
        post.visible=mode=="post"
        for i in 3:await process_frame
        RenderingServer.force_draw(false)
        var image=viewport.get_texture().get_image()
        var file=str(config.output).path_join(tag+"_"+mode+".png")
        if image.save_png(file)!=OK:push_error("capture failed");quit(1);return

func run():
    config=JSON.parse_string(FileAccess.get_file_as_string(OS.get_cmdline_user_args()[0]))
    source=JSON.parse_string(FileAccess.get_file_as_string(config.source_json))
    viewport=SubViewport.new()
    viewport.size=Vector2i(400,240)
    viewport.own_world_3d=true
    viewport.mesh_lod_threshold=0.0
    viewport.render_target_update_mode=SubViewport.UPDATE_ALWAYS
    root.add_child(viewport)
    reconstruct()
    viewport.positional_shadow_atlas_size=8192
    for i in 4:viewport.set_positional_shadow_atlas_quadrant_subdiv(i,Viewport.SHADOW_ATLAS_QUADRANT_SUBDIV_4)
    post.size=Vector2(400,240)
    stage("source_post")
    apply_snapshot(config.bathroom)
    camera.keep_aspect=Camera3D.KEEP_HEIGHT
    camera.position=decode(config.floor_position)
    camera.rotation_degrees=decode(config.floor_rotation)
    var root_actor=node_map[config.actor]
    var sk=node_map[config.skeleton]
    for child in sk.get_children():
        if child is MeshInstance3D and child.skin!=null:
            child.set_skeleton_path(NodePath(".."))
    root_actor.visible=false
    for p in config.hide:node_map[p].visible=false
    for i in 12:await process_frame
    await capture("room")
    # Same pixel density at centre, with additional peripheral wall
    # texels for both eyes and the full CameraShaker movement.
    var original_fov=camera.fov
    viewport.size=Vector2i(512,256)
    post.size=Vector2(512,256)
    camera.fov=rad_to_deg(2.0*atan(tan(deg_to_rad(original_fov/2.0))*256.0/240.0))
    await capture("bath")
    viewport.size=Vector2i(400,240)
    post.size=Vector2(400,240)
    camera.fov=original_fov
    root_actor.visible=true
    var animation=Animation.new()
    for k in config.clip:
        if k.begins_with("tracks/") or k=="length":animation.set(k,decode(config.clip[k]))
    var poses=[]
    for tick in int(config.duration)+1:
        for track in animation.get_track_count():
            var bone=sk.find_bone(animation.track_get_path(track).get_subname(0))
            if animation.track_get_type(track)==Animation.TYPE_ROTATION_3D:
                sk.set_bone_pose_rotation(bone,animation.rotation_track_interpolate(track,tick/60.0))
            else:
                sk.set_bone_pose_position(bone,animation.position_track_interpolate(track,tick/60.0))
        var pose=[]
        for i in sk.get_bone_count():pose.append(dump_matrix(sk.get_bone_global_pose(i)))
        poses.append(pose)
        if float(tick) in config.photos:await capture(str(tick))
    var file=FileAccess.open(str(config.output).path_join("poses.json"),FileAccess.WRITE)
    file.store_string(JSON.stringify({"poses":poses,"world":dump_matrix(sk.global_transform),"camera":dump_matrix(camera.global_transform),"fov":camera.fov,"tracks":animation.get_track_count()}))
    file.close()
    print("RESCUE DONE ",poses.size()," poses")
    quit(0)
'''

def digest(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()

def reference(force=False):
    WORK.mkdir(parents=True,exist_ok=True)
    inputs=[Path(__file__),SOURCE/'godot/visual.gd',SOURCE/'godot/project.godot',
            SOURCE/'main.json',path('main'),SAMPLE]
    hashes={f.name:digest(f) for f in inputs}
    cfg=scene_config(SOURCE/'main.json')
    hashes['source']=digest(Path(cfg['source_json']))
    file=WORK/'source.json'
    if not force and file.exists():
        report=json.loads(file.read_bytes())
        if report['inputs']==hashes and all((WORK/n).is_file() and digest(WORK/n)==h for n,h in report['outputs'].items()):
            return report
    scene=scn('main')
    nodes=scene.nodes()
    intro=nodes[12]['props']
    assert intro['smokerdude_revival']['NodePath']=='../../'+nodes[353]['path']
    assert intro['animator_smokerdude']['NodePath']=='../../'+nodes[361]['path']
    clip=scene.internal[131]['props']
    assert clip['resource_name']=='revive player' and not clip.get('loop_mode')
    duration=round(60*clip['length'])
    assert duration==208
    photos=sorted(set(range(0,duration,8))|{duration})
    bathroom=next(q for q in cfg['shots'] if q['name']=='bathroom')
    cfg.update(clip=clip,photos=photos,duration=duration,bathroom=bathroom,
               floor_position=intro['pos_floor'],floor_rotation=intro['rot_floor'],
               hide=[nodes[n]['path'] for n in (1437,376,377,378,379)],actor=nodes[353]['path'],
               skeleton=nodes[355]['path'],output=WORK.as_posix())
    (WORK/'config.json').write_text(json.dumps(cfg))
    for f in ('visual.gd','project.godot'):
        shutil.copyfile(SOURCE/'godot'/f,WORK/f)
    (WORK/'capture.gd').write_text(CAPTURE,encoding='utf8')
    env=dict(os.environ,**{k:str(WORK) for k in ('APPDATA','LOCALAPPDATA','USERPROFILE','TMP','TEMP')})
    with (WORK/'capture.log').open('w') as fp:
        job=subprocess.run([GODOT,'--path',WORK,'--script','res://capture.gd',
            '--rendering-method','forward_plus','--rendering-driver','vulkan',
            '--position','-32000,-32000','--disable-vsync','--',WORK/'config.json'],
            creationflags=subprocess.CREATE_NO_WINDOW,cwd=WORK,env=env,
            stdout=fp,stderr=subprocess.STDOUT,timeout=120)
    log=(WORK/'capture.log').read_text(encoding='utf8')
    assert not job.returncode and 'RESCUE DONE' in log and 'ERROR:' not in log,log[-2000:]
    names=[f'{tag}_{mode}.png' for tag in ['room','bath',*photos] for mode in ('lit','post')]
    report=dict(renderer=log.splitlines()[0],inputs=hashes,photos=photos,
                outputs={n:digest(WORK/n) for n in ['poses.json',*names]})
    file.write_text(json.dumps(report,indent=2)+'\n')
    return report

if __name__=='__main__':
    print(reference(True)['renderer'])
