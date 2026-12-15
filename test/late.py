"""Validate late-game LCDs from the separate Old 3DS showcase capture."""
import hashlib
import json
import re
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.ndimage import label

P = Path(__file__).resolve().parents[1]
B = P / "build"
S = B / "screens"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def capture(frame):
    with Image.open(S / f"showcase_{frame}.png") as src:
        assert src.size == (400, 480)
        return np.asarray(src.convert("RGB"), dtype=np.int16)


def console_check(start, rig):
    assert rig["interpolation_ticks"] == 664 and rig["max_error"] < 1e-5
    assert [v["role"] for v in rig["parts"]] == list(range(10, 18))
    assert [v["role"] for v in rig["lines"]] == list(range(18, 23))
    assert all(v["max_error"] < 2e-5 for v in rig["godot"].values())

    # Consecutive screenshots can repeat while the GPU catches up. Require
    # each additional row, in order, with all previous glyph pixels intact.
    bands = [(102, 114), (114, 124), (124, 134), (134, 144), (144, 155)]
    appearances = []
    previous = np.zeros((5, 12, 200), dtype=bool)
    prior_count = 0
    for t in range(start + 300, start + 365, 2):
        r, g, b = capture(t)[:240, 119:319].transpose(2, 0, 1)
        # Relative to the dark glass, the source-post strokes are pale and
        # remain green-biased even on partially covered font texels.
        ink = (g >= 146) & (g >= r) & (r >= b) & (g > b) & (b >= 73)
        latest = np.zeros_like(previous)
        for i, (a, z) in enumerate(bands):
            latest[i, :z-a] = ink[a:z]
        counts = latest.sum(axis=(1, 2))
        n = int((counts >= 55).sum())
        assert prior_count <= n <= prior_count + 1, (t, counts)
        assert np.all(counts[:n] >= 55) and not counts[n:].any(), (t, counts)
        assert np.array_equal(latest[:prior_count], previous[:prior_count]), t
        if n > prior_count:
            row = rig["lines"][n-1]
            xs = np.where(latest[n-1])[1]
            span = int(np.ptp(xs) + 1)
            assert abs(span - row["atlas"][2]) < 10, (t, row, span)
            appearances.append(dict(frame=t, text=row["text"], pixels=int(counts[n-1]), span=span))
        prior_count, previous = n, latest
    assert len(appearances) == 5
    times = np.array([row["frame"] for row in appearances])
    assert abs(times[0] - start - 318) <= 6
    # Compare to the script's 90 ms intervals, allowing one 30 Hz sample.
    assert np.all(np.abs((times - times[0]) - np.arange(5) * 5.4) <= 2), times
    return dict(lines=appearances, matrices=rig["godot"], triangles=rig["triangles"])


def pink_component(image):
    # Some of the room and the metallic trim share the original trigger
    # material's palette. The bug produces a contiguous flat pink polygon.
    r, g, b = image.transpose(2, 0, 1)
    pink = (r >= 195) & (g > 135) & (b > 135) & (r > g + 16) & (abs(g - b) < 12)
    regions, n = label(pink)
    return int(np.bincount(regions.ravel())[1:].max()) if n else 0


def bracket_counts(image):
    white = image.min(axis=2) >= 218
    return [int(white[y:y+h, x:x+w].sum()) for x, y, w, h in
            ((100, 400, 55, 60), (240, 400, 55, 60), (178, 357, 44, 58), (42, 272, 315, 35))]


def source_sprite(name, size):
    with Image.open(P / f"intermediate/ui/{name}.png") as src:
        return np.asarray(src.convert("RGBA").resize(size, Image.Resampling.LANCZOS))


def match_sprite(image, sprite, cx, cy):
    h, w = sprite.shape[:2]
    x, y = cx - w//2, cy - h//2
    mask = sprite[:, :, 3] >= 100
    return float((image[y:y+h, x:x+w][mask] == sprite[mask, :3]).all(1).mean())


def bills(image):
    r, g, b = image[:240].transpose(2, 0, 1)
    return (r > 145) & (g > 100) & (r > b + 55) & (g > b + 25)


def prize_check(start, opened, end, rig):
    assert sha(B / "prize_rig.h") == rig["header_sha256"]
    assert len(rig["parts"]) == 21 and len(rig["excluded"]) == 3
    assert all("trig_" not in part["path"] for part in rig["parts"])
    assert all("trig_" in path for path in rig["excluded"])
    assert all(v["max_error"] < 4e-5 for v in rig["godot"].values())
    assert sum(part["path"].split("/")[-1].startswith("stack of bills") for part in rig["parts"]) == 14

    # Find the stationary intervals by their original TextureRect masks. A
    # long SD transfer before this shot can move a boundary by several ticks.
    large = source_sprite("square", (44, 58))
    small = source_sprite("square", (25, 22))
    states = [[], [], []]
    for t in range(start + 390, opened + 60, 5):
        lower = capture(t)[240:, 40:360]
        if match_sprite(lower, large, 91, 190) > .95 and match_sprite(lower, small, 227, 190) > .95:
            states[0].append(t)
        if match_sprite(lower, large, 227, 190) > .95:
            states[1].append(t)
        if match_sprite(lower, large, 160, 146) > .95:
            states[2].append(t)
    assert all(len(m) >= 3 for m in states) and states[0][-1] < states[1][0] < states[2][0], states
    open_frame = next(t for t in range(opened-80, opened+135, 5)
                      if t > states[2][-1] and bills(capture(t))[122:180, 125:275].sum() > 3300)
    samples = [m[-1] for m in states] + [open_frame, opened + 527]
    both, right, ready, open_case, closeup = [capture(t) for t in samples]
    counts = [bracket_counts(image) for image in (both, right, ready)]
    assert counts[0][0] > 300 and 55 < counts[0][1] < 150 and counts[0][2] < 40
    assert counts[1][0] < 20 and counts[1][1] > 300 and counts[1][2] < 40
    assert max(counts[2][:2]) < 30 and counts[2][2] > 340
    # The original UI has no extra text banner above the case.
    assert max(cnt[3] for cnt in counts) < 60, counts
    assert not open_case[240:].any() and not closeup[240:].any()

    # Verify the actual upper display latches independently of the touch brackets.
    changed = []
    for old, new in ((both, right), (right, ready)):
        delta = np.any(old[:240] != new[:240], axis=2)
        changed.append([int(delta[170:200, x:x+32].sum()) for x in (115, 250)])
    assert changed[0][0] > 50 and changed[0][1] == 0
    assert changed[1][1] > 50 and changed[1][0] == 0
    assert not bills(ready)[122:180, 125:275].any()
    assert bills(open_case)[122:180, 125:275].sum() > 3300
    money = bills(closeup)
    stacks = [[int(money[y:y+30, x:x+31].sum()) for x in range(77, 322, 35)] for y in (82, 122)]
    assert min(map(min, stacks)) > 150, stacks
    assert money[76:156, 63:335].sum() > 8000

    # Every fifth tick from the machine's arrival through the final camera move.
    largest = 0
    frames = range(start, end, 5)
    for t in frames:
        shot = capture(t)
        largest = max(largest, pink_component(shot[:240]), pink_component(shot[240:]))
        assert largest < 64, (t, largest)
    return dict(frames=samples, lower_control_pixels=counts, upper_latch_changes=changed,
                bill_pixels=stacks, largest_pink_component=largest, pink_frames_checked=len(frames),
                excluded=rig["excluded"], matrices=rig["godot"], triangles=rig["triangles"])


def check_embedded(qa, release):
    generated = (B / "ending_assets.h").read_text()
    parts = {}
    for key, dtype in (("panelWinner", "u1"), ("panelDouble", "u1"), ("panelNumber", "u1"),
                       ("endingRowGlyphs", "<u2"), ("payout_yesPixels", "<u4"), ("payout_noPixels", "<u4")):
        data = re.search(r" " + key + r"\[.*?=(\{.*?\});", generated).group(1)
        pixels = np.asarray(json.loads(data.replace("{", "[").replace("}", "]")), dtype=dtype)
        assert pixels.nbytes > 1000 and pixels.tobytes() in qa and pixels.tobytes() in release, key
        parts[key] = hashlib.sha256(pixels.tobytes()).hexdigest()
    return parts


def regular(start, stop):
    for t in range((start+24)//25*25, stop, 25):
        yield t, capture(t)


def ending_check(start, n):
    samples = {}
    for t, image in regular(start-40, start+n+65):
        lower = image[240:, 40:360]
        if not (lower[:, :, 0] == lower[:, :, 1]).all() or not (lower[:, :, 1] == lower[:, :, 2]).all():
            continue
        samples[t] = lower[:, :, 0]
    # In the showcase AB is typed into the heading. No numbers appear until
    # the five authored stat rows fire. Then cash and the exit label join in.
    heading = {t: int((a[:55] > 230).sum()) for t, a in samples.items() if not a[72:].any()}
    assert max(heading.values()) > 1200 and len(set(heading.values())) >= 3, heading
    rows = [55, 71, 88, 105, 121]
    final = max(samples, key=lambda t: int(samples[t][209:230].max()))
    image = samples[final]
    assert image[209:230].max() > 165 and (image[209:230] > 0).sum() > 300
    assert not image[:, :20].any() and not image[:, 308:].any()
    assert (image[143:182] > 230).sum() > 750
    # EndingManager appends the leader after translation. An obsolete EN
    # resource also has dots baked into the label and adds a visible gap.
    ui = json.loads((B / "source_ui.json").read_bytes())
    assert any(key.endswith("multiplayer24.EN.translation") for key in ui["sources"])
    src = (P.parent / "Original/buckshot_pck_raw/scripts/EndingManager.gd").read_text(encoding="utf-8")
    dots = re.search(r'var dots = "(\.+)"', src).group(1)
    face = ImageFont.truetype(P / "intermediate/type/receipt.font", 56)
    expected = np.zeros_like(image, dtype=bool)
    def reference(text, w):
        raster = Image.new("L", (len(text)*38, 71))
        ImageDraw.Draw(raster).text((0, (71-sum(face.getmetrics()))/2), text, font=face, fill=255)
        glyphs = [np.asarray(raster.crop((x, 0, x+38, 71)).resize((8, 19), Image.Resampling.LANCZOS))
                  for x in range(0, raster.width, 38)]
        return np.hstack(glyphs)[:, np.arange(w)*len(text)*8//w] >= 87
    counts = []
    keys = ("SHOTS FIRED", "SHELLS EJECTED", "DOORS KICKED", "CIGS SMOKED", "ML DRANK")
    for y, key, value in zip(rows, keys, ("17", "6", "2", "3", "660")):
        label = ui["labels"][key]
        assert not label.endswith(".")
        expected[y:y+19, 28:271] |= reference((label+" "+dots)[:30], 243)
        expected[y:y+19, 271:271+8*len(value)] |= reference(value, 8*len(value))
        name = int((image[y+2:y+16, 28:180] > 230).sum())
        number = int((image[y+2:y+16, 270:305] > 230).sum())
        assert name > 180 and number > 25, (y, name, number)
        counts.append((name, number))
    assert counts[0][1] > counts[1][1] and counts[4][1] > counts[0][1]
    known, actual = expected[57:141], image[57:141] > 230
    similarity = np.sum(known & actual) / np.sum(known | actual)
    assert similarity > .97, similarity
    # The fifth row must arrive after the first, before the cash animation.
    assert any((a[58:70] > 230).sum() > 200 and not a[122:].any() for a in samples.values())
    assert any((a[124:136] > 230).sum() > 200 and not a[147:].any() for a in samples.values())
    return dict(final=final, heading=heading, rows=counts, prompt=int(image[209:230].max()),
                match=round(float(similarity), 5))


def label_lcd(image):
    r, g, b = image[:240].transpose(2, 0, 1)
    return (r == 219) & (g == 255) & (b == 182)


def payout_check(start, n, win, win_n):
    # Independent top-face UV bounds from the two c01_p59_a002 meshes.
    with Image.open(P / "intermediate/ui/stereo.png") as source:
        keycaps = [np.asarray(source.crop(box).convert("RGB").resize((86, h), Image.Resampling.LANCZOS))
                   for box, h in [((40, 27, 300, 102), 25), ((37, 229, 294, 302), 24)]]
    wide = source_sprite("wide", (99, 35))
    focus = [[], []]
    pictures = {}
    # BeginScoreLerp moves to the YES/NO camera before lighting the score.
    # The rolling digits and subsequent question share the same glass.
    def offer_label(image):
        return label_lcd(image)[153:190, 150:250]

    for t, image in regular(start+285, start+n+85):
        lower = image[240:, 40:360]
        if not lower.any():
            continue
        for i, x in enumerate((103, 217)):
            if match_sprite(lower, wide, x, 48) < .95:
                continue
            focus[i].append(t)
            # The other keycap stays unmodified, without a selection overlay.
            other = keycaps[1-i]
            y = 48-other.shape[0]//2
            x2 = 320-x-43
            np.testing.assert_array_equal(lower[y:y+len(other), x2:x2+86], other)
            assert not lower[:29].any() and not lower[67:].any()
            pixels = offer_label(image)
            lines = [int(pixels[:18].sum()), int(pixels[18:].sum())]
            assert min(lines) > 45, (t, lines)
            pictures[t] = lines
    assert focus[0] and focus[1] and focus[0][-1] < focus[1][0], focus
    reads = {t: int(offer_label(a).sum()) for t, a in regular(start+70, start+309)}
    assert max(reads.values()) > 90 and len(set(reads.values())) > 3, reads
    winner = {t: int(label_lcd(a)[76:139, 120:227].sum()) for t, a in regular(win, win+win_n)
              if a[240:].any()}
    assert max(winner.values()) > 90, winner
    return dict(focus=focus, two_lines=pictures, score=reads, winner=winner)


def main():
    qa = P / "intermediate/showcase.3dsx"
    capture_info = json.loads((S / "showcase.json").read_bytes())
    assert capture_info["sha256"] == sha(qa)
    assert capture_info["process_exit"] and capture_info["memory_errors"] == 0
    assert capture_info["options"]["citra_is_new_3ds"] == "Old 3DS"
    assets = (P / "romfs/closeups.bin").read_bytes()
    assert assets in qa.read_bytes() and assets in (B / "BuckshotRoulette.3dsx").read_bytes()
    timeline = {i: (start, n) for i, start, n in
                (map(int, row.split()) for row in (B / "showcase.tsv").read_text().splitlines())}
    start, length = timeline[51]
    prize, arrival = timeline[53]
    opening, n = timeline[54]
    assert (length, arrival, n) == (663, 620, 642) and prize + arrival == opening
    assert opening+n == timeline[55][0] and timeline[55][1] == 72+360+640+180+60
    assert timeline[56][1] == 540 and timeline[57][1] == 114
    # Transfer time counts towards the movie, while the scene clock pauses.
    # Read both transitions from the emulator rather than a fixed delay.
    assert [row[0] for row in capture_info["banks"][-2:]] == [4, 2]
    car, table = capture_info["bank_frames"][-2:]
    assert table - car >= timeline[55][1]-20
    assert capture_info["frames"] >= table + timeline[56][1] + timeline[57][1]
    report = dict(showcase=capture_info["sha256"], source="showcase", emulator=capture_info["emulator"],
                  closeups=hashlib.sha256(assets).hexdigest(),
                  ending_assets=check_embedded(qa.read_bytes(), (B / "BuckshotRoulette.3dsx").read_bytes()),
                  ending=ending_check(car, timeline[55][1]),
                  payout=payout_check(table, timeline[56][1], table+timeline[56][1], timeline[57][1]),
                  console=console_check(start, json.loads((B / "console_rig.json").read_bytes())),
                  prize=prize_check(prize, opening, opening+n, json.loads((B / "prize_rig.json").read_bytes())))
    (B / "late.json").write_text(json.dumps(report, indent=2) + "\n")
    print("console", [r["frame"] for r in report["console"]["lines"]], "latches",
          report["prize"]["upper_latch_changes"], "max pink area", report["prize"]["largest_pink_component"])


if __name__ == "__main__":
    main()

