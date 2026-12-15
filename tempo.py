"""Derive the 60 Hz scene clock from the authored TimeScaleManager and verify cues."""
import hashlib,json,re
from pathlib import Path
from source_data import RAW,scn,path
P=Path(__file__).resolve().parent
scripts=RAW/'scripts'
def script(stem):return (scripts/(stem+'.gd')).read_text(encoding='utf-8-sig')
manager=script('TimeScaleManager')
clip=script('ShotgunShooting')
a,b=map(float,re.search(r'BeginTimeScaleLerp\(([\d.]+), ([\d.]+)\)',clip).groups())
ease=float(re.search(r'ease\(c, ([\d.]+)\)',manager)[1])
node=scn('main').nodes()[34]
assert node['name']=='timescale manager' and 'elapsed += get_process_delta_time()' in manager
duration=round(node['props']['timeScaleLerpDuration']*60)
assert (a,b,ease,duration)==(.2,1.,.4,420)
# Godot ease(x,c) with 0<c<1. Elapsed time here is already scaled.
# Quantize accumulated scene time, never the per-frame increment.
x=0.;ticks=[0]
while x<duration:
 x+=b-(b-a)*(1-x/duration)**(1/ease)
 ticks.append(min(duration,round(x)))
assert all(k<=j<=k+1 for k,j in zip(ticks,ticks[1:]))
spawner,loader=script('ShellSpawner'),script('ShellLoader')
assert 'currentBatchIndex != 0' in spawner and 'shellLoadingSpedUp = true' in script('EndlessMode')
def delays(s):return [round(600*float(z)) for z in re.findall(r'create_timer\(([\d.]+), false\)',s)]
assert [120,300]==delays(spawner.split('play("hide shells")')[1])[:2]
assert delays(loader.split('func LoadShells():')[1])[:8]==[480,120,270,1800,102,192,102,252]
head=P/'build/tempo_keys.h'
head.write_text('#pragma once\n// Generated from the single-player scene and scripts by tempo.py.\n'
 f'enum {{ SLOW_TICKS={duration},SLOW_WALL={len(ticks)-1} }};\n'
 'static const unsigned short sceneAtWall[SLOW_WALL+1]={\n'+
 ''.join(','.join(map(str,ticks[i:i+24]))+',\n' for i in range(0,len(ticks),24))+'};\n')
files=[path('main'),head]+[scripts/(x+'.gd') for x in ('TimeScaleManager','ShotgunShooting','DeathManager','RoundManager','ShellSpawner','ShellLoader','EndlessMode')]
doc=dict(start=a,end=b,ease=ease,scene_ticks=duration,wall_ticks=len(ticks)-1,
         inputs={str(f.relative_to(P.parent).as_posix()):hashlib.sha256(f.read_bytes()).hexdigest() for f in files})
(P/'build/tempo.json').write_text(json.dumps(doc,indent=2)+'\n')
print('Scene clock',duration,'ticks over',len(ticks)-1,'ticks')
