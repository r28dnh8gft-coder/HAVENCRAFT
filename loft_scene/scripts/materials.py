"""Procedural PBR material library (node based, no external textures).

Every material is a pure node graph: noise / voronoi / wave textures driving a
Principled BSDF. Later these graphs are baked to image textures (bake.py).
Each material stores a custom property "bake" describing which maps to bake.
"""
import bpy
import math

TAU = 2 * math.pi


class NB:
    """Tiny node-graph builder."""

    def __init__(self, name):
        mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
        mat.use_nodes = True
        self.mat = mat
        self.nt = mat.node_tree
        self.nt.nodes.clear()
        self.out = self.nt.nodes.new('ShaderNodeOutputMaterial')
        self.x = 0

    def n(self, t, inputs=None, **attrs):
        node = self.nt.nodes.new(t)
        for k, v in attrs.items():
            setattr(node, k, v)
        for k, v in (inputs or {}).items():
            sock = node.inputs[k]
            self.set(sock, v)
        return node

    def set(self, sock, v):
        if isinstance(v, bpy.types.NodeSocket):
            self.nt.links.new(v, sock)
        elif isinstance(v, bpy.types.Node):
            self.nt.links.new(v.outputs[0], sock)
        else:
            if isinstance(v, (tuple, list)) and len(v) == 3 and sock.type == 'RGBA':
                v = (*v, 1.0)
            sock.default_value = v

    def link(self, a, b):
        self.nt.links.new(a, b)

    # ---- helpers returning sockets
    def coord(self, kind='Object'):
        if kind == 'UV':
            # explicit layer so baking into a second UV set never changes the pattern
            if not hasattr(self, '_uv'):
                self._uv = self.n('ShaderNodeUVMap', uv_map='UVMap')
            return self._uv.outputs['UV']
        if not hasattr(self, '_tc'):
            self._tc = self.n('ShaderNodeTexCoord')
        return self._tc.outputs[kind]

    def mapping(self, vec, scale=(1, 1, 1), loc=(0, 0, 0), rot=(0, 0, 0)):
        return self.n('ShaderNodeMapping', {'Vector': vec, 'Scale': scale,
                                            'Location': loc, 'Rotation': rot}).outputs[0]

    def math(self, op, a, b=0.0, clamp=False):
        node = self.n('ShaderNodeMath', operation=op, use_clamp=clamp)
        self.set(node.inputs[0], a)
        self.set(node.inputs[1], b)
        return node.outputs[0]

    def vmath(self, op, a, b=(0, 0, 0), out='Vector'):
        node = self.n('ShaderNodeVectorMath', operation=op)
        self.set(node.inputs[0], a)
        self.set(node.inputs[1], b)
        return node.outputs[out]

    def sep(self, vec):
        s = self.n('ShaderNodeSeparateXYZ', {'Vector': vec})
        return s.outputs['X'], s.outputs['Y'], s.outputs['Z']

    def comb(self, x, y, z):
        return self.n('ShaderNodeCombineXYZ', {'X': x, 'Y': y, 'Z': z}).outputs[0]

    def noise(self, vec, scale=5.0, detail=4.0, rough=0.5, dist=0.0, w=None, out='Fac', lac=2.0):
        node = self.n('ShaderNodeTexNoise', {'Vector': vec, 'Scale': scale, 'Detail': detail,
                                             'Roughness': rough, 'Distortion': dist, 'Lacunarity': lac})
        if w is not None:
            node.noise_dimensions = '4D'
            self.set(node.inputs['W'], w)
        return node.outputs[out]

    def voronoi(self, vec, scale=5.0, feature='F1', out='Distance', w=None, rand=1.0, smooth=0.5):
        node = self.n('ShaderNodeTexVoronoi', {'Vector': vec, 'Scale': scale, 'Randomness': rand},
                      feature=feature)
        if feature == 'SMOOTH_F1':
            node.inputs['Smoothness'].default_value = smooth
        if w is not None:
            node.voronoi_dimensions = '4D'
            self.set(node.inputs['W'], w)
        return node.outputs[out]

    def wave(self, vec, scale=1.0, dist=0.0, detail=2.0, kind='BANDS', direction='X', profile='SIN',
             dscale=1.0, droughness=0.5, out='Fac'):
        node = self.n('ShaderNodeTexWave', {'Vector': vec, 'Scale': scale, 'Distortion': dist,
                                            'Detail': detail, 'Detail Scale': dscale,
                                            'Detail Roughness': droughness},
                      wave_type=kind, wave_profile=profile)
        if kind == 'BANDS':
            node.bands_direction = direction
        else:
            node.rings_direction = direction
        return node.outputs[out]

    def white(self, vec, out='Value', dims='3D'):
        return self.n('ShaderNodeTexWhiteNoise', {'Vector': vec}, noise_dimensions=dims).outputs[out]

    def ramp(self, fac, stops, interp='LINEAR'):
        node = self.n('ShaderNodeValToRGB', {'Fac': fac})
        cr = node.color_ramp
        cr.interpolation = interp
        while len(cr.elements) > 1:
            cr.elements.remove(cr.elements[-1])
        for i, (pos, col) in enumerate(stops):
            if isinstance(col, (int, float)):
                col = (col, col, col)
            if len(col) == 3:
                col = (*col, 1.0)
            e = cr.elements[0] if i == 0 else cr.elements.new(pos)
            e.position = pos
            e.color = col
        return node.outputs['Color']

    def maprange(self, v, a, b, c=0.0, d=1.0, clamp=True, interp='LINEAR'):
        node = self.n('ShaderNodeMapRange', clamp=clamp, interpolation_type=interp)
        self.set(node.inputs[0], v)
        node.inputs[1].default_value = a
        node.inputs[2].default_value = b
        node.inputs[3].default_value = c
        node.inputs[4].default_value = d
        return node.outputs[0]

    def mix(self, fac, a, b, blend='MIX', clamp=True):
        node = self.n('ShaderNodeMix', data_type='RGBA', blend_type=blend, clamp_result=clamp)
        socks = [s for s in node.inputs if s.type == 'RGBA']
        self.set(node.inputs[0], fac)
        self.set(socks[0], a)
        self.set(socks[1], b)
        return [s for s in node.outputs if s.type == 'RGBA'][0]

    def mixf(self, fac, a, b):
        node = self.n('ShaderNodeMix', data_type='FLOAT')
        self.set(node.inputs[0], fac)
        fl = [s for s in node.inputs if s.type == 'VALUE' and s.name in ('A', 'B')]
        self.set(fl[0], a)
        self.set(fl[1], b)
        return node.outputs[0]

    def bump(self, height, strength=0.3, distance=0.002, normal=None):
        node = self.n('ShaderNodeBump', {'Strength': strength, 'Distance': distance, 'Height': height})
        if normal is not None:
            self.set(node.inputs['Normal'], normal)
        return node.outputs['Normal']

    def principled(self, color=(0.8, 0.8, 0.8), rough=0.5, metal=0.0, normal=None, **kw):
        p = self.n('ShaderNodeBsdfPrincipled')
        self.set(p.inputs['Base Color'], color)
        self.set(p.inputs['Roughness'], rough)
        self.set(p.inputs['Metallic'], metal)
        if normal is not None:
            self.set(p.inputs['Normal'], normal)
        names = {'sheen': 'Sheen Weight', 'sheen_rough': 'Sheen Roughness', 'sheen_tint': 'Sheen Tint',
                 'coat': 'Coat Weight', 'coat_rough': 'Coat Roughness', 'ior': 'IOR',
                 'transmission': 'Transmission Weight', 'alpha': 'Alpha',
                 'sss': 'Subsurface Weight', 'sss_radius': 'Subsurface Radius',
                 'emission': 'Emission Color', 'emission_strength': 'Emission Strength',
                 'spec': 'Specular IOR Level', 'aniso': 'Anisotropic'}
        for k, v in kw.items():
            self.set(p.inputs[names[k]], v)
        return p

    def finish(self, shader, maps=('color', 'rough', 'normal'), metal_const=0.0):
        self.link(shader.outputs[0], self.out.inputs['Surface'])
        self.mat['bake_maps'] = ",".join(maps)
        self.mat['metal_const'] = metal_const
        return self.mat

    # torus mapping of a 0..1 UV square -> seamless 4D noise domain
    def torus(self, uv, tile_m):
        R = tile_m / TAU
        u, v, _ = self.sep(uv)
        au = self.math('MULTIPLY', u, TAU)
        av = self.math('MULTIPLY', v, TAU)
        x = self.math('MULTIPLY', self.math('COSINE', au), R)
        y = self.math('MULTIPLY', self.math('SINE', au), R)
        z = self.math('MULTIPLY', self.math('COSINE', av), R)
        w = self.math('MULTIPLY', self.math('SINE', av), R)
        return self.comb(x, y, z), w


# ===================================================================== WOOD
def _wood(nb, p, light, dark, ring_freq=180.0, pore=True, figure=0.6, seed=0.0):
    """Wood with grain running along local X. p = position vector in meters."""
    p = nb.mapping(p, loc=(seed * 3.1, 0.37 + seed, 0.11 - seed))
    # gentle warp so growth rings are not perfect cylinders
    warp = nb.noise(nb.mapping(p, scale=(0.6, 3.0, 3.0)), scale=1.5, detail=3, out='Color')
    pw = nb.vmath('ADD', p, nb.vmath('MULTIPLY', nb.vmath('SUBTRACT', warp, (0.5, 0.5, 0.5)),
                                     (0.02, 0.012 * figure, 0.012 * figure)))
    rings = nb.wave(pw, scale=ring_freq / 10.0, dist=2.0 + 4 * figure, detail=3, kind='RINGS',
                    direction='X', profile='SAW', dscale=1.5)
    rings_s = nb.maprange(rings, 0.15, 1.0, 0.0, 1.0, interp='SMOOTHSTEP')
    # broad board-level tone variation (stretched along grain)
    broad = nb.noise(nb.mapping(p, scale=(0.15, 1.2, 1.2)), scale=2.5, detail=3, rough=0.55)
    streak = nb.noise(nb.mapping(p, scale=(0.04, 3.0, 3.0)), scale=8.0, detail=6, rough=0.6)
    tone = nb.math('ADD', nb.math('MULTIPLY', rings_s, 0.5),
                   nb.math('ADD', nb.math('MULTIPLY', broad, 0.5), nb.math('MULTIPLY', streak, 0.3)))
    tone = nb.maprange(tone, 0.18, 1.1)
    col = nb.ramp(tone, [(0.0, light), (0.55, tuple(0.5 * (a + b) for a, b in zip(light, dark))), (1.0, dark)])
    h = nb.math('MULTIPLY', rings_s, 0.4)
    if pore:
        pores = nb.noise(nb.mapping(p, scale=(0.012, 1.0, 1.0)), scale=900.0, detail=1, rough=0.4)
        pores = nb.maprange(pores, 0.62, 0.78, 0.0, 1.0)
        col = nb.mix(nb.math('MULTIPLY', pores, 0.35), col, tuple(c * 0.55 for c in dark), 'MULTIPLY')
        h = nb.math('SUBTRACT', h, nb.math('MULTIPLY', pores, 0.6))
    rough = nb.maprange(nb.math('ADD', nb.math('MULTIPLY', streak, 0.5), nb.math('MULTIPLY', rings_s, 0.3)),
                        0.0, 1.0, 0.38, 0.62)
    return col, rough, h


def wood_mat(name, kind='oak', axis='X', coord='Object', seed=0.0, tile_m=2.4):
    nb = NB(name)
    if coord == 'UVTILE':
        # floor plank atlas: UV 0..1 covers tile_m x tile_m meters, grain along U
        uv = nb.coord('UV')
        p = nb.vmath('MULTIPLY', uv, (tile_m, tile_m, 0.0))
        p = nb.vmath('ADD', p, (0, 0, 0.13))
    else:
        p = nb.coord('Object')
        rot = {'X': (0, 0, 0), 'Y': (0, 0, math.pi / 2), 'Z': (0, math.pi / 2, 0)}[axis]
        p = nb.mapping(p, rot=rot)
    if kind == 'oak':
        light, dark = (0.42, 0.25, 0.12), (0.20, 0.11, 0.05)
        col, rough, h = _wood(nb, p, light, dark, ring_freq=150, figure=0.7, seed=seed)
    elif kind == 'walnut':
        light, dark = (0.26, 0.14, 0.075), (0.085, 0.045, 0.024)
        col, rough, h = _wood(nb, p, light, dark, ring_freq=120, figure=0.9, seed=seed)
    else:  # light ash for shelves
        light, dark = (0.66, 0.52, 0.36), (0.42, 0.30, 0.18)
        col, rough, h = _wood(nb, p, light, dark, ring_freq=170, figure=0.5, seed=seed)
    nrm = nb.bump(h, strength=0.18, distance=0.0012)
    sh = nb.principled(col, rough, 0.0, nrm, coat=0.15, coat_rough=0.25)
    return nb.finish(sh)


# ================================================================= CONCRETE
def concrete_mat(name='M_Concrete', tile_m=2.0, base=0.42, formwork=True):
    """Seamless (torus-mapped) architectural concrete. UV 0..1 = tile_m meters."""
    nb = NB(name)
    uv = nb.coord('UV')
    P, W = nb.torus(uv, tile_m)
    big = nb.noise(P, scale=0.9, detail=4, rough=0.6, w=W)
    mid = nb.noise(P, scale=6.0, detail=6, rough=0.65, w=W)
    fine = nb.noise(P, scale=90.0, detail=3, rough=0.7, w=W)
    stain = nb.noise(P, scale=2.2, detail=8, rough=0.7, dist=0.6, w=W)
    stain = nb.maprange(stain, 0.55, 0.75)
    pits = nb.voronoi(P, scale=55.0, w=W)
    pits = nb.maprange(pits, 0.0, 0.07, 1.0, 0.0)
    v = nb.math('ADD', nb.math('MULTIPLY', big, 0.5), nb.math('MULTIPLY', mid, 0.35))
    v = nb.math('ADD', v, nb.math('MULTIPLY', fine, 0.15))
    col = nb.ramp(v, [(0.25, (base * 0.72, base * 0.71, base * 0.69)),
                      (0.5, (base, base * 0.985, base * 0.95)),
                      (0.75, (base * 1.22, base * 1.2, base * 1.16))])
    col = nb.mix(nb.math('MULTIPLY', stain, 0.25), col, (base * 0.6, base * 0.58, base * 0.55))
    col = nb.mix(nb.math('MULTIPLY', pits, 0.6), col, (0.08, 0.08, 0.08))
    h = nb.math('SUBTRACT', nb.math('MULTIPLY', fine, 0.3), nb.math('MULTIPLY', pits, 0.8))
    if formwork:
        u, vv, _ = nb.sep(uv)
        # panels 1.0 x 0.5 tile units (2.0 m x 1.0 m when tile=2m); tie holes in each panel
        fu = nb.math('FRACT', nb.math('MULTIPLY', u, 2.0))
        fv = nb.math('FRACT', nb.math('MULTIPLY', vv, 2.0))
        du = nb.math('ABSOLUTE', nb.math('SUBTRACT', fu, 0.5))
        dv = nb.math('ABSOLUTE', nb.math('SUBTRACT', fv, 0.5))
        seam = nb.math('MAXIMUM', nb.maprange(du, 0.4985, 0.5, 0, 1), nb.maprange(dv, 0.4985, 0.5, 0, 1))
        # tie holes at panel quarter points
        hu = nb.math('FRACT', nb.math('MULTIPLY', u, 4.0))
        hv = nb.math('FRACT', nb.math('MULTIPLY', vv, 4.0))
        hd = nb.vmath('LENGTH', nb.vmath('SUBTRACT', nb.comb(nb.math('MULTIPLY', hu, tile_m / 4),
                                                              nb.math('MULTIPLY', hv, tile_m / 4), 0.0),
                                         (tile_m / 8, tile_m / 8, 0)), out='Value')
        hole = nb.maprange(hd, 0.008, 0.011, 0.8, 0.0)
        ring = nb.maprange(hd, 0.011, 0.028, 0.25, 0.0)
        # per-panel tone (tiles with the texture)
        pid = nb.comb(nb.math('FLOOR', nb.math('MULTIPLY', u, 2.0)),
                      nb.math('FLOOR', nb.math('MULTIPLY', vv, 2.0)), 0.0)
        ptone = nb.white(pid)
        col = nb.mix(nb.math('MULTIPLY', ptone, 0.12), col, (base * 1.25, base * 1.23, base * 1.2))
        col = nb.mix(nb.math('MULTIPLY', seam, 0.5), col, (base * 0.55, base * 0.54, base * 0.52))
        col = nb.mix(nb.math('ADD', hole, ring), col, (0.11, 0.11, 0.105))
        h = nb.math('SUBTRACT', h, nb.math('ADD', nb.math('MULTIPLY', seam, 0.6), hole))
    rough = nb.maprange(nb.math('ADD', mid, nb.math('MULTIPLY', stain, -0.3)), 0.2, 0.9, 0.78, 0.92)
    nrm = nb.bump(h, strength=0.25, distance=0.002)
    sh = nb.principled(col, rough, 0.0, nrm)
    return nb.finish(sh)


# =================================================================== FABRIC
def fabric_mat(name, color, kind='linen', sheen=0.6, scale=1.0):
    nb = NB(name)
    p = nb.mapping(nb.coord('Object'), scale=(scale, scale, scale))
    c = color
    dk = tuple(x * 0.62 for x in c)
    lt = tuple(min(1, x * 1.25) for x in c)
    if kind == 'boucle':
        loops = nb.voronoi(p, scale=260.0, feature='SMOOTH_F1', smooth=0.8)
        loops2 = nb.noise(p, scale=380.0, detail=2)
        h = nb.math('ADD', nb.math('MULTIPLY', nb.math('SUBTRACT', 1.0, loops), 0.7),
                    nb.math('MULTIPLY', loops2, 0.4))
        mott = nb.noise(p, scale=30.0, detail=4)
        col = nb.ramp(nb.math('ADD', nb.math('MULTIPLY', h, 0.6), nb.math('MULTIPLY', mott, 0.4)),
                      [(0.2, dk), (0.6, c), (0.95, lt)])
        rough = 0.95
        strength, dist = 0.6, 0.002
    elif kind == 'velvet':
        mott = nb.noise(p, scale=12.0, detail=5, dist=0.3)
        col = nb.ramp(mott, [(0.3, dk), (0.7, c)])
        h = nb.noise(p, scale=500.0, detail=1)
        rough = 0.7
        strength, dist = 0.08, 0.001
        sheen = 1.0
    elif kind == 'knit':
        # chunky knit (blanket): rows of V loops
        px, py, pz = nb.sep(p)
        rows = nb.wave(p, scale=10.0, kind='BANDS', direction='Z', profile='SIN', detail=0)
        cols = nb.wave(nb.mapping(p, rot=(0, 0, 0.0)), scale=14.0, kind='BANDS', direction='X',
                       profile='TRI', detail=0, dist=0)
        h = nb.math('MULTIPLY', rows, cols)
        fuzz = nb.noise(p, scale=300.0, detail=2)
        col = nb.ramp(nb.math('ADD', nb.math('MULTIPLY', h, 0.7), nb.math('MULTIPLY', fuzz, 0.3)),
                      [(0.1, dk), (0.7, c), (1.0, lt)])
        rough = 0.92
        strength, dist = 0.7, 0.004
    else:  # linen / woven upholstery with slubs
        weft = nb.noise(nb.mapping(p, scale=(1.0, 1.0, 40.0)), scale=55.0, detail=3)
        warp = nb.noise(nb.mapping(p, scale=(40.0, 40.0, 1.0)), scale=55.0, detail=3)
        slub = nb.noise(nb.mapping(p, scale=(0.08, 0.08, 1.0)), scale=120.0, detail=2)
        slub = nb.maprange(slub, 0.62, 0.8)
        fine = nb.noise(p, scale=420.0, detail=1)
        h = nb.math('ADD', nb.math('MULTIPLY', nb.math('ADD', weft, warp), 0.35), nb.math('MULTIPLY', fine, 0.3))
        mott = nb.noise(p, scale=6.0, detail=3)
        tone = nb.math('ADD', nb.math('MULTIPLY', h, 0.55), nb.math('MULTIPLY', mott, 0.3))
        tone = nb.math('ADD', tone, nb.math('MULTIPLY', slub, 0.25))
        col = nb.ramp(tone, [(0.25, dk), (0.6, c), (0.95, lt)])
        rough = 0.9
        strength, dist = 0.35, 0.0015
    nrm = nb.bump(h, strength=strength, distance=dist)
    sh = nb.principled(col, rough, 0.0, nrm, sheen=sheen, sheen_rough=0.45, sheen_tint=(1, 1, 1))
    return nb.finish(sh)


def rug_mat(name, base, accent, pattern='stripes', half=(1.45, 1.05)):
    nb = NB(name)
    p = nb.coord('Object')
    px, py, pz = nb.sep(p)
    tuft = nb.voronoi(p, scale=320.0, feature='SMOOTH_F1', smooth=1.0)
    fuzz = nb.noise(p, scale=150.0, detail=4)
    if pattern == 'stripes':
        # bordered rug: two woven border bands following the rounded outline
        hx, hy = half
        dx = nb.math('SUBTRACT', hx, nb.math('ABSOLUTE', px))
        dy = nb.math('SUBTRACT', hy, nb.math('ABSOLUTE', py))
        d = nb.math('MINIMUM', dx, dy)
        wob = nb.math('MULTIPLY', nb.noise(p, scale=30.0, detail=2), 0.006)
        d = nb.math('ADD', d, wob)
        b1 = nb.math('MULTIPLY', nb.maprange(d, 0.095, 0.1), nb.maprange(d, 0.165, 0.16))
        b2 = nb.math('MULTIPLY', nb.maprange(d, 0.195, 0.2), nb.maprange(d, 0.215, 0.21))
        m = nb.math('MAXIMUM', b1, b2)
    else:  # abstract organic shapes
        blobs = nb.noise(nb.mapping(p, scale=(1.0, 1.3, 1.0)), scale=1.1, detail=2, dist=0.4)
        m = nb.maprange(blobs, 0.5, 0.515)
        veins = nb.noise(p, scale=3.0, detail=3)
        m = nb.math('MAXIMUM', m, nb.math('MULTIPLY', nb.maprange(nb.math('ABSOLUTE', nb.math('SUBTRACT', veins, 0.5)),
                                                                   0.0, 0.012, 1.0, 0.0), 0.8))
    abr = nb.noise(p, scale=40.0, detail=3)
    col = nb.mix(m, base, accent)
    col = nb.mix(nb.math('MULTIPLY', abr, 0.25), col, tuple(x * 0.8 for x in base), 'MULTIPLY')
    col = nb.mix(nb.math('MULTIPLY', fuzz, 0.3), col, (1, 1, 1), 'OVERLAY')
    h = nb.math('ADD', nb.math('SUBTRACT', 1.0, tuft), nb.math('MULTIPLY', fuzz, 0.4))
    nrm = nb.bump(h, strength=0.55, distance=0.003)
    sh = nb.principled(col, 0.95, 0.0, nrm, sheen=0.8, sheen_rough=0.5)
    return nb.finish(sh)


# =================================================================== MARBLE
def marble_mat(name='M_Marble', base=(0.80, 0.79, 0.76), vein=(0.16, 0.16, 0.17)):
    nb = NB(name)
    p = nb.coord('Object')
    p = nb.mapping(p, loc=(1.3, 4.1, 0.7))
    warp = nb.noise(p, scale=1.4, detail=6, rough=0.6, out='Color')
    pw = nb.vmath('ADD', p, nb.vmath('MULTIPLY', warp, (0.5, 0.5, 0.5)))
    v1 = nb.wave(pw, scale=1.8, dist=9.0, detail=8, dscale=1.0, droughness=0.65,
                 kind='BANDS', direction='DIAGONAL', profile='SIN')
    v1 = nb.maprange(nb.math('ABSOLUTE', nb.math('SUBTRACT', v1, 0.5)), 0.0, 0.06, 1.0, 0.0)
    v2 = nb.noise(pw, scale=3.5, detail=10, rough=0.7, dist=1.5)
    v2 = nb.maprange(nb.math('ABSOLUTE', nb.math('SUBTRACT', v2, 0.5)), 0.0, 0.03, 0.7, 0.0)
    cloud = nb.noise(p, scale=2.0, detail=5)
    col = nb.mix(nb.math('MULTIPLY', cloud, 0.25), base, tuple(x * 0.9 for x in base))
    col = nb.mix(v2, col, tuple(0.5 * (a + b) for a, b in zip(base, vein)))
    col = nb.mix(v1, col, vein)
    rough = nb.maprange(cloud, 0.3, 0.7, 0.10, 0.18)
    nrm = nb.bump(nb.math('MULTIPLY', v1, -1.0), strength=0.03, distance=0.0005)
    sh = nb.principled(col, rough, 0.0, nrm, coat=0.3, coat_rough=0.05)
    return nb.finish(sh)


# ==================================================================== METAL
def metal_mat(name, color=(0.02, 0.02, 0.022), metallic=1.0, rough=0.35, brushed=True, axis='Z'):
    nb = NB(name)
    p = nb.coord('Object')
    sc = {'X': (1.0, 300.0, 300.0), 'Y': (300.0, 1.0, 300.0), 'Z': (300.0, 300.0, 1.0)}[axis]
    streak = nb.noise(nb.mapping(p, scale=sc), scale=6.0, detail=8, rough=0.6) if brushed else \
        nb.noise(p, scale=200.0, detail=2)
    smudge = nb.noise(p, scale=4.0, detail=4)
    r = nb.maprange(nb.math('ADD', nb.math('MULTIPLY', streak, 0.7), nb.math('MULTIPLY', smudge, 0.3)),
                    0.2, 0.8, rough * 0.7, rough * 1.35)
    col = nb.mix(nb.math('MULTIPLY', streak, 0.2), color, tuple(min(1, x * 1.3) for x in color))
    nrm = nb.bump(streak, strength=0.05, distance=0.0003)
    sh = nb.principled(col, r, metallic, nrm, aniso=0.4 if brushed else 0.0)
    return nb.finish(sh, maps=('color', 'rough', 'normal', 'metal'), metal_const=metallic)


def powder_mat(name, color=(0.018, 0.018, 0.02), rough=0.45):
    """Powder coated steel / matte lacquer (dielectric with fine orange-peel)."""
    nb = NB(name)
    p = nb.coord('Object')
    peel = nb.noise(p, scale=900.0, detail=2)
    var = nb.noise(p, scale=3.0, detail=3)
    col = nb.mix(nb.math('MULTIPLY', var, 0.15), color, tuple(min(1, x * 1.6) for x in color))
    r = nb.maprange(var, 0.3, 0.7, rough * 0.85, rough * 1.15)
    nrm = nb.bump(peel, strength=0.04, distance=0.0004)
    sh = nb.principled(col, r, 0.0, nrm)
    return nb.finish(sh)


def lacquer_mat(name, color, rough=0.35):
    return powder_mat(name, color, rough)


# ============================================================ GLASS / MISC
def glass_mat(name='M_Glass', tint=(0.92, 0.96, 0.95), rough=0.0, arch=True):
    """Architectural glass. For renders shadow rays pass straight through so
    sunlight enters the room; export.py swaps it for a plain Principled glass."""
    nb = NB(name)
    g = nb.principled(tint, rough, 0.0, None, transmission=1.0, ior=1.5)
    if arch:
        lp = nb.n('ShaderNodeLightPath')
        tr = nb.n('ShaderNodeBsdfTransparent', {'Color': tint})
        mx = nb.n('ShaderNodeMixShader')
        nb.link(lp.outputs['Is Shadow Ray'], mx.inputs[0])
        nb.link(g.outputs[0], mx.inputs[1])
        nb.link(tr.outputs[0], mx.inputs[2])
        nb.link(mx.outputs[0], nb.out.inputs['Surface'])
        nb.mat['bake_maps'] = 'none'
    else:
        nb.finish(g, maps=('none',))
    nb.mat['is_glass'] = 1
    nb.mat.blend_method = 'BLEND' if hasattr(nb.mat, 'blend_method') else None
    return nb.mat


def emission_mat(name, color=(1.0, 0.75, 0.45), strength=8.0):
    nb = NB(name)
    sh = nb.principled(color, 0.4, 0.0, None, emission=color, emission_strength=strength)
    nb.mat['is_emissive'] = 1
    return nb.finish(sh, maps=('color',))


def ceramic_mat(name, color, rough=0.25, speck=True):
    nb = NB(name)
    p = nb.coord('Object')
    sp = nb.voronoi(p, scale=160.0)
    sp = nb.maprange(sp, 0.0, 0.06, 1.0, 0.0)
    var = nb.noise(p, scale=8.0, detail=4)
    col = nb.mix(nb.math('MULTIPLY', var, 0.15), color, tuple(x * 0.8 for x in color))
    if speck:
        col = nb.mix(nb.math('MULTIPLY', sp, 0.7), col, (0.12, 0.1, 0.09))
    r = nb.maprange(var, 0.3, 0.7, rough * 0.8, rough * 1.3)
    nrm = nb.bump(nb.noise(p, scale=60.0, detail=3), strength=0.05, distance=0.001)
    sh = nb.principled(col, r, 0.0, nrm)
    return nb.finish(sh)


def plain_mat(name, color, rough=0.5, metal=0.0, noise_amt=0.08):
    nb = NB(name)
    p = nb.coord('Object')
    var = nb.noise(p, scale=12.0, detail=4)
    col = nb.mix(nb.math('MULTIPLY', var, noise_amt), color, tuple(x * 0.7 for x in color))
    sh = nb.principled(col, rough, metal, None)
    return nb.finish(sh, maps=('color', 'rough'))


def leaf_mat(name='M_Leaf', color=(0.025, 0.09, 0.02)):
    nb = NB(name)
    uv = nb.coord('UV')
    u, v, _ = nb.sep(uv)
    # midrib + side veins in UV space of each leaf card (u across 0..1, v along 0..1)
    mid = nb.maprange(nb.math('ABSOLUTE', nb.math('SUBTRACT', u, 0.5)), 0.0, 0.025, 1.0, 0.0)
    side = nb.math('FRACT', nb.math('ADD', nb.math('MULTIPLY', v, 9.0),
                                    nb.math('MULTIPLY', nb.math('ABSOLUTE', nb.math('SUBTRACT', u, 0.5)), 5.0)))
    side = nb.maprange(nb.math('ABSOLUTE', nb.math('SUBTRACT', side, 0.5)), 0.44, 0.5, 0.0, 0.6)
    var = nb.noise(nb.coord('Object'), scale=6.0, detail=3)
    base = nb.mix(nb.math('MULTIPLY', var, 0.35), color, tuple(min(1, x * 1.35) for x in color))
    col = nb.mix(nb.math('MULTIPLY', nb.math('MAXIMUM', mid, side), 0.6), base, (0.12, 0.22, 0.06))
    nrm = nb.bump(nb.math('MAXIMUM', mid, side), strength=0.2, distance=0.001)
    sh = nb.principled(col, 0.42, 0.0, nrm, sss=0.15, coat=0.2, coat_rough=0.3)
    return nb.finish(sh)


def soil_mat(name='M_Soil'):
    nb = NB(name)
    p = nb.coord('Object')
    g = nb.voronoi(p, scale=180.0, feature='F1')
    n = nb.noise(p, scale=40.0, detail=6)
    col = nb.ramp(nb.math('ADD', g, nb.math('MULTIPLY', n, 0.5)), [(0.0, (0.02, 0.014, 0.01)),
                                                                   (1.0, (0.09, 0.065, 0.045))])
    nrm = nb.bump(nb.math('ADD', g, n), strength=0.6, distance=0.003)
    sh = nb.principled(col, 0.95, 0.0, nrm)
    return nb.finish(sh)


def paper_mat(name, color):
    nb = NB(name)
    p = nb.coord('Object')
    n = nb.noise(p, scale=200.0, detail=3)
    col = nb.mix(nb.math('MULTIPLY', n, 0.1), color, tuple(x * 0.85 for x in color))
    nrm = nb.bump(n, strength=0.05, distance=0.0005)
    sh = nb.principled(col, 0.75, 0.0, nrm)
    return nb.finish(sh)


def art_mat(name, palette, seed=0.0, style='blocks'):
    """Abstract painting on canvas, in UV space of the canvas face."""
    nb = NB(name)
    uv = nb.coord('UV')
    p = nb.mapping(uv, loc=(seed, seed * 0.7, 0))
    canvas = nb.noise(nb.coord('Object'), scale=900.0, detail=2)
    warp = nb.noise(p, scale=3.0, detail=3, out='Color')
    pw = nb.vmath('ADD', p, nb.vmath('MULTIPLY', nb.vmath('SUBTRACT', warp, (0.5, 0.5, 0.5)), (0.12, 0.12, 0)))
    if style == 'blocks':
        cells = nb.voronoi(nb.mapping(pw, scale=(1.0, 1.4, 1.0)), scale=2.6, out='Color', rand=0.9)
        cx, cy, cz = nb.sep(cells)
        col = nb.ramp(cx, [(0.0, palette[0]), (0.25, palette[0]), (0.26, palette[1]), (0.5, palette[1]),
                           (0.51, palette[2]), (0.75, palette[2]), (0.76, palette[3]), (1.0, palette[3])],
                      interp='CONSTANT')
    else:  # soft horizon / arches
        u, v, _ = nb.sep(pw)
        arcs = nb.math('FRACT', nb.math('MULTIPLY', nb.vmath('LENGTH', nb.vmath('SUBTRACT', pw, (0.5, -0.1, 0)),
                                                               out='Value'), 3.2))
        col = nb.ramp(arcs, [(0.0, palette[0]), (0.33, palette[1]), (0.34, palette[2]), (0.66, palette[2]),
                             (0.67, palette[3]), (1.0, palette[0])], interp='CONSTANT')
    brush = nb.noise(nb.mapping(p, scale=(1.0, 8.0, 1.0)), scale=40.0, detail=4)
    col = nb.mix(nb.math('MULTIPLY', brush, 0.25), col, (1, 1, 1), 'OVERLAY')
    nrm = nb.bump(nb.math('ADD', canvas, nb.math('MULTIPLY', brush, 0.6)), strength=0.15, distance=0.0008)
    sh = nb.principled(col, 0.8, 0.0, nrm)
    return nb.finish(sh)


def screen_mat(name='M_TVScreen'):
    nb = NB(name)
    p = nb.coord('Object')
    smudge = nb.noise(p, scale=10.0, detail=6)
    r = nb.maprange(smudge, 0.4, 0.8, 0.03, 0.12)
    sh = nb.principled((0.004, 0.004, 0.005), r, 0.0, None, coat=1.0, coat_rough=0.02)
    return nb.finish(sh, maps=('color', 'rough'))


def candle_mat(name='M_Wax', color=(0.85, 0.8, 0.7)):
    nb = NB(name)
    sh = nb.principled(color, 0.4, 0.0, None, sss=0.6, sss_radius=(0.1, 0.06, 0.03))
    return nb.finish(sh, maps=('color', 'rough'))


def library():
    """Create all shared materials, return dict."""
    M = {}
    M['concrete'] = concrete_mat('M_Concrete_Wall', tile_m=2.0, base=0.30)
    M['concrete_ceil'] = concrete_mat('M_Concrete_Ceiling', tile_m=2.0, base=0.42, formwork=False)
    M['floor_oak'] = wood_mat('M_Floor_Oak', 'oak', coord='UVTILE', tile_m=2.4)
    M['oak'] = wood_mat('M_Oak', 'oak', 'X')
    M['oak_y'] = wood_mat('M_Oak_Y', 'oak', 'Y', seed=0.4)
    M['oak_z'] = wood_mat('M_Oak_Z', 'oak', 'Z', seed=0.8)
    M['walnut'] = wood_mat('M_Walnut', 'walnut', 'X')
    M['walnut_y'] = wood_mat('M_Walnut_Y', 'walnut', 'Y', seed=0.3)
    M['walnut_z'] = wood_mat('M_Walnut_Z', 'walnut', 'Z', seed=0.6)
    M['black_steel'] = powder_mat('M_BlackSteel', (0.016, 0.016, 0.018), 0.42)
    M['black_metal'] = metal_mat('M_BlackMetal_Brushed', (0.035, 0.034, 0.033), 1.0, 0.38)
    M['brass'] = metal_mat('M_Brass_Brushed', (0.78, 0.56, 0.30), 1.0, 0.3)
    M['chrome'] = metal_mat('M_Steel_Brushed', (0.6, 0.6, 0.6), 1.0, 0.28)
    M['glass'] = glass_mat('M_Glass_Arch')
    M['glass_obj'] = glass_mat('M_Glass', tint=(0.95, 0.97, 0.96), arch=False)
    M['glass_frost'] = glass_mat('M_Glass_Frosted', tint=(0.98, 0.95, 0.9), rough=0.35, arch=False)
    M['marble'] = marble_mat()
    M['sofa'] = fabric_mat('M_Fabric_Sofa', (0.27, 0.24, 0.20), 'linen')
    M['cushion_a'] = fabric_mat('M_Fabric_Cushion_Rust', (0.30, 0.07, 0.025), 'velvet')
    M['cushion_b'] = fabric_mat('M_Fabric_Cushion_Cream', (0.70, 0.64, 0.54), 'boucle')
    M['cushion_c'] = fabric_mat('M_Fabric_Cushion_Olive', (0.20, 0.21, 0.10), 'linen')
    M['armchair'] = fabric_mat('M_Fabric_Boucle', (0.62, 0.58, 0.50), 'boucle')
    M['blanket'] = fabric_mat('M_Fabric_Knit', (0.48, 0.36, 0.25), 'knit')
    M['curtain'] = fabric_mat('M_Fabric_Curtain', (0.74, 0.70, 0.63), 'linen', sheen=0.3, scale=1.4)
    M['chair_seat'] = fabric_mat('M_Fabric_Chair', (0.10, 0.10, 0.10), 'linen', scale=1.2)
    M['rug_living'] = rug_mat('M_Rug_Living', (0.46, 0.41, 0.33), (0.10, 0.085, 0.07), 'stripes', half=(1.45, 1.05))
    M['rug_dining'] = rug_mat('M_Rug_Dining', (0.13, 0.125, 0.12), (0.40, 0.36, 0.30), 'organic')
    M['ceramic_w'] = ceramic_mat('M_Ceramic_White', (0.75, 0.72, 0.66))
    M['ceramic_t'] = ceramic_mat('M_Ceramic_Terracotta', (0.42, 0.18, 0.09), rough=0.6)
    M['ceramic_k'] = ceramic_mat('M_Ceramic_Charcoal', (0.05, 0.05, 0.05), rough=0.45)
    M['leaf'] = leaf_mat('M_Leaf')
    M['leaf2'] = leaf_mat('M_Leaf_Snake', (0.05, 0.12, 0.03))
    M['stem'] = plain_mat('M_Stem', (0.12, 0.09, 0.05), 0.6)
    M['soil'] = soil_mat()
    M['screen'] = screen_mat()
    M['plastic_k'] = plain_mat('M_Plastic_Black', (0.012, 0.012, 0.013), 0.4, noise_amt=0.05)
    M['lampshade'] = fabric_mat('M_Fabric_Lampshade', (0.86, 0.80, 0.68), 'linen', sheen=0.2, scale=1.5)
    M['bulb'] = emission_mat('M_Bulb_Warm', (1.0, 0.72, 0.42), 25.0)
    M['white_paint'] = powder_mat('M_WhiteLacquer', (0.78, 0.77, 0.74), 0.4)
    M['wax'] = candle_mat()
    M['paper'] = paper_mat('M_Paper', (0.80, 0.77, 0.70))
    return M
