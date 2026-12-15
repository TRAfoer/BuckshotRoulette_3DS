"""Compile the two inventory detail levels into the existing AC10 stock vertex range."""
from pathlib import Path
import hashlib, io, json, re, struct
import numpy as np
from machine import load_catalog,load_surface
import paint,pack_delivery as pd
from stock_trim import survivors
from stock_guard import protect
from stock_round import resample,PROFILES

P=Path(__file__).resolve().parent
B=P/'build'
O=P/'romfs'
def sha(b):return hashlib.sha256(b).hexdigest()

def unpack():
    spec=json.loads((B/'performance.json').read_bytes())
    raw=(O/'performance.bin').read_bytes()
    assert sha(raw)==spec['sha256']
    f=io.BytesIO(raw)
    assert f.read(4)==b'AC10'
    maps,ns,nm,nf,nc,nv=map(int,re.findall(r'ART_\w+=(\d+)',(B/'takes.h').read_text()))
    opaque=[]
    for _ in range(maps):
        w,h=struct.unpack('<HH',f.read(4))
        opaque.append(bool((np.frombuffer(f.read(w*h*2),'<u2')&1).all()))
    parts=np.frombuffer(f.read(ns*16),'<u4').reshape(-1,4)
    meshes=np.frombuffer(f.read(nm*8),'<u4').reshape(-1,2)
    frames=np.frombuffer(f.read(nf*8),'<u4').reshape(-1,2)
    cmds=np.frombuffer(f.read(nc*52),'<u4').reshape(-1,13)
    assert len(f.read())==nv*16
    return spec,parts,meshes,frames,cmds,opaque

def encode(s,path,world,step):
    xyz=s['positions']
    uv=s['uvs']
    a=np.zeros((len(xyz),8),'<i2')
    a[:,:3]=np.rint(xyz/step)
    a[:,3]=1
    st=(uv-np.floor(uv.mean(axis=0)))*2048
    st[:,1]=2048-st[:,1]
    a[:,4:6]=np.rint(st).clip(-32767,32767)
    a.view('u1')[:,12:15]=paint.shades(s,path,world)
    a.view('u1')[:,15]=255
    ix=s['triangles'].ravel()
    points=a[ix,:3].astype('i8').reshape(-1,3,3)
    normals=np.cross(points[:,1]-points[:,0],points[:,2]-points[:,0])
    good=np.any(normals!=0,axis=1)
    return a[ix.reshape(-1,3)[good].ravel()], int((~good).sum())

def main():
    catalog=load_catalog()
    spec,parts,meshes,frames,cmds,opaque=unpack()
    slots=np.fromfile(O/'items.bin','<f4').reshape(2,9,8,4,3)
    groups=[];cost=[];dat=[];bounds=[];animated={}
    for i,(_,label,inst) in enumerate(pd.NAMES):
        name=f'res://instances/item_{inst}.tscn'
        nodes=[m for m in catalog['meshes'] if m['container']==name and m.get('effective_visible')]
        start,n=frames[spec['reels']['stock%d'%i][0]]
        record=dict(name=label,old=0,table=0,focus=0)
        begin=len(dat)
        rigid=[]
        for m,cmd in zip(nodes,cmds[start:start+n],strict=True):
            key=int(cmd[0]);first,count=map(int,meshes[key])
            path=m['node_path']
            assert key==spec['paths'][name+'/'+path]
            groups.append((key,first,count))
            transform=np.eye(4);transform[:3]=slots[0,i,0].T
            local=np.eye(4);local[:3]=cmd[1:].view('<f4').reshape(3,4)
            surfaces=catalog['geometry'][m['geometry_key']]['surfaces']
            assert len(surfaces)==count
            # Only opaque, rigid closed inventory models are eligible. Use
            # the exact texture alpha bits consumed by the PICA alpha test.
            assert all(opaque[int(tex)] for tex in parts[first:first+count,0]),label
            levels=[]
            for j,surf in enumerate(surfaces):
                choices=surf['lods']
                def level(budget):
                    return next((k for k,r in enumerate(choices) if r['triangles']<=budget),len(choices)-1)
                record['old']+=int(parts[first+j,2])//3
                assert choices[level(152)]['triangles']==int(parts[first+j,2])//3
                lods=[load_surface(m,j,level(b)) for b in (176,286)]
                if path=='.' and (label,j) in PROFILES:
                    lods=[resample(label,j,m,s) for s in lods]
                    # Before any trimming, retain the open can wall and the
                    # complete frame. The action has its own model origin.
                    animated[label,j]=(m,lods[1],int(parts[first+j,0]))
                levels.append(lods)
            # All parts of a rigid mesh use one unpack scale, including the shadow pass.
            extent=max(np.abs(s['positions']).max() for lv in levels for s in lv)
            step=float(2**np.ceil(np.log2(max(1/8192,extent/32500))))
            xyz=[]
            for lv in levels:
                pair=[]
                for typ,s in zip(('table','focus'),lv):
                    v,_=encode(s,path,transform@local,step)
                    assert len(v) and len(v)%3==0
                    record[typ]+=len(v)//3
                    xyz.append(v[:,:3]*step)
                    pair.append(v)
                dat.append((step,pair))
                rigid.append(local[:3].astype(np.float32))
            q=np.vstack(xyz)
            bounds.append(np.r_[(q.max(0)+q.min(0))*.5,np.ptp(q,axis=0)*.5+.02])
        record['surfaces']=len(rigid)
        record['audit']={}
        for lv,key in enumerate(('table','focus')):
            # Test the assembled item, including the cap/lid in this pose.
            # Never change UVs, lighting, triangle order or the animation VBO.
            geom=[]
            for (step,pair),local in zip(dat[begin:],rigid,strict=True):
                points=pair[lv][:,:3].astype(np.float32)*step
                geom.append((points@local[:,:3].T+local[:,3]).reshape(-1,3,3))
            full=np.concatenate(geom)
            keep=survivors(full)
            exposed=protect(full,i,lv)
            # Additional enclosed components verified separately over the
            # fixed table, delivery and lift cameras. These IDs are local to
            # this item, not texture IDs (several materials share a texture).
            closed={'beer':{3},'cigarettes':{3,4},'adrenaline':{4}}.get(label,set())
            detail=[]
            off=0
            for j,tri in enumerate(geom):
                step,pair=dat[begin+j]
                mask=keep[off:off+len(tri)].copy()
                if j in closed:mask[:]=False
                # Retain the whole thin outer card and foil. Small changes in
                # subpixel snapping at seams can uncover another fragment.
                if (label=='expired medicine' and j==0) or (label=='cigarettes' and j not in closed):
                    mask[:]=True
                mask|=exposed[off:off+len(tri)]
                off+=len(tri)
                # Collapse only exact duplicates within one draw, including
                # all four colour bytes and the texture coordinates.
                seen=set()
                corners=pair[lv].reshape(-1,3,8)
                for n in np.flatnonzero(mask)[::-1]:
                    attrs=tuple(sorted(row.tobytes() for row in corners[n]))
                    if attrs in seen:mask[n]=False
                    seen.add(attrs)
                # Equal byte-for-byte corners are interchangeable within this
                # one opaque material and the renderer uses GPU_CULL_NONE.
                pair[lv]=corners[mask].reshape(-1,8)
                detail.append(dict(raw=len(tri),kept=int(mask.sum()),removed=np.flatnonzero(~mask).tolist()))
            assert off==record[key] and len(detail)==len(rigid)
            record['audit'][key]=detail
            record[key]=sum(row['kept'] for row in detail)
        cost.append(record)
    mesh0,part0,_=groups[0]
    end=groups[-1][1]+groups[-1][2]
    assert [k for k,_,_ in groups]==list(range(mesh0,mesh0+len(groups)))
    assert sum(n for _,_,n in groups)==len(dat)==end-part0
    ids=np.arange(mesh0,mesh0+len(groups))
    assert np.all(np.bincount(cmds[:,0])[ids]==1)
    base=int(parts[part0,1]);limit=int(parts[end,1])
    assert np.all(parts[:-1,1]+parts[:-1,2]==parts[1:,1])
    assert limit<65536
    vertices={};ix=[];ranges=[[],[]]
    for level in (0,1):
        for step,pair in dat:
            v=pair[level]
            if len(ix)%2:ix.append(base) # Each draw starts on a word boundary.
            ranges[level].append((len(ix),len(v),step))
            for row in v:
                key=row.tobytes()
                ix.append(vertices.setdefault(key,base+len(vertices)))
    # The original high-detail action takes use these same full-detail
    # surfaces, translated into another local space. Keep their transforms,
    # tab, lid, inner fluid, lens, wood and broken frame in AC10.
    from machine import find_mesh
    motion=[]
    spans={}
    for path,k in spec['paths'].items():
        if k not in (46,87,90,56,104):continue
        name='beer' if k in (46,87,90) else 'magnifying glass'
        model=find_mesh('res://scenes/main.tscn',path)
        first,n=map(int,meshes[k])
        for (label,j),(base_model,s,tex) in animated.items():
            if label!=name:continue
            assert j<n and parts[first+j,0]==tex and opaque[tex]
            # Check that both authored meshes have the same shape and
            # placement, including all the irregular non-circular details.
            from scipy.spatial import cKDTree
            orig=load_surface(model,j,0)['positions'].astype(float)
            ref=load_surface(base_model,j,0)['positions'].astype(float)
            delta=orig.min(0)-ref.min(0)
            assert cKDTree(orig).query(ref+delta)[0].max()<.00002
            assert cKDTree(ref+delta).query(orig)[0].max()<.00002
            if name=='beer':delta[:]=0
            variant=(label,j,'dealer hand' in path.split('/')[-1])
            if variant not in spans:
                step=1/8192
                v=encode(dict(s,positions=s['positions']+delta),path,None,step)[0]
                if len(ix)%2:ix.append(base)
                spans[variant]=(len(ix),len(v),step,delta)
                for row in v:ix.append(vertices.setdefault(row.tobytes(),base+len(vertices)))
            off,length,step,origin=spans[variant]
            assert np.max(abs(origin-delta))<.00002
            motion.append(dict(mesh=k,part=first+j,start=off,count=length,scale=step,
                               dim=variant[2]))
    assert len(motion)==14 and len(spans)==9 and len(ix)<=65535
    a=b''.join(vertices)
    ibo=bytes((-len(a))%32)
    indices=np.array(ix,dtype='<u2')
    data=a+ibo+indices.tobytes()
    print('Triangles',*[sum(row[k] for row in cost) for k in ('old','table','focus')])
    print('VBO and IBO',len(vertices),len(ix),'bytes',len(data),'capacity',(limit-base)*16)
    assert len(data)<=(limit-base)*16
    assert min(ix)>=base and max(ix)<base+len(vertices)
    # Verify every index, including material seams and quantized colors.
    vbo=np.frombuffer(a,'<i2').reshape(-1,8)
    for level in (0,1):
        for (_,pair),(offset,n,_) in zip(dat,ranges[level],strict=True):
            assert np.array_equal(vbo[indices[offset:offset+n]-base],pair[level])
    info=dict(base=base,end=limit,vertices=len(vertices),indices=len(ix),index_offset=len(a)+len(ibo),
              bytes=len(data),sha256=sha(data),source=spec['sha256'],items=cost,
              mesh=mesh0,part=part0,levels=ranges,actions=motion)
    (B/'stock_trim.json').write_text(json.dumps(dict(stock=info['sha256'],source=info['source'],
        items=[dict(name=row['name'],levels=row.pop('audit')) for row in cost]),indent=2)+'\n',encoding='utf8')
    out=['#pragma once',f'enum {{ STOCK_MESH={mesh0},STOCK_PART={part0},STOCK_BASE={base},STOCK_END={limit},',
         f' STOCK_UNIQUE={len(vertices)},STOCK_INDEX_OFF={len(a)+len(ibo)},STOCK_BYTES={len(data)} }};',
         'static const float stockBounds[][6]={']
    out+=['{'+','.join('%.8ff'%x for x in row)+'},' for row in bounds]
    out+=['};','static const struct {u16 part,start,count;float scale;} roundParts[]={']
    out+=['{%d,%d,%d,%.12ff},'%(r['part'],r['start'],r['count'],r['scale']) for r in motion]
    out+=['};','static const struct StockRange {u16 start,count;float scale;} stockRange[2][%d]={'%len(dat)]
    for tbl in ranges:
        out+=['{']+['{%d,%d,%.12ff},'%r for r in tbl]+['},']
    out+=['};']
    (B/'stock_detail.h').write_text('\n'.join(out)+'\n',encoding='ascii')
    (B/'stock_detail.json').write_text(json.dumps(info,indent=2)+'\n',encoding='utf8')
    (O/'stock.bin').write_bytes(data)
if __name__=='__main__':main()
