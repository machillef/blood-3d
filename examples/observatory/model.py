"""Models every GLB of the observatory from scratch: blender -b --factory-startup -P examples/observatory/model.py

All shapes, colours and textures are made here by code. Blender's Z is up; the export turns it into Y.
"""
import math
import os
import random
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Euler, Matrix, Vector, noise

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "tools"))
from blender_export import export  # noqa: E402

TAU = math.tau


def linear(code):
    channels = [int(code[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    return [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]


def clear():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def material(name, color="#ffffff", rough=0.8, metal=0.0, glow=None, strength=1.0, image=None, painted=False):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*linear(color), 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if glow:
        b.inputs["Emission Color"].default_value = (*linear(glow), 1)
        b.inputs["Emission Strength"].default_value = strength
    if image is not None:
        t = m.node_tree.nodes.new("ShaderNodeTexImage")
        t.image = image
        m.node_tree.links.new(t.outputs["Color"], b.inputs["Base Color"])
    if painted:
        v = m.node_tree.nodes.new("ShaderNodeVertexColor")
        v.layer_name = "Col"
        m.node_tree.links.new(v.outputs["Color"], b.inputs["Base Color"])
    return m


def picture(name, pixels):
    """An image from an array of rows from bottom to top, with sRGB values from 0 to 1."""
    h, w, _ = pixels.shape
    img = bpy.data.images.new(name, w, h)
    img.pixels = np.concatenate([pixels.clip(0, 1), np.ones((h, w, 1))], axis=2).ravel().tolist()
    img.pack()
    return img


def smooth_noise(w, h, cells_x, cells_y, seed):
    """Noise that repeats at the edges."""
    grid = np.random.default_rng(seed).random((cells_y, cells_x))
    y, x = np.mgrid[0:h, 0:w]
    fx, fy = x / w * cells_x, y / h * cells_y
    ix, iy = fx.astype(int), fy.astype(int)
    tx, ty = fx - ix, fy - iy
    tx, ty = tx * tx * (3 - 2 * tx), ty * ty * (3 - 2 * ty)
    at = lambda a, b: grid[b % cells_y, a % cells_x]
    return (at(ix, iy) * (1 - tx) + at(ix + 1, iy) * tx) * (1 - ty) + (at(ix, iy + 1) * (1 - tx) + at(ix + 1, iy + 1) * tx) * ty


def wood(name, dark, light, planks=4):
    n = 256
    grain = 0.55 * smooth_noise(n, n, 6, 64, 1) + 0.3 * smooth_noise(n, n, 12, 128, 2) + 0.15 * smooth_noise(n, n, 3, 9, 3)
    row = (np.arange(n) * planks // n)[:, None]
    tone = np.random.default_rng(5).random(planks)[row] * 0.35
    t = (grain * 0.8 + tone - 0.1)[..., None]
    rgb = lambda c: np.array([int(c[i : i + 2], 16) / 255 for i in (1, 3, 5)])
    px = rgb(dark) * (1 - t) + rgb(light) * t
    seam = np.minimum(np.arange(n) * planks % n, n - np.arange(n) * planks % n) < 6
    px[seam] *= 0.45
    return picture(name, px)


def copper():
    """Overlapping copper plates with green where rain runs."""
    n = 256
    rows, cols = 8, 16
    y, x = np.mgrid[0:n, 0:n]
    row = y * rows // n
    u = (x * cols / n + row % 2 * 0.5) % 1
    v = y * rows / n % 1
    green = np.clip(smooth_noise(n, n, 10, 6, 7) * 1.5 - 0.35 + (1 - v) * 0.3, 0, 1)[..., None]
    base = np.array([0.74, 0.44, 0.29]) * (0.86 + 0.24 * smooth_noise(n, n, cols, rows, 8))[..., None]
    px = base * (1 - green) + np.array([0.36, 0.62, 0.55]) * green
    edge = (np.minimum(u, 1 - u) < 0.04) | (v < 0.07)
    px[edge] *= 0.6
    return picture("copper", px)


class Build:
    """Collects simple solids into one mesh with several materials."""

    def __init__(self, *materials):
        self.bm = bmesh.new()
        self.uv = self.bm.loops.layers.uv.new("UVMap")
        self.materials = list(materials)

    def take(self, faces, mat, smooth):
        for f in faces:
            f.material_index = self.materials.index(mat)
            f.smooth = smooth

    def box(self, mat, size, at, turn=(0, 0, 0), bevel=0.015):
        part = bmesh.new()
        bmesh.ops.create_cube(part, size=1)
        bmesh.ops.scale(part, vec=size, verts=part.verts)
        if bevel:
            bmesh.ops.bevel(part, geom=part.edges[:], offset=min(bevel, min(size) * 0.45), segments=2, affect="EDGES", profile=0.6)
        self.join(part, mat, Matrix.LocRotScale(at, Euler(turn), None), True)

    def spin(self, mat, profile, at=(0, 0, 0), turn=(0, 0, 0), steps=48, sweep=TAU, repeat=(1, 1), smooth=True):
        """Turns (radius, height) points around Z."""
        part = bmesh.new()
        uv = part.loops.layers.uv.new("UVMap")
        closed = abs(sweep - TAU) < 1e-6
        length = [0.0]
        for a, b in zip(profile, profile[1:]):
            length.append(length[-1] + math.dist(a, b))
        rings = [[part.verts.new((r * math.cos(k / steps * sweep), r * math.sin(k / steps * sweep), z)) for k in range(steps + 1)] for r, z in profile]
        for i in range(len(profile) - 1):
            for k in range(steps):
                quad = [(i, k), (i, k + 1), (i + 1, k + 1), (i + 1, k)]
                if profile[i][0] < 1e-6:
                    quad.pop(1)
                if profile[i + 1][0] < 1e-6:
                    quad.pop()
                f = part.faces.new([rings[a][b] for a, b in quad])
                for loop, (a, b) in zip(f.loops, quad):
                    loop[uv].uv = (b / steps * repeat[0], length[a] / max(length[-1], 1e-6) * repeat[1])
        if closed:
            bmesh.ops.remove_doubles(part, verts=part.verts, dist=1e-5)
        self.join(part, mat, Matrix.LocRotScale(at, Euler(turn), None), smooth)

    def rod(self, mat, a, b, r, r2=None, steps=16):
        a, b = Vector(a), Vector(b)
        r2 = r if r2 is None else r2
        length = (b - a).length
        c = min(r, r2, length) * 0.25
        turn = (b - a).to_track_quat("Z", "Y").to_euler()
        self.spin(mat, [(0, 0), (r - c, 0), (r, c), (r2, length - c), (r2 - c, length), (0, length)], a, turn, steps)

    def join(self, part, mat, matrix, smooth):
        part.transform(matrix)
        me = bpy.data.meshes.new("part")
        part.to_mesh(me)
        part.free()
        before = len(self.bm.faces)
        self.bm.from_mesh(me)
        bpy.data.meshes.remove(me)
        self.bm.faces.ensure_lookup_table()
        self.take(self.bm.faces[before:], mat, smooth)

    def done(self, name, angle=40):
        bmesh.ops.recalc_face_normals(self.bm, faces=self.bm.faces)
        me = bpy.data.meshes.new(name)
        self.bm.to_mesh(me)
        self.bm.free()
        for m in self.materials:
            me.materials.append(m)
        ob = bpy.data.objects.new(name, me)
        bpy.context.scene.collection.objects.link(ob)
        if angle:
            me.set_sharp_from_angle(angle=math.radians(angle))
        return ob


def save(name):
    export(os.path.join(HERE, "art", name + ".glb"))


def ease(a, b, x):
    t = min(max((x - a) / (b - a), 0), 1)
    return t * t * (3 - 2 * t)


RIM = 4.0
POND = Vector((1.75, -1.75))
HILL = Vector((-0.55, 0.75))


def ground(x, y):
    """Height of the land."""
    p = Vector((x, y))
    h = 0.16 + 0.10 * noise.noise((x * 0.55, y * 0.55, 3.1)) + 0.035 * noise.noise((x * 1.7, y * 1.7, 8.2))
    top = 0.62
    h = h + (top - h) * (1 - ease(1.45, 2.75, (p - HILL).length))
    bay = (p - POND).length + 0.18 * noise.noise((x * 1.1, y * 1.1, 5.0))
    return h - 0.36 * (1 - ease(0.65, 1.3, bay))


WALK = [Vector(p) for p in [(-0.35, -0.72), (-0.3, -1.35), (-0.62, -2.05), (-0.45, -2.75), (0.0, -3.35), (0.15, -4.1)]]


def off_path(p):
    best = 9
    for a, b in zip(WALK, WALK[1:]):
        t = min(max((p - a).dot(b - a) / (b - a).length_squared, 0), 1)
        best = min(best, (a + (b - a) * t - p).length)
    return best


def land():
    clear()
    soil = material("land", rough=0.95, painted=True)
    bm = bmesh.new()
    col = bm.loops.layers.float_color.new("Col")
    rings, steps = 92, 240
    verts = [[bm.verts.new((0, 0, ground(0, 0)))]]
    for i in range(1, rings + 1):
        r = RIM * i / rings
        verts.append([bm.verts.new((r * math.cos(k / steps * TAU), r * math.sin(k / steps * TAU), ground(r * math.cos(k / steps * TAU), r * math.sin(k / steps * TAU)))) for k in range(steps)])
    # A cut edge of earth below the grass.
    for drop, out in [(0.03, 0.015), (0.10, 0.0), (0.6, -0.02)]:
        verts.append([bm.verts.new((v.co.x * (1 + out / RIM), v.co.y * (1 + out / RIM), v.co.z - drop if drop < 0.5 else -0.415)) for v in verts[rings]])
    for k in range(steps):
        bm.faces.new((verts[0][0], verts[1][k], verts[1][(k + 1) % steps]))
        for i in range(1, len(verts) - 1):
            bm.faces.new((verts[i][k], verts[i + 1][k], verts[i + 1][(k + 1) % steps], verts[i][(k + 1) % steps]))
    grass, dry, moss, dirt, sand, earth, deep = (Vector(linear(c)) for c in ("#7fa650", "#b5b45e", "#567f42", "#c9a679", "#dcc797", "#6d4a35", "#1d5663"))
    layer = {v: i for i, ring in enumerate(verts) for v in ring}
    for f in bm.faces:
        f.smooth = True
        for l in f.loops:
            x, y, z = l.vert.co
            p = Vector((x, y))
            t = 0.5 + 0.5 * noise.noise((x * 0.9, y * 0.9, 1.0))
            c = grass.lerp(dry, ease(0.45, 0.85, t)).lerp(moss, 1 - ease(0.2, 0.5, t))
            fine = noise.noise((x * 7, y * 7, 2.0))
            c = c * (1 + 0.10 * fine)
            wobble = off_path(p) + 0.07 * noise.noise((x * 3.2, y * 3.2, 4.0))
            c = c.lerp(dirt * (1 + 0.12 * fine), 1 - ease(0.235, 0.275, wobble))
            if (p - POND).length < 1.6:
                # Sand a hand above the water all the way round, and darker with depth below it.
                c = c.lerp(sand * (1 + 0.08 * fine), 1 - ease(0.055, 0.085, z + 0.012 * noise.noise((x * 5, y * 5, 6.0))))
                c = c.lerp(deep, ease(0.03, 0.17, -z))
            if layer[l.vert] >= rings:
                c = moss * 0.75
            if layer[l.vert] > rings + 1:
                c = earth * (0.85 + 0.3 * noise.noise((x * 3, y * 3, z * 9)))
            l[col] = (*c, 1)
    me = bpy.data.meshes.new("land")
    bm.to_mesh(me)
    me.materials.append(soil)
    me.color_attributes.active_color = me.color_attributes["Col"]
    me.set_sharp_from_angle(angle=math.radians(38))
    bpy.context.scene.collection.objects.link(bpy.data.objects.new("land", me))
    save("land")


def plinth():
    clear()
    b = Build(m := material("walnut", rough=0.6, image=wood("walnut", "#3d2417", "#8b5a38", 1)), brass := material("brass", "#d9a84e", 0.28, 1.0))
    r = RIM + 0.09
    b.spin(m, [(0, -0.42), (r + 0.02, -0.42), (r + 0.1, -0.40), (r + 0.12, -0.34), (r + 0.1, -0.28), (r + 0.02, -0.25), (r, -0.21), (r, -0.02), (r - 0.02, 0.0), (r - 0.11, 0.0), (r - 0.12, -0.05)], steps=128, repeat=(9, 1))
    # A nameplate bent around the front, with a raised edge.
    wide = 1.5 / r
    for out, low, high in [(0.012, -0.19, -0.04), (0.02, -0.19, -0.178), (0.02, -0.052, -0.04)]:
        b.spin(brass, [(r - 0.01, low), (r + out, low), (r + out, high), (r - 0.01, high)], turn=(0, 0, -math.pi / 2 - wide / 2), steps=24, sweep=wide, smooth=False)
    for a in (-wide / 2, wide / 2):
        b.box(brass, (0.014, 0.04, 0.15), (r * math.sin(a), -r * math.cos(a), -0.115), (0, 0, a), 0.004)
    b.done("plinth")
    words = bpy.data.curves.new("words", "FONT")
    words.body, words.size, words.extrude, words.resolution_u = "THE LITTLE OBSERVATORY", 0.092, 0.003, 3
    words.align_x, words.align_y, words.space_character = "CENTER", "CENTER", 1.08
    words.materials.append(material("engraving", "#3a2614", 0.6))
    flat = bpy.data.objects.new("flat", words)
    me = bpy.data.meshes.new_from_object(flat)
    bpy.data.objects.remove(flat)
    for v in me.vertices:
        a, out = v.co.x / r, r + 0.013 + v.co.z
        v.co = (out * math.sin(a), -out * math.cos(a), v.co.y - 0.115)
    bpy.context.scene.collection.objects.link(bpy.data.objects.new("words", me))
    save("plinth")


def tower():
    clear()
    plaster, stone, plank, trim, glass, brass, dark = (
        material("plaster", "#e6d8c0", 0.9), material("stone", "#8f8a86", 0.9), material("planks", rough=0.7, image=wood("planks", "#5a3a26", "#a9744a")),
        material("trim", "#4d3426", 0.7), material("window", "#7a4a18", 0.35, glow="#ff9a2a", strength=1.25), material("brass", "#d9a84e", 0.28, 1.0), material("shade", "#2b2320", 0.8))
    mortar = material("mortar", "#6b6560", 0.95)
    b = Build(plaster, stone, plank, trim, glass, brass, dark, mortar)
    rnd = random.Random(4)
    b.spin(plaster, [(0, 0), (1.02, 0), (1.0, 0.3), (0.93, 1.5), (0.92, 1.62), (0, 1.62)], steps=64)
    # Rough stones around the foot, in a bed of mortar.
    b.spin(mortar, [(1.0, -0.04), (1.055, -0.04), (1.045, 0.36), (1.03, 0.375), (0.98, 0.375)], steps=64)
    for side in (-1, 1):
        for row in range(3):
            wide = 0.15 if row % 2 else 0.11
            b.box(stone, (wide, 0.14, 0.127), (side * (0.285 + wide / 2), -1.015, 0.045 + row * 0.13), (0, 0, side * 0.3), 0.022)
    for row in range(3):
        n = 26 - row
        for k in range(n):
            a = (k + row * 0.5 + rnd.uniform(-0.12, 0.12)) / n * TAU
            if row < 3 and abs((a + TAU / 4 + math.pi) % TAU - math.pi) < 0.42:
                continue
            r = 1.02 - row * 0.012
            b.box(stone, (0.12, TAU * r / n * 0.965, 0.127), (r * math.cos(a), r * math.sin(a), 0.045 + row * 0.13), (rnd.uniform(-0.05, 0.05), rnd.uniform(-0.05, 0.05), a), 0.028)
    # The gallery, its brackets and its rail.
    b.spin(plank, [(0.9, 1.6), (1.32, 1.6), (1.34, 1.62), (1.34, 1.68), (1.32, 1.7), (0.9, 1.7)], steps=64, repeat=(10, 1))
    for k in range(12):
        a = (k + 0.5) / 12 * TAU
        c, s = math.cos(a), math.sin(a)
        b.rod(trim, (0.94 * c, 0.94 * s, 1.28), (1.24 * c, 1.24 * s, 1.6), 0.028)
    for k in range(24):
        a = k / 24 * TAU
        c, s = math.cos(a), math.sin(a)
        b.rod(trim, (1.28 * c, 1.28 * s, 1.7), (1.28 * c, 1.28 * s, 2.0), 0.014, steps=8)
    ring = [(1.28 + 0.026 * math.cos(t / 10 * TAU), 2.01 + 0.026 * math.sin(t / 10 * TAU)) for t in range(11)]
    b.spin(brass, ring, steps=64)
    # The drum under the dome.
    b.spin(plaster, [(0.86, 1.7), (0.86, 2.02), (0.9, 2.04), (0.9, 2.1), (0.8, 2.1)], steps=64)
    b.spin(trim, [(0.885, 1.7), (0.885, 1.77), (0.86, 1.78)], steps=64)
    # Door, step and small roof, towards -Y.
    b.box(trim, (0.56, 0.1, 0.94), (0, -0.985, 0.47), bevel=0.02)
    b.box(plank, (0.44, 0.1, 0.84), (0, -1.005, 0.44), bevel=0.01)
    b.box(glass, (0.15, 0.1, 0.15), (0, -1.012, 0.66), (0, math.pi / 4, 0), 0.01)
    b.spin(brass, [(0, -0.022), (0.02, -0.012), (0.022, 0), (0.02, 0.012), (0, 0.022)], (0.15, -1.07, 0.42), steps=12)
    b.box(stone, (0.74, 0.36, 0.09), (0, -1.16, 0.0), bevel=0.03)
    for side in (-1, 1):
        b.box(plank, (0.44, 0.42, 0.035), (side * 0.185, -1.09, 1.07), (0, side * 0.5, 0), 0.01)
        b.rod(trim, (side * 0.27, -0.97, 0.78), (side * 0.27, -1.24, 0.99), 0.02)
    # Round and tall windows.
    for a in (0.42, 2.6, 4.0 + 1.55):
        turn = a
        c, s = math.cos(a), math.sin(a)
        r = 0.955
        b.box(trim, (0.09, 0.36, 0.52), (r * c, r * s, 0.92), (0, 0, turn), 0.02)
        b.box(glass, (0.1, 0.27, 0.43), ((r + 0.004) * c, (r + 0.004) * s, 0.92), (0, 0, turn), 0.008)
        b.box(trim, (0.11, 0.025, 0.43), ((r + 0.006) * c, (r + 0.006) * s, 0.92), (0, 0, turn), 0.004)
        b.box(trim, (0.11, 0.27, 0.025), ((r + 0.006) * c, (r + 0.006) * s, 0.94), (0, 0, turn), 0.004)
        b.box(stone, (0.16, 0.44, 0.05), ((r + 0.02) * c, (r + 0.02) * s, 0.64), (0, 0, turn), 0.015)
    # Brass portholes in the drum.
    for k in range(8):
        a = (k + 0.5) / 8 * TAU
        c, s = math.cos(a), math.sin(a)
        b.spin(brass, [(0.055, 0), (0.075, 0), (0.075, 0.03), (0.055, 0.03)], (0.85 * c, 0.85 * s, 1.9), (0, math.pi / 2, a), 24)
        b.spin(glass, [(0, 0), (0.06, 0), (0.06, 0.02), (0, 0.022)], (0.85 * c, 0.85 * s, 1.9), (0, math.pi / 2, a), 24)
    b.done("tower")
    save("tower")


def dome():
    """Turns on its own, so it is a separate file. The slit and the telescope look towards -Y."""
    clear()
    plates, brass, dark, white, lens = material("copper", rough=0.42, metal=0.75, image=copper()), material("brass", "#d9a84e", 0.26, 1.0), material("inside", "#4a3226", 0.9, glow="#ff9a4a", strength=0.12), material("tube", "#f1ead9", 0.35), material("lens", "#22344a", 0.05, 0.5)
    b = Build(plates, brass, dark, white, lens)
    r = 0.9
    gap = 0.30
    # A shell with a slit: turn less than all the way round, then set the open part to the front.
    arc = [(r * math.cos(t), r * math.sin(t)) for t in np.linspace(0, math.pi / 2, 20)]
    inner = [((r - 0.05) * math.cos(t), (r - 0.05) * math.sin(t)) for t in np.linspace(math.pi / 2, 0, 20)]
    b.spin(plates, arc[:-1] + [(0.02, r)], (0, 0, 0), (0, 0, -math.pi / 2 + gap), 56, TAU - gap * 2, (3, 1.6))
    b.spin(dark, inner, (0, 0, 0), (0, 0, -math.pi / 2 + gap), 56, TAU - gap * 2)
    for side in (-1, 1):
        a = -math.pi / 2 + side * gap
        points = [Vector(((r + 0.012) * math.cos(t) * math.cos(a), (r + 0.012) * math.cos(t) * math.sin(a), (r + 0.012) * math.sin(t))) for t in np.linspace(0.0, math.pi / 2 - 0.02, 14)]
        for p, q in zip(points, points[1:]):
            b.rod(brass, p, q + (q - p) * 0.12, 0.024, steps=10)
    b.spin(brass, [(r - 0.06, -0.03), (r + 0.035, -0.03), (r + 0.045, 0.0), (r + 0.035, 0.05), (r - 0.06, 0.05)], steps=64)
    b.spin(brass, [(0, r - 0.02), (0.1, r - 0.01), (0.09, r + 0.03), (0.03, r + 0.05), (0.022, r + 0.12), (0.05, r + 0.15), (0.05, r + 0.19), (0, r + 0.23)], steps=24)
    # The telescope.
    aim = Vector((0, -math.cos(0.72), math.sin(0.72)))
    at = Vector((0, 0.05, 0.16))
    b.rod(white, at, at + aim * 1.16, 0.135, 0.15, 32)
    for t, w, l in [(0.2, 0.158, 0.05), (0.72, 0.162, 0.04), (1.1, 0.178, 0.12)]:
        b.rod(brass, at + aim * t, at + aim * (t + l), w, w, 32)
    b.rod(lens, at + aim * 1.18, at + aim * 1.222, 0.14, 0.14, 32)
    b.rod(brass, at + aim * 0.25 + Vector((0.2, 0, 0.05)), at + aim * 0.95 + Vector((0.2, 0, 0.05)), 0.035, 0.045, 20)
    b.rod(dark, (0, 0.02, -0.05), at + aim * 0.35, 0.1, 0.08)
    b.done("dome")
    save("dome")


def pine(name, tiers, height, width, seed, colors):
    clear()
    bark, leaf = material("bark", "#6b4a34", 0.9), material("needles", rough=0.85, painted=True)
    b = Build(bark, leaf)
    b.spin(bark, [(0, 0), (0.1, 0), (0.065, 0.12), (0.05, height * 0.6), (0, height * 0.6)], steps=12)
    rnd = random.Random(seed)
    base, tip = (Vector(linear(c)) for c in colors)
    parts = []
    for i in range(tiers):
        t = i / tiers
        z = 0.24 + (height - 0.24) * t * 0.88
        r = width * (1 - t) ** 0.8 + 0.09
        tall = (height - z) * 0.55 + 0.12 if i < tiers - 1 else height - z
        steps, lobes, start = 40, 9 - i, rnd.random() * TAU
        part = bmesh.new()
        rings = []
        for q, sink in [(0.0, 0.10), (0.45, 0.06), (0.82, -0.02), (1.0, -0.13), (0.86, -0.10), (0.0, 0.04)]:
            ring = []
            for k in range(steps):
                a = k / steps * TAU
                wave = 0.5 + 0.5 * math.cos(a * lobes + start)
                rr = r * q * (1 - 0.16 * (1 - wave) * q)
                top = tall * (1 - q) ** 1.15 if len(rings) < 4 else 0
                ring.append(part.verts.new((rr * math.cos(a), rr * math.sin(a), z + top + sink * r - 0.07 * wave * q * q + (0 if len(rings) < 4 else -0.02))))
            rings.append(ring)
        for x, y in zip(rings, rings[1:]):
            for k in range(steps):
                part.faces.new((x[k], y[k], y[(k + 1) % steps], x[(k + 1) % steps]))
        bmesh.ops.remove_doubles(part, verts=part.verts, dist=1e-5)
        parts.append(part)
        b.join(part, leaf, Matrix.Rotation(rnd.uniform(-0.05, 0.05), 4, "X"), True)
    ob = b.done(name, 60)
    me = ob.data
    col = me.color_attributes.new("Col", "FLOAT_COLOR", "CORNER")
    me.color_attributes.active_color = col
    for l in me.loops:
        v = me.vertices[l.vertex_index].co
        t = min(math.hypot(v.x, v.y) / width, 1) * 0.55 + v.z / height * 0.45
        c = base.lerp(tip, ease(0.15, 0.9, t)) * (1 + 0.12 * noise.noise(v * 9))
        col.data[l.index].color = (*c, 1)
    save(name)


def rock():
    clear()
    m = material("rock", "#918d8b", 0.92)
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=3, radius=0.5)
    for v in bm.verts:
        d = v.co.normalized()
        n = noise.noise(d * 1.6 + Vector((5, 1, 2))) * 0.32 + noise.noise(d * 4.0) * 0.07
        v.co = d * (0.5 + n * 0.5)
        v.co.z = v.co.z * 0.75 + 0.2
    bmesh.ops.dissolve_limit(bm, angle_limit=math.radians(13), verts=bm.verts, edges=bm.edges)
    bmesh.ops.bevel(bm, geom=bm.edges[:], offset=0.012, segments=1, affect="EDGES")
    bmesh.ops.triangulate(bm, faces=bm.faces)
    me = bpy.data.meshes.new("rock")
    bm.to_mesh(me)
    me.materials.append(m)
    bpy.context.scene.collection.objects.link(bpy.data.objects.new("rock", me))
    save("rock")


def lantern():
    clear()
    iron, glass = material("iron", "#39393f", 0.5, 0.6), material("flame", "#ffd38a", 0.4, glow="#ffb040", strength=7)
    b = Build(iron, glass)
    b.spin(iron, [(0, 0), (0.1, 0), (0.1, 0.03), (0.05, 0.07), (0.03, 0.12), (0.024, 1.05), (0.035, 1.08), (0, 1.1)], steps=20)
    b.rod(iron, (0, 0, 1.02), (0.3, 0, 1.12), 0.016)
    b.rod(iron, (0, 0, 0.84), (0.2, 0, 1.08), 0.012)
    b.rod(iron, (0.28, 0, 1.115), (0.28, 0, 1.03), 0.007, steps=8)
    b.spin(iron, [(0, 1.05), (0.02, 1.045), (0.085, 0.985), (0.085, 0.97), (0, 0.97)], (0.28, 0, 0), steps=6, smooth=False)
    b.spin(glass, [(0, 0.8), (0.045, 0.8), (0.062, 0.97), (0, 0.97)], (0.28, 0, 0), steps=6, smooth=False)
    b.spin(iron, [(0, 0.775), (0.055, 0.775), (0.055, 0.8), (0, 0.8)], (0.28, 0, 0), steps=6, smooth=False)
    for k in range(6):
        a = k / 6 * TAU
        b.rod(iron, (0.28 + 0.05 * math.cos(a), 0.05 * math.sin(a), 0.79), (0.28 + 0.068 * math.cos(a), 0.068 * math.sin(a), 0.98), 0.006, steps=6)
    b.done("lantern")
    save("lantern")


def bench():
    clear()
    plank, iron = material("planks", rough=0.7, image=wood("bench", "#6a452c", "#b98552", 1)), material("iron", "#39393f", 0.5, 0.6)
    b = Build(plank, iron)
    for i in range(3):
        b.box(plank, (0.9, 0.095, 0.03), (0, -0.11 + i * 0.105, 0.3))
    for i in range(2):
        b.box(plank, (0.9, 0.03, 0.1), (0, 0.175 + i * 0.022, 0.42 + i * 0.125), (-0.18, 0, 0))
    for x in (-0.34, 0.34):
        b.rod(iron, (x, -0.13, 0), (x, -0.11, 0.29), 0.018)
        b.rod(iron, (x, 0.17, 0), (x, 0.13, 0.29), 0.018)
        b.rod(iron, (x, 0.13, 0.27), (x, 0.225, 0.62), 0.016)
        b.rod(iron, (x, -0.14, 0.275), (x, 0.15, 0.275), 0.014)
    for loop in [l for f in b.bm.faces for l in f.loops]:
        loop[b.uv].uv = (loop.vert.co.x * 1.1, loop.vert.co.y * 2 + loop.vert.co.z * 2)
    b.done("bench")
    save("bench")


def flag():
    """A pennant on six bones that wave in a loop of two seconds."""
    clear()
    cloth, pole = material("cloth", "#d8493a", 0.75), material("pole", "#e9dfca", 0.5)
    cloth.use_backface_culling = False
    b = Build(pole)
    b.rod(pole, (0, 0, 0), (0, 0, 1.5), 0.02, 0.014, 12)
    b.spin(pole, [(0, 1.49), (0.03, 1.5), (0.03, 1.53), (0, 1.56)], steps=12)
    b.done("pole")
    bones, length, steps = 6, 0.78, 24
    me = bpy.data.meshes.new("pennant")
    verts, faces = [], []
    for i in range(steps + 1):
        x = length * i / steps
        half = 0.17 * (1 - i / steps) + 0.012
        verts += [(0.018 + x, 0, 1.27 - half), (0.018 + x, 0, 1.27), (0.018 + x, 0, 1.27 + half)]
        if i:
            a = i * 3
            faces += [(a - 3, a, a + 1, a - 2), (a - 2, a + 1, a + 2, a - 1)]
    me.from_pydata(verts, [], faces)
    me.materials.append(cloth)
    for p in me.polygons:
        p.use_smooth = True
    ob = bpy.data.objects.new("pennant", me)
    bpy.context.scene.collection.objects.link(ob)
    rig = bpy.data.objects.new("rig", bpy.data.armatures.new("rig"))
    bpy.context.scene.collection.objects.link(rig)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    last = None
    for i in range(bones):
        e = rig.data.edit_bones.new(f"b{i}")
        e.head, e.tail = (0.018 + length * i / bones, 0, 1.27), (0.018 + length * (i + 1) / bones, 0, 1.27)
        e.roll = 0
        e.parent, last = last, e
    bpy.ops.object.mode_set(mode="POSE")
    for i in range(bones):
        g = ob.vertex_groups.new(name=f"b{i}")
        for v in me.vertices:
            w = 1 - abs((v.co.x - 0.018) / length * bones - 0.5 - i)
            if i == 0 and (v.co.x - 0.018) / length * bones < 0.5 or i == bones - 1 and (v.co.x - 0.018) / length * bones > bones - 0.5:
                w = 1
            if w > 0:
                g.add([v.index], w, "REPLACE")
    ob.modifiers.new("rig", "ARMATURE").object = rig
    ob.parent = rig
    scene = bpy.context.scene
    scene.render.fps = 24
    scene.frame_end = 48
    action = bpy.data.actions.new("Wave")
    rig.animation_data_create().action = action
    for f in range(0, 49, 4):
        for i in range(bones):
            p = rig.pose.bones[f"b{i}"]
            p.rotation_mode = "QUATERNION"
            p.rotation_quaternion = Euler((0, 0, math.radians(20 if i else 9) * math.sin(TAU * f / 48 - i * 1.05))).to_quaternion()
            p.keyframe_insert("rotation_quaternion", frame=f)
    bpy.ops.object.mode_set(mode="OBJECT")
    save("flag")


def tuft():
    """A few blades of grass with small flowers."""
    clear()
    leaf, petal, heart = material("blade", "#8db35a", 0.8), material("petal", "#f6f0e4", 0.6), material("heart", "#e8b13c", 0.6)
    b = Build(leaf, petal, heart)
    rnd = random.Random(9)
    for k in range(13):
        a, r, tall = rnd.random() * TAU, rnd.uniform(0.01, 0.08), rnd.uniform(0.08, 0.17)
        foot = Vector((r * math.cos(a), r * math.sin(a), 0))
        b.rod(leaf, foot, foot * 2.2 + Vector((0, 0, tall)), 0.009, 0.0025, 5)
    for k in range(4):
        a, r, tall = k * 1.7 + 0.4, 0.05 + 0.022 * k, 0.13 + 0.025 * (k % 3)
        top = Vector((r * 1.7 * math.cos(a), r * 1.7 * math.sin(a), tall))
        b.rod(leaf, (r * math.cos(a), r * math.sin(a), 0), top, 0.004, 0.004, 5)
        for j in range(6):
            t = j / 6 * TAU
            b.box(petal, (0.024, 0.015, 0.005), top + Vector((0.019 * math.cos(t), 0.019 * math.sin(t), 0.003)), (0, -0.3, t), 0.002)
        b.spin(heart, [(0, 0), (0.011, 0.002), (0.009, 0.008), (0, 0.011)], top, steps=10)
    b.done("tuft")
    save("tuft")


def vane():
    clear()
    brass = material("brass", "#d9a84e", 0.28, 1.0)
    b = Build(brass)
    b.rod(brass, (0, 0, 0), (0, 0, 0.42), 0.012, steps=10)
    for k in range(3):
        a = k / 3 * TAU
        c, s = math.cos(a), math.sin(a)
        b.rod(brass, (0, 0, 0.4), (0.2 * c, 0.2 * s, 0.4), 0.008, steps=8)
        cup = [(0.055 * math.sin(t), -0.055 * math.cos(t)) for t in np.linspace(0, math.pi / 2, 8)] + [(0.048 * math.sin(t), -0.048 * math.cos(t)) for t in np.linspace(math.pi / 2, 0, 8)]
        b.spin(brass, cup, (0.2 * c, 0.2 * s, 0.4), (math.pi / 2, 0, a), 20)
    b.done("vane")
    save("vane")


if __name__ == "__main__":
    os.makedirs(os.path.join(HERE, "art"), exist_ok=True)
    land()
    plinth()
    tower()
    dome()
    pine("pine", 4, 1.7, 0.52, 1, ("#3f7050", "#9dbb6a"))
    pine("fir", 5, 2.35, 0.55, 2, ("#356455", "#7fae78"))
    rock()
    lantern()
    bench()
    flag()
    vane()
    tuft()
