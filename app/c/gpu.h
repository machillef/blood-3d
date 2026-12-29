// Shared layouts for the native window and renderer.
#pragma once
#include "wgpu.h"
#include <stddef.h>
#include <stdint.h>

// Layouts emitted by abi.C.c_decl for the Blood host.
typedef struct WindowEvents {
    float turn_x;
    float turn_y;
    float slide_x;
    float slide_y;
    float wheel;
    uint32_t last_key;
    float width;
    float height;
    float pointer_x;
    float pointer_y;
    uint32_t buttons;
    uint32_t pressed;
    int32_t edge;
} WindowEvents;
_Static_assert(sizeof(WindowEvents) == 52, "WindowEvents: size");
_Static_assert(_Alignof(WindowEvents) == 4, "WindowEvents: align");
_Static_assert(offsetof(WindowEvents, turn_x) == 0, "WindowEvents.turn_x: offset");
_Static_assert(offsetof(WindowEvents, turn_y) == 4, "WindowEvents.turn_y: offset");
_Static_assert(offsetof(WindowEvents, slide_x) == 8, "WindowEvents.slide_x: offset");
_Static_assert(offsetof(WindowEvents, slide_y) == 12, "WindowEvents.slide_y: offset");
_Static_assert(offsetof(WindowEvents, wheel) == 16, "WindowEvents.wheel: offset");
_Static_assert(offsetof(WindowEvents, last_key) == 20, "WindowEvents.last_key: offset");
_Static_assert(offsetof(WindowEvents, width) == 24, "WindowEvents.width: offset");
_Static_assert(offsetof(WindowEvents, height) == 28, "WindowEvents.height: offset");
_Static_assert(offsetof(WindowEvents, pointer_x) == 32, "WindowEvents.pointer_x: offset");
_Static_assert(offsetof(WindowEvents, pointer_y) == 36, "WindowEvents.pointer_y: offset");
_Static_assert(offsetof(WindowEvents, buttons) == 40, "WindowEvents.buttons: offset");
_Static_assert(offsetof(WindowEvents, pressed) == 44, "WindowEvents.pressed: offset");
_Static_assert(offsetof(WindowEvents, edge) == 48, "WindowEvents.edge: offset");

typedef struct HudQuad {
    float x0;
    float y0;
    float x1;
    float y1;
    uint32_t color;
    uint32_t mask_lo;
    uint32_t mask_hi;
} HudQuad;
_Static_assert(sizeof(HudQuad) == 28, "HudQuad: size");
_Static_assert(_Alignof(HudQuad) == 4, "HudQuad: align");
_Static_assert(offsetof(HudQuad, x0) == 0, "HudQuad.x0: offset");
_Static_assert(offsetof(HudQuad, y0) == 4, "HudQuad.y0: offset");
_Static_assert(offsetof(HudQuad, x1) == 8, "HudQuad.x1: offset");
_Static_assert(offsetof(HudQuad, y1) == 12, "HudQuad.y1: offset");
_Static_assert(offsetof(HudQuad, color) == 16, "HudQuad.color: offset");
_Static_assert(offsetof(HudQuad, mask_lo) == 20, "HudQuad.mask_lo: offset");
_Static_assert(offsetof(HudQuad, mask_hi) == 24, "HudQuad.mask_hi: offset");

WGPUSurface b3d_surface(WGPUInstance instance);
uint32_t b3d_events(WindowEvents *out, uint32_t game_mode);
uint32_t b3d_overlay(const char *wgsl, size_t len, const HudQuad *quads, size_t count);
