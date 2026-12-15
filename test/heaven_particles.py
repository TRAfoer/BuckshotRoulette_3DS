"""Exercise the actual CPU emitter, then match its 3D centres to the Old 3DS stereo capture."""
import hashlib
import json
import os
import subprocess
import tempfile
from pathlib import Path
if __package__:from .fixture_paths import input_file
else:from fixture_paths import input_file

import numpy as np
from PIL import Image
from loss_stereo import B, D, HEAVEN, P, read, sha

PROBE = r'''
#include <assert.h>
#include <math.h>
#include <stdio.h>
#include <string.h>
typedef union { struct {float w,z,y,x;}; float c[4]; } Row;
typedef struct {Row r[4];} C3D_Mtx;
typedef struct {short pos[4],uv[2]; unsigned char color[4];} Vertex;
#define Mtx_Identity(m) memset(m,0,sizeof *(m))
#include "build/heaven.h"
#include "heaven_dust.h"
MATRIX_CODE
static HeavenCloud cloud, restarted;
static Vertex v[HV_FX_LIMIT*6], other[HV_FX_LIMIT*6];
int main(void){
 const unsigned pan=60+HEAVEN_PAN_TICKS, fly=pan+HEAVEN_IDLE_TICKS;
 printf("S %u %u %u %u %u %u\n",pan,fly,HV_FX_END,HV_FX_LIMIT,
        (unsigned)sizeof cloud,(unsigned)sizeof v+HV_FX_LIMIT*24*2);
 for(unsigned tick=60; tick<fly+HEAVEN_FLY_TICKS; tick++){
  C3D_Mtx m;
  if(tick<pan)heavenMatrix(&m,heavenPan,tick-60,HEAVEN_PAN_TICKS);
  else if(tick<fly)heavenMatrix(&m,heavenIdle,tick-pan,HEAVEN_IDLE_TICKS);
  else heavenMatrix(&m,heavenFly,tick-fly,HEAVEN_FLY_TICKS);
  heavenDustFrame(&cloud,v,&m,tick);
  assert(cloud.visible<HV_FX_LIMIT);
  if(tick%7==0){
   memset(&restarted,0,sizeof restarted);
   heavenDustFrame(&restarted,other,&m,tick);
   assert(cloud.visible==restarted.visible);
   assert(!memcmp(v,other,sizeof(Vertex)*6*cloud.visible));
  }
  printf("N %u %u\n",tick,cloud.visible);
  for(unsigned i=0;i<cloud.visible;i++){
   const short *p=v[i*6].pos;
   assert(-p[2]>=1254 && -p[2]<=19098);
   if(tick<=310) printf("P %u %d %d %d\n",tick,p[0]-HV_FX_RADIUS,p[1],-p[2]);
  }
 }
 return 0;
}
'''


def probe():
    code = (P/'heaven.h').read_text(encoding='utf8')
    camera = code[code.index('static float heavenSample('):code.index('static float heavenValue(')]
    with tempfile.TemporaryDirectory(dir=P/'intermediate') as td:
        src, exe = Path(td)/'probe.c', Path(td)/'probe.exe'
        src.write_text(PROBE.replace('MATRIX_CODE', camera), encoding='utf8')
        env = dict(os.environ, TEMP=td, TMP=td, TMPDIR=td)
        subprocess.run(['gcc','-std=c11','-O2','-I',str(P),str(src),'-o',str(exe),'-lm'],
                       cwd=P, env=env, check=True)
        lines = subprocess.check_output([str(exe)], cwd=P, env=env, text=True).splitlines()
    pan,fly,end,limit,heap,linear = map(int,lines[0].split()[1:])
    points, counts = {}, {}
    for line in lines[1:]:
        kind, *data = line.split()
        t,*values = map(int,data)
        if kind=='N':
            counts[t] = values[0]
        else:
            points.setdefault(t,[]).append(values)
    stages = {}
    for name,lo,hi in [('pan',60,pan),('idle',pan,fly),('fly',fly,fly+end)]:
        group = np.array([counts[t] for t in range(lo,hi)])
        stages[name] = [int(group.min()),round(group.mean(),2),int(group.max())]
    last = max(t for t,count in counts.items() if count)-fly
    assert 0<last<end<816 and 50<stages['pan'][2]<limit
    return points, dict(ticks=len(counts),limit=limit,visible_min_mean_max=stages,
                        last_flight_tick=last,cutoff=end,heap_bytes=heap,linear_bytes=linear)


def score(top, points):
    x,y,z = np.array(points,dtype=float).T/512
    focal = 120/np.tan(np.radians(65.5/2))
    u,v = 200+focal*x/z,120-focal*y/z
    inside = (u>6)&(u<394)&(v>4)&(v<236)
    shift = 1.5*(6.25/z-1)
    xx = np.stack((u+shift,u-shift))[:,inside].astype(int)
    yy = v[inside].astype(int)
    # Check exact projected pixel centres on bright sky. Reject spires
    # and flock silhouettes using only the surrounding ring of pixels.
    eye = np.arange(2)[:,None]
    sky = sum((top[eye, yy+dy, xx+dx]>240).astype(int) for dy in (-3,0,3)
              for dx in (-3,0,3) if dx or dy)>=7
    hit = np.count_nonzero((top[eye,yy,xx]==0)&sky,axis=1)
    swap = np.count_nonzero((top[eye,yy,xx[::-1]]==0)&sky[::-1],axis=1)
    return np.array([hit,swap])


def main():
    metadata = read(B/'heaven_dust.json')
    assert metadata['header']==sha(B/'heaven_dust.h')
    for name,digest in metadata['sources'].items():
        assert digest==sha(input_file(P, name))
    assert metadata['emitter']['amount']==1000 and metadata['defaults']['freq']==30
    points, report = probe()
    assert report['cutoff']==metadata['fly_end']
    assert report['heap_bytes']<=24576 and report['linear_bytes']<=34816
    run = read(D/'run.json')
    assert run['sha']==sha(P/'intermediate/loss.3dsx')
    assert run['options']['citra_render_3d']=='side-by-side-full'
    rows = np.asarray(run['loss'])
    rows = rows[(rows[:,3]==HEAVEN)&(rows[:,5]==0)]
    samples = []
    for key,(_,_,_,digest) in run['captures'].items():
        f = int(key)
        valid = rows[(rows[:,0]<=f)&(rows[:,0]>=f-6)]
        if not len(valid) or not 85<=valid[-1,4]<=275:
            continue
        with Image.open(D/f'{f}.png') as image:
            assert hashlib.sha256(image.tobytes()).hexdigest()==digest
            top = np.asarray(image)[240:480,:,1].reshape(240,2,400).transpose(1,0,2)
        # The displayed frame can trail the host trace. Use one shared
        # timestamp for both eyes and compare against the swapped pair.
        matches = [score(top,points[t]) for t in valid[:,4]]
        samples.append(max(matches,key=lambda a:a[0].sum()))
    assert len(samples)>=16
    match, swapped = np.sum(samples,axis=0)
    assert np.all(match>len(samples)*10) and np.all(match>swapped*2), (match,swapped)
    report.update(app=run['sha'],header=metadata['header'],frames=len(samples),
                  matched_pixels=match.tolist(),swapped_pixels=swapped.tolist())
    (B/'heaven_particles.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report))


if __name__=='__main__':
    main()
