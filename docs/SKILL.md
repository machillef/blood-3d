---
name: blood-3d
description: Build and playtest Blood 3D browser games, inspect GLB rigs and clips, edit scenes and review replays using the CLI or MCP.
---

# blood-3d

Choose the task below. Use MCP if connected, otherwise run `blood-3d COMMAND --help` for arguments. CLI file paths are positional. MCP uses `scene` for a model or scene and `report` for a replay.

For game work, first call `guide` with `{"topic":"project"}`. If `playEnabled`
is false, follow `start` and `missing`.

## Connect a client

Run `blood-3d install-mcp` in the project ([setup](mcp.md)). A server installed
with `--read-only` has no writing tools and no `play`. Clients supporting
[MCP Skills](https://modelcontextprotocol.io/extensions/skills/overview)
discover these workflows when they connect:

| OpenCode skill | Try asking |
| --- | --- |
| `blood-3d:game` | Play the opening, check the first action and replay it after a fix. |
| `blood-3d:model` | Check this GLB for web import and show its walk cycle. |
| `blood-3d:scene` | Preview a scene edit and check the result before exporting. |

Selection depends on the client. Each skill is a self-contained Markdown
resource, for example `skill://blood-3d/game/SKILL.md`. The server publishes
file sizes and SHA-256 digests. It never loads instructions from the current
directory. Clients with only tool support can start with `guide` and use
the examples below.

## Play an external game

Start with `guide` and `{"topic":"project"}` in the game root. Inspect its referenced
GLBs for clip lists, read the game rules and choose a small test. Discovery lists
literal test names in `game/rules/*_tests.blood` and top-level `game/*.keys`.
The scene's selected clip can be empty even when the GLB has animations.

`play` runs the project's own code: its engine, build tools and tests. In a
Git checkout `engine` must match the staged gitlink. The reported revision
identifies HEAD; local changes can still affect the build. A copied
workspace without Git has no revision field. Discovery checks file layout
and version markers; `play` checks the compiler and frozen offline lock.
See [what it needs](mcp.md#what-play-needs). To play the generated game
from `new-game.sh --external` in a terminal:

```sh
./build.sh restore
./build.sh cli
build/blood-3d play --keys '60 a, 125 w, 125 d, 125 s' --at 0,60,185,310,435 --inspect hero
```

Over MCP, send the following `tools/call` parameters separately. This route is for
the generated game. Other games define their own inputs and outcomes.

```json
[
  {"name":"guide","arguments":{"topic":"project"}},
  {"name":"play","arguments":{"test":"standing still loses"}},
  {"name":"play","arguments":{"keys":"60 a, 125 w, 125 d, 125 s","at":[0,60,185,310,435],"inspect":"hero"}},
  {"name":"play","arguments":{"actions":[{"key":"a","ticks":60},{"key":"w","ticks":125},{"key":"d","ticks":125},{"key":"s","ticks":125},{"click":"Play again","ticks":1}]}}
]
```

Require four gems and `won` at 435, then `play` with zero gems on restart.
Read `status` for tests: an empty selection is inconclusive.

Without `live`, every browser call starts afresh, repacks current assets or rebuilds stale
compiled inputs offline and writes `build/play-*/report.json` and PNGs.
Use `actions:[{"ticks":1}]` to discover visible buttons, then replay the
entire prefix with an additional action. Real browser events use a manually
advanced 60 Hz clock. `move` and `pointer` take CSS `[x,y]` (hover and left
click); `key` holds one lowercase letter, digit, arrow key, Space, Escape,
Tab or Enter for the step. A target or click alone cannot verify an outcome.
Check `frames[].game` and the displayed result. `keys` and `script` inject
deterministic input, so they cannot validate page event routing.

Over MCP, `"live":true` keeps the game open between calls, so you can look,
decide and play on:

```json
[
  {"name":"play","arguments":{"live":true,"actions":[{"key":"a","ticks":60}]}},
  {"name":"play","arguments":{"live":true,"actions":[{"key":"w","ticks":125}]}},
  {"name":"play","arguments":{"live":true,"from":60,"actions":[{"key":"d","ticks":30}]}}
]
```

Each answer holds the last picture. The third call builds the current code,
repeats the first 60 ticks of input and tries something else from there. Use it
after a fix to return to the moment before a fault. `live.same` is false if the
game no longer stands as it did at that tick. `from` 0 starts over. A call that
fails drops only its own input. The game closes with a browser `play` without
`live`, with the server, or after an hour.

To play together, ask the user and send `{"live":true,"share":true}`. The game
opens in a window with sound and runs at its own speed. Send the same again to
see their picture and `live.player`, their recent keys and clicks, while they
play on. A live call with actions takes over: the window then ignores the
player until the next `share`. Every key and pointer move is recorded with its
tick, so when the user reports a fault, go back with `from` and step through it.
With `share`, `from` hands the game over at that tick. If the user closes the
window, the input since the last look is lost. This needs a desktop.

Pass the returned `sequence` object unchanged as arguments to `sequence`,
optionally adding `preview` with a captured tick, or game-specific `actors`
limits. Confirm `errors`, review the first finding and neighboring ticks,
then repeat the same input after a fix. `measured` makes no claim about game
correctness. A sparse sample can miss a one-tick defect. For longer work,
select short windows. A play call has a 180-second process deadline; after a
failure discard any partial capture. Keep only the run directories you need.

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

Run `blood-3d sequence path/to/report.json` on a capture from `blood-3d capture`. Check `errors` even on success. Inspect the flagged frames and verify input in the running game. See [sequence](sequence.md) for limits and [games](games.md) for building a fresh page.

On failure, read `error.code`, `error.says` and `error.hint`. The [local usage log](rendering.md#local-usage-log) records command names, timing and error codes. Disable it with `BLOOD_3D_NO_LOG=1`.
