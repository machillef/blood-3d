// One X11 window: it opens, reports the mouse and keys, and closes. Blood decides what they mean.
#include "gpu.h"
#include <X11/Xlib.h>
#include <X11/Xutil.h>
#include <X11/keysym.h>
#include <string.h>

static Display *display;
static Window window;
static Atom quit;
static uint32_t width, height;

uint32_t b3d_window(const char *title, size_t len, uint32_t w, uint32_t h) {
  char name[200] = {0};
  memcpy(name, title, len < sizeof name - 1 ? len : sizeof name - 1);
  if (!(display = XOpenDisplay(NULL))) return 0;
  window = XCreateSimpleWindow(display, DefaultRootWindow(display), 0, 0, width = w, height = h, 0, 0, 0);
  XStoreName(display, window, name);
  quit = XInternAtom(display, "WM_DELETE_WINDOW", False);
  XSetWMProtocols(display, window, &quit, 1);
  XSelectInput(display, window, KeyPressMask | ButtonPressMask | ButtonReleaseMask | PointerMotionMask | StructureNotifyMask);
  XMapWindow(display, window);
  XSync(display, False);
  return 1;
}
WGPUSurface b3d_surface(WGPUInstance instance) {
  if (!display) return NULL;
  WGPUSurfaceSourceXlibWindow x = {.chain.sType = WGPUSType_SurfaceSourceXlibWindow, .display = display, .window = window};
  return wgpuInstanceCreateSurface(instance, &(WGPUSurfaceDescriptor){.nextInChain = &x.chain});
}
// Fills in: turn x, turn y, slide x, slide y (pixels dragged with the left and the right button), wheel steps, last key, width, height.
uint32_t b3d_events(float *out, size_t n) {
  static int x, y;
  memset(out, 0, n * 4);
  while (XPending(display)) {
    XEvent e;
    XNextEvent(display, &e);
    if (e.type == ClientMessage && (Atom)e.xclient.data.l[0] == quit) return 0;
    if (e.type == ConfigureNotify) width = e.xconfigure.width, height = e.xconfigure.height;
    if (e.type == KeyPress) {
      KeySym k = XLookupKeysym(&e.xkey, 0);
      if (k == XK_Escape || k == XK_q) return 0;
      if (k < 256) out[5] = k;
    }
    if (e.type == ButtonPress && (e.xbutton.button == 4 || e.xbutton.button == 5)) out[4] += e.xbutton.button == 4 ? 1 : -1;
    if (e.type == MotionNotify) {
      int slide = e.xmotion.state & (Button2Mask | Button3Mask);
      if (e.xmotion.state & (Button1Mask | Button2Mask | Button3Mask)) out[slide ? 2 : 0] += e.xmotion.x - x, out[slide ? 3 : 1] += e.xmotion.y - y;
      x = e.xmotion.x, y = e.xmotion.y;
    }
  }
  out[6] = width, out[7] = height;
  return 1;
}
void b3d_window_close(void) {
  if (display) XCloseDisplay(display);
}
