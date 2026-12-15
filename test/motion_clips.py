"""Export unbroken emulator footage plus matched, magnified head motion."""
from pathlib import Path
import subprocess,hashlib,json,numpy as np
P=Path(__file__).resolve().parents[1]
B=P/'build'
def data(path):return json.loads(path.read_bytes())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def run(*args):
    return subprocess.check_output(['ffmpeg.exe','-v','error','-y',*map(str,args)])
def movie(folder,mode):
    r=data(folder/'screens'/f'{mode}.json')
    source=folder/r['video']
    assert r['process_exit'] and not r['memory_errors'] and sha(source)==r['video_sha256']
    return source
normal=movie(B,'normal')
old=movie(P/'test/fixtures/r22/build','showcase')
new=movie(B,'showcase')
args=['-c:v','libx264','-pix_fmt','yuv420p','-crf','14','-preset','veryfast','-movflags','faststart']
clip=B/'R24_play.mp4'
run('-ss',53,'-i',normal,'-t',19,*args,'-c:a','aac','-b:a','192k',clip)
# Measure the time offset on the playing area below the face. The two
# tests have the same 60 Hz scripted cues but staggered initial LCD swaps.
def samples(src):
    raw=run('-i',src,'-t',13,'-an','-vf','crop=800:200:0:260,scale=160:40:flags=area','-pix_fmt','gray','-f','rawvideo','-')
    return np.frombuffer(raw,'u1').reshape(-1,40,160).astype('i2')
l,r=samples(old),samples(new)
scores={k:float(np.mean(abs(l[115+k:343+k]-r[115:343]))) for k in range(-6,7)}
lag=min(scores,key=scores.get)
assert abs(lag)<6
out=B/'R24_head.mp4'
filters=[]
for slot,start in [(0,105+lag),(1,105)]:
    filters.append(f'[{slot}:v]trim=start_frame={start}:end_frame={start+240},setpts=PTS-STARTPTS,crop=264:224:268:32,scale=528:448:flags=neighbor[s{slot}]')
run('-i',old,'-i',new,'-filter_complex',';'.join(filters+['[s0][s1]hstack=inputs=2[v]']),'-map','[v]','-an',*args,out)
# An independent comparison of the same two moving poses on the upper LCD.
def frames(source):
    raw=run('-ss',3,'-i',source,'-t',10,'-vf','crop=128:128:336:100','-an','-pix_fmt','rgb24','-f','rawvideo','-')
    return np.frombuffer(raw,'u1').reshape(-1,128,128,3).astype('i2')
a,b=frames(old),frames(new)
diffs=[]
for k in [165,225,250,255,268,270,310]:
    delta=b[k-90]-a[k-90+lag]
    diffs.append([k,int((abs(delta).max(axis=-1)>24).sum()),round(float(delta.mean()),3)])
assert max(d[1] for d in diffs)>400
info=dict(alignment_frames=lag,score=scores,upper_changes=diffs,
          normal=sha(normal),previous=sha(old),current=sha(new),play=sha(clip),head=sha(out))
(B/'motion_clips.json').write_text(json.dumps(info,indent=2)+'\n')
print('lag',lag,'changed samples',diffs)
