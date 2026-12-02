"""Shared helpers for the Modern Loft scene (Blender 4.2 bpy).

All units are meters. Every asset is built at the world origin with its
origin at the bottom-center of its bounding box, then placed in the scene.
"""
import bpy
import bmesh
import math
import random
from mathutils import Vector, Matrix

ROOT = __import__("os").path.dirname(__import__("os").path.dirname(__import__("os").path.abspath(__file__)))


# ---------------------------------------------------------------- scene ----
def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    for block in (bpy.data.meshes, bpy.data.materials, bpy.data.images,
                  bpy.data.lights, bpy.data.cameras, bpy.data.curves):
        for b in list(block):
            block.remove(b)


def collection(name, parent=None):
    if name in bpy.data.collections:
        return bpy.data.collections[name]
    c = bpy.data.collections.new(name)
    (parent or bpy.context.scene.collection).children.link(c)
    return c


def link(obj, coll=None):
    for c in obj.users_collection:
        c.objects.unlink(obj)
    (coll or bpy.context.scene.collection).objects.link(obj)
    return obj


def mesh_obj(name, bm=None, coll=None):
    me = bpy.data.meshes.new(name)
    if bm is not None:
        bm.to_mesh(me)
        bm.free()
    ob = bpy.data.objects.new(name, me)
    link(ob, coll)
    return ob


def select_only(objs):
    bpy.ops.object.select_all(action='DESELECT') if bpy.context.view_layer.objects.active else None
    for o in bpy.context.view_layer.objects:
        o.select_set(False)
    if not isinstance(objs, (list, tuple)):
        objs = [objs]
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]


# ------------------------------------------------------------ primitives ---
def bm_box(sx, sy, sz, center=(0, 0, 0)):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=(sx, sy, sz), verts=bm.verts)
    bmesh.ops.translate(bm, vec=Vector(center), verts=bm.verts)
    return bm


def box(name, size, loc=(0, 0, 0), bevel=0.004, segs=3, mat=None, coll=None, rot=None):
    """Box with real dimensions. loc = center. Bevel modifier added (not applied)."""
    ob = mesh_obj(name, bm_box(*size), coll)
    ob.location = loc
    if rot:
        ob.rotation_euler = rot
    if bevel:
        add_bevel(ob, bevel, segs)
    if mat:
        ob.data.materials.append(mat)
    return ob


def cylinder(name, r, h, loc=(0, 0, 0), verts=32, bevel=0.0, segs=3, mat=None, coll=None, r2=None):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=verts,
                          radius1=r, radius2=r if r2 is None else r2, depth=h)
    bmesh.ops.translate(bm, vec=Vector((0, 0, h / 2)), verts=bm.verts)
    ob = mesh_obj(name, bm, coll)
    ob.location = loc
    if bevel:
        add_bevel(ob, bevel, segs)
    if mat:
        ob.data.materials.append(mat)
    smooth(ob)
    return ob


def add_bevel(ob, width, segs=3, angle=35, harden=True):
    m = ob.modifiers.new("Bevel", 'BEVEL')
    m.width = width
    m.segments = segs
    m.limit_method = 'ANGLE'
    m.angle_limit = math.radians(angle)
    m.harden_normals = harden
    m.miter_outer = 'MITER_ARC'
    m.use_clamp_overlap = True
    return m


def add_subsurf(ob, levels=2):
    m = ob.modifiers.new("Subdivision", 'SUBSURF')
    m.levels = levels
    m.render_levels = levels
    return m


def add_solidify(ob, thickness, offset=-1):
    m = ob.modifiers.new("Solidify", 'SOLIDIFY')
    m.thickness = thickness
    m.offset = offset
    m.use_even_offset = True
    return m


def add_weighted_normals(ob):
    m = ob.modifiers.new("WeightedNormal", 'WEIGHTED_NORMAL')
    m.keep_sharp = True
    return m


def smooth(ob, auto=None):
    for p in ob.data.polygons:
        p.use_smooth = True
    if auto is not None:
        # Blender 4.1+: auto smooth is a modifier; use shade_smooth_by_angle via bmesh edges
        mark_sharp_by_angle(ob, auto)


def mark_sharp_by_angle(ob, angle_deg):
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    lim = math.radians(angle_deg)
    for e in bm.edges:
        if len(e.link_faces) == 2:
            e.smooth = e.calc_face_angle() < lim
        else:
            e.smooth = False
    for f in bm.faces:
        f.smooth = True
    bm.to_mesh(ob.data)
    bm.free()


def apply_mods(ob):
    dg = bpy.context.evaluated_depsgraph_get()
    ev = ob.evaluated_get(dg)
    me = bpy.data.meshes.new_from_object(ev, preserve_all_data_layers=True, depsgraph=dg)
    old = ob.data
    ob.modifiers.clear()
    ob.data = me
    if old.users == 0:
        bpy.data.meshes.remove(old)
    me.name = ob.name
    return ob


def apply_transform(ob, loc=True, rot=True, scale=True):
    mw = ob.matrix_basis.copy()
    L, R, S = mw.decompose()
    m = Matrix.Identity(4)
    if loc:
        m = Matrix.Translation(L) @ m
    if rot:
        m = m @ R.to_matrix().to_4x4()
    if scale:
        m = m @ Matrix.Diagonal(S.to_4d())
    ob.data.transform(m)
    keepL = Vector((0, 0, 0)) if loc else L
    keepR = R.to_matrix().to_4x4() if not rot else Matrix.Identity(4)
    keepS = Matrix.Diagonal(S.to_4d()) if not scale else Matrix.Identity(4)
    ob.matrix_basis = Matrix.Translation(keepL) @ keepR @ keepS
    return ob


def join(objs, name, coll=None):
    """Apply modifiers + transforms of all parts and join into one mesh object."""
    objs = [o for o in objs if o is not None]
    for o in objs:
        apply_mods(o)
        apply_transform(o)
    target = objs[0]
    # merge materials by building one mesh with bmesh
    mats = []
    bm = bmesh.new()
    for o in objs:
        remap = []
        for slot in o.data.materials:
            if slot not in mats:
                mats.append(slot)
            remap.append(mats.index(slot))
        tmp = o.data.copy()
        for p in tmp.polygons:
            p.material_index = remap[p.material_index] if remap else 0
        bm.from_mesh(tmp)
        bpy.data.meshes.remove(tmp)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for m in mats:
        me.materials.append(m)
    ob = bpy.data.objects.new(name, me)
    link(ob, coll or (objs[0].users_collection[0] if objs[0].users_collection else None))
    for o in objs:
        d = o.data
        bpy.data.objects.remove(o)
        if d.users == 0:
            bpy.data.meshes.remove(d)
    return ob


def origin_to_base(ob):
    """Origin to bottom-center of bbox (mesh is moved, object keeps location)."""
    vs = [v.co for v in ob.data.vertices]
    mn = Vector((min(v.x for v in vs), min(v.y for v in vs), min(v.z for v in vs)))
    mx = Vector((max(v.x for v in vs), max(v.y for v in vs), max(v.z for v in vs)))
    base = Vector(((mn.x + mx.x) / 2, (mn.y + mx.y) / 2, mn.z))
    ob.data.transform(Matrix.Translation(-base))
    ob.location = ob.location + base
    return ob


def clean_mesh(ob, merge=0.0001):
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=merge)
    bmesh.ops.dissolve_degenerate(bm, edges=bm.edges, dist=merge * 0.1)
    bm.normal_update()
    bm.to_mesh(ob.data)
    bm.free()
    ob.data.update()


def recalc_normals(ob):
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(ob.data)
    bm.free()


def bbox_world(ob):
    mw = ob.matrix_world
    pts = [mw @ Vector(c) for c in ob.bound_box]
    mn = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    mx = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    return mn, mx


# ------------------------------------------------------------------ UVs ---
def uv_world_box(ob, tile=2.0, uv_name="UVMap", offset=(0.0, 0.0)):
    """Box projection in object space, scaled so 1 UV unit = `tile` meters.
    Used for tiling surfaces (walls, ceiling)."""
    me = ob.data
    if uv_name not in me.uv_layers:
        me.uv_layers.new(name=uv_name)
    bm = bmesh.new()
    bm.from_mesh(me)
    uv = bm.loops.layers.uv[uv_name]
    for f in bm.faces:
        n = f.normal
        ax = max(range(3), key=lambda i: abs(n[i]))
        for l in f.loops:
            c = l.vert.co
            if ax == 0:
                u, v = c.y * (1 if n.x > 0 else -1), c.z
            elif ax == 1:
                u, v = c.x * (-1 if n.y > 0 else 1), c.z
            else:
                u, v = c.x, c.y
            l[uv].uv = (u / tile + offset[0], v / tile + offset[1])
    bm.to_mesh(me)
    bm.free()


def smart_uv(ob, margin=0.004, angle=66):
    select_only(ob)
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.uv.smart_project(angle_limit=math.radians(angle), island_margin=margin,
                             area_weight=0.0, correct_aspect=True, scale_to_bounds=False)
    bpy.ops.object.mode_set(mode='OBJECT')


def rng(seed):
    return random.Random(seed)
