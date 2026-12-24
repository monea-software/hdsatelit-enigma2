/* Copyright (C) 2026 HD Satelit. SPDX-License-Identifier: GPL-2.0-only */
/* Mesa surfaceless EGL presentation on Linux framebuffer devices. */
#define _GNU_SOURCE
#include <EGL/egl.h>
#include <EGL/eglext.h>
#include <GLES2/gl2.h>
#include <GLES2/gl2ext.h>
#include <dlfcn.h>
#include <fcntl.h>
#include <linux/fb.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>
#include "hds-kodi-size.h"
#include "hds-kodi-higo.h"

static struct {
  int fd;
  struct fb_var_screeninfo v;
  struct fb_var_screeninfo original;
  struct fb_fix_screeninfo f;
  unsigned char *map, *rgba, *previous_rgba, *row, *dirty_rows;
  unsigned width, height;
  size_t size;
  EGLSurface surface;
  GLenum read_format;
  uint64_t frames;
  int trace, mode_changed, damage_enabled;
  unsigned damage_low, damage_high;
  double start, report, previous;
} fb = {.fd = -1, .surface = EGL_NO_SURFACE};

static double now(void)
{
  struct timespec t;
  clock_gettime(CLOCK_MONOTONIC, &t);
  return t.tv_sec + t.tv_nsec / 1000000000.0;
}

static void pace_frame(void)
{
  const double current = now();
  if (fb.previous && current - fb.previous < 0.04) {
    const double wait = 0.04 - (current - fb.previous);
    struct timespec delay = {0, (long)(wait * 1000000000)};
    nanosleep(&delay, NULL);
  }
  fb.previous = now();
}

static void *symbol(const char *name)
{
  void *p = dlsym(RTLD_NEXT, name);
  if (!p) {
    fprintf(stderr, "hds-kodi-fb: missing symbol %s\n", name);
    abort();
  }
  return p;
}

static void close_fb(void)
{
  hds_higo_close();
  if (fb.frames)
    fprintf(stderr, "hds-kodi-fb: final frames=%llu seconds=%.3f fps=%.3f\n",
            (unsigned long long)fb.frames, now() - fb.start,
            (fb.frames - 1) / (now() - fb.start));
  if (fb.map) munmap(fb.map, fb.size);
  free(fb.rgba);
  free(fb.previous_rgba);
  free(fb.row);
  free(fb.dirty_rows);
  if (fb.fd >= 0) {
    if (fb.mode_changed && ioctl(fb.fd, FBIOPUT_VSCREENINFO, &fb.original))
      fprintf(stderr, "hds-kodi-fb: framebuffer format restore failed\n");
    close(fb.fd);
  }
  memset(&fb, 0, sizeof(fb));
  fb.fd = -1;
  fb.surface = EGL_NO_SURFACE;
}

static int valid_channel(struct fb_bitfield c)
{
  return c.length <= 8 && c.offset <= 32 - c.length && !c.msb_right;
}

static int open_fb(void)
{
  const char *dump = getenv("HDS_KODI_FB_DUMP");
  const char *device = getenv("HDS_KODI_FB_DEVICE");
  const char *trace = getenv("HDS_KODI_FB_TRACE");
  const char *damage = getenv("HDS_KODI_FB_DAMAGE");
  if (fb.fd >= 0) return 1;
  fb.trace = trace && !strcmp(trace, "1");
  fb.damage_enabled = damage && !strcmp(damage, "1");
  fb.fd = open(dump ? dump : (device ? device : "/dev/fb0"), O_RDWR | O_CLOEXEC);
  if (fb.fd < 0) goto fail;
  if (dump) {
    struct stat st;
    const char *w = getenv("HDS_KODI_FB_WIDTH");
    const char *h = getenv("HDS_KODI_FB_HEIGHT");
    if (!w || !h || fstat(fb.fd, &st)) goto fail;
    fb.v.xres = (unsigned)atoi(w);
    fb.v.yres = (unsigned)atoi(h);
    fb.v.bits_per_pixel = 32;
    fb.v.red = (struct fb_bitfield){16, 8, 0};
    fb.v.green = (struct fb_bitfield){8, 8, 0};
    fb.v.blue = (struct fb_bitfield){0, 8, 0};
    fb.v.transp = (struct fb_bitfield){24, 8, 0};
    fb.f.line_length = fb.v.xres * 4;
    if (st.st_size < 0 || (uint64_t)st.st_size > UINT32_MAX) goto fail;
    fb.f.smem_len = (unsigned)st.st_size;
  } else {
    if (ioctl(fb.fd, FBIOGET_VSCREENINFO, &fb.v) ||
        ioctl(fb.fd, FBIOGET_FSCREENINFO, &fb.f)) goto fail;
    const char *bpp = getenv("HDS_KODI_FB_BPP");
    if (bpp && !strcmp(bpp, "16") && fb.v.bits_per_pixel == 32) {
      fb.original = fb.v;
      struct fb_var_screeninfo request = fb.v;
      request.bits_per_pixel = 16;
      request.red = (struct fb_bitfield){10, 5, 0};
      request.green = (struct fb_bitfield){5, 5, 0};
      request.blue = (struct fb_bitfield){0, 5, 0};
      request.transp = (struct fb_bitfield){15, 1, 0};
      request.activate = FB_ACTIVATE_NOW;
      if (!ioctl(fb.fd, FBIOPUT_VSCREENINFO, &request)) {
        fb.mode_changed = 1;
        if (ioctl(fb.fd, FBIOGET_VSCREENINFO, &fb.v) ||
            ioctl(fb.fd, FBIOGET_FSCREENINFO, &fb.f)) goto fail;
        fprintf(stderr, "hds-kodi-fb: requested 16bpp, driver selected %ubpp\n", fb.v.bits_per_pixel);
      } else fprintf(stderr, "hds-kodi-fb: 16bpp unavailable, original format retained\n");
    }
  }
  if (!fb.v.xres || !fb.v.yres || fb.v.xres > 4096 || fb.v.yres > 2160 ||
      (fb.v.bits_per_pixel != 32 && fb.v.bits_per_pixel != 16) ||
      !fb.v.red.length || !fb.v.green.length || !fb.v.blue.length ||
      !valid_channel(fb.v.red) || !valid_channel(fb.v.green) ||
      !valid_channel(fb.v.blue) || !valid_channel(fb.v.transp)) goto fail;
  const unsigned bytes = fb.v.bits_per_pixel / 8;
  if (((uint64_t)fb.v.xoffset + fb.v.xres) * bytes > fb.f.line_length ||
      ((uint64_t)fb.v.yoffset + fb.v.yres) * fb.f.line_length > fb.f.smem_len)
    goto fail;
  fb.size = fb.f.smem_len;
  fb.map = mmap(NULL, fb.size, PROT_READ | PROT_WRITE, MAP_SHARED, fb.fd, 0);
  if (fb.map == MAP_FAILED) { fb.map = NULL; goto fail; }
  hds_kodi_render_size(fb.v.xres, fb.v.yres, &fb.width, &fb.height);
  fb.rgba = calloc((size_t)fb.width * fb.height, 4);
  fb.previous_rgba = malloc((size_t)fb.width * fb.height * 4);
  fb.row = malloc((size_t)fb.v.xres * bytes);
  fb.dirty_rows = calloc(fb.height, 1);
  if (!fb.rgba || !fb.previous_rgba || !fb.row || !fb.dirty_rows) goto fail;
  fb.damage_low = fb.height;
  fb.damage_high = 0;
  hds_higo_open(&fb.v, &fb.f, fb.map, fb.width, fb.height);
  fprintf(stderr, "hds-kodi-fb: render=%ux%u\n", fb.width, fb.height);
  fprintf(stderr, "hds-kodi-fb: surface=%ux%u bpp=%u stride=%u\n",
          fb.v.xres, fb.v.yres, fb.v.bits_per_pixel, fb.f.line_length);
  return 1;
fail:
  fprintf(stderr, "hds-kodi-fb: framebuffer unavailable or unsupported\n");
  close_fb();
  return 0;
}

EGLDisplay eglGetDisplay(EGLNativeDisplayType native)
{
  (void)native;
  PFNEGLGETPLATFORMDISPLAYEXTPROC get_platform =
      (PFNEGLGETPLATFORMDISPLAYEXTPROC)eglGetProcAddress("eglGetPlatformDisplayEXT");
  if (!get_platform) return EGL_NO_DISPLAY;
  return get_platform(EGL_PLATFORM_SURFACELESS_MESA, EGL_DEFAULT_DISPLAY, NULL);
}

EGLBoolean eglChooseConfig(EGLDisplay d, const EGLint *attrs, EGLConfig *configs,
                           EGLint capacity, EGLint *count)
{
  EGLint copy[129];
  unsigned n = 0;
  if (attrs) {
    while (n < 126 && attrs[n] != EGL_NONE) {
      copy[n] = attrs[n];
      copy[n + 1] = attrs[n] == EGL_SURFACE_TYPE ? EGL_PBUFFER_BIT : attrs[n + 1];
      n += 2;
    }
    if (n == 126 && attrs[n] != EGL_NONE) return EGL_FALSE;
  }
  copy[n] = EGL_NONE;
  EGLBoolean (*real)(EGLDisplay, const EGLint *, EGLConfig *, EGLint, EGLint *) =
      symbol("eglChooseConfig");
  return real(d, copy, configs, capacity, count);
}

EGLSurface eglCreateWindowSurface(EGLDisplay d, EGLConfig config,
                                  EGLNativeWindowType window, const EGLint *attrs)
{
  (void)window; (void)attrs;
  if (fb.surface != EGL_NO_SURFACE || !open_fb()) return EGL_NO_SURFACE;
  const EGLint pbuffer[] = {EGL_WIDTH, (EGLint)fb.width,
                            EGL_HEIGHT, (EGLint)fb.height, EGL_NONE};
  fb.surface = eglCreatePbufferSurface(d, config, pbuffer);
  if (fb.surface == EGL_NO_SURFACE) close_fb();
  return fb.surface;
}

static uint32_t component(unsigned char value, struct fb_bitfield c)
{
  return c.length ? ((uint32_t)value >> (8 - c.length)) << c.offset : 0;
}

static void record_damage(void)
{
  if (!fb.map || !fb.damage_enabled) return;
  GLint binding;
  glGetIntegerv(GL_FRAMEBUFFER_BINDING, &binding);
  if (binding) return;
  int64_t low = 0, high = fb.height;
  if (glIsEnabled(GL_SCISSOR_TEST)) {
    GLint box[4];
    glGetIntegerv(GL_SCISSOR_BOX, box);
    if (box[2] <= 0 || box[3] <= 0) return;
    low = box[1]; high = low + (int64_t)box[3];
  }
  if (low < 0) low = 0;
  if (high > fb.height) high = fb.height;
  if (low >= high) return;
  memset(fb.dirty_rows + low, 1, (size_t)(high - low));
  if ((unsigned)low < fb.damage_low) fb.damage_low = (unsigned)low;
  if ((unsigned)high > fb.damage_high) fb.damage_high = (unsigned)high;
}

void glClear(GLbitfield mask)
{
  static void (*real)(GLbitfield);
  if (!real) real = symbol("glClear");
  if (mask & GL_COLOR_BUFFER_BIT) record_damage();
  real(mask);
}

void glDrawArrays(GLenum mode, GLint first, GLsizei count)
{
  static void (*real)(GLenum, GLint, GLsizei);
  if (!real) real = symbol("glDrawArrays");
  if (count > 0) record_damage();
  real(mode, first, count);
}

void glDrawElements(GLenum mode, GLsizei count, GLenum type, const void *indices)
{
  static void (*real)(GLenum, GLsizei, GLenum, const void *);
  if (!real) real = symbol("glDrawElements");
  if (count > 0) record_damage();
  real(mode, count, type, indices);
}

__eglMustCastToProperFunctionPointerType eglGetProcAddress(const char *name)
{
  if (name && !strcmp(name, "glClear"))
    return (__eglMustCastToProperFunctionPointerType)glClear;
  if (name && !strcmp(name, "glDrawArrays"))
    return (__eglMustCastToProperFunctionPointerType)glDrawArrays;
  if (name && !strcmp(name, "glDrawElements"))
    return (__eglMustCastToProperFunctionPointerType)glDrawElements;
  __eglMustCastToProperFunctionPointerType (*real)(const char *) = symbol("eglGetProcAddress");
  return real(name);
}

EGLBoolean eglSwapBuffers(EGLDisplay d, EGLSurface surface)
{
  EGLBoolean (*real)(EGLDisplay, EGLSurface) = symbol("eglSwapBuffers");
  if (surface != fb.surface || !fb.map) return real(d, surface);
  unsigned read_low = 0, read_high = fb.height;
  if (fb.damage_enabled && fb.frames) {
    read_low = fb.damage_low; read_high = fb.damage_high;
    if (read_low >= read_high) {
      pace_frame();
      return real(d, surface);
    }
  } else memset(fb.dirty_rows, 1, fb.height);
  const double read_start = now();
  GLint binding, alignment;
  glGetIntegerv(GL_FRAMEBUFFER_BINDING, &binding);
  glGetIntegerv(GL_PACK_ALIGNMENT, &alignment);
  glBindFramebuffer(GL_FRAMEBUFFER, 0);
  glPixelStorei(GL_PACK_ALIGNMENT, 1);
  const int bgra32 = fb.v.bits_per_pixel == 32 && fb.v.red.offset == 16 &&
      fb.v.red.length == 8 && fb.v.green.offset == 8 && fb.v.green.length == 8 &&
      fb.v.blue.offset == 0 && fb.v.blue.length == 8 && fb.v.transp.offset == 24 &&
      fb.v.transp.length == 8;
  if (!fb.read_format) {
    GLint format, type;
    glGetIntegerv(GL_IMPLEMENTATION_COLOR_READ_FORMAT, &format);
    glGetIntegerv(GL_IMPLEMENTATION_COLOR_READ_TYPE, &type);
    fb.read_format = bgra32 && format == GL_BGRA_EXT && type == GL_UNSIGNED_BYTE
        ? GL_BGRA_EXT : GL_RGBA;
    fprintf(stderr, "hds-kodi-fb: renderer=%s readback=%s\n", glGetString(GL_RENDERER),
            fb.read_format == GL_BGRA_EXT ? "BGRA+copy" : "RGBA");
  }
  unsigned read_rows = 0;
  for (unsigned low = read_low; low < read_high;) {
    if (!fb.dirty_rows[low]) { ++low; continue; }
    unsigned high = low + 1;
    /* A nearby band shares one readback; distant bands avoid the large gap. */
    if (read_high - read_low <= fb.height / 2) high = read_high;
    else while (high < read_high && fb.dirty_rows[high]) ++high;
    glReadPixels(0, low, fb.width, high - low, fb.read_format,
                 GL_UNSIGNED_BYTE, fb.rgba + (size_t)low * fb.width * 4);
    read_rows += high - low;
    low = high;
  }
  glPixelStorei(GL_PACK_ALIGNMENT, alignment);
  glBindFramebuffer(GL_FRAMEBUFFER, binding);
  const GLenum error = glGetError();
  if (error != GL_NO_ERROR) {
    fprintf(stderr, "hds-kodi-fb: readback GL error=0x%x\n", error);
    return EGL_FALSE;
  }
  const double copy_start = now();
  const unsigned bytes = fb.v.bits_per_pixel / 8;
  unsigned previous_source_y = UINT32_MAX;
  int changed = 1;
  const int higo_was_active = (higo.source && !higo.disabled) || (tde.active && !tde.disabled);
  const int higo_presented = hds_higo_present(fb.rgba, fb.read_format, read_low, read_high, fb.dirty_rows);
  const int full_copy = !fb.frames || (higo_was_active && !higo_presented);
  if (!higo_presented)
  for (unsigned y = 0; y < fb.v.yres; ++y) {
    unsigned source_y = fb.height - 1 - (unsigned)(y * fb.height / fb.v.yres);
    if (!full_copy && !fb.dirty_rows[source_y]) continue;
    const unsigned char *src = fb.rgba + (size_t)source_y * fb.width * 4;
    unsigned char *dst = fb.map + (size_t)(y + fb.v.yoffset) * fb.f.line_length + fb.v.xoffset * bytes;
    if (source_y != previous_source_y) {
      changed = full_copy || memcmp(src, fb.previous_rgba + (size_t)source_y * fb.width * 4,
                                    (size_t)fb.width * 4);
      previous_source_y = source_y;
      if (!changed) continue;
      if (fb.width == fb.v.xres && fb.read_format == GL_BGRA_EXT) {
        memcpy(fb.row, src, (size_t)fb.v.xres * 4);
      } else {
        for (unsigned x = 0; x < fb.v.xres; ++x) {
          const unsigned char *pixel = src + (size_t)(x * fb.width / fb.v.xres) * 4;
          unsigned char *out = fb.row + (size_t)x * bytes;
          if (bgra32) {
            out[0] = pixel[fb.read_format == GL_BGRA_EXT ? 0 : 2];
            out[1] = pixel[1];
            out[2] = pixel[fb.read_format == GL_BGRA_EXT ? 2 : 0];
            out[3] = pixel[3];
          } else {
            uint32_t value = component(pixel[0], fb.v.red) | component(pixel[1], fb.v.green) |
                             component(pixel[2], fb.v.blue) | component(pixel[3], fb.v.transp);
            memcpy(out, &value, bytes);
          }
        }
      }
    }
    if (changed) memcpy(dst, fb.row, (size_t)fb.v.xres * bytes);
  }
  for (unsigned y = read_low; y < read_high; ++y)
    if (fb.dirty_rows[y])
      memcpy(fb.previous_rgba + (size_t)y * fb.width * 4,
             fb.rgba + (size_t)y * fb.width * 4, (size_t)fb.width * 4);
  memset(fb.dirty_rows, 0, fb.height);
  fb.damage_low = fb.height; fb.damage_high = 0;
  double t = now();
  if (!fb.frames) fb.start = fb.report = t;
  ++fb.frames;
  if (fb.trace) {
    uint32_t signature = 2166136261u;
    for (unsigned y = 0; y < 36; ++y)
      for (unsigned x = 0; x < 64; ++x) {
        const unsigned char *p = fb.rgba +
            ((size_t)(y * fb.height / 36) * fb.width + x * fb.width / 64) * 4;
        for (unsigned c = 0; c < 4; ++c) signature = (signature ^ p[c]) * 16777619u;
      }
    fprintf(stderr, "hds-kodi-fb: present=%llu t=%.6f read_ms=%.3f copy_ms=%.3f signature=%08x rows=%u span_rows=%u\n",
            (unsigned long long)fb.frames, t, (copy_start - read_start) * 1000,
            (t - copy_start) * 1000, signature, read_rows, read_high - read_low);
  }
  if (t - fb.report >= 5) {
    fprintf(stderr, "hds-kodi-fb: frames=%llu seconds=%.3f fps=%.3f\n",
            (unsigned long long)fb.frames, t - fb.start, (fb.frames - 1) / (t - fb.start));
    fb.report = t;
  }
  pace_frame();
  return real(d, surface);
}

EGLBoolean eglDestroySurface(EGLDisplay d, EGLSurface surface)
{
  EGLBoolean (*real)(EGLDisplay, EGLSurface) = symbol("eglDestroySurface");
  EGLBoolean result = real(d, surface);
  if (surface == fb.surface && result) close_fb();
  return result;
}
