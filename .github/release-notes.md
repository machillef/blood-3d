# 0.1.2

- Your agent can keep a game open between calls: it plays, looks, decides and goes on.
- It can go back to any moment of a game, also after a code change, and see whether the past is still the same.
- Play together: the game opens in a window, you play, and the agent sees your screen and your keys. It can go back into your own game to find a fault.
- One MCP server for all your games. `blood-3d upgrade` moves a game to the newest engine and goes back if its tests fail.
- The MCP server lists 16 tools instead of 23. `edit` makes every scene change.
- Built with Blood 0.0.28.

To update, install again and reconnect your agent. Playing together needs a desktop and a game on this engine.

[Install or update](https://github.com/machillef/blood-3d#install) · [MCP setup](https://github.com/machillef/blood-3d/blob/main/docs/mcp.md) · [Studio](https://github.com/machillef/blood-3d/blob/main/docs/studio.md)

Needs glibc 2.38 or later, X11 libraries and a Vulkan driver. Studio needs a WebGL2 browser.
Your agent gets every tool and runs with your permissions, so use it in projects you trust.
Making a game still needs Blood, Clang and LLD.
