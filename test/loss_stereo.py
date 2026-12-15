"""Check the loss reel's actual paired LCD frames, including black transitions."""
import hashlib
from functools import lru_cache
import json
from pathlib import Path
if __package__:from .fixture_paths import input_file
else:from fixture_paths import input_file
import re

import numpy as np
from PIL import Image

P = Path(__file__).resolve().parents[1]
B = P/'build'
D = B/'stereo/loss'
numbers = re.search(r'typedef enum \{(MENU,FADE,.*?)\} Screen;', (P/'game.h').read_text(encoding='utf-8'))[1].split(',')
RESCUE, HEAVEN = [numbers.index(k) for k in ('RESCUE','HEAVEN')]

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def read(p):
    return json.loads(p.read_bytes())

def gate_only(upper,lower):
    # At 32 degrees the two source leaves occupy x80..241, y9..190.
    # The action square is centred at (160,120), inside the trigger.
    assert not (lower[:7].any() or lower[193:].any() or
                lower[:,:78].any() or lower[:,244:].any()), 'scenery behind the gate'
    for leaf in [lower[28:177,81:135],lower[28:177,185:240]]:
        assert np.count_nonzero(leaf>=73)>700 and np.unique(leaf).size>=4
    for y in (99,140):
        edge=lower[y-2:y+3,138:182]
        assert (edge>=235).sum(1).max()>=35,'missing focus square'
    # Measure the original foreground rather than inventing a rectangular
    # contour. Its hard shadow follows the breaks in the source graphic.
    crop=lower[94:147,133:187]
    y,x=np.indices(crop.shape)
    edge=np.maximum(abs(x-26.5),abs(y-25.5))
    white=(crop==255)&(edge>=18)&(edge<=22.5)
    assert white.sum()>245,'foreground eroded by shadow'
    def black_fraction(dx,dy):
        exposed=np.roll(white,(dy,dx),(0,1))&~white
        return float((crop[exposed]==0).mean())
    shadow=black_fraction(2,2)
    reverse=black_fraction(-2,-2)
    assert shadow>.85 and shadow>reverse+.14,('gate shadow',shadow,reverse)
    # The former duplicate square made a continuous 19-pixel white
    # line across the upper gate at this camera angle, including in 3D.
    gate=upper[134:164,171:202]
    assert not np.lib.stride_tricks.sliding_window_view(gate==255,16,axis=1).all(-1).any()

def choice_only(upper,lower,selected):
    assert (upper[71:103,54:346]<190).sum()>1500,'missing title'
    assert upper[:65].min()==255 and upper[110:].min()==255,'duplicate choices'
    assert not (lower[:132].any() or lower[169:].any() or
                lower[:,:98].any() or lower[:,222:].any()), 'extra touch UI'
    for idx,(start,end,center) in enumerate([(132,150,142),(150,169,158)]):
        y,x=np.where(lower[start:end]>95)
        assert len(x)>120 and abs(.5*(x.min()+x.max())-159.5)<2
        assert abs(.5*(y.min()+y.max())+start-center)<2
        assert int(y.max()-y.min()+1)>=12
        assert bool(x.max()-x.min()>=100)==(idx==selected)

def inspect():
    run = read(D/'run.json')
    faults = read(D/'faults.json')
    assert run['mode']=='loss' and run['audio']>0
    assert run['sha']==faults['app']==sha(P/'intermediate/loss.3dsx')
    assert run['clock_hash']==sha(D/'frame.csv') and faults['exited'] and not faults['errors']
    assert run['options']['citra_is_new_3ds']=='Old 3DS'
    assert run['options']['citra_render_3d']=='side-by-side-full'
    assert run['options']['citra_factor_3d']=='100' and 'available=1' in run['memory'][0]
    source=read(B/'heaven.json')
    assert source['header_sha256']==sha(B/'heaven.h')
    assert source['romfs_sha256']==sha(P/'romfs/heaven.bin')
    for name,digest in source['sources'].items():
        assert sha(input_file(P, name))==digest,name
    labels=read(P/'intermediate/languages/original.json')[0]
    expected=[labels['DEAD']]
    for key in ('RETRY','EXIT'):
        expected.extend((labels[key], '<  '+labels[key]+'  >'))
    assert [k['text'] for k in source['labels']]==expected
    assert all('trig_' not in k['path'] for k in source['groups'])
    assert [g['copies'] for g in source['groups'] if g['role']==7]==[9]
    r=np.asarray(run['loss'])
    assert r.shape[1]==13 and set(r[:,1])=={1,2,3,4,5}
    ticks=sorted(map(int,run['captures']))
    assert max(np.diff(ticks))<=8
    checked=set()
    @lru_cache(maxsize=6)
    def frame(screen,phase,t):
        rows=r[(r[:,3]==screen)&(r[:,5]==phase)]
        cue=rows[np.argmin(abs(rows[:,4]-t)),0]
        k=min(ticks,key=lambda i:abs(i-cue))
        assert abs(k-cue)<=4
        stamp,w,h,digest=run['captures'][str(k)]
        assert stamp-run['start']==k and (w,h)==(800,960)
        with Image.open(D/f'{k}.png') as im:
            assert im.mode=='RGB' and (w,h)==im.size
            assert hashlib.sha256(im.tobytes()).hexdigest()==digest
            top,pad=np.asarray(im)[240:720].reshape(2,240,2,400,3).transpose(0,2,1,3,4)
        assert np.array_equal(*pad),(k,'disparity on bottom LCD')
        checked.add(k)
        return top[...,1].astype('i2'),pad[0,:,40:360].max(axis=-1).astype('i2'),k
    def shift(scene,t,box):
        screen,phase=scene
        a,b,k=frame(screen,phase,t)
        x,y,w,h=box
        left,right=a
        patch=left[y:y+h,x:x+w]
        scores={(dx,dy):float(np.mean(abs(patch-right[y+dy:y+h+dy,x+dx:x+w+dx])))
                for dy in range(-2,3) for dx in range(-8,9)}
        best=min(scores,key=scores.get)
        return dict(frame=k,dx=best[0],dy=best[1],error=round(scores[best],3),flat=round(scores[0,0],3))
    # Fixed regions cover the opening depth layers. Compare neighbouring
    # frames and both sides near the door as it rotates through the frustum.
    res=(RESCUE,0)
    sky=(HEAVEN,0)
    fly=(HEAVEN,1)
    exit_scene=(HEAVEN,2)
    matches={}
    for name,scene,t,box in [('rescue',res,350,(124,60,154,110)),('birds',sky,165,(225,31,61,121)),
                              ('gate',sky,755,(152,68,67,112)),('background',sky,755,(257,18,111,136))]:
        result=shift(scene,t,box)
        assert 1<=result['dx']<=3 and result['dy']==0 and result['error']<result['flat']*.65,(name,result)
        matches[name]=result
    near=[]
    for t in range(120,165,8):
        for x in (12,36,337,362):
            for y in (12,40,124,152):
                sample=shift(fly,t,(x,y,24,24))
                if sample['dy']==0 and -5<=sample['dx']<=-1 and sample['flat']>5 and sample['error']<sample['flat']*.45:
                    near.append(sample)
    assert len({x['frame'] for x in near})>=3 and min(x['dx'] for x in near)<=-2
    # The lower screen is black during every noninteractive phase, and
    # camera motion continues independently in both eyes. Avoid the few
    # ticks either side of a transfer because scene logs precede the LCD.
    motion={}
    for name,scene,start,end in [('rescue',res,176,730),('sky',sky,92,712),('flight',fly,20,856)]:
        change=0
        last=None
        for t in range(start,end,16):
            top,pad,k=frame(*scene,t)
            assert not pad.any(),(name,k)
            assert np.count_nonzero(top[0]!=top[1])>500,(name,k,'missing depth')
            assert abs(float(top[0].mean()-top[1].mean()))<3,(name,k,'stale eye')
            if last is not None and min(np.count_nonzero(x!=y) for x,y in zip(top,last))>60:
                change+=1
            last=top
        assert change>=6,(name,change)
        motion[name]=change
    for scene in (res,sky):
        for t in (20,36,48):
            eyes,pad,k=frame(*scene,t)
            assert not eyes.any() and not pad.any(),(scene,k,'stale blackout')
    # The original dialogue remains stationary in the rescue shot.
    eyes,_,_=frame(*res,420)
    text=(eyes[:,188:222,108:286]>230)
    assert text[0].sum()>90 and np.array_equal(*text)
    gate=[]
    for t in (752,764,776):
        eyes,pad,k=frame(*sky,t)
        for eye in eyes:
            gate_only(eye,pad)
        gate.append(k)
    # The upward pan ends on the same zero-parallax title in both eyes.
    # The lower LCD contains only two touch labels. Their width measures
    # which original pair of angle brackets is actually being displayed.
    ui=[]
    for t,selected in [(961,0),(992,1),(1032,0)]:
        eyes,pad,k=frame(*fly,t)
        assert np.array_equal(*eyes)
        choice_only(eyes[0],pad,selected)
        ui.append([k,selected])
    levels=[]
    for t in (20,72,112,128,144,160,180):
        top,pad,k=frame(*exit_scene,t)
        assert not pad.any() and np.ptp(top)==0,(k,'fade mismatch')
        levels.append(int(top[0,0,0]))
    assert levels[0]==255 and levels[-1]==0 and max(np.diff(levels))<=0 and len(set(levels))>=5
    info=dict(app=run['sha'],frames=len(checked),available=len(ticks),motion=motion,
              disparity=matches,door_near_dx=sorted(set(x['dx'] for x in near)),
              gate=gate,selection=ui,fade=levels,heaven=source['romfs_sha256'],
              faults=faults['errors'],switches=len(faults['switches']))
    (B/'loss_stereo.json').write_text(json.dumps(info,indent=2)+'\n')
    print(json.dumps(info,ensure_ascii=True))

if __name__=='__main__':
    inspect()
