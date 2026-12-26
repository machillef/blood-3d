// Headless Chromium WebGL2 verification for pure-Blood b3d_web games.
// Usage: node tests/verify_web.mjs <dist/game.html> <out_dir> <lamplighter|sunstone|arcane|arcane-visual|tempest>
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { createRequire } from "node:module";
import { resolve } from "node:path";
import { pathToFileURL } from "node:url";
import { existsSync, mkdirSync, readFileSync } from "node:fs";
import { verifyArcane } from "../games/arcane/verify.mjs";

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
  args: ["--use-angle=swiftshader", "--enable-unsafe-swiftshader"],
});

try {
  const page = await browser.newPage({ viewport: { width: 1280, height: 720 } });
  const errors = [];
  page.on("pageerror", (e) => errors.push(`pageerror: ${e.message}`));
  page.on("console", (m) => {
    if (m.type() === "error") errors.push(`console.error: ${m.text()}`);
  });

  await page.goto(pathToFileURL(htmlPath).href + "#manual");
  await page.waitForFunction(() => !!window.__B3D, null, { timeout: 20000 });

  const initial = await page.evaluate(() => window.__B3D.tell());
  await page.screenshot({ path: resolve(outDir, `${mode}-start.png`) });

  if (mode === "arcane-visual") {
    await verifyArcane(page, pathToFileURL(htmlPath).href, outDir, errors);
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
    if (process.env.B3D_VERIFY_NATIVE !== "0" && existsSync("build/tempest")) {
      const native = JSON.parse(execFileSync("build/tempest", ["--keys", "1 _, 179"]));
      assert.deepEqual({ tick: hit.tick, hash: hit.hash, game: hit.game }, native);
    }
    assert.equal(await page.evaluate(() => document.querySelector("#gl").getContext("webgl2").getError()), 0);
    assert.deepEqual(errors, []);
    console.log(JSON.stringify({ mode, won, hit, lost, errors }, null, 2));
  } else if (mode === "arcane") {
    // With a real mouse: the buttons of the page, and a circle in the world.
    const step = (ticks) => page.evaluate((n) => { window.__B3D.advance(n, true); return window.__B3D.tell().game; }, ticks);
    const press = async (key) => { await page.locator(`#hud button[data-key="${key.charCodeAt()}"]`).click(); return step(2); };
    await step(2);
    await page.locator("#menu-items button").focus();
    await page.keyboard.press("Enter");
    const opened = await step(2);
    const first = await page.evaluate(() => window.__B3D.sound().heard);
    await page.mouse.click(574, 441);
    await step(2);
    const built = await press("1");
    const fought = (await press("n"), await step(900));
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
    // Exercise the host imports with a synthetic bank on a separate audio clock.
    const audio = await browser.newPage();
    await audio.setContent('<canvas id="gl"></canvas>');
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
        calls.audio_play(0,id.length,1,0);
      };
      wanted = "loop";
      unlockAudio();
      play("legacy"); play("legacy");
      for (let i=0; i<31; i++) play("loud");
      play("low"); play("cue"); play("cue");
      const ids = [...voices].map(v => v.id);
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
      return {heard,ids,duck,recovery,masterLevel,muted:peak(0,2200),audible:peak(3000,4800),sfx:peak(24000,32000)};
    });
    assert.deepEqual(mix.heard,{legacy:1,loud:31,cue:2});
    assert.equal(mix.ids.length,32);
    assert.equal(mix.ids.filter(id => id === "cue").length,1);
    assert(!mix.ids.includes("legacy"));
    assert(mix.duck < 0.26 && mix.recovery > 0.99);
    assert(Math.abs(mix.masterLevel - 0.5) < 0.001);
    assert(mix.muted === 0 && mix.audible > 0.001 && mix.sfx < 0.00001, JSON.stringify(mix));
    await audio.close();
    await page.goto("about:blank");
    await page.goto(pathToFileURL(htmlPath).href + "#manual");
    await page.waitForFunction(() => window.__B3D);
    await verifyArcane(page, pathToFileURL(htmlPath).href, outDir, errors);
  } else {
    console.log(JSON.stringify({ mode, initial, errors }, null, 2));
    if (errors.length > 0) process.exit(1);
  }
} finally {
  await browser.close();
}
