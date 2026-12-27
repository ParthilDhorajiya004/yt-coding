"""hud_overlay: render the HUD layer of a shot (alpha) and composite it over the plate.

    python recipes/hud_overlay/composite.py --shot videos/<slug>/shots/<beat>/shot.json

Writes next to shot.json:
    overlay.mov  ProRes 4444 with alpha (transparent HUD layer, same length as the shot)
    shot.mp4     plate.mp4 + overlay, H.264 yuv420p CRF 16, same duration/fps
If plate.mp4 is missing the overlay is composited over neutral grey (preview).

Options:
    --plate PATH       use another plate (default: <shot dir>/plate.mp4)
    --overlay-only     only render overlay.mov
    --composite-only   reuse an existing overlay.mov
    --stills t1,t2     also write shot_<t>.jpg stills (seconds) for QA
    --fast [--workers N]  render with the built-in parallel CDP capture instead of
                       render_page.render (same page contract, same ProRes 4444 output,
                       ~3-4x faster per worker; default workers = 4)
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "recipes" / "_render"))
from director.ffmpeg_util import ffmpeg, run  # noqa: E402
from render_page import render  # noqa: E402

PAGE = HERE / "index.html"


def _inside(p: Path, root: Path) -> bool:
    try:
        p.resolve().relative_to(root.resolve())
        return True
    except ValueError:
        return False


def render_overlay(shot: Path, out: Path, fast: bool = False, workers: int = 4) -> dict:
    """Render overlay.mov. The HTTP root must contain both the page and the shot folder; for shots
    outside the repo (or on another Windows drive) the spec + label track are staged into a temp
    folder inside the recipe so nothing outside is served."""
    spec = json.loads(shot.read_text(encoding="utf-8"))
    def _go(spec_path: Path) -> dict:
        return render(PAGE, spec_path, out, REPO, alpha=True, workers=workers if fast else 1)

    if _inside(shot, REPO):
        return _go(shot)
    stage = Path(tempfile.mkdtemp(prefix="_stage_", dir=HERE))
    try:
        shutil.copy2(shot, stage / "shot.json")
        lt = spec.get("params", {}).get("label_track", "label_track.json")
        src_lt = (shot.parent / lt)
        if src_lt.exists():
            dst = stage / lt
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src_lt, dst)
        return _go(stage / "shot.json")
    finally:
        shutil.rmtree(stage, ignore_errors=True)


def composite(spec: dict, plate: Path | None, overlay: Path, out: Path) -> None:
    w, h = int(spec.get("width", 1080)), int(spec.get("height", 1920))
    fps = int(spec.get("fps", 30))
    dur = float(spec.get("duration_sec", 5))
    n = round(dur * fps)
    if plate and plate.exists():
        base_in = ["-i", str(plate)]
        # conform the plate: size, fps, and hold the last frame if it is a little short
        base_f = (f"[0:v]scale={w}:{h}:flags=lanczos,setsar=1,fps={fps},"
                  f"tpad=stop_mode=clone:stop_duration={dur:.3f},format=gbrp[b]")
    else:
        base_in = ["-f", "lavfi", "-i", f"color=c=0x7f8288:s={w}x{h}:r={fps}:d={dur:.3f}"]
        base_f = "[0:v]format=gbrp[b]"
    fc = (f"{base_f};[1:v]fps={fps},format=gbrap[o];"
          f"[b][o]overlay=format=gbrp:eof_action=pass,"
          f"scale=out_color_matrix=bt709:out_range=tv,format=yuv420p[v]")
    cmd = [ffmpeg(), "-y", "-loglevel", "error", *base_in, "-i", str(overlay),
           "-filter_complex", fc, "-map", "[v]", "-frames:v", str(n), "-r", str(fps),
           "-c:v", "libx264", "-preset", "medium", "-crf", "16", "-pix_fmt", "yuv420p",
           "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
           "-movflags", "+faststart", "-an", str(out)]
    r = run(cmd)
    if r.returncode != 0:
        raise SystemExit("composite failed:\n" + r.stderr[-2000:])


def stills(video: Path, times: list[float], prefix: Path) -> list[str]:
    outs = []
    for t in times:
        o = prefix.parent / f"{prefix.name}_{t:05.2f}.jpg"
        run([ffmpeg(), "-y", "-loglevel", "error", "-ss", f"{t:.3f}", "-i", str(video),
             "-frames:v", "1", "-q:v", "2", str(o)])
        outs.append(str(o))
    return outs


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--shot", required=True, type=Path)
    ap.add_argument("--plate", type=Path, default=None)
    ap.add_argument("--overlay-only", action="store_true")
    ap.add_argument("--composite-only", action="store_true")
    ap.add_argument("--fast", action="store_true", help="parallel CDP capture (see docstring)")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--stills", default="", help="comma separated seconds, e.g. 0.5,2,4")
    a = ap.parse_args()

    shot = a.shot.resolve()
    spec = json.loads(shot.read_text(encoding="utf-8"))
    d = shot.parent
    overlay, out = d / "overlay.mov", d / "shot.mp4"
    plate = (a.plate or d / "plate.mp4").resolve()
    res: dict = {"shot": str(shot)}

    if not a.composite_only:
        t0 = time.time()
        r = render_overlay(shot, overlay, a.fast, a.workers)
        secs = time.time() - t0
        res.update(overlay=str(overlay), frames=r["frames"], render_seconds=round(secs, 1),
                   render_sec_per_shot_sec=round(secs / max(0.01, float(spec.get("duration_sec", 1))), 2),
                   page_errors=r["page_errors"])
    if not a.overlay_only:
        if not plate.exists():
            print(f"[hud_overlay] {plate} missing -> compositing over neutral grey (preview)", file=sys.stderr)
        t0 = time.time()
        composite(spec, plate if plate.exists() else None, overlay, out)
        res.update(shot_mp4=str(out), composite_seconds=round(time.time() - t0, 1),
                   plate=str(plate) if plate.exists() else None)
        if a.stills:
            ts = [float(x) for x in a.stills.split(",") if x.strip()]
            res["stills"] = stills(out, ts, d / "shot")
    print(json.dumps(res, indent=2, ensure_ascii=False))
    if res.get("page_errors"):
        sys.exit(2)


if __name__ == "__main__":
    main()
