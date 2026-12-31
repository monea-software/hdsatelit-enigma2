/* Copyright (C) 2026 HD Satelit. SPDX-License-Identifier: GPL-2.0-only */
/* Private adapter for the manufacturer's public HiGO surface/blit ABI. */
#ifndef HDS_KODI_HIGO_H
#define HDS_KODI_HIGO_H

struct hds_higo_surface {
  int32_t width, height, format;
  uint32_t pitch[3];
  void *physical[3], *virtual_address[3];
  int32_t memory_type, public_palette;
};
struct hds_higo_pixels {
  int32_t format;
  void *data, *physical;
  uint32_t pitch, bytes, offset;
};
struct hds_higo_rect { int32_t x, y, width, height; };
struct hds_higo_options {
  int32_t global_alpha, pixel_alpha, composite, color_key, enable_rop;
  int32_t rop, rop_alpha, scale, rotate, mirror;
};
static struct {
  void *library, *adapter;
  uint32_t source, destination;
  unsigned width, height;
  int initialized, disabled, format;
  int (*init)(void), (*deinit)(void);
  int (*create)(int, int, int, uint32_t *);
  int (*from_memory)(const struct hds_higo_surface *, uint32_t *);
  int (*release)(uint32_t), (*unlock)(uint32_t), (*sync)(uint32_t, int);
  int (*lock)(uint32_t, struct hds_higo_pixels *, int);
  int (*blit)(uint32_t, const struct hds_higo_rect *, uint32_t,
              const struct hds_higo_rect *, const struct hds_higo_options *);
} higo;

static void hds_tde_close(void);
static void hds_higo_close(void)
{
  hds_tde_close();
  if (higo.source) higo.release(higo.source);
  if (higo.destination) higo.release(higo.destination);
  if (higo.initialized) higo.deinit();
  if (higo.library) dlclose(higo.library);
  if (higo.adapter) dlclose(higo.adapter);
  memset(&higo, 0, sizeof(higo));
}

static void *hds_higo_load(const char *name, int mode)
{
  void *library = dlopen(name, mode);
  if (!library) {
    char path[128];
    snprintf(path, sizeof(path), "/usr/lib/hisilicon/%s", name);
    library = dlopen(path, mode);
  }
  return library;
}

#include "hds-kodi-tde.h"

static int hds_higo_open(const struct fb_var_screeninfo *v,
                          const struct fb_fix_screeninfo *f, void *map,
                          unsigned width, unsigned height)
{
  const char *enabled = getenv("HDS_KODI_HIGO");
  if (!enabled || strcmp(enabled, "1") || !f->smem_start ||
      f->smem_start > UINT32_MAX || v->xres > INT32_MAX || v->yres > INT32_MAX)
    return 0;
  int format;
  if (v->bits_per_pixel == 32 && v->red.offset == 16 && v->red.length == 8 &&
      v->green.offset == 8 && v->green.length == 8 && v->blue.offset == 0 &&
      v->blue.length == 8 && v->transp.offset == 24 && v->transp.length == 8)
    format = 9; /* HIGO_PF_8888 */
  else if (v->bits_per_pixel == 16 && v->red.offset == 11 && v->red.length == 5 &&
           v->green.offset == 5 && v->green.length == 6 && v->blue.offset == 0 &&
           v->blue.length == 5 && !v->transp.length)
    format = 7; /* HIGO_PF_565 */
  else if (v->bits_per_pixel == 16 && v->red.offset == 10 && v->red.length == 5 &&
           v->green.offset == 5 && v->green.length == 5 && v->blue.offset == 0 &&
           v->blue.length == 5 && v->transp.offset == 15 && v->transp.length == 1)
    format = 5; /* HIGO_PF_1555, including transparent video areas */
  else return 0;
  higo.library = hds_higo_load("libhigo.so", RTLD_NOW | RTLD_GLOBAL);
  if (!higo.library) {
    /* Some vendor builds leave mutual HiGO/adapter imports out of DT_NEEDED. */
    higo.adapter = hds_higo_load("libhigoadp.so", RTLD_LAZY | RTLD_GLOBAL);
    if (higo.adapter)
      higo.library = hds_higo_load("libhigo.so", RTLD_NOW | RTLD_GLOBAL);
    if (!higo.library || !higo.adapter) {
      const char *error = dlerror();
      fprintf(stderr, "hds-kodi-fb: higo loader: %s\n", error ? error : "missing adapter");
      goto fail;
    }
  }
#define HDS_GO(field, name) do { *(void **)(&higo.field) = dlsym(higo.library, name); \
                                if (!higo.field) goto fail; } while (0)
  HDS_GO(init, "HI_GO_Init"); HDS_GO(deinit, "HI_GO_Deinit");
  HDS_GO(create, "HI_GO_CreateSurface"); HDS_GO(from_memory, "HI_GO_CreateSurfaceFromMem");
  HDS_GO(release, "HI_GO_FreeSurface"); HDS_GO(lock, "HI_GO_LockSurface");
  HDS_GO(unlock, "HI_GO_UnlockSurface"); HDS_GO(sync, "HI_GO_SyncSurface");
  HDS_GO(blit, "HI_GO_Blit");
#undef HDS_GO
  int result = higo.init();
  if (result) {
    fprintf(stderr, "hds-kodi-fb: higo init=0x%x\n", (unsigned)result);
    goto fail;
  }
  higo.initialized = 1;
  result = higo.create((int)width, (int)height, format, &higo.source);
  if (result) {
    fprintf(stderr, "hds-kodi-fb: higo source=0x%x\n", (unsigned)result);
    goto fail;
  }
  const size_t offset = (size_t)v->yoffset * f->line_length +
                        (size_t)v->xoffset * (v->bits_per_pixel / 8);
  if ((uint64_t)f->smem_start + offset > UINT32_MAX) goto fail;
  struct hds_higo_surface target = {0};
  target.width = (int)v->xres; target.height = (int)v->yres; target.format = format;
  target.pitch[0] = f->line_length;
  target.physical[0] = (void *)(uintptr_t)(f->smem_start + offset);
  target.virtual_address[0] = (unsigned char *)map + offset;
  result = higo.from_memory(&target, &higo.destination);
  if (result) {
    fprintf(stderr, "hds-kodi-fb: higo target=0x%x\n", (unsigned)result);
    goto fail;
  }
  higo.width = width; higo.height = height; higo.format = format;
  fprintf(stderr, "hds-kodi-fb: higo TDE scaling enabled\n");
  return 1;
fail:
  fprintf(stderr, "hds-kodi-fb: higo unavailable, trying direct TDE\n");
  hds_higo_close();
  return hds_tde_open(v,f,width,height,format);
}

static int hds_higo_present(const unsigned char *pixels, GLenum format,
                            unsigned low, unsigned high, const unsigned char *dirty)
{
  if (tde.active) return hds_tde_present(pixels,format,low,high,dirty);
  if (!higo.source || higo.disabled) return 0;
  struct hds_higo_pixels data[3] = {{0}};
  const unsigned bytes = higo.format == 9 ? 4 : 2;
  int result = higo.lock(higo.source, data, 1);
  if (result) goto fail;
  if (!data[0].data || data[0].pitch < higo.width * bytes) {
    higo.unlock(higo.source);
    goto fail;
  }
  for (unsigned y = higo.height - high; y < higo.height - low; ++y) {
    if (dirty && !dirty[higo.height - 1 - y]) continue;
    const unsigned char *src = pixels + (size_t)(higo.height - 1 - y) * higo.width * 4;
    unsigned char *dst = (unsigned char *)data[0].data + (size_t)y * data[0].pitch;
    if (higo.format == 9) {
      if (format == GL_BGRA_EXT) memcpy(dst, src, (size_t)higo.width * 4);
      else for (unsigned x = 0; x < higo.width; ++x) {
        dst[x*4] = src[x*4+2]; dst[x*4+1] = src[x*4+1];
        dst[x*4+2] = src[x*4]; dst[x*4+3] = src[x*4+3];
      }
    } else for (unsigned x = 0; x < higo.width; ++x) {
      const unsigned char *p = src + x * 4;
      const unsigned r = p[format == GL_BGRA_EXT ? 2 : 0];
      const unsigned g = p[1], b = p[format == GL_BGRA_EXT ? 0 : 2];
      const uint16_t value = higo.format == 5
          ? (uint16_t)(((p[3] >> 7) << 15) | ((r >> 3) << 10) | ((g >> 3) << 5) | (b >> 3))
          : (uint16_t)(((r >> 3) << 11) | ((g >> 2) << 5) | (b >> 3));
      memcpy(dst + x * 2, &value, 2);
    }
  }
  result = higo.unlock(higo.source);
  if (result) goto fail;
  /* HiGO cannot combine mirror and scale, or scale between pixel formats. */
  const struct hds_higo_options options = {.scale = 1};
  result = higo.blit(higo.source, NULL, higo.destination, NULL, &options);
  if (!result) result = higo.sync(higo.destination, 1);
  if (!result) return 1;
fail:
  fprintf(stderr, "hds-kodi-fb: higo presentation failed=0x%x, using CPU\n", (unsigned)result);
  higo.disabled = 1;
  return 0;
}
#endif
