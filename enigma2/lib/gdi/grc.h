/* Modified by moneasoftware.com and hdsatelit.com, 2026 */
#ifndef __grc_h
#define __grc_h

/*
	gPainter ist die high-level version. die highlevel daten werden zu low level opcodes ueber
	die gRC-queue geschickt und landen beim gDC der hardwarespezifisch ist, meist aber auf einen
	gPixmap aufsetzt (und damit unbeschleunigt ist).
*/

// for debugging use:
//#define SYNC_PAINT
#undef SYNC_PAINT

#include <pthread.h>
#include <stack>
#include <list>

#include <string>
#include <lib/base/elock.h>
#include <lib/base/message.h>
#include <lib/gdi/erect.h>
#include <lib/gdi/gpixmap.h>
#include <lib/gdi/region.h>
#include <lib/gdi/gfont.h>
#include <lib/gdi/compositing.h>

class eTextPara;
struct gDesenNetezit;
struct gHdsAnimatie;

class gDC;
struct gOpcode
{
	enum Opcode
	{
		renderText,
		renderPara,
		setFont,
		
		fill, fillRegion, clear,
		blit,

		setPalette,
		mergePalette,
		
		line,
		
		setBackgroundColor,
		setForegroundColor,
		
		setBackgroundColorRGB,
		setForegroundColorRGB,
		
		setOffset,
		
		setClip, addClip, popClip,
		
		flush,
		
		waitVSync,
		flip,
		notify,
		
		enableSpinner, disableSpinner, incrementSpinner,
		
		shutdown,
		
		setCompositing,

		desenNetezit,	/* HDSatelit: shape with smooth edges (lib/gdi/desennetezit.h); kept last in the list */
		hdsAnimatie,	/* HDSatelit 0.7.4: window animation (lib/gdi/hdsanimatie.h), after desenNetezit */
	} opcode;

	gDC *dc;
	union para
	{
		struct pfillRect
		{
			eRect area;
		} *fill;

		struct pfillRegion
		{
			gRegion region;
		} *fillRegion;

		struct prenderText
		{
			eRect area;
			char *text;
			int flags;
		} *renderText;

		struct prenderPara
		{
			ePoint offset;
			eTextPara *textpara;
			int flags; /* HDSatelit: gPainter::RT_EMOJI_MONO or 0 */
		} *renderPara;
		
		struct psetFont
		{
			gFont *font;
		} *setFont;

		struct psetPalette
		{
			gPalette *palette;
		} *setPalette;
		
		struct pblit
		{
			gPixmap *pixmap;
			int flags;
			eRect position;
			eRect clip;
		} *blit;

		struct pmergePalette
		{
			gPixmap *target;
		} *mergePalette;
		
		struct pline
		{
			ePoint start, end;
		} *line;

		struct psetClip
		{
			gRegion region;
		} *clip;
		
		struct psetColor
		{
			gColor color;
		} *setColor;
		
		struct psetColorRGB
		{
			gRGB color;
		} *setColorRGB;
		
		struct psetOffset
		{
			ePoint value;
			int rel;
		} *setOffset;
		
		gCompositingData *setCompositing;

		gDesenNetezit *desenNetezit;
		gHdsAnimatie *hdsAnimatie;
	} parm;
};

#define MAXSIZE 2048

		/* gRC is the singleton which controls the fifo and dispatches commands */
class gRC: public iObject, public sigc::trackable
{
	DECLARE_REF(gRC);
	friend class gPainter;
	static gRC *instance;

#ifndef SYNC_PAINT
	static void *thread_wrapper(void *ptr);
	pthread_t the_thread;
	pthread_cond_t cond;
#endif
	pthread_mutex_t mutex;
	void *thread();

	gOpcode queue[MAXSIZE];
	int rp, wp;
	bool m_rendering;

	eFixedMessagePump<int> m_notify_pump;
	void recv_notify(const int &i);

	ePtr<gDC> m_spinner_dc;
	int m_spinner_enabled;
	
	void enableSpinner();
	void disableSpinner();
	
	ePtr<gCompositingData> m_compositing;

	int m_prev_idle_count;
public:
	gRC();
	virtual ~gRC();

	void submit(const gOpcode &o);
	bool isIdle(); /* queue empty and no dequeued command still executing */

	sigc::signal<void()> notify;
	
	void setSpinnerDC(gDC *dc) { m_spinner_dc = dc; }
	
	static gRC *getInstance();
};

	/* gPainter is the user frontend, which in turn sends commands through gRC */
class gPainter
{
	ePtr<gDC> m_dc;
	ePtr<gRC> m_rc;
	friend class gRC;

	gOpcode *beginptr;
	void begin(const eRect &rect);
	void end();
public:
	gPainter(gDC *dc, eRect rect=eRect());
	virtual ~gPainter();
	
	void setBackgroundColor(const gColor &color);
	void setForegroundColor(const gColor &color);

	void setBackgroundColor(const gRGB &color);
	void setForegroundColor(const gRGB &color);

	void setFont(gFont *font);
		/* flags only THESE: */
	enum
	{
			// todo, make mask. you cannot align both right AND center AND block ;)
		RT_HALIGN_LEFT = 0,  /* default */
		RT_HALIGN_RIGHT = 1,
		RT_HALIGN_CENTER = 2,
		RT_HALIGN_BLOCK = 4,
		
		RT_VALIGN_TOP = 0,  /* default */
		RT_VALIGN_CENTER = 8,
		RT_VALIGN_BOTTOM = 16,
		
		RT_WRAP = 32,
		RT_HALIGN_LEFT_EXPLICIT = 64,
		/* HDSatelit: the colour emoji drawn as their monochrome mask in the colour of the painter, for the shadow and
		   outline passes of eLabel (lib/gdi/font.cpp, eTextPara::blit) */
		RT_EMOJI_MONO = 0x100000
	};
	/* Both rectangles use paragraph coordinates, before the painter offset. */
	static int textVerticalOffset(const eRect &area, const eRect &box, int flags)
	{
		if (flags & RT_VALIGN_CENTER)
			return area.top() + (area.height() - box.height()) / 2 - box.top();
		if (flags & RT_VALIGN_BOTTOM)
			return area.bottom() - box.bottom();
		return 0;
	}

	void renderText(const eRect &position, const std::string &string, int flags=0);
	
	void renderPara(eTextPara *para, ePoint offset=ePoint(0, 0));
	/* HDSatelit: the same, with RT_EMOJI_MONO (or 0) in flags */
	void renderPara(eTextPara *para, ePoint offset, int flags);

	void fill(const eRect &area);
	void fill(const gRegion &area);
	
	void clear();

	enum
	{
		BT_ALPHATEST = 1,
		BT_ALPHABLEND = 2,
		BT_SCALE = 4 /* will be automatically set by blitScale */
	};

	void blit(gPixmap *pixmap, ePoint pos, const eRect &clip=eRect(), int flags=0);
	void blitScale(gPixmap *pixmap, const eRect &pos, const eRect &clip=eRect(), int flags=0, int aflags = BT_SCALE);

	void setPalette(gRGB *colors, int start=0, int len=256);
	void setPalette(gPixmap *source);
	void mergePalette(gPixmap *target);
	
	void line(ePoint start, ePoint end);

		/* shape with smooth edges, drawn on the gRC thread in order with the rest of the commands */
	void desenNetezit(const gDesenNetezit &forma);

		/* window animation (lib/gdi/hdsanimatie.h): from "before" to "after" in the given area, on the gRC thread; the
		   two images are screen-sized, in RAM, 32-bit; the area is in screen coordinates (without offset and clipping) */
	void hdsAnimatie(gPixmap *inainte, gPixmap *dupa, const eRect &zona, int fel, int inchidere, int durata_ms);

	void setOffset(ePoint abs);
	void moveOffset(ePoint rel);
	void resetOffset();
	
	void resetClip(const gRegion &clip);
	void clip(const gRegion &clip);
	void clippop();

	void waitVSync();
	void flip();
	void notify();
	void setCompositing(gCompositingData *comp);
	
	void flush();
};

class gDC: public iObject
{
	DECLARE_REF(gDC);
protected:
	ePtr<gPixmap> m_pixmap;

	gColor m_foreground_color, m_background_color;
	gRGB m_foreground_color_rgb, m_background_color_rgb;
	ePtr<gFont> m_current_font;
	ePoint m_current_offset;
	
	std::stack<gRegion> m_clip_stack;
	gRegion m_current_clip;
	
	ePtr<gPixmap> m_spinner_saved, m_spinner_temp;
	ePtr<gPixmap> *m_spinner_pic;
	eRect m_spinner_pos;
	int m_spinner_num, m_spinner_i;
public:
	virtual void exec(const gOpcode *opcode);
	gDC(gPixmap *pixmap);
	gDC();
	virtual ~gDC();
	gRegion &getClip() { return m_current_clip; }
	int getPixmap(ePtr<gPixmap> &pm) { pm = m_pixmap; return 0; }
	gRGB getRGB(gColor col);
	virtual eSize size() { return m_pixmap->size(); }
	virtual int islocked() { return 0; }
	
	virtual void enableSpinner();
	virtual void disableSpinner();
	virtual void incrementSpinner();
	virtual void setSpinner(eRect pos, ePtr<gPixmap> *pic, int len);
};

#endif
