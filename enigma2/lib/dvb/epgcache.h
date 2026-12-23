/* Modified by moneasoftware.com and hdsatelit.com, 2026 */
#ifndef __epgcache_h_
#define __epgcache_h_

#define ENABLE_PRIVATE_EPG 1
//#define ENABLE_MHW_EPG 1

#ifndef SWIG

/* Test for gcc >= maj.min, as per __GNUC_PREREQ in glibc */
#if defined (__GNUC__) && defined (__GNUC_MINOR__)
#define __GNUC_PREREQ(maj, min) \
	  ((__GNUC__ << 16) + __GNUC_MINOR__ >= ((maj) << 16) + (min))
#else
#define __GNUC_PREREQ(maj, min)  0
#endif

#include <atomic>
#include <vector>
#include <list>
#include <unordered_map>
#include <unordered_set>

#include <errno.h>

#include <lib/dvb/eit.h>
#include <lib/dvb/lowlevel/eit.h>
#ifdef ENABLE_MHW_EPG
#include <lib/dvb/lowlevel/mhw.h>
#endif
#include <lib/dvb/idvb.h>
#include <lib/dvb/demux.h>
#include <lib/dvb/dvbtime.h>
#include <lib/base/ebase.h>
#include <lib/base/thread.h>
#include <lib/base/message.h>
#include <lib/service/event.h>
#include <lib/python/python.h>

#define CLEAN_INTERVAL 60000    //  1 min
#define UPDATE_INTERVAL 3600000  // 60 min
#define ZAP_DELAY 2000          // 2 sek

#define HILO(x) (x##_hi << 8 | x##_lo)

class eventData;
class eServiceReferenceDVB;
class eDVBServicePMTHandler;

struct uniqueEPGKey
{
	// epg.dat V7 writes the key directly, three integers in machine order.
	// ONID and TSID each have 16 bits. In the free halves we preserve the IPTV
	// namespace, without changing any byte in DVB or when reading an old V7.
	int sid;
#if __BYTE_ORDER__ == __ORDER_BIG_ENDIAN__
	__u16 nsLow, onid, nsHigh, tsid;
#else
	__u16 onid, nsLow, tsid, nsHigh;
#endif
	static bool isStream(int type)
	{
		return type == 4097 || type == 5001 || type == 5002 || type == 8193;
	}
	unsigned int streamNamespace() const
	{
		return (static_cast<unsigned int>(nsHigh) << 16) | nsLow;
	}
	uniqueEPGKey( const eServiceReference &ref )
		:uniqueEPGKey()
	{
		// Validate before narrowing, otherwise 10006 would become 6.
		if (ref.type == eServiceReference::idInvalid || ref.getUnsignedData(2) > 65535 || ref.getUnsignedData(3) > 65535)
			return;
		sid = ref.getData(1);
		tsid = ref.getData(2);
		onid = ref.getData(3);
		if (isStream(ref.type))
		{
			const unsigned int ns = ref.getUnsignedData(4);
			nsLow = ns & 0xffff;
			nsHigh = ns >> 16;
		}
	}
	uniqueEPGKey()
		:sid(-1)
	{
		onid = tsid = nsLow = nsHigh = 0;
	}
	uniqueEPGKey( int sid, int onid, int tsid )
		:sid(sid), onid(onid), tsid(tsid)
	{
		nsLow = nsHigh = 0;
	}
	bool operator <(const uniqueEPGKey &a) const
	{
		return memcmp(this, &a, sizeof(*this)) < 0;
	}
	operator bool() const
	{ 
		return sid != -1;
	}
	bool operator==(const uniqueEPGKey &a) const
	{
		return !memcmp(this, &a, sizeof(*this));
	}
	struct equal
	{
		bool operator()(const uniqueEPGKey &a, const uniqueEPGKey &b) const
		{
			return a == b;
		}
	};
};
static_assert(sizeof(uniqueEPGKey) == 12, "epg.dat V7");

//eventMap is sorted by event_id
#define eventMap std::map<__u16, eventData*>
//timeMap is sorted by beginTime
#define timeMap std::map<time_t, eventData*>

#define channelMapIterator std::map<iDVBChannel*, channel_data*>::iterator
#define updateMap std::map<eDVBChannelID, time_t>

struct hash_uniqueEPGKey
{
	inline size_t operator()( const uniqueEPGKey &x) const
	{
		const unsigned int mux = (static_cast<unsigned int>(x.onid) << 16) | x.tsid;
		return (mux ^ (x.sid * 0x9e3779b1u)) + x.streamNamespace();
	}
};

#define tidMap std::set<__u32>
#define eventCache std::unordered_map<uniqueEPGKey, std::pair<eventMap, timeMap>, hash_uniqueEPGKey, uniqueEPGKey::equal>
#ifdef ENABLE_PRIVATE_EPG
	#define contentTimeMap std::unordered_map<time_t, std::pair<time_t, __u16> >
	#define contentMap std::unordered_map<int, contentTimeMap >
	#define contentMaps std::unordered_map<uniqueEPGKey, contentMap, hash_uniqueEPGKey, uniqueEPGKey::equal >
#endif

#define descriptorPair std::pair<int,__u8*>
#define descriptorMap std::map<__u32, descriptorPair >

class eventData
{
	friend class eEPGCache;
private:
	__u8* EITdata;
	__u8 ByteSize;
	__u8 type;
	unsigned short ImportedCost; // bytes reserved by an imported event; bit EXTERN_COST indicates the budget
	static descriptorMap descriptors;
	static __u8 data[4108];
	static int CacheSize;
	static int ImportedCount; // HDSatelit: global limit for XMLTV, including after refresh/reload
	static int ImportedBytes; // XMLTV reservation separate from DVB guide; includes nodes and descriptors
	static int ExternCount; // HDSatelit: same thing for external import (guide plugins), separate budget
	static int ExternBytes;
	static bool load(FILE *);
	static void save(FILE *);
public:
	// IMPORT_IPTV: our XMLTV (HdsIptvEpg); IMPORT_EXTERN: guide plugins. Both are larger than any DVB source, so
	// sectionRead and FixOverlapping replace them when the stream arrives.
	enum { IMPORT_IPTV = 32, IMPORT_EXTERN = 64, EXTERN_COST = 0x8000 };
	bool imported() const { return type == IMPORT_IPTV || type == IMPORT_EXTERN; }
	eventData(const eit_event_struct* e=NULL, int size=0, int type=0);
	~eventData();
	const eit_event_struct* get() const;
	operator const eit_event_struct*() const
	{
		return get();
	}
	int getEventID()
	{
		return (EITdata[0] << 8) | EITdata[1];
	}
	time_t getStartTime()
	{
		return parseDVBtime(EITdata[2], EITdata[3], EITdata[4], EITdata[5], EITdata[6]);
	}
	int getDuration()
	{
		return fromBCD(EITdata[7])*3600+fromBCD(EITdata[8])*60+fromBCD(EITdata[9]);
	}
};
struct hdsEpgRand;
#endif

// HDSatelit, thread rules for cache (eventDB and descriptors):
// - modified only on the EPG thread or with both import_lock + cache_lock held (importers, from their threads);
// - save runs on the EPG thread and holds only import_lock: no one writes while it reads, and the UI thread,
//   which only reads, does not wait on the disk;
// - no one waits for the GIL holding either lock, and no one waits for an import lock holding the GIL.
class eEPGCache: public eMainloop, private eThread, public sigc::trackable
{
#ifndef SWIG
	DECLARE_REF(eEPGCache)
	struct channel_data: public sigc::trackable
	{
		pthread_mutex_t channel_active;
		channel_data(eEPGCache*);
		eEPGCache *cache;
		ePtr<eTimer> abortTimer, zapTimer;
		int prevChannelState;
		int state;
		__u8 isRunning, haveData;
		ePtr<eDVBChannel> channel;
		ePtr<eConnection> m_stateChangedConn, m_NowNextConn, m_ScheduleConn, m_ScheduleOtherConn, m_ViasatConn;
		ePtr<iDVBSectionReader> m_NowNextReader, m_ScheduleReader, m_ScheduleOtherReader, m_ViasatReader;
		tidMap seenSections[4], calcedSections[4];
#ifdef ENABLE_PRIVATE_EPG
		ePtr<eTimer> startPrivateTimer;
		int m_PrevVersion;
		int m_PrivatePid;
		uniqueEPGKey m_PrivateService;
		ePtr<eConnection> m_PrivateConn;
		ePtr<iDVBSectionReader> m_PrivateReader;
		std::set<__u8> seenPrivateSections;
		void readPrivateData(const __u8 *data);
		void startPrivateReader();
#endif
#ifdef ENABLE_MHW_EPG
		std::vector<mhw_channel_name_t> m_channels;
		std::map<__u8, mhw_theme_name_t> m_themes;
		std::map<__u32, mhw_title_t> m_titles;
		std::multimap<__u32, __u32> m_program_ids;
		ePtr<eConnection> m_MHWConn, m_MHWConn2;
		ePtr<iDVBSectionReader> m_MHWReader, m_MHWReader2;
		eDVBSectionFilterMask m_MHWFilterMask, m_MHWFilterMask2;
		ePtr<eTimer> m_MHWTimeoutTimer;
		__u16 m_mhw2_channel_pid, m_mhw2_title_pid, m_mhw2_summary_pid;
		bool m_MHWTimeoutet;
		void MHWTimeout() { m_MHWTimeoutet=true; }
		void readMHWData(const __u8 *data);
		void readMHWData2(const __u8 *data);
		void startMHWReader(__u16 pid, __u8 tid);
		void startMHWReader2(__u16 pid, __u8 tid, int ext=-1);
		void startTimeout(int msek);
		bool checkTimeout() { return m_MHWTimeoutet; }
		void cleanup();
		__u8 *delimitName( __u8 *in, __u8 *out, int len_in );
		void timeMHW2DVB( u_char hours, u_char minutes, u_char *return_time);
		void timeMHW2DVB( int minutes, u_char *return_time);
		void timeMHW2DVB( u_char day, u_char hours, u_char minutes, u_char *return_time);
		void storeTitle(std::map<__u32, mhw_title_t>::iterator itTitle, std::string sumText, const __u8 *data);
#endif
		void readData(const __u8 *data);
		void readDataViasat(const __u8 *data);
		void startChannel();
		void startEPG();
		void hdsStartEPG(); // ESD0312A: startEPG only with satellite EPG enabled (config.epg.satelit)
		bool finishEPG();
		void abortEPG();
		void abortNonAvail();
	};
	bool FixOverlapping(std::pair<eventMap,timeMap> &servicemap, time_t TM, int duration, const timeMap::iterator &tm_it, const uniqueEPGKey &service);
public:
	enum {PRIVATE=0, NOWNEXT=1, SCHEDULE=2, SCHEDULE_OTHER=4
#ifdef ENABLE_MHW_EPG
	,MHW=8
#endif
	,VIASAT=16
	};
	struct Message
	{
		enum
		{
			flush,
			startChannel,
			leaveChannel,
			quit,
			got_private_pid,
			got_mhw2_channel_pid,
			got_mhw2_title_pid,
			got_mhw2_summary_pid,
			timeChanged,
			save /* HDSatelit: write the cache file now (requestSave) */,
			load /* HDSatelit: replace the guide with the cache file (loadLater) */,
			hds_satelit /* HDSatelit ESD0312A: satellite EPG enabled or disabled (avail), on the EPG thread */
		};
		int type;
		iDVBChannel *channel;
		uniqueEPGKey service;
		union {
			int err;
			time_t time;
			bool avail;
			int pid;
		};
		Message()
			:type(0), time(0) {}
		Message(int type)
			:type(type) {}
		Message(int type, bool b)
			:type(type), avail(b) {}
		Message(int type, iDVBChannel *channel, int err=0)
			:type(type), channel(channel), err(err) {}
		Message(int type, const eServiceReference& service, int err=0)
			:type(type), service(service), err(err) {}
		Message(int type, time_t time)
			:type(type), time(time) {}
	};
	eFixedMessagePump<Message> messages;
private:
	friend class channel_data;
	static eEPGCache *instance;

	ePtr<eTimer> cleanTimer;
	std::map<iDVBChannel*, channel_data*> m_knownChannels;
	ePtr<eConnection> m_chanAddedConn;

	eventCache eventDB;
	updateMap channelLastUpdated;
	static pthread_mutex_t cache_lock, channel_map_lock, import_lock;

#ifdef ENABLE_PRIVATE_EPG
	contentMaps content_time_tables;
#endif

	void thread();  // thread function

// called from epgcache thread
	int m_running;
	char m_filename[1024];
	void save();
	void load();
#ifdef ENABLE_PRIVATE_EPG
	void privateSectionRead(const uniqueEPGKey &, const __u8 *);
#endif
	void sectionRead(const __u8 *data, int source, channel_data *channel);
	void gotMessage(const Message &message);
	void flushData(const uniqueEPGKey & s=uniqueEPGKey());
	static void discardEvents(eventMap &evMap, timeMap &tmMap);
	void cleanLoop();

// called from main thread
	void timeUpdated();
	void DVBChannelAdded(eDVBChannel*);
	void DVBChannelStateChanged(iDVBChannel*);
	void DVBChannelRunning(iDVBChannel *);

	timeMap::iterator m_timemap_cursor, m_timemap_end;
	int currentQueryTsidOnid; // needed for getNextTimeEntry.. only valid until next startTimeQuery call

// HDSatelit: the two import paths (from Python, from importer threads)
	int importIptvEvents(const std::string &reference, ePyObject events);
	int importIptvRows(const uniqueEPGKey &key, std::vector<hdsEpgRand> &rows, time_t now);
	int importExternEvents(ePyObject services, ePyObject events);
	bool importExternRow(const uniqueEPGKey &key, hdsEpgRand &row);
	static std::atomic<bool> m_hds_epg_satelit; // ESD0312A: satellite EPG (config.epg.satelit), factory enabled
	std::atomic<int> m_flushPending; // flushEPG() requests sent to the EPG thread and not yet finished
	int m_externAcceptate, m_externColiziuni, m_externPlafon; // since boot, under import_lock; for EPG1 log
	// (0.8.0): imported guide space, calculated at the start of each import (hdsepgloc.h); under import_lock
	int m_externLocOcteti, m_externLocEvenimente;
	time_t m_externUltimApel;
	bool m_externPlinAnuntat;
	std::atomic<int> m_externRefuzate; // broadcasts rejected because the guide filled up, in current or last import
	void externLocLaInceput(time_t now);
#else
	eEPGCache();
	~eEPGCache();
#endif // SWIG
public:
	static eEPGCache *getInstance() { return instance; }
#ifndef SWIG
	static void updateServiceNames(const std::map<eServiceReferenceDVB, ePtr<eDVBService> > &services);
	eEPGCache();
	~eEPGCache();

#ifdef ENABLE_PRIVATE_EPG
	void PMTready(eDVBServicePMTHandler *pmthandler);
#else
	void PMTready(eDVBServicePMTHandler *pmthandler) {}
#endif

#endif
	// must be called once!
	void setCacheFile(const char *filename);
	// HDSatelit ESD0312A: satellite EPG (DVB sections: now/next, schedule, other transponders, Viasat, and
	// private EPG). false = DVB readers no longer start and running ones stop; received guide remains, and external
	// import (importEvents, EPG-Importer) continues. true = readers restart on current channels.
	void hdsEpgSatelit(bool da);
	static bool hdsEpgSatelitPornit() { return m_hds_epg_satelit.load(); }
	// HDSatelit: the epg thread writes the cache file now, as at its end (Components/HdsEpgSalvare.py:
	// at standby and every few hours); false when the thread does not run (no valid time yet) or there is no file
	bool requestSave();
	// HDSatelit, custom implementation. Two forms, single name, return value = events accepted into guide:
	// - (reference 4097, list of (start, duration, title, subtitle, description, id)): restricted group of our XMLTV,
	//   non-zero SID/TSID/ONID, its limits;
	// - (reference or list/tuple of references, list/tuple of (start, duration, title, subtitle, description[,
	//   ...])): guide plugins. DVB and 4097 services; DVB stream wins on collision, import fills gaps.
	// Safe from any Python thread: GIL is not held while waiting for locks.
	int importEvents(SWIG_PYOBJECT(ePyObject) services, SWIG_PYOBJECT(ePyObject) events);
	// Strict IPTV form above only: -1 = busy (retry batch), 0 = nothing imported or shutdown.
	// Waits for no lock and performs no disk I/O; importEvents keeps its contract for plugins.
	int tryImportEvents(SWIG_PYOBJECT(ePyObject) services, SWIG_PYOBJECT(ePyObject) events);
	int importEvent(SWIG_PYOBJECT(ePyObject) service, SWIG_PYOBJECT(ePyObject) events);
	// On the guide thread, return immediately (nothing on the UI thread): saving, as requestSave (in Python: save, enigma_python.i), and
	// flushing the entire guide. load and timeUpdated remain private: load discards everything not from file, timeUpdated starts
	// the thread before the time is set.
	void saveLater();
	void flushEPG();
	// HDSatelit: for guide plugins from other images (EPGImport, EPGRefresh, ChannelsImporter, SystemTime...), with
	// their required names (in Python: load, clear, timeUpdated; enigma_python.i). All return immediately:
	// - loadLater: on guide thread, when guide file exists: current guide is cleared and file is read (after a previously
	//   requested save in the same queue, so file read is the one written); without guide thread it does nothing (thread
	//   reads file when starting);
	// - clear: entire guide cleared (= flushEPG);
	// - timeUpdatedSafe: guide started after new time, only when receiver time is already valid (otherwise does nothing).
	void loadLater();
	void clear() { flushEPG(); }
	void timeUpdatedSafe();
	// HDSatelit 0.8.0 (EPG1): how many broadcasts from current (or last) external import did not fit because
	// imported guide filled up (space calculated based on receiver memory); 0 = everything fit. Waits for no lock.
	int getExternRefused();

	// called from main thread
	inline void Lock();
	inline void Unlock();

	// at moment just for one service..
	RESULT startTimeQuery(const eServiceReference &service, time_t begin=-1, int minutes=-1);

#ifndef SWIG
	// eventData's are plain entrys out of the cache.. it's not safe to use them after cache unlock
	// but its faster in use... its not allowed to delete this pointers via delete or free..
	RESULT lookupEventId(const eServiceReference &service, int event_id, const eventData *&);
	RESULT lookupEventTime(const eServiceReference &service, time_t, const eventData *&, int direction=0);
	RESULT getNextTimeEntry(const eventData *&);

	// eit_event_struct's are plain dvb eit_events .. it's not safe to use them after cache unlock
	// its not allowed to delete this pointers via delete or free..
	RESULT lookupEventId(const eServiceReference &service, int event_id, const eit_event_struct *&);
	RESULT lookupEventTime(const eServiceReference &service, time_t , const eit_event_struct *&, int direction=0);
	RESULT getNextTimeEntry(const eit_event_struct *&);

	// Event's are parsed epg events.. it's safe to use them after cache unlock
	// after use this Events must be deleted (memleaks)
	RESULT lookupEventId(const eServiceReference &service, int event_id, Event* &);
	RESULT lookupEventTime(const eServiceReference &service, time_t, Event* &, int direction=0);
	RESULT getNextTimeEntry(Event *&);
#endif
	enum {
		SIMILAR_BROADCASTINGS_SEARCH,
		EXAKT_TITLE_SEARCH,
		PARTIAL_TITLE_SEARCH,
		START_TITLE_SEARCH,
		END_TITLE_SEARCH,
		PARTIAL_DESCRIPTION_SEARCH,
		CRID_SEARCH
	};
	enum {
		CASE_CHECK,
		NO_CASE_CHECK
	};
	PyObject *lookupEvent(SWIG_PYOBJECT(ePyObject) list, SWIG_PYOBJECT(ePyObject) convertFunc=(PyObject*)0);
	PyObject *search(SWIG_PYOBJECT(ePyObject));

	// eServiceEvent are parsed epg events.. it's safe to use them after cache unlock
	// for use from python ( members: m_start_time, m_duration, m_short_description, m_extended_description )
	SWIG_VOID(RESULT) lookupEventId(const eServiceReference &service, int event_id, ePtr<eServiceEvent> &SWIG_OUTPUT);
	SWIG_VOID(RESULT) lookupEventTime(const eServiceReference &service, time_t, ePtr<eServiceEvent> &SWIG_OUTPUT, int direction=0);
	SWIG_VOID(RESULT) getNextTimeEntry(ePtr<eServiceEvent> &SWIG_OUTPUT);
};

#ifndef SWIG
inline void eEPGCache::Lock()
{
	pthread_mutex_lock(&cache_lock);
}

inline void eEPGCache::Unlock()
{
	pthread_mutex_unlock(&cache_lock);
}
#endif

#endif
