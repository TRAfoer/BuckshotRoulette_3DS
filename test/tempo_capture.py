"""Compare the actual emulator LCDs, game clock and asset inputs of the QA reel."""
from pathlib import Path
if __package__:from .fixture_paths import input_file
else:from fixture_paths import input_file
import hashlib,json,re,subprocess
from PIL import Image
import numpy as np

P=Path(__file__).resolve().parents[1]
B=P/'build'
S=B/'screens'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):return json.loads(p.read_bytes())
run=read(S/'tempo.json')
video=B/run['video']
assert run['sha256']==sha(P/'intermediate/showcase.3dsx')==read(S/'showcase.json')['sha256']
assert run['video_sha256']==sha(video) and not run['memory_errors'] and run['process_exit']
assert run['audible'] and run['options']['citra_is_new_3ds']=='Old 3DS'
for f in ('tempo','finish_layer'):
    for p,h in read(B/(f+'.json'))['inputs'].items():assert sha(input_file(P,p))==h,p
curve=list(map(int,re.findall(r'\d+',(B/'tempo_keys.h').read_text().split('={')[-1])))
assert len(curve)==638 and curve[0]==0 and curve[-1]==420
report=dict(qa=run['sha256'],video=run['video_sha256'],loading=[],finishes=[])
screens=sorted(map(int,run['screens']))
def frame(row):
    t=min(screens,key=lambda n:abs(n-row[0]-2))
    assert abs(t-row[0]-2)<=2
    im=Image.open(S/f'tempo_{t}.png').convert('RGB')
    assert hashlib.sha256(im.tobytes()).hexdigest()==run['screens'][str(t)]
    r,g,b=np.asarray(im,dtype=int).transpose(2,0,1)
    red=(r>=146)&(g<74)&(b<74)&(r>g+100)
    light=(r>=180)&(g>=210)&(b>=145)
    return dict(tick=t,text=int(light[190:221,90:310].sum()),winner=int(light[87:125,128:217].sum()),
                top=int(red[:240].sum()),bottom=int(red[240:].sum()))
def rows(n):return [x for x in run['tempo'] if x[1]==n]
for i,spacing in ((1,.32),(2,.17)):
    data=rows(i)
    assert not any(x[4] for x in data)
    beats=[x for x in data if x[-1]==84]
    assert len(beats)==5 and all(abs(x[3]-beats[0][3]-spacing*60*j)<4 for j,x in enumerate(beats))
    text=frame(min(data,key=lambda x:abs(x[3]-160)))
    assert text['text']>400 if i==1 else text['text']<100
    report['loading'].append(dict(ticks=[x[0] for x in beats],interval=(beats[-1][0]-beats[0][0])/240,dialogue=text))
for i in (3,4):
    data=rows(i)
    start=next(x for x in data if x[4])
    end=next(x for x in data if x[0]>start[0] and not x[4])
    span=end[0]-start[0]
    assert abs(span-637)<=4 and 420<=end[2]-start[2]<=423
    for t,_,now,age,slow,elapsed,fx in data:
        assert bool(slow)==(start[0]<=t<end[0])
        if slow:
            assert elapsed==now-start[2]
            assert abs(curve[min(t-start[0],637)]-elapsed)<=4
    events=[(x[-1],x[2]-start[2]) for x in data if x[-1]>=0]
    assert [k for k,_ in events]==[146,32,127,147,127]
    assert all(abs(t-goal)<=3 for (_,t),goal in zip(events,(0,24,240,300,440)))
    def at(t):return frame(min(data,key=lambda x:abs(x[2]-start[2]-t)))
    effect,clear,dark,winner=[at(t) for t in (25,152,255,350)]
    assert effect['top']>1500 and effect['bottom']<40 and clear['top']<50
    assert dark['winner']<10 and winner['winner']>200
    report['finishes'].append(dict(start=start[0],wall_ticks=span,events=events,effect=effect,clear=clear,dark=dark,winner=winner))
# Match the first beat on the two top LCDs without drawing any new captions.
# Put the ordinary take on the left and the faster take on the right.
first=[s['ticks'][0]//2 for s in report['loading']]
filters='[0:v]crop=800:480:0:0,split=2[a][b];'
for tag,t in zip('ab',first):
    filters+=f'[{tag}]trim=start_frame={t-29}:end_frame={t+50},setpts=PTS-STARTPTS[{tag}1];'
filters+='[a1][b1]hstack=inputs=2[out]'
comparison=B/'R24_loading.mp4'
subprocess.run(['ffmpeg.exe','-y','-loglevel','error','-i',str(video),'-filter_complex',filters,
    '-map','[out]','-c:v','libx264','-pix_fmt','yuv420p','-crf','14','-movflags','+faststart',str(comparison)],check=True)
report['comparison']=sha(comparison)

# The first visit always uses WAIVER. Compare the two unmodified LCDs
# from the shipping binary, aligned on the same first-door input.
app=sha(B/'BuckshotRoulette.3dsx')
inputs=[]
filters=[]
masks=[]
report['sd']=app
report['routes']={}
for index,(mode,start,tick) in enumerate((('normal',190,1150),('double',530,1500))):
    session=read(S/(mode+'.json'))
    assert session['from_sd'] and session['sha256']==app and session['inputs'][str(start)]==8
    movie=B/session['video']
    assert sha(movie)==session['video_sha256']
    lcd=Image.open(S/f'{mode}_{tick}.png').convert('RGB')
    assert hashlib.sha256(lcd.tobytes()).hexdigest()==session['screens'][str(tick)]
    masks.append((np.asarray(lcd)[190:220,60:340]>225).all(axis=2))
    report['routes'][mode]=dict(start=start,waiver=tick,source=session['video_sha256'])
    inputs+=['-i',str(movie)]
    filters.append(f'[{index}:v]trim=start_frame={start//2}:end_frame={start//2+600},setpts=PTS-STARTPTS[v{index}]')
assert np.array_equal(*masks) and masks[0].sum()>350
filters+=['[v0][v1]hstack=inputs=2[out]','[0:a]atrim=start_sample=139650:duration=20,asetpts=PTS-STARTPTS[sound]']
routes=B/'R24_routes.mp4'
subprocess.run(['ffmpeg.exe','-y','-loglevel','error',*inputs,'-filter_complex',';'.join(filters),
    '-map','[out]','-map','[sound]','-c:v','libx264','-preset','veryfast','-pix_fmt','yuv420p',
    '-crf','14','-c:a','aac','-b:a','160k','-movflags','+faststart',str(routes)],check=True)
report['route_comparison']=sha(routes)
(B/'tempo_capture.json').write_text(json.dumps(report,indent=2)+'\n')
print('Captured intervals and slow-motion duration in LCD ticks', [s['interval'] for s in report['loading']],
      [s['wall_ticks'] for s in report['finishes']])
