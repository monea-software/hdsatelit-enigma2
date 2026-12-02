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
	if (bitmap->bitmap.pixel_mode != FT_PIXEL_MODE_GRAY && bitmap->bitmap.buffer)
		return FT_Err_Invalid_Glyph_Format;
	out->left = bitmap->left;
	out->top = bitmap->top;
	out->width = bitmap->bitmap.width;
	out->height = bitmap->bitmap.rows;
	out->pitch = bitmap->bitmap.pitch;
	out->xadvance = glyph->advance.x >> 16;
	out->buffer = bitmap->bitmap.buffer;
	return 0;
}
#endif
