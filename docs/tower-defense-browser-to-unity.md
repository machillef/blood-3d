# Arcane TD: art direction, browser performance and a Unity port

Research note · 27 December 2026 · [Source snapshot `15cb10f`][base] · Proposals for testing

**Keep the towers and enemies in live 3D for the first browser trial.** Frame the
board from a consistent elevated angle, paint broad areas of light and colour
into the materials, and reserve the strongest accents for things the player
can act on. Keep illustrated portraits and effects. Challenge that choice with
one genuinely drawn enemy and one rendered sprite before committing to a roster.

**We cannot tell which production method players prefer.** The evidence below
supports testing what players can see, predict and select during a fight.
The strongest reason to start with live models is specific to Arcane: it
already has aiming towers, articulated enemies and a working browser game.

| Decision | First experiment | Evidence that would change the plan |
| --- | --- | --- |
| Art | Frost and one scarab at the crowded bend in Sun Court | A matched alternative improves recognition or appeal without sacrificing control, cost or motion. |
| Blood 3D | Replay that fight, compare a visual change, then measure all three courts on a physical display | If it catches no extra mistakes and takes longer than direct iteration, remove the extra review step. |
| Unity | After the browser trial, import the smallest representative set into a player build | Repeated manual material or rig repairs justify a shared conversion rule before more assets ship. |

Jump to [player evidence](#what-players-actually-mentioned), [the three art
routes](#three-ways-to-make-the-same-angled-board), [the browser
priorities](#where-blood-3d-can-save-work) or [Unity](#unity-prove-a-narrow-transfer).

## What the games tell us

The first three games appeared in Steam's [2.5D + Tower Defense search][tags].
The others give useful comparisons at different levels of abstraction. The
middle column describes store evidence; the final column proposes a lesson
for Arcane. Tags describe how a game is presented. They cannot identify an
authoring tool, shader or animation pipeline.

| Reference | Evidence | What to try in Arcane |
| --- | --- | --- |
| [Touhou Monster TD][touhou] | The developer explicitly describes lighting 2D objects on 3D terrain in a paper-cut style. | Best direct hybrid reference. Ground each foot and test what happens as a unit passes behind a tower. |
| [TDS – Tower Defense Strategy][tds] | Tagged pixel graphics, 2.5D and 3D. A controllable unit also builds and fights on varied maps. | Make route changes and valid clicks explicit before adding height or scenery. |
| [ShapeHero Factory][shape] | Players combine different shapes to produce soldiers and tanks that fight automatically. | Use the crown shape to encode the school even when a spell washes out its colour. |
| [Kingdom Rush 5: Alliance][kr] | 2D and hand-drawn tags; its store description lists 17 towers and two active heroes per stage. | Preserve a recognisable base across upgrades. Give the final branches distinct silhouettes at board scale. |
| [Emberward][ember] | Tagged 3D. The same wall pieces lengthen the route and provide space for towers of different footprints. | Preview the consequence of a placement. With fixed pads, show coverage of the road rather than a maze editor. |
| [Isle of Arrows][isle] | A board built from separate path, tower, expansion and support tiles. | Separate paths, vacant sites and decoration by value and shape. Keep idle scenery quiet. |
| [Thronefall][throne] | Minimalist day building, night defence and direct combat. An adjacent hybrid with a different control scheme. | Shift visual emphasis from choices to threats when the wave starts. Keep both phases legible. |
| [Bloons TD 6][bloons] | Markets itself as 3D; each monkey tower has three upgrade paths. An older, dense reference. | Test late-wave branch recognition, including when multiple upgrades fire at once. |

### What players actually mentioned

On 27 December 2026 we sampled **542 Steam reviews**. Collapsing whitespace,
case-folding, removing empty strings and deduplicating text across games left
**503 distinct texts**. A narrow search for explicit terms about dimensionality,
sprites and production methods matched **five**. Reading those five found no
direct comparison of hand-drawn, pre-rendered and live 3D art. It would be a
mistake to turn that count into the percentage of people who care about art.

| Game | Records | Distinct nonempty texts within game | Medium matches |
| --- | ---: | ---: | ---: |
| Touhou Monster TD | 26 | 26 | 2 |
| TDS | 41 | 40 | 1 |
| ShapeHero Factory | 41 | 41 | 0 |
| Kingdom Rush 5 | 100 | 95 | 0 |
| Emberward | 100 | 99 | 0 |
| Isle of Arrows | 34 | 34 | 0 |
| Thronefall | 100 | 97 | 2 |
| Bloons TD 6 | 100 | 91 | 0 |

Examples from the retrieved texts, identified by Steam `recommendationid`:

- **Depth can help or hurt.** TDS `216456736` liked the importance of 3D
  placement but struggled with the interface. `220456456` found the route
  line too faint to anticipate a lane change. `216130022` could not predict
  which clicks would work. An Emberward player (`241926644`) specifically
  praised how easy the graphics were to understand.
- **The same art divides players.** Thronefall `240837759` liked the sketchy
  low-poly style; `240824969` found the simplified figures irritating.
  `240500158` liked the graphics but disliked the limited placement choices.
- **An attractive board still needs interesting decisions.** Kingdom Rush
  `243419493` praised the graphics while criticising difficulty and wave
  composition. In Touhou `220427117`, a player valued the gameplay consequences
  of elevation and obstruction; `243366579` disliked particular sprites.

<details>
<summary>Sampling and reproduction details</summary>

Use Valve's [GetAppReviews][reviews] endpoint. For each store app ID above
request one page with the following `input_json` (replace `appid`):

```json
{"appid":1671350,"filter":1,"languages":["english"],"purchase_type":0,"review_type":0,"num_per_page":100,"date_range_start":1767225600,"date_range_end":1798243199}
```

These are English reviews of Steam purchases, both recommendations and rejections,
created from 1 January through 25 December 2026 UTC, with Valve's default
off-topic filter. The cap makes the time spans unequal: the Bloons sample
covers three days, while some smaller games span almost a year. The search
used Python regular expressions on the normalised texts, counting each text
once per row. The second and third rows are broader context checks.

| Whole-word expression | Distinct texts |
| --- | ---: |
| `\b(?:2(?:\.5)?d\|3d\|sprites?\|blender\|pre[- ]?rendered\|hand[- ]?(?:drawn\|painted)\|isometric\|polygon(?:s\|al)?\|low[- ]?poly)\b` | 5 |
| `\b(?:art\|artwork\|artstyle\|aesthetics?\|visuals?\|graphics?\|animations?\|sprites?\|illustrations?)\b` | 27 |
| `\b(?:balance\|balanced\|unbalanced\|balancing\|difficulty\|difficult\|hard\|easy)\b` | 86 |

The within-game counts include short texts repeated across titles. The pooled
counts collapse those too. Searches overlap, miss synonyms and can match other
meanings; the counts measure words, not sentiment. This was an exploratory,
purposive selection of games and self-selected reviewers. It misses people
who passed over a game at the store and players who only use the browser.
Reviews can change or disappear. No player profiles or review corpus are
included here.

</details>

## Three ways to make the same angled board

Treat the appearance, the source artwork and the runtime representation as
three separate decisions. A painted texture can sit on a live model. Blender
can supply either a rig or a stack of flat frames.

| Route | Where it earns its cost | Most likely failure | Smallest useful trial |
| --- | --- | --- | --- |
| Drawn frames or rigged cutouts | Expressive poses, deliberately exaggerated silhouettes, a small set of angles | Redrawing turns and skins; seams in articulated parts; sliding feet | Draw a scarab with a distinctive walk and hit pose. Test the turn and a slowed stride. |
| Blender → rendered sheets | Reuse a rig for consistent poses and costly offline lighting at one angle | View changes reveal flatness; baked shadows disagree with the ground; atlas growth | Render the same scarab at the gameplay elevation. Separate its shadow, use a shared foot pivot and pad atlas edges. |
| Blender → live GLB | Continuous aim, recoil, ranking, occlusion, changing lights and reuse in Unity | Small details shimmer; expensive shading or animation can overwhelm the browser | Keep the current rig. Simplify the material into a few value groups and check the outline at Low. |

[Factorio's production account][factorio] documents Blender layers and sprite
sheet assembly. It demonstrates a viable workflow in an adjacent genre.
Offline rendering can help there; a cloud GPU contributes little to the
per-frame work of the live browser route.

**Cost check:** 8 directions × 16 frames × 128² pixels × 4 bytes = **8 MiB**
for one tightly packed RGBA8 clip before mipmaps, padding or extra passes.
Four such clips for ten enemy designs would require 320 MiB if simultaneously
resident. Repeated enemies can share the same sheet. Cropping, fewer directions,
compression and residency policies change the result. A compressed PNG download
does not predict its GPU allocation. Compare measured resident bytes on both
paths before calling either cheaper.

## The first visual experiment

In the existing [wave eight frame][crowd], the bars, blue impacts and the
nearest tower overlap at the first bend. The [meteor frame][meteor] shows
how much of that bend one impact can occupy. These are observations from
stills. They cannot tell us how long a player loses a target.

1. **Fix the composition before comparing media.** Keep the centre of the
   road quieter than the units. Ground the Frost base with contact shade.
   Give the tower a broad split crown and its aiming part a clear direction.
   Keep rank readable on the base. Check it beside the other three schools.
   For a sprite, match the scene's light direction, edge softness, exposure,
   depth order and foot contact. Check alpha fringes on light and dark tiles.
   Skip a uniform bright outline: it can make the cutout look worse.
2. **Preserve the important cue.** Arcane already changes rim, hidden tint,
   shield and bars for [chill, hits and focus][view]. Try shorter decorative
   flashes and a shape cue for the selected target before increasing rim
   strength. Keep a dangerous attack's warning visible at every quality
   level. Give cosmetic shake and sway a reduced-motion setting. Test with
   colour removed, following the [accessibility guidelines][access].
3. **Compare three matched clips.** Keep the Frost tower live. Vary only one
   enemy: live, rendered from its rig, then drawn to the same brief. Match
   framing, footprint, palette, route, animation phase, target state, HUD,
   playback speed and output resolution. Include a turn behind the tower,
   a hit while chilled and a crowd. Use the same presentation time for the
   preference test. Separately play each candidate live to measure cost and
   input. Start at 1280 × 720, then check the smallest Auto target and the
   other courts. Test orthographic and perspective separately; switching
   Arcane's [camera][camera] also changes the view direction.
4. **Ask for actions before preference.** With 12 new desktop TD players as
   a formative pilot, assign two to each of the six presentation orders.
   Hide technique names. Rotate equivalent scenarios to reduce learning.
   Ask where enemies will go, which pad covers the bend and which enemy is
   slowed. Record first-click accuracy, time to correct selection and missed
   warnings. Then ask which version they would keep, allow a tie and ask why.
   Log art hours and the time to revise one pose for each pipeline.
5. **Choose with a stop rule.** Reject a version that repeatedly hides an
   attack or causes a wrong click at the same crossing. If one challenger
   improves recognition or preference without worsening the other measures,
   repeat on a second map and include its update cost. If results split, keep
   the existing assets and report uncertainty. A small pilot can find failures;
   a market claim needs a larger, preplanned comparison.

## Where Blood 3D can save work

The useful extra step is a check **in the running game**. A turntable can
approve the model while missing a blocked enemy, an unclear purchase or a
stall. Run the same two art revisions through the ordinary browser workflow
and through the assisted checks below. Alternate order. Count minutes from
edit to decision, manual steps, missed seeded faults and false alarms.
Keep a check if it catches a consequential miss or saves repeated review time.
Record setup separately from repeat cost.

| Priority | Reuse now | Smallest addition worth testing | Keep in the game |
| --- | --- | --- | --- |
| 1. Visual regressions | Scripted frames, HTML fingerprint, image comparison | Bind frame hashes to the run and reject stale images, reusing the work in [#26][p26] if it lands. | Visibility regions, missed warnings, purchase assertions |
| 2. Frame pacing | Per-pass GPU queries and live intervals | Add a low-overhead interval recording mode with GPU queries off, grouped by actual render size. Compare with the uninstrumented loop. | Worst waves and minimum legible resolution |
| 3. Startup | Manifest, directory build and offline bundle | Timestamp fetch, inflate, mount, first frame and input readiness before implementing load groups. | Which chapter starts and which assets can wait |
| 4. Effect overload | Instanced particles and existing occlusion tint | Expose dropped particle counts per frame if stress captures show missing cues. | Which effects can be reduced and which warnings must survive |

Keep new reusable operations on the shared Blood CLI/MCP core. A game-specific
report can consume those observations without adding a tower-defense command.

### 1. Enforce visibility and input in a short replay

Use the existing [campaign script and verification guide][verify] at ticks
16174, 43658 and 68212 for Sun Court, Tidewatch and Cinder Gate. Capture a
short sequence around each, with a fresh build, fixed quality, camera,
viewport, driver and input. Keep the HTML fingerprint and engine revision.
Compare the same renderer against itself, with a crop chosen from the actual
moving enemy. Hide the enemy draw for one frame in a disposable trial while
preserving its state. A useful test must fail there and pass on the restored
run. Confirm the warning and selected target remain legible by eye.

The [capture tool][capture] can compare state, pose hash and 16:9 camera to
native. Its scripted inputs bypass normal DOM handling. Keep the [real browser
scenario][input] for pointer, keyboard, displayed gold and persistence.
`--states` skips images. A directory-only web build can leave a stale offline
HTML. Never use that old file as the candidate.

**Ownership:** Blood 3D can provide fresh capture evidence and reusable
comparison tools. The game owns the route, scenario, expected target and
economy. [PR #23][p23] and [PR #26][p26] are separate proposals at the time
of writing. Reuse their checks where applicable and reselect crops on the
actual campaign revision. Keep the engine usable without that campaign.

### 2. Find the slow part of the frame before removing detail

[PR #25][p25] reported the following for Chrome 159, Intel UHD 630, Xvnc,
GPU vsync disabled, a 1920 × 1080 viewport and Sun Court tick 16174.
GPU queries used the same pose; the interval column came from a separate
moving sequence. These are prior measurements.

| Quality | Actual scene | Draws | GPU p95 | Moving interval p95 |
| --- | ---: | ---: | ---: | ---: |
| Low | 1152 × 648 | 433 | 14.16 ms | 21.5 ms |
| Medium | 1440 × 810 | 436 | 21.97 ms | 32.3 ms |
| High | 1920 × 1080 | 1,189 | 49.22 ms | 59.7 ms |

In a separate focused run without timer queries the three courts averaged
46.3, 14.3 and 12.4 FPS respectively over 270 frames each. High's largest
pass was opaque lighting. Neither the preset comparison nor the virtual
display isolates the cause of the later stalls. Low's GPU time alone would
give a misleading impression of 60 FPS.

- **First measurement:** on a physical display, run three warm repeats of
  each crowded scene on integrated and midrange desktop GPUs. Record browser,
  driver, refresh rate, DPR, preset, actual scene size, CPU submission,
  valid GPU queries, animation interval p50/p95/p99 and long stalls. Compare
  the normal loop with the [live profiler][profile]. Keep readbacks out of
  live timings. Use fixed tiers first, then examine Auto by resolution segment.
- **If GPU-bound:** isolate opaque lighting, shadowed lights, haze and
  overlapping effects one at a time. Keep the cheapest visible improvement
  that survives the readability test. **If GPU time falls but intervals stay
  high:** inspect long tasks, uploads, allocation, compositing and display
  pacing before changing art. Profile skinning separately before trying cards.
- **Proposed gates:** p95 live interval ≤33.3 ms on the integrated Low tier
  and ≤16.7 ms on an agreed midrange Medium machine, on all three courts.
  Declare the minimum acceptable internal resolution up front. Report Auto
  drops separately. Sustained 60 FPS on integrated hardware is a stretch
  target. These targets still need real hardware validation.

### 3. Reduce startup cost without losing offline play

At the pinned revision the tracked Arcane assets include **39 GLBs, 29.37 MiB**
and **49 WAVs, 8.22 MiB** on disk. `harbor.glb` and `forge.glb` alone total
12.05 MiB. The [host][host] unpacks embedded files or fetches the directory
manifest's assets eagerly. The standalone HTML measured **28.91 MB** in
[PR #25][p25]. These quantities describe different stages.

Measure cold and warm time to first working placement, bytes transferred,
peak Wasm and texture memory, first sound and chapter transition stalls.
Try the existing Opus export on compatible browsers and verify decode and
playback. If initial map loading dominates, separate shared and chapter assets
in the hosted package. Preload at a quiet transition and handle retries.
Preserve one complete offline bundle; deferring its decoding can reduce
startup work but cannot shrink the initial file transfer.

### 4. Spend effects where they communicate a decision

[WebGL particles][fx] already batch up to 1,500 motes. They can show through
transparent geometry, and native omits particles and distortion. Keep
targeting and attack warnings independent of cosmetic particles. Count
dropped emissions and peak overlaps before adding priority or distance
controls. Reduce ambient sparks before suppressing combat information.
Try a single depth-tested textured quad for a sprite experiment before
building a general billboard, atlas or animation system.

## Unity: prove a narrow transfer

After the browser slice, run a small import trial before multiplying content.
Use a pinned Unity editor, render pipeline and importer version. URP is a
reasonable first candidate for this stylised desktop test. It remains a
proposal. Keep the Blender sources and original GLBs.

1. **Import progressively.** Start with `rime.glb` for scale and orientation,
   `frost.glb` for `Turret` and animated material behaviour, then `brood.glb`
   for skinning and `Cradle 0` through `Cradle 2` attachment points. Check
   one [road bend, pad and muzzle][art] against the game coordinates. Verify
   facing, metre scale, pivot, clip phase, chilled stride and spawn positions
   in an actual player build. A mirrored bend or detached hatchling fails.
2. **Inventory the visual dependencies.** Reading the 39 GLB JSON chunks
   found 10 files with skins, 27 with `blood_*` material extras and 36
   declaring `KHR_materials_emissive_strength` in `extensionsUsed`. These sets
   overlap. Frost uses `blood_prism`, `blood_scroll` and `blood_glow_depth`.
   Map each to a material, a bake or a deliberate omission. Check UV1 baked
   light, linear colour, emission and tone mapping against matched frames.
   Automate a repeated fix or stop before taking on per-asset repairs.
3. **Verify playback and packaging.** [Unity glTFast 6.12.1][gltf] documents
   GLB, skins and legacy animation import. Mecanim-compatible clips still
   need assignment; its table leaves emissive strength unmarked. Check the
   [shader variants][variants] in a packaged build if importing at runtime.
   Blood's [audit and export options][export] do not certify Unity. A scene
   export defaults to a static pose; request `--rig` for animated data.
4. **Carry behaviour as fixtures.** Define a game-owned sequence of tick,
   action, pad/target ID and expected events. Keep [1/60 s simulation steps][tick]
   and two steps in fast play. Record random inputs or initial states
   explicitly: the [checkpoint][save] stores `draft` and restarts the wave,
   without serialising every transient. Separate [purchase outcomes][buy]
   from sounds, sparks and persistence as the first boundary. Test 59 gold
   rejected, 60 spent once, occupied pad rejected and a basic sale returning
   42. Include an in-flight shot when a pad is sold and reused.
5. **Replay one wave.** Compare event order, target IDs, gold, lives, kills,
   checkpoint reload and the first divergent tick before porting another
   chapter. Compare positions with a stated tolerance. Use screenshots for
   visual parity separately. GLB does not transfer game rules, browser HUD,
   save storage or effect timing. Choose how to host or reimplement the rules
   only after this trial exposes the actual boundary cost.

## Independent review of the priorities

Fifteen research tracks fed one synthesis and three independent assessments.
The review retained live models as the starting point and rejected a full
atlas conversion on the available evidence.

- **Claude Opus 5.6** prioritised the crowded-board usability test and
  different frame budgets for different machines. It would isolate only the
  game logic that the transfer actually needs.
- **GPT 6.3 Astra** prioritised reproducible measurements on every court
  before tuning, and a separate check on production cost for any sprite win.
- **Gemini Neon** argued for earlier separation of simulation and effects,
  and 60 FPS even on the integrated tier. It proposed a hybrid enemy trial
  if live rendering or rig migration proves too costly.

The compromise is to **record behaviour now**, change one boundary during
the transfer trial and treat the more demanding frame target as a stretch.
The measured intervals justify checking pacing first. A render-only speedup
cannot demonstrate that the game feels responsive. No new player trial,
hardware benchmark or Unity import was run for this note.

[base]: https://github.com/machillef/blood-3d/tree/15cb10f43688deebfdde7ae835a36540037978fe
[tags]: https://store.steampowered.com/search/?term=tower+defense&tags=4975%2C1645
[touhou]: https://store.steampowered.com/app/1671350/
[tds]: https://store.steampowered.com/app/2392280/
[shape]: https://store.steampowered.com/app/2389040/
[kr]: https://store.steampowered.com/app/2849080/
[ember]: https://store.steampowered.com/app/2459550/
[isle]: https://store.steampowered.com/app/1946970/
[throne]: https://store.steampowered.com/app/2239150/
[bloons]: https://store.steampowered.com/app/960090/
[reviews]: https://partner.steamgames.com/doc/webapi/IUserReviewsService
[factorio]: https://www.factorio.com/blog/post/fff-146
[access]: https://gameaccessibilityguidelines.com/full-list/
[gltf]: https://docs.unity3d.com/Packages/com.unity.cloud.gltfast@6.12/manual/features.html
[variants]: https://docs.unity3d.com/Packages/com.unity.cloud.gltfast@6.12/manual/ProjectSetup.html
[crowd]: https://github.com/machillef/blood-3d/blob/15cb10f43688deebfdde7ae835a36540037978fe/docs/renders/web-arcane.png
[meteor]: https://github.com/machillef/blood-3d/blob/15cb10f43688deebfdde7ae835a36540037978fe/docs/renders/web-effects.png
[camera]: https://github.com/machillef/blood-3d/blob/15cb10f43688deebfdde7ae835a36540037978fe/games/arcane/rules/view.blood#L72-L105
[view]: https://github.com/machillef/blood-3d/blob/15cb10f43688deebfdde7ae835a36540037978fe/games/arcane/rules/view.blood#L318-L365
[verify]: https://github.com/machillef/blood-3d/blob/15cb10f43688deebfdde7ae835a36540037978fe/games/arcane/verification.md
[capture]: https://github.com/machillef/blood-3d/blob/15cb10f43688deebfdde7ae835a36540037978fe/tools/web-frame.mjs#L90-L211
[input]: https://github.com/machillef/blood-3d/blob/15cb10f43688deebfdde7ae835a36540037978fe/tests/verify_web.mjs
[profile]: https://github.com/machillef/blood-3d/blob/15cb10f43688deebfdde7ae835a36540037978fe/tools/web-frame.mjs#L262-L412
[host]: https://github.com/machillef/blood-3d/blob/15cb10f43688deebfdde7ae835a36540037978fe/web/host/host.js#L690-L745
[fx]: https://github.com/machillef/blood-3d/blob/15cb10f43688deebfdde7ae835a36540037978fe/docs/rendering.md#L666-L679
[art]: https://github.com/machillef/blood-3d/blob/15cb10f43688deebfdde7ae835a36540037978fe/games/arcane/art/README.md#L23-L95
[export]: https://github.com/machillef/blood-3d/blob/15cb10f43688deebfdde7ae835a36540037978fe/README.md#L72-L90
[tick]: https://github.com/machillef/blood-3d/blob/15cb10f43688deebfdde7ae835a36540037978fe/games/arcane/rules/courtyard.blood#L187-L211
[save]: https://github.com/machillef/blood-3d/blob/15cb10f43688deebfdde7ae835a36540037978fe/games/arcane/rules/campaign.blood#L19-L95
[buy]: https://github.com/machillef/blood-3d/blob/15cb10f43688deebfdde7ae835a36540037978fe/games/arcane/rules/courtyard.blood#L454-L495
[p23]: https://github.com/machillef/blood-3d/pull/23
[p25]: https://github.com/machillef/blood-3d/pull/25
[p26]: https://github.com/machillef/blood-3d/pull/26
