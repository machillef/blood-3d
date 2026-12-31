# Build a game outside blood-3d

## From an empty directory

Use Linux, Git, Bash, Blood 0.0.29, clang, LLD (`wasm-ld`), curl,
unzip and X11 development headers. A native window also needs X11
and a Vulkan driver. Scripted play without pictures needs neither a
display nor a GPU. The first dependency fetch needs network access.

From a checkout of blood-3d, create a repository in an empty directory.
A new `git init` with no commits or staged files also works.

```sh
tools/new-game.sh --external ../moonrunner moonrunner "Moon Runner"
cd ../moonrunner
./build.sh restore
./build.sh check
./build.sh test
./build.sh
./build.sh web
./build.sh cli
```

The script uses the engine's committed HEAD, including when seeding the
submodule from a local checkout. Use an engine revision others can fetch
before sharing your game. Commit `game/`, `workspace.blood`, `package.lock`,
`build.sh`, `.gitignore`, `.gitmodules`, `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`
and the `engine` gitlink together. The last two Markdown files import the
playtesting instructions from `AGENTS.md`.
After a fresh game clone, start at `./build.sh restore`. The web build
and pure checks can run without fetching the native SDK once the
submodule is initialized.

Open `dist/moonrunner.html` directly in desktop Chrome, or run
`./build/moonrunner` in X11. Collect four gems with WASD or arrows.
In the browser, hold a finger or the left mouse button on the ground to
run toward that point. Drag to steer and lift to stop.
Press R to restart. Run from the game root. To check the game in a
terminal, use the same keys the test uses.

```sh
./build/moonrunner --keys "60 a, 125 w, 125 d, 125 s" --at 0,60,185,310,435
./build/moonrunner --keys "300, 1 r" --at 300,301
```

The first run ends at tick 435 with `gems: 4` and `phase: "won"`.
The second shows `lost` then `play`. Each sample includes a pose hash,
camera and the JSON returned by your game. Offsets are relative to the
start of the script. A sample in the middle of a key hold does not
generate another press. In scripts, `_` means Space (use `i.down(' ')`
in Blood). The four arrow tokens are `<`, `>`, `^` and `v`. Move the pointer
with `@0.25:0.75` using normalized coordinates from the top left. Append
`:left` or `:right` to click once at the start of that segment.

## Replace the rules

Make changes in the generated project. Leave the native and WebAssembly
entry points alone as long as the rules package and type keep their names.
A stage holds the current scene. One unit is a metre and +Y is up.

| Where | What to change |
| --- | --- |
| `game/scene.json` | Give each node a unique `id`. Use `position`, `rotation` in degrees, `scale`, `parent`, `material` and `shape`. Models are relative to this file. |
| `game/rules/play.blood` | The generated `Play` implements `b3d.Game`. In `start`, look up actors once with `s.node("hero")?` and store indices in the game. |
| `Play.tick` | One call per 1/60 second, after scene motion. Use `i.down('w')` for a hold, `i.hit('r')` for a press and `i.left_hit()` with `i.ground(s.scene.camera, 0.0)` to pick the ground. |
| `Play.tell` | Return observable values such as score, position and phase. Use `b3d.obj().put("score", b3d.count(g.score)).done()` for a `u64` score. |
| `game/rules/play_tests.blood` | Exercise your own inputs and outcomes through `b3d.rehearse<Play>` with `b3d.NoGpu`. Update the starter's test when you replace its rules. |
| `game/main.blood` | The default scene path and native window title. The web title comes from the scene name. |

For example, add these lines near the end of the generated tick after
the hero moves. The camera will follow the player's position.

```blood
s.scene.camera.target = g.walker.at
s.scene.camera.eye = g.walker.at.add(math.Vec3.new(0.0, 6.0, 7.0))
```

- Update `s.scene.nodes[index].position` directly for a flying actor.
  `math.Vec3.new(x, y, z)`, `.add(v)`, `.sub(v)`, `.scale(k)`,
  `.length()` and `.normalize_or_zero()` cover basic steering.
- `s.spawn(index)` returns the index of a copy of one node. Children
  stay with their original parent. Hide and reuse inactive instances
  with `s.scene.nodes[index].hidden`. Spawning appends to the scene.
- For walking, build walls once with stationary scenery visible and
  call `Walker.walk` as in the starter. For fast movement, test the
  entire segment traversed in a tick.
- `s.reduced_motion` is the player's motion preference at startup.
  Browsers read `prefers-reduced-motion` on load. Native games and
  `blood-3d capture` take `--motion normal|reduced` (default `normal`).
  Use it to cut a long camera move or suppress impact shake. Preserve
  aiming, telegraphs, combat timing and input. The engine leaves the
  choice of effects to the game. Compare both modes at the same ticks;
  reduced-mode snapshots include `reducedMotion: true`.
- A `b3d.HudButton` produces the same key used by scripts. Give every
  essential action a keyboard binding. The [native HUD](native-hud.md)
  uses text and colour. For [native sound](native-sound.md), opt in at
  the entry point. Try `s.tone(1, 440.0, 660.0, 0.2, 0.2, 0.0)` after
  a click or key press.
- Use `s.checkpoint(value)` with a string. On the next start read
  `s.progress` and handle empty or damaged records. Native replay takes
  `--load` and `--save`. Browser saves share a key derived from the scene
  name within an origin, so give the game its own name.

## Add and inspect an asset

These commands create an original GLB with the scene tools and add it
beside the play area. You can substitute your own embedded GLB. Keep
the path in the scene relative to `game/`. The packer copies referenced
models and resolves duplicate basenames.

Use embedded [Meshopt or Draco GLBs](asset-audit.md#compressed-geometry)
as they are. The native game and Wasm both include the decoders, even
for games with only plain GLBs. Compare the final HTML size and startup
on the target device. `B3D_RAW` only changes bundle compression.
Distribute `build/CREDITS.md` with native builds. The packer embeds
these notices in both HTML pages.

```sh
build/blood-3d guide
build/blood-3d open build/marker.json --new
build/blood-3d add build/marker.json --id marker --shape '{"kind":"cylinder","radius":0.24,"height":1.4}' --material '{"color":"#278eaf"}'
build/blood-3d export build/marker.json --out game/marker.glb
build/blood-3d audit game/marker.glb
build/blood-3d add game/scene.json --id beacon --position '[-6,0,0]' --shape '{"kind":"model","file":"marker.glb"}'
build/blood-3d validate game/scene.json
build/blood-3d inspect game/scene.json
./build.sh test
./build.sh web
```

Inspect the returned findings as well as the exit status. Use
`build/blood-3d mcp` for the same operations over stdio. See
[the scene workflow](SKILL.md) for arguments and batching. Scene
inspection reads the file. To inspect a running offline game in the
browser console, open its URL with `#manual` and call `__B3D.tell()`.
`__B3D.advance(60, true)` steps one second and draws the result.

### Repack after an asset edit

Run `./build.sh web` once and again after updating the engine. The Blood
WebAssembly module and its browser bindings must come from the same revision.
After editing the scene, lighting, materials,
GLBs, HUD, sounds or the engine's browser files in `web/host`, run:

```sh
unset B3D_DIR_ONLY
./build.sh web --repack
# Inside the engine checkout, use the same option before the package:
tools/build-web.sh --repack starter_web games/starter/scene.json starter
```

`--repack` skips package fetch and both compiles. It runs the Blood
packer again for the directory and the complete offline HTML. `B3D_RAW=1`
skips compression. Keep `dist/<name>/` for generated files only: a
successful pack replaces the directory, removing obsolete assets.
Run one web build at a time per workspace. All games share `build/b3d-pack`.

Read the JSON on stdout and check the exit status. Success reports
`mode` (`build` or `repack`), `directory`, `html` and `htmlSha256`.
With `B3D_DIR_ONLY=1` the last two are `null` and any old HTML is untouched.
Before publication, `HUP`, `INT` or `TERM` received by the Blood script
stops the build with `interrupted` and leaves the published game untouched.
Send signals to the process group: `blood run` only forwards `TERM` reliably.
Once renames begin, the script finishes publication or rolls back a failed
rename. The offline page is replaced last. If the old bundle cannot be
restored, the script keeps the staging directory and prints its path to stderr.
After upgrading from the shell builder, build once without `--repack` to
write the new fingerprint.
On failure, `error.code` describes the problem. Fix a missing asset and
retry. For `stale_build`, run the normal web build. It always compiles
and records the package, workspace sources (including new files), lock,
build scripts, compiler settings, tool identities and both binaries.
Even an edit to another workspace package can require a full build.

Run `build/blood-3d capture --help` for the [capture options](rendering.md#compare-two-runs).
A small 16:9 capture uses `--size 640x360`. Crop within that viewport with
`--clip 160,90,320,180`. Use `--states` for state comparisons without pictures.

With [Chrome or Chromium installed](verification.md#native-and-browser), compare
the new build with native. Expect `nativeMatch` and `cameraMatch` to be
true in `build/replay/report.json`. Its `htmlSha256` should match the
successful offline pack. Run the replay only if packing succeeds.

```sh
./build.sh
unset B3D_DIR_ONLY
./build.sh web --repack &&
build/blood-3d capture dist/moonrunner.html build/replay --native build/moonrunner \
  --keys "60 a, 125 w, 125 d, 125 s" --at 0,60,185,310,435
```

## Try an engine change

The game pins one engine commit. Its workspace includes `engine/core`,
`engine/app`, `engine/cli`, `engine/web` and `engine/pack` alongside the
three game packages. Blood's lock covers the remaining dependencies.

Use a clean submodule. Set `REV` to the full engine commit you want to
test. To try an unpublished commit replace `origin` with the path to your
engine checkout. Normal builds leave this selection alone.

```sh
git -C engine status --short
git -C engine fetch origin "$REV"
git -C engine switch --detach FETCH_HEAD
```

If a build says a dependency has no locked entry, the engine gained a package.
Run `blood pkg lock` and commit `package.lock` with the new engine.

For a Blood upgrade, match the toolchain in `engine/workspace.blood`.
When upgrading from 0.0.25, add `"engine/cli"` next to `"engine/app"` in
your game's `workspace.blood` members. Run `blood pkg lock` after editing
the workspace. Check the CLI as well as both game builds:

```sh
./build.sh check
./build.sh test
./build.sh cli
./build.sh
./build.sh web
git add engine workspace.blood package.lock
```

Review the lock diff and run the game's integration tests before committing
the pin, workspace and lock together. To abandon a trial
before staging, `./build.sh restore` checks out the recorded gitlink.
After staging, unstage all three files first. Revert any trial workspace
and lock edits separately. Save any changes inside the submodule before switching.
