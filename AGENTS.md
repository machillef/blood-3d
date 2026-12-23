# blood-3d Agent Instructions

## Project Goal

Build a clean, reusable, agent-native 3D scene runtime and renderer in Blood with **both MCP and CLI on one shared core**.

## Architecture Rules

- Keep product logic in Blood; keep any C/FFI surface (`wgpu-native`, windowing, PNG/image encoding) as thin, well-isolated wrappers.
- Expose **both MCP and CLI** over the exact same Blood core operations and schema — never duplicate behavior between CLI and MCP.
- Every scene mutation and render check must be reproducible and scriptable headlessly so tests and visual audits run without a human in the loop.
- Keep tests fast, deterministic, and verifiable by rerunning from a clean checkout.

## Public Repository Hygiene (Strict)

This is a **public** GitHub repository:
- **Never commit** personal emails, usernames/home paths, LAN IPs, private hostnames, secrets, API tokens, or private notes.
- Keep repo-local `git config user.email` set to a GitHub noreply address (`13318164+machillef@users.noreply.github.com`).
- Commit **only** original, procedural, or clearly documented CC0/redistributable test assets (document any third-party CC0 credits in `CREDITS.md`). Keep binary test fixtures small.
- Never add self-hosted GitHub Actions runners or unsafe `pull_request_target` workflows.
- Never commit `.claude/`, `.agents/`, scratchpads, or temporary renders.
