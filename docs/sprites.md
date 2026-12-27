# Screen sprites in a browser game

`Stage.sprites` draws an ordered layer after the WebGL2 composite, under
the DOM HUD. Set `clear` to a background colour to skip the 3D passes.
Native scripts can exercise the same timing and picking; native pictures
and the 3D pose hash omit sprites.

When `items` is nonempty, native replay snapshots and browser `tell()`
also return `sprite_hash`. It covers the logical size, clear mode and
ordered draw rows, including source frames, transforms, tint and opacity.
It excludes atlas bytes, pick IDs and GPU output. `web-frame.mjs --native`
checks both hashes. `compare-frames.py` requires them to match unless
you pass `--art`. Check pixels for rendering changes too.

In `Game.start`, supply one top-down, straight-alpha RGBA8 atlas (up to
2048×2048). Here `pixels` is a `Vec<u8>` made by the game:

```blood
s.sprites.clear = .Some(0x0b1530)
s.sprites.set_atlas(32,16,move pixels)?
```

Fill `items` for the first picture, then replace or update them in `tick`.
Pick before moving the actors. Later items draw over earlier ones. Picking
ignores zero IDs, transparent texels, invisible sprites and letterbox margins.

```blood
if i.left_hit() && s.sprites.pick(i) == 7 { s.tone(0,440.0,880.0,0.1,0.3,0.0) }
let a = b3d.SpriteFrame { w: 16, h: 16, px: 8.0, py: 12.0, ticks: 4 }
let b = b3d.SpriteFrame { x: 16, ticks: 9, ..a }
let frame = b3d.sprite_frame([a,b],s.scene.tick,true)
s.sprites.items.clear()
s.sprites.items.push(b3d.Sprite { frame, x: 160.0, y: 90.0, sx: -1.0, tint: 0xffcc88, alpha: 0.8, id: 7 })
```

- `width` and `height` default to 320×180 logical pixels, fitted and centred.
  `(x,y)` places the pivot `(px,py)` measured from the region's top left
  in source pixels. Negative scales mirror around the pivot. Picking and
  drawing include the top and left edges and exclude the bottom and right.
  Both compare sample positions and projected texel edges on a shared
  1/4096 logical pixel grid, rounding ties to even.
- Clips use elapsed 60 Hz ticks. Pass `false` to hold the last frame.
  Zero-duration frames are skipped. Empty clips and invalid regions draw nothing.
- Sampling is nearest, with no atlas padding required. Tint multiplies
  display RGB. The shader premultiplies alpha for source-over blending.
  The sheet uploads on replacement or resource reset. Visible instances
  take 48 bytes each and share one draw.

## Sunfin

Click the five gold fish. The first catch starts a ten-second timer.
Puffers sting. Press R to restart. The [rules and procedural atlas](../games/sunfin/rules)
run on the regular `b3d.Game` clock.

```sh
unset B3D_DIR_ONLY
tools/build-web.sh sunfin_web games/sunfin/scene.json sunfin Sunfin
node tests/verify_sprites.mjs dist/sunfin.html build/sunfin
```

Use the [browser prerequisites](verification.md#native-and-browser) and
Python 3. The browser must expose `WEBGL_lose_context`.
The script saves captures and `report.json`, including the offline page
digest, renderer and ticks. At tick zero it hides one fish and reverses
its order with its glow in the GPU stream, then restores the normal draw.
It exercises pointer input, restart and timeout.

With scene nodes present, Sunfin draws the swimmers over the 3D scene.
The check mounts the renderer tests' textured GLB in the same offline
game (`mixed.html`). It samples both materials and sprites, suppresses
each layer separately and clicks adjacent pixels of a clipped, scaled
fish. Both pages must reproduce their pixels on the first restored draw.

Append `--no-bench` to skip the timing run. By default, after 12 warm-up
frames the script measures ten groups of 12
tick-and-draw calls at 1280×720, with one synchronous pixel read per group.
Timings include simulation, submission and the readbacks. Check the
renderer before comparing timings.
