"""Compare R34's signature reveal with the R22 empty table and settled table.

Run after normal SD video, the three signature stereo captures and signature_stereo.py.
The R22 reference is read-only. No emulator or new capture is required.
"""
from pathlib import Path
from functools import lru_cache
import hashlib
import json
import numpy as np
from PIL import Image
from signature_stereo import colour, touch_phase, touch_reference
from sign_controls import hard_shadow, key_focus

P=Path(__file__).resolve().parents[1]
OLD=P/'test/fixtures/r22'

def read(p):return json.loads(p.read_bytes())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()

def session(root,mode,app):
    mono=mode=='sd'
    folder=root/'build'/('screens' if mono else 'stereo/'+mode)
    log=folder/('normal.json' if mono else 'run.json')
    run=read(log)
    if mono:
        assert run['sha256']==app and run['from_sd'] and run['process_exit'] and not run['memory_errors']
        assert run['video_sha256']==sha(root/'build'/run['video'])
        times=run['screens']
    else:
        assert run['mode']==mode and run['sha']==app
        assert run['options']['citra_factor_3d']==dict(normal='100',half='50',flat='0')[mode]
        assert not read(folder/'faults.json')['errors']
        times=run['captures']
    @lru_cache(4)
    def frame(t):
        with Image.open(folder/(('normal_' if mono else '')+str(t)+'.png')) as im:
            key=times[str(t)]
            assert im.mode=='RGB' and hashlib.sha256(im.tobytes()).hexdigest()==(key if mono else key[-1])
            pix=np.asarray(im)
            if mono:return pix.reshape(2,1,240,400,3)
            return pix[240:720].reshape(2,240,2,400,3).transpose(0,2,1,3,4)
    return set(map(int,times)),frame,sha(log)

def count(mask):
    return mask.sum((1,2)).tolist()

def compare(mode,previous,current):
    times,new,log=session(P,mode,current)
    before,old,reference=session(OLD,mode,previous)
    # At 1840 the sheet has left the table but the deck is still at rest.
    # Exclude only the top four rows of the animated background. Require
    # every other difference to be confined to the central model. Compare
    # against a later, independent frame with the corrected depth material.
    # The R22 reference can differ only on the re-occluded mesh surfaces.
    empty=old(1840)[0]
    # The R34 camera has left the table at 1960 and its side panels now
    # stay plain. Compare the same exposed center at the last stable pose.
    settled=new(1860)[0]
    exposed=(empty!=new(1840)[0]).any(-1)
    changed=(settled!=old(1960)[0]).any(-1)&exposed
    changed[:,:4]=False
    eye,yy,xx=changed.nonzero()
    assert 211<=xx.min()<=xx.max()<=226 and 26<=yy.min()<=yy.max()<=40
    assert all(0<n<=70 for n in count(changed))
    depth=read(P/'build/depth_samples.json')
    assert depth['screens_passed'] and depth['geometry_passed']
    if mode=='sd':
        mask=np.zeros((240,400),bool)
        for y,x0,x1 in depth['probes']['home']['packet_runs']:mask[y,x0:x1]=True
        assert mask[yy,xx].all()
    visible=new(1840)[0]
    area=(empty!=visible).any(-1)
    area[:,:4]=False
    _,y,x=area.nonzero()
    assert min(count(area))>2000 and 145<x.min()<x.max()<235 and 20<y.min()<y.max()<150
    assert np.array_equal(visible[area],settled[area])
    # The center strip is clear of the moving deck panels. The full strip
    # must already match the settled pose at 1860.
    strip=np.s_[:,32:130,188:212]
    assert np.array_equal(visible[strip],settled[strip])
    samples=[1400,1580,1608,1630,1670,1682,1720,1750,1776,*range(1780,1844,2),1860]
    rows={}
    lower_checks=dict(ready=0,edit=0,black=0,other=0)
    lower_diff=0
    shadow_diff=0
    unexpected=0
    layout=touch_reference()
    for t in samples:
        if t not in times or t not in before:continue
        a,lower=new(t)
        b,original=old(t)
        # R27 isolates the paper and keypad. Check their original art and
        # coordinates directly, and still require bit-identical automated spans.
        assert np.array_equal(lower[0],lower[-1]),(mode,t,'split LCD')
        ink=colour(lower[0])
        keys=int(ink.sum())
        if keys:assert keys in layout and np.array_equal(ink,layout[keys]),(mode,t,'name')
        phase=touch_phase(mode,t,lower[0],keys)
        expected='ready' if t==1400 else 'edit' if 1608<=t<=1682 else 'black'
        assert phase==expected,(mode,t,phase,expected)
        if t==1630:assert keys in (34,40),(mode,t,keys)
        if t in (1670,1682):assert keys in (75,81),(mode,t,keys)
        changed_lcd=(lower!=original).any(-1)
        lower_diff+=int(changed_lcd.sum())
        if expected=='edit':
            # Key positions and textures are unchanged. A separate LCD
            # latch can move the underscore by one capture. Apart from
            # that blink only the verified 1px shadow may change.
            old_ink=colour(original[0])
            n=int(old_ink.sum())
            if n:assert n in layout and np.array_equal(old_ink,layout[n]),(mode,t,'reference glyph')
            assert abs(n-keys) in (0,6),(mode,t,'reference text',n,keys)
            changed_lcd&=~(old_ink^ink)
            shadow=hard_shadow(lower[0],ink,1)
            shadow[:,40:360]|=key_focus(lower[0,:,40:360])[1]
            shadow_diff+=int((changed_lcd&shadow).sum())
            changed_lcd&=~shadow
        if expected!='ready':
            unexpected+=int(changed_lcd.sum())
            assert not changed_lcd.any(),(mode,t,'unrelated LCD change')
        lower_checks[phase]+=1
        difference=(a!=b).any(-1)&area
        # No paper pixels in the changed region may be repainted or tinted.
        assert np.array_equal(a[difference],settled[difference]),(mode,t,'unrelated change')
        if t<=1580:assert not difference.any(),(mode,t,'early reveal')
        if 1608<=t<=1776:
            # Full stereo can see past the paper at the extreme right edge.
            # Check the physical edge and each affected sample, not a count
            # allowance that could hide a new defect anywhere on the form.
            edge={(1,31,225),(1,32,225)} if mode=='normal' else set()
            changed_pixels=set(zip(*difference.nonzero()))
            assert changed_pixels<=edge,(mode,t,changed_pixels)
        if t>=1810:assert np.array_equal(a[area],settled[area]),(mode,t,'late pop')
        rows[t]=count(difference)
    assert {1400,1580,1670,1750,1780,1790,1800,1824,1840,1860}<=rows.keys()
    ramp=np.array([values for t,values in rows.items() if 1780<=t<=1840])
    assert np.all(np.diff(ramp,axis=0)>=0)
    assert np.all(ramp[-1]==count(area))
    assert all(0<n<m*.10 for n,m in zip(rows[1790],count(area)))
    assert all(.15*m<n<.5*m for n,m in zip(rows[1800],count(area)))
    if mode!='sd':
        assert len(ramp)==31 and (np.diff(ramp,axis=0)>0).sum(axis=0).min()>=9
    assert lower_diff>shadow_diff>0 and lower_checks['ready']==1 and lower_checks['edit']>0
    return dict(reference=reference,run=log,full_pixels=count(area),changed_pixels=rows,
                paired_frames=len(rows),lower_changed_pixels=lower_diff,
                lower_unexpected_pixels=unexpected,lower_shadow_pixels=shadow_diff,lower_checks=lower_checks,
                settled_1860_mismatch=0,corrected_depth_pixels=count(changed))

def main():
    apps=[sha(root/'build/BuckshotRoulette.3dsx') for root in [OLD,P]]
    assert apps[0]!=apps[1]
    for root,app in zip((OLD,P),apps):
        assert read(root/'build/signature_stereo.json')['sha256']==app
    report=dict(r22=apps[0],r30=apps[1],runtime=sha(P/'work/runtime.elf'),
                description='Changed pixels count differences from R22 in the area uncovered by the form. In the uncovered area, compare R34 at 1860 to R22 at 1960 before the camera turns.')
    for mode in ['sd','normal','half','flat']:
        r=report[mode]=compare(mode,*apps)
        print(mode,r['paired_frames'],'pairs, pixels at 1400/1670/1790/1800/1840/1860',
              [r['changed_pixels'][t] for t in (1400,1670,1790,1800,1840,1860)])
    (P/'build/signature_reveal.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')

if __name__=='__main__':main()
