#!/bin/bash
# Native CLI by default. B3D_TARGET selects a game or all; --game runs in an external workspace.
set -euo pipefail
engine=$(cd "$(dirname "$0")/.." && pwd -P)
[[ ${1:-} == --game ]] || cd "$engine"
[[ -n ${BLOOD_ENV:-} ]] && . "$BLOOD_ENV" >&2
command -v blood >/dev/null || { echo "blood is not on PATH. Install it, or set BLOOD_ENV to a file that sets it up." >&2; exit 1; }
export B3D_ENGINE="$engine"
exec blood run "$engine/tools/build.blood" -- "$@"
