"""Place the two recorded upper LCDs side by side, keeping input timing and repeated frames."""
from pathlib import Path
import hashlib,json,subprocess
base=Path(__file__).resolve().parents[1]
old=base/'test/fixtures/r18'
report=json.loads((base/'build/recovery.json').read_bytes())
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

# Both clips start at the actual return cue from the Godot trace, matching
# independent timings across emulator runs. Do not show the earlier impact.
sources=[]
rows=[]
for j,(version,folder) in enumerate([('old',old),('current',base)]):
 meta=report[version]
 run=json.loads((folder/'build/screens/showcase.json').read_bytes())
 path=folder/'build'/run['video']
 assert hashlib.sha256(path.read_bytes()).hexdigest()==meta['video']
 sources+=['-i',str(path)]
 rows.append(f'[{j}:v]crop=800:480:0:0,split=2[u{j}][v{j}]')
 for a,k in enumerate(['u','v']):
  start=meta['samples'][a]['lcd_tick']//2
  rows.append(f'[{k}{j}]trim=start_frame={start}:end_frame={start+75},setpts=PTS-STARTPTS[{k}{j}cut]')
rows.extend(['[u0cut][u1cut]hstack[cuffed]','[v0cut][v1cut]hstack[plain]',
 '[cuffed][plain]concat=n=2:v=1:a=0,split=2[full][small]',
 '[small]crop=1600:180:0:100,split=2[west][east]',
 '[west]crop=300:180:250:0[left]','[east]crop=300:180:1050:0[right]',
 '[left][right]hstack,scale=1600:480:flags=neighbor,setpts=2*(PTS-STARTPTS),fps=30[detail]',
 '[full][detail]concat=n=2:v=1:a=0[v]'])
save('R18_left_R24_right.mp4',sources,';'.join(rows),(1600,480),450,['-an'])

# Show the car transition through the complete exit, including the two
# different loop periods. Source is the test build, with its original audio.
run=json.loads((base/'build/screens/showcase.json').read_bytes())
start,end=[t//2 for t in run['bank_frames'][-2:]]
save('R24_car.mp4',['-i',str(base/'build'/run['video'])],
 f'[0:v]trim=start_frame={start}:end_frame={end},setpts=PTS-STARTPTS[v];[0:a]atrim=start={start/30}:end={end/30},asetpts=PTS-STARTPTS[a]',
 (800,960),end-start,['-map','[a]','-c:a','aac','-b:a','160k'])
