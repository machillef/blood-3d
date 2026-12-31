# Read an asset audit

```sh
build/blood-3d audit scene.json
build/blood-3d export scene.json --rig --out handoff.glb
build/blood-3d audit handoff.glb --preset unreal
```

Use `general` (default) for a first check, including a Unity handoff.
`unreal` changes budgets and treats non-uniform rig scale at rest as an
error. `web` checks smaller budgets and power-of-two textures. All three
return the same `handoff` evidence through the CLI and MCP. `pass` means
zero engine audit errors. Verify the import in the destination project.

## Check the original bytes

The CLI and MCP validate a standalone GLB before loading the same bytes.
`source` reports `errors`, `warnings`, `infos`, `hints`, `partial`, `cut`
and `issues`. Each issue has a `code`, `severity`, `message` and either
a JSON `pointer` or a byte `offset`. Only embedded resources are available.
No side files or URLs are opened. Scene audits retain their existing format.

A complete source check requires `partial: false` and `cut: false` (at most
1,000 issues are listed). Check `errors` even on exit 0: the engine can
accept a damaged asset. A loader failure still returns `error`, exits 1
and sets MCP `isError`; read the accompanying `source` report. A missing file
has no report. The preset affects only the engine results.

Only the CLI package uses `gltf_validate` and `gltf` from
[Needle v0.1.0](https://github.com/needle-tools/blood-3d-formats/tree/743b8de1b84009b2f185819ad72fe412a41a4245).
`blood pkg fetch` primes the cache; `blood pkg fetch --offline --frozen`
checks it. The runtime uses the two decoder packages from that same commit.
See [GLB runtime credits and licenses](../CREDITS.md).

## Compressed geometry

The native and browser loaders read the same embedded GLB. The packer
preserves the file bytes inside the bundle's usual transport compression.
Loading does not require an encoder, network access, a worker or a disk cache.

- `EXT_meshopt_compression` and `KHR_meshopt_compression` decode each
  compressed buffer view once. Interleaved attributes, indices, animation
  keys and inverse binds can share the resulting bytes. The extension
  specifies the stream range in buffer zero. The parent can refer to a
  placeholder buffer. Choose one extension per view.
- `KHR_draco_mesh_compression` supports Draco 2.2 triangle
  meshes (sequential and Edgebreaker). Attribute IDs come from the
  extension's mapping. Other attributes can use ordinary or Meshopt
  views. A sequential mesh may have unreferenced points.
- An embedded stream takes precedence over fallback data. A damaged
  stream fails the load with `bad_glb`. When an optional stream lives
  in a separate buffer the loader uses the ordinary embedded fallback.
  No external buffer is fetched. `KHR_mesh_quantization` uses
  the same integer and normalization rules with or without compression.
  Existing limits still apply: four skin influences per vertex, no sparse
  accessors and no morph target playback. Export writes ordinary GLB.
- Allow up to 128 MiB per file for decoded Meshopt views and Draco
  outputs together (including 32-bit indices). Each Draco primitive is
  limited to one million triangles, 32 fields, 16 seam layers and a
  256 MiB working-size estimate. The estimate includes fields omitted
  from the mapping. For entropy-coded sequential indices and context-coded
  Edgebreaker connectivity, the field table cannot be located without
  decoding. A conservative bound from the stream length can reject large
  files of these subtypes. These checks bound expansion separately from the preset's
  triangle and texture budgets. They do not cap total process memory.

`source` checks the supplied bytes. A complete source check can still
precede a decoder error. On success the engine audit measures the loaded
model. To isolate a loader issue, compare the packed game with an offline
decode of that same stream. To measure encoding loss, compare that decode
with the original. Check small triangles, tangent handedness, UV seams,
skin weights and loop boundaries before replacing an asset.

Read `findings` on the **input** first. For example, `gltf_feature` can
identify a dropped UV set, ignored texture transform, shape key or extra
joint influences. Once re-exported, the GLB may have no record of the loss.
The audit sees what the loader retained. Indices refer to that model in
memory, starting at zero; material fallbacks, decoded images and node order
can differ from the file.

## Rebuild the materials

`handoff.materials` lists each bound material needing attention once per
visible instance (`node`), after scene paint. It omits plain opaque,
single-sided materials with only core factors. Use `index` as well as `name`:
two primitives can share a name while only one retains a UV1 atlas.

- `textures` gives the image, UV set, channels and color space by slot.
  Decode base color and emission RGB from sRGB. Keep alpha, tangent-space
  normals and masks linear. `mixed_space` means the same image serves both
  roles; use separate texture views or copies if the importer has one sRGB
  switch per image. `single_level` means base-level sampling without mipmaps.
  `uv` records the selected set. Check coverage separately: a missing
  `TEXCOORD_0` defaults to zero coordinates.
- An Unreal-style ORM mask needs occlusion in R, roughness in G and
  metallic in B. Check that the occlusion and metallic-roughness slots
  actually use the same image **and UVs** before sampling once. For a Unity
  shader expecting smoothness, invert roughness after multiplying by its
  factor. Check the destination channel layout and normal Y convention.
- `alpha_mode`, `alpha_cutoff` and `double_sided` describe the glTF settings.
  Check `extensions` for clearcoat, emissive strength and diffuse transmission
  on that material. A file-level extension declaration alone says little
  about a particular surface.
- `extras` lists Blood-specific material keys on re-export. `scene_only`
  lists rim lighting and silhouettes that need separate shader or depth
  passes. These are configured properties; a renderer can disable an effect.

| Extra | What to reproduce or bake |
| --- | --- |
| `blood_scroll` | Animate UV0 in repeats per second. Leave the UV1 atlas fixed. |
| `blood_irradiance` | The emissive slot holds [diffuse irradiance divided by π](rendering.md#lighting-atlases). Multiply by the tinted, nonmetallic base in linear space. |
| `blood_translucency` | Thin diffuse transmission uses the surface pigment. An explicit `transmission_color` instead selects `KHR_materials_diffuse_transmission`. |
| `blood_glow_depth` | Parallax of the emissive layer on UV0. |
| `blood_mirror_y`, `blood_water`, `blood_prism` | Planar reflection, water optics or a refractive solid. Rebuild these in the destination renderer. |

## Check scale and attachments

`handoff.instances` covers visible model instances with inherited or local
scale changes, reflection, or `bone_offsets`. `world_axis_lengths` are the
three transformed basis lengths; `mirrored` indicates a negative determinant.
Compare dimensions in metres before converting units. `offset_targets`
gives matching node names, indices and world positions at the reported tick
after animation, blending and offsets. Use `inspect` for the full list of
retained names. Any named glTF node can serve as a socket. With `--rig`,
an offset in a live rig becomes a constant child of
the named node. Attach to the adjusted transform. Static export bakes the pose.

## Decide which clips should loop

`handoff.loop_candidates` measures each nonempty, positive-duration source
clip once. For a scene, `source_node` identifies the first reference to the
model, including hidden references. Measurements use local tracks at unit
speed, without instance blending or offsets. Read `translation_m`, `scale`
(Euclidean distances) and `rotation_deg` (shortest quaternion arc) separately.

- `endpoint` gives the largest difference between time zero and the exact
  clip duration. `wrap_tick` is the first playback tick crossing that duration
  at `sample_hz` (60 Hz). Sampling keeps the fractional time after the wrap.
- `wrap` shows the track with the largest `delta - max(before, after)`.
  These are three consecutive tick distances on **that track**. Compare its
  `endpoint_delta` too: the largest endpoint gap can belong to another bone.
  Clips shorter than two ticks or lacking distinct neighboring samples omit
  the wrap comparison.
- A STEP track can return to its first key exactly at the end, yet jump
  from 2 m to 0 m during playback. A one-shot or root-motion clip can have
  a deliberate reset. Neither measurement changes `pass` or infers intent.
  Review motion in context; these samples cannot establish velocity continuity.

`duplicate_clip` and `unnamed_clip` flag name lookup problems. The sampler
ignores `matrix_track` targets and uses only the last `duplicate_track`
for a channel. `animated_bone_scale` identifies the first nonpositive or
non-uniform scale key on a joint or ancestor (axis spread above 0.02).
It checks values only; a cubic curve can overshoot between keys.
