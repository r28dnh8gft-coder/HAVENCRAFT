"""Procedural downhill full-suspension bike, modeled after the layout of a
Santa Cruz V10 (29", VPP twin-link, vertical coil shock in the front
triangle, dual-crown fork).  No real-brand logos: decals use made-up names.

Usage:
    python build_bike.py [--render] [--samples N] [--pct P]   (bpy module)
    blender -b -P build_bike.py -- [--render]

Outputs (../out):  dh_bike.blend, dh_bike.glb, render_*.png
Units: meters.  X = forward, Z = up, Y = lateral (drive side is -Y).
"""
import sys
import os
import math
import time
import bpy
import bmesh
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mathutils import Vector, Matrix

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
DO_RENDER = "--render" in argv
SAMPLES = int(argv[argv.index("--samples") + 1]) if "--samples" in argv else 96
PCT = int(argv[argv.index("--pct") + 1]) if "--pct" in argv else 100
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "out")
T0 = time.time()

# ------------------------------------------------------------ geometry ----
# Size L, 29" both ends.  Head angle 63.5 deg, reach 470, stack 640,
# chainstay 447, BB height 354, fork offset 56, 200 mm travel.
R_TIRE = 0.374
R_BEAD = 0.311
HA = math.radians(63.5)
RA = Vector((0.0, 0.0, R_TIRE))                       # rear axle
BB = Vector((0.447, 0.0, 0.354))                       # bottom bracket
HT_TOP = Vector((BB.x + 0.470, 0.0, BB.z + 0.640))
AX_D = Vector((math.cos(HA), 0.0, -math.sin(HA)))     # steering axis, pointing down
AX_N = Vector((math.sin(HA), 0.0, math.cos(HA)))      # perpendicular, forward
HT_LEN = 0.115
HT_BOT = HT_TOP + AX_D * HT_LEN
OFFSET = 0.056
_t = (HT_BOT.z + OFFSET * AX_N.z - R_TIRE) / -AX_D.z
FA = HT_BOT + AX_D * _t + AX_N * OFFSET                # front axle


def leg(t):
    """Point on the fork-leg line (steering axis shifted by the offset)."""
    return HT_BOT + AX_D * t + AX_N * OFFSET


# VPP pivots (side view, y = 0)
LF = Vector((0.475, 0.0, 0.418))   # lower link  - frame
LS = Vector((0.392, 0.0, 0.352))   # lower link  - swingarm
SL = Vector((0.528, 0.0, 0.452))   # lower link  - shock eye
UF = Vector((0.402, 0.0, 0.655))   # upper link  - frame
US = Vector((0.318, 0.0, 0.620))   # upper link  - swingarm
SU = Vector((0.505, 0.0, 0.700))   # shock top eye (frame)


def P(x, z, y=0.0):
    return Vector((x, y, z))


# ------------------------------------------------------------- helpers ----
def clear():
    bpy.ops.wm.read_factory_settings(use_empty=True)


COLLS = {}


def coll(name):
    if name not in COLLS:
        c = bpy.data.collections.new(name)
        bpy.context.scene.collection.children.link(c)
        COLLS[name] = c
    return COLLS[name]


def obj_from_bm(name, bm, mat, cname, smooth=True, auto=40):
    me = bpy.data.meshes.new(name)
    bm.normal_update()
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = smooth
    if isinstance(mat, (list, tuple)):
        for m in mat:
            me.materials.append(m)
    else:
        me.materials.append(mat)
    ob = bpy.data.objects.new(name, me)
    coll(cname).objects.link(ob)
    if smooth and auto:
        try:
            me.set_sharp_from_angle(angle=math.radians(auto))
        except Exception:
            pass
    return ob


def frame_matrix(p0, p1):
    """Matrix whose local Z goes from p0 to p1, origin at p0."""
    d = (p1 - p0)
    z = d.normalized()
    ref = Vector((0, 1, 0)) if abs(z.y) < 0.9 else Vector((1, 0, 0))
    x = ref.cross(z).normalized()
    y = z.cross(x)
    m = Matrix((x, y, z)).transposed().to_4x4()
    m.translation = p0
    return m, d.length


def bm_cyl(bm, p0, p1, r, r2=None, segs=16, cap=True):
    m, L = frame_matrix(Vector(p0), Vector(p1))
    m = m @ Matrix.Translation((0, 0, L / 2))
    bmesh.ops.create_cone(bm, cap_ends=cap, cap_tris=False, segments=segs,
                          radius1=r, radius2=r if r2 is None else r2,
                          depth=L, matrix=m)


def bm_box(bm, center, size, rot=None):
    m = Matrix.Translation(center)
    if rot is not None:
        m = m @ rot.to_4x4()
    m = m @ Matrix.Diagonal((size[0], size[1], size[2], 1.0))
    bmesh.ops.create_cube(bm, size=1.0, matrix=m)


def bm_sphere(bm, c, r, segs=16):
    bmesh.ops.create_uvsphere(bm, u_segments=segs, v_segments=segs // 2,
                              radius=r, matrix=Matrix.Translation(c))


def catmull(pts, n=10):
    pts = [Vector(p) for p in pts]
    if len(pts) < 3:
        return [pts[0].lerp(pts[-1], i / n) for i in range(n + 1)]
    ext = [pts[0] * 2 - pts[1]] + pts + [pts[-1] * 2 - pts[-2]]
    out = []
    for i in range(1, len(ext) - 2):
        p0, p1, p2, p3 = ext[i - 1], ext[i], ext[i + 1], ext[i + 2]
        for k in range(n):
            t = k / n
            t2, t3 = t * t, t * t * t
            out.append(0.5 * ((2 * p1) + (-p0 + p2) * t +
                              (2 * p0 - 5 * p1 + 4 * p2 - p3) * t2 +
                              (-p0 + 3 * p1 - 3 * p2 + p3) * t3))
    out.append(pts[-1])
    return out


def bm_tube(bm, pts, r, segs=20, n=10, radii=None, ovality=1.0, cap=True):
    """Swept tube along a smooth path.  radii: per-control-point radius;
    ovality scales the section along the path's side-view normal."""
    path = catmull(pts, n)
    if radii is not None:
        rr = catmull([Vector((x, 0, 0)) for x in radii], n)
        rr = [v.x for v in rr]
    else:
        rr = [r] * len(path)
    rings = []
    prev_x = None
    for i, p in enumerate(path):
        if i == 0:
            t = (path[1] - path[0]).normalized()
        elif i == len(path) - 1:
            t = (path[-1] - path[-2]).normalized()
        else:
            t = (path[i + 1] - path[i - 1]).normalized()
        side = Vector((0, 1, 0))
        if abs(t.dot(side)) > 0.95:
            side = Vector((1, 0, 0)) if prev_x is None else prev_x
        nrm = side.cross(t).normalized()    # in side-view plane
        bin_ = t.cross(nrm).normalized()
        prev_x = bin_
        ring = []
        for k in range(segs):
            a = 2 * math.pi * k / segs
            v = p + nrm * (math.cos(a) * rr[i] * ovality) + bin_ * (math.sin(a) * rr[i])
            ring.append(bm.verts.new(v))
        rings.append(ring)
    for a, b in zip(rings[:-1], rings[1:]):
        for k in range(segs):
            bm.faces.new((a[k], a[(k + 1) % segs], b[(k + 1) % segs], b[k]))
    if cap:
        bm.faces.new(list(reversed(rings[0])))
        bm.faces.new(rings[-1])


def bm_spin(bm, profile, steps=64, center=(0, 0, 0), angle=2 * math.pi):
    """Revolve a closed (r, y) profile around the Y axis."""
    vs = [bm.verts.new((r, y, 0.0)) for r, y in profile]
    edges = [bm.edges.new((vs[i], vs[(i + 1) % len(vs)])) for i in range(len(vs))]
    geom = vs + edges
    res = bmesh.ops.spin(bm, geom=geom, cent=center, axis=(0, 1, 0),
                         angle=angle, steps=steps, use_duplicate=False)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
    return res


def bm_gear(bm, teeth, r_root, r_tip, width, y=0.0, r_in=0.0, tooth_frac=0.45):
    """Flat sprocket (teeth around Y axis), extruded in Y."""
    pts = []
    for i in range(teeth):
        a0 = 2 * math.pi * i / teeth
        da = 2 * math.pi / teeth
        for f, rr in ((0.0, r_root), (0.5 - tooth_frac / 2, r_root),
                      (0.5 - tooth_frac / 4, r_tip), (0.5 + tooth_frac / 4, r_tip),
                      (0.5 + tooth_frac / 2, r_root)):
            a = a0 + f * da
            pts.append((math.cos(a) * rr, math.sin(a) * rr))
    top = [bm.verts.new((x, y + width / 2, z)) for x, z in pts]
    bot = [bm.verts.new((x, y - width / 2, z)) for x, z in pts]
    n = len(pts)
    if r_in > 0:
        segs = 48
        ti = [bm.verts.new((math.cos(2 * math.pi * k / segs) * r_in, y + width / 2,
                            math.sin(2 * math.pi * k / segs) * r_in)) for k in range(segs)]
        bi = [bm.verts.new((v.co.x, y - width / 2, v.co.z)) for v in ti]
        for k in range(segs):
            bm.faces.new((ti[k], ti[(k + 1) % segs], bi[(k + 1) % segs], bi[k]))
        # bridge outer/inner with a fan of quads (approximate, by angle)
        for side, ring_o, ring_i in ((1, top, ti), (-1, bot, bi)):
            for k in range(segs):
                k2 = (k + 1) % segs
                j0 = int(round(k * n / segs)) % n
                j1 = int(round((k + 1) * n / segs)) % n
                face = [ring_i[k], ring_i[k2]] + \
                    [ring_o[(j1 - s) % n] for s in range(0, ((j1 - j0) % n) + 1)]
                if side < 0:
                    face = list(reversed(face))
                try:
                    bm.faces.new(face[::-1] if side > 0 else face)
                except ValueError:
                    pass
    else:
        bm.faces.new(top)
        bm.faces.new(list(reversed(bot)))
    for i in range(n):
        bm.faces.new((top[(i + 1) % n], top[i], bot[i], bot[(i + 1) % n]))


def mirror_y(p):
    return Vector((p.x, -p.y, p.z))


# ----------------------------------------------------------- materials ----
def mat(name, color, rough=0.4, metal=0.0, coat=0.0, flake=False, emis=None):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value = (*color, 1.0)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    for key in ("Coat Weight", "Clearcoat"):
        if key in b.inputs:
            b.inputs[key].default_value = coat
            break
    if "Coat Roughness" in b.inputs:
        b.inputs["Coat Roughness"].default_value = 0.04
    if flake:
        noise = nt.nodes.new("ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value = 2500.0
        ramp = nt.nodes.new("ShaderNodeMapRange")
        ramp.inputs["To Min"].default_value = 0.25
        ramp.inputs["To Max"].default_value = 0.55
        nt.links.new(noise.outputs["Fac"], ramp.inputs["Value"])
        nt.links.new(ramp.outputs["Result"], b.inputs["Roughness"])
    m.diffuse_color = (*color, 1.0)
    return m


def materials():
    import matlib
    return matlib.library()


def materials_plain():
    return dict(
        paint=mat("M_Frame_Paint", (0.012, 0.16, 0.13), rough=0.38, metal=0.65, coat=1.0, flake=True),
        paint2=mat("M_Frame_Accent", (0.85, 0.82, 0.74), rough=0.35, coat=1.0),
        carbon=mat("M_Carbon_Raw", (0.012, 0.012, 0.014), rough=0.28, coat=0.6),
        black=mat("M_Black_Anodized", (0.015, 0.015, 0.017), rough=0.35, metal=0.9),
        alu=mat("M_Aluminium", (0.62, 0.63, 0.65), rough=0.25, metal=1.0),
        steel=mat("M_Steel", (0.55, 0.55, 0.56), rough=0.18, metal=1.0),
        gold=mat("M_Gold_Stanchion", (0.72, 0.48, 0.18), rough=0.12, metal=1.0),
        fork=mat("M_Fork_Lowers", (0.02, 0.02, 0.022), rough=0.42, metal=0.2, coat=0.4),
        spring=mat("M_Coil_Spring", (0.85, 0.30, 0.03), rough=0.3, metal=0.4, coat=0.8),
        rubber=mat("M_Tire_Rubber", (0.022, 0.022, 0.022), rough=0.85),
        grip=mat("M_Grip_Rubber", (0.03, 0.03, 0.03), rough=0.9),
        rotor=mat("M_Rotor", (0.6, 0.6, 0.62), rough=0.3, metal=1.0),
        chain=mat("M_Chain", (0.25, 0.25, 0.26), rough=0.35, metal=1.0),
        hose=mat("M_Hose", (0.02, 0.02, 0.02), rough=0.5),
        saddle=mat("M_Saddle", (0.02, 0.02, 0.02), rough=0.6),
        red=mat("M_Anodized_Red", (0.6, 0.02, 0.02), rough=0.3, metal=0.9),
        floor=mat("M_Studio", (0.42, 0.42, 0.43), rough=0.7),
    )


# -------------------------------------------------------------- wheels ----
def wheel(M, name, center, rotor_r, drive=False):
    cn = name
    objs = []
    # tire carcass
    bm = bmesh.new()
    prof = []
    major = R_BEAD + 0.031
    for k in range(28):
        a = 2 * math.pi * k / 28
        prof.append((major + math.cos(a) * 0.031, math.sin(a) * 0.033))
    bm_spin(bm, prof, steps=96)
    # knobs
    N = 56
    for i in range(N):
        a = 2 * math.pi * i / N
        rot = Matrix.Rotation(-a, 3, 'Y')
        rows = [(-0.026, 0.006, 0.010, 0.00), (0.026, 0.006, 0.010, 0.00)]
        if i % 2 == 0:
            rows += [(-0.008, 0.009, 0.007, 0.0), (0.008, 0.009, 0.007, 0.0)]
        else:
            rows += [(0.0, 0.014, 0.006, 0.0), (-0.017, 0.006, 0.008, 0.0), (0.017, 0.006, 0.008, 0.0)]
        for y, w, l, _ in rows:
            rr = major + 0.031 if abs(y) < 0.02 else major + 0.020
            tilt = 0.0 if abs(y) < 0.02 else math.copysign(0.75, y)
            c = rot @ Vector((rr + 0.002, y + (0.008 * math.copysign(1, y) if abs(y) > 0.02 else 0), 0))
            r2 = rot @ Matrix.Rotation(tilt, 3, 'Z')
            bm_box(bm, c, (0.008, w, l), rot=r2)
    ob = obj_from_bm(f"{name}_Tire", bm, M["rubber"], cn)
    objs.append(ob)
    # rim (hookless alu, 30 mm internal)
    bm = bmesh.new()
    prof = [(R_BEAD + 0.002, -0.017), (R_BEAD + 0.004, -0.0155), (R_BEAD - 0.001, -0.0145),
            (R_BEAD - 0.001, 0.0145), (R_BEAD + 0.004, 0.0155), (R_BEAD + 0.002, 0.017),
            (R_BEAD - 0.012, 0.0165), (R_BEAD - 0.024, 0.008), (R_BEAD - 0.026, 0.0),
            (R_BEAD - 0.024, -0.008), (R_BEAD - 0.012, -0.0165)]
    bm_spin(bm, prof, steps=96)
    objs.append(obj_from_bm(f"{name}_Rim", bm, M["black"], cn, auto=30))
    # hub
    bm = bmesh.new()
    hub_w = 0.148 if drive else 0.110
    fl_l = 0.036 if not drive else 0.030
    fl_r = 0.036 if not drive else 0.026
    prof = [(0.006, -hub_w / 2), (0.011, -hub_w / 2), (0.011, -fl_l - 0.006), (0.028, -fl_l - 0.002),
            (0.028, -fl_l + 0.002), (0.016, -fl_l + 0.006), (0.015, 0.0),
            (0.016, fl_r - 0.006), (0.028, fl_r - 0.002), (0.028, fl_r + 0.002),
            (0.011, fl_r + 0.006), (0.011, hub_w / 2), (0.006, hub_w / 2)]
    bm_spin(bm, prof, steps=48)
    bm_cyl(bm, (0, -hub_w / 2 - 0.004, 0), (0, hub_w / 2 + 0.004, 0), 0.006, segs=16)
    objs.append(obj_from_bm(f"{name}_Hub", bm, M["red"], cn, auto=30))
    # spokes: 32, 3-cross
    bm = bmesh.new()
    n_sp = 32
    for i in range(n_sp):
        side = 1 if i % 2 == 0 else -1
        fy = (fl_r if side > 0 else -fl_l)
        a_rim = 2 * math.pi * i / n_sp
        lead = 1 if (i // 2) % 2 == 0 else -1
        a_hub = a_rim + lead * 3 * (2 * math.pi / (n_sp / 2)) * 0.5
        h = Vector((math.cos(a_hub) * 0.026, fy, math.sin(a_hub) * 0.026))
        r = Vector((math.cos(a_rim) * (R_BEAD - 0.024), side * 0.004, math.sin(a_rim) * (R_BEAD - 0.024)))
        bm_cyl(bm, h, r, 0.0009, segs=6, cap=False)
        nip = r + (r - h).normalized() * 0.008
        bm_cyl(bm, r - (r - h).normalized() * 0.004, nip, 0.0018, segs=6)
    objs.append(obj_from_bm(f"{name}_Spokes", bm, M["steel"], cn, auto=0))
    # rotor (left side, +Y)
    bm = bmesh.new()
    ry = 0.050 if drive else 0.052
    prof = [(rotor_r - 0.022, ry - 0.001), (rotor_r, ry - 0.001), (rotor_r, ry + 0.001), (rotor_r - 0.022, ry + 0.001)]
    bm_spin(bm, prof, steps=96)
    prof = [(0.020, ry - 0.0025), (0.032, ry - 0.0025), (0.032, ry + 0.0025), (0.020, ry + 0.0025)]
    bm_spin(bm, prof, steps=32)
    for k in range(6):  # carrier arms
        a = 2 * math.pi * k / 6
        a2 = a + 0.35
        p0 = Vector((math.cos(a) * 0.030, ry, math.sin(a) * 0.030))
        p1 = Vector((math.cos(a2) * (rotor_r - 0.020), ry, math.sin(a2) * (rotor_r - 0.020)))
        bm_cyl(bm, p0, p1, 0.004, segs=6)
    objs.append(obj_from_bm(f"{name}_Rotor", bm, M["rotor"], cn, auto=30))
    if drive:  # 7-speed DH cassette
        bm = bmesh.new()
        teeth = [11, 12, 13, 14, 16, 18, 21]
        for j, t in enumerate(teeth):
            r = t * 0.0127 / (2 * math.pi)
            bm_gear(bm, t, r - 0.0035, r + 0.0015, 0.0022, y=-0.050 + j * 0.0039, r_in=0.0)
        objs.append(obj_from_bm(f"{name}_Cassette", bm, M["steel"], cn, auto=30))
    for o in objs:
        o.location = center
    return objs


# --------------------------------------------------------------- frame ----
def frame(M):
    cn = "Frame"
    bm = bmesh.new()
    # head tube (tapered)
    bm_cyl(bm, HT_TOP - AX_D * 0.008, HT_BOT + AX_D * 0.010, 0.026, r2=0.031, segs=32)
    # down tube: big oval, curved, joins head tube low and BB shell
    dt = [HT_BOT + Vector((-0.020, 0, 0.022)), P(0.83, 0.71), P(0.68, 0.51), P(0.56, 0.39), BB + Vector((0.035, 0, -0.004))]
    bm_tube(bm, dt, 0.032, segs=24, radii=[0.033, 0.033, 0.034, 0.036, 0.034], ovality=1.15)
    # top tube: steep slope to the shock/seat junction
    tt = [HT_TOP + Vector((-0.015, 0, -0.012)), P(0.73, 0.91), P(0.56, 0.82), P(0.44, 0.76)]
    bm_tube(bm, tt, 0.024, segs=24, radii=[0.026, 0.023, 0.024, 0.030], ovality=1.25)
    # seat tube: from BB, behind the shock, up to the seat
    st = [BB + Vector((-0.010, 0, 0.020)), P(0.425, 0.50), P(0.405, 0.66), P(0.375, 0.80), P(0.360, 0.865)]
    bm_tube(bm, st, 0.022, segs=24, radii=[0.030, 0.026, 0.026, 0.020, 0.0175], ovality=1.3)
    # junction gusset top tube / seat tube / shock mount (two side plates)
    for sy in (-1, 1):
        y = sy * 0.020
        g = bmesh.new()
        poly = [P(0.40, 0.80), P(0.47, 0.80), P(0.53, 0.735), P(0.52, 0.68), P(0.47, 0.67), P(0.41, 0.70)]
        vs = [bm.verts.new(p + Vector((0, y - 0.004 * sy, 0))) for p in poly]
        vs2 = [bm.verts.new(p + Vector((0, y + 0.004 * sy, 0))) for p in poly]
        bm.faces.new(vs if sy > 0 else list(reversed(vs)))
        bm.faces.new(list(reversed(vs2)) if sy > 0 else vs2)
        n = len(poly)
        for i in range(n):
            f = (vs[i], vs2[i], vs2[(i + 1) % n], vs[(i + 1) % n])
            bm.faces.new(f if sy > 0 else f[::-1])
        g.free()
    # BB / lower-link shell region: a solid "keel" joining down tube, seat tube
    bm_cyl(bm, BB + Vector((0, -0.0365, 0)), BB + Vector((0, 0.0365, 0)), 0.024, segs=32)
    for sy in (-1, 1):
        k = [P(0.40, 0.375), P(0.47, 0.335), P(0.535, 0.37), P(0.52, 0.43), P(0.46, 0.45), P(0.42, 0.44)]
        y0, y1 = sy * 0.022, sy * 0.032
        vs = [bm.verts.new(p + Vector((0, y0, 0))) for p in k]
        vs2 = [bm.verts.new(p + Vector((0, y1, 0))) for p in k]
        bm.faces.new(vs if sy < 0 else list(reversed(vs)))
        bm.faces.new(list(reversed(vs2)) if sy < 0 else vs2)
        n = len(k)
        for i in range(n):
            f = (vs[i], vs[(i + 1) % n], vs2[(i + 1) % n], vs2[i])
            bm.faces.new(f if sy < 0 else f[::-1])
    # pivot bosses on the frame
    for p, r in ((LF, 0.014), (UF, 0.014), (SU, 0.011)):
        bm_cyl(bm, p + Vector((0, -0.034, 0)), p + Vector((0, 0.034, 0)), r, segs=24)
    # upper-link mount bridge on the seat tube
    bm_box(bm, UF + Vector((0.008, 0, 0.005)), (0.04, 0.05, 0.03))
    # chainstay protector / downtube guard bumps
    for i in range(5):
        p = catmull(dt, 6)[14 + i * 2]
        bm_sphere(bm, p + Vector((-0.02, 0, -0.022)), 0.010, segs=10)
    ob = obj_from_bm("Frame_Front", bm, M["paint"], cn, auto=55)
    sub = ob.modifiers.new("Bevel", 'BEVEL')
    sub.width = 0.0015
    sub.segments = 2
    sub.limit_method = 'ANGLE'
    # seat clamp + accent decals (plain stripes, no logos)
    bm = bmesh.new()
    st_dir = (P(0.360, 0.865) - P(0.375, 0.80)).normalized()
    bm_cyl(bm, P(0.360, 0.865) - st_dir * 0.025, P(0.360, 0.865) + st_dir * 0.004, 0.0205, segs=24)
    bm_box(bm, P(0.345, 0.850, -0.0), (0.012, 0.012, 0.03))
    ob2 = obj_from_bm("Frame_SeatClamp", bm, M["black"], cn)
    bm = bmesh.new()
    # thin accent band around the top tube and the down tube (paint2)
    for pts, r, ov in ((tt, None, 1.25), (dt, None, 1.15)):
        cp = catmull(pts, 10)
        mid = len(cp) // 2
        band = cp[mid - 1: mid + 1]
        rad = 0.0245 if pts is tt else 0.0355
        bm_tube(bm, [band[0], band[0].lerp(band[1], 0.5), band[1]], rad, segs=24, ovality=ov)
    ob3 = obj_from_bm("Frame_AccentBands", bm, M["paint2"], cn)
    return [ob, ob2, ob3]


def swingarm(M):
    cn = "Swingarm"
    bm = bmesh.new()
    drop_y = 0.074
    for sy in (-1, 1):
        y_front = sy * 0.040
        # chainstay: lower pivot -> dropout (drive side drops lower for chain)
        cs = [LS + Vector((-0.004, y_front, -0.004)), P(0.26, 0.335, sy * 0.055),
              P(0.12, 0.345, sy * 0.068), RA + Vector((0.018, sy * drop_y, -0.012))]
        bm_tube(bm, cs, 0.017, segs=20, radii=[0.022, 0.018, 0.015, 0.013], ovality=1.4)
        # seatstay: upper pivot -> dropout
        ss = [US + Vector((0, y_front, 0)), P(0.22, 0.56, sy * 0.058), P(0.10, 0.46, sy * 0.070),
              RA + Vector((0.012, sy * drop_y, 0.014))]
        bm_tube(bm, ss, 0.014, segs=20, radii=[0.019, 0.015, 0.013, 0.012], ovality=1.35)
        # front member: lower pivot -> upper pivot (the carbon "wishbone" leg)
        fm = [LS + Vector((0, y_front, 0.004)), P(0.372, 0.47, y_front), US + Vector((0.004, y_front, -0.004))]
        bm_tube(bm, fm, 0.018, segs=20, radii=[0.022, 0.020, 0.020], ovality=1.5)
        # dropout plate
        dp = RA + Vector((0.008, sy * drop_y, 0))
        bm_box(bm, dp, (0.055, 0.008, 0.045))
        bm_cyl(bm, RA + Vector((0, sy * (drop_y - 0.005), 0)), RA + Vector((0, sy * (drop_y + 0.007), 0)), 0.016, segs=24)
    # bridges between the two sides
    bm_tube(bm, [P(0.355, 0.40, -0.040), P(0.345, 0.43, 0.0), P(0.355, 0.40, 0.040)], 0.014, segs=16, ovality=1.3)
    bm_tube(bm, [P(0.24, 0.57, -0.059), P(0.235, 0.59, 0.0), P(0.24, 0.57, 0.059)], 0.012, segs=16, ovality=1.2)
    # pivot axles
    for p in (LS, US):
        bm_cyl(bm, p + Vector((0, -0.046, 0)), p + Vector((0, 0.046, 0)), 0.012, segs=24)
    ob = obj_from_bm("Swingarm", bm, M["paint"], cn, auto=55)
    # thru-axle + brake mount + chainstay protector
    bm = bmesh.new()
    bm_cyl(bm, RA + Vector((0, -0.090, 0)), RA + Vector((0, 0.086, 0)), 0.006, segs=16)
    bm_cyl(bm, RA + Vector((0, 0.083, 0)), RA + Vector((0, 0.092, 0)), 0.012, segs=6)
    lever = RA + Vector((0, 0.092, 0))
    bm_box(bm, lever + Vector((0.022, 0.004, 0.0)), (0.045, 0.006, 0.008))
    ob2 = obj_from_bm("Swingarm_Axle", bm, M["black"], cn)
    bm = bmesh.new()
    cs_r = [LS + Vector((-0.010, -0.040, 0.012)), P(0.26, 0.355, -0.055), P(0.16, 0.36, -0.065)]
    bm_tube(bm, cs_r, 0.0, segs=16, radii=[0.022, 0.019, 0.016], ovality=1.4)
    ob3 = obj_from_bm("Swingarm_ChainstayGuard", bm, M["grip"], cn)
    return [ob, ob2, ob3]


def links(M):
    cn = "Links"
    out = []
    # upper link: two forged plates + bridge
    bm = bmesh.new()
    for sy in (-1, 1):
        bm_tube(bm, [UF + Vector((0, sy * 0.040, 0)), US + Vector((0, sy * 0.040, 0))], 0.008, segs=20,
                ovality=1.9)
        for p in (UF, US):
            bm_cyl(bm, p + Vector((0, sy * 0.033, 0)), p + Vector((0, sy * 0.049, 0)), 0.016, segs=24)
    mid = (UF + US) / 2 + Vector((0, 0, 0.012))
    bm_cyl(bm, mid + Vector((0, -0.04, 0)), mid + Vector((0, 0.04, 0)), 0.008, segs=16)
    out.append(obj_from_bm("Link_Upper", bm, M["black"], cn, auto=40))
    # lower link: triangle LS - LF - SL (drives the shock)
    bm = bmesh.new()
    for sy in (-1, 1):
        for a, b in ((LS, LF), (LF, SL), (LS, SL)):
            bm_tube(bm, [a + Vector((0, sy * 0.030, 0)), b + Vector((0, sy * 0.030, 0))], 0.006, segs=16, ovality=1.8)
    for p in (LS, LF, SL):
        bm_cyl(bm, p + Vector((0, -0.038, 0)), p + Vector((0, 0.038, 0)), 0.013, segs=24)
    out.append(obj_from_bm("Link_Lower", bm, M["black"], cn, auto=40))
    # pivot bolts (red anodised caps)
    bm = bmesh.new()
    for p, half in ((LF, 0.040), (LS, 0.050), (UF, 0.052), (US, 0.052), (SL, 0.040), (SU, 0.038)):
        for sy in (-1, 1):
            bm_cyl(bm, p + Vector((0, sy * half, 0)), p + Vector((0, sy * (half + 0.004), 0)), 0.0085, segs=6)
    out.append(obj_from_bm("Pivot_Bolts", bm, M["red"], cn, auto=30))
    return out


def shock(M):
    cn = "Shock"
    out = []
    ax = (SU - SL).normalized()
    L = (SU - SL).length
    # body (top) + reservoir
    bm = bmesh.new()
    bm_cyl(bm, SU - ax * 0.012, SU - ax * 0.135, 0.0185, segs=28)
    bm_cyl(bm, SU - ax * 0.135, SU - ax * 0.145, 0.026, segs=28)       # spring collar
    bm_cyl(bm, SU + Vector((0, -0.012, 0)), SU + Vector((0, 0.012, 0)), 0.012, segs=20)
    side = Vector((0.0, 1.0, 0.0))
    res_c = SU - ax * 0.040 + Vector((0.040, 0, 0.0))
    bm_cyl(bm, res_c - ax * 0.010, res_c - ax * 0.095, 0.017, segs=24)
    bm_box(bm, SU - ax * 0.030 + Vector((0.022, 0, 0)), (0.030, 0.020, 0.022))
    out.append(obj_from_bm("Shock_Body", bm, M["black"], cn))
    bm = bmesh.new()
    bm_cyl(bm, res_c - ax * 0.003, res_c - ax * 0.013, 0.012, segs=12)     # compression knob
    bm_cyl(bm, SU - ax * 0.008 + Vector((-0.02, 0, 0)), SU - ax * 0.008 + Vector((-0.032, 0, 0)), 0.006, segs=12)
    out.append(obj_from_bm("Shock_Knobs", bm, M["red"], cn))
    # shaft + lower eye + lower collar
    bm = bmesh.new()
    bm_cyl(bm, SL + ax * 0.010, SL + ax * (L - 0.135), 0.0075, segs=20)
    bm_cyl(bm, SL + ax * 0.012, SL + ax * 0.030, 0.026, segs=28)
    bm_cyl(bm, SL + Vector((0, -0.012, 0)), SL + Vector((0, 0.012, 0)), 0.012, segs=20)
    out.append(obj_from_bm("Shock_Shaft", bm, M["steel"], cn))
    # coil spring (helix swept tube)
    bm = bmesh.new()
    m, _ = frame_matrix(SL + ax * 0.030, SU - ax * 0.135)
    turns, h = 8.5, (L - 0.165)
    pts = []
    n = int(turns * 24)
    for i in range(n + 1):
        t = i / n
        a = 2 * math.pi * turns * t
        pts.append(m @ Vector((math.cos(a) * 0.025, math.sin(a) * 0.025, h * t)))
    path_bm_tube(bm, pts, 0.0048, segs=10)
    out.append(obj_from_bm("Shock_Spring", bm, M["spring"], cn))
    return out


def path_bm_tube(bm, path, r, segs=10):
    """Like bm_tube but for an already dense path (no smoothing)."""
    rings = []
    for i, p in enumerate(path):
        t = (path[min(i + 1, len(path) - 1)] - path[max(i - 1, 0)]).normalized()
        ref = Vector((0, 0, 1)) if abs(t.z) < 0.9 else Vector((1, 0, 0))
        nrm = ref.cross(t).normalized()
        bi = t.cross(nrm)
        rings.append([bm.verts.new(p + nrm * math.cos(2 * math.pi * k / segs) * r +
                                   bi * math.sin(2 * math.pi * k / segs) * r) for k in range(segs)])
    for a, b in zip(rings[:-1], rings[1:]):
        for k in range(segs):
            bm.faces.new((a[k], a[(k + 1) % segs], b[(k + 1) % segs], b[k]))


# ---------------------------------------------------------------- fork ----
def fork(M):
    cn = "Fork"
    out = []
    t_ucrown, t_lcrown, t_low0, t_axle = -0.150, 0.030, 0.215, _t
    legs_y = 0.079
    # stanchions
    bm = bmesh.new()
    for sy in (-1, 1):
        o = Vector((0, sy * legs_y, 0))
        bm_cyl(bm, leg(t_ucrown - 0.012) + o, leg(t_low0 + 0.01) + o, 0.0175, segs=28)
    out.append(obj_from_bm("Fork_Stanchions", bm, M["gold"], cn))
    # crowns + steerer
    bm = bmesh.new()
    for t, th, wy in ((t_ucrown, 0.020, 0.112), (t_lcrown, 0.032, 0.118)):
        c = leg(t) - AX_N * OFFSET * 0.5
        rot = Matrix((AX_N, Vector((0, 1, 0)), -AX_D)).transposed()
        bm_box(bm, c, (0.060, 2 * wy, th), rot=rot)
        for sy in (-1, 1):
            bm_cyl(bm, leg(t - th / 2 - 0.002) + Vector((0, sy * legs_y, 0)),
                   leg(t + th / 2 + 0.002) + Vector((0, sy * legs_y, 0)), 0.026, segs=28)
        bm_cyl(bm, HT_BOT + AX_D * (t - th / 2), HT_BOT + AX_D * (t + th / 2), 0.028, segs=28)
    bm_cyl(bm, HT_BOT + AX_D * 0.02, HT_TOP - AX_D * 0.05, 0.0145, segs=20)
    out.append(obj_from_bm("Fork_Crowns", bm, M["black"], cn, auto=30))
    # lowers + arch + dropouts
    bm = bmesh.new()
    for sy in (-1, 1):
        o = Vector((0, sy * legs_y, 0))
        bm_cyl(bm, leg(t_low0) + o, leg(t_axle + 0.012) + o, 0.0245, r2=0.022, segs=28)
        bm_cyl(bm, leg(t_low0 - 0.008) + o, leg(t_low0 + 0.004) + o, 0.026, segs=28)  # seal head
        bm_box(bm, leg(t_axle) + o + AX_D * 0.004, (0.040, 0.026, 0.040))
    # arch (behind the legs on dual-crown forks? put it in front -> classic DH)
    a0 = leg(t_low0 + 0.065)
    arch = [a0 + Vector((0, -legs_y, 0)) + AX_N * 0.004, a0 + AX_N * 0.034 + AX_D * -0.035,
            a0 + Vector((0, legs_y, 0)) + AX_N * 0.004]
    bm_tube(bm, arch, 0.013, segs=18, ovality=1.4)
    # caliper post mount (left, +Y, behind leg)
    bm_box(bm, leg(t_axle - 0.06) + Vector((0, legs_y + 0.004, 0)) - AX_N * 0.040, (0.05, 0.012, 0.03))
    out.append(obj_from_bm("Fork_Lowers", bm, M["fork"], cn, auto=40))
    bm = bmesh.new()
    bm_cyl(bm, FA + Vector((0, -0.100, 0)), FA + Vector((0, 0.098, 0)), 0.0075, segs=16)
    for sy in (-1, 1):  # top caps
        bm_cyl(bm, leg(t_ucrown - 0.012) + Vector((0, sy * legs_y, 0)),
               leg(t_ucrown - 0.024) + Vector((0, sy * legs_y, 0)), 0.014, segs=16)
    out.append(obj_from_bm("Fork_Axle_Caps", bm, M["red"], cn))
    return out


# ------------------------------------------------------------ cockpit ----
def cockpit(M):
    cn = "Cockpit"
    out = []
    up = -AX_D
    top = leg(-0.150) - AX_N * OFFSET * 0.5 + up * 0.010     # top of upper crown
    clamp = top + up * 0.028 + AX_N * 0.045                    # direct mount 45 mm stem
    # stem
    bm = bmesh.new()
    for sy in (-1, 1):
        bm_box(bm, top.lerp(clamp, 0.5) + Vector((0, sy * 0.022, 0)), (0.07, 0.012, 0.035),
               rot=Matrix((AX_N, Vector((0, 1, 0)), up)).transposed())
    bm_cyl(bm, clamp + Vector((0, -0.032, 0)), clamp + Vector((0, 0.032, 0)), 0.021, segs=28)
    out.append(obj_from_bm("Stem", bm, M["black"], cn, auto=30))
    # handlebar: 800 mm, 25 mm rise, 8 deg back / 5 deg up sweep
    bm = bmesh.new()
    pts = []
    for y in (-0.40, -0.30, -0.20, -0.08, 0.0, 0.08, 0.20, 0.30, 0.40):
        ay = abs(y)
        rise = 0.0 if ay < 0.07 else min(1.0, (ay - 0.07) / 0.08) * 0.025
        back = 0.0 if ay < 0.14 else (ay - 0.14) * math.tan(math.radians(8))
        pts.append(clamp + Vector((-back, y, rise + (0.002 if ay > 0.2 else 0) * 0)))
    bm_tube(bm, pts, 0.011, segs=20, radii=[0.011, 0.011, 0.0127, 0.0159, 0.0175, 0.0159, 0.0127, 0.011, 0.011], n=8)
    out.append(obj_from_bm("Handlebar", bm, M["black"], cn))
    # grips + brake levers
    bm = bmesh.new()
    for sy in (-1, 1):
        a = pts[0] if sy < 0 else pts[-1]
        b = pts[1] if sy < 0 else pts[-2]
        d = (b - a).normalized()
        bm_cyl(bm, a - d * 0.004, a + d * 0.135, 0.0155, segs=20)
    out.append(obj_from_bm("Grips", bm, M["grip"], cn))
    bm = bmesh.new()
    lever_pts = {}
    for sy in (-1, 1):
        base = clamp + Vector((-0.03, sy * 0.235, 0.022))
        bm_cyl(bm, base + Vector((0, -0.012, 0)), base + Vector((0, 0.012, 0)), 0.013, segs=16)
        bm_box(bm, base + Vector((0.012, 0, 0.012)), (0.04, 0.02, 0.018))   # master cylinder
        lever = [base + Vector((0.01, sy * 0.01, 0)), base + Vector((0.03, sy * 0.05, -0.005)),
                 base + Vector((0.028, sy * 0.10, -0.012))]
        bm_tube(bm, lever, 0.0045, segs=10, ovality=1.8)
        lever_pts[sy] = base + Vector((0.025, 0, 0.012))
    out.append(obj_from_bm("Brake_Levers", bm, M["black"], cn))
    # shifter pod (right)
    bm = bmesh.new()
    base = clamp + Vector((-0.04, -0.205, -0.012))
    bm_box(bm, base, (0.03, 0.02, 0.02))
    bm_tube(bm, [base, base + Vector((0.02, -0.02, -0.02)), base + Vector((0.03, -0.03, -0.025))], 0.005, segs=8, ovality=1.6)
    out.append(obj_from_bm("Shifter", bm, M["black"], cn))
    return out, lever_pts, clamp


def brakes_and_cables(M, lever_pts):
    cn = "Brakes"
    out = []
    bm = bmesh.new()
    # front caliper (behind the left leg, on the 220 rotor)
    ang = math.radians(150)
    fc = FA + Vector((math.cos(ang) * 0.100, 0.060, math.sin(ang) * 0.100))
    rc = RA + Vector((math.cos(math.radians(38)) * 0.090, 0.058, math.sin(math.radians(38)) * 0.090))
    for c, a in ((fc, ang), (rc, math.radians(38))):
        tang = Vector((-math.sin(a), 0, math.cos(a)))
        rot = Matrix((tang, Vector((0, 1, 0)), tang.cross(Vector((0, 1, 0))))).transposed()
        bm_box(bm, c, (0.075, 0.034, 0.030), rot=rot)
    out.append(obj_from_bm("Calipers", bm, M["black"], cn, auto=30))
    # hoses
    bm = bmesh.new()
    lf = lever_pts[1]
    hose_f = [lf, lf + Vector((0.05, -0.08, -0.08)), leg(0.10) + Vector((0.0, 0.11, 0)),
              leg(0.30) + Vector((-0.03, 0.105, 0)), fc + Vector((0.01, 0.01, 0.02))]
    bm_tube(bm, hose_f, 0.0028, segs=8, n=14)
    lr = lever_pts[-1]
    # internal routing: into the frame at the head-tube ports, out at the BB
    port = HT_BOT + Vector((-0.055, 0, -0.035))
    exit_ = P(0.600, 0.418)
    hose_r = [lr, lr + Vector((0.05, 0.10, -0.09)), port + Vector((0.03, 0.06, 0.03)),
              port + Vector((0.0, 0.040, 0.0)), port + Vector((-0.004, 0.026, -0.002))]
    bm_tube(bm, hose_r, 0.0028, segs=8, n=12)
    hose_r2 = [exit_ + Vector((0.004, 0.026, 0.004)), exit_ + Vector((0, 0.038, 0)), LS + Vector((0, 0.05, 0.02)),
               P(0.26, 0.37, 0.068), P(0.16, 0.39, 0.078), rc + Vector((0.02, 0.012, -0.01))]
    bm_tube(bm, hose_r2, 0.0028, segs=8, n=12)
    # rear derailleur housing, drive side
    sh = lr + Vector((-0.01, 0.03, -0.035))
    hose_d = [sh, sh + Vector((0.06, 0.02, -0.10)), port + Vector((0.03, -0.06, 0.02)),
              port + Vector((0.0, -0.040, 0.0)), port + Vector((-0.004, -0.026, -0.002))]
    bm_tube(bm, hose_d, 0.0026, segs=8, n=12)
    hose_d2 = [exit_ + Vector((0.004, -0.026, 0.004)), exit_ + Vector((0, -0.038, 0)), LS + Vector((0, -0.05, 0.03)),
               P(0.26, 0.375, -0.070), P(0.12, 0.375, -0.080), RA + Vector((-0.02, -0.085, -0.06))]
    bm_tube(bm, hose_d2, 0.0026, segs=8, n=12)
    for sy in (-1, 1):   # exit grommets
        bm_cyl(bm, exit_ + Vector((0, sy * 0.030, 0)), exit_ + Vector((0, sy * 0.036, 0)), 0.0065, segs=16)
    out.append(obj_from_bm("Hoses_Cables", bm, M["hose"], cn))
    return out


# ---------------------------------------------------------- drivetrain ----
def drivetrain(M):
    cn = "Drivetrain"
    out = []
    ring_t = 34
    ring_r = ring_t * 0.0127 / (2 * math.pi)
    y_chain = -0.052
    crank_a = math.radians(-35)                 # drive-side arm pointing forward-down
    # chainring
    bm = bmesh.new()
    bm_gear(bm, ring_t, ring_r - 0.004, ring_r + 0.0025, 0.003, y=0.0)
    ob = obj_from_bm("Chainring", bm, M["black"], cn, auto=30)
    ob.location = BB + Vector((0, y_chain, 0))
    out.append(ob)
    # cranks (165 mm) + spindle + pedals
    bm = bmesh.new()
    bm_cyl(bm, BB + Vector((0, -0.065, 0)), BB + Vector((0, 0.065, 0)), 0.0145, segs=24)
    pedal_pts = []
    for sy, a in ((-1, crank_a), (1, crank_a + math.pi)):
        end = BB + Vector((math.cos(a) * 0.165, sy * 0.082, math.sin(a) * 0.165))
        start = BB + Vector((0, sy * 0.066, 0))
        bm_tube(bm, [start, start.lerp(end, 0.5) + Vector((0, sy * 0.008, 0)), end], 0.012, segs=16,
                radii=[0.017, 0.012, 0.011], ovality=1.6)
        pedal_pts.append((end, sy))
    out.append(obj_from_bm("Cranks", bm, M["black"], cn))
    bm = bmesh.new()
    for end, sy in pedal_pts:
        c = end + Vector((0, sy * 0.058, 0))
        bm_box(bm, c, (0.100, 0.100, 0.014))
        for i in range(5):           # traction pins
            for j in (-1, 1):
                bm_cyl(bm, c + Vector((-0.04 + i * 0.02, j * 0.042, 0.007)),
                       c + Vector((-0.04 + i * 0.02, j * 0.042, 0.012)), 0.0018, segs=6)
                bm_cyl(bm, c + Vector((-0.04 + i * 0.02, j * 0.042, -0.007)),
                       c + Vector((-0.04 + i * 0.02, j * 0.042, -0.012)), 0.0018, segs=6)
    out.append(obj_from_bm("Pedals", bm, M["alu"], cn, auto=30))
    # chain guide (upper + bash guard)
    bm = bmesh.new()
    bm_spin(bm, [(ring_r + 0.008, -0.004), (ring_r + 0.016, -0.004), (ring_r + 0.016, 0.0), (ring_r + 0.008, 0.0)],
            steps=24, angle=math.radians(100))
    bm.transform(Matrix.Rotation(math.radians(200), 4, 'Y'))
    bm_box(bm, Vector((0.055, 0, 0.065)), (0.03, 0.02, 0.012))
    gd = obj_from_bm("Chain_Guide", bm, M["black"], cn, auto=30)
    gd.location = BB + Vector((0, y_chain - 0.007, 0))
    out.append(gd)
    # derailleur
    cog_r = 16 * 0.0127 / (2 * math.pi)
    p_up = RA + Vector((0.010, 0, -0.072))
    p_lo = RA + Vector((0.040, 0, -0.128))
    bm = bmesh.new()
    for c in (p_up, p_lo):
        bm_gear(bm, 12, 0.020, 0.024, 0.003, y=0.0)
        bm.verts.ensure_lookup_table()
    tmp = bm
    pul = obj_from_bm("Derailleur_Pulley_Upper", tmp, M["black"], cn, auto=30)
    pul.location = p_up + Vector((0, y_chain, 0))
    pul2 = pul.copy()
    pul2.data = pul.data
    pul2.name = "Derailleur_Pulley_Lower"
    pul2.location = p_lo + Vector((0, y_chain, 0))
    coll(cn).objects.link(pul2)
    out += [pul, pul2]
    bm = bmesh.new()
    for sy in (-0.012, 0.012):
        bm_tube(bm, [p_up + Vector((0, y_chain + sy, 0)), p_lo + Vector((0, y_chain + sy, 0))], 0.020, segs=16, ovality=0.25)
    bm_tube(bm, [RA + Vector((0, -0.080, 0)), RA + Vector((0.00, -0.082, -0.035)), p_up + Vector((-0.01, y_chain - 0.03, 0.01))],
            0.012, segs=16, ovality=1.4)
    bm_box(bm, RA + Vector((-0.010, -0.075, -0.045)), (0.05, 0.02, 0.035))
    out.append(obj_from_bm("Derailleur_Cage", bm, M["black"], cn, auto=30))
    # chain loop: ring (front) -> cog top, cog -> pulleys -> ring bottom
    ring_c = Vector((BB.x, BB.z))
    cog_c = Vector((RA.x, RA.z))

    def arc(c, r, a0, a1, n):
        return [Vector((c.x + math.cos(a0 + (a1 - a0) * i / n) * r, 0,
                        c.y + math.sin(a0 + (a1 - a0) * i / n) * r)) for i in range(n + 1)]
    d = ring_c - cog_c
    base = math.atan2(d.y, d.x)
    off = math.acos((ring_r - cog_r) / d.length)
    t_ring_top = base + off           # upper tangent angle measured from ring centre? (outer tangent)
    pts = []
    pts += arc(ring_c, ring_r + 0.001, base + off - 2 * math.pi + 2 * math.pi, base - off + 2 * math.pi, 60) if False else []
    # upper run: ring top tangent -> cog top tangent
    a_top = base + off
    a_top = math.atan2(math.sin(a_top), math.cos(a_top))
    seq = []
    seq += arc(ring_c, ring_r, math.radians(-110), a_top, 40)          # ring: from bottom-back over the front to top
    seq += arc(cog_c, cog_r, a_top, math.radians(200), 20)             # cog top -> back
    seq += arc(Vector((p_up.x, p_up.z)), 0.022, math.radians(170), math.radians(10) - 2 * math.pi + 2 * math.pi, 1)[:1]
    seq += [Vector((p_up.x - 0.020, 0, p_up.z + 0.006))]
    seq += arc(Vector((p_lo.x, p_lo.z)), 0.022, math.radians(180), math.radians(300), 10)
    seq.append(seq[0])
    chain_pts = [Vector((p.x, y_chain, p.z)) for p in seq]
    # resample and build rollers + plates
    dense = []
    for a, b in zip(chain_pts[:-1], chain_pts[1:]):
        L = (b - a).length
        k = max(1, int(L / 0.003))
        for i in range(k):
            dense.append(a.lerp(b, i / k))
    bm = bmesh.new()
    pitch = 0.0127
    acc = 0.0
    links_pts = [dense[0]]
    for a, b in zip(dense[:-1], dense[1:]):
        acc += (b - a).length
        if acc >= pitch / 2:
            links_pts.append(b)
            acc = 0.0
    for i in range(len(links_pts) - 1):
        a, b = links_pts[i], links_pts[i + 1]
        for sy in (-0.0045, 0.0045):
            bm_tube(bm, [a + Vector((0, sy, 0)), b + Vector((0, sy, 0))], 0.0008, segs=8, ovality=4.2)
        bm_cyl(bm, a + Vector((0, -0.0056, 0)), a + Vector((0, 0.0056, 0)), 0.0019, segs=8)
        bm_cyl(bm, a + Vector((0, -0.0038, 0)), a + Vector((0, 0.0038, 0)), 0.0036, segs=10)
    out.append(obj_from_bm("Chain", bm, M["chain"], cn, auto=0))
    return out


def seat(M):
    cn = "Seat"
    st_dir = (P(0.360, 0.865) - P(0.375, 0.80)).normalized()
    top = P(0.360, 0.865) + st_dir * 0.090
    bm = bmesh.new()
    bm_cyl(bm, P(0.360, 0.865) - st_dir * 0.05, top, 0.0158, segs=24)
    bm_box(bm, top + Vector((0, 0, 0.012)), (0.05, 0.03, 0.02))
    out = [obj_from_bm("Seatpost", bm, M["black"], cn)]
    # saddle: lofted shell
    bm = bmesh.new()
    prof = [(-0.13, 0.072, 0.010), (-0.10, 0.074, 0.006), (-0.05, 0.060, 0.0), (0.00, 0.035, 0.0),
            (0.06, 0.022, 0.003), (0.13, 0.016, 0.008)]
    rings = []
    for x, w, z in prof:
        ring = []
        for k in range(16):
            a = 2 * math.pi * k / 16
            ring.append(bm.verts.new(top + Vector((x + 0.02, math.cos(a) * w, 0.040 + z + math.sin(a) * 0.022 *
                                                   (1.0 if math.sin(a) > 0 else 0.45)))))
        rings.append(ring)
    for a, b in zip(rings[:-1], rings[1:]):
        for k in range(16):
            bm.faces.new((a[k], a[(k + 1) % 16], b[(k + 1) % 16], b[k]))
    bm.faces.new(list(reversed(rings[0])))
    bm.faces.new(rings[-1])
    ob = obj_from_bm("Saddle", bm, M["saddle"], cn, auto=0)
    ob.modifiers.new("Sub", 'SUBSURF').levels = 2
    out.append(ob)
    bm = bmesh.new()
    for sy in (-1, 1):
        bm_tube(bm, [top + Vector((-0.09, sy * 0.022, 0.03)), top + Vector((-0.04, sy * 0.02, 0.022)),
                     top + Vector((0.05, sy * 0.012, 0.022)), top + Vector((0.12, sy * 0.006, 0.034))], 0.0035, segs=8)
    out.append(obj_from_bm("Saddle_Rails", bm, M["steel"], cn))
    return out


# -------------------------------------------------------------- studio ----
def studio(M):
    bm = bmesh.new()
    # cyclorama: floor + curved back wall
    pts = []
    for i in range(16):
        a = math.pi / 2 * i / 15
        pts.append((-1.5 + 0.0, 0))
    verts = []
    prof = [(x, 0.0) for x in (-4.0, -1.0)] + \
           [(-1.0 - math.sin(math.pi / 2 * i / 12) * 1.2 * 0 , 0) for i in range(0)]
    # simple: big floor plane, back wall curve along Y
    rows = []
    for i in range(24):
        a = math.pi / 2 * i / 23
        y = 2.5 + math.sin(a) * 1.5
        z = (1 - math.cos(a)) * 1.5
        rows.append((y, z))
    rows = [(-8.0, 0.0)] + rows + [(4.0, 9.0)]
    ring = []
    for y, z in rows:
        ring.append((bm.verts.new((-10.0, y, z)), bm.verts.new((10.0, y, z))))
    for (a0, a1), (b0, b1) in zip(ring[:-1], ring[1:]):
        bm.faces.new((a0, a1, b1, b0))
    ob = obj_from_bm("Studio_Cyc", bm, M["floor"], "Studio", auto=0)
    return ob


def lights_cameras():
    scn = bpy.context.scene
    w = bpy.data.worlds.new("World")
    w.use_nodes = True
    w.node_tree.nodes["Background"].inputs["Color"].default_value = (0.35, 0.37, 0.40, 1)
    w.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.35
    scn.world = w
    c = coll("Studio")

    def area(name, loc, target, power, size, color=(1, 1, 1)):
        ld = bpy.data.lights.new(name, 'AREA')
        ld.energy = power
        ld.size = size
        ld.color = color
        ob = bpy.data.objects.new(name, ld)
        ob.location = loc
        d = Vector(target) - Vector(loc)
        ob.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
        c.objects.link(ob)
    center = (0.62, 0.0, 0.55)
    area("Key", (0.2, -2.6, 2.4), center, 450, 2.2, (1.0, 0.97, 0.92))
    area("Fill", (2.4, -1.2, 1.0), center, 120, 2.0, (0.9, 0.95, 1.0))
    area("Rim", (-0.6, 2.0, 2.2), center, 300, 1.5)
    area("Top", (0.6, 0.0, 3.0), center, 150, 2.5)

    def cam(name, loc, target, lens):
        cd = bpy.data.cameras.new(name)
        cd.lens = lens
        cd.dof.use_dof = False
        ob = bpy.data.objects.new(name, cd)
        ob.location = loc
        ob.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
        c.objects.link(ob)
        return ob
    cams = [
        cam("CAM_Side_Drive", (0.64, -3.4, 0.62), (0.64, 0.0, 0.57), 50),
        cam("CAM_ThreeQuarter", (2.5, -2.4, 1.15), (0.62, 0.0, 0.52), 50),
        cam("CAM_Linkage_Detail", (0.62, -0.85, 0.68), (0.44, 0.0, 0.54), 50),
        cam("CAM_Cockpit", (-0.15, -0.85, 1.55), (0.88, 0.0, 0.95), 35),
        cam("CAM_NonDrive", (0.9, 3.0, 0.9), (0.62, 0.0, 0.55), 50),
    ]
    scn.camera = cams[0]
    return cams


def render_setup():
    s = bpy.context.scene
    s.render.engine = 'CYCLES'
    s.cycles.device = 'CPU'
    s.cycles.samples = SAMPLES
    s.cycles.use_adaptive_sampling = True
    s.cycles.use_denoising = True
    s.render.resolution_x, s.render.resolution_y = 1920, 1080
    s.render.resolution_percentage = PCT
    s.view_settings.view_transform = 'AgX'
    try:
        s.view_settings.look = 'AgX - Medium High Contrast'
    except TypeError:
        pass
    s.cycles.max_bounces = 8
    s.view_settings.exposure = -0.4


# ---------------------------------------------------------------- main ----
def build_bike(M):
    """Build every bike part; returns the list of objects."""
    parts = []
    parts += frame(M)
    parts += swingarm(M)
    parts += links(M)
    parts += shock(M)
    parts += fork(M)
    ck, lever_pts, clamp = cockpit(M)
    parts += ck
    parts += brakes_and_cables(M, lever_pts)
    parts += drivetrain(M)
    parts += seat(M)
    parts += wheel(M, "Wheel_Rear", RA, 0.100, drive=True)
    parts += wheel(M, "Wheel_Front", FA, 0.110, drive=False)
    import details
    parts += details.add(sys.modules[__name__], M, parts, lever_pts, clamp)
    import logos
    parts += logos.add(sys.modules[__name__], M, parts)
    return parts


def count_tris(objs):
    tris = 0
    dg = bpy.context.evaluated_depsgraph_get()
    for o in objs:
        if o.type != 'MESH':
            continue
        e = o.evaluated_get(dg)
        me = e.to_mesh()
        me.calc_loop_triangles()
        tris += len(me.loop_triangles)
        e.to_mesh_clear()
    return tris


def export_glb(parts, path):
    for o in bpy.context.view_layer.objects:
        o.select_set(o in parts)
    bpy.ops.export_scene.gltf(filepath=path, export_format='GLB', use_selection=True, export_apply=True)


def render_cams(cams, prefix):
    for cam in cams:
        bpy.context.scene.camera = cam
        bpy.context.scene.render.filepath = os.path.join(OUT, f"{prefix}{cam.name}.png")
        t = time.time()
        bpy.ops.render.render(write_still=True)
        print(f"rendered {cam.name} in {time.time() - t:.1f}s", flush=True)


def main():
    clear()
    M = materials()
    parts = build_bike(M)
    studio(M)
    cams = lights_cameras()
    render_setup()
    os.makedirs(OUT, exist_ok=True)
    print(f"parts={len(parts)}  triangles={count_tris(parts)}")
    print(f"geometry: wheelbase={(FA - RA).length * 1000:.0f} mm  front axle={tuple(round(v, 3) for v in FA)}")
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "dh_bike.blend"))
    export_glb(parts, os.path.join(OUT, "dh_bike.glb"))
    print(f"BUILD OK in {time.time() - T0:.1f}s")
    if DO_RENDER:
        render_cams(cams, "render_")
    print(f"TOTAL {time.time() - T0:.1f}s")


if __name__ == "__main__":
    main()
