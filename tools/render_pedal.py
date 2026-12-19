"""Optional art bake: blender -b -P tools/render_pedal.py [-- --draft] [-- --desk] [-- --deck] [-- --dry]  (Blender 5.x),
after python tools/face_paint.py and python tools/desk_wood.py --out build/desk.

The normal MPC build uses this script's checked-in results in tools/chassis/:
  pedal.png        the plate, 1280 x 628, RGBA on a transparent film with the pedal's own shadow (make_skin.py lays it
                   over the desk)
  tog_<n>_<p>.png  each mini toggle in each of its three positions, as patches of whole screen pixels of the same view
  anchors.json     where every live part sits on the screen
  desk.png         (--desk) the butcher-block desk alone under the same lights, the background of the pedal page
  deck_*.png       (--deck) the hidden panel's knob, toggle and key, seen from above
All geometry, materials and lighting are original. Positions are in inches (face_geom.py). Same route as Howlz /
Junkz 0.2.0 and the desk of Prismz 0.1.1 (handbook pedal-3d-process.md, desk-and-margins.md). --dry prints where the
box lands on the screen and renders nothing.

The box: a matte black die-cast box with rounded corners, the print (face.png) on the top. Six knobs: a lighter violet
serrated ring with a dark violet dome, magenta to indigo (the white pointer is a live film strip in the skin). Four
mini toggles on knurled washers and hex nuts, three LED bezels, two footswitches (washer, hex nut, polished bezel, flat
light cap), jack nuts in the side walls, the two red dip banks standing out of the back wall.
"""
import json
import math
import sys
from pathlib import Path

import bmesh
import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
import face_geom as G  # noqa: E402

ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
DRAFT = "--draft" in ARGS
DESK = "--desk" in ARGS          # the desk alone (desk.png)
DECK = "--deck" in ARGS          # the hidden panel's parts
DRY = "--dry" in ARGS            # print the framing, render nothing
OUT = TOOLS / "chassis"
OUT.mkdir(exist_ok=True)
DESKDIR = TOOLS.parent / "build" / "desk"
SW, SH = 1280, 628


def arg(name, default):
    return float(next((a.split("=")[1] for a in ARGS if a.startswith("--%s=" % name)), default))


TILT = math.radians(arg("tilt", 11.0))
DIST = arg("dist", 19.75)
LENS = arg("lens", 70.0)
SHX = arg("shx", -0.2540)
SHY = arg("shy", -0.0080)
CAMX = arg("camx", 5.0)
KEY = arg("key", 1.0)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = "CYCLES"
scene.cycles.samples = int(next((a.split("=")[1] for a in ARGS if a.startswith("--samples=")), 32 if DRAFT else 220))
scene.cycles.use_denoising = True
prefs = bpy.context.preferences.addons["cycles"].preferences
for backend in () if "--cpu" in ARGS else ("OPTIX", "CUDA", "HIP", "METAL"):     # --cpu: when the GPU is busy
    try:
        prefs.compute_device_type = backend
        prefs.refresh_devices()
        if any(dev.type == backend for dev in prefs.devices):
            for dev in prefs.devices:
                dev.use = dev.type == backend
            scene.cycles.device = "GPU"
            break
    except (TypeError, RuntimeError):
        continue
scene.render.resolution_x, scene.render.resolution_y = SW, SH
scene.render.resolution_percentage = 100
scene.render.film_transparent = not DESK
scene.render.image_settings.color_mode = "RGB" if DESK else "RGBA"
scene.world = bpy.data.worlds.new("Soft studio")
scene.world.use_nodes = True
scene.world.node_tree.nodes["Background"].inputs[0].default_value = (0.42, 0.42, 0.44, 1)
scene.world.node_tree.nodes["Background"].inputs[1].default_value = 0.35
scene.view_settings.view_transform = "Standard"
scene.view_settings.look = "None"


def srgb(c):
    return tuple(((v / 255.0) / 12.92) if v / 255.0 <= 0.04045 else (((v / 255.0) + 0.055) / 1.055) ** 2.4 for v in c)


def material(name, color, metal=0.0, rough=0.4, coat=0.0, spec=0.5):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    p = m.node_tree.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = (*color, 1)
    p.inputs["Metallic"].default_value = metal
    p.inputs["Roughness"].default_value = rough
    p.inputs["Specular IOR Level"].default_value = spec
    if coat:
        p.inputs["Coat Weight"].default_value = coat
        p.inputs["Coat Roughness"].default_value = 0.07
    return m


def gradient_material(name, lo, hi, radius, dx, dy, rough, coat):
    """lo -> hi across a part, along the direction (dx, dy) in its own coordinates (the pedal's two-tone violet)."""
    m = material(name, srgb(lo), 0.0, rough, coat)
    nt = m.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    tc = nt.nodes.new("ShaderNodeTexCoord")
    dot = nt.nodes.new("ShaderNodeVectorMath")
    dot.operation = "DOT_PRODUCT"
    dot.inputs[1].default_value = (dx, dy, 0.0)
    rng = nt.nodes.new("ShaderNodeMapRange")
    rng.inputs["From Min"].default_value = -radius * 1.1
    rng.inputs["From Max"].default_value = radius * 1.1
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.inputs["A"].default_value = (*srgb(lo), 1)
    mix.inputs["B"].default_value = (*srgb(hi), 1)
    nt.links.new(tc.outputs["Object"], dot.inputs[0])
    nt.links.new(dot.outputs["Value"], rng.inputs["Value"])
    nt.links.new(rng.outputs["Result"], mix.inputs["Factor"])
    nt.links.new(mix.outputs["Result"], bsdf.inputs["Base Color"])
    return m


U = G.UNIT
H = G.PED_H
BODY = srgb((25, 24, 27))
chrome = material("Chrome", (0.86, 0.86, 0.87), 1.0, 0.09)
nickel = material("Satin nickel", (0.55, 0.55, 0.56), 1.0, 0.30)
brushed = material("Brushed cap", (0.78, 0.78, 0.80), 1.0, 0.34)
rubber = material("Black plastic", (0.010, 0.010, 0.012), 0.0, 0.45)
lens_off = material("Dark lens", srgb((52, 34, 36)), 0.0, 0.10, 0.8)
dip_red = material("Dip red", srgb((190, 34, 42)), 0.0, 0.32, 0.4)
dip_nub = material("Dip nub", srgb((236, 232, 230)), 0.0, 0.40)
RS = G.KNOB_R * U
RD = G.DOME_R * U
ring_violet = gradient_material("Violet ring", (112, 40, 146), (170, 112, 208), RS, -0.707, 0.707, 0.24, 0.8)
dome_violet = gradient_material("Violet dome", (52, 22, 110), (156, 36, 146), RD, -0.707, -0.707, 0.17, 0.9)


def finish(obj, name, mat, bevel=0.0, segments=4):
    obj.name = name
    obj.data.materials.append(mat)
    if bevel:
        mod = obj.modifiers.new("Rolled edge", "BEVEL")
        mod.width = bevel
        mod.segments = segments
        normal = obj.modifiers.new("Machined normals", "WEIGHTED_NORMAL")
        normal.keep_sharp = True
    return obj


def box(name, loc, dims, mat, bevel=0.035, segments=4):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    o = bpy.context.object
    o.dimensions = dims
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    return finish(o, name, mat, bevel, segments)


def cyl(name, loc, r, h, mat, rot=(0, 0, 0), bevel=0.012, n=96):
    bpy.ops.mesh.primitive_cylinder_add(vertices=n, radius=r, depth=h, location=loc, rotation=rot)
    o = bpy.context.object
    for f in o.data.polygons:
        f.use_smooth = len(f.vertices) == 4
    return finish(o, name, mat, bevel)


def lathe(name, x, y, z0, profile, mat, knurl=0, depth=0.0, seg=360):
    """A turned part from (z, r, knurl weight) rings; knurl > 0 cuts that many ribs where the weight is 1."""
    bm = bmesh.new()
    loops = []
    for z, r, kw in profile:
        loop = []
        for i in range(seg):
            a = i * math.tau / seg
            rr = r * (1.0 - depth * kw * (0.5 - 0.5 * math.cos(knurl * a))) if knurl else r
            loop.append(bm.verts.new((rr * math.cos(a), rr * math.sin(a), z)))
        loops.append(loop)
    for la, lb in zip(loops, loops[1:]):
        for i in range(seg):
            j = (i + 1) % seg
            bm.faces.new((la[i], la[j], lb[j], lb[i]))
    cap = bm.verts.new((0, 0, profile[-1][0] + 0.0006))
    for i in range(seg):
        bm.faces.new((loops[-1][i], loops[-1][(i + 1) % seg], cap))
    bm.faces.new(list(reversed(loops[0])))
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for f in me.polygons:
        f.use_smooth = True
    me.set_sharp_from_angle(angle=math.radians(38))
    o = bpy.data.objects.new(name, me)
    o.location = (x, y, z0)
    scene.collection.objects.link(o)
    me.materials.append(mat)
    return o


SKIRT_H = 0.215           # the ring's flat top above the face
DOME_Z0, DOME_H = 0.035, 0.050


def knob(x, y, z):
    """The pedal's knob: a serrated violet ring and the darker dome standing on it. Returns the two objects."""
    ring = [(0.0, RS * 0.975, 1), (0.02, RS, 1), (SKIRT_H * 0.70, RS, 1), (SKIRT_H, RS * 0.90, 1), (SKIRT_H, RD * 1.04, 0),
            (SKIRT_H - 0.012, RD * 1.0, 0)]
    a = lathe("Knob ring", x, y, z, ring, ring_violet, knurl=52, depth=0.055)
    prof = [(SKIRT_H - 0.02, RD, 0), (SKIRT_H + 0.012, RD, 0), (SKIRT_H + DOME_Z0 * 0.8, RD * 0.975, 0)]
    for i in range(1, 9):
        t = i / 8.0
        r = RD * 0.93 * math.cos(t * math.pi / 2)
        prof.append((SKIRT_H + DOME_Z0 + (DOME_H - DOME_Z0) * math.sin(t * math.pi / 2), max(r, 0.002), 0))
    b = lathe("Knob dome", x, y, z, prof, dome_violet)
    return [a, b]


def toggle_base(x, y, z, s):
    """Knurled ring nut, hex nut (points left and right), bushing with its dark mouth."""
    R = 22.0 * U * s
    lathe("Toggle washer", x, y, z, [(0.0, R, 1), (0.026, R, 1), (0.040, R * 0.86, 0)], nickel, knurl=40, depth=0.07)
    o = cyl("Toggle nut", (x, y, z + 0.060), R * 0.78, 0.048, chrome, bevel=0.008, n=6)
    o.rotation_euler = (0, 0, math.radians(30))
    cyl("Toggle bushing", (x, y, z + 0.105), R * 0.46, 0.050, chrome, bevel=0.012)
    cyl("Toggle mouth", (x, y, z + 0.131), R * 0.29, 0.005, rubber, bevel=0)


def bat(x, y, z, pos, s):
    """The chrome bat, leaning to the left (-1), upright (0) or to the right (1)."""
    ang = pos * math.radians(44)
    pivot = Vector((x, y, z + 0.105))
    d = Vector((math.sin(ang), 0, math.cos(ang)))
    rot = (0, ang, 0)
    a = cyl("Toggle bat", pivot + d * 0.130 * s, 0.045 * s, 0.26 * s, chrome, rot, 0.010, 40)
    b = cyl("Toggle bat root", pivot + d * 0.03, 0.060 * s, 0.05, chrome, rot, 0.014, 40)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=40, ring_count=20, radius=0.074 * s, location=pivot + d * 0.265 * s)
    c = finish(bpy.context.object, "Toggle ball", chrome)
    for f in c.data.polygons:
        f.use_smooth = True
    return [a, b, c]


def area(name, loc, power, color, size, height, aim=(0, 0, 1.0)):
    bpy.ops.object.light_add(type="AREA", location=loc)
    ob = bpy.context.object
    ob.name = name
    ob.rotation_euler = (Vector(aim) - ob.location).to_track_quat("-Z", "Y").to_euler()
    ob.data.energy = power
    ob.data.color = color
    ob.data.shape = "RECTANGLE"
    ob.data.size = size
    ob.data.size_y = height
    return ob


# ------------------------------------------------------------------------------------------------------------------
# --deck: the hidden panel's parts, from above (orthographic, a little tilt), on a shadow catcher
# ------------------------------------------------------------------------------------------------------------------
if DECK:
    RES = 320
    scene.render.resolution_x = scene.render.resolution_y = RES
    bpy.ops.mesh.primitive_plane_add(size=40, location=(0, 0, 0))
    bpy.context.object.is_shadow_catcher = True
    area("Key", (-4.0, 3.0, 6), 420, (1.0, 0.97, 0.92), 4, 4, (0, 0, 0))
    area("Fill", (1.5, -5, 4), 130, (1.0, 0.98, 0.95), 4, 3, (0, 0, 0))
    area("Rim", (4, 2, 3), 100, (0.86, 0.92, 1.0), 3, 3, (0, 0, 0))
    tilt = math.radians(11)
    bpy.ops.object.camera_add(location=(0, -math.sin(tilt) * 20, math.cos(tilt) * 20))
    cam = bpy.context.object
    cam.rotation_euler = (-cam.location).to_track_quat("-Z", "Y").to_euler()
    cam.data.type = "ORTHO"
    scene.camera = cam

    def shot(name, objs, scale):
        cam.data.ortho_scale = scale
        scene.render.filepath = str(OUT / name)
        bpy.ops.render.render(write_still=True)
        for o in objs:
            bpy.data.objects.remove(o, do_unlink=True)

    def made(fn):
        before = set(bpy.data.objects)
        fn()
        return [o for o in bpy.data.objects if o not in before]

    KSCALE = 96 * U                           # the knob's picture spans 96 face units
    shot("deck_knob.png", made(lambda: knob(0, 0, 0)), KSCALE)
    for i, pos in enumerate((-1, 0, 1)):
        shot("deck_tog_%d.png" % i, made(lambda: (toggle_base(0, 0, 0, 1.0), bat(0, 0, 0, pos, 1.0))), 66 * U)

    def key():
        R = 42 * U
        lathe("Key ring", 0, 0, 0.0, [(0.0, R * 0.96, 0), (0.05, R * 0.95, 0), (0.085, R * 0.88, 0), (0.085, R * 0.80, 0),
                                      (0.05, R * 0.77, 0)], chrome)
        lathe("Key cap", 0, 0, 0.0, [(0.02, R * 0.75, 0), (0.09, R * 0.74, 0), (0.115, R * 0.68, 0), (0.118, R * 0.40, 0)],
              material("Key face", srgb((26, 25, 30)), 0.0, 0.36, 0.3))

    shot("deck_key.png", made(key), 100 * U)
    print("deck parts rendered")
    sys.exit(0)

# ------------------------------------------------------------------------------------------------------------------
# the desk: an oiled butcher-block top (tools/desk_wood.py draws the colour and the relief). Under the pedal it is
# the shadow catcher; with --desk it is rendered by itself. The staves are drawn a little narrower than in the master
# texture (this camera is closer), so a stave is about 65 px on screen.
# ------------------------------------------------------------------------------------------------------------------
TABLE_W, TABLE_H, TABLE_CX = 18.0 * 0.74, 10.0 * 0.74, CAMX
wood = bpy.data.materials.new("Butcher block")
wood.use_nodes = True
wn = wood.node_tree
wb = wn.nodes["Principled BSDF"]
if DESK:
    wtc = wn.nodes.new("ShaderNodeTexCoord")
    wmp = wn.nodes.new("ShaderNodeMapping")
    wmp.inputs["Location"].default_value = (0.5 - TABLE_CX / TABLE_W, 0.5, 0)
    wmp.inputs["Scale"].default_value = (1.0 / TABLE_W, 1.0 / TABLE_H, 1)
    wcol = wn.nodes.new("ShaderNodeTexImage")
    wcol.image = bpy.data.images.load(str(DESKDIR / "desk_albedo.png"))
    wcol.interpolation = "Cubic"
    whgt = wn.nodes.new("ShaderNodeTexImage")
    whgt.image = bpy.data.images.load(str(DESKDIR / "desk_height.png"))
    whgt.image.colorspace_settings.name = "Non-Color"
    wbump = wn.nodes.new("ShaderNodeBump")
    wbump.inputs["Strength"].default_value = 0.22
    wbump.inputs["Distance"].default_value = 0.012
    wrough = wn.nodes.new("ShaderNodeMapRange")       # pores and seams stay matt, the sanded wood takes the oil
    wrough.inputs["To Min"].default_value = 0.68
    wrough.inputs["To Max"].default_value = 0.50
    wn.links.new(wtc.outputs["Object"], wmp.inputs["Vector"])
    wn.links.new(wmp.outputs["Vector"], wcol.inputs["Vector"])
    wn.links.new(wmp.outputs["Vector"], whgt.inputs["Vector"])
    wn.links.new(wcol.outputs["Color"], wb.inputs["Base Color"])
    wn.links.new(whgt.outputs["Color"], wbump.inputs["Height"])
    wn.links.new(wbump.outputs["Normal"], wb.inputs["Normal"])
    wn.links.new(whgt.outputs["Color"], wrough.inputs["Value"])
    wn.links.new(wrough.outputs["Result"], wb.inputs["Roughness"])
    wb.inputs["Coat Weight"].default_value = 0.10
    wb.inputs["Coat Roughness"].default_value = 0.34
else:
    wb.inputs["Base Color"].default_value = (*srgb((112, 80, 54)), 1)     # the wood's warm bounce on the walls
    wb.inputs["Roughness"].default_value = 0.6

bpy.ops.mesh.primitive_plane_add(size=80, location=(0, 0, 0))
catcher = bpy.context.object
catcher.name = "Desk"
catcher.data.materials.append(wood)
catcher.is_shadow_catcher = not DESK


# ------------------------------------------------------------------------------------------------------------------
# the pedal
# ------------------------------------------------------------------------------------------------------------------
def body_material():
    """Black powder coat; the face print projected straight down onto the top. The printed ink carries a little light
    of its own so white lettering on a black box stays crisp at screen size."""
    m = material("Black powder coat", BODY, 0.0, 0.46, 0.10, 0.32)
    nt = m.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Location"].default_value = (0.5, 0.5, 0)
    mp.inputs["Scale"].default_value = (1.0 / G.PED_W, 1.0 / G.PED_L, 1)
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(str(OUT / "face.png"))
    tex.extension = "EXTEND"
    tex.interpolation = "Cubic"
    ink = nt.nodes.new("ShaderNodeTexImage")
    ink.image = bpy.data.images.load(str(OUT / "face_ink.png"))
    ink.image.colorspace_settings.name = "Non-Color"
    ink.extension = "CLIP"
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    top = nt.nodes.new("ShaderNodeMapRange")
    top.inputs["From Min"].default_value = 0.55
    top.inputs["From Max"].default_value = 0.90
    mixc = nt.nodes.new("ShaderNodeMix")
    mixc.data_type = "RGBA"
    mixc.inputs["A"].default_value = (*BODY, 1)
    glow = nt.nodes.new("ShaderNodeMath")
    glow.operation = "MULTIPLY"
    glow2 = nt.nodes.new("ShaderNodeMath")
    glow2.operation = "MULTIPLY"
    glow2.inputs[1].default_value = 0.34
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    nt.links.new(mp.outputs["Vector"], tex.inputs["Vector"])
    nt.links.new(mp.outputs["Vector"], ink.inputs["Vector"])
    nt.links.new(geo.outputs["Normal"], sep.inputs["Vector"])
    nt.links.new(sep.outputs["Z"], top.inputs["Value"])
    nt.links.new(top.outputs["Result"], mixc.inputs["Factor"])
    nt.links.new(tex.outputs["Color"], mixc.inputs["B"])
    nt.links.new(mixc.outputs["Result"], bsdf.inputs["Base Color"])
    nt.links.new(ink.outputs["Color"], glow.inputs[0])
    nt.links.new(top.outputs["Result"], glow.inputs[1])
    nt.links.new(glow.outputs["Value"], glow2.inputs[0])
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Emission Color"])
    nt.links.new(glow2.outputs["Value"], bsdf.inputs["Emission Strength"])
    # the powder's fine grain
    nz = nt.nodes.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 70
    nz.inputs["Detail"].default_value = 1
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.16
    bump.inputs["Distance"].default_value = 0.008
    nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
    nt.links.new(nz.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return m


box("Die-cast box", (0, 0, H / 2), (G.PED_W, G.PED_L, H), body_material(), 0.19, 14)
box("Base plate", (0, 0, 0.012), (G.PED_W - 0.04, G.PED_L - 0.04, 0.05), rubber, 0.01)

knobs = {}
for name, (u, v) in G.KNOBS.items():
    x, y = G.model_xy(u, v)
    cyl("Pot washer", (x, y, H + 0.006), RS * 0.70, 0.012, nickel, bevel=0.003)
    knob(x, y, H + 0.008)
    knobs[name] = (x, y)

for name, (u, v, s) in G.TOGGLES.items():
    x, y = G.model_xy(u, v)
    toggle_base(x, y, H, s)

for name, (u, v) in G.LEDS.items():
    x, y = G.model_xy(u, v)
    R, r = G.BEZEL_R * U, G.LED_R * U
    lathe("LED bezel " + name, x, y, H, [(0.0, R, 0), (0.028, R * 0.97, 0), (0.052, R * 0.80, 0), (0.052, r * 1.22, 0),
                                         (0.022, r * 1.05, 0)], chrome)
    lathe("LED lens " + name, x, y, H, [(0.0, r, 0), (0.026, r, 0), (0.040, r * 0.72, 0), (0.046, r * 0.30, 0)], lens_off)

# footswitches: washer, hex nut with its points left and right, a dark gap, a polished bezel, a flat light cap
for name, (u, v) in G.STOMPS.items():
    x, y = G.model_xy(u, v)
    R = G.FS_R * U
    cyl("Switch washer", (x, y, H + 0.010), R, 0.020, nickel, bevel=0.005)
    o = cyl("Switch nut", (x, y, H + 0.050), R * 0.96, 0.066, chrome, bevel=0.012, n=6)
    o.rotation_euler = (0, 0, math.radians(30))
    cyl("Switch gap", (x, y, H + 0.087), R * 0.76, 0.010, rubber, bevel=0)
    lathe("Switch bezel", x, y, H + 0.08, [(0.0, R * 0.72, 0), (0.060, R * 0.71, 0), (0.078, R * 0.64, 0), (0.070, R * 0.56, 0),
                                           (0.040, R * 0.54, 0)], chrome)
    lathe("Switch cap", x, y, H + 0.08, [(0.0, R * 0.52, 0), (0.096, R * 0.52, 0), (0.112, R * 0.47, 0), (0.118, R * 0.30, 0),
                                         (0.121, R * 0.10, 0)], brushed)

# jack nuts in the side walls
for side in (-1, 1):
    for v in G.JACK_V:
        jy = G.model_xy(0, v)[1]
        px = side * G.PED_W / 2
        rot = (0, math.pi / 2, 0)
        cyl("Jack washer", (px + side * 0.004, jy, 0.52), 0.215, 0.012, rubber, rot, bevel=0.003)
        cyl("Jack nut", (px + side * 0.028, jy, 0.52), 0.196, 0.040, chrome, rot, bevel=0.010, n=6)
        cyl("Jack sleeve", (px + side * 0.066, jy, 0.52), 0.140, 0.044, nickel, rot, bevel=0.010)
        cyl("Jack bore", (px + side * 0.090, jy, 0.52), 0.085, 0.004, rubber, rot, bevel=0)

# the two red dip banks standing out of the back wall, eight switches each
for u0, u1 in G.DIPS_U:
    x0, x1 = G.model_xy(u0, 0)[0], G.model_xy(u1, 0)[0]
    yb = G.PED_L / 2
    box("Dip bank", ((x0 + x1) / 2, yb + 0.012, H - 0.16), (x1 - x0, 0.11, 0.24), dip_red, 0.020, 3)
    for k in range(8):
        sx = x0 + (x1 - x0) * (k + 0.5) / 8
        box("Dip switch", (sx, yb + 0.076, H - 0.10), (0.062, 0.05, 0.085), dip_nub, 0.008, 2)

area("Key softbox", (-7.5, 4.0, 12), 1500 * KEY, (1.0, 0.97, 0.92), 9, 7)
area("Front fill", (1.5, -11, 7.0), 420 * KEY, (1.0, 0.98, 0.95), 10, 3)
area("Right edge", (9, 1, 5.5), 560 * KEY, (0.86, 0.92, 1.0), 4, 6)
area("Back strip", (0, 11, 7.0), 520 * KEY, (1.0, 0.92, 0.82), 10, 1.2)

# camera: in front of and above the pedal and a little to its right (its right wall shows), framed on the left
target = Vector((CAMX, 0.0, H))
bpy.ops.object.camera_add(location=target + Vector((0, -math.sin(TILT) * DIST, math.cos(TILT) * DIST)))
cam = bpy.context.object
cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
cam.data.type = "PERSP"
cam.data.lens = LENS
cam.data.shift_x = SHX
cam.data.shift_y = SHY
scene.camera = cam
bpy.context.view_layer.update()


def pixel(pos):
    v = world_to_camera_view(scene, cam, Vector(pos))
    return [round(SW * v.x, 2), round(SH * (1 - v.y), 2)]


def face_px(u, v, z=H):
    return pixel((*G.model_xy(u, v), z))


layout = {"face_quad": [face_px(*p) for p in ((0, 0), (G.FW, 0), (G.FW, G.FH), (0, G.FH))]}
ztop = H + 0.008 + SKIRT_H + DOME_H
layout["knobs"] = {}
for name, (x, y) in knobs.items():
    layout["knobs"][name] = dict(c=pixel((x, y, ztop)), ex=pixel((x + RS, y, ztop)), ey=pixel((x, y + RS, ztop)),
                                 ez=pixel((x, y, ztop - RS)))
# the pointer's height over its run, in ring radii below the dome's top
layout["knob_shape"] = dict(dome_r=RD / RS, dome_drop=(DOME_H - DOME_Z0) / RS, edge_drop=DOME_H / RS)
layout["toggles"] = {}
for name, (u0, v0, u1, v1) in G.TOG_CELLS.items():
    pts = [face_px(u, v) for u in (u0, u1) for v in (v0, v1)]
    x0, y0 = math.floor(min(p[0] for p in pts)), math.floor(min(p[1] for p in pts))
    x1, y1 = math.ceil(max(p[0] for p in pts)), math.ceil(max(p[1] for p in pts))
    layout["toggles"][name] = [x0, y0, x1 - x0, y1 - y0]
layout["leds"] = {n: pixel((*G.model_xy(u, v), H + 0.046)) for n, (u, v) in G.LEDS.items()}
corners = [pixel((sx * G.PED_W / 2, sy * G.PED_L / 2, z)) for sx in (-1, 1) for sy in (-1, 1) for z in (0, H)]
layout["box"] = [min(c[0] for c in corners), min(c[1] for c in corners), max(c[0] for c in corners), max(c[1] for c in corners)]
print("BOX", layout["box"])
print("FACE", layout["face_quad"])
if DRY:
    sys.exit(0)

if DESK:
    for ob in scene.objects:
        if ob.type == "MESH" and ob is not catcher:
            ob.hide_render = True
    scene.render.filepath = str(OUT / ("desk_draft.png" if DRAFT else "desk.png"))
    bpy.ops.render.render(write_still=True)
    sys.exit(0)

if DRAFT:
    for name, (u, v, s) in G.TOGGLES.items():
        bat(*G.model_xy(u, v), H, -1 if name == "Tap Div" else 0, s)
    scene.render.filepath = str(OUT / "pedal_draft.png")
    bpy.ops.render.render(write_still=True)
    sys.exit(0)

(OUT / "anchors.json").write_text(json.dumps(layout, indent=1) + "\n")
scene.render.filepath = str(OUT / "pedal.png")
bpy.ops.render.render(write_still=True)

# each toggle in each position, as a patch of whole screen pixels that lines up with the plate
scene.render.use_border = True
scene.render.use_crop_to_border = True
for name, (u, v, s) in G.TOGGLES.items():
    x0, y0, pw, ph = layout["toggles"][name]
    scene.render.border_min_x = (x0 + 0.01) / SW
    scene.render.border_max_x = (x0 + pw + 0.01) / SW
    scene.render.border_min_y = (SH - y0 - ph + 0.01) / SH
    scene.render.border_max_y = (SH - y0 + 0.01) / SH
    for i, pos in enumerate((-1, 0, 1)):
        objs = bat(*G.model_xy(u, v), H, pos, s)
        scene.render.filepath = str(OUT / ("tog_%s_%d.png" % (name.lower().replace(" ", ""), i)))
        bpy.ops.render.render(write_still=True)
        for o in objs:
            bpy.data.objects.remove(o, do_unlink=True)
