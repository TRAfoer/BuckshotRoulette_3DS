"""Verify the only changed bytes in scenes.bin belong to eight unlit wall groups."""
from pathlib import Path
from hashlib import sha256
import argparse
import json
import os
import re
import struct
import sys
import numpy as np

P=Path(__file__).resolve().parents[1]
B=P/'build'
OLD=P/'test/fixtures/r21'
sys.path.insert(0,str(P))

def digest(p):
    return sha256(p.read_bytes()).hexdigest()

def read(p):
    return json.loads(p.read_bytes())

def static_check():
    prior=(OLD/'romfs/scenes.bin').read_bytes()
    data=(P/'romfs/scenes.bin').read_bytes()
    spec=read(B/'banks.json')['banks']['table']
    assert read(OLD/'build/banks.json')==read(B/'banks.json')
    assert len(data)==len(prior)
    at=spec['offset']+32*spec['poses']
    commands=np.frombuffer(data,'<u4',5*spec['batches'],at).reshape(-1,5)
    at+=commands.nbytes
    end=at+spec['vbo']
    assert prior[:at]==data[:at] and prior[end:]==data[end:]
    old=np.frombuffer(prior,'u1',spec['vbo'],at).reshape(-1,16)
    new=np.frombuffer(data,'u1',spec['vbo'],at).reshape(-1,16)
    ix=np.frombuffer(data,'<u2',spec['indices'],end)
    poses=int(re.search(r'#define POSES (\d+)',(B/'route.h').read_text())[1])
    raw=(P/'intermediate/route.bin').read_bytes()
    first=struct.unpack_from('<I',raw,32*spec['first']+24)[0]
    packets=np.frombuffer(raw,'<u4',4*spec['batches'],32*poses+16*first).reshape(-1,4)
    names=read(P/'support/walk/intermediate/names.json')
    wells={g for g,paths in enumerate(names) if all('tabletop interior device parent' in p and 'blinker' not in p for p in paths)}
    assert wells=={31,40,49,58,76,77,78,79}
    group=np.full(len(new),-1,int)
    protected=np.zeros(len(new),bool)
    for (g,a,n,_),(tex,flags,actor,count,start) in zip(packets,commands,strict=True):
        assert n==count and a==actor and bool(flags&4)==(g in wells)
        ids=ix[start:start+count]
        if g in wells:
            assert not a and tex in (0,8)
            group[ids]=g
        else:
            protected[ids]=True
    changed=(new!=old).any(1)
    assert np.array_equal(changed,group>=0)
    assert not changed[protected].any() and changed.sum()==4553
    assert np.array_equal(new[:,:12],old[:,:12]) and np.array_equal(new[:,15],old[:,15])
    # Blink colors are written after loading. Verify all 32 deck and 80 rack
    # spans are still outside the fitted vertices, including initially black LEDs.
    header=(B/'blink_keys.h').read_text()
    spans=re.findall(r'\{\{\d+,(\d+)\},\{\d+,(\d+)\}\}',header)
    assert len(spans)==112
    for start,count in spans:
        assert int(count)>0 and not changed[int(start):int(start)+int(count)].any()
    for name in ['romfs/textures.bin','build/lamp_keys.h','build/blink_keys.h','build/arrival_light.h',
                 'build/recovery_light.h','build/smoker_keys.h','intermediate/route.bin']:
        assert digest(P/name)==digest(OLD/name),name
    groups={}
    for g in sorted(wells):
        a,b=old[group==g,12:15],new[group==g,12:15]
        assert b.max()<=135 and b.mean()<a.mean()*.32
        groups[g]=dict(vertices=len(b),old=a.mean(0).round(3).tolist(),new=b.mean(0).round(3).tolist())
    return dict(old_sha256=sha256(prior).hexdigest(),new_sha256=sha256(data).hexdigest(),
                changed_vertices=int(changed.sum()),protected_vertices=int(protected.sum()),
                protected_lamps=len(spans),groups=groups)

def view(root,lower=False,opening=False):
    os.environ['R3_MAPS']='1'
    import test_walk as w
    import lenses
    import math
    spec=read(B/'banks.json')['banks']['table']
    data=(root/'romfs/scenes.bin').read_bytes()
    index=int(re.search(r'#define CAM_PAD (\d+)',(B/'route.h').read_text())[1]) if lower else spec['first']
    first,n=struct.unpack_from('<II',data,spec['offset']+32*(index-spec['first'])+24)
    at=spec['offset']+32*spec['poses']
    commands=np.frombuffer(data,'<u4',5*n,at+20*first).reshape(-1,5)
    at+=spec['batches']*20
    vertices=np.frombuffer(data,'u1',spec['vbo'],at).reshape(-1,16)
    ix=np.frombuffer(data,'<u2',spec['indices'],at+spec['vbo'])
    cam=lenses.pad if lower else lenses.sockets['HOME']
    basis=np.empty((3,3),'f')
    w.app.coords(cam.ctypes.data,basis.ctypes.data)
    geom=vertices.view('<i2')
    points=geom[:,:3]*w.step
    if opening:
        track=(B/'decks.h').read_text().split('openDeck[')[1].split('=')[1].split(';')[0]
        lift=np.array(json.loads(track.replace('{','[').replace('}',']')))
        for _,_,actor,n,k in commands:
            if 4<=actor<12:
                points[np.unique(ix[k:k+n])] += lift[len(lift)//2,int(actor)-4]
    data=np.column_stack([(points-cam[:3])@basis.T,geom[:,4:6]*w.uvstep,vertices[:,12:]/255.])
    owner=np.full((240,400),-1,'i')
    depth=np.zeros((240,400))
    rgb=np.zeros((240,400,3),'u1')
    te=np.asarray([255,255,255,0,0,0],'u1')
    focal=120/math.tan(float(cam[6])*math.pi/360)
    for tex,flags,actor,n,k in commands:
        if flags&24 or actor in (2,3,18) or (not opening and 4<=actor<12):
            continue
        w.raster(rgb,depth,owner,100000 if flags&4 else 0,data,ix[k:k+n].astype('i'),
                 w.tex[tex],int(flags),focal,w.near,w.far,te,None)
    mask=owner>=100000
    if lower:
        mask[:,:40]=False
        mask[:,360:]=False
    return mask,np.rint(np.floor(rgb.astype(float)*7/255)*255/7)

def capture(root,tick,mode="normal"):
    from PIL import Image
    run=read(root/f'build/screens/{mode}.json')
    assert run['sha256']==digest(root/'build/BuckshotRoulette.3dsx') and run['from_sd']
    with Image.open(root/f'build/screens/{mode}_{tick}.png') as im:
        rgb=np.asarray(im.convert('RGB'))
    assert run['screens'][str(tick)]==sha256(rgb.tobytes()).hexdigest()
    return rgb

def stats(image,mask):
    rgb=image[mask].astype(float)
    return dict(count=len(rgb),rgb=rgb.mean(0).round(3).tolist(),mean=round(float(rgb.mean()),3),
                lit=round(float((rgb.max(1)>0).mean()),4),bright=round(float((rgb.max(1)>=109).mean()),4))

def main(lcd):
    from well_light import source
    from scipy.ndimage import binary_erosion
    report=static_check()
    target,no_lamps=source()
    mask,fit=view(P)
    other,before=view(OLD)
    assert np.array_equal(mask,other)
    mask &= no_lamps
    assert mask.sum()>23000
    error=lambda im:round(float(np.abs(im[mask].astype(float)-target[mask]).mean()),3)
    report['projection']=dict(godot=stats(target,mask),old=stats(before,mask),
                              new=stats(fit,mask),old_mae=error(before),new_mae=error(fit))
    assert error(fit)<5 and error(fit)<error(before)*.1
    assert .24<stats(fit,mask)['lit']<.44
    if lcd:
        # At the open plateau the lowered slide still obscures the bottom
        # of each well. Reproject with the original mid-track lid poses and
        # exclude the projected panel silhouette on each LCD.
        # Only the endless first deal opens the item grid in R29.
        tick=read(B/'screens/double.json')['bank_frames'][4]+216+96+22
        tick+=tick%2
        report['lcd']=dict(tick=tick,old_tick=1900,old=digest(OLD/'build/screens/normal.json'),
                           new=digest(B/'screens/double.json'))
        old,new=capture(OLD,1900),capture(P,tick,'double')
        assert old.shape==new.shape==(480,400,3),(old.shape,new.shape)
        top=view(P,opening=True)[0] & no_lamps
        bottom=view(P,lower=True,opening=True)[0]
        for label,section,region in [('top',slice(0,240),top),('touch',slice(240,480),bottom)]:
            region=binary_erosion(region,iterations=2)
            a,b=stats(old[section],region),stats(new[section],region)
            assert a['count']>8000 and a['mean']>140 and a['bright']>.96,(label,a)
            report['lcd'][label]=dict(before=a,after=b)
            if label=='top':
                assert 2<b['mean']<a['mean']*.20 and b['bright']<.03,(label,a,b)
                assert abs(stats(target,region)['mean']-b['mean'])<10
            else:
                # The live table stays on during item distribution.
                nonblack=int(np.count_nonzero(new[section].any(axis=2)))
                assert nonblack>20000 and b['mean']<a['mean']*.25 and b['bright']<.04,(label,tick,nonblack,b)
                report['lcd'][label]['nonblack_pixels']=nonblack
    print('Recess fit',report['projection'],report.get('lcd',''))
    (B/'well_light.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--capture',action='store_true')
    main(parser.parse_args().capture)
