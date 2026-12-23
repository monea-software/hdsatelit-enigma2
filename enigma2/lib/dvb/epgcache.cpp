/* Modified by moneasoftware.com and hdsatelit.com, 2026 */
#include <lib/dvb/epgcache.h>
#include <lib/dvb/hdsepgpoarta.h>
#include <lib/dvb/hdsepgloc.h>
#include <lib/dvb/dvb.h>

#undef EPG_DEBUG  

#ifdef EPG_DEBUG
#include <lib/service/event.h>
#endif

#include <algorithm>
#include <stdlib.h>
#include <time.h>
#include <unistd.h>  // for usleep
#include <sys/vfs.h> // for statfs
#include <fcntl.h> // open, for the fsync of the directory after a rename
// #include <libmd5sum.h>
#include <lib/base/eerror.h>
#include <lib/base/estring.h>
#include <lib/dvb/pmt.h>
#include <lib/dvb/db.h>
#include <lib/python/python.h>
#include <dvbsi++/descriptor_tag.h>

int eventData::CacheSize=0;
int eventData::ImportedCount=0;
int eventData::ImportedBytes=0;
int eventData::ExternCount=0;
int eventData::ExternBytes=0;
descriptorMap eventData::descriptors;
__u8 eventData::data[4108];
extern const uint32_t crc32_table[256];

/* HDSatelit: external import limits (guide plugins), separate from those of our IPTV XMLTV. Event cost =
   descriptor size + EXTERN_COST_NOD (calculated on ARM32: 2 map nodes, eventData, EITdata, ~3 descriptor
   nodes). With 400 bytes of text, 64 MiB means about 100000 events; the guide file reaches at most about
   40 MB (measured in receiver reports: 400-640 MB RAM available, over 1,3 GB free on disk). */
#define EXTERN_PE_SERVICIU 4096         /* 14 days x ~290 programs per day */
/* EPG1 (0.8.0): the location of the imported guide is calculated at the beginning of each import based on the receiver's
   memory and disk (lib/dvb/hdsepgloc.h). EXTERN_TOTAL and EXTERN_OCTETI are the floor (fixed location up to 0.7.9, which
   any receiver has), EXTERN_OCTETI_MAX the ceiling (~600000 shows; epg.dat ~240 MB). A call coming after EXTERN_PAUZA_IMPORT
   seconds without any starts a new import. */
#define EXTERN_TOTAL 100000
#define EXTERN_OCTETI (64 * 1024 * 1024)
#define EXTERN_OCTETI_MAX (384 * 1024 * 1024)
#define EXTERN_PAUZA_IMPORT 120
#define EXTERN_COST_NOD 256
#define EXTERN_MEMORIE_MIN_KB (96 * 1024) /* Default reserve for external imports. */
#define EXTERN_ORIZONT (14 * 86400)     /* like sectionRead */
#define EXTERN_SUPRAPUNERE 300          /* seconds that do not collide, like FixOverlapping */
#define EXTERN_SERVICII_APEL 256
#define EXTERN_RANDURI_APEL 1024

/* reads exactly count bytes; false when epg.dat is shorter than it claims (truncated or broken) */
static bool readExact(FILE *f, void *buf, size_t count)
{
	return count == 0 || fread(buf, count, 1, f) == 1;
}

const eServiceReference &handleGroup(const eServiceReference &ref)
{
	if (ref.flags & eServiceReference::isGroup)
	{
		ePtr<eDVBResourceManager> res;
		if (!eDVBResourceManager::getInstance(res))
		{
			ePtr<iDVBChannelList> db;
			if (!res->getChannelList(db))
			{
				eBouquet *bouquet=0;
				if (!db->getBouquet(ref, bouquet))
				{
					std::list<eServiceReference>::iterator it(bouquet->m_services.begin());
					if (it != bouquet->m_services.end())
						return *it;
				}
			}
		}
	}
	return ref;
}

eventData::eventData(const eit_event_struct* e, int size, int type)
	:ByteSize(size&0xFF), type(type&0xFF), ImportedCost(type == IMPORT_IPTV ? (e ? size + 768 : 3072)
		: type == IMPORT_EXTERN ? (EXTERN_COST | (e ? size + EXTERN_COST_NOD : 2 * EXTERN_COST_NOD)) : 0)
{
	if (ImportedCost & EXTERN_COST)
	{
		++ExternCount;
		ExternBytes += ImportedCost & ~EXTERN_COST;
	}
	else if (ImportedCost)
	{
		++ImportedCount;
		ImportedBytes += ImportedCost;
	}
	if (!e)
		return;

	__u32 descr[65];
	__u32 *pdescr=descr;

	__u8 *data = (__u8*)e;
	int ptr=12;
	size -= 12;

	/* ByteSize is one byte: 10 + 61 references of 4 bytes; more would wrap it and break every later walk */
	while(size > 1 && pdescr < &descr[61])
	{
		__u8 *descr = data+ptr;
		int descr_len = descr[1];
		descr_len += 2;
		if (size >= descr_len)
		{
			switch (descr[0])
			{
				case EXTENDED_EVENT_DESCRIPTOR:
				case SHORT_EVENT_DESCRIPTOR:
				case LINKAGE_DESCRIPTOR:
				case COMPONENT_DESCRIPTOR:
				{
					__u32 crc = 0;
					int cnt=0;
					while(cnt++ < descr_len)
						crc = (crc << 8) ^ crc32_table[((crc >> 24) ^ data[ptr++]) & 0xFF];
	
					descriptorMap::iterator it =
						descriptors.find(crc);
					if ( it == descriptors.end() )
					{
						CacheSize+=descr_len;
						__u8 *d = new __u8[descr_len];
						memcpy(d, descr, descr_len);
						descriptors[crc] = descriptorPair(1, d);
					}
					else
						++it->second.first;
					*pdescr++=crc;
					break;
				}
				default: // do not cache all other descriptors
					ptr += descr_len;
					break;
			}
			size -= descr_len;
		}
		else
			break;
	}
	ASSERT(pdescr <= &descr[65]);
	ByteSize = 10+((pdescr-descr)*4);
	EITdata = new __u8[ByteSize];
	CacheSize+=ByteSize;
	memcpy(EITdata, (__u8*) e, 10);
	memcpy(EITdata+10, descr, ByteSize-10);
}

const eit_event_struct* eventData::get() const
{
	int pos = 12;
	int tmp = ByteSize-10;
	memcpy(data, EITdata, 10);
	int descriptors_length=0;
	const __u8 *p = EITdata+10;
	while(tmp>3)
	{
		__u32 crc;
		memcpy(&crc, p, sizeof(crc));
		p += sizeof(crc);
		descriptorMap::iterator it =
			descriptors.find(crc);
		if ( it != descriptors.end() )
		{
			int b = it->second.second[1]+2;
			memcpy(data+pos, it->second.second, b );
			pos += b;
			descriptors_length += b;
		}
		else
		{
			/* LOT2212A (RAB1212G, RAC1212C: Novaler 4K PRO, Vu+ Solo2, Uno 4K SE, up to 57 stops in a row): a text missing
			   from the guide does not stop enigma2, the event goes on without it */
			static int lines = 20;
			if (lines > 0 && lines--)
				eDebug("[EPGC] line %d: descriptor %08x is not in the cache", __LINE__, crc);
		}
		tmp-=4;
	}
	ASSERT(pos <= 4108);
	data[10] = (descriptors_length >> 8) & 0x0F;
	data[11] = descriptors_length & 0xFF;
	return (eit_event_struct*)data;
}

eventData::~eventData()
{
	if (ImportedCost & EXTERN_COST)
	{
		--ExternCount;
		ExternBytes -= ImportedCost & ~EXTERN_COST;
	}
	else if (ImportedCost)
	{
		--ImportedCount;
		ImportedBytes -= ImportedCost;
	}
	if ( ByteSize )
	{
		CacheSize -= ByteSize;
		const __u8 *d = EITdata+10;
		ByteSize -= 10;
		while(ByteSize>3)
		{
			__u32 crc;
			memcpy(&crc, d, sizeof(crc));
			d += sizeof(crc);
			descriptorMap::iterator it =
				descriptors.find(crc);
			if ( it != descriptors.end() )
			{
				descriptorPair &p = it->second;
				if (!--p.first) // no more used descriptor
				{
					CacheSize -= it->second.second[1]+2; // descriptor header is part of CacheSize, too
					delete [] it->second.second;  	// free descriptor memory
					descriptors.erase(it);	// remove entry from descriptor map
				}
			}
			else
			{
				/* nothing to give back for it */
				static int lines = 20;
				if (lines > 0 && lines--)
					eDebug("[EPGC] line %d: descriptor %08x is not in the cache", __LINE__, crc);
			}
			ByteSize -= 4;
		}
		delete [] EITdata;
	}
}

bool eventData::load(FILE *f)
{
	int size=0;
	int id=0;
	__u8 header[2];
	descriptorPair p;
	if (!readExact(f, &size, sizeof(int)) || size < 0)
		return false;
	while(size)
	{
		if (!readExact(f, &id, sizeof(__u32)) || !readExact(f, &p.first, sizeof(int)) || !readExact(f, header, 2) ||
			p.first <= 0 || descriptors.find(id) != descriptors.end())
			return false;
		int bytes = header[1]+2;
		p.second = new __u8[bytes];
		p.second[0] = header[0];
		p.second[1] = header[1];
		if (!readExact(f, p.second+2, bytes-2))
		{
			delete [] p.second;
			return false;
		}
		descriptors[id]=p;
		--size;
		CacheSize+=bytes;
	}
	return true;
}

void eventData::save(FILE *f)
{
	int size=descriptors.size();
	descriptorMap::iterator it(descriptors.begin());
	fwrite(&size, sizeof(int), 1, f);
	while(size)
	{
		fwrite(&it->first, sizeof(__u32), 1, f);
		fwrite(&it->second.first, sizeof(int), 1, f);
		fwrite(it->second.second, it->second.second[1]+2, 1, f);
		++it;
		--size;
	}
}

eEPGCache* eEPGCache::instance;
pthread_mutex_t eEPGCache::cache_lock=
	HDS_MUTEX_RECURSIV;
pthread_mutex_t eEPGCache::channel_map_lock=
	HDS_MUTEX_RECURSIV;
pthread_mutex_t eEPGCache::import_lock=
	HDS_MUTEX_RECURSIV;

DEFINE_REF(eEPGCache)

eEPGCache::eEPGCache()
	:messages(this,1), cleanTimer(eTimer::create(this)), m_running(0)//, paused(0)
	,m_flushPending(0), m_externAcceptate(0), m_externColiziuni(0), m_externPlafon(0)
,m_externLocOcteti(EXTERN_OCTETI), m_externLocEvenimente(EXTERN_TOTAL), m_externUltimApel(0), m_externPlinAnuntat(false)
,m_externRefuzate(0)
{
	eDebug("[EPGC] Initialized EPGCache (wait for setCacheFile call now)");

	CONNECT(messages.recv_msg, eEPGCache::gotMessage);
	CONNECT(eDVBLocalTimeHandler::getInstance()->m_timeUpdated, eEPGCache::timeUpdated);
	CONNECT(cleanTimer->timeout, eEPGCache::cleanLoop);

	ePtr<eDVBResourceManager> res_mgr;
	eDVBResourceManager::getInstance(res_mgr);
	if (!res_mgr)
		eDebug("[eEPGCache] no resource manager !!!!!!!");
	else
		res_mgr->connectChannelAdded(sigc::mem_fun(*this,&eEPGCache::DVBChannelAdded), m_chanAddedConn);

	instance=this;
	memset(m_filename, 0, sizeof(m_filename));
}

void eEPGCache::setCacheFile(const char *path)
{
	bool inited = !!strlen(m_filename);
	snprintf(m_filename, sizeof(m_filename), "%s", path); /* always terminated */
	if (!inited)
	{
		eDebug("[EPGC] setCacheFile read/write epg data from/to '%s'", m_filename);
		if (eDVBLocalTimeHandler::getInstance()->ready())
			timeUpdated();
	}
}

bool eEPGCache::requestSave()
{
	if (!m_running || !strlen(m_filename))
		return false;
	messages.send(Message(Message::save));
	return true;
}

void eEPGCache::saveLater()
{
	requestSave();
}

/* HDSatelit: the header load() asks for, read without changing the file (load renames and, when broken, deletes it) */
static bool hdsFisierGhidCitibil(const char *cale)
{
	FILE *f = fopen(cale, "r");
	if (!f)
		return false;
	unsigned int magic = 0;
	char text[13];
	bool bun = fread(&magic, sizeof(int), 1, f) == 1 && magic == 0x98765432
		&& fread(text, 13, 1, f) == 1 && !strncmp(text, "ENIGMA_EPG_V7", 13);
	fclose(f);
	return bun;
}

void eEPGCache::loadLater()
{
	if (!m_running || !strlen(m_filename))
	{
		eDebug("[EPGC] load from Python: the guide thread does not run, it reads the file when it starts");
		return;
	}
	messages.send(Message(Message::load));
}

void eEPGCache::timeUpdatedSafe()
{
	eDVBLocalTimeHandler *t = eDVBLocalTimeHandler::getInstance();
	if (t && t->ready())
		timeUpdated();
	else
		eDebug("[EPGC] timeUpdated from Python ignored: the receiver time is not valid yet");
}

void eEPGCache::flushEPG()
{
	if (!m_running)
	{
		flushData();
		return;
	}
	// EPG thread clears and restarts readers; external import waits to finish (importExternEvents)
	++m_flushPending;
	messages.send(Message(Message::flush));
}

/* HDSatelit clean-room XMLTV import: ordinary DVB descriptors, with the explicit UTF-8 marker
   understood by our existing event parser. Python never supplies raw EIT or descriptor bytes. */
static bool hdsEpgText(ePyObject value, std::string &text, size_t limit)
{
	if (!PyUnicode_Check(value))
		return false;
	const char *utf8 = PyUnicode_AsUTF8(value);
	if (!utf8)
	{
		PyErr_Clear();
		return false;
	}
	size_t len = strnlen(utf8, limit + 1);
	if (len > limit)
	{
		len = limit;
		while (len && (static_cast<unsigned char>(utf8[len]) & 0xc0) == 0x80)
			--len;
	}
	text.assign(utf8, len);
	return true;
}

static unsigned char hdsEpgBcd(int value)
{
	return ((value / 10) << 4) | (value % 10);
}

/* A row read from Python, ready to be put in the guide: data = entire DVB event; id is written under lock. */
struct hdsEpgRand
{
	time_t start;
	int duration;
	int eventId;
	std::vector<unsigned char> data;
};

/* DVB event: standard 0x4d and 0x4e descriptors, with the UTF-8 mark our parser understands. False
   when time does not fit in format. */
static bool hdsEpgBuild(hdsEpgRand &row, const std::string &title, const std::string &subtitle, const std::string &description)
{
	const time_t start = row.start;
	const int duration = row.duration;
	struct tm utc;
	if (!gmtime_r(&start, &utc))
		return false;
	long long mjd = static_cast<long long>(start) / 86400 + 40587;
	if (mjd > 65535)
		return false;
	std::vector<unsigned char> &data = row.data;
	data.assign(12, 0);
	data[2] = mjd >> 8; data[3] = mjd & 255;
	data[4] = hdsEpgBcd(utc.tm_hour); data[5] = hdsEpgBcd(utc.tm_min); data[6] = hdsEpgBcd(utc.tm_sec);
	data[7] = hdsEpgBcd(duration / 3600); data[8] = hdsEpgBcd(duration / 60 % 60); data[9] = hdsEpgBcd(duration % 60);
	data.push_back(0x4d); data.push_back(7 + title.size() + subtitle.size());
	data.push_back('u'); data.push_back('n'); data.push_back('d');
	data.push_back(title.size() + 1); data.push_back(0x15);
	data.insert(data.end(), title.begin(), title.end());
	data.push_back(subtitle.size() + 1); data.push_back(0x15);
	data.insert(data.end(), subtitle.begin(), subtitle.end());
	// At most eight extended descriptors; every fragment is a complete UTF-8 string.
	std::vector<std::string> parts;
	for (size_t pos = 0; pos < description.size(); )
	{
		size_t end = std::min(pos + 248, description.size());
		while (end < description.size() && end > pos && (static_cast<unsigned char>(description[end]) & 0xc0) == 0x80)
			--end;
		parts.push_back(description.substr(pos, end - pos));
		pos = end;
	}
	for (size_t part = 0; part < parts.size(); ++part)
	{
		data.push_back(0x4e); data.push_back(7 + parts[part].size());
		data.push_back((part << 4) | (parts.size() - 1));
		data.push_back('u'); data.push_back('n'); data.push_back('d');
		data.push_back(0); data.push_back(parts[part].size() + 1); data.push_back(0x15);
		data.insert(data.end(), parts[part].begin(), parts[part].end());
	}
	data[10] = ((data.size() - 12) >> 8) & 15;
	data[11] = (data.size() - 12) & 255;
	return true;
}

static inline void hdsEpgSetId(std::vector<unsigned char> &data, int eventId)
{
	data[0] = eventId >> 8;
	data[1] = eventId & 255;
}

int eEPGCache::importEvents(ePyObject services, ePyObject events)
{
	/* cache is being destroyed or has been destroyed (interface exit): `this` may already be freed (hdsepgpoarta.h) */
	if (hdsepg::eInchisa())
		return 0;
	if (PyUnicode_Check(services) && PyList_Check(events))
	{
		const char *text = PyUnicode_AsUTF8(services);
		if (!text)
		{
			PyErr_Clear();
			return 0;
		}
		std::string reference(text);
		// XMLTV local sends batches of six fields. A direct address can come from
		// an importer with eight fields, including as single string and list.
		const eServiceReference ref(reference);
		if (ref.type == 4097 && (ref.path.empty() || ref.path.find("http://127.0.0.1:8897/tv/") == 0))
			return importIptvEvents(reference, events);
	}
	return importExternEvents(services, events);
}

int eEPGCache::importEvent(ePyObject service, ePyObject events)
{
	return importExternEvents(service, events);
}

/* Our XMLTV strict path: what is received and what is refused remained the same. Rows are read from Python before locks, and
   locks are taken without GIL: lookupEvent with convertFunc (EpgList) calls Python under cache_lock, so a thread waiting
   for cache_lock while holding the GIL would deadlock forever with the UI thread. */
/* Lockless path validation follows the existing strict path, kept untouched. */
static bool hdsEpgReadIptv(const std::string &reference, ePyObject events,
	uniqueEPGKey &key, std::vector<hdsEpgRand> &rows, time_t &now)
{
	// Narrow public entry point: no changes to DVB service priorities or EIT reception.
	eServiceReference ref(reference);
	if (ref.type != 4097 || !PyList_Check(events))
		return false;
	key = uniqueEPGKey(ref); // SID/ONID/TSID belong to the reference also when type is 4097
	if (key.sid <= 0 || key.sid > 65535 || (!key.tsid && !key.onid))
		return false;
	const Py_ssize_t count = PyList_Size(events);
	if (count < 0 || count > 128)
		return false;
	now = ::time(0);
	for (Py_ssize_t i = 0; i < count; ++i)
	{
		ePyObject row = PyList_GET_ITEM(events, i); // borrowed
		if (!PyTuple_Check(row) || PyTuple_Size(row) != 6)
			continue;
		ePyObject startObject = PyTuple_GET_ITEM(row, 0), durationObject = PyTuple_GET_ITEM(row, 1), idObject = PyTuple_GET_ITEM(row, 5);
		if (!PyLong_Check(startObject) || !PyLong_Check(durationObject) || !PyLong_Check(idObject))
			continue;
		long long startValue = PyLong_AsLongLong(startObject);
		long duration = PyLong_AsLong(durationObject), eventId = PyLong_AsLong(idObject);
		if (PyErr_Occurred())
		{
			PyErr_Clear();
			continue;
		}
		if (startValue < 0 || startValue > static_cast<long long>(now) + 7 * 86400 ||
			duration <= 0 || duration > 86400 || startValue + duration <= now || eventId < 0 || eventId > 65535)
			continue;
		time_t start = static_cast<time_t>(startValue);
		if (static_cast<long long>(start) != startValue)
			continue;
		std::string title, subtitle, description;
		if (!hdsEpgText(PyTuple_GET_ITEM(row, 2), title, 180) || title.empty() ||
			!hdsEpgText(PyTuple_GET_ITEM(row, 3), subtitle, 60) || !hdsEpgText(PyTuple_GET_ITEM(row, 4), description, 1800))
			continue;
		rows.push_back(hdsEpgRand());
		hdsEpgRand &nou = rows.back();
		nou.start = start;
		nou.duration = duration;
		nou.eventId = eventId;
		if (!hdsEpgBuild(nou, title, subtitle, description))
			rows.pop_back();
	}
	return true;
}

int eEPGCache::importIptvEvents(const std::string &reference, ePyObject events)
{
	// Narrow public entry point: no changes to DVB service priorities or EIT reception.
	eServiceReference ref(reference);
	if (ref.type != 4097 || !PyList_Check(events))
		return 0;
	uniqueEPGKey key(ref); // SID/ONID/TSID belong to the reference also when type is 4097
	if (key.sid <= 0 || key.sid > 65535 || (!key.tsid && !key.onid))
		return 0;
	const Py_ssize_t count = PyList_Size(events);
	if (count < 0 || count > 128)
		return 0;
	time_t now = ::time(0);
	std::vector<hdsEpgRand> rows;
	for (Py_ssize_t i = 0; i < count; ++i)
	{
		ePyObject row = PyList_GET_ITEM(events, i); // borrowed
		if (!PyTuple_Check(row) || PyTuple_Size(row) != 6)
			continue;
		ePyObject startObject = PyTuple_GET_ITEM(row, 0), durationObject = PyTuple_GET_ITEM(row, 1), idObject = PyTuple_GET_ITEM(row, 5);
		if (!PyLong_Check(startObject) || !PyLong_Check(durationObject) || !PyLong_Check(idObject))
			continue;
		long long startValue = PyLong_AsLongLong(startObject);
		long duration = PyLong_AsLong(durationObject), eventId = PyLong_AsLong(idObject);
		if (PyErr_Occurred())
		{
			PyErr_Clear();
			continue;
		}
		if (startValue < 0 || startValue > static_cast<long long>(now) + 7 * 86400 ||
			duration <= 0 || duration > 86400 || startValue + duration <= now || eventId < 0 || eventId > 65535)
			continue;
		time_t start = static_cast<time_t>(startValue);
		if (static_cast<long long>(start) != startValue)
			continue;
		std::string title, subtitle, description;
		if (!hdsEpgText(PyTuple_GET_ITEM(row, 2), title, 180) || title.empty() ||
			!hdsEpgText(PyTuple_GET_ITEM(row, 3), subtitle, 60) || !hdsEpgText(PyTuple_GET_ITEM(row, 4), description, 1800))
			continue;
		rows.push_back(hdsEpgRand());
		hdsEpgRand &nou = rows.back();
		nou.start = start;
		nou.duration = duration;
		nou.eventId = eventId;
		if (!hdsEpgBuild(nou, title, subtitle, description))
			rows.pop_back();
	}
	int imported = 0;
	Py_BEGIN_ALLOW_THREADS
	{
	/* gate count until the brace below, i.e., before GIL: ~eEPGCache waits for it while holding the GIL */
	hdsepg::Import poarta;
	// The static writer lock also guards every member read against destruction.
	if (poarta.deschisa())
	{
		singleLock writers(import_lock);
		if (!hdsepg::eInchisa())
		{
			if (m_flushPending.load() == 0)
			{
				singleLock lock(cache_lock);
				imported = importIptvRows(key, rows, now);
			}
			else
				eDebug("[EPGC] import IPTV refuzat: golirea ghidului nu este confirmata");
		}
	}
	}
	Py_END_ALLOW_THREADS
	return imported;
}

/* A lock attempted only once: the destructor releases it before returning to GIL. */
class hdsEpgTryLock
{
	pthread_mutex_t &m_lock;
	bool m_locked;
public:
	explicit hdsEpgTryLock(pthread_mutex_t &lock): m_lock(lock), m_locked(pthread_mutex_trylock(&lock) == 0) {}
	~hdsEpgTryLock() { if (m_locked) pthread_mutex_unlock(&m_lock); }
	bool locked() const { return m_locked; }
private:
	hdsEpgTryLock(const hdsEpgTryLock &);
	hdsEpgTryLock &operator=(const hdsEpgTryLock &);
};
// HDS: lock end without waiting

int eEPGCache::tryImportEvents(ePyObject services, ePyObject events)
{
	if (hdsepg::eInchisa() || !PyUnicode_Check(services))
		return 0;
	const char *text = PyUnicode_AsUTF8(services);
	if (!text)
	{
		PyErr_Clear();
		return 0;
	}
	uniqueEPGKey key;
	std::vector<hdsEpgRand> rows;
	time_t now;
	if (!hdsEpgReadIptv(std::string(text), events, key, rows, now))
		return 0;
	int imported = 0;
	Py_BEGIN_ALLOW_THREADS
	{
		hdsepg::Import poarta;
		if (poarta.deschisa())
		{
			hdsEpgTryLock writers(import_lock);
			if (!writers.locked())
				imported = hdsepg::eInchisa() ? 0 : -1;
			else if (!hdsepg::eInchisa())
			{
				hdsEpgTryLock lock(cache_lock);
				if (!lock.locked() || m_flushPending.load() != 0)
					imported = -1;
				else
					imported = importIptvRows(key, rows, now);
			}
		}
	}
	Py_END_ALLOW_THREADS
	return imported;
}

int eEPGCache::importIptvRows(const uniqueEPGKey &key, std::vector<hdsEpgRand> &rows, time_t now)
{
	int imported = 0;
	std::pair<eventMap,timeMap> &service = eventDB[key];
	// At namespace zero the old key remains. We do not overwrite DVB data.
	for (eventMap::const_iterator item = service.first.begin(); item != service.first.end(); ++item)
		if (!item->second->imported())
			return 0;
	if (service.first.size() > 256)
		return 0;
	// A refresh does not accumulate expired data while waiting for the regular cleaner.
	for (timeMap::iterator it = service.second.begin(); it != service.second.end(); )
	{
		if (it->first + it->second->getDuration() <= now)
		{
			eventData *old = it->second;
			service.first.erase(old->getEventID());
			service.second.erase(it++);
			delete old;
		}
		else
			++it;
	}
	for (size_t i = 0; i < rows.size(); ++i)
	{
		hdsEpgRand &row = rows[i];
		const time_t start = row.start;
		const int duration = row.duration;
		long eventId = row.eventId;
		// Same start replaces the same entry. Probe a free 16-bit id on a collision.
		timeMap::iterator existing = service.second.find(start);
		if (existing != service.second.end())
			eventId = existing->second->getEventID();
		else
		{
			if (!eventId)
				eventId = 1;
			while (service.first.find(eventId) != service.first.end())
				eventId = eventId == 65535 ? 1 : eventId + 1;
		}
		hdsEpgSetId(row.data, eventId);
		// A moved programme replaces imported intervals that overlap it; both indices stay consistent.
		int oldCost = 0, oldCount = 0;
		for (timeMap::const_iterator item = service.second.begin(); item != service.second.end() && item->first < start + duration; ++item)
			if (item->first + item->second->getDuration() > start && !(item->second->ImportedCost & eventData::EXTERN_COST))
			{
				oldCost += item->second->ImportedCost;
				++oldCount;
			}
		// Reserve descriptor payload plus allocation/map overhead, independently of the DVB guide.
		if (service.first.size() - oldCount >= 256 || eventData::ImportedCount - oldCount >= 40000 ||
			eventData::ImportedBytes - oldCost + row.data.size() + 768 > 32 * 1024 * 1024)
			continue;
		eventData *event = new eventData(reinterpret_cast<const eit_event_struct*>(&row.data[0]), row.data.size(), eventData::IMPORT_IPTV);
		for (timeMap::iterator item = service.second.begin(); item != service.second.end() && item->first < start + duration; )
		{
			if (item->first + item->second->getDuration() > start)
			{
				eventData *old = item->second;
				service.first.erase(old->getEventID());
				service.second.erase(item++);
				delete old;
			}
			else
				++item;
		}
		service.first[eventId] = event;
		service.second[start] = event;
		++imported;
	}
	// Refused batches cannot leave an unlimited number of empty map entries.
	if (service.first.empty())
		eventDB.erase(key);
	return imported;
}

/* ------------------------------------------------------------------------------------------------------------------
   External guide plugins send service references and programme tuples.
   Real DVB events and internal XMLTV keep priority at equal start times or overlaps
   beyond EXTERN_SUPRAPUNERE. Long DVB fillers yield to the external schedule.
   A repeated import replaces previous external rows. Category and rating are not cached.
   ------------------------------------------------------------------------------------------------------------------ */

/* Plugin texts: str, bytes, int (converts "1984" to number) or None (empty XML element). */
static bool hdsEpgTextExtern(ePyObject value, std::string &text, size_t limit)
{
	PyObject *object = value;
	if (object == Py_None)
	{
		text.clear();
		return true;
	}
	if (PyUnicode_Check(object))
		return hdsEpgText(value, text, limit);
	ePyObject converted;
	if (PyBytes_Check(object))
		converted = PyUnicode_DecodeUTF8(PyBytes_AS_STRING(object), PyBytes_GET_SIZE(object), "replace");
	else if (PyLong_Check(object))
		converted = PyObject_Str(object);
	else
		return false;
	if (!converted)
	{
		PyErr_Clear();
		return false;
	}
	bool ok = hdsEpgText(converted, text, limit);
	Py_DECREF(converted);
	return ok;
}

/* Only services the guide can actually show; sid 0 are groups and folders, and without tsid and onid the key would
   be the same for different channels. */
static bool hdsEpgKeyExtern(const std::string &text, uniqueEPGKey &key)
{
	eServiceReference ref(text);
	/* UNF1312A (13.12.2026, AS1039): and IPTV channels on ServiceApp/exteplayer3 (5001, 5002) and on 8193 have guide from
	   external import, with common guide key; before they were discarded without trace. */
	if (ref.type != eServiceReference::idDVB && ref.type != 4097 && ref.type != 5001 && ref.type != 5002 && ref.type != 8193)
		return false;
	if (ref.flags & (eServiceReference::isDirectory | eServiceReference::isMarker | eServiceReference::isGroup))
		return false;
	key = uniqueEPGKey(ref);
	return key.sid > 0 && key.sid <= 65535 && (key.tsid > 0 || key.onid > 0);
}

static bool hdsEpgAddKey(ePyObject item, std::vector<uniqueEPGKey> &keys)
{
	if (!PyUnicode_Check(item))
		return false;
	const char *text = PyUnicode_AsUTF8(item);
	if (!text)
	{
		PyErr_Clear();
		return false;
	}
	uniqueEPGKey key;
	if (!hdsEpgKeyExtern(text, key))
		return false;
	// two references of the same service (1:0:1 and 1:0:19) are a single entry in the guide
	if (std::find(keys.begin(), keys.end(), key) == keys.end())
		keys.push_back(key);
	return true;
}

static inline bool hdsEpgSeq(ePyObject object)
{
	return PyList_Check(object) || PyTuple_Check(object);
}

static inline Py_ssize_t hdsEpgSeqSize(ePyObject object)
{
	return PyList_Check(object) ? PyList_Size(object) : PyTuple_Size(object);
}

static inline ePyObject hdsEpgSeqItem(ePyObject object, Py_ssize_t i)
{
	return PyList_Check(object) ? PyList_GET_ITEM(object, i) : PyTuple_GET_ITEM(object, i);
}

/* Read available RAM and its reserve from the same snapshot. A missing
   MemAvailable still returns -1, as on older kernels. */
static long hdsEpgMemAvailable(long &prag)
{
	const char *const overrideKb = getenv("HDS_EPG_MEMORIE_MIN_KB");
	const long defaultKb = overrideKb ? atol(overrideKb) : EXTERN_MEMORIE_MIN_KB;
	prag = defaultKb;
	long kb = -1, total = 0, cma = 0, swap = 0;
	FILE *f = fopen("/proc/meminfo", "r");
	if (!f)
		return kb;
	char line[128];
	while (fgets(line, sizeof(line), f))
	{
		switch (line[0])
		{
		case 'M':
			if (sscanf(line, "MemAvailable: %ld", &kb) != 1)
				sscanf(line, "MemTotal: %ld", &total);
			break;
		case 'S':
			sscanf(line, "SwapFree: %ld", &swap);
			break;
		case 'C':
			sscanf(line, "CmaTotal: %ld", &cma);
			break;
		}
	}
	fclose(f);

	// On small receivers video CMA can leave less than 96 MiB available even at idle.
	// Limit the reserve to a sixth of non-CMA RAM or credit half the free swap,
	// whichever helps more. Keep 48 MiB of real RAM even with ample swap.
	if (!overrideKb && cma >= 0 && total > cma && total - cma <= 1024 * 1024)
	{
		const long ramKb = total - cma;
		prag = std::max(48L * 1024, std::min(ramKb / 6, defaultKb - std::max(0L, swap) / 2));
	}
	return kb;
}

/* Protected by import_lock. Check at the start of each import and then
   every 512 insertions, even if the previous import stopped under pressure. */
static int hdsEpgPanaLaCitire = 0;
static bool hdsEpgMemorieBuna(int inserari)
{
	static bool buna = true;
	hdsEpgPanaLaCitire -= inserari;
	if (hdsEpgPanaLaCitire <= 0)
	{
		hdsEpgPanaLaCitire = 512;
		long prag;
		const long kb = hdsEpgMemAvailable(prag);
		bool acum = kb < 0 || kb >= prag;
		if (acum != buna)
			eDebug("[EPGC] import extern: %s (%ld KB disponibili, prag %ld KB)", acum ? "reluat" : "oprit, memorie putina", kb, prag);
		buna = acum;
	}
	return buna;
}

/* Under import_lock, reset the budget and refusal count after a long pause. */
void eEPGCache::externLocLaInceput(time_t now)
{
	const bool nou = m_externUltimApel == 0 || now < m_externUltimApel || now - m_externUltimApel > EXTERN_PAUZA_IMPORT;
	m_externUltimApel = now;
	if (!nou)
		return;
	long long discKb = -1;
	struct statfs s;
	if (m_filename[0])
	{
		std::string dosar(m_filename);
		size_t bara = dosar.rfind('/');
		dosar = bara == std::string::npos || bara == 0 ? std::string("/") : dosar.substr(0, bara);
		if (statfs(dosar.c_str(), &s) == 0)
			discKb = (long long)s.f_bavail * (long long)s.f_bsize / 1024;
	}
	hdsEpgPanaLaCitire = 0;
	long prag;
	const long memorieKb = hdsEpgMemAvailable(prag);
	hdsEpgLoc loc = hdsEpgLocSocotit(eventData::ExternBytes, eventData::ExternCount, memorieKb, prag, discKb, EXTERN_OCTETI,
		EXTERN_TOTAL, EXTERN_OCTETI_MAX);
	m_externLocOcteti = (int)loc.octeti;
	m_externLocEvenimente = (int)loc.evenimente;
	m_externPlinAnuntat = false;
	m_externRefuzate = 0;
	eDebug("[EPGC] import extern: loc pentru %d evenimente, %d MiB (in ghid %d evenimente, %d MiB; memorie disponibila %ld KB, "
		"disc liber %lld KB)", m_externLocEvenimente, m_externLocOcteti >> 20, eventData::ExternCount,
		eventData::ExternBytes >> 20, memorieKb, discKb);
}

int eEPGCache::getExternRefused()
{
	return m_externRefuzate.load();
}

int eEPGCache::importExternEvents(ePyObject services, ePyObject events)
{
	std::vector<uniqueEPGKey> keys;
	if (PyUnicode_Check(services))
		hdsEpgAddKey(services, keys);
	else if (hdsEpgSeq(services))
	{
		const Py_ssize_t count = std::min(hdsEpgSeqSize(services), (Py_ssize_t)EXTERN_SERVICII_APEL);
		for (Py_ssize_t i = 0; i < count; ++i)
			hdsEpgAddKey(hdsEpgSeqItem(services, i), keys);
	}
	if (keys.empty() || !hdsEpgSeq(events))
		return 0;
	const Py_ssize_t count = std::min(hdsEpgSeqSize(events), (Py_ssize_t)EXTERN_RANDURI_APEL);
	const time_t now = ::time(0);
	std::vector<hdsEpgRand> rows;
	for (Py_ssize_t i = 0; i < count; ++i)
	{
		ePyObject row = hdsEpgSeqItem(events, i);
		if (!hdsEpgSeq(row) || hdsEpgSeqSize(row) < 5)
			continue;
		ePyObject startObject = hdsEpgSeqItem(row, 0), durationObject = hdsEpgSeqItem(row, 1);
		if (!PyLong_Check(startObject) || !PyLong_Check(durationObject))
			continue;
		long long startValue = PyLong_AsLongLong(startObject);
		long duration = PyLong_AsLong(durationObject);
		if (PyErr_Occurred())
		{
			PyErr_Clear();
			continue;
		}
		if (startValue < 0 || startValue > static_cast<long long>(now) + EXTERN_ORIZONT ||
			duration <= 0 || duration > 86400 || startValue + duration <= now)
			continue;
		time_t start = static_cast<time_t>(startValue);
		if (static_cast<long long>(start) != startValue)
			continue;
		std::string title, subtitle, description;
		if (!hdsEpgTextExtern(hdsEpgSeqItem(row, 2), title, 180) || title.empty() ||
			!hdsEpgTextExtern(hdsEpgSeqItem(row, 3), subtitle, 240 - title.size()) ||
			!hdsEpgTextExtern(hdsEpgSeqItem(row, 4), description, 1800))
			continue;
		rows.push_back(hdsEpgRand());
		hdsEpgRand &nou = rows.back();
		nou.start = start;
		nou.duration = duration;
		nou.eventId = 0;
		if (!hdsEpgBuild(nou, title, subtitle, description))
			rows.pop_back();
	}
	if (rows.empty())
		return 0;
	int accepted = 0;
	Py_BEGIN_ALLOW_THREADS
	{
	/* as in importIptvEvents: count until the brace before GIL */
	hdsepg::Import poarta;
	// Release the writer lock between polls so the EPG thread can finish a flush/save.
	for (int i = 0; poarta.deschisa() && !hdsepg::eInchisa() && i < 3000; ++i)
	{
		bool asteapta;
		{
			singleLock writers(import_lock);
			if (hdsepg::eInchisa())
				break;
			asteapta = m_flushPending.load() > 0 && m_running;
		}
		if (!asteapta)
			break;
		usleep(10000);
	}
	if (poarta.deschisa())
	{
		singleLock writers(import_lock);
		if (!hdsepg::eInchisa())
		{
			if (m_flushPending.load() == 0)
			{
				externLocLaInceput(now);
				if (hdsEpgMemorieBuna(keys.size() * rows.size()))
				{
					singleLock lock(cache_lock);
					for (size_t k = 0; k < keys.size(); ++k)
					{
						for (size_t i = 0; i < rows.size(); ++i)
							if (importExternRow(keys[k], rows[i]))
								++accepted;
						eventCache::iterator it = eventDB.find(keys[k]);
						if (it != eventDB.end() && it->second.first.empty() && it->second.second.empty())
							eventDB.erase(it);
					}
				}
				else
				{
					m_externPlafon += keys.size() * rows.size();
					m_externRefuzate += keys.size() * rows.size();
				}
				m_externAcceptate += accepted;
			}
			else
				eDebug("[EPGC] import extern refuzat: golirea ghidului nu este confirmata");
		}
	}
	}
	Py_END_ALLOW_THREADS
	return accepted;
}

static bool hdsDvbPlaceholder(const eit_event_struct *eit, int duration, const uniqueEPGKey &key);

// Both EIT and external import run off the service database's owner thread.
// Read only this sorted snapshot under cache_lock, never the live database.
using EpgServiceNames = std::vector<std::pair<uniqueEPGKey, std::string> >;
static EpgServiceNames &hdsEpgServiceNames()
{
	static EpgServiceNames names;
	return names;
}

static std::string hdsEpgTitle(const std::string &name)
{
	std::string result;
	bool space = false;
	for (char c : name)
	{
		if (c == ' ' || c == '\t' || c == '\r' || c == '\n')
		{
			space = !result.empty();
			continue;
		}
		if (space)
			result += ' ';
		space = false;
		result += c >= 'A' && c <= 'Z' ? c + ('a' - 'A') : c;
	}
	return result;
}

static bool hdsEpgChannelTitle(const uniqueEPGKey &key, const std::string &title)
{
	const EpgServiceNames &names = hdsEpgServiceNames();
	auto it = std::lower_bound(names.begin(), names.end(), key,
		[](const EpgServiceNames::value_type &entry, const uniqueEPGKey &k) { return entry.first < k; });
	if (it == names.end() || !(it->first == key))
		return false;
	// Different satellites can share the same triplet. Never guess which one won.
	for (; it != names.end() && it->first == key; ++it)
		if (it->second != title)
			return false;
	return true;
}

// A long EIT filler may arrive before the first import, from disk, or on every tune.
// Check all languages. A single genuine title or a malformed descriptor keeps DVB priority.
static bool hdsDvbPlaceholder(const eit_event_struct *eit, int duration, const uniqueEPGKey &key)
{
	if (duration <= 6 * 3600)
		return false;
	const __u8 *p = reinterpret_cast<const __u8 *>(eit) + EIT_LOOP_SIZE;
	int left = HILO(eit->descriptors_loop_length);
	while (left >= 2)
	{
		const int size = 2 + p[1];
		if (size > left)
			return false;
		if (p[0] == SHORT_EVENT_DESCRIPTOR)
		{
			if (size < 7 || 7 + p[5] > size || 7 + p[5] + p[6 + p[5]] != size)
				return false;
			if (p[5])
			{
				if ((p[6] == 0x10 && p[5] < 3) || (p[6] == 0x11 && !(p[5] & 1)))
					return false;
				const std::string name = convertDVBUTF8(p + 6, p[5], 1, 0);
				if (name.empty())
					return false;
				const std::string normalized = hdsEpgTitle(name);
				if (!normalized.empty() && normalized != "no information" && normalized != "noinformation"
					&& !hdsEpgChannelTitle(key, normalized))
					return false;
			}
		}
		left -= size;
		p += size;
	}
	return left == 0;
}

bool eEPGCache::importExternRow(const uniqueEPGKey &key, hdsEpgRand &row)
{
	std::pair<eventMap,timeMap> &service = eventDB[key];
	const time_t start = row.start, end = start + row.duration;
	const int cost = row.data.size() + EXTERN_COST_NOD;
	int oldCost = 0, oldCount = 0;
	std::vector<timeMap::iterator> old;
	// Two BCD digits encode up to 99 hours. Include fillers starting more than two days ago.
	for (timeMap::iterator item = service.second.lower_bound(start - 100 * 3600); item != service.second.end() && item->first < end; ++item)
	{
		eventData *existing = item->second;
		const int duration = existing->getDuration();
		const time_t otherEnd = item->first + duration;
		const time_t overlap = std::min(end, otherEnd) - std::max(start, item->first);
		if (item->first != start && overlap <= 0)
			continue;
		if (duration > 6 * 3600 && (existing->type == NOWNEXT || existing->type == SCHEDULE || existing->type == SCHEDULE_OTHER)
			&& hdsDvbPlaceholder(existing->get(), duration, key))
		{
			old.push_back(item);
			continue;
		}
		if (item->first != start && overlap <= EXTERN_SUPRAPUNERE)
			continue;
		if (!(existing->ImportedCost & eventData::EXTERN_COST))
		{
			++m_externColiziuni;
			return false;
		}
		oldCost += item->second->ImportedCost & ~eventData::EXTERN_COST;
		++oldCount;
		old.push_back(item);
	}
	if (service.first.size() - old.size() >= EXTERN_PE_SERVICIU)
	{
		++m_externPlafon;
		return false;
	}
	// Only imported rows return space to the global external budget.
	if (eventData::ExternCount - oldCount >= m_externLocEvenimente || eventData::ExternBytes - oldCost + cost > m_externLocOcteti)
	{
		++m_externPlafon;
		++m_externRefuzate;
		if (!m_externPlinAnuntat)
		{
			m_externPlinAnuntat = true;
			eDebug("[EPGC] import extern: ghidul importat s-a umplut (%d evenimente, %d MiB din %d MiB socotiti la inceputul "
				"importului dupa memoria si discul receptorului); emisiunile care urmeaza nu mai intra. Mai putine surse in "
				"EPG Import lasa loc celor dorite.", eventData::ExternCount, eventData::ExternBytes >> 20, m_externLocOcteti >> 20);
		}
		return false;
	}
	for (size_t i = 0; i < old.size(); ++i)
	{
		eventData *replaced = old[i]->second;
		service.first.erase(replaced->getEventID());
		service.second.erase(old[i]);
		delete replaced;
	}
	// same start gives same id, so timers linked to id remain valid on a reimport
	int eventId = (start / 60) & 0xffff;
	if (!eventId)
		eventId = 1;
	int probe = 0;
	while (service.first.find(eventId) != service.first.end())
	{
		eventId = eventId == 65535 ? 1 : eventId + 1;
		if (++probe > 65535)
		{
			++m_externPlafon;
			return false;
		}
	}
	hdsEpgSetId(row.data, eventId);
	eventData *event = new eventData(reinterpret_cast<const eit_event_struct*>(&row.data[0]), row.data.size(), eventData::IMPORT_EXTERN);
	service.first[eventId] = event;
	service.second[start] = event;
	return true;
}

void eEPGCache::updateServiceNames(const std::map<eServiceReferenceDVB, ePtr<eDVBService> > &services)
{
	EpgServiceNames names;
	names.reserve(services.size());
	for (const auto &entry : services)
		names.emplace_back(uniqueEPGKey(entry.first), hdsEpgTitle(entry.second->m_service_name));
	std::sort(names.begin(), names.end());
	singleLock lock(cache_lock);
	hdsEpgServiceNames().swap(names);
}

void eEPGCache::timeUpdated()
{
	if (strlen(m_filename))
	{
		if (!sync())
		{
			eDebug("[EPGC] time updated.. start EPG Mainloop");
			run();
			singleLock s(channel_map_lock);
			channelMapIterator it = m_knownChannels.begin();
			for (; it != m_knownChannels.end(); ++it)
			{
				if (it->second->state == -1) {
					it->second->state=0;
					messages.send(Message(Message::startChannel, it->first));
				}
			}
		} else
			messages.send(Message(Message::timeChanged));
	}
	else
		eDebug("[EPGC] time updated.. but cache file not set yet.. dont start epg!!");
}

void eEPGCache::DVBChannelAdded(eDVBChannel *chan)
{
	if ( chan )
	{
//		eDebug("[eEPGCache] add channel %p", chan);
		channel_data *data = new channel_data(this);
		data->channel = chan;
		data->prevChannelState = -1;
#ifdef ENABLE_PRIVATE_EPG
		data->m_PrivatePid = -1;
#endif
#ifdef ENABLE_MHW_EPG
		data->m_mhw2_channel_pid = 0x231; // defaults for astra 19.2 D+
		data->m_mhw2_title_pid = 0x234; // defaults for astra 19.2 D+
		data->m_mhw2_summary_pid = 0x236; // defaults for astra 19.2 D+
#endif
		singleLock s(channel_map_lock);
		m_knownChannels.insert( std::pair<iDVBChannel*, channel_data* >(chan, data) );
		chan->connectStateChange(sigc::mem_fun(*this, &eEPGCache::DVBChannelStateChanged), data->m_stateChangedConn);
	}
}

void eEPGCache::DVBChannelRunning(iDVBChannel *chan)
{
	channelMapIterator it =
		m_knownChannels.find(chan);
	if ( it == m_knownChannels.end() )
		eDebug("[eEPGCache] will start non existing channel %p !!!", chan);
	else
	{
		channel_data &data = *it->second;
		ePtr<eDVBResourceManager> res_mgr;
		if ( eDVBResourceManager::getInstance( res_mgr ) )
			eDebug("[eEPGCache] no res manager!!");
		else
		{
			ePtr<iDVBDemux> demux;
			if ( data.channel->getDemux(demux, 0) )
			{
				eDebug("[eEPGCache] no demux!!");
				return;
			}
			else
			{
				RESULT res = demux->createSectionReader( this, data.m_NowNextReader );
				if ( res )
				{
					eDebug("[eEPGCache] couldnt initialize nownext reader!!");
					return;
				}

				res = demux->createSectionReader( this, data.m_ScheduleReader );
				if ( res )
				{
					eDebug("[eEPGCache] couldnt initialize schedule reader!!");
					return;
				}

				res = demux->createSectionReader( this, data.m_ScheduleOtherReader );
				if ( res )
				{
					eDebug("[eEPGCache] couldnt initialize schedule other reader!!");
					return;
				}

				res = demux->createSectionReader( this, data.m_ViasatReader );
				if ( res )
				{
					eDebug("[eEPGCache] couldnt initialize viasat reader!!");
					return;
				}
#ifdef ENABLE_PRIVATE_EPG
				res = demux->createSectionReader( this, data.m_PrivateReader );
				if ( res )
				{
					eDebug("[eEPGCache] couldnt initialize private reader!!");
					return;
				}
#endif
#ifdef ENABLE_MHW_EPG
				res = demux->createSectionReader( this, data.m_MHWReader );
				if ( res )
				{
					eDebug("[eEPGCache] couldnt initialize mhw reader!!");
					return;
				}
				res = demux->createSectionReader( this, data.m_MHWReader2 );
				if ( res )
				{
					eDebug("[eEPGCache] couldnt initialize mhw reader!!");
					return;
				}
#endif
				if (m_running) {
					data.state=0;
					messages.send(Message(Message::startChannel, chan));
					// -> gotMessage -> changedService
				}
				else
					data.state=-1;
			}
		}
	}
}

void eEPGCache::DVBChannelStateChanged(iDVBChannel *chan)
{
	channelMapIterator it =
		m_knownChannels.find(chan);
	if ( it != m_knownChannels.end() )
	{
		int state=0;
		chan->getState(state);
		if ( it->second->prevChannelState != state )
		{
			switch (state)
			{
				case iDVBChannel::state_ok:
				{
					eDebug("[eEPGCache] channel %p running", chan);
					DVBChannelRunning(chan);
					break;
				}
				case iDVBChannel::state_release:
				{
					eDebug("[eEPGCache] remove channel %p", chan);
					if (it->second->state >= 0)
						messages.send(Message(Message::leaveChannel, chan));
					pthread_mutex_lock(&it->second->channel_active);
					singleLock s(channel_map_lock);
					m_knownChannels.erase(it);
					pthread_mutex_unlock(&it->second->channel_active);
					delete it->second;
					it->second=0;
					// -> gotMessage -> abortEPG
					break;
				}
				default: // ignore all other events
					return;
			}
			if (it->second)
				it->second->prevChannelState = state;
		}
	}
}

bool eEPGCache::FixOverlapping(std::pair<eventMap,timeMap> &servicemap, time_t TM, int duration, const timeMap::iterator &tm_it, const uniqueEPGKey &service)
{
	bool ret = false;
	timeMap::iterator tmp = tm_it;
	while ((tmp->first+tmp->second->getDuration()-300) > TM)
	{
		if(tmp->first != TM 
#ifdef ENABLE_PRIVATE_EPG
			&& tmp->second->type != PRIVATE 
#endif
#ifdef ENABLE_MHW
			&& tmp->second->type != MHW
#endif
			)
		{
			__u16 event_id = tmp->second->getEventID();
			servicemap.first.erase(event_id);
#ifdef EPG_DEBUG
			Event evt((uint8_t*)tmp->second->get());
			eServiceEvent event;
			event.parseFrom(&evt, service.tsid<<16|service.onid);
			eDebug("(1)erase no more used event %04x %d\n%s %s\n%s",
				service.sid, event_id,
				event.getBeginTimeString().c_str(),
				event.getEventName().c_str(),
				event.getExtendedDescription().c_str());
#endif
			delete tmp->second;
			if (tmp == servicemap.second.begin())
			{
				servicemap.second.erase(tmp);
				break;
			}
			else
				servicemap.second.erase(tmp--);
			ret = true;
		}
		else
		{
			if (tmp == servicemap.second.begin())
				break;
			--tmp;
		}
	}

	tmp = tm_it;
	while(tmp->first < (TM+duration-300))
	{
		if (tmp->first != TM && tmp->second->type != PRIVATE)
		{
			__u16 event_id = tmp->second->getEventID();
			servicemap.first.erase(event_id);
#ifdef EPG_DEBUG  
			Event evt((uint8_t*)tmp->second->get());
			eServiceEvent event;
			event.parseFrom(&evt, service.tsid<<16|service.onid);
			eDebug("(2)erase no more used event %04x %d\n%s %s\n%s",
				service.sid, event_id,
				event.getBeginTimeString().c_str(),
				event.getEventName().c_str(),
				event.getExtendedDescription().c_str());
#endif
			delete tmp->second;
			servicemap.second.erase(tmp++);
			ret = true;
		}
		else
			++tmp;
		if (tmp == servicemap.second.end())
			break;
	}
	return ret;
}

void eEPGCache::sectionRead(const __u8 *data, int source, channel_data *channel)
{
	eit_t *eit = (eit_t*) data;

	int len=HILO(eit->section_length)-1;//+3-4;
	int ptr=EIT_SIZE;
	if ( ptr >= len )
		return;

	// This fixed the EPG on the Multichoice irdeto systems
	// the EIT packet is non-compliant.. their EIT packet stinks
	if ( data[ptr-1] < 0x40 )
		--ptr;

	// Cablecom HACK .. tsid / onid in eit data are incorrect.. so we use
	// it from running channel (just for current transport stream eit data)
	bool use_transponder_chid = source == SCHEDULE || (source == NOWNEXT && data[0] == 0x4E);
	eDVBChannelID chid = channel->channel->getChannelID();
	uniqueEPGKey service( HILO(eit->service_id),
		use_transponder_chid ? chid.original_network_id.get() : HILO(eit->original_network_id),
		use_transponder_chid ? chid.transport_stream_id.get() : HILO(eit->transport_stream_id));

	eit_event_struct* eit_event = (eit_event_struct*) (data+ptr);
	int eit_event_size;
	int duration;

	time_t TM = parseDVBtime(
			eit_event->start_time_1,
			eit_event->start_time_2,
			eit_event->start_time_3,
			eit_event->start_time_4,
			eit_event->start_time_5);
	time_t now = ::time(0);

	if ( TM != 3599 && TM > -1)
		channel->haveData |= source;

	singleLock s(cache_lock);
	// hier wird immer eine eventMap zurück gegeben.. entweder eine vorhandene..
	// oder eine durch [] erzeugte
	std::pair<eventMap,timeMap> &servicemap = eventDB[service];
	eventMap::iterator prevEventIt = servicemap.first.end();
	timeMap::iterator prevTimeIt = servicemap.second.end();

	while (ptr<len)
	{
		__u16 event_hash;
		eit_event_size = HILO(eit_event->descriptors_loop_length)+EIT_LOOP_SIZE;

		duration = fromBCD(eit_event->duration_1)*3600+fromBCD(eit_event->duration_2)*60+fromBCD(eit_event->duration_3);
		TM = parseDVBtime(
			eit_event->start_time_1,
			eit_event->start_time_2,
			eit_event->start_time_3,
			eit_event->start_time_4,
			eit_event->start_time_5,
			&event_hash);

		if ( TM == 3599 )
			goto next;

		if ( TM != 3599 && (TM+duration < now || TM > now+14*24*60*60) )
			goto next;

		if ( now <= (TM+duration) || TM == 3599 /*NVOD Service*/ )  // old events should not be cached
		{
			__u16 event_id = HILO(eit_event->event_id);
			eventData *evt = 0;
			int ev_erase_count = 0;
			int tm_erase_count = 0;

			if (event_id == 0) {
				// hack for some polsat services on 13.0E..... but this also replaces other valid event_ids with value 0..
				// but we dont care about it...
				event_id = event_hash;
				eit_event->event_id_hi = event_hash >> 8;
				eit_event->event_id_lo = event_hash & 0xFF;
			}

			// search in eventmap
			eventMap::iterator ev_it =
				servicemap.first.find(event_id);

			// A filler can replace an import by ID or start time before FixOverlapping.
			// Keep it available on services without a competing imported programme.
			if ((source == NOWNEXT || source == SCHEDULE || source == SCHEDULE_OTHER)
				&& eit_event_size <= len - ptr && hdsDvbPlaceholder(eit_event, duration, service))
			{
				if (ev_it != servicemap.first.end() && ev_it->second->ImportedCost)
					goto next;
				// Both import APIs limit programme duration to one day.
				for (auto it = servicemap.second.lower_bound(TM - 86400);
					it != servicemap.second.end() && it->first < TM + duration; ++it)
					if (it->second->ImportedCost && it->first + it->second->getDuration() > TM)
						goto next;
			}

//			eDebug("event_id is %d sid is %04x", event_id, service.sid);

			// entry with this event_id is already exist ?
			if ( ev_it != servicemap.first.end() )
			{
				if ( source > ev_it->second->type )  // update needed ?
					goto next; // when not.. then skip this entry

				// search this event in timemap
				timeMap::iterator tm_it_tmp =
					servicemap.second.find(ev_it->second->getStartTime());

				if ( tm_it_tmp != servicemap.second.end() )
				{
					if ( tm_it_tmp->first == TM ) // just update eventdata
					{
						// exempt memory
						eventData *tmp = ev_it->second;
						ev_it->second = tm_it_tmp->second =
							new eventData(eit_event, eit_event_size, source);
						if (FixOverlapping(servicemap, TM, duration, tm_it_tmp, service))
						{
							prevEventIt = servicemap.first.end();
							prevTimeIt = servicemap.second.end();
						}
						delete tmp;
						goto next;
					}
					else  // event has new event begin time
					{
						tm_erase_count++;
						// delete the found record from timemap
						servicemap.second.erase(tm_it_tmp);
						prevTimeIt=servicemap.second.end();
					}
				}
			}

			// search in timemap, for check of a case if new time has coincided with time of other event
			// or event was is not found in eventmap
			timeMap::iterator tm_it =
				servicemap.second.find(TM);

			if ( tm_it != servicemap.second.end() )
			{
				// event with same start time but another event_id...
				if ( source > tm_it->second->type &&
					ev_it == servicemap.first.end() )
					goto next; // when not.. then skip this entry

				// search this time in eventmap
				eventMap::iterator ev_it_tmp =
					servicemap.first.find(tm_it->second->getEventID());

				if ( ev_it_tmp != servicemap.first.end() )
				{
					ev_erase_count++;
					// delete the found record from eventmap
					servicemap.first.erase(ev_it_tmp);
					prevEventIt=servicemap.first.end();
				}
			}
			evt = new eventData(eit_event, eit_event_size, source);
#ifdef EPG_DEBUG
			bool consistencyCheck=true;
#endif
			if (ev_erase_count > 0 && tm_erase_count > 0) // 2 different pairs have been removed
			{
				// exempt memory
				delete ev_it->second;
				delete tm_it->second;
				ev_it->second=evt;
				tm_it->second=evt;
			}
			else if (ev_erase_count == 0 && tm_erase_count > 0)
			{
				// exempt memory
				delete ev_it->second;
				tm_it=prevTimeIt=servicemap.second.insert( prevTimeIt, std::pair<const time_t, eventData*>( TM, evt ) );
				ev_it->second=evt;
			}
			else if (ev_erase_count > 0 && tm_erase_count == 0)
			{
				// exempt memory
				delete tm_it->second;
				ev_it=prevEventIt=servicemap.first.insert( prevEventIt, std::pair<const __u16, eventData*>( event_id, evt) );
				tm_it->second=evt;
			}
			else // added new eventData
			{
#ifdef EPG_DEBUG
				consistencyCheck=false;
#endif
				ev_it=prevEventIt=servicemap.first.insert( prevEventIt, std::pair<const __u16, eventData*>( event_id, evt) );
				tm_it=prevTimeIt=servicemap.second.insert( prevTimeIt, std::pair<const time_t, eventData*>( TM, evt ) );
			}

#ifdef EPG_DEBUG
			if ( consistencyCheck )
			{
				if ( tm_it->second != evt || ev_it->second != evt )
					eFatal("tm_it->second != ev_it->second");
				else if ( tm_it->second->getStartTime() != tm_it->first )
					eFatal("event start_time(%d) non equal timemap key(%d)",
						tm_it->second->getStartTime(), tm_it->first );
				else if ( tm_it->first != TM )
					eFatal("timemap key(%d) non equal TM(%d)",
						tm_it->first, TM);
				else if ( ev_it->second->getEventID() != ev_it->first )
					eFatal("event_id (%d) non equal event_map key(%d)",
						ev_it->second->getEventID(), ev_it->first);
				else if ( ev_it->first != event_id )
					eFatal("eventmap key(%d) non equal event_id(%d)",
						ev_it->first, event_id );
			}
#endif
			if (FixOverlapping(servicemap, TM, duration, tm_it, service))
			{
				prevEventIt = servicemap.first.end();
				prevTimeIt = servicemap.second.end();
			}
		}
next:
#ifdef EPG_DEBUG
		if ( servicemap.first.size() != servicemap.second.size() )
		{
			FILE *f = fopen("/hdd/event_map.txt", "w+");
			int i=0;
			for (eventMap::iterator it(servicemap.first.begin())
				; it != servicemap.first.end(); ++it )
				fprintf(f, "%d(key %d) -> time %d, event_id %d, data %p\n", 
					i++, (int)it->first, (int)it->second->getStartTime(), (int)it->second->getEventID(), it->second );
			fclose(f);
			f = fopen("/hdd/time_map.txt", "w+");
			i=0;
			for (timeMap::iterator it(servicemap.second.begin())
				; it != servicemap.second.end(); ++it )
					fprintf(f, "%d(key %d) -> time %d, event_id %d, data %p\n", 
						i++, (int)it->first, (int)it->second->getStartTime(), (int)it->second->getEventID(), it->second );
			fclose(f);

			eFatal("(1)map sizes not equal :( sid %04x tsid %04x onid %04x size %d size2 %d", 
				service.sid, service.tsid, service.onid, 
				servicemap.first.size(), servicemap.second.size() );
		}
#endif
		ptr += eit_event_size;
		eit_event=(eit_event_struct*)(((__u8*)eit_event)+eit_event_size);
	}
}

void eEPGCache::flushData(const uniqueEPGKey & s)
{
	eDebug("[EPGC] flushEPG %d", (int)(bool)s);
	singleLock l(cache_lock);
	if (s)  // clear only this service
	{
		eventCache::iterator it = eventDB.find(s);
		if ( it != eventDB.end() )
		{
			eventMap &evMap = it->second.first;
			timeMap &tmMap = it->second.second;
			tmMap.clear();
			for (eventMap::iterator i = evMap.begin(); i != evMap.end(); ++i)
				delete i->second;
			evMap.clear();
			eventDB.erase(it);

			// TODO .. search corresponding channel for removed service and remove this channel from lastupdated map
#ifdef ENABLE_PRIVATE_EPG
			contentMaps::iterator it =
				content_time_tables.find(s);
			if ( it != content_time_tables.end() )
			{
				it->second.clear();
				content_time_tables.erase(it);
			}
#endif
		}
	}
	else // clear complete EPG Cache
	{
		for (eventCache::iterator it(eventDB.begin());
			it != eventDB.end(); ++it)
		{
			eventMap &evMap = it->second.first;
			timeMap &tmMap = it->second.second;
			for (eventMap::iterator i = evMap.begin(); i != evMap.end(); ++i)
				delete i->second;
			evMap.clear();
			tmMap.clear();
		}
		eventDB.clear();
#ifdef ENABLE_PRIVATE_EPG
		content_time_tables.clear();
#endif
		channelLastUpdated.clear();
		singleLock m(channel_map_lock);
		for (channelMapIterator it(m_knownChannels.begin()); it != m_knownChannels.end(); ++it)
			if (it->second->state >= 0) // before DVBChannelRunning readers do not exist
				it->second->hdsStartEPG();
	}
	eDebug("[EPGC] %i bytes for cache used", eventData::CacheSize);
}

void eEPGCache::cleanLoop()
{
	singleLock s(cache_lock);
	if (!eventDB.empty())
	{
		eDebug("[EPGC] start cleanloop");

		time_t now = ::time(0);

		for (eventCache::iterator DBIt = eventDB.begin(); DBIt != eventDB.end(); DBIt++)
		{
			bool updated = false;
			for (timeMap::iterator It = DBIt->second.second.begin(); It != DBIt->second.second.end() && It->first < now;)
			{
				if ( now > (It->first+It->second->getDuration()) )  // outdated normal entry (nvod references to)
				{
					// remove entry from eventMap
					eventMap::iterator b(DBIt->second.first.find(It->second->getEventID()));
					if ( b != DBIt->second.first.end() )
					{
						// release Heap Memory for this entry   (new ....)
//						eDebug("[EPGC] delete old event (evmap)");
						DBIt->second.first.erase(b);
					}

					// remove entry from timeMap
//					eDebug("[EPGC] release heap mem");
					delete It->second;
					DBIt->second.second.erase(It++);
//					eDebug("[EPGC] delete old event (timeMap)");
					updated = true;
				}
				else
					++It;
			}
#ifdef ENABLE_PRIVATE_EPG
			if ( updated )
			{
				contentMaps::iterator x =
					content_time_tables.find( DBIt->first );
				if ( x != content_time_tables.end() )
				{
					timeMap &tmMap = DBIt->second.second;
					for ( contentMap::iterator i = x->second.begin(); i != x->second.end(); )
					{
						for ( contentTimeMap::iterator it(i->second.begin());
							it != i->second.end(); )
						{
							if ( tmMap.find(it->second.first) == tmMap.end() )
								i->second.erase(it++);
							else
								++it;
						}
						if ( i->second.size() )
							++i;
						else
							x->second.erase(i++);
					}
				}
			}
#endif
		}
		eDebug("[EPGC] stop cleanloop");
		eDebug("[EPGC] %i bytes for cache used", eventData::CacheSize);
	}
	cleanTimer->start(CLEAN_INTERVAL,true);
}

eEPGCache::~eEPGCache()
{
	/* HDSatelit: Python import threads (IPTV, XMLTV) hold only the pointer from getInstance(). First their gate closes and
	   they wait for those entered (hdsepgpoarta.h), without import_lock: the final save, on the EPG thread, takes it too. Then
	   getInstance() returns None, not a destroyed object. */
	int ramasi = hdsepg::inchide();
	if (ramasi)
		eDebug("[EPGC] la distrugere: %d importuri inca in lucru dupa 5 s", ramasi);
	if (instance == this)
		instance = 0;
	messages.send(Message::quit);
	kill(); // waiting for thread shutdown
	// After the timed gate wait, drain writers before freeing any members.
	// Late importers take this static lock and see the closed gate first.
	singleLock writers(import_lock);
	singleLock s(cache_lock);
	for (eventCache::iterator evIt = eventDB.begin(); evIt != eventDB.end(); evIt++)
		for (eventMap::iterator It = evIt->second.first.begin(); It != evIt->second.first.end(); It++)
			delete It->second;
}

void eEPGCache::gotMessage( const Message &msg )
{
	switch (msg.type)
	{
		case Message::flush:
			flushData(msg.service);
			if (m_flushPending.load() > 0)
				--m_flushPending;
			break;
		case Message::startChannel:
		{
			singleLock s(channel_map_lock);
			channelMapIterator channel =
				m_knownChannels.find(msg.channel);
			if ( channel != m_knownChannels.end() )
				channel->second->startChannel();
			break;
		}
		case Message::leaveChannel:
		{
			singleLock s(channel_map_lock);
			channelMapIterator channel =
				m_knownChannels.find(msg.channel);
			if ( channel != m_knownChannels.end() )
				channel->second->abortEPG();
			break;
		}
		case Message::hds_satelit:
		{
			/* ESD0312A: stopped -> started DVB readers stop (abortEPG, received guide remains); started -> they start
			   again on running channels: readers exist (DVBChannelRunning) and are not reading now. Not by state, which
			   remains -1 after abortEPG */
			singleLock s(channel_map_lock);
			for (channelMapIterator it(m_knownChannels.begin()); it != m_knownChannels.end(); ++it)
			{
				if (!msg.avail)
					it->second->abortEPG();
				else if (it->second->m_NowNextReader && !it->second->isRunning)
					it->second->startEPG();
			}
			break;
		}
		case Message::quit:
			quit(0);
			break;
#ifdef ENABLE_PRIVATE_EPG
		case Message::got_private_pid:
		{
			singleLock s(channel_map_lock);
			for (channelMapIterator it(m_knownChannels.begin()); it != m_knownChannels.end(); ++it)
			{
				eDVBChannel *channel = (eDVBChannel*) it->first;
				channel_data *data = it->second;
				eDVBChannelID chid = channel->getChannelID();
				if ( chid.transport_stream_id.get() == msg.service.tsid &&
					chid.original_network_id.get() == msg.service.onid &&
					data->m_PrivatePid == -1 )
				{
					data->m_PrevVersion = -1;
					data->m_PrivatePid = msg.pid;
					data->m_PrivateService = msg.service;
					int onid = chid.original_network_id.get();
					onid |= 0x80000000;  // we use highest bit as private epg indicator
					chid.original_network_id = onid;
					updateMap::iterator It = channelLastUpdated.find( chid );
					int update = ( It != channelLastUpdated.end() ? ( UPDATE_INTERVAL - ( (::time(0)-It->second) * 1000 ) ) : ZAP_DELAY );
					if (update < ZAP_DELAY)
						update = ZAP_DELAY;
					data->startPrivateTimer->start(update, 1);
					if (update >= 60000)
						eDebug("[EPGC] next private update in %i min", update/60000);
					else if (update >= 1000)
						eDebug("[EPGC] next private update in %i sec", update/1000);
					break;
				}
			}
			break;
		}
#endif
#ifdef ENABLE_MHW_EPG
		case Message::got_mhw2_channel_pid:
		{
			singleLock s(channel_map_lock);
			for (channelMapIterator it(m_knownChannels.begin()); it != m_knownChannels.end(); ++it)
			{
				eDVBChannel *channel = (eDVBChannel*) it->first;
				channel_data *data = it->second;
				eDVBChannelID chid = channel->getChannelID();
				if ( chid.transport_stream_id.get() == msg.service.tsid &&
					chid.original_network_id.get() == msg.service.onid )
				{
					data->m_mhw2_channel_pid = msg.pid;
					eDebug("[EPGC] got mhw2 channel pid %04x", msg.pid);
					break;
				}
			}
			break;
		}
		case Message::got_mhw2_title_pid:
		{
			singleLock s(channel_map_lock);
			for (channelMapIterator it(m_knownChannels.begin()); it != m_knownChannels.end(); ++it)
			{
				eDVBChannel *channel = (eDVBChannel*) it->first;
				channel_data *data = it->second;
				eDVBChannelID chid = channel->getChannelID();
				if ( chid.transport_stream_id.get() == msg.service.tsid &&
					chid.original_network_id.get() == msg.service.onid )
				{
					data->m_mhw2_title_pid = msg.pid;
					eDebug("[EPGC] got mhw2 title pid %04x", msg.pid);
					break;
				}
			}
			break;
		}
		case Message::got_mhw2_summary_pid:
		{
			singleLock s(channel_map_lock);
			for (channelMapIterator it(m_knownChannels.begin()); it != m_knownChannels.end(); ++it)
			{
				eDVBChannel *channel = (eDVBChannel*) it->first;
				channel_data *data = it->second;
				eDVBChannelID chid = channel->getChannelID();
				if ( chid.transport_stream_id.get() == msg.service.tsid &&
					chid.original_network_id.get() == msg.service.onid )
				{
					data->m_mhw2_summary_pid = msg.pid;
					eDebug("[EPGC] got mhw2 summary pid %04x", msg.pid);
					break;
				}
			}
			break;
		}
#endif
		case Message::timeChanged:
			cleanLoop();
			break;
		case Message::save:
			save();
			break;
		case Message::load:
			/* the guide is replaced only by a file this guide can read (our byte order and ENIGMA_EPG_V7): a missing
			   file, or one copied from an image with another format, keeps the guide of now and is not deleted */
			if (hdsFisierGhidCitibil(m_filename))
			{
				flushData();
				load();
				cleanLoop();
			}
			else
				eDebug("[EPGC] load: %s missing or not a guide file this receiver reads, the guide stays", m_filename);
			break;
		default:
			eDebug("unhandled EPGCache Message!!");
			break;
	}
}

void eEPGCache::thread()
{
	hasStarted();
	m_running=1;
	errno = 0;
	if (nice(4) == -1 && errno) /* -1 is also a valid priority */
		eDebug("[EPGC] nice failed (%m)");
	load();
	cleanLoop();
	runLoop();
	save();
	m_running=0;
}

void eEPGCache::discardEvents(eventMap &evMap, timeMap &tmMap)
{
	/* events from a broken epg.dat may miss their descriptors: free them without the descriptor lookup,
	   each one once (the same event can be in both maps) */
	std::set<eventData*> events;
	for (eventMap::iterator it(evMap.begin()); it != evMap.end(); ++it)
		events.insert(it->second);
	for (timeMap::iterator it(tmMap.begin()); it != tmMap.end(); ++it)
		events.insert(it->second);
	for (std::set<eventData*>::iterator it(events.begin()); it != events.end(); ++it)
	{
		delete [] (*it)->EITdata;
		(*it)->ByteSize = 0;
		delete *it;
	}
	evMap.clear();
	tmMap.clear();
}

void eEPGCache::load()
{
	/* HDSatelit: the file is no longer deleted when it is read. Deleted, a crash, a kill or a power cut
	   lost the whole guide, and while enigma2 ran there was no epg.dat anywhere. It is renamed to <file>.citire
	   while it is read and renamed back when it was read whole, so the last guide written stays for the next
	   start; a broken one is deleted. A file that makes enigma2 crash while it is read stays out of the way (the
	   next start finds no file and the next save writes a new one), as with the old unlink. */
	char reading[sizeof(m_filename) + 16];
	snprintf(reading, sizeof(reading), "%s.citire", m_filename);
	unlink(reading); /* left by a start that crashed while reading it */
	if (rename(m_filename, reading) < 0)
		return;
	FILE *f = fopen(reading, "r");
	if (!f)
		return;

	unsigned int magic=0;
	if (!readExact(f, &magic, sizeof(int)) || magic != 0x98765432)
	{
		eDebug("[EPGC] epg file has incorrect byte order.. dont read it");
		fclose(f);
		unlink(reading);
		return;
	}
	char text1[13];
	if (!readExact(f, text1, 13) || strncmp(text1, "ENIGMA_EPG_V7", 13))
	{
		eDebug("[EPGC] don't read old epg database");
		fclose(f);
		unlink(reading);
		return;
	}

	singleLock s(cache_lock);
	int cnt=0;
	int size=0;
	bool ok = readExact(f, &size, sizeof(int)) && size >= 0;
	while (ok && size--)
	{
		uniqueEPGKey key;
		eventMap evMap;
		timeMap tmMap;
		int count=0;
		ok = readExact(f, &key, sizeof(uniqueEPGKey)) && readExact(f, &count, sizeof(int)) && count >= 0 &&
			eventDB.find(key) == eventDB.end();
		while (ok && count--)
		{
			__u8 len=0;
			__u8 type=0;
			/* the code reads the first 10 bytes of every event: a shorter one is broken */
			ok = readExact(f, &type, sizeof(__u8)) && readExact(f, &len, sizeof(__u8)) && len >= 10 && (len - 10) % 4 == 0;
			if (!ok)
				break;
			eventData *event = new eventData(0, len, type);
			event->EITdata = new __u8[len];
			if (!readExact(f, event->EITdata, len) || evMap.find(event->getEventID()) != evMap.end() ||
				tmMap.find(event->getStartTime()) != tmMap.end())
			{
				delete [] event->EITdata;
				event->ByteSize = 0;
				delete event;
				ok = false;
				break;
			}
			eventData::CacheSize+=len;
			evMap[ event->getEventID() ]=event;
			tmMap[ event->getStartTime() ]=event;
			++cnt;
		}
		if (!ok)
		{
			discardEvents(evMap, tmMap);
			break;
		}
		eventDB[key]=std::pair<eventMap,timeMap>(evMap,tmMap);
	}
	ok = ok && eventData::load(f);
	// The file contains events first, then descriptors. Links must be verified before get()/flush.
	if (ok)
	{
		std::map<__u32, int> references;
		for (eventCache::iterator service = eventDB.begin(); ok && service != eventDB.end(); ++service)
			for (eventMap::iterator item = service->second.first.begin(); ok && item != service->second.first.end(); ++item)
			{
				eventData *event = item->second;
				int bytes = 12;
				for (int pos = 10; pos + 3 < event->ByteSize; pos += 4)
				{
					__u32 crc;
					memcpy(&crc, event->EITdata + pos, sizeof(crc));
					descriptorMap::iterator descriptor = eventData::descriptors.find(crc);
					if (descriptor == eventData::descriptors.end())
					{
						ok = false;
						break;
					}
					bytes += descriptor->second.second[1] + 2;
					if (bytes > (int)sizeof(eventData::data))
					{
						ok = false;
						break;
					}
					++references[crc];
				}
			}
		for (descriptorMap::iterator descriptor = eventData::descriptors.begin(); ok && descriptor != eventData::descriptors.end(); ++descriptor)
			ok = references[descriptor->first] == descriptor->second.first;
	}
#ifdef ENABLE_PRIVATE_EPG
	if (ok)
	{
		/* an older file without this section is still valid */
		char text2[11];
		if (readExact(f, text2, 11) && !strncmp(text2, "PRIVATE_EPG", 11))
		{
			int tables=0;
			ok = readExact(f, &tables, sizeof(int)) && tables >= 0;
			while (ok && tables--)
			{
				uniqueEPGKey key;
				int contents=0;
				ok = readExact(f, &key, sizeof(uniqueEPGKey)) && readExact(f, &contents, sizeof(int)) && contents >= 0;
				if (!ok)
					break;
				eventMap &evMap=eventDB[key].first;
				while (ok && contents--)
				{
					int content_id=0;
					int entries=0;
					ok = readExact(f, &content_id, sizeof(int)) && readExact(f, &entries, sizeof(int)) && entries >= 0;
					while (ok && entries--)
					{
						time_t time1, time2;
						__u16 event_id;
						ok = readExact(f, &time1, sizeof(time_t)) && readExact(f, &time2, sizeof(time_t)) && readExact(f, &event_id, sizeof(__u16));
						if (!ok)
							break;
						content_time_tables[key][content_id][time1]=std::pair<time_t, __u16>(time2, event_id);
						eventMap::iterator it = evMap.find(event_id);
						if (it != evMap.end())
							it->second->type = PRIVATE;
					}
				}
			}
		}
	}
#endif // ENABLE_PRIVATE_EPG
	if (ok)
	{
		// Descriptor storage follows the events in epg.dat. Restore the actual import reservation now.
		for (eventCache::iterator service = eventDB.begin(); service != eventDB.end(); ++service)
			for (eventMap::iterator item = service->second.first.begin(); item != service->second.first.end(); ++item)
			{
				eventData *event = item->second;
				if (event->ImportedCost & eventData::EXTERN_COST)
				{
					const eit_event_struct *eit = event->get();
					unsigned short cost = EIT_LOOP_SIZE + HILO(eit->descriptors_loop_length) + EXTERN_COST_NOD;
					eventData::ExternBytes += cost - (event->ImportedCost & ~eventData::EXTERN_COST);
					event->ImportedCost = cost | eventData::EXTERN_COST;
				}
				else if (event->ImportedCost)
				{
					const eit_event_struct *eit = event->get();
					unsigned short cost = EIT_LOOP_SIZE + HILO(eit->descriptors_loop_length) + 768;
					eventData::ImportedBytes += cost - event->ImportedCost;
					event->ImportedCost = cost;
				}
			}
		eDebug("[EPGC] %d events read from %s", cnt, m_filename);
	}
	else
	{
		/* load runs before any EIT data arrives: everything in the cache came from this file */
		eDebug("[EPGC] %s is truncated or broken, ignoring it", m_filename);
		for (eventCache::iterator it(eventDB.begin()); it != eventDB.end(); ++it)
			discardEvents(it->second.first, it->second.second);
		eventDB.clear();
#ifdef ENABLE_PRIVATE_EPG
		content_time_tables.clear();
#endif
		for (descriptorMap::iterator it(eventData::descriptors.begin()); it != eventData::descriptors.end(); ++it)
			delete [] it->second.second;
		eventData::descriptors.clear();
		eventData::CacheSize = 0;
	}
	fclose(f);
	if (!ok)
		unlink(reading);
	else if (rename(reading, m_filename) < 0)
		eDebug("[EPGC] couldn't put %s back (%m)", m_filename);
}

void eEPGCache::save()
{
	/* HDSatelit: written to <file>.nou and renamed over the file only when it is whole and on the disk
	   (fsync of the file and of its directory): a crash, a kill or a power cut while it is written keeps the
	   previous file. Before, the file itself was emptied and written, with "UNFINISHED_V7" in its header until the
	   end. Called at the end of the thread (as before) and on Message::save (requestSave). */
	if (!strlen(m_filename))
		return;
	char tmpname[sizeof(m_filename) + 16];
	snprintf(tmpname, sizeof(tmpname), "%s.nou", m_filename);
	/* create empty file */
	FILE *f = fopen(tmpname, "w");

	if (!f)
	{
		eDebug("[EPGC] couldn't save epg data to '%s'(%m)", tmpname);
		return;
	}

	char *buf = realpath(tmpname, NULL);
	if (!buf)
	{
		eDebug("[EPGC] realpath to '%s' failed in save (%m)", tmpname);
		fclose(f);
		unlink(tmpname);
		return;
	}

	eDebug("[EPGC] store epg to realpath '%s'", buf);

	struct statfs s;
	off_t tmp;
	if (statfs(buf, &s) < 0) {
		eDebug("[EPGC] statfs '%s' failed in save (%m)", buf);
		free(buf);
		fclose(f);
		unlink(tmpname);
		return;
	}

	// check for enough free space on storage
	tmp=s.f_bfree;
	tmp*=s.f_bsize;
	if ( tmp < (eventData::CacheSize*12)/10 ) // 20% overhead
	{
		eDebug("[EPGC] not enough free space at path '%s' %lld bytes availd but %d needed", buf, (long long)tmp, (eventData::CacheSize*12)/10);
		free(buf);
		fclose(f);
		unlink(tmpname);
		return;
	}
	/* buf is printed above, so it is freed only after the last use */
	free(buf);

	/* HDSatelit: what writes to cache outside this thread are only importers, and they wait here (without GIL). UI thread
	   only reads, so cache_lock is not taken: a slow disk does not end up delaying channel switching. */
	{
	singleLock writers(import_lock);
	int cnt=0;
	unsigned int magic = 0x98765432;
	fwrite( &magic, sizeof(int), 1, f);
	const char *text = "UNFINISHED_V7";
	fwrite( text, 13, 1, f );
	int size = eventDB.size();
	fwrite( &size, sizeof(int), 1, f );
	for (eventCache::iterator service_it(eventDB.begin()); service_it != eventDB.end(); ++service_it)
	{
		timeMap &timemap = service_it->second.second;
		fwrite( &service_it->first, sizeof(uniqueEPGKey), 1, f);
		size = timemap.size();
		fwrite( &size, sizeof(int), 1, f);
		for (timeMap::iterator time_it(timemap.begin()); time_it != timemap.end(); ++time_it)
		{
			__u8 len = time_it->second->ByteSize;
			fwrite( &time_it->second->type, sizeof(__u8), 1, f );
			fwrite( &len, sizeof(__u8), 1, f);
			fwrite( time_it->second->EITdata, len, 1, f);
			++cnt;
		}
	}
	eDebug("[EPGC] %d events written to %s", cnt, m_filename);
	eventData::save(f);
#ifdef ENABLE_PRIVATE_EPG
	const char* text3 = "PRIVATE_EPG";
	fwrite( text3, 11, 1, f );
	size = content_time_tables.size();
	fwrite( &size, sizeof(int), 1, f);
	for (contentMaps::iterator a = content_time_tables.begin(); a != content_time_tables.end(); ++a)
	{
		contentMap &content_time_table = a->second;
		fwrite( &a->first, sizeof(uniqueEPGKey), 1, f);
		int size = content_time_table.size();
		fwrite( &size, sizeof(int), 1, f);
		for (contentMap::iterator i = content_time_table.begin(); i != content_time_table.end(); ++i )
		{
			int size = i->second.size();
			fwrite( &i->first, sizeof(int), 1, f);
			fwrite( &size, sizeof(int), 1, f);
			for ( contentTimeMap::iterator it(i->second.begin());
				it != i->second.end(); ++it )
			{
				fwrite( &it->first, sizeof(time_t), 1, f);
				fwrite( &it->second.first, sizeof(time_t), 1, f);
				fwrite( &it->second.second, sizeof(__u16), 1, f);
			}
		}
	}
#endif
	if (m_externAcceptate || m_externColiziuni || m_externPlafon)
		eDebug("[EPGC] import extern de la pornire: %d primite (inclusiv reimporturi), %d la coliziune, %d peste plafon; in ghid extern %d evenimente, %d octeti rezervati; XMLTV intern %d evenimente",
			m_externAcceptate, m_externColiziuni, m_externPlafon, eventData::ExternCount, eventData::ExternBytes, eventData::ImportedCount);
	}
	// write version string after binary data
	// has been written to disk.
	fsync(fileno(f));
	fseek(f, sizeof(int), SEEK_SET);
	fwrite("ENIGMA_EPG_V7", 13, 1, f);
	bool whole = fflush(f) == 0 && !ferror(f) && fsync(fileno(f)) == 0;
	if (fclose(f) != 0)
		whole = false;
	if (!whole || rename(tmpname, m_filename) < 0)
	{
		eDebug("[EPGC] couldn't write %s whole, the previous file stays (%m)", m_filename);
		unlink(tmpname);
		return;
	}
	/* the rename on the disk too: fsync of the directory */
	std::string dir(m_filename);
	size_t slash = dir.rfind('/');
	dir = slash == std::string::npos ? std::string(".") : (slash ? dir.substr(0, slash) : std::string("/"));
	int fd = open(dir.c_str(), O_RDONLY);
	if (fd >= 0)
	{
		fsync(fd);
		close(fd);
	}
	eDebug("[EPGC] %s written whole", m_filename);
}

eEPGCache::channel_data::channel_data(eEPGCache *ml)
	:cache(ml)
	,abortTimer(eTimer::create(ml)), zapTimer(eTimer::create(ml)), state(-2)
	,isRunning(0), haveData(0)
#ifdef ENABLE_PRIVATE_EPG
	,startPrivateTimer(eTimer::create(ml))
#endif
#ifdef ENABLE_MHW_EPG
	,m_MHWTimeoutTimer(eTimer::create(ml))
#endif
{
#ifdef ENABLE_MHW_EPG
	CONNECT(m_MHWTimeoutTimer->timeout, eEPGCache::channel_data::MHWTimeout);
#endif
	CONNECT(zapTimer->timeout, eEPGCache::channel_data::hdsStartEPG);
	CONNECT(abortTimer->timeout, eEPGCache::channel_data::abortNonAvail);
#ifdef ENABLE_PRIVATE_EPG
	CONNECT(startPrivateTimer->timeout, eEPGCache::channel_data::startPrivateReader);
#endif
	pthread_mutex_init(&channel_active, 0);
}

bool eEPGCache::channel_data::finishEPG()
{
	if (!isRunning)  // epg ready
	{
		eDebug("[EPGC] stop caching events(%lld)", static_cast<long long>(::time(0)));
		zapTimer->start(UPDATE_INTERVAL, 1);
		eDebug("[EPGC] next update in %i min", UPDATE_INTERVAL / 60000);
		for (unsigned int i=0; i < sizeof(seenSections)/sizeof(tidMap); ++i)
		{
			seenSections[i].clear();
			calcedSections[i].clear();
		}
		singleLock l(cache->cache_lock);
		cache->channelLastUpdated[channel->getChannelID()] = ::time(0);
#ifdef ENABLE_MHW_EPG
		cleanup();
#endif
		return true;
	}
	return false;
}

std::atomic<bool> eEPGCache::m_hds_epg_satelit(true);

void eEPGCache::hdsEpgSatelit(bool da)
{
	if (m_hds_epg_satelit.exchange(da) == da)
		return;
	eDebug("[EPGC] EPG din satelit %s", da ? "pornit" : "oprit");
	messages.send(Message(Message::hds_satelit, da));
}

/* ESD0312A: DVB reader startup passes through here (zap clock, guide clearing); startEPG remains body-to-body with
   the previous DVB stream (test_compat_epg_071). With satellite EPG stopped no DVB section is read; received and
   imported guide remain. */
void eEPGCache::channel_data::hdsStartEPG()
{
	if (!eEPGCache::hdsEpgSatelitPornit())
	{
		eDebug("[EPGC] EPG din satelit oprit: cititoarele DVB nu pornesc");
		return;
	}
	startEPG();
}

void eEPGCache::channel_data::startEPG()
{
	eDebug("[EPGC] start caching events(%lld)", static_cast<long long>(::time(0)));
	state=0;
	haveData=0;
	for (unsigned int i=0; i < sizeof(seenSections)/sizeof(tidMap); ++i)
	{
		seenSections[i].clear();
		calcedSections[i].clear();
	}

	eDVBSectionFilterMask mask;
	memset(&mask, 0, sizeof(mask));

#ifdef ENABLE_MHW_EPG
	mask.pid = 0xD3;
	mask.data[0] = 0x91;
	mask.mask[0] = 0xFF;
	m_MHWReader->connectRead(sigc::mem_fun(*this, &eEPGCache::channel_data::readMHWData), m_MHWConn);
	m_MHWReader->start(mask);
	isRunning |= MHW;
	memcpy(&m_MHWFilterMask, &mask, sizeof(eDVBSectionFilterMask));

	mask.pid = m_mhw2_channel_pid;
	mask.data[0] = 0xC8;
	mask.mask[0] = 0xFF;
	mask.data[1] = 0;
	mask.mask[1] = 0xFF;
	m_MHWReader2->connectRead(sigc::mem_fun(*this, &eEPGCache::channel_data::readMHWData2), m_MHWConn2);
	m_MHWReader2->start(mask);
	isRunning |= MHW;
	memcpy(&m_MHWFilterMask2, &mask, sizeof(eDVBSectionFilterMask));
	mask.data[1] = 0;
	mask.mask[1] = 0;
	m_MHWTimeoutet=false;
#endif

	mask.pid = 0x12;
	mask.flags = eDVBSectionFilterMask::rfCRC;

	mask.data[0] = 0x4E;
	mask.mask[0] = 0xFE;
	m_NowNextReader->connectRead(sigc::mem_fun(*this, &eEPGCache::channel_data::readData), m_NowNextConn);
	m_NowNextReader->start(mask);
	isRunning |= NOWNEXT;

	mask.data[0] = 0x50;
	mask.mask[0] = 0xF0;
	m_ScheduleReader->connectRead(sigc::mem_fun(*this, &eEPGCache::channel_data::readData), m_ScheduleConn);
	m_ScheduleReader->start(mask);
	isRunning |= SCHEDULE;

	mask.data[0] = 0x60;
	m_ScheduleOtherReader->connectRead(sigc::mem_fun(*this, &eEPGCache::channel_data::readData), m_ScheduleOtherConn);
	m_ScheduleOtherReader->start(mask);
	isRunning |= SCHEDULE_OTHER;

	mask.pid = 0x39;

	mask.data[0] = 0x40;
	mask.mask[0] = 0x40;
	m_ViasatReader->connectRead(sigc::mem_fun(*this, &eEPGCache::channel_data::readDataViasat), m_ViasatConn);
	m_ViasatReader->start(mask);
	isRunning |= VIASAT;

	abortTimer->start(7000,true);
}

void eEPGCache::channel_data::abortNonAvail()
{
	if (!state)
	{
		if ( !(haveData&NOWNEXT) && (isRunning&NOWNEXT) )
		{
			eDebug("[EPGC] abort non avail nownext reading");
			isRunning &= ~NOWNEXT;
			m_NowNextReader->stop();
			m_NowNextConn=0;
		}
		if ( !(haveData&SCHEDULE) && (isRunning&SCHEDULE) )
		{
			eDebug("[EPGC] abort non avail schedule reading");
			isRunning &= ~SCHEDULE;
			m_ScheduleReader->stop();
			m_ScheduleConn=0;
		}
		if ( !(haveData&SCHEDULE_OTHER) && (isRunning&SCHEDULE_OTHER) )
		{
			eDebug("[EPGC] abort non avail schedule other reading");
			isRunning &= ~SCHEDULE_OTHER;
			m_ScheduleOtherReader->stop();
			m_ScheduleOtherConn=0;
		}
		if ( !(haveData&VIASAT) && (isRunning&VIASAT) )
		{
			eDebug("[EPGC] abort non avail viasat reading");
			isRunning &= ~VIASAT;
			m_ViasatReader->stop();
			m_ViasatConn=0;
		}
#ifdef ENABLE_MHW_EPG
		if ( !(haveData&MHW) && (isRunning&MHW) )
		{
			eDebug("[EPGC] abort non avail mhw reading");
			isRunning &= ~MHW;
			m_MHWReader->stop();
			m_MHWConn=0;
			m_MHWReader2->stop();
			m_MHWConn2=0;
		}
#endif
		if ( isRunning & VIASAT )
			abortTimer->start(300000, true);
		else if ( isRunning )
			abortTimer->start(90000, true);
		else
		{
			++state;
			for (unsigned int i=0; i < sizeof(seenSections)/sizeof(tidMap); ++i)
			{
				seenSections[i].clear();
				calcedSections[i].clear();
			}
		}
	}
	++state;
}

void eEPGCache::channel_data::startChannel()
{
	pthread_mutex_lock(&channel_active);
	updateMap::iterator It = cache->channelLastUpdated.find( channel->getChannelID() );

	int update = ( It != cache->channelLastUpdated.end() ? ( UPDATE_INTERVAL - ( (::time(0)-It->second) * 1000 ) ) : ZAP_DELAY );

	if (update < ZAP_DELAY)
		update = ZAP_DELAY;

	zapTimer->start(update, 1);
	if (update >= 60000)
		eDebug("[EPGC] next update in %i min", update/60000);
	else if (update >= 1000)
		eDebug("[EPGC] next update in %i sec", update/1000);
}

void eEPGCache::channel_data::abortEPG()
{
	for (unsigned int i=0; i < sizeof(seenSections)/sizeof(tidMap); ++i)
	{
		seenSections[i].clear();
		calcedSections[i].clear();
	}
	abortTimer->stop();
	zapTimer->stop();
	if (isRunning)
	{
		eDebug("[EPGC] abort caching events !!");
		if (isRunning & SCHEDULE)
		{
			isRunning &= ~SCHEDULE;
			m_ScheduleReader->stop();
			m_ScheduleConn=0;
		}
		if (isRunning & NOWNEXT)
		{
			isRunning &= ~NOWNEXT;
			m_NowNextReader->stop();
			m_NowNextConn=0;
		}
		if (isRunning & SCHEDULE_OTHER)
		{
			isRunning &= ~SCHEDULE_OTHER;
			m_ScheduleOtherReader->stop();
			m_ScheduleOtherConn=0;
		}
		if (isRunning & VIASAT)
		{
			isRunning &= ~VIASAT;
			m_ViasatReader->stop();
			m_ViasatConn=0;
		}
#ifdef ENABLE_MHW_EPG
		if (isRunning & MHW)
		{
			isRunning &= ~MHW;
			m_MHWReader->stop();
			m_MHWConn=0;
			m_MHWReader2->stop();
			m_MHWConn2=0;
		}
#endif
	}
#ifdef ENABLE_PRIVATE_EPG
	if (m_PrivateReader)
		m_PrivateReader->stop();
	if (m_PrivateConn)
		m_PrivateConn=0;
#endif
	pthread_mutex_unlock(&channel_active);
}


void eEPGCache::channel_data::readDataViasat( const __u8 *data)
{
	__u8 *d=0;
	memcpy(&d, &data, sizeof(__u8*));
	d[0] |= 0x80;
	readData(data);
}

void eEPGCache::channel_data::readData( const __u8 *data)
{
	int source;
	int map;
	iDVBSectionReader *reader=NULL;
	switch(data[0])
	{
		case 0x4E ... 0x4F:
			reader=m_NowNextReader;
			source=NOWNEXT;
			map=0;
			break;
		case 0x50 ... 0x5F:
			reader=m_ScheduleReader;
			source=SCHEDULE;
			map=1;
			break;
		case 0x60 ... 0x6F:
			reader=m_ScheduleOtherReader;
			source=SCHEDULE_OTHER;
			map=2;
			break;
		case 0xD0 ... 0xDF:
		case 0xE0 ... 0xEF:
			reader=m_ViasatReader;
			source=VIASAT;
			map=3;
			break;
		default:
			eDebug("[EPGC] unknown table_id !!!");
			return;
	}
	tidMap &seenSections = this->seenSections[map];
	tidMap &calcedSections = this->calcedSections[map];
	if ( (state == 1 && calcedSections == seenSections) || state > 1 )
	{
		eDebugNoNewLine("[EPGC] ");
		switch (source)
		{
			case NOWNEXT:
				m_NowNextConn=0;
				eDebugNoNewLine("nownext");
				break;
			case SCHEDULE:
				m_ScheduleConn=0;
				eDebugNoNewLine("schedule");
				break;
			case SCHEDULE_OTHER:
				m_ScheduleOtherConn=0;
				eDebugNoNewLine("schedule other");
				break;
			case VIASAT:
				m_ViasatConn=0;
				eDebugNoNewLine("viasat");
				break;
			default: eDebugNoNewLine("unknown");break;
		}
		eDebug(" finished(%lld)", static_cast<long long>(::time(0)));
		if ( reader )
			reader->stop();
		isRunning &= ~source;
		if (!isRunning)
			finishEPG();
	}
	else
	{
		eit_t *eit = (eit_t*) data;
		__u32 sectionNo = data[0] << 24;
		sectionNo |= data[3] << 16;
		sectionNo |= data[4] << 8;
		sectionNo |= eit->section_number;

		tidMap::iterator it =
			seenSections.find(sectionNo);

		if ( it == seenSections.end() )
		{
			seenSections.insert(sectionNo);
			calcedSections.insert(sectionNo);
			__u32 tmpval = sectionNo & 0xFFFFFF00;
			__u8 incr = source == NOWNEXT ? 1 : 8;
			for ( int i = 0; i <= eit->last_section_number; i+=incr )
			{
				if ( i == eit->section_number )
				{
					for (int x=i; x <= eit->segment_last_section_number; ++x)
						calcedSections.insert(tmpval|(x&0xFF));
				}
				else
					calcedSections.insert(tmpval|(i&0xFF));
			}
			cache->sectionRead(data, source, this);
		}
	}
}

RESULT eEPGCache::lookupEventTime(const eServiceReference &service, time_t t, const eventData *&result, int direction)
// if t == -1 we search the current event...
{
	singleLock s(cache_lock);
	uniqueEPGKey key(handleGroup(service));

	// check if EPG for this service is ready...
	eventCache::iterator It = eventDB.find( key );
	if ( It != eventDB.end() && !It->second.first.empty() ) // entrys cached ?
	{
		if (t==-1)
			t = ::time(0);
		// IPTV players read the same imported events, with the same DVB collision guard.
		if (uniqueEPGKey::isStream(service.type))
		{
			// An imported schedule can contain a single current event, or begin after the query.
			// Never decrement begin(); an ongoing last event remains usable when lower_bound is end().
			timeMap &times = It->second.second;
			timeMap::iterator item = direction < 0 ? times.lower_bound(t) : times.upper_bound(t);
			if (direction <= 0)
			{
				if (item == times.begin())
					return -1;
				--item;
				if (!direction && t >= item->first + item->second->getDuration())
					return -1;
			}
			if (item == times.end())
				return -1;
			if (!item->second->imported())
				return -1; // do not expose DVB data on a colliding stream reference
			result = item->second;
			return 0;
		}
		timeMap::iterator i = direction <= 0 ? It->second.second.lower_bound(t) :  // find > or equal
			It->second.second.upper_bound(t); // just >
		if ( i != It->second.second.end() )
		{
			if ( direction < 0 || (direction == 0 && i->first > t) )
			{
				// Before the first program there is no previous element.
				if (i == It->second.second.begin())
					return -1;
				timeMap::iterator x = i;
				--x;
				if ( x != It->second.second.end() )
				{
					time_t start_time = x->first;
					if (direction >= 0)
					{
						if (t < start_time)
							return -1;
						if (t > (start_time+x->second->getDuration()))
							return -1;
					}
					i = x;
				}
				else
					return -1;
			}
			result = i->second;
			return 0;
		}
	}
	return -1;
}

RESULT eEPGCache::lookupEventTime(const eServiceReference &service, time_t t, const eit_event_struct *&result, int direction)
{
	singleLock s(cache_lock);
	const eventData *data=0;
	RESULT ret = lookupEventTime(service, t, data, direction);
	if ( !ret && data )
		result = data->get();
	return ret;
}

RESULT eEPGCache::lookupEventTime(const eServiceReference &service, time_t t, Event *& result, int direction)
{
	singleLock s(cache_lock);
	const eventData *data=0;
	RESULT ret = lookupEventTime(service, t, data, direction);
	if ( !ret && data )
		result = new Event((uint8_t*)data->get());
	return ret;
}

RESULT eEPGCache::lookupEventTime(const eServiceReference &service, time_t t, ePtr<eServiceEvent> &result, int direction)
{
	singleLock s(cache_lock);
	const eventData *data=0;
	RESULT ret = lookupEventTime(service, t, data, direction);
	if ( !ret && data )
	{
		Event ev((uint8_t*)data->get());
		result = new eServiceEvent();
		const eServiceReferenceDVB &ref = (const eServiceReferenceDVB&)service;
		ret = result->parseFrom(&ev, (ref.getTransportStreamID().get()<<16)|ref.getOriginalNetworkID().get());
	}
	return ret;
}

RESULT eEPGCache::lookupEventId(const eServiceReference &service, int event_id, const eventData *&result )
{
	singleLock s(cache_lock);
	uniqueEPGKey key(handleGroup(service));

	eventCache::iterator It = eventDB.find( key );
	if ( It != eventDB.end() && !It->second.first.empty() ) // entrys cached?
	{
		eventMap::iterator i( It->second.first.find( event_id ));
		if ( i != It->second.first.end() )
		{
			if (uniqueEPGKey::isStream(service.type) && !i->second->imported())
				return -1;
			result = i->second;
			return 0;
		}
		else
		{
			result = 0;
			eDebug("[EPGC] event %04x not found in epgcache", event_id);
		}
	}
	return -1;
}

RESULT eEPGCache::lookupEventId(const eServiceReference &service, int event_id, const eit_event_struct *&result)
{
	singleLock s(cache_lock);
	const eventData *data=0;
	RESULT ret = lookupEventId(service, event_id, data);
	if ( !ret && data )
		result = data->get();
	return ret;
}

RESULT eEPGCache::lookupEventId(const eServiceReference &service, int event_id, Event *& result)
{
	singleLock s(cache_lock);
	const eventData *data=0;
	RESULT ret = lookupEventId(service, event_id, data);
	if ( !ret && data )
		result = new Event((uint8_t*)data->get());
	return ret;
}

RESULT eEPGCache::lookupEventId(const eServiceReference &service, int event_id, ePtr<eServiceEvent> &result)
{
	singleLock s(cache_lock);
	const eventData *data=0;
	RESULT ret = lookupEventId(service, event_id, data);
	if ( !ret && data )
	{
		Event ev((uint8_t*)data->get());
		result = new eServiceEvent();
		const eServiceReferenceDVB &ref = (const eServiceReferenceDVB&)service;
		ret = result->parseFrom(&ev, (ref.getTransportStreamID().get()<<16)|ref.getOriginalNetworkID().get());
	}
	return ret;
}

RESULT eEPGCache::startTimeQuery(const eServiceReference &service, time_t begin, int minutes)
{
	singleLock s(cache_lock);
	const eServiceReferenceDVB &ref = (const eServiceReferenceDVB&)handleGroup(service);
	if (begin == -1)
		begin = ::time(0);
	eventCache::iterator It = eventDB.find(ref);
	if ( It != eventDB.end() && It->second.second.size() )
	{
		m_timemap_cursor = It->second.second.lower_bound(begin);
		if (uniqueEPGKey::isStream(ref.type))
		{
			for (eventMap::const_iterator item = It->second.first.begin(); item != It->second.first.end(); ++item)
				if (!item->second->imported())
					return -1;
			if (m_timemap_cursor != It->second.second.begin() &&
				(m_timemap_cursor == It->second.second.end() || m_timemap_cursor->first != begin))
			{
				timeMap::iterator previous = m_timemap_cursor;
				--previous;
				if (begin < previous->first + previous->second->getDuration())
					m_timemap_cursor = previous;
			}
		}
		else if ( m_timemap_cursor != It->second.second.end() )
		{
			if (m_timemap_cursor != It->second.second.begin() && m_timemap_cursor->first != begin)
			{
				timeMap::iterator x = m_timemap_cursor;
				--x;
				if ( x != It->second.second.end() )
				{
					time_t start_time = x->first;
					if ( begin > start_time && begin < (start_time+x->second->getDuration()))
						m_timemap_cursor = x;
				}
			}
		}

		if (minutes != -1)
			m_timemap_end = It->second.second.lower_bound(begin+minutes*60);
		else
			m_timemap_end = It->second.second.end();

		currentQueryTsidOnid = (ref.getTransportStreamID().get()<<16) | ref.getOriginalNetworkID().get();
		return m_timemap_cursor == m_timemap_end ? -1 : 0;
	}
	return -1;
}

RESULT eEPGCache::getNextTimeEntry(const eventData *& result)
{
	if ( m_timemap_cursor != m_timemap_end )
	{
		result = m_timemap_cursor++->second;
		return 0;
	}
	return -1;
}

RESULT eEPGCache::getNextTimeEntry(const eit_event_struct *&result)
{
	if ( m_timemap_cursor != m_timemap_end )
	{
		result = m_timemap_cursor++->second->get();
		return 0;
	}
	return -1;
}

RESULT eEPGCache::getNextTimeEntry(Event *&result)
{
	if ( m_timemap_cursor != m_timemap_end )
	{
		result = new Event((uint8_t*)m_timemap_cursor++->second->get());
		return 0;
	}
	return -1;
}

RESULT eEPGCache::getNextTimeEntry(ePtr<eServiceEvent> &result)
{
	if ( m_timemap_cursor != m_timemap_end )
	{
		Event ev((uint8_t*)m_timemap_cursor++->second->get());
		result = new eServiceEvent();
		return result->parseFrom(&ev, currentQueryTsidOnid);
	}
	return -1;
}

void fillTuple(ePyObject tuple, const char *argstring, int argcount, ePyObject service, eServiceEvent *ptr, ePyObject nowTime, ePyObject service_name )
{
	ePyObject tmp;
	int spos=0, tpos=0;
	char c;
	while(spos < argcount)
	{
		bool inc_refcount=false;
		switch((c=argstring[spos++]))
		{
			case '0': // PyLong 0
				tmp = PyLong_FromLong(0);
				break;
			case 'I': // Event Id
				tmp = ptr ? PyLong_FromLong(ptr->getEventId()) : ePyObject();
				break;
			case 'B': // Event Begin Time
				tmp = ptr ? PyLong_FromLong(ptr->getBeginTime()) : ePyObject();
				break;
			case 'D': // Event Duration
				tmp = ptr ? PyLong_FromLong(ptr->getDuration()) : ePyObject();
				break;
			case 'T': // Event Title
				tmp = ptr ? PyUnicode_FromString(ptr->getEventName().c_str()) : ePyObject();
				break;
			case 'S': // Event Short Description
				tmp = ptr ? PyUnicode_FromString(ptr->getShortDescription().c_str()) : ePyObject();
				break;
			case 'E': // Event Extended Description
				tmp = ptr ? PyUnicode_FromString(ptr->getExtendedDescription().c_str()) : ePyObject();
				break;
			case 'C': // Current Time
				tmp = nowTime;
				inc_refcount = true;
				break;
			case 'R': // service reference string
				tmp = service;
				inc_refcount = true;
				break;
			case 'n': // short service name
			case 'N': // service name
				tmp = service_name;
				inc_refcount = true;
				break;
			case 'X':
				++argcount;
				continue;
			default:  // ignore unknown
				tmp = ePyObject();
				eDebug("fillTuple unknown '%c'... insert 'None' in result", c);
		}
		if (!tmp)
		{
			tmp = Py_None;
			inc_refcount = true;
		}
		if (inc_refcount)
			Py_INCREF(tmp);
		PyTuple_SET_ITEM(tuple, tpos++, tmp);
	}
}

int handleEvent(eServiceEvent *ptr, ePyObject dest_list, const char* argstring, int argcount, ePyObject service, ePyObject nowTime, ePyObject service_name, ePyObject convertFunc, ePyObject convertFuncArgs)
{
	if (convertFunc)
	{
		fillTuple(convertFuncArgs, argstring, argcount, service, ptr, nowTime, service_name);
		ePyObject result = PyObject_CallObject(convertFunc, convertFuncArgs);
		if (!result)
		{
			if (service_name)
				Py_DECREF(service_name);
			if (nowTime)
				Py_DECREF(nowTime);
			Py_DECREF(convertFuncArgs);
			Py_DECREF(dest_list);
			PyErr_SetString(PyExc_Exception,
				"error in convertFunc execute");
			eDebug("error in convertFunc execute");
			return -1;
		}
		PyList_Append(dest_list, result);
		Py_DECREF(result);
	}
	else
	{
		ePyObject tuple = PyTuple_New(argcount);
		fillTuple(tuple, argstring, argcount, service, ptr, nowTime, service_name);
		PyList_Append(dest_list, tuple);
		Py_DECREF(tuple);
	}
	return 0;
}

// here we get a python list
// the first entry in the list is a python string to specify the format of the returned tuples (in a list)
//   0 = PyLong(0)
//   I = Event Id
//   B = Event Begin Time
//   D = Event Duration
//   T = Event Title
//   S = Event Short Description
//   E = Event Extended Description
//   C = Current Time
//   R = Service Reference
//   N = Service Name
//   n = Short Service Name
//   X = Return a minimum of one tuple per service in the result list... even when no event was found.
//       The returned tuple is filled with all available infos... non avail is filled as None
//       The position and existence of 'X' in the format string has no influence on the result tuple... its completely ignored..
// then for each service follows a tuple
//   first tuple entry is the servicereference (as string... use the ref.toString() function)
//   the second is the type of query
//     2 = event_id
//    -1 = event before given start_time
//     0 = event intersects given start_time
//    +1 = event after given start_time
//   the third
//      when type is eventid it is the event_id
//      when type is time then it is the start_time ( -1 for now_time )
//   the fourth is the end_time .. ( optional .. for query all events in time range)

/* service name for the 'N' (full, without the short-name markers) and 'n' (short) fields; a new reference, or a null
   object when the service has no information (the caller then puts "<n/a>") */
static ePyObject lookupServiceName(const eServiceReference &ref, int mode)
{
	ePyObject service_name;
	ePtr<iStaticServiceInformation> sptr;
	eServiceCenterPtr service_center;
	eServiceCenter::getPrivInstance(service_center);
	if (service_center)
	{
		service_center->info(ref, sptr);
		if (sptr)
		{
			std::string name;
			sptr->getName(ref, name);

			if (mode == 1)
			{
				size_t pos;
				// filter short name brakets
				while((pos = name.find("\xc2\x86")) != std::string::npos)
					name.erase(pos,2);
				while((pos = name.find("\xc2\x87")) != std::string::npos)
					name.erase(pos,2);
			}
			else
				name = buildShortName(name);

			if (name.length())
				service_name = PyUnicode_FromString(name.c_str());
		}
	}
	return service_name;
}

PyObject *eEPGCache::lookupEvent(ePyObject list, ePyObject convertFunc)
{
	ePyObject convertFuncArgs;
	int argcount=0;
	const char *argstring=NULL;
	if (!PyList_Check(list))
	{
		PyErr_SetString(PyExc_Exception,
			"type error");
		eDebug("no list");
		return NULL;
	}
	int listIt=0;
	int listSize=PyList_Size(list);
	if (!listSize)
	{
		PyErr_SetString(PyExc_Exception,
			"not params given");
		eDebug("not params given");
		return NULL;
	}
	else 
	{
		ePyObject argv=PyList_GET_ITEM(list, 0); // borrowed reference!
		if (PyUnicode_Check(argv))
		{
			argstring = PyUnicode_AsUTF8(argv);
			if (!argstring)  // a str that cannot be encoded as UTF-8 (surrogates): the Python error is already set
			{
				eDebug("[eEPGCache] lookupEvent: the format string is not usable as UTF-8");
				return NULL;
			}
			++listIt;
		}
		else
			argstring = "I"; // just event id as default
		argcount = strlen(argstring);
//		eDebug("have %d args('%s')", argcount, argstring);
	}

	bool forceReturnOne = strchr(argstring, 'X') ? true : false;
	if (forceReturnOne)
		--argcount;

	if (convertFunc)
	{
		if (!PyCallable_Check(convertFunc))
		{
			PyErr_SetString(PyExc_Exception,
				"convertFunc must be callable");
			eDebug("convertFunc is not callable");
			return NULL;
		}
		convertFuncArgs = PyTuple_New(argcount);
	}

	ePyObject nowTime = strchr(argstring, 'C') ?
		PyLong_FromLong(::time(0)) :
		ePyObject();

	int must_get_service_name = strchr(argstring, 'N') ? 1 : strchr(argstring, 'n') ? 2 : 0;

	// create dest list
	ePyObject dest_list=PyList_New(0);
	while(listSize > listIt)
	{
		ePyObject item=PyList_GET_ITEM(list, listIt++); // borrowed reference!
		if (PyTuple_Check(item))
		{
			bool service_changed=false;
			int type=0;
			long event_id=-1;
			time_t stime=-1;
			int minutes=0;
			int tupleSize=PyTuple_Size(item);
			int tupleIt=0;
			ePyObject service;
			while(tupleSize > tupleIt)  // parse query args
			{
				ePyObject entry=PyTuple_GET_ITEM(item, tupleIt); // borrowed reference!
				switch(tupleIt++)
				{
					case 0:
					{
						if (!PyUnicode_Check(entry))
						{
							eDebug("tuple entry 0 is no a string");
							goto skip_entry;
						}
						service = entry;
						break;
					}
					case 1:
						type=PyLong_AsLong(entry);
						if (type < -1 || type > 2)
						{
							eDebug("unknown type %d", type);
							goto skip_entry;
						}
						break;
					case 2:
						event_id=stime=PyLong_AsLong(entry);
						break;
					case 3:
						minutes=PyLong_AsLong(entry);
						break;
					default:
						eDebug("unneeded extra argument");
						break;
				}
			}

			if (minutes && stime == -1)
				stime = ::time(0);

			const char *servicestr = PyUnicode_AsUTF8(service);
			if (!servicestr)  // no strings with surrogates here; leave no Python error set
			{
				PyErr_Clear();
				eDebug("service reference for epg query is not usable as UTF-8");
				continue;
			}
			eServiceReference ref(handleGroup(eServiceReference(servicestr)));
			if (ref.type != eServiceReference::idDVB && !uniqueEPGKey::isStream(ref.type))
			{
				/* An unsupported stream type has no guide in this cache. With 'X' (one result per query) it still
				   gets its empty row, like every DVB service without an event: callers that ask for a whole bouquet
				   pair the results with the services by position */
				if (forceReturnOne)
				{
					ePyObject service_name;
					if (must_get_service_name)
					{
						service_name = lookupServiceName(ref, must_get_service_name);
						if (!service_name)
							service_name = PyUnicode_FromString("<n/a>");
					}
					/* on error handleEvent has already released service_name (and the rest), as for DVB services */
					if (handleEvent(0, dest_list, argstring, argcount, service, nowTime, service_name, convertFunc, convertFuncArgs))
						return 0;  // error
					if (service_name)
						Py_DECREF(service_name);
				}
				continue;
			}

			// redirect subservice querys to parent service
			eServiceReferenceDVB &dvb_ref = (eServiceReferenceDVB&)ref;
			if (ref.type == eServiceReference::idDVB && dvb_ref.getParentTransportStreamID().get()) // linkage subservice
			{
				eServiceCenterPtr service_center;
				if (!eServiceCenter::getPrivInstance(service_center))
				{
					dvb_ref.setTransportStreamID( dvb_ref.getParentTransportStreamID() );
					dvb_ref.setServiceID( dvb_ref.getParentServiceID() );
					dvb_ref.setParentTransportStreamID(eTransportStreamID(0));
					dvb_ref.setParentServiceID(eServiceID(0));
					dvb_ref.name="";
					service = PyUnicode_FromString(dvb_ref.toString().c_str());
					service_changed = true;
				}
			}

			ePyObject service_name;
			if (must_get_service_name)
			{
				service_name = lookupServiceName(ref, must_get_service_name);
				if (!service_name)
					service_name = PyUnicode_FromString("<n/a>");
			}
			if (minutes)
			{
				singleLock s(cache_lock);
				if (!startTimeQuery(ref, stime, minutes))
				{
					while ( m_timemap_cursor != m_timemap_end )
					{
						Event ev((uint8_t*)m_timemap_cursor++->second->get());
						eServiceEvent evt;
						evt.parseFrom(&ev, currentQueryTsidOnid);
						if (handleEvent(&evt, dest_list, argstring, argcount, service, nowTime, service_name, convertFunc, convertFuncArgs))
							return 0;  // error
					}
				}
				else if (forceReturnOne && handleEvent(0, dest_list, argstring, argcount, service, nowTime, service_name, convertFunc, convertFuncArgs))
					return 0;  // error
			}
			else
			{
				eServiceEvent evt;
				const eventData *ev_data=0;
				if (stime)
				{
					singleLock s(cache_lock);
					if (type == 2)
						lookupEventId(ref, event_id, ev_data);
					else
						lookupEventTime(ref, stime, ev_data, type);
					if (ev_data)
					{
						const eServiceReferenceDVB &dref = (const eServiceReferenceDVB&)ref;
						Event ev((uint8_t*)ev_data->get());
						evt.parseFrom(&ev, (dref.getTransportStreamID().get()<<16)|dref.getOriginalNetworkID().get());
					}
				}
				if (ev_data)
				{
					if (handleEvent(&evt, dest_list, argstring, argcount, service, nowTime, service_name, convertFunc, convertFuncArgs))
						return 0; // error
				}
				else if (forceReturnOne && handleEvent(0, dest_list, argstring, argcount, service, nowTime, service_name, convertFunc, convertFuncArgs))
					return 0; // error
			}
			if (service_changed)
				Py_DECREF(service);
			if (service_name)
				Py_DECREF(service_name);
		}
skip_entry:
		;
	}
	if (convertFuncArgs)
		Py_DECREF(convertFuncArgs);
	if (nowTime)
		Py_DECREF(nowTime);
	return dest_list;
}

void fillTuple2(ePyObject tuple, const char *argstring, int argcount, eventData *evData, eServiceEvent *ptr, ePyObject service_name, ePyObject service_reference)
{
	ePyObject tmp;
	int pos=0;
	while(pos < argcount)
	{
		bool inc_refcount=false;
		switch(argstring[pos])
		{
			case '0': // PyLong 0
				tmp = PyLong_FromLong(0);
				break;
			case 'I': // Event Id
				tmp = PyLong_FromLong(evData->getEventID());
				break;
			case 'B': // Event Begin Time
				if (ptr)
					tmp = ptr ? PyLong_FromLong(ptr->getBeginTime()) : ePyObject();
				else
					tmp = PyLong_FromLong(evData->getStartTime());
				break;
			case 'D': // Event Duration
				if (ptr)
					tmp = ptr ? PyLong_FromLong(ptr->getDuration()) : ePyObject();
				else
					tmp = PyLong_FromLong(evData->getDuration());
				break;
			case 'T': // Event Title
				tmp = ptr ? PyUnicode_FromString(ptr->getEventName().c_str()) : ePyObject();
				break;
			case 'S': // Event Short Description
				tmp = ptr ? PyUnicode_FromString(ptr->getShortDescription().c_str()) : ePyObject();
				break;
			case 'E': // Event Extended Description
				tmp = ptr ? PyUnicode_FromString(ptr->getExtendedDescription().c_str()) : ePyObject();
				break;
			case 'R': // service reference string
				tmp = service_reference;
				inc_refcount = true;
				break;
			case 'n': // short service name
			case 'N': // service name
				tmp = service_name;
				inc_refcount = true;
				break;
			default:  // ignore unknown
				tmp = ePyObject();
				eDebug("fillTuple2 unknown '%c'... insert None in Result", argstring[pos]);
		}
		if (!tmp)
		{
			tmp = Py_None;
			inc_refcount = true;
		}
		if (inc_refcount)
			Py_INCREF(tmp);
		PyTuple_SET_ITEM(tuple, pos++, tmp);
	}
}

// here we get a python tuple
// the first entry in the tuple is a python string to specify the format of the returned tuples (in a list)
//   I = Event Id
//   B = Event Begin Time
//   D = Event Duration
//   T = Event Title
//   S = Event Short Description
//   E = Event Extended Description
//   R = Service Reference
//   N = Service Name
//   n = Short Service Name
//  the second tuple entry is the MAX matches value
//  the third tuple entry is the type of query
//     0 = search for similar broadcastings (SIMILAR_BROADCASTINGS_SEARCH)
//     1 = search events with exactly title name (EXAKT_TITLE_SEARCH)
//     2 = search events with text in title name (PARTIAL_TITLE_SEARCH)
//  when type is 0 (SIMILAR_BROADCASTINGS_SEARCH)
//   the fourth is the servicereference string
//   the fifth is the eventid
//  when type is 1 or 2 (EXAKT_TITLE_SEARCH or PARTIAL_TITLE_SEARCH)
//   the fourth is the search text
//   the fifth is
//     0 = case sensitive (CASE_CHECK)
//     1 = case insensitive (NO_CASECHECK)

PyObject *eEPGCache::search(ePyObject arg)
{
	ePyObject ret;
	int descridx = -1;
	__u32 descr[512];
	int eventid = -1;
	const char *argstring=0;
	const char *refstr=0;
	int argcount=0;
	int querytype=-1;
	bool needServiceEvent=false;
	int maxmatches=0;
	int must_get_service_name = 0;
	bool must_get_service_reference = false;

	if (PyTuple_Check(arg))
	{
		int tuplesize=PyTuple_Size(arg);
		if (tuplesize > 0)
		{
			ePyObject obj = PyTuple_GET_ITEM(arg,0);
			if (PyUnicode_Check(obj))
			{
				Py_ssize_t arglen = 0;
				argstring = PyUnicode_AsUTF8AndSize(obj, &arglen);
				if (!argstring)  // the Python error is already set, do not walk over a NULL string
				{
					eDebug("[eEPGCache] search: the format string is not usable as UTF-8");
					return NULL;
				}
				argcount = (int)arglen;
				for (int i=0; i < argcount; ++i)
					switch(argstring[i])
					{
					case 'S':
					case 'E':
					case 'T':
						needServiceEvent=true;
						break;
					case 'N':
						must_get_service_name = 1;
						break;
					case 'n':
						must_get_service_name = 2;
						break;
					case 'R':
						must_get_service_reference = true;
						break;
					default:
						break;
					}
			}
			else
			{
				PyErr_SetString(PyExc_Exception,
					"type error");
				eDebug("tuple arg 0 is not a string");
				return NULL;
			}
		}
		if (tuplesize > 1)
			maxmatches = PyLong_AsLong(PyTuple_GET_ITEM(arg, 1));
		if (tuplesize > 2)
		{
			querytype = PyLong_AsLong(PyTuple_GET_ITEM(arg, 2));
			if (tuplesize > 4 && querytype == 0)
			{
				ePyObject obj = PyTuple_GET_ITEM(arg, 3);
				if (PyUnicode_Check(obj))
				{
					refstr = PyUnicode_AsUTF8(obj);
					if (!refstr)  // the Python error is already set
					{
						eDebug("[eEPGCache] search: the service reference is not usable as UTF-8");
						return NULL;
					}
					eServiceReferenceDVB ref(refstr);
					if (ref.valid())
					{
						eventid = PyLong_AsLong(PyTuple_GET_ITEM(arg, 4));
						singleLock s(cache_lock);
						const eventData *evData = 0;
						lookupEventId(ref, eventid, evData);
						if (evData)
						{
							__u8 *data = evData->EITdata;
							int tmp = evData->ByteSize-10;
							const __u8 *p = data+10;
								// search short and extended event descriptors
							while(tmp>3)
							{
								__u32 crc;
								memcpy(&crc, p, sizeof(crc));
								p += sizeof(crc);
								descriptorMap::iterator it =
									eventData::descriptors.find(crc);
								if (it != eventData::descriptors.end())
								{
									__u8 *descr_data = it->second.second;
									switch(descr_data[0])
									{
									case 0x4D ... 0x4E:
										descr[++descridx]=crc;
									default:
										break;
									}
								}
								tmp-=4;
							}
						}
						if (descridx<0)
							eDebug("event not found");
					}
					else
					{
						PyErr_SetString(PyExc_Exception, "type error");
						eDebug("tuple arg 4 is not a valid service reference string");
						return NULL;
					}
				}
				else
				{
					PyErr_SetString(PyExc_Exception, "type error");
					eDebug("tuple arg 4 is not a string");
					return NULL;
				}
			}
			else if (tuplesize > 4 && querytype >= EXAKT_TITLE_SEARCH && querytype <= CRID_SEARCH)
			{
				ePyObject obj = PyTuple_GET_ITEM(arg, 3);
				if (PyUnicode_Check(obj))
				{
					int casetype = PyLong_AsLong(PyTuple_GET_ITEM(arg, 4));
					Py_ssize_t textsize = 0;
					// the length in BYTES of the UTF-8 text (it is compared with the bytes of the DVB descriptor;
					// PyUnicode_GetLength counted code points, so a search text with diacritics was cut short)
					const char *str = PyUnicode_AsUTF8AndSize(obj, &textsize);
					if (!str)  // the Python error is already set
					{
						eDebug("[eEPGCache] search: the search text is not usable as UTF-8");
						return NULL;
					}
					int textlen = (int)textsize;
					if (querytype == 1)
						eDebug("lookup for events with '%s' as title(%s)", str, casetype?"ignore case":"case sensitive");
					else
						eDebug("lookup for events with '%s' in title(%s)", str, casetype?"ignore case":"case sensitive");
					singleLock s(cache_lock);
					for (descriptorMap::iterator it(eventData::descriptors.begin());
						it != eventData::descriptors.end() && descridx < 511; ++it)
					{
						__u8 *data = it->second.second;
						if ( data[0] == 0x4D ) // short event descriptor
						{
							int title_len = data[5];
							if (querytype == CRID_SEARCH)
								continue;  // no CRID is kept here: nothing found
							if (querytype == PARTIAL_DESCRIPTION_SEARCH)
							{
								// the text of the short event descriptor comes after the title, with its own length
								const char *text = (const char*)data + 7 + title_len;
								const int text_len = data[6 + title_len];
								for (int idx = 0; text_len - idx >= textlen; ++idx)
								{
									if (!(casetype ? strncasecmp(text + idx, str, textlen) : strncmp(text + idx, str, textlen)))
									{
										descr[++descridx] = it->first;
										break;
									}
								}
							}
							else if (querytype == START_TITLE_SEARCH || querytype == END_TITLE_SEARCH)
							{
								int offs = 6;
								if (data[6] == 0x10)
								{
									offs += 3;
									title_len -= 3;
								}
								else if (data[6] > 0 && data[6] < 0x20)
								{
									offs += 1;
									title_len -= 1;
								}
								if (title_len < textlen)
									continue;
								if (querytype == END_TITLE_SEARCH)
									offs += title_len - textlen;
								if (!(casetype ? strncasecmp((const char*)data + offs, str, textlen) : strncmp((const char*)data + offs, str, textlen)))
									descr[++descridx] = it->first;
							}
							else if ( querytype == 1 )
							{
								int offs = 6;
								// skip DVB-Text Encoding!
								if (data[6] == 0x10)
								{
									offs+=3;
									title_len-=3;
								}
								else if(data[6] > 0 && data[6] < 0x20)
								{
									offs+=1;
									title_len-=1;
								}
								if (title_len != textlen)
									continue;
								if ( casetype )
								{
									if ( !strncasecmp((const char*)data+offs, str, title_len) )
									{
//										std::string s((const char*)data+offs, title_len);
//										eDebug("match1 %s %s", str, s.c_str() );
										descr[++descridx] = it->first;
									}
								}
								else if ( !strncmp((const char*)data+offs, str, title_len) )
								{
//									std::string s((const char*)data+offs, title_len);
//									eDebug("match2 %s %s", str, s.c_str() );
									descr[++descridx] = it->first;
								}
							}
							else
							{
								int idx=0;
								while((title_len-idx) >= textlen)
								{
									if (casetype)
									{
										if (!strncasecmp((const char*)data+6+idx, str, textlen) )
										{
											descr[++descridx] = it->first;
//											std::string s((const char*)data+6, title_len);
//											eDebug("match 3 %s %s", str, s.c_str() );
											break;
										}
									}
									else if (!strncmp((const char*)data+6+idx, str, textlen) )
									{
										descr[++descridx] = it->first;
//										std::string s((const char*)data+6, title_len);
//										eDebug("match 4 %s %s", str, s.c_str() );
										break;
									}
									++idx;
								}
							}
						}
					}
				}
				else
				{
					PyErr_SetString(PyExc_Exception,
						"type error");
					eDebug("tuple arg 4 is not a string");
					return NULL;
				}
			}
			else
			{
				PyErr_SetString(PyExc_Exception,
					"type error");
				eDebug("tuple arg 3(%d) is not a known querytype(0, 1, 2)", querytype);
				return NULL;
			}
		}
		else
		{
			PyErr_SetString(PyExc_Exception,
				"type error");
			eDebug("not enough args in tuple");
			return NULL;
		}
	}
	else
	{
		PyErr_SetString(PyExc_Exception,
			"type error");
		eDebug("arg 0 is not a tuple");
		return NULL;
	}

	if (descridx > -1)
	{
		int maxcount=maxmatches;
		eServiceReferenceDVB ref(refstr?(const eServiceReferenceDVB&)handleGroup(eServiceReference(refstr)):eServiceReferenceDVB(""));
		// ref is only valid in SIMILAR_BROADCASTING_SEARCH
		// in this case we start searching with the base service
		bool first = ref.valid() ? true : false;
		singleLock s(cache_lock);
		eventCache::iterator cit(ref.valid() ? eventDB.find(ref) : eventDB.begin());
		while(cit != eventDB.end() && maxcount)
		{
			if ( ref.valid() && !first && cit->first == ref )
			{
				// do not scan base service twice ( only in SIMILAR BROADCASTING SEARCH )
				++cit;
				continue;
			}
			ePyObject service_name;
			ePyObject service_reference;
			timeMap &evmap = cit->second.second;
			// check all events
			for (timeMap::iterator evit(evmap.begin()); evit != evmap.end() && maxcount; ++evit)
			{
				int evid = evit->second->getEventID();
				if ( evid == eventid)
					continue;
				__u8 *data = evit->second->EITdata;
				int tmp = evit->second->ByteSize-10;
				const __u8 *p = data+10;
				// check if any of our descriptor used by this event
				int cnt=-1;
				while(tmp>3)
				{
					__u32 crc32;
					memcpy(&crc32, p, sizeof(crc32));
					p += sizeof(crc32);
					for ( int i=0; i <= descridx; ++i)
					{
						if (descr[i] == crc32)  // found...
							++cnt;
					}
					tmp-=4;
				}
				if ( (querytype == 0 && cnt == descridx) ||
					 (querytype >= EXAKT_TITLE_SEARCH && querytype <= CRID_SEARCH && cnt != -1) )
				{
					const uniqueEPGKey &service = cit->first;
					// searchReference can rebuild only DVB, not the stream with the same numbers.
					if (service.streamNamespace())
						continue;
					eServiceReference ref =
						eDVBDB::getInstance()->searchReference(service.tsid, service.onid, service.sid);
					if (ref.valid())
					{
					// create servive event
						eServiceEvent ptr;
						const eventData *ev_data=0;
						if (needServiceEvent)
						{
							if (lookupEventId(ref, evid, ev_data))
								eDebug("event not found !!!!!!!!!!!");
							else
							{
								const eServiceReferenceDVB &dref = (const eServiceReferenceDVB&)ref;
								Event ev((uint8_t*)ev_data->get());
								ptr.parseFrom(&ev, (dref.getTransportStreamID().get()<<16)|dref.getOriginalNetworkID().get());
							}
						}
					// create service name
						if (must_get_service_name && !service_name)
						{
							ePtr<iStaticServiceInformation> sptr;
							eServiceCenterPtr service_center;
							eServiceCenter::getPrivInstance(service_center);
							if (service_center)
							{
								service_center->info(ref, sptr);
								if (sptr)
								{
									std::string name;
									sptr->getName(ref, name);

									if (must_get_service_name == 1)
									{
										size_t pos;
										// filter short name brakets
										while((pos = name.find("\xc2\x86")) != std::string::npos)
											name.erase(pos,2);
										while((pos = name.find("\xc2\x87")) != std::string::npos)
											name.erase(pos,2);
									}
									else
										name = buildShortName(name);

									if (name.length())
										service_name = PyUnicode_FromString(name.c_str());
								}
							}
							if (!service_name)
								service_name = PyUnicode_FromString("<n/a>");
						}
					// create servicereference string
						if (must_get_service_reference && !service_reference)
							service_reference = PyUnicode_FromString(ref.toString().c_str());
					// create list
						if (!ret)
							ret = PyList_New(0);
					// create tuple
						ePyObject tuple = PyTuple_New(argcount);
					// fill tuple
						fillTuple2(tuple, argstring, argcount, evit->second, ev_data ? &ptr : 0, service_name, service_reference);
						PyList_Append(ret, tuple);
						Py_DECREF(tuple);
						--maxcount;
					}
				}
			}
			if (service_name)
				Py_DECREF(service_name);
			if (service_reference)
				Py_DECREF(service_reference);
			if (first)
			{
				// now start at first service in epgcache database ( only in SIMILAR BROADCASTING SEARCH )
				first=false;
				cit=eventDB.begin();
			}
			else
				++cit;
		}
	}

	if (!ret)
		Py_RETURN_NONE;

	return ret;
}

#ifdef ENABLE_PRIVATE_EPG
#include <dvbsi++/descriptor_tag.h>
#include <dvbsi++/unknown_descriptor.h>
#include <dvbsi++/private_data_specifier_descriptor.h>

void eEPGCache::PMTready(eDVBServicePMTHandler *pmthandler)
{
	ePtr<eTable<ProgramMapSection> > ptr;
	if (!pmthandler->getPMT(ptr) && ptr)
	{
		std::vector<ProgramMapSection*>::const_iterator i;
		for (i = ptr->getSections().begin(); i != ptr->getSections().end(); ++i)
		{
			const ProgramMapSection &pmt = **i;

			ElementaryStreamInfoConstIterator es;
			for (es = pmt.getEsInfo()->begin(); es != pmt.getEsInfo()->end(); ++es)
			{
				int tmp=0;
				switch ((*es)->getType())
				{
				case 0xC1: // user private
					for (DescriptorConstIterator desc = (*es)->getDescriptors()->begin();
						desc != (*es)->getDescriptors()->end(); ++desc)
					{
						switch ((*desc)->getTag())
						{
							case 0xC2: // user defined
								if ((*desc)->getLength() == 8) 
								{
									__u8 buffer[10];
									(*desc)->writeToBuffer(buffer);
									if (!strncmp((const char *)buffer+2, "EPGDATA", 7))
									{
										eServiceReferenceDVB ref;
										if (!pmthandler->getServiceReference(ref))
										{
											int pid = (*es)->getPid();
											messages.send(Message(Message::got_mhw2_channel_pid, ref, pid));
										}
									}
									else if(!strncmp((const char *)buffer+2, "FICHAS", 6))
									{
										eServiceReferenceDVB ref;
										if (!pmthandler->getServiceReference(ref))
										{
											int pid = (*es)->getPid();
											messages.send(Message(Message::got_mhw2_summary_pid, ref, pid));
										}
									}
									else if(!strncmp((const char *)buffer+2, "GENEROS", 7))
									{
										eServiceReferenceDVB ref;
										if (!pmthandler->getServiceReference(ref))
										{
											int pid = (*es)->getPid();
											messages.send(Message(Message::got_mhw2_title_pid, ref, pid));
										}
									}
								}
								break;
							default:
								break;
						}
					}
				case 0x05: // private
					for (DescriptorConstIterator desc = (*es)->getDescriptors()->begin();
						desc != (*es)->getDescriptors()->end(); ++desc)
					{
						switch ((*desc)->getTag())
						{
							case PRIVATE_DATA_SPECIFIER_DESCRIPTOR:
								if (((PrivateDataSpecifierDescriptor*)(*desc))->getPrivateDataSpecifier() == 190)
									tmp |= 1;
								break;
							case 0x90:
							{
								const Descriptor *descr = *desc; /* only getLength/writeToBuffer are needed */
								int descr_len = descr->getLength();
								if (descr_len == 4)
								{
									uint8_t data[descr_len+2];
									descr->writeToBuffer(data);
									if ( !data[2] && !data[3] && data[4] == 0xFF && data[5] == 0xFF )
										tmp |= 2;
								}
								break;
							}
							default:
								break;
						}
					}
				default:
					break;
				}
				if (tmp==3)
				{
					eServiceReferenceDVB ref;
					if (!pmthandler->getServiceReference(ref))
					{
						int pid = (*es)->getPid();
						messages.send(Message(Message::got_private_pid, ref, pid));
						return;
					}
				}
			}
		}
	}
	else
		eDebug("PMTready but no pmt!!");
}

struct date_time
{
	__u8 data[5];
	time_t tm;
	date_time( const date_time &a )
	{
		memcpy(data, a.data, 5);
		tm = a.tm;
	}
	date_time( const __u8 data[5])
	{
		memcpy(this->data, data, 5);
		tm = parseDVBtime(data[0], data[1], data[2], data[3], data[4]);
	}
	date_time()
	{
	}
	const __u8& operator[](int pos) const
	{
		return data[pos];
	}
};

struct less_datetime
{
	bool operator()( const date_time &a, const date_time &b ) const
	{
		return abs(a.tm-b.tm) < 360 ? false : a.tm < b.tm;
	}
};

void eEPGCache::privateSectionRead(const uniqueEPGKey &current_service, const __u8 *data)
{
	contentMap &content_time_table = content_time_tables[current_service];
	singleLock s(cache_lock);
	std::map< date_time, std::list<uniqueEPGKey>, less_datetime > start_times;
	eventMap &evMap = eventDB[current_service].first;
	timeMap &tmMap = eventDB[current_service].second;
	int ptr=8;
	int content_id = data[ptr++] << 24;
	content_id |= data[ptr++] << 16;
	content_id |= data[ptr++] << 8;
	content_id |= data[ptr++];

	contentTimeMap &time_event_map =
		content_time_table[content_id];
	for ( contentTimeMap::iterator it( time_event_map.begin() );
		it != time_event_map.end(); ++it )
	{
		eventMap::iterator evIt( evMap.find(it->second.second) );
		if ( evIt != evMap.end() )
		{
			delete evIt->second;
			evMap.erase(evIt);
		}
		tmMap.erase(it->second.first);
	}
	time_event_map.clear();

	__u8 duration[3];
	memcpy(duration, data+ptr, 3);
	ptr+=3;
	int duration_sec =
		fromBCD(duration[0])*3600+fromBCD(duration[1])*60+fromBCD(duration[2]);

	const __u8 *descriptors[65];
	const __u8 **pdescr = descriptors;

	int descriptors_length = (data[ptr++]&0x0F) << 8;
	descriptors_length |= data[ptr++];
	while ( descriptors_length > 1 )
	{
		int descr_type = data[ptr];
		int descr_len = data[ptr+1];
		descriptors_length -= 2;
		if (descriptors_length >= descr_len)
		{
			descriptors_length -= descr_len;
			if ( descr_type == 0xf2 && descr_len > 5)
			{
				ptr+=2;
				int tsid = data[ptr++] << 8;
				tsid |= data[ptr++];
				int onid = data[ptr++] << 8;
				onid |= data[ptr++];
				int sid = data[ptr++] << 8;
				sid |= data[ptr++];

// WORKAROUND for wrong transmitted epg data
				if ( onid == 0x85 )
				{
					switch( (tsid << 16) | sid )
					{
						case 0x01030b: sid = 0x1b; tsid = 4; break;  // Premiere Win
						case 0x0300f0: sid = 0xe0; tsid = 2; break;
						case 0x0300f1: sid = 0xe1; tsid = 2; break;
						case 0x0300f5: sid = 0xdc; break;
						case 0x0400d2: sid = 0xe2; tsid = 0x11; break;
						case 0x1100d3: sid = 0xe3; break;
						case 0x0100d4: sid = 0xe4; tsid = 4; break;
					}
				}
////////////////////////////////////////////

				uniqueEPGKey service( sid, onid, tsid );
				descr_len -= 6;
				while( descr_len > 2 )
				{
					__u8 datetime[5];
					datetime[0] = data[ptr++];
					datetime[1] = data[ptr++];
					int tmp_len = data[ptr++];
					descr_len -= 3;
					if (descr_len >= tmp_len)
					{
						descr_len -= tmp_len;
						while( tmp_len > 2 )
						{
							memcpy(datetime+2, data+ptr, 3);
							ptr += 3;
							tmp_len -= 3;
							start_times[datetime].push_back(service);
						}
					}
				}
			}
			else
			{
				*pdescr++=data+ptr;
				ptr += 2;
				ptr += descr_len;
			}
		}
	}
	ASSERT(pdescr <= &descriptors[65]);
	__u8 event[4098];
	eit_event_struct *ev_struct = (eit_event_struct*) event;
	ev_struct->running_status = 0;
	ev_struct->free_CA_mode = 1;
	memcpy(event+7, duration, 3);
	ptr = 12;
	const __u8 **d=descriptors;
	while ( d < pdescr )
	{
		memcpy(event+ptr, *d, ((*d)[1])+2);
		ptr+=(*d++)[1];
		ptr+=2;
	}
	ASSERT(ptr <= 4098);
	for ( std::map< date_time, std::list<uniqueEPGKey> >::iterator it(start_times.begin()); it != start_times.end(); ++it )
	{
		time_t now = ::time(0);
		if ( (it->first.tm + duration_sec) < now )
			continue;
		memcpy(event+2, it->first.data, 5);
		int bptr = ptr;
		int cnt=0;
		for (std::list<uniqueEPGKey>::iterator i(it->second.begin()); i != it->second.end(); ++i)
		{
			event[bptr++] = 0x4A;
			__u8 *len = event+(bptr++);
			event[bptr++] = (i->tsid & 0xFF00) >> 8;
			event[bptr++] = (i->tsid & 0xFF);
			event[bptr++] = (i->onid & 0xFF00) >> 8;
			event[bptr++] = (i->onid & 0xFF);
			event[bptr++] = (i->sid & 0xFF00) >> 8;
			event[bptr++] = (i->sid & 0xFF);
			event[bptr++] = 0xB0;
			bptr += sprintf((char*)(event+bptr), "Option %d", ++cnt);
			*len = ((event+bptr) - len)-1;
		}
		int llen = bptr - 12;
		ev_struct->descriptors_loop_length_hi = (llen & 0xF00) >> 8;
		ev_struct->descriptors_loop_length_lo = (llen & 0xFF);

		time_t stime = it->first.tm;
		while( tmMap.find(stime) != tmMap.end() )
			++stime;
		event[6] += (stime - it->first.tm);
		__u16 event_id = 0;
		while( evMap.find(event_id) != evMap.end() )
			++event_id;
		event[0] = (event_id & 0xFF00) >> 8;
		event[1] = (event_id & 0xFF);
		time_event_map[it->first.tm]=std::pair<time_t, __u16>(stime, event_id);
		eventData *d = new eventData( ev_struct, bptr, PRIVATE );
		evMap[event_id] = d;
		tmMap[stime] = d;
		ASSERT(bptr <= 4098);
	}
}

void eEPGCache::channel_data::startPrivateReader()
{
	if (!eEPGCache::hdsEpgSatelitPornit())
		return; /* ESD0312A: Satellite EPG stopped, so the provider's private EPG too */
	eDVBSectionFilterMask mask;
	memset(&mask, 0, sizeof(mask));
	mask.pid = m_PrivatePid;
	mask.flags = eDVBSectionFilterMask::rfCRC;
	mask.data[0] = 0xA0;
	mask.mask[0] = 0xFF;
	eDebug("[EPGC] start privatefilter for pid %04x and version %d", m_PrivatePid, m_PrevVersion);
	if (m_PrevVersion != -1)
	{
		mask.data[3] = m_PrevVersion << 1;
		mask.mask[3] = 0x3E;
		mask.mode[3] = 0x3E;
	}
	seenPrivateSections.clear();
	if (!m_PrivateConn)
		m_PrivateReader->connectRead(sigc::mem_fun(*this, &eEPGCache::channel_data::readPrivateData), m_PrivateConn);
	m_PrivateReader->start(mask);
}

void eEPGCache::channel_data::readPrivateData( const __u8 *data)
{
	if ( seenPrivateSections.find(data[6]) == seenPrivateSections.end() )
	{
		cache->privateSectionRead(m_PrivateService, data);
		seenPrivateSections.insert(data[6]);
	}
	if ( seenPrivateSections.size() == (unsigned int)(data[7] + 1) )
	{
		eDebug("[EPGC] private finished");
		eDVBChannelID chid = channel->getChannelID();
		int tmp = chid.original_network_id.get();
		tmp |= 0x80000000; // we use highest bit as private epg indicator
		chid.original_network_id = tmp;
		cache->channelLastUpdated[chid] = ::time(0);
		m_PrevVersion = (data[5] & 0x3E) >> 1;
		startPrivateReader();
	}
}

#endif // ENABLE_PRIVATE_EPG

#ifdef ENABLE_MHW_EPG
void eEPGCache::channel_data::cleanup()
{
	m_channels.clear();
	m_themes.clear();
	m_titles.clear();
	m_program_ids.clear();
}

__u8 *eEPGCache::channel_data::delimitName( __u8 *in, __u8 *out, int len_in )
{
	// Names in mhw structs are not strings as they are not '\0' terminated.
	// This function converts the mhw name into a string.
	// Constraint: "length of out" = "length of in" + 1.
	int i;
	for ( i=0; i < len_in; i++ )
		out[i] = in[i];

	i = len_in - 1;
	while ( ( i >=0 ) && ( out[i] == 0x20 ) )
		i--;

	out[i+1] = 0;
	return out;
}

void eEPGCache::channel_data::timeMHW2DVB( u_char hours, u_char minutes, u_char *return_time)
// For time of day
{
	return_time[0] = toBCD( hours );
	return_time[1] = toBCD( minutes );
	return_time[2] = 0;
}

void eEPGCache::channel_data::timeMHW2DVB( int minutes, u_char *return_time)
{
	timeMHW2DVB( int(minutes/60), minutes%60, return_time );
}

void eEPGCache::channel_data::timeMHW2DVB( u_char day, u_char hours, u_char minutes, u_char *return_time)
// For date plus time of day
{
	char tz_saved[1024];
	// Remove offset in mhw time.
	__u8 local_hours = hours;
	if ( hours >= 16 )
		local_hours -= 4;
	else if ( hours >= 8 )
		local_hours -= 2;

	// As far as we know all mhw time data is sent in central Europe time zone.
	// So, temporarily set timezone to western europe
	time_t dt = ::time(0);

	char *old_tz = getenv( "TZ" );
	if (old_tz)
		strcpy(tz_saved, old_tz);
	putenv("TZ=CET-1CEST,M3.5.0/2,M10.5.0/3");
	tzset();

	tm localnow;
	localtime_r(&dt, &localnow);

	if (day == 7)
		day = 0;
	if ( day + 1 < localnow.tm_wday )		// day + 1 to prevent old events to show for next week.
		day += 7;
	if (local_hours <= 5)
		day++;

	dt += 3600*24*(day - localnow.tm_wday);	// Shift dt to the recording date (local time zone).
	dt += 3600*(local_hours - localnow.tm_hour);  // Shift dt to the recording hour.

	tm recdate;
	gmtime_r( &dt, &recdate );   // This will also take care of DST.

	if ( old_tz == NULL )
		unsetenv( "TZ" );
	else
		setenv("TZ", tz_saved, 1);
	tzset();

	// Calculate MJD according to annex in ETSI EN 300 468
	int l=0;
	if ( recdate.tm_mon <= 1 )	// Jan or Feb
		l=1;
	int mjd = 14956 + recdate.tm_mday + int( (recdate.tm_year - l) * 365.25) +
		int( (recdate.tm_mon + 2 + l * 12) * 30.6001);

	return_time[0] = (mjd & 0xFF00)>>8;
	return_time[1] = mjd & 0xFF;

	timeMHW2DVB( recdate.tm_hour, minutes, return_time+2 );
}

void eEPGCache::channel_data::storeTitle(std::map<__u32, mhw_title_t>::iterator itTitle, std::string sumText, const __u8 *data)
// data is borrowed from calling proc to save memory space.
{
	__u8 name[34];

	// For each title a separate EIT packet will be sent to eEPGCache::sectionRead()
	bool isMHW2 = itTitle->second.mhw2_mjd_hi || itTitle->second.mhw2_mjd_lo ||
		itTitle->second.mhw2_duration_hi || itTitle->second.mhw2_duration_lo;

	eit_t *packet = (eit_t *) data;
	packet->table_id = 0x50;
	packet->section_syntax_indicator = 1;

	packet->service_id_hi = m_channels[ itTitle->second.channel_id - 1 ].channel_id_hi;
	packet->service_id_lo = m_channels[ itTitle->second.channel_id - 1 ].channel_id_lo;
	packet->version_number = 0;	// eEPGCache::sectionRead() will dig this for the moment
	packet->current_next_indicator = 0;
	packet->section_number = 0;	// eEPGCache::sectionRead() will dig this for the moment
	packet->last_section_number = 0;	// eEPGCache::sectionRead() will dig this for the moment
	packet->transport_stream_id_hi = m_channels[ itTitle->second.channel_id - 1 ].transport_stream_id_hi;
	packet->transport_stream_id_lo = m_channels[ itTitle->second.channel_id - 1 ].transport_stream_id_lo;
	packet->original_network_id_hi = m_channels[ itTitle->second.channel_id - 1 ].network_id_hi;
	packet->original_network_id_lo = m_channels[ itTitle->second.channel_id - 1 ].network_id_lo;
	packet->segment_last_section_number = 0; // eEPGCache::sectionRead() will dig this for the moment
	packet->segment_last_table_id = 0x50;

	__u8 *title = isMHW2 ? ((__u8*)(itTitle->second.title))-4 : (__u8*)itTitle->second.title;
	std::string prog_title = (char *) delimitName( title, name, isMHW2 ? 35 : 23 );
	int prog_title_length = prog_title.length();

	int packet_length = EIT_SIZE + EIT_LOOP_SIZE + EIT_SHORT_EVENT_DESCRIPTOR_SIZE +
		prog_title_length + 1;

	eit_event_t *event_data = (eit_event_t *) (data + EIT_SIZE);
	event_data->event_id_hi = (( itTitle->first ) >> 8 ) & 0xFF;
	event_data->event_id_lo = ( itTitle->first ) & 0xFF;

	if (isMHW2)
	{
		u_char *data = (u_char*) event_data;
		data[2] = itTitle->second.mhw2_mjd_hi;
		data[3] = itTitle->second.mhw2_mjd_lo;
		data[4] = itTitle->second.mhw2_hours;
		data[5] = itTitle->second.mhw2_minutes;
		data[6] = itTitle->second.mhw2_seconds;
		timeMHW2DVB( HILO(itTitle->second.mhw2_duration), data+7 );
	}
	else
	{
		timeMHW2DVB( itTitle->second.dh.day, itTitle->second.dh.hours, itTitle->second.ms.minutes,
		(u_char *) event_data + 2 );
		timeMHW2DVB( HILO(itTitle->second.duration), (u_char *) event_data+7 );
	}

	event_data->running_status = 0;
	event_data->free_CA_mode = 0;
	int descr_ll = EIT_SHORT_EVENT_DESCRIPTOR_SIZE + 1 + prog_title_length;

	eit_short_event_descriptor_struct *short_event_descriptor =
		(eit_short_event_descriptor_struct *) ( (u_char *) event_data + EIT_LOOP_SIZE);
	short_event_descriptor->descriptor_tag = EIT_SHORT_EVENT_DESCRIPTOR;
	short_event_descriptor->descriptor_length = EIT_SHORT_EVENT_DESCRIPTOR_SIZE +
		prog_title_length - 1;
	short_event_descriptor->language_code_1 = 'e';
	short_event_descriptor->language_code_2 = 'n';
	short_event_descriptor->language_code_3 = 'g';
	short_event_descriptor->event_name_length = prog_title_length;
	u_char *event_name = (u_char *) short_event_descriptor + EIT_SHORT_EVENT_DESCRIPTOR_SIZE;
	memcpy(event_name, prog_title.c_str(), prog_title_length);

	// Set text length
	event_name[prog_title_length] = 0;

	if ( sumText.length() > 0 )
	// There is summary info
	{
		unsigned int sum_length = sumText.length();
		if ( sum_length + short_event_descriptor->descriptor_length <= 0xff )
		// Store summary in short event descriptor
		{
			// Increase all relevant lengths
			event_name[prog_title_length] = sum_length;
			short_event_descriptor->descriptor_length += sum_length;
			packet_length += sum_length;
			descr_ll += sum_length;
			sumText.copy( (char *) event_name+prog_title_length+1, sum_length );
		}
		else
		// Store summary in extended event descriptors
		{
			int remaining_sum_length = sumText.length();
			int nbr_descr = int(remaining_sum_length/247) + 1;
			for ( int i=0; i < nbr_descr; i++)
			// Loop once per extended event descriptor
			{
				eit_extended_descriptor_struct *ext_event_descriptor = (eit_extended_descriptor_struct *) (data + packet_length);
				sum_length = remaining_sum_length > 247 ? 247 : remaining_sum_length;
				remaining_sum_length -= sum_length;
				packet_length += 8 + sum_length;
				descr_ll += 8 + sum_length;

				ext_event_descriptor->descriptor_tag = EIT_EXTENDED_EVENT_DESCRIPOR;
				ext_event_descriptor->descriptor_length = sum_length + 6;
				ext_event_descriptor->descriptor_number = i;
				ext_event_descriptor->last_descriptor_number = nbr_descr - 1;
				ext_event_descriptor->iso_639_2_language_code_1 = 'e';
				ext_event_descriptor->iso_639_2_language_code_2 = 'n';
				ext_event_descriptor->iso_639_2_language_code_3 = 'g';
				u_char *the_text = (u_char *) ext_event_descriptor + 8;
				the_text[-2] = 0;
				the_text[-1] = sum_length;
				sumText.copy( (char *) the_text, sum_length, sumText.length() - sum_length - remaining_sum_length );
			}
		}
	}

	if (!isMHW2)
	{
		// Add content descriptor
		u_char *descriptor = (u_char *) data + packet_length;
		packet_length += 4;
		descr_ll += 4;

		int content_id = 0;
		std::string content_descr = (char *) delimitName( m_themes[itTitle->second.theme_id].name, name, 15 );
		if ( content_descr.find( "FILM" ) != std::string::npos )
			content_id = 0x10;
		else if ( content_descr.find( "SPORT" ) != std::string::npos )
			content_id = 0x40;

		descriptor[0] = 0x54;
		descriptor[1] = 2;
		descriptor[2] = content_id;
		descriptor[3] = 0;
	}

	event_data->descriptors_loop_length_hi = (descr_ll & 0xf00)>>8;
	event_data->descriptors_loop_length_lo = (descr_ll & 0xff);

	packet->section_length_hi =  ((packet_length - 3)&0xf00)>>8;
	packet->section_length_lo =  (packet_length - 3)&0xff;

	// Feed the data to eEPGCache::sectionRead()
	cache->sectionRead( data, MHW, this );
}

void eEPGCache::channel_data::startTimeout(int msec)
{
	m_MHWTimeoutTimer->start(msec,true);
	m_MHWTimeoutet=false;
}

void eEPGCache::channel_data::startMHWReader(__u16 pid, __u8 tid)
{
	m_MHWFilterMask.pid = pid;
	m_MHWFilterMask.data[0] = tid;
	m_MHWReader->start(m_MHWFilterMask);
//	eDebug("start 0x%02x 0x%02x", pid, tid);
}

void eEPGCache::channel_data::startMHWReader2(__u16 pid, __u8 tid, int ext)
{
	m_MHWFilterMask2.pid = pid;
	m_MHWFilterMask2.data[0] = tid;
	if (ext != -1)
	{
		m_MHWFilterMask2.data[1] = ext;
		m_MHWFilterMask2.mask[1] = 0xFF;
//		eDebug("start 0x%03x 0x%02x 0x%02x", pid, tid, ext);
	}
	else
	{
		m_MHWFilterMask2.data[1] = 0;
		m_MHWFilterMask2.mask[1] = 0;
//		eDebug("start 0x%02x 0x%02x", pid, tid);
	}
	m_MHWReader2->start(m_MHWFilterMask2);
}

void eEPGCache::channel_data::readMHWData(const __u8 *data)
{
	if ( m_MHWReader2 )
		m_MHWReader2->stop();

	if ( state > 1 || // aborted
		// have si data.. so we dont read mhw data
		(haveData & (SCHEDULE|SCHEDULE_OTHER|VIASAT)) )
	{
		eDebug("[EPGC] mhw aborted %d", state);
	}
	else if (m_MHWFilterMask.pid == 0xD3 && m_MHWFilterMask.data[0] == 0x91)
	// Channels table
	{
		int len = ((data[1]&0xf)<<8) + data[2] - 1;
		int record_size = sizeof( mhw_channel_name_t );
		int nbr_records = int (len/record_size);

		m_channels.resize(nbr_records);
		for ( int i = 0; i < nbr_records; i++ )
		{
			mhw_channel_name_t *channel = (mhw_channel_name_t*) &data[4 + i*record_size];
			m_channels[i]=*channel;
		}
		haveData |= MHW;

		eDebug("[EPGC] mhw %d channels found", m_channels.size());

		// Channels table has been read, start reading the themes table.
		startMHWReader(0xD3, 0x92);
		return;
	}
	else if (m_MHWFilterMask.pid == 0xD3 && m_MHWFilterMask.data[0] == 0x92)
	// Themes table
	{
		int len = ((data[1]&0xf)<<8) + data[2] - 16;
		int record_size = sizeof( mhw_theme_name_t );
		int nbr_records = int (len/record_size);
		int idx_ptr = 0;
		__u8 next_idx = (__u8) *(data + 3 + idx_ptr);
		__u8 idx = 0;
		__u8 sub_idx = 0;
		for ( int i = 0; i < nbr_records; i++ )
		{
			mhw_theme_name_t *theme = (mhw_theme_name_t*) &data[19 + i*record_size];
			if ( i >= next_idx )
			{
				idx = (idx_ptr<<4);
				idx_ptr++;
				next_idx = (__u8) *(data + 3 + idx_ptr);
				sub_idx = 0;
			}
			else
				sub_idx++;

			m_themes[idx+sub_idx] = *theme;
		}
		eDebug("[EPGC] mhw %d themes found", m_themes.size());
		// Themes table has been read, start reading the titles table.
		startMHWReader(0xD2, 0x90);
		startTimeout(4000);
		return;
	}
	else if (m_MHWFilterMask.pid == 0xD2 && m_MHWFilterMask.data[0] == 0x90)
	// Titles table
	{
		mhw_title_t *title = (mhw_title_t*) data;

		if ( title->channel_id == 0xFF )	// Separator
			return;	// Continue reading of the current table.
		else
		{
			// Create unique key per title
			__u32 title_id = ((title->channel_id)<<16)|((title->dh.day)<<13)|((title->dh.hours)<<8)|
				(title->ms.minutes);
			__u32 program_id = ((title->program_id_hi)<<24)|((title->program_id_mh)<<16)|
				((title->program_id_ml)<<8)|(title->program_id_lo);

			if ( m_titles.find( title_id ) == m_titles.end() )
			{
				startTimeout(4000);
				title->mhw2_mjd_hi = 0;
				title->mhw2_mjd_lo = 0;
				title->mhw2_duration_hi = 0;
				title->mhw2_duration_lo = 0;
				m_titles[ title_id ] = *title;
				if ( (title->ms.summary_available) && (m_program_ids.find(program_id) == m_program_ids.end()) )
					// program_ids will be used to gather summaries.
					m_program_ids.insert(std::pair<__u32,__u32>(program_id,title_id));
				return;	// Continue reading of the current table.
			}
			else if (!checkTimeout())
				return;
		}
		if ( !m_program_ids.empty())
		{
			// Titles table has been read, there are summaries to read.
			// Start reading summaries, store corresponding titles on the fly.
			startMHWReader(0xD3, 0x90);
			eDebug("[EPGC] mhw %d titles(%d with summary) found",
				m_titles.size(),
				m_program_ids.size());
			startTimeout(4000);
			return;
		}
	}
	else if (m_MHWFilterMask.pid == 0xD3 && m_MHWFilterMask.data[0] == 0x90)
	// Summaries table
	{
		mhw_summary_t *summary = (mhw_summary_t*) data;

		// Create unique key per record
		__u32 program_id = ((summary->program_id_hi)<<24)|((summary->program_id_mh)<<16)|
			((summary->program_id_ml)<<8)|(summary->program_id_lo);
		int len = ((data[1]&0xf)<<8) + data[2];

		// ugly workaround to convert const __u8* to char*
		char *tmp=0;
		memcpy(&tmp, &data, sizeof(void*));
		tmp[len+3] = 0;	// Terminate as a string.

		std::multimap<__u32, __u32>::iterator itProgid( m_program_ids.find( program_id ) );
		if ( itProgid == m_program_ids.end() )
		{ /*	This part is to prevent to looping forever if some summaries are not received yet.
			There is a timeout of 4 sec. after the last successfully read summary. */
			if (!m_program_ids.empty() && !checkTimeout())
				return;	// Continue reading of the current table.
		}
		else
		{
			std::string the_text = (char *) (data + 11 + summary->nb_replays * 7);

			unsigned int pos=0;
			while((pos = the_text.find("\r\n")) != std::string::npos)
				the_text.replace(pos, 2, " ");

			// Find corresponding title, store title and summary in epgcache.
			std::map<__u32, mhw_title_t>::iterator itTitle( m_titles.find( itProgid->second ) );
			if ( itTitle != m_titles.end() )
			{
				startTimeout(4000);
				storeTitle( itTitle, the_text, data );
				m_titles.erase( itTitle );
			}
			m_program_ids.erase( itProgid );
			if ( !m_program_ids.empty() )
				return;	// Continue reading of the current table.
		}
	}
	eDebug("[EPGC] mhw finished(%lld) %zu summaries not found",
		static_cast<long long>(::time(0)),
		m_program_ids.size());
	// Summaries have been read, titles that have summaries have been stored.
	// Now store titles that do not have summaries.
	for (std::map<__u32, mhw_title_t>::iterator itTitle(m_titles.begin()); itTitle != m_titles.end(); itTitle++)
		storeTitle( itTitle, "", data );
	isRunning &= ~MHW;
	m_MHWConn=0;
	if ( m_MHWReader )
		m_MHWReader->stop();
	if (haveData)
		finishEPG();
}

void eEPGCache::channel_data::readMHWData2(const __u8 *data)
{
	int dataLen = (((data[1]&0xf) << 8) | data[2]) + 3;

	if ( m_MHWReader )
		m_MHWReader->stop();

	if ( state > 1 || // aborted
		// have si data.. so we dont read mhw data
		(haveData & (SCHEDULE|SCHEDULE_OTHER|VIASAT)) )
	{
		eDebug("[EPGC] mhw2 aborted %d", state);
	}
	else if (m_MHWFilterMask2.pid == m_mhw2_channel_pid && m_MHWFilterMask2.data[0] == 0xC8 && m_MHWFilterMask2.data[1] == 0)
	// Channels table
	{
		int num_channels = data[120];
		m_channels.resize(num_channels);
		if(dataLen > 120)
		{
			int ptr = 121 + 8 * num_channels;
			if( dataLen > ptr )
			{
				for( int chid = 0; chid < num_channels; ++chid )
				{
					ptr += ( data[ptr] & 0x0f ) + 1;
					if( dataLen < ptr )
						goto abort;
				}
			}
			else
				goto abort;
		}
		else
			goto abort;
		// data seems consistent...
		const __u8 *tmp = data+121;
		for (int i=0; i < num_channels; ++i)
		{
			mhw_channel_name_t channel;
			channel.network_id_hi = *(tmp++);
			channel.network_id_lo = *(tmp++);
			channel.transport_stream_id_hi = *(tmp++);
			channel.transport_stream_id_lo = *(tmp++);
			channel.channel_id_hi = *(tmp++);
			channel.channel_id_lo = *(tmp++);
			m_channels[i]=channel;
//			eDebug("%d(%02x) %04x: %02x %02x", i, i, (channel.channel_id_hi << 8) | channel.channel_id_lo, *tmp, *(tmp+1));
			tmp+=2;
		}
		for (int i=0; i < num_channels; ++i)
		{
			mhw_channel_name_t &channel = m_channels[i];
			int channel_name_len=*(tmp++)&0x0f;
			int x=0;
			for (; x < channel_name_len; ++x)
				channel.name[x]=*(tmp++);
			channel.name[x+1]=0;
//			eDebug("%d(%02x) %s", i, i, channel.name);
		}
		haveData |= MHW;
		eDebug("[EPGC] mhw2 %d channels found", m_channels.size());
	}
	else if (m_MHWFilterMask2.pid == m_mhw2_channel_pid && m_MHWFilterMask2.data[0] == 0xC8 && m_MHWFilterMask2.data[1] == 1)
	{
		// Themes table
		eDebug("[EPGC] mhw2 themes nyi");
	}
	else if (m_MHWFilterMask2.pid == m_mhw2_title_pid && m_MHWFilterMask2.data[0] == 0xe6)
	// Titles table
	{
		int pos=18;
		bool valid=false;
		bool finish=false;

//		eDebug("%02x %02x %02x %02x %02x %02x %02x %02x %02x %02x %02x %02x %02x %02x %02x",
//			data[3], data[4], data[5], data[6], data[7], data[8], data[9], data[10],
//			data[11], data[12], data[13], data[14], data[15], data[16], data[17] );

		while( pos < dataLen && !valid)
		{
			pos += 18;
			pos += (data[pos] & 0x3F) + 4;
			if( pos == dataLen )
				valid = true;
		}

		if (!valid)
		{
			if (dataLen > 18)
				eDebug("mhw2 title table invalid!!");
			if (checkTimeout())
				goto abort;
			if (!m_MHWTimeoutTimer->isActive())
				startTimeout(5000);
			return; // continue reading
		}

		// data seems consistent...
		mhw_title_t title;
		pos = 18;
		while (pos < dataLen)
		{
//			eDebugNoNewLine("    [%02x] %02x %02x %02x %02x %02x %02x %02x %02x %02x %02x [%02x %02x %02x %02x %02x %02x %02x] LL - DESCR - ",
//				data[pos], data[pos+1], data[pos+2], data[pos+3], data[pos+4], data[pos+5], data[pos+6], data[pos+7], 
//				data[pos+8], data[pos+9], data[pos+10], data[pos+11], data[pos+12], data[pos+13], data[pos+14], data[pos+15], data[pos+16], data[pos+17]);
			title.channel_id = data[pos]+1;
			title.mhw2_mjd_hi = data[pos+11];
			title.mhw2_mjd_lo = data[pos+12];
			title.mhw2_hours = data[pos+13];
			title.mhw2_minutes = data[pos+14];
			title.mhw2_seconds = data[pos+15];
			int duration = ((data[pos+16] << 8)|data[pos+17]) >> 4;
			title.mhw2_duration_hi = (duration&0xFF00) >> 8;
			title.mhw2_duration_lo = duration&0xFF;

			// Create unique key per title
			__u32 title_id = (data[pos+7] << 24) | (data[pos+8] << 16) | (data[pos+9] << 8) | data[pos+10];

			__u8 slen = data[pos+18] & 0x3f;
			__u8 *dest = ((__u8*)title.title)-4;
			memcpy(dest, &data[pos+19], slen>35 ? 35 : slen);
			memset(dest+slen, 0, 35-slen);
			pos += 19 + slen;
//			eDebug("%02x [%02x %02x]: %s", data[pos], data[pos+1], data[pos+2], dest);

//			not used theme id (data[7] & 0x3f) + (data[pos] & 0x3f);
			__u32 summary_id = (data[pos+1] << 8) | data[pos+2];

//			if (title.channel_id > m_channels.size())
//				eDebug("channel_id(%d %02x) to big!!", title.channel_id);

//			eDebug("pos %d prog_id %02x %02x chid %02x summary_id %04x dest %p len %d\n",
//				pos, title.program_id_ml, title.program_id_lo, title.channel_id, summary_id, dest, slen);

//			eDebug("title_id %08x -> summary_id %04x\n", title_id, summary_id);

			pos += 3;

			std::map<__u32, mhw_title_t>::iterator it = m_titles.find( title_id );
			if ( it == m_titles.end() )
			{
				startTimeout(5000);
				m_titles[ title_id ] = title;
				if (summary_id != 0xFFFF)
				{
					bool add=true;
					std::multimap<__u32, __u32>::iterator it(m_program_ids.lower_bound(summary_id));
					while (it != m_program_ids.end() && it->first == summary_id)
					{
						if (it->second == title_id) {
							add=false;
							break;
						}
						++it;
					}
					if (add)
						m_program_ids.insert(std::pair<__u32,__u32>(summary_id,title_id));
				}
			}
			else
			{
				if ( !checkTimeout() )
					continue;	// Continue reading of the current table.
				finish=true;
				break;
			}
		}
start_summary:
		if (finish)
		{
			eDebug("[EPGC] mhw2 %d titles(%d with summary) found", m_titles.size(), m_program_ids.size());
			if (!m_program_ids.empty())
			{
				// Titles table has been read, there are summaries to read.
				// Start reading summaries, store corresponding titles on the fly.
				startMHWReader2(m_mhw2_summary_pid, 0x96);
				startTimeout(15000);
				return;
			}
		}
		else
			return;
	}
	else if (m_MHWFilterMask2.pid == m_mhw2_summary_pid && m_MHWFilterMask2.data[0] == 0x96)
	// Summaries table
	{
		if (!checkTimeout())
		{
			int len, loop, pos, lenline;
			bool valid;
			valid = true;
			if( dataLen > 15 )
			{
				loop = data[14];
				pos = 15 + loop;
				if( dataLen > pos )
				{
					loop = data[pos] & 0x0f;
					pos += 1;
					if( dataLen > pos )
					{
						len = 0;
						for( ; loop > 0; --loop )
						{
							if( dataLen > (pos+len) )
							{
								lenline = data[pos+len];
								len += lenline + 1;
							}
							else
								valid=false;
						}
					}
				}
			}
			else
				return;  // continue reading

			if (valid)
			{
				// data seems consistent...
				__u32 summary_id = (data[3]<<8)|data[4];
//				eDebug ("summary id %04x\n", summary_id);
//				eDebug("[%02x %02x] %02x %02x %02x %02x %02x %02x %02x %02x XX\n", data[3], data[4], data[5], data[6], data[7], data[8], data[9], data[10], data[11], data[12], data[13] );

				// ugly workaround to convert const __u8* to char*
				char *tmp=0;
				memcpy(&tmp, &data, sizeof(void*));

				len = 0;
				loop = data[14];
				pos = 15 + loop;
				loop = tmp[pos] & 0x0f;
				pos += 1;
				for( ; loop > 0; loop -- )
				{
					lenline = tmp[pos+len];
					tmp[pos+len] = ' ';
					len += lenline + 1;
				}
				if( len > 0 )
					tmp[pos+len] = 0;
				else
					tmp[pos+1] = 0;

				std::multimap<__u32, __u32>::iterator itProgId( m_program_ids.lower_bound(summary_id) );
				if ( itProgId == m_program_ids.end() || itProgId->first != summary_id)
				{ /*	This part is to prevent to looping forever if some summaries are not received yet.
					There is a timeout of 4 sec. after the last successfully read summary. */
					if ( !m_program_ids.empty() )
						return;	// Continue reading of the current table.
				}
				else
				{
					startTimeout(15000);
					std::string the_text = (char *) (data + pos + 1);

//					eDebug ("summary id %04x : %s\n", summary_id, data+pos+1);

					while( itProgId != m_program_ids.end() && itProgId->first == summary_id )
					{
//						eDebug(".");
						// Find corresponding title, store title and summary in epgcache.
						std::map<__u32, mhw_title_t>::iterator itTitle( m_titles.find( itProgId->second ) );
						if ( itTitle != m_titles.end() )
						{
							storeTitle( itTitle, the_text, data );
							m_titles.erase( itTitle );
						}
						m_program_ids.erase( itProgId++ );
					}
					if ( !m_program_ids.empty() )
						return;	// Continue reading of the current table.
				}
			}
			else
				return;  // continue reading
		}
	}
	if (isRunning & eEPGCache::MHW)
	{
		if ( m_MHWFilterMask2.pid == m_mhw2_channel_pid && m_MHWFilterMask2.data[0] == 0xC8 && m_MHWFilterMask2.data[1] == 0)
		{
			// Channels table has been read, start reading the themes table.
			startMHWReader2(m_mhw2_channel_pid, 0xC8, 1);
			return;
		}
		else if ( m_MHWFilterMask2.pid == m_mhw2_channel_pid && m_MHWFilterMask2.data[0] == 0xC8 && m_MHWFilterMask2.data[1] == 1)
		{
			// Themes table has been read, start reading the titles table.
			startMHWReader2(m_mhw2_title_pid, 0xe6);
			return;
		}
		else
		{
			// Summaries have been read, titles that have summaries have been stored.
			// Now store titles that do not have summaries.
			for (std::map<__u32, mhw_title_t>::iterator itTitle(m_titles.begin()); itTitle != m_titles.end(); itTitle++)
				storeTitle( itTitle, "", data );
			eDebug("[EPGC] mhw2 finished(%lld) %zu summaries not found",
				static_cast<long long>(::time(0)),
				m_program_ids.size());
		}
	}
abort:
	isRunning &= ~MHW;
	m_MHWConn2=0;
	if ( m_MHWReader2 )
		m_MHWReader2->stop();
	if (haveData)
		finishEPG();
}
#endif
