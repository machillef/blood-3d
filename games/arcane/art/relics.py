"""The sun compass turns up on the masonry, build sites and the guarded relic."""

import math
from math import cos, sin, tau

import numpy as np

from craft import Batch, circle, radial, tint, weather
from courts import grain
from materials import (
    clear_scene,
    export_glb,
    fbm,
    loop,
    mat_simple_gloss,
    mix,
    pbr_surface,
    pivot,
    rgb,
    smoothstep,
)

GOLD = "#f0bb68"
HONEY = "#b07d44"
PATINA = "#4d8280"
SLATE = "#414c56"
IVORY = "#e6ddc4"
STEEL = "#c3e0e1"


def alloy():
    """Brushed, slightly oxidised alloy, tinted at each vertex."""
    aged = fbm(389, 4, 16, 39, n=128)
    brush = fbm(33, (5, 84), (18, 123), n=128)
    oxide = smoothstep(0.56, 0.74, aged)
    patina = mix(rgb("#eff0ec"), rgb("#8eaca4"), oxide)
    return pbr_surface(
        "Fire gilt",
        patina,
        aged * 0.004 + brush * 0.002,
        0.19 + 0.15 * brush + 0.28 * oxide,
        0.79 - 0.47 * oxide,
        0.72,
    )


def jewel(name, low, high, light, n=128):
    """Stratified crystal with a luminous vein and darker edges."""
    y, x = np.mgrid[:n, :n] / n
    cloud = fbm(16, (7, 2), (25, 6), (65, 14), n=n)
    # Light crossing a band of inclusions. The dark side retains the
    # colour of the mineral even as its surface turns away from the sun.
    grain = fbm(34, (12, 15), (55, 43), (86, 109), n=n)
    vein = 0.5 + 0.5 * np.sin(tau * (2 * x + 0.23 * np.sin(y * tau) + 0.6 * cloud + 0.12 * grain))
    t = np.clip(0.52 * cloud + 0.48 * vein, 0, 1)
    color = mix(rgb(low), rgb(high), smoothstep(0.24, 0.88, t))
    lightness = 0.59 * smoothstep(0.33, 0.82, t) + 0.41 * grain
    glow = mix(rgb(low) * 0.88, rgb(high), lightness)
    fire = smoothstep(0.87, 0.985, vein) * smoothstep(0.24, 0.68, cloud)
    glow = mix(glow, rgb("#f3ffef"), 0.39 * fire)
    if n >= 256:
        # Light trapped along internal fractures.
        split = np.abs(np.sin(tau * (3 * y + 2 * x + 0.28 * cloud + 0.18 * grain)))
        threads = (1 - smoothstep(0.016, 0.09, split)) * smoothstep(0.38, 0.79, grain)
        glow = mix(glow, rgb("#e6fffd"), threads * 0.8)
        color = mix(color, rgb("#c7e8ff"), smoothstep(0.808, 0.86, grain))
    mat = pbr_surface(
        name,
        color * 0.64,
        cloud * 0.004,
        0.11 + 0.13 * cloud,
        0.25,
        0.67,
        glow=glow * (0.73 + 0.52 * glow),
        glow_strength=light,
    )
    mat["blood_scroll"] = [0.015, 0.051]
    mat["blood_glow_depth"] = 0.37 if n >= 256 else 0.215
    return mat


def compass(stone, trim, light, radius, z):
    """The same eight notches fit the foundation of every tower."""
    stone.lathe(0, 0, [(radius, -0.07), (radius, z - 0.044), (0.96 * radius, z)], "#727677", 16, tau / 32)
    stone.lathe(0, 0, [(radius * 0.83, z), (radius * 0.79, z + 0.032)], "#485053", 16, tau / 32)
    trim.inset(0, 0, z + 0.006, radius * 0.83, radius * 0.88, 0, tau, GOLD, 32)
    trim.inset(0, 0, z + 0.036, radius * 0.49, radius * 0.515, 0, tau, HONEY, 32)
    for i in range(8):
        a = tau * i / 8
        col = GOLD if i % 2 == 0 else "#ba9859"
        trim.slab(
            [
                radial(0, 0, r * radius, a + da, 0)[:2]
                for da, r in [(-0.081, 0.82), (0, 0.65), (0.081, 0.82), (0, 1.03)]
            ],
            z - 0.01,
            z + 0.06,
            col,
            0.012,
        )
        light.inset(0, 0, z + 0.04, 0.685 * radius, 0.72 * radius, a + 0.114, a + 0.67, "#fff8dd", 4)


def pad(path):
    clear_scene()
    stone = Batch("Carved slate", grain("Slate", 149, 128), 1.0)
    trim = Batch("Bearings", alloy(), 1.0)
    light = Batch("Mark of the ward", mat_simple_gloss("Sunstone", "#fff0bd", 0.32, 0.39, "#ffcb70", 1.42))
    compass(stone, trim, light, 0.834, 0.108)
    # Four tapered arms read as a plus even in the small window.
    for i in range(4):
        a = tau * i / 4
        q = [
            (r * cos(a) - x * sin(a), r * sin(a) + x * cos(a))
            for r, x in [(0.034, 0.055), (0.193, 0.053), (0.305, 0), (0.193, -0.053), (0.034, -0.055)]
        ]
        light.slab(q, 0.144, 0.162, "#fff3c9", 0.008)
        trim.inset(0, 0, 0.149, 0.337, 0.36, a + 0.15, a + tau / 4 - 0.15, GOLD, 6)
    light.lathe(0, 0, [(0.09, 0.144), (0.077, 0.176)], "#fffff0", 4, tau / 8)
    # A quarter turn per level. Only the face that has rolled into the
    # recessed window at the front of the dial is visible from the board.
    marks = Batch("Rank", light.mat)
    for side in (-1, 1):
        trim.block(side * 0.346, -0.762, 0.0, 0.056, 0.229, 0.255, GOLD, 0.016)
    rims = [
        stone.ring(
            [(x, -0.774 + y, 0.113 + z) for y, z in [(0, 0.15), (-0.15, 0), (0, -0.15), (0.15, 0)]], "#39353a"
        )
        for x in (-0.33, 0.33)
    ]
    stone.join(*rims)
    trim.block(0, -0.774, 0.244, 0.682, 0.037, 0.026, HONEY, 0.008)
    trim.block(0, -0.911, 0.091, 0.667, 0.041, 0.042, HONEY, 0.011)
    for level in range(1, 4):
        angle = tau * (3 / 8 - level / 4)

        def face(x, d):
            return (
                x,
                -0.774 + cos(angle) * 0.116 + d * sin(angle),
                0.113 + sin(angle) * 0.116 - d * cos(angle),
            )

        for i in range(level):
            x = (i - (level - 1) * 0.5) * 0.201
            marks.faces.append(
                marks.ring([face(x - 0.063, 0), face(x, -0.081), face(x + 0.063, 0), face(x, 0.081)], IVORY)
            )
    loop(pivot(marks.object(), (0, -0.774, 0.113)), 4, turn=(1, 0, 0))
    for batch in (stone, trim, light):
        batch.object()
    export_glb(path)


def vortex():
    """A polar flow map. Noise travels around the rim as the spiral narrows."""
    n = 256
    r, a = np.mgrid[:n, :n] / n
    fleck = fbm(139, (8, 13), (16, 39), (57, 125), n=n)
    fog = fbm(851, (5, 5), (11, 18), (43, 83), n=n)
    edge = 0.841 + 0.052 * np.sin(tau * 3 * a) + 0.14 * (fog - 0.5)
    halo = np.exp(-np.square((r - edge) * 11))
    core = np.exp(-np.square((r - edge) * 54))
    swirl = 0.5 + 0.5 * np.cos(tau * (a * 5 + r * 2.1 + 0.67 * fleck))
    t = np.minimum(
        1.0, (0.26 + 0.74 * swirl) * smoothstep(0.14, 0.85, fog) * smoothstep(0.04, 0.78, r) + 0.7 * halo
    )
    dye = mix(rgb("#0e061f"), rgb("#9432ee"), t)
    dye = mix(dye, rgb("#ffc8ff"), np.minimum(1.0, core * 0.94 + 0.13 * halo))
    shimmer = (fleck > 0.802) & (r > 0.23) & (r < 0.89)
    dye[shimmer] = rgb("#ffc2f9")
    gas = pbr_surface("The breach", dye, fog * 0.008, 0.74, 0, glow=dye, glow_strength=3.7)
    gas["blood_scroll"] = [-0.15, 0.0]
    mist = Batch("Eye of dusk", gas, smooth=True)
    uvs = []
    for i in range(10):
        t = 0.003 + 0.997 * i / 9
        for k in range(49):
            a = k * tau / 48
            x = 0.929 * t * cos(a)
            z = 1.38 + 1.146 * t * sin(a)
            y = 0.16 * z + 0.67 * (1 - t) ** 2 - 0.087
            mist.vertex((x, y, z), "#71439b")
            uvs.append((k / 48 + 0.58 * (1 - t) ** 1.65, t * 0.967))
            if k and i:
                v = len(uvs) - 1
                mist.faces.append((v - 50, v - 1, v, v - 49))
    mist.object(uvs=uvs)


def portal(path):
    clear_scene()
    arch = Batch("Shard gate", grain("Obsidian", 78, 128), 0.78)
    trim = Batch("Old silver", alloy(), 1.0)
    rune = Batch("Wards", mat_simple_gloss("Lost glyph", "#ba83ff", 0.28, 0.25, "#d45cff", 3.15))
    arch.lathe(0, 0, [(1.29, -0.07), (1.29, 0.11), (1.22, 0.17), (1.1, 0.17), (1.09, 0.226)], "#483e5b", 12)
    trim.inset(0, 0, 0.18, 1.132, 1.186, 0, tau, STEEL, 32)
    rune.inset(0, 0, 0.23, 0.95, 0.969, 0, tau, IVORY, 32)
    vortex()

    def rim(a, r=1.0, offset=0.0):
        z = 1.38 + 1.146 * r * sin(a)
        return (0.929 * r * cos(a), 0.16 * z + offset, z)

    for k in range(19):
        a, b = (k + 0.028) * tau / 19, (k + 0.972) * tau / 19
        mid = (a + b) * 0.5
        d = 1.14 + 0.066 * cos(5 * mid) ** 2
        outer = [rim(a, 0.968, -0.08), rim(a, d, -0.113), rim(b, d, -0.113), rim(b, 0.968, -0.08)]
        front = arch.ring(outer, tint("#665975", 0.89 + 0.12 * sin(k * 2.2)))
        back = arch.ring([(x, y + 0.39, z) for x, y, z in outer], "#2d2a44")
        arch.join(back, front)
        arch.faces.extend((front, back[::-1]))
        trim.sweep([rim(a, 1.03, -0.123), rim(mid, 1.08, -0.132), rim(b, 1.03, -0.123)], 0.028, STEEL, 4)
        if k % 2 == 0:
            rune.beam(rim(mid, 1.03, -0.145), rim(mid, 1.146, -0.147), 0.027, IVORY, 0.014, 4)
    trim.sweep([rim(i * tau / 44, 0.958, -0.118) for i in range(44)], 0.047, "#b99686", 6, True)
    for sign in (-1, 1):
        x = sign * 1.047
        arch.lathe(
            x, 0, [(0.369, 0.12), (0.387, 0.29), (0.318, 0.38), (0.219, 0.98), (0.254, 1.13)], SLATE, 7
        )
        trim.lathe(x, 0, [(0.345, 0.33), (0.368, 0.404), (0.342, 0.454)], GOLD, 7)
        for j in (0, 1):
            spine = [
                (x, -0.148 + j * 0.39, 0.77),
                (sign * (1.27 + j * 0.1), -0.098 + j * 0.37, 1.51),
                (sign * (1.31 + j * 0.12), 0.119 + j * 0.39, 2.06 + j * 0.21),
                (sign * (1.14 + j * 0.15), 0.32 + j * 0.42, 2.54 + j * 0.35),
            ]
            arch.sweep(spine, [0.157, 0.216, 0.138, 0.008], "#48394a", 5)
            trim.sweep([(a, b - 0.17, c) for a, b, c in spine[:3]], [0.033, 0.052, 0.009], GOLD, 5)
        trim.sweep(
            [(sign * 1.11, -0.16, 0.74), (sign * 1.16, -0.184, 1.13), (sign * 1.29, -0.293, 1.43)],
            [0.142, 0.087, 0.009],
            GOLD,
            5,
        )
    arch.blade(
        (0, 0.23, 2.15),
        (-0.38, 0.34, 2.72),
        (0, 0.52, 3.34),
        (0.38, 0.34, 2.72),
        (0, 0.064, 2.71),
        "#746783",
        (0, 0.58, 0),
    )
    rune.blade(
        (0, 0.01, 2.48),
        (-0.126, 0.023, 2.737),
        (0, 0.13, 3.084),
        (0.126, 0.023, 2.737),
        (0, -0.049, 2.75),
        "#ecacff",
        (0, 0.33, 0),
    )
    weather(arch, trim)
    arch.object(polish=0.36)
    trim.object(polish=0.73)
    loop(pivot(rune.object(), (0, 0.22, 1.38)), 2, grow=0.012)
    export_glb(path)


def sanctum(path):
    clear_scene()
    altar = Batch("Shrine", grain("First marble", 353, 128), 1.03)
    trim = Batch("Crown of the sun", alloy(), 0.85)
    light = Batch("Sigil", mat_simple_gloss("Aether", "#b1fff5", 0.26, 0.1, "#66ffed", 2.23))
    heart = Batch("Heart of dawn", jewel("Celestite", "#034f85", "#94fffa", 2.73, 256), 0.86)
    altar.lathe(
        0,
        0,
        [
            (1.26, -0.084),
            (1.26, 0.093),
            (1.17, 0.156),
            (1.07, 0.175),
            (1.07, 0.268),
            (0.963, 0.332),
            (0.966, 0.429),
            (0.92, 0.46),
        ],
        IVORY,
        24,
    )
    trim.lathe(0, 0, [(1.22, 0.116), (1.229, 0.14), (1.184, 0.16)], HONEY, 24)
    trim.lathe(0, 0, [(0.972, 0.373), (0.982, 0.393), (0.969, 0.42)], GOLD, 24)
    trim.lathe(0, 0, [(1.082, 0.217), (1.107, 0.24), (1.07, 0.29)], GOLD, 24)
    trim.inset(0, 0, 0.467, 0.84, 0.913, 0, tau, GOLD, 36)
    light.inset(0, 0, 0.467, 0.537, 0.587, 0, tau, IVORY, 36)
    altar.lathe(0, 0, [(0.47, 0.451), (0.415, 0.548), (0.286, 0.631), (0.369, 0.766)], SLATE, 10)
    trim.lathe(0, 0, [(0.363, 0.719), (0.43, 0.807), (0.372, 0.836)], GOLD, 10)
    for i in range(8):
        a = i * tau / 8
        trim.inset(0, 0, 0.466, 0.628, 0.79, a - 0.048, a + 0.048, HONEY, 2)
        light.inset(0, 0, 0.468, 0.73, 0.831, a + 0.326, a + 0.459, IVORY, 2)

    # Engraved bronze inlay and a luminous band beneath the sunstone.
    trim.inset(0, 0, 0.468, 0.53, 0.568, 0, tau, HONEY, 48)
    for i in range(32):
        a = i * tau / 32
        trim.inset(0, 0, 0.469, 0.84, 0.89, a - 0.014, a + 0.014, HONEY, 2)
        if i % 4 == 2:
            light.slab(
                [
                    radial(0, 0, r, a + da, 0)[:2]
                    for r, da in [(0.594, 0), (0.718, -0.073), (0.84, 0), (0.718, 0.073)]
                ],
                0.47,
                0.484,
                IVORY,
                0.005,
            )
        if i % 2:
            x, y = 0.339 * cos(a), 0.339 * sin(a)
            trim.sweep(
                [(x * 1.2, y * 1.2, 0.498), (x * 0.94, y * 0.94, 0.624), (x * 1.12, y * 1.12, 0.78)],
                [0.039, 0.018, 0.043],
                GOLD,
                5,
            )
    light.lathe(0, 0, [(0.301, 0.834), (0.303, 0.853), (0.106, 0.874)], IVORY, 24)
    for j in range(12):
        a = tau * j / 12
        trim.blade(
            radial(0, 0, 0.34, a, 0.709),
            radial(0, 0, 0.436, a - 0.101, 0.806),
            radial(0, 0, 0.442, a, 0.94),
            radial(0, 0, 0.436, a + 0.101, 0.806),
            radial(0, 0, 0.477, a, 0.822),
            GOLD,
            (0, 0, -0.021),
        )

    # Stone arches bend like the ribs of a reliquary. The front opens onto the road.
    for sign in (-1, 1):
        path_out = [
            (sign * 0.925, 0.264, 0.29),
            (sign * 0.983, 0.344, 1.02),
            (sign * 0.893, 0.384, 1.82),
            (sign * 0.596, 0.493, 2.31),
            (sign * 0.092, 0.625, 2.847),
        ]
        r = [0.234, 0.198, 0.165, 0.108, 0.019]
        altar.curved(path_out, r, "#b7c1be", 14, 6)
        for bias in (-0.48, 0.48):
            line = [(x + sign * bias * size, y - 0.875 * size, z) for (x, y, z), size in zip(path_out, r)]
            trim.curved(line, [0.034, 0.031, 0.023, 0.014, 0.005], GOLD, 7, 5)
        trim.curved(
            [(x, y - size, z) for (x, y, z), size in zip(path_out, r)],
            [0.049, 0.04, 0.025, 0.019, 0.007],
            "#345066",
            8,
        )
        light.curved(
            [(x, y - size - 0.024, z) for (x, y, z), size in zip(path_out, r)],
            [0.014, 0.017, 0.01, 0.009, 0.001],
            IVORY,
            5,
        )
        for x, y, z, rad in [(sign * 0.958, 0.311, 0.631, 0.247), (sign * 0.982, 0.341, 0.985, 0.211)]:
            trim.lathe(
                x,
                y,
                [(rad * 0.94, z - 0.072), (rad * 1.12, z - 0.05), (rad * 1.12, z + 0.009), (rad, z + 0.028)],
                GOLD,
                12,
            )
        trim.curved(
            [(x * 0.82, y - 0.14, z) for x, y, z in path_out], [0.079, 0.064, 0.05, 0.067, 0.009], GOLD, 5
        )
        trim.curved(
            [(sign * 0.92, 0.28, 1.06), (sign * 1.19, 0.29, 1.49), (sign * 1.295, 0.42, 1.983)],
            [0.093, 0.11, 0.009],
            GOLD,
            5,
        )
        altar.curved(
            [(sign * 0.65, -0.422, 0.375), (sign * 0.78, -0.56, 0.818), (sign * 0.7, -0.495, 1.206)],
            [0.157, 0.085, 0.003],
            IVORY,
            6,
        )
        trim.lathe(sign * 0.756, -0.54, [(0.128, 0.694), (0.14, 0.74), (0.102, 0.788)], GOLD, 6)
    trim.sweep(
        [
            (0.867 * cos(i * tau / 48), 0.476 + 0.26 * sin(i * tau / 48), 1.7 + 0.94 * sin(i * tau / 48))
            for i in range(48)
        ],
        0.041,
        GOLD,
        6,
        True,
    )
    light.blade(
        (0, 0.47, 2.43),
        (-0.14, 0.46, 2.76),
        (0, 0.65, 3.12),
        (0.14, 0.46, 2.76),
        (0, 0.386, 2.74),
        "#befff4",
        (0, 0.33, 0),
    )
    heart.lathe(
        0,
        0,
        [(0.009, 0.92), (0.27, 1.42), (0.459, 1.87), (0.431, 1.938), (0.298, 2.083), (0.007, 2.594)],
        "#b7faff",
        8,
        0.17,
    )
    for k in range(3):
        a = k * tau / 3
        x, y = 0.53 * cos(a), 0.53 * sin(a)
        z = 1.53 + 0.16 * sin(a + 0.14)
        heart.lathe(
            x, y, [(0.005, z - 0.29), (0.105, z + 0.012), (0.082, z + 0.077), (0.004, z + 0.29)], "#c7fff9", 5
        )
    weather(altar, trim)
    altar.object(polish=0.62)
    trim.object(polish=0.84)
    light.object()
    loop(pivot(heart.object(), (0, 0, 1.68)), 4, turn=(0, 0, 1), lift=0.119)
    export_glb(path)
