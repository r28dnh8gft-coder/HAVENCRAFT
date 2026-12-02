"""Furniture & decor assets. Each builder creates one mesh object at the world
origin (front facing -Y, origin bottom-center) and returns it."""
import bpy
import bmesh
import math
import random
from mathutils import Vector, Matrix, Euler
import common as C
import shapes as S


def fix_ngons(ob):
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    ng = [f for f in bm.faces if len(f.verts) > 4]
    if ng:
        res = bmesh.ops.triangulate(bm, faces=ng, quad_method='BEAUTY', ngon_method='BEAUTY')
        bmesh.ops.join_triangles(bm, faces=res['faces'], angle_face_threshold=math.radians(2),
                                 angle_shape_threshold=math.radians(60))
    bm.to_mesh(ob.data)
    bm.free()


def finish(parts, name, coll):
    ob = C.join(parts, name, coll)
    C.clean_mesh(ob, merge=1e-6)
    fix_ngons(ob)
    C.recalc_normals(ob)
    C.origin_to_base(ob)
    ob.location = (0, 0, 0)
    ob['asset'] = 1
    return ob


def flatten(ob, axis, side, frac=0.18):
    """Flatten the bulge of a cushion on one side (where it rests on a frame)."""
    vs = ob.data.vertices
    vals = [v.co[axis] for v in vs]
    lo, hi = min(vals), max(vals)
    size = hi - lo
    if side < 0:
        lim = lo + frac * size
        for v in vs:
            if v.co[axis] < lim:
                v.co[axis] = lim
    else:
        lim = hi - frac * size
        for v in vs:
            if v.co[axis] > lim:
                v.co[axis] = lim
    ob.data.update()


def make_cushion(name, size, loc, mat, coll, rot=None, flat=((2, -1),), seed=1, pressure=6.0, res=0.025,
                 wrinkle=0.002):
    ob = S.cushion(name, *size, res=res, pressure=pressure, mat=mat, coll=coll, seed=seed, wrinkle=wrinkle)
    for ax, sd in flat:
        flatten(ob, ax, sd)
    # refit to requested size after flattening
    me = ob.data
    vs = [v.co for v in me.vertices]
    mn = Vector((min(v.x for v in vs), min(v.y for v in vs), min(v.z for v in vs)))
    mx = Vector((max(v.x for v in vs), max(v.y for v in vs), max(v.z for v in vs)))
    sc = Vector([size[i] / (mx[i] - mn[i]) for i in range(3)])
    me.transform(Matrix.Diagonal((*sc, 1)) @ Matrix.Translation(-(mn + mx) / 2))
    ob.location = loc
    if rot:
        ob.rotation_euler = rot
    return ob


def taper_leg(name, r0, r1, h, loc, mat, coll, segs=20):
    ob = C.cylinder(name, r0, h, loc, segs, 0.0015, 2, mat, coll, r2=r1)
    return ob


def sq_taper_leg(name, w0, w1, h, loc, mat, coll):
    bm = C.bm_box(w0, w0, h, (0, 0, h / 2))
    for v in bm.verts:
        if v.co.z < 1e-6:
            v.co.x *= w1 / w0
            v.co.y *= w1 / w0
    ob = C.mesh_obj(name, bm, coll)
    ob.location = loc
    C.add_bevel(ob, 0.003, 2)
    ob.data.materials.append(mat)
    return ob


# =================================================================== SOFA ===
def sofa(M, coll):
    F, K = M['sofa'], M['black_metal']
    parts = []
    # two modules: chaise (left) + main with right arm
    parts.append(C.box("base_ch", (0.9, 1.65, 0.2), (-1.05, -0.325, 0.22), 0.035, 5, F, coll))
    parts.append(C.box("base_mn", (2.1, 1.0, 0.2), (0.45, 0.0, 0.22), 0.035, 5, F, coll))
    parts.append(C.box("back_ch", (0.9, 0.18, 0.34), (-1.05, 0.41, 0.49), 0.04, 5, F, coll))
    parts.append(C.box("back_mn", (2.1, 0.18, 0.34), (0.45, 0.41, 0.49), 0.04, 5, F, coll))
    parts.append(C.box("arm_r", (0.18, 0.82, 0.30), (1.41, -0.09, 0.47), 0.04, 5, F, coll))
    for (x, y) in ((-1.44, -1.09), (-0.66, -1.09), (-1.44, 0.44), (-0.66, 0.44),
                   (-0.54, -0.44), (1.44, -0.44), (-0.54, 0.44), (1.44, 0.44)):
        parts.append(taper_leg("leg", 0.017, 0.013, 0.12, (x, y, 0.0), K, coll))
    frame = parts[:5]
    # seat cushions (cloth inflated)
    cz = 0.32
    sc = []
    sc.append(make_cushion("seat_ch", (0.89, 1.46, 0.15), (-1.05, -0.415, cz + 0.075), F, coll, seed=2))
    sc.append(make_cushion("seat_m1", (0.955, 0.81, 0.15), (-0.12, -0.085, cz + 0.075), F, coll, seed=3))
    sc.append(make_cushion("seat_m2", (0.955, 0.81, 0.15), (0.84, -0.085, cz + 0.075), F, coll, seed=4))
    parts += sc
    bpy.context.view_layer.update()
    for c in sc:
        S.settle(c, (0, 0, -1), frame, max_dist=0.05, step=0.002)
    # back cushions leaning on the back frame
    bc = []
    for i, x in enumerate((-1.03, -0.08, 0.86)):
        c = make_cushion(f"back_c{i}", (0.93, 0.2, 0.44), (x, 0.18, 0.72), F, coll,
                         rot=(math.radians(-11), 0, 0), flat=((1, 1),), seed=10 + i, pressure=7)
        bc.append(c)
    parts += bc
    bpy.context.view_layer.update()
    for c in bc:
        S.settle(c, (0, 0, -1), sc + frame, max_dist=0.15, step=0.005)
        S.settle(c, (0, 1, 0), frame, max_dist=0.15, step=0.005)
    return finish(parts, "SM_Sofa_L", coll)


def throw_pillow(M, coll, name, mat, size=0.5, seed=1):
    ob = make_cushion(name, (size, size, 0.17), (0, 0, 0.085), mat, coll, flat=(), seed=seed,
                      pressure=10, res=0.018, wrinkle=0.003)
    # pinch the corners like a real knife-edge pillow
    me = ob.data
    for v in me.vertices:
        d = max(abs(v.co.x), abs(v.co.y)) / (size / 2)
        v.co.z *= 1.0 - 0.55 * (d ** 4)
    C.origin_to_base(ob)
    ob.location = (0, 0, 0)
    ob['asset'] = 1
    return ob


# =============================================================== ARMCHAIR ===
def armchair(M, coll):
    F, O = M['armchair'], M['oak_z']
    parts = []
    body = [
        C.box("seatbase", (0.8, 0.82, 0.2), (0, 0, 0.24), 0.06, 6, F, coll),
        C.box("arm_l", (0.13, 0.82, 0.46), (-0.335, 0, 0.37), 0.06, 6, F, coll),
        C.box("arm_r", (0.13, 0.82, 0.46), (0.335, 0, 0.37), 0.06, 6, F, coll),
        C.box("back", (0.8, 0.14, 0.64), (0, 0.34, 0.46), 0.06, 6, F, coll),
    ]
    parts += body
    for (x, y) in ((-0.32, -0.33), (0.32, -0.33), (-0.32, 0.33), (0.32, 0.33)):
        parts.append(taper_leg("leg", 0.022, 0.015, 0.14, (x, y, 0.0), O, coll))
    seat = make_cushion("seat", (0.53, 0.66, 0.13), (0, -0.075, 0.40), F, coll, seed=21)
    parts.append(seat)
    bpy.context.view_layer.update()
    S.settle(seat, (0, 0, -1), body, max_dist=0.06, step=0.002)
    backc = make_cushion("backc", (0.52, 0.13, 0.32), (0, 0.17, 0.64), F, coll,
                         rot=(math.radians(-10), 0, 0), flat=((1, 1),), seed=22)
    parts.append(backc)
    bpy.context.view_layer.update()
    S.settle(backc, (0, 0, -1), [seat] + body, max_dist=0.1, step=0.003)
    S.settle(backc, (0, 1, 0), body, max_dist=0.1, step=0.003)
    return finish(parts, "SM_Armchair", coll)


def push_out(cloth, collider, clearance):
    """Post-sim cleanup: push any cloth vertex that ended inside / too close to the
    collider (or below the floor) back out along the collider surface normal."""
    bpy.context.view_layer.update()
    tree = S.bvh_of(collider)
    me = cloth.data
    moved = 0
    for v in me.vertices:
        co = cloth.matrix_world @ v.co
        loc, nrm, idx, dist = tree.find_nearest(co, 0.05)
        if loc is not None:
            inside = (co - loc).dot(nrm) < 0
            if inside or dist < clearance:
                co = loc + nrm * clearance
                moved += 1
        if co.z < clearance:
            co.z = clearance
            moved += 1
        v.co = cloth.matrix_world.inverted() @ co
    me.update()
    # light smoothing so pushed vertices don't leave dents
    print("blanket push_out moved", moved)


def blanket(M, coll, chair):
    """Knit throw draped over the armchair with a real cloth simulation."""
    chair.location = (0, 0, 0)
    col = chair.modifiers.new("Collision", 'COLLISION')
    chair.collision.thickness_outer = 0.004
    chair.collision.cloth_friction = 8.0
    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=56, y_segments=70, size=0.5)
    bmesh.ops.scale(bm, vec=(1.15, 1.45, 1), verts=bm.verts)
    ob = C.mesh_obj("SM_Blanket", bm, coll)
    ob.location = (0.18, -0.05, 0.95)
    ob.rotation_euler = (math.radians(4), math.radians(-6), math.radians(28))
    C.apply_transform(ob)

    def setup(s, cs):
        s.quality = 8
        s.mass = 0.4
        s.tension_stiffness = 20
        s.compression_stiffness = 20
        s.shear_stiffness = 10
        s.bending_stiffness = 0.6
        s.air_damping = 2.0
        cs.use_collision = True
        cs.distance_min = 0.006
        cs.collision_quality = 4
        cs.use_self_collision = True
        cs.self_distance_min = 0.004
    S.run_cloth(ob, 55, setup)
    bpy.context.view_layer.update()
    print("BB_SIM", [round(x, 3) for x in C.bbox_world(ob)[0]], [round(x, 3) for x in C.bbox_world(ob)[1]])
    chair.modifiers.remove(col)
    push_out(ob, chair, 0.006)
    sm = ob.modifiers.new("Smooth", 'SMOOTH')
    sm.factor, sm.iterations = 0.5, 4
    C.apply_mods(ob)
    push_out(ob, chair, 0.006)
    so = C.add_solidify(ob, 0.005, 0.0)
    so.use_even_offset = False
    so.thickness_clamp = 0.5
    C.apply_mods(ob)
    C.recalc_normals(ob)
    C.smooth(ob)
    ob.data.materials.append(M['blanket'])
    # keep origin aligned with the chair so both can be placed with one transform
    ob['asset'] = 1
    return ob


# ================================================================= TABLES ===
def coffee_table(M, coll):
    top = S.sym_prism("top", S.stadium_outline(1.2, 0.65, 16), 0.33, 0.36, M['marble'], coll)
    C.add_bevel(top, 0.004, 3)
    base = S.sym_prism("base", S.stadium_outline(0.86, 0.34, 12), 0.012, 0.33, M['walnut_z'], coll)
    C.add_bevel(base, 0.003, 2)
    plinth = S.sym_prism("plinth", S.stadium_outline(0.82, 0.30, 12), 0.0, 0.012, M['black_steel'], coll)
    C.add_bevel(plinth, 0.002, 1)
    return finish([top, base, plinth], "SM_CoffeeTable_Marble", coll)


def side_table(M, coll):
    top = S.sym_prism("top", S.disc_outline(0.23, 32), 0.50, 0.525, M['walnut'], coll)
    C.add_bevel(top, 0.004, 3)
    stem = C.cylinder("stem", 0.018, 0.488, (0, 0, 0.012), 20, 0.0, 1, M['black_metal'], coll)
    base = S.sym_prism("base", S.disc_outline(0.17, 32), 0.0, 0.012, M['black_metal'], coll)
    C.add_bevel(base, 0.003, 2)
    return finish([top, stem, base], "SM_SideTable", coll)


def dining_table(M, coll):
    Wd, Dp, Ht = 1.8, 0.9, 0.75
    parts = []
    top = S.sym_prism("top", S.roundrect_outline(Wd, Dp, 0.04, 6), Ht - 0.04, Ht, M['walnut'], coll)
    C.add_bevel(top, 0.004, 3)
    parts.append(top)
    ins = 0.1
    ah = 0.08
    za = Ht - 0.04 - ah / 2
    parts.append(C.box("ap_f", (Wd - 2 * ins - 0.06, 0.022, ah), (0, -Dp / 2 + ins + 0.011 + 0.01, za), 0.002, 2, M['walnut'], coll))
    parts.append(C.box("ap_b", (Wd - 2 * ins - 0.06, 0.022, ah), (0, Dp / 2 - ins - 0.011 - 0.01, za), 0.002, 2, M['walnut'], coll))
    parts.append(C.box("ap_l", (0.022, Dp - 2 * ins - 0.06, ah), (-Wd / 2 + ins + 0.011 + 0.01, 0, za), 0.002, 2, M['walnut_y'], coll))
    parts.append(C.box("ap_r", (0.022, Dp - 2 * ins - 0.06, ah), (Wd / 2 - ins - 0.011 - 0.01, 0, za), 0.002, 2, M['walnut_y'], coll))
    for sx in (-1, 1):
        for sy in (-1, 1):
            parts.append(sq_taper_leg("leg", 0.065, 0.045, Ht - 0.04,
                                      (sx * (Wd / 2 - ins), sy * (Dp / 2 - ins), 0), M['walnut_z'], coll))
    return finish(parts, "SM_DiningTable_Walnut", coll)


def dining_chair(M, coll):
    Wl, Fb = M['walnut_z'], M['chair_seat']
    parts = []
    sh = 0.445
    frame = S.sym_prism("seatframe", S.roundrect_outline(0.46, 0.44, 0.04, 5), sh - 0.025, sh, M['walnut'], coll)
    C.add_bevel(frame, 0.003, 2)
    parts.append(frame)
    pad = C.box("pad", (0.43, 0.41, 0.045), (0, -0.005, sh + 0.0225), 0.016, 5, Fb, coll)
    parts.append(pad)
    # splayed legs
    for sx in (-1, 1):
        for sy in (-1, 1):
            top = Vector((sx * 0.185, sy * 0.175, sh - 0.025))
            bot = Vector((sx * 0.205, sy * 0.195, 0.0))
            n = 6
            pts = [bot.lerp(top, i / n) for i in range(n + 1)]
            radii = [0.012 + 0.006 * i / n for i in range(n + 1)]
            parts.append(S.tube("leg", pts, 0.015, 16, Wl, coll, radii=radii))
    # back posts and curved backrest
    for sx in (-1, 1):
        a = Vector((sx * 0.17, 0.19, sh))
        b = Vector((sx * 0.175, 0.235, 0.76))
        parts.append(S.tube("post", [a.lerp(b, i / 5) for i in range(6)], 0.012, 14, Wl, coll))
    bm = bmesh.new()
    R, span, h, t = 0.42, 0.95, 0.14, 0.014
    nu, nz = 24, 4
    cy = 0.24 - R
    grid = {}
    for side, rr in (('o', R + t / 2), ('i', R - t / 2)):
        for i in range(nu + 1):
            a = -span / 2 + span * i / nu
            for k in range(nz + 1):
                grid[(side, i, k)] = bm.verts.new((rr * math.sin(a), cy + rr * math.cos(a), 0.66 + h * k / nz))
    for i in range(nu):
        for k in range(nz):
            bm.faces.new((grid[('o', i, k)], grid[('o', i + 1, k)], grid[('o', i + 1, k + 1)], grid[('o', i, k + 1)]))
            bm.faces.new((grid[('i', i, k)], grid[('i', i, k + 1)], grid[('i', i + 1, k + 1)], grid[('i', i + 1, k)]))
    for i in range(nu):
        bm.faces.new((grid[('o', i, nz)], grid[('o', i + 1, nz)], grid[('i', i + 1, nz)], grid[('i', i, nz)]))
        bm.faces.new((grid[('o', i, 0)], grid[('i', i, 0)], grid[('i', i + 1, 0)], grid[('o', i + 1, 0)]))
    for i in (0, nu):
        for k in range(nz):
            bm.faces.new((grid[('o', i, k)], grid[('o', i, k + 1)], grid[('i', i, k + 1)], grid[('i', i, k)]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    back = C.mesh_obj("backrest", bm, coll)
    back.data.materials.append(M['walnut'])
    C.add_bevel(back, 0.003, 2)
    parts.append(back)
    # side stretchers
    for sx in (-1, 1):
        a = Vector((sx * 0.195, -0.185, 0.16))
        b = Vector((sx * 0.195, 0.185, 0.16))
        parts.append(S.tube("str", [a, b], 0.008, 10, Wl, coll))
    return finish(parts, "SM_DiningChair", coll)


def console(M, coll):
    Wd, Dp, Ht = 1.4, 0.38, 0.78
    K = M['black_steel']
    parts = [C.box("top", (Wd, Dp, 0.03), (0, 0, Ht - 0.015), 0.003, 3, M['oak'], coll),
             C.box("shelf", (Wd - 0.06, Dp - 0.06, 0.025), (0, 0, 0.2125), 0.003, 3, M['oak'], coll)]
    for sx in (-1, 1):
        for sy in (-1, 1):
            parts.append(C.box("leg", (0.02, 0.02, Ht - 0.03), (sx * (Wd / 2 - 0.04), sy * (Dp / 2 - 0.04), (Ht - 0.03) / 2),
                               0.002, 2, K, coll))
        parts.append(C.box("rail", (0.02, Dp - 0.1, 0.02), (sx * (Wd / 2 - 0.04), 0, 0.19), 0.002, 2, K, coll))
        parts.append(C.box("railt", (0.02, Dp - 0.1, 0.02), (sx * (Wd / 2 - 0.04), 0, Ht - 0.04), 0.002, 2, K, coll))
    return finish(parts, "SM_Console", coll)


# ================================================================ LIGHTING ==
def floor_lamp(M, coll):
    K = M['black_metal']
    base = S.lathe("base", [(0, 0), (0.15, 0), (0.152, 0.004), (0.152, 0.018), (0.148, 0.024), (0.02, 0.026), (0, 0.026)],
                   64, K, coll, smooth_angle=50)
    pole = C.cylinder("pole", 0.011, 1.40, (0, 0, 0.026), 16, 0.0, 1, K, coll)
    shade_z0, shade_h = 1.26, 0.32
    prof = [(0.235, shade_z0), (0.205, shade_z0 + shade_h), (0.202, shade_z0 + shade_h),
            (0.232, shade_z0 + 0.0), ]
    shade = S.lathe("shade", [(0.235, shade_z0), (0.205, shade_z0 + shade_h), (0.202, shade_z0 + shade_h - 0.001),
                              (0.232, shade_z0 + 0.001), (0.235, shade_z0)], 64, M['lampshade'], coll, smooth_angle=60)
    parts = [base, pole, shade]
    # spider arms from pole top to shade rim
    zt = shade_z0 + shade_h - 0.01
    for i in range(3):
        a = 2 * math.pi * i / 3
        parts.append(S.tube("arm", [(0, 0, zt - 0.06), (0.2 * math.cos(a), 0.2 * math.sin(a), zt)], 0.003, 8, K, coll))
    sock = C.cylinder("socket", 0.018, 0.05, (0, 0, 1.40), 16, 0.002, 2, K, coll)
    parts.append(sock)
    bulb = S.lathe("bulb", [(0, 1.45), (0.015, 1.452), (0.03, 1.47), (0.035, 1.49), (0.03, 1.51), (0.015, 1.522),
                            (0, 1.525)], 24, M['bulb'], coll)
    parts.append(bulb)
    return finish(parts, "SM_FloorLamp", coll)


def pendant(M, coll, drop=1.40):
    K = M['black_metal']
    # dome: outer black, inner white
    outer = [(0.21, 0.0), (0.208, 0.03), (0.195, 0.07), (0.17, 0.11), (0.13, 0.145), (0.08, 0.168), (0.035, 0.178)]
    inner = [(p[0] - 0.002, p[1] - 0.0015) for p in outer]
    shade = S.lathe("shade", outer + [(0.03, 0.2)] + [(0, 0.2)], 64, K, coll, smooth_angle=50)
    shade_in = S.lathe("shade_in", [(0, 0.176)] + list(reversed(inner)), 64, M['white_paint'], coll, smooth_angle=50)
    rim = S.lathe("rim", [(0.208, 0.0), (0.21, 0.0), (0.21, 0.002), (0.208, 0.0)], 64, K, coll)
    cord = C.cylinder("cord", 0.003, drop, (0, 0, 0.2), 8, 0.0, 1, M['plastic_k'], coll)
    can = C.cylinder("canopy", 0.06, 0.025, (0, 0, 0.2 + drop), 32, 0.004, 2, K, coll)
    sock = C.cylinder("socket", 0.02, 0.05, (0, 0, 0.13), 16, 0.002, 2, M['brass'], coll)
    bulb = S.lathe("bulb", [(0, 0.03), (0.03, 0.04), (0.045, 0.07), (0.03, 0.12), (0.012, 0.132), (0, 0.133)],
                   24, M['bulb'], coll)
    return finish([shade, shade_in, rim, cord, can, sock, bulb], "SM_PendantLight", coll)


# ================================================================== PLANTS ==
def plant_large(M, coll, seed=3):
    r = random.Random(seed)
    pot = S.lathe("pot", [(0, 0.0), (0.16, 0.0), (0.165, 0.005), (0.20, 0.40), (0.21, 0.42), (0.19, 0.42),
                          (0.18, 0.39), (0.15, 0.03), (0, 0.03)], 64, M['ceramic_k'], coll, smooth_angle=35)
    soil = S.lathe("soil", [(0, 0.385), (0.18, 0.385), (0.182, 0.37)], 48, M['soil'], coll)
    # trunk
    pts = []
    for i in range(12):
        t = i / 11
        pts.append((0.03 * math.sin(t * 2.2), 0.02 * math.sin(t * 3.1 + 1), 0.37 + 1.25 * t))
    trunk = S.tube("trunk", pts, 0.02, 12, M['stem'], coll, radii=[0.024 - 0.012 * i / 11 for i in range(12)])
    bm = bmesh.new()
    uvl = bm.loops.layers.uv.new("UVMap")
    stems = []
    n = 40
    for i in range(n):
        t = 0.25 + 0.75 * (i / (n - 1)) ** 0.8
        p = Vector(pts[int(t * 11)])
        ang = i * 2.39996 + r.uniform(-0.2, 0.2)
        out = Vector((math.cos(ang), math.sin(ang), 0))
        up = 0.25 + 0.6 * t + r.uniform(-0.1, 0.1)
        d = (out + Vector((0, 0, up))).normalized()
        pet = p + out * 0.05 + Vector((0, 0, 0.02))
        stems.append(S.tube("pet", [p + out * 0.01, pet], 0.004, 6, M['stem'], coll))
        L = r.uniform(0.26, 0.38) * (0.85 + 0.25 * t)
        S.leaf_bm(bm, uvl, L, L * 0.62, pet, d, fold=0.35, bend=0.25 + r.uniform(0, 0.15), nu=6, nv=12,
                  twist=r.uniform(-0.4, 0.4))
    leaves = C.mesh_obj("leaves", bm, coll)
    leaves.data.materials.append(M['leaf'])
    C.add_solidify(leaves, 0.0012, 0)
    C.smooth(leaves)
    return finish([pot, soil, trunk, leaves] + stems, "SM_Plant_FiddleLeaf", coll)


def plant_small(M, coll, seed=5):
    r = random.Random(seed)
    pot = S.lathe("pot", [(0, 0.0), (0.13, 0.0), (0.135, 0.004), (0.16, 0.28), (0.165, 0.30), (0.15, 0.30),
                          (0.14, 0.28), (0.12, 0.025), (0, 0.025)], 64, M['ceramic_t'], coll, smooth_angle=35)
    soil = S.lathe("soil", [(0, 0.27), (0.142, 0.27), (0.144, 0.26)], 48, M['soil'], coll)
    bm = bmesh.new()
    uvl = bm.loops.layers.uv.new("UVMap")
    for i in range(14):
        ang = i * 2.39996
        rad = r.uniform(0.0, 0.08)
        base = Vector((rad * math.cos(ang), rad * math.sin(ang), 0.265))
        out = Vector((math.cos(ang), math.sin(ang), 0))
        d = (Vector((0, 0, 1)) + out * r.uniform(0.05, 0.3)).normalized()
        L = r.uniform(0.45, 0.85)
        S.leaf_bm(bm, uvl, L, r.uniform(0.05, 0.075), base, d, up=out.cross(Vector((0, 0, 1))) + Vector((0, 0, 0.001)),
                  fold=0.5, bend=0.03, nu=4, nv=10, shape='sword', twist=r.uniform(-1.0, 1.0))
    leaves = C.mesh_obj("leaves", bm, coll)
    leaves.data.materials.append(M['leaf2'])
    C.add_solidify(leaves, 0.002, 0)
    C.smooth(leaves)
    return finish([pot, soil, leaves], "SM_Plant_Snake", coll)


# ==================================================================== RUGS ==
def rug(M, coll, name, Wd, Dp, mat):
    ob = S.sym_prism(name, S.roundrect_outline(Wd, Dp, 0.03, 4), 0.0, 0.012, mat, coll)
    C.add_bevel(ob, 0.005, 3, angle=50)
    return finish([ob], name, coll)


# ===================================================================== ART ==
def framed_art(M, coll, name, w, h, art, frame_mat):
    fw, fd = 0.025, 0.03
    parts = [
        C.box("ft", (w, fd, fw), (0, 0, h - fw / 2), 0.002, 2, frame_mat, coll),
        C.box("fb", (w, fd, fw), (0, 0, fw / 2), 0.002, 2, frame_mat, coll),
        C.box("fl", (fw, fd, h - 2 * fw), (-w / 2 + fw / 2, 0, h / 2), 0.002, 2, frame_mat, coll),
        C.box("fr", (fw, fd, h - 2 * fw), (w / 2 - fw / 2, 0, h / 2), 0.002, 2, frame_mat, coll),
        C.box("mat", (w - 2 * fw, 0.004, h - 2 * fw), (0, 0.004, h / 2), 0, 1, M['paper'], coll),
        C.box("back", (w - 2 * fw, 0.004, h - 2 * fw), (0, 0.0125, h / 2), 0, 1, M['paper'], coll),
    ]
    m = 0.06
    pw, ph = w - 2 * fw - 2 * m, h - 2 * fw - 2 * m
    pr = C.box("print", (pw, 0.002, ph), (0, 0.001, h / 2), 0, 1, art, coll)
    C.apply_transform(pr)
    me = pr.data
    uvl = me.uv_layers.new(name="UVMap")
    for poly in me.polygons:
        for li in poly.loop_indices:
            co = me.vertices[me.loops[li].vertex_index].co
            uvl.data[li].uv = ((co.x + pw / 2) / pw, (co.z - (h / 2 - ph / 2)) / ph)
    for o in parts:
        apply_and_uv_dummy(o)
    parts.append(pr)
    return finish(parts, name, coll)


def apply_and_uv_dummy(o):
    """Give parts a placeholder UVMap so joined meshes keep one consistent layer."""
    C.apply_mods(o)
    if "UVMap" not in o.data.uv_layers:
        o.data.uv_layers.new(name="UVMap")


# ================================================================ TV / MEDIA =
def tv_unit(M, coll):
    Wd, Dp, Hb, legh = 2.0, 0.42, 0.40, 0.08
    W_ = M['walnut']
    parts = [C.box("body", (Wd, Dp - 0.015, Hb), (0, 0.0075, legh + Hb / 2), 0.004, 3, W_, coll),
             C.box("top", (Wd + 0.01, Dp + 0.005, 0.025), (0, 0.0, legh + Hb + 0.0125), 0.004, 3, W_, coll)]
    # fluted slat fronts
    n = 60
    pitch = (Wd - 0.04) / n
    for i in range(n):
        x = -Wd / 2 + 0.02 + pitch * (i + 0.5)
        parts.append(C.cylinder("slat", pitch * 0.5, Hb - 0.03, (x, -Dp / 2 + 0.0075, legh + 0.015), 10, 0.0, 1,
                                M['walnut_z'], coll))
    for sx in (-1, 1):
        for sy in (-1, 1):
            parts.append(C.box("leg", (0.03, 0.03, legh), (sx * (Wd / 2 - 0.08), sy * (Dp / 2 - 0.06), legh / 2),
                               0.002, 2, M['black_steel'], coll))
    return finish(parts, "SM_TVUnit_Walnut", coll)


def tv(M, coll):
    w, h, z0 = 1.45, 0.835, 0.075
    parts = [C.box("panel", (w, 0.025, h), (0, 0, z0 + h / 2), 0.003, 2, M['plastic_k'], coll),
             C.box("screen", (w - 0.012, 0.002, h - 0.012), (0, -0.0135, z0 + h / 2), 0, 1, M['screen'], coll),
             C.box("hump", (w * 0.7, 0.03, h * 0.5), (0, 0.027, z0 + h * 0.35), 0.01, 3, M['plastic_k'], coll),
             C.box("neck", (0.06, 0.03, z0 + 0.1), (0, 0.035, (z0 + 0.1) / 2), 0.004, 2, M['black_metal'], coll),
             C.box("foot", (0.42, 0.22, 0.012), (0, 0.035, 0.006), 0.003, 2, M['black_metal'], coll)]
    return finish(parts, "SM_TV_65in", coll)


# =============================================================== BOOKSHELF ==
BOOK_COLORS = [(0.45, 0.30, 0.10), (0.20, 0.25, 0.18), (0.06, 0.09, 0.16), (0.36, 0.10, 0.05),
               (0.70, 0.65, 0.55), (0.04, 0.04, 0.04), (0.55, 0.45, 0.32), (0.25, 0.18, 0.15)]


def book_mats(M):
    import materials as MT
    if 'book0' not in M:
        for i, c in enumerate(BOOK_COLORS):
            M[f'book{i}'] = MT.paper_mat(f'M_BookCover_{i}', c)
    return [M[f'book{i}'] for i in range(len(BOOK_COLORS))]


def book(M, coll, t, d, h, loc, mat, rot=(0, 0, 0)):
    """Hardcover: spine + 2 boards + inset page block (upright, spine facing -Y)."""
    bt = 0.0025
    parts = [C.box("bl", (bt, d, h), (-t / 2 + bt / 2, 0, h / 2), 0.0008, 1, mat, coll),
             C.box("br", (bt, d, h), (t / 2 - bt / 2, 0, h / 2), 0.0008, 1, mat, coll),
             C.box("sp", (t, bt, h), (0, -d / 2 + bt / 2, h / 2), 0.0012, 2, mat, coll),
             C.box("pg", (t - 2 * bt, d - bt - 0.003, h - 0.006), (0, bt / 2 - 0.0015, h / 2), 0.0005, 1, M['paper'], coll)]
    for p in parts:
        C.apply_mods(p)
        p.location = Matrix.Translation(loc) @ Euler(rot).to_matrix().to_4x4() @ p.location
        p.rotation_euler = rot
    return parts


def bookshelf(M, coll, seed=11):
    r = random.Random(seed)
    Wd, Dp, Ht = 1.2, 0.34, 2.0
    K = M['black_steel']
    bms = book_mats(M)
    parts = []
    for sx in (-1, 1):
        for sy in (-1, 1):
            parts.append(C.box("up", (0.02, 0.02, Ht), (sx * (Wd / 2 - 0.01), sy * (Dp / 2 - 0.01), Ht / 2), 0.002, 2, K, coll))
    levels = [0.04, 0.44, 0.84, 1.24, 1.64, 1.975]
    for z in levels:
        parts.append(C.box("shelf", (Wd - 0.04, Dp, 0.025), (0, 0, z), 0.003, 3, M['oak'], coll))
        for sy in (-1, 1):
            parts.append(C.box("rail", (Wd - 0.04, 0.012, 0.02), (0, sy * (Dp / 2 - 0.006), z - 0.0225), 0.0015, 2, K, coll))
    # back X brace
    for (a, b) in (((-0.58, 0.16, 0.04), (0.58, 0.16, 1.96)), ((0.58, 0.16, 0.04), (-0.58, 0.16, 1.96))):
        parts.append(S.tube("brace", [a, b], 0.004, 8, K, coll))
    # books
    for li, z in enumerate(levels[:-1]):
        zb = z + 0.0125
        x = -Wd / 2 + 0.03
        xend = Wd / 2 - 0.03
        gap_at = r.uniform(-0.3, 0.3)
        while x < xend - 0.05:
            if abs(x - gap_at) < 0.12 and li % 2 == 0:
                x += 0.26            # leave room for decor
                continue
            if r.random() < 0.12:
                # horizontal stack
                n = r.randint(2, 4)
                zz = zb
                w = r.uniform(0.2, 0.26)
                if x + w > xend:
                    break
                for k in range(n):
                    t = r.uniform(0.025, 0.04)
                    d = r.uniform(0.16, 0.2)
                    parts += book(M, coll, t, d, w, Vector((x + w / 2, -0.03, zz + t / 2)), r.choice(bms),
                                  rot=(0, math.pi / 2, 0))
                    # rotated around Y -> lies flat; book local z spans 0..w, centered after rotation
                    for p in parts[-4:]:
                        p.location.x -= w / 2
                        p.location.z -= t / 2 - 0.0
                    zz += t + 0.0005
                x += w + 0.01
                continue
            t = r.uniform(0.018, 0.05)
            h = r.uniform(0.2, 0.31)
            d = r.uniform(0.15, 0.22)
            if x + t > xend:
                break
            parts += book(M, coll, t, d, h, Vector((x + t / 2, -Dp / 2 + d / 2 + 0.02, zb)), r.choice(bms))
            x += t + 0.0008
            if r.random() < 0.08:
                x += 0.03
    return finish(parts, "SM_Bookshelf", coll)


def book_stack(M, coll, seed=2):
    r = random.Random(seed)
    bms = book_mats(M)
    parts = []
    z = 0.0
    for k in range(3):
        w = 0.3 - 0.04 * k
        t = r.uniform(0.025, 0.035)
        d = 0.22 - 0.02 * k
        ps = book(M, coll, t, d, w, Vector((0, 0, 0)), bms[(k * 3 + 1) % len(bms)], rot=(0, math.pi / 2, 0))
        rz = r.uniform(-0.15, 0.15)
        for p in ps:
            p.location.x -= w / 2
            p.location.z += z
            p.location = Matrix.Rotation(rz, 4, 'Z') @ p.location
            p.rotation_euler = (0, math.pi / 2, rz)
        parts += ps
        z += t + 0.0004
    return finish(parts, "SM_BookStack", coll)


# ================================================================ CURTAIN ===
def curtain(M, coll, width=0.95, top=3.16, seed=1):
    import mathutils
    nx, nz = 96, 64
    bm = bmesh.new()
    uvl = bm.loops.layers.uv.new("UVMap")
    grid = []
    rr = random.Random(seed)
    ph = rr.uniform(0, 6)
    for k in range(nz + 1):
        v = k / nz
        z = 0.012 + (top - 0.012) * v
        row = []
        for i in range(nx + 1):
            u = i / nx
            x = (u - 0.5) * width
            amp = 0.045 * (1.0 + 0.25 * (1 - v)) * (0.85 + 0.3 * mathutils.noise.noise(Vector((u * 3, ph, 0))))
            y = amp * math.sin(2 * math.pi * x / 0.155 + 0.3 * math.sin(v * 3 + ph))
            y += 0.004 * mathutils.noise.noise(Vector((x * 20, z * 6, ph)))
            if v < 0.04:                        # hem
                y *= 1.0 + 0.2 * (0.04 - v) / 0.04
            row.append(bm.verts.new((x, y, z)))
        grid.append(row)
    for k in range(nz):
        for i in range(nx):
            f = bm.faces.new((grid[k][i], grid[k][i + 1], grid[k + 1][i + 1], grid[k + 1][i]))
            for l, (a, b) in zip(f.loops, ((i, k), (i + 1, k), (i + 1, k + 1), (i, k + 1))):
                l[uvl].uv = (a / nx, b / nz)
    cl = C.mesh_obj("cloth", bm, coll)
    C.add_solidify(cl, 0.003, 0)
    C.smooth(cl)
    cl.data.materials.append(M['curtain'])
    track = C.box("track", (width + 0.08, 0.03, 0.025), (0, 0, top + 0.0275), 0.003, 2, M['black_steel'], coll)
    C.apply_mods(cl)
    apply_and_uv_dummy(track)
    return finish([cl, track], "SM_Curtain", coll)


# ================================================================== DECOR ===
def vase_tall(M, coll):
    prof = [(0, 0), (0.05, 0), (0.055, 0.004), (0.075, 0.08), (0.08, 0.15), (0.06, 0.25), (0.035, 0.31),
            (0.038, 0.33), (0.034, 0.332), (0.03, 0.31), (0.052, 0.25), (0.072, 0.15), (0.067, 0.08), (0.045, 0.01),
            (0, 0.01)]
    return finish([S.lathe("vase", prof, 48, M['ceramic_w'], coll, smooth_angle=40)], "SM_Vase_Tall", coll)


def vase_round(M, coll):
    prof = [(0, 0), (0.05, 0), (0.09, 0.05), (0.1, 0.1), (0.08, 0.16), (0.04, 0.19), (0.042, 0.2),
            (0.036, 0.2), (0.034, 0.19), (0.072, 0.16), (0.092, 0.1), (0.082, 0.05), (0.045, 0.008), (0, 0.008)]
    return finish([S.lathe("vase", prof, 48, M['ceramic_t'], coll, smooth_angle=40)], "SM_Vase_Round", coll)


def bowl(M, coll):
    prof = [(0, 0), (0.06, 0), (0.12, 0.03), (0.15, 0.07), (0.152, 0.075), (0.145, 0.075), (0.115, 0.035),
            (0.055, 0.008), (0, 0.008)]
    return finish([S.lathe("bowl", prof, 64, M['walnut'], coll, smooth_angle=40)], "SM_Bowl_Walnut", coll)


def candle(M, coll):
    holder = S.lathe("holder", [(0, 0), (0.045, 0), (0.046, 0.004), (0.03, 0.012), (0.024, 0.04), (0.03, 0.05),
                                (0.028, 0.052), (0.02, 0.052), (0.02, 0.045), (0, 0.045)], 48, M['brass'], coll)
    wax = C.cylinder("wax", 0.019, 0.16, (0, 0, 0.045), 32, 0.003, 2, M['wax'], coll)
    wick = C.cylinder("wick", 0.001, 0.01, (0, 0, 0.205), 6, 0, 1, M['plastic_k'], coll)
    return finish([holder, wax, wick], "SM_Candle_Brass", coll)


# =================================================================== BUILD ==
def build_assets(M):
    coll = C.collection("Assets_src")
    A = {}
    A['sofa'] = sofa(M, coll)
    A['pillow_a'] = throw_pillow(M, coll, "SM_ThrowPillow_Velvet", M['cushion_a'], 0.5, seed=31)
    A['pillow_b'] = throw_pillow(M, coll, "SM_ThrowPillow_Boucle", M['cushion_b'], 0.48, seed=32)
    A['pillow_c'] = throw_pillow(M, coll, "SM_ThrowPillow_Linen", M['cushion_c'], 0.45, seed=33)
    A['armchair'] = armchair(M, coll)
    A['blanket'] = blanket(M, coll, A['armchair'])
    A['coffee'] = coffee_table(M, coll)
    A['side'] = side_table(M, coll)
    A['dining'] = dining_table(M, coll)
    A['chair'] = dining_chair(M, coll)
    A['console'] = console(M, coll)
    A['floorlamp'] = floor_lamp(M, coll)
    A['pendant'] = pendant(M, coll)
    A['plant_l'] = plant_large(M, coll)
    A['plant_s'] = plant_small(M, coll)
    A['rug_l'] = rug(M, coll, "SM_Rug_Living", 2.9, 2.1, M['rug_living'])
    A['rug_d'] = rug(M, coll, "SM_Rug_Dining", 2.6, 2.3, M['rug_dining'])
    import materials as MT
    pal1 = [(0.75, 0.68, 0.56), (0.42, 0.16, 0.07), (0.12, 0.13, 0.12), (0.55, 0.47, 0.33)]
    pal2 = [(0.70, 0.63, 0.50), (0.25, 0.30, 0.25), (0.48, 0.30, 0.18), (0.82, 0.78, 0.70)]
    A['art_a'] = framed_art(M, coll, "SM_FramedArt_A", 1.2, 0.85, MT.art_mat('M_Art_A', pal1, 0.3, 'blocks'), M['black_steel'])
    A['art_b'] = framed_art(M, coll, "SM_FramedArt_B", 0.6, 0.8, MT.art_mat('M_Art_B', pal2, 1.7, 'arches'), M['oak'])
    A['art_c'] = framed_art(M, coll, "SM_FramedArt_C", 0.6, 0.8, MT.art_mat('M_Art_C', pal1, 4.1, 'arches'), M['oak'])
    A['tvunit'] = tv_unit(M, coll)
    A['tv'] = tv(M, coll)
    A['bookshelf'] = bookshelf(M, coll)
    A['curtain'] = curtain(M, coll)
    A['vase_t'] = vase_tall(M, coll)
    A['vase_r'] = vase_round(M, coll)
    A['bowl'] = bowl(M, coll)
    A['candle'] = candle(M, coll)
    A['books'] = book_stack(M, coll)
    return A


def build(M):
    import place
    A = build_assets(M)
    place.place_all(M, A)
    return A
