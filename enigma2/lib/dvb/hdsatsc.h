/*
 * Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 *
 * hdsatsc.h: tunerele ATSC (America de Nord, Coreea de Sud): 8VSB prin antena si QAM pe cablul american (anexa B), pe
 * stickurile USB (Hauppauge WinTV-HVR-950Q: au0828 + au8522 + XC5000; 955Q: cx231xx + LGDT3306A + Si2157 si altele).
 * Numai functii pure, fara enigma2, ca sa se probeze singure, pe PC (receptor/imagine-hdsatelit/teste/test_ats0312a_*).
 *
 * Forma datelor e cea din listele OE-Alliance, ca listele aduse din alte receptoare si editoarele de canale sa mearga:
 *   modulatia   0 Auto, 1 16QAM, 2 32QAM, 3 64QAM, 4 128QAM, 5 256QAM, 6 8VSB, 7 16VSB (in eDVBFrontendParametersATSC,
 *               in lamedb si in atsc.xml; comentariul din capul atsc.xml, "7 = 8_VSB", e numerotarea nucleului, nu a listei:
 *               valorile listei sunt 6 = 8VSB si 5 = 256QAM);
 *   sistemul    0 ATSC (SYS_ATSC), 1 cablul american (SYS_DVBC_ANNEX_B); lipsa sau necunoscut: dupa modulatie (QAM =
 *               cablu, VSB sau Auto = ATSC), fiindca atsc.xml nu are atributul;
 *   inversarea  0 oprita, 1 pornita, 2 Auto;
 *   frecventa   in Hz (57000000 = canalul 2), ca la terestru;
 *   randul `a` din lamedb: frecventa:inversare:modulatie:steaguri:sistem;
 *   spatiul de nume: 0xEEEE0000 (ATSC) sau 0xFFFF0000 (anexa B), cu MHz-ii jos cand ONID-ul nu e bun (ATSC n-are ONID).
 * HDS_ATSC_TOATE (0xDDDD0000) nu e niciodata spatiul unui canal: e numai semnul "toate canalele ATSC" dat lui
 * eDVBDB::removeServices / removeFlags. 0xEEEE0000 si 0xFFFF0000 raman ale terestrului si cablului (o cautare DVB-T cu
 * stergere nu atinge canalele ATSC, chiar daca spatiul lor incepe la fel).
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
		/* numerele din linux/dvb/frontend.h (fe_modulation, fe_delivery_system, fe_spectral_inversion), scrise aici ca
		   functiile sa se probeze si fara antetele nucleului */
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

	/* sistemul dupa modulatie, cand lista nu-l spune */
	inline int sistemDinModulatie(int m)
	{
		return esteQam(m) ? SISTEM_ANEXA_B : SISTEM_ATSC;
	}

	/* sistemul pastrat cand e unul stiut; altfel dupa modulatie */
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

	/* DTV_MODULATION. Driverele stickurilor (au8522, LGDT3306A) primesc numai VSB_8, QAM_64 si QAM_256 si nu spun cand
	   refuza altceva (acordarea pare reusita, dar nu prinde nimic): Auto devine modulatia obisnuita a sistemului, 8VSB
	   prin antena si 256QAM pe cablul american; restul trece neschimbat (alte drivere le pot sti) */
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

	/* modulatia spusa de driver (FE_GET_FRONTEND, u.vsb.modulation) inapoi in forma listei */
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

	/* hash-ul transponderului (eDVBFrontendParameters::getHash), din care se face spatiul de nume la cautare */
	inline unsigned long hash(int sistem, int modulatie, unsigned int frecventa_hz)
	{
		unsigned long h = sistemNormalizat(sistem, modulatie) == SISTEM_ANEXA_B ? SPATIU_ANEXA_B : SPATIU_ATSC;
		return h | ((frecventa_hz / 1000000) & 0xFFFF);
	}

	/* diferenta dintre doua transpondere ATSC (calculateDifference): alt sistem sau, cu `exact`, alta modulatie stiuta
	   la amandoua = foarte departe; altfel distanta in kHz (la terestru tot asa: Hz / 1000) */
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

	/* randul `a` din lamedb, fara "\ta ": frecventa:inversare:modulatie:steaguri:sistem; campurile care lipsesc iau
	   valorile implicite (Auto, Auto, 0, dupa modulatie) */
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

	/* canalele de emisie din America de Nord (6 MHz), frecventa centrala in Hz: 2-6 VHF jos (canalul 5 la 79 MHz, dupa
	   golul de 72-76 MHz), 7-13 VHF sus, 14-69 UHF (FCC 47 CFR 73.603); 0 = nu e canal */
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

	/* canalul de emisie al unei frecvente (cel mai apropiat, la cel mult 1 MHz de centru); 0 = niciunul */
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

	/* calitatea semnalului: au8522 si LGDT3306A dau FE_READ_SNR in zecimi de dB; enigma2 tine sutimi. Plafonul (100 %) e
	   cel mai bun raport pe care il poate spune tabela driverului au8522 pentru modulatia acordata: 27 dB la 8VSB, 29 dB la
	   64QAM, 40 dB la 256QAM; altfel 42 dB, ca la cablu. Auto se socoteste cu modulatia trimisa driverului (modulatieNucleu:
	   8VSB prin antena, 256QAM pe cablu) */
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
