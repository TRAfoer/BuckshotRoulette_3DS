"""Exercise the two LCDs from menu through signing and the first automatic deal."""
import json, hashlib, re, subprocess, sys
from pathlib import Path
from PIL import Image
import numpy as np
from sign_controls import hard_shadow, selection, check_sheet

P=Path(__file__).resolve().parents[1]
B=P/'build'
S=B/'screens'
def digest(data):return hashlib.sha256(data).hexdigest()
run=json.loads((S/'panels.json').read_bytes())
rom=digest((B/'BuckshotRoulette.3dsx').read_bytes())
assert rom==run['sha256'] and run['from_sd'] and run['process_exit']
assert run['options']['citra_is_new_3ds']=='Old 3DS' and not run['memory_errors']
assert run['video_sha256']==digest((B/run['video']).read_bytes())
assert run['audible']>0
def lcd(t):
    with Image.open(S/f'panels_{t}.png') as im:
        assert im.mode=='RGB' and digest(im.tobytes())==run['screens'][str(t)]
        return np.array(im)[240:,40:360]
def letters(image,y0,y1,levels,offset):
    strip=image[y0:y1]
    ink=np.zeros(strip.shape[:2],bool)
    for level in levels:ink|=(strip==level).all(2)
    assert ink.sum()>100
    m=hard_shadow(strip,ink,offset)
    assert m.sum()>75
    return dict(ink=int(ink.sum()),shadow=int(m.sum()),offset=offset)
titles=letters(lcd(0),72,210,[128,255],2)
# A real table beneath text distinguishes black ink from empty alpha.
table=letters(lcd(3896),170,237,[255],1)
_,item=selection(lcd(3896),'square',44,58,160,61)
door,drug,hall=lcd(152),lcd(188),lcd(1040)
_,selected=selection(door,'square',58,58,222,112)
_,bottle=selection(drug,'square',86,86,78,140)
_,corridor=selection(hall,'square',58,58,160,120)
check_sheet(lcd(1912))
# Measure both door materials after shading, independent of source pose tests.
def metal(image,x):
    p=image[:,x:x+88]
    p=p[p.max(2)>0]
    white=float((p.min(1)==255).mean())
    assert 13000<len(p)<16000 and white<.01
    assert 45<p.mean()<110 and p.std()>28
    return dict(white_fraction=white,mean=round(float(p.mean()),2),pixels=len(p))
materials={'bath':metal(drug,177),'hall':metal(hall,115)}
for image,regions in ((door,[(35,94,122,187),(175,25,269,199)]),
                      (drug,[(35,94,122,189),(175,25,269,199)]),
                      (hall,[(112,32,208,208)]),
                      (lcd(2396),[(121,0,211,202)])):
    keep=np.zeros((240,320),bool)
    for l,t,r,b in regions:keep[t:b,l:r]=True
    assert not image[~keep].any()
for t in (272,532,768,960,1272,1544,2100,2496,2624,2796):
    assert not lcd(t).any(),t
assert (lcd(400).max(2)>0).sum()>1800
# Follow the actual table reveal and require continuous coverage thereafter.
counts={t:int((lcd(t).max(2)>0).sum()) for t in range(2800,3900,4)}
start=next(t for t,n in counts.items() if n>0)
full=next(t for t,n in counts.items() if n>60000)
slide=[n for t,n in counts.items() if start<=t<=full]
assert 4<=len(slide)<=10 and np.all(np.diff(slide)>0),slide
active=[n for t,n in counts.items() if t>=full]
assert min(active)>55000 and len(active)>210 and max(active)-min(active)>500
log=(P/'intermediate/az/r24-panels.log').read_text(errors='replace')
stats={k:dict(draw=int(d),held=int(h)) for k,d,h in re.findall(r'R27PAD (\d+) draw=(\d+) held=(\d+)',log)}
for k in ('1','3','4','5','6'):
    assert 0<stats[k]['draw']<stats[k]['held'],stats
auth=json.loads(subprocess.check_output([sys.executable,'-B',P/'test/original_ui.py','--controls'],cwd=P))
assert auth['rom']==rom
report=dict(app=rom,video=run['video_sha256'],materials=materials,menu=titles,table=table,
            brackets=[selected,bottle,corridor,item],controls=auth,pad=stats,
            slide=slide,table_samples=len(active),first_full=full,min_pixels=min(active))
(B/'panels.json').write_text(json.dumps(report,indent=2)+'\n')
print('PASS',rom[:12],materials,slide,len(active),stats)
