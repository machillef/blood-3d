# blood-3d

> **Project status: Maintenance mode**
>
> Blood-3D is a personal experiment in agent-driven 3D rendering, game prototyping and verification, written in [Blood](https://github.com/anomalyco/blood).
>
> The existing runtime, renderer, CLI and MCP tools remain available. Development is currently focused on building games. Fixes and improvements may be introduced as real projects require them.

External pull requests and issues are disabled. Support is not guaranteed.

## Quick start

[Build the CLI](#build) on Linux or use the same commands over [MCP](#agents).
From the repository root, try a bundled model:

```sh
build/blood-3d inspect examples/observatory/art/bench.glb
build/blood-3d audit examples/observatory/art/bench.glb --preset web
```

| Task | Start here |
| --- | --- |
| Check a model or prepare a handoff | [Asset audit and export](docs/asset-audit.md) |
| Browse models and preview animation | `tools/blood-studio.sh examples/observatory` opens Blood Studio. Use **Copy for Agent** to share settings. |
| Edit and render a scene | [Scene workflow](docs/SKILL.md) · [Lighting and materials](docs/rendering.md) |
| Check a rendered replay | [Frame and visibility checks](docs/sequence.md) |
| Make a browser prototype | [Standalone game setup](#browser-game-tools) |

## Build

Use Linux, Blood 0.0.25, Clang, X11 development headers, `curl` and `unzip`.
Drawing requires a Vulkan driver. Web builds and Studio also need `wasm-ld`.
The first build fetches Blood packages and checks the pinned `wgpu-native` download.

```sh
B3D_TARGET=blood-3d tools/build.sh
build/blood-3d --help
```

Run `tools/build.sh` without a target to build the native examples too.
See [verification](docs/verification.md) for tests and CI.

## Agents

Use the [short task guide](docs/SKILL.md). The CLI and MCP share one command table.
Set the absolute path to the executable in your MCP client:

```json
{ "mcpServers": { "blood-3d": { "command": "/path/to/build/blood-3d", "args": ["mcp"] } } }
```

## Browser game tools

Create a separate repository with a pinned engine, run its rules tests and build an offline WebGL2 page:

```sh
tools/new-game.sh --external ../moonrunner moonrunner "Moon Runner"
cd ../moonrunner
./build.sh test
./build.sh web
```

Open `dist/moonrunner.html` in a desktop browser. Move with WASD and restart with R.
The [game guide](docs/games.md) covers native Vulkan, replay, effects and audio.
Export transfers assets and scene data. Port gameplay separately.

![Procedural scene rendered in Blood](docs/renders/blood-engine.png)

[Scene source](examples/blood-engine.json) · [Rebuild a procedural scene](docs/lathe.md) · [MIT license](LICENSE)
