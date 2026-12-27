"""The Black Sun. A revolving well framed by a pair of bronze reliquaries."""

from math import cos, sin, pi, tau

import numpy as np

from craft import Batch, radial, weather
from courts import grain
from materials import (
    clear_scene,
    export_glb,
    fbm,
    loop,
    mat_simple_gloss,
    make_image,
    mix,
    pivot,
    rgb,
    smoothstep,
)
from relics import alloy, jewel

COAL = "#242337"
BONE = "#ecdbb2"
SLAG = "#3d3c54"
GOLD = "#f1a24e"
WARM = "#ffcf8e"
OLD = "#aa6744"
HEMATITE = "#706177"
CLOCK = 1.48
TILT = 0.45


def point(x, z, d=0.0):
    # X and Z in the face of the dial. Positive depth goes into the well.
    return (x, 0.204 + sin(TILT) * z + cos(TILT) * d, CLOCK + cos(TILT) * z - sin(TILT) * d)


def rim(a, r=1.0, d=0.0):
    return point(r * cos(a), 1.087 * r * sin(a), d)


def corona():
    """Turbulent shear stretches incandescent gas into filamentary arcs."""
    n = 512
    r, a = (np.mgrid[:n, :n] + 0.5) / n
    smoke = fbm(316, (9, 5), (18, 17), (72, 31), (106, 92), n=n)
    plume = fbm(223, (5, 3), (12, 12), (24, 47), (112, 94), n=n)
    grain = fbm(86, (36, 93), (61, 132), (108, 242), n=n)
    wisp = fbm(455, (11, 44), (28, 100), (76, 192), n=n)
    radius = r + 0.039 * (smoke - 0.5) + 0.017 * (wisp - 0.5)
    warp = a + 0.056 * plume + 0.015 * smoke
    twisted = warp * 4 + r * 1.7 + 0.08 * np.sin(6 * tau * warp)
    band = 0.5 + 0.5 * np.cos(tau * twisted)
    jets = smoothstep(0.32, 0.83, 0.42 * band + 0.54 * smoke + 0.19 * wisp)
    core = 0.77 + 0.014 * np.cos(tau * 3 * a)
    d = radius - core
    dust = np.exp(-np.square(d * 6.4)) * (0.27 + 2.7 * jets) * wisp**1.8
    filaments = (0.78 * wisp + 0.22 * grain) ** 1.1 * smoothstep(0.13, 0.54, r) * smoothstep(1.0, 0.8, r)
    void = smoothstep(0.36, 0.4, radius)
    filaments *= np.maximum(0.09, 0.14 + jets) * void
    edge = np.exp(-np.abs(d) * 141.0)
    arc = np.exp(-np.square((r - 0.381 - 0.022 * plume) * 114)) * smoothstep(0.23, 0.75, smoke)
    blue = rgb("#130e95")
    purple = mix(blue, rgb("#6610a8"), smoothstep(0.39, 0.63, plume))
    flame = mix(purple, rgb("#fd4ca6"), smoothstep(0.46, 0.73, smoke))
    dye = (0.38 * filaments + 0.06 * void)[..., None] * purple
    dye += (dust + 0.37 * arc)[..., None] * flame
    dye += (0.6 * edge + 0.14 * arc)[..., None] * rgb("#ffe0ff")
    dust_stars = (grain > 0.83) & (plume > 0.54) & (r > 0.11) & (r < 0.84)
    dye[dust_stars] = rgb("#acddff")
    m = mat_simple_gloss("Umbra", "#03010b", 0.66, 1.0)
    tree = m.node_tree
    tex = tree.nodes.new("ShaderNodeTexImage")
    tex.image = make_image("Solar wind", dye, lossless=True)
    tree.links.new(tex.outputs["Color"], tree.nodes["Principled BSDF"].inputs["Emission Color"])
    tree.nodes["Principled BSDF"].inputs["Emission Strength"].default_value = 5.3
    m["blood_scroll"] = [-0.115, 0.0]
    return m


def throat():
    gas = Batch("The throat", corona(), smooth=True)
    uv = []
    sides = 52
    rings = 13
    for i in range(rings):
        r = 1 - i / rings
        depth = -0.035 + 0.57 * (1 - r) ** 2
        for k in range(sides + 1):
            a = tau * k / sides
            pos = rim(a, 0.965 * r, depth)
            q = gas.vertex(pos, "#ffffff")
            uv.append((k / sides + 0.65 * (1 - r) ** 1.25, 0.014 + 0.97 * r))
            if i and k:
                gas.faces.append((q - sides - 2, q - sides - 1, q, q - 1))
    for i in range(sides):
        k = (rings - 1) * (sides + 1) + i
        centre = gas.vertex(point(0, 0, 0.535), "#ffffff")
        uv.append(((i + 0.5) / sides + 0.65, 0.014))
        gas.faces.append((k, k + 1, centre))
    gas.object(uvs=uv)


def portal(path):
    clear_scene()
    basalt = Batch("Dusk basalt", grain("Basalt", 615), 0.64)
    bronze = Batch("Sepulchre", alloy(), 1.19)
    ember = Batch("Crown fire", jewel("Wraithlight", "#48097a", "#ff7ca1", 3.4), 0.62)
    throat()
    # A stepped quay. A band of copper bridges the old fractures.
    basalt.lathe(
        0,
        0,
        [(1.28, -0.11), (1.312, 0.067), (1.245, 0.103), (1.226, 0.147), (1.17, 0.181)],
        SLAG,
        24,
        pi / 24,
    )
    bronze.lathe(0, 0, [(1.304, 0.002), (1.318, 0.077), (1.304, 0.09)], OLD, 24, pi / 24, caps=False)
    bronze.inset(0, 0, 0.182, 0.973, 1.053, 0, tau, GOLD, 48)
    ember.inset(0, 0, 0.184, 0.781, 0.804, 0, tau, BONE, 40)
    for k in range(22):
        a = k * tau / 22
        bronze.inset(0, 0, 0.186, 0.89, 1.133, a - 0.025, a + 0.025, BONE, 1)
    for side in (-1, 1):
        for a in (0.095, 0.32):
            p = radial(0, 0, 0.64, -pi / 2 + side * a, 0.19)
            bronze.beam(p, radial(0, 0, 1.14, -pi / 2 + side * a, 0.192), 0.018, GOLD, 0.047, 4)

    def course(batch, profile, colour, start=0.0, end=tau, steps=48):
        # Section through an arched moulding. Work from back to front at
        # the outer lip, then return on the inside, including the reveals.
        rings = []
        for r, d in profile:
            row = batch.ring([rim(start + i * (end - start) / steps, r, d) for i in range(steps + 1)], colour)
            if rings:
                for a, b, c, e in zip(rings[-1], rings[-1][1:], row[1:], row):
                    batch.faces.append((a, b, c, e))
            rings.append(row)
        if start != 0 or end != tau:
            batch.faces.extend((list(reversed([r[0] for r in rings])), [r[-1] for r in rings]))

    course(
        basalt,
        [
            (1.219, 0.218),
            (1.235, 0.14),
            (1.23, 0.027),
            (1.19, -0.064),
            (0.96, -0.061),
            (0.934, -0.016),
            (0.94, 0.21),
        ],
        COAL,
    )
    course(
        bronze,
        [(1.027, 0.08), (1.043, -0.066), (1.014, -0.138), (0.986, -0.14), (0.963, -0.09), (0.949, 0.041)],
        OLD,
    )
    course(
        bronze,
        [(1.238, 0.021), (1.258, -0.01), (1.219, -0.103), (1.202, -0.128), (1.182, -0.13), (1.178, -0.079)],
        GOLD,
    )
    course(ember, [(0.965, -0.05), (0.948, -0.092), (0.943, -0.092), (0.931, -0.033)], BONE)
    course(bronze, [(0.996, -0.112), (0.997, -0.149), (0.976, -0.157), (0.961, -0.12)], WARM)
    for k in range(32):
        a = tau * k / 32
        da = pi / 32
        course(
            basalt,
            [(1.18, -0.071), (1.156, -0.106), (1.064, -0.103), (1.048, -0.073)],
            HEMATITE,
            a - 0.9 * da,
            a + 0.9 * da,
            1,
        )
        bronze.beam(rim(a, 1.027, -0.125), rim(a, 1.205, -0.118), 0.019, WARM, 0.031, 4)
        s = a + da
        if k % 2:
            ember.blade(
                rim(s, 1.06, -0.103),
                rim(s - 0.035, 1.13, -0.104),
                rim(s, 1.182, -0.103),
                rim(s + 0.035, 1.13, -0.104),
                rim(s, 1.126, -0.143),
                BONE,
                (0, 0.055, 0),
            )
        else:
            bronze.beam(rim(s, 1.091, -0.121), rim(s, 1.146, -0.138), 0.022, BONE, 0.013, 5)
    for side in (-1, 1):
        x = 1.096 * side
        basalt.lathe(
            x,
            0,
            [(0.38, 0.09), (0.382, 0.22), (0.334, 0.368), (0.242, 0.964), (0.281, 1.06)],
            SLAG,
            8,
            pi / 8,
        )
        bronze.lathe(
            x, 0, [(0.381, 0.153), (0.399, 0.253), (0.353, 0.336), (0.339, 0.353)], OLD, 8, pi / 8, caps=False
        )
        bronze.lathe(x, 0, [(0.285, 0.856), (0.327, 0.93), (0.334, 1.02), (0.251, 1.175)], GOLD, 8, pi / 8)
        # The gate wardens curve in toward the eclipse. Two ridges of
        # beaten copper run from the stone foot to each pinion tip.
        for dr in (-1, 1):
            bronze.curved(
                [
                    (x + dr * 0.217, -0.208, 0.309),
                    (x + dr * 0.092, -0.263, 0.578),
                    (x + dr * 0.149, -0.211, 0.86),
                    (x + dr * 0.226, -0.218, 0.98),
                ],
                [0.046, 0.021, 0.034, 0.073],
                OLD,
                5,
                2,
            )

        def feather(body, section, colour, trim):
            edge = []
            for u, z, h, r in section:
                pts = [
                    point(side * u + p * r, z, h + q * r)
                    for p, q in [
                        (0, -0.82),
                        (0.91, -0.41),
                        (1, 0.1),
                        (0.52, 0.42),
                        (-0.41, 0.42),
                        (-1, 0.14),
                        (-0.81, -0.34),
                    ]
                ]
                edge.append(pts[0])
                row = body.ring(pts, colour)
                if len(edge) > 1:
                    body.join(prior, row)
                else:
                    body.faces.append(row[::-1])
                prior = row
            body.faces.append(prior)
            bronze.sweep(edge, [min(0.035, s[3] * 0.32) for s in section], trim, 5)

        feather(
            basalt,
            [
                (1.14, -0.68, -0.207, 0.154),
                (1.207, -0.351, -0.28, 0.139),
                (1.387, 0.012, -0.26, 0.245),
                (1.46, 0.42, -0.23, 0.183),
                (1.446, 0.844, -0.155, 0.158),
                (1.348, 1.211, -0.052, 0.107),
                (1.124, 1.69, 0.06, 0.004),
            ],
            SLAG,
            GOLD,
        )
        feather(
            bronze,
            [
                (1.265, -0.492, -0.16, 0.162),
                (1.39, -0.091, -0.27, 0.084),
                (1.64, 0.34, -0.088, 0.115),
                (1.67, 0.741, -0.049, 0.068),
                (1.61, 1.193, 0.041, 0.002),
            ],
            OLD,
            BONE,
        )
        feather(
            bronze,
            [(1.321, 0.241, -0.285, 0.058), (1.296, 0.657, -0.259, 0.071), (1.166, 1.064, -0.171, 0.009)],
            HEMATITE,
            WARM,
        )
        # The amber binding crosses the dark, chipped outer talon.
        for z, width in ((-0.323, 0.049), (-0.22, 0.018)):
            bronze.sweep(
                [
                    point(u * side, z + h, d)
                    for u, h, d in [
                        (0.993, 0.124, -0.127),
                        (1.087, 0.0, -0.321),
                        (1.231, -0.08, -0.453),
                        (1.412, 0, -0.351),
                        (1.536, 0.181, -0.225),
                    ]
                ],
                width,
                WARM,
                6,
            )

        def fin(x, z, dx, dz, w, d, shade, batch=bronze):
            def at(t, j, h):
                return point(side * (x + t * dx + w * j), z + t * dz, d + h * w)

            batch.blade(
                at(0, 0, 0),
                at(0.4, -1, -0.31),
                at(1, 0, -0.45),
                at(0.41, 1, -0.31),
                at(0.38, 0, -1.12),
                shade,
                (0, 0.84 * w, -0.44 * w),
            )

        fin(1.26, -0.521, 0.125, 0.779, 0.117, -0.438, OLD)
        fin(1.271, -0.387, 0.096, 0.492, 0.066, -0.52, BONE, ember)
        fin(0.069, 1.088, 0.667, 0.706, 0.153, -0.092, COAL)
        fin(0.069, 1.088, 0.496, 0.496, 0.073, -0.22, GOLD)
        fin(0.248, 1.062, 0.66, 0.452, 0.132, -0.086, SLAG)
        fin(0.382, 1.002, 0.602, 0.294, 0.094, -0.041, OLD)
        bronze.curved(
            [
                point(side * x, z, -0.191)
                for x, z in [(0.058, 0.934), (0.284, 1.188), (0.634, 1.142), (0.956, 0.971), (1.24, 1.2)]
            ],
            [0.014, 0.061, 0.034, 0.023, 0.037],
            WARM,
            5,
            4,
        )
        bronze.curved(
            [
                point(side * x, z, -0.127)
                for x, z in [(0.114, 1.374), (0.53, 1.173), (0.919, 1.083), (1.295, 1.191)]
            ],
            [0.071, 0.024, 0.016, 0.064],
            GOLD,
            5,
            4,
        )
        for a in (0.879, 0.764, 0.665):
            fin(a, 1.149, 0.0, -0.173, 0.033, -0.193, BONE)

    def eye(z, w, h, d, mat):
        mat.blade(
            point(0, z - h, d),
            point(-w, z, d - 0.03),
            point(0, z + h, d + 0.081),
            point(w, z, d - 0.03),
            point(0, z - 0.021, d - w * 0.86),
            WARM if mat == bronze else BONE,
            (0, 0.249, -0.124),
        )

    eye(1.315, 0.225, 0.588, -0.163, bronze)
    eye(1.251, 0.139, 0.356, -0.308, basalt)
    eye(1.245, 0.081, 0.22, -0.409, ember)
    weather(basalt, bronze)
    basalt.object(polish=0.35)
    bronze.object(polish=0.53)
    loop(pivot(ember.object(), point(0, 0)), 4, grow=0.003)
    export_glb(path)
