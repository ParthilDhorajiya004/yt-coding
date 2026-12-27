# yt-coding Workspace Rules (3D Video Director)

All code-driven videos live in isolated folders under `D:\rudy youtube\yt coding\videos\<YYYY-MM-DD_slug>\` (`scripts/new_video.ps1`).

## MAIN RULE (Replaces Old Visual Rules)
- **Reference videos and web images are ONLY for research and analysis.** Never place them on screen, trace their pixels, or use them as textures/backgrounds in the final video. **Build every scene yourself in Blender.**
- Never use AI image/video generators, paid APIs, or paid services. Never copy reference footage, music, logo, script, or exact design.
- **Allowed ready materials**: CC0 PBR textures, HDRI lighting, and basic props from **Poly Haven** (`scripts/fetch_polyhaven.py`), plus OpenStreetMap / GeoJSON geographic geometry.

## 8-Step Workflow
1. **ANALYZE**: Break reference into shots: camera, lens, lighting, colour, pacing, sound (`analyze_reference.py` + `study_reference.py`).
2. **RESEARCH**: For each place/object, study several real views (strictly for visual reference). Record shape, proportions, materials, surroundings, time of day, and verified source URLs in `sources.md`.
3. **PLAN (STOP)**: Show script, storyboard, camera path, and what will be modeled in Blender per shot in `plan.md`. Wait for user approval.
4. **LOOK TEST (STOP)**: Model the hardest shot first, render one Cycles still, compare side-by-side against research notes, and wait for user approval of realism.
5. **BUILD**: Accurate scale & architectural detail, PBR materials + surface wear/imperfections, Poly Haven HDRI + physical lighting, DOF, motion blur, atmosphere, smooth camera moves. Render with **Cycles**. Use OpenStreetMap/GeoJSON data for real layouts if helpful.
6. **AUDIO**: Gujarati voice via local `ai4bharat/indic-parler-tts` (test **1 line** first; friendly, topic-matched delivery) + SFX + ducked music + readable Gujarati captions in **HyperFrames**.
7. **PREVIEW**: Low-resolution preview first; fix weak shots (max 3 rounds). State estimated render time before starting final Cycles render.
8. **DELIVER**: MP4, `.blend`/Blender Python & HyperFrames source files, research sources, Poly Haven licences, and what still looks unrealistic.

## TOOLS Policy
Check hardware/GPU/VRAM and installed skills/libraries/MCP servers (`Blender`, `blender-mcp`, `FFmpeg`, `HyperFrames`, TTS) with source and reason; install new components only after user approval.
