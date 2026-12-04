"""Stage 2a — detailed body shell split into panels.

Run: blender --background --python scripts/03_body.py [-- --no-render] [-- --zebra]

* All-quad loft of the high-detail sections (support loops on every crease and
  on both sides of every panel cut), stations clustered at the panel cuts.
* Angular wheel arches cut out with a crisp inward lip.
* Faces are tagged per panel, each panel becomes its own object
  (Hood, Fender_FL/FR, Door_FL/FR/RL/RR, Quarter_RL/RR, Roof, Trunk,
  Bumper_Front/Rear, Side_Skirt_L/R, Cowl, Underbody_Floor) with 3-4 mm shut
  lines, a Solidify flange and Subdivision (1 viewport / 2 render).
* Glass: windshield, rear glass, door and quarter glass (5 mm thick).
"""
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

AX = (C.AXLE_Y_FRONT, C.AXLE_Y_REAR)
CY = C.CUT_Y
SEG = {n: i for i, n in enumerate(D.SEG_NAMES)}

# panels that cross the centre line get a Mirror modifier; the others are
# built for the left side (+X) and mirrored into a separate right object.
CENTRE_PANELS = {"Hood", "Roof", "Glass_Roof", "Trunk", "Bumper_Front", "Bumper_Rear", "Cowl", "Underbody_Floor",
                 "Glass_Windshield", "Glass_Rear"}
SIDE_PANELS = {"Fender_F": ("Fender_FL", "Fender_FR"), "Door_F": ("Door_FL", "Door_FR"),
               "Door_R": ("Door_RL", "Door_RR"), "Quarter_R": ("Quarter_RL", "Quarter_RR"),
               "Side_Skirt": ("Side_Skirt_L", "Side_Skirt_R"),
               "Glass_Door_F": ("Glass_Door_FL", "Glass_Door_FR"),
               "Glass_Door_R": ("Glass_Door_RL", "Glass_Door_RR"),
               "Glass_Quarter": ("Glass_Quarter_RL", "Glass_Quarter_RR"),
               "Pillar_B": ("Pillar_B_L", "Pillar_B_R"), "Pillar_C": ("Pillar_C_L", "Pillar_C_R")}
GLASS = {"Glass_Roof", "Glass_Windshield", "Glass_Rear", "Glass_Door_F", "Glass_Door_R", "Glass_Quarter"}
# material slot per panel face
M_PAINT, M_BLACK, M_PLASTIC, M_GLASS = 0, 1, 2, 3


def point_in_poly(p, poly):
    x, y = p
    inside = False
    for i in range(len(poly)):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % len(poly)]
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            inside = not inside
    return inside


def nearest_on_polyline(p, poly):
    best, bd = None, 1e9
    for a, b in zip(poly, poly[1:]):
        ab = (b[0] - a[0], b[1] - a[1])
        L2 = ab[0] ** 2 + ab[1] ** 2 or 1e-12
        t = max(0, min(1, ((p[0] - a[0]) * ab[0] + (p[1] - a[1]) * ab[1]) / L2))
        q = (a[0] + ab[0] * t, a[1] + ab[1] * t)
        if math.dist(p, q) < bd:
            best, bd = q, math.dist(p, q)
    return best


def arch_polygon(ay):
    return D.wheel_arch(ay) + [(ay + 0.475, -1.0), (ay - 0.475, -1.0)]


# ------------------------------------------------------------------ stations
def hd_stations():
    sp = C.STATION_SPACING_HD
    must = set()
    for y in CY.values():
        sg = C.SUPPORT_LOOP + C.PANEL_GAP / 2
        for d in (-0.024, -sg, 0.0, sg, 0.024):      # graded spacing around every cut
            must.add(round(y + d, 5))
    for ay in AX:
        for dy, _ in C.WHEEL_ARCH_SHAPE:
            must.add(round(ay + dy, 5))
    base = D.stations(spacing=sp, end_n=8)
    ys = sorted(set(round(y, 5) for y in base) | must)
    out = []
    for y in ys:
        if out and y - out[-1] < 0.0045:
            if y in must and out[-1] not in must:
                out[-1] = y
            continue
        if out and y not in must and any(abs(y - m) < 0.02 for m in must):
            continue
        out.append(y)
    return out


# ------------------------------------------------------------------ panel classification
def classify(yc, zc, seg, cab, local=99):
    """Return (panel, material slot) for a face at station-centre yc, height zc."""
    if seg == SEG["floor"]:
        return "Underbody_Floor", M_PLASTIC
    glass_zone = cab >= 0.5 and C.DLO_FRONT_Y < yc < C.DLO_REAR_Y
    if seg in (SEG["roof_side"], SEG["roof_mid"]):
        if yc < CY["hood_front"]:
            return "Bumper_Front", M_PAINT
        if yc < CY["cowl"]:
            return "Hood", M_PAINT
        if yc < CY["windshield_base"]:
            return "Cowl", M_PLASTIC
        if yc < CY["windshield_top"]:
            if seg == SEG["roof_side"] and local <= 1:
                return "Roof", M_BLACK        # A-pillar
            return "Glass_Windshield", M_GLASS
        if yc < CY["rear_glass_top"]:
            if seg == SEG["roof_mid"] and CY["roof_glass_front"] < yc < CY["roof_glass_rear"]:
                return "Glass_Roof", M_GLASS   # panoramic roof
            return "Roof", M_BLACK
        if yc < CY["trunk"]:
            if seg == SEG["roof_side"] and local <= 1:
                return "Roof", M_BLACK        # C-pillar inner rail
            return "Glass_Rear", M_GLASS
        return "Trunk", M_PAINT
    if seg in (SEG["glass_low"], SEG["glass_up"]):
        if yc < CY["hood_front"]:
            return "Bumper_Front", M_PAINT
        if glass_zone:
            if yc < CY["b_pillar_f"]:
                return "Glass_Door_F", M_GLASS
            if yc < CY["b_pillar_r"]:
                return "Pillar_B", M_BLACK
            if yc < CY["c_split_f"]:
                return "Glass_Door_R", M_GLASS
            if yc < CY["c_split_r"]:
                return "Pillar_C", M_BLACK
            return "Glass_Quarter", M_GLASS
        if yc < CY["cowl"]:
            return ("Hood", M_PAINT) if seg == SEG["glass_up"] else ("Fender_F", M_PAINT)
        if yc < CY["door_front"]:
            return "Fender_F", M_PAINT
        if yc < CY["b_pillar"]:
            return "Door_F", M_PAINT          # mirror-sail triangle
        if yc < CY["trunk"]:
            return "Quarter_R", M_PAINT
        return "Trunk", M_PAINT
    # body side: sill_bottom .. slab_belt
    lower = seg in (SEG["sill_bottom"], SEG["sill_blade"])
    if yc < CY["bumper_front"]:
        return "Bumper_Front", (M_PLASTIC if lower or zc < 0.33 else M_PAINT)
    if yc > CY["bumper_rear"]:
        if seg in (SEG["slab"], SEG["slab_belt"]) or zc > C.TRUNK_SPLIT_Z:
            return "Quarter_R", M_PAINT
        return "Bumper_Rear", (M_PLASTIC if lower or zc < 0.46 else M_PAINT)
    if lower:
        if AX[0] < yc < AX[1]:
            return "Side_Skirt", M_PLASTIC
        return ("Bumper_Front", M_PLASTIC) if yc < 0 else ("Bumper_Rear", M_PLASTIC)
    if yc < CY["door_front"]:
        return "Fender_F", M_PAINT
    if yc < CY["b_pillar"]:
        return "Door_F", M_PAINT
    if yc < CY["door_rear"]:
        return "Door_R", M_PAINT
    return "Quarter_R", M_PAINT


# ------------------------------------------------------------------ build
def build_shell():
    ys = hd_stations()
    data = [D.section_hd(y) for y in ys]
    segs = data[0][1]
    K = len(data[0][0]) - 1
    bm = bmesh.new()
    pl = bm.faces.layers.int.new("panel")
    V = [[bm.verts.new((x, y, z)) for (x, z) in pts] for y, (pts, _) in zip(ys, data)]
    ring_idx = {v: j for row in V for j, v in enumerate(row)}
    panels = []
    pid = {}

    def tag(f, name, mat):
        if name not in pid:
            pid[name] = len(panels)
            panels.append(name)
        f[pl] = pid[name]
        f.material_index = mat

    first = {}
    for j, sg in enumerate(segs):
        first.setdefault(sg, j)
    for i in range(len(ys) - 1):
        yc = 0.5 * (ys[i] + ys[i + 1])
        cab = D.cabin_factor(yc)
        for j in range(K):
            f = bm.faces.new((V[i][j], V[i][j + 1], V[i + 1][j + 1], V[i + 1][j]))
            zc = f.calc_center_median().z
            tag(f, *classify(yc, zc, segs[j], cab, j - first[segs[j]]))
    # ---- end caps (nose fascia / tail face): Coons patch with horizontal rows
    lastr = V[-1]
    j_split = next(j for j in range(K) if 0.5 * (lastr[j].co.z + lastr[j + 1].co.z) > C.TRUNK_SPLIT_Z)
    for f_ in bm.faces:
        if f_[pl] == pid.get("Bumper_Rear") or f_[pl] == pid.get("Quarter_R"):
            c_ = f_.calc_center_median()
            if c_.y > CY["bumper_rear"]:
                js = min(ring_idx[v_] for v_ in f_.verts)
                if segs[js] not in (SEG["slab"], SEG["slab_belt"]):
                    lower = segs[js] in (SEG["sill_bottom"], SEG["sill_blade"])
                    if js >= j_split:
                        tag(f_, "Quarter_R", M_PAINT)
                    else:
                        tag(f_, "Bumper_Rear", M_PLASTIC if lower or c_.z < 0.46 else M_PAINT)
    f_edges = first[SEG["sill_bottom"]]          # bottom boundary = floor segment
    t_idx = K - f_edges                          # top boundary = last f_edges edges
    for i, sign in ((0, -1.0), (len(ys) - 1, 1.0)):
        ring = V[i]
        y = ys[i]
        Bv = ring[:f_edges + 1]                  # centre -> floor edge
        Tv = ring[t_idx:][::-1]                  # centre top -> ...
        Rv = ring[f_edges:t_idx + 1]             # side, bottom -> top
        ns = len(Rv) - 1
        def pc(v):
            return Vector((v.co.x, v.co.z))
        z0, z1 = Rv[0].co.z, Rv[-1].co.z
        zb_, zt_ = ring[0].co.z, ring[K].co.z
        def cum(pts):
            acc = [0.0]
            for p_, q_ in zip(pts, pts[1:]):
                acc.append(acc[-1] + (q_ - p_).length)
            return [a_ / (acc[-1] or 1) for a_ in acc]
        # centre-line heights: follow the side rows but strictly increasing
        vR0 = cum([pc(v) for v in Rv])
        zmap, run = [], -1e9
        for j in range(ns + 1):
            run = max(run, (Rv[j].co.z - z0) / ((z1 - z0) or 1e-9))
            zmap.append(run)
        Lp = [Vector((0.0, zb_ + (zt_ - zb_) * (0.6 * zmap[j] + 0.4 * vR0[j]))) for j in range(ns + 1)]
        Lp[0], Lp[-1] = pc(ring[0]), pc(ring[K])
        uB, uT = cum([pc(v) for v in Bv]), cum([pc(v) for v in Tv])
        vR, vL = cum([pc(v) for v in Rv]), cum(Lp)
        grid = [[None] * (ns + 1) for _ in range(f_edges + 1)]
        for ii in range(f_edges + 1):
            grid[ii][0] = Bv[ii]
            grid[ii][ns] = Tv[ii]
        for jj in range(ns + 1):
            grid[f_edges][jj] = Rv[jj]
        P00, P10, P01, P11 = pc(Bv[0]), pc(Bv[-1]), pc(Tv[0]), pc(Tv[-1])
        for jj in range(1, ns):
            v_c = 0.5 * (vR[jj] + vL[jj])
            grid[0][jj] = bm.verts.new((0.0, y + sign * 0.012 * math.sin(math.pi * v_c), Lp[jj].y))
            for ii in range(1, f_edges):
                u = 0.5 * (uB[ii] + uT[ii])
                v = 0.5 * (vR[jj] + vL[jj])
                Bu = pc(Bv[ii]); Tu = pc(Tv[ii]); Lv = Lp[jj]; Rvv = pc(Rv[jj])
                P = ((1 - v) * Bu + v * Tu + (1 - u) * Lv + u * Rvv
                     - ((1 - u) * (1 - v) * P00 + u * (1 - v) * P10 + (1 - u) * v * P01 + u * v * P11))
                bulge = 0.012 * math.sin(math.pi * v) * math.cos(0.5 * math.pi * u)
                grid[ii][jj] = bm.verts.new((P.x, y + sign * bulge, P.y))
        for ii in range(f_edges):
            for jj in range(ns):
                q = (grid[ii][jj], grid[ii + 1][jj], grid[ii + 1][jj + 1], grid[ii][jj + 1])
                fc = bm.faces.new(q)
                zc = fc.calc_center_median().z
                if i == 0:
                    tag(fc, "Bumper_Front", M_PLASTIC if zc < 0.33 else M_PAINT)
                elif f_edges + jj >= j_split:
                    tag(fc, "Trunk", M_PAINT)
                else:
                    tag(fc, "Bumper_Rear", M_PLASTIC if zc < 0.46 else M_PAINT)

    # ---- wheel arches: delete faces under the arch line, then slide each
    # boundary vertex along its own station (constant y) onto the arch line.
    spans = [(ay, ay + C.WHEEL_ARCH_SHAPE[0][0], ay + C.WHEEL_ARCH_SHAPE[-1][0]) for ay in AX]
    def arch_z(y):
        for ay, y0, y1 in spans:
            if y0 - 1e-6 <= y <= y1 + 1e-6:
                pts = D.wheel_arch(ay, n_per=16)
                for (ya, za), (yb, zb) in zip(pts, pts[1:]):
                    if min(ya, yb) - 1e-9 <= y <= max(ya, yb) + 1e-9 and abs(yb - ya) > 1e-9:
                        return za + (zb - za) * (y - ya) / (yb - ya)
                return pts[0][1]
        return None
    cut = []
    for f in bm.faces:
        c = f.calc_center_median()
        if c.x < 0.60 or c.z > 1.0:
            continue
        za = arch_z(c.y)
        if za is not None and c.z < za:
            cut.append(f)
    bmesh.ops.delete(bm, geom=cut, context="FACES_ONLY")
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    for v in {v for e in bm.edges if e.is_boundary for v in e.verts if v.co.x > 0.72}:
        za = arch_z(v.co.y)
        if za is None:
            continue
        on_end = any(abs(v.co.y - y0) < 1e-4 or abs(v.co.y - y1) < 1e-4 for _, y0, y1 in spans)
        if on_end:
            continue                        # vertical arch side: keep the station column
        # only the lowest remaining vertex of the column sits on the boundary top
        v.co.z = za
    # crisp lip: tiny step (support) + deep return flange
    for depth in (0.004, 0.040):
        edges = [e for e in bm.edges if e.is_boundary and all(v.co.x > 0.66 for v in e.verts)
                 and abs(e.verts[0].co.x - e.verts[1].co.x) < 0.5 * e.calc_length()
                 and all(abs(v.co.y - min(AX, key=lambda a: abs(a - v.co.y))) < 0.62 for v in e.verts)]
        res = bmesh.ops.extrude_edge_only(bm, edges=edges)
        for v in [g for g in res["geom"] if isinstance(g, bmesh.types.BMVert)]:
            v.co.x -= depth
        for f in [g for g in res["geom"] if isinstance(g, bmesh.types.BMFace)]:
            # inherit the panel of the neighbouring face
            nb = [lf for e in f.edges for lf in e.link_faces if lf is not f]
            if nb:
                f[pl] = nb[0][pl]
            f.material_index = M_PLASTIC if depth > 0.01 else nb[0].material_index if nb else M_PAINT

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    roof = [f for f in bm.faces if f.calc_center_median().z > 1.45]
    if sum(f.normal.z for f in roof) < 0:
        bmesh.ops.reverse_faces(bm, faces=bm.faces)
    return bm, panels, pl


def shrink_boundary(bm, gap, centre):
    """Pull open borders back along the surface to form the shut lines."""
    moves = {}
    for v in bm.verts:
        if not v.is_boundary:
            continue
        on_plane = centre and abs(v.co.x) < 1e-4
        if on_plane:
            # only panel-border corners move (along the mirror plane)
            corner = any(e.is_boundary and abs(e.other_vert(v).co.x) > 1e-4 for e in v.link_edges)
            if not corner:
                continue
        c = Vector()
        for f in v.link_faces:
            c += f.calc_center_median()
        c /= max(1, len(v.link_faces))
        n = v.normal
        d = c - v.co
        d -= n * d.dot(n)
        if on_plane:
            d.x = 0.0
        if d.length > 1e-7:
            moves[v] = d.normalized() * gap
    for v, m in moves.items():
        v.co += m


def make_panel(bm_full, pl, pidx, name, centre, glass):
    bm = bm_full.copy()
    lay = bm.faces.layers.int["panel"]
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if f[lay] != pidx], context="FACES")
    if not bm.faces:
        bm.free()
        return None
    if not glass:
        shrink_boundary(bm, C.PANEL_GAP / 2, centre)
    else:
        shrink_boundary(bm, 0.002, centre)
    col = U.collection("Body")
    ob = U.mesh_object(name, col, bm=bm)
    bm.free()
    return ob


def finish_panel(ob, centre, glass, mats):
    for m in mats:
        ob.data.materials.append(m)
    mods = ob.modifiers
    if centre:
        m = mods.new("Mirror", "MIRROR")
        m.use_axis[0] = True
        m.use_clip = True
        m.use_mirror_merge = True
        m.merge_threshold = 0.0005
    s = mods.new("Subdivision", "SUBSURF")
    s.levels = C.SUBDIV_VIEWPORT
    s.render_levels = C.SUBDIV_RENDER
    s.boundary_smooth = "PRESERVE_CORNERS"
    so = mods.new("Solidify", "SOLIDIFY")
    so.thickness = C.GLASS_THICKNESS if glass else C.PANEL_THICKNESS
    so.offset = -1.0
    so.use_even_offset = True
    so.use_rim = True
    so.use_quality_normals = False
    so.thickness_clamp = 1.0
    so.use_thickness_angle_clamp = True
    if not glass:
        so.material_offset_rim = 0
    U.shade_smooth(ob, 30)


def mirror_copy(ob, new_name):
    """Real mirrored object for the right-hand side (separate, own pivot)."""
    U.remove_object(new_name)
    me = ob.data.copy()
    me.name = new_name
    bm = bmesh.new()
    bm.from_mesh(me)
    for v in bm.verts:
        v.co.x = -v.co.x
    bmesh.ops.reverse_faces(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    nob = bpy.data.objects.new(new_name, me)
    for c in ob.users_collection:
        c.objects.link(nob)
    for m in ob.modifiers:
        nm = nob.modifiers.new(m.name, m.type)
        for attr in ("levels", "render_levels", "boundary_smooth", "thickness", "offset", "use_even_offset",
                     "use_rim", "use_quality_normals", "thickness_clamp", "use_thickness_angle_clamp"):
            if hasattr(m, attr):
                setattr(nm, attr, getattr(m, attr))
    return nob


def materials():
    paint = U.simple_material("Paint_Body", C.PAINT_COLORS[C.PAINT_DEFAULT], 0.9, 0.3, coat=1.0)
    black = U.simple_material("Paint_Black_Gloss", (0.004, 0.004, 0.005), 0.0, 0.06, coat=1.0)
    plastic = U.simple_material("Plastic_Black_Matte", (0.016, 0.016, 0.018), 0.0, 0.65)
    glass = U.simple_material("Glass_Tinted", (0.05, 0.06, 0.065), 0.0, 0.02, transmission=1.0, alpha=0.55)
    glass.node_tree.nodes["Principled BSDF"].inputs["IOR"].default_value = 1.5
    return [paint, black, plastic, glass]


def set_pivots():
    """Door pivots at the front hinge line, hood at the cowl, trunk at the roof edge."""
    def set_origin(ob, p):
        p = Vector(p)
        mw = ob.matrix_world.copy()
        ob.data.transform(__import__("mathutils").Matrix.Translation(-(mw.inverted() @ p)))
        ob.location = p
    piv = {
        "Hood": (0.0, CY["cowl"] - 0.03, D.top_z(CY["cowl"]) - 0.02),
        "Trunk": (0.0, CY["trunk"] + 0.01, D.top_z(CY["trunk"]) - 0.01),
    }
    for side, sx in (("L", 1), ("R", -1)):
        hx = sx * (D.half_width(CY["door_front"]) - 0.06)
        piv[f"Door_F{side}"] = (hx, CY["door_front"] + 0.03, 0.72)
        piv[f"Glass_Door_F{side}"] = piv[f"Door_F{side}"]
        hx2 = sx * (D.half_width(CY["b_pillar"]) - 0.06)
        piv[f"Door_R{side}"] = (hx2, CY["b_pillar"] + 0.03, 0.74)
        piv[f"Glass_Door_R{side}"] = piv[f"Door_R{side}"]
    for name, p in piv.items():
        ob = bpy.data.objects.get(name)
        if ob:
            set_origin(ob, p)


def zebra_material():
    mat = bpy.data.materials.get("Zebra") or bpy.data.materials.new("Zebra")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    mul = nt.nodes.new("ShaderNodeMath")
    mul.operation = "MULTIPLY"
    mul.inputs[1].default_value = 40.0
    sin = nt.nodes.new("ShaderNodeMath")
    sin.operation = "SINE"
    gt = nt.nodes.new("ShaderNodeMath")
    gt.operation = "GREATER_THAN"
    gt.inputs[1].default_value = 0.0
    em = nt.nodes.new("ShaderNodeEmission")
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(tc.outputs["Reflection"], sep.inputs[0])
    nt.links.new(sep.outputs["Z"], mul.inputs[0])
    nt.links.new(mul.outputs[0], sin.inputs[0])
    nt.links.new(sin.outputs[0], gt.inputs[0])
    nt.links.new(gt.outputs[0], em.inputs["Color"])
    nt.links.new(em.outputs[0], out.inputs[0])
    return mat


def zebra_previews(objs):
    z = zebra_material()
    saved = {}
    for ob in objs:
        saved[ob.name] = [s.material for s in ob.material_slots]
        for s in ob.material_slots:
            s.material = z
    U.render_previews("stage2_zebra", views=["front34", "rear34", "nose", "tail"])
    for ob in objs:
        for s, m in zip(ob.material_slots, saved[ob.name]):
            s.material = m


def main():
    U.open_or_new()
    col = U.collection("Body")
    U.clear_collection(col)
    # hide blockout body, keep wheel stand-ins until stage 3
    bb = bpy.data.objects.get("Body_Blockout")
    if bb:
        bb.hide_render = True
        bb.hide_viewport = True
    for n in list(bpy.data.objects.keys()):
        if n.startswith("Wheel_Arch_Liner_"):
            bpy.data.objects[n].hide_render = True
            bpy.data.objects[n].hide_viewport = True
    bm, panels, pl = build_shell()
    mats = materials()
    made = []
    for pidx, name in enumerate(panels):
        centre = name in CENTRE_PANELS
        glass = name in GLASS
        out_name = SIDE_PANELS[name][0] if name in SIDE_PANELS else name
        ob = make_panel(bm, pl, pidx, out_name, centre, glass)
        if ob is None:
            continue
        finish_panel(ob, centre, glass, mats)
        made.append(ob)
        if name in SIDE_PANELS:
            made.append(mirror_copy(ob, SIDE_PANELS[name][1]))
    bm.free()
    set_pivots()
    tris = 0
    dg = bpy.context.evaluated_depsgraph_get()
    for ob in made:
        ev = ob.evaluated_get(dg)
        me = ev.to_mesh()
        me.calc_loop_triangles()
        tris += len(me.loop_triangles)
        ev.to_mesh_clear()
    print("PANELS:", sorted(o.name for o in made))
    print("BODY TRIS (viewport subdiv %d): %d" % (C.SUBDIV_VIEWPORT, tris))
    U.save()
    if "--zebra" in sys.argv:
        zebra_previews([o for o in made if not o.name.startswith("Glass")])
    if "--no-render" not in sys.argv:
        U.render_previews("stage2a")
    U.save()


if __name__ == "__main__":
    main()
