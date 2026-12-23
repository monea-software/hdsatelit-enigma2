/*
 * Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 *
 * Live main-service zap journal. A video event describes the stream, and PTS
 * can advance even on an undecoded service. Only two consecutive increases
 * in a frame counter from the current decoder confirm video. The reported
 * time is the observation, not an estimate of HDMI presentation.
 * A driver without usable counters yields an inconclusive diagnostic.
 * Keep monitoring for a late start for one more window after the deadline.
 * Radio and PMT audio updates are independent of frame confirmation.
 */
#ifndef __lib_service_hdsjurnalzap_h
#define __lib_service_hdsjurnalzap_h

#include <lib/base/ebase.h>
#include <lib/dvb/idvb.h>
#include <lib/dvb/pmt.h>
#include <sigc++/sigc++.h>
#include <string>

namespace hdsjzap
{

enum { FARA_IMAGINE_MS = 6000, PRAG_OPRIRE_MS = 3000, PAS_PTS_MS = 350, MAX_CITIRI_RATATE = 6, INVATAT_DUPA = 2 };

class Zap: public sigc::trackable
{
public:
	Zap();
	~Zap();
	/* Before decoder start: we don't mix PTS from live demux and from loop. */
	void pregatesteVideo(bool bucla, bool nou, int vpid);
	/* start(): measured = live channel from main window */
	void pornire(const eServiceReferenceDVB &ref, bool masurat);
	/* Event detail: tuner slot for eventTuned, allocation error for eventMisconfiguration,
	   1 for eventNoPATEntry confirmed by SDT-actual, otherwise -1. */
	void eveniment(int ev, int slot);
	/* updateDecoder: program read and video PID given to decoder (vpid <= 0 = no image, radio) */
	void program(const eDVBServicePMTHandler::program &p, int vpid, int vtip);
	/* Radio finalization after CA PMT attempt. */
	void programGata();
	enum { PMT_PRIMIT, DECODOR_PREGATIT, CA_PMT_TRIMIS, EVENIMENT_VIDEO, NR_MARCAJE };
	/* Monotonic absolute times; zero requires a single clock reading. */
	void marcaj(int etapa, long long t = 0);
	void acordare(const eDVBFrontend::TimpiZap &t);
	void imagine(int latime, int inaltime);
	void oprire();
	/* Report the original verdict only while this live zap still lacks a picture. */
	bool ptsNeconfirmat() const
	{
		return m_activ && !m_releu && !m_sunet_asteptat && !m_t_imagine && m_pts_neconfirmat;
	}
	typedef long long (*CitesteCadre)(void *);
	typedef bool (*CitestePts)(void *, long long &pts);
	void verificare(CitestePts pts, void *ctx, CitesteCadre cadre = nullptr)
	{
		m_citeste_pts = pts;
		m_ctx = ctx;
		m_citeste_cadre = cadre;
	}
private:
	void resetCadre();
	CitesteCadre m_citeste_cadre = nullptr;
	long long m_cadre = -1;
	bool m_pereche_cadre = false;
	bool m_pts_miscat = false;
	bool verificaVideo(long long acum, bool oprire);
	CitestePts m_citeste_pts;
	void *m_ctx;
	bool m_primul_pts = false;
	bool m_bucla = false;
	int m_kmsg = -1;
	void inchideSonda();
	bool primulPtsVideo();
	// A separate nonblocking kernel log cursor belongs to one main video PID.
	struct Afisaj
	{
		int fd = -1;
		unsigned long long crestere = 0;
		long long termen = 0;
		~Afisaj() { inchide(); }
		void inchide();
		void incepe(bool video);
		void citeste();
	} m_afisaj;
	const char *m_sursa_imagine = nullptr;
	void raportImagine();
	bool m_activ, m_esec, m_avert;
	bool m_pts_neconfirmat = false;
	/* pmtPid valid: program read from PMT, not just the mark received before updateDecoder. After
	   the temporary video/radio row we wait only for audio data, without a new clock. */
	bool m_program_pmt, m_sunet_asteptat;
	long long m_t0, m_t_acordat, m_t_program, m_t_imagine;
	/* video event (time, size) and PTS readings after it or from FARA_IMAGINE_MS */
	long long m_t_eveniment, m_pts, m_t_cadre, m_termen_pts;
	int m_latime, m_inaltime, m_citiri, m_bune;
	int m_zero = 0;  // Successful reads returning zero, distinct from failed reads.
	bool m_pts_bun;
	ePtr<eTimer> m_ceas_pts;
	void citestePts();
#if HAVE_HISILICON
	unsigned m_vdecRequest = 0;
	long long m_vdecFrames = -1;
	bool m_vdecAdvanced = false;
	bool m_vdecPair = false;  // A stationary counter is measurable even without PTS.
	bool cadreNoi();
	void resetVdec() { m_vdecRequest = 0; m_vdecFrames = -1; m_vdecAdvanced = m_vdecPair = false; }
#endif
	void pornesteCitiri(long long termen);
	void scrieImagine(long long t, const char *sursa);
	/* Early polling after repeated zaps without video notifications. */
	bool m_din_pts;
	long long m_t_miscare;
	static int s_fara_eveniment;
	long long m_marcaje[NR_MARCAJE], m_t_comanda, m_t_blocare;
	/* when the request reached the tuner (eDVBFrontend::tune, TimpiZap.pornire_ms): separates a delay before tuning
	   (channel allocation, main loop busy after exiting a movie) from one in the SEC sequence */
	long long m_t_acordare_ceruta;
	long m_sec_ms;
	int m_slot, m_vpid, m_vtip, m_apid, m_atip, m_criptat, m_sid;
	/* channel comes through local T2-MI relay (hdsEsteReleuT2 on reference path, at startup) */
	bool m_releu;
	/* row start: tuner letter or "relay T2-MI"; "tuning N ms, " field (empty for relay) */
	void textCine(char *buf, size_t n) const;
	void textAcordare(char *buf, size_t n) const;
	eServiceReferenceDVB m_ref;
	ePtr<eTimer> m_ceas;
	void faraImagine();
	void scrieEsec(const char *nivel, const char *motiv);
	void textCanal(char *buf, size_t n);
	/* channel name from channel list ("" when not present), with quotes changed to apostrophes */
	std::string numeCanal();
	/* successful row tail: " | channel: name=\"...\" ref=..." (only name and reference) */
	void textCanalScurt(char *buf, size_t n);
	void textMarcaje(char *buf, size_t n) const;
	void textSunet(char *buf, size_t n) const;
	/* SCB0112A (01.12.2026, Vu+ Duo 4K Lite, AS345 support): an encrypted channel without image was written "no access or
	   slow module response" even though keys arrived on time: SoftCSA loop wrote nothing to the decoder. Now the reason
	   is chosen from the loop .stat (/tmp/hds-inregistrare-<thread>.stat) and from the decryption counter (/tmp/hds-softcsa.stat,
	   "decrypted" at program() and at warning): "decryption works, decoder does not receive stream (SoftCSA loop:
	   ...)". Without loop or with loop that writes: previous reason. */
	double m_descifrate0;  /* decrypted= at first program() of encrypted channel, -1 = unread */
	void motivCriptat(char *buf, size_t n);
};

/* .stats SoftCSA (SCB0112A), outside the class so PC tests can call them with their own folder */
struct StatBucla
{
	unsigned long citiri, scrieri, refuzate; /* writes = taken by dvr (on HiSilicon writes - loop_full) */
	double secunde;
};
extern const char *dosarStat; /* "/tmp" */
/* loop currently running, the newest started at most varsta_max_s ago; false when none */
bool citesteBucla(const char *dosar, double varsta_max_s, StatBucla &b);
/* decrypted= from <folder>/hds-softcsa.stat; -1 when unreadable */
double citesteDescifrate(const char *dosar);
/* reason text for an encrypted channel without image */
void textMotivCriptat(char *buf, size_t n, bool bucla, const StatBucla &b, bool descifrare_merge);

}

#endif
