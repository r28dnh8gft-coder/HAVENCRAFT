"""Bike in the mountains.  Usage:
    python build_scene.py [--render] [--samples N] [--pct P] [--cams A,B]
Outputs (../out): hoverla_hv10_mountains.blend, mountains_<camera>.png
"""
import os
import sys
import time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy
import build_bike as B
import mountains

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
samples = int(argv[argv.index("--samples") + 1]) if "--samples" in argv else 160
pct = int(argv[argv.index("--pct") + 1]) if "--pct" in argv else 100
only = argv[argv.index("--cams") + 1].split(",") if "--cams" in argv else None

t0 = time.time()
B.clear()
M = B.materials()
parts = B.build_bike(M)
cams = mountains.build(M, parts)
mountains.render_settings(samples, pct)
os.makedirs(B.OUT, exist_ok=True)
print(f"bike parts={len(parts)} triangles={B.count_tris(parts)}", flush=True)
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(B.OUT, "hoverla_hv10_mountains.blend"))
print(f"SCENE BUILT in {time.time() - t0:.1f}s", flush=True)
if "--render" in argv:
    B.render_cams([c for c in cams if not only or c.name in only], "mountains_")
print(f"TOTAL {time.time() - t0:.1f}s", flush=True)
