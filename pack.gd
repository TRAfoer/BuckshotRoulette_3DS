extends SceneTree

func _initialize():
    var writer = PCKPacker.new()
    var err = writer.pck_start(ProjectSettings.globalize_path("res://camera.staging"))
    for file in ["project.godot", "camera.tscn", "camera.gd", "scripts/CameraSocket.gd", "scripts/CameraShaker.gd"]:
        if err == OK:
            err = writer.add_file("res://" + file, ProjectSettings.globalize_path("res://" + file))
    if err == OK:
        err = writer.add_file("res://.godot/global_script_class_cache.cfg", ProjectSettings.globalize_path("res://global_script_class_cache.cfg"))
    if err == OK:
        err = writer.flush()
    print("Camera pack status ", err)
    quit(err)
