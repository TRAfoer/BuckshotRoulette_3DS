"""Protect narrow seams on the exact closed-item slot, delivery and lift paths."""
from pathlib import Path
import json,re
import numpy as np
from numba import njit
from functools import lru_cache

@njit
def mark(xy,z,mask,bits,near,snap,depth,owner):
    h,w=depth.shape
    scale=(2**bits-1)/(1/near-1/4000.)
    depth.fill(-1.)
    owner.fill(-1)
    left=w;right=-1;top=h;bottom=-1
    for i in range(len(z)):
        if min(z[i,0],z[i,1],z[i,2])<=0:continue
        a,b,c=xy[i]
        x0=max(0,int(np.ceil(min(a[0],b[0],c[0])-.5)))
        x1=min(w-1,int(np.floor(max(a[0],b[0],c[0])-.5)))
        y0=max(0,int(np.ceil(min(a[1],b[1],c[1])-.5)))
        y1=min(h-1,int(np.floor(max(a[1],b[1],c[1])-.5)))
        if x1<x0 or y1<y0:continue
        left=min(left,x0);right=max(right,x1);top=min(top,y0);bottom=max(bottom,y1)
        ex=b[0]-a[0];ey=b[1]-a[1];fx=c[0]-a[0];fy=c[1]-a[1]
        area=ex*fy-ey*fx
        if abs(area)<1.e-11:continue
        for y in range(y0,y1+1):
            for x in range(x0,x1+1):
                dx=x+.5-a[0];dy=y+.5-a[1]
                u=(dx*fy-dy*fx)/area
                v=(dy*ex-dx*ey)/area
                if u<0 or v<0 or u+v>1:continue
                d=(1-u-v)*z[i,0]+u*z[i,1]+v*z[i,2]
                if d>1/near:continue
                if snap:d=np.floor((d-1/4000.)*scale)
                if d>=depth[y,x]:
                    depth[y,x]=d
                    owner[y,x]=i
    for y in range(top,bottom+1):
        for x in range(left,right+1):
            if owner[y,x]>=0:mask[owner[y,x]]=True

@lru_cache(None)
def inputs():
    root=Path(__file__).resolve().parent
    text=(root/'build/lenses.h').read_text()
    names=text.split('enum Socket {')[1].split('}')[0].split(',')
    rows=text.split('static const Lens sockets[]={')[1].split('};')[0].strip().splitlines()
    cams=dict(zip(names,[np.array(list(map(float,re.findall(r'[-+0-9.e]+',line)))) for line in rows],strict=True))
    moves=(root/'build/item_moves.h').read_text()
    def get(key):
        v=moves.split(key,1)[1].split('=',1)[1].split(';',1)[0]
        return np.array(json.loads(v.replace('{','[').replace('}',']')))/4096.
    return (cams,np.fromfile(root/'romfs/items.bin','<f4').reshape(2,9,8,4,3),
            get('takeKeys'),get('placeKeys'),get('liftKeys'))

def interpolate(keys):
    keys=keys.reshape(-1,4,3)
    for i,key in enumerate(keys):
        yield 2*i,key
        if i+1<len(keys):yield 2*i+1,(key+keys[i+1])*.5

def cameras(item,detail):
    c,slots,take,place,lift=inputs()
    for side,pad in enumerate(('S_PAD','S_DONOR')):
        for slot,m in enumerate(slots[side,item]):
            pose=m.copy()
            if detail:pose[3,1]+=.05
            for name in (pad,'S_HOME','S_ENEMY','S_STEAL','S_CASE','S_LEFT_GRID','S_RIGHT_GRID'):
                yield pose,c[name],name
            if not detail:continue
            for t,p in interpolate(lift[side,item,slot]):
                cam=c['S_STEAL'] if side else c['S_HOME']+(c['S_ENEMY']-c['S_HOME'])*(1-t/36)**5
                yield p,cam,'lift'
                yield p,c[pad],pad
    if detail:
        for keys in (take[item],*place[item]):
            for _,p in interpolate(keys):
                yield p,c['S_CASE'],'S_CASE'
                yield p,c['S_PAD'],'S_PAD'

def protect(triangles,item,level):
    seen=np.zeros(len(triangles),bool)
    depth=np.empty((240,400))
    owner=np.empty((240,400),np.int32)
    for pose,cam,name in cameras(item,level):
        lower=name in ('S_PAD','S_DONOR')
        x,y,z,yaw,pitch,roll,fov=cam
        c,u,a=np.cos([yaw,pitch,roll])
        s,v,b=np.sin([yaw,pitch,roll])
        basis=np.array([[-a*s-b*c*v,b*u,a*c-b*s*v],[b*s-a*c*v,a*u,-b*c-a*s*v],[c*u,v,s*u]])
        q=(triangles@pose[:3]+pose[3]-cam[:3])@basis.T
        if q[:,:,2].max()<.05:continue
        inv=1/np.maximum(q[:,:,2],1.e-5)
        w=320 if lower else 400
        uv=q[:,:,:2]*inv[:,:,None]*[1,-1]*(120/np.tan(np.deg2rad(fov/2)))+[w/2,120]
        if uv[:,:,0].max()<-5 or uv[:,:,0].min()>w+5 or uv[:,:,1].max()<-5 or uv[:,:,1].min()>245:continue
        focus=6.5 if name=='S_CASE' else 10.
        for sign in ([0] if lower else [0,1,-1]):
            eye=uv.copy()
            eye[:,:,0]+=sign*1.5*(focus*inv-1)
            # Guard both exact pixel centres and snapped subpixel edges.
            for snap in (False,True):
                points=np.rint(eye*16)/16 if snap else eye
                mark(points,inv,seen,16 if lower else 24,3.2 if lower else .05,snap,depth[:,:w],owner[:,:w])
    return seen
