"""Cinder Gate. The king's foundry straddles two causeways above a moving lava bed."""

from math import cos, pi, sin, tau
from random import Random

import numpy as np
from mathutils import Vector

from craft import Batch, radial
from courts import Site, grain
from grove import boulder
from lightmap import masonry
from materials import (
    clear_scene,
    export_glb,
    fbm,
    mat_bronze,
    mat_simple_gloss,
    mix,
    pbr_surface,
    pivot,
    loop,
    rgb,
    smoothstep,
)

IRON = "#635967"
PITCH = "#3d3743"
BRONZE = "#e5ac68"
GILT = "#ffe5a1"
HOT = "#ffffff"
COAL = ("#575362", "#6c5c62", "#434052", "#4d434c", "#676373")
PAVE = ("#cdab8b", "#d7b899", "#bda286", "#b99583", "#bf9a81")


def crust(x, y, count, seed):
    """Distance to the nearest break between uneven sheets of cooled rock."""
    points = np.random.default_rng(seed).uniform(0.04, 0.96, (count, count, 2))
    u, v = x * count, y * count
    i, j = np.floor(u).astype(int), np.floor(v).astype(int)
    near, far = np.full_like(x, 10), np.full_like(x, 10)
    for row in [-1, 0, 1]:
        for col in [-1, 0, 1]:
            a, b = j + row, i + col
            c = points[a % count, b % count]
            d = np.hypot(u - b - c[..., 0], v - a - c[..., 1])
            far = np.minimum(far, np.maximum(near, d))
            near = np.minimum(near, d)
    return far - near


def magma(pour=False):
    """Black glass buckles at the edge of a raft. Fissures open onto hot, ropy currents."""
    n = 256 if pour else 512
    y, x = np.mgrid[:n, :n] / n
    burn = fbm(891, 4, 9, 23, n=n)
    grit = fbm(899, 61, 131, 247, n=n)
    if pour:
        ripple = fbm(78, (27, 4), (62, 13), (154, 26), n=n)
        seams = fbm(91, (11, 2), (22, 8), (37, 12), n=n)
        glass = smoothstep(0.58, 0.75, 0.41 * seams + 0.59 * ripple)
        hot = (0.29 + 0.72 * seams + (ripple - 0.5) * 1.03) * (1 - 0.91 * glass)
        height = ripple * 0.017 + 0.009 * glass + grit * 0.002
    else:
        # A slow current tears a jagged lip across the length of the channel.
        drift = fbm(117, (4, 3), (13, 9), (22, 15), n=n)
        eddy = fbm(426, 17, 37, 92, n=n)
        u = x + (drift - 0.5) * 0.16 + (eddy - 0.5) * 0.048
        v = y + (burn - 0.5) * 0.16 + (grit - 0.5) * 0.023
        fold = np.abs(np.sin(tau * (47 * u + 25 * v + eddy * 1.4)))
        main = crust(u + v, v, 7, 684)
        shard = crust(u + 0.016 * grit + v, v, 18, 555)
        heat = 0.63 * burn + 0.37 * eddy
        opening = np.maximum(0.004, 0.017 + (heat - 0.487) * 0.5)
        edge = main - opening + 0.124 * (grit - 0.5)
        bank = np.exp(-np.maximum(0, edge) * 11)
        vein = np.exp(-shard * 21) * np.clip(0.22 + 2.37 * (heat - 0.4) + bank, 0, 1)
        pool = 1 - smoothstep(-0.028, 0.02, edge)
        hot = np.maximum(0.32 * bank + vein * 0.38, pool * (0.419 + 0.62 * heat))
        hot += (
            (grit - 0.5) * 0.24
            + (fold - 0.5) * 0.28 * bank
            + 0.057 * vein
            + 0.082 * smoothstep(0.45, 0.7, heat)
        )
        height = (grit * 0.0095 + 0.0026 * fold + 0.008 * eddy - 0.004 * vein + 0.006 * bank) * (
            1 - 0.8 * pool
        ) - 0.006 * pool
    cold = mix(rgb("#120e19"), rgb("#63545c"), grit * 0.5 + 0.35 * burn)
    glow = mix(rgb("#1c0401"), rgb("#ed3201"), smoothstep(0.055, 0.48, hot))
    glow = mix(glow, rgb("#ff9b0a"), smoothstep(0.45, 0.78, hot))
    glow = mix(glow, rgb("#fff398"), smoothstep(0.76, 1.031, hot))
    mat = pbr_surface(
        "Tap" if pour else "Rift",
        cold,
        height,
        0.38 + 0.54 * grit - 0.31 * hot,
        0.16,
        0.91,
        glow=glow,
        glow_strength=3.3 if pour else 1.82,
    )
    mat["blood_scroll"] = [0.0, -0.82] if pour else [-0.012, -0.014]
    return mat


def causeway(road, stone, iron, heat, rng):
    """The two roads start and end inside the landing rings. No stacked forks."""
    count = round((road.length - 2.3) / 0.76)
    stride = (road.length - 2.3) / count
    for i in range(count):

        def point(t, w):
            return road.point(1.15 + (i + t) * stride, w)

        def strip(a, b, t0=0.015, t1=0.985):
            return [point(t0, a), point(t1, a), point(t1, b), point(t0, b)]

        stone.slab(strip(-0.93, 0.93, -0.01, 1.01), -0.35, -0.10, IRON, 0.014, True)
        z = 0.068 + rng.uniform(-0.007, 0.007)
        stone.slab(strip(-0.87, 0.87), -0.11, z, rng.choice(PAVE), 0.033)
        # Recessed seams and copper ties separate service spans.
        for sign in (-1, 1):
            iron.slab(strip(0.756 * sign, 0.792 * sign), z + 0.001, z + 0.009, BRONZE, 0)
            if i % 3 != 1:
                continue
            stone.slab(strip(0.869 * sign, 1.031 * sign, 0.06, 0.94), -0.36, 0.12, IRON, 0.019)
            iron.slab(strip(0.867 * sign, 1.032 * sign, 0.34, 0.66), 0.12, 0.148, BRONZE, 0.007)
        if i % 5 == 2:
            for sign in (-1, 1):
                shape = [point(t, w * sign) for t, w in ((0.25, 0.351), (0.45, 0.351), (0.76, 0), (0.55, 0))]
                iron.slab(shape, z + 0.002, z + 0.011, "#9e5538", 0)
        if i % 4 == 1:
            x, y = point(0.5, 0)
            stone.lathe(x, y, [(0.73, -1.48), (0.705, -0.92), (0.94, -0.43), (0.93, -0.35)], IRON, 8)
            heat.lathe(x, y, [(0.741, -0.91), (0.779, -0.832)], HOT, 8)


def support(stone, metal, heat, x, y, r):
    stone.lathe(
        x,
        y,
        [
            (r * 1.14, -1.62, 0.39),
            (r * 0.91, -0.91),
            (r * 0.91, -0.72),
            (r * 1.08, -0.38),
            (r * 1.09, -0.06),
            (r, 0.005),
        ],
        IRON,
        10,
    )
    metal.lathe(x, y, [(r * 1.11, -0.26), (r * 1.11, -0.17)], BRONZE, 10)
    for i in range(10):
        a = tau * i / 10
        px, py, _ = radial(x, y, r * 0.914, a, 0)
        stone.lathe(px, py, [(0.14, -1.56), (0.132, -0.18)], PITCH, 5)
        heat.lathe(px, py, [(0.153, -0.86), (0.152, -0.786)], HOT, 5)


def geology(sites, rng):
    floor = Batch("Slag channel", magma(), 0.105)
    floor.block(0, 0, -2.5, 54, 48, 1.19, "#ffffff", 0)
    floor.object()
    ridge = Batch("Columnar basalt", grain("Igneous", 289), 0.47)
    islands = []
    for i in range(12):
        x = -19 + 3.4 * i
        islands.append((x, 10.99 + rng.random(), rng.uniform(3, 5.2), rng.uniform(3, 5)))
    islands.extend(
        [
            (-11.2, 6.1, 3, 3),
            (11.79, 5.36, 3.2, 3.5),
            (-13, 0, 2.65, 2.1),
            (13.8, 0, 2.53, 2.89),
            (-9.6, -7.64, 3.81, 3.29),
            (10.38, -7.38, 3.45, 2.75),
            (-2.24, -9.13, 3.07, 2.14),
            (2.94, -8.6, 2.12, 1.54),
            (-3.26, 6.72, 1.38, 1.28),
            (-1.29, 6.12, 1.23, 1.31),
            (8.97, -3.99, 1.48, 1.64),
            (-0.24, 0.7, 0.86, 1.41),
            (4.21, -1.78, 1.49, 1.32),
        ]
    )
    for cx, cy, r, h in islands:
        for i in range(27):
            a = rng.uniform(0, tau)
            offset = r * rng.random()
            x, y, _ = radial(cx, cy, offset, a, 0)
            size = r * rng.uniform(0.089, 0.314)
            high = h * (1 - offset * 0.79 / r) * rng.uniform(0.63, 1.36)
            if abs(x) < 12 and -6.2 < y < 6.2 and any(float(s.clear(x, y)) < size + 0.18 for s in sites):
                continue
            rock = rng.choice(COAL)
            if i % 3:
                ridge.lathe(
                    x,
                    y,
                    [(size * 1.08, -2, 0.36), (size, -1.63 + high, 0.71), (size * 0.85, -1.4 + high)],
                    rock,
                    6,
                    rng.random() * 0.35,
                )
            else:
                boulder(ridge, rng, x, y, -1.7, size, high + 0.37, rock)
    ridge.object()


def chain(metal, a, b, sag, size):
    """Cast alternating links around the tangent of a sagging line."""
    start, end = Vector(a), Vector(b)
    diff = end - start
    side = Vector((diff.y, -diff.x, 0)).normalized()
    count = int(diff.length / (size * 1.45))
    for i in range(count):
        t = (i + 0.5) / count
        mid = start + t * diff - Vector((0, 0, sag * 4 * t * (1 - t)))
        tangent = (diff - Vector((0, 0, sag * 4 * (1 - 2 * t)))).normalized()
        other = side if i % 2 == 0 else tangent.cross(side)
        path = []
        for k in range(10):
            u = tau * k / 10
            path.append(mid + size * (tangent * cos(u) * 0.93 + other * sin(u) * 0.54))
        metal.sweep(path, size * 0.186, BRONZE if i % 8 == 1 else IRON, 4, True)


def wheel(ore, iron, lamp, x, y, z, r):
    """Counterweights and a ring of teeth around the glowing throat of the kiln."""
    gear = Batch("Bellows gear", iron.mat, 0.71)
    for j in range(36):
        a, b = j * tau / 36, (j + 1) * tau / 36
        if j % 2 == 0:
            gear.wedge(x, y, z, 0.92 * r, 1.113 * r, a, b, 0.22, BRONZE)
        gear.wedge(x, y, z, 0.765 * r, 0.968 * r, a, b, 0.35, IRON)
        gear.wedge(x, y - 0.19, z, 0.785 * r, 0.825 * r, a, b, 0.042, GILT)
        if j % 6 == 1:
            gear.beam(
                (x, y, z),
                (x + 0.805 * r * cos(a), y, z + 0.805 * r * sin(a)),
                0.096 * r,
                BRONZE,
                0.043 * r,
                6,
            )
        if j % 3 == 1:
            p = (x + 0.886 * r * cos(a), y - 0.17, z + 0.886 * r * sin(a))
            gear.beam(p, (p[0], p[1] - 0.076, p[2]), 0.04 * r, BRONZE)
        lamp.wedge(x, y + 0.23, z, 0.51 * r, 0.751 * r, a, b, 0.085, HOT)
    gear.beam((x, y + 0.26, z), (x, y - 0.25, z), 0.31 * r, IRON, 0.26 * r, 10)
    gear.beam((x, y - 0.24, z), (x, y - 0.33, z), 0.224 * r, BRONZE, 0.197 * r, 10)
    # Six identical spokes. Advance to the next one each loop.
    loop(pivot(gear.object(), (x, y, z)), 4, turn=(0, (-1 if x < 0 else 1) / 6, 0))
    ore.beam((x, y + 0.34, z), (x, y + 0.29, z), 0.94 * r, PITCH, sides=18)


def ladle(stream, atlas, x, y, width, reach, phase, drift=0):
    """A narrowing sheet under gravity. Equal texture steps cover equal flight times."""
    last = []
    for j in range(10):
        t = j / 9
        row = []
        for i in range(15):
            u = i / 14 - 0.5
            speed = reach * (1 - 0.29 * u * u + 0.047 * sin(u * 23 + phase))
            lip = 0.307 + 0.028 * sin(u * 33 + phase)
            px = x + width * u * (1 - 0.31 * t) + drift * t + 0.034 * sin(phase + 6 * t)
            py = y - speed * t - 0.04 * cos(phase + 13 * u + 4 * t)
            pz = lip - 0.108 * t - 1.77 * t * t
            row.append(stream.vertex((px, py, pz), HOT))
            atlas.append((phase + width * u * 0.39, phase - t * 0.51))
            if i and j:
                stream.faces.append((last[i - 1], row[i - 1], row[i], last[i]))
        last = row


def foundry(stone, metal, heat, lights, rng):
    stream = Batch("Spillways", magma(True), smooth=True)
    atlas = []
    for x, y, w, z in [(0.62, 7.94, 2.04, 2.36), (-8.2, 6.58, 1.16, 1.67), (8.4, 6.12, 1.28, 1.74)]:
        stone.block(x, y + 0.84, -1.74, 3.72 * w, 2.1, z + 2.52, PITCH)
        for side in (-1, 1):
            px = x + side * w * 1.36
            stone.block(px, y, -1.67, 1.09 * w, 2.02, z + 1.43, IRON)
            for i in range(5):
                stone.block(px, y, -0.24 + i * 0.61, 1.02 * w, 1.96, 0.60, rng.choice(COAL), 0.05)
            stone.block(px, y, 2.81, 1.25 * w, 2.2, 0.27, IRON)
            metal.block(px, y, -0.12, 1.13 * w, 2.1, 0.125, BRONZE)
            metal.block(px, y, 2.19, 1.08 * w, 2.065, 0.137, BRONZE)
            heat.block(px, y - 1.02, 0.07, 0.071 * w, 0.046, 1.81, HOT, 0)
            stone.lathe(px, y, [(0.56, 3.08), (0.39, 3.26), (0.099, 4.43)], PITCH, 6)
            metal.lathe(px, y, [(0.399, 3.24), (0.368, 3.39)], GILT, 6)
            for h in (0.68, 1.38, 2.08):
                metal.block(px, y - 1.04, h, w * 0.61, 0.14, 0.095, BRONZE)
        for j in range(15):
            a, b = pi * j / 15, pi * (j + 1) / 15
            stone.wedge(x, y, z - 0.38, w * 0.89, w * 1.185, a + 0.004, b - 0.004, 1.53, rng.choice(COAL))
        stone.block(x, y, 0.124 - z, 1.85 * w, 0.83, z + 0.02, PITCH)
        metal.block(x, y - 0.41, 0.14, w * 1.41, 0.41, 0.171, BRONZE)
        # The opening and hot drip sit at the same height as the metal sill.
        stone.block(x, y - 0.71, -1.61, w * 1.18, 0.712, 1.61, PITCH)
        for side in (-1, 1):
            metal.beam(
                (x + 0.54 * w * side, y - 0.39, 0.21),
                (x + 0.54 * w * side, y - 1.22, 0.14),
                0.096,
                BRONZE,
                0.122,
                8,
            )
            metal.block(x + side * 0.54 * w, y - 1.11, -0.29, 0.18, 0.221, 0.51, IRON)
        ladle(stream, atlas, x, y - 0.55, 0.98 * w, 1.596, x)
        for side in (-1, 1):
            ladle(stream, atlas, x + 0.433 * w * side, y - 0.62, 0.143 * w, 1.22, side * x / 3, side * 0.084)
        wheel(stone, metal, heat, x, y - 0.85, z, w * 0.72)
        lights.extend(
            [((x, y - 1.32, z), (17, 3.7, 0.61), 4.5), ((x, y - 1.28, -0.09), (16, 3.1, 0.32), 4.12)]
        )
    stream.object(uvs=atlas)
    for a, b, d in [
        ((-9.5, 6.6, 2.59), (-2.25, 7.94, 3.55), 1.28),
        ((3.3, 7.94, 3.47), (10.19, 6.1, 2.91), 1.58),
        ((-9.93, -5.53, 2.08), (-4.23, -7.30, 1.52), 1.21),
        ((4.76, -7.31, 1.87), (10.1, -5.61, 2.32), 2.16),
    ]:
        chain(metal, a, b, d, 0.19)
    for x, y, h in [(-9.93, -5.53, 2.08), (-4.23, -7.30, 1.52), (4.76, -7.31, 1.87), (10.1, -5.61, 2.32)]:
        stone.lathe(
            x,
            y,
            [
                (0.99, -1.57),
                (0.92, -0.33),
                (0.711, 0.04),
                (0.56, h - 0.28),
                (0.71, h - 0.18),
                (0.76, h + 0.04),
            ],
            IRON,
            8,
        )
        metal.lathe(x, y, [(0.77, h - 0.24), (0.78, h - 0.12), (0.75, h)], BRONZE, 8)
        metal.lathe(x, y, [(0.64, h + 0.04), (0.57, h + 0.19), (0.44, h + 0.16)], GILT, 8)
        heat.lathe(x, y, [(0.475, h + 0.136), (0.423, h + 0.181)], HOT, 8)
        for i in range(8):
            a = (i + 0.5) * tau / 8
            foot, tip = radial(x, y, 0.58, a, h - 0.11), radial(x, y, 0.72, a, h + 0.54)
            metal.beam(foot, tip, 0.13, BRONZE, 0.012, 5)
            stud = radial(x, y, 0.665, a, h - 0.17)
            metal.beam(stud, radial(x, y, 0.81, a, h - 0.17), 0.081, GILT, 0.051, 6)
        lights.append(((x, y, h + 0.46), (9, 1.9, 0.27), 3.46))


def forge(path):
    clear_scene()
    sites = [Site("forge-road0", "forge-"), Site("forge-road1", "forge-")]
    rng = Random(5217)
    stone = Batch("Iron roads", grain("Basalt", 579), 0.52)
    metal = Batch("Forge fittings", mat_bronze(), 0.67)
    heat = Batch("Seams", mat_simple_gloss("Crucible", "#f77013", 0.32, 0.22, "#ff510a", 3.57))
    geology(sites, rng)
    lights = []
    for site in sites:
        causeway(site, stone, metal, heat, rng)
    for x, y in sites[0].pads:
        support(stone, metal, heat, x, y, 1.064)
        lights.append(((x, y, -1.16), (7.2, 0.975, 0.107), 3.44))
    for x in (-10.1, 10.2):
        support(stone, metal, heat, x, 0, 1.65)
    foundry(stone, metal, heat, lights, rng)
    masonry(stone, lights, sky="#7993c3", ground="#f76229", ambient=0.83)
    metal.object()
    heat.object()
    export_glb(path, charts=stone.mat)
