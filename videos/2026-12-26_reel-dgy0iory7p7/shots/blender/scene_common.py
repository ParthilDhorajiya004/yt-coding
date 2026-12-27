"""Shared procedural 3D Maru-Gurjara temple & terrain builders for Blender 5.3."""

from __future__ import annotations

import math
import random
from pathlib import Path

import bpy
import mathutils


def clear_scene() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)


def get_eevee_engine_id() -> str:
    enum_items = bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items
    for candidate in ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE"):
        if candidate in enum_items:
            return candidate
    return "CYCLES"


def shade_smooth(obj: bpy.types.Object) -> None:
    if obj.type != "MESH" or obj.data is None:
        return
    for poly in obj.data.polygons:
        poly.use_smooth = True


def configure_render(
    scene: bpy.types.Scene,
    width: int = 1080,
    height: int = 1920,
    fps: int = 30,
    frame_end: int = 90,
    samples: int = 16,
    output_dir: Path | None = None,
) -> None:
    scene.render.engine = get_eevee_engine_id()
    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.resolution_percentage = 100
    scene.render.fps = fps
    scene.frame_start = 1
    scene.frame_end = frame_end

    if hasattr(scene, "eevee"):
        if hasattr(scene.eevee, "taa_render_samples"):
            scene.eevee.taa_render_samples = samples
        if hasattr(scene.eevee, "use_shadows"):
            scene.eevee.use_shadows = True
        if hasattr(scene.eevee, "use_motion_blur"):
            scene.eevee.use_motion_blur = True
        if hasattr(scene.eevee, "motion_blur_shutter"):
            scene.eevee.motion_blur_shutter = 0.30

    scene.render.use_motion_blur = True
    vt_items = [i.identifier for i in bpy.types.ColorManagedViewSettings.bl_rna.properties["view_transform"].enum_items]
    scene.view_settings.view_transform = "AgX" if "AgX" in vt_items else "Filmic"
    look_items = [i.identifier for i in bpy.types.ColorManagedViewSettings.bl_rna.properties["look"].enum_items]
    scene.view_settings.look = "AgX - Medium High Contrast" if "AgX - Medium High Contrast" in look_items else ("Medium High Contrast" if "Medium High Contrast" in look_items else "None")

    if output_dir is not None:
        output_dir.mkdir(parents=True, exist_ok=True)
        scene.render.image_settings.file_format = "PNG"
        scene.render.image_settings.color_mode = "RGB"
        scene.render.filepath = str(output_dir / "frame_")


def make_pbr_mat(
    name: str,
    color: tuple[float, float, float, float],
    roughness: float = 0.65,
    metallic: float = 0.0,
    emission: tuple[float, float, float, float] | None = None,
    emission_strength: float = 0.0,
) -> bpy.types.Material:
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = color
        bsdf.inputs["Roughness"].default_value = roughness
        bsdf.inputs["Metallic"].default_value = metallic
        if emission is not None and "Emission Color" in bsdf.inputs:
            bsdf.inputs["Emission Color"].default_value = emission
        if emission_strength > 0 and "Emission Strength" in bsdf.inputs:
            bsdf.inputs["Emission Strength"].default_value = emission_strength
    return mat


def set_world_sky(
    scene: bpy.types.Scene,
    horizon_color: tuple[float, float, float],
    zenith_color: tuple[float, float, float],
    strength: float = 0.85,
) -> None:
    world = bpy.data.worlds.new("SkyWorld")
    scene.world = world
    world.use_nodes = True
    nodes = world.node_tree.nodes
    links = world.node_tree.links
    nodes.clear()

    tex_coord = nodes.new("ShaderNodeTexCoord")
    sep = nodes.new("ShaderNodeSeparateXYZ")
    ramp = nodes.new("ShaderNodeValToRGB")
    bg = nodes.new("ShaderNodeBackground")
    out = nodes.new("ShaderNodeOutputWorld")

    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = (*horizon_color, 1.0)
    ramp.color_ramp.elements[1].position = 0.42
    ramp.color_ramp.elements[1].color = (*zenith_color, 1.0)
    bg.inputs["Strength"].default_value = strength

    links.new(tex_coord.outputs["Generated"], sep.inputs["Vector"])
    links.new(sep.outputs["Z"], ramp.inputs["Fac"])
    links.new(ramp.outputs["Color"], bg.inputs["Color"])
    links.new(bg.outputs["Background"], out.inputs["Surface"])


def add_key_and_rim_lights(
    sun_energy: float = 3.4,
    sun_rot_deg: tuple[float, float, float] = (50.0, 14.0, -35.0),
    sun_color: tuple[float, float, float] = (1.0, 0.84, 0.62),
    rim_pos: tuple[float, float, float] = (-10.0, 12.0, 8.0),
    rim_energy: float = 420.0,
    rim_color: tuple[float, float, float] = (0.45, 0.68, 1.0),
) -> None:
    sun_data = bpy.data.lights.new("KeySun", type="SUN")
    sun_data.energy = sun_energy
    sun_data.color = sun_color
    sun_data.angle = math.radians(3.0)
    sun_obj = bpy.data.objects.new("KeySun", sun_data)
    bpy.context.scene.collection.objects.link(sun_obj)
    sun_obj.rotation_euler = tuple(math.radians(a) for a in sun_rot_deg)

    rim_data = bpy.data.lights.new("RimLight", type="AREA")
    rim_data.energy = rim_energy
    rim_data.color = rim_color
    rim_data.size = 12.0
    rim_obj = bpy.data.objects.new("RimLight", rim_data)
    bpy.context.scene.collection.objects.link(rim_obj)
    rim_obj.location = rim_pos
    direction = mathutils.Vector((0.0, 0.0, 1.5)) - mathutils.Vector(rim_pos)
    rim_obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


def add_camera_rig(
    name: str,
    lens_mm: float = 35.0,
    dof_fstop: float = 5.6,
) -> tuple[bpy.types.Object, bpy.types.Object]:
    target = bpy.data.objects.new(f"{name}_Target", None)
    bpy.context.scene.collection.objects.link(target)

    cam_data = bpy.data.cameras.new(name)
    cam_data.lens = lens_mm
    cam_data.clip_end = 500.0
    cam_data.dof.use_dof = True
    cam_data.dof.focus_object = target
    cam_data.dof.aperture_fstop = dof_fstop

    cam_obj = bpy.data.objects.new(name, cam_data)
    bpy.context.scene.collection.objects.link(cam_obj)
    track = cam_obj.constraints.new(type="TRACK_TO")
    track.target = target
    track.track_axis = "TRACK_NEGATIVE_Z"
    track.up_axis = "UP_Y"
    bpy.context.scene.camera = cam_obj
    return cam_obj, target


def keyframe_bezier(obj: bpy.types.Object, data_path: str, frame: int, value) -> None:
    setattr(obj, data_path, value)
    obj.keyframe_insert(data_path=data_path, frame=frame)


def smooth_all_fcurves() -> None:
    for action in bpy.data.actions:
        if hasattr(action, "fcurves"):
            for fc in action.fcurves:
                for kp in fc.keyframe_points:
                    kp.interpolation = "BEZIER"
                    kp.handle_left_type = "AUTO_CLAMPED"
                    kp.handle_right_type = "AUTO_CLAMPED"


def assign_mat(obj: bpy.types.Object, mat: bpy.types.Material) -> None:
    if obj.data.materials:
        obj.data.materials[0] = mat
    else:
        obj.data.materials.append(mat)


def add_box(
    name: str,
    location: tuple[float, float, float],
    scale: tuple[float, float, float],
    mat: bpy.types.Material,
    rot_z_deg: float = 0.0,
    bevel: float = 0.02,
) -> bpy.types.Object:
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=location)
    obj = bpy.context.active_object
    obj.name = name
    obj.scale = scale
    obj.rotation_euler = (0.0, 0.0, math.radians(rot_z_deg))
    if bevel > 0:
        mod = obj.modifiers.new("Bevel", "BEVEL")
        mod.width = bevel
        mod.segments = 2
    assign_mat(obj, mat)
    return obj


def add_shikhara(
    name: str,
    base_pos: tuple[float, float, float],
    radius: float,
    height: float,
    stone_mat: bpy.types.Material,
    gold_mat: bpy.types.Material,
    flag_mat: bpy.types.Material | None = None,
    tiers: int = 10,
    has_flag: bool = True,
    with_turrets: bool = True,
) -> list[bpy.types.Object]:
    objs: list[bpy.types.Object] = []
    bx, by, bz = base_pos
    tier_h = height / tiers

    # Plinth molding under shikhara
    plinth = add_box(f"{name}_base", (bx, by, bz + 0.14), (radius * 2.15, radius * 2.15, 0.28), stone_mat, bevel=0.03)
    objs.append(plinth)

    for i in range(tiers):
        frac0 = i / tiers
        frac1 = (i + 1) / tiers
        r0 = radius * (1.0 - 0.72 * (frac0 ** 1.40))
        r1 = radius * (1.0 - 0.72 * (frac1 ** 1.40))
        z = bz + 0.24 + (i + 0.5) * tier_h
        bpy.ops.mesh.primitive_cone_add(
            vertices=24,
            radius1=r0,
            radius2=r1,
            depth=tier_h * 1.03,
            location=(bx, by, z),
        )
        t_obj = bpy.context.active_object
        t_obj.name = f"{name}_tier_{i}"
        shade_smooth(t_obj)
        assign_mat(t_obj, stone_mat)
        objs.append(t_obj)

        # Horizontal cornice ring molding between tiers
        if i > 0:
            bpy.ops.mesh.primitive_torus_add(
                major_radius=r0 * 0.99,
                minor_radius=tier_h * 0.12,
                location=(bx, by, bz + 0.24 + i * tier_h),
            )
            ring = bpy.context.active_object
            ring.name = f"{name}_ring_{i}"
            shade_smooth(ring)
            assign_mat(ring, stone_mat)
            objs.append(ring)

        # Vertical ratha spine projections
        if i < tiers - 1:
            for ang in (0, 90, 180, 270):
                rad = math.radians(ang)
                rx = bx + math.cos(rad) * (r0 * 0.88)
                ry = by + math.sin(rad) * (r0 * 0.88)
                rib = add_box(
                    f"{name}_rib_{i}_{ang}",
                    (rx, ry, z),
                    (r0 * 0.28, r0 * 0.28, tier_h * 0.92),
                    stone_mat,
                    rot_z_deg=ang,
                    bevel=0.015,
                )
                objs.append(rib)

    # Miniature Urushringa corner turrets around base for Maru-Gurjara silhouette
    if with_turrets:
        for ang in (45, 135, 225, 315):
            rad = math.radians(ang)
            tx = bx + math.cos(rad) * (radius * 0.82)
            ty = by + math.sin(rad) * (radius * 0.82)
            objs.extend(
                add_shikhara(
                    f"{name}_urush_{ang}",
                    (tx, ty, bz + 0.22),
                    radius * 0.28,
                    height * 0.36,
                    stone_mat,
                    gold_mat,
                    None,
                    tiers=5,
                    has_flag=False,
                    with_turrets=False,
                )
            )

    # Amalaka + Gold Kalash spire
    top_z = bz + 0.24 + height
    bpy.ops.mesh.primitive_torus_add(
        major_radius=radius * 0.25,
        minor_radius=radius * 0.085,
        location=(bx, by, top_z + radius * 0.05),
    )
    amalaka = bpy.context.active_object
    amalaka.name = f"{name}_amalaka"
    shade_smooth(amalaka)
    assign_mat(amalaka, stone_mat)
    objs.append(amalaka)

    bpy.ops.mesh.primitive_uv_sphere_add(
        segments=24,
        ring_count=16,
        radius=radius * 0.145,
        location=(bx, by, top_z + radius * 0.24),
    )
    kalash = bpy.context.active_object
    kalash.name = f"{name}_kalash"
    kalash.scale = (1.0, 1.0, 1.4)
    shade_smooth(kalash)
    assign_mat(kalash, gold_mat)
    objs.append(kalash)

    bpy.ops.mesh.primitive_cone_add(
        vertices=14,
        radius1=radius * 0.045,
        radius2=0.005,
        depth=radius * 0.48,
        location=(bx, by, top_z + radius * 0.54),
    )
    mast = bpy.context.active_object
    mast.name = f"{name}_mast"
    shade_smooth(mast)
    assign_mat(mast, gold_mat)
    objs.append(mast)

    if has_flag and flag_mat is not None:
        flag = add_dhwaja_flag(
            f"{name}_dhwaja",
            (bx, by, top_z + radius * 0.68),
            length=radius * 0.95,
            height=radius * 0.38,
            mat=flag_mat,
        )
        objs.append(flag)

    return objs


def add_dhwaja_flag(
    name: str,
    mast_pos: tuple[float, float, float],
    length: float,
    height: float,
    mat: bpy.types.Material,
) -> bpy.types.Object:
    mesh = bpy.data.meshes.new(name)
    cols = 12
    rows = 4
    verts = []
    faces = []
    for r in range(rows):
        v = r / (rows - 1)
        for c in range(cols):
            u = c / (cols - 1)
            y_off = (v - 0.5) * height * (1.0 - 0.85 * u)
            verts.append((u * length, 0.0, y_off))
    for r in range(rows - 1):
        for c in range(cols - 1):
            a = r * cols + c
            b = a + 1
            d = a + cols
            e = d + 1
            faces.append((a, b, e, d))
    mesh.from_pydata(verts, [], faces)
    mesh.update()

    obj = bpy.data.objects.new(name, mesh)
    obj.location = mast_pos
    bpy.context.scene.collection.objects.link(obj)
    shade_smooth(obj)
    assign_mat(obj, mat)

    wave = obj.modifiers.new("Flutter", "WAVE")
    wave.use_x = True
    wave.use_y = False
    wave.use_normal = True
    wave.height = length * 0.16
    wave.width = length * 0.52
    wave.speed = 0.28
    return obj


def add_dome_mandapa(
    name: str,
    base_pos: tuple[float, float, float],
    width: float,
    depth: float,
    wall_h: float,
    stone_mat: bpy.types.Material,
    gold_mat: bpy.types.Material,
    warm_lamp_mat: bpy.types.Material | None = None,
) -> list[bpy.types.Object]:
    """Open pillared Sabhamandapa hall with overhanging chhajja eaves & ribbed dome."""
    bx, by, bz = base_pos
    objs = []

    # Low sculpted dado plinth + glowing recessed sanctum doorway at rear
    dado_h = wall_h * 0.24
    objs.append(add_box(f"{name}_dadoL", (bx - width * 0.34, by - depth * 0.44, bz + dado_h * 0.5), (width * 0.32, depth * 0.10, dado_h), stone_mat, bevel=0.02))
    objs.append(add_box(f"{name}_dadoR", (bx + width * 0.34, by - depth * 0.44, bz + dado_h * 0.5), (width * 0.32, depth * 0.10, dado_h), stone_mat, bevel=0.02))

    # Recessed dark sanctum portal with warm diya glow inside
    objs.append(add_box(f"{name}_sanctum", (bx, by + depth * 0.38, bz + wall_h * 0.48), (width * 0.55, depth * 0.20, wall_h * 0.92), stone_mat, bevel=0.02))
    if warm_lamp_mat is not None:
        objs.append(add_box(f"{name}_doorglow", (bx, by + depth * 0.27, bz + wall_h * 0.38), (width * 0.22, 0.08, wall_h * 0.65), warm_lamp_mat, bevel=0.01))

    # Open carved colonnade pillars along front & sides
    p_r = min(width, depth) * 0.048
    pillar_coords = [
        (-0.44, -0.44), (-0.18, -0.44), (0.18, -0.44), (0.44, -0.44),
        (-0.44, -0.14), (0.44, -0.14),
        (-0.44, 0.16), (0.44, 0.16),
    ]
    for idx, (sx, sy) in enumerate(pillar_coords):
        px = bx + sx * width
        py = by + sy * depth
        bpy.ops.mesh.primitive_cylinder_add(vertices=12, radius=p_r, depth=wall_h * 0.94, location=(px, py, bz + wall_h * 0.47))
        p = bpy.context.active_object
        p.name = f"{name}_pil_{idx}"
        shade_smooth(p)
        assign_mat(p, stone_mat)
        objs.append(p)
        objs.append(add_box(f"{name}_cap_{idx}", (px, py, bz + wall_h * 0.91), (p_r * 3.1, p_r * 3.1, wall_h * 0.10), stone_mat, bevel=0.01))

    # Overhanging chhajja eave cornice + flat roof slab
    objs.append(add_box(f"{name}_eave", (bx, by, bz + wall_h * 0.97), (width * 1.12, depth * 1.12, wall_h * 0.10), stone_mat, bevel=0.02))
    objs.append(add_box(f"{name}_roof", (bx, by, bz + wall_h * 1.07), (width * 0.94, depth * 0.94, wall_h * 0.12), stone_mat, bevel=0.02))

    # Stepped Samvarana dome + golden kalash
    bpy.ops.mesh.primitive_uv_sphere_add(
        segments=28,
        ring_count=16,
        radius=min(width, depth) * 0.40,
        location=(bx, by, bz + wall_h * 1.10),
    )
    dome = bpy.context.active_object
    dome.name = f"{name}_dome"
    dome.scale = (1.0, 1.0, 0.68)
    shade_smooth(dome)
    assign_mat(dome, stone_mat)
    objs.append(dome)

    bpy.ops.mesh.primitive_uv_sphere_add(
        segments=18,
        ring_count=12,
        radius=min(width, depth) * 0.085,
        location=(bx, by, bz + wall_h * 1.10 + min(width, depth) * 0.30),
    )
    finial = bpy.context.active_object
    finial.name = f"{name}_finial"
    finial.scale = (1.0, 1.0, 1.35)
    shade_smooth(finial)
    assign_mat(finial, gold_mat)
    objs.append(finial)
    return objs


def add_stylized_tree(
    name: str,
    pos: tuple[float, float, float],
    scale: float,
    trunk_mat: bpy.types.Material,
    leaf_mat: bpy.types.Material,
    seed: int = 1,
) -> None:
    rng = random.Random(seed)
    px, py, pz = pos
    bpy.ops.mesh.primitive_cylinder_add(
        vertices=7,
        radius=0.08 * scale,
        depth=0.65 * scale,
        location=(px, py, pz + 0.32 * scale),
    )
    trunk = bpy.context.active_object
    trunk.name = f"{name}_trunk"
    assign_mat(trunk, trunk_mat)

    for j in range(2):
        bpy.ops.mesh.primitive_ico_sphere_add(
            subdivisions=2,
            radius=(0.42 - j * 0.08) * scale,
            location=(
                px + rng.uniform(-0.1, 0.1) * scale,
                py + rng.uniform(-0.1, 0.1) * scale,
                pz + (0.78 + j * 0.28) * scale,
            ),
        )
        canopy = bpy.context.active_object
        canopy.name = f"{name}_canopy_{j}"
        canopy.scale = (1.0, 1.0, 0.85)
        assign_mat(canopy, leaf_mat)
