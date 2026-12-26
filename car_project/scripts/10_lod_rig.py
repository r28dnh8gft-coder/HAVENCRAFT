"""Stage 7 — LODs, hierarchy, rig, cleanup.

Run: blender --background --python scripts/10_lod_rig.py

Builds three export-ready versions from the non-destructive source scene:

    VOLTA_AeroX_HIGH   ~200-300k tris   full detail (interior, chassis, frunk, trunk)
    VOLTA_AeroX_MID    ~80k tris        no chassis / storage / micro details
    VOLTA_AeroX_LOW    30-50k tris      exterior + simplified cabin (seats, dash, wheel)

Every version has the same hierarchy (all pivots at the real hinge / axle):

    VOLTA_AeroX_<LOD>                     root, origin at ground between the axles
      Body_<LOD>                          static exterior + underbody (+ interior, chassis)
      Door_FL/FR/RL/RR_<LOD>              hinge pivot, rotate Z
      Hood_<LOD>, Trunk_<LOD>             hinge pivot, rotate X
      Steer_FL/FR/RL/RR_<LOD>             steering pivot (Z), calipers / knuckles
        Wheel_FL/.._<LOD>                 spin pivot (X): rim, tyre, disc

Modifiers (subsurf, solidify, booleans, arrays, curves) are applied, curves and text are
converted to meshes, objects are merged per moving part and per material, then decimated
to the budget.  Rig: the empty 'Rig_Control' carries custom properties (Steer, Wheel_Spin,
Door_FL ... Trunk, Lights) that drive the HIGH version through drivers; every version also
gets an NLA track 'DoorsOpen' (frames 1-48) that the glTF export turns into an animation.
Cleanup: blockout, preview studio and orphan data are removed; source collections are
kept (hidden) under 'Source' so the model stays editable.
"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy
import bmesh
from mathutils import Matrix, Vector

import config as C
import common as U

SOURCE_COLS = ["Body", "Details", "Details_HD", "Wheels", "Interior", "Underbody", "Chassis", "Storage"]
# custom-normal transfer from the dense mesh: off, the thin solidified shells confuse it
TRANSFER_NORMALS = False
TARGETS = {"HIGH": 280_000, "MID": 80_000, "LOW": 42_000}
DOORS = ["Door_FL", "Door_FR", "Door_RL", "Door_RR"]
WHEELS = ["FL", "FR", "RL", "RR"]

# parts left out of the lighter versions (name fragments)
MID_SKIP_COLS = {"Chassis", "Storage"}
MID_SKIP = ("Stitch", "Bolt", "Knurl", "_Fin_", "Valve", "Caliper_Text", "Pedal", "Belt", "Buckle", "Rail_",
            "Seal_Glass_Door", "Speaker", "Switch", "Key_", "USB", "Icon", "Vane", "Slat", "Tie_Down", "Cupholder_Insert",
            "Lettering", "Plate_Front_Tag", "Plate_Rear_Tag", "Frit_Glass_Quarter", "Reading_Lamp", "Grab_",
            "Headrest_Post", "Inner_Rib", "Inner_Liner", "Shield", "Knee_Pad", "Mount", "Brake_Disc_Hole",
            "Brake_Pad", "Suspension", "Liner_Piping", "Piping", "Pocket")
LOW_KEEP_INTERIOR = ("Seat_F", "Seat_Rear_Cushion", "Seat_Rear_Backrest", "Dashboard", "Steering_Rim", "Steering_Hub",
                     "Console", "Screen_Cluster", "Screen_Center", "Screen_Bezel", "Door_Card_FL", "Door_Card_FR",
                     "Door_Card_RL", "Door_Card_RR", "Carpet_Floor")
LOW_SKIP = MID_SKIP + ("Seal_", "Frit_", "Washer", "Canard", "Wiper", "Antenna", "Sensor", "Reflector", "Emblem",
                       "Plate_Light", "Hood_Vent", "Rim_.*_Lug", "Brake_Caliper", "Brake_Disc_Hat", "Knuckle",
                       "Diffuser_Fin", "Honeycomb", "Projector", "Spoke_", "Camera_Lens")


# ------------------------------------------------------------------ selection
def descendants(ob):
    for c in ob.children:
        yield c
        yield from descendants(c)


def renderable(ob):
    if ob.type not in ("MESH", "CURVE", "FONT") or ob.hide_render:
        return False
    if any(c.hide_render for c in ob.users_collection):
        return False
    return ob.name.find("_Path") < 0


def col_of(ob):
    return ob.users_collection[0].name if ob.users_collection else ""


def keep(ob, lod):
    import re
    if lod == "HIGH":
        return True
    c = col_of(ob)
    if c in MID_SKIP_COLS:
        return False
    skip = MID_SKIP if lod == "MID" else LOW_SKIP
    if any(re.search(s, ob.name) for s in skip):
        return False
    if lod == "LOW" and c == "Interior":
        anc = ob
        while anc.parent and anc.parent.users_collection and col_of(anc.parent) == "Interior":
            anc = anc.parent
        return any(ob.name.startswith(k) or anc.name.startswith(k) for k in LOW_KEEP_INTERIOR)
    return True


def groups():
    """name -> (pivot Matrix (translation only), [objects])"""
    used = set()
    out = {}
    for d in DOORS:
        door = bpy.data.objects[d]
        glass = bpy.data.objects.get("Glass_" + d)
        obs = [door] + list(descendants(door))
        if glass:
            obs += [glass] + list(descendants(glass))
        out[d] = (Matrix.Translation(door.matrix_world.translation), obs)
        used |= {o.name for o in obs}
    for lid in ("Hood", "Trunk"):
        ob = bpy.data.objects[lid]
        obs = [ob] + list(descendants(ob))
        out[lid] = (Matrix.Translation(ob.matrix_world.translation), obs)
        used |= {o.name for o in obs}
    for t in WHEELS:
        w = bpy.data.objects[f"Wheel_{t}"]
        s = bpy.data.objects[f"Steer_{t}"]
        wobs = list(descendants(w))
        sobs = [o for o in descendants(s) if o.name not in {x.name for x in wobs} and o != w]
        # parts parented to a wheel part (valve stems) or to a caliper (lettering) are already descendants
        out[f"Wheel_{t}"] = (Matrix.Translation(w.matrix_world.translation), wobs)
        out[f"Steer_{t}"] = (Matrix.Translation(s.matrix_world.translation), sobs)
        used |= {o.name for o in wobs + sobs}
    static = {"Body": [], "Interior": [], "Chassis": []}
    for cname in SOURCE_COLS:
        col = bpy.data.collections.get(cname)
        if not col:
            continue
        for ob in col.objects:
            if ob.name in used:
                continue
            key = "Interior" if cname in ("Interior",) else "Chassis" if cname in ("Chassis", "Storage") else "Body"
            static[key].append(ob)
            used.add(ob.name)
    for k, v in static.items():
        out[k] = (Matrix.Identity(4), v)
    return out


# ------------------------------------------------------------------ merging
def merged_mesh(name, obs, pivot, lod):
    dg = bpy.context.evaluated_depsgraph_get()
    bm = bmesh.new()
    mats = []
    inv = pivot.inverted()
    for ob in obs:
        if not renderable(ob) or not keep(ob, lod):
            continue
        ev = ob.evaluated_get(dg)
        try:
            me = bpy.data.meshes.new_from_object(ev, preserve_all_data_layers=True, depsgraph=dg)
        except RuntimeError:
            continue
        if me is None or not me.polygons:
            if me:
                bpy.data.meshes.remove(me)
            continue
        mw = inv @ ob.matrix_world
        me.transform(mw)
        if mw.determinant() < 0:
            me.flip_normals()
        # remap material indices into the merged list
        local = []
        for m in me.materials:
            if m is None:
                m = bpy.data.materials["Plastic_Black_Matte"]
            if m.name not in [x.name for x in mats]:
                mats.append(m)
            local.append([x.name for x in mats].index(m.name))
        if not local:
            local = [0]
            if not mats:
                mats.append(bpy.data.materials["Plastic_Black_Matte"])
        for p in me.polygons:
            p.material_index = local[min(p.material_index, len(local) - 1)]
        for uv in list(me.uv_layers)[1:]:
            me.uv_layers.remove(uv)
        if me.uv_layers:
            me.uv_layers[0].name = "UVMap"
        else:
            me.uv_layers.new(name="UVMap")
        bm.from_mesh(me)
        bpy.data.meshes.remove(me)
    if not bm.faces:
        bm.free()
        return None
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for m in mats:
        me.materials.append(m)
    for p in me.polygons:
        p.use_smooth = True
    return me


def tri_count(me):
    return sum(len(p.vertices) - 2 for p in me.polygons)


def decimate(ob, ratio):
    """Collapse-decimate, then transfer the custom normals from the dense original so the
    light-weight mesh shades like the high-poly surface (no waviness in reflections)."""
    if ratio >= 0.999:
        return
    src = bpy.data.objects.new(ob.name + "_NormalSrc", ob.data.copy())
    ob.users_collection[0].objects.link(src)
    src.matrix_world = ob.matrix_world
    smooth_normals(src.data)
    m = ob.modifiers.new("Decimate", "DECIMATE")
    m.decimate_type = "COLLAPSE"
    m.ratio = ratio
    m.use_collapse_triangulate = False
    m.use_symmetry = True
    m.symmetry_axis = "X"
    dg = bpy.context.evaluated_depsgraph_get()
    new = bpy.data.meshes.new_from_object(ob.evaluated_get(dg), preserve_all_data_layers=True, depsgraph=dg)
    old = ob.data
    ob.data = new
    ob.modifiers.remove(m)
    new.name = old.name
    bpy.data.meshes.remove(old)
    smooth_normals(new)
    if not TRANSFER_NORMALS:
        me_src = src.data
        bpy.data.objects.remove(src, do_unlink=True)
        bpy.data.meshes.remove(me_src)
        print(f"  decimate {ob.name}: ratio {ratio:.3f}")
        return
    dt = ob.modifiers.new("NormalTransfer", "DATA_TRANSFER")
    dt.object = src
    dt.use_loop_data = True
    dt.data_types_loops = {"CUSTOM_NORMAL"}
    dt.loop_mapping = "POLYINTERP_NEAREST"
    dt.use_max_distance = True
    dt.max_distance = 0.01
    dg = bpy.context.evaluated_depsgraph_get()
    fin = bpy.data.meshes.new_from_object(ob.evaluated_get(dg), preserve_all_data_layers=True, depsgraph=dg)
    ob.modifiers.remove(dt)
    old = ob.data
    ob.data = fin
    fin.name = old.name
    bpy.data.meshes.remove(old)
    me_src = src.data
    bpy.data.objects.remove(src, do_unlink=True)
    bpy.data.meshes.remove(me_src)
    ob["normals_transferred"] = True


def smooth_normals(me, angle=40):
    """Keep hard edges crisp after decimation (sharp by angle, then smooth)."""
    bm = bmesh.new()
    bm.from_mesh(me)
    lim = math.radians(angle)
    for e in bm.edges:
        if len(e.link_faces) == 2 and e.calc_face_angle(0) > lim:
            e.smooth = False
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True


# ------------------------------------------------------------------ build
def set_subsurf_viewport(level):
    old = {}
    for cname in SOURCE_COLS:
        col = bpy.data.collections.get(cname)
        if not col:
            continue
        for ob in col.objects:
            for m in ob.modifiers:
                if m.type == "SUBSURF":
                    old[(ob.name, m.name)] = m.levels
                    m.levels = min(level, m.render_levels) if level is not None else m.levels
    return old


def restore_subsurf(old):
    for (o, m), lv in old.items():
        bpy.data.objects[o].modifiers[m].levels = lv


def build_lod(lod, G):
    root_col = U.collection(f"VOLTA_AeroX_{lod}")
    U.clear_collection(root_col)
    root = U.empty(f"VOLTA_AeroX_{lod}", root_col, (0, 0, 0), "ARROWS", 1.0)
    made = {}
    old = set_subsurf_viewport({"HIGH": 1, "MID": 0, "LOW": 0}[lod])
    bpy.context.view_layer.update()
    skip_groups = {"MID": {"Chassis"}, "LOW": {"Chassis"}}.get(lod, set())
    for gname, (pivot, obs) in G.items():
        if gname in skip_groups:
            continue
        me = merged_mesh(f"{gname}_{lod}", obs, pivot, lod)
        if me is None:
            continue
        ob = bpy.data.objects.new(f"{gname}_{lod}", me)
        root_col.objects.link(ob)
        ob.matrix_world = pivot
        made[gname] = ob
    restore_subsurf(old)
    # decimate to budget. The painted shell gets priority (weight 1.0) over wheels / steering parts
    # (tread and spokes survive decimation well), so the hero surfaces stay smooth.
    target = TARGETS[lod]
    big = {k: o for k, o in made.items() if tri_count(o.data) > 3000}
    small = sum(tri_count(o.data) for k, o in made.items() if k not in big)
    weight = lambda k: 0.45 if k.startswith(("Wheel_", "Steer_")) else 1.0
    counts = {k: tri_count(o.data) for k, o in big.items()}
    if small + sum(counts.values()) > target and big:
        lo, hi = 0.0, 1.0 / min(weight(k) for k in big)
        for _ in range(40):          # bisection on the base ratio
            base = (lo + hi) / 2
            got = small + sum(min(1.0, base * weight(k)) * n for k, n in counts.items())
            lo, hi = (base, hi) if got < target else (lo, base)
        for k, o in big.items():
            decimate(o, max(0.03, min(1.0, lo * weight(k))))
    for o in made.values():
        if not o.get("normals_transferred"):
            smooth_normals(o.data)
    # hierarchy: wheels under steer pivots, everything under the root
    for k, o in made.items():
        if k.startswith("Wheel_") and f"Steer_{k[6:]}" in made:
            par = made[f"Steer_{k[6:]}"]
        else:
            par = root
        mw = o.matrix_world.copy()
        o.parent = par
        o.matrix_parent_inverse = par.matrix_world.inverted()
        o.matrix_world = mw
    bpy.context.view_layer.update()
    total = sum(tri_count(o.data) for o in made.values())
    print(f"LOD {lod}: {len(made)} objects, {total} tris")
    return root, made, total


# ------------------------------------------------------------------ rig & animation
OPEN = {"Door_FL": ("Z", -1.15), "Door_RL": ("Z", -1.15), "Door_FR": ("Z", 1.15), "Door_RR": ("Z", 1.15),
        "Hood": ("X", -0.95), "Trunk": ("X", 1.05)}


def rig_control():
    col = U.collection("Rig")
    ctl = bpy.data.objects.get("Rig_Control") or bpy.data.objects.new("Rig_Control", None)
    if ctl.name not in col.objects:
        col.objects.link(ctl)
    ctl.empty_display_type = "CIRCLE"
    ctl.empty_display_size = 1.4
    ctl.location = (0, 0, 0)
    props = {"Steer": (0.0, -1.0, 1.0, "Steering, -1 (full right) .. 1 (full left), 32 deg lock"),
             "Wheel_Spin": (0.0, -36000.0, 36000.0, "Wheel rotation in degrees"),
             "Door_FL": (0.0, 0.0, 1.0, "0 closed .. 1 open"), "Door_FR": (0.0, 0.0, 1.0, "0 closed .. 1 open"),
             "Door_RL": (0.0, 0.0, 1.0, "0 closed .. 1 open"), "Door_RR": (0.0, 0.0, 1.0, "0 closed .. 1 open"),
             "Hood": (0.0, 0.0, 1.0, "0 closed .. 1 open"), "Trunk": (0.0, 0.0, 1.0, "0 closed .. 1 open"),
             "Lights": (1.0, 0.0, 1.0, "lights off / on (emission strength multiplier)")}
    for k, (v, lo, hi, desc) in props.items():
        ctl[k] = v
        ui = ctl.id_properties_ui(k)
        ui.update(min=lo, max=hi, soft_min=lo, soft_max=hi, description=desc)
    return ctl


def add_driver(ob, path, index, expr, var_prop):
    fc = ob.driver_add(path, index)
    drv = fc.driver
    drv.type = "SCRIPTED"
    for v in list(drv.variables):
        drv.variables.remove(v)
    var = drv.variables.new()
    var.name = "v"
    var.type = "SINGLE_PROP"
    var.targets[0].id_type = "OBJECT"
    var.targets[0].id = bpy.data.objects["Rig_Control"]
    var.targets[0].data_path = f'["{var_prop}"]'
    drv.expression = expr


def rig_lod(made, ctl):
    for k, (axis, ang) in OPEN.items():
        if k in made:
            add_driver(made[k], "rotation_euler", "XYZ".index(axis), f"v*{ang}", k)
    for t in WHEELS:
        if f"Steer_{t}" in made and t.startswith("F"):
            add_driver(made[f"Steer_{t}"], "rotation_euler", 2, "v*0.5585", "Steer")
        if f"Wheel_{t}" in made:
            add_driver(made[f"Wheel_{t}"], "rotation_euler", 0, "radians(v)", "Wheel_Spin")


def doors_animation(made, lod):
    """NLA track 'DoorsOpen' on every moving part, frames 1..48 (closed -> open)."""
    for k, (axis, ang) in OPEN.items():
        ob = made.get(k)
        if ob is None:
            continue
        ob.animation_data_create()
        act = bpy.data.actions.new(f"DoorsOpen_{k}_{lod}")
        i = "XYZ".index(axis)
        fc = act.fcurves.new("rotation_euler", index=i)
        for f, v in ((1, 0.0), (48, ang)):
            kp = fc.keyframe_points.insert(f, v)
            kp.interpolation = "BEZIER"
        tr = ob.animation_data.nla_tracks.new()
        tr.name = "DoorsOpen"
        tr.strips.new("DoorsOpen", 1, act)
        ob.animation_data.action = None


# ------------------------------------------------------------------ cleanup
def cleanup():
    for cname in ("Blockout", "Preview_Studio"):
        col = bpy.data.collections.get(cname)
        if col:
            for ob in list(col.objects):
                bpy.data.objects.remove(ob, do_unlink=True)
            bpy.data.collections.remove(col)
    src = U.collection("Source")
    for cname in SOURCE_COLS + ["Cutters", "Rig", "Blueprints", "Wheel_Proto"]:
        col = bpy.data.collections.get(cname)
        if col and cname != "Rig":
            for p in list(bpy.context.scene.collection.children):
                if p == col:
                    bpy.context.scene.collection.children.unlink(col)
            if col.name not in [c.name for c in src.children]:
                src.children.link(col)
    for _ in range(3):
        bpy.data.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)


def main():
    U.open_or_new()
    for lod in TARGETS:
        U.clear_collection(U.collection(f"VOLTA_AeroX_{lod}"))
    G = groups()
    ctl = rig_control()
    report = {}
    for lod in ("HIGH", "MID", "LOW"):
        root, made, total = build_lod(lod, G)
        if lod == "HIGH":
            rig_lod(made, ctl)
        doors_animation(made, lod)
        report[lod] = total
    cleanup()
    # visibility: HIGH shown, MID / LOW / Source hidden in viewport and render
    vl = bpy.context.view_layer
    for lc in vl.layer_collection.children:
        if lc.name in ("VOLTA_AeroX_MID", "VOLTA_AeroX_LOW", "Source"):
            lc.exclude = False
            lc.hide_viewport = True
            lc.collection.hide_render = True
    bpy.context.scene.frame_start, bpy.context.scene.frame_end = 1, 48
    import json
    with open(os.path.join(C.PROJECT_DIR, "previews", "stage7_lods.json"), "w") as f:
        json.dump(report, f, indent=1)
    print("LODS:", report)
    U.save()


if __name__ == "__main__":
    main()
