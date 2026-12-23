/*
 * Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 *
 * hdsjurnaltuner.h: tuner and tuning log (/home/root/logs/hds-tuner.log, format from lib/base/hdsjurnal.h). Called from
 * frontend.cpp (one row in each place), so that after a problem at a tester one can find out what tuners the receiver
 * has, what was requested to each and what the driver answered.
 *
 * WHAT IS WRITTEN (technical data only: tuner, system, frequency, polarization, symbol rate, FEC, orbital position,
 * LNB/DiSEqC/Unicable commands, signal, times; without channel):
 *   [detection] at the first opening of each tuner: letter, driver name, what systems it can do, multistream, API;
 *               failed opening (ERROR, with errno).
 *   [tuning] INFO when signal locked: parameters, LNB commands in the sequence (voltage, 22 kHz tone, DiSEqC 1.0/1.1,
 *               Unicable, toneburst, motor), how long it took until signal, SNR; WARN at "no signal" after
 *               timeout, with driver status bits (signal, carrier, viterbi, sync) and signal level in percent (distinguishes
 *               "nothing coming" from "coming, but not decoding"); ERROR when the driver
 *               refuses parameters (FE_SET_PROPERTY / FE_SET_FRONTEND, errno). [signal] WARN at
 *   signal lost after it was locked; retunings after loss have a brake (one row per 30 s per tuner, skipped ones
 *               counted in the next row), so a rain doesn't push the rest out of the file. [system] system
 *   change on a combined tuner (DVB-C <-> DVB-T), successful or refused. SCANNING
 * (/home/root/logs/hds-scanare.log, namespace hdsjscan, called from scan.cpp): start (how many transponders,
 * flags), each transponder (parameters; locked in how long, how many new services, SNR, signal level and how long
 * their reading took, when each table finished: PAT, SDT, PMT, NIT, BAT, or no signal after how long) and end (searched, no signal, services found, duration). Without the names
 * of the services found.
 * Example: "2026-10-29T08:14:02Z [INFO] [tuning] A DVB-S2 8PSK 11054 H 27500 3/4 19.2E | lnb 18V 22k DiSEqC1.0
 *   port 2 | signal in 412 ms snr 12.40 dB"
 *
 * Written from scratch for the HD Satelit image.
 */
#ifndef __lib_dvb_hdsjurnaltuner_h
#define __lib_dvb_hdsjurnaltuner_h

#include <lib/base/hdsjurnal.h>
#include <lib/dvb/frontendparms.h>

class iDVBFrontendParameters;

namespace hdsjtuner
{

/* what the log knows about the current tuning of a tuner (member in eDVBFrontend) */
struct Stare
{
	long long pornit_ms;    /* tune(): monotonic clock, 0 = no pending tuning */
	int reacordare;         /* tuning comes after signal lost */
	int prins_o_data;       /* there was signal after the last tuning (for "signal lost") */
	char parametri[160];
	char lnb[160];
	char frecventa[96];     /* frequency read at the lock of a search tuning, for the "locked" row (0.8.0) */
	hdsjurnal::Frana frana_reacordare;
	hdsjurnal::Frana frana_pierdut;
	Stare();
};

/* detection: first opening of the tuner in the current process (types = bits 1 << feSatellite/feCable/feTerrestrial) */
void deschis(int slot, int dvbid, const char *nume, int tipuri, int multistream, int api);
void deschidereCazuta(int slot, int dvbid, int err);

/* tune(): parameters (retuning = 1 when the state was "signal lost") */
void acordareSat(Stare &s, int slot, const eDVBFrontendParametersSatellite &p, int reacordare);
void acordareCablu(Stare &s, int slot, const eDVBFrontendParametersCable &p, int reacordare);
void acordareTerestru(Stare &s, int slot, const eDVBFrontendParametersTerrestrial &p, int reacordare);
void acordareAtsc(Stare &s, int slot, const eDVBFrontendParametersATSC &p, int reacordare);

/* setFrontend(): 16/32APSK on a Vu+ BCM45308X (hdsms::apskCereS2x), shown in the row of this tuning: requested as DVB-S2X,
   or the driver does not list DVB-S2X and nothing could be changed */
void cerereApsk(Stare &s, bool s2x);

/* parameter text (also for zap and scan failure rows) */
void textSat(char *buf, size_t n, const eDVBFrontendParametersSatellite &p);
void textCablu(char *buf, size_t n, const eDVBFrontendParametersCable &p);
void textTerestru(char *buf, size_t n, const eDVBFrontendParametersTerrestrial &p);
void textAtsc(char *buf, size_t n, const eDVBFrontendParametersATSC &p);

/* SEC sequence, as it executes (tuneLoopInt) */
void tensiune(Stare &s, int voltaj);
void ton(Stare &s, int ton);
/* Unicable: standard, UB, command frequency, position and presence of PIN. At
   EN50494, the command frequency is the quantized sum IF + UB. */
void diseqc(Stare &s, const unsigned char *d, int len);
void toneburst(Stare &s, int b);

/* result: signal locked (snr_db100 = SNR in hundredths of dB, < 0 unknown), no signal after timeout (status
   = FE_READ_STATUS bits, < 0 unknown; level = FE_READ_SIGNAL_STRENGTH, 0..65535, < 0 unknown), signal
   lost, parameters refused by driver */
void prins(Stare &s, int slot, int snr_db100);
void faraSemnal(Stare &s, int slot, int status, int nivel = -1, int eroare_stare = 0);
void pierdut(Stare &s, int slot);
void refuzat(Stare &s, int slot, const char *apel, int err);
/* at the lock of a search tuning (0.8.0, lib/dvb/hdsscanreguli.h): requested intermediate frequency and the one read from
   the driver (kHz, 0 = unread), threshold, verdict (LOCK_*); without loss it is written to the tail of the next
   "locked" row ("frequency read C kHz, requested R kHz, deviation A kHz, threshold P: near / far / unknown"), with loss
   a WARN row "locked far from requested frequency ... data lost" instead */
void frecventaCitita(Stare &s, int slot, long ceruta_khz, long citita_khz, long prag_khz, int verdict, bool pierduta);

/* combined tuner: system changed (to = "DVB-C" / "DVB-T"), err = 0 successful */
void sistem(int slot, const char *spre, int err);

/* text of any parameters (satellite, cable, terrestrial) */
void textParametri(char *buf, size_t n, iDVBFrontendParameters *p);

}

namespace hdsjscan
{

/* tables of a locked transponder, in the order from the log row (SC2, 15.11.2026); ATSC VCT (0.8.0) appears only when
   the transponder has PSIP, so in Europe the row remains as it was */
enum Tabel { TABEL_PAT, TABEL_SDT, TABEL_PMT, TABEL_NIT, TABEL_BAT, TABEL_VCT, NR_TABELE };

/* scan log state (member in eDVBScan) */
struct Stare
{
	long long pornit_ms, tp_ms;
	size_t servicii_inainte;
	int fara_citiri;        /* a signal reading took too long: this scan no longer reads the signal */
	char tp[160];
	/* table clock on the current transponder, in ms from tuning (tp_ms); -1 = nothing yet */
	long semnal_ms;                 /* channel "ok" state: from here the filters start */
	long tabel_ms[NR_TABELE];       /* table finished (with all sections) or abandoned */
	int tabel_err[NR_TABELE];       /* 0 finished, otherwise abandoned (ceiling, withdrawn by SDT) */
	long nit_prima_ms;              /* first NIT section received */
	int nit_retea, nit_versiune, nit_sectiuni;  /* from the first NIT section: network_id, version_number, how many sections */
	int pmt_lipsa;                  /* PMTs abandoned (the 4 s ceiling of each or removed by SDT) */
	Stare();
};

void pornita(Stare &s, size_t transpondere, int steaguri);
void transponder(Stare &s, iDVBFrontendParameters *p, size_t servicii);
/* scanning with log (not background search from zap) and without a slow reading so far: signal can be read */
bool citesteSemnal(const Stare &s);
/* snr_db100 and level like hdsjtuner; citire_ms = how long the two readings lasted, < 0 when they were not performed */
void prins(Stare &s, size_t servicii, int snr_db100 = -1, int nivel = -1, long citire_ms = -1);
/* table clock (only for scanning with log, on the current transponder): channel reached "ok", a table finished (err as in
   tableReady: 0 whole, otherwise abandoned), first NIT section (network_id, version, how many sections it has). Locked writes
   to the tail of the row, after SNR, "on tables: signal X ms, PAT ... ms, SDT ... ms, PMT ... ms, NIT ... ms (first section
   at ... ms, network N v V, S sections)"; an abandoned table has "none" after the time. Without clock, the row remains as
   it was. */
void semnalPrins(Stare &s);
void tabel(Stare &s, Tabel t, int err);
void sectiuneNit(Stare &s, int retea, int versiune, int sectiuni);
/* an abandoned PMT; the row writes "PMT ... ms (N none)" */
void pmtLipsa(Stare &s);
/* Command refusal is not an RF measurement. Old calls keep the timeout. */
void faraSemnal(Stare &s, bool comanda_refuzata = false);
/* a transponder from the list skipped without tuning: another variant (rate, system, FEC) of an already locked carrier */
void variantaSarita(Stare &s, iDVBFrontendParameters *sarit, iDVBFrontendParameters *prins);
void gata(Stare &s, size_t cercetate, size_t fara_semnal, size_t servicii);

}

#endif
