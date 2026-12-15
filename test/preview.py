"""Assemble a sound preview from the actual two LCDs and captured stereo tracks."""
from pathlib import Path
import hashlib, json, subprocess, sys
from array import array

P=Path(__file__).resolve().parents[1]
B=P/'build'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def capture(mode):return json.loads((B/f'screens/{mode}.json').read_bytes())
rom=sha(B/'BuckshotRoulette.3dsx')
qa=sha(P/'intermediate/showcase.3dsx')
assert qa!=rom
if '--slide' in sys.argv:
    name='R24_slide'
    cuts=[('normal',2070,2352)]
elif '--table' in sys.argv:
    # Retail footage only. Signature, deck, round intro and uninterrupted
    # table reveal. Item movement and target selection are from a touch run.
    name='R24_preview'
    cuts=[('normal',1600,1960),('normal',2090,2300),('touch',2700,3190),
          ('touch',4090,4400),('normal',3160,3420)]
else:
    name='R24_details'
    cuts=[('entrance',160,582),('entrance',640,1126),('club',180,1602)]
args=['ffmpeg.exe','-y','-loglevel','error']
chains=[];pairs=[];segments=[]
for i,(mode,a,b) in enumerate(cuts):
    session=capture(mode)
    assert session['sha256']==rom and session['from_sd']
    assert session['process_exit'] and session['audible']>0 and not session['memory_errors']
    source=B/(mode+'_old3ds.mp4')
    assert session['video_sha256']==sha(source)
    assert a%2==b%2==0 and 0<=a<b<=session['frames']
    args+=['-i',str(source)]
    chains.append(f'[{i}:v]trim=start_frame={a//2}:end_frame={b//2},setpts=PTS-STARTPTS[v{i}]')
    chains.append(f'[{i}:a]aresample=48000,atrim=start_sample={a*800}:end_sample={b*800},asetpts=PTS-STARTPTS[a{i}]')
    pairs.append(f'[v{i}][a{i}]')
    segments.append(dict(mode=mode,start=a,end=b,video=sha(source)))
chains.append(''.join(pairs)+f'concat=n={len(cuts)}:v=1:a=1[v][a]')
out=B/(name+'.mp4')
subprocess.run(args+['-filter_complex',';'.join(chains),'-map','[v]','-map','[a]',
    '-c:v','libx264','-preset','veryfast','-crf','14','-pix_fmt','yuv420p','-c:a','aac',
    '-b:a','160k','-movflags','+faststart',str(out)],check=True)
v,a=json.loads(subprocess.check_output(['ffprobe.exe','-v','error','-show_streams','-of','json',str(out)]))['streams']
frames=sum(b-a for _,a,b in cuts)//2
assert v['codec_name']=='h264' and v['width']==800 and v['height']==960 and v['r_frame_rate']=='30/1'
assert int(v['nb_frames'])==frames and abs(float(a['duration'])-frames/30)<.04
assert a['codec_name']=='aac' and int(a['sample_rate'])==48000 and a['channels']==2
pcm=array('h',subprocess.check_output(['ffmpeg.exe','-v','error','-i',str(out),'-vn','-ac','1','-ar','16000','-f','s16le','-']))
assert max(pcm)>1000 and min(pcm)<-1000
report=dict(sha256=sha(out),rom=rom,showcase=qa,fps=30,frames=frames,seconds=frames/30,
    audio=dict(codec='aac',channels=2,rate=48000,peak=max(map(abs,pcm))),segments=segments)
(B/(name+'.json')).write_text(json.dumps(report,indent=2)+'\n')
print('Preview',frames,frames/30,report['audio'])
