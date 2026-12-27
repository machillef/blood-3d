// One X11 window: it opens, reports the mouse and keys, and closes. Blood decides what they mean.
#include "gpu.h"
#include <X11/XKBlib.h>
#include <X11/Xlib.h>
#include <X11/Xutil.h>
#include <X11/keysym.h>
#include <string.h>

static Display *display;
static Window window;
static Atom quit;
static uint32_t width, height;
static uint8_t held[256];  // bit 0: down, bit 1: pressed since b3d_keys last looked

uint32_t b3d_window(const char *title, size_t len, uint32_t w, uint32_t h) {
  char name[200] = {0};
  memcpy(name, title, len < sizeof name - 1 ? len : sizeof name - 1);
  if (!(display = XOpenDisplay(NULL))) return 0;
  window = XCreateSimpleWindow(display, DefaultRootWindow(display), 0, 0, width = w, height = h, 0, 0, 0);
  XStoreName(display, window, name);
  quit = XInternAtom(display, "WM_DELETE_WINDOW", False);
  XSetWMProtocols(display, window, &quit, 1);
  XSelectInput(display, window, KeyPressMask | KeyReleaseMask | FocusChangeMask | ButtonPressMask | ButtonReleaseMask | PointerMotionMask | EnterWindowMask | LeaveWindowMask | StructureNotifyMask);
  // A key that is held down must not look as if it were let go again and again.
  XkbSetDetectableAutoRepeat(display, True, NULL);
  XMapWindow(display, window);
  XSync(display, False);
  return 1;
}
WGPUSurface b3d_surface(WGPUInstance instance) {
  if (!display) return NULL;
  WGPUSurfaceSourceXlibWindow x = {.chain.sType = WGPUSType_SurfaceSourceXlibWindow, .display = display, .window = window};
  return wgpuInstanceCreateSurface(instance, &(WGPUSurfaceDescriptor){.nextInChain = &x.chain});
}
// Fills in: turn x, turn y, slide x, slide y (pixels dragged with the left and the right button), wheel steps, last key, width, height,
// pointer x, pointer y, buttons held, buttons pressed since the last call (1 left, 2 right, 4 middle).
// Games request a 13th value: return at each button edge (1) or focus loss (-1).
// Drain again before ticking. A later move in the queue cannot retarget a press.
uint32_t b3d_events(float *out, size_t n) {
  static int x, y, buttons;
  if (n < 12) return 0;
  int pressed = 0;
  memset(out, 0, n * 4);
  while (XPending(display)) {
    XEvent e;
    XNextEvent(display, &e);
    if (e.type == ClientMessage && (Atom)e.xclient.data.l[0] == quit) return 0;
    if (e.type == ConfigureNotify) width = e.xconfigure.width, height = e.xconfigure.height;
    if (e.type == KeyPress || e.type == KeyRelease) {
      KeySym k = XLookupKeysym(&e.xkey, 0);
      if (e.type == KeyPress && k == XK_Escape && n == 12) return 0;  // Scene viewer.
      if (k == XK_Escape) k = 27;
      if (k == XK_Return || k == XK_KP_Enter) k = 13;
      if (e.type == KeyPress && k < 256) out[5] = k;
      // The numbers of play.blood.
      k = k == XK_Left ? 1 : k == XK_Right ? 2 : k == XK_Up ? 3 : k == XK_Down ? 4 : k == XK_Shift_L || k == XK_Shift_R ? 5 : k;
      if (k < 256) held[k] = e.type == KeyRelease ? held[k] & 2 : held[k] & 1 ? held[k] : 3;
    }
    // The release goes to another window, so nothing would ever let go.
    if (e.type == FocusOut) memset(held, 0, sizeof held), buttons = 0;
    if (n > 12 && (e.type == EnterNotify || e.type == LeaveNotify)) x = e.xcrossing.x, y = e.xcrossing.y;
    if ((e.type == ButtonPress || e.type == ButtonRelease) && e.xbutton.button <= 3) {
      int bit = e.xbutton.button == 1 ? 1 : e.xbutton.button == 3 ? 2 : 4;
      if (e.type == ButtonPress) buttons |= bit, pressed |= bit, x = e.xbutton.x, y = e.xbutton.y;
      else buttons &= ~bit;
    }
    if (e.type == ButtonPress && (e.xbutton.button == 4 || e.xbutton.button == 5)) out[4] += e.xbutton.button == 4 ? 1 : -1;
    if (e.type == MotionNotify) {
      int slide = e.xmotion.state & (Button2Mask | Button3Mask);
      if (e.xmotion.state & (Button1Mask | Button2Mask | Button3Mask)) out[slide ? 2 : 0] += e.xmotion.x - x, out[slide ? 3 : 1] += e.xmotion.y - y;
      x = e.xmotion.x, y = e.xmotion.y;
    }
    if (n > 12 && e.type == FocusOut) { out[12] = -1; break; }
    if (n > 12 && (e.type == ButtonPress || e.type == ButtonRelease)) {
      x = e.xbutton.x, y = e.xbutton.y, out[12] = 1;
      break;
    }
  }
  out[6] = width, out[7] = height, out[8] = x, out[9] = y, out[10] = buttons, out[11] = pressed;
  return 1;
}
void b3d_keys(uint8_t *out, size_t n) {
  memcpy(out, held, n < sizeof held ? n : sizeof held);
  for (int i = 0; i < 256; i++) held[i] &= 1;
}
void b3d_window_close(void) {
  if (display) XCloseDisplay(display);
  display = NULL;
  window = 0;
  memset(held, 0, sizeof held);
}
