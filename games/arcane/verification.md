# Arcane purchases and visual checks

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

For input or visible gameplay changes, run `tools/verify --visual` from the
workspace root ([setup and outputs](../../docs/verification.md)). To run the
underlying browser scenario directly with Node,
Playwright and Chromium as described in the [build instructions](../../README.md):

```sh
tools/build-web.sh arcane_web games/arcane/scene.json arcane "Arcane Courtyard"
node tests/verify_web.mjs dist/arcane.html build/web-verify arcane
```

Use a fresh offline build (`B3D_DIR_ONLY` unset). Inspect the reported game
state and screenshots in `build/web-verify/`. This exercises the WebAssembly
game through the HUD and mouse, separately from the headless purchase check.

## What the player sees

The [scenario](verify.mjs) opens a fresh game and buys and sells before combat,
when kills cannot change gold. The HUD and game must agree on 170 → 110 → 152;
the Sell button must offer +42. It then starts the wave with no towers. A
camera settled near the centre and a 1280×720 viewport put the first enemy on
the left bend. Compare the 80×78 crop at (315,240) with the road at wave tick
70. At wave ticks 158–162 the leading enemy should displace 400–3600 pixels by
more than 55 in at least one RGB channel. Check the actual tick and enemy count.
Finally reload without `#manual` and require play to advance after a click.

Inspect `arcane-offer.png`, `arcane-road.png` and `arcane-lane-*.png` with
`arcane.json`. The crop measures a local change, not enemy identity or artistic
quality. A camera, path or visual redesign calls for inspecting the new frames.
For a negative control, cover just the third lane capture with the empty road
image, leaving the simulation unchanged. It must fail that frame. Changing only
the visible offer to +41 must fail even if the game still pays +42.
