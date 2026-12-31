# 0.1.6

- Load embedded Meshopt (`EXT_meshopt_compression` or `KHR_meshopt_compression`) and Draco 2.2 triangle meshes (`KHR_draco_mesh_compression`) in the CLI, MCP, native games and WebAssembly games. Packed HTML keeps the compressed GLBs and decodes them offline with [Needle's decoders](https://github.com/needle-tools/blood-3d-formats/tree/743b8de1b84009b2f185819ad72fe412a41a4245).
- Check a file with `blood-3d inspect model.glb` and `blood-3d audit model.glb --preset web`. Source validation, decoding and engine budgets are separate checks. Compare motion and shading with the original before replacing any asset.
- Optional external streams can use embedded fallback data. Required external streams and damaged embedded streams fail to load. See [decoding limits](https://github.com/machillef/blood-3d/blob/v0.1.6/docs/asset-audit.md#compressed-geometry), including conservative memory checks for some Draco streams. Morph targets remain unsupported.
- Both decoders add code even to games using plain GLBs. Check the final bundle size and startup time. Include `build/CREDITS.md` with native builds; the packer includes the notices in both HTML outputs.
- Built with Blood 0.0.28.

To update the MCP server, install again and reconnect your agent. To use the decoders in a game, update its pinned engine and lockfile together, then rebuild the native game and the web page.

[Install or update](https://github.com/machillef/blood-3d#install) · [MCP setup](https://github.com/machillef/blood-3d/blob/main/docs/mcp.md) · [Bloodpose](https://github.com/machillef/bloodpose)

Needs glibc 2.38 or later, X11 libraries and a Vulkan driver.
Your agent gets every tool and runs with your permissions, so use it in projects you trust.
Making a game still needs Blood, Clang and LLD.
