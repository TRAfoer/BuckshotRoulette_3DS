extends Node3D

const Socket = preload("res://scripts/CameraSocket.gd")
# Matches bridge/camera.h. Only HELD and PAUSE are level-triggered.
enum { BATH, CORRIDOR, TABLE, OTHER, LAB }
enum { SWITCH = 1, ZOOM = 2, SHAKE = 4, FILTER = 8, HELD = 16, PAUSE = 32 }
const TICK_RATE = 60.0
const ZOOM_TICKS = 25
const MAX_ZOOM = 1.24

@onready var camera = $Camera3D
@onready var shaker = $Shaker
var sockets = []
var room := OTHER
var in_lab := false
var lab_zoom := false
var lab_filter := false
var game_filter := false
var zoom_ticks := 0
var shake_left := 0
var frames := 0
var motion := 0

func _ready():
    # Keep the original shake implementation but advance it only on game ticks.
    # SceneTree frames during a pause or a slow SD read must not advance it.
    shaker.set_process(false)
    for label in ["Bathroom", "Corridor", "Table", "Other"]:
        var socket = Socket.new()
        socket.socketName = label
        socket.fov = camera.fov
        sockets.append(socket)

func stop_shake():
    shake_left = 0
    shaker.shake_timer = 0.0
    shaker._process(0.0)

func drive(place: int, flags: int, ticks: int):
    if flags & PAUSE:
        return
    frames += 1
    ticks = maxi(ticks, 0)
    var leaving_lab = in_lab and place != LAB
    if in_lab != (place == LAB):
        in_lab = place == LAB
        lab_zoom = false
        lab_filter = false
        room = BATH
        zoom_ticks = 0
        stop_shake()
    if in_lab:
        if flags & SWITCH:
            room = CORRIDOR if room == BATH else BATH
        if flags & ZOOM:
            lab_zoom = not lab_zoom
        if flags & FILTER:
            lab_filter = not lab_filter
    else:
        room = place if place >= BATH and place <= TABLE else OTHER
        if flags & FILTER:
            game_filter = not game_filter
    var base: float = sockets[room].fov
    if room == OTHER or leaving_lab:
        zoom_ticks = 0
        camera.fov = base
        if shake_left:
            stop_shake()
        return

    # Preserve each native lens. Only the relative focal length goes to PICA200.
    var held = lab_zoom if in_lab else bool(flags & HELD)
    zoom_ticks = clampi(zoom_ticks + (ticks if held else -ticks), 0, ZOOM_TICKS)
    var zoom = lerpf(1.0, MAX_ZOOM, smoothstep(0.0, ZOOM_TICKS, zoom_ticks))
    camera.fov = rad_to_deg(2.0 * atan(tan(deg_to_rad(base * 0.5)) / zoom))

    if flags & SHAKE:
        shaker.Shake()
        shake_left = roundi(shaker.duration * TICK_RATE)
    if shake_left > 0:
        # Same random samples and decay at 30 or 60 fps. Bound catch-up by the
        # remaining effect duration and restore the exact initial offsets at EOF.
        var count = mini(ticks, shake_left)
        for i in range(count):
            shaker._process(1.0 / TICK_RATE)
        shake_left -= count
        if not shake_left:
            stop_shake()
    if camera.h_offset != 0.0 or camera.v_offset != 0.0:
        motion += 1

func sample():
    var base: float = sockets[room].fov
    var zoom = tan(deg_to_rad(base * 0.5)) / tan(deg_to_rad(camera.fov * 0.5))
    if camera.h_offset != 0.0 or camera.v_offset != 0.0:
        zoom = maxf(zoom, 1.055)
    return [clampf(zoom, 1.0, MAX_ZOOM), camera.h_offset, camera.v_offset,
            int(lab_filter if in_lab else game_filter), room, frames, motion]
