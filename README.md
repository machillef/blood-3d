# blood-3d

A 3D scene runtime and renderer for agents, written in [Blood](https://github.com/anomalyco/blood). A scene is one JSON file. The same 18 commands edit, check and draw it from the **command line** and over **MCP**, without a window.

> Personal experiment — no support or maintenance commitment; external PRs and issues are disabled.

![The little observatory](docs/renders/observatory.png)

<details><summary>The same scene from all sides (<code>blood-3d turnaround</code>)</summary>

![Four views](docs/renders/observatory-sheet.png)
</details>

## Build

Linux with a Vulkan driver, Blood 0.0.20, clang, the X11 development files, `curl` and `unzip`.

```bash
tools/build.sh          # build/blood-3d, with libwgpu_native.so beside it
tools/build.sh test     # unit tests, no graphics card needed
python3 -m unittest discover -s tests     # the built program from outside
python3 tools/bench.py  # the measurements below
```

- The first build downloads a pinned [wgpu-native](https://github.com/gfx-rs/wgpu-native) release and checks its SHA-256.
- `BLOOD_ENV=file` names a shell file that puts Blood and its C compiler in the environment. `BLOOD_MEMORY` changes the 6 GB cap on the compiler.
- `BLENDER=path` lets the tests find a Blender that is not on `PATH`. Tests that need Blender, Xvfb or a card say so when they skip.
- `B3D_SOFTWARE=1` draws with the software Vulkan driver, if one is installed.

## Use

```bash
blood-3d guide                                  # how scenes work, with an example
blood-3d open room.json --new
blood-3d add room.json --id ball --shape '{"kind":"sphere","radius":0.3}' --material '{"color":"#d04030"}'
blood-3d camera room.json --fit scene --azimuth 30
blood-3d validate room.json
blood-3d render room.json --out room.png
blood-3d COMMAND --help                         # every argument
```

As an MCP server, for any client that takes this form:

```json
{ "mcpServers": { "blood-3d": { "command": "/path/to/build/blood-3d", "args": ["mcp"] } } }
```

- **One core.** Both doors read the same command table and call the same function. The tests make the same edits through both and compare the scene files and pictures byte for byte.
- **Edits are all or nothing.** `edit` takes a list of changes. Every change answers with the problems it caused and the ones it fixed.
- **`validate`** finds broken numbers, missing or damaged GLB files, things that float, sink or run into each other, and a camera that sees nothing.
- **`step`** moves animation and simple motion by ticks of 1/60 second. The same scene and ticks give the same hash.
- **`inspect`** also reads a GLB file, and lists what in it will not be drawn.
- **`usage`** sums up the local usage log, described below.

[`docs/SKILL.md`](docs/SKILL.md) is a skill for agents. Copy it to `.claude/skills/blood-3d/SKILL.md` in a project that uses the program, or to where your agent looks for skills.

## Blender

```bash
blender -b robot.blend -P tools/blender_export.py -- robot.glb   # export once
blender robot.blend -P tools/blender_export.py                   # export after every save
blood-3d watch room.json --passes 16                             # draw again after every change
blood-3d view room.json                                          # look around in a window (X11)
```

`view` and `watch` reload when the scene or one of its GLB files changes. `blood-3d export` writes a posed scene back out as one GLB.

The showcase is made this way: [`model.py`](examples/observatory/model.py) builds every model in Blender, and [`scene.changes.json`](examples/observatory/scene.changes.json) places them.

```bash
blender -b --factory-startup -P examples/observatory/model.py
cd examples/observatory && rm observatory.json
blood-3d open observatory.json --new --name "The little observatory"
blood-3d edit observatory.json --changes @scene.changes.json
```

## Usage log

Each command adds one line to `$XDG_STATE_HOME/blood-3d/usage.jsonl` (by default `~/.local/state/blood-3d/usage.jsonl`), so that `blood-3d usage --days 7` can tell how agents use the program and which errors they meet. Nothing is sent anywhere.

```json
{"ts":1790000000000,"tool":"blood-3d","surface":"mcp","cmd":"render","ms":240,"ok":false,"err":"no_file"}
```

- That is all it holds: no arguments, paths, names or messages. A command that does not exist is logged as `unknown`.
- `BLOOD_3D_NO_LOG=1` turns it off. `BLOOD_3D_LOG_FILE=path` moves it.
- The folder is made with mode 0700 and the file with 0600. A log that cannot be written never fails a command.
- `watch` and `view` add one line, with the time to the first picture. A command that is killed adds none.
- The file is never shortened. Delete it whenever you like. `usage` reads the newest 16 MB of it.

## How it draws

Each picture is the average of many passes. Every pass moves the sun a little across its disc, picks one direction of the sky with its own shadow map, and shifts the camera by part of a pixel. That gives soft shadows, contact shade and clean edges from plain rasterising with 4x MSAA. One pass is the live view.

Measured with `tools/bench.py` on an Intel UHD Graphics 630, with the 165,000-triangle showcase:

| What | Median |
|---|---|
| Program | 2.4 MB |
| wgpu-native library | 9.3 MB |
| First picture on a machine (empty shader cache), 1 pass, whole process | 330 ms |
| 1280x720, 1 pass, whole process | 232 ms, 103 MB peak |
| 1280x720, 64 passes, whole process | 1334 ms, 134 MB peak |
| 1280x720, 128 passes, whole process | 2357 ms, 134 MB peak |
| 4 views of 640x480, 64 passes, whole process | 3080 ms, 137 MB peak |
| `validate`, whole process | 927 ms |
| 1280x720, 1 pass, in a running MCP session | 55 ms |
| 1280x720, 64 passes, in a running MCP session | 1093 ms |

## Limits

- Linux only. The window needs X11 or XWayland, and the program links to `libX11` even when it draws without a window.
- GLB only, with PNG or JPEG textures inside. Drawn: colour textures, vertex colours, skins and clips. Not drawn: normal, roughness and glow textures, shape keys, Draco and meshopt compression.
- Point lights cast no shadow.
- Hashes and scene files are exact. Pictures are the same on one card and driver, not across cards.
- `validate` compares boxes and rays, not exact surfaces, so mark intended contact with `allow`.

## Layout

| Path | What |
|---|---|
| `core/` | Package `b3d`: scenes, GLB, poses, checks, the shader, both doors. Pure Blood; the graphics card is a service it asks for. |
| `app/` | Package `b3d_app`: `main`, the window loop, and the C that talks to wgpu-native and X11. |
| `tests/`, `tools/`, `examples/` | Outside tests, build and measuring scripts, the showcase. |

All models, textures and pictures here are original. MIT license.
