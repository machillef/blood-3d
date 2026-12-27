---
name: blood-3d
description: Build, check and render 3D scenes without a window using blood-3d, over MCP or the command line. Use to lay out a scene from shapes and GLB files, to render a PNG or a turnaround sheet of a GLB, to find overlapping, floating or sunken objects, or to look at a Blender export.
---

# blood-3d

A scene is one JSON file. Editing commands read it, apply their change and write it back; read-only commands (`inspect`, `validate`, `audit`, `render`, `turnaround`, `filmstrip`, `export`, `pace`, `usage`) leave it unchanged. MCP tools and CLI commands have the same names, arguments and answers.

- **MCP tools listed?** Use them. `render` and `turnaround` show you the picture directly. Give `out` as well to keep a PNG.
- **Otherwise** run `blood-3d COMMAND SCENE [--argument value]`. The picture goes to a PNG that you then open. `blood-3d COMMAND --help` lists every argument.

Call `guide` once before your first scene. It has the units, the axes and an example.

For an interactive game, [create an external project](games.md).
Run `./build.sh cli` in the game, then use `build/blood-3d` on
`game/scene.json`. Rebuild the offline page after edits.

## Workflow

1. **Look first.** `inspect` a GLB before you place it: size, triangles, skins, pivot offset, clips and `not_drawn`. Run `audit` (`--preset general|unreal|web`) to catch rig, pivot, scale, texture or budget issues early. `inspect` an existing scene before you change it. For a new one, `open` with `new`.
2. **Edit in one batch.** `edit` takes a list of changes that all land or all fail. Its answer names the findings that the changes caused and the ones they fixed.
3. **Validate.** Fix every error. For each warning, move the object, or list the finding in the node's `allow` when the contact is intended.
4. **Render to check.** Start with `width` 640, `height` 360 and `passes` 1 for a 16:9 preview. Keep the intended aspect ratio for other scenes. Check `stats.card` before expensive runs: `llvmpipe`, `lavapipe` and `SwiftShader` draw on the CPU. Check GPU access if unexpected. Use `turnaround` to see what one camera hides, and `filmstrip` to inspect animation clips or moving scenes across time (works on both scene JSON and standalone `.glb`). Open the picture. A scene without findings can still look wrong.
5. **Repeat from 2**, then `render` with `passes` 128 for the final picture, or `export` (`--rig`, `--preset unreal|three`) to hand off to Unreal Engine 5, Blender, or Three.js.

```bash
blood-3d inspect chair.glb
blood-3d audit chair.glb --preset unreal
blood-3d filmstrip character.glb --clip Walk --out walk-strip.png
blood-3d open room.json --new
blood-3d edit room.json --changes @changes.json
blood-3d validate room.json
blood-3d render room.json --out look.png --width 640 --height 360 --passes 1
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

## Scenery and motion

Use `add` and `update` with a `shape` object. Keep the seed fixed when comparing camera angles. For a small island, start with the following changes in one `edit`.

```json
[
  {"do":"environment","floor":{"show":false},"fog":[14,28]},
  {"do":"add","id":"sea","position":[0,-0.5,0],"shape":{"kind":"water","size":[24,20],"height":0.18,"period":5,"seed":31},"material":{"color":"#287da5","roughness":0.3},"allow":["overlap"]},
  {"do":"add","id":"land","position":[0,-1,0],"shape":{"kind":"terrain","island":true,"size":[9,7],"height":1,"steps":48,"seed":12},"material":{"color":"#699765"}},
  {"do":"add","id":"trail","position":[0,0.02,0],"shape":{"kind":"road","points":[[-2,0,1],[0,0,0],[2,0,0.5]],"width":0.6},"material":{"color":"#e3be86"}},
  {"do":"add","id":"pine","position":[1,0,-1],"shape":{"kind":"tree","height":2,"seed":3}},
  {"do":"add","id":"crate","position":[-1,0,-1],"shape":{"kind":"box"},"material":{"color":"#c56736"},"fracture":{"tick":72,"seed":5,"speed":2}},
  {"do":"camera","eye":[0,6,10],"target":[0,0.5,0],"intro":{"from":{"eye":[-4,2,5]},"via":[[-2,4,7]],"ticks":180,"ease":"smooth"}}
]
```

- `tree`, `rock`, `terrain`, `water`, `rain` and `bolt` accept a seed. A bolt points along +Z and spans one metre before scaling. Rain falls through a volume whose base is at its node.
- Rain accepts `splash` (0–2 metres). A positive radius makes drops disturb water and clearcoat on High, Ultra and in native pictures. Put the base of the rain volume below the lowest receiving surface.
- Use `material.mirror_y` for a flat reflecting plane. Add `"water":{"filter":"#398eaf","caustics":0.8}` on horizontal water to see submerged meshes through the surface. The filter is the colour of white light after one metre. See [Water](rendering.md#water) for quality settings and GLB extras.
- Road points are local XYZ positions. Use 1 step per span for a polyline or 2–32 for a smooth curve. An island has a level centre at its full height. The terrain and water overlap at the shoreline by design.
- Inspect a GLB for unique node names. On a model instance, `"bone_offsets":[{"bone":"Sight","position":[0,0,-0.2],"rotation":[0,35,0]}]` turns the sight and its descendants 35 degrees around local Y and slides it back along its parented, animated Z axis. The offset multiplies the sampled local matrix on the right, after both clips are blended. Rigid and skinned parts use the same pose. Use `[]` to release all offsets, and validate for missing or ambiguous names.
- Set `clip_time` in seconds on an instance to sample a clip independently of scene time. Negative values wrap. Use `null` to restore the scene clock.
- `render` with `tick` seeks without changing the file. `step` saves the new tick. A box splits into eight pieces at its fracture tick. The pieces disappear 90 ticks later.
- The saved camera is the destination. `intro.from` inherits any omitted fields. `ease` can be `linear`, `in`, `out`, `smooth` or `hold`. Pass `intro: {}` to clear it. `filmstrip` follows the move unless given a node or angle to frame.
- Water, rain, the intro camera and broken boxes export at their current pose. Keep the scene JSON to replay those effects.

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
- GLB only, with PNG or JPEG textures inside. Colour, normal, metallic-roughness and clearcoat maps use `TEXCOORD_0`. Occlusion and glow can each use `TEXCOORD_0` or `TEXCOORD_1`. Use the second set and a LINEAR minification filter for a baked lighting atlas. Shape keys and `KHR_texture_transform` remain unsupported. Draco and meshopt compressed GLBs are refused as `bad_glb`.
- Use material `{"clearcoat":0.85,"coat_roughness":0.21}` for a layer of lacquer over the base pigment. Both factors run from 0 to 1. GLB supports the three independent textures in `KHR_materials_clearcoat`. See [rendering.md](rendering.md#clearcoat).
- 24 local light slots. A fill whose parent is hidden frees its slot. Use `light --id beacon --spot '{"direction":[0,-1,0.5],"inner":12,"outer":21}'` to focus one. The angles are degrees from the centre. Up to 8 lights cast shadows. Give the others `"shadows": false` or pass `light --id torch --shadows false`. Glowing casings let a light through. UV1 lighting atlases keep their shadows. See [Lighting a Blood scene](rendering.md) for local light size, browser quality levels and reflections.
- Only surfaces with a roughness below 0.5 mirror other objects. A mirror inside a mirror shows the sky, and what is mirrored has coarser textures.
- `validate` compares boxes and rays, not exact surfaces.
- With falling bodies, `render` can show only the saved tick and later ones.
- Hashes are the same everywhere. Pictures are the same on one card and driver only.

## Usage log

Each command adds its name, time and error code to a log on this machine, never arguments or paths. `usage` sums it up, with `days` for a recent part. `BLOOD_3D_NO_LOG=1` turns it off.
