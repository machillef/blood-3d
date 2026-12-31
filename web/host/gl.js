// WebGL2 bindings for `b3d_web.Gl`, shared by every game and by Bloodpose.
// Blood chooses what to draw. This file only turns its calls into WebGL objects.
// It is a plain script without exports: the packer puts it before host.js and Bloodpose loads it by itself.
function graphics(canvas, { memory, quality, view = () => 0, fault }) {
  const gl = canvas.getContext("webgl2", { antialias: false, alpha: false, depth: false, preserveDrawingBuffer: false });
  if (!gl) return null;
  // Set for one draw by the host's inspection and relighting trials.
  const trial = { inspection: null, measurement: null, lightingPatch: null, patchError: "" };
  let activeProg = 0;
  const progs = [], locs = [], fbos = {}, texs = new Map(), vaosByBase = new Map();
  let outputWidth, outputHeight, autoCanvas;
  let vbo, ibo, surfaceStart, emptyVao, motesVao, motesBuf, jointsTex, jointCapacity, casterDepth;
  let maxSide, fullFloat, hasFloatColor, anisoExt, maxAniso, generation = 0;
  const dec = new TextDecoder();
  const str = (p, n) => dec.decode(new Uint8Array(memory(), p, n));
  const u8v = (p, n) => new Uint8Array(memory(), p, n);
  const u32v = (p, n) => new Uint32Array(memory(), p, n);
  const f32v = (p, n) => new Float32Array(memory(), p, n);
  // Uniform names are constants of the program, so where one lies says which it is.
  const uloc = (p, n) => {
    const known = locs[activeProg];
    if (!known && gl.isContextLost()) return null;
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
  function getVao(baseVertex) {
    let vao = vaosByBase.get(baseVertex);
    if (vao) return vao;
    vao = gl.createVertexArray();
    gl.bindVertexArray(vao);
    gl.bindBuffer(gl.ARRAY_BUFFER, vbo);
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, ibo);
    const pose = 20 * baseVertex, surface = surfaceStart + 36 * baseVertex;
    gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 3, gl.FLOAT, false, 20, pose);
    gl.enableVertexAttribArray(1); gl.vertexAttribPointer(1, 3, gl.FLOAT, false, 36, surface);
    gl.enableVertexAttribArray(2); gl.vertexAttribPointer(2, 2, gl.FLOAT, false, 36, surface + 12);
    gl.enableVertexAttribArray(3); gl.vertexAttribPointer(3, 4, gl.UNSIGNED_BYTE, true, 36, surface + 20);
    gl.enableVertexAttribArray(4); gl.vertexAttribIPointer(4, 4, gl.UNSIGNED_BYTE, 20, pose + 12);
    gl.enableVertexAttribArray(5); gl.vertexAttribPointer(5, 4, gl.UNSIGNED_BYTE, true, 20, pose + 16);
    gl.enableVertexAttribArray(6); gl.vertexAttribPointer(6, 4, gl.BYTE, true, 36, surface + 24);
    gl.enableVertexAttribArray(7); gl.vertexAttribPointer(7, 2, gl.FLOAT, false, 36, surface + 28);
    vaosByBase.set(baseVertex, vao);
    return vao;
  }

  // Blood chooses the pass order, resolution and texture units. Keep the allocations across frames.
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
    // A context can be lost between two GL calls. Finish the current
    // Wasm invocation so Blood can release its frame state. Restoration
    // discards the entire generation, including any partial allocations.
    if (!fb && gl.isContextLost()) return (fbos[kind] = { w, h, fb: null, tex: null, depth: null });
    fb.bloodTarget = kind;
    gl.bindFramebuffer(gl.FRAMEBUFFER, fb);
    gl.activeTexture(gl.TEXTURE15);
    let tex, depth;
    if (kind === 1 || kind === 27) {
      tex = attachment(gl.DEPTH_ATTACHMENT, gl.DEPTH_COMPONENT24, gl.LINEAR, w, h);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_COMPARE_MODE, gl.COMPARE_REF_TO_TEXTURE);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_COMPARE_FUNC, gl.LEQUAL);
      gl.drawBuffers([gl.NONE]);
      gl.readBuffer(gl.NONE);
    } else {
      // The display cube needs more than 8 bits before interpolation. RGB10_A2
      // is filterable and renderable in core WebGL2, including the LDR path.
      // Half-float alone guarantees RGBA16F. With neither extension the scene
      // keeps headroom by storing scaled light with hardware sRGB companding.
      const rgba = hasFloatColor ? gl.RGBA16F : gl.SRGB8_ALPHA8;
      const format = kind === 17 || kind === 21 || kind === 22 || kind === 25 || kind === 26 || kind === 28 ? rgba :
        kind === 20 ? gl.SRGB8_ALPHA8 : kind === 18 || kind === 29 ? gl.R8 : kind === 19 ? gl.RGBA16F :
        kind === 16 || kind === 14 ? gl.RGB10_A2 : kind === 13 || kind === 30 ? gl.RGBA8 :
        !hasFloatColor ? gl.SRGB8_ALPHA8 : !fullFloat ? gl.RGBA16F :
        kind === 15 ? gl.R32F : kind === 7 || kind === 8 ? gl.RGBA16F : gl.R11F_G11F_B10F;
      tex = attachment(gl.COLOR_ATTACHMENT0, format, kind === 15 ? gl.NEAREST : gl.LINEAR, w, h, kind === 26 ? 5 : 1);
      if (kind === 18 || kind === 29) {
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.REPEAT);
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.REPEAT);
      }
      if (kind === 2) depth = attachment(gl.DEPTH_STENCIL_ATTACHMENT, gl.DEPTH24_STENCIL8, gl.NEAREST, w, h);
      // The inspection colour target borrows the final camera depth. Only
      // the scene owns that texture, including at context loss and resize.
      if (kind === 30) gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.DEPTH_STENCIL_ATTACHMENT, gl.TEXTURE_2D, fbos[2].depth, 0);
      if (kind === 17 || kind === 26 || kind === 28) depth = attachment(gl.DEPTH_ATTACHMENT, gl.DEPTH_COMPONENT24, gl.NEAREST, w, h);
    }
    gl.bindTexture(gl.TEXTURE_2D, null);
    // Identical formats on a smaller grid have already passed. A status
    // query would implicitly wait for every frame still in the GPU queue.
    const reduced = autoCanvas && prev && w <= prev.w && h <= prev.h;
    if (!reduced && gl.checkFramebufferStatus(gl.FRAMEBUFFER) !== gl.FRAMEBUFFER_COMPLETE && !gl.isContextLost()) {
      throw new Error(`Incomplete WebGL target ${kind} (${w} × ${h})`);
    }
    return (fbos[kind] = { fb, tex, depth, w, h });
  }

  // Sampler objects follow the unit, even when a subsequent pass replaces
  // its texture. Restore the texture's own filter and comparison settings.
  const samplers = [], bindings = [];
  function bindTexture(unit, texture, sampler = null) {
    if ((samplers[unit] ?? null) !== sampler) {
      gl.bindSampler(unit, sampler);
      samplers[unit] = sampler;
    }
    // Uploads and framebuffer allocation bind directly on scratch unit 15.
    // On other units identical material slots often span hundreds of parts.
    if (unit !== 15 && bindings[unit] === texture) return;
    bindings[unit] = texture;
    gl.activeTexture(gl.TEXTURE0 + unit);
    gl.bindTexture(gl.TEXTURE_2D, texture);
  }

  // A restored context invalidates every GL object, including extension handles.
  // Blood sees a new generation and resends the assets on the next draw.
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
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA32F, 3, 1, 0, gl.RGBA, gl.FLOAT, new Float32Array([1,0,0,0, 0,1,0,0, 0,0,1,0]));
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.NEAREST);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.NEAREST);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    // Two views of the sun map: hardware comparisons and the underlying caster depth.
    casterDepth = gl.createSampler();
    gl.samplerParameteri(casterDepth, gl.TEXTURE_COMPARE_MODE, gl.NONE);
    for (const key of [gl.TEXTURE_MIN_FILTER, gl.TEXTURE_MAG_FILTER]) gl.samplerParameteri(casterDepth, key, gl.NEAREST);
    for (const key of [gl.TEXTURE_WRAP_S, gl.TEXTURE_WRAP_T]) gl.samplerParameteri(casterDepth, key, gl.CLAMP_TO_EDGE);
    generation++;
  }

  function restored() {
    return new Promise(resolve => canvas.addEventListener("webglcontextrestored", resolve, { once: true }));
  }
  // Submit every link before querying status. The driver can compile the
  // initial batch while Blood decodes the models. Lazy programs go through
  // the same check on first use.
  function checkLink(p) {
    if (p.linked) return;
    if (!gl.getProgramParameter(p, gl.LINK_STATUS)) {
      if (gl.isContextLost()) return;
      const errors = (gl.getAttachedShaders(p) ?? []).map(s => gl.getShaderInfoLog(s));
      const broken = new Error(`${p.bloodName}: ${[gl.getProgramInfoLog(p), ...errors].filter(Boolean).join("\n")}`);
      fault(broken);
      throw broken;
    }
    p.linked = true;
  }

  const calls = {
    gl_generation: () => gl.isContextLost() ? 0 : generation,
    gl_program(np, nn, vp, vn, fp, fn) {
      const p = gl.createProgram();
      if (!p && gl.isContextLost()) return 0;
      if (!p) throw new Error("WebGL could not allocate a program.");
      p.bloodName = str(np, nn);
      for (const [kind, ptr, len] of [[gl.VERTEX_SHADER, vp, vn], [gl.FRAGMENT_SHADER, fp, fn]]) {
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
      const p = progs[activeProg = id];
      if (!p && gl.isContextLost()) return;
      checkLink(p);
      gl.useProgram(p);
    },
    gl_mat4(np, nn, mp, mn) { gl.uniformMatrix4fv(uloc(np, nn), false, f32v(mp, mn)); },
    gl_vec4(np, nn, x, y, z, w) { gl.uniform4f(uloc(np, nn), x, y, z, w); },
    gl_vec4v(np, nn, dp, dn) { gl.uniform4fv(uloc(np, nn), f32v(dp, dn)); },
    gl_int(np, nn, v) { gl.uniform1i(uloc(np, nn), v); },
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
      gl.activeTexture(gl.TEXTURE15);
      if (texs.has(slot) && slot !== 0) gl.deleteTexture(texs.get(slot));
      const t = gl.createTexture();
      gl.bindTexture(gl.TEXTURE_2D, t);
      gl.pixelStorei(gl.UNPACK_ALIGNMENT, 1);
      const bytes = u8v(pp, pn);
      const ifmt = data === 1 ? gl.RGBA8 : gl.SRGB8_ALPHA8;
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
      if (anisoExt && levels > 1 && data !== 2) gl.texParameterf(gl.TEXTURE_2D, anisoExt.TEXTURE_MAX_ANISOTROPY_EXT, maxAniso);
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
      // Resizing the drawing buffer can stall until several full-size
      // frames complete. Auto can present the lower-left viewport at
      // the same CSS size while the next smaller targets are in use.
      if (!automatic || !autoCanvas || canvas.width < w || canvas.height < h) {
        if (canvas.width !== w) canvas.width = w;
        if (canvas.height !== h) canvas.height = h;
      }
      outputWidth = w;
      outputHeight = h;
      autoCanvas = automatic;
      canvas.style.transform = canvas.width === w && canvas.height === h ? "" : `scale(${canvas.width/w},${canvas.height/h})`;
    },
    gl_quality: quality,
    gl_view: view,
    gl_study(dest, n) {
      if (n) u8v(dest, n).set(trial.inspection);
      return trial.inspection?.length ?? 0;
    },
    gl_pixels(x, y, w, h, p, n) {
      gl.readPixels(x, y, w, h, gl.RGBA, gl.UNSIGNED_BYTE, u8v(p, n*4));
    },
    gl_measured(p, n, pixels, count) {
      trial.measurement = { ...JSON.parse(str(p, n)), rgba: u8v(pixels, count*4).slice() };
    },
    gl_lighting_patch(dest, n) {
      if (n) u8v(dest, n).set(trial.lightingPatch);
      return trial.lightingPatch?.length ?? 0;
    },
    gl_patch_error(p, n) { trial.patchError = str(p, n); },
    gl_float_bits: () => fullFloat ? 32 : hasFloatColor ? 16 : 0,
    gl_allocated: kind => !!fbos[kind],
    gl_release: releaseTarget,
    gl_target(kind, w, h) {
      if (kind === 0) { gl.bindFramebuffer(gl.FRAMEBUFFER, null); return; }
      // A colour-only view lets a draw read the scene depth without a feedback loop.
      if (kind === 23) {
        const t = makeFbo(2, w, h);
        if (!t.overlay) {
          t.overlay = gl.createFramebuffer();
          if (!t.overlay && gl.isContextLost()) return;
          t.overlay.bloodTarget = kind;
          gl.bindFramebuffer(gl.FRAMEBUFFER, t.overlay);
          gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, t.tex, 0);
        } else gl.bindFramebuffer(gl.FRAMEBUFFER, t.overlay);
        return;
      }
      gl.bindFramebuffer(gl.FRAMEBUFFER, makeFbo(kind, w, h).fb);
    },
    gl_mipmap(unit = 0) { gl.activeTexture(gl.TEXTURE0 + unit); gl.generateMipmap(gl.TEXTURE_2D); },
    gl_bind_fbo_tex(unit, kind) {
      if (kind === 24) return bindTexture(unit, fbos[1].tex, casterDepth);
      if (kind === 6) return bindTexture(unit, fbos[2].depth);
      if (kind === 5) return bindTexture(unit, jointsTex);
      bindTexture(unit, fbos[kind]?.tex ?? texs.get(0));
    },
  };
  createResources();
  return { gl, calls, trial, fbos, progs, checkLink, createResources, restored, resized: () => { autoCanvas = false; } };
}
