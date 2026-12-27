"""Shot 06 — #2 Pavagadh (Kalika Mata, Panchmahal) Cycles PBR Blender Scene.

Verified proportions & real visual appearance (sources.md / pavagadh_01.jpg, pavagadh_02.jpg):
- Towering jagged dark volcanic basalt cliff spur (aerial_rocks_02) rising out of morning mist
- Steep zigzag stone climbing stairways (cobblestone_floor_08) ascending to narrow cliffside terrace
- Reconstructed pale Nagara sandstone & marble Kalika Mata temple (pavagadh_01) with scalloped mandapa roof,
  golden Kalash finial, and proud fluttering crimson Dhwaja hoisted after ~500 years
- Crisp morning sunrise HDRI (spruit_sunrise_2k.hdr) + mist depth pass + 28mm dramatic low-angle ascent.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import bpy

SCRIPT_DIR = Path(__file__).resolve().parent
PROJ_DIR = SCRIPT_DIR.parent.parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import pbr_kit as pk


def _box(name: str, loc: tuple[float, float, float], dims: tuple[float, float, float], mat: bpy.types.Material, bev: float = 0.04, rot_z_deg: float = 0.0) -> bpy.types.Object:
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=loc, rotation=(0.0, 0.0, math.radians(rot_z_deg)))
    o = bpy.context.active_object
    o.name = name
    o.scale = dims
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    if bev > 0:
        b = o.modifiers.new("Bevel", "BEVEL")
        b.width = bev
        b.segments = 2
    pk.assign_mat(o, mat)
    return o


def build_scene(width: int, height: int, samples: int, fps: int, out_dir: Path, seconds: float = 6.5) -> None:
    ph_base = PROJ_DIR / "assets" / "polyhaven"
    scene = pk.reset_cycles_scene(
        PROJ_DIR,
        hdr_name="physical",
        width=width,
        height=height,
        samples=samples,
        fps=fps,
    )
    pk.set_physical_sky(
        scene,
        sun_elevation_deg=8.0,
        sun_rotation_deg=-52.0,
        strength=0.40,
        air_density=1.2,
        aerosol_density=1.7,
        ozone_density=1.4,
        cloud_strength=0.22,
        cloud_tint=(1.0, 0.86, 0.70),
    )
    scene.view_settings.exposure = 0.18
    scene.render.use_motion_blur = True
    scene.render.motion_blur_shutter = 0.35
    scene.render.use_persistent_data = True

    basalt_cliff = pk.make_polyhaven_pbr(
        "Pavagadh_BasaltCliff",
        ph_base / "aerial_rocks_02",
        scale=0.10,
        tint=(0.24, 0.22, 0.20),
        tint_mix=0.65,
        ao_dirt=0.70,
        rough_bias=0.15,
        bump_strength=0.52,
    )
    step_stone = pk.make_polyhaven_pbr(
        "Pavagadh_Steps",
        ph_base / "cobblestone_floor_08",
        scale=0.45,
        tint=(0.82, 0.78, 0.72),
        tint_mix=0.35,
        ao_dirt=0.50,
    )
    temple_stone = pk.make_polyhaven_pbr(
        "Pavagadh_PaleStone",
        ph_base / "sandstone_blocks_08",
        scale=0.42,
        tint=(0.95, 0.88, 0.82),
        tint_mix=0.45,
        ao_dirt=0.52,
        bump_strength=0.28,
    )
    marble_accent = pk.make_polyhaven_pbr(
        "Pavagadh_WhiteMarble",
        ph_base / "marble_01",
        scale=0.45,
        tint=(0.98, 0.96, 0.94),
        tint_mix=0.30,
        ao_dirt=0.40,
    )
    gold_mat = pk.make_beaten_gold_mat("Pavagadh_GoldKalash")
    flag_mat = pk.make_silk_flag_mat("Pavagadh_HeroDhwaja", (0.80, 0.02, 0.04))
    canopy_mat = pk.make_silk_flag_mat("Pavagadh_CanopyRed", (0.58, 0.05, 0.06))

    # Misty valley lake / plateau floor far below mountain summit
    _box("Pavagadh_ValleyBase", (0.0, 30.0, -4.0), (200.0, 200.0, 2.0), basalt_cliff, 0.0)

    # Streak-free quad-grid jagged Pavagadh Volcanic Cliff Peak rising to broad z = 24m plateau
    hz = 24.0
    pk.build_mountain_terrain(
        "Pavagadh_VolcanicPeak",
        center_xy=(0.0, 32.5),
        span=(120.0, 120.0),
        plateau_r=0.40,
        rad_xy=(32.0, 26.0),
        base_z=-3.5,
        summit_h=27.2,
        crag_amp=5.2,
        mat=basalt_cliff,
        subdiv=76,
        seed=7.0,
    )

    # Secondary neighboring basalt cliff buttresses flanking valley drop
    for bx, by, rad, bh in ((-36.0, 58.0, 28.0, 20.0), (38.0, 62.0, 30.0, 21.0)):
        bpy.ops.mesh.primitive_cone_add(vertices=32, radius1=rad, radius2=rad * 0.3, depth=bh, location=(bx, by, bh * 0.3))
        b_obj = bpy.context.active_object
        pk.shade_smooth(b_obj)
        pk.assign_mat(b_obj, basalt_cliff)

    # Cliffside Defensive Fortification Retaining Wall embedded deeply into cliff + Summit Terrace Courtyard
    ty = 32.0
    _box("Pavagadh_SummitRetainingWall", (0.0, ty - 3.5, hz - 4.4), (18.0, 19.0, 9.6), temple_stone, 0.05)
    _box("Pavagadh_ParapetFrontL", (-5.5, ty - 12.6, hz + 0.9), (6.5, 0.7, 1.2), temple_stone, 0.03)
    _box("Pavagadh_ParapetFrontR", (5.5, ty - 12.6, hz + 0.9), (6.5, 0.7, 1.2), temple_stone, 0.03)

    # Dramatic Steep Winding Stairway seated flush along exact Pavagadh volcanic slope (NO buried steps!)
    pav_args = ((0.0, 32.5), 0.40, (32.0, 26.0), -3.5, 27.2, 5.2, 7.0)
    for st in range(38):
        t = st / 37.0
        sx = 2.8 * math.sin(t * 3.8)
        sy = -2.0 + t * 21.5
        sz = max(2.0, pk.eval_mountain_z(sx, sy, *pav_args)) + 0.15
        _box(f"Pavagadh_Step_{st}", (sx, sy, sz), (3.4, 0.85, 1.15), step_stone, 0.02)
        _box(f"Pavagadh_StepRailL_{st}", (sx - 1.75, sy, sz + 0.72), (0.28, 0.85, 0.50), temple_stone, 0.02)
        _box(f"Pavagadh_StepRailR_{st}", (sx + 1.75, sy, sz + 0.72), (0.28, 0.85, 0.50), temple_stone, 0.02)
        if st % 10 == 5 and st < 32:
            _box(f"Pavagadh_Canopy_{st}", (sx, sy, sz + 2.45), (3.6, 1.8, 0.12), canopy_mat, 0.02)
            for cx, cy in ((sx - 1.62, sy - 0.70), (sx + 1.62, sy - 0.70), (sx - 1.62, sy + 0.70), (sx + 1.62, sy + 0.70)):
                _box(f"Pavagadh_Post_{st}_{cx}_{cy}", (cx, cy, sz + 1.38), (0.10, 0.10, 2.15), basalt_cliff, 0.01)

    # Summit Temple: Open Carved Mandapa + Reconstructed Tall Pale Stone Kalika Mata Shikhara (pavagadh_01)
    my = ty - 3.8
    _box("Pavagadh_MandapaRoof", (0.0, my, hz + 5.6), (9.8, 8.2, 0.55), temple_stone, 0.04)
    for px in (-3.8, -1.3, 1.3, 3.8):
        for py in (my - 3.2, my + 2.2):
            pk.add_temple_pillar(f"Pavagadh_Col_{px}_{py}", px, py, hz + 0.4, 5.0, 0.26, marble_accent)

    # Stepped ornamental Mandapa roof dome
    for tier in range(7):
        w = 8.4 * (1.0 - tier * 0.11)
        _box(f"Pavagadh_MandapTier_{tier}", (0.0, my, hz + 6.1 + tier * 0.45), (w, w * 0.88, 0.48), temple_stone, 0.03)
    pk.add_kalash_spire_top("Pavagadh_MandapFinial", (0.0, my), hz + 9.2, scale=0.30, gold_mat=gold_mat, flag_mat=flag_mat)

    # Hero 2022 Reconstructed Sanctum & Tall Nagara Shikhara crowned by historic crimson Dhwaja!
    sy = ty + 3.2
    pk.build_pancharatha_shikhara(
        "Pavagadh_Mandovar", (0.0, sy, hz + 0.4), base_half=4.6, height=6.4, levels=10, mat=marble_accent, taper_power=1.0, top_ratio=0.95, urushringa_layers=0
    )
    pk.build_pancharatha_shikhara(
        "Pavagadh_MainShikhara", (0.0, sy, hz + 6.8), base_half=4.4, height=13.8, levels=30, mat=temple_stone, taper_power=1.52, top_ratio=0.23, urushringa_layers=3
    )
    pk.add_kalash_spire_top("Pavagadh_HistoricDhwaja", (0.0, sy), hz + 20.6, scale=0.95, gold_mat=gold_mat, flag_mat=flag_mat)

    # Atmospheric valley mist depth pass wired cleanly to Blender 5.3 Compositor
    pk.add_mist_compositor(scene, start=24.0, depth=130.0, mist_color=(0.78, 0.80, 0.88, 1.0), strength=0.48)

    sun_d = bpy.data.lights.new("PavagadhSunriseSun", type="SUN")
    sun_d.energy = 5.4
    sun_d.color = (1.0, 0.84, 0.58)
    sun_d.angle = math.radians(2.2)
    sun_o = bpy.data.objects.new("PavagadhSunriseSun", sun_d)
    sun_o.rotation_euler = (math.radians(56.0), math.radians(-12.0), math.radians(-48.0))
    scene.collection.objects.link(sun_o)

    tgt = bpy.data.objects.new("Pavagadh_Target", None)
    scene.collection.objects.link(tgt)
    cam_d = bpy.data.cameras.new("PavagadhHeroCam")
    cam_d.lens = 22.0
    cam_d.clip_end = 500.0
    cam_d.dof.use_dof = True
    cam_d.dof.focus_object = tgt
    cam_d.dof.aperture_fstop = 5.0
    cam_o = bpy.data.objects.new("PavagadhHeroCam", cam_d)
    trk = cam_o.constraints.new(type="TRACK_TO")
    trk.target = tgt
    trk.track_axis = "TRACK_NEGATIVE_Z"
    trk.up_axis = "UP_Y"
    scene.camera = cam_o
    scene.collection.objects.link(cam_o)

    total_frames = int(round(seconds * fps))
    scene.frame_start = 1
    scene.frame_end = total_frames
    # Vertigo upward cliff ascent climbing steps & volcanic crags up to the 2022 Kalash & fluttering Dhwaja!
    cam_o.location = (13.5, -9.0, 13.5)
    cam_o.keyframe_insert(data_path="location", frame=1)
    tgt.location = (0.0, ty - 4.0, hz - 2.0)
    tgt.keyframe_insert(data_path="location", frame=1)

    cam_o.location = (-7.0, 6.5, hz + 6.5)
    cam_o.keyframe_insert(data_path="location", frame=total_frames)
    tgt.location = (0.0, sy, hz + 13.5)
    tgt.keyframe_insert(data_path="location", frame=total_frames)

    for action in bpy.data.actions:
        if hasattr(action, "fcurves"):
            for fc in action.fcurves:
                for kp in fc.keyframe_points:
                    kp.interpolation = "BEZIER"

    pk.finalize_shot(scene, out_dir, total_frames, "PAVAGADH")
