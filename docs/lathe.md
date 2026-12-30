# Turn a profile into a model

[The Meridian Engine](../examples/meridian.json) uses the same `lathe` shape
for its stepped foot, narrow brass bands and hollow scales. After
[building the CLI](../README.md#build-from-source), render both views from the checkout:

```sh
build/blood-3d validate examples/meridian.json
build/blood-3d render examples/meridian.json --width 1920 --height 1080 \
  --passes 384 --out build/meridian.png
cp examples/meridian.json build/macro.json
build/blood-3d camera build/macro.json --eye 0.83,3.06,2.38 \
  --target -0.035,1.82,0 --fov 35 --aperture 0.022
build/blood-3d render build/macro.json --width 1920 --height 1080 \
  --passes 384 --out build/macro.png
```

![Close view of the engraved scale](renders/meridian-detail.png)

For a quick preview, start at 960 × 540 and 8 passes. The large pass
count cleans up glossy reflections and lens blur in the native stills.

## Draw a cross section

Use this node in a scene, or pass its fields to `add` over CLI or MCP:

```json
{
  "id": "ring",
  "shape": {
    "kind": "lathe",
    "profile": [[0.8,0],[1,0],[1,0.15],[0.8,0.15],[0.8,0]],
    "segments": 96,
    "engraving": "dial",
    "repeats": 12
  },
  "material": {"color":"#ffd186","metallic":0.77,"roughness":0.51}
}
```

- Draw 2–64 `[radius, height]` points in metres around local Y. Both
  coordinates must be in 0–1000. Each span and each nonzero radius must
  measure at least 0.00001 m. Two consecutive points on the axis are invalid.
- Run upwards for an outside wall, inwards for a top and downwards for
  an inside wall. Repeat the starting point to close a hollow ring. For a
  solid with flat ends, start and end on the axis. Open ends stay open.
  The engine preserves the order, including folds and self-intersections.
- Each corner is sharp. Add a short diagonal to catch a highlight on a rim.
  `segments` controls the full circle (3–256, default 96). Each span uses
  two triangles per segment, or one at a pole.
- Optionally use `dial` for graduations or `guilloche` for intersecting
  curves. `repeats` sets the number of motifs around each band (1–64,
  default 12). Omit both fields for a plain surface. Each span gets a
  full tile, so use a separate node for an engraved strip on a plain body.
  Patterns pinch at the axis and stretch on wide or tapered surfaces.

## What changes in the image

The profile controls the silhouette. [Blood](../core/src/engraving.blood)
samples one periodic depth field per engraved shape. Wrapped central
differences tilt the normal on either bank of a groove. Three 128 × 128
RGBA images carry pigment, tangent normals and packed occlusion, roughness
and metalness. The latter two images are linear. The bright field multiplies
roughness by 158/255; the cuts darken the pigment, reduce metalness and
increase roughness. To compare against a plain band with the same polish,
remove `engraving` and `repeats` and multiply its roughness by 158/255.

The marks have no physical depth, shadow silhouette or collision geometry.
The tangent follows increasing angle around Y; the image's top points along
the profile. The duplicated seam vertices share a tangent but differ by
an integer number of tiles. `export` embeds the maps and tangents in a GLB.
Identical shapes share a model across paints; distinct profiles generate
their own maps (192 KiB per engraved model before mipmaps).

Further reading: [surfaces of revolution](https://threejs.org/docs/pages/LatheGeometry.html),
[height gradients](https://catlikecoding.com/unity/tutorials/rendering/part-6/),
[glTF material channels](https://registry.khronos.org/glTF/specs/2.0/glTF-2.0.html#materials)
and [filtering procedural detail](https://pbr-book.org/3ed-2018/Texture/Noise.html).
