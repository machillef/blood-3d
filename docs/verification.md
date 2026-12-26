# Checking a change

Start with one observable outcome per requested behavior. For example, selling a
basic Arcane tower should show the correct refund, pay it once and clear the pad.
Record which test actually checks each outcome in the PR. Flag any remaining gap.

Run from a Git checkout with the [build dependencies](../README.md#build):

| Command | What it does |
| --- | --- |
| `tools/verify --audit` | Print the diff and proposed coverage. No builds or test execution. |
| `tools/verify --fast` | Check the workspace and run Blood tests reaching edited Blood files, with the compiler's incremental store. With no target file, use Arcane rules for Arcane-only changes, otherwise the workspace. |
| `tools/verify --visual` | Build a fresh offline Arcane page and play the refund, lane and live scenarios in Chromium. |
| `tools/verify --pre-pr` | Run the full Blood suite with fresh verdicts, check for uncovered Blood files, test the runner, and run affected native and browser integrations. |

The full Arcane browser run also checks combat, input and audio. The base defaults to `origin/main`. Use `--base REF` for another target.
Selection includes committed, staged, unstaged, deleted and non-ignored new
files. Renames count on both paths. Run before merging: after a merge use the
old base explicitly. The PR workflow displays an advisory plan in its summary.
The required checks remain Blood check and test. No CI browser run is implied.

For browser checks, install Playwright for Node and its Chromium. `B3D_CHROME`
can point to another compatible executable. `B3D_HEADED=1` uses a display.
The main browser harness uses SwiftShader; verify the actual renderer in
`arcane.json`. Software rendering cannot certify performance or driver behavior.
Set `BLOOD_WASM_LD` if the linker is outside PATH. Use `B3D_SOFTWARE=1` for
software Vulkan in the native integration tests. Keep the working tree stable
and use a separate checkout for concurrent builds.

## Scope and evidence

- A changed game's scenario runs for that game. Changes to shared rules, host,
  packing or the browser runner select all registered browser scenarios. Native
  code selects the native build and integration tests. Unknown paths widen the
  selection. Register a new game in `tools/verify` and `tests/verify_web.mjs`.
- A gap means an assertion needs review, even when all commands pass. Test-file
  changes and compiler reachability are hints. They cannot establish that a new
  feature works. Inspect `review_expectations` for weakened assertions, skipped cases, changed
  baselines, dependencies outside Blood and missing scenarios. With more than
  ten edited Blood sources the runner defers per-file inspection to review.
- Each run writes `build/verify/<run>/report.json` with input digest, revision,
  selected checks, timings, logs and any gaps. The `reproduce` command pins the
  comparison base. Browser runs build into an empty
  temporary directory, hash the HTML and retain captures after removing the
  bundle. `B3D_DIR_ONLY` from the calling shell is overridden. Reproduce by
  rerunning the top-level command on the same sources and toolchain.
- A failed command, stale input, or incomplete required test run exits nonzero.
  `review` is advisory: read the gaps and skips. A pass covers only that mode.
  If a fast selection has no reaching tests, it falls back to the workspace.
  Run the appropriate integration
  check and document the missing coverage. Never accept a stored report as a
  new run or update a visual reference just to pass.

See [Arcane](../games/arcane/verification.md) for the first game-specific checks.
