"""Check retained triangle order, positions, UVs, colour and material boundaries byte-for-byte."""
from pathlib import Path
import numpy as np
import hashlib,json
P=Path(__file__).resolve().parents[1]
B=P/'build'
def read(p):
    return json.loads(p.read_bytes())
def assets(root):
    info=read(root/'build/stock_detail.json')
    blob=(root/'romfs/stock.bin').read_bytes()
    assert hashlib.sha256(blob).hexdigest()==info['sha256']
    v=np.frombuffer(blob,dtype='V16',count=info['vertices'])
    ix=np.frombuffer(blob,dtype='<u2',offset=info['index_offset']).astype(int)-info['base']
    assert ix.min()>=0 and ix.max()<len(v)
    return info,v[ix]
old,a=assets(P/'work/r33-baseline')
# R35 retessellates two props. Check R34 against its untrimmed source,
# then verify every unaffected part still has the original packed records.
base=P/'work/r34-baseline'
new,b=assets(base)
log=read(base/'build/stock_trim.json')
current_info,records=assets(P)
assert old['source']==new['source']==log['source']
assert new['sha256']==log['stock'] and new['bytes']<old['bytes']
assert len(log['items'])==len(new['items'])==9
for level,name in enumerate(('table','focus')):
    live=iter(current_info["levels"][level])
    original=iter(old['levels'][level])
    trimmed=iter(new['levels'][level])
    for before,after,audit in zip(old['items'],new['items'],log['items'],strict=True):
        assert before['name']==after['name']==audit['name']
        seen=kept=0
        for s in audit['levels'][name]:
            i,n,scale=next(original)
            j,m,current=next(trimmed)
            assert scale==current and n==3*s['raw'] and m==3*s['kept']
            mask=np.ones(n//3,bool)
            mask[s['removed']]=False
            assert len(s['removed'])==(n-m)//3
            assert a[i:i+n].reshape(-1,3)[mask].tobytes()==b[j:j+m].tobytes()
            off,count,units=next(live)
            if before['name'] not in ('beer','magnifying glass'):
                assert units==current and count==m
                assert b[j:j+m].tobytes()==records[off:off+count].tobytes()
            seen+=n//3
            kept+=m//3
        assert seen==before[name] and kept==after[name] and 0<kept<=seen
    assert next(original,None) is next(trimmed,None) is None
    print(name,sum(item[name] for item in old['items']),'->',sum(item[name] for item in new['items']))
print('Retained R34 records match R33. All seven unchanged props in the current build match R34.')
