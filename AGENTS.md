# blood-3d

This hobby engine grows through browser games. Start games with `tools/new-game.sh --external`.
Keep their rules, models and expected outcomes in the game repository.

- Fetch `origin`, check `git status -sb` and `git rev-parse HEAD origin/main`, and fast-forward a clean primary `main` before starting a branch at `origin/main`.
- Change the engine for a reproducible game or Bloodpose need, a fix or a stable Blood upgrade. For a new package, example or command, name the consumer and get owner approval before changing the scope tests. Keep experiments outside the workspace.
- Keep logic in Blood and host bindings thin. CLI and MCP scene operations share one implementation and schema. Preserve headless replay.
- For playtesting and visual diagnostics, prefer the [Blood 3D MCP](docs/mcp.md) in a trusted external game. Call `guide` with `{"topic":"project"}`, then `play` when enabled. Use the project checks for in-tree examples, unavailable tools or gaps such as exact HUD geometry. Keep required CI.
- Use GitHub-hosted [verification](docs/verification.md), including a fresh external game. Keep local checks focused. Run heavy builds, software rendering and window tests on runners, without duplicating CI on the gaming desktop. Keep CI independent of downstream games. Missing scenarios, empty test selections and stale pages are gaps.
- Limit compute and disk. Reuse one checkout per task and add a worktree only for parallel writers: Blood keeps a store of about 100–450 MB per workspace path, outside the checkout. Build one `B3D_TARGET`, and give a throwaway workspace its own `BLOOD_DB` in the same temporary directory. Once work is merged, propose removing its worktree and preview `blood cache prune --max-gb 4 --dry-run`. Ask before deleting.
- Review visuals on Ultra. Keep lower presets for explicit comparisons. Use build machines for correctness checks; measure FPS on the target gaming desktop with verified hardware and no competing game.
- For each Blood release, update the engine and quality workspace together. Verify a downstream upgrade with the matching engine commit, compiler and lock before moving its pin.

## Public repository

Use a GitHub noreply email. Exclude credentials, personal paths, machine names, LAN addresses, private notes, agent directories and temporary renders. Use small original or documented redistributable fixtures; record third-party credits in `CREDITS.md`. Use GitHub-hosted runners and avoid `pull_request_target`.
