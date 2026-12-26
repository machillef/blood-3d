"""Defences of the shrine. Each upgrade is a new silhouette on the same bearing."""

from math import cos, sin, tau

import bpy

from craft import Batch, radial, tint, weather
from courts import grain
from materials import clear_scene, export_glb, loop, mat_simple_gloss, pivot
from relics import GOLD, HONEY, IVORY, PATINA, STEEL, alloy, crystal, jewel

# The powered inlay along the column, the centre of the stone and its light.
POWER = {
    "arcane": ("#a660f1", "#29085e", "#d581fb"),
    "pyro": ("#ff6424", "#991304", "#ffbb2c"),
    "frost": ("#48cbfe", "#013978", "#aaf2ff"),
    "storm": ("#f6ad30", "#cc4603", "#ffe886"),
}


def pedestal(kind, level, stone, brass, seams):
    """A lancet arcade, a brick furnace, ice in a silver cage or a coiled conductor."""
    h = {"arcane": 0.94, "pyro": 0.69, "frost": 0.67, "storm": 0.86}[kind] + (level - 1) * 0.096
    sides = {"arcane": 8, "pyro": 10, "frost": 6, "storm": 12}[kind]
    trim = STEEL if kind == "frost" else GOLD
    base = {"arcane": "#514062", "pyro": "#7a4731", "frost": "#94b5c2", "storm": "#203643"}[kind]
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
        [
            (0.396, h - 0.054, 0.54),
            (0.486, h - 0.014, 1.24),
            (0.459, h + 0.029),
            (0.448, h + 0.036, 0.37),
            (0.45, h + 0.052),
            (0.427, h + 0.078, 1.35),
            (0.392, h + 0.083, 0.79),
            (0.368, h + 0.068, 0.23),
        ],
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
            seams.lathe(0, 0, [(0.342, z + 0.078), (0.331, z + 0.112)], IVORY, 12, caps=False)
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


def focus(gem, ior, colour, core):
    # Keep the convex part on its own. Smaller satellites can share
    # the texture, but cannot be faces of the same optical solid.
    lens = Batch("Lens", gem.mat.copy(), gem.tile)
    lens.mat.name = "Mineral"
    lens.mat["blood_prism"] = {"ior": ior, "filter": colour, "core": core}
    return lens


def arcane(level, h, stone, brass, light, gem, focused):
    """A short rotary orrery or a long crystal sight on a Gothic bow."""
    z = h + (0.896 if focused else 0.704)
    lens = focus(gem, 1.97, "#741dd5", 0.022)
    if focused:
        crystal(lens, h + 0.138, (z - 0.18, 0.239), (z + 0.17, 0.185), h + 1.886, sides=6)
    else:
        crystal(lens, z - 0.515, (z - 0.114, 0.337), (z + 0.119, 0.311), z + 0.592, sides=7)
    loop(pivot(lens.object(), (0, 0, z)), 4, turn=(0, 0, 1), lift=0.053)
    stone.lathe(0, 0, [(0.338, h + 0.066), (0.305, h + 0.107), (0.188, h + 0.119)], "#241532", 16)
    light.lathe(0, 0, [(0.177, h + 0.089), (0.151, h + 0.133), (0.044, h + 0.166)], IVORY, 8)
    # Ticks on the graduated turntable catch the sun as it turns.
    for i in range(12):
        a = i * tau / 12
        brass.beam(
            radial(0, 0, 0.38, a, h + 0.083),
            radial(0, 0, 0.306 if i % 3 else 0.247, a, h + 0.108),
            0.015,
            GOLD,
            0.01,
            4,
        )
    if focused:
        for side in (-1, 1):
            # The bowed limbs split into a brass spine and an ivory edge.
            path = [
                (side * x, y, h + t)
                for x, y, t in [
                    (0.18, 0, 0.054),
                    (0.56, 0.081, 0.411),
                    (0.463, 0.147, 0.86),
                    (0.41, 0.207, 1.261),
                    (0.652, 0.301, 1.737),
                ]
            ]
            brass.curved(path, [0.133, 0.105, 0.072, 0.042, 0.004], GOLD, 6, 3)
            stone.blade(
                path[0],
                (side * 0.763, 0.1, h + 0.574),
                path[4],
                path[2],
                (side * 0.558, 0.006, h + 0.87),
                "#5e426a",
                (0, 0.31, 0),
            )
            brass.sweep(
                [path[0], (side * 0.758, 0.087, h + 0.572), path[4]], [0.054, 0.081, 0.008], "#ffdc87", 5
            )
            for k in range(3):
                a = 0.193 * k
                gold = [(0.53, 0.27), (0.834 - 0.064 * k, 0.614 + a), (0.933 - k * 0.113, 0.916 + a)]
                brass.sweep([(side * x, 0.206, h + t) for x, t in gold], [0.056, 0.039, 0.007], HONEY, 5)
            light.curved(
                [
                    (side * 0.21, -0.065, h + 0.061),
                    (side * 0.372, -0.08, h + 0.457),
                    (side * 0.278, -0.066, h + 0.929),
                    (side * 0.212, -0.01, h + 1.467),
                ],
                [0.009, 0.022, 0.015, 0.004],
                IVORY,
                4,
                2,
            )
        # Three calibrated rings converge towards the tip.
        for k in range(3):
            r = 0.434 - 0.093 * k
            rim = [radial(0, 0, r, i * tau / 24, z + 0.204 + 0.218 * k) for i in range(24)]
            brass.sweep(rim, 0.028 if not k else 0.019, GOLD, 5, True)
            for i in range(0, 24, 6):
                light.beam(rim[i], rim[(i + 1) % 24], 0.036, IVORY, 0.032, 5)
        return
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
        for i in range(12):
            a = i * tau / 12
            x, y = 0.649 * cos(a), 0.564 * sin(a)
            brass.beam(
                (x, y, z - 0.26 * cos(a) - 0.035),
                (x, y, z - 0.26 * cos(a) + 0.043),
                0.042 if i % 3 else 0.057,
                GOLD,
                0.029,
                5,
            )
        for i in range(3):
            x, y, _ = radial(0, 0, 0.632, i * tau / 3, 0)
            gem.lathe(x, y, [(0.002, z - 0.116), (0.084, z), (0.006, z + 0.157)], "#ffeeff", 5)
        loop(pivot(gem.object(), (0, 0, z)), 4, turn=(0, 0, -1), lift=0.058)


def pyro(level, h, stone, brass, light, gem, focused):
    """A furnace and elevating bombard. Local -Y is the firing direction."""
    ember, cast = "#ac3d20", "#442f29"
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
        if focused:
            # The counterweights are strapped to a tall bronze trunnion.
            x = 0.705 * sign
            stone.block(x, 0.039, h + 0.116, 0.211, 0.526, 0.65, cast, 0.067)
            for row in range(3):
                z = h + 0.283 + row * 0.172
                brass.block(x, 0.056, z, 0.249, 0.57, 0.057, HONEY, 0.017)
                light.block(x + sign * 0.115, 0.058, z - 0.095, 0.014, 0.349, 0.041, IVORY, 0.004)
            brass.beam((x, -0.191, h + 0.812), (x, 0.247, h + 0.812), 0.106, GOLD, 0.11, 8)
        elif level >= 2:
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
    # The tube moves independently of the trunnions. Work around its axis.
    wings = gem
    gem = Batch("Coals", wings.mat, wings.tile)
    frame = brass
    stone, brass, light = blanks(stone, brass, light)
    axle = h + 0.289
    radius = 0.583 if focused else (0.336, 0.383, 0.447)[level - 1]
    length = 1.116 if focused else (0.91, 1.048, 1.298)[level - 1]
    forward, up = (0.382, 0.924) if focused else (0.64, 0.77)
    sides = 24 if focused else 16

    def polar(d, r, a):
        off = r * radius * sin(a)
        return (r * radius * cos(a), -forward * d + up * off, up * d + forward * off)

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
        "#473545" if focused else "#86402b",
    )
    sleeve(stone, [(length, 0.804), (length - 0.062, 0.72), (length - 0.288, 0.693)], "#231e23")
    # A recessed muzzle. The ring of coals peeks between iron baffles.
    for k in range(sides // 2):
        a = 2 * k * tau / sides
        brass.sweep(
            [polar(length + d, r, a) for d, r in [(-0.287, 0.681), (-0.129, 0.693), (-0.071, 0.713)]],
            [0.031, 0.037, 0.013],
            cast,
            4,
        )
    for k in range(sides):
        a = (k + 0.5) * tau / sides
        brass.beam(polar(length + 0.009, 0.924, a), polar(length + 0.029, 0.924, a), 0.018, cast, 0.012, 5)
    sleeve(
        brass,
        [(length - 0.034, 1.088), (length + 0.012, 1.012), (length + 0.012, 0.82), (length - 0.022, 0.772)],
        GOLD,
    )
    # Light from the coals comes through a slit, behind the heavy muzzle ring.
    sleeve(light, [(length - 0.15, 0.697), (length - 0.213, 0.694)], IVORY)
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
    if focused:
        sleeve(brass, [(0.48, 1.045), (0.55, 1.181), (0.737, 1.183), (0.779, 1.044)], "#52343b")
        sleeve(light, [(0.586, 1.19), (0.653, 1.19)], IVORY)
        for k in range(12):
            a = k * tau / 12
            brass.sweep(
                [polar(d, r, a) for d, r in [(0.414, 1.033), (0.521, 1.195), (0.719, 1.205), (0.878, 0.989)]],
                [0.043, 0.071, 0.078, 0.038],
                GOLD,
                6,
            )
            brass.beam(polar(0.624, 1.21, a), polar(0.624, 1.29, a), 0.05, "#572f1c", 0.031, 6)
    elif level == 3:
        for i in range(6):
            a = tau * i / 6
            # Six heat-shields flare beyond the barrel like a dragon's jaws.
            brass.blade(
                polar(length - 0.4, 1.025, a),
                polar(length - 0.105, 1.13, a + 0.263),
                polar(length + 0.253, 1.184, a),
                polar(length - 0.105, 1.13, a - 0.263),
                polar(length - 0.08, 1.293, a),
                GOLD,
                (0, 0.015, -0.016),
            )
        for k in range(3):
            x = (k - 1) * 0.231
            frame.sweep(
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
    hardware(stone, brass, light)
    bearing("Barrel").location.z = axle
    wings.object()


def frost(level, h, stone, brass, light, gem, focused):
    """Slender blades for Winter, a massive blue beryl for Glacier."""
    lens = focus(gem, 1.63, "#0a83be", 0.028)
    if focused:
        crystal(lens, h + 0.247, (h + 0.823, 0.577), (h + 1.087, 0.506), h + 1.408, sides=7)
    else:
        crystal(lens, h + 0.143, (h + 0.657, 0.341), (h + 1.092, 0.25), h + 1.676, sides=6)
    loop(pivot(lens.object(), (0, 0, h + 0.81)), 4, turn=(0, 0, 1), lift=0.082)
    if focused:
        # Hammered silver jaws hold the glacier off the plinth. Fins
        # reaching back under the lip give it the shape of a snowflake.
        for i in range(8):
            a = i * tau / 8

            def p(r, t, da=0):
                return radial(0, 0, r, a + da, h + t)

            tip = p(0.832, 1.371 if i % 2 == 0 else 0.983)
            stone.blade(
                p(0.261, 0.074),
                p(0.71, 0.466, -0.236),
                tip,
                p(0.71, 0.466, 0.236),
                p(0.783, 0.637),
                "#457691",
                (-0.286 * cos(a), -0.286 * sin(a), 0),
            )
            brass.sweep(
                [p(0.381, 0.07), p(0.652, 0.222), p(0.822, 0.615), tip],
                [0.082, 0.076, 0.052, 0.005],
                STEEL,
                6,
            )
            for side in (-1, 1):
                brass.sweep(
                    [p(0.61, 0.317), p(0.783, 0.576, 0.21 * side), p(0.975, 0.703, 0.19 * side)],
                    [0.062, 0.033, 0.006],
                    STEEL,
                    4,
                )
                light.beam(p(0.58, 0.432, 0.31 * side), p(0.7, 0.749, 0.21 * side), 0.044, IVORY, 0.006, 4)
            gem.sweep([p(0.64, 0.351), p(0.814, 0.536), p(1.051, 0.664)], [0.032, 0.098, 0.003], "#c7fff9", 5)
        gem.object()
        return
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
            gem.sweep(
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
    if level >= 2:
        loop(pivot(gem.object(), (0, 0, h + 0.571)), 2, lift=0.064, sway=(0, 0, 0.12))


def storm(level, h, stone, brass, light, gem, focused):
    """Branching conductors on a stack of porcelain insulators."""
    stone.lathe(0, 0, [(0.34, h), (0.225, h + 0.329), (0.204, h + 0.73)], "#34455c", 10)
    for k in range(3):
        z = h + 0.141 + k * 0.173
        brass.lathe(0, 0, [(0.202, z), (0.33, z + 0.057), (0.32, z + 0.109), (0.235, z + 0.123)], GOLD, 10)
        light.lathe(0, 0, [(0.256, z + 0.116), (0.245, z + 0.169)], IVORY, 10)
    if focused:
        # Two swept copper electrodes with stacked ceramic insulators.
        for side in (-1, 1):

            def lead(x, t, y=0):
                return (side * x, y, h + t)

            path = [
                lead(0.12, 0.148),
                lead(0.495, 0.371),
                lead(0.638, 0.824),
                lead(0.541, 1.292),
                lead(0.45, 1.587),
            ]
            brass.curved(path, [0.143, 0.122, 0.108, 0.105, 0.038], GOLD, 7, 3)
            spine = [
                lead(0.428, 0.288, 0.123),
                lead(0.826, 0.759, 0.127),
                lead(0.76, 1.232, 0.124),
                lead(0.477, 1.768, 0.071),
            ]
            brass.sweep(spine, [0.062, 0.124, 0.106, 0.003], PATINA, 5)
            brass.sweep([(x, y - 0.071, z) for x, y, z in spine], [0.028, 0.048, 0.035, 0.004], GOLD, 5)
            for i in range(4):
                z = 0.593 + i * 0.183
                x = 0.634 - 0.69 * (z - 0.804) ** 2
                stone.lathe(
                    x * side,
                    0,
                    [(0.102, h + z - 0.062), (0.196, h + z), (0.182, h + z + 0.041), (0.099, h + z + 0.068)],
                    "#c9c5ad",
                    10,
                )
                brass.lathe(
                    x * side, 0, [(0.183, h + z + 0.013), (0.176, h + z + 0.039)], HONEY, 10, caps=False
                )
            gem.sweep(
                [lead(0.493, 1.353), lead(0.362, 1.493), lead(0.272, 1.662)],
                [0.085, 0.133, 0.008],
                "#ffe17e",
                6,
            )
            light.beam(lead(0.556, 1.332), lead(0.489, 1.44), 0.126, IVORY, 0.091, 8)
        gem.object()
        return
    # A sunstone hangs in the aperture of a corona of lightning rods.
    # The rods rise at the back, leaving the stone open on the player's side.
    lens = focus(gem, 1.88, "#ea8308", 0.031)
    z = h + 0.954
    crystal(lens, z - 0.362, (z - 0.116, 0.295), (z + 0.129, 0.283), z + 0.426)
    loop(pivot(lens.object(), (0, 0, z)), 2, turn=(0, 0, -1), lift=0.057)
    nodes = level + 2
    for i in range(nodes):
        a = tau * i / nodes + tau / 4

        def p(r, z, da=0):
            return radial(0, 0, r, a + da, h + z)

        height = 1.103 + 0.241 * sin(a) + 0.068 * level
        spine = [
            p(0.262, 0.112),
            p(0.561, 0.527),
            p(0.526, 0.773),
            p(0.619, height - 0.069),
            p(0.571, height + 0.105),
        ]
        brass.curved(spine, [0.083, 0.11, 0.065, 0.045, 0.011], GOLD, 6, 2)
        end = spine[-2]
        x, y, b = end
        brass.lathe(x, y, [(0.055, b - 0.114), (0.103, b - 0.079), (0.083, b - 0.053)], HONEY, 8)
        light.lathe(x, y, [(0.092, b - 0.055), (0.095, b + 0.039), (0.047, b + 0.074)], IVORY, 8)
        if level >= 2:
            brass.sweep(
                [spine[1], p(0.77, 0.629), p(0.822, height - 0.239)], [0.117, 0.082, 0.004], PATINA, 5
            )
            brass.beam(p(0.773, 0.633), p(0.823, height - 0.239), 0.036, GOLD, 0.012, 4)
        if level == 3:
            # Short foil pennants project into the gap without closing the cage.
            brass.blade(
                p(0.528, 0.472),
                p(0.799, 0.519, -0.216),
                p(0.933, 0.943),
                p(0.803, 0.611, 0.21),
                p(0.807, 0.683),
                GOLD,
                (-0.15 * cos(a), -0.15 * sin(a), 0),
            )
    if level >= 2:
        band = [
            (0.61 * cos(a), 0.61 * sin(a), z + 0.254 * sin(a) - 0.163)
            for a in (tau * i / 32 for i in range(32))
        ]
        brass.sweep(band, 0.034, HONEY, 6, True)
        for k in range(0, 32, 4):
            x, y, b = band[k]
            brass.beam((x, y, b - 0.034), (x, y, b + 0.046), 0.049, GOLD, 0.037, 6)


def blanks(*batches):
    """Separate bearings share the foundation's materials and texture scale."""
    return [Batch(b.name, b.mat, b.tile) for b in batches]


def hardware(stone, brass, light):
    weather(stone, brass)
    stone.object(polish=0.39)
    brass.object(polish=0.88)
    light.object()


def bearing(name):
    """Group the assembly so far. The next one turns it as a unit."""
    parent = bpy.data.objects.new(name, None)
    for obj in bpy.context.scene.objects:
        if not obj.parent:
            obj.parent = parent
    bpy.context.scene.collection.objects.link(parent)
    return parent


def tower(path, kind, level, focused=False):
    clear_scene()
    color, low, high = POWER[kind]
    stone = Batch("Fluted plinth", grain("Quarried stone", 324, 128), 1.43)
    brass = Batch("Armature", alloy(), 0.98)
    light = Batch("Inscriptions", mat_simple_gloss("Chased metal", high, 0.24, 0.41, color, 1.53))
    gem = Batch("Focus", jewel("Channel", low, high, 1.53 if kind == "pyro" else 1.36), 0.86)
    h = pedestal(kind, level, stone, brass, light)
    draw = {"arcane": arcane, "pyro": pyro, "frost": frost, "storm": storm}
    head = blanks(stone, brass, light)
    draw[kind](level, h, *head, gem, focused)
    hardware(*head)
    bearing("Turret")
    hardware(stone, brass, light)
    export_glb(path)
