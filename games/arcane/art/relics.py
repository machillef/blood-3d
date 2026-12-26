"""The sun compass turns up on the masonry, build sites and the guarded relic."""

from math import cos, sin, tau

import bpy
import numpy as np

from craft import Batch, circle, radial
from courts import grain
from materials import (
    clear_scene,
    export_glb,
    fbm,
    mat_simple_gloss,
    mix,
    pbr_surface,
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


def pad(path):
    """An empty compass rose. A brass escutcheon unfolds with the first build."""
    clear_scene()
    stone = Batch("Carved slate", grain("Slate", 149, 128), 1.0)
    trim = Batch("Bearings", alloy(), 1.0)
    light = Batch("Mark of the ward", mat_simple_gloss("Sunstone", "#fff0bd", 0.27, 0.26, "#ffc568", 1.42))
    # Stepped outer stones with a recessed copper dial. The crest of the
    # outer course sits just above the underside of an installed tower.
    stone.lathe(
        0,
        0,
        [(0.849, -0.059), (0.876, 0.041), (0.834, 0.106), (0.696, 0.117), (0.671, 0.095)],
        "#929393",
        24,
        tau / 48,
    )
    trim.lathe(0, 0, [(0.734, 0.084), (0.725, 0.119), (0.689, 0.132), (0.666, 0.108)], HONEY, 24)
    stone.lathe(0, 0, [(0.664, 0.066), (0.643, 0.134), (0.488, 0.127), (0.45, 0.145)], "#345057", 32)
    trim.inset(0, 0, 0.147, 0.397, 0.423, 0, tau, GOLD, 32)
    trim.inset(0, 0, 0.135, 0.63, 0.657, 0, tau, GOLD, 32)
    for i in range(8):
        a = tau * i / 8

        def p(r, da, h):
            return radial(0, 0, r, a + da, h)

        stone.slab(
            [
                p(r, da, 0)[:2]
                for r, da in ((0.756, 0.036), (0.845, 0.023), (0.861, 0.388), (0.841, 0.729), (0.758, 0.741))
            ],
            0.061,
            0.139,
            "#aaaba0" if i % 2 else "#7b837d",
            0.021,
        )
        trim.blade(
            p(0.494, 0, 0.141),
            p(0.717, 0.105, 0.135),
            p(0.902, 0, 0.076),
            p(0.717, -0.105, 0.135),
            p(0.714, 0, 0.193),
            GOLD,
            (0, 0, -0.116),
        )
        trim.inset(0, 0, 0.138, 0.476, 0.491, a + 0.091, a + 0.689, HONEY, 6)
        for k in range(1, 6):
            angle = a + k * tau / 48
            trim.inset(0, 0, 0.139, 0.492, 0.531 if k % 3 else 0.564, angle - 0.017, angle + 0.017, HONEY, 1)
        light.inset(0, 0, 0.139, 0.578, 0.601, a + 0.136, a + 0.651, "#ffc788", 5)
    # Four bright points and their shared central key make a plus on the
    # smallest board. The raised ridge separates the two faces at a distance.
    for i in range(4):
        a = i * tau / 4

        def arm(r, t, z):
            return (r * cos(a) - t * sin(a), r * sin(a) + t * cos(a), z)

        trim.blade(
            arm(-0.05, 0, 0.151),
            arm(0.228, 0.105, 0.151),
            arm(0.421, 0, 0.15),
            arm(0.228, -0.105, 0.151),
            arm(0.172, 0, 0.181),
            GOLD,
            (0, 0, -0.06),
        )
        light.blade(
            arm(-0.082, 0, 0.181),
            arm(0.201, 0.069, 0.177),
            arm(0.355, 0, 0.17),
            arm(0.201, -0.069, 0.177),
            arm(0.142, 0, 0.241),
            "#ffd48e",
            (0, 0, -0.076),
        )
        for k in (-1, 1):
            trim.beam(arm(0.045, k * 0.089, 0.156), arm(0.112, k * 0.196, 0.151), 0.022, HONEY, 0.007, 4)
        light.blade(
            arm(0.181, 0.181, 0.15),
            arm(0.204, 0.148, 0.15),
            arm(0.274, 0.274, 0.15),
            arm(0.148, 0.204, 0.15),
            arm(0.194, 0.194, 0.172),
            "#d99838",
            (0, 0, -0.046),
        )
    trim.lathe(0, 0, [(0.109, 0.184), (0.122, 0.209), (0.109, 0.219)], GOLD, 4, tau / 8)
    light.lathe(0, 0, [(0.087, 0.217), (0.069, 0.234), (0.018, 0.245)], IVORY, 4, tau / 8)
    for batch in (stone, trim, light):
        batch.object()
    # A little enamelled shield, set at an angle facing the player.
    brass = Batch("Rank plate", trim.mat, 1.41)
    profile = [
        (-0.366, 0.036),
        (-0.288, 0.113),
        (0.288, 0.113),
        (0.366, 0.036),
        (0.314, -0.079),
        (0, -0.159),
        (-0.314, -0.079),
    ]
    for factor, z, color in [(1, 0, GOLD), (0.95, 0.024, HONEY), (0.87, 0.043, "#202124")]:
        brass.slab([(x * factor, y * factor) for x, y in profile], z - 0.06, z + 0.023, color, 0.019)
    badge = brass.object()
    badge.rotation_euler[0] = 0.726
    gems = []
    for k in range(3):
        crystal = Batch("Rank", light.mat)
        crystal.blade(
            (0, -0.09, 0), (-0.058, 0, 0), (0, 0.077, 0), (0.058, 0, 0), (0, 0, 0.033), IVORY, (0, 0, -0.061)
        )
        jewel = crystal.object()
        jewel.parent = badge
        gems.append(jewel)
    # The clip cursor is the rank. Retracted pieces fit under the dial at
    # zero. The stage can drive it in either direction without a history.
    scene = bpy.context.scene
    scene.render.fps = 24
    scene.frame_start, scene.frame_end = 1, 97
    for level in range(5):
        rank = min(3, level)
        frame = 1 + level * 24
        badge.location = (0, -0.861, 0.176) if rank else (0, -0.31, 0.061)
        badge.scale = (1,) * 3 if rank else (0.032,) * 3
        for k, mark in enumerate(gems):
            on = k < rank
            mark.scale = (1,) * 3 if on else (0.03,) * 3
            mark.location = ((k - (rank - 1) * 0.5) * 0.183, -0.011, 0.075) if on else (0.187, 0, 0.032)
        for part in [badge, *gems]:
            part.keyframe_insert("scale", frame=frame)
            part.keyframe_insert("location", frame=frame)
    export_glb(path)
