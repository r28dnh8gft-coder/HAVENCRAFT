"""Stage 3 — wheels, tyres, brakes and suspension.

Run: blender --background --python scripts/05_wheels.py [-- --no-render]

One wheel assembly is modelled in a local frame (axle = +X, outboard = +X),
then instanced as real copies for FL/FR/RL/RR:
  Steer_FL (empty, steering pivot, front only) -> Wheel_FL (empty, spin pivot)
    -> Rim_FL, Tire_FL (+ tread Array+Curve, lettering), Brake_Disc_FL
  Steer_FL -> Caliper_FL, Pads, Hub_Knuckle_FL
  Suspension_FL (arm, strut, spring) on the body side.
Rim 21": 5 double spokes with closed flat aero inserts, 5 lug bolts, centre
cap with a "V" logo, chamfered lip, barrel and bead seat.
Tyre 265/40 R21: rounded sidewalls, 4 circumferential grooves, transverse
pattern (one pitch + Array + Curve around a circle), raised sidewall text.
"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy
import bmesh
from mathutils import Vector, Matrix

import config as C
import common as U
import meshkit as K

R_TIRE = C.WHEEL_RADIUS
R_RIM = C.RIM_DIAMETER / 2
TW = C.TIRE_WIDTH
SEG = 72


# ------------------------------------------------------------------ helpers
def lathe(name, col, profile, segs=SEG, mat=None, closed_profile=False, smooth=True):
    """Revolve a (r, x) profile around the X axis. Quads only."""
    bm = bmesh.new()
    rings = []
    for k in range(segs):
        a = 2 * math.pi * k / segs
        ca, sa = math.cos(a), math.sin(a)
        rings.append([bm.verts.new((x, r * ca, r * sa)) for (r, x) in profile])
    n = len(profile)
    for k in range(segs):
        a, b = rings[k], rings[(k + 1) % segs]
        for i in range(n if closed_profile else n - 1):
            j = (i + 1) % n
            bm.faces.new((a[i], a[j], b[j], b[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    ob = U.mesh_object(name, col, bm=bm)
    bm.free()
    if mat:
        ob.data.materials.append(mat)
    for p in ob.data.polygons:
        p.use_smooth = smooth
    return ob


def polar(r, a, x):
    return Vector((x, r * math.cos(a), r * math.sin(a)))


def materials():
    M = {}
    M["rim"] = U.simple_material("Aluminum_Brushed", (0.62, 0.63, 0.65), 1.0, 0.28)
    M["rim_dark"] = U.simple_material("Wheel_Gunmetal", (0.06, 0.065, 0.07), 0.9, 0.3)
    M["insert"] = U.simple_material("Wheel_Aero_Insert", (0.16, 0.165, 0.175), 0.85, 0.22, coat=0.5)
    M["tire"] = U.simple_material("Rubber_Tire", (0.018, 0.018, 0.02), 0.0, 0.85)
    M["disc"] = U.simple_material("Brake_Disc", (0.32, 0.32, 0.33), 1.0, 0.35)
    M["hat"] = U.simple_material("Brake_Disc_Hat", (0.05, 0.05, 0.055), 0.6, 0.5)
    M["caliper"] = U.simple_material("Brake_Caliper", C.CALIPER_COLOR, 0.0, 0.25, coat=1.0)
    M["pad"] = U.simple_material("Brake_Pad", (0.08, 0.08, 0.08), 0.2, 0.8)
    M["steel"] = U.simple_material("Steel_Dark", (0.15, 0.15, 0.16), 1.0, 0.45)
    M["chrome"] = U.simple_material("Chrome", (0.95, 0.95, 0.96), 1.0, 0.04)
    M["hole"] = U.simple_material("Brake_Disc_Hole", (0.0, 0.0, 0.0), 0.0, 0.9)
    M["plastic"] = bpy.data.materials.get("Plastic_Black_Matte") or U.simple_material("Plastic_Black_Matte",
                                                                                         (0.016, 0.016, 0.018), 0, 0.65)
    return M


# ------------------------------------------------------------------ rim
def build_rim(col, M):
    parts = []
    xo = TW / 2 - 0.012          # outboard face plane of the rim lip
    xi = -TW / 2 + 0.012         # inboard flange
    # barrel profile (r, x) from outboard lip (with chamfer) to inboard flange
    prof = [
        (R_RIM - 0.020, xo - 0.004),          # lip inner edge
        (R_RIM + 0.006, xo),                  # chamfer start
        (R_RIM + 0.016, xo - 0.006),          # chamfered lip
        (R_RIM + 0.016, xo - 0.014),
        (R_RIM, xo - 0.020),                  # outer bead seat (tyre shelf)
        (R_RIM - 0.004, xo - 0.040),
        (R_RIM - 0.035, xo - 0.060),          # drop centre
        (R_RIM - 0.035, xi + 0.060),
        (R_RIM - 0.004, xi + 0.040),
        (R_RIM, xi + 0.020),                  # inner bead seat
        (R_RIM + 0.014, xi + 0.012),
        (R_RIM + 0.014, xi),
        (R_RIM - 0.010, xi + 0.002),          # inner flange back
        (R_RIM - 0.045, xi + 0.050),          # inner barrel surface
        (R_RIM - 0.045, xo - 0.050),
        (R_RIM - 0.020, xo - 0.004),
    ]
    rim = lathe("Rim_Barrel", col, prof, SEG, M["rim"], closed_profile=True)
    parts.append(rim)
    # spokes: 5 doubles, slightly concave face
    def spoke_section(r, a, half_w, depth, xface):
        # 4-point section in the plane perpendicular to the radius
        t = Vector((0, -math.sin(a), math.cos(a)))     # tangential
        c = polar(r, a, xface)
        return [c - t * half_w, c + t * half_w, c + t * half_w * 0.8 + Vector((-depth, 0, 0)),
                c - t * half_w * 0.8 + Vector((-depth, 0, 0))]
    for k in range(C.SPOKE_COUNT):
        base = math.radians(90 + 360 * k / C.SPOKE_COUNT)
        for d in (-1, 1):
            rings = []
            for j in range(9):
                t = j / 8
                r = 0.060 + (R_RIM - 0.018 - 0.060) * t
                a = base + d * math.radians(4.0 + 6.5 * t)       # V-shaped pair
                xface = xo - 0.006 - 0.030 * math.sin(math.pi * 0.5 * t) + 0.024 * t * t   # concave dish
                hw = 0.011 - 0.003 * t
                rings.append(spoke_section(r, a, hw, 0.020, xface))
            sp = K.loft(f"Rim_Spoke_{k}_{'a' if d < 0 else 'b'}", col, rings, mat=M["rim"])
            parts.append(sp)
        # closed flat aero insert between this pair and the next pair
        a0 = base + math.radians(11.5)
        a1 = base + math.radians(72 - 11.5)
        bm = bmesh.new()
        grid = []
        for j in range(5):
            r = 0.105 + (R_RIM - 0.030 - 0.105) * j / 4
            row = []
            for i in range(9):
                a = a0 + (a1 - a0) * i / 8
                xface = xo - 0.030 - 0.010 * (j / 4)
                row.append(bm.verts.new(polar(r, a, xface)))
            grid.append(row)
        for j in range(4):
            for i in range(8):
                bm.faces.new((grid[j][i], grid[j][i + 1], grid[j + 1][i + 1], grid[j + 1][i]))
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        ins = U.mesh_object(f"Rim_Aero_Insert_{k}", col, bm=bm)
        bm.free()
        if sum(p.normal.x for p in ins.data.polygons) < 0:
            for p in ins.data.polygons:
                p.flip()
        ins.data.materials.append(M["insert"])
        so = ins.modifiers.new("Solidify", "SOLIDIFY")
        so.thickness = 0.004
        for p in ins.data.polygons:
            p.use_smooth = True
        parts.append(ins)
    # hub face, lug bolts, centre cap with "V"
    hub = lathe("Rim_Hub", col, [(0.030, xo - 0.016), (0.072, xo - 0.016), (0.080, xo - 0.030),
                                 (0.080, xo - 0.060), (0.030, xo - 0.060)], 40, M["rim"])
    parts.append(hub)
    for k in range(C.LUG_COUNT):
        a = math.radians(90 + 36 + 360 * k / C.LUG_COUNT)
        c = polar(0.058, a, xo - 0.010)
        bolt = K.cylinder(f"Rim_Lug_{k + 1}", col, c, 0.0095, 0.014, "x", 6, M["chrome"])
        parts.append(bolt)
    cap = lathe("Rim_Center_Cap", col, [(0.0, xo - 0.003), (0.020, xo - 0.004), (0.031, xo - 0.009),
                                        (0.033, xo - 0.018)], 40, M["rim_dark"])
    parts.append(cap)
    # "V" logo on the cap (text -> mesh, raised 1 mm)
    cu = bpy.data.curves.new("Wheel_Logo_V", "FONT")
    cu.body = "V"
    cu.align_x = "CENTER"
    cu.align_y = "CENTER"
    cu.size = 0.038
    cu.extrude = 0.0006
    try:
        cu.font = bpy.data.fonts.load("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", check_existing=True)
    except Exception:
        pass
    tmp = bpy.data.objects.new("tmp_logo", cu)
    col.objects.link(tmp)
    me = bpy.data.meshes.new_from_object(tmp.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    bpy.data.objects.remove(tmp)
    bpy.data.curves.remove(cu)
    U.remove_object("Rim_Logo_V")
    logo = bpy.data.objects.new("Rim_Logo_V", me)
    col.objects.link(logo)
    me.transform(Matrix.Rotation(math.radians(90), 4, "Y") @ Matrix.Rotation(math.radians(90), 4, "X")
                 if False else Matrix.Identity(4))
    # text lies in XY facing +Z: rotate so it faces +X (outboard), upright along +Z
    me.transform(Matrix.Rotation(math.radians(90), 4, "Y"))
    me.transform(Matrix.Rotation(math.radians(90), 4, "X"))
    me.transform(Matrix.Translation((xo - 0.0028, 0, 0)))
    me.materials.append(M["chrome"])
    parts.append(logo)
    return parts


# ------------------------------------------------------------------ tyre
def tire_profile():
    """(r, x) outer surface of the carcass, inboard bead -> outboard bead (tread base at R-0.008)."""
    rt = R_TIRE - 0.008        # tread base (blocks add 8 mm)
    hw = TW / 2
    pts = [(R_RIM + 0.004, -hw + 0.016), (R_RIM + 0.012, -hw + 0.008)]
    # inboard sidewall bulge
    for k in range(1, 6):
        t = k / 6
        r = R_RIM + 0.012 + (rt - 0.024 - R_RIM - 0.012) * t
        pts.append((r, -hw - 0.006 * math.sin(math.pi * t)))
    # shoulder
    for k in range(0, 5):
        a = math.radians(180 - 90 * k / 4)
        pts.append((rt - 0.024 + 0.024 * math.sin(math.radians(90 * k / 4)), -hw + 0.024 + 0.024 * math.cos(a)))
    # tread base with 4 circumferential grooves (deeper)
    xs = [-hw + 0.03, -0.085 - 0.007, -0.085 + 0.007, -0.030 - 0.007, -0.030 + 0.007,
          0.030 - 0.007, 0.030 + 0.007, 0.085 - 0.007, 0.085 + 0.007, hw - 0.03]
    for i, x in enumerate(xs):
        pts.append((rt, x))
        if 0 < i < len(xs) - 1:
            pass
    for k in range(0, 5):
        a = math.radians(90 * k / 4)
        pts.append((rt - 0.024 + 0.024 * math.cos(a), hw - 0.024 + 0.024 * math.sin(a)))
    for k in range(1, 6):
        t = 1 - k / 6
        r = R_RIM + 0.012 + (rt - 0.024 - R_RIM - 0.012) * t
        pts.append((r, hw + 0.006 * math.sin(math.pi * t)))
    pts += [(R_RIM + 0.012, hw - 0.008), (R_RIM + 0.004, hw - 0.016)]
    return pts


def build_tire(col, M):
    parts = []
    tire = lathe("Tire_Carcass", col, tire_profile(), 96, M["tire"])
    parts.append(tire)
    # tread: one pitch of 5 ribs (4 grooves), Array around a circle with a Curve modifier
    pitches = 84
    rt = R_TIRE - 0.008
    pitch = 2 * math.pi * rt / pitches
    ribs = [(-0.122, -0.092), (-0.078, -0.037), (-0.023, 0.023), (0.037, 0.078), (0.092, 0.122)]
    bm = bmesh.new()
    depth = 0.008
    for ri, (z0, z1) in enumerate(ribs):
        # performance tread: continuous centre ribs, angled (directional V) shoulder grooves,
        # fine sipes on the intermediate ribs
        gap = {0: 0.0055, 4: 0.0055, 1: 0.0012, 3: 0.0012}.get(ri, 0.0)
        slant = {0: 0.012, 4: 0.012, 1: 0.006, 3: 0.006}.get(ri, 0.0) * (1 if ri < 2 else -1)
        if ri in (0, 4):
            slant = 0.012 if ri == 0 else -0.012
        x0, x1 = gap / 2, pitch - gap / 2
        v = []
        for (xa, zz) in ((x0, z0), (x1, z0), (x1, z1), (x0, z1)):
            sl = slant * (zz - z0) / max(z1 - z0, 1e-6)
            v.append((xa + sl, zz))
        lo = [bm.verts.new((x, 0.0005, z)) for x, z in v]     # curve frame: -Y points outward
        hi = [bm.verts.new((x, -depth, z)) for x, z in v]
        bm.faces.new(hi)
        for i in range(4):
            j = (i + 1) % 4
            bm.faces.new((lo[i], lo[j], hi[j], hi[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    tread = U.mesh_object("Tire_Tread", col, bm=bm)
    bm.free()
    tread.data.materials.append(M["tire"])
    arr = tread.modifiers.new("Array", "ARRAY")
    arr.count = pitches
    arr.use_relative_offset = False
    arr.use_constant_offset = True
    arr.constant_offset_displace = (pitch, 0, 0)
    arr.use_merge_vertices = True          # continuous centre ribs fuse into closed bands
    arr.merge_threshold = 0.0002
    # circle path in the YZ plane... built in local XY then rotated so the tread wraps the X axis
    cu = bpy.data.curves.new("Tire_Tread_Path", "CURVE")
    cu.dimensions = "3D"
    sp = cu.splines.new("POLY")
    n = 192
    sp.points.add(n)
    for k in range(n + 1):
        a = 2 * math.pi * k / n
        sp.points[k].co = (rt * math.cos(a), rt * math.sin(a), 0, 1)
    U.remove_object("Tire_Tread_Path")
    path = bpy.data.objects.new("Tire_Tread_Path", cu)
    col.objects.link(path)
    path.hide_render = True
    cm = tread.modifiers.new("Curve", "CURVE")
    cm.object = path
    cm.deform_axis = "POS_X"
    parts += [tread, path]
    # sidewall lettering (outboard): text on a circular path
    cu2 = bpy.data.curves.new("Tire_Text_Path", "CURVE")
    sp2 = cu2.splines.new("POLY")
    sp2.points.add(n)
    rr = 0.333
    for k in range(n + 1):
        a = math.radians(200) - 2 * math.pi * k / n      # clockwise so the text reads outward
        sp2.points[k].co = (rr * math.cos(a), rr * math.sin(a), 0, 1)
    U.remove_object("Tire_Text_Path")
    tpath = bpy.data.objects.new("Tire_Text_Path", cu2)
    col.objects.link(tpath)
    ft = bpy.data.curves.new("Tire_Text", "FONT")
    ft.body = "VOLTA AERO   265/40 R21"
    ft.size = 0.020
    ft.extrude = 0.0004
    ft.follow_curve = tpath
    ft.space_character = 1.15
    try:
        ft.font = bpy.data.fonts.load("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", check_existing=True)
    except Exception:
        pass
    tob = bpy.data.objects.new("tmp_tiretext", ft)
    col.objects.link(tob)
    dg = bpy.context.evaluated_depsgraph_get()
    dg.update()
    me = bpy.data.meshes.new_from_object(tob.evaluated_get(dg))
    bpy.data.objects.remove(tob)
    bpy.data.curves.remove(ft)
    bpy.data.objects.remove(tpath)
    bpy.data.curves.remove(cu2)
    U.remove_object("Tire_Lettering")
    let = bpy.data.objects.new("Tire_Lettering", me)
    col.objects.link(let)
    me.materials.append(M["tire"])
    return parts, tread, path, let


def finalize_tread(tread, path, let):
    """Rotate curve-wrapped tread and lettering from the XY plane to wrap the X (axle) axis."""
    rot = Matrix.Rotation(math.radians(90), 4, "Y")       # local Z (width) -> X axis
    for ob in (tread, path):
        ob.matrix_world = rot @ ob.matrix_world
    # lettering lies in XY: place it on the outboard sidewall (x = + bulge)
    let.data.transform(Matrix.Rotation(math.radians(90), 4, "Y"))
    let.data.transform(Matrix.Translation((TW / 2 + 0.0055, 0, 0)))


# ------------------------------------------------------------------ brakes / suspension
def build_brakes(col, M):
    spin, fixed = [], []
    ro, ri, th = 0.188, 0.105, 0.032
    xd = -0.030                        # disc plane (behind the spokes)
    # two friction rings with vanes between them
    for side, xs in (("O", xd + th / 2 - 0.004), ("I", xd - th / 2 + 0.004)):
        p = lathe(f"Brake_Disc_Ring_{side}", col, [(ri, xs - 0.004), (ro, xs - 0.004), (ro, xs + 0.004),
                                                     (ri, xs + 0.004)], 72, M["disc"], closed_profile=True)
        spin.append(p)
    bm = bmesh.new()
    for k in range(36):
        a = 2 * math.pi * k / 36
        t = Vector((0, -math.sin(a), math.cos(a)))
        for (r0, r1) in ((ri + 0.004, ro - 0.002),):
            c0, c1 = polar(r0, a, xd), polar(r1, a + 0.08, xd)
            pts = [c0 - t * 0.002 + Vector((-0.008, 0, 0)), c1 - t * 0.002 + Vector((-0.008, 0, 0)),
                   c1 + t * 0.002 + Vector((-0.008, 0, 0)), c0 + t * 0.002 + Vector((-0.008, 0, 0))]
            lo = [bm.verts.new(p) for p in pts]
            hi = [bm.verts.new(p + Vector((0.016, 0, 0))) for p in pts]
            bm.faces.new(lo[::-1])
            bm.faces.new(hi)
            for i in range(4):
                j = (i + 1) % 4
                bm.faces.new((lo[i], lo[j], hi[j], hi[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    vanes = U.mesh_object("Brake_Disc_Vanes", col, bm=bm)
    bm.free()
    vanes.data.materials.append(M["hat"])
    spin.append(vanes)
    # cross-drilled perforation (dark inserts flush with the outer face)
    for k in range(30):
        a = 2 * math.pi * k / 30
        for j, r in enumerate((0.128, 0.150, 0.172)):
            aa = a + j * math.radians(4)
            c = polar(r, aa, xd + th / 2 + 0.0002)
            spin.append(K.cylinder(f"Brake_Disc_Hole_{k}_{j}", col, c, 0.0032, 0.0012, "x", 8, M["hole"]))
    # join the many hole cylinders into one object
    holes = [o for o in spin if o.name.startswith("Brake_Disc_Hole_")]
    keep = [o.name for o in spin if not o.name.startswith("Brake_Disc_Hole_")]
    with bpy.context.temp_override(active_object=holes[0], selected_editable_objects=holes, object=holes[0],
                                   selected_objects=holes):
        bpy.ops.object.join()
    holes[0].name = "Brake_Disc_Holes"
    spin = [bpy.data.objects[n] for n in keep] + [holes[0]]
    hat = lathe("Brake_Disc_Hat", col, [(0.045, -0.002), (0.098, -0.002), (0.104, xd + 0.010), (0.104, xd - 0.010),
                                        (0.045, xd - 0.010)], 48, M["hat"])
    spin.append(hat)
    # caliper (fixed, rear-top position), arched around the disc
    bm = bmesh.new()
    a0, a1 = math.radians(20), math.radians(70)
    rings = []
    for k in range(7):
        a = a0 + (a1 - a0) * k / 6
        rr0, rr1 = ro - 0.045, ro + 0.020
        xo_, xi_ = xd + th / 2 + 0.022, xd - th / 2 - 0.026
        rings.append([polar(rr0, a, xo_), polar(rr1, a, xo_), polar(rr1, a, xi_), polar(rr0, a, xi_)])
    cal = K.loft("Brake_Caliper", col, rings, mat=M["caliper"])
    s = cal.modifiers.new("Subdivision", "SUBSURF")
    s.levels = 1
    s.render_levels = 2
    fixed.append(cal)
    for side, xs in (("O", xd + th / 2 + 0.006), ("I", xd - th / 2 - 0.006)):
        rings = []
        for k in range(5):
            a = math.radians(24) + math.radians(42) * k / 4
            rings.append([polar(ro - 0.040, a, xs - 0.004), polar(ro - 0.004, a, xs - 0.004),
                          polar(ro - 0.004, a, xs + 0.004), polar(ro - 0.040, a, xs + 0.004)])
        fixed.append(K.loft(f"Brake_Pad_{side}", col, rings, mat=M["pad"]))
    # hub carrier / knuckle
    fixed.append(K.cylinder("Hub_Knuckle", col, (xd - 0.06, 0, 0), 0.055, 0.06, "x", 24, M["steel"]))
    return spin, fixed


def build_suspension(col, M, name, wheel_center, sx):
    """Simplified lower arm, strut and coil spring (inside the wheel, visible through the spokes)."""
    wc = Vector(wheel_center)
    parts = []
    xin = wc.x - sx * 0.10
    # lower control arm: from knuckle bottom to the subframe
    a0 = Vector((xin, wc.y, wc.z - 0.12))
    a1 = Vector((wc.x - sx * 0.55, wc.y - 0.15, wc.z - 0.13))
    a2 = Vector((wc.x - sx * 0.55, wc.y + 0.15, wc.z - 0.13))
    for tag, b in (("F", a1), ("R", a2)):
        rings = []
        for k in range(5):
            p = a0.lerp(b, k / 4)
            rings.append(K.circle(p, 0.016, 8, "z", scale=(1.4, 1.0)) if False else
                         [p + Vector((0, -0.014, -0.010)), p + Vector((0, 0.014, -0.010)),
                          p + Vector((0, 0.014, 0.010)), p + Vector((0, -0.014, 0.010))])
        parts.append(K.loft(f"{name}_Arm_{tag}", col, rings, mat=M["steel"]))
    # strut (damper body + rod) and spring
    sb = Vector((xin - sx * 0.02, wc.y + 0.02, wc.z + 0.02))
    st = Vector((xin - sx * 0.10, wc.y + 0.03, wc.z + 0.40))
    rings = [K.circle(sb.lerp(st, t), 0.024 if t < 0.55 else 0.011, 12, "z") for t in (0.0, 0.55, 0.56, 1.0)]
    parts.append(K.loft(f"{name}_Strut", col, rings, mat=M["steel"]))
    curve = bpy.data.curves.new(f"{name}_Spring_Curve", "CURVE")
    curve.dimensions = "3D"
    sp = curve.splines.new("POLY")
    turns, npts = 6, 6 * 24
    sp.points.add(npts)
    for k in range(npts + 1):
        t = k / npts
        p = sb.lerp(st, 0.20 + 0.62 * t)
        a = 2 * math.pi * turns * t
        sp.points[k].co = (p.x + 0.055 * math.cos(a), p.y + 0.055 * math.sin(a), p.z, 1)
    curve.bevel_depth = 0.008
    curve.bevel_resolution = 2
    cob = bpy.data.objects.new("tmp_spring", curve)
    col.objects.link(cob)
    me = bpy.data.meshes.new_from_object(cob.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    bpy.data.objects.remove(cob)
    bpy.data.curves.remove(curve)
    U.remove_object(f"{name}_Spring")
    spring = bpy.data.objects.new(f"{name}_Spring", me)
    col.objects.link(spring)
    me.materials.append(M["caliper"])
    for p in me.polygons:
        p.use_smooth = True
    parts.append(spring)
    return parts


# ------------------------------------------------------------------ assembly
def flatten_contact(ob, axle_z):
    """Contact patch: vertices below ground (world z<0) are flattened onto z=0 (tyre rest pose)."""
    me = ob.data
    mw = ob.matrix_world
    inv = mw.inverted()
    for v in me.vertices:
        w = mw @ v.co
        if w.z < 0.0:
            w.z = 0.0
            v.co = inv @ w


def main():
    U.open_or_new()
    for n in [o.name for o in bpy.data.objects if o.name.endswith("_Blockout") and o.name.startswith("Wheel_")]:
        U.remove_object(n)
    col = U.collection("Wheels")
    U.clear_collection(col)
    M = materials()
    proto = U.collection("Wheel_Proto")
    U.clear_collection(proto)
    rim_parts = build_rim(proto, M)
    tire_parts, tread, path, let = build_tire(proto, M)
    finalize_tread(tread, path, let)
    spin_brk, fixed_brk = build_brakes(proto, M)
    bpy.context.view_layer.update()

    root = bpy.data.objects.get("Car_Root") or U.empty("Car_Root", U.collection("Rig"), (0, 0, 0), "ARROWS", 0.6)
    wheels = {"FL": (C.TRACK_FRONT / 2, C.AXLE_Y_FRONT, 1), "FR": (-C.TRACK_FRONT / 2, C.AXLE_Y_FRONT, -1),
              "RL": (C.TRACK_REAR / 2, C.AXLE_Y_REAR, 1), "RR": (-C.TRACK_REAR / 2, C.AXLE_Y_REAR, -1)}
    tris = 0
    for tag, (x, y, sx) in wheels.items():
        center = Vector((x, y, C.AXLE_Z))
        steer = U.empty(f"Steer_{tag}", col, center, "CIRCLE", 0.45)
        steer.rotation_euler = (0, 0, 0)
        steer.empty_display_size = 0.45
        steer.parent = root
        wheel = U.empty(f"Wheel_{tag}", col, (0, 0, 0), "SPHERE", 0.08, parent=steer)
        # mirror the local frame for the right side (outboard = -X)
        flip = Matrix.Scale(-1, 4, (1, 0, 0)) if sx < 0 else Matrix.Identity(4)
        def inst(src, name, parent):
            me = src.data.copy()
            me.name = name
            me.transform(src.matrix_world)
            if sx < 0:
                if "Lettering" in name or "Logo" in name:
                    me.transform(Matrix.Rotation(math.pi, 4, "Z"))   # keep text readable
                else:
                    me.transform(flip)
                    me.flip_normals()
            ob = bpy.data.objects.new(name, me)
            col.objects.link(ob)
            for m in src.modifiers:
                if m.type == "CURVE":
                    continue
                nm = ob.modifiers.new(m.name, m.type)
                for attr in ("thickness", "levels", "render_levels", "count", "use_relative_offset",
                             "use_constant_offset", "constant_offset_displace", "use_merge_vertices"):
                    if hasattr(m, attr):
                        setattr(nm, attr, getattr(m, attr))
            ob.parent = parent
            return ob
        # apply the curve-wrapped tread as real geometry for each wheel
        dg = bpy.context.evaluated_depsgraph_get()
        tread_me = bpy.data.meshes.new_from_object(tread.evaluated_get(dg))
        tread_me.transform(tread.matrix_world)
        tmp = bpy.data.objects.new("tmp_tread", tread_me)
        proto.objects.link(tmp)
        for src in rim_parts:
            inst(src, src.name.replace("Rim_", f"Rim_{tag}_") if src.name != "Rim_Barrel" else f"Rim_{tag}", wheel)
        tire = inst(bpy.data.objects["Tire_Carcass"], f"Tire_{tag}", wheel)
        tr = inst(tmp, f"Tire_{tag}_Tread", wheel)
        lt = inst(let, f"Tire_{tag}_Lettering", wheel)
        bpy.data.objects.remove(tmp)
        bpy.data.meshes.remove(tread_me)
        for src in spin_brk:
            inst(src, src.name.replace("Brake_", f"Brake_{tag}_"), wheel)
        for src in fixed_brk:
            nm = src.name.replace("Brake_", f"Brake_{tag}_").replace("Hub_Knuckle", f"Hub_Knuckle_{tag}")
            inst(src, nm, steer)
        bpy.context.view_layer.update()
        for ob in (tire, tr):
            flatten_contact(ob, C.AXLE_Z)
        for p in build_suspension(col, M, f"Suspension_{tag}", center, sx):
            p.parent = root
        for ob in col.objects:
            if ob.type == "MESH" and ob.name.endswith(tag) or f"_{tag}_" in ob.name or ob.name.endswith(f"_{tag}"):
                for p in ob.data.polygons if ob.type == "MESH" else []:
                    p.use_smooth = True
    bpy.data.collections.remove(proto)
    for ob in list(bpy.data.objects):
        if ob.users == 0:
            bpy.data.objects.remove(ob)
    dg = bpy.context.evaluated_depsgraph_get()
    for ob in col.objects:
        if ob.type == "MESH":
            ev = ob.evaluated_get(dg)
            me = ev.to_mesh()
            me.calc_loop_triangles()
            tris += len(me.loop_triangles)
            ev.to_mesh_clear()
    print("WHEELS TRIS:", tris)
    U.save()
    if "--no-render" not in sys.argv:
        U.render_previews("stage3")
        U.render_previews("stage3", views=["arch"])
    U.save()


if __name__ == "__main__":
    main()
