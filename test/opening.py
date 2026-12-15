"""R35 full menu loop from the SD binary, before handing off to the bathroom."""
from pathlib import Path
import json,hashlib,struct
import numpy as np
from PIL import Image

P=Path(__file__).resolve().parents[1]
B=P/'build';S=B/'screens'
sha=lambda b:hashlib.sha256(b).hexdigest()
read=lambda p:json.loads(p.read_bytes())
run=read(S/'title28.json')
meta=read(P/'intermediate/r28title/title.json')
asset=(P/'romfs/title.bin').read_bytes()
old=(P/'work/r27-baseline/romfs/title.bin').read_bytes()
assert run['from_sd'] and run['process_exit'] and run['options']['citra_is_new_3ds']=='Old 3DS'
assert not run['memory_errors'] and run['audible']>0 and [k[0] for k in run['banks']]==[3,0]
assert run['sha256']==sha((B/'BuckshotRoulette.3dsx').read_bytes())
assert run['video_sha256']==sha((B/run['video']).read_bytes())
assert meta['sha256']==sha(asset) and asset!=old and len(asset)<=len(old)
def parse(blob):
    magic,tex,draws,n=struct.unpack_from('<4s3I',blob)
    assert magic==b'EXT5' and tex==draws==2
    assert n%3==0 and len(blob)==16+32772*2+12*2+n*16
    assert struct.unpack_from('<6I',blob,16+2*32772)==(0,0,n-6,1,1,6)
    return n//3
triangles,before=map(parse,(asset,old))
assert triangles<=before and asset[-96:]==old[-96:] and asset[32788:65560]==old[32788:65560]
def frame(t):
    with Image.open(S/f'title28_{t}.png') as im:
        assert sha(im.tobytes())==run['screens'][str(t)] and im.size==(400,480)
        return np.array(im)
first=frame(0)
logo=np.s_[37:135,136:264]
options=np.s_[315:448,151:249]
assert (first[logo].min(2)>180).sum()>2600
assert (first[options].min(2)>100).sum()>1350
changes=[];areas=[]
for t in range(0,1300,4):
    img=frame(t)
    for window in [logo,options]:
        assert np.array_equal(img[window],first[window]),(t,window,int((img[window]!=first[window]).any(2).sum()))
    area=[int((p.max(2)>0).sum()) for p in [img[:240,:136],img[:240,264:],img[240:,40:150],img[240:,250:360]]]
    assert min(area)>500,(t,area)
    if t:changes.append(int((last!=img).any(2).sum()))
    areas.append(area)
    last=img
assert min(changes)>300 and max(changes)<40000,(min(changes),max(changes))
assert run['frames']>=1500 and frame(1440)[:240].std()>10
report=dict(app=run['sha256'],asset=sha(asset),video=run['video_sha256'],
            triangles=triangles,previous_triangles=before,bytes=len(asset),previous_bytes=len(old),
            samples=len(areas),ticks=1300,period_ticks=81510482/65536,unchanged_text_both_screens=True,
            range_changed_pixels=[min(changes),max(changes)],minimum_per_side=np.min(areas,0).tolist(),
            model=meta)
(B/'R35_opening.json').write_text(json.dumps(report,indent=2)+'\n')
print('PASS full loop',triangles,before,len(areas),report['range_changed_pixels'])
