"""Draws ../icons.png, the row of pictures in the HUD: the game's own towers, then coin, crystal, portal, meteor, all towers.
Run it in Blender from an empty file, with the folder of the tower models: icons.build("/path/to/games/arcane/art")."""
import math
import os

import bpy
import numpy as np
from mathutils import Vector

SIZE = 128


def mat(name, color, metal=0.0, rough=0.4, glow=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Metallic"].default_value = metal
    b.inputs["Roughness"].default_value = rough
    b.inputs["Emission Color"].default_value = (*color, 1)
    b.inputs["Emission Strength"].default_value = glow
    return m


def paint(material):
    bpy.context.object.data.materials.append(material)
    return bpy.context.object


def coin():
    gold = mat("gold", (0.95, 0.48, 0.04), 0.3, 0.3)
    turn = (math.radians(78), 0, math.radians(22))
    bpy.ops.mesh.primitive_cylinder_add(vertices=48, radius=1, depth=0.24, rotation=turn)
    o = paint(gold)
    b = o.modifiers.new("bevel", "BEVEL")
    b.width, b.segments = 0.06, 3
    bpy.ops.mesh.primitive_torus_add(major_radius=0.74, minor_radius=0.06, rotation=turn, location=o.rotation_euler.to_matrix() @ Vector((0, 0, 0.12)))
    paint(gold)


def crystal():
    ice = mat("ice", (0.10, 0.52, 0.95), 0, 0.15, 0.2)
    for x, z, s, a in ((0, 0, 1, 0), (-0.5, -0.4, 0.55, -0.35), (0.5, -0.45, 0.5, 0.4)):
        bpy.ops.mesh.primitive_cone_add(vertices=6, radius1=0.42 * s, radius2=0, depth=s, location=(x, 0, z + 0.75 * s), rotation=(0, a, 0))
        paint(ice)
        low = (x - math.sin(a) * 0.9 * s, 0, z + 0.75 * s - math.cos(a) * 0.9 * s)
        bpy.ops.mesh.primitive_cone_add(vertices=6, radius1=0.22 * s, radius2=0.42 * s, depth=0.8 * s, location=low, rotation=(0, a, 0))
        paint(ice)


def portal():
    bpy.ops.mesh.primitive_torus_add(major_radius=0.85, minor_radius=0.2, major_segments=14, minor_segments=6, rotation=(math.radians(90), 0, 0))
    paint(mat("stone", (0.50, 0.36, 0.20), 0, 0.8)).scale = (0.8, 1.1, 1)
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.8)
    paint(mat("swirl", (0.42, 0.06, 0.85), 0, 0.3, 0.25)).scale = (0.8, 0.12, 1.05)


def meteor():
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=0.72, location=(-0.35, 0, -0.35))
    o = paint(mat("rock", (0.16, 0.07, 0.05), 0, 0.8))
    for i, v in enumerate(o.data.vertices):
        v.co *= 1 + 0.13 * math.sin(i * 2.7)
    for color, s, y in (((0.95, 0.13, 0.01), 1.0, 0.35), ((1, 0.45, 0.03), 0.72, 0.1)):
        bpy.ops.mesh.primitive_cone_add(vertices=20, radius1=0.8 * s, radius2=0, depth=2.5 * s, location=(-0.35 + 0.75 * s, y, -0.35 + 0.75 * s), rotation=(0, math.radians(45), 0))
        paint(mat("flame", color, 0, 0.5, 0.7))


def shoot(folder, name, make):
    """One square picture with a clear background, as floats."""
    bpy.ops.wm.read_homefile(use_empty=True)
    tower = make is None
    if tower:
        bpy.ops.import_scene.gltf(filepath=f"{folder}/{name}.glb")
    else:
        make()
    s = bpy.context.scene
    s.frame_set(1)
    bpy.context.view_layer.update()
    pts = [o.matrix_world @ Vector(c) for o in s.objects if o.type == "MESH" for c in o.bound_box]
    mid = Vector([(min(p[k] for p in pts) + max(p[k] for p in pts)) / 2 for k in range(3)])
    look = Vector((0.35, -1, 0.55 if tower else 0.05)).normalized()
    cam = bpy.data.objects.new("camera", bpy.data.cameras.new("camera"))
    s.collection.objects.link(cam)
    s.camera = cam
    cam.location = mid + look * 12
    cam.rotation_euler = (-look).to_track_quat("-Z", "Y").to_euler()
    flat = [cam.rotation_euler.to_matrix().transposed() @ (p - mid) for p in pts]
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = max(max(abs(p.x), abs(p.y)) for p in flat) * 2 * (0.92 if tower else 1.06)
    for turn, energy in (((50, 0, 35), 3.4), ((60, 0, -60), 1.3)):
        sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
        sun.data.energy = energy
        sun.rotation_euler = [math.radians(a) for a in turn]
        s.collection.objects.link(sun)
    s.world = bpy.data.worlds.new("world")
    s.world.use_nodes = True
    sky = next(n for n in s.world.node_tree.nodes if n.type == "BACKGROUND")
    sky.inputs[0].default_value, sky.inputs[1].default_value = (0.75, 0.85, 1, 1), 0.6
    s.render.engine, s.cycles.samples, s.cycles.device = "CYCLES", 48, "CPU"
    s.render.film_transparent, s.view_settings.view_transform = True, "Standard"
    s.render.resolution_x = s.render.resolution_y = SIZE
    s.render.image_settings.file_format, s.render.image_settings.color_mode = "PNG", "RGBA"
    s.render.filepath = f"{folder}/icon.part.png"
    bpy.ops.render.render(write_still=True)
    shot = bpy.data.images.load(s.render.filepath, check_existing=False)
    out = np.array(shot.pixels[:], np.float32).reshape(SIZE, SIZE, 4)
    os.remove(s.render.filepath)
    return out


def build(folder):
    row = [shoot(folder, name, None) for name in ("arcane", "pyro", "frost", "storm")]
    row += [shoot(folder, make.__name__, make) for make in (coin, crystal, portal, meteor)]
    small = []
    for a in row[:4]:
        a = a * np.concatenate([a[..., 3:]] * 3 + [np.ones_like(a[..., 3:])], 2)
        a = a.reshape(SIZE // 2, 2, SIZE // 2, 2, 4).mean((1, 3))
        a[..., :3] /= np.maximum(a[..., 3:], 1e-4)
        small.append(a)
    row.append(np.vstack([np.hstack(small[2:]), np.hstack(small[:2])]))
    sheet = np.hstack(row)
    image = bpy.data.images.new("icons", sheet.shape[1], SIZE, alpha=True)
    image.pixels = sheet.ravel().tolist()
    image.filepath_raw, image.file_format = os.path.join(folder, "..", "icons.png"), "PNG"
    image.save()
    return sheet.shape
