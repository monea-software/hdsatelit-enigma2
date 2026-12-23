/* Copyright (C) 2026 moneasoftware.com & hdsatelit.com
 * SPDX-License-Identifier: GPL-2.0-only */
#ifndef __lib_dvb_hdsamlogicframe_h
#define __lib_dvb_hdsamlogicframe_h

/* GT Media GT Combo (C20) and GTX Combo (C21): Amlogic S905X3, SM1 family (configure.ac: HAVE_HDS_AMLOGIC; GTX1312A,
   13.12.2026). Live TV video pipeline differences compared to Dreambox One/Two (hdsdreammeson.h, which remains in use for
   audio, clock, and volume), based on OE-Alliance public BSP (gtx-player-video, gtx-media-modules, linux-amlogic 5.15.196):
   - video0 is a file player (frames via Dream ABI); with DEMUX source it decodes nothing, so channel
     video cannot reach decoder via PES filter;
   - channel video enters Amlogic frame device (/dev/amstream_vframe, /dev/amstream_hevc_frame for
     H.265) frame by frame: one write = one full frame, PTS set beforehand via AMSTREAM_IOC_SET;
   - clock remains tsync on channel PCR (decoder tunnel path), as on Dreambox One/Two;
   - displayed video PTS is read from /sys/class/tsync/pts_video (32-bit hex). Contains
   only scalar values, kernel-matching structs, and arithmetic (no enigma2), so PC unit tests can compile
   standalone (receptor/imagine-hdsatelit/teste/test_gtx1312a_*.py). Consumer code: hdsamlogicvideo.cpp. */

#include <errno.h>
#include <stddef.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <vector>

namespace hdsamlogic
{

/* ---------------------------------------------------------------- frame device ABI */

/* AMSTREAM_IOC_SET parameter: 8-byte value, 32-bit command, and 4 reserved bytes (16 bytes total) */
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

/* stream description for AMSTREAM_IOC_SYSINFO (kernel struct dec_sysinfo) */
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

/* AMSTREAM_IOC_SET commands used here */
enum
{
	COMANDA_FORMAT_VIDEO = 0x105,
	COMANDA_PTS = 0x10E,
	COMANDA_PORNESTE_PORTUL = 0x111,
	COMANDA_CALEA_CADRELOR = 0x174
};

/* decoded frame path: tunnel, directly onto main video layer, using tsync clock */
static const uint32_t CALE_TUNEL = 7;

static const char *const DISPOZITIV_CADRE = "/dev/amstream_vframe";
static const char *const DISPOZITIV_CADRE_HEVC = "/dev/amstream_hevc_frame";
static const char *const DISPOZITIV_AMVIDEO = "/dev/amvideo";
static const char *const FISIER_PTS_VIDEO = "/sys/class/tsync/pts_video";
static const char *const FISIER_XRES = "/proc/stb/vmpeg/0/xres";
static const char *const FISIER_YRES = "/proc/stb/vmpeg/0/yres";

/* ---------------------------------------------------------------- codec */

/* enigma2 video types (eDVBVideo from decoder.h) */
enum { TIP_MPEG2 = 0, TIP_H264 = 1, TIP_MPEG1 = 6, TIP_H265 = 7 };

struct Codec
{
	const char *dispozitiv;
	uint32_t formatVideo;   /* kernel vformat_e enum */
	uint32_t formatSistem;  /* dec_sysinfo.format value */
};

/* frame decoder for an enigma2 type; false for unsupported types (VC-1, MPEG-4 Part 2, AVS: rare
   on satellite, deferred to future release) */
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

/* video PES packet start: 00 00 01, stream ID 0xE0..0xEF, and flags byte with bits 10 */
inline bool estePornirePes(const uint8_t *p, size_t n)
{
	return n >= 7 && p[0] == 0 && p[1] == 0 && p[2] == 1 && (p[3] & 0xF0) == 0xE0 && (p[6] & 0xC0) == 0x80;
}

struct AntetPes
{
	size_t inceputEs;   /* where frame data begins */
	size_t lungime;     /* total packet length; 0 = unbounded (video, ends at next packet) */
	int64_t pts;        /* -1 when packet has no PTS */
};

/* video PES packet header; false if invalid or truncated */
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
		/* marker bits (bit 0 of each piece) must be 1 */
		if ((t[0] & 1) && (t[2] & 1) && (t[4] & 1))
			a.pts = (((int64_t)(t[0] >> 1) & 7) << 30) | ((int64_t)t[1] << 22) | (((int64_t)t[2] >> 1) << 15) |
				((int64_t)t[3] << 7) | ((int64_t)t[4] >> 1);
	}
	return true;
}

/* Unpacks the stream read from the demux (TAP output, full PES packets, but in arbitrary chunks) into PES packets. A packet
   with the stated length ends at its length; one with length 0 at the start of the next packet. In the 00 frame
   data 00 01 followed by 0xE0..0xEF does not appear (H.264 and H.265 have the forbidden bit 0 in the NAL header,
   MPEG-2 does not use system stream codes), so the cut is safe. What is before the first packet is discarded. */
class Desfacator
{
	std::vector<uint8_t> m_buf;
	size_t m_aruncati;
	size_t m_maxim;

	/* offset of next packet start from `de`, or npos */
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

	/* extracts next complete packet into `pes`; false if more data is needed */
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
					/* keep trailing 6 bytes: packet start prefix may span read boundary */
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
					return false; /* header incomplete */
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
						/* no packet end in oversized frame: resume search from next packet */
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

/* Reassembles frame data from packets: a packet with PTS starts a new frame and outputs the previously buffered frame; a packet
   without PTS appends to the current frame (e.g. MPEG-2 frame split across multiple bounded packets). */
class Cadre
{
	std::vector<uint8_t> m_date;
	int64_t m_pts;
	bool m_are;

public:
	Cadre(): m_pts(-1), m_are(false) {}
	void goleste() { m_date.clear(); m_pts = -1; m_are = false; }

	/* appends packet; returns true when `gata` / `ptsGata` contain a complete frame ready for output */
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

/* numeric value from tsync files ("0x1a2b3c" or decimal); -1 if not a valid number */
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

/* 33-bit PTS of displayed video: kernel exposes only 32 bits; bit 33 is inferred from last injected
   PTS (same stream, within a few seconds) */
inline int64_t ptsAratat(int64_t ultimTrimis, uint32_t aratat)
{
	const int32_t diferenta = (int32_t)(aratat - (uint32_t)ultimTrimis);
	return (int64_t)(((uint64_t)ultimTrimis + (uint64_t)(int64_t)diferenta) & MASCA_PTS);
}

} /* namespace hdsamlogic */

#endif
