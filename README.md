# yt-coding â€” Code-Only Video Director Workspace

Folder-wise workspace for researching, scripting, coding, and rendering **Instagram Reels**, **YouTube Shorts**, and **YouTube** videos without AI image/video generators or paid APIs.

## Directory Layout

```text
yt-coding/
â”œâ”€â”€ AGENTS.md                        # Enforces folder isolation & code-only director rules
â”œâ”€â”€ .agents/skills/ig-yt-rnd/        # Instagram & YouTube topic/reference R&D skill
â”œâ”€â”€ _template/                       # Clean blueprint copied for every new video
â”œâ”€â”€ scripts/new_video.ps1            # Scaffolds videos/<YYYY-MM-DD_slug>/
â””â”€â”€ videos/                          # One isolated folder per video project
```

## Auto-Director (code-first, auto-decided reels) — new

Give a reference reel and/or a topic; the system measures, decides and renders with code.
Full workflow for the agent: `.agents/skills/auto-director/SKILL.md`. Contracts: `schemas/SPEC.md`.

```powershell
pip install -r requirements.txt; python -m playwright install chromium
cd recipes; npm install; cd ..
python -m director check-env
python -m director new --slug somnath-baan-stambh --reference "https://www.instagram.com/p/XXXX/" --topic "Somnath Baan Stambh"
#   agent: confirm archetype from the contact sheet, research, write research/brief.json
python -m director decide   --video videos/<date>_somnath-baan-stambh   # blueprint + shots + viral pre-check
#   make the stills listed in plan/asset_requests.md (only AI step), generate the voice
python -m director retime   --video videos/<date>_somnath-baan-stambh
python -m director build    --video videos/<date>_somnath-baan-stambh --preview
python -m director assemble --video videos/<date>_somnath-baan-stambh --music bed.wav
python -m director qa       --video videos/<date>_somnath-baan-stambh
```

| Piece | What it does |
|---|---|
| `director/analyze.py` | Measures a reel: cuts, shot lengths, colour, motion, hook window, loudness, contact sheet |
| `director/classify.py` | Ranks 5 production archetypes from measurements (calibrated on 12 reels; agent confirms visually) |
| `director/decide.py` | Brief → blueprint: recipe, camera, overlays, duration per beat, each with a reason; viral pre-check |
| `director/retime.py` | Fits every shot to the real voiceover |
| `director/build.py` | Renders each beat with its recipe, then composites tracked overlays |
| `director/assemble.py` | Voice-led concat, ducked music, whooshes, -14 LUFS, sync check |
| `director/qa.py` | Re-measures the final reel against `director/data/viral_rules.json` |
| `recipes/map_shot` | Three.js 3D GeoJSON maps (glow_dark / clay_white) |
| `recipes/diorama_shot` | AI still → depth → Three.js 2.5D camera with real parallax |
| `recipes/blender_hero` | Blender: clay/dark looks, blockout or projected subject, walking mannequin crowds |
| `recipes/hud_overlay` | Labels pinned to tracked points, arrows, scan rings, measure lines, counters, captions |

## Quick Start

1. Open `D:\rudy youtube\yt coding` as your active workspace in Antigravity.
2. Create an isolated folder for a new video (or ask the agent to create one):
   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File "./scripts/new_video.ps1" -Slug "my-topic" -Platform instagram -Topic "Your topic" -Reference "https://..."
   ```
3. Give the agent your reference video (file or link), topic, and target platform (`instagram`, `youtube-shorts`, or `youtube`).
4. On first run, the agent checks installed tools (`check_env.ps1`) and asks approval before installing anything missing.
5. After reference breakdown + R&D + 5 weaknesses + script/shot plan, the agent pauses for your approval before generating voiceover and shot code.
