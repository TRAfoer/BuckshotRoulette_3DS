extends SceneTree

var rig
var failures := 0
var checks := 0

func _initialize():
    run.call_deferred()

func check(ok: bool, label: String):
    checks += 1
    if not ok:
        failures += 1
        push_error(label)

func step(place: int, flags: int, ticks: int):
    rig.drive(place, flags, ticks)
    var view = rig.sample()
    check(view.size() == 7 and rig.sample() == view, "Unstable sample")
    for i in range(7):
        check(typeof(view[i]) == (TYPE_FLOAT if i < 3 else TYPE_INT), "Unexpected bridge field type")
    return view

func reset_view(view, room: int, filter: int):
    check(view.slice(0, 5) == [1.0, 0.0, 0.0, filter, room], "Unexpected rest state " + str(view))

func run():
    rig = load(ProjectSettings.get_setting("application/run/main_scene")).instantiate()
    root.add_child(rig)
    await process_frame
    check(rig.get_child_count() == 2 and not rig.shaker.is_processing(), "Unexpected automatic scene processing")
    check(rig.sample() == [1.0, 0.0, 0.0, 0, 3, 0, 0], "Initial camera")
    for place in [0, 1, 2]:
        reset_view(step(place, 0, 0), place, 0)
        var a = step(place, 16, 8)
        var b = step(place, 16, 8)
        var c = step(place, 16, 9)
        check(a[0] > 1.0 and b[0] > a[0] and c[0] > b[0], "Hold zoom")
        check(is_equal_approx(c[0], 1.24), "Magnification endpoint")
        check(step(place, 0, 9)[0] == b[0], "Zoom reversal")
        reset_view(step(place, 0, 16), place, 0)
    reset_view(step(2, 8, 1), 2, 1)
    var shake = step(2, 4, 1)
    check(shake[0] == 1.055 and shake[6] == 1, "Shake edge protection")
    check(absf(shake[1]) + absf(shake[2]) > 0.0, "Shaker did not run")
    await process_frame
    await process_frame
    check(rig.sample() == shake, "SceneTree advanced the shaker twice")
    check(step(4, 63, 90) == shake, "Pause changed effects or counters")
    reset_view(step(2, 0, 41), 2, 1)
    step(2, 20, 13)
    reset_view(step(3, 20, 1), 3, 1)

    reset_view(step(4, 0, 0), 0, 0)
    var lab = step(4, 1 | 2 | 4 | 8, 2)
    check(lab[3] == 1 and lab[4] == 1 and lab[6] > shake[6], "Lab switch, zoom, shake, filter")
    check(step(4, 32 | 1 | 8, 80) == lab, "Lab pause")
    var parked = step(4, 0, 44)
    check(is_equal_approx(parked[0], 1.24) and parked[1] == 0 and parked[2] == 0, "Lab zoom and recovery")
    reset_view(step(4, 1 | 2 | 8, 25), 0, 0)
    step(4, 1 | 2 | 4, 17)
    reset_view(step(2, 0, 1), 2, 1)
    reset_view(step(4, 0, 1), 0, 0)
    reset_view(step(3, 0, 1), 3, 1)

    # Replay 42 simulation ticks in different-sized groups with the same random stream.
    var reference = []
    for stride in [1, 2, 3, 6]:
        seed(1799)
        for t in range(0, 42, stride):
            var s = step(1, (4 if t == 0 else 0) | 16, stride)
            check(absf(s[1]) <= 0.04501 and absf(s[2]) <= 0.04501, "Offset range")
            if stride == 1:
                reference.append(s.slice(0, 5))
            else:
                check(s.slice(0, 5) == reference[t + stride - 1], "Tick-dependent drift")
        reset_view(step(3, 0, 1), 3, 1)
    check(reference[41][1] == 0.0 and reference[41][2] == 0.0, "Duration endpoint")
    print("R24 camera assertions ", checks, " failures ", failures, " final view ", rig.sample())
    if failures == 0:
        print("R24 CAMERA CHECK PASSED")
    quit(0 if failures == 0 else 1)
