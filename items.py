"""Convert the NDS project's nine retopologized item meshes and slot transforms."""
from pathlib import Path
import numpy as np
root=Path(__file__).resolve().parent
from workspace_paths import N as nds
bank=nds/'nitrofs_independent_layers_release'
b=(bank/'delivery.bin').read_bytes();d=(bank/'dealer.bin').read_bytes()
assert b[:4]==b'DLV1' and d[:4]==b'DLI1'
poses=np.frombuffer(b,'<i4',offset=208+9*15*48).reshape(9,8,15,12)
home=poses[:,list(b[128:136]),-1,:]
away=np.frombuffer(d,'<i4',offset=28).reshape(9,8,12)
poses=np.stack([home,away]).astype('<f4')/4096.
assert np.all(np.isfinite(poses)) and abs(poses).max()<40
(root/'romfs/items.bin').write_bytes(poses.tobytes())
# Keep the original intake and placement keys in the same physical order as the UI.
import sys
sys.path.insert(0,str(nds/'tools'))
import pack_delivery as pd
from scipy.spatial.transform import Rotation
raw=(bank/'delivery.bin').read_bytes()
draw=np.frombuffer(raw,'<i4',offset=208,count=9*15*12).reshape(9,15,12)
place=np.frombuffer(raw,'<i4',offset=208+9*15*48).reshape(9,8,15,12)[:,list(raw[128:136])]
manager,resources=pd.item_resources()
parent=pd.world_matrix(pd.absolute_node_path(manager['itemSpawnParent']))
interaction=pd.scene_inputs()[1]['standalone managers/item interaction']['props']
assert abs(interaction['lerpDuration']-.5)<1e-5
def pose(v):
 m=np.eye(4);m[:3]=v.reshape(4,3).T;return m
lift=np.empty((2,9,8,13,12),'<i4')
for i,(_,name,_) in enumerate(pd.NAMES):
 res=resources[name]
 hand=pd.source_pose(parent,pd.vector(res['pos_inHand']),pd.vector(res['rot_inHand']),np.eye(4))
 restore=np.linalg.inv(hand)@pose(draw[i,-1]/4096)
 for side in range(2):
  suffix='_stealing' if side else ''
  dest=pd.vector(interaction['pos_hand'+suffix])
  endrot=pd.vector(interaction['rot_hand'+suffix])
  for slot in range(8):
   src=np.linalg.inv(parent)@pose(poses[side,i,slot])@np.linalg.inv(restore)
   rot=Rotation.from_matrix(src[:3,:3]).as_euler('YXZ',degrees=True)[[1,0,2]]
   for j in range(13):
    a=j/15
    m=pd.source_pose(parent,src[:3,3]*(1-a)+dest*a,rot*(1-a)+endrot*a,restore)
    lift[side,i,slot,j]=np.rint(m[:3].T.ravel()*4096)
assert np.max(abs(lift[:,:,:,0]-poses*4096))<10
assert np.array_equal(place[:,:,-1],np.rint(poses[0]*4096))
assert np.all(place[:,:,0]==draw[:,None,-1])
def ints(a):
 if a.ndim==1:return '{'+','.join(map(str,a))+'}'
 return '{'+','.join(ints(row) for row in a)+'}'
with (root/'build/item_moves.h').open('w') as out:
 for name,a in [('takeKeys',draw),('placeKeys',place),('liftKeys',lift)]:
  print('static const int '+name+''.join('[%d]'%n for n in a.shape)+'='+ints(a)+';',file=out)
