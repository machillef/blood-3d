#!/bin/bash
# Use --external DIR for a new repository or omit it for an in-tree example.
set -euo pipefail
dest=
if [[ ${1:-} == --external ]]; then
  dest=$(realpath -m -- "${2:?expected an empty destination directory}")
  shift 2
fi
cd "$(dirname "$0")/.."
name="${1:-}" title="${2:-}"
if (( $# != 2 )) || [[ ! $name =~ ^[a-z][a-z0-9_]{1,30}$ || ! $title =~ ^[A-Za-z0-9][A-Za-z0-9\ \'!:,.-]*$ ]]; then
  echo "usage: $0 [--external DIR] <name> <title>   (name: small letters, digits and _, title: letters, digits, spaces and ' ! : , . -)" >&2
  exit 1
fi
case " std core app web pack math image main test as break const continue defer effect else enum extern fails false fn for if impl in let match mut namespace needs priv provide pub return self struct trait true type use where while " in
  *" $name "*) echo "\"$name\" is a reserved word. Pick another name." >&2; exit 1 ;;
esac
packages=(core app cli web pack)
if [[ -z $dest ]]; then packages+=(games); fi
for taken in "$name" "${name}_rules" "${name}_web"; do
  if [[ -z $dest && -e games/$name ]] || grep -rqs --include=package.blood "name: \"$taken\"" "${packages[@]}"; then
    echo "\"$name\" is taken. Pick another name." >&2
    exit 1
  fi
done

game="games/$name"
starter=games/starter
if [[ -n $dest ]]; then
  [[ -n ${BLOOD_ENV:-} ]] && . "$BLOOD_ENV"
  command -v blood >/dev/null || { echo "Install Blood before creating a project." >&2; exit 1; }
  if [[ $dest/ == "$PWD/"* || ( -e $dest && ! -d $dest ) ]] ||
     [[ -d $dest && -n $(find "$dest" -mindepth 1 -maxdepth 1 ! -name .git -print -quit) ]]; then
    echo "Choose an empty directory outside the engine." >&2
    exit 1
  fi
  if [[ -e $dest/.git || -L $dest/.git ]]; then
    # An empty working tree can still have staged files or a previous history.
    if [[ ! -d $dest/.git || -L $dest/.git ]] || git -C "$dest" rev-parse --verify -q HEAD >/dev/null ||
       ! git -C "$dest" diff --cached --quiet; then
      echo "Use an empty directory or a fresh git init with an empty index." >&2
      exit 1
    fi
  fi
  revision=$(git rev-parse --verify HEAD)
  repo=https://github.com/machillef/blood-3d.git
  mkdir -p -- "$dest"
  if [[ ! -e $dest/.git ]]; then git init -q -b main "$dest"; fi
  # Seed the submodule from this commit, including in a shallow CI checkout.
  # The game records only its public upstream URL and the Git commit.
  git -c advice.detachedHead=false clone --quiet --no-local --depth 1 "$PWD" "$dest/engine"
  cd "$dest"
  git -C engine switch --quiet --detach "$revision"
  git -C engine remote set-url origin "$repo"
  # A detached shallow source can yield an origin without any fetch refspec.
  git -C engine config --replace-all remote.origin.fetch '+refs/heads/*:refs/remotes/origin/*'
  git submodule add -q "$repo" engine
  git config -f .gitmodules submodule.engine.shallow true
  git add .gitmodules
  git submodule absorbgitdirs engine
  game=game
  starter=engine/games/starter
  # Use the pinned engine's compiler, even if the source checkout has local edits.
  pin=$(grep -E '^ +toolchain: "[0-9]+\.[0-9]+\.[0-9]+"$' engine/workspace.blood)
  cat > workspace.blood <<EOF
Workspace {
$pin
    members: [
        "engine/core", "engine/app", "engine/cli", "engine/web", "engine/pack"
        "game", "game/rules", "game/web"
    ]
}
EOF
  cat > build.sh <<'EOF'
#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
if [[ ${1:-} == restore ]]; then git submodule update --init -- engine; fi
[[ -x engine/tools/build.sh ]] || { echo "Run ./build.sh restore to fetch blood-3d." >&2; exit 1; }
EOF
  printf 'exec engine/tools/build.sh --game %s "$@"\n' "$name" >>build.sh
  chmod +x build.sh
  printf 'build/\ndist/\n.blood/\nnode_modules/\n' >.gitignore
fi

cp -r "$starter" "$game"
while IFS= read -r -d '' f; do
  text=$(< "$f")
  text=${text//games\/starter\//"$game/"}
  text=${text//starter/"$name"}
  printf '%s\n' "${text//Starter/"$title"}" > "$f"
done < <(find "$game" -type f \( -name '*.blood' -o -name scene.json \) -print0)
if [[ -n $dest ]]; then
  blood pkg lock
  echo "Created $dest with blood-3d $revision. Commit the generated files, .gitmodules and engine together."
  echo "From the game directory run ./build.sh test, ./build.sh web or ./build.sh"
else
  sed -i "s|\"games/starter/web\"|&, \"games/$name\", \"games/$name/rules\", \"games/$name/web\"|" workspace.blood
  echo "games/$name is ready. The rules are in games/$name/rules/play.blood, the world in games/$name/scene.json."
  echo "In the browser: tools/build-web.sh ${name}_web games/$name/scene.json $name \"$title\" && open dist/$name.html"
fi
