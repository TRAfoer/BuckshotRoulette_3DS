extends SceneTree
func _initialize():
 var trn=load("res://en.translation")
 var strings={}
 for k in JSON.parse_string(FileAccess.get_file_as_string("res://keys.json")):
  var s=trn.get_message(k)
  if len(str(s)): strings[k]=str(s)
 var f=FileAccess.open("res://english.json", FileAccess.WRITE)
 f.store_string(JSON.stringify(strings,"  "))
 f.close()
 for id in JSON.parse_string(FileAccess.get_file_as_string("res://textures.json")):
  var t=CompressedTexture2D.new()
  if t.load("res://"+id+".ctex")!=OK:quit(2);return
  var im=t.get_image()
  if im==null:quit(4);return
  if im.is_compressed(): im.decompress()
  if im.save_png("res://"+id+".png")!=OK:quit(3);return
 quit()
