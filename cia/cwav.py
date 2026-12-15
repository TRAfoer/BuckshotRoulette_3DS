"""Encode the R24 HOME banner and verify its original stereo PCM independently.

Run python -B cia/cwav.py after cia/audio.py. Needs GCC and NumPy.
To cross-check the existing file without rebuilding it, use --verify-vgmstream
with https://github.com/vgmstream/vgmstream/releases/download/r2168/vgmstream-win64.zip
saved under the shared SDK's cia-tools/audio/ as vgmstream-win64.zip (optional, Windows x64).
Container reference: https://www.3dbrew.org/wiki/BCWAV
Audio constraints: https://3dbrew.org/wiki/CBMD
cia-tools/audio/grok.c is the unchanged MIT encoder by Jack Andersen, obtained
from https://github.com/PabloMK7/cwavtool/tree/main/source/3ds/dspadpcm .
The license is in cia-tools/audio/LICENSE. No third-party decoder is required.
"""
from ctypes import CDLL, POINTER, byref, c_int, c_short, c_ubyte, memmove
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile
import argparse
import json
import os
import struct
import sys
import subprocess
import wave

ROOT = Path(__file__).resolve().parent
OUT = ROOT/'out'
WORK = ROOT/'work/audio'
sys.path.insert(0, str(ROOT.parent))
from workspace_paths import CIA_TOOLS
TOOLS = CIA_TOOLS/'audio'
WORK.mkdir(parents=True,exist_ok=True)
os.environ['TMP'] = os.environ['TEMP'] = os.environ['TMPDIR'] = str(WORK)

import numpy as np

ENCODER_SHA = '64dfe4e8616868ee7e6fc77362cef06e608e11b19b529ef7960a3ea3a26fac76'


def dsp_encoder():
    src = TOOLS/'grok.c'
    assert sha256(src.read_bytes().replace(b'\r\n',b'\n')).hexdigest()==ENCODER_SHA
    dll = WORK/('grok.dll' if os.name=='nt' else 'grok.so')
    subprocess.run(['gcc','-std=gnu11','-O2','-shared','-fPIC','-static-libgcc','-fwrapv',
                    str(src),'-o',str(dll),'-lm'],check=True,cwd=WORK,
                   creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    lib = CDLL(str(dll))
    lib.DSPCorrelateCoefs.argtypes = [POINTER(c_short),c_int,POINTER(c_short)]
    lib.DSPEncodeFrame.argtypes = [POINTER(c_short),c_int,POINTER(c_ubyte),POINTER(c_short)]
    lib.DSPCorrelateCoefs.restype = lib.DSPEncodeFrame.restype = None
    return lib


def encode_channel(lib, samples):
    # The DSP packet contains 14 samples. Only pad the stored packet, not
    # the INFO frame count, so the last eight zero samples are never played.
    padded = np.pad(samples,(0,-len(samples)%14)).astype(np.int16)
    coefs = (c_short*16)()
    lib.DSPCorrelateCoefs(padded.ctypes.data_as(POINTER(c_short)),len(padded),coefs)
    history = (c_short*16)()
    packet = (c_ubyte*8)()
    encoded = bytearray()
    reference = bytearray()
    for start in range(0,len(padded),14):
        memmove(byref(history,4),padded.ctypes.data+2*start,28)
        lib.DSPEncodeFrame(history,14,packet,coefs)
        reference.extend(bytes(history)[4:])
        history[0],history[1] = history[14],history[15]
        encoded.extend(packet)
    context = struct.pack('<BBhh',encoded[0],0,0,0)
    metadata = struct.pack('<16h',*coefs)+context*2+b'\0\0'
    return encoded,metadata,np.frombuffer(reference,np.int16)[:len(samples)]


def build(pcm,rate):
    lib = dsp_encoder()
    encoded = [encode_channel(lib,ch) for ch in pcm.T]
    # Two planar streams. Each data pointer and block starts on a 32-byte boundary.
    info = bytearray(0xc0)
    payload = bytearray(0x20)
    struct.pack_into('<4sIBBHIIIII',info,0,b'INFO',len(info),2,0,0,rate,0,len(pcm),0,2)
    for i,(stream,params,_) in enumerate(encoded):
        entry = 0x30+20*i
        dsp = 0x58+46*i
        struct.pack_into('<HHI',info,0x20+8*i,0x7100,0,entry-0x1c)
        struct.pack_into('<HHIHHII',info,entry,0x1f00,0,len(payload)-8,0x300,0,dsp-entry,0)
        info[dsp:dsp+46] = params
        payload.extend(stream)
        payload.extend(bytes(-len(payload)%32))
    struct.pack_into('<4sI',payload,0,b'DATA',len(payload))
    header = bytearray(0x40)
    total = len(header)+len(info)+len(payload)
    struct.pack_into('<4sHHIIHH',header,0,b'CWAV',0xfeff,0x40,0x02010000,total,2,0)
    struct.pack_into('<HHII',header,20,0x7000,0,len(header),len(info))
    struct.pack_into('<HHII',header,32,0x7001,0,len(header)+len(info),len(payload))
    return bytes(header+info+payload),np.column_stack([e[2] for e in encoded])


def decode(raw):
    """Resolve all BCWAV references and implement DSP ADPCM from the bytes alone."""
    def unpack(fmt,pos):
        return struct.unpack_from('<'+fmt,raw,pos)

    def ref(pos,tag,base):
        code,pad,delta = unpack('HHI',pos)
        assert code==tag and pad==0 and base+delta<len(raw)
        return base+delta

    assert unpack('4sHHIIHH',0)==(b'CWAV',0xfeff,64,0x02010000,len(raw),2,0)
    assert not any(raw[44:64])
    info = ref(20,0x7000,0)
    data = ref(32,0x7001,0)
    assert info==64 and data%32==0 and len(raw)%32==0
    for pos,end,size,name in [(info,data,28,b'INFO'),(data,len(raw),40,b'DATA')]:
        assert unpack('4sI',pos)==(name,end-pos) and unpack('I',size)[0]==end-pos
    codec,loop,pad,rate,start,frames,reserved,channels = unpack('BBHIIIII',info+8)
    assert (codec,loop,pad,rate,start,reserved,channels)==(2,0,0,32000,0,0,2)
    assert 0<frames<=rate*3
    table = info+28
    size = 8*((frames+13)//14)
    streams = []
    cursor = data+8
    entries = table+4+8*channels
    parameters = entries+20*channels
    assert parameters+46*channels<=data and not any(raw[parameters+46*channels:data])
    for ch in range(channels):
        channel = ref(table+4+ch*8,0x7100,table)
        src = ref(channel,0x1f00,data+8)
        dsp = ref(channel+8,0x0300,channel)
        assert channel==entries+20*ch and dsp==parameters+46*ch
        assert unpack('I',channel+16)==(0,)
        assert cursor<=src and src%32==0 and src+size<=len(raw)
        assert not any(raw[cursor:src])
        cursor = src+size
        pairs = unpack('16h',dsp)
        pred,pad,last,older = unpack('BBhh',dsp+32)
        assert (pred,pad,last,older)==(raw[src],0,0,0)
        assert unpack('BBhhH',dsp+38)==(pred,0,0,0,0)
        decoded = []
        for p in range(src,cursor,8):
            index,exponent = divmod(raw[p],16)
            assert index<8 and exponent<=12
            a,b = pairs[index*2:index*2+2]
            for byte in raw[p+1:p+8]:
                for code in (byte>>4,byte&15):
                    residual = (code if code<8 else code-16)*(1<<exponent)
                    sample = residual+((last*a+older*b+1024)>>11)
                    older,last = last,max(-32768,min(32767,sample))
                    decoded.append(last)
        streams.append(decoded[:frames])
    assert not any(raw[cursor:])
    return rate,np.array(streams,dtype=np.int16).T


def compare(source,decoded,rate):
    assert source.shape==decoded.shape==(86400,2)
    x,y = source.astype(float),decoded.astype(float)
    error = y-x
    snr = 10*np.log10((x*x).sum(axis=0)/(error*error).sum(axis=0))
    corr = np.corrcoef(x.T,y.T)[:2,2:]
    # Cross-check the onset against the original transient at the flash.
    lags = []
    for i in range(2):
        ref = x[50880:53120,i]
        response = np.correlate(y[50560:53440,i],ref,'valid')
        lags.append(int(response.argmax())-320)
    assert lags==[0,0] and snr.min()>21 and corr.diagonal().min()>.996
    assert np.max(abs(y))<32767 and np.max(abs(y[-32:]))<10
    peak = int(np.argmax(abs(y).max(axis=1)))/rate
    return dict(channels=2,sample_rate=rate,frames=len(y),duration_s=len(y)/rate,loop=False,
                snr_db=snr.round(3).tolist(),corr=corr.diagonal().round(7).tolist(),
                flash_lag_samples=lags,decoded_peak_s=peak,peak_abs=int(np.max(abs(y))),
                max_abs_error=np.max(abs(error),axis=0).astype(int).tolist(),
                rms_error=np.sqrt(np.mean(error*error,axis=0)).round(2).tolist())


def external_check(restored):
    archive = TOOLS/'vgmstream-win64.zip'
    digest = sha256(archive.read_bytes()).hexdigest()
    if digest!='692d45070852a35c1fa42726aa3c9de528e44eec925d37d99b1074256b99a229':
        raise ValueError('Unexpected vgmstream r2168 archive')
    folder = WORK/'vgmstream'
    with ZipFile(archive) as z:
        z.extractall(folder)
    cli = folder/'vgmstream-cli.exe'
    wav = WORK/'independent.wav'
    subprocess.run([str(cli),'-o',str(wav),str(OUT/'banner.bcwav')],check=True,cwd=WORK,
                   creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    with wave.open(str(wav),'rb') as f:
        assert f.getparams()[:5]==(2,2,32000,len(restored),'NONE')
        assert f.readframes(len(restored))==restored.astype('<i2').tobytes()
    return dict(release='r2168',archive_sha256=digest,matching_sample_values=restored.size)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify-vgmstream',action='store_true')
    args = parser.parse_args()
    original = OUT/'banner.wav'
    manifest = json.loads((OUT/'audio.json').read_text(encoding='utf8'))
    source_hash = sha256(original.read_bytes()).hexdigest()
    assert source_hash==manifest['wav_sha256']
    with wave.open(str(original),'rb') as f:
        assert f.getparams()[:5]==(2,2,32000,86400,'NONE')
        pcm = np.frombuffer(f.readframes(f.getnframes()),'<i2').reshape(-1,2)
    if args.verify_vgmstream:
        staged = OUT/'banner.bcwav'
        raw = staged.read_bytes()
    else:
        raw,reference = build(pcm,32000)
        staged = WORK/'banner.bcwav'
        staged.write_bytes(raw)
    assert len(raw)<=100000
    rate,restored = decode(staged.read_bytes())
    result = compare(pcm,restored,rate)
    result.update(wav_sha256=source_hash,encoder_sha256=ENCODER_SHA,
                  encoding='DSP ADPCM',bytes=len(raw),bcwav_sha256=sha256(raw).hexdigest(),
                  decoder='independent Python reference walk and DSP ADPCM',
                  pcm_sha256=sha256(restored.astype('<i2').tobytes()).hexdigest())
    if args.verify_vgmstream:
        result['vgmstream'] = external_check(restored)
    else:
        assert np.array_equal(reference,restored), 'DSP decode differs from encoder reconstruction'
        staged.replace(OUT/'banner.bcwav')
    report = json.dumps(result,indent=2)
    (WORK/'cwav.json').write_text(report+'\n',encoding='utf8')
    print(report)


if __name__=='__main__':
    main()
