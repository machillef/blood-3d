// Offline Sunfin checks and single-batch benchmark. See docs/sprites.md.
import { chromium } from "playwright";
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";
import { pathToFileURL } from "node:url";

const html = resolve(process.argv[2] ?? "dist/sunfin.html");
const out = resolve(process.argv[3] ?? "build/sunfin");
mkdirSync(out, { recursive: true });
const software = !process.env.B3D_HEADED || !!process.env.B3D_SOFTWARE;
const browser = await chromium.launch({
  headless: !process.env.B3D_HEADED, chromiumSandbox: true, executablePath: process.env.B3D_CHROME,
  args: software ? ["--use-angle=swiftshader", "--enable-unsafe-swiftshader"] : [],
});
try {
  const page = await browser.newPage({ offline: true, viewport: { width: 1280, height: 720 }, deviceScaleFactor: 1 });
  const errors = [], shots = {};
  page.on("pageerror", e => errors.push(e.message));
  page.on("console", m => { if (m.type() === "error") errors.push(m.text()); });
  page.on("request", r => { if (/^https?:/.test(r.url())) errors.push(r.url()); });
  const url = pathToFileURL(html).href;
  await page.goto(url+"#manual");
  await page.waitForFunction(() => window.__B3D || document.querySelector("#loading-status").textContent.startsWith("Error:"));
  assert.deepEqual(errors, []);
  const renderer = await page.evaluate(() => {
    const gl = document.querySelector("#gl").getContext("webgl2");
    const ext = gl.getExtension("WEBGL_debug_renderer_info");
    return gl.getParameter(ext ? ext.UNMASKED_RENDERER_WEBGL : gl.RENDERER);
  });
  if (software) assert.match(renderer, /SwiftShader/i);
  const shot = async (name, ticks = 0, mode = "") => {
    const frame = await page.evaluate(({ ticks, mode }) => {
      const b = window.__B3D, gl = document.querySelector("#gl").getContext("webgl2");
      const upload = gl.bufferData;
      // Corrupt only the GPU stream. Keep the exact same tick, input and game state.
      if (mode) gl.bufferData = function(target, data, usage) {
        const copy = data.slice();
        for (let i = 12; i < copy.length; i += 12) {
          if (copy[i] !== 38 || copy[i+1] !== 38 || copy[i+2] !== 28) continue;
          if (mode === "hide") copy[i+11] = 0;
          if (mode === "reverse") {
            copy.set(data.subarray(i, i+12), i-12);
            copy.set(data.subarray(i-12, i), i);
          }
        }
        upload.call(gl,target,copy,usage);
      };
      try { b.advance(ticks); } finally { gl.bufferData = upload; }
      const pixel = (x,y) => {
        const rgb = new Uint8Array(4);
        gl.readPixels(x,gl.drawingBufferHeight-1-y,1,1,gl.RGBA,gl.UNSIGNED_BYTE,rgb);
        return [...rgb.slice(0,3)];
      };
      const state = b.tell();
      return { tick: state.tick, game: state.game, center: pixel(210,194), margin: pixel(20,30),
        tail: pixel(162,178), mirroredEye: pixel(822,202), error: gl.getError() };
    }, {ticks,mode});
    assert.equal(frame.error, 0);
    const path = resolve(out, name+".png");
    await page.screenshot({path});
    shots[name] = frame;
    return frame;
  };
  const start = await shot("start");
  const hidden = await shot("hidden",0,"hide");
  const reversed = await shot("reversed",0,"reverse");
  assert.deepEqual(start.center,[255,171,18]);
  assert.deepEqual(start.mirroredEye,[255,255,255]);
  assert.deepEqual(start.game,hidden.game);
  assert.deepEqual(start.game,reversed.game);
  assert.ok(hidden.center[0] < 200, JSON.stringify(hidden));
  // 60% glow × the centre texel's 238/255 coverage, now over opaque orange.
  assert.ok([255,208,67].every((v,i) => Math.abs(reversed.center[i]-v) <= 2), JSON.stringify(reversed));
  assert.deepEqual(await shot("restored"),start);
  const before = await shot("before-tail",4), after = await shot("after-tail",1);
  assert.notDeepEqual(before.tail,[69,29,67]);
  assert.deepEqual(after.tail,[69,29,67]);

  const step = n => page.evaluate(n => { __B3D.advance(n); return __B3D.tell().game; }, n);
  await page.mouse.click(164,160); // transparent corner of the first fish
  assert.equal((await step(1)).score,0);
  await page.mouse.click(218,196);
  assert.equal((await shot("catch",1)).game.score,1);
  await page.mouse.click(550,196);
  assert.equal((await shot("sting",1)).game.phase,"lost");
  await page.keyboard.press("r");
  assert.deepEqual(await step(1),start.game);
  for (const [x,y] of [[208,192],[856,208],[592,320],[340,452],[984,484]]) {
    await page.mouse.click(x,y);
    await step(1);
  }
  assert.equal((await shot("won")).game.phase,"won");
  await page.getByRole("button",{ name:"Play again" }).click();
  assert.deepEqual(await step(1),start.game);
  await page.setViewportSize({width:960,height:720});
  await page.evaluate(() => new Promise(requestAnimationFrame));
  assert.deepEqual((await shot("fitted")).margin,[11,21,48]);
  await page.mouse.click(156,234);
  assert.equal((await step(1)).score,1);
  assert.equal((await step(599)).phase,"lost");
  assert.equal(await page.locator("#menu-title").textContent(),"Time’s up!");
  await page.keyboard.press("r");
  await step(1);
  await page.setViewportSize({width:1280,height:720});
  await page.evaluate(() => new Promise(requestAnimationFrame));
  const restored = await page.evaluate(async () => {
    const canvas = document.querySelector("#gl");
    const ext = canvas.getContext("webgl2").getExtension("WEBGL_lose_context");
    if (!ext) return false;
    await new Promise((resolve,reject) => {
      const timeout = setTimeout(() => reject(new Error("WebGL restoration timed out")),10000);
      canvas.addEventListener("webglcontextrestored",() => { clearTimeout(timeout); resolve(); },{ once:true });
      canvas.addEventListener("webglcontextlost",() => requestAnimationFrame(() => ext.restoreContext()),{ once:true });
      ext.loseContext();
    });
    return true;
  });
  assert.deepEqual((await shot("after-reset")).center,start.center);

  const bench = await page.evaluate(() => {
    const gl = document.querySelector("#gl").getContext("webgl2"), b = window.__B3D;
    const sync = () => gl.readPixels(0,0,1,1,gl.RGBA,gl.UNSIGNED_BYTE,new Uint8Array(4));
    for (let i = 0; i < 12; i++) b.advance(1);
    sync();
    let draws = 0, uploads = 0;
    const instances = [], ms = [];
    for (const method of ["drawArrays","drawElements","drawArraysInstanced","drawElementsInstanced","texImage2D"]) {
      const call = gl[method].bind(gl);
      gl[method] = (...args) => {
        if (method === "texImage2D") uploads++; else draws++;
        if (method === "drawArraysInstanced") instances.push(args[3]);
        call(...args);
      };
    }
    for (let group = 0; group < 10; group++) {
      const t = performance.now();
      for (let i = 0; i < 12; i++) {
        b.advance(1);
        if (draws !== group*12+i+1) throw new Error("Expected one draw per frame");
      }
      sync();
      ms.push((performance.now()-t)/12);
    }
    return { frames: instances.length, draws, uploads, min: Math.min(...instances), max: Math.max(...instances),
      msPerFrame: ms.reduce((a,b) => a+b)/ms.length, groups:ms, error:gl.getError(), targets:b.targets() };
  });
  assert.equal(bench.frames,120);
  assert.equal(bench.draws,120);
  assert.equal(bench.uploads,0);
  assert.equal(bench.error,0);
  assert.deepEqual(bench.targets,{});
  assert.ok(bench.min >= 1000);

  await page.goto("about:blank");
  await page.goto(url);
  await page.waitForFunction(() => window.__B3D?.tell().tick > 5);
  await page.keyboard.press("r");
  await page.waitForFunction(t => __B3D.tell().tick > t, await page.evaluate(() => __B3D.tell().tick));
  await page.mouse.click(218,196);
  await page.waitForFunction(() => __B3D.tell().game.score === 1, null, { timeout:5000 });
  const live = await page.evaluate(() => __B3D.tell());
  await page.screenshot({path:resolve(out,"live.png")});
  assert.deepEqual(errors,[]);
  const report = { sha256:createHash("sha256").update(readFileSync(html)).digest("hex"),
    chromium:browser.version(), renderer, restored, live, bench, shots, errors };
  writeFileSync(resolve(out,"report.json"),JSON.stringify(report,null,2)+"\n");
  console.log(JSON.stringify({renderer,restored,live,bench,errors},null,2));
} finally {
  await browser.close();
}
