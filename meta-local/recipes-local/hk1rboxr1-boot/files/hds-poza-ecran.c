/* Copyright (C) 2026 moneasoftware.com & hdsatelit.com
 * SPDX-License-Identifier: GPL-2.0-only
 *
 * hds-poza-ecran FILE (RBX2212A, 23.12.2026): puts a picture as large as the screen (4 bytes a point, blue green red x) on it all at once.
 * Written straight into /dev/fb0 the start picture was seen drawn from the top down: eight million bytes take longer than a picture of the
 * screen, and the kernel carries what is written there to the screen by itself, some 50 ms later. Here the picture is written in a memory of
 * our own, which the chip then shows from one picture of the screen to the next; behind it the memory of /dev/fb0 gets the same picture and is
 * put back, so whatever draws there afterwards works as before. Kernel interface only, no library. Answers 0 when the picture is on the screen;
 * anything else = the caller writes it in /dev/fb0 as before (another board, or the interface already owns the screen).
 */
#include <drm/drm.h>
#include <drm/drm_fourcc.h>
#include <drm/drm_mode.h>
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <unistd.h>

static int f;

static int cere(unsigned long ce, void *arg)
{
	int r;
	do
		r = ioctl(f, ce, arg);
	while (r < 0 && (errno == EINTR || errno == EAGAIN));
	return r;
}

static uint8_t *harta(uint32_t maner, size_t cat)
{
	struct drm_mode_map_dumb m = { .handle = maner };
	if (cere(DRM_IOCTL_MODE_MAP_DUMB, &m) < 0)
		return NULL;
	void *p = mmap(NULL, cat, PROT_READ | PROT_WRITE, MAP_SHARED, f, m.offset);
	return p == MAP_FAILED ? NULL : p;
}

int main(int argc, char **argv)
{
	if (argc != 2 || (f = open("/dev/dri/card0", O_RDWR | O_CLOEXEC)) < 0)
		return 1;
	uint32_t crtc[8], fbs[1], con[8], enc[1];
	struct drm_mode_card_res r = { .crtc_id_ptr = (uintptr_t)crtc, .count_crtcs = 8, .connector_id_ptr = (uintptr_t)con, .count_connectors = 8,
		.fb_id_ptr = (uintptr_t)fbs, .encoder_id_ptr = (uintptr_t)enc };
	struct drm_mode_crtc c;
	if (cere(DRM_IOCTL_MODE_GETRESOURCES, &r) < 0 || !r.count_crtcs || r.count_crtcs > 8)
		return 1;
	memset(&c, 0, sizeof(c));
	c.crtc_id = crtc[0];
	if (cere(DRM_IOCTL_MODE_GETCRTC, &c) < 0 || !c.mode_valid || !c.fb_id)
		return 1;

	/* what is on the screen now: the memory of /dev/fb0 */
	struct drm_mode_fb_cmd2 v;
	memset(&v, 0, sizeof(v));
	v.fb_id = c.fb_id;
	if (cere(DRM_IOCTL_MODE_GETFB2, &v) < 0 || !v.handles[0] || v.pixel_format != DRM_FORMAT_XRGB8888 || v.width != c.mode.hdisplay || v.height != c.mode.vdisplay)
		return 1;
	const size_t rand = (size_t)v.width * 4, tot = rand * v.height;
	uint8_t *pe_ecran = harta(v.handles[0], (size_t)v.pitches[0] * v.height);

	int p = open(argv[1], O_RDONLY | O_CLOEXEC), fb0 = open("/dev/fb0", O_WRONLY | O_CLOEXEC);
	if (!pe_ecran || p < 0 || fb0 < 0 || lseek(p, 0, SEEK_END) != (off_t)tot)
		return 1;
	const uint8_t *poza = mmap(NULL, tot, PROT_READ, MAP_PRIVATE | MAP_POPULATE, p, 0);
	struct drm_mode_create_dumb d = { .width = v.width, .height = v.height, .bpp = 32 };
	if (poza == MAP_FAILED || cere(DRM_IOCTL_MODE_CREATE_DUMB, &d) < 0)
		return 1;
	uint8_t *noua = harta(d.handle, d.size);
	struct drm_mode_fb_cmd2 n = { .width = v.width, .height = v.height, .pixel_format = DRM_FORMAT_XRGB8888, .handles = { d.handle }, .pitches = { d.pitch } };
	if (!noua || cere(DRM_IOCTL_MODE_ADDFB2, &n) < 0)
		return 1;
	for (uint32_t y = 0; y < v.height; ++y)
		memcpy(noua + (size_t)y * d.pitch, poza + y * rand, rand);

	/* the plane that shows it now (the first one with that memory) */
	uint32_t plane[16];
	struct drm_set_client_cap toate = { DRM_CLIENT_CAP_UNIVERSAL_PLANES, 1 };
	struct drm_mode_get_plane_res pr = { .plane_id_ptr = (uintptr_t)plane, .count_planes = 16 };
	if (cere(DRM_IOCTL_SET_CLIENT_CAP, &toate) < 0 || cere(DRM_IOCTL_MODE_GETPLANERESOURCES, &pr) < 0)
		return 1;
	struct drm_mode_set_plane s = { .crtc_id = c.crtc_id, .fb_id = n.fb_id, .crtc_w = v.width, .crtc_h = v.height, .src_w = v.width << 16, .src_h = v.height << 16 };
	for (uint32_t i = 0; i < pr.count_planes && i < 16 && !s.plane_id; ++i) {
		struct drm_mode_get_plane g = { .plane_id = plane[i] };
		if (!cere(DRM_IOCTL_MODE_GETPLANE, &g) && g.fb_id == c.fb_id)
			s.plane_id = plane[i];
	}
	if (!s.plane_id || cere(DRM_IOCTL_MODE_SETPLANE, &s) < 0) /* returns after the screen has taken it */
		return 1;

	/* behind it: the copy that programs see in /dev/fb0, then its memory on the screen */
	size_t scris = 0;
	while (scris < tot) {
		ssize_t k = write(fb0, poza + scris, tot - scris);
		if (k <= 0)
			break;
		scris += k;
	}
	for (uint32_t y = 0; y < v.height; ++y)
		memcpy(pe_ecran + (size_t)y * v.pitches[0], poza + y * rand, rand);
	s.fb_id = c.fb_id;
	cere(DRM_IOCTL_MODE_SETPLANE, &s);
	return 0; /* the kernel takes the screen back, with the same picture in its memory */
}
