# blood-3d

Pure-[Blood](https://github.com/anomalyco/blood) 3D scene runtime, headless CLI and MCP renderer (22 shared commands on one core), WebGL2 browser game engine (zero Three.js), and local 3D Animation & Lookdev Studio. Scenes are single JSON files; game rules run the same Blood code on native Vulkan, headless replays, and WebAssembly WebGL2.

> Personal experiment — no support or maintenance commitment; external PRs and issues are disabled.

![The Meridian Engine, turned and engraved in Blood](docs/renders/meridian.png)
![The little observatory](docs/renders/observatory.png)
![Sunstone Citadel — 2.5D Isometric WebGL2 in pure Blood](docs/renders/web-sunstone-25d.png)

<details><summary>More renders (turnaround, WebGL2 &amp; filmstrip)</summary>

![Observatory turnaround sheet](docs/renders/observatory-sheet.png)
![The lamplighter's yard](docs/renders/yard.png)
![The Lamplighter — native Vulkan](docs/renders/lamplighter.png)
![Sunstone Citadel — 3D Perspective Orbit](docs/renders/web-sunstone-3d.png)
![Sunstone Citadel animation filmstrip](docs/renders/sunstone-filmstrip.png)
</details>

## Quick Start

<a id="browser-game-tools"></a>
### Start a browser game

Create an isolated game repo pinned to this engine commit, run its headless rules test, and pack a self-contained offline WebGL2 HTML file:

```sh
tools/new-game.sh --external ../moonrunner moonrunner "Moon Runner"
cd ../moonrunner
./build.sh test
./build.sh web    # writes dist/moonrunner.html (open in a desktop WebGL2 browser)
```

WASD moves, R restarts. Edit `game/rules/play.blood` and `game/scene.json`. Native/browser games share `Stage.fx` (particles, decals, shields), `Stage.sound` / `Stage.music` (manifest WAV/Opus via Web Audio or opt-in ALSA), `Stage.sprites`, `Walker`, and `Hud`. See [docs/games.md](docs/games.md) for the pinned engine workflow, native Vulkan, assets, and replay.

### Inspect & animate models (Blood Studio)

Blood Studio works standalone with any local folder of `.glb` files—no `blood-vault` or Three.js required. It pairs a 3-pane asset browser with a pure-Blood WebGL2 stage, humanoid walk/arm retargeting, camera/shading checks, and a `Copy for Agent` JSON recipe.

```sh
tools/blood-studio.sh /path/to/art          # desktop app window (--app) on Linux; add --browser for browser tab
tools/blood-studio.sh --install-desktop     # optional Linux app launcher entry
```

### Headless CLI & MCP

Both interfaces read the same command table in `core/src/tools.blood` and call the same functions; tests compare outputs byte for byte. `blood-3d COMMAND --help` lists every flag.

```sh
blood-3d guide && blood-3d open room.json --new
blood-3d add room.json --id ball --shape '{"kind":"sphere","radius":0.3}' --material '{"color":"#d04030"}'
blood-3d validate room.json && blood-3d render room.json --out room.png
blood-3d filmstrip robot.glb --clip Walk --frames 8
blood-3d audit robot.glb --preset unreal
blood-3d export scene.json --out scene.glb --preset unreal   # or three; keeps rigs and writes .manifest.json
```

MCP server config:

```json
{ "mcpServers": { "blood-3d": { "command": "/path/to/build/blood-3d", "args": ["mcp"] } } }
```

See [docs/SKILL.md](docs/SKILL.md) for the full agent workflow, batch `edit`, Blender export loop (`tools/blender_export.py`), and usage log (`BLOOD_3D_NO_LOG=1`).

## Build

Prerequisites: Linux, Vulkan driver, Blood 0.0.25, clang, X11 dev headers, `curl`, `unzip`; `wasm-ld` for web builds. The first build fetches the pinned `wgpu-native` release (SHA-256 checked) and Blood packages.

```sh
tools/build.sh                                                          # build/blood-3d and all games (B3D_DEV=1 for fast iteration)
tools/build.sh test                                                     # unit tests, no GPU needed
tools/verify --changed                                                  # run checks matching your git diff (--plan to preview)
tools/build-web.sh sunstone_web games/sunstone/scene.json sunstone      # writes dist/sunstone/ and dist/sunstone.html (B3D_DIR_ONLY=1 skips HTML)
python3 tools/bench.py                                                  # native Vulkan render timings (--allow-software for CPU driver)
```

Useful env vars: `BLOOD_ENV=file`, `BLOOD_MEMORY` (compiler cap, default 6G), `BLENDER=path`, `B3D_SOFTWARE=1` (software Vulkan). See [docs/verification.md](docs/verification.md) for CI/local suites and [docs/rendering.md#native-multi-pass-renderer-and-benchmarks](docs/rendering.md#native-multi-pass-renderer-and-benchmarks) for renderer internals and Intel UHD 630 timings.

## Repo Layout

| Path | Contents |
| --- | --- |
| `core/` | Package `b3d`: scenes, GLB, poses, picking, validation, WGSL shader, CLI/MCP command table (pure Blood). |
| `app/` | Package `b3d_app`: executable entry points, window loops, and thin `wgpu-native` / X11 C bindings. |
| `web/` | Package `b3d_web`: pure-Blood WebGL2 renderer (`wasm32-unknown-unknown`) and thin `web/host/` bridge. |
| `pack/` | Package `b3d_pack`: web bundler emitting `dist/<name>/` and standalone `dist/<name>.html`. |
| `studio/` | Package `b3d_studio`: local HTTP server and 3-pane UI for Blood Studio (`tools/blood-studio.sh`). |
| `games/` | Playable examples (`lamplighter`, `sunstone`, `tempest`, `sunfin`, `starter`, `anim_sandbox`, `studio`). |
| `tools/` | Build, web packing, Studio launcher, Blender export, verification, and benchmark scripts (`tools/cc` sets rpath). |
| `examples/` | Standalone JSON/Blender showcases (`meridian.json`, `crystal.json`, `observatory/`, `yard/`). |
| `tests/` | Python integration, Playwright WebGL2, and lifecycle tests. |

## Docs

| Guide | Topic |
| --- | --- |
| [docs/SKILL.md](docs/SKILL.md) | Agent workflow for CLI and MCP scene editing, validation, rendering, and Blender export. |
| [docs/games.md](docs/games.md) | External game repo setup, pinned engine, rules, repacking, and native/web replay. |
| [docs/rendering.md](docs/rendering.md) | WebGL2 presets, lighting, shadows, water, clearcoat, decals, FX, native multi-pass renderer, and benchmarks. |
| [docs/asset-audit.md](docs/asset-audit.md) | Asset/rig QA checks, UE5/Three.js handoff manifests, and import limits. |
| [docs/verification.md](docs/verification.md) | Required checks, `tools/verify`, consumer builds, and browser verification. |
| [docs/sequence.md](docs/sequence.md) | Frame-sequence review for rendered replays. |
| [docs/sprites.md](docs/sprites.md) | Ordered 2D screen sprites and picking (`Stage.sprites`). |
| [docs/lathe.md](docs/lathe.md) | Revolved lathe profiles and surface engravings (`meridian.json`). |
| [docs/crystal.md](docs/crystal.md) | Breakable refractive crystal outcrops (`crystal.json`). |
| [docs/native-hud.md](docs/native-hud.md) | Native Linux window HUD layout and controls. |
| [docs/native-sound.md](docs/native-sound.md) | Opt-in ALSA sound mixing via `play_with_sound`. |

## Limits

- Native binaries run on Linux and link `libX11`; `view` requires X11 or XWayland. Offline HTML games run in any desktop WebGL2 browser.
- Models must be GLB with embedded PNG or JPEG textures. Colour, normal, metallic-roughness, and clearcoat use UV0; occlusion and emission can use UV0 or UV1. Shape keys and `KHR_texture_transform` are unsupported; Draco and meshopt GLBs are refused as `bad_glb`.
- Native reflections are single-bounce software ray-traced (scenes over 1,000,000 triangles or 128 MB of BVH trees fall back to sky). Both backends support up to 24 local light slots, including 8 shadow casters.
- Scene files and pose hashes are exact across platforms; rendered pixels match on one GPU and driver only. `validate` uses bounding boxes and rays, so mark intended contact with `allow`.

All models, textures and pictures here are original. MIT license.
