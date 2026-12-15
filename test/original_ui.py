"""Trace displayed copy to supplied UI data and test the installed program's LCDs."""
from pathlib import Path
import argparse, sys, json, hashlib, re, zipfile
from PIL import Image
import numpy as np
from sign_controls import check_sheet, selection, hard_shadow

P=Path(__file__).resolve().parents[1]
B=P/'build'
sys.path.insert(0,str(P))
from ui_source import D, RAW, main, nodes, front, tex
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--controls',action='store_true',help='verify source assets, SD package and object/selector screenshots only')
args=parser.parse_args()
read=lambda path:json.loads(path.read_bytes())
sha=lambda data:hashlib.sha256(data).hexdigest()
app=B/'BuckshotRoulette.3dsx'
rom=app.read_bytes()
sd=B/'BuckshotRoulette_R35_Old3DS_SD.zip'
with zipfile.ZipFile(sd) as z:
    assert z.read('3ds/BuckshotRoulette/BuckshotRoulette.3dsx')==rom
report=dict(rom=sha(rom),package=sha(sd.read_bytes()))
if not args.controls:
    for filename in ['checks','details','hybrid']:
        record=read(B/(filename+'.json'))
        assert record.get('rom',record.get('sha256',record.get('sd')))==report['rom']
    assert read(B/'details.json')['package']==report['package']

# The engine contains generic words like EMPTY. Check the actual render sources
# for those, then search the whole executable for the specific retired phrases.
files=['panel.h','speech.h','display_ui.h','ending.h','menu.h','sign_controls.h','entry_controls.h']
allowed={'.',r'%s\n%s','SELECT','%d','%u','%s','%s %s','%llu','%s %llu $',r'%s\n... %s',r'\n',' ','',r'R24 fault %d\n'}
for filename in files:
    code=(P/filename).read_text(encoding='utf8')
    body=re.sub(r'(?m)^#include.*$|//[^\n]*','',code)
    strings=re.findall(r'"([^"\n]*)"',body)
    assert not set(strings)-allowed,(filename,set(strings)-allowed)
report['render_sources']={f:sha((P/f).read_bytes()) for f in files}
assert not (P/'bridge/panel.h').exists()
for f in ['main.c','bridge/engine.inc','bridge/director.h','input_ui.h','panel.h']:
    code=(P/f).read_text(encoding='utf8')
    for symbol in ['labTile','labPanel','pausePanel','errorPanel','REPLAY_Y','consoleInit(']:
        assert symbol not in code,(f,symbol)
retired=['Y   CAMERA LAB','CAMERA LAB','SWITCH VIEW','HOLD L  ZOOM','X  REPLAY TUTORIALS',
         'REPLAY ENABLED','A OR TAP TO RESUME','HOLD SELECT FOR MAIN MENU','B TO EXIT THE GAME',
         'GAME ERROR %d','A, B OR TAP TO EXIT','MUSIC ON','MUSIC OFF','[ OPEN DOOR ]','[ ENTER ROOM ]',
         '[ SIGN ]','OPEN THE CASE','RELEASE THE LATCHES','ANY BUTTON OR TAP FOR MAIN MENU','PLAYER WIN']
for label in retired:
    assert label.encode() not in rom,label
report['retired_phrases_checked']=len(retired)
src=read(B/'source_ui.json')
tr=read(D/'english.json')
for path,digest in src['sources'].items():
    assert sha((RAW/path).read_bytes())==digest,path
translations=[p for p in src['sources'] if p.endswith('.translation')]
assert len(translations)==1 and translations[0].endswith('multiplayer24.EN.translation')
assert sha((D/'en.translation').read_bytes())==src['sources'][translations[0]]
for key,name in tex.items():
    path=next(path for path in src['sources'] if '/'+name+'.png-' in path)
    assert sha((D/(key+'.ctex')).read_bytes())==src['sources'][path]
authored={n['props'].get('text') for n in nodes+front if isinstance(n['props'].get('text'),str)}
# A line is a literal in the original return branch, outside the catalog.
manager=RAW/'scripts/RoundManager.gd'
greeting=manager.read_text(encoding='utf8').split('func MainBatchSetup(')[1].split('dealerAtTable = true')[0]
literal,=re.findall(r'dealerLowPitched = true\s+tempstring = "([^"]+)"',greeting)
assert 'tempstring' in re.findall(r'shellLoader\.dialogue\.ShowText_Forever\(\s*(\w+)\s*\)',greeting)
report['return_script']=sha(manager.read_bytes())
labels={}
for line in (B/'lines.h').read_text().splitlines():
    if not line.startswith('#define UI_'):continue
    symbol,value=line.split(' ',2)[1:]
    key=symbol[3:].replace('_',' ')
    value=json.loads(value)
    if symbol=='UI_RETURN_PAUSE':
        assert value==literal
        key='RoundManager.gd/MainBatchSetup'
    else:
        assert tr.get(key,key if key in authored else None)==value==src['labels'][key],key
    labels[symbol]=key
assert {'UI_RETURN_PAUSE','UI_WELCOME','UI_WAIVER','UI_PLAYERWIN'}<=labels.keys()
assert tr['PLAYERWIN'].count('%s')==1 and tr['PLAYERWIN'].encode() in rom
assert tr['PLAYERWIN']==read(P/'intermediate/languages/original.json')[0]['PLAYERWIN']
for row in src['items']:
    for key in row:assert tr[key]==src['labels'][key]
locales=read(B/'languages.json')
assert len(locales['codes'])==17 and len(locales['translations'])==17
for path,digest in locales['sources'].items():
    assert sha((RAW/path).read_bytes())==digest,path
for strings in locales['translations']:
    assert set(strings)==set(locales['keys'])
    for key in ('OPTIONS LANGUAGE','CONSUME','IMPAIR','RETURN','WAIVER','PLAYERWIN'):
        assert strings[key].encode('utf8') in rom,key
report['languages']=locales['codes']
report.update(label_sources=labels,texture_count=len(tex),translation=translations[0],
              source_files=len(src['sources']),source_sha=sha((B/'source_ui.json').read_bytes()))
# Only original object meshes, focus brackets and true black belong on
# the touch screen. Exercise each room with and without the bottle.
palette=np.rint(np.arange(8)*255/7).astype('u1')
def lower(mode,tick):
    run=read(B/f'screens/{mode}.json')
    frame=Image.open(B/f'screens/{mode}_{tick}.png').convert('RGB')
    assert run['sha256']==report['rom'] and run['screens'][str(tick)]==sha(frame.tobytes()),(mode,tick)
    assert run['from_sd'] and run['process_exit'] and not run['memory_errors'],mode
    lcd=np.asarray(frame)[240:,40:360]
    assert lcd.shape==(240,320,3)
    return lcd

def door(mode,tick,x,y,w,paired):
    lcd=lower(mode,tick)
    mask,info=selection(lcd,'square',w,w,x,y)
    assert np.isin(lcd[~mask],palette).all(),(mode,tick)
    yy,xx=np.indices((240,320))
    dx,dy=(222,112) if paired else (160,120)
    slab=(abs(xx-dx)<=60)&(abs(yy-dy)<=101)
    bottle=(abs(xx-78)<=34)&(abs(yy-140)<=55)&paired
    body=lcd.any(-1)&~mask
    assert not (body&~(slab|bottle)).any(),(mode,tick,'room background')
    assert (body&slab).sum()>5000,(mode,tick,'door')
    if paired:assert (body&bottle).sum()>700,(mode,tick,'bottle')
    return dict(info,door_pixels=int((body&slab).sum()),bottle_pixels=int((body&bottle).sum()))

paper=lower('waiver',1550)
mask,_=selection(paper,'square3',138,142,160,120)
assert np.isin(paper[~mask],palette).all()
report['closeups']={185:door('waiver',185,222,112,58,True),
                    650:door('waiver',650,160,120,58,False),
                    1550:check_sheet(paper)}
report['pill_focus']=door('double',185,78,140,86,True)
report['solo_door']=door('touch',525,160,120,58,False)
# The two runs at t185 show the same original objects with opposite
# selections. Compare the unselected pixels as an independent baseline.
pair=[lower(mode,185) for mode in ('waiver','double')]
changed=(pair[0]!=pair[1]).any(-1)
for i,info in enumerate((report['closeups'][185],report['pill_focus'])):
    size=(58,86)[i]
    foreground,_=selection(pair[i],'square',size,size,*info['position'])
    shadow=hard_shadow(pair[i],foreground,2)
    info['darkened_pixels']=int((changed&shadow).sum())
    changed&=~(foreground|shadow)
assert report['closeups'][185]['darkened_pixels']>0 and not changed.any(),'unexpected focus changes'
if args.controls:
    print(json.dumps(report,indent=2))
    raise SystemExit
report['preview']=read(B/'hybrid.json')['preview']
report['hold']=read(B/'details.json')['pause']
(B/'original_ui.json').write_text(json.dumps(report,indent=2)+'\n')
print('Source UI:',len(labels),'labels,',len(tex),'textures, LCD selectors',report['closeups'])
