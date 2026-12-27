"""Offline diffuse light from fixed local sources, exported as glTF emission.

Only permanent sources belong here. The engine samples these standard sRGB
light maps once per surface, together with UV1 occlusion. Moving lights and the
sun are evaluated at runtime. All input positions and colours are linear.
"""

import math

from mathutils import Vector
from mathutils.bvhtree import BVHTree
import numpy as np

from materials import hex_to_linear, make_image


def irradiance(points, normals, lights, surface):
    """Approximate a broad source with a soft core and a little wrap for spill."""
    # Sample a tetrahedron inside the flame. Any two axes see it as a
    # square. Trace only texels in range and on the light-facing side.
    offsets = [Vector(v) for v in [(1, 1, 1), (-1, -1, 1), (1, -1, -1), (-1, 1, -1)]]
    origins = (points + normals * 0.005).reshape(-1, 3)
    energy = np.zeros_like(points)
    for position, power, radius in lights:
        delta = np.array(position, np.float32) - points
        distance2 = np.sum(delta * delta, axis=-1)
        facing = np.sum(delta * normals, axis=-1) / np.sqrt(distance2 + 0.035)
        cutoff = np.maximum(0, 1 - (distance2 / (radius * radius)) ** 2)
        weight = cutoff**2 * np.maximum(0, 0.21 + 0.79 * facing) / (math.pi * (distance2 + 0.25))
        ends = [Vector(position) + d * (0.031 * radius) for d in offsets]
        flat = weight.ravel()
        for i in np.flatnonzero(flat > 1e-6):
            origin = Vector(origins[i])
            clear = 0
            for end in ends:
                ray = end - origin
                if surface.ray_cast(origin, ray, ray.length)[2] is None:
                    clear += 1
            flat[i] *= clear / len(ends)
        energy += weight[..., None] * np.array(power, np.float32)
    return energy


def radiance(light):
    light = np.clip(light, 0, 1)
    return np.where(light < 0.0031308, 12.92 * light, 1.055 * light ** (1 / 2.4) - 0.055)


def occlusion(materials, ao):
    """A grey, independent UV1 map. The repeating roughness and normals stay on UV0."""
    image = make_image("Horizon", np.repeat(ao[..., None], 3, axis=2), True, lossless=True)
    for material in materials:
        tree = material.node_tree
        output = next(n for n in tree.nodes if n.type == "GROUP")
        tex = tree.nodes.new("ShaderNodeTexImage")
        tex.image = image
        uv = tree.nodes.new("ShaderNodeUVMap")
        uv.uv_map = "Atlas"
        tree.links.new(uv.outputs[0], tex.inputs["Vector"])
        split = tree.nodes.new("ShaderNodeSeparateColor")
        tree.links.new(tex.outputs["Color"], split.inputs[0])
        tree.links.new(split.outputs["Red"], output.inputs["Occlusion"])


def emission(materials, pixels, *, lossless=False, strength=1):
    image = make_image(materials[0].name + " light", pixels, lossless=lossless)
    for material in materials:
        tree = material.node_tree
        tex = tree.nodes.new("ShaderNodeTexImage")
        tex.image = image
        uv = tree.nodes.new("ShaderNodeUVMap")
        uv.uv_map = "Atlas"
        tree.links.new(uv.outputs[0], tex.inputs["Vector"])
        shader = tree.nodes["Principled BSDF"]
        tree.links.new(tex.outputs["Color"], shader.inputs["Emission Color"])
        shader.inputs["Emission Strength"].default_value = strength


def exchange(surface, direct, albedo, corners, normals, sky, ground, ambient):
    """Gather one diffuse bounce and sky visibility on the static set.

    Each corner looks out over a cosine-weighted hemisphere. The struck face
    returns its diffuse response to fixed lamps and a broad sky. No mutable
    light or actor participates. The direct sun stays entirely dynamic.
    """
    centres = corners.mean(axis=1)
    # Approximate the map's broad diffuse probe with two hemispheres.
    upper = 0.5 + 0.5 * normals[:, 2:3]
    top, bottom = np.array([hex_to_linear(sky), hex_to_linear(ground)], np.float32) * ambient
    skylight = upper * top + (1 - upper) * bottom * 0.5
    count = 32
    rays = []
    for i in range(count):
        angle = 2.3999632 * i
        z = (i + 0.5) / count
        rays.append(Vector((math.cos(angle) * z**0.5, math.sin(angle) * z**0.5, (1 - z) ** 0.5)))
    hits = np.zeros((len(centres), 4, count), np.int32)
    weights = np.zeros(hits.shape, np.float32)
    for i, direction in enumerate(normals):
        n = Vector(direction)
        frame = n.to_track_quat("Z", "X")
        probes = [frame @ v for v in rays]
        for k, corner in enumerate(corners[i]):
            origin = Vector(0.93 * corner + 0.07 * centres[i]) + n * 0.005
            for r, ray in enumerate(probes):
                _, other, face, dist = surface.ray_cast(origin, ray, 4.0)
                if face is None:
                    continue
                if other.dot(ray) > 0:
                    # A probe inside another stone sees neither sky nor
                    # radiance from the interior of that stone.
                    hits[i, k, r] = -1
                    weights[i, k, r] = 1
                    continue
                hits[i, k, r] = face
                weights[i, k, r] = (1 - dist / 4) ** 2
    visibility = 1.0 - weights.mean(axis=2)
    # A sheltered patch reflects only the sky and lamp light it can see.
    # Average its exitance, preserving variations in tint along the face.
    incident = direct + (skylight * visibility.mean(axis=1, keepdims=True))[:, None, :]
    sources = (incident * albedo).mean(axis=1)
    sources = np.vstack([sources, np.zeros((1, 3), np.float32)])
    bounce = (sources[hits] * weights[..., None]).mean(axis=2)
    return np.maximum(0.16, visibility), bounce


def bake(batches, lights, *, sky, ground, ambient, live=()):
    """Bake sky visibility and diffuse light for a set of fixed surfaces.

    Map each batch to its UV0 list, or None for box projection. Materials
    share UV1, including across meshes. Use separate materials on moving
    props even if the base textures are identical.
    """
    edge = 4
    count = sum(len(batch.faces) for batch in batches)
    columns = math.ceil(math.sqrt(count))
    rows = math.ceil(count / columns)
    size = np.array([columns, rows]) * edge
    corners = np.empty((count, 4, 3), np.float32)
    tints = np.empty_like(corners)
    normals = np.empty((count, 3), np.float32)
    grid = np.array([[0, 0], [1, 0], [1, 1], [0, 1]], np.float32)
    vertices, faces = [], []
    for batch, uvs in batches.items():
        mesh = batch.object(uvs=uvs).data
        uv = np.empty((len(mesh.loops), 2), np.float32)
        positions = np.asarray(batch.points, np.float32)
        colours = np.asarray(batch.colours, np.float32)
        first = len(faces)
        mesh.polygons.foreach_get("normal", normals[first : first + len(batch.faces)].ravel())
        start = 0
        for face in batch.faces:
            i = len(faces)
            ids = list(face)
            faces.append(tuple(k + len(vertices) for k in ids))
            if len(ids) == 4:
                corners[i], tints[i], obj_uv = positions[ids], colours[ids], grid
            elif len(ids) > 4:
                # Enclose worn caps in an oriented rectangle. Sampling
                # their centroid would light a whole stone through a gap.
                p = positions[ids]
                e = np.roll(p, -1, axis=0) - p
                u = e[np.argmax(np.sum(e * e, axis=1))]
                u = u / max(np.linalg.norm(u), 1e-8)
                axes = np.stack([u, np.cross(normals[i], u)])
                xy = (p - p[0]) @ axes.T
                low = xy.min(axis=0)
                span = np.maximum(xy.max(axis=0) - low, 1e-7)
                obj_uv = (xy - low) / span
                corners[i] = p[0] + (low + grid * span) @ axes
                tints[i] = colours[ids].mean(axis=0)
            else:
                corners[i], tints[i], obj_uv = positions[ids].mean(axis=0), colours[ids].mean(axis=0), 0.5
            uv[start : start + len(face)] = (
                np.array([i % columns, i // columns]) * edge + 0.5 + (edge - 1) * obj_uv
            ) / size
            start += len(face)
        vertices.extend(batch.points)
        mesh.uv_layers.new(name="Atlas").data.foreach_set("uv", uv.ravel())
        mesh.uv_layers[0].active_render = True
        mesh.uv_layers.active_index = 0
    v, u = np.mgrid[:edge, :edge].astype(np.float32) / (edge - 1)
    weights = np.stack([(1 - u) * (1 - v), u * (1 - v), u * v, (1 - u) * v], axis=-1).reshape(edge * edge, 4)
    points = weights @ corners
    albedo = (weights @ tints) * 0.76

    def pack(data):
        channels = data.shape[-1]
        pixels = np.zeros((rows * columns, edge * edge, channels), np.float32)
        pixels[:count] = data
        return (
            pixels.reshape(rows, columns, edge, edge, channels)
            .transpose(0, 2, 1, 3, 4)
            .reshape(size[1], size[0], channels)
        )

    surface = BVHTree.FromPolygons(vertices, faces)
    # Inset the perimeter a little so rays start on the intended face.
    sites = 0.95 * points + 0.05 * corners.mean(axis=1, keepdims=True)
    direct = irradiance(sites, normals[:, None, :], lights, surface)
    visibility, bounce = exchange(surface, direct, albedo, corners, normals, sky, ground, ambient)
    # Leave the bounce of permanent sources in the chart. Where a real
    # point light supplies some of the direct light, reserve that portion
    # for the moving specular highlight and the actors crossing its pool.
    for lamp in live:
        x, y, z = lamp["position"]
        delta = np.array([x, -z, y], np.float32) - sites
        d2 = np.maximum(0.0001, np.sum(delta * delta, axis=-1))
        nl = np.maximum(0, np.sum(delta * normals[:, None, :], axis=-1)) / np.sqrt(d2)
        fade = np.maximum(0, 1 - (d2 / lamp["range"] ** 2) ** 2)
        flux = lamp["intensity"] * nl * fade**2 / np.maximum(d2, max(0.01, (lamp["size"] * 0.5) ** 2))
        direct -= flux[..., None] * np.array(hex_to_linear(lamp["color"])) / math.pi
    direct = np.maximum(0, direct)
    # The bake uses a coarse albedo to estimate what reaches the next
    # surface. The final receiver uses its full resolution albedo at run time.
    materials = list(dict.fromkeys(batch.mat for batch in batches))
    for material in materials:
        material["blood_irradiance"] = True
    light = radiance((direct + weights @ bounce) * 0.25)
    emission(materials, pack(light), lossless=True, strength=4)
    occlusion(materials, pack(weights @ visibility[..., None])[..., 0])
    return surface
