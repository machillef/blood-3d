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
  `regalia` weaves the same sun crest into hanging banners and the stair
  runner. Each course of cloth folds over the lip of a step.
- `harbor.py` keeps the centre of the causeway pale. Dark timbers carry
  the outer legs of the larger enemies. The scene's road width includes
  these shoulders. The three live lamps must line up with posts. The
  generator checks this before baking. After changing the path or width,
  test the five hulls and both sails against the static meshes over the
  full 96-frame loop. Exclude the water from the intersection test.
- The courtyard and forge place `Brazier` empties at the coals. The game
  reads these once with `Stage.sockets` when loading a field. Move the
  fire bowl, bake source and marker together in the builder. The live
  flame, sparks and heat distortion then follow the new position.
- `grove.py` lays down roots, bark, translucent cutout sprays,
  fallen leaves and weeds. A fixed seed and a six-second wind loop keep the
  same view reproducible. Rebuild both files after changing the ground.
- The ground uses a 512-square occlusion atlas. Sixteen horizon searches
  account for permanent obstacles. The sun, moving branches, combatants
  and player buildings are absent from this bake. `lightmap.py` evaluates
  diffuse spill from fixed fire bowls and water on the terrace and stone.
  Four visibility rays per receiver sample different parts of each local
  source. The masonry in all three maps also receives one diffuse bounce.
  Each corner sends 32 cosine-weighted rays into permanent stone. Hits
  return the facing patch's tint, visible lamp light and the portion of
  the two-hemisphere sky that reaches that patch. When changing
  a chapter's sky or ground colour, update the bake in its builder too.
  This light is fixed. Sun shadows and actor lights remain dynamic.
  UV1 carries the standard glTF emission and occlusion maps. Both masonry
  maps are lossless. Each 4×4 chart spans the centres of its outer texels.
  `materials.py` sets the charts' glTF minification filter to LINEAR so
  distant faces can't pick up light from adjacent charts. Repeating surface
  detail uses UV0 with a full mip chain.
- `craft.py` builds mesh batches by material and pivot. Flat face normals,
  bevels, vertex tint and tileable procedural textures give large surfaces
  their shape at typical desktop viewing distances.
- `relics.py` builds the compass pad and cuts the two rings of a closed
  refractive crystal. The four-second pad clip takes the tower rank as
  its cursor in seconds. At zero the enamel plate and all three jewels
  sit below the dial. The clip unfolds them one rank at a time.
- `portal.py` builds the gate and its polar flow map. `sanctum.py` hangs
  the sapphire (`heart`) above a geared bronze and enamel astrolabe
  (`sanctum`). Build `shards` with the stone. Each triangular facet
  connects to a common fracture point so all 32 pieces are closed
  prisms. The two-second clip starts at the intact rest pose. Blood
  applies the spin and vertical offset of the orbit on the break tick.
- `towers.py` makes `arcane`, `pyro`, `frost` and `storm`. Append `-2` for the
  second tier, then `-3` or `-focus` for the two final branches. Keep the
  bombards facing Blender -Y and align the muzzle and lightning contacts
  with `Tower.tip` and `Courtyard.show` in Blood. All sixteen models have a
  `Turret` bearing above a stationary foundation. The bombard's `Barrel`
  tilts and recoils in the turret's local frame. Keep the centre of the
  `Coals` face 0.286 metres behind the lip. The rules test measures that
  gap on the exported models at rest and under recoil.
- `salvo.py` makes the `needle`, `icicle` and `cinder` projectiles. A warped
  spherical Voronoi field lets the magma show through the coals without a
  seam at the back. Both the meteors and the bombards use this shell.
- `creatures.py` skins the scarab, brood carrier and hatchling, hound,
  siege beast, bloodwing and Hollow King. Keep the three `Cradle` joints
  on the carrier. Their local positions supply the launch points for the
  young. The wings pivot on `Left` and `Right` when the shell splits.
  The rest pose faces Blender -Y. Bind the torso first. The two-bone
  solver follows the rolling hip and a third joint plants the toes. For
  a constant-speed gait set the stride to half the distance travelled in
  one clip, in model space. Check all phases after moving a knee. The
  exporter rejects an unreachable foot. The game samples movement time,
  so slowing an enemy also slows the feet. `HULL` in the rules holds the
  torso radii across and along the road, excluding the tail and wingtips.
  Crowds step apart within a lane budget. Body positions feed projectile
  endpoints and health bars. Travel, range and damage use the original
  road coordinates so changing a gait cannot change the battle.
- To regenerate all models, use `for name in (*models.STATIC, *models.TIERS,
  *models.CREATURES): models.build(name)` in the same scratch operation.
  Start the animations at zero on export. A frame of lead-in on a short
  loop is visible as a hitch. After a rebuild, validate the scene and
  inspect a moving sequence in the browser at game scale.

## Rebuild the HUD

The original vector illustrations in `icons.svg` form a strip of 128 px
squares. Keep the first nine in the order defined in the game tables.
The tenth is the compass rose on the title screen. Nine scout portraits
follow in the order of `BREEDS`, then the earned and empty stars. With librsvg installed,
run `rsvg-convert games/arcane/art/icons.svg -o games/arcane/icons.png`
from the repository root. No network or font downloads are needed.
