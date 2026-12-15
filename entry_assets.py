"""Project actual main.scn selection nodes through fixed views of the original camera tracks."""
from ui_source import nodes, main, P
import lenses as l
import numpy as np

def point(v,index):
    x,y,z,yaw,pitch,roll,fov=v
    c,s=np.cos(yaw),np.sin(yaw)
    t,p=np.cos(pitch),np.sin(pitch)
    a,b=np.cos(roll),np.sin(roll)
    basis=np.array([[-a*s-b*c*p,b*t,a*c-b*s*p],[b*s-a*c*p,a*t,-b*c-a*s*p],[c*t,p,s*t]])
    q=nodes[index]
    assert 'bracket selection 3d_' in q['path']
    assert q['props']['material_override']['ExtResource']==(138 if index==351 else 149)
    dx,dy,dz=basis@(q['props']['transform']['data'][9:]-v[:3])
    assert dz>0
    return np.array([dx,-dy])*120/(dz*np.tan(np.deg2rad(fov/2)))

# Off-axis crops of the authored poses. Centres are in unscaled pixels relative
# to the optical axis. Touch centres and projection constants are a single export.
bath=l.sample("14_a005")[0]
hall=l.sample("14_a004")[-1]
door=point(bath,376)
pills=point(bath,378)
entries=[
 ("BATH",1.74,(door+pills)/2,{"DOOR":door,"PILL":pills}),
 ("CORRIDOR",4.8,point(hall,377),{"BACKROOM":point(hall,377)}),
 ("FORM",2.62,point(l.sockets["HOME"],351),{"SIGN":point(l.sockets["HOME"],351)})]
lines=["#pragma once"]
for name,zoom,centre,targets in entries:
    assert np.all(abs(centre)+np.array([160,120])/zoom<=[200,120])
    lines.append("#define CROP_%s {%.7ff,%.7ff,%.7ff}"%(name,zoom,centre[0]*zoom/160,centre[1]*zoom/120))
    for k,pt in targets.items():
        px,py=np.rint([160,120]+zoom*(pt-centre)).astype(int)
        lines.append("enum { %s_X=%d, %s_Y=%d };"%(k,px,k,py))
(P/"build/entry_layout.h").write_text("\n".join(lines)+"\n")
