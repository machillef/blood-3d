# Blood Studio

The standalone Linux package includes the unmodified JavaScript and WebAssembly
runtime from [F3D 4.0.1](https://www.npmjs.com/package/f3d/v/4.0.1)
(BSD-3-Clause). See `licenses/` in the archive for notices. The Blood renderer
works independently. F3D and its dependencies retain their own licenses.

F3D uses facilities provided by **Open CASCADE Technology** under the LGPL
2.1 with the Open CASCADE exception. It also includes web-ifc under MPL 2.0.
The upstream source, patches and build instructions are available here:

- [F3D source and WebAssembly build](https://github.com/f3d-app/f3d/blob/v4.0.1/doc/dev/14-BUILD_WASM.md)
- [Dependency versions](https://github.com/f3d-app/f3d/blob/v4.0.1/.github/workflows/versions.json)
  and [Wasm image recipe and patches](https://github.com/f3d-app/f3d-docker-images/tree/f4ce539d4575823903c82196235d0cd09d9f7e1e/webassembly)
- [OCCT 8.0.0](https://github.com/Open-Cascade-SAS/OCCT/tree/V8_0_0)
  and [web-ifc 0.77](https://github.com/ThatOpen/engine_web-ifc/tree/0.77)

To rebuild F3D, run `F3D_DOCKER_TIMESTAMP=20261016_1 npm run build` from its
v4.0.1 source tree with Docker and npm. To modify dependencies, build the
corresponding image from the recipe above with the changed sources first.
Replace `f3d.js` and `f3d.wasm` together in `ui/node_modules/f3d/dist/` and
restart Studio. The Blood executable needs no changes.
