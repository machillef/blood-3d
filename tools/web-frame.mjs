// Replay the native --keys notation in a real browser. All probes live in this test process.
// node tools/web-frame.mjs dist/starter.html build/frame --keys "45 a, 15 w" --views lit,ao --profile 90
import assert from "node:assert/strict";
import { execFileSync, spawnSync } from "node:child_process";
import { createHash } from "node:crypto";
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { createRequire } from "node:module";
import { resolve } from "node:path";
import { pathToFileURL } from "node:url";
import { parseArgs } from "node:util";

const string = { type: "string" };
const { values, positionals } = parseArgs({ allowPositionals: true, options: {
  help: { type: "boolean", short: "h" }, note: string, keys: string, script: string, at: string, load: string, save: string, size: string, clip: string, quality: string, views: string, relight: string,
  states: { type: "boolean" }, "no-hud": { type: "boolean" }, motion: string, actions: string,
  inspect: string, "without-fx": { type: "boolean" }, "without-actors": { type: "boolean" }, omit: string,
  frames: string, step: string, profile: string, pace: string, native: string, scene: string, live: { type: "boolean" }, passes: { type: "boolean" }, ldr: { type: "boolean" }, half: { type: "boolean" },
} });
if (values.help) {
  console.log(`Usage: node tools/web-frame.mjs GAME.html OUT_DIR [options]
Replay an offline game in Chromium and write report.json plus numbered PNGs.
  --keys "45 a, 15 w" | --script FILE     Hold keys for a number of 60 Hz ticks.
  --actions JSON                           Real page input, sampled before and after each step.
  --at 0,45,60 | --frames N --step N      Sample offsets or capture from script end.
  --native EXE [--scene FILE]              Compare with native. Use 16:9 for cameras.
  --states                                 Skip PNGs. With --inspect, keep just the measurements.
  --size 1280x720 --clip x,y,width,height  Set the viewport and optional crop.
  --quality auto|low|medium|high|ultra     Choose a rendering preset.
  --motion normal|reduced                  Set the motion preference on both hosts (default normal).
  --views lit,normal,depth,ao              Comma-separated views. Default is lit.
  --inspect hero,door | --inspect @tracked Measure opaque pixel ownership in lit view.
  --omit hero@12                           Drop one node at a sampled report tick.
  --without-fx                             Pair lit with a second draw without particle FX.
  --without-actors                         Also draw without the inspected actors, retaining FX and HUD.
  --no-hud --relight FILE                  Hide the HUD or try lighting, material and pose changes.
  --load FILE --save FILE                  Read or write a checkpoint.
  --profile N [--live] [--passes]          Measure additional frames after capture.
  --pace N [--live]                        Only animation pacing, without GPU queries or fences.
  --ldr | --half                           Restrict colour attachments.
  --note TEXT                              Label the run.
Example: node tools/web-frame.mjs dist/starter.html build/replay --size 640x360 --keys "60 a" --at 0,30,60`);
  process.exit(0);
}
const [file, dir] = positionals;
const motion = values.motion ?? "normal";
assert.ok(["normal","reduced"].includes(motion), "--motion must be normal or reduced");
assert.ok(positionals.length === 2 && file && dir, "Use web-frame.mjs <game.html> <out-dir> [--keys '1 n, 60'] [--profile 90]");
const [width, height] = (values.size ?? "1280x720").split("x").map(Number);
let clip;
if (values.clip !== undefined) {
  const box = values.clip.split(",").map(n => /^\d+$/.test(n.trim()) ? Number(n) : NaN);
  const [x,y,w,h] = box;
  assert.ok(!values.states && box.length === 4 && box.every(Number.isSafeInteger)
    && x >= 0 && y >= 0 && w > 0 && h > 0 && x+w <= width && y+h <= height,
    "--clip x,y,width,height must be inside the viewport and requires screenshots");
  clip = { x, y, width: w, height: h };
}
const frames = Number(values.frames ?? 1), step = Number(values.step ?? 1), count = Number(values.profile ?? values.pace ?? 0);
assert.ok([width, height, frames, step].every(n => Number.isSafeInteger(n) && n > 0));
assert.ok(values.profile === undefined || values.pace === undefined, "Choose --profile or --pace");
if (values.profile !== undefined || values.pace !== undefined)
  assert.ok(Number.isSafeInteger(count) && count > 0, "Expected a positive frame count");
assert.ok(!values.scene || values.native, "--scene specifies the scene for --native");
assert.ok(!values.live || count > 0, "--live needs --profile or --pace");
assert.ok(!values.passes || values.profile, "--passes needs --profile");
assert.ok(!values.states || (!count && !values.views), "--states skips captures and profiling");
assert.ok(!values.half || !values.ldr, "Choose --ldr or --half");
assert.ok(values.script === undefined || values.keys === undefined, "Use either --keys or --script");
const keys = values.script !== undefined ? readFileSync(values.script, "utf8").trim() : values.keys ?? "";
assert.ok((values.script === undefined && values.keys === undefined) || keys.trim(), "Expected a nonempty replay");
assert.ok(!values.at || (!values.frames && !values.step), "--at replaces --frames and --step");
const actions = keys ? keys.split(",").map(item => {
  const words = item.trim().split(" ");
  let pointer;
  if (words.length > 1 && /^@.*:/.test(words.at(-1))) {
    const [x,y,button,...extra] = words.pop().slice(1).split(":");
    if (extra.length || ![undefined, "left", "right"].includes(button) ||
        ![x,y].every(s => /^(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?$/.test(s) && +s <= 1)) {
      throw new Error("Expected @x:y in the unit square, optionally followed by :left or :right");
    }
    pointer = { x:+x, y:+y, button };
  }
  const match = /^(\d+)(?: ([^ A-Z]+))?$/.exec(words.join(" "));
  if (!match || +match[1] < 1 || +match[1] > 100000) throw new Error("Invalid --keys segment " + item);
  const held = [...(match[2] ?? "")].map(c => ({ "<":1, ">":2, "^":3, v:4, _:32 })[c] ?? c.charCodeAt(0));
  return { ticks: +match[1], held, pointer };
}) : [];
const pageSteps = values.actions === undefined ? null : JSON.parse(values.actions);
if (values.actions !== undefined) {
  assert.ok(Array.isArray(pageSteps) && pageSteps.length >= 1 && pageSteps.length <= 16 &&
    !keys && !values.native && !values.at && !values.frames && !values.step && !values.states && !count,
    "Use actions alone for a short page replay");
  const stops = [0];
  for (const step of pageSteps) {
    assert.ok(Number.isInteger(step.ticks) && step.ticks > 0 && step.ticks <= 600 &&
      Object.keys(step).length <= 2 && Object.keys(step).every(k => ["ticks","click","key","pointer","move"].includes(k)),
      "Expected ticks and one optional input");
    actions.push({ticks:step.ticks, held:[]});
    stops.push(stops.at(-1)+step.ticks);
  }
  values.at = stops.join(",");
}
const end = actions.reduce((t, a) => t + a.ticks, 0);
const offsets = values.at === undefined ? Array.from({ length: frames }, (_, i) => end + i * step)
  : values.at.split(",").map(n => /^\d+$/.test(n.trim()) ? Number(n) : NaN);
assert.ok(offsets.every((n,i) => Number.isSafeInteger(n) && (!values.at || n <= end) && (!i || n > offsets[i-1])),
  "--at must list increasing offsets within the script");
const tail = offsets.at(-1) - end;
if (tail > 0) actions.push({ ticks: tail, held: [] });
const views = values.states ? [] : (values.views ?? "lit").split(",");
assert.ok(views.every(name => /^[a-z]+$/.test(name)), "Invalid view");
const subjects = values.inspect?.split(",");
assert.ok(!values["without-actors"] || (subjects && values.omit === undefined),
  "--without-actors needs --inspect and a complete lit frame (no --omit)");
if (subjects || values["without-fx"]) {
  assert.ok(!values.states || (!values["without-actors"] && !values["without-fx"]),
    "Paired images require a capture without --states");
  assert.ok((values.states || views.join() === "lit") && !count && !clip && !values.relight,
    "Inspect full lit frames separately from profiling, other views, relighting or clips");
  assert.ok(!subjects || subjects.every(Boolean), "Expected a nonempty inspection list");
}
const omit = values.omit?.match(/^(.+)@(\d+)$/);
if (values.omit !== undefined) assert.ok(subjects && omit && Number.isSafeInteger(+omit[2]),
  "--omit NODE@TICK requires --inspect and a nonnegative integer tick");
const relight = values.relight === undefined ? undefined : JSON.parse(readFileSync(values.relight, "utf8"));
if (relight !== undefined) assert.ok(!values.states && Array.isArray(relight) && relight.length,
  "--relight takes a file with an array of render trials and requires screenshots");
const { chromium } = createRequire(import.meta.url)("playwright");
const expectedGPU = process.env.B3D_GPU?.toLowerCase();
if (expectedGPU !== undefined) assert.match(expectedGPU, /^[0-9a-f]{4}:[0-9a-f]{4}$/, "Expected B3D_GPU=vendor:device in PCI hex");
const software = !!process.env.B3D_SOFTWARE || (!expectedGPU && !process.env.B3D_HEADED);
const flags = software ? ["--use-angle=swiftshader", "--enable-unsafe-swiftshader"] : [];
if (expectedGPU && !software && !process.env.B3D_HEADED) flags.push("--enable-gpu", "--use-angle=gl-egl");
if (process.env.B3D_NO_VSYNC) flags.push("--disable-gpu-vsync");
// A saved build can predate the checkout by many commits. Fingerprint
// the actual input separately from the revision running this probe.
let html = readFileSync(file);
const bytes = html.length, htmlSha256 = createHash("sha256").update(html).digest("hex");
const repo = spawnSync("git", ["rev-parse", "--verify", "HEAD"], {
  cwd: new URL("..", import.meta.url), encoding: "utf8", stdio: ["ignore", "pipe", "ignore"],
});
const captureRevision = repo.status === 0 ? repo.stdout.trim() : undefined;
mkdirSync(dir, { recursive: true });
// Once we start writing this run, a failure must not leave a previous verdict.
const output = resolve(dir, "report.json");
writeFileSync(output, JSON.stringify({ incomplete: true, htmlSha256 }) + "\n");
const browser = await chromium.launch({
  channel: expectedGPU && !process.env.B3D_CHROME ? "chromium" : undefined,
  headless: !process.env.B3D_HEADED, executablePath: process.env.B3D_CHROME,
  chromiumSandbox: true, args: flags,
});

try {
  const page = await browser.newPage({ viewport: { width, height }, offline: true,
    reducedMotion: motion === "reduced" ? "reduce" : "no-preference" });
  const errors = [];
  page.on("pageerror", e => errors.push(e.message));
  page.on("console", m => { if (m.type() === "error") errors.push(m.text()); });
  page.on("request", r => { if (/^https?:/.test(r.url())) errors.push(r.url()); });
  // A headed screenshot can dispatch pointermove at the desktop cursor,
  // even if the operator never touches it. Keep the camera, hover state
  // and held keys driven solely by the script. Interactive #manual pages
  // and the browser input tests still use the normal event handlers.
  if (!pageSteps) await page.addInitScript(() => {
    for (const type of ["pointermove", "pointerover", "pointerout", "pointerdown", "pointerup",
                        "pointercancel", "click", "wheel", "keydown", "keyup", "blur"]) {
      addEventListener(type, e => e.stopImmediatePropagation(), true);
    }
  });
  if (values.ldr || values.half) await page.addInitScript(ldr => {
    const proto = WebGL2RenderingContext.prototype, get = proto.getExtension;
    proto.getExtension = function(name) {
      if (name === "EXT_color_buffer_float" || (ldr && name === "EXT_color_buffer_half_float")) return null;
      return get.call(this, name);
    };
  }, !!values.ldr);
  const slot = "blood-3d.test";
  let checkpointSha256 = null;
  if (values.load) {
    const value = readFileSync(values.load, "utf8");
    checkpointSha256 = createHash("sha256").update(value).digest("hex");
    await page.addInitScript(([key, value]) => localStorage.setItem(key, value), [slot, value]);
  }
  if (values.profile) await page.addInitScript(trackStorage);
  if (count) await page.addInitScript(() => {
    // Also works with earlier offline bundles. The host publishes its API
    // after the initial draw and listener registration, before our replay.
    Object.defineProperty(window, "__B3D", { configurable: true, set(api) {
      performance.mark("b3d.ready");
      Object.defineProperty(window, "__B3D", { value: api, configurable: true, writable: true });
    } });
  });
  // A rebuild can replace the path before navigation. Serve the hashed bytes
  // at the original URL so relative resources and file storage keep their base.
  const source = pathToFileURL(resolve(file)).href;
  let served;
  await page.route(url => url.href === source, route => {
    served = route.request();
    return route.fulfill({ contentType: "text/html", body: html });
  }, { times: 1 });
  const response = await page.goto(source + (values.load || values.save ? "#manual&save" : "#manual"));
  html = undefined;
  assert.ok(served && response?.request() === served, "Browser did not open the fingerprinted HTML");
  const hud = !values["no-hud"];
  // A game can set visibility:visible on children of a hidden panel.
  if (!pageSteps || !hud) await page.addStyleTag({ content: (pageSteps ? "" : "body * { pointer-events: none !important }") +
    (hud ? "" : "#hud, #world-bars, #world-pops { opacity: 0 !important }") });
  await page.waitForFunction(() => window.__B3D || document.querySelector("#loading-status")?.innerText.startsWith("Error"), null, { timeout: 45000 });
  assert.deepEqual(errors, []);
  const info = await page.evaluate(quality => {
    const gl = document.querySelector("#gl").getContext("webgl2"), b = window.__B3D;
    if (quality) {
      b.quality(quality);
      // The selected tier changes the canvas and offscreen sizes on the next draw.
      b.advance(0, true);
    }
    const debug = gl.getExtension("WEBGL_debug_renderer_info");
    const marks = performance.getEntriesByType("mark").filter(e => e.name.startsWith("b3d."));
    return { renderer: gl.getParameter(debug?.UNMASKED_RENDERER_WEBGL ?? gl.RENDERER), dpr: devicePixelRatio,
      startupMs: marks.length ? Object.fromEntries(marks.map(e => [e.name.slice(4), +e.startTime.toFixed(2)])) : undefined,
      viewport: [innerWidth,innerHeight], width: gl.drawingBufferWidth, height: gl.drawingBufferHeight, quality: b.quality?.() ?? "default",
      colorBuffer: gl.getExtension("EXT_color_buffer_float") ? "float" : gl.getExtension("EXT_color_buffer_half_float") ? "half" : "ldr",
      timer: !!gl.getExtension("EXT_disjoint_timer_query_webgl2") };
  }, values.quality);
  info.hdr = info.colorBuffer !== "ldr";
  if (values.half) assert.ok(info.hdr, "The browser does not expose EXT_color_buffer_half_float");
  const report = { browser: browser.version(), flags, bytes, htmlSha256, captureRevision, note: values.note,
    ...info, hud, clip, motion, relight, subjects, states: values.states, omit: values.omit,
    checkpointSha256, sceneSizes: [],
    actions:pageSteps ?? undefined,
    replaySha256: createHash("sha256").update(pageSteps ? `actions:${values.actions}` : keys).digest("hex"), frames: [], imageSha256: {} };
  const capture = async name => {
    const png = await page.screenshot({ clip, path: resolve(dir, name) });
    report.imageSha256[name] = createHash("sha256").update(png).digest("hex");
  };
  if (expectedGPU) {
    // WebGL and timer queries can both succeed on a software renderer.
    const cdp = await browser.newBrowserCDPSession();
    const { gpu } = await cdp.send("SystemInfo.getInfo");
    const { glRenderer, sandboxed } = gpu.auxAttributes;
    const device = gpu.devices[0], webgl = gpu.featureStatus.webgl;
    const vendor = new Map([[0x8086,"Intel"],[0x1002,"AMD"],[0x10de,"NVIDIA"]]).get(device.vendorId);
    const pci = [device.vendorId, device.deviceId].map(id => id.toString(16).padStart(4,"0")).join(":");
    const hardware = !!vendor && device.deviceId > 0 && pci === expectedGPU && webgl === "enabled"
      && glRenderer?.startsWith(info.renderer.slice(0,-1))
      && [info.renderer, glRenderer].every(s => s.startsWith(`ANGLE (${vendor}, `)
        && /OpenGL (ES )?\d|Vulkan \d/.test(s) && !/swiftshader|llvmpipe|lavapipe|softpipe|software|swrast|warp|virgl|virtual|unknown/i.test(s));
    report.gpu = { device, pci, webgl, glRenderer, sandboxed, hardware };
    writeFileSync(output, JSON.stringify({ ...report, incomplete:true }, null, 2) + "\n");
    assert.ok(hardware, `Hardware WebGL2 unconfirmed: ${info.renderer} (${pci}, expected ${expectedGPU})`);
    if (!sandboxed) console.warn("GPU process sandbox unconfirmed; check Chromium diagnostics");
    await page.evaluate(() => document.querySelector("#gl").addEventListener("webglcontextlost", () => {
      console.error("WebGL context lost during hardware capture");
    }));
  }
  let cursor = 0, elapsed = 0, held = [], omitted = false;
  for (const [i, stop] of offsets.entries()) {
    const input = pageSteps?.[i-1];
    let recipient;
    if (input?.click) {
      const prefix = input.click.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
      const control = page.getByRole("button", { name:new RegExp("^"+prefix) }).filter({ visible:true });
      assert.equal(await control.count(), 1, `Expected one visible button starting with ${input.click}`);
      assert.ok(await control.isEnabled(), `Disabled button: ${input.click}`);
      recipient = await control.innerText();
      await control.click({ timeout:3000 });
    } else if (input?.key) {
      await page.keyboard.down(input.key);
    } else if (input?.move || input?.pointer) {
      const point = input.move ?? input.pointer;
      await page.mouse.move(...point);
      recipient = await page.evaluate(([x,y]) => {
        const hit = document.elementFromPoint(x,y);
        return hit?.closest("button")?.innerText || hit?.id || hit?.tagName;
      }, point);
      if (input.pointer) await page.mouse.click(...point);
    }
    // Split holds at sample boundaries without turning them into repeated presses.
    const steps = [];
    while (elapsed < stop) {
      const a = actions[cursor], ticks = Math.min(stop - elapsed, a.ticks);
      steps.push({ ticks, pointer:a.pointer, down: a.held.filter(k => !held.includes(k)), up: held.filter(k => !a.held.includes(k)) });
      a.pointer = undefined;
      held = a.held;
      elapsed += ticks;
      a.ticks -= ticks;
      if (!a.ticks) ++cursor;
    }
    const { state, sceneSize } = await page.evaluate(({ steps, release, first }) => {
      const b = window.__B3D;
      for (const { ticks, down, up, pointer } of steps) {
        for (const k of up) b.key(k, false);
        for (const k of down) b.key(k, true);
        if (pointer?.button) {
          b.click(pointer.x, pointer.y, pointer.button === "left" ? 0 : 2);
          if (ticks > 1) b.advance(ticks - 1, false);
        } else {
          if (pointer) b.move(pointer.x, pointer.y);
          b.advance(ticks, false);
        }
      }
      for (const k of release) b.key(k, false);
      if (first) {
        if (first !== "lit" || b.view) b.view(first);
        b.advance(0, true);
      }
      // Read the actual scene target after each draw. Screen-only games can
      // skip it. A state-only replay may not have drawn this pose at all.
      return { state: b.tell(), sceneSize: first && b.targets ? b.targets()[2] ?? null : undefined };
    }, { steps, release: i === offsets.length - 1 ? held : [], first: views[0] });
    if (input?.key) await page.keyboard.up(input.key);
    assert.equal(state.reducedMotion ?? false, motion === "reduced", "Rebuild the game with motion preferences");
    report.frames.push(state);
    if (sceneSize !== undefined) report.sceneSizes.push(sceneSize);
    const suffix = String(i).padStart(4, "0");
    const drop = omit && +omit[2] === state.tick ? omit[1] : "";
    if (drop) omitted = true;
    if (subjects) {
      const { png, ...evidence } = await page.evaluate(({ subjects, drop, states }) => {
        const { rgba, ...result } = window.__B3D.inspect(subjects, { omit: drop });
        if (states) return result;
        const { width, height } = result;
        // The mask is in internal scene pixels. PNGs use a top-left origin.
        const canvas = document.createElement("canvas");
        canvas.width = width;
        canvas.height = height;
        const ctx = canvas.getContext("2d"), image = ctx.createImageData(width, height);
        const stride = width*4;
        for (let y = 0; y < height; ++y) {
          image.data.set(rgba.subarray(y*stride, (y+1)*stride), (height-1-y)*stride);
        }
        ctx.putImageData(image, 0, 0);
        return { ...result, png: canvas.toDataURL().split(",")[1] };
      }, { subjects, drop, states: values.states });
      if (!values.states) {
        const bytes = Buffer.from(png, "base64"), mask = `ids-${suffix}.png`;
        writeFileSync(resolve(dir, mask), bytes);
        report.imageSha256[mask] = createHash("sha256").update(bytes).digest("hex");
        evidence.mask = mask;
      }
      state.coverage = evidence;
    }
    for (const [index, view] of views.entries()) {
      if (index) await page.evaluate(name => {
        const b = window.__B3D;
        if (name !== "lit" || b.view) b.view(name);
        b.advance(0, true);
      }, view);
      const name = view + "-" + suffix;
      await capture(name + ".png");
      for (const [k, changes] of (relight ?? []).entries()) {
        await page.evaluate(patch => window.__B3D.relight(patch), changes);
        await capture(name + "-light-" + (k+1) + ".png");
      }
    }
    if (values["without-fx"]) {
      await page.evaluate(omit => { window.__B3D.inspect([], { quiet: true, omit }); }, drop);
      state.withoutFx = `quiet-${suffix}.png`;
      await capture(state.withoutFx);
    }
    if (values["without-actors"]) {
      const ids = state.coverage.subjects.map(row => row.node);
      await page.evaluate(omit => { window.__B3D.inspect([], { omit }); }, ids);
      state.withoutActors = `absent-${suffix}.png`;
      await capture(state.withoutActors);
    }
    if (subjects || values["without-fx"]) {
      const { coverage, withoutFx, withoutActors, ...original } = state;
      assert.deepEqual(await page.evaluate(() => window.__B3D.tell()), original, "Inspection changed replay state");
    }
    if (pageSteps) {
      state.recipient = recipient;
      state.controls = await page.getByRole("button").filter({ visible:true }).evaluateAll(nodes =>
        nodes.slice(0,32).map(n => ({ name:(n.getAttribute("aria-label") || n.innerText).trim().slice(0,150), disabled:n.disabled })));
    }
  }
  assert.ok(!omit || omitted, `--omit ${values.omit} did not match a sampled tick`);
  if (subjects) assert.ok(report.frames.some(f => f.coverage.subjects.length), "No subjects matched in this replay");
  if (values.native) {
    const script = keys ? [keys] : [];
    for (let n = tail; n > 0; n -= 100000) script.push(Math.min(n, 100000));
    const args = ["--keys", script.join(", ") || "1", "--at", offsets.join(",")];
    if (values.scene) args.push("--scene", values.scene);
    if (values.load) {
      assert.equal(createHash("sha256").update(readFileSync(values.load, "utf8")).digest("hex"),
        checkpointSha256, "Checkpoint changed while replaying");
      args.push("--load", values.load);
    }
    if (motion === "reduced") args.push("--motion", motion);
    // Leave bare commands to the platform's PATH search. Never substitute
    // a file of the same name from the working directory.
    if (/[/\\]/.test(values.native)) report.nativeSha256 = createHash("sha256").update(readFileSync(values.native)).digest("hex");
    const native = JSON.parse(execFileSync(values.native, args, { encoding: "utf8", maxBuffer: 16 << 20 }));
    assert.ok(native.every(f => (f.reducedMotion ?? false) === (motion === "reduced")), "Native motion preference differs");
    const state = ({ tick, sceneTick, hash, sprite_hash, game }) => {
      assert.ok(Number.isSafeInteger(tick) && hash && game !== undefined, "Incomplete replay state");
      return { tick, sceneTick, hash, sprite_hash, game };
    };
    assert.deepEqual(report.frames.map(state), native.map(state));
    report.nativeMatch = true;
    // Native rehearsals use 16:9. Other viewports can frame the same pose differently.
    if (width*9 === height*16 && [...native, ...report.frames].every(f => f.camera)) {
      assert.deepEqual(report.frames.map(f => f.camera), native.map(f => f.camera));
      report.cameraMatch = true;
    } else {
      report.cameraMatch = null;
      console.warn("SKIP camera comparison (requires 16:9 and camera data on both builds)");
    }
  }
  if (values.save) {
    const save = await page.evaluate(key => localStorage.getItem(key), slot);
    assert.ok(save, "This script has no checkpoint");
    writeFileSync(values.save, save);
  }
  if (count) report.profile = await page.evaluate(profile, { count, passes: values.passes, live: values.live, pace: !!values.pace });
  assert.equal(await page.evaluate(() => document.querySelector("#gl").getContext("webgl2").getError()), 0);
  assert.deepEqual(errors, []);
  writeFileSync(output, JSON.stringify(report, null, 2) + "\n");
  console.log(JSON.stringify({ ...report, frames: offsets.length > 1 ? [report.frames[0], report.frames.at(-1)] : report.frames }));
} finally {
  await browser.close();
}

// Live allocations, not total uploads. The host uses RGBA8, RGB11/11/10, RG16F, D24 and D24S8
// (estimate 4 B/pixel each), except R8 clouds, RGBA16F and the RGBA32F joint palette.
function trackStorage() {
  const proto = WebGL2RenderingContext.prototype, restore = [];
  const textures = new Map(), buffers = new Map(), targets = new Map(), bound = [], boundBuffer = {};
  let unit = 0, wasm;
  function hook(method, before) {
    const original = proto[method];
    proto[method] = function(...args) { before(...args); return original.apply(this, args); };
    restore.push(() => { proto[method] = original; });
  }
  hook("activeTexture", u => { unit = u - proto.TEXTURE0; });
  hook("bindTexture", (_,tex) => { bound[unit] = tex; });
  hook("texImage2D", (_,level,format,w,h) => {
    const tex = bound[unit], old = level ? textures.get(tex) : 0;
    textures.set(tex, old + w * h * (format === proto.RGBA32F ? 16 : 4));
  });
  hook("texStorage2D", (_,levels,format,w,h) => {
    let pixels = 0;
    for (let i = 0; i < levels; i++) pixels += Math.max(1, w >> i) * Math.max(1, h >> i);
    targets.set(bound[unit], pixels * (format === proto.R8 ? 1 : format === proto.RGBA16F ? 8 : 4));
  });
  hook("deleteTexture", tex => { textures.delete(tex); targets.delete(tex); });
  hook("bindRenderbuffer", (_,rb) => { boundBuffer.rb = rb; });
  hook("renderbufferStorage", (_,format,w,h) => targets.set(boundBuffer.rb, w*h*4));
  hook("deleteRenderbuffer", rb => targets.delete(rb));
  hook("bindBuffer", (target,buf) => { boundBuffer[target] = buf; });
  hook("bufferData", (target,data) => buffers.set(boundBuffer[target], data.byteLength ?? data));
  hook("deleteBuffer", b => buffers.delete(b));
  const instantiate = WebAssembly.instantiate;
  WebAssembly.instantiate = async (...args) => {
    const built = await instantiate(...args);
    wasm = (built.instance ?? built).exports.memory;
    return built;
  };
  const sum = map => [...map.values()].reduce((a,b) => a+b, 0);
  window.finishTracking = () => {
    for (const undo of restore) undo();
    WebAssembly.instantiate = instantiate;
    return { wasm: wasm?.buffer.byteLength, textures: sum(textures), targets: sum(targets), buffers: sum(buffers) };
  };
}

// Separate static GPU queries from animation frame spacing. A readback bounds the
// queue and gives us a wall-clock fallback when the timer extension is unavailable.
async function profile({ count, passes, live, pace }) {
  const gl = document.querySelector("#gl").getContext("webgl2"), b = window.__B3D;
  const timer = !pace && gl.getExtension("EXT_disjoint_timer_query_webgl2"), pixel = new Uint8Array(4);
  const fence = () => gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, pixel);
  let stamp;
  const next = () => new Promise(r => requestAnimationFrame(ts => { stamp = ts; r(performance.now()); }));
  const stats = samples => {
    if (!samples.length) return null;
    samples.sort((a,b) => a-b);
    const pct = p => +samples[Math.floor(samples.length * p)].toFixed(3);
    return { n: samples.length, p50: pct(.5), p95: pct(.95), p99: pct(.99),
      mean: +(samples.reduce((a,b) => a+b,0)/samples.length).toFixed(3) };
  };
  b.view?.("lit");
  const mode = live ? "live" : "one-tick";
  const startTick = b.tell().tick;
  const frozen = pace ? {} : await measureStill();
  if (pace) for (let i = 0; i < 18; ++i) { b.advance(0,true); await next(); }

  async function collect(queue, add) {
    for (let i = 0; queue.length && i < 60; ++i) {
      await next();
      if (gl.getParameter(timer.GPU_DISJOINT_EXT)) return false;
      while (queue.length && gl.getQueryParameter(queue[0],gl.QUERY_RESULT_AVAILABLE)) {
        const q = queue.shift();
        add(q, gl.getQueryParameter(q,gl.QUERY_RESULT) / 1e6);
        gl.deleteQuery(q);
      }
    }
    return true;
  }

  async function measureStill() {
    for (let i = 0; i < 18; ++i) b.advance(0,true);
    fence();
    const bytes = window.finishTracking();
    let draws = 0, triangles = 0;
    const calls = {};
    const methods = ["drawArrays", "drawArraysInstanced", "drawElements", "drawElementsInstanced",
      "bindTexture", "activeTexture", "bindVertexArray", "useProgram", "uniform4f", "uniform4fv", "texSubImage2D"];
    for (const method of methods) {
      const orig = gl[method];
      calls[method] = 0;
      gl[method] = function(...args) {
        ++calls[method];
        if (method.startsWith("draw")) {
          ++draws;
          const vertices = method.startsWith("drawElements") ? args[1] : args[2];
          triangles += vertices * (method.endsWith("Instanced") ? args.at(-1) : 1) / 3;
        }
        return orig.apply(this, args);
      };
    }
    b.advance(0,true);
    for (const method of methods) delete gl[method];
    fence();
    await next();
    const cpu = [], wall = [], gpu = [], queries = [];
    if (timer) gl.getParameter(timer.GPU_DISJOINT_EXT);
    for (let i = 0; i < count; ++i) {
      if (timer) {
        const q = gl.createQuery();
        gl.beginQuery(timer.TIME_ELAPSED_EXT,q);
        queries.push(q);
      }
      const start = performance.now();
      b.advance(0,true);
      cpu.push(performance.now() - start);
      if (timer) gl.endQuery(timer.TIME_ELAPSED_EXT);
      fence();
      wall.push(performance.now() - start);
    }
    const disjoint = !await collect(queries, (_,ms) => gpu.push(ms));
    if (disjoint) gpu.length = 0;
    for (const q of queries) gl.deleteQuery(q);
    const passMs = passes && timer ? await measurePasses() : {};
    return { bytes, calls, draws, triangles, cpuMs: stats(cpu), readbackMs: stats(wall),
      gpuMs: stats(gpu), passMs, disjoint, missedQueries: queries.length };
  }

  // Time program groups on separate draws, never nesting elapsed queries.
  // Per-pass numbers include transitions and should not be summed as a frame time.
  async function measurePasses() {
    const queue = [], samples = {}, passMs = {};
    const use = gl.useProgram.bind(gl), bind = gl.bindFramebuffer.bind(gl);
    let group, target, frame;
    gl.bindFramebuffer = (kind, fb) => {
      // Close shadow queries before clearing a different framebuffer.
      if (group && (target === 1 || target === 27) && fb?.bloodTarget !== target) {
        gl.endQuery(timer.TIME_ELAPSED_EXT);
        group = null;
      }
      target = fb?.bloodTarget;
      bind(kind, fb);
    };
    gl.useProgram = program => {
      if (group) gl.endQuery(timer.TIME_ELAPSED_EXT);
      group = gl.createQuery();
      const name = program.bloodName ?? "unnamed";
      group.stage = target === 27 ? "lamp_shadow" : name === "cutout" ? (target === 1 ? "shadow_cutout" : "depth_cutout")
        : name === "shadow" && target === 2 ? "depth" : name;
      group.frame = frame;
      queue.push(group);
      gl.beginQuery(timer.TIME_ELAPSED_EXT, group);
      use(program);
    };
    const n = Math.min(count, 30);
    for (frame = 0; frame < n; ++frame) {
      b.advance(0,true);
      if (group) gl.endQuery(timer.TIME_ELAPSED_EXT);
      group = null;
      fence();
    }
    delete gl.useProgram;
    delete gl.bindFramebuffer;
    const valid = await collect(queue, (q,ms) => {
      samples[q.stage] ??= Array(n).fill(0);
      samples[q.stage][q.frame] += ms;
    });
    if (valid && !queue.length) for (const [key, samplesMs] of Object.entries(samples)) passMs[key] = stats(samplesMs);
    for (const q of queue) gl.deleteQuery(q);
    return passMs;
  }

  // Time animation separately. The default advances one tick per draw, even
  // on a slow renderer. --live exercises real pacing, including Auto changes.
  const targets = b.targets?.(), segments = [];
  // Read the next set of queries only after the animation. A fence
  // between these frames would measure the stall as well as the game.
  const motion = [], moving = [], submit = [], raf = [];
  if (timer) gl.getParameter(timer.GPU_DISJOINT_EXT);
  let prev = await next();
  for (let i = 0; i < count + 6; ++i) {
    if (timer && i >= 6) {
      const q = gl.createQuery();
      motion.push(q);
      gl.beginQuery(timer.TIME_ELAPSED_EXT,q);
    }
    const start = performance.now();
    if (live) b.frame(stamp);
    else b.advance(1,true);
    if (i >= 6) {
      submit.push(performance.now() - start);
      if (timer) gl.endQuery(timer.TIME_ELAPSED_EXT);
    }
    const t = live && i >= 6 ? b.targets() : null;
    const now = await next();
    if (i >= 6) {
      raf.push(now - prev);
      if (t?.[1] && t[2]) {
        const last = segments.at(-1);
        if (last?.shadow !== t[1][0] || last.scene[0] !== t[2][0] || last.scene[1] !== t[2][1]) {
          segments.push({ start: i - 6, scene: t[2], shadow: t[1][0], samples: [] });
        }
        segments.at(-1).samples.push(now - prev);
      }
    }
    prev = now;
  }
  const motionDisjoint = !await collect(motion, (_,ms) => moving.push(ms));
  if (motionDisjoint) moving.length = 0;
  for (const q of motion) gl.deleteQuery(q);
  const pacing = live ? segments.map(({ samples, ...v }) => ({ ...v, animationMs: stats(samples),
    cpuMs: stats(submit.slice(v.start, v.start + samples.length)),
    gpuMs: stats(moving.slice(v.start, v.start + samples.length)) })) : undefined;
  const end = b.tell();
  const worst = raf.reduce((a,v,i) => v > raf[a] ? i : a, 0);
  return { ...frozen, mode, queryFree: pace, targets, pacing, startTick, endTick: end.tick, tickEmaMs: end.tick_ms,
    warmup: { still: 18, moving: 6 }, over16_7: raf.filter(n => n > 16.7).length, over33_3: raf.filter(n => n > 33.3).length,
    worst: { index: worst, intervalMs: +raf[worst].toFixed(3), submitMs: +submit[worst].toFixed(3) },
    motionGpuMs: stats(moving), motionCpuMs: stats(submit), motionDisjoint, missedMotionQueries: motion.length,
    animationMs: stats(raf) };
}
