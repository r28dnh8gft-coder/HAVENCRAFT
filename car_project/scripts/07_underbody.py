"""Stage 5 — wheel-arch liners and underbody.

Run: blender --background --python scripts/07_underbody.py [-- --no-render]

Liners : textured black plastic shells following the angular arch opening,
         closed towards the cabin, with a mud flap lip at the rear edge.
Under  : flat aero tray between the axles (battery cover with ribs), front and rear
         sub-frame covers, so nothing is see-through from below or through the arches.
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
import meshkit as K


def liner_material():
    mat = U.simple_material("Plastic_Liner_Textured", (0.012, 0.012, 0.013), 0.0, 0.85)
    nt = mat.node_tree
    for n in [n for n in nt.nodes if n.type not in ("BSDF_PRINCIPLED", "OUTPUT_MATERIAL")]:
        nt.nodes.remove(n)
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 900.0
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.35
    nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], nt.nodes["Principled BSDF"].inputs["Normal"])
    return mat


def arch_liner(col, mat, axle_y, side, tag):
    sx = 1 if side == "L" else -1
    outline = D.wheel_arch(axle_y, 6)
    # offset outward (away from the axle) so the liner sits behind the arch lip
    cy, cz = axle_y, C.AXLE_Z
    pts = []
    for (y, z) in outline:
        d = Vector((y - cy, z - cz))
        n = d.normalized() if d.length > 1e-6 else Vector((0, 1))
        pts.append((y + n.x * 0.02, max(z + n.y * 0.02, C.AXLE_Z - 0.10)))
    x_out = 0.955
    x_in = 0.52
    bm = bmesh.new()
    rows = []
    for x in (x_out, x_out - 0.04, x_in + 0.04, x_in):
        rows.append([bm.verts.new((sx * x, y, z)) for (y, z) in pts])
    for a, b in zip(rows, rows[1:]):
        for i in range(len(pts) - 1):
            bm.faces.new((a[i], a[i + 1], b[i + 1], b[i]))
    # inner wall (towards the cabin) as a quad strip down to the chord
    inner = rows[-1]
    n = len(inner)
    for i in range(n // 2 - 1):
        j = n - 1 - i
        bm.faces.new((inner[i], inner[i + 1], inner[j - 1], inner[j]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    ob = U.mesh_object(f"Wheel_Arch_Liner_{tag}{side}", col, bm=bm)
    bm.free()
    ob.data.materials.append(mat)
    so = ob.modifiers.new("Solidify", "SOLIDIFY")
    so.thickness = 0.004
    for p in ob.data.polygons:
        p.use_smooth = True
    return ob


def underbody(col, mat, plastic):
    made = []
    zb = 0.185
    # battery cover tray between the arches with longitudinal ribs
    y0, y1 = C.AXLE_Y_FRONT + 0.50, C.AXLE_Y_REAR - 0.50
    hw = 0.80
    made.append(K.box("Underbody_Battery_Tray", col, (0, (y0 + y1) / 2, zb + 0.02), (2 * hw, y1 - y0, 0.03), plastic))
    for k in range(7):
        x = -0.6 + k * 0.2
        made.append(K.box(f"Underbody_Rib_{k}", col, (x, (y0 + y1) / 2, zb + 0.003), (0.03, y1 - y0 - 0.1, 0.008), mat))
    # front and rear sub-frame covers between the wheels
    for nm, yc, ln in (("Front", C.AXLE_Y_FRONT, 0.98), ("Rear", C.AXLE_Y_REAR, 0.98)):
        made.append(K.box(f"Underbody_Subframe_Cover_{nm}", col, (0, yc, zb + 0.07), (1.0, ln, 0.03), plastic))
    return made


def main():
    U.open_or_new()
    col = U.collection("Underbody")
    U.clear_collection(col)
    for n in ("Wheel_Arch_Liner_FL", "Wheel_Arch_Liner_FR", "Wheel_Arch_Liner_RL", "Wheel_Arch_Liner_RR"):
        U.remove_object(n)
    mat = liner_material()
    plastic = bpy.data.materials["Plastic_Black_Matte"]
    for tag, ay in (("F", C.AXLE_Y_FRONT), ("R", C.AXLE_Y_REAR)):
        for side in ("L", "R"):
            arch_liner(col, mat, ay, side, tag)
    underbody(col, mat, plastic)
    # fixed rear quarter windows: privacy-dark glass (reads as part of the C-pillar graphic)
    dark = U.simple_material("Glass_Privacy", (0.004, 0.004, 0.005), 0.0, 0.03, alpha=0.92)
    for n in ("Glass_Quarter_RL", "Glass_Quarter_RR"):
        ob = bpy.data.objects.get(n)
        if ob:
            ob.data.materials.clear()
            ob.data.materials.append(dark)
    print("UNDERBODY:", len(col.objects), "objects")
    U.save()
    if "--no-render" not in sys.argv:
        U.render_previews("stage5", views=["side", "arch"])
    U.save()


if __name__ == "__main__":
    main()
