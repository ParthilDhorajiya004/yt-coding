"""Shot 04 — #4 Bahucharaji (Mehsana) Cycles PBR Blender Scene.

Verified proportions & architectural look (sources.md / bahucharaji_01.jpg):
- Multi-domed white marble complex (ribbed octagonal domes cluster) + rear Nagara shikhara
- Geometric checkered marble courtyard plaza (floor_tiles_06) + perimeter arched shrine walls
- Twin octagonal carved stone Deepmalas (ceremonial lamp towers) glowing with warm oil flames at twilight
- 40mm silky lateral parallax slider shot passing deepmala flames in foreground shallow DOF.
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


def _box(name: str, loc: tuple[float, float, float], dims: tuple[float, float, float], mat: bpy.types.Material, bev: float = 0.04) -> bpy.types.Object:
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


def build_ribbed_marble_dome(name: str, loc: tuple[float, float, float], radius: float, height: float, mat: bpy.types.Material) -> bpy.types.Object:
    """Signature Bahucharaji fluted ribbed dome profile revolved smoothly."""
    prof = [
        (radius * 1.05, 0.0),
        (radius * 1.05, height * 0.14),
        (radius * 0.98, height * 0.25),
        (radius * 0.92, height * 0.45),
        (radius * 0.78, height * 0.68),
        (radius * 0.52, height * 0.86),
        (radius * 0.22, height * 0.96),
        (0.06, height),
    ]
    return pk.build_lathe(name, prof, loc, segments=32, mat=mat, flute_depth=0.055)


def build_deepmala_tower(name: str, x: float, y: float, z0: float, mat: bpy.types.Material, glow_mat: bpy.types.Material, with_light: bool) -> None:
    """Carved octagonal stone Deepmala lamp tower studded with glowing oil diya brackets."""
    prof = [
        (1.05, 0.0), (1.05, 0.8), (0.78, 1.1), (0.68, 3.2),
        (0.56, 5.4), (0.44, 7.6), (0.58, 7.9), (0.28, 8.6), (0.08, 9.0),
    ]
    pk.build_lathe(name, prof, (x, y, z0), segments=8, mat=mat)
    # Tiered stone lamp brackets + sculpted teardrop oil flames around Deepmala perimeter
    for tier_z, rad in ((2.4, 0.80), (4.0, 0.72), (5.6, 0.64), (7.1, 0.56)):
        for k in range(6):
            ang = k * (math.pi / 3.0) + tier_z
            fx = x + math.cos(ang) * rad
            fy = y + math.sin(ang) * rad
            bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=0.11, depth=0.06, location=(fx, fy, z0 + tier_z - 0.04))
            pk.assign_mat(bpy.context.active_object, mat)
            bpy.ops.mesh.primitive_cone_add(vertices=10, radius1=0.055, radius2=0.008, depth=0.16, location=(fx, fy, z0 + tier_z + 0.07))
            pk.assign_mat(bpy.context.active_object, glow_mat)
    if with_light:
        pt = bpy.data.lights.new(f"{name}_WarmGlow", type="POINT")
        pt.energy = 1100.0
        pt.color = (1.0, 0.58, 0.16)
        pt.shadow_soft_size = 0.65
        po = bpy.data.objects.new(f"{name}_WarmGlow", pt)
        po.location = (x, y - 0.8, z0 + 4.8)
        bpy.context.scene.collection.objects.link(po)


def build_scene(width: int, height: int, samples: int, fps: int, out_dir: Path, seconds: float = 6.0) -> None:
    ph_base = PROJ_DIR / "assets" / "polyhaven"
    scene = pk.reset_cycles_scene(
        PROJ_DIR,
        hdr_name="kloppenheim_06_puresky",
        hdr_strength=0.46,
        hdr_rot_z_deg=240.0,
        width=width,
        height=height,
        samples=samples,
        fps=fps,
    )
    scene.view_settings.exposure = 0.32
    scene.render.use_motion_blur = True
    scene.render.motion_blur_shutter = 0.35
    scene.render.use_persistent_data = True

    white_marble = pk.make_polyhaven_pbr(
        "Bahuchar_WhiteMarble",
        ph_base / "marble_01",
        scale=0.45,
        tint=(0.98, 0.96, 0.94),
        tint_mix=0.30,
        ao_dirt=0.44,
        rough_bias=-0.10,
        bump_strength=0.10,
    )
    checkered_floor = pk.make_polyhaven_pbr(
        "Bahuchar_CheckeredPlaza",
        ph_base / "floor_tiles_06",
        scale=0.55,
        tint=(0.96, 0.94, 0.90),
        tint_mix=0.25,
        ao_dirt=0.30,
        rough_bias=-0.18,
        bump_strength=0.14,
    )
    sandstone_wall = pk.make_polyhaven_pbr(
        "Bahuchar_GateStone",
        ph_base / "sandstone_blocks_08",
        scale=0.35,
        tint=(0.88, 0.78, 0.68),
        tint_mix=0.45,
        ao_dirt=0.52,
    )
    gold_mat = pk.make_beaten_gold_mat("Bahuchar_GoldFinial")
    flag_mat = pk.make_silk_flag_mat("Bahuchar_CrimsonFlag", (0.72, 0.03, 0.05))
    glow_mat = pk.make_emissive_mat("Bahuchar_DeepmalaFlame", (1.0, 0.44, 0.10), strength=4.8)

    # Expansive diamond-patterned courtyard plaza (bahucharaji_01)
    _box("Bahuchar_CheckeredCourtyard", (0.0, 14.0, -0.25), (60.0, 68.0, 0.5), checkered_floor, 0.0)

    # Perimeter fortified temple compound walls & side shrine pavilions (3-shrine heritage!)
    for side, sx in (("L", -18.5), ("R", 18.5)):
        _box(f"Bahuchar_CompWall_{side}", (sx, 22.0, 3.4), (1.4, 48.0, 6.8), sandstone_wall, 0.04)
        build_ribbed_marble_dome(f"Bahuchar_SideShrineDome_{side}", (sx + (2.5 if sx < 0 else -2.5), 21.0, 5.4), radius=2.3, height=3.2, mat=white_marble)
        _box(f"Bahuchar_SideShrineBase_{side}", (sx + (2.5 if sx < 0 else -2.5), 21.0, 2.7), (4.6, 5.4, 5.4), white_marble, 0.03)
    _box("Bahuchar_RearBoundaryWall", (0.0, 44.0, 4.0), (42.0, 1.5, 8.0), sandstone_wall, 0.04)

    # Raised Main White-Marble Complex Terrace & Steps
    ty = 26.0
    _box("Bahuchar_MainTerrace", (0.0, ty, 0.8), (24.0, 18.0, 1.6), white_marble, 0.04)
    for st in range(5):
        _box(f"Bahuchar_Step_{st}", (0.0, ty - 9.3 - (4 - st) * 0.42, 0.16 + st * 0.28), (8.0, 0.48, 0.30), white_marble, 0.02)

    # Columnar Portico & Triple-Wing White Marble Complex (bahucharaji_01 ribbed dome cluster!)
    my = ty - 2.5
    _box("Bahuchar_MandapaRoof", (0.0, my, 6.8), (20.4, 12.6, 0.65), white_marble, 0.04)
    _box("Bahuchar_MandapaEaves", (0.0, my, 6.35), (21.6, 13.8, 0.28), white_marble, 0.03)
    for px in (-8.4, -4.4, -1.5, 1.5, 4.4, 8.4):
        for py in (my - 5.2, my + 0.5):
            pk.add_temple_pillar(f"Bahuchar_Col_{px}_{py}", px, py, 1.6, 4.7, 0.26, white_marble)

    # Signature Ribbed Multi-Dome Roofline (central huge ribbed dome + 4 satellite domes + rear spire!)
    build_ribbed_marble_dome("Bahuchar_CenterMainDome", (0.0, my, 7.1), radius=4.6, height=5.8, mat=white_marble)
    pk.add_kalash_spire_top("Bahuchar_DomeTop_C", (0.0, my), 12.6, scale=0.45, gold_mat=gold_mat, flag_mat=flag_mat)

    for dx, dy, dr, dh in ((-6.8, my - 2.2, 2.3, 3.0), (6.8, my - 2.2, 2.3, 3.0), (-6.8, my + 3.2, 2.3, 3.0), (6.8, my + 3.2, 2.3, 3.0)):
        build_ribbed_marble_dome(f"Bahuchar_SubDome_{dx}_{dy}", (dx, dy, 7.1), radius=dr, height=dh, mat=white_marble)
        pk.add_kalash_spire_top(f"Bahuchar_SubTop_{dx}_{dy}", (dx, dy), 7.1 + dh - 0.2, scale=0.22, gold_mat=gold_mat, flag_mat=flag_mat)

    # Rear Sanctum Shikhara rising cleanly behind main dome
    pk.build_pancharatha_shikhara(
        "Bahuchar_RearShikhara", (0.0, ty + 5.8, 7.0), base_half=3.8, height=12.0, levels=24, mat=white_marble, taper_power=1.50, top_ratio=0.22, urushringa_layers=2
    )
    pk.add_kalash_spire_top("Bahuchar_HeroTop", (0.0, ty + 5.8), 19.0, scale=0.72, gold_mat=gold_mat, flag_mat=flag_mat)

    # Warm lit entrance doorway
    s_lt = bpy.data.lights.new("BahucharSanctumLight", type="POINT")
    s_lt.energy = 1800.0
    s_lt.color = (1.0, 0.62, 0.20)
    s_lt.shadow_soft_size = 0.6
    so = bpy.data.objects.new("BahucharSanctumLight", s_lt)
    so.location = (0.0, my - 2.5, 4.0)
    scene.collection.objects.link(so)

    # Twin Tall Sculpted Deepmala Lamp Towers flanking plaza foreground inside camera frustum!
    build_deepmala_tower("Deepmala_L", -4.4, 12.8, 0.0, sandstone_wall, glow_mat, with_light=True)
    build_deepmala_tower("Deepmala_R", 4.8, 13.6, 0.0, sandstone_wall, glow_mat, with_light=True)

    sun_d = bpy.data.lights.new("TwilightRimSun", type="SUN")
    sun_d.energy = 2.6
    sun_d.color = (1.0, 0.72, 0.44)
    sun_d.angle = math.radians(3.0)
    sun_o = bpy.data.objects.new("TwilightRimSun", sun_d)
    sun_o.rotation_euler = (math.radians(72.0), math.radians(10.0), math.radians(125.0))
    scene.collection.objects.link(sun_o)

    tgt = bpy.data.objects.new("Bahuchar_Target", None)
    scene.collection.objects.link(tgt)
    cam_d = bpy.data.cameras.new("BahucharHeroCam")
    cam_d.lens = 28.0
    cam_d.dof.use_dof = True
    cam_d.dof.focus_object = tgt
    cam_d.dof.aperture_fstop = 3.5
    cam_o = bpy.data.objects.new("BahucharHeroCam", cam_d)
    trk = cam_o.constraints.new(type="TRACK_TO")
    trk.target = tgt
    trk.track_axis = "TRACK_NEGATIVE_Z"
    trk.up_axis = "UP_Y"
    scene.camera = cam_o
    scene.collection.objects.link(cam_o)

    total_frames = int(round(seconds * fps))
    scene.frame_start = 1
    scene.frame_end = total_frames

    # Silky lateral parallax slider glide passing glowing Deepmala_L flames toward centered marble domes!
    cam_o.location = (-7.2, 2.2, 3.0)
    cam_o.keyframe_insert(data_path="location", frame=1)
    tgt.location = (-0.8, my, 6.8)
    tgt.keyframe_insert(data_path="location", frame=1)

    cam_o.location = (-1.8, 4.8, 3.5)
    cam_o.keyframe_insert(data_path="location", frame=total_frames)
    tgt.location = (0.0, my + 2.0, 7.8)
    tgt.keyframe_insert(data_path="location", frame=total_frames)

    for action in bpy.data.actions:
        if hasattr(action, "fcurves"):
            for fc in action.fcurves:
                for kp in fc.keyframe_points:
                    kp.interpolation = "BEZIER"

    pk.finalize_shot(scene, out_dir, total_frames, "BAHUCHARAJI")
