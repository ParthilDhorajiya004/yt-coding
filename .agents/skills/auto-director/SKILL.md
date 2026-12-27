---
name: auto-director
description: >-
  End-to-end, code-first reel production for yt-coding. Give it a reference reel
  (Instagram/YouTube URL or file) and/or a topic; it researches, measures the
  reference, auto-selects the best-performing production style, plans every beat
  with reasons, renders with code (Three.js map, 2.5D diorama, Blender), adds
  tracked labels/captions, assembles voice-led and QA-checks against measured
  viral rules. Use for any new Instagram Reel / YouTube Short.
---

# Auto-Director

Everything below runs from the repo root. Commands are identical on Windows (PowerShell)
and Linux/macOS. One video = one folder `videos/<YYYY-MM-DD_slug>/`.

**Picture rule:** all motion, camera, text and editing are CODE. The only AI step is an
optional still image per diorama beat (no text in it), made locally (e.g. FreeVideo → Images).
Never put reference footage, logos, music or scripts into the video.

## 0. Environment (first run only)
`python -m director check-env` → shows what is missing and what each gap blocks. Ask the user
before installing anything. Minimum for a full reel: Python 3.10+, FFmpeg, Node 20+
(`cd recipes && npm install`), Playwright Chromium, Blender 4.2+ (only for blender_hero beats),
torch + transformers (only for diorama depth).

## 1. Measure the reference (if given)
```
python -m director new --slug <topic-slug> --reference <URL or file> --topic "<topic>"
```
This downloads (yt-dlp), measures pacing/cuts/colour/motion/loudness/hook window, writes
`reference/analysis.json` + `reference/contact_sheet.jpg`, and ranks the 5 archetypes in
`research/style_report.json` (numeric classifier: 60 % leave-one-out on 12 reels, so it is a
first guess, not the answer).

**Visual confirmation (mandatory):** open `reference/contact_sheet.jpg`, compare with the
`visual_checklist` in style_report.json and `director/data/archetypes.json`, then:
`python -m director confirm --video <dir> --archetype <key>`.
Archetypes: `map_infographic`, `clay_diorama`, `realistic_diorama`, `stylized_3d_story`,
`engineering_cutaway`. No reference? Skip; decide picks from the beat mix.

## 2. Topic R&D → research/brief.json (agent work)
Start from `schemas/brief.example.json`. Research the topic on the web and record every fact
with a source URL in `sources`. Build the story with the structure that the measured top
reels share:

1. **hook** (≤ 3 s of speech): a why/how/mystery question + the most surprising number.
2. **location** (map) → **reveal** (the subject) →
3. 3–6 **fact** beats, one number or one visual idea each (fact_number / detail /
   engineering / comparison / history_event / crowd),
4. a **mystery/twist** beat, then the answer,
5. **cta**: one-word-answer comment question.

Target 45–75 s of narration (hard limits 40–110 s, see viral_rules.json). Write narration
in the user's language (Gujarati default), short spoken sentences. Fill `on_screen` with ≤ 3
words, `number` wherever a number exists, `place` for map beats (lon/lat in `places`),
`direction` for arrows, `subject_description` for every subject beat (used for the still).

## 3. Decide (automatic)
`python -m director decide --video <dir>` writes `plan/blueprint.json` (archetype, per-beat
recipe/camera/overlays/duration, each with a `why`), `shots/<beat>/shot.json`,
`audio/script_lines.json`, `plan/asset_requests.md`, and a `viral_precheck` score.
**Loop until the pre-check is 7/7**: apply each listed fix to brief.json and re-run decide.
Then show the user the blueprint summary + script (the single approval STOP; skip it if the
user said autopilot).

## 4. Assets (the only AI step)
For every entry in `plan/asset_requests.md` generate the still (9:16, prompt given, no text)
and save it to the listed path. With FreeVideo running, its HTTP agent API can be used
(`kind: image`, payload in asset_requests.json). Then look at each still and move the
`uv` anchors in its shot.json onto the real subject (anchors marked `"review": true`).

## 5. Voice → retime
`python scripts/generate_gujarati_voice.py --script-json <dir>/audio/script_lines.json --out-dir <dir>/audio`
then `python -m director retime --video <dir>`: every shot now lasts exactly as long as
its voice line (fixes the old 42 s video / 57 s voice bug).

## 6. Build (renders every beat with code)
`python -m director build --video <dir> --preview` first (half resolution, fast), check
`shots/*/shot.mp4`, fix, then `python -m director build --video <dir>` for final.
Recipes (see each README): `map_shot` (Three.js GeoJSON), `diorama_shot` (depth + Three.js
2.5D camera), `blender_hero` (Blender: clay look, mannequin crowds, cutaways), then
`hud_overlay` (labels that follow tracked 3D points, arrows, scan rings, measure lines,
counters, captions) composited on top.

## 7. Assemble + QA
```
python -m director assemble --video <dir> [--music <bed.wav>] [--whoosh <whoosh.wav>]
python -m director qa --video <dir>
```
QA re-measures the final reel with the same analyzer used on the references (hook motion,
first change, duration, -14 LUFS, shot lengths, voice sync). Fix failures (max 3 rounds),
then open `output/qa/contact_sheet.jpg` and check: text never covers the subject, labels
sit on their points, no depth tearing.

## 8. Deliver
`output/final.mp4`, the blueprint (with reasons), sources, asset prompts, and an honest list
of weak shots. Optionally add the finished reel to the library:
`python -m director library add --analysis <dir>/output/qa/analysis.json --label <archetype>`.
