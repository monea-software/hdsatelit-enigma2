/* Copyright (C) 2026 moneasoftware.com & hdsatelit.com
 * SPDX-License-Identifier: GPL-2.0-only
 * IAT2112A: the subtitles of a live channel whose picture plays a few seconds behind (its own small timeshift buffer,
 * Components/HdsImagineIntarziata.py): the subtitle parsers read the live end of the stream, from the copy that the thread
 * writing the buffer already makes, so the text is known, read and translated before its picture comes. No filter of the
 * driver is opened. The pages keep their PTS and wait in the queue of eDVBServicePlay, as on any playback from a file. */
#ifndef HDS_COADA_SUBTITRARI_H
#define HDS_COADA_SUBTITRARI_H
#include <memory>
#include <string>
#include <vector>
#include <lib/base/ebase.h>
#include <lib/dvb/idemux.h>
#include <lib/dvb/hdsvorbirets.h>

	/* the folder of these buffers (DOSAR in Components/HdsImagineIntarziata.py): a timeshift of the user never uses it */
static inline bool hdsTamponIntarziat(const std::string &file)
{
	return file.find("/hds-intarziat/") != std::string::npos;
}

class eHdsCoadaPES: public iDVBPESReader, public sigc::trackable
{
	DECLARE_REF(eHdsCoadaPES);
public:
	eHdsCoadaPES(const std::shared_ptr<HdsVorbireTs> &copy, eMainloop *context):
		m_copy(copy), m_timer(eTimer::create(context)), m_pid(-1)
	{
		CONNECT(m_timer->timeout, eHdsCoadaPES::poll);
	}
	~eHdsCoadaPES() { stop(); }
	RESULT setBufferSize(int) { return 0; }
	RESULT start(int pid)
	{
		if (pid <= 0 || pid >= 0x1fff)
			return -1;
		m_pid = pid;
		poll(); /* the copy keeps a PID only once it was asked for */
		m_timer->start(POLL_MS, false);
		return 0;
	}
	RESULT stop()
	{
		m_timer->stop();
		if (m_pid > 0)
			m_copy->stop();
		m_pid = -1;
		return 0;
	}
	RESULT connectRead(const sigc::slot<void(const __u8*, int)> &read, ePtr<eConnection> &conn)
	{
		conn = new eConnection(this, m_read.connect(read));
		return 0;
	}
private:
	enum { POLL_MS = 100 }; /* the copy holds 64 KB and forgets the PID after 1 s without a question */
	std::shared_ptr<HdsVorbireTs> m_copy;
	ePtr<eTimer> m_timer;
	int m_pid;
	sigc::signal<void(const __u8*, int)> m_read;
	void poll()
	{
		ePtr<iDVBPESReader> hold(this); /* a page may end the service from its callback */
		std::vector<unsigned char> data;
		bool gap = false;
		if (m_pid > 0 && m_copy->take(m_pid, data, gap) && !data.empty())
			m_read(data.data(), (int)data.size());
	}
};

	/* what the subtitle parsers ask of a demux: PES readers, nothing else */
class eHdsCoadaDemux: public iDVBDemux
{
	DECLARE_REF(eHdsCoadaDemux);
public:
	explicit eHdsCoadaDemux(iDVBTSRecorder *recorder): m_recorder(recorder), m_slot(0) { }
	RESULT createPESReader(eMainloop *context, ePtr<iDVBPESReader> &reader)
	{
		std::shared_ptr<HdsVorbireTs> copy = m_recorder ? m_recorder->subtitleCopy(m_slot) : nullptr;
		if (!copy)
			return -1;
		++m_slot;
		reader = new eHdsCoadaPES(copy, context);
		return 0;
	}
	RESULT createSectionReader(eMainloop *, ePtr<iDVBSectionReader> &) { return -1; }
	RESULT createTSRecorder(ePtr<iDVBTSRecorder> &) { return -1; }
	RESULT getMPEGDecoder(ePtr<iTSMPEGDecoder> &, int) { return -1; }
	RESULT getSTC(pts_t &, int) { return -1; }
	RESULT getCADemuxID(uint8_t &) { return -1; }
	RESULT flush() { return 0; }
	int openDVR(int) { return -1; }
private:
	ePtr<iDVBTSRecorder> m_recorder;
	int m_slot;
};
#endif
