"""Cut an uninterrupted 10 s excerpt from R24's normal SD recording.

Run python -B test/sign_clip.py from the project root after test/boot.py normal --sd --video.
"""
from pathlib import Path
from hashlib import sha256
import json
import os
import subprocess
import numpy as np

P=Path(__file__).resolve().parents[1]
B=P/'build'
SRC=B/'normal_old3ds.mp4'
OUT=B/'R24_sign.mp4'
FIRST,LIMIT=1368,1968  # 60 Hz ticks. Keep the rests before pickup and after the slide.
FPS,RATE=30,44100
FRAMES=(LIMIT-FIRST)//2
SAMPLES=FRAMES*RATE//FPS

def digest(p):return sha256(p.read_bytes()).hexdigest()
def read(p):return json.loads(p.read_bytes())

def probe(file):
    streams=json.loads(subprocess.check_output([
        'ffprobe.exe','-v','error','-show_streams','-of','json',str(file)]))['streams']
    v,a=streams
    assert (v['width'],v['height'],v['codec_name'],v['r_frame_rate'])==(800,960,'h264','30/1')
    assert (a['codec_name'],a['channels'],int(a['sample_rate']))==('aac',2,RATE)
    assert float(a['start_time'])==float(v['start_time'])==0
    return v,a

def audio(file):
    raw=subprocess.check_output(['ffmpeg.exe','-v','error','-i',str(file),'-vn',
                                 '-f','f32le','-c:a','pcm_f32le','-'])
    return np.frombuffer(raw,'<f4').reshape(-1,2)

def main():
    os.environ['TEMP']=os.environ['TMP']=str(P/'intermediate')
    run=read(B/'screens/normal.json')
    app=digest(B/'BuckshotRoulette.3dsx')
    assert run['sha256']==read(B/'manifest.json')['BuckshotRoulette.3dsx']['sha256']==app
    assert run['from_sd'] and run['process_exit'] and run['audible'] and not run['memory_errors']
    assert run['video']==SRC.name and run['video_sha256']==digest(SRC)
    assert run['options']['citra_is_new_3ds']=='Old 3DS'
    v,_=probe(SRC)
    assert LIMIT<=int(v['nb_frames'])*2 and FIRST%2==LIMIT%2==0
    assert FIRST<1420<1620<1660<1690<run['bank_frames'][-1]<LIMIT-54
    # Use the same source clock for both tracks. No crop, annotations,
    # retiming, gain adjustment or cuts inside the signature sequence.
    filters=(f'[0:v]trim=start_frame={FIRST//2}:end_frame={LIMIT//2},setpts=PTS-STARTPTS[v];'
             f'[0:a]atrim=start_sample={FIRST*RATE//60}:end_sample={LIMIT*RATE//60},asetpts=PTS-STARTPTS[a]')
    subprocess.run(['ffmpeg.exe','-nostdin','-v','error','-y','-i',str(SRC),
        '-filter_complex',filters,'-map','[v]','-map','[a]','-c:v','libx264','-crf','11',
        '-preset','medium','-pix_fmt','yuv420p','-c:a','aac','-b:a','224k',
        '-movflags','+faststart',str(OUT)],check=True)
    v,a=probe(OUT)
    assert int(v['nb_frames'])==FRAMES
    assert abs(float(v['duration'])-FRAMES/FPS)<.0001
    assert abs(float(a['duration'])-SAMPLES/RATE)<.001
    # AAC can append one partially filled frame. Compare both channels
    # sample-aligned over every second, including the beginning and end.
    source=audio(SRC)[FIRST*RATE//60:LIMIT*RATE//60]
    output=audio(OUT)
    assert SAMPLES<=len(output)<SAMPLES+1024
    corr=[]
    for t in range(0,SAMPLES,RATE):
        for ch in range(2):
            x=source[t:t+RATE,ch]
            y=output[t:t+RATE,ch]
            assert np.std(x)>.001
            corr.append(float(np.corrcoef(x,y)[0,1]))
    assert min(corr)>.98
    print(OUT.name,FRAMES,'frames,',v['duration'],'s video,',a['duration'],'s stereo AAC,',
          'minimum per-second channel correlation',round(min(corr),5),'SHA256',digest(OUT))

if __name__=='__main__':main()
