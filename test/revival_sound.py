"""Check the single-player source cues and the recorded revival/cuff reel.

Run python -B test/revival_sound.py after boot.py revival --video, or pass
--source-only to verify just the original scene, scripts and packed samples.
"""
from hashlib import sha256
import argparse
import json
import re
import subprocess

import numpy as np

from tempo_sound import ROOT, NDS, RAW, B, RATE, scn, path, match, samples_from_bank


def sources():
    scene = scn('main')
    nodes = {n['path']:n['props'] for n in scene.nodes()}
    header = (NDS/'source_playable/play_audio_assets.h').read_text()
    keys = {'res://'+name:int(i) for i,name in re.findall(r'/\* (\d+) (audio/.+?) \*/',header)}

    def clip(ref):
        return keys[scene.ext[ref['ExtResource']]['path']]

    def speaker(manager, field):
        ref = manager[field]['NodePath'].removeprefix('../../')
        return clip(nodes[ref]['stream'])

    def script(name):
        return (RAW/f'scripts/{name}.gd').read_text(encoding='utf-8')

    def track(i):
        props = scene.internal[i]['props']
        events = []
        for k,kind in props.items():
            if not k.endswith('/type') or kind not in ('method','audio'):
                continue
            field = k[:-4]
            assert props.get(field+'enabled', True)
            data = props[field+'keys']
            values = ([clip(c['stream']) for c in data['clips']] if kind=='audio' else
                      [v['method'] for v in data['values']])
            events.extend((round(t*60),v) for t,v in zip(data['times']['data'],values,strict=True))
        return sorted(events)

    dealer = nodes['standalone managers/dealer intelligence']
    interaction = nodes['standalone managers/item interaction']
    death = nodes['standalone managers/death manager']
    assert [speaker(dealer,'speaker_'+f+'Handcuffs') for f in ('check','break','give')] == [30,29,116]
    assert [clip(c) for c in dealer['soundArray_cracks']]==list(range(16,22))
    assert [clip(dealer[k]) for k in ('sound_dealerarrive','sound_dealerarriveCuffed')]==[33,34]
    assert speaker(interaction,'speaker_breakcuffs')==110
    assert clip(interaction['sound_use_medicine'])==120
    assert clip(nodes['standalone managers/medicine manager']['death_player'])==112
    assert [speaker(death,k) for k in ('speaker_playerDefib','speaker_heartbeat')]==[48,80]
    tracks = {i:track(i) for i in (493,495,496,503,693,694)}
    assert tracks[493]==[(0,'Animator_GiveHandcuffs'),(54,'Speaker_HandCrack')]
    assert tracks[495]==[(0,'Speaker_DealerArrive')] and tracks[496]==[(0,'Speaker_DealerArrive_Cuffed')]
    assert tracks[503]==[(0,38),(24,'AttachHandCuffs'),(36,'CheckPlayerHandCuffs_Animation')]
    assert tracks[693]==[(0,111)] and tracks[694]==[(0,'PlaySound_BreakHandcuffs')]
    cuffs = script('HandcuffManager')
    assert len(re.findall(r'create_timer\(\.6, false\)\.timeout\s+animator_handcuffsPlayer\.play\("check handcuffs"\)',cuffs))==2
    assert len(re.findall(r'create_timer\(\.6, false\)\.timeout\s+animator_handcuffsPlayer\.play\("player break handcuffs"\)',cuffs))==2
    check = script('DealerIntelligence').split('func DealerCheckHandCuffs():')[1].split('\nfunc ')[0]
    assert check.count('create_timer(.3, false)')==2
    assert 'speaker_checkHandcuffs.play()' in check and 'speaker_breakHandcuffs.play()' in check
    assert 'speaker_breakcuffs.play()' in script('ItemInteraction')
    medicine = script('MedicineManager')
    for k in ('create_timer(3.05, false)','create_timer(1.25 + .1, false)','speaker_medicine.stream = death_player'):
        assert k in medicine
    revivals = re.findall(r'create_timer\(\.4, false\)\.timeout\s+speaker_playerDefib\.play\(\)\s+'
                          r'await get_tree\(\)\.create_timer\(\.85, false\)\.timeout\s+speaker_heartbeat\.play\(\)',
                          script('DeathManager'))
    assert len(revivals)==2
    return dict(scene_sha256=sha256(path('main').read_bytes()).hexdigest(), tracks=tracks,
                check_delay=[36,18], revival_delay=[24,75], medicine_result=264)


def timing(run):
    if 'revival' in run:
        return run['revival'], 'revival.json'
    # The first four-part reel logged guest time but no LCD frame numbers.
    log = (ROOT/'intermediate/az/r24-revival.log').read_text(errors='replace')
    lines = re.findall(r'R25REV ((?:-?\d+ ){5}-?\d+)',log)
    return [[None,*map(int,line.split())] for line in lines], 'R25REV'


def verify(source):
    run = json.loads((B/'screens/revival.json').read_bytes())
    assert run['process_exit'] and run['audible']>0 and not run['memory_errors']
    assert run['options']['citra_is_new_3ds']=='Old 3DS'
    app = (ROOT/'intermediate/az/revival/3ds/BuckshotRoulette/BuckshotRoulette.3dsx').read_bytes()
    movie = B/'revival_old3ds.mp4'
    assert sha256(app).hexdigest()==run['sha256'] and movie.name==run['video']
    assert sha256(movie.read_bytes()).hexdigest()==run['video_sha256']
    sample = samples_from_bank(app)
    raw = subprocess.check_output(['ffmpeg','-v','error','-i',str(movie),'-vn','-ac','1',
                                   '-ar',str(RATE),'-f','s16le','-'],
                                  creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    pcm = np.frombuffer(raw,'<i2').astype(float)
    rows,origin = timing(run)
    phases = {i:[r for r in rows if r[1]==i] for i in sorted(set(r[1] for r in rows))}
    assert list(phases) in ([1,2,3,4],[1,2,3,4,5,6])
    assert all(a[2]<=b[2] for a,b in zip(rows,rows[1:]))

    def edge(part,age):
        return next(r for r in phases[part] if r[3]>=age)

    # Estimate only the common DSP-to-recording resampling correction.
    # The first discharge has a sustained high-frequency section.
    at = edge(1,phases[1][0][4]+5+24)[2]
    ratio = max((1+i/10000 for i in range(-25,81)),
                key=lambda r:match(pcm,sample(48),at,r,.34,12)[0])
    report = dict(app=run['sha256'],movie=run['video_sha256'],source=source,clock=origin,
                  correction=ratio,events=[],parts=sorted(set(r[1] for r in rows)))

    def cue(part,key,age,skip=0,duration=.23):
        row = edge(part,age)
        # Each event is quantized to the first rendered frame crossing its
        # source key. Use LCD time when available and guest time on old logs.
        expected = row[0] if row[0] is not None else row[2]/ratio
        score,found = match(pcm,sample(key),expected+skip,ratio,duration,10,skip*ratio)
        observed = found-skip
        event = dict(part=part,key=key,age=age,guest_tick=row[2],expected=round(expected,2),
                     observed=round(observed,2),score=round(score,3),skip=skip)
        print(event)
        assert score>=.40 and abs(observed-expected)<6, event
        report['events'].append(event)
        return observed

    for part in (1,2,3):
        hit = phases[part][0][4]
        start = hit+(5 if part<3 else 0)
        if part==3:
            assert hit==24+source['medicine_result']
            cue(part,120,24,36)
            cue(part,112,hit)
        shock = cue(part,48,start+24)
        beat = cue(part,80,start+75,54)  # faded in after the discharge
        assert abs((beat-shock)*ratio-51)<3
    use = cue(4,38,74,6)
    check = cue(4,111,74+36+36)
    assert abs((check-use)*ratio-72)<3
    report['cuff_interval_s'] = round((check-use)/60,4)
    # No knuckle crack belongs to this direction of the animation.
    center = (use+check)/2
    crack = max(match(pcm,sample(k),center,ratio,.15,100)[0] for k in range(16,22))
    assert crack<.45, crack
    report['wrong_side_crack_peak'] = round(crack,3)
    if 5 in phases:
        # The extended reel has two uninterrupted, non-revival actions.
        # Test both edges, including the one rejoining mid-animation.
        report['unwanted_revival'] = []
        for part in (5,6):
            assert all(r[5]<0 for r in phases[part])
            at = cue(part,145,phases[part][0][4],duration=.10)
            for key,delay,skip in ((48,29,0),(80,80,54)):
                absent = match(pcm,sample(key),at+delay+skip,ratio,.23,10,skip*ratio)[0]
                assert absent<.32, (part,key,absent)
                report['unwanted_revival'].append(dict(part=part,key=key,peak=round(absent,3)))
    (B/'revival_sound.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print('Reel OK', report['app'][:12], origin, report['cuff_interval_s'], round(crack,3))


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--source-only',action='store_true')
    args = parser.parse_args()
    data = sources()
    if args.source_only:
        samples_from_bank((ROOT/'romfs/sfx.bin').read_bytes())
        print('Original source, scripts and sound bank OK',data)
    else:
        verify(data)
