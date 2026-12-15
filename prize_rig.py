"""Pack the authored cash machine, prize and independent animated parts."""
import hashlib
import json
from pathlib import Path

import numpy as np
from scipy.spatial.transform import Rotation

from source_data import N, P, scn


def matrix(data):
    m = np.eye(4)
    m[:3, :3] = np.reshape(data[:9], (3, 3))
    m[:3, 3] = data[9:]
    return m


def frame(clip, row, part, space="world"):
    return matrix(clip["mesh_frames"][row][part][space + "_transform"])


def channels(scene, nodes, clip, channel=0):
    animator = next(node for node in nodes if node["path"] == clip["player_path"])
    library = animator["props"]["libraries"][""]["SubResource"]
    animation = scene.internal[library]["props"]["_data"][clip["clip"]]["SubResource"]
    props = scene.internal[animation]["props"]
    p = "tracks/%d/" % channel
    k = props[p + "keys"]
    assert props[p + "type"] == "value" and all(t == 1 for t in k["transitions"]["data"])
    times = np.array(k["times"]["data"]) * 60
    assert np.allclose(times, np.rint(times))
    return props[p + "path"]["NodePath"], props[p + "interp"], np.rint(times), np.array(
        [v["data"] for v in k["values"]])


def rotation_keys(rest, track):
    path, interp, times, values = track
    assert path.endswith(":rotation")
    ticks = np.arange(times[-1] - times[0] + 1) + times[0]
    if interp == 1:
        euler = np.stack([np.interp(ticks, times, col) for col in values.T], axis=1)
    else:
        # The lid is a non-looping cubic track. Its interior tangent is the
        # duration-weighted mean of adjacent slopes and its endpoint speeds are zero.
        assert interp == 2 and np.array_equal(times, [0, 18, 24])
        dt = np.diff(times)
        slopes = np.diff(values, axis=0) / dt[:, None]
        speed = (slopes[0] * dt[1] + slopes[1] * dt[0]) / dt.sum()
        from scipy.interpolate import CubicHermiteSpline
        euler = CubicHermiteSpline(times, values, [np.zeros(3), speed, np.zeros(3)])(ticks)
    out = np.repeat(rest[None], len(ticks), axis=0)
    out[:, :3, :3] = Rotation.from_euler("YXZ", euler[:, [1, 0, 2]]).as_matrix() * np.linalg.norm(
        rest[:3, :3], axis=0)
    return out


def sample(folder, clip):
    return json.loads((N / f"build/{folder}/c01_p{clip}_a001.json").read_bytes())


def motion(move):
    scene = scn("main")
    nodes = scene.nodes()
    path, mode, times, positions = channels(scene, nodes, move)
    assert path == ".:position" and mode == 1 and np.array_equal(times, [0, 240])
    delta = positions[0] - positions[-1]
    case = frame(move, -1, 2)
    handle = case @ rotation_keys(frame(move, 0, 6, "local"), channels(scene, nodes, move, 1))
    tracks = []
    audit = {}
    # Check reconstructed rotations against independent 12 Hz and 30 Hz Godot exports.
    for key, part in ((52, 4), (53, 5), (54, 3)):
        clip = sample("actions_v2_samples", key)
        assert clip["mesh_paths"][0] == move["mesh_paths"][part]
        local = rotation_keys(frame(clip, 0, 0, "local"), channels(scene, nodes, clip))
        tracks.append(local)
        error = 0.
        samples = 0
        for src in (clip, sample("full_samples", key)):
            for i, t in enumerate(src["times_seconds"]):
                actual = local[min(len(local)-1, round(t * 60))]
                error = max(error, float(np.abs(actual - frame(src, i, 0, "local")).max()))
                samples += 1
        assert error < .00002, (key, error)
        audit[key] = dict(samples=samples, max_error=error)
    left, right, hinge = tracks
    lid = case @ hinge
    assert len(left) == len(right) == 10 and len(lid) == len(handle) == 25
    static = np.stack([frame(move, -1, j) for j in range(21)])
    error = 0.
    samples = 0
    for src in (move, sample("full_samples", 55)):
        for i, sec in enumerate(src["times_seconds"]):
            t = round(60 * sec)
            world = static.copy()
            world[3] = lid[0]
            world[4] = lid[0] @ left[0]
            world[5] = lid[0] @ right[0]
            world[6] = handle[min(24, max(0, t - 240))]
            world[:, :3, 3] += delta * max(0, 1 - t / 240)
            ref = np.stack([frame(src, i, j) for j in range(21)])
            error = max(error, float(np.abs(world - ref).max()))
            samples += 1
    assert error < .00004, error
    audit[55] = dict(samples=samples, max_error=error)
    return delta, handle, lid, np.stack([left, right]), audit


def header(delta, handle, lid, latches):
    def lit(a):
        return "{" + ",".join(lit(v) if v.ndim else "%.9g" % v for v in a) + "}"

    def rows(keys):
        return lit(keys[..., :3, :].reshape(*keys.shape[:-2], 12).astype("<f4"))

    return """#pragma once
// Travel, both latch timers and lid are independent elapsed 60 Hz ticks.
static const float prizeTravel[3]=%s;
static const float prizeHandle[25][12]=%s;
static const float prizeLid[25][12]=%s;
static const float prizeLatch[2][10][12]=%s;
static inline void prizePose(float out[12], unsigned role, unsigned travel,
                             unsigned left, unsigned right, unsigned lid){
 const float *hinge=prizeLid[lid<24?lid:24];
 if(role==28||role==29){
  unsigned age=role==28?left:right;
  const float *latch=prizeLatch[role-28][age<9?age:9];
  // The latches stay on the moving lid after they have opened.
  for(unsigned r=0;r<3;r++)for(unsigned c=0;c<4;c++){
   const float *a=hinge+4*r;
   out[4*r+c]=a[0]*latch[c]+a[1]*latch[c+4]+a[2]*latch[c+8]+(c==3?a[3]:0.f);
  }
 }else if(role==26||role==27){
  unsigned tick=travel<=240?0:travel>=264?24:travel-240;
  const float *source=role==26?prizeHandle[tick]:hinge;
  for(unsigned i=0;i<12;i++)out[i]=source[i];
 }else{
  for(unsigned i=0;i<12;i++)out[i]=i%%5==0?1.f:0.f;
  // Only the extended rail exceeds the signed local coordinate range.
  if(role==23)out[3]=20.f;
 }
 if(travel<240)for(unsigned r=0;r<3;r++)out[4*r+3]+=prizeTravel[r]*((240-travel)/240.f);
}
""" % (lit(delta), rows(handle), rows(lid), rows(latches))


def build_prize(mesh, add, texture, images, find_mesh, load_surface, name):
    move = sample("actions_v2_samples", 55)
    paths = move["mesh_paths"]
    assert [Path(p).name for p in paths[21:]] == ["trig_latch left", "trig_latch right", "trig_lid"]
    assert all(Path(p).name.startswith("stack of bills") for p in paths[7:21])
    delta, handle, lid, latches, audit = motion(move)
    roles = [23, 24, 5, 27, 28, 29, 26] + [5] * 14
    start = len(images)
    parts = []
    groups = set()
    for j, role in enumerate(roles):
        assert "trig_" not in paths[j]
        obj = find_mesh(name, paths[j])
        # The case, base and bill stacks share their final world space. The
        # articulated parts keep local vertices for transforms supplied by prizePose.
        mat = move["mesh_frames"][-1][j]["world_transform"] if role < 26 else None
        offset = np.array([20., 0., 0.]) if role == 23 else 0
        bias = 1 if role in (23, 24) else 0
        count = 0
        for s, surface in enumerate(obj["surfaces"]):
            v = load_surface(obj, s, min(bias, len(surface["lod_triangles"])-1))
            pos = v["positions"]
            if mat is not None:
                m = matrix(mat)
                pos = pos @ m[:3, :3].T + m[:3, 3]
            assert np.abs(pos - offset).max() < 31.99
            count += len(v["triangles"])
            source = surface["material"]["texture_resource"]
            size = 128 if "carbon fiber" in source else 64 if "paper stack" in source else 256
            groups.add((role, texture(v["texture"], size)))
        mesh(obj, role, mat=mat, offset=offset, bias=bias)
        parts.append(dict(role=role, path=paths[j], triangles=count))
    triangles = sum(part["triangles"] for part in parts)
    code = header(delta, handle, lid, latches)
    (P / "build/prize_rig.h").write_text(code)
    result = dict(godot=audit, parts=parts, excluded=paths[21:], triangles=triangles,
                  batches=len(groups), maps_added=len(images)-start,
                  linear_bytes=triangles*48+sum(im.width*im.height*2 for im in images[start:]),
                  rail_origin=[20, 0, 0], travel_ticks=240, handle_end=264, latch_ticks=9, lid_ticks=24,
                  header_sha256=hashlib.sha256((P / "build/prize_rig.h").read_bytes()).hexdigest())
    (P / "build/prize_rig.json").write_text(json.dumps(result, indent=2))
    print("prize", triangles, "triangles", len(groups), "batches", result["maps_added"],
          "textures", result["linear_bytes"], "linear bytes")

