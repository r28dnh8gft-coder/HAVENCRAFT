"""Stage 9 — Cycles beauty renders.

Run: blender --background --python scripts/12_render.py [-- shot1,shot2,...]

Cycles, RENDER_SAMPLES (128) with OpenImageDenoise, filmic AgX.  Renders the full
quality source model (render subdivision levels), not the decimated LODs.

    01_front34 02_rear34 03_side 04_front 05_rear 06_top34 07_wheel 08_cockpit   1920x1080
    cover                                                                         2560x1440
    wireframe   (MID version: clay + wire overlay)                                1920x1080
    doors_open  (doors, hood and trunk open)                                      1920x1080
    color_blue / color_pearl_white / color_matte_grey                             1920x1080
"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy
import bmesh
from mathutils import Vector

import config as C
import common as U

OUT = C.RENDER_DIR
SHOTS = {
    "01_front34": dict(loc=(-5.2, -6.6, 1.35), target=(0.0, -0.25, 0.62), lens=55),
    "02_rear34": dict(loc=(5.0, 6.9, 1.55), target=(0.0, 0.25, 0.68), lens=55),
    "03_side": dict(loc=(12.0, 0.0, 0.95), target=(0.0, 0.0, 0.70), lens=58),
    "04_front": dict(loc=(0.0, -9.0, 1.05), target=(0.0, 0.0, 0.70), lens=65),
    "05_rear": dict(loc=(0.0, 9.0, 1.15), target=(0.0, 0.0, 0.75), lens=65),
    "06_top34": dict(loc=(-5.5, -5.0, 5.6), target=(0.0, 0.1, 0.4), lens=45),
    "07_wheel": dict(loc=(2.75, -2.55, 0.55), target=(0.87, -1.46, 0.38), lens=70),
    "08_cockpit": dict(loc=(0.20, 0.38, 1.22), target=(0.15, -0.65, 0.88), lens=20, interior=True),
    "cover": dict(loc=(-4.6, -5.4, 0.75), target=(0.1, -0.15, 0.70), lens=42, res=C.RENDER_COVER_RES, mood=True),
    "wireframe": dict(loc=(-5.2, -6.6, 1.35), target=(0.0, -0.25, 0.62), lens=55, wire=True),
    "doors_open": dict(loc=(-5.0, -6.2, 2.4), target=(0.0, -0.1, 0.70), lens=45, open=True),
    "color_blue": dict(loc=(-5.2, -6.6, 1.35), target=(0.0, -0.25, 0.62), lens=55, paint="blue"),
    "color_pearl_white": dict(loc=(-5.2, -6.6, 1.35), target=(0.0, -0.25, 0.62), lens=55, paint="pearl_white"),
    "color_matte_grey": dict(loc=(-5.2, -6.6, 1.35), target=(0.0, -0.25, 0.62), lens=55, paint="matte_grey"),
}


# ------------------------------------------------------------------ scene
def show(source=True, lod=None):
    vl = bpy.context.view_layer
    for lc in vl.layer_collection.children:
        if lc.name == "Source":
            lc.exclude = False
            lc.collection.hide_render = not source
            lc.hide_viewport = not source
        elif lc.name.startswith("VOLTA_AeroX_"):
            on = lod is not None and lc.name.endswith(lod)
            lc.exclude = not on
            lc.collection.hide_render = not on
    for name in ("Blueprints", "Cutters", "Wheel_Proto"):
        c = bpy.data.collections.get(name)
        if c:
            c.hide_render = True


def studio(mood=False):
    col = U.collection("Render_Studio")
    U.clear_collection(col)
    # cyclorama: floor curving up into a back wall (behind +X / +Y quadrant of the shots)
    bm = bmesh.new()
    R, W, L = 6.0, 40.0, 24.0
    prof = [(-L, 0.0), (L * 0.3, 0.0)]
    for k in range(1, 13):
        a = math.pi / 2 * k / 12
        prof.append((L * 0.3 + R * math.sin(a), R * (1 - math.cos(a))))
    prof.append((L * 0.3 + R, 14.0))
    rows = []
    for x in (-W / 2, W / 2):
        rows.append([bm.verts.new((x, y, z)) for (y, z) in prof])
    for i in range(len(prof) - 1):
        bm.faces.new((rows[0][i], rows[0][i + 1], rows[1][i + 1], rows[1][i]))
    me = bpy.data.meshes.new("Studio_Cyclorama")
    bm.to_mesh(me)
    bm.free()
    cyc = bpy.data.objects.new("Studio_Cyclorama", me)
    col.objects.link(cyc)
    for p in me.polygons:
        p.use_smooth = True
    cyc.rotation_euler = (0, 0, math.radians(35))     # wall sits behind the 3/4 views
    fm = bpy.data.materials.get("Studio_Floor") or bpy.data.materials.new("Studio_Floor")
    fm.use_nodes = True
    b = fm.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (0.045, 0.047, 0.052, 1) if mood else (0.18, 0.185, 0.2, 1)
    b.inputs["Roughness"].default_value = 0.32 if mood else 0.42
    b.inputs["Specular IOR Level"].default_value = 0.5
    me.materials.append(fm)

    def area(name, loc, rot, size, energy, color=(1, 1, 1), shape="RECTANGLE", sy=None, cam=False):
        ld = bpy.data.lights.new(name, "AREA")
        ld.shape = shape
        ld.size = size
        if sy:
            ld.size_y = sy
        ld.energy = energy
        ld.color = color
        ob = bpy.data.objects.new(name, ld)
        col.objects.link(ob)
        ob.location = loc
        ob.rotation_euler = rot
        ob.visible_camera = cam
        return ob

    k = 0.6 if mood else 1.0
    area("Studio_Top_Softbox", (0, 0, 6.5), (0, 0, 0), 5.0, 1900 * k, sy=2.2)
    area("Studio_Strip_Left", (4.5, -1.0, 2.6), (0, math.radians(62), 0), 0.5, 650 * k, sy=7.0)
    area("Studio_Strip_Right", (-4.5, -1.0, 2.6), (0, math.radians(-62), 0), 0.5, 650 * k, sy=7.0)
    area("Studio_Rim", (1.5, 7.5, 3.0), (math.radians(-60), 0, math.radians(170)), 4.0, 1600 * k,
         color=(0.85, 0.9, 1.0))
    area("Studio_Front_Fill", (-2.5, -8.0, 1.6), (math.radians(80), 0, math.radians(-15)), 5.0, 300 * k, sy=2.0)
    w = bpy.context.scene.world or bpy.data.worlds.new("World")
    bpy.context.scene.world = w
    w.use_nodes = True
    bg = w.node_tree.nodes["Background"]
    bg.inputs[0].default_value = (0.02, 0.022, 0.026, 1) if mood else (0.30, 0.32, 0.35, 1)
    bg.inputs[1].default_value = 0.3 if mood else 0.4
    return col


def cabin_fill(col):
    ld = bpy.data.lights.new("Studio_Cabin_Fill", "AREA")
    ld.size, ld.size_y, ld.shape, ld.energy = 0.9, 1.4, "RECTANGLE", 60
    ob = bpy.data.objects.new("Studio_Cabin_Fill", ld)
    col.objects.link(ob)
    ob.location = (0.0, 0.1, 1.38)
    ob.visible_camera = False


def setup_cycles(res):
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    cy = sc.cycles
    cy.device = "CPU"
    cy.samples = C.RENDER_SAMPLES
    cy.use_adaptive_sampling = True
    cy.adaptive_threshold = 0.02
    cy.use_denoising = C.RENDER_DENOISE
    try:
        cy.denoiser = "OPENIMAGEDENOISE"
    except TypeError:
        pass
    cy.max_bounces = 10
    cy.glossy_bounces = 6
    cy.transmission_bounces = 10
    cy.transparent_max_bounces = 24
    cy.caustics_reflective = False
    cy.caustics_refractive = False
    cy.blur_glossy = 0.5
    sc.render.use_persistent_data = True
    sc.render.resolution_x, sc.render.resolution_y = res
    sc.render.resolution_percentage = 100
    sc.render.film_transparent = False
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_depth = "8"
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = "AgX - Medium High Contrast"
    sc.render.threads_mode = "AUTO"
    sc.view_settings.exposure = -0.2


def camera(shot):
    cam = bpy.data.objects.get("Render_Camera")
    if cam is None:
        cam = bpy.data.objects.new("Render_Camera", bpy.data.cameras.new("Render_Camera"))
        U.collection("Render_Studio").objects.link(cam)
    cam.location = shot["loc"]
    d = Vector(shot["target"]) - Vector(shot["loc"])
    cam.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    cam.data.lens = shot["lens"]
    cam.data.clip_start = 0.02
    cam.data.clip_end = 200
    cam.data.dof.use_dof = shot.get("interior", False) is False and "wheel" not in str(shot.get("lens"))
    cam.data.dof.focus_distance = d.length
    cam.data.dof.aperture_fstop = 11 if not shot.get("mood") else 5.6
    bpy.context.scene.camera = cam
    return cam


# ------------------------------------------------------------------ variants
def set_paint(key):
    m = bpy.data.materials["Paint_Body"]
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*C.PAINT_COLORS[key], 1)
    matte = key == "matte_grey"
    b.inputs["Coat Weight"].default_value = 0.0 if matte else 1.0
    b.inputs["Roughness"].default_value = 0.55 if matte else (0.25 if key == "pearl_white" else 0.32)
    b.inputs["Metallic"].default_value = 0.35 if key == "pearl_white" else 0.75
    # matte: no flake sparkle
    for l in list(m.node_tree.links):
        if l.to_socket == b.inputs["Normal"] and matte:
            m.node_tree.links.remove(l)


def open_parts(state):
    ang = {"Door_FL": -1.1, "Door_RL": -1.1, "Door_FR": 1.1, "Door_RR": 1.1}
    for n, a in ang.items():
        for nm in (n, "Glass_" + n):
            ob = bpy.data.objects.get(nm)
            if ob:
                ob.rotation_euler.z = a if state else 0.0
    bpy.data.objects["Hood"].rotation_euler.x = -0.95 if state else 0.0
    bpy.data.objects["Trunk"].rotation_euler.x = 1.05 if state else 0.0


def wire_setup():
    """MID version in white clay with a dark wire overlay (Wireframe modifier copies)."""
    show(source=False, lod="MID")
    col = U.collection("Render_Wire")
    U.clear_collection(col)
    clay = bpy.data.materials.get("Render_Clay") or bpy.data.materials.new("Render_Clay")
    clay.use_nodes = True
    clay.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.75, 0.76, 0.78, 1)
    clay.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.55
    wire = bpy.data.materials.get("Render_Wire") or bpy.data.materials.new("Render_Wire")
    wire.use_nodes = True
    wb = wire.node_tree.nodes["Principled BSDF"]
    wb.inputs["Base Color"].default_value = (0.02, 0.06, 0.12, 1)
    wb.inputs["Emission Color"].default_value = (0.05, 0.35, 0.8, 1)
    wb.inputs["Emission Strength"].default_value = 0.0
    for ob in list(bpy.data.collections["VOLTA_AeroX_MID"].all_objects):
        if ob.type != "MESH":
            continue
        for s in ob.material_slots:
            s.link = "OBJECT"
            s.material = clay
        w = ob.copy()
        w.data = ob.data
        col.objects.link(w)
        w.parent = None
        w.matrix_world = ob.matrix_world.copy()
        for s in w.material_slots:
            s.link = "OBJECT"
            s.material = wire
        m = w.modifiers.new("Wire", "WIREFRAME")
        m.thickness = 0.0022
        m.use_replace = True
        m.use_even_offset = False      # even offset spikes on sliver triangles after decimation
        m.use_relative_offset = False


def render(name, shot, pct=100):
    res = shot.get("res", C.RENDER_RES)
    setup_cycles(res)
    bpy.context.scene.render.resolution_percentage = pct
    camera(shot)
    path = os.path.join(OUT, f"{name}.png")
    bpy.context.scene.render.filepath = path
    bpy.ops.render.render(write_still=True)
    print("RENDER", path)


def main():
    U.open_or_new()
    os.makedirs(OUT, exist_ok=True)
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    names = args[0].split(",") if args and args[0] else list(SHOTS)
    if len(args) > 1:
        C.RENDER_SAMPLES = int(args[1])
    pct = int(args[2]) if len(args) > 2 else 100
    for name in names:
        shot = SHOTS[name]
        show(source=True)
        col = studio(mood=shot.get("mood", False))
        if shot.get("interior"):
            cabin_fill(col)
        set_paint(shot.get("paint", C.PAINT_DEFAULT))
        open_parts(shot.get("open", False))
        if shot.get("wire"):
            wire_setup()
        render(name, shot, pct)
        if shot.get("wire"):
            U.clear_collection(U.collection("Render_Wire"))
    # never saved: the render setup stays out of car.blend


if __name__ == "__main__":
    main()
