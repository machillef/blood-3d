# blood-3d

A hobby engine for making browser games in [Blood](https://github.com/anomalyco/blood).
Write the rules once, play in a browser and replay the same moves from a terminal.

[![A procedural scene rendered in Blood](docs/renders/blood-engine.png)](examples/blood-engine.json)

## Build

On Linux, install Blood 0.0.26, Git, Clang and LLD (`wasm-ld`).
From this checkout, create a game in an empty directory:

```sh
tools/new-game.sh --external ../moonrunner moonrunner "Moon Runner"
cd ../moonrunner
./build.sh test
./build.sh web
```

Open `dist/moonrunner.html` offline. Collect four gems before the hunter catches you.
Move with WASD or the arrow keys. Press R to restart.

The [game guide](docs/games.md) shows how to change the rules, replay a win
and check what appeared on screen.

## Connect a coding agent

The local MCP server includes three skills: **game**, **model** and **scene**.
They travel with the executable. No agent files need to be copied into a game.

On Linux, add X11 development headers, `curl` and `unzip` to the build
requirements above. In the engine checkout, for example with OpenCode:

```sh
tools/build.sh
opencode mcp add blood-3d -- "$(pwd -P)/build/blood-3d" mcp
```

Open this folder in OpenCode and try “Inspect `examples/blood-engine.json`.”
For other clients or to **enable playtesting in a trusted game**, see
[MCP setup](docs/SKILL.md#connect-a-client). Game execution is off by default.

<a href="games/lamplighter"><img src="docs/renders/web-lamplighter.png" alt="Lamplighter in the browser" width="49%"></a>
<a href="games/sunstone"><img src="docs/renders/web-sunstone-3d.png" alt="Sunstone in the browser" width="49%"></a>

## Open Blood Studio

On Linux, use a WebGL2 browser and the [build tools above](#build).
From the engine checkout, open the sample models:

```sh
tools/blood-studio.sh --port 0 --app examples/observatory
```

The first launch builds Studio. Select a model in the library, drag in a
`.glb` file or replace `examples/observatory` with your own folder.
Use `--browser` instead of `--app` to open a browser tab.

To add **Blood Studio** to your application menu, run this once and keep
the checkout in place:

```sh
tools/blood-studio.sh --install-desktop
```

**Already have the standalone Linux bundle?** Extract it to a permanent
folder. From that folder, run `./blood-studio --app` to open Studio or
`./blood-studio --install-desktop` to add the menu entry. The bundle includes
Blood and F3D. See the [Studio guide](docs/studio.md) for animation controls,
recorded actions and [F3D setup from source](docs/studio.md#compare-with-f3d).

## Explore a scene

- **Inspect a model** or [check its textures and rig](docs/asset-audit.md) with the [CLI or MCP](docs/SKILL.md).
- **Play a trusted external game** with [guide, play and sequence](docs/SKILL.md#play-an-external-game).
- **Compare frames** with the [replay checks](docs/sequence.md) or explore [lighting and materials](docs/rendering.md).

Native rendering uses Vulkan. The [MCP setup](#connect-a-coding-agent)
also builds the CLI.

[Verification](docs/verification.md) · [MIT license](LICENSE) · Personal project. External PRs and issues are closed.
