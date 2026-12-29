// Drive an installed Chrome or Chromium over a private pipe. No npm packages.
// The browser exits when the pipe closes, even if this process is killed.
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { accessSync, constants, mkdtempSync, rmSync, statSync } from "node:fs";
import { tmpdir } from "node:os";
import { delimiter, join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";

const NAMES = ["google-chrome-stable", "google-chrome", "chromium", "chromium-browser",
  "helium-browser", "brave-browser", "vivaldi-stable"];

export function findChrome(env = process.env) {
  if (env.B3D_CHROME) return env.B3D_CHROME;
  for (const name of NAMES) for (const dir of (env.PATH ?? "").split(delimiter)) {
    const path = join(dir || ".", name);
    try {
      accessSync(path, constants.X_OK);
      if (statSync(path).isFile()) return path;
    } catch {}
  }
  throw new Error("Install Chrome or Chromium, or set B3D_CHROME to its executable");
}

// Keep captures repeatable: no first run pages, background work or throttling.
const FLAGS = ["--remote-debugging-pipe", "--no-first-run", "--no-default-browser-check", "--disable-extensions",
  "--disable-background-networking", "--disable-component-update", "--disable-default-apps", "--disable-sync",
  "--disable-field-trial-config", "--disable-background-timer-throttling", "--disable-backgrounding-occluded-windows",
  "--disable-renderer-backgrounding", "--disable-dev-shm-usage", "--force-color-profile=srgb",
  "--font-render-hinting=none", "--hide-scrollbars", "--mute-audio", "--password-store=basic"];

/// Settle with `promise`, or reject after `ms`. A stuck page can keep a call open forever.
function within(ms, promise, says) {
  let timer;
  const late = new Promise((_, no) => { timer = setTimeout(() => no(new Error(says)), Math.max(ms, 0)); });
  return Promise.race([promise, late]).finally(() => clearTimeout(timer));
}

export async function launch({ headless = true, args = [] } = {}) {
  const executable = findChrome();
  const profile = mkdtempSync(join(tmpdir(), "b3d-chrome-"));
  const child = spawn(executable, [...FLAGS, `--user-data-dir=${profile}`, ...(headless ? ["--headless=new"] : []),
    ...args, "about:blank"], { stdio: ["ignore", "ignore", "pipe", "pipe", "pipe"], detached: true });
  const [, , stderr, input, output] = child.stdio;
  const calls = new Map(), listeners = new Map();
  let last = 0, log = "", parts = [], failure;
  const fail = error => {
    failure ??= error;
    for (const { reject } of calls.values()) reject(failure);
    calls.clear();
  };
  const exited = new Promise(done => {
    child.once("error", e => { fail(new Error(`Cannot start ${executable}: ${e.message}`)); done(); });
    child.once("exit", (code, signal) => { fail(new Error(`Browser exited (${signal ?? code}). ${log.trim()}`)); done(); });
  });
  stderr.setEncoding("utf8").on("data", s => { log = (log + s).slice(-4096); });
  input.on("error", () => {}); // The exit event says why.
  output.setEncoding("utf8").on("data", chunk => {
    for (let end; (end = chunk.indexOf("\0")) >= 0; chunk = chunk.slice(end + 1)) {
      const message = JSON.parse(parts.join("") + chunk.slice(0, end));
      parts = [];
      if (message.id === undefined) { listeners.get(message.sessionId)?.(message.method, message.params); continue; }
      const call = calls.get(message.id);
      calls.delete(message.id);
      if (message.error) call?.reject(new Error(`${call.method}: ${message.error.message}`));
      else call?.resolve(message.result);
    }
    if (chunk) parts.push(chunk);
  });
  // Ten minutes leaves room for long profiles on software WebGL.
  const send = (method, params = {}, sessionId) => within(600000, new Promise((resolve, reject) => {
    if (failure) return reject(failure);
    calls.set(++last, { resolve, reject, method });
    input.write(JSON.stringify({ id: last, method, params, sessionId }) + "\0");
  }), `${method} did not finish`);
  const kill = () => { try { process.kill(-child.pid, "SIGKILL"); } catch {} };
  async function close() {
    send("Browser.close").catch(() => {});
    await Promise.race([exited, sleep(5000, undefined, { ref: false })]);
    // Helpers can outlive the main process. This group holds only our browser.
    if (child.pid) kill();
    await exited;
    rmSync(profile, { recursive: true, force: true, maxRetries: 10, retryDelay: 100 });
  }
  const timer = setTimeout(() => { fail(new Error(`Browser did not start. ${log.trim()}`)); kill(); }, 30000);
  try {
    const { product } = await send("Browser.getVersion");
    return { version: product.split("/")[1], send, close, newPage: options => newPage(send, listeners, options) };
  } catch (error) {
    await close();
    throw error;
  } finally {
    clearTimeout(timer);
  }
}

/// `onError` receives page errors, console errors and any attempt to use the network.
async function newPage(browserSend, listeners, { width, height, reducedMotion, onError }) {
  const { targetId } = await browserSend("Target.createTarget", { url: "about:blank" });
  const { sessionId } = await browserSend("Target.attachToTarget", { targetId, flatten: true });
  const send = (method, params) => browserSend(method, params, sessionId);
  let paused, loaded, crashed;
  const crash = new Promise((_, no) => { crashed = no; });
  crash.catch(() => {});
  listeners.set(sessionId, (method, p) => {
    if (method === "Fetch.requestPaused") paused(p);
    else if (method === "Page.loadEventFired") loaded?.();
    else if (method === "Runtime.exceptionThrown") onError(p.exceptionDetails.exception?.description ?? p.exceptionDetails.text);
    else if (method === "Runtime.consoleAPICalled" && ["error", "assert"].includes(p.type))
      onError(p.args.map(a => a.value ?? a.description ?? a.type).join(" "));
    else if (method === "Log.entryAdded" && p.entry.level === "error") onError(p.entry.text);
    else if (method === "Network.requestWillBeSent" && /^https?:/.test(p.request.url)) onError(p.request.url);
    else if (method === "Inspector.targetCrashed") { crashed(new Error("The page crashed")); browserSend("Browser.close").catch(() => {}); }
  });
  await Promise.all([
    ...["Page", "Runtime", "Log", "Network", "Inspector"].map(domain => send(domain + ".enable")),
    send("Network.emulateNetworkConditions", { offline: true, latency: 0, downloadThroughput: -1, uploadThroughput: -1 }),
    send("Emulation.setDeviceMetricsOverride", { width, height, deviceScaleFactor: 1, mobile: false }),
    send("Emulation.setFocusEmulationEnabled", { enabled: true }),
    send("Emulation.setEmulatedMedia", { features: [
      { name: "prefers-reduced-motion", value: reducedMotion ? "reduce" : "no-preference" },
      { name: "prefers-color-scheme", value: "light" }] }),
  ]);

  const source = (fn, arg) => `(${fn})(${arg === undefined ? "" : JSON.stringify(arg)})`;
  const unwrap = ({ result, exceptionDetails: e }) => {
    if (e) throw new Error(e.exception?.description ?? e.text);
    return result.value;
  };
  const evaluate = async (fn, arg, ms = 600000) => unwrap(await within(ms, send("Runtime.evaluate",
    { expression: source(fn, arg), awaitPromise: true, returnByValue: true }), "The page stopped responding"));
  const mouse = (type, [x, y], button = "none") => send("Input.dispatchMouseEvent",
    { type, x, y, button, buttons: type === "mousePressed" ? 1 : 0, clickCount: button === "none" ? 0 : 1 });
  const click = async point => {
    await mouse("mouseMoved", point);
    await mouse("mousePressed", point, "left");
    await mouse("mouseReleased", point, "left");
  };

  /// Visible buttons with the names Chromium exposes to assistive technology.
  async function buttons() {
    const { result } = await send("Runtime.evaluate", { expression: "document" });
    const { nodes } = await send("Accessibility.queryAXTree", { objectId: result.objectId, role: "button" });
    const found = await Promise.all(nodes.filter(n => !n.ignored).map(async n => {
      const { object } = await send("DOM.resolveNode", { backendNodeId: n.backendDOMNodeId });
      const on = async fn => unwrap(await send("Runtime.callFunctionOn",
        { objectId: object.objectId, functionDeclaration: String(fn), awaitPromise: true, returnByValue: true }));
      const { visible, text } = await on(function() {
        const r = this.getBoundingClientRect();
        return { visible: r.width > 0 && r.height > 0 && this.checkVisibility({ visibilityProperty: true }), text: this.innerText };
      });
      return { visible, text, on, name: (n.name?.value ?? "").replace(/\s+/g, " ").trim(),
        disabled: !!n.properties?.some(p => p.name === "disabled" && p.value.value) };
    }));
    return found.filter(b => b.visible);
  }

  return {
    evaluate, buttons, click,
    move: point => mouse("mouseMoved", point),
    /// Run before any script on the next page.
    init: (fn, arg) => send("Page.addScriptToEvaluateOnNewDocument", { source: source(fn, arg) }),
    /// Open `url` with `body` in place of the file behind it, and wait for its load event.
    async open(url, body, hash) {
      const request = new Promise(done => { paused = done; });
      const load = new Promise(done => { loaded = done; });
      await send("Fetch.enable", { patterns: [{ urlPattern: url.replace(/[\\*?]/g, "\\$&") }] });
      const [{ errorText }] = await Promise.all([send("Page.navigate", { url: url + hash }), request.then(async p => {
        await send("Fetch.fulfillRequest", { requestId: p.requestId, responseCode: 200,
          responseHeaders: [{ name: "Content-Type", value: "text/html" }], body: body.toString("base64") });
      })]);
      assert.ok(!errorText, errorText);
      await send("Fetch.disable");
      await within(45000, Promise.race([load, crash]), "The page did not load");
    },
    async waitFor(fn, ms) {
      for (const end = Date.now() + ms; !await evaluate(fn, undefined, end - Date.now()); await sleep(50))
        assert.ok(Date.now() < end, "The page did not become ready");
    },
    /// Click the centre once the button holds still and nothing covers it.
    async press(button) {
      for (const end = Date.now() + 3000; ; await sleep(50)) {
        const point = await button.on(async function() {
          const centre = () => { const r = this.getBoundingClientRect(); return [r.x + r.width/2, r.y + r.height/2]; };
          this.scrollIntoView({ block: "nearest", inline: "nearest" });
          const before = centre();
          await new Promise(requestAnimationFrame);
          const now = centre(), hit = document.elementFromPoint(...now);
          return before.join() === now.join() && this.contains(hit) ? now : null;
        });
        if (point) return click(point);
        assert.ok(Date.now() < end, `Covered or moving button: ${button.name}`);
      }
    },
    key(type, key) {
      const special = { Space: [" ", 32, " "], Enter: ["Enter", 13, "\r"], Tab: ["Tab", 9], Escape: ["Escape", 27],
        ArrowLeft: ["ArrowLeft", 37], ArrowUp: ["ArrowUp", 38], ArrowRight: ["ArrowRight", 39], ArrowDown: ["ArrowDown", 40] }[key];
      const upper = key.toUpperCase();
      const [name, windowsVirtualKeyCode, text] = special ?? [key, upper.charCodeAt(0), key];
      const code = special ? key : (/\d/.test(key) ? "Digit" : "Key") + upper;
      return send("Input.dispatchKeyEvent", { type: type === "up" ? "keyUp" : text ? "keyDown" : "rawKeyDown",
        key: name, code, windowsVirtualKeyCode, text: type === "up" ? undefined : text });
    },
    async screenshot(clip) {
      const { data } = await send("Page.captureScreenshot", { format: "png", clip: clip && { ...clip, scale: 1 } });
      return Buffer.from(data, "base64");
    },
  };
}
