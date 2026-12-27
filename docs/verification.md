# Verify an engine change

Use Linux with [the build prerequisites](../README.md#build). Run from the
engine checkout. Keep the compiler at the version in `workspace.blood`.
Use a new output directory for each baseline.

## No graphics device

```sh
tools/build.sh check
BLOOD_NO_VERDICT_CACHE=1 tools/build.sh test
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
