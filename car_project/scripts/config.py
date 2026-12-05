"""VOLTA Aero X — central configuration.

All dimensions are in metres. Axes: Z up, car faces -Y, origin = midpoint
between the axles at ground level. Change values here and re-run the stage
scripts; every script imports this module.
"""
import os

# ---------------------------------------------------------------- paths
SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_DIR = os.path.dirname(SCRIPTS_DIR)
BLUEPRINT_DIR = os.path.join(PROJECT_DIR, "blueprints")
PREVIEW_DIR = os.path.join(PROJECT_DIR, "previews")
TEXTURE_DIR = os.path.join(PROJECT_DIR, "textures")
RENDER_DIR = os.path.join(PROJECT_DIR, "renders")
EXPORT_DIR = os.path.join(PROJECT_DIR, "export")
VIEWER_DIR = os.path.join(PROJECT_DIR, "viewer")
BLEND_FILE = os.path.join(PROJECT_DIR, "car.blend")

BRAND = "VOLTA"
MODEL = "Aero X"

# ---------------------------------------------------------------- main dimensions
LENGTH = 4.82
WIDTH = 1.96            # without mirrors / cameras
HEIGHT = 1.58
WHEELBASE = 2.92
OVERHANG_FRONT = 0.92
OVERHANG_REAR = 0.98
TRACK_FRONT = 1.67
TRACK_REAR = 1.66
GROUND_CLEARANCE = 0.18
WINDSHIELD_ANGLE_FROM_VERTICAL = 60.0   # degrees

# derived
Y_FRONT = -(WHEELBASE / 2 + OVERHANG_FRONT)    # -2.38 (front bumper)
Y_REAR = WHEELBASE / 2 + OVERHANG_REAR         # +2.44 (rear bumper)
AXLE_Y_FRONT = -WHEELBASE / 2
AXLE_Y_REAR = WHEELBASE / 2

# ---------------------------------------------------------------- wheels
TIRE_WIDTH = 0.265               # 265/40 R21
TIRE_ASPECT = 0.40
RIM_DIAMETER_IN = 21
RIM_DIAMETER = RIM_DIAMETER_IN * 0.0254                # 0.5334
WHEEL_DIAMETER = 0.77                                  # spec (265/40R21 ~0.746 nominal; spec wins)
WHEEL_RADIUS = WHEEL_DIAMETER / 2
TIRE_SQUAT = 0.01                # contact patch flattening
AXLE_Z = WHEEL_RADIUS - TIRE_SQUAT
WHEEL_ARCH_RADIUS = 0.445        # nominal opening radius (see WHEEL_ARCH_SHAPE)
WHEEL_ARCH_FLARE = 0.018         # extra outward "shoulder" over the wheels
SPOKE_COUNT = 5
LUG_COUNT = 5

# ---------------------------------------------------------------- body profile key-points
# Sporty, hard-edged design: curves are piecewise LINEAR between key points
# with only a small fillet (PROFILE_FILLET) at the breaks -> crisp creases.
PROFILE_FILLET = 0.060
# Centreline top silhouette: wedge hood -> 30deg windshield -> flat roof ->
# sharp break -> straight fastback glass -> deck -> sharp spoiler lip
PROFILE_TOP = [
    (-2.380, 0.700), (-2.250, 0.750),                     # hood leading crease
    (-1.500, 0.905), (-1.020, 0.965),                     # wedge hood up to cowl
    (-0.220, 1.430),                                      # windshield (30 deg from horizontal)
    (0.050, 1.560), (0.420, 1.580), (0.780, 1.568),       # flat roof
    (1.050, 1.515),                                       # roof -> glass break
    (1.960, 1.185),                                       # straight fastback glass
    (2.300, 1.140), (2.440, 1.150),                       # deck + kicked-up spoiler lip
]
# Front fender crests: sharp ridges standing slightly proud of the hood
PROFILE_FENDER_CREST = [
    (-2.380, 0.700), (-2.250, 0.770), (-1.900, 0.890), (-1.460, 0.945), (-1.020, 0.975), (-0.800, 0.985),
]
FENDER_CREST_END_Y = -0.85
# Underside of the body: front splitter, flat floor, rear diffuser kick
PROFILE_BOTTOM = [
    (-2.380, 0.290), (-2.250, 0.235), (-1.900, 0.215), (-1.000, 0.180),
    (1.000, 0.180), (1.950, 0.225), (2.300, 0.320), (2.440, 0.380),
]
# Half width at the shoulder crease: chamfered nose, boxed wheel-arch flares,
# narrower waist through the doors, cut-off tail
PROFILE_HALF_WIDTH = [
    (-2.380, 0.700), (-2.280, 0.890), (-2.080, 0.940),
    (-1.990, 0.940), (-1.890, 0.980), (-1.030, 0.980), (-0.930, 0.938),   # front flare box
    (0.930, 0.938), (1.030, 0.980), (1.890, 0.980), (1.990, 0.950),       # rear flare box
    (2.330, 0.905), (2.440, 0.860),
]
# Height of the shoulder / character crease: rising wedge line
PROFILE_SHOULDER_Z = [
    (-2.380, 0.620), (-1.900, 0.805), (-1.460, 0.855), (-0.950, 0.835), (0.000, 0.840),
    (1.900, 0.905), (2.440, 0.925),
]
# Beltline (bottom edge of side glass) kicks up toward the rear
PROFILE_BELT_Z = [
    (-1.100, 0.985), (0.200, 1.030), (1.100, 1.080), (1.900, 1.160), (2.440, 1.170),
]
# Half width of the roof edge (top of side glass)
PROFILE_ROOF_HALF_WIDTH = [
    (-1.100, 0.770), (-0.300, 0.700), (0.500, 0.680), (1.300, 0.635), (2.000, 0.580), (2.440, 0.600),
]
# Depth of the sharp undercut ("blade") below the character line
PROFILE_SCOOP_DEPTH = [
    (-2.380, 0.0), (-0.930, 0.0), (-0.760, 0.040), (0.760, 0.040), (0.990, 0.0), (2.440, 0.0),
]
BODY_TUMBLEHOME = 0.085          # shoulder -> beltline inset
UPPER_SLAB = 0.065               # height of the angled slab above the crease
ROOF_CROWN = 0.050               # roof edge below centreline
HOOD_CROWN = 0.040
HOOD_RIB_HEIGHT = 0.000          # two longitudinal hood ribs
HOOD_RIB_X = 0.42                # rib position as fraction of hood half width
# end shaping (nose rake / tail cut-off), metres: (top, bottom, side)
NOSE_SHAPE = (0.20, 0.030, 0.060)
TAIL_SHAPE = (0.030, 0.050, 0.035)
NOSE_SHAPE_LEN = 0.130
TAIL_SHAPE_LEN = 0.030
CABIN_BLEND = 0.16               # greenhouse fade-in height above belt
# Angular wheel arch opening, relative to the axle (y, z) — trapezoid with fillets
WHEEL_ARCH_SHAPE = [
    (-0.475, -0.06), (-0.455, 0.20), (-0.330, 0.400), (-0.150, 0.445),
    (0.150, 0.445), (0.330, 0.400), (0.455, 0.20), (0.475, -0.06),
]

# Design graphics (used by blueprint and detail stages)
DLO_FRONT_Y = -0.93              # A-pillar base on the beltline
DLO_REAR_Y = 1.78                # C-pillar end
PILLAR_WIDTH = 0.065
DOOR_CUT_Y = [-0.96, 0.17, 1.03] # front door leading edge, B-pillar cut, rear door trailing edge
HEADLIGHT_STRIP_HEIGHT = 0.045
HEADLIGHT_STRIP_Z = 0.690
TAILLIGHT_STRIP_HEIGHT = 0.050
TAILLIGHT_STRIP_Z = 1.085
TAILLIGHT_SEGMENTS = 40
HEADLIGHT_PROJECTORS = 5

# ---------------------------------------------------------------- mesh resolution
# One segment per pair of consecutive section control points (see design.SEG_NAMES)
SECTION_COUNTS = [3, 1, 1, 1, 1, 1, 1, 2, 2, 2, 2, 2]          # blockout
SECTION_COUNTS_HD = [5, 2, 2, 2, 2, 2, 2, 3, 3, 3, 4, 4]       # detailed body
# Sagitta of every section segment as a fraction of its length (+ convex, - concave):
# keeps the creases sharp while the surfaces between them carry smooth highlights.
SEG_BULGE = [0.0, 0.0, 0.04, -0.06, -0.025, 0.03, 0.03, 0.05, 0.03, 0.03, 0.04, 0.02]
SUPPORT_LOOP = 0.006             # support-loop distance from every crease / panel cut
STATION_SPACING_HD = 0.05
TRUNK_SPLIT_Z = 0.74            # trunk lid / rear bumper split on the tail face
PANEL_GAP = 0.0035               # visible shut-line width (3-4 mm)
PANEL_THICKNESS = 0.022          # inner flange thickness (Solidify)
GLASS_THICKNESS = 0.005
# Panel cut stations (y) — all panel shut lines lie on these stations or on section creases
CUT_Y = {
    "hood_front": -2.25, "bumper_front": -2.12, "cowl": -1.02, "windshield_base": -0.98,
    "door_front": -0.96, "windshield_top": -0.22, "b_pillar": 0.17, "b_pillar_f": 0.135,
    "b_pillar_r": 0.205, "door_rear": 0.955, "c_split_f": 0.930, "c_split_r": 0.968,
    "rear_glass_top": 1.06, "roof_glass_front": -0.10, "roof_glass_rear": 0.86, "trunk": 1.92, "bumper_rear": 2.12,
}
STATION_SPACING = 0.075
END_STATIONS = 6
SUBDIV_VIEWPORT = 1
SUBDIV_RENDER = 2

# ---------------------------------------------------------------- colours (linear RGB)
PAINT_COLORS = {
    "blue": (0.010, 0.030, 0.110),
    "pearl_white": (0.80, 0.80, 0.78),
    "matte_grey": (0.12, 0.125, 0.13),
}
PAINT_DEFAULT = "blue"
CALIPER_COLOR = (0.85, 0.32, 0.02)
LIGHTS_ON = True

# ---------------------------------------------------------------- blueprint
BLUEPRINT_SIZE = (4096, 2048)
BLUEPRINT_PX_PER_M = {"side": 760.0, "top": 760.0, "front": 1000.0, "back": 1000.0}
BLUEPRINT_GRID = 0.10
BLUEPRINT_OPACITY = 0.30

# ---------------------------------------------------------------- previews
PREVIEW_RES = (1280, 720)

# ---------------------------------------------------------------- final renders (Cycles)
RENDER_SAMPLES = 128
RENDER_DENOISE = True
RENDER_RES = (1920, 1080)
RENDER_COVER_RES = (2560, 1440)
