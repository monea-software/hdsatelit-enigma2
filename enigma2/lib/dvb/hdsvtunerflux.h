/*
 * Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 *
 * hdsvtunerflux.h: vtuner bridge pump logic (lib/dvb/hdsvtuner.cpp, eDVBUsbAdapter::vtunerPump), standard
 * C++ only, no system calls, to allow self-compilation and testing on PC
 * (receiver/image-hdsatelit/tests/test_ats0612a_vtuner_flux_083.py).
 *
 * ATS0612A (06.12.2026; tester de0095, Octagon SF8008 with Hauppauge WinTV-HVR-950Q stick, ATSC, AS551 support):
 * ATSC scan found 76 channels, but upon viewing, the tuner locked (status 1f) and the board demux received no packets
 * (PAT "timeout 0000", black screen). What the HiSilicon board vtunerc driver does ("vtuner driver, version 1.4",
 * read from binary module, not copied):
 *  - The board requests PIDs via a 30-slot table (MSG_PIDLIST message). A new PID enters only into a free slot; if
 *    the table is full, the message leaves without it. When a filter is stopped, the PID leaves the table only in some
 *    cases, so the table may retain old PIDs. A pump that only puts table PIDs onto the stick runs out of PAT.
 *  - The message holds the vtuner semaphore until the pump reads it (VTUNER_GET_MESSAGE): a pump that does not read blocks the
 *    next DMX_START/DMX_STOP on the board demux in the kernel;
 *  - Writing takes a kmalloc buffer of its size (over 16 KB it may fail with ENOMEM on fragmented memory), cuts what is not
 *    a multiple of 188, and returns EINVAL under 188 bytes;
 *  - Without a board demux linked to the vtuner ("chan null" in dmesg), data is discarded, but the write reports success;
 *  - /proc/vtuner<N> shows bytes received by the linked demux ("TS data") and the PID table ("PID tab"). Therefore,
 * on this driver, the pump gives the board the entire stick stream (PID 0x2000) as long as the board requests something and
 * enigma2 keeps the USB tuner open: the board demux selects its own PIDs. On other drivers (Vu+), the pump remains on PIDs.
 */
#ifndef __lib_dvb_hdsvtunerflux_h
#define __lib_dvb_hdsvtunerflux_h

#include <cstddef>
#include <cstdio>
#include <cstring>
#include <string>

namespace hdsvtuner
{
	enum
	{
		PACHET = 188,                 /* a TS packet */
		BUCATA_SCRIERE = 87 * 188,    /* 16356 bytes: vtunerc kmalloc buffer stays under 16 KB (order 2) */
		TABEL_PIDURI = 30,            /* slots in MSG_PIDLIST */
		FARA_DATE_MS = 3000,          /* full stream started and nothing for so long: stick is not sending */
		PRIMA_STATISTICA_MS = 5000,   /* first statistics row (and "is board receiving?") after stream start */
		STATISTICA_MS = 60000         /* then a log row with how much flowed, for how long it flows */
	};
	static const unsigned short PID_TOT_FLUXUL = 0x2000;   /* dvb-core: the filter on 0x2000 receives all packets */

	/* board requests something: a real PID (0..0x1fff) or the whole stream in the received table */
	inline bool areCereri(const unsigned short *lista, int n)
	{
		for (int i = 0; i < n; ++i)
			if (lista[i] <= PID_TOT_FLUXUL)
				return true;
		return false;
	}

	/* how many real PIDs are in the table */
	inline int numarCereri(const unsigned short *lista, int n)
	{
		int c = 0;
		for (int i = 0; i < n; ++i)
			if (lista[i] <= PID_TOT_FLUXUL)
				++c;
		return c;
	}

	/* table for log: "3: 0000 0012 1ffb", at most 12 PIDs, then "..." */
	inline std::string textPiduri(const unsigned short *lista, int n)
	{
		char buf[16];
		std::string rez;
		int c = 0;
		for (int i = 0; i < n; ++i)
		{
			if (lista[i] > PID_TOT_FLUXUL)
				continue;
			if (c < 12)
			{
				snprintf(buf, sizeof(buf), " %04x", lista[i]);
				rez += buf;
			}
			else if (c == 12)
				rez += " ...";
			++c;
		}
		snprintf(buf, sizeof(buf), "%d:", c);
		return buf + rez;
	}

	/* amount currently written to vtuner from n bytes: only full packets, at most BUCATA_SCRIERE; 0 = less than a packet */
	inline size_t bucataScriere(size_t n)
	{
		size_t intregi = n - n % PACHET;
		return intregi > (size_t)BUCATA_SCRIERE ? (size_t)BUCATA_SCRIERE : intregi;
	}

	/* " TS data : 1234" from /proc/vtuner<N> text; -1 when missing */
	inline long long tsDataDinProc(const std::string &text)
	{
		size_t p = text.find("TS data");
		if (p == std::string::npos)
			return -1;
		p = text.find(':', p);
		if (p == std::string::npos)
			return -1;
		++p;
		while (p < text.size() && (text[p] == ' ' || text[p] == '\t'))
			++p;
		if (p >= text.size() || text[p] < '0' || text[p] > '9')
			return -1;
		long long v = 0;
		while (p < text.size() && text[p] >= '0' && text[p] <= '9')
			v = v * 10 + (text[p++] - '0');
		return v;
	}

	/* what the pump does with the full stream: starts when the board requests something and the USB tuner is open in enigma2, stops
	   when one of the two is missing (old PIDs left in the driver table do not keep the stick running with the tuner closed) */
	enum Actiune { NIMIC = 0, PORNESTE = 1, OPRESTE = 2 };
	inline Actiune actiuneFluxIntreg(bool curge, bool cereri, bool tuner_deschis)
	{
		bool dorit = cereri && tuner_deschis;
		if (dorit && !curge)
			return PORNESTE;
		if (!dorit && curge)
			return OPRESTE;
		return NIMIC;
	}

	/* full stream status, for log and for "stick is not sending anything" (clock in ms, provided externally) */
	struct Sanatate
	{
		bool curge;
		long long pornit_ms;          /* when the stream started */
		long long ultimele_date_ms;   /* last read with data from the stick (or start, or restart) */
		long long statistica_ms;      /* last statistics row */
		bool primele;                 /* data arrived since start */
		int reporniri;                /* restarts performed by the pump since stream start */
		bool avertizat;               /* "stick is not sending" written once since start */
		unsigned long long citit, scris, aruncat;
		unsigned long erori_scriere;
		unsigned long depasiri;       /* EOVERFLOW on stick demux: pump did not keep up (board receives slowly) */
		long long proc_ts_data;       /* "TS data" from /proc at last statistics, -1 unread */
		unsigned long long scris_la_proc;

		Sanatate() { reset(); }
		void reset()
		{
			curge = false;
			pornit_ms = ultimele_date_ms = statistica_ms = 0;
			primele = false;
			reporniri = 0;
			avertizat = false;
			citit = scris = aruncat = 0;
			erori_scriere = 0;
			depasiri = 0;
			proc_ts_data = -1;
			scris_la_proc = 0;
		}
		void porneste(long long acum)
		{
			curge = true;
			pornit_ms = ultimele_date_ms = statistica_ms = acum;
			primele = false;
			reporniri = 0;
			avertizat = false;
		}
		void opreste() { curge = false; }
		/* data read from stick; returns true for the first data after start (to be written to log) */
		bool date(long long acum, size_t n)
		{
			citit += n;
			if (n == 0)
				return false;
			ultimele_date_ms = acum;
			if (!primele)
			{
				primele = true;
				return curge;
			}
			return false;
		}
		/* stream is flowing and stick sent nothing for FARA_DATE_MS (a caught 8VSB always sends ~19 Mbit/s, and null
		   packets): a single stream restart from boot (au0828 resumes transport at DMX_STOP/DMX_START) */
		bool cereRepornire(long long acum) const
		{
			return curge && reporniri < 1 && acum - ultimele_date_ms >= FARA_DATE_MS;
		}
		void repornit(long long acum)
		{
			++reporniri;
			ultimele_date_ms = acum;
		}
		/* not even after restart: a single warning in the log (usually the tuner does not lock: no signal, no data) */
		bool cereAvertisment(long long acum)
		{
			if (!curge || avertizat || reporniri < 1 || acum - ultimele_date_ms < FARA_DATE_MS)
				return false;
			avertizat = true;
			return true;
		}
		bool eTimpulStatisticii(long long acum) const
		{
			long long dupa = statistica_ms == pornit_ms ? PRIMA_STATISTICA_MS : STATISTICA_MS;
			return curge && acum - statistica_ms >= dupa;
		}
		/* did the board receive what I wrote since the last statistic? 1 = yes, 0 = no (demux unlinked, "chan null"),
		   -1 = unknown (no /proc or nothing written) */
		int placaPrimeste(long long ts_data_acum)
		{
			int rez = -1;
			unsigned long long scris_acum = scris - scris_la_proc;
			if (ts_data_acum >= 0 && proc_ts_data >= 0 && scris_acum > 0)
				rez = ts_data_acum > proc_ts_data ? 1 : 0;
			proc_ts_data = ts_data_acum;
			scris_la_proc = scris;
			return rez;
		}
	};
}

#endif
