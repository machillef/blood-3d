# 0.1.5

- Run `blood-3d audit model.glb --preset web` or call `audit` over MCP to check the original GLB before import. The new `source` report includes issue codes, locations and counts, even when the loader rejects the model.
- The `model` skill explains how to check `source.errors`, `source.partial` and `source.cut` separately from engine budgets. Tool arguments, scene audits and the meaning of `pass` are unchanged.
- The Linux CLI includes [Needle's glTF validator](https://github.com/needle-tools/blood-3d-formats/tree/743b8de1b84009b2f185819ad72fe412a41a4245). It works offline. No validator is added to the game runtime.
- Built with Blood 0.0.28.

To update the MCP server, install again and reconnect your agent. This leaves your game's pinned engine and source files unchanged.

[Install or update](https://github.com/machillef/blood-3d#install) · [MCP setup](https://github.com/machillef/blood-3d/blob/main/docs/mcp.md) · [Bloodpose](https://github.com/machillef/bloodpose)

Needs glibc 2.38 or later, X11 libraries and a Vulkan driver.
Your agent gets every tool and runs with your permissions, so use it in projects you trust.
Making a game still needs Blood, Clang and LLD.
