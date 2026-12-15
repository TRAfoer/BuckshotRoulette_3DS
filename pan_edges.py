"""Bake missing static edge triangles for the moving lower camera from the source desk."""
import json, struct, re
from pathlib import Path
import numpy as np

P = Path(__file__).resolve().parent
I, B = P/'intermediate', P/'build'
cfg = {k:int(v) for k,v in re.findall(r'#define (\w+) (\d+)',(B/'route.h').read_text())}
p = P/'support/walk'
labels = json.loads((p/'intermediate/names.json').read_bytes())
wells = {i for i,ns in enumerate(labels) if all('tabletop interior device parent' in s and 'blinker' not in s for s in ns)}
legal = {i for i,ns in enumerate(labels) if i not in wells and any(s.startswith('tabletop parent/') or 'table under blocker' in s for s in ns)}
world = (p/'romfs/world.bin').read_bytes()
magic,nv,ni,nd,nt,ps,uvs,fov,near,far = struct.unpack_from('<4s4I5f',world)
assert magic == b'WLK2'
groups = np.ndarray((nd,7),'<u4',world,offset=160,strides=(52,4))
xyz = np.frombuffer(world,'<i2',count=nv*8,offset=160+nd*52).reshape(-1,8)[:,:3]*ps
orig = np.frombuffer(world,'<u2',count=ni,offset=160+nd*52+16*nv).astype('i')
with (I/'route.bin').open('rb') as f:
    rows = np.fromfile(f,'<u4',cfg['POSES']*8).reshape(-1,8)
    batches = np.fromfile(f,'<u4',cfg['BATCHES']*4).reshape(-1,4)
    ix = np.fromfile(f,'<u2').astype('i')

def stream(k):
    first,n = rows[cfg['CAM_'+k],6:]
    return [(int(g),int(role),ix[s:s+num].reshape(-1,3)+groups[g,6]) for g,role,num,s in batches[first:first+n]]

def static(name):
    result = {}
    for g,role,v in stream(name):
        if g in legal and not role:
            result.setdefault(g,[]).append(v)
    return {g:np.vstack(t) for g,t in result.items()}

dyn = {g:set() for g in legal}
for g,role,v in stream('TABLE'):
    if role and g in legal:
        dyn[g].update(map(tuple,v))

def full_static():
    d = {}
    for g in sorted(legal):
        mat,flags,room,door,k,n,base = groups[g]
        ts = orig[k:k+n].reshape(-1,3)+base
        stay = np.array([tuple(v) not in dyn[g] for v in ts])
        if stay.any():
            assert not flags&1
            d[g] = ts[stay]
    return d

def merge(*sources):
    return {g:np.unique(np.vstack([s[g] for s in sources if g in s]),axis=0)
            for g in sorted(set().union(*(s.keys() for s in sources)))}

sets = {k:static(k) for k in ['PAD','DONOR']}
sets['FULL'] = full_static()
sets['UNION'] = merge(sets['PAD'],sets['DONOR'])
lift = np.array(json.loads((B/'decks.h').read_text().split('openDeck[')[1].split('=')[1].split(';')[0].replace('{','[').replace('}',']')))[-1]
common = []
for g,r,v in stream('PAD'):
    if r in (4,5,6,7,12,16,17):
        common.append((g,v))
# A vertex may be shared by multiple material batches. Move it just once.
for r in range(4,8):
    ids = np.unique(np.vstack([v for g,role,v in stream('PAD') if role==r]))
    xyz[ids] += lift[r-4]
cam = rows[cfg['CAM_PAD'],:6].view('f')
donor = rows[cfg['CAM_DONOR'],:6].view('f')
assert np.array_equal(cam[1:],donor[1:]) and np.allclose(cam[3:],[0,-np.pi/2,0])
fromcam,tocam = float(cam[0]),float(donor[0])
focal = 120/np.tan(np.pi/8)

def build_masks(names=('PAD','DONOR','UNION'), extra_world=None):
    tris,flag,owner = [],[],[]
    for g,v in sets['FULL'].items():
        f = np.zeros(len(v),'i')
        for k,name in enumerate(names):
            q = set(map(tuple,sets[name].get(g,[])))
            f |= np.array([int(tuple(r) in q)<<k for r in v])
        tris.extend(v)
        flag.extend(f)
        owner.extend([g]*len(v))
    all_visible = (1<<len(names))-1
    for g,v in common:
        tris.extend(v)
        flag.extend([all_visible]*len(v))
        owner.extend([g]*len(v))
    points = xyz
    if extra_world is not None:
        extra = np.asarray(extra_world,dtype=float).reshape(-1,3,3)
        points = np.vstack([xyz,extra.reshape(-1,3)])
        tris.extend(np.arange(len(xyz),len(points)).reshape(-1,3))
        flag.extend([all_visible]*len(extra))
        owner.extend([-1]*len(extra))
    tris = np.array(tris)
    z = 1/(cam[1]-points[:,1])
    assert np.all((z[tris]>1/far)&(z[tris]<1/near))
    return names, points, tris, np.array(flag), np.array(owner), (160+(points[:,2]-cam[2])*focal*z)[tris], z[tris]

default_masks = build_masks()

def view(u, masks=default_masks):
    """Return visible face omissions. Coplanar ties may not produce visible holes."""
    names, points, tris, flag, owner, x, inv = masks
    xcam = fromcam+(tocam-fromcam)*u
    y = 120+(xcam-points[tris,0])*focal*inv
    h,w = 240,320
    dx0,dx1 = x[:,0]-x[:,2],x[:,1]-x[:,2]
    dy0,dy1 = y[:,0]-y[:,2],y[:,1]-y[:,2]
    den = dx0*dy1-dx1*dy0
    ax = np.clip(np.ceil(x.min(1)-.5),0,w).astype('i')
    bx = np.clip(np.floor(x.max(1)-.5)+1,0,w).astype('i')
    ay = np.clip(np.ceil(y.min(1)-.5),0,h).astype('i')
    by = np.clip(np.floor(y.max(1)-.5)+1,0,h).astype('i')
    visible = (np.abs(den)>1e-7)&(ax<bx)&(ay<by)
    depth = np.zeros((h,w))
    flags = np.zeros((h,w),'i')
    face = np.full((h,w),-1,'i')
    for i in np.flatnonzero(visible):
        sx,sy = slice(ax[i],bx[i]),slice(ay[i],by[i])
        dx = np.arange(ax[i],bx[i])+.5-x[i,2]
        dy = np.arange(ay[i],by[i])[:,None]+.5-y[i,2]
        a = (dx*dy1[i]-dy*dx1[i])/den[i]
        b = (dy*dx0[i]-dx*dy0[i])/den[i]
        c = 1-a-b
        d = inv[i,0]*a+inv[i,1]*b+inv[i,2]*c
        m = (a>=0)&(b>=0)&(c>=0)&(d>=depth[sy,sx])
        depth[sy,sx][m] = d[m]
        flags[sy,sx][m] = flag[i]
        face[sy,sx][m] = i
    missing = {}
    for k,name in enumerate(names):
        m = (flags&(1<<k)==0)&(depth>0)
        omitted = np.unique(face[m])
        missing[name] = {'pixels':int(m.sum()), 'faces':[(int(owner[i]),*map(int,tris[i])) for i in omitted]}
    return missing

def scan(fractions,masks=default_masks):
    return [view(float(u),masks) for u in fractions]


def generate():
    # The second pass is static only. Validate the packed span and both
    # sets of moving surfaces before baking the few missing edge strips.
    bank=json.loads((B/'banks.json').read_bytes())['banks']['table']
    packed=(P/'romfs/scenes.bin').read_bytes()
    poses=np.frombuffer(packed,'<u4',bank['poses']*8,bank['offset']).reshape(-1,8)
    assert poses[-2,6]+poses[-2,7]==poses[-1,6] and sum(poses[-1,6:])==bank['batches']
    def moving(name):
        return [(g,r,tri.tobytes()) for g,r,tri in stream(name) if r]
    assert moving('PAD')==moving('DONOR')
    assert not view(0)['PAD']['pixels'] and not view(1)['DONOR']['pixels']
    f=np.unique(np.r_[np.arange(37)/36,np.arange(25)/24])
    samples=np.unique(np.r_[f*f*(3-2*f),np.linspace(0,1,129)])
    report=scan(samples)
    missing=sorted(set(face for row in report for face in row['UNION']['faces']))
    supplement={}
    for g,*tri in missing:supplement.setdefault(g,[]).append(tri)
    sets['PAN']=merge(sets['UNION'],supplement)
    after=scan(samples,build_masks(('PAN',)))
    assert max(row['PAN']['pixels'] for row in after)==0
    raw=(I/'world.bin').read_bytes()
    verts=np.frombuffer(raw,'u1',nv*16,160+nd*52).reshape(-1,16)
    assert np.array_equal(verts[:,:12],np.frombuffer(world,'u1',nv*16,160+nd*52).reshape(-1,16)[:,:12])
    out=['#pragma once','static const Vertex panEdges[]={']
    draws=[];start=0
    for g,tris in supplement.items():
        texture,flags=map(int,groups[g,:2])
        assert texture in bank['ids'] and flags==0 and g in (80,81,120,132)
        for index in np.ravel(tris):
            v=verts[index]
            nums=struct.unpack('<6h4B',v.tobytes())
            out.append('{{%d,%d,%d,%d},{%d,%d},{%d,%d,%d,%d}},'%nums)
        draws.append('{%d,%du,0,%d,%d},'%(texture,0 if g==80 else 1<<31,len(tris)*3,start))
        start+=len(tris)*3
    out+=['};','static const Batch panBatches[]={',*draws,'};']
    (B/'pan_edges.h').write_text('\n'.join(out)+'\n',encoding='ascii')
    info=dict(positions=len(samples),before_max=max(r['UNION']['pixels'] for r in report),
              after_max=0,triangles=len(missing),bytes=16*start,batches=len(draws),faces=missing)
    (B/'pan_edges.json').write_text(json.dumps(info,indent=2)+'\n')
    print('Overhead desk',len(samples),'positions',len(missing),'extra triangles',len(draws),'draws')
if __name__=='__main__':generate()
