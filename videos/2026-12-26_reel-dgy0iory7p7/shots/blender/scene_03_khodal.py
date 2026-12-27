"""Shot 03 — #5 Khodaldham (Kagvad, Rajkot) Cycles PBR Blender Scene.

Verified proportions & research (sources.md / khodaldham_01.jpg, 02.jpg):
- Mahameru Prasad Maru-Gurjara pink Bansi Paharpur sandstone (sandstone_blocks_08 tinted rose-pink)
- Dual jagati plinths (5.5m + 2.0m stepped terrace), grand wide central stair entrance
- Carved Sabha-Mandap colonnade + stepped bell domes + 159-ft (48.5m) cascading pancharatha shikhara
- Bright golden morning sunlight (autumn_field / spruit_sunrise), 24mm->35mm upward crane sweep.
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


def _box(name: str, loc: tuple[float, float, float], dims: tuple[float, float, float], mat: bpy.types.Material, bev: float = 0.05) -> bpy.types.Object:
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=loc)
    o = bpy.context.active_object
    o.name = name
    o.scale = dims
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    if bev > 0:
        b = o.modifiers.new("Bevel", "BEVEL")
        b.width = bev
        b.segments = 2
    pk.assign_mat(o, mat)
    return o


def build_scene(width: int, height: int, samples: int, fps: int, out_dir: Path, seconds: float = 6.2) -> None:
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
        sun_elevation_deg=15.0,
        sun_rotation_deg=44.0,
        strength=0.38,
        air_density=1.2,
        aerosol_density=1.5,
        ozone_density=1.4,
        cloud_strength=0.20,
        cloud_tint=(1.0, 0.90, 0.78),
    )
    scene.view_settings.exposure = 0.05
    scene.render.use_motion_blur = True
    scene.render.motion_blur_shutter = 0.35
    scene.render.use_persistent_data = True

    pink_sandstone = pk.make_polyhaven_pbr(
        "Khodal_BansiPinkSandstone",
        ph_base / "sandstone_blocks_08",
        scale=0.32,
        tint=(0.89, 0.56, 0.48),
        tint_mix=0.58,
        ao_dirt=0.60,
        rough_bias=0.05,
        bump_strength=0.34,
    )
    carved_sandstone = pk.make_polyhaven_pbr(
        "Khodal_CarvedTrim",
        ph_base / "sandstone_cracks",
        scale=0.45,
        tint=(0.86, 0.52, 0.44),
        tint_mix=0.54,
        ao_dirt=0.64,
        bump_strength=0.30,
    )
    plaza_stone = pk.make_polyhaven_pbr(
        "Khodal_PlazaStone",
        ph_base / "floor_tiles_02",
        scale=0.36,
        tint=(0.88, 0.68, 0.62),
        tint_mix=0.42,
        ao_dirt=0.35,
        rough_bias=0.08,
    )
    gold_mat = pk.make_beaten_gold_mat("Khodal_GoldKalash")
    flag_mat = pk.make_silk_flag_mat("Khodal_RedDhwaja", (0.76, 0.03, 0.05))

    # Grand sprawling festival plaza floor (khodaldham_02 rose-stone courtyard)
    _box("Khodal_FestivalGround", (0.0, 26.0, -0.3), (110.0, 120.0, 0.6), plaza_stone, 0.0)

    # Dual Tier Mahameru Jagati Plinth (5.5m base + 2.0m upper carved plinth) scaled crisply for grandeur
    ty = 40.0
    _box("Khodal_LowerJagati", (0.0, ty, 2.2), (44.0, 52.0, 4.4), carved_sandstone, 0.06)
    _box("Khodal_JagatiCornice", (0.0, ty, 4.55), (45.2, 53.2, 0.45), pink_sandstone, 0.04)
    _box("Khodal_UpperPlinth", (0.0, ty + 1.5, 5.5), (36.0, 43.0, 1.8), carved_sandstone, 0.05)

    # Sweeping Grand Staircase (18 broad sandstone steps ascending to upper plinth)
    for st in range(18):
        _box(
            f"Khodal_Stair_{st}",
            (0.0, ty - 26.4 - (17 - st) * 0.48, 0.16 + st * 0.34),
            (13.5, 0.54, 0.36),
            pink_sandstone,
            0.02,
        )
    # Flanking staircase balustrade walls + lion pedestals
    for side, bx in (("L", -7.2), ("R", 7.2)):
        _box(f"Khodal_StairWall_{side}", (bx, ty - 30.0, 2.2), (1.1, 9.2, 4.4), carved_sandstone, 0.04)

    # Front Grand Portico Torana & Nrutya-Mandap (wide carved colonnade facade matching khodaldham_01)
    my = ty - 9.0
    _box("Khodal_MandapRoofSlab", (0.0, my, 14.2), (24.0, 20.0, 0.8), pink_sandstone, 0.04)
    _box("Khodal_MandapChhajja", (0.0, my, 13.7), (25.6, 21.6, 0.35), carved_sandstone, 0.04)
    for px in (-9.6, -5.2, -1.8, 1.8, 5.2, 9.6):
        for py in (my - 8.2, my - 2.6, my + 3.0):
            _box(f"Khodal_ColBase_{px}_{py}", (px, py, 6.85), (1.1, 1.1, 0.9), carved_sandstone, 0.02)
            pk.add_temple_pillar(f"Khodal_Pillar_{px}_{py}", px, py, 7.3, 6.1, 0.36, pink_sandstone)

    # Cascading Stepped Samvarana Mandapa Domes (central dome + twin side wing domes!)
    for tier in range(11):
        w = 15.0 * (1.0 - tier * 0.078)
        _box(f"Khodal_MainMandapDome_{tier}", (0.0, my, 14.8 + tier * 0.65), (w, w * 0.90, 0.68), pink_sandstone, 0.04)
    pk.add_kalash_spire_top("Khodal_MandapTop", (0.0, my), 21.8, scale=0.45, gold_mat=gold_mat, flag_mat=flag_mat)

    for wing_x in (-9.2, 9.2):
        for wt in range(7):
            ww = 6.2 * (1.0 - wt * 0.11)
            _box(f"Khodal_WingDome_{wing_x}_{wt}", (wing_x, my - 1.5, 14.6 + wt * 0.52), (ww, ww, 0.54), pink_sandstone, 0.03)
        pk.add_kalash_spire_top(f"Khodal_WingTop_{wing_x}", (wing_x, my - 1.5), 18.1, scale=0.28, gold_mat=gold_mat, flag_mat=flag_mat)

    # Massive 159-ft (48.5m scale) Mahameru Prasad Main Sanctum & Towering Pancharatha Shikhara!
    sy = ty + 11.0
    pk.build_pancharatha_shikhara(
        "Khodal_Mandovar", (0.0, sy, 6.4), base_half=8.4, height=11.0, levels=12, mat=carved_sandstone, taper_power=1.0, top_ratio=0.94, urushringa_layers=0
    )
    pk.build_pancharatha_shikhara(
        "Khodal_MainShikhara", (0.0, sy, 17.3), base_half=8.0, height=27.5, levels=38, mat=pink_sandstone, taper_power=1.54, top_ratio=0.22, urushringa_layers=3
    )
    pk.add_kalash_spire_top("Khodal_HeroTop", (0.0, sy), 44.8, scale=1.25, gold_mat=gold_mat, flag_mat=flag_mat)

    # Distant side pavilions framing courtyard wings cleanly
    for sx in (-30.0, 30.0):
        _box(f"Khodal_SidePavilion_{sx}", (sx, ty - 6.0, 3.2), (10.0, 26.0, 6.4), carved_sandstone, 0.04)

    # Distant Gir-Saurashtra ridges framing horizon cleanly + carved plinth parapet + mandapa cornice brackets
    for rx, ry, rad, h in ((-34.0, 76.0, 26.0, 12.0), (36.0, 80.0, 30.0, 13.0), (0.0, 96.0, 52.0, 14.0)):
        bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=16, radius=rad, location=(rx, ry, -rad * 0.70 + h))
        h_obj = bpy.context.active_object
        h_obj.scale = (1.6, 0.9, 0.45)
        pk.shade_smooth(h_obj)
        pk.assign_mat(h_obj, plaza_stone)

    # Carved sandstone vedika railing posts around upper plinth front
    for vx in range(-16, 17, 4):
        if abs(vx) < 7:
            continue
        _box(f"Khodal_VedikaPost_{vx}", (float(vx), ty - 20.5, 7.0), (0.45, 0.45, 1.3), carved_sandstone, 0.03)
    _box("Khodal_VedikaRailL", (-12.5, ty - 20.5, 7.4), (10.5, 0.35, 0.30), pink_sandstone, 0.03)
    _box("Khodal_VedikaRailR", (12.5, ty - 20.5, 7.4), (10.5, 0.35, 0.30), pink_sandstone, 0.03)

    # Stepped carved soffit brackets under Mandap eaves
    for bx in (-9.6, -5.2, -1.8, 1.8, 5.2, 9.6):
        _box(f"Khodal_Corbel_{bx}", (bx, my - 9.0, 13.35), (0.65, 1.4, 0.65), carved_sandstone, 0.04)

    # Crisp morning Saurashtra sun raking angled temple carvings
    sun_d = bpy.data.lights.new("KhodalMorningSun", type="SUN")
    sun_d.energy = 5.4
    sun_d.color = (1.0, 0.86, 0.66)
    sun_d.angle = math.radians(2.0)
    sun_o = bpy.data.objects.new("KhodalMorningSun", sun_d)
    sun_o.rotation_euler = (math.radians(52.0), math.radians(-10.0), math.radians(48.0))
    scene.collection.objects.link(sun_o)

    tgt = bpy.data.objects.new("Khodal_Target", None)
    scene.collection.objects.link(tgt)
    cam_d = bpy.data.cameras.new("KhodalHeroCam")
    cam_d.lens = 25.0
    cam_d.clip_end = 500.0
    cam_d.dof.use_dof = True
    cam_d.dof.focus_object = tgt
    cam_d.dof.aperture_fstop = 5.6
    cam_o = bpy.data.objects.new("KhodalHeroCam", cam_d)
    trk = cam_o.constraints.new(type="TRACK_TO")
    trk.target = tgt
    trk.track_axis = "TRACK_NEGATIVE_Z"
    trk.up_axis = "UP_Y"
    scene.camera = cam_o
    scene.collection.objects.link(cam_o)

    total_frames = int(round(seconds * fps))
    scene.frame_start = 1
    scene.frame_end = total_frames

    # Sweeping heroic crane-up from base of stairs into towering 159-ft pinnacle + soaring crimson flag
    cam_o.location = (-13.5, -9.5, 4.5)
    cam_o.keyframe_insert(data_path="location", frame=1)
    tgt.location = (0.0, sy - 4.0, 18.0)
    tgt.keyframe_insert(data_path="location", frame=1)
    cam_d.lens = 25.0
    cam_d.keyframe_insert(data_path="lens", frame=1)

    cam_o.location = (-7.5, -1.5, 11.5)
    cam_o.keyframe_insert(data_path="location", frame=total_frames)
    tgt.location = (0.0, sy - 1.0, 26.5)
    tgt.keyframe_insert(data_path="location", frame=total_frames)
    cam_d.lens = 30.0
    cam_d.keyframe_insert(data_path="lens", frame=total_frames)

    for action in bpy.data.actions:
        if hasattr(action, "fcurves"):
            for fc in action.fcurves:
                for kp in fc.keyframe_points:
                    kp.interpolation = "BEZIER"

    pk.finalize_shot(scene, out_dir, total_frames, "KHODALDHAM")
