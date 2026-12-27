"""Shot 07 — #1 Ambaji (Arasur, Banaskantha) Animated Cycles Hero Scene.

Uses the Step 4 approved looktest_ambaji.py architecture & PBR materials, animated as a dramatic
two-stage dolly: opens looking through carved Shakti Dwar arch at the 103-ft beaten 24K Suvarna Shikhar,
then glides cleanly forward across glossy Chachar Chowk marble directly toward the glowing Shree Viso Yantra sanctum!
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import bpy
import mathutils

SCRIPT_DIR = Path(__file__).resolve().parent
PROJ_DIR = SCRIPT_DIR.parent.parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import pbr_kit as pk
import looktest_ambaji as lt


def build_scene(width: int, height: int, samples: int, fps: int, out_dir: Path, seconds: float = 7.0) -> None:
    ph_base = PROJ_DIR / "assets" / "polyhaven"
    scene = pk.reset_cycles_scene(
        PROJ_DIR,
        hdr_name="kloppenheim_06_puresky",
        hdr_strength=0.38,
        hdr_rot_z_deg=185.0,
        width=width,
        height=height,
        samples=samples,
        fps=fps,
    )
    scene.view_settings.exposure = 0.22
    scene.render.use_motion_blur = True
    scene.render.motion_blur_shutter = 0.35
    scene.render.use_persistent_data = True

    pink_sandstone = pk.make_polyhaven_pbr(
        "ShaktiDwar_Sandstone", ph_base / "sandstone_cracks", scale=0.38, tint=(0.82, 0.44, 0.33), tint_mix=0.58, ao_dirt=0.62, rough_bias=0.05, bump_strength=0.34
    )
    plaza_sandstone = pk.make_polyhaven_pbr(
        "Arcade_Sandstone", ph_base / "sandstone_blocks_08", scale=0.35, tint=(0.88, 0.66, 0.54), tint_mix=0.45, ao_dirt=0.52, bump_strength=0.28
    )
    ambaji_marble = pk.make_polyhaven_pbr(
        "Ambaji_Marble", ph_base / "marble_01", scale=0.42, tint=(0.98, 0.96, 0.94), tint_mix=0.35, ao_dirt=0.45, rough_bias=-0.12, bump_strength=0.10
    )
    plaza_tiles = pk.make_polyhaven_pbr(
        "Chachar_Tiles", ph_base / "floor_tiles_02", scale=0.55, tint=(0.94, 0.92, 0.88), tint_mix=0.35, ao_dirt=0.34, rough_bias=-0.16, bump_strength=0.16
    )
    gold_mat = pk.make_beaten_gold_mat("Ambaji_SuvarnaGold")
    brass_mat = pk.make_beaten_gold_mat("Dwar_BrassBells")
    dark_sanctum_mat = pk.make_polyhaven_pbr(
        "Garbhagriha_Interior", ph_base / "sandstone_blocks_08", scale=0.6, tint=(0.06, 0.03, 0.02), tint_mix=0.92, ao_dirt=0.75, rough_bias=0.2
    )
    flag_mat = pk.make_silk_flag_mat("Sindoor_Dhwaja", (0.62, 0.02, 0.04))
    glow_mat = pk.make_emissive_mat("Aarti_FlameGlow", (1.0, 0.60, 0.16), strength=9.0)
    carpet_mat = pk.make_polyhaven_pbr(
        "Prayer_Carpet", ph_base / "sandstone_cracks", scale=1.2, tint=(0.55, 0.04, 0.07), tint_mix=0.88, ao_dirt=0.25, rough_bias=0.35, bump_strength=0.12
    )
    hill_mat = pk.make_polyhaven_pbr(
        "Aravalli_Ridge", ph_base / "sandstone_blocks_08", scale=0.08, tint=(0.14, 0.18, 0.16), tint_mix=0.80, ao_dirt=0.45
    )

    lt.build_chachar_chowk_plaza(plaza_tiles, ambaji_marble, plaza_sandstone, carpet_mat, glow_mat)
    lt.build_shakti_dwar_foreground_arch(pink_sandstone, brass_mat)
    lt.build_ambaji_temple(ambaji_marble, gold_mat, dark_sanctum_mat, flag_mat, glow_mat)
    lt.build_smooth_background_hills(hill_mat, scene)

    sun_d = bpy.data.lights.new("GoldenHourSun", type="SUN")
    sun_d.energy = 3.8
    sun_d.color = (1.0, 0.72, 0.36)
    sun_d.angle = math.radians(2.5)
    sun_o = bpy.data.objects.new("GoldenHourSun", sun_d)
    sun_o.rotation_euler = (math.radians(72.0), math.radians(6.0), math.radians(-58.0))
    scene.collection.objects.link(sun_o)

    for lx, ly, lz, ener in ((-8.5, 29.0, 5.5, 16000.0), (8.5, 30.0, 7.0, 11000.0)):
        sp_d = bpy.data.lights.new(f"ShikharFlood_{lx}", type="SPOT")
        sp_d.energy = ener
        sp_d.color = (1.0, 0.68, 0.24)
        sp_d.spot_size = math.radians(58.0)
        sp_d.spot_blend = 0.60
        sp_o = bpy.data.objects.new(f"ShikharFlood_{lx}", sp_d)
        sp_o.location = (lx, ly, lz)
        direction = mathutils.Vector((0.0, 43.1, 20.5)) - sp_o.location
        sp_o.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
        scene.collection.objects.link(sp_o)

    dwar_fill_d = bpy.data.lights.new("DwarRimFill", type="AREA")
    dwar_fill_d.energy = 240.0
    dwar_fill_d.color = (0.95, 0.72, 0.50)
    dwar_fill_d.size = 6.0
    dwar_fill_o = bpy.data.objects.new("DwarRimFill", dwar_fill_d)
    dwar_fill_o.location = (-3.0, -2.0, 4.5)
    dwar_dir = mathutils.Vector((0.0, 2.4, 8.0)) - dwar_fill_o.location
    dwar_fill_o.rotation_euler = dwar_dir.to_track_quat("-Z", "Y").to_euler()
    scene.collection.objects.link(dwar_fill_o)

    tgt = bpy.data.objects.new("Ambaji_FocusTarget", None)
    scene.collection.objects.link(tgt)
    cam_d = bpy.data.cameras.new("AmbajiHeroCam")
    cam_d.clip_end = 400.0
    cam_d.dof.use_dof = True
    cam_d.dof.focus_object = tgt
    cam_d.dof.aperture_fstop = 4.0
    cam_o = bpy.data.objects.new("AmbajiHeroCam", cam_d)
    trk = cam_o.constraints.new(type="TRACK_TO")
    trk.target = tgt
    trk.track_axis = "TRACK_NEGATIVE_Z"
    trk.up_axis = "UP_Y"
    scene.camera = cam_o
    scene.collection.objects.link(cam_o)

    total_frames = int(round(seconds * fps))
    scene.frame_start = 1
    scene.frame_end = total_frames

    # Beat A (arch framing spire) -> Beat B (glides through Shakti Dwar toward golden Shree Viso Yantra!)
    mid_fr = int(total_frames * 0.48)
    keys = [
        (1,          (0.0, -4.6, 3.15), (0.0, 42.5, 16.2), 27.0),
        (mid_fr,     (0.0,  6.5, 3.35), (0.0, 41.0, 11.8), 32.0),
        (total_frames, (0.0, 20.5, 3.65), (0.0, 38.2,  3.75), 42.0),
    ]
    for fr, cloc, tloc, lens in keys:
        cam_o.location = cloc
        cam_o.keyframe_insert(data_path="location", frame=fr)
        tgt.location = tloc
        tgt.keyframe_insert(data_path="location", frame=fr)
        cam_d.lens = lens
        cam_d.keyframe_insert(data_path="lens", frame=fr)

    for action in bpy.data.actions:
        if hasattr(action, "fcurves"):
            for fc in action.fcurves:
                for kp in fc.keyframe_points:
                    kp.interpolation = "BEZIER"

    pk.finalize_shot(scene, out_dir, total_frames, "AMBAJI")
