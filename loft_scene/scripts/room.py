"""Room architecture: walls, ceiling, oak plank floor, baseboards, door, glass wall."""
import bpy
import bmesh
import math
from mathutils import Vector
import common as C

W, D, H = 8.0, 6.0, 3.2      # interior width (x), depth (y), height (z)
T = 0.2                      # wall thickness
DOOR_Y0, DOOR_Y1, DOOR_H = 0.45, 1.35, 2.15
GLASS_Y = 5.88               # inner face of glass wall frame zone


def build_walls(M, coll):
    parts = []
    def wb(name, x0, x1, y0, y1, z0, z1):
        ob = C.box(name, (x1 - x0, y1 - y0, z1 - z0), ((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2),
                   bevel=0, mat=M['concrete'], coll=coll)
        parts.append(ob)
    wb("wl", -T, 0, -T, D + 0.6, 0, H)                          # left
    wb("wf", 0, W, -T, 0, 0, H)                                 # front
    wb("wr1", W, W + T, -T, DOOR_Y0, 0, H)                      # right, before door
    wb("wr2", W, W + T, DOOR_Y1, D + 0.6, 0, H)                 # right, after door
    wb("wr3", W, W + T, DOOR_Y0, DOOR_Y1, DOOR_H, H)            # lintel
    walls = C.join(parts, "SM_Room_Walls", coll)
    C.clean_mesh(walls)
    C.uv_world_box(walls, tile=2.0)
    ceil = C.box("SM_Room_Ceiling", (W + 2 * T, D + 0.6 + T, 0.2), (W / 2, (D + 0.6 - T) / 2, H + 0.1),
                 bevel=0, mat=M['concrete_ceil'], coll=coll)
    C.apply_transform(ceil)
    C.uv_world_box(ceil, tile=2.0, offset=(0.31, 0.17))
    # drop faces nobody can ever see (outside / top) to keep it game friendly
    for ob in (walls,):
        C.mark_sharp_by_angle(ob, 30)
    return walls, ceil


def build_floor(M, coll, seed=7):
    r = C.rng(seed)
    pw, gap, th, tile = 0.19, 0.0006, 0.014, 2.4
    bm = bmesh.new()
    uvl = bm.loops.layers.uv.new("UVMap")
    ncol = math.ceil(W / pw)
    count = 0
    for ci in range(ncol):
        x0 = ci * pw
        x1 = min(W, x0 + pw) - gap
        y = 0.0
        first = True
        while y < D - 1e-4:
            L = r.uniform(0.35, 2.1) if first else r.uniform(1.2, 2.2)
            first = False
            y1 = min(D, y + L)
            if D - y1 < 0.25:          # avoid tiny slivers at the end
                y1 = D
            sub = bm_plank(x0, x1, y, y1 - gap if y1 < D else y1, th)
            u0 = r.uniform(0, 1 - (y1 - y) / tile - 0.01)
            v0 = r.uniform(0, 1 - pw / tile - 0.01)
            flip = r.random() < 0.5
            # copy into big bmesh with uv
            vmap = {}
            for v in sub.verts:
                vmap[v] = bm.verts.new(v.co)
            for f in sub.faces:
                nf = bm.faces.new([vmap[v] for v in f.verts])
                for l in nf.loops:
                    c = l.vert.co
                    uu = (c.y - y) / tile
                    vv = (c.x - x0) / tile
                    if flip:
                        uu = (y1 - y) / tile - uu
                    l[uvl].uv = (u0 + uu, v0 + vv)
            sub.free()
            count += 1
            y = y1
    ob = C.mesh_obj("SM_Floor_OakPlanks", bm, coll)
    ob.data.materials.append(M['floor_oak'])
    C.mark_sharp_by_angle(ob, 40)
    print("floor planks:", count)
    return ob


def bm_plank(x0, x1, y0, y1, th, bev=0.0016):
    bm = C.bm_box(x1 - x0, y1 - y0, th, ((x0 + x1) / 2, (y0 + y1) / 2, -th / 2))
    top = [e for e in bm.edges if all(abs(v.co.z) < 1e-6 for v in e.verts)]
    bmesh.ops.bevel(bm, geom=top, offset=bev, segments=2, affect='EDGES', profile=0.5,
                    clamp_overlap=True)
    bottom = [f for f in bm.faces if f.normal.z < -0.9]
    bmesh.ops.delete(bm, geom=bottom, context='FACES')
    return bm


def build_baseboards(M, coll):
    h, t = 0.08, 0.012
    m = M['black_steel']
    parts = [
        C.box("bb_f", (W, t, h), (W / 2, t / 2, h / 2), 0.0025, 2, m, coll),
        C.box("bb_l", (t, GLASS_Y - t, h), (t / 2, t + (GLASS_Y - t) / 2, h / 2), 0.0025, 2, m, coll),
        C.box("bb_r1", (t, DOOR_Y0 - 0.07 - t, h), (W - t / 2, t + (DOOR_Y0 - 0.07 - t) / 2, h / 2), 0.0025, 2, m, coll),
        C.box("bb_r2", (t, GLASS_Y - DOOR_Y1 - 0.07, h), (W - t / 2, DOOR_Y1 + 0.07 + (GLASS_Y - DOOR_Y1 - 0.07) / 2, h / 2),
              0.0025, 2, m, coll),
    ]
    ob = C.join(parts, "SM_Baseboards", coll)
    C.clean_mesh(ob, merge=1e-6)
    C.smart_uv(ob)
    return ob


def build_door(M, coll):
    """Flush oak door with black steel frame, set into the right wall opening."""
    parts = []
    fw, cas, ct = 0.04, 0.07, 0.015
    k = M['black_steel']
    yc = (DOOR_Y0 + DOOR_Y1) / 2
    # jambs inside the opening (full wall depth)
    parts.append(C.box("jl", (T, fw, DOOR_H), (W + T / 2, DOOR_Y0 + fw / 2, DOOR_H / 2), 0.002, 2, k, coll))
    parts.append(C.box("jr", (T, fw, DOOR_H), (W + T / 2, DOOR_Y1 - fw / 2, DOOR_H / 2), 0.002, 2, k, coll))
    parts.append(C.box("jh", (T, DOOR_Y1 - DOOR_Y0 - 2 * fw, fw), (W + T / 2, yc, DOOR_H - fw / 2), 0.002, 2, k, coll))
    # interior casing (architrave)
    parts.append(C.box("cl", (ct, cas, DOOR_H + cas), (W - ct / 2, DOOR_Y0 - cas / 2, (DOOR_H + cas) / 2), 0.003, 2, k, coll))
    parts.append(C.box("cr", (ct, cas, DOOR_H + cas), (W - ct / 2, DOOR_Y1 + cas / 2, (DOOR_H + cas) / 2), 0.003, 2, k, coll))
    parts.append(C.box("ch", (ct, DOOR_Y1 - DOOR_Y0, cas), (W - ct / 2, yc, DOOR_H + cas / 2), 0.003, 2, k, coll))
    # stop strip
    parts.append(C.box("st", (0.012, DOOR_Y1 - DOOR_Y0 - 2 * fw, 0.012), (W + 0.15, yc, DOOR_H - fw - 0.006), 0.001, 1, k, coll))
    # leaf
    lg = 0.003
    lw = DOOR_Y1 - DOOR_Y0 - 2 * fw - 2 * lg
    lh = DOOR_H - fw - lg - 0.008
    lx = W + 0.065
    leaf = C.box("leaf", (0.04, lw, lh), (lx + 0.02, yc, 0.008 + lh / 2), 0.0025, 3, M['oak_z'], coll)
    parts.append(leaf)
    # lever handle on the room side (hinges on DOOR_Y0 side)
    hy = DOOR_Y1 - fw - 0.07
    m = M['black_metal']
    rose = C.cylinder("rose", 0.026, 0.012, (0, 0, 0), 32, 0.002, 2, m, coll)
    rose.rotation_euler = (0, -math.pi / 2, 0)
    rose.location = (lx, hy, 1.02)
    parts.append(rose)
    neck = C.cylinder("neck", 0.009, 0.05, (0, 0, 0), 16, 0.0, 1, m, coll)
    neck.rotation_euler = (0, -math.pi / 2, 0)
    neck.location = (lx - 0.012, hy, 1.02)
    parts.append(neck)
    lever = C.box("lever", (0.018, 0.13, 0.016), (lx - 0.058, hy - 0.06, 1.02), 0.006, 3, m, coll)
    parts.append(lever)
    for z in (0.25, 1.05, 1.9):
        hg = C.cylinder("hinge", 0.008, 0.1, (lx - 0.002, DOOR_Y0 + fw + 0.001, z), 16, 0.0015, 2, m, coll)
        parts.append(hg)
    # keyhole rose
    kr = C.cylinder("kr", 0.02, 0.008, (0, 0, 0), 24, 0.0015, 2, m, coll)
    kr.rotation_euler = (0, -math.pi / 2, 0)
    kr.location = (lx, hy, 0.88)
    parts.append(kr)
    ob = C.join(parts, "SM_Door", coll)
    C.clean_mesh(ob)
    import furniture
    furniture.fix_ngons(ob)
    C.mark_sharp_by_angle(ob, 35)
    C.origin_to_base(ob)
    C.smart_uv(ob)
    return ob


def build_glass_wall(M, coll):
    """Floor-to-ceiling steel framed glass wall with interior fins."""
    parts = []
    k = M['black_steel']
    yf, yb = 5.92, 6.0            # frame depth zone
    fin_d = 0.12
    bay = 1.0
    mw = 0.05
    sill = 0.06
    tz = 2.45                     # transom height
    th = 0.05
    parts.append(C.box("sill", (W, yb - yf, sill), (W / 2, (yf + yb) / 2, sill / 2), 0.003, 2, k, coll))
    parts.append(C.box("head", (W, yb - yf, sill), (W / 2, (yf + yb) / 2, H - sill / 2), 0.003, 2, k, coll))
    nb = int(W / bay)
    for i in range(nb + 1):
        x = i * bay
        w = mw / 2 if i in (0, nb) else mw
        xc = x + w / 2 if i == 0 else (x - w / 2 if i == nb else x)
        parts.append(C.box(f"mul{i}", (w, yb - yf, H - 2 * sill), (xc, (yf + yb) / 2, H / 2), 0.002, 2, k, coll))
        if 0 < i < nb:
            parts.append(C.box(f"fin{i}", (0.016, fin_d, H - 2 * sill), (x, yf - fin_d / 2, H / 2), 0.002, 2, k, coll))
    for i in range(nb):
        x0 = i * bay + (mw / 2 if True else 0)
        x1 = (i + 1) * bay - mw / 2
        x0 = i * bay + (mw / 2 if i > 0 else mw / 2)
        x1 = (i + 1) * bay - (mw / 2 if i < nb - 1 else mw / 2)
        parts.append(C.box(f"tr{i}", (x1 - x0, yb - yf, th), ((x0 + x1) / 2, (yf + yb) / 2, tz), 0.002, 2, k, coll))
    frame = C.join(parts, "glasswall_frame_tmp", coll)
    # glass panes as separate material slot in same asset
    gparts = []
    for i in range(nb):
        x0 = i * bay + mw / 2
        x1 = (i + 1) * bay - mw / 2
        for z0, z1 in ((sill, tz - th / 2), (tz + th / 2, H - sill)):
            gparts.append(C.box(f"g{i}_{z0}", (x1 - x0, 0.01, z1 - z0), ((x0 + x1) / 2, 5.965, (z0 + z1) / 2),
                                0, 1, M['glass'], coll))
    glass = C.join(gparts, "glass_tmp", coll)
    ob = C.join([frame, glass], "SM_GlassWall", coll)
    C.clean_mesh(ob)
    C.mark_sharp_by_angle(ob, 35)
    C.origin_to_base(ob)
    C.smart_uv(ob)
    return ob


def build_exterior(M, coll):
    """Simple exterior so the glass does not look into the void (not an asset)."""
    terr = C.box("ENV_Terrace", (14, 6, 0.1), (W / 2, D + 3.2, -0.05), 0, 1,
                 M['concrete_ceil'], coll)
    C.apply_transform(terr)
    C.uv_world_box(terr, 2.0)
    par = C.box("ENV_Parapet", (14, 0.25, 1.05), (W / 2, D + 6.0, 0.525), 0.01, 2, M['concrete'], coll)
    C.apply_transform(par)
    C.apply_mods(par)
    C.uv_world_box(par, 2.0)
    return [terr, par]


def build(M):
    coll = C.collection("Room")
    out = {}
    out['walls'], out['ceiling'] = build_walls(M, coll)
    out['floor'] = build_floor(M, coll)
    out['baseboards'] = build_baseboards(M, coll)
    out['door'] = build_door(M, coll)
    out['glasswall'] = build_glass_wall(M, coll)
    env = C.collection("Environment")
    build_exterior(M, env)
    return out
