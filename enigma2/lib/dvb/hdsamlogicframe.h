/* Copyright (C) 2026 moneasoftware.com & hdsatelit.com
 * SPDX-License-Identifier: GPL-2.0-only */
#ifndef __lib_dvb_hdsamlogicframe_h
#define __lib_dvb_hdsamlogicframe_h

/* GT Media GT Combo (C20) si GTX Combo (C21): Amlogic S905X3, familia SM1 (configure.ac: HAVE_HDS_AMLOGIC; GTX1312A,
   13.12.2026). Ce e altfel la imaginea TV in direct fata de Dreambox One/Two (hdsdreammeson.h, care ramane valabil pentru
   sunet, ceas si volum), dupa BSP-ul public OE-Alliance (gtx-player-video, gtx-media-modules, linux-amlogic 5.15.196):
   - video0 este un player de fisiere (cadre prin ABI-ul Dream); cu sursa DEMUX nu decodeaza nimic, deci imaginea
     canalului nu poate trece prin filtrul PES spre decodor;
   - imaginea canalului intra cadru cu cadru in dispozitivul Amlogic de cadre (/dev/amstream_vframe, pentru H.265
     /dev/amstream_hevc_frame): o scriere = un cadru intreg, cu PTS-ul dat inainte prin AMSTREAM_IOC_SET;
   - ceasul ramane tsync pe PCR-ul canalului (calea tunel a decodorului), ca la Dreambox One/Two;
   - PTS-ul imaginii aratate se citeste din /sys/class/tsync/pts_video (32 de biti, in hexazecimal).
   Aici stau numai numere, structuri de marimea nucleului si aritmetica (fara enigma2), ca probele de pe PC sa le
   compileze singure (receptor/imagine-hdsatelit/teste/test_gtx1312a_*.py). Codul care le foloseste: hdsamlogicvideo.cpp. */

#include <errno.h>
#include <stddef.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <vector>

namespace hdsamlogic
{

/* ---------------------------------------------------------------- ABI-ul dispozitivului de cadre */

/* parametrul lui AMSTREAM_IOC_SET: 8 octeti de valoare, comanda pe 32 de biti si 4 octeti rezervati (16 in total) */
struct ParamAmstream
{
	union
	{
		uint32_t u32;
		uint64_t u64;
		char octeti[8];
	};
	uint32_t comanda;
	char rezervat[4];
};
static_assert(sizeof(ParamAmstream) == 16, "ParamAmstream trebuie sa fie struct am_ioctl_parm a nucleului");

/* descrierea fluxului pentru AMSTREAM_IOC_SYSINFO (struct dec_sysinfo a nucleului) */
struct InfoSistem
{
	uint32_t format, latime, inaltime, rata, extra, stare, raport;
	void *param;
	uint64_t raport64;
};
#if defined(__LP64__)
static_assert(sizeof(InfoSistem) == 48, "InfoSistem trebuie sa fie struct dec_sysinfo a nucleului (aarch64)");
#endif

#define HDS_AMSTREAM_IOC_SYSINFO _IOW('S', 0x0a, int)
#define HDS_AMSTREAM_IOC_VPAUSE _IOW('S', 0x17, int)
#define HDS_AMSTREAM_IOC_SET _IOW('S', 0xc2, struct hdsamlogic::ParamAmstream)

/* comenzile lui AMSTREAM_IOC_SET folosite aici */
enum
{
	COMANDA_FORMAT_VIDEO = 0x105,
	COMANDA_PTS = 0x10E,
	COMANDA_PORNESTE_PORTUL = 0x111,
	COMANDA_CALEA_CADRELOR = 0x174
};

/* calea cadrelor decodate: tunel, adica direct pe stratul video principal, cu ceasul tsync */
static const uint32_t CALE_TUNEL = 7;

static const char *const DISPOZITIV_CADRE = "/dev/amstream_vframe";
static const char *const DISPOZITIV_CADRE_HEVC = "/dev/amstream_hevc_frame";
static const char *const DISPOZITIV_AMVIDEO = "/dev/amvideo";
static const char *const FISIER_PTS_VIDEO = "/sys/class/tsync/pts_video";
static const char *const FISIER_XRES = "/proc/stb/vmpeg/0/xres";
static const char *const FISIER_YRES = "/proc/stb/vmpeg/0/yres";

/* ---------------------------------------------------------------- codecul */

/* tipurile enigma2 (eDVBVideo din decoder.h) */
enum { TIP_MPEG2 = 0, TIP_H264 = 1, TIP_MPEG1 = 6, TIP_H265 = 7 };

struct Codec
{
	const char *dispozitiv;
	uint32_t formatVideo;   /* enum vformat_e a nucleului */
	uint32_t formatSistem;  /* numarul din dec_sysinfo.format */
};

/* decodorul de cadre pentru un tip enigma2; false pentru tipurile pe care nu le trimitem (VC-1, MPEG-4 partea 2, AVS:
   rare pe satelit, raman pentru o versiune urmatoare) */
inline bool codecPentru(int tip, Codec &c)
{
	switch (tip)
	{
	case TIP_MPEG2:
	case TIP_MPEG1:
		c.dispozitiv = DISPOZITIV_CADRE;
		c.formatVideo = 0;   /* VFORMAT_MPEG12 */
		c.formatSistem = 0;
		return true;
	case TIP_H264:
		c.dispozitiv = DISPOZITIV_CADRE;
		c.formatVideo = 2;   /* VFORMAT_H264 */
		c.formatSistem = 4;  /* H.264 */
		return true;
	case TIP_H265:
		c.dispozitiv = DISPOZITIV_CADRE_HEVC;
		c.formatVideo = 11;  /* VFORMAT_HEVC */
		c.formatSistem = 15; /* HEVC */
		return true;
	}
	return false;
}

/* ---------------------------------------------------------------- PES */

static const uint64_t MASCA_PTS = (1ULL << 33) - 1;

/* inceputul unui pachet PES video: 00 00 01, flux 0xE0..0xEF si octetul de optiuni cu bitii 10 */
inline bool estePornirePes(const uint8_t *p, size_t n)
{
	return n >= 7 && p[0] == 0 && p[1] == 0 && p[2] == 1 && (p[3] & 0xF0) == 0xE0 && (p[6] & 0xC0) == 0x80;
}

struct AntetPes
{
	size_t inceputEs;   /* unde incep datele cadrului */
	size_t lungime;     /* lungimea intreaga a pachetului; 0 = nespusa (video, se termina la urmatorul pachet) */
	int64_t pts;        /* -1 cand pachetul nu are PTS */
};

/* antetul unui pachet PES video; false cand nu e unul sau e taiat */
inline bool citesteAntetPes(const uint8_t *p, size_t n, AntetPes &a)
{
	if (n < 9 || !estePornirePes(p, n))
		return false;
	size_t lungimeDeclarata = ((size_t)p[4] << 8) | p[5];
	a.lungime = lungimeDeclarata ? lungimeDeclarata + 6 : 0;
	a.inceputEs = 9 + (size_t)p[8];
	if (a.inceputEs > n || (a.lungime && a.inceputEs > a.lungime))
		return false;
	a.pts = -1;
	if ((p[7] & 0x80) && p[8] >= 5)
	{
		const uint8_t *t = p + 9;
		/* bitii de marcaj (bitul 0 al fiecarei bucati) trebuie sa fie 1 */
		if ((t[0] & 1) && (t[2] & 1) && (t[4] & 1))
			a.pts = (((int64_t)(t[0] >> 1) & 7) << 30) | ((int64_t)t[1] << 22) | (((int64_t)t[2] >> 1) << 15) |
				((int64_t)t[3] << 7) | ((int64_t)t[4] >> 1);
	}
	return true;
}

/* Desface fluxul citit din demux (iesirea TAP, pachete PES intregi, dar in bucati oarecare) in pachete PES. Un pachet
   cu lungimea spusa se termina la lungimea lui; unul cu lungimea 0 la inceputul urmatorului pachet. In datele
   cadrului 00 00 01 urmat de 0xE0..0xEF nu apare (H.264 si H.265 au bitul interzis 0 in antetul NAL, MPEG-2 nu
   foloseste codurile de flux ale sistemului), deci taietura e sigura. Ce e inaintea primului pachet se arunca. */
class Desfacator
{
	std::vector<uint8_t> m_buf;
	size_t m_aruncati;
	size_t m_maxim;

	/* pozitia urmatorului inceput de pachet de la `de`, sau npos */
	size_t cauta(size_t de) const
	{
		const size_t n = m_buf.size();
		for (size_t i = de; i + 7 <= n; i++)
			if (m_buf[i] == 0 && m_buf[i + 1] == 0 && m_buf[i + 2] == 1 && estePornirePes(&m_buf[i], n - i))
				return i;
		return (size_t)-1;
	}

public:
	explicit Desfacator(size_t maxim = 8u << 20): m_aruncati(0), m_maxim(maxim) {}

	void adauga(const uint8_t *d, size_t n) { m_buf.insert(m_buf.end(), d, d + n); }
	void goleste() { m_buf.clear(); }
	size_t aruncati() const { return m_aruncati; }
	size_t inAsteptare() const { return m_buf.size(); }

	/* scoate urmatorul pachet intreg in `pes`; false cand mai trebuie date */
	bool urmatorul(std::vector<uint8_t> &pes)
	{
		for (;;)
		{
			if (m_buf.size() < 9)
				return false;
			if (!estePornirePes(m_buf.data(), m_buf.size()))
			{
				size_t p = cauta(1);
				if (p == (size_t)-1)
				{
					/* pastram ultimii 6 octeti: un inceput poate fi taiat la granita citirii */
					size_t pastrat = m_buf.size() > 6 ? 6 : m_buf.size();
					m_aruncati += m_buf.size() - pastrat;
					m_buf.erase(m_buf.begin(), m_buf.end() - pastrat);
					return false;
				}
				m_aruncati += p;
				m_buf.erase(m_buf.begin(), m_buf.begin() + p);
				continue;
			}
			AntetPes a;
			if (!citesteAntetPes(m_buf.data(), m_buf.size(), a))
			{
				if (m_buf.size() < 9 + (size_t)m_buf[8])
					return false; /* antetul nu a venit intreg */
				m_aruncati += 1;
				m_buf.erase(m_buf.begin());
				continue;
			}
			size_t sfarsit;
			if (a.lungime)
			{
				if (m_buf.size() < a.lungime)
					return false;
				sfarsit = a.lungime;
			}
			else
			{
				sfarsit = cauta(a.inceputEs > 9 ? a.inceputEs : 9);
				if (sfarsit == (size_t)-1)
				{
					if (m_buf.size() > m_maxim)
					{
						/* niciun capat intr-un cadru prea mare: se reia de la urmatorul pachet */
						m_aruncati += m_buf.size();
						m_buf.clear();
					}
					return false;
				}
			}
			pes.assign(m_buf.begin(), m_buf.begin() + sfarsit);
			m_buf.erase(m_buf.begin(), m_buf.begin() + sfarsit);
			return true;
		}
	}
};

/* Strange datele cadrului din pachete: un pachet cu PTS incepe un cadru nou si il trimite pe cel strans pana atunci;
   un pachet fara PTS continua cadrul (un cadru MPEG-2 impartit in mai multe pachete cu lungime). */
class Cadre
{
	std::vector<uint8_t> m_date;
	int64_t m_pts;
	bool m_are;

public:
	Cadre(): m_pts(-1), m_are(false) {}
	void goleste() { m_date.clear(); m_pts = -1; m_are = false; }

	/* adauga un pachet; intoarce true cand `gata` / `ptsGata` tin un cadru intreg de trimis */
	bool adaugaPes(const std::vector<uint8_t> &pes, std::vector<uint8_t> &gata, int64_t &ptsGata)
	{
		AntetPes a;
		if (!citesteAntetPes(pes.data(), pes.size(), a))
			return false;
		bool trimite = false;
		if (a.pts >= 0 && m_are && !m_date.empty())
		{
			gata.swap(m_date);
			ptsGata = m_pts;
			trimite = true;
			m_date.clear();
		}
		if (a.pts >= 0 || !m_are)
		{
			m_pts = a.pts;
			m_are = true;
		}
		m_date.insert(m_date.end(), pes.begin() + a.inceputEs, pes.end());
		return trimite;
	}
};

/* ---------------------------------------------------------------- PTS */

/* un numar din fisierele tsync ("0x1a2b3c" sau zecimal); -1 cand textul nu e un numar */
inline int64_t numarTsync(const char *text)
{
	while (*text == ' ' || *text == '\t')
		text++;
	if (!*text)
		return -1;
	char *capat = NULL;
	errno = 0;
	unsigned long long v = strtoull(text, &capat, 0);
	if (errno || capat == text)
		return -1;
	while (*capat == ' ' || *capat == '\n' || *capat == '\r' || *capat == '\t')
		capat++;
	if (*capat)
		return -1;
	return (int64_t)(v & 0xFFFFFFFFULL);
}

/* PTS-ul pe 33 de biti al imaginii aratate: nucleul da numai 32 de biti; bitul 33 se ia de la ultimul PTS trimis
   (acelasi flux, la cel mult cateva secunde de el) */
inline int64_t ptsAratat(int64_t ultimTrimis, uint32_t aratat)
{
	const int32_t diferenta = (int32_t)(aratat - (uint32_t)ultimTrimis);
	return (int64_t)(((uint64_t)ultimTrimis + (uint64_t)(int64_t)diferenta) & MASCA_PTS);
}

} /* namespace hdsamlogic */

#endif
