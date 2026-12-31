# Lighting a Blood scene

Use the same scene JSON through the CLI and MCP. The browser compiles the
materials, light lists and passes from Blood. Native stills have a separate
WGSL pipeline with stochastic sampling and ray intersections. Compare game
state and geometry across backends and use each backend's own images to
judge its lighting.

The native camera creates pipelines as it encounters material types.
Opaque draws can reject hidden fragments before shading. One-sided parts
cull back faces, or front faces for mirrored transforms. Two-sided parts
keep both. Cutouts and blended surfaces still perform a per-fragment
opacity test. Ray reflections keep their own pass. The camera switches
pipelines in draw order so coincident surfaces and the silhouette stencil
keep their previous owners. Measure first use separately from steady play:
compiling another pipeline can stall the frame which introduces it.

## Compare two runs

Use `build/blood-3d capture --help` for options. For a quick crop
try `--size 640x360 --clip 160,90,320,180`. Use the same viewport for
input and comparison even when capturing just part of the screen.

Capture the same script with two builds. For example, save the first
game as `build/before.html`, build the next one and run this pair.

```sh
build/blood-3d capture build/before.html build/before --keys "45 a, 15 w" --frames 8 --step 1 --quality high --no-hud
build/blood-3d capture dist/starter.html build/after --keys "45 a, 15 w" --frames 8 --step 1 --quality high --no-hud
python3 tools/compare-frames.py build/before build/after --view lit
```

`report.json` records `htmlSha256` and the byte count of the HTML snapshot
served to Chromium at the original file URL. Replacing the file during
browser startup cannot switch the capture to a different build.
Use the standalone HTML for comparisons so this includes the assets and
WebAssembly. `captureRevision` identifies the checkout running the tool
when Git is available. It may differ from the revision that built the game.
Each capture records its PNG digests in `imageSha256`. A failed capture
marks the report incomplete. A `--states` replay records no PNGs. Neither
can endorse an image left by a previous run. Pass `--allow-legacy` only
to compare historical reports without these digests. In that case
`imagesChecked` is false and you must verify provenance separately.
Use `--note "unmodified shadow filter"` to label a trial or local patch.

Add `--matched` to `compare-frames.py` for a fixed-preset A/B test. It
requires the same replay and input checkpoint, motion preference, browser,
flags, renderer, colour support, HUD, viewport, DPR, canvas, per-frame
scene target sizes and `--omit` setting (absent means no omission).
For `--view absent`, the omitted node sets must also match at each frame.
A screen-only game can report `null` for that target.
Camera data and PNG digests are mandatory. Use `--art` as well for a
deliberate pose change. Keep `--matched` off for comparisons across
backends or rendering scales. `replaySha256` hashes the supplied keys
(a script file is trimmed), `checkpointSha256` the loaded UTF-8 text
or `null` for a fresh run. `nativeSha256` identifies the comparison
executable when given a path instead of a bare command on `PATH`.
Check build digests separately: different builds are expected,
and the executable digest does not cover an external scene or its assets.

The capture tool isolates the script from desktop input. In a headed
browser even a stationary pointer can move the camera during a screenshot.
`--no-hud` hides the overlay, including bars, damage numbers and gradients.
Leave it out when evaluating gameplay. With `--native build/starter`, the
tool compares each tick, pose and game state against one native rehearsal.
At 16:9 it also checks cameras if both builds report them. Check
`cameraMatch` for an explicit match or a skipped comparison. Pass
`--scene path/to/scene.json` with `--native` to override the executable's
default scene. The browser always uses its packed scene.

For a game with pointer controls, move over a target, then click once.
This example skips the opening with Space, moves the pointer to the
first crate, then clicks on tick 4, including when sampling that
segment twice. Coordinates are normalized. A trailing `:right` sends
a right click. The pointer stays put during later key presses. Use
real browser input tests for DOM buttons and tooltips.

```sh
build/blood-3d capture dist/tempest.html build/pick --native build/tempest \
  --keys "1 _, 2 @0.263:0.536, 4 @0.263:0.536:left, 100" --at 3,4,7,107
```

The optional comparison script uses NumPy and Pillow. It checks the
framing, pose and game state before reporting errors in displayed RGB
units. For new artwork use `--art` to allow pose changes. Older games
may omit camera data. Check `cameraChecked` in the report. A larger
reference must have an integer scale factor and the same framing. Each
output pixel then averages its patch of reference pixels. Use
`--clip x,y,width,height` at the corresponding scale to compare a detail.
`motionRms` measures how much the RGB error changes from the previous
capture. For a strict regression check, `--limit 0` fails on any changed
channel. Use the same browser and GPU when judging small differences.

## Inspect a moving actor

```sh
build/blood-3d capture dist/starter.html build/actor --keys "12 a" \
  --at 10,11,12 --quality high --inspect hero,hunter --without-fx
```

Look at `lit-0001.png`, `ids-0001.png` and `frames[1].coverage` in
`report.json`. The mask uses the **scene target's** width and height.
Boxes are `[x,y,width,height]` from its top left. Scale both axes to the
viewport for comparison with the HUD. `maskColor` identifies the actor
including its children. Inspect a child separately to see its own mask.

- `isolated` counts pixels the opaque parts cover alone inside the camera.
  `visible` counts those that won camera depth. The pass shares the
  frame's geometry, skinning, winding, texture cutouts and depth buffer.
  `fraction` is null when the isolated mask is empty. Check `shown`,
  `opaqueParts`, `submitted` and the normalized root `anchor` (u, v, depth).
- `target` is `[x,y,side]` for the largest square containing only this
  actor's visible pixels, or null if none survive. Ties prefer the top row,
  then the leftmost column. Unlike the box centre, this point cannot fall
  between two limbs. For a canvas filling the viewport, click
  `[(x+side/2)*innerWidth/width, (y+side/2)*innerHeight/height]` using the
  mask dimensions. Check the element under the pointer and the actual
  response: an overlay can intercept a click or the game can pick a
  different actor. For a replay input, omit `innerWidth` and `innerHeight`.
- `blockedBy` counts the frontmost nodes in the remaining pixels. A null
  node means no mesh wrote there (including the procedural ground).
  An occluded actor may still have a silhouette. Glass, particles, light,
  post-processing and the HUD can change legibility after the depth test.
  Inspect the actual screenshot. `--without-fx` adds a `quiet-` comparison
  without motes, projected decals or heat distortion at the same tick.
  Lights, animated meshes, ground rings and the HUD remain.
- `--without-actors` captures the same scene with the selected actors
  and their children omitted from camera draws. Compare `absent-` with
  `lit-` inside the original mask to check how much of the actor survives
  the final composite. A menu can hide every pixel that won depth.
  Each optional comparison costs one more render and screenshot.
- `world` is the root's position. Rotation and scale are local. For animated
  models `rig` fingerprints the sampled bones before root placement. A
  changing rig alone cannot establish that the right pixels moved.
  `bounds` contains world-space minima and maxima of the posed opaque
  vertices, including children. Transparent texels in a cutout still have
  geometry. `status` separates hidden nodes, nodes without opaque parts,
  empty camera coverage, skipped draws, full occlusion and visible pixels.
  Games that reuse meshes can assign a stable nonzero `Node.track` per actor,
  clear it on retirement and use `--inspect @tracked`. Spawned copies start
  untracked. These labels stay out of scene files and pose hashes.

Try `--omit hero@11` instead of `--without-actors` in a new directory.
On tick 11 the hero has an isolated mask but zero submitted parts.
Check the changed picture and the unchanged game, camera and pose.
This trial omits the camera draws;
shadows and reflections can remain. An unknown node, empty run, or failed
readback is not a passing check. Inspect up to 64 subjects and 8 Mi scene
pixels per frame. Each subject costs an isolated draw and a readback of
the projected box (`readPixels`), falling back to the whole target when
the box crosses the eye. The inspection pass runs only on request in a
manual browser replay. Use [sequence](sequence.md) for automated checks.

`--omit` uses the reported `tick`. For a scene starting at tick 19,
`--at 0,1,2` samples ticks 19, 20 and 21; `--omit hero@20` affects the
middle sample. An unsampled tick fails the run and leaves an incomplete
report.

## Time a moving game

For an uninstrumented animation interval, add `--pace 180 --live` to a
normal capture. Compare with `--profile 180 --live --passes` separately.
Use the same machine, browser, viewport, quality and script, with other
GPU workloads stopped. Record the display type and vsync setting. Without
`--live`, each moving frame advances one tick, even on a slow display.

`--pace` skips timer queries, allocation hooks and readback fences. Both
modes record six moving warmup frames before the sample. The start tick
precedes warmup, the end tick follows the sample. `animationMs` measures
callback intervals, `motionCpuMs` submission (including driver stalls),
`tickEmaMs` the game's final tick-time estimate. `worst.index` is zero
based. `over16_7` and `over33_3` are interval counts. Fixed-frame draw
and state-call counts, allocation estimates, synchronized readback times
and available GPU times belong to `--profile`. A missing GPU time is
unknown. Never sum pass medians to estimate presentation time.

`startupMs` gives timestamps since page navigation in the manual host.
Wasm compilation and asset inflation overlap. `firstDraw` is submission
of the initial scene; `ready` includes manual link checks and browser
input registration. Both precede the requested replay preset and script.
Neither measures when the monitor finished presenting the image.

### Repeated parts

In the WebGL colour pass, up to eight copies of the same surface can
share a draw. Transforms and base colours can vary per instance. A
different surface finish, winding or glow starts a separate group.
For a rigid mesh with several parts, the next copy often comes after
other surfaces. The renderer looks ahead up to eight entries past a
break in the group. A copy can move forward only when its projected
box misses every intervening box at the current render size. A box
crossing the eye plane reserves the whole frame. Skins and prisms
block this reordering. Blended surfaces keep their separate depth sort.

Use `--inspect` to check which surface wins a depth tie. The ownership
pass follows the colour order. Use a separate `--profile` run to count
draws and triangles, then measure live intervals without profiling.
Fewer calls do not guarantee a shorter frame.

## Compare lighting, materials and poses at a frozen tick

In an offline build at `#manual`, run
`__B3D.relight({sun:{elevation:29},environment:{exposure:1.1}})`.
Blood merges the changes into the current lighting using the scene schema.
The override lasts for one draw. `__B3D.advance(0, true)` restores the
normal image. Neither call steps the simulation. A trial that cannot
render (for example, revealing too many lights) throws after restoring
the scene. The capture command stops before writing that variant and
leaves the report marked `incomplete`.

For repeatable comparisons write a JSON array to `build/lights.json`.

```json
[
  {"sun":{"elevation":25,"azimuth":160}},
  {"environment":{"bloom":0,"contact":0}},
  {"environment":{"haze":0.035,"warmth":-0.1}},
  {"nodes":[{"id":"body","material":{"rim":"#ffc880","rim_strength":0.55}}]},
  {"nodes":[{"id":"hero","position":[0,0.3,2.5],"rotation":[0,65,0]}]}
]
```

```sh
build/blood-3d capture dist/starter.html build/light-test --keys "45 a, 15 w" \
  --quality high --views lit,indirect --relight build/lights.json
```

Each view produces the original, then one variant per entry, numbered
from `-light-1`. The report includes the changes. The profiler always
measures the game's lighting. A different sun direction rebuilds local
reflections if the scene uses them. Baked illumination remains fixed.

`nodes` can address each **current** node ID once. `position`, `rotation`,
`scale` and `hidden` replace local values; `clip_time` seeks a model in
seconds and `blend_clip_time` its blended clip alone (`null` releases either). `material` merges with the current
instance paint; use `null` to clear a property. Shape, parent and game
state stay fixed. A pooled node can represent a different actor on a later
tick. Static reflection captures, HUD anchors, game hit areas and effects
already in flight do not move with a trial. Use this to compare a look,
then edit the source and replay to verify the whole interaction. A rejected
trial also leaves the game intact.

## Compare with Blender AgX in WebGL

`environment.look` defaults to `neutral`. `filmic` keeps its existing curve.
To try `agx`, pack a locally sampled Blender display atlas. No atlas ships
with the engine. Use an absolute path and keep the generated file outside
the checkout. Check redistribution rights before distributing a bundle.

In an isolated Blender session, run this with Blender MCP, setting `path`
to a new PNG. The reference is Blender 5.2.4, linear Rec.709 to sRGB, AgX,
Look None, 0 EV, gamma 1, no dither. Recheck the colours if the Blender
version or OCIO configuration changes.

```python
import bpy, numpy as np
path = "/path/to/agx-srgb.png"
scene = bpy.data.scenes.new("Display samples")
image = bpy.data.images.new("Cube", width=512, height=512, float_buffer=True, alpha=True)
try:
    scene.display_settings.display_device = "sRGB"
    view = scene.view_settings
    view.view_transform, view.look = "AgX", "None"
    view.exposure, view.gamma = 0, 1
    scene.render.dither_intensity = 0
    fmt = scene.render.image_settings
    fmt.file_format, fmt.color_mode, fmt.color_depth = "PNG", "RGB", "8"
    image.colorspace_settings.name = "Linear Rec.709"
    y, x = np.mgrid[:512, :512]
    t = (np.stack([x % 64, y % 64, x // 64 + 8 * (y // 64)], axis=-1) / 63.)**2
    rgb = 1.9 * t / np.maximum(1 - t, .008)
    image.pixels.foreach_set(np.dstack([rgb, np.ones_like(x)]).astype(np.float32).ravel())
    image.update()
    image.save_render(filepath=path, scene=scene)
finally:
    bpy.data.images.remove(image)
    bpy.data.scenes.remove(scene)
```

```sh
B3D_AGX=/path/to/agx-srgb.png tools/build-web.sh starter_web games/starter/scene.json starter
```

Packing makes the view available in both bundles. Select it in the scene
or pass `[{"environment":{"look":"agx"}}]` to `blood-3d capture --relight`
as a trials file. A missing atlas fails an AgX pack or trial. Native,
standalone `render_packed` and game code switching to AgX mid-play without
an atlas fall back to `filmic`. Low and fixed-point WebGL still use the
atlas when provided, subject to their scene buffer's highlight range.

The 64³ cube starts at the bottom left, with red across, green up and
blue advancing through eight tiles per row. Its bytes are display codes.
The grade pass decodes them only for contrast and saturation adjustments.
Exposure (2 for +1 EV) and warmth act before lookup. For calibration use
exposure, contrast and saturation 1, warmth and bloom 0. A display cube
cannot recover clipped radiance or reproduce a different light setup.
Reimport the exported GLB for comparison: `COLOR_0` multiplies base
colour once. Match the camera, clip times, blend and world Background
node explicitly; `world.color` alone can leave node lighting active.

## Choosing a WebGL preset

Blood Studio and `#manual` start on Ultra. Use `--quality ultra` with
`blood-3d capture` to request it explicitly, including on older builds.
Normal play starts on Auto or the player's saved preset. Use the selector
or call `__B3D.quality("ultra")` before the next draw.
The world keeps the window aspect ratio and the HUD stays
at display resolution. At 16:9 the fixed presets have these budgets.

| Preset | World pixels | Sun map | Bloom levels | Additional lighting when enabled in the scene |
| --- | --- | ---: | ---: | --- |
| Low | Up to 1152 × 648 | 1024² | 2 | Analytical sky, dynamic lights and baked light |
| Medium | Up to 1440 × 810 | 1536² | 3 | Filtered sky probe and a wider sun filter |
| High | Window | 2048² | 4 | Local probes, contact shade, local shadows, reflections and refraction |
| Ultra | Window with supersampling when it fits | 3072² | 4 | More shadow and contact samples, larger reflections and sharper underwater detail |

On Low, the composite pass estimates edge coverage from five HDR samples
under a luminance shoulder. Medium and High filter the tone-mapped image.
The composite stores luma in alpha. A 3 × 3 neighbourhood gives four
directions for reconstructing thin lines. Weighting both the slope and
the second difference keeps a bright wire distinct from the dark pixels
on either side. Follow long edges only where the colours on both sides
are consistent. Two more pairs of samples locate the nearest turns.
This needs no history across camera cuts, fast projectiles or menu changes.

A single sample can still miss a subpixel wire. On Ultra the scene gets
two samples per axis up to 1440 × 810 or 1.5 per axis up to 1920 × 1080,
subject to device limits. Resolve the graded colours in linear light.
At higher resolutions use the same edge filter as High. Diagnostics bypass
both filters. The wire test in `core/src/webgl_tests.blood` measures the
brightness and coverage of sloped geometry at known pixel widths.

## Automatic quality

Auto starts on High, with at most 1920 × 1080 pixels. Use a fixed setting
for reproducible captures. Only live frames supply intervals to
`FrameBudget`. It excludes the slowest interval in each window of 45
frames or 900 ms, caps each at 45 ms and ignores long tab suspensions.
Above 18.5 ms on average, reduce the quality by one step. If even Low
averages more than 17.9 ms, Auto keeps the Low shaders and 1024 shadow
map and trims the canvas budget from 1152 × 648 to 1024 × 576. Neither
the HUD nor the fixed Low preset changes. The live profiler splits the
trace at every change of scene size as well as shadow size.

If the windows on both sides of a drop have steady intervals (standard
deviation below 0.6 ms) and their means differ by less than 0.4 ms,
try the remaining cheaper settings before inferring a display cap. A
matching window can end after 15 samples. Two tiers that both miss every
other refresh on a 60 Hz screen can look like a steady 30 Hz display.
Restore the highest tier matching the best steady interval. A stable
cap below High still permits periodic promotion trials, for example
after a heavy battle ends on a 50 Hz display. Intervals clipped at 45 ms
cannot establish a cap.

After eight over-budget samples, submit any missing surface programs
for the next tier, at most one per frame. Linking can overlap the rest
of the window. The normal link check still runs on first use. See
[WebGL shader compilation](https://developer.mozilla.org/en-US/docs/Web/API/WebGL_API/WebGL_best_practices#compile_shaders_and_link_programs_in_parallel).
Auto reuses the canvas drawing buffer and presents only its lower-left
viewport when dropping resolution. Its depth and colour targets still
shrink. The default framebuffer needs no depth attachment. Use
`__B3D.targets()[2]` for the actual scene size and viewport coordinates
for picking. A window resize or fixed preset resets the backing size.

A 60 Hz display cannot reveal headroom by presenting sooner. After
twelve consecutive windows averaging at most 17.35 ms, try one step up.
Windows below 12.5 ms count twice. During the first two windows on the
new tier, roll back as soon as twelve samples establish an overrun.
If the trial falls back before 32 good windows (about 24 seconds at 60 Hz),
double the required run of good windows up to 96. A sustained recovery
restores the initial interval. Auto never selects Ultra.

## Tracking actors behind scenery

Set `"material": {"silhouette": "#ff7c43"}` on a node to keep it
readable through a wall. The tint applies only to the hidden part of
the actor in the main picture. It follows skinning, face winding,
alpha cutouts and UV motion. Blended surfaces come after the tint
on both backends. Looking through a pane does not mark the actor as
hidden. The pane can still cover a wall and its tint.

By default a visible marked actor blocks every other silhouette.
For a selected actor set `"silhouette_priority": true` beside its
`silhouette` colour to reveal it through ordinary actors as well.
It still respects visible actors with the same priority. This changes
the tint only. A hidden actor can contribute colour and still have
zero visible pixels in the opaque camera mask.

Both backends record the visible layer in the stencil buffer. They
draw the hidden parts of priority actors first, then ordinary actors,
in scene order within each group. A tint needs strictly greater depth
and higher priority than the recorded layer. A successful blend stores
its priority, so a sample receives at most one tint. The browser uses a
[stencil operation](https://developer.mozilla.org/en-US/docs/Web/API/WebGLRenderingContext/stencilOp)
on the same 24-bit depth texture it samples for fog and contact shading.
It marks actors at the end of the depth pass to keep the terrain fast.
The effect needs no full-screen pass. Diagnostic views omit the tint.

## Light sources

`light --id sun --size 3` sets a three-degree angular **diameter**. For a
local lamp, `size` is a diameter in metres. A point can still have a large
`range`. The range controls the falloff window and the set of surfaces the
renderer needs to visit. The emitter size controls how a polished surface
shows the light. The intensity describes the entire source, so growing the
source spreads the reflection and lowers its peak.

Each frame has 24 lamp slots. Fills under hidden parents can share
slots across rooms. For example, switching between two harbours with
16 lights each uses only 16 slots while one harbour stays hidden.
Lights with shadows always reserve their slots to keep the native
cube indices stable. A visible lamp with intensity zero also reserves
a slot. The browser projects each bounding sphere into masks
for 48 columns and 28 rows of the view. Each fragment intersects two masks
and visits the set bits, checking the actual distance as well. Turn shadows
off on fill lamps and frequent flashes with `shadows: false`. Both backends
allow up to eight lamps with shadows. Low and Medium keep sunlight shadows
and treat local sources as fills.

A lamp with a `parent` uses the same transform and visibility as
that node. Hiding an ancestor turns the lamp off. Reopening a scene
section restores the light with its original colour and intensity.

### Sweep a spotlight

```sh
build/blood-3d light scene.json --id beacon --position 0,4,0 --intensity 72 \
  --spot '{"direction":[0,-1,0.5],"inner":12,"outer":21}'
```

The MCP `light` operation takes the same `spot` object. Set it to `null`
to restore a point light. The direction defaults to local −Z. Give the
inner and outer half-angles in degrees, with `0 <= inner < outer <= 90`.
The default is 0 and 45. Put the lamp on a moving parent to move its
position and aim together. The Tidewatch lantern uses a swaying parent.
Keep opaque geometry clear of the aperture.

The squared cosine ramp follows
[KHR_lights_punctual](https://github.com/KhronosGroup/glTF/blob/main/extensions/2.0/Khronos/KHR_lights_punctual/README.md).
GLB export rotates the local −Z axis to match and converts the angles
to radians. The tile masks enclose only the spherical sector of the beam.
For a range R and outer half-angle θ up to 45 degrees, use a sphere
centred R/(2 cos θ) along the beam, with the same radius. Above that
angle the sphere around the far rim already encloses the tip.

With HDR and `environment.haze`, the browser also lights the air. Low
through Ultra trace 4, 5, 8 or 16 sun samples per ray, respectively, at
1/7, 1/6, 1/6 or 1/4 of the output dimensions. The local lights still
contribute on Low and Medium, which skip local shadow maps.

At each haze sample, intersect the camera ray with the range sphere and
[clip to the cone](https://www.geometrictools.com/Documentation/IntersectionLineCone.pdf).
Measure signed distance t along the ray from its closest point to the lamp.
For softened perpendicular distance r, the change of variable to
`atan(t/r)` absorbs the inverse-square factor `1/(r² + t²)`. Five samples
of the remaining visibility, density, scattering phase and falloff cover
even the sliver of a beam grazing the edge of a wall. Attenuation stops
at each sample, so moving the background cannot darken a shaft. Sky
pixels keep their authored colour and add local scattering. A four-tap
filter excludes foreground sun haze at the silhouette. This is single
scattering. Native surface lighting uses the cone without a volume pass.

### Shadows from a local light

High and Ultra include casters outside the main view. Each row of a depth
atlas holds six faces of a bulb, or up to six focused spotlights. With an
outer half-angle of 45 degrees or less a spotlight spends all the texels
of one square on its cone. A wider beam uses a full row like a bulb. Two
guard texels on each edge keep four bilinear comparisons inside the view.
WebGL uses the centre of the light for visibility. Native multipass renders
sample different points inside the bulb. Local shadows affect direct light
on surfaces and the shafts of spotlights in the browser. Reflection sets
and the cheaper point source fog approximation omit them.

| Tier | Requested face width | Depth storage per row |
| --- | ---: | ---: |
| High | 192 px | 864 KiB |
| Ultra | 384 px | 3.375 MiB |

A driver limit on texture dimensions can reduce the width. The atlas keeps
space for declared lights when a bulb dims or a spell ends. Emissive casings
allow a lamp to shine through. Put baked illumination on UV1 to keep the
underlying wall opaque. Colour draws keep the original index order. For local
shadows the browser groups triangles by location and uploads that
second index order at 12 extra bytes per triangle. This starts at
2,048 triangles for rigid parts and 3,072 for skins. It keeps a small
character together but lets each light visit only the nearby branches of
a large forest. Each group bounds the complete triangles. A skinned
group records just the joints that move those vertices. Each frame the
union of those transformed boxes encloses the weighted blend, including
any unweighted anchors that follow the mesh itself. See
[GPU Gems on omnidirectional shadow mapping](https://developer.nvidia.com/gpugems/gpugems/part-ii-lighting-and-shadows/chapter-12-omnidirectional-shadow-mapping)
for the six-view technique.

### A finite source on a glossy surface

High and Ultra approximate the average GGX lobe over the disc of the source.
Native quick looks do the same. Multiple native passes already sample the
solar disc and shadowed bulbs. Unshadowed bulbs still use the disc estimate.

For the core of the lobe, model the light as a uniform disc of squared
radius `b²` in the plane of half vectors. The average of the normalized
radial peak `a² / (π (a² + x²)²)` over that disc at distance `x` is

```text
t = a² + x² - b²
r = sqrt(t² + 4 a² b²)
D = (1 - t/r) / (2 π b²)
```

Here `a` is roughness squared. For nonnegative `t`, use the algebraically
equivalent `2 a² / (π r (r + t))` to keep the small-source limit stable.
In the shaders, the angular radius sets the projected area. At grazing
angles a circular footprint in half-vector space can give a stretched
reflection. As the source grows relative to the lobe, the estimate moves
towards angular distance from the mirror ray. Fresnel, masking and the
diffuse cosine still use the centre direction. The approximation is least
accurate when the light straddles the surface horizon.

The footprint uses the solid angle of the source. On very rough metal,
using that factor for brightness too would overstate the centre cosine.
For a white metal facing the camera at roughness one, integrating a
hemisphere gives a point-response ratio of
`4 ∫₀¹ z/(1+z) dz = 4(1−ln 2)`. Interpolate the gain with GGX alpha
squared so it reaches this value at the broadest limit and keeps the
original mirror footprint. Both backends check the endpoint against a
point light of the corresponding intensity.

A useful counterexample for testing this approximation is a row of metal
plates tilted by 60 degrees. Compare a point, a representative point on the
source and the disc result with a reference that integrates the incident
directions with equal solid angle. Check both brightness and the transition
at the rim. Background on the representative point method is in
[Real Shading in Unreal Engine 4](https://de45xmedrsdbp.cloudfront.net/Resources/files/2013SiggraphPresentationsNotes-26915738.pdf).

## Environmental light

Set `environment.probe` to 1 to use a procedurally lit sky on Medium and
above. The default is 0 for existing scenes. Values between these blend
with the analytical hemisphere model. The sky has six roughness slices,
a cosine-weighted irradiance slice and a split-sum BRDF table. Precomputing
weights for the zenith, horizon and ground lets the colours change without
reintegrating the sky. The sun stays separate. In WebGL the broad glow
around the reflected sun is bounded by the sky contribution in each
channel. A black environment leaves only the direct, shadowed highlight.

### Local reflections

For a fixed set, put a `reflection_box` on a stationary root. A group works
as well as a model. Give the walls and terrain that root as their parent.
Keep the actors and anything the player builds outside that subtree.

```json
{
  "id": "hall",
  "reflection_box": {
    "center": [0, 2, 0],
    "size": [16, 6, 12],
    "strength": 0.9
  }
}
```

The dimensions are full widths along world X, Y, Z in metres. Place the
centre in open space. Line up the boundaries with the surfaces a mirror
would show. On High and Ultra the first visible box with positive strength
provides a local environment when reflections and the sky probe are on.
Switching the visibility of scenery roots can select a different map.

High uses the box only on reflective materials. The renderer checks the
smoothest and most metallic texels at upload time, accounting for the
material factors. A roughness below 0.34 or metallic above 0.18 qualifies,
except on thin sheets. Ultra also brings the local colour into matte
surfaces. Medium and Low skip the capture. Native ray reflections keep
using the actual scene.

The reflected ray intersects the box in world space. Its hit point,
viewed from the capture centre, supplies the direction to sample. This
[box projection](https://developer.arm.com/community/arm-community-blogs/b/mobile-graphics-and-gaming-blog/posts/reflections-based-on-local-cubemaps-in-unity)
works best near the centre and fades back to the sky at the edges. Local
colour is premultiplied by coverage so a view of the sky through an opening
lets the ordinary sky lighting through.

The capture uses authored transforms, clips at the start of the scene,
the key light, sky fill and emissive maps. Rigid cutouts cast shadows in
the capture. Skinned and transparent parts are omitted. The set is static
even after seeking a replay or restoring a lost WebGL context. Changing the
sun or the sky palette requires a new capture. Keep these fixed on maps
that use a box. Exposure and cloud motion do not require a recapture.

A temporary strip of six 90-degree views supplies a small filtered atlas.
Keep the sharp faces separate to preserve straight lines on smooth metal.
Use octahedral coordinates for the broader lobes and irradiance. Filtered
importance sampling selects a mip per direction using the solid angle of
the sample and its location on the cube face. Limit the footprint to the
current face at both trilinear levels. At 96 pixels per face the resident
atlas is 576 × 192, using 864 KiB in RGBA16F or 432 KiB in sRGB8 with
8-bit alpha on the fixed-point fallback. See
[Filtered Importance Sampling](https://cgg.mff.cuni.cz/~jaroslav/papers/2008-egsr-fis/2008-egsr-fis-final-embedded.pdf)
and the [Khronos IBL sampler](https://github.com/KhronosGroup/glTF-IBL-Sampler).

## Clearcoat

A rough, pigmented surface can have a smooth skin. Paint the base with its
own normal and roughness maps. Set `"clearcoat": 1` and
`"coat_roughness": 0.23` on its material for a continuous varnish. Reduce
the first value to thin it out. Both values are optional overrides in
the scene. Absent factors in a GLB default to zero.

Both renderers implement the
[glTF clearcoat model](https://github.com/KhronosGroup/glTF/blob/main/extensions/2.0/Khronos/KHR_materials_clearcoat/README.md).
The outer dielectric has IOR 1.5 and uses the mesh normal unless the
asset supplies a separate normal map. Red modulates coverage and green
modulates roughness. These and the scaled tangent-space normal may
come from three different linear textures, all on UV0. A coat over
leather can stay glossy without inheriting the bumps of the grain.

The angle between the viewer and the outer normal sets one Fresnel
weight. It mixes the fully shaded base, including emission, with a
second specular response to the sky, sun and lamps. The two layers
share shadows. A second light bounce sees just the base. Water, prisms
and the `mirror_y` plane model their own interface and ignore clearcoat.

WebGL compiles the two-layer shader on first use. Planar reflections
and clearcoat use different programs so their textures can share units.
On High the coat sees its local reflection box. The pigment underneath
uses the regular roughness and metal thresholds for that box. Ultra
evaluates local reflections for both layers. Coated transmitting
sheets and diagnostic views keep the full shader.
Uncoated draws keep their original programs and texture fetches.

## Solid crystals

Use a prism for a cut gem, a small window with a visible thickness or a
glass paperweight. Both renderers take the following material on a node
or the same prism object in a glTF material's `extras.blood_prism`.

```json
{
  "roughness": 0.12,
  "glow": "#358ec9",
  "strength": 1.1,
  "prism": { "ior": 1.65, "filter": "#52bbf4", "core": 0.04 }
}
```

* Model one closed convex solid per mesh primitive, with outward winding.
  Split the normals and UVs as needed. Each edge must have two opposite
  incidences at identical positions. Use at most 32 planes and 64 triangles.
  Box faces made of two triangles count as one plane.
* Keep the part rigid, opaque and free of cutouts, planar mirrors and thin
  transmission. A transform animation works. Other parts, including a
  broken or open hull, keep the ordinary surface material.
* `ior` sets the refractive index (1 through 3, default 1.5). `filter` is the
  colour of initially white light after one metre, expressed in sRGB. White
  leaves it unchanged. `core` is the radius in metres of a luminous inclusion
  near the centre, default 0. It uses the glow colour and strength. A glow
  map also colours the body. Use small values on large solids.

The shader traces from the entry triangle through successive face planes.
Each interval contributes to the total attenuation distance, including any
legs due to total internal reflection. The web limits are 3 crossings on
Low, 6 on Medium and High and 8 on Ultra. Native uses 8. At the exit the
shader sees a cone of light from the sky and lamps, with the local probe
where available on the web. It approximates Fresnel transmission, following
one ray through each interface. It does not trace other scene meshes behind
the glass, scatter caustics on adjacent surfaces or model dispersion.

For an optical check, look straight at an unlit one-metre pane tilted 45°
around Y. With index 2, Snell's law gives an internal angle of 20.7°.
A small lamp on the other side appears 0.44 m off-centre. The entry and
exit can be in different light tiles. The browser and native tests exercise
this arrangement. See [PBRT on dielectric interfaces](https://www.pbr-book.org/4ed/Reflection_Models/Specular_Reflection_and_Transmission),
[ray paths through faceted gems](https://andrewdetwiler.com/sdf/notes/faceted-gems)
and the [glTF transmission and volume guide](https://github.khronos.org/glTF-Tutorials/AddingMaterialExtensions/AddingMaterialExtensions_003_TransmissionAndVolume.html).

## Water

Use a horizontal mesh with the opaque render mode. Keep the surface normal
pointing up. Its base colour is the water seen at great depth. Give it a
low roughness, a scrolling normal map, and a second set of coordinates for
anything fixed to the shore such as foam. Put sand, stones and the submerged
parts of the piers in the scene as ordinary meshes. A plane works too.

```json
{
  "id": "pool",
  "shape": {"kind": "plane", "size": [8, 6]},
  "material": {
    "color": "#14495b", "roughness": 0.18, "mirror_y": 0,
    "water": {"filter": "#398eaf", "caustics": 0.83}
  }
}
```

`mirror_y` selects the local reflecting height. On its own it gives a
mirror with no transmission. Adding `water` enables transmission and
defaults the plane to local zero. `filter` is the sRGB colour of white
light after one metre inside the water. Convert it to linear light before
raising each channel to the distance travelled. For GLB materials use the
same values in `extras.blood_mirror_y` and `extras.blood_water`. Keep
skinned meshes, thin sheets and optical solids separate. The built-in
animated water primitive has a known horizontal rest plane.

High and Ultra use one surface height per view, the first visible mirror
below the camera. A second camera reflected across this plane reverses
winding, discards submerged fragments and supplies the specular image.
The radiance target is RGBA16F with HDR and sRGB8 with alpha otherwise.
The latter keeps finer steps near black than a linear 10-bit image at
the same size. Both carry coverage so the sky can fill missing pixels.
Parts below the surface are also drawn from the original side at their
apparent depth. This gives the camera a view *under* the boardwalk even
where the main colour buffer only shows a plank. For a ray at angle θ from
vertical, Snell's law gives `sin(wet) = 0.75 sin(θ)`. A point one metre down
appears `tan(wet) / tan(θ)` metres down. Solve this per vertex in perspective
and once per view in orthographic projection. Use reasonably small triangles
on the bottom, especially near the camera. A wave normal shifts the sample
by the remaining difference between the two rays. Position and thickness
are approximate near steep faces and at the edge of the screen.

The submerged view holds colour and depth for meshes at half display width
and height on High and full display resolution on Ultra. Use explicit
geometry for the bottom, since the web pass skips the procedural floor.
A 256² tile collects sunlight refracted by a moving wave field. Each
triangle contributes in inverse proportion to its projected area and
folds accumulate additively. The first water material on this plane sets
the caustic strength from zero to one. Only direct sun receives this
pattern. Its focal depth is one metre, fading toward both the surface and
deep water. The waves are procedural, independent of the normal texture.

Low and Medium retain the lit surface, foam and scrolling normals. Turning
off `environment.reflections` also removes refraction. Native stills with a
ray tree trace the transmitted ray to the first solid hit, including the
floor, without the animated caustics. Quick native renders keep the
surface material. For background on the optics see [GPU Gems on underwater
caustics](https://developer.nvidia.com/gpugems/gpugems/part-i-natural-effects/chapter-2-rendering-water-caustics)
and [WebGL Water](https://madebyevan.com/webgl-water/).

## Rain on water and clearcoat

```json
{
  "id": "shower",
  "position": [-1,-0.8,0],
  "shape": {"kind":"rain","size":[28,8,22],"drops":550,"seed":83,"speed":11,"splash":0.21},
  "material": {"opacity":0.16,"color":"#adc2d6","glow":"#a6bfe8","strength":0.43}
}
```

`splash` is the maximum radius of the travelling wave in local metres.
Zero, the default, preserves the original rain mesh. With a radius set,
the box contains one tapered streak per jittered cell. The first visible
shower with impacts drives the normals of upward-facing water and
clearcoat. In WebGL this requires High or Ultra. Other settings keep
the falling rain. Put the bottom of the volume below every receiver.

At a surface point, undo the rain's wind drift and look up the cell.
Adding fractional height to the drop phase gives the time since that
streak crossed the surface, even on the first frame after a seek. The
ring slows down, fades and stays inside the cell. Use opacity to fade
the shower in and out. Overhangs do not shelter lower surfaces. The
effect has no simulation history and uses no render target.

See [Sébastien Lagarde's dynamic rain study](https://seblagarde.wordpress.com/2013/01/03/water-drop-2b-dynamic-rain-and-its-effects/)
for the appearance of drops on different surfaces.

## Lighting atlases

Use `TEXCOORD_1` to unwrap surfaces which share a repeating albedo texture
on `TEXCOORD_0`. In a glTF material the occlusion and emissive textures can
each specify `"texCoord": 1`. The red occlusion channel is linear. Emissive
images use sRGB and store radiance by default. To store **diffuse irradiance
divided by π**, set the material extra `"blood_irradiance": true` and use
the second UV set on the emissive texture. In linear space the renderer
multiplies that signal by the textured base colour, vertex paint and
nonmetallic fraction. This keeps the full resolution of the grain and
changes the reflected colour when a node receives a tint. Planar, submerged
and local captures also read metallic from the blue channel on UV0.
Native ray hits sample metal and roughness from the same 256² swatch
array as colour. Colour and emissive maps have priority if the array
fills up. Unallocated maps sample white, leaving the scalar factors.
Other glTF viewers will interpret the image as ordinary emission.

Use a `LINEAR` minification filter (9729) for a compact atlas with no
padding. Map each chart from the centre of the first texel through the
centre of the last. Avoid sliding its coordinates when animating a
different texture. A chart may hold a static lamp's energy and the light
reflected from permanent walls. Keep direct sunlight, actors and movable
equipment out of the bake. A UV1 chart will not punch holes in the
shadows as a glowing lamp casing can.

## Effects in WebGL

### Project a changing mark onto a surface

Use a GLB card with a padded RGBA base colour texture on its first
primitive. A hidden scene node is enough. Register the card during game
start so WebGL links its shader before the first impact.

```blood
let ash = s.decal_source("scorch")?
// Keep ash in the game and use it at the hit.
s.fx.decal(b3d.Decal {
    source: ash, at: point, radius: 1.1, reach: 0.06, angle: 41.0
    life: 2.8, cover: 0.9, light: 0.04, flash: 3.0
})
```

The projector is a square of side `2 * radius` in metres. It faces
`normal` (default +Y). Rotate it in degrees with `angle`. Keep `reach`
just large enough to catch the uneven stones or planks either side of
its centre. Anything inside that slab can receive the print, including
the feet of an actor. The texture alpha masks both `cover`, the fraction
of existing light removed, and the added linear colour. `flash` falls
off cubically over `life` seconds, leaving `light` as the whole print
fades. Set `cover` to zero for light alone. A positive `spread` reveals the
texture from the centre over that many seconds. Its pattern stays fixed
to the world as the visible area grows. These are unlit surface
effects. They do not change the material, shadows, physics or pose hash.

The renderer draws a rectangle around each projected box after opaque
lighting, before glass and particles. Each pixel samples camera depth
to locate the receiver. The shader computes texture gradients along the
projector plane so unrelated depths across a silhouette cannot spoil the
mip level. See [Bart Wronski's analysis of deferred decal
edges](https://bartwronski.com/2015/03/12/fixing-screen-space-deferred-decals/).
Adjacent prints from one texture share an instanced draw. The queue
holds 96 active prints in order, replacing the oldest at capacity.
Both ink and glow fade into haze and fog with their receiver. `s.fx.clear()` removes
them. Like the particles, these effects are WebGL only.

### Attach effects to a model

Place named empties in a glTF model to mark attachment points. For
example, to put a spark on each marker called `Nozzle`, `Nozzle.001` and
so on, use the node index returned by `s.node("engine")?`.

```blood
for nozzle in s.sockets(engine, "Nozzle") {
    s.fx.sparks(nozzle.translation, 0xffbd76, 2, 1.8)
}
```

`Stage.sockets` returns world transforms in model order, matching a
case-sensitive prefix. Mesh nodes and joints work too. It samples a
single instance at the current tick with its clip blend, offsets and
parents. Visibility does not affect the result. Cache the transforms at
startup for fixed scenery, including chapters that are currently hidden.

By default the stage advances effects once before each game tick.
A game with pauses or multiple steps per tick can set `s.auto_fx = false`
at startup. Call `s.step_fx()` once per active step to retire the previous
ground rings and age particles together. Skip both updates and emission
while paused. A sustained effect needs one call each step at its current
position. Give different fires different offsets in
seconds so their flames vary independently.

To pause model clips, falling bodies, texture motion and water as well,
call `s.manual_scene()` in `Game.start`. This transfers responsibility
for the scene clock to the game. Call `s.step_scene()` once per world
step after processing pause controls. An input tick can now run zero,
one or several world steps. In a replay `tick` counts inputs and
`sceneTick` reports world time, both starting at the saved scene tick.
The pose hash follows world time. `auto_fx` still controls effects.

```blood
let seconds = s.scene.tick.to_f32()/60.0
s.fx.torch(foot, 0xff650f, 1.0, seconds + 3.7)
s.fx.heat(foot.add(math.Vec3.Y.scale(0.6)), 0.37, 0.78, 1.6)
```

- `s.fx.jet(head, tail, 0xff6618, 0.35, seconds, 1.0/60.0)` draws a
  directed plume between two world positions with a radius of 0.35 m.
  For a projectile, sample the tail at an earlier point on its path.
  The strip follows depth along the shot. On impact, give the final
  plume a longer life such as 0.14 seconds to let it contract and
  fade. Its clock drives the flow without consuming random numbers.
- `torch` bends a bright core and cooler tongues using rising layers of
  noise. The height is in metres. It needs a single camera-facing quad.
  `flame` is a short burst with a fixed foot. `fire` scatters rising sparks
  of colour. The moving turbulence in [NVIDIA's Perlin Fire
  study](https://developer.download.nvidia.com/SDK/10.5/direct3d/Source/PerlinFire/doc/PerlinFire.pdf)
  informed the effect. Here the shader evaluates a profile in two dimensions.
- `glint` puts a thin highlight on a visible point. `shell` intersects the
  view ray with a sphere and tests its front surface against opaque depth. To
  break a shield, stop emitting and send a final shell with `shatter` set.
  It expands and dissolves over 0.38 seconds.
- `ripple` spreads along the horizontal plane. On High and Ultra, ripples
  with radius at least 0.9 m bend the background at the crest. `heat` uses
  the same pass. Its width and height are half-extents in metres and
  strength is the maximum shift in thousandths of picture height. Only
  the affected quads are shaded again, before the final edge filter.
- `s.fx.streak(previous, current, color, radius)` joins two positions
  with one camera-facing strip that tapers over 0.18 s. Call it each
  tick along a path. Soft caps share light at the join. A long shot
  still uses one instance and tests depth along its length. Skip the
  call when teleporting. Use `trail` for loose drifting embers.
- `drift`, `sparks`, `smoke`, `flash`, `blast` and `trail` take
  one call per event. See [the effect definitions](../core/src/fx.blood)
  for sizes, lifetimes and speeds.

WebGL sorts up to 1,500 motes by depth, then draws them in one instanced
pass. They read the opaque depth texture, which softens intersections
with the ground. A transparent surface cannot hide a mote behind it.
Each puff picks up the sky, sun and nearby lamps, including the spot
cones and lamp shadows available at that quality. Its radius softens
a light inside the puff. As smoke rises it thins into separate wisps.
Haze and fog use the air path to the centre of the particle. Long
streaks and jets interpolate between their two ends. These are
billboard approximations, so a large cloud can cross a sharp shadow
all at once.

The glow feeds bloom. To illuminate objects, use a lamp or bake the light
from a fixed source. Neither the particles nor their distortion affect
the simulation. The native renderer omits both.

## Native multi-pass renderer and benchmarks

Each native still averages multiple rasterised passes at 4x MSAA. Each pass
jitters the sun across its disc, picks one sky direction with its own shadow
map, and offsets the camera by a fraction of a pixel. One pass is the live
view.

- **HDR accumulation:** Multi-pass renders add RGB samples in 32-bit float
  with a compute shader before bloom and tone mapping. Sums take 12 bytes
  per pixel (about 95 MiB at 3840x2160). A single pass resolves directly to
  the HDR image. Pausing `view` uses 24 passes by default. Above
  16,777,216 pixels, `view` keeps full resolution and runs one pass to stay
  within the GPU buffer limit.
- **Point light shadows:** Each point light uses six 512x512 cube shadow
  maps. Pass 1 draws cubes for all lamps; each later pass redraws one lamp
  from a new point inside its bulb, so extra lamps do not slow later passes.
  `size` sets shadow softness. Faces with nothing in range are skipped, and
  emissive casings let light pass through.
- **Occlusion, bloom and look:** Occlusion maps dim only ambient light
  (sky, ground, reflections); direct sun and lamps use shadows.
  `environment --bloom 0` turns bloom off. `environment --look filmic`
  switches neutral colours to softer AgX-style highlights.
- **Software ray-traced reflections:** Surfaces with roughness below 0.5
  trace rays over scene triangles with no ray-tracing hardware. Rougher
  surfaces scatter slightly per pass. Each model builds one search tree;
  each frame builds an instance tree plus new trees for skinned models.
  Renders of 64+ passes trace rays on every fifth pass, and 32+ passes on
  every third, weighted accordingly. Hit points shade sun, sky and lamp
  shadows with textures capped at 256x256 and mirror only the sky (one
  bounce). Scenes without smooth surfaces skip tree construction and keep
  the base shaders. Scenes over 1,000,000 triangles or 128 MB of search
  trees mirror only the sky. `environment --reflections false` disables
  reflections.

Measured with `tools/bench.py` on an Intel UHD Graphics 630 with the
155,000-triangle observatory (two lamps) unless noted:

| Workload | Median |
| --- | --- |
| Program binary | 2.5 MB |
| `libwgpu_native.so` | 9.3 MB |
| First picture (empty shader cache), 1 pass, whole process | 1301 ms |
| 1280x720, 1 pass, whole process | 759 ms, 222 MB peak |
| 1280x720, 128 passes, whole process | 6272 ms, 248 MB peak |
| Observatory with reflections, 1280x720, 64 passes, whole process | 3438 ms, 248 MB peak |
| Observatory without reflections, 1280x720, 64 passes, whole process | 2644 ms, 248 MB peak |
| Yard with reflections, 1280x720, 64 passes, whole process | 2519 ms, 230 MB peak |
| Yard without reflections, 1280x720, 64 passes, whole process | 2182 ms, 230 MB peak |
| 4 views at 640x480, 64 passes, whole process | 8035 ms, 251 MB peak |
| `validate`, whole process | 176 ms |
| 1280x720, 1 pass, running MCP session | 142 ms |
| 1280x720, 64 passes, running MCP session | 2812 ms |

At 64 passes, reflections add 0.8 s on the observatory (+30%) and 0.3 s on
the yard (+15%), or 0.17 s on a single-pass observatory frame. Scenes
without point lights skip lamp shadow passes.

`tools/bench.py` prints the GPU adapter after the first sample and stops
on known software drivers. Pass `--allow-software` or set `B3D_SOFTWARE=1`
to run on a CPU fallback.

### Local usage log

Every CLI/MCP command appends one line to
`$XDG_STATE_HOME/blood-3d/usage.jsonl` (default
`~/.local/state/blood-3d/usage.jsonl`) with only timestamp, tool, surface,
command name, duration, status and error code—no paths, arguments or scene
names. Unknown commands log as `unknown`. Folder mode is `0700`, file mode
`0600`. `BLOOD_3D_NO_LOG=1` disables logging and `BLOOD_3D_LOG_FILE=path`
moves the file. `blood-3d usage --days 7` reads the newest 16 MB.
