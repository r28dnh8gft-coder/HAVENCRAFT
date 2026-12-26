"""Stage 6 — PBR materials and UVs.

Run: blender --background --python scripts/09_materials.py [-- --no-render]

* every mesh without a UV map gets a box projection in object space with 1 UV unit
  = 1 m, so tileable textures keep a constant real-world texel density;
* image-based PBR materials (textures/pbr, made by tex_gen.py) replace the procedural
  ones, so they survive glTF / FBX / USD export (Mapping -> KHR_texture_transform);
* car paint: metallic base + flake normal under a smooth clear coat;
* the ceramic frit is an alpha-clipped image along the glass edge UVs.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy
import bmesh

import config as C
import common as U

PBR = os.path.join(C.TEXTURE_DIR, "pbr")
EXCLUDE_COLS = {"Blockout", "Cutters", "Preview_Studio", "Wheel_Proto", "Blueprints"}


# ------------------------------------------------------------------ UVs
def box_uv(ob):
    me = ob.data
    if me.uv_layers:
        return False
    bm = bmesh.new()
    bm.from_mesh(me)
    uvl = bm.loops.layers.uv.new("UVMap")
    sx, sy, sz = ob.scale
    for f in bm.faces:
        n = f.normal
        ax = max(range(3), key=lambda i: abs(n[i]))
        for lp in f.loops:
            co = lp.vert.co
            p = (co.x * sx, co.y * sy, co.z * sz)
            if ax == 0:
                uv = (p[1] * (1 if n.x > 0 else -1), p[2])
            elif ax == 1:
                uv = (p[0] * (-1 if n.y > 0 else 1), p[2])
            else:
                uv = (p[0], p[1] * (1 if n.z > 0 else -1))
            lp[uvl].uv = uv
    bm.to_mesh(me)
    bm.free()
    return True


def make_uvs():
    n = 0
    for ob in bpy.data.objects:
        if ob.type != "MESH" or any(c.name in EXCLUDE_COLS for c in ob.users_collection):
            continue
        if ob.data.users > 1 and ob.data.uv_layers:
            continue
        n += box_uv(ob)
    return n


# ------------------------------------------------------------------ material builder
def img(path, non_color=False):
    im = bpy.data.images.load(path, check_existing=True)
    if non_color:
        im.colorspace_settings.name = "Non-Color"
    return im


def build(name, color=(0.5, 0.5, 0.5), metallic=0.0, roughness=0.5, tex=None, scale=10.0, normal_strength=1.0,
          coat=0.0, coat_roughness=0.03, emission=None, alpha=None, transmission=0.0, ior=1.5, mapping=None,
          alpha_clip=False, base_from_tex=True, specular=0.5):
    """(Re)build a material from scratch. tex = texture set name in textures/pbr."""
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (500, 0)
    b = nt.nodes.new("ShaderNodeBsdfPrincipled")
    b.location = (200, 0)
    nt.links.new(b.outputs[0], out.inputs[0])
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Metallic"].default_value = metallic
    b.inputs["Roughness"].default_value = roughness
    b.inputs["Coat Weight"].default_value = coat
    b.inputs["Coat Roughness"].default_value = coat_roughness
    b.inputs["Transmission Weight"].default_value = transmission
    b.inputs["IOR"].default_value = ior
    b.inputs["Specular IOR Level"].default_value = specular
    if emission:
        b.inputs["Emission Color"].default_value = (*emission[0], 1)
        b.inputs["Emission Strength"].default_value = emission[1]
    if tex:
        uv = nt.nodes.new("ShaderNodeUVMap")
        uv.uv_map = "UVMap"
        uv.location = (-900, 0)
        mp = nt.nodes.new("ShaderNodeMapping")
        mp.location = (-700, 0)
        mp.inputs["Scale"].default_value = mapping or (scale, scale, scale)
        nt.links.new(uv.outputs[0], mp.inputs[0])

        def tnode(kind, non_color, y):
            p = os.path.join(PBR, f"{tex}_{kind}.png")
            if not os.path.exists(p):
                return None
            t = nt.nodes.new("ShaderNodeTexImage")
            t.image = img(p, non_color)
            t.location = (-400, y)
            nt.links.new(mp.outputs[0], t.inputs[0])
            return t
        bc = tnode("basecolor", False, 300)
        if bc is not None and base_from_tex:
            nt.links.new(bc.outputs[0], b.inputs["Base Color"])
        rg = tnode("roughness", True, 0)
        if rg is not None:
            nt.links.new(rg.outputs[0], b.inputs["Roughness"])
        nm = tnode("normal", True, -300)
        if nm is not None:
            nmap = nt.nodes.new("ShaderNodeNormalMap")
            nmap.location = (-100, -300)
            nmap.inputs["Strength"].default_value = normal_strength
            nt.links.new(nm.outputs[0], nmap.inputs["Color"])
            nt.links.new(nmap.outputs[0], b.inputs["Normal"])
        al = tnode("alpha", True, -600)
        if al is not None:
            nt.links.new(al.outputs[0], b.inputs["Alpha"])
            alpha_clip = True
    if alpha is not None:
        b.inputs["Alpha"].default_value = alpha
    if alpha_clip:
        mat.blend_method = "CLIP"
        mat.alpha_threshold = 0.5
        try:
            mat.surface_render_method = "DITHERED"
        except AttributeError:
            pass
    elif alpha is not None and alpha < 1:
        mat.blend_method = "BLEND"
        try:
            mat.surface_render_method = "BLENDED"
        except AttributeError:
            pass
    else:
        mat.blend_method = "OPAQUE"
        try:
            mat.surface_render_method = "DITHERED"
        except AttributeError:
            pass
    mat.diffuse_color = (*color, alpha if alpha is not None else 1.0)
    mat.use_backface_culling = False
    return mat


def keep_emission_image(name, strength=4.0):
    """Screens: keep their UI image, just make sure the node set is clean."""
    mat = bpy.data.materials.get(name)
    if not mat:
        return
    nt = mat.node_tree
    imgs = [n for n in nt.nodes if n.type == "TEX_IMAGE"]
    image = imgs[-1].image if imgs else None
    build(name, (0.0, 0.0, 0.0), 0.0, 0.3, specular=0.2)
    if image:
        nt = mat.node_tree
        t = nt.nodes.new("ShaderNodeTexImage")
        t.image = image
        t.location = (-300, 200)
        b = nt.nodes["Principled BSDF"]
        nt.links.new(t.outputs[0], b.inputs["Emission Color"])
        b.inputs["Emission Strength"].default_value = strength


def materials():
    paint = C.PAINT_COLORS[C.PAINT_DEFAULT]
    build("Paint_Body", paint, 0.75, 0.32, tex="flake", scale=50, normal_strength=0.25, coat=1.0,
          coat_roughness=0.02, base_from_tex=False)
    build("Paint_Black_Gloss", (0.004, 0.004, 0.005), 0.0, 0.08, coat=1.0, coat_roughness=0.02)
    build("Plastic_Black_Matte", (0.016, 0.016, 0.018), 0.0, 0.62, tex="liner", scale=20, normal_strength=0.3)
    build("Plastic_Liner_Textured", (0.012, 0.012, 0.013), 0.0, 0.85, tex="liner", scale=20, normal_strength=0.8)
    build("Carbon_Trim", (0.025, 0.025, 0.03), 0.3, 0.25, tex="carbon", scale=25, coat=1.0, coat_roughness=0.02)
    build("Chrome", (0.95, 0.95, 0.96), 1.0, 0.03)
    build("Aluminum_Brushed", (0.80, 0.81, 0.83), 1.0, 0.25, tex="brushed", scale=10, normal_strength=0.4,
          base_from_tex=False)
    build("Aluminum_Cast", (0.55, 0.56, 0.58), 1.0, 0.5, tex="liner", scale=30, normal_strength=0.3)
    build("Steel_Dark", (0.10, 0.10, 0.11), 1.0, 0.45)
    build("Leather_Black", (0.020, 0.020, 0.022), 0.0, 0.45, tex="leather", scale=10, base_from_tex=False)
    build("Leather_Quilted", (0.022, 0.022, 0.024), 0.0, 0.45, tex="quilt", scale=11.1)
    build("Alcantara_Grey", (0.05, 0.05, 0.055), 0.0, 0.95, tex="alcantara", scale=20, base_from_tex=False)
    build("Headliner_Alcantara", (0.035, 0.035, 0.04), 0.0, 0.95, tex="alcantara", scale=20, base_from_tex=False)
    build("Interior_Trim_Black", (0.012, 0.012, 0.014), 0.0, 0.5, tex="leather", scale=14, normal_strength=0.4,
          base_from_tex=False)
    build("Carpet_Black", (0.02, 0.02, 0.022), 0.0, 1.0, tex="carpet", scale=20, base_from_tex=False)
    build("Floor_Mat", (0.012, 0.012, 0.013), 0.0, 0.9, tex="carpet", scale=30, base_from_tex=False)
    build("Rubber_Tire", (0.018, 0.018, 0.02), 0.0, 0.85, tex="rubber", scale=20, base_from_tex=False)
    build("Rubber_Seal", (0.008, 0.008, 0.009), 0.0, 0.7)
    build("Rubber_Boot", (0.01, 0.01, 0.011), 0.0, 0.55)
    build("Speaker_Grille", (0.10, 0.10, 0.11), 1.0, 0.45, tex="grille", scale=33)
    build("Glass_Tinted", (0.05, 0.06, 0.065), 0.0, 0.0, transmission=1.0, ior=1.52, alpha=0.55)
    build("Glass_Privacy", (0.004, 0.004, 0.005), 0.0, 0.03, alpha=0.92)
    build("Glass_Light_Lens", (0.95, 0.95, 0.95), 0.0, 0.0, transmission=1.0, alpha=0.12)
    build("Wheel_Aero_Insert", (0.30, 0.31, 0.33), 0.9, 0.3, coat=0.6)
    build("Wheel_Gunmetal", (0.16, 0.165, 0.175), 0.9, 0.32, coat=0.6)
    on = 1.0 if C.LIGHTS_ON else 0.0
    build("Light_Ambient", (0.2, 0.6, 1.0), 0.0, 0.3, emission=((0.25, 0.7, 1.0), 6.0 * on))
    for w in (100, 90, 70, 35):
        width = w / 1000.0
        if bpy.data.materials.get(f"Frit_{w}"):
            build(f"Frit_{w}", (0.005, 0.005, 0.006), 0.0, 0.45, tex="frit", mapping=(10.0, 1.0 / width, 1.0))
    for n in ("Screen_Cluster", "Screen_Center", "Screen_Climate"):
        keep_emission_image(n)


def main():
    U.open_or_new()
    n = make_uvs()
    print("UV: box-projected", n, "meshes")
    materials()
    U.save()
    if "--no-render" not in sys.argv:
        U.render_previews("stage6", views=["front34", "cockpit", "wheel"])
    U.save()


if __name__ == "__main__":
    main()
