---
name: ig-yt-rnd
description: >-
  Instagram Reels, YouTube Shorts, and YouTube 3D Blender Cycles production
  R&D workflow for yt-coding. Covers dense reference breakdown, real-world
  architectural research (for modeling reference only), storyboard & look-test
  STOP gates, Cycles PBR rendering, and Gujarati TTS caption delivery.
---

# Instagram & YouTube 3D R&D Workflow

> **Superseded** by `.agents/skills/auto-director/SKILL.md` (code-first auto-director). This file is kept for the 2026-12-26 video only; its Blender-only rule no longer applies to new videos.

Keep every video isolated in `videos/<YYYY-MM-DD_slug>/` via `scripts/new_video.ps1`.

## MAIN RULE
Web images and reference videos are **ONLY for research and analysis**. Never place web/Wikimedia photos into the video, trace their pixels, or project them as backgrounds/textures. Build every scene in **Blender** using only **Poly Haven CC0** HDRIs/textures/basic props and procedural/OpenStreetMap geometry.

## Steps
1. **ANALYZE**: Break the reference (`analyze_reference.py` + `study_reference.py`) into camera, lens, lighting, colour, pacing, and sound.
2. **RESEARCH**: Inspect several real views per site/object (`assets/real/` kept for study only—never used in renders) to document shape, proportions, stone/marble materials, surroundings, and time of day in `sources.md`.
3. **PLAN (STOP)**: Write script, storyboard, camera paths, and per-shot Blender modeling list in `plan.md`. Wait for approval.
4. **LOOK TEST (STOP)**: Model the hardest shot first, render 1 Cycles still, compare against research notes, wait for realism approval.
5. **BUILD**: Scale & detail, PBR wear/imperfections, Poly Haven HDRI + physical light, DOF, motion blur, atmosphere, Cycles render (+ OpenStreetMap geometry if useful).
6. **AUDIO**: `ai4bharat/indic-parler-tts` (1 test line first, friendly Gujarati delivery) + SFX + ducked music + HyperFrames Gujarati captions.
7. **PREVIEW**: Low-res preview -> max 3 fix rounds -> announce estimated final render time -> final Cycles render.
8. **DELIVER**: Final MP4, `.blend`/scripts, sources, Poly Haven licences, and honest imperfections list.
