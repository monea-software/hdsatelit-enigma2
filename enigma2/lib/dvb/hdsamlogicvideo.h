/* Copyright (C) 2026 moneasoftware.com & hdsatelit.com
 * SPDX-License-Identifier: GPL-2.0-only */
#ifndef __lib_dvb_hdsamlogicvideo_h
#define __lib_dvb_hdsamlogicvideo_h

/* GT Media GT Combo / GTX Combo (configure.ac: HAVE_HDS_AMLOGIC): main decoder video for live TV and playback.
   A worker thread reads video PES packets from demux (TAP filter on video PID) and feeds them frame by frame to
   the Amlogic frame device (constants and math in hdsamlogicframe.h). Audio, tsync clock, and volume stay
   on the Dreambox One/Two path (hdsdreammeson.h). */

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
	/* decoder adapter and demux (known to eDVBVideo: eDVBDemux friend) */
	eHdsAmlogicVideo(int adaptor, int demux);
	~eHdsAmlogicVideo();

	/* starts video playback for specified PID and enigma2 stream type (decoder.h); returns 0 or -errno (-ENOTSUP: unsupported type) */
	int start(int pid, int tip);
	void stop();
	bool activ() const { return m_pid >= 0; }
	/* flush queued frames (playback seeking): reopen decoder on same PID */
	void reporneste();
	/* pause video (pause in timeshift and playback) */
	void pauza(bool da);
	/* displayed video PTS, 33-bit; -1 until first frame is displayed */
	int getPTS(int64_t &acum);
};

#endif
