"""Tidewatch. A pitch-sealed causeway among tide mills, lock gates and fishing boats."""

from math import cos, exp, pi, sin, tau
from random import Random

import numpy as np

from courts import Site, grain
from craft import Batch, radial, tint, weather
from grove import boulder
from lightmap import bake, emission
from materials import (
    clear_scene,
    export_glb,
    fbm,
    loop,
    mat_bronze,
    mat_simple_gloss,
    mix,
    pbr_surface,
    pivot,
    rgb,
    smoothstep,
)

ASHLAR = ("#96a4af", "#a0b2b2", "#88929d", "#9c9ca2", "#727b8d", "#9eafa9")
OAK = ("#bd875c", "#aa724e", "#c59362", "#b68860", "#9b694c")
CABLE = "#d9b27c"
MIDNIGHT = "#16233b"
COPPER = "#f3c895"
VERDIGRIS = "#4e9b9a"
WHITE = "#ffffff"


QUAYS = (
    (8.53, 6.17, -0.57),
    (-11.12, 4.24, 1.12),
    (11.23, -4.75, 0.15),
    (-10.28, -5.04, -0.14),
)


def oak():
    """Saw through branches and bend the annual rings around their eyes."""
    n = 384
    y, x = np.mgrid[:n, :n] / n
    warp = fbm(27, (3, 5), (7, 10), (17, 20), n=n)
    pores = fbm(214, (6, 124), (17, 151), n=n)
    streak = fbm(63, (4, 23), (9, 46), (22, 87), n=n)
    worn = fbm(6, (3, 4), (9, 26), (13, 48), n=n)
    spine = y + 0.024 * warp + 0.003 * streak
    eyes = np.zeros_like(y)
    for a, b, r in ((0.24, 0.22, 0.075), (0.81, 0.51, 0.043), (0.55, 0.79, 0.061)):
        dx, dy = (x - a + 0.5) % 1 - 0.5, (y - b + 0.5) % 1 - 0.5
        d = np.hypot(0.62 * dx, dy) / r
        spine -= 0.64 * dy * np.exp(-1.44 * d * d)
        eyes = np.maximum(eyes, np.exp(-6 * d * d) + 0.23 * np.exp(-d * d) * (1 + np.cos(21 * d)))
    rings = (0.5 + 0.5 * np.cos(tau * spine * 39)) ** 4
    split = smoothstep(0.49, 0.68, worn) * smoothstep(0.68, 0.81, pores)
    dark = np.clip(0.33 * rings + 0.6 * eyes + 0.78 * split, 0, 1)
    grain = np.clip(0.81 * streak + 0.55 * pores - dark, 0, 1)
    wet = smoothstep(0.33, 0.62, 0.72 * warp + 0.28 * worn + 0.22 * (0.6 - grain))
    oak = mix(rgb("#734c33"), rgb("#fff6dd"), grain)
    m = pbr_surface(
        "Oiled oak",
        oak * (1 - 0.19 * wet[..., None]),
        0.0035 * pores + 0.011 * streak - 0.014 * dark,
        0.47 + 0.16 * pores + 0.13 * worn,
        depth=0.56,
        coat=(0.08 + 0.67 * wet, 0.31 - 0.18 * wet + 0.076 * pores, 0.26),
    )
    m.use_backface_culling = True
    return m


def shoals(site):
    """Runnels around the old reef. A deep channel cuts between the two banks."""
    n = 256
    v, u = np.mgrid[:n, :n] / n
    silt = fbm(61, 6, 17, 37, n=n)
    drift = fbm(88, (4, 3), (11, 7), n=n)
    grit = fbm(275, 54, 114, n=n)
    waves = 0.5 + 0.5 * np.sin(tau * (u * 4 + v * 19 + drift))
    sand = mix(rgb("#847758"), rgb("#e8d7ab"), np.clip(0.73 * silt + 0.58 * grit, 0, 1))
    floor = mix(sand * (1.0 - 0.27 * waves[..., None] ** 2), rgb("#4a6254"), smoothstep(0.48, 0.71, drift))
    m = pbr_surface("Ripples in the sand", floor, 0.009 * waves + 0.01 * grit, 0.84)
    m.use_backface_culling = True
    bed = Batch("Shell banks", m, 0.218, True)
    nx, ny = 83, 59
    y, x = np.mgrid[-12 : 14 : ny * 1j, -18 : 18 : nx * 1j]
    d = np.full_like(x, 6)
    for px, py, r, _, _ in site.obstacles:
        d = np.minimum(d, np.hypot(x - px, y - py) - r)
    for px, py, w, h in [
        (-4.1, -6.8, 2.5, 0.83),
        (4.5, -4.2, 2.75, 1.45),
        (5.7, 0.89, 2.95, 1),
        (-1.89, 2.19, 3.6, 1.05),
        (-8.77, 1.77, 2.02, 1.19),
    ]:
        d = np.minimum(d, (np.hypot((x - px) / w, (y - py) / h) - 1.0) * 0.98 + 0.43)
    drift = (
        0.29 * np.sin(2.53 * x + 0.718 * y)
        + 0.28 * np.cos(2.49 * y - 1.12 * x)
        + 0.25 * np.sin(0.98 * x + 1.31 * y)
    )
    depth = 0.48 + 0.23 * drift + 3.9 * smoothstep(0.21, 3.1, d + 0.59 * drift)
    shade = 0.36 + 0.27 * smoothstep(-0.16, 0.81, d) + 0.09 * drift
    for j, i in np.ndindex(ny, nx):
        k = bed.vertex((x[j, i], y[j, i], -0.67 - depth[j, i]), tint("#b6c8b5", shade[j, i]))
        if i * j:
            bed.faces.append((k - nx - 1, k - nx, k, k - 1))
    bed.object()


def tide(site, lamps, pilings):
    """Two scales of wavelets. Vertex paint maps the deep channel and shoals."""
    n = 512
    v, u = np.mgrid[:n, :n] / n
    ripple = fbm(311, (4, 7), (9, 16), (13, 24), n=n)
    phase = tau * (ripple * 1.47 + u * 3 + v * 19)
    swell = 0.89 * fbm(125, (7, 16), (10, 46), (29, 78), n=n) + 0.11 * (0.5 + 0.5 * np.sin(phase))
    cap = fbm(333, (21, 65), (45, 112), (108, 188), n=n)
    foam = smoothstep(0.608, 0.725, 0.50 * swell + 0.42 * cap + 0.08 * ripple)
    tint_water = mix(rgb("#46767c"), rgb("#9bd6ba"), smoothstep(0.23, 0.83, swell))
    m = pbr_surface(
        "Tide",
        mix(tint_water, rgb("#ecffff"), foam),
        swell * 0.028 + cap * 0.011,
        0.23 + 0.34 * foam,
        0.13,
        depth=0.84,
    )
    m["blood_scroll"] = [-0.017, 0.051]
    m["blood_mirror_y"] = -0.67
    m["blood_water"] = {"filter": "#398eaf", "caustics": 0.83}
    shoals(site)
    water = Batch("Estuary", m, 0.173, True)
    nx, ny = 129, 93
    y, x = np.mgrid[-13 : 19 : ny * 1j, -21 : 21 : nx * 1j]
    near = site.clear(x, y)
    for px, py, r, _, _ in site.obstacles:
        near = np.minimum(near, np.hypot(x - px, y - py) - r)
    depth = smoothstep(-0.28, 2.21, near)
    light = np.zeros_like(x)
    for px, py, _ in lamps:
        light += np.exp(-((x - px) ** 2 + (y - py) ** 2) * 1.02)
    for px, py in site.pads:
        # Something substantial rises from the channel under each foundation.
        near = np.minimum(near, np.hypot(x - px, y - py) - 0.98)

    for j, i in np.ndindex(ny, nx):
        a, b = x[j, i], y[j, i]
        hue = tint("#379e9d", 0.41 + 0.17 * sin(a * 0.57 + b * 0.78))
        color = np.array(hue) * (1 - depth[j, i]) + np.array(tint("#104c66", 0.67)) * depth[j, i]
        rim = 0.14 * exp(-abs(near[j, i] - 0.14) * 4.6)
        color += np.array(tint("#94f6f9", rim))
        color += np.array(tint("#ffd38b", light[j, i] * 0.34))
        z = -0.67 + 0.028 * cos(b * 4.2 + a * 0.45) + 0.013 * sin(a * 3.1 + b * 5.4)
        k = water.vertex((a, b, z), color)
        if i * j:
            water.faces.append((k - nx - 1, k - nx, k, k - 1))
    # Waterline traces stay at the pilings as the normal map moves. Do not
    # bake the passing skiffs, troops, towers or shadows into the shallows.
    v, u = np.mgrid[-13:19:768j, -21:21:768j]
    bank = np.full_like(u, 5)
    wx, _, wz = site.nodes["watch"]["position"]
    for px, py, r in (
        pilings
        + [(x, y, 1.018) for x, y in site.pads]
        + [(-10.1, 0, 1.49), (10.2, 0, 1.49), (wx, -wz, 1.31)]
        + [(x, y, r) for x, y, r, _, _ in site.obstacles]
    ):
        bank = np.minimum(bank, np.hypot(u - px, v - py) - r)
    dust = fbm(77, 137, 243, 468, n=768)
    crest = bank + 0.16 * (dust - 0.47) + 0.042 * np.sin(17 * v + 3.0 * np.sin(7 * u))
    lace = np.exp(-np.abs(crest - 0.021) * 21) + 0.31 * np.exp(-np.abs(crest - 0.19) * 31)
    white = (
        lace
        * smoothstep(0.27, 0.67, dust)
        * (0.43 + 0.57 * smoothstep(0.22, 0.73, fbm(13, (42, 34), 124, n=768)))
    )
    scatter = white[..., None] * np.array([1.23, 2.18, 2.54])
    for px, py, _ in lamps:
        scatter += np.exp(-((u - px) ** 2 + (v - py) ** 2) * 1.97)[..., None] * np.array([0.55, 0.28, 0.104])
    emission([m], scatter)
    loop(water.object(atlas=(-21, -13, 42, 32)), 4, lift=0.027)


def causeway(site, stone, oak_mat, timber, bronze, lanterns, pilings, rng):
    """Wide sweeping switchbacks. Each wet board sits across the road, even at a bend."""
    deck = Batch("Pier boards", oak_mat)
    uv = []
    total = round(site.length / 0.385)
    spacing = site.length / total
    for i in range(total):
        d = i * spacing

        def point(t, side):
            return site.point(d + spacing * t, site.half * side)

        # Continuous longitudinals under the deck keep the sea out of the joints.
        timber.slab(
            [point(0, -1.03), point(1, -1.03), point(1, 1.03), point(0, 1.03)], -0.24, -0.055, "#68432a", 0
        )
        # Keep the centre planks pale and readable. Pitch-sealed
        # longitudinal timbers carry the outer feet of a passing beast.
        a, b = rng.uniform(0.712, 0.748), rng.uniform(0.712, 0.748)
        footprint = [point(0.022, -a), point(0.977, -a), point(0.977, b), point(0.022, b)]
        z = 0.056 + rng.uniform(-0.011, 0.011)
        first = len(deck.points)
        deck.slab(
            footprint, -0.059, z, rng.choice(("#d59d6f", "#efc394", "#bd8558", "#eecfaf", "#e2ad81")), 0.014
        )
        u0, v0 = rng.random(), rng.random()
        for j in range(len(deck.points) - first):
            uv.append((u0 + (0, 0.0, 1, 1)[j % 4], v0 + (0, 0.24, 0.24, 0)[j % 4]))
        if i % 8 == 4:
            for side in (-1, 1):
                shape = [point(t, side * w) for t, w in ((0.06, 0.28), (0.31, 0.28), (0.9, 0), (0.63, 0))]
                bronze.slab(shape, z + 0.002, z + 0.009, "#c58146", 0)
        for side in (-1, 1):
            if i % 2 == 0:
                x, y = point(0.5, 0.64 * side)
                bronze.lathe(x, y, [(0.034, z), (0.028, z + 0.01)], "#907976", 5)
            around = [point(t, side * w) for t, w in ((0, 0.751), (1, 0.751), (1, 1.015), (0, 1.015))]
            colour = ("#775143", "#6c4e3e", "#7b594a")[(i // 3 + side) % 3]
            timber.slab(around, -0.068, 0.047, colour, 0.009)
            if i % 3 == 0:
                strap = [
                    point(t, side * w) for t, w in ((0.0, 0.777), (0.15, 0.777), (0.15, 1.01), (0, 1.01))
                ]
                bronze.slab(strap, 0.041, 0.056, VERDIGRIS, 0.003)
            if i % 4 != 1:
                continue
            x, y = point(0.5, side * 1.07)
            if any((x - px) ** 2 + (y - py) ** 2 < 1.03 for px, py in site.pads):
                continue
            pilings.append((x, y, 0.18))
            timber.lathe(
                x,
                y,
                [(0.17, -1.2, 0.26), (0.16, -0.45, 0.51), (0.119, 0.16), (0.09, 0.215)],
                rng.choice(OAK),
                8,
            )
            bronze.lathe(x, y, [(0.18, -0.72, 0.28), (0.182, -0.48), (0.163, -0.44)], VERDIGRIS, 8)
            timber.lathe(
                x, y, [(0.151, -0.43), (0.17, -0.405), (0.165, -0.29), (0.15, -0.26)], CABLE, 8, caps=False
            )
            for along in (-0.86, 0.86):
                timber.beam((x, y, -0.32), (*point(0.5 + along, 0.98 * side), -0.085), 0.084, OAK[2], sides=4)
            bronze.lathe(x, y, [(0.13, 0.059), (0.13, 0.139)], COPPER, 8)
            # Trade sides at the turns. Leave each tower staircase clear.
            if (i, side) in ((5, -1), (17, 1), (37, -1), (49, 1), (73, -1), (85, 1), (101, -1)):
                lanterns.append((x, y, 0.22))

    for x, y, r in [(x, y, 1.07) for x, y in site.pads] + [(-10.1, 0, 1.51), (10.2, 0, 1.51)]:
        stone.lathe(
            x,
            y,
            [
                (r * 1.01, -1.25, 0.28),
                (r * 0.96, -0.49, 0.76),
                (r * 0.89, -0.41, 0.5),
                (r * 0.9, -0.36),
                (r, -0.28),
                (r, -0.09),
                (r - 0.09, 0.007),
            ],
            rng.choice(ASHLAR),
            12,
        )
        bronze.lathe(x, y, [(r + 0.006, -0.23), (r + 0.006, -0.18)], VERDIGRIS, 12, caps=False)
        for i in range(12):
            a = i * tau / 12
            if i % 2 == 0:
                bronze.beam(
                    radial(x, y, 0.976 * r, a, -0.47),
                    radial(x, y, r * 0.93, a, -0.028),
                    0.097,
                    COPPER,
                    0.119,
                    5,
                )
            if (i + 3) % 4 == 0:
                bronze.inset(x, y, r * 0.02, r * 0.84, r * 0.91, a, a + 0.42, COPPER, 3)

    return deck, uv


def beacon(site, bronze, lamp, x, y, z, scale=1):
    """Glazed lamp with a copper hood. The surrounding light is baked into UV1."""
    s = scale

    def shell(batch, profile, c):
        batch.lathe(x, y, [(r * s, z + h * s) for r, h in profile], c, 8, pi / 8)

    shell(bronze, [(0.14, 0), (0.18, 0.04), (0.17, 0.105)], COPPER)
    shell(lamp, [(0.122, 0.107), (0.144, 0.38)], WHITE)
    shell(bronze, [(0.186, 0.38), (0.186, 0.42), (0.053, 0.522), (0.036, 0.579)], COPPER)
    for k in range(4):
        a = k * pi / 2 + pi / 4
        bronze.beam(
            radial(x, y, 0.124 * s, a, z + 0.1 * s),
            radial(x, y, 0.14 * s, a, z + 0.38 * s),
            0.014 * s,
            COPPER,
            sides=4,
        )
    site.lights.append(((x, y, z + 0.27 * s), (3.78 * s, 2.06 * s, 0.59 * s), 2.56 * s))


def cable(where, a, b, drop, size=0.019, colour=CABLE):
    points = []
    for k in range(8):
        t = k / 7
        x, y, z = [i * (1 - t) + j * t for i, j in zip(a, b)]
        points.append((x, y, z - drop * 4 * t * (1 - t)))
    where.sweep(points, size, colour, sides=4)


def beacon_tower(site, stone, bronze, lamp):
    """Fresnel lantern. Build the lens around the very same axis as the live beam."""
    marker = site.nodes["watch"]
    sweep = marker["motion"][0]
    x, h, z = marker["position"]
    y = -z
    stone.lathe(
        x,
        y,
        [(1.41, -1.3, 0.21), (1.23, -0.14), (1.06, 0.02), (0.97, 0.35, 0.74), (1.09, 0.42), (1.04, 0.52)],
        "#657889",
        12,
    )
    for j in range(3):
        base = 0.52 + j * 0.283
        r = 0.89 - 0.066 * j
        stone.lathe(
            x,
            y,
            [
                (r - 0.025, base, 0.56),
                (r, base + 0.031),
                (r - 0.052, base + 0.266),
                (r - 0.078, base + 0.283),
            ],
            "#ddcca8" if j != 1 else "#977058",
            12,
        )
    bronze.lathe(x, y, [(0.73, 1.33), (0.88, 1.43), (1.01, 1.51), (1, 1.56), (0.81, 1.64)], VERDIGRIS, 16)
    bronze.lathe(
        x,
        y,
        [
            (0.72, h + 0.59),
            (0.91, h + 0.67),
            (0.88, h + 0.72),
            (0.47, h + 0.91),
            (0.16, h + 1.22),
            (0.032, h + 1.72),
        ],
        VERDIGRIS,
        16,
    )
    bronze.lathe(x, y, [(0.9, h + 0.67), (0.934, h + 0.69), (0.92, h + 0.734)], COPPER, 16)
    lamp.lathe(x, y, [(0.18, h - 0.56), (0.285, h), (0.17, h + 0.56)], WHITE, 12)
    for i in range(8):
        a = i * tau / 8 + 0.43

        def point(u, v):
            return radial(x, y, u, a, h + v)

        bronze.beam(point(0.79, -0.58), point(0.74, 0.63), 0.032, COPPER)
        bronze.sweep([point(0.91, 0.7), point(0.48, 0.914), point(0.164, 1.22)], 0.021, COPPER, sides=4)
        bronze.sweep([point(0.76, -1.06), point(0.986, -0.68), point(0.93, -0.24)], 0.03, VERDIGRIS, sides=4)
        lamp.beam(point(0.862, -1.44), point(0.812, -1.045), 0.058, WHITE, sides=5)
        bronze.beam(point(0.869, -1.49), point(0.858, -1.405), 0.089, COPPER)
    bronze.sweep([radial(x, y, 0.94, i * tau / 16, h - 0.24) for i in range(16)], 0.026, COPPER, closed=True)

    beam = next(light for light in site.sources if light.get("parent") == "watch")
    dx, dz, dy = beam["position"]
    # The bulb sits just outside the panes. Stop the glass short of the cage.
    scale = 0.741 / np.linalg.norm([dx, dy, dz])

    def along(t):
        return x + dx * t * scale, y - dy * t * scale, h + dz * t * scale

    cage = Batch("Brass objective", bronze.mat, 1)
    lens = Batch("Stepped lens", lamp.mat)
    for slant in (-1, 1):
        cage.sweep(
            [
                (x + 0.522 * cos(a), y + 0.522 * sin(a), h + slant * 0.414 * sin(a))
                for a in (tau * i / 24 for i in range(24))
            ],
            0.039,
            COPPER,
            closed=True,
        )
    cage.beam(along(0.04), along(0.7), 0.184, VERDIGRIS, 0.341, sides=16)
    cage.beam(along(0.7), along(0.782), 0.356, COPPER, sides=16)
    for j in range(4):
        t = 0.78 + 0.035 * j
        lens.beam(along(t), along(t + 0.034), 0.313 - j * 0.063, WHITE, 0.269 - j * 0.063, sides=16)
    # Keep this piece of the GLB exactly in step with the lamp.
    for batch in (cage, lens):
        loop(pivot(batch.object(), (x, y, h)), sweep["period"], sway=(0, 0, sweep["amount"] * pi / 180))
    site.lights.append(((x, y, h), (6.9, 3.46, 0.93), 3.1))


def slate():
    """Veins of quartz under a broken crust of iron and salt."""
    n = 512
    y, x = np.mgrid[:n, :n] / n
    bed = fbm(85, (5, 7), 12, 27, n=n)
    fault = fbm(86, (5, 9), (12, 22), (27, 49), n=n)
    veins = fbm(13, (9, 38), (17, 68), (61, 121), n=n)
    grain = fbm(622, 54, 161, 293, n=n)
    stone = mix(rgb("#576375"), rgb("#e5e2cf"), smoothstep(0.24, 0.82, bed + 0.31 * (grain - 0.5)))
    seam = np.abs(fault + 0.14 * veins - 0.54)
    calcite = (1.0 - smoothstep(0.008, 0.023, seam)) * smoothstep(0.41, 0.55, grain)
    step = 0.4 * bed + 0.43 * veins + 0.17 * grain
    ledge = np.cos(tau * (y * 19 + x * 2 + 1.71 * step))
    split = (1.0 - smoothstep(0.0, 0.024, np.abs(bed - 0.51))) * smoothstep(0.45, 0.65, veins)
    shelf = 0.44 * grain + 0.45 * veins + 0.16 * bed + 0.096 * ledge
    ridge = 0.011 * shelf + 0.024 * fault - 0.018 * split + 0.031 * bed + 0.007 * calcite
    albedo = mix(stone, rgb("#d2986b"), 0.56 * smoothstep(0.56, 0.70, fault) * smoothstep(0.43, 0.72, grain))
    albedo = mix(albedo, rgb("#faf8d6"), calcite * 0.62)
    albedo *= np.clip(0.62 + 0.71 * shelf - 0.46 * split, 0.24, 1.15)[..., None]
    m = pbr_surface("Sea slate", albedo, ridge, 0.32 + 0.33 * grain + 0.15 * bed, depth=0.41)
    m.use_backface_culling = True
    return m


def skerry(cliffs, grass, rng, x, y, r, h, shade):
    """Wave-cut base with a wet ledge. The upper faces follow one tilted bedding plane."""
    sides = rng.randint(6, 9)
    phase = rng.uniform(-0.35, 0.35)
    roll = rng.uniform(-0.18, 0.18)
    outline = []
    for i in range(sides):
        a = phase + tau * (i + rng.uniform(-0.14, 0.14)) / sides
        size = r * rng.uniform(0.81, 1.11)
        dx, dy = size * cos(a), size * sin(a)
        outline.append((dx + 0.18 * dy, 0.91 * dy, roll * dx + 0.16 * dy + rng.uniform(-0.13, 0.13) * h))
    prev = None
    cap = rng.uniform(0.58, 0.88)
    rock = rng.choice(["#e4d3bd", "#a9a4a1", "#b3a497", "#c3b7b2", "#bbb8b2"])
    for z, size, slope, bias, colour in (
        (-1.34, 1.21, 0.0, 0.0, "#314446"),
        (-0.60, 0.932, 0.03, 0.016, "#2a5056"),
        (-0.48, 1.01, 0.09, 0.024, "#629078"),
        (-0.44 + 0.51 * h, 1, 0.47, 0.1, shade),
        (-0.33 + 0.93 * h, cap + 0.084, 0.92, 0.16, shade),
        (-0.32 + h, cap, 1.0, 0.18, rock),
    ):
        row = []
        for dx, dy, k in outline:
            rad = size * rng.uniform(0.93, 1.055)
            b = (x + dx * rad + r * bias, y + dy * rad, z + k * slope)
            pigment = tint(colour, rng.uniform(0.72, 1.16))
            if slope > 0.8 and rng.random() < 0.25:
                pigment = tint("#b9af67", rng.uniform(0.73, 1.02))
            row.append(cliffs.vertex(b, pigment))
        if prev:
            cliffs.join(prev, row)
        prev = row
    cliffs.faces.append(prev)
    if r > 0.45 and rng.random() < 0.72:
        # Plants take root in the upper fracture, above the spray line.
        sx, sy, sz = cliffs.points[rng.choice(prev)]
        tuft = rng.uniform(0.65, 1.65)
        for i in range(13):
            a = tau * i / 13 + rng.uniform(-0.14, 0.14)
            reach = rng.uniform(0.062, 0.23) * tuft
            root = radial(sx, sy, reach * 0.27, a, sz - 0.074)
            t = rng.uniform(0.17, 0.37) * tuft
            base = grass.vertex(root, "#404629")
            for side in (-1, 1):
                grass.vertex(
                    radial(
                        sx + reach * 0.52 * cos(a),
                        sy + reach * 0.52 * sin(a),
                        0.023 * tuft,
                        a + side * pi / 2,
                        sz + 0.49 * t,
                    ),
                    rng.choice(["#9ca342", "#90a959", "#b5b761"]),
                )
            grass.vertex(
                radial(sx + 0.07, sy, reach * 1.3, a, sz + t - reach * 0.49),
                rng.choice(["#c4bc5c", "#dcd992", "#edb876"]),
            )
            grass.faces.append((base, base + 1, base + 3, base + 2))


def breakwater(site, stone, bronze, timber, lamp, rng):
    """A sea wall of dressed masonry over an older series of flooded arches."""
    cliffs = Batch("Shale cliffs", slate(), 0.34)
    stone_rng = Random(597)
    grass = Batch("Sea grass", mat_simple_gloss("Salt and heather", "#ffffff", 0.73))
    for i in range(44):
        x, y = rng.uniform(-19, 19), rng.uniform(11, 17)
        h = rng.uniform(1.9, 7.45)
        boulder(cliffs, rng, x, y, -1.23, rng.uniform(1, 2.65), h, "#6e8392")
    for x, y, r in [
        (-13, 1, 2.1),
        (-11, 6.2, 3.5),
        (-6.46, 6.9, 2.25),
        (8.42, 8, 2.05),
        (12.46, 6, 3.55),
        (13, -1.2, 1.82),
        (-12.55, -6.26, 2.04),
        (11, -5.7, 3.03),
        (-0.4, -9.6, 2.72),
    ]:
        for i in range(16):
            a = tau * i / 16 + rng.uniform(-0.1, 0.1)
            radius = r * rng.uniform(0.12, 0.9)
            px, py = x + cos(a) * radius, y + sin(a) * radius
            height = (r - radius) * rng.uniform(0.59, 1.1)
            rock = r * rng.uniform(0.17, 0.51)
            if float(site.clear(px, py)) < rock + 0.25:
                continue
            shade = rng.choice(ASHLAR)
            for qx, qy, angle in QUAYS:
                a = abs((px - qx) * cos(angle) + (py - qy) * sin(angle)) - 2.36
                b = abs((py - qy) * cos(angle) - (px - qx) * sin(angle)) - 1.46
                rock = min(rock, 0.68 * np.hypot(max(a, 0), max(b, 0)))
            if rock < 0.19:
                continue
            height = min(height, 2.16 * rock)
            skerry(cliffs, grass, stone_rng, px, py, rock, 0.25 + height, shade)
            site.obstacles.append((px, py, rock * 0.86, rock * 0.86, 0.32 + height))
    weather(cliffs)
    cliffs.object(polish=0.48)
    grass.object()
    y = 9.46
    for i in range(-4, 5):
        x = 0.42 + i * 3.3
        stone.block(x - 1.65, y, -1, 0.82, 1.45, 2.62, rng.choice(ASHLAR), 0.06)
        stone.block(x - 1.65, y, 0.04, 1.04, 1.71, 0.22, "#d6c7ab")
        for j in range(11):
            a, b = j * pi / 11, (j + 1) * pi / 11
            stone.wedge(
                x, y, 0.21, 1.24, 1.64 if j != 5 else 1.79, a + 0.005, b - 0.005, 1.27, rng.choice(ASHLAR)
            )
        stone.block(x, y, 1.62, 3.29, 1.49, 0.42, ASHLAR[2])
        for k in range(4):
            stone.block(x + (k - 1.5) * 0.825, y, 2.04, 0.8, 1.6, 0.25, rng.choice(ASHLAR))
        if i % 2 == 0:
            stone.block(x - 1.65, y, 2.29, 0.72, 1.34, 0.54, ASHLAR[2])
            beacon(site, bronze, lamp, x - 1.65, y - 0.34, 2.83, 1.52)
        if -2 <= i <= 2:
            # Tie the rising grilles into the short piers on the front.
            px = x - 1.65
            stone.block(px, y - 0.72, -0.51, 0.71, 0.62, 1.32, ASHLAR[4], 0.037)
            stone.block(px, y - 0.75, 0.77, 0.78, 0.74, 0.18, ASHLAR[1], 0.03)
            bronze.block(px, y - 0.75, 0.8, 0.79, 0.75, 0.06, VERDIGRIS, 0.017)
            if i % 2 == 0:
                beacon(site, bronze, lamp, px, y - 0.87, 0.955, 1.22)
            for j in range(7):
                bottom = 0.39 if i == 0 else -0.83
                u = (j - 3) * 0.318
                h = (1.74**2 - u * u) ** 0.5
                bronze.block(x + u, y - 0.41, bottom, 0.064, 0.075, h - bottom, MIDNIGHT, 0.0)
                if i == 0:
                    bronze.beam(
                        (x + u, y - 0.41, bottom),
                        (x + u, y - 0.41, bottom - 0.17),
                        0.067,
                        VERDIGRIS,
                        0.008,
                        sides=4,
                    )
            for h in (0.522, 0.94):
                bronze.block(x, y - 0.43, h, 2.51, 0.12, 0.082, "#827056", 0.013)
                for j in (-1, 0, 1):
                    bronze.beam(
                        (x + j * 0.954, y - 0.46, h + 0.04),
                        (x + j * 0.954, y - 0.537, h + 0.04),
                        0.052,
                        COPPER,
                    )
            if i % 2:
                cable(bronze, (x - 1.48, y - 0.84, 0.51), (x + 1.48, y - 0.84, 0.51), 0.56, 0.037, VERDIGRIS)
    beacon_tower(site, stone, bronze, lamp)
    for x, y, angle in QUAYS:
        # Weathered wharves, with smaller lanterns on the end posts.
        def at(u, v, z):
            return (x + cos(angle) * u - sin(angle) * v, y + sin(angle) * u + cos(angle) * v, z)

        for j in range(12):
            timber.block(
                *at((j - 5.5) * 0.39, 0, -0.04),
                0.376,
                2.51 + rng.uniform(0, 0.16),
                0.17,
                rng.choice(OAK),
                0.027,
                angle,
            )
        for side in (-1, 1):
            last = None
            for j in (-1, 0, 1):
                p, q, _ = at(j * 2.11, side * 1.28, 0)
                timber.lathe(p, q, [(0.17, -1, 0.38), (0.153, 0.64), (0.136, 0.71)], rng.choice(OAK), 8)
                bronze.lathe(p, q, [(0.165, 0.43), (0.165, 0.509)], COPPER, 8)
                if last:
                    cable(timber, last, (p, q, 0.46), 0.27, 0.037)
                last = (p, q, 0.46)
                if j == -1 and side == -1:
                    beacon(site, bronze, lamp, p, q, 0.71, 1.2)
        for u, v in ((-0.93, 0.67), (-0.33, 0.41), (-1.38, -0.1)):
            px, py, _ = at(u, v, 0.13)
            if any((px - a) ** 2 + (py - b) ** 2 < (r + 0.38) ** 2 for a, b, r, _, _ in site.obstacles):
                continue
            timber.lathe(px, py, [(0.218, 0.851), (0.224, 0.867)], "#ad7950", 10)
            bronze.lathe(px, py, [(0.264, 0.806), (0.267, 0.887)], "#928880", 10, caps=False)
            timber.lathe(px + 0.08, py - 0.05, [(0.042, 0.865), (0.037, 0.89)], OAK[3], 6)
            timber.lathe(px, py, [(0.246, 0.13), (0.29, 0.37), (0.297, 0.52), (0.253, 0.85)], "#985934", 10)
            for h in (0.26, 0.71):
                bronze.lathe(px, py, [(0.29, h), (0.294, h + 0.067)], "#827f75", 10)


def sailcloth():
    """Striped linen. A gilt border and a compass rose mark the harbour fleet."""
    n = 256
    v, u = (np.mgrid[:n, :n] + 0.5) / n
    weave = fbm(74, (73, 13), (96, 83), (145, 152), n=n)
    stain = fbm(116, (5, 3), 8, 24, n=n)
    seam = np.minimum((u * 5) % 1, (-u * 5) % 1)
    edge = np.minimum(np.minimum(u, 1 - u), np.minimum(v, 1 - v) * 2)
    canvas = mix(rgb("#c59462"), rgb("#ffedca"), np.clip(stain + 0.33 * weave, 0, 1))
    x, y = u - 0.5, 2.12 * (v - 0.54)
    radius = np.hypot(x, y)
    star = np.maximum(abs(x), 0.78 * abs(y)) + 3 * np.minimum(abs(x), 0.78 * abs(y))
    compass = (star < 0.36) | (np.abs(radius - 0.238) < 0.018)
    trim = (edge < 0.082) | (np.abs(edge - 0.131) < 0.013) | compass
    canvas[trim] = rgb("#762332")
    canvas[(radius < 0.066) | (abs(edge - 0.058) < 0.009)] = rgb("#f6bd53")
    canvas *= (0.67 + 0.36 * weave + 0.14 * stain - 0.16 * (seam < 0.025))[..., None]
    m = pbr_surface("Linen", canvas, 0.002 * weave + (seam < 0.045) * 0.002, 0.8)
    m["blood_translucency"] = 0.34
    return m


def cutter(oak_mat, x, y, angle, scale, paint, canvas=None):
    """Fair a hull through stations along its keel. One pivot carries the rig and the cargo."""
    hull = Batch("Cutter" if canvas else "Tender", oak_mat, 0.46)

    def p(u, v, z):
        return (
            x + scale * (cos(angle) * u - sin(angle) * v),
            y + scale * (sin(angle) * u + cos(angle) * v),
            -0.63 + scale * z,
        )

    def sheer(u):
        return 0.16 + 0.31 * u**2 + 0.096 * u**3

    def broad(u):
        return 0.82 * (1 - abs(u) ** 2.65) * (1 - 0.14 * u)

    stations = list(np.linspace(-0.94, 0.998, 15))
    outline = [(u, -1) for u in stations] + [(u, 1) for u in stations[::-1]]
    lo = None
    for h, w, col in (
        (-0.5, 0.62, "#462c23"),
        (0.06, 0.88, "#482e27"),
        (0.108, 0.92, COPPER),
        (0.19, 0.97, paint),
        (0.28, 1, paint),
        (0.32, 1.01, COPPER),
        (0.349, 1.017, COPPER),
        (0.399, 1.035, "#5a352a"),
        (0.399, 0.90, OAK[2]),
        (0.195, 0.87, "#3d2720"),
    ):
        row = hull.ring([p(u * 2.68, d * broad(u) * w, sheer(u) + h) for u, d in outline], col)
        if lo:
            hull.join(lo, row)
        lo = row
    hull.faces.append(row)
    for u in [-0.76, -0.54, -0.33, -0.095, 0.108, 0.316, 0.52, 0.72]:
        hull.beam(
            p(u * 2.67, -broad(u) * 0.99, sheer(u) + 0.27),
            p(u * 2.67, broad(u) * 0.99, sheer(u) + 0.27),
            scale * 0.092,
            "#c28a56",
            sides=4,
        )
    for d in (-1, 1):
        hull.curved(
            [
                p(1.60, 0.65 * d, 0.71),
                p(2.44, 0.23 * d, 0.92),
                p(2.76, 0.04 * d, 1.36),
                p(2.65, 0.04 * d, 1.67),
                p(2.43, 0.04 * d, 1.53),
            ],
            [scale * h for h in (0.064, 0.083, 0.088, 0.067, 0.021)],
            COPPER,
            sides=5,
        )
    if canvas:
        top = p(-0.51, 0, 4.24)
        hull.beam(p(-0.51, 0, 0.17), top, 0.097 * scale, OAK[2], 0.052 * scale)
        hull.beam(p(2.11, 0, 0.56), p(3.25, 0, 1.36), 0.063 * scale, OAK[0], 0.027 * scale)
        cable(hull, top, p(3.22, 0, 1.35), 0.17 * scale)
        cable(hull, top, p(-2.61, 0, 0.96), 0.13 * scale)
        for d in (-1, 1):
            for u in (-0.91, -0.24):
                cable(hull, p(-0.51, 0, 3.72), p(u, d * 0.81, 0.59), 0.024 * scale, 0.012 * scale, CABLE)
        sail = Batch("Sail", canvas, smooth=True)
        uv = []
        for j in range(9):
            t = j / 8
            for k in range(13):
                u = k / 12
                px = -1.72 + 1.33 * u + t * (0.43 - 0.42 * u)
                belly = sin(u * pi) * sin(t * pi)
                py = -0.052 - belly * (0.43 + 0.06 * cos(u * tau * 4 + t))
                pz = 1.08 + 2.71 * t + 0.093 * cos(u * pi * 2) - 0.41 * (1 - u) * t
                q = sail.vertex(p(px, py, pz), tint(WHITE, 0.79 + 0.21 * u))
                uv.append((u, t))
                if j * k:
                    sail.faces.append((q - 14, q - 13, q, q - 1))
        loop(pivot(sail.object(uvs=uv), (x, y, -0.63)), 4, sway=(0.031, -0.026, 0.012), lift=0.082)
        hull.beam(p(-1.4, -0.05, 3.4), p(-0.31, -0.05, 3.83), 0.039 * scale, CABLE)
        hull.beam(p(-1.78, -0.06, 1.18), p(-0.28, -0.06, 1.18), 0.042 * scale, OAK[3])
        # Tarred coil by the bowsprit and two lashed cargo chests.
        hull.block(*p(1.46, -0.02, 0.48), 0.83 * scale, 0.87 * scale, 0.121 * scale, OAK[1], 0.028, angle)
        for i in range(4):
            line = [
                p(1.46 + (0.082 + 0.059 * i) * cos(a), -0.044 + (0.082 + 0.059 * i) * sin(a), 0.63)
                for a in (k * tau / 14 for k in range(14))
            ]
            hull.sweep(line, 0.031 * scale, CABLE, closed=True, sides=4)
        for ux, uy, h in ((0.41, 0.277, 0.51), (0.44, -0.234, 0.39)):
            hull.block(*p(ux, uy, 0.488), 0.71 * scale, 0.48 * scale, h * scale, "#bf7651", 0.043, angle)
            for offset in (-0.216, 0.216):
                hull.block(
                    *p(ux + offset, uy, 0.475),
                    0.075 * scale,
                    0.499 * scale,
                    (h + 0.025) * scale,
                    "#583c2c",
                    0.014,
                    angle,
                )
    weather(hull)
    loop(pivot(hull.object(), (x, y, -0.63)), 4, sway=(0.031, -0.026, 0.012), lift=0.082)


def harbor(path):
    clear_scene()
    site = Site("harbor-road0", "harbor-")
    rng = Random(713)
    oak_mat = oak()
    timber = Batch("Pitch pine", oak_mat.copy(), 0.53)
    timber.mat.name = "Quayside oak"
    stone = Batch("Breakwater", grain("Limestone", 43), 0.55)
    bronze = Batch("Cladding", mat_bronze(), 0.73)
    lamp = Batch("Harbor lights", mat_simple_gloss("Lamp glass", "#f9b76a", 0.24, 0.13, "#ff9444", 4.24))
    lamps, pilings = [], []
    breakwater(site, stone, bronze, timber, lamp, rng)
    canvas = sailcloth()
    cutter(oak_mat, -6.82, -7.88, -0.042, 1.16, "#97363c", canvas)
    cutter(oak_mat, 6.25, -7.32, 2.96, 1.1, "#247f84", canvas)
    cutter(oak_mat, -6.65, 2.63, 1.23, 0.51, "#447595")
    cutter(oak_mat, 3.1, 7.02, -0.08, 0.65, "#4b7875")
    cutter(oak_mat, 9.08, 3.34, -1.28, 0.51, "#905b48")
    deck, boards = causeway(site, stone, timber.mat, timber, bronze, lamps, pilings, rng)
    tide(site, lamps, pilings)
    for x, y, z in lamps:
        beacon(site, bronze, lamp, x, y, z)
    live = [light for light in site.sources if light.get("parent") == "harbor"]
    for light in live:
        x, y, z = light["position"]
        if not any(np.linalg.norm([x - px, z + py, y - pz - 0.27]) < 0.001 for px, py, pz in lamps):
            raise ValueError(f'Move {light["id"]} to the centre of a lantern on the causeway')
    bake(
        {stone: None, deck: boards, timber: None},
        site.lights,
        sky="#6195d0",
        ground="#486277",
        ambient=0.54,
        live=live,
    )
    bronze.object()
    lamp.object()
    export_glb(path, charts=(stone.mat, timber.mat))
