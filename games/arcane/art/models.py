"""The models of Arcane Courtyard, made from nothing but this file and materials.py.

Build them through the Blender MCP server, in a background Blender (execute_blender_code_for_cli):
    import sys; sys.path.insert(0, ".../games/arcane/art"); import models; models.build("slime")
Set the environment variable TEX to 512 before the import for "arena". The others use 256.
"""
import math
import os
import random
import sys

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from materials import (
    TAU,
    add_beveled_box,
    add_beveled_cylinder,
    add_crystal,
    add_lathe,
    add_torus,
    add_uv_sphere,
    clear_scene,
    create_obj_from_bmesh,
    export_glb,
    mat_basalt,
    mat_bronze,
    mat_crystal,
    mat_earth,
    mat_fabric,
    mat_goblin_skin,
    mat_gold,
    mat_grass,
    mat_marble,
    mat_mossy_stone,
    mat_sandstone,
    mat_silver,
    mat_simple_gloss,
    mat_slime,
    loop,
    pivot,
)


def path_point(t):
    """Returns (x, z) in the game for t in [0, 1].
    Note: Blender (x, y, z) -> glTF (x, z, -y), so Blender_y = -glTF_z!
    """
    x = -10.0 + 20.0 * t
    z = -3.2 * math.sin(TAU * t) * math.sin(math.pi * t)
    return x, z


def path_tangent(t, eps=1e-4):
    t0 = max(0.0, t - eps)
    t1 = min(1.0, t + eps)
    x0, z0 = path_point(t0)
    x1, z1 = path_point(t1)
    dx, dz = x1 - x0, z1 - z0
    ln = math.hypot(dx, dz) or 1.0
    return dx / ln, dz / ln


def build_turret_arcane(out_path):
    clear_scene()
    sand = mat_sandstone("arcane_sandstone", light="#edd8b4", dark="#b28e63", seed=105, scale_cells=5)
    gold = mat_gold("arcane_gold", light="#f7d272", dark="#d09a3c", seed=205)
    crystal = mat_crystal("arcane_crystal", "#8e2de2", "#e65cff", strength=1.4, seed=405)
    rune_glow = mat_crystal("arcane_rune_glow", "#9c3ff0", "#e99cff", strength=2.6, seed=415)

    # 1. Carved circular rune stone base + octagonal stepped sandstone tower body
    bm_stone = bmesh.new()
    # Grounded circular slab with beveled rim
    add_beveled_cylinder(bm_stone, 0.72, 0.70, 0.0, 0.13, segs=24, bevel=0.03)
    # 8 carved wedge bevel slabs around circular dais
    for i in range(8):
        a = TAU * i / 8.0
        add_beveled_box(
            bm_stone,
            size=(0.32, 0.18, 0.11),
            center=(math.cos(a) * 0.56, math.sin(a) * 0.56, 0.065),
            rot_euler=(0, 0, a),
            bevel=0.025,
        )
    # Tapered octagonal wizard pedestal
    add_beveled_cylinder(bm_stone, 0.46, 0.34, 0.12, 0.92, segs=8, bevel=0.03)
    # Flared upper crown capital
    add_beveled_cylinder(bm_stone, 0.36, 0.44, 0.88, 1.06, segs=8, bevel=0.025)
    # 4 corner stone crenellations framing the floating crystal socket
    for i in range(4):
        a = TAU * i / 4.0 + math.pi / 4.0
        add_beveled_box(
            bm_stone,
            size=(0.15, 0.15, 0.20),
            center=(math.cos(a) * 0.33, math.sin(a) * 0.33, 1.11),
            rot_euler=(0, 0, a),
            bevel=0.025,
        )
    create_obj_from_bmesh(
        "ArcanePedestal",
        bm_stone,
        sand,
        smooth=False,
        uv_scale=0.85,
        bot_tint=(0.76, 0.70, 0.64),
        top_tint=(1.04, 1.0, 0.96),
    )

    # 2. Brushed gold trim: corner buttresses, base collar, upper crown, interlocking astrolabe rings
    bm_gold = bmesh.new()
    # Base golden collar band
    add_beveled_cylinder(bm_gold, 0.50, 0.48, 0.11, 0.20, segs=8, bevel=0.02)
    # Upper golden rim band
    add_beveled_cylinder(bm_gold, 0.45, 0.46, 0.94, 1.02, segs=8, bevel=0.015)
    # 4 vertical golden corner ribs + diamond inlays
    for i in range(4):
        a = TAU * i / 4.0 + math.pi / 4.0
        add_beveled_box(
            bm_gold,
            size=(0.11, 0.11, 0.78),
            center=(math.cos(a) * 0.39, math.sin(a) * 0.39, 0.54),
            rot_euler=(0, 0, a),
            bevel=0.02,
        )
        # Crown corner spike cap
        add_crystal(
            bm_gold,
            radius=0.085,
            height=0.22,
            sides=4,
            center=(math.cos(a) * 0.34, math.sin(a) * 0.34, 1.20),
            rot_euler=(0, 0, a),
            top_ratio=0.65,
        )
    # 4 decorative diamond gold inlays on cardinal faces
    for i in range(4):
        a = TAU * i / 4.0
        add_beveled_box(
            bm_gold,
            size=(0.05, 0.16, 0.22),
            center=(math.cos(a) * 0.38, math.sin(a) * 0.38, 0.56),
            rot_euler=(0.0, 0.0, a),
            bevel=0.012,
        )
    create_obj_from_bmesh(
        "ArcaneGoldTrim",
        bm_gold,
        gold,
        smooth=True,
        uv_scale=1.1,
        bot_tint=(0.82, 0.76, 0.68),
        top_tint=(1.05, 1.02, 0.96),
    )

    # 3. Separate animated top group: interlocking gold astrolabe rings (named clearly for the game spin!)
    bm_rings = bmesh.new()
    add_torus(bm_rings, 0.42, 0.036, 36, 14, center=(0, 0, 1.66), rot_euler=(0.55, 0.25, 0.0))
    add_torus(bm_rings, 0.35, 0.030, 32, 12, center=(0, 0, 1.66), rot_euler=(-0.62, 0.48, 0.4))
    # Small gold studs on outer ring
    for i in range(4):
        a = TAU * i / 4.0
        p = Euler((0.55, 0.25, 0.0), "XYZ").to_matrix() @ Vector((math.cos(a) * 0.42, math.sin(a) * 0.42, 0))
        add_uv_sphere(bm_rings, 0.052, 12, 8, center=(p.x, p.y, 1.66 + p.z))
    rings = create_obj_from_bmesh("ArcaneRings", bm_rings, gold, smooth=True, uv_scale=1.4, vcol_grad=False)
    loop(rings, 4, turn=(0, 0, 1))

    # 4. Glowing violet rune disc in socket
    bm_disc = bmesh.new()
    add_beveled_cylinder(bm_disc, 0.25, 0.23, 1.03, 1.09, segs=16, bevel=0.015)
    create_obj_from_bmesh("ArcaneSocketGlow", bm_disc, rune_glow, smooth=True, uv_scale=1.0, vcol_grad=False)

    # 5. Faceted floating violet-magenta Arcane Crystal + tiny orbiting shards
    bm_crys = bmesh.new()
    add_crystal(bm_crys, radius=0.23, height=0.76, sides=6, center=(0, 0, 1.66), top_ratio=0.56)
    # 3 tiny orbiting arcane shards
    for i in range(3):
        a = TAU * i / 3.0 + 0.4
        add_crystal(
            bm_crys,
            radius=0.052,
            height=0.16,
            sides=5,
            center=(math.cos(a) * 0.50, math.sin(a) * 0.50, 1.62 + 0.12 * math.sin(i * 2.1)),
            rot_euler=(0.25, -0.2, a),
        )
    gem = create_obj_from_bmesh("ArcaneCrystal", bm_crys, crystal, smooth=False, uv_scale=1.0, vcol_grad=False)
    loop(gem, 2, turn=(0, 0, -0.5), lift=0.06)

    export_glb(out_path)


def build_enemy_slime(out_path):
    clear_scene()
    slime_mat = mat_slime("slime_jelly", seed=511)
    eye_white = mat_simple_gloss("eye_white", "#ffffff", rough=0.08)
    eye_pupil = mat_simple_gloss("eye_pupil", "#1a1824", rough=0.05)
    mouth_dark = mat_simple_gloss("mouth_dark", "#0f3d21", rough=0.35)
    tongue_pink = mat_simple_gloss("tongue_pink", "#ff6b8b", rough=0.25)
    star_gold = mat_crystal("slime_star", "#f5a623", "#ffe66d", strength=1.4, seed=525)

    # 1. Sculpted plump glossy emerald jelly body with cute rounded gumdrop dome + wavy skirt
    bm_body = bmesh.new()
    rings = 28
    segs = 36
    vert_rings = []
    for r_idx in range(rings + 1):
        v = r_idx / rings  # 0 at bottom, 1 at top
        if r_idx == 0:
            rad, z = 0.42, 0.0
        elif r_idx == rings:
            rad, z = 0.002, 0.88
        else:
            # Smooth rounded gumdrop profile: cos/sin dome with gentle flared wavy skirt at base
            phi = v * math.pi * 0.5  # 0..pi/2 from equator/base to rounded dome crown
            base_r = 0.45 * math.cos(phi * 0.96) + 0.08 * math.sin(v * math.pi)
            skirt_r = 0.12 * math.exp(-v * 6.0) * math.sin(min(1.0, v * 8.0) * math.pi * 0.5)
            rad = max(0.004, base_r + skirt_r)
            z = 0.88 * math.sin(phi) ** 0.92

        ring = []
        for s_idx in range(segs):
            a = TAU * s_idx / segs
            lobe_amp = 0.08 * math.exp(-v * 4.5) * (0.3 if r_idx == 0 else 1.0)
            lobe = 1.0 + lobe_amp * math.sin(a * 5.0 + 0.4)
            ring.append(bm_body.verts.new((math.cos(a) * rad * lobe, math.sin(a) * rad * lobe, z)))
        vert_rings.append(ring)

    for r_idx in range(rings):
        r0, r1 = vert_rings[r_idx], vert_rings[r_idx + 1]
        for s_idx in range(segs):
            ns = (s_idx + 1) % segs
            bm_body.faces.new((r0[s_idx], r0[ns], r1[ns], r1[s_idx]))

    bm_body.faces.new(list(reversed(vert_rings[0])))
    bm_body.faces.new(vert_rings[-1])

    # Add 3 floating glossy jelly bubbles near the sides for playful silhouette
    add_uv_sphere(bm_body, 0.068, 16, 12, center=(0.56, 0.04, 0.54))
    add_uv_sphere(bm_body, 0.042, 14, 10, center=(0.64, -0.02, 0.70))
    add_uv_sphere(bm_body, 0.050, 14, 10, center=(-0.54, 0.08, 0.44))

    create_obj_from_bmesh(
        "SlimeBody",
        bm_body,
        slime_mat,
        smooth=True,
        uv_scale=0,
        spherical_uv=True,
    )

    # 2. Big goofy mismatched expressive eyes facing -Y in Blender (= +Z forward in glTF/the game)
    bm_whites = bmesh.new()
    add_uv_sphere(bm_whites, 0.135, 20, 14, center=(-0.165, -0.39, 0.54), scale=(1.0, 0.55, 1.08))
    add_uv_sphere(bm_whites, 0.112, 20, 14, center=(0.165, -0.39, 0.57), scale=(1.0, 0.55, 1.06))
    create_obj_from_bmesh("SlimeEyeWhites", bm_whites, eye_white, smooth=True, uv_scale=0)

    bm_pupils = bmesh.new()
    add_uv_sphere(bm_pupils, 0.058, 16, 12, center=(-0.14, -0.46, 0.53), scale=(1.0, 0.45, 1.0))
    add_uv_sphere(bm_pupils, 0.048, 16, 12, center=(0.145, -0.455, 0.57), scale=(1.0, 0.45, 1.0))
    create_obj_from_bmesh("SlimePupils", bm_pupils, eye_pupil, smooth=True, uv_scale=0)

    bm_catch = bmesh.new()
    add_uv_sphere(bm_catch, 0.021, 10, 8, center=(-0.165, -0.486, 0.56))
    add_uv_sphere(bm_catch, 0.018, 10, 8, center=(0.125, -0.480, 0.595))
    create_obj_from_bmesh("SlimeEyeCatchlights", bm_catch, eye_white, smooth=True, uv_scale=0)

    # 3. Happy cheerful open grin nestled cleanly on the front curve
    bm_mouth = bmesh.new()
    add_uv_sphere(bm_mouth, 0.12, 18, 12, center=(0.0, -0.465, 0.34), scale=(1.22, 0.34, 0.65))
    create_obj_from_bmesh("SlimeMouth", bm_mouth, mouth_dark, smooth=True, uv_scale=0)

    bm_tongue = bmesh.new()
    add_uv_sphere(bm_tongue, 0.072, 14, 10, center=(0.0, -0.49, 0.30), scale=(1.05, 0.34, 0.40))
    create_obj_from_bmesh("SlimeTongue", bm_tongue, tongue_pink, smooth=True, uv_scale=0)

    # 4. Cute golden star-pebble nestled near its lower flank
    bm_star = bmesh.new()
    for i in range(5):
        a = TAU * i / 5.0
        add_crystal(
            bm_star,
            radius=0.036,
            height=0.14,
            sides=4,
            center=(0.25 + math.cos(a) * 0.038, -0.455, 0.21 + math.sin(a) * 0.038),
            rot_euler=(math.pi / 2.0, a, 0.0),
        )
    create_obj_from_bmesh("SlimeStar", bm_star, star_gold, smooth=False, uv_scale=1.0)

    export_glb(out_path)


def build_turret_pyro(out_path):
    clear_scene()
    sand = mat_sandstone("pyro_sandstone", light="#d4b996", dark="#8e7152", seed=121, scale_cells=6)
    bronze = mat_bronze("pyro_bronze", light="#d98c4a", dark="#6e3c1b", seed=221)
    basalt = mat_basalt("pyro_basalt", light="#5c5761", dark="#2c2a33", seed=271)
    embers = mat_crystal("pyro_embers", "#d93b0b", "#ffae2b", strength=3.2, seed=421)
    flame = mat_crystal("pyro_flame", "#ff5500", "#ffd23a", strength=1.7, seed=431)

    # Stone dais base
    bm_base = bmesh.new()
    add_beveled_cylinder(bm_base, 0.72, 0.70, 0.0, 0.13, segs=24, bevel=0.03)
    for i in range(8):
        a = TAU * i / 8.0
        add_beveled_box(
            bm_base,
            size=(0.30, 0.16, 0.10),
            center=(math.cos(a) * 0.56, math.sin(a) * 0.56, 0.06),
            rot_euler=(0, 0, a),
            bevel=0.02,
        )
    create_obj_from_bmesh("PyroBase", bm_base, sand, smooth=False, uv_scale=0.9)

    # Dark basalt cauldron belly (lathe bowl)
    bm_bowl = bmesh.new()
    profile = [
        (0.28, 0.18),
        (0.46, 0.28),
        (0.57, 0.48),
        (0.58, 0.68),
        (0.51, 0.86),
        (0.46, 0.94),
        (0.39, 0.94),
        (0.38, 0.74),
        (0.05, 0.72),
    ]
    add_lathe(bm_bowl, profile, segs=28, cap_bot=True, cap_top=False)
    create_obj_from_bmesh("PyroCauldron", bm_bowl, basalt, smooth=True, uv_scale=1.0)

    # Heavy bronze rim, lower collar, 4 clawed feet, 4 curved iron-bronze ribs & side rings
    bm_bronze = bmesh.new()
    # Thick mortar lip ring
    add_torus(bm_bronze, 0.46, 0.075, 32, 14, center=(0, 0, 0.94))
    # Lower cauldron belt
    add_torus(bm_bronze, 0.48, 0.055, 28, 12, center=(0, 0, 0.30))
    # 4 clawed bronze feet + vertical shoulder ribs + rivets
    for i in range(4):
        a = TAU * i / 4.0 + math.pi / 4.0
        ca, sa = math.cos(a), math.sin(a)
        # Foot block + 3 toes
        add_beveled_box(bm_bronze, (0.20, 0.18, 0.22), center=(ca * 0.42, sa * 0.42, 0.20), rot_euler=(0, 0, a), bevel=0.03)
        for toe in (-0.32, 0.0, 0.32):
            ta = a + toe
            add_uv_sphere(bm_bronze, 0.06, 12, 8, center=(math.cos(ta) * 0.54, math.sin(ta) * 0.54, 0.14), scale=(1.2, 0.85, 0.7))
        # Curved rib strap hugging belly
        add_beveled_box(bm_bronze, (0.09, 0.12, 0.58), center=(ca * 0.54, sa * 0.54, 0.60), rot_euler=(0, 0.14, a), bevel=0.02)
        # Side handle ring on cardinal sides
        ha = TAU * i / 4.0
        add_torus(bm_bronze, 0.11, 0.028, 18, 10, center=(math.cos(ha) * 0.58, math.sin(ha) * 0.58, 0.66), rot_euler=(math.pi / 2.0, 0.0, ha + math.pi / 2.0))
    create_obj_from_bmesh("PyroBronzeTrim", bm_bronze, bronze, smooth=True, uv_scale=1.1)

    # Glowing molten coals bed inside mortar
    bm_coals = bmesh.new()
    add_beveled_cylinder(bm_coals, 0.39, 0.37, 0.72, 0.86, segs=18, bevel=0.02)
    rng = random.Random(77)
    for _ in range(14):
        r = rng.uniform(0.0, 0.30)
        a = rng.uniform(0.0, TAU)
        add_uv_sphere(bm_coals, rng.uniform(0.065, 0.105), 10, 8, center=(math.cos(a) * r, math.sin(a) * r, 0.88 + rng.uniform(-0.02, 0.05)), scale=(1.1, 0.9, 0.75))
    create_obj_from_bmesh("PyroEmbers", bm_coals, embers, smooth=False, uv_scale=1.2)

    # Stylized hovering fireball orb with sculpted flame tongues (animated in the game!)
    bm_fire = bmesh.new()
    add_uv_sphere(bm_fire, 0.24, 18, 14, center=(0, 0, 1.38), scale=(1.0, 1.0, 1.12))
    # Swirling flame wisps rising from fireball
    add_crystal(bm_fire, 0.16, 0.52, sides=6, center=(0.03, 0.02, 1.62), rot_euler=(0.18, -0.22, 0.3), top_ratio=0.72)
    add_crystal(bm_fire, 0.11, 0.36, sides=5, center=(-0.12, 0.08, 1.54), rot_euler=(-0.35, 0.25, 1.1), top_ratio=0.70)
    add_crystal(bm_fire, 0.09, 0.30, sides=5, center=(0.13, -0.09, 1.50), rot_euler=(0.30, 0.35, 2.2), top_ratio=0.70)
    fire = create_obj_from_bmesh("PyroFireball", bm_fire, flame, smooth=True, uv_scale=1.0)
    loop(pivot(fire, (0, 0, 1.38)), 1, turn=(0, 0, 0.25), lift=0.05, grow=0.08)

    export_glb(out_path)


def build_turret_frost(out_path):
    clear_scene()
    marble = mat_marble("frost_marble", light="#f0f6fc", dark="#b2c6db", seed=311)
    silver = mat_silver("frost_silver", light="#e2effc", dark="#8aa3bd", seed=341)
    ice = mat_crystal("frost_ice", "#1ba8e8", "#a8f3ff", strength=2.8, seed=441)
    frost_glow = mat_crystal("frost_core", "#26c6ff", "#ccf8ff", strength=2.4, seed=451)

    # Stepped circular marble base + crisp tapered square-beveled obelisk pedestal
    bm_marble = bmesh.new()
    add_beveled_cylinder(bm_marble, 0.72, 0.69, 0.0, 0.13, segs=24, bevel=0.03)
    add_beveled_box(bm_marble, (0.86, 0.86, 0.14), center=(0, 0, 0.19), bevel=0.03)
    # Tapered 4-sided obelisk shaft
    add_beveled_cylinder(bm_marble, 0.44, 0.30, 0.24, 0.96, segs=4, bevel=0.03)
    # Flared frost crown collar
    add_beveled_cylinder(bm_marble, 0.32, 0.44, 0.92, 1.10, segs=4, bevel=0.025)
    create_obj_from_bmesh("FrostPedestal", bm_marble, marble, smooth=False, uv_scale=0.9)

    # Brushed silver corner fins & 4 crystalline ice-fang brackets
    bm_silver = bmesh.new()
    add_beveled_cylinder(bm_silver, 0.46, 0.44, 0.24, 0.32, segs=4, bevel=0.02)
    for i in range(4):
        a = TAU * i / 4.0 + math.pi / 4.0
        ca, sa = math.cos(a), math.sin(a)
        # Corner silver buttress
        add_beveled_box(bm_silver, (0.10, 0.14, 0.68), center=(ca * 0.34, sa * 0.34, 0.58), rot_euler=(0, 0, a), bevel=0.02)
        # Angled crown spire bracket
        add_crystal(bm_silver, 0.095, 0.38, sides=4, center=(ca * 0.35, sa * 0.35, 1.18), rot_euler=(0, 0.22, a), top_ratio=0.72)
    create_obj_from_bmesh("FrostSilverTrim", bm_silver, silver, smooth=False, uv_scale=1.1)

    # Glowing frost rune socket + inset chevrons
    bm_glow = bmesh.new()
    add_beveled_cylinder(bm_glow, 0.26, 0.24, 1.07, 1.13, segs=8, bevel=0.015)
    for i in range(4):
        a = TAU * i / 4.0
        add_crystal(bm_glow, 0.07, 0.20, sides=4, center=(math.cos(a) * 0.33, math.sin(a) * 0.33, 0.64), rot_euler=(0, 0, a))
    create_obj_from_bmesh("FrostRunes", bm_glow, frost_glow, smooth=False, uv_scale=1.0)

    # Tall faceted glacial cyan ice prism + 4 hovering shards (animated in the game!)
    bm_ice = bmesh.new()
    add_crystal(bm_ice, 0.24, 0.96, sides=6, center=(0, 0, 1.74), top_ratio=0.60)
    for i in range(4):
        a = TAU * i / 4.0 + 0.35
        add_crystal(
            bm_ice,
            0.062,
            0.26,
            sides=5,
            center=(math.cos(a) * 0.44, math.sin(a) * 0.44, 1.62 + 0.14 * (i % 2)),
            rot_euler=(0.28, -0.18, a),
            top_ratio=0.62,
        )
    prism = create_obj_from_bmesh("FrostPrism", bm_ice, ice, smooth=False, uv_scale=1.0)
    loop(prism, 4, turn=(0, 0, 1), lift=0.05)

    export_glb(out_path)


def build_enemy_goblin(out_path):
    clear_scene()
    skin = mat_goblin_skin("goblin_skin", seed=811)
    hat_purple = mat_fabric("goblin_hat", "#4d2c7a", "#8d5ad4", seed=821)
    tunic_brown = mat_fabric("goblin_tunic", "#4f3220", "#8a5a3a", seed=831)
    gold = mat_gold("goblin_buckle", light="#f5cc66", dark="#d09a3c", seed=841)
    eye_yellow = mat_simple_gloss("goblin_eye_y", "#ffe44d", rough=0.08, glow_hex="#ffd52e", glow_strength=0.35)
    pupil = mat_simple_gloss("goblin_pupil", "#1b1420", rough=0.05)
    tooth = mat_simple_gloss("goblin_tooth", "#fff8e8", rough=0.22)
    mouth_dark = mat_simple_gloss("goblin_mouth", "#2e1218", rough=0.45)

    # Skin: big expressive head, chunky hooked nose, oversized floppy pointed ears, cheeky limbs
    bm_skin = bmesh.new()
    # Head (big stylized Brawl-Stars proportion!)
    add_uv_sphere(bm_skin, 0.28, 22, 16, center=(0.0, -0.04, 0.88), scale=(1.08, 0.96, 0.92))
    # Goofy prominent pointy nose
    add_uv_sphere(bm_skin, 0.08, 14, 10, center=(0.0, -0.32, 0.84), scale=(0.85, 1.35, 0.72))
    # Huge floppy pointed goblin ears sticking out left & right
    for side in (-1.0, 1.0):
        add_crystal(
            bm_skin,
            radius=0.095,
            height=0.46,
            sides=6,
            center=(side * 0.36, -0.02, 0.90),
            rot_euler=(0.15, side * 1.38, -side * 0.22),
            top_ratio=0.72,
        )
    # Scrawny legs in mid-scurry stride (grounded at z=0!)
    add_uv_sphere(bm_skin, 0.075, 12, 10, center=(-0.13, -0.08, 0.16), scale=(0.9, 1.0, 2.0))
    add_uv_sphere(bm_skin, 0.075, 12, 10, center=(0.13, 0.09, 0.18), scale=(0.9, 1.0, 1.9))
    # Big goofy bare feet
    add_uv_sphere(bm_skin, 0.085, 12, 8, center=(-0.14, -0.15, 0.055), scale=(1.0, 1.65, 0.65))
    add_uv_sphere(bm_skin, 0.085, 12, 8, center=(0.14, 0.04, 0.065), scale=(1.0, 1.65, 0.65))
    # Cheeky waving arms & hands
    add_uv_sphere(bm_skin, 0.062, 12, 8, center=(-0.27, -0.10, 0.56), scale=(0.85, 1.0, 1.9), rot_euler=(0.55, 0.35, 0.0))
    add_uv_sphere(bm_skin, 0.062, 12, 8, center=(0.27, 0.05, 0.54), scale=(0.85, 1.0, 1.9), rot_euler=(-0.45, -0.35, 0.0))
    add_uv_sphere(bm_skin, 0.072, 12, 8, center=(-0.31, -0.22, 0.47))
    add_uv_sphere(bm_skin, 0.072, 12, 8, center=(0.31, 0.15, 0.45))
    create_obj_from_bmesh("GoblinSkin", bm_skin, skin, smooth=True, uv_scale=1.2)

    # Patched brown leather tunic + belt
    bm_tunic = bmesh.new()
    add_lathe(
        bm_tunic,
        [(0.24, 0.24), (0.22, 0.42), (0.19, 0.60), (0.14, 0.68)],
        segs=20,
        center=(0.0, 0.0),
    )
    # Cute puffed sleeves
    add_uv_sphere(bm_tunic, 0.095, 12, 8, center=(-0.22, -0.02, 0.61), scale=(1.0, 1.0, 0.9))
    add_uv_sphere(bm_tunic, 0.095, 12, 8, center=(0.22, 0.02, 0.61), scale=(1.0, 1.0, 0.9))
    create_obj_from_bmesh("GoblinTunic", bm_tunic, tunic_brown, smooth=True, uv_scale=1.2)

    # Oversized crooked purple wizard hat (signature playful silhouette!)
    bm_hat = bmesh.new()
    hat_tilt = Matrix.Translation((0.02, -0.02, 1.05)) @ Euler((0.12, 0.18, 0.08), "XYZ").to_matrix().to_4x4()
    # Wide floppy brim
    brim_r = 0.44
    segs = 26
    brim_top, brim_bot = [], []
    for i in range(segs):
        a = TAU * i / segs
        wave = 0.035 * math.sin(a * 3.0 + 0.5)
        r = brim_r * (0.94 + 0.08 * math.cos(a * 2.0))
        brim_bot.append(bm_hat.verts.new(hat_tilt @ Vector((math.cos(a) * r, math.sin(a) * r, wave - 0.025))))
        brim_top.append(bm_hat.verts.new(hat_tilt @ Vector((math.cos(a) * r, math.sin(a) * r, wave + 0.025))))
    for i in range(segs):
        j = (i + 1) % segs
        bm_hat.faces.new((brim_bot[i], brim_bot[j], brim_top[j], brim_top[i]))
    bm_hat.faces.new(list(reversed(brim_bot)))
    bm_hat.faces.new(brim_top)

    # Crooked bent wizard cone (4 stacked tilted rings!)
    cone_rings = []
    cone_spec = [
        (0.25, 0.02, 0.0, 0.0),
        (0.20, 0.22, 0.03, 0.02),
        (0.13, 0.44, 0.09, 0.06),
        (0.06, 0.60, 0.21, 0.10),
        (0.01, 0.68, 0.34, 0.14),
    ]
    for r, z, ox, oy in cone_spec:
        ring = []
        for i in range(18):
            a = TAU * i / 18
            p = hat_tilt @ Vector((ox + math.cos(a) * r, oy + math.sin(a) * r, z))
            ring.append(bm_hat.verts.new(p))
        cone_rings.append(ring)
    for k in range(len(cone_rings) - 1):
        r0, r1 = cone_rings[k], cone_rings[k + 1]
        for i in range(18):
            j = (i + 1) % 18
            bm_hat.faces.new((r0[i], r0[j], r1[j], r1[i]))
    bm_hat.faces.new(cone_rings[-1])
    create_obj_from_bmesh("GoblinHat", bm_hat, hat_purple, smooth=True, uv_scale=1.1)

    # Gold hat band & belt buckle
    bm_gold = bmesh.new()
    add_torus(bm_gold, 0.23, 0.032, 22, 10, center=(0.04, -0.01, 1.12), rot_euler=(0.12, 0.18, 0.08))
    add_beveled_box(bm_gold, (0.11, 0.06, 0.09), center=(0.0, -0.22, 0.42), bevel=0.015)
    create_obj_from_bmesh("GoblinGold", bm_gold, gold, smooth=True, uv_scale=1.4)

    # Big mischievous bright yellow eyes + dark pupils + toothy grin
    bm_eye = bmesh.new()
    add_uv_sphere(bm_eye, 0.072, 16, 12, center=(-0.11, -0.27, 0.90), scale=(1.0, 0.65, 1.05))
    add_uv_sphere(bm_eye, 0.072, 16, 12, center=(0.11, -0.27, 0.90), scale=(1.0, 0.65, 1.05))
    create_obj_from_bmesh("GoblinEyes", bm_eye, eye_yellow, smooth=True, uv_scale=0)

    bm_pup = bmesh.new()
    add_uv_sphere(bm_pup, 0.032, 12, 10, center=(-0.105, -0.315, 0.90))
    add_uv_sphere(bm_pup, 0.032, 12, 10, center=(0.105, -0.315, 0.90))
    create_obj_from_bmesh("GoblinPupils", bm_pup, pupil, smooth=True, uv_scale=0)

    bm_mouth = bmesh.new()
    add_uv_sphere(bm_mouth, 0.09, 14, 10, center=(0.0, -0.275, 0.76), scale=(1.35, 0.45, 0.55))
    create_obj_from_bmesh("GoblinMouth", bm_mouth, mouth_dark, smooth=True, uv_scale=0)

    bm_teeth = bmesh.new()
    add_crystal(bm_teeth, 0.022, 0.055, sides=4, center=(-0.055, -0.315, 0.78), rot_euler=(math.pi, 0, 0))
    add_crystal(bm_teeth, 0.022, 0.055, sides=4, center=(0.055, -0.315, 0.78), rot_euler=(math.pi, 0, 0))
    create_obj_from_bmesh("GoblinTeeth", bm_teeth, tooth, smooth=False, uv_scale=0)

    export_glb(out_path)


def build_enemy_golem(out_path, king=False):
    clear_scene()
    rock = mat_basalt("king_rock", light="#7a6a9c", dark="#3b2f58", seed=613) if king else mat_mossy_stone("golem_rock", seed=611, moss_amt=0.48)
    moss = mat_grass("golem_moss", seed=715)
    amber = mat_crystal("golem_eyes", "#ff7700", "#ffdd44", strength=3.4, seed=461)
    flower = mat_crystal("golem_flower", "#b0ff4d", "#ffff88", strength=1.5, seed=471)

    bm_rock = bmesh.new()
    # Broad heroic chunky boulder torso (deep 3D proportions so it reads solidly from all angles!)
    add_beveled_box(bm_rock, (0.76, 0.72, 0.58), center=(0.0, 0.02, 0.90), rot_euler=(0.05, 0, 0), bevel=0.12, segments=2)
    # Chunky waist boulder
    add_beveled_box(bm_rock, (0.52, 0.52, 0.30), center=(0.0, 0.02, 0.56), bevel=0.08, segments=2)
    # Tucked chunky jaw-head + heavy brow ridge
    add_beveled_box(bm_rock, (0.46, 0.48, 0.38), center=(0.0, -0.18, 1.24), bevel=0.08, segments=2)
    add_beveled_box(bm_rock, (0.50, 0.28, 0.14), center=(0.0, -0.34, 1.36), bevel=0.04, segments=2)
    # Huge rounded boulder shoulders
    add_beveled_box(bm_rock, (0.42, 0.44, 0.42), center=(-0.56, 0.0, 1.12), rot_euler=(0.0, -0.18, 0.12), bevel=0.10, segments=2)
    add_beveled_box(bm_rock, (0.42, 0.44, 0.42), center=(0.56, 0.0, 1.12), rot_euler=(0.0, 0.18, -0.12), bevel=0.10, segments=2)
    # Oversized stompy forearms + massive stone fists
    add_beveled_box(bm_rock, (0.34, 0.36, 0.38), center=(-0.66, -0.08, 0.78), rot_euler=(0.14, -0.10, 0.0), bevel=0.08, segments=2)
    add_beveled_box(bm_rock, (0.34, 0.36, 0.38), center=(0.66, -0.08, 0.78), rot_euler=(0.14, 0.10, 0.0), bevel=0.08, segments=2)
    add_beveled_box(bm_rock, (0.38, 0.42, 0.36), center=(-0.70, -0.15, 0.48), rot_euler=(0.08, 0.0, 0.15), bevel=0.09, segments=2)
    add_beveled_box(bm_rock, (0.38, 0.42, 0.36), center=(0.70, -0.15, 0.48), rot_euler=(0.08, 0.0, -0.15), bevel=0.09, segments=2)
    # Sturdy boulder thighs & stompy stone feet grounded cleanly at Z = 0
    add_beveled_box(bm_rock, (0.32, 0.38, 0.32), center=(-0.25, 0.0, 0.34), bevel=0.07, segments=2)
    add_beveled_box(bm_rock, (0.32, 0.38, 0.32), center=(0.25, 0.0, 0.34), bevel=0.07, segments=2)
    add_beveled_box(bm_rock, (0.34, 0.48, 0.24), center=(-0.27, -0.06, 0.12), bevel=0.06, segments=2)
    add_beveled_box(bm_rock, (0.34, 0.48, 0.24), center=(0.27, -0.06, 0.12), bevel=0.06, segments=2)
    create_obj_from_bmesh("GolemBody", bm_rock, rock, smooth=False, uv_scale=0.85)

    # Lush emerald moss cushions draped on shoulders & head + cute sprout stem
    bm_moss = bmesh.new()
    add_uv_sphere(bm_moss, 0.23, 14, 10, center=(0.56, 0.0, 1.34), scale=(1.1, 1.05, 0.50))
    add_uv_sphere(bm_moss, 0.20, 14, 10, center=(-0.56, 0.02, 1.32), scale=(1.05, 1.0, 0.48))
    add_uv_sphere(bm_moss, 0.19, 12, 10, center=(0.06, 0.04, 1.44), scale=(1.1, 1.0, 0.40))
    # Cute little sprout stem & twin leaves on right shoulder (homage to concept sheet!)
    add_beveled_cylinder(bm_moss, 0.024, 0.018, 1.36, 1.64, segs=8, bevel=0.0, center=(0.40, -0.02))
    add_uv_sphere(bm_moss, 0.07, 10, 8, center=(0.47, -0.02, 1.56), scale=(1.4, 0.65, 0.45), rot_euler=(0, -0.4, 0))
    add_uv_sphere(bm_moss, 0.062, 10, 8, center=(0.33, -0.02, 1.52), scale=(1.3, 0.65, 0.45), rot_euler=(0, 0.45, 0))
    create_obj_from_bmesh("GolemMoss", bm_moss, moss, smooth=True, uv_scale=1.2)

    # Tiny glowing flower blossom on top of sprout
    bm_fl = bmesh.new()
    add_uv_sphere(bm_fl, 0.058, 12, 8, center=(0.40, -0.02, 1.67))
    for i in range(5):
        a = TAU * i / 5.0
        add_uv_sphere(bm_fl, 0.044, 10, 8, center=(0.40 + math.cos(a) * 0.068, -0.02 + math.sin(a) * 0.068, 1.67), scale=(1.0, 1.0, 0.55))
    create_obj_from_bmesh("GolemFlower", bm_fl, flower, smooth=True, uv_scale=1.0)

    # Glowing warm amber eyes under heavy brow
    bm_eyes = bmesh.new()
    add_beveled_box(bm_eyes, (0.12, 0.07, 0.075), center=(-0.11, -0.41, 1.24), rot_euler=(0, 0.12, 0), bevel=0.015)
    add_beveled_box(bm_eyes, (0.12, 0.07, 0.075), center=(0.11, -0.41, 1.24), rot_euler=(0, -0.12, 0), bevel=0.015)
    create_obj_from_bmesh("GolemEyes", bm_eyes, amber, smooth=True, uv_scale=1.0)

    if king:
        gold = mat_gold("king_gold", light="#ffd75e", dark="#b0741f", seed=281)
        gem = mat_crystal("king_gem", "#e0205a", "#ff8ab0", strength=2.6, seed=475)
        bm_crown, bm_gem = bmesh.new(), bmesh.new()
        add_torus(bm_crown, 0.27, 0.05, 24, 10, center=(0.0, -0.14, 1.50))
        for i in range(8):
            a = TAU * i / 8.0
            at = (math.cos(a) * 0.27, -0.14 + math.sin(a) * 0.27, 1.64)
            add_crystal(bm_crown, 0.075, 0.42 if i % 2 == 0 else 0.28, sides=4, center=at, top_ratio=0.7)
        add_uv_sphere(bm_gem, 0.075, 12, 8, center=(0.0, -0.44, 1.52))
        for side in (-1, 1):
            add_crystal(bm_gem, 0.13, 0.5, sides=5, center=(side * 0.58, 0.08, 1.42), rot_euler=(0, side * 0.4, 0))
        create_obj_from_bmesh("KingCrown", bm_crown, gold, smooth=False, uv_scale=1.2)
        create_obj_from_bmesh("KingGems", bm_gem, gem, smooth=False, uv_scale=1.0)

    export_glb(out_path)


def build_pad(out_path):
    clear_scene()
    sand = mat_sandstone("pad_stone", light="#e4cfa8", dark="#a68a62", seed=151, scale_cells=5)
    gold = mat_gold("pad_gold", light="#f5ce69", dark="#d09a3c", seed=251)
    rune = mat_crystal("pad_rune", "#1ab8f5", "#9ef5ff", strength=2.6, seed=481)

    bm_stone = bmesh.new()
    add_beveled_cylinder(bm_stone, 0.86, 0.82, 0.0, 0.10, segs=24, bevel=0.025)
    for i in range(8):
        a = TAU * i / 8.0
        add_beveled_box(bm_stone, (0.28, 0.14, 0.08), center=(math.cos(a) * 0.76, math.sin(a) * 0.76, 0.045), rot_euler=(0, 0, a), bevel=0.02)
    create_obj_from_bmesh("PadStone", bm_stone, sand, smooth=False, uv_scale=0.9)

    bm_gold = bmesh.new()
    add_torus(bm_gold, 0.73, 0.032, 32, 10, center=(0, 0, 0.10))
    add_torus(bm_gold, 0.44, 0.022, 24, 10, center=(0, 0, 0.105))
    create_obj_from_bmesh("PadGold", bm_gold, gold, smooth=True, uv_scale=1.2)

    bm_rune = bmesh.new()
    add_torus(bm_rune, 0.58, 0.026, 28, 10, center=(0, 0, 0.105))
    add_beveled_cylinder(bm_rune, 0.26, 0.24, 0.08, 0.115, segs=16, bevel=0.01)
    for i in range(4):
        a = TAU * i / 4.0
        add_crystal(bm_rune, 0.065, 0.14, sides=4, center=(math.cos(a) * 0.72, math.sin(a) * 0.72, 0.11), rot_euler=(math.pi / 2.0, 0, a))
    create_obj_from_bmesh("PadRuneGlow", bm_rune, rune, smooth=True, uv_scale=1.0)

    export_glb(out_path)


def build_portal_gate(out_path):
    clear_scene()
    sand = mat_sandstone("portal_sand", light="#ebd6b0", dark="#a8885f", seed=161, scale_cells=6)
    gold = mat_gold("portal_gold", light="#f5cd69", dark="#d09a3c", seed=261)
    vortex = mat_crystal("portal_vortex", "#7b22e8", "#f08cff", strength=3.4, seed=491)

    bm_stone = bmesh.new()
    # Ground threshold platform
    add_beveled_box(bm_stone, (1.45, 2.90, 0.18), center=(0.0, 0.0, 0.09), bevel=0.04)
    # Left & right thick carved portal pillars (along Y in Blender -> Z in the game!)
    for side in (-1.0, 1.0):
        add_beveled_box(bm_stone, (0.76, 0.56, 1.95), center=(0.0, side * 1.12, 1.08), bevel=0.06)
        add_beveled_box(bm_stone, (0.94, 0.72, 0.28), center=(0.0, side * 1.12, 0.26), bevel=0.04)
        add_beveled_box(bm_stone, (0.90, 0.68, 0.22), center=(0.0, side * 1.12, 2.02), bevel=0.04)
    # Semicircular carved voussoir arch blocks spanning the top
    arch_segs = 11
    for i in range(arch_segs):
        a = math.pi * (i + 0.5) / arch_segs
        y = math.cos(a) * 1.12
        z = 2.02 + math.sin(a) * 1.12
        add_beveled_box(bm_stone, (0.74, 0.42, 0.52), center=(0.0, y, z), rot_euler=(a - math.pi / 2.0, 0.0, 0.0), bevel=0.045)
    # Prominent keystone
    add_beveled_box(bm_stone, (0.88, 0.48, 0.66), center=(0.0, 0.0, 3.24), bevel=0.05)
    create_obj_from_bmesh("PortalArch", bm_stone, sand, smooth=False, uv_scale=0.65)

    # Gold inner arch trim & keystone crystal frame
    bm_gold = bmesh.new()
    add_torus(bm_gold, 0.94, 0.055, 36, 12, center=(0.0, 0.0, 1.72), rot_euler=(0.0, math.pi / 2.0, 0.0))
    create_obj_from_bmesh("PortalGold", bm_gold, gold, smooth=True, uv_scale=1.0)

    # Swirling violet-magenta magical portal vortex disc + keystone gem
    bm_vortex = bmesh.new()
    add_beveled_cylinder(bm_vortex, 0.92, 0.92, -0.06, 0.06, segs=28, bevel=0.02)
    bmesh.ops.rotate(bm_vortex, cent=(0, 0, 0), matrix=Euler((0, math.pi / 2.0, 0), "XYZ").to_matrix(), verts=bm_vortex.verts)
    bmesh.ops.translate(bm_vortex, vec=(0.0, 0.0, 1.72), verts=bm_vortex.verts)
    swirl = create_obj_from_bmesh("PortalVortex", bm_vortex, vortex, smooth=True, uv_scale=0.7)
    loop(pivot(swirl, (0, 0, 1.72)), 4, turn=(1, 0, 0))

    export_glb(out_path)


def build_crystal_sanctum(out_path):
    clear_scene()
    sand = mat_sandstone("sanctum_sand", light="#eddab6", dark="#b5956b", seed=171, scale_cells=6)
    marble = mat_marble("sanctum_marble", light="#f4f8fc", dark="#c1d3e6", seed=321)
    gold = mat_gold("sanctum_gold", light="#f8d676", dark="#d09a3c", seed=271)
    crystal = mat_crystal("sanctum_crystal", "#1cb6f5", "#b5f8ff", strength=3.4, seed=495)

    # Stepped sunlit dais + stairs facing -X (towards approaching enemies)
    bm_dais = bmesh.new()
    add_beveled_cylinder(bm_dais, 1.55, 1.48, 0.0, 0.22, segs=24, bevel=0.04)
    add_beveled_cylinder(bm_dais, 1.22, 1.16, 0.20, 0.42, segs=24, bevel=0.035)
    # Approach steps on -X side
    add_beveled_box(bm_dais, (0.55, 1.15, 0.16), center=(-1.45, 0.0, 0.08), bevel=0.025)
    add_beveled_box(bm_dais, (0.45, 1.02, 0.30), center=(-1.16, 0.0, 0.15), bevel=0.025)
    create_obj_from_bmesh("SanctumDais", bm_dais, sand, smooth=False, uv_scale=0.7)

    # Flanking ivory marble monolith pillars
    bm_marble = bmesh.new()
    for side in (-1.0, 1.0):
        add_beveled_box(bm_marble, (0.42, 0.38, 1.55), center=(0.32, side * 1.18, 1.02), rot_euler=(side * -0.10, 0.0, 0.0), bevel=0.05)
        add_crystal(bm_marble, 0.24, 0.60, sides=4, center=(0.32, side * 1.22, 1.92), rot_euler=(side * -0.10, 0.0, math.pi / 4.0))
    create_obj_from_bmesh("SanctumPillars", bm_marble, marble, smooth=False, uv_scale=0.8)

    # Brushed gold halo arch & diamond crest framing the sanctum crystal
    bm_gold = bmesh.new()
    add_torus(bm_gold, 1.16, 0.065, 36, 14, center=(0.0, 0.0, 0.44))
    add_torus(bm_gold, 1.02, 0.065, 36, 14, center=(0.15, 0.0, 1.88), rot_euler=(0.0, math.pi / 2.0, 0.0))
    # Crown golden chevron at top of halo
    add_crystal(bm_gold, 0.24, 0.62, sides=4, center=(0.15, 0.0, 3.06), top_ratio=0.65)
    create_obj_from_bmesh("SanctumGold", bm_gold, gold, smooth=True, uv_scale=1.0)

    # Radiant Sanctum Crystal + glowing cyan rune pool + hovering shards
    bm_crys = bmesh.new()
    add_beveled_cylinder(bm_crys, 0.78, 0.75, 0.40, 0.48, segs=24, bevel=0.015)
    add_crystal(bm_crys, 0.44, 1.56, sides=6, center=(0.0, 0.0, 1.85), top_ratio=0.58)
    for i in range(4):
        a = TAU * i / 4.0 + math.pi / 4.0
        add_crystal(bm_crys, 0.11, 0.38, sides=5, center=(math.cos(a) * 0.72, math.sin(a) * 0.72, 1.65 + 0.18 * (i % 2)), rot_euler=(0.2, -0.2, a))
    heart = create_obj_from_bmesh("SanctumCrystal", bm_crys, crystal, smooth=False, uv_scale=0.9)
    loop(heart, 4, turn=(0, 0, 1), lift=0.05)

    export_glb(out_path)


def build_arena_courtyard(out_path):
    clear_scene()
    grass = mat_grass("courtyard_grass", seed=705)
    earth = mat_earth("courtyard_earth", seed=745)
    road_stone = mat_sandstone("courtyard_road", light="#f0dbb6", dark="#bc9c70", seed=181, scale_cells=7)
    trim_stone = mat_sandstone("courtyard_balustrade", light="#ead4ae", dark="#ae8d63", seed=191, scale_cells=5)
    foliage = mat_grass("courtyard_foliage", seed=777)
    flower_gold = mat_crystal("courtyard_flower_gold", "#ffbb33", "#fff088", strength=1.2, seed=488)
    flower_vio = mat_crystal("courtyard_flower_vio", "#b45aff", "#f0b8ff", strength=1.4, seed=489)

    # 1. Floating terraced courtyard island lawn (X in [-12.2, 12.2], Y in [-6.6, 6.6], Z_top = 0.0)
    bm_grass = bmesh.new()
    nx, ny = 48, 28
    x_min, x_max = -12.2, 12.2
    y_min, y_max = -6.6, 6.6
    top_grid = []
    for j in range(ny + 1):
        row = []
        v = j / ny
        wy = y_min + (y_max - y_min) * v
        for i in range(nx + 1):
            u = i / nx
            wx = x_min + (x_max - x_min) * u
            # Rounded courtyard corner chamfer for organic diorama silhouette
            dx = max(0.0, abs(wx) - 10.6) / 1.6
            dy = max(0.0, abs(wy) - 5.0) / 1.6
            corner_r = math.hypot(dx, dy)
            if corner_r > 1.0:
                s = 1.0 / corner_r
                px = math.copysign(10.6 + (abs(wx) - 10.6) * s, wx)
                py = math.copysign(5.0 + (abs(wy) - 5.0) * s, wy)
            else:
                px, py = wx, wy
            # Subtle gentle lawn undulation outside the path/pads, flat (0.0) near road & pads
            z = 0.0
            row.append(bm_grass.verts.new((px, py, z)))
        top_grid.append(row)

    for j in range(ny):
        for i in range(nx):
            bm_grass.faces.new((top_grid[j][i], top_grid[j][i + 1], top_grid[j + 1][i + 1], top_grid[j + 1][i]))

    # Grass lip overhang rim down to z = -0.34
    perim = []
    for i in range(nx):
        perim.append(top_grid[0][i])
    for j in range(ny):
        perim.append(top_grid[j][nx])
    for i in range(nx, 0, -1):
        perim.append(top_grid[ny][i])
    for j in range(ny, 0, -1):
        perim.append(top_grid[j][0])

    perim_xy = [(v.co.x, v.co.y) for v in perim]
    lip_verts = []
    for k, (px, py) in enumerate(perim_xy):
        wave = -0.32 - 0.12 * math.sin(k * 0.45)
        lip_verts.append(bm_grass.verts.new((px * 1.01, py * 1.01, wave)))
    for k in range(len(perim)):
        nk = (k + 1) % len(perim)
        bm_grass.faces.new((perim[nk], perim[k], lip_verts[k], lip_verts[nk]))

    create_obj_from_bmesh("CourtyardLawn", bm_grass, grass, smooth=True, uv_scale=0.35)

    # 2. Tapered rocky earth underside beneath the floating island diorama
    bm_earth = bmesh.new()
    rings_z = [(-0.28, 0.99), (-1.15, 0.92), (-2.35, 0.72), (-3.15, 0.42)]
    ring_verts = []
    for r_idx, (z_val, scale) in enumerate(rings_z):
        ring = []
        for k, (px, py) in enumerate(perim_xy):
            jitter = 1.0 + (0.04 * math.sin(k * 0.7 + r_idx * 1.9) if r_idx > 0 else 0.0)
            zj = z_val + (0.22 * math.cos(k * 0.55 + r_idx) if r_idx > 0 else 0.0)
            ring.append(bm_earth.verts.new((px * scale * jitter, py * scale * jitter, zj)))
        ring_verts.append(ring)

    for r_idx in range(len(ring_verts) - 1):
        r0, r1 = ring_verts[r_idx], ring_verts[r_idx + 1]
        for k in range(len(perim_xy)):
            nk = (k + 1) % len(perim_xy)
            bm_earth.faces.new((r0[nk], r0[k], r1[k], r1[nk]))
    bm_earth.faces.new(list(reversed(ring_verts[-1])))
    create_obj_from_bmesh("CourtyardEarth", bm_earth, earth, smooth=False, uv_scale=0.3)

    # 3. Carved warm sandstone winding flagstone road along EXACT shared S-curve!
    # Blender Y = -glTF Z!
    bm_road = bmesh.new()
    samples = 76
    half_w = 0.96
    curb_w = 0.14
    road_rings = []
    curb_left_rings = []
    curb_right_rings = []
    for s in range(samples + 1):
        t = s / samples
        gx, gz = path_point(t)
        tx, tz = path_tangent(t)
        # Normal perpendicular to tangent in XZ plane
        nx_p, nz_p = -tz, tx
        # Convert glTF (gx, gz) -> Blender (gx, -gz)
        cx, cy = gx, -gz
        bnx, bny = nx_p, -nz_p

        v_l = bm_road.verts.new((cx + bnx * half_w, cy + bny * half_w, 0.042))
        v_ml = bm_road.verts.new((cx + bnx * (half_w * 0.4), cy + bny * (half_w * 0.4), 0.052))
        v_mr = bm_road.verts.new((cx - bnx * (half_w * 0.4), cy - bny * (half_w * 0.4), 0.052))
        v_r = bm_road.verts.new((cx - bnx * half_w, cy - bny * half_w, 0.042))
        road_rings.append((v_l, v_ml, v_mr, v_r))

        # Raised beveled stone curbs bordering both sides of the winding road
        cl0 = bm_road.verts.new((cx + bnx * (half_w + curb_w), cy + bny * (half_w + curb_w), 0.0))
        cl1 = bm_road.verts.new((cx + bnx * (half_w + curb_w * 0.8), cy + bny * (half_w + curb_w * 0.8), 0.085))
        cl2 = bm_road.verts.new((cx + bnx * (half_w - 0.02), cy + bny * (half_w - 0.02), 0.085))
        curb_left_rings.append((cl0, cl1, cl2))

        cr0 = bm_road.verts.new((cx - bnx * (half_w - 0.02), cy - bny * (half_w - 0.02), 0.085))
        cr1 = bm_road.verts.new((cx - bnx * (half_w + curb_w * 0.8), cy - bny * (half_w + curb_w * 0.8), 0.085))
        cr2 = bm_road.verts.new((cx - bnx * (half_w + curb_w), cy - bny * (half_w + curb_w), 0.0))
        curb_right_rings.append((cr0, cr1, cr2))

    for s in range(samples):
        a0, a1, a2, a3 = road_rings[s]
        b0, b1, b2, b3 = road_rings[s + 1]
        bm_road.faces.new((a0, b0, b1, a1))
        bm_road.faces.new((a1, b1, b2, a2))
        bm_road.faces.new((a2, b2, b3, a3))

        l0, l1, l2 = curb_left_rings[s]
        nl0, nl1, nl2 = curb_left_rings[s + 1]
        bm_road.faces.new((l0, nl0, nl1, l1))
        bm_road.faces.new((l1, nl1, nl2, l2))
        bm_road.faces.new((l2, nl2, b0, a0))

        r0, r1, r2 = curb_right_rings[s]
        nr0, nr1, nr2 = curb_right_rings[s + 1]
        bm_road.faces.new((a3, b3, nr0, r0))
        bm_road.faces.new((r0, nr0, nr1, r1))
        bm_road.faces.new((r1, nr1, nr2, r2))

    create_obj_from_bmesh("CourtyardRoad", bm_road, road_stone, smooth=False, uv_scale=0.55)

    # 4. Ornate carved sandstone courtyard balustrades & corner pillars along north/south rims
    bm_wall = bmesh.new()
    for y_side in (-6.15, 6.15):
        # Continuous low stone plinth & top handrail
        add_beveled_box(bm_wall, (19.4, 0.36, 0.22), center=(0.0, y_side, 0.11), bevel=0.03)
        add_beveled_box(bm_wall, (19.4, 0.40, 0.14), center=(0.0, y_side, 0.74), bevel=0.03)
        # Carved pillars every 4.8 m + balusters between them
        for px in (-9.6, -4.8, 0.0, 4.8, 9.6):
            add_beveled_box(bm_wall, (0.56, 0.56, 0.96), center=(px, y_side, 0.48), bevel=0.05)
            add_beveled_box(bm_wall, (0.64, 0.64, 0.14), center=(px, y_side, 0.98), bevel=0.03)
        for bx in [x * 0.8 for x in range(-11, 12)]:
            if min(abs(bx - p) for p in (-9.6, -4.8, 0.0, 4.8, 9.6)) > 0.45:
                add_beveled_cylinder(bm_wall, 0.095, 0.085, 0.20, 0.68, segs=10, bevel=0.015, center=(bx, y_side))
    # Short decorative wing walls behind Portal & Sanctum corners
    for x_end in (-11.6, 11.6):
        for y_seg in (-4.4, 4.4):
            add_beveled_box(bm_wall, (0.48, 2.4, 0.72), center=(x_end, y_seg, 0.36), bevel=0.04)
    create_obj_from_bmesh("CourtyardBalustrades", bm_wall, trim_stone, smooth=False, uv_scale=0.6)

    # 5. Stylized lush bushes & arcane wildflowers framing the courtyard corners (outside play area!)
    bm_bush = bmesh.new()
    bush_spots = [
        (-10.5, 4.8, 0.75), (-10.8, -4.6, 0.82), (10.5, 4.7, 0.78), (10.8, -4.8, 0.72),
        (-8.6, -5.2, 0.58), (8.6, 5.2, 0.62), (-1.2, -5.3, 0.52), (1.2, 5.3, 0.55),
        (-7.6, 5.2, 0.48), (7.6, -5.2, 0.50),
    ]
    for bx, by, br in bush_spots:
        add_uv_sphere(bm_bush, br, 12, 10, center=(bx, by, br * 0.55), scale=(1.15, 1.05, 0.85))
        add_uv_sphere(bm_bush, br * 0.72, 10, 8, center=(bx + br * 0.55, by + br * 0.25, br * 0.42))
        add_uv_sphere(bm_bush, br * 0.65, 10, 8, center=(bx - br * 0.45, by - br * 0.30, br * 0.38))
    create_obj_from_bmesh("CourtyardBushes", bm_bush, foliage, smooth=True, uv_scale=0.9)

    bm_fl_g = bmesh.new()
    bm_fl_v = bmesh.new()
    flower_spots = [
        (-9.4, 4.5, 0), (-9.0, 4.9, 1), (-9.6, -4.4, 1), (-8.8, -4.7, 0),
        (9.4, 4.5, 1), (9.0, 4.9, 0), (9.5, -4.4, 0), (8.9, -4.8, 1),
        (-2.0, -5.1, 0), (-1.4, -5.0, 1), (2.0, 5.1, 1), (1.5, 5.0, 0),
        (-6.2, 4.8, 0), (6.2, -4.8, 1),
    ]
    for fx, fy, kind in flower_spots:
        target = bm_fl_g if kind == 0 else bm_fl_v
        add_uv_sphere(target, 0.11, 8, 6, center=(fx, fy, 0.12), scale=(1.0, 1.0, 0.6))
    create_obj_from_bmesh("CourtyardFlowersGold", bm_fl_g, flower_gold, smooth=True, uv_scale=1.0)
    create_obj_from_bmesh("CourtyardFlowersViolet", bm_fl_v, flower_vio, smooth=True, uv_scale=1.0)

    export_glb(out_path)


def build_turret_storm(out_path):
    clear_scene()
    sand = mat_sandstone("storm_sandstone", light="#e6d6ba", dark="#a08461", seed=131, scale_cells=5)
    slate = mat_basalt("storm_slate", light="#5b6f96", dark="#2b3654", seed=291)
    copper = mat_bronze("storm_copper", light="#f0a25c", dark="#8a4722", seed=241)
    spark = mat_crystal("storm_spark", "#ffb700", "#fff7a8", strength=3.2, seed=441)

    bm_base = bmesh.new()
    add_beveled_cylinder(bm_base, 0.72, 0.70, 0.0, 0.13, segs=24, bevel=0.03)
    for i in range(8):
        a = TAU * i / 8.0
        add_beveled_box(bm_base, (0.30, 0.17, 0.10), center=(math.cos(a) * 0.56, math.sin(a) * 0.56, 0.06), rot_euler=(0, 0, a), bevel=0.02)
    create_obj_from_bmesh("StormBase", bm_base, sand, smooth=False, uv_scale=0.9)

    # A dark column that gets thinner, held by four feet.
    bm_column = bmesh.new()
    add_lathe(bm_column, [(0.46, 0.12), (0.42, 0.26), (0.26, 0.44), (0.20, 1.02), (0.30, 1.16), (0.26, 1.24)], segs=20)
    for i in range(4):
        a = TAU * i / 4.0 + math.pi / 4.0
        add_beveled_box(bm_column, (0.26, 0.14, 0.34), center=(math.cos(a) * 0.40, math.sin(a) * 0.40, 0.26), rot_euler=(0, -0.35, a), bevel=0.03)
    create_obj_from_bmesh("StormColumn", bm_column, slate, smooth=True, uv_scale=1.0)

    # Fat copper coils and three prongs that hold the ball.
    bm_coil = bmesh.new()
    for k, (r, z) in enumerate([(0.36, 0.48), (0.33, 0.62), (0.30, 0.76), (0.27, 0.90), (0.25, 1.03)]):
        add_torus(bm_coil, r, 0.062 - k * 0.004, 26, 10, center=(0, 0, z))
    for i in range(3):
        a = TAU * i / 3.0
        add_crystal(bm_coil, 0.06, 0.62, sides=5, center=(math.cos(a) * 0.33, math.sin(a) * 0.33, 1.36), rot_euler=(0, 0.28, a), top_ratio=0.7)
    create_obj_from_bmesh("StormCoils", bm_coil, copper, smooth=True, uv_scale=1.2)

    bm_ball = bmesh.new()
    add_uv_sphere(bm_ball, 0.23, 18, 14, center=(0, 0, 1.72))
    for i in range(6):
        a = TAU * i / 6.0
        add_crystal(bm_ball, 0.05, 0.36, sides=4, center=(math.cos(a) * 0.26, math.sin(a) * 0.26, 1.72 + 0.1 * (i % 2)), rot_euler=(0, 1.2, a), top_ratio=0.8)
    ball = create_obj_from_bmesh("StormBall", bm_ball, spark, smooth=False, uv_scale=1.0)
    loop(pivot(ball, (0, 0, 1.72)), 1, turn=(0, 0, 0.5), grow=0.09)
    export_glb(out_path)


def build_enemy_bat(out_path):
    clear_scene()
    fur = mat_fabric("bat_fur", "#a8357f", "#f07ac0", seed=861)
    skin = mat_fabric("bat_wing", "#5b2a86", "#a45be0", seed=871)
    white = mat_simple_gloss("bat_white", "#fffaf0", rough=0.12)
    dark = mat_simple_gloss("bat_dark", "#1a1226", rough=0.08)

    # A fluffy ball with ears, feet and a nose. It faces -Y.
    bm_body = bmesh.new()
    add_uv_sphere(bm_body, 0.36, 22, 16, center=(0, 0, 0.42), scale=(1.05, 0.95, 0.98))
    for side in (-1, 1):
        add_crystal(bm_body, 0.13, 0.42, sides=6, center=(side * 0.21, 0.0, 0.76), rot_euler=(0, side * 0.3, 0), top_ratio=0.75)
        add_uv_sphere(bm_body, 0.07, 10, 8, center=(side * 0.13, -0.06, 0.06), scale=(1, 1.4, 0.7))
    create_obj_from_bmesh("BatBody", bm_body, fur, smooth=True, uv_scale=1.2)

    bm_white, bm_dark = bmesh.new(), bmesh.new()
    for side in (-1, 1):
        add_uv_sphere(bm_white, 0.13, 16, 12, center=(side * 0.14, -0.26, 0.50), scale=(1, 0.65, 1.1))
        add_uv_sphere(bm_dark, 0.06, 12, 10, center=(side * 0.12, -0.35, 0.49))
        add_crystal(bm_white, 0.032, 0.13, sides=4, center=(side * 0.07, -0.33, 0.30), rot_euler=(math.pi, 0, 0), top_ratio=0.7)
    add_uv_sphere(bm_dark, 0.07, 12, 8, center=(0, -0.325, 0.335), scale=(1.5, 0.4, 0.45))
    create_obj_from_bmesh("BatWhite", bm_white, white, smooth=True, uv_scale=0)
    create_obj_from_bmesh("BatDark", bm_dark, dark, smooth=True, uv_scale=0)

    # Scalloped wings, one object each, so that they can flap at the shoulder.
    edge = [(0.0, 0.10), (0.30, 0.26), (0.66, 0.30), (0.92, 0.12), (0.76, -0.12), (0.58, -0.05), (0.42, -0.24), (0.24, -0.10), (0.06, -0.16)]
    for side in (-1, 1):
        bm_wing = bmesh.new()
        top = [bm_wing.verts.new((side * x, 0.0, z + 0.02)) for x, z in edge]
        low = [bm_wing.verts.new((side * x, 0.05, z)) for x, z in edge]
        bm_wing.faces.new(top)
        bm_wing.faces.new(list(reversed(low)))
        for i in range(len(edge)):
            j = (i + 1) % len(edge)
            bm_wing.faces.new((top[j], top[i], low[i], low[j]))
        bmesh.ops.recalc_face_normals(bm_wing, faces=bm_wing.faces)
        wing = create_obj_from_bmesh("BatWing" + ("L" if side < 0 else "R"), bm_wing, skin, smooth=False, uv_scale=1.0)
        wing.location = (side * 0.28, 0.06, 0.48)
        loop(wing, 0.5, sway=(0, side * 0.65, 0))
    export_glb(out_path)


def build_decor(out_path):
    """Trees behind the lawn, mushrooms and crystals in the corners, and small islands floating around."""
    clear_scene()
    bark = mat_fabric("decor_bark", "#6b4426", "#a8764a", seed=881)
    leaf = mat_grass("decor_leaf", seed=787)
    cap = mat_fabric("decor_cap", "#c92f4c", "#ff6b7d", seed=891)
    cream = mat_simple_gloss("decor_cream", "#fff1d6", rough=0.6)
    gem = mat_crystal("decor_gem", "#2f8dff", "#a6f0ff", strength=2.0, seed=497)
    earth = mat_earth("decor_earth", seed=755)
    cloud = mat_simple_gloss("decor_cloud", "#ffffff", rough=1.0)
    bm = {k: bmesh.new() for k in ("bark", "leaf", "cap", "cream", "gem", "earth", "cloud")}
    rng = random.Random(12)

    def tree(x, y, z, s):
        add_lathe(bm["bark"], [(0.20 * s, z), (0.12 * s, z + 0.35 * s), (0.10 * s, z + 1.0 * s)], segs=8, center=(x, y))
        for dx, dy, dz, r in [(0, 0, 1.45, 0.62), (0.42, 0.1, 1.2, 0.42), (-0.42, -0.05, 1.25, 0.44), (0.05, 0.1, 1.95, 0.42)]:
            add_uv_sphere(bm["leaf"], r * s, 12, 9, center=(x + dx * s, y + dy * s, z + dz * s), scale=(1, 1, 0.9))

    def mushroom(x, y, z, s):
        add_lathe(bm["cream"], [(0.10 * s, z), (0.07 * s, z + 0.2 * s), (0.09 * s, z + 0.4 * s)], segs=10, center=(x, y))
        add_lathe(bm["cap"], [(0.10 * s, z + 0.34 * s), (0.30 * s, z + 0.36 * s), (0.27 * s, z + 0.50 * s), (0.15 * s, z + 0.62 * s), (0.02 * s, z + 0.66 * s)], segs=14, center=(x, y))
        for i in range(5):
            a = TAU * i / 5 + s
            add_uv_sphere(bm["cream"], 0.045 * s, 8, 6, center=(x + math.cos(a) * 0.2 * s, y + math.sin(a) * 0.2 * s, z + 0.555 * s), scale=(1, 1, 0.5))

    # Blender's +Y is far away in the game.
    for x, y, s in [(-10.9, 3.4, 1.15), (-7.9, 5.3, 1.0), (-3.0, 5.35, 0.85), (3.1, 5.35, 0.95), (6.6, 5.3, 1.1), (10.9, 3.3, 1.2)]:
        tree(x, y, 0, s)
    for x, y, s in [(-10.4, -3.5, 1.3), (-9.9, -3.9, 0.8), (-5.9, -5.4, 0.9), (5.2, -5.45, 1.0), (5.6, -5.2, 0.7), (10.3, -3.4, 1.2), (-5.6, 5.2, 1.0), (0.5, 5.2, 0.9)]:
        mushroom(x, y, 0, s)
    for x, y, s in [(-11.2, -2.4, 1.0), (11.3, -2.5, 1.0), (-11.4, 2.3, 0.9), (2.6, -5.4, 0.7), (-3.1, -5.4, 0.7)]:
        for i in range(3):
            add_crystal(bm["gem"], 0.13 * s, (0.8 - i * 0.2) * s, sides=6, center=(x + i * 0.16 * s, y + 0.1 * (i % 2), 0.22 * s), rot_euler=(0.2 * i, 0.25 * i, i))
    for x, y, z, r in [(-15.0, 5.0, -1.2, 1.5), (15.2, 6.2, -0.6, 1.7), (-14.2, -4.6, -2.6, 1.1), (14.6, -4.0, -2.8, 1.2), (4.0, 10.5, -1.6, 1.6), (-6.5, 10.8, -0.8, 1.3)]:
        add_lathe(bm["leaf"], [(r * 1.02, z - 0.22), (r * 1.04, z - 0.08), (r * 0.94, z), (0.01, z + 0.02)], segs=18, center=(x, y), cap_bot=False)
        add_lathe(bm["earth"], [(0.08 * r, z - 1.7 * r), (0.42 * r, z - 1.1 * r), (0.80 * r, z - 0.55 * r), (r, z - 0.18)], segs=14, center=(x, y))
        tree(x + rng.uniform(-0.3, 0.3) * r, y, z, 0.75 * r)
        mushroom(x + 0.55 * r, y - 0.45 * r, z, 0.7 * r)
    # Clouds below the edge of the lawn, so that the island hangs in the sky.
    for x, y, z, s in [(-13.5, 9.5, -4.5, 1.5), (-1.0, 12.5, -5.0, 1.9), (11.0, 11.0, -4.0, 1.6), (-16.0, 0.0, -5.5, 1.7), (16.5, 1.0, -5.0, 1.6), (-9.0, -9.5, -5.0, 1.5), (1.5, -10.5, -5.5, 1.8), (11.5, -9.0, -5.0, 1.5)]:
        for dx, dz, r in [(-1.5, -0.1, 0.7), (-0.6, 0.25, 0.95), (0.5, 0.1, 1.05), (1.5, -0.1, 0.7)]:
            add_uv_sphere(bm["cloud"], r * s, 14, 10, center=(x + dx * s, y + 0.2 * dz, z + dz * s), scale=(1, 0.8, 0.6))
    for name, mat, smooth in [("bark", bark, True), ("leaf", leaf, True), ("cap", cap, True), ("cream", cream, True), ("gem", gem, False), ("earth", earth, False), ("cloud", cloud, True)]:
        create_obj_from_bmesh("Decor" + name.title(), bm[name], mat, smooth=smooth, uv_scale=0.8)
    export_glb(out_path)


def build(name):
    """Writes one model beside this file. The scene is emptied first, movement included."""
    bpy.ops.wm.read_homefile(use_empty=True)
    {
        "arcane": build_turret_arcane, "pyro": build_turret_pyro, "frost": build_turret_frost, "storm": build_turret_storm,
        "slime": build_enemy_slime, "goblin": build_enemy_goblin, "golem": build_enemy_golem, "bat": build_enemy_bat,
        "king": lambda path: build_enemy_golem(path, king=True),
        "pad": build_pad, "portal": build_portal_gate, "sanctum": build_crystal_sanctum, "arena": build_arena_courtyard, "decor": build_decor,
    }[name](os.path.join(HERE, name + ".glb"))
