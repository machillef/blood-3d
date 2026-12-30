// Shared layouts for the native renderer.
#pragma once
#include "wgpu.h"
#include <stddef.h>
#include <stdint.h>

// Layouts emitted by abi.C.c_decl for the Blood host.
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

uint32_t b3d_overlay(const char *wgsl, size_t len, const HudQuad *quads, size_t count);
