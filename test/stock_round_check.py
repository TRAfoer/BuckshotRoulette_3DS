"""Audit the packed R35 profiles and compare the actual R34/R35 probe LCDs."""
from pathlib import Path
import json,subprocess
import numpy as np
from scipy.spatial import ConvexHull
from PIL import Image
from stock_lcd import B,P,Capture,digest,load
from stock_trim_lcd import compare,motion,action
from shared_view import indexed_stock

BASE=P/'work/r34-baseline'
R=P/'intermediate/r35'
OLD=P/'intermediate/r34'
ROOTS=(BASE,P)
NAMES=('beer','magnifying glass')

def shape(xy,radius):
    hull=ConvexHull(xy)
    pts=xy[hull.vertices]
    lengths=np.linalg.norm(pts-np.roll(pts,1,axis=0),axis=1)
    inward=1+float(hull.equations[:,2].max())/radius
    outward=float(np.linalg.norm(pts,axis=1).max())/radius-1
    return dict(sides=len(pts),error_pct=round(100*max(inward,outward),5),
                edge_ratio=round(float(lengths.max()/lengths.min()),5))

def inspect(root):
    meta,xyz,ix=indexed_stock(root,(root/'romfs/performance.bin').read_bytes())
    def points(offset,count,scale):
        return xyz[ix[offset:offset+count]]*scale
    def profile(name,parts,hand=False):
        if name=='beer':
            wall,neck,lid,metal=[parts[j] for j in (0,1,2,4)]
            if root==P:
                # These five loops cross material boundaries. Positions must
                # coincide bit for bit after final 16-bit quantisation.
                for part,height in [(wall,.2039),(wall,2.2519),(neck,2.3281),(neck,2.4981),(lid,2.51919)]:
                    def ring(v):
                        m=abs(v[:,1]-height)<.00015
                        return np.unique(v[m],axis=0)
                    assert len(ring(part))==28 and np.array_equal(ring(part),ring(metal))
            return dict(body=shape(wall[:,[0,2]],.74430),lip=shape(lid[:,[0,2]],.60462))
        center=np.array([2.156137,-.0079635]) if hand else np.array([1.35138,-.00796])
        p=parts[0][:,1:]-center
        q=p[p[:,0]>-.945]
        if root==P:
            # Include both sides of the frame separately, so that a flat
            # spot on one side cannot be concealed by its opposite side.
            for x in (.01425,.28217):
                keep=(abs(parts[0][:,0]-(x-(.148208 if hand else 0)))<.00015)&(p[:,0]>-.945)
                assert shape(p[keep],.90842)['sides']==28
        return dict(rim=shape(q,.90842))
    items={}
    for level,ranges in zip(('table','focus'),meta['levels'],strict=True):
        it=iter(ranges)
        for row in meta['items']:
            parts=[points(*next(it)) for _ in range(row['surfaces'])]
            if row['name'] in NAMES:
                items.setdefault(row['name'],{})[level]=profile(row['name'],parts)
    if root==P:
        for mesh,first,name in [(46,64,'beer'),(87,130,'beer'),(90,137,'beer'),
                                (56,83,'magnifying glass'),(104,161,'magnifying glass')]:
            parts={r['part']-first:points(r['start'],r['count'],r['scale'])
                   for r in meta['actions'] if r['mesh']==mesh}
            items[name]['action_'+str(mesh)]=profile(name,parts,True)
        for profiles in items.values():
            for pose in profiles.values():
                for loop in pose.values():
                    assert loop['sides']==28 and loop['error_pct']<.65 and loop['edge_ratio']<1.003,loop
    return meta,items

def comparison_sheet(fixed,held):
    # Extract game pixels only. Verify every chart sample against the
    # decoded emulator frame after nearest-neighbour display scaling.
    cmd=['ffmpeg','-nostdin','-loglevel','error','-y']
    filters=[]
    samples=[]
    for col,(d,a) in enumerate(zip(fixed,held,strict=True)):
        rows=[(d,599,140,268,168,168,2,0,0),(a,291,54,312,336,168,1,0,342),
              (d,284,92,492,84,84,2,0,516),(d,274,92,492,84,84,2,168,516)]
        for run,t,x,y,w,h,z,left,top in rows:
            i=len(samples)
            src=run.path/f'{t}.png'
            pixels=run.image(t)[y-240:y-240+h,x:x+w]
            samples.append((pixels,z,12+col*348+left,56+top))
            cmd+=['-i',str(src)]
            filters.append(f'[{i}:v]crop={w}:{h}:{x}:{y},scale={w*z}:{h*z}:flags=neighbor[v{i}]')
    layout='|'.join(f'{x}_{y-56}' for _,_,x,y in samples)
    filt=''.join(f'[v{i}]' for i in range(8))+f'xstack=inputs=8:layout={layout}:fill=0x100f10,pad=708:752:0:56:0x100f10'
    for x,version in [(180,'R34'),(528,'R35')]:
        filt+=f",drawtext=fontfile=intermediate/languages/latin.ttf:text={version}:fontsize=26:x={x}-text_w/2:y=15:fontcolor=0xffe4ab"
    path=B/'R35_round.png'
    subprocess.run(cmd+['-filter_complex',';'.join(filters+[filt]),'-frames:v','1','-pix_fmt','rgb24',str(path)],cwd=P,check=True)
    with Image.open(path) as im:
        image=np.asarray(im)
        for pixels,z,x,y in samples:
            h,w=pixels.shape[:2]
            assert np.array_equal(image[y:y+h*z,x:x+w*z],pixels.repeat(z,axis=0).repeat(z,axis=1))
    return digest(path.read_bytes())

def main():
    old,before=inspect(BASE)
    meta,current=inspect(P)
    report=dict(stock=meta['sha256'],baseline=old['sha256'],source=meta['source'],hardware=False,
                method='Worst radial error of the quantized local convex boundary, as percent of radius. '
                       'Full stereo simulated Old 3DS. No perspective correction of the LCD images.',
                items={name:dict(before=before[name],after=current[name]) for name in NAMES})
    fixed=(Capture(OLD/'final'),Capture(R/'final'))
    still=compare(*fixed,roots=ROOTS)
    moving=motion(Capture(OLD/'motion-final'),Capture(R/'motion-final'),roots=ROOTS)
    held=(Capture(R/'action-before'),Capture(R/'action-final'))
    actions=action(*held,roots=ROOTS,rounded=True)
    assert len(still['poses'])==27 and len(moving['poses'])==len(actions['frames'])==135
    assert not any(still['summary']['touch_red']+moving['touch_red'])
    unaffected=[p for p in moving['poses'] if p['item'] not in NAMES]
    assert len(unaffected)==105 and not any(d['changed'] for p in unaffected for d in p['full'].values())
    for scene in (moving,actions):
        for key in ('before','after'):
            assert scene['runs'][key]['assets']==still['runs'][key]['assets']
    for take in (18,3,20,5):
        assert any(f['segment']==take and f['full']['left']['changed'] for f in actions['frames'])
    assert all(r['before']['linear_free']==r['after']['linear_free'] and
               r['before']['vram_free']==r['after']['vram_free'] for r in still['performance'].values())
    chart=comparison_sheet(fixed,held)
    still.update(motion=moving,actions=actions)
    lcd=B/'R35_stock_round_lcd.json'
    lcd.write_text(json.dumps(still,indent=2)+'\n',encoding='utf8')
    report.update(performance=still['performance'],screens=digest(lcd.read_bytes()),comparison=chart)
    (B/'R35_stock_round.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf8')
    print('28 sides, all contours within 0.65% of radius. 27 poses, 135 movement ticks, 135 action ticks.')
    for shot,runs in report['performance'].items():
        print(shot,runs['before']['triangles_max'],'->',runs['after']['triangles_max'])
if __name__=='__main__':main()
