"""The sun compass turns up on the masonry, build sites and the guarded relic."""

from math import cos, sin, tau

import numpy as np

from craft import Batch, circle, radial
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


def crystal(heart, bottom_z, lower_ring, upper_ring, top_z, sides=8, phase=0.12):
    """Cut a closed mineral with two staggered rings of triangular facets."""
    bottom = heart.vertex((0, 0, bottom_z), "#8cfcff")
    lower = heart.ring(circle(0, 0, *lower_ring, sides, phase), "#c2ffff")
    upper = heart.ring(circle(0, 0, *upper_ring, sides, phase + tau / (2 * sides)), "#b9faff")
    top = heart.vertex((0, 0, top_z), "#ffffff")
    for i in range(sides):
        heart.faces.extend(
            [
                (bottom, lower[i], lower[i - 1]),
                (lower[i - 1], lower[i], upper[i - 1]),
                (upper[i - 1], lower[i], upper[i]),
                (upper[i - 1], upper[i], top),
            ]
        )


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
