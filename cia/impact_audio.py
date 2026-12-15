"""Alternate HOME audio, isolated from the packaged R24 files.

Run python -B cia/impact_audio.py from the experiment. Requires NumPy, SciPy,
FFmpeg and the existing project scene readers. All five sources are original
Vorbis packets. No extra sound or room recording is mixed in.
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
OUT = HERE/'work/impact_audio'
TEMP = OUT/'interior'
TEMP.mkdir(parents=True,exist_ok=True)
os.environ['TEMP'] = os.environ['TMP'] = os.environ['TMPDIR'] = str(TEMP)
sys.dont_write_bytecode = True
sys.path.insert(0,str(HERE.parent))

import numpy as np
from scipy.signal import butter, lfilter, sosfilt
from source_data import RAW, scn, path, check_revival_timing
from export_original_audio import reconstruct_source

RATE = 32000
LENGTH = 86400
FLASH = 51200
GAP = 3200


def digest(p):
    return sha256(p.read_bytes()).hexdigest()


def ffmpeg(args, data):
    raw = subprocess.check_output(['ffmpeg','-nostdin','-v','error',*args,'-f','f32le','pipe:1'],
                                  input=data,cwd=TEMP,
                                  creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    return np.frombuffer(raw,'<f4').reshape(-1,2).astype(float)


def original(scene, name):
    stream = 'res://audio/'+name+'.ogg'
    ref = next(i for i,x in enumerate(scene.ext) if x['path']==stream)
    remap = (RAW/'audio'/(name+'.ogg.import')).read_text(encoding='utf8')
    resource = re.search(r'path="res://(\.godot/imported/[^"]+\.oggvorbisstr)"',remap)[1]
    item = dict(stream=stream,resource=resource,file_sha256=digest(RAW/resource),
                codec='vorbis',main_ext_resource=ref)
    ogg = reconstruct_source(item)
    start = ogg.index(b'\x01vorbis')
    item['channels'] = ogg[start+11]
    item['source_hz'] = int.from_bytes(ogg[start+12:start+16],'little')
    assert item['channels']==2 and item['source_hz'] in (44100,48000)
    return ffmpeg(['-i','pipe:0','-ar',str(RATE),'-ac','2'],ogg),item


def rms(x):
    return float(np.sqrt(np.mean(x*x)))


def level(x):
    return round(float(20*np.log10(rms(x))),3)


def fade(t, at, length):
    return .5-.5*np.cos(np.pi*np.clip((t-at)/length,0,1))


def envelope(n, attack, release):
    t = np.arange(n)/RATE
    return fade(t,0,attack)*(1-fade(t,n/RATE-release,release))


def band(x, lo, hi):
    return sosfilt(butter(2,[lo,hi],'bandpass',fs=RATE,output='sos'),x,axis=0)


def true_peak(x):
    y = ffmpeg(['-f','f32le','-ar',str(RATE),'-ac','2','-i','pipe:0','-ar',str(RATE*4)],
               x.astype('<f4').tobytes())
    return float(np.max(abs(y)))


def room(x):
    # Short, different early returns on each side, followed by all-pass
    # diffusion. Only the impact feeds this network. No echo of the pulse.
    p = band(x.mean(axis=1),165,3000)
    wet = np.zeros_like(x)
    for ch,taps in enumerate(((17,37,53,89,139,181),(22,32,63,101,121,173))):
        tail = np.zeros(len(x))
        for ms in taps:
            d = ms*32
            tail[d:] += p[:-d]*np.exp(-ms/90)
        for d in ((127,199,281,397) if ch==0 else (137,193,263,383)):
            a = np.zeros(d+1)
            a[0],a[-1] = 1,-.54
            tail = lfilter(a[::-1].copy(),a,tail)
        wet[:,ch] = tail
    return wet*(.19*rms(p[:3200])/rms(wet[:4800]))


def check(x):
    mono = x.mean(axis=1)
    hit = mono[FLASH:FLASH+3200]
    return dict(stereo_rms_dbfs=level(x),mono_rms_dbfs=level(mono),
                first_100ms_mono_dbfs=level(hit),bass_50_190_dbfs=level(band(hit,50,190)),
                body_160_550_dbfs=level(band(hit,160,550)),
                speaker_proxy_280_6000_dbfs=level(band(hit,280,6000)))


def render():
    scene = scn('main')
    death = RAW/'scripts/DeathManager.gd'
    check_revival_timing(death)
    stems = {}
    mix = np.zeros((LENGTH,2))
    for role,name,start,n,attack,release,gain in (
        ('startup','defib bootup',0,30240,.014,.280,-.8),
        ('charge','defib discharge',24000,62400,.009,.180,0.),
        ('heartbeat','heartbeat effect2',FLASH,35200,.020,.215,-4.)):
        source,meta = original(scene,name)
        x = sosfilt(butter(2,65,'highpass',fs=RATE,output='sos'),source[:n],axis=0)
        assert len(x)==n
        t = np.arange(n)/RATE
        shape = envelope(n,attack,release)
        meta.update(start_s=start/RATE,end_s=(start+n)/RATE,highpass_hz=65,gain_db=gain,
                    fade_in_s=attack,fade_out_s=release)
        if role=='charge':
            assert start+round(.85*RATE)==FLASH
            gain = (5+3.7*fade(t,.370,.378))*(1-fade(t,.830,.020))
            shape *= 1-fade(t,.725,.025)+fade(t,.850,.002)
            meta.update(rise_db=[5,8.7],silent_window_s=[1.50,1.60])
            discharge_peak = (start+int(abs(x).max(axis=1).argmax()))/RATE
        layer = x*(shape*10**(gain/20))[:,None]
        if role=='heartbeat':
            heartbeat = layer
        mix[start:start+n] += layer
        stems[role] = meta
    dry = mix.copy()
    impact = mix[FLASH:]
    # Center the low end so the door's upper body also survives mono playback.
    for role,name,pos,n,lo,hi,target,speed in (
        ('deck','main compartment clear',.563,10880,48,225,-18,.92),
        ('door','kick door enter lobby',1.480,11040,120,1200,-20,.88)):
        src,meta = original(scene,name)
        x = np.interp(RATE*pos+np.arange(n)*speed,np.arange(len(src)),src.mean(axis=1))
        x = band(x,lo,hi)*envelope(n,.004,n/RATE*.6)
        impact[:n] += (x*10**(target/20)/rms(x[:3200]))[:,None]
        meta.update(start_s=FLASH/RATE,end_s=(FLASH+n)/RATE,source_start_s=pos,
                    speed=speed,band_hz=[lo,hi],dry_rms_100ms_dbfs=target)
        stems[role] = meta
    wet = room(impact-heartbeat)*envelope(len(impact),.001,.35)[:,None]
    impact += wet
    gain = 10**(-2.2/20)/true_peak(mix)
    quantized = np.rint(mix*gain*32768)
    assert np.isfinite(quantized).all() and np.max(abs(quantized))<32767
    pcm = quantized.astype('<i2')
    assert not np.any(pcm[FLASH-GAP:FLASH]) and not np.any(pcm[[0,-1]])
    y = pcm.astype(float)/32768
    peak = int(abs(y).max(axis=1).argmax())/RATE
    peak_db = round(float(20*np.log10(true_peak(y))),3)
    before = check(dry*10**(-2/20)/true_peak(dry))
    after = check(y)
    delta = {k:round(after[k]-before[k],3) for k in after}
    assert -2.3<peak_db<-2.1 and 1.60<=peak<1.63 and level(y[-320:])<-70
    assert delta['bass_50_190_dbfs']>2 and delta['speaker_proxy_280_6000_dbfs']>2
    assert after['mono_rms_dbfs']>after['stereo_rms_dbfs']-2
    output = TEMP/'banner.wav'
    with wave.open(str(output),'wb') as f:
        f.setparams((2,2,RATE,LENGTH,'NONE','not compressed'))
        f.writeframes(pcm.tobytes())
    with wave.open(str(output),'rb') as f:
        assert f.getparams()[:5]==(2,2,RATE,LENGTH,'NONE') and f.readframes(LENGTH)==pcm.tobytes()
    meta = dict(scene_sha256=digest(path('main')),script_sha256={death.name:digest(death)},
                format='PCM_S16LE',channels=2,sample_rate_hz=RATE,frames=LENGTH,duration_s=LENGTH/RATE,
                charge_track_s=.750,revival_flash_s=FLASH/RATE,revival_flash_frame_30fps=48,
                silence_frames=GAP,discharge_peak_s=discharge_peak,peak_s=peak,peak_4x_dbfs=peak_db,
                master_db=round(float(20*np.log10(gain)),3),rms_dbfs=level(y),
                mono_rms_dbfs=level(y.mean(axis=1)),stereo_correlation=round(float(np.corrcoef(y.T)[0,1]),4),
                stems=stems,reflections=dict(band_hz=[165,3000],first_ms=17,
                    late_to_early_db=round(level(wet[14400:20800])-level(wet[:6400]),3)),
                compare=dict(reference='Three original stems at -2 dB 4x peak, before impact layers',
                             dry=before,final=after,delta_db=delta),
                wav_sha256=digest(output),bytes=output.stat().st_size)
    info = TEMP/'audio.json'
    info.write_text(json.dumps(meta,indent=2)+'\n',encoding='utf8')
    output.replace(OUT/output.name)
    info.replace(OUT/info.name)
    print(meta['wav_sha256'],peak,peak_db,delta)


if __name__=='__main__':
    render()
