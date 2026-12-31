/*
 * Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 *
 * hdspcsession.h (PCX1112A): software decoder for the computer image (HAVE_HDS_PCDEC). Instead of the decoding board, the
 * enigma2 TS recorder (with SoftCSA decryption) sends the channel's PIDs into a pipe, a thread gives them to GStreamer
 * (appsrc, decodebin: software or VA-API, depending on the computer), and the I420 frame reaches the video layer of the SDL
 * window (gSDLDC::setVideoFrame), under the menu. Sound goes to autoaudiosink (ALSA/PipeWire/WASAPI). Non-enigma2 parts are in
 * hdspcdecoder.h.
 */
#ifndef __lib_dvb_hdspcsession_h
#define __lib_dvb_hdspcsession_h

#include <lib/dvb/demux.h>
#include <lib/dvb/hdspcdecoder.h>
#include <lib/service/iservicescrambled.h>
#include <atomic>
#include <thread>
#include <mutex>

typedef struct _GstElement GstElement;

/* PCX1112A: image of files and IP streams (servicemp3) in the same SDL video layer: a GStreamer bin (videoconvert, I420, appsink); NULL if elements are missing. */
void hdsPcLog(const char *fmt, ...);
GstElement *hdsPcVideoSink();
void hdsPcVideoClear();

/* marimea ultimului cadru video predat ferestrei (0 = niciun cadru); folosita de eTSMPEGDecoder::getVideoWidth/Height pe imaginea pentru PC */
long long hdsPcVideoPts();   /* PTS-ul (90 kHz) al ultimului cadru predat, 0 = niciunul */
int hdsPcVideoWidth();
int hdsPcVideoHeight();

class eHdsPcSession
{
public:
	eHdsPcSession(eDVBDemux *demux);
	~eHdsPcSession();
	/* starts or restarts with the given PIDs (types are those from decoder.h); -1 = none. */
	int play(int vpid, int vtype, int apid, int atype, int pcrpid);
	int pause(bool pe);
	void stop();
#if HDS_CALCULATOR
	/* LNX3112A: the packets are descrambled in the recorder, before the pipe (0 = none). A card of the computer has one demux, so there is no playback demux
	   for the SoftCSA loop (lib/service/servicedvbsoftdecoder.cpp, direct). */
	void setDescrambler(ePtr<iServiceScrambled> descrambler);
#endif
private:
#if HDS_CALCULATOR
	ePtr<iServiceScrambled> m_descrambler;
#endif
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
