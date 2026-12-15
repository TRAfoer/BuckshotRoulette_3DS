extends SceneTree
func _initialize():
 for n in ["condensed","receipt","matrix","signature"]:
  var b=FileAccess.get_file_as_bytes("res://"+n+".fontdata")
  for i in 4:b[i]="GCPF".unicode_at(i)
  for i in 4:b[b.size()-4+i]="GCPF".unicode_at(i)
  var packed=FileAccess.open("res://"+n+".compressed",FileAccess.WRITE)
  packed.store_buffer(b)
  packed.close()
  var f=FileAccess.open_compressed("res://"+n+".compressed", FileAccess.READ, FileAccess.COMPRESSION_ZSTD)
  if not f:quit(1);return
  var out=FileAccess.open("res://"+n+".unpacked",FileAccess.WRITE)
  out.store_buffer(f.get_buffer(f.get_length()))
  out.close()
 quit()
