"""Bake the two original intro door and leg tracks on the camera's 60 Hz clock."""
import json
import math
import numpy as np
from source_data import N, P, scn

scene = scn('main')
nodes = {n['path']: n['props'] for n in scene.nodes()}
player = 'intro parent/animator_intro'
library = nodes[player]['libraries']['']['SubResource']
clips = scene.internal[library]['props']['_data']
assert 'transform' not in nodes['intro parent']  # intro-local is already world space
HZ = 60


def matrix(raw):
    # Both collected transforms and the binary scene store basis rows, then XYZ.
    m = np.eye(4)
    m[:3,:3] = np.reshape(raw[:9], (3,3))
    m[:3,3] = raw[9:]
    return m


def rotation(euler):
    # These are Godot value tracks in radians. Interpolate Euler components,
    # then build a YXZ basis. Interpolating matrix elements would shear the door.
    cx,cy,cz = np.cos(euler)
    sx,sy,sz = np.sin(euler)
    return (np.array([[cy,0,sy],[0,1,0],[-sy,0,cy]]) @
            np.array([[1,0,0],[0,cx,-sx],[0,sx,cx]]) @
            np.array([[cz,-sz,0],[sz,cz,0],[0,0,1]]))


def channel(animation, name, discrete=False):
    key = next(k[:-4] for k,v in animation.items() if k.endswith('/path') and v['NodePath']==name)
    assert animation[key+'enabled'] and animation[key+'type']=='value'
    keys = animation[key+'keys']
    assert keys['update']==int(discrete) and animation[key+'interp']==1
    assert all(t==1 for t in keys['transitions']['data'])
    times = np.asarray(keys['times']['data'])*HZ
    # Remove float32 roundoff only on keys exactly on a tick. Preserve the
    # sub-tick endpoints of the authored door swings and foot retractions.
    times = np.where(abs(times-times.round())<1e-5,times.round(),times)
    if discrete:
        assert keys['values']==[False,True] and times[0]==0
        return math.ceil(times[1])
    return times,np.array([v['data'] for v in keys['values']])


def sequence(animation, name, moving):
    initial = matrix(nodes['intro parent/'+name]['transform']['data'])
    scale = np.linalg.norm(initial[:3,:3],axis=0)
    assert np.linalg.det(initial[:3,:3])>0
    angles = channel(animation,name+':rotation')
    position = channel(animation,name+':position') if moving else None
    times = np.concatenate([angles[0],position[0]]) if moving else angles[0]
    first,last = math.floor(min(times)),math.ceil(max(times))
    frames = []
    for tick in range(first,last+1):
        def sample(curve):
            return np.array([np.interp(tick,curve[0],v) for v in curve[1].T])
        pose = initial.copy()
        pose[:3,:3] = rotation(sample(angles))*scale
        if moving:
            pose[:3,3] = sample(position)
        frames.append(pose.astype('<f4'))
    return first,frames


def at(seq,tick):
    first,frames = seq
    return frames[max(0,min(tick-first,len(frames)-1))]


def bake(tag,clip,source,door,child):
    anim = scene.internal[clips[clip]['SubResource']]['props']
    swing = sequence(anim,door,False)
    leg = sequence(anim,'player leg',True)
    show = channel(anim,'player leg:visible',discrete=True)
    # The independently sampled 12 Hz Godot scene includes the door's child
    # geometry. Check both parts and the leg, including held poses at each end.
    ref = json.loads((N/'build/full_samples'/('c01_p14_a'+source+'.json')).read_bytes())
    assert ref['clip']==clip and ref['player_path']==player and ref['source_speed_scale']==1
    assert math.isclose(ref['duration'],anim['length']) and ref['fps']==12
    paths = ['intro parent/'+p for p in (door,door+'/'+child,'player leg')]
    indices = [ref['mesh_paths'].index(p) for p in paths]
    local = matrix(nodes[paths[1]]['transform']['data'])
    assert ref['frame_count']==len(ref['mesh_frames'])==len(ref['times_seconds'])
    errors = np.zeros(3)
    for t,meshes in zip(ref['times_seconds'],ref['mesh_frames']):
        tick = round(t*HZ)
        root = at(swing,tick)
        expected = (root,root@local,at(leg,tick))
        for j,(idx,m) in enumerate(zip(indices,expected)):
            mesh = meshes[idx]
            assert mesh['visible']==(j!=2 or tick>=show)
            errors[j] = max(errors[j],np.max(np.abs(m-matrix(mesh['world_transform']))))
    assert np.max(errors)<2e-5,(clip,errors)
    print(clip,'samples',ref['frame_count'],'max errors (door/child/leg)',errors,
          'tick ranges',[(i,i+len(a)-1) for i,a in (swing,leg)],'visible from',show)
    return tag,swing,leg,show


def literal(f):
    s = format(float(f),'.9g')
    return s+'f' if '.' in s or 'e' in s else s+'.0f'


def generate():
    takes = [bake('Bath','camera exit bathroom','004','bathroom door','Cube_114'),
             bake('Back','camera enter backroom','003','backroom door','Cube_121')]
    lines = ['#pragma once','// Local to world, affine 3x4 rows, one key per 1/60 second.',
             'typedef struct {unsigned first,count;const float (*rows)[12];} KickSequence;',
             'typedef struct {KickSequence door,leg;unsigned visible;} KickClip;']
    for tag,swing,leg,show in takes:
        entries = []
        for part,(first,frames) in (('Door',swing),('Leg',leg)):
            name = 'kick'+tag+part
            lines.append('static const float '+name+'[][12]={')
            for m in frames:
                lines.append(' {'+','.join(map(literal,m[:3].flat))+'},')
            lines.append('};')
            entries.append('{%d,%d,%s}'%(first,len(frames),name))
        lines.append('static const KickClip kick%s={%s,%d};'%(tag,','.join(entries),show))
    (P/'build/kickoff.h').write_text('\n'.join(lines)+'\n',encoding='ascii')


if __name__=='__main__':
    generate()
