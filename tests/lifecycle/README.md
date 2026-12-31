# Audio during graphics recovery

An unlocked page should request playback only while visible and able to
render. The [host](../../web/host/host.js) checks both conditions on
visibility changes, graphics restoration and input. A first press while
blocked waits for another press to unlock audio. The [Starter browser
check](../../core/src/host_tests.blood) exercises both recovery orders, key and pointer
input, and a live Chromium audio context. See the [browser commands](../../docs/verification.md#native-and-browser).

## Check the policy

From this directory, with everystate 0.4.2:

```sh
everystate -json Audio.tla
everystate -json -config Unguarded.cfg Audio.tla
```

The guarded model visits four distinct states. The second command is a
negative control: expect exit 12, invariant `Playback`, after hide → loss →
show. Visibility and graphics can toggle in either order. Each callback and
its audio request finish before the next event. This is a safety check
without fairness assumptions. It excludes initial unlock, further gestures,
mute, rejected or overlapping requests and device timing.
