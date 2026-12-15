"""Fit only the four recesses to the uncovered Godot home view, with lamps off."""
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import numpy as np
from PIL import Image
from scipy.ndimage import binary_dilation
from scipy.sparse import csr_matrix

P = Path(__file__).resolve().parent
D = P/'intermediate/color_ref'

def project(vertices, records):
    # The same camera as color_reference.gd. Omit the lowered lids. The
    # physical LEDs still write depth but never receive our fit.
    os.environ['R3_MAPS'] = '1'
    import test_walk as w
    import lenses
    cam = lenses.sockets['HOME']
    basis = np.empty((3,3),'f')
    w.app.coords(cam.ctypes.data,basis.ctypes.data)
    raw = vertices.view('<i2')
    xyz = raw[:,:3]*w.step
    view = np.column_stack([(xyz-cam[:3])@basis.T,raw[:,4:6]*w.uvstep,vertices[:,12:]/255.])
    rgb = np.zeros((240,400,3),'u1')
    depth = np.zeros((240,400))
    owner = np.full((240,400),-1,'i')
    hit = np.full((240,400,12),-1.,'f')
    te = np.asarray([255,255,255,0,0,0],'u1')
    f = 120/math.tan(float(cam[6])*math.pi/360)
    for i,(tex,flags,actor,idx) in enumerate(records):
        if actor in (2,3,4,5,6,7,8,9,10,11,18) or flags&24:
            continue
        w.raster(rgb,depth,owner,i*100000,view,idx.astype('i'),w.tex[tex],
                 int(flags),f,w.near,w.far,te,hit)
    belongs = np.asarray([bool(flags&4) for _,flags,_,_ in records])
    mask = (owner>=0) & belongs[owner//100000]
    return mask,hit,rgb

def source():
    refs = json.loads((P/'build/surface_colors.json').read_bytes())['captures']
    def read(name):
        file = D/(name+'.png')
        assert sha256(file.read_bytes()).hexdigest()==refs[name]
        with Image.open(file) as im:
            return np.asarray(im.convert('RGB'))
    off,on = read('home_off'),read('home_on')
    return off,~binary_dilation((off!=on).any(2),iterations=1)

def calibrate(vb,pool,pieces,count):
    # Each vertex occurs in up to four route packets. Write the result once
    # in vertex space instead of repeatedly multiplying its RGB per packet.
    arrays = [np.searchsorted(pool,idx) for _,flags,actor,idx in pieces if flags&4]
    slots = np.unique(np.concatenate(arrays))
    others = np.concatenate([idx for _,flags,actor,idx in pieces if not flags&4])
    assert not np.intersect1d(pool[slots],others).size
    records = [(t,f,a,np.searchsorted(pool,idx)) for t,f,a,idx in pieces[:count]]
    mask,hit,_ = project(vb,records)
    ref,no_lamps = source()
    use = mask & no_lamps & (hit[:,:,0]>=0)
    assert int(use.sum())>23000
    h = hit[use]
    ids = h[:,:3].astype(int)
    assert np.isin(ids,slots).all()
    # Estimate incident light in linear TEV coordinates. The references
    # have already passed the seven thresholds. Aim inside the observed
    # interval, and downweight isolated bright highlights and silhouette noise.
    target = ref[use].astype(float)
    # The lit-band target (+24) and shadow target (+15) minimize the
    # quantized RGB error on the exposed surfaces while remaining in band.
    target = np.minimum(target,109)+np.where(target>0,24.,15.)
    samples = csr_matrix((h[:,3:6].astype(float).ravel(),
                          np.searchsorted(slots,ids).ravel(),
                          np.arange(0,len(h)*3+1,3)),shape=(len(h),len(slots)))
    tex = 2.*h[:,6:9].astype(float)/255
    # Neighbour regularisation uses each original face once. This also
    # covers backs and edges seen only by the secondary camera.
    triangles = np.searchsorted(slots,np.unique(np.concatenate(arrays).reshape(-1,3),axis=0))
    edges = (triangles.ravel(),np.roll(triangles,1,axis=1).ravel())
    graph = csr_matrix((np.ones(triangles.size),edges),shape=(len(slots),len(slots)))
    graph = graph + graph.T
    degree = np.maximum(1,graph.sum(axis=1).A)
    prior = vb[slots,12:15].astype(float)
    light = prior.copy()
    for _ in range(32):
        error = target-(samples@light)*tex
        weight = np.minimum(1.,32./(np.abs(error)+.01))
        correction = samples.T@(weight*error*tex)
        adjacent = (graph@light)/degree
        light += .85*(correction+.32*(adjacent-light)+.20*(prior-light))/(samples.T@(weight*tex**2)+.52)
        light = np.clip(light,0,135)
    vb[slots,12:15] = np.rint(light).astype('u1')
    print('Recess lighting',len(slots),'vertices',int(use.sum()),'reference pixels')
