/* Copyright (C) 2026 moneasoftware.com & hdsatelit.com
 * SPDX-License-Identifier: GPL-2.0-only
 */
#ifndef HDS_FONT_BITMAP_H
#define HDS_FONT_BITMAP_H

#include <ft2build.h>
#include FT_FREETYPE_H
#include FT_CACHE_H
#include FT_GLYPH_H

/* The view is used immediately, under the renderer lock, before another lookup. */
struct HdsFontBitmap
{
	int left, top, width, height, pitch, xadvance;
	unsigned char *buffer;
	/* FT_PIXEL_MODE_GRAY, or FT_PIXEL_MODE_BGRA (premultiplied) when the type asks for FT_LOAD_COLOR (colour emoji) */
	int mode;
};

inline FT_Error hdsFontBitmap(FTC_SBitCache small, FTC_ImageCache images,
	FTC_ImageType type, FT_UInt index, HdsFontBitmap *out)
{
	FTC_SBit bit = 0;
	FT_Error error = FTC_SBitCache_Lookup(small, type, index, &bit, 0);
	if (!error && bit && bit->buffer)
	{
		out->left = bit->left;
		out->top = bit->top;
		out->width = bit->width;
		out->height = bit->height;
		out->pitch = bit->pitch;
		out->xadvance = bit->xadvance;
		out->buffer = bit->buffer;
		out->mode = bit->format;
		return 0;
	}
	/* SBit cannot hold metrics outside its byte fields. The image cache retains
	 * full sized bitmap metrics and still shares its bounded memory manager. */
	FTC_ImageTypeRec rendered = *type;
	rendered.flags = (type->flags & ~(FT_LOAD_MONOCHROME | FT_LOAD_TARGET_(15))) |
		FT_LOAD_RENDER | FT_LOAD_TARGET_NORMAL;
	FT_Glyph glyph = 0;
	error = FTC_ImageCache_Lookup(images, &rendered, index, &glyph, 0);
	if (error)
		return error;
	if (!glyph || glyph->format != FT_GLYPH_FORMAT_BITMAP)
		return FT_Err_Invalid_Glyph_Format;
	FT_BitmapGlyph bitmap = reinterpret_cast<FT_BitmapGlyph>(glyph);
	int mode = bitmap->bitmap.pixel_mode;
	/* colour (BGRA) only for a type that asked for it; the other types keep the grey masks they always had */
	if (mode != FT_PIXEL_MODE_GRAY && bitmap->bitmap.buffer &&
	    !(mode == FT_PIXEL_MODE_BGRA && (type->flags & FT_LOAD_COLOR)))
		return FT_Err_Invalid_Glyph_Format;
	out->left = bitmap->left;
	out->top = bitmap->top;
	out->width = bitmap->bitmap.width;
	out->height = bitmap->bitmap.rows;
	out->pitch = bitmap->bitmap.pitch;
	out->xadvance = glyph->advance.x >> 16;
	out->buffer = bitmap->bitmap.buffer;
	out->mode = mode;
	return 0;
}

/*
 * HDSatelit, colour emoji (lib/gdi/font.cpp). The emoji are laid out with the monochrome emoji font (emoji.font); on a
 * 32 bit surface blit asks the same glyph number from the colour font (emoji-color.font, COLRv0 + CPAL), which FreeType
 * (2.10 and newer) draws as one premultiplied BGRA bitmap. Everywhere else (8 and 16 bit surfaces, an inverted glyph, a
 * code without colour layers, an older FreeType) the monochrome drawing stays.
 */

/* The image type of the colour glyph: the size of the emoji font, the colour face, no hinting (each layer hinted on its
 * own would move its edges apart from the others). */
inline FTC_ImageTypeRec hdsColorImageType(const FTC_ImageTypeRec &mono, FTC_FaceID colour)
{
	FTC_ImageTypeRec type = mono;
	type.face_id = colour;
	type.flags = (mono.flags & ~(FT_LOAD_MONOCHROME | FT_LOAD_TARGET_(15))) | FT_LOAD_COLOR | FT_LOAD_NO_HINTING;
	return type;
}

/* The colour font is used with the glyph numbers of the monochrome one: only when it maps every code of the
 * monochrome font to the same glyph number and has colour tables. */
inline bool hdsSameGlyphIds(FT_Face mono, FT_Face colour)
{
	if (!mono || !colour || !FT_HAS_COLOR(colour))
		return false;
	FT_UInt index = 0;
	int count = 0;
	FT_ULong code = FT_Get_First_Char(mono, &index);
	while (index)
	{
		if (FT_Get_Char_Index(colour, code) != index)
			return false;
		++count;
		code = FT_Get_Next_Char(mono, code, &index);
	}
	return count > 0;
}

/* Shown as emoji without U+FE0F (Unicode Emoji_Presentation=Yes) in the blocks the emoji font is used for: all of
 * U+1F300-1FAFF (the few text style ones there, as U+1F441, are drawn as emoji too) and these of U+2600-27BF, U+2B50. */
inline bool hdsEmojiPresentation(unsigned long c)
{
	if (c >= 0x1F300 && c <= 0x1FAFF)
		return true;
	switch (c)
	{
	case 0x2614: case 0x2615: case 0x267F: case 0x2693: case 0x26A1: case 0x26AA: case 0x26AB: case 0x26BD:
	case 0x26BE: case 0x26C4: case 0x26C5: case 0x26CE: case 0x26D4: case 0x26EA: case 0x26F2: case 0x26F3:
	case 0x26F5: case 0x26FA: case 0x26FD: case 0x2705: case 0x270A: case 0x270B: case 0x2728: case 0x274C:
	case 0x274E: case 0x2753: case 0x2754: case 0x2755: case 0x2757: case 0x2795: case 0x2796: case 0x2797:
	case 0x27B0: case 0x27BF: case 0x2B50:
		return true;
	default:
		return c >= 0x2648 && c <= 0x2653;
	}
}

/* One pixel of the colour glyph (premultiplied B, G, R, A) over the background colour given to blit, the way the 32 bit
 * text tables blend toward it: the colour toward the background, the alpha byte the coverage over the background alpha
 * (bga is the enigma2 alpha of the background, 0 = opaque; the byte written is the real alpha, as for text). */
inline unsigned int hdsColorPixel(const unsigned char *s, int bga, int bgr, int bgg, int bgb)
{
	int a = s[3], na = 255 - a;
	int r = s[2] + (bgr * na + 127) / 255;
	int g = s[1] + (bgg * na + 127) / 255;
	int b = s[0] + (bgb * na + 127) / 255;
	int da = a + ((255 - bga) * na + 127) / 255;
	if (r > 255) r = 255;
	if (g > 255) g = 255;
	if (b > 255) b = 255;
	if (da > 255) da = 255;
	return (unsigned int)b | ((unsigned int)g << 8) | ((unsigned int)r << 16) | ((unsigned int)da << 24);
}

/* Draws a BGRA glyph with its top left corner at (rx, ry) into a 32 bit surface, clipped to the rectangle
 * left/top (inside) .. right/bottom (outside), as blit clips the grey glyphs. Transparent pixels are left as they are. */
inline void hdsBlitColorGlyph(unsigned char *data, int stride, int left, int top, int right, int bottom,
	const HdsFontBitmap &glyph, int rx, int ry, int bga, int bgr, int bgg, int bgb)
{
	const unsigned char *s = glyph.buffer;
	int sx = glyph.width, sy = glyph.height;
	if (!s || glyph.mode != FT_PIXEL_MODE_BGRA)
		return;
	if (sy + ry >= bottom)
		sy = bottom - ry;
	if (sx + rx >= right)
		sx = right - rx;
	if (rx < left)
	{
		int diff = left - rx;
		s += diff * 4;
		sx -= diff;
		rx += diff;
	}
	if (ry < top)
	{
		int diff = top - ry;
		s += diff * glyph.pitch;
		sy -= diff;
		ry += diff;
	}
	if (sx <= 0 || sy <= 0)
		return;
	unsigned char *d = data + stride * ry + rx * 4;
	for (int y = 0; y < sy; ++y, s += glyph.pitch, d += stride)
	{
		unsigned int *td = (unsigned int *)d;
		const unsigned char *ts = s;
		for (int x = 0; x < sx; ++x, ts += 4)
			if (ts[3])
				td[x] = hdsColorPixel(ts, bga, bgr, bgg, bgb);
	}
}
#endif
