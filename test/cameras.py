"""Check compiled YXZ axes, all exported lenses and interrupted moves against Godot."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from lenses import *
a=np.fromfile(P/'build/camera.bin','<f4').reshape(-1,16)
def take(n):
 global a
 b,a=a[:n],a[n:]
 return b
s=take(len(sockets))
np.testing.assert_array_equal(s[:,:7],list(sockets.values()))
np.testing.assert_allclose(s[-2,7:],np.array(overhead['camera']['basis'])*np.repeat([1,1,-1],3),atol=1e-6)
report={}
def match(k,sl=slice(None)):
 d=json.loads((R/f'c01_p{k}.json').read_bytes())
 assert d['fps']==60
 records=d['camera_frames'][sl]
 b=take(len(records))
 np.testing.assert_array_equal(b[:,:7],sample(k)[sl])
 ref=np.array([r['basis'] for r in records])*np.repeat([1,1,-1],3)
 error=float(np.abs(b[:,7:]-ref).max())
 report[k]=dict(name=d['clip'],ticks=len(b),basisError=error)
 assert error<3e-6,(k,error)
for key in clips.values():match(key)
panerror=float(abs(take(37)[:,:7]-pan(sockets['HEALTH'],sockets['TRAY'])).max())
assert panerror<1e-5
match('14_a005',slice(None,-1))
match('14_a004')
np.testing.assert_array_equal(take(1)[0,:7],sample('14_a004')[-1])
match('14_a003')
match('14_a002')
# Read the chosen upper lens from the C state machine, not an inferred camera.
ds={}
for clip in ('delivery_idle','use_gun_pickup'):
 camfile=N/'nitrofs_independent_layers_release/clips'/clip/'camera.cam'
 source=np.fromfile(camfile,'<i4',offset=16).reshape(-1,13)
 compiled=take(len(source))
 basis=compiled[:,7:].reshape(-1,3,3)*np.array([1,1,-1])[None,:,None]
 ref=source[:,:9].reshape(-1,3,3).transpose(0,2,1)/4096
 error=float(np.max(np.abs(basis-ref)))
 translation=-np.einsum('ijk,ik->ij',basis,compiled[:,:3])
 offset=float(np.max(abs(translation-source[:,9:12]/4096)))
 assert error<.00015 and offset<.00018,(clip,error,offset)
 np.testing.assert_allclose(compiled[:,6],source[:,12]/65536)
 ds[clip]=dict(frames=len(source),basisError=error,translationError=offset)
print('DS camera comparison',ds)
assert not a.size
assert not np.ptp(sample('02_a002'),axis=0).any()
total=sum(s['ticks'] for s in report.values())
print(len(report),'native tracks,',total,'poses; max basis error',max(s['basisError'] for s in report.values()),'pan error',panerror)
(P/'build/cameras.json').write_text(json.dumps(dict(tracks=report,total=total,panError=panerror,slots=2*8,nds=ds),indent=2))
