#!/bin/bash
# Linux Animation Studio launcher for blood-3d.
# Inspect and compare one or more GLB character models (or built-in Shape.Biped)
# in the browser (--web, default) or native Vulkan (--native).
#
# Environment:
#   BLOOD_ENV     Optional shell file that puts blood, BLOOD_CC, BLOOD_WASM_LD on PATH.
#   BLOOD_MEMORY  Optional systemd memory cap for builds (default: 6G).
set -euo pipefail

usage() {
  cat <<'USAGE'
Usage: tools/anim-studio.sh [OPTIONS] [GLB_OR_DIR ...]
  --web          Pack standalone HTML & open in browser (default)
  --native       Launch native Vulkan window (build/anim_sandbox --scene ...)
  --no-open      Prepare/pack without launching a browser or window (for scripting/tests)
  --dry-run      Generate studio_scene.json only; skip building/packing/launching
  --scale FLOAT  Target character height in metres (default: 1.85; auto-scales each GLB!)
  --out DIR      Output staging directory (default: /tmp/b3d-anim-studio-<short-hash>)
  -h, --help     Show usage
USAGE
}

engine=$(cd "$(dirname "$0")/.." && pwd)
caller_pwd=$PWD

mode="web"
no_open=0
dry_run=0
scale="1.85"
out=""
inputs=()

while (( $# > 0 )); do
  case "$1" in
    --web)
      mode="web"
      shift
      ;;
    --native)
      mode="native"
      shift
      ;;
    --no-open)
      no_open=1
      shift
      ;;
    --dry-run)
      dry_run=1
      shift
      ;;
    --scale)
      if (( $# < 2 )); then
        echo "Error: --scale requires a numeric argument." >&2
        exit 1
      fi
      scale="$2"
      shift 2
      ;;
    --scale=*)
      scale="${1#*=}"
      shift
      ;;
    --out)
      if (( $# < 2 )); then
        echo "Error: --out requires a directory argument." >&2
        exit 1
      fi
      out="$2"
      shift 2
      ;;
    --out=*)
      out="${1#*=}"
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    --)
      shift
      while (( $# > 0 )); do
        inputs+=("$1")
        shift
      done
      ;;
    -*)
      echo "Error: unknown option '$1'. Run with --help for usage." >&2
      exit 1
      ;;
    *)
      inputs+=("$1")
      shift
      ;;
  esac
done

command -v python3 >/dev/null || { echo "Error: python3 is required." >&2; exit 1; }

# Resolve --out and positional inputs against caller's working directory and stage assets + studio_scene.json.
resolved_out=$(python3 - "$engine" "$caller_pwd" "$scale" "$out" "${inputs[@]}" <<'PY'
import hashlib
import json
import math
import os
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

engine = Path(sys.argv[1])
caller_pwd = Path(sys.argv[2])
scale_raw = sys.argv[3]
out_arg = sys.argv[4]
raw_inputs = sys.argv[5:]

COMPRESSED_EXTS = {"EXT_meshopt_compression", "KHR_mesh_quantization"}
GLB_MAGIC = b"glTF"
GLB_JSON_CHUNK = 0x4E4F534A
SCALE_MIN = 0.1
SCALE_MAX = 20.0


def fail(msg: str) -> None:
    print(f"Error: {msg}", file=sys.stderr)
    sys.exit(1)


def resolve_path(raw: str) -> Path:
    p = Path(raw)
    if not p.is_absolute():
        p = caller_pwd / p
    return p.resolve(strict=False)


try:
    target_height = float(scale_raw)
except ValueError:
    fail(f"invalid --scale value '{scale_raw}': must be a positive finite number")
if not math.isfinite(target_height) or target_height <= 0.0:
    fail(f"invalid --scale value '{scale_raw}': must be a positive finite number")

resolved_inputs = [resolve_path(p) for p in raw_inputs]

if out_arg:
    out_dir = resolve_path(out_arg)
else:
    key_parts = [f"scale={target_height:.6f}"]
    if resolved_inputs:
        key_parts.extend(str(p) for p in resolved_inputs)
    else:
        key_parts.append("builtin-biped")
    digest = hashlib.sha256("\n".join(key_parts).encode("utf-8")).hexdigest()[:10]
    out_dir = Path(f"/tmp/b3d-anim-studio-{digest}")

base_scene_path = engine / "games" / "anim_sandbox" / "scene.json"
if not base_scene_path.is_file():
    fail(f"base scene not found: {base_scene_path}")

out_dir.mkdir(parents=True, exist_ok=True)
scene_out = out_dir / "studio_scene.json"
manifest_out = out_dir / "studio_manifest.json"
base_scene = json.loads(base_scene_path.read_text(encoding="utf-8"))


def read_glb_json(path: Path) -> dict:
    try:
        with path.open("rb") as f:
            header = f.read(12)
            if len(header) != 12:
                fail(f"invalid GLB (truncated header): {path}")
            magic, version, _total_len = struct.unpack("<4sII", header)
            if magic != GLB_MAGIC or version != 2:
                fail(f"invalid GLB (expected glTF v2 binary): {path}")
            chunk_hdr = f.read(8)
            if len(chunk_hdr) != 8:
                fail(f"invalid GLB (missing JSON chunk header): {path}")
            chunk_len, chunk_type = struct.unpack("<II", chunk_hdr)
            if chunk_type != GLB_JSON_CHUNK:
                fail(f"invalid GLB (first chunk is not JSON): {path}")
            chunk_data = f.read(chunk_len)
            if len(chunk_data) != chunk_len:
                fail(f"invalid GLB (truncated JSON chunk): {path}")
    except OSError as exc:
        fail(f"cannot read GLB '{path}': {exc}")
    try:
        doc = json.loads(chunk_data.decode("utf-8").rstrip("\x00 "))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        fail(f"invalid GLB JSON in '{path}': {exc}")
    if not isinstance(doc, dict):
        fail(f"invalid GLB JSON root in '{path}': expected object")
    return doc


def position_height_from_gltf(gltf: dict) -> float | None:
    accessors = gltf.get("accessors")
    meshes = gltf.get("meshes")
    if not isinstance(accessors, list) or not isinstance(meshes, list):
        return None
    min_y = None
    max_y = None
    for mesh in meshes:
        if not isinstance(mesh, dict):
            continue
        for prim in mesh.get("primitives") or []:
            if not isinstance(prim, dict):
                continue
            attrs = prim.get("attributes")
            if not isinstance(attrs, dict):
                continue
            pos_idx = attrs.get("POSITION")
            if not isinstance(pos_idx, int) or pos_idx < 0 or pos_idx >= len(accessors):
                continue
            acc = accessors[pos_idx]
            if not isinstance(acc, dict):
                continue
            amin = acc.get("min")
            amax = acc.get("max")
            if (
                isinstance(amin, list)
                and isinstance(amax, list)
                and len(amin) >= 2
                and len(amax) >= 2
                and isinstance(amin[1], (int, float))
                and isinstance(amax[1], (int, float))
                and math.isfinite(amin[1])
                and math.isfinite(amax[1])
            ):
                min_y = float(amin[1]) if min_y is None else min(min_y, float(amin[1]))
                max_y = float(amax[1]) if max_y is None else max(max_y, float(amax[1]))
    if min_y is None or max_y is None:
        return None
    span = max_y - min_y
    if not math.isfinite(span) or span <= 1e-4:
        return None
    return span


def height_from_blood_inspect(glb_path: Path) -> float | None:
    cli = engine / "build" / "blood-3d"
    if not (cli.is_file() and os.access(cli, os.X_OK)):
        return None
    try:
        proc = subprocess.run(
            [str(cli), "inspect", str(glb_path)],
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError:
        return None
    if proc.returncode != 0:
        return None
    try:
        data = json.loads(proc.stdout)
    except json.JSONDecodeError:
        return None
    bounds = data.get("bounds")
    if not isinstance(bounds, dict):
        return None
    bmin = bounds.get("min")
    bmax = bounds.get("max")
    if (
        isinstance(bmin, list)
        and isinstance(bmax, list)
        and len(bmin) >= 2
        and len(bmax) >= 2
        and isinstance(bmin[1], (int, float))
        and isinstance(bmax[1], (int, float))
    ):
        span = float(bmax[1]) - float(bmin[1])
        if math.isfinite(span) and span > 1e-4:
            return span
    bsize = bounds.get("size")
    if isinstance(bsize, list) and len(bsize) >= 2 and isinstance(bsize[1], (int, float)):
        span = float(bsize[1])
        if math.isfinite(span) and span > 1e-4:
            return span
    return None


def compute_scale(glb_path: Path, gltf: dict) -> float:
    raw_h = position_height_from_gltf(gltf)
    if raw_h is None:
        raw_h = height_from_blood_inspect(glb_path)
    if raw_h is None:
        return 1.0
    return round(max(SCALE_MIN, min(SCALE_MAX, target_height / raw_h)), 6)


def claim_asset_name(stem: str, suffix: str, used: set[str]) -> str:
    candidate = f"{stem}{suffix}.glb"
    n = 2
    while candidate in used:
        candidate = f"{stem}_{n}{suffix}.glb"
        n += 1
    used.add(candidate)
    return candidate


def find_dequantizer() -> list[str] | None:
    if shutil.which("gltf-transform"):
        return ["gltf-transform", "dequantize"]
    if shutil.which("npx"):
        return ["npx", "-y", "@gltf-transform/cli", "dequantize"]
    return None


def decompress_glb(src: Path, dst: Path, found_exts: list[str]) -> None:
    if dst.is_file() and dst.stat().st_size > 0 and dst.stat().st_mtime >= src.stat().st_mtime:
        print(f"Using cached decompressed GLB: {dst.name}", file=sys.stderr)
        return
    cmd = find_dequantizer()
    if cmd is None:
        ext_list = ", ".join(found_exts)
        fail(
            f"{src.name} uses {ext_list}, and neither 'gltf-transform' nor 'npx' is on PATH. "
            "Install @gltf-transform/cli (e.g. npm install -g @gltf-transform/cli) or pass a decompressed GLB."
        )
    ext_list = ", ".join(found_exts)
    print(f"Detected {ext_list} in {src} -> decompressing to assets/{dst.name}", file=sys.stderr)
    fd, tmp_name = tempfile.mkstemp(prefix=".dequant-", suffix=".glb", dir=str(dst.parent))
    os.close(fd)
    tmp_path = Path(tmp_name)
    try:
        proc = subprocess.run([*cmd, str(src), str(tmp_path)], capture_output=True, text=True, check=False)
        if proc.returncode != 0 or not tmp_path.is_file() or tmp_path.stat().st_size == 0:
            detail = (proc.stderr or proc.stdout or "").strip().splitlines()
            tail = detail[-1] if detail else f"exit code {proc.returncode}"
            fail(f"failed to decompress '{src}' with {' '.join(cmd)}: {tail}")
        os.replace(tmp_path, dst)
    finally:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass


# Case 1: no positional inputs -> built-in Shape.Biped scene.
if not resolved_inputs:
    scene_out.write_text(json.dumps(base_scene, indent=2) + "\n", encoding="utf-8")
    if manifest_out.exists():
        manifest_out.unlink()
    print(f"Staged built-in Shape.Biped scene -> {scene_out}", file=sys.stderr)
    print(str(out_dir))
    sys.exit(0)

# Discover GLBs from directories (sorted, skipping hidden subdirectories) and explicit file paths.
discovered: list[Path] = []
for p in resolved_inputs:
    if not p.exists():
        fail(f"path not found: {p}")
    if p.is_dir():
        found: list[tuple[str, Path]] = []
        for root, dirs, files in os.walk(p):
            dirs[:] = sorted(d for d in dirs if not d.startswith("."))
            root_path = Path(root)
            for fname in sorted(files):
                if fname.startswith("."):
                    continue
                if fname.lower().endswith(".glb"):
                    full = root_path / fname
                    if full.is_file():
                        rel = str(full.relative_to(p))
                        found.append((rel, full))
        found.sort(key=lambda item: item[0])
        discovered.extend(full for _, full in found)
    elif p.is_file():
        if p.suffix.lower() != ".glb":
            fail(f"expected a .glb file or directory: {p}")
        discovered.append(p)
    else:
        fail(f"unsupported path: {p}")

if not discovered:
    fail("no .glb files found in the given paths")

assets_dir = out_dir / "assets"
assets_dir.mkdir(parents=True, exist_ok=True)

used_names: set[str] = set()
models: list[dict] = []

for src in discovered:
    gltf = read_glb_json(src)
    meshes = gltf.get("meshes")
    if not isinstance(meshes, list) or len(meshes) == 0:
        print(f"Skipping animation-only GLB (no meshes): {src}", file=sys.stderr)
        continue
    used_exts = set()
    for key in ("extensionsRequired", "extensionsUsed"):
        vals = gltf.get(key)
        if isinstance(vals, list):
            used_exts.update(v for v in vals if isinstance(v, str))
    found_compressed = sorted(used_exts & COMPRESSED_EXTS)
    stem = src.stem
    if found_compressed:
        out_name = claim_asset_name(stem, "_raw", used_names)
        dst = assets_dir / out_name
        decompress_glb(src, dst, found_compressed)
        ready_gltf = read_glb_json(dst)
    else:
        out_name = claim_asset_name(stem, "", used_names)
        dst = assets_dir / out_name
        if not (dst.exists() and os.path.samefile(src, dst)):
            shutil.copy2(src, dst)
        ready_gltf = gltf
    scale = compute_scale(dst, ready_gltf)
    models.append({
        "index": len(models),
        "name": stem,
        "file": f"assets/{out_name}",
        "scale": scale,
    })

if not models:
    fail("no mesh GLB models remained after skipping animation-only files")

# Assemble studio_scene.json from games/anim_sandbox/scene.json.
scene = dict(base_scene)
scene["name"] = "Anim Studio"
nodes = []
slot_ids = {f"u{i}": i for i in range(9)}
for raw_node in base_scene.get("nodes", []):
    node = dict(raw_node)
    nid = node.get("id")
    if nid in slot_ids:
        slot = slot_ids[nid]
        model = models[slot % len(models)]
        node["rotation"] = [0, 0, 0]
        node["shape"] = {"kind": "model", "file": model["file"]}
        s = model["scale"]
        node["scale"] = [s, s, s]
    nodes.append(node)
scene["nodes"] = nodes

scene_out.write_text(json.dumps(scene, indent=2) + "\n", encoding="utf-8")

if len(models) >= 2:
    manifest_out.write_text(json.dumps(models, indent=2) + "\n", encoding="utf-8")
    print(f"Staged {len(models)} models -> {scene_out} (manifest: {manifest_out})", file=sys.stderr)
else:
    if manifest_out.exists():
        manifest_out.unlink()
    m = models[0]
    print(f"Staged 1 model ({m['file']}, scale={m['scale']}) -> {scene_out}", file=sys.stderr)

print(str(out_dir))
PY
)

if (( dry_run == 1 )); then
  echo "Scene: $resolved_out/studio_scene.json"
  if [[ -f "$resolved_out/studio_manifest.json" ]]; then
    echo "Manifest: $resolved_out/studio_manifest.json"
  fi
  exit 0
fi

[[ -n ${BLOOD_ENV:-} ]] && . "$BLOOD_ENV"
command -v blood >/dev/null || { echo "blood is not on PATH. Install it, or set BLOOD_ENV to a file that sets it up." >&2; exit 1; }

cap=()
if systemd-run --user --scope -q true 2>/dev/null; then
  cap=(systemd-run --user --scope -q -p "MemoryMax=${BLOOD_MEMORY:-6G}" -p MemorySwapMax=0 nice)
fi

if [[ "$mode" == "native" ]]; then
  if [[ ! -x "$engine/build/anim_sandbox" ]]; then
    echo "Building native anim_sandbox..." >&2
    (cd "$engine" && B3D_TARGET=anim_sandbox B3D_DEV=1 "$engine/tools/build.sh")
  fi
  echo "Scene: $resolved_out/studio_scene.json"
  if (( no_open == 0 )); then
    exec "$engine/build/anim_sandbox" --scene "$resolved_out/studio_scene.json"
  fi
  exit 0
fi

# --web mode (default)
mkdir -p "$engine/build" "$resolved_out/studio"
need_fetch=0
if [[ ! -f "$engine/build/anim_sandbox.wasm" || ! -x "$engine/build/b3d-pack" ]]; then
  need_fetch=1
fi
if (( need_fetch == 1 )); then
  (cd "$engine" && blood pkg fetch >/dev/null)
fi
if [[ ! -f "$engine/build/anim_sandbox.wasm" ]]; then
  echo "Building anim_sandbox.wasm..." >&2
  (cd "$engine" && "${cap[@]}" blood build anim_sandbox_web --target wasm32-unknown-unknown --emit cdylib -o build/anim_sandbox.wasm)
fi
if [[ ! -x "$engine/build/b3d-pack" ]]; then
  echo "Building b3d-pack..." >&2
  (cd "$engine" && "${cap[@]}" blood build b3d_pack.main -o build/b3d-pack)
fi

(cd "$engine" && "$engine/build/b3d-pack" "$engine/build/anim_sandbox.wasm" "$resolved_out/studio_scene.json" "$resolved_out/studio" "Anim Studio")
echo "HTML: $resolved_out/studio.html"

if (( no_open == 0 )); then
  if [[ ( -n ${DISPLAY:-} || -n ${WAYLAND_DISPLAY:-} ) ]] && command -v xdg-open >/dev/null; then
    nohup xdg-open "$resolved_out/studio.html" >/dev/null 2>&1 &
  else
    echo "Open in browser: $resolved_out/studio.html"
  fi
fi
