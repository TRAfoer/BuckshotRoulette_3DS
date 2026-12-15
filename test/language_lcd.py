"""Verify real SD menu taps, preference reload and LCD pixels, then cut an A/V sample."""
import hashlib, json, shutil, subprocess
from pathlib import Path
import numpy as np
from PIL import Image
from language_layout import codes, tables, data, fonts, width, B, ROOT
def sha(data):return hashlib.sha256(data).hexdigest()
def read(f):return json.loads(f.read_bytes())
S=B/'screens'
binary=sha((B/'BuckshotRoulette.3dsx').read_bytes())
runs={}
for mode in ['langcn','langboot','langall','normal','double','touch']:
 r=runs[mode]=read(S/(mode+'.json'))
 assert r['sha256']==binary and r['process_exit'] and not r['memory_errors'] and r['from_sd']
 assert r['options']['citra_is_new_3ds']=='Old 3DS'
 if r.get('video'):assert sha((B/r['video']).read_bytes())==r['video_sha256']
def frame(mode,t):
 with Image.open(S/f'{mode}_{t}.png') as im:
  assert sha(im.tobytes())==runs[mode]['screens'][str(t)]
  return np.asarray(im).copy()
def lower(mode,t):return frame(mode,t)[240:,40:360]

def label(im,text,face,x,y,limit,color):
 w=width(face,text)
 fit=min(w,limit)
 at=0
 expected=[]
 for char in text:
  g=fonts[face][ord(char)]
  for j,bits in enumerate(g[1:]):
   for col in range(g[0]):
    if bits&(1<<col):
     expected.append((y+j,x-fit//2+(at+col)*fit//w))
  at+=g[0]
 r,c=zip(*expected)
 assert expected and (im[r,c]==color).all(),(text,y,len(expected),np.unique(im[r,c],axis=0)[:5])
 return len(expected)
out=dict(rom=binary,labels=len(data['keys']),glyphs=data['glyphs'],menu={},profile=None,samples={})
page=lower('langcn',125)
for i,code in enumerate(codes):
 text=tables[i][data['names'][i]]
 face=0 if width(1,text)>154 else 1
 col,row=divmod(i,9)
 native=label(page,text,face,80+160*col,7+22*row+(3 if face else 5),151,128 if i==0 else 255)
 # Recorded immediately after tapping each of the 17 entries. Verify the
 # language label and back button directly against the rasterized strings.
 options=lower('langall',80+i*66+55)
 caption=label(options,tables[i]['OPTIONS LANGUAGE'],2,160,23,180,128)
 back=label(options,tables[i]['RETURN'],1,160,203,316,255)
 out['menu'][code]=[native,caption,back]
cn=tables[codes.index('ZHS')]
path=ROOT/'intermediate/az/langcn/Azahar/sdmc/3ds/BuckshotRoulette'
latest=max((f.read_bytes() for f in path.glob('preferences-*.bin')),key=lambda b:int.from_bytes(b[4:8],'little'))
assert latest[:4]==b'BRP1' and latest[10]==codes.index('ZHS')
out['profile']=codes[latest[10]]
for mode,t,sel in [('langcn',250,1),('langboot',0,0)]:
 screen=lower(mode,t)
 for i,y in enumerate([90,140,166,192]):
  label(screen,cn[['START','OPTIONS','CREDITS','EXIT'][i]],2,160,y-9,316,128 if sel==i else 255)
for m in ['langboot','double','touch']:
 a=lower(m,325)
 l=cn if m=='langboot' else tables[0]
 for k,f,x,y,lim in [('CONSUME',2,160,40,316),('IMPAIR',1,160,78,316),('YES',2,90,152,82),('NO',2,232,152,82)]:
  while lim==316 and f>0 and width(f,l[k])>lim:f-=1
  label(a,l[k],f,x,y,lim,255)
label(frame('langboot',1500),cn['WAIVER'],1,200,196,221,255)
assert not lower('langboot',1500).any()
for mode,t in [('langboot',4200),('normal',3100)]:
 a=lower(mode,t)
 l=cn if mode=='langboot' else tables[0]
 label(a,l['DEALER'],1,7+width(1,l['DEALER'])//2,222,81,255)
 label(a,'AB',1,313-width(1,'AB')+width(1,'AB')//2,222,81,255)
 footer=a[222:239]
 counts=[]
 for side in (footer[:,:160],footer[:,160:]):
  mask=(side[:,:,1]==255)&(side[:,:,0]<255)
  starts=np.flatnonzero(np.diff(np.r_[False,mask.any(0)].astype(int))==1)
  assert 1<=len(starts)<=6 and np.all(np.diff(starts)==11)
  counts.append(len(starts))
 assert counts[0]==counts[1]
 out['samples'][mode]=dict(tick=t,charges=counts)
 if mode=='langboot':
  label(a,cn['SHOTGUN'],1,160,174,316,255)
  assert np.array_equal(footer,lower(mode,3550)[222:239])
  assert not np.array_equal(a[:190],lower(mode,3550)[:190])
  shutil.copyfile(S/f'{mode}_{t}.png',B/'R35_zh.png')
shutil.copyfile(S/'langcn_125.png',B/'R35_languages.png')
# Only trim existing SD footage. Keep the two LCDs and their synchronized audio.
spans=[(0,0,4.7),(1,0,1.2),(1,4,6.6),(1,23.4,26.4),(1,52,56.2),(1,62,71.5)]
parts=[];tracks=''
for k,(idx,a,b) in enumerate(spans):
 parts.extend([f'[{idx}:v]trim=start={a}:end={b},setpts=PTS-STARTPTS[v{k}]',
               f'[{idx}:a]atrim=start={a}:end={b},asetpts=PTS-STARTPTS[a{k}]'])
 tracks+=f'[v{k}][a{k}]'
parts.append(f'{tracks}concat=n={len(spans)}:v=1:a=1[v][a]')
clip=B/'R35_zh.mp4'
subprocess.run(['ffmpeg','-nostdin','-loglevel','error','-y','-i',B/runs['langcn']['video'],'-i',B/runs['langboot']['video'],
 '-filter_complex',';'.join(parts),'-map','[v]','-map','[a]','-c:v','libx264','-crf','14','-preset','fast',
 '-c:a','aac','-b:a','160k','-movflags','+faststart',clip],check=True)
streams=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_entries','stream=codec_type,width,height,duration','-of','json',clip]))['streams']
assert {s['codec_type'] for s in streams}=={'audio','video'}
assert all(abs(float(s['duration'])-sum(b-a for _,a,b in spans))<.15 for s in streams)
out['clip']=dict(sha256=sha(clip.read_bytes()),streams=streams,segments=spans)
(B/'R35_languages.json').write_text(json.dumps(out,indent=2)+'\n')
print('PASS',len(out['menu']),'languages, restored',out['profile'],out['samples'],streams)
