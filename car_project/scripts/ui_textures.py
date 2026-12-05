"""Original screen UI textures (PIL): instrument cluster, centre navigation, climate."""
import math
import os
import random

from PIL import Image, ImageDraw, ImageFilter, ImageFont

import config as C

F = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
FB = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
ACC = (64, 200, 255)
ACC2 = (120, 255, 190)
BG = (6, 9, 14)


def font(s, b=False):
    return ImageFont.truetype(FB if b else F, s)


def glow(img, radius=6):
    g = img.filter(ImageFilter.GaussianBlur(radius))
    return Image.blend(img, g, 0.35)


def cluster(path, w=2048, h=768):
    im = Image.new("RGB", (w, h), BG)
    d = ImageDraw.Draw(im)
    # speed arc
    cx, cy, r = 520, 420, 300
    d.arc([cx - r, cy - r, cx + r, cy + r], 150, 390, fill=(30, 40, 52), width=26)
    d.arc([cx - r, cy - r, cx + r, cy + r], 150, 150 + 240 * 0.45, fill=ACC, width=26)
    for k in range(13):
        a = math.radians(150 + 240 * k / 12)
        d.line([(cx + (r - 50) * math.cos(a), cy + (r - 50) * math.sin(a)),
                (cx + (r - 28) * math.cos(a), cy + (r - 28) * math.sin(a))], fill=(170, 180, 190), width=5)
    d.text((cx, cy - 20), "108", font=font(190, True), fill=(235, 242, 250), anchor="mm")
    d.text((cx, cy + 110), "km/h", font=font(52), fill=(140, 150, 160), anchor="mm")
    d.text((cx, cy + 190), "D", font=font(70, True), fill=ACC, anchor="mm")
    # battery & range (right)
    x0 = 1180
    d.text((x0, 150), "BATTERY", font=font(44, True), fill=(140, 150, 160), anchor="lm")
    d.rounded_rectangle([x0, 200, x0 + 640, 290], 18, outline=(160, 170, 180), width=6)
    d.rounded_rectangle([x0 + 12, 212, x0 + 12 + int(616 * 0.78), 278], 10, fill=ACC2)
    d.text((x0 + 660, 245), "78%", font=font(64, True), fill=(235, 242, 250), anchor="lm")
    d.text((x0, 360), "412 km", font=font(110, True), fill=(235, 242, 250), anchor="lm")
    d.text((x0, 445), "range", font=font(44), fill=(140, 150, 160), anchor="lm")
    # power bar
    d.text((x0, 540), "POWER", font=font(40, True), fill=(140, 150, 160), anchor="lm")
    for k in range(24):
        col = ACC if k < 9 else (30, 40, 52)
        d.rounded_rectangle([x0 + k * 27, 575, x0 + k * 27 + 20, 625], 4, fill=col)
    d.text((w - 60, 60), "21:48", font=font(48, True), fill=(200, 210, 220), anchor="rm")
    d.text((60, 60), "VOLTA", font=font(48, True), fill=ACC, anchor="lm")
    glow(im).save(path)


def _rot_text(im, xy, text, fnt, fill, angle):
    """Paste text rotated by angle (deg) centred at xy."""
    tw, th = int(fnt.getlength(text)) + 8, fnt.size + 10
    t = Image.new("RGBA", (tw, th), (0, 0, 0, 0))
    ImageDraw.Draw(t).text((tw / 2, th / 2), text, font=fnt, fill=fill, anchor="mm")
    t = t.rotate(angle, resample=Image.BICUBIC, expand=True)
    im.paste(t, (int(xy[0] - t.width / 2), int(xy[1] - t.height / 2)), t)


def navigation(path, w=2048, h=1152):
    """Dark-theme city map: river, parks, building footprints, road hierarchy, labels, route, guidance."""
    rnd = random.Random(11)
    S = 2                                         # supersample for clean anti-aliased lines
    W, H = w * S, h * S
    im = Image.new("RGB", (W, H), (22, 26, 33))
    d = ImageDraw.Draw(im)
    ang = math.radians(-14)                       # city grid rotated against the screen
    ca, sa = math.cos(ang), math.sin(ang)
    cx0, cy0 = W * 0.5, H * 0.42

    def P(u, v):                                  # grid coords (px) -> screen
        return (cx0 + u * ca - v * sa, cy0 + u * sa + v * ca)

    # river (smooth band) and parks
    river = []
    for k in range(60):
        t = k / 59
        x = -200 + t * (W + 400)
        y = H * 0.80 - 260 * math.sin(t * 3.2) - 180 * t
        river.append((x, y))
    top = [(x, y - 70 - 25 * math.sin(i * 0.3)) for i, (x, y) in enumerate(river)]
    bot = [(x, y + 70 + 20 * math.cos(i * 0.25)) for i, (x, y) in enumerate(river)]
    d.polygon(top + bot[::-1], fill=(24, 52, 82))
    d.line(top, fill=(34, 66, 98), width=4)
    d.line(bot, fill=(34, 66, 98), width=4)
    blk, st = 300, 54                             # block pitch, street width
    rows = range(-9, 10)
    cols = range(-11, 12)
    parks = {(-3, -2), (-2, -2), (4, 1), (5, 1), (4, 2), (-6, 3)}
    for i in cols:
        for j in rows:
            u0, v0 = i * blk + st / 2, j * blk + st / 2
            u1, v1 = u0 + blk - st, v0 + blk - st
            corners = [P(u0, v0), P(u1, v0), P(u1, v1), P(u0, v1)]
            cyy = sum(c[1] for c in corners) / 4
            cxx = sum(c[0] for c in corners) / 4
            ry = H * 0.80 - 260 * math.sin((cxx + 200) / (W + 400) * 3.2) - 180 * (cxx + 200) / (W + 400)
            rys = [H * 0.80 - 260 * math.sin((cx_ + 200) / (W + 400) * 3.2) - 180 * (cx_ + 200) / (W + 400)
                   for cx_, _ in corners]
            sides = [c[1] - r for c, r in zip(corners, rys)]
            if min(abs(t) for t in sides) < 95 or min(sides) * max(sides) < 0:
                continue                          # no blocks in the river
            if (i, j) in parks:
                d.polygon(corners, fill=(28, 58, 40))
                for _ in range(6):
                    a, b = rnd.uniform(u0 + 20, u1 - 20), rnd.uniform(v0 + 20, v1 - 20)
                    d.ellipse([P(a, b)[0] - 10, P(a, b)[1] - 10, P(a, b)[0] + 10, P(a, b)[1] + 10], fill=(36, 74, 50))
                continue
            d.polygon(corners, fill=(30, 35, 44))
            # building footprints: subdivide the block
            nu, nv = rnd.choice((2, 3)), rnd.choice((2, 3))
            for a in range(nu):
                for b in range(nv):
                    if rnd.random() < 0.15:
                        continue
                    du, dv = (u1 - u0) / nu, (v1 - v0) / nv
                    pad = rnd.uniform(6, 16)
                    bu0, bv0 = u0 + a * du + pad, v0 + b * dv + pad
                    bu1, bv1 = bu0 + du - 2 * pad - rnd.uniform(0, 20), bv0 + dv - 2 * pad - rnd.uniform(0, 20)
                    shade = rnd.randint(40, 52)
                    d.polygon([P(bu0, bv0), P(bu1, bv0), P(bu1, bv1), P(bu0, bv1)],
                              fill=(shade, shade + 4, shade + 12), outline=(56, 62, 74))
    # road hierarchy: streets (thin), avenues (wide, yellow-ish casing), a diagonal boulevard
    for i in cols:
        wd = 30 if i % 4 else 44
        d.line([P(i * blk, -12 * blk), P(i * blk, 12 * blk)], fill=(70, 78, 92) if i % 4 else (96, 104, 118), width=wd)
    for j in rows:
        wd = 30 if j % 3 else 44
        d.line([P(-14 * blk, j * blk), P(14 * blk, j * blk)], fill=(70, 78, 92) if j % 3 else (96, 104, 118), width=wd)
    diag = [P(-12 * blk, 8 * blk), P(12 * blk, -6 * blk)]
    d.line(diag, fill=(160, 130, 70), width=58)
    d.line(diag, fill=(196, 160, 86), width=40)
    # bridges over the river
    for i in (-8, -4, 0, 4, 8):
        pass
    # route: along an avenue, turn right onto the boulevard
    route_pts = [P(-blk, 1.9 * blk), P(-blk, -blk), P(3 * blk, -blk), P(3 * blk, -2 * blk), P(5 * blk, -2 * blk)]
    d.line(route_pts, fill=(20, 90, 160), width=56, joint="curve")
    d.line(route_pts, fill=(70, 190, 255), width=36, joint="curve")
    # labels
    fs = font(30 * S // 2 + 8, True)
    for j, name in ((-3, "Harbor Street"), (-1, "Aero Avenue"), (1, "Linden Road"), (2, "Quarry Lane")):
        x, y = P(-2.5 * blk, j * blk)
        _rot_text(im, (x, y), name, fs, (200, 206, 216), -math.degrees(ang))
    for i, name in ((-4, "Mill St"), (-1, "Volta Way"), (2, "Elm Street"), (6, "Station Rd")):
        x, y = P(i * blk, -1.5 * blk)
        _rot_text(im, (x, y), name, fs, (200, 206, 216), -math.degrees(ang) - 90)
    _rot_text(im, ((diag[0][0] + diag[1][0]) / 2 - 500, (diag[0][1] + diag[1][1]) / 2 + 200),
              "Riverside Boulevard", font(44, True), (250, 226, 170), math.degrees(math.atan2(-(diag[1][1] - diag[0][1]), diag[1][0] - diag[0][0])))
    _rot_text(im, (W * 0.18, H * 0.86), "Silver River", font(46), (120, 170, 220), 8)
    for (i, j), name in (((-3, -2), "Central Park"), ((4, 1), "Botanic Garden")):
        x, y = P((i + 0.5) * blk, (j + 0.5) * blk)
        d.text((x, y), name, font=font(34, True), fill=(130, 200, 150), anchor="mm")
    # POIs: charging stations, parking
    for (i, j) in ((2, -1), (-5, 1), (6, -4), (-2, 4)):
        x, y = P((i + 0.5) * blk, (j + 0.5) * blk)
        d.ellipse([x - 30, y - 30, x + 30, y + 30], fill=(30, 170, 110), outline=(230, 255, 240), width=5)
        d.text((x, y), "⚡", font=font(36, True), fill=(255, 255, 255), anchor="mm")
    for (i, j) in ((-1, -3), (3, 3)):
        x, y = P((i + 0.5) * blk, (j + 0.5) * blk)
        d.rounded_rectangle([x - 28, y - 28, x + 28, y + 28], 8, fill=(40, 100, 200))
        d.text((x, y), "P", font=font(40, True), fill=(255, 255, 255), anchor="mm")
    # destination flag and own-car arrow
    x, y = route_pts[-1]
    d.ellipse([x - 34, y - 34, x + 34, y + 34], fill=(255, 110, 60), outline=(255, 255, 255), width=6)
    x, y = P(-blk, 1.9 * blk)
    arrow = [(0, -60), (40, 44), (0, 22), (-40, 44)]
    d.ellipse([x - 90, y - 90, x + 90, y + 90], fill=(40, 120, 200))
    im2 = im.copy()
    d.polygon([(x + px * ca - py * sa, y + px * sa + py * ca) for px, py in arrow], fill=(255, 255, 255))
    im = Image.blend(im2, im, 1.0)
    im = im.resize((w, h), Image.LANCZOS)
    d = ImageDraw.Draw(im)
    # guidance card (top-left)
    d.rounded_rectangle([24, 24, 640, 230], 26, fill=(14, 18, 24))
    d.rounded_rectangle([24, 24, 640, 120], 26, fill=(26, 110, 190))
    d.text((70, 72), "↱", font=font(80, True), fill=(255, 255, 255), anchor="lm")
    d.text((170, 56), "350 m", font=font(54, True), fill=(255, 255, 255), anchor="lm")
    d.text((170, 100), "then turn right", font=font(28), fill=(220, 235, 255), anchor="lm")
    d.text((60, 172), "Aero Avenue", font=font(46, True), fill=(235, 242, 250), anchor="lm")
    # lane guidance
    for k in range(4):
        x = 420 + k * 52
        d.text((x, 172), "↑" if k < 3 else "↱", font=font(44, True), fill=(90, 100, 112) if k < 2 else (120, 210, 255), anchor="mm")
    # speed limit sign + current speed
    d.ellipse([w - 190, 30, w - 40, 180], fill=(255, 255, 255), outline=(220, 30, 30), width=16)
    d.text((w - 115, 105), "60", font=font(62, True), fill=(10, 10, 10), anchor="mm")
    # trip card (bottom-left)
    d.rounded_rectangle([24, h - 300, 560, h - 160], 24, fill=(14, 18, 24))
    d.text((60, h - 260), "22:07", font=font(52, True), fill=(235, 242, 250), anchor="lm")
    d.text((60, h - 200), "arrival  ·  18 km  ·  21 min", font=font(32), fill=(160, 170, 182), anchor="lm")
    d.text((520, h - 230), "78%", font=font(40, True), fill=(120, 255, 190), anchor="rm")
    # zoom / compass buttons (right)
    for k, lab in enumerate(("N", "+", "−")):
        y = 260 + k * 110
        d.ellipse([w - 120, y, w - 30, y + 90], fill=(14, 18, 24), outline=(60, 70, 84), width=3)
        d.text((w - 75, y + 45), lab, font=font(44, True), fill=(220, 228, 236), anchor="mm")
    # scale bar
    d.line([(w - 330, h - 180), (w - 150, h - 180)], fill=(220, 228, 236), width=5)
    d.text((w - 240, h - 210), "200 m", font=font(28), fill=(220, 228, 236), anchor="mm")
    # bottom dock with media
    d.rectangle([0, h - 130, w, h], fill=(10, 13, 18))
    d.rounded_rectangle([24, h - 112, 110, h - 22], 14, fill=(160, 70, 200))
    d.text((140, h - 86), "Midnight Drive", font=font(34, True), fill=(235, 242, 250), anchor="lm")
    d.text((140, h - 44), "Neon Coast", font=font(28), fill=(150, 160, 172), anchor="lm")
    d.rounded_rectangle([140, h - 20, 640, h - 14], 3, fill=(50, 58, 70))
    d.rounded_rectangle([140, h - 20, 360, h - 14], 3, fill=(70, 190, 255))
    for k, lab in enumerate(("NAV", "MEDIA", "PHONE", "CHARGE", "CAR", "⚙")):
        x = 900 + k * 190
        d.rounded_rectangle([x - 80, h - 108, x + 80, h - 26], 18, fill=(20, 60, 90) if k == 0 else (22, 28, 38))
        d.text((x, h - 67), lab, font=font(32, True), fill=(120, 210, 255) if k == 0 else (210, 218, 228), anchor="mm")
    im.save(path)


def climate(path, w=1024, h=384):
    im = Image.new("RGB", (w, h), BG)
    d = ImageDraw.Draw(im)
    d.text((140, 190), "21.5°", font=font(110, True), fill=(235, 242, 250), anchor="mm")
    d.text((w - 140, 190), "22.0°", font=font(110, True), fill=(235, 242, 250), anchor="mm")
    for k in range(5):
        x = 380 + k * 66
        d.rounded_rectangle([x, 230 - k * 22, x + 44, 280], 8, fill=ACC if k < 3 else (35, 45, 58))
    d.text((w / 2, 80), "AUTO", font=font(52, True), fill=ACC, anchor="mm")
    d.text((w / 2, 330), "A/C   ·   ❄   ·   ♨", font=font(40), fill=(160, 170, 180), anchor="mm")
    glow(im, 3).save(path)


def make_all():
    os.makedirs(C.TEXTURE_DIR, exist_ok=True)
    out = {}
    for name, fn in (("ui_cluster", cluster), ("ui_navigation", navigation), ("ui_climate", climate)):
        p = os.path.join(C.TEXTURE_DIR, name + ".png")
        fn(p)
        out[name] = p
    return out


if __name__ == "__main__":
    print(make_all())
