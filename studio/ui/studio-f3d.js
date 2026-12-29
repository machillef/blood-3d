// Optional f3d@4.0.1. One engine, no interactor or second playback clock.
export async function createF3D(canvas) {
  const { default: init } = await import(`./f3d.js${new URL(import.meta.url).search}`);
  const registered = customElements.get("f3d-viewer");
  const mod = await init();
  // 4.0.1 only runs plugin autoload when registering the custom element.
  // A fresh Wasm instance after a trap needs its own readers.
  if (registered) mod.Engine.autoloadPlugins();
  let engine, options, view, camera, animation;
  // Fluent setters return borrowed references. Deleting them invalidates
  // engine-owned objects (including Options on the very next setter).
  const set = (key, value) => options.setAsString(key, String(value));
  let key, last;
  return {
    load(asset, bytes, index) {
      if (asset.external) throw new Error("F3D requires a self-contained GLB.");
      const next = `${asset.digest || asset.id}:${index}`;
      if (key === next) return;
      key = last = null;
      // In 4.0.1 clear() alone retains importer allocations across loads.
      engine?.delete();
      engine = mod.Engine.create(`#${canvas.id}`);
      const scene = engine.getScene();
      options = engine.getOptions();
      view = engine.getWindow();
      camera = view.getCamera();
      animation = scene.getAnimation();
      set("render.effect.antialiasing.mode", "fxaa");
      set("render.light.intensity", 3);
      // The reader resolves animation indices on import, even for a clip change.
      set("scene.animation.indices", Math.max(0, index));
      scene.addBuffer(bytes);
      if (index >= 0) {
        const names = animation.getNames();
        if (names.length !== asset.clips.length || animation.getName() !== names[index]) {
          throw new Error("F3D could not select this clip.");
        }
      }
      key = next;
    },
    draw(game, width, height, depth) {
      const { eye, target, fov } = game.camera;
      const stamp = [game.time, ...eye, ...target, fov, width, height, depth, game.backdrop].join("/");
      if (last === stamp) return;
      if (view.width !== width || view.height !== height) view.setSize(width, height);
      set("render.effect.display_depth", depth);
      set("render.background.color", ["#545963", "#a0a2a8", "#15171a"][game.backdrop]);
      // Blood grounds and scales the actor; F3D works in source GLB coordinates.
      const source = ([x, y, z]) => [x / game.scale, y / game.scale + game.sole, z / game.scale];
      camera.position = source(eye);
      camera.focalPoint = source(target);
      camera.viewUp = [0, 1, 0];
      camera.viewAngle = fov;
      if (game.duration > 0) animation.loadTime(game.time);
      // After replacing the engine on the same canvas, 4.0.1 can sample the
      // wrong texels on its first draw. Resolve that draw before caching a pose.
      if (!last) view.render();
      if (!view.render()) throw new Error("F3D could not render this scene.");
      last = stamp;
    },
  };
}
