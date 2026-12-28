# blood-3d

> **Project status: Maintenance mode**
>
> Blood-3D is a personal experiment in agent-driven 3D rendering, game prototyping and verification, written in [Blood](https://github.com/anomalyco/blood).
>
> The existing runtime, renderer, CLI and MCP tools remain available. Development is currently focused on building games. Fixes and improvements may be introduced as real projects require them.

External pull requests and issues are disabled. Support is not guaranteed.

Run the same Blood rules in headless replays, native Vulkan and offline WebGL2 via WebAssembly. Agents can replay scripted inputs, reproduce failures and check fixes. For Unreal or Unity, export rigged glTF assets and manifests. Game logic needs a separate port.

[Quick start](#quick-start) · [Build and verification](#build) · [Documentation](#docs)

![The Blood Engine — 100% pure-Blood procedural gyroscopic core, titanium/bronze engravings and prism shards](docs/renders/blood-engine.png)

<details><summary>More pure-Blood renders</summary>

![Chronos Nocturne — 100% pure-Blood procedural horology, engraved brass dials and ruby prism core](docs/renders/chronos-nocturne.png)
![Crimson Vault — 100% pure-Blood procedural clearcoat lacquer, guilloche collars and refractive glass](docs/renders/crimson-vault.png)
![The Meridian Engine — engraved brass macro](docs/renders/meridian-detail.png)
![Eclipse — refractive armillary close-up](docs/renders/eclipse.png)
![The Meridian Engine — wide view](docs/renders/meridian.png)
![The little observatory](docs/renders/observatory.png)
![Observatory turnaround sheet](docs/renders/observatory-sheet.png)
![The lamplighter's yard](docs/renders/yard.png)
![The Lamplighter — native Vulkan](docs/renders/lamplighter.png)
![Sunstone Citadel — 2.5D Isometric WebGL2 in pure Blood](docs/renders/web-sunstone-25d.png)
![Sunstone Citadel — 3D Perspective Orbit](docs/renders/web-sunstone-3d.png)
![Sunstone Citadel animation filmstrip](docs/renders/sunstone-filmstrip.png)
</details>

## Quick Start

<a id="browser-game-tools"></a>
### Build, test, and play a browser prototype

Create a standalone game repo pinned to this engine commit, run its headless rules test, and pack one offline WebGL2 HTML file:

```sh
tools/new-game.sh --external ../moonrunner moonrunner "Moon Runner"
cd ../moonrunner
./build.sh test   # headless deterministic rules test (no GPU needed)
./build.sh web    # writes dist/moonrunner.html — open in a desktop WebGL2 browser
```

WASD moves, R restarts. Edit `game/rules/play.blood` and `game/scene.json`. Native runs (`./build.sh`) also accept `--keys "40 w, 1 e, 60" --out end.png` so agents can replay inputs headlessly and inspect frames with [sequence](docs/sequence.md). Native and browser builds share `Stage.fx`, `Stage.sound` / `Stage.music`, `Stage.sprites`, `Walker`, and `Hud`. See [docs/games.md](docs/games.md) for the full pinned-engine workflow, repacking, and replay checks.

### Preview and tweak models (Blood Studio)

Pick any local `.glb` (or open a project folder—no `blood-vault` required), preview and tweak humanoid walk/arm motion, speed, cameras, and shading checks in WebGL2, then click **Copy for Agent** to hand a structured JSON recipe to your coding agent:

```sh
tools/blood-studio.sh /path/to/art          # standalone desktop window (--app) on Linux; --browser for a browser tab
tools/blood-studio.sh --install-desktop     # optional Linux app launcher entry
```

### Headless Scene CLI & MCP

Scenes are single JSON files. The CLI and MCP server share the same 22 commands in `core/src/tools.blood` and produce byte-identical outputs (`blood-3d COMMAND --help` lists every flag):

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

See [docs/SKILL.md](docs/SKILL.md) for the agent scene workflow, batch `edit`, Blender export loop (`tools/blender_export.py`), and usage log (`BLOOD_3D_NO_LOG=1`).

## Build & Verification

<a id="build"></a>
Prerequisites: Linux, Vulkan driver, Blood 0.0.25, clang, X11 dev headers, `curl`, `unzip`; `wasm-ld` for web builds. The first build fetches the pinned `wgpu-native` release (SHA-256 checked) and Blood packages.

```sh
tools/build.sh                                                      # build/blood-3d and all games (B3D_DEV=1 for fast iteration)
tools/build.sh test                                                 # unit tests, no GPU needed
tools/verify --changed --plan && tools/verify --changed             # select and run checks matching your git diff
tools/verify --studio                                               # Studio server, UI, and launcher tests
tools/verify --pre-pr                                               # full headless pre-PR suite (including external consumer build)
tools/build-web.sh sunstone_web games/sunstone/scene.json sunstone  # writes dist/sunstone/ and dist/sunstone.html
```

Useful env vars: `BLOOD_ENV=file`, `BLOOD_MEMORY` (compiler cap, default 6G), `BLENDER=path`, `B3D_SOFTWARE=1` (software Vulkan). All repository checks and CI suites are documented in [docs/verification.md](docs/verification.md) so any agent can run them directly. See [docs/rendering.md#native-multi-pass-renderer-and-benchmarks](docs/rendering.md#native-multi-pass-renderer-and-benchmarks) for renderer internals and `tools/bench.py` timings.

## Repo Layout

| Path | Contents |
| --- | --- |
| `core/` | Package `b3d`: scenes, GLB, poses, picking, validation, WGSL shader, CLI/MCP command table (pure Blood). |
| `app/` | Package `b3d_app`: executable entry points, window loops, and thin `wgpu-native` / X11 C bindings. |
| `web/` | Package `b3d_web`: pure-Blood WebGL2 renderer (`wasm32-unknown-unknown`) and thin `web/host/` bridge. |
| `pack/` | Package `b3d_pack`: web bundler emitting `dist/<name>/` and standalone `dist/<name>.html`. |
| `studio/` | Package `b3d_studio`: local HTTP server and 3-pane UI for Blood Studio (`tools/blood-studio.sh`). |
| `games/` | Playable examples (`lamplighter`, `sunstone`, `tempest`, `sunfin`, `starter`, `anim_sandbox`, `studio`). |
| `tools/` | Build, web packing, Studio launcher, Blender export, verification (`tools/verify`), and benchmark scripts. |
| `examples/` | Standalone JSON/Blender showcases (`blood-engine.json`, `chronos-nocturne.json`, `crimson-vault.json`, `meridian.json`, `crystal.json`, `observatory/`, `yard/`). |
| `tests/` | Python integration, WebGL2 smoke (`verify_renderer.py`, `verify_studio_smoke.mjs`), and lifecycle tests. |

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
