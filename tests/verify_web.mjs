// Headless Chromium WebGL2 verification for pure-Blood b3d_web games.
// Usage: node tests/verify_web.mjs <dist/game.html> <out_dir> <lamplighter|sunstone|probe|tempest|starter>
import { checkAuto, checkImpact, checkPresets, checkWater } from "../tools/web-checks.mjs";
import { checkStarterMotion } from "./starter_motion.mjs";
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
assert.ok(["lamplighter", "sunstone", "tempest", "starter", "probe"].includes(mode), "Unknown browser scenario: " + mode);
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

  const ldr = process.env.B3D_LDR && (() => {
    const proto = WebGL2RenderingContext.prototype, get = proto.getExtension;
    proto.getExtension = function(name) { return /^EXT_color_buffer_(half_)?float$/.test(name) ? null : get.call(this, name); };
  });
  if (ldr) await page.addInitScript(ldr);
  await page.goto(pathToFileURL(htmlPath).href + (mode === "starter" ? "#manual&debug" : "#manual"));
  await page.waitForFunction(() => !!window.__B3D, null, { timeout: 20000 });

  const initial = await page.evaluate(() => window.__B3D.tell());
  await page.screenshot({ path: resolve(outDir, `${mode}-start.png`) });

  if (mode === "starter") {
    // Starter uses the default environment without a probe. Medium
    // and High share a shader but the first Low frame needs its own.
    await page.setViewportSize({width: 480, height: 270});
    await page.evaluate(() => new Promise(requestAnimationFrame));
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
    const trial = await page.evaluate(() => {
      const b = window.__B3D, gl = document.querySelector("#gl").getContext("webgl2");
      const pixels = () => {
        const { drawingBufferWidth: w, drawingBufferHeight: h } = gl;
        const bytes = new Uint8Array(w*h*4);
        gl.readPixels(0, 0, w, h, gl.RGBA, gl.UNSIGNED_BYTE, bytes);
        return bytes;
      };
      b.advance(0);
      const state = b.tell(), before = pixels();
      const body = {id:"body",material:{color:"#ff0080",glow:"#ff0080",strength:8}};
      b.relight({nodes:[body]});
      const changed = pixels().reduce((n,c,i) => n + (Math.abs(c-before[i]) > 32), 0);
      let rejected = false;
      try { b.relight({sun:{intensity:0},nodes:[body,{id:"misspelled"}]}); }
      catch (e) { rejected = e instanceof RangeError && e.message.includes("misspelled"); }
      b.advance(0);
      const after = b.tell();
      return { changed, rejected, same: pixels().every((c,i) => c === before[i]),
        held: state.hash === after.hash && state.tick === after.tick, error: gl.getError() };
    });
    assert.ok(trial.changed > 80 && trial.rejected && trial.same && trial.held && !trial.error, JSON.stringify(trial));
    assert.deepEqual(errors, []);

    // Watch the live context on the packed page. Count resume requests too:
    // the state can still read "suspended" while a resume is pending.
    await page.evaluate(() => {
      window.AudioContext = class extends AudioContext {
        constructor(...args) { super(...args); window.liveAudio = this; }
        resumes = 0;
        resume() { this.resumes++; return super.resume(); }
      };
    });
    const setHidden = hidden => page.evaluate(hidden => {
      Object.defineProperty(document, "hidden", { configurable: true, value: hidden });
      document.dispatchEvent(new Event("visibilitychange"));
    }, hidden);
    const setLost = lost => page.evaluate(lost => new Promise((resolve, reject) => {
      const canvas = document.querySelector("#gl");
      const gl = canvas.getContext("webgl2");
      if (lost) window.loss = gl.getExtension("WEBGL_lose_context");
      if (!window.loss) throw Error("Context loss unavailable");
      const type = lost ? "webglcontextlost" : "webglcontextrestored";
      const timeout = setTimeout(() => reject(Error(type)), 10000);
      canvas.addEventListener(type, () => {
        clearTimeout(timeout);
        if (gl.isContextLost() !== lost) reject(Error(`Unexpected graphics state after ${type}`));
        else resolve();
      }, { once: true });
      if (lost) window.loss.loseContext();
      else window.loss.restoreContext();
    }), lost);
    const waitAudio = state => page.waitForFunction(s => window.liveAudio?.state === s, state);
    const audioState = () => page.evaluate(() => [window.liveAudio.state, window.liveAudio.resumes]);
    await setHidden(true);
    await page.keyboard.press("a");
    assert.equal(await page.evaluate(() => !!window.liveAudio), false, "first press while hidden");
    await setHidden(false);
    await page.keyboard.press("a");
    await waitAudio("running");
    await setHidden(true);
    await waitAudio("suspended");
    const paused = await audioState();
    await setLost(true);
    await setHidden(false);
    assert.deepEqual(await audioState(), paused, "show during graphics loss");
    await page.keyboard.press("a");
    assert.deepEqual(await audioState(), paused, "key during graphics loss");
    await setLost(false);
    await waitAudio("running");
    await setLost(true);
    await waitAudio("suspended");
    const lost = await audioState();
    await setHidden(true);
    await setLost(false);
    await page.evaluate(() => window.__B3D.click(0.5, 0.5));
    assert.deepEqual(await audioState(), lost, "restore and pointer while hidden");
    await setHidden(false);
    await waitAudio("running");
    await page.evaluate(() => { delete document.hidden; });
    assert.deepEqual(errors, []);

    await checkStarterMotion(browser, htmlPath, outDir, ldr);

    // Exercise the host imports with a synthetic bank on a separate audio clock.
    const audio = await browser.newPage();
    await audio.setContent(readFileSync(new URL("../web/host/index.html", import.meta.url), "utf8"));
    const host = ["gl.js", "host.js"].map(name => readFileSync(new URL(`../web/host/${name}`, import.meta.url), "utf8")).join("");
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
      const cue = [...voices].find(v => v.id === "cue").source;
      const rate = cue.playbackRate.value;
      const ended = new Promise(resolve => cue.addEventListener("ended", resolve, { once:true }));
      calls.audio_muted(true);
      volume("master",0.5);
      const muted = actx.suspend(0.05), released = actx.suspend(0.15), recovered = actx.suspend(0.5);
      const done = actx.startRendering();
      await muted;
      const duck = ducking.gain.value;
      calls.audio_muted(false);
      volume("sfx",0);
      volume("music",0);
      await actx.resume();
      // The cue ends at ~114 ms. Offline rendering can race past the
      // main-thread ended handler that schedules the gain recovery.
      await released;
      await Promise.race([ended, new Promise((_, reject) =>
        setTimeout(() => reject(Error("Missing cue end")), 5000))]);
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
    assert(mix.duck < 0.26 && mix.recovery > 0.99, JSON.stringify(mix));
    assert(Math.abs(mix.masterLevel - 0.5) < 0.001);
    assert(mix.muted === 0 && mix.audible > 0.001 && mix.sfx < 0.00001, JSON.stringify(mix));
    await audio.close();
    console.log(JSON.stringify({ mode, warm, trial, mix, errors }));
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
    assert.deepEqual(errors, []);
    assert.equal(dawn.game.won, true);
    assert.equal(dawn.game.burning, 3);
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
    assert.deepEqual(errors, []);
    assert.equal(initial.game.iso, true);
    assert.equal(combat3d.game.iso, false);
    assert.ok(combat25d.game.turrets >= 2);
    assert.ok(combat3d.game.kills >= 1);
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
  } else if (mode === "probe") {
    const step = n => page.evaluate(ticks => {
      window.__B3D.advance(ticks, true);
      return window.__B3D.tell();
    }, n);
    const caption = page.locator("#hud-stats small");
    assert.equal(await caption.innerText(), "Energy");
    for (const [width, height] of [[800, 450], [1280, 720]]) {
      await page.setViewportSize({ width, height });
      // Playwright can report the new viewport before the resize event
      // has reached Wasm. Check the rendered size on each side of the change.
      const size = await page.evaluate(async () => {
        await new Promise(requestAnimationFrame);
        window.__B3D.advance(0, true);
        return window.__B3D.targets()[2];
      });
      assert.deepEqual(size, [width * 2, height * 2]); // Ultra supersamples both probe viewports.
      const box = await caption.boundingBox();
      assert.ok(box && box.x >= 0 && box.x + box.width <= width && box.y >= 0 && box.y + box.height <= height);
    }
    await checkPresets(page);
    const lens = page.locator('#hud-buttons button[data-key="102"]');
    const note = lens.locator("small");
    await page.mouse.move(50, 180);
    assert.ok(await note.isHidden());
    await page.keyboard.press("Tab");
    await lens.focus();
    assert.ok(await note.isVisible());
    await lens.hover();
    const preview = await step(1);
    assert.equal(preview.game.hover, 102);
    assert.equal(preview.game.focused, true);
    // A track above f32's exact integer range must survive the Wasm bridge.
    const small = page.locator(`.wbar.marked[data-track="${0xffffffe1}"]`);
    const full = await page.locator(".wbar:not([data-track])").boundingBox();
    const bar = await small.boundingBox(), leader = await small.locator("b").boundingBox();
    assert.ok(bar.width === full.width/2 && bar.y + bar.height < full.y);
    assert.ok(leader.height > 0 && Math.abs(leader.y + leader.height - full.y - full.height/2) < 1);
    await lens.click();
    const pool = await step(2);
    assert.equal(pool.game.focused, false);
    assert.equal(await page.locator(".wbar[data-track]").count(), 0);
    assert.notEqual(pool.hash, initial.hash);
    await checkWater(page);
    await checkAuto(page);
    // Real input still hits the plane's centre after Auto has changed resolution.
    await page.mouse.click(640, 360);
    const impact = await checkImpact(page, { x: 640, y: 360, ticks: 12 });
    const fired = (await step(0)).game;
    assert.equal(fired.clicks, 1);
    assert.ok(fired.at.every(n => Math.abs(n) < .001), JSON.stringify(fired));
    // A repeated game sees the button under the player's pointer.
    await page.mouse.move(50, 180);
    await page.evaluate(() => window.__B3D.share.start());
    await lens.hover();
    await page.waitForFunction(() => window.__B3D.tell().game.hover === 102);
    const hovers = await page.evaluate(() => {
      const tape = window.__B3D.share.stop();
      window.__B3D.advance(1);
      const away = window.__B3D.tell().game.hover;
      window.__B3D.share.repeat({ ticks: tape.ticks, tape: tape.log });
      return [away, window.__B3D.tell().game.hover];
    });
    assert.deepEqual(hovers, [0, 102]);
    assert.deepEqual(await page.evaluate(() => Object.keys(localStorage).filter(k =>
      k === "blood-3d.test" || k.startsWith("blood-3d.save."))), []);
    await page.goto("about:blank");
    await page.goto(pathToFileURL(htmlPath).href + "#manual&save");
    await page.waitForFunction(() => !!window.__B3D);
    assert.equal((await step(0)).game.restored, false);
    await page.mouse.click(640, 360);
    assert.equal((await step(1)).game.clicks, 1);
    await page.reload();
    await page.waitForFunction(() => !!window.__B3D);
    assert.equal((await step(0)).game.restored, true);
    assert.deepEqual(errors, []);
    console.log(JSON.stringify({ mode, impact, fired, errors }));
  }
} finally {
  await browser.close();
}
