#!/bin/bash
# Shared by Studio smoke and release builds. Only package public runtime files.
set -euo pipefail
dest=${1:?Expected a new Studio staging directory}
mkdir "$dest"
mkdir -p "$dest/ui/node_modules/f3d" "$dest/licenses"
cp build/b3d-studio build/studio.wasm README.md LICENSE CREDITS.md docs/studio.md "$dest/"
cp studio/launch.sh "$dest/blood-studio"
cp studio/ui/{index.html,studio.css,studio.js,studio-f3d.js} web/host/gl.js "$dest/ui/"

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
curl -fsSL --retry 3 https://registry.npmjs.org/f3d/-/f3d-4.0.1.tgz -o "$tmp/f3d.tgz"
echo "ed1e942142b43d4d4dadf4feec93e7b5cf4cfb1afcd3fc58b687e3cef8fb5891  $tmp/f3d.tgz" | sha256sum -c --quiet
tar -xzf "$tmp/f3d.tgz" -C "$dest/ui/node_modules/f3d" --strip-components=1 \
  package/dist/f3d.js package/dist/f3d.wasm package/LICENSE.md package/package.json
cp "$dest/ui/node_modules/f3d/LICENSE.md" "$dest/licenses/F3D.md"

# F3D's npm tarball only includes its own BSD notice. See CREDITS.md for
# the upstream Wasm recipe, versions and instructions for replacing the module.
while read -r hash name source; do
  curl -fsSL --retry 3 "https://raw.githubusercontent.com/$source" -o "$dest/licenses/$name"
  echo "$hash  $dest/licenses/$name" | sha256sum -c --quiet
done <<'NOTICES'
0b630f52d8b65a600337dd9992e95f6c010b410d85ff68801afeb4574f8ed902 F3D-third-party.md f3d-app/f3d/2770a5b90e89ea6939501810c8410386cc3f4fff/THIRD_PARTY_LICENSES.md
11232448be82e0ea2c2c66219c2e36389f42249894070ee10c549ff182fc08b6 VTK.txt Kitware/VTK/dbb73e9cc80d20821ae63949c5f80e72fa5ea240/Copyright.txt
7fc2014f4b819cf558dc9b14298b1ca21b2960f84ee2d2edc6267939d86eac1b HDF5.txt Kitware/VTK/dbb73e9cc80d20821ae63949c5f80e72fa5ea240/ThirdParty/hdf5/vtkhdf5/LICENSE
21195d410708b82757d3e34c3a40c427f6e59339da862e9480d4fcdc79b7a1bd Assimp.txt assimp/assimp/v6.0.5/LICENSE
d3709b0fb4b8a94bbb1d02b8a2e484f258b0d9c5c5a01f940391f3fe662cd1a4 Draco.txt google/draco/1.5.7/LICENSE
5aec868f669e384a22372a4e8a1a6cd7d44c64cd451f960ca69cc170d1e13acf WebP.txt webmproject/libwebp/v1.6.0/COPYING
e237fa56668030e928551ddd60f05df5fe957f75eab874bbd017e085ed722e7c OCCT-LGPL.txt Open-Cascade-SAS/OCCT/V8_0_0/LICENSE_LGPL_21.txt
04580a884ea6cea294402649ff7b5cbb167d47462d1340a4ed33e550db10a81b OCCT-exception.txt Open-Cascade-SAS/OCCT/V8_0_0/OCCT_LGPL_EXCEPTION.txt
1f256ecad192880510e84ad60474eab7589218784b9a50bc7ceee34c2b91f1d5 web-ifc.md ThatOpen/engine_web-ifc/0.77/LICENSE.md
620a78084fc7ca97c0b5dea9abf891f3ffcadfdbf305276f099c9c4e12fc1d86 Emscripten.txt emscripten-core/emscripten/6.0.4/LICENSE
NOTICES
