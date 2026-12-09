# DH bike: procedural full-suspension downhill bike (V10-style layout)

Procedural Blender model of a 29" downhill bike in the layout of a Santa Cruz V10:
twin-link (VPP-style) rear suspension, a vertical coil shock in the front triangle,
and a dual-crown fork. All decals are made-up brands (HAVENCRAFT, SUMMIT 38,
VORTEX). No real-brand logos are used.

## Run

Needs Blender 4.2+ or the `bpy` Python module (`pip install bpy`, Python 3.11).

```
cd dh_bike/scripts
python build_bike.py  [--render] [--samples N] [--pct P]   # studio scene
python build_scene.py [--render] [--samples N] [--pct P] [--cams MTN_Hero,MTN_Wide]  # mountains
```

Outputs go to `dh_bike/out/`: `dh_bike.blend`, `dh_bike.glb`, `dh_bike_mountains.blend`,
`render_*.png` and `mountains_*.png`.

## Files

| file | what |
|---|---|
| `build_bike.py` | geometry and parts: frame, swingarm, links, shock, fork, cockpit, brakes, drivetrain, wheels, seat; studio scene |
| `details.py` | second detail pass: drilled rotors (boolean), caliper and stem bolts, headset and BB cups, grip ribs and lock-on collars, valve stems, tire sidewalls, shock threads, bumper and O-rings, fork knobs, fender, downtube guard, bevels for edge highlights |
| `logos.py` | text decals wrapped onto the tubes with Shrinkwrap (project), with a drop shadow |
| `matlib.py` | procedural PBR materials with surface imperfections: roughness variation, micro bump, lacquer orange peel, metallic flake, scratches, mud low on the bike, anisotropic brushed rotors, carbon weave |
| `mountains.py` | alpine scene: terrain with a dirt trail and ruts, far mountain range with snow, spruce forest, grass, flowers and rocks (particles), physical sky, sun, cloud layer, aerial haze; props: full-face helmet on a boulder, trail marker, stone cairn |
| `build_scene.py` | builds the bike and the mountain scene, then renders |

## Geometry (size L)

Wheelbase 1289 mm · head angle 63.5° · reach 470 · stack 640 · chainstay 447 · BB height 354 ·
fork offset 56 · 200 mm travel · 800 mm bar · 165 mm cranks · 34T, 7-speed 11–21.

Colors: metallic copper frame with clear coat, black components, champagne anodized hardware,
gold stanchions.
