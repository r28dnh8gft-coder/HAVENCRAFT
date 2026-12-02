"""HDRI-free lighting rig, render settings and cameras."""
import bpy
import math
from mathutils import Vector
import common as C


def render_settings(samples=128, res=(1920, 1080), pct=50):
    s = bpy.context.scene
    s.render.engine = 'CYCLES'
    cy = s.cycles
    cy.device = 'CPU'
    cy.samples = samples
    cy.use_adaptive_sampling = True
    cy.adaptive_threshold = 0.02
    cy.use_denoising = True
    cy.denoiser = 'OPENIMAGEDENOISE'
    cy.denoising_input_passes = 'RGB_ALBEDO_NORMAL'
    cy.max_bounces = 10
    cy.diffuse_bounces = 5
    cy.glossy_bounces = 4
    cy.transmission_bounces = 8
    cy.transparent_max_bounces = 16
    cy.caustics_reflective = False
    cy.caustics_refractive = False
    cy.sample_clamp_indirect = 8.0
    cy.blur_glossy = 1.0
    s.render.resolution_x, s.render.resolution_y = res
    s.render.resolution_percentage = pct
    s.render.image_settings.file_format = 'PNG'
    s.render.image_settings.color_depth = '8'
    s.view_settings.view_transform = 'AgX'
    s.view_settings.look = 'AgX - Medium High Contrast'
    s.view_settings.exposure = -0.5
    s.render.film_transparent = False


def world():
    w = bpy.data.worlds.get("World") or bpy.data.worlds.new("World")
    bpy.context.scene.world = w
    w.use_nodes = True
    nt = w.node_tree
    nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputWorld')
    bg = nt.nodes.new('ShaderNodeBackground')
    # simple vertical sky gradient (no HDRI): horizon haze -> blue zenith
    tc = nt.nodes.new('ShaderNodeTexCoord')
    sep = nt.nodes.new('ShaderNodeSeparateXYZ')
    ramp = nt.nodes.new('ShaderNodeValToRGB')
    nt.links.new(tc.outputs['Generated'], sep.inputs[0])
    nt.links.new(sep.outputs['Z'], ramp.inputs[0])
    cr = ramp.color_ramp
    cr.elements[0].position = 0.5
    cr.elements[0].color = (0.80, 0.84, 0.90, 1)
    cr.elements[1].position = 0.85
    cr.elements[1].color = (0.32, 0.45, 0.70, 1)
    nt.links.new(ramp.outputs['Color'], bg.inputs['Color'])
    bg.inputs['Strength'].default_value = 1.1
    # brighter sky only for camera rays (bright exterior like a real photo)
    lp = nt.nodes.new('ShaderNodeLightPath')
    bg2 = nt.nodes.new('ShaderNodeBackground')
    nt.links.new(ramp.outputs['Color'], bg2.inputs['Color'])
    bg2.inputs['Strength'].default_value = 6.0
    mx = nt.nodes.new('ShaderNodeMixShader')
    nt.links.new(lp.outputs['Is Camera Ray'], mx.inputs[0])
    nt.links.new(bg.outputs[0], mx.inputs[1])
    nt.links.new(bg2.outputs[0], mx.inputs[2])
    nt.links.new(mx.outputs[0], out.inputs[0])


def light(name, kind, loc, rot=(0, 0, 0), energy=100, color=(1, 1, 1), size=1.0, size_y=None, coll=None, **kw):
    ld = bpy.data.lights.new(name, kind)
    ld.energy = energy
    ld.color = color
    if kind == 'AREA':
        ld.shape = 'RECTANGLE' if size_y else 'SQUARE'
        ld.size = size
        if size_y:
            ld.size_y = size_y
    elif kind in ('POINT', 'SPOT'):
        ld.shadow_soft_size = size
    elif kind == 'SUN':
        ld.angle = math.radians(size)
    for k, v in kw.items():
        if k == 'is_portal':
            ld.cycles.is_portal = v
        else:
            setattr(ld, k, v)
    ob = bpy.data.objects.new(name, ld)
    C.link(ob, coll)
    ob.location = loc
    ob.rotation_euler = rot
    return ob


def rig():
    coll = C.collection("Lights")
    world()
    # late-afternoon sun coming through the glass wall (from +Y, slightly +X)
    sun = light("LGT_Sun", 'SUN', (4, 12, 8), energy=6.5, color=(1.0, 0.86, 0.70), size=1.2, coll=coll)
    elev, az = math.radians(24), math.radians(200)  # az: direction the light travels
    d = Vector((math.sin(az) * math.cos(elev), math.cos(az) * math.cos(elev) * 1, -math.sin(elev)))
    sun.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
    # light portal on the glass wall -> clean sky light sampling
    light("LGT_Portal", 'AREA', (4, 6.03, 1.6), rot=(math.radians(-90), 0, 0), size=8.0, size_y=3.2,
          coll=coll, is_portal=True)
    # soft cool skylight bounce from glass side, and a gentle warm room fill
    light("LGT_Fill_Window", 'AREA', (4, 5.6, 2.9), rot=(math.radians(-60), 0, 0), energy=250,
          color=(0.85, 0.9, 1.0), size=6.0, size_y=1.0, coll=coll)
    light("LGT_Fill_Room", 'AREA', (4, 2.0, 3.1), rot=(0, 0, 0), energy=100, color=(1.0, 0.9, 0.8),
          size=4.0, size_y=2.5, coll=coll)
    return coll


def look_cam(name, loc, target, lens=24.0, shift_y=0.0, shift_x=0.0, coll=None, level=True, dof=None):
    cd = bpy.data.cameras.new(name)
    cd.lens = lens
    cd.sensor_width = 36
    cd.shift_y = shift_y
    cd.shift_x = shift_x
    cd.clip_start = 0.05
    cd.clip_end = 100
    ob = bpy.data.objects.new(name, cd)
    C.link(ob, coll)
    ob.location = loc
    d = Vector(target) - Vector(loc)
    if level:
        th = math.atan2(-d.x, d.y)
        ob.rotation_euler = (math.radians(90), 0, th)
    else:
        ob.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
    if dof:
        cd.dof.use_dof = True
        cd.dof.focus_distance = d.length if dof is True else dof[0]
        cd.dof.aperture_fstop = 2.8 if dof is True else dof[1]
    return ob


def cameras():
    coll = C.collection("Cameras")
    cams = [
        look_cam("CAM_01_Hero", (7.55, 0.45, 1.30), (2.2, 4.9, 1.1), lens=21, shift_y=-0.04, coll=coll),
        look_cam("CAM_02_Living", (2.3, 0.55, 1.15), (2.3, 6.0, 1.0), lens=24, shift_y=-0.03, coll=coll),
        look_cam("CAM_03_Dining", (0.6, 5.3, 1.45), (6.8, 1.2, 1.1), lens=22, shift_y=-0.05, coll=coll),
        # close-ups for marketing
        look_cam("CAM_04_Armchair", (2.75, 2.05, 0.95), (3.85, 3.0, 0.45), lens=42, coll=coll, level=False,
                 dof=(1.45, 4.0)),
        look_cam("CAM_05_SofaDetail", (2.35, 3.05, 1.0), (2.85, 4.75, 0.55), lens=48, coll=coll, level=False,
                 dof=(1.7, 4.0)),
        look_cam("CAM_06_DiningDetail", (4.75, 2.35, 1.3), (6.3, 3.9, 0.85), lens=32, coll=coll, level=False,
                 dof=(2.2, 5.6)),
        look_cam("CAM_07_Console", (6.05, 1.55, 1.25), (7.9, 2.5, 1.15), lens=36, coll=coll, level=True),
    ]
    bpy.context.scene.camera = cams[0]
    return cams
