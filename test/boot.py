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
mode=sys.argv[1] if len(sys.argv)>1 else 'short'
assert mode.isalnum()
profile='az-new' if mode=='labnew' or '--new' in sys.argv else 'az-old'
video_path=root/'build'/(mode+('_new3ds.mp4' if profile=='az-new' else '_old3ds.mp4'))
from camera_lab import CAMERA_INPUTS, LAB_SHOTS, LIVE_SHOTS, PREVIEW_TIMES, menu_visible, door_visible
from fault_check import FAULT, check
emu=root/'intermediate/az'/dict(restore='options',reread='normal',langboot='langcn').get(mode,mode)
emu.mkdir(exist_ok=True,parents=True)
card=emu/'Azahar/sdmc/3ds'
card.mkdir(parents=True,exist_ok=True)
# As documented by the local 3DS audio examples, a zero-length DSP file
# selects the emulator's HLE path. It never enters the distribution.
if '--silent' not in sys.argv and not (card/'dspfirm.cdc').exists():
 (card/'dspfirm.cdc').touch()
if mode not in ('restore','reread','langboot'):
 for letter in 'ab':
  (card/'BuckshotRoulette'/('preferences-'+letter+'.bin')).unlink(missing_ok=True)
if mode=='upgrade':
 # This test uses only the R12 emulator's synthetic card. No user SD path.
 old=root/'test/fixtures/r12/intermediate/az/options/Azahar/sdmc/3ds/BuckshotRoulette'
 dest=card/'BuckshotRoulette'
 dest.mkdir(exist_ok=True)
 for slot in ('preferences-a.bin','preferences-b.bin'):
  (dest/slot).write_bytes((old/slot).read_bytes())
shots=root/'build/screens'
shots.mkdir(exist_ok=True)

options={b'citra_use_hw_shader_cache':b'disabled',b'citra_factor_3d':b'0'}
if az:
 options.update({b'citra_use_disk_shader_cache':b'disabled',
                 b'citra_is_new_3ds':b'New 3DS' if profile=='az-new' else b'Old 3DS',
                 b'citra_graphics_api':b'Software' if soft else b'OpenGL'})
settings=set()
os.chdir(emu)
for name in ('TMP','TEMP','APPDATA','LOCALAPPDATA','HOME','USERPROFILE'):
 os.environ[name]=str(emu)
os.environ['__GL_SHADER_DISK_CACHE']='0'
tag='r24'
sd_entry='3ds/BuckshotRoulette/BuckshotRoulette.3dsx'
app=emu/sd_entry
app.parent.mkdir(parents=True,exist_ok=True)
if mode in ('showcase','tempo','revival','loss','donor'):
 assert '--sd' not in sys.argv
 app.write_bytes((root/('intermediate/loss.3dsx' if mode=='loss' else 'intermediate/donor.3dsx' if mode=='donor' else 'intermediate/showcase.3dsx')).read_bytes())
elif '--sd' in sys.argv:
 with zipfile.ZipFile(root/'build/BuckshotRoulette_R35_Old3DS_SD.zip') as package:
  app.write_bytes(package.read(sd_entry))
else:app.write_bytes((root/'build/BuckshotRoulette.3dsx').read_bytes())
log=(emu.parent/(tag+'-'+mode+('-early' if '--early' in sys.argv else '')+'.log')).open('wb',buffering=0)
u=c_uint;i=c_int;p=c_void_p;s=c_char_p;z=c_size_t;b=c_bool
sdl=CDLL(str(Path(importlib.util.find_spec('pygame').origin).parent/'SDL2.dll'))
def func(obj,name,ret,*params):
 f=getattr(obj,name);f.argtypes=list(params);f.restype=ret;return f
err=func(sdl,'SDL_GetError',s)
assert func(sdl,'SDL_Init',i,u)(32)==0,err()
for att,val in [(17,4),(18,6),(21,1),(5,1)]:
 assert func(sdl,'SDL_GL_SetAttribute',i,i,i)(att,val)==0,err()
win=func(sdl,'SDL_CreateWindow',p,s,i,i,i,i,u)(b'3DSX',0,0,400,480,10)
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
gl('TexImage2D',None,u,i,i,i,i,i,u,u,p)(3553,0,0x8058,400,480,0,0x1908,0x1401,None)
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
tempo_frames=[]
revival_frames=[]
loss_frames=[]
loss_lcd=[]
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
 if b'R25REV ' in msg:revival_frames.append([frame,*map(int,msg.split(b'R25REV ')[1].split())])
 if b'R24TEMPO ' in msg:tempo_frames.append([frame,*map(int,msg.split(b'R24TEMPO ')[1].split())])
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
endVideo=4460
record='--video' in sys.argv
movie=None
if record:
 movie=subprocess.Popen(['ffmpeg.exe','-loglevel','error','-y','-f','rawvideo','-pix_fmt','rgb24','-s','400x480','-r','30','-i','-','-vf','scale=800:960:flags=neighbor','-vcodec','libx264','-preset','veryfast','-crf','14','-pix_fmt','yuv420p','-movflags','+faststart',str(video_path)],stdin=subprocess.PIPE,creationflags=subprocess.CREATE_NO_WINDOW)
if mode in ('campaign','marathon','extended'):
 steps={k:v for k,v in steps.items() if k<1700}
 outcome=''
detail_frames=set()
if mode in CAMERA_INPUTS:
 steps=CAMERA_INPUTS[mode].copy()
 detail_frames.update(LIVE_SHOTS if mode=='livecam' else LAB_SHOTS)
 endVideo=max(steps)-2
if mode=='normal':
 detail_frames.update(range(1920,2290,2))
 detail_frames.update(range(1580,1791,2))
 detail_frames.update(range(1820,1980,2))
if mode=='reread':
 steps={t:v for t,v in steps.items() if t<=1690}
 steps.update({2920:2,2980:0})
 endVideo=2960
if mode=='hold':
 steps={46:8,180:3,245:2,460:2}
 detail_frames.update(range(200,411,5))
 endVideo=450
if mode=='donor':
 perfdir=card/'BuckshotRoulette'
 perfdir.mkdir(exist_ok=True)
 (perfdir/'perf.flag').touch()
 oldlogs=set(perfdir.glob('perf-*.csv'))
 endVideo=1430
 steps={endVideo:2}
 detail_frames.update(range(0,endVideo,2))
if mode=='showcase':
 for k,start_at,n in (map(int,row.split()) for row in (root/'build/showcase.tsv').read_text().splitlines()):
  if k==55:detail_frames.update(range(start_at-94,start_at,4))
  if k==17:detail_frames.update(range(start_at+302,start_at+n,2))
  if k==28:detail_frames.update(range(start_at-116,start_at+210,2))
  if k in (4,7,10,19,24,25,26,27,55):detail_frames.update(range(start_at,start_at+n,6))
  if 41<=k<=44:detail_frames.update(range(start_at+35,start_at+154,4))
  if k in (53,54):detail_frames.update(range(start_at-80,start_at+n,5))
  if k==51:detail_frames.update(range(start_at-100,start_at+n,2))
  if k==48:detail_frames.update(range(start_at-86,start_at+160,2))
 _,start,length=map(int,(root/'build/showcase.tsv').read_text().splitlines()[-1].split())
 endVideo=start+length+420+(start+length)%2
 steps={endVideo:2}
if mode=='loss':
 endVideo=4400
 steps={endVideo:2}
 detail_frames.update(range(0,endVideo,2))
if mode=='revival':
 endVideo=2700
 steps={endVideo:2}
 detail_frames.update(range(100,endVideo,4))
if mode=='tempo':
 endVideo=2680
 steps={42:8,endVideo:2}
 detail_frames.update(range(40,endVideo,4))
if mode=='short':steps={46:8,210:2,240:0}
if mode in ('double','marathon','langboot'):
 steps={t+340 if t>=190 else t:v for t,v in steps.items()}
 steps.update({148:6,190:8,310:6,350:8})
 if mode in ('double','langboot'):
  steps={k:v for k,v in steps.items() if k<2050}
  for t in range(2490,3098,38):steps[t]=8
  steps.update({4090:5,4180:8,4840:2,4875:0})
  endVideo=4840

taps={}
if mode=='joined':
 # Tap the removed title hotspot, then enter with Y. Interleave taps on
 # all five retired control areas with the actual physical key presses.
 steps={46:1,195:0,272:9,360:1,440:8,635:3,1120:1,1220:1,1310:8,1855:8,2710:8,2960:8,3020:3,4920:1,5020:1,5130:2,5180:0}
 taps={20:(160,224),150:(235,121),230:(82,166),322:(238,166),400:(82,121),
       585:(160,222),765:(160,90)}
 endVideo=5160
if mode=='marathon':
 # Select the pill bottle directly, then pick YES. Do not rely on a
 # direction press during the tail of the initial bank transfer.
 for t in (148,190,310,350):del steps[t]
 taps={190:(78,140),350:(90,158)}
if mode=='normal':
 steps={t+396 if t>=2850 else t:v for t,v in steps.items()}
 endVideo+=396
if mode in ('double','langboot'):
 steps={t+(264 if t<4000 else 112) if t>=2490 else t:v for t,v in steps.items()}
 endVideo+=112
if mode=='langcn':
 steps={290:2}
 taps={45:(160,140),90:(160,30),150:(240,18),205:(160,210)}
 endVideo=290
 detail_frames.update(range(0,endVideo,6))
if mode=='langall':
 steps={}
 taps={45:(160,140)}
 for idx in range(17):
  t=80+idx*66
  taps[t]=(160,30)
  taps[t+33]=(80 if idx<9 else 240,18+22*(idx%9))
  detail_frames.update((t+22,t+55))
 endVideo=1240
 taps[1208]=(160,210)
 steps[endVideo]=2
if mode=='langboot':
 detail_frames.update(range(0,endVideo,30))
if mode in ('restore','upgrade'):
 steps={175:2}
 taps={45:(160,140)}
 endVideo=174
if mode=='options':
 steps={710:2}
 taps={45:(160,140),95:(240,125),140:(240,152),165:(160,186),190:(160,213),235:(160,166),650:(297,232)}
 endVideo=708
if mode=='club':
 # Stand still for 5.5s. Observe the same receivers on every music beat.
 taps={46:(160,90),210:(222,112),1050:(160,120)}
 steps={1830:2,1870:0}
 endVideo=1830
 for t0,t1 in [(306,535),(650,1030),(1050,1420)]:
  detail_frames.update(range(t0,t1,2))
if mode=='entrance':
 detail_frames.update(range(1400,1650,2))
 # One continuous boot: inspect / decline, inspect / accept, use both doors.
 taps={46:(160,90),210:(78,140),385:(232,162),680:(78,140),
       860:(90,162),1150:(160,120),1660:(160,120)}
 steps={2200:2,2240:0}
 endVideo=2200
 for t0,t1 in ((202,560),(674,1050),(1210,1310),(1830,1950)):
  detail_frames.update(range(t0,t1,2))
if mode=='waiver':
 # Match the normal route without queuing pickup during the dealer's
 # introduction. Allow the full 175+36 tick greeting and pan and a further 120+ ticks.
 taps={46:(160,90),190:(222,112),685:(160,120)}
 steps={1610:2,1650:0}
 detail_frames.update(range(1400,1610,5))
 endVideo=1610
if mode=='title28':
 # Run through a full menu cycle and the transition on an unmodified SD build.
 steps={1300:8,1500:2,1538:0}
 endVideo=1470
 detail_frames.update(range(0,endVideo,4))
if mode in ('double','langboot'):
 detail_frames.update(range(2190,2650,2))
if mode=='panels':
 # Real SD inputs only. Select the bottle, decline, move through both
 # doors, sign with LUNA, then wait for the first automatic deal.
 steps={46:8,171:6,235:8,425:8,701:8,1200:8,1975:8,2450:3,3920:2,3960:0}
 taps={2200:(135,123),2250:(156,164),2300:(176,123),2350:(138,46)}
 endVideo=3900
 detail_frames.update(range(0,endVideo,4))
if mode in ('touch','replay'):
 # All menu, form and game inputs here come from the emulated pointer.
 # Leave pause and exit on their physical buttons.
 steps={6960:2,7000:0}
 taps={46:(160,90),190:(78,140),350:(90,158),530:(160,120),1025:(160,120),1760:(160,120),
       1982:(138,46),2008:(156,45),2040:(188,74),
       4050:(50,57),4150:(50,57),4650:(48,120),4700:(93,120),4750:(225,121),5300:(160,85),5370:(160,131),5490:(160,45)}
 for j in range(8):
  taps[2490+76*j]=(160,120)
  taps[2528+76*j]=([50,94,227,270][j%4],57+65*(j//4))
 taps={t+(264 if t<4000 else 112) if t>=2490 else t:v for t,v in taps.items()}
 steps={t+112:v for t,v in steps.items()}
 endVideo=7072
@CFUNCTYPE(b,u,p)
def env(k,data):
 global hw,done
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
  cast(data,POINTER(b))[0]=False;return True
 return k in (10,11,16,18,32,35,37)
frame=0;video=0;block_until=0
@CFUNCTYPE(None,p,u,u,z)
def refresh(data,w,h,pitch):
 global video,begin,outcome,block_until
 video+=1
 if video==1:print('video',w,h,pitch,data is not None)
 # Before the native menu, Godot can draw diagnostics on either screen.
 # Only the first published menu counts. A null callback repeats the last LCD.
 if begin<0 and not data:return
 if not data and not soft:w,h=400,480
 rel=frame-begin
 loading=begin<0 and (frame%120==0 or bool(bank_frames))
 preview=begin>=0 and mode in PREVIEW_TIMES and PREVIEW_TIMES[mode][0]<=rel<PREVIEW_TIMES[mode][1]
 if loading or preview or begin>=0 and (mode=='loss' or (mode in ('campaign','marathon','extended') and rel%8==0) or (record and rel%2==0) or rel%25==0 or rel in detail_frames or rel in [1,43,172,175,185,320,562,980,1110,1360,1420,1610,1640,1820,1885,2040,2657,2857]):
  if soft:
   assert pitch>=w*4 and data!=p(-1).value
   im=Image.frombytes('RGB',(w,h),string_at(data,h*pitch),'raw','BGRX',pitch,1)
  else:
   buf=create_string_buffer(w*h*4)
   bindfb(0x8d40,fbo)
   read(0,0,w,h,0x1908,0x1401,buf)
   bindfb(0x8d40,0)
   im=Image.frombytes('RGBA',(w,h),buf.raw).transpose(Image.Transpose.FLIP_TOP_BOTTOM).convert('RGB')
  top=im.crop((0,0,400,240))
  if begin<0:
   if frame%120==0:im.save(shots/(mode+'_loading.png'))
   if not bank_frames or max(top.getextrema()[0])<47:return
   if mode=='langboot':
    if bank_frames[0][1]!=3 or not im.crop((90,319,310,342)).getbbox():return
   elif mode not in ('showcase','tempo','revival','loss','donor') and (bank_frames[0][1]!=3 or not menu_visible(im)):return
   begin=frame;rel=0;print('start',frame)
  if mode=='loss':
   loss_lcd.append([rel,int(bool(top.getbbox())),int(bool(im.crop((40,240,360,480)).getbbox()))])
  if preview:
   # Read every lower LCD after menu handoff, not just the 30 Hz movie.
   preview_samples.append(rel)
   if im.crop((40,240,360,480)).getbbox():preview_bright.append(rel)
  if mode in ('campaign','marathon','extended') and rel>2000 and not outcome:
   # A held across defeat would queue the door before the bathroom fades in.
   if max(top.getextrema()[0])<45:block_until=rel+60
   # A second room load starts before the fade has reached the comparison level.
   # Let the room settle before feeding more presses, even on low-contrast fades.
   if rel%8==0 and sum(number==0 for _,number in bank_frames)>1:
    block_until=rel+180
   # The two horizontal choice textures sit on black. Pick the right
   # one through the touchscreen and leave gameplay randomness untouched.
   if mode=='marathon' and rel>5000 and len(taps)==2:
    bottom=im.crop((40,240,360,480))
    if (not bottom.crop((0,100,320,240)).getbbox() and
        all(sum(bottom.crop((x-40,38,x+40,58)).convert('L').histogram()[51:])>=800 for x in (103,217))):
     block_until=rel+120
     taps[rel+4]=(217,48)
     im.save(shots/'marathon_choice.png')
     print('cash-out selection',rel)
   # The bathroom is now a 3D close-up. Match the actual entrance
   # selector on that LCD, independently of its rendered background.
   if max(top.getextrema()[0])>=110:
    if bank_frames[-1][1]==0 and sum(number==0 for _,number in bank_frames)>1 and door_visible(im):
     outcome='washroom'
    elif bank_frames[-1][1]==3 and menu_visible(im):
     outcome='menu'
    if outcome:
     im.save(shots/(mode+'_return_'+outcome+'.png'))
     print('return',outcome,rel)
     steps[rel+12]=2
     if outcome=='washroom':steps[rel+44]=0
  if record and rel%2==0 and (rel<endVideo or mode in ('campaign','marathon','extended')):movie.stdin.write(im.tobytes())
  if (rel%25==0 and mode not in ('campaign','marathon','extended')) or (mode in ('campaign','marathon','extended') and rel%200==0) or rel in detail_frames or rel in [1,43,172,175,185,320,562,980,1110,1360,1420,1610,1640,1820,1885,2040,2657,2857]:
   im.save(shots/f'{mode}_{rel}.png')
   if mode in CAMERA_INPUTS or mode in ('langcn','langall','langboot','title28','panels','joined','waiver','entrance','club','options','normal','double','touch','showcase','tempo','revival','loss','donor'):captured[rel]=hashlib.sha256(im.tobytes()).hexdigest()
  if rel in [0,175,550,1300,1800]:print('frame',rel,'values',sorted(set(top.get_flattened_data(0)))[:15])
@CFUNCTYPE(c_int16,u,u,u,u)
def button(port,dev,index,key):
 if dev==6 and taps and begin>=0:
  for t,(x,y) in taps.items():
   if 0<=frame-begin-t<10 and index==0:
    return {0:round((x+40-200)/200*32767),1:round(y/240*32767),2:1,3:1}.get(key,0)
  return 0
 if dev!=1 or begin<0:return 0
 mask=sum(1<<val for t,val in steps.items() if 0<=frame-begin-t<9)
 if mode=='hold' and 245<=frame-begin<388:mask=1<<2
 if mode=='joined' and (950<=frame-begin<1080 or 4700<=frame-begin<4820):mask|=1<<10
 if mode=='livecam' and 255<=frame-begin<364:mask|=1<<10
 if mode in ('campaign','marathon','extended') and not outcome and frame-begin>=max(2100 if mode=='marathon' else 1750,block_until) and (frame-begin-1750)%36<8:
  # If this exact scan already loaded the washroom, do not send an A
  # press that would immediately open the door before the next LCD read.
  if sum(number==0 for _,number in bank_frames)<=1:mask=1<<8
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
startup_limit=5400
for frame in range(startup_limit+(120000 if mode in ('campaign','marathon','extended') else endVideo+600)):
 core.retro_run()
 if done or messages or faults_seen:break
 if begin<0 and frame>=startup_limit:break
 if mode in ('campaign','marathon','extended') and not outcome:continue
 # DSP and the embedded engine shut down after the final input. Allow
 # their cleanup to finish before requiring the guest process-exit record.
 if begin>=0 and frame-begin>max(steps)+240:break
print('end',frame,video,begin,'audible frames',audio_frames)
if record:
 movie.stdin.close()
 assert movie.wait(timeout=25)==0
 # Match the captured DSP stream to the exact same LCD interval. The guest
 # refresh is slightly under 60 Hz, while these previews use 30 fps.
 if audio_frames and begin>=0 and frame-begin>=endVideo:
  count=len(pcm)//4
  rate=round(count*60/endVideo)
  print('stereo frames',count,'effective rate',rate)
  assert 30000<rate<36000
  original=video_path
  silent=emu/'picture.mp4'
  original.replace(silent)
  subprocess.run(['ffmpeg.exe','-y','-loglevel','error','-i',str(silent),
    '-f','s16le','-ar',str(rate),'-ac','2','-i','-','-map','0:v','-map','1:a','-c:v','copy',
    '-c:a','aac','-ar','44100','-b:a','160k','-movflags','+faststart',str(original)],
    input=pcm,check=True,creationflags=subprocess.CREATE_NO_WINDOW)
  silent.unlink()
core.retro_unload_game()
core.retro_deinit()
watchdog.cancel()
log.close()
if mode in ('campaign','marathon','extended'):assert outcome, f'No room return after {frame+1} frames'
if mode=='marathon':
 assert not list((card/'BuckshotRoulette').glob('preferences-*.bin')), 'Unexpected normal lessons in double mode'
 assert Image.open(shots/'marathon_320.png').crop((40,240,360,480)).convert('L').histogram()[255]>250
faults=check(Path(log.name),app,shots/(mode+'_faults.json'))
if mode=='donor':
 files=set(perfdir.glob('perf-*.csv'))-oldlogs
 assert len(files)==1
 (shots/'donor.csv').write_bytes(files.pop().read_bytes())
assert begin>=0 and frame-begin>=max(steps), ('premature exit',frame,begin)
assert (done or messages) and all('(16)' in text for _,text in received), received
import re
banks=[list(map(int,x)) for x in re.findall(r'R24BANK (\d+) released (\d+) added (\d+) resident (\d+) peak (\d+)',Path(log.name).read_text(errors='replace'))]
assert [x[0] for x in banks]==[n for _,n in bank_frames]
if mode in ('waiver','entrance','club'):assert [x[0] for x in banks]==[3,0,1,2], 'Waiver was not reached'
print('linear',banks)
captures=dict(bank_frames=[t-begin for t,_ in bank_frames],camera_frames=[t-begin for t in camera_frames],
              screens=captured,from_sd='--sd' in sys.argv,
              hold={'L':[255,363]} if mode=='livecam' else {'L':[[950,1079],[4700,4819]]} if mode=='joined' else {})
if mode=='loss':
 assert loss_frames
 captures.update(loss=[[r[0]-begin,*r[1:]] for r in loss_frames],loss_lcd=loss_lcd)
if mode=='revival':
 assert revival_frames
 captures.update(revival=[[r[0]-begin,*r[1:]] for r in revival_frames])
if mode=='tempo':
 assert tempo_frames
 captures.update(tempo=[[r[0]-begin,*r[1:]] for r in tempo_frames])
if mode in PREVIEW_TIMES:
 assert preview_samples==list(range(*PREVIEW_TIMES[mode])), 'Missing preview callbacks'
 captures.update(preview_samples=len(preview_samples),preview_bright=preview_bright)
if record:
 captures['video']=video_path.name
 captures['video_sha256']=hashlib.sha256(video_path.read_bytes()).hexdigest()
(shots/(mode+'.json')).write_text(json.dumps(dict(**captures,banks=banks,memory_errors=faults,process_exit=True,emulator=ver,outcome=outcome if mode in ('campaign','marathon','extended') else '',options={k.decode():options[k].decode() for k in settings},start=begin,inputs=steps,taps=taps,frames=frame-begin,exit=received,audible=audio_frames,sha256=hashlib.sha256(app.read_bytes()).hexdigest()),indent=2))
os._exit(0)
