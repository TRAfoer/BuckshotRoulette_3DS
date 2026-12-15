"""An emulated frame is not a success if Azahar serviced an unmapped read."""
import hashlib,json,re
from pathlib import Path
FAULT=re.compile(rb'UnmappedAccess|unmapped (?:Read|Write)|HW\.Memory <(?:Error|Critical)>|Data Abort',re.I)

def check(log,app,report):
 data=log.read_bytes()
 errors=[];banks=[]
 for line in data.splitlines():
  if b'R24BANK ' in line and b' released ' in line:
   banks.append(line.decode(errors='replace').split(': ')[-1])
  if FAULT.search(line):
   errors.append((len(banks),line.decode(errors='replace')))
 summary=dict(app=hashlib.sha256(app.read_bytes()).hexdigest(),
              log=hashlib.sha256(data).hexdigest(),switches=banks,
              errors=len(errors),first=errors[:1],exited=b'Process 11 exiting' in data)
 report.write_text(json.dumps(summary,indent=2)+'\n')
 print('Guest memory errors',len(errors),'bank transitions',len(banks))
 if errors:raise AssertionError(f'{len(errors)} guest memory faults, first after {errors[0][0]} transitions: {errors[0][1]}')
 assert summary['exited'] and banks,'Missing execution evidence'
 return 0
if __name__=='__main__':
 import sys
 check(*map(Path,sys.argv[1:]))

