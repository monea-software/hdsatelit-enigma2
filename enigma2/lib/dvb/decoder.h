/* Modified by moneasoftware.com and hdsatelit.com, 2026 */
#ifndef __decoder_h
#define __decoder_h

#include <lib/base/object.h>
#include <lib/dvb/demux.h>
#include <lib/dvb/hdspozitiepauza.h>

class eSocketNotifier;
#if HAVE_HDS_PCDEC
class eHdsPcSession;
#endif
#ifdef HAVE_HDS_AMLOGIC
class eHdsAmlogicVideo;
#endif

class eDVBAudio: public iObject
{
	DECLARE_REF(eDVBAudio);
private:
	ePtr<eDVBDemux> m_demux;
	int m_fd, m_fd_demux, m_dev, m_is_freezed;
	bool m_hds_start_failed = false;
public:
	enum { aMPEG, aAC3, aDTS, aAAC, aAACHE, aLPCM, aDTSHD, aDDP }; /* equal to audioStream from pmt.h */
	eDVBAudio(eDVBDemux *demux, int dev);
	enum { aMonoLeft, aStereo, aMonoRight };
	void setChannel(int channel);
	void stop();
#if HAVE_DVB_API_VERSION < 3
	int setPid(int pid, int type);
	int startPid();
	int start();
	int stopPid();
#else
	int startPid(int pid, int type);
#endif
#if HAVE_DVB_API_VERSION < 3 || HAVE_HISILICON
	int setAVSync(int val);
#endif
	void flush();
	void freeze();
	void unfreeze();
	bool startFailed() const { return m_hds_start_failed; }
#if HAVE_HISILICON
	static bool reapplyCiAc3();
#endif
	int getPTS(pts_t &now);
	virtual ~eDVBAudio();
};

class eDVBVideo: public iObject, public sigc::trackable
{
	bool m_fcc_video = false;
	bool m_stopped = false;
	DECLARE_REF(eDVBVideo);
private:
	ePtr<eDVBDemux> m_demux;
	int m_fd, m_fd_demux, m_dev;
#if HAVE_DVB_API_VERSION < 3
	m_fd_video;
#endif
	int m_is_slow_motion, m_is_fast_forward, m_is_freezed;
	ePtr<eSocketNotifier> m_sn;
	void video_event(int what);
	sigc::signal<void(struct iTSMPEGDecoder::videoEvent)> m_event;
	int m_width, m_height, m_framerate, m_aspect, m_progressive, m_gamma;
#if HAVE_HISILICON_LIBREADER
	/* the aspect of the picture followed from /proc/stb/vmpeg/N/aspect (decoder.cpp, hdsaspectdvb) */
	ePtr<eTimer> m_hds_aspect_timer;
	int m_hds_aspect_pending;
	void hdsFollowAspect();
#endif
#ifdef HAVE_DREAMBOX_MESON
	/* Dreambox One/Two: the size, rate and scan read again after the start (decoder.cpp, hdsdreammeson) */
	ePtr<eTimer> m_hds_meson_timer;
	int m_hds_meson_citiri;
	bool m_hds_meson_marime_trimisa;
	void hdsMesonMarime();
#endif
#ifdef HAVE_HDS_AMLOGIC
	/* GT Media GT Combo / GTX Combo: the live picture of decoder 0 through the Amlogic frame device (hdsamlogicvideo) */
	eHdsAmlogicVideo *m_hds_amlogic;
#endif
public:
	/* driver numbering (VIDEO_SET_STREAMTYPE), equal to videoStream from pmt.h and to the VIDEO_STREAMTYPE_* values from decoder.cpp;
	   only exception: H265_HEVC reaches the Dreambox driver as 22 (decoder.cpp, HAVE_DREAMBOX_AV) */
	enum { MPEG2, MPEG4_H264, VC1 = 3, MPEG4_Part2, VC1_SM, MPEG1, H265_HEVC, CAVS = 16 };
	eDVBVideo(eDVBDemux *demux, int dev);
	void setFCCVideo(bool enabled) { m_fcc_video = enabled; }
	void stop();
#if HAVE_DVB_API_VERSION < 3
	int setPid(int pid);
	int startPid();
	int start();
	int stopPid();
#else
	int startPid(int pid, int type=MPEG2);
#endif
	void flush();
	void freeze();
	int setSlowMotion(int repeat);
	int setFastForward(int skip);
	void unfreeze();
#ifdef HAVE_DREAMBOX_MESON
	void hdsMesonReiaDupaDerulare();
#endif
	int getPTS(pts_t &now);
	long long getVideoFrameCount();
	virtual ~eDVBVideo();
	RESULT connectEvent(const sigc::slot<void(struct iTSMPEGDecoder::videoEvent)> &event, ePtr<eConnection> &conn);
	int getWidth();
	int getHeight();
	int getProgressive();
	int getFrameRate();
	int getAspect();
	int getGamma();
};

class eDVBPCR: public iObject
{
	DECLARE_REF(eDVBPCR);
private:
	ePtr<eDVBDemux> m_demux;
	int m_fd_demux, m_dev;
public:
	eDVBPCR(eDVBDemux *demux, int dev);
#if HAVE_DVB_API_VERSION < 3
	int setPid(int pid);
	int startPid();
#else
	int startPid(int pid);
#endif
	void stop();
	virtual ~eDVBPCR();
};

class eDVBTText: public iObject
{
	DECLARE_REF(eDVBTText);
private:
	ePtr<eDVBDemux> m_demux;
	int m_fd_demux, m_dev;
public:
	eDVBTText(eDVBDemux *demux, int dev);
	int startPid(int pid);
	void stop();
	virtual ~eDVBTText();
};

class eTSMPEGDecoder: public sigc::trackable, public iTSMPEGDecoder
{
	bool m_fcc_video = false;
	DECLARE_REF(eTSMPEGDecoder);
private:
	static int m_pcm_delay;
	static int m_ac3_delay;
	static int m_audio_channel;
	std::string m_radio_pic;
	ePtr<eDVBDemux> m_demux;
	ePtr<eDVBAudio> m_audio;
	ePtr<eDVBVideo> m_video;
	ePtr<eDVBPCR> m_pcr;
	ePtr<eDVBTText> m_text;
	int m_vpid, m_vtype, m_apid, m_atype, m_pcrpid, m_textpid;
	enum
	{
		changeVideo = 1, 
		changeAudio = 2, 
		changePCR   = 4,
		changeText  = 8,
		changeState = 16,
	};
	int m_changed, m_decoder;
	int m_state;
#if HAVE_HDS_PCDEC
	eHdsPcSession *m_hds_pc = nullptr; /* PCX1112A: computer software decoder */
#if HDS_CALCULATOR
	ePtr<iServiceScrambled> m_hds_descrambler;
#endif
#endif
#ifdef HAVE_DREAMBOX_MESON
	int m_hds_meson_state = -1;
#endif
	int m_ff_sm_ratio;
	hdsPozitiePauza m_hds_pauza_video, m_hds_pauza_audio;
	template<class T> RESULT hdsCeas(T &decodor, const char *comanda, int pid, int tip, hdsPozitiePauza &pauza, pts_t &pts);
	int setState();
	ePtr<eConnection> m_demux_event_conn;
	ePtr<eConnection> m_video_event_conn;
	
	void demux_event(int event);
	void video_event(struct videoEvent);
	sigc::signal<void(struct videoEvent)> m_video_event;
	int m_video_clip_fd;
	ePtr<eTimer> m_showSinglePicTimer;
	void finishShowSinglePic(); // called by timer
public:
	enum { pidNone = -1 };
	eTSMPEGDecoder(eDVBDemux *demux, int decoder);
	virtual ~eTSMPEGDecoder();
#if HDS_CALCULATOR
	/* LNX3112A: see eHdsPcSession::setDescrambler; given before the decoder starts */
	void setHdsDescrambler(ePtr<iServiceScrambled> descrambler);
#endif
	RESULT setVideoPID(int vpid, int type);
	void setFCCVideo(bool enabled) override { m_fcc_video = enabled; }
	int hdsReapplyPid(bool audio) override;
	int hdsResumeAfterRaw(int vpid);
	RESULT setAudioPID(int apid, int type);
#if HAVE_HISILICON
	RESULT restartCiAudio(int pid) override;
#endif
	RESULT setAudioChannel(int channel);
	int getAudioChannel();
	RESULT setPCMDelay(int delay);
	int getPCMDelay() { return m_pcm_delay; }
	RESULT setAC3Delay(int delay);
	int getAC3Delay() { return m_ac3_delay; }
	RESULT setSyncPCR(int pcrpid);
	RESULT setTextPID(int textpid);
	RESULT setSyncMaster(int who);
	
		/*
		The following states exist:
		
		 - stop: data source closed, no playback
		 - pause: data source active, decoder paused
		 - play: data source active, decoder consuming
		 - decoder fast forward: data source linear, decoder drops frames
		 - trickmode, highspeed reverse: data source fast forwards / reverses, decoder just displays frames as fast as it can
		 - slow motion: decoder displays frames multiple times
		*/
	enum {
		stateStop,
		statePause,
		statePlay,
		stateDecoderFastForward,
		stateTrickmode,
		stateSlowMotion
	};
	RESULT set(); /* just apply settings, keep state */
	RESULT play(); /* -> play */
	RESULT pause(); /* -> pause */
	RESULT setFastForward(int frames_to_skip); /* -> decoder fast forward */
	RESULT setSlowMotion(int repeat); /* -> slow motion **/
	RESULT setTrickmode(); /* -> highspeed fast forward */

	RESULT flush();
	RESULT showSinglePic(const char *filename);
	RESULT setRadioPic(const std::string &filename);
#if HAVE_HISILICON
#else
	/* SoftCSA loop (iTSMPEGDecoder::freeDecoder; HiSilicon keeps the empty one, its stop is probed with the loop): the
	   filters of the playback demux go by closing their descriptors (the destructors of eDVBVideo, eDVBAudio, eDVBPCR
	   and eDVBTText only close), without DMX_STOP; the destructor of this decoder then finds nothing to stop (the
	   pointers are 0 and it sets every PID to none, so setState sends no command) */
	void freeDecoder()
	{
		m_video_event_conn = 0;
		m_demux_event_conn = 0;
		m_video = 0;
		m_audio = 0;
		m_pcr = 0;
		m_text = 0;
		m_changed = 0;
	}
#endif
		/* what 0=auto, 1=video, 2=audio. */
	RESULT getPTS(int what, pts_t &pts);
	long long getVideoFrameCount() override;
	RESULT connectVideoEvent(const sigc::slot<void(struct videoEvent)> &event, ePtr<eConnection> &connection);
	int getVideoWidth();
	int getVideoHeight();
	int getVideoProgressive();
	int getVideoFrameRate();
	int getVideoAspect();
	int getVideoGamma();
	static RESULT setHwPCMDelay(int delay);
	static RESULT setHwAC3Delay(int delay);
};

#endif
