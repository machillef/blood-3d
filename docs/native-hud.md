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
  menu. The exposed scene still receives world clicks. Banners, hints,
  projected bars and floating text let clicks through. Losing focus clears
  pending input.

## Rendering and limits

Blood uses the same rectangles for drawing and hit testing. The app sends
rectangles and original 5×7 glyph masks in one instance buffer. The last
window pass draws them after tone mapping, without copying the frame back to
the CPU. The scene viewer and ordinary replay pictures have no overlay.

Use `--hud WIDTHxHEIGHT` with `--keys` and `--out` to capture the window
renderer and HUD at a particular input tick without X11 or an audio device:

```sh
B3D_TARGET=tempest tools/build.sh
build/tempest --keys '209, 2 @0.6875:0.644, 1 _' --at 0,210 \
  --hud 640x360 --out build/ready.png
```

Check the highlighted Start button. The picture uses the single-pass
game renderer, the final pointer position and the aspect ratio of the
requested size throughout the script. Supported sizes start at 64×48,
up to 4096 on either axis and 8,388,608 pixels total. Scripted pointer
presses still go to the game. Use a button's key to activate it in a
script, and the window tests below for actual hit testing. Omitting
`--hud` keeps the 1280×720, 32-sample scene picture. Scripts without
`--out` still need no graphics device.

The layout uses integer scales, wraps hints and status, and groups short
actions below guides before shrinking crowded menus. It supports titles,
banners, captions, prices, hover notes, stats,
meters, projected bars and popups. Stats replace the title and status,
and banners sit above the action buttons. Set `Hud.bar_space` to reserve
screen space in fractions of viewport width. Bars fit those cells within
readable limits (5–48 by 4–7 pixels); the selection border stays inside.
Without spacing they retain their default size and exact projections.
Set a `HudBar`'s `track` to the owner's stable `Node.track` to draw a
thin line back to its world anchor when bars stack. To leave room above
a selected object, set `leader` to the vertical distance in world units
from the anchor down to the object. The line ends at that projected
height, directly under the bar. It does not sample depth. The browser also
sets `data-track` on the visible `.wbar` for inspection. Leave it at
zero for anonymous bars. `span` scales both width and reserved space
from half to full size (default `1`). A custom web skin that overrides
`width` should use `calc(32px * var(--bar-span,1))` or equivalent.
Keep labels short: long lines are clipped
with an ellipsis, menus show up to six guide rows (two columns for longer
guides when space allows), and very small windows
can run out of space. Unsupported characters appear as `?`. The native HUD
uses text and color; icon sheets, CSS styles and guide-row notes are omitted.

## Checks

```sh
BLOOD_NO_VERDICT_CACHE=1 tools/build.sh test app -k 'native HUD'
B3D_TARGET=tempest tools/build.sh
B3D_SOFTWARE=1 tools/build.sh test core/src/window_tests.blood --timeout 600
```

The Blood tests exercise input and layout without a graphics SDK. The
window tests require Xvfb, xdotool and a Vulkan CPU driver for the software
command above. Omit `B3D_SOFTWARE=1` to use a desktop adapter. They sample
the X11 window after resizing, start Tempest by mouse and keyboard, and
check that the same point can move the rover once the menu closes.
