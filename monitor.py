"""Project the original world-space display controls onto the machine's own UVs."""
from pathlib import Path
import json,re
import numpy as np
from PIL import Image,ImageDraw,ImageFont
from source_data import P,N,scn
from full_geometry import find_mesh,load_surface
B=P/'build'
def aperture():
 src=(N/'source_playable/play_machine_geometry.h').read_text()
 def array(key):
  data=src.split('play_machine_surface_'+key,1)[1].split('=',1)[1].split(';',1)[0]
  return np.array(json.loads(re.sub(r',\s*}', '}',data).replace('{','[').replace('}',']').replace('f','')))
 pos=array('world');uv=array('uv')/[2048,512]
 order=array('strip')
 faces=np.stack([order[:-2],order[1:-1],order[2:]],axis=1)
 faces[1::2]=faces[1::2,::-1]
 assert pos.shape==(24,3) and np.allclose(uv,(pos[:,[0,1]].max(0)-pos[:,[0,1]])/np.ptp(pos[:,[0,1]],axis=0),atol=.0011)
 # Separate the emissive film from the quantized glass, behind the bezel.
 return pos+np.array([0,.003,-.010]),uv,faces.reshape(-1)
def glass_tiles(glass):
 # Bake only low-frequency colour from the powered-off surface. No glyphs or
 # scene pixels are drawn from a captured frame at runtime.
 from scipy.spatial.transform import Rotation
 shots=json.loads((P/'support/scene/main.json').read_bytes())['shots']
 cam=next(q for q in shots if q['name']=='health_counter')['socket']
 basis=Rotation.from_euler('YXZ',np.array(cam['rotation_degrees'])[[1,0,2]],degrees=True).as_matrix()
 y,x=np.indices((64,256))
 u=np.clip((x+.5)/256,.044,.956)
 v=np.clip((y+.5)/64,.064,.936)
 world=glass[18]+(glass[13]-glass[18])*(u[...,None]-.038)/.924+(glass[7]-glass[18])*v[...,None]
 p=(world-cam['position'])@basis
 xy=[200,120]+p[:,:,:2]/(-p[:,:,2:])*[120,-120]/np.tan(np.deg2rad(cam['fov']*.5))
 img=np.asarray(Image.open(B/'godot/health_counter_source.png').convert('RGB'))
 rgb=img[xy[:,:,1].astype(int),xy[:,:,0].astype(int)]
 med=np.median(rgb.reshape(8,8,32,8,3),axis=(1,3)).astype(int)
 # The GPU's seven thresholds are the upper edges of the quantisation bins.
 r,g,b=((np.clip(med+8,0,255))>>3).transpose(2,0,1)
 return ((r<<11)|(g<<6)|(b<<1)|1).tolist()

def matrix_label(code,key,f,x,y,sx,sy,align):
 """One row takes two bytes at this projection. Keep each glyph's advance."""
 letters='ABCDEFGHIJKLMNOPQRSTUVWXYZ !'
 height=round(sum(f.getmetrics())*sy)
 top=round(y-height/2)
 widths=[]
 rows=[]
 for ch in letters:
  advance=f.getlength(ch)
  width=round(sx*advance)
  assert 0<width<=16 and 0<height<=24
  a=Image.new('L',(round(advance),sum(f.getmetrics())))
  ImageDraw.Draw(a).text((0,0),ch,255,font=f)
  bits=np.zeros((height,16),dtype=np.uint8)
  bits[:,:width]=np.asarray(a.resize((width,height),Image.Resampling.LANCZOS))>=58
  rows.append(np.packbits(bits,axis=1,bitorder='little').tolist())
  widths.append(width)
 def literal(a):return json.dumps(a,separators=(',',':')).replace('[','{').replace(']','}')
 code.append(f'static const unsigned char {key}[28][{height}][2]='+literal(rows)+';')
 code.append(f'static const unsigned char {key}Widths[28]='+literal(widths)+';')
 code.append(f'static const PanelFont {key}Font={{{round(x)},{top},{align},{height},{key}Widths,&{key}[0][0][0]}};')
 return [round(x),top,widths,align]

def generate():
 main=scn('main');nodes=main.nodes()
 root='tabletop parent/main tabletop/health counter/health counter ui parent/'
 lookup={r['path']:r for r in nodes};world={}
 for path,v in lookup.items():
  t=v['props'].get('transform',{}).get('data')
  m=np.eye(4)
  if t:m[:3,:3],m[:3,3]=np.reshape(t[:9],(3,3)),t[9:]
  world[path]=world.get(path.rpartition('/')[0],np.eye(4))@m
 glass=aperture()[0]-[0,.003,-.010]
 def pixel(pos):return (glass[:,[0,1]].max(0)-pos[...,:2])*[256,64]/np.ptp(glass[:,[0,1]],axis=0)
 def plane(path,translation=None):
  m=find_mesh('res://scenes/main.tscn',path)
  v=load_surface(m,0);a=world[path]
  assert np.allclose(a[:3,3],m['world_transform'][9:],atol=1e-5)
  if translation is not None:
   a=a.copy()
   a[:3,3]=(world[path.rpartition('/')[0]]@np.r_[translation,1])[:3]
  pts=pixel(v['positions']@a[:3,:3].T+a[:3,3])
  return np.rint(np.r_[pts.min(0),pts.max(0)]).astype(int).tolist()
 digits=[];fault=[];strokes=[];names=[];timing=[]
 def literal(a):return json.dumps(a,separators=(',',':')).replace('[','{').replace(']','}')
 code=['#pragma once','typedef struct {short l,t,r,b;} PanelBox;']
 code.append('typedef struct {short x,y,align,height;const unsigned char *widths,*bits;} PanelFont;')
 code.append('static const unsigned short glassTiles[8][32]='+literal(glass_tiles(glass))+';')
 for side in ['player','dealer']:
  branch=root+'health UI_'+side+' side/'
  slots=nodes[20]['props']['symbolArray_'+('enemy' if side=='dealer' else side)]
  paths=[p['NodePath'].removeprefix('../../') for p in slots[1:]]
  assert len(paths)==6 and paths[0]==branch+'symbol_'+side+'1'
  digits.append([plane(p) for p in paths])
  fault.append([plane(p+'/'+p.split('/')[-1]+' skull') for p in paths[:2]])
  strokes.append([plane(p) for p in lookup if p.startswith(branch+'lines') and lookup[p]['type']=='MeshInstance3D'])
  path=branch+'text_'+side
  attr=lookup[path]['props'];m=world[path]
  assert main.ext[attr['font']['ExtResource']]['path'].endswith('DOTMATRI.TTF')
  px=attr.get('pixel_size',.005);f=ImageFont.truetype(str(P/'intermediate/type/matrix.font'),attr['font_size'])
  sx,sy=np.abs(pixel(m[:3,3]+px*(m[:3,0]+m[:3,1]))-pixel(m[:3,3]))
  x,y=pixel(m[:3,3])
  names.append(matrix_label(code,side+'Name',f,x,y,sx,sy,attr['horizontal_alignment']))
  lib=next(v for p,v in lookup.items() if p.startswith(paths[0]+'/animator_'))['props']['libraries']['']['SubResource']
  anim=main.internal[lib]['props']['_data']['flicker digit']['SubResource']
  key=main.internal[anim]['props']['tracks/0/keys']
  assert key['values']==[0,1,0]
  timing.append([round(x*60) for x in key['times']['data']])
 assert timing[0]==timing[1]==[0,18,36]
 error=[plane('health counter main1/main counter/health counter parent/health counter error_'+k) for k in ['player','dealer']]
 for name,typ,a in [('chargeBoxes[2][6]','PanelBox',digits),('brokenBoxes[2][2]','PanelBox',fault),
                    ('panelRules[2][2]','PanelBox',strokes),('divider','PanelBox',plane(root+'health UI_dividing line')),
                    ('panelFault[2]','PanelBox',error)]:
  code.append('static const '+typ+' '+name+'='+literal(a)+';')
 plate=root+'round indicator parent'
 lp=plate+'/round indicator'
 light=main.internal[nodes[570]['props']['libraries']['']['SubResource']]['props']['_data']['round blinking']
 key=main.internal[light['SubResource']]['props']['tracks/0/keys']
 assert [round(60*v) for v in key['times']['data']]==[0,18,36]
 assert [v['data'][3] for v in key['values']]==[0,1,0]
 slots=[main.internal[nodes[i]['props']['roundArray'][0]['SubResource']]['props'] for i in (8,9,10)]
 assert [a['indicatorNumber'] for a in slots if a['showingIndicator']]==[1,2,3]
 lamps=[plane(lp,p['data']) for p in nodes[11]['props']['roundIndicatorPositions'][1:]]
 code.append('static const PanelBox roundFrame='+literal(plane(plate))+',roundLamp[3]='+literal(lamps)+';')
 for name,w,h in [('rounds',120,70),('endless',120,70),('lamp',14,12),('charge',20,32),('broken',20,32),('corrupt',128,64)]:
  im=Image.open(P/f'intermediate/ui/{name}.png').convert('RGBA')
  a=np.asarray(im.getchannel('A').resize((w,h),Image.Resampling.LANCZOS))
  code.append(f'static const unsigned char panel_{name}[{h}][{w}]='+literal(a.tolist())+';')
 (B/'monitor.h').write_text('\n'.join(code)+'\n')
 ref=dict(rings=plane(plate),lamps=lamps,names=names,slots=digits,skulls=fault,divider=plane(root+'health UI_dividing line'),error=error,blink=timing[0])
 (B/'monitor.json').write_text(json.dumps(ref,indent=2))
 print(ref)
if __name__=='__main__':generate()
