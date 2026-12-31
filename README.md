# blood-3d

Blood 3D is a browser game engine written in [Blood](https://github.com/anomalyco/blood).
Write your game entirely in Blood, play it in a browser and replay the same moves from a terminal.
The engine supplies the JavaScript bindings for WebGL, Web Audio and browser input.

The built-in MCP server lets Codex, Claude Code, Antigravity CLI or OpenCode v2 build scenes, check 3D models, playtest your game and trace input.

## Install

On Linux x86-64 with glibc 2.38 or later (such as Ubuntu 24.04), X11 libraries and a Vulkan driver:

```sh
(cd "$(mktemp -d)" &&
  curl -fsSLO https://github.com/machillef/blood-3d/releases/latest/download/blood-3d-linux-x86_64.tar.gz &&
  tar xzf blood-3d-linux-x86_64.tar.gz &&
  mkdir -p ~/.local/share/blood-3d &&
  cp -r --remove-destination blood-3d/. ~/.local/share/blood-3d/)
```

Run the same command again to update, then reconnect your agent.
This is enough for models and scenes. To make a game or change the engine, build from source.

## Build from source

On Linux, install Blood 0.0.28, Git, Clang, LLD (`wasm-ld`), X11 development headers, `curl`, and `unzip`.

```sh
tools/build.sh
```

## Connect your agent

Once per computer, for the agents you use:

```sh
claude mcp add --scope user blood-3d -- ~/.local/share/blood-3d/blood-3d mcp
codex mcp add blood-3d -- ~/.local/share/blood-3d/blood-3d mcp
opencode mcp add --global blood-3d -- ~/.local/share/blood-3d/blood-3d mcp
```

Antigravity CLI needs `~/.local/share/blood-3d/blood-3d install-mcp --clients agy` in each project.
From source, use `/path/to/blood-3d/build/blood-3d` instead.

Reconnect your agent and ask: “Playtest the opening of this game.”

Your agent gets every tool and runs with your permissions, so use it in projects you trust. Add `--read-only` for previews and checks only.

[![A procedural scene rendered in Blood](docs/renders/blood-engine.png)](examples/blood-engine.json)

[MCP setup](docs/mcp.md) · [Examples](docs/SKILL.md) · [Make a game](docs/games.md) · [Bloodpose](https://github.com/machillef/bloodpose), a model viewer · [MIT](LICENSE)

Personal project. External PRs and issues are closed.
