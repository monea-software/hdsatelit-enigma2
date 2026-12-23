/*
 * Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 *
 * hdsatsc.h: ATSC tuners (North America, South Korea): over-the-air 8VSB and American cable QAM (Annex B) on USB dongles
 * (Hauppauge WinTV-HVR-950Q: au0828 + au8522 + XC5000; 955Q: cx231xx + LGDT3306A + Si2157 and others). Pure functions
 * only, no enigma2 dependencies, for standalone PC testing (receptor/imagine-hdsatelit/teste/test_ats0312a_*).
 *
 * The data format is the one from OE-Alliance lists, so channel editors and lists imported from other receivers will work:
 *   modulation 0 Auto, 1 16QAM, 2 32QAM, 3 64QAM, 4 128QAM, 5 256QAM, 6 8VSB, 7 16VSB (in eDVBFrontendParametersATSC, in
 *               lamedb and in atsc.xml; the comment at the beginning of atsc.xml, "7 = 8_VSB", is the kernel numbering, not the
 *               list one: the list values are 6 = 8VSB and 5 =
 *   256QAM); system 0 ATSC (SYS_ATSC), 1 US Cable (SYS_DVBC_ANNEX_B); missing or unknown: derived from modulation (QAM =
 *               cable, VSB or Auto = ATSC), because atsc.xml lacks this attribute;
 *   inversion 0 Off, 1 On, 2 Auto; frequency
 *   in Hz (57000000 = channel 2), as on terrestrial; lamedb `a`
 *   line: frequency:inversion:modulation:flags:system; namespace: 0xEEEE0000
 *   (ATSC) or 0xFFFF0000 (Annex B), with MHz low when the ONID is invalid (ATSC has no ONID). HDS_ATSC_TOATE (0xDDDD0000)
 * is never a channel namespace: it is merely the "all ATSC channels" marker passed to eDVBDB::removeServices /
 * removeFlags. 0xEEEE0000 and 0xFFFF0000 remain assigned to terrestrial and cable (a DVB-T scan with erase will not touch
 * ATSC channels, even if their namespace starts with the same prefix).
 */

#ifndef __lib_dvb_hdsatsc_h
#define __lib_dvb_hdsatsc_h

#include <stdio.h>
#include <stddef.h>

namespace hdsatsc
{
	enum
	{
		MOD_AUTO = 0, MOD_QAM16 = 1, MOD_QAM32 = 2, MOD_QAM64 = 3, MOD_QAM128 = 4, MOD_QAM256 = 5,
		MOD_VSB8 = 6, MOD_VSB16 = 7,
		SISTEM_ATSC = 0, SISTEM_ANEXA_B = 1,
		INV_OFF = 0, INV_ON = 1, INV_AUTO = 2,
		/* values from linux/dvb/frontend.h (fe_modulation, fe_delivery_system, fe_spectral_inversion), declared here so
		   functions can also be tested without kernel headers */
		NUCLEU_QAM16 = 1, NUCLEU_QAM32 = 2, NUCLEU_QAM64 = 3, NUCLEU_QAM128 = 4, NUCLEU_QAM256 = 5, NUCLEU_QAM_AUTO = 6,
		NUCLEU_VSB8 = 7, NUCLEU_VSB16 = 8,
		NUCLEU_SYS_ANEXA_B = 2, NUCLEU_SYS_ATSC = 11,
		NUCLEU_INV_OFF = 0, NUCLEU_INV_ON = 1, NUCLEU_INV_AUTO = 2,
		/* FE_GET_INFO: fe_type FE_ATSC */
		NUCLEU_FE_ATSC = 3,
	};
	static const unsigned int SPATIU_ATSC = 0xEEEE0000u;
	static const unsigned int SPATIU_ANEXA_B = 0xFFFF0000u;
	static const unsigned int HDS_ATSC_TOATE = 0xDDDD0000u;

	inline int modulatieNormalizata(int m)
	{
		return (m >= MOD_AUTO && m <= MOD_VSB16) ? m : MOD_AUTO;
	}

	inline bool esteQam(int m)
	{
		return m >= MOD_QAM16 && m <= MOD_QAM256;
	}

	/* determine system from modulation when not specified by the list */
	inline int sistemDinModulatie(int m)
	{
		return esteQam(m) ? SISTEM_ANEXA_B : SISTEM_ATSC;
	}

	/* system preserved when recognized; otherwise derived from modulation */
	inline int sistemNormalizat(int sistem, int modulatie)
	{
		if (sistem == SISTEM_ATSC || sistem == SISTEM_ANEXA_B)
			return sistem;
		return sistemDinModulatie(modulatieNormalizata(modulatie));
	}

	inline int inversareNormalizata(int inv)
	{
		return (inv == INV_OFF || inv == INV_ON) ? inv : INV_AUTO;
	}

	/* DTV_MODULATION. USB stick drivers (au8522, LGDT3306A) only accept VSB_8, QAM_64, and QAM_256 and fail silently on other values
	   (tuning appears to succeed, but locks nothing): Auto resolves to the system's default modulation, 8VSB for terrestrial and
	   256QAM for US cable; remaining values pass through untouched (other drivers might support them) */
	inline int modulatieNucleu(int m, int sistem)
	{
		switch (m)
		{
		case MOD_QAM16: return NUCLEU_QAM16;
		case MOD_QAM32: return NUCLEU_QAM32;
		case MOD_QAM64: return NUCLEU_QAM64;
		case MOD_QAM128: return NUCLEU_QAM128;
		case MOD_QAM256: return NUCLEU_QAM256;
		case MOD_VSB8: return NUCLEU_VSB8;
		case MOD_VSB16: return NUCLEU_VSB16;
		default: return sistemNormalizat(sistem, MOD_AUTO) == SISTEM_ANEXA_B ? NUCLEU_QAM256 : NUCLEU_VSB8;
		}
	}

	/* convert modulation reported by the driver (FE_GET_FRONTEND, u.vsb.modulation) back into list format */
	inline int modulatieDinNucleu(int k)
	{
		switch (k)
		{
		case NUCLEU_QAM16: return MOD_QAM16;
		case NUCLEU_QAM32: return MOD_QAM32;
		case NUCLEU_QAM64: return MOD_QAM64;
		case NUCLEU_QAM128: return MOD_QAM128;
		case NUCLEU_QAM256: return MOD_QAM256;
		case NUCLEU_VSB8: return MOD_VSB8;
		case NUCLEU_VSB16: return MOD_VSB16;
		default: return MOD_AUTO;
		}
	}

	/* DTV_DELIVERY_SYSTEM */
	inline int sistemNucleu(int sistem, int modulatie)
	{
		return sistemNormalizat(sistem, modulatie) == SISTEM_ANEXA_B ? NUCLEU_SYS_ANEXA_B : NUCLEU_SYS_ATSC;
	}

	/* DTV_INVERSION */
	inline int inversareNucleu(int inv)
	{
		switch (inversareNormalizata(inv))
		{
		case INV_OFF: return NUCLEU_INV_OFF;
		case INV_ON: return NUCLEU_INV_ON;
		default: return NUCLEU_INV_AUTO;
		}
	}

	/* transponder hash (eDVBFrontendParameters::getHash), used to build the namespace during a scan */
	inline unsigned long hash(int sistem, int modulatie, unsigned int frecventa_hz)
	{
		unsigned long h = sistemNormalizat(sistem, modulatie) == SISTEM_ANEXA_B ? SPATIU_ANEXA_B : SPATIU_ATSC;
		return h | ((frecventa_hz / 1000000) & 0xFFFF);
	}

	/* difference between two ATSC transponders (calculateDifference): different delivery system or, with `exact`, different known
	   modulation on both = very far; otherwise distance in kHz (same as terrestrial: Hz / 1000) */
	inline int diferenta(int sistem_a, int mod_a, unsigned int f_a, int sistem_b, int mod_b, unsigned int f_b, bool exact)
	{
		if (sistemNormalizat(sistem_a, mod_a) != sistemNormalizat(sistem_b, mod_b))
			return 1 << 29;
		int ma = modulatieNormalizata(mod_a), mb = modulatieNormalizata(mod_b);
		if (exact && ma != mb && ma != MOD_AUTO && mb != MOD_AUTO)
			return 1 << 28;
		long d = (long)f_a - (long)f_b;
		if (d < 0)
			d = -d;
		return (int)(d / 1000);
	}

	struct LinieAtsc
	{
		unsigned int frequency;
		int inversion, modulation, flags, system;
	};

	/* lamedb `a` line, excluding "\ta ": frequency:inversion:modulation:flags:system; missing fields fall back to default
	   values (Auto, Auto, 0, derived from modulation) */
	inline void citesteLinieAtsc(const char *text, LinieAtsc &l)
	{
		int frecventa = 0, inversare = INV_AUTO, modulatie = MOD_AUTO, steaguri = 0, sistem = -1;
		if (text)
			sscanf(text, "%d:%d:%d:%d:%d", &frecventa, &inversare, &modulatie, &steaguri, &sistem);
		l.frequency = frecventa > 0 ? (unsigned int)frecventa : 0;
		l.inversion = inversareNormalizata(inversare);
		l.modulation = modulatieNormalizata(modulatie);
		l.flags = steaguri;
		l.system = sistemNormalizat(sistem, l.modulation);
	}

	inline int scrieLinieAtsc(char *buf, size_t n, const LinieAtsc &l)
	{
		return snprintf(buf, n, "%u:%d:%d:%d:%d", l.frequency, inversareNormalizata(l.inversion),
			modulatieNormalizata(l.modulation), l.flags, sistemNormalizat(l.system, l.modulation));
	}

	/* North American broadcast channels (6 MHz), center frequency in Hz: 2-6 low VHF (channel 5 at 79 MHz, after the 72-76
	   MHz gap), 7-13 high VHF, 14-69 UHF (FCC 47 CFR 73.603); 0 = not a valid channel */
	inline unsigned int frecventaCanal(int canal)
	{
		if (canal >= 2 && canal <= 4)
			return 57000000u + (unsigned int)(canal - 2) * 6000000u;
		if (canal >= 5 && canal <= 6)
			return 79000000u + (unsigned int)(canal - 5) * 6000000u;
		if (canal >= 7 && canal <= 13)
			return 177000000u + (unsigned int)(canal - 7) * 6000000u;
		if (canal >= 14 && canal <= 69)
			return 473000000u + (unsigned int)(canal - 14) * 6000000u;
		return 0;
	}

	/* broadcast channel for a given frequency (closest match, within at most 1 MHz of center); 0 = none */
	inline int canalDinFrecventa(unsigned int hz)
	{
		for (int c = 2; c <= 69; ++c)
		{
			unsigned int f = frecventaCanal(c);
			unsigned int d = hz > f ? hz - f : f - hz;
			if (d <= 1000000u)
				return c;
		}
		return 0;
	}

	/* signal quality: au8522 and LGDT3306A report FE_READ_SNR in tenths of a dB; enigma2 uses hundredths. The ceiling (100%)
	   is the highest ratio the au8522 driver table can report for the tuned modulation: 27 dB for 8VSB, 29 dB for 64QAM, 40 dB
	   for 256QAM; otherwise 42 dB, same as cable. Auto is computed using the modulation sent to the driver (modulatieNucleu: 8VSB
	   for terrestrial, 256QAM for cable) */
	inline int sutimiDinSnr(unsigned int snr_zecimi)
	{
		return (int)snr_zecimi * 10;
	}

	inline int plafonCalitate(int modulatie, int sistem)
	{
		switch (modulatieDinNucleu(modulatieNucleu(modulatie, sistem)))
		{
		case MOD_VSB8:
		case MOD_VSB16: return 2700;
		case MOD_QAM64: return 2900;
		case MOD_QAM256: return 4000;
		default: return 4200;
		}
	}
}

#endif
