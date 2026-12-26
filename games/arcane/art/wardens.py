"""The wreck that walks and the wyrm of Cinder Gate. Blender Z is up, -Y is forward."""

from math import cos, sin, tau

from mathutils import Vector

from craft import tint, weather
from creatures import BONE, COAL, Rig, shell
from relics import GOLD, HONEY, IVORY

BRINE = "#25606a"
COPPER = "#d47344"
SHELL = "#983b38"
KEEL = "#55312a"


def admiral(path):
    """Six stilt legs, hammer claws and the stern of a lost ship on its back."""
    rig = Rig("#39ffe3", 32, 0.039, 0.073, 3.5)
    body, iron, soul = rig.flesh, rig.armour, rig.fire
    shell(body, (0, 0.114, 0.76), (1.02, 0.826, 0.48), "#352a32", 12)
    shell(body, (0, 0.063, 1.016), (1.067, 0.914, 0.538), BRINE, 12)
    shell(iron, (0, -0.54, 0.953), (0.521, 0.453, 0.348), "#338289")
    for s in (-1, 1):
        # Raised eye stalks, serrated eyebrow plates and a split mandible.
        body.sweep(
            [(s * 0.19, -0.622, 1.02), (s * 0.316, -0.931, 1.246), (s * 0.357, -0.967, 1.312)],
            [0.135, 0.112, 0.061],
            COAL,
        )
        soul.beam((s * 0.21, -1.055, 1.218), (s * 0.491, -1.002, 1.357), 0.033, IVORY, 0.066, 7)
        iron.sweep(
            [(s * 0.084, -0.982, 1.165), (s * 0.478, -0.953, 1.409), (s * 0.666, -0.804, 1.615)],
            [0.089, 0.135, 0.006],
            COPPER,
        )
        iron.curved(
            [
                (s * 0.251, -0.779, 0.825),
                (s * 0.293, -0.95, 0.822),
                (s * 0.225, -1.11, 0.721),
                (s * 0.046, -1.178, 0.57),
            ],
            [0.135, 0.112, 0.071, 0.004],
            BONE,
            6,
            2,
        )
        soul.beam((s * 0.034, -0.964, 1.005), (s * 0.181, -0.979, 0.943), 0.045, IVORY, 0.027, 5)
        for k in range(4):
            a = -0.88 + k * 0.51
            x, y = s * cos(a), sin(a)

            def plate(r, j, z):
                return (x * r - s * y * j, y * r * 0.86 + s * x * j + 0.081, z)

            iron.blade(
                plate(0.39, 0, 1.42),
                plate(0.81, -0.255, 1.05),
                plate(1.21, 0.145, 1.315),
                plate(0.794, 0.318, 1.083),
                plate(0.856, 0.094, 1.463),
                ["#387e78", "#429487"][k % 2],
                (0, 0, -0.415),
            )
            iron.beam(plate(0.79, -0.13, 1.34), plate(1.215, 0.139, 1.328), 0.042, HONEY, 0.019, 4)
            soul.beam(plate(0.782, -0.126, 1.316), plate(1.055, -0.027, 1.21), 0.035, IVORY, 0.013, 4)

    # The splintered stern's narrow vertical windows shine between iron stays.
    for i in range(4):
        z = 1.374 + i * 0.135
        body.block(0, 0.319, z, 1.042 + i * 0.091, 0.716 + i * 0.036, 0.15, [KEEL, "#713f2b"][i % 2], 0.016)
    for s in (-1, 1):
        for i in range(4):
            y = 0.031 + i * 0.191
            soul.block(s * 0.669, y, 1.609, 0.03, 0.122, 0.151, IVORY, 0.007)
        for i in range(3):
            iron.beam(
                (s * 0.45, 0.02 + i * 0.291, 1.19),
                (s * 0.731, -0.039 + i * 0.357, 1.904),
                0.048,
                COPPER,
                0.051,
                5,
            )
        iron.curved(
            [
                (s * 0.62, -0.172, 1.839),
                (s * 0.704, 0.253, 1.866),
                (s * 0.711, 0.789, 1.94),
                (s * 0.68, 0.951, 2.216),
            ],
            [0.069, 0.055, 0.074, 0.009],
            GOLD,
            6,
            2,
        )
        for x in (0.13, 0.431):
            soul.block(s * x, 0.748, 1.609, 0.177, 0.043, 0.15, IVORY, 0.008)
    for k in range(8):
        bow = -0.292 + 0.149 * cos(k * 4.7)
        x = (k - 3.5) * 0.171
        body.slab(
            [(x - 0.083, bow), (x + 0.083, bow + 0.115), (x + 0.083, 0.781), (x - 0.083, 0.781)],
            1.851,
            1.948,
            tint("#a56648", 0.52 + 0.38 * (k % 3)),
            0.013,
            True,
        )
    for side in (-1, 1):
        for k in range(3):
            x = side * (0.198 + k * 0.153)
            iron.curved(
                [(x, -0.368, 1.283), (x * 1.087, -0.563, 1.489), (x * 1.23, -0.399, 1.636 + 0.07 * k)],
                [0.071, 0.047, 0.014],
                HONEY,
                6,
                2,
            )
        iron.beam((side * 0.079, -0.714, 1.37), (side * 0.559, -0.479, 1.457), 0.038, GOLD, 0.042, 5)
    iron.lathe(0, 0.211, [(0.172, 1.926), (0.151, 1.979), (0.11, 2.036)], HONEY, 8)
    iron.block(0, 0.31, 1.775, 1.39, 0.953, 0.042, GOLD, 0.011)
    # A tilted broken mast above the deck, with an old storm lantern.
    mast = [(0, 0.169, 1.839), (-0.096, 0.299, 2.454), (-0.064, 0.346, 2.726)]
    body.sweep(mast, [0.093, 0.063, 0.024], KEEL, 7)
    iron.beam((-0.38, 0.33, 2.399), (0.415, 0.294, 2.399), 0.038, HONEY, 0.037, 6)
    for x in (-0.51, 0.52):
        body.beam((x, 0.691, 1.875), mast[1], 0.019, COAL, 0.019, 5)
    weather(body, iron)
    rig.bind("Hull", (0, 0, 0.81), rig.body)
    iron.lathe(0.287, 0.306, [(0.04, 1.953), (0.153, 2.066), (0.128, 2.105)], GOLD, 6)
    soul.lathe(0.287, 0.306, [(0.104, 2.087), (0.127, 2.21), (0.092, 2.282)], IVORY, 6)
    iron.lathe(0.287, 0.306, [(0.159, 2.254), (0.032, 2.343), (0.013, 2.41)], GOLD, 6)
    rig.hinge("Lantern", "Hull", (0.287, 0.306, 2.4), (0, 1, 0), lambda t: 0.39 * sin(t * tau + 0.834))
    # Two forked lengths of torn sailcloth.
    for i in (0, 1):
        z = 2.633 - i * 0.116
        body.blade(
            (-0.07, 0.309, z - 0.071),
            (-0.322, 0.478, z - 0.155),
            (-0.72 - 0.151 * i, 0.912, z - 0.133 - 0.151 * i),
            (-0.342, 0.565, z + 0.056),
            (-0.376, 0.574, z - 0.025),
            SHELL,
            (0.062, 0, 0),
        )
    rig.hinge("Pennant", "Hull", (-0.078, 0.316, 2.55), (0, 0, 1), lambda t: 0.182 * sin(t * tau * 2))

    for s in (-1, 1):
        for k in range(3):
            y = k * 0.478 - 0.334
            out = 1.398 - 0.142 * (k - 1) ** 2
            rig.leg(
                str((s, k)),
                (s * 0.712, y, 0.736),
                (s * out, y * 1.42, 0.985),
                (s * (out + 0.094), y * 1.992, 0.079),
                0.5 * ((k + (s > 0)) % 2),
                0.416,
                0.218,
                0.137,
                "#4e2e36",
                ["#a55342", BRINE][k % 2],
            )
        # The crushing claw opens against the fixed lower mandible.
        arm = f"Claw {s}"
        socket = (s * 0.654, -0.421, 0.808)
        body.sweep(
            [socket, (s * 1.154, -0.633, 0.771), (s * 1.176, -0.99, 1.033)], [0.176, 0.219, 0.203], BRINE
        )
        shell(iron, (s * 1.191, -0.74, 0.833), (0.275, 0.273, 0.299), COPPER)
        shell(body, (s * 1.103, -1.069, 1.077), (0.366, 0.465, 0.36), SHELL, 10)
        iron.sweep(
            [(s * 1.363, -0.864, 1.043), (s * 1.426, -1.173, 1.185), (s * 1.294, -1.429, 1.234)],
            [0.111, 0.093, 0.017],
            COPPER,
            6,
        )
        for k in range(3):
            y = -1.22 + k * 0.16
            iron.blade(
                (s * 0.871, y + 0.105, 1.16),
                (s * 0.813, y - 0.032, 1.247),
                (s * 1.189, y - 0.132, 1.407),
                (s * 1.381, y + 0.164, 1.18),
                (s * 1.094, y, 1.426),
                tint(COPPER, 1 - 0.19 * k),
                (0, 0, -0.28),
            )
        mandible = [
            (s * 1.13, -1.276, 1.061),
            (s * 1.114, -1.651, 1.015),
            (s * 0.886, -1.846, 1.088),
            (s * 0.713, -1.912, 1.26),
        ]
        body.curved(mandible[:3], [0.251, 0.179, 0.048], SHELL, 8, 2)
        iron.sweep(mandible[1:], [0.165, 0.114, 0.012], BONE, 7)
        soul.beam((s * 1.342, -1.082, 1.353), (s * 1.243, -1.534, 1.135), 0.052, IVORY, 0.019)
        rig.hinge(arm, "Hull", socket, (1, 0, 0), lambda t, side=s: -0.13 + side * 0.226 * sin(t * tau + 0.4))
        pivot = (s * 1.074, -1.24, 1.131)
        jaw = [pivot, (s * 0.935, -1.45, 1.423), (s * 0.712, -1.646, 1.421), (s * 0.671, -1.889, 1.266)]
        body.curved(jaw[:3], [0.175, 0.139, 0.049], SHELL, 8, 2)
        iron.sweep(jaw[1:], [0.103, 0.093, 0.007], BONE)
        rig.hinge(
            f"Pincer {s}", arm, pivot, (1, 0, 0), lambda t, side=s: -0.54 * max(0, side * cos(t * tau)) ** 2
        )
    rig.export(path)


def wyrm(path):
    """A long kiln dragon. The arms lead the wing tips and the tail lags the shoulders."""
    rig = Rig("#ff6a24", 36, 0.079, 0.068, 3.7)
    scale, bone, fire = rig.flesh, rig.armour, rig.fire
    ash = "#463345"
    basalt = "#271f30"
    bronze = "#ad6136"
    plum = "#67273b"
    shell(scale, (0, 0.092, 0.819), (0.419, 0.82, 0.417), ash, 10)
    shell(scale, (0, -0.295, 1.006), (0.535, 0.589, 0.505), plum, 10)
    shell(bone, (0, -0.413, 0.869), (0.417, 0.391, 0.453), bronze, 9)
    for s in (-1, 1):
        for k in range(5):
            y = -0.65 + k * 0.28
            z = 1.021 - 0.078 * k
            w = 0.55 - 0.037 * k
            # Scalloped overlapping scales leave one bright seam per rib.
            scale.blade(
                (0, y, z + 0.329),
                (s * w, y - 0.013, z + 0.187),
                (s * (w + 0.022), y + 0.337, z + 0.359),
                (s * 0.074, y + 0.507, z + 0.25),
                (s * (w - 0.189), y + 0.131, z + 0.495),
                tint(ash, 1.29 - k * 0.12),
                (0, 0, -0.49),
            )
            fire.beam(
                (s * 0.056, y + 0.084, z + 0.371),
                (s * (w - 0.154), y + 0.009, z + 0.324),
                0.046,
                IVORY,
                0.016,
                4,
            )
        # Hooked feet are tucked up under the wings.
        for k in (0, 1):
            thigh = (s * 0.29, -0.39 + 0.826 * k, 0.798)
            ankle = (s * 0.479, -0.258 + 0.949 * k, 0.51)
            foot = (s * 0.415, -0.415 + 1.127 * k, 0.194)
            scale.sweep([thigh, ankle, foot], [0.146, 0.107, 0.08], ash)
            bone.beam(ankle, (s * 0.552, ankle[1] + 0.179, 0.511), 0.085, bronze, 0.009, 5)
            for j in (-1, 1):
                bone.sweep(
                    [
                        foot,
                        (foot[0] + j * 0.085, foot[1] - 0.095, 0.101),
                        (foot[0] + j * 0.108, foot[1] - 0.215, 0.055),
                    ],
                    [0.059, 0.048, 0.004],
                    BONE,
                    5,
                )
    for k in range(5):
        y, z = -0.624 + k * 0.271, 1.268 - k * 0.065
        bone.sweep(
            [(0, y, z), (0, y + 0.115, z + 0.287), (0, y + 0.382, z + 0.47)], [0.117, 0.093, 0.003], bronze, 5
        )
    # Anchor the inner edge to the ribs. Vertex ranges are bound as each
    # joint finishes so one membrane can stretch across three bones.
    scale.mat.use_backface_culling = False
    roots = {s: scale.vertex((s * 0.212, 0.551, 0.893), plum) for s in (-1, 1)}
    rig.bind("Spine", (0, 0.042, 0.883), rig.body)

    # Broad soot-black snout, swept horns and a hinged jaw with an ember core.
    scale.curved(
        [(0, -0.538, 1.035), (0, -0.856, 1.124), (0, -1.016, 1.389), (0, -1.30, 1.45)],
        [0.363, 0.286, 0.251, 0.287],
        plum,
        9,
        3,
    )
    for s in (-1, 1):
        bone.sweep(
            [(s * 0.273, -0.643, 1.193), (s * 0.198, -0.921, 1.324), (s * 0.244, -1.161, 1.408)],
            [0.087, 0.059, 0.11],
            bronze,
        )
    rig.hinge("Neck", "Spine", (0, -0.569, 1.061), (0, 0, 1), lambda t: 0.147 * sin(t * tau - 0.38))
    shell(scale, (0, -1.306, 1.458), (0.386, 0.424, 0.341), ash, 10)
    scale.sweep(
        [(0, -1.347, 1.539), (0, -1.666, 1.411), (0, -1.962, 1.366), (0, -2.047, 1.323)],
        [0.302, 0.211, 0.179, 0.089],
        basalt,
        8,
    )
    for s in (-1, 1):
        horn = [
            (s * 0.205, -1.336, 1.628),
            (s * 0.446, -1.116, 1.798),
            (s * 0.526, -0.87, 1.838),
            (s * 0.574, -0.649, 2.066),
        ]
        bone.curved(horn, [0.161, 0.107, 0.067, 0.007], BONE, 8, 3)
        bone.beam(horn[0], horn[1], 0.171, bronze, 0.136, 9)
        for k in range(3):
            z = 1.57 - 0.119 * k
            scale.sweep(
                [
                    (s * 0.251, -1.408, z),
                    (s * 0.458, -1.284, z + 0.032),
                    (s * (0.571 + 0.071 * k), -0.94, z + 0.191),
                ],
                [0.118, 0.107, 0.009],
                tint(plum, 1.418 - 0.318 * k),
                6,
            )
        bone.sweep(
            [(s * 0.083, -1.779, 1.529), (s * 0.318, -1.513, 1.689), (s * 0.49, -1.23, 1.731)],
            [0.059, 0.115, 0.018],
            bronze,
        )
        fire.beam((s * 0.139, -1.758, 1.508), (s * 0.34, -1.519, 1.607), 0.044, IVORY, 0.061)
        fire.beam((s * 0.096, -2.018, 1.415), (s * 0.148, -1.913, 1.464), 0.026, IVORY, 0.039)
        for k in range(3):
            y = -1.625 - 0.134 * k
            bone.beam((s * 0.159, y, 1.372), (s * 0.173, y - 0.032, 1.093 + 0.032 * k), 0.069, BONE, 0.004, 5)
    bone.beam((0, -1.643, 1.651), (0, -1.173, 1.981), 0.096, bronze, 0.006)
    rig.hinge("Skull", "Neck", (0, -1.255, 1.369), (1, 0, 0), lambda t: 0.084 * sin(t * tau + 0.74))
    scale.sweep(
        [(0, -1.306, 1.309), (0, -1.59, 1.174), (0, -1.847, 1.148), (0, -2.048, 1.23)],
        [0.227, 0.154, 0.112, 0.039],
        plum,
        7,
    )
    fire.sweep([(0, -1.443, 1.339), (0, -1.619, 1.275), (0, -1.941, 1.232)], [0.173, 0.136, 0.092], IVORY, 6)
    rig.hinge(
        "Jaw",
        "Skull",
        (0, -1.386, 1.306),
        (1, 0, 0),
        lambda t: 0.036 + 0.205 * max(0, sin(t * tau + 0.4)) ** 2,
    )

    for s in (-1, 1):
        arm = f"Arm {s}"
        joint = (s * 0.334, -0.309, 1.131)
        elbow = (s * 0.886, -0.412, 1.253)
        wrist = (s * 1.29, -0.91, 1.474)
        scale.sweep([joint, elbow, wrist], [0.198, 0.129, 0.105], ash, 8)
        fire.sweep(
            [(x, y - 0.076, z + 0.113) for x, y, z in (joint, elbow, wrist)], [0.039, 0.042, 0.017], IVORY, 4
        )
        bone.curved(
            [wrist, (s * 1.245, -1.179, 1.481), (s * 1.157, -1.29, 1.277)], [0.111, 0.061, 0.009], BONE, 6, 2
        )
        inside = scale.ring([joint, elbow, wrist], plum)
        rig.hinge(arm, "Spine", joint, (0, 1, 0), lambda t, side=s: side * (-0.387 + 0.695 * sin(t * tau)))
        edge = [
            (s * 2.634, -0.32, 1.582),
            (s * 2.338, 0.458, 1.309),
            (s * 1.956, 0.985, 1.11),
            (s * 1.427, 1.298, 0.981),
            (s * 0.918, 1.034, 0.829),
            (s * 0.65, 0.346, 1.08),
        ]
        end = scale.vertex(edge[-1], plum)
        for j, a in enumerate(inside):
            f = (roots[s] if j == 0 else inside[j - 1], a, end)
            scale.faces.append(f if s > 0 else f[::-1])
        # Pleated red membrane stretched between separate, dark finger bones.
        for k, (a, b) in enumerate(zip(edge, edge[1:])):
            tip = Vector(a)
            corner = Vector(b)
            h = Vector(wrist)
            notch = tip.lerp(corner, 0.51).lerp(h, 0.203)
            bow = (tip + corner + h) / 3 + Vector((0, 0, 0.168))
            col = ["#dc4a26", "#bc2930", "#b32938", "#902534", "#762538"][k]
            fan = [
                scale.vertex(p, tint(col, w))
                for p, w in zip((h, tip, notch, corner), (0.69, 0.51, 1.153, 0.61))
            ]
            centre = scale.vertex(bow, tint(col, 1.49))
            for j in range(4):
                f = (fan[j - 1], fan[j], centre)
                scale.faces.append(f if s > 0 else f[::-1])
            scale.beam(wrist, tip, 0.075, basalt, 0.031, 5)
            bone.beam(tip.lerp(h, 0.16), tip.lerp(h, -0.103), 0.054, bronze, 0.008, 5)
            fire.beam(h.lerp(bow, 0.38), h.lerp(bow, 0.67), 0.021, IVORY, 0.008, 4)
        scale.beam(wrist, edge[-1], 0.052, basalt, 0.024, 5)
        bone.sweep([wrist, (s * 1.834, -0.769, 1.603), edge[0]], [0.116, 0.092, 0.014], bronze, 6)
        rig.hinge(f"Fan {s}", arm, wrist, (0, 1, 0), lambda t, side=s: side * (0.197 - 0.394 * cos(t * tau)))
    points = [
        (0, 0.482, 0.787),
        (0, 0.943, 0.711),
        (0, 1.317, 0.765),
        (0, 1.748, 0.907),
        (0, 2.091, 0.811),
        (0, 2.437, 0.61),
        (0, 2.772, 0.593),
    ]
    parent = "Spine"
    for k, (a, b) in enumerate(zip(points, points[1:])):
        r = 0.25 - k * 0.032
        scale.beam(a, b, r, plum, r - 0.023, 8)
        bone.sweep(
            [a, (0, a[1] + 0.107, a[2] + r), (0, b[1] + 0.043, b[2] + r + 0.131)],
            [r * 0.54, r * 0.452, 0.006],
            bronze,
            6,
        )
        for s in (-1, 1):
            fire.beam(
                (s * r * 0.69, a[1], a[2] + 0.04), (s * r * 0.843, b[1], b[2] + 0.05), 0.018, IVORY, 0.029, 4
            )
        if k == len(points) - 2:
            scale.blade(
                a,
                (-0.192, b[1], b[2]),
                (0, b[1] + 0.29, b[2] + 0.111),
                (0.192, b[1], b[2]),
                (0, b[1], b[2] + 0.125),
                bronze,
                (0, 0, -0.222),
            )
        tag = f"Tail {k}"
        rig.hinge(tag, parent, a, (0, 0, 1), lambda t, j=k: 0.217 * sin(t * tau - j * 0.64 + 0.7))
        parent = tag
    rig.export(path)
