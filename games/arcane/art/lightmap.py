"""Offline diffuse light from fixed local sources, exported as glTF emission.

Only permanent sources belong here. The engine samples these standard sRGB
light maps once per surface, together with UV1 occlusion. Moving lights and the
sun are evaluated at runtime. All input positions and colours are linear.
"""

import math

import numpy as np

from materials import make_image


def radiance(points, normals, albedo, lights):
    """Approximate a broad source with a soft core and a little wrap for spill."""
    energy = np.zeros_like(points)
    for position, power, radius in lights:
        delta = np.array(position, np.float32) - points
        distance2 = np.sum(delta * delta, axis=-1)
        facing = np.sum(delta * normals, axis=-1) / np.sqrt(distance2 + 0.035)
        cutoff = np.maximum(0, 1 - (distance2 / (radius * radius)) ** 2)
        weight = cutoff**2 * np.maximum(0, 0.21 + 0.79 * facing) / (math.pi * (distance2 + 0.25))
        energy += weight[..., None] * np.array(power, np.float32)
    light = np.clip(energy * albedo, 0, 1)
    return np.where(light < 0.0031308, 12.92 * light, 1.055 * light ** (1 / 2.4) - 0.055)


def emission(material, pixels):
    tree = material.node_tree
    tex = tree.nodes.new("ShaderNodeTexImage")
    tex.image = make_image(material.name + " light", pixels)
    uv = tree.nodes.new("ShaderNodeUVMap")
    uv.uv_map = "Atlas"
    tree.links.new(uv.outputs[0], tex.inputs["Vector"])
    shader = tree.nodes["Principled BSDF"]
    tree.links.new(tex.outputs["Color"], shader.inputs["Emission Color"])
    shader.inputs["Emission Strength"].default_value = 1


def masonry(batch, lights):
    """A small padded tile per planar face, aligned with JPEG's 8x8 blocks.

    Bevels and cap stones have independent charts so that a bright edge cannot
    bleed across the stone. A larger surface such as soil uses a whole atlas.
    """
    obj = batch.object()
    mesh = obj.data
    count = len(mesh.polygons)
    tiles = 2 ** math.ceil(math.log2(math.sqrt(count)))
    size = tiles * 8
    uv = np.empty((len(mesh.loops), 2), np.float32)
    positions = np.asarray(batch.points, np.float32)
    colours = np.asarray(batch.colours, np.float32)
    corners = np.empty((count, 4), np.int32)
    normals = np.empty((count, 3), np.float32)
    mesh.polygons.foreach_get("normal", normals.ravel())
    grid = np.array([[0, 0], [1, 0], [1, 1], [0, 1]], np.float32)
    start = 0
    for i, face in enumerate(batch.faces):
        # Circular drum caps sample the centre of their tile.
        obj_uv = grid if len(face) == 4 else 0.5
        corners[i] = [face[k * len(face) // 4] for k in range(4)]
        uv[start : start + len(face)] = (np.array([i % tiles, i // tiles]) * 8 + 1.5 + 5 * obj_uv) / size
        start += len(face)
    mesh.uv_layers.new(name="Atlas").data.foreach_set("uv", uv.ravel())
    mesh.uv_layers[0].active_render = True
    mesh.uv_layers.active_index = 0
    y, x = np.mgrid[:8, :8].astype(np.float32)
    u, v = np.clip((x - 1) / 5, 0, 1), np.clip((y - 1) / 5, 0, 1)
    weights = np.stack([(1 - u) * (1 - v), u * (1 - v), u * v, (1 - u) * v], axis=-1).reshape(64, 4)
    points = weights @ positions[corners]
    albedo = (weights @ colours[corners]) * 0.76
    pixels = np.zeros((tiles * tiles, 64, 3), np.float32)
    pixels[:count] = radiance(points, normals[:, None, :], albedo, lights)
    emission(batch.mat, pixels.reshape(tiles, tiles, 8, 8, 3).transpose(0, 2, 1, 3, 4).reshape(size, size, 3))
