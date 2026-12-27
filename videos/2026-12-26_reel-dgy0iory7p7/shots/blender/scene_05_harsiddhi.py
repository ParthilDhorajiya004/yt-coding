"""Shot 05 — #3 Koyla Dungar (Harsiddhi Mata, Miyani / Porbandar) Cycles PBR Blender Scene.

Verified proportions & visual notes (sources.md / harsiddhi_01.jpg, harsiddhi_02.jpg):
- Fortified coastal Koyla Hill ridge plunging directly toward Arabian Sea surf & creek coast
- Weathered ash-grey/buff sandstone hilltop shrine (rock_pitted_mossy + coast_sand_rocks_02)
  with thick overhang eaves (chhajja), carved open colonnade parapet, rear Nagara spire & twin crimson flags
- Steep winding staircase descending toward smaller foothill shrine near shore
- Dramatic fiery sunset HDRI (the_sky_is_on_fire_2k.hdr) + 26mm sweeping coastal drone reveal.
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


def build_scene(width: int, height: int, samples: int, fps: int, out_dir: Path, seconds: float = 6.0) -> None:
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
        sun_elevation_deg=4.5,
        sun_rotation_deg=142.0,
        strength=0.45,
        air_density=1.4,
        aerosol_density=2.2,
        ozone_density=1.8,
        cloud_strength=0.26,
        cloud_tint=(1.0, 0.56, 0.32),
    )
    scene.view_settings.exposure = 0.22
    scene.render.use_motion_blur = True
    scene.render.motion_blur_shutter = 0.35
    scene.render.use_persistent_data = True

    weathered_stone = pk.make_polyhaven_pbr(
        "Harsiddhi_WeatheredStone",
        ph_base / "rock_pitted_mossy",
        scale=0.45,
        tint=(0.74, 0.68, 0.58),
        tint_mix=0.52,
        ao_dirt=0.68,
        rough_bias=0.12,
        bump_strength=0.38,
    )
    cliff_rock = pk.make_polyhaven_pbr(
        "Koyla_CoastalCliff",
        ph_base / "coast_sand_rocks_02",
        scale=0.14,
        tint=(0.48, 0.42, 0.34),
        tint_mix=0.55,
        ao_dirt=0.60,
        bump_strength=0.45,
    )
    stair_stone = pk.make_polyhaven_pbr(
        "Koyla_StairStone",
        ph_base / "cobblestone_floor_08",
        scale=0.42,
        tint=(0.72, 0.66, 0.58),
        tint_mix=0.45,
        ao_dirt=0.55,
    )
    gold_mat = pk.make_beaten_gold_mat("Harsiddhi_BrassFinial")
    flag_mat = pk.make_silk_flag_mat("Harsiddhi_RedFlag", (0.78, 0.02, 0.05))
    glow_mat = pk.make_emissive_mat("Harsiddhi_Deepmala", (1.0, 0.62, 0.18), strength=8.0)

    # Shimmering Arabian Sea animated ocean shader surface extending seamlessly past horizon
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=72, y_subdivisions=72, size=3600.0, location=(0.0, 220.0, 0.0))
    sea = bpy.context.active_object
    sea.name = "ArabianSeaSurf"
    sea_mat = bpy.data.materials.new("ArabianSeaSunset")
    nt = sea_mat.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (0.004, 0.022, 0.065, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.42
    bsdf.inputs["Metallic"].default_value = 0.0
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = 0.14
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 46.0
    noise.inputs["Detail"].default_value = 10.0
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.42
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    nt.links.new(mp.outputs["Vector"], noise.inputs["Vector"])
    nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    pk.assign_mat(sea, sea_mat)

    total_frames = int(round(seconds * fps))
    # Subtle animated ocean ripple drift across frames
    mp.inputs["Location"].default_value = (0.0, 0.0, 0.0)
    mp.inputs["Location"].keyframe_insert(data_path="default_value", frame=1)
    mp.inputs["Location"].default_value = (1.6, 2.2, 0.0)
    mp.inputs["Location"].keyframe_insert(data_path="default_value", frame=total_frames)

    # Streak-free quad-grid Koyla Dungar Coastal Hill mass plunging cleanly into sea surf
    pk.build_mountain_terrain(
        "Koyla_DungarHill",
        center_xy=(0.0, 26.0),
        span=(105.0, 95.0),
        plateau_r=0.38,
        rad_xy=(28.0, 22.0),
        base_z=-2.5,
        summit_h=16.8,
        crag_amp=3.4,
        mat=cliff_rock,
        subdiv=76,
        seed=3.5,
    )

    # Flanking coastal shoreline boulders & distant headland silhouette
    for bx, by, rad, h in ((-34.0, 56.0, 22.0, 11.0), (36.0, 62.0, 26.0, 13.0)):
        bpy.ops.mesh.primitive_uv_sphere_add(segments=28, ring_count=16, radius=rad, location=(bx, by, -rad * 0.68 + h))
        r_obj = bpy.context.active_object
        r_obj.scale = (1.4, 0.9, 0.55)
        pk.shade_smooth(r_obj)
        pk.assign_mat(r_obj, cliff_rock)

    # Hilltop Fortified Terrace sunken deeply into cliff plateau + Ancient Weathered Stone Shrine
    hz = 14.5
    ty = 25.0
    _box("Harsiddhi_TerraceBase", (0.0, ty, hz - 2.2), (16.5, 16.5, 5.2), weathered_stone, 0.05)
    _box("Harsiddhi_ParapetWall_Front", (-4.8, ty - 7.8, hz + 0.9), (6.4, 0.65, 1.2), weathered_stone, 0.03)
    _box("Harsiddhi_ParapetWall_FrontR", (4.8, ty - 7.8, hz + 0.9), (6.4, 0.65, 1.2), weathered_stone, 0.03)

    # Winding stone steps seated flush atop exact Koyla cliff terrain height toward coastal shrine
    hill_args = ((0.0, 26.0), 0.38, (28.0, 22.0), -2.5, 16.8, 3.4, 3.5)
    for st in range(30):
        t = st / 29.0
        sx = -7.5 * (1.0 - t) - 1.2 * math.sin(t * 2.8)
        sy = -2.5 + t * 19.5
        gz = pk.eval_mountain_z(sx, sy, *hill_args)
        _box(f"Koyla_Step_{st}", (sx, sy, gz + 0.15), (2.4, 0.85, 0.90), stair_stone, 0.02)

    # Small Foothill Shrine perched cleanly on lower coastal headland outcrop beside Arabian Sea
    fx, fy = -13.5, -2.5
    fz = max(0.8, pk.eval_mountain_z(fx, fy, *hill_args))
    _box("Foothill_Base", (fx, fy, fz - 0.6), (5.0, 5.0, 2.2), weathered_stone, 0.03)
    pk.build_pancharatha_shikhara("Foothill_Spire", (fx, fy, fz + 0.5), base_half=1.55, height=4.0, levels=14, mat=weathered_stone, urushringa_layers=1)
    pk.add_kalash_spire_top("Foothill_Top", (fx, fy), fz + 4.5, scale=0.25, gold_mat=gold_mat, flag_mat=flag_mat)

    # Ancient Hilltop Mandapa with thick chhajja eaves, carved waist parapet & square pillars (harsiddhi_01)
    my = ty - 2.0
    _box("Harsiddhi_WaistWall_L", (-3.8, my, hz + 1.0), (0.65, 6.8, 1.3), weathered_stone, 0.03)
    _box("Harsiddhi_WaistWall_R", (3.8, my, hz + 1.0), (0.65, 6.8, 1.3), weathered_stone, 0.03)
    for px in (-3.6, -1.3, 1.3, 3.6):
        for py in (my - 3.0, my + 0.8):
            pk.add_temple_pillar(f"Harsiddhi_Col_{px}_{py}", px, py, hz + 0.4, 3.8, 0.24, weathered_stone)
    _box("Harsiddhi_OverhangEaves", (0.0, my, hz + 4.35), (9.4, 8.2, 0.38), weathered_stone, 0.04)
    _box("Harsiddhi_SteppedMandapaRoof", (0.0, my, hz + 4.95), (7.6, 6.8, 0.85), weathered_stone, 0.04)
    for tier in range(5):
        w = 6.2 * (1.0 - tier * 0.14)
        _box(f"Harsiddhi_RoofTier_{tier}", (0.0, my, hz + 5.5 + tier * 0.35), (w, w * 0.9, 0.38), weathered_stone, 0.03)
    # Twin tall fluttering crimson Dhwajas (signature silhouette in harsiddhi_01!)
    pk.add_kalash_spire_top("Harsiddhi_MandapaFlag", (0.0, my), hz + 7.2, scale=0.45, gold_mat=gold_mat, flag_mat=flag_mat)

    # Rear Ancient Stone Nagara Shikhara
    sy = ty + 3.2
    pk.build_pancharatha_shikhara(
        "Harsiddhi_SanctumBase", (0.0, sy, hz + 0.4), base_half=3.3, height=4.4, levels=8, mat=weathered_stone, taper_power=1.0, top_ratio=0.95, urushringa_layers=0
    )
    pk.build_pancharatha_shikhara(
        "Harsiddhi_Shikhara", (0.0, sy, hz + 4.8), base_half=3.1, height=7.8, levels=22, mat=weathered_stone, taper_power=1.48, top_ratio=0.22, urushringa_layers=2
    )
    pk.add_kalash_spire_top("Harsiddhi_MainFlag", (0.0, sy), hz + 12.6, scale=0.58, gold_mat=gold_mat, flag_mat=flag_mat)

    # Grounded hilltop Deepmala pedestal (no floating orb!)
    _box("Harsiddhi_DeepmalaPillar", (-4.8, my - 3.6, hz + 1.9), (0.65, 0.65, 3.2), weathered_stone, 0.04)
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.18, location=(-4.8, my - 3.6, hz + 3.65))
    pk.assign_mat(bpy.context.active_object, glow_mat)
    pt = bpy.data.lights.new("Harsiddhi_SunsetRimFill", type="POINT")
    pt.energy = 1400.0
    pt.color = (1.0, 0.56, 0.16)
    pt.shadow_soft_size = 0.6
    po = bpy.data.objects.new("Harsiddhi_SunsetRimFill", pt)
    po.location = (0.0, my - 3.8, hz + 2.8)
    scene.collection.objects.link(po)

    # Low fiery Arabian Sea sunset sun catching sea surf & weathered carvings
    sun_d = bpy.data.lights.new("ArabianSunsetSun", type="SUN")
    sun_d.energy = 4.8
    sun_d.color = (1.0, 0.64, 0.30)
    sun_d.angle = math.radians(3.2)
    sun_o = bpy.data.objects.new("ArabianSunsetSun", sun_d)
    sun_o.rotation_euler = (math.radians(74.0), math.radians(8.0), math.radians(-135.0))
    scene.collection.objects.link(sun_o)

    tgt = bpy.data.objects.new("Harsiddhi_Target", None)
    scene.collection.objects.link(tgt)
    cam_d = bpy.data.cameras.new("HarsiddhiHeroCam")
    cam_d.lens = 24.0
    cam_d.clip_end = 3800.0
    cam_d.dof.use_dof = True
    cam_d.dof.focus_object = tgt
    cam_d.dof.aperture_fstop = 4.8
    cam_o = bpy.data.objects.new("HarsiddhiHeroCam", cam_d)
    trk = cam_o.constraints.new(type="TRACK_TO")
    trk.target = tgt
    trk.track_axis = "TRACK_NEGATIVE_Z"
    trk.up_axis = "UP_Y"
    scene.camera = cam_o
    scene.collection.objects.link(cam_o)

    scene.frame_start = 1
    scene.frame_end = total_frames
    # Dramatic coastal sweep revealing glittering Arabian Sea surf, foothill shrine, steps, and hilltop shrine!
    cam_o.location = (-26.0, -5.0, 16.5)
    cam_o.keyframe_insert(data_path="location", frame=1)
    tgt.location = (-4.5, 14.0, 7.5)
    tgt.keyframe_insert(data_path="location", frame=1)

    cam_o.location = (-17.0, 1.5, 18.2)
    cam_o.keyframe_insert(data_path="location", frame=total_frames)
    tgt.location = (-2.0, ty - 1.0, hz + 2.5)
    tgt.keyframe_insert(data_path="location", frame=total_frames)

    for action in bpy.data.actions:
        if hasattr(action, "fcurves"):
            for fc in action.fcurves:
                for kp in fc.keyframe_points:
                    kp.interpolation = "BEZIER"

    pk.finalize_shot(scene, out_dir, total_frames, "HARSIDDHI")
