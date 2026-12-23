/* Modified by moneasoftware.com and hdsatelit.com, 2026 */
#ifndef __dvb_dvb_h
#define __dvb_dvb_h

#ifndef SWIG

#include <lib/base/ebase.h>
#include <lib/base/filepush.h>
#include <lib/base/elock.h>
#include <lib/dvb/idvb.h>
#include <lib/dvb/demux.h>
#include <lib/dvb/frontend.h>
#include <lib/dvb/tstools.h>
#include <lib/dvb/esection.h>
#include <lib/dvb/hdsvtuner.h>
#include <lib/dvb/hdsfbclease.h>
#include <connection.h>

#include <map>
#include <string>
#include <vector>
#include <atomic>
#include <pthread.h>

#include <dvbsi++/service_description_section.h>

class eDVBChannel;

	/* we do NOT handle resource conflicts here. instead, the allocateChannel
	   fails, and the application has to see why the channel is allocated
	   (and how to deallocate it). */
class iDVBAdapter;

class eDVBRegisteredFrontend: public iObject, public sigc::trackable
{
	DECLARE_REF(eDVBRegisteredFrontend);
	ePtr<eTimer> disable;
	void closeFrontend()
	{
		if (!m_inuse && m_frontend->closeFrontend()) // frontend busy
			disable->start(60000, true);  // retry close in 60secs
	}
public:
	sigc::signal<void()> stateChanged;
	eDVBRegisteredFrontend(eDVBFrontend *fe, iDVBAdapter *adap)
		:disable(eTimer::create(eApp)), m_adapter(adap), m_frontend(fe), m_inuse(0)
	{
		CONNECT(disable->timeout, eDVBRegisteredFrontend::closeFrontend);
	}
	void dec_use()
	{
		if (!--m_inuse)
		{
			/* emit */ stateChanged();
			disable->start(3000, true);
		}
	}
	void inc_use()
	{
		if (++m_inuse == 1)
		{
			m_frontend->openFrontend();
			/* emit */ stateChanged();
		}
	}
	iDVBAdapter *m_adapter;
	ePtr<eDVBFrontend> m_frontend;
	int m_inuse;
};

struct eDVBRegisteredDemux
{
	DECLARE_REF(eDVBRegisteredDemux);
public:
	iDVBAdapter *m_adapter;
	ePtr<eDVBDemux> m_demux;
	int m_inuse;
	bool m_hds_speech = false;
	eDVBRegisteredDemux(eDVBDemux *demux, iDVBAdapter *adap): m_adapter(adap), m_demux(demux), m_inuse(0) { }
};

class eDVBAllocatedFrontend
{
	DECLARE_REF(eDVBAllocatedFrontend);
public:
	
	eDVBAllocatedFrontend(eDVBRegisteredFrontend *fe, eDVBRegisteredFrontend *root=0, int root_index=-1);
	~eDVBAllocatedFrontend();
	bool hdsReady() const { return m_fe != 0; }
	bool m_hds_raw = false;
	eDVBFrontend &get() { return *m_fe->m_frontend; }
	operator eDVBRegisteredFrontend*() { return m_fe; }
	operator eDVBFrontend*() { return m_fe->m_frontend; }

private:
	eDVBRegisteredFrontend *m_fe;
	eDVBRegisteredFrontend *m_hds_root;
	hdsfbclease::Route m_hds_route;
};

class eDVBAllocatedDemux
{
	DECLARE_REF(eDVBAllocatedDemux);
public:
	
	eDVBAllocatedDemux(eDVBRegisteredDemux *demux);
	~eDVBAllocatedDemux();
	eDVBDemux &get() { return *m_demux->m_demux; }
	operator eDVBRegisteredDemux*() { return m_demux; }
	operator eDVBDemux*() { return m_demux->m_demux; }
	
private:
	eDVBRegisteredDemux *m_demux;
};

class iDVBAdapter: public iObject
{
public:
	virtual int getNumDemux() = 0;
	virtual RESULT getDemux(ePtr<eDVBDemux> &demux, int nr) = 0;
	
	virtual int getNumFrontends() = 0;
	virtual RESULT getFrontend(ePtr<eDVBFrontend> &fe, int nr, bool simulate=false) = 0;
};

class eDVBAdapterLinux: public iDVBAdapter
{
	DECLARE_REF(eDVBAdapterLinux);
public:
		/* scan = false: no frontends and demuxes (vtuner bridge, eDVBUsbAdapter) */
	eDVBAdapterLinux(int nr, bool scan = true);

	int getNumDemux();
	RESULT getDemux(ePtr<eDVBDemux> &demux, int nr);
	
	int getNumFrontends();
	RESULT getFrontend(ePtr<eDVBFrontend> &fe, int nr, bool simulate=false);
	
	static int exist(int nr);
		/* vtuner bridge (lib/dvb/hdsvtuner.cpp): the adapter is a USB tuner; the board's virtual frontend
		   -> the actual USB frontend, which enigma2 tunes */
	static bool isusb(int nr);
	static std::map<std::string, std::string> mappedFrontendName;
private:
	int m_nr;
	eSmartPtrList<eDVBFrontend> m_frontend, m_simulate_frontend;
	eSmartPtrList<eDVBDemux>    m_demux;
	void scanDevices();
};

	/* vtuner bridge (as in enigma2 OE-Alliance; lib/dvb/hdsvtuner.cpp): a USB DVB tuner linked to a /dev/misc/vtunerN of the
	   board. It has no frontends and demuxes in enigma2: its frontend appears on adapter0 as a virtual frontend */
class eDVBUsbAdapter: public eDVBAdapterLinux
{
	DECLARE_REF(eDVBUsbAdapter);
public:
	eDVBUsbAdapter(int nr);
	virtual ~eDVBUsbAdapter();
		/* writes /tmp/hds_tunere_usb with the established links (or deletes it if there are none) */
	static void scrieLista();
		/* ATS0612A: enigma2 opened (or closed) the USB frontend (eDVBFrontend::openFrontend/closeFrontend); the
		   full-stream pump keeps the stick on only with the tuner open. Only from the main thread. */
	static void tunerDeschis(const char *usb, bool deschis);
	static std::string satelliteInput(const char *usb);
private:
	std::atomic<bool> m_running;
	pthread_t m_pumpThread;
	bool m_pumpStarted;
	int m_pipeFd[2];
	int m_demuxFd;
	int m_vtunerFd;
	int m_vtunerId;
	bool m_fluxIntreg;                  /* ATS0612A: vtunerc 1.x (HiSilicon): the entire stick stream, not just the requested PIDs */
	std::atomic<bool> m_tunerDeschis;   /* ATS0612A: enigma2 keeps the USB frontend open */
	unsigned short m_pidList[30];
	unsigned char m_buffer[(188 / 4) * 4096];
	std::string m_virtualFrontendName;
	std::string m_usbFrontendName;
	std::string m_usbSatelliteName;
	static std::vector<hdsvtuner::Legatura> s_legaturi;
	static std::vector<eDVBUsbAdapter *> s_adaptoare;
	static void *threadproc(void *arg);
	void *vtunerPump();
};
#endif // SWIG

SWIG_IGNORE(eDVBResourceManager);
class eDVBResourceManager: public iObject, public sigc::trackable
{
	DECLARE_REF(eDVBResourceManager);
	int avail, busy;

	enum { DM7025, DM800, DM500HD, DM800SE, DM8000, DM7020HD };

	int m_boxtype;

	eSmartPtrList<iDVBAdapter> m_adapter;
	eSmartPtrList<eDVBRegisteredDemux> m_demux;
	eSmartPtrList<eDVBRegisteredFrontend> m_frontend, m_simulate_frontend;
	void addAdapter(iDVBAdapter *adapter);

	struct active_channel
	{
		eDVBChannelID m_channel_id;
			/* we don't hold a reference here. */
		eDVBChannel *m_channel;
		
		active_channel(const eDVBChannelID &chid, eDVBChannel *ch) : m_channel_id(chid), m_channel(ch) { }
	};
	
	std::list<active_channel> m_active_channels, m_active_simulate_channels;
	
	ePtr<iDVBChannelList> m_list;
	ePtr<iDVBSatelliteEquipmentControl> m_sec;
	static eDVBResourceManager *instance;
	
	friend class eDVBChannel;
	RESULT addChannel(const eDVBChannelID &chid, eDVBChannel *ch);
	RESULT removeChannel(eDVBChannel *ch);

	sigc::signal<void(eDVBChannel*)> m_channelAdded;

	eUsePtr<iDVBChannel> m_cached_channel;
	sigc::connection m_cached_channel_state_changed_conn;
	ePtr<eTimer> m_releaseCachedChannelTimer;
		/* zap queries open now (eDVBZapQuery): canAllocateChannel leaves out the channel uses that give way to a
		   zap (lib/dvb/hdscedare.h) */
	int m_zap_query;
	std::atomic<int> m_preferred_tuner {-1};
	void DVBChannelStateChanged(iDVBChannel*);
	void feStateChanged();
	int hdsFbcScor(eDVBRegisteredFrontend *frontend, ePtr<iDVBFrontendParameters> &feparm, bool simulate,
		eDVBRegisteredFrontend *&root, int &root_index);
#ifndef SWIG
public:
#endif
	void releaseCachedChannel();
	eDVBResourceManager();
	virtual ~eDVBResourceManager();

	RESULT setChannelList(iDVBChannelList *list);
	RESULT getChannelList(ePtr<iDVBChannelList> &list);
	
	enum {
			/* errNoFrontend = -1 replaced by more spcific messages */
		errNoDemux    = -2,
		errChidNotFound = -3,
		errNoChannelList = -4,
		errChannelNotInList = -5,
		errAllSourcesBusy = -6,
		errNoSourceFound = -7,
	};
	
	RESULT connectChannelAdded(const sigc::slot<void(eDVBChannel*)> &channelAdded, ePtr<eConnection> &connection);
	int canAllocateChannel(const eDVBChannelID &channelid, const eDVBChannelID &ignore, bool simulate=false);
		/* opens (true) or closes (false) a zap query; eDVBZapQuery does it */
	void zapQuery(bool open) { m_zap_query += open ? 1 : -1; }

		/* allocate channel... */
	RESULT allocateChannel(const eDVBChannelID &channelid, eUsePtr<iDVBChannel> &channel, bool simulate=false);
	RESULT allocatePVRChannel(eUsePtr<iDVBPVRChannel> &channel);
	static RESULT getInstance(ePtr<eDVBResourceManager> &);
	static int adapterForDemux(const iDVBDemux *demux);

			/* allocates a frontend able to tune to frontend paramters 'feperm'.
			   the frontend must be tuned lateron. there is no guarante
			   that tuning will succeed - it just means that if this frontend
			   can't tune, no other frontend could do it.

			   there might be a priority given to certain frontend/chid
			   combinations. this will be evaluated here. */
	RESULT allocateFrontend(ePtr<eDVBAllocatedFrontend> &fe, ePtr<iDVBFrontendParameters> &feparm, bool simulate=false);

	RESULT allocateFrontendByIndex(ePtr<eDVBAllocatedFrontend> &fe, int slot_index);
			/* allocate a demux able to filter on the selected frontend. */
	RESULT allocateDemux(eDVBRegisteredFrontend *fe, ePtr<eDVBAllocatedDemux> &demux, int &cap);
	RESULT allocateSpeechDemux(eDVBRegisteredFrontend *fe, int excluded, ePtr<eDVBAllocatedDemux> &demux);
	sigc::signal<void()> hdsReleaseSpeech;
#ifdef SWIG
public:
#endif
	int canAllocateFrontend(ePtr<iDVBFrontendParameters> &feparm, bool simulate=false);
	/* Slot preference in memory; negative = automatic. Does not reserve and does not retune. */
	void setPreferredTuner(int slot) { m_preferred_tuner.store(slot < 0 ? -1 : slot); }
	int getPreferredTuner() const { return m_preferred_tuner.load(); }
	/* Types chosen in Python for the tuner in the slot (bits 1 << feSatellite/feCable/feTerrestrial), only on multi-system
	   tuners without the mode file; negative = unspecified, the choice remains as before (lib/dvb/hdstipales.h). */
	void setHdsTipuriAlese(int slot, int masca);
	void setHdsFbcAuto(int slot, int roots);
	bool hdsFbcAutoOcupat();
	bool canMeasureFrontendInputPower();
	PSignal1<void,int> frontendUseMaskChanged;
	PSignal1<void,int> hdsSecRejected;
	SWIG_VOID(RESULT) allocateRawChannel(eUsePtr<iDVBChannel> &SWIG_OUTPUT, int slot_index);
	PyObject *setFrontendSlotInformations(SWIG_PYOBJECT(ePyObject) list);
		/* the active channels and their uses, for checks on the box (lib/dvb/hdscedare.h):
		   [(tsid, onid, namespace, uses, yielding uses, cached)] */
	PyObject *getChannelUseCounts();
};
SWIG_TEMPLATE_TYPEDEF(ePtr<eDVBResourceManager>, eDVBResourceManager);
SWIG_EXTEND(ePtr<eDVBResourceManager>,
	static ePtr<eDVBResourceManager> getInstance()
	{
		extern ePtr<eDVBResourceManager> NewResourceManagerPtr(void);
		return NewResourceManagerPtr();
	}
);

#ifndef SWIG

class eDVBChannelFilePush;

	/* iDVBPVRChannel includes iDVBChannel. don't panic. */
class eDVBChannel: public iDVBPVRChannel, public iFilePushScatterGather, public sigc::trackable
{
	DECLARE_REF(eDVBChannel);
	friend class eDVBResourceManager;
public:
	eDVBChannel(eDVBResourceManager *mgr, eDVBAllocatedFrontend *frontend);
	virtual ~eDVBChannel();

		/* only for managed channels - effectively tunes to the channelid. should not be used... */
		/* cannot be used for PVR channels. */
	RESULT setChannel(const eDVBChannelID &id, ePtr<iDVBFrontendParameters> &feparam);
	eDVBChannelID getChannelID() { return m_channel_id; }

	RESULT connectStateChange(const sigc::slot<void(iDVBChannel*)> &stateChange, ePtr<eConnection> &connection);
	RESULT connectEvent(const sigc::slot<void(iDVBChannel*, int)> &eventChange, ePtr<eConnection> &connection);
	
	RESULT getState(int &state);

	RESULT setCIRouting(const eDVBCIRouting &routing);
	RESULT getDemux(ePtr<iDVBDemux> &demux, int cap);
	RESULT getSpeechDemux(int excluded, ePtr<eDVBAllocatedDemux> &demux);
	RESULT getFrontend(ePtr<iDVBFrontend> &frontend);
	RESULT getCurrentFrontendParameters(ePtr<iDVBFrontendParameters> &param);

		/* iDVBPVRChannel */
	RESULT playFile(const char *file);
	void stopFile();

	RESULT playSource(ePtr<iTsSource>& source, const char *priv=NULL);
	void stopSource();

	void setCueSheet(eCueSheet *cuesheet);
	
	RESULT getLength(pts_t &len);
	RESULT getCurrentPosition(iDVBDemux *decoding_demux, pts_t &pos, int mode);
#if HAVE_HISILICON
	void setPlaybackPaused(bool paused);
	void setPlaybackTrick(bool trick);
#endif

	int getUseCount() { return m_use_count; }
		/* uses held by recordings that give way to a zap (lib/dvb/hdscedare.h), kept by eDVBServicePMTHandler */
	int getYieldingUseCount() { return m_yielding_use_count; }
	void addYieldingUses(int count) { m_yielding_use_count += count; }

	RESULT requestTsidOnid(ePyObject callback);
	int reserveDemux();
private:
	ePtr<eDVBAllocatedFrontend> m_frontend;
	ePtr<eDVBAllocatedDemux> m_demux, m_decoder_demux;
	
	ePtr<iDVBFrontendParameters> m_current_frontend_parameters;
	eDVBChannelID m_channel_id;
	sigc::signal<void(iDVBChannel*)> m_stateChanged;
	sigc::signal<void(iDVBChannel*, int)> m_event;
	int m_state;

			/* for channel list */
	ePtr<eDVBResourceManager> m_mgr;
	
	void frontendStateChanged(iDVBFrontend*fe);
	ePtr<eConnection> m_conn_frontendStateChanged;
	
		/* for PVR playback */
	eDVBChannelFilePush *m_pvr_thread;
	bool m_playback_paused = false; /* setPlaybackPaused (HiSilicon), given to every new push thread */
	bool m_playback_trick = false; /* setPlaybackTrick (HiSilicon), given to every new push thread */
	void pvrEvent(int event);
	
	int m_pvr_fd_dst;
	eDVBTSTools m_tstools;
	
	ePtr<eCueSheet> m_cue;
	
	void cueSheetEvent(int event);
	ePtr<eConnection> m_conn_cueSheetEvent;
	int m_skipmode_m, m_skipmode_n, m_skipmode_frames, m_skipmode_frames_remainder;
	
	std::list<std::pair<off_t, off_t> > m_source_span;
	void getNextSourceSpan(off_t current_offset, size_t bytes_read, off_t &start, size_t &size);
	void flushPVR(iDVBDemux *decoding_demux=0);

	eSingleLock m_cuesheet_lock;

	friend class eUsePtr<eDVBChannel>;
		/* use count */
	oRefCount m_use_count;
	void AddUse();
	void ReleaseUse();
	int m_yielding_use_count;
		/* UNI1: Unicable/JESS retunes performed after a failure, for the current tune (lib/dvb/hdsunicable.h) */
	int m_hds_unicable_reacordari;
	ePtr<eTimer> m_hds_reacordare;
	int m_hds_reacordari;
	bool m_hds_sec_rejected = false;
	void hdsPlanificaReacordare();
	void hdsReincearcaAcordarea();
	bool hdsNumaiInMemorie();

		/* for tsid/onid read */
	ePyObject m_tsid_onid_callback;
	ePtr<iDVBDemux> m_tsid_onid_demux;
	ePtr<eTable<ServiceDescriptionSection> > m_SDT;
	void SDTready(int err);
};

	/* while one is alive, canAllocateChannel answers whether the live service could switch to a channel: the channel
	   uses that give way to a zap count as released (lib/dvb/hdscedare.h). The channel list opens one while it
	   paints; main thread only */
class eDVBZapQuery
{
	ePtr<eDVBResourceManager> m_mgr;
public:
	eDVBZapQuery() { if (!eDVBResourceManager::getInstance(m_mgr)) m_mgr->zapQuery(true); }
	~eDVBZapQuery() { if (m_mgr) m_mgr->zapQuery(false); }
};
#endif // SWIG

#endif
