/* Modified by moneasoftware.com and hdsatelit.com, 2026 */
#include <lib/gdi/font.h>

#include <stdio.h>
#include <stdlib.h>
#include <ctype.h>
#include <pthread.h>
#include <sys/types.h>
#include <unistd.h>
#include <byteswap.h>

#ifndef BYTE_ORDER
#error "no BYTE_ORDER defined!"
#endif

// use this for init Freetype...
#include <ft2build.h>
#include FT_FREETYPE_H
#define FTC_Image_Cache_New(a,b)	FTC_ImageCache_New(a,b)
#define FTC_Image_Cache_Lookup(a,b,c,d)	FTC_ImageCache_Lookup(a,b,c,d,NULL)
#define FTC_SBit_Cache_New(a,b)		FTC_SBitCache_New(a,b)
#define FTC_SBit_Cache_Lookup(a,b,c,d)	FTC_SBitCache_Lookup(a,b,c,d,NULL)

#include <lib/base/eerror.h>
#include <lib/base/eenv.h>
#include <lib/gdi/lcd.h>
#include <lib/gdi/grc.h>
#include <lib/base/elock.h>
#include <lib/base/init.h>
#include <lib/base/init_num.h>

#include <fribidi/fribidi.h>

#include <map>
#include <algorithm>

fontRenderClass *fontRenderClass::instance;

static pthread_mutex_t ftlock=HDS_MUTEX_ADAPTIV;

/* Protected by ftlock, including before/after the lifetime of a renderer. */
static unsigned long long hdsFontGeneration = 1;

unsigned long long fontRenderClass::getFontGeneration()
{
	singleLock s(ftlock);
	return hdsFontGeneration;
}

struct fntColorCacheKey
{
	gRGB start, end;
	fntColorCacheKey(const gRGB &start, const gRGB &end)
		: start(start), end(end)
	{
	}
	bool operator <(const fntColorCacheKey &c) const
	{
		if (start < c.start)
			return 1;
		else if (start == c.start)
			return end < c.end;
		return 0;
	}
};

std::map<fntColorCacheKey,gLookup> colorcache;

static gLookup &getColor(const gPalette &pal, const gRGB &start, const gRGB &end)
{
	fntColorCacheKey key(start, end);
	std::map<fntColorCacheKey,gLookup>::iterator i=colorcache.find(key);
	if (i != colorcache.end())
		return i->second;
	gLookup &n=colorcache.insert(std::pair<fntColorCacheKey,gLookup>(key,gLookup())).first->second;
//	eDebug("[FONT] creating new font color cache entry %02x%02x%02x%02x .. %02x%02x%02x%02x", start.a, start.r, start.g, start.b,
//		end.a, end.r, end.g, end.b);
	n.build(16, pal, start, end);
//	for (int i=0; i<16; i++)
//		eDebugNoNewLine("%02x|%02x%02x%02x%02x ", (int)n.lookup[i], pal.data[n.lookup[i]].a, pal.data[n.lookup[i]].r, pal.data[n.lookup[i]].g, pal.data[n.lookup[i]].b);
//	eDebug("");
	return n;
}

fontRenderClass *fontRenderClass::getInstance()
{
	return instance;
}

FT_Error myFTC_Face_Requester(FTC_FaceID	face_id,
															FT_Library	library,
															FT_Pointer	request_data,
															FT_Face*		aface)
{
	return ((fontRenderClass*)request_data)->FTC_Face_Requester(face_id, aface);
}


FT_Error fontRenderClass::FTC_Face_Requester(FTC_FaceID	face_id, FT_Face* aface)
{
	fontListEntry *font=(fontListEntry *)face_id;
	if (!font)
		return -1;
	
//	eDebug("[FONT] FTC_Face_Requester (%s)", font->face.c_str());

	int error;
	if ((error=FT_New_Face(library, font->filename.c_str(), 0, aface)))
	{
		eDebug(" failed: %s", strerror(error));
		return error;
	}
	FT_Select_Charmap(*aface, ft_encoding_unicode);
	return 0;
}																																																																

FTC_FaceID fontRenderClass::getFaceID(const std::string &face)
{
	for (fontListEntry *f=font; f; f=f->next)
	{
		if (f->face == face)
			return (FTC_FaceID)f;
	}
	return 0;
}

FT_Error fontRenderClass::getGlyphBitmap(FTC_Image_Desc *font, FT_ULong glyph_index, HdsFontBitmap *sbit)
{
	FT_Error res=hdsFontBitmap(sbitsCache, imageCache, font, glyph_index, sbit);
	return res;
}

std::string fontRenderClass::AddFont(const std::string &filename, const std::string &name, int scale, int renderflags)
{
	eDebugNoNewLine("[FONT] adding font %s...", filename.c_str());
	fflush(stdout);
	int error;
	fontListEntry *n=new fontListEntry;

	n->scale=scale;
	n->renderflags=renderflags;
	FT_Face face;
	singleLock s(ftlock);

	if ((error=FT_New_Face(library, filename.c_str(), 0, &face)))
	{
		/*
		 * A font that cannot be read (a plugin asks for a file the image does not have) must not stop the interface: eFatal
		 * here, with ftlock held, blocked the main thread for good, because the error screen needs the same lock. The name
		 * goes to the Regular font, so the text of that plugin is still drawn.
		 */
		fontListEntry *rezerva = font;
		for (fontListEntry *f = font; f; f = f->next)
			if (f->face == "Regular")
				rezerva = f;
		eDebug(" failed: FreeType error %d, the name %s %s", error, name.c_str(), rezerva ? "goes to the Regular font" : "stays without a font");
		if (!rezerva)
		{
			delete n;
			return "";
		}
		n->filename = rezerva->filename;
		n->scale = rezerva->scale;
		n->renderflags = rezerva->renderflags;
		n->face = name;
		n->next = font;
		font = n;
		++hdsFontGeneration;
		return n->face;
	}

	n->filename=filename;
	n->face=name;
	FT_Done_Face(face);

	n->next=font;
	eDebug("OK (%s)", n->face.c_str());
	font=n;
	++hdsFontGeneration;

	return n->face;
}

fontRenderClass::fontListEntry::~fontListEntry()
{
}

fontRenderClass::fontRenderClass(): fb(fbClass::getInstance())
{
	{
		singleLock s(ftlock);
		++hdsFontGeneration;
	}
	instance=this;
	eDebug("[FONT] initializing lib...");
	{
		if (FT_Init_FreeType(&library))
		{
			eDebug("[FONT] initializing failed.");
			return;
		}
	}
	eDebug("[FONT] loading fonts...");
	fflush(stdout);
	font=0;
	
	int maxbytes=4*1024*1024;
	eDebug("[FONT] Intializing font cache, using max. %dMB...", maxbytes/1024/1024);
	fflush(stdout);
	{
		if (FTC_Manager_New(library, 8, 8, maxbytes, myFTC_Face_Requester, this, &cacheManager))
		{
			eDebug("[FONT] initializing font cache failed!");
			return;
		}
		if (!cacheManager)
		{
			eDebug("[FONT] initializing font cache manager error.");
			return;
		}
		if (FTC_SBit_Cache_New(cacheManager, &sbitsCache))
		{
			eDebug("[FONT] initializing font cache sbit failed!");
			return;
		}
		if (FTC_Image_Cache_New(cacheManager, &imageCache))
		{
			eDebug("[FONT] initializing font cache imagecache failed!");
		}
	}
	/*
	 * HDSatelit: the fallback font, ${datadir}/fonts/fallback.font (the name plugins look for), registered here and not
	 * in the skin, so it stays the same with any skin. It is used only for the symbols that neither the font of the text
	 * nor the Replacement font has (arrows, bullets, bars, box lines... from plugins), never for letters.
	 */
	std::string fallback = eEnv::resolve("${datadir}/fonts/fallback.font");
	if (::access(fallback.c_str(), R_OK) == 0 && !AddFont(fallback, "Fallback", 100).empty())
		eTextPara::setFallbackFont("Fallback");
	/* Optional fourth font, shared by every skin. Existing glyphs keep their font. */
	std::string emoji = eEnv::resolve("${datadir}/fonts/emoji.font");
	if (::access(emoji.c_str(), R_OK) == 0 && !AddFont(emoji, "Emoji", 85).empty())
	{
		eTextPara::setEmojiFont("Emoji");
		/* HDSatelit: the colour layers of the same emoji (COLRv0, emoji-color.font), drawn on 32 bit surfaces; used
		   only when they have the glyph numbers of emoji.font (both come from hdsatelit-fonturi-emoji) */
		std::string colour = eEnv::resolve("${datadir}/fonts/emoji-color.font");
		if (::access(colour.c_str(), R_OK) == 0)
		{
			bool same = false;
			{
				singleLock s(ftlock);
				FT_Face mono = 0, colr = 0;
				if (!FT_New_Face(library, emoji.c_str(), 0, &mono) && !FT_New_Face(library, colour.c_str(), 0, &colr))
				{
					FT_Select_Charmap(mono, ft_encoding_unicode);
					FT_Select_Charmap(colr, ft_encoding_unicode);
					same = hdsSameGlyphIds(mono, colr);
				}
				if (colr)
					FT_Done_Face(colr);
				if (mono)
					FT_Done_Face(mono);
			}
			if (!same)
				eDebug("[FONT] %s does not match %s, the emoji stay black and white", colour.c_str(), emoji.c_str());
			else if (!AddFont(colour, "EmojiColor", 85).empty())
				eTextPara::setEmojiColorFont("EmojiColor");
		}
	}
	return;
}

float fontRenderClass::getLineHeight(const gFont& font)
{
	if (!instance)
		return 0;
	ePtr<Font> fnt;
	getFont(fnt, font.family.c_str(), font.pointSize);
	if (!fnt)
		return 0;
	singleLock s(ftlock);
	FT_Face current_face;
	if ((FTC_Manager_LookupFace(cacheManager, fnt->scaler.face_id, &current_face) < 0) ||
	    (FTC_Manager_LookupSize(cacheManager, &fnt->scaler, &fnt->size) < 0))
	{
		eDebug("FTC_Manager_Lookup_Size failed!");
		return 0;
	}
	int linegap=current_face->size->metrics.height-(current_face->size->metrics.ascender+current_face->size->metrics.descender);
	float height=(current_face->size->metrics.ascender+current_face->size->metrics.descender+linegap)/64.0;
	return height;
}

fontRenderClass::~fontRenderClass()
{
	singleLock s(ftlock);
	++hdsFontGeneration;
	while(font)
	{
		fontListEntry *f=font;
		font=font->next;
		delete f;
	}
//	auskommentiert weil freetype und enigma die kritische masse des suckens ueberschreiten. 
//	FTC_Manager_Done(cacheManager);
//	FT_Done_FreeType(library);
}

int fontRenderClass::getFont(ePtr<Font> &font, const std::string &face, int size, int tabwidth)
{
	FTC_FaceID id=getFaceID(face);
	if (!id)
	{
		font = 0;
		return -1;
	}
	font = new Font(this, id, size * ((fontListEntry*)id)->scale / 100, tabwidth);
	return 0;
}

std::vector<std::string> fontRenderClass::getFontFaces()
{
	/* the list holds the newest font first and has an entry for each addFont, so a name added again (a theme adds
	   Regular again) would come twice: each name once, the newest first */
	std::vector<std::string> faces;
	singleLock s(ftlock);
	for (fontListEntry *f = font; f; f = f->next)
		if (std::find(faces.begin(), faces.end(), f->face) == faces.end())
			faces.push_back(f->face);
	return faces;
}

void addFont(const char *filename, const char *alias, int scale_factor, int is_replacement, int renderflags)
{
	fontRenderClass::getInstance()->AddFont(filename, alias, scale_factor, renderflags);
	/* HDSatelit: -1 makes it the fallback font (the third one, for symbols): the value skin loaders use for fallback.font */
	if (is_replacement == -1)
		eTextPara::setFallbackFont(alias);
	else if (is_replacement)
		eTextPara::setReplacementFont(alias);
}

DEFINE_REF(Font);

Font::Font(fontRenderClass *render, FTC_FaceID faceid, int isize, int tw): tabwidth(tw)
{
	renderer=render;
	font.face_id = faceid;
	font.width = isize;
	font.height = isize;
	/* HDSatelit: the load flags given to addFont for this face (fifth argument; 0 = FT_LOAD_DEFAULT, as before) */
	font.flags = FT_LOAD_DEFAULT | ((fontRenderClass::fontListEntry*)faceid)->renderflags;
	scaler.face_id = faceid;
	scaler.width = isize;
	scaler.height = isize;
	scaler.pixel = 1;
	height=isize;
	if (tabwidth==-1)
		tabwidth=8*isize;
//	font.image_type |= ftc_image_flag_autohinted;
}

FT_Error Font::getGlyphBitmap(FT_ULong glyph_index, HdsFontBitmap *sbit)
{
	return renderer->getGlyphBitmap(&font, glyph_index, sbit);
}

Font::~Font()
{
}

DEFINE_REF(eTextPara);

int eTextPara::appendGlyph(Font *current_font, FT_Face current_face, FT_UInt glyphIndex, int flags, int rflags)
{
	HdsFontBitmap glyph_view;
	HdsFontBitmap *glyph = &glyph_view;
	if (current_font->getGlyphBitmap(glyphIndex, glyph))
		return 1;

	int nx=cursor.x();

	nx+=glyph->xadvance;

	if (
			(rflags&RS_WRAP) && 
			(nx >= area.right())
		)
	{
		int cnt = 0;
		glyphString::reverse_iterator i(glyphs.rbegin());
			/* find first possibility (from end to begin) to break */
		while (i != glyphs.rend())
		{
			if (i->flags&(GS_CANBREAK|GS_ISFIRST)) /* stop on either space/hyphen/shy or start of line (giving up) */
				break;
			cnt++;
			++i;
		}

			/* if ... */
		if (i != glyphs.rend()  /* ... we found anything */
			&& (i->flags&GS_CANBREAK) /* ...and this is a space/hyphen/soft-hyphen */
			&& (!(i->flags & GS_ISFIRST)) /* ...and this is not an start of line (line with just a single space/hyphen) */
			&& cnt ) /* ... and there are actual non-space characters after this */
		{
				/* if we have a soft-hyphen, and used that for breaking, turn it into a real hyphen */
			if (i->flags & GS_SOFTHYPHEN)
			{
				i->flags &= ~GS_SOFTHYPHEN;
				i->flags |= GS_HYPHEN;
			}
			--i; /* skip the space/hypen/softhyphen */
			int linelength=cursor.x()-i->x;
			i->flags|=GS_ISFIRST; /* make this a line start */
			ePoint offset=ePoint(i->x, i->y);
			newLine(rflags);
			offset-=cursor;

				/* and move everything to the end into the next line. */
			do
			{
				i->x-=offset.x();
				i->y-=offset.y();
				i->bbox.moveBy(-offset.x(), -offset.y());
				--lineChars.back();
				++charCount;
			} while (i-- != glyphs.rbegin()); // rearrange them into the next line
			cursor+=ePoint(linelength, 0);  // put the cursor after that line
		} else
		{
			if (cnt)
			{
				newLine(rflags);
				flags|=GS_ISFIRST;
			}
		}
	}

	int xadvance=glyph->xadvance, kern=0;

	if (previous && use_kerning)
	{
		FT_Vector delta;
		FT_Get_Kerning(current_face, previous, glyphIndex, ft_kerning_default, &delta);
		kern=delta.x>>6;
	}

	pGlyph ng;
	ng.bbox.setLeft( ((flags&GS_ISFIRST)|(cursor.x()-1))+glyph->left );
	ng.bbox.setTop( cursor.y() - glyph->top );
	ng.bbox.setWidth( glyph->width );
	ng.bbox.setHeight( glyph->height );

	xadvance += kern;
	ng.bbox.setWidth(xadvance);

	ng.x = cursor.x()+kern;
	ng.y = cursor.y();
	ng.w = xadvance;
	ng.font = current_font;
	ng.glyph_index = glyphIndex;
	ng.flags = flags;
	glyphs.push_back(ng);
	++charCount;

		/* when we have a SHY, don't xadvance. It will either be the last in the line (when used for breaking), or not displayed. */
	if (!(flags & GS_SOFTHYPHEN))
		cursor += ePoint(xadvance, 0);
	previous = glyphIndex;
	return 0;
}

void eTextPara::calc_bbox()
{
	if (!glyphs.size())
	{
		bboxValid = 0;
		boundBox = eRect();
		return;
	}
	
	bboxValid = 1;

	glyphString::iterator i(glyphs.begin());
	
	boundBox = i->bbox; 
	++i;

	for (; i != glyphs.end(); ++i)
	{
		if (i->flags & (GS_ISSPACE|GS_SOFTHYPHEN))
			continue;
		if ( i->bbox.left() < boundBox.left() )
			boundBox.setLeft( i->bbox.left() );
		if ( i->bbox.top() < boundBox.top() )
			boundBox.setTop( i->bbox.top() );
		if ( i->bbox.right() > boundBox.right() )
			boundBox.setRight( i->bbox.right() );
		if ( i->bbox.bottom() > boundBox.bottom() )
			boundBox.setBottom( i->bbox.bottom() );
	}
//	eDebug("boundBox left = %i, top = %i, right = %i, bottom = %i", boundBox.left(), boundBox.top(), boundBox.right(), boundBox.bottom() );
}

void eTextPara::newLine(int flags)
{
	if (maximum.width()<cursor.x())
		maximum.setWidth(cursor.x());
	cursor.setX(left);
	previous=0;
	int linegap=current_face->size->metrics.height-(current_face->size->metrics.ascender+current_face->size->metrics.descender);

	lineOffsets.push_back(cursor.y());
	lineChars.push_back(charCount);
	charCount=0;

	cursor+=ePoint(0, (current_face->size->metrics.ascender+current_face->size->metrics.descender+linegap)>>6);

	if (maximum.height()<cursor.y())
		maximum.setHeight(cursor.y());
	previous=0;
}

eTextPara::~eTextPara()
{
	clear();
}

void eTextPara::setFont(const gFont *font)
{
	ePtr<Font> fnt, replacement;
	fontRenderClass::getInstance()->getFont(fnt, font->family.c_str(), font->pointSize);
	if (!fnt)
		eWarning("FONT '%s' MISSING!", font->family.c_str());
	fontRenderClass::getInstance()->getFont(replacement, replacement_facename.c_str(), font->pointSize);
	setFont(fnt, replacement);
}

std::string eTextPara::replacement_facename;
std::vector<std::string> eTextPara::earlier_replacements;
std::string eTextPara::fallback_facename;
std::string eTextPara::arabic_facename;
std::string eTextPara::emoji_facename;
std::string eTextPara::emoji_color_facename;
std::set<int> eTextPara::forced_replaces;

void eTextPara::setReplacementFont(std::string font)
{
	singleLock s(ftlock);
	if (replacement_facename != font)
	{
		/* HDSatelit: the font that had the role stays reachable, after the new one (see font.h); the skin setting its
		   Replacement again takes it out of the list. A short list: each entry may cost a face lookup per missing glyph;
		   when it is full the newest earlier entry goes, so the skin's own font (the oldest) stays. */
		std::vector<std::string>::iterator e = std::find(earlier_replacements.begin(), earlier_replacements.end(), font);
		if (e != earlier_replacements.end())
			earlier_replacements.erase(e);
		if (!replacement_facename.empty())
		{
			e = std::find(earlier_replacements.begin(), earlier_replacements.end(), replacement_facename);
			if (e != earlier_replacements.end())
				earlier_replacements.erase(e);
			if (earlier_replacements.size() >= 8)
				earlier_replacements.erase(earlier_replacements.begin());
			earlier_replacements.insert(earlier_replacements.begin(), replacement_facename);
		}
		replacement_facename = font;
		++hdsFontGeneration;
	}
}

void eTextPara::setFallbackFont(std::string font)
{
	singleLock s(ftlock);
	if (fallback_facename != font)
	{
		fallback_facename = font;
		++hdsFontGeneration;
	}
}

void eTextPara::setArabicFont(std::string font)
{
	singleLock s(ftlock);
	if (arabic_facename != font)
	{
		arabic_facename = font;
		++hdsFontGeneration;
	}
}

void eTextPara::setEmojiFont(std::string font)
{
	singleLock s(ftlock);
	if (emoji_facename != font)
	{
		emoji_facename = font;
		++hdsFontGeneration;
	}
}

void eTextPara::setEmojiColorFont(std::string font)
{
	singleLock s(ftlock);
	if (emoji_color_facename != font)
	{
		emoji_color_facename = font;
		++hdsFontGeneration;
	}
}

void eTextPara::forceReplacementGlyph(int unicode)
{
	singleLock s(ftlock);
	if (forced_replaces.insert(unicode).second)
		++hdsFontGeneration;
}

/* Only pictographs, never letters, punctuation or the private skin icon area. */
static inline bool hdsEmojiCode(unsigned long chr)
{
	return (chr >= 0x1F300 && chr <= 0x1FAFF) || (chr >= 0x2600 && chr <= 0x27BF) || chr == 0x2B50;
}

/* The direct mapper has no OpenType sequence shaping. These controls have no
 * visible glyph or advance; joined emoji retain their individual pictographs. */
static inline bool hdsEmojiControl(unsigned long chr)
{
	return chr == 0xFE0F || chr == 0x200D;
}

static inline bool hdsArabicCode(unsigned long chr)
{
	return (chr >= 0x0600 && chr <= 0x06ff) || (chr >= 0x0750 && chr <= 0x077f) ||
	       (chr >= 0x08a0 && chr <= 0x08ff) || (chr >= 0xfb50 && chr <= 0xfdff) ||
	       (chr >= 0xfe70 && chr <= 0xfefe);
}

/* HDSatelit: the symbol blocks U+2190-2BFF (arrows, math, technical signs, enclosed numbers, box lines, blocks, geometric
   shapes, dingbats, braille...) and U+1F000-1FAFF. */
static inline bool hdsFallbackSymbol(unsigned long chr)
{
	return (chr >= 0x2190 && chr < 0x2C00) || (chr >= 0x1F000 && chr < 0x1FB00);
}

/* HDSatelit: the code points the fallback font is used for when the font of the text and the Replacement font both lack
   them: the symbols above and every letter of any script (as OE-Alliance, which takes the fallback font for any missing
   code point). A letter neither font has (Cyrillic in a theme whose fonts are Arabic and Latin only: MohammedSkin with
   the Ukrainian translation, LinuxSat 164119, 13.11.2026) was left out before and the text showed only its dots and
   commas. Not the punctuation, quotes, currency and superscripts U+2000-218F (′ ″ ⁿ₂ that our fonts lack stay as they
   were: from a monospaced font in the middle of a text they look worse than missing, R2F 11.11). A code point either font
   has keeps the look of that font, as before. */
static inline bool hdsFallbackAny(unsigned long chr)
{
	return chr < 0x2000 || chr >= 0x2190;
}

/* HDSatelit: the fallback font of this paragraph, made at the first code point the font of the text and the Replacement
   font do not have, so normal text pays nothing. Called with ftlock held. One more face can push another one out of the
   FreeType cache, so after it the replacement face and the face of the text are looked up again (the text face last). */
bool eTextPara::hdsFallbackFace()
{
	if (fallback_facename.empty() || !current_font)
		return false;
	FTC_Manager manager = fontRenderClass::instance->cacheManager;
	if (!fallback_font)
	{
		fontRenderClass::instance->getFont(fallback_font, fallback_facename, current_font->height);
		if (!fallback_font)
			return false;
	}
	if (FTC_Manager_LookupFace(manager, fallback_font->scaler.face_id, &fallback_face) < 0 ||
	    FTC_Manager_LookupSize(manager, &fallback_font->scaler, &fallback_font->size) < 0)
	{
		fallback_font = 0;
		fallback_face = 0;
		return false;
	}
	if (replacement_font &&
	    (FTC_Manager_LookupFace(manager, replacement_font->scaler.face_id, &replacement_face) < 0 ||
	     FTC_Manager_LookupSize(manager, &replacement_font->scaler, &replacement_font->size) < 0))
		replacement_face = 0;
	if (FTC_Manager_LookupFace(manager, current_font->scaler.face_id, &current_face) < 0 ||
	    FTC_Manager_LookupSize(manager, &current_font->scaler, &current_font->size) < 0)
		return false;
	return true;
}

/* Called with ftlock held. Size to the surrounding font's em and use the same
 * cursor baseline. Refresh the text faces after a possible cache eviction. */
/* HDSatelit: the glyph of chr in the first earlier Replacement font that has it (font.h), or 0. Called with ftlock held,
   only for a code point neither the font of the text nor the Replacement font has, so normal text pays nothing. The
   fonts are made once per paragraph, at the first such code point. Each lookup can push a face out of the FreeType
   cache, so the replacement face and then the face of the text are looked up again, as in hdsFallbackFace. */
FT_UInt eTextPara::hdsEarlierReplacement(unsigned long chr, Font *&font, FT_Face &face)
{
	if (!current_font || earlier_replacements.empty())
		return 0;
	FTC_Manager manager = fontRenderClass::instance->cacheManager;
	if (!earlier_loaded)
	{
		earlier_loaded = true;
		/* oldest first: the skin's Replacement font answers before the fonts plugins registered after it, so the
		   letters look as they did before the plugin was loaded */
		for (std::vector<std::string>::const_reverse_iterator n(earlier_replacements.rbegin()); n != earlier_replacements.rend(); ++n)
		{
			ePtr<Font> f;
			if (*n != replacement_facename && fontRenderClass::instance->getFont(f, *n, current_font->height) == 0 && f)
				earlier_fonts.push_back(f);
		}
	}
	FT_UInt index = 0;
	for (std::vector<ePtr<Font> >::iterator f(earlier_fonts.begin()); f != earlier_fonts.end() && !index; ++f)
	{
		FT_Face candidate = 0;
		if (FTC_Manager_LookupFace(manager, (*f)->scaler.face_id, &candidate) != 0 || !candidate ||
		    FTC_Manager_LookupSize(manager, &(*f)->scaler, &(*f)->size) != 0)
			continue;
		index = FT_Get_Char_Index(candidate, chr);
		if (index)
		{
			font = *f;
			face = candidate;
		}
	}
	if (replacement_font &&
	    (FTC_Manager_LookupFace(manager, replacement_font->scaler.face_id, &replacement_face) != 0 ||
	     FTC_Manager_LookupSize(manager, &replacement_font->scaler, &replacement_font->size) != 0))
		replacement_face = 0;
	if (FTC_Manager_LookupFace(manager, current_font->scaler.face_id, &current_face) != 0 ||
	    FTC_Manager_LookupSize(manager, &current_font->scaler, &current_font->size) != 0)
		return 0;
	return index;
}

bool eTextPara::hdsEmojiFace()
{
	if (emoji_facename.empty() || !current_font)
		return false;
	if (!emoji_font)
		fontRenderClass::instance->getFont(emoji_font, emoji_facename, current_font->height);
	return hdsExtraFace(emoji_font, emoji_face);
}

bool eTextPara::hdsExtraFace(ePtr<Font> &font, FT_Face &face)
{
	if (!font)
		return false;
	FTC_Manager manager = fontRenderClass::instance->cacheManager;
	bool ready = FTC_Manager_LookupFace(manager, font->scaler.face_id, &face) == 0 &&
	             FTC_Manager_LookupSize(manager, &font->scaler, &font->size) == 0;
	/* Even a failed size lookup may have evicted a text face. */
	if (!ready)
	{
		font = 0;
		face = 0;
	}
	if (replacement_font &&
	    (FTC_Manager_LookupFace(manager, replacement_font->scaler.face_id, &replacement_face) != 0 ||
	     FTC_Manager_LookupSize(manager, &replacement_font->scaler, &replacement_font->size) != 0))
		replacement_face = 0;
	if (FTC_Manager_LookupFace(manager, current_font->scaler.face_id, &current_face) != 0 ||
	    FTC_Manager_LookupSize(manager, &current_font->scaler, &current_font->size) != 0)
		return false;
	return ready;
}

void eTextPara::setFont(Font *fnt, Font *replacement)
{
	if (!fnt)
		return;
	current_font=fnt;
	replacement_font=replacement;
	fallback_font=0;
	fallback_face=0;
	emoji_font=0;
	emoji_face=0;
	earlier_fonts.clear();
	earlier_loaded=false;
	singleLock s(ftlock);

			// we ask for replacment_font first becauseof the cache
	if (replacement_font)
	{
		if ((FTC_Manager_LookupFace(fontRenderClass::instance->cacheManager,
					    replacement_font->scaler.face_id,
					    &replacement_face) < 0) ||
		    (FTC_Manager_LookupSize(fontRenderClass::instance->cacheManager,
					    &replacement_font->scaler,
					    &replacement_font->size) < 0))
		{
			eDebug("FTC_Manager_Lookup_Size failed!");
			return;
		}
	}
	if (current_font)
	{
		if ((FTC_Manager_LookupFace(fontRenderClass::instance->cacheManager,
					    current_font->scaler.face_id,
					    &current_face) < 0) ||
		    (FTC_Manager_LookupSize(fontRenderClass::instance->cacheManager,
					    &current_font->scaler,
					    &current_font->size) < 0))
		{
			eDebug("FTC_Manager_Lookup_Size failed!");
			return;
		}
	}
	previous=0;
	use_kerning=FT_HAS_KERNING(current_face);
}

/* HDSatelit (the text subtitles, lib/gui/esubtitle.cpp): how many of the code points renderString would
   leave out with the font registered as `face`, because neither that font nor the replacement font has a glyph for
   them (they are skipped, with only a debug line); -1 if there is no font with that name. The subtitles use it to keep
   the skin font for a text the chosen font cannot draw whole (Tiresias has Latin-1 only: no ă, ș, ț).
   The faces are looked up one after the other: a face from the cache may be dropped by the next lookup. */
int eTextPara::missingGlyphs(const std::string &face, const std::vector<unsigned long> &codes, bool own)
{
	fontRenderClass *render = fontRenderClass::getInstance();
	if (!render)
		return -1;
	FTC_FaceID id = render->getFaceID(face);
	if (!id)
		return -1;
	FTC_FaceID replacement_id = replacement_facename.empty() ? 0 : render->getFaceID(replacement_facename);
	singleLock s(ftlock);
	FT_Face ft_face = 0;
	if (FTC_Manager_LookupFace(render->cacheManager, id, &ft_face) != 0 || !ft_face)
		return -1;
	std::vector<unsigned long> missing;
	for (std::vector<unsigned long>::const_iterator i(codes.begin()); i != codes.end(); ++i)
	{
		if (!emoji_facename.empty() && hdsEmojiControl(*i))
			continue;
		if (forced_replaces.find(*i) != forced_replaces.end() || !FT_Get_Char_Index(ft_face, *i))
			missing.push_back(*i);
	}
	if (missing.empty())
		return 0;
	FT_Face ft_replacement = 0;
	if (replacement_id && FTC_Manager_LookupFace(render->cacheManager, replacement_id, &ft_replacement) == 0 && ft_replacement)
	{
		std::vector<unsigned long> still;
		for (std::vector<unsigned long>::const_iterator i(missing.begin()); i != missing.end(); ++i)
			if (!FT_Get_Char_Index(ft_replacement, *i))
				still.push_back(*i);
		missing.swap(still);
	}
	/* HDSatelit: the earlier Replacement fonts too, as renderString (font.h) */
	for (std::vector<std::string>::const_iterator n(earlier_replacements.begin()); n != earlier_replacements.end() && !missing.empty(); ++n)
	{
		FTC_FaceID earlier_id = *n == replacement_facename ? 0 : render->getFaceID(*n);
		FT_Face ft_earlier = 0;
		if (!earlier_id || FTC_Manager_LookupFace(render->cacheManager, earlier_id, &ft_earlier) != 0 || !ft_earlier)
			continue;
		std::vector<unsigned long> still;
		for (std::vector<unsigned long>::const_iterator i(missing.begin()); i != missing.end(); ++i)
			if (!FT_Get_Char_Index(ft_earlier, *i))
				still.push_back(*i);
		missing.swap(still);
	}
	if (missing.empty())
		return 0;
	/* HDSatelit: what the fallback font draws is not missing (renderString takes it from there); with own, only its symbols */
	FTC_FaceID fallback_id = fallback_facename.empty() ? 0 : render->getFaceID(fallback_facename);
	FT_Face ft_fallback = 0;
	bool have_fallback = fallback_id && FTC_Manager_LookupFace(render->cacheManager, fallback_id, &ft_fallback) == 0 && ft_fallback;
	std::vector<unsigned long> still;
	for (std::vector<unsigned long>::const_iterator i(missing.begin()); i != missing.end(); ++i)
		if (!have_fallback || !(own ? hdsFallbackSymbol(*i) : hdsFallbackAny(*i)) || !FT_Get_Char_Index(ft_fallback, *i))
			still.push_back(*i);
	/* Count the same Arabic glyphs as the renderer. Keep the subtitle own-face check strict. */
	if (!own && !arabic_facename.empty() && std::find_if(still.begin(), still.end(), hdsArabicCode) != still.end())
	{
		FTC_FaceID arabic_id = render->getFaceID(arabic_facename);
		FT_Face arabic = 0;
		if (arabic_id && FTC_Manager_LookupFace(render->cacheManager, arabic_id, &arabic) == 0 && arabic)
			still.erase(std::remove_if(still.begin(), still.end(), [arabic](unsigned long cp) {
				return hdsArabicCode(cp) && FT_Get_Char_Index(arabic, cp);
			}), still.end());
	}
	FTC_FaceID emoji_id = emoji_facename.empty() ? 0 : render->getFaceID(emoji_facename);
	FT_Face ft_emoji = 0;
	bool have_emoji = !still.empty() && emoji_id && FTC_Manager_LookupFace(render->cacheManager, emoji_id, &ft_emoji) == 0 && ft_emoji;
	int count = 0;
	for (std::vector<unsigned long>::const_iterator i(still.begin()); i != still.end(); ++i)
		if (!have_emoji || !hdsEmojiCode(*i) || !FT_Get_Char_Index(ft_emoji, *i))
			count++;
	return count;
}

void
shape (std::vector<unsigned long> &string, const std::vector<unsigned long> &text);

int eTextPara::renderString(const char *string, int rflags)
{
	singleLock s(ftlock);
	
	if (!current_font)
		return -1;

	if ((FTC_Manager_LookupFace(fontRenderClass::instance->cacheManager,
 				    current_font->scaler.face_id,
 				    &current_face) < 0) ||
	    (FTC_Manager_LookupSize(fontRenderClass::instance->cacheManager,
				    &current_font->scaler,
				    &current_font->size) < 0))
	{
		eDebug("FTC_Manager_Lookup_Size failed!");
		return -1;
	}

	if (!current_face)
		eFatal("eTextPara::renderString: no current_face");
	if (!current_face->size)
		eFatal("eTextPara::renderString: no current_face->size");

	if (cursor.y()==-1)
	{
		cursor=ePoint(area.x(), area.y()+(current_face->size->metrics.ascender>>6));
		left=cursor.x();
	}

	std::vector<unsigned long> uc_string, uc_visual;
	if (string)
		uc_string.reserve(strlen(string));
	
	const char *p = string ? string : "";

	while (*p)
	{
		unsigned int unicode=(unsigned char)*p++;

		if (unicode & 0x80) // UTF-8
		{
				/* a lead byte is decoded only when all its continuation bytes (0x80..0xBF) follow. Text that is not
				   UTF-8 (a file name with Latin-1 bytes, which Python passes on unchanged) used to lose the bytes
				   after such a lead byte: "Film \xe9\xe8 latin1" was drawn as "Film latin1". Now the lead byte is
				   taken as Latin-1, as stray 0x80..0xBF and 0xF8..0xFF bytes already were, and decoding goes on
				   with the next byte. Valid UTF-8 decodes as before. */
			int follow = ((unicode & 0xE0) == 0xC0) ? 1 : ((unicode & 0xF0) == 0xE0) ? 2 : ((unicode & 0xF8) == 0xF0) ? 3 : 0;
			int n = 0;
			while (n < follow && (((unsigned char)p[n]) & 0xC0) == 0x80) // stops at the terminating '\0'
				++n;
			if (follow && n == follow)
			{
				unicode &= 0xFF >> (follow + 2); // 0x1F, 0x0F, 0x07
				for (n = 0; n < follow; ++n)
					unicode = (unicode << 6) | ((unsigned char)*p++ & 0x3F);
			}
		}
		uc_string.push_back(unicode);
	}

	/* HDSatelit: with the colour emoji font, the code points the text asks to show as emoji (followed by U+FE0F) or as
	   text (followed by U+FE0E), read in logical order, before the right to left reordering; kept by code point for the
	   whole string (the same emoji once with U+FE0F and once without is drawn as emoji both times) */
	std::set<unsigned long> as_emoji, as_text;
	if (!(rflags&RS_DIRECT) && !emoji_color_facename.empty())
		for (size_t k = 1; k < uc_string.size(); ++k)
		{
			if (uc_string[k] == 0xFE0F)
				as_emoji.insert(uc_string[k - 1]);
			else if (uc_string[k] == 0xFE0E)
				as_text.insert(uc_string[k - 1]);
		}

	std::vector<unsigned long> uc_shape;

		// character -> glyph conversion
	shape(uc_shape, uc_string);
	
		// now do the usual logical->visual reordering
	int size=uc_shape.size();
	FriBidiCharType dir=FRIBIDI_TYPE_ON;
	uc_visual.resize(size);
	// gaaanz lahm, aber anders geht das leider nicht, sorry.
	FriBidiChar array[size], target[size];
	std::copy(uc_shape.begin(), uc_shape.end(), array);
	fribidi_log2vis(array, size, &dir, target, 0, 0, 0);
	uc_visual.assign(target, target+size);

	glyphs.reserve(size);
	
	int nextflags = 0;
	
	unsigned long newcolor = 0; /* HDSatelit: the colour codes \c and \C (see below) */
	bool activate_newcolor = false;
	bool activate_colorreset = false;
	ePtr<Font> arabic_font;

	for (std::vector<unsigned long>::const_iterator i(uc_visual.begin());
		i != uc_visual.end(); ++i)
	{
		int isprintable=1;
		int flags = nextflags;
		nextflags = 0;
		unsigned long chr = *i;
		if (!(rflags&RS_DIRECT) && !emoji_facename.empty() && hdsEmojiControl(chr))
		{
			nextflags = flags;
			continue;
		}

		if (!(rflags&RS_DIRECT))
		{
			switch (chr)
			{
			case '\\':
			{
				if ((i + 1) == uc_visual.end())
					break;
				unsigned long c = *(i+1);
				switch (c)
				{
					case 'n':
						i++;
						goto newline;
					case 't':
						i++;
						goto tab;
					case 'r':
						i++;
						goto nprint;
					case 'c':
					{
						/* HDSatelit: \c + 8 hex digits AARRGGBB colours the next letters, as in the GPL enigma2 sources
						   (OE-Alliance, lib/gdi/font.cpp); the old notation writes A..F as : ; < = > ? (AJPanel uses it) */
						unsigned long color = 0;
						int codeidx;
						for (codeidx = 0; codeidx < 8; codeidx++)
						{
							if ((i + 2 + codeidx) == uc_visual.end())
								break;
							unsigned long cc = *(i + 2 + codeidx);
							if (cc >= '0' && cc <= '9')
								color = (color << 4) | (cc - '0');
							else if (cc >= 'a' && cc <= 'f')
								color = (color << 4) | (cc - 'a' + 10);
							else if (cc >= 'A' && cc <= 'F')
								color = (color << 4) | (cc - 'A' + 10);
							else if (cc >= ':' && cc <= '?')
								color = (color << 4) | (cc & 0x0f);
							else
								break;
						}
						if (codeidx == 8)
						{
							newcolor = color;
							activate_newcolor = true;
							activate_colorreset = false;
							isprintable = 0;
							i += 1 + codeidx;
						}
						break;
					}
					case 'C':
						/* HDSatelit: \C goes back to the colour of the widget */
						activate_colorreset = true;
						activate_newcolor = false;
						isprintable = 0;
						++i;
						break;
					default:
					;
				}
				break;
			}
			case '\t':
tab:		isprintable=0;
				cursor+=ePoint(current_font->tabwidth, 0);
				cursor-=ePoint(cursor.x()%current_font->tabwidth, 0);
				break;
			case 0x8A:
			case 0xE08A:
			case '\n':
newline:isprintable=0;
				newLine(rflags);
				nextflags|=GS_ISFIRST;
				break;
			case '\r':
			case 0x86: case 0xE086:
			case 0x87: case 0xE087:
nprint:	isprintable=0;
				break;
			case 0xAD: // soft-hyphen
				flags |= GS_SOFTHYPHEN;
				chr = 0x2010; /* hyphen */
				break;
			case 0x2010:
			case '-':
				flags |= GS_HYPHEN;
				break;
			case ' ':
				flags|=GS_ISSPACE;
			default:
				break;
			}
		}
		if (isprintable)
		{
			size_t glyphsBefore = glyphs.size();
			FT_UInt index = 0;

				/* FIXME: our font doesn't seem to have a hyphen, so use hyphen-minus for it. */
			if (chr == 0x2010)
				chr = '-';

			/* HDSatelit: with the colour emoji font, an emoji shown as emoji (Emoji_Presentation, or followed by U+FE0F)
			   comes from the emoji font even when an earlier font has a black and white glyph for it (the fallback font
			   has the heart U+2764 and U+263A, U+26A0, U+26A1, U+2600, U+2714...). Without the colour font the order stays
			   as before. */
			bool emoji_first = false;
			if (!(rflags&RS_DIRECT) && !emoji_color_facename.empty() && hdsEmojiCode(chr) &&
			    forced_replaces.find(chr) == forced_replaces.end() &&
			    (as_emoji.count(chr) || (hdsEmojiPresentation(chr) && !as_text.count(chr))) && hdsEmojiFace())
			{
				index = FT_Get_Char_Index(emoji_face, chr);
				emoji_first = index != 0;
			}

			if (!emoji_first && forced_replaces.find(chr) == forced_replaces.end())
				index=(rflags&RS_DIRECT)? chr : FT_Get_Char_Index(current_face, chr);

			if (emoji_first)
			{
				previous = 0;
				appendGlyph(emoji_font, emoji_face, index, flags | GS_EMOJI, rflags);
				previous = 0;
			}
			else if (!index)
			{
				if (replacement_face)
					index=(rflags&RS_DIRECT)? chr : FT_Get_Char_Index(replacement_face, chr);

				/* HDSatelit: then the Replacement fonts set before this one (a plugin took the role with a font without
				   these letters: Arabic drawn from the monospaced fallback font, with gaps); no kerning across fonts */
				Font *earlier_font = 0;
				FT_Face earlier_face = 0;
				if (!index && !(rflags&RS_DIRECT))
					index = hdsEarlierReplacement(chr, earlier_font, earlier_face);
				if (index && earlier_font)
				{
					previous = 0;
					appendGlyph(earlier_font, earlier_face, index, flags, rflags);
					previous = 0;
				}
				else if (!index)
				{
					/* Keep the theme's glyphs. Prefer proportional Arabic to the monospaced symbol fallback. */
					FT_Face arabic_face = 0;
					if (!(rflags&RS_DIRECT) && hdsArabicCode(chr) && !arabic_facename.empty())
					{
						if (!arabic_font)
							fontRenderClass::instance->getFont(arabic_font, arabic_facename, current_font->height);
						if (hdsExtraFace(arabic_font, arabic_face))
							index = FT_Get_Char_Index(arabic_face, chr);
					}
					const bool use_arabic = index != 0;
					if (!use_arabic)
					{
						if (!(rflags&RS_DIRECT) && hdsFallbackAny(chr) && hdsFallbackFace())
							index = FT_Get_Char_Index(fallback_face, chr);
					}
					if (!index)
					{
						if (!(rflags&RS_DIRECT) && hdsEmojiCode(chr) && hdsEmojiFace())
							index = FT_Get_Char_Index(emoji_face, chr);
						if (!index)
							eDebug("unicode U+%4lx not present", chr);
						else
						{
							previous = 0;
							appendGlyph(emoji_font, emoji_face, index, as_text.count(chr) ? flags : flags | GS_EMOJI, rflags);
							previous = 0;
						}
					}
					else if (use_arabic)
					{
						previous = 0;
						appendGlyph(arabic_font, arabic_face, index, flags, rflags);
						previous = 0;
					}
					else
					{
						previous = 0;
						appendGlyph(fallback_font, fallback_face, index, flags, rflags);
						previous = 0;
					}
				}
				else
					appendGlyph(replacement_font, replacement_face, index, flags, rflags);
			} else
				appendGlyph(current_font, current_face, index, flags, rflags);

			/* HDSatelit: the first letter drawn after a colour code carries the change (blit) */
			if (glyphs.size() > glyphsBefore && (activate_newcolor || activate_colorreset))
			{
				pGlyph &g = glyphs.back();
				if (activate_colorreset)
					g.flags |= GS_COLORRESET;
				else
				{
					g.flags |= GS_COLORCHANGE;
					g.newcolor = newcolor;
				}
				activate_newcolor = false;
				activate_colorreset = false;
			}
		}
	}
	bboxValid=false;
	calc_bbox();
	doTopBottomReordering = (dir & FRIBIDI_MASK_RTL) != 0;
	if (doTopBottomReordering)
	{
		realign(dirRight);
	}

	if (charCount)
	{
		lineOffsets.push_back(cursor.y());
		lineChars.push_back(charCount);
		charCount=0;
	}

	return 0;
}

void eTextPara::blit(gDC &dc, const ePoint &offset, const gRGB &background, const gRGB &foreground)
{
	blit(dc, offset, background, foreground, false);
}

void eTextPara::blit(gDC &dc, const ePoint &offset, const gRGB &background, const gRGB &foreground, bool colour_emoji)
{
	singleLock s(ftlock);
	
	if (!current_font)
		return;

	if ((FTC_Manager_LookupFace(fontRenderClass::instance->cacheManager,
 				    current_font->scaler.face_id,
 				    &current_face) < 0) ||
	    (FTC_Manager_LookupSize(fontRenderClass::instance->cacheManager,
				    &current_font->scaler,
				    &current_font->size) < 0))
	{
		eDebug("FTC_Manager_Lookup_Size failed!");
		return;
	}

	ePtr<gPixmap> target;
	dc.getPixmap(target);
	gSurface *surface = target->surface;

	int opcode;

	gColor *lookup8, lookup8_invert[16];
	gColor *lookup8_normal=0;

	__u16 lookup16_normal[16], lookup16_invert[16], *lookup16;
	__u32 lookup32_normal[16], lookup32_invert[16], *lookup32;

	/* HDSatelit: the colour tables are made for one foreground colour; the colour codes in the text (\c........ and \C,
	   see renderString) change it in the middle of the text, as in the GPL enigma2 sources (OE-Alliance, lib/gdi/font.cpp) */
	if (surface->bpp == 8)
		opcode = surface->clut.data ? 0 : 1;
	else if (surface->bpp == 16)
		opcode = 2;
	else if (surface->bpp == 32)
		opcode = 3;
	else
	{
		eWarning("can't render to %dbpp", surface->bpp);
		return;
	}

	auto colorTables = [&](const gRGB &foreground)
	{
	if (surface->bpp == 8)
	{
		if (surface->clut.data)
		{
			lookup8_normal=getColor(surface->clut, background, foreground).lookup;

			int i;
			for (i=0; i<16; ++i)
				lookup8_invert[i] = lookup8_normal[i^0xF];
		}
	} else if (surface->bpp == 16)
	{
		for (int i=0; i<16; ++i)
		{
#define BLEND(y, x, a) (y + (((x-y) * a)>>8))
			unsigned char da = background.a, dr = background.r, dg = background.g, db = background.b;
			int sa = i * 16;
			if (sa < 256)
			{
				dr = BLEND(background.r, foreground.r, sa) & 0xFF;
				dg = BLEND(background.g, foreground.g, sa) & 0xFF;
				db = BLEND(background.b, foreground.b, sa) & 0xFF;
			}
#undef BLEND
#if BYTE_ORDER == LITTLE_ENDIAN
			lookup16_normal[i] = bswap_16(((db >> 3) << 11) | ((dg >> 2) << 5) | (dr >> 3));
#else
			lookup16_normal[i] = ((db >> 3) << 11) | ((dg >> 2) << 5) | (dr >> 3);
#endif
			da ^= 0xFF;
			(void)da;
		}
		for (int i=0; i<16; ++i)
			lookup16_invert[i]=lookup16_normal[i^0xF];
	} else if (surface->bpp == 32)
	{
		for (int i=0; i<16; ++i)
		{
#define BLEND(y, x, a) (y + (((x-y) * a)>>8))

			unsigned char da = background.a, dr = background.r, dg = background.g, db = background.b;
			int sa = i * 16;
			if (sa < 256)
			{
				da = BLEND(background.a, foreground.a, sa) & 0xFF;
				dr = BLEND(background.r, foreground.r, sa) & 0xFF;
				dg = BLEND(background.g, foreground.g, sa) & 0xFF;
				db = BLEND(background.b, foreground.b, sa) & 0xFF;
			}
#undef BLEND
			da ^= 0xFF;
			lookup32_normal[i]=db | (dg << 8) | (dr << 16) | (da << 24);;
		}
		for (int i=0; i<16; ++i)
			lookup32_invert[i]=lookup32_normal[i^0xF];
	}
	};

	bool hasColorCodes = false, hasEmoji = false;
	for (glyphString::const_iterator g(glyphs.begin()); g != glyphs.end() && !(hasColorCodes && hasEmoji); ++g)
	{
		if (g->flags & (GS_COLORCHANGE|GS_COLORRESET))
			hasColorCodes = true;
		if (g->flags & GS_EMOJI)
			hasEmoji = true;
	}

	/* HDSatelit: colour emoji only when the caller asks for them (not for shadow, outline and mask passes), on 32 bit
	   surfaces, with emoji-color.font registered (see the constructor) */
	FTC_FaceID colour_id = 0;
	if (colour_emoji && hasEmoji && opcode == 3 && !emoji_color_facename.empty())
		colour_id = fontRenderClass::instance->getFaceID(emoji_color_facename);

	colorTables(foreground);

	gRegion area(eRect(0, 0, surface->x, surface->y));
	gRegion clip = dc.getClip() & area;

	int buffer_stride=surface->stride;

	for (unsigned int c = 0; c < clip.rects.size(); ++c)
	{
		std::list<int>::reverse_iterator line_offs_it(lineOffsets.rbegin());
		std::list<int>::iterator line_chars_it(lineChars.begin());
		int line_offs=0;
		int line_chars=0;
		if (hasColorCodes && c)
			colorTables(foreground); /* each clip rectangle starts again with the colour of the widget */
		for (glyphString::iterator i(glyphs.begin()); i != glyphs.end(); ++i, --line_chars)
		{
			while(!line_chars)
			{
				line_offs = *(line_offs_it++);
				line_chars = *(line_chars_it++);
			}

			if (i->flags & GS_COLORRESET)
				colorTables(foreground);
			else if (i->flags & GS_COLORCHANGE)
				colorTables(gRGB(i->newcolor));

			if (i->flags & GS_SOFTHYPHEN)
				continue;

			/* HDSatelit: the same glyph number from the colour font, drawn in its own colours toward the background (not
			   in the colour of the text); an inverted glyph, or one the colour font has no layers for, stays as before */
			if (colour_id && (i->flags & GS_EMOJI) && !(i->flags & GS_INVERT))
			{
				FTC_ImageTypeRec colour = hdsColorImageType(i->font->font, colour_id);
				HdsFontBitmap colour_bitmap;
				if (!fontRenderClass::instance->getGlyphBitmap(&colour, i->glyph_index, &colour_bitmap) &&
				    colour_bitmap.mode == FT_PIXEL_MODE_BGRA)
				{
					hdsBlitColorGlyph((unsigned char *)surface->data, buffer_stride,
						clip.rects[c].left(), clip.rects[c].top(), clip.rects[c].right(), clip.rects[c].bottom(),
						colour_bitmap, i->x + colour_bitmap.left + offset.x(),
						(doTopBottomReordering ? line_offs : i->y) - colour_bitmap.top + offset.y(),
						background.a, background.r, background.g, background.b);
					continue;
				}
			}

			if (!(i->flags & GS_INVERT))
			{
				lookup8 = lookup8_normal;
				lookup16 = lookup16_normal;
				lookup32 = lookup32_normal;
			} else
			{
				lookup8 = lookup8_invert;
				lookup16 = lookup16_invert;
				lookup32 = lookup32_invert;
			}

			HdsFontBitmap bitmap_view;
			HdsFontBitmap *glyph_bitmap = &bitmap_view;
			if (fontRenderClass::instance->getGlyphBitmap(&i->font->font, i->glyph_index, glyph_bitmap))
				continue;
			int rx=i->x+glyph_bitmap->left + offset.x();
			int ry=(doTopBottomReordering ? line_offs : i->y) - glyph_bitmap->top + offset.y();

			__u8 *d=(__u8*)(surface->data)+buffer_stride*ry+rx*surface->bypp;
			__u8 *s=glyph_bitmap->buffer;
			int sx=glyph_bitmap->width;
			int sy=glyph_bitmap->height;
			if ((sy+ry) >= clip.rects[c].bottom())
				sy=clip.rects[c].bottom()-ry;
			if ((sx+rx) >= clip.rects[c].right())
				sx=clip.rects[c].right()-rx;
			if (rx < clip.rects[c].left())
			{
				int diff=clip.rects[c].left()-rx;
				s+=diff;
				sx-=diff;
				rx+=diff;
				d+=diff*surface->bypp;
			}
			if (ry < clip.rects[c].top())
			{
				int diff=clip.rects[c].top()-ry;
				s+=diff*glyph_bitmap->pitch;
				sy-=diff;
				ry+=diff;
				d+=diff*buffer_stride;
			}
			if (sx>0)
			{
				switch(opcode) {
				case 0: // 4bit lookup to 8bit
					for (int ay=0; ay<sy; ay++)
					{
						__u8 *td=d;
						int ax;
						for (ax=0; ax<sx; ax++)
						{
							int b=(*s++)>>4;
							if(b)
								*td++=lookup8[b];
							else
								td++;
						}
						s+=glyph_bitmap->pitch-sx;
						d+=buffer_stride;
					}
					break;
				case 1: // 8bit direct
					for (int ay=0; ay<sy; ay++)
					{
						__u8 *td=d;
						int ax;
						for (ax=0; ax<sx; ax++)
						{
							int b=*s++;
							*td++^=b;
						}
						s+=glyph_bitmap->pitch-sx;
						d+=buffer_stride;
					}
					break;
				case 2: // 16bit
					for (int ay=0; ay<sy; ay++)
					{
						__u16 *td=(__u16*)d;
						int ax;
						for (ax=0; ax<sx; ax++)
						{
							int b=(*s++)>>4;
							if(b)
								*td++=lookup16[b];
							else
								td++;
						}
						s+=glyph_bitmap->pitch-sx;
						d+=buffer_stride;
					}
					break;
				case 3: // 32bit
					for (int ay=0; ay<sy; ay++)
					{
						__u32 *td=(__u32*)d;
						int ax;
						for (ax=0; ax<sx; ax++)
						{
							int b=(*s++)>>4;
							if(b)
								*td++=lookup32[b];
							else
								td++;
						}
						s+=glyph_bitmap->pitch-sx;
						d+=buffer_stride;
					}
				default:
					break;
				}
			}
		}
	}
}

void eTextPara::realign(int dir)	// der code hier ist ein wenig merkwuerdig.
{
	glyphString::iterator begin(glyphs.begin()), c(glyphs.begin()), end(glyphs.begin()), last;
	if (dir==dirLeft && !isRightToLeft())
		return;
	while (c != glyphs.end())
	{
		int linelength=0;
		int numspaces=0, num=0;
		begin=end;
		
		ASSERT( end != glyphs.end());
		
			// zeilenende suchen
		do {
			last=end;
			++end;
		} while ((end != glyphs.end()) && (!(end->flags&GS_ISFIRST)));
			// end zeigt jetzt auf begin der naechsten zeile
		
		for (c=begin; c!=end; ++c)
		{
				// space am zeilenende skippen
			if ((c==last) && (c->flags&GS_ISSPACE))
				continue;

			if (c->flags&GS_ISSPACE)
				numspaces++;
			linelength+=c->w;
			num++;
		}

		switch (dir)
		{
		case dirLeft:
		case dirRight:
		case dirCenter:
		{
			int offset=dir==dirLeft ? 0 : area.width()-linelength;
			if (dir==dirCenter)
				offset/=2;
			offset+=area.left();
			while (begin != end)
			{
				begin->bbox.moveBy(offset-begin->x,0);
				begin->x=offset;
				offset+=begin->w;
				++begin;
			}
			break;
		}
		case dirBlock:
		{
			if (end == glyphs.end())		// letzte zeile linksbuendig lassen
				continue;
			int spacemode;
			if (numspaces)
				spacemode=1;
			else
				spacemode=0;
			if ((!spacemode) && (num<2))
				break;
			int off=(area.width()-linelength)*256/(spacemode?numspaces:(num-1));
			int curoff=0;
			while (begin != end)
			{
				int doadd=0;
				if ((!spacemode) || (begin->flags&GS_ISSPACE))
					doadd=1;
				begin->x+=curoff>>8;
				begin->bbox.moveBy(curoff>>8,0);
				if (doadd)
					curoff+=off;
				++begin;
			}
			break;
		}
		}
	}
	bboxValid=false;
	calc_bbox();
}

void eTextPara::clear()
{
	singleLock s(ftlock);

	current_font = 0;
	replacement_font = 0;
	fallback_font = 0;
	fallback_face = 0;
	emoji_font = 0;
	emoji_face = 0;
	earlier_fonts.clear();
	earlier_loaded = false;

	glyphs.clear();
}

eAutoInitP0<fontRenderClass> init_fontRenderClass(eAutoInitNumbers::graphic-1, "Font Render Class");
