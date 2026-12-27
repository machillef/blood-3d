# Native game HUD

An interactive Linux game opened with `b3d_app.play` or
[`b3d_app.play_with_sound`](native-sound.md) draws `Stage.hud`
over its X11/Vulkan window. Set the HUD in `Game.start` or `Game.tick`.
No game entry point, package or asset changes are needed.

```sh
B3D_TARGET=starter tools/build.sh
build/starter
```

The counter is at the upper left and the movement hint is at the bottom.
Stand still until **Caught** appears. Hover **Play again**, then left-click
or press **R** to restart. Resize the window to change the layout. Escape
closes it and the game prints its final state.

## Controls

- A left press on a ready menu item, action or keyed stat sets `Input.hit(key)`
  on the next tick. It leaves physical keys alone. Hold a physical key for
  continuous actions that use `Input.down(key)`.
- Return sends key 13. Set `s.capture_escape = true` in `Game.start` to
  handle Escape with `Input.hit(27)` as in a browser. The window manager's
  close button still exits. By default Escape closes desktop games.
- `Input.hover_key` identifies the button under the pointer. Disabled buttons
  can still show their note. Their presses do nothing.
- Panels and controls consume pointer presses and wheel events. A press that
  begins there stays captured through release, even if its action closes the
  menu. The exposed scene still receives world clicks. Projected bars and
  floating text let clicks through. Losing focus clears pending input.

## Rendering and limits

Blood uses the same rectangles for drawing and hit testing. The app sends
rectangles and original 5×7 glyph masks in one instance buffer. The last
window pass draws them after tone mapping, without copying the frame back to
the CPU. The scene viewer, `--keys` and replay pictures have no overlay.

The layout uses integer scales, wraps hints and status, and groups short
actions below guides before shrinking crowded menus. It supports titles,
banners, captions, prices, hover notes, stats,
meters, projected bars and popups. Keep labels short: long lines are clipped
with an ellipsis, menus show up to six guide rows (two columns for longer
guides when space allows), and very small windows
can run out of space. Unsupported characters appear as `?`. The native HUD
uses text and color; icon sheets, CSS styles and guide-row notes are omitted.

## Checks

```sh
BLOOD_NO_VERDICT_CACHE=1 tools/build.sh test app -k 'native HUD'
B3D_TARGET=tempest tools/build.sh
B3D_SOFTWARE=1 python3 tests/test_native_hud.py -v
```

The Blood tests exercise input and layout without a graphics SDK. The
window tests require Xvfb, xdotool and a Vulkan CPU driver for the software
command above. Omit `B3D_SOFTWARE=1` to use a desktop adapter. They sample
the X11 window after resizing, start Tempest by mouse and keyboard, and
check that the same point can move the rover once the menu closes.
