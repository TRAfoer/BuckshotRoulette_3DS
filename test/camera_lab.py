"""Verify the retail Godot bridge via the guest log and both actual 3DS LCDs."""
from pathlib import Path
from functools import cache
import hashlib
import json
import re
import sys
import zipfile
from PIL import Image,ImageChops

ROOT=Path(__file__).resolve().parents[1]
BUILD=ROOT/'build'
SHOTS=BUILD/'screens'

# libretro B,Y,SELECT,START are 0..3, A,X,L are 8..10. All times are frontend
# calls relative to the first native menu, including repeated LCD frames.
LAB_INPUTS={46:1,205:0,305:0,405:9,515:1,615:1,715:8,965:8,1155:3,1320:2}
LIVE_INPUTS={46:8,255:10,465:1,565:1,665:2,710:0}
CAMERA_INPUTS={'lab':LAB_INPUTS,'labnew':{**LAB_INPUTS,1155:2},'livecam':LIVE_INPUTS}
PREVIEW_TIMES={'lab':(46,1155),'labnew':(46,1155),'joined':(46,635)}
LAB_SHOTS={0,43,160,190,270,290,365,395,480,500,575,600,675,700,790,850,865,895,925,950,1000,1085,1115,1130,1250,1280}
LAB_SHOTS.update(range(405,461,2))
LIVE_SHOTS={0,43,205,235,325,350,425,450,525,550,625,650,690}

@cache
def start_pixels():
 # Native panel.h centres the face-2 label at x=160, y=90-9 on the
 # lower LCD, which begins at (40,240) in the libretro framebuffer.
 face=re.search(r'unsigned glyph2\[95\]\[\d+\]=\{(.*?)\};',(BUILD/'type.h').read_text())
 letters=[list(map(int,row.split(','))) for row in re.findall(r'\{(.*?)\}',face[1])]
 text=[letters[ord(c)-32] for c in 'START']
 x=200-sum(row[0] for row in text)//2
 mask=set()
 for width,*rows in text:
  for y,row in enumerate(rows):
   mask.update((x+i,321+y) for i in range(32) if row>>i&1)
  x+=width
 return mask

def menu_visible(image):
 # Match every source foreground pixel and exclude flat diagnostic screens.
 pixels=image.load()
 first=pixels[next(iter(start_pixels()))]
 return (first in ((128,128,128),(255,255,255)) and pixels[155,321]!=first
         and all(pixels[xy]==first for xy in start_pixels()))

TRACE=re.compile(r'R24CAM place=(?P<place>\d+) flags=(?P<flags>\d+) room=(?P<room>-?\d+) '
                 r'frame=(?P<frame>\d+) zoom=(?P<zoom>\d+) x=(?P<x>-?\d+) y=(?P<y>-?\d+) '
                 r'linear=(?P<linear>\d+) motion=(?P<motion>\d+) free=(?P<free>\d+)')
SD_ENTRY='3ds/BuckshotRoulette/BuckshotRoulette.3dsx'
AZ=ROOT/'intermediate/az'

def sha(data):
 return hashlib.sha256(data).hexdigest()

def require(value,message):
 if not value:
  raise ValueError(message)

def traces(mode,run,log):
 items=[{k:int(v) for k,v in m.groupdict().items()} for m in TRACE.finditer(log)]
 require(items and len(items)==log.count('R24CAM place=')==len(run['camera_frames']),f'{mode}: incomplete R24CAM stream')
 for t,row in zip(run['camera_frames'],items,strict=True):
  row['lcd_tick']=t
 require(all(a['frame']<=b['frame'] and a['lcd_tick']<=b['lcd_tick'] for a,b in zip(items,items[1:])),
         f'{mode}: non-monotonic Godot frame counter')
 require(items[-1]['frame']>items[0]['frame'] and min(v['free'] for v in items)>0,
         f'{mode}: missing progress or exhausted linear heap')
 return items

def preview_black(mode,run):
 # The guest reports each bank load before it submits the first pair of
 # LCDs. Check every pixel from the first all-black frame through exit,
 # even when the upper screen stalls while switching rooms.
 start,end=PREVIEW_TIMES[mode]
 ready=run['bank_frames'][1]
 require(start<=ready<end-100 and run['preview_samples']==end-start,f'{mode}: incomplete preview')
 bright=run['preview_bright']
 first=start+len(bright)
 require(bright==list(range(start,first)) and first<=ready+8,
         f'{mode}: unexpected lower LCD output {bright[-10:]}')
 return dict(first_black=first,last_black=end-1,black_frames=end-first,pixels=(end-first)*320*240)

def clean_strip(image):
 # The moving title and bathroom use the 3-bit PICA200 grade. The old
 # yellow preview label and grey L/Y shortcut used ungraded colours.
 strip=image.crop((40,450,360,480))
 return all(not n or i in (0,36,73,109,146,182,219,255)
            for band in strip.split() for i,n in enumerate(band.histogram()))

def clean_menu(image):
 return menu_visible(image) and clean_strip(image)

@cache
def door_pixels(x=222,y=112):
 # Match the exact authored selector texels, not the moving 3D room.
 with Image.open(ROOT/'intermediate/ui/square.png') as source:
  sprite=source.convert('RGBA').resize((58,58),Image.Resampling.LANCZOS)
 pixels={(40+x-29+i%58,240+y-29+i//58):rgba[:3]
         for i,rgba in enumerate(sprite.get_flattened_data()) if rgba[3]>=100}
 require(len(pixels)>50,'missing door selector')
 return pixels

def door_visible(image):
 pixels=image.load()
 return any(sum(pixels[xy]==rgb for xy,rgb in mask.items())>.94*len(mask)
            for mask in (door_pixels(),door_pixels(160,120)))

def clean_bathroom(image):
 # Require the isolated object layer as well as the original marker.
 left=image.crop((40,240,240,480)).convert('L')
 return door_visible(image) and clean_strip(image) and sum(left.histogram()[1:])>1000

def validate_lab(mode,samples,images):
 active=[s for s in samples if s['place']==4]
 require(active and active[0]['flags']==0 and active[0]['room']==0 and samples[-1]['place']==3,
         f'{mode}: lab entry or exit')
 flags=[s['flags'] for s in active if s['flags']]
 require(flags==[2,2,4,8,8,1,1],f'{mode}: missed or repeated lab inputs {flags}')
 require({s['room'] for s in active}=={0,1} and active[-1]['room']==0,f'{mode}: both rooms required')
 require({s['linear'] for s in active}=={0,1} and active[-1]['linear']==active[0]['linear'],
         f'{mode}: filter reset')
 require(max(s['zoom'] for s in active)==1240 and active[-1]['zoom']==1000,f'{mode}: lens reset')
 moved=[s for s in active if s['x'] or s['y']]
 require(moved and active[-1]['motion']>active[0]['motion'] and not (active[-1]['x'] or active[-1]['y']),
         f'{mode}: no shake or stale offset')
 require(clean_menu(images[1250]) and clean_menu(images[1280]),f'{mode}: no return to the menu')
 upper={t:im.crop((0,0,400,240)) for t,im in images.items()}
 hashes={t:sha(top.tobytes()) for t,top in upper.items()}
 # Compare complete RGB framebuffers. No region is masked to hide moving pixels.
 base=(160,190,365,395,480,500,675,700,1085,1115,1130)
 require(all(hashes[t]==hashes[base[0]] for t in base),f'{mode}: bathroom did not reset at {[t for t in base if hashes[t]!=hashes[base[0]]]}')
 scenes={'bathroom':190,'zoom':290,'filter':600,'corridor':895}
 for t,u in ((270,290),(575,600)):
  require(hashes[t]==hashes[u],f'{mode}: unstable screen {t}, {u}')
 # The corridor camera is locked, its source light now follows the beat.
 window=(142,78,392,238)
 door=(4,76,45,123)
 require(len({upper[t].crop(window).tobytes() for t in (865,895,925)})>=2,f'{mode}: no moving club light')
 require(len({upper[t].crop(door).tobytes() for t in (865,895,925)})==1,f'{mode}: door or lens drift')
 hashes['door']=sha(upper[895].crop(door).tobytes())
 require(len({hashes[t] for t in scenes.values()})==4,f'{mode}: zoom, room or filter had no effect')
 require(all(upper[t].convert('L').getextrema()[1]>60 for t in scenes.values()),f'{mode}: blank output')
 for t,image in images.items():
  if 160<=t<=1130:
   require(not image.crop((40,240,360,480)).getbbox(),f'{mode}: lower LCD overlay at {t}')
 shake=[t for t in range(405,461,2) if hashes[t]!=hashes[190]]
 require(len({hashes[t] for t in shake})>1,f'{mode}: missing visible shake')
 scenes['shake']=shake[len(shake)//2]
 differences={}
 for label,t in scenes.items():
  diff=ImageChops.difference(upper[t],upper[190])
  differences[label]=sum(1 for rgb in diff.get_flattened_data() if any(rgb))
 return dict(scene_ticks=scenes,static_resets=base,changed_pixels=differences,distinct_shake_frames=len({hashes[t] for t in shake}),
             shake_samples=len(moved),top_sha256=hashes)

def validate_live(mode,samples,images,run):
 require(run['hold']=={'L':[255,363]},f'{mode}: invalid hold')
 active=[s for s in samples if s['place']==0]
 require(active and all(s['place']!=4 for s in samples),f'{mode}: no live bathroom')
 held=[s for s in active if s['flags']&16]
 require(held and max(s['zoom'] for s in held)==1240,f'{mode}: no live zoom')
 reset=[s for s in active if s['frame']>held[-1]['frame'] and not s['flags']&16 and s['zoom']==1000]
 require(reset,f'{mode}: no zoom reset on release')
 require(sum(bool(s['flags']&8) for s in active)==2 and {s['linear'] for s in active}=={0,1}
         and active[0]['linear']==active[-1]['linear'],f'{mode}: live texture toggle')
 require(any(s['flags']&32 for s in samples),f'{mode}: pause not seen by Godot')
 # This room has its normal authored camera movement. Exact restoration
 # is tested in the static lab above, not inferred from this moving camera.
 tops={t:images[t].crop((0,0,400,240)) for t in (235,350,450,550,650)}
 require(all(im.convert('L').getextrema()[1]>60 for im in tops.values()),f'{mode}: blank live screen')
 require(tops[235].tobytes()!=tops[350].tobytes(),f'{mode}: no change during zoom')
 lower={t:sha(images[t].crop((40,240,360,480)).tobytes()) for t in tops}
 require(len(set(lower.values()))==1 and clean_bathroom(images[235]),
         f'{mode}: missing selector, stale shortcut text or lower camera moved')
 return dict(first_held=held[0],last_held=held[-1],reset=reset[0],lower_sha256=lower,
             top_sha256={t:sha(im.tobytes()) for t,im in tops.items()})

def inspect(mode,rom):
 from fault_check import FAULT
 run=json.loads((SHOTS/f'{mode}.json').read_bytes())
 status=json.loads((SHOTS/f'{mode}_faults.json').read_bytes())
 data=(AZ/f'r24-{mode}.log').read_bytes()
 model='New 3DS' if mode=='labnew' else 'Old 3DS'
 require(run['from_sd'] and run['sha256']==status['app']==rom,f'{mode}: wrong binary')
 require(run['options']['citra_is_new_3ds']==model and run['options']['citra_graphics_api']=='OpenGL',
         f'{mode}: wrong model or renderer')
 require(status['log']==sha(data) and run['memory_errors']==status['errors']==0 and not FAULT.search(data),f'{mode}: guest faults')
 require(run['audible']>0,f'{mode}: expected an active NDSP stream')
 require(run['process_exit'] and status['exited'] and b'Process 11 exiting' in data,f'{mode}: missing exit evidence')
 require({int(k):v for k,v in run['inputs'].items()}==CAMERA_INPUTS[mode] and run['frames']>=max(CAMERA_INPUTS[mode]),
         f'{mode}: incomplete input trace')
 require(run['banks'][0][0]==3 and run['bank_frames'][0]<=0,f'{mode}: menu bank not loaded')
 if mode=='livecam':
  require([b[0] for b in run['banks']]==[3,0],f'{mode}: unexpected bank sequence')
 else:
  # Loading the corridor can take 75 or more callbacks. The bank log
  # precedes LCD presentation. Keep at least 30 callbacks after each load.
  require([b[0] for b in run['banks']]==[3,0,1,0,3],f'{mode}: wrong room sequence')
  for ready,first in zip(run['bank_frames'][1:],(160,865,1085,1250),strict=True):
   require(first-ready>=30,f'{mode}: camera sample {first} too close to bank load {ready}')
 samples=traces(mode,run,data.decode(errors='replace'))
 images={}
 for t in sorted(LIVE_SHOTS if mode=='livecam' else LAB_SHOTS):
  with Image.open(SHOTS/f'{mode}_{t}.png') as image:
   images[t]=image.convert('RGB')
  require(images[t].size==(400,480) and sha(images[t].tobytes())==run['screens'][str(t)],f'{mode}: stale shot {t}')
 require(clean_menu(images[0]) and clean_menu(images[43]),f'{mode}: unexpected menu overlay or timing origin')
 report=validate_live(mode,samples,images,run) if mode=='livecam' else validate_lab(mode,samples,images)
 if mode!='livecam':report['preview']=preview_black(mode,run)
 report.update(model=model,emulator=run['emulator'],audio_frames=run['audible'],log_sha256=sha(data),startup=run['start'],
               min_linear_free=min(s['free'] for s in samples),max_zoom=max(s['zoom'] for s in samples),samples=samples,
               input_trace=run['inputs'],bank_frames=run['bank_frames'],exit=run['exit'])
 if 'video' in run:
  movie=BUILD/run['video']
  require(sha(movie.read_bytes())==run['video_sha256'],f'{mode}: stale video')
  report.update(video=movie.name,video_sha256=run['video_sha256'])
 print(mode,model,'camera samples',len(samples),'peak zoom',report['max_zoom'],'minimum sampled linear free',report['min_linear_free'])
 return report

def main():
 package=BUILD/'BuckshotRoulette_R35_Old3DS_SD.zip'
 rom=sha((BUILD/'BuckshotRoulette.3dsx').read_bytes())
 with zipfile.ZipFile(package) as sd:
  require(sd.namelist().count(SD_ENTRY)==1 and sha(sd.read(SD_ENTRY))==rom,'3DSX mismatch')
 modes=sys.argv[1:] or list(CAMERA_INPUTS)
 require(all(m in CAMERA_INPUTS for m in modes),'expected lab, labnew or livecam')
 results={mode:inspect(mode,rom) for mode in modes}
 # A partial diagnostic run must not replace the full three-run evidence.
 if results.keys()==CAMERA_INPUTS.keys():
  report=dict(sha256=rom,sd_sha256=sha(package.read_bytes()),runs=results)
  old,new=results['lab'],results['labnew']
  report['same_static_rgb']={k:old['top_sha256'][t]==new['top_sha256'][t]
                             for k,t in old['scene_ticks'].items() if k not in ('shake','corridor')}
  report['same_static_rgb']['door']=old['top_sha256']['door']==new['top_sha256']['door']
  (BUILD/'camera_lab.json').write_text(json.dumps(report,indent=2)+'\n')

if __name__=='__main__':
 main()
