"""Calibrate persistent vehicle vertex lighting against the supplied environment.
Project 6 poses. Leave two independent views out of the fit. Geometry, UVs,
layer masks and textures are those in vehicle.bin. No image is shipped.
"""
import hashlib,json,math,struct
import numpy as np
from PIL import Image
from scipy.sparse import csr_matrix,eye
from scipy.sparse.linalg import spsolve
from numba import njit
from source_data import P,path
from street import CAR,BUILD,RIG,SCRIPT,read_vehicle,geometry
from verify import raster
draw_triangles=njit(cache=False)(raster.py_func)
D=P/'intermediate/car_ref'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()

def material_stream():
    images = []
    with CAR.open('rb') as f:
        signature,count,batches,size = struct.unpack('<4s3I',f.read(16))
        assert signature==b'EXT5'
        for _ in range(count):
            w,h = struct.unpack('<HH',f.read(4))
            y,x = np.indices((h,w))
            index = ((y//8)*(w//8)+x//8)*64
            for bit in range(3):
                index += (((x>>bit)&1)+2*((y>>bit)&1))<<(2*bit)
            z = np.fromfile(f,'<u2',w*h)[index]
            assert np.all(z&1)
            pixels = [((z>>bit)&31)*255//31 for bit in (11,6,1)]
            images.append(np.stack([*pixels,np.full_like(z,255)],axis=2).astype('u1'))
        groups = np.fromfile(f,'<u4',batches*3).reshape(-1,3)
        assert groups[:,2].sum()==size
    return groups,images


def project(camera):
    color=np.ones((len(vertex),4))*127.5
    trace=np.full((240,400,9),-1.)
    xyz = vertex[:,:3]/1024.+origin
    frame = (xyz-camera['position'])@np.reshape(camera['basis'],(3,3)).T
    frame[:,2] *= -1
    data = np.column_stack((frame,vertex[:,4:6]/2048.,color/255.))
    image = np.zeros((240,400,3),'u1')
    depth = np.zeros((240,400),float)
    owner = np.full((240,400),-1,np.int32)
    assert 'cam.cam.fov = 60' in SCRIPT.read_text(encoding='utf8')
    focal = 120/math.tan(math.radians(60/2))
    start = 0
    for _,texture,n in groups.astype(int):
        draw_triangles(image,depth,owner,start//3,data,np.arange(start,start+n,dtype='i'),
                       textures[texture],0,focal,camera['near'],camera['far'],
                       np.array([255,255,255,0,0,0],'u1'),trace)
        start += n
    return trace

def solve(ids,weights,tex,target,prior):
    # Weld duplicates on the same surface normal. At silhouettes and
    # subpixel seams the reference renderer and the 3DS use different LOD.
    count=len(prior)
    rows=np.arange(0,len(ids)*3+1,3)
    colors=[]
    for c in range(3):
        mat=csr_matrix(((weights*tex[:,c:c+1]*4/255.).ravel(),ids.ravel(),rows),shape=(len(ids),count))
        y=target[:,c]
        a=mat.T@mat
        reg=.8+np.minimum(a.diagonal()*.015,4.)
        # Keep weakly covered vertices near the surface average.
        b=mat.T@y
        a=a+eye(count,format='csr').multiply(reg)
        x=spsolve(a.tocsr(),b+reg*prior[:,c])
        colors.append(np.clip(x,0,255))
    return np.column_stack(colors)

def error(sample,colors,scale):
    ids,w,tex,target=sample
    pred=np.einsum('ijk,ij->ik',colors[ids],w)*tex*(scale/255.)
    return round(float(abs(pred.clip(0,255)-target).mean()),3)

def main():
    global vertex,origin,textures,groups
    cfg=json.loads((D/'config.json').read_bytes())
    assert cfg['hashes']==dict(main=sha(path('main')),script=sha(SCRIPT),camera=sha(RIG))
    vehicle=CAR.read_bytes()
    vertex,origin=read_vehicle()
    groups,textures=material_stream()
    cameras=json.loads(RIG.read_bytes())['camera_frames']
    vertices,_=geometry(vertex,origin,cameras)
    unique,remap=np.unique(vertices.round(5),axis=0,return_inverse=True)
    remap=remap.ravel()
    prior=np.tile([120.,90.,68.],(len(unique),1))
    old=(.88+.22*np.abs(vertices[:,4:5]))*[150,136,137]
    sets=[]
    captures={}
    for shot in cfg['shots']:
        if not shot['name'].endswith('_0'):continue
        ref=D/(shot['name']+'_lit.png')
        captures[ref.name]=sha(ref)
        target=np.asarray(Image.open(ref).convert('RGB'),float)
        trace=project(shot['camera'])
        valid=trace[:,:,0]>=0
        t=trace[valid]
        ids=t[:,:3].astype(int)
        # Surface 3 carries the original note texture. A lower case LOD
        # used to occlude all of it at seated eye height.
        begin=int(groups[:3,2].sum())
        assert ((ids[:,0]>=begin)&(ids[:,0]<begin+groups[3,2])).sum()>1000
        sets.append((ids,t[:,3:6],t[:,6:],target[valid]))
    fit=[np.vstack(a) for a in zip(*sets[:-2])]
    fitted=solve(remap[fit[0]],*fit[1:],prior)
    lit=fitted[remap].round().astype('u1')
    scores=[(error(sample,old,2),error(sample,lit,4)) for sample in sets]
    print('Vehicle RGB MAE (last two held out)',scores,flush=True)
    assert len(sets)==8 and all(after<before*.85 for before,after in scores[-2:])
    out=bytearray(vehicle)
    rgb=vertex.view('u1')[:,12:15]
    rgb[:]=lit
    out[-vertex.nbytes:]=vertex.tobytes()
    CAR.write_bytes(out)
    report=dict(sources=cfg['hashes'],layers=[1480,1481],adjustment=[cfg[k] for k in ('brightness','contrast','saturation')],
                frames=captures,vehicle=sha(CAR),scores=scores,training=6,validation=2)
    (BUILD/'car_light.json').write_text(json.dumps(report,indent=2)+'\n')

if __name__=='__main__':main()
