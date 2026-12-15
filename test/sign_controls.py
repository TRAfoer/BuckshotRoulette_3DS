"""Check physical touch coordinates and artwork on the isolated signature LCD."""
from functools import lru_cache
from pathlib import Path
import json
import numpy as np
from PIL import Image

P=Path(__file__).resolve().parents[1]
KEYS=json.loads((P/'build/nds_layout.json').read_bytes())['keys']
assert len(KEYS)==28

@lru_cache(None)
def sprite(name,w,h):
    with Image.open(P/f'intermediate/ui/{name}.png') as im:
        tex=np.asarray(im.convert('RGBA').resize((w,h),Image.Resampling.LANCZOS))
    mask=tex[:,:,3]>=100
    assert mask.sum()>20
    return mask,tex[mask,:3]

def hard_shadow(rgb,foreground,offset):
    # Translate only the original opaque texels. A shadow under another
    # foreground texel is invisible and cannot change the foreground.
    assert foreground.shape==rgb.shape[:2] and offset in (1,2)
    mask=np.zeros_like(foreground)
    mask[offset:,offset:]=foreground[:-offset,:-offset]
    mask&=~foreground
    assert not rgb[mask].any(),('nonblack shadow',offset,int(rgb[mask].any(-1).sum()))
    return mask

def selection(lcd,name,w,h,x,y):
    inside,rgb=sprite(name,w,h)
    mask=np.zeros((240,320),bool)
    mask[y-h//2:y-h//2+h,x-w//2:x-w//2+w]=inside
    matched=(lcd[mask]==rgb).all(1)
    assert matched.all(),(name,x,y,matched.mean())
    shadow=hard_shadow(lcd,mask,2)
    return mask,dict(source=name,position=[x,y],matched=int(matched.sum()),pixels=int(mask.sum()),
                     shadow_offset=2,shadow_pixels=int(shadow.sum()))

def check_sheet(lcd):
    assert lcd.shape==(240,320,3)
    frame,info=selection(lcd,'square3',138,142,160,120)
    # No table, printer or HUD beyond the original selection. Inside it,
    # distinguish the bright sheet and its ink from an empty focus frame.
    body=lcd.any(-1)&~frame
    y,x=body.nonzero()
    assert len(x)>6000 and 102<=x.min()<x.max()<=217 and 70<=y.min()<y.max()<=170,info
    assert np.ptp(x)>=105 and np.ptp(y)>=80
    cream=(lcd[...,0]>=180)&(lcd[...,1]>=140)&(lcd[...,2]>=100)&~frame
    assert 4800<cream.sum()<14000 and cream[98:142,136:184].mean()>.4
    assert (lcd[98:142,136:184,0]<100).sum()>80
    return dict(info,paper_pixels=int(body.sum()),paper_bounds=[int(x.min()),int(y.min()),int(x.max()),int(y.max())])

def key_blocks(lcd):
    return np.stack([lcd[y-5:y+5,x-5:x+5,0] for x,y in KEYS])

def key_focus(lcd):
    inside,rgb=sprite('square',21,21)
    focused=[i for i,(x,y) in enumerate(KEYS)
             if np.array_equal(lcd[y-10:y+11,x-10:x+11][inside],rgb)]
    assert len(focused)==1,('missing or duplicated cursor',focused)
    x,y=KEYS[focused[0]]
    frame=np.zeros((240,320),bool)
    frame[y-10:y+11,x-10:x+11]=inside
    return focused[0],hard_shadow(lcd,frame,1)

def check_keyboard(lcd,settled):
    assert lcd.shape==(240,320,3)
    assert not lcd[:,:121].any() and not lcd[:,211:].any() and not lcd[200:].any(),'keypad margin'
    # Early samples fade up from black. Even during the fade the keyboard
    # must be present and occupy all 28 calibrated touch points.
    # The selector is composited over the fading object, so its brightest
    # pixel can exceed even the brightest key. Compare only key interiors.
    blocks=key_blocks(lcd)
    peak=int(blocks.max())
    assert peak and np.count_nonzero(lcd.any(-1))>13000
    counts=(blocks>=.65*peak).sum((1,2))
    assert counts.min()>25,('key missing',KEYS[int(counts.argmin())],peak)
    if settled:
        assert peak==255
        return key_focus(lcd)[0]
