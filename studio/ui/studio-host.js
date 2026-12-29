// Thin WebGL2 / WebAudio / Wasm bridge for Blood Studio.
// Implements every gl_*, page_*, and audio_* import declared in web/src/ffi.blood.
// Pure Blood rendering and GLB parsing; zero JS scene engines.

export const BUILTIN_STYLES = {
  "builtin:sentinel": {
    name: "Sentinel",
    clip: "walk_iso",
    height: 1.85,
    bulk: 1.0,
    weapon_len: 1.05,
    cloth_color: "#289ec2",
    accent_color: "#6ce0ff",
    armor_color: "#92a4b8",
    trim_color: "#e8c060",
    metal_color: "#7a8594",
  },
  "builtin:heavy": {
    name: "Heavy",
    clip: "walk_iso_heavy",
    height: 1.98,
    bulk: 1.24,
    weapon_len: 1.25,
    cloth_color: "#8046a6",
    accent_color: "#cf8cff",
    armor_color: "#8690a0",
    trim_color: "#ddb25c",
    metal_color: "#6f7785",
  },
  "builtin:stalker": {
    name: "Stalker",
    clip: "walk_iso_stalk",
    height: 1.72,
    bulk: 0.86,
    weapon_len: 0.96,
    cloth_color: "#1d6b52",
    accent_color: "#4ef5b8",
    armor_color: "#3b4858",
    trim_color: "#9cb4c4",
    metal_color: "#526274",
  },
};

function clampScale(val) {
  if (!Number.isFinite(val) || val <= 0) return 1.0;
  return Math.max(0.1, Math.min(20.0, val));
}

export function computeAssetScale(asset) {
  const h = Number(asset?.height_m ?? asset?.height ?? 0);
  const maxDim = Number(asset?.max_dim ?? h ?? 0);
  const rig = asset?.rig || "static";
  if (rig === "humanoid" && h > 0) return clampScale(1.85 / h);
  if (maxDim > 0 && (maxDim < 0.35 || maxDim > 4.0)) return clampScale(1.85 / maxDim);
  return 1.0;
}

export function buildSceneJson(asset, { glbFile = "asset.glb", clip = "" } = {}) {
  const id = asset?.id || "builtin:sentinel";
  const builtin = BUILTIN_STYLES[id];
  const sc = computeAssetScale(asset);
  const node = builtin
    ? {
        id: "actor",
        position: [0, 0, 0],
        rotation: [0, 0, 0],
        shape: {
          kind: "biped",
          clip: clip || builtin.clip,
          height: builtin.height,
          bulk: builtin.bulk,
          weapon_len: builtin.weapon_len,
          cloth_color: builtin.cloth_color,
          accent_color: builtin.accent_color,
          armor_color: builtin.armor_color,
          trim_color: builtin.trim_color,
          metal_color: builtin.metal_color,
        },
        allow: ["overlap", "floating"],
      }
    : {
        id: "actor",
        position: [0, 0, 0],
        rotation: [0, 0, 0],
        scale: [sc, sc, sc],
        shape: {
          kind: "model",
          file: glbFile,
          ...(clip ? { clip } : {}),
        },
        allow: ["overlap", "floating"],
      };

  return {
    blood3d: 1,
    name: asset?.name || "Blood Studio",
    camera: { eye: [2.4, 1.9, 3.6], target: [0.0, 0.95, 0.0], fov: 35 },
    sun: { azimuth: 38, elevation: 48, color: "#fff5e4", intensity: 3.1, size: 2.0 },
    environment: {
      zenith: "#767676",
      horizon: "#767676",
      ground: "#5c5c5c",
      ambient: 1.15,
      exposure: 1.0,
      look: "filmic",
      contrast: 1.02,
      saturation: 1.0,
      bloom: 0.08,
    },
    floor: { show: true, height: 0.0, color: "#767676", roughness: 0.92 },
    nodes: [node],
  };
}

export function createStudioHost(canvas, { onError = null, onReady = null, onFrame = null } = {}) {
  const gl = canvas.getContext("webgl2", {
    antialias: false,
    alpha: false,
    depth: false,
    preserveDrawingBuffer: false,
  });
  if (!gl) {
    throw new Error("WebGL2 is required for Blood Studio.");
  }

  const dec = new TextDecoder();
  const enc = new TextEncoder();
  const qs = new Map();
  const $ = (s) => qs.get(s) ?? qs.set(s, document.querySelector(s)).get(s);

  let wasm = null;
  let handle = 0n;
  let activeProg = 0;
  let tellBuf = 0;
  let loadGen = 0;
  let hasLoadedScene = false;
  let rafId = 0;
  let running = false;
  let pendingW = 0;
  let pendingH = 0;
  let appliedW = 0;
  let appliedH = 0;
  let viewMode = 0;
  let hovered = null;
  let lightingPatch = null;
  let patchError = "";
  let inspection = null;
  let measurement = null;

  const progs = [];
  const locs = [];
  const fbos = {};
  const texs = new Map();
  const vaosByBase = new Map();
  const samplers = [];
  const bindings = [];
  let outputWidth = 0;
  let outputHeight = 0;
  let autoCanvas = false;
  let vbo = null;
  let ibo = null;
  let surfaceStart = 0;
  let emptyVao = null;
  let motesVao = null;
  let motesBuf = null;
  let jointsTex = null;
  let jointCapacity = 1;
  let casterDepth = null;
  let maxSide = 2048;
  let fullFloat = false;
  let hasFloatColor = false;
  let anisoExt = null;
  let maxAniso = 1;
  let generation = 0;

  const str = (p, n) => dec.decode(new Uint8Array(wasm.memory.buffer, p, n));
  const u8v = (p, n) => new Uint8Array(wasm.memory.buffer, p, n);
  const u32v = (p, n) => new Uint32Array(wasm.memory.buffer, p, n);
  const f32v = (p, n) => new Float32Array(wasm.memory.buffer, p, n);

  const reportError = (err) => {
    const msg = err?.message || String(err);
    if (typeof onError === "function") onError(msg);
    else console.error(msg);
  };

  const uloc = (p, n) => {
    const known = locs[activeProg];
    if (!known && gl.isContextLost()) return null;
    let loc = known.get(p);
    if (loc === undefined) {
      loc = gl.getUniformLocation(progs[activeProg], str(p, n));
      known.set(p, loc);
    }
    return loc;
  };

  function makeWhiteTex() {
    const t = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, t);
    gl.texImage2D(
      gl.TEXTURE_2D,
      0,
      gl.RGBA8,
      1,
      1,
      0,
      gl.RGBA,
      gl.UNSIGNED_BYTE,
      new Uint8Array([255, 255, 255, 255])
    );
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    return t;
  }

  function getVao(baseVertex) {
    let vao = vaosByBase.get(baseVertex);
    if (vao) return vao;
    vao = gl.createVertexArray();
    gl.bindVertexArray(vao);
    gl.bindBuffer(gl.ARRAY_BUFFER, vbo);
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, ibo);
    const pose = 20 * baseVertex;
    const surface = surfaceStart + 36 * baseVertex;
    gl.enableVertexAttribArray(0);
    gl.vertexAttribPointer(0, 3, gl.FLOAT, false, 20, pose);
    gl.enableVertexAttribArray(1);
    gl.vertexAttribPointer(1, 3, gl.FLOAT, false, 36, surface);
    gl.enableVertexAttribArray(2);
    gl.vertexAttribPointer(2, 2, gl.FLOAT, false, 36, surface + 12);
    gl.enableVertexAttribArray(3);
    gl.vertexAttribPointer(3, 4, gl.UNSIGNED_BYTE, true, 36, surface + 20);
    gl.enableVertexAttribArray(4);
    gl.vertexAttribIPointer(4, 4, gl.UNSIGNED_BYTE, 20, pose + 12);
    gl.enableVertexAttribArray(5);
    gl.vertexAttribPointer(5, 4, gl.UNSIGNED_BYTE, true, 20, pose + 16);
    gl.enableVertexAttribArray(6);
    gl.vertexAttribPointer(6, 4, gl.BYTE, true, 36, surface + 24);
    gl.enableVertexAttribArray(7);
    gl.vertexAttribPointer(7, 2, gl.FLOAT, false, 36, surface + 28);
    vaosByBase.set(baseVertex, vao);
    return vao;
  }

  function releaseTarget(kind) {
    const prev = fbos[kind];
    if (!prev) return;
    if (prev.overlay) gl.deleteFramebuffer(prev.overlay);
    gl.deleteFramebuffer(prev.fb);
    gl.deleteTexture(prev.tex);
    if (prev.depth) gl.deleteTexture(prev.depth);
    delete fbos[kind];
  }

  function attachment(point, format, filter, w, h, levels = 1) {
    const t = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, t);
    gl.texStorage2D(gl.TEXTURE_2D, levels, format, w, h);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, levels > 1 ? gl.LINEAR_MIPMAP_LINEAR : filter);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, filter);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    gl.framebufferTexture2D(gl.FRAMEBUFFER, point, gl.TEXTURE_2D, t, 0);
    return t;
  }

  function makeFbo(kind, w, h) {
    const prev = fbos[kind];
    if (prev && prev.w === w && prev.h === h) return prev;
    releaseTarget(kind);
    const fb = gl.createFramebuffer();
    if (!fb && gl.isContextLost()) return (fbos[kind] = { w, h, fb: null, tex: null, depth: null });
    fb.bloodTarget = kind;
    gl.bindFramebuffer(gl.FRAMEBUFFER, fb);
    gl.activeTexture(gl.TEXTURE15);
    let tex;
    let depth;
    if (kind === 1 || kind === 27) {
      tex = attachment(gl.DEPTH_ATTACHMENT, gl.DEPTH_COMPONENT24, gl.LINEAR, w, h);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_COMPARE_MODE, gl.COMPARE_REF_TO_TEXTURE);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_COMPARE_FUNC, gl.LEQUAL);
      gl.drawBuffers([gl.NONE]);
      gl.readBuffer(gl.NONE);
    } else {
      const rgba = hasFloatColor ? gl.RGBA16F : gl.SRGB8_ALPHA8;
      const format =
        kind === 17 || kind === 21 || kind === 22 || kind === 25 || kind === 26 || kind === 28
          ? rgba
          : kind === 20
            ? gl.SRGB8_ALPHA8
            : kind === 18 || kind === 29
              ? gl.R8
              : kind === 19
                ? gl.RGBA16F
                : kind === 16 || kind === 14
                  ? gl.RGB10_A2
                  : kind === 13 || kind === 30
                    ? gl.RGBA8
                    : !hasFloatColor
                      ? gl.SRGB8_ALPHA8
                      : !fullFloat
                        ? gl.RGBA16F
                        : kind === 15
                          ? gl.R32F
                          : kind === 7 || kind === 8
                            ? gl.RGBA16F
                            : gl.R11F_G11F_B10F;
      tex = attachment(gl.COLOR_ATTACHMENT0, format, kind === 15 ? gl.NEAREST : gl.LINEAR, w, h, kind === 26 ? 5 : 1);
      if (kind === 18 || kind === 29) {
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.REPEAT);
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.REPEAT);
      }
      if (kind === 2) depth = attachment(gl.DEPTH_STENCIL_ATTACHMENT, gl.DEPTH24_STENCIL8, gl.NEAREST, w, h);
      if (kind === 30) gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.DEPTH_STENCIL_ATTACHMENT, gl.TEXTURE_2D, fbos[2].depth, 0);
      if (kind === 17 || kind === 26 || kind === 28) depth = attachment(gl.DEPTH_ATTACHMENT, gl.DEPTH_COMPONENT24, gl.NEAREST, w, h);
    }
    gl.bindTexture(gl.TEXTURE_2D, null);
    const reduced = autoCanvas && prev && w <= prev.w && h <= prev.h;
    if (!reduced && gl.checkFramebufferStatus(gl.FRAMEBUFFER) !== gl.FRAMEBUFFER_COMPLETE && !gl.isContextLost()) {
      throw new Error(`Incomplete WebGL target ${kind} (${w} x ${h})`);
    }
    return (fbos[kind] = { fb, tex, depth, w, h });
  }

  function bindTexture(unit, texture, sampler = null) {
    if ((samplers[unit] ?? null) !== sampler) {
      gl.bindSampler(unit, sampler);
      samplers[unit] = sampler;
    }
    if (unit !== 15 && bindings[unit] === texture) return;
    bindings[unit] = texture;
    gl.activeTexture(gl.TEXTURE0 + unit);
    gl.bindTexture(gl.TEXTURE_2D, texture);
  }

  function createResources() {
    progs.length = locs.length = samplers.length = bindings.length = 0;
    for (const key in fbos) delete fbos[key];
    texs.clear();
    vaosByBase.clear();
    vbo = ibo = motesVao = motesBuf = null;
    maxSide = Math.min(gl.getParameter(gl.MAX_TEXTURE_SIZE), ...gl.getParameter(gl.MAX_VIEWPORT_DIMS));
    gl.getExtension("KHR_parallel_shader_compile");
    fullFloat = !!gl.getExtension("EXT_color_buffer_float");
    hasFloatColor = fullFloat || !!gl.getExtension("EXT_color_buffer_half_float");
    anisoExt = gl.getExtension("EXT_texture_filter_anisotropic");
    maxAniso = anisoExt ? Math.min(gl.getParameter(anisoExt.MAX_TEXTURE_MAX_ANISOTROPY_EXT), 8) : 1;
    emptyVao = gl.createVertexArray();
    texs.set(0, makeWhiteTex());

    jointCapacity = 1;
    jointsTex = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, jointsTex);
    gl.texImage2D(
      gl.TEXTURE_2D,
      0,
      gl.RGBA32F,
      3,
      1,
      0,
      gl.RGBA,
      gl.FLOAT,
      new Float32Array([1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0])
    );
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.NEAREST);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.NEAREST);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);

    casterDepth = gl.createSampler();
    gl.samplerParameteri(casterDepth, gl.TEXTURE_COMPARE_MODE, gl.NONE);
    for (const key of [gl.TEXTURE_MIN_FILTER, gl.TEXTURE_MAG_FILTER]) gl.samplerParameteri(casterDepth, key, gl.NEAREST);
    for (const key of [gl.TEXTURE_WRAP_S, gl.TEXTURE_WRAP_T]) gl.samplerParameteri(casterDepth, key, gl.CLAMP_TO_EDGE);
    generation++;
  }

  function restored() {
    return new Promise((resolve) => canvas.addEventListener("webglcontextrestored", resolve, { once: true }));
  }

  createResources();

  // Audio bridge (no-op safely until unlocked by user gesture)
  let actx = null;
  let noiseBuf = null;
  let audioMuted = true;
  let master = null;
  let muteGain = null;
  let ducking = null;
  const buses = new Map();
  const WAVES = ["sine", "triangle", "sawtooth", "square"];

  function bus(id) {
    if (id === "master") return master;
    if (!buses.has(id)) {
      const gain = new GainNode(actx);
      gain.connect(id === "music" || id === "sfx" ? master : bus("sfx"));
      buses.set(id, gain);
    }
    return buses.get(id);
  }

  function canPlayAudio() {
    return !document.hidden && !gl.isContextLost();
  }

  function syncAudio() {
    if (canPlayAudio()) actx?.resume();
    else actx?.suspend();
  }

  function unlockAudio() {
    if (!canPlayAudio() || audioMuted) return;
    if (!actx) {
      const Ctx = window.AudioContext || window.webkitAudioContext;
      if (!Ctx) return;
      actx = new Ctx();
      master = new GainNode(actx);
      muteGain = new GainNode(actx, { gain: audioMuted ? 0 : 1 });
      master.connect(muteGain).connect(actx.destination);
      ducking = new GainNode(actx);
      ducking.connect(bus("music"));
      noiseBuf = actx.createBuffer(1, actx.sampleRate, actx.sampleRate);
      const ch = noiseBuf.getChannelData(0);
      for (let i = 0; i < ch.length; i++) ch[i] = Math.random() * 2 - 1;
    }
    if (actx.state === "suspended") actx.resume().catch(() => {});
  }

  function checkLink(p) {
    if (p.linked) return;
    if (!gl.getProgramParameter(p, gl.LINK_STATUS)) {
      if (gl.isContextLost()) return;
      const errors = (gl.getAttachedShaders(p) ?? []).map((s) => gl.getShaderInfoLog(s));
      const fault = new Error(`${p.bloodName}: ${[gl.getProgramInfoLog(p), ...errors].filter(Boolean).join("\n")}`);
      reportError(fault);
      throw fault;
    }
    p.linked = true;
  }

  // Every gl_*, page_*, and audio_* import from web/src/ffi.blood.
  const calls = {
    gl_generation: () => (gl.isContextLost() ? 0 : generation),
    gl_enable: (cap) => gl.enable(cap),
    gl_disable: (cap) => gl.disable(cap),
    gl_clearColor: (r, g, b, a) => gl.clearColor(r, g, b, a),
    gl_clear: (bits) => gl.clear(bits),
    gl_viewport: (x, y, w, h) => gl.viewport(x, y, w, h),
    gl_cullFace: (face) => gl.cullFace(face),
    gl_depthMask: (on) => gl.depthMask(on),
    gl_colorMask: (r, g, b, a) => gl.colorMask(r, g, b, a),
    gl_stencilFunc: (func, ref, mask) => gl.stencilFunc(func, ref, mask),
    gl_stencilOp: (fail, hidden, pass) => gl.stencilOp(fail, hidden, pass),
    gl_depthFunc: (func) => gl.depthFunc(func),
    gl_blendFunc: (src, dst) => gl.blendFunc(src, dst),
    gl_program(np, nn, vp, vn, fp, fn) {
      const p = gl.createProgram();
      if (!p && gl.isContextLost()) return 0;
      if (!p) throw new Error("WebGL could not allocate a program.");
      p.bloodName = str(np, nn);
      for (const [kind, ptr, len] of [
        [gl.VERTEX_SHADER, vp, vn],
        [gl.FRAGMENT_SHADER, fp, fn],
      ]) {
        const sh = gl.createShader(kind);
        if (!sh && gl.isContextLost()) return 0;
        gl.shaderSource(sh, str(ptr, len));
        gl.compileShader(sh);
        gl.attachShader(p, sh);
        gl.deleteShader(sh);
      }
      gl.linkProgram(p);
      locs.push(new Map());
      return progs.push(p) - 1;
    },
    gl_program_use(id) {
      const p = progs[(activeProg = id)];
      if (!p && gl.isContextLost()) return;
      checkLink(p);
      gl.useProgram(p);
    },
    gl_mat4(np, nn, mp, mn) {
      gl.uniformMatrix4fv(uloc(np, nn), false, f32v(mp, mn));
    },
    gl_vec4(np, nn, x, y, z, w) {
      gl.uniform4f(uloc(np, nn), x, y, z, w);
    },
    gl_vec4v(np, nn, dp, dn) {
      gl.uniform4fv(uloc(np, nn), f32v(dp, dn));
    },
    gl_int(np, nn, v) {
      gl.uniform1i(uloc(np, nn), v);
    },
    gl_upload_streams(vp, vn, ip, in_) {
      for (const vao of vaosByBase.values()) gl.deleteVertexArray(vao);
      vaosByBase.clear();
      if (!vbo) vbo = gl.createBuffer();
      if (!ibo) ibo = gl.createBuffer();
      gl.bindVertexArray(null);
      gl.bindBuffer(gl.ARRAY_BUFFER, vbo);
      surfaceStart = (vn / 14) * 20;
      gl.bufferData(gl.ARRAY_BUFFER, u32v(vp, vn), gl.STATIC_DRAW);
      gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, ibo);
      gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, u32v(ip, in_), gl.STATIC_DRAW);
    },
    gl_draw_elements(count, firstIndex, baseVertex, instances = 1) {
      gl.bindVertexArray(getVao(baseVertex));
      if (instances === 1) gl.drawElements(gl.TRIANGLES, count, gl.UNSIGNED_INT, firstIndex * 4);
      else gl.drawElementsInstanced(gl.TRIANGLES, count, gl.UNSIGNED_INT, firstIndex * 4, instances);
    },
    gl_sprite_atlas(w, h, changed, pp, pn) {
      if (changed || !texs.has("sprites")) calls.gl_upload_texture("sprites", 1, w, h, 1, pp, pn);
      bindTexture(0, texs.get("sprites"));
    },
    gl_motes(dp, dn, count) {
      if (!motesVao) {
        gl.bindVertexArray((motesVao = gl.createVertexArray()));
        gl.bindBuffer(gl.ARRAY_BUFFER, (motesBuf = gl.createBuffer()));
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
      gl.activeTexture(gl.TEXTURE15);
      if (texs.has(slot) && slot !== 0) gl.deleteTexture(texs.get(slot));
      const t = gl.createTexture();
      gl.bindTexture(gl.TEXTURE_2D, t);
      gl.pixelStorei(gl.UNPACK_ALIGNMENT, 1);
      const bytes = u8v(pp, pn);
      const ifmt = data === 1 ? gl.RGBA8 : gl.SRGB8_ALPHA8;
      let off = 0;
      let lw = w;
      let lh = h;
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
      if (anisoExt && levels > 1 && data !== 2) {
        gl.texParameterf(gl.TEXTURE_2D, anisoExt.TEXTURE_MAX_ANISOTROPY_EXT, maxAniso);
      }
      texs.set(slot, t);
    },
    gl_bind_texture(unit, slot) {
      bindTexture(unit, texs.get(slot) ?? texs.get(0));
    },
    gl_reset_resources() {
      gl.activeTexture(gl.TEXTURE15);
      for (const t of texs.values()) gl.deleteTexture(t);
      texs.clear();
      texs.set(0, makeWhiteTex());
    },
    gl_upload_joints(jp, jn) {
      gl.activeTexture(gl.TEXTURE15);
      const count = Math.max(1, (jn / 12) | 0);
      gl.bindTexture(gl.TEXTURE_2D, jointsTex);
      if (count > jointCapacity) {
        jointCapacity = Math.min(maxSide, 2 ** Math.ceil(Math.log2(count)));
        gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA32F, 3, jointCapacity, 0, gl.RGBA, gl.FLOAT, null);
      }
      gl.texSubImage2D(gl.TEXTURE_2D, 0, 0, 0, 3, count, gl.RGBA, gl.FLOAT, f32v(jp, count * 12));
    },
    gl_max_side: () => maxSide,
    gl_canvas(w, h, automatic) {
      if (w === outputWidth && h === outputHeight && autoCanvas === automatic) return;
      if (!automatic || !autoCanvas || canvas.width < w || canvas.height < h) {
        if (canvas.width !== w) canvas.width = w;
        if (canvas.height !== h) canvas.height = h;
      }
      outputWidth = w;
      outputHeight = h;
      autoCanvas = automatic;
      canvas.style.transform = canvas.width === w && canvas.height === h ? "" : `scale(${canvas.width / w},${canvas.height / h})`;
    },
    gl_quality: () => 3, // Ultra
    gl_view: () => viewMode,
    gl_study(dest, n) {
      if (n) u8v(dest, n).set(inspection);
      return inspection?.length ?? 0;
    },
    gl_pixels(x, y, w, h, p, n) {
      gl.readPixels(x, y, w, h, gl.RGBA, gl.UNSIGNED_BYTE, u8v(p, n * 4));
    },
    gl_measured(p, n, pixels, count) {
      measurement = { ...JSON.parse(str(p, n)), rgba: u8v(pixels, count * 4).slice() };
    },
    gl_lighting_patch(dest, n) {
      if (n) u8v(dest, n).set(lightingPatch);
      return lightingPatch?.length ?? 0;
    },
    gl_patch_error(p, n) {
      patchError = str(p, n);
    },
    gl_float_bits: () => (fullFloat ? 32 : hasFloatColor ? 16 : 0),
    gl_allocated: (kind) => !!fbos[kind],
    gl_release: releaseTarget,
    gl_target(kind, w, h) {
      if (kind === 0) {
        gl.bindFramebuffer(gl.FRAMEBUFFER, null);
        return;
      }
      if (kind === 23) {
        const t = makeFbo(2, w, h);
        if (!t.overlay) {
          t.overlay = gl.createFramebuffer();
          if (!t.overlay && gl.isContextLost()) return;
          t.overlay.bloodTarget = kind;
          gl.bindFramebuffer(gl.FRAMEBUFFER, t.overlay);
          gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, t.tex, 0);
        } else {
          gl.bindFramebuffer(gl.FRAMEBUFFER, t.overlay);
        }
        return;
      }
      gl.bindFramebuffer(gl.FRAMEBUFFER, makeFbo(kind, w, h).fb);
    },
    gl_mipmap(unit = 0) {
      gl.activeTexture(gl.TEXTURE0 + unit);
      gl.generateMipmap(gl.TEXTURE_2D);
    },
    gl_bind_fbo_tex(unit, kind) {
      if (kind === 24) return bindTexture(unit, fbos[1].tex, casterDepth);
      if (kind === 6) return bindTexture(unit, fbos[2].depth);
      if (kind === 5) return bindTexture(unit, jointsTex);
      bindTexture(unit, fbos[kind]?.tex ?? texs.get(0));
    },

    // Page FFI — safely no-op absent game HUD nodes; route errors into Studio banner.
    page_load(np, nn, dest, capacity) {
      try {
        const key = "blood-studio.state." + str(np, nn);
        const value = localStorage.getItem(key) ?? "";
        const { read, written } = enc.encodeInto(value, u8v(dest, capacity));
        return read === value.length ? written : -1;
      } catch {
        return -1;
      }
    },
    page_save(np, nn, data, len) {
      try {
        localStorage.setItem("blood-studio.state." + str(np, nn), str(data, len));
        return true;
      } catch {
        return false;
      }
    },
    page_hover_key: () => (hovered?.isConnected ? +hovered.dataset.key : 0),
    page_text(sp, sn, tp, tn) {
      const sel = str(sp, sn);
      const val = str(tp, tn);
      if (sel === "#loading-status" && val.startsWith("Error:")) {
        reportError(val.slice(6).trim());
        return;
      }
      const el = $(sel);
      if (el && el.textContent !== val) el.textContent = val;
    },
    page_show(sp, sn, on) {
      const el = $(str(sp, sn));
      if (el) el.classList.toggle("hidden", !on);
    },
    page_flag(sp, sn, cp, cn, on) {
      const el = $(str(sp, sn));
      if (el) el.classList.toggle(str(cp, cn), !!on);
    },
    page_items() {},
    page_place(sp, sn, cp, cn, part) {
      const el = $(str(sp, sn));
      if (!el) return;
      if (cn && el.className !== str(cp, cn)) el.className = str(cp, cn);
      el.style.width = part > 0 ? `${part * 100}%` : cn ? "" : "0";
    },
    page_cursor(pointer) {
      canvas.style.cursor = pointer ? "pointer" : "grab";
    },
    page_now: () => performance.now(),
    page_debug: () => false,
    page_reduced_motion: () => matchMedia("(prefers-reduced-motion: reduce)").matches,
    page_bars() {},
    page_pop() {},

    // Audio FFI
    audio_unlock: unlockAudio,
    audio_muted(m) {
      audioMuted = !!m;
      if (muteGain) muteGain.gain.value = m ? 0 : 1;
    },
    audio_music() {},
    audio_play() {},
    audio_tone(wave, f0, f1, dur, gain, pan) {
      if (audioMuted || !actx || actx.state !== "running") return;
      const t = actx.currentTime;
      const osc = actx.createOscillator();
      const g = actx.createGain();
      const p = actx.createStereoPanner();
      osc.type = WAVES[wave] ?? "sine";
      osc.frequency.setValueAtTime(Math.max(20, f0), t);
      osc.frequency.exponentialRampToValueAtTime(Math.max(20, f1), t + Math.max(0.01, dur));
      g.gain.setValueAtTime(Math.max(0.0001, gain * 0.2), t);
      g.gain.exponentialRampToValueAtTime(0.0001, t + Math.max(0.01, dur));
      p.pan.value = Math.max(-1, Math.min(1, pan));
      osc.connect(g).connect(p).connect(bus("sfx"));
      osc.start(t);
      osc.stop(t + dur + 0.02);
    },
    audio_noise(cutoff, dur, gain, pan) {
      if (audioMuted || !actx || !noiseBuf || actx.state !== "running") return;
      const t = actx.currentTime;
      const src = actx.createBufferSource();
      const flt = actx.createBiquadFilter();
      const g = actx.createGain();
      const p = actx.createStereoPanner();
      src.buffer = noiseBuf;
      flt.type = "bandpass";
      flt.frequency.value = Math.max(80, cutoff);
      flt.Q.value = 1.2;
      g.gain.setValueAtTime(Math.max(0.0001, gain * 0.2), t);
      g.gain.exponentialRampToValueAtTime(0.0001, t + Math.max(0.01, dur));
      p.pan.value = Math.max(-1, Math.min(1, pan));
      src.connect(flt).connect(g).connect(p).connect(bus("sfx"));
      src.start(t);
      src.stop(t + dur + 0.02);
    },
  };

  function allocBytes(u8) {
    const ptr = wasm.blood_alloc(Math.max(1, u8.length), 8) >>> 0;
    new Uint8Array(wasm.memory.buffer, ptr, u8.length).set(u8);
    return ptr;
  }

  function mountFile(path, bytes) {
    const pBytes = enc.encode(path);
    const pPtr = allocBytes(pBytes);
    const bPtr = allocBytes(bytes);
    wasm.b3d_web_mount(handle, pPtr, pBytes.length, bPtr, bytes.length);
    wasm.blood_free(pPtr, Math.max(1, pBytes.length));
    wasm.blood_free(bPtr, Math.max(1, bytes.length));
  }

  function startScene(scenePath) {
    const sp = enc.encode(scenePath);
    const spPtr = allocBytes(sp);
    const ok = wasm.b3d_web_start(handle, spPtr, sp.length);
    wasm.blood_free(spPtr, Math.max(1, sp.length));
    return ok;
  }

  // Exact canvas-relative normalized pointer mapping.
  function pointerUV(e) {
    const rect = canvas.getBoundingClientRect();
    const w = rect.width || 1;
    const h = rect.height || 1;
    return [
      Math.max(0, Math.min(1, (e.clientX - rect.left) / w)),
      Math.max(0, Math.min(1, (e.clientY - rect.top) / h)),
    ];
  }

  canvas.addEventListener("pointerdown", (e) => {
    if (!wasm || !handle) return;
    canvas.setPointerCapture(e.pointerId);
    const [u, v] = pointerUV(e);
    wasm.b3d_web_pointer_down(handle, u, v, e.button);
  });
  canvas.addEventListener("pointermove", (e) => {
    if (!wasm || !handle) return;
    const [u, v] = pointerUV(e);
    wasm.b3d_web_pointer_move(handle, u, v, e.movementX || 0, e.movementY || 0);
  });
  canvas.addEventListener("pointerup", (e) => {
    if (!wasm || !handle) return;
    wasm.b3d_web_pointer_up(handle, e.button);
  });
  canvas.addEventListener("pointercancel", () => {
    if (wasm && handle) wasm.b3d_web_blur(handle);
  });
  canvas.addEventListener(
    "wheel",
    (e) => {
      if (!wasm || !handle) return;
      e.preventDefault();
      wasm.b3d_web_wheel(handle, e.deltaY);
    },
    { passive: false }
  );
  canvas.addEventListener("contextmenu", (e) => e.preventDefault());
  window.addEventListener("blur", () => {
    if (wasm && handle) wasm.b3d_web_blur(handle);
  });
  document.addEventListener("visibilitychange", syncAudio);

  // WebGL context loss / recovery
  canvas.addEventListener("webglcontextlost", (event) => {
    event.preventDefault();
    if (wasm && handle) wasm.b3d_web_blur(handle);
    actx?.suspend();
  });
  canvas.addEventListener("webglcontextrestored", () => {
    createResources();
    if (wasm && handle) {
      wasm.b3d_web_blur(handle);
      if (appliedW > 0 && appliedH > 0) {
        wasm.b3d_web_resize(handle, appliedW, appliedH);
      }
      wasm.b3d_web_advance(handle, 0, true);
      syncAudio();
    }
  });

  // CSS-Grid ResizeObserver: record pending dimensions; apply at top of rAF.
  const container = canvas.parentElement || canvas;
  const recordSize = (w, h) => {
    const rw = Math.floor(w);
    const rh = Math.floor(h);
    if (rw <= 0 || rh <= 0) return;
    pendingW = rw;
    pendingH = rh;
  };

  let resizeObserver = null;
  if (typeof ResizeObserver !== "undefined") {
    resizeObserver = new ResizeObserver((entries) => {
      for (const entry of entries) {
        const dp = entry.devicePixelContentBoxSize?.[0];
        if (dp && dp.inlineSize > 0 && dp.blockSize > 0) {
          recordSize(dp.inlineSize, dp.blockSize);
          return;
        }
        const rect = entry.contentRect;
        if (rect && rect.width > 0 && rect.height > 0) {
          const dpr = Math.min(window.devicePixelRatio || 1, 2);
          recordSize(rect.width * dpr, rect.height * dpr);
        }
      }
    });
    try {
      resizeObserver.observe(container, { box: "device-pixel-content-box" });
    } catch {
      resizeObserver.observe(container);
    }
  }

  // Seed initial pending size immediately.
  {
    const rect = container.getBoundingClientRect();
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    if (rect.width > 0 && rect.height > 0) {
      recordSize(rect.width * dpr, rect.height * dpr);
    }
  }

  function applyPendingResize() {
    if (!wasm || !handle) return;
    if (pendingW > 0 && pendingH > 0 && (pendingW !== appliedW || pendingH !== appliedH)) {
      appliedW = pendingW;
      appliedH = pendingH;
      autoCanvas = false;
      wasm.b3d_web_resize(handle, appliedW, appliedH);
    }
  }

  let preview = null;
  let lastPreview = 0;
  let lastUpdate = 0;
  function startLoop() {
    if (running) return;
    running = true;
    const tick = (now) => {
      if (!running) return;
      if (wasm && handle && !gl.isContextLost()) {
        applyPendingResize();
        if (appliedW > 0 && appliedH > 0) {
          if (preview) {
            // Keep the Studio simulation and input, skip the Blood draw.
            const ticks = Math.min(4, Math.floor((now - lastPreview) * 0.06));
            if (ticks > 0) {
              lastPreview = Math.max(lastPreview + ticks / 0.06, now - 16);
              wasm.b3d_web_advance(handle, ticks, false);
            }
          } else {
            wasm.b3d_web_frame(handle, now);
          }
          if (hasLoadedScene && (preview || now - lastUpdate >= 50)) {
            lastUpdate = now;
            wasm.studio_preview(handle, tellBuf, 10);
            const [time, duration, paused, x, y, z, tx, ty, tz, fov] = f32v(tellBuf, 10);
            onFrame?.({ time, duration, paused: Boolean(paused) });
            if (preview) {
              try {
                const camera = { eye: [x, y, z], target: [tx, ty, tz], fov };
                preview({ time, duration, camera }, appliedW, appliedH);
              } catch (error) {
                preview = null;
                reportError(error);
              }
            }
          }
        }
      }
      rafId = requestAnimationFrame(tick);
    };
    rafId = requestAnimationFrame(tick);
  }

  async function initWasm(wasmUrl = "./studio.wasm") {
    const resp = await fetch(wasmUrl);
    if (!resp.ok) throw new Error(`Failed to fetch Wasm module (${resp.status}).`);
    let mod;
    if (typeof WebAssembly.compileStreaming === "function") {
      const fallbackResp = resp.clone();
      try {
        mod = await WebAssembly.compileStreaming(resp);
        fallbackResp.body?.cancel().catch(() => {});
      } catch {
        const bytes = await fallbackResp.arrayBuffer();
        mod = await WebAssembly.compile(bytes);
      }
    } else {
      const bytes = await resp.arrayBuffer();
      mod = await WebAssembly.compile(bytes);
    }
    const env = {};
    for (const { name } of WebAssembly.Module.imports(mod)) {
      const op = name.slice(3);
      if (Object.hasOwn(calls, name)) env[name] = calls[name];
      else if (name.startsWith("gl_") && typeof gl[op] === "function") env[name] = (...args) => gl[op](...args);
      else throw new Error(`Unknown Wasm import ${name}. Rebuild studio Wasm and host together.`);
    }
    const inst = await WebAssembly.instantiate(mod, { env });
    wasm = inst.exports;
    wasm.__wasm_call_ctors?.();
    if (gl.isContextLost()) await restored();
    handle = wasm.b3d_web_create();
    tellBuf = wasm.blood_alloc(131072, 8) >>> 0;
    gl.flush();
    applyPendingResize();
    startLoop();
    if (typeof onReady === "function") onReady();
    return true;
  }

  async function loadScene(filesMap, scenePath = "scene.json", expectedGen = null) {
    const myGen = expectedGen !== null ? expectedGen : ++loadGen;
    if (!wasm || !handle) {
      return { ok: false, stale: false, error: "Wasm runtime is not ready yet." };
    }
    try {
      const entries = filesMap instanceof Map ? [...filesMap.entries()] : Object.entries(filesMap || {});
      if (myGen !== loadGen) return { ok: false, stale: true };
      for (const [path, data] of entries) {
        const bytes = data instanceof Uint8Array ? data : new Uint8Array(data);
        mountFile(path, bytes);
      }
      if (myGen !== loadGen) return { ok: false, stale: true };
      applyPendingResize();
      const ok = startScene(scenePath);
      if (myGen !== loadGen) return { ok: false, stale: true };
      if (!ok) {
        return { ok: false, stale: false, error: "Failed to open scene in Blood runtime." };
      }
      hasLoadedScene = true;
      return { ok: true, stale: false };
    } catch (err) {
      if (myGen !== loadGen) return { ok: false, stale: true };
      return { ok: false, stale: false, error: err?.message || String(err) };
    }
  }

  function setParam(keyId, floatVal) {
    if (!wasm || !handle) return false;
    if (typeof wasm.studio_set_param === "function") {
      wasm.studio_set_param(handle, keyId | 0, Number(floatVal));
      return true;
    }
    return false;
  }

  function trigger(cmdId) {
    if (!wasm || !handle) return false;
    if (typeof wasm.studio_trigger === "function") {
      wasm.studio_trigger(handle, cmdId | 0);
      return true;
    }
    return false;
  }

  function tell() {
    if (!wasm || !handle || !tellBuf) return null;
    try {
      const n = wasm.b3d_web_tell(handle, tellBuf, 131072);
      if (!n) return null;
      return JSON.parse(str(tellBuf, n));
    } catch {
      return null;
    }
  }

  function dispose() {
    running = false;
    if (rafId) cancelAnimationFrame(rafId);
    resizeObserver?.disconnect();
  }

  return {
    gl,
    initWasm,
    loadScene,
    nextLoadGen: () => ++loadGen,
    isCurrentGen: (g) => g === loadGen,
    setPreview(draw) {
      preview = draw;
      lastPreview = performance.now();
    },
    memoryBytes: () => wasm?.memory.buffer.byteLength,
    setParam,
    trigger,
    tell,
    buildSceneJson,
    isReady: () => Boolean(wasm && handle),
    hasLastScene: () => hasLoadedScene,
    dispose,
  };
}
