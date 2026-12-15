"""Compare two builds using their actual screen pairs and released SD recordings."""
from pathlib import Path
import hashlib, json, sys
from PIL import Image
import numpy as np
import range_check
P=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(P))
from perf_stats import report

B=P/'build'
OLD=P/'test/fixtures/r21/build'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):return json.loads(p.read_bytes())
def lcd(path,digest):
    a=np.asarray(Image.open(path).convert('RGB'))
    assert hashlib.sha256(a.tobytes()).hexdigest()==digest,path
    return a

def slide_and_play():
    captures={}
    for mode in ('normal','touch'):
        x=read(B/f'screens/{mode}.json')
        assert x['sha256']==rom and x['from_sd'] and x['process_exit']
        captures[mode]=x['screens']
    def lower(m,t):
        return lcd(B/f'screens/{m}_{t}.png',captures[m][str(t)])[240:,40:360]
    # Detect the first non-black row independently of simulation start time.
    seq=[]
    for t in range(2050,2210,2):
        a=lower('normal',t)
        if not a.any():
            assert not seq,t
            continue
        y=int(np.where(a.any((1,2)))[0][0])
        seq.append(dict(tick=t,shift=y,peak=int(a.max())))
        if not y:break
    assert 13<=len(seq)<=17 and seq[0]['shift']>=230 and seq[-1]['shift']==0
    ref=lower('normal',seq[-1]['tick'])
    assert ref.mean()>30
    # The monitor and both plates switch on once the table reaches its stop.
    # The 17-row strip underneath is black throughout entry. Compare every
    # incoming pixel with the table only, and check the two plates separately.
    bare=ref.copy()
    bare[222:239]=0
    for side in [ref[222:239,:160],ref[222:239,160:]]:
        assert np.isin(side,[0,255]).all() and (side==255).all(2).sum()>35
    assert np.array_equal(ref[222:239],lower('normal',seq[-1]['tick']+2)[222:239])
    for row in seq:
        y=row['shift']
        # Reconstruct the grading pass using the fully revealed frame.
        # Allow dropped/repeated LCD samples while requiring the same curve.
        v=round(255*(240-y)/240)
        assert abs(row['peak']-v)<=3,row
        data=lower('normal',row['tick'])
        expected=np.rint((bare if y else ref)[:240-y].astype(float)*v/255)
        err=abs(data[y:].astype(float)-expected)
        assert np.percentile(err,99.9)<=2,(row,err.max())
    assert all(a['shift']>=b['shift'] for a,b in zip(seq,seq[1:]))
    assert any(93<=r['shift']<=147 for r in seq)
    assert not lower('normal',1900).any()
    active={}
    for m,start,end in (('normal',2250,3375),('touch',2750,5600)):
        counts={}
        for t in range(start,end+1,25):
            a=lower(m,t)
            counts[t]=int(a.any(-1).sum())
        # Only a real tabletop can fill these areas outside all label bounds.
        assert min(counts.values())>30000,(m,min(counts,key=counts.get),min(counts.values()))
        active[m]=dict(first=start,last=end,samples=len(counts),min_pixels=min(counts.values()))
    return dict(slide=seq,playing=active)

def sample(b):
    binary=sha(b/'BuckshotRoulette.3dsx')
    stats={}
    for mode in ('normal','double'):
        root=b/'stereo'/mode
        run=read(root/'run.json')
        assert run['sha']==binary and run['clock_hash']==sha(root/'frame.csv')
        stats[mode]=report(root/'frame.csv')['overall']
    root=b/'stereo/preview'
    run=read(root/'run.json')
    assert run['sha']==sha(b.parent/'intermediate/stress.3dsx')
    means={}
    for name,t in [('bath',59),('hall',159),('table',294),('counter',519),('console',564),('car',744)]:
        shot=lcd(root/f'{t}.png',run['captures'][str(t)][-1])
        means[name]=round(float(shot[240:480,:400].mean()),3)
    rows=np.asarray(read(b/'stereo/stress/run.json')['stats'])
    part=rows[rows[:,2]==36]
    assert len(part)==45
    def load(rows):
        return dict(draws=int(rows[:,[10,12,14]].sum(1).max()),triangles=int(rows[:,[11,13,15]].sum(1).max()))
    return dict(rom=binary,submit=stats,rgb_mean=means,full_table=dict(peak=load(part),steady=load(part[5:])))

def paired():
    shots={}
    hidden=(-2,-5,28,51,53)
    active=(36,37,2,50,38,48,17)
    for mode in ('single','stress','preview'):
        root=B/'stereo'/mode
        run=read(root/'run.json')
        assert run['sha']==sha(P/'intermediate/stress.3dsx')
        counts={k:0 for k in hidden+active}
        for t,(_,w,h,digest) in run['captures'].items():
            k=run['stats'][int(t)][2]
            if k not in counts:continue
            a=lcd(root/f'{t}.png',digest)
            bottom=a[h//2:h*3//4]
            left,right=np.hsplit(bottom,2)
            assert np.array_equal(left,right)
            if k in hidden:assert not bottom.any(),(mode,k,t)
            else:assert left.any(-1).sum()>.49*left.shape[0]*left.shape[1],(mode,k,t)
            counts[k]+=1
        assert min(counts.values())>=4
        shots[mode]=dict(black=sum(counts[k] for k in hidden),table=sum(counts[k] for k in active))
    return shots

if __name__=='__main__':
    rom=sha(B/'BuckshotRoulette.3dsx')
    prev,now=sample(OLD),sample(B)
    for key,value in now['rgb_mean'].items():
        ratio=value/prev['rgb_mean'][key]
        assert .45<ratio<(1.01 if key=='console' else .95),(key,ratio)
    for state,data in now['full_table'].items():
        assert all(value<prev['full_table'][state][key] for key,value in data.items())
    result=dict(rom=rom,stereo=sha(B/'stereo.json'),R21=prev,R24=now,
                trimmed_ranges=range_check.check(),paired=paired(),**slide_and_play())
    (B/'balance.json').write_text(json.dumps(result,indent=2)+'\n')
    print('LCD slide',len(result['slide']),result['playing'],result['paired'])
