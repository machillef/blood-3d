---
name: blood-3d
description: Build, check and render 3D scenes without a window using blood-3d, over MCP or the command line. Use to lay out a scene from shapes and GLB files, to render a PNG or a turnaround sheet of a GLB, to find overlapping, floating or sunken objects, or to look at a Blender export.
---

# blood-3d

A scene is one JSON file. Editing commands read it, apply their change and write it back; read-only commands (`inspect`, `validate`, `audit`, `render`, `turnaround`, `filmstrip`, `export`, `usage`) leave it unchanged. MCP tools and CLI commands have the same names, arguments and answers.

- **MCP tools listed?** Use them. `render` and `turnaround` show you the picture directly. Give `out` as well to keep a PNG.
- **Otherwise** run `blood-3d COMMAND SCENE [--argument value]`. The picture goes to a PNG that you then open. `blood-3d COMMAND --help` lists every argument.

Call `guide` once before your first scene. It has the units, the axes and an example.

## Workflow

1. **Look first.** `inspect` a GLB before you place it: size, triangles, skins, pivot offset, clips and `not_drawn`. Run `audit` (`--preset general|unreal|web`) to catch rig, pivot, scale, texture or budget issues early. `inspect` an existing scene before you change it. For a new one, `open` with `new`.
2. **Edit in one batch.** `edit` takes a list of changes that all land or all fail. Its answer names the findings that the changes caused and the ones they fixed.
3. **Validate.** Fix every error. For each warning, move the object, or list the finding in the node's `allow` when the contact is intended.
4. **Render to check.** `passes` 1 for a quick look, `turnaround` to see what one camera hides, and `filmstrip` to inspect animation clips or moving scenes across time (works on both scene JSON and standalone `.glb`). Open the picture. A scene without findings can still look wrong.
5. **Repeat from 2**, then `render` with `passes` 128 for the final picture, or `export` (`--rig`, `--preset unreal|three`) to hand off to Unreal Engine 5, Blender, or Three.js.

```bash
blood-3d inspect chair.glb
blood-3d audit chair.glb --preset unreal
blood-3d filmstrip character.glb --clip Walk --out walk-strip.png
blood-3d open room.json --new
blood-3d edit room.json --changes @changes.json
blood-3d validate room.json
blood-3d render room.json --out look.png --passes 1
blood-3d turnaround room.json --out around.png
blood-3d render room.json --out room.png --passes 128
blood-3d export room.json --out room.glb --preset unreal
```

`changes.json`:

```json
[
  { "do": "add", "id": "table", "shape": { "kind": "cylinder", "radius": 0.6, "height": 0.7 }, "material": { "color": "#8a5a3c" } },
  { "do": "add", "id": "chair", "position": [1.1, 0, 0], "rotation": [0, -90, 0], "shape": { "kind": "model", "file": "chair.glb" }, "on": "floor" },
  { "do": "camera", "fit": "scene", "azimuth": 30, "elevation": 20 }
]
```

## Habits that save calls

- `on` with `"floor"` or a node id rests a thing on it. Do not work out heights yourself.
- `camera` with `fit` frames the scene or one node. Do not guess eye positions.
- Give parts of one object a common parent that has a shape. `validate` then treats them as one thing.
- `environment` holds the look: `look` `"filmic"` for softer highlights, `bloom` (1 by default, 0 for none) for the glow around bright things, and `reflections` `false` for faster pictures.
- `edit` with `dry` tells what would happen and leaves the file alone.
- A failure is `{"error": {"code", "says", "hint"}}`. Read `hint` before you try again.

## Blender loop

Needs `tools/blender_export.py` from the blood-3d repository.

```bash
blender -b chair.blend -P tools/blender_export.py -- chair.glb   # export once, without a window
blender chair.blend -P tools/blender_export.py                   # export after every save
blood-3d watch room.json --passes 16                             # draw again after every change
```

`watch` and `view` run until they are stopped. Start them in the background, or give `watch` a number with `--times`. After an export, `inspect` or `audit` the GLB and render again. The scene file does not need to change. `export` writes the scene back out as one glTF 2.0 GLB (with `cameras` and `KHR_lights_punctual`); pass `--rig` or `--preset unreal|three` to keep live skeletons, animation clips, node motion tracks, and a sibling `.manifest.json`.

## Limits

- Linux. Drawing needs a Vulkan driver. `B3D_SOFTWARE=1` uses the software one, if installed. `view` needs X11, everything else works without a display.
- GLB only, with PNG or JPEG textures inside. Drawn: colour, normal, metallic-roughness, occlusion and glow textures. Not drawn: second UV maps, shape keys and `KHR_texture_transform` (`inspect` lists them). Draco and meshopt compressed GLBs are refused as `bad_glb`.
- At most 8 point lights. They cast shadows, and `size` softens those. A glowing surface lets their light through, any other shape around a light blocks it.
- Only surfaces with a roughness below 0.5 mirror other objects. A mirror inside a mirror shows the sky, and what is mirrored has coarser textures.
- `validate` compares boxes and rays, not exact surfaces.
- With falling bodies, `render` can show only the saved tick and later ones.
- Hashes are the same everywhere. Pictures are the same on one card and driver only.

## Usage log

Each command adds its name, time and error code to a log on this machine, never arguments or paths. `usage` sums it up, with `days` for a recent part. `BLOOD_3D_NO_LOG=1` turns it off.
