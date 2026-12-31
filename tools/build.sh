#!/bin/bash
# Build the blood-3d CLI into build/. B3D_TARGET=NAME builds one game instead, B3D_TARGET=all the CLI and every game.
# With arguments, pass them to blood: tools/build.sh test, tools/build.sh check, tools/build.sh lint.
# From a consuming workspace: engine/tools/build.sh --game NAME [restore|cli|web|check|test ...].
# B3D_DEV=1 builds faster, for a slower program.
# BLOOD_ENV may name a shell file that puts blood, BLOOD_CC and BLOOD_WASM_LD in the environment.
set -euo pipefail
engine=$(cd "$(dirname "$0")/.." && pwd)
if [[ ${1:-} == --game ]]; then
  name=${2:?expected a game package name}
  [[ $name =~ ^[a-z][a-z0-9_]*$ && -f game/package.blood && -f workspace.blood ]] ||
    { echo "Run --game NAME from the game workspace." >&2; exit 1; }
  shift 2
  [[ engine -ef $engine ]] || { echo "Use the build script in this workspace's engine directory." >&2; exit 1; }
  targets=("$name:$name")
  if (( $# > 1 )) && [[ $1 =~ ^(restore|cli)$ ]]; then echo "$1 takes no extra arguments" >&2; exit 1; fi
  case ${1:-} in
    cli) targets=(b3d_cli:blood-3d); shift ;;
    web)
      shift
      if (( $# > 1 )) || [[ $# == 1 && $1 != --repack ]]; then echo "usage: ./build.sh web [--repack]" >&2; exit 1; fi
      exec "$engine/tools/build-web.sh" --project "$@" "${name}_web" game/scene.json "$name" ;;
    test) shift; set -- test game/ "$@" ;;
  esac
else
  cd "$engine"
  targets=(b3d_cli:blood-3d)
  if [[ -n ${B3D_TARGET:-} ]]; then
    for file in games/*/package.blood; do
      [[ -f $file ]] || continue
      folder=${file%/*}
      targets+=("${folder##*/}:${folder##*/}")
    done
  fi
fi
[[ -n ${BLOOD_ENV:-} ]] && . "$BLOOD_ENV"
command -v blood >/dev/null || { echo "blood is not on PATH. Install it, or set BLOOD_ENV to a file that sets it up." >&2; exit 1; }
# The compiler can use a lot of memory, so cap it where systemd is around.
cap=()
if systemd-run --user --scope -q true 2>/dev/null; then
  cap=(systemd-run --user --scope -q -p "MemoryMax=${BLOOD_MEMORY:-6G}" -p MemorySwapMax=0 nice)
fi
blood pkg fetch >/dev/null
if [[ ${1:-} == restore ]]; then exit 0; fi
find_wgpu() {
  local target sha
  case "$(uname -m)" in
    x86_64)  target=linux-x64 ;;
    aarch64) target=linux-arm64 ;;
    *) echo "wgpu-native: unsupported machine $(uname -m)" >&2; return 1 ;;
  esac
  sha=$(awk -v target="$target" '
    /target:/ { s = $0; sub(/.*target:[[:space:]]*"/, "", s); sub(/".*/, "", s); hit = (s == target) }
    hit && /sha256:/ { s = $0; sub(/.*sha256:[[:space:]]*"/, "", s); sub(/".*/, "", s); print s; exit }
    /}/ { hit = 0 }
  ' "$engine/app/package.blood") || return 1
  [[ $sha =~ ^[0-9a-f]{64}$ ]] || { echo "wgpu-native: missing sha256 for $target in $engine/app/package.blood" >&2; return 1; }
  wgpu_lib="${BLOOD_PKG_CACHE:-${XDG_CACHE_HOME:-$HOME/.cache}/blood/v1/pkgs}/native/$sha/lib/libwgpu_native.so"
  [[ -f $wgpu_lib ]] || { echo "wgpu-native: missing $wgpu_lib" >&2; return 1; }
}
if (( $# )); then
  # Native tests load the library from the package cache. A workspace without the app package has none.
  if [[ $1 == test && -f $engine/app/package.blood ]]; then
    find_wgpu
    export LD_LIBRARY_PATH="${wgpu_lib%/*}${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
  fi
  exec "${cap[@]}" blood "$@"
fi
find_wgpu
mkdir -p build
built=false
for one in "${targets[@]}"; do
  [[ ${B3D_TARGET:-all} == all || $B3D_TARGET == "${one#*:}" ]] || continue
  B3D_CC="${BLOOD_CC:-clang}" BLOOD_CC="$engine/tools/cc" "${cap[@]}" blood build "${one%:*}.main" ${B3D_DEV:+--dev} -o "build/${one#*:}"
  built=true
done
$built || { echo "Unknown native target: $B3D_TARGET" >&2; exit 1; }
cp -f "$wgpu_lib" build/
