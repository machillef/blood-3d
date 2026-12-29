# blood-3d

Blood 3D is a game engine for [Blood](https://github.com/anomalyco/blood).
Play in a browser and replay the same moves from a terminal.

The local MCP server lets Codex, Claude Code, Antigravity CLI or OpenCode v2 build scenes, check 3D models and playtest your game.

## Build

On Linux, install Blood 0.0.26, Git, Clang, LLD (`wasm-ld`), X11 development headers, `curl`, and `unzip`.

```sh
tools/build.sh
```

## Connect your agent

In your project:

```sh
/path/to/blood-3d/build/blood-3d install-mcp
```

Reconnect your agent and ask: “Playtest the opening of this game.”

Your agent gets every tool and runs with your permissions, so use it in projects you trust. Add `--read-only` for previews and checks only.

[![A procedural scene rendered in Blood](docs/renders/blood-engine.png)](examples/blood-engine.json)

[MCP setup](docs/mcp.md) · [Examples](docs/SKILL.md) · [Make a game](docs/games.md) · [Blood Studio](docs/studio.md) · [MIT](LICENSE)

Personal project. External PRs and issues are closed.
