"""Deterministic frame-by-frame renderer for browser recipes (Three.js / GSAP / HTML).

The page must expose:
  window.__ready            Promise, resolves when assets are loaded
  window.__frameCount       int, number of frames to render
  window.__renderFrame(i)   Promise, draws frame i (time = i / fps)
  window.__labelTrack()     optional, returns label_track.json object after rendering

The shot spec is injected as window.__SPEC and its URL path as window.__SPEC_URL so the page
can resolve asset paths relative to the spec file.

Usage:
  python recipes/_render/render_page.py --page recipes/map_shot/index.html \
      --spec videos/x/shots/b01/shot.json --out videos/x/shots/b01/plate.mp4 \
      [--label-track videos/x/shots/b01/label_track.json] [--alpha] [--root .]
"""
from __future__ import annotations

import argparse
import asyncio
import base64
import functools
import http.server
import json
import os
import shutil
import socketserver
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
from director.ffmpeg_util import ffmpeg  # noqa: E402

CHROME_ARGS = [
    "--use-angle=swiftshader",
    "--enable-unsafe-swiftshader",
    "--ignore-gpu-blocklist",
    "--enable-webgl",
    "--disable-dev-shm-usage",
    "--force-color-profile=srgb",
]


class _Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):  # noqa: D401
        pass

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()


def _serve(root: Path) -> tuple[socketserver.TCPServer, int]:
    handler = functools.partial(_Quiet, directory=str(root))
    srv = socketserver.ThreadingTCPServer(("127.0.0.1", 0), handler)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, srv.server_address[1]


def _url_path(root: Path, p: Path) -> str:
    rel = os.path.relpath(p.resolve(), root.resolve())
    if rel.startswith(".."):
        raise SystemExit(f"{p} is outside --root {root}; pass a --root that contains both page and spec")
    return "/" + rel.replace(os.sep, "/")


def default_workers() -> int:
    return max(1, min(6, (os.cpu_count() or 4) // 3))


def _encoder(alpha: bool) -> list[str]:
    if alpha:
        return ["-c:v", "prores_ks", "-profile:v", "4444", "-pix_fmt", "yuva444p10le"]
    return ["-c:v", "libx264", "-preset", "medium", "-crf", "16", "-pix_fmt", "yuv420p"]


def render_parallel(page: Path, spec_path: Path, out: Path, root: Path, alpha: bool = False,
                    label_track: Path | None = None, workers: int = 4, timeout_s: float = 180.0) -> dict:
    """Same contract as render(), split over N headless browsers (frames are deterministic, so each
    browser renders a contiguous range). CDP fast capture. Label tracks are merged by range."""
    from playwright.async_api import async_playwright

    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    w, h, fps = int(spec.get("width", 1080)), int(spec.get("height", 1920)), int(spec.get("fps", 30))
    init = f"window.__SPEC = {json.dumps(spec)}; window.__SPEC_URL = {json.dumps(_url_path(root, spec_path))};"
    url_page = _url_path(root, page)
    srv, port = _serve(root)
    tmp = Path(tempfile.mkdtemp(prefix="render_segs_"))
    logs: list[str] = []
    ext = ".mov" if alpha else ".mp4"
    t0 = time.time()

    async def open_page(pw):
        browser = await pw.chromium.launch(args=CHROME_ARGS)
        ctx = await browser.new_context(viewport={"width": w, "height": h}, device_scale_factor=1)
        pg = await ctx.new_page()
        pg.on("console", lambda m: logs.append(f"[{m.type}] {m.text}"))
        pg.on("pageerror", lambda e: logs.append(f"[pageerror] {e}"))
        await pg.add_init_script(init)
        await pg.goto(f"http://127.0.0.1:{port}{url_page}", wait_until="load")
        await pg.wait_for_function("window.__ready !== undefined", timeout=timeout_s * 1000)
        await pg.evaluate("() => window.__ready")
        return browser, ctx, pg

    async def worker(pw, frames: list[int], seg: Path):
        browser, ctx, pg = await open_page(pw)
        cdp = await ctx.new_cdp_session(pg)
        if alpha:
            await cdp.send("Emulation.setDefaultBackgroundColorOverride", {"color": {"r": 0, "g": 0, "b": 0, "a": 0}})
        proc = await asyncio.create_subprocess_exec(
            ffmpeg(), "-y", "-loglevel", "error", "-f", "image2pipe", "-framerate", str(fps), "-c:v", "png",
            "-i", "-", *_encoder(alpha), str(seg), stdin=asyncio.subprocess.PIPE)
        for i in frames:
            await pg.evaluate("(i) => window.__renderFrame(i)", i)
            r = await cdp.send("Page.captureScreenshot", {"format": "png", "optimizeForSpeed": True,
                                                         "fromSurface": True,
                                                         "clip": {"x": 0, "y": 0, "width": w, "height": h, "scale": 1}})
            proc.stdin.write(base64.b64decode(r["data"]))
            await proc.stdin.drain()
        proc.stdin.close()
        if await proc.wait() != 0:
            raise SystemExit(f"ffmpeg segment encode failed: {seg}")
        track = None
        if label_track is not None and await pg.evaluate("() => typeof window.__labelTrack === 'function'"):
            track = await pg.evaluate("() => window.__labelTrack()")
        await browser.close()
        return track

    async def main():
        async with async_playwright() as pw:
            browser, _, pg = await open_page(pw)
            n = int(await pg.evaluate("() => window.__frameCount"))
            await browser.close()
            k = max(1, min(workers, n))
            size = -(-n // k)
            chunks = [c for c in (list(range(j * size, min(n, (j + 1) * size))) for j in range(k)) if c]
            segs = [tmp / f"seg{j:02d}{ext}" for j in range(len(chunks))]
            tracks = await asyncio.gather(*(worker(pw, c, sg) for c, sg in zip(chunks, segs)))
            return n, chunks, segs, tracks

    try:
        n, chunks, segs, tracks = asyncio.run(main())
        lst = tmp / "list.txt"
        lst.write_text("".join(f"file '{p.as_posix()}'\n" for p in segs), encoding="utf-8")
        out.parent.mkdir(parents=True, exist_ok=True)
        extra = [] if alpha else ["-movflags", "+faststart"]
        r = subprocess.run([ffmpeg(), "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst),
                            "-c", "copy", *extra, str(out)], capture_output=True, text=True)
        if r.returncode != 0:
            raise SystemExit("ffmpeg concat failed:\n" + r.stderr[-1500:])
        merged = None
        if label_track is not None and tracks and all(t for t in tracks):
            merged = dict(tracks[0])
            merged["anchors"] = {aid: [None] * n for aid in tracks[0]["anchors"]}
            for chunk, t in zip(chunks, tracks):
                for aid, arr in t["anchors"].items():
                    for i in chunk:
                        merged["anchors"].setdefault(aid, [None] * n)[i] = arr[i]
            label_track.parent.mkdir(parents=True, exist_ok=True)
            label_track.write_text(json.dumps(merged), encoding="utf-8")
    finally:
        srv.shutdown()
        shutil.rmtree(tmp, ignore_errors=True)
    errors = [l for l in logs if l.startswith("[pageerror]") or l.startswith("[error]")]
    return {"frames": n, "workers": len(chunks), "seconds": round(time.time() - t0, 1), "out": str(out),
            "label_track": str(label_track) if merged else None, "page_errors": errors}


def render(page: Path, spec_path: Path, out: Path, root: Path, alpha: bool = False,
           label_track: Path | None = None, timeout_s: float = 180.0, workers: int = 1) -> dict:
    if workers > 1:
        return render_parallel(page, spec_path, out, root, alpha, label_track, workers, timeout_s)
    from playwright.sync_api import sync_playwright

    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    w, h, fps = int(spec.get("width", 1080)), int(spec.get("height", 1920)), int(spec.get("fps", 30))
    srv, port = _serve(root)
    out.parent.mkdir(parents=True, exist_ok=True)
    enc = _encoder(alpha) + ([] if alpha else ["-movflags", "+faststart"])
    cmd = [ffmpeg(), "-y", "-loglevel", "error", "-f", "image2pipe", "-framerate", str(fps),
           "-c:v", "png", "-i", "-", *enc, str(out)]
    t0 = time.time()
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(args=CHROME_ARGS)
            ctx = browser.new_context(viewport={"width": w, "height": h}, device_scale_factor=1)
            pg = ctx.new_page()
            logs: list[str] = []
            pg.on("console", lambda m: logs.append(f"[{m.type}] {m.text}"))
            pg.on("pageerror", lambda e: logs.append(f"[pageerror] {e}"))
            pg.add_init_script(
                f"window.__SPEC = {json.dumps(spec)}; window.__SPEC_URL = {json.dumps(_url_path(root, spec_path))};"
            )
            pg.goto(f"http://127.0.0.1:{port}{_url_path(root, page)}", wait_until="load")
            try:
                pg.wait_for_function("window.__ready !== undefined", timeout=timeout_s * 1000)
                pg.evaluate("() => window.__ready")
            except Exception:
                raise SystemExit("page never became ready:\n" + "\n".join(logs[-30:]))
            n = int(pg.evaluate("() => window.__frameCount"))
            proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
            for i in range(n):
                pg.evaluate("(i) => window.__renderFrame(i)", i)
                png = pg.screenshot(type="png", omit_background=alpha,
                                    clip={"x": 0, "y": 0, "width": w, "height": h})
                proc.stdin.write(png)
            proc.stdin.close()
            if proc.wait() != 0:
                raise SystemExit("ffmpeg encode failed")
            track = None
            if label_track is not None and pg.evaluate("() => typeof window.__labelTrack === 'function'"):
                track = pg.evaluate("() => window.__labelTrack()")
                label_track.parent.mkdir(parents=True, exist_ok=True)
                label_track.write_text(json.dumps(track), encoding="utf-8")
            errors = [l for l in logs if l.startswith("[pageerror]") or l.startswith("[error]")]
            browser.close()
    finally:
        srv.shutdown()
    return {"frames": n, "seconds": round(time.time() - t0, 1), "out": str(out),
            "label_track": str(label_track) if track else None, "page_errors": errors}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--page", required=True, type=Path)
    ap.add_argument("--spec", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--root", type=Path, default=None, help="HTTP root; default = repo root")
    ap.add_argument("--alpha", action="store_true", help="transparent background -> ProRes 4444 .mov")
    ap.add_argument("--label-track", type=Path, default=None)
    ap.add_argument("--workers", type=int, default=1, help="parallel browsers (0 = auto)")
    a = ap.parse_args()
    res = render(a.page, a.spec, a.out, a.root or REPO, a.alpha, a.label_track,
                 workers=a.workers or default_workers())
    print(json.dumps(res, indent=2))
    if res["page_errors"]:
        sys.exit(2)


if __name__ == "__main__":
    main()
