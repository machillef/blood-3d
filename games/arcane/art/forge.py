"""Cinder Gate. The king's foundry straddles two causeways above a moving lava bed."""

from math import cos, pi, sin, tau
from random import Random

import numpy as np
from mathutils import Vector

from craft import Batch, radial, tint, circle
from courts import Site, grain
from grove import boulder
from lightmap import bake, emission
from materials import (
    clear_scene,
    socket,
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


def crust(x, y, count, seed, rows=None):
    """Distance to the nearest break between uneven sheets of cooled rock."""
    rows = rows or count
    points = np.random.default_rng(seed).uniform(0.04, 0.96, (rows, count, 2))
    u, v = x * count, y * rows
    i, j = np.floor(u).astype(int), np.floor(v).astype(int)
    near, far = np.full_like(x, 10), np.full_like(x, 10)
    for row in [-1, 0, 1]:
        for col in [-1, 0, 1]:
            a, b = j + row, i + col
            c = points[a % rows, b % count]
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
        # Tear and shear the cooling skin into jagged vertical rivulets.
        u = x + 0.18 * (seams - 0.5) + 0.053 * (burn - 0.5)
        v = y + ripple * 0.062
        skin = crust(u, v, 20, 718, 5)
        flake = crust(u, v, 44, 575, 11)
        glass = smoothstep(0.049, 0.46, skin + 0.27 * (grit - 0.5))
        heat = 0.58 * ripple + 0.42 * seams
        hot = 0.46 + 0.63 * heat + 0.54 * (burn - 0.5) + 0.66 * (ripple - 0.5)
        hot = hot * (1.0 - glass * 0.68) + 0.14 * np.exp(-flake * 18.0)
        height = ripple * 0.016 + 0.015 * glass + grit * 0.003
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
        glow_strength=2.05 if pour else 1.72,
    )
    mat["blood_scroll"] = [0.0, -0.82] if pour else [-0.012, -0.014]
    return mat


def clinker():
    """Refractory tiles hot-stamped with a brass border, then broken in service."""
    n = 512
    y, x = np.mgrid[:n, :n] + 0.5
    u, v = (x % 128 - 5) / 118, (y % 64 - 5) / 54
    cell = (y // 64) * 4 + x // 128
    vein = fbm(719, 13, (39, 31), 80, 171, n=n)
    pits = fbm(481, 81, 176, 331, n=n)
    ash = fbm(733, 15, 37, 86, 222, n=n)
    # The short ends of each flag have corner plates with recessed rivets.
    dx = np.minimum(u, 1 - u)
    dy = np.minimum(v, 1 - v)
    edge = np.minimum(dx * 2, dy) + 0.15 * (pits - 0.53)
    border = 1 - smoothstep(0.048, 0.162, edge)
    crack = abs(
        (u - 0.5 - 0.271 * np.cos(7 * cell))
        + (0.33 * np.sin(cell) + 0.12) * (v - 0.5)
        + 0.37 * (vein - 0.5)
        + 0.063 * (pits - 0.5)
    )
    seam = (1 - smoothstep(0.0013, 0.017, crack)) * smoothstep(0.41, 0.76, ash + 0.14 * np.sin(cell * 93))
    grit = smoothstep(0.64, 0.76, pits) * smoothstep(0.36, 0.74, ash)
    fired = mix(rgb("#bf9b8e"), rgb("#fffcf6"), 0.28 + 0.85 * vein)
    fired *= (1.06 + 0.291 * (pits - 0.56) - 0.35 * border - 0.48 * seam - 0.36 * grit)[..., None]
    salt = mix(rgb("#36303a"), rgb("#967561"), ash)
    line = abs(np.maximum(dx * 1.93 - 0.254, dx * 1.55 + dy - 0.417))
    copper = (1 - smoothstep(0.009, 0.033, line)) * (dx < 0.25)
    iron = (1 - smoothstep(0.058, 0.086, dx)) * (1 - smoothstep(0.58, 0.91, ash))
    rivet = np.hypot(1.9 * (dx - 0.06), dy - 0.214)
    stud = 1 - smoothstep(0.049, 0.082, rivet)
    bolt = np.maximum(copper, stud)
    # Sink an arrow into a darker plate, repeated just a few times per road.
    band = abs(v - 0.69 + abs(u - 0.5) * 1.16)
    mark = (1 - smoothstep(0.075, 0.112, band)) * (1 - smoothstep(0.212, 0.227, abs(u - 0.5))) * (cell >= 24)
    metal = np.maximum(iron, bolt)
    color = mix(fired, salt, iron)
    color = mix(color, mix(rgb("#8c4832"), rgb("#ffbe64"), pits), bolt)
    color = mix(color, rgb("#642f21"), mark)
    height = (
        vein * 0.008
        + pits * 0.004
        - 0.004 * grit
        - 0.006 * border
        - 0.009 * seam
        - 0.009 * iron
        - 0.006 * mark
        + 0.011 * stud
        + 0.003 * copper
    )
    return pbr_surface(
        "Fired clay", color, height, 0.71 + 0.29 * (ash - 0.5) - 0.36 * metal, metal * 0.75, 0.79
    )


def causeway(road, stone, iron, heat, plates, uvs, rng):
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
        tile = rng.randrange(24, 32) if i % 5 == 2 else rng.randrange(24)
        colour = rng.choice(PAVE)
        stone.slab(strip(-0.87, 0.87), -0.11, z, colour, 0.037)
        cap = stone.faces.pop()
        plates.faces.append(plates.ring([stone.points[k] for k in cap], colour))
        for u, v in ((0, 0), (0, 1), (1, 1), (1, 0)):
            uvs.append(((tile % 4 * 128 + 5 + u * 118) / 512, (tile // 4 * 64 + 5 + v * 54) / 512))
        # Copper butterfly cramps grip the outer iron saddles.
        if i % 3 == 1:
            for sign in (-1, 1):
                stone.slab(strip(0.869 * sign, 1.031 * sign, 0.06, 0.94), -0.36, 0.12, IRON, 0.019)
                iron.slab(strip(0.855 * sign, 1.032 * sign, 0.31, 0.69), 0.12, 0.148, BRONZE, 0.007)
                x, y = point(0.5, 0.951 * sign)
                iron.lathe(x, y, [(0.058, 0.147), (0.046, 0.194)], GILT, 6)
        if i % 4 == 1:
            x, y = point(0.5, 0)
            stone.lathe(x, y, [(0.73, -1.48), (0.705, -0.92), (0.94, -0.43), (0.93, -0.35)], IRON, 8)
            iron.lathe(x, y, [(0.782, -0.943), (0.816, -0.88)], BRONZE, 8, caps=False)
            for j in range(4):
                a = pi * j * 0.5 + pi * 0.25
                iron.beam(radial(x, y, 0.746, a, -0.92), radial(x, y, 0.958, a, -0.36), 0.089, IRON, 0.077, 5)
            heat.lathe(x, y, [(0.736, -0.875), (0.805, -0.789)], HOT, 8)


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
        metal.lathe(px, py, [(0.16, -0.94), (0.18, -0.864), (0.143, -0.74)], BRONZE, 5, caps=False)
        if i % 2 == 0:
            heat.beam(
                radial(x, y, r * 0.914 + 0.147, a, -0.68),
                radial(x, y, r * 0.914 + 0.147, a, -0.46),
                0.029,
                HOT,
                0.028,
                4,
            )
        metal.beam(radial(x, y, r * 1.046, a, -0.26), radial(x, y, r * 1.16, a, -0.26), 0.059, GILT, 0.049, 6)


def bedrock(stone):
    """Welded volcanic glass. Keep the glowing tide line fixed as slag drifts past it."""
    n = 256
    grains = fbm(771, 43, 101, 237, n=n)
    strata = fbm(375, (5, 29), (12, 75), (37, 153), n=n)
    fault = fbm(912, 7, 13, 39, n=n)
    vein = 1 - smoothstep(0.006, 0.045, abs(0.71 * fault + 0.29 * strata - 0.46))
    height = 0.028 * fault + 0.011 * strata + 0.014 * grains - 0.014 * vein
    color = mix(rgb("#55454b"), rgb("#fffff7"), np.clip((grains + strata) * 0.67 - 0.31 * vein, 0, 1))
    stone.mat = pbr_surface("Volcanic glass", color, height, 0.27 + grains * 0.55 + vein * 0.19, 0.27, 0.94)
    obj = stone.object(polish=0.29)
    mesh = obj.data
    p = np.asarray(stone.points)
    indices = np.empty(len(mesh.loops), np.int32)
    mesh.loops.foreach_get("vertex_index", indices)
    coords = np.column_stack([(p[:, 0] + p[:, 1] * 0.68) / 3.7, np.clip((p[:, 2] + 2.11) / 8.7, 0, 1)])
    mesh.uv_layers.new(name="Atlas").data.foreach_set("uv", coords[indices].astype(np.float32).ravel())
    mesh.uv_layers[0].active_render = True
    mesh.uv_layers.active_index = 0
    v = np.arange(n)[:, None] / n
    altitude = v * 8.7 - 0.8 + 0.12 * (fault - 0.47) + 0.038 * (grains - 0.5)
    glow = (0.44 + 0.26 * strata + 0.39 * vein) * np.exp(-4.13 * np.maximum(0, altitude))
    emission(
        [stone.mat],
        mix(rgb("#190404"), rgb("#ff5a04"), glow) * smoothstep(1.97, 0.66, abs(altitude))[..., None],
        lossless=True,
    )


def geology(sites, rng):
    floor = Batch("Slag channel", magma(), 0.105)
    floor.block(0, 0, -2.5, 54, 48, 1.19, "#ffffff", 0)
    floor.object()
    ridge = Batch("Columnar basalt", None, 0.385)
    islands = []
    for i in range(10):
        x = -15.6 + 3.4 * i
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
        for i in range(16 if cy > 8.5 else 25):
            a = rng.uniform(0, tau)
            offset = r * rng.random()
            x, y, _ = radial(cx, cy, offset, a, 0)
            size = r * rng.uniform(0.089, 0.314)
            high = h * (1 - offset * 0.79 / r) * rng.uniform(0.63, 1.36)
            if abs(x) < 12 and -6.2 < y < 6.2 and any(float(s.clear(x, y)) < size + 0.18 for s in sites):
                continue
            rock = rng.choice(COAL)
            if i % 3:
                cap = -1.42 + high
                if cap < -1.3:
                    continue
                phase = rng.random() * 0.45
                angles = [k * tau / 6 + phase for k in range(6)]
                footprint = [size * rng.uniform(0.83, 1.16) for a in angles]
                last = None
                for level, scale, value in [
                    (-1.65, 1.14, 0.39),
                    (cap - size * 0.29, 1, 0.73),
                    (cap, 0.83, 1),
                ]:
                    row = ridge.ring(
                        [
                            radial(x, y, r * scale, a, level + size * 0.17 * cos(a + phase))
                            for a, r in zip(angles, footprint)
                        ],
                        tint(rock, value),
                    )
                    if last:
                        ridge.join(last, row)
                    last = row
                ridge.faces.append(last)
            else:
                boulder(ridge, rng, x, y, -1.7, size, high + 0.37, rock)
    rubble = Random(1248)
    for x, y, r, h in islands:
        if y > 8.5:
            continue
        for i in range(15):
            a = i * 2.4
            px, py, _ = radial(x, y, r * rubble.uniform(0.73, 1.12), a, 0)
            radius = rubble.uniform(0.07, 0.27)
            outline = [
                radial(px, py, radius * rubble.uniform(0.52, 1.08), k * tau / 5 + a, 0)[:2] for k in range(5)
            ]
            ridge.slab(outline, -1.4, -1.24 + radius * 0.62, rubble.choice(COAL), radius * 0.21)
    bedrock(ridge)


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


def ladle(stream, atlas, x, y, width, reach, phase, drift=0, spout=0.307, fall=1.77):
    """A narrowing sheet under gravity. Equal texture steps cover equal flight times."""
    last = []
    # The two feed pipes end in the crucible. Falls reaching the
    # channel curl across the surface and sink into the cooling skin.
    pool = -1.31
    reaches_pool = spout - fall - 0.108 < pool
    for j in range(13 if reaches_pool else 10):
        t = min(j, 8 if reaches_pool else 9) / 9
        row = []
        for i in range(15):
            u = i / 14 - 0.5
            speed = reach * (1 - 0.29 * u * u + 0.047 * sin(u * 23 + phase))
            lip = spout + 0.028 * sin(u * 33 + phase)
            px = x + width * u * (1 - 0.31 * t) + drift * t + 0.034 * sin(phase + 6 * t)
            py = y - speed * t - 0.04 * cos(phase + 13 * u + 4 * t)
            pz = lip - 0.108 * t - fall * t * t
            if j > 8 and reaches_pool:
                spray = sin(phase + 53 * u)
                fan = (j - 8) / 4
                px += width * u * fan * 0.42
                py -= fan * (0.57 + 0.154 * spray)
                pz = pool + (0.12 + 0.067 * spray) * sin(4.08 * fan)
            row.append(stream.vertex((px, py, pz), HOT))
            atlas.append((phase + width * u * 0.39, phase - j * 0.057))
            if i and j:
                stream.faces.append((last[i - 1], row[i - 1], row[i], last[i]))
        last = row


def bellows(stone, metal, heat, x, y, w, z):
    """The drive wheel sits between two buttresses and their paired steam returns."""
    wheel(stone, metal, heat, x, y - 0.95, z, w * 0.7)
    for side in (-1, 1):
        px = x + side * w * 1.36
        stone.block(px, y, -1.67, 1.09 * w, 2.02, 1.43, PITCH)
        for i in range(6):
            stone.block(px, y, -0.27 + i * 0.575, 1.02 * w, 1.96, 0.57, COAL[i % len(COAL)], 0.04)
        stone.block(px, y, 3.12, 1.25 * w, 2.2, 0.27, IRON)
        metal.block(px, y, 3.34, 1.14 * w, 2.09, 0.11, BRONZE)
        for offset in (-0.61, 0.61):
            metal.lathe(
                px + offset, y - 0.62, [(0.26, 3.45), (0.27, 3.57), (0.158, 3.71), (0.16, 3.85)], IRON, 8
            )
        metal.block(px, y, -0.12, 1.13 * w, 2.1, 0.125, BRONZE)
        for offset in (-0.61, 0.56):
            a = px + offset * side
            metal.curved(
                [
                    (a, y - 0.75, -0.24),
                    (a, y - 1.32, 0.04),
                    (a, y - 1.29, 2.4),
                    (a - side * 0.13, y - 1.16, 2.71),
                    (a - side * 0.34, y - 0.63, 2.82),
                ],
                [0.16, 0.148, 0.136, 0.13, 0.17],
                BRONZE if offset > 0 else IRON,
                8,
                3,
            )
            for h in (0.34, 1.79, 2.25):
                metal.lathe(a, y - 1.384, [(0.187, h), (0.191, h + 0.09)], GILT, 8)
        stone.block(px, y - 1.005, 0.22, 0.74, 0.1, 2.16, PITCH)
        for i in range(6):
            metal.block(px, y - 1.13, 0.37 + i * 0.315, 0.87, 0.175, 0.16, IRON, 0.032)
            heat.block(px, y - 1.067, 0.56 + i * 0.315, 0.59, 0.062, 0.087, HOT, 0)
        # A low cast shoe anchors each bearing.
        stone.block(px, y - 1.18, -1.39, 1.73, 0.91, 1.22, IRON)
        metal.block(px, y - 1.23, -0.23, 1.84, 0.94, 0.14, BRONZE)


def kiln(stone, metal, heat, x, y, w, z):
    """The western annealing furnace. Black bars and a copper hood over the throat."""
    for side in (-1, 1):
        px = x + side * w * 1.33
        stone.lathe(
            px,
            y,
            [(0.91, -1.62), (0.94, -0.13), (0.74, 0.13), (0.68, 2.51), (0.82, 2.63), (0.8, 2.79)],
            PITCH,
            9,
        )
        # Unequal stacks clear the diagonal chain.
        end = 3.89 - 0.74 * side
        metal.lathe(
            px,
            y,
            [
                (0.789, 2.72),
                (0.79, 2.91),
                (0.46, 3.08),
                (0.39, end),
                (0.52, end + 0.09),
                (0.52, end + 0.2),
                (0.32, end + 0.2),
                (0.32, end - 0.05),
            ],
            BRONZE,
            10,
            caps=False,
        )
        for k in (0.11, 1.36, 2.48):
            metal.lathe(px, y, [(0.78, k), (0.812, k + 0.06), (0.78, k + 0.16)], IRON, 9)
        a = x + side * w * 0.95
        metal.beam((a, y - 0.86, 0.03), (a, y - 0.86, z + 0.16), 0.185, BRONZE)
    for j in range(8):
        a, b = j * pi / 8, (j + 1) * pi / 8
        metal.wedge(x, y - 0.81, z - 0.38, w * 0.73, w * 0.98, a + 0.008, b - 0.008, 0.28, BRONZE)
        heat.wedge(x, y - 0.39, z - 0.38, w * 0.34, w * 0.867, a, b, 0.09, HOT)
    for j in range(-3, 4):
        dx = j * w * 0.221
        top = z - 0.38 + ((w * 0.86) ** 2 - dx**2) ** 0.5
        heat.block(x + dx, y - 0.404, 0.25, 0.213 * w, 0.17, z - 0.56, HOT)
        metal.beam((x + dx, y - 0.84, 0.44), (x + dx, y - 0.84, top), 0.065, IRON, 0.072, 6)
    for h in (0.49, 1.28):
        metal.block(x, y - 0.9, h, w * 1.77, 0.14, 0.116, BRONZE, 0.014)


def crucible(stone, metal, heat, x, y, w, z):
    """Molten charge held in a banded open vessel. Feed pipes stand clear of the rim."""
    stone.lathe(x, y + 0.55, [(1.16, -1.64), (0.84, 0.0), (0.87, 0.23)], PITCH, 12)
    metal.lathe(
        x,
        y,
        [
            (0.67, 0.25),
            (1.33, 0.84),
            (1.59, 1.19),
            (1.78, 2.58),
            (1.94, 2.64),
            (1.94, 2.86),
            (1.61, 2.86),
            (1.54, 2.46),
        ],
        BRONZE,
        16,
        caps=False,
    )
    # A dark grate over the bottom siphon.
    metal.block(x, y - 0.563, 0.19, 1.52, 0.26, 0.34, IRON)
    heat.block(x, y - 0.68, 0.17, 1.28, 0.041, 0.267, HOT, 0.012)
    metal.beam((x, y - 0.45, 0.73), (x, y - 0.45, 0.23), 0.78, BRONZE, 0.48, 10)
    for i in (-1, 0, 1):
        metal.block(x + i * 0.436, y - 0.739, 0.24, 0.105, 0.145, 0.228, IRON, 0.021)
    for i in range(16):
        a = tau * i / 16
        metal.beam(radial(x, y, 1.29, a, 0.78), radial(x, y, 1.787, a, 2.7), 0.078, IRON, 0.14, 5)
        metal.beam(radial(x, y, 1.83, a, 2.31), radial(x, y, 1.99, a, 2.31), 0.069, GILT)
    for h, r in ((1.07, 1.609), (2.22, 1.845)):
        metal.lathe(
            x, y, [(r, h), (r + 0.054, h + 0.037), (r + 0.059, h + 0.16), (r, h + 0.2)], IRON, 16, caps=False
        )
    for side in (-1, 1):
        px = x + side * 2.15
        stone.lathe(px, y, [(0.68, -1.62), (0.59, -0.35), (0.44, 2.74), (0.51, 2.82), (0.376, 3.14)], IRON, 8)
        metal.beam((x + side * 1.43, y, z), (px + side * 0.48, y, z), 0.346, BRONZE, sides=10)
        metal.curved(
            [
                (px, y - 0.62, -0.53),
                (px + side * 0.13, y - 0.71, 2.46),
                (px, y - 0.49, 3.355),
                (px - side * 0.54, y, 3.55),
                (px - side * 0.87, y, 3.29),
            ],
            [0.23, 0.181, 0.162, 0.162, 0.16],
            IRON,
            8,
            3,
        )
        metal.lathe(px - side * 0.87, y, [(0.22, 3.18), (0.22, 3.35)], GILT, 8)


def foundry(stone, metal, heat, lights, rng):
    stream = Batch("Spillways", magma(True), smooth=True)
    atlas = []
    for x, y, w, z, build in [
        (0.62, 7.94, 2.04, 2.36, bellows),
        (-8.2, 6.58, 1.16, 1.67, kiln),
        (8.4, 6.12, 1.28, 1.74, crucible),
    ]:
        build(stone, metal, heat, x, y, w, z)
        if build == crucible:
            # Molten steel froths under the mouths of the two feed pipes.
            charge = stream.ring(circle(x, y, 2.57, 1.62, 16), HOT)
            stream.faces.append(charge)
            atlas.extend([(stream.points[k][0] * 0.287, stream.points[k][1] * 0.68) for k in charge])
            for sign in (-1, 1):
                px = x + w * sign
                ladle(
                    stream,
                    atlas,
                    px,
                    y + 0.032,
                    0.242,
                    0.41,
                    sign * 0.542,
                    -0.31 * sign,
                    spout=3.265,
                    fall=0.73,
                )
        else:
            stone.block(x, y + 0.84, -1.74, 3.72 * w, 2.1, z + 2.52, PITCH)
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
        outlet = w * (0.76 if build == crucible else 0.98)
        ladle(stream, atlas, x, y - 0.55, outlet, 1.596, x)
        for side in (-1, 1):
            ladle(
                stream,
                atlas,
                x + outlet * 0.438 * side,
                y - 0.62,
                0.143 * w,
                1.22,
                side * x / 3,
                side * 0.084,
            )
        lights.extend(
            [((x, y - 1.32, z), (17, 3.7, 0.61), 4.5), ((x, y - 1.28, -0.09), (16, 3.1, 0.32), 4.12)]
        )
    stream.object(uvs=atlas)
    for a, b, d in [
        ((-6.66, 6.6, 2.59), (-2.18, 7.94, 3.27), 1.28),
        ((3.3, 7.94, 3.27), (6.28, 6.1, 2.91), 0.89),
        ((-9.93, -5.53, 2.08), (-4.23, -7.30, 1.52), 1.21),
        ((4.76, -7.31, 1.87), (10.1, -5.61, 2.32), 2.16),
    ]:
        chain(metal, a, b, d, 0.19)
    for x, y, h in [(-9.93, -5.53, 2.08), (-4.23, -7.30, 1.52), (4.76, -7.31, 1.87), (10.1, -5.61, 2.32)]:
        stone.lathe(
            x,
            y,
            [
                (0.91, -1.57),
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
        heat.lathe(x, y, [(0.475, h + 0.136), (0.432, h + 0.151)], HOT, 8)
        for k in range(6):
            a = 1.91 * k + y
            mid = radial(x, y, 0.29, a, h + 0.212)
            metal.beam(
                radial(*mid[:2], 0.267, a + 1.57, mid[2] - 0.04),
                radial(*mid[:2], 0.272, a - 1.57, mid[2] + 0.047),
                0.087,
                PITCH,
                0.106,
                5,
            )
        for k in range(6):
            a = 1.274 * k + x
            px, py, _ = radial(x, y, 0.21, a, h)
            metal.lathe(px, py, [(0.11, h + 0.153), (0.092, h + 0.269)], PITCH, 6)
            heat.lathe(px, py, [(0.09, h + 0.268), (0.064, h + 0.286)], HOT, 6)
        for i in range(8):
            a = (i + 0.5) * tau / 8
            foot, tip = radial(x, y, 0.58, a, h - 0.11), radial(x, y, 0.72, a, h + 0.54)
            metal.beam(foot, tip, 0.087, BRONZE, 0.026, 5)
            metal.beam(radial(x, y, 0.597, a, h - 0.96), foot, 0.046, IRON, 0.072, 4)
            stud = radial(x, y, 0.665, a, h - 0.17)
            metal.beam(stud, radial(x, y, 0.81, a, h - 0.17), 0.081, GILT, 0.051, 6)
        socket("Brazier", (x, y, h + 0.23))
        lights.append(((x, y, h + 0.46), (9, 1.9, 0.27), 3.46))


def forge(path):
    clear_scene()
    sites = [Site("forge-road0", "forge-"), Site("forge-road1", "forge-")]
    rng = Random(5217)
    stone = Batch("Iron roads", grain("Basalt", 579), 0.596)
    metal = Batch("Forge fittings", mat_bronze(), 0.67)
    heat = Batch("Seams", mat_simple_gloss("Crucible", "#f77013", 0.32, 0.22, "#ff510a", 3.57))
    geology(sites, Random(5217))
    lights = []
    plates = Batch("Firebrick", clinker())
    uvs = []
    for site in sites:
        causeway(site, stone, metal, heat, plates, uvs, rng)
    for x, y in sites[0].pads:
        support(stone, metal, heat, x, y, 1.064)
        lights.append(((x, y, -1.16), (7.2, 0.975, 0.107), 3.44))
    for x in (-10.1, 10.2):
        support(stone, metal, heat, x, 0, 1.65)
    foundry(stone, metal, heat, lights, rng)
    # Keep the bounce from the lava. Reserve the direct component for
    # the broad live sources that also reach passing armour.
    live = [light for light in sites[0].sources if light.get("parent") == "forge"]
    bake({stone: None, plates: uvs}, lights, sky="#7993c3", ground="#f76229", ambient=0.83, live=live)
    metal.object()
    heat.object()
    export_glb(path, charts=(stone.mat, plates.mat))
