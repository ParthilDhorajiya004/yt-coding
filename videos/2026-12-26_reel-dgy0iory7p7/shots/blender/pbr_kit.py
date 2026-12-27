"""Shared Cycles PBR material kit, Poly Haven tri-planar loader, and Maru-Gurjara architectural helpers."""

from __future__ import annotations

import math
import os
import time
from pathlib import Path

import bmesh
import bpy
import mathutils


def reset_cycles_scene(
    proj_dir: Path,
    hdr_name: str,
    hdr_strength: float = 0.85,
    hdr_rot_z_deg: float = 0.0,
    width: int = 1080,
    height: int = 1920,
    samples: int = 96,
    fps: int = 30,
) -> bpy.types.Scene:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"

    prefs = bpy.context.preferences.addons["cycles"].preferences
    prefs.compute_device_type = "CUDA"
    prefs.get_devices()
    has_cuda = False
    for dev in prefs.devices:
        use_it = dev.type == "CUDA"
        dev.use = use_it
        if use_it:
            has_cuda = True
    scene.cycles.device = "GPU" if has_cuda else "CPU"
    scene.cycles.samples = samples
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.035
    scene.cycles.use_denoising = True
    if hasattr(scene.cycles, "denoiser"):
        scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.max_bounces = 4
    scene.cycles.diffuse_bounces = 2
    scene.cycles.glossy_bounces = 2
    scene.cycles.transmission_bounces = 2
    scene.cycles.volume_bounces = 0
    scene.cycles.sample_clamp_indirect = 6.0

    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.resolution_percentage = 100
    scene.render.fps = fps
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"

    vt_items = [i.identifier for i in bpy.types.ColorManagedViewSettings.bl_rna.properties["view_transform"].enum_items]
    scene.view_settings.view_transform = "AgX" if "AgX" in vt_items else "Filmic"
    look_items = [i.identifier for i in bpy.types.ColorManagedViewSettings.bl_rna.properties["look"].enum_items]
    scene.view_settings.look = "AgX - Medium High Contrast" if "AgX - Medium High Contrast" in look_items else "None"
    scene.view_settings.exposure = 0.15

    # World HDRI (skip loading HDR files if hdr_name is "physical")
    hdr_files = [] if hdr_name == "physical" else (
        list((proj_dir / "assets" / "polyhaven" / hdr_name).glob("*.hdr"))
        + list((proj_dir / "assets" / "polyhaven" / hdr_name).glob("*.exr"))
    )
    world = bpy.data.worlds.new("SkyHDRI")
    scene.world = world
    nt = world.node_tree
    nt.nodes.clear()
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Strength"].default_value = hdr_strength
    out = nt.nodes.new("ShaderNodeOutputWorld")
    if hdr_files:
        tc = nt.nodes.new("ShaderNodeTexCoord")
        mp = nt.nodes.new("ShaderNodeMapping")
        mp.inputs["Rotation"].default_value = (0.0, 0.0, math.radians(hdr_rot_z_deg))
        env = nt.nodes.new("ShaderNodeTexEnvironment")
        env.image = bpy.data.images.load(str(hdr_files[0]))
        nt.links.new(tc.outputs["Generated"], mp.inputs["Vector"])
        nt.links.new(mp.outputs["Vector"], env.inputs["Vector"])
        nt.links.new(env.outputs["Color"], bg.inputs["Color"])
    else:
        bg.inputs["Color"].default_value = (0.04, 0.07, 0.14, 1.0)
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])
    return scene


def _find_map(tex_dir: Path, token: str) -> Path | None:
    for ext in ("jpg", "png", "exr"):
        hits = list(tex_dir.glob(f"*_{token}_*.{ext}")) + list(tex_dir.glob(f"*{token}*.{ext}"))
        if hits:
            return hits[0]
    return None


def make_polyhaven_pbr(
    name: str,
    tex_dir: Path,
    scale: float = 0.45,
    tint: tuple[float, float, float] | None = None,
    tint_mix: float = 0.35,
    ao_dirt: float = 0.45,
    rough_bias: float = 0.0,
    bump_strength: float = 0.25,
) -> bpy.types.Material:
    """Create a tri-planar (BOX) Cycles PBR material from Poly Haven maps with AO crevice grime."""
    mat = bpy.data.materials.new(name=name)
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (scale, scale, scale)
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])

    diff_path = _find_map(tex_dir, "diff")
    rough_path = _find_map(tex_dir, "rough")
    disp_path = _find_map(tex_dir, "disp")
    ao_path = _find_map(tex_dir, "ao")

    def _box_img(path: Path, is_color: bool):
        n = nt.nodes.new("ShaderNodeTexImage")
        n.image = bpy.data.images.load(str(path))
        n.image.colorspace_settings.name = "sRGB" if is_color else "Non-Color"
        n.projection = "BOX"
        n.projection_blend = 0.25
        nt.links.new(mp.outputs["Vector"], n.inputs["Vector"])
        return n

    # Color chain: Diffuse -> optional tint -> AO & geometry crevice darkening
    if diff_path:
        diff_n = _box_img(diff_path, True)
        color_sock = diff_n.outputs["Color"]
    else:
        rgb = nt.nodes.new("ShaderNodeRGB")
        rgb.outputs[0].default_value = (0.78, 0.72, 0.65, 1.0)
        color_sock = rgb.outputs[0]

    if tint is not None and tint_mix > 0:
        mix_t = nt.nodes.new("ShaderNodeMix")
        mix_t.data_type = "RGBA"
        mix_t.blend_type = "MULTIPLY"
        mix_t.inputs["Factor"].default_value = tint_mix
        mix_t.inputs["B"].default_value = (*tint, 1.0)
        nt.links.new(color_sock, mix_t.inputs["A"])
        color_sock = mix_t.outputs["Result"]

    # Real crevice weathering using Ambient Occlusion node + Poly Haven AO map
    ao_node = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao_node.samples = 4
    ao_node.only_local = True
    ao_node.inputs["Distance"].default_value = 0.85
    nt.links.new(color_sock, ao_node.inputs["Color"])

    dirt_ramp = nt.nodes.new("ShaderNodeValToRGB")
    dirt_ramp.color_ramp.elements[0].position = 0.25
    dirt_ramp.color_ramp.elements[0].color = (0.38, 0.30, 0.22, 1.0)
    dirt_ramp.color_ramp.elements[1].position = 0.92
    dirt_ramp.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)
    nt.links.new(ao_node.outputs["AO"], dirt_ramp.inputs["Fac"])

    mix_dirt = nt.nodes.new("ShaderNodeMix")
    mix_dirt.data_type = "RGBA"
    mix_dirt.blend_type = "MULTIPLY"
    mix_dirt.inputs["Factor"].default_value = ao_dirt
    nt.links.new(color_sock, mix_dirt.inputs["A"])
    nt.links.new(dirt_ramp.outputs["Color"], mix_dirt.inputs["B"])
    final_col = mix_dirt.outputs["Result"]

    if ao_path:
        ao_img = _box_img(ao_path, False)
        mix_ao = nt.nodes.new("ShaderNodeMix")
        mix_ao.data_type = "RGBA"
        mix_ao.blend_type = "MULTIPLY"
        mix_ao.inputs["Factor"].default_value = 0.55
        nt.links.new(final_col, mix_ao.inputs["A"])
        nt.links.new(ao_img.outputs["Color"], mix_ao.inputs["B"])
        final_col = mix_ao.outputs["Result"]

    nt.links.new(final_col, bsdf.inputs["Base Color"])

    if rough_path:
        r_n = _box_img(rough_path, False)
        if abs(rough_bias) > 0.001:
            math_r = nt.nodes.new("ShaderNodeMath")
            math_r.operation = "ADD"
            math_r.use_clamp = True
            math_r.inputs[1].default_value = rough_bias
            nt.links.new(r_n.outputs["Color"], math_r.inputs[0])
            nt.links.new(math_r.outputs["Value"], bsdf.inputs["Roughness"])
        else:
            nt.links.new(r_n.outputs["Color"], bsdf.inputs["Roughness"])
    else:
        bsdf.inputs["Roughness"].default_value = 0.55

    # Combine fine micro-noise + Poly Haven height map for crisp oblique stone relief
    noise_micro = nt.nodes.new("ShaderNodeTexNoise")
    noise_micro.inputs["Scale"].default_value = 18.0
    noise_micro.inputs["Detail"].default_value = 8.0
    nt.links.new(tc.outputs["Object"], noise_micro.inputs["Vector"])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = bump_strength
    bump.inputs["Distance"].default_value = 0.03
    if disp_path:
        d_n = _box_img(disp_path, False)
        mix_h = nt.nodes.new("ShaderNodeMath")
        mix_h.operation = "MULTIPLY_ADD"
        mix_h.inputs[1].default_value = 0.85
        nt.links.new(d_n.outputs["Color"], mix_h.inputs[0])
        nt.links.new(noise_micro.outputs["Fac"], mix_h.inputs[2])
        nt.links.new(mix_h.outputs["Value"], bump.inputs["Height"])
    else:
        nt.links.new(noise_micro.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    return mat


def make_beaten_gold_mat(name: str = "SuvarnaGold24K") -> bpy.types.Material:
    """Hammered 24K temple gold foil shader with dark antique bronze tarnish in deep carvings."""
    mat = bpy.data.materials.new(name=name)
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Metallic"].default_value = 1.0
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    noise_h = nt.nodes.new("ShaderNodeTexNoise")
    noise_h.inputs["Scale"].default_value = 26.0
    noise_h.inputs["Detail"].default_value = 9.0
    noise_h.inputs["Roughness"].default_value = 0.65
    nt.links.new(tc.outputs["Object"], noise_h.inputs["Vector"])

    # AO crevice darkening so carved tiers shine gold on ribs and aged bronze inside grooves
    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.samples = 4
    ao.only_local = True
    ao.inputs["Distance"].default_value = 0.65

    ramp_col = nt.nodes.new("ShaderNodeValToRGB")
    ramp_col.color_ramp.elements[0].position = 0.22
    ramp_col.color_ramp.elements[0].color = (0.34, 0.16, 0.02, 1.0)
    ramp_col.color_ramp.elements[1].position = 0.78
    ramp_col.color_ramp.elements[1].color = (0.94, 0.58, 0.09, 1.0)
    nt.links.new(ao.outputs["AO"], ramp_col.inputs["Fac"])
    nt.links.new(ramp_col.outputs["Color"], bsdf.inputs["Base Color"])

    ramp_r = nt.nodes.new("ShaderNodeValToRGB")
    ramp_r.color_ramp.elements[0].position = 0.2
    ramp_r.color_ramp.elements[0].color = (0.18, 0.18, 0.18, 1.0)
    ramp_r.color_ramp.elements[1].position = 0.85
    ramp_r.color_ramp.elements[1].color = (0.36, 0.36, 0.36, 1.0)
    nt.links.new(noise_h.outputs["Fac"], ramp_r.inputs["Fac"])
    nt.links.new(ramp_r.outputs["Color"], bsdf.inputs["Roughness"])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.14
    bump.inputs["Distance"].default_value = 0.015
    nt.links.new(noise_h.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def make_silk_flag_mat(name: str = "CrimsonDhwaja", color: tuple[float, float, float] = (0.62, 0.02, 0.04)) -> bpy.types.Material:
    mat = bpy.data.materials.new(name=name)
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.68
    if "Sheen Weight" in bsdf.inputs:
        bsdf.inputs["Sheen Weight"].default_value = 0.65
    if "Subsurface Weight" in bsdf.inputs:
        bsdf.inputs["Subsurface Weight"].default_value = 0.18
    return mat


def make_emissive_mat(name: str, color: tuple[float, float, float], strength: float) -> bpy.types.Material:
    mat = bpy.data.materials.new(name=name)
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Emission Color"].default_value = (*color, 1.0)
    bsdf.inputs["Emission Strength"].default_value = strength
    bsdf.inputs["Roughness"].default_value = 0.2
    return mat


def assign_mat(obj: bpy.types.Object, mat: bpy.types.Material) -> None:
    if obj.data.materials:
        obj.data.materials[0] = mat
    else:
        obj.data.materials.append(mat)


def link_obj(obj: bpy.types.Object) -> bpy.types.Object:
    bpy.context.scene.collection.objects.link(obj)
    return obj


def shade_smooth(obj: bpy.types.Object) -> None:
    if obj.type == "MESH" and obj.data:
        for p in obj.data.polygons:
            p.use_smooth = True


def build_pancharatha_shikhara(
    name: str,
    center: tuple[float, float, float],
    base_half: float,
    height: float,
    levels: int,
    mat: bpy.types.Material,
    taper_power: float = 1.55,
    top_ratio: float = 0.22,
    urushringa_layers: int = 3,
    include_lower_wall: bool = False,
) -> list[bpy.types.Object]:
    """Build a realistic curved Nagara/Maru-Gurjara pancharatha shikhara with urushringa sub-spires."""
    cx, cy, cz = center
    objs: list[bpy.types.Object] = []

    def ratha_ring_pts(r: float) -> list[tuple[float, float]]:
        # Authentic stepped cruciform pancharatha cross-section (20-vertex stepped footprint per ring)
        a = r
        b = r * 0.78
        c = r * 0.50
        d = r * 0.30
        pts = [
            (d, a), (c, a * 0.92), (c, b * 1.02), (b, b), (a * 0.92, c), (a, c),
            (a, d), (a, -d), (a, -c), (a * 0.92, -c), (b, -b), (c, -b * 1.02),
            (c, -a * 0.92), (d, -a), (-d, -a), (-c, -a * 0.92), (-c, -b * 1.02),
            (-b, -b), (-a * 0.92, -c), (-a, -c), (-a, -d), (-a, d), (-a, c),
            (-a * 0.92, c), (-b, b), (-c, b * 1.02), (-c, a * 0.92), (-d, a),
        ]
        return pts

    bm = bmesh.new()
    rings = []
    for i in range(levels + 1):
        t = i / levels
        # Slight stepped horizontal bhumi moldings every 3rd ring for crisp horizontal light-catching flutes
        scallop = 0.945 if (i % 3 == 2 and 0 < i < levels) else 1.0
        scale = (1.0 - (1.0 - top_ratio) * (t ** taper_power)) * scallop
        z = cz + t * height
        ring_v = [bm.verts.new((cx + px, cy + py, z)) for (px, py) in ratha_ring_pts(base_half * scale)]
        rings.append(ring_v)

    for i in range(levels):
        r0, r1 = rings[i], rings[i + 1]
        n = len(r0)
        for j in range(n):
            nj = (j + 1) % n
            bm.faces.new((r0[j], r0[nj], r1[nj], r1[j]))
    bm.faces.new(list(reversed(rings[0])))
    bm.faces.new(rings[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])

    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    main_obj = link_obj(bpy.data.objects.new(name, mesh))
    bev_m = main_obj.modifiers.new("RibBevel", "BEVEL")
    bev_m.width = 0.035
    bev_m.segments = 1
    assign_mat(main_obj, mat)
    objs.append(main_obj)

    # Subsidiary Urushringa miniature spires clustered along the 4 cardinal bhadra ribs
    for layer in range(urushringa_layers):
        t_pos = 0.08 + layer * 0.16
        sub_z = cz + t_pos * height
        parent_r = base_half * (1.0 - (1.0 - top_ratio) * (t_pos ** taper_power))
        sub_half = parent_r * (0.36 - layer * 0.04)
        sub_h = height * (0.34 - layer * 0.06)
        offset = parent_r * 0.78
        for side_i, (dx, dy) in enumerate(((offset, 0), (-offset, 0), (0, offset), (0, -offset))):
            sub_objs = build_pancharatha_shikhara(
                f"{name}_Uru_{layer}_{side_i}",
                (cx + dx, cy + dy, sub_z),
                sub_half,
                sub_h,
                levels=14,
                mat=mat,
                taper_power=1.5,
                top_ratio=0.18,
                urushringa_layers=0,
            )
            objs.extend(sub_objs)

    # Carved bhumi-amalaka corner ribs tucked snugly along shikhara shoulders
    if urushringa_layers > 0:
        for k in range(4, levels - 3, 5):
            t = k / levels
            r_k = base_half * (1.0 - (1.0 - top_ratio) * (t ** taper_power))
            z_k = cz + t * height
            for cx_s, cy_s in ((1, 1), (-1, 1), (-1, -1), (1, -1)):
                d_obj = build_lathe(
                    f"{name}_Bhumi_{k}_{cx_s}_{cy_s}",
                    [(r_k * 0.08, -0.14), (r_k * 0.13, 0.0), (r_k * 0.08, 0.14)],
                    (cx + cx_s * r_k * 0.72, cy + cy_s * r_k * 0.72, z_k),
                    segments=18,
                    mat=mat,
                    flute_depth=0.12,
                )
                objs.append(d_obj)

    return objs


def build_lathe(
    name: str,
    profile_rz: list[tuple[float, float]],
    location: tuple[float, float, float],
    segments: int,
    mat: bpy.types.Material,
    flute_depth: float = 0.0,
) -> bpy.types.Object:
    """Revolve a radial (radius, z) silhouette cleanly into an ornate Amalaka, Kalash, or pillar."""
    bm = bmesh.new()
    rings = []
    for r, z in profile_rz:
        ring = []
        for s in range(segments):
            ang = (2.0 * math.pi * s) / segments
            flute = 1.0 + (flute_depth * math.cos(segments * 0.5 * ang) if flute_depth > 0 else 0.0)
            rr = max(0.002, r * flute)
            ring.append(bm.verts.new((rr * math.cos(ang), rr * math.sin(ang), z)))
        rings.append(ring)

    for i in range(len(rings) - 1):
        r0, r1 = rings[i], rings[i + 1]
        for s in range(segments):
            ns = (s + 1) % segments
            bm.faces.new((r0[s], r0[ns], r1[ns], r1[s]))
    bm.faces.new(list(reversed(rings[0])))
    bm.faces.new(rings[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])

    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = link_obj(bpy.data.objects.new(name, mesh))
    obj.location = location
    shade_smooth(obj)
    assign_mat(obj, mat)
    return obj


def add_temple_pillar(name: str, x: float, y: float, z0: float, height: float, radius: float, mat: bpy.types.Material) -> bpy.types.Object:
    prof = [
        (radius * 1.45, 0.0),
        (radius * 1.45, height * 0.10),
        (radius * 1.15, height * 0.16),
        (radius * 0.92, height * 0.22),
        (radius * 0.88, height * 0.45),
        (radius * 1.12, height * 0.52),
        (radius * 0.85, height * 0.58),
        (radius * 0.80, height * 0.82),
        (radius * 1.25, height * 0.90),
        (radius * 1.55, height * 0.96),
        (radius * 1.55, height),
    ]
    return build_lathe(name, prof, (x, y, z0), segments=16, mat=mat)


def add_kalash_spire_top(name: str, center_xy: tuple[float, float], z_top: float, scale: float, gold_mat: bpy.types.Material, flag_mat: bpy.types.Material) -> None:
    """Add ribbed Amalaka + golden Kalash urn + Trishul finial + wind-rippled crimson Dhwaja flag."""
    cx, cy = center_xy
    # Fluted Amalaka wheel
    amalaka_prof = [
        (1.65 * scale, 0.0),
        (2.15 * scale, 0.28 * scale),
        (2.28 * scale, 0.52 * scale),
        (2.05 * scale, 0.78 * scale),
        (1.25 * scale, 0.96 * scale),
    ]
    build_lathe(f"{name}_Amalaka", amalaka_prof, (cx, cy, z_top), segments=48, mat=gold_mat, flute_depth=0.14)

    # Stacked Sacred Kalash + Finial needle
    kalash_prof = [
        (1.15 * scale, 0.96 * scale),
        (0.75 * scale, 1.28 * scale),
        (1.18 * scale, 1.65 * scale),
        (1.24 * scale, 2.05 * scale),
        (0.68 * scale, 2.48 * scale),
        (0.32 * scale, 2.75 * scale),
        (0.54 * scale, 2.98 * scale),
        (0.22 * scale, 3.28 * scale),
        (0.08 * scale, 3.90 * scale),
        (0.035 * scale, 7.40 * scale),
    ]
    build_lathe(f"{name}_Kalash", kalash_prof, (cx, cy, z_top), segments=28, mat=gold_mat)

    # Rippled Triangular Dhwaja Flag blowing crisply in wind
    bm = bmesh.new()
    cols, rows = 18, 6
    flag_len = 5.4 * scale
    flag_h = 2.0 * scale
    z_flag_top = z_top + 7.1 * scale
    grid = []
    for r in range(rows):
        v = r / (rows - 1)
        row_v = []
        for c in range(cols):
            u = c / (cols - 1)
            x = cx + u * flag_len
            y = cy + math.sin(u * 4.5 + 0.6) * 0.42 * scale * (0.2 + u)
            h_taper = (1.0 - 0.85 * u) * flag_h
            z = z_flag_top - v * h_taper + math.sin(u * 3.0) * 0.14 * scale
            row_v.append(bm.verts.new((x, y, z)))
        grid.append(row_v)
    for r in range(rows - 1):
        for c in range(cols - 1):
            bm.faces.new((grid[r][c], grid[r][c + 1], grid[r + 1][c + 1], grid[r + 1][c]))
    mesh = bpy.data.meshes.new(f"{name}_Dhwaja")
    bm.to_mesh(mesh)
    bm.free()
    f_obj = link_obj(bpy.data.objects.new(f"{name}_Dhwaja", mesh))
    shade_smooth(f_obj)
    assign_mat(f_obj, flag_mat)
    solid = f_obj.modifiers.new("Thick", "SOLIDIFY")
    solid.thickness = 0.025


def finalize_shot(
    scene: bpy.types.Scene,
    out_dir: Path,
    total_frames: int,
    tag: str,
    frame_start: int | None = None,
    frame_end: int | None = None,
    still_frame: int | None = None,
    blend_path: Path | None = None,
) -> float:
    """Save optional .blend file and render either one still frame or animation range."""
    out_dir.mkdir(parents=True, exist_ok=True)
    if frame_start is not None:
        scene.frame_start = frame_start
    elif os.environ.get("PROJ_FRAME_START"):
        scene.frame_start = int(os.environ["PROJ_FRAME_START"])
    if frame_end is not None:
        scene.frame_end = frame_end
    elif os.environ.get("PROJ_FRAME_END"):
        scene.frame_end = int(os.environ["PROJ_FRAME_END"])

    bpath = blend_path or (Path(os.environ["PROJ_BLEND_PATH"]) if os.environ.get("PROJ_BLEND_PATH") else None)
    if bpath is not None:
        bpath.parent.mkdir(parents=True, exist_ok=True)
        bpy.ops.wm.save_as_mainfile(filepath=str(bpath))
        print(f"SAVED_BLEND {tag} -> {bpath}")

    s_frame = still_frame
    if s_frame is None and os.environ.get("PROJ_STILL_ONLY") == "1":
        env_fr = os.environ.get("PROJ_STILL_FRAME")
        s_frame = int(env_fr) if env_fr else max(1, total_frames // 2)

    t0 = time.perf_counter()
    if s_frame is not None:
        s_frame = max(1, min(total_frames, s_frame))
        scene.frame_set(s_frame)
        still_out = out_dir / f"{tag}_still.png"
        scene.render.filepath = str(still_out)
        bpy.ops.render.render(write_still=True)
        dt = time.perf_counter() - t0
        print(f"RENDERED_STILL_{tag} frame={s_frame}/{total_frames} sec={dt:.2f} -> {still_out}")
        return dt

    scene.render.use_overwrite = False
    scene.render.filepath = str(out_dir / "frame_")
    bpy.ops.render.render(animation=True)
    dt = time.perf_counter() - t0
    print(f"RENDERED_{tag} frames={scene.frame_start}..{scene.frame_end} sec={dt:.2f} -> {out_dir}")
    return dt


def set_physical_sky(
    scene: bpy.types.Scene,
    sun_elevation_deg: float = 12.0,
    sun_rotation_deg: float = 45.0,
    strength: float = 0.36,
    air_density: float = 1.2,
    aerosol_density: float = 1.6,
    ozone_density: float = 1.4,
    sun_disc: bool = True,
    cloud_strength: float = 0.22,
    cloud_tint: tuple[float, float, float] = (1.0, 0.84, 0.68),
) -> None:
    """Configure Blender 5.3 MULTIPLE_SCATTERING sky with wispy clouds (zero HDRI buildings/pylons)."""
    world = scene.world or bpy.data.worlds.new("PhysicalSkyWorld")
    scene.world = world
    nt = world.node_tree
    nt.nodes.clear()

    sky = nt.nodes.new("ShaderNodeTexSky")
    sky.sky_type = "MULTIPLE_SCATTERING"
    sky.sun_disc = sun_disc
    sky.sun_size = math.radians(1.6)
    sky.sun_intensity = 0.55
    sky.sun_elevation = math.radians(sun_elevation_deg)
    sky.sun_rotation = math.radians(sun_rotation_deg)
    sky.air_density = air_density
    sky.aerosol_density = aerosol_density
    sky.ozone_density = ozone_density

    # Gentle high-altitude wispy cloud modulation from Noise Texture above horizon
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    ramp_h = nt.nodes.new("ShaderNodeValToRGB")
    ramp_h.color_ramp.elements[0].position = 0.04
    ramp_h.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
    ramp_h.color_ramp.elements[1].position = 0.24
    ramp_h.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)

    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (1.2, 2.8, 8.0)
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 2.6
    noise.inputs["Detail"].default_value = 6.0
    noise.inputs["Roughness"].default_value = 0.62

    ramp_c = nt.nodes.new("ShaderNodeValToRGB")
    ramp_c.color_ramp.elements[0].position = 0.48
    ramp_c.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
    ramp_c.color_ramp.elements[1].position = 0.78
    ramp_c.color_ramp.elements[1].color = (cloud_strength, cloud_strength, cloud_strength, 1.0)

    mul = nt.nodes.new("ShaderNodeMath")
    mul.operation = "MULTIPLY"

    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.blend_type = "MIX"
    mix.inputs[7].default_value = (*cloud_tint, 1.0)

    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Strength"].default_value = strength
    out = nt.nodes.new("ShaderNodeOutputWorld")

    nt.links.new(tc.outputs["Generated"], sep.inputs["Vector"])
    nt.links.new(sep.outputs["Z"], ramp_h.inputs["Fac"])
    nt.links.new(tc.outputs["Generated"], mp.inputs["Vector"])
    nt.links.new(mp.outputs["Vector"], noise.inputs["Vector"])
    nt.links.new(noise.outputs["Fac"], ramp_c.inputs["Fac"])
    nt.links.new(ramp_h.outputs["Color"], mul.inputs[0])
    nt.links.new(ramp_c.outputs["Color"], mul.inputs[1])
    nt.links.new(mul.outputs["Value"], mix.inputs[0])
    nt.links.new(sky.outputs["Color"], mix.inputs[6])
    nt.links.new(mix.outputs[2], bg.inputs["Color"])
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])


def add_mist_compositor(
    scene: bpy.types.Scene,
    start: float = 24.0,
    depth: float = 135.0,
    mist_color: tuple[float, float, float, float] = (0.76, 0.80, 0.88, 1.0),
    strength: float = 0.55,
) -> None:
    """Wire Blender 5.3 CompositorNodeTree Mist depth pass softly into output image."""
    scene.view_layers[0].use_pass_mist = True
    scene.world.mist_settings.start = start
    scene.world.mist_settings.depth = depth
    scene.world.mist_settings.falloff = "QUADRATIC"

    ng = bpy.data.node_groups.new("MistCompositor", "CompositorNodeTree")
    scene.compositing_node_group = ng
    ng.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")

    rl = ng.nodes.new("CompositorNodeRLayers")
    mul = ng.nodes.new("ShaderNodeMath")
    mul.operation = "MULTIPLY"
    mul.inputs[1].default_value = strength

    mix = ng.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.inputs[7].default_value = mist_color
    out = ng.nodes.new("NodeGroupOutput")

    ng.links.new(rl.outputs["Mist"], mul.inputs[0])
    ng.links.new(mul.outputs["Value"], mix.inputs[0])
    ng.links.new(rl.outputs["Image"], mix.inputs[6])
    ng.links.new(mix.outputs[2], out.inputs[0])


def eval_mountain_z(
    x: float,
    y: float,
    center_xy: tuple[float, float],
    plateau_r: float,
    rad_xy: tuple[float, float],
    base_z: float,
    summit_h: float,
    crag_amp: float,
    seed: float = 1.0,
) -> float:
    """Evaluate exact height of build_mountain_terrain at (x, y) for flush step/shrine placement."""
    cx, cy = center_xy
    rx, ry = rad_xy
    r = math.hypot((x - cx) / rx, (y - cy) / ry)
    slope_r = max(0.0, r - plateau_r)
    dome = summit_h * math.exp(-(slope_r**1.65) * 1.45)
    n = mathutils.noise.fractal(mathutils.Vector((x * 0.068 + seed * 3.1, y * 0.068, seed)), 0.85, 2.1, 4)
    crag = crag_amp * abs(n) * min(1.0, slope_r * 1.8)
    return base_z + dome + crag


def build_mountain_terrain(
    name: str,
    center_xy: tuple[float, float],
    span: tuple[float, float],
    plateau_r: float,
    rad_xy: tuple[float, float],
    base_z: float,
    summit_h: float,
    crag_amp: float,
    mat: bpy.types.Material,
    subdiv: int = 72,
    seed: float = 1.0,
) -> bpy.types.Object:
    """Build streak-free quad-grid sculpted mountain terrain with flat summit plateau."""
    cx, cy = center_xy
    sx, sy = span
    bm = bmesh.new()
    grid = []
    for iy in range(subdiv + 1):
        vy = iy / subdiv
        y = cy - sy * 0.5 + vy * sy
        row = []
        for ix in range(subdiv + 1):
            vx = ix / subdiv
            x = cx - sx * 0.5 + vx * sx
            z = eval_mountain_z(x, y, center_xy, plateau_r, rad_xy, base_z, summit_h, crag_amp, seed)
            row.append(bm.verts.new((x, y, z)))
        grid.append(row)

    for iy in range(subdiv):
        for ix in range(subdiv):
            bm.faces.new((grid[iy][ix], grid[iy][ix + 1], grid[iy + 1][ix + 1], grid[iy + 1][ix]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])

    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = link_obj(bpy.data.objects.new(name, mesh))
    shade_smooth(obj)
    assign_mat(obj, mat)
    return obj

