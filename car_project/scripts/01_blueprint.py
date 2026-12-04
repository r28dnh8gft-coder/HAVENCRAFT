"""Stage 0 — orthographic blueprints (side, front, back, top) 4096x2048.

Run:  blender --background --python scripts/01_blueprint.py
      (optional) -- --scene   : also place the blueprints in car.blend as image empties
The drawings are generated from the same parametric design (design.py) used
to build the body, so the model matches the blueprint by construction.
"""
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config as C
import design as D
from PIL import Image, ImageDraw, ImageFilter, ImageFont

FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
FONT_B = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
W, H = C.BLUEPRINT_SIZE
INK = (20, 24, 32)
BLUE = (30, 80, 170)
RED = (190, 40, 40)
GRID_MINOR = (222, 228, 236)
GRID_MAJOR = (180, 192, 210)
SS = 2  # supersampling for thin anti-aliased lines


def font(sz, bold=False):
    return ImageFont.truetype(FONT_B if bold else FONT, sz * SS)


class Sheet:
    """A drawing sheet with a world->pixel mapping (u,v world axes)."""

    def __init__(self, name, scale, center_world, center_px=None):
        self.name = name
        self.s = scale
        self.cw = center_world                      # world (u,v) at image centre
        self.cp = center_px or (W / 2, H / 2)
        self.img = Image.new("RGB", (W * SS, H * SS), "white")
        self.d = ImageDraw.Draw(self.img)

    def px(self, u, v):
        return ((self.cp[0] + (u - self.cw[0]) * self.s) * SS,
                (self.cp[1] - (v - self.cw[1]) * self.s) * SS)

    def world_of_px(self, x, y):
        return (self.cw[0] + (x - self.cp[0]) / self.s, self.cw[1] - (y - self.cp[1]) / self.s)

    # -------------------------------------------------------------- primitives
    def grid(self):
        u0, v1 = self.world_of_px(0, 0)
        u1, v0 = self.world_of_px(W, H)
        g = C.BLUEPRINT_GRID
        for major in (False, True):
            col = GRID_MAJOR if major else GRID_MINOR
            k = math.floor(u0 / g)
            while k * g <= u1:
                is_major = abs(k) % 10 == 0
                if is_major == major:
                    x = self.px(k * g, 0)[0]
                    self.d.line([(x, 0), (x, H * SS)], fill=col, width=SS * (2 if major else 1))
                k += 1
            k = math.floor(v0 / g)
            while k * g <= v1:
                is_major = abs(k) % 10 == 0
                if is_major == major:
                    y = self.px(0, k * g)[1]
                    self.d.line([(0, y), (W * SS, y)], fill=col, width=SS * (2 if major else 1))
                k += 1

    def poly(self, pts, width=2, fill=INK, closed=False, dash=None):
        p = [self.px(*q) for q in pts]
        if closed:
            p.append(p[0])
        if dash:
            self._dashed(p, width, fill, dash)
        else:
            self.d.line(p, fill=fill, width=int(width * SS), joint="curve")

    def _dashed(self, p, width, fill, dash):
        on, off = dash[0] * SS, dash[1] * SS
        carry, draw = 0.0, True
        for a, b in zip(p, p[1:]):
            L = math.dist(a, b)
            t = 0.0
            while t < L:
                step = min((on if draw else off) - carry, L - t)
                if draw:
                    x0 = a[0] + (b[0] - a[0]) * t / L
                    y0 = a[1] + (b[1] - a[1]) * t / L
                    x1 = a[0] + (b[0] - a[0]) * (t + step) / L
                    y1 = a[1] + (b[1] - a[1]) * (t + step) / L
                    self.d.line([(x0, y0), (x1, y1)], fill=fill, width=int(width * SS))
                t += step
                carry += step
                if carry >= (on if draw else off) - 1e-6:
                    carry, draw = 0.0, not draw

    def circle(self, u, v, r, width=2, fill=INK, dash=None):
        n = 160
        self.poly([(u + r * math.cos(2 * math.pi * k / n), v + r * math.sin(2 * math.pi * k / n))
                   for k in range(n + 1)], width, fill, dash=dash)

    def arc(self, u, v, r, a0, a1, width=2, fill=INK):
        n = 120
        self.poly([(u + r * math.cos(math.radians(a0 + (a1 - a0) * k / n)),
                    v + r * math.sin(math.radians(a0 + (a1 - a0) * k / n))) for k in range(n + 1)],
                  width, fill)

    def rect(self, u0, v0, u1, v1, width=2, fill=INK, r=0.0):
        if r <= 0:
            self.poly([(u0, v0), (u1, v0), (u1, v1), (u0, v1)], width, fill, closed=True)
            return
        pts = []
        for (cu, cv, a) in ((u1 - r, v0 + r, -90), (u1 - r, v1 - r, 0), (u0 + r, v1 - r, 90), (u0 + r, v0 + r, 180)):
            for k in range(9):
                ang = math.radians(a + 90 * k / 8)
                pts.append((cu + r * math.cos(ang), cv + r * math.sin(ang)))
        self.poly(pts, width, fill, closed=True)

    def text(self, u, v, s, size=34, fill=INK, anchor="mm", bold=False, world=True):
        p = self.px(u, v) if world else (u * SS, v * SS)
        self.d.text(p, s, font=font(size, bold), fill=fill, anchor=anchor)

    def dim(self, a, b, off, label, size=34, horizontal=None):
        """Dimension line between world points a and b, offset (world units)."""
        ax, ay = a
        bx, by = b
        if horizontal is None:
            horizontal = abs(bx - ax) >= abs(by - ay)
        if horizontal:
            v = (ay if off > 0 else min(ay, by)) + off if False else None
            base = (max(ay, by) if off > 0 else min(ay, by)) + off
            p1, p2 = (ax, base), (bx, base)
            self.poly([(ax, ay), (ax, base + math.copysign(0.03, off))], 1.2, BLUE)
            self.poly([(bx, by), (bx, base + math.copysign(0.03, off))], 1.2, BLUE)
        else:
            base = (max(ax, bx) if off > 0 else min(ax, bx)) + off
            p1, p2 = (base, ay), (base, by)
            self.poly([(ax, ay), (base + math.copysign(0.03, off), ay)], 1.2, BLUE)
            self.poly([(bx, by), (base + math.copysign(0.03, off), by)], 1.2, BLUE)
        self.poly([p1, p2], 1.6, BLUE)
        self._arrow(p1, p2)
        self._arrow(p2, p1)
        mx, my = (p1[0] + p2[0]) / 2, (p1[1] + p2[1]) / 2
        tp = self.px(mx, my)
        f = font(size, True)
        bbox = self.d.textbbox(tp, label, font=f, anchor="mm")
        pad = 6 * SS
        self.d.rectangle([bbox[0] - pad, bbox[1] - pad, bbox[2] + pad, bbox[3] + pad], fill="white")
        self.d.text(tp, label, font=f, fill=BLUE, anchor="mm")

    def _arrow(self, tip, tail):
        t = self.px(*tip)
        o = self.px(*tail)
        ang = math.atan2(o[1] - t[1], o[0] - t[0])
        L, w = 22 * SS, 0.28
        self.d.polygon([t, (t[0] + L * math.cos(ang + w), t[1] + L * math.sin(ang + w)),
                        (t[0] + L * math.cos(ang - w), t[1] + L * math.sin(ang - w))], fill=BLUE)

    def silhouette(self, polys, width=3, holes=()):
        """Outline of the union of filled world polygons minus holes."""
        mask = Image.new("L", self.img.size, 0)
        md = ImageDraw.Draw(mask)
        for pts in polys:
            md.polygon([self.px(*q) for q in pts], fill=255)
        for pts in holes:
            md.polygon([self.px(*q) for q in pts], fill=0)
        grown = mask.filter(ImageFilter.MaxFilter(2 * int(width * SS / 2) + 1))
        shrunk = mask.filter(ImageFilter.MinFilter(2 * int(width * SS / 2) + 1))
        edge = Image.eval(Image.composite(grown, Image.new("L", mask.size, 0), Image.eval(shrunk, lambda v: 255 - v)),
                          lambda v: v)
        self.img.paste(INK, mask=edge)

    def title(self, view, extra=""):
        x0, y0 = W - 1180, H - 250
        self.d.rectangle([x0 * SS, y0 * SS, (W - 40) * SS, (H - 40) * SS], outline=INK, width=3 * SS, fill="white")
        self.text(x0 + 30, y0 + 50, f"{C.BRAND} {C.MODEL.upper()}", 56, anchor="lm", bold=True, world=False)
        self.text(x0 + 30, y0 + 115, f"{view}", 40, anchor="lm", world=False)
        self.text(x0 + 30, y0 + 165, f"Units: m  |  Grid: {int(C.BLUEPRINT_GRID * 100)} cm  |  "
                                      f"{self.s:.0f} px = 1 m  {extra}", 28, anchor="lm", world=False)

    def save(self):
        out = self.img.resize((W, H), Image.LANCZOS)
        path = os.path.join(C.BLUEPRINT_DIR, f"blueprint_{self.name}.png")
        out.save(path)
        return path


# ------------------------------------------------------------------ geometry
YS = D.stations(spacing=0.02, end_n=14)
SECTIONS = [(y, D.section(y, 4)) for y in YS]
BELT_I = 8   # control index of the beltline
ROOF_I = 10  # control index of the roof edge
R = C.WHEEL_RADIUS
RIM_R = C.RIM_DIAMETER / 2
AXLES = (C.AXLE_Y_FRONT, C.AXLE_Y_REAR)


def side_view():
    sh = Sheet("side", C.BLUEPRINT_PX_PER_M["side"], (0.0, 0.85), (W / 2 - 60, H / 2 - 40))
    sh.grid()
    top = [(y, max(z for _, z in sec)) for y, sec in SECTIONS]
    bot = [(y, min(z for _, z in sec)) for y, sec in SECTIONS]
    body = top + bot[::-1]
    # arch cut-outs are drawn as lines; wheels sit in front
    holes = [D.wheel_arch(ay) + [(ay + 0.475, -0.5), (ay - 0.475, -0.5)] for ay in AXLES]
    sh.silhouette([body], 3, holes)
    # wheel arches (lip + inner)
    for ay in AXLES:
        arch = D.wheel_arch(ay)
        sh.poly([(y + (0.035 if y > ay else -0.035) * 0.6, z + 0.035) for y, z in arch[1:-1]], 1.5)
        sh.circle(ay, C.AXLE_Z, R, 3)
        sh.circle(ay, C.AXLE_Z, RIM_R, 2)
        sh.circle(ay, C.AXLE_Z, RIM_R - 0.02, 1.2)
        sh.circle(ay, C.AXLE_Z, 0.045, 1.5)
        for k in range(C.SPOKE_COUNT):  # twin spokes
            a = math.radians(90 + 360 * k / C.SPOKE_COUNT)
            for da in (-0.09, 0.09):
                sh.poly([(ay + 0.06 * math.cos(a + da * 2), C.AXLE_Z + 0.06 * math.sin(a + da * 2)),
                         (ay + (RIM_R - 0.02) * math.cos(a + da), C.AXLE_Z + (RIM_R - 0.02) * math.sin(a + da))], 1.5)
        for k in range(C.LUG_COUNT):
            a = math.radians(90 + 36 + 360 * k / C.LUG_COUNT)
            sh.circle(ay + 0.075 * math.cos(a), C.AXLE_Z + 0.075 * math.sin(a), 0.009, 1.2)
    # glasshouse
    sh.poly(D.dlo_outline(), 2.4, closed=True)
    # B-pillar & C split
    yb = C.DOOR_CUT_Y[1]
    sh.poly([(yb - 0.035, D.belt_z(yb)), (yb - 0.035, D.top_z(yb) - C.ROOF_CROWN - C.PILLAR_WIDTH)], 2)
    sh.poly([(yb + 0.035, D.belt_z(yb)), (yb + 0.035, D.top_z(yb) - C.ROOF_CROWN - C.PILLAR_WIDTH)], 2)
    yq = 1.20  # rear quarter glass split
    sh.poly([(yq, D.belt_z(yq)), (yq + 0.05, D.top_z(yq + 0.05) - C.ROOF_CROWN - C.PILLAR_WIDTH)], 2)
    # roof (contrast black) boundary
    sh.poly([(y, D.top_z(y) - C.ROOF_CROWN + 0.004) for y in [D.lerp(-0.3, 1.9, k / 60) for k in range(61)]], 1.4,
            dash=(14, 8))
    # character line from front arch to tail light, with undercut
    ys = [D.lerp(-1.02, 2.36, k / 80) for k in range(81)]
    crease = lambda y: D.section_controls(y)[0][6][1]
    slab = lambda y: D.section_controls(y)[0][7][1]
    sh.poly([(y, crease(y)) for y in ys], 2.4)
    sh.poly([(y, slab(y)) for y in ys], 1.3)
    # sharp undercut (blade) through the doors
    uy = [D.lerp(-0.80, 0.85, k / 40) for k in range(41)]
    sh.poly([(y, D.section_controls(y)[0][4][1]) for y in uy], 1.6)
    sh.poly([(y, D.section_controls(y)[0][3][1]) for y in uy], 1.0, dash=(10, 8))
    # door cuts
    fz = lambda y: D.bottom_z(y) + 0.08
    for y in C.DOOR_CUT_Y[:2]:
        sh.poly([(y, D.belt_z(y) if y > C.DLO_FRONT_Y else D.top_z(y) - 0.05), (y, fz(y))], 2)
    yr = C.DOOR_CUT_Y[2]
    sh.poly([(1.10, D.belt_z(1.10)), (1.09, 0.80), (0.975, 0.585), (0.955, fz(0.955))], 2)
    # front door top frame continues the DLO
    # handles (flush)
    for y in (-0.52, 0.62):
        sh.rect(y - 0.13, D.shoulder_z(y) - 0.085, y + 0.13, D.shoulder_z(y) - 0.06, 1.6, r=0.012)
    # hood shut line & fender
    hy = [D.lerp(-2.27, -1.02, k / 40) for k in range(41)]
    sh.poly([(y, D.top_z(y) - C.HOOD_CROWN - 0.01) for y in hy], 1.8)
    sh.poly([(-1.02, D.top_z(-1.02) - 0.05), (-0.96, D.belt_z(-0.96))], 1.8)
    # side skirt
    sky = [D.lerp(-1.0, 1.0, k / 40) for k in range(41)]
    sh.poly([(y, D.bottom_z(y) + 0.085) for y in sky], 1.6)
    sh.poly([(y, D.bottom_z(y) + 0.06) for y in sky], 1.0, fill=(120, 120, 120))
    # charge port (front-left fender)
    sh.rect(-2.12, 0.60, -1.99, 0.67, 1.6, r=0.012)
    # lights
    sh.poly([(-2.36, C.HEADLIGHT_STRIP_Z), (-2.24, C.HEADLIGHT_STRIP_Z + 0.02),
             (-2.10, C.HEADLIGHT_STRIP_Z + 0.03)], 2.4, fill=RED)
    sh.poly([(2.30, C.TAILLIGHT_STRIP_Z + 0.02), (2.43, C.TAILLIGHT_STRIP_Z - 0.01)], 2.4, fill=RED)
    # camera pod on door
    sh.rect(-0.90, 1.00, -0.80, 1.04, 1.6, r=0.015)
    # antenna fin
    sh.poly([(1.25, D.top_z(1.25)), (1.36, D.top_z(1.36) + 0.055), (1.42, D.top_z(1.42))], 2)
    # ground
    sh.poly([(-2.9, 0.0), (2.9, 0.0)], 3)
    sh.poly([(-2.9, -0.02), (2.9, -0.02)], 1)

    # ---- dimensions
    yf, yr_ = C.Y_FRONT, C.Y_REAR
    sh.dim((yf, 0.0), (yr_, 0.0), -0.30, f"L = {C.LENGTH:.2f} m")
    sh.dim((AXLES[0], C.AXLE_Z), (AXLES[1], C.AXLE_Z), -0.53, f"Wheelbase {C.WHEELBASE:.2f}")
    sh.dim((yf, 0.2), (AXLES[0], 0.2), -0.33, f"{C.OVERHANG_FRONT:.2f}")
    sh.dim((AXLES[1], 0.2), (yr_, 0.2), -0.33, f"{C.OVERHANG_REAR:.2f}")
    sh.dim((yr_, 0.0), (yr_, C.HEIGHT), 0.22, f"H = {C.HEIGHT:.2f}", horizontal=False)
    sh.dim((0.0, 0.0), (0.0, C.GROUND_CLEARANCE), 0.02, f"{C.GROUND_CLEARANCE:.2f}", 28, horizontal=False)
    sh.dim((AXLES[0] - R, 0), (AXLES[0] - R, 2 * R), -0.12, f"Ø{C.WHEEL_DIAMETER:.2f}", 28, horizontal=False)
    sh.dim((AXLES[1], 0.0), (AXLES[1], C.AXLE_Z), -0.53, f"{C.AXLE_Z:.3f}", 26, horizontal=False)
    # windshield angle
    a, b = (-1.02, D.top_z(-1.02)), (-0.20, D.top_z(-0.20))
    sh.poly([a, (a[0], a[1] + 0.62)], 1.2, BLUE, dash=(10, 8))
    sh.poly([(a[0] - 0.05, a[1] - 0.03), (b[0] + 0.12, b[1] + 0.07)], 1.2, BLUE, dash=(10, 8))
    sh.arc(a[0], a[1], 0.42, 30, 90, 1.6, BLUE)
    sh.text(a[0] + 0.25, a[1] + 0.47, f"{C.WINDSHIELD_ANGLE_FROM_VERTICAL:.0f}°", 32, BLUE, bold=True)
    sh.text(-2.55, 1.85, "FRONT  (-Y)", 30, BLUE, anchor="lm", bold=True)
    sh.title("SIDE VIEW (from +X)")
    return sh


def front_back(view):
    sh = Sheet(view, C.BLUEPRINT_PX_PER_M[view], (0.0, 0.88), (W / 2 - 300, H / 2 - 20))
    sh.grid()
    sgn = 1 if view == "front" else -1
    polys = []
    for y, sec in SECTIONS:
        half = [(sgn * x, z) for x, z in sec]
        polys.append(half + [(-u, z) for u, z in half[::-1]])
    sh.silhouette(polys, 3)
    track = C.TRACK_FRONT if view == "front" else C.TRACK_REAR
    # wheels (visible below body)
    for s in (-1, 1):
        xc = s * track / 2
        x0, x1 = xc - C.TIRE_WIDTH / 2, xc + C.TIRE_WIDTH / 2
        zc = 0.33  # visible below the body / arch liner
        sh.poly([(x0, zc), (x0, 0.05), (x0 + 0.05, 0.0), (x1 - 0.05, 0.0), (x1, 0.05), (x1, zc)], 2.4)
        sh.poly([(x0, zc), (x0, 2 * R - 0.05), (x0 + 0.05, 2 * R), (x1 - 0.05, 2 * R), (x1, 2 * R - 0.05), (x1, zc)],
                1.2, dash=(10, 8))
        sh.poly([(xc - C.TIRE_WIDTH / 2 + 0.02, C.AXLE_Z), (xc + C.TIRE_WIDTH / 2 - 0.02, C.AXLE_Z)], 1,
                dash=(8, 6))
    # glasshouse section line (greatest section with cabin)
    ysec = 0.25 if view == "front" else 1.0
    sec = D.section(ysec, 4)
    i0 = D.crease_indices(4)[7]
    gh = [(sgn * x, z) for x, z in sec[i0:]]
    sh.poly(gh + [(-u, z) for u, z in gh[::-1]], 1.4, dash=(12, 8))
    # windshield / rear glass outline
    if view == "front":
        wy = [D.lerp(-0.98, -0.25, k / 20) for k in range(21)]
        left = []
        for y in wy:
            c = D.section_controls(y)[0]
            left.append((c[ROOF_I][0] - 0.03, D.top_z(y) - C.ROOF_CROWN * 0.7 - 0.02))
        sh.poly(left + [(-x, z) for x, z in left[::-1]], 2.2)
        sh.poly([(-left[0][0], left[0][1]), (left[0][0], left[0][1])], 2.2)
        # headlight strip
        z0, hh = C.HEADLIGHT_STRIP_Z, C.HEADLIGHT_STRIP_HEIGHT
        sh.rect(-0.62, z0 - hh / 2, 0.62, z0 + hh / 2, 2.2, RED, r=0.01)
        for s in (-1, 1):
            pts = [(s * 0.60, z0 + hh / 2), (s * 0.86, z0 + 0.03), (s * 0.87, z0 - 0.05),
                   (s * 0.70, z0 - 0.075), (s * 0.60, z0 - hh / 2)]
            sh.poly(pts, 2.2, RED, closed=True)
            for k in range(C.HEADLIGHT_PROJECTORS):
                sh.circle(s * (0.645 + 0.042 * k), z0 - 0.022 + 0.006 * k, 0.016, 1.4, RED)
        # closed panel with horizontal slats
        for k in range(5):
            z = 0.66 - 0.026 * k
            wv = 0.50 - 0.05 * k
            sh.poly([(-wv, z), (wv, z)], 1.2)
        # plate, intake, air curtains, splitter, sensors, radar
        sh.rect(-0.26, 0.46, 0.26, 0.57, 2, r=0.01)
        sh.rect(-0.62, 0.27, 0.62, 0.43, 2.2, r=0.04)
        for i in range(-11, 12):
            for j in range(3):
                xh = i * 0.052 + (0.026 if j % 2 else 0)
                if abs(xh) < 0.58:
                    sh.circle(xh, 0.305 + j * 0.045, 0.014, 1)
        for s in (-1, 1):
            sh.rect(s * 0.77 - 0.045, 0.30, s * 0.77 + 0.045, 0.55, 2, r=0.02)
            for k in range(3):
                sh.circle(s * (0.30 + 0.17 * k), 0.47 + 0.02 * k, 0.012, 1.4)
        sh.poly([(-0.80, 0.235), (0.80, 0.235)], 2.6)
        sh.rect(0.30, 0.37, 0.40, 0.41, 1.4, r=0.008)
    else:
        z0, hh = C.TAILLIGHT_STRIP_Z, C.TAILLIGHT_STRIP_HEIGHT
        sh.rect(-0.86, z0 - hh / 2, 0.86, z0 + hh / 2, 2.2, RED, r=0.012)
        for k in range(C.TAILLIGHT_SEGMENTS + 1):
            x = -0.84 + 1.68 * k / C.TAILLIGHT_SEGMENTS
            sh.poly([(x, z0 - hh / 2 + 0.008), (x, z0 + hh / 2 - 0.008)], 0.8, RED)
        for s in (-1, 1):
            sh.rect(s * 0.66 - 0.06, z0 - hh / 2 + 0.006, s * 0.66 + 0.06, z0 + hh / 2 - 0.006, 1.6)
        # rear glass
        wy = [D.lerp(0.95, 1.95, k / 20) for k in range(21)]
        pts = [(D.section_controls(y)[0][ROOF_I][0] - 0.05, D.top_z(y) - C.ROOF_CROWN - 0.02) for y in wy]
        sh.poly(pts + [(-x, z) for x, z in pts[::-1]], 2.2)
        # spoiler lip
        sh.poly([(-0.80, 1.125), (0.80, 1.125)], 1.6)
        sh.text(0.0, 0.94, "V O L T A", 44, bold=True)
        sh.rect(-0.26, 0.56, 0.26, 0.67, 2, r=0.01)
        sh.rect(-0.30, 0.54, 0.30, 0.69, 1.2, r=0.02)
        sh.rect(-0.55, 0.30, 0.55, 0.43, 2.2, r=0.03)
        for k in range(4):
            x = -0.33 + 0.22 * k
            sh.poly([(x, 0.30), (x, 0.43)], 2.4)
        for s in (-1, 1):
            sh.rect(s * 0.68 - 0.05, 0.36, s * 0.68 + 0.05, 0.39, 1.6, RED)
            sh.rect(s * 0.86 - 0.012, 0.42, s * 0.86 + 0.012, 0.55, 1.6, RED)
            for k in range(2):
                sh.circle(s * (0.36 + 0.16 * k), 0.50, 0.012, 1.4)
        sh.circle(0.0, 0.715, 0.012, 1.4)
        sh.poly([(-0.03, D.top_z(1.3) + 0.04), (0.03, D.top_z(1.3) + 0.04)], 2)
    sh.poly([(-1.5, 0.0), (1.5, 0.0)], 3)
    # dimensions
    sh.dim((-C.WIDTH / 2, 0.85), (C.WIDTH / 2, 0.85), 0.92, f"W = {C.WIDTH:.2f} m")
    sh.dim((-track / 2, 0.0), (track / 2, 0.0), -0.18, f"Track {track:.2f}")
    sh.dim((C.WIDTH / 2, 0.0), (C.WIDTH / 2, C.HEIGHT), 0.18, f"H = {C.HEIGHT:.2f}", horizontal=False)
    sh.dim((-C.WIDTH / 2, 0.0), (-C.WIDTH / 2, C.GROUND_CLEARANCE), -0.12, f"{C.GROUND_CLEARANCE:.2f}", 28,
           horizontal=False)
    sh.dim((track / 2 - C.TIRE_WIDTH / 2, 0.0), (track / 2 + C.TIRE_WIDTH / 2, 0.0), -0.34,
           f"{C.TIRE_WIDTH * 1000:.0f}", 26)
    label = "FRONT VIEW (from -Y)" if view == "front" else "REAR VIEW (from +Y)"
    sh.title(label, "")
    return sh


def top_view():
    # u = world Y (front on the left), v = -world X (so +X is down)
    sh = Sheet("top", C.BLUEPRINT_PX_PER_M["top"], (0.0, 0.0), (W / 2 - 90, H / 2 - 30))
    sh.grid()
    plan = [(y, -max(x for x, _ in sec)) for y, sec in SECTIONS]
    poly = plan + [(y, -v) for y, v in plan[::-1]]
    sh.silhouette([poly], 3)
    # roof / glass outlines
    for side in (-1, 1):
        ys = [D.lerp(-0.98, 1.95, k / 80) for k in range(81)]
        sh.poly([(y, side * D.section_controls(y)[0][BELT_I][0]) for y in ys], 1.6)   # beltline
        ys2 = [D.lerp(-0.35, 1.85, k / 60) for k in range(61)]
        sh.poly([(y, side * D.section_controls(y)[0][ROOF_I][0]) for y in ys2], 2)     # roof edge
        hy = [D.lerp(-2.27, -1.0, k / 40) for k in range(41)]
        sh.poly([(y, side * (D.half_width(y) - 0.10)) for y in hy], 1.6)        # hood cut
        for ay in AXLES:
            sh.rect(ay - R, side * (C.TRACK_FRONT / 2 - C.TIRE_WIDTH / 2), ay + R,
                    side * (C.TRACK_FRONT / 2 + C.TIRE_WIDTH / 2), 1.4, r=0.04)
        # camera pods
        sh.rect(-0.90, side * 0.95, -0.80, side * 1.03, 1.6, r=0.01)
    # panoramic roof glass
    sh.rect(-0.30, -0.56, 1.45, 0.56, 1.6, r=0.10)
    sh.poly([(-1.0, 0.0), (2.2, 0.0)], 1, BLUE, dash=(20, 10))
    sh.poly([(-1.02, -0.62), (-0.30, -0.56)], 1.4)
    sh.poly([(-1.02, 0.62), (-0.30, 0.56)], 1.4)
    sh.dim((C.Y_FRONT, -C.WIDTH / 2), (C.Y_REAR, -C.WIDTH / 2), 0.25, f"L = {C.LENGTH:.2f} m")
    sh.dim((C.Y_REAR, -C.WIDTH / 2), (C.Y_REAR, C.WIDTH / 2), 0.16, f"W = {C.WIDTH:.2f}", 30, horizontal=False)
    sh.dim((AXLES[0], C.WIDTH / 2), (AXLES[1], C.WIDTH / 2), -0.25, f"Wheelbase {C.WHEELBASE:.2f}")
    sh.dim((AXLES[0] - 0.55, -C.TRACK_FRONT / 2), (AXLES[0] - 0.55, C.TRACK_FRONT / 2), -0.0001,
           f"{C.TRACK_FRONT:.2f}", 26, horizontal=False)
    sh.dim((AXLES[1] + 0.55, -C.TRACK_REAR / 2), (AXLES[1] + 0.55, C.TRACK_REAR / 2), 0.0001,
           f"{C.TRACK_REAR:.2f}", 26, horizontal=False)
    sh.text(-2.6, -1.15, "FRONT  (-Y)", 30, BLUE, anchor="lm", bold=True)
    sh.text(2.6, -1.15, "+X ↓", 30, BLUE, anchor="rm", bold=True)
    sh.title("TOP VIEW (from +Z)")
    return sh


def sheet_meta(sh, view):
    """World placement of the image centre for the scene empties."""
    s = sh.s
    cu, cv = sh.world_of_px(W / 2, H / 2)
    size = W / s
    if view == "side":
        return dict(location=(-1.6, cu, cv), rotation=(90, 0, 90), size=size)
    if view == "front":
        return dict(location=(cu, 3.2, cv), rotation=(90, 0, 0), size=size)
    if view == "back":
        return dict(location=(-cu, -3.2, cv), rotation=(90, 0, 180), size=size)
    return dict(location=(-cv, cu, -0.002), rotation=(0, 0, 90), size=size)


def place_in_scene(meta):
    import bpy
    if os.path.exists(C.BLEND_FILE):
        bpy.ops.wm.open_mainfile(filepath=C.BLEND_FILE)
    else:
        bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.unit_settings.system = "METRIC"
    sc.unit_settings.scale_length = 1.0
    col = bpy.data.collections.get("Blueprints") or bpy.data.collections.new("Blueprints")
    if col.name not in sc.collection.children:
        sc.collection.children.link(col)
    names = {"side": "Side", "front": "Front", "back": "Back", "top": "Top"}
    for view, m in meta.items():
        name = f"Blueprint_{names[view]}"
        ob = bpy.data.objects.get(name)
        if ob is None:
            ob = bpy.data.objects.new(name, None)
            col.objects.link(ob)
        img = bpy.data.images.load(m["path"], check_existing=True)
        ob.empty_display_type = "IMAGE"
        ob.data = img
        ob.empty_display_size = m["size"]
        ob.empty_image_offset = (-0.5, -0.5)
        ob.location = m["location"]
        ob.rotation_euler = [math.radians(a) for a in m["rotation"]]
        ob.use_empty_image_alpha = True
        ob.color[3] = C.BLUEPRINT_OPACITY
        ob.empty_image_depth = "BACK"
        ob.show_empty_image_only_axis_aligned = True
        ob.hide_render = True
        ob.hide_select = True
    bpy.ops.wm.save_as_mainfile(filepath=C.BLEND_FILE)
    print("Blueprint empties placed in", C.BLEND_FILE)


def main():
    os.makedirs(C.BLUEPRINT_DIR, exist_ok=True)
    meta = {}
    for view, fn in (("side", side_view), ("front", lambda: front_back("front")),
                     ("back", lambda: front_back("back")), ("top", top_view)):
        sh = fn()
        path = sh.save()
        meta[view] = dict(sheet_meta(sh, view), path=path)
        print("saved", path)
    with open(os.path.join(C.BLUEPRINT_DIR, "blueprints.json"), "w") as f:
        json.dump(meta, f, indent=2)
    # contact sheet for quick review
    thumbs = [Image.open(meta[v]["path"]).resize((2048, 1024), Image.LANCZOS) for v in ("side", "front", "back", "top")]
    sheet = Image.new("RGB", (4096, 2048), "white")
    for i, t in enumerate(thumbs):
        sheet.paste(t, ((i % 2) * 2048, (i // 2) * 1024))
    d = ImageDraw.Draw(sheet)
    d.line([(2048, 0), (2048, 2048)], fill=INK, width=4)
    d.line([(0, 1024), (4096, 1024)], fill=INK, width=4)
    sheet.save(os.path.join(C.BLUEPRINT_DIR, "blueprint_sheet.png"))
    if "--scene" in sys.argv:
        place_in_scene(meta)


if __name__ == "__main__":
    main()
