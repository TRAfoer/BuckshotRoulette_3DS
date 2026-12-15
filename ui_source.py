"""Read only the project's binary scene data, imported fonts, textures and translations."""
from source_data import *
import subprocess,os,shutil,hashlib,re
D=P/'intermediate/ui'
D.mkdir(parents=True,exist_ok=True)
main,menu=scn('main'),scn('menu')
nodes,front=main.nodes(),menu.nodes()
names=['beer can','cigarettes','magnifying glass','handsaw','handcuffs','expired medicine','inverter','burner phone','adrenaline']
items=[next(q['props'] for q in seq if q['props'].get('itemName')) for seq in [nodes]+[scn('item_'+n).nodes() for n in names]]
keys=[str(r['props'].get('text','')) for r in nodes+front if r['type'] in ('Label','Label3D')]
for x in items:keys.extend([x['itemName'],x['itemDescription']])
for s in (RAW/'scripts').glob('*.gd'):keys.extend(re.findall(r'\btr\("([^"]+)"\)',s.read_text(encoding='utf-8')))
keys=sorted(set(keys))
keys.extend(['YOU','YES','NO','DOUBLE','SHOTGUN DESC','SHOTGUN','ARE YOU SURE','SHOTS FIRED','LIVEROUND','BLANKROUND'])
tex={'square3':'bracket selection_square3','volume5':'bracket selection menu_volume5',
     'credits_cr':'CR White 1024','credits_sandbox':'logo_sandbox strategies2',
     'credits_arcus':'logo_arcus key3','credits_freesound':'logo_freesound','rounds':'display rounds','endless':'display rounds endless png','lamp':'display round indicator','broken':'defib charge broke6','corrupt':'health counter corruption','invalid':'cursor xp_invalid','charge':'defib charge png','vinyl':'options_vinyl disk2','volume':'master vol2','square':'bracket selection_square2','wide':'bracket selection_wide1','choose':'pill choice3','hover':'cursor xp_hover','arrow':'cursor xp_point','take':'bracket selection_briefcase intake1','stereo':'yes no stereo lingual','interact':'interact with mouse icon'}
def extract():
 hashes={}
 def stage(src,name):
  shutil.copyfile(src,D/name)
  hashes[src.relative_to(RAW).as_posix()]=hashlib.sha256(src.read_bytes()).hexdigest()
 stage(next((RAW/'multiplayer/mp_localization').glob('*multiplayer24.EN.translation')),'en.translation')
 for f in ['fake receipt.otf','steelfish rg.otf','DOTMATRI.TTF','AveriaSerif-Regular.ttf']:
  src=next((RAW/'.godot/imported').glob(f+'-*.fontdata'))
  hashes[src.relative_to(RAW).as_posix()]=hashlib.sha256(src.read_bytes()).hexdigest()
 for k,v in tex.items():stage(next((RAW/'.godot/imported').glob(v+'.png-*.ctex')),k+'.ctex')
 (D/'project.godot').write_text('config_version=5\n[application]\nconfig/name="Read Source UI"\n')
 (D/'keys.json').write_text(json.dumps(keys))
 (D/'textures.json').write_text(json.dumps(list(tex)))
 shutil.copyfile('read_ui.gd',D/'read_ui.gd')
 godot=next((N.parent/'vendor/godot4.1').glob('*_console.exe'))
 subprocess.run([godot,'--headless','--path',D,'--log-file',D/'log.txt','--script','res://read_ui.gd'],env=dict(os.environ,APPDATA=str(D),LOCALAPPDATA=str(D),USERPROFILE=str(D)),creationflags=subprocess.CREATE_NO_WINDOW,timeout=35,check=True)
 for name in ['menu','main',*['item_'+n for n in names]]:
  p=path(name); hashes[p.relative_to(RAW).as_posix()]=hashlib.sha256(p.read_bytes()).hexdigest()
 tr=json.loads((D/'english.json').read_bytes())
 for s in items: print(s['itemName'],tr.get(s['itemName']),tr.get(s['itemDescription']))
 records={k:tr.get(k,k) for k in keys}
 (P/'build/source_ui.json').write_text(json.dumps(dict(sources=hashes,labels=records,items=[(i['itemName'],i['itemDescription']) for i in items]),indent=2))
if __name__=='__main__':extract()
