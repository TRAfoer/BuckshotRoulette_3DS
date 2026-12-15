"""Run the extracted executable NCCH in its own Azahar virtual machine.

No CIA installation. This process never writes to a native SD card or to the
normal 3DSX recordings. The libretro/GL interface follows test/boot.py.
"""
import argparse, hashlib, importlib.util, json, mmap, os, re, shutil, struct
import sys, tempfile, threading, traceback, wave
from ctypes import *
from pathlib import Path

sys.dont_write_bytecode=True
here=Path(__file__).resolve().parent
parent=here.parent
work=here/'work/cxi'
work.mkdir(parents=True,exist_ok=True)
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--as-3ds',action='store_true',help='present the identical extracted NCCH under the .3ds suffix')
args=parser.parse_args()
source=here/'out/game.cxi'
assert source.is_file(),source
run=Path(tempfile.mkdtemp(prefix='run-',dir=work))
emu=run/'home'
emu.mkdir()
for name in ('APPDATA','LOCALAPPDATA','TMP','TEMP','TMPDIR','HOME','USERPROFILE','XDG_CACHE_HOME','XDG_CONFIG_HOME','XDG_DATA_HOME'):
 os.environ[name]=str(emu)
os.environ['__GL_SHADER_DISK_CACHE']='0'
os.chdir(emu)
from PIL import Image,ImageStat
sys.path.insert(0,str(parent/'test'))
from camera_lab import menu_visible,door_visible
from fault_check import FAULT

def digest(path):
 with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

app=run/('game.3ds' if args.as_3ds else 'game.cxi')
shutil.copyfile(source,app)
sha=digest(app)
assert digest(source)==sha
with app.open('rb') as f:
 header=f.read(512)
assert header[256:260]==b'NCCH','Expected the extracted executable NCCH, not an archive'
unit=512<<header[0x18e]
sections={}
for name,pos in (('exefs',0x1a0),('romfs',0x1b0)):
 offset,size=(v*unit for v in struct.unpack_from('<II',header,pos))
 assert offset and size and offset+size<=app.stat().st_size,(name,offset,size)
 sections[name]=dict(offset=offset,size=size)
rom=sections['romfs']
with app.open('rb') as f, mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as blob:
 assert blob[rom['offset']:rom['offset']+4]==b'IVFC'
 # The source project can be R22 or the newer R24. Check that the original
 # assets are present and report which project has byte-identical contents.
 asset_matches={}
 for project in [parent]:
  names=sorted(q.name for q in (project/'romfs').glob('*') if q.is_file())
  if not names:continue
  matches={}
  for n in names:
   asset=(project/'romfs'/n).read_bytes()
   if blob.find(asset,rom['offset'],rom['offset']+rom['size'])>=0:
    matches[n]=hashlib.sha256(asset).hexdigest()
  asset_matches[project.name]=matches
assert any('Game.pck' in v for v in asset_matches.values()),'Game.pck differs from the known projects'
card=emu/'Azahar/sdmc/3ds'
card.mkdir(parents=True)
# Zero-length test marker selects Azahar's high-level audio path.
(card/'dspfirm.cdc').touch()
shots=run/'screens'
shots.mkdir()
sys.path.insert(0, str(parent))
from workspace_paths import SDK_ROOT
core_file=SDK_ROOT/'azahar/azahar_libretro.dll'
options={b'citra_use_hw_shader_cache':b'disabled',b'citra_factor_3d':b'0',
         b'citra_use_disk_shader_cache':b'disabled',b'citra_is_new_3ds':b'Old 3DS',
         b'citra_graphics_api':b'OpenGL'}
settings=set()
base=emu.as_posix().encode()
log=(run/'azahar.log').open('wb',buffering=0)
print('Isolated run',run,'program',sha,'sections',sections,flush=True)

u=c_uint;i=c_int;p=c_void_p;s=c_char_p;z=c_size_t;b=c_bool
sdl=CDLL(str(Path(importlib.util.find_spec('pygame').origin).parent/'SDL2.dll'))
def func(obj,name,ret,*params):
 f=getattr(obj,name);f.argtypes=list(params);f.restype=ret;return f
err=func(sdl,'SDL_GetError',s)
assert func(sdl,'SDL_Init',i,u)(32)==0,err()
for att,val in [(17,4),(18,6),(21,1),(5,1)]:
 assert func(sdl,'SDL_GL_SetAttribute',i,i,i)(att,val)==0,err()
win=func(sdl,'SDL_CreateWindow',p,s,i,i,i,i,u)(b'CXI',0,0,400,480,10)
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
core=CDLL(str(core_file))
class Info(Structure):
 _fields_=[('name',s),('version',s),('extensions',s),('full',b),('block',b)]
info=Info()
func(core,'retro_get_system_info',None,p)(byref(info))
print(info.name,info.version,info.extensions,flush=True)
ver=info.name.decode()+' '+info.version.decode()
class Game(Structure):
 _fields_=[('path',s),('data',p),('size',z),('meta',s)]
class HW(Structure):
 _fields_=[('type',u),('reset',p),('fb',p),('proc',p),('depth',b),('stencil',b),('bottom',b),('major',u),('minor',u),('cache',b),('destroy',p),('debug',b)]
@CFUNCTYPE(z)
def getfb():return fbo
@CFUNCTYPE(p,s)
def getproc(a):return proc(a)


class Timing(Structure):
 _fields_=[('width',u),('height',u),('max_width',u),('max_height',u),('aspect',c_float),('fps',c_double),('rate',c_double)]
clock=Timing()
frame=begin=-1
done=False
hw=None
received=[]
messages=[]
faults=[]
banks=[]
cameras=[]
labels=set()
@CFUNCTYPE(None,i,s,p)
def logger(level,fmt,arg):
 msg=string_at(arg) if fmt and fmt.startswith(b'%s') and arg else fmt
 if not msg:return
 log.write(msg+b'\n')
 bank=re.search(rb'R(22|23|24)BANK (\d+) released ',msg)
 if bank:
  labels.add(bank[1].decode())
  banks.append((frame,int(bank[2])))
  print('bank',banks[-1],flush=True)
 camera=re.search(rb'R(22|23|24)CAM place=(\d+).*?frame=(\d+)',msg)
 if camera:cameras.append((frame,int(camera[2]),int(camera[3])))
 if FAULT.search(msg) and not faults:faults.append((frame,msg[:512].decode(errors='replace')))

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


# The original menu action, first room, corridor, table, and a clean exit.
steps={46:8,190:8,685:8,1190:2,1230:0}
wanted={0,25,150,175,365,525,620,810,970,1110,1170}
captured={}
@CFUNCTYPE(None,p,u,u,z)
def refresh(data,w,h,pitch):
 global begin
 if not banks or (begin<0 and not data):return
 rel=frame-begin
 if begin>=0 and rel not in wanted:return
 if data:assert (w,h)==(400,480),(w,h)
 buf=create_string_buffer(400*480*4)
 bindfb(0x8d40,fbo)
 read(0,0,400,480,0x1908,0x1401,buf)
 bindfb(0x8d40,0)
 im=Image.frombytes('RGBA',(400,480),buf.raw).transpose(Image.Transpose.FLIP_TOP_BOTTOM).convert('RGB')
 if begin<0:
  if not menu_visible(im):return
  begin=frame
  rel=0
  print('Title appeared at',frame,flush=True)
 if rel in captured:return
 im.save(shots/f'{rel}.png')
 captured[rel]=hashlib.sha256(im.tobytes()).hexdigest()

@CFUNCTYPE(c_int16,u,u,u,u)
def button(port,dev,index,key):
 if dev!=1 or begin<0:return 0
 mask=sum(1<<v for t,v in steps.items() if 0<=frame-begin-t<9)
 return mask if key==256 else int(bool(mask&(1<<key)))
pcm=bytearray()
audible={}
def capture_audio(a,n):
 if begin>=0 and n and frame-begin<=1180:
  chunk=string_at(a,n*4)
  pcm.extend(chunk)
  if any(chunk):
   room=banks[-1][1]
   audible[room]=audible.get(room,0)+n
 return n
callbacks={'environment':env,'video_refresh':refresh,'audio_sample':CFUNCTYPE(None,c_int16,c_int16)(lambda l,r:None),
 'audio_sample_batch':CFUNCTYPE(z,p,z)(capture_audio),'input_poll':CFUNCTYPE(None)(lambda:None),'input_state':button}
for k,v in callbacks.items():
 func(core,'retro_set_'+k,None,p)(v)

def fail(kind,value,tb):
 traceback.print_exception(kind,value,tb)
 print('Failed at',frame,'menu',begin,'banks',banks,'issues',faults,received,file=sys.stderr,flush=True)
 os._exit(2)
sys.excepthook=fail
sys.unraisablehook=lambda event:fail(event.exc_type,event.exc_value,event.exc_traceback)
def timeout():
 print('Azahar timeout at',frame,'menu',begin,'banks',banks,file=sys.stderr,flush=True)
 os._exit(2)
watchdog=threading.Timer(180,timeout)
watchdog.daemon=True
watchdog.start()
core.retro_init()
game=Game(app.as_posix().encode(),None,0,None)
assert func(core,'retro_load_game',b,p)(byref(game)),'Azahar refused the extracted NCCH'
assert {b'citra_graphics_api',b'citra_is_new_3ds'}<=settings
CFUNCTYPE(None)(hw.reset)()
func(core,'retro_get_system_av_info',None,p)(byref(clock))
for frame in range(7200):
 core.retro_run()
 if done or messages or faults:break
 if begin<0 and frame>5400:break
 if begin>=0 and frame-begin>max(steps)+240:break
print('End',frame,'menu',begin,'audible samples',audible,'messages',received,flush=True)
core.retro_unload_game()
core.retro_deinit()
watchdog.cancel()
log.close()
assert not faults,faults
assert begin>=0 and wanted==set(captured)
assert (done or messages) and all('(16)' in txt for _,txt in received),received
trace=Path(log.name).read_bytes()
assert re.search(rb'Process \d+ exiting',trace), 'No orderly process exit'
assert not FAULT.search(trace)
assert len(labels)==1 and [bank for _,bank in banks][:4]==[3,0,1,2],banks
project=parent
expected={q.name for q in (project/'romfs').glob('*') if q.is_file()}
matched=set(asset_matches[project.name])
assert expected==matched and {'Game.pck','title.bin','bath_fx.bin','hall_fx.bin','menu.pcm','techno.pcm'}<=matched,expected-matched
assert {0,1,3}<={x[1] for x in cameras} and len(cameras)>20
assert all(audible.get(bank,0)>5000 for bank in (3,0,1)) and 30000<clock.rate<50000
assert app.stat().st_size==source.stat().st_size and digest(source)==sha
def picture(t):
 with Image.open(shots/f'{t}.png') as im:
  assert hashlib.sha256(im.tobytes()).hexdigest()==captured[t]
  return im.copy()
assert menu_visible(picture(25))
assert door_visible(picture(175))
for t in (25,175,525,620,1110):
 upper=picture(t).crop((0,0,400,240)).convert('L')
 assert ImageStat.Stat(upper).stddev[0]>7,(t,'flat upper LCD')
assert len(set(captured.values()))>=9
with wave.open(str(run/'audio.wav'),'wb') as sound:
 sound.setnchannels(2);sound.setsampwidth(2);sound.setframerate(round(clock.rate));sound.writeframes(pcm)
report=dict(sha256=sha,program_id=header[0x118:0x120][::-1].hex(),core=ver,core_sha256=digest(core_file),
 version='R'+labels.pop(),virtual_home=str(emu.relative_to(work)),extension=app.suffix,sections=sections,assets=asset_matches,
 install=False,frames=frame-begin,boot=begin,inputs=steps,banks=banks,camera_samples=len(cameras),
 settings={k.decode():options[k].decode() for k in settings},screens=captured,log=digest(Path(log.name)),
 audio=dict(sample_rate=clock.rate,frames=len(pcm)//4,audible_by_bank=audible,sha256=digest(run/'audio.wav')),
 memory_errors=len(faults),exit_messages=received,clean_exit=True)
for path in [run/'report.json',work/'report.json']:
 path.write_text(json.dumps(report,indent=2)+'\n')
print('PASS',work/'report.json',flush=True)
