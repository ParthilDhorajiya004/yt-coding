"""Shot 02 — #6 Mata no Madh (Maa Ashapura, Kutch) Cycles PBR Blender Scene.

Based strictly on architectural research (sources.md / matanomadh_01.jpg):
- 58x32x52 ft Sompura pink-beige sandstone temple (sandstone_blocks_05 + sandstone_cracks)
- Recessed octagonal stepped mandapa dome + flanking chhatri cupolas + scalloped arcade veranda
- Tall pancharatha rear shikhara + striped crimson/white wind-rippled flag
- Arid Kutch stone courtyard & weathered rocky ridges (rock_pitted_mossy) in golden late-afternoon sun
- 28mm steady-cam push-in with shallow DOF toward scalloped mandapa veranda & golden sanctum doors.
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


def build_scene(width: int, height: int, samples: int, fps: int, out_dir: Path, seconds: float = 6.0) -> None:
    ph_base = PROJ_DIR / "assets" / "polyhaven"
    scene = pk.reset_cycles_scene(
        PROJ_DIR,
        hdr_name="kloppenheim_06_puresky",
        hdr_strength=0.72,
        hdr_rot_z_deg=95.0,
        width=width,
        height=height,
        samples=samples,
        fps=fps,
    )
    scene.view_settings.exposure = 0.15
    scene.render.use_motion_blur = True
    scene.render.motion_blur_shutter = 0.35
    scene.render.use_persistent_data = True

    kutch_stone = pk.make_polyhaven_pbr(
        "Madh_SompuraSandstone",
        ph_base / "sandstone_blocks_05",
        scale=0.45,
        tint=(0.94, 0.72, 0.58),
        tint_mix=0.46,
        ao_dirt=0.62,
        rough_bias=0.06,
        bump_strength=0.35,
    )
    courtyard_stone = pk.make_polyhaven_pbr(
        "Madh_Courtyard",
        ph_base / "sandstone_cracks",
        scale=0.38,
        tint=(0.82, 0.70, 0.56),
        tint_mix=0.42,
        ao_dirt=0.48,
        bump_strength=0.22,
    )
    desert_rock = pk.make_polyhaven_pbr(
        "Kutch_DesertRock",
        ph_base / "rock_pitted_mossy",
        scale=0.16,
        tint=(0.76, 0.54, 0.36),
        tint_mix=0.65,
        ao_dirt=0.55,
        bump_strength=0.40,
    )
    gold_mat = pk.make_beaten_gold_mat("Madh_GoldKalash")
    flag_mat = pk.make_silk_flag_mat("Madh_StripedFlag", (0.74, 0.08, 0.10))
    glow_mat = pk.make_emissive_mat("Madh_SanctumDiya", (1.0, 0.60, 0.15), strength=7.5)

    # Paved stone courtyard + low weathered Kutch perimeter wall
    _box("Madh_PlazaFloor", (0.0, 12.0, -0.25), (48.0, 56.0, 0.5), courtyard_stone, 0.0)
    _box("Madh_CompoundWall_L", (-11.5, 18.0, 1.3), (1.0, 30.0, 2.6), kutch_stone, 0.04)
    _box("Madh_CompoundWall_R", (11.5, 18.0, 1.3), (1.0, 30.0, 2.6), kutch_stone, 0.04)

    # Raised 58x32 ft temple Jagati platform (~10m wide x 17.5m deep along Y)
    ty = 20.0
    _box("Madh_JagatiPlinth", (0.0, ty, 0.75), (11.2, 17.8, 1.5), kutch_stone, 0.05)
    for st in range(5):
        _box(f"Madh_Step_{st}", (0.0, ty - 9.2 - (4 - st) * 0.42, 0.15 + st * 0.25), (4.6, 0.48, 0.28), kutch_stone, 0.02)

    # Open Mandapa pavilion with deeply carved balustrade & double colonnade columns (matanomadh_01)
    my = ty - 3.6
    _box("Madh_Balustrade_L", (-4.8, my, 2.05), (0.55, 8.6, 1.1), kutch_stone, 0.03)
    _box("Madh_Balustrade_R", (4.8, my, 2.05), (0.55, 8.6, 1.1), kutch_stone, 0.03)
    _box("Madh_Balustrade_FrontL", (-3.3, my - 4.0, 2.05), (3.0, 0.55, 1.1), kutch_stone, 0.03)
    _box("Madh_Balustrade_FrontR", (3.3, my - 4.0, 2.05), (3.0, 0.55, 1.1), kutch_stone, 0.03)

    for px in (-4.4, -1.7, 1.7, 4.4):
        for py in (my - 3.8, my - 0.6, my + 2.6):
            pk.add_temple_pillar(f"Madh_Col_{px}_{py}", px, py, 1.5, 4.5, 0.26, kutch_stone)
            # Bracketed sandstone lotus overhang capital
            _box(f"Madh_Cap_{px}_{py}", (px, py, 6.05), (1.15, 0.72, 0.28), kutch_stone, 0.02)

    # Overhanging Sompura sloped chhajja eaves + carved frieze cornice
    _box("Madh_MandapaEave", (0.0, my, 6.32), (11.2, 10.0, 0.35), kutch_stone, 0.04)
    _box("Madh_MandapaRoof", (0.0, my, 6.72), (10.2, 9.2, 0.55), kutch_stone, 0.04)

    # Signature stepped Samvarana octagonal-pyramidal mandapa dome (7 crisp recessed stone tiers + gold finial!)
    for tier in range(7):
        w = 8.4 * (1.0 - tier * 0.115)
        _box(f"Madh_MandapaTier_{tier}", (0.0, my, 7.18 + tier * 0.42), (w, w * 0.88, 0.44), kutch_stone, 0.03)
    pk.add_kalash_spire_top("Madh_MandapaCupola", (0.0, my), 10.0, scale=0.35, gold_mat=gold_mat, flag_mat=flag_mat)

    # Corner small Chhatri cupolas on Mandapa corners (matanomadh_01 foreground left & right roofs)
    for sx in (-3.6, 3.6):
        pk.build_pancharatha_shikhara(
            f"Madh_Chhatri_{sx}", (sx, my - 3.0, 6.9), base_half=1.1, height=2.2, levels=10, mat=kutch_stone, urushringa_layers=0
        )

    # Sanctum Garbhagriha with Golden Doorjamb & Recessed Glowing Flame + 52-ft Rear Pancharatha Shikhara
    gy = ty + 4.2
    pk.build_pancharatha_shikhara(
        "Madh_SanctumWall", (0.0, gy, 1.5), base_half=4.2, height=5.8, levels=8, mat=kutch_stone, taper_power=1.0, top_ratio=0.95, urushringa_layers=0
    )
    _box("Madh_GoldDoorPost_L", (-0.95, gy - 3.9, 3.2), (0.34, 0.4, 3.3), gold_mat, 0.02)
    _box("Madh_GoldDoorPost_R", (0.95, gy - 3.9, 3.2), (0.34, 0.4, 3.3), gold_mat, 0.02)
    _box("Madh_GoldDoorLintel", (0.0, gy - 3.9, 4.75), (2.3, 0.45, 0.45), gold_mat, 0.02)
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.14, location=(0.0, gy - 3.6, 2.9))
    pk.assign_mat(bpy.context.active_object, glow_mat)

    s_pt = bpy.data.lights.new("MadhSanctumGlow", type="POINT")
    s_pt.energy = 1600.0
    s_pt.color = (1.0, 0.56, 0.16)
    s_pt.shadow_soft_size = 0.5
    so = bpy.data.objects.new("MadhSanctumGlow", s_pt)
    so.location = (0.0, my + 1.2, 3.8)
    scene.collection.objects.link(so)

    pk.build_pancharatha_shikhara(
        "Madh_Shikhara", (0.0, gy, 7.2), base_half=3.95, height=9.2, levels=24, mat=kutch_stone, taper_power=1.50, top_ratio=0.24, urushringa_layers=2
    )
    pk.add_kalash_spire_top("Madh_MainTop", (0.0, gy), 16.4, scale=0.65, gold_mat=gold_mat, flag_mat=flag_mat)

    # Kutch arid sandstone boulders framing distance
    for idx, (rx, ry, r, h) in enumerate(((-22.0, 48.0, 12.0, 8.0), (24.0, 52.0, 14.0, 9.5), (0.0, 74.0, 32.0, 14.0))):
        bpy.ops.mesh.primitive_uv_sphere_add(segments=36, ring_count=18, radius=r, location=(rx, ry, -r * 0.6 + h))
        rk = bpy.context.active_object
        rk.scale = (1.5, 1.0, 0.55)
        tex = bpy.data.textures.new(f"KutchRock_{idx}", type="CLOUDS")
        tex.noise_scale = 8.0
        d = rk.modifiers.new("Disp", "DISPLACE")
        d.texture = tex
        d.strength = 2.4
        pk.shade_smooth(rk)
        pk.assign_mat(rk, desert_rock)

    # Late afternoon golden Kutch sun casting crisp colonnade shadows
    sun_d = bpy.data.lights.new("KutchGoldenSun", type="SUN")
    sun_d.energy = 5.2
    sun_d.color = (1.0, 0.80, 0.48)
    sun_d.angle = math.radians(2.2)
    sun_o = bpy.data.objects.new("KutchGoldenSun", sun_d)
    sun_o.rotation_euler = (math.radians(64.0), math.radians(12.0), math.radians(-52.0))
    scene.collection.objects.link(sun_o)

    tgt = bpy.data.objects.new("Madh_FocusTarget", None)
    scene.collection.objects.link(tgt)
    cam_d = bpy.data.cameras.new("MadhHeroCam")
    cam_d.lens = 24.0
    cam_d.dof.use_dof = True
    cam_d.dof.focus_object = tgt
    cam_d.dof.aperture_fstop = 4.5
    cam_o = bpy.data.objects.new("MadhHeroCam", cam_d)
    trk = cam_o.constraints.new(type="TRACK_TO")
    trk.target = tgt
    trk.track_axis = "TRACK_NEGATIVE_Z"
    trk.up_axis = "UP_Y"
    scene.camera = cam_o
    scene.collection.objects.link(cam_o)

    total_frames = int(round(seconds * fps))
    scene.frame_start = 1
    scene.frame_end = total_frames
    cam_o.location = (-6.2, -0.5, 3.0)
    cam_o.keyframe_insert(data_path="location", frame=1)
    tgt.location = (0.0, ty + 1.5, 8.6)
    tgt.keyframe_insert(data_path="location", frame=1)

    cam_o.location = (-1.8, 3.8, 3.6)
    cam_o.keyframe_insert(data_path="location", frame=total_frames)
    tgt.location = (0.0, ty + 2.5, 8.2)
    tgt.keyframe_insert(data_path="location", frame=total_frames)

    for action in bpy.data.actions:
        if hasattr(action, "fcurves"):
            for fc in action.fcurves:
                for kp in fc.keyframe_points:
                    kp.interpolation = "BEZIER"

    pk.finalize_shot(scene, out_dir, total_frames, "MADH")
