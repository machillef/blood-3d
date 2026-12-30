#!/bin/bash
# Build and pack a pure-Blood b3d web game into dist/<name>/ and dist/<name>.html.
# Usage: tools/build-web.sh [--repack] <wasm-pkg> <scene.json> <name> [title]
# Example: tools/build-web.sh lamplighter_web games/lamplighter/scene.json lamplighter "The Lamplighter"
set -euo pipefail
engine=$(cd "$(dirname "$0")/.." && pwd)
fail() {
  printf '{"error":{"code":"%s","says":"%s","hint":"%s"}}\n' "$1" "$2" "${3:-}"
  exit 1
}
trap 'fail web_build "Web build failed. See stderr."' ERR
if [[ ${1:-} == --project ]]; then
  shift
  [[ engine -ef $engine ]] || fail workspace "Run from the game workspace using its own engine."
else
  cd "$engine"
fi
mode=build
if [[ ${1:-} == --repack ]]; then mode=repack; shift; fi
[[ -n ${BLOOD_ENV:-} ]] && . "$BLOOD_ENV" >&2
command -v blood >/dev/null || fail toolchain "Install Blood or set BLOOD_ENV."

if (( $# < 3 || $# > 4 )); then
  fail usage "usage: build-web.sh [--repack] <wasm-pkg> <scene.json> <name> [title]"
fi
PKG="$1"
SCENE="$2"
NAME="$3"
TITLE="${4:-}"

[[ $PKG =~ ^[a-zA-Z_][a-zA-Z0-9_.-]*$ && $NAME =~ ^[a-zA-Z0-9_][a-zA-Z0-9_-]*$ ]] ||
  fail bad_name "Expected a package and a plain output name."
project=$PWD
[[ $SCENE == /* ]] || SCENE="$project/$SCENE"
wasm="build/$NAME.wasm"
stamp="$wasm.sha256"
out="dist/$NAME"
[[ ! -L build && ! -L dist ]] || fail collision "Refusing a symlink at a web build output."
[[ -d build && -d dist ]] || mkdir -p build dist
# All games in a workspace share the native packer.
exec 9<build
flock -n 9 || fail busy "Another web build is running in this workspace."
for path in "$wasm" "$stamp" build/b3d-pack "$out.html"; do
  [[ ! -L $path && ( ! -e $path || -f $path ) ]] || fail collision "Expected a regular file at a web build output."
done
[[ ! -L $out && ( ! -e $out || -d $out ) ]] || fail collision "Expected a web bundle directory."
# A fresh bundle replaces this directory. Never discard unrelated top-level files.
shopt -s nullglob dotglob
for path in "$out"/*; do
  [[ -f $out/game.wasm && -f $out/manifest.json ]] || fail collision "The destination is not a web bundle."
  case ${path##*/} in
    game.wasm|manifest.json|index.html|host.js|scene.json|icons.png|art|sounds) ;;
    *) fail collision "The bundle directory contains unrelated files." ;;
  esac
done

# Hash names and contents, including untracked sources. Check installed tool identities
# by inode and change time so an asset edit need not read the compiler or std store.
inputs() {
  local key blood std
  local -a tools
  blood=$(realpath "$(type -P blood)") || return 1
  std=${BLOOD_STD_STORE:-${blood%/*}/std-store}
  # Blood also searches for versioned LLVM programs on PATH.
  mapfile -t tools < <(type -P blood "${BLOOD_CC:-clang}" "${BLOOD_WASM_LD:-wasm-ld}" \
    "${BLOOD_RELEASE_CC:-clang}" "${BLOOD_LD:-ld}" clang-{16..25} wasm-ld-{16..25})
  [[ ! -d $std ]] || tools+=("$std")
  {
    printf 'project=%s\0engine=%s\0package=%s\0name=%s\0' "$project" "$engine" "$PKG" "$NAME"
    for key in "${!BLOOD_@}" B3D_DEV CC CFLAGS LDFLAGS; do
      case $key in BLOOD_3D_NO_LOG|BLOOD_MEMORY|BLOOD_NO_VERDICT_CACHE) continue ;; esac
      printf '%s=%s\0' "$key" "${!key-}"
    done
    find -H "${tools[@]}" -type f -printf 'tool=%p %D:%i:%s:%C@\0' || return 1
    if [[ -n ${BLOOD_ENV:-} ]]; then sha256sum --zero -- "$BLOOD_ENV" || return 1; fi
    find -L . \( -name .git -o -name .blood -o -name node_modules -o -name .venv -o \
      -path ./build -o -path ./dist -o -path ./engine/build -o -path ./engine/dist -o \
      -path ./app/wgpu -o -path ./engine/app/wgpu \) -prune -o \
      -type f \( -name '*.blood' -o -name package.lock -o -name '*.c' -o -name '*.h' \
      -o -name build-web.sh -o -name build.sh \) -exec sha256sum --zero {} +
  } | LC_ALL=C sort -z | sha256sum
}

if [[ $mode == build ]]; then blood pkg fetch >/dev/null; fi
before=$(inputs) || fail inputs "Could not fingerprint the web build inputs."
if [[ $mode == build ]]; then
  cap=()
  if systemd-run --user --scope -q true 2>/dev/null; then
    cap=(systemd-run --user --scope -q -p "MemoryMax=${BLOOD_MEMORY:-6G}" -p MemorySwapMax=0 nice)
  fi
  "${cap[@]}" blood build "$PKG" --target wasm32-unknown-unknown --emit cdylib -o "$wasm" >&2
  "${cap[@]}" blood build b3d_pack.main -o build/b3d-pack >&2
fi
stale() { fail stale_build "Compiled inputs or binaries are missing or changed." "Run the web build without --repack."; }
[[ -f $wasm && -x build/b3d-pack ]] || stale
binaries=$(sha256sum "$wasm" build/b3d-pack) || stale
signature="$before"$'\n'"$binaries"
if [[ $mode == repack ]]; then
  [[ -f $stamp && $(<"$stamp") == "$signature" ]] || stale
fi

# Pack from scratch so removed assets disappear. Publish only a complete generation.
publishing=0
cleanup() {
  trap '' HUP INT TERM
  if (( publishing )); then
    # A signal can arrive after rename but before mv returns to the shell.
    # Missing staged sources tell us exactly which outputs were installed.
    if [[ ! -d $stage/game ]]; then mv -T "$out" "$stage/game" || return; fi
    if [[ -d $stage/old ]]; then mv -T "$stage/old" "$out" || return; fi
    if [[ $html != null && ! -e $stage/game.html ]]; then
      if [[ -f $stage/old.html ]]; then
        mv -T "$stage/old.html" "$out.html" || return
      else
        rm -f -- "$out.html" || return
      fi
    fi
  fi
  rm -rf -- "$stage"
}
stage=$(mktemp -d dist/.web-XXXXXXXX)
trap cleanup EXIT
trap 'fail interrupted "Web build interrupted."' HUP INT TERM
if ! result=$(cd "$engine" && "$project/build/b3d-pack" "$project/$wasm" "$SCENE" "$project/$stage/game" "$TITLE"); then
  # Keep the packer's structured scene and asset errors.
  [[ -n $result ]] || fail pack "Web packer failed."
  printf '%s\n' "$result"
  exit 1
fi
after=$(inputs) || stale
[[ $before == "$after" && $binaries == "$(sha256sum "$wasm" build/b3d-pack)" ]] || stale
cmp -s "$wasm" "$stage/game/game.wasm" || stale
html=null
digest=null
if [[ ${B3D_DIR_ONLY:-} != 1 ]]; then
  sum=$(sha256sum "$stage/game.html")
  html="\"$out.html\""
  digest="\"${sum%% *}\""
fi
if [[ $mode == build ]]; then
  printf '%s\n' "$signature" > "$stage/stamp"
  mv -T "$stage/stamp" "$stamp"
fi
# Keep the old page available until its atomic replacement.
if [[ $html != null && -f $out.html ]]; then
  ln "$out.html" "$stage/old.html" 2>/dev/null || cp -p "$out.html" "$stage/old.html"
fi
publishing=1
if [[ -d $out ]]; then mv -T "$out" "$stage/old"; fi
mv -T "$stage/game" "$out"
if [[ $html != null ]] && ! mv -T "$stage/game.html" "$out.html"; then
  fail publish "Could not install the offline page."
fi
trap '' HUP INT TERM
printf '{"mode":"%s","directory":"%s","html":%s,"htmlSha256":%s}\n' "$mode" "$out" "$html" "$digest"
publishing=0
