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
  --rebuild      Force rebuilding native, Wasm, and pack artifacts
  --no-open      Prepare/pack without launching a browser or window (for scripting/tests)
  --dry-run      Generate studio_scene.json only; skip building/packing/launching
  --scale FLOAT  Target character height in metres (default: 1.85; auto-scales each GLB!)
  --out DIR      Output staging directory (default: $XDG_CACHE_HOME/blood-3d/anim-studio/<short-hash>)
  -h, --help     Show usage
USAGE
}

engine=$(cd "$(dirname "$0")/.." && pwd)
caller_pwd=$PWD

mode="web"
rebuild=0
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
    --rebuild)
      rebuild=1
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
import stat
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
GLB_BIN_CHUNK = 0x004E4942
FLOAT_COMPONENT = 5126
MAX_MODELS = 9
SCALE_MIN = 0.1
SCALE_MAX = 20.0

Mat4 = tuple[
    tuple[float, float, float, float],
    tuple[float, float, float, float],
    tuple[float, float, float, float],
    tuple[float, float, float, float],
]


def fail(msg: str) -> None:
    print(f"Error: {msg}", file=sys.stderr)
    sys.exit(1)


def is_valid_index(val: object, limit: int) -> bool:
    return isinstance(val, int) and not isinstance(val, bool) and 0 <= val < limit


def is_finite_num(val: object) -> bool:
    return isinstance(val, (int, float)) and not isinstance(val, bool) and math.isfinite(val)


def resolve_path(raw: str) -> Path:
    p = Path(raw)
    if not p.is_absolute():
        p = caller_pwd / p
    return p.resolve(strict=False)


def abspath_no_follow(raw: str) -> Path:
    p = Path(raw)
    if not p.is_absolute():
        p = caller_pwd / p
    return Path(os.path.abspath(str(p)))


def ensure_private_dir(path: Path, enforce_mode_0700: bool = False) -> None:
    """Create or validate a directory without following symlinks."""
    try:
        st = os.lstat(path)
    except FileNotFoundError:
        parent = path.parent
        if parent != path and not parent.exists():
            try:
                parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            except OSError as exc:
                fail(f"cannot create parent directory '{parent}': {exc}")
        try:
            os.mkdir(path, 0o700)
        except OSError as exc:
            fail(f"cannot create directory '{path}': {exc}")
        try:
            st = os.lstat(path)
        except OSError as exc:
            fail(f"cannot stat directory '{path}': {exc}")
    except OSError as exc:
        fail(f"cannot stat directory '{path}': {exc}")

    if stat.S_ISLNK(st.st_mode):
        fail(f"refusing symlink directory: {path}")
    if not stat.S_ISDIR(st.st_mode):
        fail(f"expected directory, found non-directory: {path}")
    if hasattr(os, "getuid") and st.st_uid != os.getuid():
        fail(f"refusing directory owned by another user: {path}")
    if enforce_mode_0700:
        mode = stat.S_IMODE(st.st_mode)
        if mode & 0o022:
            fail(f"refusing group/world-writable directory ({oct(mode)}): {path}")
        if mode != 0o700:
            try:
                os.chmod(path, 0o700)
            except OSError as exc:
                fail(f"cannot tighten directory permissions on '{path}': {exc}")


def is_regular_file(path: Path) -> bool:
    try:
        st = os.lstat(path)
    except OSError:
        return False
    return stat.S_ISREG(st.st_mode)


def reject_directory_target(path: Path) -> None:
    try:
        st = os.lstat(path)
    except FileNotFoundError:
        return
    except OSError as exc:
        fail(f"cannot inspect target path '{path}': {exc}")
    if stat.S_ISDIR(st.st_mode):
        fail(f"refusing to overwrite directory with file: {path}")


def atomic_write_text(path: Path, content: str) -> None:
    """Atomically write text without following any pre-existing symlink at path."""
    reject_directory_target(path)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=str(path.parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(content)
            f.flush()
        os.replace(tmp_path, path)
    except OSError as exc:
        fail(f"cannot write '{path}': {exc}")
    finally:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass


def atomic_copy_file(src: Path, dst: Path) -> None:
    """Atomically copy src to dst without following any pre-existing symlink at dst."""
    reject_directory_target(dst)
    if is_regular_file(dst):
        try:
            if os.path.samefile(src, dst):
                return
        except OSError:
            pass
    fd, tmp_name = tempfile.mkstemp(prefix=f".{dst.name}.", dir=str(dst.parent))
    tmp_path = Path(tmp_name)
    try:
        with src.open("rb") as rf, os.fdopen(fd, "wb") as wf:
            shutil.copyfileobj(rf, wf)
            wf.flush()
        os.replace(tmp_path, dst)
    except OSError as exc:
        fail(f"cannot copy '{src}' to '{dst}': {exc}")
    finally:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    try:
        with path.open("rb") as f:
            while True:
                chunk = f.read(65536)
                if not chunk:
                    break
                h.update(chunk)
    except OSError as exc:
        fail(f"cannot hash '{path}': {exc}")
    return h.hexdigest()


try:
    target_height = float(scale_raw)
except ValueError:
    fail(f"invalid --scale value '{scale_raw}': must be a positive finite number")
if not math.isfinite(target_height) or target_height <= 0.0:
    fail(f"invalid --scale value '{scale_raw}': must be a positive finite number")

resolved_inputs = [resolve_path(p) for p in raw_inputs]

managed_default_out = False
if out_arg:
    out_dir = abspath_no_follow(out_arg)
    ensure_private_dir(out_dir, enforce_mode_0700=False)
else:
    managed_default_out = True
    key_parts = [f"scale={target_height:.6f}"]
    if resolved_inputs:
        key_parts.extend(str(p) for p in resolved_inputs)
    else:
        key_parts.append("builtin-biped")
    digest = hashlib.sha256("\n".join(key_parts).encode("utf-8")).hexdigest()[:10]
    xdg_cache = os.environ.get("XDG_CACHE_HOME", "").strip()
    home = os.environ.get("HOME", "").strip()
    if xdg_cache:
        cache_root = abspath_no_follow(xdg_cache)
    elif home:
        cache_root = abspath_no_follow(home) / ".cache"
    else:
        cache_root = None

    if cache_root is not None:
        try:
            cache_root.mkdir(parents=True, exist_ok=True, mode=0o700)
        except OSError as exc:
            fail(f"cannot create cache root '{cache_root}': {exc}")
        app_cache = cache_root / "blood-3d"
        studio_cache = app_cache / "anim-studio"
        out_dir = studio_cache / digest
        ensure_private_dir(app_cache, enforce_mode_0700=True)
        ensure_private_dir(studio_cache, enforce_mode_0700=True)
        ensure_private_dir(out_dir, enforce_mode_0700=True)
    else:
        out_dir = Path(tempfile.mkdtemp(prefix="b3d-anim-studio-"))
        ensure_private_dir(out_dir, enforce_mode_0700=True)

base_scene_path = engine / "games" / "anim_sandbox" / "scene.json"
if not base_scene_path.is_file():
    fail(f"base scene not found: {base_scene_path}")

scene_out = out_dir / "studio_scene.json"
manifest_out = out_dir / "studio_manifest.json"
base_scene = json.loads(base_scene_path.read_text(encoding="utf-8"))


def read_glb_chunks(path: Path, include_bin: bool = False) -> tuple[dict, bytes]:
    try:
        with path.open("rb") as f:
            header = f.read(12)
            if len(header) != 12:
                fail(f"invalid GLB (truncated header): {path}")
            magic, version, total_len = struct.unpack("<4sII", header)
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
            bin_data = b""
            if include_bin:
                offset = 12 + 8 + chunk_len
                while offset + 8 <= total_len:
                    hdr = f.read(8)
                    if len(hdr) != 8:
                        break
                    b_len, b_type = struct.unpack("<II", hdr)
                    if b_type == GLB_BIN_CHUNK:
                        raw = f.read(b_len)
                        if len(raw) == b_len:
                            bin_data = raw
                        break
                    f.seek(b_len, os.SEEK_CUR)
                    offset += 8 + b_len
    except OSError as exc:
        fail(f"cannot read GLB '{path}': {exc}")
    try:
        doc = json.loads(chunk_data.decode("utf-8").rstrip("\x00 "))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        fail(f"invalid GLB JSON in '{path}': {exc}")
    if not isinstance(doc, dict):
        fail(f"invalid GLB JSON root in '{path}': expected object")
    return doc, bin_data


def mat4_identity() -> Mat4:
    return (
        (1.0, 0.0, 0.0, 0.0),
        (0.0, 1.0, 0.0, 0.0),
        (0.0, 0.0, 1.0, 0.0),
        (0.0, 0.0, 0.0, 1.0),
    )


def mat4_from_col_major(vals: list | tuple) -> Mat4 | None:
    if len(vals) != 16 or not all(is_finite_num(v) for v in vals):
        return None
    f = [float(v) for v in vals]
    return (
        (f[0], f[4], f[8], f[12]),
        (f[1], f[5], f[9], f[13]),
        (f[2], f[6], f[10], f[14]),
        (f[3], f[7], f[11], f[15]),
    )


def mat4_mul(a: Mat4, b: Mat4) -> Mat4:
    return tuple(
        tuple(sum(a[r][k] * b[k][c] for k in range(4)) for c in range(4))
        for r in range(4)
    )  # type: ignore[return-value]


def mat4_transform_y(m: Mat4, p: tuple[float, float, float]) -> float:
    return m[1][0] * p[0] + m[1][1] * p[1] + m[1][2] * p[2] + m[1][3]


def node_local_matrix(node: dict) -> Mat4:
    raw_mat = node.get("matrix")
    if isinstance(raw_mat, list):
        parsed = mat4_from_col_major(raw_mat)
        if parsed is not None:
            return parsed

    t = node.get("translation")
    tx, ty, tz = (
        (float(t[0]), float(t[1]), float(t[2]))
        if isinstance(t, list) and len(t) == 3 and all(is_finite_num(v) for v in t)
        else (0.0, 0.0, 0.0)
    )

    s = node.get("scale")
    sx, sy, sz = (
        (float(s[0]), float(s[1]), float(s[2]))
        if isinstance(s, list) and len(s) == 3 and all(is_finite_num(v) for v in s)
        else (1.0, 1.0, 1.0)
    )

    r = node.get("rotation")
    if isinstance(r, list) and len(r) == 4 and all(is_finite_num(v) for v in r):
        qx, qy, qz, qw = float(r[0]), float(r[1]), float(r[2]), float(r[3])
        norm = math.sqrt(qx * qx + qy * qy + qz * qz + qw * qw)
        if norm > 1e-12:
            qx, qy, qz, qw = qx / norm, qy / norm, qz / norm, qw / norm
        else:
            qx, qy, qz, qw = 0.0, 0.0, 0.0, 1.0
    else:
        qx, qy, qz, qw = 0.0, 0.0, 0.0, 1.0

    xx, yy, zz = qx * qx, qy * qy, qz * qz
    xy, xz, yz = qx * qy, qx * qz, qy * qz
    wx, wy, wz = qw * qx, qw * qy, qw * qz

    return (
        ((1.0 - 2.0 * (yy + zz)) * sx, 2.0 * (xy - wz) * sy, 2.0 * (xz + wy) * sz, tx),
        (2.0 * (xy + wz) * sx, (1.0 - 2.0 * (xx + zz)) * sy, 2.0 * (yz - wx) * sz, ty),
        (2.0 * (xz - wy) * sx, 2.0 * (yz + wx) * sy, (1.0 - 2.0 * (xx + yy)) * sz, tz),
        (0.0, 0.0, 0.0, 1.0),
    )


def read_inverse_bind_matrices(gltf: dict, bin_chunk: bytes, skin: dict) -> list[Mat4 | None]:
    ibm_idx = skin.get("inverseBindMatrices")
    accessors = gltf.get("accessors")
    buffer_views = gltf.get("bufferViews")
    if (
        not bin_chunk
        or not isinstance(accessors, list)
        or not isinstance(buffer_views, list)
        or not is_valid_index(ibm_idx, len(accessors))
    ):
        return []
    acc = accessors[ibm_idx]
    if not isinstance(acc, dict):
        return []
    if acc.get("type") != "MAT4" or acc.get("componentType") != FLOAT_COMPONENT:
        return []
    count = acc.get("count")
    bv_idx = acc.get("bufferView")
    if not is_valid_index(count, 100000) or not is_valid_index(bv_idx, len(buffer_views)):
        return []
    bv = buffer_views[bv_idx]
    if not isinstance(bv, dict) or bv.get("buffer", 0) != 0:
        return []
    bv_offset = bv.get("byteOffset", 0)
    acc_offset = acc.get("byteOffset", 0)
    stride = bv.get("byteStride") or 64
    if (
        not isinstance(bv_offset, int)
        or not isinstance(acc_offset, int)
        or not isinstance(stride, int)
        or bv_offset < 0
        or acc_offset < 0
        or stride < 64
    ):
        return []
    bv_end = len(bin_chunk)
    bv_len = bv.get("byteLength")
    if isinstance(bv_len, int) and bv_len >= 0:
        bv_end = min(bv_end, bv_offset + bv_len)

    mats: list[Mat4 | None] = []
    for j in range(count):
        pos = bv_offset + acc_offset + j * stride
        if pos + 64 > bv_end:
            mats.append(None)
            continue
        vals = struct.unpack_from("<16f", bin_chunk, pos)
        mats.append(mat4_from_col_major(vals))
    return mats


def mesh_primitive_aabbs(gltf: dict, mesh: dict) -> list[tuple[tuple[float, float, float], tuple[float, float, float]]]:
    accessors = gltf.get("accessors")
    if not isinstance(accessors, list):
        return []
    boxes: list[tuple[tuple[float, float, float], tuple[float, float, float]]] = []
    for prim in mesh.get("primitives") or []:
        if not isinstance(prim, dict):
            continue
        attrs = prim.get("attributes")
        if not isinstance(attrs, dict):
            continue
        pos_idx = attrs.get("POSITION")
        if not is_valid_index(pos_idx, len(accessors)):
            continue
        acc = accessors[pos_idx]
        if not isinstance(acc, dict):
            continue
        amin = acc.get("min")
        amax = acc.get("max")
        if (
            isinstance(amin, list)
            and isinstance(amax, list)
            and len(amin) >= 3
            and len(amax) >= 3
            and all(is_finite_num(v) for v in amin[:3])
            and all(is_finite_num(v) for v in amax[:3])
        ):
            boxes.append((
                (float(amin[0]), float(amin[1]), float(amin[2])),
                (float(amax[0]), float(amax[1]), float(amax[2])),
            ))
    return boxes


def transformed_height_from_gltf(gltf: dict, bin_chunk: bytes) -> float | None:
    nodes = gltf.get("nodes")
    meshes = gltf.get("meshes")
    if not isinstance(nodes, list) or not isinstance(meshes, list) or not nodes:
        return None
    skins = gltf.get("skins") if isinstance(gltf.get("skins"), list) else []

    roots: list[int] = []
    scenes = gltf.get("scenes")
    if isinstance(scenes, list) and scenes:
        scene_idx = gltf.get("scene", 0)
        if not is_valid_index(scene_idx, len(scenes)):
            scene_idx = 0
        scene_obj = scenes[scene_idx]
        if isinstance(scene_obj, dict) and isinstance(scene_obj.get("nodes"), list):
            roots = [n for n in scene_obj["nodes"] if is_valid_index(n, len(nodes))]
    else:
        children_set: set[int] = set()
        for node in nodes:
            if isinstance(node, dict) and isinstance(node.get("children"), list):
                for c in node["children"]:
                    if is_valid_index(c, len(nodes)):
                        children_set.add(c)
        roots = [i for i in range(len(nodes)) if i not in children_set]

    if not roots:
        return None

    locals_cache = [node_local_matrix(n) if isinstance(n, dict) else mat4_identity() for n in nodes]
    world_by_node: dict[int, Mat4] = {}
    mesh_instances: list[tuple[int, Mat4]] = []
    active: set[int] = set()

    def visit(idx: int, parent_world: Mat4) -> None:
        if idx in active:
            return
        node = nodes[idx]
        if not isinstance(node, dict):
            return
        active.add(idx)
        world = mat4_mul(parent_world, locals_cache[idx])
        if idx not in world_by_node:
            world_by_node[idx] = world
        mesh_idx = node.get("mesh")
        if is_valid_index(mesh_idx, len(meshes)):
            mesh_instances.append((idx, world))
        children = node.get("children")
        if isinstance(children, list):
            for c in children:
                if is_valid_index(c, len(nodes)):
                    visit(c, world)
        active.remove(idx)

    ident = mat4_identity()
    for root in roots:
        visit(root, ident)

    if not mesh_instances:
        return None

    min_y: float | None = None
    max_y: float | None = None

    for node_idx, node_world in mesh_instances:
        node = nodes[node_idx]
        mesh_idx = node.get("mesh")
        mesh = meshes[mesh_idx]
        if not isinstance(mesh, dict):
            continue
        boxes = mesh_primitive_aabbs(gltf, mesh)
        if not boxes:
            continue

        transforms: list[Mat4] = []
        skin_idx = node.get("skin")
        if is_valid_index(skin_idx, len(skins)):
            skin = skins[skin_idx]
            if isinstance(skin, dict) and isinstance(skin.get("joints"), list):
                ibms = read_inverse_bind_matrices(gltf, bin_chunk, skin)
                if ibms:
                    for j, joint_idx in enumerate(skin["joints"]):
                        if not is_valid_index(joint_idx, len(nodes)):
                            continue
                        if joint_idx not in world_by_node:
                            continue
                        ibm = ibms[j] if j < len(ibms) else None
                        if ibm is None:
                            continue
                        transforms.append(mat4_mul(world_by_node[joint_idx], ibm))

        if not transforms:
            transforms = [node_world]

        for bmin, bmax in boxes:
            corners = (
                (x, y, z)
                for x in (bmin[0], bmax[0])
                for y in (bmin[1], bmax[1])
                for z in (bmin[2], bmax[2])
            )
            for corner in corners:
                for m in transforms:
                    wy = mat4_transform_y(m, corner)
                    if not math.isfinite(wy):
                        continue
                    min_y = wy if min_y is None else min(min_y, wy)
                    max_y = wy if max_y is None else max(max_y, wy)

    if min_y is None or max_y is None:
        return None
    span = max_y - min_y
    if not math.isfinite(span) or span <= 1e-4:
        return None
    return span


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
            if not is_valid_index(pos_idx, len(accessors)):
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
                and is_finite_num(amin[1])
                and is_finite_num(amax[1])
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
        and is_finite_num(bmin[1])
        and is_finite_num(bmax[1])
    ):
        span = float(bmax[1]) - float(bmin[1])
        if math.isfinite(span) and span > 1e-4:
            return span
    bsize = bounds.get("size")
    if isinstance(bsize, list) and len(bsize) >= 2 and is_finite_num(bsize[1]):
        span = float(bsize[1])
        if math.isfinite(span) and span > 1e-4:
            return span
    return None


def compute_scale(glb_path: Path, gltf: dict) -> float:
    raw_h = height_from_blood_inspect(glb_path)
    if raw_h is None:
        parsed_gltf, bin_chunk = read_glb_chunks(glb_path, include_bin=True)
        raw_h = transformed_height_from_gltf(parsed_gltf, bin_chunk)
        if raw_h is None:
            raw_h = position_height_from_gltf(gltf)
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
    src_hash = sha256_file(src)
    src_size = src.stat().st_size
    meta_path = dst.parent / f".{dst.name}.cache.json"

    if is_regular_file(dst) and dst.stat().st_size > 0 and is_regular_file(meta_path):
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            meta = None
        if (
            isinstance(meta, dict)
            and meta.get("src_sha256") == src_hash
            and meta.get("exts") == found_exts
        ):
            print(f"Using cached decompressed GLB: {dst.name}", file=sys.stderr)
            return

    reject_directory_target(dst)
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
        if proc.returncode != 0 or not is_regular_file(tmp_path) or tmp_path.stat().st_size == 0:
            detail = (proc.stderr or proc.stdout or "").strip().splitlines()
            tail = detail[-1] if detail else f"exit code {proc.returncode}"
            fail(f"failed to decompress '{src}' with {' '.join(cmd)}: {tail}")
        os.replace(tmp_path, dst)
        atomic_write_text(
            meta_path,
            json.dumps(
                {
                    "src_sha256": src_hash,
                    "src_size": src_size,
                    "exts": found_exts,
                    "tool": cmd,
                },
                indent=2,
            ) + "\n",
        )
    finally:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass


# Case 1: no positional inputs -> built-in Shape.Biped scene.
if not resolved_inputs:
    atomic_write_text(scene_out, json.dumps(base_scene, indent=2) + "\n")
    if manifest_out.is_symlink() or manifest_out.is_file():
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

mesh_candidates: list[tuple[Path, dict, list[str]]] = []
for src in discovered:
    gltf, _ = read_glb_chunks(src, include_bin=False)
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
    mesh_candidates.append((src, gltf, found_compressed))

if not mesh_candidates:
    fail("no mesh GLB models remained after skipping animation-only files")

if len(mesh_candidates) > MAX_MODELS:
    fail(
        f"found {len(mesh_candidates)} mesh GLBs, but Anim Studio supports at most {MAX_MODELS} models at once; "
        f"pass up to {MAX_MODELS} files or a smaller directory."
    )

assets_dir = out_dir / "assets"
ensure_private_dir(assets_dir, enforce_mode_0700=managed_default_out)

used_names: set[str] = set()
models: list[dict] = []

for src, gltf, found_compressed in mesh_candidates:
    stem = src.stem
    if found_compressed:
        out_name = claim_asset_name(stem, "_raw", used_names)
        dst = assets_dir / out_name
        decompress_glb(src, dst, found_compressed)
        ready_gltf, _ = read_glb_chunks(dst, include_bin=False)
    else:
        out_name = claim_asset_name(stem, "", used_names)
        dst = assets_dir / out_name
        atomic_copy_file(src, dst)
        ready_gltf = gltf
    scale = compute_scale(dst, ready_gltf)
    models.append({
        "index": len(models),
        "name": stem,
        "file": f"assets/{out_name}",
        "scale": scale,
    })

# Assemble studio_scene.json from games/anim_sandbox/scene.json.
scene = dict(base_scene)
scene["name"] = "Anim Studio"
nodes = []
slot_ids = {f"u{i}": i for i in range(MAX_MODELS)}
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

atomic_write_text(scene_out, json.dumps(scene, indent=2) + "\n")

if len(models) >= 2:
    atomic_write_text(manifest_out, json.dumps(models, indent=2) + "\n")
    print(f"Staged {len(models)} models -> {scene_out} (manifest: {manifest_out})", file=sys.stderr)
else:
    if manifest_out.is_symlink() or manifest_out.is_file():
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

artifact_is_stale() {
  local artifact="$1"
  local require_exec="$2"
  shift 2
  if (( rebuild == 1 )); then
    return 0
  fi
  if [[ "$require_exec" == "exec" ]]; then
    [[ -f "$artifact" && -x "$artifact" ]] || return 0
  else
    [[ -f "$artifact" ]] || return 0
  fi
  local p
  for p in "$@"; do
    if [[ -e "$p" ]]; then
      if [[ -d "$p" ]]; then
        if [[ -n "$(find "$p" -type f -newer "$artifact" -print -quit 2>/dev/null)" ]]; then
          return 0
        fi
      elif [[ "$p" -nt "$artifact" ]]; then
        return 0
      fi
    fi
  done
  return 1
}

[[ -n ${BLOOD_ENV:-} ]] && . "$BLOOD_ENV"
command -v blood >/dev/null || { echo "blood is not on PATH. Install it, or set BLOOD_ENV to a file that sets it up." >&2; exit 1; }

cap=()
if systemd-run --user --scope -q true 2>/dev/null; then
  cap=(systemd-run --user --scope -q -p "MemoryMax=${BLOOD_MEMORY:-6G}" -p MemorySwapMax=0 nice)
fi

if [[ "$mode" == "native" ]]; then
  if artifact_is_stale "$engine/build/anim_sandbox" exec \
      "$engine/core/src" "$engine/app/src" "$engine/games/anim_sandbox" \
      "$engine/workspace.blood" "$engine/package.lock" "$engine/tools/build.sh"; then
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
if [[ -L "$resolved_out/studio" ]]; then
  echo "Error: refusing symlink directory: $resolved_out/studio" >&2
  exit 1
fi
mkdir -p "$engine/build" "$resolved_out/studio"
need_wasm=0
need_pack=0
if artifact_is_stale "$engine/build/anim_sandbox.wasm" file \
    "$engine/core/src" "$engine/web/src" "$engine/games/anim_sandbox" \
    "$engine/workspace.blood" "$engine/package.lock"; then
  need_wasm=1
fi
if artifact_is_stale "$engine/build/b3d-pack" exec \
    "$engine/pack/src" "$engine/core/src" "$engine/web/src" \
    "$engine/workspace.blood" "$engine/package.lock"; then
  need_pack=1
fi
if (( need_wasm == 1 || need_pack == 1 )); then
  (cd "$engine" && blood pkg fetch >/dev/null)
fi
if (( need_wasm == 1 )); then
  echo "Building anim_sandbox.wasm..." >&2
  (cd "$engine" && "${cap[@]}" blood build anim_sandbox_web --target wasm32-unknown-unknown --emit cdylib -o build/anim_sandbox.wasm)
fi
if (( need_pack == 1 )); then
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
