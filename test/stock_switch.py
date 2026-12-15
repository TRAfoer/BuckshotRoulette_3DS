"""Compare production LCD captures at the round lamp, case and first deal."""
import hashlib, json, subprocess
from pathlib import Path
import numpy as np
from PIL import Image
import balance

B = Path(__file__).resolve().parents[1]/'build'
S = B/'screens'
def sha(data):
    return hashlib.sha256(data).hexdigest()

def read(path):
    return json.loads(path.read_bytes())

def lcd(mode, tick):
    with Image.open(S/f'{mode}_{tick}.png') as im:
        assert sha(im.tobytes()) == runs[mode]['screens'][str(tick)]
        return np.asarray(im)

def frame(mode, dt):
    tick = runs[mode]['bank_frames'][4]+dt
    return lcd(mode,tick+tick%2)

def slots(mode, dt):
    # Keep the center free for the moving case and the narrow front lid.
    im = frame(mode,dt)
    return np.hstack([im[300:396,x:x+69] for x in (85,242)])

balance.rom = sha((B/'BuckshotRoulette.3dsx').read_bytes())
runs = {mode:read(S/f'{mode}.json') for mode in ('normal','double')}
report = dict(app=balance.rom, **balance.slide_and_play())
for mode,run in runs.items():
    assert run['sha256']==balance.rom and run['from_sd'] and not run['memory_errors']
    assert run['process_exit'] and run['options']['citra_is_new_3ds']=='Old 3DS'
    assert run['video_sha256']==sha((B/run['video']).read_bytes())

# The instant of the first pan used to show a prepared inventory in
# Double or Nothing. The table and center strip should match classic.
# The bank notification can precede LCD presentation by one game frame.
# Align on the first changed LCD, checking the held frame as well.
previous = frame('normal',-2)[5:240]
assert np.array_equal(previous, frame('double',-2)[5:240])
def first_pan(mode):
    for dt in (0,2):
        current = frame(mode,dt)[5:240]
        if not np.array_equal(current,previous):
            return dt,current
    raise AssertionError(f'{mode} pan missing')
normal, plain = first_pan('normal')
double, endless = first_pan('double')
assert np.array_equal(plain,endless)
report['first_pan_delay'] = dict(normal=normal, double=double)
for mode in runs:
    assert not frame(mode,0)[240:].any()
    assert not frame(mode,212)[240:].any()
    assert np.array_equal(slots(mode,252),slots('normal',252))
base=slots('normal',252)
assert base.mean()>30
for t in range(2150,3201,25):
    image=lcd('normal',t)
    assert np.array_equal(base,np.hstack([image[300:396,x:x+69] for x in (85,242)])),t
assert np.array_equal(slots('double',302),base)
well=slots('double',334)
grid=slots('double',384)
assert well.mean()<.25*base.mean()
assert np.count_nonzero((base!=grid).any(2))>3000
assert (grid.max(2)>150).sum()>(base.max(2)>150).sum()+200
report.update(plain_samples=43,normal_brightness=float(base.mean()),open_brightness=float(well.mean()),
              changed_grid_pixels=int((base!=grid).any(2).sum()))

# Trim directly from the packaged 3DSX capture, retaining original sound.
report['clips']={}
for mode,run in runs.items():
    path=B/f'R35_{mode}.mp4'
    start=(run['bank_frames'][4]-90)/60
    subprocess.run(['ffmpeg','-nostdin','-loglevel','error','-y','-ss',str(start),'-i',str(B/run['video']),
        '-t','23','-c:v','libx264','-crf','14','-preset','fast','-c:a','aac','-b:a','160k',
        '-movflags','+faststart',str(path)],check=True)
    meta=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_entries',
        'stream=codec_type,width,height,duration','-of','json',str(path)]))
    assert {k['codec_type'] for k in meta['streams']}=={'video','audio'}
    assert all(abs(float(k['duration'])-23)<.15 for k in meta['streams'])
    report['clips'][mode]=dict(source=run['video_sha256'],start=start,sha256=sha(path.read_bytes()))
(B/'R35_stock.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf8')
print('Plain first round, live LCD slide, delayed grid and two SD clips OK')
