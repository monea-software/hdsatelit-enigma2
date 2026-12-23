/*
 * Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 *
 * hdsmultistream.h: DVB-S2 multistream (chosen stream and PLS sequence) for the satellite tuner. Pure functions only, without
 * enigma2, so they can test themselves, on PC.
 *
 * Values, same in eDVBFrontendParametersSatellite structure, in lamedb, in satellites.xml and in Python:
 *   is_id 0..255 = chosen stream (Input Stream Identifier); -1 = no filter (any other value becomes -1);
 *   pls_mode 0 Root, 1 Gold, 2 Combo (Combo tunes like Gold); pls_code
 *   18 bits. The default sequence has three writes: Gold 0, Root 1 and Root 0 (Root 0 is not a good root, but
 *             lists that don't have PLS write it); all mean "no PLS". Gold
 * code n and root are two writes of the same sequence x from EN 302 307 (5.5.4): x(i+18) = x(i+7) xor x(i), with
 * x(0) = 1 and x(1..17) = 0. The root of n is the register after n steps, bit k being x(n+k). The period is 2^18 - 1.
 *
 * What the driver receives:
 *   - up to DVB API 5.10 a single property, DTV_STREAM_ID = ISI | Gold << 8 | mode << 26. The mode sent is always Gold
 *     (1), except for the native Root alternative for the SIS/45308X profile below: the u57 tuner driver does not
 *     reinitialize the sequence when it receives Root with ISI 0. The
 *     value 0xFFFFFFFF means "no filter and no PLS" (on some drivers also 0; on Dreambox DM820 0 is "stream 0, PLS
 *     Root 0", a sequence that locks nothing), so with PLS and without ISI, ISI 0 is sent (with Gold mode set, the value
 *     cannot be 0);
 *   - From 5.11, PLS has its own property (DTV_SCRAMBLING_SEQUENCE_INDEX, Gold code), while DTV_STREAM_ID is only the
 *     ISI (or NO_STREAM_ID_FILTER). On a
 * 5.10 kernel, property 70 does not exist and causes the entire FE_SET_PROPERTY call to fail (tuning fails), and
 * sysroot headers may be newer than the receiver kernel: the format is chosen based on the version read from the
 * frontend (DTV_API_VERSION), not the headers.
 *
 * Standard transponder (no stream and no PLS requested): from DVB API 5.9 (Linux 3.7) DTV_CLEAR sets
 * NO_STREAM_ID_FILTER by itself and nothing else is sent. Until 5.6 (Linux 3.6) the 42 property was called DTV_ISDBS_TS_ID
 * and DTV_CLEAR sets it to 0; a multistream driver written for such a kernel (Dreambox DM820: kernel 3.4, API 5.5) reads
 * 0 as "stream 0, PLS Root 0", finds the carrier and no longer synchronizes on any DVB-S2 transponder. There,
 * DTV_STREAM_ID = NO_STREAM_ID_FILTER (fluxImplicitDeTrimis) is sent specifically, as OE-Alliance.
 */

#ifndef __lib_dvb_hdsmultistream_h
#define __lib_dvb_hdsmultistream_h

#include <stdint.h>
#include <stddef.h>
#include <stdio.h>
#include <string.h>

namespace hdsms
{
	enum
	{
		ISI_FARA_FILTRU = -1,
		MOD_ROOT = 0,
		MOD_GOLD = 1,
		MOD_COMBO = 2,
		PLS_MASCA = 0x3FFFF,
		PLS_PERIOADA = 262143,           /* 2^18 - 1 */
		API_PLS_SEPARAT = 0x050B,        /* 5.11: DTV_SCRAMBLING_SEQUENCE_INDEX exists */
		API_CLEAR_FARA_FILTRU = 0x0509,  /* 5.9 (Linux 3.7): from here, DTV_CLEAR sets NO_STREAM_ID_FILTER in DTV_STREAM_ID. */
		PROPRIETATE_PLS = 70,            /* DTV_SCRAMBLING_SEQUENCE_INDEX */
		T2MI_FARA_PLP = -1,
		T2MI_PID_IMPLICIT = 4096,
		CAP_MULTISTREAM = 0x4000000,     /* FE_CAN_MULTISTREAM from caps (FE_GET_INFO); it is an enum member in the headers. */
	};

	/* 0..255 remain, anything else (and 0xFFFFFFFF read as integer) is "no filter". */
	inline int isiNormalizat(int is_id)
	{
		return (is_id >= 0 && is_id <= 255) ? is_id : ISI_FARA_FILTRU;
	}

	inline unsigned int pasRegistru(unsigned int s)
	{
		unsigned int nou = (s ^ (s >> 7)) & 1;
		return (s >> 1) | (nou << 17);
	}

	/* Gold code -> root; -1 for a code outside the period. */
	inline int radacinaDinGold(int gold)
	{
		if (gold < 0 || gold >= PLS_PERIOADA)
			return -1;
		unsigned int s = 1;
		for (int i = 0; i < gold; ++i)
			s = pasRegistru(s);
		return (int)s;
	}

	/* root -> Gold code; -1 for 0 or a value over 18 bits. */
	inline int goldDinRadacina(int radacina)
	{
		if (radacina <= 0 || radacina > PLS_MASCA)
			return -1;
		unsigned int s = 1;
		for (int n = 0; n < PLS_PERIOADA; ++n)
		{
			if (s == (unsigned int)radacina)
				return n;
			s = pasRegistru(s);
		}
		return -1;
	}

	/* Gold code of the requested sequence: 0 for default sequence (and for Root 0), -1 for an unusable
	   code (Root over 18 bits, Gold over period). */
	inline int codGold(int pls_mode, int pls_code)
	{
		if (pls_code < 0)
			return -1;
		if (pls_mode == MOD_ROOT)
		{
			if (pls_code == 0 || pls_code == 1)
				return 0;
			return goldDinRadacina(pls_code);
		}
		if (pls_mode == MOD_GOLD || pls_mode == MOD_COMBO)
			return pls_code < PLS_PERIOADA ? pls_code : -1;
		return -1;
	}

	/* default sequence, in any of its notations. */
	inline bool plsImplicit(int pls_mode, int pls_code)
	{
		return codGold(pls_mode, pls_code) == 0;
	}

	/* the transponder requires a stream filter or a PLS sequence: only then is something sent to the driver. */
	inline bool cereFlux(int is_id, int pls_mode, int pls_code)
	{
		return isiNormalizat(is_id) != ISI_FARA_FILTRU || !plsImplicit(pls_mode, pls_code);
	}

	/* stream 0 with default sequence: what lists made on other images write for a standard transponder (suffix ":0:0:1"
	   in lamedb; OE-Alliance takes the ISI from the 0x79 descriptor even when multiple_input_stream_flag is 0). */
	inline bool fluxZeroImplicit(int is_id, int pls_mode, int pls_code)
	{
		return isiNormalizat(is_id) == 0 && plsImplicit(pls_mode, pls_code);
	}

	/* the transponder needs a tuner that selects the stream: a stream 1..255 or a chosen PLS sequence. Stream 0 with
	   default sequence does not require this (same rule as OE-Alliance in isCompatibleWith): a non-multistream tuner catches
	   it tuned without a filter. */
	inline bool cereTunerMultistream(int is_id, int pls_mode, int pls_code)
	{
		return cereFlux(is_id, pls_mode, pls_code) && !fluxZeroImplicit(is_id, pls_mode, pls_code);
	}

	/* the tuner receives the transponder (the stream part of isCompatibleWith). */
	inline bool tunerPrimeste(int is_id, int pls_mode, int pls_code, bool tuner_multistream)
	{
		return tuner_multistream || !cereTunerMultistream(is_id, pls_mode, pls_code);
	}

	/* tuner score after canTune: stream 0 with default sequence on a non-multistream tuner loses one point, so that a free
	   multistream tuner (which applies stream 0 exactly) is chosen first; the rest remains as canTune provided. */
	inline int scorTuner(int scor, int is_id, int pls_mode, int pls_code, bool tuner_multistream)
	{
		if (scor > 1 && !tuner_multistream && cereFlux(is_id, pls_mode, pls_code))
			return scor - 1;
		return scor;
	}

	/* the stream is sent to the driver (DTV_STREAM_ID and PLS): only to a tuner that knows how to select the stream; a
	   non-multistream tuner receives only stream 0 with default sequence here and tunes without a filter. */
	inline bool trimiteFlux(int is_id, int pls_mode, int pls_code, bool tuner_multistream)
	{
		return cereFlux(is_id, pls_mode, pls_code) && (tuner_multistream || cereTunerMultistream(is_id, pls_mode, pls_code));
	}

	/* the stream as a comparable pair: (ISI or -1, Gold code or -1 for a bad code). */
	struct Cheie
	{
		int isi;
		int gold;
	};

	inline Cheie cheie(int is_id, int pls_mode, int pls_code)
	{
		Cheie c;
		c.isi = isiNormalizat(is_id);
		c.gold = codGold(pls_mode, pls_code);
		return c;
	}

	inline bool acelasiFlux(const Cheie &a, const Cheie &b)
	{
		return a.isi == b.isi && a.gold == b.gold;
	}

	/* Gold code to send: a bad code (Root over 18 bits, Gold over period) falls back to the default sequence, so that the ISI
	   still reaches the driver. */
	inline int goldDeTrimis(int pls_mode, int pls_code)
	{
		int gold = codGold(pls_mode, pls_code);
		return gold < 0 ? 0 : gold;
	}

	/* DTV_STREAM_ID for API 5.10: ISI | Gold << 8 | 1 << 26 (Gold mode). With nothing to request: 0xFFFFFFFF, i.e.,
	   no filter. */
	inline uint32_t streamIdImpachetat(int is_id, int pls_mode, int pls_code)
	{
		int gold = goldDeTrimis(pls_mode, pls_code);
		int isi = isiNormalizat(is_id);
		if (isi == ISI_FARA_FILTRU && gold == 0)
			return 0xFFFFFFFFU;
		if (isi == ISI_FARA_FILTRU)
			isi = 0;
		return (uint32_t)(isi & 0xFF) | ((uint32_t)(gold & PLS_MASCA) << 8) | ((uint32_t)MOD_GOLD << 26);
	}

	/* DTV_STREAM_ID for API 5.11 and newer: only the ISI. */
	inline uint32_t streamIdSeparat(int is_id)
	{
		int isi = isiNormalizat(is_id);
		return isi == ISI_FARA_FILTRU ? 0xFFFFFFFFU : (uint32_t)isi;
	}

	/* 30W 11329.5 H: single-input TS, not MIS or T2-MI. Older lists used a dummy ISI. The rounded
	   frequency from the manual menu is also recognized, but not neighboring carriers or other rates. */
	template<class Sat> inline bool purtatoarePlsSis(const Sat &p)
	{
		return (p.orbital_position == 3300 || p.orbital_position == -300) && p.polarisation == 0 &&
			p.frequency >= 11328500 && p.frequency <= 11331000 &&
			p.symbol_rate >= 9138000 && p.symbol_rate <= 9144000 && p.t2mi_plp_id < 0;
	}

	template<class Sat> inline bool completeazaPlsSis(Sat &p)
	{
		if (!purtatoarePlsSis(p))
			return false;
		const int gold = codGold(p.pls_mode, p.pls_code);
		if (gold != 0 && gold != 174526)
			return false;  /* a different explicit sequence remains the user's choice. */
		p.is_id = ISI_FARA_FILTRU;
		p.system = 1;
		if (gold == 0)
		{
			p.pls_mode = MOD_GOLD;
			p.pls_code = 174526;
		}
		return true;
	}

	template<class Sat> inline bool rootNativPlsSis(const Sat &p, const char *descriere, int api)
	{
		return api > 0 && api < API_PLS_SEPARAT && descriere && strstr(descriere, "Vuplus") &&
			strstr(descriere, "45308X") && purtatoarePlsSis(p) && codGold(p.pls_mode, p.pls_code) == 174526;
	}

	/* Only the compatibility profile chosen by the frontend can send native Root on the old API.
	   Other tuners keep the conversion to Gold, including the default sequence. */
	inline uint32_t streamIdCompatibil(int is_id, int pls_mode, int pls_code, bool root_nativ)
	{
		if (root_nativ && pls_mode == MOD_ROOT && pls_code > 1 && pls_code <= PLS_MASCA)
		{
			const int isi = isiNormalizat(is_id);
			return (uint32_t)(isi < 0 ? 0 : isi) | ((uint32_t)pls_code << 8);
		}
		return streamIdImpachetat(is_id, pls_mode, pls_code);
	}

	/* A single alternative, only after both tables are missing. The Root marks the alternative already
	   tried; the same code is saved in lamedb only if the scan reads services. */
	template<class Sat> inline bool reiaPlsSis(Sat &p, bool root_nativ, bool pat, bool sdt)
	{
		if (!root_nativ || pat || sdt || !purtatoarePlsSis(p) || p.pls_mode == MOD_ROOT ||
			codGold(p.pls_mode, p.pls_code) != 174526)
			return false;
		p.is_id = ISI_FARA_FILTRU;
		p.pls_mode = MOD_ROOT;
		p.pls_code = 242965;
		return true;
	}

	/* DVB-S2X as delivery system: vendor value from the Vu+ kernels, absent from mainline headers. Own name, because in
	   the Vu+ headers it is an enum member, which #ifndef cannot see. */
	enum { SISTEM_S2X = 21 };

	/* APK2112A: the BCM45308X driver of Vu+ rejects 16APSK and 32APSK under DVB-S2 (no carrier search at all) and locks
	   them under DVB-S2X. Measured by kevinrossnl on Uno 4K SE, 19.2E 11817 V (openATV PR #4179, commit ac9942550, GPL-2.0).
	   Only there and only when the driver lists DVB-S2X: any other receiver, tuner or modulation keeps DVB-S2. */
	inline bool apskCereS2x(bool vuplus, const char *descriere, bool s2x_anuntat, bool dvbs2, bool apsk)
	{
		return vuplus && s2x_anuntat && dvbs2 && apsk && descriere && strstr(descriere, "45308X");
	}

	/* DVB API version read from the frontend (major << 8 | minor); 0 = unread, the old format is used. */
	inline bool plsSeparat(int versiune_api)
	{
		return versiune_api >= API_PLS_SEPARAT;
	}

	/* DVB-S2 transponder without requested stream: must it be sent specifically "no filter" (DTV_STREAM_ID = NO_STREAM_ID_FILTER,
	   i.e., streamIdImpachetat(ISI_FARA_FILTRU, MOD_GOLD, 0))? Yes, only on a tuner with multistream (the only one that
	   reads the property) and a kernel with a DVB API read and older than 5.9: there DTV_CLEAR leaves 0, and the driver takes it
	   as "0 stream, PLS Root 0". The unread version (0), tuners without multistream, and kernels from 5.9 upwards remain as
	   they were: nothing is sent. Between 5.6 (Linux 3.6) and 5.9 (Linux 3.7) there is no published kernel; there the value
	   sent is the same as the one set by DTV_CLEAR, so it changes nothing. */
	inline bool fluxImplicitDeTrimis(int versiune_api, bool tuner_multistream)
	{
		return tuner_multistream && versiune_api > 0 && versiune_api < API_CLEAR_FARA_FILTRU;
	}

	/* Satellite transponder row from lamedb, without leading "\ts ": /4/
	     frequency:sr:pol:fec:position:inversion:flags[:system:modulation:rolloff:pilot[:is_id:pls_code:pls_mode
	          [:t2mi_plp_id:t2mi_pid]]]
	     /3/ same, without flags. Western
	   position is written with a minus (-50 = 5.0 W), in the 3550 structure. T2-MI fields are data only (lamedb,
	   display): the driver does not use them, and T2-MI decapsulation is done in Hds/DabT2. */
	struct LinieSatelit
	{
		int frequency, symbol_rate, polarisation, fec, orbital_position, inversion, flags;
		int system, modulation, rolloff, pilot;
		int is_id, pls_mode, pls_code, t2mi_plp_id, t2mi_pid;
	};

	inline void impliciteMultistream(LinieSatelit &l)
	{
		l.is_id = ISI_FARA_FILTRU;
		l.pls_mode = MOD_GOLD;
		l.pls_code = 0;
		l.t2mi_plp_id = T2MI_FARA_PLP;
		l.t2mi_pid = T2MI_PID_IMPLICIT;
	}

	/* returns how many values were read (at least 6 for a good row); what is missing remains implicit. System:
	   0 DVB-S, 1 DVB-S2; modulation 1 QPSK; rolloff 0 (0.35); pilot 2 (unknown). A row with stream or PLS and
	   DVB-S system switches to DVB-S2 (multistream exists only in DVB-S2). */
	inline int citesteLinieSatelit(const char *text, int versiune, LinieSatelit &l)
	{
		l.frequency = l.symbol_rate = l.polarisation = l.fec = l.orbital_position = l.inversion = 0;
		l.flags = 0;
		l.system = 0;
		l.modulation = 1;
		l.rolloff = 0;
		l.pilot = 2;
		impliciteMultistream(l);
		int n;
		if (versiune == 3)
			n = sscanf(text, "%d:%d:%d:%d:%d:%d:%d:%d:%d:%d:%d:%d:%d:%d:%d", &l.frequency, &l.symbol_rate,
				&l.polarisation, &l.fec, &l.orbital_position, &l.inversion, &l.system, &l.modulation, &l.rolloff,
				&l.pilot, &l.is_id, &l.pls_code, &l.pls_mode, &l.t2mi_plp_id, &l.t2mi_pid);
		else
			n = sscanf(text, "%d:%d:%d:%d:%d:%d:%d:%d:%d:%d:%d:%d:%d:%d:%d:%d", &l.frequency, &l.symbol_rate,
				&l.polarisation, &l.fec, &l.orbital_position, &l.inversion, &l.flags, &l.system, &l.modulation,
				&l.rolloff, &l.pilot, &l.is_id, &l.pls_code, &l.pls_mode, &l.t2mi_plp_id, &l.t2mi_pid);
		if (l.orbital_position < 0)
			l.orbital_position += 3600;
		l.is_id = isiNormalizat(l.is_id);
		l.pls_code &= PLS_MASCA;
		l.pls_mode &= 3;
		if (l.t2mi_plp_id < 0 || l.t2mi_plp_id > 255)
			l.t2mi_plp_id = T2MI_FARA_PLP;
		if (l.t2mi_pid <= 0 || l.t2mi_pid > 0x1FFE)
			l.t2mi_pid = T2MI_PID_IMPLICIT;
		if (l.system == 0 && cereFlux(l.is_id, l.pls_mode, l.pls_code))
			l.system = 1;
		return n;
	}

	/* row /4/ (without "\ts " and without line end); DVB-S2 fields only for DVB-S2, multistream ones only when
	   different from default or when T2-MI follows, T2-MI only when it has PLP. -> written length (snprintf). */
	inline int scrieLinieSatelit(char *buf, size_t marime, const LinieSatelit &l)
	{
		int pozitie = l.orbital_position > 1800 ? l.orbital_position - 3600 : l.orbital_position;
		bool flux = cereFlux(l.is_id, l.pls_mode, l.pls_code);
		bool t2mi = l.t2mi_plp_id >= 0 && l.t2mi_plp_id <= 255;
		bool s2 = l.system == 1 || flux || t2mi;
		int n = snprintf(buf, marime, "%d:%d:%d:%d:%d:%d:%d", l.frequency, l.symbol_rate, l.polarisation, l.fec,
			pozitie, l.inversion, l.flags);
		if (!s2 || n < 0 || (size_t)n >= marime)
			return n;
		n += snprintf(buf + n, marime - n, ":%d:%d:%d:%d", 1, l.modulation, l.rolloff, l.pilot);
		if ((!flux && !t2mi) || (size_t)n >= marime)
			return n;
		n += snprintf(buf + n, marime - n, ":%d:%d:%d", isiNormalizat(l.is_id), l.pls_code & PLS_MASCA,
			l.pls_mode & 3);
		if (!t2mi || (size_t)n >= marime)
			return n;
		n += snprintf(buf + n, marime - n, ":%d:%d", l.t2mi_plp_id, l.t2mi_pid);
		return n;
	}
}

#endif
