/*
 * Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 */
#ifndef __lib_gdi_desennetezit_h
#define __lib_gdi_desennetezit_h

/*
 * Anti-aliased drawing (with smooth edges, no steps) on 32-bit surfaces.
 *
 * Shapes: thick line with round ends, arc with thickness (straight or round ends), ring, filled circle,
 * filled polygon, rectangle with rounded corners and optional gradient.
 * Each pixel receives a coverage between 0 and 1 calculated from the signed distance from
 * the pixel center to the shape edge (coverage = 0.5 - distance, clamped to 0..1), then blended once with
 * what was underneath ("over", straight alpha, on all four channels, no gamma, as in ecranpornire.cpp).
 *
 * Conventions (same as fillRect):
 *  - pixel i covers [i, i+1], so its center is i + 0.5; fillCircle(5, 5, 5) fills exactly 10x10;
 *  - color is a gRGB where byte a is TRANSPARENCY (0 = opaque, 255 = invisible), as in
 *    skin (#80rrggbb = half transparent); in surface the top byte is opacity (gpixmap.cpp:222);
 *  - angles are in degrees, 0 = to the right, positive = clockwise ON SCREEN (y increases
 *    downwards), as in SVG and browser canvas: 90 = down, 180 = to the left, 270 = up.
 *
 * No shape writes outside the surface and the clipping area: boundaries are clipped first in floating point,
 * only then converted to integers. Nonsense inputs (NaN, infinity, thickness or circle radius
 * <= 0, rectangle radius < 0, coordinates over +-1,000,000, polygon with less than 3 vertices or over
 * 4096) draw nothing.
 *
 * Drawing is done on the gRC thread (gDC::exec, opcode gOpcode::desenNetezit), in the same queue as fill, blit and
 * text, so the order relative to fillRect is preserved and nothing writes to the canvas while gRC copies it to the screen.
 */

#include <vector>
#include <lib/gdi/gpixmap.h>
#include <lib/gdi/region.h>

struct gDesenNetezit
{
	enum
	{
		linie = 1,		/* x0,y0 -> x1,y1, grosime, capete rotunde */
		arc = 2,		/* center x0,y0, midline radius, thickness, start and unghi_arc in degrees */
		disc = 3,		/* centru x0,y0, raza */
		poligon = 4,		/* puncte = x,y,x,y,... */
		dreptunghi = 5	/* x0,y0 -> x1,y1, corner radius */
	};
	int forma;
	float x0, y0, x1, y1;
	float raza, grosime;
	float start, unghi_arc;	/* unghi_arc with sign; |unghi_arc| >= 360 = full ring */
	int capete_rotunde;	/* arc only: 1 = round ends, 0 = straight ends (clipped to radius) */
	std::vector<float> puncte;
	gRGB culoare;
	std::vector<gRGB> gradient;	/* rectangle only: 2 or 3 colors */
	int gradient_vertical, culoare_pictor;	/* culoare_pictor: 1 = painter's text color, 2 = its background color */
	/* rectangle only: rounded corners (1 top-left, 2 top-right, 4 bottom-left, 8 bottom-right, like RADIUS_* from
	   ewidget.h); others remain straight. 15 = all, as before. */
	int colturi;
	/* Zero length keeps the gradient relative to the shape. Otherwise use this independent interval. */
	float gradient_lungime, gradient_decalaj;

	gDesenNetezit(): forma(0), x0(0), y0(0), x1(0), y1(0), raza(0), grosime(0), start(0), unghi_arc(0),
		capete_rotunde(1), gradient_vertical(0), culoare_pictor(0), colturi(15), gradient_lungime(0), gradient_decalaj(0)
	{
	}
};

/* Draws the shape on the surface, only inside the clipping area, with the shape moved by `offset`
   (gDC's m_current_offset, as in fill). Surfaces that do not have 32 bits per pixel are left untouched. */
void deseneazaNetezit(gSurface *suprafata, const gRegion &taiere, const ePoint &offset, const gDesenNetezit &d);

/* Rectangle containing everything the shape can reach (with anti-aliased edge), clipped to `limite`.
   Empty if the shape draws nothing. Used by eCanvas to invalidate only what is necessary. */
eRect margineDesenNetezit(const gDesenNetezit &d, const eRect &limite);

#endif
