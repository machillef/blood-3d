#!/bin/bash
# Standalone launcher for Blood Studio (no Blood compiler required).
set -euo pipefail

usage() {
  cat <<'USAGE'
Usage: blood-studio [OPTIONS] [PATH...]
  --port N             Loopback port (default: 4173; 0 = ephemeral)
  --dir PATH           Additional folder to scan recursively for .glb or explicit .glb file (repeatable)
  --no-vault           Skip calling blood-vault
  --app                Open in standalone chromeless desktop app window (default on Linux if Chromium available)
  --browser            Force opening in the default desktop browser tab via xdg-open
  --no-open            Start server without launching a window
  --install-desktop    Install XDG icon and .desktop launcher for Blood Studio and exit
  --uninstall-desktop  Remove XDG icon and .desktop launcher for Blood Studio and exit
  -h, --help           Show usage
  PATH...              Positional folder or .glb paths (same as --dir PATH)
USAGE
}

here=$(cd "$(dirname "$0")" && pwd)
caller_pwd=$PWD
xdg_data="${XDG_DATA_HOME:-$HOME/.local/share}"
xdg_cache="${XDG_CACHE_HOME:-$HOME/.cache}"

desktop_icon="$xdg_data/icons/hicolor/scalable/apps/blood-studio.svg"
desktop_file="$xdg_data/applications/blood-studio.desktop"

install_desktop() {
  mkdir -p "$(dirname "$desktop_icon")" "$(dirname "$desktop_file")"
  cat >"$desktop_icon" <<'SVG'
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128" width="128" height="128">
  <rect x="8" y="8" width="112" height="112" rx="24" fill="#181c24" stroke="#2f3848" stroke-width="4"/>
  <polygon points="64,24 98,44 64,64 30,44" fill="#e04f5f"/>
  <polygon points="30,44 64,64 64,104 30,84" fill="#9c2c3c"/>
  <polygon points="98,44 64,64 64,104 98,84" fill="#46c2e0"/>
  <polyline points="64,24 98,44 98,84 64,104 30,84 30,44 64,24" fill="none" stroke="#f2f6fc" stroke-width="3" stroke-linejoin="round"/>
  <line x1="64" y1="64" x2="64" y2="104" stroke="#f2f6fc" stroke-width="2.5" opacity="0.8"/>
  <line x1="30" y1="44" x2="64" y2="64" stroke="#f2f6fc" stroke-width="2.5" opacity="0.8"/>
  <line x1="98" y1="44" x2="64" y2="64" stroke="#f2f6fc" stroke-width="2.5" opacity="0.8"/>
</svg>
SVG
  cat >"$desktop_file" <<DESKTOP
[Desktop Entry]
Type=Application
Name=Blood Studio
Comment=Pure-Blood 3D Animation & Lookdev Studio
Exec="$here/blood-studio" --port 0 --app %F
Icon=blood-studio
Terminal=false
Categories=Graphics;3DGraphics;Development;
StartupWMClass=blood-studio
MimeType=model/gltf-binary;
DESKTOP
  if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database "$(dirname "$desktop_file")" >/dev/null 2>&1 || true
  fi
  echo "Installed icon: $desktop_icon"
  echo "Installed desktop entry: $desktop_file"
}

uninstall_desktop() {
  rm -f "$desktop_icon" "$desktop_file"
  if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database "$(dirname "$desktop_file")" >/dev/null 2>&1 || true
  fi
  echo "Removed Blood Studio desktop entry and icon."
}

port="4173"
no_vault=0
no_open=0
open_mode="app"
do_install=0
do_uninstall=0
dirs=()
parse_opts=1

resolve_input_path() {
  local d="$1"
  [[ "$d" = /* ]] || d="$caller_pwd/$d"
  dirs+=("$d")
}

while (( $# > 0 )); do
  if (( parse_opts == 1 )); then
    case "$1" in
      --)
        parse_opts=0
        shift
        ;;
      --port)
        (( $# >= 2 )) || { echo "Error: --port requires a numeric argument." >&2; exit 1; }
        port="$2"
        shift 2
        ;;
      --port=*)
        port="${1#*=}"
        shift
        ;;
      --dir)
        (( $# >= 2 )) || { echo "Error: --dir requires a path argument." >&2; exit 1; }
        resolve_input_path "$2"
        shift 2
        ;;
      --dir=*)
        resolve_input_path "${1#*=}"
        shift
        ;;
      --no-vault)
        no_vault=1
        shift
        ;;
      --app)
        open_mode="app"
        shift
        ;;
      --browser)
        open_mode="browser"
        shift
        ;;
      --no-open)
        no_open=1
        shift
        ;;
      --install-desktop)
        do_install=1
        shift
        ;;
      --uninstall-desktop)
        do_uninstall=1
        shift
        ;;
      -h|--help)
        usage
        exit 0
        ;;
      -*)
        echo "Error: unknown option '$1'. Run with --help for usage." >&2
        exit 1
        ;;
      *)
        resolve_input_path "$1"
        shift
        ;;
    esac
  else
    resolve_input_path "$1"
    shift
  fi
done

if (( do_install == 1 )); then
  install_desktop
  exit 0
fi
if (( do_uninstall == 1 )); then
  uninstall_desktop
  exit 0
fi

find_chromium() {
  local cand
  for cand in google-chrome-stable chromium chromium-browser helium-browser brave-browser vivaldi-stable; do
    if command -v "$cand" >/dev/null 2>&1; then
      command -v "$cand"
      return 0
    fi
  done
  return 1
}

server_args=(--port "$port" --print-url --ui-dir "$here/ui" --wasm "$here/studio.wasm")
if (( no_vault == 1 )); then
  server_args+=(--no-vault)
fi
for d in "${dirs[@]}"; do
  server_args+=(--dir "$d")
done

tmp_dir=$(mktemp -d "${TMPDIR:-/tmp}/blood-studio.XXXXXX")
fifo="$tmp_dir/startup.fifo"
mkfifo "$fifo"
server_pid=""
app_pid=""

cleanup() {
  local rc=$?
  if [[ -n "$app_pid" ]] && kill -0 "$app_pid" 2>/dev/null; then
    kill "$app_pid" 2>/dev/null || true
    wait "$app_pid" 2>/dev/null || true
  fi
  if [[ -n "$server_pid" ]] && kill -0 "$server_pid" 2>/dev/null; then
    kill "$server_pid" 2>/dev/null || true
    wait "$server_pid" 2>/dev/null || true
  fi
  rm -rf "$tmp_dir"
  exit "$rc"
}
trap cleanup INT TERM EXIT

"$here/b3d-studio" "${server_args[@]}" >"$fifo" &
server_pid=$!

startup_line=""
if ! IFS= read -r startup_line <"$fifo"; then
  echo "Error: b3d-studio failed to start." >&2
  exit 1
fi

url=$(printf '%s' "$startup_line" | sed -n 's/.*"url":"\([^"]*\)".*/\1/p')

echo "Blood Animation & Lookdev Studio: ${url:-$startup_line}"

if (( no_open == 0 )) && [[ -n "$url" ]] && [[ -n ${DISPLAY:-} || -n ${WAYLAND_DISPLAY:-} ]]; then
  if [[ "$open_mode" == "app" ]] && browser=$(find_chromium); then
    app_profile="$xdg_cache/blood-3d/studio-app-profile"
    mkdir -p "$app_profile"
    chmod 700 "$app_profile" 2>/dev/null || true
    app_start=$SECONDS
    "$browser" \
      --app="$url" \
      --class=blood-studio \
      --user-data-dir="$app_profile" \
      --no-first-run \
      --no-default-browser-check \
      >/dev/null 2>&1 &
    app_pid=$!
    wait "$app_pid" || true
    app_pid=""
    if (( SECONDS - app_start >= 2 )); then
      exit 0
    fi
  elif command -v xdg-open >/dev/null 2>&1; then
    nohup xdg-open "$url" >/dev/null 2>&1 &
  fi
fi

wait "$server_pid"
