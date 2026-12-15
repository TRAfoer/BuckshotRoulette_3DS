"""Build the 2.7 s R24 HOME Menu sound from the supplied Godot Vorbis streams.

Run python -B cia/audio.py. Requires NumPy, FFmpeg and the local scene reader.
No game audio bank, runtime files or intermediate decoded audio are changed.
"""
from hashlib import sha256
from pathlib import Path
import json
import os
import re
import subprocess
import sys
import wave

HERE = Path(__file__).resolve().parent
WORK = HERE/'work/audio'
OUT = HERE/'out'
WORK.mkdir(parents=True,exist_ok=True)
os.environ['TMP'] = os.environ['TEMP'] = os.environ['TMPDIR'] = str(WORK)
sys.dont_write_bytecode = True
sys.path.insert(0,str(HERE.parent))

import numpy as np
from source_data import RAW, scn, path, check_revival_timing
from export_original_audio import reconstruct_source

RATE = 32000
DURATION = 2.700
CHARGE = .750
FLASH = 1.600
DELAY = .850
FRAMES = round(RATE*DURATION)
# The startup is a HOME edit. DeathManager plays the latter two clips 850 ms apart.
STEMS = [
    ('startup','defib cutter','speaker_bootup','defib bootup.ogg',0.,.945,.014,.280,-.8),
    ('charge','death manager','speaker_playerDefib','defib discharge.ogg',CHARGE,2.700,.009,.180,0.),
    ('heartbeat','death manager','speaker_heartbeat','heartbeat effect2.ogg',FLASH,2.700,.020,.215,-4.),
]


def digest(file):
    return sha256(file.read_bytes()).hexdigest()


def ffmpeg(args, payload):
    return subprocess.check_output(['ffmpeg','-nostdin','-v','error',*args,'-f','f32le','pipe:1'],
        input=payload,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))


def source(scene, nodes, manager, speaker, name):
    binding = nodes['standalone managers/'+manager][speaker]['NodePath']
    node = binding.removeprefix('../../')
    stream = scene.ext[nodes[node]['stream']['ExtResource']]['path']
    assert stream=='res://audio/'+name, (node,stream)
    remap = (RAW/'audio'/(name+'.import')).read_text(encoding='utf8')
    resource = re.search(r'path="res://(\.godot/imported/[^"]+\.oggvorbisstr)"',remap)[1]
    item = dict(resource=resource,file_sha256=digest(RAW/resource),codec='vorbis')
    # Restore unchanged Vorbis packets. Never feed the reduced game ADPCM to the banner.
    ogg = reconstruct_source(item)
    header = ogg.index(b'\x01vorbis')
    channels = ogg[header+11]
    rate = int.from_bytes(ogg[header+12:header+16],'little')
    assert (channels,rate)==(2,44100)
    raw = ffmpeg(['-i','pipe:0','-af',f'highpass=f=65:p=2,aresample={RATE}:dither_method=none',
                  '-ac','2','-ar',str(RATE)],ogg)
    x = np.frombuffer(raw,'<f4').reshape(-1,2).astype(float)
    item.update(stream=stream,manager=manager,speaker=speaker,node=node,channels=channels,
                source_hz=rate,decoded_frames_32k=len(x))
    return x,item


def fade(t, start, seconds):
    return (.5-.5*np.cos(np.pi*np.clip((t-start)/seconds,0,1)))[:,None]


def db(x):
    return 20*np.log10(x)


def rms(x):
    return round(float(db(np.sqrt(np.mean(x*x)))),3)


def peak4(x):
    raw = ffmpeg(['-f','f32le','-ar',str(RATE),'-ac','2','-i','pipe:0','-ar',str(RATE*4)],
                 x.astype('<f4').tobytes())
    return float(np.max(np.abs(np.frombuffer(raw,'<f4'))))


def render():
    scene = scn('main')
    nodes = {n['path']:n['props'] for n in scene.nodes()}
    death = RAW/'scripts/DeathManager.gd'
    cutter = RAW/'scripts/DefibCutter.gd'
    check_revival_timing(death)
    assert 'speaker_bootup.play()' in cutter.read_text(encoding='utf8')
    assert round((FLASH-CHARGE)*RATE)==round(DELAY*RATE)
    info = dict(scene_sha256=digest(path('main')),script_sha256={f.name:digest(f) for f in (death,cutter)},
                format='PCM_S16LE',channels=2,sample_rate_hz=RATE,frames=FRAMES,duration_s=DURATION,
                charge_track_s=CHARGE,revival_flash_s=FLASH,revival_flash_frame_30fps=48,
                highpass_hz=65,stems={},
                edit='Original console startup before the two revival clips. Tail shortened for HOME. '
                     'Stereo retained without time stretching. Flash timing is relative to WAV onset.')
    mix = np.zeros((FRAMES,2))
    for role,manager,speaker,name,start,end,attack,release,gain in STEMS:
        x,meta = source(scene,nodes,manager,speaker,name)
        first,last = round(start*RATE),round(end*RATE)
        x = x[:last-first]
        assert len(x)==last-first and np.isfinite(x).all()
        t = np.arange(len(x))/RATE
        envelope = fade(t,0,attack)*(1-fade(t,end-start-release,release))
        meta.update(start_s=start,end_s=end,fade_in_s=attack,fade_out_s=release,gain_db=gain)
        if role=='charge':
            # Bring up the quieter rising tone. Restore unity before the original crack.
            gain = (5+3.7*fade(t,.370,.378))*(1-fade(t,.830,.020))
            meta['gain_db_curve_from_stem_start'] = [[0,5],[.370,5],[.748,8.7],[.830,8.7],[.850,0]]
            info['discharge_peak_s'] = start+int(np.argmax(np.max(np.abs(x),axis=1)))/RATE
        mix[first:last] += x*envelope*10**(gain/20)
        info['stems'][role] = meta
    # Linked gain preserves stereo width. Leave 2 dB of headroom including intersample peaks.
    master = 10**(-2/20)/peak4(mix)
    quantized = np.rint(mix*master*32768)
    assert np.max(np.abs(quantized))<32767
    pcm = quantized.astype('<i2')
    wav = WORK/'banner.wav'
    with wave.open(str(wav),'wb') as w:
        w.setparams((2,2,RATE,FRAMES,'NONE','not compressed'))
        w.writeframes(pcm.tobytes())
    with wave.open(str(wav),'rb') as w:
        assert w.getparams()[:5]==(2,2,RATE,FRAMES,'NONE')
        assert w.readframes(FRAMES)==pcm.tobytes()
    y = pcm.astype(float)/32768
    peak_s = int(np.argmax(np.max(np.abs(y),axis=1)))/RATE
    peak_db = float(db(peak4(y)))
    mono = y.mean(axis=1)
    assert -2.1<peak_db<-1.9 and FLASH<=peak_s<FLASH+.030
    assert not np.any(pcm[[0,-1]]) and not np.array_equal(pcm[:,0],pcm[:,1])
    assert rms(mono)>rms(y)-3 and rms(y[-320:])<-65
    info.update(wav_sha256=digest(wav),bytes=wav.stat().st_size,master_db=round(float(db(master)),3),
                peak_s=peak_s,peak_4x_dbfs=round(peak_db,3),rms_dbfs=rms(y),mono_rms_dbfs=rms(mono),
                stereo_correlation=round(float(np.corrcoef(y.T)[0,1]),4))
    manifest = WORK/'audio.json'
    manifest.write_text(json.dumps(info,indent=2)+'\n',encoding='utf8')
    OUT.mkdir(exist_ok=True)
    for f in (wav,manifest):
        f.replace(OUT/f.name)
    print(f"{FRAMES} frames, stereo PCM16, {RATE} Hz, {peak_db:.2f} dBTP (4x), peak at {peak_s:.4f}s")
    print(info['wav_sha256'])


if __name__=='__main__':
    render()
