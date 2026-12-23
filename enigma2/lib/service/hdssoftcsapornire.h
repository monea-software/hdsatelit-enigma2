/*
 * Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 *
 * hdssoftcsapornire.h: decision for early start of SoftCSA loop (0.7.4), without anything from enigma2, so it can
 * be tested on PC (tests/test_softcsa_pornire_074.py compiles and runs it).
 *
 * WHY: on a CSA-ALT channel the usual path starts the decoder on the board first (with PIDs remembered, at tuning), waits for
 * PMT and ECM, then releases the decoder and makes another one on the loop demux (servicedvb.cpp, softCsaSwitch). Measured
 * on Octagon SF8008 (11.11.2026): Sky Nature with image at 1432 ms, compared to 794 ms on a board-decrypted channel. When the
 * kernel already knows the CSA-ALT channel (its ECM analyzed from interface startup, with ECM mode remembered:
 * eDVBCSASession::cachedCsaAlt = 1), the loop starts with the first program and the decoder is made directly on it.
 *
 * WHEN IT GIVES (all): live channel of main window (not file, not stream, not timeshift), still without decoder and
 * without session, known CSA-ALT from ECM (1; not 2 = only words arrived without analyzed ECM, nor -1 or 0), with a VideoGuard
 * CAID in program, software decryption ready (library, module with 3 protocol and extended words), no CI module placed on
 * service and a receiver on which early start is allowed (board). Otherwise the current path remains.
 *
 * SCS0612A (06.12.2026, AS559 support, Vu+ Solo2 with 0.8.0): early start only on HiSilicon (board = true only under
 * HAVE_HISILICON, in servicedvb.cpp). On Broadcom the receiver crashed at every wake from standby on a known CSA-ALT
 * channel (3 from 3): Oops in Vu+ driver (NEXUS_Playpump_ClosePidChannel <- bcm7335_demux_release_priv, memory freed) at
 * 0,27 s after the decoder started (deduced from log: early start, channel was known CSA-ALT in the same process and decoder
 * started once, without VIDEO_STOP before). The usual path (decoder first on board, stopped with VIDEO_STOP and AUDIO_STOP,
 * then loop) worked on the same receiver at every zap; early start was never seen working on a Broadcom. There the loop
 * releases its decoder without stops (iTSMPEGDecoder::freeDecoder), and the driver seems to remain with the trace of the
 * old playpump; the exact cause in the driver is not proven, so the guard is on the entire Broadcom.
 *
 * Written from scratch for the HD Satelit image.
 */
#ifndef __lib_service_hdssoftcsapornire_h
#define __lib_service_hdssoftcsapornire_h

#include <stdint.h>

namespace hdssoftcsa
{

/* CSA-ALT exists only at VideoGuard (CAID 0x09xx) */
inline bool videoGuard(uint16_t caid)
{
	return (caid >> 8) == 0x09;
}

/* ECM PID from PMT; in the program from cached PIDs it is unknown (-1) */
inline bool pidEcmBun(int pid)
{
	return pid > 0 && pid < 0x1fff;
}

struct Pornire
{
	bool principal;   /* main window */
	bool fisier;      /* recording or file */
	bool flux;        /* flux http */
	bool timeshift;   /* timeshift buffer is playing */
	bool decodor;     /* decoder already exists */
	bool sesiune;     /* session SoftCSA already exists */
	int csa_alt;      /* eDVBCSASession::cachedCsaAlt: -1 unknown, 0 no, 1 CSA-ALT */
	bool videoguard;  /* program has a CAID VideoGuard (from PMT or channel list) */
	bool gata;        /* eDVBCAHandler::softCsaReady */
	bool ci;          /* a CI module is assigned to the service (eDVBCIInterfaces::isHandlerAssigned) */
	bool placa;       /* receiver receives early start (SCS0612A: only HiSilicon) */
	Pornire(): principal(false), fisier(false), flux(false), timeshift(false), decodor(false), sesiune(false),
		csa_alt(-1), videoguard(false), gata(false), ci(false), placa(false) {}
};

/* loop starts before the decoder, without PMT and without ECM */
inline bool pornesteDevreme(const Pornire &p)
{
	return p.principal && !p.fisier && !p.flux && !p.timeshift && !p.decodor && !p.sesiune && p.csa_alt == 1
		&& p.videoguard && p.gata && !p.ci && p.placa;
}

/* all other conditions are met, but the receiver does not receive early start: a line in the log says the
   service takes the usual path due to guard (test on Vu+ after build) */
inline bool opritaDePlaca(const Pornire &p)
{
	if (p.placa)
		return false;
	Pornire q = p;
	q.placa = true;
	return pornesteDevreme(q);
}

/* early started loop (from channel memory, without any ECM of this zap) stops when the incoming PMT has no ECM
   VideoGuard: channel cannot be CSA-ALT now, decoder switches back to live demux. A loop started from this
   zap's ECM remains as before. */
inline bool inapoiPePlaca(bool pmt_venit, bool bucla_devreme, bool are_ecm_videoguard)
{
	return pmt_venit && bucla_devreme && !are_ecm_videoguard;
}

}

#endif
