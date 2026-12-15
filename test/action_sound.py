"""Check the four single-player animation tracks and their normal SD capture.

Run python -B test/action_sound.py --source-only before a build. After recording
boot.py normal --sd --video, omit the flag. --compare-r22 adds the last archived
pre-fix SD capture for which both the application and video are retained.
"""
import argparse
import json
import re
import struct

from audio_capture import ROOT, NDS, scn, path, sha256, match, read, samples_from_bank

EXPECTED = {
    401:[(12,70),(66,123),(76,124)],
    402:[(0,69),(18,71),(60,123),(78,124)],
    411:[(6,68),(18,72),(90,123),(114,124)],
    412:[(0,66),(42,67),(60,123),(84,124)],
}


def source_check():
    scene = scn('main')
    header = (NDS/'source_playable/play_audio_assets.h').read_text()
    ids = {'res://'+name:int(i) for i,name in re.findall(r'/\* (\d+) (audio/.+?) \*/',header)}
    bank = (ROOT/'romfs/sfx.bin').read_bytes()
    offsets = struct.unpack_from('<148I',bank)
    original = (NDS/'nitrofs_independent_layers_release/audio/soundbank.bin').read_bytes()
    entries = {int(i):(int(start),int(size)) for start,size,i in re.findall(
        r'\{(\d+)u, (\d+)u, .*?\}, /\* (\d+) ',header)}
    report = dict(main_sha256=sha256(path('main').read_bytes()).hexdigest(),
                  bank_sha256=sha256(bank).hexdigest(),tracks={})
    for idx,expected in EXPECTED.items():
        p = scene.internal[idx]['props']
        events = []
        for key,kind in p.items():
            if not key.endswith('/type') or kind!='audio':
                continue
            assert p[key[:-4]+'path']['NodePath'].endswith('/rack shotgun_animator')
            data = p[key[:-4]+'keys']
            for t,clip in zip(data['times']['data'],data['clips'],strict=True):
                assert clip['start_offset']==clip['end_offset']==0
                k = ids[scene.ext[clip['stream']['ExtResource']]['path']]
                start,n = entries[k]
                assert offsets[k] and bank[offsets[k]:offsets[k]+n]==original[start:start+n]
                events.append((round(t*60),k))
        assert sorted(events)==expected, (idx,events)
        report['tracks'][idx] = sorted(events)
    return report


def capture(root,sample):
    run,pcm = read(root,'normal')
    current = root==ROOT
    # Use the final two button presses before exit, with the activation cue
    # as the time anchor. The camera can drift slightly during scene changes.
    inputs = sorted(int(k) for k,v in run['inputs'].items() if v==8)
    raised,act = inputs[-2:]
    assert act-raised==140 and act>3000
    ratio = max((1+i/10000 for i in range(-8,64)),
                key=lambda r:match(pcm,sample(83)[:9000],190,r,.25,16)[0])
    result = dict(video=run['video'],video_sha256=run['video_sha256'],app_sha256=run['sha256'],
                  rate=ratio,events={})

    def event(name,key,at,radius=12,require=True,windows=(0,),duration=.19):
        # Some quiet foley onsets overlap the impact or the room crash.
        # Probe their individual transients and subtract the source offset.
        def window(skip):
            score,found = match(pcm,sample(key),at+skip,ratio,duration,radius,skip*ratio)
            return score,found-skip,skip
        score,when,skip = max(window(w) for w in windows)
        result['events'][name] = dict(clip=key,expected_tick=round(at,2),score=round(score,4),
            source_offset_ticks=skip,observed_seconds=round(when/60,4) if score>.35 else None)
        if require:
            assert score>.35, (name,at,score)
        return when

    # A positive control. The old LOADING pair is distinct from the action.
    load = event('loading_first',123,raised-295,135)
    load2 = event('loading_second',124,load+24)
    assert abs(load2-load-24)<6
    start = event('action_start',66,act)
    times = []
    for offset,k in EXPECTED[412]:
        # keyLower in scene_draw.h starts at local tick 183.
        windows = {66:(2,3,4,5),67:(7,8,9,10)}.get(k,(0,))
        times.append(event('action_'+str(k),k,start+183+offset,require=current,
                           windows=windows,duration=.08 if k in (66,67) else .19))
    if current:
        assert abs(times[-1]-times[-2]-24)<6
        assert all(abs(t-start-183-offset)<8 for t,(offset,_) in zip(times,EXPECTED[412]))
    # The next actor's choice varies with the session. Report a second pair
    # only when both independent matches and their relative interval agree.
    score,when = match(pcm,sample(123),act+810,ratio,.19,370)
    second,two = match(pcm,sample(124),when+14,ratio,.19,10)
    if min(score,second)>.35 and 5<two-when<23:
        result['subsequent_pair'] = dict(seconds=[round(when/60,4),round(two/60,4)],
                                         scores=[round(score,4),round(second,4)])
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-only',action='store_true')
    parser.add_argument('--compare-r22',action='store_true')
    args = parser.parse_args()
    report = dict(source=source_check())
    print('Four single-player tracks, 15 original keys and matching bank payloads OK')
    if args.source_only:
        return
    sample = samples_from_bank((ROOT/'build/BuckshotRoulette.3dsx').read_bytes())
    report['current'] = capture(ROOT,sample)
    if args.compare_r22:
        report['R22'] = capture(ROOT/'test/fixtures/r22',sample)
    for key in ('current','R22'):
        if key in report:
            print(key,{k:v['score'] for k,v in report[key]['events'].items()})
    (ROOT/'build/action_sound.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf8')


if __name__=='__main__':
    main()
