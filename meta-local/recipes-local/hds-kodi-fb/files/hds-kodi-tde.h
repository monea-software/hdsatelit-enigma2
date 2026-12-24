/* Copyright (C) 2026 HD Satelit. SPDX-License-Identifier: GPL-2.0-only */
/* Direct public TDE/MMZ ABI, independent of the HiGO decoder/display modules. */
#ifndef HDS_KODI_TDE_H
#define HDS_KODI_TDE_H
#include <sys/mman.h>
struct hds_tde_surface {
  uint32_t physical;
  int32_t format;
  uint32_t height, width, pitch;
  void *palette;
  int32_t ycbcr_palette, alpha255, alpha1555;
  uint8_t alpha0, alpha1;
  uint32_t chroma_physical, chroma_pitch;
};
struct hds_tde_rect { int32_t x, y; uint32_t width, height; };
static struct {
  void *common, *msp, *pixels;
  struct hds_tde_surface source, destination;
  int initialized, opened, active, disabled, format;
  int (*system_init)(void), (*system_close)(void), (*open)(void);
  void (*close)(void);
  void *(*allocate)(uint32_t,uint32_t,char *,char *), *(*map)(uint32_t,uint32_t);
  int (*unmap)(uint32_t), (*release)(uint32_t);
  int32_t (*begin)(void);
  int (*resize)(int32_t,const struct hds_tde_surface *,const struct hds_tde_rect *,
                const struct hds_tde_surface *,const struct hds_tde_rect *);
  int (*end)(int32_t,int,int,uint32_t), (*cancel)(int32_t);
} tde;

static void hds_tde_close(void)
{
  if (tde.opened) tde.close();
  if (tde.pixels) tde.unmap(tde.source.physical);
  if (tde.source.physical) tde.release(tde.source.physical);
  if (tde.initialized) tde.system_close();
  if (tde.msp) dlclose(tde.msp);
  if (tde.common) dlclose(tde.common);
  memset(&tde,0,sizeof(tde));
}

static int hds_tde_open(const struct fb_var_screeninfo *v,
                        const struct fb_fix_screeninfo *f,
                        unsigned width,unsigned height,int format)
{
  const char *phase="loader";
  int result=0;
  tde.common=hds_higo_load("libhi_common.so",RTLD_NOW|RTLD_GLOBAL);
  tde.msp=hds_higo_load("libhi_msp.so",RTLD_NOW|RTLD_GLOBAL);
  if (!tde.common || !tde.msp) goto fail;
#define HDS_TDE(library,field,name) do { *(void **)(&tde.field)=dlsym(tde.library,name); \
                                        if (!tde.field) goto fail; } while (0)
  HDS_TDE(common,system_init,"HI_SYS_Init"); HDS_TDE(common,system_close,"HI_SYS_DeInit");
  HDS_TDE(common,allocate,"HI_MMZ_New"); HDS_TDE(common,map,"HI_MMZ_Map");
  HDS_TDE(common,unmap,"HI_MMZ_Unmap"); HDS_TDE(common,release,"HI_MMZ_Delete");
  HDS_TDE(msp,open,"HI_TDE2_Open"); HDS_TDE(msp,close,"HI_TDE2_Close");
  HDS_TDE(msp,begin,"HI_TDE2_BeginJob"); HDS_TDE(msp,resize,"HI_TDE2_QuickResize");
  HDS_TDE(msp,end,"HI_TDE2_EndJob"); HDS_TDE(msp,cancel,"HI_TDE2_CancelJob");
#undef HDS_TDE
  phase="system";result=tde.system_init();
  if (result) goto fail;
  tde.initialized=1;
  phase="open";result=tde.open();
  if (result) goto fail;
  tde.opened=1;
  const unsigned bytes=format==9?4:2;
  const unsigned pitch=(width*bytes+15)&~15u;
  phase="allocate";
  void *physical=tde.allocate(pitch*height,16,NULL,"hds-kodi-menu");
  if (!physical || (uintptr_t)physical>UINT32_MAX) goto fail;
  tde.source.physical=(uint32_t)(uintptr_t)physical;
  phase="map";tde.pixels=tde.map(tde.source.physical,0);
  if (!tde.pixels || tde.pixels==MAP_FAILED) { tde.pixels=NULL;goto fail; }
  tde.source.width=width;tde.source.height=height;tde.source.pitch=pitch;
  tde.source.format=format==9?20:(format==5?12:4);
  tde.source.alpha255=1;tde.source.alpha1555=format==5;
  tde.source.alpha0=0;tde.source.alpha1=255;
  tde.destination=tde.source;
  tde.destination.width=v->xres;tde.destination.height=v->yres;
  tde.destination.pitch=f->line_length;
  const uint64_t offset=(uint64_t)v->yoffset*f->line_length+(uint64_t)v->xoffset*bytes;
  if ((uint64_t)f->smem_start+offset>UINT32_MAX) goto fail;
  tde.destination.physical=(uint32_t)(f->smem_start+offset);
  tde.format=format;tde.active=1;
  fprintf(stderr,"hds-kodi-fb: direct TDE scaling enabled\n");
  return 1;
fail:
  fprintf(stderr,"hds-kodi-fb: direct TDE unavailable at %s=0x%x, CPU presentation retained\n",phase,(unsigned)result);
  hds_tde_close();
  return 0;
}

static int hds_tde_present(const unsigned char *pixels,GLenum format,unsigned low,unsigned high,
                           const unsigned char *dirty)
{
  if (!tde.active || tde.disabled) return 0;
  const unsigned width=tde.source.width,height=tde.source.height;
  const unsigned bytes=tde.format==9?4:2;
  for (unsigned y=height-high;y<height-low;++y) {
    if (dirty && !dirty[height-1-y]) continue;
    const unsigned char *src=pixels+(size_t)(height-1-y)*width*4;
    unsigned char *dst=(unsigned char *)tde.pixels+(size_t)y*tde.source.pitch;
    if (bytes==4 && format==GL_BGRA_EXT) { memcpy(dst,src,(size_t)width*4);continue; }
    for (unsigned x=0;x<width;++x) {
      const unsigned char *p=src+x*4;
      const unsigned r=p[format==GL_BGRA_EXT?2:0],g=p[1],b=p[format==GL_BGRA_EXT?0:2];
      if (bytes==4) { dst[x*4]=b;dst[x*4+1]=g;dst[x*4+2]=r;dst[x*4+3]=p[3]; }
      else {
        const uint16_t value=tde.format==5
          ? (uint16_t)(((p[3]>>7)<<15)|((r>>3)<<10)|((g>>3)<<5)|(b>>3))
          : (uint16_t)(((r>>3)<<11)|((g>>2)<<5)|(b>>3));
        memcpy(dst+x*2,&value,2);
      }
    }
  }
  const int32_t job=tde.begin();
  int result=job<0?job:0;
  if (!result) {
    const struct hds_tde_rect source={0,0,width,height};
    const struct hds_tde_rect destination={0,0,tde.destination.width,tde.destination.height};
    result=tde.resize(job,&tde.source,&source,&tde.destination,&destination);
    if (result) tde.cancel(job);
    else result=tde.end(job,0,1,100);
  }
  if (!result) return 1;
  /* Close this client's queue before allowing the complete CPU recovery copy. */
  if (tde.opened) { tde.close();tde.opened=0; }
  tde.disabled=1;
  fprintf(stderr,"hds-kodi-fb: direct TDE presentation failed=0x%x, using CPU\n",(unsigned)result);
  return 0;
}
#endif
