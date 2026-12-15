"""Check packed text, font coverage and LCD layout without running the game.

Mirror the text sizing and wrapping rules in panel.h and menu.h. Read the
same glyph bitmaps, generated layout and translated C strings as the game.
"""
import ast
import json
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
B = ROOT / 'build'
data = json.loads((B / 'languages.json').read_bytes())
tables = data['translations']
codes = data['codes']
keys = data['keys']
assert len(codes) == len(tables) == len(set(codes)) == 17
assert len(data['names']) == len(codes)
header = (B / 'lang_text.h').read_text(encoding='utf8')
ascii_font = (B / 'type.h').read_text()
unicode_font = (B / 'lang_fonts.h').read_text()
menu = (B / 'menu_assets.h').read_text()
layout = (B / 'menu_layout.h').read_text()
geometry = (B / 'lines.h').read_text() + menu + (ROOT / 'input_ui.h').read_text()
english_pill_image = 'sprite(&ui_choose,' in (ROOT / 'panel.h').read_text()
positions = {k:int(v) for k,v in re.findall(r'\b([A-Z_]+)=(\d+)', geometry)}


def array(src, name):
    string = src.split(name + '[', 1)[1].split('=', 1)[1].split(';', 1)[0]
    return ast.literal_eval(string.replace('{', '[').replace('}', ']'))


# Count actual UTF-8 bytes for the C buffers, and actual glyphs for the LCD.
def buffer(text, count):
    assert '\0' not in text and len(text.encode()) < count, (language, text, count)
    return text


def formatted(key, value, capacity=256):
    return buffer(table[key].replace('%s', str(value)), capacity)


def width(face, text):
    result = 0
    for char in text:
        glyph = fonts[face].get(ord(char))
        assert glyph is not None and (char.isspace() or any(glyph[1:])), (language, char, face, text)
        result += glyph[0]
    return result


def line(key, text, face, x, y, limit, *, region=(0, 0, 320, 240), shadow=True):
    # drawFit shrinks horizontally after selecting a face. Include its hard shadow.
    assert '\n' not in text, (language, key, 'drawFit would only draw the first line')
    original = width(face, text)
    fit = min(limit, original)
    assert fit > 0, (language, key)
    offset = (2 if face in (2, 3) else 1) if shadow else 0
    left, top, right, bottom = region
    sx = x - fit // 2
    assert left <= sx and sx+fit+offset <= right, (language, key, 'horizontal clip', sx, fit, region)
    assert top <= y and y+heights[face]+offset <= bottom, (language, key, 'vertical clip', y, region)
    checks[key] += 1
    if original > fit:
        compression.add((fit/original, language, key, original, fit))
    return fit


def caption(key, text, face, y, bottom=240):
    for row in text.split('\n'):
        f = face
        while 0 < f <= 3 and width(f, row) > 316:
            f -= 1
        if f == 0 and width(f, row) > 316:
            f = 5
        line(key, row, f, 160, y, 316, region=(0, 0, 320, bottom))
        y += 20 if f == 2 else 16 if f == 1 else 13


def two_lines(text, face, limit, capacity):
    # panel.h replaces just the space nearest the midpoint, by glyph width.
    if '\n' in text or len(text.encode()) >= capacity:
        return text
    full = width(face, text)
    if full <= limit:
        return text
    spaces = [i for i,c in enumerate(text) if c == ' ']
    if not spaces:
        return text
    n = min(spaces, key=lambda i:abs(full - 2*width(face, text[:i])))
    result = text[:n]+'\n'+text[n+1:]
    assert len(result) == len(text)
    return result


def speech(key, text, wide=False):
    room = positions['WIDE_RIGHT']-positions['WIDE_LEFT']-6
    face = 1 if language in ('ZHS','ZHT','JA','KO') else 5
    rows = two_lines(buffer(text, 256), face, room, 256).split('\n')
    assert len(rows) <= 2, (language, key, 'too many lines')
    if face == 1 and max(width(face,s) for s in rows) > room:
        face = 0
    if max(width(face,s) for s in rows) > positions['TEXT_RIGHT']-positions['TEXT_LEFT']-6:
        wide = True
    prefix = 'WIDE' if wide else 'TEXT'
    left, right = positions[prefix+'_LEFT'], positions[prefix+'_RIGHT']
    area = (left, positions['TEXT_TOP'], right, positions['TEXT_BOTTOM'])
    height = heights[face]
    y = positions['TEXT_Y'] - (height if len(rows)==2 else (height+1)//2)
    for row in rows:
        line(key, row, face, 200, y, right-left-6, region=area, shadow=False)
        y += height


def check_speech():
    for k in ('CAREFUL', 'INTERESTING', 'UNFORTUNATE', 'WAIVER', 'WELCOME', 'BETTER NOT',
              'MORE INTERESTING', 'MORE ITEMS', 'SHELL INSERT1', 'SHELL INSERT2', 'DRILL', 'YOURE LUCKY'):
        speech(k, table[k])
    for k in ('FINAL SHOW1', 'FINAL SHOW2', 'FINAL SHOW3'):
        speech(k, table[k], True)
    speech('GET UP', formatted('GET UP', 'WWWWWW', 128)+'\n'+table['THE NIGHT'])
    for count in range(2, 6):
        speech('ITEMS EACH', formatted('ITEMS EACH', count))
    for a in range(1, 8):
        for b in range(1, 9-a):
            first = formatted('LIVEROUND' if a == 1 else 'LIVEROUNDS', a, 96)
            second = formatted('BLANKROUND' if b == 1 else 'BLANKROUNDS', b, 96)
            speech('REVEAL', first+' '+second)
    for n in range(2, 8):
        for kind in ('LIVEROUND', 'BLANKROUND'):
            sequence = 'SEQUENCE'+str(n)
            speech(sequence, table[sequence]+'\n... '+formatted(kind, '', 96).lstrip(' '))


def check_ui(index):
    for k, (x,y), zone in zip(('START','OPTIONS','CREDITS','EXIT'), centers, zones, strict=True):
        caption(k, table[k], 2, y-9)
        if index:
            assert width(2, table[k]) <= 209 and zone[1] <= y < zone[3], (language,k)
    line('OPTIONS LANGUAGE', table['OPTIONS LANGUAGE'], 2, 160, 23, 180, region=(69,14,251,49))
    caption('RETURN', table['RETURN'], 1, positions['RETURN_Y']-7)
    if index:
        assert width(1,table['RETURN']) <= 168, language
    line('RETURN.CREDITS', table['RETURN'], 5, positions['CREDIT_RIGHT']-53, positions['CREDIT_Y']-5, 102,
         region=(215,220,320,240))
    line('RETURN.LANG', table['RETURN'], 1, 160, 215, 164, region=(75,208,245,238))
    column, row = divmod(index, (len(codes)+1)//2)
    x, y = 160*column, positions['LANG_TOP'] + positions['LANG_DY']*row
    name = table[data['names'][index]]
    f = 0 if width(1, name)>154 else 1
    line('LANGUAGE NAME', name, f, x+80, y+(3 if f else 5), 151, region=(x,y,x+160,y+positions['LANG_DY']))
    msg = formatted('HOLD TO EXIT', 'SELECT', 128)
    assert positions['EXIT_X']+width(5,msg)+1 <= 400 and '\n' not in msg, language
    if index or not english_pill_image:
        caption('CONSUME', table['CONSUME'], 2, 40, 78)
        caption('IMPAIR', table['IMPAIR'], 1, 78, 128)
        line('YES', table['YES'], 2, 90, 152, 82, region=(46,128,136,194))
        line('NO', table['NO'], 2, 232, 152, 82, region=(185,128,275,194))
    for k,y in [('DEALER',30), ('YOU',110)]:
        f = 2 if width(3,table[k]) > 93 else 3
        line(k, table[k], f, 160, y+(4 if f==2 else 0), 93, region=(111,y-4,210,y+31))
    for name, desc in data['items']:
        for y in (10,174):
            caption(name,table[name],1,y,y+19)
            caption(desc,two_lines(table[desc],0,316,160),0,y+19,90 if y==10 else 240)


symbols = [key.replace(' ', '_') for key in keys]
assert header.split('enum LanguageIndex {')[1].split('}')[0].split(',') == ['LANG_'+c.replace(' ','_') for c in codes]
assert header.split('enum LanguageText {')[1].split(',TXT_COUNT')[0].split(',') == ['TXT_'+k for k in symbols]
strings = [json.loads(s.strip()[:-1]) for s in header.splitlines() if s.lstrip().startswith('"')]
assert strings == [t[key] for t in tables for key in keys]
for name,expected in [('localeNames', data['names']),('itemTitle',[i[0] for i in data['items']]),
                      ('itemDetail',[i[1] for i in data['items']])]:
    assert header.split(name+'[]={')[1].split('}')[0].split(',') == ['TXT_'+s.replace(' ', '_') for s in expected]

cps = array(unicode_font,'languageCodes')
assert cps == sorted(set(cps)) and max(cps)<65536
heights = (12,15,19,28,13,11,15)
fonts = []
for f,h in enumerate(heights):
    latin = array(ascii_font, f'glyph{f}')
    assert len(latin) == 95 and all(len(row) == h+1 for row in latin)
    other = array(unicode_font, f'unicode{12 if f==4 else h}')
    assert len(other) == len(cps)
    face = dict(enumerate(latin,32))
    face.update(zip(cps, other, strict=True))
    assert all(0 < g[0] <= 32 and max(g[1:]) < (1 << g[0]) for g in face.values())
    fonts.append(face)

centers, zones = array(menu,'menuCenters'), array(layout,'frontZones')
checks, compression = Counter(), set()
for i,(language,table) in enumerate(zip(codes, tables, strict=True)):
    assert set(table) == set(keys)
    for key in keys:
        value = table[key]
        assert value.strip() and value.count('%s') == tables[0][key].count('%s'), (language,key)
        if '%s' in value:
            assert value.count('%') == 1, (language,key)
        width(5, value.replace('\n',''))
    check_ui(i)
    check_speech()

print(f'{len(codes)} languages, {len(strings)} labels, {len(cps)} extended glyphs, {sum(checks.values())} line checks')
if compression:
    ratio, language, key, before, after = min(compression)
    print(f'Narrowest retained width: {ratio:.1%} ({language} {key}, {before} -> {after}px)')
    for ratio,language,key,before,after in sorted(compression):
        if ratio < .8:
            print(f'  Review {language} {key}: {before} -> {after}px ({ratio:.0%})')
