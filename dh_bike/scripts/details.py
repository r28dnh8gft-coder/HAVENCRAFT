"""Second-pass detailing of the bike: small hardware, drilled rotors,
bevels for edge highlights, grip ribs, valve stems, sag rings, fender...

Called from build_bike.build_bike(); gets that module as `B` so it shares
its helpers, geometry constants and collections.
"""
import math
import bmesh
from mathutils import Vector, Matrix


def add(B, M, parts, lever_pts, clamp):
    by_name = {o.name: o for o in parts}
    out = []
    V = Vector

    def bolt(bm, p, d, r=0.0042, h=0.004, hexa=True):
        """Socket-head bolt on point p, head facing direction d."""
        d = V(d).normalized()
        B.bm_cyl(bm, p, p + d * h, r, segs=6 if hexa else 16)

    # ---------------------------------------------------- bevel helpers --
    def bevel(ob, w=0.0008, segs=2, angle=30):
        if ob is None:
            return
        md = ob.modifiers.new("EdgeBevel", 'BEVEL')
        md.width = w
        md.segments = segs
        md.limit_method = 'ANGLE'
        md.angle_limit = math.radians(angle)
        md.harden_normals = False
        wn = ob.modifiers.new("WeightedNormals", 'WEIGHTED_NORMAL')
        wn.keep_sharp = True

    for nm in ("Link_Upper", "Link_Lower", "Fork_Crowns", "Stem", "Calipers", "Pedals",
               "Derailleur_Cage", "Chain_Guide", "Shock_Body", "Brake_Levers", "Shifter",
               "Swingarm_Axle", "Frame_SeatClamp", "Seatpost"):
        bevel(by_name.get(nm))
    for nm in ("Wheel_Front_Tire", "Wheel_Rear_Tire"):
        bevel(by_name.get(nm), w=0.0007, segs=1, angle=40)

    # ------------------------------------------------- headset + BB cups --
    bm = bmesh.new()
    B.bm_cyl(bm, B.HT_TOP - B.AX_D * 0.012, B.HT_TOP - B.AX_D * 0.002, 0.034, segs=40)
    B.bm_cyl(bm, B.HT_BOT + B.AX_D * 0.002, B.HT_BOT + B.AX_D * 0.014, 0.036, segs=40)
    for sy in (-1, 1):
        B.bm_cyl(bm, B.BB + V((0, sy * 0.0365, 0)), B.BB + V((0, sy * 0.0425, 0)), 0.0225, segs=12)
    out.append(B.obj_from_bm("Headset_BB_Cups", bm, M["red"], "Frame", auto=30))

    # ----------------------------------------- downtube guard + ports ----
    dt = [B.HT_BOT + V((-0.020, 0, 0.022)), B.P(0.83, 0.71), B.P(0.68, 0.51), B.P(0.56, 0.39),
          B.BB + V((0.035, 0, -0.004))]
    path = B.catmull(dt, 10)
    seg = path[18:34]
    guard = []
    for i, p in enumerate(seg):
        t = (seg[min(i + 1, len(seg) - 1)] - seg[max(i - 1, 0)]).normalized()
        nrm = V((0, 1, 0)).cross(t).normalized()          # points down/forward under the tube
        guard.append(p - nrm * 0.032)
    bm = bmesh.new()
    B.bm_tube(bm, guard, 0.030, segs=20, n=2, ovality=0.22)
    for i in range(0, len(guard) - 2, 3):                  # moulded ribs
        B.bm_tube(bm, [guard[i] + V((0.002, 0, -0.004)), guard[i + 1] + V((0.002, 0, -0.004))], 0.026,
                  segs=12, n=2, ovality=0.2)
    out.append(B.obj_from_bm("Downtube_Guard", bm, M["grip"], "Frame"))
    bm = bmesh.new()
    port = B.HT_BOT + V((-0.055, 0, -0.035))
    for sy in (-1, 1):
        B.bm_cyl(bm, port + V((0, sy * 0.030, 0)), port + V((0, sy * 0.037, 0)), 0.008, segs=16)
    out.append(B.obj_from_bm("Cable_Ports", bm, M["black"], "Frame"))

    # --------------------------------------------------- drilled rotors --
    for wn, center, rr, ry in (("Wheel_Front", B.FA, 0.110, 0.052), ("Wheel_Rear", B.RA, 0.100, 0.050)):
        rot = by_name.get(f"{wn}_Rotor")
        if rot is None:
            continue
        bm = bmesh.new()
        for row, (rad, n, hr) in enumerate(((rr - 0.007, 40, 0.0022), (rr - 0.0155, 40, 0.0019))):
            for i in range(n):
                a = 2 * math.pi * (i + 0.5 * row) / n
                c = V((math.cos(a) * rad, 0, math.sin(a) * rad))
                B.bm_cyl(bm, c + V((0, ry - 0.004, 0)), c + V((0, ry + 0.004, 0)), hr, segs=10)
        cut = B.obj_from_bm(f"{wn}_RotorCutter", bm, M["rotor"], "Cutters", smooth=False, auto=0)
        cut.location = center
        cut.hide_render = True
        cut.hide_viewport = True
        cut.display_type = 'WIRE'
        md = rot.modifiers.new("Drill", 'BOOLEAN')
        md.operation = 'DIFFERENCE'
        md.object = cut
        try:
            md.solver = 'EXACT'
        except TypeError:
            pass
        # torx-style rotor bolts
        bm = bmesh.new()
        for k in range(6):
            a = 2 * math.pi * k / 6 + 0.26
            p = V((math.cos(a) * 0.022, ry + 0.0025, math.sin(a) * 0.022))
            bolt(bm, p, (0, 1, 0), r=0.0035, h=0.003, hexa=False)
        ob = B.obj_from_bm(f"{wn}_RotorBolts", bm, M["steel"], wn)
        ob.location = center
        out.append(ob)

    # ------------------------------------------------- caliper hardware --
    fa = math.radians(150)
    fc = B.FA + V((math.cos(fa) * 0.100, 0.060, math.sin(fa) * 0.100))
    rc = B.RA + V((math.cos(math.radians(38)) * 0.090, 0.058, math.sin(math.radians(38)) * 0.090))
    bm = bmesh.new()
    bm2 = bmesh.new()
    for c, a in ((fc, fa), (rc, math.radians(38))):
        tang = V((-math.sin(a), 0, math.cos(a)))
        radial = V((math.cos(a), 0, math.sin(a)))
        for s in (-1, 1):
            bolt(bm, c + tang * 0.026 * s + V((0, 0.017, 0)), (0, 1, 0), r=0.0045)     # bridge bolts
            bolt(bm, c + tang * 0.022 * s - radial * 0.022 + V((0, 0.0, 0)), -radial, r=0.004, h=0.006)
            B.bm_cyl(bm2, c + tang * 0.012 * s + V((0, 0.0175, 0)),
                     c + tang * 0.012 * s + V((0, 0.019, 0)), 0.0095, segs=24)     # piston caps
        B.bm_cyl(bm, c + radial * 0.016 + tang * 0.02, c + radial * 0.026 + tang * 0.02, 0.005, segs=6)  # banjo
        B.bm_cyl(bm, c + radial * 0.016 - tang * 0.025, c + radial * 0.022 - tang * 0.025, 0.002, segs=6)  # bleed
    out.append(B.obj_from_bm("Caliper_Bolts", bm, M["steel"], "Brakes", auto=30))
    out.append(B.obj_from_bm("Caliper_Covers", bm2, M["orange"], "Brakes", auto=30))

    # ----------------------------------------------------- shock details --
    ax = (B.SU - B.SL).normalized()
    L = (B.SU - B.SL).length
    bm = bmesh.new()
    for k in range(7):                                    # preload thread
        p = B.SU - ax * (0.110 + k * 0.0035)
        B.bm_cyl(bm, p, p - ax * 0.0018, 0.0205, segs=28)
    for e in (B.SU, B.SL):                                # eyelet reducers
        for sy in (-1, 1):
            B.bm_cyl(bm, e + V((0, sy * 0.012, 0)), e + V((0, sy * 0.019, 0)), 0.008, segs=16)
    out.append(B.obj_from_bm("Shock_Hardware", bm, M["alu"], "Shock"))
    bm = bmesh.new()
    B.bm_cyl(bm, B.SU - ax * 0.135, B.SU - ax * 0.147, 0.0115, r2=0.0095, segs=20)   # bottom-out bumper
    out.append(B.obj_from_bm("Shock_Bumper", bm, M["grip"], "Shock"))
    bm = bmesh.new()
    B.bm_cyl(bm, B.SL + ax * 0.060, B.SL + ax * 0.063, 0.0089, segs=20)              # sag o-ring
    rk = B.SL + V((0, -0.022, 0))
    B.bm_cyl(bm, rk, rk + V((0, -0.008, 0)), 0.009, segs=12)                         # rebound knob
    out.append(B.obj_from_bm("Shock_Knobs_Extra", bm, M["orange"], "Shock"))

    # ------------------------------------------------------ fork details --
    legs_y = 0.079
    bm = bmesh.new()
    t_axle = B._t
    up = -B.AX_D
    for sy in (-1, 1):                                     # sag o-rings
        p = B.leg(0.150) + V((0, sy * legs_y, 0))
        B.bm_cyl(bm, p, p + up * 0.003, 0.0185, segs=28)
    out.append(B.obj_from_bm("Fork_SagRings", bm, M["grip"], "Fork"))
    bm = bmesh.new()
    p = B.leg(t_axle + 0.012) + V((0, -legs_y, 0))         # rebound knob, bottom right leg
    B.bm_cyl(bm, p, p + B.AX_D * 0.010, 0.008, segs=16)
    p = B.leg(-0.174) + V((0, legs_y, 0))                  # air valve cap, top left
    B.bm_cyl(bm, p, p + up * 0.012, 0.0045, segs=12)
    for t in (-0.150, 0.030):                              # crown pinch bolts
        for sy in (-1, 1):
            for dz in (-0.006, 0.006):
                c = B.leg(t + dz) + V((0, sy * (legs_y + 0.026), 0)) - B.AX_N * 0.004
                bolt(bm, c, (0, sy, 0), r=0.0038, h=0.004)
    for dz in (-0.010, 0.010):                             # axle pinch bolts
        c = B.FA + B.AX_D * dz + V((0, -legs_y - 0.013, 0)) - B.AX_N * 0.012
        bolt(bm, c, (0, -1, 0), r=0.0035)
    out.append(B.obj_from_bm("Fork_Hardware", bm, M["red"], "Fork", auto=30))
    # front fender over the tire, fixed on the arch
    bm = bmesh.new()
    prof = []
    rad = B.R_TIRE + 0.016
    for k in range(9):
        y = -0.045 + 0.09 * k / 8
        prof.append((rad + 0.012 * (1 - (y / 0.045) ** 2), y))
    for k in range(8, -1, -1):
        y = -0.045 + 0.09 * k / 8
        prof.append((rad + 0.012 * (1 - (y / 0.045) ** 2) + 0.0025, y))
    B.bm_spin(bm, prof, steps=24, angle=math.radians(70))
    bm.transform(Matrix.Rotation(math.radians(-122), 4, 'Y'))
    fender = B.obj_from_bm("Fork_Fender", bm, M["paint2"], "Fork")
    fender.location = B.FA
    out.append(fender)

    # --------------------------------------------- cockpit: bolts, grips --
    bm = bmesh.new()
    fwd = B.AX_N
    for sy in (-1, 1):
        for dz in (-1, 1):
            p = clamp + fwd * 0.021 + V((0, sy * 0.022, dz * 0.012))
            bolt(bm, p, fwd, r=0.004)
        for k in (-1, 1):                                  # stem-to-crown bolts on top
            p = clamp - fwd * 0.03 * (1 + k * 0.5) + V((0, sy * 0.022, 0)) - B.AX_D * -0.002
            bolt(bm, p + up * 0.016, up, r=0.0038)
    tc = B.HT_TOP - B.AX_D * -0.0 + up * 0.050             # steerer top cap
    B.bm_cyl(bm, B.leg(-0.150) - B.AX_N * 0.056 + up * 0.012, B.leg(-0.150) - B.AX_N * 0.056 + up * 0.018,
             0.016, segs=24)
    out.append(B.obj_from_bm("Stem_Bolts", bm, M["steel"], "Cockpit", auto=30))
    bm = bmesh.new()
    bm_c = bmesh.new()
    tan8 = math.tan(math.radians(8))
    for sy in (-1, 1):
        a = clamp + V((-(0.40 - 0.14) * tan8, sy * 0.40, 0.025))
        b = clamp + V((-(0.30 - 0.14) * tan8, sy * 0.30, 0.025))
        d = (b - a).normalized()
        for k in range(19):                                # grip ribs
            p = a + d * (0.012 + k * 0.006)
            B.bm_cyl(bm, p, p + d * 0.0025, 0.0163, segs=20)
        B.bm_cyl(bm_c, a + d * 0.128, a + d * 0.142, 0.0168, segs=24)   # lock-on collar
        B.bm_cyl(bm_c, a - d * 0.006, a + d * 0.004, 0.0165, segs=24)   # bar-end cap
        bolt(bm_c, a + d * 0.135 + V((0, 0, 0.0168)), (0, 0, 1), r=0.0025, h=0.002)
    out.append(B.obj_from_bm("Grip_Ribs", bm, M["grip"], "Cockpit"))
    out.append(B.obj_from_bm("Grip_Collars", bm_c, M["red"], "Cockpit"))

    # --------------------------------------- wheels: valves, sidewalls ----
    for wn, center in (("Wheel_Front", B.FA), ("Wheel_Rear", B.RA)):
        bm = bmesh.new()
        a = math.radians(250)
        d = V((math.cos(a), 0, math.sin(a)))
        B.bm_cyl(bm, d * (B.R_BEAD - 0.022), d * (B.R_BEAD - 0.046), 0.003, segs=10)
        B.bm_cyl(bm, d * (B.R_BEAD - 0.040), d * (B.R_BEAD - 0.052), 0.0042, segs=10)
        ob = B.obj_from_bm(f"{wn}_Valve", bm, M["red"], wn)
        ob.location = center
        out.append(ob)
        bm = bmesh.new()
        for sy in (-1, 1):                                 # bead ring + sidewall texture ribs
            B.bm_spin(bm, [(B.R_BEAD + 0.003, sy * 0.0335), (B.R_BEAD + 0.008, sy * 0.0335),
                           (B.R_BEAD + 0.008, sy * 0.0315), (B.R_BEAD + 0.003, sy * 0.0315)], steps=96)
            for i in range(120):
                ang = 2 * math.pi * i / 120
                r0 = B.R_BEAD + 0.014
                c = V((math.cos(ang) * r0, sy * 0.0322, math.sin(ang) * r0))
                B.bm_box(bm, c, (0.006, 0.0018, 0.0012), rot=Matrix.Rotation(-ang, 3, 'Y'))
        ob = B.obj_from_bm(f"{wn}_Sidewall", bm, M["rubber"], wn, auto=40)
        ob.location = center
        out.append(ob)

    # --------------------------------------------------- pedal bearings ----
    bm = bmesh.new()
    crank_a = math.radians(-35)
    for sy, a in ((-1, crank_a), (1, crank_a + math.pi)):
        end = B.BB + V((math.cos(a) * 0.165, sy * 0.082, math.sin(a) * 0.165))
        B.bm_cyl(bm, end, end + V((0, sy * 0.012, 0)), 0.009, segs=16)            # pedal axle
        B.bm_cyl(bm, end + V((0, sy * 0.106, 0)), end + V((0, sy * 0.110, 0)), 0.010, segs=16)  # end cap
        bolt(bm, end - V((0, sy * 0.002, 0)), (0, -sy, 0), r=0.006, h=0.003, hexa=False)    # crank bolt cap
    out.append(B.obj_from_bm("Pedal_Axles", bm, M["red"], "Drivetrain", auto=30))
    return out
