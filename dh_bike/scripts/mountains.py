"""Alpine scene for the DH bike: a meadow on a ridge with a dirt trail, a
forested valley behind it and snowy peaks in the distance, golden-hour sun,
procedural sky with a cloud layer and aerial haze.

Extras: a full-face helmet resting on a boulder, a wooden trail marker and
a small stone cairn.

Everything is procedural (mathutils.noise + shader nodes), no image files.
"""
import math
import random
import bpy
import bmesh
from mathutils import Vector, Matrix, noise

import matlib
from matlib import NB

SUN_ELEV = math.radians(17.0)
SUN_AZ = math.radians(215.0)            # direction the light comes FROM, measured from +X toward +Y
SUN_DIR = Vector((math.cos(SUN_AZ) * math.cos(SUN_ELEV), math.sin(SUN_AZ) * math.cos(SUN_ELEV),
                  math.sin(SUN_ELEV)))
HAZE = (0.62, 0.70, 0.82)
HAZE_STRENGTH = 0.6
BIKE_X = 0.65                           # middle of the wheelbase


def coll(name):
    c = bpy.data.collections.get(name)
    if c is None:
        c = bpy.data.collections.new(name)
        bpy.context.scene.collection.children.link(c)
    return c


def smoothstep(a, b, x):
    t = max(0.0, min(1.0, (x - a) / (b - a)))
    return t * t * (3 - 2 * t)


def fbm(x, y, s, octaves=5, seed=0.0):
    return noise.fractal(Vector((x * s + seed, y * s - seed, 0.37 + seed)), 1.0, 2.0, octaves,
                         noise_basis='PERLIN_ORIGINAL')


# ---------------------------------------------------------- heightfield ----
def trail_y(x):
    return 0.55 * math.sin(x * 0.09) + 0.35 * math.sin(x * 0.031 + 1.0) - 0.35 * math.sin(1.0)


def height(x, y):
    """Near terrain height and masks: returns (z, trail, grass, forest)."""
    hill = 1.3 * fbm(x, y, 0.028, 5) + 0.18 * fbm(x, y, 0.22, 4, 3.1)
    micro = 0.03 * fbm(x, y, 1.8, 3, 7.7)
    z = hill + micro - 0.035 * y
    # the ground falls away behind the bike into the valley
    if y > 4.0:
        z -= 30.0 * ((y - 4.0) / 40.0) ** 1.75
    z -= 0.0012 * (x - BIKE_X) ** 2
    # flat, firm spot under the bike
    d_bike = math.hypot((x - BIKE_X) / 1.6, y / 1.0)
    fb = 1.0 - smoothstep(1.0, 3.2, d_bike)
    # trail
    ty = trail_y(x)
    dy = abs(y - ty)
    tm = 1.0 - smoothstep(0.40, 1.05, dy)
    tz = 0.85 * (1.3 * fbm(x, ty, 0.028, 5) - 0.035 * ty) - 0.0012 * (x - BIKE_X) ** 2
    rut = -0.045 * (1.0 - smoothstep(0.0, 0.45, dy)) + 0.035 * math.exp(-((dy - 0.75) / 0.18) ** 2)
    rut += 0.012 * fbm(x, y, 3.0, 2, 1.3)
    tz += rut
    z = z * (1 - tm) + tz * tm
    z0 = 0.002 * fbm(x, y, 6.0, 2)
    z = z * (1 - fb) + z0 * fb
    grass = (1.0 - tm) * (1.0 - fb * 0.85) * (1.0 - smoothstep(16.0, 26.0, math.hypot(x - BIKE_X, y + 3.0)))
    grass *= 1.0 - smoothstep(3.0, 6.0, y)  # meadow ends at the edge of the drop
    forest = smoothstep(26.0, 40.0, y) * (0.35 + 0.65 * smoothstep(-0.2, 0.3, fbm(x, y, 0.05, 3, 4.2)))
    return z, tm, grass, forest


def build_near_terrain(mat):
    NU, NV = 360, 320
    verts, trail, grass, forest = [], [], [], []
    for j in range(NV):
        v = j / (NV - 1)
        y = -14.0 + 150.0 * v ** 1.9
        half = 10.0 + 140.0 * v ** 1.25
        for i in range(NU):
            u = i / (NU - 1)
            x = BIKE_X + (2 * u - 1) * half
            z, tm, gw, fw = height(x, y)
            verts.append((x, y, z))
            trail.append(tm)
            grass.append(gw)
            forest.append(fw)
    faces = []
    for j in range(NV - 1):
        for i in range(NU - 1):
            a = j * NU + i
            faces.append((a, a + 1, a + NU + 1, a + NU))
    me = bpy.data.meshes.new("Terrain_Near")
    me.from_pydata(verts, [], faces)
    me.update()
    for p in me.polygons:
        p.use_smooth = True
    at = me.attributes.new("trail", 'FLOAT', 'POINT')
    at.data.foreach_set("value", trail)
    ob = bpy.data.objects.new("Terrain_Near", me)
    coll("Environment").objects.link(ob)
    me.materials.append(mat)
    for name, w in (("grass", grass), ("forest", forest), ("flowers", grass), ("rocks", [1.0 - t for t in trail])):
        vg = ob.vertex_groups.new(name=name)
        for idx, wv in enumerate(w):
            if wv > 0.01:
                vg.add([idx], wv, 'REPLACE')
    return ob


def far_height(x, y):
    m = noise.ridged_multi_fractal(Vector((x / 1700.0, y / 1700.0, 0.5)), 0.95, 2.05, 8, 1.0, 2.2,
                                   noise_basis='PERLIN_ORIGINAL')
    hills = 40.0 * fbm(x, y, 1 / 260.0, 5, 2.0)
    ramp = smoothstep(400.0, 2600.0, y)
    # a dominant massif slightly left of centre
    massif = 520.0 * math.exp(-(((x + 500.0) / 1500.0) ** 2 + ((y - 3600.0) / 1300.0) ** 2))
    return -205.0 + hills + ramp * (m * 330.0 + massif) + 0.0


def build_far_terrain(mat):
    NU, NV = 480, 360
    verts, forest = [], []
    for j in range(NV):
        v = j / (NV - 1)
        y = 110.0 + 7500.0 * v ** 1.6
        half = 900.0 + 8000.0 * v
        for i in range(NU):
            u = i / (NU - 1)
            x = BIKE_X + (2 * u - 1) * half
            z = far_height(x, y)
            verts.append((x, y, z))
            fw = (1.0 - smoothstep(-120.0, 10.0, z)) * (1.0 - smoothstep(900.0, 1500.0, y)) * \
                 (1.0 - smoothstep(1800.0, 2600.0, abs(x)))
            forest.append(fw)
    faces = []
    for j in range(NV - 1):
        for i in range(NU - 1):
            a = j * NU + i
            faces.append((a, a + 1, a + NU + 1, a + NU))
    me = bpy.data.meshes.new("Terrain_Far")
    me.from_pydata(verts, [], faces)
    me.update()
    for p in me.polygons:
        p.use_smooth = True
    ob = bpy.data.objects.new("Terrain_Far", me)
    coll("Environment").objects.link(ob)
    me.materials.append(mat)
    vg = ob.vertex_groups.new(name="forest")
    for idx, wv in enumerate(forest):
        if wv > 0.01:
            vg.add([idx], wv, 'REPLACE')
    return ob


# ------------------------------------------------------------ materials ----
def add_haze(g, shader_out, scale=2600.0, min_dist=25.0):
    """Mix a shader toward a sky-coloured emission with camera distance."""
    cam = g.node("ShaderNodeCameraData")
    d = g.math('SUBTRACT', cam.outputs["View Distance"], min_dist)
    d = g.math('MAXIMUM', d, 0.0)
    e = g.math('DIVIDE', d, -scale)
    e = g.math('EXPONENT', e)
    fac = g.math('SUBTRACT', 1.0, e)
    fac = g.math('MULTIPLY', fac, 0.72)
    em = g.node("ShaderNodeEmission", Strength=HAZE_STRENGTH)
    em.inputs["Color"].default_value = (*HAZE, 1)
    mix = g.node("ShaderNodeMixShader")
    g.link(fac, mix.inputs[0])
    g.link(shader_out, mix.inputs[1])
    g.link(em.outputs[0], mix.inputs[2])
    return mix.outputs[0]


def principled(g, base, rough, normal=None):
    b = g.node("ShaderNodeBsdfPrincipled")
    for sock, v in (("Base Color", base), ("Roughness", rough)):
        if isinstance(v, (tuple, list)):
            b.inputs[sock].default_value = (*v, 1)
        elif isinstance(v, (int, float)):
            b.inputs[sock].default_value = v
        else:
            g.link(v, b.inputs[sock])
    if normal is not None:
        g.link(normal, b.inputs["Normal"])
    return b


def new_mat(name):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.remove(nt.nodes.get("Principled BSDF"))
    return m, NB(m), nt.nodes.get("Material Output")


def terrain_material():
    m, g, out = new_mat("M_Terrain_Meadow")
    tc = g.node("ShaderNodeTexCoord")
    pos = tc.outputs["Object"]
    trail = g.node("ShaderNodeAttribute", _attribute_name="trail")
    geo = g.node("ShaderNodeNewGeometry")
    nz = g.node("ShaderNodeSeparateXYZ")
    g.link(geo.outputs["Normal"], nz.inputs[0])
    # grass colours
    n1 = g.noise(pos, 0.35, detail=6)
    n2 = g.noise(pos, 4.0, detail=8)
    grass = g.mixcol(g.maprange(n1.outputs["Fac"], 0.35, 0.65, 0, 1), (0.035, 0.065, 0.014), (0.09, 0.10, 0.03))
    grass = g.mixcol(g.maprange(n2.outputs["Fac"], 0.55, 0.75, 0, 0.6), grass, (0.15, 0.11, 0.05))
    # dirt + pebbles
    vor = g.node("ShaderNodeTexVoronoi", Scale=45.0)
    g.link(pos, vor.inputs["Vector"])
    peb = g.maprange(vor.outputs["Distance"], 0.0, 0.35, 1.0, 0.0)
    dirt = g.mixcol(g.noise(pos, 6.0).outputs["Fac"], (0.085, 0.050, 0.026), (0.18, 0.115, 0.060))
    dirt = g.mixcol(g.math('MULTIPLY', peb, 0.3), dirt, (0.17, 0.13, 0.09))
    # rock on steep faces
    rock = g.mixcol(g.noise(pos, 1.5, detail=10).outputs["Fac"], (0.11, 0.10, 0.095), (0.26, 0.25, 0.23))
    steep = g.maprange(nz.outputs["Z"], 0.72, 0.86, 1.0, 0.0)
    tmask = g.maprange(g.math('ADD', trail.outputs["Fac"], g.maprange(n2.outputs["Fac"], 0.3, 0.7, -0.25, 0.25)),
                       0.35, 0.6, 0.0, 1.0)
    base = g.mixcol(steep, grass, rock)
    base = g.mixcol(tmask, base, dirt)
    rough = g.mixf(tmask, 0.92, 0.85)
    # bump: soil clods on the trail, softer elsewhere
    h1 = g.noise(pos, 25.0, detail=10, rough=0.7).outputs["Fac"]
    h = g.math('ADD', h1, g.math('MULTIPLY', peb, tmask))
    bp = g.node("ShaderNodeBump", Strength=0.6, Distance=0.01)
    g.link(h, bp.inputs["Height"])
    b = principled(g, base, rough, bp.outputs["Normal"])
    g.link(add_haze(g, b.outputs[0], scale=5000.0), out.inputs["Surface"])
    return m


def far_material():
    m, g, out = new_mat("M_Terrain_Far")
    tc = g.node("ShaderNodeTexCoord")
    pos = tc.outputs["Object"]
    geo = g.node("ShaderNodeNewGeometry")
    sp = g.node("ShaderNodeSeparateXYZ")
    g.link(geo.outputs["Position"], sp.inputs[0])
    sn = g.node("ShaderNodeSeparateXYZ")
    g.link(geo.outputs["Normal"], sn.inputs[0])
    n = g.noise(pos, 0.004, detail=10, rough=0.6)
    strata = g.node("ShaderNodeTexWave", Scale=0.02, Distortion=6.0, Detail=4.0, _bands_direction='Z')
    g.link(pos, strata.inputs["Vector"])
    n2 = g.noise(pos, 0.0012, detail=12, rough=0.65, distortion=0.8)
    rock = g.mixcol(g.maprange(n2.outputs["Fac"], 0.3, 0.7, 0.0, 1.0), (0.055, 0.052, 0.05), (0.19, 0.17, 0.15))
    forest = g.mixcol(n.outputs["Fac"], (0.012, 0.03, 0.012), (0.035, 0.055, 0.02))
    alp = g.mixcol(n.outputs["Fac"], (0.08, 0.09, 0.03), (0.17, 0.15, 0.08))
    zz = g.math('ADD', sp.outputs["Z"], g.maprange(n.outputs["Fac"], 0.3, 0.7, -90.0, 90.0))
    low = g.maprange(zz, -40.0, 40.0, 1.0, 0.0)
    base = g.mixcol(g.maprange(zz, 40.0, 160.0, 0.0, 1.0), alp, rock)
    base = g.mixcol(low, base, forest)
    steep = g.maprange(sn.outputs["Z"], 0.55, 0.75, 1.0, 0.0)
    base = g.mixcol(g.math('MULTIPLY', steep, g.math('SUBTRACT', 1.0, low)), base, rock)
    snow = g.math('MULTIPLY', g.maprange(zz, 360.0, 430.0, 0.0, 1.0), g.maprange(sn.outputs["Z"], 0.42, 0.62, 0.0, 1.0))
    base = g.mixcol(snow, base, (0.85, 0.87, 0.92))
    rough = g.mixf(snow, 0.9, 0.45)
    bp = g.node("ShaderNodeBump", Strength=0.5, Distance=4.0)
    g.link(g.noise(pos, 0.03, detail=12, rough=0.65).outputs["Fac"], bp.inputs["Height"])
    b = principled(g, base, rough, bp.outputs["Normal"])
    g.link(add_haze(g, b.outputs[0], scale=9000.0, min_dist=150.0), out.inputs["Surface"])
    return m


def foliage_material(name, c1, c2, translucent=0.35, haze_scale=2600.0, needles=False):
    m, g, out = new_mat(name)
    oi = g.node("ShaderNodeObjectInfo")
    tc = g.node("ShaderNodeTexCoord")
    col = g.mixcol(oi.outputs["Random"], c1, c2)
    tipf = g.node("ShaderNodeSeparateXYZ")
    g.link(tc.outputs["Generated"], tipf.inputs[0])
    if not needles:   # dry, yellowish blade tips
        col = g.mixcol(g.maprange(tipf.outputs["Y"], 0.6, 1.0, 0.0, 0.35), col, (0.20, 0.16, 0.07))
    nrm = None
    if needles:
        # needle clumps: fine stretched noise in the bump and colour
        mp = g.node("ShaderNodeMapping")
        g.link(tc.outputs["Object"], mp.inputs["Vector"])
        mp.inputs["Scale"].default_value = (1.0, 1.0, 0.25)
        nz = g.noise(mp.outputs[0], 220.0, detail=6, rough=0.7)
        bp = g.node("ShaderNodeBump", Strength=0.8, Distance=0.02)
        g.link(nz.outputs["Fac"], bp.inputs["Height"])
        nrm = bp.outputs["Normal"]
        col = g.mixcol(g.maprange(nz.outputs["Fac"], 0.3, 0.7, 0.0, 0.6), (0.004, 0.012, 0.006), col)
    b = principled(g, col, 0.55, nrm)
    tr = g.node("ShaderNodeBsdfTranslucent")
    g.link(col, tr.inputs["Color"])
    mix = g.node("ShaderNodeMixShader")
    mix.inputs[0].default_value = translucent
    g.link(b.outputs[0], mix.inputs[1])
    g.link(tr.outputs[0], mix.inputs[2])
    g.link(add_haze(g, mix.outputs[0], scale=haze_scale), out.inputs["Surface"])
    return m


def simple_material(name, color, rough=0.6, bump=0.0, bump_scale=20.0, haze=True, noise_col=None):
    m, g, out = new_mat(name)
    tc = g.node("ShaderNodeTexCoord")
    base = color
    if noise_col:
        base = g.mixcol(g.noise(tc.outputs["Object"], 3.0, detail=8).outputs["Fac"], color, noise_col)
    nrm = None
    if bump:
        bp = g.node("ShaderNodeBump", Strength=bump, Distance=0.02)
        g.link(g.noise(tc.outputs["Object"], bump_scale, detail=12, rough=0.7).outputs["Fac"], bp.inputs["Height"])
        nrm = bp.outputs["Normal"]
    b = principled(g, base, rough, nrm)
    g.link(add_haze(g, b.outputs[0]) if haze else b.outputs[0], out.inputs["Surface"])
    return m


def cloud_material():
    m, g, out = new_mat("M_Clouds")
    tc = g.node("ShaderNodeTexCoord")
    mp = g.node("ShaderNodeMapping")
    g.link(tc.outputs["Object"], mp.inputs["Vector"])
    mp.inputs["Scale"].default_value = (1.0, 2.2, 1.0)
    n = g.noise(mp.outputs[0], 0.00055, detail=12, rough=0.62, distortion=0.3)
    dens = g.maprange(n.outputs["Fac"], 0.57, 0.78, 0.0, 0.85)
    tr = g.node("ShaderNodeBsdfTransparent")
    dif = g.node("ShaderNodeBsdfTranslucent")
    dif.inputs["Color"].default_value = (0.95, 0.93, 0.92, 1)
    df2 = g.node("ShaderNodeBsdfDiffuse")
    df2.inputs["Color"].default_value = (0.9, 0.88, 0.86, 1)
    ad = g.node("ShaderNodeAddShader")
    g.link(dif.outputs[0], ad.inputs[0])
    g.link(df2.outputs[0], ad.inputs[1])
    mix = g.node("ShaderNodeMixShader")
    g.link(dens, mix.inputs[0])
    g.link(tr.outputs[0], mix.inputs[1])
    g.link(ad.outputs[0], mix.inputs[2])
    g.link(mix.outputs[0], out.inputs["Surface"])
    return m


# ---------------------------------------------------------------- assets --
def to_y_up(bm):
    """Particle instances use the object's +Y as 'up'."""
    bm.transform(Matrix.Rotation(math.radians(-90), 4, 'X'))


def hidden_asset(name, bm, mats, smooth=True):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = smooth
    for mt in mats:
        me.materials.append(mt)
    ob = bpy.data.objects.new(name, me)
    coll("Assets").objects.link(ob)
    return ob


def grass_clump(mat, seed=1):
    rnd = random.Random(seed)
    bm = bmesh.new()
    for k in range(22):
        a = rnd.uniform(0, 2 * math.pi)
        r0 = rnd.uniform(0, 0.06)
        base = Vector((math.cos(a) * r0, math.sin(a) * r0, -0.01))
        hgt = rnd.uniform(0.09, 0.30)
        lean = Vector((math.cos(a), math.sin(a), 0)) * rnd.uniform(0.02, 0.12)
        twist = rnd.uniform(0, math.pi)
        side = Vector((math.cos(twist), math.sin(twist), 0))
        w = rnd.uniform(0.0016, 0.0032)
        rows = []
        segs = 5
        for s in range(segs + 1):
            t = s / segs
            c = base + Vector((0, 0, hgt * t)) + lean * (t * t) * 2.0
            ww = w * (1 - t) + 0.0002
            rows.append((bm.verts.new(c - side * ww), bm.verts.new(c + side * ww)))
        for (a0, a1), (b0, b1) in zip(rows[:-1], rows[1:]):
            bm.faces.new((a0, a1, b1, b0))
    to_y_up(bm)
    return hidden_asset(f"Asset_Grass_{seed}", bm, [mat])


def flower(mat_stem, mat_petal, seed=1):
    rnd = random.Random(seed)
    bm = bmesh.new()
    n_stem = len(bm.faces)
    for k in range(3):
        a = rnd.uniform(0, 2 * math.pi)
        base = Vector((math.cos(a) * 0.02, math.sin(a) * 0.02, -0.01))
        h = rnd.uniform(0.14, 0.28)
        top = base + Vector((rnd.uniform(-0.03, 0.03), rnd.uniform(-0.03, 0.03), h))
        mtx, L = frame(base, top)
        bmesh.ops.create_cone(bm, cap_ends=False, segments=5, radius1=0.0012, radius2=0.0009, depth=L,
                              matrix=mtx @ Matrix.Translation((0, 0, L / 2)))
        stem_end = len(bm.faces)
        for p in range(6):
            pa = 2 * math.pi * p / 6
            c = top + Vector((math.cos(pa) * 0.008, math.sin(pa) * 0.008, 0.002))
            ret = bmesh.ops.create_uvsphere(bm, u_segments=6, v_segments=4, radius=1.0,
                                            matrix=Matrix.Translation(c) @ Matrix.Rotation(pa, 4, 'Z') @
                                            Matrix.Diagonal((0.009, 0.0045, 0.0012, 1)))
            for f in {f for v in ret["verts"] for f in v.link_faces}:
                f.material_index = 1
        ret = bmesh.ops.create_uvsphere(bm, u_segments=6, v_segments=4, radius=0.0035,
                                        matrix=Matrix.Translation(top + Vector((0, 0, 0.003))))
        for f in {f for v in ret["verts"] for f in v.link_faces}:
            f.material_index = 2
    to_y_up(bm)
    return bm


def frame(p0, p1):
    d = p1 - p0
    z = d.normalized()
    ref = Vector((0, 1, 0)) if abs(z.y) < 0.9 else Vector((1, 0, 0))
    x = ref.cross(z).normalized()
    y = z.cross(x)
    m = Matrix((x, y, z)).transposed().to_4x4()
    m.translation = p0
    return m, d.length


def rock_bm(seed, radius=1.0, flat=0.6, detail=3):
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=detail, radius=radius)
    off = Vector((seed * 3.1, seed * 1.7, seed * 2.3))
    for v in bm.verts:
        p = v.co.normalized()
        d = 1.0 + 0.35 * noise.fractal(p * 1.2 + off, 1.0, 2.0, 4) + \
            0.08 * noise.fractal(p * 6.0 + off, 1.0, 2.0, 3)
        # facets: crude planar cuts
        for k in range(4):
            n = Vector((math.sin(seed + k * 1.9), math.cos(seed * 1.3 + k), math.sin(seed * 0.7 + k * 2.2))).normalized()
            if p.dot(n) > 0.6:
                d = min(d, 0.6 / max(p.dot(n), 1e-3) * 1.05)
        v.co = p * radius * d
        v.co.z *= flat
    return bm


def pine(mat_trunk, mat_needles, seed=1):
    """Spruce, 1 m tall: trunk + ~24 whorls of drooping, jagged branch skirts."""
    rnd = random.Random(seed)
    bm = bmesh.new()
    H = 1.0
    bmesh.ops.create_cone(bm, cap_ends=True, segments=8, radius1=0.018, radius2=0.003, depth=H,
                          matrix=Matrix.Translation((0, 0, H * 0.5)))
    n_trunk = len(bm.faces)
    tiers = 24
    for t in range(tiers):
        f = t / (tiers - 1)
        z0 = 0.10 + f * 0.86
        r = 0.20 * (1 - f) ** 0.95 + 0.018
        r *= rnd.uniform(0.85, 1.12)
        n_br = rnd.randint(9, 13)
        rot0 = rnd.uniform(0, 2 * math.pi)
        hub = bm.verts.new((0, 0, z0 + 0.02))
        outer = []
        for s_ in range(n_br * 2):
            a = rot0 + math.pi * s_ / n_br + rnd.uniform(-0.08, 0.08)
            tip = s_ % 2 == 0
            rr = r * (rnd.uniform(0.85, 1.1) if tip else rnd.uniform(0.45, 0.6))
            droop = (0.07 if tip else 0.035) * (rr / 0.2) + rnd.uniform(0, 0.015)
            outer.append(bm.verts.new((math.cos(a) * rr, math.sin(a) * rr, z0 - droop)))
        mids = [bm.verts.new((v.co.x * 0.5, v.co.y * 0.5, z0 + 0.005 - 0.01 * rnd.random())) for v in outer]
        n = len(outer)
        for s_ in range(n):
            bm.faces.new((mids[s_], outer[s_], outer[(s_ + 1) % n], mids[(s_ + 1) % n]))
            bm.faces.new((hub, mids[s_], mids[(s_ + 1) % n]))
    # crown tip
    bmesh.ops.create_cone(bm, cap_ends=False, segments=6, radius1=0.02, radius2=0.0, depth=0.06,
                          matrix=Matrix.Translation((0, 0, H + 0.01)))
    for i, fc in enumerate(bm.faces):
        fc.material_index = 0 if i < n_trunk else 1
    to_y_up(bm)
    ob = hidden_asset(f"Asset_Pine_{seed}", bm, [mat_trunk, mat_needles], smooth=True)
    ob.data.materials[1] = mat_needles
    return ob


def particles(ob, name, inst, count, vgroup, size, size_rand, seed=0, collection=None):
    md = ob.modifiers.new(name, 'PARTICLE_SYSTEM')
    psys = ob.particle_systems[-1]
    psys.seed = seed
    ps = psys.settings
    ps.name = name
    ps.type = 'HAIR'
    ps.count = count
    ps.hair_length = 1.0
    ps.emit_from = 'FACE'
    ps.use_emit_random = True
    ps.distribution = 'RAND'
    ps.render_type = 'COLLECTION' if collection else 'OBJECT'
    if collection:
        ps.instance_collection = collection
        ps.use_collection_pick_random = True
    else:
        ps.instance_object = inst
    ps.use_advanced_hair = True
    ps.use_rotations = True
    ps.rotation_mode = 'GLOB_Z'
    ps.phase_factor_random = 2.0
    ps.rotation_factor_random = 0.04
    ps.particle_size = size
    ps.size_random = size_rand
    psys.vertex_group_density = vgroup
    ob.show_instancer_for_render = True
    return psys


# ----------------------------------------------------------------- props --
def helmet(M, loc, rot_z):
    """Full-face DH helmet: shell with chin bar and eye port, visor, liner."""
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=48, v_segments=32, radius=1.0)
    kill = []
    for v in bm.verts:
        x, y, z = v.co
        if z < -0.50 and x < 0.25:
            kill.append(v)                       # open neck at the back
        elif z < -0.86:
            kill.append(v)                       # bottom opening
        elif x > 0.30 and -0.30 < z < 0.36 and abs(y) < 0.78:
            kill.append(v)                       # eye port
    bmesh.ops.delete(bm, geom=kill, context='VERTS')
    for v in bm.verts:
        x, y, z = v.co
        sx = 0.165 if x > 0 else 0.150
        sz = 0.140 if z > 0 else 0.165
        v.co = Vector((x * sx, y * 0.120, z * sz))
        if x > 0.2 and z < -0.3:
            v.co.x += 0.045 * min(1.0, (-z - 0.3) / 0.4) * x     # jutting chin bar
        if z > 0.6:
            v.co.z -= 0.012 * (z - 0.6) / 0.4                   # flatter crown
    me_ob = bpy.data.meshes.new("Helmet_Shell")
    bm.to_mesh(me_ob)
    bm.free()
    for p in me_ob.polygons:
        p.use_smooth = True
    shell = bpy.data.objects.new("Helmet_Shell", me_ob)
    coll("Props").objects.link(shell)
    me_ob.materials.append(M["helmet"])
    me_ob.materials.append(M["paint"])
    # copper stripe on the crown: faces near y = 0, top
    for p in me_ob.polygons:
        c = p.center
        if abs(c.y) < 0.018 and c.z > 0.02:
            p.material_index = 1
    sol = shell.modifiers.new("Thickness", 'SOLIDIFY')
    sol.thickness = 0.012
    sol.offset = -1
    sol.material_offset_rim = 0
    sub = shell.modifiers.new("Smooth", 'SUBSURF')
    sub.levels = 2
    sub.render_levels = 2
    # liner (inside, dark fabric)
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=32, v_segments=16, radius=1.0)
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if v.co.z < -0.5 or (v.co.x > 0.45 and v.co.z < 0.3)],
                     context='VERTS')
    for v in bm.verts:
        v.co = Vector((v.co.x * 0.132, v.co.y * 0.100, v.co.z * 0.118))
    me = bpy.data.meshes.new("Helmet_Liner")
    bm.to_mesh(me)
    bm.free()
    liner = bpy.data.objects.new("Helmet_Liner", me)
    me.materials.append(M["liner"])
    coll("Props").objects.link(liner)
    # visor
    bm = bmesh.new()
    rows = []
    for i in range(7):
        a = math.radians(-58 + 116 * i / 6)
        row = []
        for k in range(4):
            r = 0.138 + k * 0.011 * (1.0 - 0.35 * abs(i - 3) / 3)   # peak, shorter at the sides
            row.append(bm.verts.new((math.cos(a) * r, math.sin(a) * r * 0.80, 0.082 + k * 0.003)))
        rows.append(row)
    for r0, r1 in zip(rows[:-1], rows[1:]):
        for k in range(3):
            bm.faces.new((r0[k], r0[k + 1], r1[k + 1], r1[k]))
    me = bpy.data.meshes.new("Helmet_Visor")
    bm.to_mesh(me)
    bm.free()
    visor = bpy.data.objects.new("Helmet_Visor", me)
    me.materials.append(M["black"])
    coll("Props").objects.link(visor)
    s2 = visor.modifiers.new("T", 'SOLIDIFY')
    s2.thickness = 0.003
    visor.modifiers.new("S", 'SUBSURF').levels = 2
    # vents on the chin bar
    bm = bmesh.new()
    for yy in (-0.025, 0.0, 0.025):
        bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Translation((0.148, yy, -0.088)) @
                              Matrix.Diagonal((0.012, 0.012, 0.03, 1)))
    me = bpy.data.meshes.new("Helmet_Vents")
    bm.to_mesh(me)
    bm.free()
    vents = bpy.data.objects.new("Helmet_Vents", me)
    me.materials.append(M["black"])
    coll("Props").objects.link(vents)
    root = bpy.data.objects.new("Helmet", None)
    coll("Props").objects.link(root)
    for o in (shell, liner, visor, vents):
        o.parent = root
    root.location = loc
    root.rotation_euler = (math.radians(-8), math.radians(4), rot_z)
    return root


def flag_ribbon(mats, z, half):
    """Blue-and-yellow ribbon knotted round the post, two tails in the wind."""
    out = []
    for col, dz in (("blue", 0.011), ("yellow", -0.011)):
        bm = bmesh.new()
        # loop round the square post
        ring = [(half, half), (-half, half), (-half, -half), (half, -half)]
        lo = [bm.verts.new((x * 1.02, y * 1.02, z + dz - 0.011)) for x, y in ring]
        hi = [bm.verts.new((x * 1.02, y * 1.02, z + dz + 0.011)) for x, y in ring]
        for i in range(4):
            bm.faces.new((lo[i], lo[(i + 1) % 4], hi[(i + 1) % 4], hi[i]))
        # two tails from the corner, fluttering downwind (+X, -Y)
        for tail, (ln, ph, spread) in enumerate(((0.36, 0.0, 0.25), (0.30, 1.7, -0.15))):
            prev = None
            steps = 28
            for s in range(steps + 1):
                t = s / steps
                x = half + t * ln
                y = -half - t * ln * spread + 0.035 * math.sin(t * 10.0 + ph) * t
                zz = z - 0.10 * t * t + 0.012 * math.sin(t * 13.0 + ph)
                twist = 0.5 * math.sin(t * 6.0 + ph) * t
                w = 0.011
                off = Vector((0.0, math.sin(twist) * w, math.cos(twist) * w))
                c = Vector((x, y, zz + dz * math.cos(twist)))
                a, b = bm.verts.new(c - off), bm.verts.new(c + off)
                if prev:
                    bm.faces.new((prev[0], a, b, prev[1]))
                prev = (a, b)
        me = bpy.data.meshes.new(f"Ribbon_{col}")
        bm.to_mesh(me)
        bm.free()
        for p in me.polygons:
            p.use_smooth = True
        me.materials.append(mats[col])
        ob = bpy.data.objects.new(f"Ribbon_{col}", me)
        sd = ob.modifiers.new("T", 'SOLIDIFY')
        sd.thickness = 0.0008
        coll("Props").objects.link(ob)
        out.append(ob)
    return out


def trail_marker(mats, loc):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Translation((0, 0, 0.55)) @ Matrix.Diagonal((0.09, 0.09, 1.25, 1)))
    for v in bm.verts:
        if v.co.z > 1.1:
            v.co.x *= 0.85
            v.co.y *= 0.85
    me = bpy.data.meshes.new("TrailMarker_Post")
    bm.to_mesh(me)
    bm.free()
    post = bpy.data.objects.new("TrailMarker_Post", me)
    me.materials.append(mats["wood"])
    coll("Props").objects.link(post)
    bv = post.modifiers.new("B", 'BEVEL')
    bv.width = 0.008
    bv.segments = 2
    # arrow sign
    bm = bmesh.new()
    pts = [(-0.20, -0.06), (0.12, -0.06), (0.12, -0.10), (0.24, 0.0), (0.12, 0.10), (0.12, 0.06), (-0.20, 0.06)]
    top = [bm.verts.new((x, -0.05, 0.95 + z)) for x, z in pts]
    bot = [bm.verts.new((x, -0.072, 0.95 + z)) for x, z in pts]
    bm.faces.new(top)
    bm.faces.new(list(reversed(bot)))
    for i in range(len(pts)):
        bm.faces.new((bot[i], bot[(i + 1) % len(pts)], top[(i + 1) % len(pts)], top[i]))
    me = bpy.data.meshes.new("TrailMarker_Sign")
    bm.to_mesh(me)
    bm.free()
    sign = bpy.data.objects.new("TrailMarker_Sign", me)
    me.materials.append(mats["sign"])
    coll("Props").objects.link(sign)
    # band of colour on the post (difficulty marker: black = expert DH)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Translation((0, 0, 1.08)) @ Matrix.Diagonal((0.094, 0.094, 0.08, 1)))
    me = bpy.data.meshes.new("TrailMarker_Band")
    bm.to_mesh(me)
    bm.free()
    band = bpy.data.objects.new("TrailMarker_Band", me)
    me.materials.append(mats["band"])
    coll("Props").objects.link(band)
    root = bpy.data.objects.new("TrailMarker", None)
    coll("Props").objects.link(root)
    parts = [post, sign, band] + flag_ribbon(mats, z=0.86, half=0.047)
    for o in parts:
        o.parent = root
    root.location = loc
    root.rotation_euler = (math.radians(2.5), math.radians(-1.5), math.radians(-12))
    return root


def place_rock(name, mat, seed, loc, scale, rot_z=0.0, flat=0.6):
    bm = rock_bm(seed, 1.0, flat=flat, detail=4)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    me.materials.append(mat)
    ob = bpy.data.objects.new(name, me)
    coll("Props").objects.link(ob)
    ob.location = loc
    ob.scale = scale
    ob.rotation_euler = (0, 0, rot_z)
    return ob


# ------------------------------------------------------------ sky + sun --
def sky_and_sun():
    scn = bpy.context.scene
    w = bpy.data.worlds.new("Sky")
    w.use_nodes = True
    nt = w.node_tree
    bg = nt.nodes["Background"]
    sky = nt.nodes.new("ShaderNodeTexSky")
    sky.sky_type = 'MULTIPLE_SCATTERING'
    sky.sun_disc = False
    sky.sun_elevation = SUN_ELEV
    sky.sun_rotation = math.atan2(SUN_DIR.x, SUN_DIR.y)
    sky.altitude = 2200.0
    sky.air_density = 1.0
    sky.aerosol_density = 0.7
    nt.links.new(sky.outputs[0], bg.inputs["Color"])
    bg.inputs["Strength"].default_value = 0.22
    scn.world = w
    ld = bpy.data.lights.new("Sun", 'SUN')
    ld.energy = 4.2
    ld.angle = math.radians(0.6)
    ld.color = (1.0, 0.86, 0.70)
    sun = bpy.data.objects.new("Sun", ld)
    sun.rotation_euler = (-SUN_DIR).to_track_quat('-Z', 'Y').to_euler()
    coll("Environment").objects.link(sun)
    # cloud layer
    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=12000.0)
    me = bpy.data.meshes.new("Clouds")
    bm.to_mesh(me)
    bm.free()
    me.materials.append(cloud_material())
    cl = bpy.data.objects.new("Clouds", me)
    cl.location = (0, 5000, 4300)
    coll("Environment").objects.link(cl)
    cl.visible_shadow = False


# ------------------------------------------------------------- cameras ---
def cameras():
    c = coll("Cameras")

    def cam(name, loc, target, lens, fstop=None, focus=None):
        cd = bpy.data.cameras.new(name)
        cd.lens = lens
        cd.clip_end = 20000.0
        cd.clip_start = 0.02
        if fstop:
            cd.dof.use_dof = True
            cd.dof.aperture_fstop = fstop
            cd.dof.focus_distance = focus or (Vector(target) - Vector(loc)).length
        ob = bpy.data.objects.new(name, cd)
        ob.location = loc
        ob.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
        c.objects.link(ob)
        return ob
    return [
        cam("MTN_Hero", (3.05, -2.65, 0.74), (0.75, 0.0, 0.68), 32, fstop=5.6,
            focus=(Vector((0.7, 0.0, 0.55)) - Vector((3.05, -2.65, 0.74))).length),
        cam("MTN_Wide", (-3.6, -6.8, 1.55), (0.9, 0.0, 1.35), 24, fstop=11),
        cam("MTN_Side", (0.65, -3.7, 0.50), (0.65, 0.0, 0.72), 35, fstop=5.6, focus=3.7),
        cam("MTN_Detail", (0.05, -0.95, 0.52), (0.40, 0.0, 0.44), 50, fstop=2.2, focus=0.98),
        cam("MTN_Front", (2.75, -0.95, 1.02), (1.0, 0.0, 0.86), 45, fstop=2.8,
            focus=(Vector((1.0, 0.0, 0.88)) - Vector((2.75, -0.95, 1.02))).length),
    ]


# ---------------------------------------------------------------- build --
def build(M, bike_parts):
    random.seed(7)
    # bike sits slightly into the soil, rotated a touch
    root = bpy.data.objects.new("Bike", None)
    coll("Environment").objects.link(root)
    for o in bike_parts:
        if o.parent is None:
            o.parent = root
    root.location = (0.0, 0.0, -0.005)

    near = build_near_terrain(terrain_material())
    far = build_far_terrain(far_material())
    sky_and_sun()

    # materials for scene assets
    grass_m = foliage_material("M_Grass", (0.04, 0.08, 0.015), (0.11, 0.12, 0.035), translucent=0.4)
    stem_m = foliage_material("M_FlowerStem", (0.04, 0.08, 0.02), (0.06, 0.10, 0.02), translucent=0.3)
    needles = foliage_material("M_PineNeedles", (0.008, 0.024, 0.010), (0.020, 0.042, 0.016),
                               translucent=0.15, haze_scale=9000.0, needles=True)
    bark = simple_material("M_Bark", (0.05, 0.035, 0.025), rough=0.9, bump=0.5, bump_scale=80.0)
    rock_m = simple_material("M_Rock", (0.07, 0.066, 0.062), rough=0.75, bump=0.8, bump_scale=6.0,
                             noise_col=(0.16, 0.15, 0.14))
    lichen = simple_material("M_Rock_Lichen", (0.075, 0.072, 0.065), rough=0.8, bump=0.9, bump_scale=8.0,
                             noise_col=(0.17, 0.16, 0.08))
    petals = [simple_material(f"M_Petal_{k}", c, rough=0.5) for k, c in
              enumerate(((0.85, 0.65, 0.04), (0.82, 0.82, 0.80), (0.35, 0.12, 0.55), (0.75, 0.10, 0.08)))]
    centre = simple_material("M_FlowerCentre", (0.6, 0.35, 0.02), rough=0.6)

    # instance assets
    grass_col = bpy.data.collections.new("GrassSet")
    for s in range(1, 5):
        o = grass_clump(grass_m, seed=s)
        grass_col.objects.link(o)
    flower_col = bpy.data.collections.new("FlowerSet")
    for k, pm in enumerate(petals):
        bm = flower(stem_m, pm, seed=10 + k)
        ob = hidden_asset(f"Asset_Flower_{k}", bm, [stem_m, pm, centre])
        flower_col.objects.link(ob)
    pine_col = bpy.data.collections.new("PineSet")
    for s in range(1, 4):
        pine_col.objects.link(pine(bark, needles, seed=s))
    rock_col = bpy.data.collections.new("RockSet")
    for s in range(1, 5):
        bm = rock_bm(s * 1.37, 1.0, flat=0.55)
        to_y_up(bm)
        rock_col.objects.link(hidden_asset(f"Asset_Rock_{s}", bm, [rock_m if s % 2 else lichen]))
    # asset sources stay out of the render; particles instance them
    lc = bpy.context.view_layer.layer_collection.children.get("Assets")
    if lc:
        lc.exclude = True

    particles(near, "Grass", None, 450000, "grass", 0.85, 0.55, seed=1, collection=grass_col)
    particles(near, "Flowers", None, 2600, "flowers", 1.0, 0.4, seed=2, collection=flower_col)
    particles(near, "Rocks", None, 900, "rocks", 0.06, 0.85, seed=3, collection=rock_col)
    particles(near, "Forest", None, 9000, "forest", 13.0, 0.45, seed=4, collection=pine_col)
    particles(far, "ForestFar", None, 120000, "forest", 20.0, 0.4, seed=5, collection=pine_col)

    # hero props
    def gz(x, y):
        return height(x, y)[0]
    b1 = place_rock("Boulder_Helmet", lichen, 4.2, (2.25, 0.80, gz(2.25, 0.80) - 0.12), (0.62, 0.48, 0.55), 0.6)
    place_rock("Boulder_Back", rock_m, 9.1, (-2.6, 1.9, gz(-2.6, 1.9) - 0.25), (1.3, 0.9, 0.95), 1.2)
    place_rock("Boulder_Small", rock_m, 2.7, (2.1, 1.25, gz(2.1, 1.25) - 0.05), (0.25, 0.22, 0.2), 0.3)
    place_rock("Rock_Trailside", lichen, 5.5, (-1.2, -1.15, gz(-1.2, -1.15) - 0.03), (0.18, 0.16, 0.12), 2.0)
    # helmet on top of the boulder
    top_z = b1.location.z + 0.55 * 0.6 * 1.05
    M["helmet"] = matlib.pbr("M_Helmet_Gloss", (0.80, 0.79, 0.76), rough=0.18, coat=1.0, coat_rough=0.02,
                             scratches=0.25, scratch_color=(0.35, 0.35, 0.35), dirt=0.4, dirt_mode='all',
                             bump=(150.0, 0.02))
    M["liner"] = matlib.pbr("M_Helmet_Liner", (0.02, 0.02, 0.022), rough=0.9, bump=(2000.0, 0.4), sheen=0.6)
    # sit the helmet on the boulder: ray-cast down onto its surface
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    hit, hp, *_ = bpy.context.scene.ray_cast(dg, Vector((2.18, 0.75, 10.0)), Vector((0, 0, -1)))
    hz = hp.z if hit else top_z
    helmet(M, (2.18, 0.75, hz + 0.128), math.radians(-25))
    # trail marker + cairn
    wood = simple_material("M_Wood_Weathered", (0.20, 0.15, 0.10), rough=0.85, bump=0.6, bump_scale=40.0,
                           noise_col=(0.32, 0.27, 0.20))
    sign = matlib.pbr("M_Sign_Paint", (0.75, 0.40, 0.05), rough=0.5, scratches=0.4,
                      scratch_color=(0.25, 0.18, 0.12), dirt=0.3, dirt_mode='all')
    band = matlib.pbr("M_Marker_Black", (0.02, 0.02, 0.02), rough=0.5, dirt=0.3, dirt_mode='all')
    trail_marker({"wood": wood, "sign": sign, "band": band, "blue": M["blue"], "yellow": M["yellow"]}, (-1.75, -1.25, gz(-1.75, -1.25) - 0.15))
    z = gz(-3.4, 2.6)
    for k, (sc, dz) in enumerate(((0.32, 0.0), (0.26, 0.17), (0.20, 0.31), (0.15, 0.42), (0.10, 0.51))):
        place_rock(f"Cairn_{k}", rock_m if k % 2 else lichen, 20 + k * 1.7,
                   (-3.4 + 0.02 * k, 2.6 - 0.015 * k, z + dz), (sc, sc * 0.9, sc * 0.5), k * 0.9, flat=0.55)
    return cameras()


def render_settings(samples, pct):
    s = bpy.context.scene
    s.render.engine = 'CYCLES'
    s.cycles.device = 'CPU'
    s.cycles.samples = samples
    s.cycles.use_adaptive_sampling = True
    s.cycles.adaptive_threshold = 0.02
    s.cycles.use_denoising = True
    s.cycles.max_bounces = 6
    s.cycles.diffuse_bounces = 3
    s.cycles.glossy_bounces = 3
    s.cycles.transparent_max_bounces = 12
    s.cycles.sample_clamp_indirect = 6.0
    s.cycles.blur_glossy = 1.0
    s.render.resolution_x, s.render.resolution_y = 1920, 1080
    s.render.resolution_percentage = pct
    s.render.film_transparent = False
    s.view_settings.view_transform = 'AgX'
    try:
        s.view_settings.look = 'AgX - Medium High Contrast'
    except TypeError:
        pass
    s.view_settings.exposure = 0.0
