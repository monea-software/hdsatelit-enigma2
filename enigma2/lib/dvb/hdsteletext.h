/*
 * Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 *
 * hdsteletext.h: full teletext pages (ETSI EN 300 706, level 1 and the character part of level 1.5), for
 * the viewer on the TEXT key (Screens/HdsTeletext.py, lib/gui/ehdsteletext.cpp) and the /teletext web page.
 *
 * The old parser (lib/dvb/teletext.cpp) tracks a single page, the subtitle one, and provides only its text. Here
 * all pages of the running service are collected, with their subpages, in a limited memory (the oldest ones
 * leave first): the old parser gives each packet further, without changing its subtitle path.
 *
 * What is kept from a subpage: bytes of rows 0-25 as they arrived (with parity bit, so that Hamming-coded
 * pages can also be read, e.g., the TOP 1F0 table), control bits from the header, X/26, X/28/0 triplets and
 * FastText X/27/0 links. On magazine: M/29/0 and the last header (the running clock). From 8/30: start page
 * and service name.
 *
 * Rendering makes 25 x 40 cells from the subpage: letter (Unicode) or mosaic (6 sextants), letter and background
 * color and attributes (double height / width, separated mosaic, hidden, intermittent, box). Letter sets: G0 Latin
 * with the 13 national subsets (chosen from header, from X/28/0 or M/29/0), second G0 set via ESC, and from X/26
 * letters with diacritics and those from G2 Latin. Cyrillic, Greek, Arabic and Hebrew sets are not yet: shown with
 * the English Latin set.
 *
 * Composition makes an ARGB picture from cells (0xAARRGGBB, alpha 0xFF = opaque): backgrounds, mosaic as full
 * blocks, letters taken from a glyph provider (image font, in lib/gui). In smooth teletext (internal name: hd)
 * backgrounds and linked mosaic are smoothed on the whole page. Black contour (only around
 * what is light in color), letter shadow and relief shapes (only in smooth) are options, disabled by default.
 *
 * Everything in the hdsttx namespace is clean code, without enigma2 headers: it is compiled and tested on PC
 * (tests/teletext_1_proba.cpp, tests/teletext_hd_2_proba.cpp). The eHdsTeletext class (for Python, via SWIG) resides only in
 * enigma2.
 */

#ifndef __lib_dvb_hdsteletext_h
#define __lib_dvb_hdsteletext_h

#include <stdint.h>
#include <stddef.h>

#ifndef SWIG
#include <map>
#include <string>
#include <vector>

namespace hdsttx
{
	enum
	{
		COLOANE = 40,
		RANDURI = 25,               /* shown rows: header (0), body (1-23), FastText row (24) */
		RANDURI_PACHETE = 26,       /* kept rows: 0-25 */
		TRIPLETI_X26 = 13,          /* triplets in an X/26 packet */
		LEGATURI = 6,               /* red, green, yellow, blue, fifth (index), sixth */
		MAX_SUBPAGINI = 1500,       /* default memory: about 1.6 MB */
		PAGINA_FARA = 0             /* page number that does not exist */
	};

	/* control bits from the header, at their position in the standard (C4 = bit 4 ... C14 = bit 14) */
	enum
	{
		C4_STERGE = 1 << 4, C5_STIRE = 1 << 5, C6_SUBTITRARE = 1 << 6, C7_FARA_ANTET = 1 << 7,
		C8_ACTUALIZARE = 1 << 8, C9_INTRERUPT = 1 << 9, C10_FARA_AFISARE = 1 << 10, C11_SERIAL = 1 << 11
	};

	/* attributes of a rendered cell */
	enum
	{
		A_DUBLA_INALTIME = 1,
		A_DUBLA_LATIME = 2,
		A_SEPARAT = 4,              /* separated mosaic (blocks with gaps) */
		A_ASCUNS = 8,               /* hidden content (shown on request) */
		A_INTERMITENT = 16,
		A_CUTIE = 32,
		A_JUMATATE_JOS = 64,        /* under a double-height cell: it is drawn by the cell above */
		A_JUMATATE_DREAPTA = 128    /* next to a double-width cell: it is drawn by the cell to the left */
	};

	struct Celula
	{
		uint32_t cod;               /* letter, as Unicode point (0x20 = space) */
		uint8_t mozaic;             /* 0 = character; otherwise 0x40 | sextants (bit 0 top-left ... bit 5 bottom-right) */
		uint8_t fata;               /* character or mosaic color, 0..7 (black, red, green, yellow, blue, magenta,
		                               cyan, white) */
		uint8_t fundal;             /* background color, 0..7 */
		uint8_t atribute;           /* A_* */
	};

	/* decodings; bytes are provided as they arrive in the PES (first transmitted bit in bit 7) */
	uint8_t intoarce(uint8_t b);                    /* bits in transmission order: first in bit 0 */
	int hamming84(uint8_t intors);                  /* 0..15, -1 = two errors */
	int hamming2418(const uint8_t *intorsi);        /* three bytes -> 18 bits, -1 = two errors */
	int paritate(uint8_t intors);                   /* 7 bits, -1 = bad parity */

	/* page numbers: internally magazine (1..8) * 0x100 + hex number from header (0x00..0xFF); displayable are
	   those with both decimal digits. For humans: 100..899. */
	int paginaDinZecimal(int numar);                /* 100..899 -> 0x100..0x899, otherwise PAGINA_FARA */
	int zecimalDinPagina(int pagina);               /* 0x100..0x899 with decimal digits -> 100..899, otherwise 0 */

	struct Subpagina
	{
		uint16_t subcod;            /* S4 S3 S2 S1 from header (13 bits) */
		uint16_t control;           /* C4..C14 */
		uint8_t text[RANDURI_PACHETE][COLOANE];     /* returned bytes, with parity in bit 7 */
		uint32_t randuri;           /* received rows (bit 0 = header) */
		std::vector<uint32_t> x26;  /* X/26 triplets, at designation code * 13 + i; 0xFFFFFFFF = missing */
		uint32_t x28[2];
		bool are_x28;
		int legaturi[LEGATURI];     /* pages FastText (internal), PAGINA_FARA = without */
		bool are_legaturi;
		uint32_t ordine;            /* when last received (for limited memory) */
		uint32_t versiune;          /* increments on every change */
		Subpagina();
		void stergeCorpul();
	};

	class Colector
	{
	public:
		explicit Colector(size_t max_subpagini = MAX_SUBPAGINI);
		void reseteaza();
		void setMaxSubpagini(size_t n);

		/* a packet: 2 address bytes and 40 data bytes, as they arrive in the EBU data unit (after line_offset and
		   framing_code); false = packet dropped (corrupt address or header) */
		bool adaugaPachet(const uint8_t *adresa_si_date);

		/* subpage with requested subcode; subcode < 0 = most recently received; NULL = missing */
		const Subpagina *gaseste(int pagina, int subcod) const;
		std::vector<int> subcoduri(int pagina) const;   /* in ordine crescatoare */
		std::vector<int> pagini() const;                /* pages in memory (internal), in order */
		uint32_t versiunePagina(int pagina) const;      /* sum of subpage versions, 0 = missing */

		/* last magazine header (columns 8..39, reversed) and its control; NULL = none */
		const uint8_t *antetRulant(int magazie, uint16_t *control) const;
		uint32_t versiuneAntet(int magazie) const;
		bool m29(int magazie, uint32_t t[2]) const;

		int paginaInitiala() const;                     /* from 8/30, internal; PAGINA_FARA = unspoken */
		std::string numeServiciu() const;               /* from 8/30 (20 characters, excluding end spaces) */
		size_t numarSubpagini() const { return m_numar; }
		size_t numarPagini() const { return m_pagini.size(); }
		size_t octeti() const;
		uint32_t versiune() const { return m_versiune; }
		uint32_t pacheteBune() const { return m_bune; }
		uint32_t pacheteRele() const { return m_rele; }

		/* TOP: page type 100..899 from base table (page 1F0), -1 no table; 0 = not transmitted */
		int topTip(int pagina) const;

		/* full copy (subpages, M/29, magazine headers, start page, name) as byte string, without compression
		   (Python handles it); pid = service pid, included in copy */
		std::string exporta(int pid) const;
		/* from copy; -1 = wrong format (memory remains empty), otherwise PID from copy */
		int incarca(const uint8_t *date, size_t n);

	private:
		typedef std::map<int, Subpagina> Subpagini;     /* by subcode */
		std::map<int, Subpagini> m_pagini;              /* by page (internal) */
		size_t m_max;
		size_t m_numar;
		uint32_t m_ceas;
		uint32_t m_versiune;
		uint32_t m_bune, m_rele;
		int m_curenta[9];                               /* page currently received, per magazine (1..8) */
		int m_subcod_curent[9];
		uint8_t m_antet[9][32];
		uint16_t m_antet_control[9];
		bool m_are_antet[9];
		uint32_t m_antet_versiune[9];
		uint32_t m_m29[9][2];
		bool m_are_m29[9];
		int m_initiala;
		uint8_t m_nume[20];
		bool m_are_nume;

		Subpagina *curenta(int magazie);
		void inchide(int magazie);
		void faLoc();
	};

	/* rendering a subpage (or only the header, when sp is NULL) into cells. state:
	   at most 8 ASCII letters for the 0-7 columns of the header (page number, typed digits); header: last
	   header of the magazine (from antetRulant): clock (32-39 columns) comes from there, and without page the whole
	   header. */
	void randeaza(const Colector &col, const Subpagina *sp, int pagina, const char *stare, const uint8_t *antet,
		uint16_t antet_control, Celula iesire[RANDURI][COLOANE]);

	/* FastText links of the subpage, as decimal numbers (0 = none) */
	void legaturiZecimale(const Subpagina &sp, int iesire[LEGATURI]);

	/* pixel composition */
	class Glife
	{
	public:
		virtual ~Glife() {}
		/* coverage of letter `cod` in a rectangle width x height (one cell, or double in one direction), rows of
		   `latime` bytes each, 0..255; NULL = nothing to draw */
		virtual const uint8_t *acoperire(uint32_t cod, int latime, int inaltime) = 0;
	};

	struct Aspect
	{
		int l, i;                   /* width and height of a cell, in pixels */
		bool peste;                 /* over image: black background transparent, others half-transparent */
		bool hd;                    /* smooth teletext (internal name remained hd): backgrounds and linked mosaic smoothed
		                               over the entire sextant grid (straight sides, stairs as slanted lines, real
		                               corners rounded; see hdsteletext.cpp, HD layer), separate blocks rounded */
		bool cu_contur;             /* black outline, only around what is light in color (luminance of at least
		                               PRAG_DESCHIS): on the whole screen letters, over the image and shapes; factory disabled */
		bool cu_umbra;              /* soft letter shadow (bottom-right); disabled by default */
		bool relief;                /* only for smooth: shapes (mosaic, colored boxes; not letters) with a side
		                               face towards bottom-right, like embossed shapes; disabled by default */
		int contur;                 /* outline thickness over image, pixels (0 = none); 1 for full screen */
		uint8_t alfa_fundal;        /* opacity of colored backgrounds over image */
		bool stinge_intermitente;   /* phase during which blinking letters are invisible */
		bool arata_ascuns;
		Aspect();
	};

	/* relative luminance (Rec. 709, x 256: 54 r + 183 g + 19 b) from which a color is "light" and receives an outline:
	   white, yellow, cyan, green yes; magenta, red, blue, black no */
	enum { PRAG_DESCHIS = 128 };
	inline int luminanta(uint32_t rgb)
	{
		return (int)((54u * ((rgb >> 16) & 0xFF) + 183u * ((rgb >> 8) & 0xFF) + 19u * (rgb & 0xFF) + 128u) >> 8);
	}

	/* teletext color 0..7 as 0xRRGGBB */
	uint32_t culoare(int index);

	/* rows [rand0, rand1) of the page, in image of 40*l x (rand1-rand0)*i pixels, with `pas` uint32 per row;
	   returns 1 if there are intermittent cells on the rows */
	int compune(const Celula pagina[RANDURI][COLOANE], int rand0, int rand1, const Aspect &a, Glife &glife,
		uint32_t *pixeli, int pas);

	/* off phase of the body (rows 1-24, a.stinge_intermitente) from the on phase already composed (`aprinsa`, same size
	   and same `pas`): it is copied, then only the bands of rows with intermittent cells are recomposed (with a margin row,
	   for shadow and outline); it comes out the same as a full composition. false = nothing was written, must be
	   composed entirely (intermittent mosaic: in HD it changes the smoothed shapes even beyond its row) */
	bool compuneStinsa(const Celula pagina[RANDURI][COLOANE], const Aspect &a, Glife &glife, const uint32_t *aprinsa,
		uint32_t *stinsa, int pas);
}
#endif

#ifndef HDS_TELETEXT_FARA_PYTHON
/* For Python (SWIG) and parser: pages of the running service, one memory for the whole process. Primary
   service parser (lib/dvb/teletext.cpp) starts it and feeds it packets; screen, widget and web page read
   from it. Everything on the main thread. Page numbers, for Python: 100..899. */
class eHdsTeletext
{
#ifdef SWIG
	eHdsTeletext();
	~eHdsTeletext();
#endif
public:
	static eHdsTeletext *getInstance();
	/* a copy loaded from file, without tuner: slot 0 for TV, 1 for web page */
	static eHdsTeletext *copie(int loc);
	/* copy of current pages (bytes, uncompressed; Components/HdsTeletextCopie.py compresses it) */
	PyObject *exporta();
	/* load a copy (uncompressed bytes) into its slot: PID from copy, -1 = corrupt copy */
	int incarca(PyObject *date);
	/* (pid, pages, subpages, bytes, version, good packets, bad packets); pid -1 = no teletext service */
	PyObject *stare();
	/* displayable pages from memory, 100..899, ascending */
	PyObject *pagini();
	/* page subcodes, ascending */
	PyObject *subpagini(int pagina);
	/* page counter (0 = not in memory): changes on every packet received for it */
	int versiune(int pagina);
	/* rendered page: None if missing, otherwise (page, subcode, version, cells); subcode -1 = the one received most
	   recently; cells = 1000 x 8 bytes: code (uint32, little endian), mosaic, color, background, attributes. With
	   missing page: aratAntet = 1 still gives (page, -1, 0, cells) with the magazine header and empty rows. */
	PyObject *pagina(int pagina, int subcod, const char *stare, int aratAntet);
	/* FastText links of the subpage: list of 6 numbers (0 = none), or None */
	PyObject *legaturi(int pagina, int subcod);
	/* TOP table: 800 bytes (type of pages 100..899) or None */
	PyObject *top();
	int paginaInitiala();
	std::string numeServiciu();
	int pid() { return m_pid; }
#ifndef SWIG
	eHdsTeletext();
	hdsttx::Colector &colector() { return m_colector; }
	/* primary service parser: start(pid), packets, destruction */
	void porneste(const void *proprietar, int pid);
	void opreste(const void *proprietar);
	void adauga(const void *proprietar, const uint8_t *adresa_si_date);
private:
	hdsttx::Colector m_colector;
	const void *m_proprietar;
	int m_pid;
	eHdsTeletext(const eHdsTeletext &);
	eHdsTeletext &operator=(const eHdsTeletext &);
#endif
};
#endif

#endif
