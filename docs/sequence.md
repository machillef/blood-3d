# Review one rendered replay

```sh
build/blood-3d capture dist/starter.html build/walk --size 640x360 --keys "12 w" --at 6,7,8,9,10,11,12
build/blood-3d sequence build/walk/report.json --region centre --box 240,90,160,180
```

`sequence` reads the lit PNGs next to the report. Start with measurements.
Choose limits for the shot, its sampling interval, and the area that should
move. For example, these MCP arguments allow one repeated sample:

```json
{
  "report": "build/walk/report.json",
  "region": "centre",
  "box": [240, 90, 160, 180],
  "tile": 16,
  "ticks": [6, 7, 8, 9, 10, 11, 12],
  "expect": {"max_freeze": 1, "max_pop": 24, "min_contrast": 6}
}
```

Use the same arguments as CLI flags (`--expect @limits.json` or inline
JSON). `region` labels one area. `box` is `[x,y,width,height]` from the
top left of the **saved PNG**, defaulting to the whole picture. Add the
reported `clip` origin to locate a box in the browser viewport. `tile`
sets the side of each square in pixels (4 to 8192, default 32); tiles start at the
box origin and stop at its edges.

## Reading the result

Check `errors` in the JSON. As with `validate`, a completed measurement
returns success even when limits fail. Each entry under `metrics` reports
the worst `value`, `tick`, pixel `box`, and corresponding `ticks` and
`files` in comparison order. `severity` is `info` without a limit, `ok`
inside it (including equality), or `error` outside it. An invalid capture or an expectation with
no eligible samples fails the command (CLI exit 1, MCP `isError`).

Distances are mean absolute differences over RGB channels in displayed
8-bit values, computed separately for each tile. All limits are optional.

| `expect` key | What to inspect |
| --- | --- |
| `max_pop` | For A, B, C, `(before + after - drift) / 2`, where the distances are A→B, B→C and A→C. A flash that reverses at B stands out. A monotone fade gives zero. Check the worst tile for flicker, effects or an object crossing and leaving quickly. |
| `max_freeze` | Longest run of repeated samples after the original, with exactly equal RGB throughout the box. A held pose may be intentional. Changing HUD pixels can hide a frozen actor; narrow the box. |
| `min_luma`, `max_luma` | Darkest and brightest box means. Luma uses Rec. 709 weights on displayed RGB. |
| `min_contrast` | Lowest spatial standard deviation of luma in the box. A flat fill gives zero, even at mid grey. |
| `max_join` | For a loop sampled **without** repeating the start, excess of last→first `distance` over the mean of the transitions immediately `before` and `after` the join, floored at zero. Sample at a regular interval. |
| `max_phase` | Direct first→last distance. For a capture **including** the same phase again, set this to `0` to require identical RGB. This is independent of adjacent motion. |

`cuts` lists exact ticks that start new shots. A cut excludes the incoming
pair, breaks a freeze and excludes triplets crossing it. `pairs` and
`triplets` count remaining comparisons. The endpoint comparison is
independent of cuts. The join needs at least three samples with uncut
first and last intervals of equal length. Unavailable metrics are omitted.
These checks sample pixels; they cannot establish continuity between
captures, live frame pacing or artistic intent.

## Pauses, actors and effects

For a long replay, find the crossings first. `--states --inspect` measures
camera depth and isolated draws at each sample without encoding masks or
taking screenshots. For example, find the first missing camera submission:

```sh
build/blood-3d capture dist/starter.html build/scan --keys '12 a' \
  --at 8,9,10,11,12 --quality high --inspect hero --omit hero@11 --states
jq '[.frames[] | select(any(.coverage.subjects[]; .status == "not_submitted")) | .tick]' build/scan/report.json
```

Rerun at 10,11,12 with the same flags except `--states` and a new output
directory. Check the PNGs and run `sequence` on **that** report. A scan
alone cannot verify final colour or the mask. `sequence` rejects it, even
if the output directory contains older pictures. Use `--without-fx` and
`--without-actors` only when saving pictures.

Use `--holds '[42,43]'` when 42 must match the preceding captured frame
and 43 must match 42. These pairs break freeze runs. A changed RGB channel
anywhere in the box fails a hold. Use `--no-hud` at capture time if a
pause menu is supposed to change. Camera moves still change the picture.

```sh
build/blood-3d capture dist/starter.html build/actor --keys '12 a' \
  --at 10,11,12 --quality high --inspect hero --without-fx --without-actors
build/blood-3d sequence build/actor/report.json --actors '{"min_visible":1}'
```

Replace `--without-actors` with `--omit hero@11` in the capture command. With `--actors '{}'`
the review reports `not_submitted` at tick 11: the actor covers pixels in
isolation but had no opaque camera draw. Check for intentional culling.
An actor fully blocked by another draw also has zero visible pixels, but
does not fail this check. `longestOcclusion` counts **successive samples**
in which the same subject was submitted yet fully occluded. It includes
the blockers at the end of that run. Cuts and missing samples break runs.
See [how the masks work](rendering.md#inspect-a-moving-actor).

Actor rules use the full frame, independent of `box`. General limits apply
to every selected subject. Point checks use their own selectors.

| `actors` key | Expected result |
| --- | --- |
| `required_tracks` | Each listed nonzero gameplay ID occurs exactly once in every sample. Use IDs expected by the simulation. Omit the rule across spawn and retirement. |
| `min_visible` | At least this many opaque scene pixels. Pixel counts depend on the internal target size, including supersampling. |
| `min_target` | Require a solid square of this side length in scene pixels, recomputed from the saved mask. A long thin sliver can pass `min_visible` and still fail this check. A `small_target` finding includes the best `[x,y,side]`, or null. Test the actual click separately. |
| `min_fraction` | A nonempty isolated mask with at least this fraction visible (0 to 1). Uses pixel counts before rounding. A tiny, fully visible tip at the screen edge can pass; combine with `min_visible`. |
| `max_occlusion` | Allow this many consecutive fully blocked samples of a submitted actor. Report the first sample past the limit, once per run. Cuts, missing actors, camera omissions and empty masks break runs. |
| `anchor_rect` | Keep the projected node origin inside `[left,top,right,bottom]` in normalized viewport coordinates, measured from the top left. This checks the pivot, not the edges of a mesh. |
| `foot_y` | `[min,max]` for the lowest posed vertex in world metres. Include expected compression or bounce. Use only if mesh bounds are a meaningful contact proxy. |
| `contact` | Measure a named skin joint during consecutive low samples. Set `joint` and `max_y` in world metres. Optional `track` restricts this rule to one gameplay ID. Optional `max_drift` limits horizontal displacement from the first sample of each contact. |
| `motion` | Follow one point through consecutive ticks, including loop boundaries and declared transitions. Check `complete` and the measured peaks. |
| `link` | Compare two points or posed boxes at the same time. Require clearance, check a rigid attachment or measure launch alignment. |
| `signal` | Require an inspected node to contribute pixels, optionally in a display colour range, during a game event. |
| `max_step`, `max_turn`, `max_scale_step` | World distance, largest local Euler component change in degrees (shorter arc), or largest local scale component change per input tick. Each uses the mean step across a sampled interval. |
| `moving_rig` | When true, require a changed sampled bone pose for each comparable, unheld pair. Use for moving rigs, excluding intentional stepped poses. |
| `min_edge` | Mean strongest-channel RGB difference across four-connected silhouette edges in the displayed PNG, from 0 to 255. |
| `max_fx` | Mean strongest-channel change over visible mask pixels versus the paired `--without-fx` picture, from 0 to 255. |
| `min_contribution` | Mean strongest-channel change at the same pixels versus `--without-actors`, from 0 to 255. Low values can indicate a HUD covering the actor, opaque fog or camouflage. |
| `min_target_contribution` | Same comparison only inside the largest owned square. A panel can cover the suggested click while leaving much of the body visible. `faint_target` includes the square and its mean change. |

The last four are heuristics. Colours are sampled at mask pixel centres;
HUD, upscaling, neighbouring objects and light spill can affect the result.
A high change can improve visibility. Inspect `weakestEdge`, `largestFxChange`
and both `leastContribution` and `leastTargetContribution` with their images
before setting limits. A square with a high mean can still have an obscured
centre. Check the HUD bounds and send a real pointer event. When several
subjects are removed together, this measures the group at each subject's
pixels. Inspect just one for an individual comparison. Shadows, reflections
and effects can remain. Fully occluded actors have no samples for these
colour checks; set `min_visible` if you require coverage.
`actors.findings` keeps the first
32 violations; the top-level `errors` counts all violations. Motion follows
nonzero `track`, falling back to node ID. `world` is the posed origin,
including parents and bob. `rotation` gives local `[x,y,z]` degrees (YXZ
order), including spin and sway at the scene tick. `scale` is local.
All three retain the sampled float precision. On holds, comparable
transforms and rig digests must stay still. A full turn between samples
can look still. Euler components can jump as pitch crosses ±90°.

### A moving rig can still slide

Find a named `joint:true` in the GLB's `inspect` output. Sample every tick
through one stride. For example, in a game with a walking `hero` and a
skin joint named `Heel`:

```sh
build/blood-3d play --keys '60 w' --at 31,32,33,34,35,36,37,38,39,40 \
  --inspect hero --joints '["Heel"]' > build/stride.json
build/blood-3d sequence "$(jq -r .sequence.report build/stride.json)" \
  --actors '{"contact":{"joint":"Heel","max_y":0.08,"max_drift":0.03}}'
```

Calibrate `max_y` from `frames[].coverage.subjects[].joints[].world` in
the report. Inspect both a lift and a known plant. A pivot can sit above
the sole. The heuristic assumes level ground and a stationary surface.
Compare `actors.contact.worst.drift` and `bodyTravel` in XZ on straight
sections and bends before setting a limit. Both are distances between
endpoints. Each low interval contributes at most one finding, at the
first crossing. A lift, missing or hidden actor, gap in ticks, hold
or cut starts a fresh measurement. Missing or ambiguous joint evidence
and runs with no consecutive low samples cannot pass. Use `min_visible`
separately to require a visible actor. This does not test individual
joint visibility or establish that a foot should be planted.

Compare both feet on the **same inputs and ticks** after a change. For
points with a common height threshold, capture both names in `joints`
and pass, for example,
`{"contact":{"joints":["Heel.L","Heel.R"],"max_y":0.08,"max_drift":0.03}}`.
Each point needs at least one consecutive low pair. Counts combine the
points, but each starts and ends its own interval. `intervals` counts
those with a pair and `overLimit` counts those exceeding `max_drift`.
The first 32 appear in `windows`. Match by track, joint and `from` through
`through`. `tick` is the peak sample, which can precede the end. Check for
lost contacts and new failures even when the overall peak drops.

### Check motion at a boundary

In the external Starter, hold a direction and check the hero's movement
and clearance from the hunter in one pass.

```sh
build/blood-3d play --keys '5 d' --at 0,1,2,3,4,5 --inspect hero,hunter > build/step.json
build/blood-3d sequence "$(jq -r .sequence.report build/step.json)" \
  --actors '{"motion":{"node":"hero","max_step":0.08},"link":{"a":{"node":"hero"},"b":{"node":"hunter"},"bounds":true,"min_gap":0}}'
```

Choose one `node` or one nonzero `track`. Add `joint` for a named glTF
joint, empty or mesh socket. Include the name in the capture's `joints`
list (up to eight). On small models `--joints '["*"]'` keeps up to 64
named transforms per model. Use a short capture and inspect the rows
under `frames[].coverage.subjects`. Rebuild the game to capture axes,
sockets, parent placement and `playback`.

To locate suspicious joints without a name, use
`{"motion":{"track":4,"joint":"*","space":"model"}}`. This scans all
named points **present in the capture**. Check `points` against the rig.
The largest changes give a joint, tick and image for a closer look.
Sample and pair counts include every point. Gaps, clip transitions and
loops count once per frame. Ambiguous or changing name lists are gaps
in the evidence.

For example, with a captured wrist use
`{"motion":{"track":4,"joint":"Wrist","seams":[62],"max_seam":0.05,"max_accel":0.03}}`.
Include ticks 60–63. Each seam tick marks the **second** sample of a
boundary pair. The tool also detects changes of the active clip or
secondary clip and short primary-clock wraps in either direction.
Custom poses, large seeks and blend weight changes can need explicit
seams. Missing ticks, holds, cuts and identity changes break continuity.

* `max_step` and `max_seam` bound point displacement over one tick.
  `max_accel` bounds the change in displacement vector over three ticks.
  Use `min_y` and `max_y` for a known range of pivot heights.
* Positions use world metres. `"space":"model"` isolates a named joint
  from the actor's movement and scale, in the model's own units.
  World-only `max_axis_turn` checks the largest angular change of the
  three posed axes in degrees. Nonuniform scale can affect the result.
* `max_length_step` bounds how much the distance to the immediate parent
  changes in one tick. It needs at least one point with a parent. Look
  at `largestLengthStep` and `lengthPairs`. A translating socket or an
  intentionally stretchy rig can exceed a limit meant for rigid bones.
* Check `actors.motion` for the largest step, acceleration, axis turn and
  seam, with ticks and image names. Check `gaps` and `skipped` too. A pass
  covers only measured intervals. `motion_unobserved` counts as an error
  when a requested comparison could not be made.

### Check an attachment or a launch

`link.a` and `link.b` take the same point selectors. For a rigid bone
give its two joint names and a calibrated `min_gap` and `max_gap` in
metres. For clearance, `bounds:true` uses posed opaque world boxes.
Positive gaps measure separation. Negative gaps give the shortest
axis translation required to separate overlapping boxes. A box overlap
is only a clipping lead, especially for rotated or concave meshes.

```json
{"link":{"a":{"node":"turret","joint":"Bore","axis":[0,0,1],"reach":0.2},
         "b":{"node":"bolt"},"spawn":true,"max_gap":0.01}}
```

Supply the bore and bolt to `inspect` by scene node ID and `Bore` to
`joints`. The optional local `axis` is transformed and normalized before
adding `reach` world metres. Use the actual muzzle socket directly if
available. By default the check uses all jointly shown samples. Specify
`ticks` for known events, or `spawn:true` to require a consecutive hidden
then shown pair for B. Shown refers to the scene flag, independent of
camera occlusion. A recycled pool slot can change purpose without hiding.

Some games move the projectile once before the first draw. If that
timing is known, add e.g. `"backstep_tolerance":0.001` with `spawn:true`.
Capture the hidden tick and four consecutive shown ticks. The first
three positions estimate the origin one tick earlier under constant
acceleration. The fourth must agree with the prediction within the
given distance. Compare `firstShownGap`, `gap` and `residual`. An estimate
cannot prove spawn timing. For a steering or bouncing shot, instrument
the game to report the logical origin instead. `link_unobserved` and
`complete:false` flag insufficient evidence.

### Measure the part that moves

A rotating mesh can have its origin far from its axle. Supply a local
`offset` to `motion` or a `link` endpoint to follow a particular point.
For example, `{"motion":{"node":"cart","joint":"Hub","offset":[0,0.3,0]}}`
uses the captured axes, including scale, to report world motion of a
point 0.3 local units above the socket. Use one joint or the node.
For point links, the offset applies before any world-space `reach`.

For a sphere against another sphere or an oriented box, request
`solids:true` instead of `bounds`. New captures record the dimensions
of plain boxes and spheres. A positive gap means clearance. A negative
gap is the translation distance to separate the two solids, negated.
Name the contact interval and acceptable gap range for intentional
contact. A zero-overlap rule can flag every tick of a correct attachment.

```json
{"link":{"a":{"node":"ball"},"b":{"node":"board"},"solids":true,
         "min_gap":0.02,"adjust":"b","direction":[1,0,0],"max_shift":0.4}}
```

* For older captures, models and rounded shapes, provide a local
  `radius` or full box `size` on the endpoint. Results mark these as
  proxies. The default centre is half a height above the base.
  Supply `offset` for a different local centre, e.g. on a socket.
  Shear, nonuniform sphere scale and unsupported pairs leave gaps
  in the evidence. Tests cover sampled poses only.
* Omit the last three options above for measurement alone. For a
  scene-owned position, specify one allowed direction in parent space
  and a shift cap in world metres. The proposal finds a common exit
  from the violating poses and rechecks previously clear samples.
  See `actors.link.correction.predictedMinGap`. Recheck the actual
  edit in the game, including nearby objects and other routes.

### Try a reversible local translation

For a static attachment with a scene-owned position, add
`"adjust":"a","max_shift":0.2` to a point link with `max_gap`. Name
the movable node by ID, without a joint. Use independent endpoints.
The solver converts the error to parent space at each pose, averages
the translations and projects the result back into every captured
frame. It needs two complete samples and checks both limits in world
metres. No edits are made during measurement.

```sh
jq -e '.actors.link.correction | select(.status=="proposed")' build/review.json > build/fix.json
jq .changes build/fix.json > build/changes.json
jq .undo build/fix.json > build/undo.json
build/blood-3d edit game/scene.json --changes @build/changes.json --dry
```

Work on a disposable copy. Check that the parent and the old position
in `undo` still match, the target is independent of the moved hierarchy
and game code does not overwrite that position. Inspect the dry run.
Apply by omitting `--dry`. Replay both the original and a new pose,
check neighbouring clearances, game outcomes and unrelated motion,
then run `edit` with `@build/undo.json` to restore the position. Keep
the original file too, since writing JSON can change its formatting.

### Check a selection in the player camera

If the game reports one selected track in `game.focus` (zero for none)
and uses `HudBar.marked` with the same `track`, try:

```sh
build/blood-3d play --actions '[{"pointer":[340,270],"ticks":1},{"ticks":1},{"ticks":1}]' \
  --inspect @tracked --cue focus --clutter > build/focus.json
build/blood-3d sequence "$(jq -r .sequence.report build/focus.json)" \
  --actors '{"cue":"focus","min_cue":8,"max_delay":1,"min_duration":2,"max_cue_gap":30,"clutter":{"min_camera":0.5}}'
```

Use your field and a real click from your replay. In MCP pass the returned
`sequence` arguments unchanged for the default minimum of one pixel. A run
with no selected sample is inconclusive and returns an error.

- `cue_owner` means the tracked marked bars disagree with the field,
  including a stale mark after clearing selection.
- `cue_actor` means the selected actor owns no opaque scene pixels in the
  camera mask. Use `pairs` and contribution checks for a HUD covering a body.
- `cue_hidden` means the bar is hidden or has no box in the viewport.
- `faint_cue` means too few display pixels
  changed when only the marked class was removed. Compare the lit and
  `plain-` PNGs at the same tick. The ordinary meter stays in the picture.

`actors.cue.weakest` gives the smallest measured count. Check
`pairedSamples` against `activeSamples`. With no pair, `changedPixels`
is null. The tool counts changes of at least 24 in any 8-bit RGB channel
inside the bar's box padded by twice its height, clipped to the viewport.
`farthest.gap` is the distance in **display pixels** from the centre of
the changed pixels to the nearest visible pixel of the selected actor.
Choose `max_cue_gap` for the camera scale and design. Use `cue_rect`
to constrain the centre to a normalized [left, top, right, bottom] box.

For a game message use a scalar event field and a HUD panel. For example,
if the player expects a banner upon winning, capture the last action with
its prefix and include a sample just before the win.

```sh
build/blood-3d play --actions @build/finish.json --inspect hero --cue phase \
  --panel '{"name":"banner","when":"won","contains":"Victory"}' > build/win.json
jq '.sequence.actors + {min_cue:20, max_delay:1, min_duration:2}' build/win.json > build/check.json
build/blood-3d sequence "$(jq -r .sequence.report build/win.json)" --actors @build/check.json
```

In MCP add the limits to `sequence.actors` on the result from `play`.
Use any inspected node and one of `banner`, `hint`, `menu`, `status`, `stats`
or `meter`. A match needs the substring in the panel's displayed text
(ASCII case-insensitive, collapsed whitespace) and enough changed pixels
when suppressing its text paint. The comparison covers all panel text.
A matching message outside the event can trigger `cue_stale`.
Other text, CSS effects and transitions can affect the count. Check the
picture for readability. These checks cannot judge the wording, styling
or meaning of a custom indicator.

Setting either timing limit requires consecutive simulation ticks from
before each event. The first active tick or a switch to another selected
track starts the clock. Allow `max_delay` ticks (default 0) to the first
visible response, then require `min_duration` visible ticks (default 1).
The cue should persist for the active state. A late arrival still appears
in `cue.timing.slowest`. Check findings even when `timing.complete` is true.
An unobserved start, cut or unfinished window can make timing unavailable.
Events entirely between samples and real-time display latency are unknown.

### Distinguish camera occlusion from a covering HUD

For an in-world indicator, capture with `--inspect beacon --pairs` in
`play` or `--inspect beacon --without-actors` in `capture`. Use an
explicit contract from the game. For example, a lit beacon should
contribute a visible blue patch while the route is available.

```json
{"signal":{"node":"beacon","field":"available","when":true,
           "color":"#4080ff","tolerance":40,"min_pixels":12}}
```

Use `"every":true` in place of both `field` and `when` to require
contribution on every sampled frame, including the opening. Reserve
that check for objects which should always be in view.

Only owned scene samples that change by at least `delta` (default 24
in any displayed RGB channel on actor removal) count. Optional
`color` and `tolerance` test each final channel, including HUD and
lighting. The default tolerance is 24. Use `max_pixels` for an
upper bound. Check `least` for depth ownership, change and colour
matches, and `complete` for missing observations. A visible object
can still show the wrong colour. These counts depend on resolution
and the removal group. They do not establish player recognition.

With `--clutter`, capture the same tick with and without the inspected
actors, each with and without the HUD. Use small windows. For example,
run `sequence` on the selection capture again with the relevant track.

```sh
build/blood-3d sequence "$(jq -r .sequence.report build/focus.json)" \
  --actors '{"clutter":{"track":2,"min_camera":0.6,"min_retained":0.5,"min_target_retained":0.8}}'
```

Select one `track`, one `node` or all shown subjects. Compare the worst
samples in `actors.clutter`.

- `leastCamera` gives the visible fraction of the isolated opaque mask
  and the depth blockers reported by the renderer.
- `leastRetained` counts owned mask pixels where removing the inspected
  group changed the picture by at least `delta` (default 24) without the HUD.
  It reports the fraction still meeting that threshold with the HUD.
- `leastTargetRetained` repeats that comparison inside the solid target
  square. A HUD that lets clicks through can still hide the target.

Missing comparison pixels can make a requested limit unavailable. Check
`complete` and `missing`. Test an individual actor when other inspected
actors, shadows or effects might influence the result. Low contrast,
busy backgrounds and subjective clutter still need inspection.

For example, during a fixed-camera crossing an actor may pass behind a post
for two samples. Use `{"max_occlusion":2,"anchor_rect":[0.1,0.2,0.9,0.8]}`
to find a longer obstruction or a wrong path. To list even brief losses of
coverage, review the same run with `{"min_fraction":0.1}` instead. Keep a
fixed sampling interval if the length of the obstruction matters.

## Matching a run

Use a fresh output directory. `sequence` requires increasing `frames[].tick`
and checks every `lit-0000.png`, `lit-0001.png`, … against `imageSha256`
and `viewport` or `clip`. It ignores other views and files outside the
manifest. Leftover pictures cannot fill missing digest entries or rescue
a states-only or incomplete report. With `actors`, the tool also checks
the ID masks, visible counts and paired effect images. It requires
uncropped frames and keeps one mask and at most one of each paired image at a time.

Pass `--html_sha256` with the expected standalone HTML digest, `--ticks`
with the exact tick list and `--replay_sha256` with the expected script
digest to reject a different build, sampling plan or input. `capture`
hashes the UTF-8 string passed to `--keys` or the trimmed contents of
`--script`. For example, `printf %s '12 a' | sha256sum` gives the digest
of the example above. `html_pinned`, `ticks_pinned` and `replay_pinned`
show which comparisons ran. Keep the build revision, checkpoint and
rendering settings with the capture. The script digest excludes those
inputs. These checks trust the report and do not reopen the game.

The reader keeps a rolling triplet and the first frame. It accepts 2 to
4096 samples, reports up to 16 MiB, viewport sides up to 8192 pixels and
PNGs up to 64 MiB and 8,388,608 pixels each.

The PNG fixtures and CLI/MCP comparisons need no browser, GPU or built
program. `tools/verify --replay` also builds the CLI and checks one report
through its command line and its MCP server:

```sh
tools/verify --fast core/src/sequence_tests.blood
tools/verify --replay
```
