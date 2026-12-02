"""Scripted scene QA:
  1. no two assets intersect (penetration deeper than TOL)
  2. every asset rests on the floor / a surface / a wall / the ceiling
  3. per-asset mesh hygiene: applied scale, n-gons, duplicate verts, normals
Usage: python checks.py <blend> [report.txt]
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy
import bmesh
from mathutils import Vector
from mathutils.bvhtree import BVHTree

TOL = 0.0008      # contact tolerance (m): surfaces may touch, not penetrate
SUPPORT = 0.004   # max gap to count as "resting on"

WALL_MOUNTED = ("SM_FramedArt",)
CEILING = ("SM_PendantLight", "SM_Curtain")
DRAPED = ("SM_Blanket", "SM_ThrowPillow")   # contact anywhere counts
ROOM = ("SM_Room_Walls", "SM_Room_Ceiling", "SM_Floor_OakPlanks", "SM_Baseboards", "SM_Door", "SM_GlassWall")


def world_mesh(ob, shrink=0.0):
    dg = bpy.context.evaluated_depsgraph_get()
    ev = ob.evaluated_get(dg)
    me = ev.to_mesh()
    bm = bmesh.new()
    bm.from_mesh(me)
    ev.to_mesh_clear()
    bm.transform(ob.matrix_world)
    bm.normal_update()
    if shrink:
        for v in bm.verts:
            v.co -= v.normal * shrink
    return bm


def bvh(ob, shrink=0.0):
    bm = world_mesh(ob, shrink)
    t = BVHTree.FromBMesh(bm)
    bm.free()
    return t


def aabb(ob):
    mw = ob.matrix_world
    pts = [mw @ Vector(c) for c in ob.bound_box]
    return (Vector([min(p[i] for p in pts) for i in range(3)]), Vector([max(p[i] for p in pts) for i in range(3)]))


def hygiene(ob):
    me = ob.data
    bm = bmesh.new()
    bm.from_mesh(me)
    ngons = sum(1 for f in bm.faces if len(f.verts) > 4)
    tris = sum(len(f.verts) - 2 for f in bm.faces)
    # duplicates
    before = len(bm.verts)
    res = bmesh.ops.find_doubles(bm, verts=bm.verts, dist=1e-6)
    dups = len(res['targetmap'])
    # inverted normals: compare with recalculated
    flipped = 0
    ref = [f.normal.copy() for f in bm.faces]
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    for f, n in zip(bm.faces, ref):
        if f.normal.dot(n) < 0:
            flipped += 1
    bm.free()
    sc = ob.scale
    return dict(tris=tris, ngons=ngons, dups=dups, flipped=flipped,
                scale_ok=all(abs(s - 1) < 1e-6 for s in sc))


def main(blend, report):
    bpy.ops.wm.open_mainfile(filepath=blend)
    obs = [o for o in bpy.context.scene.objects if o.type == 'MESH' and o.name.startswith("SM_")
           and not o.hide_render]
    lines = []
    P = lambda s: (print(s), lines.append(s))
    P(f"Objects checked: {len(obs)}")
    # ---- 1. intersections
    trees = {o.name: bvh(o, TOL) for o in obs}
    boxes = {o.name: aabb(o) for o in obs}
    bad = []
    for i, a in enumerate(obs):
        for b in obs[i + 1:]:
            (a0, a1), (b0, b1) = boxes[a.name], boxes[b.name]
            if any(a1[k] < b0[k] or b1[k] < a0[k] for k in range(3)):
                continue
            pairs = trees[a.name].overlap(trees[b.name])
            if pairs:
                bad.append((a.name, b.name, len(pairs)))
    P("\n[1] INTERSECTIONS (penetration > %.1f mm)" % (TOL * 1000))
    if not bad:
        P("  PASS - no intersecting assets")
    for a, b, n in bad:
        P(f"  FAIL {a} x {b}: {n} triangle pairs")
    # ---- 2. support
    P("\n[2] SUPPORT (every asset rests on something, gap <= %.0f mm)" % (SUPPORT * 1000))
    full = {o.name: bvh(o) for o in obs}
    fails = 0
    for o in obs:
        if o.name.split(".")[0] in ROOM:
            continue
        bm = world_mesh(o)
        if o.name.startswith(DRAPED):
            best, hit_name = None, None
            for n, t in full.items():
                if n == o.name:
                    continue
                for v in list(bm.verts)[::7]:
                    h = t.find_nearest(v.co, 0.05)
                    if h[0] is not None and (best is None or h[3] < best):
                        best, hit_name = h[3], n
            bm.free()
            ok = best is not None and best <= SUPPORT * 3
            fails += 0 if ok else 1
            P(f"  {'PASS' if ok else 'FAIL'} {o.name:28s} draped  on {hit_name}  gap={'%.1f mm' % (best * 1000) if best is not None else 'none'}")
            continue
        if o.name.startswith(WALL_MOUNTED):
            # cast from the back toward the wall along the asset's +Y (local back)
            d = (o.matrix_world.to_3x3() @ Vector((0, 1, 0))).normalized()
            ext = max(v.co.dot(d) for v in bm.verts)
            cand = [v.co for v in bm.verts if v.co.dot(d) > ext - 0.001]
            kind = "wall"
        elif o.name.startswith(CEILING):
            d = Vector((0, 0, 1))
            ext = max(v.co.z for v in bm.verts)
            cand = [v.co for v in bm.verts if v.co.z > ext - 0.001]
            kind = "ceiling"
        else:
            d = Vector((0, 0, -1))
            ext = min(v.co.z for v in bm.verts)
            cand = [v.co for v in bm.verts if v.co.z < ext + 0.002]
            kind = "below"
        bm.free()
        best = None
        hit_name = None
        for p in cand[::max(1, len(cand) // 60)]:
            for n, t in full.items():
                if n == o.name:
                    continue
                h = t.ray_cast(p - d * 0.002, d, 0.05)
                if h[0] is not None and (best is None or h[3] - 0.002 < best):
                    best, hit_name = max(0.0, h[3] - 0.002), n
        ok = best is not None and best <= SUPPORT
        fails += 0 if ok else 1
        P(f"  {'PASS' if ok else 'FAIL'} {o.name:28s} {kind:7s} on {hit_name}  gap={'%.1f mm' % (best * 1000) if best is not None else 'none'}")
    # ---- 3. hygiene
    P("\n[3] MESH HYGIENE (unique meshes)")
    seen = set()
    for o in obs:
        if o.data.name in seen:
            continue
        seen.add(o.data.name)
        h = hygiene(o)
        flag = "OK " if (h['ngons'] == 0 and h['dups'] == 0 and h['flipped'] == 0 and h['scale_ok']) else "CHK"
        P(f"  {flag} {o.name:28s} tris={h['tris']:7d} ngons={h['ngons']} dup_verts={h['dups']} "
          f"flipped={h['flipped']} scale_ok={h['scale_ok']}")
    P(f"\nSUMMARY: intersections={len(bad)} unsupported={fails}")
    if report:
        os.makedirs(os.path.dirname(report), exist_ok=True)
        open(report, "w").write("\n".join(lines) + "\n")


if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    main(argv[0], argv[1] if len(argv) > 1 else None)
