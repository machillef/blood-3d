// Optional ALSA playback. The native game loop owns one non-blocking stream.
#include <dlfcn.h>
#include <errno.h>
#include <stdarg.h>
#include <stddef.h>
#include <stdint.h>

// Stable libasound.so.2 ABI, without a build-time dependency on its headers.
typedef struct _snd_pcm pcm;
typedef void (*logger)(const char *, int, const char *, int, const char *, va_list);
static void *lib;
static pcm *stream;
static long (*writei)(pcm *, const void *, unsigned long);
static int (*prepare)(pcm *), (*drop)(pcm *), (*close_pcm)(pcm *);

static void quiet(const char *file, int line, const char *fn, int err, const char *fmt, va_list args) {
  (void)file; (void)line; (void)fn; (void)err; (void)fmt; (void)args;
}

void b3d_sound_close(void) {
  if (stream) { drop(stream); close_pcm(stream); stream = NULL; }
  if (lib) { dlclose(lib); lib = NULL; }
}

uint32_t b3d_sound_open(void) {
  if (stream) return 1;
  lib = dlopen("libasound.so.2", RTLD_NOW | RTLD_LOCAL);
  if (!lib) return 0;
  int (*open_pcm)(pcm **, const char *, int, int) = dlsym(lib, "snd_pcm_open");
  int (*params)(pcm *, int, int, unsigned, unsigned, int, unsigned) = dlsym(lib, "snd_pcm_set_params");
  logger (*set_local)(logger) = dlsym(lib, "snd_lib_error_set_local");
  writei = dlsym(lib, "snd_pcm_writei");
  prepare = dlsym(lib, "snd_pcm_prepare");
  drop = dlsym(lib, "snd_pcm_drop");
  close_pcm = dlsym(lib, "snd_pcm_close");
  if (open_pcm && params && set_local && writei && prepare && drop && close_pcm) {
    enum { PLAYBACK = 0, NONBLOCK = 1, S16_LE = 2, RW_INTERLEAVED = 3 };
    logger previous = set_local(quiet);
    pcm *device = NULL;
    if (open_pcm(&device, "default", PLAYBACK, NONBLOCK) == 0) {
      if (params(device, S16_LE, RW_INTERLEAVED, 2, 48000, 1, 50000) == 0) stream = device;
      else close_pcm(device);
    }
    set_local(previous);
  }
  if (!stream) b3d_sound_close();
  return stream != NULL;
}

// Return frames written. Retry an underrun once, never wait for buffer space.
int32_t b3d_sound_write(const int16_t *samples, size_t count) {
  if (!stream || count % 2 || count > 3200) return -1;
  long n = writei(stream, samples, count / 2);
  if (n == -EPIPE && prepare(stream) == 0) n = writei(stream, samples, count / 2);
  if (n == -EAGAIN || n == -EINTR) return 0;
  return n < 0 ? -1 : (int32_t)n;
}
