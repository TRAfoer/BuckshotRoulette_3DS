"""Check the LCDs at game-state transitions, including every VBlank at the three cuts."""
from pathlib import Path
import hashlib,json,re
import numpy as np
from PIL import Image
from loss_stereo import gate_only,choice_only

P=Path(__file__).resolve().parents[1]
B=P/'build'
S=B/'screens'
sha=lambda data:hashlib.sha256(data).hexdigest()
run=json.loads((S/'loss.json').read_bytes())
assert run['options']['citra_is_new_3ds']=='Old 3DS' and run['process_exit'] and not run['memory_errors']
assert run['sha256']==sha((P/'intermediate/loss.3dsx').read_bytes())
assert run['video_sha256']==sha((B/run['video']).read_bytes())
rows=run['loss']
lcd=run['loss_lcd']
assert [r[0] for r in lcd]==list(range(len(lcd))) and len(lcd)>=4400
names=re.search(r'typedef enum \{(MENU,.*?)\} Screen;', (P/'game.h').read_text(encoding='utf8')).group(1).split(',')
def event(part,screen,tick=0,phase=0):
    return next(r for r in rows if r[1]==part and r[3]==names.index(screen) and r[4]>=tick and r[5]==phase)
images={}
def sample(label,at):
    n=(at+1)//2*2
    im=Image.open(S/f'loss_{n}.png').convert('RGB')
    assert sha(im.tobytes())==run['screens'][str(n)]
    images[label]=n
    return np.asarray(im)
def black(a,b):
    assert all(not t and not u for _,t,u in lcd[a:b]),(a,b)
facts=[]
for part,round_,stage,delay,return_ in [(1,1,'RESCUE',141,1),(2,2,'HEAVEN',60,2),(3,0,'ENTRY',0,0)]:
    r=event(part,'DEFEAT')
    cut=r[0]
    assert r[4:]==[0,0,0,146,-1,round_,0,0,0],r
    assert lcd[cut-1][1:]==[1,1]
    first=next(i for i,a,b in lcd[cut-1:] if not a and not b)
    assert first==cut, (first,cut)
    ready=event(part,stage,delay)
    black(cut,ready[0])
    restore=next(i for i,a,b in lcd[cut:] if a)
    # ENTRY has its own 20-tick bathroom fade. Rescue and heaven uncover immediately.
    assert ready[0]<=restore<=ready[0]+(20 if stage=='ENTRY' else 3),(ready[0],restore)
    entry=event(part,'ENTRY')
    assert entry[9]==round_ and entry[11]==return_ and entry[12]==2*(round_+1)
    assert lcd[entry[0]+36][1:]==[1,1]
    facts.append(dict(part=part,cut=cut,first_visible=restore,route=stage,restart=entry[0],batch=round_+1))
    sample(f'entry_{part}',entry[0]+48)
start=event(1,'RESCUE',141)[0]
stop=event(1,'ENTRY')[0]
assert not any(b for _,a,b in lcd[start:stop-2])
assert all(a for _,a,b in lcd[stop-50:stop+30]),"second blackout on rescue handoff"
open_=sample('shock',start+4)[:240]
mid=sample('first_line',event(1,'RESCUE',250)[0])[:240]
named=sample('name',event(1,'RESCUE',520)[0])[:240]
assert open_.mean()>mid.mean()>named.mean()
assert not np.array_equal(mid[190:215],named[190:215])
assert np.sum(np.all(named[188:220,90:310]==255,axis=2))>50
door=event(2,'HEAVEN',726)[0]
fly=event(2,'HEAVEN',0,1)[0]
choice=event(2,'HEAVEN',936,1)[0]
fade=event(2,'HEAVEN',0,2)[0]
assert not any(b for _,a,b in lcd[event(2,'HEAVEN')[0]:door-2])
assert not any(b for _,a,b in lcd[fly+2:choice-2])
assert not any(b for _,a,b in lcd[fade+2:event(2,'ENTRY')[0]-2])
gate=sample('gate',door+24)
isolated=gate[240:,40:360]
gate_only(gate[:240].min(axis=2),isolated.max(axis=2))
# Exclude the white selector when measuring the two iron leaves. The
# grading pass must leave several levels of detail below white.
y,x=np.indices(isolated.shape[:2])
leaves=isolated[(isolated.max(2)>0)&((x<132)|(x>=186)|(y<93)|(y>=146))]
middle,high=np.percentile(leaves,[50,95],axis=0)
white=int(np.all(leaves==255,axis=1).sum())
assert 73<=middle[1]<high[1]<=219 and white<len(leaves)*.01
door_stats=dict(pixels=len(leaves),median=middle.tolist(),p95=high.tolist(),white=white)
choices=[]
for key,offset in [('retry',24),('exit',52),('again',90)]:
    image=sample(key,choice+offset)
    low=image[240:,40:360]
    choice_only(image[:240].min(axis=2),low.max(axis=2),int(key=='exit'))
    choices.append(low)
assert np.array_equal(choices[0],choices[2]) and not np.array_equal(choices[0],choices[1])
for part,label in ((4,'winner_WILLIW'),(5,'winner_AB')):
    t=next(r[0] for r in rows if r[1]==part and r[7]==147)
    win=sample(label,t+60)
    label_pixels=np.all(win[79:131,115:245,:2]>=190,axis=2)
    assert label_pixels.sum()>60
    width=np.ptp(np.where(label_pixels)[1])
    if part==4:long=width
    else:assert long>width+10
logs=(P/'intermediate/az/r24-loss.log').read_bytes()
mem=[list(map(int,x)) for x in re.findall(rb'R26SCENE stage=(\d+) added=(\d+) free=(\d+)',logs)]
assert [n for n,_,_ in mem]==[names.index('RESCUE'),names.index('HEAVEN')]
assert min(f for _,_,f in mem)>0
report=dict(app=run['sha256'],movie=run['video_sha256'],vblanks=len(lcd),routes=facts,captures=images,
            gate_material=door_stats,allocations=mem)
(B/'loss_lcd.json').write_text(json.dumps(report,indent=2)+'\n')
print(facts,mem)
