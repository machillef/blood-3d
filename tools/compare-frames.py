"""Compare matched blood-3d captures. Requires NumPy and Pillow.

    python3 tools/compare-frames.py build/reference build/candidate --view lit
"""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("reference", type=Path)
    args.add_argument("candidate", type=Path)
    args.add_argument("--view", default="lit")
    args.add_argument("--art", action="store_true", help="allow changes to pose and sprite hashes, e.g. replacing models")
    args.add_argument("--matched", action="store_true", help="require the same replay inputs, browser, renderer and rendering settings")
    args.add_argument("--allow-legacy", action="store_true", help="accept old reports without PNG digests")
    args.add_argument("--limit", type=float, help="exit with failure above this peak channel error (0 to 255)")
    opt = args.parse_args()
    if not opt.view.isalpha() or opt.limit is not None and not 0 <= opt.limit <= 255:
        args.error("expected a view name and an optional limit between 0 and 255")
    ref, test = [json.loads((p / "report.json").read_text()) for p in (opt.reference, opt.candidate)]
    if ref.get("incomplete") or test.get("incomplete"):
        args.error("incomplete capture, run blood-3d capture again")
    checked = all("imageSha256" in report for report in (ref, test))
    if not checked and not opt.allow_legacy:
        args.error("missing PNG digests, recapture or pass --allow-legacy for old reports")
    if opt.matched:
        if not checked or any(len(r.get("sceneSizes", [])) != len(r["frames"]) for r in (ref, test)):
            args.error("--matched needs captures with PNG digests and per-frame scene sizes")
        for key in ("replaySha256", "checkpointSha256", "motion", "browser", "renderer", "flags",
                    "quality", "colorBuffer", "dpr", "viewport", "width", "height", "sceneSizes", "hud"):
            if key not in ref or key not in test or ref[key] != test[key]:
                args.error(f"--matched needs matching {key}")
        if ref.get("omit") != test.get("omit"):
            args.error("--matched needs matching omit settings")
        if test["quality"] == "auto":
            args.error("--matched needs a fixed quality preset")
    w, h = test["viewport"]
    scale = ref["viewport"][0] // w
    if scale < 1 or ref["viewport"] != [w * scale, h * scale]:
        args.error("the reference viewport must be the same size or an integer multiple")
    if ref.get("hud", True) != test.get("hud", True):
        args.error("use matching HUD settings")
    clip = test.get("clip", dict(x=0, y=0, width=w, height=h))
    if ref.get("clip", dict(x=0, y=0, width=w * scale, height=h * scale)) != {k: v * scale for k, v in clip.items()}:
        args.error("the clips cover different areas")
    if not test["frames"] or len(ref["frames"]) != len(test["frames"]):
        args.error("frame counts must match")
    w, h = clip["width"], clip["height"]
    rows, previous = [], None
    has_camera = True
    for i, (a, b) in enumerate(zip(ref["frames"], test["frames"])):
        if a["tick"] != b["tick"] or a["game"] != b["game"]:
            args.error(f"frame {i} has a different tick or game state")
        if not opt.art and a["hash"] != b["hash"]:
            args.error(f"frame {i} has a different pose hash")
        if not opt.art and a.get("sprite_hash") != b.get("sprite_hash"):
            args.error(f"frame {i} has a different sprite hash")
        if opt.matched and opt.view == "absent":
            # @tracked can resolve to different nodes at each sample.
            if any("subjects" not in f.get("coverage", {}) for f in (a, b)):
                args.error(f"--matched needs actor coverage at frame {i}")
            left, right = ({row["node"] for row in f["coverage"]["subjects"]} for f in (a, b))
            if left != right:
                args.error(f"--matched needs matching omitted actors at frame {i}")
        if "camera" in a and "camera" in b:
            if a["camera"] != b["camera"]:
                args.error(f"frame {i} has a different camera")
        else:
            has_camera = False
            if opt.matched:
                args.error(f"--matched needs camera data at frame {i}")
        frame = f"{opt.view}-{i:04}.png"
        for folder, report in ((opt.reference, ref), (opt.candidate, test)):
            if "imageSha256" not in report:
                continue
            digest = report["imageSha256"].get(frame)
            if not digest:
                args.error(f"{folder}/{frame} was not captured in this run")
            path = folder / frame
            if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != digest:
                args.error(f"{path} is missing or changed since capture")
        with Image.open(opt.reference / frame) as original, Image.open(opt.candidate / frame) as current:
            if original.size != (w * scale, h * scale) or current.size != (w, h):
                args.error(f"{frame} size disagrees with its report")
            pixels = np.asarray(original.convert("RGB"), dtype=np.float32)
            # Compare the displayed signal. Average complete reference footprints.
            if scale > 1:
                pixels = pixels.reshape(h, scale, w, scale, 3).mean(axis=(1, 3))
            delta = np.asarray(current.convert("RGB"), dtype=np.float32) - pixels
        peak = np.abs(delta).max(axis=2)
        row = dict(tick=a["tick"], mean=float(np.abs(delta).mean()), peak=float(peak.max()),
                   rms=float(np.sqrt(np.mean(delta**2))), changed=int(np.count_nonzero(peak)))
        if previous is not None:
            row["motionRms"] = float(np.sqrt(np.mean((delta - previous)**2)))
        rows.append(row)
        previous = delta
    print(json.dumps(dict(scale=scale, cameraChecked=has_camera, imagesChecked=checked,
                          settingsChecked=opt.matched, frames=rows), indent=2))
    if opt.limit is not None and any(frame["peak"] > opt.limit for frame in rows):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
