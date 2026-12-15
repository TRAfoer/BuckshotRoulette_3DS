"""Compare the recorded R24 entrance AAC against the game bank, without booting a core."""
from functools import cache
from hashlib import sha256
from pathlib import Path
import json,re,struct,subprocess,sys
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
NDS=ROOT.parent/'NDS/nds_first_person_test'
sys.path.insert(0,str(NDS/'tools'))
from export_original_audio import decode_ds_ima

def verify():
 build=ROOT/'build'
 run=json.loads((build/'screens/entrance.json').read_bytes())
 movie=build/run['video']
 assert run['from_sd'] and run['process_exit'] and not run['memory_errors']
 assert sha256(movie.read_bytes()).hexdigest()==run['video_sha256']
 app=(build/'BuckshotRoulette.3dsx').read_bytes()
 bank=(ROOT/'romfs/sfx.bin').read_bytes()
 assert sha256(app).hexdigest()==run['sha256'] and bank in app
 offsets=struct.unpack_from('<148I',bank)
 table=(NDS/'source_playable/play_audio_assets.h').read_text()
 reference=(NDS/'nitrofs_independent_layers_release/audio/soundbank.bin').read_bytes()
 @cache
 def samples(key):
  match=re.search(r'\{(\d+)u, (\d+)u, \d+u, (\d+)u, 22050, .*?\}, /\* '+str(key)+' ',table)
  start,size,count=map(int,match.groups())
  data=bank[offsets[key]:offsets[key]+size]
  assert data==reference[start:start+size],key
  # Only the first six seconds are needed, even for the 116 s question.
  return decode_ds_ima(data[:4+6*11025]).astype(float)[:count]
 raw=subprocess.check_output(['ffmpeg','-v','error','-i',str(movie),'-vn','-ac','1',
                              '-ar','22050','-f','s16le','-'],
                             creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
 pcm=np.frombuffer(raw,'<i2').astype(float)
 per_tick=22050/60
 def match(key,tick,ratio,pitch=1.,skip=0.,length=.45,window=16):
  # First differences attenuate unrelated bass. Normalize each candidate
  # window independently of the guest's volume, mixer and AAC encoder.
  source=samples(key)
  x=(skip*22050+np.arange(round(length*22050)))*ratio*pitch
  assert x[-1]<source.size
  ref=np.diff(np.interp(x,np.arange(source.size),source))
  start=round((tick-window)*per_tick+skip*22050)
  segment=np.diff(pcm[start:start+x.size+round(window*2*per_tick)])
  n=1<<(segment.size+ref.size-1).bit_length()
  conv=np.fft.irfft(np.fft.rfft(segment,n)*np.fft.rfft(ref[::-1],n),n)
  corr=conv[ref.size-1:segment.size]
  sums=np.cumsum(np.r_[0.,segment**2])
  energy=sums[ref.size:]-sums[:-ref.size]
  score=corr/np.sqrt((ref@ref+1)*(energy+1))
  i=score.argmax()
  return float(score[i]),float((start+i-skip*22050)/per_tick)
 taps=sorted((int(t),xy) for t,xy in run['taps'].items())
 assert [pos for t,pos in taps]==[[160,90],[78,140],[232,162],[78,140],[90,162],[160,120],[160,120]]
 _,grab1,no,grab2,yes,lobby,back=[t for t,pos in taps]
 # boot.py retimes all audio together from guest VBlank to 60 ticks/s.
 # Estimate that small common rate correction once, never per event.
 ratio=max((1+i/10000 for i in range(-8,61)),key=lambda r:match(100,no,r)[0])
 evidence={}
 def cue(label,key,tick,**options):
  score,at=match(key,tick,ratio,**options)
  assert score>.30 and -2<=at-tick<=options.get('window',16),(label,score,at,tick)
  evidence[label]=dict(score=round(score,4),clip_start_tick=round(at,2),
                       matched_from_tick=round(at+60*options.get('skip',0),2))
  return at
 for label,grab,answer in [('no',grab1,no),('yes',grab2,yes)]:
  pickup=cue(label+'_pickup',99,grab)
  prompt=cue(label+'_question',98,grab+36,pitch=.85,skip=1.35,length=.55)
  assert abs(prompt-pickup-36)<12
  select=cue(label+'_reply',100,answer)
  tail=cue(label+'_tail',100,answer,skip=2.6,length=.75)
  assert abs(tail-select)<2
  stopped,_=match(98,grab+36,ratio,pitch=.85,skip=4.,length=.55)
  assert stopped<.20,(label,'question still audible',stopped)
  evidence[label+'_question']['after_reply_score']=round(stopped,4)
 for label,key,tap,skip in [('bathroom',83,lobby,1.4),('backroom',82,back,3.4)]:
  onset=cue(label,key,tap,window=7)
  aligned=cue(label+'_impact',key,tap,skip=skip,window=7)
  assert abs(onset-aligned)<2
  data=samples(key)
  bounds=np.arange(0,data.size,per_tick).astype(int)
  peak=np.add.reduceat(data**2,bounds).argmax()
  evidence[label+'_impact']['estimated_peak_tick']=round(float(aligned+peak/ratio),2)
 # A muted interval above 100 ms during either room load is audible
 # even when each of the individual sound effects matched correctly.
 edges=np.arange(0,pcm.size,per_tick).astype(int)
 rms=np.sqrt(np.add.reduceat(pcm**2,edges)/per_tick)
 silent=np.flatnonzero(rms<3.)
 gaps=[[int(g[0]),int(g[-1])] for g in np.split(silent,np.flatnonzero(np.diff(silent)>1)+1)
       if len(g)>6 and g[0]>=grab1]
 assert not gaps,('Unexpected audio gap, start/end ticks',gaps)
 return dict(app=run['sha256'],video=run['video_sha256'],rate_ratio=ratio,cues=evidence,
             silent_intervals=gaps)

if __name__=='__main__':
 print(json.dumps(verify(),indent=2))
