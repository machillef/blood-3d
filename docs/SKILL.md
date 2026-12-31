---
name: blood-3d
description: Build and playtest Blood 3D browser games, inspect GLB rigs and clips, edit scenes and review replays using the CLI or MCP.
---

# blood-3d

Choose the task below. Use MCP if connected, otherwise run `blood-3d COMMAND --help` for arguments. CLI file paths are positional. MCP uses `scene` for a model or scene and `report` for a replay.

For game work, first call `guide` with `{"topic":"project"}`. If `playEnabled`
is false, follow `start` and `missing`.

## Connect a client

Run `blood-3d install-mcp` in the project ([setup](mcp.md)). A server installed
with `--read-only` has no writing tools and no `play`. Clients supporting
[MCP Skills](https://modelcontextprotocol.io/extensions/skills/overview)
discover these workflows when they connect:

| OpenCode skill | Try asking |
| --- | --- |
| `blood-3d:game` | Play the opening, check the first action and replay it after a fix. |
| `blood-3d:model` | Check this GLB for web import and show its walk cycle. |
| `blood-3d:scene` | Preview a scene edit and check the result before exporting. |

Selection depends on the client. Each skill is a self-contained Markdown
resource, for example `skill://blood-3d/game/SKILL.md`. The server publishes
file sizes and SHA-256 digests. It never loads instructions from the current
directory. Clients with only tool support can start with `guide` and use
the examples below.

## Play an external game

Start with `guide` and `{"topic":"project"}` in the game root. Inspect its referenced
GLBs for clip lists, read the game rules and choose a small test. Discovery lists
literal test names in `game/rules/*_tests.blood` and top-level `game/*.keys`.
The scene's selected clip can be empty even when the GLB has animations.

`play` runs the project's own code: its engine, build tools and tests. In a
Git checkout `engine` must match the staged gitlink. The reported revision
identifies HEAD; local changes can still affect the build. A copied
workspace without Git has no revision field. Discovery checks file layout
and version markers; `play` checks the compiler and frozen offline lock.
See [what it needs](mcp.md#what-play-needs). To play the generated game
from `new-game.sh --external` in a terminal:

```sh
./build.sh restore
./build.sh cli
build/blood-3d play --keys '60 a, 125 w, 125 d, 125 s' --at 0,60,185,310,435 --inspect hero
```

Over MCP, send the following `tools/call` parameters separately. This route is for
the generated game. Other games define their own inputs and outcomes.

```json
[
  {"name":"guide","arguments":{"topic":"project"}},
  {"name":"play","arguments":{"test":"standing still loses"}},
  {"name":"play","arguments":{"keys":"60 a, 125 w, 125 d, 125 s","at":[0,60,185,310,435],"inspect":"hero"}},
  {"name":"play","arguments":{"actions":[{"key":"a","ticks":60},{"key":"w","ticks":125},{"key":"d","ticks":125},{"key":"s","ticks":125},{"click":"Play again","ticks":1}]}}
]
```

Require four gems and `won` at 435, then `play` with zero gems on restart.
Read `status` for tests: an empty selection is inconclusive.

Without `live`, every browser call starts afresh, repacks current assets or rebuilds stale
compiled inputs offline and writes `build/play-*/report.json` and PNGs.
Use `actions:[{"ticks":1}]` to discover visible buttons, then replay the
entire prefix with an additional action. Real browser events use a manually
advanced 60 Hz clock. `move` and `pointer` take CSS `[x,y]` (hover and left
click); `key` holds one lowercase letter, digit, arrow key, Space, Escape,
Tab, Home, End or Enter for the step. A target or click alone cannot verify an outcome.
Check `frames[].game` and the displayed result. `keys` and `script` inject
deterministic input, so they cannot validate page event routing.
Use `{"pointer":[640,360],"button":2,"ticks":1}` to right-click or
`{"move":[640,360],"wheel":120,"ticks":1}` to scroll down (negative for up).
Home and End use browser navigation. For shorter live replies add `compact:true`
to keep only the last frame in the reply. The report retains every sample.

Over MCP, use `"live":true` with explicit actions to keep the game open
between calls. Here is a short example.

```json
[
  {"name":"play","arguments":{"live":true,"actions":[{"key":"a","ticks":60}]}},
  {"name":"play","arguments":{"live":true,"actions":[{"key":"w","ticks":125}]}},
  {"name":"play","arguments":{"live":true,"from":60,"actions":[{"key":"d","ticks":30}]}}
]
```

Each answer holds the last picture. The third call builds the current code,
repeats the first 60 ticks of input and tries something else from there. Use it
after a fix to return to the moment before a fault. `live.same` is false if the
game no longer stands as it did at that tick. `from` 0 starts over. A call that
fails drops only its own input. The game closes with a browser `play` without
`live`, with the server, or after an hour.

If a live input had an unexpected effect, resend that call's `actions` on
the same connection with `live:true`, `trace:true` and `from` set to its
returned `live.from`. This replaces subsequent input. For a pointer,
`recipient` can describe what was under the cursor before dispatch.
Check the [actual target and any game reports](#trace-a-decision-across-a-change-of-ui).

To play together, ask the user and send `{"live":true,"share":true}`. The game
opens in a window with sound and runs at its own speed. Send the same again to
see their picture and `live.player`, their recent keys and clicks, while they
play on. A live call with actions takes over: the window then ignores the
player until the next `share`. Every key and pointer move is recorded with its
tick, so when the user reports a fault, go back with `from` and step through it.
With `share`, `from` hands the game over at that tick. If the user closes the
window, the input since the last look is lost. This needs a desktop.

Omit `live` for exploration, timing, progress checks, repairs and
state-only captures. These need fresh inputs or do not return pictures.
Use the recorded actions to switch between the two workflows.

For a short unscripted walk use `play` with `{"explore":{"steps":4}}`.
An optional `actions` prefix puts the game at a decision point. For example,
wait for the starter's loss, let the tool discover the restart button and
replay the actual click without the chooser:

```sh
build/blood-3d play --actions '[{"ticks":300}]' --explore '{"steps":1}' > build/walk.json
jq '.replay.actions' build/walk.json | build/blood-3d play --actions -
```

Use `states:true` in `play` to keep game state and controls without saving
pictures. The result includes a `report` path. Replay without `states`
for `sequence`, cues or paired pictures. The browser still updates the HUD
so a click targets the current page. With just a built game, try:

```sh
build/blood-3d capture dist/starter.html build/scout --quality ultra \
  --states --actions '[{"ticks":300}]' --explore '{"steps":1}'
jq '.actions' build/scout/report.json > build/actions.json
build/blood-3d capture dist/starter.html build/replay --quality ultra --actions @build/actions.json
```

The chooser tries enabled HUD buttons with unique accessible name prefixes
and reachable centres among the first 32 visible controls. `shortcuts:true`
adds supported keys advertised by those controls. `keys` inside `explore`
adds up to 16 explicit keyboard probes, e.g. `["ArrowRight","1"]`. Use only
keys safe to press in every visited state. With `inspect` and `targets:true`
it also tries centres of solid camera-mask squares that reach the canvas.
This tests a possible hit, not the game's pick rules. Check `recipient`,
`targets` and the next game state. A route with no matches reports an
`inspectionGap`. With no choices the agent waits.

Try multiple routes from a fresh browser profile each time. For example,
in a game exposing `game.phase`:

```sh
build/blood-3d play --states --explore '{"routes":3,"steps":8,"ticks":30,"fields":["phase"]}' > build/routes.json
jq '.walk | {untried, routes: [.routes[] | {replay,waiting,last:.last.game}]}' build/routes.json
```

On a single route the chooser prefers untried actions in this state, then
new pairs of actions, then rarely used inputs. With multiple routes it
keeps the same preference in page order on first reaching each state on
the route. This helps isolate the effect of an earlier choice. Revisits
use the single-route rule. `seed` rotates page order. A state includes
menu text, controls, choices and up to eight optional `fields` from `game`.
Pick stable fields, e.g. phase or room. A clock can hide loops. An alias can
hide a new state. Each extra route checks a short prefix on the live page
and takes a branch that is new or so far only tried on a longer path.
`untried` lists up
to 12 more choices and where to resume (one-based route, then action count).
The run stops early if no branch qualifies. Limits are 1–6 routes, 16 actions
per route including the prefix and any final keys, 48 total and 1–600 ticks
per step (default 1).
Check the first route in `frames` and others in `walk.routes[].report`.
Standalone HTML also accepts `capture PAGE DIR --explore '…'` without a build.

To see if the same shortcut still works in another mode, use a short
list of `then_keys` from the game's instructions. For example, in a game
where `e` uses an item, try
`{"steps":1,"routes":4,"fields":["items"],"then_keys":["e"]}`.
This takes one discovered action per route, then presses `e` in each
resulting state. Every key in this list is pressed in order for `ticks`
ticks, even when no matching button is visible. Only try inputs that are
safe in every mode, on a disposable game.

With scalar `fields`, look at `walk.contrasts` for up to six pairs of
short replays. Each pair has `reference` and `candidate` with route numbers,
observed values and replayable probes. Check `basis` before using them.

* `missingButtons` compares the same control, menu and selected fields
  before a choice. One path offered another button. The other ended on
  a different value with no actionable buttons, even after an extra wait.
  This can catch a broken transition even when both paths changed state.
  Both probes get the same goal and time to respond.
  A game may legitimately switch to keyboard control or a cutscene.
* `unlistedShortcut` means the same key caused the same observed change
  with and without an actionable button advertising it. The candidate
  tests the hypothesis that the field should stay unchanged without
  the button. Global shortcuts can be intentional.
* `sameControl` and `sharedWait` compare a change to a sample that stayed
  put. A button and its shortcut can have different effects.
  Two actions can also enter the same waiting state. One leaves it while
  the other stays there for at least one more sample. The comparison uses
  the same starting field value and input duration.

Send both replays to `play` to check the suggested transition against
idle time. For example, probe the first pair in the CLI:

```sh
for branch in reference candidate; do
  jq -e --arg b "$branch" '.walk.contrasts[0][$b].replay' build/routes.json > build/probe.json || break
  build/blood-3d play --actions "$(jq -c .actions build/probe.json)" \
    --progress "$(jq -c .progress build/probe.json)" > "build/$branch.json"
done
```

Treat the sampled deadline as a lead. Legitimate actions can differ in
duration, distant samples can hide transitions, and other fields can
explain the difference. Use the game's own rules to decide what to expect.

Inspect `frames[].transition`. A repeated observation has a `seenAt` tick.
`fields` lists changes to the game's top-level report. A renamed control or
new menu text can show progress even if no game field changed. Clocks can
hide stalls and an unchanged report can hide movement. Check the pictures
and the next action. In MCP pass `replay` back to `play`. Two consecutive
clicks with the same name and no observed change give an `unchangedClick`
lead. Its `replay` ends just after the first click. Confirm that a response
was expected and allow for delays. Remove unrelated actions and shorten
waits only if the same precondition and failure recur.

### Trace a decision across a change of UI

Use `play` with `trace:true` and explicit `actions`. A `pointer` step presses
and releases before advancing time. Split it into `down` and `up` at CSS
coordinates to hold across ticks or calls. Use `move` in between to drag.
Release before another press or a player handoff.

Send these four argument objects to `play` on one MCP connection in the
[external Probe test](../core/src/consumer_browser_tests.blood). Hold the pointer, finish
the gesture and press the new button, repeat from the hold, then try the
same elapsed time without the second press.

```json
[
  {"live":true,"trace":true,"actions":[{"key":"v","ticks":1},{"key":"Tab","ticks":1},{"down":[640,372],"ticks":2}]},
  {"live":true,"trace":true,"actions":[{"up":[640,372],"ticks":1},{"down":[640,372],"ticks":1},{"up":[640,372],"ticks":1}]},
  {"live":true,"from":4,"trace":true,"actions":[{"up":[640,372],"ticks":1},{"down":[640,372],"ticks":1},{"up":[640,372],"ticks":1}]},
  {"live":true,"from":2,"trace":true,"actions":[{"down":[640,372],"ticks":2},{"up":[640,372],"ticks":1},{"ticks":2}]}
]
```

`live.same` compares the state at the rewind point. Compare the subsequent
traces, `frames[].game` and pictures separately. A trace covers only this
call's `windowActions`. Earlier `prefixActions` restore the starting state.
The last call starts at tick 2 and ends at 7. The rejected command at tick 1
belongs to the prefix. This window returns `commands:[]` with complete
coverage and the valve still open.

Read `trace.coverage[channel]` for each of `keys`, `pointers`, `focus`,
`commands`, `changes`, `notices` and `damage`. `count` is the number kept.

| Status | Interpretation |
| --- | --- |
| `complete` | DOM events observed or the game declared full reporting for the channel. Zero is meaningful within this window. |
| `partial` | Records were dropped or the game supplied some evidence without full coverage. Even an empty list can hide a decision. |
| `unknown` | The game did not declare or demonstrate coverage. The value stays `"unknown"`. |
| `unsupported` | The page supplied no game trace. DOM evidence is still available. |

Follow the links within the same build and starting conditions.

* Each edge has an `id`. A release points back through `pressId`. Compare
  `target`, `under`, HUD labels, capture, focus, menu, DOM modal and the
  game's declared `gameModal`. `consumer` identifies a forwarding handler.
  Tab goes down on the body and up on `#quality`. A focus transition's
  `duringId` identifies the observed input dispatch. At tick 4 the captured
  release goes to `#gl` even though Vent is underneath. The next press
  reaches the HUD.
* Follow a game report's `parentId` to its direct source and `inputId` to
  the original edge. `autonomous` is an explicit game declaration. Treat
  `unknown` as an unresolved cause. A matching tick or `actionId` only
  identifies timing or the replay step. At tick 3 the coil independently
  costs 2 energy while the press costs 3. At tick 6 heating still follows
  the original press. The accepted vent command closes the valve and causes
  cooling on the next tick. Check the reported changes against the frames.
* IDs depend on the input prefix and survive identical live replay.
  `order` counts game records within a call. An earlier reply may hold the
  parent. Keep tracing enabled across calls. For missing history replay
  from the start. A player's recorded tape lacks DOM edge identities.

Pass `trace.replay` to `play` to include the earlier actions too. After
player input or more than 16 actions it specifies `live` and `from` and
needs the same session. Keep the report for the full history. Compare
`htmlSha256`, `replaySha256` and `engineRevision`. Recreate any declared
`seed` in the game. It is a decimal string preserving all 64 bits.

To repeat a standalone trace from the same game root, save the reply as
`result.json` and run

```sh
actions=$(jq -ce '.trace.replay | select(.live != true) | .actions' result.json) &&
  blood-3d play --actions "$actions" --trace > repeat.json
```

**Consumer contract.** In `Game.start`, set `s.trace.channels` only for
categories you report completely. Optionally set `s.trace.seed` and keep
`s.trace.modal` current (`.Some("")` means closed). In `Game.tick`, call
`s.record` at each decision. The [complete example](../tests/probe.blood)
uses `s.trace.hit('v')` for a received key hit, including a HUD shortcut,
and `s.trace.hit()` for a left press. Use the returned `ReplayLink` as
the source of later effects. A missing or ambiguous delivery yields an
unknown link. Keep links out of gameplay decisions and save data.

```blood
// Game.start
s.trace.channels = b3d.TraceChannels { commands: true, changes: true }
// Game.tick
if i.hit('v') {
    let command = s.record(.Command { name: "vent", handler: "valve", accepted: g.pressure,
        reason: if g.pressure { "under pressure" } else { "already safe" } }, s.trace.hit('v'))
    if g.pressure {
        g.pressure = false
        s.record(.State { field: "pressure", before: b3d.flag(true), after: b3d.flag(g.pressure) }, command)
    }
}
```

Use `.State` for selected public scalar changes. Use `.Notice` for a priority
conflict, including the winner and the displaced or suppressed message.
Use `.Damage` for each actual deduction. Omit an unknown source or supply
`b3d.ReplayLink.autonomous()` for an independent effect. Rebuild with the
matching web host.

Each call keeps up to 32 events per DOM channel and 32 game events total.
Inspect each channel's `dropped` and the aggregate `trace.dropped`.
Invalid game records also count as drops. Use nonempty public labels and
strings up to 96 UTF-8 bytes and positive finite loss amounts. Shorten
partial windows. Tracing adds DOM observers and bounded Wasm transfers
without extra draws. Fresh runs accept `states:true` to omit pictures.
For exploration, timing, progress, repairs or shared play, trace a short
explicit route separately.

### Investigate the controls without a route

Use a fresh HUD. An optional `actions` prefix can bring up the first
buttons. Only set `reset` if one key restores the opening in one tick.
Without it each branch starts in a separate browser profile.

```sh
build/blood-3d play --states \
  --explore '{"diagnose":true,"steps":8,"ticks":90,"budget":48}' > build/probe.json
jq '{diagnosis,replay}' build/probe.json
jq '.replay.actions' build/probe.json | build/blood-3d play --actions -
```

Use the same `explore` object with MCP `play` or CLI `capture` on an
offline page. Check `diagnosis.status`, `reproduced` and the two action
lists in `witness` and `reference` when present.

* The search tries different captions and pairs of enabled buttons.
  If a timed action returns a counter to its opening value, it looks
  for a larger excursion and tries the action again. It samples after
  one tick and after the selected window. If controls disappear, it
  allows a second window of idle time. See `probes`, `delayed` and `retry`.
* When the same set of buttons remains after a press, the search
  favours an untried pair over an immediate repeat. A probe with
  `repeat:true` and no observed change may simply reselect the current
  option. It does not establish a missing response. Use `shortcuts:true`
  to request the extra tap anyway, or supply a `progress` requirement.
  The first visit alone cannot tell which option was already selected.
* A `hypothesis` needs two reproducible paths. Look for a transition
  still in its entered state after waiting, a phrase in the control
  label that stopped matching a previously observed result, or an
  unchanged click that responds to its advertised shortcut. Use
  `shortcuts:true` to also test responsive buttons against one-tick taps.
  Caption matching uses literal space-delimited text with ASCII case
  folding. Intentional endings, timing and context can explain a contrast.
* For `lostResponse`, the same enabled choice previously changed the
  menu and a string or boolean state. On another visit neither the click
  nor an available shortcut produced an observed response. Inspect
  `diagnosis.confirmation` for the per-tick comparison with waiting and
  its `replay`. Any change of that field on either path makes this
  inference inconclusive. A new restriction could be intentional.
* To check an actual requirement, add a separate `progress` rule, e.g.
  `{"click":"Open","field":"mode","to":"inside","within":90}`.
  The search chooses the step. Use a click prefix or advertised key.
  A `contractViolation` requires the per-tick input and idle replays
  described below. Check `progress.status` for the sampled step.
  The contract comes from the caller, never from the inferred contrasts.
* A divergent replay or an `inconclusive` search cannot certify a build.
  No visible buttons, hidden controls, omitted fields or a slow transition
  can limit coverage. Use the goal search for held keys and movement.
  Defaults above allow up to 15 inputs including any prefix plus one
  final wait. Budget counts new choices, taps and extra waits, up to 128.
  Prefix replays, a backwards deletion pass and clean confirmations
  cost extra. Check `stop`, `reductionTrials` and `plannedTicks`.

### Search for an observed outcome

Start with one observation. Choose scalar `game` fields and controls the
player can use. Here the starter has a known loss after waiting. Ask it
to return to play without naming the restart control. The same object
works as MCP arguments to `play`.

```sh
build/blood-3d play --states --actions '[{"ticks":300}]' \
  --explore '{"goal":{"phase":"play"},"steps":1,"budget":1}' > build/found.json
jq '{search,replay}' build/found.json
jq '.replay.actions' build/found.json | build/blood-3d play --actions -
```

For movement, choose durations in ticks from the game instructions or a
short test hold. Here is a plan for a game with suitable fields and a
documented reset key.

```json
{"explore":{"goal":{"phase":"won"},"prefer":["score","-damage"],
 "holds":[15,30,45],"waits":[15,45],"keys":["w","a","s","d"],
 "fields":["phase","x","y","carrying"],"reset":"r","budget":80}}
```

* Search uses the same real page inputs as replay. With `holds`, an
  enabled button with a supported shortcut contributes that key. Other buttons use `ticks` as usual. Use `keys` only for
  inputs safe to try even when absent from the HUD. `waits` adds a choice
  to do nothing even when buttons are available.
* Prefer more satisfied goal fields (up to four). Break ties with the
  listed numeric or boolean preferences in order, larger first. A leading
  minus prefers smaller values. Supply fields present in each state.
  Search keeps shorter arrivals at the same controls, score and selected
  state. Without `fields` it uses all of `game`. Omitting a changing clock
  can save work or conflate different timing windows.
* Add `adaptive:true` to compare sibling choices early and keep alternate
  paths available when a preference stalls or the route approaches the
  input limit. A retry balances preferences by their observed ranges,
  still preferring more satisfied goals. Inspect `search.retry` for the
  partial path. With explicit `keys` and no `holds`, the search tries
  the chosen `ticks`, half and double within 1–600 ticks. It offers a
  wait of the original duration unless given specific waits.
* Each branch replays from the opening in a new browser profile unless
  `reset` names a key that restores the initial `game` in one tick. This
  shortcut cannot rule out hidden state. The final result always comes
  from a clean profile. Both `search.status == "met"` and
  `search.reproduced == true` matter. A reproduced partial result is still
  partial. Inspect `frames` and `replay`, then resume with its actions as
  the prefix or change the fields or holds.
* The default budget is 80 decisions, up to 512, with a separate time
  limit and 16 inputs per replay including the prefix. Try up to six
  durations per list in the range 1–600. A single backwards pass tests
  dropping inputs or joining adjacent holds. Add `reduce:true` to include
  a supplied prefix, for example to shorten an existing success. Preserve
  any required mode in the goal. Check `search.beforeReduction` if shortened.
  The search makes no guarantee of shortest paths or coverage.

### Vary a decision or compare builds

Replay a fixed route with `timing` to insert one wait before a chosen input.
The example delays the second action in fresh sessions. Read
`timing.trials[].status`, `first`, `final` and `replay`. Up to eight increasing
waits fit, and the original route must leave room for the extra step.
The same options work with `capture` on packed HTML.

```sh
build/blood-3d play --states --actions @build/actions.json \
  --timing '{"step":2,"waits":[1,10,30],"fields":["phase"]}'
build/blood-3d sequence build/after/report.json \
  --compare '{"report":"build/before/report.json","fields":["phase"]}'
```

Use `sequence.compare` alone with a report and up to eight scalar game
fields. It checks matching actions, durations and sample ticks, including
the opening, and reports the first differing selected sample. This mode
accepts state-only reports and skips image analysis. Use a separate
`sequence` call with lit pictures to check visible changes. A difference
can have begun anywhere after the previous matching sample. Use
`progress` for a tick-by-tick response to one input.

### Check a transition against waiting

Look at `waiting`, `hint`, `banner` and the field changes in each route.
For a stated game expectation, add a `progress` rule to exploration or to
the recorded actions. This example uses the Starter loss screen:

```sh
build/blood-3d play --actions '[{"ticks":300}]' --explore '{"steps":2}' \
  --progress '{"click":"Play again","field":"phase","from":"lost","to":"play","within":30}' > build/check.json
jq '.progress | {status,input,idle,replay}' build/check.json
```

Choose one trigger, a button name prefix (`click`), a `key`, or a `track`
whose measured target centre was clicked (`inspect` required). `from`
is optional. Use `step` to select a particular occurrence by its one-based
index in the full action list. Omit `to` for any change of the named scalar. The deadline is
1–600 ticks from just before the input (default 60). The shortest matching
prefix among the observed routes becomes `progress.replay`, ready for
`play`. It omits later actions. Two fresh profiles repeat the prefix with
the input and with an equal wait. Keys keep their recorded duration. The
probe waits out any remaining time and reads every fixed tick, so even a
short response counts. The reports in `input` and `idle` include the traces.

* `met` means only the input reached the goal by the deadline.
* `alsoWhileWaiting` means both reached it. Compare `firstTick` and `start`.
* `failed` means the input missed the declared deadline. Check the rule and
  other exits before claiming a softlock.
* `inconclusive` covers unobserved triggers, missing values, an already-met
  goal or a divergent replay. A browser or invalid action error aborts the run.

To test a field that must stay unchanged, set `stable:true` without `to`.
For example, opening a map might preserve the number of collected items.
Use `{"click":"Map","field":"items","stable":true,"within":10}`. The
probe records `changed` and the first change even if the value returns
to its starting point. Here `met` means the input preserved the field,
`failed` means only the input changed it, and `alsoWhileWaiting` means
both runs changed it. Check both traces for an independent timer.

Play back the same witness after a fix and test an unaffected path. Compare
the replay digests and expect a new HTML digest. A successful command by
itself says nothing about `progress.status`.

Pass the returned `sequence` object unchanged as arguments to `sequence`,
optionally adding `preview` with a captured tick, or game-specific `actors`
limits. Confirm `errors`, review the first finding and neighboring ticks,
then repeat the same input after a fix. `measured` makes no claim about game
correctness. A sparse sample can miss a one-tick defect. For longer work,
select short windows. A play call has a 180-second process deadline; after a
failure discard any partial capture. Keep only the run directories you need.

For [foot drift](sequence.md#a-moving-rig-can-still-slide), add `joints` to
`play` and `actors.contact` to `sequence`. For [motion](sequence.md#check-motion-at-a-boundary)
scan the captured joints and check [attachments and launches](sequence.md#check-an-attachment-or-a-launch).
For [feedback](sequence.md#check-a-selection-in-the-player-camera) use `cue`
and inspect a track or a message. Add [clutter](sequence.md#distinguish-camera-occlusion-from-a-covering-hud)
to separate depth occlusion from a HUD hiding the target.

### Try a correction on a disposable page

If you have a trusted build from before a suspected visibility
regression, save its **packed** scene, for example
`cp dist/<game>/scene.json build/approved.json`, before rebuilding.
Keep the asset files and game rules fixed. In the current workspace run

```sh
build/blood-3d play --explore '{"routes":2,"steps":3,"ticks":90}' \
  --repair '{"reference":"build/approved.json"}' > build/trial.json
jq '.repair | {status,reason,node,actions,holdoutActions,proposal,page}' build/trial.json
```

In MCP pass the same `explore` and `repair` objects to `play`. This
authorizes just one operation. Restore a newly hidden leaf if revealing
it reproduces the complete approved scene bytes. Supply a regular file
directly in `build/`. The tool takes the node ID from the difference,
uses real enabled controls and reserves another branch for verification.
It checks that both branches actually did different things, that the
object was hidden on both and that its pixels contribute in **every**
sample after the edit. Set `repair.min_pixels` for a stronger requirement
than one qualifying pixel. `unchanged` means the packed scene already
matches. More than one change or insufficient evidence blocks the trial.

The reference supplies intent. It cannot authorize a code or asset
revert. Matching scene bytes alone cannot rule out a changed model,
camera script or occlusion elsewhere. This mode inspects the restored
part. To require specific neighbours or event conditions, use the
explicit checks below. Either way, inspect the independent pictures
and keep the original scene.

#### Supply your own measurements

Use an external game you trust. First establish a clearance, attachment
or [signal](sequence.md#distinguish-camera-occlusion-from-a-covering-hud)
requirement. Choose an independent route before requesting the repair.
For example, these actions approach a narrow passage from two sides.
Replace the IDs, inputs and limits with your game's measurements.

```sh
build/blood-3d play --inspect ball,board \
  --actions '[{"key":"d","ticks":12},{"ticks":1},{"ticks":1}]' \
  --repair '{"link":{"a":{"node":"ball"},"b":{"node":"board"},
    "solids":true,"min_gap":0.02,"adjust":"b","direction":[1,0,0],
    "max_shift":0.4},"holdout":[{"key":"a","ticks":16},{"ticks":1}]}' \
  > build/check.json
jq '.repair | {status,reason,proposal,after,holdout,page}' build/check.json
```

In MCP pass `inspect`, `actions` and `repair` to `play`. Keep both action
lists short. Each route runs in a fresh profile before and after the
edit, sharing the ordinary play deadline. Only the first route informs
the proposal.

For these explicit rules, you can also replace both `actions` and
`repair.holdout` with the two-route `explore` object above. It accepts
only `routes:2`, `steps`, `ticks` and an optional `seed`. Both clicks at
the first fork must change the observed state or offered controls, with
different outcomes. The trial replays the chosen inputs after the edit.

* Use a [point or clearance link](sequence.md#measure-the-part-that-moves)
  with `adjust` for one scene-owned position. For an accidentally hidden
  indicator, use `pairs:true` and replace `repair.link` with e.g.
  `"signal":{"node":"beacon","field":"ready","when":true,"min_pixels":12}`.
  This authorizes revealing that one hidden leaf. Check its appearance
  outside the event too. A missing script event, wrong colour or parent
  hiding the indicator needs investigation.
* Add `repair.protect` with other actor rules (`motion`, `signal` or a
  `link` without adjustment). For example, require an intentional contact
  to remain within its normal gap range. Include those subjects in
  `inspect`. Protected checks must be measurable and pass on both routes.
* Check `repair.status`. `withinLimits` and `unavailable` skip editing.
  A trial compares game state, camera, controls and the other inspected
  subjects. New loss of opaque coverage, a failed check or missing
  evidence rejects the candidate. Inspect the `before`, `after`,
  `control` and `holdout` reports, including any guard failures.
* After a trial, `restoredSha256` must equal `originalSha256`. The source
  scene and normal build remain unchanged by the trial. Only `verified`
  keeps a separate playable `page`. This covers the sampled contracts
  and routes only. Review the pictures before applying
  `repair.proposal.changes` with `edit` to a separate copy. Keep
  `repair.proposal.undo` and the original scene bytes.

## Check a GLB

Start with the original `.glb`. No scene setup is required.

```sh
blood-3d inspect actor.glb
blood-3d audit actor.glb --preset unreal
blood-3d filmstrip actor.glb --clip Walk --frames 8 --out walk.png
```

Use an actual clip name from `inspect`. Open the sheet to judge the motion.
Choose `general`, `unreal` or `web` for `audit`. Read `source.issues` even
when loading fails. Check `source.errors`, `partial` and `cut` separately
from engine `pass` and `findings`.
Native and browser games can load embedded Meshopt (EXT or KHR) and
Draco 2.2 meshes directly, including quantized accessors. Use the same
compressed file in the scene and in the audit. Test the packed HTML offline;
check motion against a decoded reference and then against the original.
Inspect unsupported features before re-export, then verify the actual import.
See [asset checks](asset-audit.md) for budgets, rigs and material limits.

## Edit or render a scene

Run `guide` for units and example changes. Use `inspect` on existing JSON or `open room.json --new` to create it. Batch edits are atomic. Preview with `--dry` before writing:

```sh
blood-3d edit room.json --changes @changes.json --dry
blood-3d edit room.json --changes @changes.json
blood-3d validate room.json
blood-3d render room.json --width 640 --height 360 --passes 1 --out preview.png
```

Use `on` for placement and `camera` with `fit` for framing. Check errors and warnings, then open the PNG. Use `turnaround` for other angles. `render --tick` seeks; `step` saves the new tick. Keep the JSON for procedural effects.

Drawing needs Vulkan on Linux. Check `stats.card` before increasing passes. See [rendering](rendering.md) for materials, lighting and motion. To keep rigs and write a manifest, use `export room.json --out room.glb --preset unreal` or `--preset three`.

## Check a replay

Run `blood-3d sequence path/to/report.json` on a capture from `blood-3d capture`. Check `errors` even on success. Inspect the flagged frames and verify input in the running game. See [sequence](sequence.md) for limits and [games](games.md) for building a fresh page.

On failure, read `error.code`, `error.says` and `error.hint`. The [local usage log](rendering.md#local-usage-log) records command names, timing and error codes. Disable it with `BLOOD_3D_NO_LOG=1`.
