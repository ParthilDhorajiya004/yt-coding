# yt-coding Workspace Rules (Code-First Auto-Director)

All videos live in isolated folders `videos/<YYYY-MM-DD_slug>/` (create with
`python -m director new --slug ...`). Default workflow: **`.agents/skills/auto-director/SKILL.md`**.

## MAIN RULE
- **Motion, camera, text, captions and editing are always code**: Three.js (`recipes/map_shot`,
  `recipes/diorama_shot`), Blender Python (`recipes/blender_hero`), HTML/GSAP overlays
  (`recipes/hud_overlay`), FFmpeg (`director assemble`).
- **AI is allowed only as a raw still image** for diorama beats: generated locally (e.g. FreeVideo
  → Images), vertical 9:16, **no text/letters/logos inside it**. AI video generation is not used
  for final shots (it morphs geometry and text). No paid APIs.
- Reference videos and web images are **research only**: never put reference footage, frames,
  logos, music or scripts into the video.
- Allowed ready materials: Poly Haven CC0 HDRIs/textures/props (`scripts/fetch_polyhaven.py`),
  OpenStreetMap / GeoJSON data, bundled open fonts.

## Decisions are made by code, with reasons
- `python -m director decide` picks archetype, recipe, camera, overlays and durations per beat and
  writes the reason for each into `plan/blueprint.json`. Do not hand-pick unless the user asks;
  change the brief and re-run instead.
- The viral pre-check (`director/data/viral_rules.json`, measured from 12 reference reels) must
  pass before rendering; `director qa` must pass before delivery.
- Picture length always equals voice length (`director retime` before render, enforced by
  `director assemble`).

## STOP gates (only two)
1. After `decide`: show the blueprint summary + script + sources; wait for approval
   (skip if the user said "autopilot").
2. Before a final render that will take longer than ~30 minutes: state the estimate.

## Tools policy
Run `python -m director check-env`. Install new components only after user approval, and say
what each one is for.
