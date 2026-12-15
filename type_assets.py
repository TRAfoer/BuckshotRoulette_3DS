"""Build glyph spans from the original fontdata and pack native game UI textures."""
from ui_source import *
from PIL import Image,ImageDraw,ImageFont
import struct,numpy as np
extract()
base=P/'intermediate/type';base.mkdir(exist_ok=True)
for fn,key in [('steelfish rg.otf','condensed'),('fake receipt.otf','receipt'),('DOTMATRI.TTF','matrix'),('AveriaSerif-Regular.ttf','signature')]:
 shutil.copyfile(next((RAW/'.godot/imported').glob(fn+'-*.fontdata')),base/(key+'.fontdata'))
shutil.copyfile(P/'fonts.gd',base/'fonts.gd')
(base/'project.godot').write_text('config_version=5\n[application]\nconfig/name="UI Fonts"\n')
godot=next((N.parent/'vendor/godot4.1').glob('*_console.exe'))
subprocess.run([godot,'--headless','--path',base,'--script','res://fonts.gd'],env=dict(os.environ,APPDATA=str(base),LOCALAPPDATA=str(base),USERPROFILE=str(base)),creationflags=subprocess.CREATE_NO_WINDOW,timeout=30,check=True)
for name in ['condensed','receipt','matrix','signature']:
 raw=(base/(name+'.unpacked')).read_bytes()
 sig=b'OTTO' if name not in ('matrix','signature') else bytes.fromhex('00010000')
 for i in range(500,len(raw)-8):
  if raw[i:i+4]!=sig:continue
  n=struct.unpack_from('<I',raw,i-4)[0]
  if 10000<n<=len(raw)-i:break
 else:raise RuntimeError(name)
 (base/(name+'.font')).write_bytes(raw[i:i+n])
labels=json.loads((P/'build/source_ui.json').read_bytes())['labels']
assert front[43]['props']['text']=='START' and nodes[84]['props']['theme_override_fonts/font']['ExtResource']==127
assert menu.ext[26]['path']==main.ext[127]['path']=='res://fonts/fake receipt.otf'
for k in ('LIVEROUND','LIVEROUNDS','BLANKROUND','BLANKROUNDS','ITEMS EACH','HOLD TO EXIT','CONGRATULATIONS','PLAYERWIN','GET UP'):
 assert labels[k].count('%')==1 and '%s' in labels[k], k
quote=lambda k:json.dumps(labels[k])
strings=['CAREFUL','INTERESTING','SEQUENCE2','SEQUENCE3','SEQUENCE4','SEQUENCE5','SEQUENCE6','SEQUENCE7','UNFORTUNATE','START','OPTIONS','CREDITS','EXIT','RETURN','WAIVER','DEALER','YOU','YES','NO','CONSUME','IMPAIR','HOLD TO EXIT','MAIN CREDITS','LIVEROUND','LIVEROUNDS','BLANKROUND','BLANKROUNDS','CONGRATULATIONS','SHOTS FIRED','ROUNDS BEAT','SHELLS EJECTED','DOORS KICKED','CIGS SMOKED','ML DRANK','TOTAL CASH','PRESS ANY KEY','DOUBLE','ITEMS EACH','PLAYERWIN','YOURE LUCKY','GET UP','THE NIGHT','SHELL INSERT1','SHELL INSERT2','MORE ITEMS','MORE INTERESTING','DRILL','FINAL SHOW1','FINAL SHOW2','FINAL SHOW3','BETTER NOT']
# Derive the actual ColorRect and Label bounds, including the pivot. The
# reveal is laid out from the whole line before limiting visible characters.
player=main.internal[nodes[11]['props']['playerData']['SubResource']]['props']
assert player['hasReadIntroduction'] and not player['hasSignedWaiver']
round_script=(RAW/'scripts/RoundManager.gd').read_text(encoding='utf8')
greeting=round_script.split('func MainBatchSetup(')[1].split('dealerAtTable = true')[0]
assert 'tr("WAIVER")' in greeting and 'tempstring = tr("WELCOME")' in greeting
pause,=re.findall(r'tempstring = "([^"]+)"',greeting)
strings.append('WELCOME')
scene={x['path']:x['props'] for x in nodes}
dialogue=scene['standalone managers/dialogue manager']
assert dialogue['incrementDelay']==.02
root='Camera/dialogue UI/main dialogue/'
box=scene[root+'dialogue backdrop'];label=scene[root+'dialogue text']
assert label['theme_override_font_sizes/font_size']==23 and label['theme_override_fonts/font']['ExtResource']==127
def bounds(sx):
 sy=box['scale']['data'][1];x,y=box['pivot_offset']['data']
 l=box['offset_left']+x*(1-sx);t=box['offset_top']+y*(1-sy)
 r=l+(box['offset_right']-box['offset_left'])*sx;b=t+(box['offset_bottom']-box['offset_top'])*sy
 return [round(l*400/960),round(t*240/540),round(r*400/960),round(b*240/540)]
with (P/'build/lines.h').open('w') as out:
 print('#pragma once',file=out)
 print('#define UI_RETURN_PAUSE '+json.dumps(pause),file=out)
 for k in strings:
  assert k in labels and (k in json.loads((D/'english.json').read_bytes()) or k in [row['props'].get('text') for row in nodes+front]),k
  print('#define UI_'+k.replace(' ','_')+' '+quote(k),file=out)
 exit_label=nodes[342]['props'];assert exit_label['text']=='HOLD TO EXIT'
 lib=main.internal[nodes[343]['props']['libraries']['']['SubResource']]['props']['_data']
 anim=main.internal[lib['fade out']['SubResource']]['props']
 keys=anim['tracks/0/keys']
 assert keys['times']['data']==[0,anim['length']] and [v['data'][-1] for v in keys['values']]==[1,0]
 print('enum {EXIT_X=%d,EXIT_Y=%d,EXIT_FADE=%d};'%(round(exit_label['offset_left']*400/960),round(exit_label['offset_top']*240/540),round(60*anim['length'])),file=out)
 b= bounds(box['scale']['data'][0]);wide=bounds(17.209)
 assert main.internal[nodes[11]['props']['playerData']['SubResource']]['props']['numberOfDialogueRead']==1
 print('enum {TEXT_LEFT=%d,TEXT_TOP=%d,TEXT_RIGHT=%d,TEXT_BOTTOM=%d,WIDE_LEFT=%d,WIDE_RIGHT=%d,TEXT_Y=%d};'%(*b,wide[0],wide[2],round((label['offset_top']+label['offset_bottom'])*120/540)),file=out)
with (P/'build/type.h').open('w') as out:
 def put(s):print(s,file=out)
 put('#include \"lines.h\"')
 for field in ['itemName','itemDescription']:
  put('static const char *const '+field+'[]={'+','.join(quote(i[field]) for i in items)+'};')
 assert main.ext[nodes[1546]['props']['font']['ExtResource']]['path']=='res://fonts/AveriaSerif-Regular.ttf'
 for j,(face,sz,h) in enumerate([('receipt',12,9),('receipt',16,12),('receipt',20,16),('condensed',31,25),('matrix',12,10),('receipt',10,8),('signature',15,12)]):
  f=ImageFont.truetype(str(base/(face+'.font')),sz)
  seq=[]
  for code in range(32,127):
   ch=chr(code);im=Image.new('L',(32,32))
   ImageDraw.Draw(im).text((0,h+1),ch,255,font=f,anchor='ls')
   w=min(32,max(round(f.getlength(ch)),(im.getbbox() or [0]*4)[2]))
   bits=[sum(1<<x for x in range(w) if im.getpixel((x,y))>=79)for y in range(h+3)]
   seq.append('{'+','.join(map(str,[w,*bits]))+'}')
  put('static const unsigned glyph%d[95][%d]={'%(j,h+4)+','.join(seq)+'};')
 print('font tables ready')
 for key,w,h in [('charge',14,24),('square',44,58),('small',25,22),('wide',99,35),('choose',320,180),('hover',19,19),('invalid',22,22),('take',78,40),('square3',138,142),('key',21,21),('door',58,58),('pills',46,46),('backroom',86,86)]:
  im=Image.open(D/(('square' if key in ('small','key','door','pills','backroom') else key)+'.png')).convert('RGBA')
  a=np.array(im.resize((w,h),Image.Resampling.LANCZOS),np.uint32)
  r,g,b,alpha=a.transpose(2,0,1); packed=(r<<24)|(g<<16)|(b<<8)|alpha
  # Transparent runs are implicit in row spans.
  pixels=[];rows=[]
  for row in packed:
   cols=np.flatnonzero(row&255>=100)
   left=int(cols.min()) if len(cols) else 0;right=int(cols.max())+1 if len(cols) else 0
   rows.extend((left,right,len(pixels)))
   pixels.extend([int(x) if x&255>=100 else 0 for x in row[left:right]])
  put('static const unsigned short '+key+'Rows[]={'+','.join(map(str,rows))+'};')
  put('static const unsigned '+key+'Data[]={'+','.join(map(str,pixels))+'};')
  put('static const Sprite ui_'+key+'={%d,%d,%sRows,%sData};'%(w,h,key,key))

