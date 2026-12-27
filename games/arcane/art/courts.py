"""Build the static court from the same centreline and foundations as the game.

Run in the Blender MCP background operator via models.build. No external images.
The walkable strip stays level. All world-space pairs below are Blender (X, Y).
"""

import json
import math
import random
from math import cos, sin, tau
from pathlib import Path

import numpy as np

from craft import Batch, radial, tint
from lightmap import bake, emission, irradiance, occlusion, radiance
from materials import (
    clear_scene,
    socket,
    export_glb,
    fbm,
    mat_bronze,
    mix,
    pbr_surface,
    rgb,
    smooth_noise,
    smoothstep,
)

HERE = Path(__file__).resolve().parent
BOUNDS = (-20, -13, 40, 32)
SLATE = ("#aaa89c", "#969688", "#aaa698", "#b5b2a4", "#8d958e", "#a39e95")
BRASS = "#d4ae70"

# The ash on the west bank is turning, the far bank still has its summer leaves.
TREES = [
    (-12.15, 3.32, 1.28, 0),
    (-10.51, 7.63, 1.18, 2),
    (-6.95, 6.33, 0.86, 1),
    (-5.58, 9.62, 1.15, 2),
    (-3.08, 10.6, 0.99, 2),
    (3.27, 10.78, 1.17, 2),
    (5.85, 9.44, 1.35, 1),
    (8.23, 8.44, 1.36, 2),
    (11.21, 4.11, 1.17, 0),
    (13.55, 0.87, 0.97, 2),
    (-13.49, -1.49, 1.37, 2),
    (-10.75, -6.86, 0.96, 1),
    (-8.56, -8.36, 1.02, 0),
    (10.69, -7.45, 1.33, 1),
    (12.73, -3.98, 0.86, 2),
    (8.13, -8.42, 0.87, 0),
    (-14.76, 6.91, 1.38, 1),
    (14.83, 6.6, 1.5, 2),
]


def turf(seed, n):
    """A tile of tapered brush strokes. Vary their direction with the local lie."""
    rng = np.random.default_rng(seed)
    blades = np.zeros((n, n))
    field = fbm(seed, 6, 14, 33, n=n)
    for _ in range(14):
        x, y = rng.integers(n, size=(2, 520))
        angle = field[y, x] * tau + rng.normal(0, 0.64, len(x))
        width = rng.uniform(0.65, 1.79, len(x))[:, None]
        length = rng.uniform(4, 17, len(x))[:, None]
        tint = rng.uniform(-0.78, 0.61, len(x))[:, None]
        u, v = np.mgrid[-2:3, 0:15].reshape(2, -1)
        t = v / length
        off = u + t * t * 2
        a, b = np.cos(angle[:, None]), np.sin(angle[:, None])
        px = np.rint(x[:, None] + v * a + off * b).astype(int) % n
        py = np.rint(y[:, None] + v * b - off * a).astype(int) % n
        alpha = np.clip(width * (1 - t) - np.abs(u) * 0.58, 0, 1)
        np.add.at(blades, (py, px), alpha * tint)
    return np.clip(blades, -0.61, 0.49)


def grain(name, seed, n=256, moss=False):
    """Fine repeating mineral or soil relief. Vertex paint carries the broad colours."""
    bed = fbm(seed, 3, 9, 18, n=n)
    grit = fbm(seed + 1, 31, 80, 142, n=n)
    stain = fbm(seed + 2, (11, 4), (32, 14), n=n)
    split = np.abs(stain - 0.49)
    crack = (1 - smoothstep(0.003, 0.021, split)) * smoothstep(0.49, 0.61, bed)
    wear = 0.42 * bed + 0.41 * grit + 0.17 * stain
    start = "#938c76" if moss else "#a8a297"
    albedo = mix(rgb(start), rgb("#fffef4"), np.clip(wear * 1.35, 0, 1))
    if moss:
        # Soil and moss carry no stone fractures.
        stroke = turf(seed, n) if n >= 512 else np.zeros_like(bed)
        albedo *= (0.99 + stroke * 0.64 + (grit - 0.5) * 0.27)[..., None]
        height = bed * 0.016 + grit * 0.013 + stroke * 0.0037
    else:
        albedo *= (1 - crack * 0.31)[..., None]
        height = bed * 0.009 + grit * 0.004 + stain * 0.003 - crack * 0.006
    mat = pbr_surface(name, albedo, height, 0.56 + 0.32 * grit, depth=0.86)
    mat.use_backface_culling = True
    return mat


class Site:
    def __init__(self, road="road", prefix=""):
        scene = json.loads((HERE.parent / "scene.json").read_text())
        self.air = scene["environment"]
        self.sources = scene["lights"]
        self.nodes = nodes = {n["id"]: n for n in scene["nodes"]}
        data = nodes[road]["shape"]
        if data["steps"] != 1:
            raise ValueError("Bake the route samples before laying stones")
        self.path = np.array([(x, -z) for x, _, z in data["points"]])
        self.half = data["width"] / 2
        self.steps = np.r_[0, np.cumsum(np.linalg.norm(np.diff(self.path, axis=0), axis=1))]
        self.length = self.steps[-1]
        self.pads = [
            (nodes[f"{prefix}pad-{i}"]["position"][0], -nodes[f"{prefix}pad-{i}"]["position"][2])
            for i in range(8)
        ]
        # Bisectors keep offset curves continuous at a bend. The miter
        # preserves the marked width even when the samples are far apart.
        direction = np.diff(self.path, axis=0) / np.diff(self.steps)[:, None]
        left = np.stack((-direction[:, 1], direction[:, 0]), axis=1)
        normals = np.vstack((left[0], left[1:] + left[:-1], left[-1]))
        self.offsets = normals / np.sum(normals * np.vstack((left[0], left)), axis=1)[:, None]
        self.obstacles = []
        self.lights = []

    def point(self, distance, lateral):
        i = max(0, min(len(self.path) - 2, int(np.searchsorted(self.steps, distance)) - 1))
        t = (distance - self.steps[i]) / (self.steps[i + 1] - self.steps[i])
        a = self.path[i] + self.offsets[i] * lateral
        b = self.path[i + 1] + self.offsets[i + 1] * lateral
        return tuple(a + (b - a) * t)

    def distance(self, x, y):
        nearest = np.full_like(x, np.inf, dtype=float)
        for a, b in zip(self.path, self.path[1:]):
            dx, dy = b - a
            u, v = x - a[0], y - a[1]
            k = np.clip((u * dx + v * dy) / (dx * dx + dy * dy), 0, 1)
            nearest = np.minimum(nearest, (u - dx * k) ** 2 + (v - dy * k) ** 2)
        return np.sqrt(nearest)

    def clear(self, x, y):
        d = self.distance(x, y) - self.half
        for px, py in self.pads:
            d = np.minimum(d, np.hypot(x - px, y - py) - 0.86)
        for px in (-10.1, 10.2):
            d = np.minimum(d, np.hypot(x - px, y) - 1.28)
        return d

    def solid(self, x, y, w, d, height):
        self.obstacles.append((x, y, w * 0.5, d * 0.5, height))

    def ambient(self):
        """Integrate the visible hemisphere above each patch of soil.

        The height field contains fixed stone, curbs and roots. It never sees a
        tower, a changing canopy, a creature, a spell or a directional shadow.
        """
        x0, y0, w, h = BOUNDS
        n = 512
        y, x = np.mgrid[:n, :n].astype(np.float32)
        x = (x + 0.5) * w / n + x0
        y = (y + 0.5) * h / n + y0
        heights = np.zeros_like(x)
        for cx, cy, rx, ry, z in self.obstacles:
            i, j = int((cx - x0 - rx) / w * n) - 1, int((cy - y0 - ry) / h * n) - 1
            box = np.s_[
                max(0, j) : max(0, j + int(2 * ry * n / h) + 4),
                max(0, i) : max(0, i + int(2 * rx * n / w) + 4),
            ]
            r2 = ((x[box] - cx) / rx) ** 2 + ((y[box] - cy) / ry) ** 2
            heights[box] = np.maximum(heights[box], z * np.clip((1.0 - r2) * 3, 0, 1))
        blocked = np.zeros_like(x)
        for angle in np.arange(16) * tau / 16:
            horizon = np.zeros_like(x)
            for dist in (0.09, 0.17, 0.29, 0.44, 0.65, 0.95, 1.35, 1.9, 2.65, 3.65, 5):
                dx, dy = round(cos(angle) * dist * n / w), round(sin(angle) * dist * n / h)
                dz = np.maximum(0, np.roll(heights, (dy, dx), (0, 1)) - 0.018)
                if dy > 0:
                    dz[:dy] = 0
                if dy < 0:
                    dz[dy:] = 0
                if dx > 0:
                    dz[:, :dx] = 0
                if dx < 0:
                    dz[:, dx:] = 0
                horizon = np.maximum(horizon, dz * dz / (dist * dist + dz * dz) / (1 + 0.47 * dist))
            blocked += horizon / 16
        return np.maximum(0.22, 1.0 - 1.52 * blocked)


def quartzite():
    """A bank of hand-cut flags. The top four rows meet the grass along +V."""
    n = 512
    y, x = np.mgrid[:n, :n] + 0.5
    u, v = (x % 128 - 5) / 118, (y % 64 - 5) / 54
    tile = (y // 64) * 4 + x // 128
    vein = fbm(236, (9, 20), 31, 74, 190, n=n)
    grit = fbm(713, 68, 154, 301, n=n)
    ruin = fbm(53, 18, 53, 181, n=n)
    joint = np.minimum(np.minimum(u, 1 - u) * 1.7, np.minimum(v, 1 - v))
    # A few stones have a deep, meandering cleft starting at one joint.
    line = (
        0.5
        + 0.24 * np.cos(tile * 9)
        + np.sin(tile * 5.3) * (0.38 - 0.74 * v)
        + 0.29 * (vein - 0.5)
        + 0.073 * (grit - 0.5)
    )
    split = (1 - smoothstep(0.003, 0.018, np.abs(u - line))) * smoothstep(0.68, 0.93, v + 0.69 * np.cos(tile))
    pits = smoothstep(0.64, 0.86, grit) * smoothstep(0.46, 0.69, ruin)
    edge = 1 - smoothstep(0.014, 0.17, joint + 0.22 * (grit - 0.5))
    moss = smoothstep(
        0.69, 0.94, v + 0.18 * np.sin(tile * 4.7) + 0.92 * (ruin - 0.52) + 0.61 * (grit - 0.55)
    ) * (y >= n / 2)
    stain = smoothstep(0.42, 0.75, vein + 0.23 * (ruin - 0.4))
    rock = mix(rgb("#d0c5b8"), rgb("#fffdf7"), 0.21 + 0.67 * stain)
    rock *= (1.02 + 0.23 * (grit - 0.5) - 0.31 * edge - 0.59 * split - 0.31 * pits)[..., None]
    colour = mix(rock, mix(rgb("#41492d"), rgb("#97aa54"), grit), moss)
    relief = vein * 0.005 + grit * 0.002 - edge * 0.004 - pits * 0.003 - split * 0.008 + moss * 0.005
    flags = pbr_surface(
        "Ochre quartzite", colour, relief, 0.63 - 0.24 * stain + 0.21 * grit + 0.22 * moss, depth=0.72
    )
    flags.use_backface_culling = True
    return flags


def flagstones(site, stone, inlay, rng):
    """Broken staggered courses follow the local tangent of the actual route."""

    tiles = random.Random(524)
    uv = []

    def pave(outline, z, colour, side):
        first = len(stone.points)
        stone.slab(outline, -0.055, z, colour, 0.023)
        # Rotate the local patch along the course. Mirror its banks so all
        # grass grows in from the soil and the clear stripe follows the route.
        tile = tiles.randrange(16) + (16 if side else 0)
        a = np.asarray(outline[1]) - outline[0]
        coords = np.asarray(stone.points[first:])[:, :2] @ np.array([[a[0], -a[1]], [a[1], a[0]]])
        coords = (coords - coords.min(axis=0)) / np.maximum(np.ptp(coords, axis=0), 0.0001)
        coords[: len(outline)] = 0.5 + 1.05 * (coords[: len(outline)] - 0.5)
        if side < 0:
            coords[:, 1] = 1 - coords[:, 1]
        if tiles.randrange(2):
            coords[:, 0] = 1 - coords[:, 0]
        uv.extend(((tile % 4 * 128 + 5, tile // 4 * 64 + 5) + coords * (118, 54)) / 512)

    def seam(row, d):
        return (row / 3 * 2 - 1) * site.half + 0.049 * sin(1.9 * d + row * 3) + 0.022 * cos(d * 4 + row)

    for row in range(3):
        d = -rng.uniform(0, 0.64)
        while d < site.length:
            end = d + rng.uniform(0.64, 1.19)

            def at(t, u):
                s = d + (end - d) * t
                return site.point(s, seam(row, s) * (1 - u) + seam(row + 1, s) * u)

            chip = rng.uniform(0.04, 0.16)
            poly = [
                at(0.011, 0.026),
                at(0.53, 0.007),
                at(0.962, 0.014),
                at(0.991, 0.071),
                at(0.988, 1 - chip),
                at(0.99 - chip, 0.982),
                at(0.48, 0.993),
                at(0.012, 0.981),
            ]
            colour = rng.choice(["#b9a689", "#b2a48d", "#bfa889", "#a89981", "#c8b79d", "#bfaa8d"])
            height = rng.uniform(0.047, 0.079)
            # Worn tops sit above the darker, lichen-stained haunch.
            value = rng.uniform(0.84, 1.09)
            pave(poly, height, tint(colour, value), row - 1)
            if row == 1 and int(d / 5.4) != int(end / 5.4) and end < site.length - 1:
                for sign in (-1, 1):
                    arrow = [
                        at(0.27, 0.5 + sign * 0.34),
                        at(0.39, 0.5 + sign * 0.39),
                        at(0.8, 0.5),
                        at(0.55, 0.5),
                    ]
                    inlay.slab(arrow, height, height + 0.018, "#edcf8b", 0.008)
                inlay.slab(
                    [at(0.23, 0.5), at(0.34, 0.64), at(0.46, 0.5), at(0.34, 0.36)],
                    height,
                    height + 0.016,
                    "#fff3b5",
                    0.006,
                )
            d = end
    for side in (-1, 1):
        d = 0
        while d < site.length:
            length = rng.uniform(0.38, 0.83)
            if rng.random() < 0.87:
                offset = side * (site.half + rng.uniform(0.02, 0.065))
                w = side * rng.uniform(0.1, 0.2)
                poly = [
                    site.point(d + 0.018, offset),
                    site.point(d + length - 0.02, offset),
                    site.point(d + length - 0.04, offset + w),
                    site.point(d + 0.025, offset + w),
                ]
                pave(poly, rng.uniform(0.054, 0.114), rng.choice(SLATE), side)
            d += length
    for d in np.arange(0, site.length, 0.3):
        site.solid(*site.point(d, 0), 0.63, 1.75, 0.085)

    return uv


def terrain(site, casters=None):
    x0, y0, w, h = BOUNDS
    nx, ny = 132, 108
    y, x = np.mgrid[:ny, :nx].astype(float)
    x, y = x * w / (nx - 1) + x0, y * h / (ny - 1) + y0
    clear = site.clear(x, y)
    line = site.distance(x, y)
    grain_map = smooth_noise(nx, ny, 44, 38, 21)
    roll = smooth_noise(nx, ny, 13, 12, 697)
    canopy = smooth_noise(nx, ny, 6, 5, 905)
    margin = smoothstep(0.01, 0.5, clear)
    value = 0.46 * grain_map + 0.35 * roll + 0.19 * canopy
    grass = mix(rgb("#254544"), rgb("#92a350"), smoothstep(0.25, 0.73, value))
    grass = mix(grass, rgb("#527b55"), smoothstep(0.51, 0.84, canopy) * 0.7)
    soil = mix(rgb("#463b32"), rgb("#997253"), grain_map)
    wear = clear + 1.21 * (grain_map - 0.46) + 0.74 * (canopy - 0.43)
    colour = mix(soil, grass, smoothstep(-0.04, 0.51, wear))
    colour = mix(colour, rgb("#798650"), smoothstep(0.51, 0.82, roll) * 0.46)
    fringe = smoothstep(4.2, 9.3, np.maximum(abs(y), abs(x) - 5))
    colour *= (1.0 - 0.37 * fringe)[..., None]
    relief = margin * ((roll - 0.3) * 0.31 + (grain_map - 0.5) * 0.105 + fringe * canopy * 1.14)
    relief -= 0.045 * (1 - margin)
    # Sunken reflecting pool at the foot of the old aqueduct.
    pool = ((x - 0.5) / 3.49) ** 2 + ((y - 8.1) / 2.05) ** 2
    relief -= (1 - smoothstep(0.84, 1.45, pool)) * 0.85
    relief -= 0.51 * smoothstep(5.35, 7.82, -y)
    if casters is None:
        return relief
    colour = np.where((pool < 1.18)[..., None], rgb("#364748"), colour)
    colour *= (0.84 + 0.16 * smoothstep(0.4, 1.8, line))[..., None]
    colour = np.where(colour < 0.04045, colour / 12.92, ((colour + 0.055) / 1.055) ** 2.4)
    ground = grain("Lichen", 552, 512, True)
    shade = site.ambient()
    occlusion([ground], shade)
    # Trace to each lightmap texel and apply the pigment in the shader.
    n = len(shade)
    j, i = np.mgrid[:n, :n].astype(np.float32)
    cols, rows = np.rint(i * (nx - 1) / n).astype(int), np.rint(j * (ny - 1) / n).astype(int)
    points = np.stack([x0 + (i + 0.5) * w / n, y0 + (j + 0.5) * h / n, relief[rows, cols]], axis=2).astype(
        np.float32
    )
    ground["blood_irradiance"] = True
    light = irradiance(points, np.array([0, 0, 1], np.float32), site.lights, casters)
    emission([ground], radiance(light * 0.25), strength=4)
    lawn = Batch("Terrace", ground, 0.215, True)
    lawn.points = np.stack([x, y, relief], axis=-1).reshape(-1, 3).tolist()
    lawn.colours = colour.reshape(-1, 3).tolist()
    for row in range(ny - 1):
        for col in range(nx - 1):
            i = row * nx + col
            lawn.faces.append((i, i + 1, i + nx + 1, i + nx))
    lawn.object(atlas=BOUNDS)
    return relief


def ground_z(heights, x, y):
    x0, y0, w, h = BOUNDS
    ny, nx = heights.shape
    i, j = (x - x0) / w * (nx - 1), (y - y0) / h * (ny - 1)
    col, row = int(i), int(j)
    a, b = i - col, j - row
    return ((1 - a) * heights[row, col] + a * heights[row, col + 1]) * (1 - b) + (
        (1 - a) * heights[row + 1, col] + a * heights[row + 1, col + 1]
    ) * b


def aqueduct(site, stone, iron, light, rng):
    """The old spillway at the head of the pool and a pair of ruined arcades."""
    rock = lambda: rng.choice(SLATE)

    def pier(x, y, r, h, lit=False):
        site.solid(x, y, 2.28 * r, 2.28 * r, h)
        stone.block(x, y, -0.14, 2.34 * r, 2.30 * r, 0.48, rock(), 0.065)
        stone.block(x, y, 0.33, 2.02 * r, 2.0 * r, 0.18, rock())
        n = max(2, round((h - 0.6) / 0.48))
        step = (h - 0.55) / n
        for k in range(n):
            stone.block(
                x,
                y,
                0.5 + k * step,
                1.66 * r,
                1.66 * r,
                step - 0.016,
                rock(),
                0.031,
                rng.uniform(-0.029, 0.029),
            )
        stone.block(x, y, h - 0.05, 1.98 * r, 1.98 * r, 0.16, rock())
        stone.block(x, y, h + 0.1, 2.28 * r, 2.28 * r, 0.16, rock())
        for sign in (-1, 1):
            stone.block(x + 0.57 * r * sign, y - 0.85 * r, 0.42, 0.31 * r, 0.33 * r, h - 0.25, rock())
        if lit:
            # Set the far bowls on projecting brackets. The crown stones
            # of each arch occupy the top of its pier.
            if y > 0:
                h -= 0.54
                for side in [-1, 1]:
                    u = x + side * 0.126
                    iron.beam((u, y - 0.41, h + 0.2), (u, y - 1.07, h + 0.2), 0.057, BRASS, 0.04, 5)
                    iron.beam((u, y - 0.41, h - 0.18), (u, y - 0.965, h + 0.18), 0.046, BRASS, 0.058, 5)
                y -= 0.97
            site.lights.append(((x, y, h + 1.06), (8.6, 2.69, 0.52), 4.35))
            iron.lathe(
                x,
                y,
                [
                    (0.226, h + 0.221),
                    (0.25, h + 0.29),
                    (0.128, h + 0.39),
                    (0.147, h + 0.465),
                    (0.31, h + 0.64),
                    (0.35, h + 0.68),
                    (0.35, h + 0.75),
                ],
                "#aa9786",
                10,
            )
            iron.lathe(
                x,
                y,
                [
                    (0.35, h + 0.67),
                    (0.371, h + 0.687),
                    (0.369, h + 0.729),
                    (0.35, h + 0.754),
                    (0.304, h + 0.754),
                ],
                BRASS,
                10,
                caps=False,
            )
            light.lathe(x, y, [(0.316, h + 0.75), (0.227, h + 0.78), (0.12, h + 0.795)], "#ffac54", 10)
            for i in range(6):
                a = i * 2.381 + x
                u, v, w = radial(x, y, 0.219, a, h + 0.801)
                iron.beam(
                    (u, v, w - 0.043), radial(x, y, 0.089, a - 0.81, w + 0.064), 0.051, "#3d2521", 0.041, 5
                )
                light.beam(
                    (u, v, w + 0.005), radial(x, y, 0.126, a - 0.73, w + 0.069), 0.017, "#ffffff", 0.007, 4
                )
            for k in range(5):
                a = k * tau / 5
                iron.beam(
                    radial(x, y, 0.287, a, h + 0.59),
                    radial(x, y, 0.364, a, h + 0.951),
                    0.044,
                    BRASS,
                    0.016,
                    4,
                )

    def arch(x, y, z, r, segments=13, fallen=False):
        for i in range(segments):
            if fallen and 2 <= i < segments - 3:
                continue
            a, b = (i + 0.018) * math.pi / segments, (i + 0.982) * math.pi / segments
            stone.wedge(x, y, z, r, r + 0.38, a, b, 0.75, rock())
            stone.wedge(x, y - 0.37, z, r - 0.04, r + 0.09, a, b, 0.15, tint(rock(), 1.22))
            if i == segments // 2:
                iron.wedge(x, y - 0.48, z, r - 0.12, r + 0.43, a - 0.02, b + 0.02, 0.12, "#c7b08b")
        if not fallen:
            for k in range(-3, 4):
                stone.block(
                    x + k * (2 * r + 1) / 7, y, z + r + 0.36, (2 * r + 1) / 7 - 0.017, 0.92, 0.19, rock()
                )

    # The dark recess behind the central cascade makes the water read from a distance.
    for x in (-1.55, 2.55):
        pier(x, 9.05, 0.55, 1.82, True)
    arch(0.5, 9.07, 1.66, 1.55)
    stone.block(0.5, 9.55, -0.48, 3.32, 0.49, 3.56, "#343f45")
    # Caged springhead. Bronze tracery catches light in the mouth of the arch.
    for i in range(-4, 5):
        x = 0.5 + i * 0.32
        top = 1.68 + math.sqrt(1.55**2 - (i * 0.32) ** 2)
        iron.beam((x, 9.25, 0.7), (x, 9.25, top), 0.046, BRASS, 0.056, 5)
    for i in range(18):
        a, b = i * tau / 18, (i + 1) * tau / 18
        iron.wedge(0.5, 9.12, 2.01, 0.473, 0.545, a, b, 0.094, BRASS)
        if i % 2 == 0:
            iron.wedge(0.5, 9.13, 2.01, 0.53, 0.81, a - 0.06, a + 0.06, 0.108, BRASS)
    for i in range(3):
        stone.block(0.5, 8.97 - 0.48 * i, 0.51 - 0.23 * i, 3.12 + i * 0.23, 0.59, 0.29, rock())
    stone.block(0.5, 8.91, 0.73, 2.68, 0.5, 0.39, "#556565")
    for x in (-0.82, -0.1, 1.06, 1.82):
        stone.block(x, 8.82, 0.85, 0.22, 0.47, 0.42, "#5a675b", 0.04)
        stone.block(x, 8.83, 1.18, 0.29, 0.53, 0.179, "#827f6e", 0.034)
    for x in (-1.0, 2.0):
        for k in range(3):
            stone.block(x, 8.41 - 0.54 * k, -0.13, 0.34, 0.53, 1.10 - 0.25 * k, rock())
    # Flank the court asymmetrically. Leave the skyward silhouette of each tower unobstructed.
    for x, y, height in [
        (-12, 6.92, 2.38),
        (-8.58, 6.94, 1.88),
        (-5.08, 6.95, 1.12),
        (4.95, 7.18, 1.54),
        (8.52, 7.16, 2.09),
        (12.08, 7.16, 1.75),
    ]:
        pier(x, y, 0.49, height, x in (-8.58, 4.95, 12.08))
    arch(-10.29, 6.94, 1.89, 1.26, 11)
    arch(-6.85, 6.95, 1.39, 1.28, 11, True)
    arch(6.73, 7.17, 1.79, 1.35, 11, True)
    arch(10.28, 7.17, 1.92, 1.34, 11)
    for x, y in [(-10.25, 6.94), (-6.84, 6.94), (6.7, 7.17), (10.35, 7.17)]:
        for k in range(4):
            stone.block(x + (k - 1.5) * 0.72, y, -0.21, 0.702, 0.69, 0.72 + rng.uniform(-0.15, 0.24), rock())
            site.solid(x + (k - 1.5) * 0.72, y, 0.83, 0.75, 0.55)
    # A second stair, almost reclaimed by the hill.
    for k in range(7):
        for j in (-1, 0, 1):
            stone.block(
                -3.2 + 0.15 * k + j * 0.65,
                6.35 + 0.37 * k,
                -0.04,
                0.63,
                0.41,
                0.23 + 0.104 * k,
                rock(),
                0.03,
                -0.12,
            )

    # Foreground landing. Leave room for the controls, silhouettes and the last pad.
    for i in range(7):
        for k in (-1, 0, 1):
            stone.block(-1.3 + k * 1.13, -8.4 + 0.33 * i, -0.21, 1.11, 0.42, 0.25 + 0.055 * i, rock(), 0.025)
    for x, y, h in [
        (-10.5, -6.12, 1.1),
        (-6.82, -6.34, 0.66),
        (-3.43, -6.32, 1.17),
        (0.8, -6.32, 0.94),
        (7.14, -6.65, 0.68),
        (10.3, -5.75, 1.35),
    ]:
        pier(x, y, 0.53, h, x in (-3.43, 0.8))
    for start, end, y, angle in [
        (-10.5, -6.82, -6.27, -0.055),
        (-6.82, -3.43, -6.3, 0.003),
        (0.8, 3.0, -6.46, -0.08),
        (7.14, 10.3, -6.21, 0.27),
    ]:
        count = round((end - start) / 0.72)
        pitch = (end - start) / count
        for i in range(count):
            x = start + (i + 0.5) * pitch
            cy = y + angle * (x - (end + start) / 2)
            h = rng.uniform(0.48, 0.67)
            stone.block(x, cy, -0.11, pitch - 0.016, 0.64, h, rock(), 0.034, angle)
            stone.block(x, cy, h - 0.11, pitch - 0.02, 0.82, 0.16, rock(), 0.033, angle)
            site.solid(x, cy, pitch * 1.29, 0.85, h)
    # Fallen fluted column and displaced drums at the old breach.
    for i in range(4):
        a = (3.26 + i * 0.76, -6.48 - 0.42 * i, 0.45)
        b = (a[0] + 0.73, a[1] - 0.39, 0.45)
        stone.beam(a, b, 0.49, rock(), 0.47, 10)
        stone.beam(a, (a[0] + 0.1, a[1] - 0.05, 0.45), 0.54, rock(), 0.54, 10)
        site.solid(a[0], a[1], 1.3, 1, 0.55)


def water():
    rng = random.Random(8430)
    # Keep the foam crest at the foot of the falls on UV1 while the surface
    # moves towards the bank. The lights of the arcade catch on broken waves.
    surge = fbm(641, (7, 37), (19, 88), (32, 131), n=256)
    foam = smoothstep(0.48, 0.85, surge)
    flood = pbr_surface(
        "Spring",
        mix(rgb("#256c66"), rgb("#a3e2d7"), foam),
        surge * 0.017,
        0.11 + 0.22 * foam,
        0.31,
        depth=1.23,
    )
    flood["blood_scroll"] = [-0.022, -0.093]
    width, length = 7.54, 4.81
    v, u = np.mgrid[5.69 : 5.69 + length : 256j, -3.3 : -3.3 + width : 256j]
    bank = ((u - 0.5) / 3.49) ** 2 + ((v - 8.1) / 2.05) ** 2
    spume = fbm(1573, 26, 80, 198, n=256)
    near = np.hypot(np.maximum(0, abs(u - 0.5) - 1.03), v - 7.26 + 0.235 * np.cos(3.4 * (u - 0.5)))
    wave = near + 0.24 * (spume - 0.5)
    froth = (1 - smoothstep(0, 0.49, wave)) * (0.41 + 0.96 * spume)
    froth += (
        0.54 * np.exp(-np.abs(wave - 0.45) * 16) + 0.32 * np.exp(-np.abs(wave - 0.73) * 25)
    ) * smoothstep(0.3, 0.68, spume)
    froth += 0.56 * np.exp(-abs(bank - 1.07 + 0.17 * (spume - 0.5)) * 10) * spume
    wash = mix(rgb("#063234"), rgb("#2c8583"), 0.63 * surge + 0.37 * np.exp(-wave * 2))
    emission([flood], wash * 0.67 + froth[..., None] * np.array([0.73, 0.86, 0.94]))
    pool = Batch("Reflecting pool", flood, 0.39, True)
    nx, ny = 53, 35
    for j in range(ny):
        for i in range(nx):
            x, y = i / (nx - 1) * width - 3.3, j / (ny - 1) * length + 5.69
            edge = ((x - 0.5) / 3.49) ** 2 + ((y - 8.1) / 2.05) ** 2
            ripples = math.hypot(max(0, abs(x - 0.5) - 0.94), y - 7.25)
            spray = math.exp(-3 * ripples)
            factor = 0.6 + 0.4 * edge**2 + 1.23 * spray
            z = -0.12 + 0.024 * cos(ripples * 15) + 0.013 * sin(y * 7.5 + x * 2)
            pool.vertex((x, y, z), tint("#c6efff", factor))
            if i * j:
                k = j * nx + i
                pool.faces.append((k - nx - 1, k - nx, k, k - 1))
    pool.object(atlas=(-3.3, 5.69, width, length))

    # Three weirs with broken lips. Each tongue narrows, then fans out
    # under gravity. Stretch the scrolling streaks along the ballistic arc.
    t, s = np.mgrid[:256, :256] / 256
    chop = fbm(68, (21, 5), (36, 12), (94, 37), n=256)
    streams = fbm(928, (51, 3), (85, 19), (107, 41), n=256)
    r = np.mod(s + 0.013 * np.sin(tau * t) + chop * 0.052, 1.0)
    strands = streams[np.arange(256)[:, None], (r * 256).astype(int)]
    crest = smoothstep(0.41, 0.82, 0.52 * chop + 0.48 * strands)
    flash = smoothstep(0.42, 0.79, strands * 0.57 + chop * 0.43)
    dye = mix(rgb("#0b696c"), rgb("#d3ffff"), crest)
    m = pbr_surface(
        "Runnels",
        dye,
        crest * 0.019,
        0.134 + 0.26 * strands,
        0.12,
        depth=0.87,
        glow=mix(rgb("#1a5554"), rgb("#d7ffff"), flash),
        glow_strength=0.49,
    )
    m["blood_scroll"] = [0, -0.92]
    water = Batch("Spillway", m, smooth=True)
    uv = []
    for gate, strips, span, run in [(-0.43, 7, 0.54, 1.59), (0.48, 12, 0.91, 1.99), (1.41, 8, 0.58, 1.73)]:
        # Weld adjacent strips. A few whiskers peel away from the sheet.
        for k in range(4):
            count, width = (strips, span) if k == 0 else (1, rng.uniform(0.023, 0.057))
            start = rng.random()
            offset = 0 if not k else rng.uniform(-0.47, 0.47)
            reach = run if not k else run + rng.uniform(0.19, 0.39)
            for i in range(17):
                a = i / 16
                z = 1.19 + 0.164 * a - 1.63 * a**2.56
                for j in range(count + 1):
                    across = j / count - 0.5
                    curve = 0.05 * sin(j * 2.07 + gate + 0.6 * a) - across**2 * 0.35
                    y = 9.01 - (reach + curve) * a
                    v = 0.52 + 0.53 * abs(2 * a - 0.78) ** 2 + 0.53 * max(0, sin(j * 0.71))
                    px = (
                        gate
                        + (across * width + offset * span) * (1 + 0.82 * a**3)
                        + 0.041 * sin(a * 3.1 + gate)
                    )
                    water.vertex((px, y, z + 0.028 * curve), tint("#c9ffff", v))
                    uv.append((px * 0.38 + 0.061 * sin(3 * a + gate), start - 0.645 * a))
                    if i * j:
                        b = len(uv) - 1
                        water.faces.append((b - count - 2, b - 1, b, b - count - 1))
    water.object(uvs=uv)


def build_walls(site, road, stone, iron, light):
    """Share the actual masonry with the planting pass."""
    rng = random.Random(3708)
    paving = flagstones(site, road, iron, rng)
    aqueduct(site, stone, iron, light, rng)
    return paving


def coals():
    # A fire bed with cool crust, hot embers and thin incandescent cracks.
    grit = fbm(1033, 18, 47, n=128)
    bed = fbm(161, 6, 13, 23, n=128)
    crust = smoothstep(0.015, 0.066, abs(bed + grit * 0.16 - 0.534))
    heat = np.maximum(1 - crust, smoothstep(0.39, 0.71, bed) * 0.93)
    glow = mix(rgb("#721008"), rgb("#ff9c32"), heat**0.72)
    glow += ((1 - crust) * 0.48)[..., None]
    dye = mix(rgb("#301a19"), rgb("#78311c"), bed)
    return pbr_surface(
        "Banked coals",
        dye,
        bed * 0.069 - grit * 0.023,
        0.91 - glow[..., 0] * 0.33,
        glow=glow,
        glow_strength=2.68,
    )


def regalia(iron):
    """A runner and the two surviving lengths of the same sun brocade."""
    n = 256
    v, u = (np.mgrid[:n, :n] + 0.5) / n
    fleck = fbm(39, 6, 19, 81, n=n)
    stain = fbm(119, 7, 31, 99, n=n)
    x, y = np.abs(u - 0.5), (v - 0.54) * 1.73
    # Stitched rays and a cut diamond. The thread wears through first on the fold.
    r, a = np.hypot(x, y), np.arctan2(y, x)
    sun = (r > 0.151) & (r < 0.18)
    sun |= (r > 0.181) & (r < 0.222 + 0.103 * np.maximum(np.cos(8 * a), 0) ** 7)
    sun &= np.cos(16 * a) > -0.78
    gem = x + abs(y) * 0.52
    sun |= (gem < 0.117) & (gem > 0.084)
    sun |= gem < 0.056
    band = (np.abs(x - 0.44) < 0.021) | (np.abs(x - 0.369) < 0.009) | (np.abs(y + 0.806) < 0.026)
    band |= np.abs(x - 0.406) + abs((v * 12.0 % 1.0) - 0.5) * 0.076 < 0.019
    thread = (band | sun) * smoothstep(0.24, 0.46, stain)
    warp = np.sin(113 * tau * u) * np.cos(89 * tau * v)
    silk = mix(rgb("#122633"), rgb("#296866"), stain)
    gold = mix(rgb("#a36327"), rgb("#ffdd87"), fleck)
    faded = mix(silk, gold, thread)
    dye = mix(faded, rgb("#64564a"), smoothstep(0.58, 0.81, fleck) * 0.76)
    weave = dye * (0.86 + fleck * 0.24 + warp * 0.12)[..., None]
    cloth = Batch(
        "House of the spring",
        pbr_surface(
            "Tarnished thread",
            weave,
            0.002 * warp + thread * 0.004,
            0.86 - thread * 0.42,
            metal=0.62 * thread,
        ),
        smooth=True,
    )
    uv = []
    rng = random.Random(1492)

    def fold(row, v, shade):
        for i, p in enumerate(row):
            b = cloth.vertex(p, tint("#fff2dc", shade))
            uv.append((i / (len(row) - 1), v))
            if i and v > 0:
                cloth.faces.append((b - len(row) - 1, b - len(row), b, b - 1))

    # Conform to the tread, then roll over each riser.
    for i in range(7):
        edge = -8.61 + i * 0.33
        top = 0.04 + 0.055 * i
        for j, (advance, dz, shade) in enumerate(
            [(-0.065, -0.042, 0.71), (0.028, 0.014, 1.05), (0.222, 0.012, 0.91)]
        ):
            v = (i * 3 + j) / 20
            row = []
            for k in range(-6, 7):
                x = -1.292 + k * 0.094 + 0.03 * sin(0.61 * i) + rng.uniform(-0.011, 0.011)
                y = edge + advance + 0.011 * cos(k + 0.47 * i)
                if i == 6 and j == 2:
                    y += rng.uniform(-0.12, 0.05)
                z = top + dz + (1 - cos(k * 2.5 + i * 0.73)) * 0.005
                row.append((x, y, z))
            fold(row, v, shade)
    for x, y, z, w, h in [(-5.08, 6.31, 1.08, 0.67, 0.96), (8.52, 6.52, 1.99, 0.78, 1.62)]:
        iron.beam((x - 0.63 * w, y, z), (x + 0.63 * w, y, z), 0.044, BRASS, sides=8)
        for sign in (-1, 1):
            iron.beam((x + 0.55 * w * sign, y, z), (x + 0.55 * w * sign, y + 0.27, z), 0.052, BRASS, sides=6)
        for j in range(9):
            row = []
            for k in range(15):
                u, v = k / 14, j / 8
                drop = h * (1 - v)
                if j == 0:
                    drop -= h * (0.29 * abs(u - 0.5) + rng.uniform(0, 0.094))
                d = 0.057 + 0.088 * (1 - v) + 0.064 * sin(u * 16 + x + v * 1.6) * (1 - 0.81 * v)
                row.append((x + w * (u - 0.5) + 0.082 * (1 - v), y - d, z - drop))
            fold(row, v, 0.87 + v * 0.13)
    return cloth, uv


def courtyard(path):
    clear_scene()
    site = Site()
    for x, y, size, _ in TREES:
        site.solid(x, y, 0.82 * size, 0.85 * size, 2.8 * size)
    for x, y in site.pads:
        site.solid(x, y, 1.6, 1.6, 0.22)
    for x in (-10.1, 10.2):
        site.solid(x, 0, 2.6, 2.55, 1.42)
    road = Batch("Warrior's way", quartzite())
    stone = Batch("Old masonry", grain("Limestone", 43), 0.59)
    iron = Batch("Patinated brass", mat_bronze(), 1.25)
    light = Batch("Beacon fires", coals(), 1.35)
    paving = build_walls(site, road, stone, iron, light)
    for (x, y, z), _, _ in site.lights:
        socket("Brazier", (x, y, z - 0.219))
    cloth, stitches = regalia(iron)
    water()
    site.lights.append(((0.5, 7.1, 0.51), (0.17, 1.72, 2.22), 3.5))
    casters = bake(
        {stone: None, road: paving, cloth: stitches},
        site.lights,
        sky=site.air["zenith"],
        ground=site.air["ground"],
        ambient=site.air["ambient"],
    )
    terrain(site, casters)
    for batch in (iron, light):
        batch.object()
    export_glb(path, charts=(stone.mat, road.mat, cloth.mat))
