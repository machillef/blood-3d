"""Models every GLB of the lamplighter's yard from scratch: blender -b --factory-startup -P examples/yard/model.py

Every surface has a colour, a normal and a roughness-metallic picture, all made here by code. Blender's Z is up.
"""
import math
import os
import random
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Euler, Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "observatory"))
import model as base  # noqa: E402
from model import TAU, clear, export, material, picture, smooth_noise  # noqa: E402

N = 512


def rgb(code):
    return np.array([int(code[i : i + 2], 16) / 255 for i in (1, 3, 5)])


def mix(a, b, t):
    return a * (1 - t[..., None]) + b * t[..., None]


def step(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def rough_noise(seed, *cells):
    """Several sizes of noise on top of each other, from 0 to 1."""
    out = sum(smooth_noise(N, N, *(c if isinstance(c, tuple) else (c, c)), seed + i) / 2**i for i, c in enumerate(cells))
    return out / sum(1 / 2**i for i in range(len(cells)))


def surface(name, color, height, rough, metal=0.0, deep=1.0, glow=None, strength=1.0):
    """A material from pictures. The normals come from the height, whose edges must fit together."""
    dx = (np.roll(height, -1, 1) - np.roll(height, 1, 1)) * N / 2 * deep
    dy = (np.roll(height, -1, 0) - np.roll(height, 1, 0)) * N / 2 * deep
    n = np.stack([-dx, -dy, np.ones_like(dx)], 2)
    n = n / np.linalg.norm(n, axis=2, keepdims=True) * 0.5 + 0.5
    grid = lambda x: np.broadcast_to(np.asarray(x, float), (N, N))
    m = material(name, "#ffffff", 1, 1, image=picture(name + " colour", color))
    tree = m.node_tree
    b = tree.nodes["Principled BSDF"]

    def add(kind, pixels):
        t = tree.nodes.new("ShaderNodeTexImage")
        t.image = picture(f"{name} {kind}", pixels)
        if kind != "glow":
            t.image.colorspace_settings.name = "Non-Color"
        return t.outputs["Color"]

    bump = tree.nodes.new("ShaderNodeNormalMap")
    tree.links.new(add("normals", n), bump.inputs["Color"])
    tree.links.new(bump.outputs["Normal"], b.inputs["Normal"])
    parts = tree.nodes.new("ShaderNodeSeparateColor")
    tree.links.new(add("roughness", np.stack([np.ones((N, N)), grid(rough), grid(metal)], 2)), parts.inputs["Color"])
    tree.links.new(parts.outputs["Green"], b.inputs["Roughness"])
    tree.links.new(parts.outputs["Blue"], b.inputs["Metallic"])
    if glow is not None:
        tree.links.new(add("glow", glow), b.inputs["Emission Color"])
        b.inputs["Emission Strength"].default_value = strength
    return m


def bricks():
    """Eight rows of worn bricks to a square metre."""
    y, x = np.mgrid[0:N, 0:N] / N
    rows, cols = 12, 4
    row = (y * rows).astype(int)
    u, v = x * cols + row % 2 * 0.5, y * rows
    col = u.astype(int) % cols
    wobble = (rough_noise(3, 9, 23, 51) - 0.5) * 0.09
    edge = np.minimum(np.minimum(u % 1, 1 - u % 1) * 2.7, np.minimum(v % 1, 1 - v % 1)) + wobble
    solid = step(0.07, 0.2, edge)
    pick = np.random.default_rng(11).random((rows, cols, 3))[row, col]
    worn = rough_noise(20, 14, 40, 90)
    height = solid * (0.0085 + 0.004 * pick[..., 0]) + worn * 0.005 * (0.5 + solid)
    color = mix(rgb("#7a3b2b"), rgb("#b8694a"), pick[..., 1])
    color = mix(color, rgb("#4c2b27"), (pick[..., 2] > 0.84) * 0.75)
    color = color * (0.72 + 0.5 * worn)[..., None]
    color = mix(mix(rgb("#8f8475"), rgb("#6c6257"), worn), color, solid)
    # Pale salt that rain washed out of the wall.
    color = mix(color, rgb("#b9a794"), step(0.6, 0.85, rough_noise(41, 3, 7, 30)) * 0.4)
    return surface("bricks", color, height, 0.95 - 0.2 * solid * worn)


def cobbles():
    """Round stones with water in the low places."""
    rnd = np.random.default_rng(5)
    y, x = np.mgrid[0:N, 0:N] / N
    n = 7
    best, second, who = np.full((N, N), 9.0), np.full((N, N), 9.0), np.zeros((N, N), int)
    for j in range(n):
        for i in range(n):
            cx, cy = (i + 0.5 * (j % 2) + 0.5 + rnd.uniform(-0.2, 0.2)) / n, (j + 0.5 + rnd.uniform(-0.17, 0.17)) / n
            dx, dy = (x - cx + 0.5) % 1 - 0.5, (y - cy + 0.5) % 1 - 0.5
            d = np.hypot(dx, dy) * n
            closer = d < best
            second = np.where(closer, best, np.minimum(second, d))
            who = np.where(closer, j * n + i, who)
            best = np.where(closer, d, best)
    gap = second - best
    dome = step(0.03, 0.55, gap) ** 0.6 * (1 - 0.35 * np.clip(best, 0, 1) ** 2)
    pick = rnd.random((n * n, 2))[who]
    fine = rough_noise(60, 20, 60, 120)
    height = dome * (0.022 + 0.008 * pick[..., 0]) + fine * 0.003
    color = mix(rgb("#5d5a5b"), rgb("#918678"), pick[..., 1]) * (0.7 + 0.5 * fine)[..., None]
    color = mix(rgb("#2f2a26"), color, step(0.05, 0.3, gap))
    wet = step(0.42, 0.62, rough_noise(80, 2, 5)) * 0.024
    water = step(-0.001, 0.002, wet - height)
    damp = step(-0.012, 0.0, wet - height)
    height = np.where(wet > height, wet, height)
    color = color * (1 - 0.45 * damp)[..., None]
    return surface("cobbles", color, height, 0.85 - 0.45 * damp - 0.23 * water, deep=0.9)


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


def leaded():
    """Small panes that shine from inside, held by dark lead."""
    y, x = np.mgrid[0:N, 0:N] / N
    a, b = (x * 4 + y * 5) % 1, (x * 4 - y * 5) % 1
    ia, ib = np.floor(x * 4 + y * 5).astype(int) % 9, np.floor(x * 4 - y * 5).astype(int) % 9
    edge = np.minimum(np.minimum(a, 1 - a), np.minimum(b, 1 - b))
    pane = step(0.055, 0.075, edge)
    pick = np.random.default_rng(21).random((9, 9, 2))[ia, ib]
    swirl = rough_noise(190, 8, 19)
    glass = mix(rgb("#ff9d3c"), rgb("#ffcf7a"), pick[..., 0])
    glass = mix(glass, rgb("#d9502a"), (pick[..., 1] > 0.86) * 0.8)
    # Brighter towards the middle, where a candle stands behind it.
    near = np.exp(-(((x - 0.5) / 0.42) ** 2 + ((y - 0.42) / 0.45) ** 2))
    glow = glass * (pane * (0.25 + 0.75 * near) * (0.7 + 0.5 * swirl))[..., None]
    color = mix(rgb("#2b2c30"), glass * 0.35, pane)
    height = (1 - step(0.03, 0.08, edge)) * 0.012 + swirl * 0.004 * pane
    return surface("leaded glass", color, height, 0.5 - 0.35 * pane, 1 - pane, glow=glow, strength=1.7)


def dial():
    """The face of a clock whose hours shine."""
    y, x = np.mgrid[0:N, 0:N] / N * 2 - 1
    r, a = np.hypot(x, y), np.arctan2(x, y) / TAU % 1
    ink = np.zeros((N, N))
    bar = lambda hour, near, far, wide: (abs(((a * 12 - hour + 6) % 12) - 6) * TAU / 12 * r < wide) & (r > near) & (r < far)
    for h in range(12):
        ink = np.maximum(ink, bar(h, 0.6 if h % 3 else 0.54, 0.8, 0.024 if h % 3 else 0.045))
    for m in range(60):
        ink = np.maximum(ink, bar(m / 5, 0.86, 0.91, 0.008))
    ink = np.maximum(ink, (abs(r - 0.94) < 0.008))
    ink = np.maximum(ink, bar(9.9, 0, 0.42, 0.034))
    ink = np.maximum(ink, bar(1.6, 0, 0.66, 0.022))
    ink = np.maximum(ink, r < 0.07)
    soft = ink
    for k in (1, 2):
        soft = sum(np.roll(soft, s, ax) for s in (-k, 0, k) for ax in (0, 1)) / 6
    worn = rough_noise(200, 12, 40)
    color = mix(rgb("#1b2730") * (0.7 + 0.6 * worn)[..., None], rgb("#8fe8dc"), ink)
    halo = np.clip(soft, 0, 1)[..., None]
    return surface("dial", color, -0.006 * soft, 0.35 + 0.25 * worn, 0.0, glow=halo * rgb("#5ff0dc"), strength=1.6)


class Build(base.Build):
    """Boxes get their picture from all six sides, in metres, with the grain along their longest side or along `up`."""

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

    def slab(self, mat, outline, thick, at, turn=(0, 0, 0), bevel=0.01, per_metre=1.0, shift=(0, 0)):
        """A flat shape in x and z, `thick` along y."""
        part = bmesh.new()
        front = [part.verts.new((x, -thick / 2, z)) for x, z in outline]
        part.faces.new(front)
        got = bmesh.ops.extrude_face_region(part, geom=part.faces[:])
        bmesh.ops.translate(part, vec=(0, thick, 0), verts=[v for v in got["geom"] if isinstance(v, bmesh.types.BMVert)])
        bmesh.ops.recalc_face_normals(part, faces=part.faces)
        if bevel:
            bmesh.ops.bevel(part, geom=[e for e in part.edges if abs(e.verts[0].co.y - e.verts[1].co.y) < 1e-6], offset=bevel, segments=2, affect="EDGES", profile=0.6)
        self.wrap(part, per_metre, shift, 2)
        self.join(part, mat, Matrix.LocRotScale(at, Euler(turn), None), True)


def save(name):
    export(os.path.join(HERE, "art", name + ".glb"), images="JPEG")


def arch(wide, high, steps=14):
    """A door shape: straight sides and a round top."""
    r = wide / 2
    top = high - wide / 2
    return [(-r, 0), (r, 0)] + [(r * math.cos(k / steps * math.pi), top + r * math.sin(k / steps * math.pi)) for k in range(steps + 1)]


def yard():
    clear()
    random.seed(3)
    brick, stone, wood, metal, gold = bricks(), cobbles(), planks(), iron(), brass()
    glass, clock = leaded(), dial()
    cap = surface("capstone", mix(rgb("#6f6a66"), rgb("#a39a8d"), rough_noise(210, 6, 17, 50)), rough_noise(220, 9, 25, 70, 120) * 0.012, 0.9)
    b = Build(brick, stone, wood, metal, gold, glass, clock, cap)
    # The ground, on a slab of dressed stone.
    b.box(stone, (5.0, 3.5, 0.12), (0, 0.35, -0.06), bevel=0.02, per_metre=0.62, shift=(0.1, 0.35))
    b.box(cap, (5.2, 3.7, 0.28), (0, 0.35, -0.165), bevel=0.03)
    for side in (-1, 1):
        b.box(wood, (5.36, 0.2, 0.16), (0, 0.35 + side * 1.83, -0.38), bevel=0.02)
        b.box(wood, (0.2, 3.46, 0.16), (side * 2.58, 0.35, -0.38), bevel=0.02)
    # Two walls with stones along their tops.
    b.box(brick, (5.0, 0.3, 3.0), (0, 1.95, 1.5), bevel=0.012, shift=(0, 0), up=2)
    b.box(brick, (0.3, 2.3, 1.9), (-2.35, 0.65, 0.95), bevel=0.012, shift=(0.25, 0), up=2)
    for k in range(9):
        b.box(cap, (0.545, 0.42, 0.13), (-2.22 + k * 0.555, 1.95, 3.06), (0, random.uniform(-0.012, 0.012), random.uniform(-0.015, 0.015)), 0.025)
    for k in range(4):
        b.box(cap, (0.42, 0.56, 0.13), (-2.35, -0.22 + k * 0.568, 1.96), (random.uniform(-0.012, 0.012), 0, random.uniform(-0.015, 0.015)), 0.025)
    for k in range(7):
        b.box(cap, (0.2 if k % 2 else 0.26, 0.42, 0.262), (2.42 if k % 2 else 2.39, 1.93, 0.135 + k * 0.268), bevel=0.022)
    # The door in its stone arch.
    at, wide, high = -0.95, 1.0, 2.0
    b.slab(wood, arch(wide, high), 0.1, (at, 1.78, 0.0), bevel=0.008, per_metre=1.0, shift=(0.1, 0))
    n = 11
    for k in range(n):
        # Wedges with a narrow joint between them.
        inner, outer = wide / 2 - 0.01, wide / 2 + 0.23
        ends = [(k / n * math.pi + 0.004 / q, (k + 1) / n * math.pi - 0.004 / q, q) for q in (inner, outer)]
        outline = [(q * math.cos(a), q * math.sin(a)) for a, q in ((ends[0][0], inner), (ends[1][0], outer), (ends[1][1], outer), (ends[0][1], inner))]
        b.slab(cap, outline, 0.26, (at, 1.76, high - wide / 2), bevel=0.016, shift=(random.random(), random.random()))
    for side in (-1, 1):
        for k in range(5):
            b.box(cap, (0.28 if k % 2 else 0.22, 0.26, 0.292), (at + side * (wide / 2 + (0.13 if k % 2 else 0.1)), 1.76, 0.15 + k * 0.3), bevel=0.02)
    b.box(cap, (1.5, 0.5, 0.1), (at, 1.6, 0.05), bevel=0.02)
    for z in (0.45, 1.35):
        b.box(metal, (0.78, 0.02, 0.075), (at - 0.08, 1.722, z), bevel=0.006, per_metre=2)
        b.spin(metal, [(0, 0), (0.062, 0), (0.062, 0.02), (0, 0.024)], (at + 0.31, 1.732, z), (math.pi / 2, 0, 0), 20)
        for k in range(5):
            b.spin(metal, [(0, 0.022), (0.012, 0.019), (0.021, 0.008), (0.022, 0)][::-1], (at - 0.4 + k * 0.165, 1.714, z), (math.pi / 2, 0, 0), 12)
    ring = [(0.075 + 0.012 * math.cos(t / 10 * TAU), 0.012 * math.sin(t / 10 * TAU)) for t in range(11)]
    b.spin(gold, ring, (at + 0.32, 1.7, 0.92), (math.pi / 2 - 0.12, 0, 0), 32)
    b.spin(gold, [(0, 0), (0.045, 0), (0.045, 0.012), (0.02, 0.03), (0, 0.034)], (at + 0.32, 1.73, 1.0), (math.pi / 2, 0, 0), 24)
    # The window.
    x, z, w, h = 1.05, 1.72, 0.86, 1.06
    part = bmesh.new()
    uv = part.loops.layers.uv.new("UVMap")
    f = part.faces.new([part.verts.new(p) for p in [(-w / 2, 0, -h / 2), (w / 2, 0, -h / 2), (w / 2, 0, h / 2), (-w / 2, 0, h / 2)]])
    for l, c in zip(f.loops, [(0, 0), (1, 0), (1, 1), (0, 1)]):
        l[uv].uv = c
    b.join(part, glass, Matrix.Translation((x, 1.785, z)), False)
    for side in (-1, 1):
        b.box(wood, (0.09, 0.14, h + 0.16), (x + side * (w / 2 + 0.02), 1.76, z), bevel=0.012)
        b.box(wood, (w + 0.02, 0.14, 0.09), (x, 1.762, z + side * (h / 2 + 0.03)), bevel=0.012)
    b.box(metal, (0.03, 0.04, h), (x, 1.765, z), bevel=0.006, per_metre=2)
    b.box(cap, (w + 0.36, 0.3, 0.11), (x, 1.72, z - h / 2 - 0.13), bevel=0.022)
    b.box(cap, (w + 0.4, 0.22, 0.2), (x, 1.79, z + h / 2 + 0.19), bevel=0.022)
    # The clock.
    cx, cz, r = at, 2.615, 0.285
    b.spin(gold, [(r - 0.02, 0.05), (r, 0.075), (r + 0.045, 0.07), (r + 0.06, 0.04), (r + 0.06, 0), (0, 0)], (cx, 1.8, cz), (math.pi / 2, 0, 0), 64, repeat=(6, 1))
    part = bmesh.new()
    uv = part.loops.layers.uv.new("UVMap")
    f = part.faces.new([part.verts.new((r * math.cos(k / 48 * TAU), 0, r * math.sin(k / 48 * TAU))) for k in range(48)])
    for l in f.loops:
        l[uv].uv = (0.5 + l.vert.co.x / r / 2, 0.5 + l.vert.co.z / r / 2)
    b.join(part, clock, Matrix.Translation((cx, 1.75, cz)), False)
    b.done("yard")
    save("yard")


def lantern():
    """Stands on the ground, or hangs from its ring."""
    clear()
    metal, gold = iron(), brass()
    glass = material("candle glass", "#7a4a18", 0.3, glow="#ffa63c", strength=1.6)
    b = Build(metal, gold, glass)
    b.spin(metal, [(0, 0), (0.115, 0), (0.125, 0.012), (0.12, 0.03), (0.1, 0.045), (0, 0.045)], steps=6, smooth=False, repeat=(2, 0.5))
    b.spin(metal, [(0.1, 0.27), (0.14, 0.272), (0.145, 0.285), (0.06, 0.36), (0.035, 0.375), (0.03, 0.4), (0, 0.405)], steps=6, smooth=False, repeat=(2, 0.7))
    for k in range(6):
        a = k / 6 * TAU
        b.rod(metal, (0.103 * math.cos(a), 0.103 * math.sin(a), 0.03), (0.103 * math.cos(a), 0.103 * math.sin(a), 0.28), 0.0085, steps=8)
    for z in (0.12, 0.2):
        for k in range(6):
            a, c = k / 6 * TAU, (k + 1) / 6 * TAU
            b.rod(metal, (0.103 * math.cos(a), 0.103 * math.sin(a), z), (0.103 * math.cos(c), 0.103 * math.sin(c), z), 0.005, steps=6)
    b.spin(glass, [(0, 0.05), (0.03, 0.05), (0.045, 0.1), (0.04, 0.16), (0.018, 0.2), (0.0, 0.215)], steps=24)
    ring = [(0.035 + 0.006 * math.cos(t / 8 * TAU), 0.006 * math.sin(t / 8 * TAU)) for t in range(9)]
    b.spin(gold, ring, (0, 0, 0.436), (math.pi / 2, 0, 0), 24)
    b.done("lantern", 30)
    save("lantern")


def bracket():
    """An iron arm for the wall behind it. The hook is at its origin."""
    clear()
    metal = iron()
    b = Build(metal)
    b.box(metal, (0.09, 0.03, 0.46), (0, 0.735, 0.02), bevel=0.008, per_metre=2)
    b.rod(metal, (0, 0.73, 0.16), (0, -0.05, 0.16), 0.017, steps=12)
    points = [Vector((0, 0.72 - 0.58 * math.sin(t / 12 * TAU / 4), -0.16 + 0.31 * (1 - math.cos(t / 12 * TAU / 4)))) for t in range(13)]
    for p, q in zip(points, points[1:]):
        b.rod(metal, p, q + (q - p) * 0.12, 0.012, steps=10)
    curl = [Vector((0, -0.05 - 0.05 * math.sin(t / 10 * TAU * 0.75), 0.11 + 0.05 * math.cos(t / 10 * TAU * 0.75))) for t in range(11)]
    for p, q in zip(curl, curl[1:]):
        b.rod(metal, p, q + (q - p) * 0.12, 0.012, steps=10)
    b.rod(metal, (0, 0, 0.165), (0, 0, 0.0), 0.007, steps=8)
    b.done("bracket")
    save("bracket")


def goods():
    """What waits in the yard: a barrel, a crate, a wheel and a ladder, one file each."""
    for name in ("barrel", "crate", "wheel", "ladder"):
        clear()
        random.seed(7)
        wood, metal = planks("timber", "#4d311f", "#9a6b43", 6 if name == "barrel" else 3), iron()
        b = Build(wood, metal)
        if name == "barrel":
            side = [(0.27 + 0.075 * math.sin(k / 10 * math.pi), 0.88 * k / 10) for k in range(11)]
            b.spin(wood, [(0, 0.0)] + side[:1] + side[1:] + [(0.245, 0.88), (0.24, 0.84), (0, 0.84)], steps=48, repeat=(3, 1))
            for z in (0.07, 0.27, 0.61, 0.81):
                r = 0.27 + 0.075 * math.sin(z / 0.88 * math.pi)
                s = 0.27 + 0.075 * math.sin((z + 0.05) / 0.88 * math.pi)
                b.spin(metal, [(r - 0.01, z), (r + 0.01, z), (s + 0.01, z + 0.05), (s - 0.01, z + 0.05)], steps=48, repeat=(5, 0.15), smooth=False)
        if name == "crate":
            s = 0.62
            b.box(wood, (s - 0.05, s - 0.05, s - 0.05), (0, 0, s / 2), bevel=0.005, per_metre=1.6)
            for i in (-1, 1):
                for j in (-1, 1):
                    k = s / 2 - 0.035
                    b.box(wood, (0.08, 0.08, s), (i * k, j * k, s / 2), bevel=0.008)
                    b.box(wood, (s - 0.1, 0.07, 0.08), (0, i * (k + 0.004), s / 2 + j * k), bevel=0.008)
                    b.box(wood, (0.07, s - 0.1, 0.08), (i * (k + 0.004), 0, s / 2 + j * k), bevel=0.008)
            for i in (-1, 1):
                b.box(wood, (0.07, 0.03, 0.72), (0, i * (s / 2 - 0.012), s / 2), (0, math.pi / 4, 0), 0.006)
                b.box(wood, (0.03, 0.07, 0.72), (i * (s / 2 - 0.012), 0, s / 2), (math.pi / 4, 0, 0), 0.006)
        if name == "wheel":
            r = 0.5
            b.spin(wood, [(r - 0.075, -0.035), (r, -0.035), (r, 0.035), (r - 0.075, 0.035), (r - 0.075, -0.035)], (0, 0, r + 0.012), (math.pi / 2, 0, 0), 64, repeat=(1, 0.3), smooth=False)
            b.spin(metal, [(r - 0.002, -0.032), (r + 0.012, -0.032), (r + 0.012, 0.032), (r - 0.002, 0.032)], (0, 0, r + 0.012), (math.pi / 2, 0, 0), 64, repeat=(8, 0.2), smooth=False)
            b.spin(wood, [(0, -0.09), (0.05, -0.09), (0.085, -0.05), (0.085, 0.05), (0.05, 0.09), (0, 0.09)], (0, 0, r + 0.012), (math.pi / 2, 0, 0), 32)
            b.spin(metal, [(0.03, -0.1), (0.058, -0.1), (0.058, -0.082), (0.03, -0.08)], (0, 0, r + 0.012), (math.pi / 2, 0, 0), 32)
            for k in range(10):
                a = (k + 0.5) / 10 * TAU
                c, s = math.cos(a), math.sin(a)
                b.rod(wood, (0.07 * c, 0, r + 0.012 + 0.07 * s), ((r - 0.06) * c, 0, r + 0.012 + (r - 0.06) * s), 0.024, 0.019, 12)
        if name == "ladder":
            for i in (-1, 1):
                b.box(wood, (0.045, 0.075, 2.5), (i * 0.21, 0, 1.25), bevel=0.01)
            for k in range(8):
                b.rod(wood, (-0.21, 0, 0.22 + k * 0.295), (0.21, 0, 0.22 + k * 0.295), 0.018, steps=12)
        b.done(name)
        save(name)


if __name__ == "__main__":
    yard(), lantern(), bracket(), goods()
