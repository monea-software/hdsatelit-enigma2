#include <hdswin.h>
/* framebufferul Linux nu exista pe Windows: desenul merge prin SDL2 (lib/gdi/sdl.cpp) */
struct fb_bitfield { unsigned offset, length, msb_right; };
struct fb_var_screeninfo { unsigned xres, yres, xres_virtual, yres_virtual, xoffset, yoffset, bits_per_pixel, grayscale; struct fb_bitfield red, green, blue, transp; unsigned nonstd, activate, height, width, accel_flags, pixclock, left_margin, right_margin, upper_margin, lower_margin, hsync_len, vsync_len, sync, vmode, rotate, colorspace, reserved[4]; };
struct fb_fix_screeninfo { char id[16]; unsigned long smem_start; unsigned smem_len, type, type_aux, visual; unsigned short xpanstep, ypanstep, ywrapstep; unsigned line_length; unsigned long mmio_start; unsigned mmio_len, accel; unsigned short capabilities, reserved[2]; };
#define FBIOGET_VSCREENINFO 0x4600
#define FBIOPUT_VSCREENINFO 0x4601
#define FBIOGET_FSCREENINFO 0x4602
#define FBIOPAN_DISPLAY 0x4606
#define FBIOBLANK 0x4611
struct fb_cmap { unsigned start, len; unsigned short *red, *green, *blue, *transp; };
#define FBIOGETCMAP 0x4604
#define FBIOPUTCMAP 0x4605
