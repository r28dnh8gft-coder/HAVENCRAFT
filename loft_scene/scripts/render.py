"""Render preview images from cameras.  Usage:
    python render.py <blend> <outprefix> [samples] [pct] [cam filter...]
"""
import sys
import os
import time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
blend, prefix = argv[0], argv[1]
samples = int(argv[2]) if len(argv) > 2 else 128
pct = int(argv[3]) if len(argv) > 3 else 50
filt = argv[4:]

bpy.ops.wm.open_mainfile(filepath=blend)
s = bpy.context.scene
s.cycles.samples = samples
s.render.resolution_percentage = pct
s.render.threads_mode = 'AUTO'
os.makedirs(os.path.dirname(prefix) or ".", exist_ok=True)
for cam in sorted([o for o in s.objects if o.type == 'CAMERA'], key=lambda o: o.name):
    if filt and not any(f in cam.name for f in filt):
        continue
    s.camera = cam
    s.render.filepath = f"{prefix}_{cam.name}.png"
    t = time.time()
    bpy.ops.render.render(write_still=True)
    print(f"RENDERED {cam.name} {time.time() - t:.0f}s -> {s.render.filepath}")
