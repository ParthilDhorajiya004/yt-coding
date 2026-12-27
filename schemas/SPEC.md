# Auto-Director contracts

Every stage talks through plain JSON files inside one video folder
(`videos/<YYYY-MM-DD_slug>/`). Any stage can be re-run on its own.

```
videos/<slug>/
  reference/analysis.json      <- director analyze   (reference video measurements)
  reference/contact_sheet.jpg
  research/brief.json          <- agent (topic facts, places, sources)  [schema: brief]
  research/style_report.json   <- director classify  (which archetype the reference is)
  plan/blueprint.json          <- director decide    (beats + recipe per beat + reasons)
  shots/<beat_id>/shot.json    <- director decide    (one shot spec per beat)
  shots/<beat_id>/plate.mp4    <- recipe renderer    (picture only, no text)
  shots/<beat_id>/label_track.json <- recipe renderer (screen position of every anchor, per frame)
  shots/<beat_id>/overlay.mov  <- hud_overlay       (text/arrows/rings, alpha, same length)
  shots/<beat_id>/shot.mp4     <- hud_overlay       (plate + overlay composited)
  audio/voiceover_timing.json  <- existing voice step (scripts/generate_gujarati_voice.py)
  output/final.mp4             <- director assemble  (voice-led: video length == voice length)
```

All video is **1080x1920, 30 fps, yuv420p H.264** unless the shot spec says otherwise.

## shot.json (input to every recipe)

```json
{
  "id": "b02_somnath",
  "recipe": "map_shot | diorama_shot | blender_hero",
  "duration_sec": 6.5,
  "fps": 30, "width": 1080, "height": 1920,
  "camera": {"move": "push_in | pull_out | orbit_left | orbit_right | crane_up | crane_down | pan_left | pan_right | static",
             "strength": 0.6, "ease": "inOutSine"},
  "params": { "...recipe specific, see recipes/<name>/README.md..." },
  "anchors": [
    {"id": "somnath", "geo": [70.401, 20.888]},
    {"id": "spire",   "uv": [0.52, 0.31]},
    {"id": "gate",    "xyz": [0.0, 1.2, 0.4]}
  ],
  "overlays": [
    {"type": "callout",   "anchor": "somnath", "text": "SOMNATH TEMPLE", "start": 0.4, "end": 5.5},
    {"type": "arrow",     "from_anchor": "somnath", "to": [0.5, 0.95], "text": "DUE SOUTH", "start": 2.0, "end": 6.0},
    {"type": "scan_ring", "anchor": "spire", "start": 1.0, "end": 4.0},
    {"type": "measure",   "from_anchor": "base", "to_anchor": "spire", "text": "15 m", "start": 1.0, "end": 5.0},
    {"type": "counter",   "anchor": "gate", "from": 0, "to": 12008, "suffix": " stones", "start": 0.5, "end": 3.0},
    {"type": "title",     "text": "...", "start": 0.0, "end": 2.5},
    {"type": "caption",   "text": "...", "start": 0.0, "end": 3.0}
  ],
  "style": {"accent": "#FF5A36", "hud": "#5FF2E6", "font": "Noto Sans Gujarati"}
}
```

Anchor kinds: `geo` = [lon, lat] (map_shot), `uv` = [u, v] in the source image, 0..1 from
top-left (diorama_shot), `xyz` = world position in metres (blender_hero). A recipe ignores
anchor kinds it does not understand.

## label_track.json (output of every recipe, input to hud_overlay)

```json
{
  "fps": 30, "width": 1080, "height": 1920, "frames": 195,
  "anchors": {
    "somnath": [[540.2, 880.1, 1], [541.0, 879.4, 1], "... one [x, y, visible] per frame (pixels, top-left origin)"]
  }
}
```

`visible` is 1 when the point is inside the frame and not behind the camera, else 0.
Frame `i` corresponds to time `i / fps`. Length of every anchor array == `frames`.

## Render harness (recipes/_render/render_page.py)

Browser recipes (map_shot, diorama_shot, hud_overlay) render deterministically: the page
exposes `window.__ready` (Promise), `window.__frameCount`, and
`window.__renderFrame(i)` (Promise, draws frame i). The harness screenshots every frame with
headless Chromium (Playwright) and encodes with FFmpeg. Optional `window.__labelTrack()`
returns the label_track object after all frames are drawn.
