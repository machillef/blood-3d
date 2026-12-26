"""Defences of the shrine. Each upgrade is a new silhouette on the same bearing."""

from math import cos, sin, tau
from random import Random

from craft import Batch, radial, tint, weather
from courts import grain
from materials import clear_scene, export_glb, loop, mat_simple_gloss, pivot
from relics import GOLD, HONEY, IVORY, PATINA, SLATE, STEEL, alloy, jewel

# The powered inlay along the column, the centre of the stone and its light.
POWER = {
    "arcane": ("#bd71fd", "#440e85", "#faa6ff"),
    "pyro": ("#ff6424", "#991304", "#ffbb2c"),
    "frost": ("#73efff", "#0255a7", "#c4faff"),
    "storm": ("#ffc63c", "#e5700a", "#fffa90"),
}


def pedestal(kind, level, stone, brass, seams):
    """A lancet arcade, a brick furnace, ice in a silver cage or a coiled conductor."""
    h = {"arcane": 0.94, "pyro": 0.69, "frost": 0.67, "storm": 0.86}[kind] + (level - 1) * 0.096
    sides = {"arcane": 8, "pyro": 10, "frost": 6, "storm": 12}[kind]
    trim = STEEL if kind == "frost" else GOLD
    base = {"arcane": "#685982", "pyro": "#684238", "frost": "#778f9f", "storm": "#364053"}[kind]
    phase = tau / (2 * sides)
    waist = {"arcane": 0.317, "pyro": 0.517, "frost": 0.374, "storm": 0.286}[kind]
    stone.lathe(
        0,
        0,
        [
            (0.666, 0.042, 0.45),
            (0.692, 0.113, 0.82),
            (0.634, 0.179, 1.45),
            (0.53, 0.217),
            (0.53, 0.292),
            (waist + 0.05, 0.349),
            (waist, h - 0.131),
            (0.4, h - 0.064),
            (0.4, h),
        ],
        base,
        sides,
        phase,
    )
    brass.lathe(0, 0, [(0.559, 0.202), (0.593, 0.238), (0.565, 0.291), (0.527, 0.307)], trim, sides, phase)
    brass.lathe(
        0,
        0,
        [(0.396, h - 0.054), (0.486, h - 0.014), (0.46, h + 0.055), (0.364, h + 0.081)],
        trim,
        sides,
        phase,
    )
    if kind in ("arcane", "frost"):
        seams.lathe(0, 0, [(0.411, h - 0.108), (0.422, h - 0.061)], IVORY, sides, phase, caps=False)
    if kind == "storm":
        for i in range(2 + level):
            z = 0.332 + (h - 0.488) * i / (2 + level)
            r = 0.429 - i * 0.013
            brass.lathe(
                0, 0, [(r * 0.78, z), (r, z + 0.017), (r, z + 0.056), (r * 0.78, z + 0.078)], "#c68452", 12
            )
            seams.lathe(0, 0, [(0.342, z + 0.069), (0.331, z + 0.131)], IVORY, 12, caps=False)
        for k in range(4):
            a = tau * k / 4
            brass.sweep(
                [
                    radial(0, 0, r, a + da, z)
                    for r, da, z in [
                        (0.57, 0, 0.159),
                        (0.53, 0, 0.369),
                        (0.463, 0.57, h - 0.202),
                        (0.437, 0.8, h + 0.016),
                    ]
                ],
                [0.106, 0.088, 0.052, 0.093],
                PATINA,
                6,
            )
        return h
    for k in range(sides):
        a = tau * k / sides

        def p(r, z, da=0):
            return radial(0, 0, r, a + da, z)

        if kind == "pyro":
            x, y, _ = p(0.567, 0)
            stone.block(x, y, 0.181, 0.208, 0.206, h - 0.223, tint(base, 0.8 + 0.2 * (k % 3)), 0.049, a)
            brass.block(x, y, h - 0.158, 0.223, 0.235, 0.079, HONEY, 0.02, a)
            brass.beam(p(0.647, h - 0.238), p(0.691, h - 0.238), 0.054, GOLD, 0.039, 6)
            if level >= 2 or k % 2 == 0:
                seams.beam(p(0.557, 0.312, phase), p(0.536, h - 0.171, phase), 0.043, IVORY, 0.026, 5)
        elif kind == "frost":
            stone.blade(
                p(0.427, 0.158),
                p(0.648, 0.265, -0.17),
                p(0.493, h + 0.097),
                p(0.648, 0.265, 0.17),
                p(0.713, 0.403),
                "#c2e2ec",
                (-0.309 * cos(a), -0.309 * sin(a), 0.0),
            )
            brass.sweep(
                [p(0.641, 0.227), p(0.725, 0.402), p(0.492, h + 0.101)], [0.055, 0.031, 0.007], STEEL, 5
            )
            if level >= 2 or k % 2 == 0:
                seams.sweep(
                    [p(0.445, 0.204, phase), p(0.571, 0.458, phase), p(0.543, h - 0.034, phase)],
                    [0.041, 0.087, 0.006],
                    IVORY,
                    5,
                )
        else:
            stone.sweep(
                [p(0.536, 0.176), p(0.472, 0.429), p(0.358, h - 0.088)],
                [0.128, 0.068, 0.057],
                tint(base, 1.48),
                6,
            )
            if level >= 2:
                brass.sweep(
                    [p(0.586, 0.285), p(0.51, 0.532), p(0.39, h - 0.171), p(0.413, h - 0.016)],
                    [0.047, 0.033, 0.026, 0.073],
                    GOLD,
                    5,
                )
            if level == 3 or k % 2 == 0:
                seams.sweep(
                    [p(0.389, 0.341, phase), p(0.373, h - 0.347, phase), p(0.354, h - 0.201, phase)],
                    [0.023, 0.042, 0.003],
                    IVORY,
                    5,
                )
                brass.sweep(
                    [
                        p(0.466, h - 0.394),
                        p(0.411, h - 0.243, phase * 0.31),
                        p(0.387, h - 0.151, phase),
                        p(0.411, h - 0.243, phase * 1.69),
                        p(0.466, h - 0.394, phase * 2),
                    ],
                    0.023,
                    HONEY,
                    4,
                )
    return h


def arcane(level, h, stone, brass, light, gem):
    """A focusing lens held over an open crescent. Two more leaves fold out at each tier."""
    z = h + 0.704
    gem.lathe(
        0,
        0,
        [(0.003, z - 0.55), (0.243, z - 0.167), (0.311, z + 0.086), (0.268, z + 0.203), (0.006, z + 0.579)],
        "#ffeaff",
        6,
        tau / 12,
    )
    light.lathe(0, 0, [(0.26, h + 0.075), (0.165, h + 0.16), (0.007, h + 0.41)], IVORY, 6)
    for sign in (-1, 1):
        outer = [
            (sign * 0.226, 0, h + 0.061),
            (sign * 0.479, 0, h + 0.379),
            (sign * 0.519, 0, h + 0.77),
            (sign * 0.414, 0, h + 1.094),
            (sign * 0.251, 0, h + 1.277),
        ]
        brass.sweep(outer, [0.117, 0.117, 0.082, 0.047, 0.006], GOLD, 6)
        light.sweep([(x, y - 0.086, z) for x, y, z in outer[1:4]], [0.026, 0.041, 0.012], IVORY, 5)
        if level >= 2:
            stone.blade(
                (sign * 0.235, 0.06, h + 0.03),
                (sign * 0.695, 0.037, h + 0.321),
                (sign * 0.855, 0.134, h + 0.95),
                (sign * 0.514, 0.18, h + 0.65),
                (sign * 0.615, -0.089, h + 0.505),
                "#746489",
                (0, 0.267, 0),
            )
            brass.sweep(
                [
                    (sign * 0.422, 0, h + 0.111),
                    (sign * 0.692, 0.023, h + 0.325),
                    (sign * 0.855, 0.126, h + 0.976),
                ],
                [0.043, 0.039, 0.004],
                GOLD,
                5,
            )
        if level == 3:
            light.blade(
                (sign * 0.567, 0.06, h + 0.25),
                (sign * 0.843, 0.061, h + 0.39),
                (sign * 0.965, 0.093, h + 0.665),
                (sign * 0.752, 0.055, h + 0.52),
                (sign * 0.767, -0.035, h + 0.43),
                IVORY,
                (0, 0.179, 0),
            )
    if level >= 2:
        brass.sweep(
            [
                (0.647 * cos(i * tau / 36), 0.559 * sin(i * tau / 36), z + 0.228 * cos(i * tau / 36))
                for i in range(36)
            ],
            0.028,
            GOLD,
            5,
            True,
        )
    if level == 3:
        brass.sweep(
            [
                (0.649 * cos(i * tau / 36), 0.564 * sin(i * tau / 36), z - 0.26 * cos(i * tau / 36))
                for i in range(36)
            ],
            0.022,
            STEEL,
            5,
            True,
        )
        for i in range(3):
            x, y, _ = radial(0, 0, 0.632, i * tau / 3, 0)
            gem.lathe(x, y, [(0.002, z - 0.116), (0.084, z), (0.006, z + 0.157)], "#ffeeff", 5)
    loop(pivot(gem.object(), (0, 0, z)), 4, turn=(0, 0, 1), lift=0.075)


def pyro(level, h, stone, brass, light, gem):
    """A furnace and elevating bombard. Local -Y is the firing direction."""
    ember, cast = "#8c3220", "#412c26"
    brass.lathe(
        0, 0, [(0.344, h + 0.032), (0.544, h + 0.225), (0.544, h + 0.313), (0.485, h + 0.377)], ember, 10
    )
    light.lathe(0, 0, [(0.495, h + 0.315), (0.509, h + 0.368)], IVORY, 10)
    for sign in (-1, 1):
        support = [
            (sign * 0.378, 0.014, h + 0.158),
            (sign * 0.49, 0.054, h + 0.52),
            (sign * 0.477, 0.128, h + 0.81),
        ]
        stone.sweep(support, [0.199, 0.152, 0.061], cast, 5)
        brass.beam((sign * 0.31, 0, h + 0.589), (sign * 0.63, 0, h + 0.589), 0.199, HONEY, 0.171, 8)
        light.beam((sign * 0.628, 0, h + 0.589), (sign * 0.665, 0, h + 0.589), 0.107, IVORY, 0.092, 8)
        if level >= 2:
            brass.sweep(
                [
                    (sign * 0.397, 0.14, h + 0.19),
                    (sign * 0.719, 0.257, h + 0.683),
                    (sign * 0.657, 0.396, h + 1.147),
                ],
                [0.144, 0.091, 0.005],
                GOLD,
                5,
            )
            gem.sweep(
                [
                    (sign * 0.583, 0.218, h + 0.493),
                    (sign * 0.678, 0.25, h + 0.838),
                    (sign * 0.55, 0.32, h + 1.076),
                ],
                [0.152, 0.127, 0.008],
                "#ffab49",
                6,
            )
    # A real recessed bore casts a shadow inside the mouth. Advance the tube
    # along -Y and up so its lip coincides with the launch point in the game.
    radius = (0.336, 0.383, 0.447)[level - 1]
    length = (0.91, 1.048, 1.298)[level - 1]
    sides = 16

    def polar(d, r, a):
        off = r * radius * sin(a)
        return (r * radius * cos(a), -0.64 * d + 0.77 * off, h + 0.289 + 0.77 * d + 0.64 * off)

    def sleeve(batch, profile, colour):
        previous = None
        for d, rad in profile:
            rim = batch.ring([polar(d, rad, i * tau / sides) for i in range(sides)], colour)
            if previous is not None:
                batch.join(previous, rim)
            previous = rim

    sleeve(
        brass,
        [
            (-0.37, 0.01),
            (-0.31, 0.65),
            (-0.073, 1.13),
            (0.36, 0.994),
            (length - 0.211, 0.87),
            (length - 0.038, 1.087),
            (length, 1.025),
            (length, 0.804),
        ],
        "#844733",
    )
    sleeve(stone, [(length, 0.804), (length - 0.062, 0.72), (length - 0.288, 0.693)], "#231e23")
    sleeve(
        brass,
        [(length - 0.034, 1.088), (length + 0.012, 1.012), (length + 0.012, 0.82), (length - 0.022, 0.772)],
        GOLD,
    )
    # Light from the coals comes through a slit, behind the heavy muzzle ring.
    sleeve(light, [(length - 0.188, 0.661), (length - 0.217, 0.65)], IVORY)
    gem.beam(polar(length - 0.315, 0, 0), polar(length - 0.286, 0, 0), radius * 0.734, "#ff8a33", sides=sides)
    for d, r in ((-0.013, 1.119), (0.301, 1.044), (length - 0.294, 0.969)):
        sleeve(brass, [(d - 0.052, r), (d - 0.031, r + 0.056), (d + 0.054, r + 0.081), (d + 0.092, r)], GOLD)
    if level >= 2:
        for i in range(8):
            a = i * tau / 8
            brass.sweep(
                [polar(d, r, a) for d, r in [(0.091, 1.119), (0.438, 1.014), (length - 0.151, 0.96)]],
                [0.036, 0.031, 0.017],
                HONEY,
                5,
            )
            light.beam(
                polar(0.389, 0.986, a + 0.132),
                polar(length - 0.313, 0.931, a + 0.132),
                0.022,
                IVORY,
                0.012,
                4,
            )
    if level == 3:
        for i in range(6):
            a = tau * i / 6
            # Six heat-shields flare beyond the barrel like a dragon's jaws.
            brass.blade(
                polar(length - 0.4, 1.025, a),
                polar(length - 0.105, 1.13, a + 0.263),
                polar(length + 0.204, 1.134, a),
                polar(length - 0.105, 1.13, a - 0.263),
                polar(length - 0.08, 1.293, a),
                GOLD,
                (0, 0.015, -0.016),
            )
        for k in range(3):
            x = (k - 1) * 0.231
            brass.sweep(
                [
                    (x, 0.31, h + 0.429),
                    (x * 1.32, 0.61, h + 0.829),
                    (x * 1.43, 0.71, h + 1.313 - 0.21 * (k % 2)),
                ],
                [0.155, 0.084, 0.009],
                ember,
                6,
            )
    loop(pivot(gem.object(), polar(length - 0.286, 0, 0)), 1, grow=0.031)


def frost(level, h, stone, brass, light, gem):
    """A white-metal crown grows into a spray of long, inclined ice crystals."""
    gem.lathe(0, 0, [(0.084, h + 0.18), (0.324, h + 0.57), (0.244, h + 1.081), (0.012, h + 1.689)], IVORY, 5)
    for k in range(6):
        a = tau * k / 6
        root = radial(0, 0, 0.282, a, h + 0.058)
        arm = radial(0, 0, 0.489, a, h + 0.42)
        tip = radial(0, 0, 0.399, a, h + 0.88)
        brass.sweep([root, arm, tip], [0.146, 0.094, 0.005], STEEL, 5)
        light.beam(radial(0, 0, 0.468, a, h + 0.246), arm, 0.058, IVORY, 0.077, 5)
        if level >= 2 and (k != 1 and k != 4 or level == 3):
            high = h + (0.889 if k % 2 == 0 else 1.142)
            gem.sweep(
                [arm, radial(0, 0, 0.56, a, h + 0.634), radial(0, 0, 0.809, a, high)],
                [0.05, 0.15, 0.009],
                "#b1f2ff",
                5,
            )
        if level == 3:
            x, y, _ = radial(0, 0, 0.719, a, 0)
            light.sweep(
                [(x, y, h + 0.04), (1.193 * x, 1.193 * y, h + 0.246), (1.276 * x, 1.276 * y, h + 0.416)],
                [0.011, 0.067, 0.006],
                STEEL,
                4,
            )
    if level == 3:
        brass.sweep(
            [(0.633 * cos(tau * i / 6), 0.633 * sin(tau * i / 6), h + 0.632) for i in range(6)],
            0.025,
            STEEL,
            5,
            True,
        )
    loop(pivot(gem.object(), (0, 0, h + 0.571)), 2, lift=0.064, sway=(0, 0, 0.12))


def storm(level, h, stone, brass, light, gem):
    """Branching conductors on a stack of porcelain insulators."""
    stone.lathe(0, 0, [(0.34, h), (0.225, h + 0.329), (0.204, h + 0.73)], "#34455c", 10)
    for k in range(3):
        z = h + 0.141 + k * 0.173
        brass.lathe(0, 0, [(0.202, z), (0.33, z + 0.057), (0.32, z + 0.109), (0.235, z + 0.123)], GOLD, 10)
        light.lathe(0, 0, [(0.256, z + 0.116), (0.245, z + 0.169)], IVORY, 10)
    nodes = 2 + level
    points = []
    for i in range(nodes):
        a = tau * i / nodes + tau / 4
        pos = [
            (r * cos(a), r * sin(a), h + z)
            for r, z in [(0.277, 0.118), (0.562, 0.495), (0.442, 0.819), (0.515, 1.117), (0.42, 1.348)]
        ]
        brass.sweep(pos, [0.148, 0.109, 0.089, 0.077, 0.009], GOLD, 5)
        light.sweep([pos[2], pos[3], pos[4]], [0.036, 0.101, 0.024], IVORY, 5)
        points.append(pos[3])
        if level >= 2:
            brass.sweep(
                [pos[1], radial(0, 0, 0.764, a, h + 0.663), radial(0, 0, 0.824, a, h + 1.079)],
                [0.109, 0.097, 0.004],
                PATINA,
                4,
            )
    if level == 3:
        for k, start in enumerate(points):
            end = points[k - 1]
            mid = tuple((x + y) / 2 for x, y in zip(start, end))
            light.sweep(
                [start, mid, (mid[0] * 1.22, mid[1] * 1.22, mid[2] + 0.082), end],
                [0.022, 0.027, 0.034, 0.011],
                IVORY,
                3,
            )
    gem.lathe(0, 0, [(0.02, h + 0.52), (0.19, h + 0.771), (0.236, h + 1.05), (0.037, h + 1.393)], IVORY, 5)
    rng = Random(321)
    for i in range(7):
        a = i * tau / 7
        z = h + rng.uniform(0.85, 1.25)
        gem.beam(radial(0, 0, 0.11, a, z), radial(0, 0, 0.356, a + 0.22, z + 0.28), 0.091, IVORY, 0.009, 4)
    loop(pivot(gem.object(), (0, 0, h + 1.0)), 2, turn=(0, 0, -1), lift=0.082)


def tower(path, kind, level):
    clear_scene()
    color, low, high = POWER[kind]
    stone = Batch("Fluted plinth", grain("Quarried stone", 324, 128), 1.43)
    brass = Batch("Armature", alloy(), 0.98)
    light = Batch("Inscriptions", mat_simple_gloss("Chased metal", high, 0.31, 0.22, color, 1.88))
    gem = Batch("Focus", jewel("Channel", low, high, 1.73 if kind == "pyro" else 1.62), 0.86)
    h = pedestal(kind, level, stone, brass, light)
    draw = {"arcane": arcane, "pyro": pyro, "frost": frost, "storm": storm}
    draw[kind](level, h, stone, brass, light, gem)
    weather(stone, brass)
    stone.object(polish=0.39)
    brass.object(polish=0.88)
    light.object()
    export_glb(path)
