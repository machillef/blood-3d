// A thin renderer on wgpu-native. It owns buffers, textures and passes. What to draw, where, and in what light all comes
// from Blood. Every function returns 1, or 0 with a message for b3d_error.
#include "gpu.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

enum { SHADOW = 2048, LAMP_SHADOW = 512, GLOBALS = 672, SLOTS = 4096, DRAW = 7 };
#define STR(s) (WGPUStringView){s, WGPU_STRLEN}
#define HDR WGPUTextureFormat_RGBA16Float
#define DEPTH WGPUTextureFormat_Depth32Float

static WGPUInstance instance;
static WGPUSurface surface;
static WGPUAdapter adapter;
static WGPUDevice device;
static WGPUQueue queue;
static WGPUTextureFormat screen_format;
static WGPUBuffer globals, verts, indices, parts, joints;
static uint64_t parts_size, joints_size;
static WGPUTexture target;
static WGPUTextureView color, depth, hdr, sum, maps[2], tiles[SLOTS], lamp_maps, lamp_sides[48];
static uint32_t lamp_count;
static uint8_t lamp_empty[48];
static WGPUSampler smooth, compare;
static WGPUBindGroupLayout light_layout, scene_layout, paint_layout;
static WGPUBindGroup light_group, scene_group, plain_group, hdr_group, sum_group;
// The textures of one material: colour, normals, roughness and glow.
static struct { uint32_t slots[4]; WGPUBindGroup group; } *looks;
static uint32_t look_count;
static WGPURenderPipeline shadow_pipes[2], lamp_pipe, part_pipe, floor_pipe, sky_pipe, add_pipe, finish_pipe;
static uint32_t width, height, *draws, *draw_looks, draw_count, passes;
static char error[600];

static int fail(const char *what) {
  if (!error[0]) snprintf(error, sizeof error, "%s", what);
  return 0;
}
static void on_error(WGPUDevice const *d, WGPUErrorType type, WGPUStringView m, void *a, void *b) {
  if (!error[0]) snprintf(error, sizeof error, "%.*s", (int)m.length, m.data);
}
static void got_adapter(WGPURequestAdapterStatus s, WGPUAdapter a, WGPUStringView m, void *x, void *y) {
  adapter = a;
  if (!a) snprintf(error, sizeof error, "no Vulkan graphics card: %.*s", (int)m.length, m.data);
}
static void got_device(WGPURequestDeviceStatus s, WGPUDevice d, WGPUStringView m, void *x, void *y) {
  device = d;
  if (!d) snprintf(error, sizeof error, "%.*s", (int)m.length, m.data);
}

static WGPUBuffer buffer(uint64_t size, WGPUBufferUsage use) {
  return wgpuDeviceCreateBuffer(device, &(WGPUBufferDescriptor){.size = (size + 15) & ~15ull, .usage = use | WGPUBufferUsage_CopyDst});
}
static WGPUTexture layers(uint32_t w, uint32_t h, uint32_t n, WGPUTextureFormat f, uint32_t samples, uint32_t levels, WGPUTextureUsage use) {
  return wgpuDeviceCreateTexture(device, &(WGPUTextureDescriptor){.dimension = WGPUTextureDimension_2D, .size = {w, h, n}, .format = f, .mipLevelCount = levels, .sampleCount = samples, .usage = use});
}
static WGPUTexture texture(uint32_t w, uint32_t h, WGPUTextureFormat f, uint32_t samples, uint32_t levels, WGPUTextureUsage use) { return layers(w, h, 1, f, samples, levels, use); }
// The view keeps its texture alive.
static WGPUTextureView view_of(WGPUTexture t) {
  WGPUTextureView v = wgpuTextureCreateView(t, NULL);
  wgpuTextureRelease(t);
  return v;
}
static WGPUBindGroup paint_group(WGPUTextureView v, WGPUTextureView normals, WGPUTextureView rough, WGPUTextureView glow) {
  return wgpuDeviceCreateBindGroup(device, &(WGPUBindGroupDescriptor){.layout = paint_layout, .entryCount = 5, .entries = (WGPUBindGroupEntry[]){{.binding = 0, .textureView = v}, {.binding = 1, .sampler = smooth}, {.binding = 2, .textureView = normals}, {.binding = 3, .textureView = rough}, {.binding = 4, .textureView = glow}}});
}
static WGPUBindGroup tile_group(WGPUTextureView v) { return paint_group(v, tiles[0], tiles[0], tiles[0]); }
static uint32_t look_of(const uint32_t *slots) {
  for (uint32_t i = 0; i < look_count; i++)
    if (!memcmp(looks[i].slots, slots, 16)) return i;
  looks = realloc(looks, (look_count + 1) * sizeof *looks);
  memcpy(looks[look_count].slots, slots, 16);
  looks[look_count].group = paint_group(tiles[slots[0]], tiles[slots[1]], tiles[slots[2]], tiles[slots[3]]);
  return look_count++;
}

typedef struct { const char *vs, *fs; WGPUTextureFormat color, depth; uint32_t samples; int mesh, add, no_write, far_is_zero; WGPUPipelineLayout layout; } Pipe;
static WGPURenderPipeline pipeline(WGPUShaderModule module, Pipe p) {
  static const WGPUVertexAttribute attrs[] = {
      {.format = WGPUVertexFormat_Float32x3, .offset = 0, .shaderLocation = 0}, {.format = WGPUVertexFormat_Float32x3, .offset = 12, .shaderLocation = 1},
      {.format = WGPUVertexFormat_Float32x2, .offset = 24, .shaderLocation = 2}, {.format = WGPUVertexFormat_Unorm8x4, .offset = 32, .shaderLocation = 3},
      {.format = WGPUVertexFormat_Uint8x4, .offset = 36, .shaderLocation = 4},   {.format = WGPUVertexFormat_Unorm8x4, .offset = 40, .shaderLocation = 5},
      {.format = WGPUVertexFormat_Snorm8x4, .offset = 44, .shaderLocation = 6}};
  WGPUVertexBufferLayout layout = {.arrayStride = 48, .stepMode = WGPUVertexStepMode_Vertex, .attributeCount = 7, .attributes = attrs};
  WGPUBlendState blend = {.color = {WGPUBlendOperation_Add, WGPUBlendFactor_One, WGPUBlendFactor_One}, .alpha = {WGPUBlendOperation_Add, WGPUBlendFactor_One, WGPUBlendFactor_One}};
  WGPUColorTargetState ct = {.format = p.color, .writeMask = WGPUColorWriteMask_All, .blend = p.add ? &blend : NULL};
  WGPUFragmentState fs = {.module = module, .entryPoint = STR(p.fs), .targetCount = p.color ? 1 : 0, .targets = &ct};
  WGPUDepthStencilState ds = {.format = p.depth, .depthWriteEnabled = p.no_write ? WGPUOptionalBool_False : WGPUOptionalBool_True, .depthCompare = p.no_write ? WGPUCompareFunction_Always : p.far_is_zero ? WGPUCompareFunction_Greater : WGPUCompareFunction_Less};
  return wgpuDeviceCreateRenderPipeline(device, &(WGPURenderPipelineDescriptor){.layout = p.layout, .vertex = {.module = module, .entryPoint = STR(p.vs), .bufferCount = p.mesh, .buffers = &layout}, .primitive = {.topology = WGPUPrimitiveTopology_TriangleList}, .multisample = {.count = p.samples, .mask = ~0u}, .depthStencil = p.depth ? &ds : NULL, .fragment = &fs});
}

static int bind_scene(void) {
  if (light_group) wgpuBindGroupRelease(light_group), wgpuBindGroupRelease(scene_group);
  WGPUBindGroupEntry e[7] = {{.binding = 0, .buffer = globals, .size = GLOBALS}, {.binding = 1, .buffer = parts, .size = WGPU_WHOLE_SIZE}, {.binding = 2, .buffer = joints, .size = WGPU_WHOLE_SIZE}, {.binding = 3, .textureView = maps[0]}, {.binding = 4, .textureView = maps[1]}, {.binding = 5, .sampler = compare}, {.binding = 6, .textureView = lamp_maps}};
  light_group = wgpuDeviceCreateBindGroup(device, &(WGPUBindGroupDescriptor){.layout = light_layout, .entryCount = 3, .entries = e});
  scene_group = wgpuDeviceCreateBindGroup(device, &(WGPUBindGroupDescriptor){.layout = scene_layout, .entryCount = 7, .entries = e});
  return light_group && scene_group;
}
static int grow(WGPUBuffer *b, uint64_t *have, uint64_t need) {
  if (*b && *have >= need) return 0;
  if (*b) wgpuBufferRelease(*b);
  *have = need * 2 + 256;
  *b = buffer(*have, WGPUBufferUsage_Storage);
  return 1;
}

uint32_t b3d_error(char *out, size_t n) {
  size_t len = strlen(error);
  if (len > n) len = n;
  memcpy(out, error, len);
  error[0] = 0;
  return len;
}

uint32_t b3d_texture(uint32_t slot, uint32_t data, uint32_t w, uint32_t h, uint32_t levels, const uint8_t *px, size_t n);

// Writes the name of the card into `name` and returns its length. `window` draws to the window of window.c.
uint32_t b3d_open(uint32_t window, const char *wgsl, size_t len, char *name, size_t room) {
  static char card[200];
  if (!device) {
    instance = wgpuCreateInstance(NULL);
    if (window && !(surface = b3d_surface(instance))) return fail("no X11 display for a window");
    wgpuInstanceRequestAdapter(instance, &(WGPURequestAdapterOptions){.compatibleSurface = surface, .backendType = WGPUBackendType_Vulkan, .powerPreference = WGPUPowerPreference_HighPerformance, .forceFallbackAdapter = getenv("B3D_SOFTWARE") != NULL}, (WGPURequestAdapterCallbackInfo){.mode = WGPUCallbackMode_AllowSpontaneous, .callback = got_adapter});
    if (!adapter) return fail("no Vulkan graphics card");
    WGPUAdapterInfo info = {0};
    wgpuAdapterGetInfo(adapter, &info);
    snprintf(card, sizeof card, "%.*s", (int)info.device.length, info.device.data);
    wgpuAdapterInfoFreeMembers(info);
    wgpuAdapterRequestDevice(adapter, &(WGPUDeviceDescriptor){.uncapturedErrorCallbackInfo = {.callback = on_error}}, (WGPURequestDeviceCallbackInfo){.mode = WGPUCallbackMode_AllowSpontaneous, .callback = got_device});
    if (!device) return fail("the graphics card refused to start");
    queue = wgpuDeviceGetQueue(device);
    screen_format = surface ? WGPUTextureFormat_BGRA8Unorm : WGPUTextureFormat_RGBA8Unorm;

    smooth = wgpuDeviceCreateSampler(device, &(WGPUSamplerDescriptor){.addressModeU = WGPUAddressMode_Repeat, .addressModeV = WGPUAddressMode_Repeat, .magFilter = WGPUFilterMode_Linear, .minFilter = WGPUFilterMode_Linear, .mipmapFilter = WGPUMipmapFilterMode_Linear, .lodMaxClamp = 32, .maxAnisotropy = 8});
    compare = wgpuDeviceCreateSampler(device, &(WGPUSamplerDescriptor){.compare = WGPUCompareFunction_LessEqual, .magFilter = WGPUFilterMode_Linear, .minFilter = WGPUFilterMode_Linear, .lodMaxClamp = 32, .maxAnisotropy = 1});
    WGPUShaderStage both = WGPUShaderStage_Vertex | WGPUShaderStage_Fragment;
    WGPUBindGroupLayoutEntry e[7] = {{.binding = 0, .visibility = both, .buffer.type = WGPUBufferBindingType_Uniform}, {.binding = 1, .visibility = both, .buffer.type = WGPUBufferBindingType_ReadOnlyStorage}, {.binding = 2, .visibility = both, .buffer.type = WGPUBufferBindingType_ReadOnlyStorage}, {.binding = 3, .visibility = WGPUShaderStage_Fragment, .texture = {.sampleType = WGPUTextureSampleType_Depth, .viewDimension = WGPUTextureViewDimension_2D}}, {.binding = 4, .visibility = WGPUShaderStage_Fragment, .texture = {.sampleType = WGPUTextureSampleType_Depth, .viewDimension = WGPUTextureViewDimension_2D}}, {.binding = 5, .visibility = WGPUShaderStage_Fragment, .sampler.type = WGPUSamplerBindingType_Comparison}, {.binding = 6, .visibility = WGPUShaderStage_Fragment, .texture = {.sampleType = WGPUTextureSampleType_Depth, .viewDimension = WGPUTextureViewDimension_CubeArray}}};
    light_layout = wgpuDeviceCreateBindGroupLayout(device, &(WGPUBindGroupLayoutDescriptor){.entryCount = 3, .entries = e});
    scene_layout = wgpuDeviceCreateBindGroupLayout(device, &(WGPUBindGroupLayoutDescriptor){.entryCount = 7, .entries = e});
    WGPUBindGroupLayoutEntry t[5] = {{.binding = 0, .visibility = WGPUShaderStage_Fragment, .texture = {.sampleType = WGPUTextureSampleType_Float, .viewDimension = WGPUTextureViewDimension_2D}}, {.binding = 1, .visibility = WGPUShaderStage_Fragment, .sampler.type = WGPUSamplerBindingType_Filtering}};
    for (int i = 2; i < 5; i++) t[i] = t[0], t[i].binding = i;
    paint_layout = wgpuDeviceCreateBindGroupLayout(device, &(WGPUBindGroupLayoutDescriptor){.entryCount = 5, .entries = t});
    WGPUPipelineLayout lights = wgpuDeviceCreatePipelineLayout(device, &(WGPUPipelineLayoutDescriptor){.bindGroupLayoutCount = 2, .bindGroupLayouts = (WGPUBindGroupLayout[]){light_layout, paint_layout}});
    WGPUPipelineLayout scene = wgpuDeviceCreatePipelineLayout(device, &(WGPUPipelineLayoutDescriptor){.bindGroupLayoutCount = 2, .bindGroupLayouts = (WGPUBindGroupLayout[]){scene_layout, paint_layout}});

    WGPUShaderSourceWGSL source = {.chain.sType = WGPUSType_ShaderSourceWGSL, .code = {wgsl, len}};
    WGPUShaderModule m = wgpuDeviceCreateShaderModule(device, &(WGPUShaderModuleDescriptor){.nextInChain = &source.chain});
    if (error[0]) return 0;
    shadow_pipes[0] = pipeline(m, (Pipe){"sun_vs", "shadow_fs", 0, DEPTH, 1, 1, .layout = lights});
    shadow_pipes[1] = pipeline(m, (Pipe){"sky_vs", "shadow_fs", 0, DEPTH, 1, 1, .layout = lights});
    lamp_pipe = pipeline(m, (Pipe){"lamp_vs", "lamp_fs", 0, DEPTH, 1, 1, .far_is_zero = 1, .layout = lights});
    part_pipe = pipeline(m, (Pipe){"part_vs", "part_fs", HDR, DEPTH, 4, 1, .layout = scene});
    floor_pipe = pipeline(m, (Pipe){"floor_vs", "floor_fs", HDR, DEPTH, 4, .layout = scene});
    sky_pipe = pipeline(m, (Pipe){"screen_vs", "sky_fs", HDR, DEPTH, 4, .no_write = 1, .layout = scene});
    add_pipe = pipeline(m, (Pipe){"screen_vs", "add_fs", HDR, 0, 1, .add = 1, .layout = scene});
    finish_pipe = pipeline(m, (Pipe){"screen_vs", "finish_fs", screen_format, 0, 1, .layout = scene});
    if (error[0]) return 0;

    WGPUTextureUsage drawn = WGPUTextureUsage_RenderAttachment | WGPUTextureUsage_TextureBinding;
    for (int i = 0; i < 2; i++) maps[i] = view_of(texture(SHADOW, SHADOW, DEPTH, 1, 1, drawn));
    globals = buffer(GLOBALS, WGPUBufferUsage_Uniform);
    grow(&parts, &parts_size, 112);
    grow(&joints, &joints_size, 48);
    if (!b3d_texture(0, 0, 1, 1, 1, (uint8_t[]){255, 255, 255, 255}, 4)) return 0;
    plain_group = tile_group(tiles[0]);
  }
  size_t n = strlen(card) < room ? strlen(card) : room;
  memcpy(name, card, n);
  return error[0] ? 0 : n;
}

void b3d_forget(void) {
  if (verts) wgpuBufferRelease(verts), wgpuBufferRelease(indices);
  verts = indices = NULL;
  for (int i = 1; i < SLOTS; i++) {
    if (tiles[i]) wgpuTextureViewRelease(tiles[i]);
    tiles[i] = NULL;
  }
  while (look_count) wgpuBindGroupRelease(looks[--look_count].group);
}
uint32_t b3d_geometry(const uint32_t *v, size_t nv, const uint32_t *i, size_t ni) {
  verts = buffer(nv * 4, WGPUBufferUsage_Vertex);
  indices = buffer(ni * 4, WGPUBufferUsage_Index);
  wgpuQueueWriteBuffer(queue, verts, 0, v, nv * 4);
  wgpuQueueWriteBuffer(queue, indices, 0, i, ni * 4);
  return !error[0];
}

uint32_t b3d_texture(uint32_t slot, uint32_t data, uint32_t w, uint32_t h, uint32_t levels, const uint8_t *px, size_t n) {
  if (slot >= SLOTS) return fail("too many textures");
  WGPUTexture t = texture(w, h, data ? WGPUTextureFormat_RGBA8Unorm : WGPUTextureFormat_RGBA8UnormSrgb, 1, levels, WGPUTextureUsage_TextureBinding | WGPUTextureUsage_CopyDst);
  for (uint32_t l = 0; l < levels; l++) {
    size_t size = (size_t)w * h * 4;
    if (size > n) return fail("a texture has too few pixels");
    wgpuQueueWriteTexture(queue, &(WGPUTexelCopyTextureInfo){.texture = t, .mipLevel = l}, px, size, &(WGPUTexelCopyBufferLayout){.bytesPerRow = w * 4, .rowsPerImage = h}, &(WGPUExtent3D){w, h, 1});
    px += size, n -= size;
    w = w > 1 ? w / 2 : 1, h = h > 1 ? h / 2 : 1;
  }
  tiles[slot] = view_of(t);
  return !error[0];
}

static void resize(uint32_t w, uint32_t h) {
  if (w == width && h == height) return;
  if (color) {
    WGPUTextureView old[] = {color, depth, hdr, sum};
    for (int i = 0; i < 4; i++) wgpuTextureViewRelease(old[i]);
    wgpuBindGroupRelease(hdr_group), wgpuBindGroupRelease(sum_group);
    if (target) wgpuTextureRelease(target);
  }
  width = w, height = h;
  WGPUTextureUsage drawn = WGPUTextureUsage_RenderAttachment;
  color = view_of(texture(w, h, HDR, 4, 1, drawn));
  depth = view_of(texture(w, h, DEPTH, 4, 1, drawn));
  hdr = view_of(texture(w, h, HDR, 1, 1, drawn | WGPUTextureUsage_TextureBinding));
  sum = view_of(texture(w, h, HDR, 1, 1, drawn | WGPUTextureUsage_TextureBinding));
  hdr_group = tile_group(hdr), sum_group = tile_group(sum);
  if (surface)
    wgpuSurfaceConfigure(surface, &(WGPUSurfaceConfiguration){.device = device, .format = screen_format, .usage = drawn, .width = w, .height = h, .presentMode = WGPUPresentMode_Fifo, .alphaMode = WGPUCompositeAlphaMode_Auto});
  else
    target = texture(w, h, screen_format, 1, 1, drawn | WGPUTextureUsage_CopySrc);
}

// Six square depth pictures around each lamp. Without lamps a tiny one fills the place.
static int light_lamps(uint32_t n) {
  if (lamp_maps && lamp_count >= n) return 0;
  if (lamp_maps) wgpuTextureViewRelease(lamp_maps);
  for (uint32_t i = 0; i < lamp_count * 6; i++) wgpuTextureViewRelease(lamp_sides[i]);
  lamp_count = n;
  memset(lamp_empty, 0, sizeof lamp_empty);
  uint32_t many = n ? n * 6 : 6, size = n ? LAMP_SHADOW : 1;
  WGPUTexture t = layers(size, size, many, DEPTH, 1, 1, WGPUTextureUsage_RenderAttachment | WGPUTextureUsage_TextureBinding);
  for (uint32_t i = 0; i < n * 6; i++) lamp_sides[i] = wgpuTextureCreateView(t, &(WGPUTextureViewDescriptor){.format = DEPTH, .dimension = WGPUTextureViewDimension_2D, .mipLevelCount = 1, .baseArrayLayer = i, .arrayLayerCount = 1});
  lamp_maps = wgpuTextureCreateView(t, &(WGPUTextureViewDescriptor){.format = DEPTH, .dimension = WGPUTextureViewDimension_CubeArray, .mipLevelCount = 1, .arrayLayerCount = many});
  wgpuTextureRelease(t);
  return 1;
}

uint32_t b3d_begin(uint32_t w, uint32_t h, uint32_t lamps, const float *p, size_t np, const float *j, size_t nj, const uint32_t *d, size_t nd) {
  if (lamps > 8) return fail("too many lamps");
  // The shader gets the part and the side of a shadow cube in one number.
  if (nd / DRAW > 0xfffff) return fail("too many parts");
  resize(w, h);
  if (grow(&parts, &parts_size, np * 4) | grow(&joints, &joints_size, nj * 4) | light_lamps(lamps)) bind_scene();
  if (np) wgpuQueueWriteBuffer(queue, parts, 0, p, np * 4);
  if (nj) wgpuQueueWriteBuffer(queue, joints, 0, j, nj * 4);
  draws = realloc(draws, nd * 4 + 4);
  memcpy(draws, d, nd * 4);
  draw_count = nd / DRAW;
  draw_looks = realloc(draw_looks, draw_count * 4 + 4);
  for (uint32_t i = 0; i < draw_count; i++) draw_looks[i] = look_of(draws + i * DRAW + 3);
  passes = 0;
  return !error[0];
}

static WGPURenderPassEncoder pass(WGPUCommandEncoder enc, WGPUTextureView to, WGPUTextureView resolve, WGPUTextureView z, float far, int keep) {
  WGPURenderPassColorAttachment ca = {.view = to, .resolveTarget = resolve, .depthSlice = WGPU_DEPTH_SLICE_UNDEFINED, .loadOp = keep ? WGPULoadOp_Load : WGPULoadOp_Clear, .storeOp = resolve ? WGPUStoreOp_Discard : WGPUStoreOp_Store};
  WGPURenderPassDepthStencilAttachment da = {.view = z, .depthLoadOp = WGPULoadOp_Clear, .depthStoreOp = to ? WGPUStoreOp_Discard : WGPUStoreOp_Store, .depthClearValue = far};
  return wgpuCommandEncoderBeginRenderPass(enc, &(WGPURenderPassDescriptor){.colorAttachmentCount = to ? 1 : 0, .colorAttachments = &ca, .depthStencilAttachment = z ? &da : NULL});
}
static void end(WGPURenderPassEncoder p) { wgpuRenderPassEncoderEnd(p), wgpuRenderPassEncoderRelease(p); }
static void send(WGPUCommandEncoder enc) {
  WGPUCommandBuffer c = wgpuCommandEncoderFinish(enc, NULL);
  wgpuQueueSubmit(queue, 1, &c);
  wgpuCommandBufferRelease(c), wgpuCommandEncoderRelease(enc);
}
// Draws the parts in `only`, or all of them. `side` goes to the shader with each part.
static void draw_parts(WGPURenderPassEncoder p, WGPURenderPipeline pipe, WGPUBindGroup group, const uint32_t *only, uint32_t n, uint32_t side) {
  if (!n) return;
  wgpuRenderPassEncoderSetPipeline(p, pipe);
  wgpuRenderPassEncoderSetBindGroup(p, 0, group, 0, NULL);
  wgpuRenderPassEncoderSetVertexBuffer(p, 0, verts, 0, WGPU_WHOLE_SIZE);
  wgpuRenderPassEncoderSetIndexBuffer(p, indices, WGPUIndexFormat_Uint32, 0, WGPU_WHOLE_SIZE);
  uint32_t last = ~0u;
  for (uint32_t k = 0; k < n; k++) {
    uint32_t i = only ? only[k] : k, *d = draws + i * DRAW;
    if (draw_looks[i] != last) wgpuRenderPassEncoderSetBindGroup(p, 1, looks[last = draw_looks[i]].group, 0, NULL);
    wgpuRenderPassEncoderDrawIndexed(p, d[1], 1, d[0], d[2], side << 20 | i);
  }
}
static void draw_screen(WGPURenderPassEncoder p, WGPURenderPipeline pipe, WGPUBindGroup paint, uint32_t corners) {
  wgpuRenderPassEncoderSetPipeline(p, pipe);
  wgpuRenderPassEncoderSetBindGroup(p, 0, scene_group, 0, NULL);
  wgpuRenderPassEncoderSetBindGroup(p, 1, paint, 0, NULL);
  wgpuRenderPassEncoderDraw(p, corners, 1, 0, 0);
}

uint32_t b3d_shade(const float *g, size_t n, const uint32_t *casts, size_t nc) {
  if (n * 4 != GLOBALS) return fail("the shader expects other globals");
  wgpuQueueWriteBuffer(queue, globals, 0, g, GLOBALS);
  WGPUCommandEncoder enc = wgpuDeviceCreateCommandEncoder(device, NULL);
  for (int i = 0; i < 2; i++) {
    WGPURenderPassEncoder p = pass(enc, NULL, NULL, maps[i], 1, 0);
    draw_parts(p, shadow_pipes[i], light_group, NULL, draw_count, 0);
    end(p);
  }
  for (size_t i = 0; i < nc; i += 2 + casts[i + 1]) {
    // A side that is clear and stays clear needs no work.
    if (!casts[i + 1] && lamp_empty[casts[i]]) continue;
    lamp_empty[casts[i]] = !casts[i + 1];
    WGPURenderPassEncoder p = pass(enc, NULL, NULL, lamp_sides[casts[i]], 0, 0);
    draw_parts(p, lamp_pipe, light_group, casts + i + 2, casts[i + 1], casts[i]);
    end(p);
  }
  WGPURenderPassEncoder p = pass(enc, color, hdr, depth, 1, 0);
  draw_screen(p, sky_pipe, plain_group, 3);
  draw_parts(p, part_pipe, scene_group, NULL, draw_count, 0);
  draw_screen(p, floor_pipe, plain_group, 6);
  end(p);
  p = pass(enc, sum, NULL, NULL, 1, passes > 0);
  draw_screen(p, add_pipe, hdr_group, 3);
  end(p);
  send(enc);
  // Waiting now and then keeps the queue short, so other programs still get their turn.
  if (++passes % 16 == 0) wgpuDevicePoll(device, 1, NULL);
  return !error[0];
}

static void mapped(WGPUMapAsyncStatus s, WGPUStringView m, void *x, void *y) { *(int *)x = s == WGPUMapAsyncStatus_Success; }

uint32_t b3d_finish(uint8_t *out, size_t n) {
  WGPUSurfaceTexture current = {0};
  WGPUTexture to = target;
  if (surface) {
    wgpuSurfaceGetCurrentTexture(surface, &current);
    if (!current.texture) {
      // The window changed. Set the surface up again with the next frame.
      width = 0;
      return 1;
    }
    to = current.texture;
  } else if (n != (size_t)width * height * 4)
    return fail("the picture has another size than its buffer");
  WGPUTextureView v = wgpuTextureCreateView(to, NULL);
  WGPUCommandEncoder enc = wgpuDeviceCreateCommandEncoder(device, NULL);
  WGPURenderPassEncoder p = pass(enc, v, NULL, NULL, 1, 0);
  draw_screen(p, finish_pipe, sum_group, 3);
  end(p);
  wgpuTextureViewRelease(v);
  if (surface) {
    send(enc);
    wgpuSurfacePresent(surface);
    wgpuTextureRelease(to);
    wgpuDevicePoll(device, 0, NULL);
    return !error[0];
  }
  uint32_t row = (width * 4 + 255) & ~255u;
  uint64_t size = (uint64_t)row * height;
  WGPUBuffer read = wgpuDeviceCreateBuffer(device, &(WGPUBufferDescriptor){.size = size, .usage = WGPUBufferUsage_MapRead | WGPUBufferUsage_CopyDst});
  wgpuCommandEncoderCopyTextureToBuffer(enc, &(WGPUTexelCopyTextureInfo){.texture = to}, &(WGPUTexelCopyBufferInfo){.buffer = read, .layout = {.bytesPerRow = row, .rowsPerImage = height}}, &(WGPUExtent3D){width, height, 1});
  send(enc);
  int ok = 0;
  wgpuBufferMapAsync(read, WGPUMapMode_Read, 0, size, (WGPUBufferMapCallbackInfo){.mode = WGPUCallbackMode_AllowSpontaneous, .callback = mapped, .userdata1 = &ok});
  wgpuDevicePoll(device, 1, NULL);
  if (ok) {
    const uint8_t *px = wgpuBufferGetConstMappedRange(read, 0, size);
    for (uint32_t y = 0; y < height; y++) memcpy(out + (size_t)y * width * 4, px + (size_t)y * row, width * 4);
    wgpuBufferUnmap(read);
  }
  wgpuBufferRelease(read);
  return ok && !error[0] ? 1 : fail("the picture could not be read back");
}

void b3d_close(void) {
  if (!device) return;
  wgpuDevicePoll(device, 1, NULL);
  if (surface) wgpuSurfaceUnconfigure(surface), wgpuSurfaceRelease(surface);
  wgpuDeviceDestroy(device);
  device = NULL;
}
