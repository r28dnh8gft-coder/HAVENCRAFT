"""Shared bpy helpers: scene setup, collections, preview renders."""
import math
import os
import sys

import bpy
import bmesh
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config as C


# ------------------------------------------------------------------ file
def open_or_new():
    if os.path.exists(C.BLEND_FILE):
        bpy.ops.wm.open_mainfile(filepath=C.BLEND_FILE)
    else:
        bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.unit_settings.system = "METRIC"
    sc.unit_settings.scale_length = 1.0
    sc.unit_settings.length_unit = "METERS"
    return sc


def save():
    bpy.ops.wm.save_as_mainfile(filepath=C.BLEND_FILE, compress=True)
    print("saved", C.BLEND_FILE)


# ------------------------------------------------------------------ collections / objects
def collection(name, parent=None):
    col = bpy.data.collections.get(name)
    if col is None:
        col = bpy.data.collections.new(name)
    parent = parent or bpy.context.scene.collection
    if col.name not in [c.name for c in parent.children]:
        parent.children.link(col)
    return col


def clear_collection(col):
    for ob in list(col.objects):
        data = ob.data
        bpy.data.objects.remove(ob, do_unlink=True)
        if data is not None and getattr(data, "users", 1) == 0:
            if isinstance(data, bpy.types.Mesh):
                bpy.data.meshes.remove(data)
            elif isinstance(data, bpy.types.Curve):
                bpy.data.curves.remove(data)


def remove_object(name):
    ob = bpy.data.objects.get(name)
    if ob:
        data = ob.data
        bpy.data.objects.remove(ob, do_unlink=True)
        if isinstance(data, bpy.types.Mesh) and data.users == 0:
            bpy.data.meshes.remove(data)


def mesh_object(name, col, bm=None, verts=None, faces=None):
    remove_object(name)
    me = bpy.data.meshes.new(name)
    if bm is not None:
        bm.to_mesh(me)
    else:
        me.from_pydata(verts, [], faces)
    me.update()
    ob = bpy.data.objects.new(name, me)
    col.objects.link(ob)
    return ob


def empty(name, col, loc=(0, 0, 0), kind="PLAIN_AXES", size=0.2, parent=None):
    ob = bpy.data.objects.get(name)
    if ob is None:
        ob = bpy.data.objects.new(name, None)
        col.objects.link(ob)
    ob.empty_display_type = kind
    ob.empty_display_size = size
    ob.location = loc
    if parent:
        ob.parent = parent
    return ob


def shade_smooth(ob, angle=30.0):
    me = ob.data
    for p in me.polygons:
        p.use_smooth = True
    # Blender 4.1+: auto smooth via modifier node group; use the operator when available
    try:
        with bpy.context.temp_override(object=ob, active_object=ob, selected_objects=[ob],
                                       selected_editable_objects=[ob]):
            bpy.ops.object.shade_smooth_by_angle(angle=math.radians(angle), keep_sharp_edges=True)
    except Exception as e:  # pragma: no cover
        print("shade_smooth_by_angle failed:", e)


def simple_material(name, color, metallic=0.0, roughness=0.5, coat=0.0, emission=None, alpha=1.0,
                    transmission=0.0):
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*color, 1)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Coat Weight"].default_value = coat
    bsdf.inputs["Transmission Weight"].default_value = transmission
    bsdf.inputs["Alpha"].default_value = alpha
    if emission:
        bsdf.inputs["Emission Color"].default_value = (*emission[0], 1)
        bsdf.inputs["Emission Strength"].default_value = emission[1]
    if alpha < 1:
        mat.blend_method = "BLEND"
        mat.use_backface_culling = False
        try:
            mat.surface_render_method = "BLENDED"   # EEVEE Next
        except AttributeError:
            pass
    mat.diffuse_color = (*color, alpha)
    return mat


def assign(ob, mat):
    if mat.name not in [m.name for m in ob.data.materials if m]:
        ob.data.materials.append(mat)


# ------------------------------------------------------------------ preview studio
def _look_at(ob, target):
    d = Vector(target) - ob.location
    ob.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()


def setup_preview_studio():
    sc = bpy.context.scene
    col = collection("Preview_Studio")
    if not bpy.data.objects.get("Preview_Ground"):
        bpy.ops.mesh.primitive_plane_add(size=40)
        g = bpy.context.active_object
        g.name = "Preview_Ground"
        for c in g.users_collection:
            c.objects.unlink(g)
        col.objects.link(g)
        g.data.materials.append(simple_material("Preview_Ground_Mat", (0.36, 0.37, 0.39), roughness=0.6))
    lights = [("Preview_Key", (-4.5, -5.0, 6.0), 900, 4.0), ("Preview_Fill", (5.5, -2.0, 3.5), 350, 5.0),
              ("Preview_Rim", (1.0, 6.5, 4.5), 600, 4.0)]
    for name, loc, power, size in lights:
        ob = bpy.data.objects.get(name)
        if not ob:
            ld = bpy.data.lights.new(name, "AREA")
            ob = bpy.data.objects.new(name, ld)
            col.objects.link(ob)
        ob.data.energy = power
        ob.data.size = size
        ob.location = loc
        _look_at(ob, (0, 0, 0.6))
    w = sc.world or bpy.data.worlds.new("World")
    sc.world = w
    w.use_nodes = True
    bg = w.node_tree.nodes.get("Background")
    bg.inputs[0].default_value = (0.55, 0.58, 0.62, 1)
    bg.inputs[1].default_value = 0.6
    cam = bpy.data.objects.get("Preview_Camera")
    if not cam:
        cam = bpy.data.objects.new("Preview_Camera", bpy.data.cameras.new("Preview_Camera"))
        col.objects.link(cam)
    sc.camera = cam
    return cam


PREVIEW_VIEWS = {
    "front34": dict(loc=(-5.6, -7.4, 2.3), target=(0, -0.2, 0.62), lens=60),
    "side": dict(loc=(10.5, 0.0, 0.85), target=(0, 0.0, 0.75), lens=60, ortho=5.6),
    "rear34": dict(loc=(5.4, 7.6, 2.5), target=(0, 0.2, 0.65), lens=60),
    "top": dict(loc=(0, 0, 12.0), target=(0, 0.0, 0.0), lens=60, ortho=5.6),
}
EXTRA_VIEWS = {
    "nose": dict(loc=(-1.6, -4.6, 1.05), target=(0.0, -2.2, 0.55), lens=50),
    "tail": dict(loc=(1.7, 4.8, 1.2), target=(0.0, 2.3, 0.75), lens=50),
    "arch": dict(loc=(3.2, -2.6, 0.9), target=(0.9, -1.46, 0.55), lens=50),
    "wheel": dict(loc=(2.9, -1.20, 0.50), target=(0.9, -1.46, 0.38), lens=60),
    "cabin": dict(loc=(-0.05, 1.05, 1.28), target=(0.15, -0.6, 0.88), lens=18),
    "cockpit": dict(loc=(0.33, 0.12, 1.17), target=(0.22, -0.62, 0.93), lens=17),
    "cabin_side": dict(loc=(2.6, 0.35, 1.35), target=(0.2, -0.25, 0.8), lens=26),
}


def render_previews(stage, engine="BLENDER_EEVEE_NEXT", views=None, res=None):
    sc = bpy.context.scene
    cam = setup_preview_studio()
    hidden = []
    for ob in bpy.data.objects:
        if ob.name.startswith("Blueprint_") and not ob.hide_render:
            ob.hide_render = True
            hidden.append(ob)
    sc.render.engine = engine
    sc.render.resolution_x, sc.render.resolution_y = res or C.PREVIEW_RES
    sc.render.resolution_percentage = 100
    sc.render.image_settings.file_format = "PNG"
    sc.render.film_transparent = False
    if engine == "BLENDER_EEVEE_NEXT":
        sc.eevee.taa_render_samples = 16
        try:
            sc.eevee.use_shadows = True
        except AttributeError:
            pass
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = "AgX - Medium High Contrast"
    os.makedirs(C.PREVIEW_DIR, exist_ok=True)
    out = []
    allv = dict(PREVIEW_VIEWS, **EXTRA_VIEWS)
    for name, v in allv.items():
        if (views and name not in views) or (not views and name in EXTRA_VIEWS):
            continue
        cam.location = v["loc"]
        if name == "top":
            cam.rotation_euler = (0, 0, math.radians(90))
        else:
            _look_at(cam, v["target"])
        cam.data.type = "ORTHO" if v.get("ortho") else "PERSP"
        if v.get("ortho"):
            cam.data.ortho_scale = v["ortho"]
        cam.data.lens = v["lens"]
        cam.data.clip_end = 200
        path = os.path.join(C.PREVIEW_DIR, f"{stage}_{name}.png")
        sc.render.filepath = path
        bpy.ops.render.render(write_still=True)
        out.append(path)
        print("preview", path)
    return out
