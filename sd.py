from pathlib import Path
from workspace_paths import SDK_ROOT
import zipfile,hashlib,struct,json
B=Path('build')
exe=B/'BuckshotRoulette.3dsx'
rom=exe.read_bytes()
assert rom[:4]==b'3DSX'
s,m,r=struct.unpack_from('<3I',rom,32)
assert rom[s:s+4]==b'SMDH' and r>=s+m
title=rom[s+8:s+136].decode('utf-16le').rstrip(chr(0))
assert title=='Buckshot Roulette R35'
assert (B/'mesh.shbin').read_bytes() in rom[:s]
assets=sorted(Path('romfs').glob('*'))
assert {p.name for p in assets}=={'Game.pck','bath_fx.bin','hall_fx.bin','menu.pcm','techno.pcm','room.pcm','ending.pcm','error.pcm','sfx.bin','form.bin','items.bin','stock.bin','performance.bin','scenes.bin','textures.bin','closeups.bin','vehicle.bin','title.bin','heaven.bin','rescue.bin','heaven.pcm','again0.pcm','again1.pcm','again2.pcm'}
for path in assets:assert path.read_bytes() in rom[r:]
expected=f'3ds/{exe.stem}/{exe.name}'
package=B/'BuckshotRoulette_R35_Old3DS_SD.zip'
with zipfile.ZipFile(package,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
 def add(path,name):
  info=zipfile.ZipInfo(name,date_time=(2026,12,14,0,0,0))
  z.writestr(info,path.read_bytes(),compress_type=zipfile.ZIP_DEFLATED,compresslevel=6)
 add(exe,expected)
 for name in ('LICENSE.txt','COPYRIGHT.txt','AUTHORS.md'):
  add(SDK_ROOT/'godot'/name,'Godot-notices/'+name)
 add(Path('NOTICE.txt'),'Godot-notices/NOTICE.txt')
with zipfile.ZipFile(package) as z:
 assert z.namelist()==[expected]+['Godot-notices/'+n for n in ('LICENSE.txt','COPYRIGHT.txt','AUTHORS.md','NOTICE.txt')] and z.read(expected)==rom and not z.testzip()
digest=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
records={p.name:dict(bytes=p.stat().st_size,sha256=digest(p)) for p in [exe,package]+assets}
(B/'manifest.json').write_text(json.dumps(records,indent=2))
print(title,records[exe.name],records[package.name])
