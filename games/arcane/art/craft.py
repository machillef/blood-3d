"""Small mesh batches for Arcane's masonry, metalwork and plants. Blender Z is up."""

from functools import lru_cache
from math import cos, sin, tau

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.geometry import normal

from materials import hex_to_linear


@lru_cache(None)
def pigment(code):
    return tuple(hex_to_linear(code))


def tint(colour, amount):
    if isinstance(colour, str):
        colour = pigment(colour)
    return tuple(min(1, c * amount) for c in colour)


def radial(x, y, r, a, z):
    return (x + r * cos(a), y + r * sin(a), z)


def circle(x, y, z, r, sides, phase=0):
    return [radial(x, y, r, tau * i / sides + phase, z) for i in range(sides)]


def weather(*parts):
    """Bake grime where a brush can't reach. Only include pieces that move together."""
    points, faces = [], []
    for part in parts:
        start = len(points)
        faces.extend(tuple(v + start for v in f) for f in part.faces)
        points.extend(part.points)
    surface = BVHTree.FromPolygons(points, faces)
    rays = []
    for i in range(24):
        a, u = i * 2.3999632, (i + 0.5) / 24
        rays.append(Vector((cos(a) * u**0.5, sin(a) * u**0.5, (1 - u) ** 0.5)))
    for part in parts:
        normals = [Vector() for _ in part.points]
        for face in part.faces:
            n = normal([Vector(part.points[k]) for k in face])
            for k in face:
                normals[k] += n
        for i, n in enumerate(normals):
            if n.length < 0.0001:
                continue
            n.normalize()
            origin = Vector(part.points[i]) + n * 0.008
            frame = n.to_track_quat("Z", "X")
            dirt = 0
            for ray in rays:
                d = surface.ray_cast(origin, frame @ ray, 0.29)[3]
                if d is not None:
                    dirt += 1 - d / 0.29
            part.colours[i] = tint(part.colours[i], 1.09 - 0.82 * min(1, 1.7 * dirt / len(rays)))


class Batch:
    """One material and pivot per batch, regardless of how many stones share it."""

    def __init__(self, name, mat, tile=0, smooth=False):
        self.name, self.mat = name, mat
        self.tile, self.smooth = tile, smooth
        self.points, self.colours, self.faces = [], [], []

    def vertex(self, point, colour):
        self.points.append(point)
        self.colours.append(pigment(colour) if isinstance(colour, str) else colour)
        return len(self.points) - 1

    def ring(self, points, colour):
        return [self.vertex(p, colour) for p in points]

    def join(self, lo, hi):
        for i in range(len(lo)):
            self.faces.append((lo[i - 1], lo[i], hi[i], hi[i - 1]))

    def slab(self, outline, bottom, top, colour, bevel=0.035, underside=False):
        """An irregular flat stone with a narrow light-catching top bevel."""
        if sum(x * outline[i - 1][1] - y * outline[i - 1][0] for i, (x, y) in enumerate(outline)) > 0:
            outline = outline[::-1]
        lower = self.ring([(x, y, bottom) for x, y in outline], tint(colour, 0.49))
        if underside:
            self.faces.append(lower[::-1])
        rim = self.ring([(x, y, top - bevel) for x, y in outline], tint(colour, 0.92))
        self.join(lower, rim)
        if bevel:
            cx, cy = (sum(axis) / len(outline) for axis in zip(*outline))
            dx, dy = (max(max(axis) - min(axis), 0.001) for axis in zip(*outline))
            cap = self.ring(
                [(x + (cx - x) * bevel * 2 / dx, y + (cy - y) * bevel * 2 / dy, top) for x, y in outline],
                colour,
            )
            self.join(rim, cap)
            rim = cap
        self.faces.append(rim)

    def block(self, x, y, z, w, d, h, colour, bevel=0.035, angle=0):
        w, d = w / 2, d / 2
        corners = [
            (x + i * cos(angle) - j * sin(angle), y + i * sin(angle) + j * cos(angle))
            for i, j in [(-w, -d), (w, -d), (w, d), (-w, d)]
        ]
        self.slab(corners, z, z + h, colour, min(bevel, w * 0.4, d * 0.4, h * 0.4), True)

    def lathe(self, x, y, profile, colour, sides=12, phase=0, caps=True):
        prev = None
        for r, z, *value in profile:
            row = self.ring(circle(x, y, z, r, sides, phase), tint(colour, value[0] if value else 1))
            if prev is not None:
                self.join(prev, row)
            elif caps:
                self.faces.append(row[::-1])
            prev = row
        if caps:
            self.faces.append(row)

    def beam(self, a, b, r, colour, end=None, sides=6):
        a, b = Vector(a), Vector(b)
        axis = (b - a).normalized()
        i = axis.orthogonal().normalized()
        j = axis.cross(i)
        rim = [i * cos(tau * k / sides) + j * sin(tau * k / sides) for k in range(sides)]
        lo = self.ring([tuple(a + v * r) for v in rim], tint(colour, 0.69))
        hi = self.ring([tuple(b + v * (end if end is not None else r)) for v in rim], colour)
        self.join(lo, hi)
        self.faces.extend((lo[::-1], hi))

    def wedge(self, x, y, z, r0, r1, a, b, thickness, colour, yaw=0):
        """An arch stone, viewed from -Y."""
        outline = [(r * cos(t), r * sin(t)) for r, t in [(r0, a), (r1, a), (r1, b), (r0, b)]]

        def side(d, shade):
            return self.ring(
                [
                    (x + u * cos(yaw) - d * sin(yaw), y + u * sin(yaw) + d * cos(yaw), z + v)
                    for u, v in outline
                ],
                tint(colour, shade),
            )

        back, front = side(thickness * 0.5, 0.65), side(-thickness * 0.5, 1)
        self.join(back, front)
        self.faces.extend((back[::-1], front))

    def sweep(self, path, radii, colour, sides=6, closed=False):
        """Tapered rods, claws and vines with a continuous cross section."""
        p = [Vector(point) for point in path]
        tangent = (p[1] - p[0]).normalized()
        right = tangent.orthogonal().normalized()
        rings = []
        for k, point in enumerate(p):
            low = p[k - 1] if k or closed else point
            high = p[(k + 1) % len(p)] if closed or k + 1 < len(p) else point
            tangent = (high - low).normalized()
            right = (right - right.dot(tangent) * tangent).normalized()
            up = tangent.cross(right)
            r = radii[k] if isinstance(radii, (list, tuple)) else radii
            ring = self.ring(
                [
                    tuple(point + r * (cos(a * tau / sides) * right + sin(a * tau / sides) * up))
                    for a in range(sides)
                ],
                colour,
            )
            if k:
                self.join(rings[-1], ring)
            rings.append(ring)
        if closed:
            self.join(rings[-1], rings[0])
        else:
            self.faces.extend([rings[0][::-1], rings[-1]])

    def curved(self, path, radii, colour, sides=8, steps=4):
        """A Catmull-Rom centreline with a linearly tapering cross section."""
        points = [Vector(p) for p in path]
        line, sizes = [], []
        for i in range(len(path) - 1):
            a, b, c, d = points[max(i - 1, 0)], points[i], points[i + 1], points[min(len(points) - 1, i + 2)]
            for k in range(steps):
                t = k / steps
                line.append(
                    b + ((c - a) + ((2 * a - 5 * b + 4 * c - d) + (3 * (b - c) + d - a) * t) * t) * (t * 0.5)
                )
                sizes.append(radii[i] + (radii[i + 1] - radii[i]) * t)
        self.sweep(line + [points[-1]], sizes + [radii[-1]], colour, sides)

    def blade(self, base, left, tip, right, ridge, colour, depth):
        """A ridged four-sided blade. The bright facet follows its long axis."""
        mid = Vector(ridge)
        back = tuple(mid + Vector(depth))
        fan = self.ring([base, left, tip, right], colour)
        front = self.vertex(ridge, tint(colour, 1.28))
        rear = self.vertex(back, tint(colour, 0.68))
        normal = (Vector(left) - Vector(base)).cross(Vector(tip) - Vector(base))
        if normal.dot(Vector(depth)) > 0:
            fan.reverse()
        for i in range(4):
            self.faces.append((fan[i - 1], fan[i], front))
            self.faces.append((fan[i], fan[i - 1], rear))

    def inset(self, x, y, z, inner, outer, a, b, colour, steps=5):
        """A narrow horizontal annulus or segment for flush inlays."""
        for i in range(steps + 1):
            angle = a + (b - a) * i / steps
            self.vertex(radial(x, y, inner, angle, z), colour)
            self.vertex(radial(x, y, outer, angle, z), colour)
            if i:
                k = len(self.points) - 4
                self.faces.append((k, k + 1, k + 3, k + 2))

    def object(self, *, atlas=None, uvs=None, polish=0):
        if not self.points:
            return None
        mesh = bpy.data.meshes.new(self.name)
        mesh.from_pydata(self.points, [], self.faces, shade_flat=not (self.smooth or polish))
        mesh.materials.append(self.mat)
        mesh.update()
        if polish:
            # Bend the highlight across shallow facets but preserve the section
            # at sharp corners. No extra triangles on slender metal filigree.
            normals = []
            for face in mesh.polygons:
                n = face.normal
                for i in face.vertices:
                    v = mesh.vertices[i].normal
                    w = max(0.15, min(1, (n.dot(v) - 0.22) / 0.69))
                    normals.append(n.lerp(v, w * polish).normalized())
            mesh.normals_split_custom_set(normals)
        col = mesh.color_attributes.new(name="Color", type="BYTE_COLOR", domain="POINT")
        mesh.color_attributes.active_color = col
        rgba = np.ones((len(self.points), 4), np.float32)
        rgba[:, :3] = self.colours
        col.data.foreach_set("color", rgba.ravel())
        if uvs is not None:
            indices = np.empty(len(mesh.loops), np.int32)
            mesh.loops.foreach_get("vertex_index", indices)
            mesh.uv_layers.new(name="UV").data.foreach_set("uv", np.asarray(uvs, np.float32)[indices].ravel())
        elif self.tile:
            indices = np.empty(len(mesh.loops), np.int32)
            mesh.loops.foreach_get("vertex_index", indices)
            points = np.array(self.points, np.float32)[indices]
            coords = points[:, :2].copy()
            if atlas is None:
                # Planar mapping along the most nearly perpendicular axis of each face.
                normals = np.empty(len(mesh.polygons) * 3, np.float32)
                mesh.polygons.foreach_get("normal", normals)
                axes = np.abs(normals.reshape(-1, 3)).argmax(axis=1)
                axes = np.repeat(axes, [len(f) for f in self.faces])
                coords[axes == 0, 0] = points[axes == 0, 1]
                coords[axes != 2, 1] = points[axes != 2, 2]
            mesh.uv_layers.new(name="Grain").data.foreach_set("uv", (coords * self.tile).ravel())
            if atlas is not None:
                x, y, w, h = atlas
                coords[:, 0] = (points[:, 0] - x) / w
                coords[:, 1] = (points[:, 1] - y) / h
                mesh.uv_layers.new(name="Atlas").data.foreach_set("uv", coords.ravel())
                mesh.uv_layers[0].active_render = True
                mesh.uv_layers.active_index = 0
        obj = bpy.data.objects.new(self.name, mesh)
        bpy.context.scene.collection.objects.link(obj)
        return obj
