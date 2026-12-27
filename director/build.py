"""Render every beat with its recipe, then composite the tracked HUD on top.

    python -m director build --video videos/x [--preview] [--only b01_hook b03_reveal] [--force]

--preview: browser recipes render at 15 fps (half the frames), Blender at half resolution with
low samples. Final builds overwrite preview outputs. Shots whose shot.mp4 is newer than their
inputs are skipped unless --force.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "recipes" / "_render"))
from render_page import default_workers, render  # noqa: E402

from .check_env import blender_exe  # noqa: E402

PAGES = {"map_shot": REPO / "recipes" / "map_shot" / "index.html",
         "diorama_shot": REPO / "recipes" / "diorama_shot" / "index.html"}


def _newer(a: Path, *deps: Path) -> bool:
    return a.exists() and all((not d.exists()) or a.stat().st_mtime >= d.stat().st_mtime for d in deps)


def _run(cmd: list[str], what: str) -> None:
    print(f"[build] {what}: {' '.join(str(c) for c in cmd)}", flush=True)
    r = subprocess.run(cmd)
    if r.returncode != 0:
        raise SystemExit(f"[build] {what} failed (exit {r.returncode})")


def _spec_for(shot_path: Path, preview: bool) -> Path:
    """Browser recipes preview at 15 fps via a sibling spec (same folder so relative assets resolve)."""
    if not preview:
        return shot_path
    spec = json.loads(shot_path.read_text(encoding="utf-8"))
    spec["fps"] = 15
    p = shot_path.with_name("shot.preview.json")
    p.write_text(json.dumps(spec, indent=2, ensure_ascii=False), encoding="utf-8")
    return p


def build_shot(sdir: Path, preview: bool, force: bool, workers: int) -> dict:
    shot_path = sdir / "shot.json"
    shot = json.loads(shot_path.read_text(encoding="utf-8"))
    recipe = shot["recipe"]
    params = shot.get("params", {})
    t0 = time.time()
    still = sdir / params.get("image", "still.png")
    deps = [shot_path] + ([still] if recipe == "diorama_shot" else [])
    if not force and not preview and _newer(sdir / "shot.mp4", *deps) and not (sdir / ".preview").exists():
        return {"id": shot["id"], "skipped": "up to date"}

    spec = _spec_for(shot_path, preview)
    if recipe == "diorama_shot":
        if not still.exists():
            return {"id": shot["id"], "missing_asset": str(still),
                    "fix": "generate it from plan/asset_requests.md, then re-run build"}
        depth = sdir / "depth.png"
        if force or not _newer(depth, still) or not (sdir / "layers" / "layers.json").exists():
            py = os.environ.get("DEPTH_PYTHON") or sys.executable
            _run([py, str(REPO / "recipes" / "diorama_shot" / "prepare.py"), str(shot_path)], "depth")
        res = render(PAGES[recipe], spec, sdir / "plate.mp4", REPO, label_track=sdir / "label_track.json",
                     workers=workers)
    elif recipe == "map_shot":
        res = render(PAGES[recipe], spec, sdir / "plate.mp4", REPO, label_track=sdir / "label_track.json",
                     workers=workers)
    elif recipe == "blender_hero":
        exe = blender_exe()
        if not exe:
            return {"id": shot["id"], "missing_tool": "blender",
                    "fix": "install Blender 4.2+ or set BLENDER=path\\to\\blender.exe"}
        cmd = [exe, "--background", "--python", str(REPO / "recipes" / "blender_hero" / "build.py"), "--",
               "--spec", str(shot_path), "--out", str(sdir)] + (["--preview"] if preview else [])
        _run(cmd, "blender")
        res = {"out": str(sdir / "plate.mp4")}
        spec = shot_path  # Blender previews at half resolution, not half fps; HUD rescales the track
    else:
        raise SystemExit(f"unknown recipe {recipe} in {shot_path}")
    if res.get("page_errors"):
        raise SystemExit(f"[build] {shot['id']} page errors: {res['page_errors'][:5]}")

    hud = [sys.executable, str(REPO / "recipes" / "hud_overlay" / "composite.py"), "--shot", str(spec)]
    if workers > 1:
        hud += ["--fast", "--workers", str(workers)]
    _run(hud, "hud_overlay")
    marker = sdir / ".preview"
    if preview:
        marker.write_text("preview build; run build without --preview for final\n", encoding="utf-8")
    elif marker.exists():
        marker.unlink()
    return {"id": shot["id"], "recipe": recipe, "seconds": round(time.time() - t0, 1),
            "shot_mp4": str(sdir / "shot.mp4")}


def build(video: Path, preview: bool = False, only: list[str] | None = None, force: bool = False,
          workers: int | None = None) -> dict:
    bp = json.loads((video / "plan" / "blueprint.json").read_text(encoding="utf-8"))
    workers = workers or default_workers()
    results = []
    for b in bp["beats"]:
        if only and b["id"] not in only:
            continue
        results.append(build_shot(video / "shots" / b["id"], preview, force, workers))
    blocked = [r for r in results if "missing_asset" in r or "missing_tool" in r]
    return {"preview": preview, "workers": workers, "shots": results,
            "ready_for_assemble": not blocked and len(results) == len(bp["beats"]),
            "blocked": blocked}
