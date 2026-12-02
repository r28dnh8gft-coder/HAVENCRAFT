"""Geometry generators: lathe, stadium prism, quad box grids, tubes, leaves,
cloth-simulated cushions and drapes."""
import bpy
import bmesh
import math
import mathutils
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree
import common as C


# ------------------------------------------------------------------ lathe --
def lathe(name, profile, segs=48, mat=None, coll=None, smooth_angle=40, close_axis=True):
    """Revolve a (r, z) polyline around Z. Points with r==0 become poles."""
    bm = bmesh.new()
    rings = []
    for (r, z) in profile:
        if r < 1e-6:
            rings.append([bm.verts.new((0, 0, z))])
        else:
            rings.append([bm.verts.new((r * math.cos(2 * math.pi * i / segs),
                                        r * math.sin(2 * math.pi * i / segs), z)) for i in range(segs)])
    for a, b in zip(rings[:-1], rings[1:]):
        if len(a) == 1 and len(b) == 1:
            continue
        if len(a) == 1:
            for i in range(segs):
                bm.faces.new((a[0], b[i], b[(i + 1) % segs]))
        elif len(b) == 1:
            for i in range(segs):
                bm.faces.new((a[(i + 1) % segs], a[i], b[0]))
        else:
            for i in range(segs):
                bm.faces.new((a[i], a[(i + 1) % segs], b[(i + 1) % segs], b[i]))
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    ob = C.mesh_obj(name, bm, coll)
    if mat:
        ob.data.materials.append(mat)
    C.mark_sharp_by_angle(ob, smooth_angle)
    return ob


# ---------------------------------------------------------------- stadium --
def stadium_outline(L, Wd, segs=16):
    """Upper half outline of a stadium (rounded-end rectangle) from -x to +x."""
    r = Wd / 2
    cx = L / 2 - r
    pts = []
    for i in range(segs + 1):            # left cap, angle pi -> pi/2
        a = math.pi - (math.pi / 2) * i / segs
        pts.append((-cx + r * math.cos(a), r * math.sin(a)))
    n = max(2, int((2 * cx) / (r * math.pi / 2 / segs)))
    for i in range(1, n):
        pts.append((-cx + 2 * cx * i / n, r))
    for i in range(segs + 1):            # right cap, pi/2 -> 0
        a = math.pi / 2 - (math.pi / 2) * i / segs
        pts.append((cx + r * math.cos(a), r * math.sin(a)))
    return pts


def sym_prism(name, upper, z0, z1, mat=None, coll=None):
    """Prism from a symmetric outline (upper half given, mirrored over X axis).
    Caps are built as quad strips -> no n-gons."""
    bm = bmesh.new()
    top_u, top_l, bot_u, bot_l = [], [], [], []
    for (x, y) in upper:
        top_u.append(bm.verts.new((x, y, z1)))
        bot_u.append(bm.verts.new((x, y, z0)))
        if abs(y) < 1e-7:
            top_l.append(top_u[-1])
            bot_l.append(bot_u[-1])
        else:
            top_l.append(bm.verts.new((x, -y, z1)))
            bot_l.append(bm.verts.new((x, -y, z0)))
    n = len(upper)
    for i in range(n - 1):
        q = [top_u[i], top_u[i + 1], top_l[i + 1], top_l[i]]
        q = list(dict.fromkeys(q))
        if len(q) >= 3:
            bm.faces.new(q)
        q = [bot_u[i], bot_l[i], bot_l[i + 1], bot_u[i + 1]]
        q = list(dict.fromkeys(q))
        if len(q) >= 3:
            bm.faces.new(q)
        bm.faces.new((top_u[i], bot_u[i], bot_u[i + 1], top_u[i + 1]))
        if top_l[i] is not top_u[i] or top_l[i + 1] is not top_u[i + 1]:
            bm.faces.new((top_l[i + 1], bot_l[i + 1], bot_l[i], top_l[i]))
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-7)
    bmesh.ops.dissolve_degenerate(bm, edges=bm.edges, dist=1e-7)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    ob = C.mesh_obj(name, bm, coll)
    if mat:
        ob.data.materials.append(mat)
    return ob


def disc_outline(r, segs=24):
    return [(r * math.cos(math.pi - math.pi * i / segs), r * math.sin(math.pi - math.pi * i / segs))
            for i in range(segs + 1)]


def roundrect_outline(L, Wd, rad, segs=6):
    """Upper half of rounded rectangle."""
    pts = [(-L / 2, 0.0)]
    cx, cy = L / 2 - rad, Wd / 2 - rad
    for i in range(segs + 1):
        a = math.pi - (math.pi / 2) * i / segs
        pts.append((-cx + rad * math.cos(a), cy + rad * math.sin(a)))
    for i in range(segs + 1):
        a = math.pi / 2 - (math.pi / 2) * i / segs
        pts.append((cx + rad * math.cos(a), cy + rad * math.sin(a)))
    pts.append((L / 2, 0.0))
    return pts


# ----------------------------------------------------------- quad grid box --
def grid_box_bm(sx, sy, sz, res=0.03):
    """Closed box made of an all-quad grid with ~res spacing."""
    nx, ny, nz = (max(2, int(round(s / res))) for s in (sx, sy, sz))
    bm = bmesh.new()
    vmap = {}

    def V(i, j, k):
        key = (i, j, k)
        if key not in vmap:
            vmap[key] = bm.verts.new(((i / nx - 0.5) * sx, (j / ny - 0.5) * sy, (k / nz - 0.5) * sz))
        return vmap[key]

    def face(a, b, c, d):
        bm.faces.new((a, b, c, d))
    for i in range(nx):
        for j in range(ny):
            face(V(i, j, 0), V(i, j + 1, 0), V(i + 1, j + 1, 0), V(i + 1, j, 0))
            face(V(i, j, nz), V(i + 1, j, nz), V(i + 1, j + 1, nz), V(i, j + 1, nz))
    for i in range(nx):
        for k in range(nz):
            face(V(i, 0, k), V(i + 1, 0, k), V(i + 1, 0, k + 1), V(i, 0, k + 1))
            face(V(i, ny, k), V(i, ny, k + 1), V(i + 1, ny, k + 1), V(i + 1, ny, k))
    for j in range(ny):
        for k in range(nz):
            face(V(0, j, k), V(0, j, k + 1), V(0, j + 1, k + 1), V(0, j + 1, k))
            face(V(nx, j, k), V(nx, j + 1, k), V(nx, j + 1, k + 1), V(nx, j, k + 1))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return bm


def run_cloth(ob, frames, setup):
    sc = bpy.context.scene
    mod = ob.modifiers.new("Cloth", 'CLOTH')
    setup(mod.settings, mod.collision_settings)
    mod.point_cache.frame_start = 1
    mod.point_cache.frame_end = frames
    sc.frame_start, sc.frame_end = 1, frames
    for f in range(1, frames + 1):
        sc.frame_set(f)
    C.apply_mods(ob)
    sc.frame_set(1)
    return ob


def cushion(name, sx, sy, sz, res=0.025, pressure=6.0, frames=18, mat=None, coll=None,
            wrinkle=0.002, seed=1, fit=True, crown=0.0):
    """Upholstered cushion: quad box inflated with cloth pressure -> real
    puckering at seams and corners. Result is rescaled to the exact size."""
    bm = grid_box_bm(sx, sy, sz, res)
    ob = C.mesh_obj(name, bm, coll)

    def setup(s, cs):
        s.quality = 6
        s.mass = 0.25
        s.air_damping = 1.0
        s.tension_stiffness = 12
        s.compression_stiffness = 12
        s.shear_stiffness = 6
        s.bending_stiffness = 0.02
        s.use_pressure = True
        s.uniform_pressure_force = pressure
        s.pressure_factor = 1.0
        s.effector_weights.gravity = 0.0
    run_cloth(ob, frames, setup)
    me = ob.data
    # sculpt-like detail: soft noise wrinkles along normals
    noise = mathutils.noise
    off = Vector((seed * 13.1, seed * 7.7, seed * 3.3))
    me.calc_normals_split() if hasattr(me, 'calc_normals_split') else None
    for v in me.vertices:
        p = v.co * 9.0 + off
        n = noise.noise(p) * 0.6 + noise.noise(p * 2.7) * 0.3
        v.co += v.normal * n * wrinkle
        if crown:
            # dome the top a touch (seat cushions sag at edges)
            pass
    if fit:
        vs = [v.co for v in me.vertices]
        mn = Vector((min(v.x for v in vs), min(v.y for v in vs), min(v.z for v in vs)))
        mx = Vector((max(v.x for v in vs), max(v.y for v in vs), max(v.z for v in vs)))
        ctr = (mn + mx) / 2
        sc = Vector((sx / (mx.x - mn.x), sy / (mx.y - mn.y), sz / (mx.z - mn.z)))
        me.transform(Matrix.Diagonal((*sc, 1)) @ Matrix.Translation(-ctr))
    for p in me.polygons:
        p.use_smooth = True
    if mat:
        me.materials.append(mat)
    return ob


# ------------------------------------------------------------------ tubes --
def tube(name, pts, radius, segs=12, mat=None, coll=None, caps=True, radii=None):
    pts = [Vector(p) for p in pts]
    bm = bmesh.new()
    rings = []
    prev_n = None
    for i, p in enumerate(pts):
        t = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized()
        if prev_n is None:
            a = Vector((0, 0, 1)) if abs(t.z) < 0.9 else Vector((1, 0, 0))
            n = t.cross(a).normalized()
        else:
            n = (prev_n - t * prev_n.dot(t)).normalized()
        prev_n = n
        b = t.cross(n)
        r = radii[i] if radii else radius
        rings.append([bm.verts.new(p + (n * math.cos(2 * math.pi * k / segs) + b * math.sin(2 * math.pi * k / segs)) * r)
                      for k in range(segs)])
    for a, b2 in zip(rings[:-1], rings[1:]):
        for k in range(segs):
            bm.faces.new((a[k], a[(k + 1) % segs], b2[(k + 1) % segs], b2[k]))
    if caps:
        for ring, end in ((rings[0], pts[0]), (rings[-1], pts[-1])):
            c = bm.verts.new(end)
            for k in range(segs):
                bm.faces.new((ring[k], ring[(k + 1) % segs], c))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    ob = C.mesh_obj(name, bm, coll)
    for p in ob.data.polygons:
        p.use_smooth = True
    if mat:
        ob.data.materials.append(mat)
    return ob


# ------------------------------------------------------------------ leaves --
def leaf_bm(bm, uvl, L, Wd, base, direction, up=Vector((0, 0, 1)), fold=0.25, bend=0.25,
            nu=6, nv=12, shape='ovate', twist=0.0):
    """Add a curved leaf (quad grid) to bm. UV u across, v along."""
    d = Vector(direction).normalized()
    side = d.cross(up)
    if side.length < 1e-4:
        side = Vector((1, 0, 0))
    side.normalize()
    nrm = side.cross(d).normalized()
    grid = []
    for j in range(nv + 1):
        v = j / nv
        if shape == 'ovate':        # fiddle-leaf like, widest at 65%
            w = Wd * (math.sin(math.pi * min(1, v ** 0.75)) ** 0.7) * (0.35 + 0.65 * v if v < 0.65 else 1.0)
        else:                       # sword (snake plant)
            w = Wd * (1.0 if v < 0.8 else max(0.0, (1 - v) / 0.2) ** 0.6)
        ang = twist * v
        s2 = side * math.cos(ang) + nrm * math.sin(ang)
        n2 = nrm * math.cos(ang) - side * math.sin(ang)
        row = []
        for i in range(nu + 1):
            u = i / nu
            x = (u - 0.5) * w
            z = fold * abs(x) * 2 * (w / max(Wd, 1e-6)) * Wd * 0.5
            p = Vector(base) + d * (v * L) + s2 * x + n2 * (z + (-bend * (v ** 2) * L)) * 1.0
            row.append(bm.verts.new(p))
        grid.append(row)
    for j in range(nv):
        for i in range(nu):
            f = bm.faces.new((grid[j][i], grid[j][i + 1], grid[j + 1][i + 1], grid[j + 1][i]))
            for l, (uu, vv) in zip(f.loops, ((i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1))):
                l[uvl].uv = (uu / nu, vv / nv)
    return grid


# ----------------------------------------------------------- settle / BVH --
def bvh_of(ob):
    dg = bpy.context.evaluated_depsgraph_get()
    ev = ob.evaluated_get(dg)
    me = ev.to_mesh()
    mw = ob.matrix_world
    verts = [mw @ v.co for v in me.vertices]
    polys = [tuple(p.vertices) for p in me.polygons]
    ev.to_mesh_clear()
    return BVHTree.FromPolygons(verts, polys, epsilon=0.0)


def overlaps(a, others):
    ta = bvh_of(a)
    for o in others:
        if o is a:
            continue
        mn1, mx1 = C.bbox_world(a)
        mn2, mx2 = C.bbox_world(o)
        if any(mx1[i] < mn2[i] or mx2[i] < mn1[i] for i in range(3)):
            continue
        if ta.overlap(bvh_of(o)):
            return o
    return None


def settle(ob, direction, others, max_dist=0.5, step=0.01, gap=0.0005):
    """Move `ob` along `direction` until it touches something in `others`."""
    d = Vector(direction).normalized()
    start = ob.location.copy()
    moved = 0.0
    bpy.context.view_layer.update()
    if overlaps(ob, others):
        return False
    while moved < max_dist:
        ob.location = start + d * (moved + step)
        bpy.context.view_layer.update()
        if overlaps(ob, others):
            lo, hi = moved, moved + step
            for _ in range(10):
                mid = (lo + hi) / 2
                ob.location = start + d * mid
                bpy.context.view_layer.update()
                if overlaps(ob, others):
                    hi = mid
                else:
                    lo = mid
            ob.location = start + d * max(0.0, lo - gap)
            bpy.context.view_layer.update()
            return True
        moved += step
    ob.location = start + d * max_dist
    return False
