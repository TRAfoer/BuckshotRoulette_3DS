"""Resample only the circular strips in the original prop surfaces offline.

The 14 original sectors have independent UV islands and hard normals. Split
each sector without ever interpolating across a seam. Match shared loops by
profile, even when adjacent materials came from different Godot LODs.
"""
import numpy as np
from machine import load_surface

# Axis coordinate and radius in original object space, in profile order.
# The same pair is used by both materials at every shared edge.
CAN = np.array([(0.,.52622),(.01790,.62021),(.12510,.62021),(.12510,.65630),
                (.17800,.73230),(.20390,.74430),(2.114,.74430),(2.25190,.74430),
                (2.29110,.73280),(2.32810,.70927),(2.49810,.60100),(2.51919,.58750),
                (2.59620,.58750),(2.59620,.60462),(2.63940,.60462),(2.63940,.57010),
                (2.61340,.52220),(2.61340,.50190),(2.58040,.50020)])
FRAME = np.array([(.01425,.90842),(.28217,.90842),(.28217,.82200),(.19286,.82200),
                  (.19286,.77692),(.10355,.77692),(.10355,.82200),(.01425,.82200)])
CENTER = np.array([1.35138,-.00796])
FIELDS = ('positions','uvs','normals','colors')

# Each entry picks the UV strip in the full-detail source for its two
# endpoints. Skip tiny intermediate bevels and the coplanar label split.
# Keep the source bottom cap, lid stamping, pull tab, handle and glass.
PROFILES = {
    ('beer',0):[(5,7,5,6)],
    ('beer',1):[(9,10,9,9)],
    ('beer',2):[(11,14,11,11),(14,15,14,14),(15,17,15,16),(17,18,17,17)],
    ('beer',4):[(0,1,0,0),(1,2,1,1),(2,4,2,3),(4,5,4,4),
                (7,9,7,8),(10,11,10,10)],
    ('magnifying glass',0):[(0,1,0,0),(1,2,1,1),(2,4,2,2),
                            (4,5,4,4),(5,7,6,6),(7,0,7,7)]
}
def coordinates(v,can):
    if can:
        x,y,z=v[:,1],v[:,2],v[:,0]
    else:
        x=v[:,0]
        y,z=(v[:,1:]-CENTER).T
    return np.c_[x,np.hypot(y,z)],np.arctan2(z,y)

def classify(v,can):
    q,theta=coordinates(v,can)
    d=np.max(abs(q[:,None,:]-(CAN if can else FRAME)),axis=2)
    keys=d.argmin(1)
    keys[d.min(1)>.00025]=-1
    sector=theta*14/(2*np.pi)
    assert np.max(np.abs(sector[keys>=0]-np.rint(sector[keys>=0])))<.0001
    return keys,np.rint(sector).astype(int)%14

def strip_corners(source,can):
    keys,index=classify(source['positions'].astype(float),can)
    corners={}
    for tri in source['triangles'].reshape(-1,3):
        rings=sorted(set(keys[tri]))
        if len(rings)!=2 or rings[0]<0:continue
        a,b=rings
        if not can and (a,b)==(0,7):a,b=b,a
        else:assert b==a+1
        sector=set(index[tri])
        assert len(sector)==2
        start=next(k for k in sector if (k+1)%14 in sector)
        for n in tri:
            key=(a,start,keys[n],(index[n]-start)%14)
            if key in corners:
                assert np.max(abs(source['uvs'][corners[key]]-source['uvs'][n]))<.0001
            corners[key]=n
    return corners

def resample(label,j,m,s):
    if (label,j) not in PROFILES:return s
    can=label=='beer'
    profile=CAN if can else FRAME
    source=load_surface(m,j,0)
    corners=strip_corners(source,can)
    # Reuse the original triangles for noncircular details at their chosen
    # LOD. The source separates these components from the revolving strips.
    key,_=classify(s['positions'].astype(float),can)
    tri=s['triangles'].reshape(-1,3)
    keep=key[tri]<0
    assert (keep.all(1)|(~keep).all(1)).all()
    keep=keep.all(1)
    chunks=[(s,tri[keep])]
    if can and j==4:
        # Recover the original underside. The reduced LOD fans may join
        # other rings, so only the original 14-point disk is suitable.
        fullkey,_=classify(source['positions'].astype(float),True)
        disk=source['triangles'][(fullkey[source['triangles']]==0).all(1)]
        assert len(disk)==12
        chunks.append((source,disk))
    data={k:[] for k in FIELDS}
    faces=[]
    for original,indices in chunks:
        if not len(indices):continue
        ids,remap=np.unique(indices.ravel(),return_inverse=True)
        faces.extend(remap.reshape(-1,3)+len(data['positions']))
        for name in FIELDS:data[name].extend(original[name][ids])
        if original is source:
            for n in range(-len(ids),0):
                p=data['positions'][n].astype(float)
                angle=round(np.arctan2(p[0],p[2])*7/np.pi)*np.pi/7
                data['positions'][n]=[CAN[0,1]*np.sin(angle),0.,CAN[0,1]*np.cos(angle)]
    def steps(ring):
        if can:return 1 if ring<5 or ring>=15 else 2
        return 1 if ring in (5,7) else 2
    for a,b,first,last in PROFILES[label,j]:
        for sector in range(14):
            sides=[]
            for ring,strip,ref in [(a,first,a),(b,last,b)]:
                # A wider bevel may use the first edge of the old strip as
                # the inner UV boundary, on its original material island.
                if ref not in (strip,(strip+1)%len(profile)):
                    ref=strip if ring==a else (strip+1)%len(profile)
                left,right=(corners[strip,sector,ref,side] for side in (0,1))
                h,r=profile[ring]
                row=[]
                for i in range(steps(ring)+1):
                    t=i/steps(ring)
                    theta=(sector+t)*np.pi/7
                    y,z=r*np.cos(theta),r*np.sin(theta)
                    pos=[z,h,y] if can else [h,y+CENTER[0],z+CENTER[1]]
                    row.append(len(data['positions']))
                    data['positions'].append(pos)
                    for k in ('uvs','colors'):
                        data[k].append((1-t)*source[k][left]+t*source[k][right])
                    # Turn each radial normal towards the corresponding
                    # point on the circle. Preserve all axial hard edges.
                    normal=source['normals'][left]
                    axis=normal[1 if can else 0]
                    flat=normal[[2,0] if can else [1,2]]
                    mid=(sector+.5)*np.pi/7
                    nr=flat@[np.cos(mid),np.sin(mid)]
                    u,w=nr*np.cos(theta),nr*np.sin(theta)
                    data['normals'].append([w,axis,u] if can else [axis,u,w])
                sides.append(row)
            lo,hi=sides
            if len(lo)==len(hi):
                for n in range(len(lo)-1):
                    faces.extend([(lo[n],hi[n],lo[n+1]),(hi[n],hi[n+1],lo[n+1])])
            else:
                q,p=(lo,hi) if len(lo)==3 else (hi,lo)
                faces.extend([(q[0],p[0],q[1]),(q[1],p[0],p[1]),(q[1],p[1],q[2])])
    out={k:np.asarray(v,dtype=np.float32) for k,v in data.items()}
    faces=np.asarray(faces,np.int32)
    a,b,c=out['positions'][faces].transpose(1,0,2)
    flip=(np.cross(b-a,c-a)*out['normals'][faces].mean(1)).sum(1)<0
    # Preserve the winding of the original noncircular geometry.
    flip[:sum(len(t) for _,t in chunks)]=False
    faces[flip]=faces[flip,::-1]
    out['triangles']=faces
    return out
