"""Exercise an SD executable with a Windows libretro core. No SD card required."""
from pathlib import Path
from ctypes import *
import sys,os,importlib.util,zipfile,json,hashlib,subprocess,threading,traceback
from PIL import Image
root=Path(__file__).resolve().parents[1]

az=True
soft=False
sys.path.insert(0, str(root))
from workspace_paths import SDK_ROOT
core_dir=SDK_ROOT/'azahar'
# Each recording gets its own virtual SD. Only the restore probe reuses a profile.
mode=sys.argv[1]
assert mode in ('normal','half','flat','double','live','new','stress','single','preview','loss','donor')
probe=mode in ('stress','single','preview')
factor=0 if mode in ('single','flat','live') else 50 if mode=='half' else 100
profile='az-new' if mode=='new' else 'az-old'

from fault_check import FAULT,check
emu=root/'intermediate/az'/('stereo-'+mode)
emu.mkdir(exist_ok=True,parents=True)
card=emu/'Azahar/sdmc/3ds'
card.mkdir(parents=True,exist_ok=True)
# As documented by the local 3DS audio examples, a zero-length DSP file
# selects the emulator's HLE path. It never enters the distribution.
if '--silent' not in sys.argv and not (card/'dspfirm.cdc').exists():
 (card/'dspfirm.cdc').touch()
shots=root/'build/stereo'/mode
shots.mkdir(parents=True,exist_ok=True)
options={b'citra_use_hw_shader_cache':b'disabled', b'citra_use_disk_shader_cache':b'disabled',
         b'citra_is_new_3ds':b'New 3DS' if profile=='az-new' else b'Old 3DS',
         b'citra_graphics_api':b'OpenGL', b'citra_render_3d':b'side-by-side-full',
         b'citra_factor_3d':str(factor).encode(),b'citra_resolution_factor':b'2' if mode not in ('stress','single') else b'1'}
settings=set()
os.chdir(emu)
for name in ('TMP','TEMP','APPDATA','LOCALAPPDATA','HOME','USERPROFILE'):
 os.environ[name]=str(emu)
os.environ['__GL_SHADER_DISK_CACHE']='0'
tag='r24-stereo'
sd_entry='3ds/BuckshotRoulette/BuckshotRoulette.3dsx'
app=emu/sd_entry
app.parent.mkdir(parents=True,exist_ok=True)
if mode=='donor':app.write_bytes((root/'intermediate/donor.3dsx').read_bytes())
elif mode=='loss':app.write_bytes((root/'intermediate/loss.3dsx').read_bytes())
elif probe:app.write_bytes((root/'intermediate/stress.3dsx').read_bytes())
else:
 with zipfile.ZipFile(root/'build/BuckshotRoulette_R35_Old3DS_SD.zip') as installer:
  app.write_bytes(installer.read(sd_entry))
gameDir=card/'BuckshotRoulette'
gameDir.mkdir(exist_ok=True)
for letter in 'ab':(gameDir/('preferences-'+letter+'.bin')).unlink(missing_ok=True)
(gameDir/'perf.flag').touch()
existing=set(gameDir.glob('perf-*.csv'))
log=(emu.parent/(tag+'-'+mode+('-early' if '--early' in sys.argv else '')+'.log')).open('wb',buffering=0)
u=c_uint;i=c_int;p=c_void_p;s=c_char_p;z=c_size_t;b=c_bool
sdl=CDLL(str(Path(importlib.util.find_spec('pygame').origin).parent/'SDL2.dll'))
def func(obj,name,ret,*params):
 f=getattr(obj,name);f.argtypes=list(params);f.restype=ret;return f
err=func(sdl,'SDL_GetError',s)
assert func(sdl,'SDL_Init',i,u)(32)==0,err()
for att,val in [(17,4),(18,6),(21,1),(5,1)]:
 assert func(sdl,'SDL_GL_SetAttribute',i,i,i)(att,val)==0,err()
win=func(sdl,'SDL_CreateWindow',p,s,i,i,i,i,u)(b'3DSX',0,0,800,960,10)
assert win,err()
ctx=func(sdl,'SDL_GL_CreateContext',p,p)(win)
assert ctx,err()
proc=func(sdl,'SDL_GL_GetProcAddress',p,s)
def gl(key,ret,*params):
 a=proc(('gl'+key).encode())
 assert a,key
 return CFUNCTYPE(ret,*params)(a)
print('GL',gl('GetString',s,u)(7938))
bindfb=gl('BindFramebuffer',None,u,u)
read=gl('ReadPixels',None,i,i,i,i,u,u,p)
def gen(t):
 k=u()
 gl('Gen'+t,None,i,p)(1,byref(k))
 return k.value
fbo=gen('Framebuffers')
tex=gen('Textures')
bindfb(0x8d40,fbo)
gl('BindTexture',None,u,u)(3553,tex)
gl('TexImage2D',None,u,i,i,i,i,i,u,u,p)(3553,0,0x8058,800,960,0,0x1908,0x1401,None)
gl('FramebufferTexture2D',None,u,u,u,u,i)(0x8d40,0x8ce0,3553,tex,0)
assert gl('CheckFramebufferStatus',u,u)(0x8d40)==0x8cd5
gl('BindTexture',None,u,u)(3553,0)
bindfb(0x8d40,0)
core=CDLL(str(core_dir/('azahar_libretro.dll' if az else 'citra_libretro.dll')))
class Info(Structure):
 _fields_=[('name',s),('version',s),('extensions',s),('full',b),('block',b)]
info=Info()
func(core,'retro_get_system_info',None,p)(byref(info))
print(info.name,info.version,profile,tag)
ver=info.name.decode()+' '+info.version.decode()
class Game(Structure):
 _fields_=[('path',s),('data',p),('size',z),('meta',s)]
class HW(Structure):
 _fields_=[('type',u),('reset',p),('fb',p),('proc',p),('depth',b),('stencil',b),('bottom',b),('major',u),('minor',u),('cache',b),('destroy',p),('debug',b)]
@CFUNCTYPE(z)
def getfb():return fbo
@CFUNCTYPE(p,s)
def getproc(a):return proc(a)
frame=-1
bank_frames=[]
camera_frames=[]
loss_frames=[]
stats=[];memory=[]
faults_seen=[]
@CFUNCTYPE(None,i,s,p)
def logger(level,fmt,arg):
 msg=string_at(arg) if fmt and fmt.startswith(b'%s') and arg else fmt
 if not msg:return
 log.write(msg+b'\n')
 if b'R24BANK ' in msg and b' released ' in msg:
  bank_frames.append((frame,int(msg.split(b'R24BANK ')[1].split()[0])))
 if b'R24CAM place=' in msg:camera_frames.append(frame)
 if b'R26LOSS ' in msg:loss_frames.append([frame,*map(int,msg.split(b'R26LOSS ')[1].split())])
 if b'EYESTAT ' in msg:stats.append([frame,*map(int,msg.split(b'EYESTAT ')[1].split())])
 if b'R24EYES ' in msg:memory.append(msg.split(b'R24EYES ')[1].decode().strip())
 if FAULT.search(msg) and not faults_seen:faults_seen.append((frame,msg[:512]))
base=emu.as_posix().encode()
hw=None
done=False
captured={}
preview_bright=[]
preview_samples=[]
messages=[]
received=[]
begin=-1
# A, R, START, SELECT and B
steps={46:8,190:8,685:8,1420:8,1620:8,1640:7,1660:8,1690:3,2850:8,2990:8,4460:2,4495:0}
if probe:steps={}
if mode=='double':
 steps={t+340 if t>=190 else t:v for t,v in steps.items()}
 steps.update({148:6,190:8,310:6,350:8})
 steps={k:v for k,v in steps.items() if k<2050}
 for t in range(2490,3098,38):steps[t]=8
 steps.update({4090:5,4180:8,4840:2,4875:0})
shift=340 if mode=='double' else 0
detail=set(range(460+shift,700+shift,12))|set(range(680+shift,1030+shift,16))
if mode in ('normal','half','flat'):detail.update(range(1320,1862,2))
else:detail.update(range(1330+shift,1860+shift,10))
if mode=='double':detail.update(range(212,402,6))
if mode=='live':detail.update(range(500,685,4))
if mode=='donor':
 steps={1430:2}
 detail=set(range(350,560))|set(range(905,1140))
if mode=='loss':
 steps={4400:2}
 detail=set(range(0,4400,8))
changes={505:b'100',555:b'50',594:b'0',642:b'100',1300:b'0',1450:b'100',1950:b'0',2060:b'100'} if mode=='live' else {}
changed=False
record=False
@CFUNCTYPE(b,u,p)
def env(k,data):
 global hw,done,changed
 k=k&65535
 if k==7:
  done=True
  return True
 if k==6:
  messages.append(frame)
  value=cast(data,POINTER(s))[0].decode(errors='replace')
  received.append([frame,value])
  if len(messages)<5:print('message',frame,value)
  return True
 if k in (9,30,31):
  cast(data,POINTER(s))[0]=base;return True
 if k==14:
  hw=cast(data,POINTER(HW)).contents
  print('HW',hw.type,hw.major,hw.minor)
  hw.fb=cast(getfb,p)
  hw.proc=cast(getproc,p)
  return hw.type in [1,3]
 if k==15:
  pair=cast(data,POINTER(s))
  if pair[0] in options:
   key=pair[0]
   if key not in settings:print('option',key,options[key])
   settings.add(key)
   pair[1]=options[key];return True
  pair[1]=None
  return False
 if k==27:
  cast(data,POINTER(p))[0]=cast(logger,p);return True
 if k==3:
  cast(data,POINTER(b))[0]=True;return True
 if k==17:
  cast(data,POINTER(b))[0]=changed;changed=False;return True
 return k in (10,11,16,18,32,35,37)
frame=0;video=0
@CFUNCTYPE(None,p,u,u,z)
def refresh(data,w,h,pitch):
 global video,begin
 video+=1
 if video==1:print('layout',w,h)
 if not data or not bank_frames:return
 assert w<=800 and h<=960,(w,h)
 if probe:
  if not stats:return
  tick=stats[-1][1]
  holding=mode=="preview" and stats[-1][2] in (36,37,48)
  if tick%45 not in (4,14,24,34,40) and not (holding and (tick%5==4 or "--motion" in sys.argv)):return
 else:
  tick=frame-begin
  if begin>=0 and tick not in detail and tick not in (60,175,375,600,900,1150,1550,1670,1960,2180,2450,2700,3200,3680,4000):return
 if tick in captured:return
 buf=create_string_buffer(w*h*4)
 bindfb(0x8d40,fbo)
 read(0,0,w,h,0x1908,0x1401,buf)
 bindfb(0x8d40,0)
 im=Image.frombytes('RGBA',(w,h),buf.raw).transpose(Image.Transpose.FLIP_TOP_BOTTOM).convert('RGB')
 if begin<0:
  if im.getextrema()[0][1]<45:return
  begin=frame
  if not probe:tick=0
  print('LCD',im.size,'frame',frame,'trace',memory,stats[-1:])
 im.save(shots/f'{tick}.png')
 captured[tick]=[frame,w,h,hashlib.sha256(im.tobytes()).hexdigest()]
@CFUNCTYPE(c_int16,u,u,u,u)
def button(port,dev,index,key):
 if dev!=1 or begin<0:return 0
 mask=sum(1<<val for t,val in steps.items() if 0<=frame-begin-t<9)
 return mask if key==256 else int(bool(mask&(1<<key)))
audio_frames=0
pcm=bytearray()
def capture_audio(a,n):
 global audio_frames
 if n:
  chunk=string_at(a,n*4)
  if any(chunk):audio_frames+=n
  if record and begin>=0 and frame-begin<endVideo:pcm.extend(chunk)
 return n
callbacks={'environment':env,'video_refresh':refresh,'audio_sample':CFUNCTYPE(None,c_int16,c_int16)(lambda l,r:None),
 'audio_sample_batch':CFUNCTYPE(z,p,z)(capture_audio),'input_poll':CFUNCTYPE(None)(lambda:None),'input_state':button}
for k,v in callbacks.items():
 func(core,'retro_set_'+k,None,p)(v)
def fail(e,t,tb):
 traceback.print_exception(e,t,tb)
 print('test failed at frame',frame,'menu',begin,'first guest fault',faults_seen,file=sys.stderr,flush=True)
 os._exit(2)
sys.excepthook=fail
sys.unraisablehook=lambda event:fail(event.exc_type,event.exc_value,event.exc_traceback)
def timeout():
 print('Timed out in Azahar',mode,'frame',frame,'menu',begin,file=sys.stderr,flush=True)
 os._exit(2)
watchdog=threading.Timer(345,timeout)
watchdog.daemon=True
watchdog.start()
core.retro_init()
game=Game(app.as_posix().encode(),None,0,None)
assert func(core,'retro_load_game',b,p)(byref(game))
if az:assert {b'citra_graphics_api',b'citra_is_new_3ds'}<=settings
if soft:assert hw is None
else:CFUNCTYPE(None)(hw.reset)()
for frame in range(16000):
 if begin>=0 and frame-begin in changes:
  options[b'citra_factor_3d']=changes[frame-begin]
  changed=True
 core.retro_run()
 if done or messages or faults_seen:break
 if not probe and begin>=0 and frame-begin>4750+shift:break
core.retro_unload_game()
core.retro_deinit()
watchdog.cancel()
log.close()
logs=set(gameDir.glob('perf-*.csv'))-existing
assert len(logs)==1,logs
timing=logs.pop().read_bytes()
(shots/'frame.csv').write_bytes(timing)
report=dict(mode=mode,stats=stats,clock_hash=hashlib.sha256(timing).hexdigest(),memory=memory,banks=bank_frames,captures=captured,version=ver,
            start=begin,end=frame,sha=hashlib.sha256(app.read_bytes()).hexdigest(),audio=audio_frames,
            options={k.decode():options[k].decode() for k in settings},camera=camera_frames)
if mode=='loss':report['loss']=[[row[0]-begin,*row[1:]] for row in loss_frames]
(shots/'run.json').write_text(json.dumps(report))
print('end',frame,len(stats),stats[-1:],len(captured),bank_frames)
check(Path(log.name),app,shots/'faults.json')
assert 'available=1' in memory[0] and captured and audio_frames>0 and not faults_seen
assert b'citra_render_3d' in settings and b'citra_factor_3d' in settings
if probe:
 assert len(stats)==765 and all(q[3]==factor*10 for q in stats)
elif mode=='donor':
 assert frame-begin>=1430
elif mode=='loss':
 assert frame-begin>=4400 and loss_frames and {row[1] for row in loss_frames}=={1,2,3,4,5}
else:
 assert frame-begin>=4495+shift
os._exit(0)
