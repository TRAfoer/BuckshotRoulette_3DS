"""Compare loss_old3ds.mp4 with the source clips and the logged LCD frames.

Run python -B test/loss_sound.py after boot.py loss --video.
The guest log bounds each search, but only the AAC track supplies a match.
"""
from hashlib import sha256
import json
import re
import subprocess

import numpy as np

from tempo_sound import B, ROOT, RAW, RATE, STEP, music_band, scn, match, samples_from_bank


def sources():
    intro=(RAW/'scripts/IntroManager.gd').read_text()
    death=(RAW/'scripts/DeathManager.gd').read_text()
    heaven=(RAW/'scripts/HeavenManager.gd').read_text()
    sequence=intro.split('func RevivalBathroomStart():')[1].split('func MainTrackLoad():')[0]
    checks=('speaker_defib.play()', 'dia.soundArray_clicks[0]', 'MainTrackLoad()',
            'dia.soundArray_clicks[3]', 'cursor.SetCursor(true, true)')
    assert [sequence.index(k) for k in checks]==sorted(sequence.index(k) for k in checks)
    assert 'speaker_heartbeat.play()' not in sequence
    timers=lambda s:[round(60*float(t)) for t in re.findall(r'await get_tree\(\).create_timer\(([\d.]+), false\)',s)]
    assert timers(sequence)==[60,51,30,240,240,123,180]
    assert timers(heaven.split('func BeginLoop():')[1])==[60,666,936]
    assert 'speaker_music.stop()' in heaven and 'speaker_button.play()' in heaven
    assert timers(death.split('func MainDeathRoutine():')[1])==[30,30]
    assert 'audiofile_secondloop' in (RAW/'scripts/MusicManager.gd').read_text()
    main=scn('main')
    retry=next(n['props']['trackArray'] for n in main.nodes() if 'trackArray' in n['props'])
    tracks=[main.ext[main.internal[v['SubResource']]['props']['audiofile_secondloop']['ExtResource']]['path']
            for v in retry]
    assert all('second loop_' in s for s in tracks)
    h=scn('heaven')
    props={n['path']:n['props'] for n in h.nodes()}
    for k,name in [('speaker_music','music/music main_you are presented'),('speaker_button','button death new'),
                   ('show cursor','show cursor')]:
        assert h.ext[props[k]['stream']['ExtResource']]['path']=='res://audio/'+name+'.ogg'
    assert 'stream' not in props['show cursor2']
    return tracks


def verify():
    meta=json.loads((B/'screens/loss.json').read_bytes())
    assert meta['process_exit'] and meta['audible']>0 and not meta['memory_errors']
    assert meta['options']['citra_is_new_3ds']=='Old 3DS'
    app=(ROOT/'intermediate/az/loss/3ds/BuckshotRoulette/BuckshotRoulette.3dsx').read_bytes()
    movie=B/'loss_old3ds.mp4'
    assert sha256(app).hexdigest()==meta['sha256'] and movie.name==meta['video']
    assert sha256(movie.read_bytes()).hexdigest()==meta['video_sha256']
    sample=samples_from_bank(app)
    raw=subprocess.check_output(['ffmpeg','-v','error','-i',str(movie),'-vn','-ac','1',
                                 '-ar',str(RATE),'-f','s16le','-'],
                                creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    pcm=np.frombuffer(raw,'<i2').astype(float)
    screens=re.search(r'typedef enum \{(MENU,.*?)\} Screen;', (ROOT/'game.h').read_text(encoding='utf-8'))[1].split(',')
    # LCD, part, now, screen, age, heaven phase, focus, fx, counter fx, round, lower, greeting, HP
    parts={i:[r for r in meta['loss'] if r[1]==i] for i in range(1,6)}
    assert all(parts.values()) and all(len(r)==13 for r in meta['loss'])

    def row(i,screen,age=0,phase=0):
        return next(r for r in parts[i] if screens[r[3]]==screen and r[4]>=age and r[5]==phase)

    discharge=row(1,'RESCUE',90)[0]
    ratio=max((1+i/10000 for i in range(-25,81)),
              key=lambda r:match(pcm,sample(48),discharge,r,.34,12)[0])
    report=dict(app=meta['sha256'],movie=meta['video_sha256'],source=sources(),correction=ratio,
                events=[],quiet=[],music=[])
    errors=[]

    def cursor_mix(tick):
        # The two quiet cursor chirps overlap the unfiltered heaven loop.
        # Fit a single amplitude and delay for the known music waveform.
        # No effects are used in this fit. The raw capture stays unchanged.
        track=np.fromfile(ROOT/'romfs/heaven.pcm','<i2')
        start=tick-18
        skip=start-row(2,'HEAVEN',60)[0]
        fit,at=match(pcm,track,start,ratio,.98,8,skip*ratio)
        assert fit>.45,(tick,fit)
        ref=np.interp((skip*STEP+np.arange(round(STEP*58)))*ratio,np.arange(len(track)),track)
        residual=pcm.copy()
        begin=round(at*STEP)
        segment=residual[begin:begin+len(ref)]
        delta=np.diff(ref)
        level=(np.diff(segment)@delta)/(delta@delta)
        segment-=level*ref
        return residual

    def cue(i,key,tick,duration=.18,skip=0,pitch=1.,minimum=.36):
        if i==2 and key==139:
            residual=cursor_mix(tick)
            onset=match(residual,sample(key),tick,ratio,.16,10)
            middle,at=match(residual,sample(key),tick+8,ratio,.16,10,8*ratio)
            assert abs(at-8-onset[1])<1 and onset[0]>.2,(tick,onset,middle,at)
            score,obs=middle,at-8
        else:
            score,at=match(pcm,sample(key),tick+skip,ratio*pitch,duration,14,skip*ratio*pitch)
            obs=at-skip
        event=dict(part=i,key=key,expected=tick,observed=round(obs,2),score=round(score,3),pitch=pitch)
        report['events'].append(event)
        print(event)
        if score<minimum or abs(obs-tick)>5:
            errors.append(event)
        return obs

    for i in (1,2,3):
        r=row(i,'DEFEAT')
        assert r[7]==146 and r[8]<0 and r[12]==0
        onset=cue(i,146,r[0],duration=.065)
        # The impact speaker stops at .08 s. Probe after its tail and AAC
        # overlap but before the half-second scene change.
        quiet=pcm[round((onset+11)*STEP):round((onset+25)*STEP)]
        normal=max(match(pcm,sample(k),r[0]+delay+skip,ratio,.2,7,skip*ratio)[0]
                   for k,delay,skip in [(48,29,0),(80,80,54)])
        silence=dict(part=i,rms=round(float(np.std(quiet)),2),normal_revival=round(normal,3))
        report['quiet'].append(silence)
        print(silence)
        if silence['rms']>15 or normal>.35:
            errors.append(silence)

    cue(1,48,discharge)
    for age in (171,411):
        r=row(1,'RESCUE',age)
        began=r[2]-r[4]+age
        shown=(r[4]-age)*5//6+1
        pitch=.5+((began^((shown*2654435761)&0xffffffff))%101)*.001
        cue(1,50,r[0],.023,pitch=round(pitch,3),minimum=.28)
    for i,key,count in [(1,139,1),(2,139,2),(2,7,1),(4,147,1),(5,147,1)]:
        times=[r[0] for r in parts[i] if r[7]==key]
        assert len(times)==count,(i,key,times)
        for t in times:
            cue(i,key,t)
    assert not any(r[7]==10 for r in parts[2] if screens[r[3]]=='HEAVEN')

    # Measure the music band separately from the high-frequency, overlapping
    # effects. Compare phase to the actual source after the common rate fit.
    band=music_band(pcm)
    step=STEP/28

    def music(name,begin,offset,duration):
        original=(ROOT/'romfs'/f'{name}.pcm').read_bytes()
        assert original in app
        track=np.frombuffer(original,'<i2')
        x=(offset*STEP+np.arange(round(duration*STEP)))*ratio
        ref=music_band(np.interp(x,np.arange(len(track)),track))
        start=round((begin+offset-16)*step)
        data=band[start:start+len(ref)+round(32*step)]
        sums=np.cumsum(np.r_[0.,data*data])
        energy=sums[len(ref):]-sums[:-len(ref)]
        scores=np.correlate(data,ref,'valid')/np.sqrt((ref@ref+1)*(energy+1))
        j=int(scores.argmax())
        event=dict(track=name,start=begin,offset=offset,score=round(float(scores[j]),3),
                   lag=round((start+j)/step-begin-offset,3))
        report['music'].append(event)
        print(event)
        if scores[j]<.44 or abs(event['lag'])>6:
            errors.append(event)

    music('again1',row(1,'RESCUE',141)[0],450,100)
    music('again1',row(1,'RESCUE',141)[0],825,65)
    music('heaven',row(2,'HEAVEN',60)[0],120,105)
    music('heaven',row(2,'HEAVEN',60)[0],1030,95)
    music('again2',row(2,'ENTRY')[0],10,80)
    music('techno',row(3,'ENTRY')[0],53,88)
    assert not errors,errors
    (B/'loss_sound.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print('Loss, rescue, heaven, endless restart and both wins OK',report['app'][:12])


if __name__=='__main__':
    verify()
