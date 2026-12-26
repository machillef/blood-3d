"""Denizens of the breach. Bake their gaits into compact, skinned glTF clips."""

import math
from math import cos, sin, tau

import bpy
from mathutils import Quaternion, Vector

from craft import Batch, radial, tint
from courts import grain
from materials import clear_scene, export_glb, mat_simple_gloss
from relics import GOLD, HONEY, IVORY, SLATE, STEEL, alloy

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

    def __init__(self, eye, period, bounce, roll, glow=4.9):
        clear_scene()
        self.flesh = Batch("Hide", grain("Hide", 13, 128), 1.39)
        self.armour = Batch("Scutes", alloy(), 1.12)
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

    def leg(self, tag, hip, knee, foot, phase, stride, lift, width, colour, plate):
        hip, knee, foot = Vector(hip), Vector(knee), Vector(foot)
        upper, lower = knee - hip, foot - knee

        def bend(t):
            offset, _ = self.body(t)
            u = (t + phase) % 1
            # Plant the foot for half a cycle then bring it back up and forward.
            slide = min(u, 1 - u) * 2 - 0.5
            shoe = foot + Vector((0, stride * slide, lift * max(0, -sin(tau * u))))
            joint = hip + offset
            target = shoe - joint
            d = max(0.001, min(target.length, upper.length + lower.length - 0.001))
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
        self.armour.beam(
            foot + Vector((0, 0, width * 0.42)),
            foot + Vector((0, -width * 1.49, -0.017)),
            width * 0.61,
            BONE,
            0.003,
            5,
        )
        self.bind(tag + " lower", knee, shank)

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
                0.367,
                0.138,
                0.087,
                DARK,
                "#449289",
            )
    rig.export(path)


def hound(path):
    """A low silhouette, a red hackle and a whip tail distinguish the runners."""
    rig = Rig("#ff6021", 15, 0.057, 0.075)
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
                (side * 0.337, y - 0.17, 0.318),
                (side * 0.265, y + 0.053, 0.051),
                0.5 * (side == pair),
                0.662,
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
    """A four-legged battering ram. The king carries the broken crown above it."""
    rig = Rig("#ff3d17" if king else "#ff950a", 36 if king else 26, 0.042, 0.057, 3.08 if king else 4.9)
    stone, plate, fire = rig.flesh, rig.armour, rig.fire
    slate = "#30293c" if king else "#737174"
    trim = "#db813c" if king else "#b27648"
    shell(stone, (0, 0.014, 0.823), (0.512, 0.662, 0.446), SLATE)
    shell(stone, (0, 0.153, 1.055), (0.55, 0.583, 0.599), slate)
    shell(plate, (0, -0.564, 0.927), (0.441, 0.337, 0.428), slate)
    shell(stone, (0, -0.751, 0.747), (0.346, 0.23, 0.226), "#544850", 6)
    for side in (-1, 1):
        s = side
        # Narrow visor, upturned ivory tusks and a ridge of faulted armour.
        fire.beam((s * 0.027, -0.899, 0.981), (s * 0.353, -0.758, 1.113), 0.041, IVORY, 0.067, 5)
        stone.beam((s * 0.004, -0.869, 1.138), (s * 0.396, -0.696, 1.256), 0.124, slate, 0.135, 5)
        plate.sweep(
            [(s * 0.268, -0.766, 0.653), (s * 0.417, -0.91, 0.738), (s * 0.46, -0.966, 1.013)],
            [0.115, 0.083, 0.01],
            BONE,
            6,
        )
        for i in range(3):
            y = -0.431 + i * 0.394
            z = 1.396 - i * 0.078
            stone.blade(
                (s * 0.265, y, z - 0.411),
                (s * 0.644, y - 0.159, z - 0.295),
                (s * 0.694, y + 0.169, z + 0.169),
                (s * 0.205, y + 0.302, z + 0.08),
                (s * 0.437, y, z + 0.14),
                slate,
                (0, 0, -0.527),
            )
            plate.beam(
                (s * 0.533, y - 0.176, z - 0.314), (s * 0.741, y + 0.162, z + 0.201), 0.081, trim, 0.009, 5
            )
            fire.beam(
                (s * 0.228, y - 0.011, z + 0.094), (s * 0.55, y + 0.131, z + 0.126), 0.041, IVORY, 0.027, 4
            )
        if king:
            # Swept-back obsidian horns frame a smaller fire in the crown.
            horn = [
                (s * 0.283, -0.587, 1.144),
                (s * 0.62, -0.62, 1.454),
                (s * 0.769, -0.451, 1.718),
                (s * 0.753, -0.227, 1.842),
                (s * 0.692, 0.165, 1.901),
            ]
            stone.sweep(horn, [0.242, 0.218, 0.134, 0.076, 0.01], "#2d202c", 9)
            plate.sweep(
                [(x, y - 0.059, z + 0.027) for x, y, z in horn], [0.184, 0.147, 0.079, 0.056, 0.007], trim, 7
            )
            fire.sweep(
                [(s * 0.405, -0.795, 1.355), (s * 0.62, -0.779, 1.519), (s * 0.781, -0.538, 1.807)],
                [0.028, 0.032, 0.004],
                IVORY,
                5,
            )
            # A layered oxblood mantle hangs behind the shoulder plates.
            for i in range(4):
                y = 0.16 * i + 0.197
                stone.blade(
                    (s * 0.296, y, 1.338),
                    (s * 0.563, y - 0.087, 1.183),
                    (s * (0.655 - i * 0.072), y + 0.596, 0.396 + 0.077 * i),
                    (s * 0.182, y + 0.484, 1.028),
                    (s * 0.51, y + 0.295, 0.978),
                    ("#7b2430", "#5c1a28")[i % 2],
                    (0, 0, -0.12),
                )
                plate.beam(
                    (s * 0.52, y - 0.017, 1.124),
                    (s * (0.665 - i * 0.072), y + 0.602, 0.386 + 0.077 * i),
                    0.025,
                    trim,
                    0.009,
                    5,
                )
        else:
            stone.beam((s * 0.224, -0.481, 1.183), (s * 0.487, -0.236, 1.665), 0.159, slate, 0.017, 5)
    plate.lathe(0, 0.121, [(0.412, 1.365), (0.414, 1.455), (0.32, 1.519)], trim, 8)
    if king:
        stone.lathe(0, 0.12, [(0.491, 1.433), (0.549, 1.627), (0.448, 1.855), (0.332, 1.891)], "#322838", 12)
        plate.lathe(0, 0.12, [(0.554, 1.63), (0.552, 1.684)], trim, 12)
    fire.lathe(0, 0.121, [(0.271, 1.521), (0.204, 1.7), (0.008, 2.105 if king else 1.827)], IVORY, 6)
    rig.bind("Mantle", (0, 0, 0.794), rig.body)
    if king:
        # The floating diadem spins independently of the gait.
        for k in range(8):
            a = k * tau / 8
            pts = [
                radial(0, 0.12, r, a, z)
                for r, z in [(0.448, 1.866), (0.482, 2.013), (0.537, 2.212 + 0.209 * (k % 2 == 0))]
            ]
            plate.sweep(pts, [0.096, 0.104, 0.009], "#ffd186", 6)
            fire.beam(
                radial(0, 0.12, 0.516, a, 1.889), radial(0, 0.12, 0.591, a, 1.981), 0.041, IVORY, 0.024, 5
            )
        plate.sweep([radial(0, 0.12, 0.476, k * tau / 18, 1.919) for k in range(18)], 0.047, GOLD, 6, True)
        rig.bind(
            "Usurper",
            (0, 0.12, 1.784),
            lambda t: (Vector((0, 0, 0.053 * sin(t * tau))), Quaternion((0, 0, 1), t * tau)),
        )
    for side in (-1, 1):
        for pair in (-1, 1):
            y = 0.465 * pair
            rig.leg(
                str((side, pair)),
                (side * 0.309, y, 0.856),
                (side * 0.725, y * 1.182, 0.546),
                (side * 0.644, y, 0.122),
                0.5 * (pair == side),
                0.536,
                0.191,
                0.216,
                slate,
                trim,
            )
    rig.export(path)
