"""Stage 8 — exports.

Run: blender --background --python scripts/11_export.py
Draco for LOW uses gltf-transform (cd tools && npm install), called automatically.

export/
  blend/VOLTA_AeroX.blend           full scene (source + HIGH/MID/LOW + rig), textures packed
  glb/VOLTA_AeroX_HIGH.glb          2048/1024 textures, DoorsOpen animation
  glb/VOLTA_AeroX_MID.glb           1024 textures
  glb/VOLTA_AeroX_LOW.glb           512 textures, Draco geometry compression
  usdz/VOLTA_AeroX.usdz             MID geometry, 512 textures (AR Quick Look, <= 25 MB)
  fbx/VOLTA_AeroX_HIGH.fbx          + textures/ (path mode copy)
  obj/VOLTA_AeroX_HIGH.obj / .mtl   + textures/
  textures/                         full-resolution PBR + UI textures
viewer/model/VOLTA_AeroX_web.glb    HIGH, Draco + WebP (for viewer/index.html)
"""
import json
import os
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy
from PIL import Image

import config as C
import common as U

EX = C.EXPORT_DIR
LOWRES = os.path.join(EX, "_lowres")


def select_collection(name):
    for ob in bpy.context.view_layer.objects:
        ob.select_set(False)
    col = bpy.data.collections[name]
    obs = list(col.all_objects)
    for ob in obs:
        ob.hide_set(False)
        ob.hide_viewport = False
        ob.select_set(True)
    bpy.context.view_layer.objects.active = obs[0]
    return obs


def show_only(lod):
    vl = bpy.context.view_layer
    for lc in vl.layer_collection.children:
        if lc.name.startswith("VOLTA_AeroX_") or lc.name == "Source":
            on = lc.name == f"VOLTA_AeroX_{lod}"
            lc.exclude = not on
            lc.hide_viewport = not on
            lc.collection.hide_render = not on


def export_materials_for_realtime():
    """Real-time friendly glass: alpha blend instead of refraction (AR Quick Look has no transmission)."""
    for name, a in (("Glass_Tinted", 0.38), ("Glass_Light_Lens", 0.15)):
        m = bpy.data.materials.get(name)
        if m:
            b = m.node_tree.nodes.get("Principled BSDF")
            b.inputs["Transmission Weight"].default_value = 0.0
            b.inputs["Alpha"].default_value = a
            m.blend_method = "BLEND"


def resized_images(max_size):
    """Point every file image at a down-scaled copy (in memory only for this export)."""
    d = os.path.join(LOWRES, str(max_size))
    os.makedirs(d, exist_ok=True)
    restore = {}
    for im in bpy.data.images:
        if not im.filepath or im.source != "FILE":
            continue
        src = bpy.path.abspath(im.filepath)
        if not os.path.exists(src):
            continue
        dst = os.path.join(d, os.path.basename(src))
        if not os.path.exists(dst):
            p = Image.open(src)
            if max(p.size) > max_size:
                k = max_size / max(p.size)
                p = p.resize((max(1, int(p.width * k)), max(1, int(p.height * k))), Image.LANCZOS)
            p.save(dst)
        restore[im.name] = im.filepath
        im.filepath = dst
        im.reload()
    return restore


def restore_images(restore):
    for n, fp in restore.items():
        im = bpy.data.images[n]
        im.filepath = fp
        im.reload()


def gltf(lod, path, max_tex):
    show_only(lod)
    select_collection(f"VOLTA_AeroX_{lod}")
    r = resized_images(max_tex) if max_tex else {}
    bpy.ops.export_scene.gltf(filepath=path, export_format="GLB", use_selection=True, export_apply=True,
                              export_yup=True, export_texcoords=True, export_normals=True, export_tangents=False,
                              export_materials="EXPORT", export_image_format="AUTO", export_animations=True,
                              export_animation_mode="NLA_TRACKS", export_force_sampling=True, export_extras=True,
                              export_lights=False, export_cameras=False)
    restore_images(r)


def main():
    U.open_or_new()
    for d in ("blend", "glb", "usdz", "fbx", "obj", "textures"):
        os.makedirs(os.path.join(EX, d), exist_ok=True)
    # 1. full blend (source + LODs + rig), textures packed
    show_only("HIGH")
    bpy.ops.file.pack_all()
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(EX, "blend", "VOLTA_AeroX.blend"), compress=True, copy=True)
    bpy.ops.file.unpack_all(method="USE_ORIGINAL")
    # textures folder
    for sub in ("pbr", ""):
        src = os.path.join(C.TEXTURE_DIR, sub)
        for f in os.listdir(src):
            if f.endswith(".png"):
                shutil.copy2(os.path.join(src, f), os.path.join(EX, "textures", f))
    export_materials_for_realtime()
    # 2. glTF
    gltf("HIGH", os.path.join(EX, "glb", "VOLTA_AeroX_HIGH.glb"), 2048)
    gltf("MID", os.path.join(EX, "glb", "VOLTA_AeroX_MID.glb"), 1024)
    gltf("LOW", os.path.join(EX, "glb", "VOLTA_AeroX_LOW_raw.glb"), 512)
    # 3. USDZ (MID geometry, 512 textures)
    show_only("MID")
    select_collection("VOLTA_AeroX_MID")
    r = resized_images(512)
    bpy.ops.wm.usd_export(filepath=os.path.join(EX, "usdz", "VOLTA_AeroX.usdz"), selected_objects_only=True,
                          export_animation=False, export_uvmaps=True, export_normals=True, export_materials=True,
                          generate_preview_surface=True, export_textures=True, overwrite_textures=True,
                          convert_orientation=True, export_global_forward_selection="NEGATIVE_Z",
                          export_global_up_selection="Y", root_prim_path="/VOLTA_AeroX")
    restore_images(r)
    # 4. FBX + OBJ (HIGH, textures copied next to the file)
    show_only("HIGH")
    select_collection("VOLTA_AeroX_HIGH")
    bpy.ops.export_scene.fbx(filepath=os.path.join(EX, "fbx", "VOLTA_AeroX_HIGH.fbx"), use_selection=True,
                             object_types={"EMPTY", "MESH"}, apply_unit_scale=True, apply_scale_options="FBX_SCALE_ALL",
                             axis_forward="-Z", axis_up="Y", use_mesh_modifiers=True, mesh_smooth_type="FACE",
                             path_mode="COPY", embed_textures=False, bake_anim=False, add_leaf_bones=False)
    bpy.ops.wm.obj_export(filepath=os.path.join(EX, "obj", "VOLTA_AeroX_HIGH.obj"), export_selected_objects=True,
                          export_materials=True, path_mode="COPY", forward_axis="NEGATIVE_Z", up_axis="Y",
                          export_triangulated_mesh=False, export_normals=True, export_uv=True)
    shutil.rmtree(LOWRES, ignore_errors=True)
    # 5. Draco geometry compression for LOW (gltf-transform, see tools/package.json)
    cli = os.path.join(C.PROJECT_DIR, "tools", "node_modules", ".bin", "gltf-transform")
    raw = os.path.join(EX, "glb", "VOLTA_AeroX_LOW_raw.glb")
    low = os.path.join(EX, "glb", "VOLTA_AeroX_LOW.glb")
    if os.path.exists(cli):
        subprocess.run([cli, "draco", raw, low, "--method", "edgebreaker"], check=True)
        os.remove(raw)
    else:
        print("gltf-transform not installed (cd tools && npm install): LOW left without Draco")
        os.replace(raw, low)
    # 6. web viewer model: HIGH geometry, Draco + WebP 1024 textures (~4 MB), plus the usdz for iOS AR
    vm = os.path.join(C.VIEWER_DIR, "model")
    os.makedirs(vm, exist_ok=True)
    if os.path.exists(cli):
        subprocess.run([cli, "optimize", os.path.join(EX, "glb", "VOLTA_AeroX_HIGH.glb"),
                        os.path.join(vm, "VOLTA_AeroX_web.glb"), "--compress", "draco", "--texture-compress", "webp",
                        "--texture-size", "1024", "--simplify", "false", "--instance", "false", "--join", "false",
                        "--flatten", "false", "--prune", "false", "--palette", "false"], check=True)
    shutil.copy2(os.path.join(EX, "usdz", "VOLTA_AeroX.usdz"), os.path.join(vm, "VOLTA_AeroX.usdz"))
    sizes = {}
    for root, _, files in os.walk(EX):
        for f in files:
            if f.endswith((".glb", ".usdz", ".fbx", ".obj", ".blend")):
                p = os.path.join(root, f)
                sizes[os.path.relpath(p, EX)] = round(os.path.getsize(p) / 1e6, 2)
    with open(os.path.join(EX, "export_report.json"), "w") as f:
        json.dump(sizes, f, indent=1)
    print("EXPORT:", sizes)


if __name__ == "__main__":
    main()
