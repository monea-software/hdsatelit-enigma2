/*
 * Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 *
 * hdsterestru.h: DVB-T and DVB-T2 on terrestrial tuner: system and PLP, row `t` from lamedb, bandwidth in
 * Hz for DTV_BANDWIDTH_HZ, T2 descriptor from NIT. Pure functions only, no enigma2, for self-testing on PC.
 *
 * Values, same as in eDVBFrontendParametersTerrestrial structure, in lamedb, in terrestrial.xml and in Python
 * (new ones added after Auto, so old numbers keep their meaning): system
 *   0 DVB-T, 1 DVB-T2; any other read value becomes DVB-T (how all were tuned until now); plp_id 0..255 =
 *   selected PLP (only for DVB-T2); -1 = default multiplex PLP, chosen by driver; bandwidth 0 8 MHz, 1 7 MHz, 2
 *   6 MHz, 3 Auto, 4 5 MHz, 5 1.712 MHz, 6 10 MHz; modulation 0 QPSK, 1 16QAM, 2 64QAM,
 *   3 Auto, 4 256QAM; code_rate HP/LP 0 1/2, 1 2/3, 2 3/4, 3 5/6,
 *   4 7/8, 5 Auto, 7 8/9, 8 3/5, 9 4/5 (6 is written differently from lists: Auto); transmission_mode 0 2k, 1 8k,
 *   2 Auto, 3 4k, 4 1k, 5 16k, 6 32k; guard_interval 0 1/32, 1
 *   1/16, 2 1/8, 3 1/4, 4 Auto, 5 1/128, 6 19/128, 7 19/256; hierarchy 0 none, 1, 2,
 *   3 (4), 4 Auto. Row `t` from lamedb:
 * frequency:bandwidth:fec_hp:fec_lp:modulation:mod:guard:hierarchy:inversion:flags (10 fields, what the image wrote
 * until now) followed by :system:plp_id (12, current format, same order as other receiver lists). 10, 11 or 12
 * fields are read; a DVB-T row has the default PLP, regardless of what is written.
 */

#ifndef __lib_dvb_hdsterestru_h
#define __lib_dvb_hdsterestru_h

#include <stdio.h>
#include <stddef.h>
#include <stdlib.h>
#include <unistd.h>

namespace hdster
{
	enum
	{
		SISTEM_T = 0,
		SISTEM_T2 = 1,
		PLP_IMPLICIT = -1,
		/* in structure (enums from frontendparms.h, same numbers) */
		BW_8 = 0, BW_7 = 1, BW_6 = 2, BW_AUTO = 3, BW_5 = 4, BW_1_712 = 5, BW_10 = 6,
		MOD_AUTO = 3, MOD_256 = 4,
		FEC_AUTO = 5,
		TM_AUTO = 2,
		GI_AUTO = 4,
		IER_AUTO = 4,
		INV_AUTO = 2,
		/* T2 descriptor from NIT (extension 0x04 of descriptor 0x7F): frequencies are in 10 Hz units */
		T2_DESCRIPTOR = 0x04,
	};

	inline int sistemNormalizat(int sistem)
	{
		return sistem == SISTEM_T2 ? SISTEM_T2 : SISTEM_T;
	}

	inline int plpNormalizat(int sistem, int plp)
	{
		return (sistemNormalizat(sistem) == SISTEM_T2 && plp >= 0 && plp <= 255) ? plp : PLP_IMPLICIT;
	}

	/* Vu+ receivers (proprietary Broadcom drivers): /proc/stb/info/vumodel is written by the driver, on Duo 4K Lite
	   vuplus-ddbootup. Read once; on PC (probe) it is missing. */
	inline bool vuplus()
	{
		static const bool da = ::access("/proc/stb/info/vumodel", F_OK) == 0;
		return da;
	}

	/* MN88472 from old kernels writes stream_id directly into an 8-bit register:
	   NO_STREAM_ID_FILTER becomes PLP 255. This demodulator's default is PLP 0. We
	   identify the driver from FE_GET_INFO, not from the chosen interface description.
	   VSZ1412A (14.12.2026): same for proprietary Vu+ 4K drivers (Broadcom, BCM3466): OpenPLi and openATV always send
	   DTV_STREAM_ID with default 0, and the official Vu+ Duo 4K Lite image explicitly looks for T2 with PLP 0; what the
	   Vu+ driver does with NO_STREAM_ID_FILTER is unproven. plp0 = driver wants PLP 0 instead of the default. */
	inline int plpPentruDriver(int sistem, int plp, bool plp0)
	{
		int ales = plpNormalizat(sistem, plp);
		return plp0 && sistem == SISTEM_T2 && ales < 0 ? 0 : ales;
	}

	/* DTV_BANDWIDTH_HZ: Auto (and any unknown value) is 0, meaning: driver finds it */
	inline unsigned int latimeHz(int bandwidth)
	{
		switch (bandwidth)
		{
		case BW_8: return 8000000;
		case BW_7: return 7000000;
		case BW_6: return 6000000;
		case BW_5: return 5000000;
		case BW_1_712: return 1712000;
		case BW_10: return 10000000;
		default: return 0;
		}
	}

	/* read back: bandwidth in Hz from driver -> value in structure */
	inline int latimeDinHz(unsigned int hz)
	{
		switch (hz)
		{
		case 8000000: return BW_8;
		case 7000000: return BW_7;
		case 6000000: return BW_6;
		case 5000000: return BW_5;
		case 1712000: return BW_1_712;
		case 10000000: return BW_10;
		default: return BW_AUTO;
		}
	}

	/* values the structure knows; anything else defaults to Auto (that's how prepare_terrestrial sends them) */
	inline int latimeValida(int v) { return (v >= BW_8 && v <= BW_10) ? v : BW_AUTO; }
	inline int modulatieValida(int v) { return (v >= 0 && v <= MOD_256) ? v : MOD_AUTO; }
	inline int fecValid(int v) { return ((v >= 0 && v <= FEC_AUTO) || (v >= 7 && v <= 9)) ? v : FEC_AUTO; }
	inline int modTransmisieValid(int v) { return (v >= 0 && v <= 6) ? v : TM_AUTO; }
	inline int gardaValida(int v) { return (v >= 0 && v <= 7) ? v : GI_AUTO; }
	inline int ierarhieValida(int v) { return (v >= 0 && v <= IER_AUTO) ? v : IER_AUTO; }
	inline int inversareValida(int v) { return (v >= 0 && v <= INV_AUTO) ? v : INV_AUTO; }

	struct LinieTerestru
	{
		int frequency, bandwidth, code_rate_HP, code_rate_LP, modulation, transmission_mode, guard_interval, hierarchy,
			inversion, flags, system, plp_id;
	};

	/* row `t` without "t " prefix; returns how many fields were read (at least 1 for a good row). Missing fields
	   remain at default (Auto, flags 0, DVB-T, default PLP). */
	inline int citesteLinieTerestru(const char *text, LinieTerestru &l)
	{
		l.frequency = 0;
		l.bandwidth = BW_AUTO;
		l.code_rate_HP = l.code_rate_LP = FEC_AUTO;
		l.modulation = MOD_AUTO;
		l.transmission_mode = TM_AUTO;
		l.guard_interval = GI_AUTO;
		l.hierarchy = IER_AUTO;
		l.inversion = INV_AUTO;
		l.flags = 0;
		l.system = SISTEM_T;
		l.plp_id = PLP_IMPLICIT;
		if (!text)
			return 0;
		int n = sscanf(text, "%d:%d:%d:%d:%d:%d:%d:%d:%d:%d:%d:%d", &l.frequency, &l.bandwidth, &l.code_rate_HP,
			&l.code_rate_LP, &l.modulation, &l.transmission_mode, &l.guard_interval, &l.hierarchy, &l.inversion,
			&l.flags, &l.system, &l.plp_id);
		if (n < 0)
			n = 0;
		l.system = sistemNormalizat(l.system);
		l.plp_id = plpNormalizat(l.system, l.plp_id);
		return n;
	}

	/* current format: 12 fields */
	inline int scrieLinieTerestru(char *buf, size_t marime, const LinieTerestru &l)
	{
		int sistem = sistemNormalizat(l.system);
		return snprintf(buf, marime, "%d:%d:%d:%d:%d:%d:%d:%d:%d:%d:%d:%d", l.frequency, l.bandwidth, l.code_rate_HP,
			l.code_rate_LP, l.modulation, l.transmission_mode, l.guard_interval, l.hierarchy, l.inversion, l.flags,
			sistem, plpNormalizat(sistem, l.plp_id));
	}

	/* two tunings on the same frequency lead to the same multiplex, except for two chosen and different PLPs */
	inline bool acelasiPlp(int a, int b)
	{
		return a < 0 || b < 0 || a == b;
	}

	/* same terrestrial frequency (Hz): channels are 7 or 8 MHz apart, NIT can provide a small offset */
	inline bool aceeasiFrecventa(unsigned int a, unsigned int b)
	{
		return (a > b ? a - b : b - a) < 1000000;
	}

	/* frequency (Hz) saved after search: the one reported by the tuner after locking, unless impossible (outside the 47-862
	 * MHz terrestrial band, or more than 2 MHz from the requested one, i.e., a different channel): then the requested
	 * one remains. A combined DVB-T2/C tuner can report frequency in a raw unit (2068836 for 482 MHz, even negative after
	 * an auto-search), and tuning to it catches nothing. Without requested frequency (0), the reported one remains, if possible. */
	inline unsigned int frecventaSalvata(unsigned int ceruta, long spusa)
	{
		if (spusa < 47000000L || spusa > 862000000L)
			return ceruta;
		unsigned int s = (unsigned int)spusa;
		if (ceruta == 0)
			return s;
		return (s > ceruta ? s - ceruta : ceruta - s) > 2000000 ? ceruta : s;
	}

	/* frequency (Hz) from tuner data (getTransponderData without original, read by search and foreign skin bars with "tuner"
	 * source): same rule as for saving, so that tuner data reports what was saved, not the raw value of a combined tuner
	 * (2068836 for channel 22, i.e., 2 MHz). Driver value is unsigned (__u32): over 862 MHz it is impossible from the
	 * start, so it no longer goes through long (it would come out negative on 32 bits). */
	inline unsigned int frecventaTunerului(unsigned int acordata, unsigned int spusa)
	{
		return spusa > 862000000U ? acordata : frecventaSalvata(acordata, (long)spusa);
	}

	/* T2 descriptor (EN 300 468, 6.4.6.3) -> values in structure */
	inline int latimeDinDescriptorT2(int cod)
	{
		switch (cod)
		{
		case 0: return BW_8;
		case 1: return BW_7;
		case 2: return BW_6;
		case 3: return BW_5;
		case 4: return BW_10;
		case 5: return BW_1_712;
		default: return BW_AUTO;
		}
	}

	inline int gardaDinDescriptorT2(int cod)
	{
		static const int tabel[] = { 0, 1, 2, 3, 5, 6, 7 };   /* 1/32 1/16 1/8 1/4 1/128 19/128 19/256 */
		return (cod >= 0 && cod <= 6) ? tabel[cod] : GI_AUTO;
	}

	inline int modDinDescriptorT2(int cod)
	{
		static const int tabel[] = { 0, 1, 3, 4, 5, 6 };      /* 2k 8k 4k 1k 16k 32k */
		return (cod >= 0 && cod <= 5) ? tabel[cod] : TM_AUTO;
	}
}

#endif
