"""The heliostat which holds the last shard of the Crown."""

from math import cos, exp, sin, tau
import bpy
import numpy as np
from mathutils import Quaternion, Vector

from craft import Batch, radial, tint, weather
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
from relics import alloy, jewel, crystal

GOLD = "#ffae52"
GILT = "#ffda8a"
BRONZE = "#ba6e36"
MIDNIGHT = "#2b3345"
BONE = "#dfcb9f"
INK = "#254059"


def enamel(n=384):
    """Build a celestial scale, down to the bevels of the star-shaped inlays."""
    y, x = (np.mgrid[:n, :n] + 0.5) * 2 / n - 1
    angle, r = np.arctan2(y, x), np.hypot(x, y)
    patina = fbm(731, 8, 21, 67, n=n)
    grain = fbm(1729, 64, 122, 236, n=n)
    base = mix(rgb("#131727"), rgb("#36758d"), patina)
    metal = mix(rgb("#bb6936"), rgb("#ffdfa2"), patina * 0.69 + grain * 0.31)
    sector = np.abs((angle * 8 / tau + 0.5) % 1 - 0.5)
    # The sixteen lances sit on a ring of hammered copper. The minor
    # rays are shorter so the points of the compass stay recognisable.
    diamond = sector * 5.25 + np.where(r < 0.6, (0.6 - r) * 5.7, (r - 0.6) * 3.65)
    star = 1 - smoothstep(0.956, 1.015, diamond)
    edge = 1 - smoothstep(0.07, 0.145, np.abs(diamond - 0.81))
    tipped = star * (0.52 + 0.48 * smoothstep(-0.085, 0.085, np.sin(angle * 8)))
    line = np.maximum.reduce(
        [
            1 - smoothstep(w, w + 0.007, np.abs(r - k))
            for k, w in (
                (0.308, 0.009),
                (0.41, 0.004),
                (0.55, 0.01),
                (0.67, 0.005),
                (0.773, 0.003),
                (0.827, 0.008),
                (0.969, 0.008),
            )
        ]
    )
    # Raised minute divisions alternating with longer, coarser marks.
    ticks = np.cos(angle * 72)
    long = smoothstep(0.78, 0.99, np.cos(angle * 24))
    scale = (
        smoothstep(0.78 - 0.58 * long, 0.945 - 0.61 * long, ticks)
        * smoothstep(0.837, 0.858, r)
        * (1 - smoothstep(0.899 + 0.04 * long, 0.906 + 0.04 * long, r))
    )
    filigree = 1 - smoothstep(0.003, 0.013, abs(r - 0.704 - 0.061 * np.cos(16 * angle)))
    markers = (
        smoothstep(0.93, 0.99, np.cos(angle * 24))
        * smoothstep(0.924, 0.95, r)
        * (1 - smoothstep(0.955, 0.972, r))
    )
    gold = np.maximum.reduce([line, filigree * 0.68, scale, star, markers])
    gold = np.clip(gold - edge * 0.69, 0, 1)
    age = smoothstep(0.56, 0.8, patina * 0.68 + grain * 0.32)
    gold *= 1 - 0.38 * age
    color = mix(base, metal, gold)
    color *= (1 - 0.38 * (star - tipped) + 0.25 * (grain - 0.5))[..., None]
    raised = 0.0037 * gold + 0.0047 * tipped + 0.0019 * grain + 0.0027 * patina
    return pbr_surface("Meridian", color, raised, 0.24 + 0.22 * grain + 0.15 * age, 0.3 + 0.51 * gold, 1.14)


def sanctum(path):
    clear_scene()
    altar = Batch("Dawnstone", grain("Warm calcite", 353, 192), 1.4)
    trim = Batch("Metalwork", alloy(), 1.52)
    light = Batch("Cold fire", mat_simple_gloss("Aether", "#3a83a8", 0.17, 0.25, "#47d7fd", 1.86))
    # Two concentric orders of stepped masonry, with a shadow gap
    # between the pilasters and a calibrated plate at the top.
    altar.lathe(
        0,
        0,
        [
            (1.25, -0.098),
            (1.248, 0.037),
            (1.175, 0.132),
            (1.084, 0.153),
            (0.986, 0.176),
            (0.977, 0.254),
            (1.047, 0.294),
            (0.956, 0.444),
            (0.894, 0.462),
        ],
        MIDNIGHT,
        32,
    )
    trim.lathe(
        0,
        0,
        [(1.133, 0.121), (1.158, 0.14), (1.125, 0.161), (1.012, 0.171), (1.012, 0.19)],
        BRONZE,
        48,
        caps=False,
    )
    trim.lathe(0, 0, [(1.009, 0.288), (1.086, 0.302), (1.062, 0.33), (1.035, 0.332)], GOLD, 48, caps=False)
    trim.lathe(0, 0, [(1.016, 0.36), (1.013, 0.41), (0.965, 0.464), (0.916, 0.471)], BRONZE, 48, caps=False)
    trim.inset(0, 0, 0.473, 0.868, 0.94, 0, tau, GILT, 64)
    for j in range(16):
        a = tau * j / 16
        col = tint(BONE, 0.75 + 0.18 * cos(a * 5))
        # Retaining blocks follow the curvature of the covered walk.
        outline = [
            radial(0, 0, r, a + da, 0)[:2]
            for r, da in [(1.039, -0.196), (1.254, -0.182), (1.28, 0), (1.254, 0.182), (1.039, 0.196)]
        ]
        altar.slab(outline, -0.035, 0.136, col, 0.041)
        trim.inset(0, 0, 0.14, 1.183, 1.21, a - 0.157, a + 0.157, BRONZE, 4)
        p = radial(0, 0, 1.192, a, 0.164)
        trim.lathe(*p[:2], [(0.037, 0.139), (0.028, 0.16), (0.012, 0.171)], GOLD, 6)
        for dr, dx in [(0.018, -0.098), (0.034, 0), (0.018, 0.098)]:
            x, y, _ = radial(0, 0, 1.004, a + dx, 0)
            trim.lathe(x, y, [(dr * 1.3, 0.179), (dr, 0.217), (dr * 1.5, 0.292)], GOLD, 4, caps=False)
    face = Batch("Compass rose", enamel())
    face.inset(0, 0, 0.478, 0.268, 0.896, 0, tau, "#ffffff", 64)
    face.object(uvs=[(0.5 + x / 1.81, 0.5 + y / 1.81) for x, y, z in face.points])
    light.inset(0, 0, 0.479, 0.358, 0.368, 0, tau, "#efffff", 48)

    # The receiver is a blackened brass iris. Light escapes through the
    # pupil and through the gaps between the overlapping bronze vanes.
    trim.lathe(
        0,
        0,
        [
            (0.41, 0.48),
            (0.43, 0.507),
            (0.397, 0.53),
            (0.246, 0.597),
            (0.232, 0.662),
            (0.329, 0.742),
            (0.371, 0.762),
        ],
        BRONZE,
        24,
    )
    trim.lathe(0, 0, [(0.31, 0.719), (0.392, 0.753), (0.371, 0.78), (0.291, 0.813)], MIDNIGHT, 24)
    trim.lathe(0, 0, [(0.308, 0.817), (0.348, 0.836), (0.281, 0.859)], GOLD, 24)
    trim.lathe(0, 0, [(0.286, 0.861), (0.265, 0.868)], INK, 24)
    light.lathe(0, 0, [(0.152, 0.861), (0.113, 0.891), (0.093, 0.916)], "#efffff", 24)
    light.inset(0, 0, 0.87, 0.21, 0.229, 0, tau, GILT, 36)
    for j in range(12):
        a = tau * j / 12
        trim.blade(
            radial(0, 0, 0.26, a - 0.081, 0.603),
            radial(0, 0, 0.388, a - 0.21, 0.744),
            radial(0, 0, 0.417, a + 0.138, 0.982),
            radial(0, 0, 0.405, a + 0.23, 0.811),
            radial(0, 0, 0.452, a, 0.798),
            GOLD if j % 2 else BRONZE,
            radial(0, 0, -0.072, a, -0.01),
        )
        trim.blade(
            radial(0, 0, 0.415, a, 0.713),
            radial(0, 0, 0.453, a - 0.084, 0.805),
            radial(0, 0, 0.424, a + 0.081, 0.902),
            radial(0, 0, 0.453, a + 0.084, 0.805),
            radial(0, 0, 0.474, a, 0.803),
            GILT,
            (0, 0, -0.017),
        )
        trim.inset(0, 0, 0.872, 0.18, 0.261, a - 0.14, a + 0.14, BRONZE, 3)

    # The calibrated scale is fixed to the arch, tipped towards the
    # observer on the approach. The brass rim casts a fine lip shadow.
    rise = 1.18

    def sky(a, r, dist=0):
        return (
            r * cos(a),
            0.69 + cos(rise) * r * sin(a) - dist * sin(rise),
            1.525 + sin(rise) * r * sin(a) + dist * cos(rise),
        )

    def course(part, r, d, weight, c):
        part.sweep([sky(tau * j / 56, r, d) for j in range(56)], weight, c, 5, True)

    course(trim, 0.838, -0.024, 0.063, MIDNIGHT)
    course(trim, 0.889, 0.008, 0.021, GILT)
    course(trim, 0.769, 0.0, 0.024, GOLD)
    course(trim, 0.712, 0.003, 0.009, BRONZE)
    meridian = Batch("Dial", face.mat)
    uv = []
    for j in range(57):
        a = tau * j / 56
        for r in [0.773, 0.882]:
            meridian.vertex(sky(a, r, 0.043), "#ffffff")
            uv.append((0.5 + 0.55 * r * cos(a), 0.5 + 0.55 * r * sin(a)))
        if j:
            u = j * 2
            meridian.faces.append((u - 2, u - 1, u + 1, u))
    meridian.object(uvs=uv)
    for j in range(16):
        a = tau * j / 16
        if j % 4 == 0:
            trim.blade(
                sky(a, 0.675, 0.04),
                sky(a - 0.057, 0.809, 0.053),
                sky(a, 1.006, 0.04),
                sky(a + 0.057, 0.809, 0.053),
                sky(a, 0.826, 0.117),
                GILT,
                (0, 0.1, -0.029),
            )
        else:
            trim.beam(sky(a, 0.696), sky(a, 0.786), 0.009, GOLD, sides=4)
            trim.beam(sky(a, 0.711, 0.003), sky(a, 0.711, 0.028), 0.017, GILT, sides=5)
    # Bundled lancets spring from fluted feet. A deep-blue channel runs
    # between the copper beads. The outer leaves open into a pierced finial.
    for sign in (-1, 1):
        x, y = 0.973 * sign, 0.246
        altar.lathe(
            x, y, [(0.26, 0.206), (0.277, 0.478), (0.22, 0.547), (0.181, 0.964), (0.169, 1.16)], MIDNIGHT, 10
        )
        for j in range(12):
            a = tau * j / 12
            trim.sweep(
                [
                    radial(x, y, r, a, z)
                    for r, z in [(0.232, 0.516), (0.2, 0.712), (0.192, 0.854), (0.183, 1.015)]
                ],
                [0.024, 0.013, 0.014, 0.019],
                GOLD,
                5,
            )
        for r, z in [(0.249, 0.495), (0.202, 0.884), (0.197, 1.007)]:
            trim.lathe(
                x,
                y,
                [
                    (r * 0.96, z - 0.048),
                    (r * 1.055, z - 0.016),
                    (r * 1.032, z + 0.027),
                    (r * 0.916, z + 0.043),
                ],
                BRONZE,
                12,
                caps=False,
            )
            trim.lathe(
                x, y, [(r * 1.06, z - 0.009), (r * 1.064, z), (r * 1.045, z + 0.021)], GILT, 12, caps=False
            )
        rail = [
            (0.969, 0.245, 0.996),
            (1.048, 0.322, 1.585),
            (0.89, 0.398, 2.022),
            (0.579, 0.495, 2.39),
            (0.085, 0.55, 2.782),
        ]
        radius = [0.181, 0.144, 0.099, 0.072, 0.022]

        def beam(part, dx, dy, r, col):
            path = [(sign * (x + dx * size), y + dy * size, z) for (x, y, z), size in zip(rail, radius)]
            part.curved(path, [r * q for q in [0.97, 1, 0.835, 0.582, 0.14]], col, 5, 4)

        altar.curved([(sign * x, y, z) for x, y, z in rail], radius, "#23405a", 10, 5)
        for offset in [-0.82, 0.82]:
            beam(trim, offset, -0.465, 0.041, GILT)
        beam(trim, 0.0, -0.94, 0.031, BRONZE)
        beam(light, 0, -1.085, 0.009, BONE)
        # A pair of nested ogees carry the shoulder. The opening between
        # them keeps the silhouette light against the trees.
        for k in range(2):
            outer = [
                (sign * x, y, z)
                for x, y, z in [
                    (1.022, 0.292, 1.08),
                    (1.251, 0.356, 1.52),
                    (1.207, 0.42, 1.958),
                    (0.914, 0.487, 2.23),
                    (0.585, 0.56, 2.378),
                ]
            ]
            if k:
                outer[1:4] = [
                    (sign * x, y, z)
                    for x, y, z in [(1.151, 0.34, 1.491), (1.096, 0.413, 1.89), (0.872, 0.46, 2.192)]
                ]
            trim.curved(
                outer,
                [0.071, 0.042, 0.034, 0.024, 0.012] if k == 0 else [0.048, 0.017, 0.015, 0.01, 0.008],
                GOLD if k == 0 else BRONZE,
                6,
                4,
            )
        trim.curved(
            [
                (sign * x, y, z)
                for x, y, z in [
                    (1.21, 0.415, 1.298),
                    (1.316, 0.394, 1.497),
                    (1.33, 0.429, 1.704),
                    (1.265, 0.42, 1.78),
                    (1.218, 0.369, 1.76),
                    (1.222, 0.344, 1.7),
                ]
            ],
            [0.019, 0.03, 0.033, 0.026, 0.015, 0.036],
            GILT,
            5,
            3,
        )

        # Inlaid spear on the collar.
        def badge(p, h, a, b, w, z, c):
            cx, cy = x, y - 0.211 - h
            p.blade(
                (cx, cy, z - a),
                (cx - w, cy, z),
                (cx, cy, z + b),
                (cx + w, cy, z),
                (cx, cy - 0.041, z),
                c,
                (0, 0.102, 0),
            )

        badge(trim, 0, 0.238, 0.258, 0.091, 0.972, GILT)
        badge(trim, 0.023, 0.16, 0.184, 0.069, 0.972, INK)
        badge(light, 0.044, 0.061, 0.106, 0.031, 0.972, BONE)

    # A compass rose at the apex repeats the sigil on the title.
    def crest(a, r, d=0):
        return (cos(a) * r, 0.548 + 0.29 * r * sin(a) - d, 2.714 + sin(a) * r)

    trim.sweep([crest(j * tau / 36, 0.186) for j in range(36)], 0.016, GOLD, 6, True)
    for j in range(8):
        a = tau * j / 8
        size = [0.225, 0.159, 0.373, 0.159, 0.225, 0.139, 0.235, 0.139][j]
        trim.blade(
            crest(a, 0.004, 0.04),
            crest(a - 0.598, 0.099, 0.04),
            crest(a, size, 0.014),
            crest(a + 0.598, 0.099, 0.04),
            crest(a, 0.115, 0.107),
            GILT,
            (0, 0.112, 0),
        )
    for part, w, h, y, c in [
        (trim, 0.11, 0.168, 0.085, BRONZE),
        (trim, 0.092, 0.14, 0.124, MIDNIGHT),
        (light, 0.052, 0.088, 0.153, "#d7ffff"),
    ]:
        part.blade(
            crest(-tau / 4, h, y),
            crest(tau / 2, w, y),
            crest(tau / 4, h, y),
            crest(0, w, y),
            crest(0, 0, y + 0.061),
            c,
            (0, 0.102, 0),
        )

    weather(altar, trim)
    altar.object(polish=0.62)
    trim.object(polish=0.84)
    light.object()
    export_glb(path)


def stone():
    heart = Batch("Heart of dawn", jewel("Celestite", "#073766", "#85deff", 1.54, 256), 0.86)
    heart.mat["blood_prism"] = {"ior": 2.21, "filter": "#39abf1", "core": 0.051}
    crystal(heart, 0.954, (1.724, 0.457), (1.95, 0.418), 2.598)
    return heart


def heart(path):
    clear_scene()
    gem = stone()
    escort = Batch("Orbit", jewel("Flares", "#034f85", "#8ce7ff", 2.81), 1.1)
    for k in range(3):
        a = k * tau / 3
        x, y = 0.565 * cos(a), 0.565 * sin(a)
        z = 1.53 + 0.16 * sin(a + 0.14)
        escort.lathe(
            x, y, [(0.005, z - 0.29), (0.091, z + 0.012), (0.074, z + 0.077), (0.004, z + 0.25)], "#c7fff9", 5
        )
    loop(pivot(escort.object(), (0, 0, 1.68)), 4, turn=(0, 0, 1), lift=0.119)
    loop(pivot(gem.object(), (0, 0, 1.68)), 4, turn=(0, 0, 1), lift=0.119)
    export_glb(path)


def shards(path):
    """Split the cut stone through an off-centre flaw. Each closed tetrahedron
    has one original facet. The ring's field arrests the flying pieces."""
    clear_scene()
    gem = stone()
    scene = bpy.context.scene
    # Thin splinters otherwise scatter almost white over their short paths.
    gem.mat["blood_prism"] = {"ior": 1.88, "filter": "#071577", "core": 0}
    scene.render.fps = 24
    scene.frame_start, scene.frame_end = 1, 49
    rng = np.random.default_rng(463)
    flaw = Vector((0.12, -0.075, 1.69))
    for k, face in enumerate(gem.faces):
        chip = Batch(f"Shard {k:02}", gem.mat, gem.tile)
        for n in face:
            chip.vertex(gem.points[n], gem.colours[n])
        chip.vertex(flaw, "#779aff")
        chip.faces = [(0, 1, 2), (1, 0, 3), (2, 1, 3), (0, 2, 3)]
        center = sum(map(Vector, chip.points), Vector()) * 0.25
        obj = pivot(chip.object(), center)
        obj.rotation_mode = "QUATERNION"
        direction = (center - Vector((0, 0, 1.77))).normalized()
        axis = Vector(rng.normal(size=3)).normalized()
        angle = rng.uniform(-1.35, 1.35)
        flight = direction * rng.uniform(0.24, 0.68)
        flight.z *= 0.54
        loss = rng.uniform(0.26, 0.58)
        for f in range(0, 49, 2):
            t = f / 24
            travel = 1 - exp(-4.6 * t) * cos(4 * t)
            obj.location = center + flight * travel
            obj.rotation_quaternion = Quaternion(axis, angle * (1 - exp(-2.9 * t)))
            obj.scale = [1 - loss * travel] * 3
            obj.keyframe_insert("location", frame=f + 1)
            obj.keyframe_insert("rotation_quaternion", frame=f + 1)
            obj.keyframe_insert("scale", frame=f + 1)
    export_glb(path)
