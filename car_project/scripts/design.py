"""Parametric body design shared by the blueprint and modelling stages.

The body is described by key-point curves in config.py. `section(y)` returns
the half cross-section (x >= 0) at station y as a list of (x, z) points with a
fixed vertex count, so consecutive sections can be lofted into an all-quad
mesh whose edge loops follow the design lines (floor edge, shoulder line,
beltline, roof edge).
"""
import math
import config as C


# ------------------------------------------------------------------ splines
class Pchip:
    """Monotone piecewise cubic Hermite interpolation (no overshoot)."""

    def __init__(self, pts):
        self.x = [p[0] for p in pts]
        self.y = [p[1] for p in pts]
        n = len(pts)
        h = [self.x[i + 1] - self.x[i] for i in range(n - 1)]
        d = [(self.y[i + 1] - self.y[i]) / h[i] for i in range(n - 1)]
        m = [0.0] * n
        m[0], m[-1] = d[0], d[-1]
        for i in range(1, n - 1):
            if d[i - 1] * d[i] <= 0:
                m[i] = 0.0
            else:
                w1 = 2 * h[i] + h[i - 1]
                w2 = h[i] + 2 * h[i - 1]
                m[i] = (w1 + w2) / (w1 / d[i - 1] + w2 / d[i])
        self.m, self.h = m, h

    def __call__(self, t):
        x, y, m = self.x, self.y, self.m
        if t <= x[0]:
            return y[0] + m[0] * (t - x[0])
        if t >= x[-1]:
            return y[-1] + m[-1] * (t - x[-1])
        lo, hi = 0, len(x) - 1
        while hi - lo > 1:
            mid = (lo + hi) // 2
            if x[mid] <= t:
                lo = mid
            else:
                hi = mid
        h = x[hi] - x[lo]
        s = (t - x[lo]) / h
        h00 = 2 * s ** 3 - 3 * s ** 2 + 1
        h10 = s ** 3 - 2 * s ** 2 + s
        h01 = -2 * s ** 3 + 3 * s ** 2
        h11 = s ** 3 - s ** 2
        return h00 * y[lo] + h10 * h * m[lo] + h01 * y[hi] + h11 * h * m[hi]


class Filleted:
    """Piecewise-linear curve with corners rounded by a box filter of half-width r.

    Convolving a polyline with a box kernel turns every corner into a short
    parabolic fillet of length 2r and leaves straight runs exactly straight,
    which gives the crisp, hard-edged look of the design.
    """

    def __init__(self, pts, r):
        self.x = [p[0] for p in pts]
        self.y = [p[1] for p in pts]
        self.r = r

    def lin(self, t):
        x, y = self.x, self.y
        if t <= x[0]:
            return y[0]
        if t >= x[-1]:
            return y[-1]
        for i in range(len(x) - 1):
            if x[i] <= t <= x[i + 1]:
                return lerp(y[i], y[i + 1], (t - x[i]) / (x[i + 1] - x[i]))
        return y[-1]

    def _F(self, t):
        """Exact antiderivative of the clamped polyline."""
        x, y = self.x, self.y
        acc = 0.0
        if t <= x[0]:
            return (t - x[0]) * y[0]
        for i in range(len(x) - 1):
            x0, x1 = x[i], x[i + 1]
            if t <= x1:
                yt = y[i] + (y[i + 1] - y[i]) * (t - x0) / (x1 - x0)
                return acc + 0.5 * (y[i] + yt) * (t - x0)
            acc += 0.5 * (y[i] + y[i + 1]) * (x1 - x0)
        return acc + (t - x[-1]) * y[-1]

    def __call__(self, t):
        r = self.r
        if r <= 0:
            return self.lin(t)
        return (self._F(t + r) - self._F(t - r)) / (2 * r)


def lerp(a, b, t):
    return a + (b - a) * t


F = C.PROFILE_FILLET
top_z = Filleted(C.PROFILE_TOP, F)
bottom_z = Filleted(C.PROFILE_BOTTOM, F)
half_width = Filleted(C.PROFILE_HALF_WIDTH, F)
shoulder_z = Filleted(C.PROFILE_SHOULDER_Z, F)
belt_z = Filleted(C.PROFILE_BELT_Z, F)
roof_half_width = Filleted(C.PROFILE_ROOF_HALF_WIDTH, F)
scoop_depth = Filleted(C.PROFILE_SCOOP_DEPTH, F)
fender_crest = Filleted(C.PROFILE_FENDER_CREST, F)


def smoothstep(e0, e1, x):
    t = min(max((x - e0) / (e1 - e0), 0.0), 1.0)
    return t * t * (3 - 2 * t)


def cabin_factor(y):
    """0 on hood / rear deck, 1 where the full greenhouse exists."""
    return smoothstep(0.0, C.CABIN_BLEND, top_z(y) - belt_z(y))


def end_shape(y):
    """(top drop, bottom rise, side inset) for the raked nose / cut-off tail."""
    df = y - C.Y_FRONT
    dr = C.Y_REAR - y
    out = [0.0, 0.0, 0.0]
    for d, L, amt in ((df, C.NOSE_SHAPE_LEN, C.NOSE_SHAPE), (dr, C.TAIL_SHAPE_LEN, C.TAIL_SHAPE)):
        if d < L:
            u = 1.0 - d / L               # 1 at the very end
            k = 1.0 - math.sqrt(max(0.0, 1.0 - u * u))  # quarter-circle profile
            for i in range(3):
                out[i] = max(out[i], amt[i] * k)
    return out


# ------------------------------------------------------------------ section
def section_controls(y):
    """Control polygon (x, z) of the half cross-section, floor centre -> roof centre.

    Every control point is a crease / edge loop of the final mesh.
    """
    zt, zb = top_z(y), bottom_z(y)
    W = half_width(y)
    zs = shoulder_z(y)
    c = cabin_factor(y)
    sc = scoop_depth(y)
    drop, rise, inset = end_shape(y)

    # hood / deck configuration: crisp hood edge, two ribs
    he = W - 0.095
    crest = fender_crest(y) if y < C.FENDER_CREST_END_Y else -1.0
    hood_edge = (he, min(max(zt - C.HOOD_CROWN, crest), belt_z(y)))
    hood_rib = (C.HOOD_RIB_X * he, zt - C.HOOD_CROWN * 0.15 + C.HOOD_RIB_HEIGHT)
    hood_side = (lerp(he, hood_rib[0], 0.55), zt - C.HOOD_CROWN * 0.45)
    hood_c = (0.0, zt)
    # greenhouse configuration
    belt = (W - C.BODY_TUMBLEHOME, belt_z(y))
    roof_e = (roof_half_width(y), zt - C.ROOF_CROWN)
    roof_m = (0.45 * roof_half_width(y), zt - C.ROOF_CROWN * 0.12)
    glass_m = (lerp(belt[0], roof_e[0], 0.5) + 0.012, lerp(belt[1], roof_e[1], 0.5))

    def mix(a, b):
        return (lerp(a[0], b[0], c), lerp(a[1], b[1], c))

    p_belt = mix(hood_edge, belt)
    p_glass = mix(hood_side, glass_m)
    p_roof = mix(hood_rib, roof_e)
    p_roofm = mix((0.5 * hood_rib[0], zt - C.HOOD_CROWN * 0.05), roof_m)

    zs = min(zs, p_belt[1] - C.UPPER_SLAB - 0.02)
    slab_top = (W - 0.030, zs + C.UPPER_SLAB)
    z_sill = zb + 0.125
    z_cut = zb + 0.19
    ctrl = [
        (0.0, zb),                                  # 0 floor centre
        (W - 0.075, zb),                            # 1 floor edge
        (W - 0.050, zb + 0.050),                    # 2 sill bottom crease
        (W - 0.032, z_sill),                        # 3 sill blade
        (W - 0.050 - sc, z_cut),                    # 4 undercut
        (W - 0.020 - sc * 0.35, lerp(z_cut, zs, 0.55)),  # (mid) concave door surface
        (W, zs),                                    # 5 character crease
        slab_top,                                   # 6 upper slab edge
        p_belt,                                     # 7 beltline / hood edge
        p_glass,                                    # (mid) side glass
        p_roof,                                     # 8 roof edge / hood rib
        p_roofm,                                    # (mid)
        (0.0, zt),                                  # 9 roof centre
    ]
    bounds = list(range(len(ctrl)))  # every control point is a crease / edge loop

    if drop or rise or inset:
        top_lim = zt - drop
        bot_lim = zb + rise
        span0 = max(zt - zb, 1e-6)
        k = max(top_lim - bot_lim, 0.02) / span0
        kx = max(W - inset, 0.05) / W
        ctrl = [(x * kx, bot_lim + (z - zb) * k) for (x, z) in ctrl]
    return ctrl, bounds


def _polyline_resample(pts, count):
    acc = [0.0]
    for a, b in zip(pts, pts[1:]):
        acc.append(acc[-1] + math.dist(a, b))
    total = acc[-1] or 1e-9
    out, j = [], 0
    for k in range(count + 1):
        target = total * k / count
        while j < len(acc) - 2 and acc[j + 1] < target:
            j += 1
        seg = (acc[j + 1] - acc[j]) or 1e-9
        t = (target - acc[j]) / seg
        out.append((lerp(pts[j][0], pts[j + 1][0], t), lerp(pts[j][1], pts[j + 1][1], t)))
    return out


SEG_NAMES = ["floor", "sill_bottom", "sill_blade", "undercut", "door_low", "door_up", "slab",
             "slab_belt", "glass_low", "glass_up", "roof_side", "roof_mid"]


def _bulge(pts, a, b, k):
    """Offset points of straight segment a->b outward by a parabolic sagitta k*|ab|."""
    L = math.dist(a, b)
    if L < 1e-9 or k == 0:
        return pts
    dx, dz = (b[0] - a[0]) / L, (b[1] - a[1]) / L
    nx, nz = dz, -dx                      # outward (ring runs floor -> side -> roof)
    out = []
    for p in pts:
        t = ((p[0] - a[0]) * dx + (p[1] - a[1]) * dz) / L
        h = 4 * k * L * t * (1 - t)
        out.append((p[0] + nx * h, p[1] + nz * h))
    return out


def bulge_k(si, y):
    k = C.SEG_BULGE[si]
    if si >= 8:                           # hood / deck: much flatter than the glasshouse
        k *= 0.15 + 0.85 * cabin_factor(y)
    return k


def section(y, mult=1, counts=None):
    """Half cross-section as a list of (x, z); fixed vertex count per station."""
    counts = counts or C.SECTION_COUNTS
    ctrl, bounds = section_controls(y)
    out = []
    for si, cnt in enumerate(counts):
        a, b = ctrl[bounds[si]], ctrl[bounds[si + 1]]
        seg = _polyline_resample([a, b], max(1, round(cnt * mult)))
        seg = _bulge(seg, a, b, bulge_k(si, y))
        out.extend(seg if si == 0 else seg[1:])
    return out


def crease_indices(mult=1, counts=None):
    """Indices (in section()) of vertices lying on design creases."""
    counts = counts or C.SECTION_COUNTS
    idx, acc = [], 0
    for cnt in counts:
        acc += max(1, round(cnt * mult))
        idx.append(acc)
    return idx[:-1]


def _point_at(pts, dist, from_end=False):
    seq = pts[::-1] if from_end else pts
    acc = 0.0
    for a, b in zip(seq, seq[1:]):
        L = math.dist(a, b)
        if acc + L >= dist and L > 0:
            t = (dist - acc) / L
            return (lerp(a[0], b[0], t), lerp(a[1], b[1], t))
        acc += L
    return seq[-1]


SOFT_POINTS = {5, 9, 11}   # mid control points (door belly, glass/hood side, roof/hood mid): no crease


def _is_soft(i, y):
    # on the hood / deck the rib line is soft as well -> one smooth crowned surface
    return i in SOFT_POINTS or (i == 10 and cabin_factor(y) < 0.5)


def section_hd(y, counts=None, support=None):
    """High-detail section with support loops on both sides of every crease.

    Returns (points, seg_of_edge) where seg_of_edge[j] is the segment index of
    the edge between point j and j+1.
    """
    counts = counts or C.SECTION_COUNTS_HD
    support = C.SUPPORT_LOOP if support is None else support
    ctrl, bounds = section_controls(y)
    nseg = len(counts)
    pts, segs = [], []
    for si, cnt in enumerate(counts):
        poly = ctrl[bounds[si]:bounds[si + 1] + 1]
        L = sum(math.dist(a, b) for a, b in zip(poly, poly[1:]))
        s = min(support, 0.3 * L)
        soft = 0.5 * L / cnt                 # soft (non-crease) joints: even spacing, no tight loop
        body = _polyline_resample(poly, cnt)
        inner = body[1:-1]
        seg_pts = [body[0]]
        if si > 0:
            seg_pts.append(_point_at(poly, soft if _is_soft(bounds[si], y) else s))
        seg_pts += inner
        if si < nseg - 1:
            seg_pts.append(_point_at(poly, soft if _is_soft(bounds[si + 1], y) else s, from_end=True))
        seg_pts.append(body[-1])
        seg_pts = _bulge(seg_pts, poly[0], poly[-1], bulge_k(si, y))
        if si > 0:
            seg_pts = seg_pts[1:]
        pts.extend(seg_pts)
        segs.extend([si] * (len(seg_pts) - (1 if si == 0 else 0)))
    return pts, segs[:len(pts) - 1]


def stations(spacing=None, end_n=None):
    """Y positions, clustered at the nose/tail shaping zones."""
    spacing = spacing or C.STATION_SPACING
    end_n = end_n or C.END_STATIONS
    lf, lr = C.NOSE_SHAPE_LEN, C.TAIL_SHAPE_LEN
    ys = [C.Y_FRONT + lf * (1 - math.cos(k / end_n * math.pi / 2)) for k in range(end_n)]
    y0, y1 = C.Y_FRONT + lf, C.Y_REAR - lr
    n = max(2, round((y1 - y0) / spacing))
    ys += [y0 + (y1 - y0) * k / n for k in range(n + 1)]
    ys += [C.Y_REAR - lr * (1 - math.cos(k / end_n * math.pi / 2)) for k in range(end_n - 1, -1, -1)]
    return ys


def wheel_arch(axle_y, n_per=10):
    """Angular arch outline in side view (y, z), filleted polygon."""
    pts = [(axle_y + dy, C.AXLE_Z + dz) for dy, dz in C.WHEEL_ARCH_SHAPE]
    out = []
    r = 0.035
    for i, p in enumerate(pts):
        if i == 0 or i == len(pts) - 1:
            out.append(p)
            continue
        a, b = pts[i - 1], pts[i + 1]
        la, lb = math.dist(a, p), math.dist(p, b)
        pa = (p[0] + (a[0] - p[0]) * r / la, p[1] + (a[1] - p[1]) * r / la)
        pb = (p[0] + (b[0] - p[0]) * r / lb, p[1] + (b[1] - p[1]) * r / lb)
        for k in range(n_per + 1):
            t = k / n_per
            q0 = (lerp(pa[0], p[0], t), lerp(pa[1], p[1], t))
            q1 = (lerp(p[0], pb[0], t), lerp(p[1], pb[1], t))
            out.append((lerp(q0[0], q1[0], t), lerp(q0[1], q1[1], t)))
    return out


def dlo_outline(n=60):
    """Side window graphic (daylight opening) in side view: list of (y, z)."""
    y0, y1 = C.DLO_FRONT_Y, C.DLO_REAR_Y
    pw = C.PILLAR_WIDTH
    top = []
    for k in range(n + 1):
        y = lerp(y0 + 0.02, y1, k / n)
        z = top_z(y) - C.ROOF_CROWN - pw
        z = max(z, belt_z(y))
        top.append((y, z))
    # A-pillar runs along the windshield: shift forward edge
    bottom = [(lerp(y1, y0, k / n), belt_z(lerp(y1, y0, k / n))) for k in range(n + 1)]
    return top + bottom
