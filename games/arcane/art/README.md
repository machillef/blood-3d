# Making Arcane Courtyard

These models, materials, cutouts and light maps are original procedural work.
The GLBs beside the scripts are inputs to the game. Players need only the
offline HTML. No assets are fetched at runtime.

## Rebuild the court

Use the Blender MCP background operation `execute_blender_code_for_cli` with
a scratch blend. The builder resets the scene. Never run it in the artist's
open scene. Use Blender 5.2 with its bundled NumPy and glTF exporter. Set
`art` to the absolute path of this folder on the machine running Blender.

```python
import sys
sys.path.insert(0, art)
import models
for name in ("arena", "decor"):
    models.build(name)
result = {"built": True}
```

- One unit is a metre. Blender space (x, y, z) becomes game space (x, z, -y).
  The road and building sites in the scene drive both the beds and paving.
- `courts.py` builds masonry, a terraced height field, a recessed pool and
  individually chipped courses of flagstones. The ribbons in the spillway
  accelerate by spacing their UVs further apart in world space. Their
  `blood_scroll` material property animates them in both renderers.
- `grove.py` lays down roots, bark, translucent-looking cutout sprays,
  fallen leaves and weeds. A fixed seed and a four-second wind loop keep the
  same view reproducible. Rebuild both files after changing the ground.
- The ground uses a 512-square occlusion atlas. Sixteen horizon searches
  account for permanent obstacles. The sun, moving branches, combatants
  and player buildings are absent from this bake. `lightmap.py` evaluates
  local diffuse spill from the fixed fire bowls and water onto the terrace
  and into padded charts for the arcade stones. These approximate area
  lights have no animated shadows. Their baked contribution is stored as a
  standard glTF emissive texture on UV1. Tileable surface detail uses UV0.
- `craft.py` builds mesh batches by material and pivot. Flat face normals,
  bevels, vertex tint and tileable procedural textures give large surfaces
  their shape at typical desktop viewing distances.
- `relics.py` makes `pad`, `portal` and `sanctum`. The portal has a polar flow
  map. `towers.py` makes `arcane`, `pyro`, `frost` and `storm`. Append `-2` or
  `-3` for each later tier. Each rank uses four mesh draws. Keep the bombards
  facing Blender -Y and align their muzzle height with `Tower.tip` in Blood.
