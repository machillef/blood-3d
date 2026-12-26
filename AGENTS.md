# blood-3d Agent Instructions

## Project Goal

Build a clean, reusable, agent-native 3D scene runtime and renderer in Blood with **both MCP and CLI on one shared core**.

## Sync with Latest Main (Required)

- Before auditing, planning, or starting work in this repository, always run `git fetch origin` and check `git status -sb` / `git rev-parse HEAD origin/main`.
- Ensure your local `main` is fast-forwarded to `origin/main` (and any new feature branch starts from the latest `origin/main`) before reading code or running tests, so work never runs against stale commits or an outdated toolchain lock.

## Architecture Rules

- Keep product logic in Blood; keep any C/FFI surface (`wgpu-native`, windowing, PNG/image encoding) as thin, well-isolated wrappers.
- Expose **both MCP and CLI** over the exact same Blood core operations and schema — never duplicate behavior between CLI and MCP.
- Every scene mutation and render check must be reproducible and scriptable headlessly so tests and visual audits run without a human in the loop.
- Keep tests fast, deterministic, and verifiable by rerunning from a clean checkout.

## Arcane verification

Use `tools/verify --fast` while iterating and `tools/verify --pre-pr` before
opening a PR. Set `--base REF` for a different target. Check the plan with
`tools/verify --audit`. Match each requested outcome to an assertion, even if
the plan reports no gaps. For player-visible changes inspect the saved frames
from `tools/verify --visual` or the equivalent pre-PR run. See
[verification](docs/verification.md) for prerequisites and evidence.

For changes to tower purchases, pricing, or the input path, follow
[the Arcane checks](games/arcane/verification.md). Keep the purchase model and the
real `Courtyard.build` replay in the existing workspace test run.

## Public Repository Hygiene (Strict)

This is a **public** GitHub repository:
- **Never commit** personal emails, usernames/home paths, LAN IPs, private hostnames, secrets, API tokens, or private notes.
- Keep repo-local `git config user.email` set to a GitHub noreply address (`13318164+machillef@users.noreply.github.com`).
- Commit **only** original, procedural, or clearly documented CC0/redistributable test assets (document any third-party CC0 credits in `CREDITS.md`). Keep binary test fixtures small.
- Never add self-hosted GitHub Actions runners or unsafe `pull_request_target` workflows.
- Never commit `.claude/`, `.agents/`, scratchpads, or temporary renders.
