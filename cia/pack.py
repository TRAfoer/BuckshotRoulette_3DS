"""Build the HOME Menu CBMD and the installable standalone application from the current ELF."""
from pathlib import Path
import hashlib,struct,json,subprocess,os,sys
HERE=Path(__file__).resolve().parent
os.chdir(HERE)
ROOT=HERE.parent
sys.path.insert(0, str(ROOT))
from workspace_paths import CIA_TOOLS
OUT=HERE/'out'
W=HERE/'work/facing'
BUILD=ROOT/'build'
CIA=BUILD/'BuckshotRoulette_R35.cia'
digest=lambda b:hashlib.sha256(b).hexdigest()
def pad(size,n=64):return (size+n-1)//n*n
def lz11(s):
    out=bytearray(struct.pack('<I',17+len(s)*256))
    cursor=0
    while cursor<len(s):
        mark=len(out)
        out.append(0)
        for bit in range(7,-1,-1):
            if cursor>=len(s):break
            lo=max(0,cursor-4096)
            at=s.rfind(s[cursor:cursor+3],lo,cursor)
            if at<0 or cursor+3>len(s):
                out.append(s[cursor]);cursor+=1
                continue
            n=3
            limit=min(0x10110,len(s)-cursor)
            while n<limit and s[at+n]==s[cursor+n]:n+=1
            delta=cursor-at-1
            out[mark]|=1<<bit
            if n<=16:out.extend(((n-1)<<12|delta).to_bytes(2,'big'))
            elif n<=272:out.extend(((n-17)<<12|delta).to_bytes(3,'big'))
            else:out.extend((0x10000000|(n-273)<<12|delta).to_bytes(4,'big'))
            cursor+=n
    return bytes(out)

def decompress(src):
    assert src[0]==17
    n=int.from_bytes(src[1:4],'little')
    out=bytearray();i=4
    while len(out)<n:
        bits=src[i];i+=1
        for m in [128,64,32,16,8,4,2,1]:
            if len(out)==n:break
            if bits&m:
                flag=src[i]>>4
                k=[3,4][flag] if flag<2 else 2
                token=int.from_bytes(src[i:i+k],'big');i+=k
                count=token>>12
                if flag==0:count+=17
                elif flag==1:count=(count&65535)+273
                else:count+=1
                d=(token&4095)+1
                assert d<=len(out)
                for _ in range(count):out.append(out[-d])
            else:
                out.append(src[i]);i+=1
    assert len(out)==n and not any(src[i:])
    return bytes(out)

def cbmd():
    g=(OUT/'banner.cgfx').read_bytes()
    w=(OUT/'banner.bcwav').read_bytes()
    assert g[:4]==b'CGFX' and len(g)<=0x80000 and w[:4]==b'CWAV'
    assert struct.unpack_from('<I',w,12)[0]==len(w)
    compressed=lz11(g)
    start=pad(0x88+len(compressed),16)
    s=bytearray(start)
    struct.pack_into('<4sII',s,0,b'CBMD',0,0x88)
    struct.pack_into('<I',s,0x84,start)
    s[0x88:0x88+len(compressed)]=compressed
    assert decompress(s[0x88:])==g
    data=bytes(s)+w
    (OUT/'banner.bnr').write_bytes(data)
    return data

def u(s,pos,n=4):return int.from_bytes(s[pos:pos+n],'little')
def verify():
    src=CIA.read_bytes()
    head=pad(u(src,0))
    ticket=head+pad(u(src,8))
    tmd=ticket+pad(u(src,12))
    offset=tmd+pad(u(src,16))
    cxi=src[offset:offset+u(src,24,8)]
    assert cxi[256:260]==b'NCCH' and len(cxi)==u(cxi,260)*512
    assert u(cxi,280,8)==0x000400000db72300 and u(cxi,264,8)==u(cxi,280,8)
    assert digest(cxi)==src[tmd+0xb04+16:tmd+0xb04+48].hex()
    assert u(cxi,0x18d,1)&2 and u(cxi,0x18f,1)&4
    assert digest(cxi[512:512+u(cxi,0x180)])==cxi[0x160:0x180].hex()
    start=u(cxi,0x1a0)*512
    h=cxi[start:start+512]
    assert digest(h)==cxi[0x1c0:0x1e0].hex()
    start+=512
    parts={}
    for i in range(10):
        key=h[16*i:16*i+8].rstrip(b'\0').decode()
        if not key:continue
        a=start+u(h,16*i+8);n=u(h,16*i+12)
        s=cxi[a:a+n]
        assert digest(s)==h[480-32*i:512-32*i].hex()
        if key=='banner':assert s==(OUT/'banner.bnr').read_bytes()
        if key=='icon':assert s==(W/'wounded.smdh').read_bytes()
        parts[key]=dict(bytes=n,sha256=digest(s))
    assert {'banner','icon','.code'}<=parts.keys()
    for p in (ROOT/'romfs').iterdir():
        if p.is_file():assert p.read_bytes() in cxi,p.name
    (OUT/'game.cxi').write_bytes(cxi)
    result=dict(title_id=f'{u(cxi,280,8):016X}',bytes=len(src),sha256=digest(src),cxi=digest(cxi),
              elf=digest((ROOT/'work/runtime.elf').read_bytes()),exefs=parts,
              romfs={p.name:digest(p.read_bytes()) for p in sorted((ROOT/'romfs').iterdir()) if p.is_file()},
              cgfx=json.loads((OUT/'animation.json').read_bytes()),audio=digest((OUT/'banner.bcwav').read_bytes()))
    (BUILD/'cia_R35.json').write_text(json.dumps(result,indent=2)+'\n')
    print(result['title_id'],len(src),result['sha256'],list(parts))
if __name__=='__main__':
    cbmd()
    manifest=json.loads((BUILD/'manifest.json').read_bytes())
    for p in (ROOT/'romfs').iterdir():
        if p.is_file():assert digest(p.read_bytes())==manifest[p.name]['sha256']
    arg=lambda p:Path(os.path.relpath(p,HERE)).as_posix()
    subprocess.run([str(CIA_TOOLS/'makerom.exe'),'-f','cia','-target','t','-rsf','home.rsf','-elf',arg(ROOT/'work/runtime.elf'),
        '-icon',arg(W/'wounded.smdh'),'-banner','out/banner.bnr','-exefslogo','-DAPP_ROMFS='+arg(ROOT/'romfs'),
        '-o',arg(CIA)],check=True)
    verify()
