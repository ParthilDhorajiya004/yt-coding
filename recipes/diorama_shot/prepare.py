"""diorama_shot / prepare: one still image -> depth map + layered 2.5D bundle.

Turns the single AI still (clay diorama, no text) into what index.html needs:

  <shot dir>/depth.png                16-bit grayscale disparity (white = near), full working res
  <shot dir>/layers/layers.json       bundle manifest read by index.html
  <shot dir>/layers/layer_<k>.png     RGBA colour per depth layer (k = 0 is the farthest);
                                      colours behind nearer layers are inpainted so camera moves
                                      reveal plausible background instead of stretched "rubber"
  <shot dir>/layers/layer_<k>_depth.u16  per-layer disparity on the mesh grid, little-endian uint16
                                      (inpainted under nearer layers so the mesh never stretches)
  <shot dir>/layers/depth_mesh.u16    original disparity on the mesh grid (anchor lookup)
  <shot dir>/layers/mask_<k>.png      8-bit layer masks (debug / reuse)

Depth comes from Depth Anything V2 Small (HuggingFace transformers, Apache-2.0), CPU or CUDA
picked automatically, or from a user-supplied map (--depth) which skips the model entirely.

Usage:
  python recipes/diorama_shot/prepare.py videos/x/shots/b02/shot.json      # image = params.image
  python recipes/diorama_shot/prepare.py still.png --out videos/x/shots/b02
  python recipes/diorama_shot/prepare.py still.png --depth my_depth.png --out shots/b02
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image

MODEL_ID = "depth-anything/Depth-Anything-V2-Small-hf"


# --------------------------------------------------------------------------- small numpy kit

def _box(a: np.ndarray, r: int) -> np.ndarray:
    """Mean filter with a (2r+1)^2 window, edge-replicated, via cumulative sums (2D or 3D)."""
    if r <= 0:
        return a.copy()
    pad = [(r + 1, r)] + [(r + 1, r)] + [(0, 0)] * (a.ndim - 2)
    p = np.pad(a, pad, mode="edge").astype(np.float64)
    c = p.cumsum(0).cumsum(1)
    k = 2 * r + 1
    s = c[k:, k:] - c[:-k, k:] - c[k:, :-k] + c[:-k, :-k]
    return (s / (k * k)).astype(np.float32)


def guided_filter(guide: np.ndarray, src: np.ndarray, r: int, eps: float) -> np.ndarray:
    """He et al. guided filter (grey guide). Snaps depth edges onto colour edges."""
    mI, mp = _box(guide, r), _box(src, r)
    cov = _box(guide * src, r) - mI * mp
    var = _box(guide * guide, r) - mI * mI
    a = cov / (var + eps)
    b = mp - a * mI
    return _box(a, r) * guide + _box(b, r)


def _minmax(a: np.ndarray, r: int, fn) -> np.ndarray:
    p = np.pad(a, r, mode="edge")
    win = np.lib.stride_tricks.sliding_window_view(p, (2 * r + 1,), axis=1)
    p = fn(win, axis=-1)
    win = np.lib.stride_tricks.sliding_window_view(p, (2 * r + 1,), axis=0)
    return fn(win, axis=-1)


def snap_edges(d: np.ndarray, r: int = 2) -> np.ndarray:
    """Push soft depth transitions to the nearer local extreme -> crisp steps, fewer flying pixels."""
    lo, hi = _minmax(d, r, np.min), _minmax(d, r, np.max)
    rng = hi - lo
    snapped = np.where(d - lo < hi - d, lo, hi)
    w = np.clip((rng - 0.04) / 0.08, 0.0, 1.0)  # only where there is a real step
    return d * (1 - w) + snapped * w


def _resize(a: np.ndarray, size: tuple[int, int], resample=Image.BILINEAR) -> np.ndarray:
    """Resize float32 array (H,W) or (H,W,C) to size=(w,h)."""
    if a.ndim == 2:
        return np.asarray(Image.fromarray(a.astype(np.float32), "F").resize(size, resample), np.float32)
    return np.stack([_resize(a[..., c], size, resample) for c in range(a.shape[2])], -1)


def push_pull(img: np.ndarray, w: np.ndarray) -> np.ndarray:
    """Fill pixels where w==0 from w>0 neighbours (pyramid push-pull). img (H,W[,C]), w (H,W) in 0..1."""
    squeeze = img.ndim == 2
    if squeeze:
        img = img[..., None]
    h, wd = w.shape
    if h <= 1 and wd <= 1:
        return img[..., 0] if squeeze else img
    if w.min() >= 0.999:
        return img[..., 0] if squeeze else img
    ph, pw = h + (h & 1), wd + (wd & 1)
    ip = np.pad(img * w[..., None], ((0, ph - h), (0, pw - wd), (0, 0)), mode="edge")
    wp = np.pad(w, ((0, ph - h), (0, pw - wd)), mode="edge")
    cs = ip.reshape(ph // 2, 2, pw // 2, 2, -1).sum((1, 3))
    ws = wp.reshape(ph // 2, 2, pw // 2, 2).sum((1, 3))
    low = np.where(ws[..., None] > 1e-6, cs / np.maximum(ws, 1e-6)[..., None], 0)
    low = push_pull(low, np.clip(ws, 0, 1))
    up = _resize(low, (pw, ph))[:h, :wd]
    if up.ndim == 2:
        up = up[..., None]
    out = img * w[..., None] + up * (1 - w[..., None])
    return out[..., 0] if squeeze else out


# --------------------------------------------------------------------------- depth

def pick_device(pref: str) -> str:
    import torch

    if pref != "auto":
        return pref
    if torch.cuda.is_available():
        return "cuda"
    if getattr(torch.backends, "mps", None) and torch.backends.mps.is_available():
        return "mps"
    return "cpu"


def estimate_depth(img: Image.Image, device: str, infer_size: int, model_id: str) -> np.ndarray:
    """Relative disparity (larger = nearer), same size as img, float32."""
    try:
        import torch
        from transformers import AutoImageProcessor, AutoModelForDepthEstimation
    except ImportError as exc:  # pragma: no cover
        raise SystemExit(
            "Depth model needs torch + transformers: pip install -r recipes/diorama_shot/requirements.txt\n"
            "(or pass --depth your_depth.png to skip the model)"
        ) from exc
    dev = pick_device(device)
    t0 = time.time()
    proc = AutoImageProcessor.from_pretrained(model_id)
    model = AutoModelForDepthEstimation.from_pretrained(model_id).to(dev).eval()
    s = max(14, int(round(infer_size / 14)) * 14)
    proc.size = {"height": s, "width": s}  # keep_aspect_ratio + lower_bound => short side = s
    preds = []
    for flip in (False, True):  # flip TTA: cheap, steadier edges
        im = img.transpose(Image.FLIP_LEFT_RIGHT) if flip else img
        inputs = {k: v.to(dev) for k, v in proc(images=im, return_tensors="pt").items()}
        with torch.no_grad():
            pd = model(**inputs).predicted_depth  # (1, h, w)
        pd = torch.nn.functional.interpolate(pd[:, None], size=(img.height, img.width),
                                             mode="bicubic", align_corners=False)[0, 0]
        pd = pd.float().cpu().numpy()
        preds.append(pd[:, ::-1] if flip else pd)
    print(f"[prepare] depth model {model_id} on {dev}: {time.time() - t0:.1f}s", flush=True)
    return np.ascontiguousarray((preds[0] + preds[1]) / 2, dtype=np.float32)


def load_user_depth(path: Path, size: tuple[int, int], convention: str) -> np.ndarray:
    im = Image.open(path)
    a = np.asarray(im, dtype=np.float32)
    if a.ndim == 3:
        a = a[..., :3].mean(-1)
    a = _resize(a, size, Image.BICUBIC)
    return -a if convention == "depth" else a


def normalize(d: np.ndarray) -> np.ndarray:
    lo, hi = np.percentile(d, 0.5), np.percentile(d, 99.5)
    return np.clip((d - lo) / max(hi - lo, 1e-6), 0, 1).astype(np.float32)


# --------------------------------------------------------------------------- layers

def pick_thresholds(d: np.ndarray, k: int, min_gap: float = 0.06) -> list[float]:
    """k-1 cut values placed where they separate the most depth discontinuities.

    Every neighbour pair (2 px apart) whose disparity jumps by > 0.04 is an interval [far, near];
    a cut inside it puts the two sides on different layers (= clean parallax, no stretching).
    Greedy: take the disparity that splits the most jump-weighted intervals, drop those, repeat.
    Falls back to quantile cuts when the image has few real discontinuities.
    """
    bins = 512
    lo_l, hi_l = [], []
    for a, b in ((d[:, :-2], d[:, 2:]), (d[:-2, :], d[2:, :])):
        jump = np.abs(a - b)
        sel = jump > 0.04
        lo_l.append(np.minimum(a, b)[sel]); hi_l.append(np.maximum(a, b)[sel])
    lo_v, hi_v = np.concatenate(lo_l), np.concatenate(hi_l)
    cuts: list[float] = []
    q_lo, q_hi = np.quantile(d, 0.03), np.quantile(d, 0.97)  # don't cut off slivers
    active = np.ones(lo_v.shape, bool)
    for _ in range(k - 1):
        if active.sum() < d.size * 0.002:
            break
        li = np.clip((lo_v[active] * bins).astype(int) + 1, 0, bins)
        hi_i = np.clip((hi_v[active] * bins).astype(int), 0, bins)
        w = (hi_v[active] - lo_v[active])
        cov = np.zeros(bins + 2)
        np.add.at(cov, li, w); np.add.at(cov, hi_i + 1, -w)
        cov = np.cumsum(cov)[: bins + 1]
        xs = np.arange(bins + 1) / bins
        cov[(xs < q_lo) | (xs > q_hi)] = 0
        for c in cuts:
            cov[np.abs(xs - c) < min_gap] = 0
        if cov.max() <= 0:
            break
        c = float(xs[int(np.argmax(cov))])
        cuts.append(c)
        active &= ~((lo_v < c) & (hi_v > c))
    if len(cuts) < k - 1:  # fill the rest with quantile cuts away from existing ones
        for q in np.linspace(0, 1, k + 1)[1:-1]:
            c = float(np.quantile(d, q))
            if len(cuts) < k - 1 and all(abs(c - x) >= min_gap for x in cuts) and q_lo < c < q_hi:
                cuts.append(c)
    cuts = sorted(cuts)
    # merge layers that would hold < 2% of the image (pure overdraw cost, no parallax gain)
    changed = True
    while changed and cuts:
        changed = False
        b = [0.0] + cuts + [1.0001]
        cov = [float(((d >= b[i]) & (d < b[i + 1])).mean()) for i in range(len(b) - 1)]
        i = int(np.argmin(cov))
        if cov[i] < 0.02:
            j = i - 1 if i == len(cuts) or (i > 0 and cov[i - 1] < cov[i + 1]) else i
            cuts.pop(max(0, min(j, len(cuts) - 1)))
            changed = True
    return cuts


def _dilate(m: np.ndarray, r: int) -> np.ndarray:
    return _minmax(m, r, np.max) if r > 0 else m


def _erode(m: np.ndarray, r: int) -> np.ndarray:
    return _minmax(m, r, np.min) if r > 0 else m


def build_layers(d: np.ndarray, cuts: list[float], band: int):
    """Layered depth image, far -> near, at d's resolution.

    For layer k with disparity range [lo, hi):
      cut_k    = pixels at least as near as lo (cleaned of 1-px crumbs)
      alpha_k  = cut_k dilated by `band` px  (k = 0: everything). The near side owns the mixed
                 edge pixels, so they travel with the object instead of staying behind as debris.
      known_k  = alpha_k minus (cut_{k+1} dilated by band): original colours kept there, the rest
                 (what nearer layers hide) is inpainted -> disocclusions show plausible background.
      depth_k  = own-range disparity inpainted everywhere and clamped to [lo, hi] -> no stretched
                 triangles inside the layer mesh.
    Yields (k, lo, hi, own, alpha, known, depth).
    """
    bounds = [0.0] + cuts + [1.0001]
    cutm = []
    for lo in bounds[:-1]:
        m = (d >= lo).astype(np.float32)
        m = _dilate(_erode(m, 1), 1)  # open: drop isolated crumbs
        m = _erode(_dilate(m, 1), 1)  # close: fill pin holes
        cutm.append(m)
    cutm[0] = np.ones_like(d)
    cutm.append(np.zeros_like(d))
    for k in range(len(bounds) - 1):
        lo, hi = bounds[k], bounds[k + 1]
        alpha = _dilate(cutm[k], band) if k > 0 else cutm[k]
        nearer = _dilate(cutm[k + 1], band)
        known = np.clip(alpha - nearer, 0, 1)
        own = np.clip(cutm[k] - cutm[k + 1], 0, 1)
        src = np.clip(own - nearer, 0, 1)
        if src.sum() < 16:
            src = own
        dep = np.clip(push_pull(d, src), lo, min(hi, 1.0))
        yield k, lo, hi, own, alpha, known, dep


# --------------------------------------------------------------------------- main

def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("input", type=Path, help="shot.json (uses params.image) or an image file")
    ap.add_argument("--out", type=Path, default=None, help="output dir (default: folder of shot.json/image)")
    ap.add_argument("--depth", type=Path, default=None, help="user depth map, skips the model")
    ap.add_argument("--depth-convention", choices=["disparity", "depth"], default="disparity",
                    help="for --depth: disparity = white is near (Depth Anything style), depth = white is far")
    ap.add_argument("--device", default="auto", help="auto | cpu | cuda | mps")
    ap.add_argument("--model", default=MODEL_ID, help="HF model id (Base/Large are CC-BY-NC!)")
    ap.add_argument("--infer-size", type=int, default=756, help="model input short side (multiple of 14)")
    ap.add_argument("--layers", type=int, default=4, help="number of depth layers (1 = single mesh)")
    ap.add_argument("--max-size", type=int, default=3072, help="long side of colour textures")
    ap.add_argument("--work-size", type=int, default=1536, help="long side for depth processing")
    ap.add_argument("--mesh-size", type=int, default=512, help="long side of the mesh grid")
    ap.add_argument("--edge-band", type=float, default=4,
                    help="px (at 1536 work res) of edge pixels handed to the nearer layer")
    ap.add_argument("--no-refine", action="store_true", help="skip guided-filter edge cleanup")
    a = ap.parse_args()

    t0 = time.time()
    inp = a.input
    if inp.suffix.lower() == ".json":
        spec = json.loads(inp.read_text(encoding="utf-8"))
        rel = (spec.get("params") or {}).get("image")
        if not rel:
            raise SystemExit("shot.json has no params.image")
        img_path = (inp.parent / rel).resolve()
        out = a.out or inp.parent
        if a.depth is None and (spec.get("params") or {}).get("depth_source"):
            a.depth = (inp.parent / spec["params"]["depth_source"]).resolve()
    else:
        img_path, out = inp, a.out or inp.parent
    out = Path(out)
    (out / "layers").mkdir(parents=True, exist_ok=True)

    src = Image.open(img_path).convert("RGB")
    W0, H0 = src.size

    def fit(long_side: int) -> tuple[int, int]:
        s = min(1.0, long_side / max(W0, H0))
        return max(2, round(W0 * s)), max(2, round(H0 * s))

    tex_size, work_size = fit(a.max_size), fit(a.work_size)
    mw, mh = fit(a.mesh_size)
    work_img = src.resize(work_size, Image.LANCZOS)

    if a.depth is not None:
        raw = load_user_depth(a.depth, work_size, a.depth_convention)
        print(f"[prepare] using user depth {a.depth}", flush=True)
    else:
        raw = estimate_depth(src if max(W0, H0) <= 2048 else src.resize(fit(2048), Image.LANCZOS),
                             a.device, a.infer_size, a.model)
        raw = _resize(raw, work_size, Image.BICUBIC)
    d = normalize(raw)

    if not a.no_refine:
        g = np.asarray(work_img.convert("L"), np.float32) / 255.0
        r = max(2, round(max(work_size) / 192))
        d = guided_filter(g, d, r, 1e-3)
        d = snap_edges(np.clip(d, 0, 1), r=max(1, r // 3))
        d = guided_filter(g, d, max(1, r // 4), 1e-4)
        d = np.clip(d, 0, 1)

    Image.fromarray((d * 65535 + 0.5).astype(np.uint16)).save(out / "depth.png")

    rgb_tex = np.asarray(src.resize(tex_size, Image.LANCZOS), np.float32) / 255.0
    d_tex = _resize(d, tex_size)
    cuts = pick_thresholds(d, max(1, a.layers))
    band = max(1, round(a.edge_band * max(work_size) / 1536))
    layers_meta = []
    for k, lo, hi, own, alpha, known, dep in build_layers(d, cuts, band):
        known_t = np.clip(_resize(known, tex_size), 0, 1)
        col = push_pull(rgb_tex, (known_t > 0.5).astype(np.float32))
        alpha_t = np.clip(_resize(alpha, tex_size), 0, 1)
        rgba = np.concatenate([col, alpha_t[..., None]], -1)
        Image.fromarray((np.clip(rgba, 0, 1) * 255 + 0.5).astype(np.uint8), "RGBA").save(
            out / "layers" / f"layer_{k}.png", compress_level=4)
        dm = _resize(dep, (mw, mh), Image.BOX)
        (dm * 65535 + 0.5).astype("<u2").tofile(out / "layers" / f"layer_{k}_depth.u16")
        Image.fromarray((own * 255).astype(np.uint8)).save(out / "layers" / f"mask_{k}.png")
        layers_meta.append({"color": f"layer_{k}.png", "depth": f"layer_{k}_depth.u16",
                            "range": [round(lo, 4), round(min(hi, 1.0), 4)],
                            "coverage": round(float(own.mean()), 4)})
        print(f"[prepare] layer {k}: disparity {lo:.3f}..{min(hi, 1):.3f}  coverage {own.mean():.1%}", flush=True)

    (_resize(d, (mw, mh), Image.BOX) * 65535 + 0.5).astype("<u2").tofile(out / "layers" / "depth_mesh.u16")
    meta = {
        "version": 1,
        "source": str(img_path.name),
        "image_size": [W0, H0],
        "tex_size": list(tex_size),
        "mesh_size": [mw, mh],
        "depth_encoding": "uint16 little-endian, row-major from top-left, disparity 0..65535 (65535 = nearest)",
        "depth_mesh": "depth_mesh.u16",
        "thresholds": [round(c, 4) for c in cuts],
        "layers": layers_meta,
        "model": None if a.depth else a.model,
    }
    (out / "layers" / "layers.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print(f"[prepare] done in {time.time() - t0:.1f}s -> {out}", flush=True)


if __name__ == "__main__":
    sys.exit(main())
