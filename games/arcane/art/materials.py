"""Shared procedural PBR textures, mesh helpers, and glTF export for Arcane TD PoC.

Follows blood-3d/examples/observatory/model.py so every surface carries
height-derived normal maps, FFT multi-scale occlusion + roughness + metallic
(ORM), and optional glow/vertex-color shading — never flat plastic primitives.
"""
import math
import os
import random

import bmesh
import bpy
import numpy as np
from mathutils import Euler, Matrix, Vector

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
    return (
        (at(ix, iy) * (1.0 - tx) + at(ix + 1, iy) * tx) * (1.0 - ty)
        + (at(ix, iy + 1) * (1.0 - tx) + at(ix + 1, iy + 1) * tx) * ty
    )


def fbm(seed, *cells, n=TEX_SIZE):
    total = np.zeros((n, n), dtype=np.float64)
    weight_sum = 0.0
    for i, c in enumerate(cells):
        cx, cy = c if isinstance(c, tuple) else (c, c)
        w = 0.5 ** i
        total += smooth_noise(n, n, cx, cy, seed + i * 17) * w
        weight_sum += w
    return total / weight_sum


def voronoi_cells(count, seed, jitter=0.28, size=TEX_SIZE):
    rnd = np.random.default_rng(seed)
    y, x = np.mgrid[0:size, 0:size] / size
    best = np.full((size, size), 9.0)
    second = np.full((size, size), 9.0)
    cell_id = np.zeros((size, size), dtype=int)
    for j in range(count):
        for i in range(count):
            cx = (i + 0.5 * (j % 2) + 0.5 + rnd.uniform(-jitter, jitter)) / count
            cy = (j + 0.5 + rnd.uniform(-jitter, jitter) * 0.85) / count
            dx = (x - cx + 0.5) % 1.0 - 0.5
            dy = (y - cy + 0.5) % 1.0 - 0.5
            d = np.hypot(dx, dy) * count
            closer = d < best
            second = np.where(closer, best, np.minimum(second, d))
            cell_id = np.where(closer, j * count + i, cell_id)
            best = np.where(closer, d, best)
    return best, second - best, cell_id


def compute_ao(height, depth):
    n = height.shape[0]
    f = np.hypot(*np.meshgrid(np.fft.fftfreq(n), np.fft.fftfreq(n)))
    waves = np.fft.fft2(height)
    out = np.ones_like(height)
    for r in (0.006, 0.018, 0.045):
        soft = np.fft.ifft2(waves * np.exp(-2.0 * (np.pi * f * r * n) ** 2)).real
        out *= np.exp(-1.4 * depth * np.maximum(soft - height, 0.0) / r)
    return np.clip(out, 0.25, 1.0)


def make_image(name, pixels, non_color=False):
    h, w, _ = pixels.shape
    img = bpy.data.images.new(name, w, h, alpha=False)
    rgba = np.concatenate([np.clip(pixels, 0.0, 1.0), np.ones((h, w, 1))], axis=2)
    img.pixels.foreach_set(rgba.ravel().astype(np.float32))
    img.pack()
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
    use_vcol=False,
    alpha=1.0,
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
    bsdf.inputs["Alpha"].default_value = alpha
    if alpha < 0.99:
        m.blend_method = "BLEND"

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

    if glow is not None:
        t_glow = tex_node("glow", glow, non_color=False)
        tree.links.new(t_glow.outputs["Color"], bsdf.inputs["Emission Color"])
        bsdf.inputs["Emission Strength"].default_value = glow_strength

    return m


# ---------------------------------------------------------------------------
# Stylized Arcane Fantasy Material Palette
# ---------------------------------------------------------------------------

def mat_sandstone(name="sandstone", light="#ebd6b3", dark="#b59469", seed=101, scale_cells=6):
    big = fbm(seed, 4, 9, 20)
    fine = fbm(seed + 50, 36, 84)
    _, edge, cid = voronoi_cells(scale_cells, seed + 19, jitter=0.22)
    seam = smoothstep(0.0, 0.08, edge)
    tone_var = np.random.default_rng(seed + 7).uniform(-0.08, 0.08, scale_cells * scale_cells)[cid]
    t = np.clip(big * 0.65 + fine * 0.35 + tone_var, 0.0, 1.0)
    col = mix(rgb(dark), rgb(light), t) * (0.76 + 0.24 * seam)[..., None]
    height = big * 0.014 + fine * 0.004 + seam * 0.012
    rough = 0.78 - 0.14 * big + (1.0 - seam) * 0.16
    return pbr_surface(name, col, height, rough, metal=0.0, depth=1.1, use_vcol=True)


def mat_gold(name="gold", light="#f3c96b", dark="#a87028", seed=201):
    y, x = np.mgrid[0:TEX_SIZE, 0:TEX_SIZE] / TEX_SIZE
    brush = fbm(seed, (4, 32), (8, 96))
    wear = fbm(seed + 31, 6, 15, 32)
    col = mix(rgb(dark), rgb(light), np.clip(wear * 0.6 + brush * 0.4, 0.0, 1.0))
    height = brush * 0.003 + wear * 0.004
    rough = 0.22 + 0.16 * (1.0 - wear) + 0.06 * brush
    return pbr_surface(name, col, height, rough, metal=0.50, depth=0.75, use_vcol=True)


def mat_bronze(name="bronze", light="#c98448", dark="#6e4120", seed=231):
    brush = fbm(seed, (6, 28), (14, 72))
    patina = smoothstep(0.55, 0.78, fbm(seed + 19, 5, 13, 30))
    bare = mix(rgb(dark), rgb(light), np.clip(brush * 0.7 + 0.2, 0.0, 1.0))
    col = mix(bare, rgb("#537d6b"), patina * 0.32)
    height = brush * 0.004 + patina * 0.005
    rough = 0.30 + 0.20 * brush + 0.35 * patina
    metal = 0.85 * (1.0 - 0.65 * patina)
    return pbr_surface(name, col, height, rough, metal=metal, depth=0.9, use_vcol=True)


def mat_basalt(name="basalt", light="#545663", dark="#2c2d36", seed=261):
    big = fbm(seed, 5, 12, 28)
    fine = fbm(seed + 41, 44, 96)
    _, edge, _ = voronoi_cells(8, seed + 13, jitter=0.35)
    crack = smoothstep(0.0, 0.05, edge)
    col = mix(rgb(dark), rgb(light), np.clip(big * 0.7 + fine * 0.3, 0.0, 1.0)) * (0.72 + 0.28 * crack)[..., None]
    height = big * 0.018 + fine * 0.005 + crack * 0.008
    return pbr_surface(name, col, height, 0.74 - 0.12 * big, metal=0.08, depth=1.2, use_vcol=True)


def mat_marble(name="marble", light="#eef4fa", dark="#b7c9dc", seed=301):
    y, x = np.mgrid[0:TEX_SIZE, 0:TEX_SIZE] / TEX_SIZE
    warp = fbm(seed, 3, 7, 16)
    vein = np.abs(np.sin((x * 3.0 + y * 2.0 + warp * 2.8) * TAU))
    vein = smoothstep(0.08, 0.35, vein)
    fine = fbm(seed + 29, 28, 64)
    col = mix(rgb("#8ea6bf"), mix(rgb(dark), rgb(light), np.clip(0.35 + warp * 0.65, 0.0, 1.0)), vein)
    height = warp * 0.006 + fine * 0.002 + vein * 0.003
    return pbr_surface(name, col, height, 0.36 + 0.14 * (1.0 - vein), metal=0.04, depth=0.8, use_vcol=True)


def mat_silver(name="silver", light="#dce8f4", dark="#8aa0b8", seed=331):
    brush = fbm(seed, (4, 30), (10, 80))
    wear = fbm(seed + 17, 6, 18)
    col = mix(rgb(dark), rgb(light), np.clip(wear * 0.65 + brush * 0.35, 0.0, 1.0))
    return pbr_surface(name, col, brush * 0.003, 0.22 + 0.14 * brush, metal=0.92, depth=0.7, use_vcol=True)


def mat_crystal(name, base_hex, glow_hex, strength=2.6, seed=401):
    y, x = np.mgrid[0:TEX_SIZE, 0:TEX_SIZE] / TEX_SIZE
    facets = fbm(seed, 5, 11, 24)
    sparkle = smoothstep(0.55, 0.92, fbm(seed + 23, 18, 42))
    grad = np.clip(0.35 + 0.65 * y + (facets - 0.5) * 0.25, 0.0, 1.0)
    col = mix(rgb(base_hex), rgb(glow_hex), grad)
    glow = mix(rgb(base_hex) * 0.45, rgb(glow_hex), np.clip(grad * 0.75 + sparkle * 0.45, 0.0, 1.0))
    height = facets * 0.006 + sparkle * 0.003
    return pbr_surface(name, col, height, 0.10 + 0.08 * (1.0 - facets), metal=0.05, depth=0.6, glow=glow, glow_strength=strength, use_vcol=True)


def mat_slime(name="emerald_slime", seed=501):
    y, x = np.mgrid[0:TEX_SIZE, 0:TEX_SIZE] / TEX_SIZE
    wobble = fbm(seed, 4, 9, 18)
    bubbles = smoothstep(0.72, 0.92, fbm(seed + 37, 14, 28))
    grad = np.clip(0.2 + 0.8 * y, 0.0, 1.0)
    deep = rgb("#1ea34c")
    bright = rgb("#7af05c")
    rim = rgb("#c6ff8c")
    col = mix(deep, bright, np.clip(grad * 0.7 + wobble * 0.3, 0.0, 1.0))
    col = mix(col, rim, bubbles * 0.55)
    glow = mix(rgb("#0d5c2b"), rgb("#45e05e"), np.clip(grad * 0.5 + bubbles * 0.5, 0.0, 1.0))
    height = wobble * 0.004 + bubbles * 0.003
    return pbr_surface(name, col, height, 0.09 + 0.06 * wobble, metal=0.0, depth=0.45, glow=glow, glow_strength=0.42, use_vcol=True)


def mat_mossy_stone(name="mossy_stone", seed=601, moss_amt=0.55):
    big = fbm(seed, 4, 10, 22)
    fine = fbm(seed + 19, 32, 76)
    _, edge, cid = voronoi_cells(6, seed + 41, jitter=0.32)
    seam = smoothstep(0.0, 0.07, edge)
    stone_col = mix(rgb("#6e655c"), rgb("#b2a492"), np.clip(big * 0.65 + fine * 0.35, 0.0, 1.0)) * (0.72 + 0.28 * seam)[..., None]
    moss_mask = smoothstep(0.48, 0.70, fbm(seed + 71, 4, 11, 26)) * moss_amt
    moss_col = mix(rgb("#46872d"), rgb("#95cf40"), fine)
    col = mix(stone_col, moss_col, moss_mask)
    height = big * 0.018 + fine * 0.005 + seam * 0.01 + moss_mask * fine * 0.01
    rough = 0.84 - 0.10 * big + moss_mask * 0.12
    return pbr_surface(name, col, height, rough, metal=0.0, depth=1.25, use_vcol=True)


def mat_grass(name="emerald_grass", seed=701):
    # Procedural grass blade texture with rich stylized sunlit variation
    big = fbm(seed, 3, 7, 16)
    fine = fbm(seed + 23, 30, 72)
    blades = fbm(seed + 53, (12, 48), (28, 110))
    col = mix(rgb("#338534"), rgb("#86cc3d"), np.clip(big * 0.55 + blades * 0.45, 0.0, 1.0))
    col = mix(col, rgb("#b5df54"), smoothstep(0.68, 0.92, big) * 0.45)
    height = big * 0.010 + blades * 0.014 + fine * 0.004
    return pbr_surface(name, col, height, 0.80 - 0.10 * blades, metal=0.0, depth=1.1, use_vcol=True)


def mat_earth(name="earth_cliff", seed=741):
    y, x = np.mgrid[0:TEX_SIZE, 0:TEX_SIZE] / TEX_SIZE
    strata = fbm(seed, (4, 16), (10, 42))
    chips = fbm(seed + 19, 24, 60)
    col = mix(rgb("#5e3f2a"), rgb("#a6774d"), np.clip(strata * 0.7 + chips * 0.3, 0.0, 1.0))
    height = strata * 0.022 + chips * 0.008
    return pbr_surface(name, col, height, 0.88, metal=0.0, depth=1.3, use_vcol=True)


def mat_goblin_skin(name="goblin_skin", seed=801):
    big = fbm(seed, 5, 12, 24)
    fine = fbm(seed + 13, 32, 68)
    col = mix(rgb("#568f2c"), rgb("#9ad145"), np.clip(big * 0.65 + fine * 0.35, 0.0, 1.0))
    return pbr_surface(name, col, big * 0.005 + fine * 0.002, 0.56 + 0.14 * fine, metal=0.0, depth=0.6, use_vcol=True)


def mat_fabric(name, dark_hex, light_hex, seed=851):
    weave = fbm(seed, (24, 24), (64, 64))
    folds = fbm(seed + 29, 4, 10, 20)
    col = mix(rgb(dark_hex), rgb(light_hex), np.clip(folds * 0.65 + weave * 0.35, 0.0, 1.0))
    return pbr_surface(name, col, folds * 0.010 + weave * 0.004, 0.82 + 0.10 * weave, metal=0.0, depth=0.85, use_vcol=True)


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


# ---------------------------------------------------------------------------
# Geometry & UV Helpers
# ---------------------------------------------------------------------------

def box_uv_project(bm, scale=1.0):
    uv_layer = bm.loops.layers.uv.verify()
    for face in bm.faces:
        n = face.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for loop in face.loops:
            co = loop.vert.co * scale
            if az >= ax and az >= ay:
                u, v = co.x, co.y
            elif ax >= ay and ax >= az:
                u, v = co.y, co.z
            else:
                u, v = co.x, co.z
            loop[uv_layer].uv = (u, v)


def paint_vertical_gradient(bm, z_min, z_max, bot_tint=(0.76, 0.72, 0.70), top_tint=(1.05, 1.03, 1.0)):
    col_layer = bm.loops.layers.color.verify()
    span = max(z_max - z_min, 1e-4)
    for face in bm.faces:
        for loop in face.loops:
            t = max(0.0, min(1.0, (loop.vert.co.z - z_min) / span))
            r = min(1.0, bot_tint[0] + (top_tint[0] - bot_tint[0]) * t)
            g = min(1.0, bot_tint[1] + (top_tint[1] - bot_tint[1]) * t)
            b = min(1.0, bot_tint[2] + (top_tint[2] - bot_tint[2]) * t)
            loop[col_layer] = (r, g, b, 1.0)


def create_obj_from_bmesh(name, bm, mat, smooth=True, uv_scale=1.0, vcol_grad=False, bot_tint=(0.86, 0.82, 0.78), top_tint=(1.0, 1.0, 1.0), spherical_uv=False):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    if spherical_uv:
        uv_layer = bm.loops.layers.uv.verify()
        for face in bm.faces:
            for loop in face.loops:
                co = loop.vert.co
                u = 0.5 + math.atan2(co.y, co.x) / TAU
                v = max(0.0, min(1.0, co.z * 0.95))
                loop[uv_layer].uv = (u, v)
    elif uv_scale > 0:
        box_uv_project(bm, scale=uv_scale)
    if vcol_grad and len(bm.verts) > 0:
        zs = [v.co.z for v in bm.verts]
        paint_vertical_gradient(bm, min(zs), max(zs), bot_tint=bot_tint, top_tint=top_tint)

    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()

    if smooth:
        mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))
    mesh.update()

    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    obj.data.materials.append(mat)
    return obj


def add_beveled_cylinder(bm, r_bot, r_top, z0, z1, segs=24, bevel=0.025, center=(0, 0)):
    cx, cy = center
    rings = []
    if bevel > 0 and (z1 - z0) > bevel * 2.5:
        profile = [
            (r_bot - bevel * 0.7, z0),
            (r_bot, z0 + bevel * 0.7),
            (r_top, z1 - bevel * 0.7),
            (r_top - bevel * 0.7, z1),
        ]
    else:
        profile = [(r_bot, z0), (r_top, z1)]

    for r, z in profile:
        ring = []
        for i in range(segs):
            a = TAU * i / segs
            ring.append(bm.verts.new((cx + math.cos(a) * r, cy + math.sin(a) * r, z)))
        rings.append(ring)

    for k in range(len(rings) - 1):
        r0, r1 = rings[k], rings[k + 1]
        for i in range(segs):
            j = (i + 1) % segs
            bm.faces.new((r0[i], r0[j], r1[j], r1[i]))

    bm.faces.new(list(reversed(rings[0])))
    bm.faces.new(rings[-1])


def add_lathe(bm, profile_rz, segs=28, center=(0, 0), cap_bot=True, cap_top=True):
    """profile_rz: list of (radius, z) from bottom to top."""
    cx, cy = center
    rings = []
    for r, z in profile_rz:
        ring = []
        for i in range(segs):
            a = TAU * i / segs
            ring.append(bm.verts.new((cx + math.cos(a) * r, cy + math.sin(a) * r, z)))
        rings.append(ring)

    for k in range(len(rings) - 1):
        r0, r1 = rings[k], rings[k + 1]
        for i in range(segs):
            j = (i + 1) % segs
            bm.faces.new((r0[i], r0[j], r1[j], r1[i]))

    if cap_bot and profile_rz[0][0] > 1e-4:
        bm.faces.new(list(reversed(rings[0])))
    if cap_top and profile_rz[-1][0] > 1e-4:
        bm.faces.new(rings[-1])


def add_beveled_box(bm, size, center=(0, 0, 0), rot_euler=(0, 0, 0), bevel=0.02, segments=2):
    sx, sy, sz = size
    mat = Matrix.Translation(center) @ Euler(rot_euler, "XYZ").to_matrix().to_4x4() @ Matrix.Diagonal((sx, sy, sz, 1.0))
    ret = bmesh.ops.create_cube(bm, size=1.0, matrix=mat)
    verts = ret["verts"]
    edges = list({e for v in verts for e in v.link_edges})
    if bevel > 0:
        bmesh.ops.bevel(bm, geom=edges, offset=bevel, segments=segments, affect="EDGES", clamp_overlap=True)


def add_crystal(bm, radius, height, sides=6, center=(0, 0, 0), rot_euler=(0, 0, 0), top_ratio=0.58):
    """Faceted double-terminated crystal with crisp edges."""
    mat = Matrix.Translation(center) @ Euler(rot_euler, "XYZ").to_matrix().to_4x4()
    z_bot = -height * (1.0 - top_ratio)
    z_top = height * top_ratio
    z_mid_lo = z_bot * 0.35
    z_mid_hi = z_top * 0.35

    v_bot = bm.verts.new(mat @ Vector((0, 0, z_bot)))
    v_top = bm.verts.new(mat @ Vector((0, 0, z_top)))
    ring_lo = []
    ring_hi = []
    for i in range(sides):
        a = TAU * i / sides
        r_lo = radius * (0.94 + 0.08 * (i % 2))
        r_hi = radius * (1.02 - 0.05 * (i % 2))
        ring_lo.append(bm.verts.new(mat @ Vector((math.cos(a) * r_lo, math.sin(a) * r_lo, z_mid_lo))))
        ring_hi.append(bm.verts.new(mat @ Vector((math.cos(a) * r_hi, math.sin(a) * r_hi, z_mid_hi))))

    for i in range(sides):
        j = (i + 1) % sides
        bm.faces.new((v_bot, ring_lo[j], ring_lo[i]))
        bm.faces.new((ring_lo[i], ring_lo[j], ring_hi[j], ring_hi[i]))
        bm.faces.new((ring_hi[i], ring_hi[j], v_top))


def add_torus(bm, major_r, minor_r, major_segs=36, minor_segs=14, center=(0, 0, 0), rot_euler=(0, 0, 0)):
    mat = Matrix.Translation(center) @ Euler(rot_euler, "XYZ").to_matrix().to_4x4()
    rings = []
    for i in range(major_segs):
        theta = TAU * i / major_segs
        ct, st = math.cos(theta), math.sin(theta)
        ring = []
        for j in range(minor_segs):
            phi = TAU * j / minor_segs
            r = major_r + minor_r * math.cos(phi)
            p = Vector((r * ct, r * st, minor_r * math.sin(phi)))
            ring.append(bm.verts.new(mat @ p))
        rings.append(ring)

    for i in range(major_segs):
        ni = (i + 1) % major_segs
        for j in range(minor_segs):
            nj = (j + 1) % minor_segs
            bm.faces.new((rings[i][j], rings[ni][j], rings[ni][nj], rings[i][nj]))


def add_uv_sphere(bm, radius, segs=24, rings=16, center=(0, 0, 0), scale=(1, 1, 1), rot_euler=(0, 0, 0)):
    mat = (
        Matrix.Translation(center)
        @ Euler(rot_euler, "XYZ").to_matrix().to_4x4()
        @ Matrix.Diagonal((scale[0], scale[1], scale[2], 1.0))
    )
    bmesh.ops.create_uvsphere(bm, u_segments=segs, v_segments=rings, radius=radius, matrix=mat)


def export_glb(path):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    part = path[:-4] + ".part.glb"
    bpy.ops.export_scene.gltf(
        filepath=part,
        export_format="GLB",
        export_yup=True,
        export_apply=True,
        export_animations=bool(bpy.data.actions),
        export_animation_mode="SCENE",
        export_anim_scene_split_object=False,
        export_skins=False,
        export_morph=False,
        export_image_format="JPEG",
        export_image_quality=88,
        export_draco_mesh_compression_enable=False,
        export_extras=True,
        export_vertex_color="ACTIVE",
        export_cameras=False,
        export_lights=False,
    )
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


def pivot(obj, at):
    """Moves the point an object turns around, and leaves the object where it is."""
    obj.data.transform(Matrix.Translation(-Vector(at)))
    obj.location = at
    return obj


# Seconds that every movement of a model must fit into a whole number of times.
LOOP = 4
