# diorama_shot

One AI **still** (a clay diorama, no text) becomes a moving shot with real parallax and zero
morphing. All motion is code: depth is estimated, the picture is split into depth layers with
inpainted backgrounds, and a Three.js camera flies through the 2.5D reconstruction. Anchors given
as image `uv` are tracked to screen every frame (`label_track.json`) so `hud_overlay` can pin
text, arrows and rings to them.

```
still.png ──prepare.py──> depth.png + layers/ ──index.html (render_page.py)──> plate.mp4 + label_track.json
```

## 1. Make the still (the only AI step)

Generate locally (e.g. FreeVideo H3 Image). Prompt guidance:

- **vertical 9:16** (e.g. 1080x1920 or larger); the renderer cover-fits, so wider images lose their sides
- **no text, no letters, no logos, no watermark** (text would move with the 3D surface; all text is added by `hud_overlay`)
- **white / off-white clay diorama**, matte handmade miniature, subtle colour accents only on the hero subject
- **soft overcast light**, soft shadows, no hard rim light or lens flare
- **slightly elevated 3/4 view** (about 30-45 degrees down), hero subject roughly centred or on a third
- **clean, simple background** (plain sky gradient or fading miniature city); avoid thin wires, fences, foliage lace
- clear depth separation: hero object in front of a calmer background

Example: `miniature white clay diorama of <place>, vertical 9:16, slightly elevated three-quarter
view, soft overcast light, matte handmade texture, tiny figures, clean pale background, tilt-shift
miniature look, no text, no letters, no watermark`

## 2. Prepare (depth + layers)

```bash
pip install torch --index-url https://download.pytorch.org/whl/cpu   # or the CUDA wheel, see requirements.txt
pip install -r recipes/diorama_shot/requirements.txt

python recipes/diorama_shot/prepare.py videos/<slug>/shots/<beat>/shot.json        # image = params.image
python recipes/diorama_shot/prepare.py still.png --out videos/<slug>/shots/<beat>  # or explicit
python recipes/diorama_shot/prepare.py still.png --depth my_depth.png --out ...    # skip the model
```

- Depth model: **Depth Anything V2 Small** (`depth-anything/Depth-Anything-V2-Small-hf`, Apache-2.0)
  via HuggingFace transformers; CUDA if available, else CPU (MPS on Macs). First run downloads ~100 MB.
  `--model` accepts Base/Large, but those are **CC-BY-NC** (non-commercial) - don't use them for monetised reels.
- `--depth`: any grayscale map; default convention white = near (`--depth-convention depth` for white = far).
  `params.depth_source` in shot.json does the same.
- Edge cleanup (numpy only): guided filter on the image + edge snapping so depth steps sit on colour edges.
- Layers: `--layers` (default 4) cuts are placed at the disparities that separate the most depth
  discontinuities (not plain quantiles); layers under 2 % of the image are merged. Each layer
  hands a `--edge-band` (4 px) strip of mixed edge pixels to the nearer layer, and the colour/depth
  hidden behind nearer layers is inpainted (push-pull), so moves reveal soft background instead of
  stretched rubber or left-behind debris.

Outputs next to shot.json: `depth.png` (16-bit, white = near) and `layers/` (`layers.json`,
`layer_<k>.png` RGBA, `layer_<k>_depth.u16`, `depth_mesh.u16`, `mask_<k>.png`). Typical time:
10-40 s per image on CPU.

## 3. Render

```bash
python recipes/_render/render_page.py --page recipes/diorama_shot/index.html \
  --spec videos/<slug>/shots/<beat>/shot.json --out videos/<slug>/shots/<beat>/plate.mp4 \
  --label-track videos/<slug>/shots/<beat>/label_track.json
```

`--root` (default: repo root) must contain both the page and the shot folder. The page imports
three.js with a relative path, so any root that contains the repo works (e.g. `--root ..`).

## shot.json

```json
{
  "id": "b03_srirangam", "recipe": "diorama_shot", "duration_sec": 5, "fps": 30, "width": 1080, "height": 1920,
  "camera": {"move": "orbit_left", "strength": 0.7, "ease": "inOutSine"},
  "params": {"image": "still.png", "tiltshift": 0.55, "dust": 40},
  "anchors": [{"id": "gopuram", "uv": [0.757, 0.50]}, {"id": "vimana", "uv": [0.451, 0.223]}]
}
```

Camera moves (`strength` 0..1; the page auto-reduces it if the move would need more overscan than `max_zoom`):

| move | what it does |
|---|---|
| `push_in` / `pull_out` | dolly forward / back (pull_out ends on the original framing) |
| `orbit_left` / `orbit_right` | arc around a vertical axis at the pivot depth, pivot stays put |
| `crane_up` / `crane_down` | arc vertically around the pivot (rise + tilt down) |
| `pan_left` / `pan_right` | lateral slide (truck), heading fixed - classic 2.5D parallax slide |
| `static` | no camera move (dust, haze, grain still animate) |

Eases: `linear`, `inOutSine` (default), `inOutQuad`, `inOutCubic`, `outCubic`, `outSine`.
Anchors: only `uv` ([u, v], 0..1 from the image's top-left) is used; `geo`/`xyz` are ignored.

`params` (all optional):

| param | default | meaning |
|---|---|---|
| `image` | - | still path relative to shot.json (used by prepare.py) |
| `layers` | `layers/layers.json` | bundle written by prepare.py |
| `parallax` | 1.0 | multiplier on the parallax budget (0..2). 1 = about 7.5 % of frame width between nearest and farthest point for lateral moves |
| `push_mix` | 0.3 | small forward drift blended into orbit/pan/crane |
| `max_zoom` | 1.35 | overscan ceiling; guarantees no black borders |
| `depth_range` | 3.0 | far/near distance ratio of the reconstruction (2 = shallow relief, 5 = deep) |
| `fov` | 40 | reconstruction camera vertical FOV |
| `pivot_uv` | first anchor | orbit/crane pivot (only its depth/height are used) |
| `tiltshift` | 0.55 | blur of top/bottom bands (0 = off) |
| `focus_y`, `focus_band` | first anchor, 0.20 | centre (0 = top) and half-height of the sharp band |
| `grain` | 0.035 | film grain (deterministic per frame) |
| `vignette` | 0.28 | |
| `haze`, `haze_color` | 0, `#e9eef2` | slow drifting depth haze |
| `dust` | 40 | drifting dust motes (0 = off) |
| `saturation`, `contrast` | 1, 1 | final grade |
| `msaa` | 0 | scene multisampling (4 = slightly smoother edges, ~2x slower) |
| `mesh_stride` | 1 | 2 = 4x fewer triangles (faster, softer relief) |
| `edge_cut` | 0 | experimental: discard triangles steeper than this (disparity per uv) |

The page logs `[diorama] {...strength_used, zoom...}` to the console after boot.

## Limits (by design)

- **Small moves only.** It is a 2.5D reconstruction of one photo: the parallax budget is a few
  percent of frame width. Orbits are a **1-3 degree total sweep** at strength 1 (depends on pivot
  depth), not a turntable. Push-ins are the most forgiving move.
- **Cannot show the back or sides of objects**; anything hidden in the still is inpainted as a blur.
- **Nothing in the scene animates** (no walking figures, flags, water). Character / object
  animation goes to `blender_hero`.
- Thin structures (wires, flag ropes, railings, leaves) may smear or split; avoid them in the prompt.
- Depth is relative and monocular: big flat foregrounds sometimes read as a slanted card.
- Render is CPU WebGL (SwiftShader) in headless Chromium: roughly 1-3 s per frame at 1080x1920
  on a modern CPU (slower when the machine is busy). Use `mesh_stride: 2` for drafts.
