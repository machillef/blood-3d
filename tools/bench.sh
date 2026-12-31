#!/bin/bash
# Measure the built program on the showcase scene and print a Markdown table.
set -euo pipefail
[[ -n ${BLOOD_ENV:-} ]] && . "$BLOOD_ENV"
engine=$(cd "$(dirname "$0")/.." && pwd)
export B3D_ENGINE="$engine"
exec blood run "$engine/tools/bench.blood" -- "$@"
