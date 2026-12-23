/* Modified by moneasoftware.com and hdsatelit.com, 2026 */
#ifndef __FONT_H
#define __FONT_H

#ifndef SWIG

#include <ft2build.h>
#include FT_FREETYPE_H
#include FT_CACHE_H
#include FT_CACHE_IMAGE_H
#include FT_CACHE_SMALL_BITMAPS_H
#include <lib/gdi/hdsfontbitmap.h>
typedef FTC_ImageCache FTC_Image_Cache;
typedef FTC_ImageTypeRec FTC_Image_Desc;
typedef FTC_SBitCache FTC_SBit_Cache;
#include <vector>
#include <list>

#include <lib/gdi/fb.h>
#include <lib/gdi/esize.h>
#include <lib/gdi/epoint.h>
#include <lib/gdi/erect.h>
#include <string>
#include <lib/base/object.h> 

#include <set>

class FontRenderClass;
class Font;
class gDC;
class gFont;
class gRGB;

#endif
class fontRenderClass
{ 
#ifndef SWIG
	friend class Font;
	friend class eTextPara;
	fbClass *fb;
	struct fontListEntry
	{
		std::string filename, face;
		int scale; // 100 is 1:1
		int renderflags; // HDSatelit: FreeType load flags added to FT_LOAD_DEFAULT (addFont, fifth argument; 0 = none)
		fontListEntry *next;
		~fontListEntry();
	} *font;

	FT_Library library;
	FTC_Manager			cacheManager;				/* the cache manager							 */
	FTC_Image_Cache	imageCache;					/* the glyph image cache					 */
	FTC_SBit_Cache	 sbitsCache;				/* the glyph small bitmaps cache	 */

	FTC_FaceID getFaceID(const std::string &face);
	FT_Error getGlyphBitmap(FTC_Image_Desc *font, FT_ULong glyph_index, HdsFontBitmap *sbit);
	static fontRenderClass *instance;
#else
	fontRenderClass();
	~fontRenderClass();
#endif
public:
	float getLineHeight(const gFont& font);
	static fontRenderClass *getInstance();
#ifndef SWIG
	/* Changes on any modification of the fonts used by measurement. For C++ only (elabel.cpp): under SWIG, unsigned
	   long long brings SWIG_From_unsigned_SS_long_SS_long, which does not compile with PyLong_FromLong from python.h. */
	static unsigned long long getFontGeneration();
	std::string AddFont(const std::string &filename, const std::string &name, int scale, int renderflags = 0);
	FT_Error FTC_Face_Requester(FTC_FaceID	face_id, FT_Face* aface);
	int getFont(ePtr<Font> &font, const std::string &face, int size, int tabwidth=-1);
	/* HDSatelit: the names given to addFont until now, each once, the newest first (getFontFaces in enigma_python.i) */
	std::vector<std::string> getFontFaces();
	fontRenderClass();
	~fontRenderClass();
#endif
};

#ifndef SWIG

#define RS_WRAP		1
#define RS_DOT		2
#define RS_DIRECT	4
#define RS_FADE		8

#define GS_ISSPACE  1
#define GS_ISFIRST  2
#define GS_USED			4
#define GS_INVERT   8
#define GS_SOFTHYPHEN 16
#define GS_HYPHEN   32
#define GS_CANBREAK (GS_ISSPACE|GS_SOFTHYPHEN|GS_HYPHEN)
/* HDSatelit: colour codes in the text, as in the GPL enigma2 sources (OE-Alliance): \c + 8 hex digits AARRGGBB (or the old
   notation : ; < = > ? for A..F) colours the next letters, \C goes back to the colour of the widget */
#define GS_COLORCHANGE 64
#define GS_COLORRESET 128
/* HDSatelit: the glyph comes from the emoji font; blit draws it in colour on 32 bit surfaces when emoji-color.font is there */
#define GS_EMOJI 256

struct pGlyph
{
	int x, y, w;
	ePtr<Font> font;
	FT_ULong glyph_index;
	int flags;
	eRect bbox;
	unsigned long newcolor;
	pGlyph(): x(0), y(0), w(0), glyph_index(0), flags(0), newcolor(0) {}
};

typedef std::vector<pGlyph> glyphString;

class Font;
class eLCD;

class eTextPara: public iObject
{
	DECLARE_REF(eTextPara);
	ePtr<Font> current_font, replacement_font, fallback_font;
	FT_Face current_face, replacement_face, fallback_face;
	ePtr<Font> emoji_font;
	FT_Face emoji_face;
	int use_kerning;
	int previous;
	static std::string replacement_facename;
	/* HDSatelit: the Replacement fonts set before the current one, newest first. A plugin that calls addFont(..., 1)
	   with an icon or Latin font takes the Replacement role for every screen; the letters that font lacks are then
	   looked up in these, oldest first (the skin's own Replacement font), before the monospaced fallback font
	   (font.cpp). At most 8 names. */
	static std::vector<std::string> earlier_replacements;
	std::vector<ePtr<Font> > earlier_fonts;
	bool earlier_loaded;
	/* HDSatelit: the third font, after the font of the text and the Replacement font, only for symbols (font.cpp) */
	static std::string fallback_facename;
	static std::string arabic_facename;
	static std::string emoji_facename;
	/* HDSatelit: the colour layers of the emoji font, same glyph numbers (font.cpp, hdsfontbitmap.h); empty = none */
	static std::string emoji_color_facename;
	static std::set<int> forced_replaces;

	eRect area;
	ePoint cursor;
	eSize maximum;
	int left;
	glyphString glyphs;
	std::list<int> lineOffsets;
	std::list<int> lineChars;
	int charCount;
	bool doTopBottomReordering;

	int appendGlyph(Font *current_font, FT_Face current_face, FT_UInt glyphIndex, int flags, int rflags);
	void newLine(int flags);
	void setFont(Font *font, Font *replacement_font);
	bool hdsExtraFace(ePtr<Font> &font, FT_Face &face);
	bool hdsFallbackFace();
	bool hdsEmojiFace();
	FT_UInt hdsEarlierReplacement(unsigned long chr, Font *&font, FT_Face &face);
	eRect boundBox;
	void calc_bbox();
	int bboxValid;
	void clear();
public:
	eTextPara(eRect area, ePoint start=ePoint(-1, -1))
		:current_font(0), replacement_font(0), fallback_font(0), current_face(0), replacement_face(0), fallback_face(0)
		,emoji_font(0), emoji_face(0), earlier_loaded(false)
		,area(area), cursor(start), maximum(0, 0), left(start.x()), charCount(0)
		,doTopBottomReordering(false), bboxValid(0)
	{
	}
	virtual ~eTextPara();
	
	static void setReplacementFont(std::string font);
	static void setFallbackFont(std::string font);
	static void setArabicFont(std::string font);
	static void setEmojiFont(std::string font);
	static void setEmojiColorFont(std::string font);
	static void forceReplacementGlyph(int unicode);
	/* HDSatelit: how many of the code points have no glyph in the font `face` nor in the replacement font, nor in the
	   fallback font: the ones renderString leaves out (-1: no such font). own = true (the subtitles): a letter only the
	   fallback font has counts as missing too, so the chosen font must write the text whole by itself (symbols excepted) */
	static int missingGlyphs(const std::string &face, const std::vector<unsigned long> &codes, bool own = false);

	void setFont(const gFont *font);
	int renderString(const char *string, int flags=0);



	void blit(gDC &dc, const ePoint &offset, const gRGB &background, const gRGB &foreground);
	/* HDSatelit: colour_emoji = the emoji in their own colours where the surface allows it (the text passes of
	   lib/gdi/grc.cpp without RT_EMOJI_MONO); the 4 argument form (the masks drawn directly: subtitles, teletext, boot
	   screen) keeps them monochrome */
	void blit(gDC &dc, const ePoint &offset, const gRGB &background, const gRGB &foreground, bool colour_emoji);

	enum
	{
		dirLeft, dirRight, dirCenter, dirBlock
	};

	void realign(int dir);
	bool isRightToLeft() const { return doTopBottomReordering; }

	const eRect & getBoundBox()
	{
		if (!bboxValid)
			calc_bbox();

		return boundBox;
	}
	
	const int size() const
	{
		return glyphs.size();
	}

	const eRect& getGlyphBBox(int num) const
	{
		ASSERT(num >= 0);
		ASSERT(num < (int)glyphs.size());
		return glyphs[num].bbox;
	}
	
	// Scope the colour to this paragraph, leaving the painter unchanged.
	void setInitialColor(unsigned long rgb)
	{
		if (!glyphs.empty())
		{
			pGlyph &first = glyphs.front();
			first.flags = (first.flags & ~GS_COLORRESET) | GS_COLORCHANGE;
			first.newcolor = rgb;
		}
	}

	void setGlyphFlag(int g, int f)
	{
		ASSERT(g >= 0);
		ASSERT(g < (int)glyphs.size());
		glyphs[g].flags |= f;
	}

	void clearGlyphFlag(int g, int f)
	{
		ASSERT(g >= 0);
		ASSERT(g < (int)glyphs.size());
		glyphs[g].flags |= f;
	}
};

class Font: public iObject
{
	DECLARE_REF(Font);
public:
	FTC_ScalerRec scaler;
	FTC_Image_Desc font;
	fontRenderClass *renderer;
	FT_Error getGlyphBitmap(FT_ULong glyph_index, HdsFontBitmap *sbit);
	FT_Face face;
	FT_Size size;
	
	int tabwidth;
	int height;
	Font(fontRenderClass *render, FTC_FaceID faceid, int isize, int tabwidth);
	virtual ~Font();
};

extern fontRenderClass *font;

#else
/* Only expose the skin loader's static setters. Paragraphs belong to the renderer. */
class eTextPara
{
	eTextPara();
	~eTextPara();
public:
	static void setReplacementFont(std::string font);
	static void setArabicFont(std::string font);
};
#endif  // !SWIG

#endif
