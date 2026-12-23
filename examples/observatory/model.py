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
    random.seed(1)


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
        both = m.node_tree.nodes.new("ShaderNodeMix")
        both.data_type, both.blend_type = "RGBA", "MULTIPLY"
        both.inputs[0].default_value = 1
        both.inputs[7].default_value = (1, 1, 1, 1)
        m.node_tree.links.new(v.outputs["Color"], both.inputs[6])
        if image is not None:
            m.node_tree.links.new(t.outputs["Color"], both.inputs[7])
        m.node_tree.links.new(both.outputs[2], b.inputs["Base Color"])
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


N = 512


def rgb(code):
    return np.array([int(code[i : i + 2], 16) / 255 for i in (1, 3, 5)])


def mix(a, b, t):
    return a * (1 - t[..., None]) + b * t[..., None]


def step(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def rough_noise(seed, *cells, n=N):
    """Several sizes of noise on top of each other, from 0 to 1."""
    out = sum(smooth_noise(n, n, *(c if isinstance(c, tuple) else (c, c)), seed + i) / 2**i for i, c in enumerate(cells))
    return out / sum(1 / 2**i for i in range(len(cells)))


def cells(n, seed, wander=0.2, size=N):
    """The distance to the nearest of n x n points in rows, how much further the next one is, and which one it is."""
    rnd = np.random.default_rng(seed)
    y, x = np.mgrid[0:size, 0:size] / size
    best, second, who = np.full((size, size), 9.0), np.full((size, size), 9.0), np.zeros((size, size), int)
    for j in range(n):
        for i in range(n):
            cx, cy = (i + 0.5 * (j % 2) + 0.5 + rnd.uniform(-wander, wander)) / n, (j + 0.5 + rnd.uniform(-wander, wander) * 0.85) / n
            d = np.hypot((x - cx + 0.5) % 1 - 0.5, (y - cy + 0.5) % 1 - 0.5) * n
            closer = d < best
            second = np.where(closer, best, np.minimum(second, d))
            who = np.where(closer, j * n + i, who)
            best = np.where(closer, d, best)
    return best, second - best, who


def hollows(height, deep):
    """How open each spot is to the light: 1 on top, less in dents. It compares the height with its blurred self."""
    n = height.shape[0]
    f = np.hypot(*np.meshgrid(np.fft.fftfreq(n), np.fft.fftfreq(n)))
    waves, out = np.fft.fft2(height), np.ones_like(height)
    for r in (0.005, 0.014, 0.04):
        soft = np.fft.ifft2(waves * np.exp(-2 * (np.pi * f * r * n) ** 2)).real
        out *= np.exp(-1.3 * deep * np.maximum(soft - height, 0) / r)
    return out


def surface(name, color, height, rough, metal=0.0, deep=1.0, glow=None, strength=1.0, painted=False, fade=False):
    """A material from pictures. The normals and the occlusion come from the height, whose edges must fit together."""
    n = height.shape[0]
    dx = (np.roll(height, -1, 1) - np.roll(height, 1, 1)) * n / 2 * deep
    dy = (np.roll(height, -1, 0) - np.roll(height, 1, 0)) * n / 2 * deep
    normal = np.stack([-dx, -dy, np.ones_like(dx)], 2)
    normal = normal / np.linalg.norm(normal, axis=2, keepdims=True) * 0.5 + 0.5
    if fade:
        # Eight bits make steps in gentle slopes, which a mirror shows. A little noise hides them.
        normal = normal + np.random.default_rng(1).uniform(-0.5, 0.5, normal.shape) / 255
    grid = lambda x: np.broadcast_to(np.asarray(x, float), (n, n))
    m = material(name, "#ffffff", 1, 1, image=picture(name + " colour", color), painted=painted)
    tree = m.node_tree
    b = tree.nodes["Principled BSDF"]

    def add(kind, pixels):
        t = tree.nodes.new("ShaderNodeTexImage")
        t.image = picture(f"{name} {kind}", pixels)
        if kind != "glow":
            t.image.colorspace_settings.name = "Non-Color"
        return t.outputs["Color"]

    bump = tree.nodes.new("ShaderNodeNormalMap")
    tree.links.new(add("normals", normal), bump.inputs["Color"])
    tree.links.new(bump.outputs["Normal"], b.inputs["Normal"])
    parts = tree.nodes.new("ShaderNodeSeparateColor")
    tree.links.new(add("occlusion roughness metal", np.stack([hollows(height, deep), grid(rough), grid(metal)], 2)), parts.inputs["Color"])
    tree.links.new(parts.outputs["Green"], b.inputs["Roughness"])
    tree.links.new(parts.outputs["Blue"], b.inputs["Metallic"])
    # Blender has no place for occlusion. Its glTF export looks for a group with this name.
    group = bpy.data.node_groups.get("glTF Material Output")
    if group is None:
        group = bpy.data.node_groups.new("glTF Material Output", "ShaderNodeTree")
        group.interface.new_socket("Occlusion", in_out="INPUT", socket_type="NodeSocketFloat")
    out = tree.nodes.new("ShaderNodeGroup")
    out.node_tree = group
    tree.links.new(parts.outputs["Red"], out.inputs["Occlusion"])
    if glow is not None:
        tree.links.new(add("glow", glow), b.inputs["Emission Color"])
        b.inputs["Emission Strength"].default_value = strength
    return m


def strokes(n, many, long, turn, seed):
    """Many short lines that rise from root to tip, the highest on top: blades, needles, threads. From 0 to 1."""
    rnd = np.random.default_rng(seed)
    x, y, a, l, top = rnd.random(many) * n, rnd.random(many) * n, turn(rnd, many), rnd.uniform(*long, many), rnd.uniform(0.5, 1, many)
    out = np.zeros((n, n))
    for t in np.linspace(0, 1, int(long[1] * 1.3)):
        px, py = (x + np.cos(a) * l * t).astype(int) % n, (y + np.sin(a) * l * t).astype(int) % n
        np.maximum.at(out, (py, px), top * (0.25 + 0.75 * t))
    return (out * 2 + sum(np.roll(out, s, ax) for s in (-1, 1) for ax in (0, 1)) * 0.5) / 4


def copper():
    """Overlapping copper plates. Rain turned them green, which is no metal any more."""
    rows, cols = 8, 16
    y, x = np.mgrid[0:N, 0:N] / N
    row = (y * rows).astype(int)
    u, v = (x * cols + row % 2 * 0.5) % 1, y * rows % 1
    pick = np.random.default_rng(31).random((rows, cols, 2))[row, (x * cols + row % 2 * 0.5).astype(int) % cols]
    dents, fine = rough_noise(230, 24, 50), rough_noise(240, 60, 130)
    green = step(0.36, 0.6, rough_noise(250, (7, 4), 15, 40) + (1 - v) * 0.16 - 0.08 + (pick[..., 0] - 0.5) * 0.12)
    edge = np.minimum(np.minimum(u, 1 - u) * rows / cols * 2, np.minimum(v, 1 - v))
    lap = step(0.0, 0.07, edge)
    rivet = step(0.055, 0.035, np.hypot((np.minimum(u, 1 - u) - 0.1) * 1.0, v - 0.16))
    height = lap * 0.008 * (1.15 - v) + dents * 0.004 + green * fine * 0.004 + rivet * 0.004
    bare = mix(rgb("#d98a5c"), rgb("#a85c3a"), np.clip(pick[..., 1] * 0.6 + dents * 0.4, 0, 1))
    color = mix(bare, mix(rgb("#4f9484"), rgb("#8cc4ae"), fine), green) * (0.45 + 0.55 * lap)[..., None]
    return surface("copper", color, height, 0.24 + 0.14 * fine + 0.42 * green, 1 - 0.9 * green, 1.2)


def plaster():
    y, x = np.mgrid[0:N, 0:N] / N
    trowel, grain, worn = rough_noise(260, 5, 11, 24), rough_noise(270, 70, 140), rough_noise(280, 3, 7, 18)
    # Thin cracks along the borders of large cells.
    crack = step(0.02, 0.0, cells(3, 12)[1] + (rough_noise(290, 20, 50) - 0.5) * 0.05) * step(0.5, 0.62, rough_noise(295, 3, 6))
    color = mix(rgb("#ead9bb"), rgb("#fff3de"), trowel)
    color = mix(color, rgb("#c9ab82"), step(0.55, 0.85, worn) * 0.5) * (0.94 + 0.1 * grain)[..., None]
    return surface("plaster", mix(color, rgb("#8d7558"), crack * 0.7), trowel * 0.012 + grain * 0.0035 - crack * 0.004, 0.92)


def stone(name="stone", dark="#77716c", light="#aca49b", moss=0.0):
    """Hewn stone, chipped and speckled, with moss on some of it."""
    big, chips, fine = rough_noise(300, 4, 9, 21), cells(9, 14, 0.4), rough_noise(310, 50, 110)
    height = big * 0.02 + chips[0] * 0.008 + fine * 0.004
    color = mix(rgb(dark), rgb(light), np.clip(big * 0.7 + fine * 0.5 - 0.1, 0, 1))
    grown = step(0.55, 0.72, rough_noise(320, 4, 11, 40)) * moss
    color = mix(color, mix(rgb("#5c7a35"), rgb("#9aa84e"), fine), grown)
    return surface(name, color, height + grown * fine * 0.008, 0.9 - 0.12 * big)


def walnut():
    """One piece of dark wood, waxed."""
    y, x = np.mgrid[0:N, 0:N] / N
    grain = rough_noise(330, (3, 14), (5, 44), (8, 120))
    lines = 0.5 + 0.5 * np.sin((y * 34 + grain * 2 + smooth_noise(N, N, 2, 3, 340) * 1.5) * TAU)
    color = mix(rgb("#4a2c1e"), rgb("#83523a"), np.clip(grain * 0.8 + lines * 0.2, 0, 1))
    return surface("walnut", color, grain * 0.004 + lines * 0.0012, 0.55 + 0.2 * grain)


def bark():
    ridges = rough_noise(350, (14, 3), (30, 7), (60, 20))
    ridge = 1 - abs(ridges * 2 - 1)
    return surface("bark", mix(rgb("#8a6647"), rgb("#4a3223"), ridge), (1 - ridge) * 0.03, 0.92)


def needles():
    """Sprays of needles that hang down along v. The colour of the tree itself comes from its corners."""
    lay = strokes(N, 26000, (9, 20), lambda rnd, k: rnd.normal(-TAU / 4, 0.5, k), 5)
    tone = mix(rgb("#b4c0ac"), rgb("#ffffff"), np.clip(lay * 1.15, 0, 1))
    return surface("needles", tone, lay * 0.03, 0.8, painted=True)


def waves():
    """Small waves, from a few rings that cross each other."""
    n = N // 2
    y, x = np.mgrid[0:n, 0:n] / n
    rings = sum(np.sin((x * i + y * j) * TAU + p) / math.hypot(i, j) for i, j, p in [(2, 1, 0), (-1, 3, 1), (3, -2, 2), (4, 3, 4), (-5, 2, 5), (3, 6, 3), (7, -4, 1), (-6, -7, 2)])
    return rings * 0.0016 + rough_noise(360, 7, 15, n=n) * 0.002


def planks(name="planks", dark="#4a2f1f", light="#8d6241", count=5):
    """Boards along v, with grain, knots and gaps."""
    y, x = np.mgrid[0:N, 0:N] / N
    board = (x * count).astype(int)
    pick = np.random.default_rng(8).random((count, 2))[board]
    shift = (pick[..., 0] * N).astype(int)
    grain = rough_noise(100, (26, 3), (70, 6), (150, 12))
    grain = grain[(np.arange(N)[:, None] + shift) % N, np.arange(N)[None, :]]
    lines = 0.5 + 0.5 * np.sin((x * 60 + grain * 9 + smooth_noise(N, N, 4, 3, 130) * 6) * TAU / 2)
    edge = np.minimum(x * count % 1, 1 - x * count % 1)
    gap = step(0.02, 0.07, edge)
    height = gap * 0.008 + 0.0022 * lines * grain + 0.0025 * grain
    color = mix(rgb(dark), rgb(light), np.clip(grain * 0.75 + lines * 0.2 + (pick[..., 1] - 0.5) * 0.45, 0, 1))
    color = color * (0.25 + 0.75 * gap)[..., None]
    return surface(name, color, height, 0.86 - 0.3 * grain * gap)


def iron():
    """Hammered black iron with rust, which is no metal."""
    dents = rough_noise(140, 16, 27)
    rust = step(0.6, 0.8, rough_noise(150, 5, 13, 40, 90))
    fine = rough_noise(160, 60, 120)
    color = mix(rgb("#6a6b70") * (0.85 + 0.3 * dents)[..., None], mix(rgb("#5a2c18"), rgb("#a8592a"), fine), rust)
    return surface("iron", color, dents * 0.012 + rust * fine * 0.004, 0.34 + 0.12 * fine + 0.45 * rust, 1 - rust, 0.5)


def brass():
    dents = rough_noise(170, 14, 31)
    dull = step(0.45, 0.8, rough_noise(180, 4, 11, 30))
    color = mix(rgb("#e0b25a"), rgb("#7c5a2a"), dull)
    return surface("brass", color, dents * 0.01, 0.2 + 0.35 * dull, 1.0, 0.5)


class Build:
    """Collects simple solids into one mesh with several materials.

    Boxes get their picture from all six sides, in metres, with the grain along their longest side or along `up`.
    """

    def __init__(self, *materials):
        self.bm = bmesh.new()
        self.uv = self.bm.loops.layers.uv.new("UVMap")
        self.materials = list(materials)

    def take(self, faces, mat, smooth):
        for f in faces:
            f.material_index = self.materials.index(mat)
            f.smooth = smooth

    def box(self, mat, size, at, turn=(0, 0, 0), bevel=0.015, per_metre=1.0, shift=None, up=None):
        part = bmesh.new()
        bmesh.ops.create_cube(part, size=1)
        bmesh.ops.scale(part, vec=size, verts=part.verts)
        if bevel:
            bmesh.ops.bevel(part, geom=part.edges[:], offset=min(bevel, min(size) * 0.45), segments=2, affect="EDGES", profile=0.6)
        self.wrap(part, per_metre, shift, up)
        self.join(part, mat, Matrix.LocRotScale(at, Euler(turn), None), True)

    def wrap(self, part, per_metre=1.0, shift=None, long=None):
        uv = part.loops.layers.uv.new("UVMap")
        low = [min(v.co[k] for v in part.verts) for k in range(3)]
        high = [max(v.co[k] for v in part.verts) for k in range(3)]
        if long is None:
            long = max(range(3), key=lambda k: high[k] - low[k])
        shift = Vector((random.random(), random.random())) if shift is None else Vector(shift)
        for f in part.faces:
            axis = max(range(3), key=lambda k: abs(f.normal[k]))
            v = long if long != axis else max((k for k in range(3) if k != axis), key=lambda k: high[k] - low[k])
            u = 3 - axis - v
            for l in f.loops:
                l[uv].uv = Vector((l.vert.co[u], l.vert.co[v])) * per_metre + shift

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


def save(name, images="JPEG"):
    export(os.path.join(HERE, "art", name + ".glb"), images=images)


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


WIDE = 2 * RIM + 0.1  # what the picture of the land covers


def paint_land(n=1536):
    """One picture of all the land from above: turf of single blades, a gravel path, and sand that is wet at the water."""
    side = (np.arange(n) + 0.5) / n * WIDE - WIDE / 2
    x, y = np.meshgrid(side, side)
    few = 193
    coarse = np.linspace(-WIDE / 2, WIDE / 2, few)

    def spread(f):
        """A function of the place, worked out on a coarse grid and drawn out smoothly."""
        g = np.array([[f(a, b) for a in coarse] for b in coarse])
        t = (side + WIDE / 2) / WIDE * (few - 1)
        k = np.minimum(t.astype(int), few - 2)
        u = t - k
        g = g[:, k] * (1 - u) + g[:, k + 1] * u
        return g[k] * (1 - u)[:, None] + g[k + 1] * u[:, None]

    z = spread(ground)
    path = spread(lambda a, b: off_path(Vector((a, b))) + 0.07 * noise.noise((a * 3.2, b * 3.2, 4.0)))
    patch = spread(lambda a, b: 0.5 + 0.5 * noise.noise((a * 0.9, b * 0.9, 1.0)))
    fine, grit = rough_noise(400, 40, 90, 200, n=n), rough_noise(410, 260, 500, n=n)
    near = np.hypot(x - POND.x, y - POND.y) < 1.75
    # Turf. Every blade is a line that gets lighter towards its tip.
    blades = strokes(n, 420000, (5, 13), lambda rnd, k: rnd.random(k) * TAU, 6)
    turf = mix(rgb("#7da348"), rgb("#b9b257"), step(0.5, 0.85, patch))
    turf = mix(turf, rgb("#4f7d3a"), 1 - step(0.2, 0.52, patch))
    turf = turf * (0.76 + 0.40 * np.clip(blades * 1.2, 0, 1) + 0.16 * (fine - 0.5))[..., None]
    # Gravel, whose stones are cells.
    best, gap, who = cells(110, 15, 0.35, n) if n <= 512 else [np.tile(c, (3, 3)) for c in cells(38, 15, 0.35, n // 3)]
    stone = step(0.05, 0.4, gap)
    pick = np.random.default_rng(16).random(38 * 38)[who]
    gravel = mix(rgb("#a07b58"), mix(rgb("#c9aa80"), rgb("#a89a8c"), pick), stone) * (0.85 + 0.3 * fine)[..., None]
    sand = mix(rgb("#d9c08c"), rgb("#ecd9a9"), fine) * (0.9 + 0.2 * grit)[..., None]
    ripple = 0.5 + 0.5 * np.sin(np.hypot(x - POND.x, y - POND.y) * 85 + fine * 9)
    # Blades hang over the edges, so the borders follow them.
    ragged = (blades - 0.45) * 0.07
    on_path = 1 - step(0.25, 0.275, path + ragged)
    shore = near * (1 - step(0.075, 0.095, z + ragged * 0.45 + (fine - 0.5) * 0.03))
    bare = np.maximum(on_path, shore)
    color = mix(mix(turf, gravel, on_path), sand, shore)
    # Wet sand is darker, and below the water it turns to mud.
    wet = near * (1 - step(0.0, 0.035, z + (fine - 0.5) * 0.02))
    color = color * (1 - 0.22 * wet)[..., None]
    color = mix(color, rgb("#2d6463"), near * step(0.07, 0.27, -z) * 0.9)
    height = mix(blades[..., None] * 0.019, (stone * (0.012 + 0.010 * pick) + grit * 0.003)[..., None], on_path)[..., 0]
    height = height * (1 - shore) + shore * (ripple * 0.005 + grit * 0.004)
    # Earth lies a little lower than turf, which shades the border.
    height = height - 0.012 * bare
    return surface("land", color, height, 0.93 - 0.12 * blades * (1 - bare) - 0.45 * wet, deep=1 / WIDE)


def land():
    clear()
    soil, side = paint_land(), stone("earth", "#4a3021", "#7d5638")
    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")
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
            f = bm.faces.new((verts[i][k], verts[i + 1][k], verts[i + 1][(k + 1) % steps], verts[i][(k + 1) % steps]))
            if i > rings:
                f.material_index = 1
                for l, (a, b) in zip(f.loops, [(k, i), (k, i + 1), (k + 1, i + 1), (k + 1, i)]):
                    l[uv].uv = (a / steps * 25, (b - i) * 0.3)
    for f in bm.faces:
        f.smooth = True
        if f.material_index == 0:
            for l in f.loops:
                l[uv].uv = (l.vert.co.x / WIDE + 0.5, l.vert.co.y / WIDE + 0.5)
    me = bpy.data.meshes.new("land")
    bm.to_mesh(me)
    me.materials.append(soil)
    me.materials.append(side)
    me.set_sharp_from_angle(angle=math.radians(38))
    bpy.context.scene.collection.objects.link(bpy.data.objects.new("land", me))
    save("land")


def pond():
    """The water itself. Its bed belongs to the land."""
    clear()
    m = surface("water", np.broadcast_to(rgb("#3b959a"), (N // 2, N // 2, 3)), waves(), 0.06, metal=0.3, deep=1.0, fade=True)
    m.node_tree.nodes["Principled BSDF"].inputs["Alpha"].default_value = 0.5
    b = Build(m)
    b.spin(m, [(1.36, 0), (0, 0)], steps=64)
    for l in (l for f in b.bm.faces for l in f.loops):
        l[b.uv].uv = (l.vert.co.x / 1.5, l.vert.co.y / 1.5)
    b.done("pond")
    save("pond", "AUTO")


def slab():
    """A stepping stone."""
    clear()
    b = Build(m := stone(moss=0.6))
    part = bmesh.new()
    ring = [(0.19 + 0.022 * math.sin(k / 18 * TAU * 2 + 1) + 0.012 * math.sin(k / 18 * TAU * 5), k / 18 * TAU) for k in range(18)]
    part.faces.new([part.verts.new((r * math.cos(a), r * math.sin(a), 0)) for r, a in ring])
    got = bmesh.ops.extrude_face_region(part, geom=part.faces[:])
    bmesh.ops.translate(part, vec=(0, 0, 0.055), verts=[v for v in got["geom"] if isinstance(v, bmesh.types.BMVert)])
    bmesh.ops.recalc_face_normals(part, faces=part.faces)
    bmesh.ops.bevel(part, geom=[e for e in part.edges if all(v.co.z > 0.05 for v in e.verts)], offset=0.018, segments=3, affect="EDGES", profile=0.6)
    b.wrap(part, 2.2)
    b.join(part, m, Matrix(), True)
    b.done("slab", 50)
    save("slab")


def plinth():
    clear()
    b = Build(m := walnut(), gold := material("plate", "#dcb060", 0.3, 1.0))
    r = RIM + 0.09
    b.spin(m, [(0, -0.42), (r + 0.02, -0.42), (r + 0.1, -0.40), (r + 0.12, -0.34), (r + 0.1, -0.28), (r + 0.02, -0.25), (r, -0.21), (r, -0.02), (r - 0.02, 0.0), (r - 0.11, 0.0), (r - 0.12, -0.05)], steps=128, repeat=(12, 1))
    # A nameplate bent around the front, with a raised edge.
    wide = 1.5 / r
    for out, low, high in [(0.012, -0.19, -0.04), (0.02, -0.19, -0.178), (0.02, -0.052, -0.04)]:
        b.spin(gold, [(r - 0.01, low), (r + out, low), (r + out, high), (r - 0.01, high)], turn=(0, 0, -math.pi / 2 - wide / 2), steps=24, sweep=wide, smooth=False)
    for a in (-wide / 2, wide / 2):
        b.box(gold, (0.014, 0.04, 0.15), (r * math.sin(a), -r * math.cos(a), -0.115), (0, 0, a), 0.004)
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
    lime, block, plank, trim, gold = plaster(), stone(moss=0.35), planks("planks", "#4b3022", "#94663f", 5), planks("trim", "#38241a", "#6b4730", 3), brass()
    glass = material("window", "#7a4a18", 0.12, glow="#ff8a1e", strength=1.05)
    mortar = stone("mortar", "#544e49", "#7a726a")
    b = Build(lime, block, plank, trim, glass, gold, mortar)
    rnd = random.Random(4)
    b.spin(lime, [(0, 0), (1.02, 0), (1.0, 0.3), (0.93, 1.5), (0.92, 1.62), (0, 1.62)], steps=64, repeat=(5, 2.2))
    # Rough stones around the foot, in a bed of mortar.
    b.spin(mortar, [(1.0, -0.04), (1.055, -0.04), (1.045, 0.36), (1.03, 0.375), (0.98, 0.375)], steps=64, repeat=(8, 0.6))
    for side in (-1, 1):
        for row in range(3):
            wide = 0.15 if row % 2 else 0.11
            b.box(block, (wide, 0.14, 0.127), (side * (0.285 + wide / 2), -1.015, 0.045 + row * 0.13), (0, 0, side * 0.3), 0.022)
    for row in range(3):
        n = 26 - row
        for k in range(n):
            a = (k + row * 0.5 + rnd.uniform(-0.12, 0.12)) / n * TAU
            if row < 3 and abs((a + TAU / 4 + math.pi) % TAU - math.pi) < 0.42:
                continue
            r = 1.02 - row * 0.012
            b.box(block, (0.12, TAU * r / n * 0.965, 0.127), (r * math.cos(a), r * math.sin(a), 0.045 + row * 0.13), (rnd.uniform(-0.05, 0.05), rnd.uniform(-0.05, 0.05), a), 0.028, 1.6)
    # The gallery, its brackets and its rail.
    b.spin(plank, [(0.9, 1.6), (1.32, 1.6), (1.34, 1.62), (1.34, 1.68), (1.32, 1.7), (0.9, 1.7)], steps=64, repeat=(7, 1.1))
    for k in range(12):
        a = (k + 0.5) / 12 * TAU
        c, s = math.cos(a), math.sin(a)
        b.rod(trim, (0.94 * c, 0.94 * s, 1.28), (1.24 * c, 1.24 * s, 1.6), 0.028)
    for k in range(24):
        a = k / 24 * TAU
        c, s = math.cos(a), math.sin(a)
        b.rod(trim, (1.28 * c, 1.28 * s, 1.7), (1.28 * c, 1.28 * s, 2.0), 0.014, steps=8)
    ring = [(1.28 + 0.026 * math.cos(t / 10 * TAU), 2.01 + 0.026 * math.sin(t / 10 * TAU)) for t in range(11)]
    b.spin(gold, ring, steps=64)
    # The drum under the dome.
    b.spin(lime, [(0.86, 1.7), (0.86, 2.02), (0.9, 2.04), (0.9, 2.1), (0.8, 2.1)], steps=64, repeat=(5, 0.5))
    b.spin(trim, [(0.885, 1.7), (0.885, 1.77), (0.86, 1.78)], steps=64)
    # Door, step and small roof, towards -Y.
    b.box(trim, (0.56, 0.1, 0.94), (0, -0.985, 0.47), bevel=0.02)
    b.box(plank, (0.44, 0.1, 0.84), (0, -1.005, 0.44), bevel=0.01, per_metre=2)
    b.box(glass, (0.15, 0.1, 0.15), (0, -1.012, 0.66), (0, math.pi / 4, 0), 0.01)
    b.spin(gold, [(0, -0.022), (0.02, -0.012), (0.022, 0), (0.02, 0.012), (0, 0.022)], (0.15, -1.07, 0.42), steps=12)
    b.box(block, (0.74, 0.36, 0.09), (0, -1.16, 0.0), bevel=0.03)
    for side in (-1, 1):
        b.box(plank, (0.44, 0.42, 0.035), (side * 0.185, -1.09, 1.07), (0, side * 0.5, 0), 0.01, 2)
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
        b.box(block, (0.16, 0.44, 0.05), ((r + 0.02) * c, (r + 0.02) * s, 0.64), (0, 0, turn), 0.015)
    # Brass portholes in the drum.
    for k in range(8):
        a = (k + 0.5) / 8 * TAU
        c, s = math.cos(a), math.sin(a)
        b.spin(gold, [(0.055, 0), (0.075, 0), (0.075, 0.03), (0.055, 0.03)], (0.85 * c, 0.85 * s, 1.9), (0, math.pi / 2, a), 24)
        b.spin(glass, [(0, 0), (0.06, 0), (0.06, 0.02), (0, 0.022)], (0.85 * c, 0.85 * s, 1.9), (0, math.pi / 2, a), 24)
    b.done("tower")
    save("tower")


def dome():
    """Turns on its own, so it is a separate file. The slit and the telescope look towards -Y."""
    clear()
    plates, gold, dark, white, lens = copper(), brass(), material("inside", "#4a3226", 0.9, glow="#ff9a4a", strength=0.12), material("tube", "#f1ead9", 0.35), material("lens", "#22344a", 0.05, 0.5)
    b = Build(plates, gold, dark, white, lens)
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
            b.rod(gold, p, q + (q - p) * 0.12, 0.024, steps=10)
    b.spin(gold, [(r - 0.06, -0.03), (r + 0.035, -0.03), (r + 0.045, 0.0), (r + 0.035, 0.05), (r - 0.06, 0.05)], steps=64)
    b.spin(gold, [(0, r - 0.02), (0.1, r - 0.01), (0.09, r + 0.03), (0.03, r + 0.05), (0.022, r + 0.12), (0.05, r + 0.15), (0.05, r + 0.19), (0, r + 0.23)], steps=24)
    # The telescope.
    aim = Vector((0, -math.cos(0.72), math.sin(0.72)))
    at = Vector((0, 0.05, 0.16))
    b.rod(white, at, at + aim * 1.16, 0.135, 0.15, 32)
    for t, w, l in [(0.2, 0.158, 0.05), (0.72, 0.162, 0.04), (1.1, 0.178, 0.12)]:
        b.rod(gold, at + aim * t, at + aim * (t + l), w, w, 32)
    b.rod(lens, at + aim * 1.18, at + aim * 1.222, 0.14, 0.14, 32)
    b.rod(gold, at + aim * 0.25 + Vector((0.2, 0, 0.05)), at + aim * 0.95 + Vector((0.2, 0, 0.05)), 0.035, 0.045, 20)
    b.rod(dark, (0, 0.02, -0.05), at + aim * 0.35, 0.1, 0.08)
    b.done("dome")
    save("dome")


def pine(name, tiers, height, width, seed, colors):
    clear()
    wood, leaf = bark(), needles()
    b = Build(wood, leaf)
    b.spin(wood, [(0, 0), (0.1, 0), (0.065, 0.12), (0.05, height * 0.6), (0, height * 0.6)], steps=12, repeat=(1, 3))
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
        uv = part.loops.layers.uv.new("UVMap")
        turns = max(1, round(r * TAU / 0.8))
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
                f = part.faces.new((x[k], y[k], y[(k + 1) % steps], x[(k + 1) % steps]))
                for l, a in zip(f.loops, (k, k, k + 1, k + 1)):
                    # Down the slope v follows the way along the ground and down.
                    l[uv].uv = (a / steps * turns + i * 0.37, l.vert.co.z / 0.8 - math.hypot(l.vert.co.x, l.vert.co.y) / 1.6)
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
    b = Build(m := stone("rock", "#7b7674", "#aaa29b", moss=0.8))
    b.wrap(bm, 0.9)
    b.join(bm, m, Matrix(), False)
    b.done("rock", 0)
    save("rock")


def lantern():
    clear()
    metal, glass = iron(), material("flame", "#ffd38a", 0.4, glow="#ffb040", strength=7)
    b = Build(metal, glass)
    b.spin(metal, [(0, 0), (0.1, 0), (0.1, 0.03), (0.05, 0.07), (0.03, 0.12), (0.024, 1.05), (0.035, 1.08), (0, 1.1)], steps=20)
    b.rod(metal, (0, 0, 1.02), (0.3, 0, 1.12), 0.016)
    b.rod(metal, (0, 0, 0.84), (0.2, 0, 1.08), 0.012)
    b.rod(metal, (0.28, 0, 1.115), (0.28, 0, 1.03), 0.007, steps=8)
    b.spin(metal, [(0, 1.05), (0.02, 1.045), (0.085, 0.985), (0.085, 0.97), (0, 0.97)], (0.28, 0, 0), steps=6, smooth=False)
    b.spin(glass, [(0, 0.8), (0.045, 0.8), (0.062, 0.97), (0, 0.97)], (0.28, 0, 0), steps=6, smooth=False)
    b.spin(metal, [(0, 0.775), (0.055, 0.775), (0.055, 0.8), (0, 0.8)], (0.28, 0, 0), steps=6, smooth=False)
    for k in range(6):
        a = k / 6 * TAU
        b.rod(metal, (0.28 + 0.05 * math.cos(a), 0.05 * math.sin(a), 0.79), (0.28 + 0.068 * math.cos(a), 0.068 * math.sin(a), 0.98), 0.006, steps=6)
    b.done("lantern")
    save("lantern")


def bench():
    clear()
    plank, metal = planks("bench", "#6a452c", "#c08a56", 1), iron()
    b = Build(plank, metal)
    for i in range(3):
        b.box(plank, (0.9, 0.095, 0.03), (0, -0.11 + i * 0.105, 0.3))
    for i in range(2):
        b.box(plank, (0.9, 0.03, 0.1), (0, 0.175 + i * 0.022, 0.42 + i * 0.125), (-0.18, 0, 0))
    for x in (-0.34, 0.34):
        b.rod(metal, (x, -0.13, 0), (x, -0.11, 0.29), 0.018)
        b.rod(metal, (x, 0.17, 0), (x, 0.13, 0.29), 0.018)
        b.rod(metal, (x, 0.13, 0.27), (x, 0.225, 0.62), 0.016)
        b.rod(metal, (x, -0.14, 0.275), (x, 0.15, 0.275), 0.014)
    b.done("bench")
    save("bench")


def flag():
    """A pennant on six bones that wave in a loop of two seconds."""
    clear()
    y, x = np.mgrid[0:N, 0:N] / N
    over = np.sin(x * TAU * 24) * np.sin(y * TAU * 24)
    cloth, pole = surface("cloth", mix(rgb("#c23a2c"), rgb("#e2604a"), 0.5 + 0.5 * over), over * 0.004, 0.8), material("pole", "#e9dfca", 0.5)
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
    uv = me.uv_layers.new(name="UVMap")
    for l in me.loops:
        uv.data[l.index].uv = me.vertices[l.vertex_index].co.xz * 3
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
    gold = brass()
    b = Build(gold)
    b.rod(gold, (0, 0, 0), (0, 0, 0.42), 0.012, steps=10)
    for k in range(3):
        a = k / 3 * TAU
        c, s = math.cos(a), math.sin(a)
        b.rod(gold, (0, 0, 0.4), (0.2 * c, 0.2 * s, 0.4), 0.008, steps=8)
        cup = [(0.055 * math.sin(t), -0.055 * math.cos(t)) for t in np.linspace(0, math.pi / 2, 8)] + [(0.048 * math.sin(t), -0.048 * math.cos(t)) for t in np.linspace(math.pi / 2, 0, 8)]
        b.spin(gold, cup, (0.2 * c, 0.2 * s, 0.4), (math.pi / 2, 0, a), 20)
    b.done("vane")
    save("vane")


def chosen(*names):
    """The names after "--" on the command line, or all of them."""
    return sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else names


def pines():
    pine("pine", 4, 1.7, 0.52, 1, ("#3f7050", "#9dbb6a"))
    pine("fir", 5, 2.35, 0.55, 2, ("#356455", "#7fae78"))


if __name__ == "__main__":
    os.makedirs(os.path.join(HERE, "art"), exist_ok=True)
    for name in chosen("land", "pond", "slab", "plinth", "tower", "dome", "pines", "rock", "lantern", "bench", "flag", "vane", "tuft"):
        globals()[name]()
