# Arcane purchases

Run from the workspace root. The existing PR checks (`tools/build.sh check` and
`tools/build.sh test`) include the rules package. For a focused run:

```sh
tools/build.sh test -k 'tower purchases' games/arcane/rules/
```

Require an executed, passing test. [The test](rules/purchase_tests.blood) uses
Blood's test-only `verify` package. From empty pads 0 and 1, try building a
level-one Arcane tower on either pad, including repeated attempts. Start with
59, 60, 61, 119 or 120 gold. A purchase spends 60 exactly once. Rejection
preserves the balance and both towers. Every purchase queues one build sound;
rejection may give other feedback.

`explore` checks conservation over the finite ledger. `conform` replays each
edge from a shortest prefix against [Courtyard.build](rules/courtyard.blood)
and compares the result, gold and both pads' kind, level and spending. Both
require `Proved`. The five graphs have 23 states and 46 edges in total.
The reset covers the purchase state. No claim covers other histories of hidden
state, other tower types, upgrades, sales, income, saves, rendering or audio playback.

When the rule or [price table](rules/tables.blood) changes, review the independent
price, budgets, observation and state counts together. In a disposable checkout,
double the debit in `Courtyard.build` and confirm a conformance failure at 60.
Removing the occupied-pad guard must fail at 120. Restore and rerun. A compile
error or missing fixture does not demonstrate either failure.

For input or visible gameplay changes, also run the browser scenario with Node,
Playwright and Chromium as described in the [build instructions](../../README.md):

```sh
tools/build-web.sh arcane_web games/arcane/scene.json arcane "Arcane Courtyard"
node tests/verify_web.mjs dist/arcane.html build/web-verify arcane
```

Use a fresh offline build (`B3D_DIR_ONLY` unset). Inspect the reported game
state and screenshots in `build/web-verify/`. This exercises the WebAssembly
game through the HUD and mouse, separately from the headless purchase check.
