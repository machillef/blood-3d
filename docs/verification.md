# Verify an engine change

Use Linux with [the build prerequisites](../README.md#build-from-source). Run from the
engine checkout. Keep the compiler at the version in `workspace.blood`.
Use a new output directory for each baseline. `verify_tests.blood` checks
workspace membership, game targets and Blood pins. The core tool table test
checks the shared CLI/MCP command names. See [scope rules](../AGENTS.md).

Use `tools/build.sh check` (external game: `./build.sh check`). It selects
the local packages and checks their dependency closure. Bare `blood check`
on 0.0.28 also checks unused third-party definitions and rejects
`gltf.Gltf.dedup` in Needle v0.1.0 (`to_owned` on `u64`). Validation does
not call that editing API. No cached package source is patched.

## GitHub Actions

PRs do not start workflows. For a full check of a pushed branch, choose
**Actions → CI → Run workflow** or run `gh workflow run ci.yml --ref BRANCH`.
Check the run's commit before using its results. A merge with an already
tagged version only checks the version, so it gives no test result for `main`.

CI runs the engine tests, both fresh external consumers, both Starter smoke
groups, nine Chrome scenarios and two native groups in parallel. These same
checks are required to [publish a release](#publish-a-release). They use
SwiftShader, software Vulkan and Xvfb. Blender round trips require a separate
installation. Only the hardware capture below needs a gaming desktop.

## Focused feedback

```sh
tools/verify --changed --plan
tools/verify --changed
tools/verify --fast core/src/pace_tests.blood
tools/verify --model
tools/verify --lint
```

`--changed [BASE]` compares the working tree with the merge base of HEAD
and `origin/main` (or the given base). Fetch first. It includes tracked
edits and non-ignored untracked files, counts both ends of a rename, and
unions the checks below. `--plan` prints the selection without building.
Use `--changed HEAD` for just the current edits. A missing base is an
error; documentation-only changes print `none`.

| Changed inputs | Local checks |
| --- | --- |
| `app/` | App Blood tests and CLI/MCP replay |
| `games/` | Example Blood tests; Starter also selects template and smoke |
| `web/`, `pack/`, web builds, frame comparison or WebGL tests | Starter smoke and web build checks |
| `tests/quality/` | Auto model |
| Project generator or its tests | Template tests |
| Core, workspace or other inputs | All Blood tests, model, selection, template, replay and smoke |

These local commands help reproduce failures. The hosted consumer job
exercises a committed checkout as a dependency on each full run.

`tools/verify --replay` builds only the CLI and checks a sequence report
and a swapped image through its command line and MCP server. The rules for
stale reports, occlusion and freezes run in memory with the other Blood
tests. CI reuses the CLI built by the standalone consumer for this check.

`tools/verify --program` builds the CLI and Lamplighter and runs the Blood
tests with the tag `program`. They start the program as a person or an agent
does, then [measure its pictures](../core/src/pictures_tests.blood) and
[compare both doors](../core/src/doors_tests.blood). They need a Vulkan
driver. Every other run leaves them out with `--skip-tag program`. After a
build, one can run alone: `tools/build.sh test core/ -k "the lens keeps"`.
Set `B3D` to test another binary.

`tools/verify --smoke` checks [WebGL attachment and texture choices](../web/src/gpu_tests.blood)
on the Blood VM (the browser package links for Wasm), tests [web build and rollback](../core/src/build_web_tests.blood),
builds a fresh offline Starter and plays it with [touch input](../core/src/host_tests.blood)
in Chrome's 390×844 and 844×390 mobile emulation. The test drags across all four
gems and taps Play again. This covers browser input and layout. Phone performance
and compatibility need separate device tests. Smoke checks audio on page hide
and WebGL context loss, mixes synthetic samples and procedural effects on an
offline audio clock, and runs six
[renderer tests](../core/src/webgl_tests.blood): one missing draw at tick 11
with unchanged pose, matching the omitted actor across captures, and
refusing a stale frame on failed relighting, checking one application
of GLB vertex colour, checking a blocked solar
reflection in a black world and sampling a generated display cube through
view and grade changes. The cube encodes grid coordinates so a flipped
axis or second sRGB conversion fails without shipping a reference image.
For an actual Blender comparison see [AgX](rendering.md#compare-with-blender-agx-in-webgl).
See [browser setup](#native-and-browser).
`tools/verify --webgl` runs all of them.
CI runs `tools/verify --smoke webgl` (VM and renderer) in parallel with
`tools/verify --smoke host` (touch, audio and web build checks). Both
verify a fresh Starter page and use SwiftShader. Without a part, `--smoke`
runs both groups on a single build.
On failure the `starter-smoke-webgl` or `starter-smoke-host` artifact keeps the available PNGs and
`report.json` files for one day. To retain captures locally, set
`B3D_SMOKE_DIR` to a fresh directory; each test gets its own subdirectory.

Pass the relevant test files or directories to `--fast`. It runs Blood with
fresh verdicts and reports selected and executed counts. An empty, skipped
or incomplete run fails. It does not choose tests from the Git diff.

The [Auto model](../tests/quality/model/pace_tests.blood) uses Blood's
test-only `verify` package. `--model` copies the current core into a
temporary workspace with [its own lock](../tests/quality/package.lock).
This keeps `verify` available as a game name, including on upgrades.
When updating Blood or core dependencies, update the workspace and lock
under `tests/quality` too, with the same `core` copy in place.
The model replays each prefix through `FrameBudget.observe`
from High. Each block has one probe (16, 33.5, 45 or 1000 ms), three
ignored intervals (0, −1, 1001 ms) and eight 17 ms frames. An independent
integer sum after clipping, sorting and removing one maximum checks the
quality level and `overrun()` at each block boundary. Exploration must
finish all 1,365 prefixes including the root (1,364 edges). This covers
the first 45 accepted frames, excluding early timeouts, later promotion
trials, display caps and actual GPU timings.

Negative control in a disposable copy: change `average >` to `average >=`
in `let too_slow` in [pace.blood](../core/src/pace.blood) and run the
model with `tools/verify --model`. Five 33.5 ms probes (`[67, 67, 67, 67, 67]` in half
milliseconds) give exactly 18.5 ms after trimming. Dropping to Medium
there must fail.

`--lint` lists warnings with locations and counts advice separately.
Warnings are advisory. A failed command, errors or missing evidence exit
nonzero. To compare with a base, save its report outside both checkouts:

```sh
# On the base revision; Blood exits 1 when it reports warnings.
tools/build.sh lint --json core/ app/ cli/ web/ pack/ games/ > ../base-lint.json
# In the candidate checkout, supply the path to that report.
tools/verify --lint ../base-lint.json
```

Comparison counts occurrences by rule, file, definition, snippet and
message. Moving a line alone does not mark it new. Use the same toolchain
and directories for both reports. Lint is available locally on demand.

For audio and WebGL event ordering, see the optional
[TLA+ model](../tests/lifecycle/README.md).

## No graphics device

On a clean commit `tools/verify --pre-pr` runs the following headless
checks. Add `--browser` to include Starter smoke and the standalone
consumer's browser checks. Run lint and the full renderer suite separately.

```sh
tools/build.sh check
tools/build.sh test core/src/verify_tests.blood
BLOOD_NO_VERDICT_CACHE=1 tools/build.sh test --skip-tag program
tools/verify --model
tools/build.sh test core/src/new_game_tests.blood
BLOOD_NO_VERDICT_CACHE=1 tools/build.sh test core/src/consumer_tests.blood --timeout 900
```

These are the headless CI checks. Check the number of executed tests.
A narrow Blood selection can miss callers. The first two commands
need no native SDK. The consumer test needs native build tools, X11
headers, `wasm-ld`, Git and access to the pinned downloads.
It [registers the MCP server](mcp.md) for four clients in the new game,
upgrades an older entry and calls the registered command with full and
read-only access. `--browser` plays the game in Chrome through `play`.

Each consumer test seeds a submodule from **committed HEAD** in a new
directory outside the checkout. Commit changes you want to exercise there.
CI runs the `consumer_tools` and `consumer_bundle` tags in parallel.
Together they check the gitlink and lock, compile the scene tools and both game
hosts, and verify CLI and MCP agreement on validation and a rejected
edit. The bundle test creates a GLB, checks that saved copies of the scene still
reference that model through relative, absolute and linked paths, plays a native win and
decodes the offline bundle to compare the compiled Wasm, scene and asset
with their directory counterparts. Browser execution is a
separate check. No downstream repository participates in CI.

`tools/verify --fast core/src/glb_compression_tests.blood` generates
compressed geometry in memory and checks decoded attributes, posed skin,
shared streams and malformed inputs. The external bundle test checks that
each embedded GLB still matches the compressed input. `consumer_play`
captures the compressed strips and replays with their plain equivalents,
comparing the five Ultra images and checking the native replay.

## Optional Linux hardware capture

`blood-3d capture` drives installed Chrome or Chromium directly. With
`B3D_GPU=auto` it requests the desktop GPU; read `renderer` to see what
drew the page. A PCI id also checks the expected vendor and device against
Chromium's primary adapter and the page's ANGLE renderer. It does not
switch adapters.

```sh
tools/build-web.sh starter_web games/starter/scene.json starter
dev=/sys/class/drm/renderD128/device
vendor=$(cat "$dev/vendor")
device=$(cat "$dev/device")
B3D_GPU="${vendor#0x}:${device#0x}" build/blood-3d capture dist/starter.html \
  build/gpu --keys '12 d' --quality ultra --profile 30 --live --passes
```

Headless hardware mode requests EGL. For a desktop run use `B3D_HEADED=1`.
Inspect `gpu`, `renderer`, `htmlSha256`, quality and the profile in
`report.json`. Require the expected number of samples and advancing ticks.
Missing or disjoint GPU queries leave GPU time unknown. This instrumented
run cannot establish display pacing. Record competing load, display and
vsync separately. A context loss or unconfirmed Intel, AMD or NVIDIA
identity fails the request. A false or absent `gpu.sandboxed` leaves GPU
process isolation unconfirmed. Keep the browser sandbox enabled.

Control: repeat in a fresh directory with the same `B3D_GPU` and
`B3D_SOFTWARE=1`. Require `Hardware WebGL2 unconfirmed`, SwiftShader and
an incomplete report. A startup failure is inconclusive.

## Native and browser

Build before running the external tests. Use a desktop Vulkan driver or
`B3D_SOFTWARE=1` with an installed CPU driver. Window tests require Xvfb.
Read skip reasons for tools such as Blender separately. Without
`B3D_TARGET`, `tools/build.sh` builds only the CLI. `B3D_TARGET=all`
adds every example game.

```sh
for target in blood-3d lamplighter sunfin tempest; do
  B3D_TARGET="$target" tools/build.sh || exit 1
done
tools/verify --program
tools/build.sh test core/src/window_tests.blood --timeout 600
```

`play`, `capture` and the browser tests use Chrome or Chromium. Set
`B3D_CHROME` to choose the executable. The live and shared browser tests
also use Xvfb. The shared test needs xdotool for real input. Desktop Chrome can use
`B3D_HEADED=1` with a display. Headless defaults to SwiftShader.
Record the renderer from the report when comparing runs.

```sh
tools/verify --webgl
tools/verify --host
BLOOD_NO_VERDICT_CACHE=1 tools/build.sh test core/src/consumer_browser_tests.blood --tag consumer_play --timeout 900
```

Replace `consumer_play` with `consumer_explore`, `consumer_timing`, `consumer_live`, `consumer_share`,
`consumer_trace`, `consumer_trace_events`, `consumer_host` or `consumer_host_session` for the other CI jobs.
Each builds a fresh external game. `tools/verify --pre-pr --browser` runs all nine
plus the headless checks and smoke.

The trace jobs each start their own MCP session. `consumer_trace` holds the
pointer across requests, rewinds to tick 4 and then branches from tick 2.
Keep both rewinds together to catch lost history. `consumer_trace_events`
repeats the opening and the branch, then continues through the event limit
and compact controls without restarting.

For changes to sprites, also run the [Sunfin checks](sprites.md#sunfin).
They cover a standalone 2D canvas and a mixed 3D/sprite frame, including
the first draw after a WebGL context reset.

- The built-program suite compares CLI and MCP edits, failures, scenes and
  renders. It also exercises validation, asset interchange, Vulkan, replay
  and window behavior.
- [Sunfin](sprites.md) checks atlas animation, an actual catch and a
  clipped sprite over 3D on both backends. The browser check also exercises
  context restoration and reports draw calls, uploads and frame timings.
- `tools/verify --host` [plays the packed example games](../core/src/host_tests.blood)
  with real input. Starter checks shader warmup
  and the host mixer with synthetic PCM. Tempest compares a strike with
  native. The renderer suite uses small
  generated scenes and the starter Wasm to sample the displayed pixels.
- `consumer_play` compares the generated game with native at five
  offsets. It also checks that a state-only run cannot reuse old PNGs.
  Both trace jobs and the two host jobs use [a small fixture](../tests/probe.blood)
  with a generated `focus.wav` and `sounds/manifest.json` from
  [the consumer setup](../core/src/consumer_browser_tests.blood) and the same
  public entry points. A button changes focus. A pointer projected onto
  the deck creates a shock wave and a checkpoint. The test uses the
  real scene, a generated textured GLB, lights, a silhouette and water.
  `consumer_host` checks inspection, resizing and presets. `consumer_host_session`
  starts at the same tick-zero Ultra settings and checks the lens, water,
  context recovery, Auto, impacts, replay and saving. The standalone `probe`
  tag still runs both halves in one browser. The browser must support context loss.
- [The WebGL checks](../tools/web-checks.mjs) can also run in downstream
  Playwright tests at 1280×720 in `#manual`. The comments describe each
  required scene. `checkImpact` takes a point in viewport pixels and the
  number of ticks to the smoke and ripple peak. It compares repeated
  draws with specific effects suppressed. Use `B3D_LDR=1` on the browser
  test to exercise the fallback without floating-point render targets.
- For a downstream game run [its own checks against a candidate engine](games.md#try-an-engine-change)
  in its checkout. Store the two commits, game HTML digest, camera,
  browser and backend with the [captures](rendering.md#compare-two-runs).
  Matching hashes do not check pixels, sound, HUD events or live pacing.

### Starter movement

The [`walk`, `turn` and `live` tests](../core/src/host_tests.blood) follow the
walker on the screen. To review their pictures, set `B3D_SMOKE_DIR` to a fresh
directory and inspect `walk/walk-00.png` through `walk-16.png`.
The test holds Right Arrow for 12 steps and releases for four. A walker moving 3.4 m/s
at 60 Hz travels 0.680 m. The opening camera projects that to about 65 pixels
at 1280×720, High, DPR 1. The X position of the left crate should stay fixed.
The phase, reported XZ, orange capsule in the composited PNG and its signed
steps must agree. The displayed position is independent of the pose hash,
which includes the tick.

Inspect `turn-00.png` through `turn-18.png` for the
diagonal run. W+D for 12 ticks moves +0.481 m on X and −0.481 m on Z.
The test projects the capsule midpoint at each depth and checks both
screen axes: up and right, then down and left immediately on switching to
A+S for ticks 13–15. Only the heading eases. A synthetic window `blur`
with both keys still held must stop motion for ticks 16–17. A fresh W+D
press must move the capsule again at 18. This exercises the browser
handler without switching OS windows.

`tools/verify --fast games/starter/rules/play_tests.blood` also drives
the capsule into the south wall. Check normal motion stops at Z 4.12 m
while sideways motion continues and heading takes the short way across
zero. This uses scene transforms, independently of the browser captures.

In the live loop, compare `live-start.png`, `live-release.png`
and `live-stop.png` with the observed displacement. The key-up listener
records the walker immediately and holds the next animation callback for
the release screenshot. The last live render must already show the correct
position. After resuming, the walker and capsule must stay put while the
game advances at least four more ticks. Each browser wait has a 30 s limit.
Then hold A. On the first advancing callback the walker must travel left by
one step per elapsed tick. Focusing a child frame sends a trusted window blur
while A is still down. The next advancing callback must show no drift.
This exercises browser focus transfer, not a physical desktop app switch.

On Chromium 161 with SwiftShader the capsule occupied 3,160–3,254 pixels
and moved 5–6 pixels per step on the straight run. The diagonal run moved
from (640, 478) to (684, 442) at tick 12 and back to (673, 451) at 15.
Each moving step differed from projection by less than 1.2 pixels per axis
(2 allowed). Review the crops again if the palette, silhouette or camera changes.
The live input check establishes response, not a device frame-rate target.

To exercise the check, in a disposable checkout subtract 0.17 m from the
hero node's X **after** copying the walker position on ticks 6–8. Rebuild the
offline file. Expect `screen position at 6` while `game.at` and the last
image remain correct. Covering the corridor with an opaque DOM panel on
tick 7 must fail visibility even with correct WebGL pixels. Dropping D key-up
must fail at 13. Restore and rebuild. The built-in control substitutes the
body measurements from step 3 at step 6. It tests the grader alone.

For a disposable control in a copy of `starter.html`, change the `__B3D.advance`
wrapper to pass `false` for draw when the pre-step tick is 12 and
`__B3D.tell().game.at[2] < 2.5`. The turn must fail at 13 even though
the walker reverses and the next draw catches up. Separately remove the
window `blur` listener in a fresh copy. Expect `walker at 16`.

## Publish a release

In one PR, raise `VERSION` in `core/src/cli.blood` and rewrite
`.github/release-notes.md` under a `# VERSION` heading. **Merging it publishes
the release.** Every push to `main` checks the version and its tag first.
An existing tag ends the run. An untagged version needs matching notes,
including on a later push after a failed release.

For an untagged version, the Release workflow runs full CI and builds the
Linux package without a cache in parallel, at the same commit. It extracts
the archive, checks the CLI version, validates the Starter scene and tests
MCP installation without Blood on `PATH`. Only after both jobs succeed can
the publish job attest the archive, check that `main` still points at the
candidate, tag it and publish the tested files. Stable releases also run
the README install command against the public download after publication.

To check the workflow safely on a pushed branch, use an already tagged version:

```sh
# Only plan should run. Verification, build, publish and install must skip.
gh workflow run release.yml --ref BRANCH -f rehearse=false
# After that run finishes, exercise both verification and packaging.
gh workflow run release.yml --ref BRANCH -f rehearse=true
```

With an untagged version, either command must reject mismatched notes and
otherwise run both checks. Manual runs can never publish or install a release.
