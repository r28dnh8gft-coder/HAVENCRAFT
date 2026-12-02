"""Re-seat the throw pillows in an existing (baked) blend using place.seat_pillow.
  python fix_pillows.py <in.blend> <out.blend>"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy
import math
import place
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
bpy.ops.wm.open_mainfile(filepath=argv[0])
sofa = bpy.data.objects["SM_Sofa_L"]
R = math.radians
for name, (x, rz, tilt) in (("SM_ThrowPillow_Linen", (1.0, 8, 74)), ("SM_ThrowPillow_Velvet", (2.55, -6, 76)),
                            ("SM_ThrowPillow_Boucle", (3.08, 10, 72))):
    p = bpy.data.objects[name]
    p.location = (x, 4.45, 0.95)
    p.rotation_euler = (R(tilt), 0, R(rz))
    place.seat_pillow(p, sofa)
    print("SEATED", name, tuple(round(v, 3) for v in p.location))
bpy.ops.wm.save_as_mainfile(filepath=argv[1])
