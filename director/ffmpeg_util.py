"""Locate ffmpeg / ffprobe on Windows, Linux or macOS.

Order: $FFMPEG / $FFPROBE env vars -> PATH -> imageio-ffmpeg's bundled binary
(ffmpeg only; ffprobe-free fallbacks are used when ffprobe is missing).
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from functools import lru_cache


@lru_cache(maxsize=1)
def ffmpeg() -> str:
    exe = os.environ.get("FFMPEG") or shutil.which("ffmpeg")
    if exe:
        return exe
    try:
        import imageio_ffmpeg  # type: ignore

        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception as exc:  # pragma: no cover - environment specific
        raise RuntimeError(
            "ffmpeg not found. Install FFmpeg (winget install Gyan.FFmpeg) or "
            "`pip install imageio-ffmpeg`, or set the FFMPEG env var."
        ) from exc


@lru_cache(maxsize=1)
def ffprobe() -> str | None:
    return os.environ.get("FFPROBE") or shutil.which("ffprobe")


def run(args: list[str], **kw) -> subprocess.CompletedProcess:
    return subprocess.run(args, capture_output=True, text=True, **kw)


def probe(path: str) -> dict:
    """Return {duration, width, height, fps, has_audio} using ffprobe or ffmpeg -i."""
    fp = ffprobe()
    if fp:
        out = run([fp, "-v", "error", "-show_streams", "-show_format", "-of", "json", path])
        data = json.loads(out.stdout or "{}")
        v = next((s for s in data.get("streams", []) if s.get("codec_type") == "video"), {})
        a = any(s.get("codec_type") == "audio" for s in data.get("streams", []))
        num, _, den = (v.get("avg_frame_rate") or "0/1").partition("/")
        fps = float(num) / float(den or 1) if float(den or 1) else 0.0
        return {
            "duration": float(data.get("format", {}).get("duration", 0) or 0),
            "width": int(v.get("width", 0) or 0),
            "height": int(v.get("height", 0) or 0),
            "fps": round(fps, 3),
            "has_audio": a,
        }
    err = run([ffmpeg(), "-hide_banner", "-i", path]).stderr
    dur = re.search(r"Duration: (\d+):(\d+):([\d.]+)", err)
    size = re.search(r"Video:.*?(\d{2,5})x(\d{2,5})", err)
    fps = re.search(r"([\d.]+) fps", err)
    return {
        "duration": (int(dur[1]) * 3600 + int(dur[2]) * 60 + float(dur[3])) if dur else 0.0,
        "width": int(size[1]) if size else 0,
        "height": int(size[2]) if size else 0,
        "fps": float(fps[1]) if fps else 0.0,
        "has_audio": "Audio:" in err,
    }
