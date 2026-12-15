"""Conservative per-lens bounds on the existing table index buffer, for either eye."""
import json, math, re, struct
from pathlib import Path
from hashlib import sha256
import numpy as np

P=Path(__file__).resolve().parent
B=P/'build'
def table():
    bank=json.loads((B/'banks.json').read_bytes())['banks']['table']
    data=(P/'romfs/scenes.bin').read_bytes()
    at=bank['offset']
    poses=np.frombuffer(data,'<u4',8*bank['poses'],at).reshape(-1,8)
    packets=np.frombuffer(data,'<u4',5*bank['batches'],at+poses.nbytes).reshape(-1,5)
    packed=np.frombuffer(data,'<i2',8*bank['vertices'],at+poses.nbytes+packets.nbytes).reshape(-1,8)
    scale=float(re.search(r'posScale=([\d.]+)',(B/'banks.h').read_text())[1])
    indices=np.frombuffer(data,'<u2',bank['indices'],at+poses.nbytes+packets.nbytes+packed.nbytes)
    keys=(B/'lenses.h').read_text()
    sockets=np.fromstring(keys.split('static const Lens sockets[]={',1)[1].split('};',1)[0].replace('{','').replace('}','').strip().rstrip(','),sep=',').reshape(-1,7).astype('f').astype(float)
    names=re.search(r'enum Socket \{([^}]+)',keys)[1].split(',')
    assert names[-2:]==['S_PAD','S_DONOR'] and len(names)==len(sockets)
    return poses,packets,packed[:,:3]*scale,indices,sockets[:-2],names[:-2]

def outside(xyz,cam):
    yaw,pitch,roll,angle=cam[3:]
    c,s=math.cos(yaw),math.sin(yaw)
    t,p=math.cos(pitch),math.sin(pitch)
    a,b=math.cos(roll),math.sin(roll)
    x,y,z=(xyz-cam[:3]).dot(np.array([[-a*s-b*c*p,b*t,a*c-b*s*p],[b*s-a*c*p,a*t,-b*c-a*s*p],[c*t,p,s*t]]).T).T
    f=120/math.tan(math.radians(angle/2))
    # Union across zoom >= 0.999, +/-0.051 shake and any stereo focus
    # distance from 1.1 to 10. Include a generous extra border for rounding.
    return np.column_stack((z<-.01, abs(x)*f > 216*z+22, abs(y)*f > 130*z+4,x<0,y<0))

def generate():
    poses,batches,xyz,ix,sockets,names=table()
    # Limit to the fixed geometry of CAM_TABLE and CAM_FOCUS. State-dependent
    # materials, in-world actors, and the animated lids use their full range.
    first,n=map(int,poses[np.flatnonzero(poses[:,6]!=poses[0,6])[0],6:])
    end=first+n
    assert first==poses[0,7] and end==poses[-2,6]
    out=['#pragma once','struct DrawRange { unsigned short skip,n; };',
         'static const struct DrawRange fixedRanges[S_PAD]['+str(end)+']={']
    stats={}
    for name,cam in zip(names,sockets):
        flags=outside(xyz,cam)
        out.append(' ['+name+']={')
        saved=[]
        for tex,material,actor,n,start in batches[:end].tolist():
            lo,hi=0,n
            if actor in (0,18) and not (material&~(0x80000000|7)):
                a=flags[ix[start:start+n]].reshape(-1,3,5)
                off=a[:,:,0].all(1)
                for k in (1,2):
                    off |= a[:,:,k].all(1)&(a[:,:,k+2]==a[:,0:1,k+2]).all(1)
                keep=np.flatnonzero(~off)
                if len(keep):
                    lo=(int(keep[0])//2)*6
                    hi=3*(int(keep[-1])+1)
                else:lo=hi=0
                assert not lo%6 and not (hi-lo)%3 and np.all(off[:lo//3]) and np.all(off[hi//3:])
            out.append('{%d,%d},'%(lo,hi-lo))
            saved.append((n-hi+lo)//3)
        out.append(' },')
        stats[name]=[sum(saved[:first]),sum(saved[first:])]
    out.append('};')
    return '\n'.join(out)+'\n',stats
def bounds():
    import io
    f=io.BytesIO((P/'romfs/performance.bin').read_bytes())
    abi={k:int(v) for k,v in re.findall(r'ART_(\w+)=(\d+)',(B/'takes.h').read_text())}
    assert f.read(4)==b'AC10'
    for _ in range(abi['MAPS']):
        w,h=struct.unpack('<HH',f.read(4))
        f.seek(w*h*2,1)
    parts=np.frombuffer(f.read(abi['SURFACES']*16),'<u4').reshape(-1,4)
    meshes=np.frombuffer(f.read(abi['MESHES']*8),'<u4').reshape(-1,2)
    f.seek(-16*abi['VERTS'],2)
    pos=np.frombuffer(f.read(),'<i2').reshape(-1,8)[:,:3]
    out=['static const float meshBounds[ART_MESHES][6]={']
    # Refitted circles can extend past the original polygon's tangent
    # points. Include their packed positions in the action culling bounds.
    info=json.loads((B/'stock_detail.json').read_bytes())
    blob=(P/'romfs/stock.bin').read_bytes()
    assert sha256(blob).hexdigest()==info['sha256']
    vertices=np.frombuffer(blob,'<i2',count=8*info['vertices']).reshape(-1,8)[:,:3]
    ix=np.frombuffer(blob,'<u2',offset=info['index_offset']).astype(int)-info['base']
    replacements={}
    for r in info['actions']:
        a,n=r['start'],r['count']
        replacements[r['part']]=vertices[ix[a:a+n]]*r['scale']
    for start,count in meshes:
        pts=[replacements.get(k,pos[i:i+n]*scale.view('<f4'))
             for k,(_,i,n,scale) in enumerate(parts[start:start+count],int(start))]
        q=np.vstack(pts) if pts else np.zeros((1,3))
        mid=(q.min(0)+q.max(0))*.5
        radius=np.ptp(q,axis=0)*.5+.02
        out.append('{'+','.join('%.8ff'%v for v in np.r_[mid,radius])+'},')
    out.append('};')
    # The moving face has a separate model transform from the static room.
    _,draws,points,ix,_,_=table()
    q=points[np.concatenate([ix[k:k+n] for _,_,actor,n,k in draws if actor==3])]
    box=np.r_[(q.min(0)+q.max(0))*.5,np.ptp(q,axis=0)*.5+.02]
    out.append('static const float faceBounds[6]={'+','.join('%.8ff'%v for v in box)+'};')
    return '\n'.join(out)+'\n'

if __name__=='__main__':
    source,stats=generate()
    (B/'draw_ranges.h').write_text(source+bounds(),newline='\n')
    print('Trimmed off-screen triangles per eye, before scene masks',stats)
