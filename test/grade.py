from pathlib import Path
import numpy as np
from PIL import Image
import json
p=Path(__file__).resolve().parents[1]
r=p/'build'
scale=np.rint(np.arange(8)*255/7).astype('uint8')
result={}
for k in ['bathroom','corridor','entrance','home','enemy']:
 ref=np.array(Image.open(r/'godot'/(k+'_source.png')).convert('RGB'),float)
 def err(a):return round(float(np.abs(a-ref).mean()),2)
 im=np.asarray(Image.open(r/(k+'_grade.png')))
 old=np.asarray(Image.open(r/(k+'_old.png')))
 print(k,'MAE',err(old),'->',err(im),flush=True)
 assert set(np.unique(im))<=set(scale)
 assert err(im)<.89*err(old)
 result[k]=[err(old),err(im)]
(r/'grade.json').write_text(json.dumps(result,indent=2))
