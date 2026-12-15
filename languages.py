"""Collect the original language page, active translation resources and glyphs."""
from pathlib import Path
import os,shutil,json,subprocess,struct,hashlib,re
P=Path(__file__).resolve().parent
D=P/'intermediate/languages'
B=P/'build'
from workspace_paths import RAW as raw
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
fonts={'latin':'NotoSans-Regular_new2.ttf','cyr':'Fake Receipt Cyr Ver2_2.ttf',
       'sc':'NotoSansSC-Regular_simplified chinese_new.ttf','tc':'NotoSansTC-Regular_traditional chinese_new.ttf',
       'jp':'NotoSansJP-Regular_japanese_new.ttf','kr':'NotoSansKR-Regular_korean_new.ttf'}
def extract():
    from ui_source import front,N
    D.mkdir(parents=True,exist_ok=True)
    info=json.loads((B/'source_ui.json').read_bytes())
    langs=[front[i]['props']['alias'] for i in range(170,203,2)]
    names=[front[i]['props']['text'] for i in range(151,168)]
    assert len(set(langs))==17 and langs[0]=='EN' and front[63]['props']['text']=='OPTIONS LANGUAGE'
    codes=[m.replace('_',' ') for m in re.findall('^#define UI_(\\w+) ',(B/'lines.h').read_text(),re.M) if m!='RETURN_PAUSE']
    keys=list(dict.fromkeys(codes+sum(info['items'],[])+['OPTIONS LANGUAGE','DEAD','RETRY']+names+['ATTRIBUTION SPECIAL THANKS']))
    manifest={}
    def stage(src,target):
        manifest[src.relative_to(raw).as_posix()]=digest(src)
        if not (D/target).exists() or digest(D/target)!=digest(src):shutil.copyfile(src,D/target)
    for i,code in enumerate(langs):
        stage(next((raw/'multiplayer/mp_localization').glob('*multiplayer24.'+code+'.translation')),str(i)+'.translation')
        stage(next((raw/'localization').glob('*Sheet47.'+code+'.translation')),str(i)+'sp.translation')
    for key,src in fonts.items():stage(next((raw/'.godot/imported').glob(src+'-*.fontdata')),key+'.fontdata')
    (D/'keys.json').write_text(json.dumps(keys))
    (D/'project.godot').write_text('config_version=5\n[application]\nconfig/name="3DS text assets"\n')
    gd=(P/'fonts.gd').read_text()
    gd=gd[:gd.index(' for n in')]+''' var result=[]
 var keys=JSON.parse_string(FileAccess.get_file_as_string("res://keys.json"))
 for i in 17:
  var main=load("res://"+str(i)+".translation")
  var single=load("res://"+str(i)+"sp.translation")
  var strings={}
  for key in keys:
   var text=str(main.get_message(key))
   if text.is_empty():text=str(single.get_message(key))
   if not text.is_empty():strings[key]=text
  result.append(strings)
 var dst=FileAccess.open("res://original.json",FileAccess.WRITE)
 dst.store_string(JSON.stringify(result))
 dst.close()
 for n in '''+json.dumps(list(fonts))+':\n'+gd[gd.index('  var b='):]
    (D/'extract.gd').write_text(gd)
    godot=next((N.parent/'vendor/godot4.1').glob('*_console.exe'))
    subprocess.run([godot,'--headless','--path',D,'--log-file',D/'log.txt','--script','res://extract.gd'],env=dict(os.environ,APPDATA=str(D),LOCALAPPDATA=str(D),USERPROFILE=str(D)),creationflags=subprocess.CREATE_NO_WINDOW,timeout=60,check=True)
    for key in fonts:
        data=(D/(key+'.unpacked')).read_bytes()
        for m in re.finditer(rb'\x00\x01\x00\x00|OTTO',data):
            i=m.start()
            if i<8:continue
            n=struct.unpack_from('<I',data,i-4)[0]
            if 10000<n<=len(data)-i and b'cmap' in data[i:i+1800]:
                (D/(key+'.ttf')).write_bytes(data[i:i+n]);break
        else:raise ValueError(key)
    return dict(codes=langs,names=names,keys=keys,items=info['items'],sources=manifest,
                translations=json.loads((D/'original.json').read_bytes()))

def generate(info):
    from PIL import Image,ImageDraw,ImageFont
    from fontTools.ttLib import TTFont
    import unicodedata
    def symbol(key):return key.replace(' ','_')
    def emit(f,items):f.write_text('\n'.join(items)+'\n',encoding='utf8',newline='\n')
    keys=info['keys']
    texts=info['translations']
    assert all(set(t)==set(keys) for t in texts)
    for t in texts:
        for key in keys:
            value=unicodedata.normalize('NFC',t[key].replace('\r','').replace('\xa0',' '))
            if key not in ('MAIN CREDITS','ATTRIBUTION SPECIAL THANKS'):
                value='\n'.join(s.strip() for s in value.strip().splitlines())
                assert value and value.count('\n')<=1 and len(value.encode())<180
            if '%s' in texts[0][key]:
                assert value.count('%')==1 and '%s' in value,(key,value)
            t[key]=value
    data=['#pragma once','// Generated from menu.scn button order and project translations.',
          'enum LanguageIndex {'+','.join('LANG_'+symbol(k) for k in info['codes'])+'};',
          'enum LanguageText {'+','.join('TXT_'+symbol(k) for k in keys)+',TXT_COUNT};',
          'static const char *const gameText[LANG_COUNT][TXT_COUNT]={']
    for table in texts:
        data+=['{']+[' '+json.dumps(table[k],ensure_ascii=False)+',' for k in keys]+['},']
    data+=['};','#define TR(game,key) (gameText[(game)->language][TXT_##key])']
    for j,k in enumerate(('itemTitle','itemDetail')):
        data+=['static const unsigned char '+k+'[]={'+','.join('TXT_'+symbol(a[j]) for a in info['items'])+'};']
    data+=['static const unsigned char localeNames[]={'+','.join('TXT_'+symbol(k) for k in info['names'])+'};']
    emit(B/'lang_text.h',data)
    # The production game never loads a full font. Bake only the characters
    # that can actually appear in these scene labels, at native LCD sizes.
    cps=sorted({ord(c) for t in texts for s in t.values() for c in s if ord(c)>126})
    assert max(cps)<65536
    coverage={k:set(TTFont(D/(k+'.ttf')).getBestCmap()) for k in fonts}
    order=['cyr','latin','sc','tc','jp','kr']
    preferred={}
    for i,face in [(9,'sc'),(10,'tc'),(11,'jp'),(12,'kr')]:
        for k,s in texts[i].items():
            if k in info['names'] and k!=info['names'][i]:continue
            for c in s:
                if ord(c)>0x2fff and ord(c) in coverage[face]:preferred.setdefault(ord(c),face)
    def fontkey(cp):
        return preferred[cp] if cp in preferred else next(k for k in order if cp in coverage[k])
    out=['#pragma once','static const unsigned short languageCodes[]={'+','.join(map(str,cps))+'};']
    for h in (11,12,15,19,28):
        faces={k:ImageFont.truetype(str(D/(k+'.ttf')),h if k not in ('cyr','latin') else h-1) for k in fonts}
        out.append('static const unsigned unicode%d[][%d]={'%(h,h+1))
        for cp in cps:
            font=fontkey(cp)
            f=faces[font]
            c=chr(cp)
            x0,y0,x1,y1=f.getbbox(c,anchor='ls')
            w=max(x1-x0,round(f.getlength(c)),1)
            assert w<=31
            im=Image.new('L',(w,h))
            x=(w-(x1-x0))//2-x0
            y=max(-y0,min(h-y1,round(h*.86)))
            ImageDraw.Draw(im).text((x,y),c,255,font=f,anchor='ls')
            rows=[sum(1<<x for x in range(w) if im.getpixel((x,y))>=68) for y in range(h)]
            assert any(rows) or c.isspace(),(cp,c,font,h)
            out+=['{'+','.join(map(str,[w,*rows]))+'},']
        out+=['};']
    emit(B/'lang_fonts.h',out)
    info.update(glyphs=len(cps),face_heights=[11,12,15,19,28])
    (B/'languages.json').write_text(json.dumps(info,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(len(cps),'non-ASCII characters')
if __name__=='__main__':
    info=extract()
    (D/'extracted.json').write_text(json.dumps(info,ensure_ascii=False,indent=2),encoding='utf8')
    generate(info)
    print('locales',len(info['codes']),'labels',len(info['keys']))
