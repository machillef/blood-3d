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

// Project the capsule midpoint (0.45 m above the floor) with the opening camera.
function project(x, z = 2.5) {
  const forward = 8.5-z, down = 9-.45, length = Math.hypot(9,8.1);
  const depth = (9*down + 8.1*forward)/length;
  const scale = 360 / (Math.tan(20*Math.PI/180)*depth);
  return { x:640+x*scale, y:360+(8.1*down-9*forward)/length*scale };
}

function position({ bodies, landmark }, expected, i) {
  assert.ok(landmark.count >= 2500 && Math.abs(landmark.x-505) <= 3 &&
    Math.abs(landmark.y-267) <= 3, `crate at ${i}: ${JSON.stringify(landmark)}`);
  const [body] = bodies;
  assert.ok(bodies.length === 1 && !body.clipped && body.area >= 2600 && body.area <= 3800,
    `visibility at ${i}: ${JSON.stringify(bodies)}`);
  assert.ok(Math.abs(body.x-expected.x) <= 3 && Math.abs(body.y-expected.y) <= 4,
    `screen position at ${i}: ${body.x},${body.y}, expected ${expected.x},${expected.y}`);
  return body;
}

function grade(frames, diagonal = false) {
  // Progress after the first 12 steps: reverse, stop on blur and restart, or hold.
  const tail = diagonal ? [11,10,9,9,9,10] : [12,12,12,12];
  assert.equal(frames.length, 13 + tail.length);
  let previous, lastMoving;
  for (const [i, frame] of frames.entries()) {
    const { tick, game, camera } = frame;
    const steps = i <= 12 ? i : tail[i-13];
    const expectedX = steps*3.4/60/(diagonal ? Math.SQRT2 : 1);
    const expectedZ = diagonal ? 2.5-expectedX : 2.5;
    assert.equal(tick, i, `sample ${i}`);
    assert.deepEqual(camera, { eye:[0,9,8.5], target:[0,0,0.4], fov:40 }, `camera at ${i}`);
    assert.equal(game.phase, "play", `phase at ${i}`);
    const [x,,z] = game.at;
    assert.ok(Number.isFinite(x) && Number.isFinite(z) && Math.abs(x-expectedX) <= .001 &&
      Math.abs(z-expectedZ) <= .001, `walker at ${i}: ${game.at}, expected XZ ${expectedX},${expectedZ}`);
    const expected = project(expectedX,expectedZ);
    const body = position(frame, expected, i);
    if (previous?.x === expected.x && previous.y === expected.y) {
      assert.ok(Math.hypot(body.x-lastMoving.x,body.y-lastMoving.y) <= 2, `drift at ${i}`);
      continue;
    }
    if (i) {
      const prev = frames[i-1].bodies[0];
      const dx = body.x-prev.x, dy = body.y-prev.y;
      assert.ok(Math.abs(dx-(expected.x-previous.x)) <= 2 && Math.abs(dy-(expected.y-previous.y)) <= 2,
        `screen step at ${i}: ${dx},${dy}`);
    }
    lastMoving = body;
    previous = expected;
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
      const gl = document.querySelector("#gl").getContext("webgl2");
      const ext = gl.getExtension("WEBGL_debug_renderer_info");
      return { renderer:gl.getParameter(ext?.UNMASKED_RENDERER_WEBGL ?? gl.RENDERER),
        viewport:[innerWidth,innerHeight], dpr:devicePixelRatio, quality:__B3D.quality() };
    });
    assert.equal(report.view.quality, "high");
    assert.equal(report.view.dpr, 1);
    const sample = async (frames, prefix) => {
      const i = frames.length;
      const state = await page.evaluate(i => {
        __B3D.advance(i ? 1 : 0,true);
        return __B3D.tell();
      }, i);
      const file = `${prefix}-${String(i).padStart(2,"0")}`;
      frames.push({ ...state, ...await capture(file) });
      assert.equal(await page.evaluate(() => __B3D.tell().tick), state.tick);
    };
    for (let i = 0; i <= 16; i++) {
      if (i === 1) await page.keyboard.down("d");
      if (i === 13) await page.keyboard.up("d");
      await sample(report.frames,"walk");
    }
    grade(report.frames);
    // Grader control: substitute an earlier detection without changing the endpoint.
    const frozen = report.frames.slice();
    frozen[6] = { ...frozen[6], bodies:frozen[3].bodies };
    assert.throws(() => grade(frozen), /screen position at 6/);

    await open(true);
    report.turn = { input:"12 wd, 3 as, blur, 2, 1 wd", frames:[] };
    const turn = report.turn.frames;
    await sample(turn,"turn");
    await page.keyboard.down("w");
    await page.keyboard.down("d");
    for (let i = 0; i < 12; i++) await sample(turn,"turn");
    report.diagonal = turn[12];
    await page.keyboard.up("d");
    await page.keyboard.up("w");
    await page.keyboard.down("a");
    await page.keyboard.down("s");
    for (let i = 0; i < 3; i++) await sample(turn,"turn");
    await page.evaluate(() => window.dispatchEvent(new Event("blur")));
    for (let i = 0; i < 2; i++) await sample(turn,"turn");
    await page.keyboard.up("s");
    await page.keyboard.up("a");
    await page.keyboard.down("w");
    await page.keyboard.down("d");
    await sample(turn,"turn");
    await page.keyboard.up("d");
    await page.keyboard.up("w");
    grade(turn,true);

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
    const atRelease = position(boundary,project(distance),"live release");
    const stopped = position(stop,project(distance),"live stop");
    assert.ok(atRelease.x > position(start,project(0),"live start").x);
    assert.ok(Math.hypot(stopped.x-atRelease.x,stopped.y-atRelease.y) <= 2, "Slide after key-up");

    // Reverse, then transfer focus without releasing A. Observe the first
    // advancing callback on each side, even if several ticks run together.
    await page.evaluate(() => {
      const sample = () => {
        const { tick, game } = __B3D.tell();
        return { ms:performance.now(), tick, at:game.at, phase:game.phase };
      };
      window.edges = {};
      const watch = name => event => {
        const edge = edges[name] = { trusted:event.isTrusted, input:sample() };
        requestAnimationFrame(function observe() {
          const state = sample();
          if (state.tick === edge.input.tick) return requestAnimationFrame(observe);
          edge.next = state;
          if (name === "reverse") {
            const frame = document.body.appendChild(document.createElement("iframe"));
            frame.style.position = "fixed";
            frame.contentWindow.focus();
          }
        });
      };
      addEventListener("keydown", watch("reverse"), { once:true });
      addEventListener("blur", watch("blur"), { once:true });
    });
    await page.keyboard.down("a");
    await page.waitForFunction(() => window.edges.blur?.next);
    const edges = report.live.edges = await page.evaluate(() => window.edges);
    await page.keyboard.up("a");
    for (const [name, sign] of [["reverse",-1],["blur",0]]) {
      const { trusted, input, next } = edges[name];
      const steps = next.tick-input.tick;
      assert.ok(trusted && steps >= 1 && steps <= 4 && next.phase === "play", name);
      assert.ok(Math.abs(next.at[0]-input.at[0]-sign*steps*3.4/60) <= .001,
        `live ${name} at ${next.tick}: ${JSON.stringify(edges[name])}`);
      assert.deepEqual(next.at.slice(1),input.at.slice(1));
    }
    assert.deepEqual(edges.reverse.input.at,after.game.at);
    assert.equal(edges.blur.input.tick,edges.reverse.next.tick);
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
