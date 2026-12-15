"""Convert the game's own result labels, monitor readouts and choice keycaps."""
import json
import math
import re
from PIL import Image, ImageDraw, ImageFont
import numpy as np

from source_data import N, P, RAW, scn
from full_geometry import find_mesh, load_surface
from monitor import aperture, matrix_label

BUILD = P / "build"
TYPE = P / "intermediate/type"
LANCZOS = Image.Resampling.LANCZOS


def literal(data):
    return json.dumps(np.asarray(data).tolist(), separators=(",", ":")).replace("[", "{").replace("]", "}")


def keycaps():
    """Read just the UV islands on the two top faces, excluding their stems."""
    sample = json.loads((N / "build/full_samples/c01_p59_a002.json").read_bytes())
    with Image.open(P / "intermediate/ui/stereo.png") as image:
        for answer in ("yes", "no"):
            path = next(k for k in sample["mesh_paths"] if k.endswith("/double " + answer + " mesh"))
            surface = load_surface(find_mesh("res://scenes/main.tscn", path), 0)
            assert surface["texture"]["source_path"] == "res://misc/yes no stereo lingual.png"
            tri = surface["uvs"][surface["triangles"].reshape(-1, 3)] * image.size
            top = tri[np.ptp(tri[:, :, 0], axis=1) > image.width * .6]
            assert len(top) == 2
            bbox = tuple(map(round, np.r_[top.min((0, 1)), top.max((0, 1))]))
            tile = image.crop(bbox).convert("RGB")
            yield answer, bbox, tile.resize((86, round(86*tile.height/tile.width)), LANCZOS)


def make_choices(out, scene, nodes):
    for i, (answer, bbox, tile) in enumerate(keycaps()):
        parent = nodes[270 + i*3]["props"]
        bracket = nodes[272 + i*3]["props"]
        assert scene.ext[bracket["texture"]["ExtResource"]]["path"] == "res://misc/bracket selection_wide1.png"
        # The touch crop shares the upper display's 540-to-240 vertical scale.
        w = 265 * parent["scale"]["data"][0] * bracket["scale"]["data"][0]
        cx = 160 + (parent["offset_left"] + w/2 - 480) * 240/540
        assert abs(cx - (103, 217)[i]) < 4
        r, g, b = np.asarray(tile, dtype=np.uint32).transpose(2, 0, 1)
        packed = (r << 24) | (g << 16) | (b << 8) | 255
        rows = [c for j in range(tile.height) for c in (0, tile.width, j * tile.width)]
        name = "payout_" + answer
        out.append(f"// {answer} top face {bbox}")
        out.append(f"static const unsigned short {name}Rows[]={literal(rows)};")
        out.append(f"static const unsigned {name}Pixels[]={literal(packed.ravel())};")
        out.append(f"static const Sprite {name}={{{tile.width},{tile.height},{name}Rows,{name}Pixels}};")


def make_readouts(out, scene, nodes, translations):
    """Project the authored Label3D centers, glyphs and line spacing onto the glass."""
    glass = aperture()[0] - [0, .003, -.010]
    ratio = [256, 64] / np.ptp(glass[:, :2], axis=0)
    corner = glass[:, :2].max(0)
    world = {}
    for n in nodes[:575]:
        p, path = n["props"], n["path"]
        m = np.eye(4)
        if "transform" in p:
            t = p["transform"]["data"]
            m[:3, :3], m[:3, 3] = np.reshape(t[:9], (3, 3)), t[9:]
        m = world[path] = world.get(path.rpartition("/")[0], np.eye(4)) @ m
        i = n["index"]
        if i not in (572, 573, 574):
            continue
        source = scene.ext[p["font"]["ExtResource"]]["path"]
        assert source == ("res://fonts/fake receipt.otf" if i == 574 else "res://fonts/DOTMATRI.TTF")
        assert p["modulate"]["data"] == [0, 1, 0, 1]
        f = ImageFont.truetype(TYPE / ("receipt.font" if i == 574 else "matrix.font"), p["font_size"])
        center = (corner - m[:2, 3]) * ratio
        scale = abs(m[:2, :2].sum(1) * ratio * p.get("pixel_size", .005))
        if i == 572:
            # HealthCounter.SetupHealth replaces the editor placeholder.
            assert translations['PLAYERWIN'] == '%s WINS!'
            assert p.get('horizontal_alignment', 1) == 1
            matrix_label(out, 'panelWinner', f, *center, *scale, 1)
            continue
        lines = translations[p["text"]].splitlines() if i != 573 else [str(j) for j in range(10)]
        heights = sum(f.getmetrics())
        spacing = round(heights + p.get("line_spacing", 0))
        heading = i == 574
        src = Image.new("L", (round(max(map(f.getlength, lines))), heights + (len(lines)-1)*spacing if heading else heights))
        dest = tuple(np.rint(src.size * scale).astype(int))
        anchor = np.rint(center - np.asarray(dest)/2).astype(int)
        name = "panelDouble" if heading else "panelNumber"
        out.append(f"// main.scn {i}, {source}")
        if heading:
            for j, line in enumerate(lines):
                ImageDraw.Draw(src).text(((src.width-f.getlength(line))/2, j*spacing), line, font=f, fill=255)
            pixels = np.asarray(src.resize(dest, LANCZOS))
            out.append(f"static const PanelBox {name}Box={literal(np.r_[anchor, anchor + dest])};")
            out.append(f"static const unsigned char {name}[{dest[1]}][{dest[0]}]={literal(pixels)};")
        else:
            advances = []
            digits = []
            for ch in lines:
                src.paste(0, (0, 0, src.width, src.height))
                ImageDraw.Draw(src).text((0, 0), ch, font=f, fill=255)
                advances.append(round(f.getlength(ch)*scale[0]))
                digits.append(np.asarray(src.resize(dest, LANCZOS)))
            out.append(f"enum {{SCORE_CENTER={round(center[0])}, SCORE_TOP={anchor[1]}, SCORE_H={dest[1]}}};")
            out.append(f"static const unsigned char scoreWidths[10]={literal(advances)};")
            out.append(f"static const unsigned char {name}[10][{dest[1]}][{dest[0]}]={literal(digits)};")


def make_stats(out, scene, nodes):
    # Scale the original left half of the 960-wide view to the touch LCD. Keep
    # the separate exit prompt bottom-aligned to the 540-line source viewport.
    factor = 320/480
    props = [n["props"] for n in nodes]
    end = props[92]
    assert nodes[92]["path"].endswith("ending ui")
    script = (RAW / "scripts/EndingManager.gd").read_text(encoding="utf-8")
    dots = re.search(r'var dots = "(\.+)"', script).group(1)
    out.append(f'#define END_DOTS " {dots}"')
    out.append(f'enum {{END_CHAR_MS={round(props[18]["incrementDelay"]*1000)}}};')
    for i, tag in ((93, "Heading"), (95, "Row"), (115, "Cash"), (119, "Exit")):
        p = props[i]
        assert scene.ext[p["theme_override_fonts/font"]["ExtResource"]]["path"] == "res://fonts/fake receipt.otf"
        f = ImageFont.truetype(TYPE / "receipt.font", p["theme_override_font_sizes/font_size"])
        sx, sy = p["scale"]["data"]
        px, py = p.get("pivot_offset", {"data": [0, 0]})["data"]
        row = round(p["offset_bottom"] - p["offset_top"])
        w, h = round(f.getlength("0") * sx * factor), round(row * sy * factor)
        assert 0 < w <= 16 and h > 0
        glyphs = []
        for code in range(32, 127):
            t = chr(code)
            src = Image.new("L", (round(f.getlength(t)), row))
            ImageDraw.Draw(src).text((0, (row-sum(f.getmetrics()))/2), t, font=f, fill=255)
            a = np.asarray(src.resize((w, h), LANCZOS))
            glyphs.append(((a >= 87) @ (1 << np.arange(w))).tolist())
        x = (p["offset_left"] + px*(1-sx))*factor
        y = (p["offset_top"] + py*(1-sy) + end["offset_top"])*factor
        if i == 119:
            y = 240 - (540 - p["offset_top"])*factor
        out.append(f"static const unsigned short ending{tag}Glyphs[95][{h}]={literal(glyphs)};")
        out.append(f"static const EndPrint ending{tag}={{{round(x)},{round(y)},{w},{h},{round(px*sx*factor)},{round(py*sy*factor)},&ending{tag}Glyphs[0][0]}};")
    labels = (95, 99, 103, 107, 111)
    assert [nodes[i+1]["path"] for i in (*labels, 115)] == [n["NodePath"][6:] for n in props[39]["fireArray"]]
    y = [round((props[i]["offset_top"] + end["offset_top"])*factor) for i in labels]
    col = [round(props[i+3]["offset_left"]*props[i]["scale"]["data"][0]*factor) for i in labels]
    out.append(f"static const int endingRowY[5]={literal(y)},endingValueOffset[5]={literal(col)};")
    # Relative to ShowText_Forever in EndingManager.BeginEnding, at 60 Hz.
    waits = [float(v) for v in re.findall(r"create_timer\(([\d.]+),", script.split("dia.ShowText_Forever")[1].split("GetInput()")[0])]
    first, load, before, cash, delay, after = waits
    t0 = first + 6*load + before
    times = [round((t0 + j*delay + (cash if j == 5 else 0))*60) for j in range(6)]
    out.append(f"static const int endingTimes[6]={literal(times)};")
    out.append(f"enum {{ END_PROMPT_AT={round((t0+6*delay+cash+after)*60)} }};")
    # Sample the scene's looping wobble and exit flicker keys. The two-second
    # exit cycle is independent of the two Label rotation tracks.
    for i, anim, tag in ((94, "wobble it", "Heading"), (118, "wobble it", "Cash"), (120, "flicker", "Exit")):
        library = scene.internal[props[i]["libraries"][""]["SubResource"]]["props"]["_data"]
        clip = scene.internal[library[anim]["SubResource"]]["props"]
        keys = clip["tracks/0/keys"]
        times = keys["times"]["data"]
        values = [v["data"][3] if i == 120 else math.tan(v) for v in keys["values"]]
        data = np.interp(np.arange(round(60*clip["length"]))/60, times, values)
        out.append(f"static const short ending{tag}Loop[]={literal(np.rint(data*(255 if i==120 else 4096)).astype(int))};")
    for i, tag in ((96, "Row"), (116, "Cash")):
        scale = props[i-1]["scale"]["data"]
        maximum = np.array([props[i]["max_x"], props[i]["max_y"]])
        # TextFire.gd uses ease(c, .4), a power-out curve.
        phase = np.linspace(1, 0, round(60*props[i]["duration"])+1)[:, None] ** 2.5
        zoom = np.rint((1 + (maximum/scale - 1) * phase)*256).astype(int)
        out.append(f"static const unsigned short ending{tag}Zoom[][2]={literal(zoom)};")


def main():
    scene = scn("main")
    nodes = scene.nodes()
    translations = json.loads((BUILD / "source_ui.json").read_bytes())["labels"]
    out = ["#pragma once", "// Generated from main.scn, EndingManager.gd, native fonts and two material UVs."]
    make_choices(out, scene, nodes)
    make_readouts(out, scene, nodes, translations)
    make_stats(out, scene, nodes)
    (BUILD / "ending_assets.h").write_text("\n".join(out) + "\n", encoding="ascii")


if __name__ == "__main__":
    main()
