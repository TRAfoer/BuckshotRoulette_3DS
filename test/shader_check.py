"""Read the actual DVLB used at boot. The straight-line shader should fill each exported vector exactly once."""
from pathlib import Path
import struct,sys
folder=Path(sys.argv[1]) if len(sys.argv)>1 else Path('build')
b=(folder/'mesh.shbin').read_bytes()
assert b.startswith(b'DVLB')
def u(off):return struct.unpack_from('<I',b,off)[0]
dvlp=8+4*u(4)
dvle=u(8)
assert b[dvlp:dvlp+4]==b'DVLP' and b[dvle:dvle+4]==b'DVLE'
code=dvlp+u(dvlp+8)
ops=dvlp+u(dvlp+16)
requested={}
for j in range(u(dvle+44)):
 kind,reg,mask=struct.unpack_from('<HHB',b,dvle+u(dvle+40)+8*j)
 requested[reg]=mask
seen={k:0 for k in requested}
for pc in range(u(dvle+8),u(dvle+12)):
 word=u(code+4*pc)
 opcode=word>>26
 if opcode==0x22:break
 assert opcode in [0,2,8,19],(pc,hex(word))
 reg=(word>>21)&31
 if reg>=16:continue
 mask=u(ops+8*(word&127))&15
 mask=int(f'{mask:04b}'[::-1],2)
 assert not seen[reg]&mask,('duplicate write',reg,pc)
 seen[reg]|=mask
print('DVLE outputs',requested,'actual writes',seen,flush=True)
assert seen==requested,'not all DVLE lanes populated on hardware path'
if (folder/'BuckshotRoulette.3dsx').is_file():assert b in (folder/'BuckshotRoulette.3dsx').read_bytes()

