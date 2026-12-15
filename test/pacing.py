"""Match frontend LCD ticks to actual Godot submissions. Never count authored camera holds as stalls."""
from pathlib import Path
import hashlib, itertools, json, re, subprocess, sys
import numpy as np
here=Path(__file__).resolve().parents[1]
root=Path(sys.argv[1]).resolve() if len(sys.argv)>1 else here
build=root/'build'
report={}
def read(path):return json.loads(path.read_bytes())
def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def longest_repeat(movie,tick):
 # Check 80 video frames before through 24 after a switch. Ignore minor
 # compression noise. Only the top LCD is expected to move continuously
 # here (club lighting during the held pose, then the dealer settling in).
 start=tick//2-80
 assert start>=0
 raw=subprocess.check_output(['ffmpeg','-v','error','-ss',str(start/30),'-i',str(movie),
   '-an','-frames:v','105','-vf','crop=800:480:0:0,scale=400:240:flags=neighbor',
   '-f','rawvideo','-pix_fmt','gray','-'],creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
 frames=np.frombuffer(raw,'u1').reshape(105,240,400)
 changes=(abs(np.diff(frames.astype(np.int16),axis=0))>12).sum((1,2))
 return max([len(list(group)) for still,group in itertools.groupby(changes<10) if still]+[0])
sha=read(build/'manifest.json')['BuckshotRoulette.3dsx']['sha256']
assert digest(build/'BuckshotRoulette.3dsx')==sha
modes=sys.argv[2:] or ['normal','entrance','club','touch','nodsp','options','double','replay','reread','waiver','campaign','marathon','joined']
for mode in modes:
 run=read(build/'screens'/f'{mode}.json')
 assert run['sha256']==sha and run['process_exit'] and not run['memory_errors']
 logs=[p for p in (root/'intermediate/az').glob('r*-'+mode+'.log') if re.fullmatch(r'r[0-9]+-'+re.escape(mode)+r'\.log',p.name)]
 assert len(logs)==1
 log=logs[0].read_bytes()
 assert digest(logs[0])==read(build/'screens'/f'{mode}_faults.json')['log']
 frames=re.findall(rb'R\d+CAM place=\d+ .*?frame=(\d+)',log)
 trace=list(zip(run['camera_frames'],map(int,frames),strict=True))
 # Game draws at 30 Hz. The frontend video clock is 60 Hz. Blocking SD reads
 # advance only the latter. Stop before scripted pause or exit.
 stop=min(int(t) for t,v in run['inputs'].items() if v==2)
 windows=[(t,u,u-t-2*(b-a)) for (t,a),(u,b) in zip(trace,trace[1:]) if 0<=t<u<=stop and b>a]
 assert len(windows)>10 and windows[-1][1]>stop-90
 switches=run['bank_frames'][1:]
 if mode not in ('options','joined'):assert [a[0] for a in run['banks']][:4]==[3,0,1,2]
 worst=max(windows,key=lambda r:r[2])
 report[mode]=dict(banks=switches,windows=len(windows),worst=worst,
                   excess_ticks=[max([d for t,u,d in windows if t<=s<=u]+[0]) for s in switches],
                   over_budget=[w for w in windows if w[2]>3])
 if mode=='entrance':
  movie=build/run['video']
  assert digest(movie)==run['video_sha256']
  report[mode]['repeated_video_frames']=[longest_repeat(movie,t) for t in switches[1:3]]
  report[mode]['video_sha256']=run['video_sha256']
 print(mode,report[mode])
if root==here and len(sys.argv)==1:
 (build/'pacing.json').write_text(json.dumps(dict(sha256=sha,runs=report),indent=2)+'\n')
if 'entrance' in report:
 assert max(report['entrance']['repeated_video_frames'])<=2, 'visible freeze across door cut' 
assert not any(r['over_budget'] for r in report.values()),'more than three extra LCD refreshes during a running scene'
