"""Decals for the HOVERLA HV10 (all brand names are made up).

  frame   HOVERLA + speed stripes (down tube, both sides, outlined),
          HV10 / 29 · DH and the Hoverla summit height (top tube),
          CARPATHIAN GRAVITY (seat tube), shield badge with a peak and a
          lightning bolt (head tube), HV-LINK (chainstay)
  fork    ZENIT 38 with chevrons, 200 mm (both lowers)
  shock   ВИХОР (reservoir), COIL 250x75 (body)
  rims    HOVERLA · DH30 all the way round, both wheels, both sides
  plate   race number plate on the bars (see race_plate)

Text uses Inter Display (SIL OFL, bundled in ../fonts) turned into a dense
mesh, laid on a plane just off the part and pushed onto it with a
Shrinkwrap (project) modifier, so it follows the curvature like a real
water-slide decal.
"""
import math
import os
import bpy
import bmesh
from mathutils import Vector, Matrix

FONT_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "fonts")
_FONTS = {}


def font(kind):
    """'black' = Inter Display Black Italic, 'bold' = Inter Display Bold."""
    if kind not in _FONTS:
        fn = {"black": "InterDisplay-BlackItalic.otf", "bold": "InterDisplay-Bold.otf"}[kind]
        path = os.path.join(FONT_DIR, fn)
        _FONTS[kind] = bpy.data.fonts.load(path, check_existing=True) if os.path.exists(path) else None
    return _FONTS[kind]


def _densify(bm, cuts=2):
    bmesh.ops.triangulate(bm, faces=bm.faces[:])
    if cuts:
        bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=cuts, use_grid_fill=True)


def text_bm(text, size, kind="black", shear=0.0, spacing=1.0, align='CENTER'):
    cu = bpy.data.curves.new("tmp_text", 'FONT')
    cu.body = text
    f = font(kind)
    if f is not None:
        cu.font = f
    cu.size = size
    cu.shear = shear
    cu.space_character = spacing
    cu.align_x = align
    cu.align_y = 'CENTER'
    cu.resolution_u = 4
    ob = bpy.data.objects.new("tmp_text", cu)
    bpy.context.scene.collection.objects.link(ob)
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
    bpy.data.objects.remove(ob)
    bpy.data.curves.remove(cu)
    bm = bmesh.new()
    bm.from_mesh(me)
    bpy.data.meshes.remove(me)
    return bm


def bounds(bm):
    xs = [v.co.x for v in bm.verts] or [0.0]
    ys = [v.co.y for v in bm.verts] or [0.0]
    return min(xs), max(xs), min(ys), max(ys)


def poly_bm(polys, scale=1.0, offset=(0.0, 0.0)):
    bm = bmesh.new()
    for pts in polys:
        vs = [bm.verts.new((x * scale + offset[0], y * scale + offset[1], 0.0)) for x, y in pts]
        bm.faces.new(vs)
    return bm


def outline_bm(bm_src, width):
    """Fattened copy of a flat mesh: used as an outline/shadow layer."""
    bm = bm_src.copy()
    bmesh.ops.triangulate(bm, faces=bm.faces[:])
    # push every vertex outward along its averaged edge normal (2D)
    moves = {}
    for v in bm.verts:
        n = Vector((0.0, 0.0))
        for e in v.link_edges:
            if not e.is_boundary:
                continue
            o = e.other_vert(v)
            d = (o.co - v.co).to_2d()
            if d.length > 1e-9:
                f = e.link_faces[0]
                c = f.calc_center_median().to_2d() - v.co.to_2d()
                nn = Vector((-d.y, d.x)).normalized()
                if nn.dot(c) > 0:
                    nn = -nn
                n += nn
        if n.length > 1e-9:
            moves[v] = n.normalized() * width
    for v, mv in moves.items():
        v.co.x += mv.x
        v.co.y += mv.y
    return bm


def _frame(center, along, normal, standoff):
    along = Vector(along).normalized()
    normal = Vector(normal).normalized()
    along = (along - normal * along.dot(normal)).normalized()
    up = normal.cross(along)
    m = Matrix((along, up, normal)).transposed().to_4x4()
    m.translation = Vector(center) + normal * standoff
    return m


def place(B, name, bm, mat, center, along, normal, target, coll="Logos", lift=0.0007, cuts=2,
          standoff=0.06, wrap=True):
    m = _frame(center, along, normal, standoff if wrap else lift)
    _densify(bm, cuts if wrap else 0)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    me.materials.append(mat)
    ob = bpy.data.objects.new(name, me)
    ob.matrix_world = m
    B.coll(coll).objects.link(ob)
    if wrap:
        sw = ob.modifiers.new("Wrap", 'SHRINKWRAP')
        sw.target = target
        sw.wrap_method = 'PROJECT'
        sw.use_project_x = False
        sw.use_project_y = False
        sw.use_project_z = True
        sw.use_negative_direction = True
        sw.use_positive_direction = False
        sw.project_limit = standoff * 2.5
        sw.offset = lift
    return ob


def layered(B, name, layers, center, along, normal, target, base_lift=0.0006, **kw):
    """layers: [(bm, material), ...] bottom first; each layer sits a bit higher."""
    out = []
    for i, (bm, mat) in enumerate(layers):
        out.append(place(B, f"{name}_{i}", bm, mat, center, along, normal, target,
                         lift=base_lift + 0.00035 * i, **kw))
    return out


# --------------------------------------------------------------- artwork --
def speed_stripes(x0, h, n=3, gap=0.25, slant=0.45):
    """Slanted bars getting shorter, starting at x0, height h."""
    polys = []
    x = x0
    for k in range(n):
        w = h * (1.6 - 0.45 * k)
        s = h * slant
        y0, y1 = -h * 0.42, h * 0.42
        polys.append([(x, y0), (x + w, y0), (x + w + s, y1), (x + s, y1)])
        x += w + h * gap
    return polys


SHIELD = [(-1.0, 0.95), (1.0, 0.95), (1.0, -0.15), (0.0, -1.15), (-1.0, -0.15)]
SHIELD_IN = [(x * 0.82, y * 0.82 + 0.03) for x, y in SHIELD]
PEAK = [(-0.72, -0.30), (-0.20, 0.52), (0.02, 0.22), (0.25, 0.60), (0.74, -0.30)]
SNOW = [(-0.36, 0.27), (-0.20, 0.52), (-0.06, 0.32), (-0.18, 0.36)]
BOLT = [(0.16, 0.86), (-0.22, 0.02), (0.02, 0.02), (-0.16, -0.82), (0.30, 0.14), (0.06, 0.14), (0.30, 0.86)]
CHEVRON = [(0.0, 0.0), (0.55, 0.5), (0.0, 1.0), (0.3, 1.0), (0.85, 0.5), (0.3, 0.0)]


def badge_layers(M, s):
    return [
        (poly_bm([SHIELD], s), M["paint2"]),
        (poly_bm([SHIELD_IN], s), M["logo_free"]),
        (poly_bm([PEAK], s), M["paint"]),
        (poly_bm([SNOW], s), M["logo_free"]),
        (poly_bm([BOLT], s), M["orange"]),
    ]


def ring_text_bm(text, radius, size, kind="black", start_deg=90.0, spacing=1.08):
    """Letters set clockwise round a circle in the local XY plane, tops outward."""
    bm = bmesh.new()
    ang = math.radians(start_deg)
    for ch in text:
        if ch == " ":
            ang -= size * 0.32 / radius
            continue
        cb = text_bm(ch, size, kind, align='CENTER')
        x0, x1, _, _ = bounds(cb)
        w = (x1 - x0) * spacing + size * 0.05
        ang -= w * 0.5 / radius
        rot = Matrix.Rotation(ang - math.pi / 2, 4, 'Z')
        mv = Matrix.Translation((math.cos(ang) * radius, math.sin(ang) * radius, 0.0))
        cb.transform(mv @ rot)
        me = bpy.data.meshes.new("tmp")
        cb.to_mesh(me)
        cb.free()
        bm.from_mesh(me)
        bpy.data.meshes.remove(me)
        ang -= w * 0.5 / radius
    return bm


# ------------------------------------------------------------- race plate --
def race_plate(B, M, clamp, number="61"):
    """DH number plate zip-tied to the bar: white plate, orange header band
    with the race name, big black number, small summit-height line."""
    out = []
    fwd = Vector((1.0, 0.0, 0.18)).normalized()            # plate faces forward, tilted up a bit
    center = clamp + Vector((0.042, 0.0, -0.062))
    # local frame: X = +Y (left->right seen from the front), Y = up, Z = fwd
    along = Vector((0.0, 1.0, 0.0))
    W, H, R = 0.115, 0.085, 0.022
    pts = []
    for cx, cy, a0 in ((W - R, H - R, 0), (-W + R, H - R, 90), (-W + R, -H + R, 180), (W - R, -H + R, 270)):
        for k in range(7):
            a = math.radians(a0 + 90 * k / 6)
            pts.append((cx + math.cos(a) * R, cy + math.sin(a) * R))
    bm = bmesh.new()
    top = [bm.verts.new((x, y, 0.0)) for x, y in pts]
    bot = [bm.verts.new((x, y, -0.0025)) for x, y in pts]
    bm.faces.new(top)
    bm.faces.new(list(reversed(bot)))
    for i in range(len(pts)):
        bm.faces.new((bot[i], bot[(i + 1) % len(pts)], top[(i + 1) % len(pts)], top[i]))
    m = _frame(center, along, fwd, 0.0)
    me = bpy.data.meshes.new("RacePlate")
    bm.to_mesh(me)
    bm.free()
    me.materials.append(M["plate"])
    plate = bpy.data.objects.new("RacePlate", me)
    plate.matrix_world = m
    B.coll("Cockpit").objects.link(plate)
    bv = plate.modifiers.new("B", 'BEVEL')
    bv.width = 0.0008
    bv.segments = 2
    out.append(plate)

    def flat(name, bm, mat, z):
        me = bpy.data.meshes.new(name)
        bm.to_mesh(me)
        bm.free()
        me.materials.append(mat)
        ob = bpy.data.objects.new(name, me)
        ob.matrix_world = m @ Matrix.Translation((0, 0, z))
        B.coll("Cockpit").objects.link(ob)
        out.append(ob)
    band = poly_bm([[(-W + 0.004, H - 0.026), (W - 0.004, H - 0.026), (W - 0.004, H - 0.010),
                     (W - 0.010, H - 0.004), (-W + 0.010, H - 0.004), (-W + 0.004, H - 0.010)]])
    flat("RacePlate_Band", band, M["orange"], 0.0003)
    t = text_bm("HOVERLA DH CUP", 0.0135, "black", shear=0.0)
    t.transform(Matrix.Translation((0, H - 0.015, 0)))
    flat("RacePlate_Title", t, M["logo_free"], 0.0006)
    n = text_bm(number, 0.125, "black", shear=0.12, spacing=0.95)
    n.transform(Matrix.Translation((-0.004, -0.014, 0)))
    flat("RacePlate_Number", n, M["paint2"], 0.0004)
    b = poly_bm([SHIELD, ], 0.012, offset=(W - 0.022, -H + 0.020))
    flat("RacePlate_Badge", b, M["paint"], 0.0004)
    s = text_bm("2061 м", 0.010, "bold")
    s.transform(Matrix.Translation((-W + 0.032, -H + 0.012, 0)))
    flat("RacePlate_Height", s, M["paint2"], 0.0004)
    # zip ties round the bar
    bm = bmesh.new()
    for sy in (-1, 1):
        c = clamp + Vector((0.0, sy * 0.060, 0.0))
        ring = []
        for k in range(16):
            a = 2 * math.pi * k / 16
            ring.append(c + Vector((math.cos(a) * 0.0185, 0.0, math.sin(a) * 0.0185)))
        ring.append(ring[0])
        B.bm_tube(bm, ring, 0.0016, segs=6, n=1, ovality=2.2, cap=False)
        B.bm_box(bm, c + Vector((0.020, 0.0, -0.010)), (0.006, 0.006, 0.006))
    out.append(B.obj_from_bm("RacePlate_ZipTies", bm, M["paint2"], "Cockpit"))
    return out


# ------------------------------------------------------------------ main --
def add(B, M, parts, clamp=None):
    by = {o.name: o for o in parts}
    frame = by["Frame_Front"]
    swing = by["Swingarm"]
    lowers = by["Fork_Lowers"]
    shock = by["Shock_Body"]
    white = M["logo_free"]
    black = M["paint2"]
    copper = M["paint"]
    orange = M["orange"]
    out = []
    V = Vector

    # ---- down tube: HOVERLA + speed stripes, black outline -------------
    dt = [B.HT_BOT + V((-0.020, 0, 0.022)), B.P(0.83, 0.71), B.P(0.68, 0.51), B.P(0.56, 0.39),
          B.BB + V((0.035, 0, -0.004))]
    path = B.catmull(dt, 10)
    c = path[13]
    axis = (path[16] - path[10]).normalized()
    if axis.x < 0:
        axis = -axis
    for sy in (-1, 1):
        along = axis if sy < 0 else -axis
        side = 'R' if sy < 0 else 'L'
        txt = text_bm("HOVERLA", 0.052, "black", spacing=1.02)
        x0, x1, y0, y1 = bounds(txt)
        shift = Matrix.Translation((-(x1 - x0) * 0.12, 0, 0))
        txt.transform(shift)
        hgt = y1 - y0
        stripes = poly_bm(speed_stripes(x1 - (x1 - x0) * 0.12 + 0.008, hgt * 0.9))
        art = txt.copy()
        me = bpy.data.meshes.new("tmp")
        stripes.to_mesh(me)
        art.from_mesh(me)
        bpy.data.meshes.remove(me)
        out += layered(B, f"Logo_DT_{side}", [(outline_bm(art, 0.0018), black), (txt, white), (stripes, orange)],
                       c, along, V((0, sy, 0)), frame)
        art.free()

    # ---- top tube: HV10 / 29 · DH / summit height ----------------------
    tt = [B.HT_TOP + V((-0.015, 0, -0.012)), B.P(0.73, 0.91), B.P(0.56, 0.82), B.P(0.44, 0.76)]
    tp = B.catmull(tt, 10)
    axis = (tp[20] - tp[14]).normalized()
    if axis.x < 0:
        axis = -axis
    for sy in (-1, 1):
        along = axis if sy < 0 else -axis
        side = 'R' if sy < 0 else 'L'
        hv = text_bm("HV10", 0.030, "black")
        out += layered(B, f"Logo_TT_{side}", [(outline_bm(hv, 0.0012), black), (hv, white)],
                       tp[16], along, V((0, sy, 0)), frame)
        sub = text_bm("29 · DH · 200", 0.011, "bold", spacing=1.1)
        out.append(place(B, f"Logo_TT_Sub_{side}", sub, white, tp[22], along, V((0, sy, 0)), frame))
        alt = text_bm("ГОВЕРЛА 2061 м", 0.0095, "bold", spacing=1.1)
        out.append(place(B, f"Logo_TT_Alt_{side}", alt, orange, tp[9], along, V((0, sy, 0)), frame))

    # ---- seat tube: tagline, reading upward ------------------------------
    st_dir = (B.P(0.375, 0.80) - B.P(0.425, 0.50)).normalized()
    for sy in (-1, 1):
        tag = text_bm("CARPATHIAN GRAVITY", 0.0105, "bold", spacing=1.15)
        out.append(place(B, f"Logo_ST_{'R' if sy < 0 else 'L'}", tag, white, B.P(0.395, 0.74), st_dir,
                         V((0, sy, 0)), frame))

    # ---- head tube badge -------------------------------------------------
    n = B.AX_N
    up = -B.AX_D
    along = up.cross(n)
    hc = (B.HT_TOP + B.HT_BOT) / 2
    out += layered(B, "Logo_HeadBadge", badge_layers(M, 0.026), hc, along, n, frame, cuts=4)

    # ---- chainstay -------------------------------------------------------
    cs_c = B.P(0.235, 0.338, -0.056)
    cs_ax = (B.P(0.30, 0.338) - B.P(0.12, 0.345)).normalized()
    hl = text_bm("HV-LINK", 0.016, "black")
    out += layered(B, "Logo_CS", [(outline_bm(hl, 0.0009), black), (hl, white)], cs_c, cs_ax, V((0, -1, 0)), swing)

    # ---- fork: ZENIT 38 with chevrons, bottom to top ---------------------
    legs_y = 0.079
    for sy in (-1, 1):
        side = 'R' if sy < 0 else 'L'
        z = text_bm("ZENIT", 0.030, "black")
        x0, x1, y0, y1 = bounds(z)
        h = y1 - y0
        chev = poly_bm([CHEVRON, [(x + 0.75, y) for x, y in CHEVRON]], h, offset=(x0 - h * 1.9, -h * 0.5))
        num = text_bm("38", 0.030, "black")
        num.transform(Matrix.Translation((x1 + 0.020, 0, 0)))
        out += layered(B, f"Logo_Fork_{side}", [(z, white), (chev, orange), (num, orange)],
                       B.leg(0.38) + V((0, sy * legs_y, 0)), -B.AX_D, V((0, sy, 0)), lowers)
        tr = text_bm("200 mm  ·  29\"", 0.009, "bold", spacing=1.1)
        out.append(place(B, f"Logo_Fork_Travel_{side}", tr, white, B.leg(0.53) + V((0, sy * legs_y, 0)), -B.AX_D,
                         V((0, sy, 0)), lowers))

    # ---- shock -----------------------------------------------------------
    ax = (B.SU - B.SL).normalized()
    res_c = B.SU - ax * 0.040 + V((0.040, 0, 0.0)) - ax * 0.052
    vk = text_bm("ВИХОР", 0.0150, "black")
    out += layered(B, "Logo_Shock_Res", [(vk, orange)], res_c, -ax, V((0, -1, 0)), shock, base_lift=0.0005)
    body = text_bm("COIL 250x75", 0.0072, "bold")
    out.append(place(B, "Logo_Shock_Body", body, white, B.SU - ax * 0.062, -ax, V((0, -1, 0)), shock, lift=0.0005))

    # ---- rims: HOVERLA · DH30 round both sides ---------------------------
    for wn, center in (("Wheel_Front", B.FA), ("Wheel_Rear", B.RA)):
        rim = by.get(f"{wn}_Rim")
        if rim is None:
            continue
        for sy in (-1, 1):
            bm = bmesh.new()
            for start in (150.0, 330.0):          # two decals, opposite each other
                part = ring_text_bm("HOVERLA  ·  DH30", B.R_BEAD - 0.0055, 0.0105, "black", start_deg=start)
                me = bpy.data.meshes.new("tmp")
                part.to_mesh(me)
                part.free()
                bm.from_mesh(me)
                bpy.data.meshes.remove(me)
            along = V((1, 0, 0)) if sy < 0 else V((-1, 0, 0))
            out.append(place(B, f"Logo_Rim_{wn}_{'R' if sy < 0 else 'L'}", bm, white, center, along,
                             V((0, sy, 0)), rim, standoff=0.05, lift=0.0004, cuts=1))
    # ---- race plate (the cherry on top) -----------------------------------
    if clamp is not None:
        out += race_plate(B, M, clamp)
    return out
