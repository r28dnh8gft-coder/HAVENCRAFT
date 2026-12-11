"""Detailed procedural materials for the DH bike.

Every material is a Principled BSDF with surface imperfections built from
procedural textures (no image files):
  * roughness variation (fingerprints / wear)        rough_var
  * micro bump (casting, orange peel, rubber grain)   bump
  * clear-coat with its own orange-peel normal        coat
  * metallic flake in the paint                      flake
  * directional scratches (bare metal showing)        scratches
  * mud / dust, either low on the bike or all over    dirt, dirt_mode
  * anisotropic brushed reflections (rotors)          aniso
  * carbon twill weave under the lacquer              weave

Palette: metallic copper frame, black components, champagne anodizing,
gold stanchions.
"""
import bpy

MUD = (0.055, 0.040, 0.027)
DUST = (0.13, 0.10, 0.075)


class NB:
    """Tiny node-building helper."""

    def __init__(self, mat):
        self.nt = mat.node_tree
        self.n = self.nt.nodes
        self.l = self.nt.links
        self.x = -1400

    def node(self, kind, **inputs):
        nd = self.n.new(kind)
        nd.location = (self.x, len(self.n) * -40)
        self.x += 30
        for k, v in inputs.items():
            if k.startswith("_"):
                setattr(nd, k[1:], v)
            else:
                nd.inputs[k].default_value = v
        return nd

    def link(self, a, b):
        self.l.new(a, b)

    def math(self, op, a, b=None, clamp=False):
        m = self.node("ShaderNodeMath", _operation=op, _use_clamp=clamp)
        for i, v in enumerate((a, b)):
            if v is None:
                continue
            if isinstance(v, (int, float)):
                m.inputs[i].default_value = v
            else:
                self.link(v, m.inputs[i])
        return m.outputs[0]

    def maprange(self, v, a, b, c, d, clamp=True):
        m = self.node("ShaderNodeMapRange", _clamp=clamp)
        self.link(v, m.inputs["Value"])
        m.inputs["From Min"].default_value = a
        m.inputs["From Max"].default_value = b
        m.inputs["To Min"].default_value = c
        m.inputs["To Max"].default_value = d
        return m.outputs["Result"]

    def mixcol(self, fac, a, b):
        m = self.node("ShaderNodeMix", _data_type='RGBA', _blend_type='MIX')
        for sock, v in ((m.inputs["Factor"], fac), (m.inputs[6], a), (m.inputs[7], b)):
            if isinstance(v, (tuple, list)):
                sock.default_value = (*v, 1.0) if len(v) == 3 else v
            elif isinstance(v, (int, float)):
                sock.default_value = v
            else:
                self.link(v, sock)
        return m.outputs[2]

    def mixf(self, fac, a, b):
        m = self.node("ShaderNodeMix", _data_type='FLOAT')
        for sock, v in ((m.inputs["Factor"], fac), (m.inputs[2], a), (m.inputs[3], b)):
            if isinstance(v, (int, float)):
                sock.default_value = v
            else:
                self.link(v, sock)
        return m.outputs[0]

    def noise(self, vec, scale, detail=6.0, rough=0.55, distortion=0.0):
        t = self.node("ShaderNodeTexNoise", Scale=scale, Detail=detail, Roughness=rough, Distortion=distortion)
        if vec is not None:
            self.link(vec, t.inputs["Vector"])
        return t


def pbr(name, color, rough=0.4, metal=0.0, coat=0.0, coat_rough=0.03, bump=None,
        rough_var=None, scratches=0.0, scratch_color=None, dirt=0.0, dirt_mode='low',
        flake=0.0, aniso=0.0, weave=False, specular=0.5, sheen=0.0, coord='Object'):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    m.diffuse_color = (*color, 1.0)
    g = NB(m)
    bsdf = g.n.get("Principled BSDF")
    out = g.n.get("Material Output")
    bsdf.location = (400, 0)
    out.location = (750, 0)
    tc = g.node("ShaderNodeTexCoord")
    vec = tc.outputs[coord]

    base = color
    rough_out = rough
    metal_out = metal
    height = None

    # carbon twill weave: two perpendicular band textures checkered
    if weave:
        mp = g.node("ShaderNodeMapping")
        g.link(vec, mp.inputs["Vector"])
        mp.inputs["Rotation"].default_value = (0.0, 0.0, 0.785)
        wa = g.node("ShaderNodeTexWave", Scale=900.0, Distortion=0.0, Detail=0.0, _wave_type='BANDS',
                    _bands_direction='X')
        wb = g.node("ShaderNodeTexWave", Scale=900.0, Distortion=0.0, Detail=0.0, _wave_type='BANDS',
                    _bands_direction='Y')
        ck = g.node("ShaderNodeTexChecker", Scale=450.0)
        for t in (wa, wb, ck):
            g.link(mp.outputs[0], t.inputs["Vector"])
        tw = g.mixf(ck.outputs["Fac"], wa.outputs["Fac"], wb.outputs["Fac"])
        base = g.mixcol(g.maprange(tw, 0, 1, 0, 1), (0.006, 0.006, 0.007), (0.05, 0.05, 0.055))
        height = g.math('MULTIPLY', tw, 0.3)

    # roughness variation (smudges / wear)
    if rough_var:
        sc, amt = rough_var
        nz = g.noise(vec, sc, detail=8, rough=0.6)
        rough_out = g.maprange(nz.outputs["Fac"], 0.3, 0.7, max(0.0, rough - amt), min(1.0, rough + amt))

    # metallic flake: tiny cells that sparkle in the roughness and normal
    if flake > 0:
        vo = g.node("ShaderNodeTexVoronoi", Scale=6000.0)
        g.link(vec, vo.inputs["Vector"])
        fl = g.node("ShaderNodeSeparateColor")
        g.link(vo.outputs["Color"], fl.inputs[0])
        rough_out = g.math('ADD', rough_out if not isinstance(rough_out, float) else rough_out,
                           g.maprange(fl.outputs[0], 0, 1, -flake * 0.25, flake * 0.25))
        if isinstance(rough, float) and not rough_var:
            pass
        fh = g.math('MULTIPLY', fl.outputs[1], flake * 0.15)
        height = fh if height is None else g.math('ADD', height, fh)

    # directional scratches: stretched noise thresholded to thin lines
    if scratches > 0:
        mp = g.node("ShaderNodeMapping")
        g.link(vec, mp.inputs["Vector"])
        mp.inputs["Scale"].default_value = (2.0, 2.0, 60.0)
        mp.inputs["Rotation"].default_value = (0.4, 0.9, 0.2)
        nz = g.noise(mp.outputs[0], 18.0, detail=4, rough=0.5, distortion=0.4)
        sc_mask = g.maprange(nz.outputs["Fac"], 0.66, 0.70, 0.0, 1.0)
        nz2 = g.noise(vec, 3.0, detail=2)
        sc_mask = g.math('MULTIPLY', sc_mask, g.maprange(nz2.outputs["Fac"], 0.45, 0.65, 0.0, scratches))
        base = g.mixcol(sc_mask, base, scratch_color or (0.55, 0.55, 0.56))
        rough_out = g.mixf(sc_mask, rough_out, 0.55)
        metal_out = g.mixf(sc_mask, metal_out, 1.0)
        h = g.math('MULTIPLY', sc_mask, -0.4)
        height = h if height is None else g.math('ADD', height, h)

    # micro bump
    if bump:
        sc, strength = bump
        nz = g.noise(vec, sc, detail=10, rough=0.65)
        h = g.math('MULTIPLY', nz.outputs["Fac"], 1.0)
        height = h if height is None else g.math('ADD', height, h)
    else:
        strength = 0.1

    # dirt / mud
    coat_out = coat
    if dirt > 0:
        if dirt_mode == 'low':
            geo = g.node("ShaderNodeNewGeometry")
            sep = g.node("ShaderNodeSeparateXYZ")
            g.link(geo.outputs["Position"], sep.inputs[0])
            zmask = g.maprange(sep.outputs["Z"], 0.06, 0.55, 1.0, 0.0)
        else:
            zmask = None
        nz = g.noise(vec, 7.0, detail=12, rough=0.7, distortion=0.3)
        splat = g.maprange(nz.outputs["Fac"], 0.42, 0.58, 0.0, 1.0)
        dm = splat if zmask is None else g.math('MULTIPLY', splat, zmask)
        dm = g.math('MULTIPLY', dm, dirt, clamp=True)
        dcol = g.mixcol(g.noise(vec, 40.0).outputs["Fac"], MUD, DUST)
        base = g.mixcol(dm, base, dcol)
        rough_out = g.mixf(dm, rough_out, 0.9)
        metal_out = g.mixf(dm, metal_out, 0.0)
        coat_out = g.mixf(dm, coat, 0.0)
        hd = g.math('MULTIPLY', dm, 0.6)
        height = hd if height is None else g.math('ADD', height, hd)

    # wire into the BSDF
    def put(sock, v):
        if isinstance(v, (tuple, list)):
            bsdf.inputs[sock].default_value = (*v, 1.0)
        elif isinstance(v, (int, float)):
            bsdf.inputs[sock].default_value = v
        else:
            g.link(v, bsdf.inputs[sock])
    put("Base Color", base)
    put("Roughness", rough_out)
    put("Metallic", metal_out)
    put("Coat Weight", coat_out)
    bsdf.inputs["Coat Roughness"].default_value = coat_rough
    bsdf.inputs["Specular IOR Level"].default_value = specular
    if sheen:
        bsdf.inputs["Sheen Weight"].default_value = sheen
    if height is not None:
        bp = g.node("ShaderNodeBump", Strength=strength, Distance=0.0005)
        g.link(height, bp.inputs["Height"])
        g.link(bp.outputs["Normal"], bsdf.inputs["Normal"])
    if coat > 0:
        # orange peel on the lacquer: a separate, softer normal for the coat
        nz = g.noise(vec, 260.0, detail=3, rough=0.4)
        cb = g.node("ShaderNodeBump", Strength=0.035, Distance=0.0003)
        g.link(nz.outputs["Fac"], cb.inputs["Height"])
        g.link(cb.outputs["Normal"], bsdf.inputs["Coat Normal"])
    if aniso > 0:
        bsdf.inputs["Anisotropic"].default_value = aniso
        tg = g.node("ShaderNodeTangent", _direction_type='RADIAL', _axis='Y')
        g.link(tg.outputs[0], bsdf.inputs["Tangent"])
    return m


def library():
    copper = (0.28, 0.065, 0.018)
    return dict(
        paint=pbr("M_Frame_Copper", copper, rough=0.32, metal=0.85, coat=1.0, coat_rough=0.02,
                  flake=0.35, rough_var=(6.0, 0.05), scratches=0.08, scratch_color=(0.02, 0.02, 0.02),
                  dirt=0.75, bump=(80.0, 0.03)),
        paint2=pbr("M_Frame_Accent_Black", (0.01, 0.01, 0.011), rough=0.55, coat=0.6, coat_rough=0.25,
                   rough_var=(10.0, 0.1), dirt=0.5),
        carbon=pbr("M_Carbon_Raw", (0.012, 0.012, 0.014), rough=0.25, coat=1.0, weave=True, dirt=0.4),
        black=pbr("M_Black_Anodized", (0.014, 0.014, 0.016), rough=0.32, metal=0.9,
                  rough_var=(14.0, 0.08), scratches=0.7, bump=(400.0, 0.04), dirt=0.6),
        alu=pbr("M_Aluminium", (0.62, 0.63, 0.65), rough=0.22, metal=1.0, rough_var=(20.0, 0.08),
                scratches=0.5, bump=(500.0, 0.05), dirt=0.6),
        steel=pbr("M_Steel", (0.56, 0.56, 0.57), rough=0.16, metal=1.0, rough_var=(30.0, 0.06),
                  dirt=0.35),
        gold=pbr("M_Gold_Stanchion", (0.80, 0.55, 0.22), rough=0.07, metal=1.0, rough_var=(25.0, 0.04),
                 coat=0.3, coat_rough=0.01),
        fork=pbr("M_Fork_Lowers", (0.018, 0.018, 0.02), rough=0.38, metal=0.3, coat=0.5,
                 rough_var=(10.0, 0.1), scratches=0.4, dirt=1.0, bump=(120.0, 0.03)),
        spring=pbr("M_Coil_Spring_Black", (0.012, 0.012, 0.013), rough=0.28, metal=0.6, coat=0.8,
                   scratches=0.5, scratch_color=(0.5, 0.5, 0.5)),
        rubber=pbr("M_Tire_Rubber", (0.020, 0.020, 0.021), rough=0.82, bump=(900.0, 0.25),
                   rough_var=(8.0, 0.1), dirt=0.45, dirt_mode='all', specular=0.35, sheen=0.15),
        grip=pbr("M_Grip_Rubber", (0.025, 0.025, 0.026), rough=0.88, bump=(1500.0, 0.3), specular=0.3),
        rotor=pbr("M_Rotor_Brushed", (0.62, 0.62, 0.64), rough=0.22, metal=1.0, aniso=0.75,
                  rough_var=(30.0, 0.1), bump=(2000.0, 0.02)),
        chain=pbr("M_Chain", (0.30, 0.30, 0.31), rough=0.3, metal=1.0, rough_var=(60.0, 0.15), dirt=0.5,
                  dirt_mode='all'),
        hose=pbr("M_Hose", (0.015, 0.015, 0.015), rough=0.45, coat=0.3, bump=(300.0, 0.02)),
        saddle=pbr("M_Saddle_Microfiber", (0.018, 0.018, 0.019), rough=0.62, bump=(1800.0, 0.35),
                   rough_var=(12.0, 0.1), sheen=0.4),
        red=pbr("M_Anodized_Champagne", (0.70, 0.52, 0.30), rough=0.28, metal=1.0,
                rough_var=(20.0, 0.06), scratches=0.4, scratch_color=(0.8, 0.8, 0.8)),
        floor=pbr("M_Studio", (0.42, 0.42, 0.43), rough=0.7),
        orange=pbr("M_Accent_Orange", (0.85, 0.22, 0.02), rough=0.35, coat=0.8),
        plate=pbr("M_RacePlate_Plastic", (0.82, 0.82, 0.80), rough=0.42, bump=(600.0, 0.03),
                  rough_var=(9.0, 0.1), scratches=0.5, scratch_color=(0.55, 0.55, 0.53), dirt=0.22,
                  dirt_mode='all'),
        blue=pbr("M_Ribbon_Blue", (0.0, 0.20, 0.62), rough=0.7, sheen=0.5, bump=(900.0, 0.2)),
        yellow=pbr("M_Ribbon_Yellow", (0.95, 0.70, 0.0), rough=0.7, sheen=0.5, bump=(900.0, 0.2)),
        logo_free=pbr("M_Decal_White", (0.75, 0.73, 0.70), rough=0.4, coat=1.0, dirt=0.5),
    )
