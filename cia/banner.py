"""Compile the wounded head, posed foreground and original menu meshes into a rigid HOME Menu banner."""
from pathlib import Path
import sys, json, struct, hashlib
import numpy as np
from PIL import Image
ROOT=Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent))
from workspace_paths import CIA_TOOLS
sys.path[:0]=[str(CIA_TOOLS/'pycgfx-main'),str(CIA_TOOLS/'python')]
import gltflib
import main as converter
from cgfx.sobj import BoneFlag,BillboardMode
from cgfx.mtob import MTOBFlag
from cgfx.shared import StringTable, Vector3
import wound_light
import waterfall
import foreground
from scipy.ndimage import maximum_filter

OUT=ROOT/'out'
W=ROOT/'work'/'facing'
W.mkdir(exist_ok=True,parents=True)
sha=lambda data:hashlib.sha256(data).hexdigest()
# HOME projection from the camera supplied with pycgfx.
FOCAL=120/np.tan(np.pi/12)
EYE=44.786
def access(a):
    a=np.ascontiguousarray(a)
    data.extend(bytes(-len(data)%4))
    info=dict(buffer=0,byteOffset=len(data),byteLength=a.nbytes)
    data.extend(a.tobytes())
    ac=dict(bufferView=len(doc['bufferViews']),byteOffset=0,componentType=5123 if a.dtype==np.uint16 else 5126,
            type='SCALAR' if a.ndim==1 else 'VEC'+str(a.shape[1]),count=len(a),
            min=np.atleast_1d(a.min(axis=0)).tolist(),max=np.atleast_1d(a.max(axis=0)).tolist())
    doc['bufferViews'].append(info)
    doc['accessors'].append(ac)
    return len(doc['accessors'])-1

def artwork():
    # The white ink is the authored two-line wordmark. A backing derived
    # from this alpha channel keeps the letter shapes legible on light themes.
    image=Image.open(OUT/'menu_title_words.png').convert('RGBA')
    grid=np.zeros((128,256,4),dtype='u1')
    ink=np.asarray(image.resize((244,116),Image.Resampling.LANCZOS))[:,:,3]
    grid[5:121,6:250,:3]=ink[:,:,None]
    y,x=np.mgrid[-5:6,-5:6]
    silhouette=maximum_filter(grid[:,:,0],footprint=x*x+y*y<=20)
    grid[:,:,:3]=grid[:,:,:3]*[.94,.89,.80]
    grid[:,:,3]=np.maximum(silhouette,np.roll(silhouette,2,axis=0))
    return Image.fromarray(grid)

def card(width,height,x,y,z):
    v=(EYE-z)/FOCAL
    uv=np.array([[0,0],[0,1],[1,1],[1,0]],float)
    p=np.array([[(x+(u-.5)*width)*v,1+(y+(.5-t)*height)*v,z] for u,t in uv])
    return p,uv,np.array([[0,1,2],[0,2,3]])

def texture(name,image):
    image.save(W/(name+'.png'))
    doc['images'].append(dict(name=name,uri=name+'.png'))
    doc['textures'].append(dict(source=len(doc['images'])-1,sampler=0))
    return len(doc['textures'])-1

def mesh(name,geom,tex,mask=False):
    p,uv,idx=geom
    normals=np.zeros_like(p)
    normals[:,2]=1.
    attrs=dict(POSITION=access(p.astype('<f4')),NORMAL=access(normals.astype('<f4')),TEXCOORD_0=access(uv.astype('<f4')))
    mat=len(doc['materials'])
    doc['materials'].append(dict(name=name+'Ink',alphaMode='MASK' if mask else 'OPAQUE',
                     pbrMetallicRoughness=dict(baseColorTexture=dict(index=tex),roughnessFactor=1,metallicFactor=0)))
    ident=len(doc['nodes'])
    doc['meshes'].append(dict(name=name,primitives=[dict(attributes=attrs,indices=access(idx.flatten().astype('<u2')),material=mat)]))
    doc['nodes'].append(dict(name=name,mesh=ident))
    doc['scenes'][0]['nodes'].append(ident)
    return ident

def title_plate():
    return card(137,60,-87,-71,6.)

def skull(stage,icon=False):
    h=np.load(OUT/'head_lite.npz')
    p=h['positions'].astype(float)@wound_light.basis().T
    # Retain the real depth and silhouette. Project the source lighting
    # onto the reduced mesh from the same camera as the reference render.
    p*=5.92
    tri=h['triangles'].copy()
    a,b,c=p[tri].transpose(1,0,2)
    reverse=(np.cross(b-a,c-a)*([0,0,EYE]-a)).sum(1)<0
    tri[reverse]=tri[reverse,::-1]
    _,vi,weld=np.unique(p.round(5),axis=0,return_index=True,return_inverse=True)
    assert abs(h['screen_uv'][vi][weld.reshape(-1)]-h['screen_uv']).max()<.001
    # Centre every local transform at zero. HOME rotates the whole scene
    # and can orbit a translated bone even with a camera-facing orientation.
    offset=(0,1.55,-14.) if stage in ('Ember','Cut') else (0,4.31,-2.65)
    placed=p[vi].astype('<f4').astype(float)+[0,1.22,.55] if icon else p[vi]+offset
    if not icon and stage in ('Arc','Wound'):
        from scipy.spatial.transform import Rotation
        placed=p[vi]@Rotation.from_euler('xyz',[1,-13,16],degrees=True).as_matrix().T*1.02+[0.,5.63,-4.5]
    return placed,h['screen_uv'][vi],weld.reshape(-1)[tri]

def scale_track(node,frames):
    times,values=zip(*frames)
    anim=doc['animations'][0]
    anim['channels'].append(dict(sampler=len(anim['samplers']),target=dict(node=node,path='scale')))
    anim['samplers'].append(dict(interpolation='LINEAR',input=access(np.array(times,'f')/60),
                                 output=access(np.repeat(np.array(values,'f')[:,None],3,axis=1))))
    sequence[doc['nodes'][node]['name']]['scale']=frames

def build():
    global doc,data,sequence
    data=bytearray()
    doc=dict(asset={'version':'2.0'},scene=0,scenes=[{'nodes':[]}],meshes=[],nodes=[],images=[],textures=[],
             samplers=[dict(wrapS=33071,wrapT=33071,magFilter=9729,minFilter=9729)],
             materials=[],animations=[dict(name='COMMON',channels=[],samplers=[])],accessors=[],bufferViews=[])
    stages=('Ember','Cut','Arc','Wound')
    atlas,groups=waterfall.stacks()
    shell=texture('Shells',Image.fromarray(atlas))
    layers=[mesh(name,geometry,shell) for name,geometry in reversed(groups)]
    nodes=[mesh(stage,skull(stage),texture(stage,wound_light.shade(stage,size)),True)
           for stage,size in zip(stages,(128,64,64,256))]
    image,geo=foreground.front()
    hero=mesh('Grip',geo,texture('Grip',image),True)
    title=mesh('Title',title_plate(),texture('Title',artwork()),True)
    sequence={node['name']:{} for node in doc['nodes']}
    # No translation or rotation on any node, even at rest. All layers
    # face the viewer about one origin. Only uniform scale varies with time.
    hidden=.001
    def show(node,keys,end=None):
        t=keys[0][0]
        if t:keys=[(0,hidden),(t-.015625,hidden)]+keys
        if end is not None:
            keys+=[(end-.015625,keys[-1][1]),(end,hidden),(300,hidden)]
        else:keys+=[(300,keys[-1][1])]
        scale_track(node,keys)
    show(nodes[0],[(0,.97),(34,1.),(53,.992),(69,.942),(81,.866),(89,.82)],90)
    show(nodes[1],[(90,.82)],96)
    show(nodes[2],[(96,.841),(97,.896),(98,.933)],99)
    show(nodes[3],[(99,.951),(100,.965),(102,.975),(105,.979),(124,.979),
                   (153,.988),(197,.998),(225,1.)])
    show(hero,[(96,.71),(98,.97),(101,1.045),(105,1.017),(111,.988),(120,1.)])
    show(title,[(102,1.)])
    for layer,depth in zip(layers,(.21,.125)):
        show(layer,[(t,1.-depth*weight) for t,weight in
                    ((96,1.),(102,.89),(117,.66),(137,.42),(165,.19),(191,.055),(217,0.))])
    doc['buffers']=[dict(uri='scene.bin',byteLength=len(data))]
    (W/'scene.bin').write_bytes(data)
    (W/'scene.gltf').write_text(json.dumps(doc,indent=2))
    asset=gltflib.GLTF.load(str(W/'scene.gltf'),load_file_resources=True)
    obj=converter.convert_gltf(asset)
    cmdl=obj.data.models['COMMON']
    # Apply ScreenViewpoint to every mesh as well as the root. A root
    # constraint alone does not cancel HOME Menu's automatic turntable.
    # https://github.com/skyfloogle/pycgfx/issues/2
    for key in cmdl.skeleton.bones:
        bone=cmdl.skeleton.bones[key]
        bone.billboard_mode=BillboardMode.ScreenViewpoint
        bone.flags=BoneFlag.IsLocalMatrixCalculate|BoneFlag.IsWorldMatrixCalculate|BoneFlag.IsNeedRendering
    for shape,meshdoc in zip(cmdl.shapes.data.contents,doc['meshes']):
        prim=meshdoc['primitives'][0]
        desc=doc['accessors'][prim['attributes']['POSITION']]
        lo,hi=np.array(desc['min']),np.array(desc['max'])
        shape.oriented_bounding_box.center_pos=Vector3(*((lo+hi)*.5))
        shape.oriented_bounding_box.bb_size=Vector3(*(hi-lo+.02))
    motion=obj.data.skeletal_animations['COMMON']
    motion.looping=False
    for key in motion.member_animations_data:
        m=motion.member_animations_data[key]
        for k in ('scale_x','scale_y','scale_z'):
            curve=getattr(m,k,None)
            if hasattr(curve,'segments'):curve.start_frame=0.
    # Use the scene's baked light and authored title colour directly. No
    # dependence on a theme's ambient light. Restrict the flash to the head.
    for key in cmdl.materials:
        mat=cmdl.materials[key]
        mat.flags=MTOBFlag(0)
        stages=mat.fragment_shader.texture_combiners
        for i,stage in enumerate(stages):
            stage.src_rgb=stage.src_alpha=0xFF3 if i==0 else 0xFFF
            stage.combine_rgb=stage.combine_alpha=0
            stage.scale_rgb=0
    # Align each image/attribute region, including the first byte after IMAG.
    class Images(StringTable):
        @staticmethod
        def correct(s):
            assert isinstance(s,bytes)
            return s+bytes(-len(s)%128)
    strings,images=StringTable(),Images()
    end=obj.prepare(0,strings,images)
    end=strings.prepare(end)
    padding=-(end+8)%128
    strings.padding+=padding
    strings.total+=padding
    end+=padding
    obj.data.section_size=end-obj.data.offset
    obj.header.nr_blocks=2
    obj.header.file_size=images.prepare(end+8)
    content=obj.write(strings,images)+strings.write()+b'IMAG'+struct.pack('<I',8+images.size())+images.write()
    assert len(content)==obj.header.file_size<=0x80000 and len(content)==struct.unpack_from('<I',content,12)[0],len(content)
    assert content[end:end+4]==b'IMAG' and (end+8)%128==0
    offsets=[images.offset+v for v in images.table.values()]
    assert all(v%128==0 for v in offsets)
    (OUT/'banner.cgfx').write_bytes(content)
    result=dict(sha256=sha(content),bytes=len(content),fps=60,shock=96,loop=False,
                mesh_source='main.scn #767 and c01_p24_a006',pose=sha((foreground.DATA/'pose21.npz').read_bytes()),geometry=sha((OUT/'head_lite.npz').read_bytes()),
                albedo=sha((OUT/'head_post.png').read_bytes()),
                shells=sum(len(row[-1]) for row in waterfall.LAYERS),
                menu=sha((OUT/'menu_waterfall.glb').read_bytes()),
                title=sha((OUT/'menu_title_words.png').read_bytes()),
                buffers=offsets,tracks=sequence,triangles={item['name']:doc['accessors'][item['primitives'][0]['indices']]['count']//3 for item in doc['meshes']})
    (OUT/'animation.json').write_text(json.dumps(result,indent=2)+'\n')
    print('CGFX',len(content),offsets)
if __name__=='__main__':build()
