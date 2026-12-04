"""Small quad-only mesh builders and surface-conforming helpers (bmesh)."""
import math

import bpy
import bmesh
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree

import common as U


# ------------------------------------------------------------------ surface sampling
class Surface:
    """World-space BVH of evaluated objects (modifiers applied)."""

    def __init__(self, names):
        dg = bpy.context.evaluated_depsgraph_get()
        verts, polys = [], []
        for n in names:
            ob = bpy.data.objects.get(n)
            if ob is None:
                continue
            ev = ob.evaluated_get(dg)
            me = ev.to_mesh()
            off = len(verts)
            mw = ob.matrix_world
            verts.extend(mw @ v.co for v in me.vertices)
            polys.extend([off + i for i in p.vertices] for p in me.polygons)
            ev.to_mesh_clear()
        self.bvh = BVHTree.FromPolygons(verts, polys)

    def ray(self, origin, direction):
        loc, nor, idx, dist = self.bvh.ray_cast(Vector(origin), Vector(direction).normalized(), 20.0)
        return loc, nor

    def hit(self, a, b, axis):
        """Hit the surface along axis ('-y' from the front, '+y' from the rear, '+x' from the left side).
        a, b are the two remaining coordinates (x,z for y-rays; y,z for x-rays)."""
        if axis == "front":
            return self.ray((a, -6.0, b), (0, 1, 0))
        if axis == "rear":
            return self.ray((a, 6.0, b), (0, -1, 0))
        if axis == "left":
            return self.ray((3.0, a, b), (-1, 0, 0))
        if axis == "right":
            return self.ray((-3.0, a, b), (1, 0, 0))
        if axis == "top":
            return self.ray((a, b, 5.0), (0, 0, -1))
        if axis == "bottom":
            return self.ray((a, b, -1.0), (0, 0, 1))
        raise ValueError(axis)


def bilinear(c, u, v):
    """c = (p00, p10, p11, p01) 2D corners."""
    p00, p10, p11, p01 = c
    return ((1 - u) * (1 - v) * p00[0] + u * (1 - v) * p10[0] + u * v * p11[0] + (1 - u) * v * p01[0],
            (1 - u) * (1 - v) * p00[1] + u * (1 - v) * p10[1] + u * v * p11[1] + (1 - u) * v * p01[1])


def conform_grid(name, col, surf, corners, axis, nu, nv, offset=0.0, mat=None, thickness=0.0,
                 subdiv=0, flip=False):
    """Quad grid laid onto the surface. corners: 4 points in the ray plane; offset along the
    surface normal (+ out). Returns the object (or None if the rays miss)."""
    bm = bmesh.new()
    grid = []
    for j in range(nv + 1):
        row = []
        for i in range(nu + 1):
            a, b = bilinear(corners, i / nu, j / nv)
            loc, nor = surf.hit(a, b, axis)
            if loc is None:
                bm.free()
                print("conform_grid miss:", name, a, b)
                return None
            row.append(bm.verts.new(loc + nor * offset))
        grid.append(row)
    for j in range(nv):
        for i in range(nu):
            q = (grid[j][i], grid[j][i + 1], grid[j + 1][i + 1], grid[j + 1][i])
            bm.faces.new(q[::-1] if flip else q)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    # orient normals outward (away from the body centre)
    c = sum((f.calc_center_median() for f in bm.faces), Vector()) / len(bm.faces)
    n = sum((f.normal for f in bm.faces), Vector())
    out_dir = {"front": Vector((0, -1, 0)), "rear": Vector((0, 1, 0)), "left": Vector((1, 0, 0)),
               "right": Vector((-1, 0, 0)), "top": Vector((0, 0, 1)), "bottom": Vector((0, 0, -1))}[axis]
    if n.dot(out_dir) < 0:
        bmesh.ops.reverse_faces(bm, faces=bm.faces)
    ob = U.mesh_object(name, col, bm=bm)
    bm.free()
    if mat:
        ob.data.materials.append(mat)
    if thickness:
        so = ob.modifiers.new("Solidify", "SOLIDIFY")
        so.thickness = thickness
        so.offset = -1.0
        so.use_even_offset = True
    if subdiv:
        s = ob.modifiers.new("Subdivision", "SUBSURF")
        s.levels = 1
        s.render_levels = subdiv
    for p in ob.data.polygons:
        p.use_smooth = True
    return ob


# ------------------------------------------------------------------ primitives
def ladder_cap(bm, ring, reverse=False):
    n = len(ring)
    faces = []
    for i in range(n // 2 - 1):
        q = (ring[i], ring[i + 1], ring[n - 2 - i], ring[n - 1 - i])
        faces.append(bm.faces.new(q[::-1] if reverse else q))
    return faces


def loft(name, col, rings, closed=True, cap_start=True, cap_end=True, mat=None, smooth=True):
    """rings: list of lists of 3D points (same count). Quads only (ladder caps need even counts)."""
    bm = bmesh.new()
    V = [[bm.verts.new(p) for p in r] for r in rings]
    n = len(rings[0])
    for a, b in zip(V, V[1:]):
        for i in range(n if closed else n - 1):
            j = (i + 1) % n
            bm.faces.new((a[i], a[j], b[j], b[i]))
    if closed and n % 2 == 0:
        if cap_start:
            ladder_cap(bm, V[0], reverse=True)
        if cap_end:
            ladder_cap(bm, V[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    ob = U.mesh_object(name, col, bm=bm)
    bm.free()
    if mat:
        ob.data.materials.append(mat)
    for p in ob.data.polygons:
        p.use_smooth = smooth
    return ob


def circle(c, r, n, axis="y", phase=0.0, scale=(1, 1)):
    pts = []
    for k in range(n):
        a = phase + 2 * math.pi * k / n
        u, v = math.cos(a) * r * scale[0], math.sin(a) * r * scale[1]
        if axis == "y":
            pts.append(Vector((c[0] + u, c[1], c[2] + v)))
        elif axis == "x":
            pts.append(Vector((c[0], c[1] + u, c[2] + v)))
        else:
            pts.append(Vector((c[0] + u, c[1] + v, c[2])))
    return pts


def cylinder(name, col, c, r, depth, axis="y", n=16, mat=None, r2=None):
    c = Vector(c)
    d = {"x": Vector((1, 0, 0)), "y": Vector((0, 1, 0)), "z": Vector((0, 0, 1))}[axis] * depth / 2
    rings = [circle(c - d, r, n, axis), circle(c + d, r2 if r2 else r, n, axis)]
    return loft(name, col, rings, mat=mat)


def box(name, col, c, size, mat=None, rot=(0, 0, 0)):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=Vector(size), verts=bm.verts)
    ob = U.mesh_object(name, col, bm=bm)
    bm.free()
    ob.location = c
    ob.rotation_euler = rot
    if mat:
        ob.data.materials.append(mat)
    return ob


def prism(name, col, outline, axis, d0, d1, mat=None):
    """Extrude a 2D outline (even count) along an axis between d0 and d1.
    axis 'y': outline in (x,z); 'x': outline in (y,z); 'z': outline in (x,y)."""
    def P(p, d):
        if axis == "y":
            return Vector((p[0], d, p[1]))
        if axis == "x":
            return Vector((d, p[0], p[1]))
        return Vector((p[0], p[1], d))
    return loft(name, col, [[P(p, d0) for p in outline], [P(p, d1) for p in outline]], mat=mat, smooth=False)


def rounded_rect(cx, cy, w, h, r, n=4):
    """Even-count outline of a rounded rectangle (counter-clockwise)."""
    pts = []
    r = min(r, w / 2 - 1e-4, h / 2 - 1e-4)
    for (qx, qy, a0) in ((cx + w / 2 - r, cy - h / 2 + r, -90), (cx + w / 2 - r, cy + h / 2 - r, 0),
                         (cx - w / 2 + r, cy + h / 2 - r, 90), (cx - w / 2 + r, cy - h / 2 + r, 180)):
        for k in range(n + 1):
            a = math.radians(a0 + 90 * k / n)
            pts.append((qx + r * math.cos(a), qy + r * math.sin(a)))
    return pts


def add_boolean(target_name, cutter, name=None):
    ob = bpy.data.objects.get(target_name)
    if ob is None:
        return
    m = ob.modifiers.new(name or f"Cut_{cutter.name}", "BOOLEAN")
    m.object = cutter
    m.operation = "DIFFERENCE"
    m.solver = "FAST"          # EXACT fails on the subdivided+solidified shells
    cutter.display_type = "WIRE"
    cutter.hide_render = True


def parent_keep(child, parent):
    # child is unparented here, so its world matrix is its basis matrix (matrix_world may be stale)
    mw = child.matrix_basis.copy() if child.parent is None else child.matrix_world.copy()
    child.parent = parent
    child.matrix_parent_inverse = parent.matrix_world.inverted()
    child.matrix_world = mw


def mirror_object(ob, new_name):
    """Mirrored (x -> -x) real copy with flipped normals; keeps modifiers settings."""
    U.remove_object(new_name)
    me = ob.data.copy()
    me.name = new_name
    bm = bmesh.new()
    bm.from_mesh(me)
    mw = ob.matrix_world.copy()
    for v in bm.verts:
        w = mw @ v.co
        w.x = -w.x
        v.co = w
    bmesh.ops.reverse_faces(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    nob = bpy.data.objects.new(new_name, me)
    for c in ob.users_collection:
        c.objects.link(nob)
    for m in ob.modifiers:
        if m.type == "BOOLEAN":
            continue
        nm = nob.modifiers.new(m.name, m.type)
        for attr in dir(m):
            if attr.startswith("_") or attr in ("name", "type", "bl_rna", "rna_type", "is_override_data_editable",
                                                 "persistent_uid", "is_active", "is_override_data"):
                continue
            try:
                setattr(nm, attr, getattr(m, attr))
            except Exception:
                pass
    return nob
