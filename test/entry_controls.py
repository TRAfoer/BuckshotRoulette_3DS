"""Project the resident entrance meshes with the C touch view and hit tests."""
import hashlib
import json
import os
from pathlib import Path
import re
import struct
import subprocess
import sys
import tempfile

import numpy as np
from PIL import Image

P=Path(__file__).resolve().parents[1]
N=P/'shared/nds_first_person_test'
I=P/'intermediate/entry_controls'
I.mkdir(exist_ok=True)
os.environ['NUMBA_CACHE_DIR']=str(I)
sys.path.insert(0,str(P))
from verify import raster

HOST=r'''
#include "game.h"
#include "entry_controls.h"
#include <assert.h>
static void test(unsigned state,int door,int pill){
 Game g={.screen=ENTRY,.greeting=FIRST_VISIT,.now=80};
 g.entrance.phase=PLAY_ENTRANCE_BATHROOM;
 switch(state){
 case 1:g.focus=1;break;
 case 2:g.greeting=WELCOME_BACK;g.now=0;break;
 case 3:g.greeting=FINAL_RETURN;break;
 case 4:g.mode=1;break;
 case 5:g.entrance.phase=PLAY_ENTRANCE_CORRIDOR;break;
 case 6:g.entrance.phase=PLAY_ENTRANCE_EXIT;break;
 case 7:g.entrance.phase=PLAY_ENTRANCE_ENTER;break;
 case 8:g.pillStage=1;break;
 case 9:g.pillStage=2;break;
 case 10:g.pillStage=3;break;
 case 11:g.paused=true;break;
 case 12:g.entrance.queued=true;break;
 case 13:g.now=19;break;
 case 14:g.screen=CHOICE;break;
 }
 for(unsigned role=0;role<9;role++){
  EntryControl c;
  int shows=entryControl(&g,role,&c);
  assert(shows==(role==1?door:role==3?pill:0));
  if(!shows)continue;
  int l=320,r=0,t=240,b=0,n=0;
  for(int y=0;y<240;y++)for(int x=0;x<320;x++){
   Input tap={0,x,y};
   if(!(role==1?tapDoor(&g,tap):tapBottle(tap)))continue;
   if(x<l)l=x;
   if(x>r)r=x;
   if(y<t)t=y;
   if(y>b)b=y;
   n++;
  }
  assert(n==(r-l+1)*(b-t+1)&&l+r==2*c.x&&t+b==2*c.y);
  printf("%u %u %d %d %d %d %d %d %d %.9g %.9g",state,role,c.x,c.y,l,t,r,b,ENTRY_FOCAL,c.fill,c.gain);
  for(int i=0;i<3;i++)for(int j=0;j<4;j++)printf(" %.9g",c.view[i][j]);
  putchar('\n');
 }
}
int main(void){
 (void)setup;(void)update;
 for(unsigned i=0;i<15;i++)test(i,i<6,i<2);
 return 0;
}
'''

def host():
    with tempfile.TemporaryDirectory(dir=I,prefix='check_') as name:
        source=Path(name)/'check.c'
        exe=source.with_suffix('.exe')
        source.write_text(HOST)
        nds=N/'source_playable'
        subprocess.run(['gcc','-Wall','-Wextra','-Werror','-std=c11','-O2',
                        '-I'+str(P),'-I'+str(nds),source,nds/'play_session.c',
                        N/'source_items_v15/gameplay_core.c','-o',exe],
                       cwd=name,env=dict(os.environ,TEMP=name,TMP=name,TMPDIR=name),check=True)
        out=subprocess.check_output([exe],cwd=name)
    return np.fromstring(out.decode(),sep=' ').reshape(-1,23)

def assets(file):
    with file.open('rb') as stream:
        magic,maps,groups,num=struct.unpack('<4s3I',stream.read(16))
        assert magic==b'EXT5'
        textures=[]
        for _ in range(maps):
            w,h=struct.unpack('<HH',stream.read(4))
            y,x=np.indices((h,w))
            order=(y//8*(w//8)+x//8)*64
            for j in range(3):order+=(((x>>j)&1)+2*((y>>j)&1))<<(2*j)
            raw=np.fromfile(stream,'<u2',w*h)[order].astype(int)
            texture=np.stack([((raw>>s)&31)*255//31 for s in (11,6,1)]+[(raw&1)*255],axis=-1)
            textures.append(texture.astype('u1'))
        draws=np.fromfile(stream,'<u4',3*groups).reshape(-1,3)
        vertices=np.fromfile(stream,'<i2',8*num).reshape(-1,8)
        assert not stream.read() and draws[:,2].sum()==num
        offset=0
        result=[]
        for role,tex,n in draws:
            v=vertices[offset:offset+n]
            offset+=n
            if role not in (1,3):continue
            result.append((role,v[:,:3]/1024,v[:,4:6]/2048,v.view('u1')[:,12:16]/255,textures[tex]))
        return result

def marker(name):
    source=(P/'build/type.h').read_text()
    def values(suffix):
        data=re.search(r'\b'+name+suffix+r'\[\]=\{([^}]*)',source)[1]
        return np.fromstring(data,dtype='u4',sep=',')
    rows=values('Rows').reshape(-1,3)
    pixels=values('Data')
    sprite=np.zeros((len(rows),len(rows),3),'u1')
    for j,(lo,hi,pos) in enumerate(rows):
        for i in range(3):
            sprite[j,lo:hi,i]=(pixels[pos:pos+hi-lo]>>(24-8*i))&255
    return sprite

def render(groups,view):
    rgb=np.zeros((240,400,3),'u1')
    depth=np.zeros((240,400),float)
    owner=np.full((240,400),-1,'i')
    role,x,y=view[1:4].astype(int)
    left,top,right,bottom=view[4:8]
    focal,fill,gain=view[8:11]
    matrix=view[11:].reshape(3,4)
    count=0
    for part,points,uv,rgba,tex in groups:
        if role!=part:continue
        position=points@matrix[:,:3].T+matrix[:,3]
        position[:,2]*=-1
        assert 64<position[:,2].min()<position[:,2].max()<640
        position[:,0]+=(x-160)*position[:,2]/focal
        position[:,1]+=(120-y)*position[:,2]/focal
        projected=position[:,:2]/position[:,2,None]*[focal,-focal]+[160,120]
        assert np.all(projected>=[left,top]) and np.all(projected<=[right,bottom]),(
            role,projected.min(0),projected.max(0),view[4:8])
        color=np.rint(((1-fill)*rgba+fill*.5)*gain*.5*255)/255
        v=np.column_stack([position,uv,color*2])
        raster(rgb,depth,owner,count,v,np.arange(len(v),dtype='i'),tex,0,float(focal),64.,640.,
               np.array([255]*3+[0]*3,'u1'),None)
        count+=len(v)//3
    assert count==(160 if role==1 else 596)
    graded=np.rint(np.floor(rgb[:,40:360].astype(float)*7/255)*255/7).astype('u1')
    owner=owner[:,40:360]
    yy,xx=np.where(owner>=0)
    assert abs(xx.min()+xx.max()+1-2*x)<=4 and abs(yy.min()+yy.max()+1-2*y)<=4
    area=len(xx)
    visible=int((graded.max(2)>0).sum())
    assert area>(12800 if role==1 else 3000) and visible>.92*area,(role,visible,area)
    if role==1:
        # Both door banks have a separate handle following the first 80 tris.
        assert np.sum(owner>=80)>25
        assert np.sum((owner>=80)&(graded.max(2)>72))>10
    else:
        # The white label and the orange plastic must both remain visible.
        assert np.sum(graded.min(2)>145)>400
        assert np.sum(graded[:,:,0].astype(int)-graded[:,:,2]>72)>200
    return graded,owner,dict(touch=list(map(int,view[4:8])),pixels=area,visible=visible,
                             bounds=[int(a) for a in (xx.min(),yy.min(),xx.max(),yy.max())])

def main():
    rows=host()
    assert len(rows)==8
    files=[P/'romfs/bath_fx.bin',P/'romfs/hall_fx.bin']
    meshes=[assets(file) for file in files]
    results={}
    for state,name in enumerate(['bath','bottle','retry','last','double','hall']):
        im=np.zeros((240,320,3),'u1')
        controls={}
        poses=rows[rows[:,0]==state]
        for row in poses:
            pixels,owner,measurement=render(meshes[state==5],row)
            assert not np.any(im[owner>=0])
            im[owner>=0]=pixels[owner>=0]
            controls[int(row[1])]=measurement
        assert not np.any(im[:15]) and not np.any(im[-15:])
        if state==0:pair=im.copy()
        if state==1:assert np.array_equal(pair,im)
        if state==2:solo=im.copy()
        if state in (3,4):assert np.array_equal(solo,im)
        selected=poses[1 if state==1 else 0]
        x,y=selected[2:4].astype(int)
        sprite=marker('backroom' if state==1 else 'door')
        radius=len(sprite)//2
        box=im[y-radius:y+radius,x-radius:x+radius]
        mask=sprite.max(2)>0
        box[mask]=sprite[mask]
        Image.fromarray(im).save(I/(name+'.png'))
        results[name]=controls
    report=dict(inputs={f.name:hashlib.sha256(f.read_bytes()).hexdigest() for f in
                 [*files,P/'entry_controls.h',P/'entrance_draw.h',P/'input_ui.h',P/'build/type.h']},
                states=results,hidden_states=9)
    (P/'build/entry_controls.json').write_text(json.dumps(report,indent=2)+'\n')
    print('Entry controls, 15 states including paused, retry and automatic transitions',results['bath'],results['hall'])

if __name__=='__main__':main()
