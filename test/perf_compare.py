"""Rebuild R30 measurements from the archived Azahar probe runs, not release gameplay."""
import csv
import hashlib
import json
import subprocess
from pathlib import Path
import numpy as np
from PIL import Image

P=Path(__file__).resolve().parents[1]
B=P/'build'
R=P/'intermediate/r30'
BASE=P/'work/r30-baseline/build'
def read(p):return json.loads(p.read_bytes())
def sha(data):return hashlib.sha256(data).hexdigest()
def ms(v):return round(float(v)/1000,3)
def p95(x):return ms(np.percentile(x,95))
def med(x):return float(np.median(x))

def stats(s,f):
    total=s[:,10:].reshape(-1,3,2).sum(1)
    return dict(samples=len(s),cpu_p95_ms=p95(f[:,6]),gpu_emulated_p95_ms=p95(f[:,7]),
        interval_p95_ms=p95(f[:,5]),command_peak_pct=int(f[:,8].max())/10,
        calls_median=med(total[:,0]),triangles_median=med(total[:,1]),
        calls_max=int(total[:,0].max()),triangles_max=int(total[:,1].max()))

def sample(tag,mode):
    root=R/tag/mode
    probe=R/tag.split('-')[0]/'stress.3dsx'
    report=read(root/'run.json')
    fault=read(root/'faults.json')
    assert sha(probe.read_bytes())==report['sha']==fault['app']
    assert not fault['errors'] and fault['exited']
    assert report['options']['citra_is_new_3ds']=='Old 3DS'
    assert report['clock_hash']==sha((root/'frame.csv').read_bytes())
    s=np.array(report['stats'],dtype=np.int64)
    with (root/'frame.csv').open() as file:f=np.array(list(csv.reader(file))[1:],dtype=np.int64)
    # The final quit frame has no workload or drained GPU timestamp.
    assert len(f)==len(s)+1==766 and f[-1,7]==-1
    f=f[:-1]
    assert (s[:,1]+1==f[:,0]).all() and np.array_equal(s[:,1],np.arange(765))
    assert (f[:,7]>=0).all() and (s[:,3]==(0 if mode=='single' else 1000)).all()
    assert np.array_equal(s[:,3],f[:,4]) and np.array_equal(s[:,5:7],f[:,9:11])
    assert np.max(abs(s[:,4]/100-f[:,8]))<.52
    frames={}
    for i in range(0,len(s),45):
        k=int(s[i,2])
        assert (s[i:i+45,2]==k).all() and k not in frames
        frames[k]=dict(transition=stats(s[i:i+5],f[i:i+5]),steady=stats(s[i+5:i+45],f[i+5:i+45]))
    return dict(run=tag,app=report['sha'],csv=report['clock_hash'],version=report['version'],
        settings=report['options'],errors=fault['errors'],summary=stats(s,f),shots=frames,
        linear_free_min=int(f[:,9].min()),vram_free_min=int(f[:,10].min()),
        startup_cpu_ms=ms(f[0,6]),max_interval_ms=ms(f[:,5].max()),over_50ms=int(np.sum(f[:,5]>50000)),
        submit_fps=round(1e6/np.mean(f[1:,5]),3).item())

def comparison(before,after,mode,keys,repeats):
    groups={}
    for version,tag in [('R29',before),('R30',after)]:
        runs=[sample(tag+suffix,mode) for suffix in repeats]
        rows={}
        for shot in keys:
            data=[r['shots'][shot]['steady'] for r in runs]
            rows[shot]={k:med([d[k] for d in data]) for k in data[0]}
        groups[version]=dict(median_by_shot=rows,runs=runs)
    a,b=groups.values()
    assert a['runs'][0]['settings']==b['runs'][0]['settings']
    assert all(r['linear_free_min']>=a['runs'][0]['linear_free_min'] for r in b['runs'])
    assert all(r['vram_free_min']>=a['runs'][0]['vram_free_min'] for r in b['runs'])
    assert b['median_by_shot'][36]['calls_median']<a['median_by_shot'][36]['calls_median']
    if mode!='preview':
        assert b['median_by_shot'][36]['triangles_median']<a['median_by_shot'][36]['triangles_median']
    return groups

def contact_sheet():
    # Pair the left-eye outputs at the last frame of each fixed pose.
    # No resampling, filtering, retouching or changes to the game UI.
    lines=['ffconcat version 1.0']
    tags=['focusOld','focus']
    caps={tag:read(R/tag/'preview/run.json')['captures'] for tag in tags}
    for tick in range(589,630,5):
        for tag in tags:
            path=f'{tag}/preview/{tick}.png'
            with Image.open(R/path) as im:
                assert im.size==(800,960) and sha(im.tobytes())==caps[tag][str(tick)][-1]
            lines.append('file '+path)
    src=R/'held.ffconcat'
    src.write_text('\n'.join(lines)+'\n')
    out=B/'R30_items_compare.png'
    filters=['crop=224:192:88:254','tile=2x1:padding=2:color=0x463d35',
             'pad=iw:ih+26:0:26:color=0x1b1715']
    for x,text,c in [(9,'R29','0xc6bfb5'),(235,'R30','0xffdfa0')]:
        filters.append(f'drawtext=fontfile=/Windows/Fonts/consola.ttf:text={text}:fontsize=15:x={x}:y=6:fontcolor={c}')
    filters.append('tile=3x3:padding=12:margin=12:color=0x090807')
    subprocess.run(['ffmpeg','-nostdin','-hide_banner','-loglevel','error','-y','-f','concat',
        '-i',str(src),'-vf',','.join(filters),'-frames:v','1',str(out)],check=True)
    with Image.open(out) as sheet:
        assert sheet.size==(1398,702)
        for i,tick in enumerate(range(589,630,5)):
            y=38+(i//3)*230
            for j,tag in enumerate(tags):
                x=12+(i%3)*462+226*j
                with Image.open(R/tag/f'preview/{tick}.png') as original:
                    assert sheet.crop((x,y,x+224,y+192)).tobytes()==original.crop((88,254,312,446)).tobytes()
    return dict(file=out.name,sha256=sha(out.read_bytes()),source='Each pair is R29 and R30, left eye, unscaled 224x192 crop of a 2x Azahar capture.')

def matched_frames():
    # Compare against all repeats. Frontend frame readbacks sometimes
    # catch a neighbouring LCD refresh. Require a byte-exact pair.
    def hashes(tag):
        seen={}
        for suffix in ('','-b','-c'):
            root=R/(tag+suffix)/'stress'
            for tick,capture in read(root/'run.json')['captures'].items():
                with Image.open(root/(tick+'.png')) as im:
                    digest=sha(im.tobytes())
                    assert digest==capture[-1]
                seen.setdefault(int(tick),set()).add(digest)
        return seen
    old=hashes('r29')
    new=hashes('final')
    assert old.keys()==new.keys()
    changed=sorted(t for t in new if not old[t]&new[t])
    assert all(t//45 in (6,7,13) for t in changed),changed
    return dict(method='At least one identical stereo LCD capture across three repeats on each build',
                total=len(new),matched=len(new)-len(changed),unmatched_ticks=changed)

def release(proof):
    import sys
    sys.path.insert(0,str(P))
    from perf_stats import report
    modes={}
    for name in ('flat','half','normal','double','live','new'):
        root=BASE/'stereo'/name
        data=read(root/'run.json')
        fault=read(root/'faults.json')
        assert fault['app']==data['sha']==proof['files']['BuckshotRoulette.3dsx']['sha256']
        assert fault['exited'] and not fault['errors']
        assert sha((root/'frame.csv').read_bytes())==data['clock_hash']
        metrics=report(root/'frame.csv')
        modes[name]=dict(summary=metrics['overall'],settings=data['options'],version=data['version'],
                         csv=data['clock_hash'],errors=fault['errors'],by_screen=metrics['groups'])
    return modes

def main():
    proof=read(B/'R30_verify.json')
    for name,info in proof['files'].items():
        path=BASE/name if (BASE/name).exists() else B/name
        assert sha(path.read_bytes())==info['sha256'],name
    geo=read(B/'stock_detail.json')
    assert sha((P/'romfs/stock.bin').read_bytes())==geo['sha256']
    assert geo['items']==proof['stock_meshes']
    a=read(BASE/'shared_view.json')['R30']
    results=dict(
        method='Azahar Old 3DS, separate test executable, 17 x 45 scripted frames. First five shown separately. Linear percentile within each run, median across runs. Counts include all passes. GPU is emulated C3D drawing time. Command buffer usage is not GPU utilization. Intervals measure frame submission, not LCD presentation.',
        shots='36 full 16 slots, 37 sparse, 48 delivery. In focus mode change selection every frame and hold each item five frames on shot 48. Focus mode uses 2x emulated resolution, compare within that mode only.',
        hardware_test=False,release=release(proof),stereo_pixels=matched_frames(),packages={k:v for k,v in proof['files'].items() if k.endswith(('.cia','.zip','.3dsx'))},
        items=geo['items'],stock_bytes=geo['bytes'],capacity_bytes=16*(geo['end']-geo['base']),
        sums={k:sum(item[k] for item in geo['items']) for k in ('old','table','focus')},
        single=comparison('r29','final','single',(36,37,48),['']),
        stereo=comparison('r29','final','stress',(36,37,48),['','-b','-c']),
        focus=comparison('focusOld','focus','preview',(36,37,48),['']),
        touch=a['touch'],focus_touch=a['focus_touch'],delivery=a['motion'],comparison=contact_sheet())
    for mode in ['single','stereo','focus']:
        for version,group in results[mode].items():
            print(mode,version,group['median_by_shot'][36],sum(r['over_50ms'] for r in group['runs']))
    (B/'R30_performance.json').write_text(json.dumps(results,indent=2)+'\n',encoding='utf8')

if __name__=='__main__':main()
