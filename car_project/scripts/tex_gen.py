"""Stage 6 — tileable PBR texture authoring (numpy + PIL, no external assets).

Writes textures/pbr/<name>_{basecolor,normal,roughness,alpha}.png.  All maps tile
seamlessly (built from periodic functions or wrapped filtering).

    carbon      2x2 twill weave           1024   tile 0.04 m
    leather     pebble grain              1024   tile 0.10 m
    quilt       diamond stitch + grain    2048   tile 0.09 m (2 x 2 diamonds)
    flake       metallic paint flakes     1024   tile 0.02 m
    brushed     brushed aluminium         1024   tile 0.10 m
    rubber      fine rubber texture       1024   tile 0.05 m
    liner       textured plastic          1024   tile 0.05 m
    carpet      looped pile               1024   tile 0.05 m
    alcantara   suede micro fibre         1024   tile 0.05 m
    grille      perforated speaker metal  1024   tile 0.03 m
    frit        ceramic frit dot fade     1024x256 (u tile 0.1 m, v = band width)
"""
import math
import os
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config as C

OUT = os.path.join(C.TEXTURE_DIR, "pbr")
RNG = np.random.default_rng(2026)


# ------------------------------------------------------------------ helpers
def wrap_blur(a, sigma):
    """Gaussian blur with wrap-around (FFT) -> keeps tiling."""
    h, w = a.shape
    fy = np.fft.fftfreq(h)[:, None]
    fx = np.fft.fftfreq(w)[None, :]
    g = np.exp(-2 * (math.pi * sigma) ** 2 * (fx ** 2 + fy ** 2))
    return np.real(np.fft.ifft2(np.fft.fft2(a) * g))


def tile_noise(n, sigma, seed=None):
    rng = np.random.default_rng(seed) if seed is not None else RNG
    a = wrap_blur(rng.standard_normal((n, n)), sigma)
    a -= a.min()
    return a / max(a.max(), 1e-9)


def height_to_normal(h, strength):
    """Tangent-space normal map (OpenGL / Blender convention, +Y up) from a height field 0..1."""
    dx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * 0.5 * strength
    dy = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) * 0.5 * strength
    nx, ny, nz = -dx, dy, np.ones_like(h)
    L = np.sqrt(nx ** 2 + ny ** 2 + nz ** 2)
    rgb = np.stack([nx / L, ny / L, nz / L], -1) * 0.5 + 0.5
    return (rgb * 255).clip(0, 255).astype(np.uint8)


def save_gray(a, path):
    Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8), "L").save(path)


def save_rgb(a, path):
    if a.dtype != np.uint8:
        a = (np.clip(a, 0, 1) * 255).astype(np.uint8)
    Image.fromarray(a, "RGB").save(path)


def P(name, kind):
    return os.path.join(OUT, f"{name}_{kind}.png")


# ------------------------------------------------------------------ materials
def carbon(n=1024):
    """2x2 twill: 8 tows per tile in each direction."""
    y, x = np.mgrid[0:n, 0:n] / n
    k = 8
    cx, cy = (x * k) % 1.0, (y * k) % 1.0
    ix, iy = np.floor(x * k).astype(int), np.floor(y * k).astype(int)
    over = ((ix + iy) // 2) % 2 == 0                  # twill pattern
    # tow cross-section: rounded bumps across the tow, fibres along it
    across_h = np.sin(np.pi * cy) ** 0.6
    across_v = np.sin(np.pi * cx) ** 0.6
    fib = tile_noise(n, 0.6, 1)
    fibres_h = 0.06 * np.sin(2 * np.pi * (y * k * 22) + fib * 6)
    fibres_v = 0.06 * np.sin(2 * np.pi * (x * k * 22) + fib * 6)
    h = np.where(over, across_h + fibres_h, across_v + fibres_v)
    save_rgb(height_to_normal(h, 3.0), P("carbon", "normal"))
    # anisotropic look: alternate tow brightness
    base = np.where(over, 0.030, 0.018) + 0.01 * fib
    save_rgb(np.stack([base, base * 1.03, base * 1.12], -1), P("carbon", "basecolor"))
    save_gray(0.26 + 0.08 * (1 - h / max(h.max(), 1e-6)), P("carbon", "roughness"))


def leather_grain(n, seed=3):
    cells = tile_noise(n, 3.0, seed)
    fine = tile_noise(n, 0.8, seed + 1)
    return 0.75 * (1 - np.abs(cells - 0.5) * 2) ** 2 + 0.25 * fine


def leather(n=1024):
    h = leather_grain(n)
    save_rgb(height_to_normal(h, 4.0), P("leather", "normal"))
    save_gray(0.38 + 0.18 * h, P("leather", "roughness"))


def quilt(n=2048):
    """2x2 diamonds per tile with recessed stitched seams; stitch colour in basecolor."""
    y, x = np.mgrid[0:n, 0:n] / n
    s1, s2 = (x + y) * 2.0, (x - y) * 2.0           # two diamond families, 2 per tile
    d1 = np.abs((s1 % 1.0) - 0.5)
    d2 = np.abs((s2 % 1.0) - 0.5)
    seam = np.maximum(d1, d2)                        # 0.5 at seam
    pad = np.clip((0.5 - seam) / 0.5, 0, 1) ** 0.35  # pillow profile
    grain = leather_grain(n, 7)
    h = 0.85 * pad + 0.04 * grain
    save_rgb(height_to_normal(h, 9.0), P("quilt", "normal"))
    # stitches: short dashes along the seams, offset to either side
    along = np.where(d1 > d2, s2, s1)
    dash = ((along * 28) % 1.0) < 0.55
    stitch = (np.abs(seam - 0.465) < 0.009) & dash
    base = np.full((n, n, 3), (0.022, 0.022, 0.024))
    base[stitch] = (0.55, 0.22, 0.06)
    save_rgb(base, P("quilt", "basecolor"))
    rough = 0.42 + 0.12 * grain
    rough[stitch] = 0.7
    save_gray(rough, P("quilt", "roughness"))


def flake(n=1024):
    """Random metallic flakes: each flake a small tilted facet."""
    nm = np.zeros((n, n, 3))
    nm[..., 2] = 1.0
    count = 9000
    xs = RNG.integers(0, n, count)
    ys = RNG.integers(0, n, count)
    tilt = RNG.normal(0, 0.35, (count, 2))
    r = 2
    for (x, y, (tx, ty)) in zip(xs, ys, tilt):
        for dy in range(-r, r + 1):
            for dx in range(-r, r + 1):
                if dx * dx + dy * dy <= r * r:
                    nm[(y + dy) % n, (x + dx) % n] = (tx, ty, 1.0)
    nm /= np.linalg.norm(nm, axis=-1, keepdims=True)
    save_rgb(((nm * 0.5 + 0.5) * 255).astype(np.uint8), P("flake", "normal"))


def brushed(n=1024):
    """Streaks: noise blurred strongly along X, barely along Y."""
    a = RNG.standard_normal((n, n))
    fy = np.fft.fftfreq(n)[:, None]
    fx = np.fft.fftfreq(n)[None, :]
    g = np.exp(-2 * (math.pi ** 2) * ((60 * fx) ** 2 + (0.7 * fy) ** 2))
    streak = np.real(np.fft.ifft2(np.fft.fft2(a) * g))
    streak = (streak - streak.min()) / max(np.ptp(streak), 1e-9)
    save_rgb(height_to_normal(streak, 1.5), P("brushed", "normal"))
    save_gray(0.20 + 0.16 * streak, P("brushed", "roughness"))


def simple_noise(name, n, sigma, strength, r0, r1, seed):
    h = tile_noise(n, sigma, seed)
    save_rgb(height_to_normal(h, strength), P(name, "normal"))
    save_gray(r0 + (r1 - r0) * h, P(name, "roughness"))


def carpet(n=1024):
    loops = tile_noise(n, 1.2, 21)
    fibres = tile_noise(n, 0.5, 22)
    h = 0.6 * loops + 0.4 * fibres
    save_rgb(height_to_normal(h, 6.0), P("carpet", "normal"))
    save_gray(0.85 + 0.15 * h, P("carpet", "roughness"))


def grille(n=1024):
    """Hex perforation: alpha 0 in holes, normal rim around them."""
    y, x = np.mgrid[0:n, 0:n] / n
    k = 12
    gy = y * k * 2 / math.sqrt(3)
    row = np.floor(gy).astype(int)
    gx = x * k + (row % 2) * 0.5
    fx, fy = (gx % 1.0) - 0.5, (gy % 1.0) - 0.5
    d = np.sqrt(fx ** 2 + (fy * math.sqrt(3) / 2) ** 2)
    hole = d < 0.30
    h = np.clip((d - 0.30) / 0.08, 0, 1)
    save_rgb(height_to_normal(h, 4.0), P("grille", "normal"))
    save_gray(np.where(hole, 0.0, 1.0), P("grille", "alpha"))


def frit(w=1024, hgt=256, solid=0.55):
    """u: along the edge (tile), v: 0 = glass edge -> 1 = inner end of the band."""
    y, x = np.mgrid[0:hgt, 0:w]
    u = x / w * 18.0
    v = y / hgt
    cell_v = v * 4.5
    fu, fv = (u % 1.0) - 0.5, (cell_v % 1.0) - 0.5
    d = np.sqrt(fu ** 2 + fv ** 2)
    rad = 0.62 * np.clip(1 - (v - solid) / (1 - solid), 0, 1)
    a = np.where(v < solid, 1.0, (d < rad).astype(float))
    a = np.flipud(a)            # image rows top->bottom, UV v bottom->top
    save_gray(a, P("frit", "alpha"))


def main():
    os.makedirs(OUT, exist_ok=True)
    carbon()
    leather()
    quilt()
    flake()
    brushed()
    simple_noise("rubber", 1024, 0.7, 1.5, 0.78, 0.92, 31)
    simple_noise("liner", 1024, 1.0, 3.0, 0.70, 0.90, 32)
    simple_noise("alcantara", 1024, 0.6, 2.0, 0.88, 1.0, 33)
    carpet()
    grille()
    frit()
    print("textures ->", OUT, sorted(os.listdir(OUT)))


if __name__ == "__main__":
    main()
