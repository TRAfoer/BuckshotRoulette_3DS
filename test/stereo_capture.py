"""Reconcile actual paired captures, scene submission counters, and the R35 SD release."""
from pathlib import Path
if __package__:from .fixture_paths import input_file
else:from fixture_paths import input_file
from hashlib import sha256
from zipfile import ZipFile
import csv,json,subprocess
from PIL import Image
import numpy as np
P=Path(__file__).resolve().parents[1]
R=P/'build/stereo'
B=P/'build'
def load(p):return json.loads(p.read_bytes())
def digest(path):return sha256(path.read_bytes()).hexdigest()
def image(mode,n):return R/mode/f'{n}.png'
def shot(mode,n):return np.asarray(Image.open(image(mode,n)))
def pair(mode,n):
    a=shot(mode,n)
    assert a.shape==(960,800,3)
    return a[240:480]
def match(pic):
    # Match 10x10 patches along the scanline. Reject low-contrast,
    # near-uniform or repetitive matches, and any wrapped sample.
    left,right=np.hsplit(pic.astype(np.float32).mean(axis=2),2)
    blocks=lambda a:a.reshape(24,10,40,10)
    err=np.stack([blocks(abs(left-np.roll(right,t,axis=1))).mean(axis=(1,3)) for t in range(-48,49)])
    best=err.argmin(axis=0)
    cost=err.min(axis=0)
    other=np.where(abs(np.arange(97)[:,None,None]-best)>2,err,500).min(axis=0)
    contrast=blocks(left).std(axis=(1,3))
    good=(contrast>8)&(cost<contrast*.6)&(cost<other*.75)&(other>3)
    good[:,:5]=good[:,-5:]=False
    shifts=abs(best[good]-48)
    assert len(shifts)>90
    return dict(blocks=len(shifts),median_abs=float(np.median(shifts)),p95_abs=round(float(np.percentile(shifts,95)),2))
def check(mode):
    run=load(R/mode/'run.json')
    f=load(R/mode/'faults.json')
    release=mode not in ('stress','single','preview')
    app=B/'BuckshotRoulette.3dsx' if release else P/'intermediate/stress.3dsx'
    assert f['app']==run['sha']==digest(app) and not f['errors'] and f['exited'] and run['audio']
    assert f['log']==digest(P/f'intermediate/az/r24-stereo-{mode}.log')
    assert run['options']['citra_is_new_3ds']==('New 3DS' if mode=='new' else 'Old 3DS')
    assert run['mode']==mode and run['memory'][0].startswith('available=1 vram=')
    timing=R/mode/'frame.csv'
    assert digest(timing)==run['clock_hash']
    with timing.open() as src:clock=list(csv.DictReader(src))
    assert len(clock)>=(2100 if release else 765)
    for i,row in enumerate(clock):
        assert i+1==int(row['frame'])
        assert int(row['stereo'])==int(int(row['slider_permille'])>0 and row['bank']!='3')
    settings=[int(r['slider_permille']) for i,r in enumerate(clock) if not i or r['slider_permille']!=clock[i-1]['slider_permille']]
    expected=[0,1000,500,0,1000,0,1000,0,1000] if mode=='live' else [0 if mode in ('flat','single') else 500 if mode=='half' else 1000]
    assert settings==expected,(mode,settings)
    diffs={}
    for key,(lcd,w,h,hashed) in run['captures'].items():
        a=shot(mode,key)
        assert a.shape==(h,w,3) and sha256(a.tobytes()).hexdigest()==hashed
        l,r=np.hsplit(a,2)
        d=(l!=r).any(axis=2)
        assert not d[h//2:].any(),(mode,key)
        diffs[key]=int(d[:h//2].sum())
    assert len(diffs)>75
    if mode in ('single','flat'):assert not any(diffs.values())
    else:assert max(diffs.values())>500
    if mode=='live':
        for t in (500,620):assert diffs[str(t)]==0
        for t in (520,580,660):assert diffs[str(t)]>500
    report=dict(app=run['sha'],guest_errors=f['errors'],emulator=run['version'],settings=run['options'],
                checked_pairs=len(diffs),lower_eye_differences=0,top_eye_differences=diffs,slider=settings,
                min_linear_free=min(int(r['linear_free']) for r in clock),min_vram_free=min(int(r['vram_free']) for r in clock),
                clock_hash=run['clock_hash'],log=f['log'],frames=len(clock))
    assert report['min_linear_free']>0 and report['min_vram_free']>0
    if release:
        assert [b[1] for b in run['banks']]==[3,0,1,2,2],(mode,run['banks'])
        return report
    rows=np.array(run['stats'])
    assert len(rows)==765 and np.array_equal(rows[:,1],np.arange(765))
    assert np.all(rows[:,3]==settings[0])
    enabled=(rows[:,3]>0)&(rows[:,2]!=-4)
    assert np.array_equal(rows[:,14]>0,enabled)
    assert np.array_equal(rows[:,12:14],rows[:,14:16])
    assert all(int(row['linear_free'])==q[5] and int(row['vram_free'])==q[6] for q,row in zip(rows,clock))
    assert rows[:,4].max()<100000 and rows[:,5].min()>0
    def measure(part):
        return dict(peak_calls=int(part[:,[10,12,14]].sum(axis=1).max()),
           peak_triangles=int(part[:,[11,13,15]].sum(axis=1).max()),peak_cmd_percent=float(part[:,4].max())/1000,
           median_submit_us=float(np.median(part[:,7])),lcd_delta=int(part[-1,0]-part[0,0]))
    shots={}
    for part in np.split(rows,17):
        k=int(part[0,2])
        assert np.all(part[:,2]==k)
        shots[k]=dict(peak=measure(part),steady=measure(part[5:]))
    assert len(shots)==17
    assert max(shots,key=lambda k:shots[k]['peak']['peak_triangles'])==36
    for k in (36,37):assert shots[k]['steady']['peak_calls']<shots[k]['peak']['peak_calls']
    report.update(shots=shots)
    print(mode,'full table',shots[36])
    return report

def export(name,mode,tick):
    out=B/f'R35_{name}.png'
    subprocess.run(['ffmpeg.exe','-loglevel','error','-y','-i',str(image(mode,tick)),
         '-vf','crop=800:240:0:240','-frames:v','1',str(out)],check=True)
    assert np.array_equal(np.asarray(Image.open(out)),pair(mode,tick))
    return digest(out)

def movie():
    out=B/'R35_signing.mp4'
    with subprocess.Popen(['ffmpeg.exe','-y','-v','error','-f','rawvideo','-s','800x960','-pix_fmt','rgb24',
            '-r','30','-i','-','-vf','crop=800:240:0:240,scale=1600:480:flags=neighbor',
            '-an','-vcodec','libx264','-pix_fmt','yuv420p','-crf','14','-movflags','faststart',str(out)],stdin=subprocess.PIPE) as proc:
        for tick in range(1320,1862,2):proc.stdin.write(shot('normal',tick).tobytes())
    assert not proc.returncode
    return digest(out)

def main():
    proof=load(B/'eye_cull.json')
    assert not any(test['missing'] for test in proof['opaque_coverage'].values())
    assert not any(mode['max_rgb'] for mode in proof['summary'].values())
    for name,sha in proof['sha256'].items():
        assert digest(input_file(P, name))==sha,name
    runs={m:check(m) for m in ('normal','half','flat','double','live','new','stress','single','preview')}
    cached=[]
    for t in range(274,360):
        if not all(str(t) in runs[m]['top_eye_differences'] for m in ('single','stress')):continue
        a,b=(shot(m,t) for m in ('single','stress'))
        assert a.shape==b.shape==(480,400,3) and np.array_equal(a[240:360],b[240:360]),t
        cached.append(t)
    assert len(cached)>=8
    matches={}
    exports={}
    for name,mode,t in [('corridor','normal',600),('corridor_empty','double',944),('bottle','double',375),('signature','normal',1750),('table','preview',294),
                        ('health','preview',519),('console','preview',564),('car','preview',744)]:
        if name!='signature':
            matches[name]=match(pair(mode,t))
            assert matches[name]['p95_abs']<=4
        exports[name]=export(name,mode,t)
    exports['movie']=movie()
    sd=B/'BuckshotRoulette_R35_Old3DS_SD.zip'
    with ZipFile(sd) as archive:
        assert archive.read('3ds/BuckshotRoulette/BuckshotRoulette.3dsx')==(B/'BuckshotRoulette.3dsx').read_bytes()
    result=dict(rom=runs['normal']['app'],sd=digest(sd),coverage=digest(B/'eye_cull.json'),
            pairs=sum(r['checked_pairs'] for r in runs.values()),cached_touch_lcd=cached,
            disparity=matches,previews=exports,runs=runs)
    (B/'stereo.json').write_text(json.dumps(result,indent=2)+'\n')
    print('Stereo pairs',result['pairs'],'lower LCD',cached,'disparity',matches)
if __name__=='__main__':main()
