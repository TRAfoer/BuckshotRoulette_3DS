"""Project the production model matrices through the original Godot cameras."""
import json
import os
from pathlib import Path
import re
import struct
import subprocess
import sys
import tempfile

import numpy as np

P = Path(__file__).resolve().parents[1]
NDS = P.parent / 'NDS/nds_first_person_test'
SHARED = P / 'shared/nds_first_person_test'
sys.path[:0] = [str(P), str(NDS / 'tools')]
from dealer_hit_policy import BARREL, BARREL_RIM, FLASH_LIGHT, center_self_aim
from use_policy import native
from lenses import sockets, pan

# Citro3D stores vector components in w,z,y,x order. Only replace its data
# type. The framing, clip sampler, camera, timing and stereo are actual C code.
HOST = r"""
#include "game.h"
#include "build/native.h"
#include "stereo.h"
typedef union {struct {float w,z,y,x;};float c[4];} TestRow;
typedef struct {TestRow r[4];} C3D_Mtx;
#include "table_pose.h"
int main(void){
 (void)setup;(void)update;
 for(int run=0;run<6;run++)for(unsigned t=0;t<442;t++){
  Game g={.screen=ACT,.now=t,.origin=0};
  g.action.kind=PLAY_ACTION_SHOT;
  g.action.actor=g.action.target=run<2?GP_PLAYER:GP_DEALER;
  g.event.shell=run==1||run==3?GP_LIVE:GP_BLANK;
  g.resolved=t>=impact(&g);
  g.dealerCarry=run>=4;
  if(run==5)g.screen=THINK;
  C3D_Mtx m[NUM_MODELS]={0};
  for(int i=0;i<NUM_MODELS;i++)for(int k=0;k<4;k++)m[i].r[k].c[3-k]=1;
  tableAction(&g,m);
  Lens view=gameplayLens(&g);
  float shift=overheadRetreat(&g);
  m[15]=m[1];
  shiftTableModel(m,-shift);
  float lower=m[1].r[0].w;
  if(lower!=m[15].r[0].w)return 2;
  shiftTableModel(m,shift);
  for(int k=0;k<3;k++){
   C3D_Mtx a=m[k?12+k:1];
   for(int i=0;i<3;i++)for(int j=0;j<4;j++)printf("%.9g ",a.r[i].c[3-j]);
  }
  printf("%.9g %.9g %.9g %.9g %.9g %.9g %.9g ",view.cam.eye.x,view.cam.eye.y,view.cam.eye.z,
         view.cam.yaw,view.cam.pitch,view.cam.roll,view.fov);
  for(int j=0;j<3;j++)printf("%.9g ",stereoStrength(&g,j*.5f));
  printf("%.9g %.9g\n",stereoFocus(&g,&view),m[1].r[0].w-lower);
 }
}
"""

def run_host():
    with tempfile.TemporaryDirectory(dir=P/'intermediate', prefix='pose_') as tmp:
        source = Path(tmp)/'camera.c'
        source.write_text(HOST)
        exe = Path(tmp)/'camera.exe'
        c = SHARED/'source_playable'
        subprocess.run(['gcc','-std=c11','-O2','-Wall','-Wextra','-Werror','-I'+str(P),'-I'+str(c),
                        source,c/'play_session.c',SHARED/'source_items_v15/gameplay_core.c','-o',exe,'-lm'],
                       cwd=P, env=dict(os.environ,TEMP=tmp,TMP=tmp,TMPDIR=tmp), check=True)
        raw = subprocess.check_output([exe],cwd=P)
    data = np.fromstring(raw.decode(), sep=' ').reshape(6,442,48)
    assert np.isfinite(data).all()
    return data[:,:,:36].reshape(6,442,3,3,4),data[:,:,36:43],data[:,:,43:46],data[:,:,46],data[:,:,47]

def matrix(values):
    m = np.eye(4)
    m[:3,:3] = np.asarray(values[:9]).reshape(3,3)
    m[:3,3] = values[9:]
    return m

def project(p, view):
    x,y = np.cos(view[4]),np.sin(view[4])
    assert abs(view[3])+abs(view[5]) < 1e-6
    basis = np.array([[0,0,1],[-y,x,0],[-x,-y,0]])
    u,v,w = basis@(p-view[:3])
    f = 120/np.tan(np.deg2rad(view[6]/2))
    return np.array([200-f*u/w,120+f*v/w,-w]),basis

def pad_check(m,retreat,views,levels,focus):
    # Read the actual packed LCD geometry and hierarchy. Do not infer
    # coverage from the single compositional marker used on the upper LCD.
    b = json.loads((P/'build/banks.json').read_bytes())['banks']['table']
    raw = (P/'romfs/scenes.bin').read_bytes()
    pad = int(re.search(r'#define CAM_PAD (\d+)',(P/'build/route.h').read_text())[1])
    scale = float(re.search(r'posScale=([\d.]+)',(P/'build/banks.h').read_text())[1])
    first,n = struct.unpack_from('<II',raw,b['offset']+32*(pad-b['first'])+24)
    off = b['offset']+b['poses']*32
    batches = np.frombuffer(raw,'<u4',5*n,off+20*first).reshape(-1,5)
    off += b['batches']*20
    points = np.frombuffer(raw,'<i2',b['vbo']//2,off).reshape(-1,8)[:,:3]*scale
    ix = np.frombuffer(raw,'<u2',b['indices'],off+b['vbo'])
    parts = [[],[],[]]
    for _,flag,actor,size,start in batches:
        if actor!=1 or flag&24: continue
        cut = flag>>8 if flag&64 else size
        parts[int(bool(flag&32))].append(ix[start:start+cut])
        if cut<size: parts[2].append(ix[start+cut:start+size])
    groups = [points[np.concatenate(a)].reshape(-1,3,3) for a in parts]
    assert all(len(g)>0 for g in groups)
    low,frustum,diffs,edge = [],[],[],[]
    pad = sockets['PAD']
    f = 120/np.tan(np.deg2rad(pad[6]/2))
    for t in range(40,260):
        tris = np.concatenate([points@m[0,t,i,:,:3].T+m[0,t,i,:,3] for i,points in enumerate(groups)])
        up = tris.reshape(-1,3)-views[0,t,:3]
        x,y = np.cos(views[0,t,4]),np.sin(views[0,t,4])
        u,v,z = np.array([[0,0,1],[-y,x,0],[x,y,0]])@up.T
        fl = 120/np.tan(np.deg2rad(views[0,t,6]/2))
        d = 3*levels[0,t,2]*(focus[0,t]/z-1)
        mask = (z>.05)&(np.abs(v*fl/z)<=120)&(np.abs(u*fl/z)<=200+abs(d)*.5)
        diffs.append(max(abs(d[mask]),default=0))
        tris[:,:,0] -= retreat[0,t]
        q = tris.reshape(-1,3)-pad[:3]
        xy = q[:,[2,0]]*[1,-1]*f/(-q[:,1:2])+[160,120]
        frustum.append(xy[:,1].min())
        if tris[:,:,1].min()<-.56:
            low.append([t,np.max(tris[:,:,0][tris[:,:,1]<-.56])])
            a = tris.reshape(-1,3)
            b = tris[:,[1,2,0]].reshape(-1,3)
            cross = (a[:,1]<-.56) & (b[:,1]>=-.56)
            a,b = a[cross],b[cross]
            x = a[:,0]+(b[:,0]-a[:,0])*(-.56-a[:,1])/(b[:,1]-a[:,1])
            if len(x):edge.append([t,max(x)])
    # Packed surface is y=-.571, front trim x=-13.083. Check both
    # vertices below it and all triangle edges intersecting the plane.
    limit = max(x for _,x in low+edge)
    assert limit < -13.1,limit
    assert min(frustum[68-40:238-40]) >= 240
    assert np.max(abs(np.diff(retreat[0])))<.31
    assert np.max(diffs)<8.1,max(diffs)
    np.testing.assert_array_equal(retreat[2:],0)
    np.testing.assert_array_equal(retreat[1,170:],0)
    np.testing.assert_allclose(retreat[1,:170],retreat[0,:170])
    print('pad',sum(map(len,groups)),'triangles, max below-desk x',round(limit,4),
          'max visible vertex disparity',round(max(diffs),4))

def check():
    m,views,levels,focus,retreat = run_host()
    raw = P/'support/walk/intermediate/raw.json'
    base = {d['path']:np.array(d['world']).T for d in json.loads(raw.read_bytes())['views'][0]['draws']}
    anchor = np.r_[base[BARREL]@np.r_[BARREL_RIM,1],1]
    own = native('c01_p24_a016')
    dealer = native('c01_p24_a007')
    track = pan(sockets['HOME'],sockets['ENEMY'])
    prev = np.asarray([project(v@anchor,c)[0] for v,c in zip(m[0,:,0],views[0])])
    print('player hold',prev[150])
    np.testing.assert_allclose(prev[150],[200,231.25,.85],atol=.002)
    # Use the provided visual reference projection, not a second copy of the
    # rendering code. Odd 60 Hz ticks are the authored 30 Hz samples here.
    idx = own['mesh_paths'].index(BARREL)
    errors = []
    for t in range(15,183,2):
        camera = track[max(0,min(36,t-45))]
        np.testing.assert_allclose(views[0,t],camera,atol=2e-6)
        _,basis = project(m[0,t,0]@anchor,camera)
        frame = dict(seconds=t/60,camera=dict(position=camera[:3],basis=basis,fov=camera[6]),
                     actors=[],scenery_actors=[dict(mesh_paths=[BARREL],states=[dict(own['mesh_frames'][(t-15)//2][idx])])],
                     effects=dict(node_properties={FLASH_LIGHT:dict(global_transform=dict(data=np.r_[np.eye(3).ravel(),0,0,0]))}))
        center_self_aim(frame)
        target = (np.asarray(frame['self_aim']['screen'])-[128,96])*1.25+[200,120]
        errors.append(abs(prev[t,:2]-target).max())
    assert max(errors)<.003,max(errors)
    np.testing.assert_allclose(m[0,:170],m[1,:170])
    np.testing.assert_allclose(m[1,170:],np.broadcast_to(np.eye(4)[:3],m[1,170:].shape))
    assert np.max(abs(m[0,182]-m[0,183]))<.0001
    assert np.max(abs(m[0,314]-m[0,315]))<.0001
    assert np.max(abs(m[2,269]-m[2,270]))<.0001
    assert np.max(abs(m[3,245]-m[3,246]))<.0001
    assert np.max(abs(m[2,401]-m[2,402]))<.0001
    for t in range(126,246):
        f = dealer['mesh_frames'][min((t-126)//2,len(dealer['mesh_frames'])-1)]
        if not (t-126)%2:
            expected = matrix(f[dealer['mesh_paths'].index(BARREL)]['world_transform'])@np.r_[BARREL_RIM,1]
            np.testing.assert_allclose(m[2,t,0]@anchor,expected[:3],atol=1e-5)
    np.testing.assert_allclose(m[2,371],m[4,54],atol=.0001)
    np.testing.assert_allclose(m[2,371],m[5,0],atol=.0001)
    np.testing.assert_allclose(m[4,54:126],np.broadcast_to(m[2,371],m[4,54:126].shape),atol=.0001)
    np.testing.assert_allclose(m[4,126:270],m[2,126:270],atol=.0001)
    np.testing.assert_allclose(m[5,:27],m[2,402:429],atol=.0001)
    for step in [0,1,2]:
        disparity = 3*levels[0,:,step]*(focus[0]/prev[:,2]-1)
        assert max(abs(disparity[70:226]))<=8.1
        delta = disparity[150]*.5
        print('slider',step*.5,'projected x',np.round(200+np.array([-delta,delta]),4))
    np.testing.assert_array_equal(levels[:,:,0],0)
    np.testing.assert_allclose(levels[:,:,1]*2,levels[:,:,2],atol=1e-6)
    np.testing.assert_array_equal(levels[2:,:,2],1)
    print('max source error',max(errors),'px')
    pad_check(m,retreat,views,levels,focus)

if __name__ == '__main__':
    check()
