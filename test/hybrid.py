"""Prove the packaged PCK and the native game operate in one Godot process."""
from pathlib import Path
from hashlib import sha256
import sys, json, struct, zipfile
import numpy as np
from PIL import Image
from camera_lab import traces, clean_menu, clean_bathroom, preview_black

P=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(P))
from normalize_pck import validate_pack
from workspace_paths import SDK_ROOT
B=P/'build'
S=B/'screens'
def digest(data):return sha256(data).hexdigest()
def read(p):return json.loads(p.read_bytes())
rom=(B/'BuckshotRoulette.3dsx').read_bytes()
app=digest(rom)
sd=B/'BuckshotRoulette_R35_Old3DS_SD.zip'
with zipfile.ZipFile(sd) as z:
 assert z.read('3ds/BuckshotRoulette/BuckshotRoulette.3dsx')==rom
 for name in ['LICENSE.txt','COPYRIGHT.txt','AUTHORS.md','NOTICE.txt']:
  src=(P if name=='NOTICE.txt' else SDK_ROOT/'godot')/name
  assert z.read('Godot-notices/'+name)==src.read_bytes()
offset=struct.unpack_from('<I',rom,40)[0]
pck=(P/'romfs/Game.pck').read_bytes()
assert pck==(P/'work/romfs/Game.pck').read_bytes()
assert rom.count(pck)==1 and rom.index(pck)>=offset
assert b'romfs:/Game.pck' in rom[:offset] and b'R24CAM place=' in rom[:offset]
assert (B/'mesh.shbin').read_bytes() in rom[:offset]
# Verify the native UI strings were actually removed from this executable,
# including labels that ordinary replay inputs might never have visited.
for label in [b'CAMERA LAB',b'SWITCH VIEW',b'HOLD L  ZOOM',b'X  REPLAY TUTORIALS',b'START   BACK TO MENU']:
 assert label not in rom[:offset],label
assets=validate_pack(pck)
for script in ['CameraSocket.gd','CameraShaker.gd']:
 assert assets['res://scripts/'+script]==digest((P.parent/'Original/buckshot_pck_raw/scripts'/script).read_bytes())
# Keep the original banks and compare new lighting meshes independently.
def layers(data):
 tag,nt,n,v=struct.unpack_from('<4s3I',data)
 assert tag==b'EXT5'
 start=len(data)-v*16
 header=start-12*n
 groups=list(struct.iter_unpack('<3I',data[header:start]))
 assert sum(x[2] for x in groups)==v
 return data[16:header],groups,np.frombuffer(data[start:],'u1').reshape(v,16)
r12=read(P/'test/fixtures/r12/build/manifest.json')
r14=P/'test/fixtures/r14'
extras={'bath_fx.bin','hall_fx.bin','heaven.bin'}
return_music={
 'again0.pcm':'7c70c3ca1f4e21665cc44935ca06eda090b9b28588930af8572ec4e69b513cc9',
 'again1.pcm':'96aac16ad56ba279961b0e1e9f32642661be7328106e0f02950bc8150691bb90',
 'again2.pcm':'3f8fc8694782ddaf433685c442db6e4c39f7751e7a371bd0c2aed468d42d859b',
 'heaven.pcm':'b411c31588e4ca7857b101d73fe3e6ba6af7e215297517381623953ff0702516'
}
banks={f.name:f for f in (P/'romfs').iterdir() if f.name!='Game.pck'}
assert banks.keys()==extras|return_music.keys()|{'rescue.bin','stock.bin'}|{name for name in r12 if name.endswith(('.pcm','.bin'))}
for name,f in banks.items():
 data=f.read_bytes()
 assert rom.find(data,offset)>=0,name
 if name in extras:
  assert data.startswith(b'EXT5'),name
  if name=='heaven.bin':
   meta=read(B/'heaven.json')
   assert digest(data)==meta['romfs_sha256'] and len(data)==meta['romfs_size']
 elif name in return_music:
  assert digest(data)==return_music[name], name
 elif name=='stock.bin':
  stock=read(B/'stock_detail.json')
  assert digest(data)==stock['sha256'] and len(data)==stock['bytes']<=(stock['end']-stock['base'])*16
 elif name=='rescue.bin':
  assert data.startswith(b'RSC1') and digest(data)==read(B/'rescue.json')['sha256']
 elif name=='sfx.bin':
  original=bytearray(data[:r12[name]['bytes']])
  addition=sorted(struct.unpack_from('<3I',original,98*4))
  assert len(original)==addition[0]<addition[1]<addition[2]<len(data)
  original[98*4:101*4]=bytes(12)
  # Preserve the intro bank and append each set of single-player cues.
  previous=(P/'test/fixtures/r19/romfs/sfx.bin').read_bytes()
  retained=bytearray(data[:len(previous)])
  tail=[18,19,20,21,48,58,68,72,123,124,*range(132,139),144,
        0,14,55,56,57,*range(60,65),67,70,*range(89,98),*range(101,111),69,71,111,112,7,50,139]
  at=[struct.unpack_from('<I',data,i*4)[0] for i in tail]
  assert at[0]==len(previous) and all(a<b for a,b in zip(at,at[1:]+[len(data)]))
  for i in tail:original[i*4:i*4+4]=retained[i*4:i*4+4]=bytes(4)
  assert retained==previous
  assert digest(original)==r12[name]['sha256']
 elif name in ('vehicle.bin','closeups.bin','form.bin'):
  original=(P/'test/fixtures/r18/romfs'/name).read_bytes()
  assert digest(original)==r12[name]['sha256']
  maps,groups,verts=layers(original)
  tiles,draws,vbo=layers(data)
  if name=='closeups.bin':
   # R25 appends the two textured paddles and the two original hands.
   rig=read(B/'revival_geometry.json')
   assert digest(data)==rig['table']
   assert len(tiles)-len(maps)==2*(128**2+8**2)+8
   assert draws[-4:]==[(40,17,1926),(40,18,1506),(41,17,1926),(41,18,1518)]
   assert len(vbo)==len(verts)+2304+3*rig['added_triangles']
   assert (vbo[-3*rig['added_triangles']:,15]==255).all()
   tiles,draws,vbo=tiles[:len(maps)],draws[:-4],vbo[:-3*rig['added_triangles']]
  assert maps==tiles
  if name=='vehicle.bin':
   assert read(B/'car_light.json')['vehicle']==digest(data)
   assert [d[:2] for d in draws]==[g[:2] for g in groups]
   i=j=0
   for (_,tex,n),(_,_,m) in zip(groups,draws,strict=True):
    if tex in (1,2):assert m>n
    else:assert m==n and np.array_equal(verts[i:i+n,:12],vbo[j:j+m,:12])
    i+=n;j+=m
  else:
   assert groups==draws[:len(groups)]
   old_tiles,old_draws,old=layers((P/'test/fixtures/r19/romfs'/name).read_bytes())
   assert (old_tiles,old_draws)==(tiles,draws)
   assert np.array_equal(old[:len(verts)],verts)
   # The only R24 edits to these two buffers are calibrated material RGBs.
   assert np.array_equal(old[:,:12],vbo[:,:12]) and np.array_equal(old[:,15],vbo[:,15])
   i=0
   for role,_,n in draws:
    if 18<=role<=22:assert (vbo[i:i+n,12:15]==[118,128,100]).all()
    elif 33<=role<=38:assert (vbo[i:i+n,12:15]==[128,128,118]).all()
    elif role==39:assert (vbo[i:i+n,12:15]==[100,64,64]).all()
    else:assert np.array_equal(old[i:i+n],vbo[i:i+n])
    i+=n
   assert draws[len(groups):]==([(39,3,2304)] if name=='closeups.bin' else [(j,1,12) for j in range(33,39)])
 elif name=='title.bin':
  meta=read(P/'intermediate/r28title/title.json')
  assert meta['sha256']==digest(data) and len(data)==meta['bytes']
  old=(P/'work/r27-baseline/romfs/title.bin').read_bytes()
  orig,previous,verts=layers(old)
  maps,draws,vbo=layers(data)
  assert len(draws)==len(previous)==2 and draws[-1]==previous[-1] and draws[0][:2]==previous[0][:2]
  assert maps[32772:]==orig[32772:] and len(maps)==len(orig)
  assert np.array_equal(vbo[-6:],verts[-6:]) and len(vbo)<=len(verts)
  assert len(vbo)==3*meta['triangles'] and np.all(vbo[:,15]==255)
 elif name=='scenes.bin':
  def table(root):
   return (root/'romfs/scenes.bin').read_bytes()[read(root/'build/banks.json')['banks']['table']['offset']:]
  r20=P/'test/fixtures/r20'
  assert table(r20)==table(r14) and table(P)
  from eye_cull import verify_retained
  verify_retained()
 elif name=='textures.bin':
  assert (P/'intermediate/textures.bin').read_bytes()==(r14/'intermediate/textures.bin').read_bytes()
 else:
  assert digest(data)==r12[name]['sha256'],name
if '--assets-only' in sys.argv:
 print('PASS SD contents, game PCK, sound and model banks')
 sys.exit(0)
lab=read(B/'camera_lab.json')
assert lab['sha256']==app and lab['sd_sha256']==digest(sd.read_bytes())
assert len(lab['same_static_rgb'])==4 and all(lab['same_static_rgb'].values())
def evidence(mode):
 run=read(S/(mode+'.json'))
 log=(P/'intermediate/az'/('r24-'+mode+'.log')).read_bytes()
 assert run['sha256']==app and run['from_sd'] and run['process_exit'] and not run['memory_errors']
 assert read(S/(mode+'_faults.json'))['log']==digest(log)
 assert log.count(b'Process 11 exiting')==1 and b'Shutdown OK' in log
 return run,traces(mode,run,log.decode(errors='replace'))
run,samples=evidence('joined')
assert [x[0] for x in run['banks']]==[3,0,1,3,0,1,2,2]
assert run['audible']>0
assert run['taps']=={'20':[160,224],'150':[235,121],'230':[82,166],'322':[238,166],
                     '400':[82,121],'585':[160,222],'765':[160,90]}
assert {int(t):k for t,k in run['inputs'].items() if int(t)<765}=={46:1,195:0,272:9,360:1,440:8,635:3}
preview=preview_black('joined',run)
assert digest((B/run['video']).read_bytes())==run['video_sha256']
active=[s for s in samples if s['place']==4]
actions=[s for s in active if s['flags']]
assert 46<=active[0]['lcd_tick']<150 and active[0]['flags']==0
assert [s['flags'] for s in actions]==[2,4,8,1]
# Each logged action follows a physical button edge. The intervening
# touches on the removed controls must generate no action or early exit.
for row,pressed in zip(actions,(195,272,360,440),strict=True):
 assert 0<=row['lcd_tick']-pressed<=18,row
assert active[-1]['linear']==active[-1]['room']==1 and active[-1]['zoom']==1240
assert any(s['x'] or s['y'] for s in active)
after=next(s for s in samples if s['lcd_tick']>active[-1]['lcd_tick'])
assert 635<=after['lcd_tick']<725 and after['place']==3 and after['zoom']==1000 and not (after['x'] or after['y'] or after['linear'])
def frame(t):
 a=Image.open(S/f'joined_{t}.png').convert('RGB')
 assert digest(a.tobytes())==run['screens'][str(t)]
 return a
assert clean_menu(frame(43)) and clean_menu(frame(725))
for t in range(150,626,25):
 assert not frame(t).crop((40,240,360,480)).getbbox(),('preview overlay',t)
checks={}
for room,times in [(0,(925,1025,1100,1175,1275)),(2,(4650,4800,4900,4975,5075))]:
 rows=[s for s in samples if s['place']==room]
 assert any(s['flags']==16 and s['zoom']==1240 for s in rows)
 assert [s['linear'] for s in rows if s['flags']==8]==[1,0]
 assert rows[-1]['zoom']==1000 and not rows[-1]['linear']
 a,b,c,d,e=(np.asarray(frame(t)) for t in times)
 assert np.array_equal(a[240:],b[240:]) and np.array_equal(a[240:],c[240:])
 changed=int(np.any(a[:240]!=b[:240],axis=2).sum())
 assert changed>12000
 assert np.array_equal(a[240:],d[240:]) and np.array_equal(a[240:],e[240:])
 if room==0:
  assert clean_bathroom(frame(times[0]))
 else:
  from stable_room import check_framing
  check_framing(c[:140,:100],e[:140,:100])
  assert not np.array_equal(c[:140,:100],d[:140,:100])
 checks[room]=dict(frames=times,zoom_pixels=changed,lower_zoom_pixels=0,lower_filter_pixels=0)
_,campaign=evidence('campaign')
assert any(s['place']==2 and s['flags']&4 for s in campaign)
assert any(s['place']==2 and (s['x'] or s['y']) and s['zoom']>=1055 for s in campaign)
report=dict(rom=app,sd=digest(sd.read_bytes()),pck=digest(pck),files=assets,
 segments_with_bss=sum(struct.unpack_from('<3I',rom,16)),joined=checks,video=run['video_sha256'],
 preview=preview,preview_touches_ignored=6,lab_static_rgb=lab['same_static_rgb'],min_linear_free=min(s['free'] for s in samples),
 gameplay_shakes=sum(bool(s['flags']&4) for s in campaign),joined_bank_frames=run['bank_frames'])
(B/'hybrid.json').write_text(json.dumps(report,indent=2)+'\n')
print('Godot bridge',checks,'gameplay shakes',report['gameplay_shakes'],'min linear free',report['min_linear_free'])
