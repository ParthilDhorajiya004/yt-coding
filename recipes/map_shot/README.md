# map_shot

Animated 3D map plate (picture only, **no text**) rendered with three.js in headless Chromium.
Input `shot.json`, output `plate.mp4` + `label_track.json` (see `schemas/SPEC.md`).

```
python recipes/_render/render_page.py --page recipes/map_shot/index.html \
    --spec videos/<slug>/shots/<beat>/shot.json --out videos/<slug>/shots/<beat>/plate.mp4 \
    --label-track videos/<slug>/shots/<beat>/label_track.json
```

If the shot.json lives outside the repo, add `--root <folder containing both the repo and the shot>`
(the page uses relative import paths, so any root works). Works the same on Windows/macOS/Linux.

## How it works

1. GeoJSON / TopoJSON is loaded (paths relative to shot.json), projected with a local
   equirectangular projection scaled by cos(lat0) around the focus centre (units = km, roughly
   equal-area at regional scale), and simplified (Douglas-Peucker).
2. The camera is fitted to the focus bbox, then the whole move is sampled to find the ground area
   the shot ever sees.
3. That ground is baked **once** on the GPU: land mask (basemap land ∪ features) + blurred masks +
   draped decor (neighbour tint, borders) → procedural albedo, height and normal textures. The
   ground is a displaced plane using them, so per-frame cost is one textured mesh.
4. Highlighted regions are extruded slabs that rise and fade in; pins drop in with a bounce.
5. Every `geo` anchor is projected through the same camera each frame into `label_track.json`
   (z = terrain height, or the top of a raised region if the point is inside one, so the anchor
   sits exactly where a pin's tip touches the surface).

## shot.json fields used

- `duration_sec`, `fps`, `width`, `height`.
- `camera.move`: `push_in | pull_out | orbit_left | orbit_right | crane_up | crane_down | pan_left | pan_right | static`.
  `camera.strength` (0..1, default 0.6), `camera.ease` (`linear, inSine, outSine, inOutSine`
  (default)`, inQuad, outQuad, inOutQuad, inCubic, outCubic, inOutCubic, outQuart, inOutQuart, outExpo, inOutExpo, outBack`).
  The move always spans the whole shot. push_in starts at 1+0.6·strength × the framed distance
  and ends framed; pull_out is the reverse; orbit sweeps ±35°·strength of heading around the framed
  view; crane changes pitch (−18°…+10° ·strength) and pulls back slightly; pan slides the target
  ±18%·strength of the focus size.
- `anchors`: only `{"id", "geo": [lon, lat]}` anchors are used (others ignored).

## params

| key | type / default | meaning |
|---|---|---|
| `look` | `"glow_dark"` \| `"clay_white"` (default `glow_dark`) | preset; every preset key below can be overridden individually |
| `geojson` | path or list of paths (**required**) | regions (Polygon / MultiPolygon, FeatureCollection, Feature or TopoJSON). Drawn with fill tint + borders and can be highlighted / focused |
| `geojson_object` | string | object name when `geojson` is TopoJSON |
| `basemap` | path, `{"path", "object"}` or list | land context only (no borders), e.g. `world-50m.json` with `"object": "land"`. Without it only the features are land; everything else is sea |
| `name_property` | string | property used to match names (e.g. `NAME_1`). If unset, a name matches any string property (case-insensitive) |
| `focus` | list of names or `{"where": {prop: value}}` | features whose bbox is framed. Default: all features |
| `focus_bbox` | `[lon0, lat0, lon1, lat1]` | explicit frame instead of `focus` |
| `focus_padding` | float, 0 | extra bbox padding as a fraction of the bbox size |
| `frame_offset_y` | float, 0 | lens shift in NDC (−1..1): +0.2 pushes the map up to leave room for bottom text |
| `highlight` | list | regions that rise + colour in, one by one. Item: a name string, or `{"name"/"match": "Gujarat"` or `"where": {...}`, `"color"` (default look `highlight_color`), `"outline_color"` (default colour lightened), `"start"` s (default `index*0.8`), `"duration"` s rise time (0.9), `"end"` s (optional: lowers + fades out after), `"fade_out"` s (0.5), `"height_ratio"` (look default), `"brightness"` (glow fill multiplier, 0.8)}`. Several features may match one item |
| `pins` | list | `{"geo": [lon, lat]` or `"anchor": "<anchor id>"`, `"start"` s (default `0.3 + i*0.25`), `"color"`, `"size"` (×, 1), `"style"` (`beacon` / `pin`, look default), `"beam"` (beacon light beam, true)}` |
| `pin_scale` | float, 1 | global pin size multiplier (base = 5.5% of focus size) |
| `simplify_km` | float, focus/1400 | Douglas-Peucker tolerance |
| `texture_size` | int, 4096 | long side of the baked ground textures (lower = faster/less memory, blurrier) |
| `ground_segments` | int, 512 | displaced ground mesh resolution |
| `msaa` | int, 4 | multisampling of the main render target (0 = off) |
| `seed` | float, 0 | shifts the procedural terrain pattern |

### Look keys (defaults: glow_dark / clay_white)

| key | glow_dark | clay_white | meaning |
|---|---|---|---|
| `background` | `#05070b` | `#e9eef0` | clear + fog colour |
| `land_low`, `land_high` | dark / light rock | off-white shades | land albedo range |
| `sea_deep`, `sea_shallow` | `#0a1426` / `#1e3152` | `#c2dde9` / `#e4f1f5` | sea colour far from / near the coast |
| `relief_km_ratio` | 0.006 | 0.016 | terrain relief height as a fraction of focus size |
| `neighbor_fill`, `neighbor_fill_opacity` | `#1a2a6a`, 0.42 | –, 0 | tint draped over all features (dim "neighbour" look) |
| `border_color`, `border_width_px` | `#2f7bff`, 1.5 | `#a8a39a`, 1.6 | feature borders, in on-screen px at the framed distance |
| `border_glow` | 1 | 0 | >0 = borders are emissive (bloom glow), 0 = draped grey lines |
| `highlight_color` | `#ffb000` | `#ffffff` | default highlight colour (clay: multiplied with the terrain albedo) |
| `highlight_height_ratio` | 0.06 | 0.016 | slab height as fraction of focus size (clay adds terrain relief) |
| `highlight_texture` | 0.5 | 0 | how much terrain detail shows through a glow fill |
| `outline_width_px` | 3 | 0 | neon outline width on highlighted slabs (plus a soft halo) |
| `bloom_strength`, `bloom_radius`, `bloom_threshold` | 0.6, 0.45, 0.72 | 0 (off) | UnrealBloom |
| `exposure`, `tone_mapping` | 1.0, `neutral` | 1.18, `neutral` | `aces | neutral | agx | none` |
| `vignette` | 0.55 | 0.22 | edge darkening amount |
| `pitch_deg`, `heading_deg`, `fov_deg` | 58, 0, 32 | 52, 0, 30 | camera tilt (90 = top-down), heading (0 = north up), vertical FOV |
| `frame_fill` | 0.9 | 0.8 | fraction of the frame (NDC) the focus bbox fills at the framed pose |
| `sun_azimuth_deg`, `sun_elevation_deg` | 135, 38 | 300, 32 | key light direction |
| `shadows` | false | true | soft shadow map (relief, slabs, pins) |
| `pin_style`, `pin_color` | `beacon`, `#ff3b3b` | `pin`, `#e8473a` | default pin look |

## Example

```json
{
  "id": "b01_gujarat", "recipe": "map_shot", "duration_sec": 4, "fps": 30, "width": 1080, "height": 1920,
  "camera": {"move": "push_in", "strength": 0.6, "ease": "inOutSine"},
  "params": {
    "look": "glow_dark",
    "geojson": "../../assets/data/india_states.geojson",
    "basemap": {"path": "../../assets/data/world-50m.json", "object": "land"},
    "name_property": "NAME_1",
    "focus": ["Gujarat"],
    "highlight": [{"name": "Gujarat", "color": "#ffae00", "start": 0.6}],
    "pins": [{"anchor": "ahmedabad", "start": 1.4}, {"anchor": "somnath", "start": 1.8}]
  },
  "anchors": [{"id": "ahmedabad", "geo": [72.5714, 23.0225]}, {"id": "somnath", "geo": [70.401, 20.888]}]
}
```

## Data

Uses only data already in the video folder (`india_states.geojson`: GADM-style state polygons
with `NAME_1`; `gujarat_state.geojson`; `world-50m.json`: world-atlas TopoJSON, objects
`countries`/`land`). No extra data was downloaded. District-level highlighting works as soon as a
district GeoJSON is supplied (`name_property` e.g. `NAME_2`).

## Performance / limits

- Software WebGL (SwiftShader) at 1080×1920: roughly 3–4 s per frame after a ~2–20 s bake/compile
  (≈ 2 min per second of video on a 16-core box; measured 551 s / 638 s for the two 4 s test shots rendered in parallel). The first frame a new material appears in
  is slower (shader compile).
- Large inputs (the 21 MB India file) are fine: they are simplified on load.
- Basemap land (world-50m) and GADM coastlines differ slightly; the land mask is their union, so
  coastlines follow whichever is larger.
- No real elevation data: relief is procedural (stylised), not real topography.
- Anchors are not occlusion-tested against terrain/slabs (only frame bounds + behind-camera).
