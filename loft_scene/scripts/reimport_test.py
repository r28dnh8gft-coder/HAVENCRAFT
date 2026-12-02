"""Re-import every exported FBX and GLB into a fresh scene and verify that
scale (bounding box) and materials/textures survived.

  python reimport_test.py            -> export/reimport_report.txt
"""
import sys
import os
import json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy
import common as C

EXP = os.path.join(C.ROOT, "export")
man = json.load(open(os.path.join(EXP, "asset_manifest.json")))
TOL = 0.005   # 5 mm on bounding-box dimensions


def fresh():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def check_materials(objs):
    """Every non-constant material must have a Base Color image that actually loaded."""
    issues = []
    nmat = 0
    for o in objs:
        for m in o.data.materials:
            if m is None:
                issues.append(f"{o.name}: empty slot")
                continue
            nmat += 1
            if not m.use_nodes:
                issues.append(f"{m.name}: no nodes")
                continue
            p = [n for n in m.node_tree.nodes if n.type == 'BSDF_PRINCIPLED']
            if not p:
                issues.append(f"{m.name}: no principled")
                continue
            bc = p[0].inputs['Base Color']
            if bc.is_linked:
                src = bc.links[0].from_node
                if src.type == 'TEX_IMAGE':
                    img = src.image
                    if img is None or img.size[0] == 0:
                        issues.append(f"{m.name}: base color image missing")
                else:
                    issues.append(f"{m.name}: base color not an image ({src.type})")
            else:
                lname = m.name.lower()
                if not any(k in lname for k in ("glass", "bulb")):
                    issues.append(f"{m.name}: base color not textured")
            if not p[0].inputs['Normal'].is_linked and not any(k in m.name.lower() for k in ("glass", "bulb")):
                issues.append(f"{m.name}: normal map lost")
    return nmat, issues


def main():
    lines = []
    P = lambda s: (print(s), lines.append(s))
    ok_all = True
    for name, ref in sorted(man.items()):
        if name == "LoftScene_Full":
            continue
        for fmt in ("fbx", "glb"):
            path = os.path.join(EXP, fmt, f"{name}.{fmt}")
            fresh()
            if fmt == "fbx":
                bpy.ops.import_scene.fbx(filepath=path)
            else:
                bpy.ops.import_scene.gltf(filepath=path)
            objs = [o for o in bpy.context.scene.objects if o.type == 'MESH']
            lod0 = [o for o in objs if not o.name.endswith("_LOD1")]
            if not lod0:
                P(f"FAIL {fmt.upper()} {name}: no mesh imported")
                ok_all = False
                continue
            o = lod0[0]
            bpy.context.view_layer.update()
            mn, mx = C.bbox_world(o)
            dims = [mx[i] - mn[i] for i in range(3)]
            dref = ref['dims']
            derr = max(abs(a - b) for a, b in zip(dims, dref))
            nmat, issues = check_materials(lod0)
            lod_ok = (ref['lod1_tris'] is None) or any(x.name.endswith("_LOD1") for x in objs)
            ok = derr < TOL and not issues and lod_ok
            ok_all &= ok
            P(f"{'PASS' if ok else 'FAIL'} {fmt.upper():3s} {name:26s} dims={tuple(round(d, 3) for d in dims)} "
              f"err={derr * 1000:.1f}mm mats={nmat} lod1={'yes' if ref['lod1_tris'] else '-'}"
              + ("" if not issues else "  ISSUES: " + "; ".join(issues[:4])))
    # full scene
    for fmt in ("fbx", "glb"):
        fresh()
        path = os.path.join(EXP, fmt, f"LoftScene_Full.{fmt}")
        (bpy.ops.import_scene.fbx if fmt == "fbx" else bpy.ops.import_scene.gltf)(filepath=path)
        meshes = [o for o in bpy.context.scene.objects if o.type == 'MESH']
        bpy.context.view_layer.update()
        zs = [C.bbox_world(o) for o in meshes]
        ext = [max(b[1][i] for b in zs) - min(b[0][i] for b in zs) for i in range(3)]
        ok = len(meshes) == man["LoftScene_Full"]["objects"]
        ok_all &= ok
        P(f"{'PASS' if ok else 'FAIL'} {fmt.upper()} LoftScene_Full objects={len(meshes)} "
          f"(expected {man['LoftScene_Full']['objects']}) extent={tuple(round(e, 2) for e in ext)} m")
    P("\nRESULT: " + ("ALL PASS" if ok_all else "SOME FAILURES"))
    open(os.path.join(EXP, "reimport_report.txt"), "w").write("\n".join(lines) + "\n")


main()
