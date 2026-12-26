"""Procedural surfaces, transform animation and glTF export shared by the court builders."""

import json
import math
import os
import random
import struct
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Vector

TAU = math.tau
# Small textures are enough for things a few centimetres high on the screen. The courtyard asks for more.
TEX_SIZE = int(os.environ.get("TEX", "256"))


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    random.seed(42)


def hex_to_linear(code):
    ch = [int(code[i : i + 2], 16) / 255.0 for i in (1, 3, 5)]
    return [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in ch]


def rgb(code):
    return np.array([int(code[i : i + 2], 16) / 255.0 for i in (1, 3, 5)], dtype=np.float64)


def mix(a, b, t):
    return a * (1.0 - t[..., None]) + b * t[..., None]


def smoothstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def smooth_noise(w, h, cells_x, cells_y, seed):
    grid = np.random.default_rng(seed).random((cells_y, cells_x))
    y, x = np.mgrid[0:h, 0:w]
    fx, fy = x / w * cells_x, y / h * cells_y
    ix, iy = fx.astype(int), fy.astype(int)
    tx, ty = fx - ix, fy - iy
    tx = tx * tx * (3.0 - 2.0 * tx)
    ty = ty * ty * (3.0 - 2.0 * ty)
    at = lambda a, b: grid[b % cells_y, a % cells_x]
    return (at(ix, iy) * (1.0 - tx) + at(ix + 1, iy) * tx) * (1.0 - ty) + (
        at(ix, iy + 1) * (1.0 - tx) + at(ix + 1, iy + 1) * tx
    ) * ty


def fbm(seed, *cells, n=TEX_SIZE):
    total = np.zeros((n, n), dtype=np.float64)
    weight_sum = 0.0
    for i, c in enumerate(cells):
        cx, cy = c if isinstance(c, tuple) else (c, c)
        w = 0.5**i
        total += smooth_noise(n, n, cx, cy, seed + i * 17) * w
        weight_sum += w
    return total / weight_sum


def compute_ao(height, depth):
    n = height.shape[0]
    f = np.hypot(*np.meshgrid(np.fft.fftfreq(n), np.fft.fftfreq(n)))
    waves = np.fft.fft2(height)
    out = np.ones_like(height)
    for r in (0.006, 0.018, 0.045):
        soft = np.fft.ifft2(waves * np.exp(-2.0 * (np.pi * f * r * n) ** 2)).real
        out *= np.exp(-1.4 * depth * np.maximum(soft - height, 0.0) / r)
    return np.clip(out, 0.25, 1.0)


def make_image(name, pixels, non_color=False, lossless=False):
    h, w, _ = pixels.shape
    img = bpy.data.images.new(name, w, h, alpha=False)
    rgba = np.concatenate([np.clip(pixels, 0.0, 1.0), np.ones((h, w, 1))], axis=2)
    img.pixels.foreach_set(rgba.ravel().astype(np.float32))
    img.pack()
    # AUTO uses the source extension. Keep packed charts lossless and
    # compress the larger repeating patterns, without writing sidecar files.
    if not lossless:
        img.filepath_raw = name + ".jpg"
    if non_color:
        img.colorspace_settings.name = "Non-Color"
    return img


def get_gltf_ao_group():
    group = bpy.data.node_groups.get("glTF Material Output")
    if group is None:
        group = bpy.data.node_groups.new("glTF Material Output", "ShaderNodeTree")
        group.interface.new_socket("Occlusion", in_out="INPUT", socket_type="NodeSocketFloat")
    return group


def pbr_surface(
    name,
    color,
    height,
    rough,
    metal=0.0,
    depth=0.4,
    glow=None,
    glow_strength=1.0,
    coat=None,
):
    """Build a Principled BSDF material with packed Albedo, Normal, ORM, AO, and optional Emission."""
    n = height.shape[0]
    dx = (np.roll(height, -1, 1) - np.roll(height, 1, 1)) * n * 0.25 * depth
    dy = (np.roll(height, -1, 0) - np.roll(height, 1, 0)) * n * 0.25 * depth
    normal = np.stack([-dx, -dy, np.ones_like(dx)], axis=2)
    normal = normal / np.linalg.norm(normal, axis=2, keepdims=True) * 0.5 + 0.5
    normal = np.clip(normal + np.random.default_rng(7).uniform(-0.35, 0.35, normal.shape) / 255.0, 0.0, 1.0)

    grid = lambda v: np.broadcast_to(np.asarray(v, dtype=np.float64), (n, n))
    ao = compute_ao(height, depth * 0.7)
    orm = np.stack([ao, np.clip(grid(rough), 0.06, 0.98), np.clip(grid(metal), 0.0, 1.0)], axis=2)

    m = bpy.data.materials.new(name)
    m.use_nodes = True
    tree = m.node_tree
    bsdf = tree.nodes["Principled BSDF"]

    def tex_node(kind, pixels, non_color=True):
        t = tree.nodes.new("ShaderNodeTexImage")
        t.image = make_image(f"{name}_{kind}", pixels, non_color=non_color)
        return t

    t_col = tex_node("col", color, non_color=False)
    tree.links.new(t_col.outputs["Color"], bsdf.inputs["Base Color"])

    t_nrm = tex_node("nrm", normal, non_color=True)
    nmap = tree.nodes.new("ShaderNodeNormalMap")
    nmap.inputs["Strength"].default_value = 0.65
    tree.links.new(t_nrm.outputs["Color"], nmap.inputs["Color"])
    tree.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])

    t_orm = tex_node("orm", orm, non_color=True)
    sep = tree.nodes.new("ShaderNodeSeparateColor")
    tree.links.new(t_orm.outputs["Color"], sep.inputs["Color"])
    tree.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
    tree.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])

    ao_out = tree.nodes.new("ShaderNodeGroup")
    ao_out.node_tree = get_gltf_ao_group()
    tree.links.new(sep.outputs["Red"], ao_out.inputs["Occlusion"])

    if coat is not None:
        # One linear texture for coverage (R) and the second roughness (G).
        # The liquid fills the pores so its normal follows less of the grain.
        coverage, polish, relief = coat
        film = tex_node("coat", np.stack([grid(coverage), grid(polish), grid(0.0)], axis=2))
        rg = tree.nodes.new("ShaderNodeSeparateColor")
        tree.links.new(film.outputs["Color"], rg.inputs["Color"])
        tree.links.new(rg.outputs["Red"], bsdf.inputs["Coat Weight"])
        tree.links.new(rg.outputs["Green"], bsdf.inputs["Coat Roughness"])
        coat_normal = tree.nodes.new("ShaderNodeNormalMap")
        coat_normal.inputs["Strength"].default_value = relief
        tree.links.new(t_nrm.outputs["Color"], coat_normal.inputs["Color"])
        tree.links.new(coat_normal.outputs["Normal"], bsdf.inputs["Coat Normal"])

    if glow is not None:
        t_glow = tex_node("glow", glow, non_color=False)
        tree.links.new(t_glow.outputs["Color"], bsdf.inputs["Emission Color"])
        bsdf.inputs["Emission Strength"].default_value = glow_strength

    return m


def mat_bronze(name="bronze", light="#c98448", dark="#6e4120", seed=231):
    brush = fbm(seed, (6, 28), (14, 72))
    patina = smoothstep(0.55, 0.78, fbm(seed + 19, 5, 13, 30))
    bare = mix(rgb(dark), rgb(light), np.clip(brush * 0.7 + 0.2, 0.0, 1.0))
    col = mix(bare, rgb("#537d6b"), patina * 0.32)
    height = brush * 0.004 + patina * 0.005
    rough = 0.30 + 0.20 * brush + 0.35 * patina
    metal = 0.85 * (1.0 - 0.65 * patina)
    return pbr_surface(name, col, height, rough, metal=metal, depth=0.9)


def mat_simple_gloss(name, color_hex, rough=0.12, metal=0.0, glow_hex=None, glow_strength=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    bsdf = m.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (*hex_to_linear(color_hex), 1.0)
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = metal
    if glow_hex is not None and glow_strength > 0.0:
        bsdf.inputs["Emission Color"].default_value = (*hex_to_linear(glow_hex), 1.0)
        bsdf.inputs["Emission Strength"].default_value = glow_strength
    return m


def export_glb(path, skin=False, charts=()):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    part = path[:-4] + ".part.glb"
    bpy.ops.export_scene.gltf(
        filepath=part,
        export_format="GLB",
        export_yup=True,
        export_apply=True,
        export_animations=bool(bpy.data.actions),
        export_animation_mode="SCENE",
        export_anim_slide_to_zero=True,
        export_anim_scene_split_object=False,
        export_skins=skin,
        export_morph=False,
        export_image_format="AUTO",
        export_image_quality=88,
        export_draco_mesh_compression_enable=False,
        export_extras=True,
        export_vertex_color="ACTIVE",
        export_cameras=False,
        export_lights=False,
    )
    if charts:
        # Blender's linear filter exports as LINEAR_MIPMAP_LINEAR. These
        # independent per-face tiles require glTF LINEAR at every distance.
        data = Path(part).read_bytes()
        size = struct.unpack_from("<I", data, 12)[0]
        scene = json.loads(data[20 : 20 + size])
        filters = scene.setdefault("samplers", [])
        sampler = len(filters)
        filters.append({"minFilter": 9729, "magFilter": 9729})
        textures = scene["textures"]
        tiled = {
            m["pbrMetallicRoughness"]["metallicRoughnessTexture"]["index"]
            for m in scene["materials"]
            if "metallicRoughnessTexture" in m.get("pbrMetallicRoughness", {})
        }
        for mat in charts:
            material = next(m for m in scene["materials"] if m["name"] == mat.name)
            for key in ("emissiveTexture", "occlusionTexture"):
                slot = material[key]["index"]
                # Blender packs equal-sized UV1 occlusion and UV0 roughness
                # into one image. Share the bytes, but keep the tiled mips.
                if slot in tiled:
                    material[key]["index"] = len(textures)
                    textures.append(dict(textures[slot], sampler=sampler))
                else:
                    textures[slot]["sampler"] = sampler
        text = json.dumps(scene, separators=(",", ":"), ensure_ascii=False).encode()
        text += b" " * (-len(text) % 4)
        header = bytearray(data[:20])
        struct.pack_into("<II", header, 8, len(data) + len(text) - size, len(text))
        Path(part).write_bytes(header + text + data[20 + size :])
    os.replace(part, path)
    print(f"EXPORTED: {path} ({os.path.getsize(path) / 1024:.1f} KB)")


def loop(obj, seconds, turn=(0, 0, 0), sway=(0, 0, 0), lift=0.0, grow=0.0):
    """Endless movement: whole turns, a swing there and back, a rise and a swelling, in `seconds`."""
    scene = bpy.context.scene
    scene.render.fps = 24
    scene.frame_start, scene.frame_end = 1, 1 + LOOP * 24
    base, rounds = obj.location.copy(), LOOP / seconds
    for f in range(scene.frame_start, scene.frame_end + 1, 2):
        t = (f - 1) / (LOOP * 24) * rounds
        wave = math.sin(t * TAU)
        obj.rotation_euler = [t * TAU * turn[k] + wave * sway[k] for k in range(3)]
        obj.location = base + Vector((0, 0, wave * lift))
        obj.scale = [1 + wave * grow] * 3
        for path in ("rotation_euler", "location", "scale"):
            obj.keyframe_insert(path, frame=f)


def socket(name, at):
    """A named empty. Blood can attach effects to it without a mesh or draw call."""
    point = bpy.data.objects.new(name, None)
    bpy.context.scene.collection.objects.link(point)
    point.location = at


def pivot(obj, at):
    """Moves the point an object turns around, and leaves the object where it is."""
    obj.data.transform(Matrix.Translation(-Vector(at)))
    obj.location = at
    return obj


# Seconds that every movement of a model must fit into a whole number of times.
LOOP = 4
