"""Compare actual paired Azahar LCDs with a D24 control, using each model's projected footprint.
Use intermediate/r33/{before,after,reference} populated by stereo_boot.py preview.
The D24 executable is test-only. The stock meshes, assets and poses are identical.
"""
from pathlib import Path
import argparse, csv, hashlib, json, subprocess
import numpy as np
from PIL import Image
from shared_view import P, stock, lens, paint, table

B=P/'build'
R=P/'intermediate/r33'
SHOTS={36:('player','ENEMY','PAD'),37:('dealer','STEAL','DONOR'),48:('held','CASE','PAD')}
def digest(a):return hashlib.sha256(a).hexdigest()
def load(p):return json.loads(p.read_bytes())

class Capture:
    def __init__(self,p):
        self.path=p
        q=load(p/'run.json')
        fault=load(p/'faults.json')
        assert not fault['errors'] and fault['exited'] and q['sha']==fault['app']
        assert q['mode']=='preview' and q['options']['citra_is_new_3ds']=='Old 3DS'
        if (p/'stress.3dsx').is_file():
            assert q['sha']==digest((p/'stress.3dsx').read_bytes())
        assert q['clock_hash']==digest((p/'frame.csv').read_bytes())
        self.stats=np.array(q['stats'],int)
        with (p/'frame.csv').open() as src:
            f=np.array(list(csv.reader(src))[1:],int)[:-1]
        assert len(self.stats)==len(f)==765 and (self.stats[:,1]+1==f[:,0]).all()
        assert (f[:,4]==1000).all() and (self.stats[:,3]==1000).all()
        self.frames=q['captures']
        self.options=q['options']
        self.trace=dict(app=q['sha'],clock=q['clock_hash'],version=q['version'],options=self.options,performance={})
        for k in SHOTS:
            x=(self.stats[:,2]==k)&(self.stats[:,1]%45>=5)
            assert x.sum()==40
            counts=self.stats[x,10:].reshape(-1,3,2).sum(axis=1)
            self.trace['performance'][k]=dict(cpu_p95_ms=round(float(np.percentile(f[x,6],95))/1000,3),
                emulated_gpu_p95_ms=round(float(np.percentile(f[x,7],95))/1000,3),
                command_peak_percent=int(max(f[x,8]))/10,linear_free=int(min(f[x,9])),vram_free=int(min(f[x,10])),
                calls=int(max(counts[:,0])),triangles=int(max(counts[:,1])))
    def image(self,t):
        with Image.open(self.path/f'{t}.png') as im:
            assert im.size==(800,960) and digest(im.tobytes())==self.frames[str(t)][-1]
            a=np.asarray(im)
        assert np.array_equal(a[480:720,:400],a[480:720,400:])
        return a[240:720]

def red(a):
    r,g,b=a.T
    return int(((r>=146)&(g<=36)&(b<=36)).sum())

def delta(a,r):
    err=abs(a.astype(int)-r.astype(int))
    return dict(red=red(a),nonmatching=int(err.any(-1).sum()),absolute_error=int(err.sum()),mae=round(float(err.mean()),4))

def contact_sheet(runs,ticks):
    # Same left-eye player pose, with the old and new touch LCD beside it.
    # Only lossless crops and integer nearest-neighbour enlargement.
    text=load(B/'languages.json')
    names=[text['translations'][text['codes'].index('ZHS')][label] for label,_ in text['items'][1:]]
    order=[8,1,2,6,0,3,4,5,7]
    sources=[];lines=['ffconcat version 1.0']
    for idx in order:
        for tag,x,y in [('after',92,402),('before',98,496),('after',98,496)]:
            original=runs[tag].path/f'{ticks[idx]}.png'
            sources.append((original,x,y))
            lines.append("file '"+original.resolve().as_posix()+"'")
    dest=R/'lcd.ffconcat'
    dest.write_text('\n'.join(lines)+'\n',encoding='utf-8')
    chart=B/'R33_items.png'
    filters=[
        "crop=72:78:'if(eq(mod(n,3),0),92,98)':'if(eq(mod(n,3),0),402,496)'",
        'tile=3x9:padding=3:color=0x100f10',
        'scale=iw*3:ih*3:flags=neighbor',
        'pad=iw+204:ih+106:186:87:color=0x100f10']
    def label(s,x,y,c):
        filters.append(f"drawtext=fontfile=intermediate/languages/sc.ttf:text='{s}':fontsize=28:x={x}-text_w/2:y={y}-text_h/2:fontcolor={c}")
    for i,title in enumerate(['上屏','下屏  R32','下屏  R33']):
        label(title,294+225*i,44,'0xffe4ab' if i==2 else '0xe9e4db')
    for k,idx in enumerate(order):
        label(names[idx],93,204+243*k,'0xffe4ab' if k==0 else '0xe9e4db')
    subprocess.run(['ffmpeg','-hide_banner','-nostdin','-loglevel','error','-y','-f','concat','-safe','0',
            '-i',dest,'-vf',','.join(filters),'-frames:v','1','-pix_fmt','rgb24',chart],cwd=P,check=True)
    with Image.open(chart) as im:
        result=np.asarray(im)
        for k,(src,x,y) in enumerate(sources):
            a=186+225*(k%3);b=87+243*(k//3)
            with Image.open(src) as original:
                expected=np.asarray(original)[y:y+78,x:x+72]
                assert np.array_equal(result[b:b+234,a:a+216],expected.repeat(3,0).repeat(3,1)),k
    return dict(file=chart.name,sha256=digest(chart.read_bytes()),source='Player-side left eye, old touch, new touch. Integer 3x crops.')

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for tag in ['before','after','reference']:
        parser.add_argument('--'+tag,type=Path,default=R/tag)
    parser.add_argument('--no-sheet',action='store_true')
    args=parser.parse_args()
    runs={tag:Capture(getattr(args,tag)) for tag in ('before','after','reference')}
    assert all(r.options==runs['before'].options for r in runs.values())
    base=P/'work/r33-baseline'
    q=load(base/'build/stock_detail.json')
    assert q['sha256']==digest((base/'romfs/stock.bin').read_bytes())
    result=dict(method='27 matched poses. Lower LCD model projection versus a test-only D24 depth buffer. '
        'RGB samples from captured LCDs only. Exclude the held item caption from row 174. '
        'Red means R >= 146, G <= 36, B <= 36. Top views checked separately in both eyes.',
        stock=q['sha256'],hardware=False,runs={tag:r.trace for tag,r in runs.items()},poses=[])
    models=[list(stock(base,i)) for i in range(2)]
    slots=np.fromfile(P/'romfs/items.bin','<f4').reshape(2,9,8,12)
    held=table(B/'item_moves.h','takeKeys')[:,-1]/4096.
    ticks={}
    for k,(stage,upper,lower) in SHOTS.items():
        indices=np.where(runs['before'].stats[:,2]==k)[0]
        assert len(indices)==45
        ticks[k]=indices[4::5].tolist()
        observed=set()
        for i,t in enumerate(ticks[k]):
            assert all(run.stats[t,2]==k for run in runs.values())
            old,new,ref=(run.image(t) for run in runs.values())
            matrix=held[i].copy() if k==48 else slots[k-36,i,1].copy()
            if k==37:matrix[10]+=.05
            model=models[int(k!=36)][i]
            mask=paint(lens(P,lower),matrix,model)
            if k==48:mask[174:]=False
            # Allow small stereo offsets by checking the union and a margin.
            y,x=np.where(paint(lens(P,upper),matrix,model))
            top=(old[:240]!=new[:240]).any(-1)
            crop=top.reshape(240,2,400)[max(0,y.min()-4):y.max()+5,:,max(0,x.min()-4):x.max()+5]
            assert not crop.any(),(k,i,'item changed on upper LCD')
            x,y,r=(im[240:,:400][mask] for im in [old,new,ref])
            a,b=delta(x,r),delta(y,r)
            assert len(x)>300 and a['nonmatching']>=b['nonmatching'],(k,i,a,b)
            assert b['nonmatching']<=len(y)*.01,(k,i,b)
            assert b['red']==red(r)==0,(k,i)
            if i==8:assert a['red']>0
            observed.add(digest(new[240:,:400][mask].tobytes()))
            result['poses'].append(dict(shot=k,pose=stage,item=q['items'][i]['name'],tick=t,pixels=len(x),
                top_changed=int(top.sum()),top_item_changed=int(crop.sum()),before=a,after=b))
        assert len(observed)==9
    poses=result['poses']
    total=sum(p['pixels'] for p in poses)
    result['samples']=total
    result['top_changed']=sum(p['top_changed'] for p in poses)
    result['summary']={}
    for tag in ('before','after'):
        s={key:sum(p[tag][key] for p in poses) for key in ('red','nonmatching','absolute_error')}
        s['mae']=round(s['absolute_error']/(total*3),5)
        result['summary'][tag]=s
    print(len(poses),'poses',total,'pixels',result['summary'])
    if not args.no_sheet:result['sheet']=contact_sheet(runs,ticks[36])
    (B/'R33_stock_lcd.json').write_text(json.dumps(result,indent=2)+'\n')

if __name__=='__main__':main()
