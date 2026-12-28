# blood-3d

> **Project status: Maintenance mode**
>
> Blood-3D is a personal experiment in agent-driven 3D rendering, game prototyping and verification, written in [Blood](https://github.com/anomalyco/blood).
>
> The existing runtime, renderer, CLI and MCP tools remain available. Development is currently focused on building games. Fixes and improvements may be introduced as real projects require them.

External pull requests and issues are disabled. Support is not guaranteed.

## Getting started

- [Build the tools](#build) and [edit or render a JSON scene](#use) headlessly. The CLI and MCP share the same commands.
- [Inspect models and export scenes](docs/asset-audit.md) or [check rendered replay frames](docs/sequence.md).
- [Start a game](#start-a-game-in-its-own-repository) or [run the examples](#games).

## Start a game in its own repository

With Git, Blood 0.0.25, clang and the WebAssembly linker on Linux, run
these commands from a checkout of the engine. Pick an empty destination.

```sh
tools/new-game.sh --external ../moonrunner moonrunner "Moon Runner"
cd ../moonrunner
./build.sh test
./build.sh web
```

Open `dist/moonrunner.html` in a desktop WebGL2 browser. Use WASD to
collect the gems and R to restart. Edit `game/rules/play.blood` and
`game/scene.json` to make it yours. [Build, inspect and update a game](docs/games.md)
covers the pinned engine, native Vulkan, assets and replay. See also
[lighting and rendering](docs/rendering.md) and [verification](docs/verification.md).

## Scenes

![The Meridian Engine, turned and engraved in Blood](docs/renders/meridian.png)

[Rebuild the instrument](docs/lathe.md) from [one scene file](examples/meridian.json).
Blood turns profiles around an axis and cuts patterns into the material. The
scene needs no model files or texture downloads.

<details><summary>More scenes: the observatory and the lamplighter's yard</summary>

![The little observatory](docs/renders/observatory.png)

The same scene from all sides with `blood-3d turnaround`:

![Four views](docs/renders/observatory-sheet.png)

![The lamplighter's yard](docs/renders/yard.png)

Every surface has normal, roughness-metallic and occlusion maps, painted by the scripts that build the models. The puddles mirror the lantern and the window, and the glowing things bloom.
</details>

## Build

Linux with a Vulkan driver, Blood 0.0.25, clang, the X11 development files, `curl` and `unzip`.

```bash
tools/build.sh          # build/blood-3d and build/lamplighter and the other games, with libwgpu_native.so beside them
B3D_TARGET=blood-3d B3D_DEV=1 tools/build.sh  # fast CLI/MCP iteration; omit B3D_DEV for benchmarks
B3D_TARGET=tempest tools/build.sh            # build just one game by executable name
tools/build.sh test     # unit tests, no graphics card needed
python3 -m unittest discover -s tests     # the built program from outside
python3 tools/bench.py  # the measurements below
```

- The first build downloads a pinned [wgpu-native](https://github.com/gfx-rs/wgpu-native) release and checks its SHA-256. It also fetches Blood's own packages.
- [CI and local checks](docs/verification.md) include an external game build, native replay, CLI/MCP report checks and a short Starter WebGL run. Use `tools/verify --changed --plan` to preview local checks for your diff, then `tools/verify --changed` to run them. The full Vulkan and browser suites stay local.
- `BLOOD_ENV=file` names a shell file that puts Blood and its C compiler in the environment. `BLOOD_MEMORY` changes the 6 GB cap on the compiler.
- `BLENDER=path` lets the tests find a Blender that is not on `PATH`. Tests that need Blender, Xvfb or a card say so when they skip.
- `B3D_SOFTWARE=1` draws with the software Vulkan driver, if one is installed.
- `tools/bench.py` reports the adapter after the first sample and stops on known software drivers. Use `--allow-software` to accept a CPU fallback, or `B3D_SOFTWARE=1` to request it explicitly.

## Use

```bash
blood-3d guide                                  # how scenes work, with an example
blood-3d open room.json --new
blood-3d add room.json --id ball --shape '{"kind":"sphere","radius":0.3}' --material '{"color":"#d04030"}'
blood-3d camera room.json --fit scene --azimuth 30
blood-3d validate room.json
blood-3d render room.json --out room.png
blood-3d COMMAND --help                         # every argument
```

As an MCP server, for any client that takes this form:

```json
{ "mcpServers": { "blood-3d": { "command": "/path/to/build/blood-3d", "args": ["mcp"] } } }
```

- **One core.** Both doors read the same command table and call the same function. The tests make the same edits through both and compare the scene files and pictures byte for byte.
- **Edits are all or nothing.** `edit` takes a list of changes. Every change answers with the problems it caused and the ones it fixed.
- **`validate`** finds broken numbers, missing or damaged GLB files, things that float, sink or run into each other, and a camera that sees nothing.
- **`step`** moves animation, skeletal clip blending (`blend_clip` / `blend`) and simple motion by ticks of 1/60 second. The same scene and ticks give the same hash.
- **`filmstrip`** renders an animation contact sheet across time or a named clip for either a scene JSON or a standalone `.glb`, fitting one consistent camera across all sampled poses.
- **`audit`** runs game-engine asset and rig QA checks (`--preset general|unreal|web`) for triangle/part/texture/bone budgets, NPOT textures, pivots, scale, duplicate bones, zero skin weights, non-uniform bone scale, and clip health.
- **`inspect`** also reads a GLB file, reporting skins, pivot offset, clip track/bone counts, and what in it will not be drawn.
- **`usage`** sums up the local usage log, described below.

[`docs/SKILL.md`](docs/SKILL.md) is a skill for agents. Copy it to `.claude/skills/blood-3d/SKILL.md` in a project that uses the program, or to where your agent looks for skills.

## Blender, Unreal Engine 5 & Three.js Handoff

```bash
blender -b robot.blend -P tools/blender_export.py -- robot.glb   # export once
blender robot.blend -P tools/blender_export.py                   # export after every save
blood-3d watch room.json --passes 16                             # draw again after every change
blood-3d view room.json                                          # look around in a window (X11)
blood-3d audit robot.glb --preset unreal                         # rig & asset QA before import
blood-3d filmstrip robot.glb --clip Walk --frames 8              # contact sheet across an animation clip
blood-3d export scene.json --out scene.glb --preset unreal       # full glTF 2.0 + .manifest.json handoff
```

`view` and `watch` reload when the scene or one of its GLB files changes. `blood-3d export` writes a scene back out as one glTF 2.0 GLB with `cameras` and `KHR_lights_punctual` (sun, point lamps and spotlights). Pass `--rig` to keep live skeletons, skins, model animation clips, and node `Motion` tracks instead of baking one static pose, or `--preset unreal` / `--preset three` to enable `--rig` and emit a sibling `.manifest.json` (hierarchy, markers, collider AABBs, lights, environment, camera, and clips) for direct UE5 Interchange or Three.js import.

The [asset audit guide](docs/asset-audit.md) explains material reconstruction,
attachment candidates, playback seams and the limits of an engine handoff.

<details><summary>Animation contact sheet (<code>blood-3d filmstrip games/sunstone/scene.json --frames 8</code>)</summary>

![Sunstone Citadel filmstrip](docs/renders/sunstone-filmstrip.png)
</details>

Both showcases are made this way. For the observatory, [`model.py`](examples/observatory/model.py) builds every model in Blender, and [`scene.changes.json`](examples/observatory/scene.changes.json) places them. The [yard](examples/yard) has the same two files.

```bash
blender -b --factory-startup -P examples/observatory/model.py
cd examples/observatory && rm observatory.json
blood-3d open observatory.json --new --name "The little observatory"
blood-3d edit observatory.json --changes @scene.changes.json
```

## Games

![The Lamplighter](docs/renders/lamplighter.png)

For a standalone project, [start here](#start-a-game-in-its-own-repository). To add an example **inside this workspace**, the command below copies [`games/starter`](games/starter), a small game that already runs: collect four gems before the hunter gets you, with keys, walls, sound, effects, a menu and a test.

```bash
tools/new-game.sh moonrunner "Moon Runner"
tools/build-web.sh moonrunner_web games/moonrunner/scene.json moonrunner "Moon Runner"   # dist/moonrunner.html
```

![The starter game](docs/renders/web-starter.png)

A game is its own small Blood program on top of `core/` and `app/`. It implements `b3d.Game` (`start`, `tick`, `tell`), changes the scene 60 times a second, and calls `b3d_app.play` from its `main`. [`games/lamplighter`](games/lamplighter) is the first: light all three lanterns before the first one goes out.

```bash
build/lamplighter                                      # WASD or arrows, E or Space to light, R to start over, Esc to leave
build/lamplighter --keys "40 w, 1 e, 60" --out end.png # the same game from a script of keys, without a window
```

- **Walking** (`Walker`) slides an upright capsule along the triangles of the models. Walls are taken once, where things stand at the start.
- **Scripts** give the tick count and optional held keys. Add `@0.25:0.75` to move the pointer to a fraction of the viewport from the top left. Append `:left` or `:right` for a one-tick click. The pointer stays there until moved. Use the same script at 16:9 in [native and browser checks](docs/rendering.md#compare-two-runs).
- **2.5D & 3D cameras** (`Camera.ortho`) support both perspective 3D (`ortho: 0`) and orthographic/isometric 2.5D (`ortho > 0`), with matching screen-to-world raycasting, ground picking, and 3D-to-2D projection (`pick.blood`).
- **Browser games** compile a `b3d.Game` to `wasm32-unknown-unknown`. [The WebGL2 renderer](web/src) handles GPU skinning, PBR materials, sky and local reflections, shadows, contact shading, bloom and display conversion in Blood. [The host](web/host/host.js) binds WebGL2, the page, browser storage and Web Audio. [The packer](pack/) writes both a directory and one self-contained HTML file. The offline build uses `DecompressionStream`. Prefix the build with `B3D_RAW=1` for a larger uncompressed file on browsers without it.

![Sunstone Citadel — 2.5D Isometric WebGL2 in pure Blood](docs/renders/web-sunstone-25d.png)

<details><summary>More pure-Blood WebGL2 renders (Sunstone Citadel 3D Orbit &amp; The Lamplighter Dawn)</summary>

![Sunstone Citadel — 3D Perspective Orbit](docs/renders/web-sunstone-3d.png)
![The Lamplighter — WebGL2 Dawn](docs/renders/web-lamplighter.png)
</details>

```bash
# Build & pack any b3d.Game to pure-Blood WebAssembly (directory + single offline HTML):
tools/build-web.sh lamplighter_web games/lamplighter/scene.json lamplighter "The Lamplighter"
tools/build-web.sh sunstone_web games/sunstone/scene.json sunstone "Sunstone Citadel"
tools/build-web.sh starter_web games/starter/scene.json starter "Starter"
tools/build-web.sh tempest_web games/tempest/scene.json tempest "Tempest Ridge"
# Open the single HTML file in dist/ directly in a WebGL2 browser.
```

For local HTTP testing, prefix a build above with `B3D_DIR_ONLY=1` and serve `dist/` with
`python3 -m http.server --bind 127.0.0.1 --directory dist`. Open the game directory.
This skips base64 encoding and leaves any previous standalone HTML untouched.
Run the default build again before sharing or verifying the offline file.

[`games/sunstone`](games/sunstone) (**Sunstone Citadel**) is a 2.5D/3D pure-Blood action-tactics courtyard defense game (press `C` to toggle live between 2.5D Isometric Orthographic and 3D Perspective Orbit, `WASD` to move, Click/`Space` for Solar Bolts, `Q` for Solar Nova, `Shift` to Dash, `1`/`2`/`3` to build Arcane/Ember/Frost turrets, `U` to upgrade, `N` for next wave). Both `games/lamplighter` and `games/sunstone` run from the exact same Blood rules on native Vulkan, headless scripted tests, and browser WebGL2 (`0.03–0.27 ms/tick` in Chromium Wasm).

### Browser game tools

For a 2D game, [draw and pick animated sprites](docs/sprites.md) with `Stage.sprites`. The [Sunfin example](games/sunfin) builds its own reef and fish atlas. Both Vulkan and WebGL2 draw the ordered layer in one batch, with the same picking rules. Run `build/sunfin` or open `dist/sunfin.html` after building.

Use `--save FILE` and `--load FILE` to carry a checkpoint between scripted runs. Browser scripts use a dedicated test slot and start from an empty journal by default.

- **Buttons and menus** (`Hud.stats`, `Hud.buttons`, `Hud.menu`) work in the browser and the [native game window](docs/native-hud.md). A button presses a key, so a script can do all that the mouse does. Assign `HudStat.key` to make a counter clickable. List hints with `Hud.guide` rows (`HudLine`). The browser adds illustrations from `icons.png` beside the scene, a row of squares picked by number. An optional `hud.css` styles both web packages. Use `Hud.menu_style` to give a menu a CSS class, `Hud.menu_caption` and `HudStat.caption` for short labels, and `Input.hover_key` for previews. The native layout uses text and colours.
- **[`Stage.fx`](docs/rendering.md#effects-in-webgl)** draws browser particles, shields, fire and shock waves. For example, `s.fx.blast(at, 0xff7a20, 2.0)` throws hot fragments, sparks and smoke. They have their own random stream and stay out of the pose hash.

- **`Stage.sound`** plays a sound by name, and `Stage.music` selects a piece. Use [blood-audio](https://github.com/machillef/blood-audio) `export` to write `sounds` beside the scene. WAV is the default; `--codec opus` reduces download size for browsers with Ogg Opus decoding. Both pack modes use the manifest. The browser respects `bus`, `cooldown` (ms, 40 if absent), `polyphony`, `priority` and `duck` (music attenuation in dB). Up to 32 effects play concurrently. After unlocking audio, `__B3D.volume("music", 0.5)` adjusts a bus from 0 to 1; custom effect buses feed `sfx`. `Stage.tone` and `Stage.noise` need no files.
- **[Native sound effects](docs/native-sound.md)** are opt-in with `play_with_sound`. The Linux window mixes procedural cues and WAV samples through ALSA when available. Scripts stay silent.
- **`Stage.spawn`** puts one more of a node in the scene while the game runs.
- Not there yet: moving obstacles and ray-traced reflections in the WebGL2 backend.
- `blood-3d pace SCENE` measures how fast a scene plays. The same `pace` call is available over MCP. It samples the live pose, bounds and draw work after ten warm-up frames. Run one measurement at a time. A moving window leaves out ray traced reflections, so mirrors show only the sky. They come back when `view` is paused.

### Tempest Ridge

In [Tempest Ridge](games/tempest), drive a salvage crane through a storm. Recover three crystals and return to the lighthouse. The shrinking circle warns you where the next bolt will land. Leave the red ring before it strikes. Three hits wreck the crane.

- Click a crystal to drive around the rocks and lift it. You can queue the next trip while the arm is busy. Click the lighthouse to deliver the cargo.
- Or steer with WASD or the arrows and hold Space near a case. Space also skips the opening. R restarts the run.
- The three lights on the cab show remaining health. The lights over the lighthouse door count the crystals. Both windows show the HUD. The browser adds sound effects and particles.

The [island](games/tempest/scene.json) uses only built-in geometry. The [rules](games/tempest/rules) run on both platforms. From the repository root, after building the native programs and the web game above, try these commands.

```bash
build/tempest
build/tempest --keys "1 _, 179" --out strike.png
build/tempest --keys "26 aw_, 46 a_, 55, 58 w_, 55, 43 d_, 69 sd_, 36 d_, 54, 36 a, 59 w, 180" --out beacon.png
# With Playwright and Chromium installed, run the offline page through a win, a restart and a loss.
node tests/verify_web.mjs dist/tempest.html build/web-verify tempest
```

### Reusing the game tools

Use the [sample scene changes](docs/SKILL.md#scenery-and-motion) with `edit` on either CLI or MCP. The following functions live in `b3d` and run without a window.

| Task | Scene and runtime |
| --- | --- |
| Draw lightning | A seeded `bolt` spans one metre along local +Z, with up to eight forks in one mesh. Place it at the source, rotate by `aim_z(delta, roll)` in degrees and scale Z by the distance. For a moving projectile, `s.fx.streak(previous, current, color, size)` fills the gap between ticks. |
| Build a course | Use `tree`, `rock`, `terrain` and `road` shapes. `terrain_height` takes normalized coordinates. `noise2(seed, x, z)` returns smooth values from −1 to 1. `Route.through(points, steps)` samples a centripetal Catmull–Rom curve. Use one step per span for a polyline. `s.route(id)` takes a world-space snapshot of a road, even a hidden one. `route.sample(metres)` returns position and heading. Use the same road points for the visible course and a moving vehicle. |
| Direct a shot | A camera `intro` flies from a starting view through optional eye positions to the saved camera. `CameraPath.sample(tick)` seeks directly. `scene.skip_intro()` cuts to the destination without advancing physics. Apply `camera.shaken(seed, age, duration, metres)` to a fresh view each tick. `Camera.transition` and `Air.transition` share `Ease.sample` curves. |
| Navigate and reach | Omit the ground when building walls. `WalkMap.new(walls, walker)` expands obstacle bounds by the walker's radius on one level. `hit(a, b)` returns the first node and distance, and `hit(a, a)` tests occupancy. `path(a, b)` uses A* over visible corners on small maps. When a walker touches a rock, `exit(at)` finds a clear starting point. Filter `corners` to a convex play area and follow the route with `Walker.walk`. `two_link(pivot, goal, pole, upper, lower)` returns the joint and closest reachable tip. |
| Animate a storm | `water` and `rain` use the existing skinning path. `Waves.level(x, z, tick)` follows the rendered triangles in local space. |
| Break a prop | A box or a [crystal](docs/crystal.md) with `fracture` or a call to `s.shatter(node, seed, speed)` releases its wall when it breaks. Rebuild the walk map then. Eight box fragments or five prisms tumble above local Y=0 and disappear after 90 ticks. |

Scene time runs at 60 ticks per second. `render --tick` and `filmstrip` sample the scene without playing the game rules. Use `--keys` for game actions. GLB export captures the current camera, waves, rain and fragments as a snapshot, including with `--rig`.

## Usage log

Each command adds one line to `$XDG_STATE_HOME/blood-3d/usage.jsonl` (by default `~/.local/state/blood-3d/usage.jsonl`), so that `blood-3d usage --days 7` can tell how agents use the program and which errors they meet. Nothing is sent anywhere.

```json
{"ts":1790000000000,"tool":"blood-3d","surface":"mcp","cmd":"render","ms":240,"ok":false,"err":"no_file"}
```

- That is all it holds: no arguments, paths, names or messages. A command that does not exist is logged as `unknown`.
- `BLOOD_3D_NO_LOG=1` turns it off. `BLOOD_3D_LOG_FILE=path` moves it.
- The folder is made with mode 0700 and the file with 0600. A log that cannot be written never fails a command.
- `watch` and `view` add one line, with the time to the first picture. A command that is killed adds none.
- The file is never shortened. Delete it whenever you like. `usage` reads the newest 16 MB of it.

## How it draws

Each picture is the average of many passes. Every pass moves the sun a little across its disc, picks one direction of the sky with its own shadow map, and shifts the camera by part of a pixel. That gives soft shadows, contact shade and clean edges from plain rasterising with 4x MSAA. One pass is the live view.

Native multi-pass renders use a compute shader to add RGB samples in 32-bit floating point before bloom and tone mapping. This keeps long exposures from darkening as small contributions round away. The sums take 12 bytes per pixel (about 95 MiB at 3840×2160). A single pass resolves directly to the final HDR image. Pausing `view` normally uses 24 passes. Above 16,777,216 pixels, the window keeps its full resolution and uses one pass so the sums never exceed the GPU buffer limit.

A point light has a cube of six 512x512 shadow maps. The first pass draws the cubes of all lamps. Each later pass redraws one lamp from another spot inside its bulb, so more lamps do not make a pass slower, and `size` sets how soft their shadows are. Cube sides that nothing in range can reach are skipped. Surfaces that glow let the light through, so a lamp can sit inside its own glass.

Occlusion maps dim only the light from all around: the sky, the ground and what they show in a smooth surface. The sun and the lamps have real shadows instead.

**Reflections** are ray traced in the shader, over the triangles of the scene, so a puddle, a dome and a flat mirror all show what really stands in front of them, also when the camera cannot see it. No ray tracing hardware is needed.

- Only surfaces with a roughness below 0.5 send out rays. Rough ones scatter a little in every pass, which blurs what they mirror.
- Each model gets a search tree once. Each picture adds a small tree over the things in it, and new ones for models with bones.
- A picture of 64 passes or more sends out rays in every fifth pass, one of 32 or more in every third, and gives them more weight.
- What is hit has its own sunlight, sky and lamp shadows, with textures of at most 256x256. It mirrors only the sky.
- A scene with nothing smooth in it builds no tree and uses the same shaders as before. `environment --reflections false` turns reflections off.

**Bloom** lets what is brighter than white shine into its surroundings. `environment --bloom 0` turns it off. `environment --look filmic` replaces the neutral colours with softer highlights, after AgX.

Measured with `tools/bench.py` on an Intel UHD Graphics 630, with the 155,000-triangle observatory and its two lamps unless the row says otherwise:

| What | Median |
|---|---|
| Program | 2.5 MB |
| wgpu-native library | 9.3 MB |
| First picture on a machine (empty shader cache), 1 pass, whole process | 1301 ms |
| 1280x720, 1 pass, whole process | 759 ms, 222 MB peak |
| 1280x720, 128 passes, whole process | 6272 ms, 248 MB peak |
| The observatory with reflections, 1280x720, 64 passes, whole process | 3438 ms, 248 MB peak |
| The observatory without reflections, 1280x720, 64 passes, whole process | 2644 ms, 248 MB peak |
| The yard with reflections, 1280x720, 64 passes, whole process | 2519 ms, 230 MB peak |
| The yard without reflections, 1280x720, 64 passes, whole process | 2182 ms, 230 MB peak |
| 4 views of 640x480, 64 passes, whole process | 8035 ms, 251 MB peak |
| `validate`, whole process | 176 ms |
| 1280x720, 1 pass, in a running MCP session | 142 ms |
| 1280x720, 64 passes, in a running MCP session | 2812 ms |

At 64 passes, reflections take 0.8 s of the observatory (30% on top) and 0.3 s of the yard (15%). A picture of one pass takes 0.17 s longer with them, for the observatory. A scene without point lights pays nothing for lamp shadows.

## Limits

- The native program runs on Linux. Its window needs X11 or XWayland. The program links to `libX11` even when drawing headlessly. The offline HTML runs in a desktop browser.
- Models use GLB with embedded PNG or JPEG textures. Colour, normals, metallic-roughness and clearcoat use the first UV set. Occlusion and emission can each select the first or second set. Shape keys and `KHR_texture_transform` remain unsupported. Draco and meshopt compressed GLBs are refused as `bad_glb`.
- Reflections have one bounce: a mirror in a mirror shows only the sky. A scene of more than a million triangles, or whose search trees need more than 128 MB, mirrors only the sky as well.
- Up to 24 local light slots, including eight shadow casters. Hidden fills can share slots across rooms. See [light sources](docs/rendering.md#light-sources) for the rules and preset differences.
- Hashes and scene files are exact. Pictures are the same on one card and driver, not across cards.
- `validate` compares boxes and rays, not exact surfaces, so mark intended contact with `allow`.

## Layout

| Path | What |
|---|---|
| `core/` | Package `b3d`: scenes, GLB, poses, checks, 2.5D/3D picking, the shader, both doors. Pure Blood; the graphics card is a service it asks for. |
| `app/` | Package `b3d_app`: `main`, the window loops, and the C that talks to wgpu-native and X11. |
| `web/` | Package `b3d_web`: pure-Blood WebGL2 PBR/shadow/bloom renderer & browser game runtime (`wasm32-unknown-unknown`), plus the thin `web/host/` bridge (zero Three.js). |
| `pack/` | Package `b3d_pack`: pure-Blood web bundler outputting `dist/<name>/` and a single offline `dist/<name>.html`. |
| `games/` | Playable examples (`lamplighter`, `sunstone` and `tempest`) and the `starter` template. Rules stay C-free so native, headless tests and browser Wasm share one Blood core. |
| `tests/`, `tools/`, `examples/` | Outside tests, build and measuring scripts, the showcase. `tools/cc` makes the program look for wgpu-native beside itself. |

All models, textures and pictures here are original. MIT license.
