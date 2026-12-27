#!/bin/bash
# Build and pack a pure-Blood b3d web game into dist/<name>/ and dist/<name>.html.
# Usage: tools/build-web.sh <wasm-pkg> <scene.json> <name> [title]
# Example: tools/build-web.sh lamplighter_web games/lamplighter/scene.json lamplighter "The Lamplighter"
set -euo pipefail
engine=$(cd "$(dirname "$0")/.." && pwd)
if [[ ${1:-} == --project ]]; then shift; else cd "$engine"; fi
[[ -n ${BLOOD_ENV:-} ]] && . "$BLOOD_ENV"
command -v blood >/dev/null || { echo "blood is not on PATH. Install it, or set BLOOD_ENV." >&2; exit 1; }

if (( $# < 3 || $# > 4 )); then
  echo "usage: $0 <wasm-pkg> <scene.json> <name> [title]" >&2
  exit 1
fi
PKG="$1"
SCENE="$2"
NAME="$3"
TITLE="${4:-}"

cap=()
if systemd-run --user --scope -q true 2>/dev/null; then
  cap=(systemd-run --user --scope -q -p "MemoryMax=${BLOOD_MEMORY:-6G}" -p MemorySwapMax=0 nice)
fi

blood pkg fetch >/dev/null
mkdir -p build dist
"${cap[@]}" blood build "$PKG" --target wasm32-unknown-unknown --emit cdylib -o "build/${NAME}.wasm"
"${cap[@]}" blood build b3d_pack.main -o build/b3d-pack
# The packer reads its own host from the engine. Inputs and outputs belong to the game.
project=$PWD
[[ $SCENE == /* ]] || SCENE="$project/$SCENE"
(cd "$engine" && "$project/build/b3d-pack" "$project/build/${NAME}.wasm" "$SCENE" "$project/dist/${NAME}" "$TITLE")
if [[ ${B3D_DIR_ONLY:-} == 1 ]]; then
  ls -lh "build/${NAME}.wasm" "dist/${NAME}/index.html"
else
  ls -lh "build/${NAME}.wasm" "dist/${NAME}.html"
fi
