"""Correlate the recorded tempo reel with the actual single-player audio bank.

Run python -B test/tempo_sound.py after the Old 3DS tempo capture. This uses
the AAC stream for detection, and the guest log only to bound search windows.
"""
from functools import cache
from hashlib import sha256
from pathlib import Path
import json
import re
import struct
import subprocess
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
NDS = ROOT.parent/'NDS/nds_first_person_test'
B = ROOT/'build'
sys.path.insert(0, str(NDS/'tools'))
sys.path.insert(0, str(ROOT))
from export_original_audio import decode_ds_ima
from source_data import RAW, Bin, scn, path

RATE = 22050
STEP = RATE / 60


def source_audio():
    scene = scn('main')
    nodes = scene.nodes()
    props = nodes[14]['props']
    assigned = props['speakerArray_pitchShift'] + props['speakerArray_pitchShift3D']
    paths = [v['NodePath'].removeprefix('../../') for v in assigned]
    minimum = {n['parent']:n['props']['lowestPitchValue'] for n in nodes if n['path'] in paths}
    assert minimum == {453:.3,443:.3,426:.3,403:.1,455:.3,535:.3}
    assert all(nodes[i]['props'].get('pitch_scale',1)==1 for i in minimum)
    assert nodes[34]['props']['pitchShiftDuration'] == 7 and nodes[444]['props']['fadeDuration'] == 5
    assert nodes[384]['props']['max_polyphony'] == 60
    layout = (RAW/'default_bus_layout.tres.remap').read_text()
    resource = RAW/re.search(r'path="res://([^"]+)"',layout)[1]
    bus = Bin(resource).parse()
    p = bus.internal[-1]['props']
    assert p['bus/1/name'] == nodes[443]['props']['bus'] == 'music'
    assert p['bus/1/effect/0/enabled'] and bus.internal[p['bus/1/effect/0/effect']['SubResource']]['type']=='AudioEffectLowPassFilter'
    assert not any(p[f'bus/0/effect/{j}/enabled'] for j in (0,1))
    for name in ('SpeakerController','SpeakerController3D'):
        txt = (RAW/f'scripts/{name}.gd').read_text()
        assert re.search(r'\belapsed_pitch\s*\+=\s*get_process_delta_time\(\)',txt)
        assert re.search(r'\bease\(\s*c\s*,\s*0\.4\s*\)',txt)
    header = (NDS/'source_playable/play_audio_assets.h').read_text()
    lookup = {f:'res://'+name for f,name in re.findall(r'/\* (\d+) (audio/.+?) \*/',header)}
    for node,key in ((350,144),(384,84),(402,80),(429,48),(453,146),(455,32),(535,79),(537,147)):
        stream = nodes[node]['props']['stream']['ExtResource']
        assert scene.ext[stream]['path'] == lookup[str(key)]
    events = []
    for idx in (409,404,403):
        p = scene.internal[idx]['props']
        keys = []
        for k,kind in p.items():
            if kind != 'audio' or not k.endswith('/type'):
                continue
            assert p[k[:-4]+'path']['NodePath'].endswith('/rack shotgun_animator')
            data = p[k[:-4]+'keys']
            for time,clip in zip(data['times']['data'],data['clips']):
                name = scene.ext[clip['stream']['ExtResource']]['path']
                key = next(int(i) for i,wav in lookup.items() if wav==name)
                keys.append((idx,round(time*60),key))
        events.extend(sorted(keys))
    assert events == [(409,0,72),(404,0,68),(404,6,123),(404,30,124),(403,0,72),(403,18,58)]
    return dict(scene_sha256=sha256(path('main').read_bytes()).hexdigest(), pitch_minimum=minimum,
                bus_sha256=sha256(resource.read_bytes()).hexdigest(), loading_tracks=events)


def samples_from_bank(app):
    bank = (ROOT/'romfs/sfx.bin').read_bytes()
    assert bank in app
    offsets = struct.unpack_from('<148I', bank)
    source = (NDS/'nitrofs_independent_layers_release/audio/soundbank.bin').read_bytes()
    header = (NDS/'source_playable/play_audio_assets.h').read_text()
    entries = {int(i): (int(off), int(size), int(n)) for off, size, n, i in re.findall(
        r'\{(\d+)u, (\d+)u, \d+u, (\d+)u, 22050, .*?\}, /\* (\d+) ', header)}
    assert sum(bool(v) for v in offsets)==132
    for key,offset in enumerate(offsets):
        if offset:
            start,size,_ = entries[key]
            assert bank[offset:offset+size] == source[start:start+size], key

    @cache
    def sample(key):
        _, size, n = entries[key]
        raw = bank[offsets[key]:offsets[key]+size]
        return decode_ds_ima(raw).astype(float)[:n]

    return sample


def match(pcm, src, tick, rate, duration=.18, radius=5, source_tick=0):
    # First differences suppress bass. Normalization uses the exact energy
    # of each candidate to avoid mistaking the louder, overlapping effects.
    x = source_tick*STEP + np.arange(round(duration*RATE))*rate
    assert x[-1] < len(src)
    ref = np.diff(np.interp(x, np.arange(len(src)), src))
    start = round((tick-radius)*STEP)
    seg = np.diff(pcm[start:start+len(x)+round(2*radius*STEP)])
    nfft = 1 << (len(ref)+len(seg)-1).bit_length()
    dots = np.fft.irfft(np.fft.rfft(ref[::-1], nfft)*np.fft.rfft(seg, nfft), nfft)
    energy = np.cumsum(np.r_[0., seg*seg])
    energy = energy[len(ref):]-energy[:-len(ref)]
    scores = dots[len(ref)-1:len(seg)]/np.sqrt((ref@ref+1)*(energy+1))
    i = int(scores.argmax())
    return float(scores[i]), (start+i)/STEP


def music_band(wave):
    # The source music bus has a 156 Hz low pass. Isolate that band in both
    # recordings without fitting a filter to the captured effects.
    hz = np.fft.rfftfreq(len(wave), 1/RATE)
    weights = (1-1/(1+(hz/28)**6))/(1+(hz/160)**6)
    return np.fft.irfft(np.fft.rfft(wave)*weights, n=len(wave))[::28]


def music_probes(capture, track, origin, clock, pos, rates, ratio, event_delay):
    def window(at, coordinates):
        ref = music_band(np.interp(coordinates, np.arange(len(track)), track))
        start = round((at-20)*STEP/28)
        part = capture[start:start+len(ref)+round(40*STEP/28)]
        sums = np.cumsum(np.r_[0., part*part])
        power = sums[len(ref):]-sums[:-len(ref)]
        score = np.correlate(part, ref, 'valid')/np.sqrt((ref@ref+1)*(power+1))
        best = int(score.argmax())
        return round(float(score[best]),3), round((start+best)*28/STEP-at,2)

    # A restart opens a new ROM file. Anchor its position against the dry
    # pre-event audio before testing the integrated pitch curve.
    x = np.arange(round(55*STEP))
    base = clock[0,0]
    lead, delay = window(base-75, ((base-75-origin)*STEP+x)*ratio)
    music_origin = (base-origin-delay+event_delay)*ratio
    evidence = dict(prior_score=lead, prior_delay=delay, windows=[])
    for offset in (120,300,350,410,460,570):
        at = base+offset
        coords = (music_origin+np.interp(at+x/STEP,clock[:,0],pos))*STEP
        score, lag = window(at, coords)
        plain, _ = window(at, coords[0]+x*ratio)
        evidence['windows'].append(dict(offset=offset,score=score,delay=lag,unchanged=plain,
            pitch=round(float(np.interp(at,clock[:,0],rates)),3)))
    return evidence


def verify():
    run = json.loads((B/'screens/tempo.json').read_bytes())
    assert run['process_exit'] and not run['memory_errors'] and run['options']['citra_is_new_3ds'] == 'Old 3DS'
    app = (ROOT/'intermediate/az/tempo/3ds/BuckshotRoulette/BuckshotRoulette.3dsx').read_bytes()
    movie = B/'tempo_old3ds.mp4'
    assert sha256(app).hexdigest() == run['sha256'] and movie.name == run['video']
    assert sha256(movie.read_bytes()).hexdigest() == run['video_sha256']
    sample = samples_from_bank(app)
    raw = subprocess.check_output(['ffmpeg','-v','error','-i',str(movie),'-vn','-ac','1',
                                   '-ar',str(RATE),'-f','s16le','-'],
                                  creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    pcm = np.frombuffer(raw, '<i2').astype(float)
    track = np.fromfile(ROOT/'romfs/techno.pcm','<i2')
    assert track.tobytes() in app
    capture = music_band(pcm)
    rows = {p:[r for r in run['tempo'] if r[1] == p] for p in range(1,5)}
    beats = [[r[0] for r in rows[p] if r[6] == 84] for p in (1,2)]
    assert [len(b) for b in beats] == [5,5]
    # boot.py corrects the whole track from guest VBlank to 60 Hz. Fit a
    # single correction on the first regular beat and reuse it everywhere.
    ratio = max((1+i/10000 for i in range(-25,81)), key=lambda r:match(pcm, sample(84), beats[0][0], r)[0])
    report = dict(app=run['sha256'], movie=run['video_sha256'], correction=ratio, source=source_audio(), phases={})
    failures = []

    def cue(label, key, tick, minimum=.28, pitch=1., **opts):
        score, observed = match(pcm, sample(key), tick, ratio*pitch, **opts)
        cues[label] = dict(key=key, expected=tick, observed=round(observed,2), score=round(score,3), pitch=pitch)
        if score < minimum or not -3 < observed-tick < 5:
            failures.append((p,label))
        return observed

    for p, targets in enumerate(beats, 1):
        cues = report['phases'][p] = {}
        detected = [cue(f'beat{i+1}', 84, tick, .45) for i,tick in enumerate(targets)]
        interval = (detected[-1]-detected[0])/4
        expected = 19.2 if p==1 else 10.2
        cues['mean_interval_ticks'] = round(interval,3)
        if abs(interval-expected)>1.5 or max(abs(np.diff(detected)-np.diff(targets)))>2:
            failures.append((p,'spacing'))
        at = next(r[3] for r in rows[p] if r[6]==122)
        for j,(key,age) in enumerate([(72,87 if p==1 else 39),(68,at),(123,at+6),(124,at+30),(72,at+48),(58,at+66)]):
            frame = next(r[0] for r in rows[p] if r[3]>=age)
            cue(f'animation{j+1}', key, frame, .09 if key in (72,68) else .25, duration=.21)

    for p in (3,4):
        cues = report['phases'][p] = {}
        active = [r for r in rows[p] if r[4]]
        hit = next(r for r in active if r[6]==146)
        crash = next(r for r in active if r[6]==32)
        splat = next(r for r in active if r[5]>=10)
        pitch = round(.3+((splat[2]*2654435761)&0xffffffff)%201*.001, 3)
        cue('splatter',144,splat[0],.18,pitch=pitch,duration=.36)
        # Reconstruct positions from the *scaled* scene clock. Then estimate
        # local pitch by waveform fit and compare against a normal-speed clip.
        clock = np.asarray([[r[0],r[5]] for r in active],float)
        rates = 1-.7*(1-clock[:,1]/420)**2.5
        pos = np.cumsum(np.r_[0., np.diff(clock[:,0])*rates[:-1]*ratio])
        def probe(label, key, at, source_tick):
            initial = np.interp(at,clock[:,0],pos)
            when = np.interp(initial+source_tick,pos,clock[:,0])
            target = float(np.interp(when+1,clock[:,0],rates))
            s = sample(key)
            def look(speed):
                return match(pcm,s,when,speed*ratio,duration=.048,radius=10,source_tick=source_tick)
            score, found, measured = max((*look(target+i*.0005),target+i*.0005) for i in range(-60,61))
            plain,_ = look(1.)
            cues[label] = dict(key=key, source_tick=source_tick, expected=round(when,2), observed=round(found,2),
                               pitch=round(measured,4), target=round(target,4), score=round(score,3), normal=round(plain,3))
            if score<.35 or score<plain+.09 or abs(measured-target)>.023:
                failures.append((p,label))
            return measured
        initial = probe('onset',146,hit[0],0)
        mid = probe('impact',32,crash[0],0)
        late = probe('impact_tail',32,crash[0],75)
        count_at = next(r[0] for r in active if r[3]>=(165 if p==3 else 246)+180)
        recovery = probe('counter',79,count_at,0)
        if not initial<mid<late<recovery:
            failures.append((p,'pitch recovery'))
        # The second counter reuses the first win's NDSP channel. A clear
        # can leave a partially played PCM block that resumes at the *new*
        # pitch. Match the exact segment around the 2.33 s stop separately.
        if p==4:
            expected = cues['counter']['target']
            leaked, at = max(match(pcm,sample(147),count_at+1,(expected+i*.0005)*ratio,
                                   duration=.052,radius=5,source_tick=140) for i in range(-12,13))
            cues['resumed_winner'] = dict(score=round(leaked,3),location_tick=round(at,2))
            if leaked>.35:
                failures.append((p,'interrupted victory clip resumed at counter',round(leaked,3)))
        if abs(cues['counter']['observed']-count_at)>4:
            failures.append((p,'counter outside four LCD ticks'))
        delay = cues['onset']['observed']-hit[0]
        bgm = music_probes(capture,track,rows[1 if p==3 else 4][0][0],clock,pos,rates,ratio,delay)
        cues['music'] = bgm
        if bgm['prior_score'] < .6 or sum(w['score']>.42 and w['score']>w['unchanged']+.12
                                          for w in bgm['windows']) < 4:
            failures.append((p,'music pitch recovery'))
        batch = [r for r in rows[p] if r[6] in (127,147)]
        assert [r[6] for r in batch]==[127,147,127]
        for j,r in enumerate(batch):
            cue(f'batch{j}',r[6],r[0],.18)
        # The second shutdown cuts the sustained winner clip early.
        remain = batch[2][0]-batch[1][0]+25
        after,_ = match(pcm,sample(147),batch[2][0]+25,ratio,source_tick=remain*ratio)
        cues['winner_after_shutdown'] = round(after,3)
        if after>.2:
            failures.append((p,'winner still audible'))
    if failures:
        print(json.dumps(report, indent=2))
        raise AssertionError(failures)
    print('Recorded audio matched both five-beat sequences and six animation cues per pass.')
    for p in (3,4):
        row = report['phases'][p]
        print('Phase',p,'rate samples',[row[key]['pitch'] for key in ('onset','impact','impact_tail','counter')],
              'music correlations',[w['score'] for w in row['music']['windows']])
    return report


if __name__ == '__main__':
    out = verify()
    (B/'tempo_sound.json').write_text(json.dumps(out,indent=2)+'\n',encoding='utf8')
