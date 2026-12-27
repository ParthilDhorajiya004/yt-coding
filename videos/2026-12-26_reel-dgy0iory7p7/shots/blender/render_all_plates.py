"""Procedural Blender 3D plate renderer for Gujarat's 6 Sacred Shakti Sites.

Run with Blender CLI (--gpu-backend opengl recommended on Windows):
  blender --background --gpu-backend opengl --python render_all_plates.py -- --preview
  blender --background --gpu-backend opengl --python render_all_plates.py -- --all --samples 16
"""

from __future__ import annotations

import argparse
import math
import subprocess
import sys
from pathlib import Path

import bpy
import bmesh

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import scene_common as sc

OUT_BASE = SCRIPT_DIR.parent / "hf" / "assets" / "plates"

# Simplified authentic Gujarat polygon (Lon 68.1..74.5 -> x, Lat 20.1..24.7 -> y)
GUJARAT_LONLAT = [
    (68.55, 23.68), (69.05, 24.08), (69.85, 24.35), (70.85, 24.55),
    (71.75, 24.62), (72.55, 24.52), (73.15, 24.25), (73.85, 23.45),
    (74.35, 22.85), (74.15, 22.05), (73.68, 21.45), (73.35, 20.55),
    (72.85, 20.20), (72.78, 20.95), (72.60, 21.68), (72.42, 22.25),
    (72.25, 21.75), (71.78, 21.05), (71.05, 20.72), (70.35, 20.85),
    (69.62, 21.55), (69.05, 22.25), (69.35, 22.52), (70.12, 22.88),
    (70.55, 23.02), (69.95, 23.08), (69.18, 22.85), (68.42, 23.28),
]

SITES = {
    "madh":      {"lon": 68.96, "lat": 23.54, "elev": 0.22},
    "khodal":    {"lon": 70.66, "lat": 21.74, "elev": 0.22},
    "bahuchar":  {"lon": 72.07, "lat": 23.49, "elev": 0.22},
    "harsiddhi": {"lon": 69.37, "lat": 21.84, "elev": 0.30},
    "pavagadh":  {"lon": 73.52, "lat": 22.46, "elev": 0.42},
    "ambaji":    {"lon": 72.85, "lat": 24.33, "elev": 0.38},
}


def lonlat_to_xy(lon: float, lat: float, scale: float = 2.4) -> tuple[float, float]:
    return ((lon - 71.25) * scale, (lat - 22.45) * scale * 1.08)


def add_sculpted_mountain(
    name: str,
    location: tuple[float, float, float],
    radius1: float,
    radius2: float,
    height: float,
    mat: bpy.types.Material,
    seed: int = 1,
) -> bpy.types.Object:
    bpy.ops.mesh.primitive_cone_add(
        vertices=32,
        radius1=radius1,
        radius2=radius2,
        depth=height,
        location=location,
    )
    obj = bpy.context.active_object
    obj.name = name

    # Subdivide side faces slightly via loop cut / displacement texture for organic rock relief
    sub = obj.modifiers.new("Subdiv", "SUBSURF")
    sub.levels = 2
    sub.render_levels = 2

    tex = bpy.data.textures.new(f"{name}_NoiseTex", type="CLOUDS")
    tex.noise_scale = 1.15
    tex.noise_depth = 3
    disp = obj.modifiers.new("RockDisp", "DISPLACE")
    disp.texture = tex
    disp.strength = 0.38
    disp.mid_level = 0.5

    sc.shade_smooth(obj)
    sc.assign_mat(obj, mat)
    return obj


def build_gujarat_terrain_scene(samples: int, frame_end: int, mode: str) -> str:
    sc.clear_scene()
    scene = bpy.context.scene
    sc.set_world_sky(scene, (0.04, 0.06, 0.13), (0.015, 0.022, 0.055), strength=0.95)
    sc.add_key_and_rim_lights(
        sun_energy=3.0,
        sun_rot_deg=(45.0, 15.0, -32.0),
        sun_color=(1.0, 0.80, 0.52),
        rim_pos=(0.0, 14.0, 10.0),
        rim_energy=500.0,
        rim_color=(0.32, 0.62, 1.0),
    )

    mat_ocean = sc.make_pbr_mat("OceanMat", (0.02, 0.06, 0.13, 1.0), roughness=0.22, metallic=0.18)
    mat_land = sc.make_pbr_mat("LandMat", (0.08, 0.10, 0.16, 1.0), roughness=0.72, metallic=0.08)
    mat_gold = sc.make_pbr_mat(
        "GoldRim", (0.96, 0.68, 0.16, 1.0), roughness=0.25, metallic=0.85,
        emission=(1.0, 0.68, 0.14, 1.0), emission_strength=2.2
    )
    mat_beacon_hero = sc.make_pbr_mat(
        "BeaconHero", (1.0, 0.35, 0.20, 1.0), roughness=0.2,
        emission=(1.0, 0.55, 0.15, 1.0), emission_strength=5.5
    )

    # Large ocean grid so no far edge appears in frame
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=64, y_subdivisions=64, size=320.0, location=(0.0, 12.0, -0.05))
    ocean = bpy.context.active_object
    ocean.name = "ArabianSea"
    sc.assign_mat(ocean, mat_ocean)
    wave = ocean.modifiers.new("SeaWave", "WAVE")
    wave.height = 0.07
    wave.width = 2.4
    wave.speed = 0.12

    # Raised Gujarat peninsula polygon via bmesh extrude
    mesh = bpy.data.meshes.new("GujaratLand")
    bm = bmesh.new()
    pts = [lonlat_to_xy(lon, lat) for lon, lat in GUJARAT_LONLAT]
    verts_bot = [bm.verts.new((x, y, -0.05)) for x, y in pts]
    face_bot = bm.faces.new(verts_bot)
    ret = bmesh.ops.extrude_face_region(bm, geom=[face_bot])
    extruded_verts = [g for g in ret["geom"] if isinstance(g, bmesh.types.BMVert)]
    bmesh.ops.translate(bm, verts=extruded_verts, vec=(0.0, 0.0, 0.32))
    bm.normal_update()
    bm.to_mesh(mesh)
    bm.free()

    land_obj = bpy.data.objects.new("GujaratLand", mesh)
    scene.collection.objects.link(land_obj)
    sc.assign_mat(land_obj, mat_land)
    bev = land_obj.modifiers.new("Bevel", "BEVEL")
    bev.width = 0.06
    bev.segments = 2

    # Glowing coastline outline curve
    curve_data = bpy.data.curves.new("CoastGlow", type="CURVE")
    curve_data.dimensions = "3D"
    curve_data.bevel_depth = 0.036
    spline = curve_data.splines.new("POLY")
    spline.points.add(len(pts) - 1)
    for i, (x, y) in enumerate(pts):
        spline.points[i].co = (x, y, 0.29, 1.0)
    spline.use_cyclic_u = True
    coast_obj = bpy.data.objects.new("CoastGlow", curve_data)
    scene.collection.objects.link(coast_obj)
    sc.assign_mat(coast_obj, mat_gold)

    # Relief hills
    for hname, lon, lat, rad, h in (
        ("Hill_Ambaji", 72.85, 24.33, 0.80, 0.44),
        ("Hill_Pavagadh", 73.52, 22.46, 0.72, 0.50),
        ("Hill_Koyla", 69.37, 21.84, 0.55, 0.34),
        ("Hill_Chotila", 71.19, 22.42, 0.60, 0.28),
    ):
        hx, hy = lonlat_to_xy(lon, lat)
        bpy.ops.mesh.primitive_cone_add(vertices=16, radius1=rad, radius2=rad * 0.22, depth=h, location=(hx, hy, 0.24 + h * 0.4))
        hill = bpy.context.active_object
        hill.name = hname
        sc.shade_smooth(hill)
        sc.assign_mat(hill, mat_land)

    # Six glowing Shakti beacon spires + halo spheres + animated ground rings
    order = ["madh", "khodal", "bahuchar", "harsiddhi", "pavagadh", "ambaji"]
    for idx, key in enumerate(order):
        info = SITES[key]
        sx, sy = lonlat_to_xy(info["lon"], info["lat"])
        sz = 0.28 + (info["elev"] - 0.22)

        bpy.ops.mesh.primitive_cone_add(vertices=18, radius1=0.14, radius2=0.02, depth=2.3, location=(sx, sy, sz + 1.15))
        pillar = bpy.context.active_object
        pillar.name = f"Beacon_{key}"
        sc.shade_smooth(pillar)
        mat_p = mat_beacon_hero if key == "ambaji" else mat_gold
        sc.assign_mat(pillar, mat_p)

        bpy.ops.mesh.primitive_uv_sphere_add(segments=16, ring_count=12, radius=0.16, location=(sx, sy, sz + 2.32))
        orb = bpy.context.active_object
        orb.name = f"Orb_{key}"
        sc.shade_smooth(orb)
        sc.assign_mat(orb, mat_beacon_hero)

        bpy.ops.mesh.primitive_torus_add(major_radius=0.45, minor_radius=0.04, location=(sx, sy, sz + 0.08))
        ring = bpy.context.active_object
        ring.name = f"Ring_{key}"
        sc.shade_smooth(ring)
        sc.assign_mat(ring, mat_gold)

        if mode == "hook":
            ignite_f = 5 + idx * 10
            pillar.scale = (1.0, 1.0, 0.01)
            pillar.keyframe_insert(data_path="scale", frame=max(1, ignite_f - 4))
            pillar.scale = (1.0, 1.0, 1.0)
            pillar.keyframe_insert(data_path="scale", frame=ignite_f + 10)

            orb.scale = (0.05, 0.05, 0.05)
            orb.keyframe_insert(data_path="scale", frame=max(1, ignite_f - 4))
            orb.scale = (1.0, 1.0, 1.0)
            orb.keyframe_insert(data_path="scale", frame=ignite_f + 10)

            ring.scale = (0.1, 0.1, 0.1)
            ring.keyframe_insert(data_path="scale", frame=max(1, ignite_f - 4))
            ring.scale = (1.45, 1.45, 1.0)
            ring.keyframe_insert(data_path="scale", frame=ignite_f + 16)
        else:
            ring.scale = (0.95, 0.95, 1.0)
            ring.keyframe_insert(data_path="scale", frame=1)
            ring.scale = (1.45, 1.45, 1.0)
            ring.keyframe_insert(data_path="scale", frame=frame_end)

    cam, target = sc.add_camera_rig("MapCam", lens_mm=28.0, dof_fstop=8.0)
    if mode == "hook":
        # Wide aerial framing keeping whole Gujarat centered below top hook-hud
        sc.keyframe_bezier(target, "location", 1, (0.0, 0.8, 0.4))
        sc.keyframe_bezier(cam, "location", 1, (0.0, -24.5, 20.5))
        sc.keyframe_bezier(target, "location", frame_end, (-0.8, 1.2, 0.5))
        sc.keyframe_bezier(cam, "location", frame_end, (-2.8, -19.5, 14.8))
    else:
        ax, ay = lonlat_to_xy(SITES["ambaji"]["lon"], SITES["ambaji"]["lat"])
        sc.keyframe_bezier(target, "location", 1, (ax * 0.5, ay * 0.6, 0.6))
        sc.keyframe_bezier(cam, "location", 1, (ax - 3.5, ay - 14.5, 10.5))
        sc.keyframe_bezier(target, "location", frame_end, (0.0, 0.8, 0.4))
        sc.keyframe_bezier(cam, "location", frame_end, (0.0, -24.5, 20.5))

    sc.smooth_all_fcurves()
    plate_name = "plate_01_hook" if mode == "hook" else "plate_08_loop"
    sc.configure_render(scene, frame_end=frame_end, samples=samples, output_dir=OUT_BASE / plate_name)
    return plate_name


def build_temple_plate(plate_id: int, samples: int) -> str:
    sc.clear_scene()
    scene = bpy.context.scene

    sandstone = sc.make_pbr_mat("Sandstone", (0.84, 0.70, 0.50, 1.0), roughness=0.64)
    pink_stone = sc.make_pbr_mat("PinkStone", (0.86, 0.66, 0.54, 1.0), roughness=0.58)
    marble = sc.make_pbr_mat("Marble", (0.94, 0.92, 0.88, 1.0), roughness=0.25)
    gold = sc.make_pbr_mat("Gold", (0.96, 0.72, 0.16, 1.0), roughness=0.20, metallic=0.94)
    flag_red = sc.make_pbr_mat("FlagRed", (0.85, 0.08, 0.12, 1.0), roughness=0.52)
    earth_dark = sc.make_pbr_mat("EarthDark", (0.12, 0.11, 0.11, 1.0), roughness=0.88)
    rock_cliff = sc.make_pbr_mat("RockCliff", (0.20, 0.18, 0.16, 1.0), roughness=0.86)
    sea_mat = sc.make_pbr_mat("SeaMat", (0.03, 0.14, 0.27, 1.0), roughness=0.14, metallic=0.14)
    trunk_mat = sc.make_pbr_mat("Trunk", (0.24, 0.16, 0.11, 1.0), roughness=0.9)
    leaf_mat = sc.make_pbr_mat("Leaf", (0.14, 0.30, 0.16, 1.0), roughness=0.75)
    lamp_glow = sc.make_pbr_mat(
        "LampGlow", (1.0, 0.74, 0.22, 1.0), roughness=0.2,
        emission=(1.0, 0.68, 0.18, 1.0), emission_strength=6.5
    )
    sanctum_dark = sc.make_pbr_mat("SanctumDark", (0.015, 0.015, 0.025, 1.0), roughness=1.0)
    bsdf_sd = sanctum_dark.node_tree.nodes.get("Principled BSDF")
    if bsdf_sd and "Specular IOR Level" in bsdf_sd.inputs:
        bsdf_sd.inputs["Specular IOR Level"].default_value = 0.0

    if plate_id == 2:
        # #6 Matanamadh — Kutch Sandstone Fortified Complex (3.0s - 9.0s)
        frame_end = 180
        plate_name = "plate_02_madh"
        sc.set_world_sky(scene, (0.38, 0.22, 0.14), (0.05, 0.07, 0.15), strength=0.92)
        sc.add_key_and_rim_lights(sun_energy=3.6, sun_rot_deg=(58.0, 15.0, -45.0), sun_color=(1.0, 0.76, 0.48))

        desert = sc.make_pbr_mat("Desert", (0.18, 0.13, 0.09, 1.0), roughness=0.92)
        sc.add_box("Ground", (0, 0, -0.5), (240, 240, 1.0), desert, bevel=0.0)
        sc.add_box("Plinth", (0, 0, 0.25), (6.6, 8.2, 0.5), sandstone, bevel=0.04)
        sc.add_box("WallL", (-3.9, 0, 0.6), (0.38, 9.6, 1.2), sandstone)
        sc.add_box("WallR", (3.9, 0, 0.6), (0.38, 9.6, 1.2), sandstone)
        sc.add_box("GateL", (-1.15, -4.7, 0.85), (1.2, 0.5, 1.7), sandstone)
        sc.add_box("GateR", (1.15, -4.7, 0.85), (1.2, 0.5, 1.7), sandstone)
        sc.add_box("GateTop", (0.0, -4.7, 1.9), (3.5, 0.6, 0.45), sandstone)
        sc.add_box("GateCrest", (0.0, -4.7, 2.28), (1.8, 0.4, 0.32), gold)

        sc.add_dome_mandapa("MadhMandap", (0, -0.9, 0.5), 3.3, 3.1, 1.85, sandstone, gold, warm_lamp_mat=lamp_glow)
        sc.add_shikhara("MadhMain", (0, 1.7, 0.5), 1.45, 4.4, sandstone, gold, flag_red, tiers=9)
        for tpos, s in (((-5.4, -2.5, 0), 1.1), ((5.2, 2.2, 0), 1.3), ((-4.6, 4.2, 0), 0.9)):
            sc.add_stylized_tree(f"Tree_{tpos[0]}", tpos, s, trunk_mat, leaf_mat, seed=12)

        cam, target = sc.add_camera_rig("CamMadh", lens_mm=32.0)
        sc.keyframe_bezier(target, "location", 1, (0.0, 0.6, 2.3))
        sc.keyframe_bezier(cam, "location", 1, (-8.5, -15.2, 5.4))
        sc.keyframe_bezier(target, "location", frame_end, (0.0, 1.0, 2.6))
        sc.keyframe_bezier(cam, "location", frame_end, (4.8, -11.8, 3.8))

    elif plate_id == 3:
        # #5 Khodaldham — Grand Multi-Spire Pink-Stone Complex + Radial Rings (9.0s - 15.0s)
        frame_end = 180
        plate_name = "plate_03_khodal"
        sc.set_world_sky(scene, (0.30, 0.19, 0.25), (0.04, 0.05, 0.14), strength=0.88)
        sc.add_key_and_rim_lights(sun_energy=3.4, sun_rot_deg=(52.0, 10.0, -35.0), sun_color=(1.0, 0.84, 0.65))

        sc.add_box("Ground", (0, 0, -0.5), (150, 150, 1.0), earth_dark, bevel=0.0)
        sc.add_box("Plaza", (0, 0, 0.25), (10.0, 12.2, 0.5), pink_stone, bevel=0.05)
        sc.add_dome_mandapa("KhodalMandap", (0, -1.6, 0.5), 4.4, 3.8, 2.1, pink_stone, gold, warm_lamp_mat=lamp_glow)
        sc.add_shikhara("KhodalMain", (0, 1.9, 0.5), 1.85, 6.0, pink_stone, gold, flag_red, tiers=11)
        for sx, sy, r, h in ((-2.6, 1.7, 0.85, 3.3), (2.6, 1.7, 0.85, 3.3), (-2.4, -1.3, 0.72, 2.7), (2.4, -1.3, 0.72, 2.7)):
            sc.add_shikhara(f"Sub_{sx}_{sy}", (sx, sy, 0.5), r, h, pink_stone, gold, flag_red, tiers=6, with_turrets=False)

        for r_idx in range(3):
            bpy.ops.mesh.primitive_torus_add(major_radius=5.2 + r_idx * 1.4, minor_radius=0.05, location=(0, 0.2, 0.56))
            ring = bpy.context.active_object
            ring.name = f"UnityRing_{r_idx}"
            sc.shade_smooth(ring)
            sc.assign_mat(ring, lamp_glow)
            ring.scale = (0.75, 0.75, 1.0)
            ring.keyframe_insert(data_path="scale", frame=1 + r_idx * 18)
            ring.scale = (1.35, 1.35, 1.0)
            ring.keyframe_insert(data_path="scale", frame=frame_end)

        cam, target = sc.add_camera_rig("CamKhodal", lens_mm=30.0)
        sc.keyframe_bezier(target, "location", 1, (0.0, 0.6, 3.0))
        sc.keyframe_bezier(cam, "location", 1, (10.2, -17.5, 6.4))
        sc.keyframe_bezier(target, "location", frame_end, (0.0, 1.2, 3.4))
        sc.keyframe_bezier(cam, "location", frame_end, (-4.2, -14.2, 5.0))

    elif plate_id == 4:
        # #4 Bahucharaji — Tri-Shrine Courtyard & Glowing Deepmalas (15.0s - 21.0s)
        frame_end = 180
        plate_name = "plate_04_bahuchar"
        sc.set_world_sky(scene, (0.14, 0.11, 0.23), (0.03, 0.04, 0.10), strength=0.78)
        sc.add_key_and_rim_lights(sun_energy=2.4, sun_rot_deg=(62.0, 8.0, -40.0), sun_color=(1.0, 0.78, 0.55))

        sc.add_box("Ground", (0, 0, -0.5), (240, 240, 1.0), earth_dark, bevel=0.0)
        sc.add_box("Courtyard", (0, 0, 0.2), (12.4, 13.0, 0.4), sandstone, bevel=0.03)
        sc.add_shikhara("Adyasthan", (-3.6, -1.6, 0.4), 0.75, 2.2, sandstone, gold, flag_red, tiers=6, with_turrets=False)
        sc.add_shikhara("MiddleShrine", (3.6, -1.4, 0.4), 0.90, 2.7, sandstone, gold, flag_red, tiers=7, with_turrets=False)
        sc.add_dome_mandapa("GaekwadMandap", (0.0, -0.4, 0.4), 3.6, 3.0, 1.9, sandstone, gold, warm_lamp_mat=lamp_glow)
        sc.add_shikhara("GaekwadMain", (0.0, 2.3, 0.4), 1.55, 4.8, sandstone, gold, flag_red, tiers=9)

        for dx in (-1.8, 1.8):
            bpy.ops.mesh.primitive_cylinder_add(vertices=14, radius=0.18, depth=2.3, location=(dx, -4.5, 1.55))
            dm = bpy.context.active_object
            sc.shade_smooth(dm)
            sc.assign_mat(dm, sandstone)
            for lz in (0.9, 1.45, 2.0, 2.55):
                bpy.ops.mesh.primitive_torus_add(major_radius=0.22, minor_radius=0.04, location=(dx, -4.5, lz))
                t = bpy.context.active_object
                sc.shade_smooth(t)
                sc.assign_mat(t, lamp_glow)
            pt = bpy.data.lights.new(f"Diya_{dx}", type="POINT")
            pt.energy = 300.0
            pt.color = (1.0, 0.65, 0.22)
            p_obj = bpy.data.objects.new(f"Diya_{dx}", pt)
            p_obj.location = (dx, -4.5, 2.3)
            scene.collection.objects.link(p_obj)

        cam, target = sc.add_camera_rig("CamBahuchar", lens_mm=31.0)
        sc.keyframe_bezier(target, "location", 1, (0.0, 0.2, 2.3))
        sc.keyframe_bezier(cam, "location", 1, (-6.8, -15.5, 4.8))
        sc.keyframe_bezier(target, "location", frame_end, (0.0, 1.4, 2.6))
        sc.keyframe_bezier(cam, "location", frame_end, (4.5, -12.6, 3.9))

    elif plate_id == 5:
        # #3 Koyla Dungar (Harsiddhi Mata) — Coastal Sea Cliff + Waves + Twin Shrines (21.0s - 27.0s)
        frame_end = 180
        plate_name = "plate_05_harsiddhi"
        sc.set_world_sky(scene, (0.40, 0.24, 0.20), (0.04, 0.08, 0.17), strength=0.92)
        sc.add_key_and_rim_lights(sun_energy=3.5, sun_rot_deg=(65.0, -10.0, -55.0), sun_color=(1.0, 0.72, 0.45))

        bpy.ops.mesh.primitive_grid_add(x_subdivisions=64, y_subdivisions=64, size=320.0, location=(0, 25, 0.0))
        sea = bpy.context.active_object
        sc.assign_mat(sea, sea_mat)
        wave = sea.modifiers.new("OceanWave", "WAVE")
        wave.height = 0.16
        wave.width = 2.4
        wave.speed = 0.14

        add_sculpted_mountain("KoylaCliff", (0, -1.5, 2.2), 7.8, 3.2, 4.8, rock_cliff, seed=5)
        sc.add_box("CliffBastion", (0, -1.4, 3.95), (3.8, 4.2, 1.3), rock_cliff, bevel=0.04)

        for s in range(18):
            frac = s / 17.0
            sy = -7.8 + frac * 5.8
            sz = 0.50 + frac * 4.35
            sc.add_box(f"Step_{s}", (0.0, sy, sz), (1.20, 0.55, 0.34), sandstone, bevel=0.01)

        sc.add_shikhara("FoothillShrine", (-2.9, -7.2, 0.3), 0.75, 2.1, sandstone, gold, flag_red, tiers=6, with_turrets=False)
        sc.add_dome_mandapa("HillMandap", (0, -2.0, 4.55), 2.1, 1.9, 1.15, sandstone, gold, warm_lamp_mat=lamp_glow)
        sc.add_shikhara("HillShrine", (0, -0.8, 4.55), 1.05, 3.1, sandstone, gold, flag_red, tiers=7)

        for tpos in ((-3.8, -3.8, 1.9), (3.6, -3.2, 2.1), (-2.4, -0.6, 3.5), (2.6, -0.8, 3.3)):
            sc.add_stylized_tree(f"CliffTree_{tpos[0]}", tpos, 0.9, trunk_mat, leaf_mat, seed=7)

        cam, target = sc.add_camera_rig("CamHarsiddhi", lens_mm=30.0)
        sc.keyframe_bezier(target, "location", 1, (0.0, -2.6, 3.6))
        sc.keyframe_bezier(cam, "location", 1, (-9.2, -17.5, 5.6))
        sc.keyframe_bezier(target, "location", frame_end, (0.0, -0.6, 5.2))
        sc.keyframe_bezier(cam, "location", frame_end, (6.5, -13.5, 7.6))

    elif plate_id == 6:
        # #2 Pavagadh — Sculpted Volcanic Peak + 2,374 Steps + Gold Shikhara & Fluttering Flag (27.0s - 33.0s)
        frame_end = 180
        plate_name = "plate_06_pavagadh"
        sc.set_world_sky(scene, (0.32, 0.16, 0.18), (0.04, 0.05, 0.13), strength=0.92)
        sc.add_key_and_rim_lights(sun_energy=3.6, sun_rot_deg=(54.0, 10.0, -30.0), sun_color=(1.0, 0.78, 0.45))

        sc.add_box("BaseValley", (0, 0, -0.5), (260, 260, 1.0), earth_dark, bevel=0.0)
        add_sculpted_mountain("PavaPeak", (0, 0, 2.6), 9.6, 4.2, 6.1, rock_cliff, seed=6)
        sc.add_box("SummitBastion", (0, 0.3, 4.95), (5.2, 5.6, 1.6), rock_cliff, bevel=0.05)

        for s in range(22):
            frac = s / 21.0
            ang = frac * 0.65 - 0.35
            sy = -7.6 + frac * 5.6
            sx = math.sin(ang) * 1.35
            sz = 1.25 + frac * 4.55
            sc.add_box(f"PavaStep_{s}", (sx, sy, sz), (1.35, 0.46, 0.32), sandstone, bevel=0.01)

        for tpos in ((-4.6, -2.5, 2.8), (4.8, -1.8, 3.0), (-5.2, 2.4, 2.4), (5.0, 2.8, 2.5)):
            sc.add_stylized_tree(f"PavaTree_{tpos[0]}", tpos, 1.05, trunk_mat, leaf_mat, seed=9)

        sc.add_box("SummitTerrace", (0, 0.4, 5.65), (5.0, 5.4, 0.45), marble, bevel=0.03)
        sc.add_dome_mandapa("PavaMandap", (0, -0.7, 5.85), 2.7, 2.3, 1.45, marble, gold, warm_lamp_mat=lamp_glow)
        sc.add_shikhara("PavaMain", (0, 1.3, 5.85), 1.35, 4.3, marble, gold, flag_red, tiers=9, has_flag=True)

        # Wide-to-mid upward reveal keeping entire spire & fluttering flag inside unobstructed mid-zone
        cam, target = sc.add_camera_rig("CamPava", lens_mm=30.0)
        sc.keyframe_bezier(target, "location", 1, (0.0, -1.2, 5.8))
        sc.keyframe_bezier(cam, "location", 1, (-7.2, -16.2, 5.6))
        sc.keyframe_bezier(target, "location", frame_end, (0.2, 1.1, 8.6))
        sc.keyframe_bezier(cam, "location", frame_end, (5.2, -11.5, 8.2))

    else:
        # #1 Ambaji (Arasur) — White Marble Courtyard + 358 Kalash Gold + Sanctum Portal (33.0s - 39.5s)
        frame_end = 195
        plate_name = "plate_07_ambaji"
        sc.set_world_sky(scene, (0.18, 0.12, 0.16), (0.02, 0.03, 0.08), strength=0.82)
        sc.add_key_and_rim_lights(sun_energy=3.0, sun_rot_deg=(46.0, 14.0, -28.0), sun_color=(1.0, 0.85, 0.62))

        sc.add_box("Ground", (0, 0, -0.5), (240, 240, 1.0), earth_dark, bevel=0.0)
        sc.add_box("ChacharChowk", (0, 0, 0.25), (10.8, 13.6, 0.5), marble, bevel=0.04)
        sc.add_dome_mandapa("AmbajiMandap", (0, -0.8, 0.5), 4.8, 4.2, 2.5, marble, gold, warm_lamp_mat=None)
        sc.add_shikhara("AmbajiMain", (0, 2.6, 0.5), 1.95, 6.4, marble, gold, flag_red, tiers=11)
        for sx in (-2.7, 2.7):
            sc.add_shikhara(f"AmbajiSide_{sx}", (sx, 2.3, 0.5), 0.90, 3.6, marble, gold, flag_red, tiers=6, with_turrets=False)

        # Open golden torana pillars framing the inner sanctum darkness cleanly
        sc.add_box("SanctumArchL", (-1.5, -3.5, 1.8), (0.36, 0.45, 2.6), marble)
        sc.add_box("SanctumArchR", (1.5, -3.5, 1.8), (0.36, 0.45, 2.6), marble)
        sc.add_box("SanctumArchTop", (0.0, -3.5, 3.25), (3.4, 0.55, 0.48), gold)
        sc.add_box("SanctumBackdrop", (0.0, 0.5, 1.8), (2.4, 0.2, 2.4), sanctum_dark, bevel=0.0)

        pt = bpy.data.lights.new("SanctumGlow", type="POINT")
        pt.energy = 280.0
        pt.color = (1.0, 0.72, 0.22)
        p_obj = bpy.data.objects.new("SanctumGlow", pt)
        p_obj.location = (0.0, -4.4, 2.2)
        scene.collection.objects.link(p_obj)

        cam, target = sc.add_camera_rig("CamAmbaji", lens_mm=30.0)
        sc.keyframe_bezier(target, "location", 1, (0.0, 0.8, 3.6))
        sc.keyframe_bezier(cam, "location", 1, (0.0, -16.8, 5.4))
        sc.keyframe_bezier(target, "location", frame_end, (0.0, -0.5, 2.5))
        sc.keyframe_bezier(cam, "location", frame_end, (0.0, -11.2, 3.4))

    sc.smooth_all_fcurves()
    sc.configure_render(scene, frame_end=frame_end, samples=samples, output_dir=OUT_BASE / plate_name)
    return plate_name


def encode_plate_to_mp4(plate_name: str, fps: int = 30) -> Path:
    frames_dir = OUT_BASE / plate_name
    mp4_path = OUT_BASE / f"{plate_name}.mp4"
    cmd = [
        "ffmpeg",
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-framerate",
        str(fps),
        "-i",
        str(frames_dir / "frame_%04d.png"),
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-crf",
        "17",
        "-preset",
        "fast",
        str(mp4_path),
    ]
    res = subprocess.run(cmd, text=True, capture_output=True)
    if res.returncode != 0:
        raise RuntimeError(f"FFmpeg encode failed for {plate_name}: {res.stderr}")
    # Clean up raw PNG sequence once MP4 is verified so disk stays clean
    if mp4_path.exists() and mp4_path.stat().st_size > 10000:
        for png in frames_dir.glob("frame_*.png"):
            png.unlink()
    return mp4_path


def build_plate_scene(plate_num: int, samples: int) -> tuple[str, int]:
    if plate_num == 1:
        name = build_gujarat_terrain_scene(samples=samples, frame_end=90, mode="hook")
        return name, 90
    if plate_num == 8:
        name = build_gujarat_terrain_scene(samples=samples, frame_end=75, mode="loop")
        return name, 75
    name = build_temple_plate(plate_num, samples=samples)
    return name, bpy.context.scene.frame_end


def render_single(plate_num: int, samples: int) -> None:
    name, _ = build_plate_scene(plate_num, samples)
    bpy.ops.render.render(animation=True)
    mp4 = encode_plate_to_mp4(name)
    print(f"Rendered plate {plate_num}: {mp4}")


def render_previews(samples: int) -> None:
    prev_dir = OUT_BASE / "_previews"
    prev_dir.mkdir(parents=True, exist_ok=True)
    for p in range(1, 9):
        name, fend = build_plate_scene(p, samples)
        mid = max(1, fend // 2)
        bpy.context.scene.frame_set(mid)
        bpy.context.scene.render.filepath = str(prev_dir / f"{name}_mid.png")
        bpy.ops.render.render(write_still=True)
        if p == 6:
            bpy.context.scene.frame_set(fend)
            bpy.context.scene.render.filepath = str(prev_dir / f"{name}_end.png")
            bpy.ops.render.render(write_still=True)
    print(f"Saved preview keyframes to {prev_dir}")


def main() -> None:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--plate", type=int, help="Render single plate (1-8)")
    parser.add_argument("--plates", type=int, nargs="+", help="Render specific plate numbers")
    parser.add_argument("--all", action="store_true", help="Render all 8 plates")
    parser.add_argument("--preview", action="store_true", help="Render 1 midpoint keyframe per plate")
    parser.add_argument("--samples", type=int, default=10, help="EEVEE samples")
    args = parser.parse_args(argv)

    if args.preview:
        render_previews(args.samples)
    elif args.all:
        for p in range(1, 9):
            render_single(p, args.samples)
    elif args.plates:
        for p in args.plates:
            render_single(p, args.samples)
    elif args.plate:
        render_single(args.plate, args.samples)
    else:
        raise SystemExit("Pass --preview, --plate N, or --all")


if __name__ == "__main__":
    main()
