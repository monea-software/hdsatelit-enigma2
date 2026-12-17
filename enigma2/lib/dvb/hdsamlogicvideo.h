/* Copyright (C) 2026 moneasoftware.com & hdsatelit.com
 * SPDX-License-Identifier: GPL-2.0-only */
#ifndef __lib_dvb_hdsamlogicvideo_h
#define __lib_dvb_hdsamlogicvideo_h

/* GT Media GT Combo / GTX Combo (configure.ac: HAVE_HDS_AMLOGIC): imaginea decodorului principal la TV in direct si la
   inregistrari. Un fir citeste pachetele PES ale imaginii din demux (filtru TAP pe PID-ul video) si le da cadru cu cadru
   dispozitivului Amlogic de cadre (numerele si aritmetica in hdsamlogicframe.h). Sunetul, ceasul tsync si volumul
   raman pe calea Dreambox One/Two (hdsdreammeson.h). */

#include <atomic>
#include <stdint.h>
#include <lib/base/thread.h>

class eHdsAmlogicVideo: public eThread
{
	int m_adaptor, m_nr_demux;
	int m_fd_cadre, m_fd_demux;
	int m_pid, m_tip;
	std::atomic<bool> m_opreste;
	std::atomic<int64_t> m_ultim_pts;
	std::atomic<unsigned long> m_cadre, m_esecuri;
	bool m_pauza;

	int deschideDecodorul();
	void inchide();
	bool trimiteCadru(const uint8_t *date, size_t n, int64_t pts);
	void thread();

public:
	/* adaptorul si demuxul decodorului (eDVBVideo le stie: eDVBDemux il are prieten) */
	eHdsAmlogicVideo(int adaptor, int demux);
	~eHdsAmlogicVideo();

	/* porneste imaginea pentru PID-ul si tipul enigma2 dat (decoder.h); 0 sau -errno (-ENOTSUP: tip netrimis) */
	int start(int pid, int tip);
	void stop();
	bool activ() const { return m_pid >= 0; }
	/* goleste cadrele asteptate (derularea unei inregistrari): decodorul se deschide din nou pe acelasi PID */
	void reporneste();
	/* pauza imaginii (pauza in timeshift si la inregistrari) */
	void pauza(bool da);
	/* PTS-ul imaginii aratate, pe 33 de biti; -1 pana la primul cadru aratat */
	int getPTS(int64_t &acum);
};

#endif
