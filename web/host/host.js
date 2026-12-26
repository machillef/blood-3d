// Ultra-thin WebGL2 / WebAudio / DOM bridge for pure-Blood b3d_web games.
// Zero Three.js, zero JS game logic, zero JS shaders, zero JS GLB parsing:
// 100% of scene loading, GLB parsing, animation, collision, PBR shaders, shadows, bloom & game rules live in Blood Wasm.
const canvas = document.getElementById("gl");
const gl = canvas.getContext("webgl2", { antialias: false, alpha: false, preserveDrawingBuffer: false });
if (!gl) {
  document.getElementById("loading-status").textContent = "This browser cannot draw the game: WebGL2 is off or missing. Turn on hardware acceleration, or try another browser.";
  throw new Error("WebGL2 is required");
}
const hasFloatColor = !!gl.getExtension("EXT_color_buffer_float");
const anisoExt = gl.getExtension("EXT_texture_filter_anisotropic");
const maxAniso = anisoExt ? Math.min(gl.getParameter(anisoExt.MAX_TEXTURE_MAX_ANISOTROPY_EXT), 8) : 1;

const dec = new TextDecoder();
const enc = new TextEncoder();
const qs = new Map();
const $ = (s) => qs.get(s) ?? qs.set(s, document.querySelector(s)).get(s);

let wasm, handle = 0n, activeProg = 0;
const progs = [], locs = [], fbos = {}, texs = new Map(), vaosByBase = new Map();
let vbo = null, ibo = null, emptyVao = gl.createVertexArray(), jointsTex = null;
const barEls = [], popEls = [];

const str = (p, n) => dec.decode(new Uint8Array(wasm.memory.buffer, p, n));
const u8v = (p, n) => new Uint8Array(wasm.memory.buffer, p, n);
const u32v = (p, n) => new Uint32Array(wasm.memory.buffer, p, n);
const f32v = (p, n) => new Float32Array(wasm.memory.buffer, p, n);
// Uniform names are constants of the program, so where one lies says which it is.
const uloc = (p, n) => {
  const known = locs[activeProg];
  let loc = known.get(p);
  if (loc === undefined) known.set(p, loc = gl.getUniformLocation(progs[activeProg], str(p, n)));
  return loc;
};

function makeWhiteTex() {
  const t = gl.createTexture();
  gl.bindTexture(gl.TEXTURE_2D, t);
  gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, 1, 1, 0, gl.RGBA, gl.UNSIGNED_BYTE, new Uint8Array([255, 255, 255, 255]));
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
  return t;
}
texs.set(0, makeWhiteTex());

function ensureJointsTex() {
  if (jointsTex) return jointsTex;
  jointsTex = gl.createTexture();
  gl.bindTexture(gl.TEXTURE_2D, jointsTex);
  gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA32F, 3, 1, 0, gl.RGBA, gl.FLOAT, new Float32Array([1,0,0,0, 0,1,0,0, 0,0,1,0]));
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.NEAREST);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.NEAREST);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
  return jointsTex;
}
ensureJointsTex();

function getVao(baseVertex) {
  let vao = vaosByBase.get(baseVertex);
  if (vao) return vao;
  vao = gl.createVertexArray();
  gl.bindVertexArray(vao);
  gl.bindBuffer(gl.ARRAY_BUFFER, vbo);
  gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, ibo);
  const off = baseVertex * 48;
  gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 3, gl.FLOAT, false, 48, off + 0);
  gl.enableVertexAttribArray(1); gl.vertexAttribPointer(1, 3, gl.FLOAT, false, 48, off + 12);
  gl.enableVertexAttribArray(2); gl.vertexAttribPointer(2, 2, gl.FLOAT, false, 48, off + 24);
  gl.enableVertexAttribArray(3); gl.vertexAttribPointer(3, 4, gl.UNSIGNED_BYTE, true, 48, off + 32);
  gl.enableVertexAttribArray(4); gl.vertexAttribIPointer(4, 4, gl.UNSIGNED_BYTE, 48, off + 36);
  gl.enableVertexAttribArray(5); gl.vertexAttribPointer(5, 4, gl.UNSIGNED_BYTE, true, 48, off + 40);
  gl.enableVertexAttribArray(6); gl.vertexAttribPointer(6, 4, gl.BYTE, true, 48, off + 44);
  vaosByBase.set(baseVertex, vao);
  return vao;
}

function makeFbo(kind, w, h) {
  const prev = fbos[kind];
  if (prev && prev.w === w && prev.h === h) return prev;
  if (prev) {
    gl.deleteFramebuffer(prev.fb);
    gl.deleteTexture(prev.tex);
    if (prev.rb) gl.deleteRenderbuffer(prev.rb);
  }
  const fb = gl.createFramebuffer();
  const tex = gl.createTexture();
  gl.bindFramebuffer(gl.FRAMEBUFFER, fb);
  gl.bindTexture(gl.TEXTURE_2D, tex);
  let rb = null;
  if (kind === 1) {
    gl.texStorage2D(gl.TEXTURE_2D, 1, gl.DEPTH_COMPONENT24, w, h);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_COMPARE_MODE, gl.COMPARE_REF_TO_TEXTURE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_COMPARE_FUNC, gl.LEQUAL);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.DEPTH_ATTACHMENT, gl.TEXTURE_2D, tex, 0);
    gl.drawBuffers([gl.NONE]);
  } else {
    // Bright colours without alpha, in half the memory of RGBA16F.
    gl.texStorage2D(gl.TEXTURE_2D, 1, hasFloatColor ? gl.R11F_G11F_B10F : gl.RGBA8, w, h);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, tex, 0);
    if (kind === 2) {
      rb = gl.createRenderbuffer();
      gl.bindRenderbuffer(gl.RENDERBUFFER, rb);
      gl.renderbufferStorage(gl.RENDERBUFFER, gl.DEPTH_COMPONENT24, w, h);
      gl.framebufferRenderbuffer(gl.FRAMEBUFFER, gl.DEPTH_ATTACHMENT, gl.RENDERBUFFER, rb);
    }
  }
  gl.bindFramebuffer(gl.FRAMEBUFFER, null);
  return (fbos[kind] = { fb, tex, rb, w, h });
}

let motesVao = null, motesBuf = null;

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
function unlockAudio() {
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
const calls = {
  gl_program(vp, vn, fp, fn) {
    const p = gl.createProgram();
    for (const [kind, ptr, len] of [[gl.VERTEX_SHADER, vp, vn], [gl.FRAGMENT_SHADER, fp, fn]]) {
      const sh = gl.createShader(kind);
      gl.shaderSource(sh, str(ptr, len));
      gl.compileShader(sh);
      if (!gl.getShaderParameter(sh, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(sh));
      gl.attachShader(p, sh);
    }
    gl.linkProgram(p);
    if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(p));
    locs.push(new Map());
    return progs.push(p) - 1;
  },
  gl_program_use(id) { gl.useProgram(progs[activeProg = id]); },
  gl_mat4(np, nn, mp, mn) { gl.uniformMatrix4fv(uloc(np, nn), false, f32v(mp, mn)); },
  gl_vec4(np, nn, x, y, z, w) { gl.uniform4f(uloc(np, nn), x, y, z, w); },
  gl_vec4v(np, nn, dp, dn) { gl.uniform4fv(uloc(np, nn), f32v(dp, dn)); },
  gl_int(np, nn, v) { gl.uniform1i(uloc(np, nn), v); },
  gl_upload_geometry(vp, vn, ip, in_) {
    for (const vao of vaosByBase.values()) gl.deleteVertexArray(vao);
    vaosByBase.clear();
    if (!vbo) vbo = gl.createBuffer();
    if (!ibo) ibo = gl.createBuffer();
    gl.bindVertexArray(null);
    gl.bindBuffer(gl.ARRAY_BUFFER, vbo);
    gl.bufferData(gl.ARRAY_BUFFER, u32v(vp, vn), gl.STATIC_DRAW);
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, ibo);
    gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, u32v(ip, in_), gl.STATIC_DRAW);
  },
  gl_draw_elements(count, firstIndex, baseVertex) {
    gl.bindVertexArray(getVao(baseVertex));
    gl.drawElements(gl.TRIANGLES, count, gl.UNSIGNED_INT, firstIndex * 4);
  },
  gl_motes(dp, dn, count) {
    if (!motesVao) {
      gl.bindVertexArray(motesVao = gl.createVertexArray());
      gl.bindBuffer(gl.ARRAY_BUFFER, motesBuf = gl.createBuffer());
      for (let k = 0; k < 3; k++) {
        gl.enableVertexAttribArray(k);
        gl.vertexAttribPointer(k, 4, gl.FLOAT, false, 48, k * 16);
        gl.vertexAttribDivisor(k, 1);
      }
    }
    gl.bindVertexArray(motesVao);
    gl.bindBuffer(gl.ARRAY_BUFFER, motesBuf);
    gl.bufferData(gl.ARRAY_BUFFER, f32v(dp, dn), gl.STREAM_DRAW);
    gl.drawArraysInstanced(gl.TRIANGLES, 0, 6, count);
  },
  gl_drawArrays(mode, first, count) {
    gl.bindVertexArray(emptyVao);
    gl.drawArrays(mode, first, count);
  },
  gl_upload_texture(slot, data, w, h, levels, pp, pn) {
    if (texs.has(slot) && slot !== 0) gl.deleteTexture(texs.get(slot));
    const t = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, t);
    gl.pixelStorei(gl.UNPACK_ALIGNMENT, 1);
    const bytes = u8v(pp, pn);
    const ifmt = data ? gl.RGBA8 : gl.SRGB8_ALPHA8;
    let off = 0, lw = w, lh = h;
    for (let lv = 0; lv < levels; lv++) {
      const sz = lw * lh * 4;
      gl.texImage2D(gl.TEXTURE_2D, lv, ifmt, lw, lh, 0, gl.RGBA, gl.UNSIGNED_BYTE, bytes.subarray(off, off + sz));
      off += sz;
      lw = Math.max(1, lw >> 1);
      lh = Math.max(1, lh >> 1);
    }
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, levels > 1 ? gl.LINEAR_MIPMAP_LINEAR : gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.REPEAT);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.REPEAT);
    if (anisoExt && levels > 1) gl.texParameterf(gl.TEXTURE_2D, anisoExt.TEXTURE_MAX_ANISOTROPY_EXT, maxAniso);
    texs.set(slot, t);
  },
  gl_bind_texture(unit, slot) {
    gl.activeTexture(gl.TEXTURE0 + unit);
    gl.bindTexture(gl.TEXTURE_2D, texs.get(slot) ?? texs.get(0));
  },
  gl_reset_resources() {
    for (const [slot, t] of texs.entries()) { if (slot !== 0) gl.deleteTexture(t); }
    texs.clear();
    texs.set(0, makeWhiteTex());
  },
  gl_upload_joints(jp, jn) {
    const count = Math.max(1, (jn / 12) | 0);
    gl.bindTexture(gl.TEXTURE_2D, ensureJointsTex());
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA32F, 3, count, 0, gl.RGBA, gl.FLOAT, f32v(jp, count * 12));
  },
  gl_target(kind, w, h) {
    if (kind === 0) { gl.bindFramebuffer(gl.FRAMEBUFFER, null); return; }
    gl.bindFramebuffer(gl.FRAMEBUFFER, makeFbo(kind, w, h).fb);
  },
  gl_bind_fbo_tex(unit, kind) {
    gl.activeTexture(gl.TEXTURE0 + unit);
    if (kind === 5) { gl.bindTexture(gl.TEXTURE_2D, ensureJointsTex()); return; }
    gl.bindTexture(gl.TEXTURE_2D, fbos[kind]?.tex ?? texs.get(0));
  },
  page_text(sp, sn, tp, tn) { const el = $(str(sp, sn)); if (el) el.textContent = str(tp, tn); },
  page_show(sp, sn, on) { const el = $(str(sp, sn)); if (el) el.classList.toggle("hidden", !on); },
  page_flag(sp, sn, cp, cn, on) { const el = $(str(sp, sn)); if (el) el.classList.toggle(str(cp, cn), !!on); },
  page_items(sp, sn, tp, tn) {
    const el = $(str(sp, sn)), lines = str(tp, tn);
    if (!el || el.lines === lines) return;
    el.lines = lines;
    const rows = lines.split("\n").filter(Boolean);
    rows.forEach((row, i) => {
      const [key, label, price, note, icon, last] = row.split("\t"), tag = +key ? "BUTTON" : "SPAN";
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
      if (!+key) { item.style.color = last; return; }
      item.disabled = last !== "1";
      item.dataset.key = key;
      item.setAttribute("aria-label", [label, price, note].filter(Boolean).join(", "));
    });
    while (el.children.length > rows.length) el.lastChild.remove();
  },
  page_place(sp, sn, cp, cn, part) {
    const el = $(str(sp, sn));
    if (cn) el.className = str(cp, cn);
    el.style.width = part > 0 ? `${part * 100}%` : cn ? "" : "0";
  },
  page_cursor(pointer) { canvas.style.cursor = pointer ? "pointer" : "default"; },
  page_now: () => performance.now(),
  page_bars(dp, dn, count) {
    const wrap = $("#world-bars");
    const arr = f32v(dp, dn);
    while (barEls.length < count) {
      const el = document.createElement("div");
      el.className = "wbar";
      el.innerHTML = "<i></i>";
      wrap.appendChild(el);
      barEls.push(el);
    }
    for (let i = 0; i < barEls.length; i++) {
      const el = barEls[i];
      if (i >= count) { el.style.display = "none"; continue; }
      const o = i * 6;
      el.style.display = "block";
      el.style.left = `${(arr[o] * 100).toFixed(2)}%`;
      el.style.top = `${(arr[o + 1] * 100).toFixed(2)}%`;
      const fill = el.firstChild;
      fill.style.width = `${(arr[o + 2] * 100).toFixed(1)}%`;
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
    el.style.left = `${(u * 100).toFixed(2)}%`;
    el.style.top = `${(v * 100).toFixed(2)}%`;
    el.style.opacity = alpha.toFixed(2);
    el.style.color = str(cp, cn);
    el.textContent = str(tp, tn);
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
  audio_play(ip, in_, gain, pan) {
    const id = str(ip, in_);
    if (!bank?.manifest.sounds?.[id]) { console.error(`there is no sound "${id}"`); return; }
    const sound = takes.get(id);
    // Many at the same moment are one louder sound, not a crowd.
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
    const source = new AudioBufferSourceNode(actx, { buffer: sound.buffers[take] });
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

const env = new Proxy(calls, {
  get: (t, k) => t[k] ?? (k.startsWith?.("gl_") ? (...a) => gl[k.slice(3)](...a) : undefined),
  has: () => true,
});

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
  const bin = atob(b64);
  const out = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
  return out;
}

async function loadBundle() {
  if (window.__B3D_BUNDLE) {
    const b = window.__B3D_BUNDLE;
    const files = Object.entries(b.files).map(([path, data]) => [path, b64ToBytes(data)]);
    return { wasmBytes: b64ToBytes(b.wasm), scene: b.scene, files, sounds: b.sounds && { manifest: b.sounds.manifest, files: Object.fromEntries(Object.entries(b.sounds.files).map(([f, d]) => [f, b64ToBytes(d)])) }, icons: b.icons && `data:image/png;base64,${b.icons}` };
  }
  const manifest = await (await fetch("./manifest.json")).json();
  const [wasmBuf, ...assetBufs] = await Promise.all([
    fetch(manifest.wasm).then((r) => r.arrayBuffer()),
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
    wasmBytes: new Uint8Array(wasmBuf),
    scene: manifest.scene,
    icons: manifest.icons,
    files: manifest.files.map((f, i) => [f.mount, new Uint8Array(assetBufs[i])]),
  };
}

async function boot() {
  const bundle = await loadBundle();
  bank = bundle.sounds;
  await decodeBank().catch((err) => console.error("sounds:", err));
  if (bundle.icons) document.documentElement.style.setProperty("--icons", `url("${bundle.icons}")`);
  $("#loading-fill").style.width = "35%";
  const mod = await WebAssembly.compile(bundle.wasmBytes);
  const inst = await WebAssembly.instantiate(mod, {
    env: Object.fromEntries(WebAssembly.Module.imports(mod).map(({ name }) => [name, env[name]])),
  });
  wasm = inst.exports;
  wasm.__wasm_call_ctors?.();
  handle = wasm.b3d_web_create();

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
    const dpr = Math.min(devicePixelRatio || 1, 1.5);
    canvas.width = Math.max(1, Math.floor(innerWidth * dpr));
    canvas.height = Math.max(1, Math.floor(innerHeight * dpr));
    wasm.b3d_web_resize(handle, canvas.width, canvas.height);
  };
  resize();
  addEventListener("resize", resize);

  const sp = enc.encode(bundle.scene);
  const spPtr = allocBytes(sp);
  const ok = wasm.b3d_web_start(handle, spPtr, sp.length);
  wasm.blood_free(spPtr, Math.max(1, sp.length));
  if (!ok) return;
  $("#loading-fill").style.width = "100%";

  addEventListener("keydown", (e) => {
    // Enter and Space press the button that has the focus.
    if ((e.code === "Enter" || e.code === "Space") && e.target.closest?.("button")) return;
    const k = keyToB3d(e.code);
    if (!k) return;
    if (k <= 4 || k === 32) e.preventDefault();
    wasm.b3d_web_key_down(handle, k, e.repeat);
  });
  addEventListener("keyup", (e) => { const k = keyToB3d(e.code); if (k) wasm.b3d_web_key_up(handle, k); });
  canvas.addEventListener("pointerdown", (e) => {
    canvas.setPointerCapture(e.pointerId);
    const r = canvas.getBoundingClientRect();
    wasm.b3d_web_pointer_down(handle, (e.clientX - r.left) / r.width, (e.clientY - r.top) / r.height, e.button);
  });
  addEventListener("pointermove", (e) => {
    const r = canvas.getBoundingClientRect();
    wasm.b3d_web_pointer_move(handle, (e.clientX - r.left) / r.width, (e.clientY - r.top) / r.height, e.movementX || 0, e.movementY || 0);
  });
  addEventListener("pointerup", (e) => wasm.b3d_web_pointer_up(handle, e.button));
  // Taken when the button goes down, since the list may be built anew before it comes up again.
  const press = (e) => {
    const key = +e.target.closest("button[data-key]:enabled")?.dataset.key;
    if (key) { e.preventDefault(); wasm.b3d_web_key_down(handle, key, false); wasm.b3d_web_key_up(handle, key); }
  };
  $("#hud").addEventListener("pointerdown", (e) => { if (e.button === 0) press(e); });
  // A click without a pointer comes from the keyboard.
  $("#hud").addEventListener("click", (e) => { if (e.detail === 0) press(e); });
  addEventListener("pointercancel", () => wasm.b3d_web_blur(handle));
  canvas.addEventListener("wheel", (e) => { e.preventDefault(); wasm.b3d_web_wheel(handle, e.deltaY); }, { passive: false });
  addEventListener("contextmenu", (e) => e.preventDefault());
  addEventListener("blur", () => wasm.b3d_web_blur(handle));
  // A hidden page stands still, so its music does too.
  document.addEventListener("visibilitychange", () => { if (document.hidden) actx?.suspend(); else actx?.resume(); });
  $("#btn-audio")?.addEventListener("click", () => wasm.b3d_web_mute(handle));

  const tellBuf = wasm.blood_alloc(8192, 8) >>> 0;
  if (location.hash.includes("debug")) document.body.classList.add("debug");
  window.__B3D = {
    tell: () => {
      const n = wasm.b3d_web_tell(handle, tellBuf, 8192);
      return JSON.parse(str(tellBuf, n));
    },
    advance: (ticks, draw = true) => wasm.b3d_web_advance(handle, ticks, !!draw),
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
    sound: () => ({ loaded: takes.size, music: tune?.id ?? "", heard }),
    volume,
  };

  if (location.hash !== "#manual") {
    requestAnimationFrame(function loop(now) {
      wasm.b3d_web_frame(handle, now);
      requestAnimationFrame(loop);
    });
  }
}

boot().catch((err) => {
  console.error(err);
  const el = $("#loading-status");
  if (el) el.textContent = `Error: ${err.message}`;
});
