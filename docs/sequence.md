# Review one rendered replay

```sh
node tools/web-frame.mjs dist/starter.html build/walk --size 640x360 --keys "12 w" --at 6,7,8,9,10,11,12
build/blood-3d sequence build/walk/report.json --region centre --box 240,90,160,180
```

`sequence` reads the lit PNGs next to the report. Start with measurements.
Choose limits for the shot, its sampling interval, and the area that should
move. For example, these MCP arguments allow one repeated sample:

```json
{
  "report": "build/walk/report.json",
  "region": "centre",
  "box": [240, 90, 160, 180],
  "tile": 16,
  "ticks": [6, 7, 8, 9, 10, 11, 12],
  "expect": {"max_freeze": 1, "max_pop": 24, "min_contrast": 6}
}
```

Use the same arguments as CLI flags (`--expect @limits.json` or inline
JSON). `region` labels one area. `box` is `[x,y,width,height]` from the
top left of the **saved PNG**, defaulting to the whole picture. Add the
reported `clip` origin to locate a box in the browser viewport. `tile`
sets the side of each square in pixels (4 to 8192, default 32); tiles start at the
box origin and stop at its edges.

## Reading the result

Check `errors` in the JSON. As with `validate`, a completed measurement
returns success even when limits fail. Each entry under `metrics` reports
the worst `value`, `tick`, pixel `box`, and corresponding `ticks` and
`files` in comparison order. `severity` is `info` without a limit, `ok`
inside it (including equality), or `error` outside it. Only requested
limits count towards `errors`. An invalid capture or an expectation with
no eligible samples fails the command (CLI exit 1, MCP `isError`).

Distances are mean absolute differences over RGB channels in displayed
8-bit values, computed separately for each tile. All limits are optional.

| `expect` key | What to inspect |
| --- | --- |
| `max_pop` | For A, B, C, `(before + after - drift) / 2`, where the distances are A→B, B→C and A→C. A flash that reverses at B stands out. A monotone fade gives zero. Check the worst tile for flicker, effects or an object crossing and leaving quickly. |
| `max_freeze` | Longest run of repeated samples after the original, with exactly equal RGB throughout the box. A held pose may be intentional. Changing HUD pixels can hide a frozen actor; narrow the box. |
| `min_luma`, `max_luma` | Darkest and brightest box means. Luma uses Rec. 709 weights on displayed RGB. |
| `min_contrast` | Lowest spatial standard deviation of luma in the box. A flat fill gives zero, even at mid grey. |
| `max_join` | For a loop sampled **without** repeating the start, excess of last→first `distance` over the mean of the transitions immediately `before` and `after` the join, floored at zero. Sample at a regular interval. |
| `max_phase` | Direct first→last distance. For a capture **including** the same phase again, set this to `0` to require identical RGB. This is independent of adjacent motion. |

`cuts` lists exact ticks that start new shots. A cut excludes the incoming
pair, breaks a freeze and excludes triplets crossing it. `pairs` and
`triplets` count remaining comparisons. The endpoint comparison is
independent of cuts. The join needs at least three samples with uncut
first and last intervals of equal length. Unavailable metrics are omitted.
These checks sample pixels; they cannot establish continuity between
captures, live frame pacing or artistic intent.

## Matching a run

Use a fresh output directory. `sequence` requires increasing `frames[].tick`
and checks every `lit-0000.png`, `lit-0001.png`, … against `imageSha256`
and `viewport` or `clip`. It ignores other views and files outside the
manifest. Leftover pictures cannot fill missing digest entries or rescue
a states-only or incomplete report. `images_checked` covers lit PNGs only.

Pass `--html_sha256` with the expected standalone HTML digest and `--ticks`
with the exact expected tick list to reject a different build or sampling
plan. `html_pinned` and `ticks_pinned` show which comparisons ran. The
reported `htmlSha256` comes from the capture; the tool does not reopen
the game or authenticate the report. A consistent old run can match the
same build and ticks. Keep the input script and build revision with it.

The reader keeps a rolling triplet and the first frame. It accepts 2 to
4096 samples, reports up to 16 MiB, viewport sides up to 8192 pixels and
PNGs up to 64 MiB and 8,388,608 pixels each.

After building the CLI, run the independent PNG fixtures and CLI/MCP
comparisons without a browser or GPU:

```sh
PYTHONPATH=tests python3 -m unittest -v test_program.Sequence test_program.Doors.test_help_names_every_tool
```
