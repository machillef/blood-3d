# Verify an engine change

Use Linux with [the build prerequisites](../README.md#build). Run from the
engine checkout. Keep the compiler at the version in `workspace.blood`.
Use a new output directory for each baseline.

## Focused feedback

```sh
tools/verify --fast core/src/pace.blood
tools/verify --model
tools/verify --lint
```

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
tools/build.sh lint --json core/ app/ web/ pack/ games/ > ../base-lint.json
# In the candidate checkout, supply the path to that report.
tools/verify --lint ../base-lint.json
```

Comparison counts occurrences by rule, file, definition, snippet and
message. Moving a line alone does not mark it new. Use the same toolchain
and directories for both reports. The separate advisory lint job compares a PR's
test merge with its first parent. On main and across toolchain changes
it reports only the current findings. Warnings do not block a merge.

For audio and WebGL event ordering, see the optional
[TLA+ model and Tear reproducer](../tests/lifecycle/README.md).

## No graphics device

On a clean commit `tools/verify --pre-pr` runs the following headless
checks. Add `--browser` to include the standalone consumer's Playwright
checks in the same build. Run lint and the renderer suite separately.

```sh
tools/build.sh check
BLOOD_NO_VERDICT_CACHE=1 tools/build.sh test
tools/verify --model
python3 tests/test_new_game.py
python3 tests/verify_consumer.py
```

These are the engine CI checks. Check the number of executed tests.
A narrow Blood selection can miss callers. The first two commands
need no native SDK. The consumer test needs native build tools, X11
headers, `wasm-ld`, Git, Python 3 and access to the pinned downloads.

The consumer test seeds a submodule from **committed HEAD** in a new
directory outside the checkout. Commit changes you want to exercise there.
It checks the gitlink and lock, compiles the scene tools and both game
hosts, and verifies CLI and MCP agreement on validation and a rejected
edit. It creates a GLB, adds it to the game, plays a native win and
decodes the offline bundle to compare the compiled Wasm, scene and asset
with their directory counterparts. Browser execution is a
separate check. No downstream repository participates in CI.

## Native and browser

Build before running the external tests. Use a desktop Vulkan driver or
`B3D_SOFTWARE=1` with an installed CPU driver. Window tests require Xvfb.
Read skip reasons for tools such as Blender separately.

```sh
tools/build.sh
python3 -m unittest discover -s tests -v
```

For browser checks install Playwright locally and provide its Chromium
or set `B3D_CHROME` to a Chrome executable. Use a Python environment
with NumPy and Pillow for image comparison. Desktop Chrome can use
`B3D_HEADED=1` with a display. Headless defaults to SwiftShader.
Record the renderer from the report when comparing runs.

```sh
npm install --no-save --no-package-lock playwright@1.66.1
npx playwright install chromium
unset B3D_DIR_ONLY
for game in starter lamplighter sunstone tempest; do
  tools/build-web.sh "${game}_web" "games/$game/scene.json" "$game" || exit 1
  node tests/verify_web.mjs "dist/$game.html" build/web-verify "$game" || exit 1
done
python3 tests/verify_renderer.py -v
python3 tests/verify_consumer.py --browser
```

- The built-program suite compares CLI and MCP edits, failures, scenes and
  renders. It also exercises validation, asset interchange, Vulkan, replay
  and window behavior.
- The offline scenarios check real input. Starter checks shader warmup
  and the host mixer with synthetic PCM. Tempest compares a strike with
  native when `build/tempest` is available. The renderer suite uses small
  generated scenes and the starter Wasm to sample the displayed pixels.
- `--browser` first compares the generated game with native at five
  offsets. It also checks that a state-only run cannot reuse old PNGs.
  Then it uses [a small fixture](../tests/probe.blood) with the same
  public entry points. A button changes focus. A pointer projected onto
  the deck creates a shock wave and a checkpoint. The test uses the
  real scene, a generated textured GLB, lights, a silhouette and water.
  Check the log for browsers without context loss support.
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

The `starter` browser scenario runs [a movement check](../tests/starter_motion.mjs)
on a separate page. Use a new output directory. Read `movement.json`, including
`complete`, and inspect `walk-00.png` through `walk-16.png` and their crops.
The test holds D for 12 steps and releases for four. A walker moving 3.4 m/s
at 60 Hz travels 0.680 m. The opening camera projects that to about 65 pixels
at 1280×720, High, DPR 1. The X position of the left crate should stay fixed.
The phase, reported XZ, orange capsule in the composited PNG and its signed
steps must agree. The displayed position is independent of the pose hash,
which includes the tick. A separate W+D run checks diagonal speed in world
coordinates. In the live loop, compare `live-start.png`, `live-release.png`
and `live-stop.png` with the observed displacement. The key-up listener
records the walker immediately and holds the next animation callback for
the release screenshot. The last live render must already show the correct
position. After resuming, the walker and capsule must stay put while the
game advances at least four more ticks. Each browser wait has a 30 s limit.

On Chromium with SwiftShader the opening capsule occupied 3,160–3,254 pixels
and moved 5–6 pixels per step. The area and position tolerances apply to this
shot only. Review the crops again if the palette, silhouette or camera changes.
The live input check establishes response, not a device frame-rate target.

To exercise the check, in a disposable checkout subtract 0.17 m from the
hero node's X **after** copying the walker position on ticks 6–8. Rebuild the
offline file. Expect `screen position at 6` while `game.at` and the last
image remain correct. Covering the corridor with an opaque DOM panel on
tick 7 must fail visibility even with correct WebGL pixels. Dropping D key-up
must fail at 13. Restore and rebuild. The built-in control substitutes the
body measurements from step 3 at step 6. It tests the grader alone.
