/* Modified by moneasoftware.com and hdsatelit.com, 2026 */
#ifndef __servicedvb_h
#define __servicedvb_h

#include <lib/service/iservice.h>
#include <lib/dvb/idvb.h>

#include <lib/dvb/pmt.h>
#include <lib/dvb/eit.h>
#include <lib/dvb/subtitle.h>
#include <lib/service/hdssubtitrareceas.h>
#include <lib/service/hdssubtitraresincron.h>
#include <lib/service/hdsjurnalzap.h>
#include <lib/dvb/teletext.h>
#include <lib/dvb/radiotext.h>
#include <lib/base/filepush.h>
#include <lib/dvb/csasession.h>
#include <lib/service/servicedvbsoftdecoder.h>

class eStaticServiceDVBInformation;
class eStaticServiceDVBBouquetInformation;

void hdsSetAITReading(bool enabled);

class eServiceFactoryDVB: public iServiceHandler
{
	DECLARE_REF(eServiceFactoryDVB);
	ePtr<eStaticServiceDVBInformation> m_StaticServiceDVBInfo;
	ePtr<eStaticServiceDVBBouquetInformation> m_StaticServiceDVBBouquetInfo;
public:
	eServiceFactoryDVB();
	virtual ~eServiceFactoryDVB();
	enum { id = 0x1 };

		// iServiceHandler
	RESULT play(const eServiceReference &, ePtr<iPlayableService> &ptr);
	RESULT record(const eServiceReference &, ePtr<iRecordableService> &ptr);
	RESULT list(const eServiceReference &, ePtr<iListableService> &ptr);
	RESULT info(const eServiceReference &, ePtr<iStaticServiceInformation> &ptr);
	RESULT offlineOperations(const eServiceReference &, ePtr<iServiceOfflineOperations> &ptr);
private:
	RESULT lookupService(ePtr<eDVBService> &ptr, const eServiceReference &ref);
};

class eBouquet;

class eDVBServiceList: public iListableService, public iMutableServiceList
{
	DECLARE_REF(eDVBServiceList);
public:
	virtual ~eDVBServiceList();
	PyObject *getContent(const char* formatstr, bool sorted=false);
	RESULT getContent(std::list<eServiceReference> &list, bool sorted=false);
	int hdsChannelNumber(const eServiceReference &ref, int limit);
	RESULT getNext(eServiceReference &ptr);
	inline int compareLessEqual(const eServiceReference &a, const eServiceReference &b);
	
	RESULT startEdit(ePtr<iMutableServiceList> &);
	RESULT flushChanges();
	RESULT addService(eServiceReference &ref, eServiceReference before);
	RESULT removeService(eServiceReference &ref);
	RESULT moveService(eServiceReference &ref, int pos);
	RESULT setListName(const std::string &name);
private:
	RESULT startQuery();
	eServiceReference m_parent;
	friend class eServiceFactoryDVB;
	eDVBServiceList(const eServiceReference &parent);
	ePtr<iDVBChannelListQuery> m_query;
	
	bool m_editing;
	eBouquet *editableBouquet();
};

inline int eDVBServiceList::compareLessEqual(const eServiceReference &a, const eServiceReference &b)
{
	return m_query->compareLessEqual((const eServiceReferenceDVB&)a, (const eServiceReferenceDVB&)b);
}

class eDVBServiceBase: public iFrontendInformation
{
protected:
	eDVBServicePMTHandler m_service_handler;
public:
		// iFrontendInformation
	int getFrontendInfo(int w);
	PyObject *getFrontendData();
	PyObject *getFrontendStatus();
	PyObject *getTransponderData(bool);
	PyObject *getAll(bool original); // a sum of getFrontendData/Status/TransponderData
};

class eSubtitleWidget;
class eHdsFluxHttp;

class eDVBServicePlay: public eDVBServiceBase,
		public iPlayableService, public iPauseableService, 
		public iSeekableService, public sigc::trackable, public iServiceInformation, 
		public iAudioTrackSelection, public iAudioChannelSelection,
		public iSubserviceList, public iTimeshiftService,
		public iCueSheet, public iSubtitleOutput, public iAudioDelay,
		public iRdsDecoder, public iStreamableService, public iTapService
{
	DECLARE_REF(eDVBServicePlay);
public:
	virtual ~eDVBServicePlay();

		// iPlayableService
	RESULT connectEvent(const sigc::slot<void(iPlayableService*, int)> &event, ePtr<eConnection> &connection);
	RESULT start();
	RESULT stop();
	RESULT setTarget(int target);
	
	RESULT seek(ePtr<iSeekableService> &ptr);
	RESULT pause(ePtr<iPauseableService> &ptr);
	RESULT info(ePtr<iServiceInformation> &ptr);
	RESULT audioChannel(ePtr<iAudioChannelSelection> &ptr);
	RESULT audioTracks(ePtr<iAudioTrackSelection> &ptr);
	RESULT frontendInfo(ePtr<iFrontendInformation> &ptr);
	RESULT subServices(ePtr<iSubserviceList> &ptr);
	RESULT timeshift(ePtr<iTimeshiftService> &ptr);
	RESULT tap(ePtr<iTapService> &ptr) override;
	bool startTapToFD(int fd, const std::vector<int> &pids, int packetSize = 188) override;
	void stopTapToFD() override;
	RESULT cueSheet(ePtr<iCueSheet> &ptr);
	RESULT subtitle(ePtr<iSubtitleOutput> &ptr);
	RESULT audioDelay(ePtr<iAudioDelay> &ptr);
	RESULT rdsDecoder(ePtr<iRdsDecoder> &ptr);
	RESULT keys(ePtr<iServiceKeys> &ptr) { ptr = 0; return -1; }
	RESULT streamed(ePtr<iStreamedService> &ptr) { ptr = 0; return -1; }

		// iPauseableService
	RESULT pause();
	RESULT unpause();
	RESULT setSlowMotion(int ratio);
	RESULT setFastForward(int ratio);

		// iSeekableService
	RESULT getLength(pts_t &len);
	RESULT seekTo(pts_t to);
	RESULT seekRelative(int direction, pts_t to);
	RESULT getPlayPosition(pts_t &pos);
	RESULT setTrickmode(int trick=0);
	RESULT isCurrentlySeekable();

		// iServiceInformation
	RESULT getName(std::string &name);
	RESULT getEvent(ePtr<eServiceEvent> &evt, int nownext);
	int getInfo(int w);
	std::string getInfoString(int w);
	PyObject *getInfoObject(int w);

		// iAudioTrackSelection	
	int getNumberOfTracks();
	RESULT selectTrack(unsigned int i);
	RESULT getTrackInfo(struct iAudioTrackInfo &, unsigned int n);
	int getCurrentTrack();

		// iAudioChannelSelection	
	int getCurrentChannel();
	RESULT selectChannel(int i);

		// iRdsDecoder
	std::string getText(int i=0);
	void showRassSlidePicture();
	void showRassInteractivePic(int page, int subpage);
	ePyObject getRassInteractiveMask();

		// iSubserviceList
	int getNumberOfSubservices();
	RESULT getSubservice(eServiceReference &subservice, unsigned int n);

		// iTimeshiftService
	RESULT startTimeshift();
	RESULT stopTimeshift(bool swToLive=true);
	int isTimeshiftActive();
	bool isTimeshiftEnabled() const override;
	RESULT activateTimeshift();
	RESULT setNextPlaybackFile(const char *fn);

		// iCueSheet
	PyObject *getCutList();
	void setCutList(SWIG_PYOBJECT(ePyObject));
	void setCutListEnable(int enable);
	
		// iSubtitleOutput
	RESULT enableSubtitles(eWidget *parent, SWIG_PYOBJECT(ePyObject) entry);
	RESULT disableSubtitles(eWidget *parent);
	PyObject *getSubtitleList();
	PyObject *getCachedSubtitle();
	RESULT setExternalSubtitles(SWIG_PYOBJECT(ePyObject) entries);
	RESULT setExternalSubtitleCues(int index, SWIG_PYOBJECT(ePyObject) cues);
	RESULT setSubtitleDelay(int ms);
	int getSubtitleDelay();
	RESULT setNativeSubtitleDelay(int ms);
	int getNativeSubtitleDelay();
	RESULT setSubtitleSpeed(double factor);
	double getSubtitleSpeed();
	RESULT setSubtitleClockPaused(int paused);
	int getSubtitleClockPaused();
	int getSubtitleClock();
	RESULT jumpSubtitle(int direction);
	std::string getSubtitleCueText(int which);

		// iAudioDelay
	int getAC3Delay();
	int getPCMDelay();
	void setAC3Delay(int);
	void setPCMDelay(int);
	
		// iStreamableService
	RESULT stream(ePtr<iStreamableService> &ptr);
	ePtr<eHdsTapProgram> nativeStreamData() override;
	PyObject *getStreamingData();

protected:
	friend class eServiceFactoryDVB;
	eServiceReference m_reference;
	
	ePtr<eDVBService> m_dvb_service;
	
	ePtr<iTSMPEGDecoder> m_decoder;
	int m_is_primary;
	int m_hds_video_target;
	int m_have_video_pid;
	int m_tune_state;
	
		/* in timeshift mode, we essentially have two channels, and thus pmt handlers. */
	eDVBServicePMTHandler m_service_handler_timeshift;
	eDVBServiceEITHandler m_event_handler;
		/* -1 until the first selectAudioStream(): getLiveBitrate(true) may be asked before it */
	int m_current_audio_pid = -1;
	
	eDVBServicePlay(const eServiceReference &ref, eDVBService *service);
	
		/* events */
	void gotNewEvent();
	
	virtual void serviceEvent(int event);
	void hdsInfoLiveReady();
	std::string m_nameBeforeSDT;
	void sdtApplied();
	void hdsAITChangedOnService(bool enabled);
	void hdsEtapaZap(int etapa, long long t);
	void serviceEventTimeshift(int event);
	sigc::signal<void(iPlayableService*, int)> m_event;
	
		/* pvr */
	int m_is_pvr, m_is_paused, m_timeshift_enabled, m_timeshift_active, m_timeshift_changed;
	unsigned int m_hds_speech_epoch = 0;

 ePtr<eDVBAllocatedDemux> m_hds_speech_demux;
 ePtr<iDVBPESReader> m_hds_speech_reader;
 ePtr<eConnection> m_hds_speech_read_conn;
 std::shared_ptr<HdsVorbireTs> m_hds_speech_copy;
 sigc::connection m_hds_speech_release;
 int m_hds_speech_pid = -1;
 bool m_hds_speech_cedat = false;
 void hdsStopSpeechPES();
 void hdsReleaseSpeechPES();
 void hdsSpeechPESData(const __u8 *data, int size);

	bool m_hds_speech_started = false;
	void hdsSpeechChanged();
	iDVBDemux *m_hds_speech_demux_seen = 0;
	bool m_hds_speech_loop_seen = false;
	void hdsSpeechObserve();
		/* a live stream over HTTP (a local relay, http://127.0.0.1:..., or a type 1 channel with an http:// address
		   on the network, as eHttpStream in OE-Alliance): a playback channel fed by eHdsFluxHttp, without the file
		   parts of a recording (meta, cuts, eit, seeking, pause, bookmarks) */
	int m_is_stream;
	ePtr<eHdsFluxHttp> m_hds_http;
	int m_first_program_info;
	bool m_hds_amana_gui, m_hds_seekable_amana;
	bool m_hds_tuned_amana;
	
	std::string m_timeshift_file, m_timeshift_file_next;
	int m_timeshift_fd = -1;
	void eraseTimeshiftFile();
	ePtr<iDVBDemux> m_decode_demux;

	int m_current_audio_stream;
	int selectAudioStream(int n = -1);
		/* processor equalizer (lib/service/hdsegalizator.h): service audio passes through the processor, and the radio image
		   is sent once per service, because without a track started on the board, the decoder no longer shows it by itself */
	bool m_hds_sunet_procesor, m_hds_poza_radio;
		/* audio sent to another program (setQpipMode of plugins, getInfoObject sHdsServiceAudioOff/On): selectAudioStream leaves
		   the board decoder without audio PID and the equalizer without audio; it remains across PMT restarts and timeshift */
	bool m_hds_sunet_cedat;
#if HAVE_HISILICON
	sigc::connection m_hds_audio_watch;
	bool m_hds_audio_explicit = false;
	void hdsWatchAudio();
	void hdsAudioChanged();
#endif
	void hdsCedeazaSunetul(bool cedat);
	void hdsReaplicaSunetul();
	void hdsPozaRadio(int vpid);
		/* The previous online radio releases ALSA/audio0 on its worker. Keep decoder commands on the main loop,
		   but postpone them until both audio paths have released the device (including a slow GStreamer stop). */
	ePtr<eTimer> m_hds_radio_eliberare;
	bool m_hds_radio_asteapta, m_hds_radio_decoder_amanat, m_hds_radio_seekable_amanat, m_hds_radio_renunta;
	long long m_hds_radio_de_la;
	enum { HDS_RADIO_ELIBERARE_MS = 3000 };
	bool hdsAmanaDupaRadio(bool decoder, bool seekable = false);
	void hdsRadioEliberat();
#if HAVE_HISILICON
	int m_ci_ac3_pid = -1, m_ci_ac3_checks = 0;
	void hdsCiAc3Startup();
		/* a channel that starts no decoder (the tuning failed) shows a black still picture (a radio channel its radio
		   picture) instead of the last picture of the channel before; hdsEcranNegru in servicedvb.cpp */
	ePtr<iTSMPEGDecoder> m_hds_negru;
	ePtr<eTimer> m_hds_negru_timer;
	int m_hds_negru_incercari;
	void hdsEcranNegru();
	void hdsEcranNegruOprit();
	int m_hds_ci_audio_pid = -1, m_hds_ci_checks = 0;
	pts_t m_hds_ci_audio_pts = 0;
	bool hdsWaitCiAudio(const eDVBServicePMTHandler::program &program, pts_t video);
#endif
		/* equalizer for TV channels: image PTS sent to the engine at 100 ms (hdsCeasImagine) */
	ePtr<eTimer> m_hds_ceas_imagine;
	int m_hds_ceas_erori;
	void hdsCeasImagine();
		/* channel change log (lib/service/hdsjurnalzap.h) */
	hdsjzap::Zap m_hds_zap;
	bool m_hds_after_raw = false, m_hds_raw_checked = false;
	int m_hds_raw_pid = -1;
	ePtr<eTimer> m_hds_raw_timer;
	void hdsArmRawResume(const eDVBServicePMTHandler::program &program);
	void hdsRawResume();
	long long m_soft_cw_after_ms = 0;
	unsigned long m_hds_relay_epoch = 0;
	uint64_t m_hds_relay_served = 0;
	long long m_hds_relay_last = 0;
	int m_hds_relay_ticks = -1, m_hds_relay_still = 0, m_hds_relay_pid = -1;
	void hdsArmRelayStartup(int vpid);
	void hdsRelayStartup();
	ePtr<eTimer> m_hds_ca_start_timer;
	bool m_hds_ca_start_armed = false, m_hds_ca_start_checked = false, m_hds_ca_start_done = false;
	pts_t m_hds_ca_start_pts = 0;
	void hdsArmCaStartup(bool crypted);
	void hdsCaStartup();
	sigc::connection m_hds_ca_stall;
	void hdsCaStall(const std::string &ref, int expected);
	RESULT setFastForward_internal(int ratio, bool final_seek=false);
		/* the decoder of a recording or of the timeshift buffer paused (true) or playing (false): told to the playback
		   channel (iDVBPVRChannel::setPlaybackPaused) */
	void playbackPaused(bool paused);
	void playbackTrick(bool trick);
	
	/* A worker may still hold the service after a zap. */
	eSingleLock m_tapLock;
	bool m_tapClosed = false;
	int m_tapFd = -1;
	ePtr<iDVBTSRecorder> m_tapRecorder;
	void releaseTap(bool closing);

		/* timeshift */
	ePtr<iDVBTSRecorder> m_record;
	ePtr<eConnection> m_timeshift_record_connection;
	void timeshiftRecordEvent(int event);
	std::set<int> m_pids_active;

	void updateTimeshiftPids();
	void switchToLive();

	void resetTimeshift(int start);
	void switchToTimeshift();

	virtual void updateDecoder(bool sendSeekableStateChanged=false);
	virtual void decoderCreated() {}
	virtual void acquireDecodeDemux(eDVBServicePMTHandler &handler) { handler.getDecodeDemux(m_decode_demux); }

		/* SoftCSA (lib/dvb/csasession.h, lib/service/servicedvbsoftdecoder.h): a CSA-ALT service of the main window,
		   descrambled in software. The session is made at the first PMT with a VideoGuard ECM, when software
		   descrambling can work (eDVBCAHandler::softCsaReady); it turns itself on from the ECM (CSA-ALT) and then the
		   decoder plays from the loop m_soft_decoder (m_soft_active). m_soft_proba: the loop test, any live service
		   through the loop without descrambling (the file /tmp/hds-softcsa-bucla at the first PMT). The timeshift
		   recorder gets its own session (m_timeshift_csa_session), never the one of the loop. A service known as CSA-ALT
		   since the interface started gets the session and the loop before its first decoder (lib/service/
		   hdssoftcsapornire.h), without waiting for the PMT and the ECM. */
		/* live bitrate of the video and the audio PID, see sVideoBitrate / sAudioBitrate (lib/dvb/demux.h,
		   eDVBBitrateCounter). Nothing is counted until a skin asks for it. */
	ePtr<iDVBBitrateCounter> m_vbitrate, m_abitrate;
	int m_vbitrate_pid = -1, m_abitrate_pid = -1;
	bool m_vbitrate_packets = false, m_abitrate_packets = false;	/* the counter counts TS packets (encrypted service) */
	const iDVBDemux *m_bitrate_demux = nullptr;	/* the demux the counters were created on, only compared */
	bool m_bitrate_failed = false;
	int getLiveBitrate(bool audio);
	void releaseLiveBitrate();
	void releaseDemuxBitrate();
		/* BR2: a recorder counts the payload of the two PIDs (iDVBTSRecorder::setCountPID): the recorder of the SoftCSA
		   loop (eDVBSoftDecoder::setCountPID), or on HiSilicon, for an encrypted service without the loop, a counting
		   recorder of our own (iDVBDemux::createCountingRecorder, PID 0 + the PIDs into /dev/null), given back
		   RECORDER_IDLE_MS after the last query. One measuring window per slot (0 video, 1 audio) for both. */
	bool m_loop_bitrate = false;
	ePtr<iDVBTSRecorder> m_bitrate_rec;
	int m_bitrate_rec_fd = -1;
	int m_bitrate_rec_pid[2] = {-1, -1};
	ePtr<eTimer> m_bitrate_rec_timer;
	uint64_t m_rec_bytes[2] = {0, 0};
	int64_t m_rec_us[2] = {0, 0};
	int m_rec_kbps[2] = {0, 0};
	int recorderKbps(int slot, bool counting, uint64_t bytes);
	int loopBitrate(bool audio, int pid);
	void releaseLoopBitrate();
	int recorderBitrate(iDVBDemux *demux, const eDVBServicePMTHandler::program &program, bool audio, int pid);
	void releaseRecorderBitrate();

	ePtr<eDVBCSASession> m_csa_session, m_timeshift_csa_session;
	ePtr<eDVBSoftDecoder> m_soft_decoder;
	bool m_soft_active, m_soft_proba;
	sigc::connection m_softcam_connected, m_standard_ready;
	void standardCsaReady(const eServiceReferenceDVB &ref);
	void softCsaProgram();
	void softCsaActivated(bool active);
	void softCsaSwitch(bool soft);
	void softCsaReleaseDecoder();
	void softCsaStop();
	
	int m_skipmode;
	int m_fastforward;
	int m_slowmotion;
	
		/* cuesheet */
	
	ePtr<eCueSheet> m_cue;
	
	struct cueEntry
	{
		pts_t where;
		unsigned int what;
		
		bool operator < (const struct cueEntry &o) const
		{
			return where < o.where;
		}
		cueEntry(const pts_t &where, unsigned int what) :
			where(where), what(what)
		{
		}
	};
	
	std::multiset<cueEntry> m_cue_entries;
	int m_cuesheet_changed, m_cutlist_enabled;
	
	void loadCuesheet();
	void saveCuesheet();
	
	void cutlistToCuesheet();
	
	eSubtitleWidget *m_subtitle_widget;
	
		/* teletext subtitles */
	ePtr<eDVBTeletextParser> m_teletext_parser;
	void newSubtitlePage(const eDVBTeletextSubtitlePage &p);
	ePtr<eConnection> m_new_subtitle_page_connection;
	template <class Page> struct NativePage: public Page
	{
		int64_t arrival_ms;
		NativePage(const Page &p, int64_t now): Page(p), arrival_ms(now) {}
	};
	std::list<NativePage<eDVBTeletextSubtitlePage> > m_subtitle_pages;
	
		/* dvb subtitles */
	ePtr<eDVBSubtitleParser> m_subtitle_parser;
	void newDVBSubtitlePage(const eDVBSubtitlePage &p);
	ePtr<eConnection> m_new_dvb_subtitle_page_connection;
	std::list<NativePage<eDVBSubtitlePage> > m_dvb_subtitle_pages;

	ePtr<eTimer> m_subtitle_sync_timer;
	void checkSubtitleTiming();
		/* when the first page is shown: lib/service/hdssubtitraresincron.h (paused: nothing; playback from a file:
		   a wider window, a quiet time after the decoder starts, a jump and PLAY, a short wait for a missing PTS) */
	int64_t m_subtitle_liniste_pana_ms;
	int64_t m_subtitle_fara_pts_de_la_ms;
	int m_native_subtitle_delay_ms;
		/* the decoder is paused (PAUSE), not fast forward or slow motion */
	bool hdsRedareOprita() const { return m_is_paused && !m_fastforward && !m_slowmotion; }
		/* a recording or the timeshift buffer is played (not a channel, not a network stream) */
	bool hdsRedareDinFisier() const { return m_timeshift_active || (m_is_pvr && !m_is_stream); }
		/* the PTS of the decoder is not trusted for ms from now (playback from a file only) */
	void hdsSubtitrareLiniste(int ms);

		/* subtitle files (Components/HdsSubtitrariInternet/tv.py): their lines on their own clock
		   (lib/service/hdssubtitrareceas.h), shown as text pages like the files of servicemp3 */
	struct externalSubtitle
	{
		std::string name, language;
		int type, flags;
		bool loaded;
		std::vector<eHdsReplicaExterna> cues;
	};
	std::vector<externalSubtitle> m_external_subtitles;
	int m_external_active;		/* index in m_external_subtitles, -1 = teletext, DVB or nothing */
	ePtr<eTimer> m_external_timer;
	std::vector<int> m_external_shown;	/* the lines on screen now */
	int m_subtitle_delay_ms;
	double m_subtitle_speed;
	eHdsCeasSubtitrare m_external_clock;
	int m_external_timeshift;	/* timeshift state at the last reading of the clock */
	int64_t externalClock();
	int64_t externalFileMs();
	void externalTick();
	void showExternalCues(const std::vector<int> &cues, int64_t now_ms);

		/* radiotext */
	ePtr<eDVBRdsDecoder> m_rds_decoder;
	ePtr<eConnection> m_rds_decoder_event_connection;
	void rdsDecoderEvent(int);

	ePtr<eConnection> m_video_event_connection;
	void video_event(struct iTSMPEGDecoder::videoEvent);

	virtual ePtr<iTsSource> createTsSource(eServiceReferenceDVB &ref);
};

class eStaticServiceDVBBouquetInformation: public iStaticServiceInformation
{
	DECLARE_REF(eStaticServiceDVBBouquetInformation);
	eServiceReference m_playable_service;
public:
	eServiceReference &getPlayableService() { return m_playable_service; }
	RESULT getName(const eServiceReference &ref, std::string &name);
	int getLength(const eServiceReference &ref);
	int isPlayable(const eServiceReference &ref, const eServiceReference &ignore, bool simulate=false);
	RESULT getEvent(const eServiceReference &ref, ePtr<eServiceEvent> &ptr, time_t start_time);
};

#endif
