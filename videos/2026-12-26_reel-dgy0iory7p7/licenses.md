# Asset Licenses & Build Origin — ગુજરાતના ૬ દિવ્ય શક્તિધામ

Every visual frame rendered in the final video is **built from scratch in Blender 5.3.1 (Cycles GPU)** or coded as crisp typography/captions in **HyperFrames**. **Zero** reference video frames, **zero** Wikimedia/web photographs, **zero** AI-generated images/videos, and **zero** paid assets appear in the final MP4.

| Asset / Source Category | Specific Items Used | License / Terms | Role in Final Film |
| :--- | :--- | :--- | :--- |
| **Procedural 3D Geometry & Shaders (`shots/blender/*.py`)** | Custom Maru-Gurjara / Sompura / Nagara temple architectures, `Shakti Dwar` carved arch, *Shree Viso Yantra* golden sanctum relief, basalt cliff terrain, stepped *deepmalas*, animated ocean water & wind-driven *dhwaja* cloth flags | Original Code (`bpy` / `bmesh`) | Hero visuals for every single shot (`01`–`08`) rendered via Blender **Cycles CUDA** |
| **Poly Haven HDRIs & PBR Textures (`assets/polyhaven/`)** | `camdeboo_road`, `kloppenheim_06_puresky`, `the_sky_is_on_fire`, `spruit_sunrise`, `sandstone_blocks_05/08`, `sandstone_cracks`, `marble_01`, `floor_tiles_06`, `aerial_rocks_02`, `coast_sand_rocks_02`, `rock_pitted_mossy`, `cobblestone_floor_08` | **CC0 1.0 Universal (Public Domain)** via [Poly Haven](https://polyhaven.com) | Physical sky lighting, stone/marble surfaces, cliff terrain & courtyard floor displacement/wear |
| **Geographic Terrain Data (`assets/data/`)** | `india_states.geojson` (`geohacker/india`), `world-50m.json` (`world-atlas@2` Natural Earth), Overpass OpenStreetMap road orientations | Open Data / Public Domain / ISC / ODbL | Extruded 3D raised-relief Gujarat peninsula map & authentic road orientation |
| **Gujarati Narration (`audio/`)** | Synthesized locally via **`ai4bharat/indic-parler-tts`** (CUDA RTX 3060) | AI4Bharat Model License / Apache-2.0 (`parler-tts`) | Natural Gujarati storytelling narration |
| **Score & Sound Effects (`audio/`)** | Synthesized locally in Python + NumPy + FFmpeg | Original Code-Generated Audio | Dhol pulse, temple bell resonance, wind/ocean cliff bed, risers & soft beat-sync impacts |
| **Typography & Compositing (`shots/hf/`)** | `Noto Sans Gujarati` / `Noto Serif Gujarati` + HyperFrames + GSAP | **SIL Open Font License 1.1** | Readable Gujarati captions & minimalist safe-zone rank badges (`#6 -> #1`) |

*(Note: Wikimedia Commons images stored in `assets/real/` are strictly non-rendered visual reference studies per MAIN RULE and were not placed or projected anywhere in Blender or HyperFrames.)*
