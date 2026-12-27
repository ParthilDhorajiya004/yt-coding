"""Report which tools are installed, and what each missing one blocks. Installs nothing."""
from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]


def _ver(cmd: list[str]) -> str | None:
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        return (r.stdout or r.stderr).strip().splitlines()[0] if r.returncode == 0 else None
    except Exception:
        return None


def blender_exe() -> str | None:
    cand = [os.environ.get("BLENDER"), shutil.which("blender")]
    if os.name == "nt":
        base = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Blender Foundation"
        cand += sorted((str(p) for p in base.glob("Blender*/blender.exe")), reverse=True)
    return next((c for c in cand if c and Path(c).exists()), None)


def check() -> dict:
    from .ffmpeg_util import ffmpeg
    res = {}
    try:
        res["ffmpeg"] = {"ok": True, "path": ffmpeg()}
    except RuntimeError as e:
        res["ffmpeg"] = {"ok": False, "blocks": "everything", "fix": str(e)}
    res["python"] = {"ok": sys.version_info >= (3, 10), "version": sys.version.split()[0]}
    for mod, blocks, fix in [
        ("numpy", "analyze/classify", "pip install -r requirements.txt"),
        ("PIL", "analyze", "pip install -r requirements.txt"),
        ("playwright", "map_shot, diorama_shot, hud_overlay renders", "pip install playwright && python -m playwright install chromium"),
        ("yt_dlp", "analyze from a URL", "pip install yt-dlp"),
    ]:
        res[mod] = {"ok": importlib.util.find_spec(mod) is not None, "blocks": blocks, "fix": fix}
    node = _ver(["node", "--version"])
    res["node"] = {"ok": bool(node), "version": node, "blocks": "browser recipes (three/gsap/fonts)",
                   "fix": "install Node.js 20+ then `npm install` inside recipes/"}
    res["recipes_node_modules"] = {"ok": (REPO / "recipes" / "node_modules" / "three").exists(),
                                   "fix": "cd recipes && npm install"}
    b = blender_exe()
    res["blender"] = {"ok": bool(b), "path": b, "version": _ver([b, "--version"]) if b else None,
                      "blocks": "blender_hero shots", "fix": "install Blender 4.2+ or set BLENDER env var to blender.exe"}
    gpu = _ver(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader"])
    res["nvidia_gpu"] = {"ok": bool(gpu), "info": gpu, "note": "optional; Cycles/depth run on CPU without it, slower"}
    dpy = os.environ.get("DEPTH_PYTHON") or sys.executable
    res["depth_model_libs"] = {"ok": bool(_ver([dpy, "-c", "import torch, transformers; print('ok')"])),
                               "python": dpy, "blocks": "diorama_shot prepare (depth map)",
                               "fix": "pip install -r recipes/diorama_shot/requirements.txt (or set DEPTH_PYTHON)"}
    try:
        with urllib.request.urlopen("http://127.0.0.1:8188/freevideo/agent?lang=en", timeout=2) as r:
            res["freevideo"] = {"ok": r.status == 200, "url": "http://127.0.0.1:8188/freevideo/agent"}
    except Exception:
        res["freevideo"] = {"ok": False, "note": "optional; only needed to auto-generate stills (else make them by hand)"}
    return res


if __name__ == "__main__":
    print(json.dumps(check(), indent=2))
