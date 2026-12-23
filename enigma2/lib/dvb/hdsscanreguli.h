/*
 * Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 *
 * hdsscanreguli.h: rules for standard search that depend on symbol rate (narrow carriers, e.g., in C-band in America)
 * and what the driver says after capture. Pure functions only, no enigma2, so they can test themselves on PC.
 * Used by frontend.cpp (capture) and scan.cpp (tables, merging two entries, TSID/ONID collision).
 *
 * Units: frequencies in kHz, rates in symbols per second (as in eDVBFrontendParametersSatellite), times in ms.
 *
 * Written from scratch for the HD Satelit image.
 */

#ifndef __lib_dvb_hdsscanreguli_h
#define __lib_dvb_hdsscanreguli_h

namespace hdsscanreguli
{

/* ---------------------------------------------------------------------------------------------------------------------
 * Lock (frontend.cpp): frequency read from driver after lock, versus requested (both intermediate frequency, in
 * kHz). A "far" lock is a neighbor carrier or the previous transponder: its tables would enter the list under the requested
 * parameters. Threshold: at least DEPARTE_MIN_KHZ, and for high rates twice the rate (in kHz), as occupied by the
 * carrier with its edges; a converter drift (a few MHz) remains well below the threshold. Unknown:
 * driver does not provide reading (0, error) or provides it outside the tuner intermediate band (BANDA_L_MIN_KHZ ..
 * BANDA_L_MAX_KHZ): in Hz, in MHz, or satellite frequency (e.g., 3700-4200 MHz in C-band); same when the requested
 * one is not in band (converter without standard intermediate frequency). Then nothing is decided.
 * ------------------------------------------------------------------------------------------------------------------- */
enum { DEPARTE_MIN_KHZ = 20000, BANDA_L_MIN_KHZ = 900000, BANDA_L_MAX_KHZ = 2200000 };
enum Prindere { PRINDERE_NECUNOSCUTA = 0, PRINDERE_APROAPE = 1, PRINDERE_DEPARTE = 2 };

inline long pragDeparteKhz(long rata_sym)
{
	long dublu = rata_sym > 0 ? 2 * (rata_sym / 1000) : 0;
	return dublu > DEPARTE_MIN_KHZ ? dublu : (long)DEPARTE_MIN_KHZ;
}

inline long abatere(long a, long b)
{
	return a > b ? a - b : b - a;
}

inline int prindere(long ceruta_khz, long citita_khz, long rata_sym)
{
	if (ceruta_khz < BANDA_L_MIN_KHZ || ceruta_khz > BANDA_L_MAX_KHZ)
		return PRINDERE_NECUNOSCUTA;
	if (citita_khz < BANDA_L_MIN_KHZ || citita_khz > BANDA_L_MAX_KHZ)
		return PRINDERE_NECUNOSCUTA;
	return abatere(ceruta_khz, citita_khz) > pragDeparteKhz(rata_sym) ? PRINDERE_DEPARTE : PRINDERE_APROAPE;
}

inline const char *textPrindere(int p)
{
	return p == PRINDERE_DEPARTE ? "departe" : p == PRINDERE_APROAPE ? "aproape" : "necunoscuta";
}

/* The "far = lost" decision is enabled only for measured drivers: list of names from the startup file (one name
   per line, as the driver says in FE_GET_INFO; "*" = all, only for tests: an unmeasured driver may report
   frequency differently than the rule thinks). Without file or driver name: log only. content = file text
   (NULL = missing file), name = driver name. */
inline bool driverInLista(const char *continut, const char *nume)
{
	if (!continut || !nume || !*nume)
		return false;
	const char *p = continut;
	while (*p)
	{
		while (*p == ' ' || *p == '\t' || *p == '\r' || *p == '\n')
			++p;
		const char *inceput = p;
		while (*p && *p != '\r' && *p != '\n')
			++p;
		const char *sfarsit = p;
		while (sfarsit > inceput && (sfarsit[-1] == ' ' || sfarsit[-1] == '\t'))
			--sfarsit;
		long n = (long)(sfarsit - inceput);
		if (n == 1 && *inceput == '*')
			return true;
		if (n > 0 && *inceput != '#')
		{
			long i = 0;
			while (i < n && nume[i] && nume[i] == inceput[i])
				++i;
			if (i == n && !nume[i])
				return true;
		}
	}
	return false;
}

/* ---------------------------------------------------------------------------------------------------------------------
 * Position from NIT (scan.cpp): satellite descriptor (0x43) of an entry, versus tuned satellite (both as in enigma2: 192 =
 * 19.2E, 3550 = 5.0V). Below 0.5 degrees it is the same satellite (tuned position is taken). The tuned network NIT (0x40)
 * receives a correction, as before: wrong east/west flag (mirrored position relative to the 0 meridian). Other networks' NIT
 * (0x41) does not: there, entries actually describe other satellites, and mirrored pairs are real satellites (4.8E and 5.0V,
 * 7.0E and 7.0V); with the correction, their transponders would have come on the tuned satellite. Anything else: different
 * satellite, entry is discarded.
 * ------------------------------------------------------------------------------------------------------------------- */
enum { POZITIE_ALT_SATELIT = 0, POZITIE_ACEEASI = 1, POZITIE_EST_VEST = 2 };

inline int pozitieDinNit(int acordata, int din_nit, bool alta_retea)
{
	if (abatere(acordata, din_nit) < 5)
		return POZITIE_ACEEASI;
	if (alta_retea)
		return POZITIE_ALT_SATELIT;
	return abatere(abatere(3600, acordata), din_nit) < 5 ? POZITIE_EST_VEST : POZITIE_ALT_SATELIT;
}

/* ---------------------------------------------------------------------------------------------------------------------
 * Tables (scan.cpp): at low rates the stream has few bytes per second, and narrow carrier broadcasters repeat PAT and
 * PMT rarely; the fixed 4s ceiling lost them and the transponder came out empty. Below 1 MS/s the ceiling triples, from
 * 1 to 4 MS/s it doubles; over 4 MS/s it remains as it was. Rate 0 (unknown, cable, terrestrial): unchanged.
 * ------------------------------------------------------------------------------------------------------------------- */
inline int factorTabele(long rata_sym)
{
	if (rata_sym <= 0)
		return 1;
	if (rata_sym < 1000000)
		return 3;
	if (rata_sym < 4000000)
		return 2;
	return 1;
}

inline int timpTabel(int baza_ms, long rata_sym)
{
	return baza_ms * factorTabele(rata_sym);
}

/* ---------------------------------------------------------------------------------------------------------------------
 * Merging two satellite entries (scan.cpp, sameChannel): until now any two entries at under 4 MHz (frequency plus rate
 * difference) were the same, so a second narrow carrier near a locked one was not searched. Two different carriers
 * cannot be closer than about their width; the merge window is 2/3 of the smaller rate (in kHz), between FEREASTRA_MIN_KHZ
 * and FEREASTRA_MAX_KHZ. At 6 MS/s and above it remains 4 MHz, as before. A 0 rate (unknown): 4 MHz. Applies only
 * to the frequency term; the rate difference and the rest of the comparison remain those of calculateDifference.
 * ------------------------------------------------------------------------------------------------------------------- */
enum { FEREASTRA_MIN_KHZ = 500, FEREASTRA_MAX_KHZ = 4000 };

inline long fereastraUnireKhz(long rata1_sym, long rata2_sym)
{
	long rata = rata1_sym < rata2_sym ? rata1_sym : rata2_sym;
	if (rata <= 0)
		return FEREASTRA_MAX_KHZ;
	long f = (rata / 1000) * 2 / 3;
	if (f < FEREASTRA_MIN_KHZ)
		return FEREASTRA_MIN_KHZ;
	if (f > FEREASTRA_MAX_KHZ)
		return FEREASTRA_MAX_KHZ;
	return f;
}

/* NIT9 (24.11.2026): rate and frequency are judged each with its own measure. calculateDifference adds frequency deviation (kHz)
   with rate deviation (symbols/s), so 29900 vs 30000 kS/s (100000) never came out as the same entry, although it is the
   same carrier (on 13E, 12673 V: DVB-S2 30000 list, NIT of another DVB-S 29900 network). Now: same position, polarization,
   stream (the large part of the difference, from DIFERENTA_ALTA_INTRARE upwards, remains calculateDifference's), frequencies
   in the smaller rate window and rates at most MARJA_RATA_PROMILE per thousand of the largest (at least MARJA_RATA_MIN_SYM,
   like the old threshold, so narrow carriers do not merge easier than before; a 0 rate merges only with 0). 27500
   vs 30000 (8%) remain different entries (old variants have their own rule, hdsAltaVarianta). OE-Alliance: sum under 2000
   on DVB-S (scan.cpp, offset), so it doesn't merge 29900 with 30000 either. */
enum { DIFERENTA_ALTA_INTRARE = 1 << 26, MARJA_RATA_PROMILE = 20, MARJA_RATA_MIN_SYM = 4000 };

inline bool aceeasiRata(long rata1_sym, long rata2_sym)
{
	long mare = rata1_sym > rata2_sym ? rata1_sym : rata2_sym;
	long marja = mare / 1000 * MARJA_RATA_PROMILE;
	if (marja < MARJA_RATA_MIN_SYM)
		marja = MARJA_RATA_MIN_SYM;
	return abatere(rata1_sym, rata2_sym) <= marja;
}

/* same satellite entry: nothing different except frequency and rate (diferenta_veche under DIFERENTA_ALTA_INTRARE),
   frequencies in the smaller rate window and rates in the margin */
inline bool aceeasiIntrare(int diferenta_veche, long frecventa1_khz, long frecventa2_khz, long rata1_sym, long rata2_sym)
{
	if (diferenta_veche < 0 || diferenta_veche >= DIFERENTA_ALTA_INTRARE)
		return false;
	return abatere(frecventa1_khz, frecventa2_khz) < fereastraUnireKhz(rata1_sym, rata2_sym) &&
		aceeasiRata(rata1_sym, rata2_sym);
}

/* NIT9: parameters written in the list for a captured transponder that came ONLY from another network's NIT. NIT other
   describes the other network's transponders from hearsay (on 13E: 12673 V DVB-S QPSK 29900, when its own network, read on
   it, says DVB-S2 8PSK 30000). First the own descriptor from the current NIT read on that transponder (same
   polarization, frequency in window), then what the list had, then (new transponder) parameters from NIT other. */
enum { PARAMETRI_DIN_NIT_ALT = 0, PARAMETRI_DIN_NIT_PROPRIU = 1, PARAMETRI_DIN_LISTA = 2 };

inline int parametriPentruNitAlt(bool are_nit_propriu, bool nit_propriu_potrivit, bool in_lista)
{
	if (are_nit_propriu && nit_propriu_potrivit)
		return PARAMETRI_DIN_NIT_PROPRIU;
	if (in_lista)
		return PARAMETRI_DIN_LISTA;
	return PARAMETRI_DIN_NIT_ALT;
}

/* An initial blind tune can be DVB-S Auto, even if current NIT announces S2. Own
   parameters are valid for any origin; list reserve remains only for NIT other. */
inline int parametriPentruScanare(bool din_nit_alt, bool are_nit_propriu, bool potrivit, bool in_lista)
{
	return parametriPentruNitAlt(are_nit_propriu, potrivit, din_nit_alt && in_lista);
}

/* APK2112A: the NIT satellite descriptor has two modulation bits (auto, QPSK, 8PSK, 16QAM), so a 16/32APSK carrier can only
   come as auto or 16QAM. The modulation already known (from the list or from the lock) then stays. Values of
   eDVBFrontendParametersSatellite::Modulation_*. */
inline bool pastreazaApsk(bool stiut_s2, int modulatie_stiuta, bool nit_s2, int modulatie_nit)
{
	return stiut_s2 && nit_s2 && (modulatie_stiuta == 4 || modulatie_stiuta == 5) &&
		(modulatie_nit == 0 || modulatie_nit == 3);
}

/* ---------------------------------------------------------------------------------------------------------------------
 * TSID/ONID collision (scan.cpp): on some satellites (e.g., 55.6W in C-band) the same TSID and ONID reside on multiple
 * transponders. With valid ONID the namespace has no frequency, so the second transponder overwrote the first in the
 * list. Two transponders locked with the same (namespace, TSID, ONID) are two different transponders when they are
 * on different polarizations or further apart than the same carrier can be: at least COLIZIUNE_MIN_KHZ and at least the
 * higher rate (in kHz). Closer is the same carrier locked twice: on 13E the CANAL+ network announces TSID 11100 at 10722.9,
 * 10727 and 10728 (rates 29900-30000); with a fixed 2 MHz threshold, two of them locked on the same carrier would
 * have split into two transponders with the same channels.
 * ------------------------------------------------------------------------------------------------------------------- */
enum { COLIZIUNE_MIN_KHZ = 2000 };

inline long pragColiziuneKhz(long rata1_sym, long rata2_sym)
{
	long rata = (rata1_sym > rata2_sym ? rata1_sym : rata2_sym) / 1000;
	return rata > COLIZIUNE_MIN_KHZ ? rata : (long)COLIZIUNE_MIN_KHZ;
}

inline bool transpondereDiferite(long frecventa1_khz, int polarizare1, long rata1_sym, long frecventa2_khz, int polarizare2,
	long rata2_sym)
{
	return polarizare1 != polarizare2 ||
		abatere(frecventa1_khz, frecventa2_khz) > pragColiziuneKhz(rata1_sym, rata2_sym);
}

/* a transponder already known under a (namespace, TSID, ONID): in the current search or in the channel list */
struct Vazut
{
	bool exista;
	long frecventa;
	int polarizare;
	long rata;
};

inline Vazut vazut(long frecventa_khz, int polarizare, long rata_sym)
{
	Vazut v;
	v.exista = true;
	v.frecventa = frecventa_khz;
	v.polarizare = polarizare;
	v.rata = rata_sym;
	return v;
}

inline Vazut nevazut()
{
	Vazut v;
	v.exista = false;
	v.frecventa = 0;
	v.polarizare = 0;
	v.rata = 0;
	return v;
}

inline bool diferite(const Vazut &a, const Vazut &b)
{
	return transpondereDiferite(a.frecventa, a.polarizare, a.rata, b.frecventa, b.polarizare, b.rata);
}

/* Same measure for splitting and finding the transponder from the list: narrow carriers already split at
   less than 2 MHz must be recognized in the next search as well, in any order. */
inline bool purtatoareSeparate(const Vazut &a, const Vazut &b)
{
	long fereastra = fereastraUnireKhz(a.rata, b.rata);
	return diferite(a, b) || (fereastra < FEREASTRA_MAX_KHZ && abatere(a.frecventa, b.frecventa) >= fereastra);
}

/* The captured transponder (frequency, polarization) has valid ONID, so namespace without frequency (ns_orb). It receives
   the namespace with frequency (ns_frecventa) only at a true collision:
   - in the current search (ns_orb, TSID, ONID) it already belongs to another transponder (different according to transpondereDiferite)
     with different content in the SDT (services, name); the same content is the same stream captured from two inputs (neighboring
     carrier, wrong polarization, the same program on two beams) and remains merged, as before. For narrow carriers (merge window
     below 4 MHz, rates below 6 MS/s), with different content it happens that the frequencies are above the window: two 1 MS/s
     carriers at 1 MHz are two transponders; at high rates the above threshold remains (an SDT changed between two reads of the
     same carrier separates nothing in Europe);
   - channel list already has the pair split by a previous search: (ns_frecventa, TSID, ONID) for this transponder
     AND (ns_orb, TSID, ONID) at another transponder.
   Otherwise it remains ns_orb, exactly as before: a transponder moved to another frequency (same TSID and ONID, old
   frequency dead) keeps its channels, bouquets, and timers. */
inline bool namespaceCuFrecventa(Vazut acum, Vazut in_cautare, bool acelasi_continut, Vazut lista_orb,
	bool lista_are_ns_frecventa)
{
	if (!acum.exista)
		return false;
	if (in_cautare.exista && !acelasi_continut && purtatoareSeparate(acum, in_cautare))
		return true;
	if (lista_are_ns_frecventa && lista_orb.exista && purtatoareSeparate(acum, lista_orb))
		return true;
	return false;
}

/* At the end of the search, in a collision group (the one locked first has ns_orb, the others ns_frecventa): ns_orb keeps
   the transponder that the list already has under (ns_orb, TSID, ONID), so that the user's bouquets show everything they
   showed, regardless of the search order. Returns the index from the group that should have ns_orb (0 = the one locked first,
   unchanged). Without an entry in the list or without any transponder of the group near it: 0. */
inline int pastratorNamespace(const Vazut *grup, int n, Vazut lista_orb)
{
	if (!lista_orb.exista || n <= 0)
		return 0;
	int ales = 0;
	long distanta = -1;
	for (int i = 0; i < n; ++i)
		if (grup[i].exista && !purtatoareSeparate(grup[i], lista_orb))
		{
			long d = abatere(grup[i].frecventa, lista_orb.frecventa);
			if (distanta < 0 || d < distanta)
			{
				ales = i;
				distanta = d;
			}
		}
	return ales;
}

}

#endif
