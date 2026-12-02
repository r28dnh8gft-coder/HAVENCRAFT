"""LOD1 generation + export of the whole scene and every asset.

  python export.py <baked.blend>

Writes ./export/:
  loft_scene.blend            packed textures, assembled scene + LOD1 collection
  textures/*.png              (written by bake.py)
  fbx/<Asset>.fbx             asset (LOD0 + LOD1) at origin, textures relative ../textures
  glb/<Asset>.glb             self-contained binary glTF (LOD0 + LOD1)
  obj/<Asset>.obj/.mtl        LOD0, textures relative ../textures
  */LoftScene_Full.*          the assembled room
  asset_manifest.json         reference data for the re-import test / README
"""
import sys
import os
import json
import math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy
import bmesh
from mathutils import Matrix
import common as C

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
SRC = argv[0]
EXP = os.path.join(C.ROOT, "export")
LOD_MIN_TRIS = 1500        # tiny decor does not get an LOD
LOD_SKIP = ("SM_Room_Walls", "SM_Room_Ceiling", "SM_Floor_OakPlanks", "SM_Baseboards", "SM_Rug_",
            "SM_FramedArt", "SM_GlassWall", "SM_Door", "SM_TV_")


def tris(me):
    return sum(len(p.vertices) - 2 for p in me.polygons)


def make_lods(sources):
    lc = C.collection("LOD1")
    out = {}
    for ob in sources:
        n = ob.name
        if n.startswith(LOD_SKIP) or tris(ob.data) < LOD_MIN_TRIS:
            continue
        lod = bpy.data.objects.new(n + "_LOD1", ob.data.copy())
        lod.data.name = n + "_LOD1"
        C.link(lod, lc)
        lod.matrix_world = ob.matrix_world.copy()
        m = lod.modifiers.new("Decimate", 'DECIMATE')
        m.decimate_type = 'COLLAPSE'
        m.ratio = 0.5
        m.use_collapse_triangulate = False
        m.delimit = {'UV', 'SEAM', 'MATERIAL'}
        C.apply_mods(lod)
        lod.hide_render = True
        out[n] = lod
        print(f"LOD1 {n}: {tris(ob.data)} -> {tris(lod.data)} tris")
    return out


def swap_glass(objs, to_export=True):
    arch = bpy.data.materials.get("M_Glass_Arch")
    clear = bpy.data.materials.get("M_Glass_Clear")
    if clear is None:
        clear = bpy.data.materials.new("M_Glass_Clear")
        clear.use_nodes = True
        p = [n for n in clear.node_tree.nodes if n.type == 'BSDF_PRINCIPLED'][0]
        p.inputs['Base Color'].default_value = (0.95, 0.97, 0.96, 1)
        p.inputs['Roughness'].default_value = 0.02
        p.inputs['Transmission Weight'].default_value = 1.0
        p.inputs['Alpha'].default_value = 0.25
        clear.blend_method = 'BLEND'
        clear.use_fake_user = True
    a, b = (arch, clear) if to_export else (clear, arch)
    if a is None:
        return
    for o in objs:
        if o.type != 'MESH':
            continue
        for i, m in enumerate(o.data.materials):
            if m == a:
                o.data.materials[i] = b


def select(objs):
    for o in bpy.context.view_layer.objects:
        o.select_set(False)
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]


def export_set(objs, name, at_origin):
    saved = [(o, o.matrix_world.copy()) for o in objs]
    if at_origin:
        for o in objs:
            o.matrix_world = Matrix.Identity(4)
    bpy.context.view_layer.update()
    select(objs)
    for d in ("fbx", "glb", "obj"):
        os.makedirs(os.path.join(EXP, d), exist_ok=True)
    bpy.ops.export_scene.fbx(filepath=os.path.join(EXP, "fbx", name + ".fbx"), use_selection=True,
                             object_types={'MESH', 'LIGHT', 'CAMERA'} if not at_origin else {'MESH'},
                             apply_unit_scale=True, apply_scale_options='FBX_SCALE_ALL',
                             mesh_smooth_type='FACE', use_tspace=True, path_mode='RELATIVE',
                             axis_forward='-Z', axis_up='Y', add_leaf_bones=False, use_mesh_modifiers=True)
    bpy.ops.export_scene.gltf(filepath=os.path.join(EXP, "glb", name + ".glb"), export_format='GLB',
                              use_selection=True, export_apply=True, export_yup=True,
                              export_image_format='AUTO', export_lights=not at_origin,
                              export_cameras=not at_origin)
    lod0 = [o for o in objs if not o.name.endswith("_LOD1")]
    select(lod0)
    bpy.ops.wm.obj_export(filepath=os.path.join(EXP, "obj", name + ".obj"), export_selected_objects=True,
                          export_materials=True, export_uv=True, export_normals=True, path_mode='RELATIVE',
                          forward_axis='NEGATIVE_Z', up_axis='Y', export_triangulated_mesh=False)
    for o, mw in saved:
        o.matrix_world = mw
    bpy.context.view_layer.update()


def main():
    bpy.ops.wm.open_mainfile(filepath=SRC)
    scn = bpy.context.scene
    meshes = [o for o in scn.objects if o.type == 'MESH' and o.name.startswith("SM_")]
    sources = [o for o in meshes if "." not in o.name and not o.name.endswith("_LOD1")]
    lods = make_lods(sources)
    manifest = {}
    swap_glass(meshes + list(lods.values()), True)
    for ob in sorted(sources, key=lambda o: o.name):
        objs = [ob] + ([lods[ob.name]] if ob.name in lods else [])
        dims = list(ob.dimensions)
        mats = [m.name for m in ob.data.materials]
        imgs = sorted({n.image.name for m in ob.data.materials if m and m.use_nodes
                       for n in m.node_tree.nodes if n.type == 'TEX_IMAGE' and n.image})
        manifest[ob.name] = dict(tris=tris(ob.data), lod1_tris=tris(lods[ob.name].data) if ob.name in lods else None,
                                 dims=[round(d, 4) for d in dims], materials=mats, images=imgs,
                                 tex_size=ob.get('tex_size'), texel_px_cm=ob.get('texel_px_cm'),
                                 verts=len(ob.data.vertices))
        export_set(objs, ob.name, at_origin=True)
        print("EXPORTED", ob.name)
    # whole scene (instances included, LOD1 excluded, environment excluded)
    full = [o for o in scn.objects if (o.type == 'MESH' and o.name.startswith("SM_") and not o.name.endswith("_LOD1"))
            or o.type in ('LIGHT', 'CAMERA')]
    export_set(full, "LoftScene_Full", at_origin=False)
    manifest["LoftScene_Full"] = dict(objects=len([o for o in full if o.type == 'MESH']),
                                      tris=sum(tris(o.data) for o in full if o.type == 'MESH'))
    swap_glass(meshes + list(lods.values()), False)
    json.dump(manifest, open(os.path.join(EXP, "asset_manifest.json"), "w"), indent=1)
    # final .blend with packed textures
    try:
        bpy.ops.file.pack_all()
    except Exception as e:
        print("pack_all:", e)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(EXP, "loft_scene.blend"), compress=True)
    print("EXPORT DONE")


main()
