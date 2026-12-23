/*
 * Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 *
 * hdsegalizator_flux.h: reading audio streams for the processor equalizer (lib/service/hdsegalizator.cpp). The
 * file does not depend on enigma2, GStreamer, or ALSA, so it can be tested standalone on PC.
 *
 * - debitMpeg(): bitrate of an MPEG audio stream (MP1/MP2/MP3) from frame headers (bitrate index), only when another header
 *   follows the frame at the distance of its length (a random 0xFFF in data is not taken as a header).
 * - LatmLaAdts: a LOAS frame (synchronization 0x2B7 + AudioMuxElement with configuration in stream, ISO/IEC 14496-3
 *   1.7.3) -> ADTS frames. Configuration (StreamMuxConfig with AudioSpecificConfig) is read when it arrives and
 *   remembered for frames with useSameStreamMux; each subframe (raw AAC, not necessarily starting at byte boundary)
 *   receives an ADTS header of 7 bytes, without CRC. Thus a decoder that knows only ADTS (faad) also decodes
 *   LATM stations. Received: a single program with a single layer, frameLengthType 0, core audio object 1..4 (Main,
 *   LC, SSR, LTP), frames of 1024 samples, channel configuration 1..7. HE-AAC (SBR / PS signaled explicitly) passes
 *   with the core object, and the decoder finds SBR in frames (implicit signaling). Otherwise nesuportat() says why
 *   not (then the LATM decoder remains, if the image has it).
 */

#ifndef __lib_service_hdsegalizator_flux_h
#define __lib_service_hdsegalizator_flux_h

#include <stddef.h>
#include <stdint.h>
#include <vector>

namespace hdsegal
{
	/* ---------------------------------------------------------------- MPEG audio: bitrate from header */

	/* an MPEG audio header at d[0..3] -> bitrate (kbit/s) and frame length (bytes), or false */
	inline bool antetMpeg(const uint8_t *d, int &kbit, int &lungime)
	{
		static const short debite[2][3][15] = {
			/* MPEG-1: layer I, II, III */
			{ { 0, 32, 64, 96, 128, 160, 192, 224, 256, 288, 320, 352, 384, 416, 448 },
			  { 0, 32, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320, 384 },
			  { 0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320 } },
			/* MPEG-2 and 2.5 (halved sampling): layer I, II, III */
			{ { 0, 32, 48, 56, 64, 80, 96, 112, 128, 144, 160, 176, 192, 224, 256 },
			  { 0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160 },
			  { 0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160 } } };
		static const int esantionari[3] = { 44100, 48000, 32000 };
		if (d[0] != 0xFF || (d[1] & 0xE0) != 0xE0)
			return false;
		int versiune = (d[1] >> 3) & 3;     /* 0 = 2.5, 1 = reserved, 2 = MPEG-2, 3 = MPEG-1 */
		int strat = (d[1] >> 1) & 3;        /* 1 = III, 2 = II, 3 = I */
		int idx = d[2] >> 4, sr = (d[2] >> 2) & 3, umplere = (d[2] >> 1) & 1;
		if (versiune == 1 || strat == 0 || idx == 0 || idx == 15 || sr == 3)
			return false;
		int s = 3 - strat;                  /* 0 = I, 1 = II, 2 = III */
		int v = versiune == 3 ? 0 : 1;
		kbit = debite[v][s][idx];
		int rata = esantionari[sr] >> (versiune == 3 ? 0 : (versiune == 2 ? 1 : 2));
		if (s == 0)
			lungime = (12 * kbit * 1000 / rata + umplere) * 4;
		else if (s == 2 && v == 1)
			lungime = 72 * kbit * 1000 / rata + umplere;
		else
			lungime = 144 * kbit * 1000 / rata + umplere;
		return lungime > 4;
	}

	/* bitrate (kbit/s) of the first frame confirmed by the next frame's header, or 0 */
	inline int debitMpeg(const uint8_t *d, size_t n)
	{
		for (size_t i = 0; i + 4 <= n; i++)
		{
			int kbit, lungime;
			if (!antetMpeg(d + i, kbit, lungime))
				continue;
			size_t urm = i + (size_t)lungime;
			int kbit2, lungime2;
			if (urm + 4 <= n && antetMpeg(d + urm, kbit2, lungime2) && ((d[i + 1] ^ d[urm + 1]) & 0xFE) == 0)
				return kbit;
		}
		return 0;
	}

	/* ---------------------------------------------------------------- bit reading */
	class Biti
	{
	public:
		Biti(const uint8_t *d, size_t n): m_d(d), m_n(n * 8), m_poz(0), m_rau(false) {}

		uint32_t ia(int k)
		{
			uint32_t v = 0;
			for (int i = 0; i < k; i++)
			{
				if (m_poz >= m_n)
				{
					m_rau = true;
					return 0;
				}
				v = (v << 1) | ((m_d[m_poz >> 3] >> (7 - (m_poz & 7))) & 1);
				m_poz++;
			}
			return v;
		}

		void sari(size_t k)
		{
			if (m_poz + k > m_n)
			{
				m_rau = true;
				m_poz = m_n;
			}
			else
				m_poz += k;
		}

		size_t pozitie() const { return m_poz; }
		size_t ramasi() const { return m_n > m_poz ? m_n - m_poz : 0; }
		bool rau() const { return m_rau; }

	private:
		const uint8_t *m_d;
		size_t m_n, m_poz;
		bool m_rau;
	};

	/* ---------------------------------------------------------------- LOAS / LATM -> ADTS */

	/* what the ADTS header takes from AudioSpecificConfig */
	struct ConfigAac
	{
		int profil;          /* core audio object - 1 (0 Main, 1 LC, 2 SSR, 3 LTP) */
		int idx_esantionare; /* 0..12 */
		int canale;          /* 1..7 */
		bool sbr, ps;        /* semnalate explicit */
		ConfigAac(): profil(-1), idx_esantionare(-1), canale(-1), sbr(false), ps(false) {}
	};

	class LatmLaAdts
	{
	public:
		LatmLaAdts(): m_are_config(false), m_nesuportat(false), m_subcadre(0), m_cadre_facute(0) {}

		/* a whole LOAS frame (with the 3 sync and length bytes) -> ADTS frames added in `adts`; -> number
		   of ADTS frames written (0: no configuration yet, or unsupported configuration) */
		int cadru(const uint8_t *loas, size_t n, std::vector<uint8_t> &adts)
		{
			if (n < 4 || loas[0] != 0x56 || (loas[1] & 0xE0) != 0xE0)
				return 0;
			size_t lungime = (((size_t)loas[1] & 0x1F) << 8) | loas[2];
			if (lungime + 3 > n)
				return 0;
			Biti b(loas + 3, lungime);
			/* useSameStreamMux = 0: configuration comes in frame. A corrupted frame is skipped and the previous configuration remains;
			   an unsupported one is forgotten. */
			if (!b.ia(1) && !citesteConfig(b))
			{
				if (m_nesuportat)
					m_are_config = false;
				return 0;
			}
			if (!m_are_config)
				return 0;
			int scrise = 0;
			for (int sub = 0; sub <= m_subcadre; sub++)
			{
				/* PayloadLengthInfo (allStreamsSameTimeFraming, frameLengthType 0): bytes collected while 255 */
				size_t octeti = 0;
				uint32_t t;
				do
				{
					t = b.ia(8);
					octeti += t;
				} while (t == 255 && !b.rau());
				if (b.rau() || octeti == 0 || octeti + 7 > 8191 || octeti * 8 > b.ramasi())
					break;
				size_t inceput = adts.size();
				adts.resize(inceput + 7 + octeti);
				antetAdts(&adts[inceput], 7 + octeti);
				for (size_t k = 0; k < octeti; k++)
					adts[inceput + 7 + k] = (uint8_t)b.ia(8);
				scrise++;
			}
			m_cadre_facute += scrise;
			return scrise;
		}

		bool areConfig() const { return m_are_config; }
		/* a configuration was seen that ADTS cannot handle */
		bool nesuportat() const { return m_nesuportat; }
		const ConfigAac &config() const { return m_asc; }
		unsigned long cadreFacute() const { return m_cadre_facute; }

	private:
		static uint32_t valoareLatm(Biti &b)
		{
			int octeti = (int)b.ia(2) + 1;
			uint32_t v = 0;
			for (int i = 0; i < octeti; i++)
				v = (v << 8) | b.ia(8);
			return v;
		}

		static int obiectAudio(Biti &b)
		{
			int o = (int)b.ia(5);
			return o == 31 ? 32 + (int)b.ia(6) : o;
		}

		/* AudioSpecificConfig until the end of GASpecificConfig; what follows (if any) is skipped by the one who knows the length */
		static bool citesteAsc(Biti &b, ConfigAac &c)
		{
			c = ConfigAac();
			int obiect = obiectAudio(b);
			int idx = (int)b.ia(4);
			if (idx == 15)
				b.ia(24);
			int canale = (int)b.ia(4);
			if (obiect == 5 || obiect == 29)
			{
				c.sbr = true;
				c.ps = obiect == 29;
				if (b.ia(4) == 15)           /* sampling after SBR */
					b.ia(24);
				obiect = obiectAudio(b);
			}
			if (obiect < 1 || obiect > 4 || idx > 12 || canale < 1 || canale > 7)
				return false;
			/* GASpecificConfig: frameLengthFlag (frames of 960 cannot be told in ADTS), dependsOnCoreCoder,
			   extensionFlag (only for ER objects, which don't work in ADTS) */
			if (b.ia(1))
				return false;
			if (b.ia(1))
				b.ia(14);
			if (b.ia(1) || b.rau())
				return false;
			c.profil = obiect - 1;
			c.idx_esantionare = idx;
			c.canale = canale;
			return true;
		}

		/* StreamMuxConfig -> false for a configuration that cannot be handled in ADTS (m_nesuportat) or for a corrupted frame */
		bool citesteConfig(Biti &b)
		{
			m_nesuportat = false;
			int versiune = (int)b.ia(1);
			if (versiune && b.ia(1))          /* audioMuxVersionA */
			{
				m_nesuportat = true;
				return false;
			}
			if (versiune)
				valoareLatm(b);               /* taraBufferFullness */
			int acelasi_timp = (int)b.ia(1);
			int subcadre = (int)b.ia(6);
			int programe = (int)b.ia(4);
			int straturi = (int)b.ia(3);
			if (!acelasi_timp || programe != 0 || straturi != 0)
			{
				m_nesuportat = true;
				return false;
			}
			ConfigAac c;
			if (versiune)
			{
				uint32_t lung = valoareLatm(b);
				size_t start = b.pozitie();
				if (!citesteAsc(b, c))
				{
					m_nesuportat = true;
					return false;
				}
				size_t folositi = b.pozitie() - start;
				if (lung < folositi)
					return false;
				b.sari(lung - folositi);
			}
			else if (!citesteAsc(b, c))
			{
				m_nesuportat = true;
				return false;
			}
			if (b.ia(3) != 0)                 /* frameLengthType */
			{
				m_nesuportat = true;
				return false;
			}
			b.ia(8);                          /* latmBufferFullness */
			if (b.ia(1))                      /* otherDataPresent */
			{
				if (versiune)
					valoareLatm(b);
				else
				{
					uint32_t esc;
					do
					{
						esc = b.ia(1);
						b.ia(8);
					} while (esc && !b.rau());
				}
			}
			if (b.ia(1))                      /* crcCheckPresent */
				b.ia(8);
			if (b.rau())
				return false;
			m_asc = c;
			m_subcadre = subcadre;
			m_are_config = true;
			return true;
		}

		void antetAdts(uint8_t *h, size_t lungime) const
		{
			h[0] = 0xFF;
			h[1] = 0xF1;                      /* MPEG-4, layer 0, no CRC */
			h[2] = (uint8_t)((m_asc.profil << 6) | (m_asc.idx_esantionare << 2) | ((m_asc.canale >> 2) & 1));
			h[3] = (uint8_t)(((m_asc.canale & 3) << 6) | ((lungime >> 11) & 3));
			h[4] = (uint8_t)((lungime >> 3) & 0xFF);
			h[5] = (uint8_t)(((lungime & 7) << 5) | 0x1F);   /* buffer fullness 0x7FF (variable bitrate) */
			h[6] = 0xFC;                                     /* ... and a single data block in frame */
		}

		ConfigAac m_asc;
		bool m_are_config, m_nesuportat;
		int m_subcadre;
		unsigned long m_cadre_facute;
	};
}

#endif
