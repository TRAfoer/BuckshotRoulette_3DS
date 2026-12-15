"""Place the two recorded upper LCDs side by side, keeping input timing and repeated frames."""
from pathlib import Path
import hashlib,json,subprocess
base=Path(__file__).resolve().parents[1]
old=base/'test/fixtures/r16'
def source(directory):
 build=directory/'build'
 run=json.loads((build/'screens/entrance.json').read_bytes())
 movie=build/run['video']
 assert run['from_sd'] and run['process_exit'] and not run['memory_errors']
 assert hashlib.sha256(movie.read_bytes()).hexdigest()==run['video_sha256']
 assert hashlib.sha256((build/'BuckshotRoulette.3dsx').read_bytes()).hexdigest()==run['sha256']
 return run,movie
a,left=source(old)
b,right=source(base)
assert a['taps']==b['taps'] and a['inputs']==b['inputs']
out=base/'build/R16_left_R24_right.mp4'
start,end=550,1100
options=dict(creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
subprocess.run(['ffmpeg','-loglevel','error','-y','-i',str(left),'-i',str(right),
 '-filter_complex',f'[0:v][1:v]hstack=inputs=2:shortest=1,crop=1600:480:0:0,trim=start_frame={start}:end_frame={end},setpts=PTS-STARTPTS[v]',
 '-map','[v]','-an','-c:v','libx264','-crf','15','-preset','veryfast','-pix_fmt','yuv420p','-movflags','+faststart',str(out)],check=True,**options)
info=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_streams','-of','json',str(out)],**options))['streams']
assert len(info)==1 and (info[0]['width'],info[0]['height'],info[0]['avg_frame_rate'],int(info[0]['nb_frames']))==(1600,480,'30/1',end-start)
print(out.name,info[0]['duration'],hashlib.sha256(out.read_bytes()).hexdigest())
