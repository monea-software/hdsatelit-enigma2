/*
 * Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 *
 * hdspcdecoder.h (PCX1112A, 11.12.2026): partile fara enigma2 ale decodorului pentru PC (imaginea pentru calculator x64).
 *
 * Pe un receptor, PID-urile video, audio si PCR ale canalului merg prin demux in decodorul placii (video0, audio0). Pe PC
 * nu exista placa. Calea aleasa: acelasi recorder TS al enigma2 (DMX_OUT_TS_TAP, cu descifrarea SoftCSA ca la inregistrari)
 * ia numai PID-urile canalului, iar fluxul merge intr-un decodor software GStreamer (appsrc, tsdemux, avdec/VAAPI) al carui
 * cadru ajunge intr-o textura SDL sub meniu. tsdemux are nevoie de tabelele PAT si PMT, iar recorderul trimite numai
 * PID-urile cerute: tabelele le facem noi, aici, si le punem la inceputul fluxului si la fiecare schimbare de PID.
 *
 * Totul de aici foloseste numai biblioteca standard: se compileaza si se probeaza pe PC fara enigma2
 * (receptor/imagine-hdsatelit/teste/test_pcx1112a_pat_pmt.py).
 */
#ifndef __lib_dvb_hdspcdecoder_h
#define __lib_dvb_hdspcdecoder_h

#include <stdint.h>
#include <string.h>
#include <vector>

namespace hdspcdec
{
	enum { TS = 188, PID_PAT = 0, PROGRAM = 1, PID_PMT = 0x1000 };

	/* codurile din decoder.h: eDVBVideo::{MPEG2=0, MPEG4_H264=1, VC1=3, MPEG4_Part2, VC1_SM, MPEG1, H265_HEVC, CAVS=16} */
	inline int tipVideo(int enigma)
	{
		switch (enigma)
		{
		case 0: return 0x02;  /* MPEG-2 */
		case 1: return 0x1b;  /* H.264 */
		case 3: case 5: return 0x06; /* VC-1: fara tip de flux standard in PMT, GStreamer il ghiceste din date */
		case 4: return 0x10;  /* MPEG-4 part 2 */
		case 6: return 0x01;  /* MPEG-1 */
		case 7: return 0x24;  /* H.265 */
		case 16: return 0x42; /* AVS */
		}
		return 0x02;
	}

	/* codurile din decoder.h: eDVBAudio::{aMPEG, aAC3, aDTS, aAAC, aAACHE, aLPCM, aDTSHD, aDDP} */
	inline int tipAudio(int enigma)
	{
		switch (enigma)
		{
		case 0: return 0x03;  /* MPEG-1/2 audio */
		case 1: return 0x81;  /* AC-3 (ATSC; pe DVB e 0x06 cu descriptor 0x6a, vezi descriptorAudio) */
		case 2: return 0x82;  /* DTS */
		case 3: return 0x0f;  /* AAC ADTS */
		case 4: return 0x11;  /* AAC LATM (HE-AAC) */
		case 5: return 0x80;  /* LPCM */
		case 6: return 0x85;  /* DTS-HD */
		case 7: return 0x87;  /* E-AC-3 */
		}
		return 0x03;
	}

	/* CRC-32/MPEG-2 (poly 0x04c11db7, init 0xffffffff, fara reflectie, fara xor final), cea din sectiunile DVB */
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
		int tip;           /* stream_type din PMT */
		bool ac3Dvb;       /* AC-3/E-AC-3 pe DVB: tip 0x06 + descriptor 0x6a / 0x7a */
	};

	inline void pune32(std::vector<uint8_t> &v, uint32_t x)
	{
		v.push_back(x >> 24); v.push_back(x >> 16); v.push_back(x >> 8); v.push_back(x);
	}

	/* o sectiune PSI (cu pointer_field) taiata in pachete TS de 188 de octeti pe pid; cc = contorul de continuitate al pid-ului */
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
		v.push_back(0xc1);                       /* versiune 0, current_next=1 */
		v.push_back(0); v.push_back(0);          /* sectiunea 0 din 0 */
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

	/* PAT + PMT gata de pus in flux (4 pachete de 188 de octeti sau mai putine); cc-urile le tine apelantul */
	inline std::vector<uint8_t> tabele(int pidPcr, const std::vector<Flux> &fluxuri, uint8_t &ccPat, uint8_t &ccPmt, int versiune)
	{
		std::vector<uint8_t> o = inPachete(PID_PAT, sectiunePat(PROGRAM, PID_PMT), ccPat);
		std::vector<uint8_t> p = inPachete(PID_PMT, sectiunePmt(PROGRAM, pidPcr, fluxuri, versiune), ccPmt);
		o.insert(o.end(), p.begin(), p.end());
		return o;
	}

	/* PID-urile pe care le cere recorderul TS: PCR, video, audio (fara dubluri, fara -1) */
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
