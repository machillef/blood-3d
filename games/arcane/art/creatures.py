"""Denizens of the breach. Bake their gaits into compact, skinned glTF clips."""

import math
from math import cos, sin, tau

import bpy
from mathutils import Quaternion, Vector

from craft import Batch, radial, tint, weather
from courts import grain
from materials import clear_scene, export_glb, mat_simple_gloss
from relics import GOLD, HONEY, IVORY, SLATE, STEEL, alloy, jewel

O = Vector((0, 0, 0))
DARK = "#302636"
BONE = "#edc28f"
COAL = "#261c2a"


def shell(batch, center, radii, colour, sides=8):
    """Interlocking faceted shields with a darker underside."""
    x, y, z = center
    w, d, h = radii
    previous = None
    for r, high, value in [(0.47, -0.93, 0.44), (0.96, -0.32, 0.77), (1, 0.27, 1.0), (0.59, 0.87, 1.24)]:
        rim = batch.ring(
            [
                (x + r * w * cos(tau * i / sides), y + r * d * sin(tau * i / sides), z + h * high)
                for i in range(sides)
            ],
            tint(colour, value),
        )
        if previous is None:
            batch.faces.append(rim[::-1])
        else:
            batch.join(previous, rim)
        previous = rim
    batch.faces.append(previous)


class Rig:
    """Each piece belongs to one rigid bone. Join pieces by material before export."""

    def __init__(self, eye, period, bounce, roll, glow=4.9, *, core=None):
        clear_scene()
        self.flesh = Batch("Hide", grain("Hide", 13, 128), 1.39)
        self.armour = Batch("Scutes", alloy(), 1.12)
        if core:
            self.fire = Batch("Eyes", jewel("Soul", core, eye, glow), 1.31)
        else:
            self.fire = Batch("Eyes", mat_simple_gloss("Soul", eye, 0.22, 0.18, eye, glow))
        self.period = period
        self.groups = {p: [] for p in [self.flesh, self.armour, self.fire]}
        self.poses = {}
        self.bounce = bounce
        self.roll = roll

    def bind(self, name, joint, motion):
        for mesh, ranges in self.groups.items():
            start = ranges[-1][2] if ranges else 0
            if len(mesh.points) > start:
                ranges.append((name, start, len(mesh.points)))
        self.poses[name] = (Vector(joint), motion)

    def hinge(self, name, parent, joint, axis, turn):
        """Bake the parent rotation into a child pivot in armature space."""
        point, pose = self.poses[parent]
        arm = Vector(joint) - point

        def bend(t):
            offset, rotation = pose(t)
            return offset + (rotation @ arm - arm), rotation @ Quaternion(axis, turn(t))

        self.bind(name, joint, bend)

    def body(self, t):
        return Vector((self.roll * 0.53 * sin(t * tau), 0, self.bounce * (1 + cos(t * 2 * tau)))), Quaternion(
            (0, 1, 0), self.roll * sin(t * tau)
        )

    def leg(self, tag, hip, knee, foot, phase, stride, lift, width, colour, plate, *, greaves=False):
        hip, knee, foot = Vector(hip), Vector(knee), Vector(foot)
        upper, lower = knee - hip, foot - knee

        # Walking rigs bind the torso first. The hip follows its roll.
        pivot, motion = next(iter(self.poses.values()))

        def plant(t):
            # Match road speed while planted. The swing starts and ends
            # with the same velocity, so the toes roll without a kick.
            u = (t + phase) % 1
            swing = max(0, u * 2 - 1)
            slide = 2 * u - 0.5 - 2 * swing * swing * (3 - 2 * swing)
            rise = sin(math.pi * swing)
            return Vector((0, stride * slide, lift * rise * rise)), Quaternion(
                (1, 0, 0), 0.35 * rise * cos(math.pi * swing)
            )

        def bend(t):
            offset, rotation = motion(t)
            shoe = foot + plant(t)[0]
            joint = pivot + offset + (rotation @ (hip - pivot))
            target = shoe - joint
            d = target.length
            if not abs(upper.length - lower.length) < d < upper.length + lower.length:
                raise ValueError(f"{tag} cannot plant its foot at phase {t:.3f}")
            along = target.normalized()
            pole = (upper - along * upper.dot(along)).normalized()
            k = (upper.length_squared - lower.length_squared + d * d) / (2 * d)
            bend = joint + k * along + math.sqrt(max(0, upper.length_squared - k * k)) * pole
            return joint, bend, shoe

        def thigh(t):
            start, mid, _ = bend(t)
            return start - hip, upper.rotation_difference(mid - start)

        def shank(t):
            _, mid, end = bend(t)
            return mid - knee, lower.rotation_difference(end - mid)

        self.flesh.beam(hip, knee, width, colour, width * 0.71, 5)
        self.armour.beam(hip + upper * 0.17, knee + upper * 0.06, width * 1.28, plate, width * 0.97, 5)
        self.bind(tag + " upper", hip, thigh)
        self.flesh.beam(knee, foot, width * 0.91, colour, width * 0.387, 5)
        self.armour.beam(knee + lower * 0.06, knee + lower * 0.54, width * 1.08, plate, width * 0.64, 5)
        if greaves:
            # Riveted poleyn, flared cuff and two weight-bearing talons.
            sign = 1 if knee.x > 0 else -1
            pin = Vector((sign * width, 0, 0))
            self.armour.beam(knee, knee + pin * 0.94, width * 0.98, SLATE, width * 0.84, 8)
            self.armour.beam(knee + pin * 0.87, knee + pin, width * 0.79, GOLD, width * 0.59, 8)
            self.armour.beam(knee + pin, knee + pin * 1.11, width * 0.44, COAL, width * 0.32)
            self.armour.beam(knee + lower * 0.61, knee + lower * 0.82, width * 0.72, plate, width * 0.82, 8)
        self.bind(tag + " lower", knee, shank)
        if greaves:
            self.armour.beam(
                foot + Vector((0, 0, 0.005)), foot + Vector((0, 0, 0.096)), 0.157, SLATE, 0.124, 7
            )
            for side in (-1, 1):
                toe = foot + Vector((side * 0.068, -0.042, -0.009))
                self.flesh.sweep(
                    [toe, toe + Vector((0, -0.106, 0.01)), toe + Vector((side * 0.026, -0.24, -0.093))],
                    [0.103, 0.099, 0.013],
                    BONE,
                    5,
                )
        else:
            self.armour.beam(
                foot + Vector((0, 0, width * 0.42)),
                foot + Vector((0, -width * 1.49, -foot.z + 0.012)),
                width * 0.61,
                BONE,
                0.003,
                5,
            )
        self.bind(tag + " toes", foot, plant)

    def export(self, path):
        scene = bpy.context.scene
        scene.render.fps = 30
        scene.frame_start = 1
        scene.frame_end = self.period + 1
        parts = []
        for batch, groups in self.groups.items():
            obj = batch.object(polish=0.73 if batch is self.flesh else 0.64 if batch is self.armour else 0)
            if obj is None:
                continue
            parts.append(obj)
            for name, start, end in groups:
                obj.vertex_groups.new(name=name).add(list(range(start, end)), 1.0, "REPLACE")
            obj.select_set(True)
        bpy.context.view_layer.objects.active = parts[0]
        bpy.ops.object.join()
        obj = parts[0]
        obj.name = "Body"
        rig = bpy.data.objects.new("Gait", bpy.data.armatures.new("Gait"))
        scene.collection.objects.link(rig)
        bpy.context.view_layer.objects.active = rig
        bpy.ops.object.mode_set(mode="EDIT")
        for name, (point, _) in self.poses.items():
            b = rig.data.edit_bones.new(name)
            b.head, b.tail = point, point + Vector((0, 0.13, 0))
        bpy.ops.object.mode_set(mode="OBJECT")
        obj.parent = rig
        obj.modifiers.new(name="Gait", type="ARMATURE").object = rig
        for name, (_, motion) in self.poses.items():
            b = rig.pose.bones[name]
            b.rotation_mode = "QUATERNION"
            for frame in range(self.period + 1):
                offset, rotation = motion(frame / self.period)
                b.location, b.rotation_quaternion = offset, rotation
                b.keyframe_insert("location", frame=frame + 1)
                b.keyframe_insert("rotation_quaternion", frame=frame + 1)
        scene.frame_set(1)
        export_glb(path, skin=True)


def skitter(path):
    """An oil-green scarab, hot eyes and a row of barbed dorsal plates."""
    rig = Rig("#ff7532", 12, 0.028, 0.045)
    body, plate, eye = rig.flesh, rig.armour, rig.fire
    shell(body, (0, 0.034, 0.39), (0.359, 0.496, 0.296), DARK)
    shell(body, (0, -0.347, 0.439), (0.279, 0.226, 0.215), "#324647")
    for sign in (-1, 1):
        for k in range(3):
            y = 0.269 - k * 0.198
            edge = sign * (0.35 - 0.017 * k)
            plate.blade(
                (0, y - 0.147, 0.627),
                (0, y + 0.265, 0.578),
                (edge, y + 0.09, 0.457),
                (edge, y - 0.17, 0.482),
                (sign * 0.164, y, 0.729 - 0.024 * k),
                ["#398479", "#4fa591", "#66bd9c"][k],
                (0, 0, -0.294),
            )
        body.sweep(
            [(sign * 0.102, -0.428, 0.426), (sign * 0.232, -0.523, 0.31), (sign * 0.129, -0.687, 0.396)],
            [0.105, 0.058, 0.007],
            BONE,
            5,
        )
        plate.sweep(
            [(sign * 0.185, -0.203, 0.531), (sign * 0.352, -0.127, 0.678), (sign * 0.374, 0.06, 0.924)],
            [0.095, 0.071, 0.006],
            GOLD,
            5,
        )
        eye.beam((sign * 0.057, -0.572, 0.487), (sign * 0.218, -0.473, 0.546), 0.054, IVORY, 0.031, 5)
    eye.beam((0, -0.245, 0.681), (0, 0.396, 0.628), 0.044, IVORY, 0.022, 4)
    rig.bind("Carapace", (0, 0, 0.38), rig.body)
    for sign in (-1, 1):
        for k in range(3):
            y = (k - 1) * 0.24
            rig.leg(
                str((sign, k)),
                (sign * 0.213, y, 0.38),
                (sign * 0.499, y * 1.33, 0.436),
                (sign * 0.521, y * 1.5, 0.043),
                0.5 * (k + (sign == 1)),
                0.4,
                0.138,
                0.087,
                DARK,
                "#449289",
            )
    rig.export(path)


def brood(path, young=False):
    """A violet brood beetle and the amber-striped runners carried between its wings."""
    # One stance is half a clip. Distances are model space before the game scales each breed.
    rig = Rig(
        "#ffae27",
        10 if young else 18,
        0.023 if young else 0.039,
        0.094 if young else 0.064,
        3.3,
        core=None if young else "#b3280a",
    )
    hide, chitin, light = rig.flesh, rig.armour, rig.fire
    shell(hide, (0, 0.095, 0.381), (0.321 if young else 0.422, 0.51, 0.247), COAL, 9)
    shell(chitin, (0, -0.367, 0.424), (0.285, 0.233, 0.206), "#795078")
    for s in (-1, 1):
        # A short, hooked pincer and paired feelers swept back along the casque.
        hide.curved(
            [
                (s * 0.165, -0.449, 0.434),
                (s * 0.249, -0.583, 0.318),
                (s * 0.248, -0.716, 0.307),
                (s * 0.137, -0.835, 0.418),
                (s * 0.071, -0.838, 0.498),
            ],
            [0.098, 0.079, 0.063, 0.038, 0.004],
            BONE,
            6,
            2,
        )
        chitin.sweep(
            [
                (s * 0.107, -0.533, 0.498),
                (s * 0.235, -0.511, 0.591),
                (s * 0.338, -0.371, 0.631),
                (s * 0.371, -0.195, 0.815),
            ],
            [0.044, 0.085, 0.063, 0.003],
            GOLD,
            5,
        )
        # The smaller lenses sit back from the pale forward pair.
        for k in range(2):
            x, y, z = s * (0.118 + 0.105 * k), -0.576 + 0.047 * k, 0.442 + 0.043 * k
            shell(hide, (x, y, z), (0.104 - 0.03 * k, 0.063, 0.086 - 0.019 * k), COAL, 6)
            shell(light, (x, y - 0.043, z), (0.073 - 0.032 * k, 0.04, 0.051 - 0.021 * k), IVORY, 6)
    chitin.blade(
        (0, -0.679, 0.322),
        (-0.094, -0.555, 0.536),
        (0, -0.336, 0.693),
        (0.094, -0.555, 0.536),
        (0, -0.601, 0.571),
        HONEY,
        (0, 0.116, -0.158),
    )
    if young:
        # The glowing segments repeat the colour of the parent's three eggs.
        for k in range(3):
            y = 0.012 + 0.192 * k
            shell(chitin, (0, y, 0.56 - 0.03 * k), (0.332 - 0.035 * k, 0.212, 0.202), "#ae5432", 7)
            light.sweep(
                [
                    (-0.271 + 0.029 * k, y, 0.548),
                    (0, y - 0.092, 0.762 - 0.029 * k),
                    (0.271 - 0.029 * k, y, 0.548),
                ],
                [0.026, 0.071, 0.037],
                IVORY,
                5,
            )
    else:
        # A copper head shield splits into two long prongs.
        for s in (-1, 1):
            chitin.blade(
                (s * 0.022, -0.602, 0.456),
                (s * 0.017, -0.473, 0.64),
                (s * 0.234, -0.174, 0.803),
                (s * 0.294, -0.328, 0.488),
                (s * 0.15, -0.43, 0.663),
                GOLD,
                (0, 0, -0.227),
            )
        shell(hide, (0, 0.158, 0.568), (0.4, 0.464, 0.248), "#7b364e", 10)
        for j in range(2):
            y = 0.178 + 0.287 * j
            chitin.sweep(
                [(-0.434, y, 0.508), (0, y + 0.16, 0.743), (0.434, y, 0.508)],
                [0.071, 0.093, 0.071],
                "#47304b",
            )
    weather(hide, chitin)
    rig.bind("Thorax", (0, 0, 0.424), rig.body)
    if young:
        hide.sweep(
            [(0, 0.358, 0.421), (0, 0.68, 0.413), (0, 0.891, 0.681)], [0.154, 0.08, 0.008], "#6e2746", 6
        )
        rig.hinge("Tail", "Thorax", (0, 0.354, 0.403), (0, 0, 1), lambda t: 0.39 * sin(t * tau))
    else:
        # Each pivot marks the centre of a golden sac for the game's release arc.
        for i, (x, y, z) in enumerate(((0, -0.141, 0.794), (-0.175, 0.19, 0.844), (0.175, 0.19, 0.844))):
            chitin.lathe(x, y, [(0.111, z - 0.155), (0.187, z - 0.086), (0.179, z - 0.034)], HONEY, 8)
            shell(light, (x, y, z), (0.156, 0.183, 0.209), IVORY)
            rig.hinge(f"Cradle {i}", "Thorax", (x, y, z), (0, 1, 0), lambda t: 0)
        for s in (-1, 1):
            # Three overlapping fans catch a narrow highlight at each wing edge.
            for k in range(3):
                y = k * 0.214 - 0.285
                x = s * (0.525 - 0.039 * k)
                base = (s * 0.235, y - 0.139, 0.448)
                rim = (s * 0.421, y - 0.053, 0.747)
                tip = (x, y + 0.347, 0.931 - 0.042 * k)
                chitin.blade(
                    base,
                    rim,
                    tip,
                    (x, y + 0.205, 0.346),
                    (x, y + 0.088, 0.66),
                    ["#ab5c93", "#7d4483", "#573559"][k],
                    (-s * 0.227, 0, -0.12),
                )
                chitin.sweep([base, rim, tip], [0.058, 0.037, 0.007], GOLD, 5)
                light.beam((x, y + 0.024, 0.637), (x, y + 0.163, 0.774), 0.035, IVORY, 0.008, 4)
            rig.hinge(
                "Right" if s > 0 else "Left",
                "Thorax",
                (s * 0.279, -0.164, 0.431),
                (0, 1, 0),
                lambda t, sign=s: sign * (0.095 + 0.087 * sin(2 * t * tau)),
            )
    for s in (-1, 1):
        for k in range(3):
            y = (k - 1) * 0.268
            breadth = 0.397 if young else 0.548
            rig.leg(
                str((s, k)),
                (s * 0.224, y, 0.414),
                (s * breadth, y * 1.41, 0.551),
                (s * (breadth + 0.065), y * 1.646, 0.058),
                0.5 * (k + (s > 0)),
                0.708 if young else 0.381,
                0.176,
                0.079 if young else 0.096,
                COAL,
                "#b76933" if young else "#955583",
            )
    rig.export(path)


def hound(path):
    """A low silhouette, a red hackle and a whip tail distinguish the runners."""
    rig = Rig("#ff6021", 12, 0.057, 0.075)
    hide, plate, fire = rig.flesh, rig.armour, rig.fire
    shell(hide, (0, 0.19, 0.532), (0.24, 0.475, 0.231), "#593138")
    shell(hide, (0, -0.168, 0.621), (0.324, 0.414, 0.371), "#803636")
    shell(plate, (0, -0.219, 0.751), (0.313, 0.319, 0.267), "#bd5242")
    shell(hide, (0, -0.499, 0.687), (0.259, 0.338, 0.211), "#783d37", 7)
    # Split muzzle and scalloped mane.
    hide.sweep([(0, -0.53, 0.68), (0, -0.786, 0.57), (0, -0.905, 0.582)], [0.202, 0.132, 0.093], COAL)
    fire.beam((0, -0.676, 0.471), (0, -0.882, 0.518), 0.073, IVORY, 0.067, 6)
    for side in (-1, 1):
        s = side
        plate.sweep(
            [(s * 0.13, -0.557, 0.734), (s * 0.259, -0.368, 0.893), (s * 0.25, -0.193, 1.16)],
            [0.116, 0.08, 0.004],
            "#b54239",
            5,
        )
        plate.sweep(
            [(s * 0.197, -0.477, 0.649), (s * 0.296, -0.589, 0.544), (s * 0.246, -0.771, 0.378)],
            [0.096, 0.048, 0.007],
            BONE,
        )
        fire.beam((s * 0.218, -0.546, 0.771), (s * 0.12, -0.792, 0.644), 0.053, IVORY, 0.023, 5)
        for k in range(3):
            y = -0.29 + k * 0.23
            h = 0.829 - 0.091 * k
            hide.sweep(
                [(s * 0.129, y, h), (s * 0.237, y + 0.156, h + 0.123), (s * 0.31, y + 0.422, h + 0.317)],
                [0.133, 0.128, 0.007],
                ["#cf4631", "#ad3435", "#87353d"][k],
                5,
            )
            plate.beam((s * 0.236, y - 0.09, h), (s * 0.28, y + 0.13, h + 0.108), 0.044, GOLD, 0.007, 4)
        for j in (-1, 1):
            plate.beam(
                (s * (0.192 + j * 0.039), -0.719, 0.537),
                (s * (0.173 + j * 0.039), -0.748, 0.358),
                0.042,
                BONE,
                0.004,
                4,
            )
    fire.sweep([(0, -0.216, 0.925), (0, 0.054, 0.878), (0, 0.414, 0.889)], [0.035, 0.054, 0.004], IVORY)
    rig.bind("Mane", (0, 0, 0.54), rig.body)
    hide.sweep(
        [(0, 0.456, 0.567), (0, 0.795, 0.677), (0, 0.998, 0.94), (0, 1.176, 1.001)],
        [0.087, 0.131, 0.091, 0.005],
        "#962431",
    )
    fire.sweep([(0, 0.782, 0.756), (0, 0.947, 0.993), (0, 1.181, 1.03)], [0.032, 0.071, 0.007], IVORY)
    rig.bind("Tail", (0, 0.46, 0.56), lambda t: (rig.body(t)[0], Quaternion((0, 0, 1), 0.45 * sin(t * tau))))
    for side in (-1, 1):
        for pair in (-1, 1):
            y = pair * 0.347
            rig.leg(
                str((side, pair)),
                (side * 0.186, y, 0.539),
                (side * 0.364, y - 0.232, 0.318),
                (side * 0.265, y + 0.053, 0.051),
                0.5 * (side == pair),
                0.682,
                0.204,
                0.136 if pair < 0 else 0.106,
                DARK,
                "#a34533",
            )
    rig.export(path)


def wing(path):
    """Finger bones and webbing are one rigid fan on each side of a small torso."""
    rig = Rig("#ff625f", 17, 0.026, 0.043)
    hide, plate, ember = rig.flesh, rig.armour, rig.fire
    hide.mat.use_backface_culling = False
    shell(hide, (0, 0.063, 0.33), (0.184, 0.461, 0.212), DARK)
    shell(plate, (0, -0.212, 0.388), (0.235, 0.27, 0.189), "#74466c")
    hide.sweep([(0, 0.239, 0.37), (0, 0.561, 0.319), (0, 0.877, 0.456)], [0.133, 0.079, 0.006], DARK, 5)
    for s in (-1, 1):
        plate.beam((s * 0.112, -0.123, 0.47), (s * 0.189, 0.084, 0.81), 0.097, BONE, 0.004, 5)
        ember.beam((s * 0.071, -0.497, 0.392), (s * 0.218, -0.318, 0.464), 0.036, IVORY, 0.042)
        hide.beam((s * 0.076, 0.163, 0.243), (s * 0.258, 0.36, 0.041), 0.064, DARK, 0.004)
    rig.bind("Breast", (0, 0, 0.33), rig.body)
    for s in (-1, 1):
        joint = (s * 0.112, -0.125, 0.398)
        thumb, knuckle = (s * 0.546, -0.429, 0.61), (s * 0.862, -0.348, 0.661)
        fingers = [
            (s * 1.292, -0.065, 0.54),
            (s * 0.994, 0.27, 0.297),
            (s * 0.768, 0.513, 0.276),
            (s * 0.447, 0.556, 0.209),
            (s * 0.109, 0.294, 0.235),
        ]
        for i, (l, r) in enumerate(zip(fingers, fingers[1:])):
            mid = tuple((a + b) * 0.41 + 0.18 * c for a, b, c in zip(l, r, thumb))
            # Cambered web with a concave trailing edge.
            c = Vector(thumb).lerp(Vector(mid), 0.56) + Vector((0, 0, 0.094))
            col = ["#ab344e", "#d34654", "#a92a45", "#80263d"][i]
            pts = [thumb, l, mid, r]
            face = hide.ring(pts, col)
            centre = hide.vertex(c, tint(col, 1.44))
            for n in range(4):
                tri = (face[n - 1], face[n], centre)
                hide.faces.append(tri if s > 0 else tri[::-1])
            hide.beam(thumb, l, 0.049, DARK, 0.014, 5)
        hide.faces.append(
            hide.ring([joint, thumb, fingers[-1]] if s > 0 else [joint, fingers[-1], thumb], "#ad334d")
        )
        hide.faces.append(
            hide.ring([thumb, knuckle, fingers[0]] if s > 0 else [thumb, fingers[0], knuckle], DARK)
        )
        plate.sweep([joint, thumb, knuckle, fingers[0]], [0.095, 0.078, 0.06, 0.005], "#754359", 5)
        plate.beam(thumb, (s * 0.583, -0.649, 0.72), 0.064, BONE, 0.004, 5)
        ember.sweep([joint, thumb, knuckle], [0.021, 0.032, 0.007], IVORY, 4)

        def flap(t, sign=s):
            a = -0.17 - 0.89 * sin(tau * t) + 0.16 * sin(2 * tau * t)
            return rig.body(t)[0], Quaternion((0, 1, 0), sign * a)

        rig.bind(f"Wing {s}", joint, flap)
    rig.export(path)


def bastion(path, king=False):
    """A walking furnace and its crowned, horned master. Both lead with the tusks."""
    rig = Rig(
        "#ff4821" if king else "#ffb12c",
        36 if king else 26,
        0.054,
        0.075,
        4.35,
        core="#ca0c07" if king else "#bb3102",
    )
    stone, plate, fire = rig.flesh, rig.armour, rig.fire
    slate = "#322c42" if king else "#546170"
    trim = "#d88f40" if king else "#be7940"
    shell(stone, (0, 0.014, 0.823), (0.512, 0.662, 0.446), SLATE)
    shell(stone, (0, 0.125, 1.035), (0.55, 0.659, 0.519), COAL, 10)
    for s in (-1, 1):
        # Backswept pauldrons, with a worn gold hem and a strip of heat between them.
        for i in range(3):
            y = -0.394 + i * 0.363
            z = 1.356 - i * 0.061
            stone.blade(
                (s * 0.242, y - 0.054, z - 0.315),
                (s * 0.648, y - 0.174, z - 0.274),
                (s * (0.807 - 0.082 * i), y + 0.19, z + 0.163),
                (s * 0.219, y + 0.352, z + 0.054),
                (s * 0.493, y, z + 0.136),
                tint(slate, 1.15 - i * 0.15),
                (0, 0, -0.495),
            )
            edge = [
                (s * 0.65, y - 0.163, z - 0.268),
                (s * 0.574, y - 0.054, z + 0.027),
                (s * 0.491, y, z + 0.151),
                (s * 0.272, y + 0.175, z + 0.076),
            ]
            plate.sweep(edge, [0.039, 0.061, 0.045, 0.015], trim, 5)
            fire.beam(
                (s * 0.383, y - 0.016, z + 0.045), (s * 0.618, y + 0.065, z + 0.111), 0.061, IVORY, 0.037, 5
            )
            plate.beam(
                (s * 0.607, y + 0.071, z - 0.125),
                (s * (0.81 - 0.082 * i), y + 0.197, z + 0.195),
                0.121,
                SLATE,
                0.006,
                6,
            )
    if king:
        # A hollow iron throne, cracked into a ring of upturned fangs.
        stone.lathe(0, 0.12, [(0.494, 1.285), (0.553, 1.502), (0.448, 1.755), (0.339, 1.784)], "#372734", 12)
        plate.lathe(0, 0.12, [(0.558, 1.494), (0.553, 1.556), (0.441, 1.593)], trim, 12)
        fire.lathe(0, 0.12, [(0.499, 1.511), (0.521, 1.623), (0.302, 1.669)], IVORY, 12)
        plate.lathe(
            0, 0.12, [(0.452, 1.731), (0.447, 1.792), (0.323, 1.817), (0.254, 1.762)], GOLD, 12, caps=False
        )
    else:
        # A cast iron spine holds four ribs across a glowing firebox.
        shell(fire, (0, 0.135, 1.474), (0.37, 0.546, 0.284), IVORY, 12)
        for i in range(4):
            y = 0.135 + (i - 1.5) * 0.223
            h = 1.776 - (0.127 if i in (0, 3) else 0.006)
            rim = [
                (-0.432, y + 0.074, 1.274),
                (-0.358, y, 1.486),
                (-0.226, y - 0.031, h - 0.035),
                (0, y - 0.038, h),
                (0.226, y - 0.031, h - 0.035),
                (0.358, y, 1.486),
                (0.432, y + 0.074, 1.274),
            ]
            plate.sweep(rim, [0.091, 0.099, 0.075, 0.082, 0.075, 0.099, 0.091], SLATE, 7)
            plate.sweep([(x, v - 0.054, z + 0.039) for x, v, z in rim[1:-1]], 0.024, trim, 5)
        plate.sweep(
            [
                (0, -0.44, 1.302),
                (0, -0.24, 1.674),
                (0, -0.006, 1.832),
                (0, 0.29, 1.83),
                (0, 0.54, 1.664),
                (0, 0.77, 1.147),
            ],
            [0.104, 0.117, 0.077, 0.094, 0.118, 0.119],
            trim,
            7,
        )
    weather(stone, plate)
    rig.bind("Mantle", (0, 0, 0.794), rig.body)

    # The snout nods independently. The split visor sits deep in the skull.
    shell(plate, (0, -0.552, 0.989), (0.443, 0.385, 0.366), slate, 10)
    shell(stone, (0, -0.78, 0.793), (0.329, 0.299, 0.273), COAL, 10)
    plate.blade(
        (0, -0.437, 1.366),
        (-0.246, -0.703, 1.264),
        (0, -1.035, 0.802),
        (0.246, -0.703, 1.264),
        (0, -0.853, 1.306),
        trim,
        (0, 0.116, -0.338),
    )
    for s in (-1, 1):
        fire.sweep(
            [(s * 0.098, -0.991, 0.982), (s * 0.265, -0.921, 1.037), (s * 0.394, -0.767, 1.17)],
            [0.019, 0.071, 0.006],
            IVORY,
            6,
        )
        plate.sweep(
            [(s * 0.043, -0.925, 1.057), (s * 0.275, -0.862, 1.159), (s * 0.435, -0.681, 1.287)],
            [0.06, 0.13, 0.028],
            slate,
            7,
        )
        for i in range(3):
            x = s * (0.061 + 0.086 * i)
            y = -1.079 + 0.032 * i * i
            plate.beam((x, y, 0.726), (x, y + 0.042, 0.922 + 0.021 * i), 0.043, trim, 0.029, 5)
        tusk = [
            (s * 0.251, -0.765, 0.642),
            (s * 0.439, -0.952, 0.677),
            (s * 0.51, -1.058, 0.806),
            (s * 0.473, -1.145, 1.029),
            (s * 0.379, -1.173, 1.154),
        ]
        stone.curved(tusk, [0.139, 0.112, 0.083, 0.042, 0.005], BONE, 7, 2)
        plate.beam(tusk[0], tusk[1], 0.16, trim, 0.14, 8)
        if king:
            horn = [
                (s * 0.281, -0.531, 1.136),
                (s * 0.618, -0.614, 1.416),
                (s * 0.827, -0.437, 1.674),
                (s * 0.869, -0.098, 1.863),
                (s * 0.726, 0.281, 2.017),
            ]
            stone.curved(horn, [0.259, 0.211, 0.143, 0.075, 0.008], "#322135", 9, 3)
            plate.sweep(
                [(x, y - 0.081, z + 0.063) for x, y, z in horn], [0.178, 0.136, 0.059, 0.037, 0.004], trim, 6
            )
            fire.sweep(
                [(s * 0.419, -0.788, 1.374), (s * 0.65, -0.778, 1.502), (s * 0.828, -0.532, 1.753)],
                [0.032, 0.033, 0.003],
                IVORY,
                5,
            )
        else:
            stone.sweep(
                [(s * 0.219, -0.55, 1.183), (s * 0.395, -0.42, 1.41), (s * 0.527, -0.172, 1.635)],
                [0.172, 0.109, 0.008],
                slate,
            )
    rig.hinge(
        "Ram", "Mantle", (0, -0.24, 1.011), (1, 0, 0), lambda t: -0.046 + 0.093 * sin(2 * t * tau + 0.72)
    )
    if king:
        for s in (-1, 1):
            # A layered oxblood mantle hangs behind the shoulder plates.
            for i in range(4):
                y = 0.159 * i + 0.215
                stone.blade(
                    (s * 0.252, y, 1.338),
                    (s * 0.579, y - 0.087, 1.123),
                    (s * (0.695 - i * 0.082), y + 0.61, 0.336 + 0.079 * i),
                    (s * 0.149, y + 0.472, 1.028),
                    (s * 0.53, y + 0.285, 0.972),
                    ("#9d273c", "#6d1829")[i % 2],
                    (0, 0, -0.105),
                )
                plate.beam(
                    (s * 0.556, y - 0.017, 1.139),
                    (s * (0.695 - i * 0.082), y + 0.61, 0.328 + 0.079 * i),
                    0.025,
                    trim,
                    0.009,
                    5,
                )
            rig.hinge(
                f"Mantle {s}",
                "Mantle",
                (s * 0.42, 0.19, 1.351),
                (1, 0, 0),
                lambda t, side=s: 0.049 + 0.117 * sin(2 * t * tau + 0.63 * side),
            )
        # The broken crown floats off the pedestal. Look through to its caged soul.
        fire.lathe(0, 0.12, [(0.022, 1.796), (0.17, 2.015), (0.118, 2.164), (0.01, 2.35)], IVORY, 7)
        for k in range(8):
            a = k * tau / 8
            tip = 2.476 if k % 2 == 0 else 2.257
            points = [radial(0, 0.12, r, a, z) for r, z in [(0.379, 1.839), (0.472, 2.038), (0.56, tip)]]
            plate.sweep(points, [0.078, 0.112, 0.009], GOLD, 7)
            plate.blade(
                points[0],
                radial(0, 0.12, 0.436, a - 0.36, 2.013),
                points[2],
                radial(0, 0.12, 0.436, a + 0.36, 2.013),
                radial(0, 0.12, 0.577, a, 2.051),
                trim,
                (-0.228 * cos(a), -0.228 * sin(a), 0),
            )
            fire.beam(
                radial(0, 0.12, 0.524, a, 1.961), radial(0, 0.12, 0.605, a, 2.131), 0.028, IVORY, 0.009, 5
            )
        plate.sweep([radial(0, 0.12, 0.443, k * tau / 20, 1.914) for k in range(20)], 0.045, GOLD, 6, True)
        rig.bind(
            "Usurper",
            (0, 0.12, 1.784),
            lambda t: (
                Vector((0, 0, 0.099 + 0.045 * sin(t * tau))),
                Quaternion((0, 0, 1), 0.29 * sin(t * tau)),
            ),
        )

    for side in (-1, 1):
        for pair in (-1, 1):
            y = 0.453 * pair
            rig.leg(
                str((side, pair)),
                (side * 0.346, y, 0.861),
                (side * 0.735, y * 1.26, 0.544),
                (side * 0.625, y, 0.125),
                0.5 * (pair == side),
                0.333 if king else 0.582,
                0.218,
                0.197,
                slate,
                trim,
                greaves=True,
            )
    rig.export(path)
