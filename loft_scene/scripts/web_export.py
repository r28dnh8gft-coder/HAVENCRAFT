"""Light-weight GLB of the assembled scene for the browser preview.
  python web_export.py <loft_scene.blend> <out.glb> [max_tex=512]
Textures downscaled (BaseColor max_tex, others max_tex/2) and written as JPEG,
heavy meshes replaced by their LOD1, plain glass instead of the render trick."""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
SRC, OUT = argv[0], argv[1]
MAXT = int(argv[2]) if len(argv) > 2 else 512

bpy.ops.wm.open_mainfile(filepath=SRC)
scn = bpy.context.scene
# downscale every image (the blend is not saved afterwards)
for img in bpy.data.images:
    if img.size[0] == 0:
        continue
    lim = MAXT if "BaseColor" in img.name else MAXT // 2
    if "Normal" in img.name:
        lim = MAXT
    if img.size[0] > lim:
        img.scale(lim, lim)
# glass
clear = bpy.data.materials.get("M_Glass_Clear")
arch = bpy.data.materials.get("M_Glass_Arch")
objs = []
lods = {o.name[:-5]: o for o in scn.objects if o.name.endswith("_LOD1")}
for o in scn.objects:
    if o.type != 'MESH' or o.name.endswith("_LOD1"):
        continue
    if not (o.name.startswith("SM_") or o.name.startswith("ENV_")):
        continue
    src_name = o.get('source_asset', o.name).split(".")[0]
    if src_name in lods and len(o.data.polygons) > 4000:
        o.data = lods[src_name].data
    if arch and clear:
        for i, m in enumerate(o.data.materials):
            if m == arch:
                o.data.materials[i] = clear
    objs.append(o)
for o in bpy.context.view_layer.objects:
    o.select_set(False)
for o in objs:
    o.select_set(True)
bpy.context.view_layer.objects.active = objs[0]
bpy.ops.export_scene.gltf(filepath=OUT, export_format='GLB', use_selection=True, export_apply=True,
                          export_yup=True, export_image_format='JPEG', export_jpeg_quality=82,
                          export_lights=False, export_cameras=False)
print("WEB GLB", OUT, os.path.getsize(OUT) // 1024, "KB")
