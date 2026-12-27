"""Step 4 Look Test v3 — Shot 07_ambaji (Cycles, full Kalash/Dhwaja framed inside Shakti Dwar, zero slits)."""

from __future__ import annotations

import math
import sys
import time
from pathlib import Path

import bmesh
import bpy
import mathutils

SCRIPT_DIR = Path(__file__).resolve().parent
PROJ_DIR = SCRIPT_DIR.parent.parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import pbr_kit as pk


def add_beveled_block(
    name: str,
    loc: tuple[float, float, float],
    dims: tuple[float, float, float],
    mat: bpy.types.Material,
    bev_w: float = 0.04,
) -> bpy.types.Object:
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=loc)
    obj = bpy.context.active_object
    obj.name = name
    obj.scale = dims
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    if bev_w > 0:
        b = obj.modifiers.new("Bevel", "BEVEL")
        b.width = bev_w
        b.segments = 2
    pk.assign_mat(obj, mat)
    return obj


def build_shakti_dwar_foreground_arch(arch_mat: bpy.types.Material, brass_mat: bpy.types.Material) -> None:
    """Foreground pink-sandstone Shakti Dwar arch tall enough to frame the full 103-ft Gold Kalash & Dhwaja."""
    y_arch = 2.4
    # Tall carved framing piers cleanly inside viewport borders
    for side, sx in (("L", -3.35), ("R", 3.35)):
        add_beveled_block(f"Dwar_Plinth_{side}", (sx, y_arch, 0.8), (1.85, 2.1, 1.6), arch_mat, 0.05)
        add_beveled_block(f"Dwar_Pier_{side}", (sx, y_arch, 5.25), (1.45, 1.65, 7.5), arch_mat, 0.05)
        add_beveled_block(f"Dwar_Capital_{side}", (sx, y_arch, 9.25), (1.95, 1.95, 0.55), arch_mat, 0.04)
        pk.add_temple_pillar(f"Dwar_SideCol_{side}", sx + (0.82 if sx < 0 else -0.82), y_arch - 0.55, 1.5, 7.45, 0.24, arch_mat)

    # Solid top coffered archway lintel & stepped cornice (no vertical gaps!)
    add_beveled_block("Dwar_UpperLintel", (0.0, y_arch, 10.10), (9.4, 2.05, 1.35), arch_mat, 0.04)
    add_beveled_block("Dwar_Cornice", (0.0, y_arch, 10.95), (9.8, 2.4, 0.42), arch_mat, 0.04)

    # Non-overlapping carved lotus cusp drops backed cleanly by a recessed spandrel frieze (zero coplanar black overlap!)
    add_beveled_block("Dwar_ArchBackFrieze", (0.0, y_arch + 0.35, 9.15), (6.6, 0.85, 1.45), arch_mat, 0.03)
    scallops = [
        (-2.46, 8.20, 0.78, 1.75),
        (-1.64, 8.68, 0.78, 1.35),
        (-0.82, 8.98, 0.78, 1.08),
        (0.0,   9.12, 0.82, 1.22),
        (0.82,  8.98, 0.78, 1.08),
        (1.64,  8.68, 0.78, 1.35),
        (2.46,  8.20, 0.78, 1.75),
    ]
    for idx, (bx, bz, w, h) in enumerate(scallops):
        add_beveled_block(f"Dwar_Cusps_{idx}", (bx, y_arch - 0.12, bz), (w, 1.15, h), arch_mat, 0.03)
        pk.build_lathe(
            f"Dwar_Pendant_{idx}",
            [(0.04, -0.32), (0.14, -0.18), (0.24, -0.04), (0.18, 0.10), (0.28, 0.22)],
            (bx, y_arch - 0.18, bz - h * 0.48),
            14,
            arch_mat,
        )
        add_beveled_block(f"Dwar_Rosette_{idx}", (bx, y_arch - 0.72, bz + 0.06), (w * 0.52, 0.09, w * 0.52), arch_mat, 0.02)

    # Turned-brass temple bells flanking inside upper corners (clear of the central Kalash!)
    bell_prof = [
        (0.22, 0.0), (0.25, 0.025), (0.17, 0.09), (0.13, 0.22),
        (0.10, 0.34), (0.04, 0.40), (0.015, 1.30),
    ]
    for b_idx, (bx, bz) in enumerate(((-1.72, 7.25), (1.72, 7.25))):
        pk.build_lathe(f"Dwar_Bell_{b_idx}", bell_prof, (bx, y_arch + 0.15, bz), 24, brass_mat)


def build_chachar_chowk_plaza(
    plaza_mat: bpy.types.Material,
    marble_mat: bpy.types.Material,
    sandstone_mat: bpy.types.Material,
    red_carpet_mat: bpy.types.Material,
    glow_mat: bpy.types.Material,
) -> None:
    """Chachar Chowk tiled marble plaza, ceremonial red runner, colonnades, and enclosed rear courtyard wing."""
    add_beveled_block("ChacharChowk_Floor", (0.0, 26.0, -0.25), (52.0, 74.0, 0.5), plaza_mat, 0.0)
    add_beveled_block("Ceremonial_Carpet", (0.0, 14.5, 0.015), (2.2, 25.0, 0.03), red_carpet_mat, 0.01)

    for side, sx in (("L", -9.8), ("R", 9.8)):
        add_beveled_block(f"Arcade_Plinth_{side}", (sx, 24.0, 0.35), (3.8, 44.0, 0.7), marble_mat, 0.03)
        add_beveled_block(f"Arcade_BackWall_{side}", (sx + (-1.6 if sx < 0 else 1.6), 24.0, 3.6), (0.6, 44.0, 6.2), sandstone_mat, 0.03)
        add_beveled_block(f"Arcade_Roof_{side}", (sx, 24.0, 6.4), (4.0, 44.0, 0.65), sandstone_mat, 0.04)
        add_beveled_block(f"Arcade_Parapet_{side}", (sx, 24.0, 7.2), (3.8, 44.0, 0.95), sandstone_mat, 0.03)
        inner_x = sx + (1.45 if sx < 0 else -1.45)
        for py in range(6, 44, 4):
            pk.add_temple_pillar(f"Arcade_Pillar_{side}_{py}", inner_x, float(py), 0.7, 5.4, 0.24, sandstone_mat)
            bpy.ops.mesh.primitive_uv_sphere_add(radius=0.12, location=(inner_x, float(py), 4.95))
            pk.assign_mat(bpy.context.active_object, glow_mat)
            if py in (10, 22, 34):
                ld = bpy.data.lights.new(f"ColonnadeLamp_{side}_{py}", type="POINT")
                ld.energy = 750.0
                ld.color = (1.0, 0.65, 0.24)
                ld.shadow_soft_size = 0.6
                lo = bpy.data.objects.new(f"ColonnadeLamp_{side}_{py}", ld)
                lo.location = (inner_x + (1.0 if sx < 0 else -1.0), float(py), 4.4)
                bpy.context.scene.collection.objects.link(lo)

    # Full perimeter wall closing far left/right corners cleanly so no bare horizon sliver leaks under colonnades
    for side, wx in (("L", -12.0), ("R", 12.0)):
        add_beveled_block(f"RearWing_Wall_{side}", (wx, 45.0, 3.8), (12.0, 3.5, 7.6), marble_mat, 0.04)
        add_beveled_block(f"RearWing_Cornice_{side}", (wx, 45.0, 7.8), (12.4, 3.9, 0.65), sandstone_mat, 0.03)


def build_ambaji_temple(
    marble_mat: bpy.types.Material,
    gold_mat: bpy.types.Material,
    dark_sanctum_mat: bpy.types.Material,
    flag_mat: bpy.types.Material,
    glow_mat: bpy.types.Material,
) -> None:
    """103-ft Ambaji Temple with carved Mandapa, recessed Garbhagriha with Golden Viso Yantra relief, and Gold Shikhar."""
    ty = 40.5
    add_beveled_block("Ambaji_JagatiBase", (0.0, ty, 0.75), (20.0, 22.0, 1.5), marble_mat, 0.04)
    for st in range(6):
        add_beveled_block(
            f"Ambaji_Step_{st}",
            (0.0, ty - 11.35 - (5 - st) * 0.42, 0.13 + st * 0.24),
            (6.0, 0.48, 0.26),
            marble_mat,
            0.02,
        )

    my = ty - 6.0
    add_beveled_block("Mandapa_Chhajja", (0.0, my, 7.25), (12.0, 9.8, 0.35), marble_mat, 0.04)
    add_beveled_block("Mandapa_RoofBeam", (0.0, my, 7.65), (11.2, 9.0, 0.55), marble_mat, 0.04)
    for px in (-4.4, -1.6, 1.6, 4.4):
        for py in (my - 3.6, my + 2.8):
            add_beveled_block(f"Pillar_Plinth_{px}_{py}", (px, py, 1.85), (0.86, 0.86, 0.7), marble_mat, 0.02)
            pk.add_temple_pillar(f"Mandapa_Col_{px}_{py}", px, py, 2.2, 4.7, 0.26, marble_mat)
            add_beveled_block(f"Pillar_Bracket_{px}_{py}", (px, py, 7.0), (1.25, 0.78, 0.32), marble_mat, 0.02)

    for tier in range(8):
        w = 9.4 * (1.0 - tier * 0.095)
        add_beveled_block(f"Mandapa_Tier_{tier}", (0.0, my, 8.15 + tier * 0.46), (w, w * 0.86, 0.48), gold_mat if tier >= 6 else marble_mat, 0.03)
    pk.add_kalash_spire_top("Ambaji_MandapaTop", (0.0, my), 11.7, scale=0.35, gold_mat=gold_mat, flag_mat=flag_mat)

    # Lower Marble Mandovar + Carved Golden Sanctum Doorframe enclosing recessed dark inner chamber + Viso Yantra relief!
    pk.build_pancharatha_shikhara(
        "Ambaji_MarbleMandovar",
        (0.0, ty + 2.6, 1.5),
        base_half=5.6,
        height=8.4,
        levels=10,
        mat=marble_mat,
        taper_power=1.0,
        top_ratio=0.95,
        urushringa_layers=0,
    )
    # Recessed dark inner sanctum alcove + carved gold doorframe pillars + Shree Viso Yantra triangular golden shrine plate!
    add_beveled_block("Sanctum_DoorPost_L", (-1.15, ty - 2.95, 3.6), (0.42, 0.48, 3.9), gold_mat, 0.03)
    add_beveled_block("Sanctum_DoorPost_R", (1.15, ty - 2.95, 3.6), (0.42, 0.48, 3.9), gold_mat, 0.03)
    add_beveled_block("Sanctum_DoorLintel", (0.0, ty - 2.95, 5.45), (2.9, 0.55, 0.58), gold_mat, 0.03)
    add_beveled_block("Sanctum_DarkChamber", (0.0, ty - 2.65, 3.55), (2.05, 0.35, 3.45), dark_sanctum_mat, 0.01)

    # Glowing engraved gold Shree Viso Yantra with crisp dark bronze relief triangle & twin diya lamps
    yantra_backing = pk.make_polyhaven_pbr("Yantra_DarkRelief", PROJ_DIR / "assets" / "polyhaven" / "sandstone_blocks_08", scale=1.0, tint=(0.14, 0.03, 0.02), tint_mix=0.92, rough_bias=0.1)
    add_beveled_block("VisoYantra_Frame", (0.0, ty - 2.82, 3.65), (1.08, 0.14, 1.28), gold_mat, 0.02)
    add_beveled_block("VisoYantra_DarkCore", (0.0, ty - 2.88, 3.65), (0.84, 0.06, 1.04), yantra_backing, 0.01)
    bpy.ops.mesh.primitive_cylinder_add(vertices=3, radius=0.34, depth=0.08, location=(0.0, ty - 2.91, 3.70), rotation=(math.radians(90), 0.0, 0.0))
    pk.assign_mat(bpy.context.active_object, gold_mat)
    bpy.ops.mesh.primitive_cylinder_add(vertices=3, radius=0.18, depth=0.09, location=(0.0, ty - 2.92, 3.66), rotation=(math.radians(90), 0.0, math.radians(180)))
    pk.assign_mat(bpy.context.active_object, yantra_backing)
    for dx in (-0.65, 0.65):
        pk.build_lathe(f"Sanctum_DiyaStand_{dx}", [(0.16, 0.0), (0.05, 0.4), (0.20, 0.85), (0.12, 0.90)], (dx, ty - 3.12, 1.5), 14, gold_mat)
        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.07, location=(dx, ty - 3.12, 2.48))
        pk.assign_mat(bpy.context.active_object, glow_mat)

    s_light = bpy.data.lights.new("SanctumWarmGlow", type="POINT")
    s_light.energy = 850.0
    s_light.color = (1.0, 0.54, 0.14)
    s_light.shadow_soft_size = 0.45
    s_obj = bpy.data.objects.new("SanctumWarmGlow", s_light)
    s_obj.location = (0.0, ty - 3.5, 3.5)
    bpy.context.scene.collection.objects.link(s_obj)

    # 103-ft Gold Suvarna Shikhar (sits cleanly so top Kalash & Dhwaja crown right inside Shakti Dwar arch!)
    pk.build_pancharatha_shikhara(
        "Ambaji_SuvarnaShikhar",
        (0.0, ty + 2.6, 9.8),
        base_half=5.2,
        height=17.5,
        levels=34,
        mat=gold_mat,
        taper_power=1.52,
        top_ratio=0.25,
        urushringa_layers=3,
    )
    pk.add_kalash_spire_top("Ambaji_MainTop", (0.0, ty + 2.6), 27.3, scale=0.80, gold_mat=gold_mat, flag_mat=flag_mat)


def build_smooth_background_hills(hill_mat: bpy.types.Material, scene: bpy.types.Scene) -> None:
    for idx, (hx, hy, rad, h) in enumerate(((-44.0, 125.0, 52.0, 22.0), (46.0, 130.0, 56.0, 24.0), (0.0, 155.0, 75.0, 25.0))):
        bpy.ops.mesh.primitive_uv_sphere_add(segments=48, ring_count=24, radius=rad, location=(hx, hy, -rad + h))
        hill = bpy.context.active_object
        hill.scale = (1.35, 0.9, 0.52)
        tex = bpy.data.textures.new(f"HillSmoothNoise_{idx}", type="CLOUDS")
        tex.noise_scale = 14.0
        disp = hill.modifiers.new("Disp", "DISPLACE")
        disp.texture = tex
        disp.strength = 3.2
        pk.shade_smooth(hill)
        pk.assign_mat(hill, hill_mat)

    scene.view_layers[0].use_pass_mist = True
    scene.world.mist_settings.start = 26.0
    scene.world.mist_settings.depth = 140.0
    scene.world.mist_settings.falloff = "QUADRATIC"


def main() -> None:
    t_start = time.time()
    ph_base = PROJ_DIR / "assets" / "polyhaven"
    scene = pk.reset_cycles_scene(
        PROJ_DIR,
        hdr_name="kloppenheim_06_puresky",
        hdr_strength=0.38,
        hdr_rot_z_deg=185.0,
        width=1080,
        height=1920,
        samples=48,
    )
    scene.view_settings.exposure = 0.22

    pink_sandstone = pk.make_polyhaven_pbr(
        "ShaktiDwar_Sandstone",
        ph_base / "sandstone_cracks",
        scale=0.38,
        tint=(0.82, 0.44, 0.33),
        tint_mix=0.58,
        ao_dirt=0.62,
        rough_bias=0.05,
        bump_strength=0.34,
    )
    plaza_sandstone = pk.make_polyhaven_pbr(
        "Arcade_Sandstone",
        ph_base / "sandstone_blocks_08",
        scale=0.35,
        tint=(0.88, 0.66, 0.54),
        tint_mix=0.45,
        ao_dirt=0.52,
        bump_strength=0.28,
    )
    ambaji_marble = pk.make_polyhaven_pbr(
        "Ambaji_Marble",
        ph_base / "marble_01",
        scale=0.42,
        tint=(0.98, 0.96, 0.94),
        tint_mix=0.35,
        ao_dirt=0.45,
        rough_bias=-0.12,
        bump_strength=0.10,
    )
    plaza_tiles = pk.make_polyhaven_pbr(
        "Chachar_Tiles",
        ph_base / "floor_tiles_02",
        scale=0.55,
        tint=(0.94, 0.92, 0.88),
        tint_mix=0.35,
        ao_dirt=0.34,
        rough_bias=-0.16,
        bump_strength=0.16,
    )
    gold_mat = pk.make_beaten_gold_mat("Ambaji_SuvarnaGold")
    brass_mat = pk.make_beaten_gold_mat("Dwar_BrassBells")
    dark_sanctum_mat = pk.make_polyhaven_pbr(
        "Garbhagriha_Interior",
        ph_base / "sandstone_blocks_08",
        scale=0.6,
        tint=(0.06, 0.03, 0.02),
        tint_mix=0.92,
        ao_dirt=0.75,
        rough_bias=0.2,
    )
    flag_mat = pk.make_silk_flag_mat("Sindoor_Dhwaja", (0.62, 0.02, 0.04))
    glow_mat = pk.make_emissive_mat("Aarti_FlameGlow", (1.0, 0.60, 0.16), strength=9.0)
    carpet_mat = pk.make_polyhaven_pbr(
        "Prayer_Carpet",
        ph_base / "sandstone_cracks",
        scale=1.2,
        tint=(0.55, 0.04, 0.07),
        tint_mix=0.88,
        ao_dirt=0.25,
        rough_bias=0.35,
        bump_strength=0.12,
    )
    hill_mat = pk.make_polyhaven_pbr(
        "Aravalli_Ridge",
        ph_base / "sandstone_blocks_08",
        scale=0.08,
        tint=(0.14, 0.18, 0.16),
        tint_mix=0.80,
        ao_dirt=0.45,
    )

    build_chachar_chowk_plaza(plaza_tiles, ambaji_marble, plaza_sandstone, carpet_mat, glow_mat)
    build_shakti_dwar_foreground_arch(pink_sandstone, brass_mat)
    build_ambaji_temple(ambaji_marble, gold_mat, dark_sanctum_mat, flag_mat, glow_mat)
    build_smooth_background_hills(hill_mat, scene)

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
    tgt.location = (0.0, 42.5, 16.2)
    scene.collection.objects.link(tgt)

    cam_d = bpy.data.cameras.new("AmbajiHeroCam")
    cam_d.lens = 27.0
    cam_d.clip_end = 400.0
    cam_d.dof.use_dof = True
    cam_d.dof.focus_object = tgt
    cam_d.dof.aperture_fstop = 4.2
    cam_o = bpy.data.objects.new("AmbajiHeroCam", cam_d)
    cam_o.location = (0.0, -4.6, 3.15)
    trk = cam_o.constraints.new(type="TRACK_TO")
    trk.target = tgt
    trk.track_axis = "TRACK_NEGATIVE_Z"
    trk.up_axis = "UP_Y"
    scene.camera = cam_o
    scene.collection.objects.link(cam_o)

    out_still = PROJ_DIR / "research" / "look_test_ambaji.png"
    scene.render.filepath = str(out_still)
    bpy.ops.render.render(write_still=True)
    print(f"LOOK_TEST_V3_RENDERED in {time.time()-t_start:.2f}s -> {out_still}")


if __name__ == "__main__":
    main()
