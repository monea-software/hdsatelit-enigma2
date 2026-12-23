/* Modified by moneasoftware.com and hdsatelit.com, 2026 */
#ifndef __LIB_DVB_DVBTIME_H_
#define __LIB_DVB_DVBTIME_H_

#ifndef SWIG

#include <lib/base/eerror.h>
#include <lib/dvb/esection.h>
#include <dvbsi++/time_date_section.h>
#include <map>
#include <set>
#include <string>
#include <utility>

// ==== HDS_CEAS_DECIZIE_H_INCEPUT ====
// HDSatelit: when time is taken from the transponder. Everything between these
// two marks has no effect (does not read the clock, does not move anything, does not write to the log) and uses only the standard library,
// so it can be compiled and tested standalone on a PC (tests/test_ceas_transpondere.py). eDVBLocalTimeHandler does what it decides.
//  1. Time from A SINGLE multiplex is used on the spot (EPG, bar), but it is PROVISIONAL: forward it can jump as much as it wants, backward
//     not below the lower bound (with TOLERANTA_S).
//  2. Time becomes SAFE via NTP (confirmaInternet), via a real RTC (rtcCredibil) or when TWO multiplexes from different
//     networks, with known ONIDs (neither 0 nor 0xffff), give the same time: at most TOLERANTA_S between them, calculated
//     on the monotonic clock (transponder time minus
//     monotonic clock).
//  4. Two agreeing multiplexes win even against the provisional time (and backward, but not below the lower
//     bound); multiplexes that do not match them are rejected for the clock until enigma2 exits (same after NTP).
//  5. After the time is safe, a single multiplex moves the clock only if it agrees with the safe time (anchor) and only by
//     at most TOLERANTA_S from the current clock, forward or backward. A new jump only with NTP or with two multiplexes
//     agreeing with each other and not with the safe time (a multiplex agreeing with both does not count), and only if the
//     multiplexes only on their side are not fewer than those only on the safe time side (in case of a tie, the new pair wins).
//  6. A time before the image build date (minus MARJA_CONSTRUIRE_S) or after ORA_MAXIMA is ignored. Two
// different references, each a wall clock time at a moment of the monotonic clock (their "now" time = time + monotonic now
// - monotonic then):
//  - lower bound: last saved safe time minus TOLERANTA_S (at boot: the saved time is the clock, which point 5 leaves
//    at up to TOLERANTA_S from the safe time; if missing, the build date) or NTP time; transponders do not move it;
//  - anchor: current safe time (NTP, RTC or two multiplexes), for point 5.
// Crystal drift: the monotonic clock can run up to 100 ppm off from real time, so comparisons with a reference or
// an older reading have TOLERANTA_S plus elapsed time / DERIVA_DIV (8.6 s per day). Pairs remain at TOLERANTA_S.
namespace hdsceas
{
	enum Stare
	{
		NECUNOSCUTA = 0,          // at boot the clock was before 2004: no saved time
		SALVATA = 1,              // time comes from the last saved time (fake-hwclock), nothing new yet
		PROVIZORIE = 2,           // time from a single multiplex
		SIGURA_INTERNET = 3,      // NTP
		SIGURA_TRANSPONDERE = 4,  // two different tuning multiplexes
		SIGURA_RTC = 5            // real hardware clock
	};

	enum Motiv
	{
		NIMIC = 0,
		INAINTE_DE_CONSTRUIRE = 1,  // ignored: before image build date
		DUPA_LIMITA = 2,            // ignored: after ORA_MAXIMA
		SUB_LIMITA_DE_JOS = 3,      // ignored: back below lower limit
		RESPINS = 4,                // ignored: multiplex proven wrong (by two other multiplexes or NTP)
		ASTEAPTA_CONFIRMARE = 5,    // ignored: single multiplex, different time than current
		PROVIZORIU = 6,             // clock shifted, provisional time
		DOUA_DE_ACORD = 7,          // clock shifted, safe time via two multiplexes
		POTRIVIRE = 8,              // clock shifted by at most TOLERANTA_S, time remains safe
		MINORITATE = 9              // ignored: two tuning multiplexes, but several provide current safe time
	};

	const long long TOLERANTA_S = 120;
	const long long DERIVA_DIV = 10000;               // 100 ppm: tolerance increases with elapsed time / DERIVA_DIV
	const long long MARJA_CONSTRUIRE_S = 7 * 86400;   // date from /etc/image-version may be after the real one (timezone, PC clock)
	const long long ORA_2004 = 1072224000LL;          // as in constructor: "valid" clock for enigma2
	const long long ORA_MINIMA_COD = 1789776000LL;    // 2026-09-19 00:00:00 UTC: one week before code date
	const long long ORA_MAXIMA = 2145916799LL;        // 2037-12-31 23:59:59 UTC (32-bit kernel 4.4: 2038-01-19)

	typedef unsigned long long Multiplex;             // DVB namespace << 32 | TSID << 16 | ONID

	inline bool sigura(int stare) { return stare >= SIGURA_INTERNET; }

	struct Citire
	{
		long long decalaj;                            // transponder time minus monotonic clock
		long long mono;                               // monotonic clock on read
		Citire() : decalaj(0), mono(0) {}
		Citire(long long d, long long m) : decalaj(d), mono(m) {}
		bool operator==(const Citire &o) const { return decalaj == o.decalaj && mono == o.mono; }
	};

	struct Ceas
	{
		int stare;
		long long jos_perete, jos_mono;               // lower limit
		long long ancora_perete, ancora_mono;         // reliable time (when state is reliable)
		long long minim, maxim;                       // absolute limits
		bool are_sursa;
		Multiplex sursa;                              // provisional time multiplex
		std::map<Multiplex, Citire> citiri;           // last good read on multiplex
		std::set<Multiplex> respinse;                 // bad multiplexes, ignored for clock
		std::set<std::pair<Multiplex, int> > scrise;  // (multiplex, reason) already logged
		bool ceas_departe = false;                    // correct time found, but clock remained ahead of it (confirmaOra)
	};

	struct Rezultat
	{
		bool muta;           // clock shifts to `ora`
		long long ora;
		int motiv;
		bool jurnal;         // one log line (once per multiplex and reason; always at reliable time)
		Multiplex pereche;   // at DOUA_DE_ACORD and MINORITY: the other multiplex
		Ceas nou;            // resulting state
	};

	// build date used: minimum of /etc/image-version if it is between ORA_MINIMA_COD and ORA_MAXIMA, otherwise fallback
	long long minimImagine(long long minim);
	// an RTC is trusted only if its time is after the build date, before ORA_MAXIMA and at most TOLERANTA_S from the clock
	bool rtcCredibil(long long ora_rtc, long long acum_perete, long long minim);
	// the boot RTC makes the time safe only when it exists (ora_rtc != 0), is not the system clock echo (echo: the
	// /proc/stb/fp/rtc node of the HiSilicon driver, see hdsRtcEcou in dvbtime.cpp) and is rtcCredibil
	bool rtcLaPornire(long long ora_rtc, bool ecou, long long acum_perete, long long minim);
	// boot state: ora_salvata = last saved safe time (0 if missing), minimum = build date (0 = fallback)
	Ceas incepe(long long acum_perete, long long acum_mono, long long ora_salvata, bool rtc, long long minim);
	// a TDT/TOT read from the mux multiplex; acum_perete = current wall clock (before reading)
	Rezultat decide(const Ceas &vechi, Multiplex mux, long long ora_tp, long long acum_mono, long long acum_perete);
	// NTP set the clock; respinse_acum receives the multiplexes rejected now (can be 0)
	Ceas confirmaInternet(const Ceas &vechi, long long acum_perete, long long acum_mono, std::set<Multiplex> *respinse_acum);
	// HdsCeas determined time `ora` (NTP or HTTPS) when clock showed acum_perete: like confirmaInternet with determined time
	// (anchor and lower bound), and clock remained ahead by CEAS_DEPARTE_S of it (could not be moved: on Vu+ Solo 4K,
	// Broadcom, a backward move is cancelled in a few ms; assist 107816) stored in ceas_departe
	const long long CEAS_DEPARTE_S = 2;               // like PRAG_MUTARE_S from Components/HdsCeas.py
	Ceas confirmaOra(const Ceas &vechi, long long ora, long long acum_perete, long long acum_mono,
		std::set<Multiplex> *respinse_acum);
	// time to write to RTC when clock showed acum_perete: anchor moved to monotonic clock when time is certain and clock remained
	// ahead of it (ceas_departe); otherwise clock, as before
	long long oraPentruRtc(const Ceas &c, long long acum_perete, long long acum_mono);
	// "YYYY-MM-DD HH:MM:SS" (UTC, fake-hwclock format) -> seconds; 0 if it doesn't match
	long long oraDinText(const std::string &text);
	// /etc/image-version: "version=0<version><YYYYMMDDHHMM>" -> commit time minus MARJA_CONSTRUIRE_S; 0 if missing
	long long oraDinImageVersion(const std::string &text);
}
// ==== HDS_CEAS_DECIZIE_H_SFARSIT ====

class eDVBChannel;

inline int fromBCD(int bcd)
{
	if ((bcd&0xF0)>=0xA0)
		return -1;
	if ((bcd&0xF)>=0xA)
		return -1;
	return ((bcd&0xF0)>>4)*10+(bcd&0xF);
}

inline int toBCD(int dec)
{
	if (dec >= 100)
		return -1;
	return int(dec/10)*0x10 + dec%10;
}

time_t parseDVBtime(__u8 t1, __u8 t2, __u8 t3, __u8 t4, __u8 t5, __u16 *hash=0);

class TDT: public eGTable
{
	eDVBChannel *chan;
	ePtr<iDVBDemux> demux;
	ePtr<eTimer> m_interval_timer;
	int createTable(unsigned int nr, const __u8 *data, unsigned int max);
	void ready(int);
	int update_count;
public:
	TDT(eDVBChannel *chan, int update_count=0);
	void start();
	void startTimer(int interval);
	int getUpdateCount() { return update_count; }
};

#endif  // SWIG

class eDVBLocalTimeHandler: public sigc::trackable
{
	DECLARE_REF(eDVBLocalTimeHandler);
	struct channel_data
	{
		ePtr<TDT> tdt;
		ePtr<eDVBChannel> channel;
		ePtr<eConnection> m_stateChangedConn;
		int m_prevChannelState;
	};
	bool m_use_dvb_time;
	ePtr<eTimer> m_updateNonTunedTimer;
	friend class TDT;
	std::map<iDVBChannel*, channel_data> m_knownChannels;
	std::map<eDVBChannelID,int> m_timeOffsetMap;
	ePtr<eConnection> m_chanAddedConn;
	bool m_time_ready;
#ifndef SWIG
	// HDSatelit: time state (unknown, saved, provisional, reliable and source), lower limit,
	// anchor, and per-multiplex reads; decisions are made by hdsclock::decide (above, side-effect free).
	hdsceas::Ceas m_hds;
	void hdsJurnal(const hdsceas::Rezultat &r, hdsceas::Multiplex mux, long long ora_tp, long long acum, int stare_inainte);
#endif
	int m_time_difference;
	int m_last_tp_time_difference;
	void DVBChannelAdded(eDVBChannel*);
	void DVBChannelStateChanged(iDVBChannel*);
	void readTimeOffsetData(const char*);
	void writeTimeOffsetData(const char*);
	void updateTime(time_t tp_time, eDVBChannel*, int updateCount);
	void updateNonTuned();
	static eDVBLocalTimeHandler *instance;
#ifdef SWIG
	eDVBLocalTimeHandler();
	~eDVBLocalTimeHandler();
#endif
public:
#ifndef SWIG
	eDVBLocalTimeHandler();
	~eDVBLocalTimeHandler();
#endif
	bool getUseDVBTime() { return m_use_dvb_time; }
	void setUseDVBTime(bool b);
	PSignal0<void> m_timeUpdated;
	bool ready() const { return m_time_ready; }
	// HDSatelit: called from Python (Components/HdsCeas.py) after NTP sets the time: time becomes reliable
	// (Internet), and corrections calculated against the old time are forgotten.
	void hdsConfirmTime();
	// HDSatelit: like hdsConfirmTime, but with time determined by HdsCeas (NTP or HTTPS, UTC seconds) instead of clock.
	// On Vu+ Solo 4K (Broadcom) a backward clock move is cancelled, so clock can remain ahead: anchor and lower bound
	// get correct time, and RTC (for next boot) gets correct time instead of clock remaining ahead (assist 107816).
	void hdsConfirmTimeAt(long long ora);
	// HDSatelit: time state, for the "Date and time" screen and /ceas: 0 unknown, 1 from
	// last saved time, 2 provisional (single transponder), 3 reliable (Internet), 4 reliable (two transponders),
	// 5 reliable (receiver clock). hdsTimeConfirmed: time is reliable (3, 4, or 5); only then is it saved.
	int hdsTimeState() const;
	bool hdsTimeConfirmed() const;
	static eDVBLocalTimeHandler *getInstance() { return instance; }
};

#endif // __LIB_DVB_DVBTIME_H_
