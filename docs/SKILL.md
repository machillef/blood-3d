---
name: blood-3d
description: Inspect GLB models, check rigs and clips, edit or render a scene, and review replay frames using the blood-3d CLI or MCP.
---

# blood-3d

Choose the task below. Use MCP if connected, otherwise run `blood-3d COMMAND --help` for arguments. CLI file paths are positional. MCP uses `scene` for a model or scene and `report` for a replay.

For a local MCP server, set `command` to the absolute path of `build/blood-3d` and `args` to `["mcp"]`.

## Check a GLB

Start with the original `.glb`. No scene setup is required.

```sh
blood-3d inspect actor.glb
blood-3d audit actor.glb --preset unreal
blood-3d filmstrip actor.glb --clip Walk --frames 8 --out walk.png
```

Use an actual clip name from `inspect`. Open the sheet to judge the motion.
Choose `general`, `unreal` or `web` for `audit`. Check `pass` and findings.
Inspect unsupported features before re-export, then verify the actual import.
See [asset checks](asset-audit.md) for budgets, rigs and material limits.

## Edit or render a scene

Run `guide` for units and example changes. Use `inspect` on existing JSON or `open room.json --new` to create it. Batch edits are atomic. Preview with `--dry` before writing:

```sh
blood-3d edit room.json --changes @changes.json --dry
blood-3d edit room.json --changes @changes.json
blood-3d validate room.json
blood-3d render room.json --width 640 --height 360 --passes 1 --out preview.png
```

Use `on` for placement and `camera` with `fit` for framing. Check errors and warnings, then open the PNG. Use `turnaround` for other angles. `render --tick` seeks; `step` saves the new tick. Keep the JSON for procedural effects.

Drawing needs Vulkan on Linux. Check `stats.card` before increasing passes. See [rendering](rendering.md) for materials, lighting and motion. To keep rigs and write a manifest, use `export room.json --out room.glb --preset unreal` or `--preset three`.

## Check a replay

Run `blood-3d sequence path/to/report.json` on a capture from `tools/web-frame.mjs`. Check `errors` even on success. Inspect the flagged frames and verify input in the running game. See [sequence](sequence.md) for limits and [games](games.md) for building a fresh page.

On failure, read `error.code`, `error.says` and `error.hint`. The [local usage log](rendering.md#local-usage-log) records command names, timing and error codes. Disable it with `BLOOD_3D_NO_LOG=1`.
