#!/bin/bash
# Use --external DIR for a new repository or omit it for an in-tree example.
set -euo pipefail
[[ -n ${BLOOD_ENV:-} ]] && . "$BLOOD_ENV"
engine=$(cd "$(dirname "$0")/.." && pwd)
export B3D_ENGINE="$engine"
exec blood run "$engine/tools/new-game.blood" -- "$@"
