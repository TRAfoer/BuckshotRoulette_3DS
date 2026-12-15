"""Check the walking actor on both sides of the room cut, using real SD captures."""
from pathlib import Path
if __package__:from .fixture_paths import input_file
else:from fixture_paths import input_file
from hashlib import sha256
from PIL import Image
import json, numpy as np

P=Path(__file__).resolve().parents[1]
B=P/'build'
S=B/'screens'
def read(p):return json.loads(p.read_bytes())
# Native positions throughout the full 11.5 s loop project to x89..126,
# y86..126. Include neighbouring triangles along the shoulder seam.
MOTION=np.s_[82:131,83:131]

def check(modes):
    app=sha256((B/'BuckshotRoulette.3dsx').read_bytes()).hexdigest()
    data=read(B/'smoker.json')
    for file,digest in data['inputs'].items():
        assert sha256((input_file(P,file)).read_bytes()).hexdigest()==digest
    report=dict(app=app,animation=data['animation'],routes={})
    for mode in modes:
        run=read(S/f'{mode}.json')
        assert run['sha256']==app and run['from_sd'] and run['process_exit']
        assert [b[0] for b in run['banks'][:4]]==[3,0,1,2]
        def screen(t):
            with Image.open(S/f'{mode}_{t}.png') as im:
                rgb=im.convert('RGB')
                assert sha256(rgb.tobytes()).hexdigest()==run['screens'][str(t)]
                return np.asarray(rgb,dtype=np.int16)[:240]
        times=sorted(map(int,run['screens']))
        cut=run['bank_frames'][2]
        # Last 39 ticks of the exit clip hold the corridor camera in BANK_BATH.
        # Then the same view switches to BANK_APPROACH and waits for input.
        before=[t for t in times if cut-32<=t<=cut-4]
        after=[t for t in times if cut+14<=t<run['bank_frames'][3]-350]
        assert before and len(after)>=3,(mode,cut,before,after)
        arrived=mode in ('normal','club')
        route={}
        for label,sequence in [('bath',before),('hall',after)]:
            top=np.stack([screen(t) for t in sequence])
            torso=top[:,111:161,82:101]
            dark=(torso.max(3)<18).sum((1,2))
            # The body obscures the lit wall. The uncovered handrail remains
            # in this rectangle, so the empty view is never completely bright.
            if arrived:assert dark.min()>390,(mode,label,dark)
            else:assert dark.max()<330,(mode,label,dark)
            roi=top[:,MOTION[0],MOTION[1]]
            # A stationary surface in this patch can change by one grade
            # under the club light. Test stronger changes at the hand and head.
            motion=int(np.count_nonzero(np.ptp(roi,axis=0).max(2)>60))
            if label=='hall' and mode=='club':assert motion>20,(mode,motion)
            if not arrived:assert motion<8,(mode,label,motion)
            route[label]=dict(first=sequence[0],last=sequence[-1],samples=len(sequence),
                              torso_dark=[int(dark.min()),int(dark.max())],motion=motion)
        report['routes'][mode]=route
    (B/'smoker_lcd.json').write_text(json.dumps(report,indent=2)+'\n')
    print('Corridor actor',report['routes'])
    return report['routes']

if __name__=='__main__':
    import sys
    check(sys.argv[1:] or ['club','entrance','normal','double'])
