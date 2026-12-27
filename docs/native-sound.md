# Native sound effects

With `play_with_sound` wired into `app/src/play.blood`, a Linux game opts in
at its entry point. Add `b3d_app.SoundOutput` to the existing providers and
call `play_with_sound` in place of `play`:

```blood
provide { std.sys.SystemEnv, std.sys.SystemFs, std.sys.SystemStdio,
          b3d_app.Card, b3d_app.Window, b3d_app.SoundOutput } {
    b3d_app.play_with_sound<rules.Play>("game/scene.json", "Game")
}
```

`play` stays silent. Both entry points bypass audio entirely with `--keys`.
Only the live window tries to open the default ALSA playback stream. The
bridge loads `libasound.so.2` at runtime. A missing library or unavailable
device leaves the game silent. The host reports an open or fatal write
failure once on stderr. Set `B3D_MUTE=1` to skip device access and the
mixer entirely. No ALSA headers or package install are required.

## What plays

Use the same `Stage` calls as in the browser. The host reads `s.cues` and
`s.samples` after `Game.start` and after every `Stage.tick`, including
catch-up ticks. The next tick clears both queues.

- `s.tone(wave, freq0, freq1, dur, gain, pan)` sweeps between frequencies
  in Hz. Wave 0 is sine, 1 triangle, 2 saw, 3 square.
- `s.noise(cutoff, dur, gain, pan)` uses seeded noise and a one-pole low-pass
  filter. Procedural effects have a short attack and exponential decay.
  Duration is in seconds, capped at 5. Frequencies are limited to 20–20,000 Hz.
- `s.sound(id, gain, pan)` plays a named effect. `s.sample(b3d.Sample { id,
  gain, pan, rate })` also controls speed and pitch (0.25–4×, linear interpolation).
  Use a positive gain (capped at 4). Pan attenuates the opposite channel:
  −1 is left, 0 preserves both channels, +1 is right.

Place the Blood Audio export in `sounds/` next to the scene. The loader reads
`sounds/manifest.json` once, for example:

```json
{"sounds":{"hit":{"files":[{"file":"hit.wav"}]}}}
```

It takes the first file for each of the first 64 IDs. Use plain `.wav`
filenames, mono or stereo RIFF/WAVE, 8–192 kHz, signed PCM 16/24/32 or IEEE
float32. Limits: 128 KiB manifest, 2 MiB per WAV and 8 MiB total WAV input.
Missing or unsupported clips are skipped. Music, randomized takes, bus routing,
ducking, priorities and per-effect cooldowns are unsupported. The procedural
waveforms and filter can sound different from Web Audio.

The mixer accepts up to 32 active voices and ignores new arrivals while full.
Each 60 Hz tick sums 800 stereo frames at 48 kHz before clipping to signed
16-bit PCM. Writes are non-blocking. One tick of unwritten audio can carry
over; longer stalls can drop audio. An unrecoverable write disables output
until the next launch.

## Check without a sound device

```sh
BLOOD_NO_VERDICT_CACHE=1 tools/build.sh test -k 'native sound' --json
```

The seeded VM cases use synthetic PCM, an in-memory manifest and simulated
short writes. They need no native SDK. To exercise the C bridge separately
on Linux with ALSA installed, give the process a private null-only configuration:

```sh
mkdir -p build/sound
cc -std=c11 -fPIC -shared app/c/sound.c -ldl -o build/sound/bridge.so
printf 'pcm.!default { type null }\n' > build/sound/null.conf
ALSA_CONFIG_PATH="$PWD/build/sound/null.conf" python3 - <<'PY'
import ctypes as c, os, pathlib
assert pathlib.Path(os.environ["ALSA_CONFIG_PATH"]).read_text().strip() == "pcm.!default { type null }"
lib = c.CDLL("build/sound/bridge.so")
lib.b3d_sound_write.argtypes = [c.POINTER(c.c_int16), c.c_size_t]
assert lib.b3d_sound_open() == 1
assert lib.b3d_sound_write((c.c_int16 * 1600)(), 1600) == 800
lib.b3d_sound_close()
PY
```
