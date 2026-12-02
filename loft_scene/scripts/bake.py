"""Bake every procedural material to PBR image textures and swap assets to
simple image-based Principled materials that survive FBX / glTF / OBJ export.

  python bake.py <in.blend> <out.blend> [size_main=2048] [size_small=1024]

Per asset  : new non-overlapping UV set (smart project + pack), one texture set
             BaseColor / Roughness / Normal (+ Metallic when the asset has metal).
Room shell : walls/ceiling/floor keep their world-scale tiling UVs; a single
             seamless 2K tile is baked per surface material on a 1x1 plane.
Glass and light-bulb slots stay as tiny constant materials (not baked).
"""
import sys
import os
import time
import math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy
import bmesh
import common as C

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
SRC, DST = argv[0], argv[1]
SIZE_MAIN = int(argv[2]) if len(argv) > 2 else 2048
SIZE_SMALL = int(argv[3]) if len(argv) > 3 else 1024
TEX = os.path.join(C.ROOT, "export", "textures")
os.makedirs(TEX, exist_ok=True)

SMALL = ("SM_Vase", "SM_Bowl", "SM_Candle", "SM_BookStack", "SM_ThrowPillow", "SM_FramedArt_B",
         "SM_FramedArt_C", "SM_SideTable", "SM_TV_", "SM_Baseboards")
BIG = ("SM_Sofa_L", "SM_Bookshelf")      # hero / dense assets get 4K
TILED = {"SM_Room_Walls": "M_Concrete_Wall", "SM_Room_Ceiling": "M_Concrete_Ceiling",
         "SM_Floor_OakPlanks": "M_Floor_Oak", "ENV_Terrace": "M_Concrete_Ceiling",
         "ENV_Parapet": "M_Concrete_Wall"}
FABRIC_HINT = ("Fabric", "Rug")
log = []


def P(*a):
    s = " ".join(str(x) for x in a)
    print(s, flush=True)
    log.append(s)


def is_const(mat):
    return mat is None or mat.get('is_glass') or mat.get('is_emissive')


def setup_bake():
    sc = bpy.context.scene
    sc.render.engine = 'CYCLES'
    sc.cycles.device = 'CPU'
    sc.cycles.samples = 4
    sc.cycles.use_adaptive_sampling = False
    sc.cycles.use_denoising = False
    b = sc.render.bake
    b.margin = 12
    b.margin_type = 'EXTEND'
    b.use_clear = True
    b.target = 'IMAGE_TEXTURES'
    b.use_selected_to_active = False


def new_image(name, size, noncolor):
    img = bpy.data.images.get(name)
    if img:
        bpy.data.images.remove(img)
    img = bpy.data.images.new(name, size, size, alpha=False)
    img.colorspace_settings.name = 'Non-Color' if noncolor else 'sRGB'
    return img


def set_target(mats, img, dummy):
    nodes = []
    for m in mats:
        nt = m.node_tree
        n = nt.nodes.new('ShaderNodeTexImage')
        n.name = "BAKE_TARGET"
        n.image = dummy if is_const(m) else img
        for x in nt.nodes:
            x.select = False
        n.select = True
        nt.nodes.active = n
        nodes.append((m, n))
    return nodes


def clear_targets(nodes):
    for m, n in nodes:
        m.node_tree.nodes.remove(n)


def principled_of(m):
    for n in m.node_tree.nodes:
        if n.type == 'BSDF_PRINCIPLED':
            return n
    return None


def metal_swap(mats):
    """Temporarily route constant metallic value to an emission output."""
    saved = []
    for m in mats:
        nt = m.node_tree
        out = [n for n in nt.nodes if n.type == 'OUTPUT_MATERIAL'][0]
        old = out.inputs['Surface'].links[0].from_socket if out.inputs['Surface'].links else None
        em = nt.nodes.new('ShaderNodeEmission')
        v = float(m.get('metal_const', 0.0)) if not is_const(m) else 0.0
        em.inputs['Color'].default_value = (v, v, v, 1)
        em.inputs['Strength'].default_value = 1.0
        nt.links.new(em.outputs[0], out.inputs['Surface'])
        saved.append((m, out, old, em))
    return saved


def metal_restore(saved):
    for m, out, old, em in saved:
        nt = m.node_tree
        if old is not None:
            nt.links.new(old, out.inputs['Surface'])
        nt.nodes.remove(em)


def bake_pass(ob, kind, img, dummy, mats):
    nodes = set_target(mats, img, dummy)
    C.select_only(ob)
    t = time.time()
    bpy.context.scene.cycles.samples = 2 if kind == 'normal' else 1
    if kind == 'color':
        bpy.ops.object.bake(type='DIFFUSE', pass_filter={'COLOR'})
    elif kind == 'rough':
        bpy.ops.object.bake(type='ROUGHNESS')
    elif kind == 'normal':
        bpy.ops.object.bake(type='NORMAL', normal_space='TANGENT')
    elif kind == 'metal':
        saved = metal_swap(mats)
        bpy.ops.object.bake(type='EMIT')
        metal_restore(saved)
    clear_targets(nodes)
    return time.time() - t


def save(img, name):
    path = os.path.join(TEX, f"{name}.png")
    img.filepath_raw = path
    img.file_format = 'PNG'
    img.save()
    img.filepath = path
    return path


def pbr_material(name, maps, sheen=0.0, uv="UVMap"):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    p = nt.nodes.new('ShaderNodeBsdfPrincipled')
    nt.links.new(p.outputs[0], out.inputs['Surface'])
    uvn = nt.nodes.new('ShaderNodeUVMap')
    uvn.uv_map = uv

    def tex(img, noncolor):
        n = nt.nodes.new('ShaderNodeTexImage')
        n.image = img
        img.colorspace_settings.name = 'Non-Color' if noncolor else 'sRGB'
        nt.links.new(uvn.outputs['UV'], n.inputs['Vector'])
        return n
    nt.links.new(tex(maps['color'], False).outputs['Color'], p.inputs['Base Color'])
    nt.links.new(tex(maps['rough'], True).outputs['Color'], p.inputs['Roughness'])
    if 'metal' in maps:
        nt.links.new(tex(maps['metal'], True).outputs['Color'], p.inputs['Metallic'])
    else:
        p.inputs['Metallic'].default_value = 0.0
    nm = nt.nodes.new('ShaderNodeNormalMap')
    nm.uv_map = uv
    nt.links.new(tex(maps['normal'], True).outputs['Color'], nm.inputs['Color'])
    nt.links.new(nm.outputs['Normal'], p.inputs['Normal'])
    if sheen:
        p.inputs['Sheen Weight'].default_value = sheen
        p.inputs['Sheen Roughness'].default_value = 0.5
    return m


def const_glass():
    m = bpy.data.materials.get("M_Glass_Clear")
    if m:
        return m
    m = bpy.data.materials.new("M_Glass_Clear")
    m.use_nodes = True
    p = principled_of(m)
    p.inputs['Base Color'].default_value = (0.95, 0.97, 0.96, 1)
    p.inputs['Roughness'].default_value = 0.02
    p.inputs['Transmission Weight'].default_value = 1.0
    p.inputs['IOR'].default_value = 1.5
    p.inputs['Alpha'].default_value = 0.25
    m.blend_method = 'BLEND'
    m['is_glass'] = 1
    return m


def const_bulb():
    m = bpy.data.materials.get("M_Bulb_Emissive")
    if m:
        return m
    m = bpy.data.materials.new("M_Bulb_Emissive")
    m.use_nodes = True
    p = principled_of(m)
    p.inputs['Base Color'].default_value = (1.0, 0.8, 0.55, 1)
    p.inputs['Emission Color'].default_value = (1.0, 0.72, 0.42, 1)
    p.inputs['Emission Strength'].default_value = 25.0
    m['is_emissive'] = 1
    return m


def uv_area_density(ob, size):
    me = ob.data
    uvl = me.uv_layers.active
    a3 = 0.0
    a2 = 0.0
    for poly in me.polygons:
        a3 += poly.area
        uvs = [uvl.data[i].uv for i in poly.loop_indices]
        s = 0.0
        for i in range(len(uvs)):
            x1, y1 = uvs[i]
            x2, y2 = uvs[(i + 1) % len(uvs)]
            s += x1 * y2 - x2 * y1
        a2 += abs(s) / 2
    return math.sqrt(a2 * size * size / max(a3, 1e-9)) / 100.0   # px per cm


def remap_slots(ob, newmats):
    """newmats: list aligned with current slots -> final material. Merge duplicates."""
    me = ob.data
    uniq = []
    for m in newmats:
        if m not in uniq:
            uniq.append(m)
    idx = [uniq.index(m) for m in newmats]
    old = [p.material_index for p in me.polygons]
    me.materials.clear()
    for m in uniq:
        me.materials.append(m)
    for p, oi in zip(me.polygons, old):
        p.material_index = idx[oi]


def bake_asset(ob, dummy):
    name = ob.name.split(".")[0]
    me = ob.data
    size = SIZE_SMALL if name.startswith(SMALL) else SIZE_MAIN
    if name in BIG:
        size = SIZE_MAIN * 2
    mats = list(me.materials)
    bakeable = [m for m in mats if not is_const(m)]
    if not bakeable:
        return
    if "UVMap" not in me.uv_layers:
        me.uv_layers.new(name="UVMap")
    for l in list(me.uv_layers):
        if l.name != "UVMap":
            me.uv_layers.remove(l)
    bl = me.uv_layers.new(name="UVBake")
    me.uv_layers.active = bl
    bl.active_render = True
    C.select_only(ob)
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.uv.smart_project(angle_limit=math.radians(60), island_margin=0.002, area_weight=0.0,
                             correct_aspect=True, scale_to_bounds=False)
    bpy.ops.uv.pack_islands(rotate=True, margin=0.003)
    bpy.ops.object.mode_set(mode='OBJECT')
    has_metal = any(float(m.get('metal_const', 0)) > 0 for m in bakeable)
    maps = {}
    t = 0
    for kind in ('color', 'rough', 'normal') + (('metal',) if has_metal else ()):
        img = new_image(f"T_{name}_{ {'color': 'BaseColor', 'rough': 'Roughness', 'normal': 'Normal', 'metal': 'Metallic'}[kind]}",
                        size, kind != 'color')
        t += bake_pass(ob, kind, img, dummy, mats)
        save(img, img.name)
        maps[kind] = img
    fabric_area = sum(p.area for p in me.polygons if mats[p.material_index] and
                      any(h in mats[p.material_index].name for h in FABRIC_HINT))
    tot = sum(p.area for p in me.polygons)
    sheen = 0.4 if fabric_area > 0.6 * tot else 0.0
    final = pbr_material(f"M_{name[3:] if name.startswith('SM_') else name}", maps, sheen=sheen)
    # glass + bulbs keep their constant materials (the architectural glass keeps its
    # shadow-ray trick for renders; export.py swaps it for plain glass)
    newm = [m if is_const(m) else final for m in mats]
    remap_slots(ob, newm)
    me.uv_layers.remove(me.uv_layers["UVMap"])
    me.uv_layers["UVBake"].name = "UVMap"
    me.uv_layers.active = me.uv_layers["UVMap"]
    me.uv_layers["UVMap"].active_render = True
    dens = uv_area_density(ob, size)
    P(f"BAKED {name:26s} {size}px  {len(me.polygons):6d} faces  texel={dens:5.1f}px/cm  {t:5.1f}s  sheen={sheen}")
    ob['tex_size'] = size
    ob['texel_px_cm'] = round(dens, 2)


def bake_tile(matname, size, dummy):
    src = bpy.data.materials[matname]
    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=0.5)
    ob = C.mesh_obj("TMP_TilePlane", bm)
    me = ob.data
    uvl = me.uv_layers.new(name="UVMap")
    for poly in me.polygons:
        for li in poly.loop_indices:
            co = me.vertices[me.loops[li].vertex_index].co
            uvl.data[li].uv = (co.x + 0.5, co.y + 0.5)
    me.materials.append(src)
    base = matname.replace("M_", "")
    maps = {}
    for kind in ('color', 'rough', 'normal'):
        img = new_image(f"T_{base}_{ {'color': 'BaseColor', 'rough': 'Roughness', 'normal': 'Normal'}[kind]}",
                        size, kind != 'color')
        bake_pass(ob, kind, img, dummy, [src])
        save(img, img.name)
        maps[kind] = img
    bpy.data.objects.remove(ob)
    final = pbr_material(matname + "_Tiled", maps)
    P(f"BAKED tile {matname} {size}px")
    return final


def main():
    t0 = time.time()
    bpy.ops.wm.open_mainfile(filepath=SRC)
    setup_bake()
    dummy = bpy.data.images.new("BAKE_DUMMY", 8, 8)
    # 1. tiles for the room shell
    tiled = {}
    for mn in sorted(set(TILED.values())):
        tiled[mn] = bake_tile(mn, SIZE_MAIN, dummy)
    for obn, mn in TILED.items():
        ob = bpy.data.objects.get(obn)
        if ob:
            ob.data.materials.clear()
            ob.data.materials.append(tiled[mn])
    # 2. every unique asset mesh
    done = set()
    for ob in sorted(bpy.context.scene.objects, key=lambda o: o.name):
        if ob.type != 'MESH' or not ob.name.startswith("SM_") or ob.name in TILED:
            continue
        if ob.data.name in done:
            continue
        done.add(ob.data.name)
        bake_asset(ob, dummy)
    # 3. tidy: drop procedural materials no longer used
    for m in list(bpy.data.materials):
        if m.users == 0:
            bpy.data.materials.remove(m)
    bpy.data.images.remove(dummy)
    bpy.ops.wm.save_as_mainfile(filepath=DST)
    P(f"BAKE DONE in {time.time() - t0:.0f}s")
    open(os.path.join(C.ROOT, "work", "bake_log.txt"), "w").write("\n".join(log) + "\n")


main()
