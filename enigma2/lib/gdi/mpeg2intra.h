/*
 * Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 */
#ifndef __lib_gdi_mpeg2intra_h
#define __lib_gdi_mpeg2intra_h

/* MPEG-2 encoder for a SINGLE intra frame: the receiver's boot screen (.mvi). Written
   by us per ISO/IEC 13818-2 (same text as ITU-T H.262), so no extra package is
   needed on the receiver (ffmpeg would have meant over 20 MB). This file
   includes NOTHING from enigma2, so it can be compiled and tested standalone on a PC. */

#include <vector>

namespace mpeg2intra
{
	/* Sizes are fixed: the boot screen is always 1920x1080.
	   1080 is not divisible by 16, so 1088 rows are encoded (68 macroblock rows);
	   the last 8 rows are never visible, but must exist. */
	static const int LATIME = 1920;
	static const int INALTIME = 1080;
	static const int INALTIME_CODATA = 1088;
	static const int LATIME_CROMA = 960;
	static const int INALTIME_CROMA = 544;

	/* From BGRA (this is how a gPixmap of 32 bits is stored: B, G, R, A) to
	   Y, Cb, Cr. The matrix is BT.601 with limited range (white 235, black 16), measured
	   on files currently working on the receiver, not assumed. Chroma is subsampled 4:2:0
	   (average of 2x2). Rows below 1080 are filled by
	   copying row 1079. "stride" is the number of bytes between two image rows.
	   The three planes must have WIDTH*INALTIME_CODATA and
	   LATIME_CROMA*INALTIME_CROMA bytes respectively. */
	void dinBGRA(const unsigned char *bgra, int pas,
		unsigned char *planY, unsigned char *planCb, unsigned char *planCr);

	/* Encodes the three planes into an MPEG-2 intra frame, exactly in the format accepted by
	   showiframe on the receiver. "cod_cuantizare" is quantiser_scale_code (1..31): smaller
	   means better picture and larger file. Returns 0 on success, negative on failure. */
	int codeaza(const unsigned char *planY, const unsigned char *planCb, const unsigned char *planCr,
		int cod_cuantizare, std::vector<unsigned char> &iesire);
}

#endif
