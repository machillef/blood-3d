#!/bin/bash
# Build and pack a pure-Blood b3d web game into dist/<name>/ and dist/<name>.html.
# Usage: tools/build-web.sh [--repack] <wasm-pkg> <scene.json> <name> [title]
engine=$(cd "$(dirname "$0")/.." && pwd)
fail() {
  printf '{"error":{"code":"%s","says":"%s","hint":"%s"}}\n' "$1" "$2" "${3:-}"
  exit 1
}
if [[ -n ${BLOOD_ENV:-} ]]; then
  . "$BLOOD_ENV" >&2 || fail web_build "Web build failed. See stderr."
fi
command -v blood >/dev/null || fail toolchain "Install Blood or set BLOOD_ENV."
export B3D_ENGINE="$engine"
exec blood run "$engine/tools/build-web.blood" -- "$@"
