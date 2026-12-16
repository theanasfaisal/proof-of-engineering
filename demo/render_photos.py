"""Renders the sample teams' photos. None of these aircraft exist, which is rather the point.

The results are kept in demo/photos, so this only has to run again when the pictures should change:

    python demo/build_records.py --codes
    blender -b -P demo/render_photos.py -- [names of single pictures]

The live codes in the pictures are real QR codes, and PoE reads them out of the finished pictures.
"""
import json
import math
import random
import sys
import time
from pathlib import Path

import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parent.parent
OUT, QR = ROOT / "demo" / "photos", ROOT / "demo" / "out" / "qr"
random.seed(4)


# ---------- materials ----------

def mat(name, color, rough=.5, metal=0.0, coat=0.0, build=None, emit=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    p = m.node_tree.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = (*color, 1)
    p.inputs["Roughness"].default_value = rough
    p.inputs["Metallic"].default_value = metal
    p.inputs["Coat Weight"].default_value = coat
    if emit:
        p.inputs["Emission Color"].default_value = (*color, 1)
        p.inputs["Emission Strength"].default_value = emit
    if build:
        build(m.node_tree, p)
    return m


def grain(dark, light, stretch, scale=6, bump=.12):
    def build(t, p):
        n = t.nodes
        coord, mp, noise, ramp, b = n.new("ShaderNodeTexCoord"), n.new("ShaderNodeMapping"), n.new("ShaderNodeTexNoise"), n.new("ShaderNodeValToRGB"), n.new("ShaderNodeBump")
        mp.inputs["Scale"].default_value = stretch
        noise.inputs["Scale"].default_value, noise.inputs["Detail"].default_value, noise.inputs["Distortion"].default_value = scale, 8, 1.1
        ramp.color_ramp.elements[0].position, ramp.color_ramp.elements[1].position = .3, .72
        ramp.color_ramp.elements[0].color, ramp.color_ramp.elements[1].color = (*dark, 1), (*light, 1)
        b.inputs["Strength"].default_value = bump
        t.links.new(coord.outputs["Object"], mp.inputs["Vector"])
        t.links.new(mp.outputs["Vector"], noise.inputs["Vector"])
        t.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
        t.links.new(ramp.outputs["Color"], p.inputs["Base Color"])
        t.links.new(noise.outputs["Fac"], b.inputs["Height"])
        t.links.new(b.outputs["Normal"], p.inputs["Normal"])
    return build


def speckle(amount, scale):
    def build(t, p):
        n = t.nodes
        noise, b = n.new("ShaderNodeTexNoise"), n.new("ShaderNodeBump")
        noise.inputs["Scale"].default_value, b.inputs["Strength"].default_value = scale, amount
        t.links.new(noise.outputs["Fac"], b.inputs["Height"])
        t.links.new(b.outputs["Normal"], p.inputs["Normal"])
    return build


def picture(path):
    def build(t, p):
        tex = t.nodes.new("ShaderNodeTexImage")
        tex.image, tex.interpolation = bpy.data.images.load(str(path)), "Closest"
        t.links.new(tex.outputs["Color"], p.inputs["Emission Color"])
        p.inputs["Emission Strength"].default_value = 1.0
        p.inputs["Base Color"].default_value = (0, 0, 0, 1)
    return build


M = {}


def materials():
    M.clear()
    M.update(
        bench=mat("bench", (.4, .26, .15), .55, build=grain((.23, .13, .065), (.47, .31, .18), (1.2, 14, 14))),
        balsa=mat("balsa", (.8, .65, .45), .75, build=grain((.62, .45, .27), (.84, .69, .48), (3, 60, 3), 9, .06)),
        ply=mat("ply", (.6, .43, .26), .65, build=grain((.45, .3, .17), (.68, .5, .32), (2, 30, 30), 5, .05)),
        carbon=mat("carbon", (.018, .018, .02), .32, coat=.5, build=speckle(.05, 700)), steel=mat("steel", (.62, .63, .65), .28, 1.0, build=speckle(.02, 300)),
        black=mat("black", (.02, .02, .022), .45), rubber=mat("rubber", (.03, .03, .03), .9), white=mat("white", (.75, .75, .73), .5), wall=mat("wall", (.44, .46, .45), .9, build=speckle(.1, 60)),
        gold=mat("gold", (.75, .5, .16), .35, 1.0), red=mat("red", (.6, .04, .03), .4), mattegreen=mat("mat", (.02, .13, .085), .7, build=speckle(.06, 500)),
        orange=mat("orange", (.95, .23, .02), .22, coat=.8, build=speckle(.04, 25)), blue=mat("blue", (.02, .12, .5), .22, coat=.8, build=speckle(.04, 25)),
        pearl=mat("pearl", (.85, .85, .86), .12, coat=1.0), tape=mat("tape", (.82, .76, .55), .7), glue=mat("glue", (.9, .9, .86), .35), screen=mat("off", (.01, .01, .012), .12, coat=1.0))


# ---------- shapes ----------

def put(o, m=None, loc=None, rot=None, bevel=0.0, smooth=False):
    if m:
        o.data.materials.append(m)
    if loc is not None:
        o.location = loc
    if rot is not None:
        o.rotation_euler = [math.radians(a) for a in rot]
    if bevel:
        b = o.modifiers.new("bevel", "BEVEL")
        b.width, b.segments = bevel, 3
    if smooth:
        for p in o.data.polygons:
            p.use_smooth = True
    return o


def box(size, m, loc, rot=(0, 0, 0), bevel=.001):
    bpy.ops.mesh.primitive_cube_add(size=1)
    o = bpy.context.object
    o.scale = size
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    return put(o, m, loc, rot, bevel)


def rod(r, length, m, loc, rot=(0, 0, 0), verts=32):
    bpy.ops.mesh.primitive_cylinder_add(radius=r, depth=length, vertices=verts)
    return put(bpy.context.object, m, loc, rot, min(r * .12, .001), True)


def mesh(verts, faces, m, smooth=True):
    me = bpy.data.meshes.new("m")
    me.from_pydata(verts, [], faces)
    o = bpy.data.objects.new("m", me)
    bpy.context.collection.objects.link(o)
    return put(o, m, smooth=smooth)


def foil(chord, thick=.13, n=40, camber=.03):
    pts = []
    for j in range(n):
        u = 2 * math.pi * j / n
        x = (1 + math.cos(u)) / 2
        z = 5 * thick * (.2969 * math.sqrt(x) - .126 * x - .3516 * x * x + .2843 * x ** 3 - .1036 * x ** 4)
        pts.append(((x - .3) * chord, (z if j <= n / 2 else -z) * chord + camber * chord * 4 * x * (1 - x)))
    return pts


def rib(chord, y, parent, holes=True):
    cu = bpy.data.curves.new("rib", "CURVE")
    cu.dimensions, cu.fill_mode, cu.extrude = "2D", "BOTH", .0015
    rings = [foil(chord)]
    if holes:
        for cx, r in ((-.12, .034), (.12, .038), (.3, .028), (.45, .018)):
            rings.append([(cx * chord + r * chord * math.cos(a), .03 * chord + r * chord * math.sin(a)) for a in [i * math.pi / 10 for i in range(20)]])
    for ring in rings:
        s = cu.splines.new("POLY")
        s.points.add(len(ring) - 1)
        for p, (x, z) in zip(s.points, ring):
            p.co = (x, z, 0, 1)
        s.use_cyclic_u = True
    o = bpy.data.objects.new("rib", cu)
    bpy.context.collection.objects.link(o)
    o.data.materials.append(M["balsa"])
    o.rotation_euler = (math.pi / 2, 0, 0)
    o.location = (0, y, 0)
    o.parent = parent
    return o


def empty(loc=(0, 0, 0), rot=(0, 0, 0)):
    o = bpy.data.objects.new("e", None)
    bpy.context.collection.objects.link(o)
    o.location, o.rotation_euler = loc, [math.radians(a) for a in rot]
    return o


def skin(span, chord, m, parent, ribs=8, y0=0.0, tip=.82):
    """A film-covered wing half: the film sinks a little between the ribs."""
    rows, per = [], 5
    for i in range(ribs * per + 1):
        k = i / (ribs * per)
        sag = 1 - .05 * math.sin(math.pi * (i % per) / per) ** 1.4
        c = chord * (1 if k < .7 else 1 - (1 - tip) * (k - .7) / .3)
        rows.append([(x, y0 + k * span, z * sag) for x, z in foil(c)])
    n = len(rows[0])
    faces = [(i * n + j, i * n + (j + 1) % n, (i + 1) * n + (j + 1) % n, (i + 1) * n + j) for i in range(len(rows) - 1) for j in range(n)]
    faces += [tuple(range(n)), tuple(reversed(range((len(rows) - 1) * n, len(rows) * n)))]
    o = mesh([v for r in rows for v in r], faces, m)
    o.parent = parent
    return o


def propeller(at, size, parent=None, turn=20):
    hub = empty(at)
    hub.rotation_euler = (math.radians(turn), 0, 0)
    for side in (1, -1):
        rows = []
        for i in range(14):
            k = i / 13
            c, tw = (.012 + .02 * math.sin(math.pi * min(1, k * .9 + .12))) * size / .35, math.radians(52 * (1 - k) ** 1.3 + 12)
            for dx, dz in ((-c, 0), (0, .0016), (c, 0), (0, -.0016)):
                rows.append((dx * math.sin(tw) * .9 + dz, side * (.01 + k * size / 2), dx * math.cos(tw)))
        faces = [(4 * i + j, 4 * i + (j + 1) % 4, 4 * i + 4 + (j + 1) % 4, 4 * i + 4 + j) for i in range(13) for j in range(4)]
        mesh(rows, faces, M["black"]).parent = hub
    s = rod(.011, .03, M["steel"], (0, 0, 0), (0, 90, 0))
    s.parent = hub
    if parent:
        hub.parent = parent
    return hub


def motor(loc, parent=None):
    o = empty(loc)
    for r, l, m, x in ((.025, .034, "black", 0), (.0252, .004, "gold", -.012), (.0205, .01, "steel", .022), (.004, .03, "steel", -.03)):
        p = rod(r, l, M[m], (x, 0, 0), (0, 90, 0))
        p.parent = o
    if parent:
        o.parent = parent
    return o


def aircraft(color, loc=(0, 0, 0), rot=(0, 0, 0), span=.75, chord=.28, low=False, scale=1.0):
    a = empty(loc, rot)
    a.scale = (scale,) * 3
    film = M[color]
    sections = [(-.30, .055, .05), (-.26, .085, .085), (-.12, .105, .12), (.18, .1, .115), (.36, .06, .075), (.82, .026, .03)]
    verts, n = [], 24
    for x, w, h in sections:
        for j in range(n):
            u = 2 * math.pi * j / n
            sq = lambda v: math.copysign(abs(v) ** .55, v)
            verts.append((x, sq(math.cos(u)) * w / 2, sq(math.sin(u)) * h / 2 + (.02 if x > .3 else 0)))
    faces = [(i * n + j, i * n + (j + 1) % n, (i + 1) * n + (j + 1) % n, (i + 1) * n + j) for i in range(len(sections) - 1) for j in range(n)] + [tuple(range(n)), tuple(reversed(range((len(sections) - 1) * n, len(sections) * n)))]
    mesh(verts, faces, film).parent = a
    w = empty((0, 0, -.045 if low else .068))
    w.parent = a
    skin(span, chord, film, w)
    flip = empty()
    flip.parent, flip.scale = w, (1, -1, 1)
    skin(span, chord, film, flip)
    for y in (-.03, .03):
        box((.3, .006, .004), M["carbon"], (-.02, y, .052 if not low else -.03)).parent = a
    box((.15, .5, .007), film, (.76, 0, .035), bevel=.003).parent = a
    fin = box((.16, .007, .19), film, (.765, 0, .125), bevel=.003)
    fin.parent = a
    motor((-.325, 0, 0), a)
    propeller((-.36, 0, 0), .355, a, 32)
    for y in (-.13, .13):
        r = rod(.0045, .2, M["carbon"], (-.1, y * .72, -.115), (38 if y > 0 else -38, 0, 0))
        r.parent = a
        wheel = rod(.037, .022, M["rubber"], (-.1, y * 1.12, -.185), (90, 0, 0))
        wheel.parent = a
        rod(.016, .024, M["white"], (-.1, y * 1.12, -.185), (90, 0, 0)).parent = a
    tw = rod(.016, .01, M["rubber"], (.8, 0, -.03), (90, 0, 0))
    tw.parent = a
    return a


def tablet(qr, loc, rot=(0, 0, 0), size=.15):
    """The live code, shown on a phone or tablet that stands in the picture."""
    t = empty(loc, rot)
    box((size * 1.12, .008, size * 1.3), M["black"], (0, 0, size * .65), bevel=.003).parent = t
    face = mesh([(-size / 2, -.0046, size * .15), (size / 2, -.0046, size * .15), (size / 2, -.0046, size * 1.15), (-size / 2, -.0046, size * 1.15)], [(0, 1, 2, 3)],
                mat("qr", (0, 0, 0), .2, build=picture(QR / qr)) if qr else M["screen"], False)
    uv = face.data.uv_layers.new()
    for i, c in enumerate(((0, 0), (1, 0), (1, 1), (0, 1))):
        uv.data[i].uv = c
    face.parent = t
    box((.05, .05, .004), M["black"], (0, .02, .002)).parent = t
    return t


def ruler(loc, rot=(0, 0, 0), length=.3):
    r = empty(loc, rot)
    box((length, .026, .0012), M["steel"], (0, 0, 0), bevel=.0002).parent = r
    for i in range(int(length * 1000) // 5 + 1):
        x = i * .005 - length / 2
        box((.0004, .010 if i % 2 == 0 else .006, .0002), M["black"], (x, .008 if i % 2 == 0 else .010, .0007), bevel=0).parent = r
    return r


def clutter(seed=1, wide=True):
    rnd = random.Random(seed)
    rod(.016, .085, M["glue"], (.62, .24, .0425))
    rod(.006, .03, M["red"], (.62, .24, .1))
    for i in range(9):
        rod(.0028, .014, M["steel"], (.4 + rnd.random() * .16, -.1 + rnd.random() * .14, .003), (90, 0, rnd.random() * 360), 12)
    rod(.0037, .17, M["red"], (-.55, -.17, .004), (90, 0, 62), 6)
    box((.13, .018, .012), M["gold"], (-.47, .22, .006), (0, 0, 24), .003)
    box((.055, .004, .010), M["steel"], (-.387, .257, .006), (0, 0, 24), .0005)
    rod(.045, .022, M["tape"], (.48, .33, .011))
    if wide:
        box((.2, .14, .09), M["black"], (-.72, .36, .045), (0, 0, 12), .006)
        box((.16, .02, .012), M["steel"], (-.72, .36, .105), (0, 0, 12), .003)


# ---------- rooms ----------

def clear():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    s = bpy.context.scene
    s.render.engine = "CYCLES"
    prefs = bpy.context.preferences.addons["cycles"].preferences
    for kind in ("OPTIX", "CUDA"):
        try:
            prefs.compute_device_type = kind
            prefs.get_devices()
            for d in prefs.devices:
                d.use = d.type == kind
            s.cycles.device = "GPU"
            break
        except Exception:
            continue
    s.cycles.samples, s.cycles.use_denoising = 160, True
    s.render.resolution_x, s.render.resolution_y = 1200, 800
    s.view_settings.look = "AgX - Medium High Contrast"
    s.world = bpy.data.worlds.new("w")
    s.world.use_nodes = True
    materials()
    return s


def light(kind, loc, power, size=.6, color=(1, 1, 1), at=(0, 0, 0)):
    d = bpy.data.lights.new("l", kind)
    d.energy, d.color = power, color
    if kind == "AREA":
        d.size = size
    o = bpy.data.objects.new("l", d)
    bpy.context.collection.objects.link(o)
    o.location = loc
    o.rotation_euler = (Vector(at) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()


def camera(loc, at, lens=35, stop=5.6, focus=None):
    c = bpy.data.cameras.new("c")
    c.lens, c.dof.use_dof, c.dof.aperture_fstop = lens, True, stop
    c.dof.focus_distance = (Vector(focus or at) - Vector(loc)).length
    o = bpy.data.objects.new("c", c)
    bpy.context.collection.objects.link(o)
    o.location = loc
    o.rotation_euler = (Vector(at) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    bpy.context.scene.camera = o


def workshop(warm=False, seed=1, wide=True):
    s = clear()
    s.world.node_tree.nodes["Background"].inputs[0].default_value = (.5, .56, .65, 1)
    s.world.node_tree.nodes["Background"].inputs[1].default_value = .32
    box((2.6, 1.15, .04), M["bench"], (0, .05, -.02), bevel=.004)
    box((6, .05, 3), M["wall"], (0, 1.5, .6), bevel=0)
    box((2.3, .22, .025), M["ply"], (.1, 1.36, .62))
    rnd = random.Random(seed + 10)
    for i in range(9):
        h = .1 + rnd.random() * .16
        box((.1 + rnd.random() * .1, .16, h), M[rnd.choice(["white", "blue", "black", "ply", "red", "steel", "tape"])], (-.85 + i * .23, 1.36, .633 + h / 2), (0, 0, rnd.random() * 10 - 5), .004)
    for i in range(7):
        rod(.006, .2 + rnd.random() * .14, M[rnd.choice(["steel", "red", "black", "gold"])], (-.7 + i * .22, 1.46, .3), (3, rnd.random() * 6 - 3, 0))
    box((.62, .46, .003), M["mattegreen"], (0, -.12, .0015), (0, 0, 2), .0004)
    light("AREA", (-.9, -.5, 1.9), 34, 1.1, (1, .93, .84) if not warm else (1, .8, .58))
    light("AREA", (1.9, -.9, 1.5), 22, .8, (.8, .9, 1))
    light("AREA", (.2, 1.0, 1.9), 12, .5, (1, .95, .9))
    clutter(seed, wide)
    return s


def field(seed=2):
    s = clear()
    t = s.world.node_tree
    sky = t.nodes.new("ShaderNodeTexSky")
    sky.sun_elevation, sky.sun_rotation, sky.sun_intensity = math.radians(27), math.radians(215), .35
    t.links.new(sky.outputs[0], t.nodes["Background"].inputs[0])
    t.nodes["Background"].inputs[1].default_value = .17
    bpy.ops.mesh.primitive_plane_add(size=60)
    put(bpy.context.object, mat("soil", (.07, .1, .025), .95, build=grain((.045, .075, .014), (.14, .16, .045), (1, 1, 1), 3, .3)), (0, 15, 0))
    blade = mesh([(-.003, 0, 0), (.003, 0, 0), (.0022, .004, .03), (-.0022, .004, .03), (0, .014, .055)], [(0, 1, 2, 3), (3, 2, 4)], mat("grass", (.12, .2, .035), .6), False)
    blade.location = (0, 0, -5)
    rnd = random.Random(seed)
    for i in range(60_000):
        y = -1.3 + 7 * rnd.random() ** 1.8
        x = (rnd.random() - .5) * (2.4 + (y + 1.3) * 1.5)
        o = blade.copy()
        bpy.context.collection.objects.link(o)
        g = .7 + rnd.random() * .9
        o.location, o.scale = (x, y, 0), (1.3, 1, g * .8)
        o.rotation_euler = (rnd.random() * .5 - .25, rnd.random() * .5 - .25, rnd.random() * 6.3)
    for i in range(46):         # a line of trees far away
        h = 1.6 + rnd.random() * 2.2
        bpy.ops.mesh.primitive_ico_sphere_add(radius=1, subdivisions=3)
        o = put(bpy.context.object, mat(f"tree{i}", (.03 + rnd.random() * .02, .06 + rnd.random() * .03, .02), 1), (-27 + i * 1.25, 33 + rnd.random() * 3, h * .42), smooth=True)
        o.scale = (1.1 + rnd.random(), 1, h * .6)
        d = o.modifiers.new("d", "DISPLACE")
        d.texture = bpy.data.textures.new("n", "CLOUDS")
        d.texture.noise_scale, d.strength = .5, .6
    light("SUN", (3, -5, 6), 3.2, color=(1, .93, .82), at=(0, 0, 0))
    return s


# ---------- the pictures ----------

def ribs(qr):
    workshop(seed=1)
    w = empty((.0, -.08, .03), (0, 0, 91))
    for i in range(12):
        rib(.28, -.5 + i * .09 + (.006 if i == 4 else 0), w)
    r = rod(.005, 1.15, M["carbon"], (-.0, 0, .008), (90, 0, 0))
    r.parent = w
    for i, (x, y, a) in enumerate(((.42, -.36, 12), (.5, -.33, 40))):
        o = rib(.28, 0, None)
        o.rotation_euler, o.location = (0, 0, math.radians(a)), (x, y, .003 + i * .003)
    ruler((-.28, -.4, .004), (0, 0, 6))
    tablet(qr, (-.56, .02, 0), (-14, 0, 14))
    camera((-.18, -1.28, .72), (-.03, -.06, .03), 33, 4)


def motor_stand(qr):
    workshop(seed=3)
    box((.34, .16, .018), M["ply"], (.02, -.08, .009))
    box((.018, .15, .2), M["ply"], (.02, -.08, .118))
    for y in (-.135, -.025):
        box((.09, .012, .09), M["ply"], (.07, y, .06), bevel=.002)
    motor((-.022, -.08, .16))
    propeller((-.06, -.08, .16), .355, turn=58)
    box((.1, .055, .03), M["blue"], (.3, -.2, .015), (0, 0, 18), .004)
    box((.06, .03, .002), mat("lcd", (.35, .6, .3), .3, emit=.5), (.3, -.2, .031), (0, 0, 18), 0)
    box((.14, .045, .04), M["orange"], (.36, .02, .02), (0, 0, -8), .005)
    for k, c in enumerate(("red", "black")):
        for i in range(12):
            a = i / 11
            rod(.0022, .03, M[c], (.05 + a * .26, -.08 - .10 * math.sin(a * 1.6) + k * .008, .02 + .05 * math.sin(math.pi * a)), (90, 0, 90 - 30 * a), 8)
    tablet(qr, (-.36, .04, 0), (-12, 0, 20))
    camera((-.34, -.94, .46), (-.02, -.06, .1), 34, 4)


def crack(qr):
    workshop(seed=5)
    for side, gap, tilt in ((1, .035, 4), (-1, .03, -3)):
        w = empty((side * gap, -.1, .03 + .004 * side), (0, side * 2, -90 * side + tilt))
        for i in range(5):
            rib(.28, .06 + i * .075, w)
        r = rod(.005, .42, M["carbon"], (0, .2, .008), (90, 0, 0))
        r.parent = w
        for k in range(6):
            s = rod(.0012, .022 + .006 * (k % 3), M["carbon"], (.0035 * math.cos(k), -.012, .008 + .0035 * math.sin(k)), (90 + 9 * math.sin(k * 2), 9 * math.cos(k * 3), 0), 6)
            s.parent = w
    rod(.0038, .062, M["steel"], (.005, -.235, .006), (0, 90, 8))
    tablet(qr, (-.35, .1, 0), (-14, 0, 16), .14)
    camera((.02, -.78, .5), (-.01, -.07, .03), 36, 4)


def wing(qr, color="orange", seed=1, off=False):
    workshop(seed=seed)
    a = empty((.04, -.12, .035), (0, 0, 88))
    skin(.75, .28, M[color], a, y0=-.62)
    b = empty((.02, .2, .04), (0, 0, 92))
    skin(.75, .28, M[color], b, y0=-.5)
    if qr or off:
        tablet(qr, (-.56, -.16, 0), (-14, 0, 24))
    camera(*((-.16, -1.3, .8), (0, .02, .02), 31, 4.5) if color == "orange" else ((.62, -1.15, .95), (.0, .03, .0), 33, 4.5))


def fuselage(qr):
    workshop(seed=7)
    f = empty((-.02, -.08, .07), (0, 0, 8))
    for i in range(8):
        x = -.3 + i * .085
        w, h = (.085, .1) if i < 5 else (.085 - .014 * (i - 4), .1 - .016 * (i - 4))
        for size, loc in (((.004, w, .014), (x, 0, h / 2)), ((.004, w, .014), (x, 0, -h / 2)), ((.004, .014, h), (x, w / 2, 0)), ((.004, .014, h), (x, -w / 2, 0))):
            box(size, M["ply"], loc, bevel=.0004).parent = f
    for y in (-1, 1):
        for z in (-1, 1):
            box((.46, .006, .006), M["balsa"], (-.085, y * .0425, z * .05), bevel=.0004).parent = f
    r = rod(.008, .62, M["carbon"], (.5, 0, 0), (0, 90, 0))
    r.parent = f
    for x in (-.02, .06):
        box((.023, .012, .024), M["black"], (x, .012, -.028), bevel=.002).parent = f
    motor((-.335, 0, 0), f)
    tablet(qr, (-.34, .16, 0), (-14, 0, 12))
    camera((-.42, -1.1, .6), (-.0, -.03, .05), 32, 4)


def assembled(qr, color="orange", low=False, seed=8):
    workshop(seed=seed, wide=False)
    aircraft(color, (.02, .08, .215), (0, -3, 108 if not low else 62), low=low)
    if qr:
        tablet(qr, (-.5, -.28, 0) if not low else (.3, -.42, 0), (-14, 0, 22 if not low else -12), .15)
    camera(*((-.8, -1.55, .98), (.0, .1, .12), 30, 6) if not low else ((.55, -1.6, .8), (.03, .08, .14), 31, 6))


def at_field(qr):
    field()
    aircraft("orange", (0, .5, .235), (0, -4, 118))
    tablet(qr, (-.5, -.18, .0), (-14, 0, 14), .2)
    camera((-.35, -1.75, .62), (-.02, .4, .2), 32, 7, focus=(-.3, 0, .15))


def joiner(qr):
    workshop(seed=11)
    ruler((.0, -.22, .0045), (0, 0, 2))
    rod(.0075, .11, M["steel"], (-.095, -.185, .0115), (0, 90, 2))
    rod(.005, .2, M["carbon"], (-.095, -.185, .0115), (0, 90, 2))
    o = rib(.28, 0, None)
    o.rotation_euler, o.location = (0, 0, math.radians(8)), (.16, -.06, .003)
    tablet(qr, (-.2, -.02, 0), (-16, 0, 10), .13)
    camera((-.04, -.62, .36), (-.03, -.13, .03), 38, 5)


def studio(_):
    """The picture that Team Halcyon hands in: a little too clean."""
    s = clear()
    s.world.node_tree.nodes["Background"].inputs[0].default_value = (.9, .93, 1, 1)
    s.world.node_tree.nodes["Background"].inputs[1].default_value = .7
    bpy.ops.mesh.primitive_plane_add(size=30)
    put(bpy.context.object, mat("floor", (.62, .65, .7), .35), (0, 0, 0))
    aircraft("pearl", (0, 0, .235), (0, -4, 128))
    light("AREA", (-1.6, -1.4, 2.6), 90, 1.6)
    light("AREA", (2.2, .6, 1.8), 60, 1.2, (.75, .86, 1))
    camera((-.62, -1.75, .78), (0, .02, .18), 34, 8)


def in_air(_):
    s = field(5)
    aircraft("pearl", (.4, 7.5, 3.4), (18, 8, 60), scale=1.0)
    camera((-.2, -1.2, 1.5), (.35, 7.5, 3.1), 70, 8)
    s.cycles.samples = 96


SHOTS = {"kestrel_ribs": ribs, "kestrel_motor": motor_stand, "kestrel_crack": crack, "kestrel_wing": wing, "kestrel_fuselage": fuselage, "kestrel_assembled": assembled, "kestrel_field": at_field, "kestrel_joiner": joiner,
         "meridian_wing": lambda q: wing(None, "blue", 13), "meridian_assembled": lambda q: assembled(q, "blue", True, 14), "halcyon_wing": lambda q: wing(None, off=True), "halcyon_aircraft": studio, "halcyon_flight": in_air}

wanted = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
timing = OUT / "timing.json"
took = json.loads(timing.read_text()) if timing.exists() else {}
for name, make in SHOTS.items():
    if wanted and name not in wanted:
        continue
    make(f"{name}.png" if (QR / f"{name}.png").exists() else None)
    bpy.context.scene.render.filepath = str(ROOT / "demo" / "out" / "renders" / f"{name}.png")
    t = time.time()
    bpy.ops.render.render(write_still=True)
    took[name] = round(time.time() - t, 1)
    print("RENDERED", name, took[name])
    timing.write_text(json.dumps(took, indent=1))
