"""Decals: original (made-up) brand marks wrapped onto the tubes.

  frame      HAVENCRAFT (down tube, both sides, with drop shadow),
             RIDGE 29 DH (top tube), peak emblem (head tube badge),
             TWIN-LINK 216 (drive-side chainstay)
  fork       SUMMIT 38 + 200 mm (outer faces of both lowers)
  shock      VORTEX (reservoir), COIL 250x75 (body)

Text is a font curve turned into a dense mesh, laid on a plane just off
the tube and pushed onto it with a Shrinkwrap (project) modifier, so it
follows the curvature like a real water-slide decal.
"""
import math
import bpy
import bmesh
from mathutils import Vector, Matrix


def _densify(bm, cuts=2):
    bmesh.ops.triangulate(bm, faces=bm.faces[:])
    bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=cuts, use_grid_fill=True)


def _text_bm(text, size, shear=0.18, spacing=1.05):
    cu = bpy.data.curves.new("tmp_text", 'FONT')
    cu.body = text
    cu.size = size
    cu.shear = shear
    cu.space_character = spacing
    cu.align_x = 'CENTER'
    cu.align_y = 'CENTER'
    cu.resolution_u = 3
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


def _place(B, name, bm, mat, center, along, normal, target, coll, lift=0.0007, cuts=2, standoff=0.06):
    along = Vector(along).normalized()
    normal = Vector(normal).normalized()
    along = (along - normal * along.dot(normal)).normalized()
    up = normal.cross(along)
    m = Matrix((along, up, normal)).transposed().to_4x4()
    m.translation = Vector(center) + normal * standoff
    _densify(bm, cuts)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    me.materials.append(mat)
    ob = bpy.data.objects.new(name, me)
    ob.matrix_world = m
    B.coll(coll).objects.link(ob)
    # push the flat decal along its local -Z onto the tube surface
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


def text_decal(B, name, text, size, mat, center, along, normal, target, coll,
               shadow_mat=None, shear=0.18, lift=0.0007):
    out = [_place(B, name, _text_bm(text, size, shear), mat, center, along, normal, target, coll, lift=lift + 0.0003)]
    if shadow_mat is not None:
        a = Vector(along).normalized()
        n = Vector(normal).normalized()
        up = n.cross(a)
        c2 = Vector(center) + a * size * 0.035 - up * size * 0.05
        out.append(_place(B, name + "_Shadow", _text_bm(text, size, shear), shadow_mat, c2, along, normal,
                          target, coll, lift=lift))
    return out


def emblem_bm(scale):
    """Made-up badge: a hexagon with two mountain peaks and a sun arc."""
    bm = bmesh.new()

    def poly(pts, z=0.0):
        vs = [bm.verts.new((x * scale, y * scale, z)) for x, y in pts]
        bm.faces.new(vs)
    hexa = [(math.cos(math.radians(30 + 60 * k)), math.sin(math.radians(30 + 60 * k))) for k in range(6)]
    poly([(x * 1.0, y * 1.15) for x, y in hexa])
    return bm


def emblem_inner_bm(scale):
    bm = bmesh.new()

    def poly(pts):
        vs = [bm.verts.new((x * scale, y * scale, 0.0)) for x, y in pts]
        bm.faces.new(vs)
    poly([(-0.78, -0.45), (-0.22, 0.42), (0.02, 0.06), (-0.12, -0.45)])          # small peak
    poly([(-0.20, -0.45), (0.25, 0.70), (0.80, -0.45)])                            # big peak
    return bm


def add(B, M, parts):
    by = {o.name: o for o in parts}
    frame = by["Frame_Front"]
    swing = by["Swingarm"]
    lowers = by["Fork_Lowers"]
    shock = by["Shock_Body"]
    white = M["logo_free"]
    shadow = M["paint2"]
    copper = M["paint"]
    out = []
    V = Vector

    # down tube: HAVENCRAFT on both sides
    dt = [B.HT_BOT + V((-0.020, 0, 0.022)), B.P(0.83, 0.71), B.P(0.68, 0.51), B.P(0.56, 0.39),
          B.BB + V((0.035, 0, -0.004))]
    path = B.catmull(dt, 10)
    c = path[12]
    axis = (path[15] - path[9]).normalized()
    if axis.x < 0:
        axis = -axis
    for sy in (-1, 1):
        along = axis if sy < 0 else -axis
        out += text_decal(B, f"Logo_DT_{'R' if sy < 0 else 'L'}", "HAVENCRAFT", 0.040, white,
                          c, along, V((0, sy, 0)), frame, "Logos", shadow_mat=shadow)
    # top tube: model name
    tt = [B.HT_TOP + V((-0.015, 0, -0.012)), B.P(0.73, 0.91), B.P(0.56, 0.82), B.P(0.44, 0.76)]
    tp = B.catmull(tt, 10)
    c = tp[17]
    axis = (tp[20] - tp[14]).normalized()
    if axis.x < 0:
        axis = -axis
    for sy in (-1, 1):
        along = axis if sy < 0 else -axis
        out += text_decal(B, f"Logo_TT_{'R' if sy < 0 else 'L'}", "RIDGE 29 DH", 0.018, white,
                          c, along, V((0, sy, 0)), frame, "Logos", shear=0.1)
    # head tube badge
    n = B.AX_N
    up = -B.AX_D
    along = up.cross(n)            # so that normal x along = up
    hc = (B.HT_TOP + B.HT_BOT) / 2
    out.append(_place(B, "Logo_HeadBadge", emblem_bm(0.024), white, hc, along, n, frame, "Logos", lift=0.0007,
                      cuts=4))
    out.append(_place(B, "Logo_HeadBadge_Peaks", emblem_inner_bm(0.024), copper, hc, along, n, frame, "Logos",
                      lift=0.0011, cuts=4))
    # chainstay (drive side)
    cs_c = B.P(0.235, 0.338, -0.056)
    cs_ax = (B.P(0.12, 0.345) - B.P(0.30, 0.338)).normalized() * -1
    out += text_decal(B, "Logo_CS", "TWIN-LINK 216", 0.013, white, cs_c, cs_ax, V((0, -1, 0)), swing, "Logos",
                      shear=0.1)
    # fork lowers: SUMMIT 38 on the outside of each leg, reading bottom to top
    legs_y = 0.079
    for sy in (-1, 1):
        c = B.leg(0.40) + V((0, sy * legs_y, 0))
        out += text_decal(B, f"Logo_Fork_{'R' if sy < 0 else 'L'}", "SUMMIT 38", 0.026, copper,
                          c, -B.AX_D, V((0, sy, 0)), lowers, "Logos", shadow_mat=None, lift=0.0006)
        c2 = B.leg(0.53) + V((0, sy * legs_y, 0))
        out += text_decal(B, f"Logo_Fork_Travel_{'R' if sy < 0 else 'L'}", "200mm", 0.012, white,
                          c2, -B.AX_D, V((0, sy, 0)), lowers, "Logos", shear=0.0)
    # shock: reservoir + body
    ax = (B.SU - B.SL).normalized()
    res_c = B.SU - ax * 0.040 + V((0.040, 0, 0.0)) - ax * 0.052
    out += text_decal(B, "Logo_Shock_Res", "VORTEX", 0.0135, white, res_c, -ax, V((0, -1, 0)), shock, "Logos",
                      shear=0.15, lift=0.0005)
    body_c = B.SU - ax * 0.062
    out += text_decal(B, "Logo_Shock_Body", "COIL 250x75", 0.0075, M["orange"], body_c, -ax, V((0, -1, 0)),
                      shock, "Logos", shear=0.0, lift=0.0005)
    return out
