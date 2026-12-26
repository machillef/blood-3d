"""The models of Arcane Courtyard, made from nothing but this file and materials.py.

Build them through the Blender MCP server, in a background Blender (execute_blender_code_for_cli):
    import sys; sys.path.insert(0, ".../games/arcane/art"); import models; models.build("slime")
Set the environment variable TEX to 512 before the import for "arena". The others use 256.
"""
import json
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


def build(name):
    """Writes one model beside this file. The scene is emptied first, movement included."""
    from towers import tower, POWER
    from relics import pad, portal, sanctum
    from courts import courtyard
    from grove import garden
    bpy.ops.wm.read_homefile(use_empty=True)
    path = os.path.join(HERE,name+".glb")
    kind,_,level = name.partition("-")
    if kind in POWER:
        tower(path,kind,int(level or 1))
        return
    {
        "slime": build_enemy_slime, "goblin": build_enemy_goblin, "golem": build_enemy_golem, "bat": build_enemy_bat,
        "king": lambda path: build_enemy_golem(path, king=True),
        "pad": pad, "portal": portal, "sanctum": sanctum, "arena": courtyard, "decor": garden,
    }[name](path)
