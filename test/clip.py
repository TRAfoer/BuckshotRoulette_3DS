"""Matching excerpts from the actual two builds, without changes to the UI."""
from pathlib import Path
import json,subprocess,hashlib
B=Path(__file__).resolve().parents[1]/'build'
old=B.parent/'test/fixtures/r10/build'
def load(p):return json.loads(p.read_bytes())
def verify(folder):
 run=load(folder/'screens/touch.json')
 # Each release has its own program name.
 programs=[entry for name,entry in load(folder/'manifest.json').items() if name.endswith('.3dsx')]
 assert len(programs)==1 and run['sha256']==programs[0]['sha256']
 return run
current,prior=verify(B),verify(old)
# Use the same first round for the side by side. Later inventories vary with game seed.
for folder,session in ((B,current),(old,prior)):
 assert load(folder/'screens/normal.json')['sha256']==session['sha256']
cuts=[(1410,1760),(2220,3650),(4100,4700),(5370,6850)]
sidecuts=[[(1250,1560),(1930,2130),(2140,2620),(2670,2820)],[(1250,1560),(1930,2130),(2356,2836),(3066,3216)]]
def edit(ranges):
 return 'select='+'+'.join('between(n\\,%d\\,%d)'%(a//2,b//2-1) for a,b in ranges)+',setpts=N/(30*TB)'
extra=B/'replay_old3ds.mp4'
replay=[(4020,4540)] if extra.exists() and load(B/'screens/replay.json')['sha256']==current['sha256'] else []
def movie(title,folders):
 file=B/(title+'.mp4')
 args=['ffmpeg.exe','-loglevel','error','-y']
 source='normal' if len(folders)==2 else 'touch'
 for f in folders:args+=['-i',str(f/(source+'_old3ds.mp4'))]
 if len(folders)==2:
  args+=['-filter_complex',f'[0:v]{edit(sidecuts[0])}[a];[1:v]{edit(sidecuts[1])}[b];[a][b]hstack=inputs=2[out]','-map','[out]']
 elif replay:
  args+=['-i',str(extra),'-filter_complex',f'[0:v]{edit(cuts)}[a];[1:v]{edit(replay)}[b];[a][b]concat=n=2:v=1:a=0[out]','-map','[out]']
 else:args+=['-vf',edit(cuts)]
 subprocess.run(args+['-an','-c:v','libx264','-preset','veryfast','-pix_fmt','yuv420p','-crf','14','-movflags','+faststart',str(file)],check=True)
 probe=load_stream(file)
 assert probe['width']==800*len(folders) and probe['height']==960
 assert int(probe['nb_frames'])==sum(b-a for a,b in (cuts+replay if len(folders)==1 else sidecuts[0]))//2
 probe['sha256']=hashlib.sha256(file.read_bytes()).hexdigest()
 print(file.name,probe)
 return probe
def load_stream(file):
 return json.loads(subprocess.check_output(['ffprobe.exe','-v','error','-show_entries','stream=width,height,duration,nb_frames','-of','json',str(file)]))['streams'][0]
report=dict(rom=current['sha256'],old=prior['sha256'],ticks60=cuts,alternateTicks=replay,comparisonTicks=sidecuts,check=movie('R24_motion',[B]),comparison=movie('R10_R24_motion',[old,B]))
rehearsal=load(B/'screens/showcase.json')
app=B.parent/'intermediate/showcase.3dsx'
assert rehearsal['sha256']==hashlib.sha256(app.read_bytes()).hexdigest()!=current['sha256']
assert rehearsal['process_exit'] and rehearsal['options']['citra_is_new_3ds']=='Old 3DS'
video=B/'showcase_old3ds.mp4'
timeline=[list(map(int,row.split())) for row in (B/'showcase.tsv').read_text().splitlines()]
meta=load_stream(video)
assert len(timeline)==58 and int(meta['nb_frames'])*2==sum(timeline[-1][1:])+420+sum(timeline[-1][1:])%2
assert all(a[1]+a[2]==b[1] for a,b in zip(timeline,timeline[1:]))
# QA build only. Include the result labels and both choice focus states.
ranges=[(12336,13194),(13200,13536),(13546,14392),(14424,14622),(14688,14872),(14924,15114),(15204,15538),(15700,16574),(16580,17318),(17670,17818)]
# SD reads suspend the scene clock. Use the emulator's observed transfers to
# exclude the frozen image between the car and the two views of the table.
car,table=(t//2*2 for t in rehearsal['bank_frames'][-2:])
assert [row[0] for row in rehearsal['banks'][-2:]]==[4,2] and table-car>=timeline[55][2]-20
ranges.extend([(car,car+timeline[55][2]),(table+72,table+timeline[56][2]+timeline[57][2]-8)])
focus=B/'R24_rounds.mp4'
filters=f'[0:v]{edit(ranges)}[preview]'
subprocess.run(['ffmpeg.exe','-loglevel','error','-y','-i',str(video),'-filter_complex',filters,'-map','[preview]','-an',
 '-c:v','libx264','-crf','14','-preset','veryfast','-pix_fmt','yuv420p','-movflags','+faststart',str(focus)],check=True)
short=load_stream(focus)
assert int(short['nb_frames'])==sum(b-a for a,b in ranges)//2
report['table']=dict(ticks=ranges,sha256=hashlib.sha256(focus.read_bytes()).hexdigest(),**short)
print('table',short)
# Dedicated QA excerpts. Keep the first-person action and the dealer's two
# outcomes separate from the retail entrance recording. No labels or overlays.
assert rehearsal["video_sha256"]==hashlib.sha256(video.read_bytes()).hexdigest()
def excerpt(file,spans):
 parts=[];pairs=[]
 for i,(a,b) in enumerate(spans):
  assert a%2==b%2==0 and 0<=a<b<=int(meta['nb_frames'])*2
  parts.append(f'[0:v]trim=start_frame={a//2}:end_frame={b//2},setpts=PTS-STARTPTS[v{i}]')
  parts.append(f'[0:a]aresample=48000,atrim=start_sample={a*800}:end_sample={b*800},asetpts=PTS-STARTPTS[a{i}]')
  pairs.append(f'[v{i}][a{i}]')
 parts.append(''.join(pairs)+f'concat=n={len(spans)}:v=1:a=1[v][a]')
 subprocess.run(['ffmpeg.exe','-loglevel','error','-y','-i',str(video),'-filter_complex',';'.join(parts),
  '-map','[v]','-map','[a]','-c:v','libx264','-crf','14','-preset','veryfast','-pix_fmt','yuv420p',
  '-c:a','aac','-b:a','160k','-movflags','+faststart',str(file)],check=True)
 info=load_stream(file)
 assert int(info['nb_frames'])==sum(b-a for a,b in spans)//2
 return dict(ticks=spans,sha256=hashlib.sha256(file.read_bytes()).hexdigest(),**info)
def span(k,start=0,stop=None):
 key,t,n=timeline[k]
 assert key==k
 return [(t+start)//2*2,(t+(n if stop is None else stop))//2*2]
report['medicine']=excerpt(B/'R24_medicine.mp4',[span(k) for k in (23,8,12)])
report['lighting']=excerpt(B/'R24_lighting.mp4',[span(4,60,324),span(19,30,236),span(24),span(25,52),[8458,9128],[car,car+1070]])
report['showcase']=dict(testApp=rehearsal['sha256'],video=hashlib.sha256(video.read_bytes()).hexdigest(),timeline=timeline,**meta)
(B/'R24_motion.json').write_text(json.dumps(report,indent=2))

