#!/bin/bash
# Start a new game from games/starter, a small one that already runs.
# Usage: tools/new-game.sh <name> <title>
# Example: tools/new-game.sh moonrunner "Moon Runner"
set -euo pipefail
cd "$(dirname "$0")/.."
name="${1:-}" title="${2:-}"
if (( $# != 2 )) || [[ ! $name =~ ^[a-z][a-z0-9_]{1,30}$ || ! $title =~ ^[A-Za-z0-9][A-Za-z0-9\ \'!:,.-]*$ ]]; then
  echo "usage: $0 <name> <title>   (name: small letters, digits and _, title: letters, digits, spaces and ' ! : , . -)" >&2
  exit 1
fi
# Names that Blood or this repository already use for something else.
case " std core app web pack math main test as break const continue defer effect else enum extern fails false fn for if impl in let match mut namespace needs priv provide pub return self struct trait true type use where while " in
  *" $name "*) echo "\"$name\" is a reserved word. Pick another name." >&2; exit 1 ;;
esac
for taken in "$name" "${name}_rules" "${name}_web"; do
  if [[ -e games/$name ]] || grep -rqs --include=package.blood "name: \"$taken\"" core app web pack games; then
    echo "\"$name\" is taken. Pick another name." >&2
    exit 1
  fi
done
cp -r games/starter "games/$name"
while IFS= read -r -d '' f; do
  text=$(< "$f")
  text=${text//starter/"$name"}
  printf '%s\n' "${text//Starter/"$title"}" > "$f"
done < <(find "games/$name" -type f -print0)
sed -i "s|\"games/starter/web\"|&, \"games/$name\", \"games/$name/rules\", \"games/$name/web\"|" workspace.blood
sed -i "s|starter:starter|& $name:$name|" tools/build.sh
echo "games/$name is ready. The rules are in games/$name/rules/play.blood, the world in games/$name/scene.json."
echo "In the browser: tools/build-web.sh ${name}_web games/$name/scene.json $name \"$title\" && open dist/$name.html"
