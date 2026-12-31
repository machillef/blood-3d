# 0.1.3

- `save` keeps the original GLB when you copy a scene to another folder through the CLI or MCP. Earlier versions could write an empty path or silently load a different model with the same name. Recreate affected copies from the original scene.
- `play` can explore controls, trace how a game handles input and replay a turn with different timing. Browser actions now support right clicks, scrolling, Home and End.
- `sequence` can compare game state across replays and check joint motion and foot contact.
- `blend_clip_time` lets you seek the second animation independently of the first.
- Built with Blood 0.0.28.

To update, install again and reconnect your agent. The scene fix needs no change to a game's pinned engine.

[Install or update](https://github.com/machillef/blood-3d#install) · [MCP setup](https://github.com/machillef/blood-3d/blob/main/docs/mcp.md) · [Studio](https://github.com/machillef/blood-3d/blob/main/docs/studio.md)

Needs glibc 2.38 or later, X11 libraries and a Vulkan driver. Studio needs a WebGL2 browser.
Your agent gets every tool and runs with your permissions, so use it in projects you trust.
Making a game still needs Blood, Clang and LLD.
