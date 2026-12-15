"""Check donor motion in both ARM11 traces and actual LCD pixels (Old 3DS profile)."""
from pathlib import Path
import csv, hashlib, json, re, subprocess
import cv2
import numpy as np
from PIL import Image

P=Path(__file__).resolve().parents[1]
B=P/'build'
S=B/'screens'
T=B/'stereo/donor'
def read(path):return json.loads(path.read_bytes())
def sha(buf):return hashlib.sha256(buf).hexdigest()

app=sha((P/'intermediate/donor.3dsx').read_bytes())
flat,stereo=read(S/'donor.json'),read(T/'run.json')
assert flat['sha256']==stereo['sha']==app
assert flat['options']['citra_is_new_3ds']==stereo['options']['citra_is_new_3ds']=='Old 3DS'
assert flat['process_exit'] and not flat['memory_errors'] and not flat['from_sd']
assert sha((B/flat['video']).read_bytes())==flat['video_sha256']
assert sha((T/'frame.csv').read_bytes())==stereo['clock_hash']
assert not read(T/'faults.json')['errors'] and read(T/'faults.json')['exited']
out=dict(probe=app,hardware=False,profile=stereo['version'],geometry=read(B/'pan_edges.json'))
assert out['geometry']['after_max']==0

def trace(name,path,slider):
    raw=(P/f'intermediate/az/r24-{name}.log').read_text(errors='ignore')
    s=np.array([list(map(int,m.split())) for m in re.findall(r'R34PAD ([\d -]+)',raw)])
    with path.open() as src:f=np.array(list(csv.reader(src))[1:],int)
    assert len(f)==len(s)+1 and (s[:,1]==f[:-1,1]).all() and (f[:,4]==slider).all()
    moving=(s[:,4]>-87190)&(s[:,4]<52414)
    assert not s[moving,5].any()
    donor=s[:,1]==23
    assert (s[donor,5]==(s[donor,3]>=42)).all()
    picked=(s[:,1]==21)&(s[:,2]==23)
    assert picked.any() and (s[picked,7:]==[0,8]).all()
    assert (s[picked&(s[:,3]<=24),4]==52414).all()
    assert (s[picked&(s[:,3]>=48),4]==-87190).all()
    seq=[]
    for part,screen,wait,duration,sign in [(2,23,0,36,1),(3,17,0,36,-1),(6,23,0,36,1),(7,21,24,24,-1)]:
        idx=np.flatnonzero((s[:,0]==part)&(s[:,1]==screen))
        t=s[idx,3]
        u=np.clip((t.astype(float)-wait)/duration,0,1)
        if sign<0:u=1-u
        x=-8.719065666+13.960511207*u*u*(3-2*u)
        assert abs(x-s[idx,4]/10000).max()<.00012
        seq.append((int(idx[0])*2+wait,duration,sign))
    times=f[:-1][moving]
    assert max(times[:,5])<50000
    out[name]=dict(frames=len(times),cpu_p95_ms=float(np.percentile(times[:,6],95)/1000),
                   simulated_gpu_p95_ms=float(np.percentile(times[:,7],95)/1000),
                   interval_max_ms=int(times[:,5].max())/1000,peak_command_pct=int(times[:,8].max())/10,
                   csv=sha(path.read_bytes()))
    return seq

def lcd(i,stereo_mode):
    path=T/f'{i}.png' if stereo_mode else S/f'donor_{i}.png'
    with Image.open(path) as im:
        expected=stereo['captures'][str(i)][-1] if stereo_mode else flat['screens'][str(i)]
        assert sha(im.tobytes())==expected
        a=np.asarray(im)
    if not stereo_mode:return a[240:]
    assert a.shape==(960,800,3) and np.array_equal(a[480:720,:400],a[480:720,400:])
    return a[480:720,:400]

# Measure the scrolling texture itself. Ignore duplicate video refreshes.
# The central strip stays on the table even at the far stop.
def track(seq,mode):
    result=[]
    for start,n,sign in seq:
        images=[lcd(t,mode) for t in range(start-6,start+n+8,1 if mode else 2)]
        # The LCD-space footer stays put throughout each world-space pan.
        # Player-side table ends in black. The donor-side view fills the
        # transparent gaps, so compare the entire opaque ink and shadow.
        footer=lcd(seq[0][0]-6,mode)[222:239,40:360]
        mask=footer.any(2)
        assert np.all(footer[:,:,1][mask]==255)
        shadow=np.zeros_like(mask)
        shadow[1:,1:]=mask[:-1,:-1]
        mask|=shadow
        for side in [footer[:,:160],footer[:,160:]]:
            assert (side==255).all(2).sum()>35
            assert ((side[:,:,1]==255)&(side[:,:,0]<255)).sum()>30
        assert all(np.array_equal(footer[mask],im[222:239,40:360][mask]) for im in images)
        motion=[]
        for a,b in zip(images,images[1:]):
            score=cv2.matchTemplate(b[:,45:355],a[65:175,45:355],cv2.TM_CCOEFF_NORMED)
            delta=cv2.minMaxLoc(score)[3][1]-65
            if delta:motion.append(delta)
        assert min(sign*v for v in motion)>0 and abs(sum(motion)-sign*244)<=3,motion
        assert len(motion)>=n//2-1 and max(map(abs,motion))<=36,motion
        assert abs(motion[0])<10 and abs(motion[-1])<10,motion
        result.append(dict(start=start,ticks=n,shift_px=sum(motion),steps_px=motion,footer_frames=len(images)))
    return result

for name,clock,slider in [('donor',S/'donor.csv',0),('stereo-donor',T/'frame.csv',1000)]:
    seq=trace(name,clock,slider)
    out[name]['passes']=track(seq,bool(slider))
    print(name,[v['shift_px'] for v in out[name]['passes']],out[name]['cpu_p95_ms'])
clip=B/'R35_adrenaline.mp4'
subprocess.run(['ffmpeg','-nostdin','-loglevel','error','-y','-ss','5.2','-i',str(B/flat['video']),
                '-t','14.8','-c:v','libx264','-preset','fast','-crf','13','-c:a','aac','-b:a','160k',
                '-movflags','+faststart',str(clip)],check=True)
meta=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_entries',
    'stream=codec_type,width,height,duration','-of','json',str(clip)]))
assert {k['codec_type'] for k in meta['streams']}=={'video','audio'}
assert all(abs(float(k['duration'])-14.8)<.14 for k in meta['streams'])
out['video']=dict(source=flat['video_sha256'],clip=sha(clip.read_bytes()),streams=meta['streams'])
(B/'R35_adrenaline.json').write_text(json.dumps(out,indent=2)+'\n')
