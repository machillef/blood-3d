// WebGL2, WebAudio and DOM bindings for Blood games.
// The packer puts gl.js, which holds graphics(), before this file.
const canvas = document.getElementById("gl");
const graphicsHost = graphics(canvas, { memory: () => wasm.memory.buffer, quality: () => quality.selectedIndex, view: () => view, fault: err => showError(err) });
if (!graphicsHost) {
  document.getElementById("loading-status").textContent = "This browser cannot draw the game: WebGL2 is off or missing. Turn on hardware acceleration, or try another browser.";
  throw new Error("WebGL2 is required");
}
const views = ["lit", "depth", "normal", "ao", "shadow", "roughness", "indirect", "bloom", "albedo", "haze", "lights"];
const { gl, trial, fbos, progs, checkLink, createResources, restored } = graphicsHost;
let view = 0, hovered = null, repeatedHover = null;
const hud = document.getElementById("hud");
hud.addEventListener("pointerover", e => { hovered = e.target.closest("button[data-key]"); });
hud.addEventListener("pointerout", () => { hovered = null; });
const hoverKey = () => hovered?.isConnected ? +hovered.dataset.key : 0;
// Replays are isolated from player preferences and saves, including on file: URLs.
const options = new URLSearchParams(location.hash.slice(1));
const manual = options.has("manual");
const debug = location.hash.includes("debug");
const persist = !manual || options.has("save");
const saveKey = (p, n) => manual ? "blood-3d.test" : "blood-3d.save." + str(p, n);
if (manual) document.body.classList.add("manual");
const quality = document.querySelector("#quality");
if (manual) quality.value = "ultra";
else try { const q = localStorage.getItem("blood-3d.quality"); if ([...quality.options].some(o => o.value === q)) quality.value = q; } catch {}
quality.addEventListener("change", () => {
  if (!manual) try { localStorage.setItem("blood-3d.quality", quality.value); } catch {}
  quality.blur();
});
const dec = new TextDecoder();
const enc = new TextEncoder();
const qs = new Map();
const $ = (s) => qs.get(s) ?? qs.set(s, document.querySelector(s)).get(s);

let wasm, handle = 0n;
const barEls = [], popEls = [];
const str = (p, n) => dec.decode(new Uint8Array(wasm.memory.buffer, p, n));
const u8v = (p, n) => new Uint8Array(wasm.memory.buffer, p, n);
const f32v = (p, n) => new Float32Array(wasm.memory.buffer, p, n);

canvas.addEventListener("webglcontextlost", event => {
  event.preventDefault();
  if (handle) wasm.b3d_web_blur(handle);
  actx?.suspend();
  $("#loading").classList.remove("hidden");
  $("#loading-status").textContent = "Waiting for your browser to restore graphics…";
});
canvas.addEventListener("webglcontextrestored", () => {
  createResources();
  if (window.__B3D) {
    wasm.b3d_web_blur(handle);
    wasm.b3d_web_advance(handle, 0, 1);
    syncAudio();
    $("#loading").classList.add("hidden");
  }
});


// Made-up tones, and the sounds that the game brings. Browsers stay silent until the first press.
let actx = null, noiseBuf = null, audioMuted = false, master = null;
let bank = null, wanted = "", tune = null;
const takes = new Map(), heard = {};
const voices = new Set(), buses = new Map();
let ducking, muteGain;
function bus(id) {
  if (id === "master") return master;
  if (!buses.has(id)) {
    const gain = new GainNode(actx);
    gain.connect(id === "music" || id === "sfx" ? master : bus("sfx"));
    buses.set(id, gain);
  }
  return buses.get(id);
}
function volume(id, value) {
  if (!actx || !Number.isFinite(value)) return false;
  bus(id).gain.setTargetAtTime(Math.max(0, Math.min(1, value)), actx.currentTime, 0.01);
  return true;
}
function duckMusic() {
  const amount = Math.max(0, ...Array.from(voices, v => v.duck));
  ducking.gain.setTargetAtTime(10 ** (-amount / 20), actx.currentTime, amount ? 0.004 : 0.05);
}
function startMusic() {
  if (!actx || (tune?.id ?? "") === wanted) return;
  const now = actx.currentTime;
  if (tune) {
    tune.gain.gain.cancelScheduledValues(now);
    tune.gain.gain.setValueAtTime(tune.gain.gain.value, now);
    tune.gain.gain.linearRampToValueAtTime(0, now + 0.8);
    tune.source.stop(now + 0.8);
    tune = null;
  }
  const piece = takes.get(wanted);
  if (!piece) return;
  const source = new AudioBufferSourceNode(actx, { buffer: piece.buffers[0], loop: piece.loop !== false });
  const gain = new GainNode(actx, { gain: 0 });
  gain.gain.setValueAtTime(0, now).linearRampToValueAtTime(1, now + 0.8);
  source.connect(gain).connect(ducking);
  source.start();
  tune = { id: wanted, source, gain };
}
// Before the game starts, so that the first press is heard. This kind of context needs no press.
async function decodeBank() {
  if (!bank) return;
  const reader = new OfflineAudioContext(1, 1, 48000);
  await Promise.all(Object.entries({ ...bank.manifest.sounds, ...bank.manifest.music }).map(async ([id, entry]) => {
    const buffers = await Promise.all(entry.files.map((f) => reader.decodeAudioData(bank.files[f.file].buffer)));
    const polyphony = Number.isInteger(entry.polyphony) && entry.polyphony > 0 ? entry.polyphony : 16;
    takes.set(id, { ...entry, polyphony, buffers, last: -1, at: -Infinity });
  }));
  bank.files = null;
}
function canPlayAudio() {
  return !document.hidden && !gl.isContextLost();
}
function syncAudio() {
  if (canPlayAudio()) actx?.resume();
  else actx?.suspend();
}
function unlockAudio() {
  // A gesture can also start a new context, even during graphics recovery.
  if (!canPlayAudio()) return;
  if (!actx) {
    const Ctx = window.AudioContext || window.webkitAudioContext;
    if (!Ctx) return;
    actx = new Ctx();
    master = new GainNode(actx);
    muteGain = new GainNode(actx, { gain: audioMuted ? 0 : 1 });
    // Holds back the peaks when a lot happens at once.
    const peak = 10 ** (-1.5/20);
    master.connect(muteGain).connect(new DynamicsCompressorNode(actx, { threshold: -6, knee: 4, ratio: 12, attack: 0.002, release: 0.15 }))
      .connect(new WaveShaperNode(actx, { curve: new Float32Array([-peak, -0.5, 0, 0.5, peak]) })).connect(actx.destination);
    ducking = new GainNode(actx);
    ducking.connect(bus("music"));
    startMusic();
    noiseBuf = actx.createBuffer(1, actx.sampleRate, actx.sampleRate);
    const ch = noiseBuf.getChannelData(0);
    for (let i = 0; i < ch.length; i++) ch[i] = Math.random() * 2 - 1;
  }
  if (actx.state === "suspended") actx.resume().catch(() => {});
}

const WAVES = ["sine", "triangle", "sawtooth", "square"];
function showError(err) {
  $("#loading").classList.remove("hidden");
  $("#loading-status").textContent = `Error: ${err.message}`;
}

const calls = {
  ...graphicsHost.calls,
  page_load(np, nn, dest, capacity) {
    if (!persist) return 0;
    try {
      const value = localStorage.getItem(saveKey(np, nn)) ?? "";
      const {read, written} = enc.encodeInto(value, u8v(dest, capacity));
      return read === value.length ? written : -1;
    } catch { return -1; }
  },
  page_save(np, nn, data, len) {
    if (!persist) return true;
    try { localStorage.setItem(saveKey(np, nn), str(data, len)); return true; }
    catch { return false; }
  },
  page_hover_key: () => repeatedHover ?? hoverKey(),
  // Bloodpose stubs page imports with zero. An active trace with no room still counts drops.
  page_trace_limit: () => manual && window.__B3D?.replayTrace ? window.__B3D.replayTrace.remaining + 1 : 0,
  page_trace_id(code, dest, capacity) {
    const id = window.__B3D.replayTrace.origin?.(code);
    return id && id.length <= capacity ? enc.encodeInto(id, u8v(dest, capacity)).written : 0;
  },
  page_trace_events(p, n) {
    const trace = window.__B3D.replayTrace, batch = JSON.parse(str(p, n));
    // Older clients have no state channel.
    if (!trace.origin) batch.events = batch.events.filter(event => event.kind !== "state");
    trace.record(batch);
  },
  page_text(sp, sn, tp, tn) { const el = $(str(sp, sn)); if (el) { const value = str(tp, tn); if (el.textContent !== value) el.textContent = value; } },
  page_show(sp, sn, on) { const el = $(str(sp, sn)); if (el) el.classList.toggle("hidden", !on); },
  page_flag(sp, sn, cp, cn, on) { const el = $(str(sp, sn)); if (el) el.classList.toggle(str(cp, cn), !!on); },
  page_items(sp, sn, tp, tn) {
    const el = $(str(sp, sn)), lines = str(tp, tn);
    if (!el || el.lines === lines) return;
    el.lines = lines;
    const rows = lines.split("\n").filter(Boolean);
    rows.forEach((row, i) => {
      const [key, label, price, note, icon, ready, color = ""] = row.split("\t"), tag = +key ? "BUTTON" : "SPAN";
      let item = el.children[i];
      if (item?.tagName !== tag) {
        const fresh = document.createElement(tag);
        fresh.className = "item";
        fresh.innerHTML = '<i class="icon"></i><span></span><b></b><small></small>';
        if (item) item.replaceWith(fresh); else el.append(fresh);
        item = fresh;
      }
      const [pic, name, cost, tip] = item.children;
      pic.hidden = !+icon;
      pic.style.setProperty("--n", icon - 1);
      name.textContent = label;
      cost.textContent = price;
      tip.textContent = note;
      item.style.color = color;
      if (!+key) return;
      if (+key >= 33 && +key <= 126) {
        item.dataset.shortcut = String.fromCharCode(+key).toUpperCase();
        item.setAttribute("aria-keyshortcuts", item.dataset.shortcut);
      } else {
        delete item.dataset.shortcut;
        item.removeAttribute("aria-keyshortcuts");
      }
      item.disabled = ready !== "1";
      item.dataset.key = key;
      item.setAttribute("aria-label", [label, price, note].filter(Boolean).join(", "));
    });
    while (el.children.length > rows.length) el.lastChild.remove();
  },
  page_place(sp, sn, cp, cn, part) {
    const el = $(str(sp, sn));
    if (cn && el.className !== str(cp, cn)) el.className = str(cp, cn);
    el.style.width = part > 0 ? `${part * 100}%` : cn ? "" : "0";
  },
  page_cursor(pointer) { canvas.style.cursor = pointer ? "pointer" : "default"; },
  page_now: () => performance.now(),
  page_debug: () => debug,
  page_reduced_motion: () => matchMedia("(prefers-reduced-motion: reduce)").matches,
  page_bars(dp, dn, count) {
    const wrap = $("#world-bars");
    const arr = f32v(dp, dn);
    while (barEls.length < count) {
      const el = document.createElement("div");
      el.className = "wbar";
      el.innerHTML = "<i></i><b></b>";
      wrap.appendChild(el);
      barEls.push(el);
    }
    for (let i = 0; i < barEls.length; i++) {
      const el = barEls[i];
      if (i >= count) {
        el.style.display = "none";
        delete el.dataset.track;
        continue;
      }
      const o = i * 12;
      const track = arr[o+8] + 65536*arr[o+9];
      if (track) el.dataset.track = track;
      else delete el.dataset.track;
      el.style.setProperty("--bar-span", arr[o+10]);
      el.style.setProperty("--bar-lift", `${arr[o+11]*100}vh`);
      el.style.setProperty("--previous", arr[o+6]);
      el.classList.toggle("marked", arr[o+7] !== 0);
      el.style.display = "block";
      el.style.transform = `translate3d(${arr[o]*100}vw,${arr[o+1]*100}vh,0) translate(-50%,-50%)`;
      const fill = el.firstChild;
      fill.style.transform = `scaleX(${arr[o+2]})`;
      fill.style.background = `rgb(${Math.round(arr[o + 3] * 255)},${Math.round(arr[o + 4] * 255)},${Math.round(arr[o + 5] * 255)})`;
    }
  },
  page_pop(slot, show, u, v, alpha, tp, tn, cp, cn) {
    const wrap = $("#world-pops");
    while (popEls.length <= slot) {
      const el = document.createElement("div");
      el.className = "wpop";
      wrap.appendChild(el);
      popEls.push(el);
    }
    const el = popEls[slot];
    if (!show) { el.style.display = "none"; return; }
    el.style.display = "block";
    el.style.transform = `translate3d(${u*100}vw,${v*100}vh,0) translate(-50%,-50%)`;
    el.style.opacity = alpha.toFixed(2);
    el.style.color = str(cp, cn);
    const label = str(tp, tn);
    if (el.textContent !== label) el.textContent = label;
  },
  audio_unlock: unlockAudio,
  audio_muted(m) {
    audioMuted = !!m;
    if (muteGain) muteGain.gain.value = m ? 0 : 1;
  },
  audio_music(ip, in_) {
    wanted = str(ip, in_);
    if (wanted && !bank?.manifest.music?.[wanted]) console.error(`there is no music "${wanted}"`);
    startMusic();
  },
  audio_play(ip, in_, gain, pan, rate) {
    const id = str(ip, in_);
    if (!bank?.manifest.sounds?.[id]) { console.error(`there is no sound "${id}"`); return; }
    const sound = takes.get(id);
    // Cap rapid repeats when several ticks are submitted in one frame.
    // Right after the first press the context still wakes up, and plays what it was given then.
    if (audioMuted || !sound || !actx || actx.currentTime - sound.at < (sound.cooldown ?? 40) / 1000) return;
    const same = [...voices].filter(v => v.id === id);
    const full = same.length >= sound.polyphony;
    const priority = sound.priority ?? 50;
    if (full || voices.size >= 32) {
      const pool = full ? same : [...voices];
      const victim = pool.reduce((a,b) => a.priority <= b.priority ? a : b);
      if (victim.priority > priority) return;
      victim.gain.gain.setTargetAtTime(0, actx.currentTime, 0.001);
      victim.source.stop(actx.currentTime + 0.005);
      voices.delete(victim);
      if (victim.duck) duckMusic();
    }
    sound.at = actx.currentTime;
    let take = Math.floor(Math.random() * sound.buffers.length);
    if (take === sound.last) take = (take + 1) % sound.buffers.length;
    sound.last = take;
    heard[id] = (heard[id] ?? 0) + 1;
    const source = new AudioBufferSourceNode(actx, { buffer: sound.buffers[take], playbackRate: rate });
    const voice = { id, source, priority, gain: new GainNode(actx, { gain }), duck: sound.duck ?? 0 };
    voices.add(voice);
    if (voice.duck) duckMusic();
    source.onended = () => { if (voices.delete(voice) && voice.duck) duckMusic(); };
    source.connect(voice.gain).connect(new StereoPannerNode(actx, { pan: Math.max(-1, Math.min(1, pan)) })).connect(bus(sound.bus || "sfx"));
    source.start();
  },
  audio_tone(wave, f0, f1, dur, gain, pan) {
    if (audioMuted || !actx || actx.state !== "running") return;
    const t = actx.currentTime;
    const osc = actx.createOscillator(), g = actx.createGain(), p = actx.createStereoPanner();
    osc.type = WAVES[wave] ?? "sine";
    osc.frequency.setValueAtTime(Math.max(20, f0), t);
    osc.frequency.exponentialRampToValueAtTime(Math.max(20, f1), t + Math.max(0.01, dur));
    g.gain.setValueAtTime(Math.max(0.0001, gain * 0.35), t);
    g.gain.exponentialRampToValueAtTime(0.0001, t + Math.max(0.01, dur));
    p.pan.value = Math.max(-1, Math.min(1, pan));
    osc.connect(g).connect(p).connect(bus("sfx"));
    osc.start(t); osc.stop(t + dur + 0.02);
  },
  audio_noise(cutoff, dur, gain, pan) {
    if (audioMuted || !actx || !noiseBuf || actx.state !== "running") return;
    const t = actx.currentTime;
    const src = actx.createBufferSource(), flt = actx.createBiquadFilter(), g = actx.createGain(), p = actx.createStereoPanner();
    src.buffer = noiseBuf;
    flt.type = "bandpass"; flt.frequency.value = Math.max(80, cutoff); flt.Q.value = 1.2;
    g.gain.setValueAtTime(Math.max(0.0001, gain * 0.35), t);
    g.gain.exponentialRampToValueAtTime(0.0001, t + Math.max(0.01, dur));
    p.pan.value = Math.max(-1, Math.min(1, pan));
    src.connect(flt).connect(g).connect(p).connect(bus("sfx"));
    src.start(t); src.stop(t + dur + 0.02);
  },
};

function keyToB3d(code) {
  if (code === "ArrowLeft") return 1;
  if (code === "ArrowRight") return 2;
  if (code === "ArrowUp") return 3;
  if (code === "ArrowDown") return 4;
  if (code === "ShiftLeft" || code === "ShiftRight") return 5;
  if (code === "Escape") return 27;
  if (code === "Space") return 32;
  if (code === "Enter") return 13;
  if (code.startsWith("Key") && code.length === 4) return code.charCodeAt(3) | 32;
  if (code.startsWith("Digit") && code.length === 6) return code.charCodeAt(5);
  return 0;
}

function allocBytes(u8) {
  const ptr = wasm.blood_alloc(Math.max(1, u8.length), 8) >>> 0;
  new Uint8Array(wasm.memory.buffer, ptr, u8.length).set(u8);
  return ptr;
}

function b64ToBytes(b64) {
  if (Uint8Array.fromBase64) return Uint8Array.fromBase64(b64);
  const bin = atob(b64);
  const out = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
  return out;
}

// Compile the renderer while the rest of the package is inflating.
async function loadWasm(bytes) {
  if (manual) performance.mark("b3d.wasmBytes");
  const mod = await WebAssembly.compile(bytes);
  // A changed vertex layout has a distinct import. Catch a stale Wasm
  // module before any of its bytes reach the GPU.
  const env = {};
  for (const {name} of WebAssembly.Module.imports(mod)) {
    const op = name.slice(3);
    if (Object.hasOwn(calls, name)) env[name] = calls[name];
    else if (name.startsWith("gl_") && typeof gl[op] === "function") env[name] = (...args) => gl[op](...args);
    else throw new Error(`Unknown game import ${name}. Rebuild the game and host together.`);
  }
  const inst = await WebAssembly.instantiate(mod, {env});
  wasm = inst.exports;
  wasm.__wasm_call_ctors?.();
  if (gl.isContextLost()) await restored();
  handle = wasm.b3d_web_create();
  gl.flush();
  if (manual) performance.mark("b3d.wasmCreated");
}

async function loadBundle() {
  const data = document.getElementById("b3d-bundle");
  if (data) {
    const b = JSON.parse(data.textContent);
    data.remove();
    if (b.deflate && !globalThis.DecompressionStream) {
      throw new Error("This game needs a browser with DecompressionStream support.");
    }
    async function unpack(data) {
      const bytes = b64ToBytes(data);
      if (!b.deflate) return bytes;
      const stream = new Blob([bytes]).stream().pipeThrough(new DecompressionStream("deflate"));
      return new Uint8Array(await new Response(stream).arrayBuffer());
    }
    const entries = files => Promise.all(Object.entries(files).map(async ([name, data]) => [name, await unpack(data)]));
    const [, files, audio] = await Promise.all([
      unpack(b.wasm).then(loadWasm), entries(b.files), entries(b.sounds?.files ?? {}),
    ]);
    const sounds = b.sounds && { manifest: b.sounds.manifest, files: Object.fromEntries(audio) };
    return { scene: b.scene, files, sounds, icons: b.icons && `data:image/png;base64,${b.icons}` };
  }
  const manifest = await (await fetch("./manifest.json")).json();
  const [, ...assetBufs] = await Promise.all([
    fetch(manifest.wasm).then((r) => r.arrayBuffer()).then(loadWasm),
    ...manifest.files.map((f) => fetch(encodeURI(f.url).replace(/[?#]/g, encodeURIComponent)).then((r) => r.arrayBuffer())),
  ]);
  let sounds = null;
  if (manifest.sounds) {
    const list = await (await fetch("./sounds/manifest.json")).json();
    const names = Object.values({ ...list.sounds, ...list.music }).flatMap((s) => s.files.map((f) => f.file));
    sounds = { manifest: list, files: Object.fromEntries(await Promise.all(names.map(async (f) => [f, new Uint8Array(await (await fetch(`./sounds/${encodeURIComponent(f)}`)).arrayBuffer())]))) };
  }
  return {
    sounds,
    scene: manifest.scene,
    icons: manifest.icons,
    files: manifest.files.map((f, i) => [f.mount, new Uint8Array(assetBufs[i])]),
  };
}

async function boot() {
  if (manual) performance.mark("b3d.host");
  const bundle = await loadBundle();
  if (manual) performance.mark("b3d.unpacked");
  bank = bundle.sounds;
  const decoding = decodeBank().catch((err) => console.error("sounds:", err));
  if (bundle.icons) document.documentElement.style.setProperty("--icons", `url("${bundle.icons}")`);
  $("#loading-fill").style.width = "35%";
  for (let i = 0; i < bundle.files.length; i++) {
    const [mountPath, bytes] = bundle.files[i];
    const pBytes = enc.encode(mountPath);
    const pPtr = allocBytes(pBytes);
    const bPtr = allocBytes(bytes);
    wasm.b3d_web_mount(handle, pPtr, pBytes.length, bPtr, bytes.length);
    wasm.blood_free(pPtr, Math.max(1, pBytes.length));
    wasm.blood_free(bPtr, Math.max(1, bytes.length));
    $("#loading-fill").style.width = `${35 + Math.round(((i + 1) / Math.max(1, bundle.files.length)) * 55)}%`;
  }

  const resize = () => {
    graphicsHost.resized();
    const dpr = Math.min(devicePixelRatio || 1, 1.5);
    wasm.b3d_web_resize(handle, Math.max(1, Math.floor(innerWidth * dpr)), Math.max(1, Math.floor(innerHeight * dpr)));
  };
  resize();
  addEventListener("resize", resize);

  await decoding;
  if (manual) performance.mark("b3d.mountedAndDecodedAudio");
  if (gl.isContextLost()) await restored();
  const sp = enc.encode(bundle.scene);
  const spPtr = allocBytes(sp);
  const ok = wasm.b3d_web_start(handle, spPtr, sp.length);
  wasm.blood_free(spPtr, Math.max(1, sp.length));
  if (!ok) return;
  if (manual) performance.mark("b3d.firstDraw");
  if (manual) for (const p of progs) checkLink(p);
  $("#loading-fill").style.width = "100%";

  // Every input passes here, so that a shared game can be recorded and repeated exactly.
  let tape = null, locked = false;
  // While an agent plays, only its own input gets in. Browser.key and Browser.mouse mark it in a way no hand does.
  for (const type of ["keydown", "keyup", "pointerdown", "pointermove", "pointerup", "pointerover", "pointerout", "pointercancel", "wheel", "blur"]) {
    addEventListener(type, (e) => {
      const marked = e.type.startsWith("key") ? e.location === 1 && !/^(Shift|Control|Alt|Meta)/.test(e.code)
        : e.ctrlKey && e.altKey && e.shiftKey && e.metaKey;
      if (locked && !marked) { e.stopImmediatePropagation(); e.preventDefault(); }
    }, { capture: true, passive: false });
  }
  const send = (name, ...args) => {
    tape?.log.push([tape.ticks, name, ...args]);
    wasm["b3d_web_" + name](handle, ...args);
  };
  addEventListener("keydown", (e) => {
    // Enter and Space press the button that has the focus.
    if (e.target === quality) return;
    if ((e.code === "Enter" || e.code === "Space") && e.target.closest?.("button")) return;
    const k = keyToB3d(e.code);
    if (!k) return;
    if (manual) window.__B3D.replayTrace?.route(e, "window", k);
    if (k <= 4 || k === 32) e.preventDefault();
    send("key_down", k, e.repeat);
  });
  addEventListener("keyup", (e) => {
    const k = keyToB3d(e.code);
    if (!k) return;
    if (manual) window.__B3D.replayTrace?.route(e, "window", k);
    send("key_up", k);
  });
  canvas.addEventListener("pointerdown", (e) => {
    canvas.setPointerCapture(e.pointerId);
    if (manual) window.__B3D.replayTrace?.route(e, "canvas");
    // The game fills the viewport even when only part of the canvas is visible.
    send("pointer_down", e.clientX / innerWidth, e.clientY / innerHeight, e.button);
  });
  addEventListener("pointermove", (e) => {
    send("pointer_move", e.clientX / innerWidth, e.clientY / innerHeight, e.movementX || 0, e.movementY || 0);
  });
  addEventListener("pointerup", (e) => {
    if (manual) window.__B3D.replayTrace?.route(e, "window");
    send("pointer_up", e.button);
  });
  // Taken when the button goes down, since the list may be built anew before it comes up again.
  const press = (e) => {
    const key = +e.target.closest("button[data-key]:enabled")?.dataset.key;
    if (key) {
      if (manual) window.__B3D.replayTrace?.route(e, "hud", key);
      e.preventDefault(); send("key_down", key, false); send("key_up", key);
    }
  };
  hud.addEventListener("pointerdown", (e) => { if (e.button === 0) press(e); });
  // A click without a pointer comes from the keyboard.
  hud.addEventListener("click", (e) => { if (e.detail === 0) press(e); });
  addEventListener("pointercancel", () => send("blur"));
  canvas.addEventListener("wheel", (e) => { e.preventDefault(); send("wheel", e.deltaY); }, { passive: false });
  addEventListener("contextmenu", (e) => e.preventDefault());
  addEventListener("blur", () => send("blur"));
  document.addEventListener("visibilitychange", syncAudio);
  $("#btn-audio")?.addEventListener("click", () => wasm.b3d_web_mute(handle));

  const tellBuf = wasm.blood_alloc(8192, 8) >>> 0;
  if (debug) document.body.classList.add("debug");
  window.__B3D = {
    tell: () => {
      const n = wasm.b3d_web_tell(handle, tellBuf, 8192);
      return JSON.parse(str(tellBuf, n));
    },
    // Let the manual profiler drive the same fixed-step accumulator as live play.
    frame: manual ? now => wasm.b3d_web_frame(handle, now) : undefined,
    inspect: manual ? (nodes, { quiet = false, omit = [] } = {}) => {
      if (typeof omit === "string") omit = omit ? [omit] : [];
      const valid = ids => Array.isArray(ids) && ids.every(n => typeof n === "string" && n);
      if (view !== 0 || !valid(nodes) || !valid(omit) || omit.length > 64 ||
          typeof quiet !== "boolean") throw new RangeError("Inspect a node list in lit view; omit at most 64 nodes");
      trial.inspection = enc.encode(JSON.stringify({ nodes, quiet, omit }));
      trial.patchError = "";
      try {
        wasm.b3d_web_advance(handle, 0, true);
        if (trial.patchError) throw new RangeError(trial.patchError);
        if (gl.isContextLost() || (nodes.length && !trial.measurement)) throw new Error("Missing visual measurement");
        return trial.measurement;
      } finally { trial.inspection = trial.measurement = null; }
    } : undefined,
    relight: manual ? patch => {
      trial.lightingPatch = enc.encode(JSON.stringify(patch) ?? "null");
      trial.patchError = "";
      try {
        wasm.b3d_web_advance(handle, 0, true);
        if (trial.patchError) throw new RangeError(trial.patchError);
        if (gl.isContextLost()) throw new Error("Lost WebGL context during render trial");
      } finally { trial.lightingPatch = null; }
    } : undefined,
    advance: (ticks, draw = true) => {
      if (tape) {
        const key = hoverKey();
        if (key !== tape.hover) tape.log.push([tape.ticks, "hover", tape.hover = key]);
        tape.ticks += ticks;
      }
      wasm.b3d_web_advance(handle, ticks, !!draw);
    },
    // The player and an agent take turns with one game.
    share: manual ? {
      start: () => {
        const mine = tape = { ticks: 0, hover: 0, log: [] };
        let last = performance.now(), owed = 0;
        locked = false;
        requestAnimationFrame(function loop(now) {
          if (tape !== mine) return;
          // A slow machine plays slower, as in frame().
          owed = Math.min(owed + Math.max(0, now - last) * 0.06, 4);
          last = now;
          const ticks = Math.floor(owed);
          owed -= ticks;
          if (ticks && !gl.isContextLost()) window.__B3D.advance(ticks);
          requestAnimationFrame(loop);
        });
      },
      stop: () => {
        if (!tape) return null;
        // Nobody holds a key, a button or the focus while the other one plays.
        send("blur");
        hovered = null;
        document.activeElement?.blur();
        const done = tape;
        tape = null;
        locked = true;
        return done;
      },
      repeat: ({ ticks, tape: log }) => {
        let at = 0;
        const until = (tick) => { if (tick > at) wasm.b3d_web_advance(handle, tick - at, false); at = tick; };
        repeatedHover = 0;
        for (const [tick, name, ...args] of log) {
          until(tick);
          if (name === "hover") repeatedHover = args[0];
          else wasm["b3d_web_" + name](handle, ...args);
        }
        until(ticks);
        repeatedHover = null;
        wasm.b3d_web_advance(handle, 0, true); // Shows the buttons of this moment.
      },
    } : undefined,
    key: (code, down) => {
      const k = typeof code === "number" ? code : keyToB3d(code);
      if (down) wasm.b3d_web_key_down(handle, k, false);
      else wasm.b3d_web_key_up(handle, k);
    },
    click: (u, v, btn = 0) => {
      wasm.b3d_web_pointer_down(handle, u, v, btn);
      wasm.b3d_web_advance(handle, 1, false);
      wasm.b3d_web_pointer_up(handle, btn);
    },
    move: (u, v, dx = 0, dy = 0) => wasm.b3d_web_pointer_move(handle, u, v, dx, dy),
    wheel: (dy) => wasm.b3d_web_wheel(handle, dy),
    quality: (name) => {
      if (name !== undefined) {
        if (![...quality.options].some(o => o.value === name)) throw new RangeError("Unknown quality");
        quality.value = name;
      }
      return quality.value;
    },
    view: (name) => {
      if (name !== undefined) {
        if (!views.includes(name)) throw new RangeError("Unknown view");
        view = views.indexOf(name);
      }
      return views[view];
    },
    targets: () => Object.fromEntries(Object.entries(fbos).map(([id, t]) => [id, [t.w, t.h]])),
    sound: () => ({ loaded: takes.size, music: tune?.id ?? "", heard }),
    volume,
  };

  if (!manual) {
    requestAnimationFrame(function loop(now) {
      if (!gl.isContextLost()) wasm.b3d_web_frame(handle, now);
      requestAnimationFrame(loop);
    });
  }
}

boot().catch((err) => {
  console.error(err);
  showError(err);
});
