# A breakable crystal outcrop

The [Tideglass scene](../examples/crystal.json) puts a 1.5 m outcrop on
slate. Render tick **59** for the intact cluster, **81** for the five
tumbling prisms and **150** for the stones left behind.

```sh
build/blood-3d validate examples/crystal.json
for tick in 59 81 150; do
  build/blood-3d render examples/crystal.json --tick "$tick" \
    --width 960 --height 540 --passes 64 --out "build/crystal-$tick.png"
done
```

## Author one

Use this node in a scene or pass its fields to `add` through the CLI or MCP:

```json
{
  "id": "vein",
  "shape": {"kind": "crystal", "height": 1.5, "seed": 17},
  "material": {"color": "#64eee0", "roughness": 0.23},
  "fracture": {"tick": 60, "seed": 17, "speed": 3.1}
}
```

`height` runs from local Y=0 to the tallest point, in metres (0.001 to
1000, default 1.5). `shape.seed` is a nonnegative integer (default 0).
It varies the lean, spread, cuts and facet shades. Rotate around Y to
separate overlapping tips from the camera's point of view.

The model library shares one mesh per height and seed. Each of its five
parts is a closed hexagonal prism with a pointed crown. Their roots
intersect. The cluster costs five draws and 120 triangles. Vertex colours
darken the roots and alternate the brightness of the faces. Use
`material.color` to replace the default ice blue. The example uses an
opaque surface; the parts also support the [prism material](rendering.md#solid-crystals).

## Break it

Omit `fracture` to keep the outcrop intact until impact. In a game, call
`s.shatter(node, 17, 3.1)` with the node index on a hit. It returns `true`
once and removes all five pieces from `s.walls` immediately. A scheduled
fracture does the same on the specified `Stage.tick`. The launch pose
matches the intact one. `fracture.seed` controls speed variation and spin;
`speed` is in local metres per second (default 3).

The prisms tumble as scenery, shrink and disappear after 90 ticks (1.5 s).
They follow the node transform and stop falling at its local Y=0. They can
pass through other objects. The scene validator can report `floating` while
all five are airborne.

## Export a pose

GLB preserves the geometry, vertex colours and placement at the saved tick.
The break is a snapshot even with `--rig`. Step a copy to export the burst:

```sh
build/blood-3d export examples/crystal.json --out build/intact.glb
build/blood-3d save examples/crystal.json --to build/burst.json
build/blood-3d step build/burst.json --ticks 81
build/blood-3d export build/burst.json --out build/burst.glb
```
