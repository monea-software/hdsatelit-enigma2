/*
 * Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 */
#ifndef __lib_gdi_hdsanimatie_h
#define __lib_gdi_hdsanimatie_h

/*
 * Window animations drawn by enigma2 (HDSatelit 0.7.4), on receivers whose video board does not do them by itself (without
 * /proc/stb/fb/animation_*: SF8008, Viper 4K and other HiSilicon models; where files exist the board does it, like in
 * OE-Alliance, main/enigma.cpp).
 *
 * How: the desktop (lib/gui/ewidgetdesktop.cpp) composes two screen-sized images in RAM: "before" (what was seen in the window
 * area right before it opened or closed) and "after" (the same area after the change). The gOpcode::hdsAnimatie operation,
 * on the gRC thread (in order with the rest of the drawing), transitions from one to the other in the chosen duration: each frame
 * is written directly to the viewed page, and at the end the area receives exactly the "after" image. Nothing is read from
 * video memory (on SF8008 reading it is ~10 times slower than writing: 8 MB in ~90 ms).
 *
 * Types: 1 fade-in (blend), 2 short slide (new window moves up from a short distance, closing one goes
 * down), 3 slight zoom (new window grows from 92%, closing one shrinks). All with blending and a smooth
 * curve (slowdown towards the end, cubic).
 *
 * ANI1: 4/5 slide right/left, 6/7 slide bottom/top, 8 zoom with fade, 9 centered pop, 10 crossfade.
 * Crossfade uses both composed snapshots at once, like effect 1, without touching live video.
 * New slides and pop keep the other snapshot as background; zoom/pop never exceed 100%.
 * Public IDs 101..107 are separate from the driver IDs 0..14.
 *
 * Time is measured, not counted in frames: a slow receiver renders fewer frames in the same duration; if the first frame alone
 * takes over 60% of the duration, the animation jumps directly to the final image (nothing slower than without animation).
 * A pressed key (main/enigma.cpp, deliverKey) or a new animation stops the ongoing animation: the area immediately receives
 * the final image.
 *
 * Pixels: 32 bits, top byte = opacity (0 = transparent, above image). Blending two pixels where one is transparent
 * preserves the color of the other and changes only the opacity (otherwise the edge would darken in the middle of the
 * transition).
 */

#include <stdint.h>

struct gSurface;

struct gHdsAnimatie
{
	enum { oprita = 0, treptata = 1, alunecare = 2, marire = 3,
		dinDreapta = 4, dinStanga = 5, deJos = 6, deSus = 7, marireTreptata = 8, pop = 9, incrucisata = 10 };
	int fel;
	int durata_ms;
	int inchidere;		/* 1 = window leaving (slide down, zoom out) */
	int x, y, w, h;		/* area, in screen coordinates (the same across all three surfaces) */
	struct gPixmap *inainte, *dupa;	/* references held by gPainter::hdsAnimatie, released in gDC::exec */
};

/* curve: t from [0, duration] -> 0..256, cubic with slowdown towards the end */
int hdsAnimatieCurba(long t_us, long durata_us);

/* blend of two pixels (f = 0: a, f = 256: b), with transparency guarding as above */
uint32_t hdsAnimatieAmesteca(uint32_t a, uint32_t b, unsigned f);

/*
 * One frame: write w x h area to dst (pas_dst pixels per row) from before/after (pas_src pixels per row; pointers already
 * point to the area corner in each surface), at progress p (0..256, already passed through curve). table: space for 2 * w +
 * h integers of 32 bits (scaling and one working row). Pure function, tested on PC and under qemu-arm with NEON
 * (tests/test_animatii_ferestre_an_074.py).
 */
void hdsAnimatieCadru(uint32_t *dst, int pas_dst, const uint32_t *inainte, const uint32_t *dupa, int pas_src, int w, int h,
	int fel, int inchidere, int p, int *tabel);

/*
 * Full animation, on the gRC thread: frames up to duration (or stop), then final image. show(ctx) after each frame
 * (gDC: flush, so the page reaches the screen where needed, e.g., in the PC emulator). Returns the number of frames.
 */
int hdsAnimatieRuleaza(gSurface *ecran, const gSurface *inainte, const gSurface *dupa, const gHdsAnimatie &a,
	void (*arata)(void *), void *ctx);

/* stopping the ongoing animation (any thread): the area immediately receives the final image */
void hdsAnimatieOpreste();

/* Session-only fallback; selection changes advance the generation. */
void hdsAnimatieReincearca();
int hdsAnimatieRezerva();

#endif
