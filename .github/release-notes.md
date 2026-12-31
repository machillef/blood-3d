# 0.1.4

- The CLI and MCP server now compute replay fingerprints from the actions in the report. A live turn records the full input history, including earlier turns. Tool names and arguments are unchanged.
- The starter game supports touch controls. The browser engine, build tools and tests now share more code in Blood, including animation sampling and rendering.
- Blood Studio has moved to [Bloodpose](https://github.com/machillef/bloodpose). This release ships the Linux CLI and its built-in MCP server. Download the model viewer separately.
- Built with Blood 0.0.28.

To update the MCP server, install again and reconnect your agent. This leaves your game's pinned engine and source files unchanged.

[Install or update](https://github.com/machillef/blood-3d#install) · [MCP setup](https://github.com/machillef/blood-3d/blob/main/docs/mcp.md) · [Bloodpose](https://github.com/machillef/bloodpose)

Needs glibc 2.38 or later, X11 libraries and a Vulkan driver.
Your agent gets every tool and runs with your permissions, so use it in projects you trust.
Making a game still needs Blood, Clang and LLD.
