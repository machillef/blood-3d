"""Original cutout sprays, broken rock, leafy crowns, firs and undergrowth."""

import math
import random
from math import cos, sin, tau

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

from courts import Site, grain, ground_z
from craft import Batch, radial, tint
from materials import clear_scene, export_glb, mat_simple_gloss, smoothstep, rgb, mix


def spray():
    """Paint a branching spray in its own UV square with a folded leaf on each twig."""
    n = 256
    rgba = np.zeros((n, n, 4), np.float32)
    rgba[..., :3] = 0.79
    rng = random.Random(315)

    def stroke(x, y, dx, dy, r, light, twig):
        # Local coordinates along and across this leaf or stem.
        i, j = max(0, int((min(x, x + dx) - r) * n) - 1), max(0, int((min(y, y + dy) - r) * n) - 1)
        right, top = int((max(x, x + dx) + r) * n) + 2, int((max(y, y + dy) + r) * n) + 2
        box = rgba[j:top, i:right]
        h, w = box.shape[:2]
        v, u = np.mgrid[:h, :w]
        u, v = (u + i + 0.5) / n - x, (v + j + 0.5) / n - y
        d2 = dx * dx + dy * dy
        t, q = (u * dx + v * dy) / d2, (v * dx - u * dy) / (r * math.sqrt(d2))
        mask = (t >= 0) & (t < 1)
        if twig:
            mask &= np.abs(q) < 1.0 - 0.58 * t
            value = np.full_like(t, 0.51)
        else:
            mask &= np.abs(q) < np.sin(np.clip(t, 0, 1) * math.pi) ** 0.73 * (
                1.15 - 0.33 * t + 0.07 * np.sin(38 * t)
            )
            value = light * (0.68 + 0.29 * t + 0.12 * (q > 0) + 0.13 * (abs(q) < 0.075))
        box[mask, :3] = np.minimum(1, value[mask, None])
        box[mask, 3] = 1

    stroke(0.5, 0.01, -0.018, 0.88, 0.014, 1, True)
    for side in (-1, 1):
        for k in range(5):
            y = 0.09 + 0.153 * k + 0.032 * side
            x = 0.5 - 0.018 * y
            dx, dy = side * (0.343 - 0.049 * k), 0.12 + 0.007 * k + rng.uniform(-0.042, 0.055)
            stroke(x, y, dx, dy, 0.008, 1, True)
            for i in range(7):
                t = 0.13 + i * 0.134
                sign = 1 if i % 2 else -1
                a = rng.uniform(0.28, 0.94) + sign * 0.81
                r = rng.uniform(0.081, 0.153)
                stroke(
                    x + dx * t,
                    y + dy * t,
                    side * cos(a) * r,
                    sin(a) * r,
                    0.038 * rng.uniform(0.64, 1.25),
                    rng.uniform(0.75, 1.17),
                    False,
                )
    stroke(0.48, 0.845, 0.022, 0.15, 0.048, 1.05, False)
    return cutout("Ash leaves", rgba, 0.235)


def cutout(name, rgba, thin):
    n = len(rgba)
    image = bpy.data.images.new(name, n, n, alpha=True)
    image.pixels.foreach_set(rgba.ravel())
    image.pack()
    m = mat_simple_gloss(name, "#ffffff", 0.82)
    m["blood_translucency"] = thin
    tree = m.node_tree
    tex = tree.nodes.new("ShaderNodeTexImage")
    tex.image = image
    bsdf = tree.nodes["Principled BSDF"]
    tree.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    cutoff = tree.nodes.new("ShaderNodeMath")
    cutoff.operation = "GREATER_THAN"
    cutoff.inputs[1].default_value = 0.4
    tree.links.new(tex.outputs["Alpha"], cutoff.inputs[0])
    tree.links.new(cutoff.outputs[0], bsdf.inputs["Alpha"])
    return m


class Sprigs(Batch):
    def __init__(self, name, mat, walls, root, reach):
        super().__init__(name, mat)
        self.walls, self.root, self.reach = walls, root, reach
        self.uv = []

    def flex(self):
        return [self.root + v * (self.reach - self.root) for _, v in self.uv]

    def fan(self, origin, tip, width, angle, col):
        lo, hi = Vector(origin), Vector(tip)
        # Taper to the outline of spray(), leaving a margin for its mips.
        # The same four vertices cover 23% less area in each pass.
        right = Vector((cos(angle), sin(angle), 0)) * width
        corners = [(0.015, 0), (1, 0), (0.79, 1), (0.23, 1)]
        # Try the full spray first, then a smaller one in a sheltered joint.
        # Reserve more space toward the tip, where the gust bends it furthest.
        for scale in (1, 0.69, 0.412):
            points = [lo + ((hi - lo) * v + right * (u - 0.5)) * scale for u, v in corners]
            if not self.blocked(points):
                self.faces.append(self.ring([tuple(p) for p in points], col))
                break
        else:
            return
        self.uv.extend(corners)

    def blocked(self, points):
        a, b, c, d = points
        centre = (a + b + c + d) * 0.25
        r = max((p - centre).length for p in points)
        if self.walls.find_nearest(centre, r + 0.214 * self.reach)[0] is None:
            return False
        # Check a few small sections when a bounding sphere would take
        # away most of the plants next to the stone.
        for j in range(3):
            v = (j + 0.5) / 3
            left, right = a.lerp(d, v), b.lerp(c, v)
            margin = 0.214 * (self.root + (self.reach - self.root) * (j + 1) / 3)
            extent = (right - left).length / 6 + ((a - d).length + (b - c).length) / 16
            for i in range(3):
                if self.walls.find_nearest(left.lerp(right, (i + 0.5) / 3), extent + margin)[0] is not None:
                    return True
        return False

    def object(self):
        return super().object(uvs=self.uv)


def boulder(stone, rng, x, y, base, r, h, colour):
    n = rng.randint(5, 8)
    shift = rng.uniform(-0.4, 0.4)
    radius = [r * rng.uniform(0.71, 1.11) for _ in range(n)]
    rings = []
    for level, size, value in [(-0.22, 0.91, 0.42), (0.44, 1, 0.71), (0.92, 0.62, 1.0)]:
        points = [
            radial(
                x + r * 0.22 * level,
                y,
                radius[i] * size,
                shift + tau * i / n + rng.uniform(-0.17, 0.17),
                base + h * (level + rng.uniform(-0.16, 0.15)),
            )
            for i in range(n)
        ]
        rings.append(stone.ring(points, tint(colour, value)))
    stone.join(rings[0], rings[1])
    stone.join(rings[1], rings[2])
    stone.faces.append(rings[2])


def tree(wood, leaves, rng, x, y, z, s, kind):
    bark = rng.choice(["#795139", "#634b3c", "#71533f"])
    p = (x, y, z - 0.19)
    fork = (x + rng.uniform(-0.23, 0.25), y + 0.06, z + s * 1.33)
    wood.beam(p, fork, s * 0.31, bark, s * 0.18, 8)
    for i in range(5):
        a = i * 1.25
        width = s * rng.uniform(0.49, 0.96)
        wood.curved(
            [
                (x, y, z + 0.77 * s),
                radial(x, y, 0.217 * s, a + 0.31, z + 0.41 * s),
                radial(x, y, 0.448 * s, a + 0.04, z + 0.159 * s),
                radial(x, y, width, a - 0.23, z - 0.066),
            ],
            [s * 0.173, s * 0.135, s * 0.11, 0.018],
            tint(bark, 1.13),
            6,
            2,
        )
    if kind == 2:
        wood.beam(fork, (x, y, z + 4.56 * s), s * 0.18, bark, 0.018, 7)
        for k in range(8):
            width = s * (1.48 - 0.15 * k)
            for j in range(8):
                a = j * tau / 8 + k * 0.72 + rng.uniform(-0.21, 0.21)
                start = (x, y, z + s * (1.84 + k * 0.35))
                end = radial(x, y, width * rng.uniform(0.76, 1.09), a, start[2] - width * 0.41)
                colour = tint(rng.choice(["#56845f", "#69905c", "#366157"]), 0.7 + k * 0.086)
                leaves.fan(start, end, width * 1.39, a + tau / 4, colour)
                if (k + j) % 3 == 0:
                    leaves.fan((x, y, start[2] + 0.38 * s), end, width * 1.15, a + tau / 4 - 0.7, colour)
        return
    palette = (
        ["#f39a3e", "#cd5231", "#ab422b", "#ed7836", "#edb650"]
        if kind == 0
        else ["#679646", "#48815b", "#57833a", "#92a947", "#498073"]
    )
    # The silhouette comes from overlapping fans on individual forks. Keep gaps between masses.
    for i in range(8):
        t = i / 7
        a = i * 2.4
        r = (1.17 - t * 0.98) * s
        root = radial(fork[0], fork[1], r * 0.52, a, fork[2] + s * (0.34 + t * 0.75))
        centre = radial(
            fork[0], fork[1], r, a + 0.24, fork[2] + s * (0.7 + 1.26 * t + rng.uniform(-0.18, 0.26))
        )
        wood.beam(fork, root, s * (0.124 - t * 0.054), bark, s * 0.072, 5)
        wood.beam(root, centre, s * 0.076, bark, 0.026, 5)
        for k in range(12):
            yaw = k * 2.4 + t * 4.7
            length = s * rng.uniform(0.57, 1.06)
            tilt = rng.uniform(-0.77, 1.25)
            start = radial(
                centre[0], centre[1], length * 0.13, yaw + 0.6, centre[2] + rng.uniform(-0.12, 0.16)
            )
            end = radial(
                centre[0], centre[1], cos(tilt) * length, yaw, centre[2] + sin(tilt) * length + 0.1 * s
            )
            col = tint(rng.choice(palette), 0.77 + 0.33 * t + 0.23 * sin(tilt))
            leaves.fan(start, end, length * 1.32, yaw + tau / 4 + rng.uniform(-0.31, 0.31), col)


def breeze(plants):
    """A travelling wind field stored in a standard glTF skin.

    Stem tips blend between adjacent phases of the same gust. A fourth
    joint adds a faster, independent tremor. The rest stays on the root.
    """
    phases = 16
    flutter = 6
    bones = ["Roots"] + [f"Gust {i}" for i in range(phases)] + [f"Tremor {i}" for i in range(flutter)]
    scene = bpy.context.scene
    scene.frame_start, scene.frame_end, scene.render.fps = 1, 145, 24
    rig = bpy.data.objects.new("Westerly", bpy.data.armatures.new("Westerly"))
    scene.collection.objects.link(rig)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    for name in bones:
        b = rig.data.edit_bones.new(name)
        b.head, b.tail = (0, 0, 0), (0, 0.1, 0)
    bpy.ops.object.mode_set(mode="OBJECT")
    for i, name in enumerate(bones[1:]):
        b = rig.pose.bones[name]
        for k in range(0, 145, 2):
            t = tau * k / 144
            if i < phases:
                a = i * tau / phases
                wave = 0.65 * sin(t - a) + 0.48 * sin(2 * t - 2 * a + 0.78) + 0.28 * cos(4 * t - 3 * a)
                b.location = (0.128 * wave, 0.071 * cos(2 * t - a) - 0.031 * wave, 0.026 * sin(4 * t - a))
            else:
                a = (i - phases) * tau / flutter
                b.location = (0.087 * cos(9 * t + a), 0.058 * sin(7 * t - a), 0.073 * cos(13 * t + a))
            b.keyframe_insert("location", frame=k + 1)

    for obj, flex in plants:
        obj.parent = rig
        obj.modifiers.new(name="Wind", type="ARMATURE").object = rig
        groups = [obj.vertex_groups.new(name=name) for name in bones]
        buckets = {}
        for i, (vert, w) in enumerate(zip(obj.data.vertices, flex)):
            x, y, z = vert.co
            wave = (0.112 * x - 0.054 * y + 0.034 * z + 0.058 * sin(1.3 * y + 0.6 * x)) * phases
            base = math.floor(wave)
            f = wave - base
            noise = int(2.72 * x + 2.01 * y + 6.71 * z) % flutter
            for joint, weight in [
                (0, 1 - w),
                (1 + base % phases, (1 - f) * w * 0.8),
                (1 + (base + 1) % phases, f * w * 0.8),
                (1 + phases + noise, w * 0.2),
            ]:
                if weight > 0.005:
                    buckets.setdefault((joint, round(126 * weight)), []).append(i)
        for (joint, q), indices in buckets.items():
            groups[joint].add(indices, q / 126, "REPLACE")
    scene.frame_set(1)


def meadow(site, walls, ground):
    """Small combs of bent grass, in loose drifts along the damp verges."""
    n = 256
    rgba = np.zeros((n, n, 4), np.float32)
    rng = random.Random(871)
    v, u = (np.mgrid[:n, :n] + 0.5) / n
    for i in range(17):
        # Individual leaves fan out from one crown. Paint a fold
        # down the centre and let the blade tip catch more sky.
        side = rng.uniform(-0.95, 0.95)
        off = 0.5 + side * 0.138 + rng.uniform(-0.067, 0.067)
        stride = side * 0.31
        arch = rng.uniform(-0.091, 0.091)
        h = min(0.939, rng.uniform(0.46, 1.083) * (1 - 0.28 * abs(side)))
        w = rng.uniform(0.021, 0.044)
        t = v / h
        x = off + stride * t**1.26 + arch * np.sin(t * math.pi)
        r = w * (1 - 0.72 * t) * smoothstep(1, 0.85, t)
        q = (u - x) / np.maximum(0.0001, r)
        mask = (np.abs(q) < 1) & (u > 0.024) & (u < 0.976) & (v > 0.024)
        light = (0.61 + 0.31 * t + 0.16 * (q > 0) + 0.056 * (q < -0.62)) * rng.uniform(0.76, 1.12)
        col = mix(
            rgb("#5d7549"),
            rgb(rng.choice(["#d4d367", "#e2e68b", "#7ead52", "#94bd69"])),
            smoothstep(0.008, 0.76, t),
        )
        rgba[mask, :3] = np.clip((col * light[..., None])[mask], 0, 1)
        rgba[mask, 3] = 1
    mat = cutout("Oat grass", rgba, 0.28)
    blades = Batch("Orchard grass", mat)
    uv = []
    flex = []
    x, y = np.random.default_rng(316).uniform([-12.4, -6.1], [12.4, 6.2], (9000, 2)).T
    gaps = site.clear(x, y)
    for px, py, gap in zip(x, y, gaps):
        density = (
            0.235
            + 0.3 * cos(px * 2.51 + py)
            + 0.28 * sin(py * 4.51 - px * 0.73)
            + 0.24 * cos(px * 5.61 + py * 4.27)
            + 0.28 * math.exp(-gap * 2)
        )
        if gap < 0.17 or rng.random() > density or ((px - 0.5) / 3.81) ** 2 + ((py - 8.1) / 2.34) ** 2 < 1:
            continue
        size = rng.uniform(0.235, 0.566) * min(1.0, 0.63 + 0.51 * gap)
        z = ground(px, py)
        if walls.find_nearest((px, py, z), size * 0.69)[0] is not None:
            continue
        heading = rng.uniform(-1.23, 1.23)
        w = Vector((cos(heading), sin(heading), 0)) * size
        lean = rng.uniform(0.14, 0.51)
        lift = Vector((-0.077, lean, rng.uniform(0.48, 0.78))) * size
        base = Vector((px, py, z - size * 0.105))
        corners = [(0.13, 0.0), (0.87, 0.0), (1.0, 1.0), (0.0, 1.0)]
        points = [tuple(base + (u - 0.5) * w + v * lift) for u, v in corners]
        q = rng.uniform(0.52, 0.97)
        blades.faces.append(blades.ring(points, (q, q, q * 0.94)))
        uv.extend(corners)
        flex.extend([0, 0, size * 0.61, size * 0.61])
    obj = blades.object(uvs=uv)
    # A cluster stands in for many slender leaves with different
    # orientations. Give the cluster as a whole a domed normal.
    normals = []
    for pg in obj.data.polygons:
        for i in pg.vertices:
            u, v = uv[i]
            normals.append((pg.normal * 0.37 + Vector((0.86 * (u - 0.5), 0.1, 0.67 + 0.42 * v))).normalized())
    obj.data.normals_split_custom_set(normals)
    return (obj, flex)


def garden(path):
    from courts import TREES, terrain, build_walls

    clear_scene()
    rng = random.Random(948)
    site = Site()
    stone = Batch("Footprints", None)
    build_walls(site, Batch("", None), stone, Batch("", None), Batch("", None))
    walls = BVHTree.FromPolygons(stone.points, stone.faces)
    heights = terrain(site)
    ground = lambda x, y: ground_z(heights, x, y)
    wood = Batch("Root and bough", grain("Bark", 603, 128), 1.1)
    leaves = Sprigs("Ash fronds", spray(), walls, 0.16, 0.95)
    fern = Sprigs("Bracken", leaves.mat, walls, 0, 0.39)
    tuft = Batch("Sorrel and reeds", mat_simple_gloss("Sedges", "#ffffff", 0.88))
    rocks = Batch("Basalt drift", grain("Moss", 497, 256, True), 0.97)
    for x, y, s, kind in TREES:
        tree(wood, leaves, rng, x, y, ground(x, y), s, kind)

    # Concentrate the detail in sheltered pockets and leave the lane clear.
    x, y = np.random.default_rng(152).uniform([-14, -9], [14, 10], (2010, 2)).T
    space = site.clear(x, y)
    for px, py, d in zip(x, y, space):
        if (
            d < 0.13
            or ((px - 0.5) / 4.1) ** 2 + ((py - 8.1) / 2.41) ** 2 < 1
            or (3.3 < px < 5.9 and -7.0 < py < -4.6)
        ):
            continue
        edge = (abs(py) > 5.36 or abs(px) > 11) and not (-3.14 < px < 0.39 and py < 0)
        density = 0.48 + 0.25 * sin(px * 2 + py * 0.51) + 0.22 * cos(py * 3.37 + px * 0.72)
        if rng.random() > density * (1.63 if edge else 0.47):
            continue
        z = ground(px, py)
        if rng.random() < (0.38 if edge else 0.085):
            size = rng.uniform(0.17, 0.69) if edge else rng.uniform(0.09, 0.28)
            for _ in range(rng.randint(1, 3)):
                ox, oy = rng.uniform(-0.32, 0.32), rng.uniform(-0.32, 0.32)
                c = rng.choice(["#60645d", "#536154", "#7e7b6a", "#8f917c", "#697077"])
                boulder(rocks, rng, px + ox, py + oy, z - 0.04, size, rng.uniform(0.52, 1.29) * size, c)
                size *= 0.6
        if rng.random() < (0.64 if edge else 0.24):
            size = rng.uniform(0.46, 1.12) if edge else rng.uniform(0.21, 0.54)
            for k in range(rng.randint(4, 7)):
                a = k * 2.4
                col = rng.choice(["#628245", "#899e4a", "#487953", "#5f8e61", "#96b751"])
                end = radial(px, py, rng.uniform(0.3, 0.87) * size, a, z + rng.uniform(0.41, 0.96) * size)
                fern.fan((px, py, z - 0.04), end, size * 0.84, a + tau / 4, col)
    # Broken joint stones, little slivers of slate and fern heads between courses.
    for k in range(220):
        cx, cy = site.point(rng.uniform(0, site.length), rng.choice([-1, 1]) * rng.uniform(1.075, 1.49))
        r = rng.uniform(0.023, 0.101)
        h = ground(cx, cy) + 0.014
        ring = [radial(cx, cy, r * rng.uniform(0.65, 1.32), a * tau / 5, h)[:2] for a in range(5)]
        rocks.slab(ring, h - 0.041, h + r * 0.57, rng.choice(["#a99c7b", "#756550", "#b8afa0"]), 0)
    for k in range(345):
        px, py = rng.choice([(-10.4, 2.2), (8.5, 2.1), (-5.7, -4.01), (5, -5.68), (1.01, 5.35)])
        x, y = px + rng.gauss(0, 1.17), py + rng.gauss(0, 1.04)
        z = max(0.083, ground(x, y) + 0.013)
        a = rng.random() * tau
        col = rng.choice(["#d2772f", "#bc6538", "#d99341", "#caaa47"])
        tuft.faces.append(
            tuft.ring(
                [
                    radial(x, y, r, a + t, z)
                    for r, t in [(0.078, 0), (0.034, 1.58), (0.043, 3.14), (0.022, 4.7)]
                ],
                col,
            )
        )
    # Spreading clumps of wood sorrel grow from sheltered joints on one
    # side of each pad, disturbed by the traffic on the other side.
    for i, (px, py) in enumerate(site.pads):
        angle = i * 2.4 + 0.864
        for _ in range(24):
            a = angle + rng.gauss(0, 0.422)
            x, y = radial(px, py, rng.uniform(0.864, 1.2), a, 0)[:2]
            z = ground(x, y)
            size = rng.uniform(0.048, 0.156)
            if site.distance(x, y) < site.half + 0.13:
                continue
            if rng.random() < 0.2:
                boulder(rocks, rng, x, y, z - 0.018, size * 0.81, size * 0.57, "#8f8869")
            for k in range(5):
                b = a + 2.41 * k
                m = size * rng.uniform(0.71, 1.32)
                color = rng.choice(["#5d8140", "#628845", "#9ca946", "#87a94a", "#427351"])
                tuft.faces.append(
                    [
                        tuft.vertex((x, y, z - 0.018), "#32482b"),
                        tuft.vertex(radial(x, y, m * 0.65, b - 0.62, z + m * 0.39), tint(color, 0.82)),
                        tuft.vertex(radial(x, y, m, b, z + m * 0.68), tint(color, 1.46)),
                        tuft.vertex(radial(x, y, m * 0.65, b + 0.62, z + m * 0.41), color),
                    ]
                )
    # Water-polished cobbles, sedges and the odd stand of bronze reeds
    # interrupt the shoreline where the bank slopes into the pool.
    for i in range(64):
        a = rng.uniform(-2.79, -0.34)
        x, y = 0.5 + 3.75 * cos(a), 8.1 + 2.29 * sin(a)
        r = rng.uniform(0.078, 0.29) * (1 + 0.57 * cos(5 * a))
        z = ground(x, y)
        boulder(
            rocks,
            rng,
            x,
            y,
            max(-0.21, z - 0.12),
            r,
            0.84 * r,
            rng.choice(["#737866", "#565c52", "#888771", "#969779"]),
        )
        if i % 4:
            continue
        for k in range(11):
            b = 2.4 * k
            h = rng.uniform(0.31, 0.67)
            c = rng.choice(["#95a448", "#72a364", "#77a883"])
            foot = radial(x, y, 0.099, b, -0.19)
            tip = radial(x, y, 0.34 * h, b, h - 0.09)
            mid = radial(x, y, 0.19 * h, b, 0.65 * h - 0.09)
            tuft.faces.append(
                [
                    tuft.vertex(foot, "#26463a"),
                    tuft.vertex(radial(*mid[:2], 0.047, b + 1.57, mid[2]), c),
                    tuft.vertex(tip, tint(c, 1.6)),
                    tuft.vertex(radial(*mid[:2], 0.049, b - 1.57, mid[2]), c),
                ]
            )
            if k == 6:
                tuft.beam(mid, tip, 0.026, "#be9244", 0.017, 5)
    for part in (wood, rocks, tuft):
        part.object()
    breeze([(leaves.object(), leaves.flex()), (fern.object(), fern.flex()), meadow(site, walls, ground)])
    export_glb(path, skin=True)
