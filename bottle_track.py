"""Sample the original restroom bottle and linked lighting / UI curves at 60 Hz."""
import hashlib
import json
import os
import re
import shutil
import subprocess

import numpy as np

from source_data import N, P, RAW, path, scn
from full_geometry import find_mesh, load_surface

TEMP = P / "intermediate/bottle"
SAMPLES = N / "build/full_samples"
SCENE = "res://scenes/main.tscn"
BOTTLE = "restroom_CLUB/pill bottle main"
CLIPS = {
    "raise": "14_a002", "restore": "15_a000", "flash": "48_a001",
    "in": "03_a002", "out": "03_a003", "hide": "08_a001", "show": "08_a002",
}


def read(p):
    return json.loads(p.read_bytes())


def sample(scene):
    # Reuse the project's native sampler for the cubic keys. Only the bottle,
    # its parent and the camera need spatial nodes. Other channels are values.
    data = read(SAMPLES / "sampler_input.json")
    container = data["containers"][SCENE]
    assert container["source_sha256"] == hashlib.sha256(path("main").read_bytes()).hexdigest()
    container["nodes"] = [n for n in container["nodes"] if n["path"] in (".", "Camera", "restroom_CLUB", BOTTLE)]
    aliases = {a["id"][5:]: a for a in data["aliases"] if a["container"] == SCENE}
    selected = []
    for key in CLIPS.values():
        a = aliases[key]
        source = scene.internal[a["animation_resource"]]["props"]
        assert a["clip"] == source["resource_name"]
        for track in a["tracks"]:
            prefix = f"tracks/{track['source_track']}/"
            assert source[prefix+"path"]["NodePath"] == track["source_path"]
            for field in ("keys", "interp", "loop_wrap", "enabled"):
                track["native"][field] = source[prefix+field]
        a["fps"] = 60
        a["meshes"] = [m for m in a["meshes"] if m["path"] == BOTTLE]
        a["target_node_paths"] = []
        selected.append(a)
    data.update(aliases=selected, containers={SCENE: container}, fps=60)
    TEMP.mkdir(parents=True, exist_ok=True)
    (TEMP / "in.json").write_text(json.dumps(data))
    (TEMP / "project.godot").write_text('config_version=5\n[application]\nconfig/name="Restroom"\n')
    shutil.copyfile(N / "tools/full_sample.gd", TEMP / "sample.gd")
    godot = next((N.parent / "vendor/godot4.1").glob("*_console.exe"))
    cmd = [godot, "--headless", "--path", TEMP, "--log-file", TEMP / "log.txt",
           "--script", "res://sample.gd", "--", TEMP / "in.json", TEMP]
    env = dict(os.environ, **{k: str(TEMP) for k in ("APPDATA", "LOCALAPPDATA", "USERPROFILE", "TEMP", "TMP")})
    run = subprocess.run(cmd, env=env, capture_output=True, timeout=55, creationflags=subprocess.CREATE_NO_WINDOW)
    if run.returncode or b"FULL_NATIVE_EXPORT_COMPLETE" not in run.stdout:
        raise RuntimeError(run.stderr.decode(errors="replace")[:1200])
    return {tag: read(TEMP / f"c01_p{key}.json") for tag, key in CLIPS.items()}


def poses(clip):
    i = clip["mesh_paths"].index(BOTTLE)
    assert all(frame[i]["visible"] for frame in clip["mesh_frames"])
    return np.asarray([frame[i]["world_transform"] for frame in clip["mesh_frames"]])


def values(clip, i=0):
    data = clip["property_channels"][i]["values"]
    return np.asarray([v["data"] if isinstance(v, dict) else v for v in data])


def verify(clips):
    errors = {}
    for name, key in CLIPS.items():
        clip = clips[name]
        assert clip["fps"] == 60
        refs = [SAMPLES / f"c01_p{key}.json"]
        if name == "raise":
            refs.append(N / "build/actions_v2_samples/c01_p14_a002.json")
        for source in refs:
            ref = read(source)
            frames = np.rint(np.asarray(ref["source_times_seconds"]) * 60).astype(int)
            err = max(np.max(np.abs(values(ref, j)-values(clip, j)[frames]))
                      for j in range(len(ref["property_channels"])))
            if name == "raise":
                err = max(err, np.max(np.abs(poses(ref) - poses(clip)[frames])))
            assert err < 2e-5, (source, err)
            errors[f"{name}_{ref['fps']}Hz"] = float(err)
    idle = read(SAMPLES / "c01_p14_a005.json")
    assert np.allclose(poses(idle), poses(clips["raise"])[0], atol=1e-5, rtol=0)
    return errors


def lighting(nodes, clips, motion):
    # The PICA pass has one scalar for this mesh. Estimate relative exposure
    # at the bounding-box center from the two original OmniLight3Ds.
    def transform(i):
        data = nodes[i]["props"]["transform"]["data"]
        m = np.eye(4)
        m[:3, :3], m[:3, 3] = np.reshape(data[:9], (3, 3)), data[9:]
        return m

    def light(index, distance, power, radius):
        p = nodes[index]["props"]
        assert p.get("light_cull_mask", 0xffffffff) & nodes[1437]["props"]["layers"]
        tint = np.dot(p["light_color"]["data"][:3], [.2126, .7152, .0722])
        falloff = np.maximum(0, 1 - (distance/radius)**4)**2
        return tint * np.maximum(0, power) * falloff / distance**p.get("omni_attenuation", 1)

    mesh = find_mesh(SCENE, BOTTLE)
    points = np.concatenate([load_surface(mesh, j)["positions"] for j in range(len(mesh["surfaces"]))])
    center = np.r_[(points.max(0) + points.min(0))/2, 1]
    bottle = motion @ center
    main = (transform(954) @ transform(993))[:3, 3]
    distance = np.linalg.norm(bottle-main, axis=1)
    lift = light(993, distance, values(clips["raise"], 4), values(clips["raise"], 5))
    restore = light(993, distance[-1], values(clips["restore"], 1), values(clips["restore"]))
    flash_pos = motion[0] @ transform(1438)[:, 3]
    flash = light(1438, np.linalg.norm(flash_pos-bottle[0]), values(clips["flash"]),
                  nodes[1438]["props"].get("omni_range", 5))
    assert abs(restore[0]-lift[-1]) < 1e-5 and np.isclose(flash[0], flash[-1])
    return {"bottleLift": (lift/lift[0])**(1/2.2), "bottleRestore": (restore/restore[0])**(1/2.2),
            "bottleFlash": (1+flash[:-1]/lift[0])**(1/2.2)}


def generate():
    scene = scn("main")
    nodes = scene.nodes()
    assert nodes[1437]["path"] == BOTTLE and nodes[1438]["path"] == BOTTLE+"/light_pill flicker"
    assert nodes[993]["path"] == "backroom main parent/light main door3 LS"
    clips = sample(scene)
    errors = verify(clips)
    source = (RAW / "scripts/IntroManager.gd").read_text(encoding="utf-8")
    def delays(start, stop):
        section = source.split("func "+start)[1].split("func "+stop)[0]
        return [round(float(v)*60) for v in re.findall(r"create_timer\(([\d.]+),", section)]
    click, prompt, wait = delays("Interaction_PillBottle", "Interaction_CRT")
    reset, enable = delays("SelectedPill", "RevertCRT")
    assert (click+prompt, click+prompt+wait, reset, enable) == (54, 96, 123, 36)
    raw = poses(clips["raise"])
    motion = np.concatenate((raw[:, :9].reshape(-1, 3, 3), raw[:, 9:, None]), axis=2)
    assert motion.shape == (127, 3, 4)
    curves = lighting(nodes, clips, motion)
    for tag in ("in", "out"):
        v = values(clips[tag])
        curves["bottleFade"+tag.title()] = (v - v.min())/np.ptp(v)
    lines = ["#pragma once", "// Generated by bottle_track.py from main.scn via Godot 4.1.",
             f"enum {{ BOTTLE_PROMPT={click+prompt}, BOTTLE_RESET={reset}, BOTTLE_ENABLE={enable} }};"]
    def formatted(row):
        return "{" + ",".join(f"{x:.9e}f" for x in row) + "}"
    lines += [f"static const float bottleWorld[{len(motion)}][12]={{",
              *[formatted(m.ravel())+"," for m in motion], "};"]
    for name, row in curves.items():
        lines.append(f"static const float {name}[]={formatted(row)};")
    for key in ("show", "hide"):
        alpha = np.rint(values(clips[key])[:, 3] * 255).astype(int)
        lines.append("static const unsigned char bottle"+key.title()+"[]={"+",".join(map(str, alpha))+"};")
    output = P / "build/bottle_track.h"
    output.write_text("\n".join(lines)+"\n", encoding="ascii")
    report = dict(samples=len(raw), original_errors=errors, sha256=hashlib.sha256(output.read_bytes()).hexdigest(),
                  limits={key: [float(row.min()), float(row.max())] for key, row in curves.items()})
    (TEMP / "validation.json").write_text(json.dumps(report, indent=2))
    print(report)


if __name__ == "__main__":
    generate()
