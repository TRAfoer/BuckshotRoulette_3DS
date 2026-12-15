"""Summarize a 3DS perf-*.csv without dependencies.

Create an empty 3ds/BuckshotRoulette/perf.flag before launching. Quit normally
to save the newest 16,384 frames, then remove the flag to disable logging.
Intervals measure successive FrameEnd submissions, not physical LCD refresh.
CPU time includes any synchronous room load. GPU time is unavailable for
the last frame (-1). Linear space is the last published room allocation.
"""
import argparse
import csv
import json
from math import ceil
from pathlib import Path

SCREENS = """MENU FADE ENTRY SIGN CLEAR_DECK LOAD INDICATOR SHOWDOWN
CONSOLE_SETUP CASE_OPEN GRANT CASE_CLOSE COUNTER PREVIEW REVEAL CLOSE_FLAP LOADING
CHOICE RAISE AIM THINK ACT CHECK_CUFF DONOR DEFEAT PAYOUT PRIZE PRIZE_OPEN ENDING
RESCUE HEAVEN ERROR_VIEW""".split()
FIELDS = "frame screen bank stereo slider_permille interval_us cpu_us gpu_us cmd_permille linear_free vram_free prefetch".split()


def summarize(rows):
    def p95(times):
        return sorted(times)[ceil(.95 * len(times)) - 1] / 1000 if times else None

    gaps = [r["interval_us"] for r in rows if r["interval_us"] > 0]
    gpu = [r["gpu_us"] for r in rows if r["gpu_us"] >= 0]
    return dict(frames=len(rows), submit_fps=round(len(gaps) * 1e6 / sum(gaps), 2) if gaps else None,
                p95_ms=p95(gaps), max_ms=max(gaps) / 1000 if gaps else None,
                over_50ms=sum(t > 50000 for t in gaps),
                cpu_p95_ms=p95([r["cpu_us"] for r in rows]), gpu_p95_ms=p95(gpu),
                peak_command_pct=max(r["cmd_permille"] for r in rows) / 10,
                min_linear_bytes=min(r["linear_free"] for r in rows),
                min_vram_bytes=min(r["vram_free"] for r in rows))


def report(path,legacy=False):
    screens=SCREENS[:4]+["OPEN_DECK"]+SCREENS[4:] if legacy else SCREENS
    groups = {}
    rows = []
    with path.open(newline="", encoding="ascii") as source:
        reader = csv.reader(source)
        if next(reader, None) != FIELDS:
            raise ValueError("expected a 3DS performance CSV")
        for fields in reader:
            row = dict(zip(FIELDS, map(int, fields), strict=True))
            if rows and row["frame"] != rows[-1]["frame"] + 1:
                raise ValueError(f"nonconsecutive frame at line {reader.line_num}")
            if row["stereo"] not in (0, 1) or not 0 <= row["slider_permille"] <= 1000:
                raise ValueError(f"bad stereo fields at line {reader.line_num}")
            mode = "stereo" if row["stereo"] else "mono"
            screen = row["screen"]
            name = screens[screen] if 0 <= screen < len(screens) else "LAB" if screen == 255 else str(screen)
            groups.setdefault(mode, []).append(row)
            groups.setdefault(f"{mode} {name} bank {row['bank']}", []).append(row)
            rows.append(row)
    if not rows:
        raise ValueError("empty capture")
    return dict(file=str(path), omitted_frames=rows[0]["frame"] - 1,
                overall=summarize(rows), groups={k: summarize(v) for k, v in groups.items()})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path, help="perf-*.csv")
    parser.add_argument("--legacy",action="store_true",help="Use pre-R29 screen IDs, including OPEN_DECK")
    args = parser.parse_args()
    try:
        print(json.dumps(report(args.capture,args.legacy), indent=2))
    except (OSError, ValueError, csv.Error) as error:
        parser.error(str(error))
