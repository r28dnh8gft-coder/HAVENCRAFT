"""Stage 2b — body details.

Run: blender --background --python scripts/04_details.py [-- --no-render]

Front : full-width 4.5 cm LED strip, headlight blocks (5 projectors, reflectors,
        black base, segmented DRL, amber indicator), closed panel with slats,
        radar, honeycomb intake (Array), air curtains, splitter, 6 sensors, plate.
Side  : flush door handles with light, camera pods, charge port (door + CCS2
        socket), side-skirt chrome insert.
Rear  : full-width tail-light strip with 40 micro segments (Array + Curve),
        reverse lights, VOLTA badge (text -> mesh, 2 mm), plate niche + lights,
        camera, sensors, reflectors, fog lights, diffuser with 4 fins.
Top   : antenna fin, wipers.
Openings in the panels are Boolean (fast solver) modifiers after Solidify, so the
panel base meshes stay all-quad.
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

FRONT_PANELS = ["Bumper_Front", "Hood", "Fender_FL", "Fender_FR"]
REAR_PANELS = ["Bumper_Rear", "Trunk", "Quarter_RL", "Quarter_RR"]


# ------------------------------------------------------------------ materials
def mats():
    M = {}
    M["paint"] = bpy.data.materials["Paint_Body"]
    M["black"] = bpy.data.materials["Paint_Black_Gloss"]
    M["plastic"] = bpy.data.materials["Plastic_Black_Matte"]
    M["chrome"] = U.simple_material("Chrome", (0.95, 0.95, 0.96), 1.0, 0.04)
    M["alu"] = U.simple_material("Aluminum_Brushed", (0.62, 0.63, 0.65), 1.0, 0.28)
    M["lens"] = U.simple_material("Glass_Light_Lens", (0.95, 0.95, 0.95), 0.0, 0.0, transmission=1.0, alpha=0.12)
    on = 1.0 if C.LIGHTS_ON else 0.0
    M["white"] = U.simple_material("Light_Front_White", (0.9, 0.92, 1.0), 0, 0.3, emission=((0.85, 0.9, 1.0), 12 * on))
    M["red"] = U.simple_material("Light_Rear_Red", (0.35, 0.0, 0.0), 0, 0.3, emission=((1.0, 0.02, 0.01), 10 * on))
    M["amber"] = U.simple_material("Light_Indicator_Amber", (0.5, 0.25, 0.0), 0, 0.3,
                                   emission=((1.0, 0.45, 0.0), 0.0))
    M["reverse"] = U.simple_material("Light_Reverse_White", (0.8, 0.8, 0.8), 0, 0.3, emission=((1, 1, 1), 0.0))
    M["red_lens"] = U.simple_material("Glass_Light_Lens_Red", (0.5, 0.01, 0.01), 0.0, 0.05, transmission=0.6,
                                      alpha=0.55)
    M["reflector"] = U.simple_material("Reflector_Red", (0.45, 0.01, 0.01), 0.3, 0.2)
    M["housing"] = U.simple_material("Light_Housing_Black", (0.01, 0.01, 0.012), 0.2, 0.35)
    M["plate"] = U.simple_material("Plate_Blank", (0.85, 0.85, 0.85), 0.0, 0.4)
    M["glass_dark"] = U.simple_material("Glass_Camera_Lens", (0.0, 0.0, 0.0), 0.0, 0.02)
    M["soft_light"] = U.simple_material("Light_Handle_White", (0.8, 0.85, 0.9), 0, 0.4,
                                        emission=((0.7, 0.85, 1.0), 3 * on))
    return M


def cutter_col():
    col = U.collection("Cutters")
    return col


# ------------------------------------------------------------------ front
def front(col, M, S):
    cc = cutter_col()
    made = []
    # --- LED strip
    z0, h = 0.610, C.HEADLIGHT_STRIP_HEIGHT
    xw = 0.61
    cut = K.prism("Cut_LED_Strip", cc, K.rounded_rect(0, z0, 2 * xw, h, 0.006, 2), "y", -2.7, -2.24)
    K.add_boolean("Bumper_Front", cut)
    rect = lambda x0, x1, za, zb: ((x0, za), (x1, za), (x1, zb), (x0, zb))
    made.append(K.conform_grid("Headlight_Strip_Base", col, S, rect(-xw - 0.01, xw + 0.01, z0 - h / 2 - 0.006, z0 + h / 2 + 0.006),
                               "front", 24, 2, offset=-0.024, mat=M["housing"]))
    made.append(K.conform_grid("Headlight_Strip_LED", col, S, rect(-xw + 0.004, xw - 0.004, z0 - 0.007, z0 + 0.007),
                               "front", 24, 1, offset=-0.012, mat=M["white"], thickness=0.004))
    made.append(K.conform_grid("Headlight_Strip_Lens", col, S, rect(-xw, xw, z0 - h / 2, z0 + h / 2),
                               "front", 24, 2, offset=-0.0015, mat=M["lens"], thickness=0.003))
    # --- headlight blocks (left = +X, mirrored to the right)
    quad = ((0.585, 0.545), (0.795, 0.585), (0.805, 0.660), (0.585, z0 + h / 2))
    cut = K.prism("Cut_Headlight_L", cc, quad, "y", -2.7, -2.20)
    K.add_boolean("Bumper_Front", cut)
    cutR = K.prism("Cut_Headlight_R", cc, [(-x, z) for x, z in quad][::-1], "y", -2.7, -2.20)
    K.add_boolean("Bumper_Front", cutR)
    left = []
    left.append(K.conform_grid("Headlight_L_Base", col, S, quad, "front", 8, 4, offset=-0.042, mat=M["housing"]))
    left.append(K.conform_grid("Headlight_L_Lens", col, S, quad, "front", 8, 4, offset=-0.0015, mat=M["lens"],
                               thickness=0.003))
    # 5 projectors with chrome reflectors
    for k in range(C.HEADLIGHT_PROJECTORS):
        t = (k + 0.5) / C.HEADLIGHT_PROJECTORS
        x = 0.600 + 0.180 * t
        z = 0.572 + 0.032 * t
        loc, nor = S.hit(x, z, "front")
        if loc is None:
            continue
        c = loc + nor * -0.026
        left.append(K.cylinder(f"Headlight_L_Reflector_{k}", col, c + Vector((0, 0.010, 0)), 0.0175, 0.016, "y",
                               16, M["chrome"], r2=0.010))
        left.append(K.cylinder(f"Headlight_L_Projector_{k}", col, c, 0.0125, 0.010, "y", 16, M["lens"]))
        left.append(K.cylinder(f"Headlight_L_Emitter_{k}", col, c + Vector((0, 0.006, 0)), 0.008, 0.002, "y", 16,
                               M["white"]))
    # segmented DRL along the top edge
    for k in range(8):
        t = (k + 0.5) / 8
        x = 0.600 + 0.195 * t
        z = (z0 + h / 2 - 0.010) + (0.648 - (z0 + h / 2 - 0.010)) * t
        loc, nor = S.hit(x, z, "front")
        if loc is None:
            continue
        b = K.box(f"Headlight_L_DRL_{k}", col, loc + nor * -0.012, (0.020, 0.006, 0.007), M["white"])
        left.append(b)
    # amber indicator along the lower edge
    left.append(K.conform_grid("Headlight_L_Indicator", col, S,
                               ((0.600, 0.553), (0.785, 0.588), (0.787, 0.598), (0.600, 0.564)), "front", 8, 1,
                               offset=-0.014, mat=M["amber"], thickness=0.003))
    for ob in left:
        if ob is None:
            continue
        made.append(ob)
        made.append(K.mirror_object(ob, ob.name.replace("_L_", "_R_").replace("_L", "_R")))

    # --- closed panel with slats + radar
    made.append(K.conform_grid("Front_Panel_Gloss", col, S, rect(-0.50, 0.50, 0.468, 0.566), "front", 20, 3,
                               offset=0.0012, mat=M["black"], thickness=0.002))
    for k in range(5):
        zc = 0.478 + k * 0.019
        half = 0.47 - 0.035 * k
        for side, (xa, xb) in (("L", (0.075, half)), ("R", (-half, -0.075))):
            made.append(K.conform_grid(f"Front_Slat_{k}_{side}", col, S, rect(xa, xb, zc, zc + 0.006), "front", 10, 1,
                                       offset=0.0035, mat=M["alu"], thickness=0.002))
    made.append(K.conform_grid("Radar_Cover", col, S, rect(-0.055, 0.055, 0.482, 0.552), "front", 4, 3,
                               offset=0.0022, mat=M["housing"], thickness=0.002, subdiv=1))
    # --- intake with honeycomb (Array)
    iz0, iz1, ix = 0.338, 0.452, 0.56
    cut = K.prism("Cut_Intake", cc, K.rounded_rect(0, (iz0 + iz1) / 2, 2 * ix, iz1 - iz0, 0.03, 3), "y", -2.7, -2.20)
    K.add_boolean("Bumper_Front", cut)
    loc, _ = S.hit(0.0, (iz0 + iz1) / 2, "front")
    yi = loc.y + 0.022
    r = 0.012
    cell = []
    for cx, cz in ((0.0, 0.0), (1.5 * r, math.sqrt(3) / 2 * r)):
        ring0 = [Vector((cx + r * math.cos(math.radians(60 * k)), yi, cz + r * math.sin(math.radians(60 * k))))
                 for k in range(6)]
        ring1 = [p + Vector((0, 0.014, 0)) for p in ring0]
        cell.append((ring0, ring1))
    bm = bmesh.new()
    for ring0, ring1 in cell:
        a = [bm.verts.new(p) for p in ring0]
        b = [bm.verts.new(p) for p in ring1]
        for i in range(6):
            j = (i + 1) % 6
            bm.faces.new((a[i], a[j], b[j], b[i]))
    hc = U.mesh_object("Intake_Honeycomb", col, bm=bm)
    bm.free()
    hc.data.materials.append(M["black"])
    so = hc.modifiers.new("Solidify", "SOLIDIFY")
    so.thickness = 0.0016
    ax = hc.modifiers.new("Array_X", "ARRAY")
    ax.use_relative_offset = False
    ax.use_constant_offset = True
    ax.constant_offset_displace = (3 * r, 0, 0)
    ax.count = int(2 * ix / (3 * r)) + 1
    az = hc.modifiers.new("Array_Z", "ARRAY")
    az.use_relative_offset = False
    az.use_constant_offset = True
    az.constant_offset_displace = (0, 0, math.sqrt(3) * r)
    az.count = int((iz1 - iz0) / (math.sqrt(3) * r)) + 2
    hc.location = (-ix, 0, iz0)
    made.append(hc)
    made.append(K.box("Intake_Back", col, (0, yi + 0.03, (iz0 + iz1) / 2), (2 * ix + 0.04, 0.004, iz1 - iz0 + 0.04),
                      M["plastic"]))
    # plate on a bracket in front of the honeycomb
    loc, _ = S.hit(0.0, 0.39, "front")
    py = loc.y - 0.010
    made.append(K.box("Plate_Front", col, (0, py, 0.393), (0.52, 0.003, 0.11), M["plate"]))
    made.append(K.box("Plate_Front_Frame", col, (0, py + 0.004, 0.393), (0.54, 0.006, 0.124), M["plastic"]))
    # air curtains
    for side, sx in (("L", 1), ("R", -1)):
        outline = K.rounded_rect(sx * 0.745, 0.42, 0.055, 0.16, 0.02, 2)
        cut = K.prism(f"Cut_AirCurtain_{side}", cc, outline if sx > 0 else outline, "y", -2.7, -2.15)
        K.add_boolean("Bumper_Front", cut)
        made.append(K.conform_grid(f"AirCurtain_{side}_Duct", col, S,
                                   rect(sx * 0.715, sx * 0.775, 0.335, 0.505) if sx > 0 else
                                   rect(-0.775, -0.715, 0.335, 0.505), "front", 2, 4, offset=-0.035, mat=M["plastic"]))
    # splitter (gloss black blade following the lower lip)
    rings = []
    xs = [-0.80 + 1.60 * k / 32 for k in range(33)]
    for x in xs:
        loc, _ = S.hit(x, 0.322, "front")
        if loc is None:
            continue
        y0 = loc.y
        zt = 0.312
        rings.append([Vector((x, y0 + 0.05, zt)), Vector((x, y0 - 0.045, zt - 0.004)),
                      Vector((x, y0 - 0.045, zt - 0.014)), Vector((x, y0 + 0.05, zt - 0.012))])
    made.append(K.loft("Splitter_Front", col, rings, mat=M["black"]))
    # parking sensors (6) and radar
    for k, (x, z) in enumerate(((0.60, 0.405), (-0.60, 0.405), (0.68, 0.410), (-0.68, 0.410), (0.83, 0.42),
                                (-0.83, 0.42))):
        loc, nor = S.hit(x, z, "front")
        if loc is not None:
            s = K.cylinder(f"Sensor_Front_{k + 1}", col, loc - nor * 0.002, 0.011, 0.008, "y", 16, M["paint"])
            made.append(s)
    for ob in made:
        if ob is not None and ob.parent is None:
            K.parent_keep(ob, bpy.data.objects["Bumper_Front"])
    return made


# ------------------------------------------------------------------ side
def side(col, M, S_l):
    made = []
    rect = lambda a0, a1, b0, b1: ((a0, b0), (a1, b0), (a1, b1), (a0, b1))
    # flush door handles with light strip
    for door, y in (("Door_FL", -0.50), ("Door_RL", 0.60)):
        z = D.section_controls(y)[0][6][1] - 0.088
        parts = [
            K.conform_grid(f"{door}_Handle_Slit", col, S_l, rect(y - 0.134, y + 0.134, z - 0.0165, z + 0.0165), "left",
                           8, 2, offset=0.0003, mat=M["housing"], thickness=0.0006),
            K.conform_grid(f"{door}_Handle", col, S_l, rect(y - 0.13, y + 0.13, z - 0.0125, z + 0.0125), "left", 8, 2,
                           offset=0.0012, mat=M["paint"], thickness=0.0010, subdiv=2),
            K.conform_grid(f"{door}_Handle_Light", col, S_l, rect(y - 0.12, y + 0.12, z - 0.0158, z - 0.0138),
                           "left", 8, 1, offset=0.0010, mat=M["soft_light"], thickness=0.0006),
        ]
        dob = bpy.data.objects[door]
        for p in parts:
            if p is None:
                continue
            K.parent_keep(p, dob)
            made.append(p)
            rname = p.name.replace("Door_FL", "Door_FR").replace("Door_RL", "Door_RR")
            m = K.mirror_object(p, rname)
            K.parent_keep(m, bpy.data.objects[door[:-1] + "R"])
            made.append(m)
    # camera pods instead of mirrors
    y0, zb = -0.895, 1.0
    loc, nor = S_l.hit(y0, zb, "left")
    base = loc
    rings = []
    for k in range(7):
        t = k / 6
        x = base.x - 0.01 + 0.115 * t
        z = base.z + 0.035 * t * t
        chord = 0.075 - 0.035 * t
        th = 0.018 - 0.008 * t
        rings.append([Vector((x, y0 - chord * 0.5, z)), Vector((x, y0 - chord * 0.1, z + th / 2)),
                      Vector((x, y0 + chord * 0.5, z)), Vector((x, y0 - chord * 0.1, z - th / 2))])
    arm = K.loft("Camera_Pod_L_Arm", col, rings, mat=M["black"])
    pc = Vector((base.x + 0.112, y0 + 0.005, base.z + 0.036))
    caps = []
    for k in range(9):
        t = k / 8
        yy = pc.y - 0.055 + 0.11 * t
        rr = 0.019 * math.sin(math.pi * (0.06 + 0.88 * t)) ** 0.6
        caps.append(K.circle(Vector((pc.x, yy, pc.z)), rr, 12, "y", scale=(1.25, 1.0)))
    pod = K.loft("Camera_Pod_L", col, caps, mat=M["black"])
    lens = K.cylinder("Camera_Pod_L_Lens", col, Vector((pc.x, pc.y + 0.052, pc.z)), 0.0065, 0.004, "y", 12,
                      M["glass_dark"])
    for p in (arm, pod, lens):
        K.parent_keep(p, bpy.data.objects["Door_FL"])
        made.append(p)
        m = K.mirror_object(p, p.name.replace("_L", "_R"))
        K.parent_keep(m, bpy.data.objects["Door_FR"])
        made.append(m)
    # charge port on the front-left fender
    cy, cz, w, h = -2.015, 0.648, 0.118, 0.098
    cc = cutter_col()
    outline = K.rounded_rect(cy, cz, w + 0.006, h + 0.006, 0.014, 3)
    cut = K.prism("Cut_ChargePort", cc, outline, "x", 0.70, 1.30)
    K.add_boolean("Fender_FL", cut)
    door = K.conform_grid("Charge_Port_Door", col, S_l, rect(cy - w / 2, cy + w / 2, cz - h / 2, cz + h / 2), "left",
                          6, 5, offset=0.0, mat=M["paint"], thickness=0.003, subdiv=2)
    loc, nor = S_l.hit(cy, cz, "left")
    sx = loc.x
    pocket = K.loft("Charge_Port_Pocket", col,
                    [[Vector((sx - 0.055, p[0], p[1])) for p in K.rounded_rect(cy, cz, w, h, 0.012, 3)],
                     [Vector((sx + 0.004, p[0], p[1])) for p in K.rounded_rect(cy, cz, w + 0.004, h + 0.004, 0.014, 3)]],
                    cap_end=False, mat=M["plastic"])
    sock = []
    # Type 2 upper part: round housing with 7 contacts
    tc = Vector((sx - 0.030, cy, cz + 0.016))
    sock.append(K.cylinder("Charge_Socket_AC_Housing", col, tc, 0.026, 0.040, "x", 20, M["housing"]))
    for k, (dy, dz, rr) in enumerate([(0, 0.013, 0.0035), (-0.012, 0.005, 0.0035), (0.012, 0.005, 0.0035),
                                      (-0.008, -0.010, 0.0035), (0.008, -0.010, 0.0035), (-0.004, 0.0, 0.002),
                                      (0.004, 0.0, 0.002)]):
        sock.append(K.cylinder(f"Charge_Socket_Pin_{k + 1}", col, tc + Vector((0.020, dy, dz)), rr, 0.010, "x", 10,
                               M["chrome"]))
    # CCS lower DC part: two large contacts
    dc = Vector((sx - 0.030, cy, cz - 0.030))
    sock.append(K.box("Charge_Socket_DC_Housing", col, dc, (0.040, 0.060, 0.026), M["housing"]))
    for k, dy in enumerate((-0.015, 0.015)):
        sock.append(K.cylinder(f"Charge_Socket_DC_Pin_{k + 1}", col, dc + Vector((0.021, dy, 0)), 0.0055, 0.008, "x",
                               12, M["chrome"]))
    fender = bpy.data.objects["Fender_FL"]
    for p in [pocket] + sock:
        K.parent_keep(p, fender)
        made.append(p)
    # charge-port door pivot on its front edge (vertical hinge)
    hinge = Vector((sx, cy - w / 2, cz))
    me = door.data
    me.transform(__import__("mathutils").Matrix.Translation(-hinge))
    door.location = hinge
    K.parent_keep(door, fender)
    made.append(door)
    # side-skirt chrome inserts
    for sname, axis, sgn in (("Side_Skirt_L", "left", 1), ("Side_Skirt_R", "right", -1)):
        surf = S_l if axis == "left" else K.Surface(["Side_Skirt_R"])
        z1 = D.bottom_z(0.0) + 0.112
        st = K.conform_grid(f"{sname}_Chrome", col, surf, rect(-0.86, 0.86, z1 - 0.010, z1), axis, 40, 1,
                            offset=0.0015, mat=M["chrome"], thickness=0.002)
        if st:
            K.parent_keep(st, bpy.data.objects[sname])
            made.append(st)
    return made


# ------------------------------------------------------------------ rear
def rear(col, M, S):
    cc = cutter_col()
    made = []
    rect = lambda x0, x1, za, zb: ((x0, za), (x1, za), (x1, zb), (x0, zb))
    z0, h, xw = C.TAILLIGHT_STRIP_Z, C.TAILLIGHT_STRIP_HEIGHT, 0.80
    cut = K.prism("Cut_Taillight", cc, K.rounded_rect(0, z0, 2 * xw, h, 0.008, 2), "y", 2.20, 2.80)
    for t in ("Trunk", "Quarter_RL", "Quarter_RR"):
        K.add_boolean(t, cut, f"Cut_Taillight")
    made.append(K.conform_grid("Taillight_Base", col, S, rect(-xw - 0.01, xw + 0.01, z0 - h / 2 - 0.008, z0 + h / 2 + 0.008),
                               "rear", 32, 2, offset=-0.028, mat=M["housing"]))
    made.append(K.conform_grid("Taillight_Lens", col, S, rect(-xw, xw, z0 - h / 2, z0 + h / 2), "rear", 32, 2,
                               offset=-0.0015, mat=M["red_lens"], thickness=0.003))
    # 40 micro segments: one segment + Array (fit length) + Curve following the tail surface
    n = C.TAILLIGHT_SEGMENTS
    pitch = 2 * xw / n
    seg = K.box("Taillight_Segments", col, (0, 0, 0), (pitch * 0.82, 0.008, h * 0.50), M["red"])
    me = seg.data
    me.transform(__import__("mathutils").Matrix.Translation((pitch * 0.41, 0, 0)))
    arr = seg.modifiers.new("Array", "ARRAY")
    arr.count = n
    arr.use_relative_offset = False
    arr.use_constant_offset = True
    arr.constant_offset_displace = (pitch, 0, 0)
    pts = []
    for k in range(33):
        x = -xw + 2 * xw * k / 32
        loc, nor = S.hit(x, z0 + 0.006, "rear")
        pts.append(loc + nor * -0.014)
    cu = bpy.data.curves.new("Taillight_Path", "CURVE")
    cu.dimensions = "3D"
    sp = cu.splines.new("POLY")
    sp.points.add(len(pts) - 1)
    for p, q in zip(sp.points, pts):
        p.co = (q.x + xw, q.y, q.z - z0 - 0.006, 1)
    U.remove_object("Taillight_Path")
    cob = bpy.data.objects.new("Taillight_Path", cu)
    col.objects.link(cob)
    cob.location = (-xw, 0, z0 + 0.006)
    cob.hide_render = True
    seg.location = (-xw, 0, z0 + 0.006)
    cm = seg.modifiers.new("Curve", "CURVE")
    cm.object = cob
    cm.deform_axis = "POS_X"
    made += [seg, cob]
    # reverse lights (white) in the lower band of the strip
    for side, sx in (("L", 1), ("R", -1)):
        xa, xb = sorted((sx * 0.60, sx * 0.74))
        made.append(K.conform_grid(f"Reverse_Light_{side}", col, S, rect(xa, xb, z0 - h / 2 + 0.004, z0 - h / 2 + 0.014),
                                   "rear", 6, 1, offset=-0.012, mat=M["reverse"], thickness=0.003))
    # VOLTA badge: text -> mesh, extrude 2 mm, chrome
    loc, nor = S.hit(0.0, 0.95, "rear")
    cu = bpy.data.curves.new("Badge_VOLTA_Text", "FONT")
    cu.body = "VOLTA"
    cu.align_x = "CENTER"
    cu.align_y = "CENTER"
    cu.size = 0.075
    cu.space_character = 1.35
    cu.extrude = 0.001
    try:
        cu.font = bpy.data.fonts.load("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", check_existing=True)
    except Exception:
        pass
    tmp = bpy.data.objects.new("tmp_badge", cu)
    col.objects.link(tmp)
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(tmp.evaluated_get(dg))
    bpy.data.objects.remove(tmp)
    bpy.data.curves.remove(cu)
    U.remove_object("Badge_VOLTA")
    badge = bpy.data.objects.new("Badge_VOLTA", me)
    col.objects.link(badge)
    badge.rotation_euler = (math.radians(90), 0, math.radians(180))
    badge.location = (0, loc.y + 0.0006, 0.95)
    me.materials.append(M["chrome"])
    made.append(badge)
    # plate niche with lights
    nz0, nz1, nx = 0.555, 0.700, 0.29
    loc, nor = S.hit(0.0, (nz0 + nz1) / 2, "rear")
    cut = K.prism("Cut_PlateNiche", cc, K.rounded_rect(0, (nz0 + nz1) / 2, 2 * nx, nz1 - nz0, 0.015, 3), "y",
                  loc.y - 0.016, 2.9)
    K.add_boolean("Bumper_Rear", cut)
    py = loc.y - 0.012
    made.append(K.box("Plate_Rear", col, (0, py, (nz0 + nz1) / 2), (0.52, 0.003, 0.11), M["plate"]))
    for k, x in enumerate((-0.12, 0.12)):
        made.append(K.box(f"Plate_Light_{k + 1}", col, (x, py + 0.002, nz1 - 0.008), (0.03, 0.006, 0.004), M["white"]))
    # rear camera
    loc, nor = S.hit(0.0, 0.718, "rear")
    made.append(K.cylinder("Camera_Rear", col, loc + nor * 0.002, 0.011, 0.012, "y", 16, M["glass_dark"]))
    # sensors
    for k, x in enumerate((0.36, -0.36, 0.62, -0.62)):
        loc, nor = S.hit(x, 0.515, "rear")
        if loc is not None:
            made.append(K.cylinder(f"Sensor_Rear_{k + 1}", col, loc + nor * 0.002, 0.011, 0.008, "y", 16, M["paint"]))
    # reflectors and rear fog lights
    for side, sx in (("L", 1), ("R", -1)):
        xa, xb = sorted((sx * 0.735, sx * 0.785))
        made.append(K.conform_grid(f"Reflector_{side}", col, S, rect(xa, xb, 0.48, 0.60), "rear", 1, 4,
                                   offset=0.0012, mat=M["reflector"], thickness=0.002))
        xa, xb = sorted((sx * 0.52, sx * 0.64))
        made.append(K.conform_grid(f"Fog_Light_Rear_{side}", col, S, rect(xa, xb, 0.432, 0.448), "rear", 4, 1,
                                   offset=0.0012, mat=M["red"], thickness=0.002))
    # diffuser: black plate on the rising underside + 4 vertical fins
    Sb = K.Surface(["Bumper_Rear", "Underbody_Floor"])
    made.append(K.conform_grid("Diffuser_Plate", col, Sb, ((-0.56, 2.02), (0.56, 2.02), (0.56, 2.42), (-0.56, 2.42)),
                               "bottom", 16, 6, offset=0.002, mat=M["black"], thickness=0.003))
    for k, x in enumerate((-0.33, -0.11, 0.11, 0.33)):
        rings = []
        for j in range(9):
            y = 2.02 + 0.40 * j / 8
            loc, nor = Sb.hit(x, y, "bottom")
            if loc is None:
                continue
            hgt = 0.012 + 0.05 * (j / 8)
            rings.append([Vector((x - 0.004, y, loc.z + 0.004)), Vector((x + 0.004, y, loc.z + 0.004)),
                          Vector((x + 0.004, y, loc.z - hgt)), Vector((x - 0.004, y, loc.z - hgt))])
        made.append(K.loft(f"Diffuser_Fin_{k + 1}", col, rings, mat=M["black"]))
    for ob in made:
        if ob.parent is None and ob.name not in ("Taillight_Path",):
            target = "Trunk" if ob.name.startswith(("Taillight", "Badge", "Reverse")) else "Bumper_Rear"
            K.parent_keep(ob, bpy.data.objects[target])
    K.parent_keep(bpy.data.objects["Taillight_Path"], bpy.data.objects["Trunk"])
    return made


# ------------------------------------------------------------------ top
def top(col, M):
    made = []
    S = K.Surface(["Roof"])
    rings = []
    for k in range(9):
        t = k / 8
        y = 0.875 + 0.17 * t
        loc, _ = S.hit(0.0, y, "top")
        if loc is None:
            continue
        hgt = 0.058 * math.sin(math.pi * min(1.0, t * 1.15)) ** 0.7 if t < 0.87 else 0.004
        w = 0.030 * (1 - 0.5 * t) + 0.004
        zb = loc.z - 0.004
        rings.append([Vector((-w, y, zb)), Vector((w, y, zb)), Vector((w * 0.35, y, zb + hgt)),
                      Vector((-w * 0.35, y, zb + hgt))])
    made.append(K.loft("Antenna_Fin", col, rings, mat=M["black"]))
    K.parent_keep(made[-1], bpy.data.objects["Roof"])
    # wipers (parked, just under the hood trailing edge)
    Sw = K.Surface(["Glass_Windshield"])
    for name, x0, x1, yb in (("Wiper_L", 0.06, 0.66, -0.955), ("Wiper_R", -0.60, -0.04, -0.962)):
        rings = []
        for k in range(13):
            x = x0 + (x1 - x0) * k / 12
            loc, nor = Sw.hit(x, yb, "top")
            if loc is None:
                continue
            p = loc + nor * 0.004
            rings.append([p + Vector((0, -0.006, 0)), p + Vector((0, 0.006, 0)), p + Vector((0, 0.004, 0.012)),
                          p + Vector((0, -0.004, 0.012))])
        if len(rings) > 1:
            blade = K.loft(name + "_Blade", col, rings, mat=M["plastic"])
            made.append(blade)
        piv = Vector((x0 + 0.04 if x0 > 0 else x1 - 0.04, -1.005, D.top_z(-1.005) + 0.01))
        mid = rings[len(rings) // 2][0] if rings else piv
        arm_rings = []
        for k in range(5):
            t = k / 4
            p = piv.lerp(mid + Vector((0, 0, 0.012)), t)
            arm_rings.append([p + Vector((-0.004, 0, -0.004)), p + Vector((0.004, 0, -0.004)),
                              p + Vector((0.004, 0, 0.004)), p + Vector((-0.004, 0, 0.004))])
        made.append(K.loft(name + "_Arm", col, arm_rings, mat=M["black"]))
    for ob in made[1:]:
        K.parent_keep(ob, bpy.data.objects["Cowl"])
    return made


def main():
    U.open_or_new()
    col = U.collection("Details")
    U.clear_collection(col)
    U.clear_collection(U.collection("Cutters"))
    for ob in bpy.data.collections["Body"].objects:
        for m in list(ob.modifiers):
            if m.type == "BOOLEAN":
                ob.modifiers.remove(m)
    M = mats()
    S_front = K.Surface(FRONT_PANELS)
    S_rear = K.Surface(REAR_PANELS)
    S_left = K.Surface(["Fender_FL", "Door_FL", "Door_RL", "Side_Skirt_L"])
    made = []
    made += front(col, M, S_front)
    made += side(col, M, S_left)
    made += rear(col, M, S_rear)
    made += top(col, M)
    made = [m for m in made if m is not None]
    print("DETAILS:", len(made), "objects")
    U.collection("Cutters").hide_render = True
    U.save()
    if "--no-render" not in sys.argv:
        U.render_previews("stage2b")
        U.render_previews("stage2b", views=["nose", "tail", "arch"])
    U.save()


if __name__ == "__main__":
    main()
