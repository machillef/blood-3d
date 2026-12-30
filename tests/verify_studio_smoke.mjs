#!/usr/bin/env node
// Self-contained headless Blood Studio smoke test (zero npm dependencies).
// Requires Node 20+/22+ built-in fetch, WebSocket, and node:* modules.
// Expects build/b3d-studio and build/studio.wasm to already be built.

import { spawn } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import readline from "node:readline";
import { fileURLToPath } from "node:url";

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const REPO_ROOT = path.resolve(__dirname, "..");

function parseArgs(argv) {
  let outDir = "";
  for (let i = 0; i < argv.length; i++) {
    const arg = argv[i];
    if (arg === "--out") {
      if (i + 1 >= argv.length) throw new Error("--out requires a directory argument");
      outDir = path.resolve(argv[++i]);
    } else if (arg.startsWith("--out=")) {
      outDir = path.resolve(arg.slice(6));
    } else if (arg === "-h" || arg === "--help") {
      console.log("Usage: node tests/verify_studio_smoke.mjs [--out DIR]");
      process.exit(0);
    } else {
      throw new Error(`Unknown option: ${arg}`);
    }
  }
  return { outDir };
}

function findChrome() {
  const envChrome = process.env.B3D_CHROME;
  if (envChrome) {
    if (!fs.existsSync(envChrome)) {
      throw new Error(`B3D_CHROME points to missing executable: ${envChrome}`);
    }
    return envChrome;
  }
  const pathDirs = (process.env.PATH || "").split(path.delimiter).filter(Boolean);
  const candidates = ["google-chrome", "google-chrome-stable", "chromium", "chromium-browser"];
  for (const name of candidates) {
    for (const dir of pathDirs) {
      const full = path.join(dir, name);
      try {
        fs.accessSync(full, fs.constants.X_OK);
        return full;
      } catch {
        // Keep searching.
      }
    }
  }
  throw new Error(
    "Chrome/Chromium not found. Set B3D_CHROME or install one of: google-chrome, google-chrome-stable, chromium, chromium-browser."
  );
}

function assert(cond, msg) {
  if (!cond) throw new Error(msg);
}

// Original red pennant. The embedded tracks translate the mesh or its single
// weighted joint, with opposite end poses and no matching procedural motion.
function fixture(rig, clips) {
  const skin = rig === "custom" || rig === "humanoid";
  const nodes = [{ mesh: 0 }];
  const attributes = {};
  const doc = {
    asset: { version: "2.0", generator: "Test exporter", extras: { bloodStudio: { modeling: "Hand built" } } },
    scene: 0, scenes: [{ nodes: [0] }], nodes, bufferViews: [], accessors: [],
    meshes: [{ primitives: [{ attributes, material: 0 }] }],
    materials: [{ doubleSided: true, pbrMetallicRoughness: { baseColorFactor: [1,0,0,1], metallicFactor: 0 } }],
  };
  const data = [];
  let bytes = 0;
  function add(type, values, bounds = {}, joints = false) {
    const buf = Buffer.from(joints ? new Uint8Array(values).buffer : new Float32Array(values).buffer);
    data.push(buf);
    const bufferView = doc.bufferViews.push({ buffer: 0, byteOffset: bytes, byteLength: buf.length }) - 1;
    bytes += buf.length;
    const count = values.length / ({ SCALAR: 1, VEC2: 2, VEC3: 3, VEC4: 4 })[type];
    return doc.accessors.push({ bufferView, componentType: joints ? 5121 : 5126, type, count, ...bounds }) - 1;
  }
  attributes.POSITION = add("VEC3", [-.2,0,0, .2,0,0, 0,1,0], { min: [-.2,0,0], max: [.2,1,0] });
  attributes.NORMAL = add("VEC3", [0,0,1, 0,0,1, 0,0,1]);
  if (skin) {
    nodes[0].skin = 0;
    nodes.push({ name: rig === "humanoid" ? "pelvis" : "hinge" });
    doc.scenes[0].nodes.push(1);
    if (rig === "humanoid") {
      nodes[1].children = [2,5];
      for (const [side, x] of [["l", .1], ["r", -.1]]) {
        nodes.push({ name: `${side}_thigh`, translation: [x,-.05,0], children: [nodes.length+1] });
        nodes.push({ name: `${side}_shin`, translation: [0,-.4,0], children: [nodes.length+1] });
        nodes.push({ name: `${side}_foot`, translation: [0,-.4,0] });
      }
    }
    doc.skins = [{ joints: nodes.slice(1).map((_, i) => i+1) }];
    attributes.JOINTS_0 = add("VEC4", Array(12).fill(0), {}, true);
    attributes.WEIGHTS_0 = add("VEC4", [1,0,0,0, 1,0,0,0, 1,0,0,0]);
  }
  if (clips) {
    const duration = rig === "humanoid" ? 2 : 1;
    const input = add("SCALAR", [0,duration], { min: [0], max: [duration] });
    doc.animations = ["Right, slow", "Left"].slice(0, clips).map((name, i) => ({
      name, channels: [{ sampler: 0, target: { node: skin ? 1 : 0, path: "translation" } }],
      samplers: [{ input, output: add("VEC3", [0,0,0, i ? -.32 : .32,0,0]) }],
    }));
  }
  if (rig === "action") {
    doc.asset.extras.bloodStudio.action = {
      version: 1, parts: [{role:"Arm",file:"rigid1.glb"},{role:"Dart",file:"static0.glb"}],
      events: [{name:"Release",frame:22},{name:"Impact",frame:40}],
    };
    nodes.push({mesh:0, translation:[-.3,0,0], scale:[.35,.35,.35]});
    doc.scenes[0].nodes.push(1);
    const anim = doc.animations[0];
    anim.name = "Throw";
    anim.channels[0].target.node = 1;
    const input = add("SCALAR",[0,22/60,39/60,40/60,1],{min:[0],max:[1]});
    for (const [path,values] of [
      ["translation",[-.3,.2,0, -.3,.2,0, .3,.2,0, .3,.2,0, .3,.2,0]],
      ["scale",[0,0,0, .35,.35,.35, .35,.35,.35, 0,0,0, 0,0,0]],
    ]) {
      anim.channels.push({sampler:anim.samplers.length,target:{node:0,path}});
      anim.samplers.push({input,output:add("VEC3",values),interpolation:"STEP"});
    }
  }
  if (skin) {
    // Original 4x4 PNG, red top half and green bottom half. Only the red
    // region should be sampled, including on the first frame after a reload.
    attributes.TEXCOORD_0 = add("VEC2", [.25,.25, .75,.25, .5,.15]);
    const png = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAQAAAAECAIAAAAmkwkpAAAAFUlEQVR4nGP8z4AATEhsBkaG/zhkAEufAgW30u7sAAAAAElFTkSuQmCC", "base64");
    const bufferView = doc.bufferViews.push({ buffer: 0, byteOffset: bytes, byteLength: png.length }) - 1;
    const padding = (4 - png.length % 4) % 4;
    data.push(png, Buffer.alloc(padding));
    bytes += png.length + padding;
    doc.images = [{ bufferView, mimeType: "image/png" }];
    doc.textures = [{ source: 0 }];
    doc.materials[0].pbrMetallicRoughness = { baseColorTexture: { index: 0 }, metallicFactor: 0 };
  }
  doc.buffers = [{ byteLength: bytes }];
  const raw = JSON.stringify(doc);
  const json = Buffer.from(raw.padEnd(Math.ceil(raw.length / 4) * 4));
  const words = (...values) => Buffer.from(new Uint32Array(values).buffer);
  return Buffer.concat([words(0x46546c67, 2, 28+json.length+bytes, json.length, 0x4e4f534a),
    json, words(bytes, 0x004e4942), ...data]);
}

// Runs in the page. It drives the visible controls and reads the state that Blood reports.
function installDriver() {
  const report = () => window.__B3D_STUDIO.report();
  const click = (sel) => {
    const el = document.querySelector(sel);
    if (!el || el.disabled) throw new Error(`Cannot click ${sel}`);
    el.click();
  };
  const settle = async () => {
    while (report().busy) await new Promise((resolve) => setTimeout(resolve, 5));
    const { error, folderError, assets } = report();
    return { ok: !error && !folderError, error: error || folderError, count: assets.length };
  };
  window.studioTest = {
    getState: report,
    getAssets: () => report().assets,
    getFolders: () => report().folders,
    getCacheStats: () => report().cache,
    getRecipe: () => report().recipe,
    tell: () => report().tell,
    setParam: (key, value) => window.__B3D_STUDIO.setParam(key, value),
    selectAsset(id) {
      click(`[data-asset="${report().assets.findIndex((a) => a.id === id)}"]`);
      return settle();
    },
    addFolder(dir) {
      const input = document.getElementById("folder-path-input");
      input.value = dir;
      input.dispatchEvent(new Event("input"));
      click("#btn-add-folder");
      return settle();
    },
    removeFolder(dir) {
      click(`[data-folder="${report().folders.findIndex((f) => f.path === dir)}"]`);
      return settle();
    },
    refreshCatalog() {
      click("#btn-refresh");
      return settle();
    },
  };
}

function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function waitForStudioStartup(proc, timeoutMs = 15000) {
  return new Promise((resolve, reject) => {
    let settled = false;
    let stderrBuf = "";
    const timer = setTimeout(() => {
      if (settled) return;
      settled = true;
      reject(new Error(`Timed out waiting for b3d-studio startup line. stderr: ${stderrBuf.trim()}`));
    }, timeoutMs);

    const rl = readline.createInterface({ input: proc.stdout });
    rl.on("line", (line) => {
      if (settled) return;
      const trimmed = line.trim();
      if (!trimmed) return;
      try {
        const parsed = JSON.parse(trimmed);
        if (parsed && typeof parsed.url === "string" && parsed.url) {
          settled = true;
          clearTimeout(timer);
          rl.close();
          resolve(parsed);
        }
      } catch {
        // Ignore non-JSON lines before startup payload.
      }
    });

    proc.stderr.on("data", (chunk) => {
      stderrBuf += chunk.toString("utf8");
    });

    proc.once("exit", (code, signal) => {
      if (settled) return;
      settled = true;
      clearTimeout(timer);
      rl.close();
      reject(new Error(`b3d-studio exited early (code=${code}, signal=${signal}). stderr: ${stderrBuf.trim()}`));
    });
  });
}

function waitForChromeWsUrl(proc, userDataDir, timeoutMs = 15000) {
  return new Promise((resolve, reject) => {
    let settled = false;
    let stderrBuf = "";
    const activePortPath = path.join(userDataDir, "DevToolsActivePort");

    const finish = (url) => {
      if (settled) return;
      settled = true;
      clearTimeout(timer);
      clearInterval(poller);
      resolve(url);
    };

    const fail = (err) => {
      if (settled) return;
      settled = true;
      clearTimeout(timer);
      clearInterval(poller);
      reject(err);
    };

    const timer = setTimeout(() => {
      fail(new Error(`Timed out waiting for Chrome DevTools endpoint. stderr: ${stderrBuf.slice(-800).trim()}`));
    }, timeoutMs);

    const poller = setInterval(() => {
      try {
        const text = fs.readFileSync(activePortPath, "utf8").trim();
        const lines = text.split(/\r?\n/);
        if (lines.length >= 2) {
          const port = lines[0].trim();
          const wsPath = lines[1].trim();
          if (port && wsPath) finish(`ws://127.0.0.1:${port}${wsPath}`);
        }
      } catch {
        // Not written yet.
      }
    }, 100);

    proc.stderr.on("data", (chunk) => {
      const s = chunk.toString("utf8");
      stderrBuf += s;
      const m = stderrBuf.match(/DevTools listening on (ws:\/\/[^\s]+)/);
      if (m) finish(m[1]);
    });

    proc.once("exit", (code, signal) => {
      fail(new Error(`Chrome exited early (code=${code}, signal=${signal}). stderr: ${stderrBuf.slice(-800).trim()}`));
    });
  });
}

class CdpClient {
  constructor(wsUrl) {
    this.wsUrl = wsUrl;
    this.ws = null;
    this.nextId = 1;
    this.pending = new Map();
    this.listeners = new Map();
  }

  connect(timeoutMs = 10000) {
    return new Promise((resolve, reject) => {
      const ws = new WebSocket(this.wsUrl);
      this.ws = ws;
      let opened = false;
      const timer = setTimeout(() => {
        if (!opened) {
          try {
            ws.close();
          } catch {
            // Ignore.
          }
          reject(new Error(`Timed out connecting to CDP WebSocket: ${this.wsUrl}`));
        }
      }, timeoutMs);

      ws.addEventListener("open", () => {
        opened = true;
        clearTimeout(timer);
        resolve();
      });
      ws.addEventListener("error", (ev) => {
        clearTimeout(timer);
        if (!opened) reject(new Error(`CDP WebSocket error: ${ev?.message || "connection failed"}`));
      });
      ws.addEventListener("close", () => {
        for (const [, p] of this.pending) {
          clearTimeout(p.timer);
          p.reject(new Error("CDP WebSocket closed"));
        }
        this.pending.clear();
      });
      ws.addEventListener("message", (ev) => {
        let msg;
        try {
          msg = JSON.parse(String(ev.data));
        } catch {
          return;
        }
        if (typeof msg.id === "number") {
          const entry = this.pending.get(msg.id);
          if (!entry) return;
          this.pending.delete(msg.id);
          clearTimeout(entry.timer);
          if (msg.error) {
            entry.reject(new Error(`CDP ${entry.method} error: ${msg.error.message || JSON.stringify(msg.error)}`));
          } else {
            entry.resolve(msg.result || {});
          }
          return;
        }
        if (msg.method) {
          const fns = this.listeners.get(msg.method);
          if (fns) {
            for (const fn of fns) fn(msg.params || {});
          }
        }
      });
    });
  }

  on(method, fn) {
    let list = this.listeners.get(method);
    if (!list) {
      list = [];
      this.listeners.set(method, list);
    }
    list.push(fn);
  }

  send(method, params = {}, timeoutMs = 20000) {
    const id = this.nextId++;
    return new Promise((resolve, reject) => {
      const timer = setTimeout(() => {
        this.pending.delete(id);
        reject(new Error(`CDP ${method} timed out after ${timeoutMs}ms`));
      }, timeoutMs);
      this.pending.set(id, { method, resolve, reject, timer });
      this.ws.send(JSON.stringify({ id, method, params }));
    });
  }

  async evalJs(expression, { awaitPromise = true, timeoutMs = 25000 } = {}) {
    const res = await this.send(
      "Runtime.evaluate",
      {
        expression,
        returnByValue: true,
        awaitPromise,
      },
      timeoutMs
    );
    if (res.exceptionDetails) {
      const text =
        res.exceptionDetails.exception?.description ||
        res.exceptionDetails.text ||
        JSON.stringify(res.exceptionDetails);
      throw new Error(`Page JS exception: ${text}`);
    }
    return res.result?.value;
  }

  close() {
    if (!this.ws) return;
    try {
      this.ws.close();
    } catch {
      // Ignore.
    }
    this.ws = null;
  }
}

async function waitForPageTarget(browserWsUrl, timeoutMs = 10000) {
  const httpOrigin = new URL(browserWsUrl).origin.replace(/^ws/, "http");
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    try {
      const resp = await fetch(`${httpOrigin}/json/list`);
      if (resp.ok) {
        const targets = await resp.json();
        const page = targets.find((t) => t.type === "page" && t.webSocketDebuggerUrl);
        if (page) return page.webSocketDebuggerUrl;
      }
    } catch {
      // Retry.
    }
    await sleep(100);
  }
  throw new Error(`Timed out waiting for Chrome page target at ${httpOrigin}/json/list`);
}

async function waitForCondition(cdp, description, expr, timeoutMs = 25000, intervalMs = 150) {
  const deadline = Date.now() + timeoutMs;
  let lastVal = null;
  while (Date.now() < deadline) {
    try {
      lastVal = await cdp.evalJs(expr, { awaitPromise: true, timeoutMs: 10000 });
      if (lastVal) return lastVal;
    } catch {
      // Navigation or boot may still be in progress.
    }
    await sleep(intervalMs);
  }
  throw new Error(`Timed out waiting for ${description} (last=${JSON.stringify(lastVal)})`);
}

async function stopProcess(proc) {
  if (!proc || proc.exitCode !== null || proc.signalCode !== null) return;
  proc.kill("SIGTERM");
  await new Promise((resolve) => {
    const t = setTimeout(() => {
      if (proc.exitCode === null && proc.signalCode === null) {
        proc.kill("SIGKILL");
      }
      resolve();
    }, 3000);
    proc.once("exit", () => {
      clearTimeout(t);
      resolve();
    });
  });
}

async function main() {
  if (typeof fetch !== "function" || typeof WebSocket !== "function") {
    throw new Error("Node 20+/22+ with global fetch and WebSocket is required.");
  }

  const { outDir } = parseArgs(process.argv.slice(2));
  const bundle = process.env.B3D_STUDIO_BUNDLE;
  const studioBin = path.join(bundle || path.join(REPO_ROOT, "build"), "b3d-studio");
  const wasmFile = path.join(bundle || path.join(REPO_ROOT, "build"), "studio.wasm");
  const uiDir = path.join(bundle || path.join(REPO_ROOT, "studio"), "ui");
  const exampleFolder = path.join(REPO_ROOT, "examples", "observatory");

  assert(
    fs.existsSync(studioBin),
    `Missing ${studioBin}. Build it first with: blood build b3d_studio.main -o build/b3d-studio`
  );
  assert(
    fs.existsSync(wasmFile),
    `Missing ${wasmFile}. Build it first with: blood build studio_web --target wasm32-unknown-unknown --emit cdylib -o build/studio.wasm`
  );
  assert(fs.existsSync(uiDir), `Missing UI directory: ${uiDir}`);
  assert(fs.existsSync(exampleFolder), `Missing example folder: ${exampleFolder}`);

  const chromePath = findChrome();
  const tempDirs = [];
  const makeTemp = (prefix) => {
    const dir = fs.mkdtempSync(path.join(os.tmpdir(), prefix));
    tempDirs.push(dir);
    return dir;
  };

  const report = {
    ok: false,
    startedAt: new Date().toISOString(),
    chrome: chromePath,
    steps: {},
    consoleErrors: [],
    jsExceptions: [],
    httpErrors: [],
    thumb200Count: 0,
    error: null,
  };

  let studioProc = null;
  let chromeProc = null;
  let cdp = null;
  let screenshotSaved = false;

  const writeReport = () => {
    if (!outDir) return;
    fs.mkdirSync(outDir, { recursive: true });
    fs.writeFileSync(path.join(outDir, "studio-smoke-report.json"), `${JSON.stringify(report, null, 2)}\n`, "utf8");
  };

  const tryCaptureScreenshot = async () => {
    if (!outDir || !cdp || screenshotSaved) return;
    try {
      const shot = await cdp.send("Page.captureScreenshot", { format: "png" }, 15000);
      if (shot?.data) {
        fs.mkdirSync(outDir, { recursive: true });
        const buf = Buffer.from(shot.data, "base64");
        fs.writeFileSync(path.join(outDir, "studio-smoke.png"), buf);
        report.screenshotBytes = buf.length;
        screenshotSaved = true;
      }
    } catch {
      // Best-effort capture on failure.
    }
  };

  try {
    const xdgConfig = makeTemp("b3d-studio-cfg-");
    const xdgCache = makeTemp("b3d-studio-cache-");
    const chromeProfile = makeTemp("b3d-studio-chrome-");

    studioProc = spawn(
      studioBin,
      ["--port", "0", "--no-vault", "--print-url", "--ui-dir", uiDir, "--wasm", wasmFile],
      {
        cwd: REPO_ROOT,
        env: {
          ...process.env,
          XDG_CONFIG_HOME: xdgConfig,
          XDG_CACHE_HOME: xdgCache,
        },
        stdio: ["ignore", "pipe", "pipe"],
      }
    );

    const startup = await waitForStudioStartup(studioProc);
    report.studioPort = startup.port;

    const chromeArgs = [
      "--headless=new",
      "--remote-debugging-port=0",
      "--window-size=1280,800",
      "--no-sandbox",
      "--disable-dev-shm-usage",
      "--disable-gpu-sandbox",
      "--no-first-run",
      "--no-default-browser-check",
      "--disable-background-timer-throttling",
      "--disable-renderer-backgrounding",
      "--enable-webgl",
      "--ignore-gpu-blocklist",
      "--use-gl=angle",
      "--use-angle=swiftshader-webgl",
      "--enable-unsafe-swiftshader",
      `--user-data-dir=${chromeProfile}`,
      "about:blank",
    ];
    chromeProc = spawn(chromePath, chromeArgs, {
      stdio: ["ignore", "ignore", "pipe"],
    });

    const browserWsUrl = await waitForChromeWsUrl(chromeProc, chromeProfile);
    const pageWsUrl = await waitForPageTarget(browserWsUrl);
    cdp = new CdpClient(pageWsUrl);
    await cdp.connect();

    cdp.on("Runtime.consoleAPICalled", (params) => {
      if (params.type === "error") {
        const text = (params.args || [])
          .map((a) => a.value ?? a.description ?? JSON.stringify(a))
          .join(" ");
        report.consoleErrors.push(text);
      }
    });
    cdp.on("Log.entryAdded", (params) => {
      const entry = params.entry;
      if (entry && entry.level === "error") {
        report.consoleErrors.push(`${entry.source || "log"}: ${entry.text || ""}${entry.url ? ` (${entry.url})` : ""}`);
      }
    });
    cdp.on("Runtime.exceptionThrown", (params) => {
      const d = params.exceptionDetails || {};
      report.jsExceptions.push(d.exception?.description || d.text || "uncaught exception");
    });
    cdp.on("Network.responseReceived", (params) => {
      const resp = params.response || {};
      const status = Number(resp.status || 0);
      const url = String(resp.url || "");
      if (status >= 400) {
        report.httpErrors.push({ status, url });
      }
      if (status === 200 && url.includes("/api/thumb/")) {
        report.thumb200Count++;
      }
    });

    await cdp.send("Runtime.enable");
    await cdp.send("Log.enable");
    await cdp.send("Page.enable");
    await cdp.send("Network.enable");

    // Software WebGL spends minutes on Ultra. These checks compare motion and state, not finish.
    await cdp.send("Page.addScriptToEvaluateOnNewDocument", { source: `window.B3D_QUALITY = 0; (${installDriver})()` });

    // 1. Navigate and wait for Studio ready state.
    await cdp.send("Page.navigate", { url: startup.url });
    await waitForCondition(
      cdp,
      "Studio boot (tell().game, .asset-card list, hidden loading banner)",
      `(() => {
        const s = window.studioTest;
        if (!s) return false;
        const t = s.tell();
        const cards = document.querySelectorAll('.asset-card').length;
        const loading = document.getElementById('viewport-loading');
        return Boolean(t && t.game && cards > 0 && loading && loading.classList.contains('hidden'));
      })()`,
      30000
    );

    const catalogInfo = await cdp.evalJs(`(() => {
      const assets = window.studioTest.getAssets();
      const builtinCount = assets.filter(a => a.id.startsWith("builtin:")).length;
      const nonBuiltinCount = assets.length - builtinCount;
      return { total: assets.length, builtinCount, nonBuiltinCount };
    })()`);
    assert(catalogInfo.builtinCount === 0, "Removed samples returned to the catalog");
    assert(
      catalogInfo.nonBuiltinCount >= 1,
      `Expected auto-discovered examples/ assets, got ${catalogInfo.nonBuiltinCount}`
    );
    report.steps.boot = catalogInfo;

    // 2. Verify pure-Blood 3D thumbnails load with 200 OK (>= 3 loaded <img>).
    const thumbDeadline = Date.now() + 25000;
    let loadedThumbs = 0;
    while (Date.now() < thumbDeadline) {
      loadedThumbs = await cdp.evalJs(
        `Array.from(document.querySelectorAll('.asset-card img.asset-thumb')).filter(img => img.complete && img.naturalWidth > 0).length`
      );
      if (loadedThumbs >= 3 && report.thumb200Count >= 3) break;
      await sleep(200);
    }
    assert(loadedThumbs >= 3, `Expected >= 3 loaded thumbnail <img> elements, got ${loadedThumbs}`);
    assert(report.thumb200Count >= 3, `Expected >= 3 /api/thumb/ 200 OK responses, got ${report.thumb200Count}`);
    report.steps.thumbnails = { loadedImgs: loadedThumbs, thumb200Count: report.thumb200Count };

    // 3. Exercise live UI controls, asset cache hit, and recipe schema.
    const viewCheckRes = await cdp.evalJs(`(() => {
      const click = (sel) => {
        const el = document.querySelector(sel);
        if (!el) throw new Error('Missing element: ' + sel);
        el.click();
        return el;
      };
      const v1 = click('#view-seg [data-view="1"]');
      const viewAfter = window.studioTest.getState().view;
      const v1Checked = v1.getAttribute('aria-checked');

      click('#check-seg [data-check="1"]');
      const checkValues = window.studioTest.getState().check;
      click('#check-seg [data-check="2"]');
      const checkSil = window.studioTest.getState().check;
      click('#check-seg [data-check="0"]');
      const checkColor = window.studioTest.getState().check;

      const slider = document.getElementById('slider-arm-space');
      const fill = document.getElementById('fill-arm-space');
      if (!slider || !fill) throw new Error('Missing arm-space slider or fill');
      slider.value = '0.25';
      slider.dispatchEvent(new Event('input', { bubbles: true }));
      const armSpace = window.studioTest.getState().arm_space;
      const fillTransform = fill.style.transform || '';

      return { viewAfter, v1Checked, checkValues, checkSil, checkColor, armSpace, fillTransform };
    })()`);
    assert(viewCheckRes.viewAfter === 1 && viewCheckRes.v1Checked === "true", `View switch failed: ${JSON.stringify(viewCheckRes)}`);
    assert(
      viewCheckRes.checkValues === 1 && viewCheckRes.checkSil === 2 && viewCheckRes.checkColor === 0,
      `Check switch failed: ${JSON.stringify(viewCheckRes)}`
    );
    assert(Math.abs(viewCheckRes.armSpace - 0.25) < 1e-6, `arm-space state did not update: ${viewCheckRes.armSpace}`);
    assert(
      viewCheckRes.fillTransform.includes("scaleX"),
      `Expected arm-space fill transform to contain scaleX, got: ${viewCheckRes.fillTransform}`
    );

    const cacheRes = await cdp.evalJs(
      `(async () => {
        const s = window.studioTest;
        const assets = s.getAssets();
        const first = assets[0];
        const second = assets[1];
        if (!first || !second) throw new Error('Need at least 2 assets to test switching');
        await s.selectAsset(second.id);
        await s.selectAsset(first.id);
        await s.selectAsset(second.id);
        const stats = s.getCacheStats();
        await s.selectAsset(first.id);
        return { firstId: first.id, secondId: second.id, stats };
      })()`,
      { awaitPromise: true, timeoutMs: 30000 }
    );
    assert(cacheRes.stats.hits >= 1, `Expected GLB cache hit >= 1, got: ${JSON.stringify(cacheRes)}`);

    const recipeMd = await cdp.evalJs(`window.studioTest.getRecipe()`);
    assert(typeof recipeMd === "string" && recipeMd.length > 0, "getRecipe() returned empty output");
    const jsonMatch = recipeMd.match(/```json\n([\s\S]+?)\n```/);
    assert(Boolean(jsonMatch), "getRecipe() missing fenced json block");
    const recipe = JSON.parse(jsonMatch[1]);
    assert(recipe.schema === "blood3d.studio_recipe.v1", `Unexpected recipe schema: ${recipe.schema}`);
    report.steps.controls = {
      ...viewCheckRes,
      cache: cacheRes,
      recipeSchema: recipe.schema,
    };

    // 4. Exercise live Folder API: add examples/observatory, verify saved, refresh, remove.
    const folderRes = await cdp.evalJs(
      `(async (targetDir) => {
        const s = window.studioTest;
        const added = await s.addFolder(targetDir);
        if (!added?.ok) throw new Error('addFolder failed: ' + JSON.stringify(added));
        const afterAdd = s.getFolders();
        const saved = afterAdd.find(f => f.source === 'saved');
        if (!saved) throw new Error('Expected a saved folder after addFolder: ' + JSON.stringify(afterAdd));
        const refreshed = await s.refreshCatalog();
        if (!refreshed?.ok) throw new Error('refreshCatalog failed: ' + JSON.stringify(refreshed));
        const removed = await s.removeFolder(saved.path);
        if (!removed?.ok) throw new Error('removeFolder failed: ' + JSON.stringify(removed));
        const afterRemove = s.getFolders();
        return {
          savedPath: saved.path,
          savedCountAfterAdd: saved.count,
          refreshedCount: refreshed.count,
          remainingSaved: afterRemove.filter(f => f.source === 'saved').length,
        };
      })(${JSON.stringify(exampleFolder)})`,
      { awaitPromise: true, timeoutMs: 30000 }
    );
    assert(folderRes.remainingSaved === 0, `Expected 0 saved folders after remove, got ${folderRes.remainingSaved}`);
    report.steps.folders = folderRes;

    const empty = makeTemp("studio-empty-");
    await cdp.evalJs(`(async dir => {
      const s = window.studioTest;
      if (!(await s.addFolder(dir)).ok || s.getAssets().length || s.getState().ready ||
          document.querySelector('#empty-library').classList.contains('hidden') || s.getRecipe()) {
        throw new Error('Empty library retained a sample or the previous selection');
      }
      if (!(await s.removeFolder(dir)).ok || !s.getState().ready ||
          !document.querySelector('#empty-library').classList.contains('hidden')) {
        throw new Error('Could not recover from an empty library');
      }
    })(${JSON.stringify(empty)})`);

    // Wait for asset viewport to settle cleanly after folder restore.
    await waitForCondition(
      cdp,
      "Studio ready before screenshot",
      `(() => {
        const t = window.studioTest?.tell();
        const loading = document.getElementById('viewport-loading');
        return Boolean(t && t.game && loading && loading.classList.contains('hidden'));
      })()`,
      15000
    );
    await sleep(300);

    // 5. Verify non-blank composited WebGL viewport pixels (using Page.captureScreenshot so
    //    we check the real presented frame without stalling on nested SwiftShader rAFs).
    const canvasMeta = await cdp.evalJs(
      `(() => {
        const canvas = document.getElementById('gl');
        if (!canvas) return { ok: false, reason: 'missing #gl canvas' };
        const gl = canvas.getContext('webgl2');
        const lost = gl ? gl.isContextLost() : true;
        const rect = canvas.getBoundingClientRect();
        return {
          ok: true,
          lost,
          width: canvas.width,
          height: canvas.height,
          rect: { x: rect.left, y: rect.top, w: rect.width, h: rect.height },
          dpr: window.devicePixelRatio || 1,
        };
      })()`,
      { awaitPromise: false, timeoutMs: 10000 }
    );
    assert(canvasMeta.ok && !canvasMeta.lost, `WebGL canvas unavailable/lost: ${JSON.stringify(canvasMeta)}`);
    assert(
      canvasMeta.width > 0 && canvasMeta.height > 0 && canvasMeta.rect.w > 0 && canvasMeta.rect.h > 0,
      `Invalid WebGL canvas dimensions: ${JSON.stringify(canvasMeta)}`
    );

    const shot = await cdp.send("Page.captureScreenshot", { format: "png" }, 20000);
    assert(shot?.data, "Page.captureScreenshot returned empty image data");
    const shotBuf = Buffer.from(shot.data, "base64");
    report.screenshotBytes = shotBuf.length;
    if (outDir) {
      fs.mkdirSync(outDir, { recursive: true });
      fs.writeFileSync(path.join(outDir, "studio-smoke.png"), shotBuf);
      screenshotSaved = true;
    }

    const canvasCheck = await cdp.evalJs(
      `new Promise((resolve, reject) => {
        const img = new Image();
        img.onload = () => {
          const sx = Math.max(0, Math.floor(${canvasMeta.rect.x} * ${canvasMeta.dpr}));
          const sy = Math.max(0, Math.floor(${canvasMeta.rect.y} * ${canvasMeta.dpr}));
          const sw = Math.max(1, Math.min(img.naturalWidth - sx, Math.floor(${canvasMeta.rect.w} * ${canvasMeta.dpr})));
          const sh = Math.max(1, Math.min(img.naturalHeight - sy, Math.floor(${canvasMeta.rect.h} * ${canvasMeta.dpr})));
          const probe = document.createElement('canvas');
          probe.width = 64;
          probe.height = 64;
          const ctx = probe.getContext('2d');
          ctx.drawImage(img, sx, sy, sw, sh, 0, 0, 64, 64);
          const data = ctx.getImageData(0, 0, 64, 64).data;
          let nonZero = 0;
          let minSum = 765;
          let maxSum = 0;
          const colors = new Set();
          for (let i = 0; i < data.length; i += 4) {
            const r = data[i], g = data[i + 1], b = data[i + 2];
            const s = r + g + b;
            if (s > 0) nonZero++;
            if (s < minSum) minSum = s;
            if (s > maxSum) maxSum = s;
            colors.add(((r >> 3) << 10) | ((g >> 3) << 5) | (b >> 3));
          }
          resolve({
            ok: true,
            width: ${canvasMeta.width},
            height: ${canvasMeta.height},
            lost: ${canvasMeta.lost},
            sampleRect: { sx, sy, sw, sh },
            nonZero,
            totalPixels: 64 * 64,
            minSum,
            maxSum,
            spread: maxSum - minSum,
            distinctColors: colors.size,
          });
        };
        img.onerror = () => reject(new Error('Failed to decode screenshot PNG for canvas probe'));
        img.src = ${JSON.stringify(`data:image/png;base64,${shot.data}`)};
      })`,
      { awaitPromise: true, timeoutMs: 15000 }
    );
    assert(canvasCheck.nonZero > 100, `WebGL canvas appears blank: ${JSON.stringify(canvasCheck)}`);
    assert(
      canvasCheck.distinctColors >= 4 && canvasCheck.spread >= 16,
      `WebGL canvas lacks rendered content variance: ${JSON.stringify(canvasCheck)}`
    );
    report.steps.canvas = canvasCheck;

    // 6. Check the presented mesh, independently of the Wasm clock and pose hash.
    const fixtures = makeTemp("studio-clips-");
    const cases = [["static",0], ["rigid",1], ["custom",1], ["custom",2], ["humanoid",1]];
    const project = path.basename(fixtures);
    fs.writeFileSync(path.join(xdgConfig, "blood-3d", "studio-library.json"), JSON.stringify({
      [project]: {
        "rigid1.glb": { category: "Machines", tags: ["brass", "pennant"] },
        "custom1.glb": { category: "Machines", tags: ["brass"] },
        "custom2.glb": { category: "Creatures", tags: ["winged"] },
      },
    }));
    for (const [rig, count] of cases) {
      fs.writeFileSync(path.join(fixtures, `${rig}${count}.glb`), fixture(rig, count));
    }
    const added = await cdp.evalJs(`window.studioTest.addFolder(${JSON.stringify(fixtures)})`);
    assert(added.ok, "Cannot mount clip fixtures");
    const ui = (code) => cdp.evalJs(`(async () => {
      const s = window.studioTest;
      const click = selector => document.querySelector(selector).click();
      const seek = t => {
        const input = document.querySelector('#timeline');
        input.value = t;
        input.dispatchEvent(new Event('input'));
      };
      ${code}
    })()`);
    report.steps.library = await ui(`
      const change = (id, value) => {
        const el = document.getElementById(id);
        el.value = value;
        el.dispatchEvent(new Event(id === 'asset-search' ? 'input' : 'change'));
      };
      const names = () => [...document.querySelectorAll('details[open] .asset-name')].map(el => el.textContent);
      change('project-filter', ${JSON.stringify(project)});
      const group = [...document.querySelectorAll('#asset-grid summary')].find(el => el.textContent === 'Machines2');
      if (!group || names().length !== 5) throw new Error('Project or category grouping failed');
      group.click();
      if (names().length !== 3) throw new Error('Category collapse failed');
      change('category-filter', 'Creatures');
      if (names().join() !== 'custom2' || document.querySelector('#tag-filter option[value="brass"]')) {
        throw new Error('Category leaked unrelated assets or tags');
      }
      change('category-filter', '');
      change('tag-filter', 'brass');
      if (names().join() !== 'custom1,rigid1') throw new Error('Tag filter failed');
      change('rig-filters', 'rigid');
      if (names().join() !== 'rigid1') throw new Error('Rig intersection failed');
      change('rig-filters', 'all');
      change('asset-search', 'pennant MACHINES');
      if (names().join() !== 'rigid1') throw new Error('Combined search failed');
      change('asset-search', '');
      change('project-filter', '');
      if (document.getElementById('tag-filter').value || document.querySelector('option[value="Built-in"]')) throw new Error('Stale project filters');
      return { projectCount: 5, brass: 2, brassRigid: 1 };`);
    await ui(`if (!s.tell().game.paused) click('#btn-play-pause'); click('[data-view="3"]')`);
    async function frame(label) {
      await ui(`for (let i=0;i<3;i++) await new Promise(requestAnimationFrame)`);
      // Compare the rendered scene below the overlaid native renderer select.
      // Chrome can dither the control differently when it becomes enabled.
      const clip = await ui(`const {x,width,bottom} = document.querySelector('#gl').getBoundingClientRect();
        const y = Math.ceil(document.querySelector('.renderer').getBoundingClientRect().bottom) + 1;
        return {x,y,width,height:bottom-y,scale:1}`);
      const { data } = await cdp.send("Page.captureScreenshot", { format: "png", clip });
      if (outDir) fs.writeFileSync(path.join(outDir, `${label}.png`), Buffer.from(data, "base64"));
      return data;
    }
    async function center(label) {
      const data = await frame(label);
      const x = await ui(`const img = new Image(); img.src = 'data:image/png;base64,${data}'; await img.decode();
        const canvas = document.createElement('canvas');
        canvas.width = img.width; canvas.height = img.height;
        const ctx = canvas.getContext('2d'); ctx.drawImage(img,0,0);
        const rgba = ctx.getImageData(0,0,img.width,img.height).data;
        let n=0, sum=0;
        for (let i=0;i<rgba.length;i+=4) {
          if (rgba[i]>100 && rgba[i]>rgba[i+1]+50 && rgba[i]>rgba[i+2]+50) {
            n++; sum+=(i/4)%img.width;
          }
        }
        return n>500 ? sum/n : null;`);
      assert(x !== null, `${label}: red mesh missing`);
      return x;
    }
    report.steps.motion = {};
    await ui(`await s.selectAsset(s.getAssets().find(a=>a.name==='humanoid1').id);
      click('[data-walk="2"]'); click('[data-check="2"]'); seek(0)`);
    const initial = await frame("procedural-start");
    await ui("seek(s.tell().game.duration * .33)");
    assert(initial !== await frame("procedural-stride"), "Procedural silhouette stayed still");
    await ui("seek(0)");
    assert(initial === await frame("procedural-return"), "Procedural seek changed the start pose");
    await ui(`click('[data-check="0"]'); click('#native-clips-list button')`);
    fs.writeFileSync(path.join(fixtures,"throw.glb"),fixture("action",1));
    const other = makeTemp("studio-elsewhere-");
    fs.writeFileSync(path.join(other,"static0.glb"),fixture("static",0));
    assert((await cdp.evalJs(`window.studioTest.addFolder(${JSON.stringify(other)})`)).ok, "Cannot mount second project");
    await ui(`const parts = s.getAssets().filter(a=>a.name==='static0');
      await s.selectAsset(parts.find(a=>a.project!==${JSON.stringify(project)}).id);
      if (document.querySelector('#action-links button')) throw new Error('Action leaked across projects');
      await s.selectAsset(parts.find(a=>a.project===${JSON.stringify(project)}).id);
      click('#action-links button')`);
    await waitForCondition(cdp, "recorded action", `window.studioTest.getState().ready &&
      window.studioTest.getState().asset.category === 'Actions' && !!document.querySelector('#action-events button')`);
    await ui(`click('#action-events button'); const g = s.tell().game;
      if (!g.paused || Math.round(g.time*60)!==22 || !s.getRecipe().includes('"role": "Dart"')) throw new Error('Release missed');
      click('#btn-save-a')`);
    const release = await center("release");
    await ui("click('#previous-frame')");
    const before = await center("before");
    await ui("click('#action-events button:last-child'); click('#previous-frame')");
    const flight = await center("flight");
    await ui("click('#next-frame')");
    const impact = await center("impact");
    assert(before > release + 15 && flight > impact + 15, `Dart visibility at release and impact: ${before}, ${release}, ${flight}, ${impact}`);
    await ui(`click('[data-slot="A"]')`);
    assert(Math.abs(await center("release-recall") - release) < .25, "Action recall lost release pose");
    await ui(`click('#action-links button')`);
    await waitForCondition(cdp, "back to arm", `window.studioTest.getState().ready &&
      window.studioTest.getState().asset.name === 'rigid1' && !!document.querySelector('#action-links button')`);
    report.steps.action = {before, release, flight, impact};
    assert((await cdp.evalJs(`window.studioTest.removeFolder(${JSON.stringify(other)})`)).ok, "Cannot unmount second project");
    const checkF3D = Boolean(bundle) || process.env.B3D_STUDIO_F3D === "1";
    const chooseRenderer = value => ui(`const r = document.querySelector('#renderer');
      r.value = '${value}'; r.dispatchEvent(new Event('change'))`);
    const switchRenderer = async value => {
      await chooseRenderer(value);
      const result = await waitForCondition(cdp, `${value} viewport`, `window.studioTest.getState().renderer === '${value}' ||
        document.querySelector('#viewport-error-text').textContent`);
      assert(result === true, `${value}: ${result}`);
    };
    if (checkF3D) {
      // A rejected module import is cached by the browser as well as by Studio.
      await ui(`await s.selectAsset(s.getAssets().find(a=>a.name==='rigid1').id)`);
      const intercepted = new Promise(resolve => cdp.on("Fetch.requestPaused", resolve));
      await cdp.send("Fetch.enable", { patterns: [{urlPattern: "*/f3d.js*"}] });
      await chooseRenderer("F3D");
      const { requestId } = await Promise.race([intercepted, sleep(10000).then(() => { throw new Error("F3D import missing"); })]);
      await cdp.send("Fetch.fulfillRequest", {
        requestId, responseCode: 200,
        responseHeaders: [{name: "Content-Type", value: "text/javascript"}],
        body: Buffer.from(`throw new Error("temporary startup failure")`).toString("base64"),
      });
      await waitForCondition(cdp, "startup failure", `document.querySelector('#viewport-error-text').textContent.includes('temporary startup failure')`);
      await cdp.send("Fetch.disable");
      assert(await ui(`return s.getState().renderer === 'Blood' && !document.querySelector('#renderer').disabled`), "No fallback after failed import");
      // A trap can leave the whole Wasm instance unusable. Keep the actual
      // bindings and renderer, but make the first viewer fail on reimport.
      const bridge = new Promise(resolve => cdp.on("Fetch.requestPaused", resolve));
      await cdp.send("Fetch.enable", { patterns: [{urlPattern:"*/studio-f3d.js?retry=*"}] });
      await chooseRenderer("F3D");
      const retry = await Promise.race([bridge, sleep(10000).then(() => { throw new Error("F3D retry missing"); })]);
      await cdp.send("Fetch.fulfillRequest", {
        requestId:retry.requestId, responseCode:200,
        responseHeaders:[{name:"Content-Type",value:"text/javascript"}],
        body:Buffer.from(`import {createF3D as create} from "./studio-f3d.js?probe";
          export async function createF3D(canvas) {
            const viewer = await create(canvas);
            const load = viewer.load;
            let used = false;
            viewer.load = (...args) => {
              if ((used || window.forceTrap === 'always') && window.forceTrap) {
                window.traps = (window.traps || 0) + 1;
                throw new WebAssembly.RuntimeError("memory access out of bounds");
              }
              used = true;
              return load(...args);
            };
            return viewer;
          }`).toString("base64"),
      });
      await cdp.send("Fetch.disable");
      await waitForCondition(cdp, "F3D startup retry", `window.studioTest.getState().renderer === 'F3D'`);
      // Drive the real host at 60 Hz across the switch, even on a slow CI GPU.
      const ticks = await ui(`
        const raf = window.requestAnimationFrame.bind(window);
        // Saturate the accumulator, then leave half a tick to avoid rounding
        // across an exact tick boundary on machines with different frame rates.
        let now, step = 1000/120;
        window.requestAnimationFrame = cb => raf(t => cb(now = now == null ? t + 100 : now + step));
        try {
          await new Promise(raf);
          await new Promise(raf);
          await new Promise(raf);
          step = 1000/60;
          seek(0);
          click('#btn-play-pause');
          for (let i=0; i<8; i++) await new Promise(raf);
          const before = s.tell().game.time;
          const r = document.querySelector('#renderer');
          r.value = 'Blood'; r.dispatchEvent(new Event('change'));
          await new Promise(raf);
          const after = s.tell().game.time;
          click('#btn-play-pause');
          return [before*60, (after-before)*60, s.getState().renderer];
        } finally { window.requestAnimationFrame = raf; }`);
      assert(Math.abs(ticks[0]-8)<.01 && Math.abs(ticks[1]-1)<.01 && ticks[2]==="Blood", `Renderer clock: ${ticks}`);
      report.steps.retryAndSwitch = ticks;
    }
    for (const [rig, count] of cases) {
      const name = rig + count;
      const result = await ui(`await s.selectAsset(s.getAssets().find(a=>a.name==='${name}').id);
        return [s.tell().game.rig, s.tell().game.native_clips.length,
          document.querySelector('#transport').classList.contains('hidden'), s.getState().ready]`);
      assert(JSON.stringify(result) === JSON.stringify([rig,count,!count,true]), `${name}: ${result}`);
      const start = await center(`${name}-start`);
      if (rig === "rigid") {
        await ui("seek(.25)");
        const fixed = await frame("fixed-grid");
        await ui(`click('[data-motion="1"]'); seek(.25)`);
        assert(fixed !== await frame("moving-grid"), "Travel did not change the grid");
        await ui(`click('[data-motion="0"]')`);
        assert(fixed === await frame("restored-grid"), "In place left the stage displaced");
        const stopped = await ui(`seek(.5); const g = s.tell().game;
          return !g.grid_scroll && !g.position[2] && g.ground_speed === 0 &&
            document.querySelector('#ground-row').classList.contains('hidden') &&
            s.getRecipe().includes('"ground_m_s": 0')`);
        assert(stopped, "In place resumed travel after seek");
      }
      if (!count) {
        if (checkF3D) {
          await ui("window.forceTrap = true");
          await switchRenderer("F3D");
          assert(await ui("window.forceTrap = false; return window.traps === 1"), "Missing Wasm reimport trap");
          await center("static-f3d");
          await switchRenderer("Blood");
        }
        continue;
      }
      await ui("seek(s.tell().game.duration)");
      const end = await center(`${name}-end`);
      assert(end > start + 50, `${name} end pose: ${start} -> ${end}`);
      report.steps.motion[name] = { start, end };
      if (rig === "rigid") {
        await ui("click('#loop'); seek(.99); click('#btn-play-pause')");
        await waitForCondition(cdp, "hold final key", "window.studioTest.tell().game.paused");
        assert(Math.abs(await center("once") - end) < .25, "Playback missed the last key");
        await ui(`click('#loop'); seek(.99); click('#btn-play-pause');
          for (let i=0; i<20 && s.tell().game.time>.9; i++) await new Promise(requestAnimationFrame);
          click('#btn-play-pause')`);
        assert(await center("wrapped") < start + (end - start) * .5, "Loop did not return to the first half");
        await ui("seek(1)");
      }
      if (checkF3D) {
        await switchRenderer("F3D");
        const fEnd = await center(`${name}-f3d-end`);
        const first = await frame(`${name}-first`);
        await ui("seek(0)");
        const fStart = await center(`${name}-f3d-start`);
        assert(fEnd > fStart + 50, `F3D ${name}: ${fStart} -> ${fEnd}`);
        report.steps.motion[name].f3d = { start: fStart, end: fEnd };
        if (count === 2) {
          await ui("click('#native-clips-list button:last-child'); seek(1)");
          assert(await center("f3d-other") < fStart - 50, "F3D did not switch clips");
          await ui("click('#native-clips-list button:first-child')");
        }
        await ui("seek(s.tell().game.duration)");
        assert(first === await frame(`${name}-return`), `F3D ${name}: first and recalled frames differ`);
        await switchRenderer("Blood");
      }
      if (rig === "humanoid") {
        const retargeted = await ui(`click('[data-walk="1"]');
          return document.querySelector('#renderer').disabled && s.getRecipe().includes('"source": "retargeted"')`);
        assert(retargeted && await center("retarget") < end - 50, "Retargeting left the authored pose active");
      }
      if (count !== 2) continue;
      await ui("click('#previous-frame')");
      const back = await center("back");
      assert(back < end - 1 && back > end - 6, `One step back: ${back} vs ${end}`);
      assert(Math.abs(await center("hold") - back) < .25, "Paused mesh drifted");
      await ui("click('#next-frame')");
      assert(Math.abs(await center("forward") - end) < .25, "Forward step lost the end pose");
      await ui(`seek(0); seek(1); click('#btn-save-a'); click('#native-clips-list button:last-child'); seek(1)`);
      assert(await center("other") < start - 50, "Second clip did not move left");
      await ui(`click('[data-slot="A"]')`);
      assert(Math.abs(await center("recall") - end) < .25, "A did not restore the pose");
      const payload = await ui("return s.getRecipe()");
      const copy = JSON.parse(payload.split("```json\n")[1].split("\n```")[0]);
      assert(copy.walk === "Right, slow" && copy.animation.index === 0 && copy.animation.time === 1 &&
        copy.asset.provenance.modeling === "Hand built" && copy.asset.provenance.execution === "Unknown",
        "Handoff lost the authored clip, time or provenance");
    }

    // A and B have different durations, stage scales, camera settings and poses.
    await ui(`
      const select = name => s.selectAsset(s.getAssets().find(a=>a.name===name).id);
      await select('rigid1'); seek(.25); s.setParam(15,12); s.setParam(16,18); s.setParam(17,3); click('#btn-save-a');
      await select('humanoid1'); click('#native-clips-list button'); seek(1.5);
      s.setParam(15,35); s.setParam(16,29); s.setParam(17,6); click('#btn-save-b')`);
    const recall = async (slot, name, time, az, el, distance) => {
      await ui(`click('${slot === "match" ? "#match-a" : `[data-slot="${slot}"]`}')`);
      await waitForCondition(cdp, `recall ${slot}`, `(() => {
        const state = window.studioTest.getState();
        return state.ready && state.activeSlot === '${slot === "match" ? "B" : slot}' && state.asset.name === '${name}';
      })()`);
      const g = await ui("return s.tell().game");
      const cam = g.camera;
      assert(g.paused && Math.abs(g.time-time)<.001 && cam.azimuth===az && cam.elevation===el &&
        Math.abs(cam.distance-distance)<.001, `Recall ${slot}: ${JSON.stringify([g.time, g.scale, cam])}`);
      return g;
    };
    const a = await recall("A", "rigid1", .25, 12, 18, 3);
    const b = await recall("B", "humanoid1", 1.5, 35, 29, 6);
    assert(a.duration === 1 && b.duration === 2 && a.scale !== b.scale, `Invalid comparison fixtures: ${a.scale}, ${b.scale}`);
    await recall("A", "rigid1", .25, 12, 18, 3);
    const matched = await recall("match", "humanoid1", .5, 12, 18, 3*b.scale/a.scale);
    report.steps.comparison = [a, b, matched].map(g => [g.time, g.scale, g.camera.distance]);

    if (checkF3D) {
      await ui(`window.forceTrap = 'always'; window.traps = 0`);
      await chooseRenderer("F3D");
      await waitForCondition(cdp, "repeated trap fallback", `document.querySelector('#viewport-error-text').textContent.includes('memory access out of bounds')`);
      assert(await ui(`window.forceTrap = false; return window.traps === 2 && s.getState().renderer === 'Blood'`),
        "Wasm recovery must stop after a single retry");
      await switchRenderer("F3D");
      await center("recovered");
      await switchRenderer("Blood");
    }

    // 7. Strict error assertions.
    assert(report.consoleErrors.length === 0, `Console errors detected: ${JSON.stringify(report.consoleErrors)}`);
    assert(report.jsExceptions.length === 0, `Uncaught JS exceptions detected: ${JSON.stringify(report.jsExceptions)}`);
    assert(report.httpErrors.length === 0, `HTTP >=400 errors detected: ${JSON.stringify(report.httpErrors)}`);

    report.ok = true;
    report.finishedAt = new Date().toISOString();
    writeReport();
    console.log(JSON.stringify(report, null, 2));
  } catch (err) {
    report.ok = false;
    report.error = err?.message || String(err);
    report.finishedAt = new Date().toISOString();
    await tryCaptureScreenshot();
    writeReport();
    console.error(JSON.stringify(report, null, 2));
    process.exitCode = 1;
  } finally {
    cdp?.close();
    await stopProcess(chromeProc);
    await stopProcess(studioProc);
    for (const dir of tempDirs) {
      try {
        fs.rmSync(dir, { recursive: true, force: true });
      } catch {
        // Best-effort cleanup.
      }
    }
  }
}

main().catch((err) => {
  console.error(JSON.stringify({ ok: false, error: err?.message || String(err) }, null, 2));
  process.exit(1);
});
