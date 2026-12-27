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

## Replaying the campaign

[The keyboard run](campaign.keys) plays all three courts on Normal, in order,
starting with an empty journal. It builds and upgrades towers using the normal
inputs and calls down spells. The external test checks lives and kills at each
victory. After building the native game and offline HTML, compare both builds
at the brood release, crowds, bosses and wins in a single pass.

```sh
python3 -m unittest discover -s tests -p test_program.py -k arcane_campaign
node tools/web-frame.mjs dist/arcane.html build/campaign --native build/arcane \
  --script games/arcane/campaign.keys --quality high \
  --at 390,6223,16174,21698,23792,24178,43658,46728,48148,48538,68212,70380,72504
```

Add `--states` to skip screenshots. A match checks the game state, pose and
16:9 camera. Inspect the images separately. An animation can change the pose
without changing who gets hit. Keep splash centres and chain distances on
the road even when a target leaps.

## Breaking the crystal

Leave the court undefended and choose the first boon. A bloodwing takes
the last life at tick 6016. The camera moves to the astrolabe, the stone
splits at 6083 and the red light catches the fragments. Retry at 6099.

```sh
node tools/web-frame.mjs dist/arcane.html build/retry --native build/arcane \
  --keys '1 n,1,1 n,4500,1 1,1594,1 n,6' --quality high --size 1280x720 \
  --at 6015,6016,6078,6083,6098,6099,6105
```

Check for the intact crystal, daylight and two lives before wave three.
Substitute `1 c` for the second segment and `1 r` for the penultimate
segment to check the orthographic shot and a fresh start with 20 lives.

## Scouting

Run `tools/build.sh test courtyard -k 'scout'` to compare the report with
the spawn loop on ten waves in each chapter and difficulty. The test skips
the gaps between spawns. It checks health before damage and counts only the
scheduled march. Combat can add hatchlings and reinforcements later.

```sh
node tools/web-frame.mjs dist/arcane.html build/scout --native build/arcane \
    --keys '1 n, 52, 1 i, 1, 1 d, 1, 1 d, 8, 1 i, 1' --at 54,58,66,68
```

The third wave should list six bloodwings while the battle is still on
wave zero. The game reports `phase: "scout"` and `scout_wave: 3` until you
return to the board. The next and previous controls stay in place as the
number of rows changes.

## Audio in battle

[The sound bank](sounds/audio.json) is a blood-audio project. Export into
a scratch directory before copying the manifest and any changed WAVs.

```sh
blood-audio export games/arcane/sounds/audio.json --out build/arcane-audio --strict
```

An ordinary shot, its impact, a warning and a purchase use separate buses.
In the browser, unlock sound with a key or click. Use
`__B3D.volume("weapons", 0)` to isolate impacts, then restore the bus with
`__B3D.volume("weapons", 1)`. At normal speed, check that the whoosh leads
the meteor impact. Press F and repeat at double speed. A boss plays its
long call on entry and a short clash when it changes tactics. Inspect
`__B3D.sound().heard` to count the takes that reached the mixer.
Cool-downs are in real milliseconds. Advancing a whole wave in one browser
frame coalesces its voices, even though the game resolves every hit.

## Focus fire

Click a foe or use `G` to cycle through the live enemies. The towers that
can reach the gold marker prefer that target. Each other tower keeps its
usual priority. A second press of `Q` during aim picks the marked foe,
or the leader without a mark. Click the same foe again to release. Right
click and Escape close the current menu or aim first, then clear the mark.
An empty-ground click also dismisses a tower panel first. With the panel
closed and no spell aimed, clicking empty ground releases the target.

The script below spends 60 gold on an Arcane tower. On ticks 390 and 396
the second scarab should have the marker and show 86 HP. On tick 397
the right click clears the marker. At 16:9, check the native match too.

```sh
node tools/web-frame.mjs dist/arcane.html build/mark --size 1280x720 --native build/arcane \
  --keys '1 n, 60, 2 @0.448:0.613, 6 @0.448:0.613:left, 2 1, 1 n, 317 @0.5:0.5, 2 @0.387:0.358:left, 2 @0.448:0.613:left, 3 @0.5:0.824:left, 1 @0.387:0.358:right' \
  --at 389,390,392,396,397
```
