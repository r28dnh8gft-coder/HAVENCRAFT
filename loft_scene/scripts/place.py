"""Assemble assets into the room (positions in meters, rotations in degrees)."""
import bpy
import math
from mathutils import Vector
import common as C
import shapes as S
import lighting

R = math.radians


def inst(src, name, loc, rz=0.0, coll=None, rx=0.0, ry=0.0):
    ob = bpy.data.objects.new(name, src.data)
    C.link(ob, coll)
    ob.location = loc
    ob.rotation_euler = (R(rx), R(ry), R(rz))
    for k in src.keys():
        ob[k] = src[k]
    ob['source_asset'] = src.name
    return ob


def put(ob, loc, rz=0.0, coll=None, rx=0.0, ry=0.0):
    C.link(ob, coll)
    ob.location = loc
    ob.rotation_euler = (R(rx), R(ry), R(rz))
    ob['source_asset'] = ob.name
    return ob


def seat_pillow(p, sofa, tilts=range(80, 55, -2), tol=0.003):
    """Find a resting pose where the pillow stands ON the seat and its top
    LEANS on the back cushion.  For each lean angle: binary-search the depth
    (y) for the furthest-back vertical drop that still lands on the seat, then
    measure the gap between pillow top and backrest.  First angle with both
    gaps <= tol wins (otherwise the best one found)."""
    import math
    vl = bpy.context.view_layer
    tree = S.bvh_of(sofa)
    rz = p.rotation_euler.z

    def hit():
        vl.update()
        return bool(S.bvh_of(p).overlap(tree))

    def drop_from(y, ztop=1.3):
        p.location.y = y
        lo, hi = 0.0, None
        d = 0.0
        while d < 1.25:
            d += 0.01
            p.location.z = ztop - d
            if hit():
                hi = d
                break
            lo = d
        if hi is None:
            return False
        for _ in range(9):
            mid = (lo + hi) / 2
            p.location.z = ztop - mid
            if hit():
                hi = mid
            else:
                lo = mid
        p.location.z = ztop - lo + 0.0002
        vl.update()
        return True

    def gaps():
        mw = p.matrix_world
        vs = [mw @ v.co for v in p.data.vertices]
        zmin = min(v.z for v in vs)
        zmax = max(v.z for v in vs)
        bot = [v for v in vs if v.z < zmin + 0.01]
        cy = sum(v.y for v in vs) / len(vs)
        top = [v for v in vs if v.z > zmax - 0.12 and v.y > cy]
        gs = min(tree.find_nearest(v)[3] for v in bot)
        gb = min(tree.find_nearest(v)[3] for v in top[::3]) if top else 9.0
        return gs, gb

    best = None
    for t in tilts:
        p.rotation_euler = (math.radians(t), 0, rz)
        lo, hi = 4.3, 4.95
        drop_from(lo)
        if gaps()[0] > 0.0015:
            continue
        for _ in range(11):
            mid = (lo + hi) / 2
            drop_from(mid)
            if gaps()[0] <= 0.0015:
                lo = mid
            else:
                hi = mid
        drop_from(lo)
        gs, gb = gaps()
        score = gs + gb
        if best is None or score < best[0]:
            best = (score, t, lo, p.location.z, gs, gb)
        if gs <= tol and gb <= tol:
            break
    _, t, y, z, gs, gb = best
    p.rotation_euler = (math.radians(t), 0, rz)
    p.location.y, p.location.z = y, z
    vl.update()
    print(f"PILLOW {p.name}: tilt={t} y={y:.3f} seat_gap={gs*1000:.1f}mm back_gap={gb*1000:.1f}mm")
    return gs, gb


def place_all(M, A):
    sc = C.collection("Scene_Furniture")
    room = bpy.data.collections["Room"]
    floor = bpy.data.objects["SM_Floor_OakPlanks"]
    walls = bpy.data.objects["SM_Room_Walls"]
    vl = bpy.context.view_layer

    def drop(ob, supports, start_up=0.03, maxd=0.2):
        ob.location.z += start_up
        vl.update()
        ok = S.settle(ob, (0, 0, -1), supports, max_dist=maxd, step=0.004, gap=0.0003)
        if not ok:
            print("WARN: drop did not touch for", ob.name)
        return ok

    # rugs (lie on the floor)
    rl = put(A['rug_l'], (3.05, 3.05, 0.0), 0, sc)
    rd = put(A['rug_d'], (6.3, 3.9, 0.0), 0, sc)
    # living
    sofa = put(A['sofa'], (2.1, 4.325, 0.0), 0, sc)
    ct = put(A['coffee'], (2.45, 3.35, 0.012), 0, sc)
    arm = put(A['armchair'], (3.95, 3.0, 0.012), -105, sc)
    bl = put(A['blanket'], (3.95, 3.0, 0.012), -105, sc)
    st = put(A['side'], (3.95, 4.55, 0.0), 0, sc)
    fl = put(A['floorlamp'], (4.3, 5.05, 0.0), 0, sc)
    tvu = put(A['tvunit'], (2.45, 0.228, 0.0), 180, sc)
    tv = put(A['tv'], (2.45, 0.26, 0.506), 180, sc)
    bs = put(A['bookshelf'], (0.186, 1.5, 0.0), 90, sc)
    pl = put(A['plant_l'], (4.95, 5.3, 0.0), 20, sc)
    ps = put(A['plant_s'], (0.33, 0.42, 0.0), 0, sc)
    # dining
    dt = put(A['dining'], (6.3, 3.9, 0.012), 0, sc)
    chairs = []
    for i, (x, y, rz) in enumerate(((5.85, 3.27, 180 + 3), (6.75, 3.29, 180 - 2), (5.85, 4.52, -2), (6.76, 4.5, 4))):
        if i == 0:
            chairs.append(put(A['chair'], (x, y, 0.012), rz, sc))
        else:
            chairs.append(inst(A['chair'], f"SM_DiningChair.{i:03d}", (x, y, 0.012), rz, sc))
    pz = C.bbox_world(walls)[1].z  # unused, ceiling height from room module
    import room as RM
    ph = A['pendant'].dimensions.z
    pend = [put(A['pendant'], (5.85, 3.9, RM.H - ph), 0, sc),
            inst(A['pendant'], "SM_PendantLight.001", (6.75, 3.9, RM.H - ph), 0, sc)]
    con = put(A['console'], (7.796, 2.5, 0.0), -90, sc)
    # walls: art + curtains
    artA = put(A['art_a'], (7.975, 2.5, 1.22), -90, sc)
    artB = put(A['art_b'], (0.03, 3.95, 1.25), 90, sc)
    artC = put(A['art_c'], (0.03, 4.7, 1.25), 90, sc)
    ch = A['curtain'].dimensions.z
    curL = put(A['curtain'], (0.52, 5.70, RM.H - ch), 0, sc)
    curR = inst(A['curtain'], "SM_Curtain.001", (7.48, 5.70, RM.H - ch), 0, sc)
    vl.update()
    # contact with the wall for wall-mounted art
    for a, d in ((artA, (1, 0, 0)), (artB, (-1, 0, 0)), (artC, (-1, 0, 0))):
        S.settle(a, d, [walls], max_dist=0.08, step=0.003, gap=0.0005)

    # drop everything onto what supports it
    drop(rl, [floor], 0.01)
    drop(rd, [floor], 0.01)
    for ob in (sofa, st, fl, bs, pl, ps, con, tvu):
        drop(ob, [floor])
    for ob in (ct, arm, dt):
        drop(ob, [rl, rd, floor])
    bl.location = arm.location.copy()
    for c in chairs:
        drop(c, [rd, floor])
    drop(tv, [tvu])

    # pillows on the sofa: drop onto the seat, then slide back until they lean
    # on the back cushions while staying in contact with the seat
    pils = []
    for key, (x, rz, tilt) in (('pillow_c', (1.0, 8, 70)), ('pillow_a', (2.55, -6, 72)),
                               ('pillow_b', (3.08, 10, 68))):
        p = put(A[key], (x, 4.45, 0.95), rz, sc, rx=tilt)
        seat_pillow(p, sofa)
        pils.append(p)

    # decor on surfaces
    dec = []
    dec.append((put(A['books'], (2.2, 3.4, 0.5), 12, sc), ct))
    dec.append((put(A['vase_r'], (2.75, 3.3, 0.5), 0, sc), ct))
    dec.append((put(A['vase_t'], (7.83, 2.02, 0.95), 0, sc), con))
    dec.append((put(A['bowl'], (7.80, 2.72, 0.95), 0, sc), con))
    dec.append((put(A['candle'], (6.42, 3.88, 0.95), 0, sc), dt))
    cdl2 = inst(A['candle'], "SM_Candle_Brass.001", (6.22, 3.95, 0.95), 0, sc)
    dec.append((cdl2, dt))
    vl.update()
    for ob, sup in dec:
        drop(ob, [sup], 0.0, 0.6)

    # practical lights in the lamps
    lc = bpy.data.collections["Lights"]
    lighting.light("LGT_FloorLamp", 'POINT', (fl.location.x, fl.location.y, 1.49), energy=35,
                   color=(1.0, 0.72, 0.45), size=0.03, coll=lc)
    for i, p in enumerate(pend):
        lighting.light(f"LGT_Pendant_{i}", 'POINT', (p.location.x, p.location.y, p.location.z + 0.085), energy=30,
                       color=(1.0, 0.72, 0.45), size=0.04, coll=lc)
    # hide the source collection from render (sources were moved into the scene)
    src = bpy.data.collections.get("Assets_src")
    if src:
        for o in list(src.objects):
            pass
    return sc
