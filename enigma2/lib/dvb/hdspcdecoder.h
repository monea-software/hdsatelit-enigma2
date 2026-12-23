/*
 * Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 *
 * hdspcdecoder.h (PCX1112A, 11.12.2026): non-enigma2 parts of the decoder for PC (x64 computer image).
 *
 * On a receiver, the channel's video, audio, and PCR PIDs go through the demux into the board's decoder (video0, audio0).
 * On PC, there is no board. Chosen path: the same enigma2 TS recorder (DMX_OUT_TS_TAP, with SoftCSA decryption as in recordings)
 * takes only the channel's PIDs, and the stream goes into a GStreamer software decoder (appsrc, tsdemux, avdec/VAAPI) whose
 * frame reaches an SDL texture under the menu. tsdemux needs PAT and PMT tables, and the recorder sends only the
 * requested PIDs: we create the tables here and put them at the beginning of the stream and at every PID change.
 *
 * Everything here uses only the standard library: it compiles and is tested on PC without enigma2
 * (receiver/image-hdsatelit/tests/test_pcx1112a_pat_pmt.py).
 */
#ifndef __lib_dvb_hdspcdecoder_h
#define __lib_dvb_hdspcdecoder_h

#include <stdint.h>
#include <string.h>
#include <vector>

namespace hdspcdec
{
	enum { TS = 188, PID_PAT = 0, PROGRAM = 1, PID_PMT = 0x1000 };

	/* codes from decoder.h: eDVBVideo::{MPEG2=0, MPEG4_H264=1, VC1=3, MPEG4_Part2, VC1_SM, MPEG1, H265_HEVC, CAVS=16} */
	inline int tipVideo(int enigma)
	{
		switch (enigma)
		{
		case 0: return 0x02;  /* MPEG-2 */
		case 1: return 0x1b;  /* H.264 */
		case 3: case 5: return 0x06; /* VC-1: no standard stream type in PMT, GStreamer guesses it from data. */
		case 4: return 0x10;  /* MPEG-4 part 2 */
		case 6: return 0x01;  /* MPEG-1 */
		case 7: return 0x24;  /* H.265 */
		case 16: return 0x42; /* AVS */
		}
		return 0x02;
	}

	/* codes from decoder.h: eDVBAudio::{aMPEG, aAC3, aDTS, aAAC, aAACHE, aLPCM, aDTSHD, aDDP} */
	inline int tipAudio(int enigma)
	{
		switch (enigma)
		{
		case 0: return 0x03;  /* MPEG-1/2 audio */
		case 1: return 0x81;  /* AC-3 (ATSC; on DVB it is 0x06 with descriptor 0x6a, see descriptorAudio). */
		case 2: return 0x82;  /* DTS */
		case 3: return 0x0f;  /* AAC ADTS */
		case 4: return 0x11;  /* AAC LATM (HE-AAC) */
		case 5: return 0x80;  /* LPCM */
		case 6: return 0x85;  /* DTS-HD */
		case 7: return 0x87;  /* E-AC-3 */
		}
		return 0x03;
	}

	/* CRC-32/MPEG-2 (poly 0x04c11db7, init 0xffffffff, no reflection, no final xor), the one from DVB sections. */
	inline uint32_t crc32Mpeg(const uint8_t *d, size_t n)
	{
		uint32_t c = 0xffffffffu;
		for (size_t i = 0; i < n; ++i)
		{
			c ^= (uint32_t)d[i] << 24;
			for (int b = 0; b < 8; ++b)
				c = (c & 0x80000000u) ? (c << 1) ^ 0x04c11db7u : (c << 1);
		}
		return c;
	}

	struct Flux
	{
		int pid;
		int tip;           /* stream_type from PMT. */
		bool ac3Dvb;       /* AC-3/E-AC-3 on DVB: type 0x06 + descriptor 0x6a / 0x7a. */
	};

	inline void pune32(std::vector<uint8_t> &v, uint32_t x)
	{
		v.push_back(x >> 24); v.push_back(x >> 16); v.push_back(x >> 8); v.push_back(x);
	}

	/* a PSI section (with pointer_field) cut into 188-byte TS packets per PID; cc = PID continuity counter. */
	inline std::vector<uint8_t> inPachete(int pid, const std::vector<uint8_t> &sectiune, uint8_t &cc)
	{
		std::vector<uint8_t> o;
		std::vector<uint8_t> s;
		s.push_back(0); /* pointer_field */
		s.insert(s.end(), sectiune.begin(), sectiune.end());
		size_t poz = 0;
		bool primul = true;
		while (poz < s.size())
		{
			uint8_t p[TS];
			memset(p, 0xff, TS);
			p[0] = 0x47;
			p[1] = (primul ? 0x40 : 0x00) | ((pid >> 8) & 0x1f);
			p[2] = pid & 0xff;
			p[3] = 0x10 | (cc++ & 0x0f);
			size_t n = s.size() - poz;
			if (n > TS - 4) n = TS - 4;
			memcpy(p + 4, &s[poz], n);
			o.insert(o.end(), p, p + TS);
			poz += n;
			primul = false;
		}
		return o;
	}

	inline std::vector<uint8_t> sectiunePat(int program, int pidPmt, int tsId = 1)
	{
		std::vector<uint8_t> v;
		v.push_back(0x00);                       /* table_id */
		v.push_back(0xb0); v.push_back(13);      /* section_syntax=1, lungime 13 */
		v.push_back(tsId >> 8); v.push_back(tsId);
		v.push_back(0xc1);                       /* version 0, current_next=1. */
		v.push_back(0); v.push_back(0);          /* section 0 of 0. */
		v.push_back(program >> 8); v.push_back(program);
		v.push_back(0xe0 | ((pidPmt >> 8) & 0x1f)); v.push_back(pidPmt);
		pune32(v, crc32Mpeg(v.data(), v.size()));
		return v;
	}

	inline std::vector<uint8_t> sectiunePmt(int program, int pidPcr, const std::vector<Flux> &fluxuri, int versiune = 0)
	{
		std::vector<uint8_t> corp;
		for (size_t i = 0; i < fluxuri.size(); ++i)
		{
			const Flux &f = fluxuri[i];
			std::vector<uint8_t> desc;
			if (f.ac3Dvb)
			{
				desc.push_back(f.tip == 0x87 ? 0x7a : 0x6a); desc.push_back(0);
			}
			corp.push_back(f.ac3Dvb ? 0x06 : f.tip);
			corp.push_back(0xe0 | ((f.pid >> 8) & 0x1f)); corp.push_back(f.pid);
			corp.push_back(0xf0 | ((desc.size() >> 8) & 0x0f)); corp.push_back(desc.size());
			corp.insert(corp.end(), desc.begin(), desc.end());
		}
		std::vector<uint8_t> v;
		size_t lung = 9 + corp.size() + 4;
		v.push_back(0x02);
		v.push_back(0xb0 | ((lung >> 8) & 0x0f)); v.push_back(lung);
		v.push_back(program >> 8); v.push_back(program);
		v.push_back(0xc1 | ((versiune & 0x1f) << 1));
		v.push_back(0); v.push_back(0);
		v.push_back(0xe0 | ((pidPcr >> 8) & 0x1f)); v.push_back(pidPcr);
		v.push_back(0xf0); v.push_back(0);       /* program_info_length 0 */
		v.insert(v.end(), corp.begin(), corp.end());
		pune32(v, crc32Mpeg(v.data(), v.size()));
		return v;
	}

	/* PAT + PMT ready to be put into the stream (4 packets of 188 bytes or fewer); ccs are kept by the caller. */
	inline std::vector<uint8_t> tabele(int pidPcr, const std::vector<Flux> &fluxuri, uint8_t &ccPat, uint8_t &ccPmt, int versiune)
	{
		std::vector<uint8_t> o = inPachete(PID_PAT, sectiunePat(PROGRAM, PID_PMT), ccPat);
		std::vector<uint8_t> p = inPachete(PID_PMT, sectiunePmt(PROGRAM, pidPcr, fluxuri, versiune), ccPmt);
		o.insert(o.end(), p.begin(), p.end());
		return o;
	}

	/* PIDs requested by the TS recorder: PCR, video, audio (no duplicates, no -1). */
	inline std::vector<int> pidDeCerut(int pcr, int vpid, int apid)
	{
		std::vector<int> r;
		int c[3] = { pcr, vpid, apid };
		for (int i = 0; i < 3; ++i)
		{
			if (c[i] < 0 || c[i] > 0x1ffe) continue;
			bool are = false;
			for (size_t j = 0; j < r.size(); ++j) if (r[j] == c[i]) are = true;
			if (!are) r.push_back(c[i]);
		}
		return r;
	}
}

#endif
