"""Build the loft scene.  Usage:
    python build.py [stage]        (bpy module)
    blender -b -P build.py -- [stage]
stage: room | furniture | all   (default all). Saves ../work/loft_work.blend
"""
import sys
import os
import time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy
import common as C
import materials
import room
import lighting

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
stage = argv[0] if argv else "all"

t0 = time.time()
C.clear_scene()
M = materials.library()
R = room.build(M)
lighting.render_settings()
lighting.rig()
lighting.cameras()

if stage in ("furniture", "all"):
    import furniture
    furniture.build(M)

out = os.path.join(C.ROOT, "work")
os.makedirs(out, exist_ok=True)
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out, "loft_work.blend"))
print(f"BUILD OK stage={stage} in {time.time() - t0:.1f}s")
