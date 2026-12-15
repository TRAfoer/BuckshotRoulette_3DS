"""Tie the captured screens and routes to the installed program."""
from pathlib import Path
import json,hashlib,zipfile
import numpy as np
from PIL import Image
P=Path(__file__).resolve().parents[1]
B=P/'build';S=B/'screens'
meta=json.loads((B/'manifest.json').read_text())
sd=B/'BuckshotRoulette_R35_Old3DS_SD.zip'
sha=lambda b:hashlib.sha256(b).hexdigest()
assert sha(sd.read_bytes())==meta[sd.name]['sha256']
with zipfile.ZipFile(sd) as z:
 assert [name for name in z.namelist() if name.endswith(".3dsx")]==['3ds/BuckshotRoulette/BuckshotRoulette.3dsx']
 rom=z.read(z.namelist()[0])
assert sha(rom)==meta['BuckshotRoulette.3dsx']['sha256']
assert (B/'BuckshotRoulette.3dsx').read_bytes()==rom
for p in (P/'romfs').glob('*'):
 assert sha(p.read_bytes())==meta[p.name]['sha256'] and p.read_bytes() in rom
def screen(mode,t):
 return np.asarray(Image.open(S/f'{mode}_{t}.png').convert('RGB'))
def pixels(a,color):
 return int((a==color).all(axis=2).sum())
def get(file):
 return json.loads((B/file).read_bytes())
def check_sprite(image,key,w,h,x,y):
 tex=np.asarray(Image.open(P/'intermediate/ui'/(key+'.png')).convert('RGBA').resize((w,h),Image.Resampling.LANCZOS))
 x+=40-w//2;y+=240-h//2
 mask=tex[:,:,3]>=100
 assert mask.sum()>50
 part=image[y:y+h,x:x+w]
 matched=(part[mask]==tex[:,:,:3][mask]).all(1).mean()
 assert matched>.94,(key,x,y,matched)
 return round(float(matched),6)
report={'sha256':sha(rom),'screens':{},'ui':{}}
levels=np.rint(np.arange(8)*255/7).astype('u1')
for name in ('normal','double','touch','options'):
 run=get('screens/'+name+'.json')
 assert run['sha256']==sha(rom) and run['process_exit']
 assert run['options']['citra_is_new_3ds']=='Old 3DS'
 assert run['frames']>=max(map(int,run['inputs'])) and '(16)' in run['exit'][0][1]
 assert (B/(name+'_old3ds.mp4')).stat().st_size>10000
 menu=screen(name,1)
 assert menu.shape==(480,400,3)
 lower=menu[240:,40:360]
 assert pixels(lower[78:105],(128,128,128))>80 and pixels(lower[120:],(255,255,255))>250
 assert np.isin(menu[:240],levels).all(), 'menu text repeated on upper'
 assert np.count_nonzero(lower[:65])>70 and len(np.unique(lower))>4, 'lower title background missing'
 assert not pixels(menu[145:210,169:231],255)
 if name!='options':
  for t in (175,550,1110):
   top=screen(name,t)[:240]
   assert top.std()>7 and np.isin(top,levels).all(),(name,t)
 report['screens'][name]=run
touch=report['screens']['touch']
assert len(touch['taps'])>=18 and set(touch['inputs'].values())=={2,0}
ui=report['ui']
assert screen('touch',100)[240:].max()<180
# main.scn hides the legacy texture. The 4 localized labels use the
# actual scene fonts. language_lcd.py verifies their foreground pixels.
locales=get('R35_languages.json')
assert locales['rom']==report['sha256'] and len(locales['menu'])==17 and locales['profile']=='ZHS'
assert sha((B/'R35_zh.mp4').read_bytes())==locales['clip']['sha256']
ui['localized_labels']=locales['labels']
for mode in ('touch','double'):
 lower=screen(mode,325)[240:,40:360]
 assert pixels(lower[40:60],255)>150 and pixels(lower[78:94],255)>150
ui['pill_yes']=check_sprite(screen('double',325),'square',44,58,90,162)
ui['pill_no']=check_sprite(screen('touch',325),'square',44,58,232,162)
ui['volume']=check_sprite(screen('options',125),'volume',240,116,145,115)
credits=screen('options',625)[240:,40:360]
assert not credits[:216,:7].any() and not credits[:216,-7:].any() and pixels(credits,255)>300
assert not np.array_equal(credits[:216],screen('options',575)[240:456,40:360])
ab=screen('touch',2025)
assert pixels(ab[250:273,173:203],(219,255,182))>=25 and pixels(ab[32:48,235:256],(219,255,182))>=25
printed=screen('touch',2100)
assert pixels(printed[178:199,149:182],0)>30
assert not ab[240:,40:161].any() and not ab[240:,251:360].any()
ds=get('nds_layout.json')
for path,digest in ds['files'].items():
 assert sha((P.parent/'NDS/nds_first_person_test'/path).read_bytes())==digest,path
assert ds['fov']==26 and len(ds['keys'])==28 and ds['triangles']==584
for j,(x,y) in enumerate(ds['keys']):
 block=ab[240+y-5:240+y+5,40+x-5:40+x+5]
 assert (block[:,:,0]>=180).sum()>25,('key clipped',j)
ui['keyboard']=dict(fov=ds['fov'],keycaps=len(ds['keys']),triangles=ds['triangles'])
# The lower display stays dark in transit. When actionable the lower camera targets the scene object.
for t in (700,1110,1500):
 shot=screen('touch',t)
 assert not shot[240:].any() and shot[:240].std()>7,t
# Track the signature prompt itself. By 1750 the camera may already have
# moved down, in which case both overlays are intentionally clear.
prompt=[t for t in range(1450,1626,25) if pixels(screen('touch',t)[188:221,85:315],255)>120]
assert prompt
intro=screen('touch',prompt[-1])
assert set(np.unique(intro[240:]))<={0,128,255}
ui['signature_prompt']=prompt
for t,w,x,y in [(185,58,222,112),(1000,58,160,120)]:
 shot=screen('touch',t)
 lower=shot[240:,40:360]
 assert lower.std()>7 and not np.array_equal(lower,shot[:240,40:360])
 ui['entry_'+str(t)]=check_sprite(shot,'square',w,w,x,y)
sheet=screen('waiver',1550)
ui['paper']=check_sprite(sheet,'square3',138,142,160,120)
assert np.array_equal(sheet[240:],screen('waiver',1600)[240:])
assert not (sheet[240:,320:360,0]==255).any(), 'keyboard present before pickup'
ui['no_mirror']=[185,700,1000,1110,1525,1750,2025]
# Preserve the room framing while the head and hands animate independently.
rest=screen('touch',4100)
select=screen('touch',4225)
from stable_room import check_framing
check_framing(rest[:140,:112],select[:140,:112])
assert any(not np.array_equal(rest[54:123,165:232],screen('touch',t)[54:123,165:232]) for t in (4125,4150,4225))
assert not np.array_equal(screen('touch',5525)[:140,:112],rest[:140,:112])
ui['dealer_idle']=[4100,4225]
ui['intake']=check_sprite(screen('touch',2750),'take',78,40,160,120)
assert not np.array_equal(screen('touch',2750)[:240],screen('touch',2800)[:240])
assert not np.array_equal(screen('touch',2800)[:240],screen('touch',2850)[:240])
for mode in ('double','touch'):
 img=screen(mode,4225)
 assert pixels(img[410:434,40:360],255)>55 and pixels(img[434:477,40:360],255)>130
 assert pixels(img[240:],(255,189,116))==0
 # The texture is aligned with the actual projected first slot.
 ui[mode+'_selection']=check_sprite(img,'square',44,58,50,57)
 ui[mode+'_item_pixels']=pixels(img[410:477,40:360],255)
for mode,frame in [('normal',3325),('touch',5525)]:
 img=screen(mode,frame)
 assert pixels(img[265:305,170:230],255)>150 and pixels(img[344:380,170:230],255)>90
 ui[mode+'_target']=check_sprite(img,'wide',99,35,160,43)
for mode in ('campaign','marathon','extended'):
 trace=S/(mode+'.json')
 if trace.exists():
  check=json.loads(trace.read_bytes())
  if check['sha256']==sha(rom):
   assert check['outcome'] in ('washroom','menu') and check['process_exit']
   if check['outcome']=='washroom':
    back=np.asarray(Image.open(S/f'{mode}_return_washroom.png').convert('RGB'))
    assert back[:240].std()>8
    # A story return has one door. An endless restart also restores
    # the bottle and moves the door back to the right.
    pair=bool(back[240:,40:150].any())
    if mode in ('campaign','marathon'):assert pair==(mode=='marathon')
    x,y=(222,112) if pair else (160,120)
    check_sprite(back,'square',58,58,x,y)
    assert back[240:,40:360].std()>7
    ui[mode+'_return']='door'
   else:
    assert [row[0] for row in check['banks']][-2:]==[4,3]
    ui[mode+'_return']='menu'
   if mode=='marathon':
    assert check['taps']['190']==[78,140] and check['taps']['350']==[90,158]
    assert not list((P/'intermediate/az/marathon/Azahar/sdmc/3ds/BuckshotRoulette').glob('preferences-*.bin'))
    if check['outcome']=='menu':
     assert [217,48] in check['taps'].values()
     choice=np.asarray(Image.open(S/'marathon_choice.png').convert('RGB'))
     for x in (103,217):assert (choice[278:298,x:x+80].mean(2)>50).sum()>800
   report['screens'][mode]=check
# The number of delivered items changes the start of the counter animation.
counter_frames=[]
for t in range(2950,3850,25):
 top=screen('touch',t)[:240]
 # Compare both original anchors and the central divider on the actual aperture.
 if (np.count_nonzero(top[67:84,106:139,1]>=215)>38 and
     np.count_nonzero(top[101:120,244:270,1]>=215)>24 and
     np.count_nonzero(top[100:126,163:171,1]>=215)>25 and
     np.count_nonzero(top[89:112,107:131,1]>=215)>33):
  counter_frames.append(t)
assert counter_frames
ui['counter_frames']=counter_frames
ui['pause_pixels']=int((screen('touch',7100)[8:19,9:189].min(2)>185).sum())
assert ui['pause_pixels']>100
source=get('source_ui.json')
for path,digest in source['sources'].items():
 assert sha((P.parent/'Original/buckshot_pck_raw'/path).read_bytes())==digest,path
typ=(B/'type.h').read_text()+(B/'lines.h').read_text()
assert len(source['items'])==10
for row in source['items']:
 for k in row:
  assert json.dumps(source['labels'][k]) in typ
for name in ['START','OPTIONS','CREDITS','EXIT','MAIN CREDITS','WAIVER','DEALER','YOU','DOUBLE','HOLD TO EXIT']:
 assert json.dumps(source['labels'][name]) in typ,name
for unused in ['ITEM DELIVERY','TAP AGAIN TO PICK UP','TAKE A BREATH']:
 assert unused.encode() not in rom
ui.update(sources=len(source['sources']),items=len(source['items']))
vis=get('visibility.json')
import re
expected_views=int(re.search(r'#define POSES (\d+)',(B/'route.h').read_text())[1])
assert expected_views>2298 and len(vis)==expected_views and not any(r['delta'] for r in vis)
anim=get('animated.json')
assert len(anim)==457 and not any(r['delta'] or r['depth'] for r in anim)
report['stereo']=get('stereo.json')
report['wells']=get('well_light.json')
report['shared_view']=get('shared_view.json')
report['audio_capture']=get('audio_capture.json')
report['balance']=get('balance.json')
assert report['wells']['lcd']['new']==sha((S/'normal.json').read_bytes())
assert report['balance']['rom']==report['sha256']
assert report['balance']['stereo']==sha((B/'stereo.json').read_bytes())
slide_preview=report['slide_preview']=get('R24_slide.json')
assert slide_preview['rom']==report['sha256'] and slide_preview['sha256']==sha((B/'R24_slide.mp4').read_bytes())
assert slide_preview['segments'][0]['video']==get('screens/normal.json')['video_sha256']
table_preview=report['table_preview']=get('R24_preview.json')
assert table_preview['rom']==report['sha256']
assert table_preview['sha256']==sha((B/'R24_preview.mp4').read_bytes())
for segment in table_preview['segments']:
 recording=get('screens/'+segment['mode']+'.json')
 assert recording['sha256']==report['sha256']
 assert segment['video']==recording['video_sha256']==sha((B/(segment['mode']+'_old3ds.mp4')).read_bytes())
assert report['shared_view']['showcase']==sha((P/'intermediate/showcase.3dsx').read_bytes())
for mode,recording in report['audio_capture']['R24'].items():
 assert recording['sha256']==(report['shared_view']['showcase'] if mode=='showcase' else report['sha256'])
 assert recording['video_sha256']==sha((B/(mode+'_old3ds.mp4')).read_bytes())
report['signature']=get('signature_stereo.json')
assert report['stereo']['rom']==report['signature']['sha256']==report['sha256']
assert report['stereo']['sd']==sha(sd.read_bytes())
assert report['stereo']['coverage']==sha((B/'eye_cull.json').read_bytes())
report['geometry']={'static':len(vis),'animated':len(anim)}
report['camera']=get('cameras.json')
assert report['camera']['total']==4738 and len(report['camera']['tracks'])==15
report['colors']=get('grade.json')
report['materials']=get('materials.json')
assert get('memory.json')['package']==report['sha256']
assert get('R24_motion.json')['rom']==report['sha256']
report['clip']=get('R24_motion.json')
for file,key in [('R24_lighting.mp4','lighting'),('R24_medicine.mp4','medicine'),('R24_rounds.mp4','table'),('R24_motion.mp4','check'),('R10_R24_motion.mp4','comparison')]:
 assert report['clip'][key]['sha256']==sha((B/file).read_bytes())
reel=report['clip']['showcase']
assert sha((B/'showcase_old3ds.mp4').read_bytes())==reel['video']
assert get('screens/showcase.json')['sha256']==reel['testApp']!=sha(rom)
assert len(reel['timeline'])==58
assert get('screens/replay.json')['sha256']==sha(rom)
assert report['camera']['nds']['delivery_idle']['frames']==60
assert report['camera']['nds']['use_gun_pickup']['frames']==19
report['rounds']=get('rounds.json')
assert report['rounds']['sd']==report['sha256'] and report['rounds']['showcase']==reel['testApp']
report['details']=get('details.json')
assert report['details']['sd']==report['sha256']
assert report['details']['package']==sha(sd.read_bytes())
report['late']=get('late.json')
assert report['late']['showcase']==reel['testApp']
assert report['late']['closeups']==meta['closeups.bin']['sha256']
preview=report['preview']=get('R24_details.json')
assert preview['rom']==report['sha256'] and preview['showcase']==reel['testApp']
assert preview['sha256']==sha((B/'R24_details.mp4').read_bytes())
assert preview['audio']['peak']>1000 and preview['audio']['channels']==2
for segment in preview['segments']:
 assert segment['video']==sha((B/(segment['mode']+'_old3ds.mp4')).read_bytes())
from fault_check import check
report['guest_errors']={}
report['arrival']=get('arrival.json')
assert report['arrival']['sha256']==report['sha256']
report['pacing']=get('pacing.json')
assert report['pacing']['sha256']==report['sha256']
report['lighting']=get('light_capture.json')
assert report['lighting']['app']==report['sha256']
qa=get('screens/showcase.json')
report['tempo']=get('tempo_capture.json')
report['tempo_sound']=get('tempo_sound.json')
report['corridor_actor']=get('smoker_lcd.json')
report['color']=get('surface_color_check.json')
assert report['tempo']['sd']==report['corridor_actor']['app']==report['sha256']
assert report['tempo']['route_comparison']==sha((B/'R24_routes.mp4').read_bytes())
assert report['tempo']['qa']==report['tempo_sound']['app']==qa['sha256']
assert report['tempo']['video']==report['tempo_sound']['movie']==get('screens/tempo.json')['video_sha256']
assert report['tempo']['comparison']==sha((B/'R24_loading.mp4').read_bytes())
report['light_events']=get('light_events.json')
report['blinkers']=get('blink_capture.json')
report['recovery']=get('recovery.json')['current']
assert report['light_events']['app']==report['blinkers']['normal']['app']==report['sha256']
assert qa['sha256']==report['light_events']['showcase']==report['blinkers']['showcase']['app']==report['recovery']['app']
assert report['recovery']['video']==qa['video_sha256']
assert get('other_light_inventory.json')['menu_screens']['rom']==report['sha256']
report['entrance']=get('entrance.json')
assert report['entrance']['app']==report['sha256']
assert report['entrance']['video']==get('screens/entrance.json')['video_sha256']
report['hybrid']=get('hybrid.json')
assert report['hybrid']['rom']==sha(rom)
modes=['lab','labnew','livecam','joined','entrance','club','waiver','normal','double','touch','replay','options','restore','upgrade','reread','hold','showcase','tempo','campaign']
modes.extend(m for m in ('marathon','extended') if m in report['screens'])
if (S/'nodsp.json').is_file() and get('screens/nodsp.json')['sha256']==report['sha256']:
 modes.append('nodsp')
 assert not (P/'intermediate/az/nodsp/Azahar/sdmc/3ds/dspfirm.cdc').exists()
 silent=get('screens/nodsp.json')
 assert silent['audible']==0 and [row[0] for row in silent['banks']]==[3,0,1,2,2]
 assert screen('nodsp',2750)[:240].std()>8 and screen('nodsp',4000)[240:].std()>8
 report['screens']['nodsp']=silent
for mode in modes:
 app=P/'intermediate/showcase.3dsx' if mode in ('showcase','tempo') else B/'BuckshotRoulette.3dsx'
 trace=P/'intermediate/az'/f'r24-{mode}.log'
 capture=get(f'screens/{mode}.json')
 assert capture['sha256']==sha(app.read_bytes()) and capture['memory_errors']==0 and capture['process_exit']
 assert (capture['audible']>0)==(mode!='nodsp')
 probe=S/f'{mode}_faults.json'
 previous=get(f'screens/{mode}_faults.json')
 assert previous['app']==capture['sha256'] and previous['log']==sha(trace.read_bytes())
 report['guest_errors'][mode]=check(trace,app,probe)
print(report['geometry'],ui)
(B/'checks.json').write_text(json.dumps(report,indent=2))

