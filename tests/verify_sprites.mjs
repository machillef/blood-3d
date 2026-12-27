// Offline Sunfin checks and single-batch benchmark. See docs/sprites.md.
import { chromium } from "playwright";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";
import { pathToFileURL } from "node:url";
import { deflateSync } from "node:zlib";

const [input,output] = process.argv.slice(2).filter(arg => arg !== "--no-bench");
const html = resolve(input ?? "dist/sunfin.html");
const out = resolve(output ?? "build/sunfin-web");
const mixedHtml = resolve(out,"mixed.html");
mkdirSync(out, { recursive: true });

// Give the exact same offline game the renderer suite's two-colour GLB.
// Only the mounted files change; keep the original Wasm, host and CSS.
function mixedPage() {
  const wall = JSON.parse(execFileSync("python3", ["-B","-c",`
import json, sys
from pathlib import Path
from test_program import light_chart
print(json.dumps(light_chart(Path(sys.argv[1]))))
`,out], {cwd:new URL(".",import.meta.url)}));
  const scene = { blood3d:1, name:"Sunfin", nodes:[wall], floor:{show:false}, sun:{intensity:0},
    camera:{eye:[0,1,7],target:[0,1,0],ortho:1},
    environment:{zenith:"#000000",horizon:"#000000",ambient:0,bloom:0,contact:0,haze:0,clouds:0,probe:1} };
  const source = readFileSync(html,"utf8");
  const data = source.match(/<script type="application\/json" id="b3d-bundle">([^<]+)<\/script>/)?.[1];
  assert.ok(data,"Expected a single-file Sunfin build");
  const bundle = JSON.parse(data);
  const embed = bytes => (bundle.deflate ? deflateSync(bytes) : bytes).toString("base64");
  bundle.files[bundle.scene] = embed(Buffer.from(JSON.stringify(scene)));
  bundle.files[wall.shape.file] = embed(readFileSync(resolve(out,wall.shape.file)));
  writeFileSync(mixedHtml,source.replace(data,() => JSON.stringify(bundle)));
  return pathToFileURL(mixedHtml).href;
}

const software = !process.env.B3D_HEADED || !!process.env.B3D_SOFTWARE;
const browser = await chromium.launch({
  headless: !process.env.B3D_HEADED, chromiumSandbox: true, executablePath: process.env.B3D_CHROME,
  args: software ? ["--use-angle=swiftshader", "--enable-unsafe-swiftshader"] : [],
});
try {
  const page = await browser.newPage({ offline: true, viewport: { width: 1280, height: 720 }, deviceScaleFactor: 1 });
  const errors = [], shots = {}, restorations = [];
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
  let points = { center:[210,194], margin:[20,30], tail:[162,178], mirroredEye:[822,202] };
  const shot = async (name, ticks = 0, mode = "") => {
    const frame = await page.evaluate(async ({ ticks, mode, points }) => {
      const b = window.__B3D, canvas = document.querySelector("#gl"), gl = canvas.getContext("webgl2");
      const saved = { bufferData:gl.bufferData, drawElements:gl.drawElements,
        drawElementsInstanced:gl.drawElementsInstanced, drawArraysInstanced:gl.drawArraysInstanced };
      // Corrupt only the GPU stream. Keep the exact same tick, input and game state.
      if (["hide","reverse","bounds"].includes(mode)) gl.bufferData = function(target, data, usage) {
        const copy = data.slice();
        for (let i = 12; i < copy.length; i += 12) {
          if (copy[i] !== 38 || copy[i+1] !== 38 || copy[i+2] !== 28) continue;
          if (mode === "hide") copy[i+11] = 0;
          if (mode === "bounds") copy.set([38,44.625,28,4,122,180,1,1],i);
          if (mode === "reverse") {
            copy.set(data.subarray(i, i+12), i-12);
            copy.set(data.subarray(i-12, i), i);
          }
        }
        saved.bufferData.call(gl,target,copy,usage);
      };
      if (mode === "no-board") gl.drawElements = gl.drawElementsInstanced = () => {};
      if (mode === "no-sprites") gl.drawArraysInstanced = () => {};
      if (mode === "reset") {
        // Read the host's first restored draw, without an extra advance to repair it.
        const ext = gl.getExtension("WEBGL_lose_context");
        if (!ext) throw new Error("Context restoration requires WEBGL_lose_context");
        await new Promise((resolve,reject) => {
          const timeout = setTimeout(() => reject(new Error("WebGL restoration timed out")),10000);
          canvas.addEventListener("webglcontextrestored",() => { clearTimeout(timeout); resolve(); },{ once:true });
          canvas.addEventListener("webglcontextlost",() => requestAnimationFrame(() => ext.restoreContext()),{ once:true });
          ext.loseContext();
        });
      } else {
        try { b.advance(ticks); } finally { Object.assign(gl,saved); }
      }
      const pixel = (x,y) => {
        const rgb = new Uint8Array(4);
        gl.readPixels(x,gl.drawingBufferHeight-1-y,1,1,gl.RGBA,gl.UNSIGNED_BYTE,rgb);
        return [...rgb.slice(0,3)];
      };
      const {tick,hash,sprite_hash,game} = b.tell();
      const samples = Object.fromEntries(Object.entries(points).map(([key,xy]) => [key,pixel(...xy)]));
      return { tick, hash, sprite_hash, game, ...samples, error:gl.getError() };
    }, {ticks,mode,points});
    assert.equal(frame.error, 0);
    assert.match(frame.sprite_hash,/^[0-9a-f]{16}$/);
    if (mode === "reset") restorations.push({name,tick:frame.tick});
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
  assert.equal(start.sprite_hash,hidden.sprite_hash);
  assert.equal(start.sprite_hash,reversed.sprite_hash);
  assert.ok(hidden.center[0] < 200, JSON.stringify(hidden));
  // 60% glow × the centre texel's 238/255 coverage, now over opaque orange.
  assert.ok([255,208,67].every((v,i) => Math.abs(reversed.center[i]-v) <= 2), JSON.stringify(reversed));
  // A white rectangle with edges exactly at the sample centres, y=178.5 and 194.5.
  const bounds = await shot("bounds",0,"bounds");
  assert.deepEqual(bounds.tail,[255,255,255]);
  assert.deepEqual(bounds.center,hidden.center);
  assert.deepEqual(await shot("restored"),start);
  const before = await shot("before-tail",4), after = await shot("after-tail",1);
  assert.notDeepEqual(before.tail,[69,29,67]);
  assert.deepEqual(after.tail,[69,29,67]);
  assert.notEqual(before.sprite_hash,after.sprite_hash);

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
  const reset = await shot("before-reset");
  assert.deepEqual(reset.center,start.center);
  assert.equal(reset.sprite_hash,start.sprite_hash);
  assert.deepEqual(await shot("after-reset",0,"reset"),reset);
  assert.deepEqual(await page.evaluate(() => __B3D.targets()),{});

  const bench = process.argv.includes("--no-bench") ? null : await page.evaluate(() => {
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
  if (bench) {
    assert.equal(bench.frames,120);
    assert.equal(bench.draws,120);
    assert.equal(bench.uploads,0);
    assert.equal(bench.error,0);
    assert.deepEqual(bench.targets,{});
    assert.ok(bench.min >= 1000);
  }

  await page.setViewportSize({width:640,height:360});
  await page.goto(mixedPage()+"#manual");
  await page.waitForFunction(() => !!window.__B3D);
  points = { red:[230,308], green:[410,308], fish:[426,104], gap:[6,84], edge:[6,85],
    above:[14,77], left:[13,78], corner:[14,78], stripe:[7,106] };
  const mixed = await shot("mixed");
  const board = await shot("board-only",0,"no-sprites");
  const fish = await shot("fish-only",0,"no-board");
  for (const frame of [mixed,board]) {
    // Same split paint and UV1 illumination as verify_renderer.py.
    assert.ok(Math.abs(frame.red[0]-198) <= 4 && Math.max(frame.red[1],frame.red[2]) < 5, JSON.stringify(frame));
    assert.ok(Math.abs(frame.green[1]-106) <= 4 && Math.max(frame.green[0],frame.green[2]) < 5, JSON.stringify(frame));
  }
  assert.ok(board.fish[1] > 100 && board.fish[0] < 5);
  assert.ok(fish.red[0] < 5 && fish.green[1] < 5);
  assert.deepEqual(mixed.fish,[255,171,18]);
  assert.deepEqual(fish.fish,mixed.fish);
  assert.deepEqual(await shot("mixed-repeat"),mixed);
  assert.deepEqual(await shot("mixed-reset",0,"reset"),mixed);
  assert.deepEqual(await shot("mixed-redraw"),mixed);
  // First fish starts at (-5.25,34), scaled 1.25 × 1.75. These adjacent
  // pixel centres address transparent (6,4) and opaque (6,5) in its frame.
  assert.notDeepEqual(mixed.gap,[69,29,67]);
  assert.deepEqual(mixed.edge,[69,29,67]);
  // This centre lands on both boundaries of texel (10,3).
  assert.deepEqual(mixed.corner,[69,29,67]);
  assert.notDeepEqual(mixed.left,mixed.corner);
  assert.notDeepEqual(mixed.above,mixed.corner);
  // At y=106.5, row 11 replaces row 10. Both are opaque.
  assert.deepEqual(mixed.stripe,[255,219,181]);
  await page.mouse.click(6.5,84.5);
  const gap = await shot("mixed-miss",1);
  assert.equal(gap.game.score,0);
  assert.deepEqual(gap.edge,mixed.edge);
  assert.deepEqual(gap.fish,mixed.fish);
  await page.mouse.click(6.5,85.5);
  const catchFrame = await shot("mixed-catch",1);
  assert.equal(catchFrame.game.score,1);
  assert.notDeepEqual(catchFrame.edge,mixed.edge);
  assert.deepEqual(catchFrame.red,mixed.red);
  assert.deepEqual(catchFrame.green,mixed.green);

  await page.goto("about:blank");
  await page.setViewportSize({width:1280,height:720});
  await page.goto(url);
  await page.waitForFunction(() => window.__B3D?.tell().tick > 5);
  await page.keyboard.press("r");
  await page.waitForFunction(t => __B3D.tell().tick > t, await page.evaluate(() => __B3D.tell().tick));
  await page.mouse.click(218,196);
  await page.waitForFunction(() => __B3D.tell().game.score === 1, null, { timeout:5000 });
  const live = await page.evaluate(() => __B3D.tell());
  await page.screenshot({path:resolve(out,"live.png")});
  assert.deepEqual(errors,[]);
  const restored = restorations.length === 2;
  assert.ok(restored);
  const sha256 = path => createHash("sha256").update(readFileSync(path)).digest("hex");
  const report = { sha256:sha256(html), mixedSha256:sha256(mixedHtml),
    chromium:browser.version(), renderer, restored, restorations, live, bench, shots, errors };
  writeFileSync(resolve(out,"report.json"),JSON.stringify(report,null,2)+"\n");
  console.log(JSON.stringify({renderer,restored,live,bench,errors},null,2));
} finally {
  await browser.close();
}
