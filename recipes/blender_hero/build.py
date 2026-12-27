"""blender_hero recipe: procedural 3D hero shot (temple blockout + walking crowd).

Run (Blender 4.2+ / 5.x):
    blender --background --python recipes/blender_hero/build.py -- \
        --spec shots/b03/shot.json --out shots/b03 [--preview]

Inputs : shot.json (schemas/SPEC.md). Recipe params documented in README.md.
Outputs: <out>/plate.mp4, <out>/label_track.json, <out>/scene_info.json,
         <out>/frames/frame_0000.png ...

Coordinates: Blender world, metres, Z up. The temple faces -Y (front door looks
toward -Y). Anchors of kind "xyz" are projected with world_to_camera_view.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import random
import shutil
import subprocess
import sys
import time
from pathlib import Path

import bmesh
import bpy
import mathutils
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

# --------------------------------------------------------------------------
# params / defaults
# --------------------------------------------------------------------------

DEFAULT_PARAMS = {
    "look": "clay_white",
    "subject": "blockout",
    "subject_image": None,          # path to a still to project onto the blockout
    "subject_image_mix": 1.0,
    "subject_image_frame": 0,       # shot frame whose camera pose is the projector
    "temple": {
        "plinth_w": 17.0, "plinth_d": 26.0, "plinth_h": 1.6, "plinth_steps": 3,
        "sanctum_w": 7.5, "sanctum_h": 5.5, "sanctum_y": 4.5,
        "shikhara_h": 12.5, "shikhara_top": 0.36, "bhumis": 8,
        "urushringa": True,
        "mandapa_w": 10.0, "mandapa_d": 8.0, "mandapa_h": 4.2, "mandapa_y": -4.0,
        "pillars": 6, "roof_tiers": 5,
        "kalash_h": 1.5, "flag": True, "flag_color": "#E8641E",
    },
    "crowd": {
        "count": 25, "seed": 11, "speed": 1.25, "color": None,
        "areas": None,                 # None -> default approach path + courtyard
    },
    "environment": {
        "mountains": True, "rocks": 45, "houses": 7, "courtyard": True,
        "snowfall": 0, "rain": None,   # rain None -> on for dark_cutaway
    },
    "camera": {
        "target": None,                # None -> temple mid-height
        "distance": 43.0, "elevation_deg": 10.0, "azimuth_deg": -90.0,
        "lens": 35.0, "dof": 0.55, "motion_blur": 0.5,
    },
    "samples": {"preview": 16, "final": 128},
}

LOOKS = {
    "clay_white": {
        "world_top": (0.34, 0.47, 0.68), "world_horizon": (0.84, 0.87, 0.92),
        "world_ground": (0.70, 0.72, 0.76), "world_strength": 0.85,
        "sun_strength": 3.6, "sun_angle": 9.0, "sun_dir": (-38.0, 40.0),
        "sun_color": (1.0, 0.95, 0.88),
        "temple": (0.60, 0.565, 0.515), "temple_rough": 0.85,
        "trim": (0.72, 0.69, 0.64), "snow": (0.90, 0.92, 0.95),
        "pave": (0.66, 0.655, 0.65), "rock": (0.36, 0.355, 0.35),
        "door": (0.055, 0.035, 0.025), "door_frame": (0.16, 0.30, 0.55),
        "people": (0.13, 0.30, 0.58), "gold": (0.85, 0.60, 0.22),
        "haze": (0.78, 0.82, 0.88), "haze_dist": 520.0,
        "exposure": 0.0, "look": "Medium High Contrast",
        "accent_lines": False,
    },
    "dark_cutaway": {
        "world_top": (0.025, 0.035, 0.05), "world_horizon": (0.10, 0.12, 0.15),
        "world_ground": (0.02, 0.025, 0.03), "world_strength": 1.0,
        "sun_strength": 0.6, "sun_angle": 8.0, "sun_dir": (-20.0, 150.0),
        "sun_color": (0.65, 0.75, 1.0),
        "temple": (0.16, 0.15, 0.145), "temple_rough": 0.55,
        "trim": (0.22, 0.20, 0.19), "snow": (0.035, 0.04, 0.05),
        "pave": (0.05, 0.055, 0.06), "rock": (0.06, 0.065, 0.07),
        "door": (0.01, 0.01, 0.012), "door_frame": (0.35, 0.12, 0.06),
        "people": (0.10, 0.14, 0.20), "gold": (0.80, 0.55, 0.20),
        "haze": (0.10, 0.12, 0.15), "haze_dist": 150.0,
        "exposure": 0.0, "look": "Medium High Contrast",
        "accent_lines": True,
    },
}


def deep_merge(base: dict, over: dict | None) -> dict:
    out = dict(base)
    for k, v in (over or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = deep_merge(out[k], v)
        else:
            out[k] = v
    return out


def hex_rgb(h: str) -> tuple[float, float, float]:
    h = h.lstrip("#")
    srgb = [int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]
    return tuple(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in srgb)


EASES = {
    "linear": lambda t: t,
    "inOutSine": lambda t: 0.5 - 0.5 * math.cos(math.pi * t),
    "inOutQuad": lambda t: 2 * t * t if t < 0.5 else 1 - (-2 * t + 2) ** 2 / 2,
    "inOutCubic": lambda t: 4 * t ** 3 if t < 0.5 else 1 - (-2 * t + 2) ** 3 / 2,
    "outCubic": lambda t: 1 - (1 - t) ** 3,
    "inCubic": lambda t: t ** 3,
    "outSine": lambda t: math.sin(math.pi * t / 2),
}

# --------------------------------------------------------------------------
# small bpy helpers
# --------------------------------------------------------------------------

COLL: dict[str, bpy.types.Collection] = {}


def coll(name: str) -> bpy.types.Collection:
    if name not in COLL:
        c = bpy.data.collections.new(name)
        bpy.context.scene.collection.children.link(c)
        COLL[name] = c
    return COLL[name]


def link(obj, cname="Scene"):
    coll(cname).objects.link(obj)
    return obj


def set_input(node, name, value):
    if name in node.inputs:
        try:
            node.inputs[name].default_value = value
        except Exception:
            pass


def new_material(name):
    mat = bpy.data.materials.new(name)
    if getattr(mat, "node_tree", None) is None:
        mat.use_nodes = True  # Blender < 5 needs this; 5.x always has a node tree
    return mat


def principled(name, color, rough=0.7, metallic=0.0, sss=0.0, sss_radius=(0.4, 0.3, 0.25),
               emission=None, emission_strength=0.0, bump=None, coat=0.0):
    """Principled material; bump = ('brick'|'noise'|'pave', strength, scale)."""
    mat = new_material(name)
    nt = mat.node_tree
    p = nt.nodes.get("Principled BSDF")
    set_input(p, "Base Color", (*color, 1.0))
    set_input(p, "Roughness", rough)
    set_input(p, "Metallic", metallic)
    set_input(p, "Coat Weight", coat)
    if sss > 0:
        set_input(p, "Subsurface Weight", sss)
        set_input(p, "Subsurface Radius", sss_radius)
        set_input(p, "Subsurface Scale", 0.08)
    if emission is not None:
        set_input(p, "Emission Color", (*emission, 1.0))
        set_input(p, "Emission Strength", emission_strength)
    if bump:
        kind, strength, scale = bump
        add_bump(nt, p, kind, strength, scale)
    mat.diffuse_color = (*color, 1.0)
    return mat


def add_bump(nt, p, kind, strength, scale):
    n = nt.nodes
    tc = n.new("ShaderNodeTexCoord")
    bmp = n.new("ShaderNodeBump")
    bmp.inputs["Strength"].default_value = strength
    if kind in ("brick", "pave"):
        # walls: (x + y, z) runs along any axis-aligned wall; pave: (x, y) on the floor
        sep = n.new("ShaderNodeSeparateXYZ")
        nt.links.new(tc.outputs["Object"], sep.inputs[0])
        comb = n.new("ShaderNodeCombineXYZ")
        if kind == "brick":
            add = n.new("ShaderNodeMath")
            add.operation = "ADD"
            nt.links.new(sep.outputs[0], add.inputs[0])
            nt.links.new(sep.outputs[1], add.inputs[1])
            nt.links.new(add.outputs[0], comb.inputs[0])
            nt.links.new(sep.outputs[2], comb.inputs[1])
        else:
            nt.links.new(sep.outputs[0], comb.inputs[0])
            nt.links.new(sep.outputs[1], comb.inputs[1])
        br = n.new("ShaderNodeTexBrick")
        br.inputs["Scale"].default_value = scale
        br.inputs["Mortar Size"].default_value = 0.012
        br.inputs["Mortar Smooth"].default_value = 0.3
        br.inputs["Color1"].default_value = (1, 1, 1, 1)
        br.inputs["Color2"].default_value = (0.82, 0.82, 0.82, 1)
        br.inputs["Mortar"].default_value = (0, 0, 0, 1)
        if kind == "pave":
            br.inputs["Row Height"].default_value = 0.5
            br.inputs["Brick Width"].default_value = 0.7
        else:
            br.inputs["Row Height"].default_value = 0.22
            br.inputs["Brick Width"].default_value = 0.55
        nt.links.new(comb.outputs[0], br.inputs["Vector"])
        # break up the regularity with a little noise
        nz = n.new("ShaderNodeTexNoise")
        nz.inputs["Scale"].default_value = scale * 2.0
        mix = n.new("ShaderNodeMath")
        mix.operation = "MULTIPLY_ADD"
        nt.links.new(nz.outputs["Fac"], mix.inputs[0])
        mix.inputs[1].default_value = 0.25
        nt.links.new(br.outputs["Fac"], mix.inputs[2])
        nt.links.new(mix.outputs[0], bmp.inputs["Height"])
        # subtle colour variation per block
        cmix = n.new("ShaderNodeMix")
        cmix.data_type = "RGBA"
        cmix.blend_type = "MULTIPLY"
        cmix.inputs["Factor"].default_value = 0.45
        base = p.inputs["Base Color"].default_value[:]
        cmix.inputs["A"].default_value = base
        nt.links.new(br.outputs["Color"], cmix.inputs["B"])
        nt.links.new(cmix.outputs["Result"], p.inputs["Base Color"])
    else:
        nz = n.new("ShaderNodeTexNoise")
        nz.inputs["Scale"].default_value = scale
        nz.inputs["Detail"].default_value = 6.0
        nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
        nt.links.new(nz.outputs["Fac"], bmp.inputs["Height"])
    nt.links.new(bmp.outputs["Normal"], p.inputs["Normal"])


def add_distance_haze(mat, haze_color, dist):
    """Mix the surface toward a flat haze colour with camera distance (cheap aerial perspective)."""
    nt = mat.node_tree
    n = nt.nodes
    out = n.get("Material Output")
    surf = out.inputs["Surface"].links[0].from_socket
    cam = n.new("ShaderNodeCameraData")
    mr = n.new("ShaderNodeMapRange")
    mr.inputs["From Min"].default_value = dist * 0.25
    mr.inputs["From Max"].default_value = dist
    mr.inputs["To Max"].default_value = 0.6
    nt.links.new(cam.outputs["View Distance"], mr.inputs["Value"])
    em = n.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (*haze_color, 1.0)
    mx = n.new("ShaderNodeMixShader")
    nt.links.new(mr.outputs["Result"], mx.inputs["Fac"])
    nt.links.new(surf, mx.inputs[1])
    nt.links.new(em.outputs[0], mx.inputs[2])
    nt.links.new(mx.outputs[0], out.inputs["Surface"])


def mesh_obj(name, bm, mat=None, smooth=False, cname="Temple"):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    if smooth:
        me.shade_smooth() if hasattr(me, "shade_smooth") else None
    if mat:
        me.materials.append(mat)
    obj = bpy.data.objects.new(name, me)
    link(obj, cname)
    return obj


def add_bevel(obj, width=0.04, segments=2, angle=40):
    m = obj.modifiers.new("Bevel", "BEVEL")
    m.width = width
    m.segments = segments
    m.limit_method = "ANGLE"
    m.angle_limit = math.radians(angle)
    return m


def box(name, size, center, mat, bevel=0.03, cname="Temple"):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    sx, sy, sz = size
    for v in bm.verts:
        v.co = Vector((v.co.x * sx + center[0], v.co.y * sy + center[1], v.co.z * sz + center[2]))
    o = mesh_obj(name, bm, mat, cname=cname)
    if bevel:
        add_bevel(o, min(bevel, min(size) * 0.3))
    return o


def revolve(name, profile, segs, mat, loc=(0, 0, 0), ribs=None, smooth=True, cname="Temple"):
    """profile: [(radius, z)] bottom->top. ribs=(count, amp) modulates radius (amalaka)."""
    bm = bmesh.new()
    rings = []
    for r, z in profile:
        ring = []
        if r <= 1e-5:
            ring = [bm.verts.new((loc[0], loc[1], loc[2] + z))]
        else:
            for i in range(segs):
                a = 2 * math.pi * i / segs
                rr = r * (1 + ribs[1] * math.cos(ribs[0] * a)) if ribs else r
                ring.append(bm.verts.new((loc[0] + rr * math.cos(a), loc[1] + rr * math.sin(a), loc[2] + z)))
        rings.append(ring)
    for a_ring, b_ring in zip(rings, rings[1:]):
        if len(a_ring) == 1 and len(b_ring) == 1:
            continue
        for i in range(segs):
            j = (i + 1) % segs
            if len(a_ring) == 1:
                bm.faces.new((a_ring[0], b_ring[i], b_ring[j]))
            elif len(b_ring) == 1:
                bm.faces.new((a_ring[i], a_ring[j], b_ring[0]))
            else:
                bm.faces.new((a_ring[i], a_ring[j], b_ring[j], b_ring[i]))
    if len(rings[0]) > 1:
        bm.faces.new(list(reversed(rings[0])))
    if len(rings[-1]) > 1:
        bm.faces.new(rings[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return mesh_obj(name, bm, mat, smooth=smooth, cname=cname)


def stepped_plan(steps=((0.32, 0.13), (0.62, 0.065))):
    """Unit (-1..1) square plan with ratha offsets on every side (pancha-ratha)."""
    # one side, u from -1 to 1 at v = 1 (+offset)
    xs = []
    edges = sorted([-1.0] + [-s for s, _ in steps] + [s for s, _ in steps] + [1.0])
    def off(u):
        for s, o in steps:
            if abs(u) < s - 1e-6:
                return o
        return 0.0
    side = []
    for a, b in zip(edges, edges[1:]):
        o = off((a + b) / 2)
        side.append((a, 1.0 + o))
        side.append((b, 1.0 + o))
    pts = []
    for k in range(4):  # rotate the side 4 times
        ang = k * math.pi / 2
        ca, sa = math.cos(ang), math.sin(ang)
        for u, v in side:
            x, y = u, v
            # side lies along +Y (v), u runs -1..1 along X -> rotate
            pts.append((x * ca - y * sa, x * sa + y * ca))
    # dedupe consecutive
    clean = []
    for p in pts:
        if not clean or (abs(clean[-1][0] - p[0]) > 1e-6 or abs(clean[-1][1] - p[1]) > 1e-6):
            clean.append(p)
    if abs(clean[0][0] - clean[-1][0]) < 1e-6 and abs(clean[0][1] - clean[-1][1]) < 1e-6:
        clean.pop()
    clean.reverse()  # CCW
    return clean


def loft(name, plan, sections, mat, loc=(0, 0, 0), sxy=(1.0, 1.0), cname="Temple", cap_top=True):
    """Extrude a 2D plan through sections [(z, half_width)] (half widths in metres)."""
    bm = bmesh.new()
    rings = []
    for z, hw in sections:
        rings.append([bm.verts.new((loc[0] + px * hw * sxy[0], loc[1] + py * hw * sxy[1], loc[2] + z))
                      for px, py in plan])
    n = len(plan)
    for a, b in zip(rings, rings[1:]):
        for i in range(n):
            j = (i + 1) % n
            bm.faces.new((a[i], a[j], b[j], b[i]))
    bm.faces.new(list(reversed(rings[0])))
    if cap_top:
        bm.faces.new(rings[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return mesh_obj(name, bm, mat, cname=cname)


# --------------------------------------------------------------------------
# scene pieces
# --------------------------------------------------------------------------

class Mats:
    pass


def build_materials(look: dict, params: dict) -> Mats:
    M = Mats()
    dark = look["accent_lines"]
    M.temple = principled("temple_stone", look["temple"], look["temple_rough"], sss=0.0 if dark else 0.06,
                          bump=("brick", 0.45, 2.2))
    M.trim = principled("temple_trim", look["trim"], 0.75, sss=0.0 if dark else 0.08, bump=("noise", 0.08, 18))
    M.snow = principled("snow", look["snow"], 0.62, sss=0.0 if dark else 0.25, sss_radius=(0.5, 0.6, 0.8),
                        bump=("noise", 0.25, 2.5))
    if dark:
        M.snow = principled("wet_ground", look["snow"], 0.12, bump=("noise", 0.05, 4))
    M.pave = principled("pave", look["pave"], 0.7 if not dark else 0.18, bump=("pave", 0.15, 0.9))
    M.rock = principled("rock", look["rock"], 0.85, bump=("noise", 0.6, 3))
    M.door = principled("door", look["door"], 0.6)
    M.door_frame = principled("door_frame", look["door_frame"], 0.6)
    M.gold = principled("gold", look["gold"], 0.28, metallic=1.0)
    flag_col = hex_rgb(params["temple"].get("flag_color", "#E8641E"))
    M.flag = principled("flag", flag_col, 0.8, sss=0.2, sss_radius=(1, 0.3, 0.2))
    crowd_col = params["crowd"].get("color")
    M.people = principled("mannequin", hex_rgb(crowd_col) if crowd_col else look["people"], 0.62,
                          sss=0.0 if dark else 0.08, sss_radius=(0.2, 0.3, 0.6), coat=0.0)
    M.house = principled("house", (0.86, 0.86, 0.85) if not dark else (0.08, 0.085, 0.09), 0.8,
                         bump=("brick", 0.12, 1.4))
    M.roof = principled("roof", (0.52, 0.42, 0.34) if not dark else (0.12, 0.08, 0.06), 0.7)
    accent = hex_rgb(params.get("_accent", "#FF5A36"))
    M.accent = principled("accent_lines", accent, 0.5, emission=accent, emission_strength=6.0)
    hud = hex_rgb(params.get("_hud", "#5FF2E6"))
    M.hud = principled("hud_lines", hud, 0.5, emission=hud, emission_strength=4.0)
    return M


def build_world(look: dict):
    w = bpy.data.worlds.new("World")
    if getattr(w, "node_tree", None) is None:
        w.use_nodes = True
    bpy.context.scene.world = w
    nt = w.node_tree
    n = nt.nodes
    bg = n.get("Background")
    tc = n.new("ShaderNodeTexCoord")
    sep = n.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Generated"], sep.inputs[0])
    ramp = n.new("ShaderNodeValToRGB")
    cr = ramp.color_ramp
    cr.elements[0].position = 0.0
    cr.elements[0].color = (*look["world_ground"], 1)
    cr.elements[1].position = 1.0
    cr.elements[1].color = (*look["world_top"], 1)
    cr.elements[1].position = 0.80
    e = cr.elements.new(0.51)
    e.color = (*look["world_horizon"], 1)
    e = cr.elements.new(0.60)
    e.color = (*[0.5 * (a + b) for a, b in zip(look["world_horizon"], look["world_top"])], 1)
    mr = n.new("ShaderNodeMapRange")
    mr.inputs["From Min"].default_value = -1.0
    mr.inputs["From Max"].default_value = 1.0
    nt.links.new(sep.outputs[2], mr.inputs["Value"])
    nt.links.new(mr.outputs["Result"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bg.inputs["Color"])
    bg.inputs["Strength"].default_value = look["world_strength"]

    sun_d = bpy.data.lights.new("Sun", "SUN")
    sun_d.energy = look["sun_strength"]
    sun_d.angle = math.radians(look["sun_angle"])
    sun_d.color = look["sun_color"]
    sun = link(bpy.data.objects.new("Sun", sun_d), "Lights")
    elev, az = look["sun_dir"]
    sun.rotation_euler = (math.radians(90 + elev), 0, math.radians(az))


def build_temple(tp: dict, M: Mats, look: dict) -> dict:
    """Parametric Nagara-style temple. Returns landmarks (world xyz)."""
    L = {}
    pw, pd, ph, ns = tp["plinth_w"], tp["plinth_d"], tp["plinth_h"], int(tp["plinth_steps"])
    # stepped plinth (jagati)
    step_h = ph / ns
    for i in range(ns):
        inset = i * 0.7
        box(f"plinth_{i}", (pw - 2 * inset, pd - 2 * inset, step_h), (0, 0, step_h * (i + 0.5)), M.trim, 0.06)
        # moulding lip
        box(f"plinth_lip_{i}", (pw - 2 * inset + 0.16, pd - 2 * inset + 0.16, 0.10),
            (0, 0, step_h * (i + 1) - 0.05), M.trim, 0.03)
    top = ph
    top_w, top_d = pw - 2 * (ns - 1) * 0.7, pd - 2 * (ns - 1) * 0.7
    # front stairs
    st_w, n_st = 4.2, max(4, int(ph / 0.22))
    sh = ph / n_st
    front = -pd / 2
    for i in range(n_st):
        depth = (n_st - i) * 0.34
        box(f"stair_{i}", (st_w, depth, sh), (0, front - depth / 2 + 0.01 + (ns - 1) * 0.0, sh * (i + 0.5)),
            M.trim, 0.02)
    # stair side walls
    for sgn in (-1, 1):
        box(f"stair_wall_{sgn}", (0.5, n_st * 0.34, ph + 0.35), (sgn * (st_w / 2 + 0.25), front - n_st * 0.17, (ph + 0.35) / 2),
            M.trim, 0.04)
    L["stair_base"] = (0.0, front - n_st * 0.34, 0.0)

    # ---- sanctum (garbhagriha) walls with ratha projections and mouldings
    sw, shh, sy = tp["sanctum_w"], tp["sanctum_h"], tp["sanctum_y"]
    plan = stepped_plan()
    hw = sw / 2
    secs = [(0, hw * 1.10), (0.35, hw * 1.10), (0.42, hw * 1.04), (0.80, hw * 1.04), (0.88, hw * 1.0),
            (shh * 0.55, hw * 1.0), (shh * 0.57, hw * 1.025), (shh * 0.62, hw * 1.025), (shh * 0.64, hw * 1.0),
            (shh - 0.5, hw * 1.0), (shh - 0.42, hw * 1.09), (shh - 0.2, hw * 1.09), (shh - 0.12, hw * 1.02),
            (shh, hw * 1.02)]
    loft("sanctum", plan, secs, M.temple, loc=(0, sy, top))
    # niches on the three outer faces of the sanctum
    for (dx, dy, rot) in ((1, 0, 0), (-1, 0, 0), (0, 1, 1)):
        nw, nh = 1.1, 1.8
        px = dx * (hw * 1.13 + 0.12)
        py = sy + dy * (hw * 1.13 + 0.12)
        size = (0.12, nw, nh) if rot == 0 else (nw, 0.12, nh)
        box(f"niche_{dx}_{dy}", size, (px, py, top + shh * 0.30 + 0.6), M.door, 0.02)

    # ---- shikhara: curvilinear stepped-plan loft with bhumi grooves
    sk_h, nb = tp["shikhara_h"], int(tp["bhumis"])
    base_hw = hw * 1.0
    top_ratio = tp["shikhara_top"]
    z0 = top + shh

    def prof(t):  # half width at t in 0..1 (curvilinear, rolls in near the top)
        return base_hw * (1 - (1 - top_ratio) * (t ** 1.55))

    secs = []
    for b in range(nb):
        t0, t1 = b / nb, (b + 1) / nb
        h0, h1 = t0 * sk_h, t1 * sk_h
        dh = h1 - h0
        w0, w1 = prof(t0), prof(t1)
        secs += [(h0, w0 * 0.965), (h0 + dh * 0.12, w0 * 1.0), (h1 - dh * 0.10, w1 * 1.02),
                 (h1 - dh * 0.02, w1 * 0.965)]
    loft("shikhara", plan, secs, M.temple, loc=(0, sy, z0))
    # urushringa: smaller attached spires on the three outer faces + front (sukanasa direction)
    if tp.get("urushringa", True):
        for k, (dx, dy) in enumerate(((1, 0), (-1, 0), (0, 1), (0, -1))):
            sub_h = sk_h * (0.50 if dy != -1 else 0.42)
            sub_hw = base_hw * 0.42
            ssecs = []
            nsb = max(3, nb // 2)
            for b in range(nsb):
                t0, t1 = b / nsb, (b + 1) / nsb
                h0, h1 = t0 * sub_h, t1 * sub_h
                dh = h1 - h0
                pw0 = sub_hw * (1 - 0.6 * t0 ** 1.4)
                pw1 = sub_hw * (1 - 0.6 * t1 ** 1.4)
                ssecs += [(h0, pw0 * 0.96), (h0 + dh * 0.12, pw0), (h1 - dh * 0.1, pw1 * 1.02), (h1, pw1 * 0.96)]
            cx, cy = dx * base_hw * 0.98, sy + dy * base_hw * 0.98
            loft(f"urushringa_{k}", plan, ssecs, M.temple, loc=(cx, cy, z0))
            revolve(f"uru_amalaka_{k}", [(0, 0), (sub_hw * 0.42, 0.02), (sub_hw * 0.5, 0.18), (sub_hw * 0.42, 0.34),
                                         (0.0, 0.38)], 24, M.trim, loc=(cx, cy, z0 + sub_h), ribs=(16, 0.06))
        # corner spirelets
        for k, (dx, dy) in enumerate(((1, 1), (-1, 1), (1, -1), (-1, -1))):
            sub_h = sk_h * 0.24
            sub_hw = base_hw * 0.24
            cx, cy = dx * base_hw * 0.86, sy + dy * base_hw * 0.86
            ssecs = [(0, sub_hw), (sub_h * 0.4, sub_hw * 0.9), (sub_h * 0.45, sub_hw * 0.95),
                     (sub_h * 0.85, sub_hw * 0.55), (sub_h, sub_hw * 0.5)]
            loft(f"corner_spire_{k}", plan, ssecs, M.temple, loc=(cx, cy, z0))
            revolve(f"corner_amalaka_{k}", [(0, 0), (sub_hw * 0.5, 0.02), (sub_hw * 0.6, 0.12), (0, 0.26)], 20,
                    M.trim, loc=(cx, cy, z0 + sub_h), ribs=(12, 0.06))
    zt = z0 + sk_h
    top_hw = prof(1.0)
    # griva (neck), amalaka, kalash
    revolve("griva", [(0, 0), (top_hw * 0.75, 0), (top_hw * 0.62, 0.35), (top_hw * 0.62, 0.5), (0, 0.5)], 32,
            M.trim, loc=(0, sy, zt))
    am_r = top_hw * 1.25
    revolve("amalaka", [(0, 0), (am_r * 0.55, 0.0), (am_r * 0.92, 0.12), (am_r, 0.35), (am_r * 0.92, 0.58),
                        (am_r * 0.55, 0.72), (0, 0.72)], 64, M.trim, loc=(0, sy, zt + 0.5), ribs=(32, 0.045))
    zk = zt + 0.5 + 0.72
    kh = tp["kalash_h"]
    kprof = [(0, 0), (0.35, 0), (0.40, 0.06), (0.22, 0.14), (0.42, 0.30), (0.52, 0.45), (0.45, 0.60),
             (0.18, 0.70), (0.16, 0.76), (0.30, 0.80), (0.10, 0.86), (0.08, 0.95), (0.0, 1.0)]
    revolve("kalash", [(r * kh * 0.75, z * kh) for r, z in kprof], 40, M.gold, loc=(0, sy, zk))
    L["spire_top"] = (0.0, sy, zk + kh)
    L["kalash"] = (0.0, sy, zk + kh * 0.45)
    L["amalaka"] = (0.0, sy, zt + 0.85)
    L["shikhara_mid"] = (0.0, sy - base_hw * 0.8, z0 + sk_h * 0.45)
    if tp.get("flag", True):
        pole_h = 3.2
        px = am_r * 0.2
        box("flag_pole", (0.07, 0.07, pole_h), (px, sy - 0.2, zk + pole_h / 2), M.gold, 0)
        bm = bmesh.new()
        fw, fh = 2.4, 1.1
        cols, rows = 16, 6
        verts = [[bm.verts.new((px + fw * i / cols, sy - 0.2, zk + pole_h - fh * (j / rows) * (1 - 0.55 * i / cols)))
                  for j in range(rows + 1)] for i in range(cols + 1)]
        for i in range(cols):
            for j in range(rows):
                bm.faces.new((verts[i][j], verts[i + 1][j], verts[i + 1][j + 1], verts[i][j + 1]))
        flag = mesh_obj("flag", bm, M.flag, smooth=True)
        wave = flag.modifiers.new("Wave", "WAVE")
        wave.use_normal = False
        wave.use_y = True
        wave.use_x = False
        wave.height = 0.18
        wave.width = 1.2
        wave.speed = 0.18
        wave.start_position_x = px
        wave.falloff_radius = 0
        L["flag"] = (px + fw * 0.5, sy - 0.2, zk + pole_h - 0.4)

    # ---- mandapa (hall) with pillared porch and pyramidal roof
    mw, md, mh, my = tp["mandapa_w"], tp["mandapa_d"], tp["mandapa_h"], tp["mandapa_y"]
    # antarala connector
    box("antarala", (sw * 0.6, abs(sy - my) - md / 2 + 0.5, mh * 0.92),
        (0, (sy - hw + my + md / 2) / 2, top + mh * 0.46), M.temple, 0.04)
    rect = stepped_plan(((0.35, 0.05),))
    secs = [(0, 1.06), (0.3, 1.06), (0.36, 1.0), (mh - 0.45, 1.0), (mh - 0.38, 1.07), (mh - 0.12, 1.07),
            (mh, 1.02)]
    inner_w, inner_d = mw * 0.78, md * 0.70
    loft("mandapa_core", rect, [(z, s) for z, s in secs], M.temple, loc=(0, my + md * 0.12, top),
         sxy=(inner_w / 2, inner_d / 2))
    # porch floor + pillars along the front and sides
    npil = max(2, int(tp["pillars"]))
    porch_front = my - md / 2
    for i in range(npil):
        x = -mw / 2 + 0.45 + (mw - 0.9) * i / (npil - 1)
        if abs(x) < 1.3:
            continue  # keep the doorway axis open
        pillar(f"pillar_f{i}", (x, porch_front + 0.5, top), mh - 0.35, M)
    for sgn in (-1, 1):
        for i in range(1, 3):
            y = porch_front + 0.5 + i * (md * 0.32)
            pillar(f"pillar_s{sgn}{i}", (sgn * (mw / 2 - 0.45), y, top), mh - 0.35, M)
    # entablature
    box("mandapa_beam", (mw + 0.2, md + 0.2, 0.42), (0, my, top + mh - 0.21), M.trim, 0.05)
    box("mandapa_eave", (mw + 0.9, md + 0.9, 0.16), (0, my, top + mh + 0.06), M.trim, 0.04)
    # pyramidal roof (phamsana) of stacked tiers
    nt_ = int(tp["roof_tiers"])
    rz = top + mh + 0.14
    rw, rd = mw * 0.98, md * 0.98
    tier_h = 0.55
    for i in range(nt_):
        f = 1 - 0.13 * i
        box(f"roof_tier_{i}", (rw * f, rd * f, tier_h * 0.72), (0, my, rz + tier_h * (i + 0.36)), M.temple, 0.08)
        box(f"roof_band_{i}", (rw * f + 0.25, rd * f + 0.25, tier_h * 0.22),
            (0, my, rz + tier_h * (i + 0.85)), M.trim, 0.05)
    rtop = rz + tier_h * nt_
    revolve("mandapa_bell", [(0, 0), (1.3, 0), (1.25, 0.25), (0.8, 0.6), (0.35, 0.8), (0.0, 0.85)], 40, M.trim,
            loc=(0, my, rtop))
    revolve("mandapa_kalash", [(r * 0.55, z * 0.9) for r, z in kprof], 32, M.gold, loc=(0, my, rtop + 0.85))
    L["mandapa_top"] = (0.0, my, rtop + 1.75)
    # doorway on the core's front face
    core_front = my + md * 0.12 - inner_d / 2 * 1.06
    dw, dh = 1.7, 2.9
    box("door", (dw, 0.30, dh), (0, core_front - 0.02, top + 0.36 + dh / 2), M.door, 0.01)
    for sgn in (-1, 1):
        box(f"door_jamb_{sgn}", (0.32, 0.4, dh + 0.3), (sgn * (dw / 2 + 0.16), core_front - 0.08, top + 0.36 + (dh + 0.3) / 2),
            M.door_frame, 0.03)
    box("door_lintel", (dw + 1.0, 0.45, 0.38), (0, core_front - 0.1, top + 0.36 + dh + 0.3), M.door_frame, 0.04)
    box("door_crown", (dw + 0.4, 0.3, 0.5), (0, core_front - 0.12, top + 0.36 + dh + 0.72), M.trim, 0.06)
    L["gate"] = (0.0, core_front - 0.2, top + 0.36 + dh / 2)
    L["mandapa_front"] = (0.0, porch_front, top + mh * 0.5)
    L["base"] = (0.0, front, 0.0)
    L["temple_center"] = (0.0, 0.0, (zk + kh) * 0.36)
    L["temple_height"] = zk + kh
    L["footprint"] = (pw, pd)
    return L


def pillar(name, base, h, M):
    x, y, z = base
    box(name + "_base", (0.62, 0.62, 0.35), (x, y, z + 0.175), M.trim, 0.04)
    revolve(name + "_shaft", [(0, 0), (0.22, 0), (0.22, h * 0.15), (0.26, h * 0.18), (0.2, h * 0.22), (0.19, h * 0.78),
                              (0.25, h * 0.82), (0.2, h * 0.86), (0.2, h - 0.25), (0, h - 0.25)], 16, M.temple,
            loc=(x, y, z + 0.35), smooth=True)
    box(name + "_cap", (0.65, 0.65, 0.25), (x, y, z + 0.35 + h - 0.25 - 0.125 + 0.125), M.trim, 0.04)


# --------------------------------------------------------------------------
# environment
# --------------------------------------------------------------------------

def build_ground(M: Mats, L: dict, env: dict, look: dict):
    pw, pd = L["footprint"]
    # snowy ground with gentle drifts that stay flat near the temple
    size, res = 420.0, 160
    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=res, y_segments=res, size=size / 2)
    nz = mathutils.noise
    for v in bm.verts:
        x, y = v.co.x, v.co.y
        r = math.hypot(x / (pw * 0.5 + 14), y / (pd * 0.5 + 18))
        k = min(1.0, max(0.0, (r - 1.0) / 2.5))
        k = k * k * (3 - 2 * k)
        h = nz.fractal(Vector((x * 0.025, y * 0.025, 0.3)), 0.8, 2.0, 4) * 1.6
        h += nz.noise(Vector((x * 0.12, y * 0.12, 1.7))) * 0.25
        v.co.z = h * k - 0.02
    ground = mesh_obj("ground", bm, M.snow, smooth=True, cname="Environment")
    if env.get("courtyard", True):
        cw, cd = pw + 16, pd + 18
        box("courtyard", (cw, cd, 0.12), (0, 0, 0.04), M.pave, 0.02, cname="Environment")
        box("approach", (6.0, 40.0, 0.12), (0, -cd / 2 - 20, 0.04), M.pave, 0.02, cname="Environment")
        # low boundary wall with a gap at the front
        wall_h = 0.5
        for sgn in (-1, 1):
            box(f"cwall_side_{sgn}", (0.5, cd, wall_h), (sgn * cw / 2, 0, wall_h / 2), M.trim, 0.06, cname="Environment")
            box(f"cwall_front_{sgn}", (cw / 2 - 3.5, 0.5, wall_h), (sgn * (cw / 4 + 1.75), -cd / 2, wall_h / 2), M.trim,
                0.06, cname="Environment")
        box("cwall_back", (cw, 0.5, wall_h), (0, cd / 2, wall_h / 2), M.trim, 0.06, cname="Environment")
        L["courtyard"] = (cw, cd)
    else:
        L["courtyard"] = (pw + 4, pd + 4)


def build_mountains(M: Mats, look: dict):
    """Polar ring of ridged-noise peaks, snow on flats, rock on steep faces, hazed by distance."""
    nz = mathutils.noise
    segs, rads = 480, 70
    r0, r1 = 210.0, 700.0
    bm = bmesh.new()
    grid = []
    for j in range(rads + 1):
        t = j / rads
        r = r0 + (r1 - r0) * (t ** 1.3)
        row = []
        for i in range(segs):
            a = 2 * math.pi * i / segs
            x, y = r * math.cos(a), r * math.sin(a)
            ramp_in = min(1.0, t * 1.15)
            env = (ramp_in * ramp_in * (3 - 2 * ramp_in)) * (1 - 0.25 * t)
            rid = nz.ridged_multi_fractal(Vector((x * 0.0032, y * 0.0032, 0.5)), 0.9, 2.1, 6, 1.0, 2.0)
            big = 0.5 + 0.5 * nz.noise(Vector((x * 0.0016, y * 0.0016, 7.0)))
            h = (max(0.0, rid) ** 1.5) * 48 * env * (0.35 + big) + big * 22 * env
            row.append(bm.verts.new((x, y, max(-1.0, h - 2.0))))
        grid.append(row)
    for j in range(rads):
        for i in range(segs):
            k = (i + 1) % segs
            bm.faces.new((grid[j][i], grid[j][k], grid[j + 1][k], grid[j + 1][i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mat = new_material("mountain")
    nt = mat.node_tree
    p = nt.nodes.get("Principled BSDF")
    set_input(p, "Roughness", 0.8)
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(geo.outputs["Normal"], sep.inputs[0])
    nzt = nt.nodes.new("ShaderNodeTexNoise")
    nzt.inputs["Scale"].default_value = 0.05
    add = nt.nodes.new("ShaderNodeMath")
    add.operation = "MULTIPLY_ADD"
    nt.links.new(nzt.outputs["Fac"], add.inputs[0])
    add.inputs[1].default_value = 0.3
    nt.links.new(sep.outputs[2], add.inputs[2])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.80
    ramp.color_ramp.elements[0].color = (*look["rock"], 1)
    ramp.color_ramp.elements[1].position = 0.88
    ramp.color_ramp.elements[1].color = (*look["snow"], 1)
    nt.links.new(add.outputs[0], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], p.inputs["Base Color"])
    add_distance_haze(mat, look["haze"], look["haze_dist"] * 1.6)
    obj = mesh_obj("mountains", bm, mat, smooth=True, cname="Environment")
    obj.visible_shadow = False
    return obj


def build_rocks(M: Mats, L: dict, n: int, seed: int):
    rnd = random.Random(seed)
    cw, cd = L["courtyard"]
    base = bmesh.new()
    bmesh.ops.create_icosphere(base, subdivisions=2, radius=1.0)
    for v in base.verts:
        v.co *= 1 + 0.25 * mathutils.noise.noise(v.co * 1.7)
    me = bpy.data.meshes.new("rock_mesh")
    base.to_mesh(me)
    base.free()
    me.materials.append(M.rock)
    snowcap = bmesh.new()
    bmesh.ops.create_icosphere(snowcap, subdivisions=2, radius=1.0)
    for v in snowcap.verts:
        v.co *= 1 + 0.25 * mathutils.noise.noise(v.co * 1.7)
        v.co.z = max(v.co.z, 0.05) * 1.05 + 0.06
    me2 = bpy.data.meshes.new("rock_snow_mesh")
    snowcap.to_mesh(me2)
    snowcap.free()
    me2.materials.append(M.snow)
    if hasattr(me, "shade_smooth"):
        me.shade_smooth()
        me2.shade_smooth()
    placed = 0
    tries = 0
    while placed < n and tries < n * 30:
        tries += 1
        x = rnd.uniform(-90, 90)
        y = rnd.uniform(-90, 110)
        if abs(x) < cw / 2 + 2 and abs(y) < cd / 2 + 2:
            continue
        if abs(x) < 6 and y < 0:  # keep the approach path clear
            continue
        s = rnd.uniform(0.4, 2.6) * (1 + max(0, (math.hypot(x, y) - 40) / 60))
        rot = (rnd.uniform(0, 3), rnd.uniform(0, 3), rnd.uniform(0, 6))
        for mesh in (me, me2):
            o = link(bpy.data.objects.new("rock", mesh), "Environment")
            o.location = (x, y, -0.25 * s)
            o.scale = (s * rnd.uniform(0.8, 1.3), s, s * rnd.uniform(0.55, 0.9))
            o.rotation_euler = (0, 0, rot[2])
        placed += 1


def build_houses(M: Mats, L: dict, n: int, seed: int):
    rnd = random.Random(seed + 5)
    cw, cd = L["courtyard"]
    spots = []
    tries = 0
    while len(spots) < n and tries < 400:
        tries += 1
        # a loose village band behind and beside the temple (visible over the roofline)
        x = rnd.uniform(-45, 45)
        y = rnd.uniform(cd / 2 + 6, cd / 2 + 55)
        if abs(x) < cw / 2 and y < cd / 2 + 10:
            continue
        if any(math.hypot(x - a, y - b) < 11 for a, b in spots):
            continue
        spots.append((x, y))
    for k, (x, y) in enumerate(spots):
        w, d, h = rnd.uniform(5, 9), rnd.uniform(4, 7), rnd.uniform(2.6, 4.2)
        rot = rnd.choice([0, math.pi / 2]) + rnd.uniform(-0.15, 0.15)
        objs = [box(f"house_{k}", (w, d, h), (0, 0, h / 2), M.house, 0.05, cname="Environment")]
        # gable roof as a lofted triangle prism
        bm = bmesh.new()
        hw_, hd_, rh = w / 2 + 0.35, d / 2 + 0.35, rnd.uniform(1.2, 2.0)
        vs = [bm.verts.new(c) for c in ((-hw_, -hd_, h), (hw_, -hd_, h), (0, -hd_, h + rh),
                                         (-hw_, hd_, h), (hw_, hd_, h), (0, hd_, h + rh))]
        for f in ((0, 1, 2), (5, 4, 3), (0, 2, 5, 3), (1, 4, 5, 2), (0, 3, 4, 1)):
            bm.faces.new([vs[i] for i in f])
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        objs.append(mesh_obj(f"roof_{k}", bm, M.snow, cname="Environment"))
        for o in objs:
            o.rotation_euler = (0, 0, rot)
            o.location = (x, y, 0)


def build_precip(kind: str, count: int, M: Mats, center=(0, 2, 0)):
    """Rain / snowfall with Geometry Nodes: deterministic (driven by Scene Time), no caches."""
    obj_me = bpy.data.meshes.new(f"{kind}_emitter")
    obj = link(bpy.data.objects.new(f"{kind}", obj_me), "Environment")
    obj.location = center
    ng = bpy.data.node_groups.new(f"{kind}_gn", "GeometryNodeTree")
    if hasattr(ng, "interface"):
        ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
        ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    n, lk = ng.nodes, ng.links
    gin = n.new("NodeGroupInput")
    gout = n.new("NodeGroupOutput")
    box_x, box_y, box_h = 60.0, 56.0, 40.0  # kept clear of the default camera (~43 m out)
    pts = n.new("GeometryNodePoints")
    pts.inputs["Count"].default_value = count
    idx = n.new("GeometryNodeInputIndex")
    rnd_v = n.new("FunctionNodeRandomValue")
    rnd_v.data_type = "FLOAT_VECTOR"
    rnd_v.inputs["Min"].default_value = (-box_x / 2, -box_y / 2, 0)
    rnd_v.inputs["Max"].default_value = (box_x / 2, box_y / 2, 1)
    lk.new(idx.outputs[0], rnd_v.inputs["ID"])
    st = n.new("GeometryNodeInputSceneTime")
    speed = 9.0 if kind == "rain" else 1.1
    sepv = n.new("ShaderNodeSeparateXYZ")
    lk.new(rnd_v.outputs["Value"], sepv.inputs[0])
    # z = box_h * fract(r - t * speed / box_h)
    mul = n.new("ShaderNodeMath")
    mul.operation = "MULTIPLY"
    lk.new(st.outputs["Seconds"], mul.inputs[0])
    mul.inputs[1].default_value = -speed / box_h
    addz = n.new("ShaderNodeMath")
    addz.operation = "ADD"
    lk.new(sepv.outputs[2], addz.inputs[0])
    lk.new(mul.outputs[0], addz.inputs[1])
    fr = n.new("ShaderNodeMath")
    fr.operation = "FRACT"
    lk.new(addz.outputs[0], fr.inputs[0])
    sc = n.new("ShaderNodeMath")
    sc.operation = "MULTIPLY"
    lk.new(fr.outputs[0], sc.inputs[0])
    sc.inputs[1].default_value = box_h
    comb = n.new("ShaderNodeCombineXYZ")
    lk.new(sepv.outputs[0], comb.inputs[0])
    lk.new(sepv.outputs[1], comb.inputs[1])
    lk.new(sc.outputs[0], comb.inputs[2])
    setp = n.new("GeometryNodeSetPosition")
    lk.new(pts.outputs[0], setp.inputs["Geometry"])
    lk.new(comb.outputs[0], setp.inputs["Position"])
    inst = n.new("GeometryNodeInstanceOnPoints")
    if kind == "rain":
        cyl = n.new("GeometryNodeMeshCylinder")
        cyl.inputs["Vertices"].default_value = 4
        cyl.inputs["Radius"].default_value = 0.006
        cyl.inputs["Depth"].default_value = 0.6
        lk.new(cyl.outputs["Mesh"], inst.inputs["Instance"])
    else:
        ico = n.new("GeometryNodeMeshIcoSphere")
        ico.inputs["Radius"].default_value = 0.035
        ico.inputs["Subdivisions"].default_value = 1
        lk.new(ico.outputs["Mesh"], inst.inputs["Instance"])
    lk.new(setp.outputs[0], inst.inputs["Points"])
    real = n.new("GeometryNodeRealizeInstances")
    lk.new(inst.outputs[0], real.inputs[0])
    setm = n.new("GeometryNodeSetMaterial")
    lk.new(real.outputs[0], setm.inputs["Geometry"])
    mat = principled(f"{kind}_mat", (0.75, 0.8, 0.9) if kind == "rain" else (1, 1, 1), 0.3,
                     emission=(0.6, 0.7, 0.85) if kind == "rain" else None, emission_strength=0.6 if kind == "rain" else 0)
    setm.inputs["Material"].default_value = mat
    lk.new(setm.outputs[0], gout.inputs[0])
    mod = obj.modifiers.new("precip", "NODES")
    mod.node_group = ng
    obj.visible_shadow = False
    return obj


def build_accent_lines(M: Mats):
    """dark_cutaway: glowing edge lines on the temple (wireframe of a decimated duplicate)."""
    for o in list(coll("Temple").objects):
        if o.type != "MESH" or o.name.startswith(("flag", "door")):
            continue
        if not (o.name.startswith(("sanctum", "shikhara", "mandapa_core", "plinth_0", "roof_tier"))):
            continue
        d = o.copy()
        d.data = o.data.copy()
        d.modifiers.clear()
        d.data.materials.clear()
        d.data.materials.append(M.accent)
        w = d.modifiers.new("lines", "WIREFRAME")
        w.thickness = 0.035
        w.use_replace = True
        w.use_even_offset = True
        d.name = o.name + "_lines"
        d.visible_shadow = False
        link(d, "Accent")


# --------------------------------------------------------------------------
# crowd: faceless mannequins with a procedural (driver-based) walk cycle
# --------------------------------------------------------------------------

def capsule_mesh(name, length, r_top, r_bot, mat, segs=12, flat=1.0):
    """Hanging limb: pivot at origin, extends to -length along Z. Rounded caps."""
    prof = []
    cap = 4
    for i in range(cap + 1):  # bottom cap
        a = -math.pi / 2 + (math.pi / 2) * i / cap
        prof.append((r_bot * math.cos(a), -length + r_bot * math.sin(a)))
    for i in range(cap + 1):  # top cap
        a = (math.pi / 2) * i / cap
        prof.append((r_top * math.cos(a), r_top * math.sin(a)))
    bm = bmesh.new()
    rings = []
    for r, z in prof:
        if r < 1e-4:
            rings.append([bm.verts.new((0, 0, z))])
        else:
            rings.append([bm.verts.new((r * math.cos(2 * math.pi * i / segs) * flat,
                                        r * math.sin(2 * math.pi * i / segs), z)) for i in range(segs)])
    for a, b in zip(rings, rings[1:]):
        for i in range(segs):
            j = (i + 1) % segs
            if len(a) == 1:
                bm.faces.new((a[0], b[i], b[j]))
            elif len(b) == 1:
                bm.faces.new((a[i], a[j], b[0]))
            else:
                bm.faces.new((a[i], a[j], b[j], b[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    if hasattr(me, "shade_smooth"):
        me.shade_smooth()
    me.materials.append(mat)
    return me


def torso_mesh(mat):
    # revolved torso, hip (z=0) up to neck; flattened front-back
    prof = [(0.0, -0.06), (0.15, -0.04), (0.165, 0.05), (0.14, 0.18), (0.155, 0.32), (0.185, 0.45),
            (0.19, 0.52), (0.15, 0.58), (0.06, 0.62), (0.05, 0.68), (0.0, 0.70)]
    bm = bmesh.new()
    segs = 16
    rings = []
    for r, z in prof:
        if r < 1e-4:
            rings.append([bm.verts.new((0, 0, z))])
        else:
            rings.append([bm.verts.new((r * math.cos(2 * math.pi * i / segs), 0.68 * r * math.sin(2 * math.pi * i / segs), z))
                          for i in range(segs)])
    for a, b in zip(rings, rings[1:]):
        for i in range(segs):
            j = (i + 1) % segs
            if len(a) == 1:
                bm.faces.new((a[0], b[i], b[j]))
            elif len(b) == 1:
                bm.faces.new((a[i], a[j], b[0]))
            else:
                bm.faces.new((a[i], a[j], b[j], b[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new("mq_torso")
    bm.to_mesh(me)
    bm.free()
    if hasattr(me, "shade_smooth"):
        me.shade_smooth()
    me.materials.append(mat)
    return me


def head_mesh(mat):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=16, v_segments=10, radius=0.105)
    for v in bm.verts:
        v.co.z *= 1.18
        v.co.y *= 0.95
        v.co.z += 0.125
    me = bpy.data.meshes.new("mq_head")
    bm.to_mesh(me)
    bm.free()
    if hasattr(me, "shade_smooth"):
        me.shade_smooth()
    me.materials.append(mat)
    return me


def driver(obj, path, index, expr):
    fc = obj.driver_add(path, index)
    fc.driver.type = "SCRIPTED"
    fc.driver.expression = expr
    for m in list(fc.modifiers):
        fc.modifiers.remove(m)
    return fc


def default_crowd_areas(L: dict):
    cw, cd = L["courtyard"]
    pw, pd = L["footprint"]
    front = -pd / 2
    return [
        {"type": "path", "from": [0, -cd / 2 - 30], "to": [0, front - 3], "width": 5.0, "weight": 0.45},
        {"type": "area", "center": [0, front - 5.5], "size": [cw - 8, 6], "weight": 0.30},
        {"type": "path", "from": [-pw / 2 - 3, front - 2], "to": [-pw / 2 - 3, pd / 2], "width": 3, "weight": 0.12},
        {"type": "path", "from": [pw / 2 + 3, pd / 2], "to": [pw / 2 + 3, front - 2], "width": 3, "weight": 0.12},
    ]


def build_crowd(cp: dict, M: Mats, L: dict, fps: int, n_frames: int):
    count = int(cp.get("count", 0))
    if count <= 0:
        return []
    rnd = random.Random(int(cp.get("seed", 11)))
    areas = cp.get("areas") or default_crowd_areas(L)
    pw, pd = L["footprint"]
    meshes = {
        "torso": torso_mesh(M.people),
        "head": head_mesh(M.people),
        "thigh": capsule_mesh("mq_thigh", 0.44, 0.085, 0.062, M.people),
        "shin": capsule_mesh("mq_shin", 0.43, 0.058, 0.042, M.people),
        "foot": capsule_mesh("mq_foot", 0.16, 0.045, 0.04, M.people, segs=10),
        "uarm": capsule_mesh("mq_uarm", 0.29, 0.05, 0.042, M.people, segs=10),
        "farm": capsule_mesh("mq_farm", 0.29, 0.04, 0.034, M.people, segs=10),
    }
    weights = [a.get("weight", 1.0) for a in areas]
    duration = n_frames / fps
    people = []
    attempts = 0
    while len(people) < count and attempts < count * 60:
        attempts += 1
        a = rnd.choices(areas, weights)[0]
        if a["type"] == "path":
            p0, p1 = Vector((*a["from"], 0)), Vector((*a["to"], 0))
            d = (p1 - p0)
            if d.length < 1e-3:
                continue
            dn = d.normalized()
            side = Vector((-dn.y, dn.x, 0))
            t = rnd.random()
            pos = p0 + d * t + side * rnd.uniform(-a.get("width", 3) / 2, a.get("width", 3) / 2)
            direction = dn if rnd.random() < a.get("forward_ratio", 0.65) else -dn
        else:
            c, s = a["center"], a["size"]
            pos = Vector((c[0] + rnd.uniform(-s[0] / 2, s[0] / 2), c[1] + rnd.uniform(-s[1] / 2, s[1] / 2), 0))
            ang = rnd.uniform(0, 2 * math.pi)
            direction = Vector((math.cos(ang), math.sin(ang), 0))
        speed = cp.get("speed", 1.25) * rnd.uniform(0.8, 1.15)
        if a.get("standing_ratio", 0.12) > rnd.random():
            speed = 0.0
        half = direction * speed * duration / 2
        start, end = pos - half, pos + half
        # reject: path crosses the temple plinth or another walker's start spot
        def inside(p):
            return abs(p.x) < pw / 2 + 0.6 and abs(p.y) < pd / 2 + 0.6
        if any(inside(start + (end - start) * k / 6) for k in range(7)):
            continue
        if any((pp["mid"] - pos).length < 1.1 for pp in people):
            continue
        people.append({"mid": pos, "dir": direction, "speed": speed})

    mid_frame = 1 + (n_frames - 1) / 2
    objs = []
    for k, pp in enumerate(people):
        s = rnd.uniform(0.9, 1.07)
        hip = 0.93 * s
        root = link(bpy.data.objects.new(f"mq_{k:02d}", None), "Crowd")
        root.empty_display_size = 0.3
        yaw = math.atan2(pp["dir"].y, pp["dir"].x) - math.pi / 2  # local +Y = forward
        root.rotation_euler = (0, 0, yaw)
        root.scale = (s, s, s)
        v = pp["speed"]
        freq = (v / (1.45 * s)) if v > 0 else 0.0     # strides per second (1 cycle = 2 steps)
        w = 2 * math.pi * freq / fps                    # radians per frame
        ph = rnd.uniform(0, 2 * math.pi)
        mx, my_ = pp["mid"].x, pp["mid"].y
        vx, vy = pp["dir"].x * v / fps, pp["dir"].y * v / fps
        if v > 0:
            driver(root, "location", 0, f"{mx:.4f}+{vx:.6f}*(frame-{mid_frame:.2f})")
            driver(root, "location", 1, f"{my_:.4f}+{vy:.6f}*(frame-{mid_frame:.2f})")
            driver(root, "location", 2, f"{hip:.4f}+0.028*cos(2*(frame*{w:.6f}+{ph:.4f}))")
        else:
            root.location = (mx, my_, hip)
        P = f"(frame*{w:.6f}+{ph:.4f})"
        amp = 0.42 if v > 0 else 0.0

        def part(name, mesh_key, parent, loc, rot=(0, 0, 0)):
            o = link(bpy.data.objects.new(f"mq_{k:02d}_{name}", meshes[mesh_key]), "Crowd")
            o.parent = parent
            o.location = loc
            o.rotation_euler = rot
            return o

        torso = part("torso", "torso", root, (0, 0, 0))
        if v > 0:
            driver(torso, "rotation_euler", 1, f"0.05*sin({P})")
            driver(torso, "rotation_euler", 2, f"0.08*sin({P})")
            torso.rotation_euler[0] = 0.06  # slight forward lean
        part("head", "head", torso, (0, 0.01, 0.66))
        for side, sgn, off in (("L", -1, 0.0), ("R", 1, math.pi)):
            th = part(f"thigh{side}", "thigh", root, (sgn * 0.095, 0, -0.02))
            sh = part(f"shin{side}", "shin", th, (0, 0, -0.44))
            ft = part(f"foot{side}", "foot", sh, (0, 0.0, -0.43), (-math.pi / 2, 0, 0))
            ft.location = (0, 0.03, -0.45)
            ua = part(f"uarm{side}", "uarm", torso, (sgn * 0.215, 0, 0.53), (0, sgn * -0.08, 0))
            fa = part(f"farm{side}", "farm", ua, (0, 0, -0.29))
            if v > 0:
                driver(th, "rotation_euler", 0, f"{amp:.3f}*sin({P}+{off:.4f})")
                driver(sh, "rotation_euler", 0, f"-0.32-0.30*sin({P}+{off:.4f}+1.35)")
                driver(ua, "rotation_euler", 0, f"-{amp * 0.75:.3f}*sin({P}+{off:.4f})")
                driver(fa, "rotation_euler", 0, f"0.30+0.18*sin({P}+{off:.4f}-0.6)")
            else:
                sh.rotation_euler[0] = -0.05
                fa.rotation_euler[0] = 0.15
        objs.append(root)
    return objs


# --------------------------------------------------------------------------
# camera
# --------------------------------------------------------------------------

def build_camera(shot: dict, cam_p: dict, L: dict, n_frames: int):
    move = (shot.get("camera") or {}).get("move", "static")
    strength = float((shot.get("camera") or {}).get("strength", 0.6))
    ease = EASES.get((shot.get("camera") or {}).get("ease", "inOutSine"), EASES["inOutSine"])
    tgt = Vector(cam_p.get("target") or L["temple_center"])
    dist = float(cam_p["distance"])
    elev = math.radians(cam_p["elevation_deg"])
    az0 = math.radians(cam_p["azimuth_deg"])

    cam_d = bpy.data.cameras.new("Camera")
    cam_d.lens = cam_p["lens"]
    cam_d.sensor_fit = "AUTO"
    cam_d.sensor_width = 36.0
    cam_d.clip_start = 0.3
    cam_d.clip_end = 3000
    cam = link(bpy.data.objects.new("Camera", cam_d), "Camera")
    bpy.context.scene.camera = cam
    target = link(bpy.data.objects.new("CamTarget", None), "Camera")
    tr = cam.constraints.new("TRACK_TO")
    tr.target = target
    tr.track_axis = "TRACK_NEGATIVE_Z"
    tr.up_axis = "UP_Y"

    def pose(u):
        e = ease(u)
        az, d, el, t = az0, dist, elev, tgt.copy()
        if move == "orbit_left":
            az = az0 - math.radians(70 * strength) * (e - 0.5)
        elif move == "orbit_right":
            az = az0 + math.radians(70 * strength) * (e - 0.5)
        elif move == "push_in":
            d = dist * (1 - 0.45 * strength * e)
        elif move == "pull_out":
            d = dist * (1 - 0.45 * strength * (1 - e))
        elif move == "crane_up":
            el = elev + math.radians(30 * strength) * (e - 0.35)
            t = t + Vector((0, 0, 2.5 * strength * e))
        elif move == "crane_down":
            el = elev + math.radians(30 * strength) * (0.65 - e)
            t = t + Vector((0, 0, 2.5 * strength * (1 - e)))
        pos = t + Vector((d * math.cos(el) * math.cos(az), d * math.cos(el) * math.sin(az), d * math.sin(el)))
        if move in ("pan_left", "pan_right"):
            sgn = 1 if move == "pan_left" else -1
            fwd = (t - pos)
            ang = sgn * math.radians(24 * strength) * (e - 0.5)
            rot = mathutils.Matrix.Rotation(ang, 3, "Z")
            t = pos + rot @ fwd
        return pos, t

    for f in range(n_frames):
        u = f / max(1, n_frames - 1)
        pos, t = pose(u)
        cam.location = pos
        target.location = t
        cam.keyframe_insert("location", frame=f + 1)
        target.keyframe_insert("location", frame=f + 1)

    # tilt-shift-ish DOF: blur sized as a fraction of frame height for objects at 2x focus distance
    dof = float(cam_p.get("dof", 0.55))
    if dof > 0:
        cam_d.dof.use_dof = True
        cam_d.dof.focus_object = target
        coc_mm = 0.005 * dof * 36.0  # target CoC at infinity on the 36 mm long side
        f = cam_d.lens
        fstop = (f * f) / (dist * 1000.0 * max(coc_mm, 1e-4))
        cam_d.dof.aperture_fstop = max(0.02, fstop)
        cam_d.dof.aperture_blades = 7
    return cam, target


# --------------------------------------------------------------------------
# projection of an AI still onto the blockout
# --------------------------------------------------------------------------

def apply_subject_image(path: str, mix: float, frame: int, cam, M: Mats):
    img = bpy.data.images.load(str(path))
    scene = bpy.context.scene
    scene.frame_set(frame + 1)
    proj_d = cam.data.copy()
    proj = link(bpy.data.objects.new("ProjectorCam", proj_d), "Camera")
    proj.matrix_world = cam.matrix_world.copy()
    proj_d.dof.use_dof = False
    w, h = img.size
    for mat in (M.temple, M.trim, M.door, M.door_frame):
        nt = mat.node_tree
        p = nt.nodes.get("Principled BSDF")
        base_link = p.inputs["Base Color"].links
        base_src = base_link[0].from_socket if base_link else None
        uv = nt.nodes.new("ShaderNodeUVMap")
        uv.uv_map = "ProjUV"
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = img
        tex.extension = "CLIP"
        nt.links.new(uv.outputs["UV"], tex.inputs["Vector"])
        # mask = inside 0..1 (CLIP returns alpha 0 outside)
        mm = nt.nodes.new("ShaderNodeMath")
        mm.operation = "MULTIPLY"
        nt.links.new(tex.outputs["Alpha"], mm.inputs[0])
        mm.inputs[1].default_value = mix
        mx = nt.nodes.new("ShaderNodeMix")
        mx.data_type = "RGBA"
        nt.links.new(mm.outputs[0], mx.inputs["Factor"])
        if base_src is not None:
            nt.links.new(base_src, mx.inputs["A"])
        else:
            mx.inputs["A"].default_value = p.inputs["Base Color"].default_value[:]
        nt.links.new(tex.outputs["Color"], mx.inputs["B"])
        nt.links.new(mx.outputs["Result"], p.inputs["Base Color"])
    for o in coll("Temple").objects:
        if o.type != "MESH":
            continue
        me = o.data
        if "ProjUV" not in me.uv_layers:
            me.uv_layers.new(name="ProjUV")
        m = o.modifiers.new("Project", "UV_PROJECT")
        m.uv_layer = "ProjUV"
        m.projector_count = 1
        m.projectors[0].object = proj
        m.aspect_x = w / h if w >= h else 1.0
        m.aspect_y = 1.0 if w >= h else h / w
    print(f"[blender_hero] projected {path} ({w}x{h}) from shot frame {frame}")


# --------------------------------------------------------------------------
# render setup
# --------------------------------------------------------------------------

def try_set(obj, attr, values):
    for v in values:
        try:
            setattr(obj, attr, v)
            return v
        except (TypeError, ValueError, AttributeError):
            continue
    return None


def setup_gpu() -> str:
    """Enable the best Cycles GPU backend (OptiX > CUDA > HIP > Metal > oneAPI). Returns device label."""
    try:
        prefs = bpy.context.preferences.addons["cycles"].preferences
    except KeyError:
        return "CPU"
    for backend in ("OPTIX", "CUDA", "HIP", "METAL", "ONEAPI"):
        try:
            prefs.compute_device_type = backend
        except (TypeError, ValueError):
            continue
        try:
            prefs.refresh_devices()
        except Exception:
            prefs.get_devices()
        devs = [d for d in prefs.devices if d.type == backend]
        if devs:
            for d in prefs.devices:
                d.use = d.type == backend
            return f"{backend}: " + ", ".join(d.name for d in devs)
    try:
        prefs.compute_device_type = "NONE"
    except Exception:
        pass
    return "CPU"


def setup_render(shot, params, look, preview, engine_arg, samples_arg, out_frames: Path):
    sc = bpy.context.scene
    fps = int(shot.get("fps", 30))
    W, H = int(shot.get("width", 1080)), int(shot.get("height", 1920))
    if preview:
        W, H = W // 2, H // 2
    sc.render.resolution_x, sc.render.resolution_y = W, H
    sc.render.resolution_percentage = 100
    sc.render.fps = fps
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_mode = "RGB"
    sc.render.film_transparent = False
    sc.render.use_motion_blur = float(params["camera"].get("motion_blur", 0.5)) > 0
    sc.render.motion_blur_shutter = float(params["camera"].get("motion_blur", 0.5))
    sc.render.use_persistent_data = True
    sc.view_settings.view_transform = "AgX" if try_set(sc.view_settings, "view_transform", ["AgX"]) else sc.view_settings.view_transform
    try_set(sc.view_settings, "look", [f"AgX - {look['look']}", look["look"], "None"])
    sc.view_settings.exposure = look["exposure"]

    engine = engine_arg or "cycles"
    device = "CPU"
    if engine == "eevee":
        eng = try_set(sc.render, "engine", ["BLENDER_EEVEE_NEXT", "BLENDER_EEVEE"])
        ee = sc.eevee
        ee.taa_render_samples = samples_arg or (32 if preview else 128)
        for a, v in (("use_raytracing", True), ("use_shadows", True), ("use_gtao", True)):
            if hasattr(ee, a):
                setattr(ee, a, v)
        device = f"EEVEE ({eng})"
    else:
        sc.render.engine = "CYCLES"
        cy = sc.cycles
        gpu = setup_gpu()
        cy.device = "GPU" if gpu != "CPU" else "CPU"
        device = gpu
        spp = samples_arg or (params["samples"]["preview"] if preview else params["samples"]["final"])
        cy.samples = spp
        cy.use_adaptive_sampling = True
        cy.adaptive_threshold = 0.02 if preview else 0.01
        cy.use_denoising = True
        if gpu.startswith("OPTIX"):
            try_set(cy, "denoiser", ["OPTIX", "OPENIMAGEDENOISE"])
        else:
            try_set(cy, "denoiser", ["OPENIMAGEDENOISE"])
        if hasattr(cy, "denoising_use_gpu"):
            cy.denoising_use_gpu = gpu != "CPU"
        try_set(cy, "denoising_input_passes", ["RGB_ALBEDO_NORMAL"])
        cy.max_bounces = 6
        cy.diffuse_bounces = 3
        cy.glossy_bounces = 2
        cy.transmission_bounces = 2
        cy.transparent_max_bounces = 4
        cy.sample_clamp_indirect = 6.0
        cy.blur_glossy = 1.0
        cy.caustics_reflective = False
        cy.caustics_refractive = False
        if hasattr(cy, "use_light_tree"):
            cy.use_light_tree = False  # single sun + world: tree only costs time
        cy.filter_width = 1.2 if preview else 1.5
        sc.render.use_simplify = preview
        if preview:
            sc.render.simplify_subdivision_render = 1
    return W, H, fps, device


# --------------------------------------------------------------------------
# label track + main
# --------------------------------------------------------------------------

def compute_label_track(shot, L, cam, W, H, fps, n_frames):
    sc = bpy.context.scene
    anchors = {}
    for a in shot.get("anchors", []):
        if "xyz" in a and isinstance(a["xyz"], (list, tuple)):
            anchors[a["id"]] = Vector(a["xyz"])
        elif "landmark" in a and a["landmark"] in L:
            anchors[a["id"]] = Vector(L[a["landmark"]])
    track = {k: [] for k in anchors}
    for f in range(n_frames):
        sc.frame_set(f + 1)
        for k, p in anchors.items():
            co = world_to_camera_view(sc, cam, p)
            vis = 1 if (co.z > 0 and 0 <= co.x <= 1 and 0 <= co.y <= 1) else 0
            track[k].append([round(co.x * W, 2), round((1 - co.y) * H, 2), vis])
    return {"fps": fps, "width": W, "height": H, "frames": n_frames, "anchors": track}


def find_ffmpeg() -> str | None:
    env = os.environ.get("FFMPEG")
    if env and Path(env).exists():
        return env
    return shutil.which("ffmpeg")


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser(prog="blender_hero")
    ap.add_argument("--spec", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--preview", action="store_true", help="half resolution, low samples")
    ap.add_argument("--engine", choices=["cycles", "eevee"], default=None)
    ap.add_argument("--samples", type=int, default=None)
    ap.add_argument("--frames", default=None, help="render only these shot frames, e.g. '0,45,89' or '0-10'")
    ap.add_argument("--save-blend", action="store_true", help="also save <out>/scene.blend")
    ap.add_argument("--no-render", action="store_true", help="build + label_track only")
    return ap.parse_args(argv)


def parse_frames(spec: str | None, n: int):
    if not spec:
        return list(range(n))
    out = []
    for part in spec.split(","):
        if "-" in part:
            a, b = part.split("-")
            out += list(range(int(a), int(b) + 1))
        else:
            out.append(int(part))
    return [f for f in out if 0 <= f < n]


def main():
    args = parse_args()
    t_start = time.time()
    spec_path = Path(args.spec).resolve()
    shot = json.loads(spec_path.read_text(encoding="utf-8"))
    params = deep_merge(DEFAULT_PARAMS, shot.get("params"))
    style = shot.get("style") or {}
    params["_accent"] = style.get("accent", "#FF5A36")
    params["_hud"] = style.get("hud", "#5FF2E6")
    look_name = params.get("look", "clay_white")
    look = LOOKS.get(look_name, LOOKS["clay_white"])
    out = Path(args.out).resolve()
    frames_dir = out / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)

    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    fps = int(shot.get("fps", 30))
    n_frames = max(1, int(round(float(shot.get("duration_sec", 3.0)) * fps)))
    sc.frame_start, sc.frame_end = 1, n_frames
    sc.render.fps = fps

    M = build_materials(look, params)
    build_world(look)
    if params.get("subject", "blockout") == "blockout":
        L = build_temple(params["temple"], M, look)
    else:
        L = {"temple_center": (0, 0, 6), "temple_height": 0, "footprint": (16, 24)}
    env = params["environment"]
    build_ground(M, L, env, look)
    if env.get("mountains", True):
        build_mountains(M, look)
    seed = int(params["crowd"].get("seed", 11))
    if env.get("rocks", 0):
        build_rocks(M, L, int(env["rocks"]), seed)
    if env.get("houses", 0):
        build_houses(M, L, int(env["houses"]), seed)
    rain = env.get("rain")
    if rain is None:
        rain = 4000 if look_name == "dark_cutaway" else 0
    if rain:
        build_precip("rain", int(rain), M)
    if env.get("snowfall"):
        build_precip("snow", int(env["snowfall"]), M)
    if look["accent_lines"]:
        build_accent_lines(M)
    crowd = build_crowd(params["crowd"], M, L, fps, n_frames)
    cam, target = build_camera(shot, params["camera"], L, n_frames)
    if params.get("subject_image"):
        img_path = Path(params["subject_image"])
        if not img_path.is_absolute():
            img_path = (spec_path.parent / img_path).resolve()
        if img_path.exists():
            apply_subject_image(str(img_path), float(params.get("subject_image_mix", 1.0)),
                                int(params.get("subject_image_frame", 0)), cam, M)
        else:
            print(f"[blender_hero] WARNING subject_image not found: {img_path}")

    W, H, fps, device = setup_render(shot, params, look, args.preview, args.engine, args.samples, frames_dir)
    print(f"[blender_hero] Blender {bpy.app.version_string} | look={look_name} | {W}x{H}@{fps} | "
          f"{n_frames} frames | crowd={len(crowd)} | device={device} | build {time.time() - t_start:.1f}s")

    lt = compute_label_track(shot, L, cam, W, H, fps, n_frames)
    (out / "label_track.json").write_text(json.dumps(lt), encoding="utf-8")
    info = {"blender": bpy.app.version_string, "look": look_name, "device": device,
            "landmarks": {k: list(v) if isinstance(v, tuple) else v for k, v in L.items()},
            "coords": "Blender world metres, Z up, temple front faces -Y"}
    (out / "scene_info.json").write_text(json.dumps(info, indent=2), encoding="utf-8")
    if args.save_blend:
        bpy.ops.wm.save_as_mainfile(filepath=str(out / "scene.blend"))
    if args.no_render:
        return

    todo = parse_frames(args.frames, n_frames)
    times = []
    for i in todo:
        sc.frame_set(i + 1)
        sc.render.filepath = str(frames_dir / f"frame_{i:04d}.png")
        t0 = time.time()
        bpy.ops.render.render(write_still=True)
        dt = time.time() - t0
        times.append(dt)
        print(f"[blender_hero] frame {i + 1}/{n_frames} {dt:.1f}s", flush=True)
    # first frame includes BVH/kernels/persistent-data warmup; exclude it from the steady-state mean
    steady = times[1:] if len(times) > 2 else times
    mean = sum(steady) / max(1, len(steady))
    print(f"[blender_hero] rendered {len(times)} frames in {sum(times):.1f}s (steady {mean:.2f}s/frame, "
          f"first {times[0]:.1f}s)")
    if args.preview and sc.render.engine == "CYCLES":
        spp_p = sc.cycles.samples
        spp_f = params["samples"]["final"]
        est = mean * 4.0 * (spp_f / spp_p)
        print(f"[blender_hero] ESTIMATE final ({W * 2}x{H * 2}, {spp_f} spp) on this same device ({device}): "
              f"~{est:.0f}s/frame, ~{est * n_frames / 60:.1f} min for {n_frames} frames "
              f"(linear pixel x sample scaling: an upper bound; adaptive sampling usually beats it)")

    if args.frames is None:
        ff = find_ffmpeg()
        if not ff:
            print("[blender_hero] WARNING ffmpeg not found (PATH or env FFMPEG); frames left in", frames_dir)
            return
        cmd = [ff, "-y", "-loglevel", "error", "-framerate", str(fps), "-i", str(frames_dir / "frame_%04d.png"),
               "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "16", "-preset", "medium",
               "-movflags", "+faststart", str(out / "plate.mp4")]
        subprocess.run(cmd, check=True)
        print(f"[blender_hero] wrote {out / 'plate.mp4'} ({time.time() - t_start:.0f}s total)")


if __name__ == "__main__":
    main()
