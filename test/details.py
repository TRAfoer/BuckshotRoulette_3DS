"""Verify R24 pause, options and tutorial persistence on the installed game's LCDs."""
from pathlib import Path
import hashlib, json, re, struct, zipfile
import numpy as np
from PIL import Image

P = Path(__file__).resolve().parents[1]
B, AZ = P/'build', P/'intermediate/az'
S = B/'screens'
def read(p): return json.loads(p.read_bytes())
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()

manifest = read(B/'manifest.json')
package = B/'BuckshotRoulette_R35_Old3DS_SD.zip'
app = B/'BuckshotRoulette.3dsx'
entry = '3ds/BuckshotRoulette/BuckshotRoulette.3dsx'
rom = sha(app)
assert rom == manifest[app.name]['sha256'] and sha(package) == manifest[package.name]['sha256']
with zipfile.ZipFile(package) as z:
    assert [name for name in z.namelist() if name.endswith(".3dsx")] == [entry] and hashlib.sha256(z.read(entry)).hexdigest() == rom

report = dict(sd=rom, package=manifest[package.name]['sha256'], captures={}, profiles={})
runs = {}
for mode in ('hold', 'touch', 'options', 'restore', 'upgrade', 'normal', 'reread'):
    sd = {'restore':'options', 'reread':'normal'}.get(mode, mode)
    run = runs[mode] = read(S/f'{mode}.json')
    faults = read(S/f'{mode}_faults.json')
    assert sha(AZ/sd/entry) == run['sha256'] == faults['app'] == rom, mode
    assert run['options']['citra_is_new_3ds'] == 'Old 3DS' and run['process_exit']
    assert run['frames'] >= max(map(int, run['inputs'])) and faults['exited']
    assert faults['errors'] == run['memory_errors'] == 0 and faults['log'] == sha(AZ/f'r24-{mode}.log')
    report['captures'][mode] = dict(sd=sd, trace=sha(S/f'{mode}.json'), log=faults['log'], images={})

def lcd(mode, tick):
    path = S/f'{mode}_{tick}.png'
    assert tick <= runs[mode]['frames']
    with Image.open(path) as image:
        assert image.size == (400,480)
        a = np.asarray(image.convert('RGB'))
    report['captures'][mode]['images'][tick] = sha(path)
    return a[:240], a[240:,40:360]

# Independently decode both virtual cards. The restore runs reuse their source
# card. A valid but stale first slot must not override the second slot.
def records(card):
    slots = {}
    for path in sorted((AZ/card/'Azahar/sdmc/3ds/BuckshotRoulette').glob('preferences-*.bin')):
        data = path.read_bytes()
        tag, generation, flags, checksum = struct.unpack('<4sIII', data)
        h = 2166136261
        for byte in data[:12]:
            h = ((h ^ byte)*16777619) & 0xffffffff
        assert tag == b'BRP1' and checksum == h and flags & ~0x7f1f == 0, path
        slots[path.name] = dict(generation=generation, volume=10*(flags & 15),
                                muted=bool(flags & 16), lessons=flags >> 8, sha256=sha(path))
    report['profiles'][card] = slots
    return [(s['generation'], s['volume'], s['muted'], s['lessons']) for s in slots.values()]

assert records('options') == [(1,90,False,0), (2,90,True,0)]
assert records('upgrade') == [(1,90,False,0), (2,90,True,0)]
for name,slot in report['profiles']['upgrade'].items():
    assert sha(P/'test/fixtures/r12/intermediate/az/options/Azahar/sdmc/3ds/BuckshotRoulette'/name)==slot['sha256']
assert records('normal') == [(1,100,False,1)]

# Compare actual glyphs, including the percentage, rather than just counting
# bright pixels. Source letters are stored as little-endian row masks.
labels = read(B/'source_ui.json')['labels']
fonts = {}
for face, rows in re.findall(r'unsigned glyph(\d+)\[95\]\[\d+\]=\{(.*?)\};', (B/'type.h').read_text()):
    fonts[int(face)] = [list(map(int, row.split(','))) for row in re.findall(r'\{(.*?)\}', rows)]

def ink(face, text):
    pieces = []
    for letter in text:
        w, *rows = fonts[face][ord(letter)-32]
        pieces.append((np.array(rows)[:,None] >> np.arange(w)) & 1)
    return np.concatenate(pieces, axis=1).astype(bool)

def matches(image, x, y, face, text, color=255):
    mask = ink(face, text)
    h, w = mask.shape
    left = x-w//2
    block = image[y:y+h,left:left+w]
    return np.array_equal((block == color).all(axis=2), mask)

assert runs['restore']['taps'] == {'45':[160,140]}
assert runs['options']['taps']['95'] == [240,125] and runs['options']['taps']['140'] == [240,152]
layout = read(B/'menu_assets.json')
assert layout['source'] == sha(B/'source_ui.json')
for name,digest in layout['headers'].items():
    assert sha(B/name) == digest
bracket = P/'intermediate/ui/volume5.png'
assert sha(bracket) == layout['textures']['volume5']['png']
focus = np.asarray(Image.open(bracket).convert('RGBA').resize(tuple(layout['volume5']['size']),Image.Resampling.LANCZOS))
mark = focus[:,:,3] >= 100
assert mark.sum() > 40 and layout['period'] == 300
def check_deck(bottom,volume,selected):
    # The source DOTMATRI Label's colour flickers. Test the full mask and
    # require the actual tint to be on the source animation curve.
    d = layout['matrix'][volume//10]
    mask = (np.array(d['rows'])[:,None] >> np.arange(d['width'])) & 1
    x,y = d['left'],d['top']
    block = bottom[y:y+d['height'],x:x+d['width']]
    tint = block[mask.astype(bool)][0].tolist()
    assert tint in layout['tints'] and np.array_equal((block==tint).all(axis=2),mask), (volume,tint)
    cx,cy = layout['volume5']['centres'][selected]
    h,w = mark.shape
    x,y = cx-w//2,cy-h//2
    assert np.array_equal(bottom[y:y+h,x:x+w][mark],focus[:,:,:3][mark])
    assert matches(bottom,160,203,1,labels['RETURN'])
    return tint

report['options'] = {}
for mode, t, volume, muted in [('options',75,100,False), ('options',125,90,False),
                                ('options',175,90,True), ('restore',125,90,True), ('upgrade',125,90,True)]:
    _, bottom = lcd(mode,t)
    selected = {75:0,125:1,175:2}[t] if mode=='options' else 0
    tint = check_deck(bottom,volume,selected)
    # Match only the visible record grooves, beyond the deck and selector.
    # The muted record must stay on screen and retain its orientation.
    compare = (185 if muted else 125 if t==75 else 75) if mode=='options' else 75
    record = bottom[82:146,272:308]
    other = lcd(mode,compare)[1][82:146,272:308]
    moved = int(np.count_nonzero((record!=other).any(axis=2)))
    assert record.std()>5 and (moved==0 if muted else moved>100), (mode,t,moved)
    report['options'][f'{mode}_{t}'] = dict(volume=volume, muted=muted, tint=tint,
                                           focus=selected, compared_to=compare, vinyl_changed=moved)

# Original UserExit label, nominal 2.5 s linear fade. The underlying
# scene is frozen. The lower LCD may never contain a custom pause screen.
mask = ink(5,labels['HOLD TO EXIT'] % 'SELECT')
height,width = mask.shape
assert height==11
base = lcd('hold',200)[0]
base_letters = base[8:8+height,9:9+width][mask].astype(float)
shade = 255 - base_letters
usable = shade > 80
def opacity(top):
    letters = top[8:8+height,9:9+width][mask].astype(float)
    return float(np.median(((letters-base_letters)[usable]/shade[usable])))
assert runs['touch']['inputs'] == {'7072':2, '7112':0} and runs['touch']['taps']
touch = []
for t in (7075,7100):
    top,bottom=lcd('touch',t)
    if bottom.any():continue
    block=top[8:8+height,9:9+width]
    assert np.percentile(block[mask],5)>=(230 if t==7075 else 185)
    touch.append(t)
assert 7100 in touch
assert runs['hold']['inputs']['245']==2 and [a[0] for a in runs['hold']['banks']]==[3,0,3]
progress, menu = {}, []
for t in range(200,411,5):
    top, bottom=lcd('hold',t)
    if matches(bottom,160,81,2,'START',128):
        assert matches(bottom,160,131,2,'OPTIONS')
        menu.append(t)
        continue
    assert not menu and not bottom.any(), ('unexpected lower overlay',t)
    outside = (top!=base).any(axis=2)
    outside[8:9+height,8:9+width] = False
    assert not outside.any(), ('scene moved while paused',t)
    amount=opacity(top)
    if t<245:assert amount==0,t
    elif t>=255:
        assert abs(amount-(1-(t-245)/150))<0.075,(t,amount)
        progress[t]=round(amount,4)
levels=list(progress.values())
assert levels==sorted(levels,reverse=True) and len(set(levels))>=18
assert menu and 365 <= menu[0] <= 380,menu
report['pause']=dict(touch=touch,source_fade=progress,menu=menu[0],black_lower=True)

# On the second boot the first tutorial has been read. The second line should
# replace it at the same point, with no extra manual skip in the input trace.
intro = {k:v for k,v in runs['normal']['inputs'].items() if int(k) < 2900}
assert intro == {k:v for k,v in runs['reread']['inputs'].items() if int(k) < 2900}
assert not runs['reread']['taps'] and not runs['normal']['taps']
report['tutorials'] = {}
for mode, index in [('normal',1), ('reread',2)]:
    text = labels[f'SHELL INSERT{index}']
    expected = np.zeros((32,227,3),dtype=np.uint8)
    for j, line in enumerate(text.splitlines()):
        mask = ink(5,line)
        x, y = 113-mask.shape[1]//2, 5+j*11
        expected[y:y+11,x:x+mask.shape[1]][mask] = 255
    frames = [t for t in range(2725,2851,25) if np.array_equal(lcd(mode,t)[0][188:220,87:314],expected)]
    assert len(frames) >= 3 and any(abs(t-2750) <= 25 for t in frames), (mode,frames)
    report['tutorials'][mode] = dict(line=index, frames=frames, pixels=int(np.count_nonzero(expected[:,:,0])))

(B/'details.json').write_text(json.dumps(report,indent=2)+'\n')
print('R24 LCD checks:', report['options'], report['tutorials'], 'hold levels', len(set(levels)), 'menu',menu[0])
