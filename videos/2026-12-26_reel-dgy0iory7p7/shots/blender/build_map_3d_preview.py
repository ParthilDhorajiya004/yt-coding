"""Blender 5.3 raised-relief Gujarat + neighboring states terrain preview (real GeoJSON + Poly Haven HDRI)."""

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

import scene_common as sc

# Exact GPS coordinates of the 6 sacred Shakti Dhams (lon, lat)
DHAMS = [
    ("6_madh", 68.948, 23.541),
    ("5_khodal", 70.664, 21.741),
    ("4_bahuchar", 72.036, 23.495),
    ("3_harsiddhi", 69.373, 21.842),
    ("2_pavagadh", 73.504, 22.463),
    ("1_ambaji", 72.852, 24.331),
]


def lonlat_to_xy(lon: float, lat: float) -> tuple[float, float]:
    # Center Gujarat cleanly inside 9:16 portrait frame
    return ((lon - 71.15) * 2.15, (lat - 22.35) * 2.45)


def setup_world_and_fog(scene: bpy.types.Scene, hdr_path: Path) -> None:
    world = bpy.data.worlds.new("GujaratDuskWorld")
    scene.world = world
    nt = world.node_tree
    nt.nodes.clear()
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Strength"].default_value = 0.35
    out = nt.nodes.new("ShaderNodeOutputWorld")
    if hdr_path.exists():
        env = nt.nodes.new("ShaderNodeTexEnvironment")
        env.image = bpy.data.images.load(str(hdr_path))
        nt.links.new(env.outputs["Color"], bg.inputs["Color"])
    else:
        bg.inputs["Color"].default_value = (0.015, 0.024, 0.048, 1.0)
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])


def make_geojson_mesh(name: str, rings_lonlat: list, z_height: float, step_max: int, mat: bpy.types.Material, thickness: float) -> list[bpy.types.Object]:
    created: list[bpy.types.Object] = []
    for idx, outer in enumerate(rings_lonlat):
        if len(outer) < 10:
            continue
        bm = bmesh.new()
        step = max(1, len(outer) // step_max)
        pts = outer[::step]
        verts = [bm.verts.new((*lonlat_to_xy(p[0], p[1]), z_height)) for p in pts[:-1]]
        if len(verts) < 3:
            bm.free()
            continue
        bm.faces.new(verts)
        bmesh.ops.triangle_fill(bm, edges=bm.edges[:], use_beauty=True)

        mesh = bpy.data.meshes.new(f"{name}_{idx}")
        bm.to_mesh(mesh)
        bm.free()

        obj = bpy.data.objects.new(f"{name}_{idx}", mesh)
        bpy.context.scene.collection.objects.link(obj)
        sc.assign_mat(obj, mat)

        solid = obj.modifiers.new("Solidify", "SOLIDIFY")
        solid.thickness = thickness
        solid.offset = 1.0

        bev = obj.modifiers.new("Bevel", "BEVEL")
        bev.width = 0.03
        bev.segments = 2
        created.append(obj)
    return created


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


def build_geography() -> None:
    geo_path = PROJ_DIR / "assets" / "data" / "india_states.geojson"
    world_path = PROJ_DIR / "assets" / "data" / "world-50m.json"
    data = json.loads(geo_path.read_text(encoding="utf-8"))

    # Neighboring Indian states & Sindh/Pakistan as muted dark slate terrain!
    land_mat = sc.make_pbr_mat("AdjacentLand", (0.045, 0.058, 0.085, 1.0), roughness=0.88, metallic=0.05)

    if world_path.exists():
        pak_outers = _decode_topo_country(world_path, "Pakistan")
        make_geojson_mesh("Neighbor_Pakistan", pak_outers, z_height=-0.03, step_max=220, mat=land_mat, thickness=0.20)

    # Gujarat raised golden-sandstone relief material
    guj_mat = bpy.data.materials.new("GujaratGoldRelief")
    nt = guj_mat.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    bsdf.inputs["Roughness"].default_value = 0.52
    bsdf.inputs["Metallic"].default_value = 0.18
    tc = nt.nodes.new("ShaderNodeTexCoord")
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 7.5
    noise.inputs["Detail"].default_value = 10.0
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.22
    ramp.color_ramp.elements[0].color = (0.42, 0.27, 0.12, 1.0)
    ramp.color_ramp.elements[1].position = 0.82
    ramp.color_ramp.elements[1].color = (0.86, 0.62, 0.26, 1.0)
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.30
    nt.links.new(tc.outputs["Object"], noise.inputs["Vector"])
    nt.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    neighbor_names = {"rajasthan", "madhya pradesh", "maharashtra", "dadra and nagar haveli", "daman and diu"}
    for feat in data.get("features", []):
        props = feat.get("properties", {})
        sname = (props.get("NAME_1") or "").strip().lower()
        geom = feat.get("geometry") or {}
        polys = geom.get("coordinates", []) if geom.get("type") == "MultiPolygon" else [geom.get("coordinates", [])]
        outers = [poly[0] for poly in polys if poly]
        if sname == "gujarat":
            make_geojson_mesh("GujaratHero", outers, z_height=0.0, step_max=480, mat=guj_mat, thickness=0.45)
        elif sname in neighbor_names:
            make_geojson_mesh(f"Neighbor_{sname}", outers, z_height=-0.02, step_max=220, mat=land_mat, thickness=0.22)


def build_ocean() -> None:
    bpy.ops.mesh.primitive_plane_add(size=180.0, location=(0.0, 0.0, -0.06))
    sea = bpy.context.active_object
    sea.name = "ArabianSea"
    mat = bpy.data.materials.new("ArabianSeaDeep")
    nt = mat.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (0.010, 0.026, 0.068, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.32
    bsdf.inputs["Metallic"].default_value = 0.15

    tex = nt.nodes.new("ShaderNodeTexNoise")
    tex.inputs["Scale"].default_value = 18.0
    tex.inputs["Detail"].default_value = 7.0
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.10
    nt.links.new(tex.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    sc.assign_mat(sea, mat)


def add_pins_and_arcs() -> None:
    gold_beacon = sc.make_pbr_mat(
        "BeaconAmber",
        (1.0, 0.62, 0.10, 1.0),
        roughness=0.18,
        metallic=0.75,
        emission=(1.0, 0.48, 0.08, 1.0),
        emission_strength=4.5,
    )
    hero_ambaji = sc.make_pbr_mat(
        "HeroAmbajiBeacon",
        (1.0, 0.16, 0.22, 1.0),
        roughness=0.15,
        emission=(1.0, 0.18, 0.22, 1.0),
        emission_strength=6.5,
    )
    ring_gold = sc.make_pbr_mat("HaloGold", (1.0, 0.72, 0.22, 1.0), roughness=0.22, metallic=0.92)
    arc_mat = sc.make_pbr_mat(
        "RouteGlow",
        (1.0, 0.72, 0.28, 1.0),
        roughness=0.3,
        emission=(1.0, 0.60, 0.18, 1.0),
        emission_strength=2.2,
    )

    coords_3d = []
    for name, lon, lat in DHAMS:
        x, y = lonlat_to_xy(lon, lat)
        coords_3d.append((x, y, 0.56))
        is_hero = name == "1_ambaji"
        mat_orb = hero_ambaji if is_hero else gold_beacon

        # Ground halo bezel ring on the raised state
        bpy.ops.mesh.primitive_torus_add(
            major_radius=0.34 if is_hero else 0.26,
            minor_radius=0.032,
            location=(x, y, 0.46),
        )
        sc.assign_mat(bpy.context.active_object, ring_gold)

        # Glowing beacon spire + crystal orb
        bpy.ops.mesh.primitive_cylinder_add(radius=0.04, depth=0.52 if is_hero else 0.38, location=(x, y, 0.65))
        sc.assign_mat(bpy.context.active_object, mat_orb)

        bpy.ops.mesh.primitive_uv_sphere_add(
            radius=0.22 if is_hero else 0.16,
            location=(x, y, 0.96 if is_hero else 0.84),
        )
        orb = bpy.context.active_object
        sc.shade_smooth(orb)
        sc.assign_mat(orb, mat_orb)

    # Note: In full animation transitions, active gold parabolic arcs trace one leg per cut so paths stay uncluttered!


def enable_bloom(scene: bpy.types.Scene) -> None:
    # Blender 5.3 changed CompositorNodeGlare sockets; keep look-dev clean with emission halos + EEVEE AgX
    return


def main() -> None:
    sc.clear_scene()
    scene = bpy.context.scene
    hdr = PROJ_DIR / "assets" / "polyhaven" / "camdeboo_road" / "camdeboo_road_2k.hdr"
    setup_world_and_fog(scene, hdr)
    sc.configure_render(scene, width=540, height=960, fps=30, frame_end=1, samples=16)

    # Golden sunset sun + subtle soft top fill (without specular rectangle reflection on water)
    sun_data = bpy.data.lights.new("GoldenSun", type="SUN")
    sun_data.energy = 4.6
    sun_data.color = (1.0, 0.80, 0.48)
    sun_data.angle = math.radians(4.0)
    sun_obj = bpy.data.objects.new("GoldenSun", sun_data)
    scene.collection.objects.link(sun_obj)
    sun_obj.rotation_euler = (math.radians(54.0), math.radians(10.0), math.radians(-42.0))

    fill_data = bpy.data.lights.new("SoftSkyFill", type="SUN")
    fill_data.energy = 0.85
    fill_data.color = (0.38, 0.62, 1.0)
    fill_data.angle = math.radians(35.0)
    fill_obj = bpy.data.objects.new("SoftSkyFill", fill_data)
    scene.collection.objects.link(fill_obj)
    fill_obj.rotation_euler = (math.radians(-40.0), 0.0, math.radians(140.0))

    build_ocean()
    build_geography()
    add_pins_and_arcs()
    enable_bloom(scene)

    cam, tgt = sc.add_camera_rig("HeroMapCam", lens_mm=34.0, dof_fstop=8.0)
    tgt.location = (0.0, 0.35, 0.4)
    cam.location = (-1.8, -21.0, 20.5)

    out_png = PROJ_DIR / "research" / "map_3d_preview.png"
    scene.render.filepath = str(out_png)
    bpy.ops.render.render(write_still=True)
    print("RENDERED_3D_MAP_PREVIEW_V2:", out_png)


if __name__ == "__main__":
    main()
