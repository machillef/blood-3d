# Audio during graphics recovery

An unlocked page should request playback only while visible and able to
render. At `65a18d6` the [visibility handler](../../web/host/host.js)
requests resume even while WebGL is lost. The optional Tear replay below
**fails on that revision**. It is a reproducer outside CI.

## Check the policy

From this directory, with everystate 0.4.2:

```sh
everystate -json Audio.tla
everystate -json -config Unguarded.cfg Audio.tla
```

The guarded model visits four distinct states. The second command is a
negative control: expect exit 12, invariant `Playback`, after hide → loss →
show. Visibility and graphics can toggle in either order. Each callback and
its audio request finish before the next event. This is a safety check
without fairness assumptions. It excludes initial unlock, further gestures,
mute, rejected or overlapping requests and device timing.

## Replay on the packed Wasm page

From the repository root with Node 22+, npm and Bun on PATH (tested with
Bun 1.3.14). Keep the pilot's Playwright version separate from the one in
the renderer suite. Use a new scratch directory on each build:

```bash
(
set -euo pipefail
unset B3D_DIR_ONLY
tools/build-web.sh starter_web games/starter/scene.json starter
pilot=$(mktemp -d)
mkdir -p "$pilot/tests/lifecycle" "$pilot/dist"
cp tests/lifecycle/audio.system.ts "$pilot/tests/lifecycle/"
cp dist/starter.html "$pilot/dist/"
cd "$pilot"
npm install --ignore-scripts --no-save --no-package-lock @anomaly/tear@0.4.0 @anomaly/tear-browser@0.4.0
node_modules/.bin/playwright-core install --only-shell chromium
node_modules/.bin/tear test tests/lifecycle/audio.system.ts --test webgl-audio \
  --replay tpbt1_VFBCVAEBMNMvF0Lztt0DAAACAAAAAAABAgAAAAAAAAIAAAAAdc9pRw
)
```

For generated orders replace the final replay command inside the subshell
with `node_modules/.bin/tear test tests/lifecycle/audio.system.ts --seed 7 --runs 5`.
Look for `assert:audio-state` at `show` with `lost: true`. A missing browser,
extension or failing startup is a separate failure. Keep the replay as a
regression when the handler changes.

The pilot uses Chromium, keyboard input, real `WEBGL_lose_context` events
and synthetic `document.hidden` transitions. Tear blocks live Web Audio
clocks. The offline graph records the last suspend/resume request; it
cannot establish audible output or OS tab behavior.
