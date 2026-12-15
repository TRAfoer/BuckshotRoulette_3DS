"""Compare the captured failing R11 run and current verified runs."""
from pathlib import Path
import hashlib,json
import numpy as np
from PIL import Image
P=Path(__file__).resolve().parents[1]
B=P/'build'
old=P/'test/fixtures/r11/build'
raw=lambda p:json.loads(p.read_bytes())
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
history=P/'test/fixtures/r11a'
r11=raw(history/'intermediate/normal_old.json')
assert r11['app']==sha(old/'BuckshotRoulette.3dsx')
assert r11['log']==sha(history/'intermediate/az/r11-normal.log')
assert r11['errors'] and r11['first'][0][0]==5 and '0x0000000C' in r11['first'][0][1]
checks=raw(B/'checks.json')
fixed=raw(B/'screens/normal_faults.json')
assert checks['sha256']==fixed['app']==sha(B/'BuckshotRoulette.3dsx')
assert all(a.split()[1]==b.split()[1] for a,b in zip(r11['switches'],fixed['switches'],strict=True)) and fixed['exited'] and not fixed['errors']
assert checks['guest_errors'] and not any(checks['guest_errors'].values())
prior=raw(old/'table.json')['contacts']
current=raw(B/'table.json')['contacts']
result=dict(r11=r11,current=fixed,errors_by_run=checks['guest_errors'],comparison={})
for k in ('full','sparse'):
 for lcd in ('upper','lower'):
  assert current[k][lcd]>0
 for state in ('off','on'):
  def pixels(d,row):
   return np.asarray(Image.open(d/'screens'/('showcase_%d.png'%row[k][state])).convert('RGB'))
  a=pixels(old,prior)
  b=pixels(B,current)
  result['comparison'][k+'_'+state]=dict(changed_pixels=int(np.any(a!=b,2).sum()))
result.update(contact_pixels=current,sd_zip=sha(B/'BuckshotRoulette_R35_Old3DS_SD.zip'))
print('normal guest memory faults',r11['errors'],'->',fixed['errors'])
print(result['comparison'])
print(checks['guest_errors'])
(B/'abort_regression.json').write_text(json.dumps(result,indent=2)+'\n')
