"""Measure a reference reel: pacing, cuts, colour, motion, loudness, hook window.

Everything here is measured from the file itself (no guessing). Output: analysis.json +
contact_sheet.jpg in the output folder.

    python -m director analyze --input https://www.instagram.com/p/XXXX/ --out videos/x/reference
    python -m director analyze --input reference_source.mp4 --out videos/x/reference
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np

from .ffmpeg_util import ffmpeg, probe, run

SAMPLE_FPS = 2          # frames per second sampled for colour / motion stats
SAMPLE_W, SAMPLE_H = 90, 160
SCENE_THRESHOLD = 0.30  # ffmpeg scene-change score for a hard cut


def download(url: str, out_dir: Path) -> tuple[Path, dict]:
    """Download with yt-dlp (pip install yt-dlp). Returns (video_path, info_json)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    exe = shutil.which("yt-dlp")
    base = [exe] if exe else [sys.executable, "-m", "yt_dlp"]
    tmpl = str(out_dir / "reference_source.%(ext)s")
    res = subprocess.run(base + ["-q", "--no-warnings", "--write-info-json", "-f", "mp4/best",
                                 "-o", tmpl, url], capture_output=True, text=True)
    if res.returncode != 0:
        raise SystemExit(f"yt-dlp failed (Instagram may need --cookies-from-browser):\n{res.stderr[-800:]}")
    video = next(p for p in out_dir.glob("reference_source.*") if p.suffix in {".mp4", ".mkv", ".webm", ".mov"})
    info_p = out_dir / "reference_source.info.json"
    info = json.loads(info_p.read_text(encoding="utf-8")) if info_p.exists() else {}
    return video, info


def detect_cuts(path: Path) -> list[float]:
    err = run([ffmpeg(), "-hide_banner", "-i", str(path), "-an", "-vf",
               f"select='gt(scene,{SCENE_THRESHOLD})',showinfo", "-f", "null", "-"]).stderr
    times = [float(t) for t in re.findall(r"pts_time:([\d.]+)", err)]
    # collapse bursts (flash transitions produce several hits within ~0.3 s)
    cuts: list[float] = []
    for t in times:
        if not cuts or t - cuts[-1] > 0.35:
            cuts.append(round(t, 3))
    return cuts


def sample_frames(path: Path) -> np.ndarray:
    raw = subprocess.run([ffmpeg(), "-loglevel", "error", "-i", str(path), "-vf",
                          f"fps={SAMPLE_FPS},scale={SAMPLE_W}:{SAMPLE_H}", "-f", "rawvideo",
                          "-pix_fmt", "rgb24", "-"], capture_output=True).stdout
    n = len(raw) // (SAMPLE_W * SAMPLE_H * 3)
    return np.frombuffer(raw[: n * SAMPLE_W * SAMPLE_H * 3], np.uint8).reshape(n, SAMPLE_H, SAMPLE_W, 3)


def colour_stats(frames: np.ndarray) -> dict:
    f = frames.astype(np.float32) / 255.0
    mx, mn = f.max(-1), f.min(-1)
    v = mx
    s = np.where(mx > 1e-6, (mx - mn) / np.maximum(mx, 1e-6), 0)
    r, g, b = f[..., 0], f[..., 1], f[..., 2]
    rg, yb = r - g, 0.5 * (r + g) - b
    colourful = np.sqrt(rg.std() ** 2 + yb.std() ** 2) + 0.3 * np.sqrt(rg.mean() ** 2 + yb.mean() ** 2)
    warm = float(((r - b) > 0.08).mean())
    cool = float(((b - r) > 0.08).mean())
    return {
        "brightness": round(float(v.mean()), 3),
        "saturation": round(float(s.mean()), 3),
        "white_ratio": round(float(((v > 0.78) & (s < 0.14)).mean()), 3),
        "dark_ratio": round(float((v < 0.22).mean()), 3),
        "colourfulness": round(float(colourful), 3),
        "warm_ratio": round(warm, 3),
        "cool_ratio": round(cool, 3),
        "contrast": round(float(v.std()), 3),
    }


def motion_stats(frames: np.ndarray, cuts: list[float]) -> dict:
    """Mean absolute luminance change between consecutive samples, excluding cut boundaries."""
    if len(frames) < 2:
        return {"motion_mean": 0.0, "motion_p90": 0.0, "static_ratio": 1.0}
    lum = frames.astype(np.float32).mean(-1) / 255.0
    diffs = []
    for i in range(1, len(lum)):
        t0, t1 = (i - 1) / SAMPLE_FPS, i / SAMPLE_FPS
        if any(t0 <= c <= t1 for c in cuts):
            continue
        diffs.append(float(np.abs(lum[i] - lum[i - 1]).mean()))
    d = np.array(diffs or [0.0])
    return {
        "motion_mean": round(float(d.mean()), 4),
        "motion_p90": round(float(np.percentile(d, 90)), 4),
        "static_ratio": round(float((d < 0.004).mean()), 3),
    }


def loudness(path: Path) -> dict:
    err = run([ffmpeg(), "-hide_banner", "-i", str(path), "-vn", "-af", "ebur128=peak=true",
               "-f", "null", "-"]).stderr
    i = re.findall(r"I:\s+(-?[\d.]+) LUFS", err)
    lra = re.findall(r"LRA:\s+([\d.]+) LU", err)
    tp = re.findall(r"Peak:\s+(-?[\d.]+) dBFS", err)
    return {
        "integrated_lufs": float(i[-1]) if i else None,
        "loudness_range_lu": float(lra[-1]) if lra else None,
        "true_peak_dbfs": float(tp[-1]) if tp else None,
    }


def contact_sheet(path: Path, out: Path, duration: float) -> None:
    every = max(1.0, duration / 32.0)
    run([ffmpeg(), "-loglevel", "error", "-y", "-i", str(path), "-vf",
         f"fps=1/{every:.3f},scale=180:-1,tile=8x4", "-frames:v", "1", str(out)])


def hook_window(cuts: list[float], frames: np.ndarray, seconds: float = 3.0) -> dict:
    n = int(seconds * SAMPLE_FPS)
    return {
        "first_cut_sec": cuts[0] if cuts else None,
        "cuts_in_first_3s": sum(1 for c in cuts if c <= seconds),
        **{f"hook_{k}": v for k, v in colour_stats(frames[: max(1, n)]).items()
           if k in ("brightness", "saturation", "colourfulness")},
        "hook_motion": motion_stats(frames[: max(2, n)], cuts)["motion_mean"],
    }


def analyze(path: Path, out_dir: Path, info: dict | None = None) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    meta = probe(str(path))
    dur = meta["duration"]
    cuts = [c for c in detect_cuts(path) if 0.2 < c < dur - 0.2]
    bounds = [0.0] + cuts + [dur]
    shots = [round(b - a, 3) for a, b in zip(bounds, bounds[1:]) if b - a > 0.05]
    frames = sample_frames(path)
    sl = np.array(shots or [dur])
    res = {
        "source": str(path),
        "meta": meta,
        "pacing": {
            "cut_count": len(cuts),
            "cuts": cuts,
            "shot_lengths": shots,
            "shot_mean_sec": round(float(sl.mean()), 2),
            "shot_median_sec": round(float(np.median(sl)), 2),
            "shot_max_sec": round(float(sl.max()), 2),
            "cuts_per_10s": round(10.0 * len(cuts) / max(dur, 1e-6), 2),
        },
        "colour": colour_stats(frames),
        "motion": motion_stats(frames, cuts),
        "hook": hook_window(cuts, frames),
        "audio": loudness(path) if meta.get("has_audio") else {},
    }
    if info:
        res["post"] = {
            "uploader": info.get("uploader"), "channel": info.get("channel"),
            "likes": info.get("like_count"), "comments": info.get("comment_count"),
            "views": info.get("view_count"), "caption": (info.get("description") or "")[:600],
            "url": info.get("webpage_url"),
        }
    contact_sheet(path, out_dir / "contact_sheet.jpg", dur)
    (out_dir / "analysis.json").write_text(json.dumps(res, indent=2, ensure_ascii=False), encoding="utf-8")
    return res


def analyze_input(inp: str, out_dir: Path) -> dict:
    info = None
    if re.match(r"https?://", inp):
        path, info = download(inp, out_dir)
    else:
        path = Path(inp)
        side = path.with_suffix(".info.json")
        if side.exists():
            info = json.loads(side.read_text(encoding="utf-8"))
    return analyze(path, out_dir, info)
