"""Master Blender Cycles orchestrator for Gujarat 6 Sacred Shakti Dhams Reel.

Supports four execution modes:
  still           : Renders one mid-frame still per shot & saves .blend files (fast look-dev QA).
  preview         : Renders full low-res (540x960 @ 24fps) animation sequences for Step 7 QA.
  benchmark_final : Renders 1 full-res (1080x1920) frame per shot to compute exact total render ETA.
  final           : Renders full-res (1080x1920 @ 24fps) animation sequences (resumable per frame).

Usage:
  blender --background --python render_reel_master.py -- --mode still --width 540 --height 960 --samples 20
"""

from __future__ import annotations

import argparse
import importlib
import json
import os
import sys
import time
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
PROJ_DIR = SCRIPT_DIR.parent.parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

SHOT_SPECS = [
    {"id": "01_hook",      "module": "scene_01_map",       "mode": "hook", "seconds": 4.0},
    {"id": "02_madh",      "module": "scene_02_madh",      "mode": None,   "seconds": 6.0},
    {"id": "03_khodal",    "module": "scene_03_khodal",    "mode": None,   "seconds": 6.2},
    {"id": "04_bahuchar",  "module": "scene_04_bahuchar",  "mode": None,   "seconds": 6.0},
    {"id": "05_harsiddhi", "module": "scene_05_harsiddhi", "mode": None,   "seconds": 6.0},
    {"id": "06_pavagadh",  "module": "scene_06_pavagadh",  "mode": None,   "seconds": 6.5},
    {"id": "07_ambaji",    "module": "scene_07_ambaji",    "mode": None,   "seconds": 7.0},
    {"id": "08_cta",       "module": "scene_01_map",       "mode": "cta",  "seconds": 3.5},
]


def _load_durations(timing_json: Path | None) -> dict[str, float]:
    durations = {s["id"]: float(s["seconds"]) for s in SHOT_SPECS}
    if timing_json and timing_json.exists():
        data = json.loads(timing_json.read_text(encoding="utf-8"))
        for line in data.get("lines", []):
            lid = str(line.get("id", ""))
            if lid in durations:
                dur = float(line.get("spoken_duration_sec", 0.0)) + float(line.get("pause_after_sec", 0.0))
                if dur > 0.5:
                    durations[lid] = round(dur, 3)
    return durations


def _parse_args() -> argparse.Namespace:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    p = argparse.ArgumentParser(description="Orchestrate Cycles renders across all 8 shots.")
    p.add_argument("--mode", required=True, choices=["still", "preview", "benchmark_final", "final"])
    p.add_argument("--shots", nargs="+", default=None, help="Optional subset of shot IDs.")
    p.add_argument("--width", type=int, default=None)
    p.add_argument("--height", type=int, default=None)
    p.add_argument("--samples", type=int, default=None)
    p.add_argument("--fps", type=int, default=24)
    p.add_argument("--timing-json", default=None, help="Optional voiceover_timing.json to lock durations.")
    p.add_argument("--still-pos", type=float, default=0.5, help="Normalized frame position (0..1) for still modes.")
    p.add_argument("--save-blends", action="store_true", help="Save .blend files into shots/blender/blends.")
    return p.parse_args(argv)


def main() -> int:
    args = _parse_args()

    defaults = {
        "still":           (540,  960,  20, PROJ_DIR / "shots" / "blender" / "stills"),
        "preview":         (540,  960,  16, PROJ_DIR / "shots" / "blender" / "preview_frames"),
        "benchmark_final": (1080, 1920, 48, PROJ_DIR / "shots" / "blender" / "bench_stills"),
        "final":           (1080, 1920, 48, PROJ_DIR / "shots" / "blender" / "final_frames"),
    }
    def_w, def_h, def_s, base_out = defaults[args.mode]
    width = args.width or def_w
    height = args.height or def_h
    samples = args.samples or def_s
    fps = args.fps

    durations = _load_durations(Path(args.timing_json) if args.timing_json else None)
    selected = [s for s in SHOT_SPECS if args.shots is None or s["id"] in args.shots]
    blends_dir = PROJ_DIR / "shots" / "blender" / "blends"

    is_still = args.mode in ("still", "benchmark_final")
    report = {
        "mode": args.mode,
        "resolution": f"{width}x{height}",
        "samples": samples,
        "fps": fps,
        "shots": [],
        "total_frames": 0,
        "total_elapsed_sec": 0.0,
        "estimated_full_render_sec": 0.0,
    }

    for spec in selected:
        sid = spec["id"]
        sec = durations[sid]
        total_frames = max(1, int(round(sec * fps)))
        out_dir = base_out if is_still else (base_out / sid)

        if is_still:
            os.environ["PROJ_STILL_ONLY"] = "1"
            os.environ["PROJ_STILL_FRAME"] = str(max(1, min(total_frames, int(round(total_frames * args.still_pos)))))
        else:
            os.environ.pop("PROJ_STILL_ONLY", None)
            os.environ.pop("PROJ_STILL_FRAME", None)

        if args.save_blends or args.mode == "still":
            os.environ["PROJ_BLEND_PATH"] = str(blends_dir / f"{sid}.blend")
        else:
            os.environ.pop("PROJ_BLEND_PATH", None)

        mod = importlib.import_module(spec["module"])
        t0 = time.perf_counter()
        if spec["mode"] is not None:
            mod.build_scene(spec["mode"], width, height, samples, fps, out_dir, frame_start=1, frame_end=total_frames)
        else:
            mod.build_scene(width, height, samples, fps, out_dir, seconds=sec)
        dt = time.perf_counter() - t0

        est_shot_sec = dt * total_frames if is_still else dt
        report["shots"].append(
            {
                "id": sid,
                "seconds": sec,
                "frames": total_frames,
                "elapsed_sec": round(dt, 2),
                "sec_per_frame": round(dt if is_still else dt / total_frames, 2),
                "estimated_shot_sec": round(est_shot_sec, 1),
            }
        )
        report["total_frames"] += total_frames
        report["total_elapsed_sec"] += dt
        report["estimated_full_render_sec"] += est_shot_sec

    report["total_elapsed_sec"] = round(report["total_elapsed_sec"], 2)
    report["estimated_full_render_sec"] = round(report["estimated_full_render_sec"], 1)
    report["estimated_full_render_min"] = round(report["estimated_full_render_sec"] / 60.0, 2)

    base_out.mkdir(parents=True, exist_ok=True)
    rep_path = base_out / f"render_report_{args.mode}.json"
    rep_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"REPORT saved -> {rep_path}")
    print(f"EST_FULL_MIN={report['estimated_full_render_min']} across {report['total_frames']} frames")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

