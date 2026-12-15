"""Measure the R33 and R34 stock probes on their actual LCD captures.

Both probes use the same table depth buffer and cameras. Each 45-frame
inventory shot visits nine items, five submitted frames per item. Compare
frame five of each pose, and retain all remaining captures as controls.
If supplied, compare every tick of the separate take, place, lift and action probes.
"""
from pathlib import Path
import argparse
import json
import re
import numpy as np
from stock_lcd import B, P, SHOTS, Capture, digest, load, red
from shared_view import lens, paint, stock, table

ARCHIVE=(P/'work/r33-baseline',P/'work/r34-baseline')
R=P/'intermediate/r34'
LCD=('left','right','touch')
POSES=(36,37,48)


def identify(run, root):
    """Tie the measured executable to the exact mesh, materials and poses."""
    blob=(run.path/'stress.3dsx').read_bytes()
    assert digest(blob)==run.trace['app']
    assets={}
    for name in ('performance.bin','items.bin','stock.bin'):
        raw=(root/'romfs'/name).read_bytes()
        assert raw in blob, (run.path,name)
        assets[name]=digest(raw)
    meta=load(root/'build/stock_detail.json')
    assert assets['stock.bin']==meta['sha256']
    assert assets['performance.bin']==meta['source']
    assert run.options['citra_resolution_factor']=='2'
    assert np.array_equal(run.stats[:,1],np.arange(765))
    run.trace.update(assets=assets,stock_bytes=meta['bytes'],vertices=meta['vertices'],
                     indices=meta['indices'],items=meta['items'],
                     frames=len(run.frames),run_sha256=digest((run.path/'run.json').read_bytes()))
    return [a['name'] for a in meta['items']]


def camera_settings(root):
    source=(root/'scene_draw.h').read_text()
    near=re.search(r'static const float tableNear=([0-9.]+)f;',source)
    target=re.search(r'floorScene=C3D_RenderTargetCreateFromTex\([^\n]*,(GPU_RB_DEPTH\w+)\);',source)
    assert near and target and 'overhead?tableNear:nearClip' in source
    return dict(table_near=float(near[1]),depth=target[1])


def measure_counter(run,indices):
    # Include every pass across both eyes and the single touch view.
    data=run.stats[indices]
    counts=data[:,10:].reshape(-1,3,2).sum(axis=1)
    return dict(samples=len(data),calls_max=int(counts[:,0].max()),calls_median=float(np.median(counts[:,0])),
                triangles_max=int(counts[:,1].max()),triangles_median=float(np.median(counts[:,1])),
                triangles_sum=int(counts[:,1].sum()),calls_sum=int(counts[:,0].sum()),
                command_peak_percent=int(data[:,4].max())/1000,
                linear_free=int(data[:,5].min()),vram_free=int(data[:,6].min()))


def windows(models,k,i,matrix):
    # Keep both silhouettes so that removed geometry never drops out of
    # the comparison. Include the small per-eye stereo shift at the top.
    _,upper,lower=SHOTS[k]
    def projected(socket):
        cam=lens(P,socket)
        masks=[paint(cam,matrix,m[int(k!=36)][i]) for m in models]
        return masks[0]|masks[1]
    y,x=np.where(projected(upper))
    top=np.zeros((240,400),bool)
    top[max(0,y.min()-4):y.max()+5,max(0,x.min()-4):x.max()+5]=True
    touch=projected(lower)
    if k==48:touch[174:]=False  # Fixed overlay text covers this part of the handoff.
    assert top.any() and touch.sum()>300
    return (top,top,touch[:,40:360])


def split(frame):
    # Capture.image has already checked both copies of the lower screen.
    return frame[:240,:400],frame[:240,400:],frame[240:,40:360]


def diff(a,b):
    if np.array_equal(a,b):
        return dict(pixels=a.size//3,changed=0,absolute=0,max_channel=0)
    e=np.abs(a.astype(np.int16)-b)
    changed=e.any(-1)
    result=dict(pixels=a.size//3,changed=int(changed.sum()),absolute=int(e.sum()),max_channel=int(e.max()))
    if changed.ndim==2:
        y,x=np.where(changed)
        result['bounds_xyxy']=list(map(int,(x.min(),y.min(),x.max()+1,y.max()+1)))
    return result


def combine(rows):
    out={}
    for side in LCD:
        values=[v[side] for v in rows]
        total={key:sum(v[key] for v in values) for key in ('pixels','changed','absolute')}
        total['mae']=round(total['absolute']/(3*total['pixels']),7)
        total['max_channel']=max(v['max_channel'] for v in values)
        total['identical_frames']=sum(v['changed']==0 for v in values)
        out[side]=total
    return out


def compatible(old,new,roots):
    base,current=roots
    names=identify(old,base)
    assert names==identify(new,current) and len(names)==9
    assert old.options==new.options
    assert np.array_equal(old.stats[:,1:4],new.stats[:,1:4])
    for name in ('performance.bin','items.bin'):
        assert old.trace['assets'][name]==new.trace['assets'][name],name
    for name in ('build/lenses.h','build/item_moves.h','test/stress.h'):
        assert (base/name).read_bytes()==(current/name).read_bytes(),name
    # STOCK_MOTION adds a separate compile-time branch to the same probe.
    source=(current/'test/stock_probe.h').read_text()
    default=re.sub(r'#ifdef STOCK_MOTION.*?#else\n(.*?)#endif\n',r'\1',source,flags=re.S)
    assert (base/'test/stock_probe.h').read_text() in (default,source)
    camera=camera_settings(base)
    assert camera==camera_settings(current)==dict(table_near=3.2,depth='GPU_RB_DEPTH16')
    return names,camera


def readbacks(primary):
    """Resolve late LCD transfers within each build, before the comparison.

    On some callbacks the touch LCD has updated while both upper eyes still
    show the previous submitted tick. Require an independent repeat of this
    exact executable and select a whole image of the same tick.
    """
    runs=[primary]
    for folder in sorted(primary.path.parent.glob(primary.path.name+'-retry*')):
        if not (folder/'run.json').exists():continue
        other=Capture(folder)
        assert other.trace['app']==primary.trace['app'] and other.options==primary.options
        assert np.array_equal(other.stats[:,1:4],primary.stats[:,1:4])
        runs.append(other)
    report=dict(trials=[dict(folder=r.path.name,frames=len(r.frames),clock=r.trace['clock'],
                       run=digest((r.path/'run.json').read_bytes())) for r in runs],decisions={})
    chosen={}
    def upper(r,t):
        return digest(r.image(t)[:240].tobytes())
    for t in np.flatnonzero(np.isin(primary.stats[:,2],POSES)).tolist():
        choices=[r for r in runs if str(t) in r.frames]
        assert choices, ('no capture of submitted tick',primary.path,t)
        if len(choices)==len(runs) and len({r.frames[str(t)][-1] for r in choices})==1:
            chosen[t]=primary
            continue
        previous={upper(r,t-1) for r in runs if str(t-1) in r.frames}
        fresh=[r for r in choices if upper(r,t) not in previous]
        # If the plate is intentionally held in all trials, keep the first
        # complete capture. No comparison to the other build occurs here.
        chosen[t]=(fresh or choices)[0]
        report['decisions'][t]=dict(used=chosen[t].path.name,
            missing=[r.path.name for r in runs if r not in choices],
            upper_repeated=[r.path.name for r in choices if r not in fresh])
    return chosen,report


def paired(old,new,info):
    before,first=readbacks(old)
    after,second=readbacks(new)
    details=dict(before=first,after=second,raw_differences={},missing=[])
    info['readbacks']=details
    for t in before:
        if str(t) not in old.frames or str(t) not in new.frames:
            details['missing'].append(t)
        elif old.frames[str(t)][-1]!=new.frames[str(t)][-1]:
            a,b=split(old.image(t)),split(new.image(t))
            details['raw_differences'][t]={s:diff(x,y)['changed'] for s,x,y in zip(LCD,a,b)}
    return before,after


def motion(old,new,roots=ARCHIVE):
    names,camera=compatible(old,new,roots)
    labels={36:'take',37:'place',48:'lift'}
    info=dict(camera=camera,runs=dict(before=old.trace,after=new.trace),poses=[],summary={})
    before,after=paired(old,new,info)
    models=[list(stock(root,1)) for root in roots]
    pad=lens(P,'PAD')
    for shot,stage in labels.items():
        track=table(B/'item_moves.h',stage+'Keys')
        indices=np.flatnonzero(old.stats[:,2]==shot)
        assert len(indices)==45 and (np.diff(indices)==1).all()
        visits=[]
        for j,tick in enumerate(indices.tolist()):
            # The script samples five distinct animation keys per item. Compare the
            # exact captured tick, never a visually closer neighbouring frame.
            first,second=split(before[tick].image(tick)),split(after[tick].image(tick))
            i,phase=divmod(j,5)
            t=phase*5+1 if shot==48 else phase*6+3
            # sampleInventory in items.h interpolates the two neighbouring
            # authored keys. The lift starts at the player's scripted slot.
            if shot==36:keys=track[i]
            elif shot==37:keys=track[i,1]
            else:keys=track[0,i,((i+1)*3)%8]
            matrix=(keys[t//2]+keys[(t+1)//2])/8192.
            a,b=(paint(pad,matrix,m[i])[:,40:360] for m in models)
            mask=a|b
            assert mask.sum()>300
            old_item,new_item=first[2][mask],second[2][mask]
            delta={side:diff(a,b) for side,a,b in zip(LCD,first,second)}
            visits.append(delta)
            info['poses'].append(dict(tick=tick,shot=shot,pose=stage,item=names[i],phase=t,
                                     touch_window=diff(old_item,new_item),
                                     touch_red=[red(old_item),red(new_item)],full=delta))
        info['summary'][stage]=combine(visits)
    info['summary']['all']=combine([p['full'] for p in info['poses']])
    info['touch_window']={key:sum(p['touch_window'][key] for p in info['poses'])
                          for key in ('pixels','changed','absolute')}
    info['touch_red']=[sum(p['touch_red'][i] for p in info['poses']) for i in (0,1)]
    return info


def action(old,new,roots=ARCHIVE,rounded=False):
    _,camera=compatible(old,new,roots)
    # These are animated AC10 reels. Do not use a rigid stock projection.
    keys={36:(26,'player_adrenaline'),37:(11,'dealer_adrenaline'),48:(19,'player_cigarettes')}
    if rounded:
        keys={36:(18,'player_beer'),37:(3,'dealer_beer'),48:([20,5],'magnifier')}
        probe=(P/'test/stock_round_probe.h').read_bytes()
        assert b'key=shot==36?18:shot==37?3:(frame%NFRAMES<23?20:5)' in probe
    else:
        probe=(P/'test/stock_action_probe.h').read_bytes()
        assert b'key=shot==36?26:shot==37?11:19' in probe
    info=dict(camera=camera,runs=dict(before=old.trace,after=new.trace),probe=digest(probe),
              frames=[],summary={},performance={},
              passes='Non-eye includes contact shadows and the touch LCD. Triangle counts include all submitted passes.')
    before,after=paired(old,new,info)
    for shot,(segment,label) in keys.items():
        indices=np.flatnonzero(old.stats[:,2]==shot)
        assert len(indices)==45 and (np.diff(indices)==1).all()
        frames=[]
        for t in indices.tolist():
            first,second=split(before[t].image(t)),split(after[t].image(t))
            panels={side:diff(a,b) for side,a,b in zip(LCD,first,second)}
            frames.append(panels)
            take=segment[int(t%45>=23)] if isinstance(segment,list) else segment
            row=dict(tick=t,shot=shot,segment=take,pose=label,full=panels)
            for key,run in [('before',old),('after',new)]:
                counts=run.stats[t,10:].reshape(3,2)
                row[key]=dict(calls=int(counts[:,0].sum()),triangles=int(counts[:,1].sum()),
                              triangles_by_pass=dict(zip(('non_eye','left','right'),map(int,counts[:,1]))))
            row['triangles_saved']=row['before']['triangles']-row['after']['triangles']
            info['frames'].append(row)
        info['summary'][label]=combine(frames)
        previous=measure_counter(old,indices)
        current=measure_counter(new,indices)
        delta=old.stats[indices,11::2]-new.stats[indices,11::2]
        info['performance'][label]=dict(before=previous,after=current,
            triangles_saved=int(delta.sum()),frames_with_fewer_triangles=int((delta.sum(1)>0).sum()),
            peak_reduction=int(delta.sum(1).max()),
            saved_by_pass=dict(zip(('non_eye','left','right'),map(int,delta.sum(0)))))
    info['summary']['all']=combine([p['full'] for p in info['frames']])
    return info


def compare(old,new,roots=ARCHIVE):
    assert old.frames.keys()==new.frames.keys()
    names,camera=compatible(old,new,roots)
    info=dict(method='Azahar Old 3DS preview, scripted timers, D16 in both runs. Left and right eyes are '
              '400x240 each, touch is one 320x240 LCD. Upper item windows include a four-pixel stereo margin. '
              'Touch masks use the union of both projected meshes; exclude the held-item caption from y=174. '
              'The remaining preview frames are compared separately at matching ticks. '
              'Motion and action readbacks resolve missing callbacks and repeated upper LCD transfers separately '
              'within each build. A whole frame at the same tick from an identical executable is used. '
              'Raw readback differences are also listed. Each performance summary in runs excludes the first five frames of that shot.',
              camera=camera,hardware=False,runs=dict(before=old.trace,after=new.trace),
              poses=[],controls=[],performance={})
    slots=np.fromfile(P/'romfs/items.bin','<f4').reshape(2,9,8,12)
    held=table(B/'item_moves.h','takeKeys')[:,-1]/4096.
    models=[[list(stock(root,lod)) for lod in (0,1)] for root in roots]
    fixed={}
    for k in POSES:
        visits=np.flatnonzero(old.stats[:,2]==k)
        assert len(visits)==45 and (np.diff(visits)==1).all()
        fixed.update({int(t):(k,i) for i,t in enumerate(visits[4::5])})
        info['performance'][k]=dict(before=measure_counter(old,visits),after=measure_counter(new,visits))
    assert len(fixed)==27 and set(fixed)<=set(map(int,old.frames))
    for t in sorted(map(int,old.frames)):
        first=split(old.image(t))
        second=split(new.image(t))
        row=dict(tick=t,shot=int(old.stats[t,2]),full={side:diff(a,b) for side,a,b in zip(LCD,first,second)})
        if t not in fixed:
            info['controls'].append(row)
            continue
        k,i=fixed[t]
        transform=held[i].copy() if k==48 else slots[k-36,i,1].copy()
        if k==37:transform[10]+=.05
        masks=windows(models,k,i,transform)
        region={side:diff(a[m],b[m]) for side,m,a,b in zip(LCD,masks,first,second)}
        red_counts=[red(lcd[2][masks[2]]) for lcd in (first,second)]
        row.update(item=names[i],pose=SHOTS[k][0],window=region,touch_red=red_counts,
                   before=measure_counter(old,slice(t-4,t+1)),after=measure_counter(new,slice(t-4,t+1)))
        info['poses'].append(row)
    poses=info['poses']
    controls=info['controls']
    info['summary']=dict(poses=len(poses),controls=len(controls),
                         window=combine([r['window'] for r in poses]),
                         full=combine([r['full'] for r in poses]),
                         other=combine([r['full'] for r in controls]),
                         touch_red=[sum(r['touch_red'][i] for r in poses) for i in (0,1)])
    return info


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--before',type=Path,default=R/'before')
    p.add_argument('--after',type=Path,default=R/'final')
    p.add_argument('--motion-before',type=Path,default=R/'motion-before')
    p.add_argument('--motion-after',type=Path,default=R/'motion-final')
    p.add_argument('--action-before',type=Path,default=R/'action-before')
    p.add_argument('--action-after',type=Path,default=R/'action-final')
    p.add_argument('--check-only',action='store_true',help='Print measurements without publishing a report.')
    args=p.parse_args()
    result=compare(Capture(args.before),Capture(args.after))
    summary=result['summary']
    for key in ('window','full','other'):
        print(key,{side:summary[key][side]['changed'] for side in LCD})
    print('touch red',summary['touch_red'])
    for k,runs in result['performance'].items():
        print(k,'triangles',runs['before']['triangles_max'],'->',runs['after']['triangles_max'])
    if all((folder/'run.json').is_file() for folder in (args.motion_before,args.motion_after)):
        moving=motion(Capture(args.motion_before),Capture(args.motion_after))
        for tag in ('before','after'):
            assert moving['runs'][tag]['assets']==result['runs'][tag]['assets']
            assert moving['runs'][tag]['options']==result['runs'][tag]['options']
        result['motion']=moving
        print('motion touch model pixels',moving['touch_window'],'red',moving['touch_red'])
        for stage,panels in moving['summary'].items():
            print(stage,{side:panels[side]['changed'] for side in LCD})
    if all((folder/'run.json').is_file() for folder in (args.action_before,args.action_after)):
        reels=action(Capture(args.action_before),Capture(args.action_after))
        for tag in ('before','after'):
            assert reels['runs'][tag]['assets']==result['runs'][tag]['assets']
            assert reels['runs'][tag]['options']==result['runs'][tag]['options']
        result['action']=reels
        for stage,data in reels['performance'].items():
            print(stage,{s:reels['summary'][stage][s]['changed'] for s in LCD},'triangles saved',data['triangles_saved'])
    if not args.check_only:
        before,after=result['runs'].values()
        assert before['app']!=after['app'] and before['assets']['stock.bin']!=after['assets']['stock.bin']
        assert summary['touch_red']==[0,0]
        if 'motion' in result:assert result['motion']['touch_red']==[0,0]
        (B/'R34_stock_trim_lcd.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')


if __name__=='__main__':main()
