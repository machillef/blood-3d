// WebGL2 integration checks for a Playwright page in #manual at 1280x720.
// Each function asserts the requested passes actually ran. See docs/verification.md.
import assert from "node:assert/strict";

// A focused view with haze, contact shadows, a local probe and clouds.
export async function checkPresets(page) {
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
}

// A visible pool, with the aperture closed. Restore during a tier change.
export async function checkWater(page) {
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
  // Restore without a simulation tick.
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
  if (recovered === "unsupported") console.warn("SKIP context recovery (WEBGL_lose_context unavailable)");
  return recovered;
}

// Count only the effects near a projected texture and a circular shock wave.
export async function checkImpact(page, { x, y, ticks }) {
  const impact = await page.evaluate(({ x, y, ticks }) => {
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
      gl.readPixels(x-160,gl.drawingBufferHeight-y-140,320,280,gl.RGBA,gl.UNSIGNED_BYTE,pixels);
      return pixels;
    };
    try {
      // At the peak, isolate light caught by smoke from the light
      // on the ground, the sparks and the flash itself.
      b.advance(ticks,true);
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
  }, { x, y, ticks });
  assert.equal(impact.error, 0);
  assert.equal(impact.straight, true, JSON.stringify(impact));
  assert.ok(impact.warmer > 100, JSON.stringify(impact));
  assert.ok(impact.removed > 100 && impact.rotated < impact.removed * .05, JSON.stringify(impact));
  assert.ok(impact.leak <= 2, JSON.stringify(impact));
  assert.ok(impact.changed > 700 && impact.changed < 40000, JSON.stringify(impact));
  return impact;
}

// The backing store stays at full resolution after two slow windows.
export async function checkAuto(page) {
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
}
