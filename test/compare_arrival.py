"""Place the two recorded upper LCDs side by side, keeping input timing and repeated frames."""
from pathlib import Path
import hashlib,json,subprocess
base=Path(__file__).resolve().parents[1]
old=base/'test/fixtures/r17'
def source(directory):
 build=directory/'build'
 run=json.loads((build/'screens/club.json').read_bytes())
 movie=build/run['video']
 assert run['from_sd'] and run['process_exit'] and not run['memory_errors']
 assert hashlib.sha256(movie.read_bytes()).hexdigest()==run['video_sha256']
 assert hashlib.sha256((build/'BuckshotRoulette.3dsx').read_bytes()).hexdigest()==run['sha256']
 return run,movie
a,left=source(old)
b,right=source(base)
assert a['taps']==b['taps'] and a['inputs']==b['inputs']
options=dict(creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
def save(name,inputs,filters,size,frames,audio):
 out=base/'build'/name
 subprocess.run(['ffmpeg','-v','error','-y',*inputs,'-filter_complex',filters,'-map','[v]',
  *audio,'-c:v','libx264','-crf','14','-preset','veryfast','-pix_fmt','yuv420p','-movflags','+faststart',str(out)],check=True,**options)
 info=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_streams','-of','json',str(out)],**options))['streams']
 assert (info[0]['width'],info[0]['height'])==size and info[0]['avg_frame_rate']=='30/1'
 assert int(info[0]['nb_frames'])==frames
 assert len(info)==(1 if audio==['-an'] else 2)
 print(name,info[0]['duration'],hashlib.sha256(out.read_bytes()).hexdigest())
# Uncut from the release, including the original R24 stereo.
save('R24_arrival.mp4',['-i',str(right)],
 '[0:v]trim=start_frame=510:end_frame=780,setpts=PTS-STARTPTS[v];[0:a]atrim=start=17:end=26,asetpts=PTS-STARTPTS[a]',
 (800,960),270,['-map','[a]','-c:a','aac','-b:a','192k'])
# Both upper screens, followed by an enlarged detail at half speed.
layers=[]
for j in (0,1):
 layers.append(f'[{j}:v]split=2[u{j}][d{j}]')
 layers.append(f'[u{j}]crop=800:480:0:0,trim=start_frame=510:end_frame=750,setpts=PTS-STARTPTS[top{j}]')
 layers.append(f'[d{j}]crop=300:180:250:104,trim=start_frame=636:end_frame=729,setpts=2*(PTS-STARTPTS),fps=30,scale=800:480:flags=neighbor[detail{j}]')
layers+=['[top0][top1]hstack[wide]','[detail0][detail1]hstack[close]','[wide][close]concat=n=2:v=1:a=0[v]']
save('R17_left_R24_right.mp4',['-i',str(left),'-i',str(right)],';'.join(layers),(1600,480),426,['-an'])
