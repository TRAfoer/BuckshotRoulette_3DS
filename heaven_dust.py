"""Recover the original emitter and Godot's defaults. Write no particle frames."""
from pathlib import Path
import hashlib
import itertools
import json
import os
import subprocess

import numpy as np
from source_data import P, N, RAW, Bin, scn, path
from full_deform import matrix

WORK=P/'intermediate/heaven'
SCRIPT="""extends SceneTree
func _initialize():
 var material=ParticleProcessMaterial.new()
 var emitter=GPUParticles3D.new()
 var mesh=SphereMesh.new()
 var f=FileAccess.open("res://heaven_dust_defaults.json",FileAccess.WRITE)
 f.store_string(JSON.stringify({"life":emitter.lifetime,"freq":emitter.fixed_fps,"spread":material.spread,"dir":[material.direction.x,material.direction.y,material.direction.z],"mesh_radius":mesh.radius,"mesh_height":mesh.height,"local":emitter.local_coords}))
 f.close()
 emitter.free()
 quit()
"""

def defaults():
    WORK.mkdir(parents=True,exist_ok=True)
    (WORK/'project.godot').write_text('config_version=5\n[application]\nconfig/name="Heaven UI"\n')
    (WORK/'heaven_dust_defaults.gd').write_text(SCRIPT)
    env=dict(os.environ,APPDATA=str(WORK),LOCALAPPDATA=str(WORK),USERPROFILE=str(WORK),TMP=str(WORK),TEMP=str(WORK))
    exe=next((N.parent/'vendor/godot4.1').glob('*_console.exe'))
    subprocess.run([exe,'--headless','--path',WORK,'--log-file',WORK/'heaven_dust.log','--script',
                    'res://heaven_dust_defaults.gd'],check=True,env=env,creationflags=subprocess.CREATE_NO_WINDOW,timeout=25)
    return json.loads((WORK/'heaven_dust_defaults.json').read_bytes())

def source():
    s=scn('heaven')
    node=s.nodes()[92]
    assert node['type']=='GPUParticles3D'
    params=node['props']
    p=s.ext[params['process_material']['ExtResource']]['path']
    resource=next((RAW/'.godot/exported').glob('*/*-'+Path(p).stem+'.res'))
    mat=Bin(resource).parse().internal[-1]['props']
    mesh=s.internal[params['draw_pass_1']['SubResource']]
    shader=s.internal[mesh['props']['material']['SubResource']]
    assert mesh['type']=='SphereMesh'
    assert shader['props']['albedo_color']['data']==[0,0,0,1]
    assert mat['emission_shape']==3 and mat['scale_min']==mat['scale_max']
    assert mat['initial_velocity_min']==mat['initial_velocity_max']
    return params,mat,resource

def possible(view,corners):
    # Conservative two-eye hull of the entire emitter, not just this seed.
    x,y,z=((corners-view['position'])@np.asarray(view['basis']).reshape(3,3).T).T
    return min(z)<0 and all(max(p-q*z)>-.2 for p,q in ((x,1.10),(-x,1.10),(y,.66),(-y,.66)))

def build():
    cfg=defaults()
    node,mat,resource=source()
    assert cfg['dir']==[1,0,0] and not cfg['local'] and cfg['life']==1 and cfg['freq']==30
    assert cfg['mesh_height']==2*cfg['mesh_radius']
    assert mat['gravity']['data'][1:]==[0,0]
    transform=matrix(node['transform']['data'])[:3]
    extent=np.array(mat['emission_box_extents']['data'])
    radius=cfg['mesh_radius']*mat['scale_max']
    speed=mat['initial_velocity_max']
    gravity=mat['gravity']['data'][0]
    bound=np.abs(transform[:,:3])@abs(extent)+radius+speed
    corners=np.array(list(itertools.product(*zip(transform[:,3]-bound+[gravity/2,0,0],transform[:,3]+bound))))
    fly=N/'build/full_samples/c03_p01_a004.json'
    camera=json.loads(fly.read_bytes())['camera_frames']
    end=5*(max(i for i,v in enumerate(camera) if possible(v,corners))+2)
    assert end<816
    def literal(a):
        return '{'+','.join(literal(s) for s in a)+'}' if np.ndim(a) else format(a,'.9g')
    h=['#pragma once','enum { HV_FX_COUNT=%d, HV_FX_FPS=%d, HV_FX_END=%d, HV_FX_RADIUS=%d };' %
       (node['amount'],cfg['freq'],end,round(radius*512)),
       'static const float hvFxBox[3]='+literal(extent)+';',
       'static const float hvFxWorld[3][4]='+literal(transform)+';',
       'static const float hvFxSpeed='+literal(speed)+',hvFxFall='+literal(gravity/2)+';']
    a=(np.arange(128)+.5)/64-1
    theta=a*np.deg2rad(cfg['spread'])
    h.append('static const float hvFxAngle[128][2]='+literal(np.c_[np.sin(theta),np.cos(theta)])+';')
    out=P/'build/heaven_dust.h'
    out.write_text('\n'.join(h)+'\n')
    sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
    meta=dict(defaults=cfg,emitter=node,process=mat,fly_end=end,header=sha(out),
              sources={p.relative_to(P.parent).as_posix():sha(p) for p in (resource,path('heaven'),fly)})
    (P/'build/heaven_dust.json').write_text(json.dumps(meta,indent=2)+'\n')
    print('heaven particles:',node['amount'],'radius',radius,'last possible scene tick',end)

if __name__=='__main__':build()
