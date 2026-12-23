/*
 * Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 *
 * Startup screen made from user photo, and signature written over the startup photo.
 *
 * Full path: image (from USB or uploaded via web interface) -> 1920x1080 surface filled and
 * symmetrically cropped, no distortion -> (only if a line is requested: bottom strip darkened as needed and
 * line written over it) -> MPEG-2 encoder (saveMVI in lib/gdi/emvi.h, the only place where BGRA -> Y/Cb/Cr
 * plane conversion occurs) -> requested file.
 *
 * The image no longer writes any lines on pictures: the line with sites and image version is drawn on the OSD,
 * over the picture placed by showiframe, while the interface loads (deseneazaSemnaturaPornire, at the end of the
 * file, called from Components/HdsSemnaturaPornire.py). The line written on the picture remains for a specific
 * given text: HdsRegular 34 px, centered, letters ending 44 pixels from the bottom edge, soft shadow underneath,
 * strip determined by the brightest pixel under the letters (not by the band average) and a thin dark
 * outline, so it is readable over any picture.
 *
 * What was found by reading the surrounding code, so it doesn't have to be searched for again:
 *  - ePicLoad is NOT used: resizePic() frames the whole picture and leaves bars instead of cropping
 *    (picload.cpp 764-785), its settings can only be set via setPara(PyObject*), so not from C++, and
 *    getData() counts top and bottom bars with ox instead of max_x (picload.cpp 1006 and 1045), so
 *    for an even narrower or shorter picture, the bars come out wrong.
 *  - loadJPG and loadPNG can return 8 bits per pixel: black-and-white pictures (epng.cpp 208) and PNG with palette (epng.cpp
 *    67-68). Pixel reading treats them specifically, otherwise a black-and-white picture would come out garbled.
 *  - Text is drawn with eTextPara, not gPainter: gPainter commands enter a queue to the gRC thread
 *    (grc.cpp 54-92) and their completion cannot be awaited; eTextPara::blit draws on the spot.
 *  - eTextPara::blit does not blend with what is underneath, but writes a color already blended between
 *    background and text (font.cpp 736-757), so the text is first drawn on a white-on-black draft and only the
 *    coverage is taken from it, from the red byte; full coverage there is 239, not 255.
 *  - A freshly created gDC has an EMPTY clipping area (grc.cpp 602-605), and blit performs
 *    "clip = dc.getClip() & area" (font.cpp 765): without setting the clipping area, nothing would be drawn.
 *  - Picture size is read from the header (JPEG SOFn, PNG IHDR) BEFORE decoding: a huge picture would require an
 *    allocation that might fail, and a failed new would take enigma2 down with it.
 *  - Pictures taken with the phone held vertically come out sideways: it is rotated according to the EXIF tag (picexif.cpp
 *    430-431 holds the number 1..8 in m_exifinfo->Orient).
 */

#include <lib/gdi/ecranpornire.h>

#include <vector>
#include <math.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

#include <lib/base/eerror.h>
#include <lib/gdi/emvi.h>
#include <lib/gdi/epng.h>
#include <lib/gdi/font.h>
#include <lib/gdi/gfont.h>
#include <lib/gdi/gmaindc.h>
#include <lib/gdi/grc.h>
#include <lib/gdi/mpeg2intra.h>
#include <lib/gdi/picexif.h>
#include <lib/gdi/region.h>
#include <lib/gui/ewidget.h>
#include <lib/gui/ewidgetdesktop.h>

/* boot screen size: same as for pre-made screens and as in the MPEG-2 header */
static const int LATIME = mpeg2intra::LATIME;
static const int INALTIME = mpeg2intra::INALTIME;

/* bottom line, measured on screens made with compune-modern.py */
static const int MARIME_FONT = 34;
static const int LITERE_DE_JOS = 44;		/* from the bottom edge to under the letters */
/* Draft where the line is drawn: 96 pixels. DO NOT shrink. The text baseline falls at the
   font ascent height (around 27 pixels), so letters end around 35, and the blurred
   shadow extends another 15 pixels around them: there is room both above and below. */
static const int INALTIME_FASIE = 96;
static const int RAZA_UMBRA = 5;		/* three passes with this radius = a blur like sigma 6 */
static const int UMBRA_TARIE = 220;
static const int TEXT_TARIE = 245;
static const int TEXT_B = 246, TEXT_G = 226, TEXT_R = 214;

/* Dark outline of letters: letter map widened with a small disc (DISC_CONTUR, below) and blended
   towards black. Pixels glued to letters always come out dark, so letters are readable even on a
   very busy picture (stripes, leaves, crowd), not just on a bright one. On a dark picture, it is not
   visible. */
static const int CONTUR_TARIE = 255;
static const int RAZA_CONTUR = 2;

/* Dark strip under text: only if the picture is bright where the letters and their shadow fall, and only as much
   as needed (see umbreste_fasia). The color and smooth transition are those from compune-modern.py. */
static const int FASIE_SUS = 160;		/* from the bottom edge: where the smooth transition begins */
static const int FASIE_PLIN = 80;		/* from the bottom edge: where it is full */
static const int FASIE_B = 18, FASIE_G = 8, FASIE_R = 4;
static const int FASIE_CEL_MAI_DESCHIS = 18;	/* the largest channel of the strip color */
/* How bright any channel of any pixel around the letters can remain after the strip. Letters come out (205,
   217, 237), with relative luminance 0.687; a gray of 77 (target plus 1, from the division that truncates) has
   0.074, so the worst case is (0.687 + 0.05) / (0.074 + 0.05) = 5.9:1, above the 4.5:1 required by WCAG AA.
   Not 88 (4.9:1 on paper): MPEG-2 encoding takes a little from the letters (chroma halved) and adds 3-4
   steps of noise to the background, and at 88 a uniform gray of 100 reached the TV at 4.3:1. Measured
   on test patterns and the unpacked frame. */
static const int FASIE_TINTA = 76;
/* up to where the picture light is measured around the letters: how much the shadow extends (3 passes with radius 5), plus 1 */
static const int MARGINE_LITERE = 3 * RAZA_UMBRA + 1;

/* beyond this, better quantization cannot be requested: the file must fit in showiframe */
static const int MARIME_MAXIMA = 400 * 1024;

static const int FEL_JPEG = 1;
static const int FEL_PNG = 2;

/* full coverage of a glyph, as written by eTextPara::blit on 32 bits: BLEND(0,255,240) */
static const int ACOPERIRE_PLINA = 239;

/* ------------------------------------------------------- picture measurement, before decoding */

/* Picture size, read from header, without decoding anything. Returns 0, or the code from ecranpornire.h. */
static int masoara_fisierul(const char *cale, int &latime, int &inaltime, int &fel)
{
	unsigned char cap[32];
	FILE *f = fopen(cale, "rb");
	if (!f)
		return -1;
	size_t citit = fread(cap, 1, sizeof(cap), f);
	if (citit < 24)
	{
		fclose(f);
		return -2;
	}
	static const unsigned char semn_png[8] = { 0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A };
	if (!memcmp(cap, semn_png, sizeof(semn_png)) && !memcmp(cap + 12, "IHDR", 4))
	{
		/* read as unsigned: cap[16] << 24 on int would be signed overflow (undefined behavior) right in
		   the safety gate. PNG allows up to 2^31-1 per side; beyond that, we refuse. */
		unsigned int lw = ((unsigned int)cap[16] << 24) | ((unsigned int)cap[17] << 16)
			| ((unsigned int)cap[18] << 8) | cap[19];
		unsigned int lh = ((unsigned int)cap[20] << 24) | ((unsigned int)cap[21] << 16)
			| ((unsigned int)cap[22] << 8) | cap[23];
		fel = FEL_PNG;
		fclose(f);
		if (lw < 1 || lh < 1 || lw > 0x7fffffffu || lh > 0x7fffffffu)
			return -2;
		latime = (int)lw;
		inaltime = (int)lh;
		return 0;
	}
	if (cap[0] != 0xFF || cap[1] != 0xD8)
	{
		fclose(f);
		return -2;
	}
	/* JPEG: jump from segment to segment until the first SOFn, which carries the size. Marker synchronization
	   is IDENTICAL to next_marker from libjpeg (jdmarker.c), otherwise the scanner and decoder could read different
	   sizes: a true marker is 0xFF followed by its code; bytes that are not 0xFF are skipped, padding 0xFFs
	   are swallowed, and a 0x00 after 0xFF is a hidden byte (FF00) in the image data, not a marker. Without
	   this, a specially crafted file would place the bytes of a fake SOF AFTER a segment WITHOUT a preceding
	   0xFF, and the scanner would believe it while libjpeg would have decoded a different size, and the gate
	   would have been built on false figures (verificare-siguranta.md, G2a). */
	if (fseek(f, 2, SEEK_SET))
	{
		fclose(f);
		return -1;
	}
	for (;;)
	{
		int c = fgetc(f);
		while (c != 0xFF)		/* skip everything that is not 0xFF (junk before the marker) */
		{
			if (c == EOF)
			{
				fclose(f);
				return -2;
			}
			c = fgetc(f);
		}
		do				/* swallow padding 0xFFs between markers */
			c = fgetc(f);
		while (c == 0xFF);
		if (c == EOF)
		{
			fclose(f);
			return -2;
		}
		if (c == 0x00)
			continue;		/* FF00: hidden byte in data, not a marker */
		int marcaj = c;
		if (marcaj == 0x01 || (marcaj >= 0xD0 && marcaj <= 0xD8))
			continue;		/* TEM, RSTn, SOI: markers without content */
		if (marcaj == 0xD9 || marcaj == 0xDA)
			break;			/* EOI / SOS: the actual picture has started, SOFn will not come */
		unsigned char lungime[2];
		if (fread(lungime, 1, 2, f) != 2)
			break;
		int lung = (lungime[0] << 8) | lungime[1];
		if (lung < 2)
			break;
		/* SOF0..SOF15 carry the size; C4 = DHT, C8 = JPG, CC = DAC are not SOF. Progressive is SOF2 (C2). */
		bool sofn = marcaj >= 0xC0 && marcaj <= 0xCF
			&& marcaj != 0xC4 && marcaj != 0xC8 && marcaj != 0xCC;
		if (sofn)
		{
			unsigned char masura[5];
			if (lung < 7 || fread(masura, 1, 5, f) != 5)
				break;
			inaltime = (masura[1] << 8) | masura[2];
			latime = (masura[3] << 8) | masura[4];
			fel = FEL_JPEG;
			fclose(f);
			return (latime > 0 && inaltime > 0) ? 0 : -2;
		}
		if (fseek(f, lung - 2, SEEK_CUR))
			break;
	}
	fclose(f);
	return -2;
}

/* How the picture should be viewed, according to the EXIF tag (1..8; 1 or missing = as is in the file). */
static int orientarea_pozei(const char *cale, int fel)
{
	if (fel != FEL_JPEG)
		return 1;
	int orient = 1;
	Cexif exif;
	if (exif.DecodeExif(cale, 0))
	{
		if (exif.m_exifinfo->IsExif && exif.m_exifinfo->Orient >= 1 && exif.m_exifinfo->Orient <= 8)
			orient = exif.m_exifinfo->Orient;
		exif.ClearExif();
	}
	return orient;
}

/* ------------------------------------------------------- picture, scaled to screen size */

/* A pixel from the decoded picture, whatever it may be: 32-bit B,G,R,A, 8-bit with palette, or 8-bit gray. */
static inline void ia_pixelul(const gSurface *s, const unsigned char *rand, int x, int &b, int &g, int &r)
{
	if (s->bypp >= 4)
	{
		const unsigned char *p = rand + x * s->bypp;
		b = p[0];
		g = p[1];
		r = p[2];
		return;
	}
	int v = rand[x * s->bypp];
	if (s->clut.data && v < s->clut.colors)
	{
		b = s->clut.data[v].b;
		g = s->clut.data[v].g;
		r = s->clut.data[v].r;
		return;
	}
	b = g = r = v;
}

/* From the position as the picture is seen (after EXIF) to the position in the file. The eight orientations
   are only mirrors and quarter-turns, so only indices change, without any intermediate picture. */
static inline void catre_sursa(int orient, int rw, int rh, int lx, int ly, int &rx, int &ry)
{
	switch (orient)
	{
	case 2: rx = rw - 1 - lx; ry = ly; break;
	case 3: rx = rw - 1 - lx; ry = rh - 1 - ly; break;
	case 4: rx = lx; ry = rh - 1 - ly; break;
	case 5: rx = ly; ry = lx; break;
	/* 6 = "row 0 is on the right, column 0 is top" (phone held vertically, most frequent value);
	   8 = "row 0 is on the left, column 0 is bottom". Do not confuse them: the picture would
	   come out rotated 180 degrees. */
	case 6: rx = ly; ry = rh - 1 - lx; break;
	case 7: rx = rw - 1 - ly; ry = rh - 1 - lx; break;
	case 8: rx = rw - 1 - ly; ry = lx; break;
	default: rx = lx; ry = ly; break;
	}
}

static inline void ia_logic(const gSurface *ss, int orient, int rw, int rh, int lx, int ly,
	int &b, int &g, int &r)
{
	int rx = 0, ry = 0;
	catre_sursa(orient, rw, rh, lx, ly, rx, ry);
	const unsigned char *rand = ((const unsigned char *)ss->data) + (long)ry * ss->stride;
	ia_pixelul(ss, rand, rx, b, g, r);
}

/* Shrinking: each screen pixel is the average of the picture pixels that fall into it. This way, the steps and
   flickering that would result from taking one pixel out of four do not appear. */
static void micsoreaza(const gSurface *ss, gSurface *ts, int orient, int rw, int rh,
	int cx, int cy, int cw, int ch)
{
	int tw = ts->x, th = ts->y;
	for (int y = 0; y < th; y++)
	{
		int ly0 = cy + (int)(((long long)y * ch) / th);
		int ly1 = cy + (int)(((long long)(y + 1) * ch) / th);
		if (ly1 <= ly0)
			ly1 = ly0 + 1;
		unsigned char *dst = ((unsigned char *)ts->data) + (long)y * ts->stride;
		for (int x = 0; x < tw; x++)
		{
			int lx0 = cx + (int)(((long long)x * cw) / tw);
			int lx1 = cx + (int)(((long long)(x + 1) * cw) / tw);
			if (lx1 <= lx0)
				lx1 = lx0 + 1;
			int rx0, ry0, rx1, ry1;
			catre_sursa(orient, rw, rh, lx0, ly0, rx0, ry0);
			catre_sursa(orient, rw, rh, lx1 - 1, ly1 - 1, rx1, ry1);
			if (rx1 < rx0) { int t = rx0; rx0 = rx1; rx1 = t; }
			if (ry1 < ry0) { int t = ry0; ry0 = ry1; ry1 = t; }
			unsigned int sb = 0, sg = 0, sr = 0, n = 0;
			for (int sy = ry0; sy <= ry1; sy++)
			{
				const unsigned char *rand = ((const unsigned char *)ss->data) + (long)sy * ss->stride;
				for (int sx = rx0; sx <= rx1; sx++)
				{
					int b, g, r;
					ia_pixelul(ss, rand, sx, b, g, r);
					sb += b;
					sg += g;
					sr += r;
					n++;
				}
			}
			unsigned char *p = dst + x * 4;
			p[0] = (unsigned char)(sb / n);
			p[1] = (unsigned char)(sg / n);
			p[2] = (unsigned char)(sr / n);
			p[3] = 0xFF;
		}
	}
}

/* Enlarging (picture smaller than screen): blend between the four neighboring pixels, so squares do not appear. */
static void mareste(const gSurface *ss, gSurface *ts, int orient, int rw, int rh,
	int cx, int cy, int cw, int ch)
{
	int tw = ts->x, th = ts->y;
	for (int y = 0; y < th; y++)
	{
		long long fy = (((long long)(2 * y + 1) * ch * 32768) / th) - 32768;
		if (fy < 0)
			fy = 0;
		if (fy > ((long long)(ch - 1) << 16))
			fy = (long long)(ch - 1) << 16;
		int ly0 = (int)(fy >> 16);
		int wy = (int)(fy & 0xFFFF);
		int ly1 = (ly0 + 1 < ch) ? ly0 + 1 : ly0;
		unsigned char *dst = ((unsigned char *)ts->data) + (long)y * ts->stride;
		for (int x = 0; x < tw; x++)
		{
			long long fx = (((long long)(2 * x + 1) * cw * 32768) / tw) - 32768;
			if (fx < 0)
				fx = 0;
			if (fx > ((long long)(cw - 1) << 16))
				fx = (long long)(cw - 1) << 16;
			int lx0 = (int)(fx >> 16);
			int wx = (int)(fx & 0xFFFF);
			int lx1 = (lx0 + 1 < cw) ? lx0 + 1 : lx0;
			int b00, g00, r00, b01, g01, r01, b10, g10, r10, b11, g11, r11;
			ia_logic(ss, orient, rw, rh, cx + lx0, cy + ly0, b00, g00, r00);
			ia_logic(ss, orient, rw, rh, cx + lx1, cy + ly0, b01, g01, r01);
			ia_logic(ss, orient, rw, rh, cx + lx0, cy + ly1, b10, g10, r10);
			ia_logic(ss, orient, rw, rh, cx + lx1, cy + ly1, b11, g11, r11);
			unsigned char *p = dst + x * 4;
			p[0] = (unsigned char)((((b00 * (65536 - wx) + b01 * wx) >> 16) * (65536 - wy)
				+ ((b10 * (65536 - wx) + b11 * wx) >> 16) * wy) >> 16);
			p[1] = (unsigned char)((((g00 * (65536 - wx) + g01 * wx) >> 16) * (65536 - wy)
				+ ((g10 * (65536 - wx) + g11 * wx) >> 16) * wy) >> 16);
			p[2] = (unsigned char)((((r00 * (65536 - wx) + r01 * wx) >> 16) * (65536 - wy)
				+ ((r10 * (65536 - wx) + r11 * wx) >> 16) * wy) >> 16);
			p[3] = 0xFF;
		}
	}
}

/* Picture fills the whole screen, without distortion: the 16:9 piece in the middle is kept, and what exceeds
   is cut in equal parts. This is what the computer tool (compune-modern.py) does, no black bars. */
static void umple_si_decupeaza(gPixmap &sursa, gPixmap &tinta, int orient)
{
	const gSurface *ss = sursa.surface;
	gSurface *ts = tinta.surface;
	int rw = ss->x, rh = ss->y;
	int lw = (orient >= 5) ? rh : rw;	/* size as the picture is seen */
	int lh = (orient >= 5) ? rw : rh;
	int tw = ts->x, th = ts->y;
	int cw = lw, ch = lh;
	if ((long long)lw * th > (long long)lh * tw)
		cw = (int)(((long long)lh * tw) / th);	/* wider: cut from left and right */
	else
		ch = (int)(((long long)lw * th) / tw);	/* taller: cut from top and bottom */
	if (cw < 1)
		cw = 1;
	if (ch < 1)
		ch = 1;
	int cx = (lw - cw) / 2, cy = (lh - ch) / 2;
	if (cw >= tw)
		micsoreaza(ss, ts, orient, rw, rh, cx, cy, cw, ch);
	else
		mareste(ss, ts, orient, rw, rh, cx, cy, cw, ch);
}

/* ------------------------------------------------------- bottom strip and bottom row */

/* The bottom strip is darkened only if the picture is bright RIGHT THERE where the letters and their shadow
   fall (rectangle x0..x1, y0..y1 on screen), and only as much as needed to read the line. The
   brightest channel of ANY pixel in the rectangle is taken, not the average: a bright spot exactly under the
   letters (a lamp, snow, a white wall) does not move the average of a dark band, but erases the letters (measured: 1.26:1
   with average). Nor does an average on patches suffice: for fine black-and-white
   stripes the average is 127, but half the pixels near the letters are white. The
   largest channel, not BT.601 luma: a clean green has luma 149, but looks much brighter. If all channels fall
   below FASIE_TINTA, any color reaches there. The intensity is calculated
   from the target: how much must be blended towards the strip color so that the brightest channel drops to
   FASIE_TINTA. Below the target, nothing is added; above it, exactly as much as needed. On the computer, the top edge
   of the strip is blurred with a Gaussian; here it is a smooth transition, which looks the same. */
static void umbreste_fasia(gSurface *s, int x0, int y0, int x1, int y1)
{
	int inaltime = s->y, latime = s->x;
	if (x0 < 0)
		x0 = 0;
	if (y0 < 0)
		y0 = 0;
	if (x1 > latime - 1)
		x1 = latime - 1;
	if (y1 > inaltime - 1)
		y1 = inaltime - 1;
	int varf = 0;
	for (int y = y0; y <= y1; y++)
	{
		const unsigned char *rand = ((const unsigned char *)s->data) + (long)y * s->stride;
		for (int x = x0; x <= x1; x++)
		{
			const unsigned char *p = rand + x * 4;
			if (p[0] > varf)
				varf = p[0];
			if (p[1] > varf)
				varf = p[1];
			if (p[2] > varf)
				varf = p[2];
		}
	}
	if (varf <= FASIE_TINTA)
		return;
	/* rounded up; the blend below cuts towards zero, so the channel comes out at most 1 above the target */
	int tarie = (255 * (varf - FASIE_TINTA) + (varf - FASIE_CEL_MAI_DESCHIS) - 1)
		/ (varf - FASIE_CEL_MAI_DESCHIS);
	if (tarie > 255)
		tarie = 255;
	/* letters and their shadow all sit in the full part: if the rectangle starts higher, the smooth transition
	   also moves up */
	int plin = inaltime - FASIE_PLIN;
	if (y0 < plin)
		plin = y0;
	int sus = plin - (FASIE_SUS - FASIE_PLIN);
	if (sus < 0)
		sus = 0;
	for (int y = sus; y < inaltime; y++)
	{
		int a = (y >= plin) ? tarie : tarie * (y - sus) / (plin - sus);
		if (a <= 0)
			continue;
		unsigned char *rand = ((unsigned char *)s->data) + (long)y * s->stride;
		for (int x = 0; x < latime; x++)
		{
			unsigned char *p = rand + x * 4;
			p[0] = (unsigned char)(p[0] + (FASIE_B - p[0]) * a / 255);
			p[1] = (unsigned char)(p[1] + (FASIE_G - p[1]) * a / 255);
			p[2] = (unsigned char)(p[2] + (FASIE_R - p[2]) * a / 255);
		}
	}
}

/* Blur: three passes with the average on a window, like a Gaussian of sigma 6, so the text shadow is
   soft even on a busy picture. */
static void estompeaza(unsigned char *harta, unsigned char *ajutor, int latime, int inaltime, int raza)
{
	int fereastra = 2 * raza + 1;
	for (int trecere = 0; trecere < 3; trecere++)
	{
		for (int y = 0; y < inaltime; y++)
		{
			const unsigned char *rand = harta + (long)y * latime;
			unsigned char *iesire = ajutor + (long)y * latime;
			int suma = 0;
			for (int x = -raza; x <= raza; x++)
				suma += rand[x < 0 ? 0 : (x >= latime ? latime - 1 : x)];
			for (int x = 0; x < latime; x++)
			{
				iesire[x] = (unsigned char)(suma / fereastra);
				int iese = x - raza, intra = x + raza + 1;
				suma -= rand[iese < 0 ? 0 : iese];
				suma += rand[intra >= latime ? latime - 1 : intra];
			}
		}
		for (int x = 0; x < latime; x++)
		{
			int suma = 0;
			for (int y = -raza; y <= raza; y++)
				suma += ajutor[(long)(y < 0 ? 0 : (y >= inaltime ? inaltime - 1 : y)) * latime + x];
			for (int y = 0; y < inaltime; y++)
			{
				harta[(long)y * latime + x] = (unsigned char)(suma / fereastra);
				int iese = y - raza, intra = y + raza + 1;
				suma -= ajutor[(long)(iese < 0 ? 0 : iese) * latime + x];
				suma += ajutor[(long)(intra >= inaltime ? inaltime - 1 : intra) * latime + x];
			}
		}
	}
}

/* The disc with which the letter map is widened to create the outline: displacement and weight (out of
   256). Full up to a pixel and a half from the letter edge, then a soft edge up to RAZA_CONTUR, so the
   outline edge does not come out in steps. */
struct PunctDisc
{
	int dx, dy, greutate;
};
static const PunctDisc DISC_CONTUR[] = {
	{ 0, 0, 256 }, { -1, 0, 256 }, { 1, 0, 256 }, { 0, -1, 256 }, { 0, 1, 256 },
	{ -1, -1, 256 }, { 1, -1, 256 }, { -1, 1, 256 }, { 1, 1, 256 },
	{ -2, 0, 128 }, { 2, 0, 128 }, { 0, -2, 128 }, { 0, 2, 128 },
	{ -2, -1, 64 }, { -2, 1, 64 }, { 2, -1, 64 }, { 2, 1, 64 },
	{ -1, -2, 64 }, { 1, -2, 64 }, { -1, 2, 64 }, { 1, 2, 64 },
};

/* Bottom line, centered. Text is drawn first alone, white on black, on a separate draft, because eTextPara::blit
   does not blend with what was underneath (font.cpp 736-757): drawn directly over the picture would leave an
   outline of the given background color. From the draft, only how strongly the letters cover each pixel
   (map) is taken, and with it, it is placed over the picture, in order: the strip (measured under the letters),
   soft shadow, dark outline, text. */
static int scrie_randul_de_jos(gPixmap &ecran, const std::string &text)
{
	if (!fontRenderClass::getInstance())
	{
		eDebug("[EcranPornire] the font engine is not up");
		return -6;
	}
	gSurface *es = ecran.surface;
	ePtr<gPixmap> ciorna = new gPixmap(eSize(es->x, INALTIME_FASIE), 32);
	gSurface *cs = ciorna->surface;
	memset(cs->data, 0, (size_t)cs->stride * cs->y);

	ePtr<gDC> dc = new gDC(ciorna);
	dc->getClip() = gRegion(eRect(0, 0, cs->x, cs->y));	/* a new gDC has an empty clipping area */

	ePtr<eTextPara> para = new eTextPara(eRect(0, 0, cs->x, cs->y));
	ePtr<gFont> font = new gFont("HdsRegular", MARIME_FONT);
	para->setFont(font);
	if (para->renderString(text.c_str(), 0) < 0)
	{
		/* our skin also registers the common name; a foreign skin might not have HdsRegular */
		para = new eTextPara(eRect(0, 0, cs->x, cs->y));
		font = new gFont("Regular", MARIME_FONT);
		para->setFont(font);
		if (para->renderString(text.c_str(), 0) < 0)
		{
			eDebug("[EcranPornire] no font for the bottom line");
			return -6;
		}
	}
	para->realign(eTextPara::dirCenter);
	para->blit(*dc, ePoint(0, 0), gRGB(0, 0, 0, 255), gRGB(255, 255, 255, 255));

	eRect litere = para->getBoundBox();
	if (litere.height() <= 0 || litere.width() <= 0)
		return -6;
	int deplasare = (es->y - LITERE_DE_JOS) - litere.bottom();

	int pixeli = cs->x * cs->y;
	std::vector<unsigned char> harta(pixeli), umbra(pixeli), ajutor(pixeli);
	/* the letter rectangle is taken from the coverage, including the soft edge of the letters */
	int lx0 = cs->x, ly0 = cs->y, lx1 = -1, ly1 = -1;
	for (int y = 0; y < cs->y; y++)
	{
		const unsigned char *rand = ((const unsigned char *)cs->data) + (long)y * cs->stride;
		unsigned char *iesire = &harta[(long)y * cs->x];
		for (int x = 0; x < cs->x; x++)
		{
			int a = rand[x * 4 + 2] * 255 / ACOPERIRE_PLINA;	/* the text is white: coverage is in red */
			iesire[x] = (unsigned char)(a > 255 ? 255 : a);
			if (a)
			{
				if (x < lx0)
					lx0 = x;
				if (x > lx1)
					lx1 = x;
				if (y < ly0)
					ly0 = y;
				ly1 = y;
			}
		}
	}
	if (lx1 < 0)
	{
		eDebug("[EcranPornire] the bottom line drew no pixels");
		return -6;
	}

	/* the strip is measured where the letters and their shadow fall on the screen (the draft has the screen width) */
	umbreste_fasia(es, lx0 - MARGINE_LITERE, ly0 + deplasare - MARGINE_LITERE,
		lx1 + MARGINE_LITERE, ly1 + deplasare + MARGINE_LITERE);

	umbra = harta;
	estompeaza(&umbra[0], &ajutor[0], cs->x, cs->y, RAZA_UMBRA);

	/* the outline is made in "help", which the blur no longer needs: map widened with DISC_CONTUR,
	   only around the letters */
	std::vector<unsigned char> &contur = ajutor;
	memset(&contur[0], 0, (size_t)pixeli);
	int puncte = (int)(sizeof(DISC_CONTUR) / sizeof(DISC_CONTUR[0]));
	int cy0 = ly0 - RAZA_CONTUR < 0 ? 0 : ly0 - RAZA_CONTUR;
	int cy1 = ly1 + RAZA_CONTUR >= cs->y ? cs->y - 1 : ly1 + RAZA_CONTUR;
	int cx0 = lx0 - RAZA_CONTUR < 0 ? 0 : lx0 - RAZA_CONTUR;
	int cx1 = lx1 + RAZA_CONTUR >= cs->x ? cs->x - 1 : lx1 + RAZA_CONTUR;
	for (int y = cy0; y <= cy1; y++)
	{
		unsigned char *iesire = &contur[(long)y * cs->x];
		for (int x = cx0; x <= cx1; x++)
		{
			int cel_mai_mare = 0;
			for (int k = 0; k < puncte; k++)
			{
				int sx = x + DISC_CONTUR[k].dx, sy = y + DISC_CONTUR[k].dy;
				if (sx < 0 || sy < 0 || sx >= cs->x || sy >= cs->y)
					continue;
				int v = harta[(long)sy * cs->x + sx] * DISC_CONTUR[k].greutate / 256;
				if (v > cel_mai_mare)
					cel_mai_mare = v;
			}
			iesire[x] = (unsigned char)cel_mai_mare;
		}
	}

	for (int y = 0; y < cs->y; y++)
	{
		int ey = y + deplasare;
		if (ey < 0 || ey >= es->y)
			continue;
		unsigned char *rand = ((unsigned char *)es->data) + (long)ey * es->stride;
		const unsigned char *mu = &umbra[(long)y * cs->x];
		const unsigned char *mc = &contur[(long)y * cs->x];
		const unsigned char *mt = &harta[(long)y * cs->x];
		for (int x = 0; x < cs->x && x < es->x; x++)
		{
			unsigned char *p = rand + x * 4;
			int a = mu[x] * UMBRA_TARIE / 255;
			if (a)
			{
				p[0] = (unsigned char)(p[0] - p[0] * a / 255);
				p[1] = (unsigned char)(p[1] - p[1] * a / 255);
				p[2] = (unsigned char)(p[2] - p[2] * a / 255);
			}
			a = mc[x] * CONTUR_TARIE / 255;
			if (a)
			{
				p[0] = (unsigned char)(p[0] - p[0] * a / 255);
				p[1] = (unsigned char)(p[1] - p[1] * a / 255);
				p[2] = (unsigned char)(p[2] - p[2] * a / 255);
			}
			a = mt[x] * TEXT_TARIE / 255;
			if (a)
			{
				p[0] = (unsigned char)(p[0] + (TEXT_B - p[0]) * a / 255);
				p[1] = (unsigned char)(p[1] + (TEXT_G - p[1]) * a / 255);
				p[2] = (unsigned char)(p[2] + (TEXT_R - p[2]) * a / 255);
			}
		}
	}
	return 0;
}

/* ------------------------------------------------------- functions called from Python */

int pregatesteEcranPornire(ePtr<gPixmap> &iesire, const std::string &poza, const std::string &rand_de_jos)
{
	iesire = 0;
	int latime = 0, inaltime = 0, fel = 0;
	int stare = masoara_fisierul(poza.c_str(), latime, inaltime, fel);
	if (stare)
		return stare;
	if ((long long)latime * inaltime > (long long)ECRAN_PORNIRE_MAXIM_PIXELI)
	{
		eDebug("[EcranPornire] %s is %dx%d, too big to decode", poza.c_str(), latime, inaltime);
		return -3;
	}
	/* enigma2 is compiled with -fno-exceptions, so a failed allocation cannot be caught, but stops the
	   receiver; that is why the gate above stops pictures that are too large BEFORE memory is requested. */
	ePtr<gPixmap> sursa;
	if (fel == FEL_JPEG)
		loadJPG(sursa, poza.c_str());
	else
		loadPNG(sursa, poza.c_str());
	if (!sursa || !sursa->surface || !sursa->surface->data
		|| sursa->surface->x < 1 || sursa->surface->y < 1)
		return -4;
	/* Second gate: after decoding, the TRUE size of the picture (given by libjpeg / libpng), not the
	   one read from the header by masoara_fisierul. If the two do not match (a JPEG specially crafted to
	   fool the header scanner), we stop HERE, before the screen gPixmap and processing. */
	if ((long long)sursa->surface->x * sursa->surface->y > (long long)ECRAN_PORNIRE_MAXIM_PIXELI)
	{
		eDebug("[EcranPornire] %s decoded to %dx%d, over the pixel limit", poza.c_str(),
			sursa->surface->x, sursa->surface->y);
		return -3;
	}
	ePtr<gPixmap> ecran = new gPixmap(eSize(LATIME, INALTIME), 32);
	umple_si_decupeaza(*sursa, *ecran, orientarea_pozei(poza.c_str(), fel));
	sursa = 0;				/* the whole picture is no longer needed: free it now */
	/* Empty text means a picture without any line written on it: the line with sites and version is written by the interface over
	   the picture, at boot (deseneazaSemnaturaPornire, below). A given text is written at the bottom, centered, with the strip
	   placed by scrie_randul_de_jos after it knows where the letters fall. */
	if (!rand_de_jos.empty())
	{
		stare = scrie_randul_de_jos(*ecran, rand_de_jos);
		if (stare)
			return stare;
	}
	iesire = ecran;
	return 0;
}

/* The actual conversion: picture -> 1920x1080 surface -> MPEG-2 I-frame in the requested file. */
static int fa_ecran_pornire(const std::string &poza, const std::string &fisier, const std::string &rand_de_jos,
	int cod_cuantizare)
{
	ePtr<gPixmap> ecran;
	int stare = pregatesteEcranPornire(ecran, poza, rand_de_jos);
	if (stare)
		return stare;
	if (cod_cuantizare < 1)
		cod_cuantizare = 1;
	if (cod_cuantizare > 31)
		cod_cuantizare = 31;

	/* The loop runs until the file fits under MARIME_MAXIMA or until quantization reaches 31 (the
	   coarsest). showiframe receives the whole file in memory, and a picture with much detail (grass,
	   leaves, crowd, sun-beaten snow) gives a much larger file than our drawn screens. At each
	   step, quantization doubles (4 -> 8 -> 16 -> 31), so at most four passes from the usual start.
	   If it doesn't fit even at 31, we DO NOT leave a file over the threshold on disk: showiframe
	   might refuse it and the receiver would boot without a screen; we delete it and refuse. The
	   BGRA -> plane conversion is done again at each attempt, inside saveMVI, but it is a linear
	   walk over pixels, much cheaper than encoding. */
	for (;;)
	{
		int raspuns = saveMVI(fisier.c_str(), ecran, cod_cuantizare);
		if (raspuns)
		{
			eDebug("[EcranPornire] saveMVI answered %d (quantiser code %d)", raspuns, cod_cuantizare);
			return (raspuns == -7 || raspuns == -8) ? -8 : -7;
		}
		struct stat masura;
		if (stat(fisier.c_str(), &masura))
			return -8;
		if ((long long)masura.st_size <= MARIME_MAXIMA)
		{
			eDebug("[EcranPornire] %s: %d bytes, quantiser code %d", fisier.c_str(),
				(int)masura.st_size, cod_cuantizare);
			return 0;
		}
		if (cod_cuantizare >= 31)
		{
			/* doesn't fit even at the coarsest quantization: we don't leave a file over the threshold on disk */
			eDebug("[EcranPornire] %s: %d bytes even at quantiser code 31, over %d; refusing",
				fisier.c_str(), (int)masura.st_size, MARIME_MAXIMA);
			unlink(fisier.c_str());
			return -9;
		}
		int urmator = cod_cuantizare * 2;
		if (urmator > 31)
			urmator = 31;
		eDebug("[EcranPornire] %d bytes at quantiser code %d, trying %d",
			(int)masura.st_size, cod_cuantizare, urmator);
		cod_cuantizare = urmator;
	}
}

int faEcranPornire(const std::string &poza, const std::string &fisier, const std::string &rand_de_jos,
	int cod_cuantizare)
{
	/* Called from Python, from a separate thread (TV screen, web interface). SWIG bindings are made with -nothreads, so
	   without the step below, the GIL would remain held for the entire conversion (seconds on ARM), and the enigma2
	   thread (keys, clocks, web) would wait for it. Without text to write on the picture (as the image does now),
	   nothing from the conversion touches Python or the interface font engine: decoding, bringing to 1920x1080,
	   encoding, and writing the file work only with their own memory, and eDebug works from any thread. So the GIL is
	   released for the duration of the conversion. With a given text, scrie_randul_de_jos uses fontRenderClass,
	   which the enigma2 thread also uses when drawing: then the GIL remains held, as before. Same when the function
	   is called without GIL (from C++). */
	if (!rand_de_jos.empty() || !Py_IsInitialized() || !PyGILState_Check())
		return fa_ecran_pornire(poza, fisier, rand_de_jos, cod_cuantizare);
	int stare;
	Py_BEGIN_ALLOW_THREADS
	stare = fa_ecran_pornire(poza, fisier, rand_de_jos, cod_cuantizare);
	Py_END_ALLOW_THREADS
	return stare;
}

/* ------------------------------------------------------- signature on the boot logo */

/* Signature measurements, on a 1920x1080 screen: dark capsule, half-transparent, with text centered in it, centered at
   the bottom. On another OSD (720x576 before skin loading, 1280x720) the capsule is made to these measurements and
   placed shrunk, so after the video card stretches the OSD to the full screen, it looks the same. */
static const int SEMN_FONT = 30;
static const int SEMN_INALTIME = 56;
static const int SEMN_MARGINE_TEXT = 32;	/* left and right of the text, in the capsule */
static const int SEMN_JOS = 40;			/* from the bottom edge of the screen to under the capsule */
static const int SEMN_LATIME_MAXIMA = 1800;
static const int SEMN_FUNDAL_R = 10, SEMN_FUNDAL_G = 14, SEMN_FUNDAL_B = 26;
static const int SEMN_FUNDAL_OPAC = 184;	/* 0 stravezie, 255 plina */
static const int SEMN_TEXT_R = 240, SEMN_TEXT_G = 246, SEMN_TEXT_B = 252;

/* location of the last signature on the OSD, so ascundeSemnaturaPornire() requests redrawing only there */
static eRect semnatura_zona;

/* Text placed on one line, with the first font that can write it: the alias registered by Components/HdsSemnaturaPornire.py
   (HdsSemnatura), then the skin's usual font (Regular). */
static ePtr<eTextPara> semnatura_text(const std::string &text, int latime, int inaltime)
{
	static const char *fonturi[] = { "HdsSemnatura", "Regular" };
	for (unsigned int i = 0; i < sizeof(fonturi) / sizeof(fonturi[0]); i++)
	{
		ePtr<eTextPara> para = new eTextPara(eRect(0, 0, latime, inaltime));
		ePtr<gFont> font = new gFont(fonturi[i], SEMN_FONT);
		para->setFont(font);
		if (para->renderString(text.c_str(), 0) >= 0 && para->getBoundBox().width() > 0)
			return para;
	}
	return 0;
}

/* How much of pixel (x, y) falls into the rectangle with rounded corners width x height, radius r (0..256): the
   rounded edge is smoothed over half a pixel. */
static int acoperire_capsula(int x, int y, int latime, int inaltime, int r)
{
	int cx = x < r ? r : (x >= latime - r ? latime - r - 1 : x);
	int cy = y < r ? r : (y >= inaltime - r ? inaltime - r - 1 : y);
	if (cx == x || cy == y)
		return 256;
	float dx = (float)x + 0.5f - ((float)cx + 0.5f), dy = (float)y + 0.5f - ((float)cy + 0.5f);
	float d = sqrtf(dx * dx + dy * dy);
	float a = (float)r - d + 0.5f;
	if (a <= 0.0f)
		return 0;
	if (a >= 1.0f)
		return 256;
	return (int)(a * 256.0f);
}

int deseneazaSemnaturaPornire(const std::string &text)
{
	if (text.empty())
		return -1;
	if (!fontRenderClass::getInstance())
		return -6;
	ePtr<gMainDC> dc;
	if (gMainDC::getInstance(dc) || !dc)
		return -1;
	eSize ecran = dc->size();
	if (ecran.width() < 64 || ecran.height() < 64)
		return -1;

	ePtr<eTextPara> para = semnatura_text(text, SEMN_LATIME_MAXIMA, SEMN_INALTIME);
	if (!para)
	{
		eDebug("[EcranPornire] no font for the start signature");
		return -6;
	}
	eRect litere = para->getBoundBox();
	int latime = litere.width() + 2 * SEMN_MARGINE_TEXT;
	if (latime > SEMN_LATIME_MAXIMA)
		latime = SEMN_LATIME_MAXIMA;

	/* capsule, at measurements for 1920x1080: background with rounded corners, written directly in pixels (32-bit
	   ARGB, alpha 255 = full) */
	ePtr<gPixmap> capsula = new gPixmap(eSize(latime, SEMN_INALTIME), 32);
	gSurface *cs = capsula->surface;
	for (int y = 0; y < cs->y; y++)
	{
		unsigned int *rand = (unsigned int *)(((unsigned char *)cs->data) + (long)y * cs->stride);
		for (int x = 0; x < cs->x; x++)
		{
			int a = SEMN_FUNDAL_OPAC * acoperire_capsula(x, y, cs->x, cs->y, SEMN_INALTIME / 2) / 256;
			rand[x] = ((unsigned int)a << 24) | (SEMN_FUNDAL_R << 16) | (SEMN_FUNDAL_G << 8) | SEMN_FUNDAL_B;
		}
	}

	/* text, centered in the capsule: eTextPara::blit writes directly in pixels the color blended between background and text,
	   including alpha (font.cpp, bpp 32), so the given background is indeed the capsule color (gRGB: alpha 0 = full) */
	ePtr<eTextPara> asezat = semnatura_text(text, latime, SEMN_INALTIME);
	if (!asezat)
		return -6;
	asezat->realign(eTextPara::dirCenter);
	eRect cutie = asezat->getBoundBox();
	ePtr<gDC> cdc = new gDC(capsula);
	cdc->getClip() = gRegion(eRect(0, 0, cs->x, cs->y));	/* a new gDC has an empty clipping area */
	int dy = (SEMN_INALTIME - cutie.height()) / 2 - cutie.top();
	asezat->blit(*cdc, ePoint(0, dy),
		gRGB(SEMN_FUNDAL_R, SEMN_FUNDAL_G, SEMN_FUNDAL_B, 255 - SEMN_FUNDAL_OPAC),
		gRGB(SEMN_TEXT_R, SEMN_TEXT_G, SEMN_TEXT_B, 0));

	/* on OSD, at the bottom, centered, at the current OSD scale */
	int w = latime * ecran.width() / LATIME;
	int h = SEMN_INALTIME * ecran.height() / INALTIME;
	int x = (ecran.width() - w) / 2;
	int y = ecran.height() - (SEMN_JOS + SEMN_INALTIME) * ecran.height() / INALTIME;
	eRect zona(x, y, w, h);
	gPainter p(dc);
	p.resetClip(gRegion(eRect(ePoint(0, 0), ecran)));
	if (w == latime && h == SEMN_INALTIME)
		p.blit(capsula, ePoint(x, y));
	else
		p.blitScale(capsula, zona);
	p.flush();
	semnatura_zona = zona;
	eDebug("[EcranPornire] start signature at %d,%d %dx%d on a %dx%d OSD", x, y, w, h, ecran.width(), ecran.height());
	return 0;
}

void ascundeSemnaturaPornire()
{
	if (semnatura_zona.empty())
		return;
	eWidgetDesktop *desktop = getDesktop(0);
	if (desktop)
		desktop->invalidate(gRegion(semnatura_zona));
	semnatura_zona = eRect();
}
