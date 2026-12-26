#!/bin/bash
# Build blood-3d into build/. With arguments, pass them to blood: tools/build.sh test, tools/build.sh check, tools/build.sh lint.
# B3D_DEV=1 builds faster, for a slower program.
# BLOOD_ENV may name a shell file that puts blood, BLOOD_CC and BLOOD_WASM_LD in the environment.
set -euo pipefail
cd "$(dirname "$0")/.."
[[ -n ${BLOOD_ENV:-} ]] && . "$BLOOD_ENV"
command -v blood >/dev/null || { echo "blood is not on PATH. Install it, or set BLOOD_ENV to a file that sets it up." >&2; exit 1; }
# The compiler can use a lot of memory, so cap it where systemd is around.
cap=()
if systemd-run --user --scope -q true 2>/dev/null; then
  cap=(systemd-run --user --scope -q -p "MemoryMax=${BLOOD_MEMORY:-6G}" -p MemorySwapMax=0 nice)
fi
tools/fetch-wgpu.sh
blood pkg fetch >/dev/null
if (( $# )); then exec "${cap[@]}" blood "$@"; fi
mkdir -p build
built=false
for one in b3d_app:blood-3d lamplighter:lamplighter sunstone:sunstone arcane:arcane tempest:tempest starter:starter; do
  [[ -z ${B3D_TARGET:-} || $B3D_TARGET == "${one#*:}" ]] || continue
  B3D_CC="${BLOOD_CC:-clang}" BLOOD_CC="$PWD/tools/cc" "${cap[@]}" blood build "${one%:*}.main" ${B3D_DEV:+--dev} -o "build/${one#*:}"
  built=true
done
$built || { echo "Unknown native target: $B3D_TARGET" >&2; exit 1; }
cp -u app/wgpu/libwgpu_native.so build/
