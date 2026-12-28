#!/bin/bash
# Launch the pure-Blood local HTTP Animation & Lookdev Studio server.
#
# Environment:
#   BLOOD_ENV     Optional shell file that puts blood, BLOOD_CC, BLOOD_WASM_LD on PATH.
#   BLOOD_MEMORY  Optional systemd memory cap for builds (default: 6G).
set -euo pipefail

usage() {
  cat <<'USAGE'
Usage: tools/blood-studio.sh [OPTIONS]
  --port N       Loopback port (default: 4173; 0 = ephemeral)
  --dir PATH     Additional folder to scan recursively for .glb or explicit .glb file (repeatable)
  --no-vault     Skip calling blood-vault
  --no-open      Start server without launching a browser
  --rebuild      Force rebuilding build/b3d-studio and build/studio.wasm
  -h, --help     Show usage
USAGE
}

engine=$(cd "$(dirname "$0")/.." && pwd)
caller_pwd=$PWD

port="4173"
no_vault=0
no_open=0
rebuild=0
dirs=()

while (( $# > 0 )); do
  case "$1" in
    --port)
      (( $# >= 2 )) || { echo "Error: --port requires a numeric argument." >&2; exit 1; }
      port="$2"
      shift 2
      ;;
    --port=*)
      port="${1#*=}"
      shift
      ;;
    --dir)
      (( $# >= 2 )) || { echo "Error: --dir requires a path argument." >&2; exit 1; }
      d="$2"
      [[ "$d" = /* ]] || d="$caller_pwd/$d"
      dirs+=("$d")
      shift 2
      ;;
    --dir=*)
      d="${1#*=}"
      [[ "$d" = /* ]] || d="$caller_pwd/$d"
      dirs+=("$d")
      shift
      ;;
    --no-vault)
      no_vault=1
      shift
      ;;
    --no-open)
      no_open=1
      shift
      ;;
    --rebuild)
      rebuild=1
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "Error: unknown option '$1'. Run with --help for usage." >&2
      exit 1
      ;;
  esac
done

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
command -v blood >/dev/null || { echo "Error: blood is not on PATH. Install it, or set BLOOD_ENV." >&2; exit 1; }

cap=()
if systemd-run --user --scope -q true 2>/dev/null; then
  cap=(systemd-run --user --scope -q -p "MemoryMax=${BLOOD_MEMORY:-6G}" -p MemorySwapMax=0 nice)
fi

mkdir -p "$engine/build"

need_server=0
need_wasm=0
if artifact_is_stale "$engine/build/b3d-studio" exec \
    "$engine/studio/src" "$engine/studio/package.blood" "$engine/core/src" \
    "$engine/workspace.blood" "$engine/package.lock"; then
  need_server=1
fi

if [[ -d "$engine/games/studio/web" ]]; then
  if artifact_is_stale "$engine/build/studio.wasm" file \
      "$engine/core/src" "$engine/web/src" "$engine/games/studio" \
      "$engine/workspace.blood" "$engine/package.lock"; then
    need_wasm=1
  fi
fi

if (( need_server == 1 || need_wasm == 1 )); then
  (cd "$engine" && blood pkg fetch >/dev/null)
fi
if (( need_server == 1 )); then
  echo "Building b3d-studio..." >&2
  (cd "$engine" && "${cap[@]}" blood build b3d_studio.main --dev -o build/b3d-studio)
fi
if (( need_wasm == 1 )); then
  echo "Building studio.wasm..." >&2
  (cd "$engine" && "${cap[@]}" blood build studio_web --target wasm32-unknown-unknown --emit cdylib -o build/studio.wasm)
fi

server_args=(--port "$port" --print-url --ui-dir "$engine/studio/ui" --wasm "$engine/build/studio.wasm")
if (( no_vault == 1 )); then
  server_args+=(--no-vault)
fi
for d in "${dirs[@]}"; do
  server_args+=(--dir "$d")
done

tmp_dir=$(mktemp -d "${TMPDIR:-/tmp}/blood-studio.XXXXXX")
fifo="$tmp_dir/startup.fifo"
mkfifo "$fifo"
server_pid=""

cleanup() {
  local rc=$?
  if [[ -n "$server_pid" ]] && kill -0 "$server_pid" 2>/dev/null; then
    kill "$server_pid" 2>/dev/null || true
    wait "$server_pid" 2>/dev/null || true
  fi
  rm -rf "$tmp_dir"
  exit "$rc"
}
trap cleanup INT TERM EXIT

"$engine/build/b3d-studio" "${server_args[@]}" >"$fifo" &
server_pid=$!

startup_line=""
if ! IFS= read -r startup_line <"$fifo"; then
  echo "Error: b3d-studio failed to start." >&2
  exit 1
fi

url=""
if command -v python3 >/dev/null; then
  url=$(python3 -c 'import json,sys; print(json.loads(sys.argv[1]).get("url",""))' "$startup_line" 2>/dev/null || true)
fi
if [[ -z "$url" ]]; then
  url=$(printf '%s' "$startup_line" | sed -n 's/.*"url":"\([^"]*\)".*/\1/p')
fi

echo "Blood Animation & Lookdev Studio: ${url:-$startup_line}"

if (( no_open == 0 )) && [[ -n "$url" ]]; then
  if [[ -n ${DISPLAY:-} || -n ${WAYLAND_DISPLAY:-} ]] && command -v xdg-open >/dev/null; then
    nohup xdg-open "$url" >/dev/null 2>&1 &
  fi
fi

wait "$server_pid"
