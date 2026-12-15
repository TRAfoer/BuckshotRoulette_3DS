"""Read back the tiled monitor produced by C and compare its labels to main.scn.

Run with python -B test/monitor_win.py from the 3DS project after generating
the normal monitor and ending assets. No emulator or packaging is involved.
"""
import json
import os
import string
import re
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageFont, ImageDraw

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from source_data import scn, RAW
from monitor import aperture

N=ROOT/'shared/nds_first_person_test'
TMP=ROOT/'intermediate'
labels=json.loads((ROOT/'build/source_ui.json').read_bytes())['labels']
health=(RAW/'scripts/HealthCounter.gd').read_text(encoding='utf-8')
upper=re.findall(r'(\w+)\s*=\s*roundManager\.playerData\.playername\.to_upper\(\)',health)
display=re.findall(r'ui_playerwin\.text\s*=\s*tr\("([^"]+)"\)\s*%\s*\[(\w+)\]',health)
assert any(key=='PLAYERWIN' and field in upper for key,field in display)
english=json.loads((ROOT/'intermediate/languages/original.json').read_bytes())[0]
assert labels['PLAYERWIN']==english['PLAYERWIN'] and labels['PLAYERWIN'].count('%s')==1
scene=scn('main')
nodes=scene.nodes()
poses={}
for node in nodes:
    m=np.eye(4)
    if 'transform' in node['props']:
        t=node['props']['transform']['data']
        m[:3,:3]=np.reshape(t[:9],(3,3))
        m[:3,3]=t[9:]
    poses[node['path']]=poses.get(node['path'].rpartition('/')[0],np.eye(4))@m
glass=aperture()[0]-[0,.003,-.010]
scale=np.array([256,64])/np.ptp(glass[:,:2],axis=0)
owner=next(n['props'] for n in nodes if 'ui_playerwin' in n['props'] and 'ui_playername' in n['props'])
refs={k:owner[k]['NodePath'].removeprefix('../../') for k in ['ui_playerwin','ui_playername']}
refs['dealer']=refs['ui_playername'].replace('player','dealer')


def raster(key,text):
    path=refs[key]
    props=next(n['props'] for n in nodes if n['path']==path)
    assert scene.ext[props['font']['ExtResource']]['path']=='res://fonts/DOTMATRI.TTF'
    font=ImageFont.truetype(ROOT/'intermediate/type/matrix.font',props['font_size'])
    m=poses[path]
    x,y=(glass[:,:2].max(0)-m[:2,3])*scale
    sx,sy=abs(m[:2,:2].diagonal())*scale*props.get('pixel_size',.005)
    h=round(sum(font.getmetrics())*sy)
    glyphs=[]
    for ch in text:
        width=font.getlength(ch)
        letter=Image.new('L',(round(width),sum(font.getmetrics())))
        ImageDraw.Draw(letter).text((0,0),ch,font=font,fill=255)
        glyphs.append(np.asarray(letter.resize((round(width*sx),h),Image.Resampling.LANCZOS))>=58)
    ink=np.hstack(glyphs)
    left=round(x-ink.shape[1]*props.get('horizontal_alignment',1)/2)
    top=round(y-h/2)
    assert 0<=top<=64-h and 0<=left<=256-ink.shape[1]
    result=np.zeros((64,256),bool)
    result[top:top+h,left:left+ink.shape[1]]=ink
    return result


def main():
    exe=TMP/('r26-monitor.exe' if os.name=='nt' else 'r26-monitor')
    env=dict(os.environ,TMP=str(TMP),TEMP=str(TMP),TMPDIR=str(TMP))
    common=['gcc','-std=c11','-Wall','-Wextra','-Werror','-O2','-I.','-Ibuild',
            '-I'+str(N/'source_playable'),'test/monitor_win.c',str(N/'source_playable/play_session.c'),
            str(N/'source_items_v15/gameplay_core.c'),'-o',str(exe)]
    subprocess.run(common,cwd=ROOT,env=env,check=True)
    names=[*string.ascii_uppercase,'ALEX','WOODY','WWWIII','IIIIII','WWWWWW','aLiCe','YOU','']
    rows=subprocess.check_output([str(exe),*names],cwd=ROOT,env=env).splitlines()
    assert len(rows)==2*len(names)
    dealer=raster('dealer',labels['DEALER'])
    spans={}
    for i,name in enumerate(names):
        upper=name.upper() or labels['YOU']
        expected=raster('ui_playerwin',labels['PLAYERWIN']%upper)
        regular=dealer|raster('ui_playername',upper)
        for j,target in enumerate((expected,regular)):
            pixels=(np.frombuffer(rows[2*i+j],'u1').reshape(64,256)==ord('1'))
            assert np.array_equal(pixels,target),(name,j,np.sum(pixels!=target))
        spans[upper]=np.ptp(np.where(regular[:,130:])[1])+1
    assert spans['IIIIII']<spans['WWWIII']<spans['WWWWWW']
    print('Winning label and both normal labels match the original font pixel by pixel:',len(names),'names')


if __name__=='__main__':
    main()
