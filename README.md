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

<a href="games/lamplighter"><img src="docs/renders/web-lamplighter.png" alt="Lamplighter in the browser" width="49%"></a>
<a href="games/sunstone"><img src="docs/renders/web-sunstone-3d.png" alt="Sunstone in the browser" width="49%"></a>

## Explore a scene

From the engine checkout:

- **Preview animations** in Blood Studio: `tools/blood-studio.sh examples/observatory`.
- **Inspect a model** or [check its textures and rig](docs/asset-audit.md) with the [CLI or MCP](docs/SKILL.md).
- **Play a trusted external game** with [guide, play and sequence](docs/SKILL.md#play-an-external-game).
- **Compare frames** with the [replay checks](docs/sequence.md) or explore [lighting and materials](docs/rendering.md).

For the native tools, add X11 development headers, `curl` and `unzip`.
Native rendering uses Vulkan. Build the CLI with `tools/build.sh`.

[Verification](docs/verification.md) · [MIT license](LICENSE) · Personal project. External PRs and issues are closed.
