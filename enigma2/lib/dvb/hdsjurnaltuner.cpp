/*
 * Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 *
 * hdsjurnaltuner.cpp: tuner log (see hdsjurnaltuner.h). Written from scratch. Everything here runs on the main
 * thread (frontend.cpp), and disk writing is done by the thread in lib/base/hdsjurnal.cpp.
 */

#include <lib/dvb/hdsjurnaltuner.h>

#include <lib/dvb/idvb.h>
#include <lib/dvb/hdsatsc.h>

#include <stdio.h>
#include <string.h>

namespace hdsjtuner
{

static const char *const COMPONENTA = "tuner";
enum { FRANA_REACORDARE_MS = 30000, FRANA_PIERDUT_MS = 30000, SLOTURI = 16 };

/* the types below have the same values as iDVBFrontend (idvb.h); copied so the file compiles without idvb.h */
enum { FE_SAT = 0, FE_CABLU = 1, FE_TERESTRU = 2 };
enum { V_OFF = 0, V_13 = 1, V_18 = 2, V_13_5 = 3, V_18_5 = 4 };

Stare::Stare()
	: pornit_ms(0), reacordare(0), prins_o_data(0), frana_reacordare(FRANA_REACORDARE_MS),
	frana_pierdut(FRANA_PIERDUT_MS)
{
	parametri[0] = lnb[0] = frecventa[0] = 0;
}

static char litera(int slot)
{
	return (slot >= 0 && slot < 26) ? (char)('A' + slot) : '?';
}

static void adauga(char *buf, size_t n, const char *text)
{
	size_t l = strlen(buf);
	if (l + 1 >= n)
		return;
	snprintf(buf + l, n - l, "%s%s", l ? " " : "", text);
}

/* ------------------------------------------------------------------ detection */

static unsigned int s_deschise = 0;  /* slot bit: detection row written */

void deschis(int slot, int dvbid, const char *nume, int tipuri, int multistream, int api)
{
	if (slot < 0 || slot >= SLOTURI || (s_deschise & (1u << slot)))
		return;
	s_deschise |= 1u << slot;
	/* driver name (dvb_frontend_info.name, char[128]): at most 63 characters, without reading beyond */
	char n[64] = "?";
	if (nume)
	{
		size_t k = 0;
		for (; k < sizeof(n) - 1 && nume[k]; ++k)
			n[k] = nume[k];
		n[k] = 0;
	}
	char sisteme[64] = "";
	if (tipuri & (1 << FE_SAT))
		adauga(sisteme, sizeof(sisteme), "DVB-S/S2");
	if (tipuri & (1 << FE_CABLU))
		adauga(sisteme, sizeof(sisteme), "DVB-C");
	if (tipuri & (1 << FE_TERESTRU))
		adauga(sisteme, sizeof(sisteme), "DVB-T/T2");
	if (tipuri & (1 << iDVBFrontend::feATSC))
		adauga(sisteme, sizeof(sisteme), "ATSC");
	char ver[24] = "";  /* DTV_API_VERSION is read only for satellite tuners */
	if (api > 0)
		snprintf(ver, sizeof(ver), " api %d.%d", api >> 8, api & 0xFF);
	hdsjurnal::scrief(COMPONENTA, hdsjurnal::INFO, "detectare", "%c frontend%d \"%s\" sisteme %s%s%s", litera(slot),
		dvbid, n, sisteme[0] ? sisteme : "niciunul", (tipuri & (1 << FE_SAT)) ?
		(multistream ? " multistream da" : " multistream nu") : "", ver);
}

void deschidereCazuta(int slot, int dvbid, int err)
{
	hdsjurnal::scrief(COMPONENTA, hdsjurnal::EROARE, "detectare", "%c frontend%d nu se deschide: %s (errno %d)",
		litera(slot), dvbid, strerror(err), err);
}

/* ------------------------------------------------------------------ parameters */

static const char *fecSat(int f)
{
	static const char *const T[] = { "auto", "1/2", "2/3", "3/4", "5/6", "7/8", "8/9", "3/5", "4/5", "9/10" };
	if (f >= 0 && f < (int)(sizeof(T) / sizeof(T[0])))
		return T[f];
	return f == 15 ? "fara" : "?";
}

static const char *modSat(int m)
{
	/* order of eDVBFrontendParametersSatellite::Modulation_*; until 0.8.1 QAM16 was missing and 16APSK appeared as "?" */
	static const char *const T[] = { "auto", "QPSK", "8PSK", "QAM16", "16APSK", "32APSK" };
	return (m >= 0 && m < (int)(sizeof(T) / sizeof(T[0]))) ? T[m] : "?";
}

static void pozitie(char *buf, size_t n, int orbital)
{
	if (orbital < 0 || orbital > 3600)
		snprintf(buf, n, "?");
	else if (orbital > 1800)
		snprintf(buf, n, "%d.%dW", (3600 - orbital) / 10, (3600 - orbital) % 10);
	else
		snprintf(buf, n, "%d.%dE", orbital / 10, orbital % 10);
}

static void inceput(Stare &s, int reacordare)
{
	s.pornit_ms = hdsjurnal::monotonMs();
	s.reacordare = reacordare;
	s.prins_o_data = 0;
	s.lnb[0] = 0;
	s.frecventa[0] = 0;
}

void textSat(char *buf, size_t n, const eDVBFrontendParametersSatellite &p)
{
	static const char POL[] = { 'H', 'V', 'L', 'R' };
	char poz[16], flux[48] = "";
	pozitie(poz, sizeof(poz), p.orbital_position);
	if (p.is_id >= 0 || p.pls_code > 0)
		snprintf(flux, sizeof(flux), " flux %d pls %d/%d", p.is_id, p.pls_mode, p.pls_code);
	snprintf(buf, n, "%s %s %u %c %u %s %s%s",
		p.system == eDVBFrontendParametersSatellite::System_DVB_S2 ? "DVB-S2" : "DVB-S", modSat(p.modulation),
		p.frequency / 1000, (p.polarisation >= 0 && p.polarisation < 4) ? POL[p.polarisation] : '?', p.symbol_rate / 1000,
		fecSat(p.fec), poz, flux);
}

void textCablu(char *buf, size_t n, const eDVBFrontendParametersCable &p)
{
	static const char *const QAM[] = { "auto", "QAM16", "QAM32", "QAM64", "QAM128", "QAM256" };
	snprintf(buf, n, "DVB-C %u.%03u MHz %u %s", p.frequency / 1000, p.frequency % 1000,
		p.symbol_rate / 1000, (p.modulation >= 0 && p.modulation < 6) ? QAM[p.modulation] : "?");
}

void textTerestru(char *buf, size_t n, const eDVBFrontendParametersTerrestrial &p)
{
	static const char *const LATIME[] = { "8 MHz", "7 MHz", "6 MHz" };
	char latime[24];
	if (p.bandwidth >= 0 && p.bandwidth < 3)
		snprintf(latime, sizeof(latime), "%s", LATIME[p.bandwidth]);
	else
		snprintf(latime, sizeof(latime), "latime %d", p.bandwidth);
	snprintf(buf, n, "DVB-T %u.%03u MHz %s", p.frequency / 1000000, (p.frequency / 1000) % 1000, latime);
}

/* ATS0312A: "ATSC 8VSB 503.000 MHz channel 19" or "QAM annex B 256QAM ..." (lib/dvb/hdsatsc.h) */
void textAtsc(char *buf, size_t n, const eDVBFrontendParametersATSC &p)
{
	static const char *const MOD[] = { "auto", "16QAM", "32QAM", "64QAM", "128QAM", "256QAM", "8VSB", "16VSB" };
	int m = hdsatsc::modulatieNormalizata(p.modulation);
	int canal = hdsatsc::canalDinFrecventa(p.frequency);
	char text_canal[24] = "";
	if (canal)
		snprintf(text_canal, sizeof(text_canal), " canalul %d", canal);
	snprintf(buf, n, "%s %s %u.%03u MHz%s",
		hdsatsc::sistemNormalizat(p.system, m) == hdsatsc::SISTEM_ANEXA_B ? "QAM anexa B" : "ATSC", MOD[m],
		p.frequency / 1000000, (p.frequency / 1000) % 1000, text_canal);
}

void acordareSat(Stare &s, int slot, const eDVBFrontendParametersSatellite &p, int reacordare)
{
	(void)slot;
	inceput(s, reacordare);
	textSat(s.parametri, sizeof(s.parametri), p);
}

void cerereApsk(Stare &s, bool s2x)
{
	const char *text = s2x ? "cerut ca DVB-S2X" : "driver fara DVB-S2X";
	if (!strstr(s.parametri, text))  /* a retune without tune() */
		adauga(s.parametri, sizeof(s.parametri), text);
}

void acordareCablu(Stare &s, int slot, const eDVBFrontendParametersCable &p, int reacordare)
{
	(void)slot;
	inceput(s, reacordare);
	textCablu(s.parametri, sizeof(s.parametri), p);
}

void acordareTerestru(Stare &s, int slot, const eDVBFrontendParametersTerrestrial &p, int reacordare)
{
	(void)slot;
	inceput(s, reacordare);
	textTerestru(s.parametri, sizeof(s.parametri), p);
}

void acordareAtsc(Stare &s, int slot, const eDVBFrontendParametersATSC &p, int reacordare)
{
	(void)slot;
	inceput(s, reacordare);
	textAtsc(s.parametri, sizeof(s.parametri), p);
}

/* ------------------------------------------------------------------ LNB sequence */

static void lnb(Stare &s, const char *text)
{
	/* repeated commands (DiSEqC with repetitions) are written only once */
	size_t l = strlen(s.lnb), t = strlen(text);
	if (l >= t && !strcmp(s.lnb + l - t, text) && (l == t || s.lnb[l - t - 1] == ' '))
		return;
	adauga(s.lnb, sizeof(s.lnb), text);
}

void tensiune(Stare &s, int v)
{
	static const char *const T[] = { "0V", "13V", "18V", "14V", "19V" };
	lnb(s, (v >= V_OFF && v <= V_18_5) ? T[v] : "V?");
}

void ton(Stare &s, int t)
{
	lnb(s, t ? "22k" : "fara22k");
}

/* values of eDVBSatelliteDiseqcParameters::t_toneburst_param (sec.h): NO=0, A=1, B=2; until 0.7.8 it wrote
   "toneburstB" for any non-zero value, so toneburst A also appeared as B (ZGT7, ZGEMMA H8.2H SE, 22.11.2026) */
enum { TONEBURST_A = 1, TONEBURST_B = 2 };

void toneburst(Stare &s, int b)
{
	lnb(s, b == TONEBURST_B ? "toneburstB" : "toneburstA");
}

void diseqc(Stare &s, const unsigned char *d, int len)
{
	char t[96];
	bool unicable = false;
	if (!d || len < 1)
		return;
	if ((len == 4 && d[0] == 0x70) || (len == 5 && d[0] == 0x71))
	{
		unicable = true;
		int f = ((d[1] & 7) << 8) | d[2];
		if (f)
			snprintf(t, sizeof(t), "EN50607/JESS UB%d comanda %d MHz pozitia %d%s",
				(d[1] >> 3) + 1, f + 100, (d[3] >> 2) + 1, d[0] == 0x71 ? " PIN da" : "");
		else
			snprintf(t, sizeof(t), "EN50607/JESS UB%d oprit%s", (d[1] >> 3) + 1,
				d[0] == 0x71 ? " PIN da" : "");
	}
	else if (len >= 3 && (d[0] & 0xFC) == 0xE0)
	{
		unsigned char adr = d[1], cmd = d[2];
		if (adr >= 0x30 && adr <= 0x32 && cmd >= 0x60 && cmd <= 0x6F)
			snprintf(t, sizeof(t), "motor");  /* details in hds-motor.log */
		else if (cmd == 0x38 && len >= 4)
			snprintf(t, sizeof(t), "DiSEqC1.0 port %d", ((d[3] >> 2) & 3) + 1);
		else if (cmd == 0x39 && len >= 4)
			snprintf(t, sizeof(t), "DiSEqC1.1 port %d", (d[3] & 0x0F) + 1);
		else if ((cmd == 0x5A && len == 5) || (cmd == 0x5C && len == 6))
		{
			unicable = true;
			int f = ((d[3] & 3) << 8) | d[4];
			if (f)
				snprintf(t, sizeof(t), "EN50494 UB%d comanda %d MHz pozitia %d%s",
					(d[3] >> 5) + 1, (f + 350) * 4, ((d[3] >> 4) & 1) + 1,
					cmd == 0x5C ? " PIN da" : "");
			else
				snprintf(t, sizeof(t), "EN50494 UB%d oprit%s", (d[3] >> 5) + 1,
					cmd == 0x5C ? " PIN da" : "");
		}
		else if (cmd == 0x5B)
			snprintf(t, sizeof(t), "Unicable oprit");
		else if (cmd == 0x00)
			snprintf(t, sizeof(t), "DiSEqC reset");
		else if (cmd == 0x03)
			snprintf(t, sizeof(t), "DiSEqC pornit");
		else
		{
			int n = snprintf(t, sizeof(t), "DiSEqC");
			for (int i = 0; i < len && i < 6 && n > 0 && n < (int)sizeof(t) - 3; ++i)
				n += snprintf(t + n, sizeof(t) - n, " %02X", d[i]);
		}
	}
	else
		snprintf(t, sizeof(t), "DiSEqC? %d octeti", len);
	if (unicable && strlen(s.lnb) + strlen(t) + 1 >= sizeof(s.lnb))
	{
		/* Switch repetitions must not hide Unicable tuning. */
		size_t pastrat = sizeof(s.lnb) - strlen(t) - 6;
		while (pastrat && s.lnb[pastrat] != ' ')
			--pastrat;
		s.lnb[pastrat] = 0;
		adauga(s.lnb, sizeof(s.lnb), "...");
	}
	lnb(s, t);
}

/* ------------------------------------------------------------------ result */

static long durata(const Stare &s)
{
	return s.pornit_ms ? (long)(hdsjurnal::monotonMs() - s.pornit_ms) : -1;
}

void prins(Stare &s, int slot, int snr_db100)
{
	if (!s.pornit_ms)
		return;
	long ms = durata(s);
	s.pornit_ms = 0;
	s.prins_o_data = 1;
	unsigned long sarite = 0;
	if (s.reacordare && !s.frana_reacordare.lasa(sarite))
		return;
	char snr[32] = "";
	if (snr_db100 >= 0 && snr_db100 <= 6000)  /* 0..60 dB; otherwise (some drivers give a dummy value) not written */
		snprintf(snr, sizeof(snr), " snr %d.%02d dB", snr_db100 / 100, snr_db100 % 100);
	char sar[48] = "";
	if (sarite)
		snprintf(sar, sizeof(sar), " (%lu reacordari nescrise)", sarite);
	char frecv[100] = "";
	if (s.frecventa[0])
		snprintf(frecv, sizeof(frecv), " | %s", s.frecventa);
	s.frecventa[0] = 0;
	hdsjurnal::scrief(COMPONENTA, hdsjurnal::INFO, "acordare", "%c %s | lnb %s | semnal in %ld ms%s%s%s%s", litera(slot),
		s.parametri, s.lnb[0] ? s.lnb : "-", ms, snr, s.reacordare ? " dupa semnal pierdut" : "", sar, frecv);
}

void frecventaCitita(Stare &s, int slot, long ceruta_khz, long citita_khz, long prag_khz, int verdict, bool pierduta)
{
	static const char *VERDICT[] = { "necunoscuta", "aproape", "departe" };
	const char *v = verdict >= 0 && verdict <= 2 ? VERDICT[verdict] : "?";
	long abatere = citita_khz > ceruta_khz ? citita_khz - ceruta_khz : ceruta_khz - citita_khz;
	snprintf(s.frecventa, sizeof(s.frecventa), "frecventa citita %ld kHz, ceruta %ld kHz, abatere %ld kHz, prag %ld: %s",
		citita_khz, ceruta_khz, abatere, prag_khz, v);
	if (!pierduta || !s.pornit_ms)
		return;
	long ms = durata(s);
	s.pornit_ms = 0;
	hdsjurnal::scrief(COMPONENTA, hdsjurnal::AVERT, "acordare", "%c %s | lnb %s | prinsa departe de frecventa ceruta dupa %ld ms"
		" (%s), data pierduta", litera(slot), s.parametri, s.lnb[0] ? s.lnb : "-", ms, s.frecventa);
	s.frecventa[0] = 0;
}

/* signal level in percent (FE_READ_SIGNAL_STRENGTH gives 0..65535); empty when unknown */
static void textNivel(char *buf, size_t n, int nivel)
{
	buf[0] = 0;
	if (nivel >= 0 && nivel <= 65535)
		snprintf(buf, n, " nivel %d%%", (nivel * 100 + 32767) / 65535);
}

void faraSemnal(Stare &s, int slot, int status, int nivel, int eroare_stare)
{
	if (!s.pornit_ms)
		return;
	long ms = durata(s);
	s.pornit_ms = 0;
	unsigned long sarite = 0;
	if (s.reacordare && !s.frana_reacordare.lasa(sarite))
		return;
	char st[96] = "";
	if (status >= 0)  /* FE_HAS_SIGNAL 0x01, CARRIER 0x02, VITERBI 0x04, SYNC 0x08, LOCK 0x10 */
		snprintf(st, sizeof(st), " stare semnal=%d purtatoare=%d viterbi=%d sincronizare=%d", !!(status & 1),
			!!(status & 2), !!(status & 4), !!(status & 8));
	else
		snprintf(st, sizeof(st), " stare necitita errno=%d (nu dovedeste absenta semnalului)", eroare_stare);
	char niv[24];
	textNivel(niv, sizeof(niv), nivel);
	char sar[48] = "";
	if (sarite)
		snprintf(sar, sizeof(sar), " (%lu reacordari nescrise)", sarite);
	hdsjurnal::scrief(COMPONENTA, hdsjurnal::AVERT, "acordare", "%c %s | lnb %s | fara semnal dupa %ld ms%s%s%s%s | %s",
		litera(slot), s.parametri, s.lnb[0] ? s.lnb : "-", ms, st, niv, s.reacordare ? " dupa semnal pierdut" : "", sar,
		status < 0 ? "starea driverului este necunoscuta" :
		"fara LOCK; nivelul AGC nu confirma receptia; cauza fizica sau parametrii nu sunt stabiliti");
}

void pierdut(Stare &s, int slot)
{
	if (!s.prins_o_data)
		return;
	s.prins_o_data = 0;
	unsigned long sarite = 0;
	if (!s.frana_pierdut.lasa(sarite))
		return;
	char sar[48] = "";
	if (sarite)
		snprintf(sar, sizeof(sar), " (%lu pierderi nescrise)", sarite);
	hdsjurnal::scrief(COMPONENTA, hdsjurnal::AVERT, "semnal", "%c semnal pierdut pe %s%s", litera(slot), s.parametri, sar);
}

void refuzat(Stare &s, int slot, const char *apel, int err)
{
	hdsjurnal::scrief(COMPONENTA, hdsjurnal::EROARE, "acordare", "%c %s refuzat de driver: %s (errno %d) | %s",
		litera(slot), apel, strerror(err), err, s.parametri);
}

void sistem(int slot, const char *spre, int err)
{
	if (err)
		hdsjurnal::scrief(COMPONENTA, hdsjurnal::EROARE, "sistem", "%c sistemul %s refuzat de driver: %s (errno %d)",
			litera(slot), spre, strerror(err), err);
	else
		hdsjurnal::scrief(COMPONENTA, hdsjurnal::INFO, "sistem", "%c trecut pe %s", litera(slot), spre);
}

void textParametri(char *buf, size_t n, iDVBFrontendParameters *p)
{
	int tip = -1;
	snprintf(buf, n, "?");
	if (!p || p->getSystem(tip))
		return;
	if (tip == iDVBFrontend::feSatellite)
	{
		eDVBFrontendParametersSatellite s;
		if (!p->getDVBS(s))
			textSat(buf, n, s);
	}
	else if (tip == iDVBFrontend::feCable)
	{
		eDVBFrontendParametersCable c;
		if (!p->getDVBC(c))
			textCablu(buf, n, c);
	}
	else if (tip == iDVBFrontend::feTerrestrial)
	{
		eDVBFrontendParametersTerrestrial t;
		if (!p->getDVBT(t))
			textTerestru(buf, n, t);
	}
	else if (tip == iDVBFrontend::feATSC)
	{
		eDVBFrontendParametersATSC a;
		if (!p->getATSC(a))
			textAtsc(buf, n, a);
	}
}

}

namespace hdsjscan
{

static const char *const COMPONENTA = "scanare";

/* above this, a signal reading is no longer negligible compared to reading tables: scanning no longer reads the signal */
static const long CITIRE_MAX_MS = 100;

/* table clock on the current transponder, empty (SC2) */
static void golesteTabele(Stare &s)
{
	s.semnal_ms = -1;
	for (int i = 0; i < NR_TABELE; ++i)
	{
		s.tabel_ms[i] = -1;
		s.tabel_err[i] = 0;
	}
	s.nit_prima_ms = -1;
	s.nit_retea = s.nit_versiune = s.nit_sectiuni = -1;
	s.pmt_lipsa = 0;
}

Stare::Stare()
	: pornit_ms(0), tp_ms(0), servicii_inainte(0), fara_citiri(0)
{
	tp[0] = 0;
	golesteTabele(*this);
}

void pornita(Stare &s, size_t transpondere, int steaguri)
{
	s.pornit_ms = hdsjurnal::monotonMs();
	s.tp_ms = 0;
	s.fara_citiri = 0;
	hdsjurnal::scrief(COMPONENTA, hdsjurnal::INFO, "scanare", "pornita: %zu transpondere de cercetat, steaguri 0x%x",
		transpondere, steaguri);
}

void transponder(Stare &s, iDVBFrontendParameters *p, size_t servicii)
{
	if (!s.pornit_ms)
	{
		s.tp_ms = 0;  /* background search: nothing written */
		return;
	}
	s.tp_ms = hdsjurnal::monotonMs();
	s.servicii_inainte = servicii;
	golesteTabele(s);
	hdsjtuner::textParametri(s.tp, sizeof(s.tp), p);
}

bool citesteSemnal(const Stare &s)
{
	return s.tp_ms && !s.fara_citiri;
}

/* tail of the "locked" row: ", on tables: signal X ms, PAT ... ms, SDT ... ms, PMT ... ms, NIT ... ms (first section at ...
   ms, network N v V, S sections)". Times are from tuning, as "tables read in". Empty when the clock hasn't started. */
static void textTabele(char *buf, size_t n, const Stare &s)
{
	static const char *const NUME[NR_TABELE] = { "PAT", "SDT", "PMT", "NIT", "BAT", "VCT" };
	buf[0] = 0;
	if (s.semnal_ms < 0 || n < 64)
		return;
	size_t f = (size_t)snprintf(buf, n, ", pe tabele: semnal %ld ms", s.semnal_ms);
	for (int i = 0; i < NR_TABELE && f < n; ++i)
	{
		if (s.tabel_ms[i] < 0)
			continue;
		if (i == TABEL_PMT)
		{
			f += (size_t)snprintf(buf + f, n - f, ", PMT %ld ms", s.tabel_ms[i]);
			if (s.pmt_lipsa > 0 && f < n)
				f += (size_t)snprintf(buf + f, n - f, " (%d fara)", s.pmt_lipsa);
			continue;
		}
		f += (size_t)snprintf(buf + f, n - f, ", %s %ld ms%s", NUME[i], s.tabel_ms[i], s.tabel_err[i] ? " fara" : "");
		if (i == TABEL_NIT && s.nit_prima_ms >= 0 && f < n)
			f += (size_t)snprintf(buf + f, n - f, " (prima sectiune la %ld ms, retea %d v%d, %d sectiuni)", s.nit_prima_ms,
				s.nit_retea, s.nit_versiune, s.nit_sectiuni);
	}
	if (s.tabel_ms[TABEL_NIT] < 0 && s.nit_prima_ms >= 0 && f < n)
		snprintf(buf + f, n - f, ", NIT prima sectiune la %ld ms", s.nit_prima_ms);
}

void prins(Stare &s, size_t servicii, int snr_db100, int nivel, long citire_ms)
{
	if (!s.tp_ms)
		return;
	/* row tail: signal (SNR, level, how long the reading took) and table clock (textTabele) */
	char semnal[352] = "";
	if (citire_ms >= 0)
	{
		char snr[32] = "", niv[24];
		if (snr_db100 >= 0 && snr_db100 <= 6000)  /* 0..60 dB, as in tuning */
			snprintf(snr, sizeof(snr), ", snr %d.%02d dB", snr_db100 / 100, snr_db100 % 100);
		hdsjtuner::textNivel(niv, sizeof(niv), nivel);
		snprintf(semnal, sizeof(semnal), "%s%s%s, citit in %ld ms", snr, niv[0] ? "," : "", niv, citire_ms);
		if (citire_ms > CITIRE_MAX_MS)
			s.fara_citiri = 1;
	}
	size_t lung = strlen(semnal);
	textTabele(semnal + lung, sizeof(semnal) - lung, s);
	hdsjurnal::scrief(COMPONENTA, hdsjurnal::INFO, "transponder", "%s prins, tabele citite in %ld ms, %zu servicii noi%s",
		s.tp, (long)(hdsjurnal::monotonMs() - s.tp_ms), servicii >= s.servicii_inainte ? servicii - s.servicii_inainte : 0,
		semnal);
	s.tp_ms = 0;
	golesteTabele(s);
}

void semnalPrins(Stare &s)
{
	if (s.tp_ms && s.semnal_ms < 0)
		s.semnal_ms = (long)(hdsjurnal::monotonMs() - s.tp_ms);
}

void tabel(Stare &s, Tabel t, int err)
{
	if (!s.tp_ms || (int)t < 0 || (int)t >= NR_TABELE)
		return;
	/* last word of the table: SDT resumed without TSID or PMT can finish multiple times */
	s.tabel_ms[t] = (long)(hdsjurnal::monotonMs() - s.tp_ms);
	s.tabel_err[t] = err;
}

void pmtLipsa(Stare &s)
{
	if (s.tp_ms)
		s.pmt_lipsa++;
}

void sectiuneNit(Stare &s, int retea, int versiune, int sectiuni)
{
	if (!s.tp_ms || s.nit_prima_ms >= 0)
		return;
	s.nit_prima_ms = (long)(hdsjurnal::monotonMs() - s.tp_ms);
	s.nit_retea = retea;
	s.nit_versiune = versiune;
	s.nit_sectiuni = sectiuni;
}

void faraSemnal(Stare &s, bool comanda_refuzata)
{
	if (!s.tp_ms)
		return;
	hdsjurnal::scrief(COMPONENTA, hdsjurnal::AVERT, "transponder", "%s %s dupa %ld ms", s.tp,
		comanda_refuzata ? "acordare refuzata de driver" : "fara semnal",
		(long)(hdsjurnal::monotonMs() - s.tp_ms));
	s.tp_ms = 0;
}

void variantaSarita(Stare &s, iDVBFrontendParameters *sarit, iDVBFrontendParameters *prins)
{
	if (!s.pornit_ms)
		return;  /* background search: nothing written */
	char a[160], b[160];
	hdsjtuner::textParametri(a, sizeof(a), sarit);
	hdsjtuner::textParametri(b, sizeof(b), prins);
	hdsjurnal::scrief(COMPONENTA, hdsjurnal::INFO, "transponder", "%s sarit: aceeasi purtatoare e prinsa ca %s", a, b);
}

void gata(Stare &s, size_t cercetate, size_t fara_semnal, size_t servicii)
{
	if (!s.pornit_ms)
		return;  /* background search at each zap (without started): nothing written */
	hdsjurnal::scrief(COMPONENTA, hdsjurnal::INFO, "scanare", "gata in %ld s: %zu transpondere prinse, %zu indisponibile, "
		"%zu servicii", (long)((hdsjurnal::monotonMs() - s.pornit_ms) / 1000), cercetate, fara_semnal, servicii);
	s.pornit_ms = 0;
}

}
