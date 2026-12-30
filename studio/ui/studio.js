// Browser bindings for Blood Studio. The controller is games/studio/rules/desk.blood:
// this file passes it what happens on the page, and does to the page what it asks.
const canvas = document.getElementById("gl");
const enc = new TextEncoder(), dec = new TextDecoder();
const all = (sel) => document.querySelectorAll(sel);
let wasm, studio = 0n, inside = false;

const bytes = (p, n) => new Uint8Array(wasm.memory.buffer, p, n);
const str = (p, n) => dec.decode(bytes(p, n));
// Fills Blood's buffer as far as it goes and returns the full size.
const give = (data, p, n) => { bytes(p, n).set(data.subarray(0, n)); return data.length; };

// Calls an export. Text and bytes become a pointer and a length.
function send(name, ...args) {
  const held = [];
  const flat = args.flatMap((a) => {
    if (typeof a === "string") a = enc.encode(a);
    if (!(a instanceof Uint8Array)) return [a];
    const size = Math.max(1, a.length), p = wasm.blood_alloc(size, 8) >>> 0;
    bytes(p, a.length).set(a);
    held.push([p, size]);
    return [p, a.length];
  });
  inside = true;
  try { return wasm["studio_" + name](studio, ...flat); }
  catch (err) { fail(err); throw err; }
  finally { inside = false; for (const h of held) wasm.blood_free(...h); }
}

function fail(err) {
  document.getElementById("viewport-error-text").textContent = err?.message || String(err);
  document.getElementById("viewport-error").classList.remove("hidden");
}

// Requests, the bytes they keep, and the files that the user dropped.
const pending = new Map(), kept = new Map();
let dropped = [];
async function request({ id, method, url, headers, body, file, keep }) {
  pending.get(id)?.abort();
  const mine = new AbortController();
  pending.set(id, mine);
  let status = 0, head = {}, data;
  try {
    const answer = await fetch(url, { method, headers, body: file === null ? body || undefined : dropped[file], signal: mine.signal });
    data = new Uint8Array(await answer.arrayBuffer());
    head = Object.fromEntries(answer.headers);
    status = answer.status;
  } catch (err) { data = enc.encode(err.message); }
  if (pending.get(id) !== mine) return;
  pending.delete(id);
  if (keep && status === 200) kept.set(keep, data);
  send("reply", id, status, JSON.stringify(head), data);
}

// F3D is optional. Browsers remember a failed module by its address, so a retry needs another one.
// A trap can leave its memory and its canvas unusable: replace both, once.
let f3d, drawing = null, ticket = 0, failures = 0;
async function openF3D(mine, key, asset, clip, again = true) {
  ticket = mine;
  try {
    f3d ??= import(`./studio-f3d.js${failures ? `?retry=${failures}` : ""}`)
      .then((m) => m.createF3D(document.getElementById("f3d")))
      .catch((err) => { f3d = null; failures++; throw err; });
    const viewer = await f3d;
    if (ticket !== mine) return;
    try { viewer.load(asset, kept.get(key), clip); }
    catch (err) {
      if (!(err instanceof WebAssembly.RuntimeError)) throw err;
      drawing = f3d = null;
      const old = document.getElementById("f3d");
      old.replaceWith(old.cloneNode(false));
      if (!again) throw err;
      return openF3D(mine, key, asset, clip, false);
    }
    drawing = viewer;
    send("viewer", mine, "");
  } catch (err) { send("viewer", mine, err.message || String(err)); }
}

const near = new IntersectionObserver((entries) => {
  for (const { isIntersecting, target } of entries) {
    if (!isIntersecting) continue;
    near.unobserve(target);
    tell("visible", target);
  }
}, { root: document.getElementById("asset-grid"), rootMargin: "160px 0px" });

const dom = {
  dom_html(s, sn, p, n) { for (const el of all(str(s, sn))) el.innerHTML = str(p, n); },
  dom_text(s, sn, p, n) { const t = str(p, n); for (const el of all(str(s, sn))) if (el.textContent !== t) el.textContent = t; },
  dom_flag(s, sn, p, n, on) { for (const el of all(str(s, sn))) el.classList.toggle(str(p, n), !!on); },
  dom_attr(s, sn, p, n, v, vn) { for (const el of all(str(s, sn))) el.setAttribute(str(p, n), str(v, vn)); },
  dom_set(s, sn, p, n, v, vn) { const x = JSON.parse(str(v, vn)); for (const el of all(str(s, sn))) el[str(p, n)] = x; },
  dom_style(s, sn, p, n, v, vn) { for (const el of all(str(s, sn))) el.style.setProperty(str(p, n), str(v, vn)); },
  dom_act(s, sn, p, n) { document.querySelector(str(s, sn))?.[str(p, n)]({ block: "nearest" }); },
  dom_watch(s, sn) { near.disconnect(); for (const el of all(str(s, sn))) near.observe(el); },
  dom_request(p, n) { request(JSON.parse(str(p, n))); },
  dom_cancel(p, n) { const id = str(p, n); pending.get(id)?.abort(); pending.delete(id); },
  dom_kept: (k, kn, p, n) => give(kept.get(str(k, kn)) ?? new Uint8Array(), p, n),
  dom_forget(k, kn) { kept.delete(str(k, kn)); },
  dom_copy(p, n) {
    const answer = (status) => send("reply", "copy", status, "{}", "");
    Promise.resolve(str(p, n)).then((text) => navigator.clipboard.writeText(text)).then(() => answer(200), () => answer(0));
  },
  dom_save(k, kn, p, n) { try { localStorage.setItem(str(k, kn), str(p, n)); } catch { /* private mode */ } },
  dom_recall(k, kn, p, n) { try { return give(enc.encode(localStorage.getItem(str(k, kn)) ?? ""), p, n); } catch { return 0; } },
  dom_f3d_open(mine, k, kn, a, an, clip) { openF3D(mine, str(k, kn), JSON.parse(str(a, an)), clip); },
  dom_f3d_close() { drawing = null; ticket = 0; },
  dom_f3d_draw(p, n) {
    const v = [...new Float32Array(wasm.memory.buffer, p, n)], mine = ticket;
    const pose = { time: v[0], duration: v[1], camera: { eye: v.slice(2, 5), target: v.slice(5, 8), fov: v[8] }, scale: v[9], sole: v[10], backdrop: v[11] };
    try { drawing?.draw(pose, shown.w, shown.h, !!v[12]); }
    catch (err) { drawing = null; queueMicrotask(() => send("viewer", mine, err.message || String(err))); }
  },
};

// Events. An element is known by its first data attribute, or by its id.
const CTRL = 1, IN_TEXT = 2, OPEN = 4;
function report(kind, name, value, mods = 0) {
  // Moving the focus can raise an event while Blood is still at work.
  if (inside) { queueMicrotask(() => report(kind, name, value, mods)); return false; }
  return !!send("event", kind, name, value, mods);
}
function tell(kind, el) {
  const [key] = Object.keys(el.dataset);
  report(kind, key ?? el.id, key ? el.dataset[key] : el.type === "checkbox" ? String(el.checked) : el.value ?? "", el.open ? OPEN : 0);
}
function listen() {
  const controls = "button,input,select,textarea";
  for (const [kind, sel] of Object.entries({ click: "button", input: controls, change: controls, dblclick: "input,.splitter", load: "img", error: "img", toggle: "details" })) {
    document.addEventListener(kind, (e) => {
      const el = e.target.closest?.(sel);
      if (el && !el.disabled) tell(kind, el);
    }, true);
  }
  addEventListener("keydown", (e) => {
    const mods = (e.ctrlKey || e.metaKey ? CTRL : 0) | (e.target.matches?.("input,textarea,select") ? IN_TEXT : 0);
    if (report("keydown", e.key, e.target.id ?? "", mods)) e.preventDefault();
  });
  for (const bar of all(".splitter")) {
    bar.addEventListener("pointerdown", (e) => { e.preventDefault(); bar.setPointerCapture(e.pointerId); bar.classList.add("dragging"); });
    bar.addEventListener("pointermove", (e) => {
      if (bar.hasPointerCapture(e.pointerId)) report("drag", bar.id, String(bar.id === "split-left" ? e.clientX : innerWidth - e.clientX));
    });
    bar.addEventListener("lostpointercapture", () => bar.classList.remove("dragging"));
  }

  const spot = (e) => { const r = canvas.getBoundingClientRect(); return [(e.clientX - r.left) / r.width, (e.clientY - r.top) / r.height].map((x) => Math.max(0, Math.min(1, x))); };
  canvas.addEventListener("pointerdown", (e) => { canvas.setPointerCapture(e.pointerId); send("pointer_down", ...spot(e), e.button); });
  canvas.addEventListener("pointermove", (e) => send("pointer_move", ...spot(e), e.movementX || 0, e.movementY || 0));
  canvas.addEventListener("pointerup", (e) => send("pointer_up", e.button));
  canvas.addEventListener("wheel", (e) => { e.preventDefault(); send("wheel", e.deltaY); }, { passive: false });
  canvas.addEventListener("contextmenu", (e) => e.preventDefault());
  canvas.addEventListener("pointercancel", () => send("blur"));
  addEventListener("blur", () => send("blur"));

  // Files and folders dropped anywhere on the window.
  const overlay = document.getElementById("drop-overlay");
  let depth = 0;
  const drag = (kind, act) => addEventListener(kind, (e) => { if (e.dataTransfer?.types.includes("Files")) { e.preventDefault(); act(e); } });
  drag("dragenter", () => { depth++; overlay.classList.remove("hidden"); });
  drag("dragover", () => {});
  drag("dragleave", () => { depth = Math.max(0, depth - 1); if (!depth) overlay.classList.add("hidden"); });
  drag("drop", async (e) => {
    depth = 0;
    overlay.classList.add("hidden");
    const found = [], entries = [...e.dataTransfer.items].map((i) => i.webkitGetAsEntry?.()).filter(Boolean);
    let others = false;
    const walk = async (entry) => {
      if (found.length >= 64) return;
      try {
        if (entry.isFile) {
          if (/\.glb$/i.test(entry.name)) found.push(await new Promise((ok, no) => entry.file(ok, no)));
          else if (entries.includes(entry)) others = true;
          return;
        }
        const reader = entry.createReader();
        // A reader hands out a large folder in parts.
        for (let part; (part = await new Promise((ok, no) => reader.readEntries(ok, no))).length;) for (const child of part) await walk(child);
      } catch { /* A file or folder that cannot be read. */ }
    };
    for (const entry of entries) await walk(entry);
    if (!entries.length) found.push(...[...e.dataTransfer.files].filter((f) => /\.glb$/i.test(f.name)).slice(0, 64));
    const before = dropped;
    dropped = found;
    if (!send("dropped", JSON.stringify(found.map((f) => f.name)), others)) dropped = before;
  });
}

// The size of the view in device pixels, applied just before a frame.
const wanted = { w: 0, h: 0 }, shown = { w: 0, h: 0 };
function resize(entries) {
  const box = entries?.[0].devicePixelContentBoxSize?.[0], r = canvas.parentElement.getBoundingClientRect(), dpr = Math.min(devicePixelRatio || 1, 2);
  wanted.w = Math.floor(box?.inlineSize ?? r.width * dpr);
  wanted.h = Math.floor(box?.blockSize ?? r.height * dpr);
}

async function start() {
  const host = graphics(canvas, { memory: () => wasm.memory.buffer, quality: () => window.B3D_QUALITY ?? 3, fault: fail }); // Ultra, except in the software smoke test
  if (!host) throw new Error("WebGL2 is required for Blood Studio.");
  const { gl } = host;
  const module = await WebAssembly.compileStreaming(fetch("./studio.wasm"));
  const env = {};
  for (const { name } of WebAssembly.Module.imports(module)) {
    const own = host.calls[name] ?? dom[name];
    if (own) env[name] = own;
    else if (name.startsWith("gl_") && typeof gl[name.slice(3)] === "function") env[name] = (...args) => gl[name.slice(3)](...args);
    else if (name === "page_now") env[name] = () => performance.now();
    else if (name === "page_reduced_motion") env[name] = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
    else if (/^(page|audio)_/.test(name)) env[name] = () => 0; // Studio has no game HUD, saves or sound.
    else throw new Error(`Unknown Wasm import ${name}. Rebuild Studio.`);
  }
  wasm = (await WebAssembly.instantiate(module, { env })).exports;
  wasm.__wasm_call_ctors?.();
  if (gl.isContextLost()) await host.restored();

  // The token arrives after the hash. Take it off the address.
  const token = new URLSearchParams(location.hash.slice(1)).get("token") ?? "";
  history.replaceState(null, "", location.pathname + location.search);
  const open = enc.encode(token), p = wasm.blood_alloc(Math.max(1, open.length), 8) >>> 0;
  bytes(p, open.length).set(open);
  studio = wasm.studio_open(p, open.length);
  wasm.blood_free(p, Math.max(1, open.length));
  listen();

  canvas.addEventListener("webglcontextlost", (e) => { e.preventDefault(); send("blur"); });
  canvas.addEventListener("webglcontextrestored", () => { host.createResources(); send("redraw"); });
  resize();
  const observer = new ResizeObserver(resize);
  try { observer.observe(canvas.parentElement, { box: "device-pixel-content-box" }); } catch { observer.observe(canvas.parentElement); }

  requestAnimationFrame(function loop(now) {
    if (!gl.isContextLost() && wanted.w > 0 && wanted.h > 0) {
      if (wanted.w !== shown.w || wanted.h !== shown.h) {
        Object.assign(shown, wanted);
        host.resized();
        send("resize", shown.w, shown.h);
      }
      send("frame", now);
    }
    requestAnimationFrame(loop);
  });

  // For checks in a real browser.
  window.__B3D_STUDIO = {
    report() {
      const size = wasm.studio_report(studio, 0, 0), p = wasm.blood_alloc(size, 8) >>> 0;
      wasm.studio_report(studio, p, size);
      const text = str(p, size);
      wasm.blood_free(p, size);
      return JSON.parse(text);
    },
    setParam: (key, value) => send("set_param", key, value),
  };
}

start().catch(fail);
