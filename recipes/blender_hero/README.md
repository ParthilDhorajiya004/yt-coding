# blender_hero

Procedural 3D hero shot rendered in Blender: a parametric Nagara-style temple blockout on a
snowy (or rain-soaked) set, with a crowd of faceless walking mannequins, a camera move with
easing, depth of field and motion blur. It does what the 2.5D recipes can't: a real
parallax orbit with people walking through the scene.

Contract (see `schemas/SPEC.md`): reads `shot.json`, writes `plate.mp4` (picture only) and
`label_track.json` (every `xyz` anchor projected per frame). It also writes
`scene_info.json` with the world position of every temple landmark, so the director can
place anchors without guessing.

## Run

Linux / macOS:

```bash
blender --background --python recipes/blender_hero/build.py -- \
  --spec videos/<slug>/shots/b03/shot.json --out videos/<slug>/shots/b03 --preview
```

Windows (PowerShell), from the repo root:

```powershell
& "C:\Program Files\Blender Foundation\Blender 5.3\blender.exe" --background `
  --python recipes\blender_hero\build.py -- `
  --spec videos\<slug>\shots\b03\shot.json --out videos\<slug>\shots\b03 --preview

# final quality: drop --preview
& "C:\Program Files\Blender Foundation\Blender 5.3\blender.exe" --background `
  --python recipes\blender_hero\build.py -- `
  --spec videos\<slug>\shots\b03\shot.json --out videos\<slug>\shots\b03
```

ffmpeg is looked up on `PATH`, else the `FFMPEG` environment variable
(`$env:FFMPEG = "C:\tools\ffmpeg\bin\ffmpeg.exe"` in PowerShell). With no ffmpeg the PNG
frames are kept in `<out>/frames/` and the script warns.

| flag | meaning |
|---|---|
| `--preview` | half resolution (540x960), Cycles 16 spp + denoise. Prints an estimate of the final render time. |
| `--engine eevee` | use EEVEE instead of Cycles (needs a GPU/OpenGL context; fast drafts) |
| `--samples N` | override the sample count |
| `--frames 0,45,89` or `0-10` | render only these shot frames (look-dev). No plate.mp4 is encoded. |
| `--save-blend` | also save `<out>/scene.blend` to open and inspect in the Blender UI |
| `--no-render` | build the scene and write label_track.json + scene_info.json only (about 1 s) |

Output files: `plate.mp4`, `label_track.json`, `scene_info.json`, `frames/frame_0000.png`...
Frame `i` of the label track (and `frame_000i.png`) is Blender frame `i + 1`, time `i / fps`.
In `--preview` mode label_track.json uses the preview size (`width`/`height` say 540x960),
so it always matches the plate it came with.

## Coordinates and anchors

Blender world, metres, **Z up**; the temple sits at the origin with its door facing **-Y**
(towards the default camera). Anchors:

```json
"anchors": [
  {"id": "spire", "xyz": [0.0, 4.5, 22.32]},
  {"id": "gate",  "xyz": [0.0, -6.21, 3.41]},
  {"id": "top",   "landmark": "spire_top"}
]
```

`landmark` is a recipe extension: it resolves to a key in `scene_info.json -> landmarks`
(`spire_top`, `kalash`, `amalaka`, `flag`, `shikhara_mid`, `mandapa_top`, `gate`,
`mandapa_front`, `base`, `stair_base`, `temple_center`). Other recipes ignore it. Run with
`--no-render` once to read the landmark positions for your temple sizes. `visible` is 1 when
the point is inside the frame and in front of the camera (it does not test occlusion).

## params

Everything is optional; defaults are in `DEFAULT_PARAMS` at the top of `build.py`.

```json
"params": {
  "look": "clay_white",
  "subject": "blockout",
  "subject_image": null,
  "subject_image_mix": 1.0,
  "subject_image_frame": 0,
  "temple": {
    "plinth_w": 17, "plinth_d": 26, "plinth_h": 1.6, "plinth_steps": 3,
    "sanctum_w": 7.5, "sanctum_h": 5.5, "sanctum_y": 4.5,
    "shikhara_h": 12.5, "shikhara_top": 0.36, "bhumis": 8, "urushringa": true,
    "mandapa_w": 10, "mandapa_d": 8, "mandapa_h": 4.2, "mandapa_y": -4.0,
    "pillars": 6, "roof_tiers": 5, "kalash_h": 1.5, "flag": true, "flag_color": "#E8641E"
  },
  "crowd": {"count": 25, "seed": 11, "speed": 1.25, "color": null, "areas": null},
  "environment": {"mountains": true, "rocks": 45, "houses": 7, "courtyard": true,
                  "snowfall": 0, "rain": null},
  "camera": {"target": null, "distance": 43, "elevation_deg": 10, "azimuth_deg": -90,
             "lens": 35, "dof": 0.55, "motion_blur": 0.5},
  "samples": {"preview": 16, "final": 128}
}
```

- **look**
  - `clay_white`: overcast gradient sky, soft sun (9 deg disc), warm light-stone temple with
    procedural block masonry bump, subsurface snow, stone-paved courtyard, hazed snowy
    mountain range, matte blue mannequins, gold kalash, saffron flag, AgX Medium High
    Contrast, no bloom.
  - `dark_cutaway`: dark blue-grey world, cold low rim sun from behind, wet reflective
    ground, dark stone temple with glowing accent edge lines (colour = `style.accent`),
    falling rain (on by default).
- **subject**: `blockout` (the parametric temple) or `none` (environment and crowd only).
  The temple is plinth (stepped jagati + front stair) -> sanctum walls with pancha-ratha
  offsets, mouldings and niches -> curvilinear shikhara lofted through `bhumis` grooved
  tiers -> four attached urushringa sub-spires and four corner spirelets -> griva, ribbed
  amalaka, gold kalash, flag pole with a waving flag. In front: antarala, mandapa core with
  doorway (dark door + coloured jambs), pillared porch, stacked pyramidal roof with a bell
  and small kalash.
- **subject_image**: path (absolute, or relative to the shot.json) to a still, typically an
  AI render of the real temple from roughly the same angle. It is projected onto the
  blockout from the shot camera at `subject_image_frame` (UV Project modifier with a
  projector camera), mixed over the stone by `subject_image_mix`. Faces the projector can't
  see get stretched texture, so keep camera moves within roughly +-30 deg of the projection
  pose (orbit strength <= 0.6) when you use it.
- **crowd.areas**: list of spawn regions; `null` uses an approach path toward the stair, a
  band in front of the plinth, and two side lanes.
  - `{"type": "path", "from": [x, y], "to": [x, y], "width": 4, "weight": 1, "forward_ratio": 0.65, "standing_ratio": 0.12}`
    people walk along the path (`forward_ratio` of them from -> to).
  - `{"type": "area", "center": [x, y], "size": [w, d], "weight": 1}` random headings.
  Walkers whose path would cross the plinth are rejected. Each person is about 11 linked
  duplicate parts (7 shared meshes for the whole crowd); the walk cycle (leg/knee/arm
  swing, elbow, torso twist and sway, body bob, stride matched to speed) runs on Blender
  simple-expression drivers, so there are no caches, motion blur is correct, and it works
  with auto-run scripts disabled.
- **environment.snowfall / rain**: number of falling flakes/drops (Geometry Nodes, driven by
  scene time, deterministic). `rain: null` means 4000 for `dark_cutaway`, off otherwise.
- **camera**: orbit centre `target` (default about 36% of temple height), `distance`,
  `elevation_deg`, `azimuth_deg` (-90 = in front of the door). `dof` 0..1 is the
  tilt-shift strength (the f-stop is solved so blur at infinity is about 0.5% x dof of
  frame height; focus stays on the target). `motion_blur` is the shutter (0 = off).
- **shot.camera.move** (`strength` 0..1, `ease` = `inOutSine|linear|inOutQuad|inOutCubic|outCubic|inCubic|outSine`):

  | move | what happens at strength 1 |
  |---|---|
  | `orbit_left` / `orbit_right` | 70 deg arc centred on `azimuth_deg` (left = camera travels to its left) |
  | `push_in` / `pull_out` | distance shrinks / grows by 45% |
  | `crane_up` / `crane_down` | elevation sweeps 30 deg, target rises 2.5 m |
  | `pan_left` / `pan_right` | camera stays put, aim turns 24 deg |
  | `static` | locked off (people and flag still move) |

## GPU setup (Windows, RTX 3060 6 GB)

- The script enables the best Cycles backend it finds: **OptiX > CUDA > HIP > Metal > oneAPI**,
  else CPU. It prints the device it chose in the first `[blender_hero]` line, e.g.
  `device=OPTIX: NVIDIA GeForce RTX 3060`. If it says `CPU`, update the NVIDIA Studio/Game
  Ready driver (OptiX needs driver 535+ for Blender 4.x/5.x) and check
  *Edit > Preferences > System > Cycles Render Devices* once in the UI.
- Denoising: OptiX denoiser on OptiX, OpenImageDenoise otherwise (on the GPU where Blender
  supports it).
- VRAM: the scene is light (low-poly blockout, about 280 crowd objects sharing 7 meshes, one
  sun, no image textures unless `subject_image`), so it uses well under 1 GB of 6 GB.
- Persistent data is on, so frames after the first reuse the BVH.
- Leave the Blender UI closed while rendering in the background; a second Blender instance
  competes for VRAM.

## Expected times

Measured here (Linux, 16-core CPU, no GPU, Blender 5.3.1, 25 walkers, clay_white):

| mode | per frame | 3 s shot (90 frames) |
|---|---|---|
| `--preview` CPU (540x960, 16 spp, OIDN) | about 13 s steady | about 20 min |
| final CPU (1080x1920, 128 spp), estimated from the preview | up to about 7 min | hours; use the GPU |

The preview prints `ESTIMATE final ...` scaled linearly by pixels x samples on the same
device. That is an upper bound; adaptive sampling usually comes in lower.
**RTX 3060 numbers are unconfirmed** (no GPU on the test box). Typical Cycles OptiX speed-ups
over a desktop CPU are 5-10x, which puts a final frame at roughly 30-60 s and a 3 s shot at
45-90 min. Run one `--preview` on the 3060 and read its estimate line for a real figure.
To cut time, set `"samples": {"final": 64}` (OIDN cleans it up well at this look), lower
`camera.motion_blur`, or render `--engine eevee` drafts.

## Limitations

- The blockout is generic Nagara (north Indian) massing, not any specific temple. Use
  `subject_image` for a recognisable skin, or tune `temple` sizes.
- Mannequins are smooth capsules: no robes or faces (by design), no collision avoidance
  between walkers (spawns are spaced 1.1 m apart and paths are straight).
- `visible` in the label track does not test occlusion behind geometry.
- EEVEE needs a display/GPU context; on headless Linux use Cycles.
