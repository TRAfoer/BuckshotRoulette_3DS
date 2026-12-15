"""Project the original menu.scn's single-player controls into the lower LCD."""
import hashlib, json, math
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from source_data import P, RAW, path, scn

B, UI, TYPE = P/'build', P/'intermediate/ui', P/'intermediate/type'
scene = scn('menu')
nodes = scene.nodes()
source = json.loads((B/'source_ui.json').read_bytes())
labels = json.loads((UI/'english.json').read_bytes())
assert 'MAIN CREDITS' in labels and 'ATTRIBUTION SPECIAL THANKS' in labels
assert any(name.endswith('multiplayer24.EN.translation') for name in source['sources'])
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def node(i):
    return nodes[i]['props']

def material(i, key):
    return scene.ext[node(i)[key]['ExtResource']]['path'].rsplit('/', 1)[-1]

textures = {}
for index, key in ((75,'vinyl'), (79,'volume'), (82,'volume5'), (135,'credits_cr'),
                   (141,'credits_sandbox'), (143,'credits_arcus'), (145,'credits_freesound')):
    name = material(index, 'texture')
    ctex = next((RAW/'.godot/imported').glob(name+'-*.ctex'))
    assert sha(ctex) == source['sources'][ctex.relative_to(RAW).as_posix()] == sha(UI/(key+'.ctex'))
    textures[key] = dict(node=index, resource=name, png=sha(UI/(key+'.png')))
assert all(material(i,'texture') == textures['volume5']['resource'] for i in (85,86))

def bounds(i):
    p = node(i)
    x,y,r,b = [p.get('offset_'+k,0) for k in ('left','top','right','bottom')]
    sx,sy = p['scale']['data']
    px,py = p.get('pivot_offset',{'data':(0,0)})['data']
    return x+px*(1-sx), y+py*(1-sy), (r-x)*sx, (b-y)*sy

def rect(i, project):
    x,y,w,h = bounds(i)
    return [*project(x,y),*project(x+w,y+h)]

def centre(i, project):
    x,y,w,h = bounds(i)
    return project(x+w/2,y+h/2)

def fade(button):
    state = node(button+1)
    assert state['isDynamic'] and material(button+1,'script') == 'ButtonClass.gd'
    return [round(state.get('ui_opacity_inactive',1)*255),round(state['ui_opacity_active']*255)]

def track(index, animation, n=0):
    library = node(index)['libraries']['']['SubResource']
    clip = scene.internal[library]['props']['_data'][animation]['SubResource']
    p = scene.internal[clip]['props']
    keys = p['tracks/%d/keys'%n]
    assert all(k == 1 for k in keys['transitions']['data'])
    return [round(t*60) for t in keys['times']['data']], keys['values']

def array(values):
    return '{'+','.join(str(x) if isinstance(x,int) else array(x) for x in values)+'}'

# Crop the native 960x540 front screen around its four single-player rows.
front = (43,45,46,47)
assert [node(i)['text'] for i in front] == ['START','OPTIONS','CREDITS','EXIT']
assert all(material(i,'theme_override_fonts/font') == 'fake receipt.otf' for i in (*front,89,147))
assert all(round(node(i)['theme_override_font_sizes/font_size']*node(i)['scale']['data'][0]) == 20 for i in front)
def crop(x,y):
    return round(x-320), round(y-270)
def full(x,y):
    return round(x*320/960), round(y*240/540)
buttons = (48,52,54,56)
menuZones = [rect(i,crop) for i in buttons]
menuCenters = [centre(i,crop) for i in front]
# Fit the audio deck in the existing 240x116 viewport. Its texture, children,
# switch hitboxes and record all use this single affine transform.
dx,dy,dw,dh = bounds(79)
sx,sy = 240/dw,116/dh
def deck(x,y):
    return round(25+(x-dx)*sx),round(57+(y-dy)*sy)
optionZones = [rect(i,deck) for i in (106,108,110)]
# Keep the actual width of RETURN and its touch target in the audio crop.
def back(x,y):
    return round(160+(x-480)*sx),round(210+(y-472.5)*sy)
optionZones.append(rect(102,back))
creditZone = rect(148,full)
brackets = [centre(i,deck) for i in (82,85,86)]
assert [fade(i) for i in (106,108,110)] == [[0,255]]*3
assert all(fade(i) == fade(48) for i in (*buttons,102,148))
vx,vy = centre(75,deck)
vinylSide = round(bounds(75)[2]*sx)
period,angle = track(76,'vinyl rotate loop')
assert period[0] == 0 and abs(angle[1]-2*math.pi)<1e-4
spin = [[round(4096*f(angle[1]*i/period[1])) for f in (math.cos,math.sin)] for i in range(period[1])]
flash,colors = track(81,'flicker ui')
assert material(80,'theme_override_fonts/font') == 'DOTMATRI.TTF'
matrixColors = []
for tick in range(flash[-1]):
    rgba = [np.interp(tick,flash,[col['data'][j] for col in colors]) for j in range(4)]
    matrixColors.append([round(v*rgba[3]*255) for v in rgba[:3]])
# Only the first and last positions of the original 'show credits' animation
# determine scrolling. Its call track sets the actual time to return.
creditsAnim = next(r['index'] for r in nodes if r['type']=='AnimationPlayer'
                   and any('show credits' in scene.internal[v['SubResource']]['props']['_data']
                           for v in r['props'].get('libraries',{}).values()))
scrollTicks,scrollPos = track(creditsAnim,'show credits')
exitTicks,exitCalls = track(creditsAnim,'show credits',2)
assert exitCalls[0]['method'] == 'ReturnToLastScreen'
with (B/'menu_layout.h').open('w') as out:
    print('#pragma once',file=out)
    for arr,name in ((menuZones,'frontZones'),(optionZones,'optionZones')):
        print('static const short %s[][4]=%s;'%(name,array(arr)),file=out)
    print('static const short creditZone[]=%s;'%array(creditZone),file=out)
    print('enum {VINYL_PERIOD=%d,CREDIT_END=%d};'%(period[-1],exitTicks[0]),file=out)

# Use the original DOTMATRI font and the child's pivot relative to the deck.
p = node(80)
font = ImageFont.truetype(str(TYPE/'matrix.font'),p['theme_override_font_sizes/font_size'])
left,top,width,_ = bounds(80)
assert p['horizontal_alignment']==1 and not p.get('vertical_alignment',0)
mx,my = deck(dx+(left+width/2)*node(79)['scale']['data'][0],dy+top*node(79)['scale']['data'][1])
fx,fy = p['scale']['data']
digits = []
for volume in range(0,101,10):
    text = str(volume)+'%'
    mask = Image.new('L',(math.ceil(font.getlength(text)),sum(font.getmetrics())))
    ImageDraw.Draw(mask).text((0,0),text,font=font,fill=255)
    mw = round(mask.width*fx*node(79)['scale']['data'][0]*sx)
    mh = round(mask.height*fy*node(79)['scale']['data'][1]*sy)
    m = np.asarray(mask.resize((mw,mh),Image.Resampling.LANCZOS))>=79
    assert mw<=32 and mh<=16
    digits.append(dict(left=mx-mw//2,top=my,width=mw,height=mh,
                       rows=[int(sum(1<<x for x in range(mw) if row[x])) for row in m]))

# Use the actual three-column arrangement, including attribution text and
# all four logos. Scale the wide sheet once, then scroll a clipped viewport.
cx,cy = .38,.60
origin = -60
sheet = Image.new('RGBA',(320,round((3200-origin)*cy)))
def project(x,y):
    return round(160+(x-480)*cx),round((y-origin)*cy)
creditText = {}
for i in range(133,147):
    p = node(i)
    if not p.get('visible',True):
        continue
    x,y,w,h = bounds(i)
    if nodes[i]['type']=='TextureRect':
        key = next(k for k,s in textures.items() if s['node']==i)
        logo = Image.open(UI/(key+'.png')).convert('RGBA')
        # Preserve each source logo's aspect ratio about its projected centre.
        u,v = project(x+w/2,y+h/2)
        size = round(w*cx),round(h*cx)
        sheet.alpha_composite(logo.resize(size,Image.Resampling.LANCZOS),(u-size[0]//2,v-size[1]//2))
        continue
    assert material(i,'theme_override_fonts/font') == 'fake receipt.otf'
    font = ImageFont.truetype(str(TYPE/'receipt.font'),p['theme_override_font_sizes/font_size'])
    text = creditText[i] = labels.get(p['text'],p['text'])
    fx,fy = p['scale']['data']
    align = p.get('horizontal_alignment',0)/2
    # Godot's default 3 px Label line spacing (35 px line height at size 26).
    step = sum(font.getmetrics())+p.get('theme_override_constants/line_spacing',3)
    for line_no,line in enumerate(text.split('\n')):
        if not line.strip():
            continue
        raw = Image.new('L',(math.ceil(font.getlength(line)),sum(font.getmetrics())))
        ImageDraw.Draw(raw).text((0,0),line,fill=255,font=font)
        u,v = project(x+(w-raw.width*fx)*align,y+line_no*step*fy)
        size = round(raw.width*fx*cx),round(raw.height*fy*cy)
        assert u>=0 and u+size[0]<=320, (i,line,u,size)
        alpha = raw.resize(size,Image.Resampling.LANCZOS).point(lambda a:255 if a>=78 else 0)
        sheet.paste((255,255,255,255),(u,v,u+size[0],v+size[1]),alpha)
sheet = sheet.crop((0,0,320,sheet.getbbox()[3]))
firstY = round(240+(scrollPos[0]['data'][1]+origin-540)*cy)
lastY = round((scrollPos[-1]['data'][1]+origin)*cy)
# Sparse RGB565 rows preserve logo colours without putting a whole RGBA roll in RAM.
offsets,roll = [0],[]
for row in np.asarray(sheet):
    for x in np.flatnonzero(row[:,3]>=100):
        r,g,b = map(int,row[x,:3])
        roll.append((int(x)<<16)|((r>>3)<<11)|((g>>2)<<5)|(b>>3))
    offsets.append(len(roll))

with (B/'menu_assets.h').open('w') as out:
    def emit(s):
        print(s,file=out)
    emit('#pragma once')
    emit('static const short menuCenters[][2]=%s;'%array(menuCenters))
    emit('static const unsigned char menuOpacity[]=%s;'%array(fade(48)))
    emit('static const short optionSelectors[][2]=%s;'%array(brackets))
    rx,ry = centre(89,back)
    right = full(bounds(147)[0]+bounds(147)[2],0)[0]
    emit('enum {RETURN_X=%d,RETURN_Y=%d,CREDIT_RIGHT=%d,CREDIT_Y=%d};'%(rx,ry,right,(creditZone[1]+creditZone[3])//2))
    emit('enum {RECORD_X=%d,RECORD_Y=%d,RECORD_SIDE=%d};'%(vx,vy,vinylSide))
    emit('static const short vinylRotation[][2]=%s;'%array(spin))
    emit('static const unsigned char meterTint[][3]=%s;'%array(matrixColors))
    emit('typedef struct {unsigned char x,y,h;unsigned rows[16];} VolumeLabel;')
    emit('static const VolumeLabel meterLabels[]={'+','.join('{%d,%d,%d,%s}'%(d['left'],d['top'],d['height'],array(d['rows'])) for d in digits)+'};')
    emit('enum {CREDIT_HEIGHT=%d,CREDIT_FIRST=%d,CREDIT_LAST=%d,CREDIT_SCROLL=%d};'%(sheet.height,firstY,lastY,scrollTicks[-1]))
    emit('static const unsigned creditRows[]=%s;'%array(offsets))
    emit('static const unsigned creditPixels[]=%s;'%array(roll))
    def texture(key,w,h):
        img = Image.open(UI/(key+'.png')).convert('RGBA').resize((w,h),Image.Resampling.LANCZOS)
        a = np.array(img,np.uint32)
        r,g,b,alpha = a.transpose(2,0,1)
        pixels = np.where(alpha>=100,(r<<24)|(g<<16)|(b<<8)|alpha,0)
        emit('static const unsigned menu_'+key+'Data[]='+array(list(map(int,pixels.flat)))+';')
        if key=='vinyl':
            return
        rows = [v for j in range(h) for v in (0,w,j*w)]
        emit('static const unsigned short menu_'+key+'Rows[]='+array(rows)+';')
        emit('static const Sprite menu_%s={%d,%d,menu_%sRows,menu_%sData};'%(key,w,h,key,key))
    texture('vinyl',vinylSide,vinylSide)
    texture('volume',240,116)
    sw,sh = round(bounds(82)[2]*sx),round(bounds(82)[3]*sy)
    texture('volume5',sw,sh)
report = dict(scene=sha(path('menu')),source=sha(B/'source_ui.json'),english=sha(UI/'english.json'),textures=textures,
              front=menuCenters,front_zones=menuZones,options=optionZones,credits_back=creditZone,
              volume5=dict(size=[sw,sh],centres=brackets),matrix=digits,tints=matrixColors,
              credit_animation=creditsAnim,credits=creditText,scroll=scrollTicks,exit=exitTicks,
              vinyl=[vx,vy,vinylSide],period=period[-1],headers={k:sha(B/k) for k in ['menu_layout.h','menu_assets.h']})
(B/'menu_assets.json').write_text(json.dumps(report,indent=2)+'\n')
print('menu.scn:',menuCenters,'switches:',optionZones,'credit return:',creditZone,'credit pixels:',len(roll))

