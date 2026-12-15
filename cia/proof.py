"""Check both distributions, matching emulator reports and exported previews."""
from pathlib import Path
import json, subprocess, zipfile
import numpy as np
from PIL import Image
from preview import check, render
from pack import HERE, OUT, ROOT, BUILD, CIA, digest

def sha(path):
    return digest(path.read_bytes())

def read(path):
    return json.loads(path.read_text(encoding='utf8'))

def transparent_preview():
    scene, tracks = check()
    dest = BUILD/'R35_HOME.webp'
    command = ['ffmpeg.exe','-y','-v','error','-f','rawvideo','-pix_fmt','rgba',
               '-s','400x240','-r','60','-i','-','-c:v','libwebp_anim','-pix_fmt','bgra','-lossless','1',
               '-compression_level','4','-loop','1',str(dest)]
    with subprocess.Popen(command, stdin=subprocess.PIPE) as p:
        for t in range(322):
            p.stdin.write(render(scene,tracks,min(t,300),(0,0,0),True).tobytes())
        p.stdin.close()
        assert p.wait()==0
    # libwebp uses opaque white as a default canvas hint even for RGBA frames.
    data=bytearray(dest.read_bytes())
    assert data[30:38]==b'ANIM\x06\x00\x00\x00'
    data[38:42]=bytes(4)
    dest.write_bytes(data)
    with Image.open(dest) as im:
        assert im.size==(400,240) and im.n_frames>30
        # The encoder can merge holds. Validate decoded pixel content by presentation time.
        duration=0
        for index in range(im.n_frames):
            im.seek(index)
            rgba=im.convert('RGBA')
            assert rgba.getchannel('A').getextrema()==(0,255)
            tick=min(300,round(duration*60/1000))
            # WebP can assign arbitrary RGB values to pixels with alpha zero.
            rgba=Image.alpha_composite(Image.new('RGBA',rgba.size),rgba)
            assert rgba.tobytes()==render(scene,tracks,tick,(0,0,0),True).tobytes(), (index,tick)
            duration+=im.info['duration']
        assert abs(duration-161000/30)<2
        return {'frames':im.n_frames,'duration_ms':duration,'rgba_match':True}

def probe(path):
    details=json.loads(subprocess.check_output(['ffprobe.exe','-v','error','-show_entries',
        'stream=codec_type,width,height,channels,sample_rate,nb_frames,r_frame_rate,duration','-of','json',str(path)]))
    streams={s['codec_type']:s for s in details['streams']}
    assert 'video' in streams and 'audio' in streams
    return streams

def composition(checks,export=True):
    import banner,foreground,waterfall
    from scipy import ndimage as ndi
    scene,curves=check(prototype=not export)
    clip=read(OUT/'animation.json')
    assert clip['fps']==60 and clip['shock']==96 and not clip['loop']
    assert clip['pose']==sha(foreground.DATA/'pose21.npz')
    assert clip['geometry']==sha(OUT/'head_lite.npz')
    assert clip['menu']==sha(OUT/'menu_waterfall.glb')
    assert clip['title']==sha(OUT/'menu_title_words.png')
    if checks:
        assert checks['layer_count']==8 and checks['bone_count']==9
        assert checks['facing_checks']['uniform_scale_tracks']==8
        assert checks['triangles']==sum(len(o[3]) for o in scene)
        assert checks['cgfx_bytes']<=524288
    stages={'Ember','Cut','Arc','Wound'}
    layers={o[0]:o for o in scene}
    assert set(layers)==stages|{'Grip','Title','Orbit','Drift'}
    source={n:banner.skull(n) for n in stages}
    atlas,shells=waterfall.stacks()
    source.update(shells)
    source['Grip']=foreground.front()[1]
    source['Title']=banner.title_plate()
    for k,z in source.items():
        name,p,uv,tri,tex,mask=layers[k]
        assert np.array_equal(tri,z[2]) and np.allclose(p,z[0]) and np.allclose(uv,z[1])
        assert np.isfinite(p).all() and np.isfinite(uv).all()
        assert mask==(k not in ('Orbit','Drift'))
        if k in ('Orbit','Drift'):assert np.array_equal(tex[:,:,:3],atlas)
        if k=='Grip':assert len(tri)>900 and np.ptp(p[:,2])>10
        if k in stages:assert len(tri)==1826
        assert np.max(curves[k][0])*p[:,2].max()<14
    assert np.ptp(layers['Title'][1][:,2])==0 and clip['shells']==3
    # Per-object masks from the actual exported buffers. Verify real projected
    # depth, silhouette, collision with type and stereo edge clearance.
    def frame(parts,t,e=0.):
        return render(parts,curves,t,(0,0,0),True,eye=e)
    def alpha(m):return m[:,:,3]>0
    title=frame([layers['Title']],300)
    ink=alpha(title)
    assert ink.sum()>5500 and (title[:,:,0]>150).sum()>1500
    distance=ndi.distance_transform_edt(~ink)
    body=[o for o in scene if o[0]!='Title']
    gaps=[];bounds=[];screen_areas=[]
    for tick in range(301):
        active={k for k,v in curves.items() if v[0][tick]>.1}
        assert len(active&stages)==1
        assert len(active)==(1 if tick<96 else 4 if tick<102 else 5)
        for eye in ([0.] if tick<96 else [-.45,0.,.45]):
            view=frame(scene,tick,eye)
            mask=alpha(view)
            y,x=mask.nonzero()
            assert min(x)>=22 and max(x)<378 and min(y)>=9 and max(y)<231,(tick,eye)
            bounds.append([int(x.min()),int(y.min()),int(x.max()),int(y.max())])
            if tick<96:
                assert np.array_equal(view,frame([layers[next(iter(active))]],tick,eye))
            if tick>=102:
                assert np.array_equal(view[ink],title[ink]),(tick,eye,'title')
                gap=float(distance[alpha(frame(body,tick,eye))].min())
                assert gap>=3,(tick,eye,gap)
                gaps.append(gap)
    # Tag each complete material pair with an ID, then test in the assembled
    # scene. A hidden mesh or texture alias cannot count as a visible object.
    objects=[];obj_id=0
    for layer,(key,_,_,items) in enumerate(waterfall.LAYERS):
        n,p,uv,tri,tex,mask=layers[key]
        tex=tex.copy()
        for j in range(len(items)):
            x,y,w,h=waterfall.cell(layer,j)
            obj_id+=1
            tex[y:y+h,x:x+w,:3]=[obj_id,0,0]
        objects.append((n,p,uv,tri,tex,mask))
    for i,key in enumerate(('Grip','Wound','Title'),4):
        n,p,uv,tri,tex,mask=layers[key]
        tex=tex.copy();tex[:,:,:3]=[i,0,0]
        objects.append((n,p,uv,tri,tex,mask))
    for eye in (-.45,0.,.45):
        ix=frame(objects,300,eye)[:,:,0]
        assert np.array_equal(ix==6,ink)
        area=np.bincount(ix.ravel(),minlength=7)[1:]
        assert min(area[:3])>380 and min(area[3:5])>5000,area
        screen_areas.append(area.tolist())
    left,right=[frame(scene,300,e) for e in (-.45,.45)]
    stereo=int(np.any(left!=right,2).sum())
    assert stereo>9000
    bb=np.array(bounds)
    return dict(frames=301,eyes_only_for_clearance=True,eye_difference=stereo,
                visible_areas=screen_areas,bounds=[*bb[:,:2].min(0).tolist(),*bb[:,2:].max(0).tolist()],
                title_gap_px=min(gaps),ink=int(ink.sum()),titles_from=102,head_only_until=96,
                depth_ranges={k:[float(p[:,2].min()),float(p[:,2].max())] for k,(p,*_) in source.items()})


def stock_records(root,expected):
    # Repacking two items also renumbers shared vertices and shifts later ranges.
    # Compare each material's expanded records and scale in both detail levels.
    meta=read(root/'build/stock_detail.json')
    blob=(root/'romfs/stock.bin').read_bytes()
    assert digest(blob)==expected==meta['sha256'] and len(blob)==meta['bytes']
    vertices=np.frombuffer(blob,'V16',count=meta['vertices'])
    indices=np.frombuffer(blob,'<u2',offset=meta['index_offset']).astype(int)-meta['base']
    assert indices.size==meta['indices'] and indices.min()>=0 and indices.max()<len(vertices)
    expanded=vertices[indices]
    items={item['name']:[] for item in meta['items']}
    assert len(items)==len(meta['items'])==9
    for label,ranges in zip(('table','focus'),meta['levels'],strict=True):
        parts=iter(ranges)
        for item in meta['items']:
            group=[]
            for _ in range(item['surfaces']):
                start,count,scale=next(parts)
                assert 0<=start<=start+count<=len(expanded) and count%3==0 and scale>0
                group.append((scale,expanded[start:start+count].tobytes()))
            assert sum(len(raw) for _,raw in group)==item[label]*3*16
            items[item['name']].append(group)
        assert next(parts,None) is None
    return items


def main():
    release=read(BUILD/'cia_R35.json')
    baseline=read(BUILD/'cia_R34.json')
    checks=read(HERE/'work/check_cgfx.json')
    run=read(HERE/'work/cxi/report.json')
    sd=read(BUILD/'manifest.json')
    archive=BUILD/'BuckshotRoulette_R35_Old3DS_SD.zip'
    app=BUILD/'BuckshotRoulette.3dsx'
    assert checks['passed'] and checks['release_check']
    assert sha(CIA)==release['sha256']==checks['cia']
    assert sha(OUT/'game.cxi')==release['cxi']==run['sha256']==checks['cxi']
    assert release['title_id']==baseline['title_id'] and release['audio']==baseline['audio']
    assert release['exefs']['.code']!=baseline['exefs']['.code']
    assert sha(ROOT/'work/runtime.elf')==release['elf']!=baseline['elf']
    assert release['exefs']['banner']==baseline['exefs']['banner']
    assert run['clean_exit'] and run['memory_errors']==0 and not run['install']
    audible=run['audio']['audible_by_bank']
    assert len(audible)==4 and min(audible.values())>0
    assert sha(archive)==sd[archive.name]['sha256']
    with zipfile.ZipFile(archive) as z:
        binary=z.read('3ds/BuckshotRoulette/BuckshotRoulette.3dsx')
    rom=digest(binary)
    assert rom==sha(app)==sd[app.name]['sha256']
    dump=HERE/'work'/('test-'+release['sha256'][:12])
    previous=HERE/'work'/('test-'+baseline['sha256'][:12])/'exefs/icon.bin'
    assert sha(previous)==baseline['exefs']['icon']['sha256']
    assert (dump/'exefs/icon.bin').read_bytes()[-5760:]==previous.read_bytes()[-5760:]
    files={p.name:sha(p) for p in (dump/'romfs').iterdir() if p.is_file()}
    assert files==release['romfs']=={p.name:sha(p) for p in (ROOT/'romfs').iterdir() if p.is_file()}
    detail=read(BUILD/'stock_detail.json')
    assert baseline['romfs'].keys()==files.keys()
    changed=[k for k,v in files.items() if baseline['romfs'][k]!=v]
    assert changed==['stock.bin'] and len(files)==24 and files['stock.bin']==detail['sha256']
    assert files['performance.bin']==detail['source']
    assert detail['bytes']<=(detail['end']-detail['base'])*16
    for k,v in files.items():assert v==sd[k]['sha256']
    for name,part in release['exefs'].items():
        assert sha(dump/'exefs'/(name.lstrip('.')+'.bin'))==part['sha256']==checks['exefs'][name]
    assert checks['bnr']==sha(OUT/'banner.bnr')==sha(dump/'exefs/banner.bin')
    assert checks['cgfx']==sha(OUT/'banner.cgfx') and checks['audio']==sha(OUT/'banner.bcwav')
    opening=read(BUILD/'screens/title28.json')
    assert opening['sha256']==rom and opening['from_sd'] and opening['audible']>0
    movie=BUILD/opening['video']
    assert opening['video_sha256']==sha(movie)
    memory=read(BUILD/'memory.json')
    assert memory['package']==rom and memory['min_linear_free']>0
    assert {'title28','normal','touch','double'}<=set(memory['runs'])
    stock=read(BUILD/'R35_stock.json')
    assert stock['app']==rom
    for key in ('normal','double'):
        clip=stock['clips'][key]
        capture=read(BUILD/f'screens/{key}.json')
        assert capture['sha256']==rom and capture['from_sd'] and not capture['memory_errors']
        assert sha(BUILD/capture['video'])==capture['video_sha256']==clip['source']
        assert sha(BUILD/f'R35_{key}.mp4')==clip['sha256']
    screens=read(BUILD/'R35_opening.json')
    assert screens['app']==rom and screens['asset']==files['title.bin']
    report=dict(title_id=release['title_id'],romfs_files=len(files),romfs_changed=changed,stock_meshes=detail['items'],
                runtime_identical=False,banner_identical=True,icon_pixels_identical=True,retail_signature=False,hardware_test=False,
                home_test='offline reconstruction of packaged banner',audio=release['audio'],
                banner_bytes=checks['bnr_bytes'],cgfx_bytes=checks['cgfx_bytes'],facing=checks['facing_checks'],
                triangles=checks['triangles'],opening=screens,stock=stock,lowest_free_linear_bytes=memory['min_linear_free'],
                cxi_emulation={k:run[k] for k in ['core','settings','frames','install','sha256','memory_errors','clean_exit','exit_messages']},
                audible_by_bank=audible,sd_runs=sorted(memory['runs']))
    print('Distributions and captures OK',flush=True)
    report['composition']=composition(checks)
    print('Geometry and type OK',report['composition'],flush=True)
    report['webp']=transparent_preview()
    report['videos']={p.name:probe(p) for p in (BUILD/'R35_HOME_preview.mp4',movie)}
    loc=read(BUILD/'R35_languages.json')
    assert loc['rom']==rom and len(loc['menu'])==17 and loc['profile']=='ZHS'
    assert loc['clip']['sha256']==sha(BUILD/'R35_zh.mp4')
    assert {'langcn','langboot','langall'}<=set(memory['runs'])
    report['languages']=loc
    depth=read(BUILD/'R35_stock_depth.json')
    assert depth['inputs'][app.name]==rom and not depth['trial']
    assert depth['source_near']==depth['candidate_near']
    assert depth['totals']['samples']==288 and depth['totals']['candidate_visible_core']==0
    for key,value in depth['inputs'].items():
        if key!=app.name:
            assert (files[key] if key in files else sha(ROOT/key))==value
    rounded=read(BUILD/'R35_stock_round.json')
    assert rounded['stock']==files['stock.bin'] and rounded['source']==files['performance.bin']
    assert rounded['baseline']==baseline['romfs']['stock.bin']
    assert rounded['screens']==sha(BUILD/'R35_stock_round_lcd.json')
    assert rounded['comparison']==sha(BUILD/'R35_round.png')
    for item in rounded['items'].values():
        for loops in item['after'].values():
            assert all(q['sides']==28 and q['error_pct']<.65 for q in loops.values())
    assert set(rounded['items'])=={'beer','magnifying glass'}
    before=ROOT/'work/r34-baseline'
    original=stock_records(before,baseline['romfs']['stock.bin'])
    current=stock_records(ROOT,files['stock.bin'])
    assert list(original)==list(current)
    changed_items=[key for key in current if current[key]!=original[key]]
    assert set(changed_items)==set(rounded['items'])
    trim=read(BUILD/'stock_trim.json')
    assert trim['stock']==files['stock.bin'] and trim['source']==files['performance.bin']
    actions=read(BUILD/'R35_action_depth.json')
    assert actions['generated_sha256']==sha(BUILD/'stock_action.h')
    for name,value in actions['inputs'].items():assert sha(ROOT/name)==value,name
    report['stock_depth']=dict(near=depth['candidate_near'],geometry=depth['totals'])
    report['stock_round']=dict(changed=changed_items,baseline=baseline['romfs']['stock.bin'],
        stock=rounded['stock'],items=rounded['items'],
        records={file:sha(BUILD/file) for file in ('R35_stock_round.json','R35_stock_round_lcd.json','R35_stock_depth.json',
                                                  'R35_action_depth.json','stock_detail.json','stock_trim.json')})
    donor=BUILD/'R35_adrenaline.json'
    if donor.exists():
        timing=read(donor)
        assert timing['video']['clip']==sha(BUILD/'R35_adrenaline.mp4')
        assert timing['probe']==sha(ROOT/'intermediate/donor.3dsx')
        report['donor_test']=dict(sha256=sha(donor),probe=timing['probe'],hardware=False)
    report['files']={p.name:dict(bytes=p.stat().st_size,sha256=sha(p)) for p in sorted(BUILD.glob('*'))
                     if p in (archive,movie,app) or ('R35' in p.name and p.suffix in ('.cia','.mp4','.webp','.png'))}
    (BUILD/'R35_verify.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf8')
    print('PASS R35',report['webp'],report['lowest_free_linear_bytes'])

if __name__=='__main__':main()
