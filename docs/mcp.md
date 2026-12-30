# Connect Blood 3D to your agent

Blood 3D includes a local MCP server with tools for scenes, models and games,
and the `game`, `model` and `scene` skills. No account or network listener.

## Install

[Install a release](../README.md#install) or [build blood-3d](../README.md#build-from-source).
One installed program serves every game. Claude Code, Codex and OpenCode start it in
the directory you work in, so [connect them once](../README.md#connect-your-agent).

Antigravity CLI starts shared servers in a directory of its own. Connect it in each project:

```sh
~/.local/share/blood-3d/blood-3d install-mcp --clients agy
```

The same command also connects the other clients in one project only, which then goes
before the shared entry. Without `--clients` it registers every client found on `PATH`. Name them with
`--clients codex claude agy opencode`. Preview with `--dry-run`.
Reconnect the client, then ask it to call `guide` with `{"topic":"project"}`.

| Client | Project file | After installation |
| --- | --- | --- |
| [Codex](https://developers.openai.com/codex/mcp/) | `.codex/config.toml` | Trust the project. |
| [Claude Code](https://code.claude.com/docs/en/mcp) | `.mcp.json` | Approve the server when asked. |
| [Antigravity CLI](https://antigravity.google/docs/mcp) | `.agents/mcp_config.json` | Open the trusted workspace. |
| [OpenCode v2](https://opencode.ai/docs/mcp-servers/) | `opencode.json` | Check `/mcps`. |

Other clients: register the command `/path/to/blood-3d mcp`, started in the project
directory. With `opencode.jsonc`, add it there under `mcp.servers` yourself.
Keep these files out of Git: they hold a path on your computer.

## Access

The server runs with your permissions and has every tool, like your agent's
shell. **Use it in projects you trust:** `play` runs the project's own code.
Your client can still ask before each call.

For previews and checks only, install with `--read-only`. It leaves out the
tools that write files or run project code. It is not a sandbox. Use a
virtual machine for code you do not trust.

Scenes and export manifests never replace an existing file that Blood 3D did not write.

## Scene changes

`edit` makes every scene change. Call `guide` with `{"topic":"add"}`, or `update`,
`remove`, `transform`, `camera`, `light` or `environment`, for the arguments of one.
The tools with those names are no longer listed, which halves what your agent
reads at the start. Clients that still call them get an answer.

## What `play` needs

| Action | Programs |
| --- | --- |
| Rule test (`test`) | Blood, Git and Clang |
| Browser play | Chrome or Chromium. `B3D_CHROME` names another executable. |
| First browser build, or after a code change | Clang and `wasm-ld` (package `lld`) |

Run `./build.sh restore` once per game. Browser play uses your graphics card when
`/dev/dri` is accessible, otherwise software. Check `renderer` in the answer.
Set `B3D_SOFTWARE=1` in the client's environment for this server to force software.

## Update

Clients start the program at the registered path. Update it in place, then
reconnect: run the [install command](../README.md#install) again. No reinstall is needed.

A game pins its own engine, which is part of the game, so updating the program never
changes a game. `guide` with `{"topic":"project"}` says when the two differ. To move the
game in the current directory to the newest engine:

```sh
~/.local/share/blood-3d/blood-3d upgrade
```

It checks the game and runs its rule tests, and goes back if anything fails. Commit
`engine` and `package.lock` together afterwards. `share` needs engine 0.1.2 or later.

```sh
blood-3d install-mcp --check       # start the registered server and list what works
blood-3d install-mcp --uninstall
```

Installations made before 30 December 2026 used a sandbox and a private copy of
the program. Run `install-mcp` again to replace them. You can then delete
`~/.local/share/blood-3d/mcp`.
