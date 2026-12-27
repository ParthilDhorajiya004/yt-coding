"""Shot 01 (Hook) & Shot 08 (CTA Loop): Blender Cycles 3D GeoJSON Gujarat Relief Flyover.

Built purely from gujarat_state.geojson + world-50m.json + Poly Haven CC0 PBR materials.
Fixes applied from still QA:
- Seamless India base landmass from world-50m.json (no state border cracks)
- Clean distance-decimated gujarat_state.geojson polygon without bevel spikes/diagonal shading bands
- Pure physical dusk sky (no Horizon props) + tall translucent golden beacon beams & sacred route arc.
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import bmesh
import bpy
import mathutils

SCRIPT_DIR = Path(__file__).resolve().parent
PROJ_DIR = SCRIPT_DIR.parent.parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import pbr_kit as pk

DHAMS = [
    ("6_madh", 68.948, 23.541),
    ("5_khodal", 70.664, 21.741),
    ("4_bahuchar", 72.036, 23.495),
    ("3_harsiddhi", 69.373, 21.842),
    ("2_pavagadh", 73.504, 22.463),
    ("1_ambaji", 72.852, 24.331),
]


def lonlat_to_xy(lon: float, lat: float) -> tuple[float, float]:
    return ((lon - 71.15) * 2.15, (lat - 22.35) * 2.45)


def _decode_topo_country(world_path: Path, target_name: str) -> list:
    data = json.loads(world_path.read_text(encoding="utf-8"))
    tr = data.get("transform")
    arcs = []
    for arc in data["arcs"]:
        x = y = 0
        pts = []
        for p in arc:
            if tr:
                x += p[0]
                y += p[1]
                pts.append((x * tr["scale"][0] + tr["translate"][0], y * tr["scale"][1] + tr["translate"][1]))
            else:
                pts.append((p[0], p[1]))
        arcs.append(pts)

    def _ring(idx_list):
        pts = []
        for i in idx_list:
            seg = arcs[i] if i >= 0 else arcs[~i][::-1]
            pts.extend(seg if not pts else seg[1:])
        return pts

    outers = []
    for g in data["objects"]["countries"]["geometries"]:
        if (g.get("properties") or {}).get("name") == target_name:
            polys = g["arcs"] if g["type"] == "MultiPolygon" else [g["arcs"]] if g["type"] == "Polygon" else []
            for poly in polys:
                if poly:
                    outers.append(_ring(poly[0]))
    return outers


def _resample_ring_xy(ring_lonlat: list, min_dist: float) -> list[tuple[float, float]]:
    pts_xy = [lonlat_to_xy(p[0], p[1]) for p in ring_lonlat]
    kept: list[tuple[float, float]] = []
    for x, y in pts_xy:
        if not kept or math.hypot(x - kept[-1][0], y - kept[-1][1]) >= min_dist:
            kept.append((x, y))
    if len(kept) > 2 and math.hypot(kept[0][0] - kept[-1][0], kept[0][1] - kept[-1][1]) < min_dist * 0.6:
        kept.pop()
    return kept


def _make_clean_slab(
    name: str,
    rings_lonlat: list,
    z0: float,
    thickness: float,
    min_dist: float,
    min_pts: int,
    mat: bpy.types.Material,
) -> None:
    for idx, outer in enumerate(rings_lonlat):
        pts = _resample_ring_xy(outer, min_dist)
        if len(pts) < min_pts:
            continue
        bm = bmesh.new()
        bot_verts = [bm.verts.new((x, y, z0)) for x, y in pts]
        top_verts = [bm.verts.new((x, y, z0 + thickness)) for x, y in pts]
        bm.faces.new(list(reversed(bot_verts)))
        bm.faces.new(top_verts)
        n = len(pts)
        for i in range(n):
            ni = (i + 1) % n
            bm.faces.new((bot_verts[i], bot_verts[ni], top_verts[ni], top_verts[i]))
        bmesh.ops.triangulate(bm, faces=bm.faces[:])
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])

        mesh = bpy.data.meshes.new(f"{name}_{idx}")
        bm.to_mesh(mesh)
        bm.free()

        obj = pk.link_obj(bpy.data.objects.new(f"{name}_{idx}", mesh))
        # Flat shading preserves crisp cartographic top facet without diagonal Gouraud streaks
        for p in obj.data.polygons:
            p.use_smooth = False
        pk.assign_mat(obj, mat)


def _make_beam_mat(name: str, color: tuple[float, float, float]) -> bpy.types.Material:
    mat = bpy.data.materials.new(name)
    nt = mat.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Emission Color"].default_value = (*color, 1.0)
    bsdf.inputs["Emission Strength"].default_value = 3.2
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = (0.62, 0.62, 0.62, 1.0)
    ramp.color_ramp.elements[1].position = 0.92
    ramp.color_ramp.elements[1].color = (0.0, 0.0, 0.0, 1.0)

    lw = nt.nodes.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.35
    ramp_edge = nt.nodes.new("ShaderNodeValToRGB")
    ramp_edge.color_ramp.elements[0].position = 0.0
    ramp_edge.color_ramp.elements[0].color = (1.0, 1.0, 1.0, 1.0)
    ramp_edge.color_ramp.elements[1].position = 0.72
    ramp_edge.color_ramp.elements[1].color = (0.0, 0.0, 0.0, 1.0)

    mul = nt.nodes.new("ShaderNodeMath")
    mul.operation = "MULTIPLY"

    nt.links.new(tc.outputs["Generated"], sep.inputs["Vector"])
    nt.links.new(sep.outputs["Z"], ramp.inputs["Fac"])
    nt.links.new(lw.outputs["Facing"], ramp_edge.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], mul.inputs[0])
    nt.links.new(ramp_edge.outputs["Color"], mul.inputs[1])
    nt.links.new(mul.outputs["Value"], bsdf.inputs["Alpha"])
    return mat


def _smooth_keyframes() -> None:
    for action in bpy.data.actions:
        if hasattr(action, "fcurves"):
            for fc in action.fcurves:
                for kp in fc.keyframe_points:
                    kp.interpolation = "BEZIER"
                    kp.handle_left_type = "AUTO_CLAMPED"
                    kp.handle_right_type = "AUTO_CLAMPED"


def build_scene(mode: str, width: int, height: int, samples: int, fps: int, out_dir: Path, frame_start: int = 1, frame_end: int | None = None) -> None:
    """Build 01_hook (camera swoop over Gujarat toward Kutch #6) or 08_cta (loop pull-back)."""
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
        sun_elevation_deg=6.0,
        sun_rotation_deg=118.0,
        strength=0.14,
        aerosol_density=1.8,
        ozone_density=2.2,
        sun_disc=False,
        cloud_strength=0.10,
        cloud_tint=(0.42, 0.50, 0.74),
    )
    scene.view_settings.exposure = 0.25
    scene.render.use_motion_blur = True
    scene.render.motion_blur_shutter = 0.35
    scene.render.use_persistent_data = True
    scene.cycles.transparent_max_bounces = 8

    guj_mat = pk.make_polyhaven_pbr(
        "GujaratRelief_GoldStone",
        ph_base / "sandstone_blocks_08",
        scale=0.35,
        tint=(0.96, 0.70, 0.30),
        tint_mix=0.58,
        ao_dirt=0.42,
        rough_bias=-0.04,
        bump_strength=0.22,
    )
    neighbor_mat = pk.make_polyhaven_pbr(
        "AdjacentMainland_Slate",
        ph_base / "rock_pitted_mossy",
        scale=0.18,
        tint=(0.06, 0.08, 0.12),
        tint_mix=0.90,
        ao_dirt=0.35,
        rough_bias=0.25,
    )
    gold_ring_mat = pk.make_beaten_gold_mat("BeaconRingGold")
    pin_glow = pk.make_emissive_mat("BeaconOrbGlow", (1.0, 0.62, 0.14), strength=7.5)
    hero_glow = pk.make_emissive_mat("AmbajiBeaconGlow", (1.0, 0.22, 0.26), strength=9.5)
    gold_beam_mat = _make_beam_mat("BeaconBeamGold", (1.0, 0.64, 0.18))
    hero_beam_mat = _make_beam_mat("BeaconBeamHero", (1.0, 0.28, 0.30))

    # Ocean plane with deep Arabian Sea blue gloss + subtle waves
    bpy.ops.mesh.primitive_plane_add(size=240.0, location=(0.0, 0.0, -0.08))
    sea = bpy.context.active_object
    sea_mat = bpy.data.materials.new("ArabianSea")
    nt = sea_mat.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (0.008, 0.025, 0.072, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.22
    bsdf.inputs["Metallic"].default_value = 0.18
    tc = nt.nodes.new("ShaderNodeTexCoord")
    tex = nt.nodes.new("ShaderNodeTexNoise")
    tex.inputs["Scale"].default_value = 18.0
    tex.inputs["Detail"].default_value = 8.0
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.10
    nt.links.new(tc.outputs["Object"], tex.inputs["Vector"])
    nt.links.new(tex.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    pk.assign_mat(sea, sea_mat)

    data_dir = PROJ_DIR / "assets" / "data"
    ind_outers = _decode_topo_country(data_dir / "world-50m.json", "India")
    pak_outers = _decode_topo_country(data_dir / "world-50m.json", "Pakistan")
    _make_clean_slab("Neighbor_India", ind_outers, z0=-0.04, thickness=0.22, min_dist=0.06, min_pts=12, mat=neighbor_mat)
    _make_clean_slab("Neighbor_Pak", pak_outers, z0=-0.05, thickness=0.20, min_dist=0.08, min_pts=12, mat=neighbor_mat)

    guj_geo = json.loads((data_dir / "gujarat_state.geojson").read_text(encoding="utf-8"))
    guj_coords = guj_geo["features"][0]["geometry"]["coordinates"]
    guj_outers = [poly[0] for poly in guj_coords if poly and len(poly[0]) > 120]
    _make_clean_slab("Gujarat_State", guj_outers, z0=0.0, thickness=0.52, min_dist=0.045, min_pts=16, mat=guj_mat)

    # Connecting sacred pilgrimage route curve ordered smoothly across Gujarat without center loop crossing
    route_order = [
        ("6_madh", 68.948, 23.541),
        ("3_harsiddhi", 69.373, 21.842),
        ("5_khodal", 70.664, 21.741),
        ("4_bahuchar", 72.036, 23.495),
        ("2_pavagadh", 73.504, 22.463),
        ("1_ambaji", 72.852, 24.331),
    ]
    curve_data = bpy.data.curves.new("DhamRoute", type="CURVE")
    curve_data.dimensions = "3D"
    curve_data.bevel_depth = 0.042
    spline = curve_data.splines.new("NURBS")
    spline.points.add(len(route_order) - 1)
    for idx, (_, lon, lat) in enumerate(route_order):
        x, y = lonlat_to_xy(lon, lat)
        spline.points[idx].co = (x, y, 0.68, 1.0)
    spline.use_endpoint_u = True
    route_obj = pk.link_obj(bpy.data.objects.new("DhamRoute", curve_data))
    pk.assign_mat(route_obj, gold_ring_mat)

    # 6 Beacon spires + gold base halos + glowing upward light beams
    for name, lon, lat in DHAMS:
        x, y = lonlat_to_xy(lon, lat)
        is_hero = name == "1_ambaji"
        b_mat = hero_glow if is_hero else pin_glow
        beam_mat = hero_beam_mat if is_hero else gold_beam_mat

        bpy.ops.mesh.primitive_torus_add(major_radius=0.40 if is_hero else 0.30, minor_radius=0.04, location=(x, y, 0.54))
        pk.assign_mat(bpy.context.active_object, gold_ring_mat)

        bpy.ops.mesh.primitive_cylinder_add(radius=0.05, depth=0.55 if is_hero else 0.42, location=(x, y, 0.80))
        pk.assign_mat(bpy.context.active_object, gold_ring_mat)

        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.22 if is_hero else 0.17, location=(x, y, 1.15 if is_hero else 1.02))
        orb = bpy.context.active_object
        pk.shade_smooth(orb)
        pk.assign_mat(orb, b_mat)

        bpy.ops.mesh.primitive_cone_add(
            vertices=24, radius1=0.14 if is_hero else 0.10, radius2=0.38 if is_hero else 0.28, depth=4.6 if is_hero else 3.6,
            location=(x, y, 0.54 + (2.3 if is_hero else 1.8)),
        )
        beam = bpy.context.active_object
        pk.shade_smooth(beam)
        pk.assign_mat(beam, beam_mat)

    sun_d = bpy.data.lights.new("GujaratSun", type="SUN")
    sun_d.energy = 4.6
    sun_d.color = (1.0, 0.78, 0.44)
    sun_d.angle = math.radians(3.5)
    sun_o = bpy.data.objects.new("GujaratSun", sun_d)
    sun_o.rotation_euler = (math.radians(52.0), math.radians(10.0), math.radians(-42.0))
    scene.collection.objects.link(sun_o)

    tgt = bpy.data.objects.new("MapCam_Target", None)
    scene.collection.objects.link(tgt)

    cam_d = bpy.data.cameras.new("MapCam")
    cam_d.lens = 32.0
    cam_d.clip_end = 400.0
    cam_d.dof.use_dof = True
    cam_d.dof.focus_object = tgt
    cam_d.dof.aperture_fstop = 7.1
    cam_o = bpy.data.objects.new("MapCam", cam_d)
    trk = cam_o.constraints.new(type="TRACK_TO")
    trk.target = tgt
    trk.track_axis = "TRACK_NEGATIVE_Z"
    trk.up_axis = "UP_Y"
    scene.camera = cam_o
    scene.collection.objects.link(cam_o)

    total_frames = int(round(3.6 * fps)) if frame_end is None else frame_end
    scene.frame_start = frame_start
    scene.frame_end = total_frames

    kutch_x, kutch_y = lonlat_to_xy(68.948, 23.541)
    if mode == "hook":
        keys = [
            (1, (-1.6, -21.5, 21.0), (0.0, 0.45, 0.5)),
            (int(total_frames * 0.55), (-2.2, -16.0, 15.0), (-0.8, 0.9, 0.5)),
            (total_frames, (kutch_x - 1.2, kutch_y - 7.0, 6.5), (kutch_x, kutch_y, 0.6)),
        ]
    else:
        amb_x, amb_y = lonlat_to_xy(72.852, 24.331)
        keys = [
            (1, (amb_x + 1.2, amb_y - 7.5, 7.2), (amb_x, amb_y, 0.6)),
            (int(total_frames * 0.55), (-0.5, -16.0, 15.5), (0.2, 0.8, 0.5)),
            (total_frames, (-1.6, -21.5, 21.0), (0.0, 0.45, 0.5)),
        ]

    for fr, cloc, tloc in keys:
        cam_o.location = cloc
        cam_o.keyframe_insert(data_path="location", frame=fr)
        tgt.location = tloc
        tgt.keyframe_insert(data_path="location", frame=fr)
    _smooth_keyframes()

    pk.finalize_shot(scene, out_dir, total_frames, f"MAP_{mode.upper()}", frame_start=frame_start, frame_end=total_frames)
