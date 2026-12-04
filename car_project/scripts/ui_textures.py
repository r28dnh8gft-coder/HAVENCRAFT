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


def navigation(path, w=2048, h=1152):
    rnd = random.Random(7)
    im = Image.new("RGB", (w, h), (12, 18, 26))
    d = ImageDraw.Draw(im)
    # blocks / roads
    for k in range(60):
        x, y = rnd.randint(0, w), rnd.randint(0, h)
        d.rectangle([x, y, x + rnd.randint(60, 260), y + rnd.randint(40, 200)], fill=(18, 27, 38))
    for k in range(14):
        y = rnd.randint(0, h)
        d.line([(0, y), (w, y + rnd.randint(-200, 200))], fill=(44, 58, 74), width=rnd.choice((10, 16, 24)))
    for k in range(14):
        x = rnd.randint(0, w)
        d.line([(x, 0), (x + rnd.randint(-300, 300), h)], fill=(44, 58, 74), width=rnd.choice((10, 16, 24)))
    d.polygon([(0, 820), (500, 700), (900, 760), (1300, 640), (2048, 700), (2048, 1152), (0, 1152)], fill=(14, 40, 60))
    route = [(1024, 1100), (1024, 860), (1180, 720), (1180, 520), (1450, 380), (1700, 300)]
    d.line(route, fill=ACC, width=26, joint="curve")
    d.polygon([(1024, 1000), (990, 1070), (1024, 1050), (1058, 1070)], fill=(255, 255, 255))
    d.ellipse([1680, 280, 1720, 320], fill=(255, 120, 60))
    # top bar
    d.rectangle([0, 0, w, 120], fill=(8, 12, 18))
    d.text((60, 60), "↱  350 m   Aero Avenue", font=font(56, True), fill=(235, 242, 250), anchor="lm")
    d.text((w - 60, 60), "ETA 22:07  ·  18 km", font=font(48), fill=(170, 180, 190), anchor="rm")
    # bottom dock
    d.rectangle([0, h - 140, w, h], fill=(8, 12, 18))
    for k, lab in enumerate(("NAV", "MEDIA", "PHONE", "CHARGE", "CAR", "SETTINGS")):
        x = 170 + k * 340
        d.rounded_rectangle([x - 120, h - 115, x + 120, h - 25], 20, fill=(22, 30, 42) if k else (20, 60, 90))
        d.text((x, h - 70), lab, font=font(40, True), fill=(220, 228, 236) if k else ACC, anchor="mm")
    glow(im, 4).save(path)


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
