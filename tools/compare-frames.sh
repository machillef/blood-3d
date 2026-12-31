#!/bin/bash
# Compare matched blood-3d captures. Paths are relative to the caller's directory.
set -euo pipefail
[[ -n ${BLOOD_ENV:-} ]] && . "$BLOOD_ENV"
engine=$(cd "$(dirname "$0")/.." && pwd)
export B3D_ENGINE="$engine"
export B3D_CWD="$PWD"
cd "$engine"
exec blood run b3d_pack.compare_frames.main -- "$@"
