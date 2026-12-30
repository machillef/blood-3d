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

Actor rules apply to all selected subjects in the full frame, independent
of `box`. Use a separate run for actors with different expectations.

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

### Check a selection in the player camera

If the game reports one selected track in `game.focus` (zero for none)
and uses `HudBar.marked` with the same `track`, try:

```sh
build/blood-3d play --actions '[{"pointer":[340,270],"ticks":1},{"ticks":3}]' \
  --inspect @tracked --cue focus > build/focus.json
build/blood-3d sequence "$(jq -r .sequence.report build/focus.json)" \
  --actors '{"cue":"focus","min_cue":8}'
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
is null. This
heuristic counts RGB changes of at least 24 in any 8-bit channel inside
the bar's box padded by twice its height, clipped to the viewport. Nearby
animation or CSS transitions can affect it. A displaced marker can pass.
Check the actual picture for alignment and readability. Custom markers and
feedback between samples are outside this check.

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

After building the CLI, run the independent PNG fixtures and CLI/MCP
comparisons without a browser or GPU:

```sh
PYTHONPATH=tests python3 -m unittest -v test_program.Sequence test_program.Doors.test_help_names_every_tool
```
