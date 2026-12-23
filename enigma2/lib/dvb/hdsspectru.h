/*
 * Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 *
 * hdsspectru.h: frequency band sound level from compressed frames of a station (AAC, HE-AAC, AC-3,
 * E-AC-3, DTS, PCM SMPTE 302M), for radio screen bars (lib/python/Components/HdsRadioAnaliza.py).
 *
 * Sound is not decoded: only data yielding each band's level is read (AAC spectral lines and SBR envelope,
 * AC-3 / E-AC-3 lines, DTS scale factors, PCM samples) and accumulated into 32 equal fs/64 bands (750
 * Hz at 48 kHz), like MPEG Layer II subbands. Result is on the MPEG scale factor scale (index 0..62,
 * 2 dB per step, 63 = nothing in band), so drawing and web page use it identically across formats.
 *
 * Heard sound is not touched: frames come from a separate demultiplexer filter, read by the analyzer thread. Also
 * works when output goes through to sound bar (AC-3 / DTS unchanged), because the stream is the same.
 *
 * Also from here, for AAC station radio text (lib/dvb/radiotext.cpp): DSE element bytes of an AAC frame,
 * read element by element (without levels), to reach elements after the sound.
 *
 * Guard: every bit read is bounded by frame length (frame is copied into a zero-padded buffer),
 * all arrays have fixed sizes, and any out-of-standard value stops that frame only.
 */

#ifndef __lib_dvb_hdsspectru_h
#define __lib_dvb_hdsspectru_h

#include <stdint.h>
#include <stddef.h>

#ifndef SWIG
namespace hdsspectru
{
	enum
	{
		FEL_ADTS = 1,       /* AAC in ADTS */
		FEL_LATM = 2,       /* AAC in LATM / LOAS (entire LOAS frame, with 3-byte header) */
		FEL_AC3 = 3,
		FEL_EAC3 = 4,
		FEL_DTS = 5,        /* DTS core (without DTS-HD extensions) */
		FEL_S302M = 6,      /* PCM SMPTE 302M: 4-byte AES3 header and samples of a PES packet */
	};
	enum { BENZI = 32, GOL = 63 };

	struct Info
	{
		int esantionare;    /* of the heard sound (with SBR: double the AAC core) */
		int canale;         /* how many channels the stream has (excluding LFE) */
		int lfe;            /* 1 with LFE channel */
		int profil;         /* AAC: object type (2 = LC); AC-3 / E-AC-3: bsid; DTS: 0 */
		int sbr;            /* AAC: 1 when stream has SBR data (HE-AAC) */
		int ps;             /* AAC: 1 with parametric stereo (HE-AAC v2) */
		int biti;           /* PCM: bits per sample */
	};

	class Nucleu;
	Nucleu *creeaza();
	void distruge(Nucleu *n);
	void reseteaza(Nucleu *n);
	/* one whole frame -> 1 and band level in niv[2][BANDS] (niv[1] = niv[0] for mono), 0 with no result (frame that
	   cannot be read to the end); *mono = 1 when stream has a single channel */
	int cadru(Nucleu *n, int fel, const uint8_t *date, size_t lungime, uint8_t niv[2][BENZI], int *mono);
	void info(const Nucleu *n, Info *i);
	/* frames read well / frames rejected from startup */
	void contoare(const Nucleu *n, unsigned *bune, unsigned *rele);

	/* AAC stations radio text: the DSE (data_stream_element) element bytes of a whole AAC frame (FEL_ADTS or FEL_LATM),
	   chained in their order; lib/dvb/radiotext.cpp feeds it to the UECP decoder. The frame is read element by
	   element, without band levels. A stream reader (the LATM configuration remains from one frame to
	   another). dse() -> bytes written to output (at most max), 0 without DSE, -1 unreadable frame. */
	class CititorDse;
	CititorDse *creeazaDse();
	void distrugeDse(CititorDse *c);
	int dse(CititorDse *c, int fel, const uint8_t *date, size_t lungime, uint8_t *iesire, size_t max);
	/* length of the AAC frame of type `fel` from the start of data (ADTS: from header; LATM: 3 + LOAS length), 0 when data
	   does not start with such a frame or is insufficient for the header */
	size_t lungimeAac(int fel, const uint8_t *date, size_t n);
	enum { DSE_CADRU_MAX = 8194 };       /* longest AAC frame: 3 + 8191 (LATM), 8191 (ADTS) */
}
#endif

#ifndef HDS_SPECTRU_FARA_PYTHON
/* For Python (SWIG): an object per stream, used by a single thread (the analyzer). */
class eHdsSpectru
{
public:
	eHdsSpectru();
	~eHdsSpectru();
	void reset();
	/* fel: 1 ADTS, 2 LATM, 3 AC-3, 4 E-AC-3, 5 DTS, 6 PCM 302M; data: bytes with a whole frame. -> (f0,
	   f1) with 32 indices each (f1 None for mono), or None. The calculation is done without the GIL. */
	PyObject *cadru(int fel, PyObject *date);
	/* -> dictionary: sample rate, channels, lfe, profile, sbr, ps, bits, good, bad */
	PyObject *info();
#ifndef SWIG
private:
	hdsspectru::Nucleu *m_nucleu;
	eHdsSpectru(const eHdsSpectru &);
	eHdsSpectru &operator=(const eHdsSpectru &);
#endif
};
#endif

#endif
