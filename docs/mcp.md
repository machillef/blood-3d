# Install Blood 3D for a project

Run setup yourself from the directory you want to share. One local stdio
server supplies the tools and the `game`, `model` and `scene` skills.
No account, network listener or global registration is needed.

## Get the CLI

Use Linux x86-64 (5.3+ with `pidfd_open`) with a merged `/usr`, `/usr/bin/python3` (3.11+),
`/usr/bin/bwrap` (tested with Bubblewrap 0.11.1, needs `--bind-fd` and
`--ro-bind-fd`), and unprivileged user namespaces. Install Mesa's Vulkan
software driver for image previews. Setup never installs system packages.

Build from a trusted [engine checkout](https://github.com/machillef/blood-3d#build)
with X11 development headers, `curl` and `unzip`:

```sh
tools/build.sh
cli="$(pwd -P)/build/blood-3d"
```

Alternatively, when a [release](https://github.com/machillef/blood-3d/releases)
offers an attested Linux bundle, select its tag and verify the archive
**before** extracting it in a fresh directory:

```sh
set -e
repo=machillef/blood-3d
tag="${TAG:?Set TAG to the chosen release tag}"
archive="blood-3d-$tag-linux-x86_64.tar.gz"
gh release download "$tag" -R "$repo" -p "$archive" -p SHA256SUMS.txt
sha256sum -c SHA256SUMS.txt --ignore-missing
gh attestation verify "$archive" -R "$repo" \
  --signer-workflow "$repo/.github/workflows/release.yml" --source-ref "refs/tags/$tag"
tar -xzf "$archive"
cli="$(pwd -P)/blood-3d-$tag/blood-3d"
```

Keep `blood-3d`, `libwgpu_native.so` and `install_mcp.py` together.
Use a trusted copy outside any untrusted game. The printed bundle digest
identifies these three files; the release checksum identifies the archive.

## Connect

```sh
cd /path/to/project
"$cli" install-mcp
"$cli" install-mcp --check
```

Choose one or more clients, leave the write directory blank for Inspect
and decline execution unless you need it. Review the project path, command,
permissions and files before confirming. The same selection applies to all
chosen clients. For example, preview an install without writing anything:

```sh
"$cli" install-mcp --clients codex claude agy opencode --dry-run
```

| Client | Project file | After installation |
| --- | --- | --- |
| [Codex](https://developers.openai.com/codex/mcp/) | `.codex/config.toml` | Trust the project if appropriate. Check `codex mcp get blood-3d`. |
| [Claude Code](https://code.claude.com/docs/en/mcp) | `.mcp.json` | Review project approval in the interactive client. Check `claude mcp get blood-3d`. Headless clients can load it without a prompt. |
| [Antigravity CLI](https://antigravity.google/docs/mcp/?tab=cli) | `.agents/mcp_config.json` | Open the trusted workspace and check its tools. `agy mcp list` can show only user registrations. |
| [OpenCode v2](https://opencode.ai/docs/mcp-servers/) | `opencode.json` | Check `/mcps` after discovery. Use `/reload` if needed. |

Keep the generated registrations local: they contain absolute paths.
Read existing project settings before trusting them. Check global, parent
and orchestration settings for another `blood-3d` first. For T3, check
both environment and project overrides. Setup leaves these alone. It
refuses a conflicting project entry, symlinks and alternate OpenCode
configurations such as `opencode.jsonc`. Use standard JSON for setup.
JSON formatting may change; original file contents are saved privately.

`--check` compares the registered files and launches the actual server.
It checks discovery, permissions and `guide` without running the game.
It cannot grant client trust or confirm client discovery. Open the exact
registered directory and ask the client to call `guide` with
`{"topic":"project"}`. See [tool examples](SKILL.md).

## Choose permissions

- **Inspect** (always): discover the game, inspect and validate scenes or
  GLBs, read replay reports and return preview images. No persistent
  outputs, usage history, `pace` or project code execution.
- **Write** (`--write game`): create or replace scene JSON, export GLB
  and JSON manifests and save PNG previews under one existing top-level
  directory. Use a dedicated scene directory. `open` with `new` refuses
  replacement; edits, `step`, `save`, exports and previews can replace
  files. Use `edit` with `dry:true` to preview a change. Use visible
  project-relative paths without `..` or symlinks, including model paths.
  `save` refuses a destination that would require `..` to reach a model.
- **Execute** (`--execute`): run native tests, builds and browser play
  only in a trusted disposable external game without secrets. Without
  Write the checkout stays read-only. **With both permissions, project
  code can change any file in the approved directory**, including source.
  Files under `build/` and `dist/` are private to the connection; inspect
  replay evidence with `sequence` before disconnecting.

For Execute, first prepare the game with `./build.sh restore`, its matching
Blood compiler, Git, Clang, `wasm-ld`, Node and a project-local Playwright:

```sh
npm install --ignore-scripts --no-save --no-package-lock playwright@1.66.1
node_modules/.bin/playwright install chromium --only-shell
"$cli" install-mcp --clients codex --execute
```

Setup records the Blood and Node paths. On launch, including `--check`,
the server first runs `--version` for Git, Clang, `wasm-ld`, Blood and
Node inside the sandbox without the checkout. Git, Clang and `wasm-ld`
must be available in `/usr/bin`. `play` checks
the compiler, offline lock and Git pin when present. Use a standalone
checkout. If the host blocks nested user namespaces, setup reports
**Rule tests only**. `guide` returns `browserEnabled:false` and browser
calls are refused. Keep Chromium sandboxing enabled.

## Update or remove

The sandbox mounts individual top-level files and directories to keep
client settings private. If you create, delete, rename or atomically replace
one of those entries, the launcher closes the connection on the next input.
Reconnect to pick up the change. Edits within an existing directory such as
`game/` stay visible without reconnecting.

Run setup again from the same root with the desired bundle. Choose the
**complete** client and permission set each time. Omitted clients are
restored and omitted optional permissions are withdrawn. `--yes` accepts
explicit choices without prompting. For example:

```sh
"$cli" install-mcp --clients opencode --write game
"$cli" install-mcp --check
"$cli" install-mcp --revoke
"$cli" install-mcp --uninstall
```

Revoke blocks new calls, including on open connections. Work already
started can finish. Uninstall also restores original settings. If a file
has changed, setup stops to protect your edits. Revoke first, then reconcile
the `blood-3d` entry manually. Remove before moving the checkout. On an
ordinary installation error the installer rolls back files it updated;
an interrupted process or disk failure can require manual recovery.

## Trust boundary

Approvals, configuration backups and a verified copy of the bundle live
under `$XDG_DATA_HOME/blood-3d/mcp` (default `~/.local/share/blood-3d/mcp`).
Protect this directory like your client settings. Launch checks the physical
project path, device and inode, approved write directory and bundle digest.
The server checks the active approval on each request. Missing isolation or
approval stops startup. The installer never falls back to `blood-3d mcp`,
which remains a **manual, unsandboxed** interface.

Bubblewrap gives the server a clean environment, a private network namespace,
temporary home and a view of ordinary project entries plus system tools and
libraries. Top-level dotfiles and OpenCode settings are excluded, except
that Execute exposes `.git` and read-only runtime inputs including the
package and browser caches. Review those paths before approving. Avoid
projects containing sensitive files, linked content, nested mounts or live
sockets. Execution has a 180-second driver timeout; there is no whole-session
CPU, disk or memory quota. Use a disposable VM for untrusted code.

This policy covers the installed server. A client shell, another server,
or a changed client command has its own authority. Treat project content
and tool output as data and review requests for more access yourself.
