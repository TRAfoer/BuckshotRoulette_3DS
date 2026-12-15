"""Build the two rising consoles and their display from the supplied main scene."""
import hashlib
import json
import os
import shutil
import struct
import subprocess

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.spatial.transform import Rotation

from source_data import P, N, RAW, scn
from color_fit import vertex_rgb


PARTS = (1230, 1231, 1232, 1233, 1236, 1237, 1238, 1239)
# InitialSetup in DefibCutter.gd, at 60 Hz from the end of the dialogue.
# All position tracks are linear. Only the 0.1 s rotations need a key per tick.
KEYS = (36, 216, 453, 454, 455, 456, 457, 458, 459, 483, 519, 603)


def matrix(data):
    m = np.eye(4)
    m[:3, :3] = np.reshape(data[:9], (3, 3))
    m[:3, 3] = data[9:]
    return m


def local(node):
    prop = node["props"].get("transform")
    return matrix(prop["data"]) if prop else np.eye(4)


def rig(scene, nodes):
    def tracks(animator, clip, targets):
        library = nodes[animator]["props"]["libraries"][""]["SubResource"]
        key = scene.internal[library]["props"]["_data"][clip]["SubResource"]
        props = scene.internal[key]["props"]
        assert props["resource_name"] == clip
        for i, target in enumerate(targets):
            p = "tracks/%d/" % i
            path, field = props[p + "path"]["NodePath"].rsplit(":", 1)
            assert nodes[target]["path"].endswith(path) if path != "." else nodes[animator]["parent"] == target
            assert props[p + "type"] == "value" and props[p + "interp"] == 1
            k = props[p + "keys"]
            assert all(t == 1 for t in k["transitions"]["data"])
            times = np.array(k["times"]["data"]) * 60
            assert np.allclose(times, np.rint(times))
            yield target, field, np.rint(times), np.array([v["data"] for v in k["values"]])
        assert "tracks/%d/keys" % len(targets) not in props

    # The three AnimationPlayers update disjoint nodes during the second half.
    clips = [(36, list(tracks(1228, "initial setup", [1236, 1230]))),
             (453, list(tracks(1235, "open", [1233]))),
             (453, list(tracks(1241, "open", [1239]))),
             (483, list(tracks(1228, "main setup", [1236, 1230, 1237, 1231])))]
    for start, channels in clips:
        for _, _, times, _ in channels:
            assert all(start + t in KEYS for t in times)

    root = local(nodes[1218]) @ local(nodes[1227]) @ local(nodes[1229])
    rest = {j: local(nodes[j]) for j in PARTS}

    def sample(t):
        pose = {j: m.copy() for j, m in rest.items()}
        for start, channels in clips:
            if t < start:
                continue
            for j, field, times, values in channels:
                v = np.array([np.interp(t - start, times, column) for column in values.T])
                if field == "position":
                    pose[j][:3, 3] = v
                else:
                    assert field == "rotation"
                    # Node3D keeps each axis's scale when replacing Euler angles.
                    basis = Rotation.from_euler("YXZ", v[[1, 0, 2]]).as_matrix()
                    pose[j][:3, :3] = basis * np.linalg.norm(rest[j][:3, :3], axis=0)
        world = {1229: root}
        for j in PARTS:
            world[j] = world[nodes[j]["parent"]] @ pose[j]
        return np.stack([world[j] for j in PARTS])

    packed = np.stack([sample(t)[:, :3, :] for t in KEYS], axis=1).astype("<f4")
    # Compare to separately sampled Godot transforms kept with the DS project.
    errors = {}
    for clip, slot in (("41_a001", None), ("42_a002", 3), ("43_a002", 7)):
        ref = json.loads((N / ("build/full_samples/c01_p" + clip + ".json")).read_bytes())
        assert ref["mesh_paths"] == [nodes[j]["path"] for j in (PARTS if slot is None else [PARTS[slot]])]
        error = 0.
        for sec, frame in zip(ref["times_seconds"], ref["mesh_frames"], strict=True):
            if slot is None:
                expected = np.stack([matrix(obj["world_transform"]) for obj in frame])
                actual = sample(36 + 60 * sec)
            else:
                expected = matrix(frame[0]["local_transform"])
                moved = sample(min(459, 453 + 60 * sec))
                actual = np.linalg.solve(moved[slot - 1], moved[slot])
            error = max(error, float(np.abs(actual - expected).max()))
        assert error < 2e-5, (clip, error)
        errors[clip] = {"samples": len(ref["mesh_frames"]), "max_error": error}

    # Validate the compact piecewise schedule at every integer gameplay tick.
    err = 0.
    for t in range(664):
        phase = np.interp(t, KEYS, np.arange(len(KEYS)))
        a = int(phase)
        actual = packed[:, a] + (phase - a) * (packed[:, min(a + 1, len(KEYS) - 1)] - packed[:, a])
        err = max(err, float(np.abs(actual - sample(t)[:, :3]).max()))
    assert err < 1e-5
    return packed, {"godot": errors, "interpolation_ticks": 664, "max_error": err}


def write_header(packed):
    def lit(a):
        return "{" + ",".join(lit(v) if v.ndim else "%.9g" % v for v in a) + "}"
    data = packed.reshape(8, len(KEYS), 12)
    code = """#pragma once
// Ticks are relative to the start of InitialSetup. interp() expects a normalized index.
static inline float consolePhase(unsigned t){
 static const unsigned short key[] = {%s};
 const unsigned last=sizeof key/sizeof *key-1;
 if(t<=key[0])return 0.f;
 for(unsigned i=0;i<last;i++){
  if(t<key[i+1])return (i+(float)(t-key[i])/(key[i+1]-key[i]))/last;
 }
 return 1.f;
}
static const float consoleMotion[8][%d][12]={
%s
};
""" % (",".join(map(str, KEYS)), len(KEYS), ",\n".join(lit(part) for part in data))
    (P / "build/console_rig.h").write_text(code)


def load_font(source, size):
    # Use the same Godot 4.1 decompressor as type_assets.py on the source font.
    base = P / "intermediate/console_font"
    base.mkdir(exist_ok=True)
    shutil.copyfile(source, base / "hydrogen.fontdata")
    script = (P / "fonts.gd").read_text().replace('["condensed","receipt","matrix","signature"]', '["hydrogen"]')
    assert '["hydrogen"]' in script
    (base / "fonts.gd").write_text(script)
    (base / "project.godot").write_text('config_version=5\n[application]\nconfig/name="Console Font"\n')
    godot = next((N.parent / "vendor/godot4.1").glob("*_console.exe"))
    subprocess.run([godot, "--headless", "--path", base, "--script", "res://fonts.gd"],
                   env=dict(os.environ, APPDATA=str(base), LOCALAPPDATA=str(base), USERPROFILE=str(base)),
                   creationflags=subprocess.CREATE_NO_WINDOW, timeout=30, check=True)
    raw = (base / "hydrogen.unpacked").read_bytes()
    for i in range(500, len(raw)-8):
        if raw[i:i+4] != bytes.fromhex("00010000"):
            continue
        n = struct.unpack_from("<I", raw, i-4)[0]
        if 10000 < n <= len(raw)-i:
            (base / "hydrogen.font").write_bytes(raw[i:i+n])
            return ImageFont.truetype(str(base / "hydrogen.font"), size)
    raise ValueError("Console font data missing")




def display(scene, nodes, add, images):
    rows = nodes[1243:1248]
    order = [r["NodePath"].removeprefix("../../") for r in nodes[36]["props"]["consoleArray"]]
    assert order == [r["path"] for r in rows]
    prop = rows[0]["props"]
    font_name = scene.ext[prop["font"]["ExtResource"]]["path"].split("/")[-1]
    assert font_name == "hydrogen.ttf"
    source = next((RAW / ".godot/imported").glob(font_name + "-*.fontdata"))
    size = prop.get("font_size", 32)
    font = load_font(source, size)
    atlas = Image.new("RGBA", (256, 128))
    mapslot = len(images)
    lines = []
    # 400x240 close-up yields 0.35 LCD pixel per Hydrogen source pixel.
    # Keep the per-texel luminance so the 7-step hardware grade preserves fine strokes.
    for i, node in enumerate(rows):
        p = node["props"]
        assert node["parent"] == 1242 and p["font"] == prop["font"] and p.get("font_size", 32) == size
        assert p["horizontal_alignment"] == p["vertical_alignment"] == 0
        assert p["modulate"]["data"] == [0, 1, 0, 1]
        origin = local(nodes[1242]) @ local(node)
        w = int(np.ceil(font.getlength(p["text"])))
        h = sum(font.getmetrics())
        source_line = Image.new("L", (w, h))
        ImageDraw.Draw(source_line).text((0, 0), p["text"], font=font, fill=255)
        width, height = round(w*.35), round(h*.35)
        ink = source_line.resize((width, height), Image.Resampling.LANCZOS)
        shade = ink.point(lambda k: min(255, round(k * 1.45)))
        alpha = ink.point(lambda k: 255 if k > 20 else 0)
        tile = Image.merge("RGBA", (shade, shade, shade, alpha))
        left, top = 1, 1 + i*24
        assert width + left < atlas.width and height + top < atlas.height
        atlas.paste(tile, (left, top))
        rect = np.array([[0, 0], [1, 0], [1, 1], [0, 1]])[[0, 1, 2, 0, 2, 3]]
        uv = (rect * [width, height] + [left, top]) / atlas.size
        xy = rect * [w, -h] * p.get("pixel_size", .005)
        points = xy @ origin[:3, :2].T + origin[:3, 3]
        add(18 + i, points, uv, vertex_rgb('console'), mapslot)
        lines.append({"role": 18+i, "text": p["text"], "origin": origin[:3, 3].tolist(),
                      "atlas": [left, top, width, height]})
    images.append(atlas)
    return {"font": font_name, "font_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
            "lines": lines}


def build_console(mesh, add, texture, images, find_mesh, load_surface, name):
    scene = scn("main")
    nodes = scene.nodes()
    packed, report = rig(scene, nodes)
    start = len(images)
    triangles = 0
    parts = []
    for i, index in enumerate(PARTS):
        obj = find_mesh(name, nodes[index]["path"])
        # Prime the shared atlas registry before mesh() chooses its default size.
        # The panel occupies the whole upper display during its closeup.
        bias = (2, 0, 4, 3)[i % 4]
        count = 0
        for s, surface in enumerate(obj["surfaces"]):
            level = min(bias, len(surface["lod_triangles"]) - 1)
            attrs = load_surface(obj, s, level)
            assert np.abs(attrs["positions"]).max() < 31.99
            src = attrs["texture"]
            if src:
                texture(src, 256 if "device panel" in surface["material"]["texture_resource"] else 128)
            count += len(attrs["triangles"])
        mesh(obj, 10+i, bias=bias)
        triangles += count
        parts.append({"role": 10+i, "node": index, "path": obj["node_path"], "triangles": count})
    report.update(display(scene, nodes, add, images))
    assert len(images) <= 20
    report.update(keys=KEYS, parts=parts, triangles=triangles+10, maps_added=len(images)-start,
                  added_linear_bytes=(triangles+10)*3*16+sum(im.width*im.height*2 for im in images[start:]))
    write_header(packed)
    (P / "build/console_rig.json").write_text(json.dumps(report, indent=2))
    print("console", report["triangles"], "triangles", report["maps_added"], "textures",
          report["added_linear_bytes"], "linear bytes")

