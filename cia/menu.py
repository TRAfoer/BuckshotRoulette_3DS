"""Export the original menu's transparent title and render the unlabelled set."""
from pathlib import Path
import hashlib, json, os, shutil, subprocess, sys, struct

ROOT = Path(__file__).resolve().parent
P = ROOT.parent
WORK = ROOT / 'work/menu'
OUT = ROOT / 'out'
WORK.mkdir(exist_ok=True,parents=True)
OUT.mkdir(exist_ok=True)
sys.path.insert(0,str(P))
from workspace_paths import reference_godot, scene_config
from source_data import RAW, N, path, scn
from PIL import Image

STUDY=P/'support/scene'
SOURCE=N.parent/'nds_single_player_assets/build/native_sources/c00_menu.json'
menu=scn('menu')
nodes=menu.nodes()
material=menu.internal[nodes[296]['props']['material_override']['SubResource']]['props']
assert nodes[296]['path']=='title' and material['transparency']==1
assert material['albedo_texture']=={'ExtResource':57}
assert menu.ext[57]['path']=='res://misc/logo1 main buckshot2.png'
def sha(f):
 return hashlib.sha256(f.read_bytes()).hexdigest()

def invoke(program,folder,script,args):
 folder.mkdir(parents=True,exist_ok=True)
 (folder/'extract.gd').write_text(script,encoding='utf-8')
 log=folder/'program.log'
 env=os.environ.copy()
 for variable in ('APPDATA','LOCALAPPDATA','TMP','TEMP','TMPDIR','USERPROFILE','HOME','XDG_CACHE_HOME'):
  env[variable]=str(WORK)
 with log.open('wb') as stream:
  result=subprocess.run([str(program),'--path',str(folder),'--log-file',str(folder/'godot.log'),
   '--script','res://extract.gd',*args],cwd=folder,env=env,stdout=stream,stderr=subprocess.STDOUT,
   creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),timeout=90)
 text=log.read_text(encoding='utf-8',errors='replace')
 if result.returncode or 'ERROR:' in text or 'EXPORT DONE' not in text:
  raise RuntimeError(text[-2200:])
 print(text.splitlines()[0],flush=True)

def textures():
 folder=WORK/'textures'
 folder.mkdir(parents=True,exist_ok=True)
 (folder/'project.godot').write_text('config_version=5\n[application]\nconfig/name="Read Menu Texture"\n')
 files={57:'menu_title',51:'menu_brass',52:'menu_brass_normal',53:'menu_red',54:'menu_metal_normal',55:'menu_blue'}
 sources={name:menu.ext[i]['path'].split('/')[-1] for i,name in files.items()}
 # Check the remaining exported title variants once in the staging folder.
 for i,asset in enumerate(sorted((RAW/'misc').glob('*.png.import'))):
  if asset.name.startswith(('logo1 main','title_buckshot')) and asset.stem!=sources['menu_title']:
   sources['alternate'+str(i)]=asset.stem
 records={}
 for key,name in sources.items():
  src,=list((RAW/'.godot/imported').glob(name+'-*.ctex'))
  shutil.copyfile(src,folder/(key+'.ctex'))
  records[key]={'texture':src.relative_to(RAW).as_posix(),'sha256':sha(src)}
 (folder/'textures.json').write_text(json.dumps(list(sources)))
 script='''extends SceneTree
func _initialize():
 for key in JSON.parse_string(FileAccess.get_file_as_string("res://textures.json")):
  var t=CompressedTexture2D.new()
  if t.load("res://"+key+".ctex")!=OK:quit(2);return
  var img=t.get_image()
  if img==null:quit(3);return
  if img.is_compressed() and img.decompress()!=OK:quit(4);return
  if img.save_png("res://"+key+".png")!=OK:quit(5);return
  if key=="menu_title":
   # The existing image has an empty band between the name and the credit.
   var words=img.get_region(Rect2i(0,0,img.get_width(),856))
   var byline=img.get_region(Rect2i(0,856,img.get_width(),img.get_height()-856))
   if words.get_region(words.get_used_rect()).save_png("res://menu_title_words.png")!=OK:quit(6);return
   if byline.get_region(byline.get_used_rect()).save_png("res://menu_credit.png")!=OK:quit(7);return
  if key.begins_with("alternate") or key=="menu_title":
   img.resize(320,180,Image.INTERPOLATE_LANCZOS)
   img.save_png("res://"+key+"_check.png")
 print("EXPORT DONE")
 quit()
'''
 engine,=list((N.parent/'vendor/godot4.1').glob('*_console.exe'))
 invoke(engine,folder,script,['--headless'])
 with Image.open(folder/'menu_title.png') as im:
  assert im.size==(1920,1080) and im.mode=='RGBA' and im.getchannel('A').getextrema()==(0,255)
  assert im.getchannel('A').crop((0,845,1920,870)).getbbox() is None
 for key in [*files.values(),'menu_title_words','menu_credit']:
  shutil.copyfile(folder/(key+'.png'),OUT/(key+'.png'))
 return records


def backgrounds():
 # Reuse the project's visual-only renderer for meshes, materials, light
 # masks, environment and posterization. Nothing in the game scripts runs.
 native=json.loads(SOURCE.read_bytes())
 assert native['source_sha256']==sha(path('menu')) and len(native['nodes'])==len(nodes)
 assert native['nodes'][296]['path']==nodes[296]['path']
 assert all(q['path']=='title' or q['path'].startswith('shell waterfall')
            for q in nodes if q['type']=='MeshInstance3D')
 assert nodes[19]['type']=='Camera3D' and nodes[19]['props']['fov']==54
 assert all(nodes[i]['type']=='OmniLight3D' for i in (279,280))
 assert nodes[26]['props']['material']=={'SubResource':8}
 cfg=scene_config(STUDY/'menu.json')
 assert cfg['env_id']==1 and cfg['shader_id']==8
 d=WORK/'render'
 d.mkdir(parents=True,exist_ok=True)
 cfg.update(source_json=SOURCE.as_posix(),raw=RAW.as_posix())
 (d/'menu.json').write_text(json.dumps(cfg))
 shutil.copyfile(STUDY/'godot/project.godot',d/'project.godot')
 visual=STUDY/'godot/visual.gd'
 script=visual.read_text(encoding='utf-8-sig').split('func run():',1)[0].expandtabs(1)+'''func run():
 config=JSON.parse_string(FileAccess.get_file_as_string("res://menu.json"))
 source=JSON.parse_string(FileAccess.get_file_as_string(config.source_json))
 viewport=SubViewport.new()
 viewport.size=Vector2i(960,540)
 viewport.own_world_3d=true
 viewport.mesh_lod_threshold=0.0
 viewport.render_target_update_mode=SubViewport.UPDATE_ALWAYS
 root.add_child(viewport)
 reconstruct()
 node_map["title"].visible=false
 camera.make_current()
 stage("source_post")
 var set3d=Node3D.new()
 set3d.name="Menu"
 var total=0
 for key in node_map:
  var obj=node_map[key]
  if not obj is MeshInstance3D or not obj.is_visible_in_tree():continue
  if not str(key).begins_with("shell waterfall"):quit(16);return
  var instance=MeshInstance3D.new()
  instance.name=str(key).replace("/","_")
  instance.mesh=obj.mesh
  instance.material_override=obj.material_override
  for m in obj.mesh.get_surface_count():
   instance.set_surface_override_material(m,obj.get_surface_override_material(m))
  instance.transform=obj.global_transform
  set3d.add_child(instance)
  total+=1
 if total!=7:quit(15);return
 for job in [["menu_background",960,540,true],["menu_background_hd",1920,1080,true],["menu_background_lit",1920,1080,false]]:
  viewport.size=Vector2i(job[1],job[2])
  post.size=viewport.size
  post.visible=job[3]
  for j in 8:await process_frame
  RenderingServer.force_draw(false)
  var img=viewport.get_texture().get_image()
  if img.save_png("res://"+job[0]+".png")!=OK:quit(14);return
 var gltf=GLTFDocument.new()
 var state=GLTFState.new()
 if gltf.append_from_scene(set3d,state)!=OK:quit(12);return
 if gltf.write_to_filesystem(state,ProjectSettings.globalize_path("res://menu_waterfall.glb"))!=OK:quit(13);return
 set3d.free()
 print("EXPORT DONE")
 quit(0)
'''
 program=reference_godot()
 invoke(program,d,script,['--rendering-method','forward_plus','--rendering-driver','vulkan','--position','-32000,-32000','--disable-vsync'])
 for stem,size in [('menu_background',(960,540)),('menu_background_hd',(1920,1080)),('menu_background_lit',(1920,1080))]:
  f=d/(stem+'.png')
  with Image.open(f) as im:
   assert im.size==size and im.getextrema()[0][1]>40
  shutil.copyfile(f,OUT/f.name)
 model=d/'menu_waterfall.glb'
 raw=model.read_bytes()
 magic,version,size,n,kind=struct.unpack_from('<4s3I4s',raw)
 assert (magic,version,size,kind)==(b'glTF',2,len(raw),b'JSON')
 glb=json.loads(raw[20:20+n])
 assert len([k for k in glb['nodes'] if 'mesh' in k])==7 and not any('title' in k.get('name','') for k in glb['nodes'])
 assert all('bufferView' in im for im in glb['images'])
 shutil.copyfile(model,OUT/model.name)
 return dict(engine=program.stem,renderer=sha(visual),source_export=sha(SOURCE),post_shader=8,
             camera=19,fov=54,lights=[279,280],geometry=[284,285,286,291,292,293,294],
             pose_seconds=0,mesh_nodes=7,embedded_images=len(glb['images']))

if __name__=='__main__':
 records=textures()
 render=backgrounds()
 outputs={f.name:sha(f) for pat in ('menu*.png','menu*.glb') for f in OUT.glob(pat)}
 data=dict(scene=sha(path('menu')),title_node=296,material=38,texture=57,
           title='res://misc/logo1 main buckshot2.png',textures=records,background=render,outputs=outputs)
 (OUT/'menu_assets.json').write_text(json.dumps(data,indent=2)+'\n')
 print('Exported',sorted(outputs))
