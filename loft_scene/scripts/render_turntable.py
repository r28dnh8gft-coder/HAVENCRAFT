"""Studio turntable sheet of a hero asset (default: sofa): 4 angles on a
cyclorama, composed into one 1920x1080 image.

  python render_turntable.py <baked.blend> <out.png> [asset] [samples]
"""
import sys
import os
import math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy
import numpy as np
from mathutils import Vector
import common as C
import lighting

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
SRC, OUT = argv[0], argv[1]
ASSET = argv[2] if len(argv) > 2 else "SM_Sofa_L"
SAMPLES = int(argv[3]) if len(argv) > 3 else 128

bpy.ops.wm.open_mainfile(filepath=SRC)
src = bpy.data.objects[ASSET]
st = bpy.data.scenes.new("Studio")
w = bpy.context.scene.world
st.world = w
coll = st.collection
ob = bpy.data.objects.new(ASSET + "_studio", src.data)
coll.objects.link(ob)
dims = src.dimensions
R = max(dims.x, dims.y) * 0.5
# cyclorama: floor + curved back
import bmesh
bm = bmesh.new()
prof = [(-6, 0)] + [(0 + 2 * math.sin(a), 2 - 2 * math.cos(a)) for a in [i * math.pi / 2 / 12 for i in range(13)]] + [(2, 6)]
rows = []
for x in (-8, 8):
    rows.append([bm.verts.new((x, y + 2.5, z)) for (y, z) in prof])
for i in range(len(prof) - 1):
    bm.faces.new((rows[0][i], rows[1][i], rows[1][i + 1], rows[0][i + 1]))
cyc = bpy.data.objects.new("Cyclorama", bpy.data.meshes.new("Cyclorama"))
bm.to_mesh(cyc.data)
bm.free()
for p in cyc.data.polygons:
    p.use_smooth = True
coll.objects.link(cyc)
mat = bpy.data.materials.new("M_Studio")
mat.use_nodes = True
pr = [n for n in mat.node_tree.nodes if n.type == 'BSDF_PRINCIPLED'][0]
pr.inputs['Base Color'].default_value = (0.36, 0.35, 0.33, 1)
pr.inputs['Roughness'].default_value = 0.8
cyc.data.materials.append(mat)


def area(name, loc, energy, size, color=(1, 1, 1)):
    ld = bpy.data.lights.new(name, 'AREA')
    ld.energy, ld.size, ld.color = energy, size, color
    o = bpy.data.objects.new(name, ld)
    coll.objects.link(o)
    o.location = loc
    d = Vector((0, 0, 0.4)) - Vector(loc)
    o.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
    return o


area("Key", (-2.5, -3.0, 3.0), 380, 2.5, (1.0, 0.95, 0.88))
area("Fill", (3.0, -2.5, 1.8), 120, 3.0, (0.9, 0.95, 1.0))
area("Rim", (1.5, 1.8, 3.0), 220, 2.0)
st.render.engine = 'CYCLES'
cy = st.cycles
cy.samples = SAMPLES
cy.use_denoising = True
cy.denoiser = 'OPENIMAGEDENOISE'
cy.use_adaptive_sampling = True
st.view_settings.view_transform = 'AgX'
st.view_settings.look = 'AgX - Medium High Contrast'
st.render.resolution_x, st.render.resolution_y = 960, 540
st.render.resolution_percentage = 100
cd = bpy.data.cameras.new("TT")
cd.lens = 50
cam = bpy.data.objects.new("CAM_Turntable", cd)
coll.objects.link(cam)
st.camera = cam
dist = R * 4.2 + 1.0
tiles = []
# camera stays in front of the cyclorama; the asset turns (true turntable)
cam.location = (0, -dist, 1.25)
for i, az in enumerate((35, -35, 145, -145)):
    ob.rotation_euler = (0, 0, math.radians(az))
    tgt = Vector((0, 0, dims.z * 0.42))
    cam.rotation_euler = (tgt - cam.location).to_track_quat('-Z', 'Y').to_euler()
    path = OUT.replace(".png", f"_{i}.png")
    st.render.filepath = path
    bpy.ops.render.render(write_still=True, scene=st.name)
    tiles.append(path)
    print("TILE", path)
# compose 2x2
imgs = [bpy.data.images.load(p) for p in tiles]
H, W = 540, 960
sheet = np.zeros((H * 2, W * 2, 4), dtype=np.float32)
for k, im in enumerate(imgs):
    a = np.array(im.pixels[:], dtype=np.float32).reshape(H, W, 4)
    r, c = divmod(k, 2)
    sheet[(1 - r) * H:(2 - r) * H, c * W:(c + 1) * W] = a
out = bpy.data.images.new("sheet", W * 2, H * 2, alpha=False)
out.pixels[:] = sheet.ravel()
out.filepath_raw = OUT
out.file_format = 'PNG'
out.save()
for p in tiles:
    os.remove(p)
print("TURNTABLE", OUT)
