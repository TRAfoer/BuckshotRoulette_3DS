extends "res://visual.gd"

func obj(i):
	return node_map[config.paths[int(i)]]

func view_at(key):
	apply_snapshot(config.home)
	if key=="home":return
	var s=config.views[key]
	camera.global_position=Vector3(s.position[0],s.position[1],s.position[2])
	camera.global_rotation_degrees=Vector3(s.rotation_degrees[0],s.rotation_degrees[1],s.rotation_degrees[2])
	camera.fov=s.fov

func capture(label):
	for i in 12:await process_frame
	RenderingServer.force_draw(false)
	var image=viewport.get_texture().get_image()
	if image.save_png(config.output.path_join(label+".png"))!=OK:quit(2);return
	print("COLOR ",label)

func run():
	config=JSON.parse_string(FileAccess.get_file_as_string(OS.get_cmdline_user_args()[0]))
	source=JSON.parse_string(FileAccess.get_file_as_string(config.source_json))
	viewport=SubViewport.new()
	viewport.size=Vector2i(400,240)
	viewport.own_world_3d=true
	viewport.mesh_lod_threshold=0.0
	viewport.render_target_update_mode=SubViewport.UPDATE_ALWAYS
	root.add_child(viewport)
	reconstruct()
	viewport.positional_shadow_atlas_size=8192
	for i in 4:viewport.set_positional_shadow_atlas_quadrant_subdiv(i,Viewport.SHADOW_ATLAS_QUADRANT_SUBDIV_4)
	post.size=viewport.size
	stage("source_post")
	camera.keep_aspect=Camera3D.KEEP_HEIGHT
	for view in ["health_counter","home"]:
		view_at(view)
		if view=="home":
			obj(586).visible=false
			enable_ancestors(obj(460))
		for on in [false,true]:
			for lamp in config.blinks:
				obj(lamp[0]).set_surface_override_material(0,load_external(int(lamp[1]) if on else 200))
			await capture(view+("_on" if on else "_off"))
	view_at("enemy")
	obj(763).visible=false
	for on in [false,true]:
		for i in [1524,1525]:
			if on:enable_ancestors(obj(i))
			else:obj(i).visible=false
		await capture("eyes"+("_on" if on else "_off"))
	apply_snapshot(config.inverter)
	for on in [false,true]:
		for i in range(924,932):
			if on:enable_ancestors(obj(i))
			else:obj(i).visible=false
		await capture("inverter"+("_on" if on else "_off"))
	view_at("health_counter")
	enable_ancestors(obj(538))
	for i in range(539,575):obj(i).visible=false
	await capture("payout_off")
	for i in [540,572,573,574]:
		enable_ancestors(obj(i))
		if i==573:obj(i).text="125000"
		await capture("display_"+str(i))
		obj(i).visible=false
	view_at("defib_console")
	for item in config.console:
		obj(item[0]).global_transform=xform_rows(item[1])
		enable_ancestors(obj(item[0]))
	for on in [false,true]:
		for i in range(1243,1248):
			if on:enable_ancestors(obj(i))
			else:obj(i).visible=false
		await capture("console"+("_on" if on else "_off"))
	apply_snapshot(config.form)
	for i in range(1741,1748):obj(i).visible=false
	for i in range(1725,1731):obj(i).visible=false
	await capture("waiver_off")
	for i in range(1725,1731):enable_ancestors(obj(i))
	await capture("waiver_led")
	for i in range(1741,1748):enable_ancestors(obj(i))
	await capture("waiver_text")
	print("COLOR DONE")
	quit()
