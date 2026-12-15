"""Prove each removed triangle misses the entire tilted LCD in both eyes."""
import ctypes as ct
import re,sys,math
from pathlib import Path
import numpy as np

P=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(P))
import draw_ranges

def check():
    text=(P/'build/draw_ranges.h').read_text()
    source,stats=draw_ranges.generate()
    assert text==source+draw_ranges.bounds()
    dll=ct.CDLL(str(P/'build/vis.dll'))
    dll.coords.argtypes=[ct.c_void_p,ct.c_void_p]
    dll.coords.restype=None
    _,batches,xyz,index,lenses,names=draw_ranges.table()
    assert len(names)==18
    totals={}
    for cam,name in zip(lenses,names):
        rows=re.findall(r'\{(\d+),(\d+)\}',text.split('['+name+']={')[1].split(' },')[0])
        assert rows
        rejected=[]
        for (offset,n),(_,flags,actor,size,first) in zip(rows,batches.tolist()):
            lo,hi=int(offset),int(offset)+int(n)
            assert lo%6==0 and hi%3==0 and 0<=lo<=hi<=size
            if lo==0 and hi==size:continue
            assert actor in (0,18) and not flags&0x7ffffff8
            rejected.extend([index[first:first+lo],index[first+hi:first+size]])
        ids=np.concatenate(rejected).reshape(-1,3)
        assert len(ids)==sum(stats[name])
        # Independent engine axes in single precision. Each of these planes
        # encloses all zooms >= .999, all shake values between +/- .051
        # and stereo displacement <= 1.5 * abs(focus - depth) / depth.
        axes=np.empty((3,3),'f')
        camera=cam.astype('f')
        dll.coords(camera.ctypes.data,axes.ctypes.data)
        x,y,z=((xyz-cam[:3])@axes.T).T
        k=.999*120/math.tan(math.radians(cam[6]/2))
        w=200*z+(200*.051+1.5)*abs(z)+15
        h=120*z+120*.051*abs(z)
        outside=np.zeros(len(ids),bool)
        for slack in (-z, k*x-w, -k*x-w, k*y-h, -k*y-h):
            outside|=(slack[ids]>.001).all(1)
        assert outside.all(),(name,len(ids),np.count_nonzero(~outside))
        totals[name]=len(ids)
    return totals

if __name__=='__main__':print(check())
