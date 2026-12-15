"""Match actual LCD output and guest time for the six-part emulator recording."""
import hashlib, json
from pathlib import Path
from PIL import Image
import numpy as np

B=Path(__file__).resolve().parents[1]/'build'
run=json.loads((B/'screens/revival.json').read_bytes())
def shot(t):
    file=B/f'screens/revival_{t}.png'
    with Image.open(file) as im:
        assert hashlib.sha256(im.tobytes()).hexdigest()==run['screens'][str(t)]
        return np.asarray(im.convert('RGB'))
def near(t):
    return int(4*round(t/4))
rows=np.asarray(run['revival'])
def part(k):return rows[rows[:,1]==k]
def tick(k,t):
    data=part(k)
    return int(data[data[:,3]>=t][0,0])
report=dict(app=run['sha256'],movie=run['video_sha256'],recoveries=[])
assert len(set(rows[:,1]))==6
for k in (1,2,3):
    hit=int(part(k)[0,4]);black=tick(k,hit+(0 if k==3 else 5))
    restore=tick(k,hit+(75 if k==3 else 80))
    pull=tick(k,hit+(111 if k==3 else 116))
    assert abs(restore-black-75)<5 and abs(pull-restore-36)<5
    assert part(k)[part(k)[:,5]>=0][0,0]==restore
    assert abs(int(part(k)[part(k)[:,5]>0][0,0])-pull)<=4
    check=list(range(near(black+8),near(restore-4),4))
    assert len(check)>=14 and all(not shot(t)[:240].any() for t in check)
    # A recoverable hit blocks only the player's eyes. The live table
    # survives the flash, with no controls or revival props composited on it.
    assert all(shot(t)[240:,40:360].mean()>18 for t in check)
    assert all(shot(t)[240:,40:360].mean()>18 for t in range(near(restore),near(pull+20),4))
    before=shot(near(restore+22))
    after=shot(near(pull+20))
    assert before[:240].mean()>110 and 28<before[240:].mean()<98
    # Both paddles occupy the outer edges then retract before the pan.
    changes=[]
    for x in (0,300):
        changed=np.abs(before[165:240,x:x+100].astype(float)-after[165:240,x:x+100]).mean()
        assert changed>15,(k,x,changed)
        changes.append(round(float(changed),2))
    report['recoveries'].append(dict(part=k,black=black,return_frame=restore,pull=pull,
                                     black_samples=len(check),edge_changes=changes))
close=[shot(near(tick(2,t))) for t in range(74,163,4)]
assert len(close)==23
reference=shot(near(tick(5,156)))[240:]
assert all(np.array_equal(frame[240:],reference) for frame in close)
x=np.where(close[-1][220:240,145:255,:].max(axis=2)<10)[1]
assert x.size>300 and abs(145+float(x.mean())-200)<5
report['lower_table_matches']=len(close)
report['centre_x']=round(145+float(x.mean()),2)
# Original warning appears after the health counter settles, before the pan back.
warning=shot(near(tick(2,450)))
assert (warning[188:220,88:312]==0).all(axis=2).mean()>.85
assert (warning[192:210,120:275]>200).all(axis=2).sum()>35
report['health_warning']=True
a,b=part(5)[-1],part(6)[0]
assert 126<=a[3]-a[4]<=134 and 54<=b[3]<=63 and 0<=b[0]-a[0]<=10
assert not np.any(rows[rows[:,1]>=4,5]>=0)
report['continuation_lcd_frames']=int(b[0]-a[0])
(B/'revival_lcd.json').write_text(json.dumps(report,indent=2)+'\n')
print(report)
