"""Measure the actual AAC from the Old 3DS recordings, using the original clips.

Run python -B test/audio_capture.py [--compare-r21] after boot.py. Only the
R24 detections are pass criteria. Old scores refer to the same clips and
input windows, even if the game's random inventory was different.
"""
from functools import cache
from hashlib import sha256
import argparse
import json
import re
import subprocess

import numpy as np

from tempo_sound import ROOT, NDS, RAW, scn, path, match, samples_from_bank

OLD = ROOT/'test/fixtures/r21'
USE = {90:121, 92:115, 95:119, 97:117, 93:116, 96:120, 94:118, 91:114, 89:113}


def sources():
    header = (NDS/'source_playable/play_audio_assets.h').read_text()
    ids = {'res://'+name:int(i) for i,name in re.findall(r'/\* (\d+) (audio/.+?) \*/',header)}

    def key(scene, ref):
        return ids[scene.ext[ref['ExtResource']]['path']]

    scene = scn('main')
    props = {n['path']:n['props'] for n in scene.nodes()}
    manager = props['standalone managers/item manager']
    table = props['tabletop parent/main tabletop/compartments parent/compartment manager']
    assert [key(scene,r) for r in manager['soundArray_itemGrab']] == list(range(60,65))
    assert [key(scene,r) for r in table['soundArray_briefcase']] == [3,2]
    assert [key(scene,r) for r in table['soundArray_main']] == [85,87,86]
    assert key(scene,props['speaker parent/ambience_restroom']['stream']) == 0
    items = {}
    for f in sorted((RAW/'instances').glob('item_*.tscn.remap')):
        item = scn(f.name.split('.')[0])
        p = next(n['props'] for n in item.nodes() if 'sound_pickup' in n['props'])
        pickup = key(item,p['sound_pickup'])
        items[key(item,p['sound_placeDown'])] = dict(scene=f.name.split('.')[0],
                                                     pickup=pickup, use=USE[pickup])
    assert set(items)==set(range(101,110))
    return items


@cache
def application(root, reel):
    app = (root/('intermediate/showcase.3dsx' if reel else 'build/BuckshotRoulette.3dsx')).read_bytes()
    if root==ROOT:
        assert (ROOT/'romfs/sfx.bin').read_bytes() in app
    return sha256(app).hexdigest()


def read(root, mode):
    b = root/'build'
    data = json.loads((b/'screens'/f'{mode}.json').read_bytes())
    assert data['process_exit'] and not data['memory_errors'] and data['audible']>0
    assert data['from_sd']==(mode!='showcase')
    assert data['sha256']==application(root,mode=='showcase'), (mode,'stale executable')
    video = b/data['video']
    assert data['video_sha256']==sha256(video.read_bytes()).hexdigest(), (mode,'stale capture')
    raw = subprocess.check_output(['ffmpeg','-v','error','-threads','1','-i',str(video),
                                   '-vn','-ac','1','-ar','22050','-f','s16le','-'],
                                  creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    return data,np.frombuffer(raw,'<i2').astype(float)


def measure(mode, sample, items, current=None):
    data,pcm = read(OLD if current else ROOT,mode)
    banks = data['bank_frames']
    events = {}

    def probe(key, tick, radius=14, length=.19, skip=0, pitches=(1000,)):
        # Fit the capture rate once. Only sources with randomized or reduced
        # pitch in the game use a search beyond that common clock.
        clip = sample(key)[:60000]
        return max((*match(pcm,clip,tick+skip,rate*i/1000,length,radius,skip*rate*i/1000),i)
                   for i in pitches)

    def record(name, key, tick, minimum=.38, result=None, **kw):
        score,at,pitch = result or probe(key,tick,**kw)
        if not current:
            assert score>=minimum, (mode,name,key,tick,score,minimum)
        events[name] = dict(clip=key,expected_tick=tick,score=round(score,3),
                            observed_s=round(at/60,4) if score>=minimum else None,
                            pitch=pitch/1000 if score>=minimum else None)
        return at

    # Use a door or the prize machine, both unchanged between versions.
    anchor,key = (banks[1]-1262,6) if mode=='showcase' else (
        {'normal':190,'entrance':1150,'double':530,'touch':530}[mode],83)
    fit,_,rate = max((*match(pcm,sample(key)[:60000],anchor,1+i/10000,.25,20),1+i/10000)
                     for i in range(-8,64))
    assert fit>.55, (mode,fit)
    record('machine' if key==6 else 'door',key,anchor,radius=20)
    result = dict(video=data['video'],sha256=data['sha256'],video_sha256=data['video_sha256'],
                  capture_rate=rate,events=events)
    if mode=='showcase':
        # The ending bank is an observed clock anchor after all scene loads.
        end = banks[1]
        record('phone_placed',103,end-3472,radius=28)
        for name,key,dt in [('left_latch',4,752),('right_latch',5,707),('open',88,642)]:
            record(name,key,end-dt,.31,radius=20)
        # Count distinct transients, not overlapping hits on the same peak.
        peaks = []
        for dt in range(549,609,3):
            score,at,_ = probe(84,end+dt,1.5,.095,pitches=range(950,1001,2))
            if score>=.52 and (not peaks or at-peaks[-1]>4):
                peaks.append(at)
        result['labels'] = dict(scheduled=6, distinct_peaks_s=[round(t/60,4) for t in peaks])
        if not current:
            assert len(peaks)>=5, peaks
        for i in range(6):
            tick = end+636+(i*99+2)//5+(24 if i==5 else 0)
            record(f'stat_{i+1}',146,tick,radius=8,length=.108,
                   pitches=(150,) if i==5 else range(950,1001))
        return result

    # The hum is periodic. Limit the late match to avoid an adjacent cycle.
    bath = record('fluorescent',0,banks[1],.23,radius=6)
    record('fluorescent_late',0,banks[1]+50,.23,result=probe(0,bath,radius=3,skip=50))
    if mode=='entrance':
        for i,(grab,answer) in enumerate(((210,385),(680,860)),1):
            record(f'bottle_{i}',99,grab,.28)
            record(f'answer_{i}',100,answer)
        return result
    table = banks[-1]
    times = [record(f'table_{offset}',87,table+offset,.44,
                    result=probe(87,table,skip=offset)) for offset in (0,60,100)]
    assert all(abs(t-times[0]-d)<3 for t,d in zip(times,(0,60,100)))
    if mode=='normal':
        return result

    inputs = data['taps'] or data['inputs']
    ticks = sorted(int(t) for t in inputs if 2500<int(t)<3400)
    assert len(ticks)==16 and all(b-a==38 for a,b in zip(ticks,ticks[1:]))
    record('case_up',3,table+354,radius=24)
    # Endless grants 2..5 items. Infer the count independently from the
    # retiring case so a missing grab or placement can't shorten this test.
    count = current['count'] if current else max(range(2,6),
        key=lambda n:probe(2,ticks[2*n-1]+27)[0])
    result['count'] = count
    record('case_down',2,ticks[2*count-1]+27)
    for j in range(count):
        start,drop = ticks[2*j:2*j+2]
        record(f'grab_{j+1}',60+j,start)
        name = f'place_{j+1}'
        if current:
            record(name,current['events'][name]['clip'],drop)
        else:
            (best,k),(other,_) = sorted(((probe(k,drop),k) for k in items),reverse=True)[:2]
            assert best[0]-other[0]>.16, (mode,name,k,best,other)
            record(name,k,drop,result=best)
            events[name]['runner_up'] = round(other[0],3)

    # The first slot must now sound like the material actually placed there.
    use_tick = 4262 if mode=='touch' else 4292
    assert str(use_tick) in inputs
    item = items[events['place_1']['clip']]
    taken = record('pickup',item['pickup'],use_tick,pitches=range(930,1001),length=.16)
    # Some clips have very soft opening frames. Align their first strong
    # transient and report the inferred start of the original sample.
    def onset(skip):
        score,at,pitch = probe(item['use'],use_tick+24,skip=skip)
        return score,at-skip,pitch
    action = record('animation',item['use'],use_tick+24,
                    result=max(onset(dt) for dt in (0,10,22,40)))
    if not current:
        assert abs(action-taken-24)<7, (mode,action-taken)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--compare-r21',action='store_true')
    args = parser.parse_args()
    items = sources()
    sample = samples_from_bank((ROOT/'build/BuckshotRoulette.3dsx').read_bytes())
    report = dict(main_scene_sha256=sha256(path('main').read_bytes()).hexdigest(),items=items,
                  method='First-difference normalized cross-correlation, AAC mono at 22050 Hz',
                  R24={})
    for mode in ('normal','entrance','touch','double','showcase'):
        run = measure(mode,sample,items)
        report['R24'][mode] = run
        if args.compare_r21:
            report.setdefault('R21',{})[mode] = measure(mode,sample,items,run)
        print(mode,len(run['events']),'clip matches',run.get('labels',''))
    (ROOT/'build/audio_capture.json').write_text(json.dumps(report,indent=2)+'\n')


if __name__=='__main__':
    main()
