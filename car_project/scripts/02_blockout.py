"""Stage 1 — low-poly body blockout.

Run: blender --background --python scripts/02_blockout.py

* Places the blueprints in the scene as image empties (30 % opacity).
* Lofts the parametric cross-sections from design.py into an all-quad half
  body (x >= 0) with a Mirror modifier (X, clipping) and creased design lines.
* Cuts the angular wheel arches and adds simple arch liners + wheel stand-ins.
* Checks the silhouette against the blueprints (tolerance 2 cm) and renders
  4 EEVEE previews.
"""
import importlib
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy
import bmesh
from mathutils import Vector

import config as C
import design as D
import common as U

AXLES = (C.AXLE_Y_FRONT, C.AXLE_Y_REAR)
CREASES = D.crease_indices()
IDX = dict(zip(["floor", "sill_b", "sill_t", "cut", "door_mid", "char", "slab", "belt", "valley", "roof_e", "roofm"],
               CREASES))
SIDE_TOP = IDX["belt"]           # faces below this ring index may be cut by arches


def point_in_poly(p, poly):
    x, y = p
    inside = False
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        if (y1 > y) != (y2 > y):
            xin = x1 + (y - y1) * (x2 - x1) / (y2 - y1)
            if x < xin:
                inside = not inside
    return inside


def nearest_on_polyline(p, poly):
    best, bd = None, 1e9
    for a, b in zip(poly, poly[1:]):
        ab = (b[0] - a[0], b[1] - a[1])
        L2 = ab[0] ** 2 + ab[1] ** 2 or 1e-12
        t = max(0, min(1, ((p[0] - a[0]) * ab[0] + (p[1] - a[1]) * ab[1]) / L2))
        q = (a[0] + ab[0] * t, a[1] + ab[1] * t)
        d = math.dist(p, q)
        if d < bd:
            best, bd = q, d
    return best


def clip_arch(y, sec):
    """Reference section with the wheel-arch opening removed (as the mesh has it)."""
    out = []
    for x, z in sec:
        for ay in AXLES:
            if x > 0.60 and point_in_poly((y, z), arch_polygon(ay)):
                x = 0.60
        out.append((x, z))
    return out


def arch_polygon(ay):
    arch = D.wheel_arch(ay)
    return arch + [(ay + 0.475, -1.0), (ay - 0.475, -1.0)]


def body_stations():
    ys = set(round(y, 4) for y in D.stations())
    for ay in AXLES:
        for dy, _ in C.WHEEL_ARCH_SHAPE:
            ys.add(round(ay + dy, 4))
    ys = sorted(ys)
    out = [ys[0]]
    for y in ys[1:]:
        if y - out[-1] > 0.025:
            out.append(y)
        else:  # keep arch-corner stations exact
            if any(abs(y - (ay + dy)) < 1e-3 for ay in AXLES for dy, _ in C.WHEEL_ARCH_SHAPE):
                out[-1] = y
    return out


def build_body(col):
    ys = body_stations()
    rings = [D.section(y) for y in ys]
    K = len(rings[0]) - 1
    bm = bmesh.new()
    V = [[bm.verts.new((x, y, z)) for (x, z) in ring] for y, ring in zip(ys, rings)]
    bm.verts.ensure_lookup_table()
    face_tag = {}
    for i in range(len(ys) - 1):
        for j in range(K):
            f = bm.faces.new((V[i][j], V[i][j + 1], V[i + 1][j + 1], V[i + 1][j]))
            face_tag[f] = (i, j)
    # ladder caps (all quads) at nose and tail
    for i in (0, len(ys) - 1):
        for a in range((K + 1) // 2 - 1):
            q = (V[i][a], V[i][a + 1], V[i][K - a - 1], V[i][K - a])
            f = bm.faces.new(q if i == 0 else q[::-1])
            face_tag[f] = (i, -1)

    # material slots: 0 paint, 1 glass, 2 black roof, 3 matte plastic
    for f, (i, j) in face_tag.items():
        if j < 0:
            continue
        yc = 0.5 * (ys[i] + ys[i + 1])
        c = D.cabin_factor(yc)
        f.material_index = 0
        if IDX["belt"] <= j < IDX["roof_e"] and C.DLO_FRONT_Y < yc < C.DLO_REAR_Y and c > 0.5:
            f.material_index = 1
        elif j >= IDX["roof_e"]:
            if -0.98 < yc < -0.20 or 1.06 < yc < 1.95:
                f.material_index = 1
            elif -0.20 <= yc <= 1.06:
                f.material_index = 2
        elif j < IDX["sill_t"] or (j < IDX["cut"] and -1.0 < yc < 1.0):
            f.material_index = 3

    # --- wheel arches
    cut = []
    for f, (i, j) in face_tag.items():
        if j < 0 or j >= SIDE_TOP:
            continue
        cen = f.calc_center_median()
        if cen.x < 0.60:
            continue
        for ay in AXLES:
            if point_in_poly((cen.y, cen.z), arch_polygon(ay)):
                cut.append(f)
                break
    bmesh.ops.delete(bm, geom=cut, context="FACES_ONLY")
    loose = [v for v in bm.verts if not v.link_faces]
    bmesh.ops.delete(bm, geom=loose, context="VERTS")
    boundary = [e for e in bm.edges if e.is_boundary]
    bverts = {v for e in boundary for v in e.verts if v.co.x > 0.70}
    for v in bverts:
        ay = min(AXLES, key=lambda a: abs(a - v.co.y))
        arch = D.wheel_arch(ay)
        if abs(v.co.y - ay) < 0.60:
            q = nearest_on_polyline((v.co.y, v.co.z), arch)
            v.co.y, v.co.z = q
    # inward lip on the arch edge (gives the opening visible thickness)
    lip_edges = [e for e in bm.edges if e.is_boundary and all(v.co.x > 0.70 for v in e.verts)]
    res = bmesh.ops.extrude_edge_only(bm, edges=lip_edges)
    for v in [g for g in res["geom"] if isinstance(g, bmesh.types.BMVert)]:
        v.co.x -= 0.035
    for f in [g for g in res["geom"] if isinstance(g, bmesh.types.BMFace)]:
        f.material_index = 3

    # --- creases on design lines (keeps the hard edges under Subdivision)
    crease = bm.edges.layers.float.get("crease_edge") or bm.edges.layers.float.new("crease_edge")
    ring_of = {}
    for i, row in enumerate(V):
        for j, v in enumerate(row):
            if v.is_valid:
                ring_of[v] = j
    hard = {IDX["sill_t"]: 0.8, IDX["cut"]: 0.7, IDX["char"]: 1.0, IDX["slab"]: 0.6, IDX["belt"]: 0.9,
            IDX["roof_e"]: 0.8, IDX["floor"]: 0.6}
    for e in bm.edges:
        a, b = e.verts
        ja, jb = ring_of.get(a), ring_of.get(b)
        if ja is not None and ja == jb and ja in hard:
            e[crease] = hard[ja]
    # nose / tail cap borders
    for i in (0, len(V) - 1):
        for j in range(K):
            if V[i][j].is_valid and V[i][j + 1].is_valid:
                e = bm.edges.get((V[i][j], V[i][j + 1]))
                if e:
                    e[crease] = max(e[crease], 0.85)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    # make sure normals point outward (roof faces should point +Z)
    roof = [f for f in bm.faces if f.calc_center_median().z > 1.45]
    if roof and sum(f.normal.z for f in roof) < 0:
        bmesh.ops.reverse_faces(bm, faces=bm.faces)

    ob = U.mesh_object("Body_Blockout", col, bm=bm)
    bm.free()
    mods = ob.modifiers
    m = mods.new("Mirror", "MIRROR")
    m.use_axis[0] = True
    m.use_clip = True
    m.use_mirror_merge = True
    m.merge_threshold = 0.001
    s = mods.new("Subdivision", "SUBSURF")
    s.levels = C.SUBDIV_VIEWPORT
    s.render_levels = C.SUBDIV_RENDER
    U.shade_smooth(ob, 30)
    mats = [U.simple_material("Paint_Body", C.PAINT_COLORS[C.PAINT_DEFAULT], 0.9, 0.3, coat=1.0),
            U.simple_material("Glass_Tinted", (0.02, 0.025, 0.03), 0.0, 0.05),
            U.simple_material("Paint_Black_Gloss", (0.005, 0.005, 0.006), 0.0, 0.08, coat=1.0),
            U.simple_material("Plastic_Black_Matte", (0.018, 0.018, 0.02), 0.0, 0.7)]
    for mt in mats:
        ob.data.materials.append(mt)
    return ob, ys


def build_arch_liners(col):
    obs = []
    for ay, tag in ((AXLES[0], "F"), (AXLES[1], "R")):
        arch = D.wheel_arch(ay, n_per=4)
        arch = [(y, max(z, C.AXLE_Z - 0.10)) for y, z in arch]
        for side, sx in (("L", -1), ("R", 1)):
            name = f"Wheel_Arch_Liner_{tag}{side}"
            x_in, x_out = 0.56, 0.93
            verts, faces = [], []
            n = len(arch)
            for (y, z) in arch:
                verts.append((sx * x_in, y, z - 0.004))
                verts.append((sx * x_out, y, z - 0.004))
            for k in range(n - 1):
                a, b = 2 * k, 2 * (k + 1)
                faces.append((a, b, b + 1, a + 1) if sx > 0 else (a, a + 1, b + 1, b))
            # inner wall
            base = len(verts)
            for (y, z) in arch:
                verts.append((sx * x_in, y, C.AXLE_Z - 0.12))
            for k in range(n - 1):
                faces.append((2 * k, base + k, base + k + 1, 2 * (k + 1)) if sx > 0 else
                             (2 * k, 2 * (k + 1), base + k + 1, base + k))
            ob = U.mesh_object(name, col, verts=verts, faces=faces)
            ob.data.materials.append(bpy.data.materials["Plastic_Black_Matte"])
            obs.append(ob)
    return obs


def build_wheel_standins(col):
    mat_t = U.simple_material("Rubber_Tire", (0.02, 0.02, 0.022), 0, 0.85)
    mat_r = U.simple_material("Aluminum_Brushed", (0.6, 0.62, 0.64), 1.0, 0.3)
    for ay, fr, track in ((AXLES[0], "F", C.TRACK_FRONT), (AXLES[1], "R", C.TRACK_REAR)):
        for side, sx in (("L", -1), ("R", 1)):
            name = f"Wheel_{fr}{side}_Blockout"
            U.remove_object(name)
            bm = bmesh.new()
            bmesh.ops.create_cone(bm, cap_ends=True, segments=32, radius1=C.WHEEL_RADIUS,
                                  radius2=C.WHEEL_RADIUS, depth=C.TIRE_WIDTH)
            rim = bmesh.new()
            ob = U.mesh_object(name, col, bm=bm)
            bm.free()
            rim.free()
            ob.rotation_euler = (0, math.radians(90), 0)
            ob.location = (sx * track / 2, ay, C.AXLE_Z)
            ob.data.materials.append(mat_t)
            U.shade_smooth(ob, 40)
            # rim disc
            rn = f"Wheel_{fr}{side}_Rim_Blockout"
            U.remove_object(rn)
            bm = bmesh.new()
            bmesh.ops.create_cone(bm, cap_ends=True, segments=32, radius1=C.RIM_DIAMETER / 2,
                                  radius2=C.RIM_DIAMETER / 2, depth=0.02)
            r = U.mesh_object(rn, col, bm=bm)
            bm.free()
            r.rotation_euler = (0, math.radians(90), 0)
            r.location = (sx * (track / 2 + C.TIRE_WIDTH / 2 - 0.02), ay, C.AXLE_Z)
            r.data.materials.append(mat_r)


# ------------------------------------------------------------------ silhouette check
def silhouette_check(body):
    """Rasterise the evaluated (mirrored, unsubdivided) body in side/front/top and
    compare with the blueprint silhouettes generated from the design."""
    from PIL import Image, ImageDraw, ImageFilter, ImageChops
    bp = importlib.import_module("01_blueprint")
    dg = bpy.context.evaluated_depsgraph_get()
    sub = body.modifiers["Subdivision"]
    sub.show_viewport = False
    dg.update()
    ev = body.evaluated_get(dg)
    me = ev.to_mesh()
    polys = [[(me.vertices[i].co.x, me.vertices[i].co.y, me.vertices[i].co.z) for i in p.vertices]
             for p in me.polygons]
    ev.to_mesh_clear()
    sub.show_viewport = True

    S = 300.0  # px per metre (3.3 mm / px)
    report = {}
    views = {
        "side": (lambda p: (p[1], p[2]), (-2.6, 2.7, -0.1, 1.75)),
        "front": (lambda p: (p[0], p[2]), (-1.1, 1.1, -0.1, 1.75)),
        "top": (lambda p: (p[1], p[0]), (-2.6, 2.7, -1.1, 1.1)),
    }
    # blueprint reference polygons
    sections = [(y, D.section(y, 4)) for y in D.stations(spacing=0.02, end_n=14)]
    ref = {
        "side": [[(y, max(z for _, z in s)) for y, s in sections] +
                 [(y, min(z for _, z in s)) for y, s in sections][::-1]],
        "front": [[(x, z) for x, z in clip_arch(y, s)] + [(-x, z) for x, z in clip_arch(y, s)[::-1]]
                  for y, s in sections],
        "top": [[(y, max(x for x, _ in s)) for y, s in sections] +
                [(y, -max(x for x, _ in s)) for y, s in sections][::-1]],
    }
    holes = {"side": [arch_polygon(ay) for ay in AXLES]}
    overlays = []
    for name, (proj, (u0, u1, v0, v1)) in views.items():
        Wd, Hd = int((u1 - u0) * S), int((v1 - v0) * S)
        tp = lambda u, v: ((u - u0) * S, (v1 - v) * S)
        mm = Image.new("L", (Wd, Hd), 0)
        d = ImageDraw.Draw(mm)
        for p in polys:
            d.polygon([tp(*proj(q)) for q in p], fill=255)
        rm = Image.new("L", (Wd, Hd), 0)
        d2 = ImageDraw.Draw(rm)
        for p in ref[name]:
            d2.polygon([tp(*q) for q in p], fill=255)
        if name == "side":  # the side silhouette of the mesh is seen with arches open
            for h in holes["side"]:
                d2.polygon([tp(*q) for q in h], fill=0)
                d.polygon([tp(*q) for q in h], fill=0)
        # outer silhouette only: fill interior holes (wheel-well openings behind the wheels)
        def fill_holes(m):
            f = m.copy()
            ImageDraw.floodfill(f, (0, 0), 128)
            return f.point(lambda v: 0 if v == 128 else 255)
        mm, rm = fill_holes(mm), fill_holes(rm)
        # max deviation search
        dev = None
        for mm_tol in (5, 10, 15, 20, 30, 50, 80):
            k = max(1, int(mm_tol / 1000 * S))
            k = 2 * k + 1
            grow = rm.filter(ImageFilter.MaxFilter(k))
            shrink = rm.filter(ImageFilter.MinFilter(k))
            out_ = ImageChops.subtract(mm, grow)
            in_ = ImageChops.subtract(shrink, mm)
            bad = sum(1 for v in ImageChops.add(out_, in_).get_flattened_data() if v > 128)
            if bad == 0:
                dev = mm_tol
                break
        report[name] = dev
        # overlay: blueprint grey fill, mesh outline red
        ov = Image.new("RGB", (Wd, Hd), "white")
        ov.paste((200, 205, 215), mask=rm)
        edge = ImageChops.subtract(mm.filter(ImageFilter.MaxFilter(3)), mm.filter(ImageFilter.MinFilter(3)))
        ov.paste((220, 30, 30), mask=edge)
        overlays.append(ov)
    total_w = max(o.width for o in overlays)
    sheet = Image.new("RGB", (total_w, sum(o.height for o in overlays)), "white")
    yy = 0
    for o in overlays:
        sheet.paste(o, (0, yy))
        yy += o.height
    path = os.path.join(C.PREVIEW_DIR, "stage1_silhouette_check.png")
    sheet.save(path)
    bb = [Vector(c) for c in body.bound_box]
    dims = (2 * max(abs(v.x) for v in bb), max(v.y for v in bb) - min(v.y for v in bb), max(v.z for v in bb))
    report["dims_w_l_h"] = [round(d, 4) for d in dims]
    report["polygons"] = len(polys)
    print("SILHOUETTE CHECK (max deviation mm, None = >80):", json.dumps(report))
    return report


def main():
    bp = importlib.import_module("01_blueprint")
    with open(os.path.join(C.BLUEPRINT_DIR, "blueprints.json")) as f:
        meta = json.load(f)
    bp.place_in_scene(meta)          # opens/creates car.blend and adds Blueprint_* empties
    sc = U.open_or_new()
    col = U.collection("Blockout")
    body, ys = build_body(col)
    build_arch_liners(col)
    build_wheel_standins(col)
    os.makedirs(C.PREVIEW_DIR, exist_ok=True)
    rep = silhouette_check(body)
    with open(os.path.join(C.PREVIEW_DIR, "stage1_report.json"), "w") as f:
        json.dump(rep, f, indent=2)
    U.save()
    if "--no-render" not in sys.argv:
        U.render_previews("stage1")
        U.save()


if __name__ == "__main__":
    main()
