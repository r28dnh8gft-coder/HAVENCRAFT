# HOVERLA HV10: procedural 29" downhill bike

A procedural Blender model of a downhill full-suspension bike in the layout of a
Santa Cruz V10: twin-link (VPP-style) rear suspension, a vertical coil shock in the
front triangle, and a dual-crown fork. The bike sits on an alpine trail in the
mountains.

**HOVERLA** is a made-up brand named after Hoverla, Ukraine's highest peak (2061 m).
The other brands are made up too: **ZENIT 38** for the fork, **ВИХОР** ("whirlwind")
for the shock, and **HOVERLA DH30** for the rims. No real-brand logos are used.

## Run

Needs Blender 4.2+ or the `bpy` Python module (`pip install bpy`, Python 3.11).

```
cd dh_bike/scripts
python build_bike.py  [--render] [--samples N] [--pct P]                       # studio
python build_scene.py [--render] [--samples N] [--pct P] [--cams MTN_Hero,...]  # mountains
```

Outputs go to `dh_bike/out/`: `hoverla_hv10.blend`, `hoverla_hv10.glb`,
`hoverla_hv10_mountains.blend`, `render_*.png` and `mountains_*.png`.

## Files

| file | what |
|---|---|
| `build_bike.py` | geometry and parts: frame, swingarm, links, shock, fork, cockpit, brakes, internal cable routing, drivetrain, wheels, seat; studio scene and cameras |
| `details.py` | detail pass: drilled rotors, caliper and stem bolts, headset and BB cups, grip ribs, valve stems, tire sidewalls, shock threads, fork knobs, fender, downtube guard, edge bevels |
| `logos.py` | decals wrapped onto the tubes with Shrinkwrap: HOVERLA with speed stripes, HV10, the summit height, the shield badge with a peak and a lightning bolt, ZENIT 38, ВИХОР, rim text set round the rim; race number plate on the bars |
| `matlib.py` | procedural materials with surface imperfections: roughness variation, micro bump, lacquer orange peel, metallic flake, scratches, mud, anisotropic brushed rotors |
| `mountains.py` | alpine scene: terrain with a dirt trail, snowy peaks, spruce forest, grass, flowers, rocks, sky, sun, clouds, haze; props: full-face helmet, trail marker with a blue-and-yellow ribbon, stone cairn |
| `build_scene.py` | builds the bike and the mountain scene, then renders |
| `../fonts/` | Inter Display (SIL Open Font License, see `LICENSE-Inter.txt`) |

## Geometry (size L)

Wheelbase 1289 mm · head angle 63.5° · reach 470 · stack 640 · chainstay 447 · BB height 354 ·
fork offset 56 · 200 mm travel · 800 mm bar · 165 mm cranks · 34T, 7-speed 11–21.

Colors: metallic copper frame with clear coat, black components, champagne anodized hardware,
gold stanchions, white and orange decals.
