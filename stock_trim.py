"""Offline visibility audit for rigid (closed) inventory items.

All positions below are decoded *after* quantization and assembled in the
coordinate system of a single item. No other item, hand or table can hide
a face here. Animated use models are independent of this data.
"""
import numpy as np
from numba import njit

# Include the six principal views and the diagonals along with a spherical
# Fibonacci lattice. A second, offset lattice only uses retained occluders.
def directions(n,phase):
    i=np.arange(n)+.5
    z=1-2*i/n
    phi=i*(np.pi*(3-np.sqrt(5)))+phase
    r=np.sqrt(1-z*z)
    axes=np.indices((3,3,3)).reshape(3,-1).T-1
    dirs=np.vstack([axes[axes.any(1)],np.column_stack([r*np.cos(phi),r*np.sin(phi),z])])
    dirs/=np.linalg.norm(dirs,axis=1,keepdims=True)
    roll=np.eye(3)[np.argmin(abs(dirs),axis=1)]
    x=np.cross(roll,dirs)
    x/=np.linalg.norm(x,axis=1,keepdims=True)
    return np.stack([x,np.cross(dirs,x),dirs],axis=2)

def probes(n):
    # Include corners, edge midpoints and the interior. Pull inwards very
    # slightly to avoid depending on the tie convention at a shared edge.
    bary=np.array([(i,j,n-i-j) for i in range(n+1) for j in range(n+1-i)],float)/n
    return np.vstack([[1/3]*3,.9985*bary+.0005])

@njit
def visible(t,keep,occluders,views,samples,eps):
    # Accelerate ray/triangle queries by binning all blockers in the same
    # orthographic projection. No screen resolution or texel rounding.
    grid=24
    count=len(t)
    links=np.empty((grid*grid,count),np.int32)
    lengths=np.empty(grid*grid,np.int32)
    proj=np.empty((count,3,3))
    coeff=np.empty((count,7))
    for view in views:
        lengths.fill(0)
        for i in range(count):
            for j in range(3):
                for k in range(3):
                    proj[i,j,k]=grid*(.5+t[i,j,0]*view[0,k]+t[i,j,1]*view[1,k]+t[i,j,2]*view[2,k])
            if not occluders[i]:continue
            x,y,z=proj[i,0]
            a=proj[i,1,0]-x;b=proj[i,1,1]-y
            c=proj[i,2,0]-x;d=proj[i,2,1]-y
            det=a*d-b*c
            if abs(det)<1.e-12:continue
            coeff[i,0]=d/det;coeff[i,1]=-c/det
            coeff[i,2]=-b/det;coeff[i,3]=a/det
            coeff[i,4]=proj[i,1,2]-z;coeff[i,5]=proj[i,2,2]-z
            coeff[i,6]=max(z,proj[i,1,2],proj[i,2,2])
            for v in range(int(min(y,y+b,y+d)),int(max(y,y+b,y+d))+1):
                for u in range(int(min(x,x+a,x+c)),int(max(x,x+a,x+c))+1):
                    cell=v*grid+u
                    links[cell,lengths[cell]]=i
                    lengths[cell]+=1
        for i in range(count):
            if keep[i]:continue
            for f in samples:
                x=f[0]*proj[i,0,0]+f[1]*proj[i,1,0]+f[2]*proj[i,2,0]
                y=f[0]*proj[i,0,1]+f[1]*proj[i,1,1]+f[2]*proj[i,2,1]
                z=f[0]*proj[i,0,2]+f[1]*proj[i,1,2]+f[2]*proj[i,2,2]+grid*eps
                cell=int(y)*grid+int(x)
                for index in range(lengths[cell]):
                    j=links[cell,index]
                    if i==j or coeff[j,6]<=z:continue
                    dx=x-proj[j,0,0];dy=y-proj[j,0,1]
                    u=dx*coeff[j,0]+dy*coeff[j,1]
                    if u<0 or u>1:continue
                    v=dx*coeff[j,2]+dy*coeff[j,3]
                    if v<0 or u+v>1:continue
                    if proj[j,0,2]+u*coeff[j,4]+v*coeff[j,5]>z:break
                else:
                    keep[i]=True
                    break

def survivors(triangles):
    xyz=np.asarray(triangles,dtype=float)
    mid=(xyz.max((0,1))+xyz.min((0,1)))*.5
    scale=2.01*np.linalg.norm(xyz-mid,axis=2).max()
    unit=np.ascontiguousarray((xyz-mid)/scale)
    assert np.isfinite(unit).all() and np.linalg.norm(unit,axis=2).max()<.5
    keep=np.zeros(len(xyz),bool)
    visible(unit,keep,np.ones_like(keep),directions(96,0),probes(2),1.e-5)
    # A candidate is never allowed to hide another candidate in this pass.
    # Keep close surfaces too: depth quantization may break a tie on D16.
    visible(unit,keep,keep.copy(),directions(384,.4),probes(6),.0005)
    return keep
