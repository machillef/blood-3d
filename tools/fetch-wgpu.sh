#!/bin/bash
# Fetch the pinned wgpu-native release (headers and shared library) into app/wgpu/, checked by SHA-256.
# The verified archive stays in the user cache, so other checkouts and worktrees skip the download.
set -euo pipefail
cd "$(dirname "$0")/.."
version=v29.0.1.1
case "$(uname -m)" in
  x86_64)  arch=x86_64;  sum=95a4d90c071005a98d03eab348beaa6b07e16eb00d1dcdb9f8348f75eb97ec5a ;;
  aarch64) arch=aarch64; sum=015fcdf1dbae82e614a783cc38017e5399ae0927a889fe9b69c9b664bc61b47a ;;
  *) echo "wgpu-native: unsupported machine $(uname -m)" >&2; exit 1 ;;
esac
[[ -f app/wgpu/$version ]] && exit 0
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
cache=${XDG_CACHE_HOME:-$HOME/.cache}/blood-3d/wgpu
zip=$cache/$version-$arch.zip
if ! echo "$sum  $zip" | sha256sum -c --status - 2>/dev/null; then
  curl -fsSL -o "$tmp/wgpu.zip" "https://github.com/gfx-rs/wgpu-native/releases/download/$version/wgpu-linux-$arch-release.zip"
  echo "$sum  $tmp/wgpu.zip" | sha256sum -c --quiet -
  mkdir -p "$cache"
  # Rename within the cache so a parallel build never reads half an archive.
  part=$(mktemp "$cache/.part-XXXXXX")
  mv "$tmp/wgpu.zip" "$part"
  mv "$part" "$zip"
fi
unzip -q "$zip" -d "$tmp/sdk"
rm -rf app/wgpu
mkdir -p app/wgpu
find "$tmp/sdk" -name '*.h' -exec cp {} app/wgpu/ \;
find "$tmp/sdk" -name 'libwgpu_native.so' -exec cp {} app/wgpu/ \;
[[ -f app/wgpu/wgpu.h && -f app/wgpu/libwgpu_native.so ]] || { echo "wgpu-native: expected headers and library missing from archive" >&2; exit 1; }
touch "app/wgpu/$version"
