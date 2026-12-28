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
  const studioBin = path.join(REPO_ROOT, "build", "b3d-studio");
  const wasmFile = path.join(REPO_ROOT, "build", "studio.wasm");
  const uiDir = path.join(REPO_ROOT, "studio", "ui");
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

    // 1. Navigate and wait for Studio ready state.
    await cdp.send("Page.navigate", { url: startup.url });
    await waitForCondition(
      cdp,
      "Studio boot (tell().game, .asset-card list, hidden loading banner)",
      `(() => {
        const s = window.__B3D_STUDIO;
        if (!s) return false;
        const t = s.tell();
        const cards = document.querySelectorAll('.asset-card').length;
        const loading = document.getElementById('viewport-loading');
        return Boolean(t && t.game && cards > 0 && loading && loading.classList.contains('hidden'));
      })()`,
      30000
    );

    const catalogInfo = await cdp.evalJs(`(() => {
      const assets = window.__B3D_STUDIO.getAssets();
      const builtinCount = assets.filter(a => a.builtin).length;
      const nonBuiltinCount = assets.filter(a => !a.builtin).length;
      return { total: assets.length, builtinCount, nonBuiltinCount };
    })()`);
    assert(catalogInfo.builtinCount >= 3, `Expected >= 3 built-in assets, got ${catalogInfo.builtinCount}`);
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
      const viewAfter = window.__B3D_STUDIO.getState().view;
      const v1Checked = v1.getAttribute('aria-checked');

      click('#check-seg [data-check="1"]');
      const checkValues = window.__B3D_STUDIO.getState().check;
      click('#check-seg [data-check="2"]');
      const checkSil = window.__B3D_STUDIO.getState().check;
      click('#check-seg [data-check="0"]');
      const checkColor = window.__B3D_STUDIO.getState().check;

      const slider = document.getElementById('slider-arm-space');
      const fill = document.getElementById('fill-arm-space');
      if (!slider || !fill) throw new Error('Missing arm-space slider or fill');
      slider.value = '0.25';
      slider.dispatchEvent(new Event('input', { bubbles: true }));
      const armSpace = window.__B3D_STUDIO.getState().arm_space;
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
        const s = window.__B3D_STUDIO;
        const assets = s.getAssets();
        const first = assets[0];
        const second = assets.find(a => !a.builtin) || assets[1];
        if (!first || !second) throw new Error('Need at least 2 assets to test switching');
        await s.selectAsset(second.id);
        await s.selectAsset(first.id);
        await s.selectAsset(second.id);
        const stats = s.getCacheStats();
        await s.selectAsset(first.id);
        return { firstId: first.id, secondId: second.id, secondBuiltin: Boolean(second.builtin), stats };
      })()`,
      { awaitPromise: true, timeoutMs: 30000 }
    );
    if (!cacheRes.secondBuiltin) {
      assert(cacheRes.stats.hits >= 1, `Expected GLB cache hit >= 1, got: ${JSON.stringify(cacheRes)}`);
    }

    const recipeMd = await cdp.evalJs(`window.__B3D_STUDIO.getRecipe()`);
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
        const s = window.__B3D_STUDIO;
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

    // Wait for asset viewport to settle cleanly after folder restore.
    await waitForCondition(
      cdp,
      "Studio ready before screenshot",
      `(() => {
        const t = window.__B3D_STUDIO?.tell();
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

    // 6. Strict error assertions.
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
