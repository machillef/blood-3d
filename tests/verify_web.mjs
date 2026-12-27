// Headless Chromium WebGL2 verification for pure-Blood b3d_web games.
// Usage: node tests/verify_web.mjs <dist/game.html> <out_dir> <lamplighter|sunstone|arcane|tempest|starter>
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { createRequire } from "node:module";
import { resolve } from "node:path";
import { pathToFileURL } from "node:url";
import { existsSync, mkdirSync, readFileSync } from "node:fs";

const require = createRequire(import.meta.url);
const { chromium } = require("playwright");

const htmlPath = resolve(process.argv[2] ?? "dist/lamplighter.html");
const outDir = resolve(process.argv[3] ?? "build/web-verify");
const mode = process.argv[4] ?? "lamplighter";
mkdirSync(outDir, { recursive: true });

const browser = await chromium.launch({
  headless: !process.env.B3D_HEADED,
  chromiumSandbox: true,
  executablePath: process.env.B3D_CHROME,
  args: [
    ...(!process.env.B3D_HEADED || process.env.B3D_SOFTWARE ? ["--use-angle=swiftshader", "--enable-unsafe-swiftshader"] : []),
    ...(process.env.B3D_NO_VSYNC ? ["--disable-gpu-vsync"] : []),
  ],
});

try {
  const page = await browser.newPage({ offline: true, viewport: { width: 1280, height: 720 } });
  const errors = [];
  page.on("request", r => { if (/^https?:/.test(r.url())) errors.push(r.url()); });
  page.setDefaultTimeout(30000);
  page.on("pageerror", (e) => errors.push(`pageerror: ${e.message}`));
  page.on("console", (m) => {
    if (m.type() === "error") errors.push(`console.error: ${m.text()}`);
  });

  if (process.env.B3D_LDR) await page.addInitScript(() => {
    const proto = WebGL2RenderingContext.prototype, get = proto.getExtension;
    proto.getExtension = function(name) { return /^EXT_color_buffer_(half_)?float$/.test(name) ? null : get.call(this, name); };
  });
  await page.goto(pathToFileURL(htmlPath).href + (mode === "starter" ? "#manual&debug" : "#manual"));
  await page.waitForFunction(() => !!window.__B3D, null, { timeout: 20000 });

  const initial = await page.evaluate(() => window.__B3D.tell());
  await page.screenshot({ path: resolve(outDir, `${mode}-start.png`) });

  if (mode === "starter") {
    // Starter uses the default environment without a probe. Medium
    // and High share a shader but the first Low frame needs its own.
    await page.setViewportSize({width: 480, height: 270});
    const warm = await page.evaluate(() => {
      const b = window.__B3D, gl = document.querySelector("#gl").getContext("webgl2");
      let frame = 0, linked = -1, used = -1;
      const link = gl.linkProgram.bind(gl), use = gl.useProgram.bind(gl);
      gl.linkProgram = p => {
        if (p.bloodName === "lit0") linked = frame;
        link(p);
      };
      gl.useProgram = p => {
        if (p?.bloodName === "lit0" && used < 0) used = frame;
        use(p);
      };
      b.quality("auto");
      for (; frame <= 45; frame++) b.frame(frame * 46);
      b.advance(2, true);
      const shown = document.querySelector("#perf-hash").textContent;
      return { linked, used, error: gl.getError(), shown, hash: b.tell().hash };
    });
    assert.ok(warm.linked >= 0 && warm.linked < warm.used, JSON.stringify(warm));
    assert.equal(warm.error, 0);
    assert.notEqual(warm.hash, initial.hash);
    assert.equal(warm.shown, "#" + warm.hash.slice(0, 8));
    assert.deepEqual(errors, []);
  } else if (mode === "lamplighter") {
    // Walk to standing lantern, light it, walk to hanging, light it, walk to barrel lantern, light it -> dawn!
    const states = await page.evaluate(() => {
      const hold = (keys, ticks) => {
        for (const k of keys) window.__B3D.key(k, true);
        window.__B3D.advance(ticks, false);
        for (const k of keys) window.__B3D.key(k, false);
      };
      const tap = (k) => {
        window.__B3D.key(k, true);
        window.__B3D.advance(1, false);
        window.__B3D.key(k, false);
      };
      // Exact winning sequence from night_tests.blood: "40 w, 1 e, 40 w, 1 e, 80 a, 20 w, 1 e"
      hold(["KeyW"], 40);
      tap("KeyE");
      window.__B3D.advance(1, true);
      const after1 = window.__B3D.tell();
      hold(["KeyW"], 40);
      tap("KeyE");
      window.__B3D.advance(1, true);
      const after2 = window.__B3D.tell();
      hold(["KeyA"], 80);
      hold(["KeyW"], 20);
      tap("KeyE");
      window.__B3D.advance(1, true);
      const after3 = window.__B3D.tell();
      return { after1, after2, after3 };
    });
    await page.screenshot({ path: resolve(outDir, `${mode}-lit.png`) });

    // Let dawn rise for 180 ticks
    const dawn = await page.evaluate(() => {
      window.__B3D.advance(180, true);
      return window.__B3D.tell();
    });
    await page.screenshot({ path: resolve(outDir, `${mode}-dawn.png`) });

    const bench = await page.evaluate(() => {
      const t0 = performance.now();
      window.__B3D.advance(300, false);
      const ms = performance.now() - t0;
      return { ticks: 300, totalMs: Number(ms.toFixed(2)), avgTickMs: Number((ms / 300).toFixed(4)) };
    });

    console.log(JSON.stringify({ mode, initial, states, dawn, bench, errors }, null, 2));
    if (errors.length > 0) process.exit(1);
    if (!dawn.game.won || dawn.game.burning !== 3) {
      console.error("Expected full dawn win with all 3 lanterns burning");
      process.exit(1);
    }
  } else if (mode === "sunstone") {
    const combat25d = await page.evaluate(() => {
      const hold = (keys, ticks) => {
        for (const k of keys) window.__B3D.key(k, true);
        window.__B3D.advance(ticks, false);
        for (const k of keys) window.__B3D.key(k, false);
      };
      const tap = (k) => {
        window.__B3D.key(k, true);
        window.__B3D.advance(1, false);
        window.__B3D.key(k, false);
      };
      // Build Arcane Spire (1), Ember Brazier (2), call Wave 1 (n)
      tap("Digit1");
      tap("Digit2");
      tap("KeyN");
      // Walk toward center, fire Solar Bolts, let wave engage
      hold(["KeyA", "KeyW"], 24);
      window.__B3D.advance(150, false);
      // Fire a Solar Bolt & trigger Solar Nova right as enemies cluster!
      window.__B3D.move(0.42, 0.50);
      window.__B3D.click(0.42, 0.50, 0);
      tap("KeyQ");
      window.__B3D.advance(8, true);
      return window.__B3D.tell();
    });
    await page.screenshot({ path: resolve(outDir, `${mode}-25d-combat.png`) });

    // Toggle to 3D Perspective Orbit (C), let combat continue into Wave 2 & build Frost Obelisk (3)!
    const combat3d = await page.evaluate(() => {
      const tap = (k) => {
        window.__B3D.key(k, true);
        window.__B3D.advance(1, false);
        window.__B3D.key(k, false);
      };
      tap("KeyC");
      window.__B3D.advance(180, false);
      tap("Digit3");
      tap("KeyN");
      window.__B3D.advance(120, false);
      // Fire a bolt for dynamic spell light
      tap("Space");
      window.__B3D.advance(4, true);
      return window.__B3D.tell();
    });
    await page.screenshot({ path: resolve(outDir, `${mode}-3d-orbit.png`) });

    const bench = await page.evaluate(() => {
      const t0 = performance.now();
      window.__B3D.advance(300, false);
      const ms = performance.now() - t0;
      return { ticks: 300, totalMs: Number(ms.toFixed(2)), avgTickMs: Number((ms / 300).toFixed(4)) };
    });

    console.log(JSON.stringify({ mode, initial, combat25d, combat3d, bench, errors }, null, 2));
    if (errors.length > 0) process.exit(1);
    if (!initial.game.iso || combat3d.game.iso) {
      console.error("Expected 2.5D ortho initially and 3D perspective after C toggle");
      process.exit(1);
    }
    if (combat25d.game.turrets < 2 || combat3d.game.kills < 1) {
      console.error("Expected built turrets and defeated enemies");
      process.exit(1);
    }
  } else if (mode === "tempest") {
    const step = async (ticks, shot) => {
      const state = await page.evaluate((n) => {
        window.__B3D.advance(n, true);
        return window.__B3D.tell();
      }, ticks);
      if (shot) await page.screenshot({ path: resolve(outDir, `tempest-${shot}.png`) });
      return state;
    };
    assert.equal(initial.game.phase, "intro");
    assert.equal((await step(210, "ready")).game.phase, "ready");
    await page.locator("#menu-items button").click();
    assert.equal((await step(1, "play")).game.phase, "play");
    // The second click queues the next trip before the magnet has put its load down.
    await page.mouse.click(337, 386);
    assert.equal((await step(89, "lift")).game.lifting, true);
    await page.mouse.click(469, 239);
    assert.equal((await step(150)).game.cells, 2);
    await page.mouse.click(915, 355);
    assert.ok((await step(1)).game.waypoints > 1);
    assert.equal((await step(254, "return")).game.cells, 3);
    await page.mouse.click(730, 145);
    const won = await step(300, "won");
    assert.equal(won.game.phase, "won");
    assert.equal(won.game.waypoints, 0);
    await page.locator("#hud-buttons button").click();
    assert.equal((await step(1)).game.clock, 0);
    assert.equal((await step(121, "warning")).game.cells, 0);
    const hit = await step(59, "strike");
    assert.equal(hit.game.hull, 2);
    const lost = await step(413, "lost");
    assert.equal(lost.game.phase, "lost");
    if (existsSync("build/tempest")) {
      const native = JSON.parse(execFileSync("build/tempest", ["--keys", "1 _, 179"]));
      assert.deepEqual({ tick: hit.tick, hash: hit.hash, camera: hit.camera, game: hit.game }, native);
    }
    assert.equal(await page.evaluate(() => document.querySelector("#gl").getContext("webgl2").getError()), 0);
    assert.deepEqual(errors, []);
    console.log(JSON.stringify({ mode, won, hit, lost, errors }, null, 2));
  } else if (mode === "arcane") {
    const config = await page.evaluate(() => {
      const b = window.__B3D, gl = document.querySelector("#gl").getContext("webgl2");
      const initial = b.quality(), hash = b.tell().hash;
      const targets = {};
      // Finish each draw before replacing its attachments. On software
      // WebGL the entire preset and diagnostic sweep can queue tens of
      // seconds of work before the first readback and lose the context.
      const pixel = new Uint8Array(4);
      const draw = () => {
        b.advance(0, true);
        gl.readPixels(gl.drawingBufferWidth >> 1, gl.drawingBufferHeight >> 1, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, pixel);
        if (gl.isContextLost() || pixel[3] !== 255) throw Error("Missing opaque frame during the quality sweep");
        return pixel[0] + pixel[1] + pixel[2];
      };
      for (const level of ["ultra", "high", "low", "auto", "medium"]) {
        b.quality(level);
        draw();
        targets[level] = b.targets();
      }
      let scatter = 0;
      b.quality("high");
      for (const view of ["normal","depth","ao","shadow","roughness","indirect","albedo","bloom","haze","lights","lit"]) {
        b.view(view);
        const light = draw();
        if (view === "haze") scatter = light;
      }
      b.quality(initial);
      b.advance(0,true);
      // A trial must use the scene readers, and leave no state behind
      // even if the second half of a valid sun change is malformed.
      const sample = () => {
        const p = new Uint8Array(16*16*4);
        gl.readPixels(gl.drawingBufferWidth/2|0, gl.drawingBufferHeight/2|0,
                      16, 16, gl.RGBA, gl.UNSIGNED_BYTE, p);
        return p.reduce((s,v) => s+v, 0);
      };
      const original = sample();
      b.relight({sun:{intensity:0},environment:{exposure:0.02}});
      if (sample() >= original) throw Error("Lighting trial did not darken the scene");
      let rejected = false;
      try { b.relight({sun:{intensity:0},environment:{contrast:9}}); }
      catch (e) { rejected = e instanceof RangeError && e.message.includes("contrast"); }
      b.advance(0,true);
      if (!rejected || sample() !== original) throw Error("A trial leaked into the game");
      return { targets, scatter, same: hash === b.tell().hash, error: gl.getError(), hdr: !!(gl.getExtension("EXT_color_buffer_float") || gl.getExtension("EXT_color_buffer_half_float")) };
    });
    assert.ok(config.same);
    assert.equal(config.error, 0);
    assert.deepEqual(config.targets.auto[2], config.targets.high[2]);
    assert.equal(!!config.targets.high[8], config.hdr);
    assert.equal(!!config.targets.low[8], false);
    assert.equal(!!config.targets.low[13], false);
    assert.equal(!!config.targets.medium[13], true);
    assert.deepEqual(config.targets.high[16], [512, 512]);
    assert.deepEqual(config.targets.low[16], config.targets.high[16]);
    assert.ok(config.targets.low[2][0] < config.targets.high[2][0]);
    assert.deepEqual(config.targets.ultra[14], [96, 768]);
    assert.deepEqual(config.targets.high[25], [576, 192]);
    assert.ok(!config.targets.medium[25] && !config.targets.low[25]);
    assert.ok(!config.targets.high[26], "discard temporary probe faces after filtering");
    assert.deepEqual(config.targets.ultra[2], [2560, 1440]);
    assert.deepEqual(config.targets.ultra[20], config.targets.ultra[2]);
    assert.ok(!config.targets.high[20] && !config.targets.ultra[13]);
    assert.deepEqual(config.targets.high[2], [1280, 720]);
    for (const level of ["medium", "high", "ultra"]) {
      assert.deepEqual(config.targets[level][21], [640, 360]);
      assert.deepEqual(config.targets[level][22], [640, 360]);
    }
    assert.ok(!config.targets.low[21] && !config.targets.low[22]);
    assert.deepEqual(config.targets.ultra[9], config.targets.high[9]);
    if (config.hdr) {
      assert.deepEqual(config.targets.ultra[8], [640, 360]);
      assert.deepEqual(config.targets.ultra[19], [320, 180]);
    }
    assert.deepEqual(config.targets.high[18], [256, 256]);
    assert.equal(!!config.targets.high[19], config.hdr);
    assert.equal(config.scatter > 0, config.hdr);
    if (config.hdr) {
      assert.deepEqual(config.targets.high[19], [214, 120]);
      assert.deepEqual(config.targets.medium[19], [214, 120]);
      assert.deepEqual(config.targets.low[19], [165, 93]);
    } else {
      assert.ok(!config.targets.medium[19] && !config.targets.low[19]);
    }
    if (process.env.B3D_LDR) assert.ok(!config.hdr && !config.targets.ultra[15]);
    // With a real mouse: the buttons of the page, and a circle in the world.
    const step = (ticks) => page.evaluate((n) => { window.__B3D.advance(n, true); return window.__B3D.tell().game; }, ticks);
    const press = async (key) => {
      await page.locator(`#hud button[data-key="${key.charCodeAt()}"]:visible`).click();
      return step(2);
    };
    assert.equal((await press("m")).phase, "campaign");
    await page.locator('#hud button[data-key="100"]').click();
    const scout = await page.evaluate(() => {
      const b = window.__B3D, before = b.tell().hash;
      b.advance(2, false);
      const state = b.tell();
      b.advance(0, true);
      return { before, state, drawn: b.tell().hash };
    });
    assert.notEqual(scout.state.hash, scout.before);
    assert.equal(scout.state.hash, scout.drawn);
    const scouting = scout.state.game;
    assert.equal(scouting.chapter, 2);
    assert.equal(scouting.unlocked, 1);
    assert.ok(await page.locator('#menu-items button[data-key="110"]').isDisabled());
    const water = await page.evaluate(() => {
      const b = window.__B3D, gl = document.querySelector("#gl").getContext("webgl2");
      const initial = b.quality();
      const targets = level => { b.quality(level); b.advance(0, true); return b.targets(); };
      const high = targets("high"), ultra = targets("ultra"), medium = targets("medium");
      targets(initial);
      return { high, ultra, medium, error: gl.getError() };
    });
    assert.equal(water.error, 0);
    for (const [level, divisor] of [["high", 4], ["ultra", 2]]) {
      assert.deepEqual(water[level][17], water.high[2].map(n => Math.ceil(n / divisor)));
    }
    assert.ok(!water.medium[17]);
    // A restored context has no programs, extensions, textures or buffers.
    // Restore while a secondary camera is active, without a simulation tick.
    const recovered = await page.evaluate(async () => {
      const b = window.__B3D, canvas = document.querySelector("#gl");
      const gl = canvas.getContext("webgl2"), loss = gl.getExtension("WEBGL_lose_context");
      if (!loss) return "unsupported";
      const once = type => new Promise((resolve, reject) => {
        const timeout = setTimeout(() => reject(new Error(type)), 10000);
        canvas.addEventListener(type, e => { clearTimeout(timeout); resolve(e); }, { once: true });
      });
      const quality = b.quality();
      b.quality("high");
      b.advance(0, true);
      const before = b.tell(), pixel = canvas.toDataURL();
      const lost = once("webglcontextlost");
      // Lose the context inside a Wasm call, when the tier switch
      // reallocates the shadow target. A JS throw here strands the game.
      const create = gl.createFramebuffer;
      gl.createFramebuffer = function() {
        delete gl.createFramebuffer;
        const fb = create.call(this);
        loss.loseContext();
        return fb;
      };
      b.quality("low");
      b.advance(0, true);
      b.quality("high");
      if (!(await lost).defaultPrevented) return "unhandled";
      const ready = once("webglcontextrestored");
      // Wait until the browser has finished dispatching the loss event.
      setTimeout(() => loss.restoreContext(), 0);
      await ready;
      const same = before.hash === b.tell().hash && before.tick === b.tell().tick;
      b.advance(0, true);
      const match = pixel === canvas.toDataURL() && gl.getError() === 0 && !!b.targets()[17];
      b.quality(quality);
      b.advance(0, true);
      return same && match;
    });
    assert.ok(recovered === "unsupported" || recovered === true, String(recovered));
    assert.ok(!water.high[21] && !water.high[22]);
    await page.screenshot({ path: resolve(outDir, "arcane-harbor.png") });
    assert.equal((await press("b")).chapter, 1);
    await page.locator('#menu-items button[data-key="110"]').focus();
    await page.keyboard.press("Enter");
    const opened = await step(54);  // Follow the camera out to the board.
    const first = await page.evaluate(() => window.__B3D.sound().heard);
    await page.mouse.click(574, 441);
    await step(2);
    const frost = page.locator('#menu-items button[data-key="51"]');
    await frost.hover();
    const preview = await step(4);
    assert.equal(preview.towers, 0);
    assert.equal(preview.gold, opened.gold);
    assert.equal(await frost.getAttribute("aria-keyshortcuts"), "3");
    assert.ok(await frost.locator("small").isVisible());
    await page.screenshot({ path: resolve(outDir, `${mode}-preview.png`) });
    const built = await press("1");
    await press("n");
    await step(180);
    const paused = await press("p");
    assert.equal(paused.phase, "pause");
    assert.deepEqual(await step(120), paused);
    await press("p");
    // The first shot leaves a strip of recent damage behind the fill.
    // It should recede while the next shot is still in flight.
    const hit = await page.evaluate(() => {
      function meter(ticks) {
        window.__B3D.advance(ticks, true);
        const bar = document.querySelector(".wbar");
        const before = getComputedStyle(bar, "::before");
        return {
          fill: new DOMMatrixReadOnly(getComputedStyle(bar.querySelector("i")).transform).a,
          trail: before.content === "none" ? 0 : new DOMMatrixReadOnly(before.transform).a
        };
      }
      return [meter(117), meter(9)];
    });
    assert.ok(hit[0].fill > 0 && hit[0].fill === hit[1].fill &&
      hit[0].trail > hit[1].trail && hit[1].trail > hit[0].fill, JSON.stringify(hit));
    // Pick the second scarab while shots are in flight. The first
    // keeps its damage bar, the second gets the only focus marker.
    await page.mouse.click(489, 255);
    const focus = await step(1);
    assert.equal(focus.marked, 3);
    assert.equal(await page.locator(".wbar.marked:visible").count(), 1);
    assert.match(await page.locator("#hud-banner").innerText(), /Focus fire.*scarab/);
    await page.mouse.click(574, 441);
    assert.equal((await step(1)).marked, 3);
    const sell = page.locator('#hud button[data-key="120"]');
    assert.ok(await sell.isVisible());
    await page.mouse.click(640, 593);
    assert.equal((await step(1)).marked, 3);
    assert.ok(!await sell.isVisible());
    await page.mouse.click(489, 255, { button: "right" });
    assert.equal((await step(1)).marked, 0);
    assert.equal(await page.locator(".wbar.marked:visible").count(), 0);
    const fought = await step(720 - 117 - 9 - 4);
    await page.mouse.click(574, 441);
    await step(2);
    await page.screenshot({ path: resolve(outDir, `${mode}-tower.png`) });
    await page.locator('#hud button[data-key="120"]').click({ button: "right" });
    const kept = await step(2);
    const sold = await press("x");
    console.log(JSON.stringify({ mode, initial, built, fought, sold, errors }, null, 2));
    if (errors.length > 0) process.exit(1);
    if (opened.phase !== "play" || kept.towers !== 1) {
      console.error("Expected Enter to press the focused button, and the right button to press none");
      process.exit(1);
    }
    const sound = await page.evaluate(() => window.__B3D.sound());
    if (!first.clear || sound.music !== "theme" || !sound.heard.build || !sound.heard.arcane || !sound.heard.pop) {
      console.error("Expected the music and the sounds of the first press, building, shooting and beating", JSON.stringify(sound));
      process.exit(1);
    }
    if (built.towers !== 1 || built.gold !== 110 || fought.kills < 1 || sold.towers !== 0) {
      console.error("Expected a tower built, enemies beaten and the tower sold, all with the mouse");
      process.exit(1);
    }
    // Aim at a point on the path. Toggle just the projector for a second
    // draw of the same tick and check its footprint in the final image.
    await press("q");
    await page.mouse.click(551, 327);
    const impact = await page.evaluate(() => {
      const b = window.__B3D, gl = document.querySelector("#gl").getContext("webgl2");
      const draw = gl.drawArraysInstanced, elements = gl.drawElements;
      const quality = b.quality();
      b.quality("high");
      let straight = null;
      gl.drawElements = function(...args) {
        if (straight == null && gl.isEnabled(gl.BLEND) && gl.isEnabled(gl.STENCIL_TEST)) {
          straight = gl.getParameter(gl.BLEND_SRC_RGB) === gl.SRC_ALPHA;
        }
        elements.apply(this, args);
      };
      const read = () => {
        const pixels = new Uint8Array(320*280*4);
        gl.readPixels(391,253,320,280,gl.RGBA,gl.UNSIGNED_BYTE,pixels);
        return pixels;
      };
      try {
        // At the peak, isolate light caught by smoke from the light
        // on the ground, the sparks and the flash itself.
        b.advance(56,true);
        const lit = read();
        // A circular wave has no preferred world axis. Turn its quad
        // through 180 degrees, then remove the bend for a negative control.
        const wave = scale => {
          gl.drawArraysInstanced = function(...args) {
            if (gl.getParameter(gl.CURRENT_PROGRAM)?.bloodName === "comp") {
              const quads = new Float32Array(args[3]*12);
              gl.getBufferSubData(gl.ARRAY_BUFFER, 0, quads);
              for (let j=0; j<quads.length; j+=12) if (quads[j+11] > 0) {
                for (const k of [4,5,6,8,9,10]) quads[j+k] *= scale;
              }
              gl.bufferSubData(gl.ARRAY_BUFFER, 0, quads);
            }
            draw.apply(this,args);
          };
          b.advance(0,true);
          const pixels = read();
          let delta = 0;
          for (let i=0; i<lit.length; i++) if (Math.abs(lit[i]-pixels[i]) > 4) delta++;
          return delta;
        };
        const rotated = wave(-1), removed = wave(0);
        gl.drawArraysInstanced = function(...args) {
          const program = gl.getParameter(gl.CURRENT_PROGRAM);
          if (program?.bloodName === "mote") {
            gl.uniform4fv(gl.getUniformLocation(program,"u_lamps"), new Float32Array(48*4));
          }
          draw.apply(this,args);
        };
        b.advance(0,true);
        const unlit = read();
        let warmer = 0;
        for (let i=0; i<lit.length; i+=4) {
          if (lit[i] - unlit[i] > 4) warmer++;
        }
        gl.drawArraysInstanced = draw;
        b.advance(29,true);
        const on = read();
        const fog = {environment:{fog:[0,1]}};
        b.relight(fog);
        const veiled = read();
        const skip = new Set(["decal"]);
        gl.drawArraysInstanced = function(...args) {
          if (!skip.has(gl.getParameter(gl.CURRENT_PROGRAM)?.bloodName)) draw.apply(this, args);
        };
        b.advance(0,true);
        const off = read();
        let changed = 0;
        for (let i=0; i<on.length; i+=4) {
          if (Math.abs(on[i]-off[i])+Math.abs(on[i+1]-off[i+1])+Math.abs(on[i+2]-off[i+2]) > 18) changed++;
        }
        // The projector and ash must both disappear in opaque fog.
        skip.add("mote");
        b.relight(fog);
        const blank = read();
        let leak = 0;
        for (let i=0; i<blank.length; i++) leak = Math.max(leak,Math.abs(blank[i]-veiled[i]));
        return { changed, warmer, rotated, removed, straight, leak, error: gl.getError() };
      } finally {
        gl.drawArraysInstanced = draw;
        gl.drawElements = elements;
        b.quality(quality);
      }
    });
    assert.equal(impact.error, 0);
    assert.equal(impact.straight, true, JSON.stringify(impact));
    assert.ok(impact.warmer > 100, JSON.stringify(impact));
    assert.ok(impact.removed > 100 && impact.rotated < impact.removed * .05, JSON.stringify(impact));
    assert.ok(impact.leak <= 2, JSON.stringify(impact));
    assert.ok(impact.changed > 700 && impact.changed < 40000, JSON.stringify(impact));
    // A normal replay never writes to either player or test storage. The opt-in
    // slot exercises real browser reloads without touching a player's records.
    assert.equal(await page.evaluate(() => localStorage.getItem("blood-3d.test")), null);
    await page.goto("about:blank");
    const again = async () => {
      await page.waitForFunction(() => !!window.__B3D, null, { timeout: 30000 });
      return press("n");
    };
    await page.goto(pathToFileURL(htmlPath).href + "#manual&save");
    await again();
    // Force two over-budget windows on the live clock. A pointer at
    // the same screen position must still reach the centre pad when
    // Auto presents only part of the backing store.
    const fit = await page.evaluate(() => {
      const b = window.__B3D, pixel = new Uint8Array(4);
      const gl = document.querySelector("#gl").getContext("webgl2");
      b.quality("auto");
      for (let i = 0; i <= 40; ++i) {
        b.frame(i*46);
        // The clock is synthetic. Wait for each actual draw as in the preset sweep.
        gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, pixel);
        if (gl.isContextLost() || pixel[3] !== 255) throw Error(`Missing Auto frame ${i}`);
      }
      return [b.targets()[2], gl.drawingBufferWidth, gl.getError()];
    });
    assert.deepEqual(fit, [[1152,648],1280,0]);
    await page.mouse.click(574, 441);
    await step(2);
    await press("1");
    await press("n");
    await step(150);
    await page.reload();
    const resumed = await again();
    assert.deepEqual([resumed.wave, resumed.towers, resumed.gold, resumed.fighting], [0, 1, 110, false]);
    await press("p");
    const restart = await press("r");
    assert.deepEqual([restart.towers, restart.gold], [0, 170]);

    // The wave counter is also an action. Inspect a flying pack, then
    // return to the same build window without starting a wave.
    const waves = page.locator("#hud-stats button");
    assert.equal(await waves.getAttribute("aria-keyshortcuts"), "I");
    assert.ok(await waves.locator("small").isVisible());
    await waves.hover();
    await step(60);
    assert.equal(await page.locator("#hud-hint:not(.hidden),#hud-banner:not(.hidden)").count(), 1);
    assert.equal((await press("i")).phase, "scout");
    assert.equal(await page.locator("#menu-guide b").textContent(), "86 HP");
    const arrow = page.locator('#menu-items button[data-key="100"]');
    const x = await arrow.boundingBox();
    await press("d");
    const y = await arrow.boundingBox();
    assert.ok(Math.abs(x.x-y.x) < 1 && Math.abs(x.y-y.y) < 1);
    assert.equal((await press("d")).scout_wave, 3);
    const air = page.locator("#menu-guide .item").filter({ hasText: "6 × bloodwing" });
    assert.ok((await air.locator("small").textContent()).includes("Pyro"));
    const back = await press("i");
    assert.deepEqual([back.phase, back.wave, back.gold], ["play", 0, 170]);
    await page.evaluate(() => localStorage.setItem("blood-3d.test", "{"));
    await page.reload();
    assert.equal((await again()).towers, 0);
    // Leave the road undefended through the first draft. The result
    // identifies the last leak and retries from the wave's build window.
    await press("n");
    assert.equal((await step(4500)).phase, "boon");
    await press("1");
    const breach = await step(2000);
    assert.deepEqual([breach.phase, breach.wave, breach.breach], ["lost", 3, "bloodwing"]);
    assert.match(await page.locator("#menu-guide").textContent(), /bloodwing.*Pyro/);
    assert.ok(await page.locator("#menu-guide small").isVisible());
    const retry = await press("n");
    assert.deepEqual([retry.phase, retry.wave, retry.fighting, retry.lives], ["play", 2, false, 2]);
    assert.ok(await page.locator("#menu-guide").isHidden());
    await page.addInitScript(() => {
      Object.defineProperty(window, "localStorage", { get() { throw new DOMException("Storage disabled"); } });
    });
    await page.reload();
    assert.equal((await again()).phase, "play");
    assert.equal((await press("p")).phase, "pause");
    assert.match(await page.locator("#menu-caption").innerText(), /storage unavailable/i);
    assert.deepEqual(errors, []);

    // Exercise the host imports with a synthetic bank on a separate audio clock.
    const audio = await browser.newPage();
    await audio.setContent(readFileSync(new URL("../web/host/index.html", import.meta.url), "utf8"));
    const host = readFileSync(new URL("../web/host/host.js", import.meta.url), "utf8");
    await audio.addScriptTag({ content: host.split("boot().catch")[0] });
    const mix = await audio.evaluate(async () => {
      // 100 ms of mono PCM with distinct files so decodeAudioData can detach each input.
      const wav = new Uint8Array(44 + 9600);
      const view = new DataView(wav.buffer);
      wav.set(enc.encode("RIFF....WAVEfmt ....................data"));
      for (const [i,n] of [[4,9636],[16,16],[24,48000],[28,96000],[40,9600]]) view.setUint32(i,n,true);
      for (const [i,n] of [[20,1],[22,1],[32,2],[34,16]]) view.setUint16(i,n,true);
      for (let i=0; i<4800; i++) view.setInt16(44+2*i,1000*Math.sin(i/10),true);
      const sounds = { low:{priority:1}, legacy:{polyphony:0}, loud:{cooldown:0,priority:90,polyphony:32},
        cue:{cooldown:0,priority:100,polyphony:1,duck:12,bus:"ui"} };
      bank = { manifest:{sounds, music:{loop:{}}}, files:{} };
      for (const [file, entry] of Object.entries({...sounds,...bank.manifest.music})) {
        entry.files = [{file}];
        bank.files[file] = wav.slice();
      }
      await decodeBank();
      window.AudioContext = class extends OfflineAudioContext {
        constructor() { super(2,48000,48000); }
        // Let the host schedule procedural effects before offline rendering begins.
        get state() { return "running"; }
      };
      wasm = {memory:{buffer:new ArrayBuffer(16)}};
      const play = id => {
        new Uint8Array(wasm.memory.buffer).set(enc.encode(id));
        calls.audio_play(0,id.length,1,0,id === "cue" ? 0.875 : 1);
      };
      wanted = "loop";
      unlockAudio();
      play("legacy"); play("legacy");
      for (let i=0; i<31; i++) play("loud");
      play("low"); play("cue"); play("cue");
      const ids = [...voices].map(v => v.id);
      const rate = [...voices].find(v => v.id === "cue").source.playbackRate.value;
      calls.audio_muted(true);
      volume("master",0.5);
      const muted = actx.suspend(0.05), recovered = actx.suspend(0.5);
      const done = actx.startRendering();
      await muted;
      const duck = ducking.gain.value;
      calls.audio_muted(false);
      volume("sfx",0);
      volume("music",0);
      await actx.resume();
      await recovered;
      const masterLevel = master.gain.value, recovery = ducking.gain.value;
      calls.audio_tone(0,440,440,0.1,1,0);
      calls.audio_noise(1000,0.1,1,0);
      await actx.resume();
      const pcm = (await done).getChannelData(0);
      const peak = (start,end) => Math.max(...pcm.slice(start,end).map(Math.abs));
      return {heard,ids,rate,duck,recovery,masterLevel,muted:peak(0,2200),audible:peak(3000,4800),sfx:peak(24000,32000)};
    });
    assert.deepEqual(mix.heard,{legacy:1,loud:31,cue:2});
    assert.equal(mix.ids.length,32);
    assert.equal(mix.rate,0.875);
    assert.equal(mix.ids.filter(id => id === "cue").length,1);
    assert(!mix.ids.includes("legacy"));
    assert(mix.duck < 0.26 && mix.recovery > 0.99);
    assert(Math.abs(mix.masterLevel - 0.5) < 0.001);
    assert(mix.muted === 0 && mix.audible > 0.001 && mix.sfx < 0.00001, JSON.stringify(mix));
    await audio.close();
  } else {
    console.log(JSON.stringify({ mode, initial, errors }, null, 2));
    if (errors.length > 0) process.exit(1);
  }
} finally {
  await browser.close();
}
