"""Projectiles built at one metre across, pointing down -Y (along +Z in Blood)."""

from math import cos, sin, tau
import numpy as np
from mathutils import Vector

from craft import Batch
from materials import clear_scene, export_glb, fbm, mat_simple_gloss, mix, pbr_surface, rgb, smoothstep


def cinder(path):
    """Cool basalt rafts floating over a molten core. The crack field wraps the sphere."""
    clear_scene()
    n = 128
    y, x = np.mgrid[:n, :n] / n
    phi = (y - 0.5) * tau / 2
    ball = np.stack((np.cos(phi) * np.cos(x * tau), np.cos(phi) * np.sin(x * tau), np.sin(phi)), axis=2)
    grit = fbm(47, 17, 33, 71, n=n)
    warp = np.stack([fbm(k, 8, 19, 45, n=n) - 0.5 for k in (11, 17, 78)], axis=2)
    sites = np.random.default_rng(382).normal(size=(35, 3))
    sites /= np.linalg.norm(sites, axis=1, keepdims=True)
    dots = (ball + warp * 0.29) @ sites.T
    first, second = np.partition(dots, -2, axis=2)[:, :, -2:].transpose(2, 0, 1)
    edge = second - first
    hot = 1.0 - smoothstep(0.002, 0.024, edge)
    fire = (1.0 - smoothstep(0.014, 0.103, edge)) * (0.47 + grit * 0.51)
    cold = mix(rgb("#1b1417"), rgb("#665052"), grit)
    glow = mix(rgb("#1a0602"), rgb("#fc3d07"), fire)
    glow = mix(glow, rgb("#ffda5c"), hot)
    height = 0.013 * smoothstep(0, 0.052, edge) + 0.009 * grit
    shell = Batch(
        "Meteor",
        pbr_surface("Lava", cold, height, 0.76 - fire * 0.54, 0.22, 0.68, glow=glow, glow_strength=4.7),
    )
    # Keep the silhouette lopsided at the size of a mortar round.
    uvs = []
    for j in range(13):
        ring = []
        a = (j / 12 - 0.5) * tau / 2
        for i in range(21):
            b = i * tau / 20
            xx, yy, zz = cos(b) * cos(a), sin(b) * cos(a), sin(a)
            r = 0.494 + 0.042 * sin(5 * xx + zz * 3) * cos(8 * yy) + 0.039 * sin(9 * zz - 5 * yy + 4 * xx)
            ring.append(shell.vertex((r * xx, r * yy, r * zz * 1.16), "#ffffff"))
            uvs.append((i / 20, j / 12))
        if j:
            for i in range(20):
                f = (prev[i], prev[i + 1], ring[i + 1], ring[i])
                shell.faces.append(f[1:] if j == 1 else f[:3] if j == 12 else f)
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
