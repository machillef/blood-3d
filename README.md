# blood-3d

Blood 3D is a game engine for [Blood](https://github.com/anomalyco/blood).
Play in a browser and replay the same moves from a terminal.

The local MCP server lets Codex, Claude Code, Antigravity CLI, or OpenCode v2 inspect scenes and preview 3D models.

## Build

On Linux, install Blood 0.0.26, Git, Clang, LLD (`wasm-ld`), X11 development headers, `curl`, and `unzip`.
For MCP, check the [Python and Bubblewrap requirements](docs/mcp.md#get-the-cli).

From the root of a trusted Blood 3D checkout:

```sh
tools/build.sh
build/blood-3d install-mcp
build/blood-3d install-mcp --check
```

Choose your client and permissions during setup. Keep generated settings local.

- **Inspect** (default): read-only.
- **Write**: create or replace scenes and exports in one directory.
- **Execute**: run tests and builds in a trusted, disposable game project.

Open the same folder in your client and ask: “Inspect `examples/blood-engine.json`.”

[![A procedural scene rendered in Blood](docs/renders/blood-engine.png)](examples/blood-engine.json)

[MCP setup](docs/mcp.md) · [Examples](docs/SKILL.md) · [Make a game](docs/games.md) · [Blood Studio](docs/studio.md) · [MIT](LICENSE)

Personal project. External PRs and issues are closed.
