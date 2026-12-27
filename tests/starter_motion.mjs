// Follow the orange capsule in the composed page, independently of the walker.
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { pathToFileURL } from "node:url";

// Runs in the test page. The opening corridor has no other orange objects.
async function locate({ png, live }) {
  const image = new Image();
  image.src = `data:image/png;base64,${png}`;
  await image.decode();
  if (image.width !== 1280 || image.height !== 720) throw Error("Unexpected Starter viewport");
  const canvas = document.createElement("canvas");
  const w = canvas.width = live ? 350 : 224, h = canvas.height = 170;
  const ctx = canvas.getContext("2d");
  // A stationary crate distinguishes travel from a camera or viewport shift.
  ctx.drawImage(image, 400, 250, 200, 35, 0, 0, 200, 35);
  const crate = ctx.getImageData(0,0,200,35).data;
  let sum = 0, count = 0, sumY = 0;
  for (let i=0; i<crate.length; i+=4) {
    if (crate[i] > crate[i+1]+20 && crate[i+1] > crate[i+2]+10) {
      sum += 400 + (i/4)%200;
      sumY += 250 + Math.floor(i/800);
      count++;
    }
  }
  ctx.drawImage(image, 560, 395, w, h, 0, 0, w, h);
  const pixels = ctx.getImageData(0, 0, w, h).data;
  const mask = new Uint8Array(w*h);
  for (let i = 0; i < mask.length; i++) {
    const r = pixels[4*i], g = pixels[4*i+1], b = pixels[4*i+2];
    mask[i] = r > g + 25 && g > b + 10;
  }
  const bodies = [];
  for (let i = 0; i < mask.length; i++) {
    if (!mask[i]) continue;
    const queue = [i], xs = [], ys = [];
    mask[i] = 0;
    let clipped = false;
    for (const at of queue) {
      const x = at % w, y = Math.floor(at/w);
      xs.push(x);
      ys.push(y);
      if (!x || !y || x === w-1 || y === h-1) { clipped = true; continue; }
      for (const next of [at-1, at+1, at-w, at+w]) {
        if (mask[next]) { mask[next] = 0; queue.push(next); }
      }
    }
    if (xs.length < 200) continue;
    const median = a => a.sort((a,b) => a-b)[Math.floor(a.length/2)];
    bodies.push({ x: 560+median(xs), y: 395+median(ys), area: xs.length, clipped });
  }
  return { bodies, landmark:{ x:sum/count, y:sumY/count, count }, crop:canvas.toDataURL().split(",")[1] };
}

// Vertical FOV 40 degrees. Depth of the capsule midpoint on the opening lane.
const depth = (9*8.55 + 8.1*6) / Math.hypot(9, 8.1);
const pixelsPerMetre = 360 / (Math.tan(20*Math.PI/180)*depth);

function position({ bodies, landmark }, distance, i) {
  assert.ok(landmark.count >= 2500 && Math.abs(landmark.x-505) <= 3 &&
    Math.abs(landmark.y-267) <= 3, `crate at ${i}: ${JSON.stringify(landmark)}`);
  const [body] = bodies;
  assert.ok(bodies.length === 1 && !body.clipped && body.area >= 2600 && body.area <= 3800,
    `visibility at ${i}: ${JSON.stringify(bodies)}`);
  const expected = 640 + distance*pixelsPerMetre;
  assert.ok(Math.abs(body.x-expected) <= 3 && Math.abs(body.y-479) <= 4,
    `screen position at ${i}: ${body.x},${body.y}, expected X ${expected}`);
  return body;
}

function grade(frames) {
  assert.equal(frames.length, 17);
  for (const [i, frame] of frames.entries()) {
    const { tick, game, camera } = frame;
    const distance = Math.min(i,12)*3.4/60;
    assert.equal(tick, i, `sample ${i}`);
    assert.deepEqual(camera, { eye:[0,9,8.5], target:[0,0,0.4], fov:40 }, `camera at ${i}`);
    assert.equal(game.phase, "play", `phase at ${i}`);
    const [x,,z] = game.at;
    assert.ok(Number.isFinite(x) && Number.isFinite(z) && Math.abs(x-distance) <= .001 &&
      Math.abs(z-2.5) <= .001, `walker at ${i}: ${game.at}, expected X ${distance}`);
    const body = position(frame, distance, i);
    if (i && i <= 12) {
      const prev = frames[i-1].bodies[0];
      const dx = body.x-prev.x, dy = body.y-prev.y;
      assert.ok(Math.abs(dx-3.4/60*pixelsPerMetre) <= 2 && Math.abs(dy) <= 2,
        `screen step at ${i}: ${dx},${dy}`);
    } else if (i > 12) {
      const stopped = frames[12].bodies[0];
      assert.ok(Math.hypot(body.x-stopped.x,body.y-stopped.y) <= 2, `drift at ${i}`);
    }
  }
}

export async function checkStarterMotion(browser, html, out, ldr) {
  const page = await browser.newPage({ offline:true, viewport:{ width:1280, height:720 }, deviceScaleFactor:1 });
  page.setDefaultTimeout(30000);
  const url = pathToFileURL(html).href;
  const report = { complete:false, browser:browser.version(), htmlSha256:createHash("sha256").update(readFileSync(html)).digest("hex"),
    input:"12 d, 4", forcedLdr:!!ldr, frames:[], errors:[] };
  const save = () => writeFileSync(join(out, "movement.json"), JSON.stringify(report, null, 2)+"\n");
  save();
  page.on("pageerror", e => report.errors.push(e.message));
  page.on("request", r => { if (/^https?:/.test(r.url())) report.errors.push(r.url()); });
  page.on("console", m => { if (m.type() === "error") report.errors.push(m.text()); });
  const open = async manual => {
    await page.goto("about:blank");
    await page.goto(url + (manual ? "#manual" : ""));
    await page.waitForFunction(() => !!window.__B3D);
    await page.evaluate(() => __B3D.quality("high"));
  };
  const capture = async (file, live = false) => {
    const png = await page.screenshot({ path:join(out, `${file}.png`) });
    const { bodies, landmark, crop } = await page.evaluate(locate, { png:png.toString("base64"), live });
    writeFileSync(join(out, `${file}-crop.png`), Buffer.from(crop,"base64"));
    return { file, bodies, landmark };
  };
  try {
    if (ldr) await page.addInitScript(ldr);
    await open(true);
    report.view = await page.evaluate(() => {
      __B3D.advance(0,true);
      const gl = document.querySelector("#gl").getContext("webgl2");
      const ext = gl.getExtension("WEBGL_debug_renderer_info");
      return { renderer:gl.getParameter(ext?.UNMASKED_RENDERER_WEBGL ?? gl.RENDERER),
        viewport:[innerWidth,innerHeight], dpr:devicePixelRatio, quality:__B3D.quality() };
    });
    assert.equal(report.view.quality, "high");
    assert.equal(report.view.dpr, 1);
    for (let i = 0; i <= 16; i++) {
      if (i === 1) await page.keyboard.down("d");
      if (i === 13) await page.keyboard.up("d");
      const state = await page.evaluate(i => {
        if (i) __B3D.advance(1,true);
        return __B3D.tell();
      }, i);
      const file = `walk-${String(i).padStart(2,"0")}`;
      report.frames.push({ ...state, ...await capture(file) });
      assert.equal(await page.evaluate(() => __B3D.tell().tick), state.tick);
    }
    grade(report.frames);
    // Grader control: substitute an earlier detection without changing the endpoint.
    const frozen = report.frames.slice();
    frozen[6] = { ...frozen[6], bodies:frozen[3].bodies };
    assert.throws(() => grade(frozen), /screen position at 6/);

    await open(true);
    await page.keyboard.down("w");
    await page.keyboard.down("d");
    report.diagonal = await page.evaluate(() => { __B3D.advance(12,true); return __B3D.tell(); });
    await page.keyboard.up("d");
    await page.keyboard.up("w");
    const [x,,z] = report.diagonal.game.at, axis = .68/Math.SQRT2;
    assert.equal(report.diagonal.tick,12);
    assert.ok(Math.abs(x-axis) <= .001 && Math.abs(z-(2.5-axis)) <= .001, `diagonal: ${x},${z}`);

    // Observe the real loop separately. Wall time bounds the test, never distance.
    await page.addInitScript(() => {
      // Hold the next animation callback only while photographing key-up.
      // No advance() or redraw: the last live render must already be correct.
      const raf = window.requestAnimationFrame.bind(window);
      window.requestAnimationFrame = callback => raf(function frame(now) {
        if (window.holdRelease) raf(frame);
        else callback(now);
      });
      addEventListener("keyup", event => {
        if (event.code !== "KeyD") return;
        window.releaseState = __B3D.tell();
        window.holdRelease = true;
      }, true);
    });
    await open(false);
    await page.waitForFunction(() => __B3D.tell().tick > 0);
    assert.equal(await page.evaluate(() => __B3D.quality()), "high");
    const start = await capture("live-start", true);
    const before = await page.evaluate(() => __B3D.tell());
    await page.keyboard.down("d");
    await page.waitForFunction(x => __B3D.tell().game.at[0] > x, before.game.at[0]);
    await page.keyboard.up("d");
    const released = await page.evaluate(() => window.releaseState);
    assert.ok(released, "No KeyD release");
    const boundary = await capture("live-release", true);
    report.live = { before, released, start, boundary };
    const held = await page.evaluate(() => {
      window.holdRelease = false;
      return __B3D.tell();
    });
    assert.equal(held.tick, released.tick, "Advanced during release capture");
    await page.waitForFunction(t => __B3D.tell().tick >= t+4, released.tick);
    const stop = await capture("live-stop", true);
    const after = await page.evaluate(() => __B3D.tell());
    Object.assign(report.live, { after, stop });
    assert.deepEqual(before.game.at, [0,0,2.5]);
    assert.equal(after.game.phase,"play");
    const distance = released.game.at[0];
    assert.ok(distance > 0 && distance <= (released.tick-before.tick)*3.4/60 + .001);
    assert.deepEqual(after.game.at, released.game.at);
    const atRelease = position(boundary,distance,"live release");
    const stopped = position(stop,distance,"live stop");
    assert.ok(atRelease.x > position(start,0,"live start").x);
    assert.ok(Math.hypot(stopped.x-atRelease.x,stopped.y-atRelease.y) <= 2, "Slide after key-up");
    assert.deepEqual(report.errors, []);
    report.complete = true;
  } catch (error) {
    report.failure = error.message;
    throw error;
  } finally {
    save();
    await page.close();
  }
}
