"""Stage 4 — interior.

Run: blender --background --python scripts/06_interior.py [-- --no-render]

Seats   : 2 front sport seats (side bolsters, diamond-quilted inserts, headrest),
          3-seat rear bench with 3 headrests.
Wheel   : flat-top / flat-bottom rim, 2 spokes with touch pads, paddles, column, stalks.
Dash    : wraparound dashboard, floating curved screen (12.3" cluster + 14" centre),
          lower 8" climate screen, slim vent slot and an ambient light strip.
Console : floating centre console with wireless pad, cup holders and an armrest.
Doors   : door cards (armrest, opener, speaker, ambient strip, window switches),
          parented to the doors so they open with them.
Other   : carpet tub, floor mats, pedals and footrest, seat belts, roof console,
          sun visors, rear-view mirror, parcel shelf, headliner (Solidify material offset).
All screens use emission textures with an original UI made by ui_textures.py.
"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy
import bmesh
from mathutils import Vector, Matrix

import config as C
import design as D
import common as U
import meshkit as K
import ui_textures

FLOOR_Z = 0.30          # top of the carpet (battery pack under the floor)
DRIVER_X = 0.37         # left-hand drive: driver on +X (car faces -Y)
SEAT_Y_FRONT = 0.02
SEAT_Y_REAR = 0.95


# ------------------------------------------------------------------ materials
def quilted_leather(name, base, stitch, scale=0.045):
    """Leather with a procedural diamond-stitch bump (object space, works on xy and xz planes)."""
    mat = U.simple_material(name, base, 0.0, 0.42)
    nt = mat.node_tree
    for n in [n for n in nt.nodes if n.type not in ("BSDF_PRINCIPLED", "OUTPUT_MATERIAL")]:
        nt.nodes.remove(n)
    bsdf = nt.nodes["Principled BSDF"]
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Object"], sep.inputs[0])

    def node(op, a, b=None, val=None):
        n = nt.nodes.new("ShaderNodeMath")
        n.operation = op
        nt.links.new(a, n.inputs[0])
        if b is not None:
            nt.links.new(b, n.inputs[1])
        elif val is not None:
            n.inputs[1].default_value = val
        return n.outputs[0]

    xy = node("ADD", sep.outputs[0], sep.outputs[1])
    s1 = node("ADD", xy, sep.outputs[2])
    xm = node("SUBTRACT", sep.outputs[0], sep.outputs[1])
    s2 = node("SUBTRACT", xm, sep.outputs[2])
    lines = []
    for s in (s1, s2):
        f = node("FRACT", node("DIVIDE", s, val=scale))
        lines.append(node("ABSOLUTE", node("SUBTRACT", f, val=0.5)))
    seam = node("MAXIMUM", lines[0], lines[1])
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.inputs["From Min"].default_value = 0.40
    mr.inputs["From Max"].default_value = 0.5
    nt.links.new(seam, mr.inputs["Value"])
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.6
    bump.inputs["Distance"].default_value = 0.004
    bump.invert = True
    nt.links.new(mr.outputs[0], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.inputs[6].default_value = (*base, 1)
    mix.inputs[7].default_value = (*stitch, 1)
    st = nt.nodes.new("ShaderNodeMapRange")
    st.inputs["From Min"].default_value = 0.47
    st.inputs["From Max"].default_value = 0.49
    nt.links.new(seam, st.inputs["Value"])
    nt.links.new(st.outputs[0], mix.inputs[0])
    nt.links.new(mix.outputs[2], bsdf.inputs["Base Color"])
    return mat


def screen_material(name, image_path, strength=4.0):
    mat = U.simple_material(name, (0.0, 0.0, 0.0), 0.0, 0.35)
    nt = mat.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    for n in [n for n in nt.nodes if n.type == "TEX_IMAGE"]:
        nt.nodes.remove(n)
    img = nt.nodes.new("ShaderNodeTexImage")
    img.image = bpy.data.images.load(image_path, check_existing=True)
    img.image.colorspace_settings.name = "sRGB"
    nt.links.new(img.outputs["Color"], bsdf.inputs["Emission Color"])
    bsdf.inputs["Emission Strength"].default_value = strength
    bsdf.inputs["Specular IOR Level"].default_value = 0.2
    return mat


def mats():
    tex = ui_textures.make_all()
    M = {
        "leather": U.simple_material("Leather_Black", (0.018, 0.018, 0.02), 0.0, 0.45),
        "quilt": quilted_leather("Leather_Quilted", (0.02, 0.02, 0.022), (0.55, 0.22, 0.06)),
        "alcantara": U.simple_material("Alcantara_Grey", (0.05, 0.05, 0.055), 0.0, 0.95),
        "headliner": U.simple_material("Headliner_Alcantara", (0.035, 0.035, 0.04), 0.0, 0.95),
        "trim": U.simple_material("Interior_Trim_Black", (0.012, 0.012, 0.014), 0.0, 0.55),
        "carbon": U.simple_material("Carbon_Trim", (0.02, 0.022, 0.026), 0.4, 0.22, coat=1.0),
        "alu": bpy.data.materials.get("Aluminum_Brushed") or U.simple_material("Aluminum_Brushed", (0.8, 0.8, 0.82), 1.0, 0.3),
        "chrome": bpy.data.materials.get("Chrome") or U.simple_material("Chrome", (0.9, 0.9, 0.92), 1.0, 0.05),
        "carpet": U.simple_material("Carpet_Black", (0.02, 0.02, 0.022), 0.0, 1.0),
        "mat": U.simple_material("Floor_Mat", (0.01, 0.01, 0.012), 0.0, 0.9),
        "belt": U.simple_material("Seat_Belt_Webbing", (0.015, 0.015, 0.016), 0.0, 0.8),
        "ambient": U.simple_material("Light_Ambient", (0.2, 0.6, 1.0), 0.0, 0.3,
                                     emission=((0.25, 0.7, 1.0), 6.0)),
        "glossblack": bpy.data.materials.get("Paint_Black_Gloss"),
        "speaker": U.simple_material("Speaker_Grille", (0.25, 0.25, 0.27), 1.0, 0.45),
        "stitch": U.simple_material("Stitch_Copper", (0.55, 0.22, 0.06), 0.0, 0.6),
        "rubber": U.simple_material("Rubber_Insert", (0.03, 0.03, 0.032), 0.0, 0.9),
        "mirror": U.simple_material("Mirror_Glass", (0.9, 0.9, 0.92), 1.0, 0.02),
        "pad": U.simple_material("Touch_Pad_Gloss", (0.006, 0.006, 0.008), 0.0, 0.08, coat=1.0,
                                 emission=((0.25, 0.7, 1.0), 0.25)),
        "screen_cluster": screen_material("Screen_Cluster", tex["ui_cluster"]),
        "screen_center": screen_material("Screen_Center", tex["ui_navigation"]),
        "screen_climate": screen_material("Screen_Climate", tex["ui_climate"]),
        "lens": bpy.data.materials.get("Light_Handle_White") or
        U.simple_material("Light_Handle_White", (1, 1, 1), 0.0, 0.2, emission=((1, 0.95, 0.9), 3.0)),
    }
    return M


# ------------------------------------------------------------------ helpers
def chaikin(pts, it=2):
    for _ in range(it):
        out = []
        n = len(pts)
        for i in range(n):
            a, b = Vector(pts[i]), Vector(pts[(i + 1) % n])
            out += [a.lerp(b, 0.25), a.lerp(b, 0.75)]
        pts = out
    return [tuple(p) for p in pts]


def subsurf(ob, lv=1, render=2):
    m = ob.modifiers.new("Subdivision", "SUBSURF")
    m.levels, m.render_levels = lv, render
    return ob


def smooth(ob, angle=40):
    U.shade_smooth(ob, angle)
    return ob


def set_mat_by(ob, mat, fn):
    """Append mat and give it to polygons whose local centre satisfies fn(c)."""
    ob.data.materials.append(mat)
    idx = len(ob.data.materials) - 1
    for p in ob.data.polygons:
        if fn(p.center):
            p.material_index = idx


def place(ob, loc=(0, 0, 0), rot=(0, 0, 0), parent=None):
    ob.location = loc
    ob.rotation_euler = rot
    if parent:
        ob.parent = parent
    return ob


def tube_closed(name, col, path, normal, radius, n=12, mat=None, scale=(1.0, 1.0)):
    """Closed tube along a closed path (list of Vectors) lying in the plane with `normal`."""
    bm = bmesh.new()
    N = Vector(normal).normalized()
    rings = []
    L = len(path)
    for i, p in enumerate(path):
        t = (path[(i + 1) % L] - path[i - 1]).normalized()
        b = t.cross(N).normalized()            # in-plane, perpendicular to the path
        ring = []
        for k in range(n):
            a = 2 * math.pi * k / n
            ring.append(bm.verts.new(p + N * (math.cos(a) * radius * scale[0]) + b * (math.sin(a) * radius * scale[1])))
        rings.append(ring)
    for i in range(L):
        r0, r1 = rings[i], rings[(i + 1) % L]
        for k in range(n):
            bm.faces.new((r0[k], r0[(k + 1) % n], r1[(k + 1) % n], r1[k]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    ob = U.mesh_object(name, col, bm=bm)
    bm.free()
    if mat:
        ob.data.materials.append(mat)
    for p in ob.data.polygons:
        p.use_smooth = True
    return ob


def pad(name, col, y0, y1, cx, cz, w, h, r, mat, end_r=0.02, axis="y"):
    """Padded block along Y (or X) with rounded ends and a soft crowned top."""
    L = y1 - y0
    st = [(0.0, 0.80), (0.25, 0.94), (1.0, 1.0)]
    ys = [y0 + end_r * t for t, _ in st] + [y1 - end_r * t for t, _ in reversed(st)]
    ks = [k for _, k in st] + [k for _, k in reversed(st)]
    rings = []
    for yy, k in zip(ys, ks):
        ring = []
        for (a, b) in K.rounded_rect(0, 0, w, h, r, 4):
            crown = 0.006 * max(0.0, 1 - (2 * a / w) ** 2) if b > 0 else 0.0
            u, v = cx + a * k, cz + b * k + crown * k
            ring.append(Vector((u, yy, v)) if axis == "y" else Vector((yy, u, v)))
        rings.append(ring)
    return subsurf(K.loft(name, col, rings, mat=mat))


def piping(name, col, cx, cy, w, l, r, z, mat, rad=0.0028, axis="z"):
    """Welt / piping tube around a rounded-rectangle outline (horizontal)."""
    path = [Vector((cx + a, cy + b, z)) for (a, b) in K.rounded_rect(0, 0, w, l, r, 5)]
    # drop duplicate corner joins
    clean = [path[0]]
    for p in path[1:]:
        if (p - clean[-1]).length > 1e-4:
            clean.append(p)
    if (clean[0] - clean[-1]).length < 1e-4:
        clean.pop()
    return tube_closed(name, col, clean, (0, 0, 1), rad, 8, mat)


def body_x(y, z):
    """Outer half width of the body at (y, z) along the side of the cross-section."""
    pts = D.section(y)
    best = None
    for a, b in zip(pts[1:], pts[2:]):
        if (a[1] - z) * (b[1] - z) <= 0 and abs(b[1] - a[1]) > 1e-6:
            t = (z - a[1]) / (b[1] - a[1])
            x = a[0] + t * (b[0] - a[0])
            best = x if best is None else max(best, x)
    return best if best is not None else D.half_width(y) - 0.1


# ------------------------------------------------------------------ seats
def cushion_rings(width=0.53, length=0.50, h=0.085, bolster=0.06):
    hw = width / 2
    half = [(0.0, h), (0.12 * hw / 0.265, h), (0.15 * hw / 0.265, h + 0.008),
            (hw - 0.075, h + bolster * 0.9), (hw - 0.04, h + bolster), (hw - 0.005, h + bolster * 0.55),
            (hw, 0.0)]
    top = [(-x, z) for (x, z) in reversed(half[1:])] + half
    bottom = [(hw * 0.64, -0.02), (0.0, -0.025), (-hw * 0.64, -0.02)]
    prof = top + bottom
    ys = [-0.5, -0.47, -0.41, -0.2, 0.1, 0.36, 0.44]
    fz = [0.45, 0.85, 1.0, 1.0, 1.0, 0.92, 0.75]
    fx = [0.92, 0.98, 1.0, 1.0, 1.0, 0.98, 0.93]
    rings = []
    for yy, kz, kx in zip(ys, fz, fx):
        yy *= length
        rings.append([Vector((x * kx, yy, z * kz)) for (x, z) in prof])
    return rings


def backrest_rings(width=0.54, height=0.66, depth=0.10):
    hw = width / 2
    half = [(0.0, -0.015), (0.12, -0.015), (0.15, -0.03), (hw - 0.08, -depth * 0.85),
            (hw - 0.045, -depth), (hw - 0.01, -depth * 0.55), (hw, 0.02)]
    front = [(-x, y) for (x, y) in reversed(half[1:])] + half
    back = [(hw * 0.8, 0.07), (0.0, 0.08), (-hw * 0.8, 0.07)]
    prof = front + back
    ss = [0.0, 0.02, 0.10, 0.25, 0.40, 0.52, 0.60, 0.64, 0.66]
    kw = [0.95, 1.0, 1.0, 1.0, 0.98, 0.86, 0.74, 0.68, 0.62]
    kb = [0.6, 0.9, 1.0, 1.0, 0.9, 0.55, 0.3, 0.2, 0.15]
    kd = [0.8, 1.0, 1.0, 1.0, 1.0, 1.0, 0.95, 0.8, 0.5]
    rings = []
    for s, w, b, d in zip(ss, kw, kb, kd):
        r = []
        for (x, y) in prof:
            yy = y
            if y < -0.02:                       # bolster depth scales with b
                yy = -0.015 + (y + 0.015) * b
            r.append(Vector((x * w, yy * d - (0.012 if 0.08 < s < 0.3 else 0.0), s * height / 0.66)))
        rings.append(r)
    return rings


def headrest(name, col, w=0.27, d=0.10, h=0.20, mat=None):
    out = K.rounded_rect(0, 0, w, d, 0.04, n=3)
    ss = [0.0, 0.006, 0.025, h - 0.04, h - 0.012, h]
    ks = [0.75, 0.93, 1.0, 1.0, 0.9, 0.65]
    rings = [[Vector((x * k, y * k, s)) for (x, y) in out] for s, k in zip(ss, ks)]
    return subsurf(K.loft(name, col, rings, mat=mat))


def front_seat(col, M, side):
    sx = 1 if side == "L" else -1
    root = U.empty(f"Seat_F{side}", col, (sx * DRIVER_X, SEAT_Y_FRONT, FLOOR_Z), size=0.3)
    base = K.box(f"Seat_F{side}_Base", col, (0, 0.0, 0.07), (0.40, 0.46, 0.12), M["trim"])
    place(base, (0, 0.0, 0.08), parent=root)
    for k, x in enumerate((-0.17, 0.17)):
        rail = K.box(f"Seat_F{side}_Rail_{k}", col, (0, 0, 0), (0.035, 0.62, 0.02), M["alu"])
        place(rail, (x, -0.02, 0.01), parent=root)
    cu = K.loft(f"Seat_F{side}_Cushion", col, cushion_rings(), mat=M["leather"])
    set_mat_by(cu, M["quilt"], lambda c: abs(c.x) < 0.125 and c.z > 0.05)
    subsurf(cu)
    place(cu, (0, 0.0, 0.16), (-0.09, 0, 0), parent=root)
    bk = K.loft(f"Seat_F{side}_Backrest", col, backrest_rings(), mat=M["leather"])
    set_mat_by(bk, M["quilt"], lambda c: abs(c.x) < 0.12 and c.y < 0.0 and 0.06 < c.z < 0.52)
    subsurf(bk)
    place(bk, (0, 0.215, 0.23), (-0.28, 0, 0), parent=root)
    hr = headrest(f"Seat_F{side}_Headrest", col, mat=M["leather"])
    place(hr, (0, 0.0, 0.70), parent=bk)
    for k, x in enumerate((-0.07, 0.07)):
        post = K.cylinder(f"Seat_F{side}_Headrest_Post_{k}", col, (x, 0.02, 0.68), 0.006, 0.06, "z", 8, M["chrome"])
        post.parent = bk
    # side shield with seat controls (outboard)
    sh = K.loft(f"Seat_F{side}_Shield", col,
                [[Vector((sx * 0.27 + sx * dx, y, z)) for (y, z) in K.rounded_rect(0, 0.17, 0.42, 0.09, 0.03, 2)]
                 for dx in (0.0, 0.025)], mat=M["trim"])
    sh.parent = root
    # buckle on the inboard side
    bu = K.box(f"Seat_F{side}_Buckle", col, (0, 0, 0), (0.03, 0.02, 0.09), M["trim"])
    place(bu, (-sx * 0.29, 0.20, 0.24), (-0.3, 0, 0), parent=root)
    return root


def rear_bench(col, M):
    root = U.empty("Seat_Rear", col, (0, SEAT_Y_REAR, FLOOR_Z), size=0.4)
    hw = 0.64
    xs = [-hw + 2 * hw * i / 24 for i in range(25)]

    def ztop(x, h=0.085):
        z = h
        for c in (-0.21, 0.21):              # low separators between seats
            z += 0.018 * math.exp(-((x - c) / 0.05) ** 2)
        a = abs(x)
        if a > hw - 0.10:                    # outer bolsters
            t = (a - (hw - 0.10)) / 0.10
            z += 0.04 * math.sin(math.pi * min(t, 1.0) * 0.8)
        if a > hw - 0.01:
            z *= 0.4
        return z

    top = [(x, ztop(x)) for x in xs]
    bottom = [(hw * 0.6, -0.02), (0.0, -0.025), (-hw * 0.6, -0.02)]
    prof = top + bottom
    ys = [-0.24, -0.225, -0.20, -0.1, 0.08, 0.17, 0.2]
    fz = [0.45, 0.85, 1.0, 1.0, 1.0, 0.92, 0.75]
    rings = [[Vector((x, yy, z * k)) for (x, z) in prof] for yy, k in zip(ys, fz)]
    cu = K.loft("Seat_Rear_Cushion", col, rings, mat=M["leather"])
    set_mat_by(cu, M["quilt"], lambda c: c.z > 0.05 and min(abs(c.x - s) for s in (-0.42, 0.0, 0.42)) < 0.11)
    subsurf(cu)
    place(cu, (0, 0.0, 0.17), (-0.12, 0, 0), parent=root)

    # backrest across the full width
    def yfront(x):
        y = -0.02
        for c in (-0.21, 0.21):
            y -= 0.02 * math.exp(-((x - c) / 0.05) ** 2)
        a = abs(x)
        if a > hw - 0.10:
            y -= 0.05 * min((a - (hw - 0.10)) / 0.08, 1.0)
        return y
    front = [(x, yfront(x)) for x in xs]
    prof = front + [(hw * 0.6, 0.08), (0.0, 0.085), (-hw * 0.6, 0.08)]
    ss = [0.0, 0.02, 0.1, 0.3, 0.5, 0.56, 0.58]
    kd = [0.8, 1, 1, 1, 1, 0.85, 0.5]
    rings = [[Vector((x * (0.985 if s > 0.5 else 1.0), y * d, s)) for (x, y) in prof] for s, d in zip(ss, kd)]
    bk = K.loft("Seat_Rear_Backrest", col, rings, mat=M["leather"])
    set_mat_by(bk, M["quilt"], lambda c: c.y < 0.0 and 0.06 < c.z < 0.48 and
               min(abs(c.x - s) for s in (-0.42, 0.0, 0.42)) < 0.10)
    subsurf(bk)
    place(bk, (0, 0.20, 0.24), (-0.42, 0, 0), parent=root)
    for k, x in enumerate((-0.42, 0.0, 0.42)):
        hr = headrest(f"Seat_Rear_Headrest_{k}", col, w=0.23, d=0.085, h=0.15, mat=M["leather"])
        place(hr, (x, 0.02, 0.62), parent=bk)
        for j, dx in enumerate((-0.06, 0.06)):
            p = K.cylinder(f"Seat_Rear_Headrest_{k}_Post_{j}", col, (x + dx, 0.03, 0.60), 0.006, 0.05, "z", 8, M["chrome"])
            p.parent = bk
    # fold-down centre armrest seam (gloss strip) and buckles
    for k, x in enumerate((-0.53, -0.29, -0.13, 0.13, 0.29, 0.53)):
        bu = K.box(f"Seat_Rear_Buckle_{k}", col, (0, 0, 0), (0.028, 0.018, 0.06), M["trim"])
        place(bu, (x, 0.19, 0.26), (-0.4, 0, 0), parent=root)
    return root


# ------------------------------------------------------------------ steering wheel
def steering_wheel(col, M):
    a = math.radians(24)
    ctr = Vector((DRIVER_X, -0.40, 0.86))
    N = Vector((0, math.cos(a), math.sin(a)))       # towards the driver
    Uv = Vector((1, 0, 0))
    Vv = Vector((0, -math.sin(a), math.cos(a)))     # wheel "up"
    root = U.empty("Steering_Wheel", col, ctr, kind="CIRCLE", size=0.2)
    root.rotation_euler = (-(math.pi / 2 - a), 0, 0)
    bpy.context.view_layer.update()

    A, B, P = 0.180, 0.165, 2.8
    path = []
    for k in range(56):
        t = 2 * math.pi * k / 56
        c, s = math.cos(t), math.sin(t)
        u = A * math.copysign(abs(c) ** (2 / P), c)
        v = B * math.copysign(abs(s) ** (2 / P), s)
        v = max(min(v, B * 0.84), -B * 0.80)         # flat top and bottom
        path.append(ctr + Uv * u + Vv * v)
    rim = tube_closed("Steering_Rim", col, path, N, 0.017, 14, M["leather"], scale=(1.15, 1.0))
    subsurf(rim)
    parts = [rim]
    # 12 o'clock marker
    top = ctr + Vv * (B * 0.84)
    mk = K.box("Steering_Marker", col, top, (0.018, 0.04, 0.04), M["quilt"])
    mk.rotation_euler = root.rotation_euler
    parts.append(mk)
    # hub
    hub = K.loft("Steering_Hub", col,
                 [[ctr + N * dn + Uv * x * k + Vv * (y * k - 0.015) for (x, y) in K.rounded_rect(0, 0, 0.12, 0.10, 0.035, 3)]
                  for dn, k in ((-0.055, 0.8), (-0.03, 1.0), (0.0, 1.0), (0.008, 0.9))], mat=M["leather"])
    smooth(hub)
    parts.append(hub)
    badge = K.cylinder("Steering_Badge", col, ctr + N * 0.009 - Vv * 0.015, 0.018, 0.003, "y", 20, M["chrome"])
    badge.rotation_euler = (a, 0, 0)
    badge.location = ctr + N * 0.0095 - Vv * 0.015
    for v in badge.data.vertices:
        v.co -= ctr + N * 0.009 - Vv * 0.015
    parts.append(badge)
    # spokes with touch pads
    for sgn in (1, -1):
        rings = []
        for t in (0.0, 0.35, 0.7, 1.0):
            x = sgn * (0.055 + t * (A - 0.065))
            hh = 0.05 - 0.025 * t
            rings.append([ctr + Uv * x + Vv * (yy * hh / 0.05 - 0.01) + N * (zz - 0.006 * (1 - t))
                          for (yy, zz) in K.rounded_rect(0, 0, 0.05, 0.022, 0.009, 2)])
        sp = K.loft(f"Steering_Spoke_{'L' if sgn > 0 else 'R'}", col, rings, mat=M["carbon"])
        smooth(sp)
        parts.append(sp)
        pad = K.box(f"Steering_TouchPad_{'L' if sgn > 0 else 'R'}", col,
                    ctr + Uv * sgn * 0.095 + N * 0.012 - Vv * 0.008, (0.05, 0.004, 0.032), M["pad"])
        pad.rotation_euler = root.rotation_euler
        parts.append(pad)
        pdl = K.box(f"Steering_Paddle_{'L' if sgn > 0 else 'R'}", col,
                    ctr + Uv * sgn * 0.13 - N * 0.04 + Vv * 0.02, (0.075, 0.004, 0.045), M["alu"])
        pdl.rotation_euler = root.rotation_euler
        parts.append(pdl)
    for ob in parts:
        K.parent_keep(ob, root)
    # column shroud + stalks (fixed)
    rings = []
    for d, r in ((0.06, 0.045), (0.16, 0.042), (0.25, 0.04)):
        c0 = ctr - N * d
        rings.append([c0 + Uv * (r * math.cos(t)) + Vv * (r * 0.85 * math.sin(t))
                      for t in [2 * math.pi * k / 12 for k in range(12)]])
    shroud = K.loft("Steering_Column", col, rings, mat=M["trim"])
    smooth(shroud)
    for sgn, nm in ((1, "Drive_Selector"), (-1, "Wiper_Stalk")):
        st = K.loft(f"Steering_{nm}", col,
                    [K.circle(ctr - N * 0.08 + Uv * sgn * (0.04 + 0.09 * t) + Vv * 0.02 * t, 0.007 - 0.002 * t, 8, "x")
                     for t in (0.0, 1.0)], mat=M["trim"])
        smooth(st)
    return root


# ------------------------------------------------------------------ dashboard & screens
DASH_PROFILE = [(-1.00, 0.33), (-0.92, 0.33), (-0.80, 0.42), (-0.68, 0.55), (-0.62, 0.66), (-0.585, 0.78),
                (-0.57, 0.86), (-0.585, 0.915), (-0.63, 0.935), (-0.75, 0.945), (-0.88, 0.948), (-0.96, 0.935),
                (-0.995, 0.91), (-1.005, 0.60)]


def dashboard(col, M):
    prof = chaikin(DASH_PROFILE, 2)
    xs = [-0.78, -0.77, -0.74, -0.6, -0.3, 0.0, 0.3, 0.6, 0.74, 0.77, 0.78]
    rings = []
    for x in xs:
        e = max(0.0, abs(x) - 0.70) / 0.08          # rounded end caps
        k = 1.0 - 0.35 * e ** 2
        cy, cz = -0.93, 0.70
        rings.append([Vector((x, cy + (y - cy) * k if y > -0.9 else y, cz + (z - cz) * (1 - 0.15 * e ** 2))) for (y, z) in prof])
    dash = K.loft("Dashboard", col, rings, mat=M["trim"])
    # upper soft-touch skin in alcantara
    set_mat_by(dash, M["alcantara"], lambda c: c.z > 0.905)
    smooth(dash, 35)
    made = [dash]
    # carbon inlay band across the face, vent slot and ambient strip
    made.append(K.box("Dash_Trim_Carbon", col, (0, -0.585, 0.83), (1.06, 0.012, 0.055), M["carbon"]))
    made.append(K.box("Light_Ambient_Dash", col, (0, -0.588, 0.797), (1.40, 0.006, 0.004), M["ambient"]))
    # seam between the alcantara top and the leather face, with copper stitching
    made.append(K.box("Dash_Seam", col, (0, -0.589, 0.902), (1.48, 0.004, 0.003), M["glossblack"]))
    st = K.box("Dash_Stitch", col, (-0.74, -0.5915, 0.8975), (0.008, 0.002, 0.0015), M["stitch"])
    a = st.modifiers.new("Array", "ARRAY")
    a.count, a.use_relative_offset, a.use_constant_offset = 93, False, True
    a.constant_offset_displace = (0.016, 0, 0)
    made.append(st)
    # centre vent: slot with vertical vanes (Array)
    made.append(K.box("Dash_Vent_Slot", col, (0, -0.580, 0.872), (1.00, 0.010, 0.016), M["glossblack"]))
    vane = K.box("Dash_Vent_Vane", col, (-0.49, -0.584, 0.872), (0.0025, 0.006, 0.014), M["alu"])
    a = vane.modifiers.new("Array", "ARRAY")
    a.count, a.use_relative_offset, a.use_constant_offset = 50, False, True
    a.constant_offset_displace = (0.02, 0, 0)
    made.append(vane)
    # outboard vents: housing + 4 horizontal slats + adjuster tab
    for sx, s_ in ((1, "L"), (-1, "R")):
        x = sx * 0.64
        made.append(K.prism(f"Dash_Vent_{s_}_Housing", col, K.rounded_rect(x, 0.845, 0.17, 0.065, 0.015, 3), "y",
                            -0.600, -0.570, M["glossblack"]))
        made.append(K.prism(f"Dash_Vent_{s_}_Bezel", col, K.rounded_rect(x, 0.845, 0.18, 0.075, 0.02, 3), "y",
                            -0.596, -0.592, M["alu"]))
        for k in range(4):
            sl = K.box(f"Dash_Vent_{s_}_Slat_{k}", col, (x, -0.603, 0.822 + k * 0.015), (0.16, 0.012, 0.0025), M["trim"])
            sl.rotation_euler = (-0.25, 0, 0)
            made.append(sl)
        made.append(K.box(f"Dash_Vent_{s_}_Tab", col, (x, -0.608, 0.845), (0.018, 0.006, 0.012), M["alu"]))
        # tweeter grille on the dash top near the A-pillar
        made.append(K.cylinder(f"Dash_Tweeter_{s_}", col, (sx * 0.60, -0.86, 0.947), 0.038, 0.006, "z", 24, M["speaker"]))
        made.append(K.cylinder(f"Dash_Tweeter_{s_}_Ring", col, (sx * 0.60, -0.86, 0.946), 0.042, 0.005, "z", 24, M["alu"]))
    # defrost slot along the windshield base
    made.append(K.box("Dash_Defrost_Slot", col, (0, -0.94, 0.944), (1.10, 0.025, 0.006), M["glossblack"]))
    # hard-key row under the centre screen: hazard + 5 shortcut keys
    for k in range(6):
        x = 0.16 - k * 0.042
        made.append(K.box(f"Dash_Key_{k}", col, (x, -0.594, 0.768), (0.036, 0.008, 0.018),
                          M["stitch"] if k == 0 else M["glossblack"]))
        made.append(K.box(f"Dash_Key_{k}_Icon", col, (x, -0.5985, 0.768), (0.012, 0.001, 0.003), M["lens"]))
    made.append(K.box("Dash_Key_Bezel", col, (0.055, -0.590, 0.768), (0.26, 0.006, 0.026), M["alu"]))
    # driver knee pad and start button
    made.append(pad("Dash_Knee_Pad", col, DRIVER_X - 0.17, DRIVER_X + 0.17, -0.655, 0.60, 0.05, 0.12, 0.02,
                    M["leather"], axis="x"))
    made.append(K.cylinder("Start_Button", col, (DRIVER_X - 0.25, -0.593, 0.77), 0.016, 0.01, "y", 20, M["glossblack"]))
    made.append(K.cylinder("Start_Button_Ring", col, (DRIVER_X - 0.25, -0.590, 0.77), 0.019, 0.006, "y", 20, M["stitch"]))
    # glovebox: outline seams + touch release
    for nm, c, sz in (("Top", (-0.40, -0.600, 0.745), (0.42, 0.004, 0.003)), ("Bottom", (-0.40, -0.635, 0.64), (0.42, 0.004, 0.003)),
                      ("Side_0", (-0.19, -0.615, 0.695), (0.003, 0.004, 0.10)), ("Side_1", (-0.61, -0.615, 0.695), (0.003, 0.004, 0.10))):
        made.append(K.box(f"Dash_Glovebox_Seam_{nm}", col, c, sz, M["glossblack"]))
    made.append(K.box("Dash_Glovebox_Touch", col, (-0.40, -0.603, 0.725), (0.03, 0.003, 0.006), M["lens"]))
    return made


def curved_screen(name, col, R, centre, s0, s1, z0, z1, tilt, mat, nu=24, depth=0.0, uv=True, zref=0.935):
    """Strip on a vertical cylinder (radius R around `centre`), arc length s0..s1 from +X side."""
    bm = bmesh.new()
    uvl = bm.loops.layers.uv.new("UVMap")
    phi0 = math.asin(min(max((0.50 - centre[0]) / R, -1), 1))
    grid = []
    for j, z in enumerate((z0, z1)):
        row = []
        for i in range(nu + 1):
            s = s0 + (s1 - s0) * i / nu
            ph = phi0 - s / R
            rr = R + depth
            x = centre[0] + rr * math.sin(ph)
            y = centre[1] - rr * math.cos(ph) + (z - zref) * math.tan(tilt)
            row.append(bm.verts.new((x, y, z)))
        grid.append(row)
    for i in range(nu):
        f = bm.faces.new((grid[0][i], grid[0][i + 1], grid[1][i + 1], grid[1][i]))
        for lp, (u, v) in zip(f.loops, ((i / nu, 0), ((i + 1) / nu, 0), ((i + 1) / nu, 1), (i / nu, 1))):
            # image left = +X end is the driver side: u runs from s0 (left on screen) to s1
            lp[uvl].uv = (u, v)
    # face the driver (+Y)
    bm.normal_update()
    if sum((f.normal.y for f in bm.faces)) < 0:
        bmesh.ops.reverse_faces(bm, faces=bm.faces)
    ob = U.mesh_object(name, col, bm=bm)
    bm.free()
    ob.data.materials.append(mat)
    return ob


def screens(col, M):
    R, centre = 1.4, (DRIVER_X, 0.78)
    tilt = math.radians(-10)        # top leans away from the driver
    made = []
    # bezel: thick curved slab behind both displays
    s_a, s_b = -0.012, 0.598
    z0, z1 = 0.935, 1.125
    rings = []
    bm = bmesh.new()
    phi0 = math.asin((0.50 - centre[0]) / R)
    nu = 30
    V = {}
    for i in range(nu + 1):
        s = s_a + (s_b - s_a) * i / nu
        ph = phi0 - s / R
        for j, z in enumerate((z0, z1)):
            for k, dr in enumerate((0.002, 0.018)):
                rr = R + dr
                V[i, j, k] = bm.verts.new((centre[0] + rr * math.sin(ph),
                                           centre[1] - rr * math.cos(ph) + (z - z0) * math.tan(tilt), z))
    for i in range(nu):
        for (j0, k0), (j1, k1) in (((0, 0), (1, 0)), ((1, 0), (1, 1)), ((1, 1), (0, 1)), ((0, 1), (0, 0))):
            bm.faces.new((V[i, j0, k0], V[i + 1, j0, k0], V[i + 1, j1, k1], V[i, j1, k1]))
    for i in (0, nu):
        bm.faces.new((V[i, 0, 0], V[i, 1, 0], V[i, 1, 1], V[i, 0, 1]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bez = U.mesh_object("Screen_Bezel", col, bm=bm)
    bm.free()
    bez.data.materials.append(M["glossblack"])
    bev = bez.modifiers.new("Bevel", "BEVEL")
    bev.width, bev.segments = 0.004, 2
    made.append(bez)
    made.append(curved_screen("Screen_Cluster", col, R, centre, 0.0, 0.266, 0.955, 1.105, tilt, M["screen_cluster"], depth=-0.002))
    made.append(curved_screen("Screen_Center", col, R, centre, 0.276, 0.586, 0.945, 1.115, tilt, M["screen_center"], depth=-0.002))
    # mount stalk
    made.append(K.box("Screen_Mount", col, (0.12, -0.585, 0.93), (0.10, 0.05, 0.04), M["trim"]))
    return made


# ------------------------------------------------------------------ console, floor, pedals
def console(col, M):
    made = []
    st = [(-0.90, 0.86, 0.20), (-0.78, 0.80, 0.22), (-0.62, 0.68, 0.23), (-0.50, 0.64, 0.23), (0.30, 0.62, 0.23),
          (0.42, 0.60, 0.21)]
    rings = []
    for y, ztop, w in st:
        h = ztop - (FLOOR_Z + 0.07)
        rings.append([Vector((x, y, z)) for (x, z) in K.rounded_rect(0, FLOOR_Z + 0.07 + h / 2, w, h, 0.03, 3)])
    con = K.loft("Console", col, rings, mat=M["trim"])
    smooth(con, 35)
    made.append(con)
    # carbon top plate
    made.append(K.box("Console_Top_Carbon", col, (0, -0.22, 0.633), (0.20, 0.52, 0.006), M["carbon"]))
    made.append(K.box("Console_Wireless_Pad", col, (0, -0.38, 0.638), (0.10, 0.15, 0.004), M["pad"]))
    for k, x in enumerate((-0.05, 0.05)):
        made.append(K.cylinder(f"Console_Cupholder_{k}", col, (x, -0.17, 0.637), 0.040, 0.004, "z", 20, M["glossblack"]))
        made.append(K.cylinder(f"Console_Cupholder_Ring_{k}", col, (x, -0.17, 0.640), 0.043, 0.002, "z", 20, M["alu"]))
    # padded armrest: soft crowned cushion, piping welt, centre stitch, hinge seam, storage lid base
    made.append(K.box("Console_Armrest_Base", col, (0, 0.205, 0.628), (0.215, 0.43, 0.02), M["carbon"]))
    made.append(pad("Console_Armrest", col, -0.005, 0.415, 0.0, 0.668, 0.215, 0.058, 0.026, M["leather"], end_r=0.03))
    made.append(piping("Console_Armrest_Piping", col, 0.0, 0.205, 0.214, 0.418, 0.028, 0.692, M["leather"]))
    st = K.box("Console_Armrest_Stitch", col, (0.0, 0.02, 0.7015), (0.0015, 0.009, 0.0015), M["stitch"])
    a = st.modifiers.new("Array", "ARRAY")
    a.count, a.use_relative_offset, a.use_constant_offset = 24, False, True
    a.constant_offset_displace = (0, 0.016, 0)
    made.append(st)
    for sx in (1, -1):
        stt = K.box(f"Console_Armrest_Stitch_{'L' if sx > 0 else 'R'}", col, (sx * 0.08, 0.02, 0.699), (0.0015, 0.009, 0.0015),
                    M["stitch"])
        a = stt.modifiers.new("Array", "ARRAY")
        a.count, a.use_relative_offset, a.use_constant_offset = 24, False, True
        a.constant_offset_displace = (0, 0.016, 0)
        made.append(stt)
    made.append(K.box("Console_Armrest_Hinge", col, (0, 0.40, 0.642), (0.20, 0.012, 0.012), M["alu"]))
    # drive-mode rotary knob, start / mode keys, volume roller
    made.append(K.cylinder("Console_Mode_Knob", col, (0, -0.275, 0.65), 0.024, 0.026, "z", 32, M["alu"]))
    knurl = K.box("Console_Mode_Knob_Knurl", col, (0, -0.275, 0.652), (0.003, 0.004, 0.018), M["trim"])
    knurl.data.transform(Matrix.Translation((0.0245, 0.0, 0.0)))
    U.remove_object("Console_Knurl_Pivot")
    piv = U.empty("Console_Knurl_Pivot", col, (0, -0.275, 0.652), size=0.02)
    piv.rotation_euler = (0, 0, 2 * math.pi / 36)
    a = knurl.modifiers.new("Array", "ARRAY")
    a.count, a.use_relative_offset, a.use_object_offset, a.offset_object = 36, False, True, piv
    made.append(knurl)
    made.append(K.cylinder("Console_Mode_Knob_Ring", col, (0, -0.275, 0.638), 0.031, 0.006, "z", 32, M["ambient"]))
    for k, x in enumerate((-0.075, -0.045, 0.045, 0.075)):
        made.append(K.box(f"Console_Key_{k}", col, (x, -0.275, 0.639), (0.024, 0.03, 0.006), M["glossblack"]))
        made.append(K.box(f"Console_Key_{k}_Icon", col, (x, -0.284, 0.6425), (0.010, 0.003, 0.001), M["lens"]))
    made.append(K.cylinder("Console_Volume_Roller", col, (0.0, -0.475, 0.646), 0.012, 0.03, "x", 24, M["alu"]))
    # cup holders with rubber inserts
    for k, x in enumerate((-0.05, 0.05)):
        made.append(K.cylinder(f"Console_Cupholder_Insert_{k}", col, (x, -0.17, 0.6385), 0.034, 0.003, "z", 20, M["rubber"]))
    # carbon side inlays, USB-C ports
    for sx in (1, -1):
        made.append(K.box(f"Console_Side_Carbon_{'L' if sx > 0 else 'R'}", col, (sx * 0.1165, -0.08, 0.53),
                          (0.004, 0.70, 0.06), M["carbon"]))
    for k, x in enumerate((-0.03, 0.03)):
        made.append(K.box(f"Console_USB_C_{k}", col, (x, -0.835, 0.55), (0.012, 0.012, 0.0045), M["glossblack"]))
    # floating look: ambient strip under the console sides
    for sx in (1, -1):
        made.append(K.box(f"Light_Ambient_Console_{'L' if sx > 0 else 'R'}", col,
                          (sx * 0.117, -0.10, FLOOR_Z + 0.09), (0.004, 0.90, 0.004), M["ambient"]))
    # climate screen on the sloped front of the console
    a = math.atan2(0.80 - 0.68, -0.62 + 0.78)
    scr = K.box("Screen_Climate", col, (0, -0.70, 0.748), (0.20, 0.075, 0.006), M["screen_climate"])
    scr.rotation_euler = (a, 0, 0)
    # UV for the box top -> whole image
    me = scr.data
    uvl = me.uv_layers.new(name="UVMap")
    for p in me.polygons:
        for li in p.loop_indices:
            v = me.vertices[me.loops[li].vertex_index].co
            uvl.data[li].uv = (v.x / 0.20 + 0.5, 0.5 - v.y / 0.075)
    made.append(scr)
    made.append(K.box("Screen_Climate_Bezel", col, (0, -0.70, 0.744), (0.215, 0.09, 0.008), M["glossblack"]))
    made[-1].rotation_euler = (a, 0, 0)
    return made


def floor(col, M):
    made = []
    ys = [-0.97, -0.9, -0.5, 0.0, 0.5, 0.9, 1.3]
    rings = []
    for y in ys:
        xi = min(D.half_width(y), 0.94) - 0.17
        rings.append([Vector((-xi - 0.03, y, FLOOR_Z + 0.14)), Vector((-xi, y, FLOOR_Z)), Vector((xi, y, FLOOR_Z)),
                      Vector((xi + 0.03, y, FLOOR_Z + 0.14))])
    cp = K.loft("Carpet_Floor", col, rings, closed=False, mat=M["carpet"], smooth=False)
    so = cp.modifiers.new("Solidify", "SOLIDIFY")
    so.thickness, so.offset = 0.012, -1
    made.append(cp)
    # sill trims (scuff plates) with VOLTA-blue light line
    for sx, s in ((1, "L"), (-1, "R")):
        made.append(K.box(f"Sill_Trim_{s}", col, (sx * 0.80, 0.0, FLOOR_Z + 0.15), (0.08, 1.85, 0.02), M["alu"]))
    # mats
    for name, x, y0, y1 in (("Floor_Mat_FL", DRIVER_X, -0.84, -0.18), ("Floor_Mat_FR", -DRIVER_X, -0.84, -0.18),
                            ("Floor_Mat_RL", DRIVER_X, 0.42, 0.74), ("Floor_Mat_RR", -DRIVER_X, 0.42, 0.74)):
        out = K.rounded_rect(x, (y0 + y1) / 2, 0.44, y1 - y0, 0.04, 3)
        made.append(K.prism(name, col, out, "z", FLOOR_Z + 0.001, FLOOR_Z + 0.010, M["mat"]))
    # parcel shelf behind the rear seats
    made.append(K.box("Parcel_Shelf", col, (0, 1.68, 1.07), (1.30, 0.52, 0.015), M["trim"]))
    return made


def pedals(col, M):
    made = []
    for name, x, y, z, size, rot in (("Pedal_Accelerator", DRIVER_X - 0.10, -0.86, 0.45, (0.065, 0.012, 0.20), 0.55),
                                     ("Pedal_Brake", DRIVER_X + 0.03, -0.80, 0.50, (0.10, 0.014, 0.085), 0.35),
                                     ("Footrest", DRIVER_X + 0.21, -0.86, 0.44, (0.08, 0.012, 0.22), 0.75)):
        b = K.box(name, col, (x, y, z), size, M["alu"])
        b.rotation_euler = (rot, 0, 0)
        made.append(b)
    arm = K.box("Pedal_Brake_Arm", col, (DRIVER_X + 0.03, -0.85, 0.62), (0.02, 0.02, 0.24), M["trim"])
    arm.rotation_euler = (0.6, 0, 0)
    made.append(arm)
    return made


# ------------------------------------------------------------------ door cards
DOOR_RANGES = {"Door_FL": (C.DOOR_CUT_Y[0] + 0.05, 0.12), "Door_RL": (0.22, 0.93)}


def door_card(col, M, door, y0, y1):
    S = K.Surface([door])
    dob = bpy.data.objects[door]
    zt = min(D.belt_z(y0), D.belt_z(y1)) - 0.03
    nu, nv = 14, 10
    bm = bmesh.new()
    grid = []
    for j in range(nv + 1):
        z = 0.38 + (zt - 0.38) * j / nv
        row = []
        for i in range(nu + 1):
            y = y0 + (y1 - y0) * i / nu
            loc, nor = S.ray((0.1, y, z), (1, 0, 0))
            x = (loc.x if loc is not None else body_x(y, z) - 0.03) - 0.018
            row.append(bm.verts.new((x, y, z)))
        grid.append(row)
    for j in range(nv):
        for i in range(nu):
            bm.faces.new((grid[j][i], grid[j][i + 1], grid[j + 1][i + 1], grid[j + 1][i]))
    bm.normal_update()
    if sum(f.normal.x for f in bm.faces) > 0:
        bmesh.ops.reverse_faces(bm, faces=bm.faces)
    name = door.replace("Door_", "Door_Card_")
    card = U.mesh_object(name, col, bm=bm)
    bm.free()
    card.data.materials.append(M["trim"])
    set_mat_by(card, M["leather"], lambda c: 0.66 < c.z < zt - 0.06)
    so = card.modifiers.new("Solidify", "SOLIDIFY")
    so.thickness, so.offset = 0.012, 1.0
    for p in card.data.polygons:
        p.use_smooth = True
    xs = [v.co.x for v in card.data.vertices]
    xm = min(xs)
    parts = [card]
    zarm = 0.64
    arm = pad(name + "_Armrest", col, y0 + 0.10, y1 - 0.10, xm - 0.03, zarm, 0.075, 0.05, 0.02, M["leather"],
              end_r=0.03)
    parts.append(arm)
    parts.append(piping(name + "_Armrest_Piping", col, xm - 0.03, (y0 + y1) / 2, 0.074, (y1 - y0) - 0.20, 0.022,
                        zarm + 0.022, M["leather"]))
    st = K.box(name + "_Armrest_Stitch", col, (xm - 0.03, y0 + 0.12, zarm + 0.0315), (0.0015, 0.009, 0.0015), M["stitch"])
    a = st.modifiers.new("Array", "ARRAY")
    a.count, a.use_relative_offset, a.use_constant_offset = max(2, int(((y1 - y0) - 0.24) / 0.016)), False, True
    a.constant_offset_displace = (0, 0.016, 0)
    parts.append(st)
    # chrome inner opener in a gloss-black recess
    parts.append(K.box(name + "_Opener_Recess", col, (xm - 0.004, y0 + 0.16, 0.86), (0.008, 0.11, 0.04), M["glossblack"]))
    parts.append(K.box(name + "_Opener", col, (xm - 0.012, y0 + 0.16, 0.86), (0.012, 0.09, 0.016), M["alu"]))
    # grab handle: curved bar on two posts
    yc = (y0 + y1) / 2
    hz = zarm + 0.085
    rings = [K.circle(Vector((xm - 0.045, yc + t, hz + 0.01 * math.cos(t / 0.09 * math.pi / 2))), 0.009, 10, "x",
                      scale=(1.0, 1.4)) for t in (-0.09, -0.06, -0.03, 0.0, 0.03, 0.06, 0.09)]
    gh = K.loft(name + "_Grab_Handle", col, rings, mat=M["alu"])
    smooth(gh)
    parts.append(gh)
    for k, t in enumerate((-0.085, 0.085)):
        parts.append(K.box(f"{name}_Grab_Post_{k}", col, (xm - 0.024, yc + t, hz), (0.045, 0.014, 0.014), M["trim"]))
    # carbon inlay strip and door pocket
    parts.append(K.box(name + "_Carbon_Inlay", col, (xm - 0.003, yc, zt - 0.105), (0.004, (y1 - y0) - 0.14, 0.04),
                       M["carbon"]))
    parts.append(K.box(name + "_Pocket", col, (xm - 0.035, yc + 0.04, 0.42), (0.05, (y1 - y0) - 0.30, 0.09), M["trim"]))
    sp = K.cylinder(name + "_Speaker", col, (xm - 0.004, y0 + 0.17, 0.47), 0.075, 0.008, "x", 24, M["speaker"])
    parts.append(sp)
    parts.append(K.box("Light_Ambient_" + name, col, (xm - 0.006, (y0 + y1) / 2, zt - 0.075),
                       (0.004, (y1 - y0) - 0.10, 0.004), M["ambient"]))
    nsw = 4 if "F" in door[-2:] else 1
    parts.append(K.box(name + "_Switch_Panel", col, (xm - 0.035, y0 + 0.17 + 0.02 * (nsw - 1), zarm + 0.029),
                       (0.05, 0.05 + 0.04 * (nsw - 1), 0.004), M["carbon"]))
    for k in range(nsw):
        parts.append(K.box(f"{name}_Window_Switch_{k}", col, (xm - 0.035, y0 + 0.17 + k * 0.04, zarm + 0.034),
                           (0.024, 0.026, 0.008), M["glossblack"]))
    if "F" in door[-2:]:
        parts.append(K.box(name + "_Mirror_Pad", col, (xm - 0.012, y0 + 0.26, 0.80), (0.01, 0.05, 0.03), M["glossblack"]))
        parts.append(K.box(name + "_Lock_Key", col, (xm - 0.012, y0 + 0.26, 0.86), (0.01, 0.025, 0.018), M["glossblack"]))
    for ob in parts:
        K.parent_keep(ob, dob)
    # mirrored copies on the right doors
    rdoor = bpy.data.objects[door[:-1] + "R"]
    for ob in parts:
        nm = ob.name.replace("_FL", "_FR").replace("_RL", "_RR")
        U.remove_object(nm)
        ob_w = ob.matrix_world.copy()
        tmp = ob.copy()
        tmp.data = ob.data.copy()
        tmp.parent = None
        tmp.matrix_world = ob_w
        for c in ob.users_collection:
            c.objects.link(tmp)
        m = K.mirror_object(tmp, nm)
        bpy.data.objects.remove(tmp, do_unlink=True)
        m.data.materials.clear()
        for mt in ob.data.materials:
            m.data.materials.append(mt)
        K.parent_keep(m, rdoor)
    return parts


# ------------------------------------------------------------------ belts, roof items
def belts(col, M):
    made = []

    def strap(name, pts, w=0.046):
        rings = []
        for i, p in enumerate(pts):
            t = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized()
            side = t.cross(Vector((1, 0, 0))).normalized()
            rings.append([p - side * w / 2, p + side * w / 2])
        return K.loft(name, col, rings, closed=False, mat=M["belt"], smooth=False)

    for sx, s in ((1, "L"), (-1, "R")):
        xb = sx * (body_x(0.17, 0.9) - 0.12)
        made.append(strap(f"Seat_Belt_F{s}", [Vector((xb, 0.24, 1.17)), Vector((xb * 0.99, 0.25, 0.80)),
                                               Vector((xb * 0.97, 0.26, 0.42))]))
        made.append(K.box(f"Seat_Belt_F{s}_Guide", col, (xb, 0.24, 1.18), (0.03, 0.03, 0.05), M["trim"]))
        xr = sx * 0.64
        made.append(strap(f"Seat_Belt_R{s}", [Vector((xr, 1.40, 1.12)), Vector((xr * 0.98, 1.22, 0.80)),
                                               Vector((xr * 0.96, 1.12, 0.52))]))
    made.append(strap("Seat_Belt_RC", [Vector((0.0, 1.40, 1.09)), Vector((0.0, 1.27, 0.85))], 0.04))
    return made


def extras(col, M):
    made = []
    # roof grab handles (front passenger + rear outboard), U-shaped on the roof rail
    for nm, sx, yc in (("FR", -1, -0.28), ("RL", 1, 0.62), ("RR", -1, 0.62)):
        xr = sx * (D.roof_half_width(yc) - 0.05)
        zr = D.top_z(yc) - C.ROOF_CROWN - 0.09
        rings = []
        for k in range(9):
            t = k / 8
            a = math.pi * t
            yy = yc - 0.11 * math.cos(a)
            dx = -sx * 0.045 * math.sin(a)
            rings.append(K.circle(Vector((xr + dx, yy, zr - 0.012 * math.sin(a))), 0.010, 10, "y", scale=(0.8, 1.2)))
        h = K.loft(f"Grab_Handle_{nm}", col, rings, mat=M["trim"])
        smooth(h)
        made.append(h)
    # rear passenger vents + mini climate screen on the back of the console
    for sx in (1, -1):
        made.append(K.prism(f"Rear_Vent_{'L' if sx > 0 else 'R'}", col, K.rounded_rect(sx * 0.045, 0.49, 0.07, 0.04, 0.008, 2),
                            "y", 0.418, 0.428, M["glossblack"]))
        for k in range(3):
            made.append(K.box(f"Rear_Vent_{'L' if sx > 0 else 'R'}_Slat_{k}", col, (sx * 0.045, 0.431, 0.478 + k * 0.012),
                              (0.064, 0.006, 0.002), M["alu"]))
    rs = K.box("Screen_Rear_Climate", col, (0, 0.429, 0.555), (0.12, 0.004, 0.045), M["screen_climate"])
    me = rs.data
    uvl = me.uv_layers.new(name="UVMap")
    for p in me.polygons:
        for li in p.loop_indices:
            v = me.vertices[me.loops[li].vertex_index].co
            uvl.data[li].uv = (0.5 - v.x / 0.12, v.z / 0.045 + 0.5)
    made.append(rs)
    for sx in (1, -1):
        made.append(K.cylinder(f"Rear_USB_C_{'L' if sx > 0 else 'R'}", col, (sx * 0.075, 0.428, 0.40), 0.007, 0.004, "y", 12,
                               M["glossblack"]))
    # seat-back map pockets on the front seats (parented to the backrests)
    for s_ in ("L", "R"):
        bk = bpy.data.objects.get(f"Seat_F{s_}_Backrest")
        if bk is None:
            continue
        pk = pad(f"Seat_F{s_}_Back_Pocket", col, 0.18, 0.42, 0.0, 0.088, 0.34, 0.012, 0.005, M["alcantara"], axis="x")
        pk.data.transform(Matrix.Translation((0, 0, 0)))
        pk.parent = bk
        # pad() builds along X between 0.18..0.42 -> recentre to the backrest axis and stand it up
        for v in pk.data.vertices:
            x, y, z = v.co
            v.co = Vector((y, x * 0 + 0.088 + (z - 0.088), x))
        made.append(pk)
        st = K.box(f"Seat_F{s_}_Back_Pocket_Edge", col, (0, 0.096, 0.42), (0.34, 0.006, 0.012), M["leather"])
        st.parent = bk
        made.append(st)
    # parcel-shelf speakers and rear reading lamps
    for sx in (1, -1):
        made.append(K.cylinder(f"Parcel_Speaker_{'L' if sx > 0 else 'R'}", col, (sx * 0.45, 1.72, 1.079), 0.07, 0.004, "z", 32,
                               M["speaker"]))
        made.append(K.cylinder(f"Parcel_Speaker_{'L' if sx > 0 else 'R'}_Ring", col, (sx * 0.45, 1.72, 1.0785), 0.075, 0.003,
                               "z", 32, M["alu"]))
        yr = 1.0
        made.append(K.box(f"Reading_Lamp_Rear_{'L' if sx > 0 else 'R'}", col,
                          (sx * 0.45, yr, D.top_z(yr) - C.ROOF_CROWN * 0.5 - 0.03), (0.05, 0.03, 0.004), M["lens"]))
    return made


def roof_items(col, M):
    made = []
    yc = -0.15
    zr = D.top_z(yc) - 0.022
    rc = K.loft("Roof_Console", col,
                [[Vector((x * k, y, zr - dz)) for (x, y) in K.rounded_rect(0, yc, 0.26, 0.13, 0.03, 3)]
                 for dz, k in ((0.0, 1.0), (0.025, 1.0), (0.035, 0.92))], mat=M["trim"])
    smooth(rc)
    made.append(rc)
    for k, x in enumerate((-0.07, 0.07)):
        made.append(K.box(f"Roof_Console_Lamp_{k}", col, (x, yc + 0.01, zr - 0.036), (0.06, 0.04, 0.003), M["lens"]))
    # rear-view mirror (frameless) on a short stem
    mz = zr - 0.10
    made.append(K.cylinder("Rear_View_Mirror_Stem", col, (0, yc - 0.035, zr - 0.07), 0.008, 0.07, "z", 8, M["trim"]))
    mirror = K.prism("Rear_View_Mirror", col, K.rounded_rect(0, mz, 0.26, 0.068, 0.025, 3), "y", yc - 0.06, yc - 0.04,
                     M["trim"])
    made.append(mirror)
    made.append(K.prism("Rear_View_Mirror_Glass", col, K.rounded_rect(0, mz, 0.25, 0.06, 0.022, 3), "y",
                        yc - 0.0395, yc - 0.0385, M["mirror"]))
    # sun visors
    slope = math.atan2(1.56 - 1.43, 0.27)
    for sx, s in ((1, "L"), (-1, "R")):
        z = D.top_z(-0.12) - 0.05
        v = K.loft(f"Sun_Visor_{s}", col,
                   [[Vector((sx * 0.38 + x * k, y, dz)) for (x, y) in K.rounded_rect(0, 0, 0.40, 0.16, 0.03, 3)]
                    for dz, k in ((-0.012, 0.97), (-0.008, 1.0), (0.008, 1.0), (0.012, 0.97))], mat=M["headliner"])
        v.location = (0, -0.12, z)
        v.rotation_euler = (slope, 0, 0)
        smooth(v)
        made.append(v)
    return made


def headliner():
    """Inner shell of the roof, pillars and quarters gets the headliner / trim materials (Solidify offset)."""
    expect = ["Paint_Body", "Paint_Black_Gloss", "Plastic_Black_Matte", "Glass_Tinted"]
    inner = [bpy.data.materials["Headliner_Alcantara"], bpy.data.materials["Interior_Trim_Black"],
             bpy.data.materials["Interior_Trim_Black"], bpy.data.materials["Glass_Tinted"]]
    names = ["Roof", "Pillar_B_L", "Pillar_B_R", "Pillar_C_L", "Pillar_C_R", "Quarter_RL", "Quarter_RR",
             "Door_FL", "Door_FR", "Door_RL", "Door_RR", "Cowl"]
    for n in names:
        ob = bpy.data.objects.get(n)
        if ob is None:
            continue
        mats_ = ob.data.materials
        while len(mats_) > 4:
            mats_.pop()
        for k, nm in enumerate(expect):
            if k >= len(mats_):
                mats_.append(bpy.data.materials[nm])
        for k in range(4):
            mats_.append(inner[k] if n == "Roof" or k else bpy.data.materials["Interior_Trim_Black"])
        for m in ob.modifiers:
            if m.type == "SOLIDIFY":
                m.material_offset = 4
                m.material_offset_rim = 0


# ------------------------------------------------------------------ main
def main():
    U.open_or_new()
    col = U.collection("Interior")
    U.clear_collection(col)
    M = mats()
    front_seat(col, M, "L")
    front_seat(col, M, "R")
    rear_bench(col, M)
    steering_wheel(col, M)
    dashboard(col, M)
    screens(col, M)
    console(col, M)
    floor(col, M)
    pedals(col, M)
    for door, (y0, y1) in DOOR_RANGES.items():
        door_card(col, M, door, y0, y1)
    belts(col, M)
    roof_items(col, M)
    extras(col, M)
    headliner()
    dg = bpy.context.evaluated_depsgraph_get()
    tris = 0
    for ob in col.objects:
        if ob.type == "MESH":
            me = ob.evaluated_get(dg).to_mesh()
            tris += sum(len(p.vertices) - 2 for p in me.polygons)
            ob.evaluated_get(dg).to_mesh_clear()
    print("INTERIOR:", len(col.objects), "objects,", tris, "tris (viewport)")
    U.save()
    if "--no-render" not in sys.argv:
        U.render_previews("stage4", views=["cabin", "cabin_side", "front34"])
    U.save()


if __name__ == "__main__":
    main()
