// A thin renderer on wgpu-native. It owns buffers, textures and passes. What to draw, where, and in what light all comes
// from Blood. Every function returns 1, or 0 with a message for b3d_error.
#include "gpu.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

enum { SHADOW = 2048, LAMP_SHADOW = 512, GLOBALS = 2752, SLOTS = 4096, MAPS = 8, DRAW = MAPS + 5, HALVES = 7, SKY_SAMPLED = 63, PASS_COUNT = 90, ROOM = 134217728 };  // ROOM: the most bytes of a storage buffer that every card can bind
#define STR(s) (WGPUStringView){s, WGPU_STRLEN}
#define HDR WGPUTextureFormat_RGBA16Float
#define DEPTH WGPUTextureFormat_Depth32Float
#define CAMERA_DEPTH WGPUTextureFormat_Depth24PlusStencil8

static WGPUInstance instance;
static WGPUSurface surface;
static WGPUAdapter adapter;
static WGPUDevice device;
static WGPUQueue queue;
static WGPUTextureFormat screen_format;
static WGPUBuffer globals, verts, indices, parts, joints, still, moving;
static uint64_t parts_size, joints_size, moving_size;
static WGPUTexture target;
static WGPUTextureView color, depth, hdr, average, maps[2], tiles[SLOTS], swatches, halves[HALVES], lamp_maps, lamp_sides[48];
static uint32_t lamp_count;
static uint8_t lamp_empty[48];
static WGPUSampler smooth, compare;
static WGPUBindGroupLayout light_layout, scene_layout, paint_layout;
static WGPUBindGroup light_group, scene_group, plain_group, add_group, average_group, half_groups[HALVES], bloom_group;
// The textures of one material: colour, normals, roughness, glow, occlusion,
// clearcoat weight, clearcoat roughness and clearcoat normals.
static struct { uint32_t slots[MAPS]; WGPUBindGroup group; } *looks;
static uint32_t look_count;
static WGPURenderPipeline shadow_pipes[2], lamp_pipe, silhouette_pipe, floor_pipe, sky_pipe, finish_pipe, mirror_pipe, mirror_floor_pipe, bright_pipe, down_pipe, up_pipe;
static WGPUComputePipeline add_pipe;
static WGPURenderPipeline camera_pipes[4];  // solid_mode in frame.blood; zero keeps fragment discards
static WGPUShaderModule module;
typedef struct { WGPURenderPipeline pipe; WGPUBuffer rows; size_t room; uint32_t count; } Batch;
static Batch overlay, sprites;
static WGPUBuffer sprite_view;
static WGPUBindGroup sprite_group;
static WGPUColor sprite_clear;
static WGPUPipelineLayout scene;
static size_t draws_cap, draw_looks_cap;
static uint32_t width, height, *draws, *draw_looks, draw_count, passes, smooth_floor, silhouettes, blended;
enum { MARKED = 1, BLENDED = 2, PRIORITY_MARK = 4 };  // DEPTH_CLASS in frame.blood
static int rebind;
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
static WGPUBindGroup paint_group(WGPUTextureView v, WGPUTextureView second, const uint32_t *slots) {
  WGPUBindGroupEntry e[MAPS + 1] = {{.binding = 0, .textureView = v}, {.binding = 1, .sampler = smooth}, {.binding = 2, .textureView = second}};
  for (uint32_t i = 2; i < MAPS; i++) {
    e[i + 1].binding = i + 1;
    e[i + 1].textureView = tiles[slots ? slots[i] : 0];
  }
  return wgpuDeviceCreateBindGroup(device, &(WGPUBindGroupDescriptor){.layout = paint_layout, .entryCount = MAPS + 1, .entries = e});
}
static WGPUBindGroup tile_group(WGPUTextureView v) { return paint_group(v, tiles[0], NULL); }
static uint32_t look_of(const uint32_t *slots) {
  for (uint32_t i = 0; i < look_count; i++)
    if (!memcmp(looks[i].slots, slots, MAPS * 4)) return i;
  void *next = realloc(looks, (look_count + 1) * sizeof *looks);
  if (!next) return fail("out of memory");
  looks = next;
  memcpy(looks[look_count].slots, slots, MAPS * 4);
  looks[look_count].group = paint_group(tiles[slots[0]], tiles[slots[1]], slots);
  return look_count++;
}

typedef struct { const char *vs, *fs; WGPUTextureFormat color, depth; uint32_t samples; int mesh, add, no_write, far_is_zero, silhouette; WGPUPipelineLayout layout; WGPUCullMode cull; } Pipe;
static WGPURenderPipeline pipeline(Pipe p) {
  static const WGPUVertexAttribute attrs[] = {
      {.format = WGPUVertexFormat_Float32x3, .offset = 0, .shaderLocation = 0}, {.format = WGPUVertexFormat_Float32x3, .offset = 12, .shaderLocation = 1},
      {.format = WGPUVertexFormat_Float32x2, .offset = 24, .shaderLocation = 2}, {.format = WGPUVertexFormat_Unorm8x4, .offset = 32, .shaderLocation = 3},
      {.format = WGPUVertexFormat_Uint8x4, .offset = 36, .shaderLocation = 4},   {.format = WGPUVertexFormat_Unorm8x4, .offset = 40, .shaderLocation = 5},
      {.format = WGPUVertexFormat_Snorm8x4, .offset = 44, .shaderLocation = 6},   {.format = WGPUVertexFormat_Float32x2, .offset = 48, .shaderLocation = 7}};
  WGPUVertexBufferLayout layout = {.arrayStride = 56, .stepMode = WGPUVertexStepMode_Vertex, .attributeCount = 8, .attributes = attrs};
  WGPUBlendState blend = {.color = {WGPUBlendOperation_Add, WGPUBlendFactor_One, WGPUBlendFactor_One}, .alpha = {WGPUBlendOperation_Add, WGPUBlendFactor_One, WGPUBlendFactor_One}};
  WGPUColorTargetState ct = {.format = p.color, .writeMask = WGPUColorWriteMask_All, .blend = p.add ? &blend : NULL};
  WGPUFragmentState fs = {.module = module, .entryPoint = STR(p.fs), .targetCount = p.color ? 1 : 0, .targets = &ct};
  WGPUDepthStencilState ds = {.format = p.depth, .depthWriteEnabled = p.no_write ? WGPUOptionalBool_False : WGPUOptionalBool_True, .depthCompare = p.no_write ? WGPUCompareFunction_Always : p.far_is_zero ? WGPUCompareFunction_Greater : WGPUCompareFunction_Less};
  if (p.depth == CAMERA_DEPTH && !p.no_write) {
    ds.stencilWriteMask = ds.stencilReadMask = 255;
    ds.stencilFront = ds.stencilBack = (WGPUStencilFaceState){
        .compare = p.silhouette ? WGPUCompareFunction_Greater : WGPUCompareFunction_Always,
        .passOp = WGPUStencilOperation_Replace};
    if (p.silhouette) {
      ds.depthCompare = WGPUCompareFunction_Greater;
      ds.depthWriteEnabled = WGPUOptionalBool_False;
      blend.color = (WGPUBlendComponent){WGPUBlendOperation_Add, WGPUBlendFactor_SrcAlpha, WGPUBlendFactor_OneMinusSrcAlpha};
      blend.alpha = (WGPUBlendComponent){WGPUBlendOperation_Add, WGPUBlendFactor_Zero, WGPUBlendFactor_One};
      ct.blend = &blend;
    }
  }
  return wgpuDeviceCreateRenderPipeline(device, &(WGPURenderPipelineDescriptor){.layout = p.layout, .vertex = {.module = module, .entryPoint = STR(p.vs), .bufferCount = p.mesh, .buffers = &layout}, .primitive = {.topology = WGPUPrimitiveTopology_TriangleList, .cullMode = p.cull}, .multisample = {.count = p.samples, .mask = ~0u}, .depthStencil = p.depth ? &ds : NULL, .fragment = &fs});
}

static int bind_scene(void) {
  if (light_group) wgpuBindGroupRelease(light_group), wgpuBindGroupRelease(scene_group);
  WGPUBindGroupEntry e[10] = {{.binding = 0, .buffer = globals, .size = GLOBALS}, {.binding = 1, .buffer = parts, .size = WGPU_WHOLE_SIZE}, {.binding = 2, .buffer = joints, .size = WGPU_WHOLE_SIZE}, {.binding = 3, .textureView = maps[0]}, {.binding = 4, .textureView = maps[1]}, {.binding = 5, .sampler = compare}, {.binding = 6, .textureView = lamp_maps}, {.binding = 7, .buffer = still, .size = WGPU_WHOLE_SIZE}, {.binding = 8, .buffer = moving, .size = WGPU_WHOLE_SIZE}, {.binding = 9, .textureView = swatches}};
  light_group = wgpuDeviceCreateBindGroup(device, &(WGPUBindGroupDescriptor){.layout = light_layout, .entryCount = 3, .entries = e});
  scene_group = wgpuDeviceCreateBindGroup(device, &(WGPUBindGroupDescriptor){.layout = scene_layout, .entryCount = 10, .entries = e});
  return light_group && scene_group;
}
static int grow(WGPUBuffer *b, uint64_t *have, uint64_t need) {
  if (*b && *have >= need) return 0;
  if (*b) wgpuBufferRelease(*b);
  *have = need * 2 + 256 < ROOM ? need * 2 + 256 : ROOM;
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
void b3d_forget(void);
void b3d_close(void);

// Writes the name of the card into `name` and returns its length. With a display it draws to that X11 window.
uint32_t b3d_open(void *display, uint64_t window, const char *wgsl, size_t len, char *name, size_t room) {
  static char card[200];
  if (!device) {
    instance = wgpuCreateInstance(NULL);
    if (!instance) return fail("wgpu failed to start");
    if (display) {
      WGPUSurfaceSourceXlibWindow x = {.chain.sType = WGPUSType_SurfaceSourceXlibWindow, .display = display, .window = window};
      if (!(surface = wgpuInstanceCreateSurface(instance, &(WGPUSurfaceDescriptor){.nextInChain = &x.chain}))) { b3d_close(); return fail("cannot draw into this window"); }
    }
    wgpuInstanceRequestAdapter(instance, &(WGPURequestAdapterOptions){.compatibleSurface = surface, .backendType = WGPUBackendType_Vulkan, .powerPreference = WGPUPowerPreference_HighPerformance, .forceFallbackAdapter = getenv("B3D_SOFTWARE") != NULL}, (WGPURequestAdapterCallbackInfo){.mode = WGPUCallbackMode_AllowSpontaneous, .callback = got_adapter});
    if (!adapter) { b3d_close(); return fail("no Vulkan graphics card"); }
    WGPUAdapterInfo info = {0};
    wgpuAdapterGetInfo(adapter, &info);
    snprintf(card, sizeof card, "%.*s", (int)info.device.length, info.device.data);
    wgpuAdapterInfoFreeMembers(info);
    wgpuAdapterRequestDevice(adapter, &(WGPUDeviceDescriptor){.uncapturedErrorCallbackInfo = {.callback = on_error}}, (WGPURequestDeviceCallbackInfo){.mode = WGPUCallbackMode_AllowSpontaneous, .callback = got_device});
    if (!device) { b3d_close(); return fail("the graphics card refused to start"); }
    queue = wgpuDeviceGetQueue(device);
    screen_format = surface ? WGPUTextureFormat_BGRA8Unorm : WGPUTextureFormat_RGBA8Unorm;
  }
  // A screen-only game can start without building any 3D pipelines or shadow maps.
  if (len && !module) {
    smooth = wgpuDeviceCreateSampler(device, &(WGPUSamplerDescriptor){.addressModeU = WGPUAddressMode_Repeat, .addressModeV = WGPUAddressMode_Repeat, .magFilter = WGPUFilterMode_Linear, .minFilter = WGPUFilterMode_Linear, .mipmapFilter = WGPUMipmapFilterMode_Linear, .lodMaxClamp = 32, .maxAnisotropy = 8});
    compare = wgpuDeviceCreateSampler(device, &(WGPUSamplerDescriptor){.compare = WGPUCompareFunction_LessEqual, .magFilter = WGPUFilterMode_Linear, .minFilter = WGPUFilterMode_Linear, .lodMaxClamp = 32, .maxAnisotropy = 1});
    WGPUShaderStage both = WGPUShaderStage_Vertex | WGPUShaderStage_Fragment;
    WGPUBindGroupLayoutEntry e[10] = {{.binding = 0, .visibility = both, .buffer.type = WGPUBufferBindingType_Uniform}, {.binding = 1, .visibility = both, .buffer.type = WGPUBufferBindingType_ReadOnlyStorage}, {.binding = 2, .visibility = both, .buffer.type = WGPUBufferBindingType_ReadOnlyStorage}, {.binding = 3, .visibility = WGPUShaderStage_Fragment, .texture = {.sampleType = WGPUTextureSampleType_Depth, .viewDimension = WGPUTextureViewDimension_2D}}, {.binding = 4, .visibility = WGPUShaderStage_Fragment, .texture = {.sampleType = WGPUTextureSampleType_Depth, .viewDimension = WGPUTextureViewDimension_2D}}, {.binding = 5, .visibility = WGPUShaderStage_Fragment, .sampler.type = WGPUSamplerBindingType_Comparison}, {.binding = 6, .visibility = WGPUShaderStage_Fragment, .texture = {.sampleType = WGPUTextureSampleType_Depth, .viewDimension = WGPUTextureViewDimension_CubeArray}}, {.binding = 7, .visibility = WGPUShaderStage_Fragment, .buffer.type = WGPUBufferBindingType_ReadOnlyStorage}, {.binding = 8, .visibility = WGPUShaderStage_Fragment, .buffer.type = WGPUBufferBindingType_ReadOnlyStorage}, {.binding = 9, .visibility = WGPUShaderStage_Fragment, .texture = {.sampleType = WGPUTextureSampleType_Float, .viewDimension = WGPUTextureViewDimension_2DArray}}};
    light_layout = wgpuDeviceCreateBindGroupLayout(device, &(WGPUBindGroupLayoutDescriptor){.entryCount = 3, .entries = e});
    scene_layout = wgpuDeviceCreateBindGroupLayout(device, &(WGPUBindGroupLayoutDescriptor){.entryCount = 10, .entries = e});
    WGPUBindGroupLayoutEntry t[MAPS + 1] = {{.binding = 0, .visibility = WGPUShaderStage_Fragment, .texture = {.sampleType = WGPUTextureSampleType_Float, .viewDimension = WGPUTextureViewDimension_2D}}, {.binding = 1, .visibility = WGPUShaderStage_Fragment, .sampler.type = WGPUSamplerBindingType_Filtering}};
    for (int i = 2; i <= MAPS; i++) t[i] = t[0], t[i].binding = i;
    paint_layout = wgpuDeviceCreateBindGroupLayout(device, &(WGPUBindGroupLayoutDescriptor){.entryCount = MAPS + 1, .entries = t});
    WGPUPipelineLayout lights = wgpuDeviceCreatePipelineLayout(device, &(WGPUPipelineLayoutDescriptor){.bindGroupLayoutCount = 2, .bindGroupLayouts = (WGPUBindGroupLayout[]){light_layout, paint_layout}});
    scene = wgpuDeviceCreatePipelineLayout(device, &(WGPUPipelineLayoutDescriptor){.bindGroupLayoutCount = 2, .bindGroupLayouts = (WGPUBindGroupLayout[]){scene_layout, paint_layout}});

    WGPUShaderSourceWGSL source = {.chain.sType = WGPUSType_ShaderSourceWGSL, .code = {wgsl, len}};
    module = wgpuDeviceCreateShaderModule(device, &(WGPUShaderModuleDescriptor){.nextInChain = &source.chain});
    if (error[0]) { wgpuPipelineLayoutRelease(lights); b3d_close(); return 0; }
    shadow_pipes[0] = pipeline((Pipe){"sun_vs", "shadow_fs", 0, DEPTH, 1, 1, .layout = lights});
    shadow_pipes[1] = pipeline((Pipe){"sky_vs", "shadow_fs", 0, DEPTH, 1, 1, .layout = lights});
    lamp_pipe = pipeline((Pipe){"lamp_vs", "lamp_fs", 0, DEPTH, 1, 1, .far_is_zero = 1, .layout = lights});
    wgpuPipelineLayoutRelease(lights);
    floor_pipe = pipeline((Pipe){"floor_vs", "floor_fs", HDR, CAMERA_DEPTH, 4, .layout = scene});
    sky_pipe = pipeline((Pipe){"screen_vs", "sky_fs", HDR, CAMERA_DEPTH, 4, .no_write = 1, .layout = scene});
    finish_pipe = pipeline((Pipe){"screen_vs", "finish_fs", screen_format, 0, 1, .layout = scene});
    bright_pipe = pipeline((Pipe){"screen_vs", "bright_fs", HDR, 0, 1, .layout = scene});
    down_pipe = pipeline((Pipe){"screen_vs", "down_fs", HDR, 0, 1, .layout = scene});
    up_pipe = pipeline((Pipe){"screen_vs", "up_fs", HDR, 0, 1, .add = 1, .layout = scene});
    if (error[0]) { b3d_close(); return 0; }

    WGPUTextureUsage drawn = WGPUTextureUsage_RenderAttachment | WGPUTextureUsage_TextureBinding;
    for (int i = 0; i < 2; i++) maps[i] = view_of(texture(SHADOW, SHADOW, DEPTH, 1, 1, drawn));
    globals = buffer(GLOBALS, WGPUBufferUsage_Uniform);
    grow(&parts, &parts_size, 224);
    grow(&moving, &moving_size, 32);
    grow(&joints, &joints_size, 48);
    if (!b3d_texture(0, 0, 1, 1, 1, (uint8_t[]){255, 255, 255, 255}, 4)) { b3d_close(); return 0; }
    plain_group = tile_group(tiles[0]);
    b3d_forget();
    if (error[0]) { b3d_close(); return 0; }
  }
  size_t n = strlen(card) < room ? strlen(card) : room;
  memcpy(name, card, n);
  return error[0] ? 0 : n;
}

uint32_t b3d_weave(const uint32_t *words, size_t n, uint32_t size, const uint8_t *px, size_t np) {
  if (still) wgpuBufferRelease(still), wgpuTextureViewRelease(swatches);
  still = buffer(n * 4, WGPUBufferUsage_Storage);
  wgpuQueueWriteBuffer(queue, still, 0, words, n * 4);
  uint32_t many = np / ((size_t)size * size * 4);
  WGPUTexture t = layers(size, size, many, WGPUTextureFormat_RGBA8UnormSrgb, 1, 1, WGPUTextureUsage_TextureBinding | WGPUTextureUsage_CopyDst);
  wgpuQueueWriteTexture(queue, &(WGPUTexelCopyTextureInfo){.texture = t}, px, np, &(WGPUTexelCopyBufferLayout){.bytesPerRow = size * 4, .rowsPerImage = size}, &(WGPUExtent3D){size, size, many});
  swatches = wgpuTextureCreateView(t, &(WGPUTextureViewDescriptor){.format = WGPUTextureFormat_RGBA8UnormSrgb, .dimension = WGPUTextureViewDimension_2DArray, .mipLevelCount = 1, .arrayLayerCount = many});
  wgpuTextureRelease(t);
  rebind = 1;
  // Without room on the card, tiny ones take the place, so that other pictures still work.
  if (error[0] && n > 4) b3d_weave((uint32_t[4]){0}, 4, 1, (uint8_t[]){255, 255, 255, 255}, 4);
  return !error[0];
}
void b3d_forget(void) {
  // Tiny ones fill the place of what rays meet.
  b3d_weave((uint32_t[4]){0}, 4, 1, (uint8_t[]){255, 255, 255, 255}, 4);
  if (verts) wgpuBufferRelease(verts), wgpuBufferRelease(indices);
  verts = indices = NULL;
  for (int i = 1; i < SLOTS; i++) {
    if (tiles[i]) wgpuTextureViewRelease(tiles[i]);
    tiles[i] = NULL;
  }
  while (look_count) wgpuBindGroupRelease(looks[--look_count].group);
}
uint32_t b3d_geometry(const uint32_t *v, size_t nv, const uint32_t *i, size_t ni) {
  if (verts) wgpuBufferRelease(verts), wgpuBufferRelease(indices);
  verts = buffer(nv * 4, WGPUBufferUsage_Vertex);
  indices = buffer(ni * 4, WGPUBufferUsage_Index);
  wgpuQueueWriteBuffer(queue, verts, 0, v, nv * 4);
  wgpuQueueWriteBuffer(queue, indices, 0, i, ni * 4);
  return !error[0];
}

uint32_t b3d_texture(uint32_t slot, uint32_t data, uint32_t w, uint32_t h, uint32_t levels, const uint8_t *px, size_t n) {
  if (slot >= SLOTS) return fail("too many textures");
  if (!w || !h || !levels) return fail("a texture has zero size");
  size_t need = 0;
  for (uint32_t l = 0, lw = w, lh = h; l < levels; l++) {
    size_t size = (size_t)lw * lh * 4;
    if (size > n - need) return fail("a texture has too few pixels");
    need += size;
    lw = lw > 1 ? lw / 2 : 1, lh = lh > 1 ? lh / 2 : 1;
  }
  WGPUTexture t = texture(w, h, data == 1 ? WGPUTextureFormat_RGBA8Unorm : WGPUTextureFormat_RGBA8UnormSrgb, 1, levels, WGPUTextureUsage_TextureBinding | WGPUTextureUsage_CopyDst);
  for (uint32_t l = 0; l < levels; l++) {
    size_t size = (size_t)w * h * 4;
    wgpuQueueWriteTexture(queue, &(WGPUTexelCopyTextureInfo){.texture = t, .mipLevel = l}, px, size, &(WGPUTexelCopyBufferLayout){.bytesPerRow = w * 4, .rowsPerImage = h}, &(WGPUExtent3D){w, h, 1});
    px += size;
    w = w > 1 ? w / 2 : 1, h = h > 1 ? h / 2 : 1;
  }
  if (tiles[slot]) wgpuTextureViewRelease(tiles[slot]);
  tiles[slot] = view_of(t);
  return !error[0];
}

static void resize(uint32_t w, uint32_t h, int with_scene) {
  WGPUTextureUsage drawn = WGPUTextureUsage_RenderAttachment;
  if (w != width || h != height) {
    width = w, height = h;
    if (surface)
      wgpuSurfaceConfigure(surface, &(WGPUSurfaceConfiguration){.device = device, .format = screen_format, .usage = drawn, .width = w, .height = h, .presentMode = WGPUPresentMode_Fifo, .alphaMode = WGPUCompositeAlphaMode_Auto});
    else {
      if (target) wgpuTextureRelease(target);
      target = texture(w, h, screen_format, 1, 1, drawn | WGPUTextureUsage_CopySrc);
    }
  } else if (!with_scene || color) return;
  if (color) {
    wgpuTextureViewRelease(color), wgpuTextureViewRelease(depth), wgpuTextureViewRelease(average);
    wgpuBindGroupRelease(average_group);
    if (add_group) wgpuBindGroupRelease(add_group), wgpuTextureViewRelease(hdr);
    color = depth = hdr = average = NULL;
    add_group = average_group = NULL;
    if (bloom_group) wgpuBindGroupRelease(bloom_group);
    bloom_group = NULL;
    for (int i = 0; i < HALVES; i++) {
      if (halves[i]) wgpuTextureViewRelease(halves[i]), wgpuBindGroupRelease(half_groups[i]);
      halves[i] = NULL;
    }
  }
  if (!with_scene) return;
  color = view_of(texture(w, h, HDR, 4, 1, drawn));
  depth = view_of(texture(w, h, CAMERA_DEPTH, 4, 1, drawn));
  average = view_of(texture(w, h, HDR, 1, 1, drawn | WGPUTextureUsage_TextureBinding | WGPUTextureUsage_StorageBinding));
  average_group = tile_group(average);
}

// Only multi-pass pictures need running sums. Splitting RG and B keeps
// each binding within 128 MiB even for the largest 4096 x 4096 picture.
static int bind_sums(void) {
  uint64_t bytes = (uint64_t)width * height * sizeof(float);
  if (bytes * 2 > ROOM) return fail("too many pixels for multi-pass rendering");
  // Storage writes in fragment shaders are optional on Vulkan adapters.
  if (!add_pipe) {
    add_pipe = wgpuDeviceCreateComputePipeline(device, &(WGPUComputePipelineDescriptor){
        .compute = {.module = module, .entryPoint = STR("add_sample")}});
    if (!add_pipe || error[0]) {
      if (add_pipe) wgpuComputePipelineRelease(add_pipe);
      add_pipe = NULL;
      return fail("cannot start multi-pass pipeline");
    }
  }
  hdr = view_of(texture(width, height, HDR, 1, 1, WGPUTextureUsage_RenderAttachment | WGPUTextureUsage_TextureBinding));
  WGPUBuffer rg = buffer(bytes * 2, WGPUBufferUsage_Storage), blue = buffer(bytes, WGPUBufferUsage_Storage);
  WGPUBindGroupLayout layout = wgpuComputePipelineGetBindGroupLayout(add_pipe, 0);
  WGPUBindGroupEntry e[] = {{.binding = 0, .buffer = globals, .size = GLOBALS},
      {.binding = 10, .textureView = hdr}, {.binding = 11, .textureView = average},
      {.binding = 12, .buffer = rg, .size = WGPU_WHOLE_SIZE}, {.binding = 13, .buffer = blue, .size = WGPU_WHOLE_SIZE}};
  add_group = wgpuDeviceCreateBindGroup(device, &(WGPUBindGroupDescriptor){.layout = layout, .entryCount = 5, .entries = e});
  wgpuBindGroupLayoutRelease(layout);
  wgpuBufferRelease(rg), wgpuBufferRelease(blue);
  if (add_group && !error[0]) return 1;
  if (add_group) wgpuBindGroupRelease(add_group);
  wgpuTextureViewRelease(hdr);
  add_group = NULL, hdr = NULL;
  return fail("cannot allocate multi-pass buffers");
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

// b3d_begin bounds both counts by the shader's part limit before growing.
static int reserve_draw_words(uint32_t **words, size_t *capacity, size_t need) {
  if (need <= *capacity) return 1;
  size_t cap = *capacity ? *capacity * 2 : 256;
  if (cap < need) cap = need;
  uint32_t *next = realloc(*words, cap * sizeof *next);
  if (!next) return 0;
  *words = next;
  *capacity = cap;
  return 1;
}

uint32_t b3d_begin(uint32_t w, uint32_t h, uint32_t lamps, uint32_t floor, const float *p, size_t np, const float *j, size_t nj, const uint32_t *d, size_t nd, const uint32_t *tree, size_t nt) {
  if (!w || !h) return fail("picture size must be at least 1x1");
  if (lamps > 8) return fail("too many lamps");
  // The shader gets the part and the side of a shadow cube in one number.
  if (nd / DRAW > 0xfffff) return fail("too many parts");
  if (np * 4 > ROOM || nj * 4 > ROOM || nt * 4 > ROOM) return fail("the scene is too large for the graphics card");
  resize(w, h, 1);
  if (grow(&parts, &parts_size, np * 4) | grow(&joints, &joints_size, nj * 4) | grow(&moving, &moving_size, nt * 4) | light_lamps(lamps) | rebind) bind_scene();
  rebind = 0;
  if (error[0]) {
    // The card had no room. The next picture must not meet the broken buffers.
    wgpuBufferRelease(parts), wgpuBufferRelease(joints), wgpuBufferRelease(moving);
    parts = joints = moving = NULL;
    return 0;
  }
  if (nt) wgpuQueueWriteBuffer(queue, moving, 0, tree, nt * 4);
  // Made when first needed, since they take the driver a while.
  if (nt && !mirror_pipe) {
    mirror_pipe = pipeline((Pipe){"part_vs", "mirror_fs", HDR, CAMERA_DEPTH, 4, 1, .layout = scene});
    mirror_floor_pipe = pipeline((Pipe){"floor_vs", "mirror_floor_fs", HDR, CAMERA_DEPTH, 4, .layout = scene});
  }
  smooth_floor = floor;
  if (np) wgpuQueueWriteBuffer(queue, parts, 0, p, np * 4);
  if (nj) wgpuQueueWriteBuffer(queue, joints, 0, j, nj * 4);
  if (!reserve_draw_words(&draws, &draws_cap, nd) ||
      !reserve_draw_words(&draw_looks, &draw_looks_cap, nd / DRAW)) return fail("out of memory");
  if (nd) memcpy(draws, d, nd * sizeof *draws);
  draw_count = nd / DRAW;
  silhouettes = blended = 0;
  for (uint32_t i = 0; i < draw_count; i++) {
    draw_looks[i] = look_of(draws + i * DRAW + 3);
    uint32_t mode = draws[i * DRAW + DRAW - 2] >> 1;
    if (mode > 3) return fail("unknown camera pipeline");
    if (!camera_pipes[mode]) {
      WGPUCullMode cull = mode == 2 ? WGPUCullMode_Back : mode == 3 ? WGPUCullMode_Front : WGPUCullMode_None;
      camera_pipes[mode] = pipeline((Pipe){"part_vs", mode ? "solid_fs" : "part_fs", HDR, CAMERA_DEPTH, 4, 1, .layout = scene, .cull = cull});
      if (!camera_pipes[mode] || error[0]) return fail("cannot start camera pipeline");
    }
    silhouettes |= draws[i * DRAW + DRAW - 1] & (MARKED | PRIORITY_MARK);
    blended |= draws[i * DRAW + DRAW - 1] == BLENDED;
  }
  if (silhouettes && !silhouette_pipe)
    silhouette_pipe = pipeline((Pipe){"part_vs", "silhouette_fs", HDR, CAMERA_DEPTH, 4, 1, .silhouette = 1, .layout = scene});
  passes = 0;
  return !error[0];
}

static WGPURenderPassEncoder pass(WGPUCommandEncoder enc, WGPUTextureView to, WGPUTextureView resolve, WGPUTextureView z, float far, int keep) {
  WGPURenderPassColorAttachment ca = {.view = to, .resolveTarget = resolve, .depthSlice = WGPU_DEPTH_SLICE_UNDEFINED, .loadOp = keep ? WGPULoadOp_Load : WGPULoadOp_Clear, .storeOp = resolve ? WGPUStoreOp_Discard : WGPUStoreOp_Store};
  WGPURenderPassDepthStencilAttachment da = {.view = z, .depthLoadOp = WGPULoadOp_Clear, .depthStoreOp = to ? WGPUStoreOp_Discard : WGPUStoreOp_Store, .depthClearValue = far};
  if (z && z == depth) da.stencilLoadOp = WGPULoadOp_Clear, da.stencilStoreOp = WGPUStoreOp_Discard;
  return wgpuCommandEncoderBeginRenderPass(enc, &(WGPURenderPassDescriptor){.colorAttachmentCount = to ? 1 : 0, .colorAttachments = &ca, .depthStencilAttachment = z ? &da : NULL});
}
static void end(WGPURenderPassEncoder p) { wgpuRenderPassEncoderEnd(p), wgpuRenderPassEncoderRelease(p); }
static void send(WGPUCommandEncoder enc) {
  WGPUCommandBuffer c = wgpuCommandEncoderFinish(enc, NULL);
  wgpuQueueSubmit(queue, 1, &c);
  wgpuCommandBufferRelease(c), wgpuCommandEncoderRelease(enc);
}
// Draws the parts in `only`, or all of them, or those that do mirror the scene or do not. `side` goes to the shader with each part.
// A null pipe selects the camera pipeline of each draw in submission order.
enum { DULL, MIRROR, ALL, SILHOUETTE, AFTER = 4, PRIORITY_SILHOUETTE = 8 };
static void draw_parts(WGPURenderPassEncoder p, WGPURenderPipeline pipe, WGPUBindGroup group, const uint32_t *only, uint32_t n, uint32_t side, uint32_t which) {
  if (!n) return;
  if (pipe) wgpuRenderPassEncoderSetPipeline(p, pipe);
  wgpuRenderPassEncoderSetBindGroup(p, 0, group, 0, NULL);
  wgpuRenderPassEncoderSetVertexBuffer(p, 0, verts, 0, WGPU_WHOLE_SIZE);
  wgpuRenderPassEncoderSetIndexBuffer(p, indices, WGPUIndexFormat_Uint32, 0, WGPU_WHOLE_SIZE);
  uint32_t last = ~0u, ref = ~0u, which_light = which & ~AFTER;
  uint32_t mark = which == SILHOUETTE ? MARKED : which == PRIORITY_SILHOUETTE ? PRIORITY_MARK : 0;
  if (mark) wgpuRenderPassEncoderSetStencilReference(p, mark);
  WGPURenderPipeline current = pipe;
  for (uint32_t k = 0; k < n; k++) {
    uint32_t i = only ? only[k] : k, *d = draws + i * DRAW;
    if (which_light < ALL && (d[DRAW - 2] & 1) != which_light) continue;
    if (mark) {
      if (d[DRAW - 1] != mark) continue;
    } else if (silhouettes && group == scene_group) {
      if ((d[DRAW - 1] == BLENDED) != !!(which & AFTER)) continue;
      if (!(which & AFTER) && ref != d[DRAW - 1]) wgpuRenderPassEncoderSetStencilReference(p, ref = d[DRAW - 1]);
    }
    // Keep draw order and stencil ownership, even for coplanar parts.
    if (!pipe && current != camera_pipes[d[DRAW - 2] >> 1])
      wgpuRenderPassEncoderSetPipeline(p, current = camera_pipes[d[DRAW - 2] >> 1]);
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

uint32_t b3d_shade(uint32_t rays, const float *g, size_t n, const uint32_t *camera, size_t seen,
                   const uint32_t *sun, size_t lit, const uint32_t *casts, size_t nc) {
  if (n * 4 != GLOBALS) return fail("the shader expects other globals");
  int many = g[PASS_COUNT] > 1;
  if (many && !add_group && !bind_sums()) return 0;
  wgpuQueueWriteBuffer(queue, globals, 0, g, GLOBALS);
  WGPUCommandEncoder enc = wgpuDeviceCreateCommandEncoder(device, NULL);
  // A picture of one pass takes the average light of the sky and reads no shadows from it.
  for (int i = 0; i < (g[SKY_SAMPLED] > 0 ? 2 : 1); i++) {
    WGPURenderPassEncoder p = pass(enc, NULL, NULL, maps[i], 1, 0);
    // The sky projection encloses the entire scene.
    draw_parts(p, shadow_pipes[i], light_group, i ? NULL : sun, i ? draw_count : lit, 0, ALL);
    end(p);
  }
  for (size_t i = 0; i < nc; i += 2 + casts[i + 1]) {
    // A side that is clear and stays clear needs no work.
    if (!casts[i + 1] && lamp_empty[casts[i]]) continue;
    lamp_empty[casts[i]] = !casts[i + 1];
    WGPURenderPassEncoder p = pass(enc, NULL, NULL, lamp_sides[casts[i]], 0, 0);
    draw_parts(p, lamp_pipe, light_group, casts + i + 2, casts[i + 1], casts[i], ALL);
    end(p);
  }
  WGPURenderPassEncoder p = pass(enc, color, many ? hdr : average, depth, 1, 0);
  draw_screen(p, sky_pipe, plain_group, 3);
  draw_parts(p, NULL, scene_group, camera, seen, 0, rays ? DULL : ALL);
  // Draw reflective parts after their dull occluders to save rays.
  if (rays) draw_parts(p, mirror_pipe, scene_group, camera, seen, 0, MIRROR);
  if (silhouettes) wgpuRenderPassEncoderSetStencilReference(p, 0);
  draw_screen(p, rays && smooth_floor ? mirror_floor_pipe : floor_pipe, plain_group, 6);
  if (silhouettes) {
    // Highest priority first: the winning tint replaces the stencil and locks the sample.
    if (silhouettes & PRIORITY_MARK) draw_parts(p, silhouette_pipe, scene_group, camera, seen, 0, PRIORITY_SILHOUETTE);
    if (silhouettes & MARKED) draw_parts(p, silhouette_pipe, scene_group, camera, seen, 0, SILHOUETTE);
    // Stochastic glass writes depth for each surviving sample. Let it
    // cover the completed tint without turning the pane into a wall.
    if (blended) {
      draw_parts(p, NULL, scene_group, camera, seen, 0, AFTER | (rays ? DULL : ALL));
      if (rays) draw_parts(p, mirror_pipe, scene_group, camera, seen, 0, AFTER | MIRROR);
    }
  }
  end(p);
  if (many) {
    WGPUComputePassEncoder add = wgpuCommandEncoderBeginComputePass(enc, NULL);
    wgpuComputePassEncoderSetPipeline(add, add_pipe);
    wgpuComputePassEncoderSetBindGroup(add, 0, add_group, 0, NULL);
    wgpuComputePassEncoderDispatchWorkgroups(add, (width + 7) / 8, (height + 7) / 8, 1);
    wgpuComputePassEncoderEnd(add);
    wgpuComputePassEncoderRelease(add);
  }
  send(enc);
  // Waiting now and then keeps the queue short, so other programs still get their turn.
  if (++passes % 16 == 0) wgpuDevicePoll(device, 1, NULL);
  return !error[0];
}

static void mapped(WGPUMapAsyncStatus s, WGPUStringView m, void *x, void *y) { *(int *)x = s == WGPUMapAsyncStatus_Success; }

// Screen layers share a six-vertex quad. Sprites supply premultiplied RGBA;
// HUD glyphs use straight alpha. Neither uses the scene bindings.
static int batch(Batch *b, const char *wgsl, size_t len, const void *words, size_t n) {
  int image = b == &sprites;
  uint32_t stride = image ? 12 : sizeof(HudQuad) / sizeof(uint32_t);
  b->count = 0;
  if (!device || n % stride || n > ROOM / 4) return fail("invalid screen batch");
  if (!n) return 1;
  if (!b->pipe) {
    WGPUShaderSourceWGSL source = {.chain.sType = WGPUSType_ShaderSourceWGSL, .code = {wgsl, len}};
    WGPUShaderModule shader = wgpuDeviceCreateShaderModule(device, &(WGPUShaderModuleDescriptor){.nextInChain = &source.chain});
    WGPUVertexAttribute attr[] = {{.format = WGPUVertexFormat_Float32x4},
                                  {.format = image ? WGPUVertexFormat_Float32x4 : WGPUVertexFormat_Uint32x3, .offset = 16, .shaderLocation = 1},
                                  {.format = WGPUVertexFormat_Float32x4, .offset = 32, .shaderLocation = 2}};
    WGPUVertexBufferLayout layout = {.arrayStride = stride * 4, .stepMode = WGPUVertexStepMode_Instance, .attributeCount = image ? 3 : 2, .attributes = attr};
    WGPUBlendState blend = {.color = {WGPUBlendOperation_Add, image ? WGPUBlendFactor_One : WGPUBlendFactor_SrcAlpha, WGPUBlendFactor_OneMinusSrcAlpha},
                            .alpha = {WGPUBlendOperation_Add, WGPUBlendFactor_Zero, WGPUBlendFactor_One}};
    WGPUColorTargetState ct = {.format = screen_format, .writeMask = WGPUColorWriteMask_All, .blend = &blend};
    WGPUFragmentState fs = {.module = shader, .entryPoint = STR("overlay_fs"), .targetCount = 1, .targets = &ct};
    if (!error[0]) b->pipe = wgpuDeviceCreateRenderPipeline(device, &(WGPURenderPipelineDescriptor){
        .vertex = {.module = shader, .entryPoint = STR("overlay_vs"), .bufferCount = 1, .buffers = &layout},
        .primitive.topology = WGPUPrimitiveTopology_TriangleList, .multisample = {.count = 1, .mask = ~0u}, .fragment = &fs});
    wgpuShaderModuleRelease(shader);
    if (!b->pipe || error[0]) return fail("cannot start screen pipeline");
  }
  if (n > b->room) {
    if (b->rows) wgpuBufferRelease(b->rows);
    b->room = 0;
    b->rows = buffer((n + 512) * 4, WGPUBufferUsage_Vertex);
    if (!b->rows || error[0]) return fail("cannot allocate screen batch");
    b->room = n + 512;
  }
  wgpuQueueWriteBuffer(queue, b->rows, 0, words, n * 4);
  if (!error[0]) b->count = n / stride;
  return !error[0];
}

uint32_t b3d_overlay(const char *wgsl, size_t len, const HudQuad *quads, size_t count) {
  if (count > ROOM / sizeof *quads) {
    overlay.count = 0;
    return fail("invalid screen batch");
  }
  return batch(&overlay, wgsl, len, quads, count * sizeof *quads / sizeof(uint32_t));
}

// Two vec4s for the shader, then an optional opaque clear colour. The bind
// group holds the atlas between draws, independently of the 3D texture slots.
uint32_t b3d_sprites(uint32_t w, uint32_t h, const char *wgsl, size_t len, const float *view, size_t nv,
                     const float *rows, size_t n, uint32_t aw, uint32_t ah, uint32_t changed, const uint8_t *px, size_t np) {
  if (!w || !h || nv != 12) return fail("invalid sprite view");
  if (n && (!aw || !ah || aw > 2048 || ah > 2048 || np != (size_t)aw * ah * 4)) return fail("invalid sprite atlas");
  if (view[11]) resize(w, h, 0);
  else if (!color || width != w || height != h) return fail("sprite view does not match the scene");
  if (changed && sprite_group) {
    wgpuBindGroupRelease(sprite_group);
    sprite_group = NULL;
  }
  if (!batch(&sprites, wgsl, len, rows, n)) return 0;
  if (n) {
    if (!sprite_view) sprite_view = buffer(32, WGPUBufferUsage_Uniform);
    if (!sprite_view || error[0]) return fail("cannot allocate sprite view");
    wgpuQueueWriteBuffer(queue, sprite_view, 0, view, 32);
    if (!sprite_group) {
      WGPUTexture t = texture(aw, ah, WGPUTextureFormat_RGBA8Unorm, 1, 1, WGPUTextureUsage_TextureBinding | WGPUTextureUsage_CopyDst);
      if (!t) return fail("cannot allocate sprite atlas");
      wgpuQueueWriteTexture(queue, &(WGPUTexelCopyTextureInfo){.texture = t}, px, np, &(WGPUTexelCopyBufferLayout){.bytesPerRow = aw * 4, .rowsPerImage = ah}, &(WGPUExtent3D){aw, ah, 1});
      WGPUTextureView atlas = view_of(t);
      WGPUBindGroupLayout layout = wgpuRenderPipelineGetBindGroupLayout(sprites.pipe, 0);
      WGPUBindGroupEntry e[] = {{.binding = 0, .buffer = sprite_view, .size = 32}, {.binding = 1, .textureView = atlas}};
      if (!error[0]) sprite_group = wgpuDeviceCreateBindGroup(device, &(WGPUBindGroupDescriptor){.layout = layout, .entryCount = 2, .entries = e});
      wgpuBindGroupLayoutRelease(layout);
      wgpuTextureViewRelease(atlas);
      if (!sprite_group || error[0]) {
        if (sprite_group) wgpuBindGroupRelease(sprite_group);
        sprite_group = NULL;
        return fail("cannot bind sprite atlas");
      }
    }
  }
  sprite_clear = (WGPUColor){view[8], view[9], view[10], view[11]};
  return !error[0];
}

static void draw_batch(WGPURenderPassEncoder p, Batch b, WGPUBindGroup group) {
  if (!b.count) return;
  wgpuRenderPassEncoderSetPipeline(p, b.pipe);
  if (group) wgpuRenderPassEncoderSetBindGroup(p, 0, group, 0, NULL);
  wgpuRenderPassEncoderSetVertexBuffer(p, 0, b.rows, 0, WGPU_WHOLE_SIZE);
  wgpuRenderPassEncoderDraw(p, 6, b.count, 0, 0);
}

// Halves the picture of what is brighter than white again and again, and adds the small ones back into the large ones.
static void bloom(WGPUCommandEncoder enc) {
  if (!bloom_group) {
    for (uint32_t i = 0, w = width, h = height; i < HALVES; i++) {
      w = w > 1 ? w / 2 : 1, h = h > 1 ? h / 2 : 1;
      halves[i] = view_of(texture(w, h, HDR, 1, 1, WGPUTextureUsage_RenderAttachment | WGPUTextureUsage_TextureBinding));
      half_groups[i] = tile_group(halves[i]);
    }
    bloom_group = paint_group(average, halves[0], NULL);
  }
  for (int i = 0; i < HALVES * 2 - 1; i++) {
    int up = i >= HALVES, to = up ? HALVES * 2 - 2 - i : i;
    WGPURenderPassEncoder p = pass(enc, halves[to], NULL, NULL, 1, up);
    draw_screen(p, up ? up_pipe : i ? down_pipe : bright_pipe, up ? half_groups[to + 1] : i ? half_groups[i - 1] : average_group, 3);
    end(p);
  }
}

uint32_t b3d_finish(uint32_t glowing, uint8_t *out, size_t n) {
  // Consume the layers even when a resize drops this frame.
  Batch sheet = sprites, hud = overlay;
  WGPUColor clear = sprite_clear;
  sprites.count = overlay.count = 0;
  sprite_clear = (WGPUColor){0};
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
  } else if (n && n != (size_t)width * height * 4)
    return fail("the picture has another size than its buffer");
  WGPUTextureView v = wgpuTextureCreateView(to, NULL);
  WGPUCommandEncoder enc = wgpuDeviceCreateCommandEncoder(device, NULL);
  if (glowing) bloom(enc);
  WGPURenderPassColorAttachment ca = {.view = v, .depthSlice = WGPU_DEPTH_SLICE_UNDEFINED, .loadOp = WGPULoadOp_Clear, .clearValue = clear, .storeOp = WGPUStoreOp_Store};
  WGPURenderPassEncoder p = wgpuCommandEncoderBeginRenderPass(enc, &(WGPURenderPassDescriptor){.colorAttachmentCount = 1, .colorAttachments = &ca});
  if (!clear.a) draw_screen(p, finish_pipe, glowing ? bloom_group : average_group, 3);
  draw_batch(p, sheet, sprite_group);
  draw_batch(p, hud, NULL);
  end(p);
  wgpuTextureViewRelease(v);
  if (surface) {
    send(enc);
    if (wgpuSurfacePresent(surface) != WGPUStatus_Success || current.status == WGPUSurfaceGetCurrentTextureStatus_SuccessSuboptimal) width = 0;
    wgpuTextureRelease(to);
    wgpuDevicePoll(device, 0, NULL);
    return !error[0];
  }
  if (!n) {
    // Nobody wants to see it. Wait for the card, so that a caller can measure it.
    send(enc);
    wgpuDevicePoll(device, 1, NULL);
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
  if (device) {
    wgpuDevicePoll(device, 1, NULL);
    if (surface) wgpuSurfaceUnconfigure(surface);
    if (sprite_group) wgpuBindGroupRelease(sprite_group);
    if (sprite_view) wgpuBufferRelease(sprite_view);
    if (sprites.pipe) wgpuRenderPipelineRelease(sprites.pipe);
    if (sprites.rows) wgpuBufferRelease(sprites.rows);
    if (overlay.pipe) wgpuRenderPipelineRelease(overlay.pipe);
    if (overlay.rows) wgpuBufferRelease(overlay.rows);
    if (add_group) wgpuBindGroupRelease(add_group), wgpuTextureViewRelease(hdr);
    if (add_pipe) wgpuComputePipelineRelease(add_pipe);
    if (target) wgpuTextureRelease(target);
    sprite_group = NULL, sprite_view = NULL;
    sprites = overlay = (Batch){0};
    sprite_clear = (WGPUColor){0};
    for (int i = 0; i < 4; i++) if (camera_pipes[i]) wgpuRenderPipelineRelease(camera_pipes[i]);
    memset(camera_pipes, 0, sizeof camera_pipes);
    wgpuDeviceDestroy(device);
  }
  if (surface) wgpuSurfaceRelease(surface);
  if (adapter) wgpuAdapterRelease(adapter);
  if (instance) wgpuInstanceRelease(instance);
  free(looks), free(draws), free(draw_looks);
  instance = NULL, surface = NULL, adapter = NULL, device = NULL, queue = NULL;
  globals = verts = indices = parts = joints = still = moving = NULL;
  parts_size = joints_size = moving_size = 0;
  target = NULL;
  color = depth = hdr = average = maps[0] = maps[1] = swatches = lamp_maps = NULL;
  memset(tiles, 0, sizeof tiles), memset(halves, 0, sizeof halves), memset(lamp_sides, 0, sizeof lamp_sides), memset(lamp_empty, 0, sizeof lamp_empty);
  smooth = compare = NULL;
  light_layout = scene_layout = paint_layout = NULL;
  light_group = scene_group = plain_group = add_group = average_group = bloom_group = NULL;
  memset(half_groups, 0, sizeof half_groups);
  looks = NULL, look_count = 0;
  shadow_pipes[0] = shadow_pipes[1] = lamp_pipe = silhouette_pipe = floor_pipe = sky_pipe = finish_pipe = mirror_pipe = mirror_floor_pipe = bright_pipe = down_pipe = up_pipe = NULL;
  add_pipe = NULL;
  module = NULL, scene = NULL;
  draws = draw_looks = NULL;
  draws_cap = draw_looks_cap = 0;
  width = height = draw_count = lamp_count = passes = smooth_floor = 0;
  rebind = 0;
}
