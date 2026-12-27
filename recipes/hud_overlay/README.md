# hud_overlay

Thin, light HUD layer for a shot: callout pills on leader lines, glowing arrows, holographic
scan rings, measurement lines, rolling counters, gold 3D titles and word-by-word captions.
Anchored elements follow `label_track.json` every frame. Output is a transparent
ProRes 4444 `overlay.mov` plus `shot.mp4` = plate + overlay.

Design rule: **never cover the subject.** No big cards; strokes are 1.5-6 px, pills are small,
ring centres stay clear, and text has soft shadows instead of boxes.

## Run

```bash
cd recipes && npm install                 # once: gsap + bundled fonts (@fontsource/*)
python recipes/hud_overlay/composite.py --shot videos/<slug>/shots/<beat>/shot.json
#   --fast [--workers 4]   parallel CDP capture, ~3x faster (same output contract)
#   --plate other.mp4      use another plate      --stills 0.5,2,4   QA jpgs next to shot.json
#   --overlay-only / --composite-only
```

Writes `overlay.mov` (ProRes 4444, alpha) and `shot.mp4` (H.264 yuv420p, CRF 16, BT.709, same
fps/duration as shot.json) next to `shot.json`. If `plate.mp4` is missing, the overlay goes over
neutral grey for preview. A plate that is short is held on its last frame.

Default mode renders through `recipes/_render/render_page.py` (`render(..., alpha=True)`).
`--fast` uses the same page contract but N headless Chromium instances, CDP
`captureScreenshot(optimizeForSpeed)`, and `prores_aw` 4444 segments joined with `-c copy`.

Standalone preview in a browser (serve the repo root, e.g. `python -m http.server` there):
`http://localhost:8000/recipes/hud_overlay/index.html?spec=/videos/<slug>/shots/<beat>/shot.json&play`

Shots outside the repo (for example on another Windows drive) work: the spec and label track are
copied to a temporary `_stage_*` folder inside the recipe, and the folder is removed afterwards.

## Inputs

* `shot.json`: `duration_sec`, `fps`, `width`, `height`, `overlays[]`, `style`
  (`accent` = arrows and pins, `hud` = rings and HUD callouts, `highlight` = caption key words,
  default `#FFD400`, `font` = first font for captions).
* `label_track.json`: path is `params.label_track` (default `label_track.json`), resolved relative
  to shot.json. Anchors whose `visible` is 0 fade out over about 5 frames and hold their last
  good position. If an anchor is missing from the track, the anchor's `screen: [u,v]` (or `uv`) in
  shot.json is used as a static screen point.

Points: wherever an `*_anchor` field is accepted you may give a point field instead:
`[u, v]` with values from 0 to 1 is a screen fraction; larger numbers are pixels.
Times `start`/`end` are in shot seconds. Every element animates in at `start` and out before
`end`.

## Safe zones (Instagram Reels 1080x1920)

`js/util.js: SAFE = { top: 220, bottom: 380, right: 140, left: 60 }`. Every text box (pills,
tags, counters, titles, measure values, captions) is clamped into x 60–940, y 220–1540.
Captions are centred on x = 540 and are at most 800 px wide (140–940). Graphics (beams, rings,
lines) may cross these zones.

## Overlay types

All types accept the optional `color` field unless noted otherwise. Optional fields are beyond SPEC.md.

### callout
Pill label on an elbow leader pinned to an anchor. The pill draws on after the dot and line.
| field | default | |
|---|---|---|
| `anchor` / `at` | — | tracked point / static point |
| `text`, `sub` | — | label; optional second smaller line |
| `variant` | `glass` | `glass` (dark translucent, white text), `light` (white pill, dark text; for bright plates), `hud` (outlined glow in `style.hud`) |
| `marker` | `dot` | `dot` (pulsing ring), `pin` (map pin in `style.accent`, drops in), `none` |
| `side` | `auto` | `left`/`right`; auto flips left when the pill won't fit |
| `offset` | `[±125,-125]` | px from anchor to the leader end |
| `line_color`, `line_width`, `font_size`, `start_radius` | | |
```json
{"type":"callout","anchor":"somnath","text":"SOMNATH TEMPLE","variant":"light","start":0.4,"end":5.5}
```

### arrow
Glowing beam that draws from an anchor to a point or anchor, with a head, a moving sparkle and a 3D gold tag.
| field | default | |
|---|---|---|
| `from_anchor` / `from` | — | start |
| `to` / `to_anchor` | — | end |
| `text` | — | tag. It sits beside the tip for vertical beams and beyond the tip for horizontal ones |
| `text_style` | `gold` | `gold` or `plain` (beam colour + glow) |
| `text_pos` | `end` | `start` / `mid` / `end`; `text_offset` [dx,dy] |
| `curve` | 0 | bend as fraction of length (+ left of travel) |
| `width` | 6 | beam px; `head_size` 1; `gap` 16; `draw_duration`; `sparkle` true |
```json
{"type":"arrow","from_anchor":"somnath","to":[0.5,0.95],"text":"DUE SOUTH","start":2.0,"end":6.0}
```

### scan_ring
Holographic reticle: drawn-on ring, rotating tick ring, counter-rotating arcs, brackets,
pulses. The centre stays clear.
| field | default | |
|---|---|---|
| `anchor` / `at` | — | |
| `radius` | 110 | px; `scale` 1 |
| `text` | — | optional HUD pill on a leader. `text_angle` −40° |
```json
{"type":"scan_ring","anchor":"spire","radius":90,"start":1.0,"end":4.0}
```

### measure
Dimension line between two anchors with end ticks. The value counts up while the line draws.
| field | default | |
|---|---|---|
| `from_anchor`/`from`, `to_anchor`/`to` | — | line draws from → to |
| `text` | — | e.g. `"15 m"`, `"~182 m"`. The number counts up and the unit is drawn smaller. `count:false` turns counting off |
| `offset` | `[0,0]` | moves the line off the subject. Dashed extension lines are drawn back to the anchors |
| `label_at` | `end` | `end` / `mid`; `label_side` auto/left/right |
| `tick` 13, `line_width` 2, `locale` | | |
```json
{"type":"measure","from_anchor":"base","to_anchor":"spire","text":"15 m","offset":[-90,0],"start":1.0,"end":5.0}
```

### counter
Big odometer number. Each digit column rolls, leading zeros stay hidden and the width is fixed.
| field | default | |
|---|---|---|
| `from`, `to` | 0 | |
| `prefix`, `suffix`, `label` | | label = small caps line under a hairline rule |
| `anchor` + `offset` | `[0,-170]` | follows the anchor, or without an anchor uses `position`: `upper` / `center` / `lower` (or `at`) |
| `decimals`, `locale` | auto, `en-US` | `en-IN` → 1,20,008 |
| `roll_duration` | ≤2.2 s | `size` 132 px; `color` (`gold` = gold gradient) |
```json
{"type":"counter","anchor":"gate","from":0,"to":12008,"suffix":" stones","start":0.5,"end":3.0}
```

### title
Bold 3D gold words with a gradient face, an extruded back layer and one shine sweep. Words pop in one at a time.
Devanagari and Gujarati are split only at spaces, so conjuncts stay intact.
| field | default | |
|---|---|---|
| `text` | — | `\n` for line breaks |
| `sub` | — | small tracked subtitle |
| `position` | `upper` | `upper` / `center` / `lower`, or `anchor`+`offset` / `at` |
| `size` | 132 | px, auto-shrinks to the safe width; `uppercase` true; `shine` true |
```json
{"type":"title","text":"रहस्य","sub":"THE SECRET OF SOMNATH","start":0.0,"end":2.5}
```

### caption
Short-phrase or word-by-word captions with highlighted key words (learnwithdev style).
| field | default | |
|---|---|---|
| `text` | — | `*word*` marks a highlight |
| `highlight` | [] | words to highlight (punctuation ignored) |
| `mode` | `phrase` | `phrase` (≤ `max_words` per chunk; punctuation ends a chunk), `word`, `karaoke` (full line, words light up) |
| `max_words` | 3 | |
| `words` | — | exact timings `[{"text","start","end"}]` (e.g. from voiceover_timing.json); otherwise time is split by word length |
| `position` | `lower` | `lower` (bottom edge 40 px above y 1540) / `upper` (40 px below y 220) / `center` |
| `size` | 58 | px; `box` false = small translucent backing if a plate is very busy |
```json
{"type":"caption","text":"આ છે સોમનાથ મંદિર","highlight":["સોમનાથ"],"max_words":2,"start":0.0,"end":3.0}
```

## Fonts

All fonts are bundled from npm, so rendering needs no network: Montserrat 700–900 (display, numbers),
Inter 500–700 (pills), Noto Sans Gujarati and Noto Sans Devanagari 500–800. Mixed-script
text falls back glyph by glyph. `__ready` waits for explicit `document.fonts.load` calls and for
`document.fonts.ready` before it measures layout.

## Files

`index.html` (page and SVG filters), `hud.css`, `js/main.js` (boot, the timeline and the renderer
contract), `js/track.js`, `js/util.js` (safe zones and helpers), and `js/el/*.js` (one file per
overlay type). Every element tweens a plain state object on one paused GSAP timeline.
`__renderFrame(i)` calls `tl.seek(i/fps)` and then places everything from the track for frame `i`,
so every frame is deterministic.
