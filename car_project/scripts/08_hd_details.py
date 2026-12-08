"""Stage 5b — high-detail pass (marketplace level).

Run: blender --background --python scripts/08_hd_details.py [-- --no-render]

Exterior : rubber seals around every glass panel, hood extractor vents with slats,
           carbon canards, splitter end plates, spoiler gurney flap, washer jets,
           front V emblem, plate lettering, valve stems, caliper lettering.
Chassis  : front / rear electric drive units (motor, gearbox, inverter), drive shafts
           with CV boots, sub-frames, anti-roll bars with drop links, battery pack
           rails with bolts, coolant lines.
Storage  : frunk tub (carpet, tie-downs, light), service covers with fluid caps,
           trunk floor, side trims, tie-down rings, light and 12 V socket.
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


# ------------------------------------------------------------------ materials
def mats():
    g = bpy.data.materials.get
    return {
        "rubber": U.simple_material("Rubber_Seal", (0.008, 0.008, 0.009), 0.0, 0.7),
        "carbon": g("Carbon_Trim") or U.simple_material("Carbon_Trim", (0.02, 0.022, 0.026), 0.4, 0.22, coat=1.0),
        "black": g("Paint_Black_Gloss"),
        "plastic": g("Plastic_Black_Matte"),
        "liner": g("Plastic_Liner_Textured") or g("Plastic_Black_Matte"),
        "chrome": g("Chrome"),
        "alu": g("Aluminum_Brushed"),
        "cast": U.simple_material("Aluminum_Cast", (0.42, 0.43, 0.45), 1.0, 0.55),
        "steel": U.simple_material("Steel_Dark", (0.12, 0.12, 0.13), 1.0, 0.45),
        "orange": U.simple_material("HV_Cable_Orange", (0.9, 0.28, 0.02), 0.0, 0.5),
        "boot": U.simple_material("Rubber_Boot", (0.01, 0.01, 0.011), 0.0, 0.55),
        "carpet": g("Carpet_Black") or U.simple_material("Carpet_Black", (0.02, 0.02, 0.022), 0.0, 1.0),
        "cap_yellow": U.simple_material("Cap_Yellow", (0.9, 0.65, 0.02), 0.0, 0.4),
        "cap_blue": U.simple_material("Cap_Blue", (0.05, 0.25, 0.8), 0.0, 0.4),
        "plate_text": U.simple_material("Plate_Text", (0.01, 0.01, 0.012), 0.0, 0.4),
        "caliper_text": U.simple_material("Caliper_Text_White", (0.9, 0.9, 0.9), 0.0, 0.4),
        "lamp": g("Light_Handle_White"),
        "lens": g("Glass_Camera_Lens"),
    }


def text_mesh(name, col, body, size, extrude, mat, font_bold=True):
    cu = bpy.data.curves.new(name, "FONT")
    cu.body = body
    cu.size = size
    cu.extrude = extrude
    cu.align_x, cu.align_y = "CENTER", "CENTER"
    try:
        cu.font = bpy.data.fonts.load("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if font_bold else
                                      "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", check_existing=True)
    except Exception:
        pass
    tmp = bpy.data.objects.new(name + "_tmp", cu)
    col.objects.link(tmp)
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(tmp.evaluated_get(dg))
    bpy.data.objects.remove(tmp, do_unlink=True)
    bpy.data.curves.remove(cu)
    U.remove_object(name)
    me.name = name
    ob = bpy.data.objects.new(name, me)
    col.objects.link(ob)
    me.materials.append(mat)
    return ob


# ------------------------------------------------------------------ exterior
def boundary_loops(ob):
    """World-space boundary loops of an object's base mesh."""
    me = ob.data
    bm = bmesh.new()
    bm.from_mesh(me)
    edges = [e for e in bm.edges if len(e.link_faces) == 1]
    adj = {}
    for e in edges:
        a, b = e.verts
        adj.setdefault(a.index, []).append(b.index)
        adj.setdefault(b.index, []).append(a.index)
    co = {v.index: ob.matrix_world @ v.co for v in bm.verts}
    bm.free()
    seen, loops = set(), []
    for start in adj:
        if start in seen:
            continue
        loop = [start]
        seen.add(start)
        prev, cur = None, start
        while True:
            nxt = [n for n in adj[cur] if n != prev and n not in seen]
            if not nxt:
                break
            prev, cur = cur, nxt[0]
            loop.append(cur)
            seen.add(cur)
        if len(loop) > 8:
            loops.append([co[i] for i in loop])
    return loops


def glass_seals(col, M):
    made = []
    for ob in [o for o in bpy.data.collections["Body"].objects if o.name.startswith("Glass_")]:
        for k, loop in enumerate(boundary_loops(ob)):
            cu = bpy.data.curves.new(f"Seal_{ob.name}_{k}", "CURVE")
            cu.dimensions = "3D"
            sp = cu.splines.new("POLY")
            sp.points.add(len(loop) - 1)
            for p, c in zip(sp.points, loop):
                p.co = (c.x, c.y, c.z, 1)
            sp.use_cyclic_u = True
            cu.bevel_depth = 0.0042
            cu.bevel_resolution = 2
            U.remove_object(cu.name)
            so = bpy.data.objects.new(cu.name, cu)
            col.objects.link(so)
            cu.materials.append(M["rubber"])
            K.parent_keep(so, ob)
            made.append(so)
    return made


def frit_material(name, width, solid, cell=0.0055):
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (0.005, 0.005, 0.006, 1)
    bsdf.inputs["Roughness"].default_value = 0.45
    nt.links.new(bsdf.outputs[0], out.inputs[0])
    uv = nt.nodes.new("ShaderNodeUVMap")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(uv.outputs[0], sep.inputs[0])

    def m(op, a, b=None, v=None):
        n = nt.nodes.new("ShaderNodeMath")
        n.operation = op
        if isinstance(a, (int, float)):
            n.inputs[0].default_value = a
        else:
            nt.links.new(a, n.inputs[0])
        if b is not None:
            nt.links.new(b, n.inputs[1])
        elif v is not None:
            n.inputs[1].default_value = v
        return n.outputs[0]

    U_, V_ = sep.outputs[0], sep.outputs[1]
    fu = m("SUBTRACT", m("FRACT", m("DIVIDE", U_, v=cell)), v=0.5)
    fv = m("SUBTRACT", m("FRACT", m("DIVIDE", V_, v=cell)), v=0.5)
    d = m("SQRT", m("ADD", m("MULTIPLY", fu, fu), m("MULTIPLY", fv, fv)))
    t = nt.nodes.new("ShaderNodeMapRange")
    t.inputs["From Min"].default_value = solid
    t.inputs["From Max"].default_value = width
    t.inputs["To Min"].default_value = 0.72
    t.inputs["To Max"].default_value = 0.0
    nt.links.new(V_, t.inputs["Value"])
    dots = m("LESS_THAN", d, t.outputs[0])
    band = m("LESS_THAN", V_, v=solid)
    nt.links.new(m("MAXIMUM", dots, band), bsdf.inputs["Alpha"])
    mat.blend_method = "CLIP"
    try:
        mat.surface_render_method = "DITHERED"
    except AttributeError:
        pass
    mat.diffuse_color = (0.005, 0.005, 0.006, 1)
    return mat


def frit_bands(col, M):
    """Ceramic frit band (solid edge + fading dot pattern) along the glass edges."""
    made = []
    spec = {"Glass_Windshield": (0.10, 0.055), "Glass_Rear": (0.09, 0.05), "Glass_Roof": (0.07, 0.04),
            "Glass_Quarter_RL": (0.035, 0.018), "Glass_Quarter_RR": (0.035, 0.018)}
    centre = Vector((0, 0, 0.8))
    for gname, (width, solid) in spec.items():
        g = bpy.data.objects.get(gname)
        if g is None:
            continue
        mat = frit_material(f"Frit_{int(width * 1000)}", width, solid)
        S = K.Surface([gname])
        for li, loop in enumerate(boundary_loops(g)):
            n = len(loop)
            cen = sum(loop, Vector()) / n
            bm = bmesh.new()
            uvl = bm.loops.layers.uv.new("UVMap")
            rows = ([], [], [])
            arc = [0.0]
            for i in range(1, n + 1):
                arc.append(arc[-1] + (loop[i % n] - loop[i - 1]).length)
            for i, p in enumerate(loop):
                loc, nor, _, _ = S.bvh.find_nearest(p)
                nor = nor if nor.dot(p - centre) > 0 else -nor
                tng = (loop[(i + 1) % n] - loop[i - 1]).normalized()
                inw = nor.cross(tng).normalized()
                if inw.dot(cen - p) < 0:
                    inw = -inw
                for k, f in enumerate((0.0, 0.5, 1.0)):
                    q = p + inw * (width * f)
                    hit, hn, _, _ = S.bvh.find_nearest(q)
                    hn = hn if hn.dot(q - centre) > 0 else -hn
                    rows[k].append(bm.verts.new(hit + hn * 0.0007))
            for k in range(2):
                for i in range(n):
                    j = (i + 1) % n
                    f = bm.faces.new((rows[k][i], rows[k][j], rows[k + 1][j], rows[k + 1][i]))
                    uj = arc[i + 1]
                    for lp, (u, v) in zip(f.loops, ((arc[i], width * k / 2), (uj, width * k / 2),
                                                    (uj, width * (k + 1) / 2), (arc[i], width * (k + 1) / 2))):
                        lp[uvl].uv = (u, v)
            ob = U.mesh_object(f"Frit_{gname}_{li}", col, bm=bm)
            bm.free()
            ob.data.materials.append(mat)
            for p in ob.data.polygons:
                p.use_smooth = True
            K.parent_keep(ob, g)
            made.append(ob)
    return made


def hood_vents(col, M):
    made = []
    hood = bpy.data.objects["Hood"]
    S = K.Surface(["Hood"])
    rect = lambda a0, a1, b0, b1: ((a0, b0), (a1, b0), (a1, b1), (a0, b1))
    for sx, s in ((1, "L"), (-1, "R")):
        x0, x1 = sorted((sx * 0.20, sx * 0.40))
        y0, y1 = -1.78, -1.50
        parts = [K.conform_grid(f"Hood_Vent_{s}_Surround", col, S, rect(x0 - 0.012, x1 + 0.012, y0 - 0.012, y1 + 0.012),
                                "top", 8, 8, offset=0.0006, mat=M["carbon"], thickness=0.002),
                 K.conform_grid(f"Hood_Vent_{s}_Base", col, S, rect(x0, x1, y0, y1), "top", 8, 8,
                                offset=0.0012, mat=M["plastic"], thickness=0.001)]
        for k in range(9):
            yy = y0 + 0.016 + k * (y1 - y0 - 0.032) / 8
            parts.append(K.conform_grid(f"Hood_Vent_{s}_Slat_{k}", col, S, rect(x0 + 0.004, x1 - 0.004, yy - 0.0045, yy + 0.0045),
                                        "top", 6, 1, offset=0.0055, mat=M["black"], thickness=0.0035))
        for p in parts:
            if p is not None:
                K.parent_keep(p, hood)
                made.append(p)
    # washer jets on the cowl
    Sc = K.Surface(["Cowl"])
    for k, x in enumerate((0.32, -0.32)):
        loc, nor = Sc.hit(x, -1.00, "top")
        if loc is not None:
            j = K.cylinder(f"Washer_Jet_{k}", col, loc + nor * 0.004, 0.007, 0.008, "z", 12, M["black"])
            K.parent_keep(j, bpy.data.objects["Cowl"])
            made.append(j)
    return made


def aero(col, M):
    made = []
    Sb = K.Surface(["Bumper_Front"])
    for sx, s in ((1, "L"), (-1, "R")):
        for k, (z, ln) in enumerate(((0.43, 0.075), (0.355, 0.095))):
            loc, nor = Sb.hit(-2.16, z, "left" if sx > 0 else "right")
            if loc is None:
                continue
            xr = loc.x - sx * 0.02
            out = [(xr, -2.20), (xr + sx * ln, -2.205 + 0.03), (xr + sx * ln, -2.185 + 0.03), (xr, -2.12)]
            if sx < 0:
                out = out[::-1]
            b = K.prism(f"Canard_{s}_{k}", col, out, "z", z - 0.003, z + 0.003, M["carbon"])
            made.append(b)
        # splitter end plate
        loc, nor = Sb.hit(-2.30, 0.30, "front")
        ep = K.box(f"Splitter_Endplate_{s}", col, (sx * 0.86, -2.27, 0.27), (0.006, 0.16, 0.06), M["carbon"])
        made.append(ep)
    for ob in made:
        K.parent_keep(ob, bpy.data.objects["Bumper_Front"])
    # gurney flap along the spoiler lip
    St = K.Surface(["Trunk"])
    hw = D.half_width(2.43) - 0.13
    rect = ((-hw, 2.395), (hw, 2.395), (hw, 2.425), (-hw, 2.425))
    g = K.conform_grid("Spoiler_Gurney_Flap", col, St, rect, "top", 16, 1, offset=0.008, mat=M["carbon"], thickness=0.016)
    if g:
        K.parent_keep(g, bpy.data.objects["Trunk"])
        made.append(g)
    return made


def emblems(col, M):
    made = []
    # front V emblem on the hood tip
    S = K.Surface(["Hood"])
    loc, nor = S.hit(0.0, -2.20, "top")
    if loc is not None:
        v = text_mesh("Emblem_Front_V", col, "V", 0.06, 0.002, M["chrome"])
        v.location = loc + nor * 0.0015
        v.rotation_euler = nor.to_track_quat("Z", "Y").to_euler()
        K.parent_keep(v, bpy.data.objects["Hood"])
        made.append(v)
    # plate lettering
    for name, sign in (("Plate_Front", -1), ("Plate_Rear", 1)):
        p = bpy.data.objects.get(name)
        if p is None:
            continue
        c = p.matrix_world.translation
        t = text_mesh(name + "_Text", col, "VX · 2026", 0.068, 0.0012, M["plate_text"])
        t.location = (c.x, c.y + sign * 0.0022, c.z - 0.004)
        t.rotation_euler = (math.radians(90), 0, 0 if sign < 0 else math.pi)
        K.parent_keep(t, p)
        made.append(t)
        tag = text_mesh(name + "_Tag", col, "EV", 0.022, 0.0012, M["cap_blue"])
        tag.location = (c.x + 0.23 * (-1 if sign < 0 else 1), c.y + sign * 0.0022, c.z)
        tag.rotation_euler = t.rotation_euler
        K.parent_keep(tag, p)
        made.append(tag)
    return made


def wheel_extras(col, M):
    made = []
    R_RIM = C.RIM_DIAMETER / 2
    xo = C.TIRE_WIDTH / 2 - 0.012
    for tag in ("FL", "FR", "RL", "RR"):
        w = bpy.data.objects.get(f"Wheel_{tag}")
        if w is None:
            continue
        a = math.radians(36)
        # valve stem on the outboard lip, between two spokes
        vs = K.cylinder(f"Valve_Stem_{tag}", col, (0, 0, 0), 0.0035, 0.022, "x", 10, M["chrome"])
        vc = K.cylinder(f"Valve_Cap_{tag}", col, (0.011, 0, 0), 0.0042, 0.008, "x", 10, M["black"])
        for ob in (vs, vc):
            ob.data.transform(Matrix.Translation((xo - 0.016, 0, R_RIM - 0.018)))
            ob.data.transform(Matrix.Rotation(a, 4, "X"))
            ob.parent = w
            made.append(ob)
        # caliper lettering (fixed part, under the steer pivot)
        cal = bpy.data.objects.get(f"Brake_Caliper_{tag}")
        if cal is not None:
            dg = bpy.context.evaluated_depsgraph_get()
            bb = [cal.matrix_world @ Vector(b) for b in cal.bound_box]
            mx = Vector((max(b.x for b in bb), max(b.y for b in bb), max(b.z for b in bb)))
            mn = Vector((min(b.x for b in bb), min(b.y for b in bb), min(b.z for b in bb)))
            c = (mx + mn) / 2
            outx = mx.x if tag.endswith("L") else mn.x
            t = text_mesh(f"Caliper_Text_{tag}", col, "VOLTA", 0.024, 0.0008, M["caliper_text"])
            t.location = (outx + (0.0012 if tag.endswith("L") else -0.0012), c.y, c.z)
            t.rotation_euler = (math.radians(90), 0, math.radians(90 if tag.endswith("L") else -90))
            K.parent_keep(t, cal)
            made.append(t)
    return made


def lid_liners(col, M):
    """Inner skins of the hood and trunk lid: insulation mat with stamped reinforcement ribs."""
    made = []
    felt = U.simple_material("Insulation_Felt", (0.03, 0.03, 0.032), 0.0, 1.0)
    rect = lambda a0, a1, b0, b1: ((a0, b0), (a1, b0), (a1, b1), (a0, b1))
    for name, (x0, x1, y0, y1) in (("Hood", (-0.46, 0.46, -2.02, -1.12)), ("Trunk", (-0.62, 0.62, 1.97, 2.36))):
        lid = bpy.data.objects[name]
        S = K.Surface([name])
        g = K.conform_grid(f"{name}_Inner_Liner", col, S, rect(x0, x1, y0, y1), "bottom", 16, 12, offset=0.004,
                           mat=felt, thickness=0.006)
        if g:
            K.parent_keep(g, lid)
            made.append(g)
        for k in range(3):          # reinforcement ribs
            xx = (-0.35, 0.0, 0.35)[k] * (x1 - x0) / 1.44
            r = K.conform_grid(f"{name}_Inner_Rib_{k}", col, S, rect(xx - 0.02, xx + 0.02, y0 + 0.03, y1 - 0.03), "bottom",
                               1, 10, offset=0.012, mat=M["black"], thickness=0.012)
            if r:
                K.parent_keep(r, lid)
                made.append(r)
    return made


# ------------------------------------------------------------------ chassis
def bellows(name, col, a, b, r0, r1, folds, mat):
    """Ribbed CV boot from a (small) to b (large) along the segment."""
    ax = (b - a)
    L = ax.length
    d = ax.normalized()
    ref = Vector((0, 0, 1)) if abs(d.z) < 0.9 else Vector((1, 0, 0))
    u = d.cross(ref).normalized()
    v = d.cross(u)
    rings = []
    n = folds * 2 + 1
    for k in range(n + 1):
        t = k / n
        r = r0 + (r1 - r0) * t
        r *= 1.0 + (0.18 if k % 2 else 0.0)
        c = a + d * (L * t)
        rings.append([c + u * (r * math.cos(2 * math.pi * j / 14)) + v * (r * math.sin(2 * math.pi * j / 14))
                      for j in range(14)])
    ob = K.loft(name, col, rings, mat=mat)
    return ob


def tube(name, col, pts, r, mat, n=10):
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "3D"
    sp = cu.splines.new("BEZIER")
    sp.bezier_points.add(len(pts) - 1)
    for bp, p in zip(sp.bezier_points, pts):
        bp.co = p
        bp.handle_left_type = bp.handle_right_type = "AUTO"
    cu.bevel_depth = r
    cu.bevel_resolution = 2
    cu.use_fill_caps = True
    U.remove_object(name)
    ob = bpy.data.objects.new(name, cu)
    col.objects.link(ob)
    cu.materials.append(mat)
    return ob


def drive_unit(col, M, tag, yc, sgn):
    made = []
    z = C.AXLE_Z
    made.append(K.cylinder(f"Drive_Unit_{tag}_Motor", col, (0.11, yc, z), 0.125, 0.30, "x", 32, M["cast"]))
    for k in range(9):            # cooling fins
        made.append(K.cylinder(f"Drive_Unit_{tag}_Fin_{k}", col, (-0.01 + k * 0.03, yc, z), 0.132, 0.006, "x", 32, M["cast"]))
    made.append(K.cylinder(f"Drive_Unit_{tag}_Endcap", col, (0.27, yc, z), 0.10, 0.025, "x", 32, M["cast"]))
    gb = K.box(f"Drive_Unit_{tag}_Gearbox", col, (-0.12, yc + sgn * 0.03, z + 0.01), (0.17, 0.30, 0.26), M["cast"])
    bev = gb.modifiers.new("Bevel", "BEVEL")
    bev.width, bev.segments = 0.02, 3
    made.append(gb)
    inv = K.box(f"Drive_Unit_{tag}_Inverter", col, (0.05, yc - sgn * 0.02, z + 0.16), (0.36, 0.22, 0.07), M["cast"])
    bev = inv.modifiers.new("Bevel", "BEVEL")
    bev.width, bev.segments = 0.012, 2
    made.append(inv)
    for k in range(6):            # bolts on the inverter lid
        x = -0.11 + k * 0.064
        for s2 in (-1, 1):
            made.append(K.cylinder(f"Drive_Unit_{tag}_Bolt_{k}_{s2}", col, (x, yc - sgn * 0.02 + s2 * 0.1, z + 0.197),
                                   0.006, 0.006, "z", 8, M["steel"]))
    # orange HV cables from the inverter towards the battery
    for k, dx in enumerate((-0.03, 0.03)):
        made.append(tube(f"Drive_Unit_{tag}_HV_Cable_{k}", col,
                         [Vector((dx, yc + sgn * 0.13, z + 0.16)), Vector((dx, yc + sgn * 0.30, z + 0.06)),
                          Vector((dx * 2, yc + sgn * 0.48, 0.24))], 0.011, M["orange"]))
    # drive shafts with CV boots
    for sx, s in ((1, "L"), (-1, "R")):
        x_in = 0.28 if sx > 0 else -0.21
        x_out = sx * (C.TRACK_FRONT / 2 - 0.14)
        made.append(K.cylinder(f"Drive_Shaft_{tag}{s}", col, ((x_in + x_out) / 2, yc, z), 0.014, abs(x_out - x_in), "x", 12,
                               M["steel"]))
        made.append(bellows(f"CV_Boot_{tag}{s}_Inner", col, Vector((x_in + sx * 0.10, yc, z)), Vector((x_in, yc, z)),
                            0.016, 0.042, 4, M["boot"]))
        made.append(bellows(f"CV_Boot_{tag}{s}_Outer", col, Vector((x_out - sx * 0.10, yc, z)), Vector((x_out, yc, z)),
                            0.016, 0.040, 4, M["boot"]))
    return made


def subframe(col, M, tag, yc):
    made = []
    zt = 0.25
    for sx in (1, -1):
        made.append(K.box(f"Subframe_{tag}_Rail_{'L' if sx > 0 else 'R'}", col, (sx * 0.42, yc, zt), (0.06, 0.70, 0.07),
                          M["steel"]))
    for k, dy in enumerate((-0.30, 0.30)):
        made.append(K.box(f"Subframe_{tag}_Cross_{k}", col, (0, yc + dy, zt), (0.90, 0.07, 0.06), M["steel"]))
    for sx in (1, -1):
        for dy in (-0.30, 0.30):
            made.append(K.cylinder(f"Subframe_{tag}_Mount_{sx}_{dy}", col, (sx * 0.42, yc + dy, zt + 0.05), 0.03, 0.03,
                                   "z", 16, M["boot"]))
    # anti-roll bar with drop links
    ys = yc + (0.24 if yc < 0 else -0.24)
    made.append(tube(f"Anti_Roll_Bar_{tag}", col,
                     [Vector((-0.66, ys - 0.10 * (1 if yc < 0 else -1), 0.33)), Vector((-0.50, ys, 0.30)),
                      Vector((0.0, ys, 0.30)), Vector((0.50, ys, 0.30)),
                      Vector((0.66, ys - 0.10 * (1 if yc < 0 else -1), 0.33))], 0.012, M["steel"]))
    for sx in (1, -1):
        made.append(K.cylinder(f"Anti_Roll_Bar_{tag}_Link_{'L' if sx > 0 else 'R'}", col,
                               (sx * 0.66, ys - 0.10 * (1 if yc < 0 else -1), 0.40), 0.007, 0.14, "z", 8, M["steel"]))
    return made


def battery(col, M):
    made = []
    y0, y1 = C.AXLE_Y_FRONT + 0.50, C.AXLE_Y_REAR - 0.50
    for sx in (1, -1):
        made.append(K.box(f"Battery_Side_Rail_{'L' if sx > 0 else 'R'}", col, (sx * 0.79, (y0 + y1) / 2, 0.215),
                          (0.04, y1 - y0, 0.06), M["cast"]))
        b = K.cylinder(f"Battery_Bolt_{'L' if sx > 0 else 'R'}", col, (sx * 0.79, y0 + 0.05, 0.183), 0.008, 0.006, "z", 8,
                       M["steel"])
        a = b.modifiers.new("Array", "ARRAY")
        a.count, a.use_relative_offset, a.use_constant_offset = 18, False, True
        a.constant_offset_displace = (0, (y1 - y0 - 0.10) / 17, 0)
        made.append(b)
    for k, yy in enumerate((y0 + 0.02, y1 - 0.02)):
        b = K.cylinder(f"Battery_Bolt_End_{k}", col, (-0.70, yy, 0.183), 0.008, 0.006, "z", 8, M["steel"])
        a = b.modifiers.new("Array", "ARRAY")
        a.count, a.use_relative_offset, a.use_constant_offset = 8, False, True
        a.constant_offset_displace = (0.2, 0, 0)
        made.append(b)
    # coolant lines along the tunnel
    for k, x in enumerate((-0.06, 0.06)):
        made.append(tube(f"Coolant_Line_{k}", col, [Vector((x, y0 - 0.25, 0.28)), Vector((x, y0, 0.20)),
                                                    Vector((x, y1, 0.20)), Vector((x, y1 + 0.25, 0.28))], 0.008, M["boot"]))
    return made


# ------------------------------------------------------------------ storage
def frunk(col, M):
    made = []
    y0, y1 = -2.08, -1.64
    rings = []
    for z, k in ((0.44, 0.86), (0.47, 0.95), (0.72, 1.0)):
        rings.append([Vector((x * k, y, z)) for (x, y) in K.rounded_rect(0, (y0 + y1) / 2, 1.10, y1 - y0, 0.06, 3)])
    tub = K.loft("Frunk_Tub", col, rings, cap_start=True, cap_end=False, mat=M["liner"])
    so = tub.modifiers.new("Solidify", "SOLIDIFY")
    so.thickness = 0.004
    tub.data.polygons.foreach_set("use_smooth", [True] * len(tub.data.polygons))
    made.append(tub)
    made.append(K.box("Frunk_Carpet", col, (0, (y0 + y1) / 2, 0.447), (0.90, y1 - y0 - 0.08, 0.008), M["carpet"]))
    for k, x in enumerate((-0.42, 0.42)):
        made.append(K.cylinder(f"Frunk_Tie_Down_{k}", col, (x, y0 + 0.06, 0.49), 0.016, 0.004, "y", 16, M["alu"]))
    made.append(K.box("Frunk_Light", col, (0, y1 - 0.005, 0.69), (0.12, 0.006, 0.02), M["lamp"]))
    seal = [Vector((x, y, 0.725)) for (x, y) in K.rounded_rect(0, (y0 + y1) / 2, 1.11, y1 - y0 + 0.01, 0.06, 4)]
    made.append(tube("Frunk_Seal", col, seal + [seal[0]], 0.006, M["rubber"]))
    # service area between the frunk and the cowl: cover with fluid caps
    made.append(K.box("Service_Cover", col, (0, -1.33, 0.80), (1.20, 0.58, 0.02), M["plastic"]))
    for nm, x, y, mat in (("Washer", 0.42, -1.25, "cap_blue"), ("Coolant", -0.40, -1.30, "cap_yellow"),
                          ("Brake_Fluid", 0.30, -1.10, "cap_yellow")):
        made.append(K.cylinder(f"Service_Cap_{nm}", col, (x, y, 0.82), 0.028, 0.025, "z", 20, M[mat]))
    made.append(K.box("Service_Cabin_Filter_Cover", col, (-0.15, -1.12, 0.815), (0.40, 0.10, 0.012), M["liner"]))
    for k, x in enumerate((-0.55, 0.55)):
        made.append(K.box(f"Strut_Tower_Brace_{k}", col, (x, -1.46, 0.80), (0.16, 0.16, 0.02), M["cast"]))
    return made


def trunk(col, M):
    made = []
    zf = 0.60
    y0, y1 = 1.47, 2.28
    made.append(K.box("Trunk_Floor", col, (0, (y0 + y1) / 2, zf), (1.36, y1 - y0, 0.02), M["carpet"]))
    for sx in (1, -1):
        made.append(K.box(f"Trunk_Side_Trim_{'L' if sx > 0 else 'R'}", col, (sx * 0.69, (y0 + y1) / 2, zf + 0.22),
                          (0.02, y1 - y0, 0.44), M["carpet"]))
        made.append(K.box(f"Trunk_Light_{'L' if sx > 0 else 'R'}", col, (sx * 0.678, 1.85, zf + 0.38),
                          (0.006, 0.08, 0.02), M["lamp"]))
        for k, yy in enumerate((y0 + 0.08, y1 - 0.08)):
            made.append(K.cylinder(f"Trunk_Tie_Down_{'L' if sx > 0 else 'R'}_{k}", col, (sx * 0.675, yy, zf + 0.06),
                                   0.018, 0.005, "x", 16, M["alu"]))
    made.append(K.box("Trunk_Sill_Plate", col, (0, y1 + 0.02, zf + 0.04), (1.30, 0.06, 0.012), M["alu"]))
    made.append(K.box("Trunk_Striker", col, (0, y1 + 0.03, zf + 0.06), (0.04, 0.02, 0.02), M["steel"]))
    made.append(K.cylinder("Trunk_12V_Socket", col, (0.678, 2.05, zf + 0.20), 0.014, 0.006, "x", 16, M["black"]))
    made.append(K.box("Trunk_Floor_Handle", col, (0, y1 - 0.03, zf + 0.012), (0.12, 0.02, 0.006), M["plastic"]))
    return made


# ------------------------------------------------------------------ main
def main():
    U.open_or_new()
    col = U.collection("Details_HD")
    U.clear_collection(col)
    chassis = U.collection("Chassis")
    U.clear_collection(chassis)
    storage = U.collection("Storage")
    U.clear_collection(storage)
    M = mats()
    n = 0
    n += len(glass_seals(col, M))
    n += len(frit_bands(col, M))
    n += len(hood_vents(col, M))
    n += len(aero(col, M))
    n += len(emblems(col, M))
    n += len(lid_liners(col, M))
    n += len(wheel_extras(col, M))
    n += len(drive_unit(chassis, M, "Front", C.AXLE_Y_FRONT + 0.06, 1))
    n += len(drive_unit(chassis, M, "Rear", C.AXLE_Y_REAR - 0.06, -1))
    n += len(subframe(chassis, M, "Front", C.AXLE_Y_FRONT))
    n += len(subframe(chassis, M, "Rear", C.AXLE_Y_REAR))
    n += len(battery(chassis, M))
    n += len(frunk(storage, M))
    n += len(trunk(storage, M))
    print("HD DETAILS:", n, "objects")
    U.save()


if __name__ == "__main__":
    main()
