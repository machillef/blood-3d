# Inspect a model in Blood Studio

**Linux x86_64 download:** extract
[blood-studio-linux-x86_64.tar.gz](https://github.com/machillef/blood-3d/releases/latest/download/blood-studio-linux-x86_64.tar.gz) and run `./blood-studio --port 0 --no-vault path/to/models` inside
its directory. Keep `ui/` alongside the launcher. The archive includes both
renderers and their local runtime files. You need a WebGL2 browser. No Blood
compiler, npm, system F3D installation or runtime download is required to
inspect self-contained, uncompressed GLBs.

**From source:** run from the engine root with the [build prerequisites](../README.md#build-from-source)
and a WebGL2 browser. Supply a GLB, a folder, or several paths. With no
paths Studio scans `games/` and `examples/` when available and no other
library is connected. An empty library accepts folders or dropped GLBs.
`--no-vault` skips vault discovery.

```sh
tools/blood-studio.sh --port 0 --no-vault --browser examples/observatory
```

Use `--app` for a Chromium app window, or `--no-open` and open the printed URL
on the same machine. Keep the URL private: its fragment carries the launch
token. The server binds to loopback. Dropped files go to Studio's local cache.
Folder connections persist. Review notes and comparison slots live in the tab.

1. Select a project and expand a category. Filter by tag and rig, or enter
   a few words from the name, project, rig, category and tags. Matching
   categories expand automatically. Select **Rigid** for animated
   nodes without a skin. **Custom** accepts non-humanoid skeletons. Static
   meshes retain the camera and lighting tools without a transport.
2. Pick an embedded clip. Studio samples its original channels by index.
   For humanoids, the separate presets retarget Blood motion. Arm edits and Hit apply
   only to Blood presets. Shape-key animation is unsupported in Blood.
3. Drag in Studio 3/4 to orbit. Use the wheel to zoom and R to reset.
   Space pauses. Scrubbing pauses too; drag to either end to inspect the
   first and last keys. Steps are 1/60 s of clip time, independent of speed.
   Restart returns to zero. Disable Loop to hold the last pose.
4. Blood's grid spacing is 0.5 stage meters. For embedded clips, **In place**
   fixes the grid and plays the original clip, including authored root motion.
   **Travel** moves the actor along +Z with a following camera (6 m repeat).
   Set ground speed in Travel. Returning to In place stops the added travel
   immediately and remembers the speed for next time. Blood gait presets use a
   calibrated treadmill or a curved path with foot locking. Seeking resets
   path and blend history; it does not replay past hits, springs or contacts.
   Validate attacks, navigation, timing and effects inside the owning game.
5. Save A and B, even on different models. Recall pauses at the saved time
   and restores framing and display settings. With the same renderer, enable
   **Match A** to align B's normalized phase, angles, source-relative zoom
   and lighting controls. Each model keeps its own vertical framing target.
   Rescanning invalidates slots. Choose a decision and add a note, then
   **Copy for Agent** for Markdown and `blood3d.studio_recipe.v1` JSON.
   The digest identifies the served GLB, after any local decompression.

## Inspect a recorded interaction

Select a participant and pick an **Actions** button, or open the recording
directly in the **Actions** category. The entire cast shares one timeline.
An event button pauses on the named frame (zero-based); step either way to
check contact, release or retirement. **Participants** links back to the
source models. A recording plays even without those files. Links require a
unique matching GLB basename in the same catalog project. Use distinct
project names and filenames; files dropped together share the Uploads project.

The game owns the setup and chooses which events to record. In a Blood
test or offline tool, create `let take = b3d.StudioAction { name: "Throw" }`
before the loop. Optionally set `origin` to the center of the interaction.
After presenting each consecutive game tick at 60 Hz, record the **live**
stage. Here `actor`, `prop` and `projectile` are stage node indices,
`grip` is a local `math.Transform`, and the game supplies the booleans:

```blood
take.frame()
take.show(s,"Actor",actor)?
if held {
    let hands = s.sockets(actor,"RightHand")
    assert hands.len() == 1
    take.place(s,"Weapon",prop,hands[0].mul(grip))?
} else if in_flight {
    take.show(s,"Weapon",projectile)?
}
if released { take.mark("Release")? }
if hit { take.mark("Impact")? }
```

Finish with `b3d.write_file("actions/throw.glb",take.glb(s)?)?` on the
same stage, in an existing directory. Mount the project folder in Studio.
For a sword that stays in hand, keep placing it through the swing. For an
emitter, show its moving model each tick and show the shot only while live.
Use a stable role per instance even when pooling changes node indices. Each
role uses one loaded model and may appear at most once per frame. `show`
respects hidden ancestors. `place` accepts hidden templates. Omit absent
roles; their root scale is zero on those frames.

The portable file is a self-contained GLB with one STEP animation, sampled
transforms, skins, offsets, and first-visible materials. It embeds the
selected geometry and textures; treat the file as private if the sources
are private. `asset.extras.bloodStudio.action` version 1 carries `parts`
(`role`, `file` basename or empty) and `events` (`name`, `frame`). Studio
reads up to 128 parts and 256 markers. No metadata opens a filesystem path.
The recipe carries the action under `asset.action`. This is a visual
recording, with no game scripts, damage simulation, sound, transient FX,
dynamic paint, or per-frame geometry. Use short takes with invertible
joint parents and local transforms representable by translation, rotation
and scale. Check the original game for the complete effect.

## Organize a local library

Studio groups files by project and containing folder. To label files in a
flat directory, create `~/.config/blood-3d/studio-library.json` (or use
`$XDG_CONFIG_HOME` instead of `~/.config`). For example:

```json
{
  "observatory": {
    "tower.glb": { "category": "Buildings", "tags": ["Landmark", "Stone"] },
    "bench.glb": { "category": "Props", "tags": ["Wood"] }
  }
}
```

Use the project name shown in Studio and the exact filename. An absolute
canonical file path takes precedence over a filename within that project.
Click **Rescan folders** after edits. Labels only apply to discovered files;
the file cannot add new models. It is limited to 4 MiB, 32 tags per entry
and 80 bytes per label. Missing or malformed JSON leaves the folder groups
intact. Labels are local to this configuration and included in Copy for Agent.

## Evidence for asset history

Studio reports bind-pose dimensions before preview scaling, instantiated
triangle and vertex counts, distinct skin joints, and GLB material, texture
and image entries. Project is inferred from the path. For project-owned
assets, set optional strings in the GLB's `asset.extras.bloodStudio` at
export time. For example:

```json
{
  "asset": {
    "version": "2.0",
    "generator": "Example exporter 1.2",
    "extras": {
      "bloodStudio": {
        "modeling": "Meshy, refined in Blender",
        "animation": "Hand-keyed in Blender",
        "execution": "Interactive Blender MCP"
      }
    }
  }
}
```

These are project declarations. Record Python generation, Tripo3D, background
MCP or other workflows only where known. Missing fields display **Unknown**.
`asset.generator` supplies the exporter alone. Keep asset histories in the
project. Re-exporters may strip extras.

## Compare with F3D

The standalone archive already includes F3D. For **source checkouts only**,
install the optional renderer once (requires npm and registry access).
Studio never downloads the renderer at runtime. The package stays in ignored
`node_modules`; the source launcher works with Blood alone.

```sh
npm install --prefix studio/ui --ignore-scripts --no-save --no-package-lock f3d@4.0.1
tools/blood-studio.sh --port 0 --no-vault --browser path/to/models
```

Select a self-contained GLB in perspective view, then choose **F3D** at the
top left of the viewport. Use **Depth** for a second view of surface relief.
Blood still validates the GLB and drives the clock, input and camera.
F3D imports the same bytes with `scene.animation.indices` set before
`addBuffer`, and samples `getAnimation().loadTime(seconds)`. It uses its own
lights and materials. Expect differences in emission, translucency and
shadows. Isometric projection, Blood shading checks, ground motion, procedural
models and retargeting require Blood. If loading fails, check the diagnostic
and return to Blood. A file rejected by Blood cannot be opened through F3D.

The direct JS bindings let Studio keep one timeline and camera and add
depth inspection without a second viewer UI. In a 60-load Chromium probe,
reusing the engine with `scene.clear()` grew F3D's Wasm memory from 28 to
71 MB. Deleting the engine every five loads held it at 28 MB. Studio reuses
the module and replaces the engine on each new asset or clip. If a Wasm
trap interrupts import, Studio discards that instance and canvas and tries
the same selection once with fresh bindings. A second failure returns to
Blood with a diagnostic. The figures above are Wasm heap sizes, excluding
GPU, browser and Blood memory.

Tested on Linux Chromium with WebAssembly and WebGL2. Other browsers are
unverified. The [F3D JavaScript package](https://f3d.app/docs/libf3d/LANGUAGE_BINDINGS/#javascript)
is BSD-3-Clause and about 44 MB unpacked. See `CREDITS.md` and the notices
in the archive's `licenses/` directory. The staging script verifies the
archive and notice checksums. Upstream binaries stay out of Git.

## Reproduce the inspection checks

```sh
tools/verify --fast games/studio/ studio/
# Build Studio and use it in Chrome. This includes F3D when the optional package is installed:
tools/verify --studio-browser
# Exercise the standalone distribution with both renderers:
B3D_STUDIO_BUNDLE=/path/to/extracted-studio tools/verify --studio-browser
```

`B3D_CHROME` chooses the browser, `B3D_GPU=auto` asks for the desktop GPU and
`B3D_SMOKE_DIR` keeps the pictures. The
[browser tests](../studio/src/browser_tests.blood) use temporary original GLBs. Look for the red pennant
moving right, holding on pause and moving left for the alternate clip.
The test measures the displayed red pixels. As a negative control, freeze
the embedded sampler at time zero in a disposable build: the end-pose
assertion must fail even though the clock still advances.
