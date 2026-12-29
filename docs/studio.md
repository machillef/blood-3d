# Inspect a model in Blood Studio

**Linux x86_64 download:** extract the `blood-studio-…-linux-x86_64.tar.gz`
archive and run `./blood-studio --port 0 --no-vault path/to/models` inside
its directory. Keep `ui/` alongside the launcher. The archive includes both
renderers and their local runtime files. You need a WebGL2 browser. No Blood
compiler, npm, system F3D installation or runtime download is required to
inspect self-contained, uncompressed GLBs.

**From source:** run from the engine root with the [build prerequisites](../README.md#build)
and a WebGL2 browser. Supply a GLB, a folder, or several paths. With no
paths Studio includes examples. `--no-vault` skips vault discovery.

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
   For humanoids, the separate presets retarget Blood motion. Built-in
   characters use procedural geometry and motion. Arm edits and Hit apply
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
the module and replaces the engine on each new asset or clip. These are
Wasm heap sizes, excluding GPU, browser and Blood memory.

Tested on Linux Chromium with WebAssembly and WebGL2. Other browsers are
unverified. The [F3D JavaScript package](https://f3d.app/docs/libf3d/LANGUAGE_BINDINGS/#javascript)
is BSD-3-Clause and about 44 MB unpacked. See `CREDITS.md` and the notices
in the archive's `licenses/` directory. The staging script verifies the
archive and notice checksums. Upstream binaries stay out of Git.

## Reproduce the inspection checks

After building with the launcher, stop it and run:

```sh
tools/verify --fast games/studio/rules/play_tests.blood studio/src/studio_tests.blood
node tests/verify_studio_smoke.mjs --out build/studio-smoke
# With the optional package installed:
B3D_STUDIO_F3D=1 node tests/verify_studio_smoke.mjs --out build/studio-f3d
# Exercise the standalone distribution with both renderers:
B3D_STUDIO_BUNDLE=/path/to/extracted-studio node tests/verify_studio_smoke.mjs
```

The smoke test uses temporary original GLBs. Look for the red pennant
moving right, holding on pause and moving left for the alternate clip.
The test measures the displayed red pixels. As a negative control, freeze
the embedded sampler at time zero in a disposable build: the end-pose
assertion must fail even though the clock still advances.
