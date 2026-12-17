/*
 * Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 *
 * hdspcsession.h (PCX1112A): decodorul software al imaginii pentru calculator (HAVE_HDS_PCDEC). In locul placii de decodare,
 * recorderul TS al enigma2 (cu descifrarea SoftCSA) trimite PID-urile canalului intr-o teava, un fir le da lui GStreamer
 * (appsrc, decodebin: software sau VA-API, dupa ce are calculatorul), iar cadrul I420 ajunge in stratul video al ferestrei
 * SDL (gSDLDC::setVideoFrame), sub meniu. Sunetul merge la autoaudiosink (ALSA/PipeWire/WASAPI). Partile fara enigma2 sunt in
 * hdspcdecoder.h.
 */
#ifndef __lib_dvb_hdspcsession_h
#define __lib_dvb_hdspcsession_h

#include <lib/dvb/demux.h>
#include <lib/dvb/hdspcdecoder.h>
#include <atomic>
#include <thread>
#include <mutex>

typedef struct _GstElement GstElement;

/* PCX1112A: imaginea fisierelor si fluxurilor IP (servicemp3) in acelasi strat video SDL: un bin GStreamer (videoconvert, I420, appsink); NULL daca lipsesc elementele */
void hdsPcLog(const char *fmt, ...);
GstElement *hdsPcVideoSink();
void hdsPcVideoClear();

class eHdsPcSession
{
public:
	eHdsPcSession(eDVBDemux *demux);
	~eHdsPcSession();
	/* porneste sau reporneste cu PID-urile date (tipurile sunt cele din decoder.h); -1 = fara */
	int play(int vpid, int vtype, int apid, int atype, int pcrpid);
	int pause(bool pe);
	void stop();
private:
	ePtr<eDVBDemux> m_demux;
	ePtr<iDVBTSRecorder> m_rec;
	GstElement *m_pipe = nullptr;
	GstElement *m_src = nullptr;
	int m_fd[2] = { -1, -1 };
	std::thread m_thr;
	std::atomic<bool> m_run { false };
	int m_vpid = -1, m_vtype = 0, m_apid = -1, m_atype = 0, m_pcr = -1;
	void fir();
	void pornesteGst();
	void opresteGst();
	static void padAdaugat(GstElement *dec, void *pad, void *self);
};

#endif
