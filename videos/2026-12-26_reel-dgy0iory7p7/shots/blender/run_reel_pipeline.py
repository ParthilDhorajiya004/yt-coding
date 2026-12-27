"""Resumable shot-by-shot Blender Cycles -> FFmpeg plate encoder for preview & final reels.

Runs each shot in an isolated Blender subprocess (clean heap per shot, preserves per-frame
use_overwrite=False resume), encodes exact voiceover_timing.json duration MP4s into
shots/hf/assets/plates/, and writes benchmark telemetry.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
PROJ_DIR = SCRIPT_DIR.parent.parent
BLENDER_EXE = r"C:\Program Files\Blender Foundation\Blender 5.3\blender.exe"


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--mode", required=True, choices=["preview", "final"])
    p.add_argument("--width", type=int, default=None)
    p.add_argument("--height", type=int, default=None)
    p.add_argument("--samples", type=int, default=None)
    p.add_argument("--fps", type=int, default=None)
    p.add_argument("--shots", nargs="+", default=None)
    args = p.parse_args()

    defaults = {
        "preview": (540,  960,  10, 12, SCRIPT_DIR / "preview_frames"),
        "final":   (1080, 1920, 32, 24, SCRIPT_DIR / "final_frames"),
    }
    dw, dh, ds, df, base_frames = defaults[args.mode]
    w = args.width or dw
    h = args.height or dh
    samples = args.samples or ds
    fps = args.fps or df

    timing_path = PROJ_DIR / "audio" / "final_vo" / "voiceover_timing.json"
    timing = json.loads(timing_path.read_text(encoding="utf-8"))
    lines = [l for l in timing["lines"] if args.shots is None or l["id"] in args.shots]
    plates_dir = PROJ_DIR / "shots" / "hf" / "assets" / "plates"
    plates_dir.mkdir(parents=True, exist_ok=True)

    summary = {"mode": args.mode, "width": w, "height": h, "samples": samples, "fps": fps, "shots": []}
    t_all = time.perf_counter()

    for idx, line in enumerate(lines, start=1):
        sid = str(line["id"])
        dur = float(line["shot_duration_sec"])
        n_frames = max(1, int(round(dur * fps)))
        print(f"[{idx}/{len(lines)}] Rendering {sid} ({dur:.3f}s, {n_frames}f @ {w}x{h}, {samples}s)...", flush=True)
        t0 = time.perf_counter()

        cmd = [
            BLENDER_EXE, "--background", "--python", str(SCRIPT_DIR / "render_reel_master.py"), "--",
            "--mode", args.mode, "--shots", sid,
            "--width", str(w), "--height", str(h),
            "--samples", str(samples), "--fps", str(fps),
            "--timing-json", str(timing_path), "--save-blends",
        ]
        res = subprocess.run(cmd, check=False)
        if res.returncode != 0:
            raise RuntimeError(f"Blender failed on {sid} with code {res.returncode}")

        shot_dir = base_frames / sid
        out_mp4 = plates_dir / f"shot_{sid}.mp4"
        ff_cmd = [
            "ffmpeg", "-y",
            "-framerate", str(fps),
            "-i", str(shot_dir / "frame_%04d.png"),
            "-r", "24",
            "-t", f"{dur:.3f}",
            "-vf", "scale=1080:1920:flags=lanczos,format=yuv420p",
            "-c:v", "libx264", "-preset", "medium", "-crf", "16" if args.mode == "final" else "20",
            str(out_mp4),
        ]
        subprocess.run(ff_cmd, check=True, capture_output=True)
        dt = time.perf_counter() - t0
        summary["shots"].append({"id": sid, "frames": n_frames, "duration_sec": dur, "wall_sec": round(dt, 1)})
        print(f"   DONE {sid} in {dt:.1f}s ({dt / n_frames:.2f}s/f) -> {out_mp4.name}", flush=True)

    summary["total_wall_min"] = round((time.perf_counter() - t_all) / 60.0, 2)
    rep = base_frames / f"pipeline_summary_{args.mode}.json"
    rep.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(f"ALL SHOTS DONE ({summary['total_wall_min']} min) -> {rep}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

