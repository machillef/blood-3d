// WebGL2 bindings for `b3d_web.Gl`, shared by every game and by Bloodpose.
// Blood chooses what to draw and how targets and textures are allocated.
// This file only turns its calls into WebGL objects.
// It is a plain script without exports: the packer puts it before host.js and Bloodpose loads it by itself.
function graphics(canvas, { memory, quality, view = () => 0, fault }) {
  const gl = canvas.getContext("webgl2", { antialias: false, alpha: false, depth: false, preserveDrawingBuffer: false });
  if (!gl) return null;
  // Set for one draw by the host's inspection and relighting trials.
  const trial = { inspection: null, measurement: null, lightingPatch: null, patchError: "" };
  let activeProg = 0;
  const progs = [], locs = [], fbos = {}, texs = new Map(), vaosByBase = new Map();
  let outputWidth, outputHeight, autoCanvas;
  let vbo, ibo, attributes, emptyVao, motesVao, motesBuf, jointsTex, jointsCapacity, casterDepth;
  let maxSide, anisoExt, maxAniso, floatBits, generation = 0;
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

  function getVao(baseVertex) {
    let vao = vaosByBase.get(baseVertex);
    if (vao) return vao;
    vao = gl.createVertexArray();
    gl.bindVertexArray(vao);
    gl.bindBuffer(gl.ARRAY_BUFFER, vbo);
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, ibo);
    for (let i = 0, k = 0; i < attributes.length; i += 5, k++) {
      const width = attributes[i], type = attributes[i+1], mode = attributes[i+2];
      const stride = attributes[i+3], offset = attributes[i+4] + baseVertex * stride;
      gl.enableVertexAttribArray(k);
      if (mode === 2) gl.vertexAttribIPointer(k, width, type, stride, offset);
      else gl.vertexAttribPointer(k, width, type, mode === 1, stride, offset);
    }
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

  function attachment(point, format, levels, minFilter, magFilter, wrap, w, h, compareMode, compareFunc) {
    const t = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, t);
    gl.texStorage2D(gl.TEXTURE_2D, levels, format, w, h);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, minFilter);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, magFilter);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, wrap);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, wrap);
    if (compareMode !== 0) {
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_COMPARE_MODE, compareMode);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_COMPARE_FUNC, compareFunc);
    }
    gl.framebufferTexture2D(gl.FRAMEBUFFER, point, gl.TEXTURE_2D, t, 0);
    return t;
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
    vbo = ibo = motesVao = motesBuf = jointsTex = casterDepth = null;
    jointsCapacity = 0;
    maxSide = Math.min(gl.getParameter(gl.MAX_TEXTURE_SIZE), ...gl.getParameter(gl.MAX_VIEWPORT_DIMS));
    gl.getExtension("KHR_parallel_shader_compile");
    floatBits = gl.getExtension("EXT_color_buffer_float") ? 32 : gl.getExtension("EXT_color_buffer_half_float") ? 16 : 0;
    anisoExt = gl.getExtension("EXT_texture_filter_anisotropic");
    maxAniso = anisoExt ? gl.getParameter(anisoExt.MAX_TEXTURE_MAX_ANISOTROPY_EXT) : 0;
    emptyVao = gl.createVertexArray();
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
    gl_float_bits: () => floatBits,
    gl_max_aniso: () => maxAniso,
    gl_max_side: () => maxSide,
    gl_init_sampler(compareMode, minFilter, magFilter, wrapS, wrapT) {
      casterDepth = gl.createSampler();
      gl.samplerParameteri(casterDepth, gl.TEXTURE_COMPARE_MODE, compareMode);
      gl.samplerParameteri(casterDepth, gl.TEXTURE_MIN_FILTER, minFilter);
      gl.samplerParameteri(casterDepth, gl.TEXTURE_MAG_FILTER, magFilter);
      gl.samplerParameteri(casterDepth, gl.TEXTURE_WRAP_S, wrapS);
      gl.samplerParameteri(casterDepth, gl.TEXTURE_WRAP_T, wrapT);
    },
    gl_init_joints(format, minFilter, magFilter, wrapS, wrapT, ip, in_) {
      jointsTex = gl.createTexture();
      jointsCapacity = 1;
      gl.bindTexture(gl.TEXTURE_2D, jointsTex);
      gl.texImage2D(gl.TEXTURE_2D, 0, format, 3, 1, 0, gl.RGBA, gl.FLOAT, f32v(ip, in_));
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, minFilter);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, magFilter);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, wrapS);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, wrapT);
    },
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
    gl_upload_mesh(vp, vn, ip, in_, ap, an) {
      for (const vao of vaosByBase.values()) gl.deleteVertexArray(vao);
      vaosByBase.clear();
      if (!vbo) vbo = gl.createBuffer();
      if (!ibo) ibo = gl.createBuffer();
      gl.bindVertexArray(null);
      gl.bindBuffer(gl.ARRAY_BUFFER, vbo);
      attributes = u32v(ap, an).slice();
      gl.bufferData(gl.ARRAY_BUFFER, u32v(vp, vn), gl.STATIC_DRAW);
      gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, ibo);
      gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, u32v(ip, in_), gl.STATIC_DRAW);
    },
    gl_draw_elements(count, firstIndex, baseVertex, instances = 1) {
      gl.bindVertexArray(getVao(baseVertex));
      if (instances === 1) gl.drawElements(gl.TRIANGLES, count, gl.UNSIGNED_INT, firstIndex * 4);
      else gl.drawElementsInstanced(gl.TRIANGLES, count, gl.UNSIGNED_INT, firstIndex * 4, instances);
    },
    gl_has_texture: slot => texs.has(slot),
    gl_instances(dp, dn, columns, vertices, count) {
      if (!motesVao || motesVao.columns !== columns) {
        if (motesVao) gl.deleteVertexArray(motesVao);
        gl.bindVertexArray(motesVao = gl.createVertexArray());
        if (!motesVao && gl.isContextLost()) return;
        motesVao.columns = columns;
        gl.bindBuffer(gl.ARRAY_BUFFER, motesBuf ??= gl.createBuffer());
        for (let k = 0; k < columns; k++) {
          gl.enableVertexAttribArray(k);
          gl.vertexAttribPointer(k, 4, gl.FLOAT, false, columns * 16, k * 16);
          gl.vertexAttribDivisor(k, 1);
        }
      }
      gl.bindVertexArray(motesVao);
      gl.bindBuffer(gl.ARRAY_BUFFER, motesBuf);
      gl.bufferData(gl.ARRAY_BUFFER, f32v(dp, dn), gl.STREAM_DRAW);
      gl.drawArraysInstanced(gl.TRIANGLES, 0, vertices, count);
    },
    gl_drawArrays(mode, first, count) {
      gl.bindVertexArray(emptyVao);
      gl.drawArrays(mode, first, count);
    },
    gl_texture_upload(slot, internalFormat, w, h, levels, minFilter, magFilter, wrap, aniso, pp, pn) {
      gl.activeTexture(gl.TEXTURE15);
      if (texs.has(slot) && slot !== 0) gl.deleteTexture(texs.get(slot));
      const t = gl.createTexture();
      gl.bindTexture(gl.TEXTURE_2D, t);
      gl.pixelStorei(gl.UNPACK_ALIGNMENT, 1);
      const bytes = u8v(pp, pn);
      let off = 0, lw = w, lh = h;
      for (let lv = 0; lv < levels; lv++) {
        const sz = lw * lh * 4;
        gl.texImage2D(gl.TEXTURE_2D, lv, internalFormat, lw, lh, 0, gl.RGBA, gl.UNSIGNED_BYTE, bytes.subarray(off, off + sz));
        off += sz;
        lw = Math.max(1, lw >> 1);
        lh = Math.max(1, lh >> 1);
      }
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, minFilter);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, magFilter);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, wrap);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, wrap);
      if (aniso) gl.texParameterf(gl.TEXTURE_2D, anisoExt.TEXTURE_MAX_ANISOTROPY_EXT, aniso);
      texs.set(slot, t);
    },
    gl_bind_texture(unit, slot) {
      bindTexture(unit, texs.get(slot) ?? texs.get(0));
    },
    gl_reset_resources() {
      gl.activeTexture(gl.TEXTURE15);
      for (const [slot, t] of texs) {
        if (slot === 0) continue; // The default texture lives for the entire context.
        gl.deleteTexture(t);
        texs.delete(slot);
      }
    },
    gl_joints_upload(count, capacity, format, jp, jn) {
      gl.activeTexture(gl.TEXTURE15);
      gl.bindTexture(gl.TEXTURE_2D, jointsTex);
      if (capacity !== jointsCapacity || count > capacity) {
        jointsCapacity = capacity;
        gl.texImage2D(gl.TEXTURE_2D, 0, format, 3, capacity, 0, gl.RGBA, gl.FLOAT, null);
      }
      gl.texSubImage2D(gl.TEXTURE_2D, 0, 0, 0, 3, count, gl.RGBA, gl.FLOAT, f32v(jp, count * 12));
    },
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
    gl_allocated: kind => !!fbos[kind],
    gl_release: releaseTarget,
    gl_bind_cached(kind, w, h) {
      const t = fbos[kind];
      if (!t || t.w !== w || t.h !== h) return false;
      gl.bindFramebuffer(gl.FRAMEBUFFER, t.fb);
      return true;
    },
    gl_target_default() {
      gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    },
    gl_overlay(slot, shareColor) {
      const base = fbos[shareColor];
      if (!base.overlay) {
        base.overlay = gl.createFramebuffer();
        if (!base.overlay && gl.isContextLost()) return;
        base.overlay.bloodTarget = slot;
        gl.bindFramebuffer(gl.FRAMEBUFFER, base.overlay);
        gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, base.tex, 0);
      } else gl.bindFramebuffer(gl.FRAMEBUFFER, base.overlay);
    },
    gl_target_plan(slot, w, h, p, n, borrowDepth) {
      const [colorFormat, levels, minFilter, magFilter, wrap, compareMode, compareFunc, primaryPoint,
             depthFormat, depthFilter, depthPoint, depthWrap, borrowPoint] = u32v(p, n);
      const prev = fbos[slot];
      releaseTarget(slot);
      const fb = gl.createFramebuffer();
      // A context can be lost between two GL calls. Finish the current
      // Wasm invocation so Blood can release its frame state. Restoration
      // discards the entire generation, including any partial allocations.
      if (!fb && gl.isContextLost()) {
        gl.bindFramebuffer(gl.FRAMEBUFFER, null);
        return (fbos[slot] = { w, h, fb: null, tex: null, depth: null });
      }
      fb.bloodTarget = slot;
      gl.bindFramebuffer(gl.FRAMEBUFFER, fb);
      gl.activeTexture(gl.TEXTURE15);
      let tex, depth;
      if (colorFormat === 0) {
        tex = attachment(primaryPoint, depthFormat, levels, minFilter, magFilter, wrap, w, h, compareMode, compareFunc);
        gl.drawBuffers([gl.NONE]);
        gl.readBuffer(gl.NONE);
      } else {
        tex = attachment(primaryPoint, colorFormat, levels, minFilter, magFilter, wrap, w, h, compareMode, compareFunc);
        if (depthFormat !== 0) depth = attachment(depthPoint, depthFormat, 1, depthFilter, depthFilter, depthWrap, w, h, 0, 0);
        if (borrowDepth >= 0) {
          gl.framebufferTexture2D(gl.FRAMEBUFFER, borrowPoint, gl.TEXTURE_2D, fbos[borrowDepth].depth, 0);
        }
      }
      gl.bindTexture(gl.TEXTURE_2D, null);
      // Resizing an existing complete target down during Auto needs no GPU synchronization.
      const reduced = autoCanvas && prev && w <= prev.w && h <= prev.h;
      if (!reduced && gl.checkFramebufferStatus(gl.FRAMEBUFFER) !== gl.FRAMEBUFFER_COMPLETE && !gl.isContextLost()) {
        throw new Error(`Incomplete WebGL target ${slot} (${w} × ${h})`);
      }
      return (fbos[slot] = { fb, tex, depth, w, h });
    },
    gl_mipmap(unit = 0) { gl.activeTexture(gl.TEXTURE0 + unit); gl.generateMipmap(gl.TEXTURE_2D); },
    gl_bind_color: (unit, kind) => bindTexture(unit, fbos[kind]?.tex ?? texs.get(0)),
    gl_bind_depth: (unit, kind) => bindTexture(unit, fbos[kind].depth),
    gl_bind_raw: (unit, kind) => bindTexture(unit, fbos[kind].tex, casterDepth),
    gl_bind_joints: unit => bindTexture(unit, jointsTex),
  };
  createResources();
  return { gl, calls, trial, fbos, progs, checkLink, createResources, restored, resized: () => { autoCanvas = false; } };
}
