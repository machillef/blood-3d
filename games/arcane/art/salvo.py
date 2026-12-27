"""Projectiles built at one metre across, pointing down -Y (along +Z in Blood)."""

from math import cos, sin, tau
import bpy
import numpy as np
from mathutils import Vector

from craft import Batch
from materials import clear_scene, export_glb, fbm, mat_simple_gloss, mix, pbr_surface, rgb, smoothstep


def cinder(path):
    """Cool basalt rafts floating over a molten core. The crack field wraps the sphere."""
    clear_scene()
    n = 256
    y, x = np.mgrid[:n, :n] / n
    phi = (y - 0.5) * tau / 2
    ball = np.stack((np.cos(phi) * np.cos(x * tau), np.cos(phi) * np.sin(x * tau), np.sin(phi)), axis=2)
    grit = fbm(47, 22, 41, 79, 158, n=n)
    plate = fbm(92, 8, 19, 27, n=n)
    warp = np.stack([fbm(k, 9, 21, 46, 97, n=n) - 0.5 for k in (11, 17, 78)], axis=2)
    sites = np.random.default_rng(382).normal(size=(68, 3))
    sites /= np.linalg.norm(sites, axis=1, keepdims=True)
    dots = (ball + warp * (0.42 * np.cos(phi))[..., None]) @ sites.T
    first, second = np.partition(dots, -2, axis=2)[:, :, -2:].transpose(2, 0, 1)
    edge = second - first
    seam = edge / (0.46 + 1.18 * grit)
    hot = (1.0 - smoothstep(0.0, 0.008, seam)) * smoothstep(0.36, 0.65, plate + (grit - 0.5) * 0.56)
    fire = (1.0 - smoothstep(0, 0.026, seam)) * smoothstep(0.20, 0.65, grit + 0.44 * plate - 0.18)
    fire = np.clip(fire + smoothstep(0.65, 0.84, plate) * grit * 1.7, 0.0, 1.0)
    cold = mix(rgb("#150f13"), rgb("#78544b"), 0.12 + 0.88 * grit)
    glow = mix(rgb("#0d0305"), rgb("#ff3804"), fire)
    glow = mix(glow, rgb("#ffe494"), hot)
    height = 0.013 * smoothstep(0, 0.026, seam) + 0.012 * grit + 0.024 * plate
    shell = Batch(
        "Meteor",
        pbr_surface("Lava", cold, height, 0.76 - fire * 0.54, 0.22, 0.68, glow=glow, glow_strength=5.6),
    )
    # Keep the silhouette lopsided at the size of a mortar round.
    uvs = []
    for j in range(17):
        ring = []
        a = (j / 16 - 0.5) * tau / 2
        for i in range(25):
            b = i * tau / 24
            xx, yy, zz = cos(b) * cos(a), sin(b) * cos(a), sin(a)
            r = 0.494 + 0.042 * sin(5 * xx + zz * 3) * cos(8 * yy) + 0.039 * sin(9 * zz - 5 * yy + 4 * xx)
            # Sink the gaps, with the worn cap continuous at both poles.
            u, v = i / 24, j / 16
            r += (height[int(v * n) % n, int(u * n) % n] - 0.026) * 7.3 * cos(a)
            ring.append(shell.vertex((r * xx, r * yy * 0.94, r * zz * 1.17), "#ffffff"))
            uvs.append((u, v))
        if j:
            for i in range(24):
                f = (prev[i], prev[i + 1], ring[i + 1], ring[i])
                shell.faces.append(f[1:] if j == 1 else f[:3] if j == 16 else f)
        prev = ring
    shell.object(uvs=uvs)
    export_glb(path)


def dart(path, ice=False):
    """A barbed spear of ice or two filaments winding around a violet spindle."""
    clear_scene()
    tail = "#127fb8" if ice else "#7320a6"
    body = Batch("Vaned dart", mat_simple_gloss("Flash", "#ffffff", 0.16, 0.37, tail, 1.61))
    colour = "#bcfaff" if ice else "#ffbeff"
    tip = Batch("Needle", mat_simple_gloss("White heat", "#ffffff", 0.12, 0.11, colour, 3.22))
    tip.sweep([(0, y, 0) for y in (0.62, 0.121, -0.126, -0.69)], [0.008, 0.163, 0.127, 0.007], "#efffff", 6)
    for k in range(4 if ice else 2):
        a = k * tau / (4 if ice else 2)
        if ice:
            offset = Vector((cos(a), 0, sin(a)))
            across = Vector((sin(a), 0, -cos(a))) * 0.085

            def point(r, y):
                return offset * r + Vector((0, y, 0))

            body.blade(
                point(0.47, 0.63),
                point(0.373, 0.08),
                point(0, -0.52),
                point(0.108, 0.29),
                point(0.24, 0.113) - across,
                "#6ac8eb",
                across * 2,
            )
        else:
            path_points = []
            for i in range(9):
                u = i / 8
                angle = a + 0.82 * tau * u
                r = 0.334 * sin(u * tau / 2)
                path_points.append((cos(angle) * r, -0.53 + 1.22 * u, sin(angle) * r))
            body.sweep(
                path_points, [0.028, 0.086, 0.107, 0.117, 0.119, 0.116, 0.09, 0.063, 0.007], "#b961ff", 4
            )
    body.object()
    tip.object()
    export_glb(path)


def scorch(path):
    """Fractures radiate through a field of soot. The cooling curve lives in Blood."""
    clear_scene()
    n = 320
    rng = np.random.default_rng(91)
    y, x = (np.mgrid[:n, :n] + 0.5) / n * 2 - 1
    r = np.hypot(x, y)
    grit = fbm(702, 21, 48, 95, 165, n=n)
    soot = fbm(140, 6, 11, 23, 48, n=n)
    dust = rng.random((n, n))
    edge = r + (soot - 0.5) * 0.46 + (grit - 0.5) * 0.33
    fissure = np.full_like(x, 1.0)

    # Short forks and lacunae break up the radial pattern.
    def fracture(start, angle, reach, width, split=True):
        count = 13 if split else 5
        a = start
        for i in range(count):
            phi = angle + rng.uniform(-0.84, 0.84)
            b = a + np.array([cos(phi), sin(phi)]) * (reach / count) * rng.uniform(0.66, 1.64)
            u, v = b - a
            t = np.clip(((x - a[0]) * u + (y - a[1]) * v) / (u * u + v * v), 0, 1)
            dist = np.hypot(x - a[0] - t * u, y - a[1] - t * v)
            fissure[:] = np.minimum(fissure, dist - width * (0.23 + 0.77 * (1 - (i + t) / count)))
            if split and i in (3, 6, 8):
                fracture(
                    b,
                    angle + rng.choice([-1, 1]) * rng.uniform(0.62, 1.31),
                    rng.uniform(0.09, 0.26),
                    width * 0.58,
                    False,
                )
            a = b

    for j in range(11):
        fracture(
            np.zeros(2),
            (j + rng.uniform(-0.31, 0.31)) * tau / 11,
            rng.uniform(0.53, 0.96),
            rng.uniform(0.003, 0.010),
        )
    field = fissure + 0.032 * (grit - 0.5) + 0.005 * (dust - 0.5)
    ash = smoothstep(0.81, 0.20, edge) * (0.71 + 0.26 * grit + 0.092 * dust)
    plates = smoothstep(0.043, 0.003, field) * smoothstep(0.97, 0.67, r)
    sparks = smoothstep(0.969, 1, dust) * smoothstep(0.73, 0.11, edge)
    seam = smoothstep(0.009, -0.003, field) * smoothstep(0.87, 0.19, edge)
    glow = np.maximum(seam * (0.26 + 0.82 * smoothstep(0.31, 0.64, grit)) * (0.73 + 0.4 * dust), sparks)
    halo = np.exp(-np.maximum(0.0, field) * 23) * smoothstep(1.02, 0.1, r)
    glow = np.maximum(glow, halo * (0.16 + 0.23 * grit**2))
    colour = mix(rgb("#100b11"), rgb("#24160c"), 0.5 * grit + 0.43 * smoothstep(0.08, 0.0, field))
    colour = mix(colour, rgb("#ff4700"), smoothstep(0.01, 0.81, glow))
    colour = mix(colour, rgb("#ffe47c"), smoothstep(0.72, 1.05, glow + 0.19 * (grit - 0.5)))
    alpha = np.maximum(np.maximum(plates, ash), sparks) * smoothstep(0.987, 0.91, r)
    print_card(path, "Starfall", colour, alpha)


def rime(path):
    """Frost ferns follow a handful of hexagonal growth axes across the stone."""
    clear_scene()
    n = 224
    rng = np.random.default_rng(369)
    y, x = (np.mgrid[:n, :n] + 0.5) / n * 2 - 1
    grain = fbm(144, 26, 58, 124, n=n)
    frost = fbm(358, 8, 18, 43, n=n)
    r = np.hypot(x, y)
    field = np.zeros_like(r)

    def spine(a, heading, length, width, strength):
        dx, dy = cos(heading), sin(heading)
        u = ((x - a[0]) * dx + (y - a[1]) * dy) / length
        v = (y - a[1]) * dx - (x - a[0]) * dy
        thickness = width * np.minimum(1.0, (1.0 - u) * 2.9)
        stroke = smoothstep(thickness + 0.007, thickness - 0.007, np.abs(v)) * smoothstep(-0.06, 0.08, u)
        field[:] = np.maximum(field, stroke * strength)
        return np.array([dx * length, dy * length])

    # Leave gaps where a footprint, chip or mortar joint interrupts the growth.
    for i in range(9):
        heading = (i + rng.random() * 0.68) * tau / 9
        a = rng.uniform(-0.18, 0.18, 2)
        stem = spine(a, heading, rng.uniform(0.53, 0.94), 0.022, 1.0)
        for u in np.linspace(0.18, 0.88, 8):
            for side in [-1, 1]:
                if rng.random() < 0.22:
                    continue
                branch = heading + side * rng.uniform(0.93, 1.12)
                spine(
                    a + stem * u, branch, rng.uniform(0.23, 0.47) * (1.0 - u), 0.013, rng.uniform(0.72, 0.99)
                )

    edge = smoothstep(0.98, 0.58, r)
    crystal = field * (0.45 + 0.55 * grain)
    veil = smoothstep(0.34, 0.67, frost + 0.42 * grain - r * 0.23)
    alpha = edge * (crystal + 0.43 * veil + 0.29 * grain)
    colour = mix(rgb("#135993"), rgb("#42b6e6"), veil * grain)
    colour = mix(colour, rgb("#d9fcff"), np.clip(crystal * 1.37, 0.0, 1.0))
    print_card(path, "Rime", colour, alpha)


def print_card(path, name, colour, alpha):
    image = bpy.data.images.new(name, len(alpha), len(alpha), alpha=True)
    image.pixels.foreach_set(np.dstack([colour, np.clip(alpha, 0, 1)]).astype(np.float32).ravel())
    image.pack()
    mat = mat_simple_gloss(name, "#ffffff", 1.0)
    tree = mat.node_tree
    tex = tree.nodes.new("ShaderNodeTexImage")
    tex.image = image
    bsdf = tree.nodes["Principled BSDF"]
    tree.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    tree.links.new(tex.outputs["Alpha"], bsdf.inputs["Alpha"])
    card = Batch(name, mat)
    uv = [(0, 0), (1, 0), (1, 1), (0, 1)]
    card.faces.append(card.ring([(x - 0.5, y - 0.5, 0.0) for x, y in uv], "#ffffff"))
    card.object(uvs=uv)
    export_glb(path)
