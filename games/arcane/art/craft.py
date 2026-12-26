"""Small mesh batches for Arcane's masonry, metalwork and plants. Blender Z is up."""

from functools import lru_cache
from math import cos, sin, tau

import bpy
import numpy as np
from mathutils import Vector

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
            self.faces.append((lo[i-1], lo[i], hi[i], hi[i-1]))

    def slab(self, outline, bottom, top, colour, bevel=.035, underside=False):
        """An irregular flat stone with a narrow light-catching top bevel."""
        if sum(x * outline[i-1][1] - y * outline[i-1][0] for i, (x,y) in enumerate(outline)) > 0:
            outline = outline[::-1]
        lower = self.ring([(x,y,bottom) for x,y in outline], tint(colour,.49))
        if underside:
            self.faces.append(lower[::-1])
        rim = self.ring([(x,y,top-bevel) for x,y in outline], tint(colour,.92))
        self.join(lower, rim)
        if bevel:
            cx, cy = (sum(axis)/len(outline) for axis in zip(*outline))
            dx, dy = (max(max(axis)-min(axis),.001) for axis in zip(*outline))
            cap = self.ring([(x+(cx-x)*bevel*2/dx, y+(cy-y)*bevel*2/dy, top) for x,y in outline], colour)
            self.join(rim, cap)
            rim = cap
        self.faces.append(rim)

    def block(self, x, y, z, w, d, h, colour, bevel=.035, angle=0):
        w, d = w/2, d/2
        corners = [(x+i*cos(angle)-j*sin(angle), y+i*sin(angle)+j*cos(angle))
                   for i,j in [(-w,-d),(w,-d),(w,d),(-w,d)]]
        self.slab(corners, z, z+h, colour, min(bevel, w*.4, d*.4, h*.4), True)

    def lathe(self, x, y, profile, colour, sides=12, phase=0, caps=True):
        prev = None
        for r, z, *value in profile:
            row = self.ring(circle(x,y,z,r,sides,phase), tint(colour, value[0] if value else 1))
            if prev is not None:
                self.join(prev, row)
            elif caps:
                self.faces.append(row[::-1])
            prev = row
        if caps:
            self.faces.append(row)

    def beam(self, a, b, r, colour, end=None, sides=6):
        a, b = Vector(a), Vector(b)
        axis = (b-a).normalized()
        i = axis.orthogonal().normalized()
        j = axis.cross(i)
        rim = [i*cos(tau*k/sides)+j*sin(tau*k/sides) for k in range(sides)]
        lo = self.ring([tuple(a+v*r) for v in rim], tint(colour,.69))
        hi = self.ring([tuple(b+v*(end if end is not None else r)) for v in rim], colour)
        self.join(lo, hi)
        self.faces.extend((lo[::-1], hi))

    def wedge(self, x, y, z, r0, r1, a, b, thickness, colour, yaw=0):
        """An arch stone, viewed from -Y."""
        outline = [(r*cos(t), r*sin(t)) for r,t in [(r0,a),(r1,a),(r1,b),(r0,b)]]
        def side(d, shade):
            return self.ring([(x+u*cos(yaw)-d*sin(yaw), y+u*sin(yaw)+d*cos(yaw), z+v)
                              for u,v in outline], tint(colour, shade))
        back, front = side(thickness*.5,.65), side(-thickness*.5,1)
        self.join(back, front)
        self.faces.extend((back[::-1], front))

    def object(self, *, atlas=None, uvs=None):
        if not self.points:
            return None
        mesh = bpy.data.meshes.new(self.name)
        mesh.from_pydata(self.points, [], self.faces, shade_flat=not self.smooth)
        mesh.materials.append(self.mat)
        mesh.update()
        col = mesh.color_attributes.new(name="Color", type="BYTE_COLOR", domain="POINT")
        mesh.color_attributes.active_color = col
        rgba = np.ones((len(self.points),4), np.float32)
        rgba[:,:3] = self.colours
        col.data.foreach_set("color", rgba.ravel())
        if uvs is not None:
            indices = np.empty(len(mesh.loops), np.int32)
            mesh.loops.foreach_get("vertex_index", indices)
            mesh.uv_layers.new(name="UV").data.foreach_set("uv", np.asarray(uvs,np.float32)[indices].ravel())
        elif self.tile:
            indices = np.empty(len(mesh.loops), np.int32)
            mesh.loops.foreach_get("vertex_index", indices)
            points = np.array(self.points, np.float32)[indices]
            coords = points[:,:2].copy()
            if atlas is None:
                # Planar mapping along the most nearly perpendicular axis of each face.
                normals = np.empty(len(mesh.polygons)*3, np.float32)
                mesh.polygons.foreach_get("normal", normals)
                axes = np.abs(normals.reshape(-1,3)).argmax(axis=1)
                axes = np.repeat(axes, [len(f) for f in self.faces])
                coords[axes == 0, 0] = points[axes == 0,1]
                coords[axes != 2, 1] = points[axes != 2,2]
            mesh.uv_layers.new(name="Grain").data.foreach_set("uv", (coords*self.tile).ravel())
            if atlas is not None:
                x,y,w,h = atlas
                coords[:,0] = (points[:,0]-x)/w
                coords[:,1] = (points[:,1]-y)/h
                mesh.uv_layers.new(name="Atlas").data.foreach_set("uv",coords.ravel())
                mesh.uv_layers[0].active_render = True
                mesh.uv_layers.active_index = 0
        obj = bpy.data.objects.new(self.name, mesh)
        bpy.context.scene.collection.objects.link(obj)
        return obj
