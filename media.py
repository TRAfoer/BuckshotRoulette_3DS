from pathlib import Path
import numpy as np,struct,re,sys
P=Path(__file__).resolve().parent
from workspace_paths import N as nds
bank=nds/'nitrofs_independent_layers_release'
out=P/'romfs'
# Keep the 3DS DSP at the source sample rate. Mono halves SD bandwidth.
for k in ([] if {'--sfx-only','--return-only'}&set(sys.argv) else ['menu','techno','room','error','ending']):
 pcm=np.fromfile(bank/'audio'/('music_'+k+'.pcm'),'<i2').reshape(-1,2)
 (pcm.astype('i').sum(1)//2).astype('<i2').tofile(out/(k+'.pcm'))
# MusicManager loads a separate mix of the same batch after a campaign
# death. Read these and the heaven loop directly from the supplied project.
if '--sfx-only' not in sys.argv:
 from source_data import scn
 from export_original_audio import AUDIT,resample_original,safe_pcm16
 import json
 inventory=json.loads((AUDIT/'audio_inventory.json').read_text(encoding='utf-8'))
 sources={name:row for row in inventory['items'] for name in row['aliases']}
 main,heaven=scn('main'),scn('heaven')
 tracks=next(n['props']['trackArray'] for n in main.nodes() if 'trackArray' in n['props'])
 loops={}
 for ref in tracks:
  item=main.internal[ref['SubResource']]['props']
  loops['again'+str(item['correspondingBatchIndex'])]=main.ext[item['audiofile_secondloop']['ExtResource']]['path']
 speaker=next(n['props'] for n in heaven.nodes() if n['path']=='speaker_music')
 loops['heaven']=heaven.ext[speaker['stream']['ExtResource']]['path']
 assert set(loops)=={'again0','again1','again2','heaven'}
 for k,path in loops.items():
  alias=path.removeprefix('res://')
  item=dict(sources[alias],alias=alias)
  assert item['loop'] and item['channels']==2 and item['sample_rate']==44100
  pcm=np.frombuffer(safe_pcm16(resample_original(item,2))[0],'<i2').reshape(-1,2)
  mono=(pcm.astype('i').sum(1)//2).astype('<i2')
  staged=P/'intermediate'/(k+'.pcm.tmp')
  mono.tofile(staged)
  staged.replace(out/(k+'.pcm'))
  print(k,len(mono),'frames',alias)
# Include only the cues used by the native controller.
s=(nds/'source_playable/play_audio_assets.h').read_text()
src=(bank/'audio/soundbank.bin').read_bytes()
sel=[2,3,4,5,6,88,53,*range(125,130),*range(73,80),29,30,31,32,*range(34,44),16,17,84,8,10,11,15,33,65,66,80,81,82,83,85,87,130,131,113,114,115,116,117,118,119,120,121,122,44,45,46,47,49,140,141,142,143,145,146,147]
# Append to the existing bank. Old scenes retain byte-identical clip offsets.
tempo=[18,19,20,21,48,58,68,72,123,124,*range(132,139),144]
balance=[0,14,55,56,57,*range(60,65),67,70,*range(89,98),*range(101,111)]
motion=[69,71,111,112] # main.scn animations 402, 693 and player reaction
returns=[7,50,139] # heaven button, rescue dialogue, show cursor
cues=sorted(sel)+[99,98,100]+tempo+balance+motion+returns
entries={int(index):(int(offset),int(size)) for offset,size,index in
         re.findall(r'\{(\d+)u, (\d+)u, .*?\}, /\* (\d+) ',s)}
assert len(set(cues))==len(cues)==132
payload=bytearray(148*4)
for index in cues:
 offset,n=entries[index]
 assert 4<=n<=len(src)-offset and src[offset+2]<89 and not src[offset+3]
 struct.pack_into('<I',payload,index*4,len(payload))
 payload.extend(src[offset:offset+n])
staged=P/'intermediate/sfx.bin.tmp'
staged.write_bytes(payload)
staged.replace(out/'sfx.bin')
