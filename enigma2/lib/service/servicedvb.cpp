/* Modificat de moneasoftware.com si hdsatelit.com, 2026 */
#include <lib/base/eerror.h>
#include <lib/base/object.h>
#include <chrono>
#include <string>
#include <cstdlib>
#include <cstring>
#include <lib/service/servicedvb.h>
#include <lib/dvb/hdsvorbirets.h>
#include <lib/service/servicefcc.h>
#include <lib/service/hdsreleut2.h>
#include <lib/service/hdsfluxhttp.h>
#include <lib/service/service.h>
#include <lib/base/estring.h>
#include <lib/base/init_num.h>
#include <lib/base/init.h>
#include <lib/dvb/dvb.h>
#include <lib/dvb/db.h>
#include <lib/dvb/decoder.h>
#include <lib/dvb/hdshbbtvpermis.h>
#include <lib/dvb/demux.h>
#include <lib/dvb/hdsurmamotor.h>
#if HAVE_HISILICON
#include <lib/base/eenv.h>
#endif

#include <lib/components/file_eraser.h>
#include <lib/service/servicedvbrecord.h>
#include <lib/dvb/cahandler.h>
#include <lib/dvb_ci/dvbci.h>
#include <lib/service/hdssoftcsapornire.h>
#include <unistd.h>
#include <fcntl.h> /* the /dev/null of the counting recorder (recorderBitrate) */
#include <lib/service/hdsegalizator.h>
#include <lib/dvb/volume.h>
#if HAVE_GSTREAMER
#include <lib/service/servicemp3.h>
#endif
#include <lib/service/event.h>
#include <lib/dvb/metaparser.h>
#include <lib/dvb/tstools.h>
#include <lib/python/python.h>
#include <lib/base/nconfig.h> // access to python config

		/* for subtitles */
#include <lib/gui/esubtitle.h>
#include <lib/gui/evideo.h>

#include <sys/vfs.h>
#include <sys/stat.h>
#include <time.h>

#include <byteswap.h>
#include <netinet/in.h>

#ifndef BYTE_ORDER
#error no byte order defined!
#endif

class eStaticServiceDVBInformation: public iStaticServiceInformation
{
	DECLARE_REF(eStaticServiceDVBInformation);
public:
	RESULT getName(const eServiceReference &ref, std::string &name);
	int getLength(const eServiceReference &ref);
	/* the third parameter makes this override the virtual of iStaticServiceInformation (iservice.h); with two
	   parameters the channel list called the base, which answers 0 (not playable) */
	int isPlayable(const eServiceReference &ref, const eServiceReference &ignore, bool simulate=false);
	PyObject *getInfoObject(const eServiceReference &ref, int);
};

DEFINE_REF(eStaticServiceDVBInformation);

RESULT eStaticServiceDVBInformation::getName(const eServiceReference &ref, std::string &name)
{
	eServiceReferenceDVB &service = (eServiceReferenceDVB&)ref;
	if ( !ref.name.empty() )
	{
		if (service.getParentTransportStreamID().get()) // linkage subservice
		{
			ePtr<iServiceHandler> service_center;
			if (!eServiceCenter::getInstance(service_center))
			{
				eServiceReferenceDVB parent = service;
				parent.setTransportStreamID( service.getParentTransportStreamID() );
				parent.setServiceID( service.getParentServiceID() );
				parent.setParentTransportStreamID(eTransportStreamID(0));
				parent.setParentServiceID(eServiceID(0));
				parent.name="";
				ePtr<iStaticServiceInformation> service_info;
				if (!service_center->info(parent, service_info))
				{
					if (!service_info->getName(parent, name))
						name=buildShortName(name) + " - ";
				}
			}
		}
		else
			name="";
		name += ref.name;
		return 0;
	}
	else
		return -1;
}

int eStaticServiceDVBInformation::getLength(const eServiceReference &ref)
{
	return -1;
}

int eStaticServiceDVBInformation::isPlayable(const eServiceReference &ref, const eServiceReference &ignore, bool simulate)
{
	ePtr<eDVBResourceManager> res_mgr;
	if ( eDVBResourceManager::getInstance( res_mgr ) )
		eDebug("isPlayable... no res manager!!");
	else
	{
		eDVBChannelID chid, chid_ignore;
		((const eServiceReferenceDVB&)ref).getChannelID(chid);
		((const eServiceReferenceDVB&)ignore).getChannelID(chid_ignore);
		return res_mgr->canAllocateChannel(chid, chid_ignore, simulate);
	}
	return false;
}

extern void PutToDict(ePyObject &dict, const char*key, long value);  // defined in dvb/frontend.cpp
extern void PutSatelliteDataToDict(ePyObject &dict, eDVBFrontendParametersSatellite &feparm); // defined in dvb/frontend.cpp
extern void PutTerrestrialDataToDict(ePyObject &dict, eDVBFrontendParametersTerrestrial &feparm); // defined in dvb/frontend.cpp
extern void PutCableDataToDict(ePyObject &dict, eDVBFrontendParametersCable &feparm); // defined in dvb/frontend.cpp
extern void PutATSCDataToDict(ePyObject &dict, eDVBFrontendParametersATSC &feparm); // defined in dvb/frontend.cpp

PyObject *eStaticServiceDVBInformation::getInfoObject(const eServiceReference &r, int what)
{
	if (r.type == eServiceReference::idDVB)
	{
		const eServiceReferenceDVB &ref = (const eServiceReferenceDVB&)r;
		switch(what)
		{
			case iServiceInformation::sTransponderData:
			{
				ePtr<eDVBResourceManager> res;
				if (!eDVBResourceManager::getInstance(res))
				{
					ePtr<iDVBChannelList> db;
					if (!res->getChannelList(db))
					{
						eDVBChannelID chid;
						ref.getChannelID(chid);
						ePtr<iDVBFrontendParameters> feparm;
						if (!db->getChannelFrontendData(chid, feparm))
						{
							int system;
							if (!feparm->getSystem(system))
							{
								ePyObject dict = PyDict_New();
								switch(system)
								{
									case iDVBFrontend::feSatellite:
									{
										eDVBFrontendParametersSatellite s;
										feparm->getDVBS(s);
										PutSatelliteDataToDict(dict, s);
										break;
									}
									case iDVBFrontend::feTerrestrial:
									{
										eDVBFrontendParametersTerrestrial t;
										feparm->getDVBT(t);
										PutTerrestrialDataToDict(dict, t);
										break;
									}
									case iDVBFrontend::feCable:
									{
										eDVBFrontendParametersCable c;
										feparm->getDVBC(c);
										PutCableDataToDict(dict, c);
										break;
									}
									case iDVBFrontend::feATSC:
									{
										eDVBFrontendParametersATSC a;
										feparm->getATSC(a);
										PutATSCDataToDict(dict, a);
										break;
									}
									default:
										eDebug("unknown frontend type %d", system);
										Py_DECREF(dict);
										break;
								}
								return dict;
							}
						}
					}
				}
			}
		}
	}
	Py_RETURN_NONE;
}

DEFINE_REF(eStaticServiceDVBBouquetInformation);

RESULT eStaticServiceDVBBouquetInformation::getName(const eServiceReference &ref, std::string &name)
{
	ePtr<iDVBChannelList> db;
	ePtr<eDVBResourceManager> res;

	int err;
	if ((err = eDVBResourceManager::getInstance(res)) != 0)
	{
		eDebug("eStaticServiceDVBBouquetInformation::getName failed.. no resource manager!");
		return err;
	}
	if ((err = res->getChannelList(db)) != 0)
	{
		eDebug("eStaticServiceDVBBouquetInformation::getName failed.. no channel list!");
		return err;
	}

	eBouquet *bouquet=0;
	if ((err = db->getBouquet(ref, bouquet)) != 0)
	{
		eDebug("eStaticServiceDVBBouquetInformation::getName failed.. getBouquet failed!");
		return -1;
	}

	if ( bouquet && bouquet->m_bouquet_name.length() )
	{
		name = bouquet->m_bouquet_name;
		if (name == "Last Scanned" && ref.path.find("FROM BOUQUET \"userbouquet.LastScanned.") != std::string::npos)
		{
			std::string translated;
			if (!ePythonConfigQuery::getConfigValue("config.usage.hds_last_scanned_name", translated) && !translated.empty())
				name = translated;
		}
		return 0;
	}
	else
		return -1;
}

int eStaticServiceDVBBouquetInformation::isPlayable(const eServiceReference &ref, const eServiceReference &ignore, bool simulate)
{
	if (ref.flags & eServiceReference::isGroup)
	{
		ePtr<iDVBChannelList> db;
		ePtr<eDVBResourceManager> res;

		if (eDVBResourceManager::getInstance(res))
		{
			eDebug("eStaticServiceDVBBouquetInformation::isPlayable failed.. no resource manager!");
			return 0;
		}

		if (res->getChannelList(db))
		{
			eDebug("eStaticServiceDVBBouquetInformation::isPlayable failed.. no channel list!");
			return 0;
		}

		eBouquet *bouquet=0;
		if (db->getBouquet(ref, bouquet))
		{
			eDebug("eStaticServiceDVBBouquetInformation::isPlayable failed.. getBouquet failed!");
			return 0;
		}

		int prio_order = eDVBFrontend::getTypePriorityOrder();
		int cur=0;
		eDVBChannelID chid, chid_ignore;
		((const eServiceReferenceDVB&)ignore).getChannelID(chid_ignore);
		for (std::list<eServiceReference>::iterator it(bouquet->m_services.begin()); it != bouquet->m_services.end(); ++it)
		{
			static unsigned char prio_map[6][3] = {
				{ 3, 2, 1 }, // -S -C -T
				{ 3, 1, 2 }, // -S -T -C
				{ 2, 3, 1 }, // -C -S -T
				{ 1, 3, 2 }, // -C -T -S
				{ 1, 2, 3 }, // -T -C -S
				{ 2, 1, 3 }  // -T -S -C
			};
			((const eServiceReferenceDVB&)*it).getChannelID(chid);
			int tmp=res->canAllocateChannel(chid, chid_ignore, simulate);
			if (tmp > 0 && tmp < 30000)
			{
				// DMV6: scorul nu mai spune singur tipul (lib/dvb/hdstipales.h da +1 tunerului ales pentru el),
				// deci tipul se ia din canal; fara date despre canal ramane citirea veche, dupa scor
				ePtr<iDVBFrontendParameters> fp;
				int sys = -1;
				if (!db->getChannelFrontendData(chid, fp) && fp && !fp->getSystem(sys))
				{
					// ATSC: prin antena ca terestrul, cablul american (anexa B) ca DVB-C
					eDVBFrontendParametersATSC a;
					if (sys == iDVBFrontend::feATSC && !fp->getATSC(a))
						sys = a.system == eDVBFrontendParametersATSC::System_DVB_C_ANNEX_B ? (int)iDVBFrontend::feCable :
							(int)iDVBFrontend::feTerrestrial;
					tmp = sys == iDVBFrontend::feTerrestrial ? 1 : (sys == iDVBFrontend::feCable ? 2 : 3);
				}
			}
			switch(tmp)
			{
				case 0:
					break;
				case 30000: // cached DVB-T channel
				case 1: // DVB-T frontend
					tmp = prio_map[prio_order][2];
					break;
				case 40000: // cached DVB-C channel
				case 2:
					tmp = prio_map[prio_order][1];
					break;
				default: // DVB-S
					tmp = prio_map[prio_order][0];
					break;
			}
			if (tmp > cur)
			{
				m_playable_service = *it;
				cur = tmp;
			}
		}
		if (cur)
			return cur;
	}
	m_playable_service = eServiceReference();
	return 0;
}

int eStaticServiceDVBBouquetInformation::getLength(const eServiceReference &ref)
{
	return -1;
}

#include <lib/dvb/epgcache.h>

RESULT eStaticServiceDVBBouquetInformation::getEvent(const eServiceReference &ref, ePtr<eServiceEvent> &ptr, time_t start_time)
{
	/* dupa ~eEPGCache (iesirea) getInstance() da 0 */
	eEPGCache *epg = eEPGCache::getInstance();
	return epg ? epg->lookupEventTime(ref, start_time, ptr) : -1;
}

class eStaticServiceDVBPVRInformation: public iStaticServiceInformation
{
	DECLARE_REF(eStaticServiceDVBPVRInformation);
	eServiceReference m_ref;
	eDVBMetaParser m_parser;
public:
	eStaticServiceDVBPVRInformation(const eServiceReference &ref);
	RESULT getName(const eServiceReference &ref, std::string &name);
	int getLength(const eServiceReference &ref);
	RESULT getEvent(const eServiceReference &ref, ePtr<eServiceEvent> &SWIG_OUTPUT, time_t start_time);
	/* recordings and live streams over HTTP (a local relay, or a type 1 channel with an http:// address) need no
	   tuner of their own: always playable. The signature matches the virtual of iStaticServiceInformation, so the channel list calls this one */
	int isPlayable(const eServiceReference &ref, const eServiceReference &ignore, bool simulate=false) { return 1; }
	int getInfo(const eServiceReference &ref, int w);
	std::string getInfoString(const eServiceReference &ref,int w);
	PyObject *getInfoObject(const eServiceReference &r, int what);
};

DEFINE_REF(eStaticServiceDVBPVRInformation);

eStaticServiceDVBPVRInformation::eStaticServiceDVBPVRInformation(const eServiceReference &ref)
{
	m_ref = ref;
	/* a stream over HTTP has no .meta next to it (the address is not a file) */
	if (!eHdsFluxHttp::accepts(ref.path))
		m_parser.parseFile(ref.path);
}

RESULT eStaticServiceDVBPVRInformation::getName(const eServiceReference &ref, std::string &name)
{
	ASSERT(ref == m_ref);
	if (!ref.name.empty())
		name = ref.name;
	else if (!m_parser.m_name.empty())
		name = m_parser.m_name;
	else
	{
		name = ref.path;
		size_t n = name.rfind('/');
		if (n != std::string::npos)
			name = name.substr(n + 1);
	}
	return 0;
}

int eStaticServiceDVBPVRInformation::getLength(const eServiceReference &ref)
{
	ASSERT(ref == m_ref);
	/* a live stream has no length */
	if (eHdsFluxHttp::accepts(ref.path))
		return 0;
	
	eDVBTSTools tstools;
	
	struct stat s;
	stat(ref.path.c_str(), &s);

	if (tstools.openFile(ref.path.c_str(), 1))
		return 0;

			/* check if cached data is still valid */
	if (m_parser.m_data_ok && (s.st_size == m_parser.m_filesize) && (m_parser.m_length))
		return m_parser.m_length / 90000;

			/* open again, this time with stream info */
	if (tstools.openFile(ref.path.c_str()))
		return 0;

			/* otherwise, re-calc length and update meta file */
	pts_t len;
	if (tstools.calcLen(len))
		return 0;

 	m_parser.m_length = len;
	m_parser.m_filesize = s.st_size;
	m_parser.updateMeta(ref.path);
	return m_parser.m_length / 90000;
}

int eStaticServiceDVBPVRInformation::getInfo(const eServiceReference &ref, int w)
{
	switch (w)
	{
	case iServiceInformation::sDescription:
		return iServiceInformation::resIsString;
	case iServiceInformation::sServiceref:
		return iServiceInformation::resIsString;
	case iServiceInformation::sFileSize:
		return m_parser.m_filesize;
	case iServiceInformation::sTimeCreate:
		if (m_parser.m_time_create)
			return m_parser.m_time_create;
		else
			return iServiceInformation::resNA;
	default:
		return iServiceInformation::resNA;
	}
}

std::string eStaticServiceDVBPVRInformation::getInfoString(const eServiceReference &ref,int w)
{
	switch (w)
	{
	case iServiceInformation::sDescription:
		return m_parser.m_description;
	case iServiceInformation::sServiceref:
		return m_parser.m_ref.toString();
	case iServiceInformation::sTags:
		return m_parser.m_tags;
	default:
		return "";
	}
}

PyObject *eStaticServiceDVBPVRInformation::getInfoObject(const eServiceReference &r, int what)
{
	switch (what)
	{
	case iServiceInformation::sFileSize:
		return PyLong_FromLongLong(m_parser.m_filesize);
	default:
		Py_RETURN_NONE;
	}
}

RESULT eStaticServiceDVBPVRInformation::getEvent(const eServiceReference &ref, ePtr<eServiceEvent> &evt, time_t start_time)
{
	/* a type 1 channel over HTTP (IPTV saved with type 1, the stream of another receiver) carries the ids of the
	   satellite channel: its programme comes from the EPG cache of that channel, as in OE-Alliance (the channel list
	   and the info bar show the current event); no .eit is looked for at the address */
	if (eHdsFluxHttp::accepts(ref.path))
	{
		eServiceReference fara_cale(ref);
		fara_cale.type = eServiceFactoryDVB::id;
		fara_cale.path.clear();
		fara_cale.name.clear();
		eEPGCache *epg = eEPGCache::getInstance();	/* citit o singura data: iesirea il face 0 */
		return epg ? epg->lookupEventTime(fara_cale, start_time, evt) : -1;
	}
	if (!ref.path.empty())
	{
		ePtr<eServiceEvent> event = new eServiceEvent;
		std::string filename = ref.path;
		filename.erase(filename.length()-2, 2);
		filename+="eit";
		if (!event->parseFrom(filename, (m_parser.m_ref.getTransportStreamID().get()<<16)|m_parser.m_ref.getOriginalNetworkID().get()))
		{
			evt = event;
			return 0;
		}
	}
	evt = 0;
	return -1;
}

class eDVBPVRServiceOfflineOperations: public iServiceOfflineOperations
{
	DECLARE_REF(eDVBPVRServiceOfflineOperations);
	eServiceReferenceDVB m_ref;
public:
	eDVBPVRServiceOfflineOperations(const eServiceReference &ref);
	
	RESULT deleteFromDisk(int simulate);
	RESULT getListOfFilenames(std::list<std::string> &);
	RESULT reindex();
};

DEFINE_REF(eDVBPVRServiceOfflineOperations);

eDVBPVRServiceOfflineOperations::eDVBPVRServiceOfflineOperations(const eServiceReference &ref): m_ref((const eServiceReferenceDVB&)ref)
{
}

RESULT eDVBPVRServiceOfflineOperations::deleteFromDisk(int simulate)
{
	if (simulate)
		return 0;
	else
	{
		std::list<std::string> res;
		if (getListOfFilenames(res))
			return -1;
		
		eBackgroundFileEraser *eraser = eBackgroundFileEraser::getInstance();
		if (!eraser)
			eDebug("FATAL !! can't get background file eraser");
		
		for (std::list<std::string>::iterator i(res.begin()); i != res.end(); ++i)
		{
			eDebug("Removing %s...", i->c_str());
			if (eraser)
				eraser->erase(i->c_str());
			else
				::unlink(i->c_str());
		}
		
		return 0;
	}
}

RESULT eDVBPVRServiceOfflineOperations::getListOfFilenames(std::list<std::string> &res)
{
	res.clear();
	res.push_back(m_ref.path);

// handling for old splitted recordings (enigma 1)
	char buf[255];
	int slice=1;
	while(true)
	{
		snprintf(buf, 255, "%s.%03d", m_ref.path.c_str(), slice++);
		struct stat s;
		if (stat(buf, &s) < 0)
			break;
		res.push_back(buf);
	}	

	res.push_back(m_ref.path + ".meta");
	res.push_back(m_ref.path + ".ap");
	res.push_back(m_ref.path + ".sc");
	res.push_back(m_ref.path + ".cuts");
	/* fisierul alaturat al unei inregistrari "decodeaza mai tarziu" (servicedvbrecord.cpp, scrieDecodare) */
	res.push_back(m_ref.path + ".hdsdecodare");
	std::string tmp = m_ref.path;
	tmp.erase(m_ref.path.length()-3);
	res.push_back(tmp + ".eit");
	return 0;
}

RESULT eDVBPVRServiceOfflineOperations::reindex()
{
	const char *filename = m_ref.path.c_str();
	eDebug("reindexing %s...", filename);

	eMPEGStreamInformation info;
	eMPEGStreamParserTS parser(info);
	
	info.startSave(filename);
	
	eRawFile f;
	
	int err = f.open(m_ref.path.c_str(), 0);
	if (err < 0)
		return -1;

	off_t offset = 0;
	off_t length = f.length();
	unsigned char buffer[188*256*4];
	while (1)
	{
		eDebug("at %08llx / %08llx (%d %%)", (unsigned long long)offset, (unsigned long long)length, (int)(offset * 100 / length));
		int r = f.read(offset, buffer, sizeof(buffer));
		if (!r)
			break;
		if (r < 0)
			return r;
		offset += r;
		parser.parseData(offset, buffer, r);
	}
	
	info.stopSave();
	f.close();
	
	return 0;
}

DEFINE_REF(eServiceFactoryDVB)

eServiceFactoryDVB::eServiceFactoryDVB()
{
	ePtr<eServiceCenter> sc;
	
	eServiceCenter::getPrivInstance(sc);
	if (sc)
	{
		std::list<std::string> extensions;
		extensions.push_back("ts");
		extensions.push_back("trp");
		sc->addServiceFactory(eServiceFactoryDVB::id, this, extensions);
	}

	m_StaticServiceDVBInfo = new eStaticServiceDVBInformation;
	m_StaticServiceDVBBouquetInfo = new eStaticServiceDVBBouquetInformation;
}

eServiceFactoryDVB::~eServiceFactoryDVB()
{
	ePtr<eServiceCenter> sc;
	
	eServiceCenter::getPrivInstance(sc);
	if (sc)
		sc->removeServiceFactory(eServiceFactoryDVB::id);
}

DEFINE_REF(eDVBServiceList);

eDVBServiceList::eDVBServiceList(const eServiceReference &parent): m_parent(parent), m_editing(false)
{
}

eDVBServiceList::~eDVBServiceList()
{
}

RESULT eDVBServiceList::startQuery()
{
	ePtr<iDVBChannelList> db;
	ePtr<eDVBResourceManager> res;
	
	int err;
	if ((err = eDVBResourceManager::getInstance(res)) != 0)
	{
		eDebug("no resource manager");
		return err;
	}
	if ((err = res->getChannelList(db)) != 0)
	{
		eDebug("no channel list");
		return err;
	}
	
	ePtr<eDVBChannelQuery> q;
	
	if (!m_parent.path.empty())
	{
		eDVBChannelQuery::compile(q, m_parent.path);
		if (!q)
		{
			eDebug("compile query failed");
			return err;
		}
	}
	
	if ((err = db->startQuery(m_query, q, m_parent)) != 0)
	{
		eDebug("startQuery failed");
		return err;
	}

	return 0;
}

RESULT eDVBServiceList::getContent(std::list<eServiceReference> &list, bool sorted)
{
	eServiceReferenceDVB ref;
	
	if (!m_query)
		return -1;

	while (!m_query->getNextResult(ref))
		list.push_back(ref);

	if (sorted)
		list.sort(iListableServiceCompare(this));

	return 0;
}

int hdsNumarCanale(const eServiceReference &ref, int maxRows)
{
	if (maxRows < 0)
		return -1;
	eServiceCenterPtr center;
	eServiceCenter::getPrivInstance(center);
	if (!center)
		return -1;
	ePtr<iListableService> list;
	if (center->list(ref, list) || !list)
		return -1;
	int count = 0, rows = 0;
	eServiceReference service;
	while ((!maxRows || rows < maxRows) && !list->getNext(service))
	{
		++rows;
		if (!(service.flags & (eServiceReference::isDirectory | eServiceReference::isMarker))
			|| (service.flags & eServiceReference::isNumberedMarker))
			++count;
	}
	return count;
}

//   The first argument of this function is a format string to specify the order and
//   the content of the returned list
//   useable format options are
//   R = Service Reference (as swig object .. this is very slow)
//   S = Service Reference (as python string object .. same as ref.toString())
//   C = Service Reference (as python string object .. same as ref.toCompareString())
//   N = Service Name (as python string object)
//   n = Short Service Name (short name brakets used) (as python string object)
//   when exactly one return value per service is selected in the format string,
//   then each value is directly a list entry
//   when more than one value is returned per service, then the list is a list of
//   python tuples
//   unknown format string chars are returned as python None values !
PyObject *eDVBServiceList::getContent(const char* format, bool sorted)
{
	ePyObject ret;
	std::list<eServiceReference> tmplist;
	int retcount=1;

	if (!format || !(retcount=strlen(format)))
		format = "R"; // just return service reference swig object ...

	if (!getContent(tmplist, sorted))
	{
		int services=tmplist.size();
		ePtr<iStaticServiceInformation> sptr;
		eServiceCenterPtr service_center;

		if (strchr(format, 'N') || strchr(format, 'n'))
			eServiceCenter::getPrivInstance(service_center);

		ret = PyList_New(services);
		std::list<eServiceReference>::iterator it(tmplist.begin());

		for (int cnt=0; cnt < services; ++cnt)
		{
			eServiceReference &ref=*it++;
			ePyObject tuple = retcount > 1 ? PyTuple_New(retcount) : ePyObject();
			for (int i=0; i < retcount; ++i)
			{
				ePyObject tmp;
				switch(format[i])
				{
				case 'R':  // service reference (swig)object
					tmp = NEW_eServiceReference(ref);
					break;
				case 'C':  // service reference compare string
					tmp = PyUnicode_FromString(ref.toCompareString().c_str());
					break;
				case 'S':  // service reference string
					tmp = PyUnicode_FromString(ref.toString().c_str());
					break;
				case 'N':  // service name
					if (service_center)
					{
						service_center->info(ref, sptr);
						if (sptr)
						{
							std::string name;
							sptr->getName(ref, name);

							// filter short name brakets
							size_t pos;
							while((pos = name.find("\xc2\x86")) != std::string::npos)
								name.erase(pos,2);
							while((pos = name.find("\xc2\x87")) != std::string::npos)
								name.erase(pos,2);

							if (name.length())
								tmp = PyUnicode_FromString(name.c_str());
						}
					}
					if (!tmp)
						tmp = PyUnicode_FromString("<n/a>");
					break;
				case 'n':  // short service name
					if (service_center)
					{
						service_center->info(ref, sptr);
						if (sptr)
						{
							std::string name;
							sptr->getName(ref, name);
							name = buildShortName(name);
							if (name.length())
								tmp = PyUnicode_FromString(name.c_str());
						}
					}
					if (!tmp)
						tmp = PyUnicode_FromString("<n/a>");
					break;
				default:
					if (tuple)
					{
						tmp = Py_None;
						Py_INCREF(Py_None);
					}
					break;
				}
				if (tmp)
				{
					if (tuple)
						PyTuple_SET_ITEM(tuple, i, tmp);
					else
						PyList_SET_ITEM(ret, cnt, tmp);
				}
			}
			if (tuple)
				PyList_SET_ITEM(ret, cnt, tuple);
		}
	}
	return ret ? (PyObject*)ret : (PyObject*)PyList_New(0);
}

/* Numaratoarea din Python (getContent "C" si "S", apoi parcurgerea) fara sirurile Python: aceleasi intrari, in
   aceeasi ordine (aceeasi interogare, nesortata); dupa primele limit intrari nu se mai numara; dosarele si marcajele
   (flags isDirectory/isMarker) nu se numara, afara de semnele numerotate (isNumberedMarker, ca in OE-Alliance); prima potrivire numarata da raspunsul. Egalitatea sirurilor "C" e
   operator==: toCompareString scrie tipul, cele 8 campuri si calea (fara flags si fara nume) intr-un fel din care se
   pot citi inapoi, iar PyUnicode_FromString (lib/python/python.h, "surrogateescape") pastreaza orice octet, deci doua
   siruri sunt egale numai cand referintele sunt egale. */
int eDVBServiceList::hdsChannelNumber(const eServiceReference &ref, int limit)
{
	if (!m_query)
		return 0; /* getContent da lista goala */
	eServiceReferenceDVB r;
	int i = 0, n = 0;
	while (!m_query->getNextResult(r))
	{
		if (i++ >= limit)
			break;
		/* a numbered marker (the place of a number the operator does not use) counts, as in OE-Alliance */
		if ((r.flags & (eServiceReference::isDirectory | eServiceReference::isMarker)) && !(r.flags & eServiceReference::isNumberedMarker))
			continue;
		++n;
		if ((const eServiceReference &)r == ref)
			return n;
	}
	return 0;
}

RESULT eDVBServiceList::getNext(eServiceReference &ref)
{
	if (!m_query)
		return -1;
	
	return m_query->getNextResult((eServiceReferenceDVB&)ref);
}

RESULT eDVBServiceList::startEdit(ePtr<iMutableServiceList> &res)
{
	res = 0;
	m_editing = false;
	if (m_parent.flags & eServiceReference::canDescent) // bouquet
	{
		ePtr<iDVBChannelList> db;
		ePtr<eDVBResourceManager> resm;

		if (eDVBResourceManager::getInstance(resm) || resm->getChannelList(db))
			return -1;

		eBouquet *bouquet = 0;
		if (db->getBouquet(m_parent, bouquet) != 0 || !bouquet)
			return -1;

		m_editing = true;
		res = this;
		
		return 0;
	}
	res = 0;
	return -1;
}

eBouquet *eDVBServiceList::editableBouquet()
{
	/* reloadBouquets and removeBouquet can invalidate the object between editor calls. */
	if (!m_editing)
		return 0;
	ePtr<iDVBChannelList> db;
	ePtr<eDVBResourceManager> resm;
	eBouquet *bouquet = 0;
	if (eDVBResourceManager::getInstance(resm) || resm->getChannelList(db) ||
		db->getBouquet(m_parent, bouquet))
		return 0;
	return bouquet;
}

RESULT eDVBServiceList::addService(eServiceReference &ref, eServiceReference before)
{
	eBouquet *m_bouquet = editableBouquet();
	if (!m_bouquet)
		return -1;
	return m_bouquet->addService(ref, before);
}

RESULT eDVBServiceList::removeService(eServiceReference &ref)
{
	eBouquet *m_bouquet = editableBouquet();
	if (!m_bouquet)
		return -1;
	return m_bouquet->removeService(ref);
}

RESULT eDVBServiceList::moveService(eServiceReference &ref, int pos)
{
	eBouquet *m_bouquet = editableBouquet();
	if (!m_bouquet)
		return -1;
	return m_bouquet->moveService(ref, pos);
}

RESULT eDVBServiceList::flushChanges()
{
	eBouquet *m_bouquet = editableBouquet();
	if (!m_bouquet)
		return -1;
	return m_bouquet->flushChanges();
}

RESULT eDVBServiceList::setListName(const std::string &name)
{
	eBouquet *m_bouquet = editableBouquet();
	if (!m_bouquet)
		return -1;
	return m_bouquet->setListName(name);
}

RESULT eServiceFactoryDVB::play(const eServiceReference &ref, ePtr<iPlayableService> &ptr)
{
	ePtr<eDVBService> service;
	int r = lookupService(service, ref);
	if (r)
		service = 0;
		// check resources...
	if (eFCCServiceManager::checkAvailable(ref))
		ptr = new eDVBServiceFCC(ref, service);
	else
		ptr = new eDVBServicePlay(ref, service);
	return 0;
}

RESULT eServiceFactoryDVB::record(const eServiceReference &ref, ePtr<iRecordableService> &ptr)
{
	if (ref.path.empty())
	{
		ptr = new eDVBServiceRecord((eServiceReferenceDVB&)ref);
		return 0;
	} else
	{
		ptr = 0;
		return -1;
	}
}

RESULT eServiceFactoryDVB::list(const eServiceReference &ref, ePtr<iListableService> &ptr)
{
	ePtr<eDVBServiceList> list = new eDVBServiceList(ref);
	if (list->startQuery())
	{
		ptr = 0;
		return -1;
	}
	
	ptr = list;
	return 0;
}

RESULT eServiceFactoryDVB::info(const eServiceReference &ref, ePtr<iStaticServiceInformation> &ptr)
{
	/* is a listable service? */
	if (ref.flags & eServiceReference::canDescent) // bouquet
	{
		if ( !ref.name.empty() )  // satellites or providers list
			ptr = m_StaticServiceDVBInfo;
		else // a dvb bouquet
			ptr = m_StaticServiceDVBBouquetInfo;
	}
	else if (!ref.path.empty()) /* do we have a PVR service? */
		ptr = new eStaticServiceDVBPVRInformation(ref);
	else // normal dvb service
	{
		ePtr<eDVBService> service;
		if (lookupService(service, ref)) // no eDVBService avail for this reference ( Linkage Services... )
			ptr = m_StaticServiceDVBInfo;
		else
			/* eDVBService has the iStaticServiceInformation interface, so we pass it here. */
			ptr = service;
	}
	return 0;
}

RESULT eServiceFactoryDVB::offlineOperations(const eServiceReference &ref, ePtr<iServiceOfflineOperations> &ptr)
{
	if (ref.path.empty())
	{
		ptr = 0;
		return -1;
	} else
	{
		ptr = new eDVBPVRServiceOfflineOperations(ref);
		return 0;
	}
}

RESULT eServiceFactoryDVB::lookupService(ePtr<eDVBService> &service, const eServiceReference &ref)
{
	if (!ref.path.empty()) // playback
	{
		eDVBMetaParser parser;
		int ret=parser.parseFile(ref.path);
		service = new eDVBService;
		if (!ret)
			eDVBDB::getInstance()->parseServiceData(service, parser.m_service_data);
	}
	else
	{
			// TODO: handle the listing itself
		// if (ref.... == -1) .. return "... bouquets ...";
		// could be also done in another serviceFactory (with seperate ID) to seperate actual services and lists
			// TODO: cache
		ePtr<iDVBChannelList> db;
		ePtr<eDVBResourceManager> res;
	
		int err;
		if ((err = eDVBResourceManager::getInstance(res)) != 0)
		{
			eDebug("no resource manager");
			return err;
		}
		if ((err = res->getChannelList(db)) != 0)
		{
			eDebug("no channel list");
			return err;
		}
	
		/* we are sure to have a ..DVB reference as the info() call was forwarded here according to it's ID. */
		if ((err = db->getService((eServiceReferenceDVB&)ref, service)) != 0)
		{
//			eDebug("getService failed!");
			return err;
		}
	}

	return 0;
}

eDVBServicePlay::eDVBServicePlay(const eServiceReference &ref, eDVBService *service):
	m_reference(ref), m_dvb_service(service), m_have_video_pid(0), m_is_paused(0)
{
	hdsSpeechChanged();
	m_is_primary = 1;
	m_hds_video_target = 0;
	m_is_pvr = !m_reference.path.empty();
	m_is_stream = m_is_pvr && eHdsFluxHttp::accepts(m_reference.path);
	/* an address this image cannot read on the DVB path (https://, rtsp://...): one line in the log (only the scheme,
	   the rest can hold a user and a password), otherwise the channel stays black without a trace */
	if (m_is_pvr && !m_is_stream && m_reference.path.find("://") != std::string::npos)
		eDebug("[eDVBServicePlay] type 1 with a %s address: not readable here (only http://), use type 4097",
			m_reference.path.substr(0, m_reference.path.find("://")).c_str());

	m_timeshift_enabled = m_timeshift_active = 0, m_timeshift_changed = 0;
	m_skipmode = m_fastforward = m_slowmotion = 0;
	m_soft_active = m_soft_proba = false;
	/* SoftCSA: a softcam connecting after this service started (at every start of the interface the channel starts first)
	   gets the service a session then, without a zap */
	if (eDVBCAHandler::getInstance())
		m_softcam_connected = eDVBCAHandler::getInstance()->softcamConnected.connect(
			sigc::mem_fun(*this, &eDVBServicePlay::softCsaProgram));
	
	CONNECT(m_service_handler.serviceEvent, eDVBServicePlay::serviceEvent);
	CONNECT(m_service_handler.infoLiveReady, eDVBServicePlay::hdsInfoLiveReady);
	CONNECT(m_service_handler.etapaZap, eDVBServicePlay::hdsEtapaZap);
	CONNECT(m_service_handler_timeshift.serviceEvent, eDVBServicePlay::serviceEventTimeshift);
	CONNECT(m_event_handler.m_eit_changed, eDVBServicePlay::gotNewEvent);

	m_cuesheet_changed = 0;
	m_cutlist_enabled = 1;
	
	m_subtitle_widget = 0;
	
	m_tune_state = -1;
	m_hds_sunet_procesor = m_hds_poza_radio = false;
	m_hds_sunet_cedat = false;
	m_hds_amana_gui = m_hds_seekable_amana = false;
	m_hds_tuned_amana = false;
	m_hds_ceas_erori = 0;
	m_hds_ceas_imagine = eTimer::create(eApp);
	CONNECT(m_hds_ceas_imagine->timeout, eDVBServicePlay::hdsCeasImagine);
	m_hds_radio_asteapta = m_hds_radio_decoder_amanat = m_hds_radio_seekable_amanat = m_hds_radio_renunta = false;
	m_hds_radio_de_la = 0;
	m_hds_radio_eliberare = eTimer::create(eApp);
	CONNECT(m_hds_radio_eliberare->timeout, eDVBServicePlay::hdsRadioEliberat);
#if HAVE_HISILICON
	m_hds_negru_incercari = 0;
	m_hds_negru_timer = eTimer::create(eApp);
	CONNECT(m_hds_negru_timer->timeout, eDVBServicePlay::hdsEcranNegru);
#endif
	/* jurnalul zap-ului: PTS-ul video al decodorului, citit de doua ori dupa evenimentul video (sau la FARA_IMAGINE_MS
	   fara eveniment): numai un PTS care se misca inseamna imagine (11.11.2026: pe un canal nedescifrat evenimentul vine
	   fara nicio imagine). Fara /proc/stb/video/zapmode (pe HiSilicon poate da Oops in nucleu). */
	m_hds_zap.verificare([](void *p, long long &pts) -> bool {
		eDVBServicePlay *s = static_cast<eDVBServicePlay *>(p);
		pts_t v = 0;
		if (!s->m_decoder || s->m_decoder->getPTS(1, v))
			return false;
		pts = v;
		return true;
	}, this);

	m_subtitle_sync_timer = eTimer::create(eApp);

	CONNECT(m_subtitle_sync_timer->timeout, eDVBServicePlay::checkSubtitleTiming);
	m_subtitle_liniste_pana_ms = 0;
	m_subtitle_fara_pts_de_la_ms = 0;
	m_native_subtitle_delay_ms = 0;

	m_external_active = -1;
	m_subtitle_delay_ms = 0;
	m_subtitle_speed = 1.0;
	m_external_timeshift = 0;
	m_external_timer = eTimer::create(eApp);
	CONNECT(m_external_timer->timeout, eDVBServicePlay::externalTick);
}

eDVBServicePlay::~eDVBServicePlay()
{
	if (m_hds_ca_start_timer)
		m_hds_ca_start_timer->stop();
	m_hds_radio_eliberare->stop();
	/* the counting recorder of the bitrate (HiSilicon, encrypted) and its /dev/null, should stop() not have run */
	releaseRecorderBitrate();
#if HAVE_HISILICON
	m_hds_negru_timer->stop();
#endif
	if (m_is_primary && eHdsEgalizator::existent())
		eHdsEgalizator::existent()->serviciuOprit(this);
#if HAVE_HISILICON
	/* numai serviciul care a taiat pista (m_hds_sunet_procesor, sters de stop()): un serviciu vechi distrus dupa ce
	   altul a preluat sunetul nu reda pista placii peste egalizatorul celui nou (vezi selectAudioStream) */
	if (m_is_primary && m_hds_sunet_procesor)
		eDVBVolumecontrol::getInstance()->setPistaPlaciiTacuta(false);
#endif
	if (m_is_pvr && !m_is_stream)
	{
		eDVBMetaParser meta;
		int ret=meta.parseFile(m_reference.path);
		if (!ret)
		{
			char tmp[255];
			meta.m_service_data="";
			sprintf(tmp, "f:%x", m_dvb_service->m_flags);
			meta.m_service_data += tmp;
			// cached pids
			for (int x=0; x < eDVBService::cacheMax; ++x)
			{
				int entry = m_dvb_service->getCacheEntry((eDVBService::cacheID)x);
				if (entry != -1)
				{
					sprintf(tmp, ",c:%02d%04x", x, entry);
					meta.m_service_data += tmp;
				}
			}
			meta.updateMeta(m_reference.path);
		}
	}
	delete m_subtitle_widget;
}

void eDVBServicePlay::gotNewEvent()
{
#if 0
		// debug only
	ePtr<eServiceEvent> m_event_now, m_event_next;
	getEvent(m_event_now, 0);
	getEvent(m_event_next, 1);

	if (m_event_now)
		eDebug("now running: %s (%d seconds :)", m_event_now->m_event_name.c_str(), m_event_now->m_duration);
	if (m_event_next)
		eDebug("next running: %s (%d seconds :)", m_event_next->m_event_name.c_str(), m_event_next->m_duration);
#endif
	m_event((iPlayableService*)this, evUpdatedEventInfo);
}

void eDVBServicePlay::serviceEvent(int event)
{
	if (event == eDVBServicePMTHandler::eventHBBTVInfo)
	{
		/* AIT-ul HbbTV: nu e o stare a acordarii, deci sDVBState ramane a PMT-ului */
		m_event((iPlayableService*)this, evHBBTVInfo);
		return;
	}
	m_tune_state = event;
	if (m_is_primary && !m_is_pvr && !m_is_stream &&
		(event == eDVBServicePMTHandler::eventTuned || event == eDVBServicePMTHandler::eventTuneFailed))
	{
		eUsePtr<iDVBChannel> channel;
		ePtr<iDVBFrontend> fe;
		if (!m_service_handler.getChannel(channel) && channel && !channel->getFrontend(fe) && fe)
			m_hds_zap.acordare(static_cast<eDVBFrontend*>(fe.operator->())->hdsTimpiZap());
	}
	m_hds_zap.eveniment(event, event == eDVBServicePMTHandler::eventTuned ?
		getFrontendInfo(iDVBFrontend_ENUMS::frontendNumber) :
		event == eDVBServicePMTHandler::eventMisconfiguration ? m_service_handler.hdsAlocare() : -1);

	switch (event)
	{
	case eDVBServicePMTHandler::eventTuned:
	{
		ePtr<iDVBDemux> m_demux;
		if (!m_service_handler.getDataDemux(m_demux))
		{
			eServiceReferenceDVB &ref = (eServiceReferenceDVB&) m_reference;
			int sid = ref.getParentServiceID().get();
			if (!sid)
				sid = ref.getServiceID().get();
			if ( ref.getParentTransportStreamID().get() &&
				ref.getParentTransportStreamID() != ref.getTransportStreamID() )
				m_event_handler.startOther(m_demux, sid);
			else
				m_event_handler.start(m_demux, sid);
		}
		/* Programul din cache poate porni fara Python. Ascultatorii acordarii vin dupa decodor si CA PMT,
		   inaintea celorlalte notificari live; fara program, acordarea se anunta imediat. */
		m_hds_tuned_amana = false;
		if (m_demux && m_is_primary && !m_is_pvr && !m_is_stream && !m_timeshift_enabled && !m_timeshift_active &&
			eDVBFrontend::hdsZapRapid())
		{
			eDVBServicePMTHandler::program p;
			m_hds_tuned_amana = !m_service_handler.getProgramInfo(p) &&
				(!p.videoStreams.empty() || !p.audioStreams.empty());
		}
		if (!m_hds_tuned_amana)
			m_event((iPlayableService*)this, evTunedIn);
		break;
	}
	case eDVBServicePMTHandler::eventNoResources:
	case eDVBServicePMTHandler::eventNoPAT:
	case eDVBServicePMTHandler::eventNoPATEntry:
	case eDVBServicePMTHandler::eventNoPMT:
	case eDVBServicePMTHandler::eventTuneFailed:
	case eDVBServicePMTHandler::eventMisconfiguration:
	{
		eDebug("DVB service failed to tune - error %d", event);
		/* On boards with an integrated player two consecutive tune failures
		   can deadlock the driver on the second still picture. Leave video0
		   alone and let the OSD handle the failure, including before a scan. */
#if HAVE_HISILICON
#ifndef HDS_TUNE_FAILURE_OSD
		m_hds_negru_incercari = 0;
		hdsEcranNegru();
#endif
#endif
		m_event((iPlayableService*)this, evTuneFailed);
		break;
	}
	case eDVBServicePMTHandler::eventNewProgramInfo:
	{
		if (!m_timeshift_active)
			hdsSpeechChanged();
		eDebug("eventNewProgramInfo %d %d", m_timeshift_enabled, m_timeshift_active);
		m_hds_amana_gui = m_is_primary && !m_is_pvr && !m_is_stream &&
			!m_timeshift_enabled && !m_timeshift_active;
		if (m_timeshift_enabled)
			updateTimeshiftPids();
		if (!m_timeshift_active)
		{
			softCsaProgram();
			updateDecoder();
		}
		m_hds_amana_gui = false;
		if (m_first_program_info & 1 && m_is_pvr && !m_is_stream)
		{
			m_first_program_info &= ~1;
			seekTo(0);
		}
		if (!m_timeshift_active)
		{
			/* live: evUpdatedInfo and evNewProgramInfo come later, in hdsInfoLiveReady */
			if (m_is_primary && !m_is_pvr && !m_is_stream && !m_timeshift_enabled)
				m_service_handler.amanaInfoLive();
			else
			{
				m_event((iPlayableService*)this, evUpdatedInfo);
				m_event((iPlayableService*)this, evNewProgramInfo);
			}
		}
		else /* as in OE-Alliance: the PMT is new even while the timeshift plays */
			m_event((iPlayableService*)this, evNewProgramInfo);
		break;
	}
	case eDVBServicePMTHandler::eventPreStart:
		loadCuesheet();
		break;
	case eDVBServicePMTHandler::eventEOF:
		m_event((iPlayableService*)this, evEOF);
		break;
	case eDVBServicePMTHandler::eventSOF:
		m_event((iPlayableService*)this, evSOF);
		break;
	}
}

void eDVBServicePlay::hdsInfoLiveReady()
{
	ePtr<eDVBServicePlay> keep(this);
	m_hds_zap.programGata();
	if (m_is_primary && !m_is_pvr && !m_is_stream && !m_timeshift_enabled && !m_timeshift_active)
	{
		if (m_hds_tuned_amana)
		{
			m_hds_tuned_amana = false;
			m_event((iPlayableService*)this, evTunedIn);
			/* Un ascultator al acordarii poate opri canalul sau cere altul. */
			eUsePtr<iDVBChannel> channel;
			if (m_service_handler.getChannel(channel) || !channel)
				return;
		}
		if (m_hds_seekable_amana)
		{
			m_hds_seekable_amana = false;
			m_event((iPlayableService*)this, evSeekableStatusChanged);
			/* Un ascultator poate opri serviciul sau poate cere alt zap. */
			eUsePtr<iDVBChannel> channel;
			if (m_service_handler.getChannel(channel) || !channel)
				return;
		}
		m_event((iPlayableService*)this, evUpdatedInfo);
		/* OE-Alliance order: evNewProgramInfo right after evUpdatedInfo (the themes reread the tuner data on it); a
		   listener of evUpdatedInfo may have stopped the service */
		eUsePtr<iDVBChannel> channel;
		if (m_service_handler.getChannel(channel) || !channel)
			return;
		m_event((iPlayableService*)this, evNewProgramInfo);
	}
}

void eDVBServicePlay::hdsEtapaZap(int etapa, long long t)
{
	m_hds_zap.marcaj(etapa == eDVBServicePMTHandler::zapPmtPrimit ?
		hdsjzap::Zap::PMT_PRIMIT : hdsjzap::Zap::CA_PMT_TRIMIS, t);
}

void eDVBServicePlay::serviceEventTimeshift(int event)
{
	switch (event)
	{
	case eDVBServicePMTHandler::eventNewProgramInfo:
		eDebug("eventNewProgramInfo TS");
		if (m_timeshift_active)
		{
			hdsSpeechChanged();
			updateDecoder();
			if (m_first_program_info & 2)
			{
				if (m_slowmotion)
				{
					eDebug("re-apply slowmotion after timeshift file change");
					m_decoder->setSlowMotion(m_slowmotion);
				}
				if (m_fastforward)
				{
					eDebug("re-apply skip %d, ratio %d after timeshift file change", m_skipmode, m_fastforward);
					if (m_skipmode)
						m_cue->setSkipmode(m_skipmode * 90000); /* convert to 90000 per second */
					if (m_fastforward != 1)
						m_decoder->setFastForward(m_fastforward);
					else
						m_decoder->setTrickmode();
				}
				else
					seekTo(0);
				m_first_program_info &= ~2;
			}
			m_event((iPlayableService*)this, evUpdatedInfo);
		}
		break;
	case eDVBServicePMTHandler::eventSOF:
#if 0
		if (!m_timeshift_file_next.empty())
		{
			eDebug("timeshift SOF, switch to next file");
			m_decoder->pause();

			m_first_program_info |= 2;

			eServiceReferenceDVB r = (eServiceReferenceDVB&)m_reference;
			r.path = m_timeshift_file_next;

			/* free the timeshift service handler, we need the resources */
			m_service_handler_timeshift.free();
			resetTimeshift(1);

			if (m_skipmode < 0)
				m_cue->seekTo(0, -1000);
			ePtr<iTsSource> source = createTsSource(r);
			m_service_handler_timeshift.tuneExt(r, 1, source, r.path.c_str(), m_cue, 0, m_dvb_service); /* use the decoder demux for everything */

			m_event((iPlayableService*)this, evUser+1);
		}
		else
#endif
			m_event((iPlayableService*)this, evSOF);
		break;
	case eDVBServicePMTHandler::eventEOF:
		if ((!m_is_paused) && (m_skipmode >= 0))
		{
			if (m_timeshift_file_next.empty())
			{
				eDebug("timeshift EOF, so let's go live");
				switchToLive();
			}
			else
			{
				eDebug("timeshift EOF, switch to next file");

				m_first_program_info |= 2;

				eServiceReferenceDVB r = (eServiceReferenceDVB&)m_reference;
				r.path = m_timeshift_file_next;

				/* free the timeshift service handler, we need the resources */
				m_service_handler_timeshift.free();
				resetTimeshift(1);

				ePtr<iTsSource> source = createTsSource(r);
				m_service_handler_timeshift.tuneExt(r, 1, source, m_timeshift_file_next.c_str(), m_cue, 0, m_dvb_service); /* use the decoder demux for everything */

				m_event((iPlayableService*)this, evUser+1);
			}
		}
		break;
	}
}

RESULT eDVBServicePlay::start()
{
	m_hds_speech_started = true;
	hdsSpeechChanged();
	if (m_hds_ca_start_timer)
		m_hds_ca_start_timer->stop();
	m_hds_ca_start_armed = m_hds_ca_start_checked = m_hds_ca_start_done = false;
	m_hds_ca_start_pts = 0;
	eServiceReferenceDVB service = (eServiceReferenceDVB&)m_reference;

		/* in pvr mode, we only want to use one demux. in tv mode, we're using 
		   two (one for decoding, one for data source), as we must be prepared
		   to start recording from the data demux. */
	if (m_is_pvr && !m_is_stream)
	{
		eDVBMetaParser meta;
		if (!meta.parseFile(m_reference.path))
		{
			service = meta.m_ref;
			service.path = m_reference.path;
		}
		m_cue = new eCueSheet();
	}
	else
		m_event(this, evStart);	/* a stream starts like a channel: no cue sheet, so the push thread never seeks */

	m_first_program_info = 1;
	m_soft_cw_after_ms = hdsjurnal::monotonMs();
		/* jurnalul zap: canalele de pe tuner si, dintre fluxuri, numai releul T2-MI local (hdsreleut2.h); fluxurile de
		   internet raman afara */
	m_hds_zap.pornire(service, !m_is_pvr && m_is_primary && (!m_is_stream || hdsEsteReleuT2(service.path)));
	ePtr<iTsSource> source = createTsSource(service);
		/* AIT-ul HbbTV numai pe canalul viu din fereastra principala (nu la fisiere, fluxuri, PiP) si numai cu HbbTV
		   pornit din setari (0.2.8, setarea principala "HbbTV", config.plugins.hdsnavigator.hbbtv, PORNITA din fabrica din 09.11.2026):
		   oprita, niciun filtru de sectiuni pentru AIT; o cheie lipsa sau necitita lasa HbbTV pornit, ca din fabrica */
	/* HBC1112A: regula e in lib/dvb/hdshbbtvpermis.h (modul sigur = niciodata; cheia lipsa din interfata = alegerea din
	   fisierul settings; inainte cheia lipsa sau scrisa altfel decat "False" lasa AIT-ul citit si cu HbbTV oprit) */
	bool cu_hbbtv = false;
	if (!m_is_pvr && m_is_primary)
	{
		std::string hbbtv_setare;
		bool citita = ePythonConfigQuery::getConfigValue("config.plugins.hdsnavigator.hbbtv", hbbtv_setare) == 0;
		cu_hbbtv = hdshbbtvpermis::citesteAit(citita, hbbtv_setare,
			(citita && !hbbtv_setare.empty()) ? std::string() : hdshbbtvpermis::citesteSettings(), getenv("HDS_MOD_SIGUR"));
	}
	m_service_handler.setAITReading(cu_hbbtv);
		/* CA PMT-ul din memorie la zap (lib/dvb/pmt.h, m_ca_din_memorie): numai canalul viu din fereastra principala;
		   inregistrarile, PiP-ul si fisierele raman pe drumul obisnuit (dupa PAT si PMT) */
	m_service_handler.setCaDinMemorie(!m_is_pvr && m_is_primary);
	{
		/* HDSatelit (urma motorului): cine a cerut acordarea si pentru ce canal */
		std::string hds_ref = m_reference.toString();
		hdsurma::Motiv hds_motiv(m_is_primary ? "televizor" : "a doua fereastra", hds_ref.c_str());
		m_service_handler.tuneExt(service, m_is_pvr, source, service.path.c_str(), m_cue, false, m_dvb_service);
	}

	if (m_is_pvr && !m_is_stream)
	{
		/* inject EIT if there is a stored one */
		std::string filename = service.path;
		filename.erase(filename.length()-2, 2);
		filename+="eit";
		ePtr<eServiceEvent> event = new eServiceEvent;
		if (!event->parseFrom(filename, (service.getTransportStreamID().get()<<16)|service.getOriginalNetworkID().get()))
		{
			ePtr<eServiceEvent> empty;
			m_event_handler.inject(event, 0);
			m_event_handler.inject(empty, 1);
		}
		m_event(this, evStart);
	}
	return 0;
}

RESULT eDVBServicePlay::stop()
{
	hdsStopSpeechPES();
	m_hds_speech_started = false;
	hdsSpeechChanged();
	if (m_hds_ca_start_timer)
		m_hds_ca_start_timer->stop();
	m_hds_ca_start_done = true;
	m_hds_http = 0;
	/* the bitrate counters give their demux filters back (and their threads end) before the handlers go */
	releaseLiveBitrate();
	/* egalizatorul din procesor lasa demultiplexorul si placa de sunet inaintea serviciului */
	if (m_is_primary && eHdsEgalizator::existent())
		eHdsEgalizator::existent()->serviciuOprit(this);
#if HAVE_HISILICON
	/* pista placii redata: urmatorul serviciu (canal, film, radio pe flux) foloseste acelasi decodor de sunet */
	if (m_is_primary && m_hds_sunet_procesor)
		eDVBVolumecontrol::getInstance()->setPistaPlaciiTacuta(false);
#endif
	m_hds_sunet_procesor = false;
	m_hds_ceas_imagine->stop();
	m_hds_radio_eliberare->stop();
	m_hds_radio_asteapta = m_hds_radio_decoder_amanat = m_hds_radio_seekable_amanat = false;
#if HAVE_HISILICON
	hdsEcranNegruOprit();
#endif
	m_hds_zap.oprire();
	m_hds_amana_gui = m_hds_seekable_amana = false;
	m_hds_tuned_amana = false;

		/* add bookmark for last play position */
	if (m_is_pvr && !m_is_stream)
	{
		pts_t play_position, length;
		if (!getPlayPosition(play_position))
		{
				/* remove last position */
			for (std::multiset<struct cueEntry>::iterator i(m_cue_entries.begin()); i != m_cue_entries.end();)
			{
				if (i->what == 3) /* current play position */
				{
					m_cue_entries.erase(i);
					i = m_cue_entries.begin();
					continue;
				} else
					++i;
			}
			
			if (getLength(length))
				length = 0;
			
			if (length)
			{
				m_cue_entries.insert(cueEntry(play_position, 3)); /* last play position */
			}
			m_cuesheet_changed = 1;
		}
	}

	stopTimeshift(); /* in case timeshift was enabled, remove buffer etc. */

	/* Un plugin poate pastra serviciul oprit. Eliberam acum decodorul,
	   fara comenzi audio intarziate peste canalul urmator. */
	m_subtitle_sync_timer->stop();
	m_external_timer->stop();
	m_external_active = -1;
	m_external_shown.clear();
	m_subtitle_pages.clear();
	m_dvb_subtitle_pages.clear();
	delete m_subtitle_widget;
	m_subtitle_widget = 0;
	resetTimeshift(0);
	softCsaStop();

	m_service_handler_timeshift.free();
	m_service_handler.free();
	
	if (m_is_pvr && !m_is_stream && m_cuesheet_changed)
	{
		struct stat s;
				/* save cuesheet only when main file is accessible. */
		if (!::stat(m_reference.path.c_str(), &s))
			saveCuesheet();
	}
	m_event((iPlayableService*)this, evStopped);
	return 0;
}

RESULT eDVBServicePlay::setTarget(int target)
{
	/* Keep the legacy 0/1 targets; additional windows need distinct decoders. */
	if (target < 0 || target > 3 || ((target > 1 || m_hds_video_target > 1) && m_decoder && target != m_hds_video_target))
		return -1;
#if HAVE_DVB_API_VERSION < 3
	if (target > 1)
		return -1;
#endif
	m_hds_video_target = target;
	m_is_primary = !target;
	return 0;
}

RESULT eDVBServicePlay::connectEvent(const sigc::slot<void(iPlayableService*, int)> &event, ePtr<eConnection> &connection)
{
	connection = new eConnection((iPlayableService*)this, m_event.connect(event));
	return 0;
}

RESULT eDVBServicePlay::pause(ePtr<iPauseableService> &ptr)
{
		/* note: we check for timeshift to be enabled,
		   not neccessary active. if you pause when timeshift
		   is not active, you should activate it when unpausing */
	if ((!m_is_pvr || m_is_stream) && (!m_timeshift_enabled))
	{
		ptr = 0;
		return -1;
	}

	ptr = this;
	return 0;
}

RESULT eDVBServicePlay::setSlowMotion(int ratio)
{
	ASSERT(ratio); /* The API changed: instead of calling setSlowMotion(0), call play! */
	eDebug("eDVBServicePlay::setSlowMotion(%d)", ratio);
	playbackPaused(false);
	setFastForward_internal(0);
	if (m_decoder)
	{
		m_slowmotion = ratio;
		return m_decoder->setSlowMotion(ratio);
	}
	else
		return -1;
}

RESULT eDVBServicePlay::setFastForward(int ratio)
{
	eDebug("eDVBServicePlay::setFastForward(%d)", ratio);
	ASSERT(ratio);
	playbackPaused(false);
	return setFastForward_internal(ratio);
}

void eDVBServicePlay::playbackPaused(bool paused)
{
	/* only a playback from a file: a recording, or the timeshift buffer while it plays (not a stream from the network) */
	if (!m_timeshift_active && !(m_is_pvr && !m_is_stream))
		return;
	ePtr<iDVBPVRChannel> pvr_channel;
	if (!(m_timeshift_active ? m_service_handler_timeshift : m_service_handler).getPVRChannel(pvr_channel) && pvr_channel)
		pvr_channel->setPlaybackPaused(paused);
}

void eDVBServicePlay::playbackTrick(bool trick)
{
	/* same playbacks as playbackPaused: winding (fast forward, rewind) or normal play, for the end of a growing file */
	if (!m_timeshift_active && !(m_is_pvr && !m_is_stream))
		return;
	ePtr<iDVBPVRChannel> pvr_channel;
	if (!(m_timeshift_active ? m_service_handler_timeshift : m_service_handler).getPVRChannel(pvr_channel) && pvr_channel)
		pvr_channel->setPlaybackTrick(trick);
}

RESULT eDVBServicePlay::setFastForward_internal(int ratio, bool final_seek)
{
	int skipmode, ffratio, ret = 0;
	pts_t pos=0;

	if (ratio > 8)
	{
		skipmode = ratio;
		ffratio = 1;
	} else if (ratio > 0)
	{
		skipmode = 0;
		ffratio = ratio;
	} else if (!ratio)
	{
		skipmode = 0;
		ffratio = 0;
	} else // if (ratio < 0)
	{
		skipmode = ratio;
		ffratio = 1;
	}

	if (m_skipmode != skipmode)
	{
		eDebug("setting cue skipmode to %d", skipmode);
		if (m_cue)
			m_cue->setSkipmode(skipmode * 90000); /* convert to 90000 per second */
	}

	m_skipmode = skipmode;

	if (final_seek)
	{
		/* call first: the order of evaluation of function arguments is unspecified */
		int ret = getPlayPosition(pos);
		eDebug("trickplay stopped .. ret %d, pos %lld", ret, (long long)pos);
	}

	m_fastforward = ffratio;
	/* winding: skip mode (above 8x, rewind) or the fast forward of the decoder (2x to 8x) */
	playbackTrick(skipmode != 0 || ffratio > 1);

	if (!m_decoder)
		return -1;

	if (ffratio == 0)
		; /* return m_decoder->play(); is done in caller*/
	else if (ffratio != 1)
		ret = m_decoder->setFastForward(ffratio);
	else
		ret = m_decoder->setTrickmode();

	if (pos)
		eDebug("final seek after trickplay ret %d", seekTo(pos));

	return ret;
}

RESULT eDVBServicePlay::seek(ePtr<iSeekableService> &ptr)
{
	if ((m_is_pvr && !m_is_stream) || m_timeshift_enabled)
	{
		ptr = this;
		return 0;
	}
	
	ptr = 0;
	return -1;
}

	/* TODO: when timeshift is enabled but not active, this doesn't work. */
RESULT eDVBServicePlay::getLength(pts_t &len)
{
	ePtr<iDVBPVRChannel> pvr_channel;
	
	if ((m_timeshift_enabled ? m_service_handler_timeshift : m_service_handler).getPVRChannel(pvr_channel))
		return -1;
	
	return pvr_channel->getLength(len);
}

RESULT eDVBServicePlay::pause()
{
	eDebug("eDVBServicePlay::pause");
	setFastForward_internal(0, m_slowmotion || m_fastforward > 1);
	if (m_decoder)
	{
		m_slowmotion = 0;
		m_is_paused = 1;
		/* the subtitles wait in their queue while paused (checkSubtitleTiming, hdssubtitraresincron.h) */
		m_subtitle_sync_timer->stop();
		/* sunetul trecut prin egalizatorul din procesor se opreste odata cu decodorul placii */
		if (m_is_primary && eHdsEgalizator::existent() && (m_hds_sunet_procesor ||
			eHdsEgalizator::existent()->vreaCeasImagine(this)))
			eHdsEgalizator::existent()->pauza(this, true);
		if (m_soft_decoder)
			m_soft_decoder->setPaused(true);
		playbackPaused(true);
		return m_decoder->pause();
	} else
		return -1;
}

RESULT eDVBServicePlay::unpause()
{
	eDebug("eDVBServicePlay::unpause");
	setFastForward_internal(0, m_slowmotion || m_fastforward > 1);
	if (m_decoder)
	{
		m_slowmotion = 0;
		m_is_paused = 0;
		if (m_soft_decoder)
			m_soft_decoder->setPaused(false);
		playbackPaused(false);
		RESULT r = m_decoder->play();
		/* dupa pauza, egalizatorul alege din nou pista (sunetul prin procesor, daca e cazul) */
		if (m_is_primary && eHdsEgalizator::existent())
			eHdsEgalizator::existent()->pauza(this, false);
		/* the subtitles that waited go on, after a short quiet time (a timeshift decoder paused before its first
		   picture can still give the PTS of the stream before) */
		hdsSubtitrareLiniste(hdssub::LINISTE_PLAY_MS);
		return r;
	} else
		return -1;
}

RESULT eDVBServicePlay::seekTo(pts_t to)
{
	eDebug("eDVBServicePlay::seekTo: jump %lld", (long long)to);
	
	if (!m_decode_demux)
		return -1;

	ePtr<iDVBPVRChannel> pvr_channel;
	
	if ((m_timeshift_enabled ? m_service_handler_timeshift : m_service_handler).getPVRChannel(pvr_channel))
		return -1;
	
	if (!m_cue)
		return -1;
	
	m_cue->seekTo(0, to);
	hdsSpeechChanged();
	m_dvb_subtitle_pages.clear();
	m_subtitle_pages.clear();
	hdsSubtitrareLiniste(hdssub::LINISTE_PORNIRE_MS);

	return 0;
}

RESULT eDVBServicePlay::seekRelative(int direction, pts_t to)
{
	eDebug("eDVBServicePlay::seekRelative: jump %d, %lld", direction, (long long)to);
	
	if (!m_decode_demux)
		return -1;

	ePtr<iDVBPVRChannel> pvr_channel;
	
	if ((m_timeshift_enabled ? m_service_handler_timeshift : m_service_handler).getPVRChannel(pvr_channel))
		return -1;
	
	int mode = 1;
	
			/* HACK until we have skip-AP api */
	if ((to > 0) && (to < 100))
		mode = 2;
	
	to *= direction;
	
	if (!m_cue)
		return 0;
	
	m_cue->seekTo(mode, to);
	hdsSpeechChanged();
	m_dvb_subtitle_pages.clear();
	m_subtitle_pages.clear();
	hdsSubtitrareLiniste(hdssub::LINISTE_PORNIRE_MS);
	return 0;
}

RESULT eDVBServicePlay::getPlayPosition(pts_t &pos)
{
	ePtr<iDVBPVRChannel> pvr_channel;
	
	if (!m_decode_demux)
		return -1;
	
	if ((m_timeshift_enabled ? m_service_handler_timeshift : m_service_handler).getPVRChannel(pvr_channel))
		return -1;
	
	int r = 0;

		/* if there is a decoder, use audio or video PTS */
	if (m_decoder)
	{
		r = m_decoder->getPTS(0, pos);
		if (r)
			return r;
	}
	
		/* fixup */
	return pvr_channel->getCurrentPosition(m_decode_demux, pos, m_decoder ? 1 : 0);
}

RESULT eDVBServicePlay::setTrickmode(int trick)
{
		/* currently unimplemented */
	return -1;
}

RESULT eDVBServicePlay::isCurrentlySeekable()
{
	int ret = 0;
	if (m_decoder)
	{
		ret = ((m_is_pvr && !m_is_stream) || m_timeshift_active) ? 3 : 0; // fast forward/backward possible and seeking possible
		if (m_decoder->getVideoProgressive() == -1)
			ret &= ~2;
	}
	return ret;
}

RESULT eDVBServicePlay::frontendInfo(ePtr<iFrontendInformation> &ptr)
{
	ptr = this;
	return 0;
}

RESULT eDVBServicePlay::info(ePtr<iServiceInformation> &ptr)
{
	ptr = this;
	return 0;
}

RESULT eDVBServicePlay::audioChannel(ePtr<iAudioChannelSelection> &ptr)
{
	ptr = this;
	return 0;
}

RESULT eDVBServicePlay::audioTracks(ePtr<iAudioTrackSelection> &ptr)
{
	ptr = this;
	return 0;
}

RESULT eDVBServicePlay::subServices(ePtr<iSubserviceList> &ptr)
{
	ptr = this;
	return 0;
}

RESULT eDVBServicePlay::timeshift(ePtr<iTimeshiftService> &ptr)
{
	ptr = 0;
	if (m_have_video_pid &&  // HACK !!! FIXMEE !! temporary no timeshift on radio services !!
		(m_timeshift_enabled || !m_is_pvr))
	{
		// Citirea starii nu cere disc; stocarea se verifica numai la pornirea pauzei.

		ptr = this;
		return 0;
	}
	return -1;
}

RESULT eDVBServicePlay::cueSheet(ePtr<iCueSheet> &ptr)
{
	if (m_is_pvr && !m_is_stream)
	{
		ptr = this;
		return 0;
	}
	ptr = 0;
	return -1;
}

RESULT eDVBServicePlay::subtitle(ePtr<iSubtitleOutput> &ptr)
{
	ptr = this;
	return 0;
}

RESULT eDVBServicePlay::audioDelay(ePtr<iAudioDelay> &ptr)
{
	ptr = this;
	return 0;
}

RESULT eDVBServicePlay::rdsDecoder(ePtr<iRdsDecoder> &ptr)
{
	ptr = this;
	return 0;
}

RESULT eDVBServicePlay::getName(std::string &name)
{
	if (m_is_stream && !m_reference.name.empty())
	{
		name = m_reference.name;
		return 0;
	}
	if (m_is_pvr)
	{
		ePtr<iStaticServiceInformation> i = new eStaticServiceDVBPVRInformation(m_reference);
		return i->getName(m_reference, name);
	}
	else if (m_dvb_service)
	{
		m_dvb_service->getName(m_reference, name);
		if (name.empty())
			name = "(...)";
	}
	else if (!m_reference.name.empty())
		eStaticServiceDVBInformation().getName(m_reference, name);
	else
		name = "DVB service";
	return 0;
}

RESULT eDVBServicePlay::getEvent(ePtr<eServiceEvent> &evt, int nownext)
{
	RESULT r = m_event_handler.getEvent(evt, nownext);
	/* a type 1 channel over HTTP seldom carries its own EIT: the bar shows the programme of the satellite channel whose
	   ids the reference holds, from the EPG cache (nownext 0 = now, 1 = the next one) */
	eEPGCache *epg = eEPGCache::getInstance();	/* citit o singura data: iesirea il face 0 */
	if (r && m_is_stream && epg)
	{
		eServiceReference fara_cale(m_reference);
		fara_cale.type = eServiceFactoryDVB::id;
		fara_cale.path.clear();
		fara_cale.name.clear();
		r = epg->lookupEventTime(fara_cale, -1, evt, nownext ? 1 : 0);
	}
	return r;
}

int eDVBServicePlay::getInfo(int w)
{
	if (w == sHdsServiceAudio)
		return m_hds_sunet_cedat ? 0 : 1;
	/* Capability marker: unknown fields in older players also return -1. */
	if (w == sUser + 43)
		return 0x484453;
	/* A non-blocking snapshot of the live source, shared with TV and web. */
	if (w == sUser + 42)
		return m_hds_http ? m_hds_http->status() : -3;
	/* HD Satelit (0.7.7): getInfo(sUser + 40) = the video PTS of the decoder (its low 31 bits), -1 when the decoder gives
	   no PTS (the read fails or gives 0), -2 without a decoder. Components/HdsEcranNegru.py learns from two reads with
	   different PTS that new pictures come: on Vu+ the video event comes only when the picture size changes and, with the
	   zap mode "hold", the picture height stays the one of the channel before. A key above sUser (like sUser+17 of
	   servicemp3), so the enum of iservice.h does not change. */
	if (w == sUser + 40)
	{
		pts_t v = 0;
		if (!m_decoder)
			return -2;
		if (m_decoder->getPTS(1, v) || v <= 0)
			return -1;
		return (int)(v & 0x7fffffff);
	}
	/* HD Satelit (0.7.8): getInfo(sUser + 41) = the audio PTS of the decoder, in the same form as sUser + 40. Only for the
	   line of Components/HdsImagineDupaPlayer.py in hds-zap.log, when the picture of the first channel after a player stays
	   (AX HD51, assistance 905152, forum 676): a video PTS far from the audio PTS is an old picture left in the decoder, a
	   close one is a picture that waits for the clock of the decoder. */
	if (w == sUser + 41)
	{
		pts_t v = 0;
		if (!m_decoder)
			return -2;
		if (m_decoder->getPTS(2, v) || v <= 0)
			return -1;
		return (int)(v & 0x7fffffff);
	}
	if (w == sIsSoftCSA)
		return m_soft_active && m_csa_session ? 1 : 0;
	/* the live bitrate (kbit/s, -1 = not measurable): counted on the demux only while somebody asks */
	if (w == sVideoBitrate)
		return getLiveBitrate(false);
	if (w == sAudioBitrate)
		return getLiveBitrate(true);
	eDVBServicePMTHandler::program program;

	if (w == sCAIDs || w == sCAIDPIDs || w == sHBBTVAit)
		return resIsPyObject;

	eDVBServicePMTHandler &h = m_timeshift_active ? m_service_handler_timeshift : m_service_handler;

	int no_program_info = 0;

	if (h.getProgramInfo(program))
		no_program_info = 1;

	switch (w)
	{
	case sVideoHeight:
		if (m_decoder)
			return m_decoder->getVideoHeight();
		break;
	case sVideoWidth:
		if (m_decoder)
			return m_decoder->getVideoWidth();
		break;
	case sFrameRate:
		if (m_decoder)
			return m_decoder->getVideoFrameRate();
		break;
	case sProgressive:
		if (m_decoder)
			return m_decoder->getVideoProgressive();
		break;
	case sGamma:
		if (m_decoder)
			return m_decoder->getVideoGamma();
		break;
	case sAspect:
	{
		int aspect = -1;
		if (m_decoder)
			aspect = m_decoder->getVideoAspect();
		if (aspect == -1 && no_program_info)
			break;
		else if (aspect == -1 && !program.videoStreams.empty() && program.videoStreams[0].component_tag != -1)
		{
			ePtr<eServiceEvent> evt;
			if (!m_event_handler.getEvent(evt, 0))
			{
				ePtr<eComponentData> data;
				if (!evt->getComponentData(data, program.videoStreams[0].component_tag))
				{
					if ( data->getStreamContent() == 1 )
					{
						switch(data->getComponentType())
						{
							// SD
							case 1: // 4:3 SD PAL
							case 2:
							case 3: // 16:9 SD PAL
							case 4: // > 16:9 PAL
							case 5: // 4:3 SD NTSC
							case 6: 
							case 7: // 16:9 SD NTSC
							case 8: // > 16:9 NTSC

							// HD
							case 9: // 4:3 HD PAL
							case 0xA:
							case 0xB: // 16:9 HD PAL
							case 0xC: // > 16:9 HD PAL
							case 0xD: // 4:3 HD NTSC
							case 0xE:
							case 0xF: // 16:9 HD NTSC
							case 0x10: // > 16:9 HD PAL
								return data->getComponentType();
						}
					}
				}
			}
		}
		else
			return aspect;
		break;
	}
	case sIsCrypted: if (no_program_info) return -1; return program.isCrypted();
	case sVideoPID:
		if (m_dvb_service)
		{
			int vpid = m_dvb_service->getCacheEntry(eDVBService::cVPID);
			if (vpid != -1)
				return vpid;
		}
		if (no_program_info) return -1;
		if (program.videoStreams.empty()) return -1;
		return program.videoStreams[0].pid;
	case sVideoType: if (no_program_info) return -1; if (program.videoStreams.empty()) return -1; return program.videoStreams[0].type;
	case sAudioPID:
		if (m_dvb_service)
		{
			int fel;
			int apid = m_dvb_service->getCachedAudio(fel);
			if (apid != -1)
				return apid;
		}
		if (no_program_info) return -1;
		if (program.audioStreams.empty()) return -1;
		return program.audioStreams[0].pid;
	case sPCRPID:
		if (m_dvb_service)
		{
			int pcrpid = m_dvb_service->getCacheEntry(eDVBService::cPCRPID);
			if (pcrpid != -1)
				return pcrpid;
		}
		if (no_program_info) return -1;
		return program.pcrPid;
	case sPMTPID: if (no_program_info) return -1; return program.pmtPid;
	case sTXTPID: if (no_program_info) return -1; return program.textPid;
	case sAITPID: if (no_program_info) return -1; return program.aitPid;
	case sSID: return ((const eServiceReferenceDVB&)m_reference).getServiceID().get();
	case sONID: return ((const eServiceReferenceDVB&)m_reference).getOriginalNetworkID().get();
	case sTSID: return ((const eServiceReferenceDVB&)m_reference).getTransportStreamID().get();
	case sNamespace: return ((const eServiceReferenceDVB&)m_reference).getDVBNamespace().get();
	case sProvider: if (!m_dvb_service) return -1; return -2;
	case sServiceref: return resIsString;
	case sPisteNecunoscute: return resIsString;
	case sDVBState: return m_tune_state;
	default:
		break;
	}
	return -1;
}

std::string eDVBServicePlay::getInfoString(int w)
{
	switch (w)
	{
	case sProvider:
		if (!m_dvb_service) return "";
		return m_dvb_service->m_provider_name;
	case sServiceref:
		return m_reference.toString();
	case sPisteNecunoscute:
	{
		/* "pid:stream_type:inregistrare" (hex) pentru fiecare pista necunoscuta din PMT, despartite prin virgula */
		eDVBServicePMTHandler::program program;
		eDVBServicePMTHandler &h = m_timeshift_active ? m_service_handler_timeshift : m_service_handler;
		if (h.getProgramInfo(program))
			return "";
		std::string piste;
		char piesa[32];
		for (std::vector<eDVBServicePMTHandler::program::pistaNecunoscuta>::const_iterator i =
			program.pisteNecunoscute.begin(); i != program.pisteNecunoscute.end(); ++i)
		{
			snprintf(piesa, sizeof(piesa), "%s%04x:%02x:%08x", piste.empty() ? "" : ",", (unsigned int)(i->pid & 0x1fff),
				(unsigned int)(i->stream_type & 0xff), (unsigned int)i->inregistrare);
			piste += piesa;
		}
		return piste;
	}
	default:
		break;
	}
	return iServiceInformation::getInfoString(w);
}

void eDVBServicePlay::hdsSpeechChanged()
{
	/* All service lifecycle changes and info reads run on the main loop. A new
	   instance must not reuse the epoch of an earlier visit to the same channel. */
	static unsigned int serial = 0;
	m_hds_speech_epoch = ++serial;
}

void eDVBServicePlay::hdsSpeechObserve()
{
	iDVBDemux *demux = m_decode_demux;
	bool running = false;
	if (m_soft_active && !m_timeshift_active && m_soft_decoder && m_soft_decoder->isRunning())
	{
		iDVBDemux *playback = m_soft_decoder->getDecodeDemux();
		running = playback == demux;
	}
	if (demux != m_hds_speech_demux_seen || running != m_hds_speech_loop_seen)
	{
		m_hds_speech_demux_seen = demux;
		m_hds_speech_loop_seen = running;
		hdsSpeechChanged();
	}
}

/* The nonvirtual observation accessor is integrated separately with the demux
   owner. Older headers compile too, but cannot certify a device's adapter. */
template <typename T> static auto hdsSpeechAdapter(T *demux, int)
	-> decltype(demux->hdsAdapter())
{
	return demux->hdsAdapter();
}
template <typename T> static int hdsSpeechAdapter(T *, long) { return -1; }

PyObject *eDVBServicePlay::getInfoObject(int w)
{
	if (w == sHdsHttpReception)
	{
		if (!m_hds_http) Py_RETURN_NONE;
		eHdsFluxHttp::Reception r = m_hds_http->reception();
		return Py_BuildValue("(kKKi)", r.epoch, (unsigned long long)r.received,
			(unsigned long long)r.served, r.queued);
	}
	if (w == sHdsServiceAudioOff || w == sHdsServiceAudioOn)
	{
		hdsCedeazaSunetul(w == sHdsServiceAudioOff);
		Py_RETURN_TRUE;
	}
	if (w == sHdsSpeechEpoch || w == sHdsSpeechDvb)
		hdsSpeechObserve();
	if (w == sHdsSpeechEpoch)
		return PyLong_FromUnsignedLong(m_hds_speech_epoch);

 if (w == sHdsSpeechStop)
 {
  hdsStopSpeechPES();
  m_hds_speech_cedat = false;
  if (m_soft_decoder)
  {
   auto copy = m_soft_decoder->speechAudio();
   if (copy) copy->stop();
  }
  Py_RETURN_TRUE;
 }
 if (w == sHdsSpeechAudio)
 {
  if (!m_soft_active || !m_soft_decoder || !m_soft_decoder->isRunning() || m_timeshift_active) Py_RETURN_NONE;
  auto copy = m_soft_decoder->speechAudio();
  eDVBServicePMTHandler::program program;
  int track = getCurrentTrack();
  if (!copy || m_service_handler.getProgramInfo(program) || track < 0 || track >= (int)program.audioStreams.size()) Py_RETURN_NONE;
  std::vector<unsigned char> data;
  bool gap = false;
  if (!copy->take(program.audioStreams[track].pid, data, gap)) return PyDict_New();
  PyObject *bytes = PyBytes_FromStringAndSize(data.empty() ? "" : (const char*)data.data(), data.size());
  if (!bytes) return nullptr;
  PyObject *d = Py_BuildValue("{s:O,s:s,s:i}", "date", bytes, "fel", "pes", "salt", gap ? 1 : 0);
  Py_DECREF(bytes);
  return d;
 }
 if (w == sHdsSpeechCapture && !hdsRedareDinFisier())
 {
  if (m_hds_speech_cedat) return Py_BuildValue("{s:O,s:i}", "cedat", Py_True, "salt", 1);
  if (m_timeshift_active || m_soft_active || getInfo(sIsCrypted) != 0 || !m_decode_demux) Py_RETURN_NONE;
  eDVBServicePMTHandler::program program;
  int track = getCurrentTrack();
  if (m_service_handler.getProgramInfo(program) || track < 0 || track >= (int)program.audioStreams.size()) Py_RETURN_NONE;
  int pid = program.audioStreams[track].pid;
  if (pid <= 0 || pid >= 8191) Py_RETURN_NONE;
  uint8_t decoder = 0, id = 0;
  if (m_decode_demux->getCADemuxID(decoder)) Py_RETURN_NONE;
  if (m_hds_speech_reader && m_hds_speech_pid != pid) hdsStopSpeechPES();
  if (!m_hds_speech_reader)
  {
   eUsePtr<iDVBChannel> channel;
   if (m_service_handler.getChannel(channel)) Py_RETURN_NONE;
   auto live = static_cast<eDVBChannel*>((iDVBChannel*)channel); // -fno-rtti: eDVBChannel e singura implementare
   ePtr<eDVBResourceManager> manager;
   if (!live || eDVBResourceManager::getInstance(manager) || !manager ||
       live->getSpeechDemux(decoder, m_hds_speech_demux)) Py_RETURN_NONE;
   if (!m_hds_speech_copy) m_hds_speech_copy = std::make_shared<HdsVorbireTs>();
   if (m_hds_speech_demux->get().createPESReader(eApp, m_hds_speech_reader) || !m_hds_speech_reader ||
       m_hds_speech_reader->setReadInterval(100))
   {
    hdsStopSpeechPES(); Py_RETURN_NONE;
   }
   m_hds_speech_reader->setBufferSize(65536);
   m_hds_speech_reader->connectRead(sigc::mem_fun(*this, &eDVBServicePlay::hdsSpeechPESData), m_hds_speech_read_conn);
   if (m_hds_speech_reader->start(pid)) { hdsStopSpeechPES(); Py_RETURN_NONE; }
   m_hds_speech_pid = pid;
   m_hds_speech_release = manager->hdsReleaseSpeech.connect(sigc::mem_fun(*this, &eDVBServicePlay::hdsReleaseSpeechPES));
  }
  if (m_hds_speech_demux->get().getCADemuxID(id)) { hdsStopSpeechPES(); Py_RETURN_NONE; }
  std::vector<unsigned char> data;
  bool gap = false;
  m_hds_speech_copy->take(pid, data, gap);
  PyObject *bytes = PyBytes_FromStringAndSize(data.empty() ? "" : (const char*)data.data(), data.size());
  if (!bytes) return nullptr;
  PyObject *d = Py_BuildValue("{s:O,s:O,s:O,s:i,s:i,s:i,s:i,s:i,s:O,s:s,s:i}",
      "native_pes", Py_True, "reserved", Py_True, "source_bound", Py_True,
      "adapter", m_hds_speech_demux->get().getAdapterNumber(), "demux", (int)id,
      "decoder", (int)decoder, "source", m_hds_speech_demux->get().getSource(), "pid", pid,
      "date", bytes, "fel", "pes", "salt", gap ? 1 : 0);
  Py_DECREF(bytes);
  return d;
 }
	if (w == sHdsSpeechDvb)
	{
		/* Observe only the demux already selected by updateDecoder. The PMT
		   and decoder can arrive later than the service reference or cached PIDs. */
		if (!m_hds_speech_started || !m_is_primary || !m_decoder || !m_decode_demux)
			Py_RETURN_NONE;
		eDVBServicePMTHandler &handler = m_timeshift_active ? m_service_handler_timeshift : m_service_handler;
		eDVBServicePMTHandler::program program;
		if (handler.getProgramInfo(program) || program.pmtPid < 0)
			Py_RETURN_NONE;
		bool ts = m_soft_active && !m_timeshift_active;
		if (ts && !m_hds_speech_loop_seen)
			Py_RETURN_NONE;
		/* Resource-manager decoding demuxes are eDVBDemux instances. Their
		   adapter is unrelated to the frontend number or the data demux ID. */
		int adapter = hdsSpeechAdapter(static_cast<eDVBDemux*>(m_decode_demux.operator->()), 0);
		uint8_t id;
		if (adapter < 0 || m_decode_demux->getCADemuxID(id))
			Py_RETURN_NONE;
		return Py_BuildValue("{s:i,s:i,s:I,s:i}", "adapter", adapter, "demux", (int)id,
			"salt", m_hds_speech_epoch, "ts", ts ? 1 : 0);
	}
	switch (w)
	{
	case sCAIDs:
		return m_service_handler.getCaIds();
	case sCAIDPIDs:
		return m_service_handler.getCaIds(true);
	case sHBBTVAit:
		return m_service_handler.getHbbtvInfo();
	case sTransponderData:
		return eStaticServiceDVBInformation().getInfoObject(m_reference, w);
	default:
		break;
	}
	return iServiceInformation::getInfoObject(w);
}

int eDVBServicePlay::getNumberOfTracks()
{
	eDVBServicePMTHandler::program program;
	eDVBServicePMTHandler &h = m_timeshift_active ? m_service_handler_timeshift : m_service_handler;
	if (h.getProgramInfo(program))
		return 0;
	return program.audioStreams.size();
}

int eDVBServicePlay::getCurrentTrack()
{
	eDVBServicePMTHandler::program program;
	eDVBServicePMTHandler &h = m_timeshift_active ? m_service_handler_timeshift : m_service_handler;
	if (h.getProgramInfo(program))
		return 0;

	int max = program.audioStreams.size();
	int i;

	for (i = 0; i < max; ++i)
		if (program.audioStreams[i].pid == m_current_audio_pid)
			return i;

	return 0;
}

RESULT eDVBServicePlay::selectTrack(unsigned int i)
{
	int ret = selectAudioStream(i);
	if (ret)
		return ret;

	if (m_decoder->set())
		return -5;

	return ret;
}

RESULT eDVBServicePlay::getTrackInfo(struct iAudioTrackInfo &info, unsigned int i)
{
	eDVBServicePMTHandler::program program;
	eDVBServicePMTHandler &h = m_timeshift_active ? m_service_handler_timeshift : m_service_handler;

	if (h.getProgramInfo(program))
		return -1;
	
	if (i >= program.audioStreams.size())
		return -2;
	
	info.m_pid = program.audioStreams[i].pid;

	if (program.audioStreams[i].type == eDVBServicePMTHandler::audioStream::atMPEG)
		info.m_description = "MPEG";
	else if (program.audioStreams[i].type == eDVBServicePMTHandler::audioStream::atAC3)
		info.m_description = "AC3";
	else if (program.audioStreams[i].type == eDVBServicePMTHandler::audioStream::atAAC)
		info.m_description = "AAC";
	else if (program.audioStreams[i].type == eDVBServicePMTHandler::audioStream::atAACHE)
		info.m_description = "AAC-HE";
	else  if (program.audioStreams[i].type == eDVBServicePMTHandler::audioStream::atDTS)
		info.m_description = "DTS";
	else  if (program.audioStreams[i].type == eDVBServicePMTHandler::audioStream::atDTSHD)
		info.m_description = "DTS-HD";
	else if (program.audioStreams[i].type == eDVBServicePMTHandler::audioStream::atDDP)
		info.m_description = "AC3+";
	else if (program.audioStreams[i].type == eDVBServicePMTHandler::audioStream::atLPCM)
		info.m_description = "LPCM";
	else
		info.m_description = "???";

	if (program.audioStreams[i].component_tag != -1)
	{
		ePtr<eServiceEvent> evt;
		if (!m_event_handler.getEvent(evt, 0))
		{
			ePtr<eComponentData> data;
			if (!evt->getComponentData(data, program.audioStreams[i].component_tag))
				info.m_language = data->getText();
		}
	}

	if (info.m_language.empty())
		info.m_language = program.audioStreams[i].language_code;
	
	return 0;
}

int eDVBServicePlay::selectAudioStream(int i)
{
	eDVBServicePMTHandler::program program;
	eDVBServicePMTHandler &h = m_timeshift_active ? m_service_handler_timeshift : m_service_handler;
	pts_t position = -1;

	if (h.getProgramInfo(program))
		return -1;

	if ((i != -1) && ((unsigned int)i >= program.audioStreams.size()))
		return -2;

	if (!m_decoder)
		return -3;

	int stream = i;
	if (stream == -1)
		stream = program.defaultAudioStream;

	int apid = -1, apidtype = -1;

	if (((unsigned int)stream) < program.audioStreams.size())
	{
		apid = program.audioStreams[stream].pid;
		apidtype = program.audioStreams[stream].type;
	}

	if (i != -1 && apid != m_current_audio_pid && ((m_is_pvr && !m_is_stream) || m_timeshift_active))
	{
		/* call first: the order of evaluation of function arguments is unspecified */
		int ret = getPlayPosition(position);
		eDebug("getPlayPosition ret %d, pos %lld in selectAudioStream", ret, (long long)position);
	}

	if (apid != m_current_audio_pid)
		hdsSpeechChanged();
	m_current_audio_pid = apid;

	/* egalizatorul din procesor: numai serviciul principal, in direct (demux -1 la inregistrari si timeshift). Cand
	   sunetul trece prin procesor, decodorul placii primeste PID-ul -1; RDS si memoria PID-ului raman pe `apid`.
	   HiSilicon, canal TV: decodorul placii ramane pe `apid` si numai pista lui tace (hds_tacuta, mai jos). */
	int hds_apid = apid;
#if HAVE_HISILICON
	bool hds_tacuta = false;
#endif
	if (hdsAmanaDupaRadio(false))
	{
		m_hds_sunet_procesor = false;
		m_hds_ceas_imagine->stop();
		hds_apid = -1;
	}
	else if (m_is_primary)
	{
		int hds_demux = -1;
		ePtr<iDVBDemux> hds_date;
		uint8_t hds_id;
		if (!m_is_pvr && !m_timeshift_active && !h.getDataDemux(hds_date) && !hds_date->getCADemuxID(hds_id))
			hds_demux = hds_id;
		/* sunetul dat altui program: PID-ul -1 opreste si drumul din procesor (motivul „fara-sunet”), ALSA ramane libera */
		m_hds_sunet_procesor = eHdsEgalizator::getInstance()->preiaSunetul(this, hds_demux, m_hds_sunet_cedat ? -1 : apid, apidtype,
			program.videoStreams.empty(), sigc::mem_fun(*this, &eDVBServicePlay::hdsReaplicaSunetul));
		if (m_hds_sunet_procesor)
		{
#if HAVE_HISILICON
			/* HiSilicon: imaginea si sunetul au acelasi player. PID-ul -1 la preluare (AUDIO_STOP) si PID-ul adevarat la
			   intoarcerea pe placa (AUDIO_PLAY) opreau imaginea 0,3-1,2 s la fiecare trecere, in mijlocul ei (SF8008, LinuxSat
			   164155 #970749/#970821; masurat 16.11.2026 cu unelte/stb/masoara_inghetare_egalizator.py: 7 preluari din 10
			   zap-uri, 7 opriri de 270-612 ms, apoi 6 de 670-1167 ms la intoarcerea pe placa), iar oprirea strica si sincronul
			   egalizatorului (tv-nepotrivit). La un canal TV decodorul ramane pe PID si i se taie numai pista (lib/dvb/volume.cpp,
			   setPistaPlaciiTacuta): nicio oprire a decodorului dupa zap. La radio (fara imagine) ramane PID-ul -1. */
			if (!program.videoStreams.empty())
				hds_tacuta = true;
			else
#endif
				hds_apid = -1;
		}
		/* canal TV cu sunetul prin procesor: motorul tine sunetul dupa PTS-ul imaginii, si cat placa mai canta sunetul,
		   inainte ca drumul din procesor sa-l preia (lib/service/hdsegalizator.h, pornirea la canalele TV) */
		if ((m_hds_sunet_procesor || eHdsEgalizator::getInstance()->vreaCeasImagine(this)) && !program.videoStreams.empty())
		{
			m_hds_ceas_erori = 0;
			m_hds_ceas_imagine->start(100, false);
		}
		else
			m_hds_ceas_imagine->stop();
	}

	/* sunetul dat altui program (setQpipMode, hdsCedeazaSunetul): decodorul placii fara PID, deci eDVBAudio se distruge si
	   audio0 se inchide, ca un program de sunet extern sa-l poata deschide; RDS, pista tinuta minte si m_current_audio_pid
	   raman pe `apid`, ca la intoarcere sa vina pista de dinainte. Pe HiSilicon imaginea se poate opri o data, scurt. */
	if (m_hds_sunet_cedat)
	{
		hds_apid = -1;
#if HAVE_HISILICON
		hds_tacuta = false;
#endif
	}
#if HAVE_HISILICON
	if (m_is_primary)
		eDVBVolumecontrol::getInstance()->setPistaPlaciiTacuta(hds_tacuta);
#endif
	if (m_is_primary && m_decoder->setAudioPID(hds_apid, apidtype))
	{
		eDebug("set audio pid failed");
		return -4;
	}
	/* Ceasul redarii fara sunet trebuie pastrat si dupa schimbarea pistei,
	   nu numai dupa urmatorul PMT. Bucla live isi pastreaza politica PCR. */
#if HAVE_HISILICON
	if (m_is_primary && ((m_is_pvr && !m_is_stream) || m_timeshift_active))
	{
		m_decoder->setSyncPCR((m_hds_sunet_cedat || hds_apid < 0) ? program.pcrPid : -1);
	}
#endif

	if (position != -1)
		eDebug("seekTo ret %d", seekTo(position));

	int rdsPid = apid;

		/* if we are not in PVR mode, timeshift is not active and we are not in pip mode, check if we need to enable the rds reader */
	if (!(m_is_pvr || m_timeshift_active || !m_is_primary))
	{
		int different_pid = program.videoStreams.empty() && program.audioStreams.size() == 1 && program.audioStreams[stream].rdsPid != -1;
		if (different_pid)
			rdsPid = program.audioStreams[stream].rdsPid;
		if (!m_rds_decoder || m_rds_decoder->getPid() != rdsPid)
		{
			m_rds_decoder = 0;
			ePtr<iDVBDemux> data_demux;
			if (!h.getDataDemux(data_demux))
			{
				m_rds_decoder = new eDVBRdsDecoder(data_demux, different_pid);
				m_rds_decoder->connectEvent(sigc::mem_fun(*this, &eDVBServicePlay::rdsDecoderEvent), m_rds_decoder_event_connection);
				m_rds_decoder->start(rdsPid);
			}
		}
	}

			/* store new pid as default only when:
				a.) we have an entry in the service db for the current service,
				b.) we are not playing back something,
				c.) we are not selecting the default entry. (we wouldn't change 
				    anything in the best case, or destroy the default setting in
				    case the real default is not yet available.)
			*/
		/* pista aleasa se tine minte in intrarea formatului ei (MPEG, AC3, DD+, HE-AAC, AAC, DTS; lib/dvb/db.cpp,
		   setCachedAudio), ca la urmatorul zap sunetul sa porneasca odata cu imaginea, fara sa astepte PMT-ul */
	if (m_dvb_service && ((i != -1) || m_dvb_service->cacheAudioEmpty()))
		m_dvb_service->setCachedAudio(apid, apidtype);

	h.resetCachedProgram();

	return 0;
}

bool eDVBServicePlay::hdsAmanaDupaRadio(bool decoder, bool seekable)
{
	if (!m_is_primary || m_hds_radio_renunta)
		return false;
	bool ocupat = eHdsEgalizator::asteaptaEliberareaFluxului();
#if HAVE_GSTREAMER
	ocupat = ocupat || eServiceMP3::asteaptaEliberareaRadio();
#endif
	if (!ocupat)
		return false;
	long long acum = std::chrono::duration_cast<std::chrono::milliseconds>(std::chrono::steady_clock::now().time_since_epoch()).count();
	if (!m_hds_radio_asteapta)
	{
		m_hds_radio_de_la = acum;
		eDebug("[eDVBServicePlay] decoder waits for the previous online radio to release the sound");
	}
	else if (acum - m_hds_radio_de_la >= HDS_RADIO_ELIBERARE_MS)
	{
		/* un driver sau o retea care nu se mai intorc nu lasa canalul fara imagine si fara sunet pana la repornire */
		eWarning("[eDVBServicePlay] the online radio did not release the sound in %d ms, the decoder starts anyway", HDS_RADIO_ELIBERARE_MS);
		m_hds_radio_renunta = true;
		return false;
	}
	m_hds_radio_asteapta = true;
	m_hds_radio_decoder_amanat = m_hds_radio_decoder_amanat || decoder;
	m_hds_radio_seekable_amanat = m_hds_radio_seekable_amanat || seekable;
	m_hds_radio_eliberare->start(20, true);
	return true;
}

void eDVBServicePlay::hdsRadioEliberat()
{
	if (!m_hds_radio_asteapta || hdsAmanaDupaRadio(false))
		return;
	bool decoder = m_hds_radio_decoder_amanat;
	bool seekable = m_hds_radio_seekable_amanat;
	m_hds_radio_asteapta = m_hds_radio_decoder_amanat = m_hds_radio_seekable_amanat = false;
	eDebug("[eDVBServicePlay] previous online radio released the sound, decoder resumes");
	if (decoder)
		updateDecoder(seekable);
	else
		hdsReaplicaSunetul();
}

void eDVBServicePlay::hdsCedeazaSunetul(bool cedat)
{
	/* setQpipMode(value, audio) al pluginurilor de sunet extern (IPAudio, Alkuds), prin HdsEnigmaCompat.py: audio=False
	   da sunetul altui program, audio=True il ia inapoi. Fara decodor (canalul inca se acordeaza) semnul se aplica la
	   pornirea lui, in updateDecoder. Un zap face un serviciu nou, cu sunetul lui. */
	if (m_hds_sunet_cedat != cedat)
		eDebug("[eDVBServicePlay] the sound of the service is %s (setQpipMode)", cedat ? "given to another program" : "back on the decoder");
	/* inregistrare sau timeshift: cat sunetul a fost cedat, fisierul s-a impins inainte fara pista de sunet, iar la
	   intoarcerea ei decodorul sarea la sunetul de acolo (proba SF8008: imaginea a sarit 90 s, pana la capatul fisierului).
	   Ca la schimbarea pistei in selectAudioStream: pozitia de acum, apoi seekTo pe ea, dupa ce pista e pusa la loc. */
	pts_t pozitie = -1;
	if (m_hds_sunet_cedat && !cedat && m_decoder && ((m_is_pvr && !m_is_stream) || m_timeshift_active))
	{
		int ret = getPlayPosition(pozitie);
		eDebug("[eDVBServicePlay] getPlayPosition ret %d, pos %lld before the sound comes back", ret, (long long)pozitie);
		if (ret)
			pozitie = -1;
	}
	m_hds_sunet_cedat = cedat;
	hdsReaplicaSunetul();
	if (pozitie != -1)
		eDebug("[eDVBServicePlay] seekTo ret %d", seekTo(pozitie));
}

void eDVBServicePlay::hdsReaplicaSunetul()
{
	/* egalizatorul s-a pornit, s-a oprit sau a cazut: pista de acum, aleasa din nou, trece pe drumul potrivit */
	if (!m_decoder)
		return;
	selectAudioStream(getCurrentTrack());
	m_decoder->set();
}

void eDVBServicePlay::hdsCeasImagine()
{
	pts_t pts = 0;
	if (!m_decoder || m_is_paused || !(m_hds_sunet_procesor ||
		(eHdsEgalizator::existent() && eHdsEgalizator::existent()->vreaCeasImagine(this))))
	{
		m_hds_ceas_imagine->stop();
		return;
	}
	if (m_decoder->getPTS(1, pts) == 0 && pts > 0)
	{
		m_hds_ceas_erori = 0;
		if (eHdsEgalizator::existent())
			eHdsEgalizator::existent()->ceasImagine(pts);
	}
	else if (++m_hds_ceas_erori >= 30)
	{
		/* decodorul nu da PTS-ul imaginii: fara ceas, motorul intoarce singur sunetul pe placa */
		eDebug("[eDVBServicePlay] egalizatorul la TV: decodorul nu da PTS-ul imaginii, ceasul se opreste");
		m_hds_ceas_imagine->stop();
	}
}

void eDVBServicePlay::hdsPozaRadio(int vpid)
{
	if (!m_hds_sunet_procesor || m_hds_poza_radio || !m_decoder || (vpid > 0 && vpid < 0x2000))
		return;
	std::string radio_pic;
	if (!ePythonConfigQuery::getConfigValue("config.misc.radiopic", radio_pic) && !radio_pic.empty())
	{
		m_decoder->showSinglePic(radio_pic.c_str());
		m_hds_poza_radio = true;
	}
}

#if HAVE_HISILICON
/* What the screen shows when the new channel starts no decoder (measured on the Octagon SF8008 with grab -v captures). With the zap mode "hold" (the default of the image, Components/VideoOutput.py ZAP_DEFAULT) the
   HiSilicon driver keeps the last picture until a new one is decoded, and neither VIDEO_STOP with blank (eDVBVideo::stop)
   nor VIDEO_CLEAR_BUFFER (dvbvideosink at its stop) removes it. A channel that does not tune (no signal, no free tuner,
   no PAT/PMT) makes no decoder at all, so under "Fără semnal" the last picture of the channel before stayed, from the
   internet or from DVB alike. As the OE-Alliance enigma2 does (eDVBVideo::clearLastFrame: services without decodable video must not show
   the picture of the channel before), the channel gets a still picture: black (black.mvi), on a radio channel the radio
   picture, through the guarded path of the still pictures (eTSMPEGDecoder::showSinglePic: the memory of the driver is
   checked, video0 has one holder, nothing is shown while another decoder has video). A still picture replaced the kept
   picture on the Octagon (a DVB radio channel after an UHD channel). The picture stays until a decoder starts (setState
   closes it; updateDecoder lets it go first) or until the service stops. Once per service, primary only. While a
   GStreamer stop still holds video0 (eServiceMP3::asteaptaEliberareaImaginii) it is tried again every 250 ms, 3 s at most. */
void eDVBServicePlay::hdsEcranNegru()
{
	if (!m_is_primary || m_decoder || m_hds_negru)
		return;
#if HAVE_GSTREAMER
	if (eServiceMP3::asteaptaEliberareaImaginii())
	{
		if (++m_hds_negru_incercari <= 12)
			m_hds_negru_timer->start(250, true);
		else
			eDebug("[eDVBServicePlay] channel without decoder: a stream still holds video0, no still picture");
		return;
	}
#endif
	int tip = m_reference.getData(0);
	std::string poza;
	if (tip == 2 || tip == 10)
		ePythonConfigQuery::getConfigValue("config.misc.radiopic", poza);
	if (poza.empty() || access(poza.c_str(), R_OK))
		poza = eEnv::resolve("${datadir}/enigma2/black.mvi");
	m_hds_negru = new eTSMPEGDecoder(NULL, 0);
	eDebug("[eDVBServicePlay] channel without decoder: still picture %s", poza.c_str());
	m_hds_negru->showSinglePic(poza.c_str());
}

void eDVBServicePlay::hdsEcranNegruOprit()
{
	m_hds_negru_timer->stop();
	m_hds_negru_incercari = 0;
	/* the destructor closes the picture: VIDEO_STOP on the picture player, source back to demux, video0 closed */
	m_hds_negru = 0;
}
#endif

int eDVBServicePlay::getCurrentChannel()
{
	return m_decoder ? m_decoder->getAudioChannel() : STEREO;
}

RESULT eDVBServicePlay::selectChannel(int i)
{
	if (i < LEFT || i > RIGHT || i == STEREO)
		i = -1;  // Stereo
	if (m_dvb_service)
		m_dvb_service->setCacheEntry(eDVBService::cACHANNEL, i);
	if (m_decoder)
		m_decoder->setAudioChannel(i);
	return 0;
}

std::string eDVBServicePlay::getText(int x)
{
	if (m_rds_decoder)
		switch(x)
		{
			case RadioText:
				return convertLatin1UTF8(m_rds_decoder->getRadioText());
			case RtpText:
				return convertLatin1UTF8(m_rds_decoder->getRtpText());
		}
	return "";
}

void eDVBServicePlay::rdsDecoderEvent(int what)
{
	switch(what)
	{
		case eDVBRdsDecoder::RadioTextChanged:
			m_event((iPlayableService*)this, evUpdatedRadioText);
			break;
		case eDVBRdsDecoder::RtpTextChanged:
			m_event((iPlayableService*)this, evUpdatedRtpText);
			break;
		case eDVBRdsDecoder::RassInteractivePicMaskChanged:
			m_event((iPlayableService*)this, evUpdatedRassInteractivePicMask);
			break;
		case eDVBRdsDecoder::RecvRassSlidePic:
			m_event((iPlayableService*)this, evUpdatedRassSlidePic);
			break;
	}
}

void eDVBServicePlay::showRassSlidePicture()
{
	if (m_rds_decoder)
	{
		if (m_decoder)
		{
			std::string rass_slide_pic = m_rds_decoder->getRassSlideshowPicture();
			if (rass_slide_pic.length())
				m_decoder->showSinglePic(rass_slide_pic.c_str());
			else
				eDebug("empty filename for rass slide picture received!!");
		}
		else
			eDebug("no MPEG Decoder to show iframes avail");
	}
	else
		eDebug("showRassSlidePicture called.. but not decoder");
}

void eDVBServicePlay::showRassInteractivePic(int page, int subpage)
{
	if (m_rds_decoder)
	{
		if (m_decoder)
		{
			std::string rass_interactive_pic = m_rds_decoder->getRassPicture(page, subpage);
			if (rass_interactive_pic.length())
				m_decoder->showSinglePic(rass_interactive_pic.c_str());
			else
				eDebug("empty filename for rass interactive picture %d/%d received!!", page, subpage);
		}
		else
			eDebug("no MPEG Decoder to show iframes avail");
	}
	else
		eDebug("showRassInteractivePic called.. but not decoder");
}

ePyObject eDVBServicePlay::getRassInteractiveMask()
{
	if (m_rds_decoder)
		return m_rds_decoder->getRassPictureMask();
	Py_RETURN_NONE;
}

int eDVBServiceBase::getFrontendInfo(int w)
{
	eUsePtr<iDVBChannel> channel;
	if(m_service_handler.getChannel(channel))
		return 0;
	ePtr<iDVBFrontend> fe;
	if(channel->getFrontend(fe))
		return 0;
	return fe->readFrontendData(w);
}

PyObject *eDVBServiceBase::getFrontendData()
{
	ePyObject ret = PyDict_New();
	if (ret)
	{
		eUsePtr<iDVBChannel> channel;
		if(!m_service_handler.getChannel(channel))
		{
			ePtr<iDVBFrontend> fe;
			if(!channel->getFrontend(fe))
				fe->getFrontendData(ret);
		}
	}
	else
		Py_RETURN_NONE;
	return ret;
}

PyObject *eDVBServiceBase::getFrontendStatus()
{
	ePyObject ret = PyDict_New();
	if (ret)
	{
		eUsePtr<iDVBChannel> channel;
		if(!m_service_handler.getChannel(channel))
		{
			ePtr<iDVBFrontend> fe;
			if(!channel->getFrontend(fe))
				fe->getFrontendStatus(ret);
		}
	}
	else
		Py_RETURN_NONE;
	return ret;
}

PyObject *eDVBServiceBase::getTransponderData(bool original)
{
	ePyObject ret = PyDict_New();
	if (ret)
	{
		eUsePtr<iDVBChannel> channel;
		if(!m_service_handler.getChannel(channel))
		{
			ePtr<iDVBFrontend> fe;
			if(!channel->getFrontend(fe))
				fe->getTransponderData(ret, original);
		}
	}
	else
		Py_RETURN_NONE;
	return ret;
}

PyObject *eDVBServiceBase::getAll(bool original)
{
	ePyObject ret = getTransponderData(original);
	if (ret != Py_None)
	{
		eUsePtr<iDVBChannel> channel;
		if(!m_service_handler.getChannel(channel))
		{
			ePtr<iDVBFrontend> fe;
			if(!channel->getFrontend(fe))
			{
				fe->getFrontendData(ret);
				fe->getFrontendStatus(ret);
			}
		}
	}
	return ret;
}

int eDVBServicePlay::getNumberOfSubservices()
{
	ePtr<eServiceEvent> evt;
	if (!m_event_handler.getEvent(evt, 0))
		return evt->getNumOfLinkageServices();
	return 0;
}

RESULT eDVBServicePlay::getSubservice(eServiceReference &sub, unsigned int n)
{
	ePtr<eServiceEvent> evt;
	if (!m_event_handler.getEvent(evt, 0))
	{
		if (!evt->getLinkageService(sub, m_reference, n))
			return 0;
	}
	sub.type=eServiceReference::idInvalid;
	return -1;
}

RESULT eDVBServicePlay::startTimeshift()
{
	ePtr<iDVBDemux> demux;
	
	eDebug("Start timeshift!");
	
	if (m_timeshift_enabled)
		return -1;
	
	std::string tspath;
	if (ePythonConfigQuery::getConfigValue("config.usage.timeshift_path", tspath) == -1 || tspath.empty())
	{
		eDebug("[timeshift] start refused: config.usage.timeshift_path is empty or unavailable");
		return -5;
	}
	tspath.append("/");
	struct statfs fs;
	if (statfs(tspath.c_str(), &fs) < 0)
	{
		const int error = errno;
		eDebug("[timeshift] start refused: storage '%s', errno %d (%s)", tspath.c_str(), error, strerror(error));
		return -4;
	}
	if (((off_t)fs.f_bavail) * ((off_t)fs.f_bsize) < 1024*1024*1024LL)
	{
		eDebug("[timeshift] start refused: storage '%s' has less than 1GB free", tspath.c_str());
		return -6;
	}

		/* start recording with the data demux. */
	if (m_service_handler.getDataDemux(demux))
		return -2;

	demux->createTSRecorder(m_record);
	if (!m_record)
		return -3;

	tspath.append("timeshift.XXXXXX");
	char* templ;
	templ = new char[tspath.length() + 1];
	strcpy(templ, tspath.c_str());

	m_timeshift_fd = mkstemp(templ);
	m_timeshift_file = std::string(templ);

	eDebug("recording to %s", templ);

	delete [] templ;

	if (m_timeshift_fd < 0)
	{
		m_record = 0;
		return -4;
	}
		
	m_record->setTargetFD(m_timeshift_fd);

	/* SoftCSA: the buffer gets the stream descrambled, by a session of its own (two threads never share an engine) */
	if (m_soft_active && m_csa_session)
	{
		m_timeshift_csa_session = new eDVBCSASession((eServiceReferenceDVB&)m_reference);
		if (m_timeshift_csa_session->init() &&
			m_record->setDescrambler(ePtr<iServiceScrambled>((iServiceScrambled*)m_timeshift_csa_session)) == 0)
		{
			m_timeshift_csa_session->forceActivate();
			eDebug("[eDVBServicePlay] SoftCSA: timeshift recorder descrambles");
		}
		else
			m_timeshift_csa_session = 0;
	}

	m_timeshift_enabled = 1;

	updateTimeshiftPids();
	m_record->start();

	return 0;
}

RESULT eDVBServicePlay::stopTimeshift(bool swToLive)
{
	if (!m_timeshift_enabled)
		return -1;
	
	if (swToLive)
		switchToLive();
	
	m_timeshift_enabled = 0;

	m_record->stop();
	m_record->setDescrambler(0);
	m_record = 0;
	m_timeshift_csa_session = 0;

	close(m_timeshift_fd);
	eDebug("remove timeshift file");
	eBackgroundFileEraser::getInstance()->erase(m_timeshift_file.c_str());
	
	return 0;
}

int eDVBServicePlay::isTimeshiftActive()
{
	return m_timeshift_enabled && m_timeshift_active;
}

RESULT eDVBServicePlay::activateTimeshift()
{
	if (!m_timeshift_enabled)
		return -1;
	
	if (!m_timeshift_active)
	{
		switchToTimeshift();
		return 0;
	}
	
	return -2;
}

PyObject *eDVBServicePlay::getCutList()
{
	ePyObject list = PyList_New(0);
	
	for (std::multiset<struct cueEntry>::iterator i(m_cue_entries.begin()); i != m_cue_entries.end(); ++i)
	{
		ePyObject tuple = PyTuple_New(2);
		PyTuple_SET_ITEM(tuple, 0, PyLong_FromLongLong(i->where));
		PyTuple_SET_ITEM(tuple, 1, PyLong_FromLong(i->what));
		PyList_Append(list, tuple);
		Py_DECREF(tuple);
	}
	
	return list;
}

void eDVBServicePlay::setCutList(ePyObject list)
{
	if (!PyList_Check(list))
		return;
	int size = PyList_Size(list);
	int i;
	
	m_cue_entries.clear();
	
	for (i=0; i<size; ++i)
	{
		ePyObject tuple = PyList_GET_ITEM(list, i);
		if (!PyTuple_Check(tuple))
		{
			eDebug("non-tuple in cutlist");
			continue;
		}
		if (PyTuple_Size(tuple) != 2)
		{
			eDebug("cutlist entries need to be a 2-tuple");
			continue;
		}
		ePyObject ppts = PyTuple_GET_ITEM(tuple, 0), ptype = PyTuple_GET_ITEM(tuple, 1);
		if (!(PyLong_Check(ppts) && PyLong_Check(ptype)))
		{
			eDebug("cutlist entries need to be (pts, type)-tuples (%d %d)", PyLong_Check(ppts), PyLong_Check(ptype));
			continue;
		}
		pts_t pts = PyLong_AsLongLong(ppts);
		if (PyErr_Occurred())
		{
			PyErr_Print();
			continue;
		}
		int type = PyLong_AsLong(ptype);
		if (PyErr_Occurred())
		{
			PyErr_Print();
			continue;
		}
		m_cue_entries.insert(cueEntry(pts, type));
		eDebug("adding %08llx, %d", (unsigned long long)pts, type);
	}
	m_cuesheet_changed = 1;
	
	cutlistToCuesheet();
	m_event((iPlayableService*)this, evCuesheetChanged);
}

void eDVBServicePlay::setCutListEnable(int enable)
{
	m_cutlist_enabled = enable;
	cutlistToCuesheet();
}

void eDVBServicePlay::updateTimeshiftPids()
{
	if (!m_record)
		return;
	
	eDVBServicePMTHandler::program program;
	eDVBServicePMTHandler &h = m_timeshift_active ? m_service_handler_timeshift : m_service_handler;

	if (h.getProgramInfo(program))
		return;
	else
	{
		std::set<int> pids_to_record;
		pids_to_record.insert(0); // PAT
		if (program.pmtPid != -1)
			pids_to_record.insert(program.pmtPid); // PMT

		if (program.textPid != -1)
			pids_to_record.insert(program.textPid); // Videotext

		for (std::vector<eDVBServicePMTHandler::videoStream>::const_iterator
			i(program.videoStreams.begin()); 
			i != program.videoStreams.end(); ++i)
			pids_to_record.insert(i->pid);

		for (std::vector<eDVBServicePMTHandler::audioStream>::const_iterator
			i(program.audioStreams.begin()); 
			i != program.audioStreams.end(); ++i)
				pids_to_record.insert(i->pid);

		for (std::vector<eDVBServicePMTHandler::subtitleStream>::const_iterator
			i(program.subtitleStreams.begin());
			i != program.subtitleStreams.end(); ++i)
				pids_to_record.insert(i->pid);

		std::set<int> new_pids, obsolete_pids;
		
		std::set_difference(pids_to_record.begin(), pids_to_record.end(), 
				m_pids_active.begin(), m_pids_active.end(),
				std::inserter(new_pids, new_pids.begin()));
		
		std::set_difference(
				m_pids_active.begin(), m_pids_active.end(),
				pids_to_record.begin(), pids_to_record.end(), 
				std::inserter(new_pids, new_pids.begin())
				);

		for (std::set<int>::iterator i(new_pids.begin()); i != new_pids.end(); ++i)
			m_record->addPID(*i);

		for (std::set<int>::iterator i(obsolete_pids.begin()); i != obsolete_pids.end(); ++i)
			m_record->removePID(*i);
	}
}

RESULT eDVBServicePlay::setNextPlaybackFile(const char *f)
{
	m_timeshift_file_next = f;
	return 0;
}

void eDVBServicePlay::switchToLive()
{
	if (!m_timeshift_active)
		return;

	eDebug("SwitchToLive");

	resetTimeshift(0);

	m_is_paused = m_skipmode = m_fastforward = m_slowmotion = 0; /* not supported in live mode */

	/* free the timeshift service handler, we need the resources */
	m_service_handler_timeshift.free();

	/* SoftCSA: the loop was stopped while the buffer played */
	if (m_soft_active && m_soft_decoder && !m_soft_decoder->isRunning() && m_soft_decoder->start() != 0)
	{
		eWarning("[eDVBServicePlay] SoftCSA: the loop does not start again after timeshift");
		m_soft_decoder = 0;
		m_soft_active = false;
	}
	else if (m_soft_active && m_csa_session)
		m_csa_session->armHolds();

	updateDecoder(true);
}

void eDVBServicePlay::resetTimeshift(int start)
{
	hdsSpeechChanged();
	m_cue = 0;
	m_decode_demux = 0;
	m_decoder = 0;
	m_teletext_parser = 0;
	m_rds_decoder = 0;
	m_subtitle_parser = 0;
	m_new_subtitle_page_connection = 0;
	m_new_dvb_subtitle_page_connection = 0;
	m_rds_decoder_event_connection = 0;
	m_video_event_connection = 0;
	m_timeshift_changed = 1;
	m_timeshift_file_next.clear();
	/* the subtitle pages waiting came from the decoder that goes now (the channel, or the timeshift buffer): with the
	   next one they came out "late" and were all shown at once when timeshift started and when it ended */
	m_subtitle_sync_timer->stop();
	m_subtitle_pages.clear();
	m_dvb_subtitle_pages.clear();
	m_subtitle_fara_pts_de_la_ms = 0;

	if (start)
	{
		m_cue = new eCueSheet();
		m_timeshift_active = 1;
	}
	else
		m_timeshift_active = 0;
}

ePtr<iTsSource> eDVBServicePlay::createTsSource(eServiceReferenceDVB &ref)
{
	if (m_is_stream && ref.path == m_reference.path)
	{
		eHdsFluxHttp *s = new eHdsFluxHttp();
		m_hds_http = s;
		s->open(ref.path);
		/* the start reserve (the local relays of DVB-T2 and DAB+ from satellite, and the type 1 channels with an
		   http:// address, which need it more), from the setting of the relays' window; 400 ms when it is not there */
		std::string reserve;
		int ms = 400;
		if (!ePythonConfigQuery::getConfigValue("config.plugins.hdscomun.rezerva", reserve) && !reserve.empty())
			ms = atoi(reserve.c_str());
		s->setStartReserve(ms);
		return ePtr<iTsSource>(s);
	}
	eRawFile *f = new eRawFile();
	f->open(ref.path.c_str());
	return ePtr<iTsSource>(f);
}

void eDVBServicePlay::switchToTimeshift()
{
	if (m_timeshift_active)
		return;

	resetTimeshift(1);
	/* SoftCSA: nothing plays from the loop while the buffer plays (its playback demux and its thread are freed) */
	if (m_soft_decoder)
	{
		if (m_csa_session)
			m_csa_session->releaseHolds(); /* a wait for a late key ends now, the thread stops at once */
		m_soft_decoder->setDecoder(0);
		m_soft_decoder->stop();
	}

	eServiceReferenceDVB r = (eServiceReferenceDVB&)m_reference;
	r.path = m_timeshift_file;

	m_cue->seekTo(0, -1000);

	ePtr<iTsSource> source = createTsSource(r);
	m_service_handler_timeshift.tuneExt(r, 1, source, m_timeshift_file.c_str(), m_cue, 0, m_dvb_service); /* use the decoder demux for everything */

	eDebug("eDVBServicePlay::switchToTimeshift, in pause mode now.");
	pause();
	updateDecoder(true); /* mainly to switch off PCR, and to set pause */
}

void eDVBServicePlay::releaseDemuxBitrate()
{
	m_vbitrate = 0;
	m_abitrate = 0;
	m_vbitrate_pid = -1;
	m_abitrate_pid = -1;
	m_vbitrate_packets = false;
	m_abitrate_packets = false;
}

void eDVBServicePlay::releaseLiveBitrate()
{
	releaseDemuxBitrate();
	releaseLoopBitrate();
	releaseRecorderBitrate();
	m_bitrate_demux = nullptr;
}

void eDVBServicePlay::releaseLoopBitrate()
{
	if (!m_loop_bitrate)
		return;
	m_loop_bitrate = false;
	if (m_soft_decoder)
	{
		m_soft_decoder->setCountPID(0, -1);
		m_soft_decoder->setCountPID(1, -1);
	}
}

void eDVBServicePlay::releaseRecorderBitrate()
{
	if (m_bitrate_rec_timer)
		m_bitrate_rec_timer->stop();
	if (m_bitrate_rec)
	{
		/* a recording that stops: the guard of the record channel takes over first (eDVBTSRecorder::stop) */
		m_bitrate_rec->stop();
		m_bitrate_rec = 0;
	}
	if (m_bitrate_rec_fd >= 0)
	{
		::close(m_bitrate_rec_fd);
		m_bitrate_rec_fd = -1;
	}
	m_bitrate_rec_pid[0] = m_bitrate_rec_pid[1] = -1;
}

/* kbit/s of a slot of a counting recorder, the way the demux counter does it: 0 until the first window of at least
 * 500 ms, then the last window, the payload scaled by 99 % for the PES headers. counting == false: the slot does not
 * count now (no recorder), -1, and the next window starts when it counts again; bytes that went back (a new recorder)
 * start a new window. */
int eDVBServicePlay::recorderKbps(int slot, bool counting, uint64_t bytes)
{
	struct timespec ts;
	clock_gettime(CLOCK_MONOTONIC, &ts);
	const int64_t now_us = (int64_t)ts.tv_sec * 1000000 + ts.tv_nsec / 1000;
	if (!counting)
	{
		m_rec_us[slot] = 0;
		return -1;
	}
	if (!m_rec_us[slot] || bytes < m_rec_bytes[slot])
	{
		m_rec_bytes[slot] = bytes;
		m_rec_us[slot] = now_us;
		return m_rec_kbps[slot];
	}
	const int64_t delta_us = now_us - m_rec_us[slot];
	if (delta_us >= 500000)
	{
		m_rec_kbps[slot] = (int)((bytes - m_rec_bytes[slot]) * 8000ULL / (uint64_t)delta_us * 99 / 100);
		m_rec_bytes[slot] = bytes;
		m_rec_us[slot] = now_us;
	}
	return m_rec_kbps[slot];
}

/* SoftCSA: the recorder of the loop reads every packet of the service already (lib/service/servicedvbsoftdecoder.h) and
 * counts the payload of the PID there (iDVBTSRecorder::setCountPID), after the descrambler: no filter, no thread. A new
 * recorder of the loop (writer restart, play after a pause) goes on from the bytes before (eDVBSoftDecoder keeps them);
 * while the loop has no recorder nothing is known (-1). The counting stays on (two compares per packet in the recorder
 * thread) until the service or the loop goes, or the PID changes. */
int eDVBServicePlay::loopBitrate(bool audio, int pid)
{
	const int slot = audio ? 1 : 0;
	m_loop_bitrate = true;
	if (m_soft_decoder->getCountPID(slot) != pid)
	{
		m_soft_decoder->setCountPID(slot, pid);
		m_rec_us[slot] = 0;
		m_rec_kbps[slot] = 0;
	}
	uint64_t bytes = 0;
	const bool counting = m_soft_decoder->getCountedBytes(slot, bytes);
	return recorderKbps(slot, counting, bytes);
}

/* HiSilicon, encrypted service without the loop (descrambled by the hardware, or not at all): a TS tap of one PID gets
 * nothing there and a PES tap counts wrong, so a recorder of our own counts the payload of the video and the audio PID
 * (iDVBDemux::createCountingRecorder: PID 0 first, so it gets the data of its group; target /dev/null). For the driver
 * it is a recording, with the guard of the record channel (no buffer lost); refused on a demux where something else
 * records (their record groups stay free) or that the guard does not cover. Given back RECORDER_IDLE_MS after the last
 * query, and at once when the service goes, the PIDs change or the loop starts. */
int eDVBServicePlay::recorderBitrate(iDVBDemux *demux, const eDVBServicePMTHandler::program &program, bool audio, int pid)
{
	static const int RECORDER_IDLE_MS = 5000;
	const int slot = audio ? 1 : 0;
	int want[2] = { program.videoStreams.empty() ? -1 : program.videoStreams[0].pid, m_current_audio_pid };
	want[slot] = pid;
	for (int k = 0; k < 2; ++k)
		if (want[k] <= 0 || want[k] >= 0x1fff)
			want[k] = -1;
	if (m_bitrate_rec && (m_bitrate_rec_pid[0] != want[0] || m_bitrate_rec_pid[1] != want[1]))
		releaseRecorderBitrate(); /* other PIDs: a new recorder (the guard holds the record channel in between) */
	if (!m_bitrate_rec)
	{
		if (demux->createCountingRecorder(m_bitrate_rec) || !m_bitrate_rec)
		{
			m_bitrate_rec = 0;
			return -1;
		}
		m_bitrate_rec_fd = ::open("/dev/null", O_WRONLY | O_CLOEXEC);
		if (m_bitrate_rec_fd < 0)
		{
			m_bitrate_rec = 0;
			return -1;
		}
		m_bitrate_rec->setTargetFD(m_bitrate_rec_fd);
		m_bitrate_rec->addPID(0); /* PID 0 first: it opens the record group whose data comes to this recorder */
		for (int k = 0; k < 2; ++k)
		{
			m_rec_us[k] = 0;
			m_rec_kbps[k] = 0;
			if (want[k] > 0 && (k == 0 || want[1] != want[0]))
				m_bitrate_rec->addPID(want[k]);
			m_bitrate_rec->setCountPID(k, want[k]);
		}
		if (m_bitrate_rec->start() < 0)
		{
			eDebug("[eDVBServicePlay] bitrate: the counting recorder does not start");
			releaseRecorderBitrate();
			return -1;
		}
		m_bitrate_rec_pid[0] = want[0];
		m_bitrate_rec_pid[1] = want[1];
	}
	if (!m_bitrate_rec_timer)
	{
		m_bitrate_rec_timer = eTimer::create(eApp);
		CONNECT(m_bitrate_rec_timer->timeout, eDVBServicePlay::releaseRecorderBitrate);
	}
	m_bitrate_rec_timer->start(RECORDER_IDLE_MS, true);
	return recorderKbps(slot, m_bitrate_rec->getCountPID(slot) == pid, m_bitrate_rec->getCountedBytes(slot));
}

/* Live bitrate of the video PID or of the audio PID that is decoded (kbit/s, -1 = not measurable).
 * - SoftCSA loop running: counted in the recorder of the loop (loopBitrate), on every receiver.
 * - Free service: the PES tap of the data demux, where timeshift taps the same PIDs while the decoder runs (the decode
 *   demux can refuse a second filter on a PID the hardware decoder uses). Measured right on an Octagon SF8008 (HiSilicon,
 *   16.11.2026): a 720p H.264 service 9-14 Mbit/s, AC-3 448 read 439-445, an MP2 radio 249-260 kbit/s.
 * - Encrypted service without the loop (descrambled by the hardware, or not at all): the TS packets of the PID, their
 *   payload (the TS header and the adaptation field are never scrambled), so the number is right scrambled or clear. A
 *   PES tap of a scrambled PID gets no clear packets: on the SF8008 it counted 1-4 Mbit/s of a 1080i video and 10-70
 *   kbit/s of a constant AC-3 track (BR2, 16.11.2026). On the TS tap of the data demux (packets mode of the counter);
 *   on HiSilicon, where a TS tap of one PID gets nothing (the record groups of the driver, lib/dvb/hdspazademux.h), in a
 *   counting recorder of our own (recorderBitrate). Where neither can run: -1.
 * Nothing runs until the first query. A demux counter gives its filter back by itself when the queries stop and its
 * next getKbps() starts it again, so no timer is needed here.
 * -1 = nothing to measure (PVR, stream, timeshift, not tuned yet or no PMT yet, no such PID, no filter available right
 * now, an encrypted service where no TS packets can be counted, or the demux cannot make counters at all, which is final
 * for this service).
 * From the GPL-2.0 sources of a public enigma2 (commits 2d5bc2b55524 and ce2af803e20f, Huevos, 10.2026); the counting in
 * the SoftCSA recorder written again for this tree. */
int eDVBServicePlay::getLiveBitrate(bool audio)
{
	/* HTTP transport streams already pass through the source. Count only the
	 * selected program PIDs there, including a local relay, without recording
	 * the playback demux a second time. */
	if (m_is_stream && !m_timeshift_active && m_hds_http)
	{
		eDVBServicePMTHandler::program program;
		if (m_service_handler.getProgramInfo(program))
			return -1;
		const int pid = audio ? m_current_audio_pid :
			(program.videoStreams.empty() ? -1 : program.videoStreams[0].pid);
		return m_hds_http->bitrate(audio, pid);
	}
	ePtr<iDVBDemux> demux;
	if (m_is_pvr || m_is_stream || m_timeshift_active || m_service_handler.getDataDemux(demux) || !demux)
	{
		/* drop the counters: when this is live again the data demux may be another one */
		releaseLiveBitrate();
		return -1;
	}
	if (m_bitrate_demux != demux.operator->())
	{
		releaseLiveBitrate();
		m_bitrate_demux = demux.operator->();
	}

	eDVBServicePMTHandler::program program;
	if (m_service_handler.getProgramInfo(program))
		return -1;

	int pid = -1;
	if (audio)
		pid = m_current_audio_pid;
	else if (!program.videoStreams.empty())
		pid = program.videoStreams[0].pid;
	if (pid <= 0 || pid >= 0x2000)
		return -1;

	/* SoftCSA: the loop reads these packets anyway, the demux is left alone */
	if (m_soft_active && m_soft_decoder && m_soft_decoder->isRunning())
	{
		releaseDemuxBitrate();
		releaseRecorderBitrate();
		return loopBitrate(audio, pid);
	}
	releaseLoopBitrate();

	/* encrypted (same rule as sIsCrypted: CA descriptors in the PMT): TS packets, see above */
	const bool packets = program.isCrypted();
#if HAVE_HISILICON
	if (packets)
	{
		releaseDemuxBitrate();
		return recorderBitrate(demux, program, audio, pid);
	}
	releaseRecorderBitrate();
#endif

	if (m_bitrate_failed)
		return -1;

	ePtr<iDVBBitrateCounter> &counter = audio ? m_abitrate : m_vbitrate;
	int &counter_pid = audio ? m_abitrate_pid : m_vbitrate_pid;
	bool &counter_packets = audio ? m_abitrate_packets : m_vbitrate_packets;

	if (!counter || counter_pid != pid || counter_packets != packets)
	{
		if (!counter && demux->createBitrateCounter(counter))
		{
			counter = 0;
			m_bitrate_failed = true;
			return -1;
		}
		counter_pid = pid;
		counter_packets = packets;
		if (counter->start(pid, packets))
		{
			/* no filter right now (just zapped, no free filter), or no TS packets of one PID on this demux: the next
			   query tries again */
			counter_pid = -1;
			return -1;
		}
	}

	int kbps = counter->getKbps();
	if (kbps < 0)
	{
		/* the counter could not restart after it had stopped by itself: the next query starts over */
		counter_pid = -1;
	}
	return kbps;
}

void eDVBServicePlay::hdsArmCaStartup(bool crypted)
{
	if (m_hds_ca_start_armed || !crypted || !m_is_primary || m_is_pvr || m_is_stream ||
		m_is_paused || m_timeshift_enabled || m_timeshift_active || !m_decoder || !m_have_video_pid)
		return;
	m_hds_ca_start_armed = true;
	if (!m_hds_ca_start_timer)
	{
		m_hds_ca_start_timer = eTimer::create(eApp);
		CONNECT(m_hds_ca_start_timer->timeout, eDVBServicePlay::hdsCaStartup);
	}
	m_hds_ca_start_timer->start(3000, true);
}

void eDVBServicePlay::hdsCaStartup()
{
	if (m_hds_ca_start_done)
		return;
	if (!m_is_primary || m_is_pvr || m_is_stream || m_is_paused || m_timeshift_enabled || m_timeshift_active || !m_decoder || !m_have_video_pid)
	{
		m_hds_ca_start_done = true;
		return;
	}
	eDVBServicePMTHandler::program program;
	if (m_service_handler.getProgramInfo(program) || !program.isCrypted())
	{
		m_hds_ca_start_done = true;
		return;
	}
	pts_t pts = 0;
	const int pts_result = m_decoder->getPTS(1, pts);
	bool valid = !pts_result && pts > 0;
	if (!m_hds_ca_start_checked)
	{
		m_hds_ca_start_pts = valid ? pts : 0;
		m_hds_ca_start_checked = true;
		m_hds_ca_start_timer->start(500, true);
		return;
	}
	m_hds_ca_start_done = true;
	if (valid && m_hds_ca_start_pts > 0 && pts != m_hds_ca_start_pts)
		return;
	// No moving picture after two spaced reads: retry the local CA request
	// once, keeping the service, tuner, decoder and softcam process running.
	const bool retried = m_service_handler.retryCaStartup();
	/* Date ale canalului curent, nu rezolutia ramasa in driver de la canalul anterior.
	   Refuzul reluarii poate insemna CI, serviciu partajat sau client CA nepregatit. */
	eDebug("[eDVBServicePlay] pornire criptata fara cadre: ref=%s vpid=%d tip=%d pcr=%d "
		"pts_initial=%lld pts_final=%lld pts_rezultat=%d soft_csa=%d ci=%d reluare_ca=%d",
		m_reference.toString().c_str(), program.videoStreams.empty() ? -1 : program.videoStreams[0].pid,
		program.videoStreams.empty() ? -1 : program.videoStreams[0].type, program.pcrPid,
		(long long)m_hds_ca_start_pts, (long long)pts, pts_result, (int)m_soft_active,
		(int)(eDVBCIInterfaces::getInstance() && eDVBCIInterfaces::getInstance()->isHandlerAssigned(&m_service_handler)),
		(int)retried);
	if (retried)
		eDebug("[eDVBServicePlay] encrypted startup without moving video PTS: CA subscription retried once");
}

void eDVBServicePlay::updateDecoder(bool sendSeekableStateChanged)
{
	/* HiSilicon shares the audio/video player: even starting video before a late audio stop can rebuild it.
	   The timer retries on the main loop after the online radio workers have closed their devices. */
	if (hdsAmanaDupaRadio(true, sendSeekableStateChanged))
		return;
	/* A fresh PMT may reach here before the retry timer after release: consume the postponed update once. */
	if (m_hds_radio_asteapta)
	{
		sendSeekableStateChanged = sendSeekableStateChanged || m_hds_radio_seekable_amanat;
		m_hds_radio_eliberare->stop();
		m_hds_radio_asteapta = m_hds_radio_decoder_amanat = m_hds_radio_seekable_amanat = false;
	}
	int vpid = -1, vpidtype = -1, pcrpid = -1, tpid = -1, achannel = -1, ac3_delay=-1, pcm_delay=-1;
	bool mustPlay = false;

	eDVBServicePMTHandler &h = m_timeshift_active ? m_service_handler_timeshift : m_service_handler;

	eDVBServicePMTHandler::program program;
	if (h.getProgramInfo(program))
		eDebug("getting program info failed.");
	else
	{
		eDebugNoNewLine("have %zd video stream(s)", program.videoStreams.size());
		if (!program.videoStreams.empty())
		{
			eDebugNoNewLine(" (");
			for (std::vector<eDVBServicePMTHandler::videoStream>::const_iterator
				i(program.videoStreams.begin());
				i != program.videoStreams.end(); ++i)
			{
				if (vpid == -1)
				{
					vpid = i->pid;
					vpidtype = i->type;
				}
				if (i != program.videoStreams.begin())
					eDebugNoNewLine(", ");
				eDebugNoNewLine("%04x", i->pid);
			}
			eDebugNoNewLine(")");
		}
		eDebugNoNewLine(", and %zd audio stream(s)", program.audioStreams.size());
		if (!program.audioStreams.empty())
		{
			eDebugNoNewLine(" (");
			for (std::vector<eDVBServicePMTHandler::audioStream>::const_iterator
				i(program.audioStreams.begin());
				i != program.audioStreams.end(); ++i)
			{
				if (i != program.audioStreams.begin())
					eDebugNoNewLine(", ");
				eDebugNoNewLine("%04x", i->pid);
			}
			eDebugNoNewLine(")");
		}
		eDebugNoNewLine(", and the pcr pid is %04x", program.pcrPid);
		pcrpid = program.pcrPid;
		eDebug(", and the text pid is %04x", program.textPid);
		tpid = program.textPid;
		/* HDSatelit (0.7.5, TC308): pistele din PMT pe care nucleul nu le cunoaste, cu etichetele descriptorilor lor
		   ("pid:stream_type:inregistrare[etichete]"), in jurnalul interfetei la fiecare zap: un canal fara sunet sau fara
		   imagine se lamureste din jurnal (asistenta, op citeste), fara taste pe ecranul omului */
		if (!program.pisteNecunoscute.empty())
		{
			std::string hds_piste;
			char hds_piesa[24];
			for (std::vector<eDVBServicePMTHandler::program::pistaNecunoscuta>::const_iterator
				i(program.pisteNecunoscute.begin()); i != program.pisteNecunoscute.end(); ++i)
			{
				snprintf(hds_piesa, sizeof(hds_piesa), "%s%04x:%02x:%08x[", hds_piste.empty() ? "" : ", ",
					(unsigned int)(i->pid & 0x1fff), (unsigned int)(i->stream_type & 0xff), (unsigned int)i->inregistrare);
				hds_piste += hds_piesa;
				for (int e = 0; e < i->nr_etichete && e < eDVBServicePMTHandler::program::pistaNecunoscuta::MAX_ETICHETE; ++e)
				{
					snprintf(hds_piesa, sizeof(hds_piesa), "%s%02x", e ? "," : "", (unsigned int)i->etichete[e]);
					hds_piste += hds_piesa;
				}
				hds_piste += "]";
			}
			eDebug("[eDVBServicePlay] piste necunoscute in PMT: %s", hds_piste.c_str());
		}
	}

	if (!m_decoder)
	{
#if HAVE_HISILICON
		/* the tuning came back after a failure: the still picture gives video0 to the real decoder */
		hdsEcranNegruOprit();
#endif
		/* SoftCSA: the decoder plays from the playback demux fed by the loop */
		if (m_soft_active && m_soft_decoder && !m_timeshift_active)
			m_decode_demux = m_soft_decoder->getDecodeDemux();
		else
			acquireDecodeDemux(h);
		if (m_decode_demux)
		{
			/* Negative selectors preserve the legacy primary=0/1 demux API. */
			if (m_hds_video_target > 1)
				m_decode_demux->getMPEGDecoder(m_decoder, -m_hds_video_target);
			else
				m_decode_demux->getMPEGDecoder(m_decoder, m_is_primary);
			if (m_decoder)
				decoderCreated();
			if (m_decoder)
				m_decoder->connectVideoEvent(sigc::mem_fun(*this, &eDVBServicePlay::video_event), m_video_event_connection);
			if (m_decoder && m_soft_active && m_soft_decoder && !m_timeshift_active)
				m_soft_decoder->setDecoder(m_decoder);
			if (m_is_primary)
			{
				m_teletext_parser = new eDVBTeletextParser(m_decode_demux);
				m_teletext_parser->connectNewPage(sigc::mem_fun(*this, &eDVBServicePlay::newSubtitlePage), m_new_subtitle_page_connection);
				m_subtitle_parser = new eDVBSubtitleParser(m_decode_demux);
				m_subtitle_parser->connectNewPage(sigc::mem_fun(*this, &eDVBServicePlay::newDVBSubtitlePage), m_new_dvb_subtitle_page_connection);
				if (m_timeshift_changed)
				{
					ePyObject subs = getCachedSubtitle();
					if (subs != Py_None)
					{
						int type = PyLong_AsLong(PyTuple_GET_ITEM(subs, 0)),
						    pid = PyLong_AsLong(PyTuple_GET_ITEM(subs, 1)),
						    comp_page = PyLong_AsLong(PyTuple_GET_ITEM(subs, 2)), // ttx page
						    anc_page = PyLong_AsLong(PyTuple_GET_ITEM(subs, 3)); // ttx magazine
						if (type == 0) // dvb
						{
							m_subtitle_parser->start(pid, comp_page, anc_page);
							if (m_subtitle_widget)
								m_subtitle_widget->setDvbSubtitleSource(m_subtitle_parser->getObservationGeneration(), pid, comp_page, anc_page);
						}
						else if (type == 1) // ttx
							m_teletext_parser->setPageAndMagazine(comp_page, anc_page);
					}
					Py_DECREF(subs);
				}
			}
		}
		if (m_cue)
			m_cue->setDecodingDemux(m_decode_demux, m_decoder);
		mustPlay = true;
	}

	m_timeshift_changed = 0;

	if (m_decoder)
	{
		bool wasSeekable = m_decoder->getVideoProgressive() != -1;
		if (m_dvb_service)
		{
			achannel = m_dvb_service->getCacheEntry(eDVBService::cACHANNEL);
			ac3_delay = m_dvb_service->getCacheEntry(eDVBService::cAC3DELAY);
			pcm_delay = m_dvb_service->getCacheEntry(eDVBService::cPCMDELAY);
		}
		else // subservice
		{
			eServiceReferenceDVB ref;
			m_service_handler.getServiceReference(ref);
			eServiceReferenceDVB parent = ref.getParentServiceReference();
			if (!parent)
				parent = ref;
			if (parent)
			{
				ePtr<eDVBResourceManager> res_mgr;
				if (!eDVBResourceManager::getInstance(res_mgr))
				{
					ePtr<iDVBChannelList> db;
					if (!res_mgr->getChannelList(db))
					{
						ePtr<eDVBService> origService;
						if (!db->getService(parent, origService))
						{
		 					ac3_delay = origService->getCacheEntry(eDVBService::cAC3DELAY);
							pcm_delay = origService->getCacheEntry(eDVBService::cPCMDELAY);
						}
					}
				}
			}
		}

		setAC3Delay(ac3_delay == -1 ? 0 : ac3_delay);
		setPCMDelay(pcm_delay == -1 ? 0 : pcm_delay);

		m_decoder->setVideoPID(vpid, vpidtype);
		selectAudioStream();

		/* the loop of SoftCSA is a playback for the decoder: an explicit PCR PID breaks the picture on HiSilicon */
		if (
#if HAVE_HISILICON
			((m_hds_sunet_cedat || m_current_audio_pid < 0) && m_is_primary && ((m_is_pvr && !m_is_stream) || m_timeshift_active)) ||
#endif
			!(m_is_pvr || m_timeshift_active || !m_is_primary || m_soft_active))
			m_decoder->setSyncPCR(pcrpid);
		else
			m_decoder->setSyncPCR(-1);

		if (m_is_primary)
		{
			m_decoder->setTextPID(tpid);
			m_teletext_parser->start(program.textPid);
		}

		if (vpid > 0 && vpid < 0x2000)
			;
		else
		{
			std::string radio_pic;
			if (!ePythonConfigQuery::getConfigValue("config.misc.radiopic", radio_pic))
				m_decoder->setRadioPic(radio_pic);
		}

		int decoder_result = mustPlay ? m_decoder->play() : m_decoder->set();
		/* a new decoder on a recording or on the timeshift buffer: its PTS can be the one of the stream before for a
		   moment, while the demux already brings pages tens of seconds ahead (hdssubtitraresincron.h) */
		if (mustPlay)
			hdsSubtitrareLiniste(hdssub::LINISTE_PORNIRE_MS);
		if (!decoder_result)
		{
			m_hds_zap.marcaj(hdsjzap::Zap::DECODOR_PREGATIT);
			if (m_soft_active && m_csa_session)
				m_csa_session->decoderReady();
		}
		hdsPozaRadio(vpid);
		m_hds_zap.program(program, vpid, vpidtype);
		if (!m_hds_amana_gui)
			m_hds_zap.programGata();

		m_decoder->setAudioChannel(achannel);

		/* don't worry about non-existing services, nor pvr services */
		if (m_dvb_service)
		{
				/* (audio pid will be set in selectAudioTrack */
			m_dvb_service->setCacheEntry(eDVBService::cVPID, vpid);
			m_dvb_service->setCacheEntry(eDVBService::cVTYPE, vpidtype == eDVBVideo::MPEG2 ? -1 : vpidtype);
			m_dvb_service->setCacheEntry(eDVBService::cPCRPID, pcrpid);
			m_dvb_service->setCacheEntry(eDVBService::cTPID, tpid);
		}
		if (!sendSeekableStateChanged && (m_decoder->getVideoProgressive() != -1) != wasSeekable)
			sendSeekableStateChanged = true;
	}
	m_have_video_pid = (vpid > 0 && vpid < 0x2000);
	hdsArmCaStartup(program.isCrypted());

	if (sendSeekableStateChanged)
	{
		if (m_hds_amana_gui)
			m_hds_seekable_amana = true;
		else
			m_event((iPlayableService*)this, evSeekableStatusChanged);
	}
}

void eDVBServicePlay::softCsaProgram()
{
	/* only the live service of the main window (not files, streams or the second window), and not before its tuning
	   (the softcam may connect while nothing plays yet) or while the timeshift buffer plays */
	if (m_is_pvr || m_is_stream || !m_is_primary || m_timeshift_active)
		return;
	{
		eUsePtr<iDVBChannel> channel;
		if (m_service_handler.getChannel(channel) || !channel)
			return;
	}
	if (m_soft_decoder && m_soft_decoder->isRunning())
		m_soft_decoder->updatePids();
	/* the loop test: any live service through the loop, without descrambling (the picture of a free service shows
	   that recorder -> dvr -> playback demux -> decoder works on this receiver) */
	if (!m_csa_session && !m_soft_active && !m_soft_proba && ::access("/tmp/hds-softcsa-bucla", F_OK) == 0)
	{
		m_soft_proba = true;
		eDebug("[eDVBServicePlay] SoftCSA: loop test on %s (/tmp/hds-softcsa-bucla)", m_reference.toString().c_str());
		softCsaSwitch(true);
		return;
	}
	if (m_soft_proba)
		return;
	eDVBServicePMTHandler::program program;
	if (m_service_handler.getProgramInfo(program))
		return;
	if (m_csa_session)
		m_csa_session->setInitialVideoPid(program.videoStreams.empty() ? 0 : program.videoStreams.front().pid);
	/* CSA-ALT exists only with VideoGuard: the first ECM of that system is analyzed (the program from the PIDs kept has
	   the CAIDs of the channel list, without ECM PIDs) */
	uint16_t ecm_pid = 0, caid = 0;
	bool videoguard = false;
	for (std::list<eDVBServicePMTHandler::program::capid_pair>::const_iterator i(program.caids.begin());
		i != program.caids.end(); ++i)
	{
		if (!hdssoftcsa::videoGuard(i->caid))
			continue;
		videoguard = true;
		if (hdssoftcsa::pidEcmBun(i->capid))
		{
			ecm_pid = i->capid;
			caid = i->caid;
			break;
		}
	}
	/* 0.7.4: the loop started before the PMT from the memory of the service, and the PMT has no VideoGuard ECM: the
	   channel cannot be CSA-ALT now, the decoder goes back to the live demux (a session activated from the ECM of this zap
	   stays as before) */
	if (hdssoftcsa::inapoiPePlaca(program.pmtPid != -1,
		m_soft_active && m_csa_session && m_csa_session->activatedFromCache(), ecm_pid != 0))
	{
		eDebug("[eDVBServicePlay] SoftCSA: the PMT has no VideoGuard ECM, the decoder goes back to the live demux");
		softCsaSwitch(false);
		m_csa_session = 0;
		return;
	}
	if ((m_csa_session && m_csa_session->isEcmAnalyzed()) || !program.isCrypted())
		return;
	/* a session for this service, inactive until the ECM (or the memory of the service) says CSA-ALT */
	auto newSession = [this, &program]() -> bool {
		m_csa_session = new eDVBCSASession((eServiceReferenceDVB&)m_reference,
			m_is_primary && !m_is_pvr && !m_is_stream && !m_timeshift_active ? m_soft_cw_after_ms : 0);
		if (!m_csa_session->init())
		{
			eWarning("[eDVBServicePlay] SoftCSA: session init failed");
			m_csa_session = 0;
			return false;
		}
		m_csa_session->setInitialVideoPid(program.videoStreams.empty() ? 0 : program.videoStreams.front().pid);
		/* a CI module descrambling this service keeps it on the hardware */
		eDVBServicePMTHandler *handler = &m_service_handler;
		m_csa_session->shouldSuppressActivation = [handler]() {
			eDVBCIInterfaces *ci = eDVBCIInterfaces::getInstance();
			return ci && ci->isHandlerAssigned(handler);
		};
		m_csa_session->activated.connect(sigc::mem_fun(*this, &eDVBServicePlay::softCsaActivated));
		return true;
	};
	/* 0.7.4 (lib/service/hdssoftcsapornire.h): a service known as CSA-ALT (its ECM analyzed since the interface started)
	   and no decoder yet, i.e. the start with the PIDs kept, at the tuning, before the PMT: the loop starts now and the
	   decoder is made on it from the beginning. Skipped: the decoder on the live demux, the wait for the PMT and the
	   ECM, the release and the new decoder at the activation. Nothing goes to Python here (the info of the zap follows
	   as before); without the conditions, or when something fails, the service starts as before. */
	hdssoftcsa::Pornire p;
	p.principal = m_is_primary;
	p.fisier = m_is_pvr;
	p.flux = m_is_stream;
	p.timeshift = m_timeshift_active;
	p.decodor = m_decoder ? true : false;
	p.sesiune = m_csa_session ? true : false;
	p.videoguard = videoguard;
	if (!p.decodor && !p.sesiune && videoguard)
	{
		p.csa_alt = eDVBCSASession::cachedCsaAlt((eServiceReferenceDVB&)m_reference);
		eDVBCAHandler *h = eDVBCAHandler::getInstance();
		p.gata = h && h->softCsaReady();
		eDVBCIInterfaces *ci = eDVBCIInterfaces::getInstance();
		p.ci = ci && ci->isHandlerAssigned(&m_service_handler);
	}
	/* SCS0612A (06.12.2026, AS559, Vu+ Solo2): pornirea devreme numai pe HiSilicon; pe Broadcom driverul Vu+ cadea la
	   fiecare trezire din standby pe un canal stiut CSA-ALT (Oops in NEXUS_Playpump_ClosePidChannel la 0,27 s dupa
	   pornirea decodorului, dedusa ca pornire devreme), iar drumul obisnuit merge (lib/service/hdssoftcsapornire.h) */
#if HAVE_HISILICON
	p.placa = true;
#else
	p.placa = false;
#endif
	if (hdssoftcsa::opritaDePlaca(p))
		eDebug("[eDVBServicePlay] SoftCSA: %s known as CSA-ALT, no early start on this receiver (Broadcom): the decoder "
			"starts on the live demux first", m_reference.toString().c_str());
	if (hdssoftcsa::pornesteDevreme(p) && newSession())
	{
		/* the decode demux the decoder on the live demux would take: the CA PMT from memory goes out right after this
		   only with it (eDVBServicePMTHandler::trimiteCaDinMemorie), with the demuxes of today */
		ePtr<iDVBDemux> placa;
		m_service_handler.getDecodeDemux(placa);
		m_soft_decoder = new eDVBSoftDecoder(m_service_handler);
		m_soft_decoder->setDescrambler(ePtr<iServiceScrambled>((iServiceScrambled*)m_csa_session));
		m_csa_session->armHolds();
		/* The recorder can run before start() returns. Activate and register its
		   CW target first, so that its first buffer cannot pass through inactive.
		   The outer updateDecoder creates the decoder once the loop is ready. */
		m_soft_active = true;
		if (m_csa_session->activateFromCache())
		{
			m_csa_session->holdForDecoder();
			m_service_handler.startCachedCa();
			if (m_soft_decoder->start() == 0)
			{
				eDebug("[eDVBServicePlay] SoftCSA: %s known as CSA-ALT, the loop starts before the PMT",
					m_reference.toString().c_str());
				return;
			}
		}
		m_soft_active = false;
		m_csa_session->releaseHolds();
		m_soft_decoder->stop();
		eWarning("[eDVBServicePlay] SoftCSA: no early start, the service starts as before");
		m_soft_decoder = 0;
		m_csa_session = 0;
	}
	if (!ecm_pid)
		return;
	if (!m_csa_session)
	{
		eDVBCAHandler *h = eDVBCAHandler::getInstance();
		if (!h || !h->softCsaReady())
		{
			eDebug("[eDVBServicePlay] SoftCSA: not ready (libdvbcsa, softcam with protocol 3 and extended CW), CAID %04X left to the hardware", caid);
			return;
		}
		if (!newSession())
			return;
	}
	ePtr<iDVBDemux> demux;
	if (!m_service_handler.getDataDemux(demux) && demux)
	{
		eDebug("[eDVBServicePlay] SoftCSA: ECM monitor PID %04X CAID %04X", ecm_pid, caid);
		m_csa_session->startECMMonitor(demux, ecm_pid, caid);
	}
}

void eDVBServicePlay::softCsaActivated(bool active)
{
	eDebug("[eDVBServicePlay] SoftCSA session %s", active ? "active: the decoder plays from the loop" : "inactive");
	if (active)
		softCsaSwitch(true);
	else if (m_soft_active)
		softCsaSwitch(false);
}

void eDVBServicePlay::softCsaReleaseDecoder()
{
	hdsSpeechChanged();
	/* like resetTimeshift: the decoder, its demux and the parsers on it go; the subtitles chosen come back on the next
	   decoder (m_timeshift_changed, getCachedSubtitle in updateDecoder) */
	if (m_soft_decoder)
		m_soft_decoder->setDecoder(0);
	m_decode_demux = 0;
	m_decoder = 0;
	m_teletext_parser = 0;
	m_rds_decoder = 0;
	m_subtitle_parser = 0;
	m_new_subtitle_page_connection = 0;
	m_new_dvb_subtitle_page_connection = 0;
	m_rds_decoder_event_connection = 0;
	m_video_event_connection = 0;
	m_timeshift_changed = 1;
	m_subtitle_sync_timer->stop();
	m_subtitle_pages.clear();
	m_dvb_subtitle_pages.clear();
	m_subtitle_fara_pts_de_la_ms = 0;
}

void eDVBServicePlay::softCsaSwitch(bool soft)
{
	if (soft == m_soft_active || m_timeshift_active)
		return;
	if (soft)
	{
#if !HAVE_HISILICON
		/* SCS0612A (06.12.2026, AS559, Vu+ Solo2): in afara HiSilicon decodorul buclei nu e niciodata primul decodor al
		   serviciului. Activarea din memorie (eDVBCSASession::startECMMonitor, canal stiut CSA-ALT cand PMT-ul vine inaintea
		   decodorului) ajunge aici sincron, inaintea lui updateDecoder: fara asta decodorul s-ar face direct pe bucla, ca la
		   pornirea devreme oprita in softCsaProgram (hdssoftcsapornire.h). Intai decodorul pe demuxul viu, oprit apoi cu
		   VIDEO_STOP si AUDIO_STOP de softCsaReleaseDecoder (destructorul lui), ca pe drumul care merge pe Vu+. */
		if (!m_decoder)
		{
			eDebug("[eDVBServicePlay] SoftCSA: no decoder yet, the decoder starts on the live demux before the loop");
			updateDecoder();
		}
#endif
		if (!m_soft_decoder)
			m_soft_decoder = new eDVBSoftDecoder(m_service_handler);
		m_soft_decoder->setDescrambler(m_csa_session ? ePtr<iServiceScrambled>((iServiceScrambled*)m_csa_session) : ePtr<iServiceScrambled>());
		softCsaReleaseDecoder();
		if (m_csa_session)
			m_csa_session->armHolds();
		if (m_soft_decoder->start() != 0)
		{
			eWarning("[eDVBServicePlay] SoftCSA: the loop does not start, the decoder stays on the live demux");
			m_soft_decoder = 0;
			updateDecoder(true);
			return;
		}
		m_soft_active = true;
	}
	else
	{
		softCsaReleaseDecoder();
		m_soft_active = false;
		if (m_soft_decoder)
		{
			if (m_csa_session)
				m_csa_session->releaseHolds();
			m_soft_decoder->stop();
			m_soft_decoder = 0;
		}
	}
	updateDecoder(true);
	m_event((iPlayableService*)this, evUpdatedInfo);
}

void eDVBServicePlay::softCsaStop()
{
	m_softcam_connected.disconnect();
	if (m_soft_decoder)
	{
		if (m_csa_session)
			m_csa_session->releaseHolds(); /* the zap does not wait for a late key */
		m_soft_decoder->setDecoder(0);
		m_soft_decoder->stop();
		m_soft_decoder = 0;
	}
	m_soft_active = m_soft_proba = false;
	m_timeshift_csa_session = 0;
	m_csa_session = 0;
}

void eDVBServicePlay::loadCuesheet()
{
	std::string filename = m_reference.path + ".cuts";
	
	m_cue_entries.clear();

	FILE *f = fopen(filename.c_str(), "rb");

	if (f)
	{
		eDebug("loading cuts..");
		while (1)
		{
			unsigned long long where;
			unsigned int what;
			
			if (!fread(&where, sizeof(where), 1, f))
				break;
			if (!fread(&what, sizeof(what), 1, f))
				break;
			
#if BYTE_ORDER == LITTLE_ENDIAN
			where = bswap_64(where);
#endif
			what = ntohl(what);
			
			if (what > 3)
				break;
			
			m_cue_entries.insert(cueEntry(where, what));
		}
		fclose(f);
		eDebug("%zd entries", m_cue_entries.size());
	} else
		eDebug("cutfile not found!");
	
	m_cuesheet_changed = 0;
	cutlistToCuesheet();
	m_event((iPlayableService*)this, evCuesheetChanged);
}

void eDVBServicePlay::saveCuesheet()
{
	std::string filename = m_reference.path + ".cuts";
	
	FILE *f = fopen(filename.c_str(), "wb");

	if (f)
	{
		unsigned long long where;
		int what;

		for (std::multiset<cueEntry>::iterator i(m_cue_entries.begin()); i != m_cue_entries.end(); ++i)
		{
#if BYTE_ORDER == BIG_ENDIAN
			where = i->where;
#else
			where = bswap_64(i->where);
#endif
			what = htonl(i->what);
			fwrite(&where, sizeof(where), 1, f);
			fwrite(&what, sizeof(what), 1, f);
			
		}
		fclose(f);
	}
	
	m_cuesheet_changed = 0;
}

void eDVBServicePlay::cutlistToCuesheet()
{
	if (!m_cue)
	{
		eDebug("no cue sheet");
		return;
	}	
	m_cue->clear();
	
	if (!m_cutlist_enabled)
	{
		m_cue->commitSpans();
		eDebug("cutlists were disabled");
		return;
	}

	pts_t in = 0, out = 0, length = 0;
	
	getLength(length);
		
	std::multiset<cueEntry>::iterator i(m_cue_entries.begin());
	
	int have_any_span = 0;
	
	while (1)
	{
		if (i == m_cue_entries.end())
		{
			if (!have_any_span && !in)
				break;
			out = length;
		} else {
			if (i->what == 0) /* in */
			{
				in = i++->where;
				continue;
			} else if (i->what == 1) /* out */
				out = i++->where;
			else /* mark (2) or last play position (3) */
			{
				i++;
				continue;
			}
		}
		
		if (in < 0)
			in = 0;
		if (out < 0)
			out = 0;
		if (in > length)
			in = length;
		if (out > length)
			out = length;
		
		if (in < out)
		{
			have_any_span = 1;
			m_cue->addSourceSpan(in, out);
			in = out = 0;
		}
		
		in = length;
		
		if (i == m_cue_entries.end())
			break;
	}
	m_cue->commitSpans();
}

RESULT eDVBServicePlay::enableSubtitles(eWidget *parent, ePyObject tuple)
{
	if (m_subtitle_widget)
		disableSubtitles(parent);

	ePyObject entry;
	int tuplesize = 0;
	int type = 0;

	if (!PyTuple_Check(tuple))
		goto error_out;

	tuplesize = PyTuple_Size(tuple);
	if (tuplesize < 1)
		goto error_out;

	entry = PyTuple_GET_ITEM(tuple, 0);

	if (!PyLong_Check(entry))
		goto error_out;

	type = PyLong_AsLong(entry);
	if (PyErr_Occurred())
		goto error_out;

	if (type == 2)  // a subtitle file (setExternalSubtitles): (2, 100 + index, ...)
	{
		int numar;
		if (tuplesize < 2)
			goto error_out;
		entry = PyTuple_GET_ITEM(tuple, 1);
		if (!PyLong_Check(entry))
			goto error_out;
		numar = PyLong_AsLong(entry);
		if (PyErr_Occurred())
			goto error_out;
		if (numar < 100 || numar - 100 >= (int)m_external_subtitles.size())
		{
			eDebug("[eDVBServicePlay] no subtitle file %d", numar - 100);
			return -1;
		}
		/* teletext and DVB subtitles stay quiet while a file is shown */
		if (m_teletext_parser)
		{
			m_teletext_parser->setPageAndMagazine(-1, -1);
			m_subtitle_pages.clear();
		}
		if (m_subtitle_parser)
		{
			m_subtitle_parser->stop();
			m_dvb_subtitle_pages.clear();
		}
		m_subtitle_sync_timer->stop();
		m_subtitle_widget = new eSubtitleWidget(parent);
		m_subtitle_widget->resize(parent->size()); /* full size */
		m_external_active = numar - 100;
		m_external_shown.clear();
		eDebug("[eDVBServicePlay] subtitle file %d (%s) on", m_external_active, m_external_subtitles[m_external_active].name.c_str());
		externalTick();
		return 0;
	}
	m_external_active = -1;
	m_external_shown.clear();
	if (type == 1)  // teletext subtitles
	{
		int page, magazine, pid;
		if (tuplesize < 4)
			goto error_out;

		if (!m_teletext_parser)
		{
			eDebug("enable teletext subtitles.. no parser !!!");
			return -1;
		}

		entry = PyTuple_GET_ITEM(tuple, 1);
		if (!PyLong_Check(entry))
			goto error_out;
		pid = PyLong_AsLong(entry);
		if (PyErr_Occurred())
			goto error_out;

		entry = PyTuple_GET_ITEM(tuple, 2);
		if (!PyLong_Check(entry))
			goto error_out;
		page = PyLong_AsLong(entry);
		if (PyErr_Occurred())
			goto error_out;

		entry = PyTuple_GET_ITEM(tuple, 3);
		if (!PyLong_Check(entry))
			goto error_out;
		magazine = PyLong_AsLong(entry);
		if (PyErr_Occurred())
			goto error_out;

		m_subtitle_widget = new eSubtitleWidget(parent);
		m_subtitle_widget->resize(parent->size()); /* full size */
		m_teletext_parser->setPageAndMagazine(page, magazine);
		if (m_dvb_service)
			m_dvb_service->setCacheEntry(eDVBService::cSUBTITLE,((pid&0xFFFF)<<16)|((page&0xFF)<<8)|(magazine&0xFF));
	}
	else if (type == 0)
	{
		int pid = 0, composition_page_id = 0, ancillary_page_id = 0;
		if (!m_subtitle_parser)
		{
			eDebug("enable dvb subtitles.. no parser !!!");
			return -1;
		}
		if (tuplesize < 4)
			goto error_out;

		entry = PyTuple_GET_ITEM(tuple, 1);
		if (!PyLong_Check(entry))
			goto error_out;
		pid = PyLong_AsLong(entry);
		if (PyErr_Occurred())
			goto error_out;

		entry = PyTuple_GET_ITEM(tuple, 2);
		if (!PyLong_Check(entry))
			goto error_out;
		composition_page_id = PyLong_AsLong(entry);
		if (PyErr_Occurred())
			goto error_out;

		entry = PyTuple_GET_ITEM(tuple, 3);
		if (!PyLong_Check(entry))
			goto error_out;
		ancillary_page_id = PyLong_AsLong(entry);
		if (PyErr_Occurred())
			goto error_out;

		m_subtitle_widget = new eSubtitleWidget(parent);
		m_subtitle_widget->resize(parent->size()); /* full size */
		m_subtitle_parser->start(pid, composition_page_id, ancillary_page_id);
		m_subtitle_widget->setDvbSubtitleSource(m_subtitle_parser->getObservationGeneration(), pid, composition_page_id, ancillary_page_id);
		if (m_dvb_service)
			m_dvb_service->setCacheEntry(eDVBService::cSUBTITLE, ((pid&0xFFFF)<<16)|((composition_page_id&0xFF)<<8)|(ancillary_page_id&0xFF));
	}
	else
		goto error_out;
	return 0;
error_out:
	if (PyErr_Occurred())
		PyErr_Print();
	eDebug("enableSubtitles needs a tuple as 2nd argument!\n"
		"for teletext subtitles (0, pid, teletext_page, teletext_magazine)\n"
		"for dvb subtitles (1, pid, composition_page_id, ancillary_page_id)");
	return -1;
}

RESULT eDVBServicePlay::disableSubtitles(eWidget *parent)
{
	delete m_subtitle_widget;
	m_subtitle_widget = 0;
	m_external_active = -1;
	m_external_shown.clear();
	if (m_subtitle_parser)
	{
		m_subtitle_parser->stop();
		m_dvb_subtitle_pages.clear();
	}
	if (m_teletext_parser)
	{
		m_teletext_parser->setPageAndMagazine(-1, -1);
		m_subtitle_pages.clear();
	}
	if (m_dvb_service)
		m_dvb_service->setCacheEntry(eDVBService::cSUBTITLE, -1);
	return 0;
}

PyObject *eDVBServicePlay::getCachedSubtitle()
{
	if (m_dvb_service)
	{
		int tmp = m_dvb_service->getCacheEntry(eDVBService::cSUBTITLE);
		if (tmp != -1)
		{
			unsigned int data = (unsigned int)tmp;
			int pid = (data&0xFFFF0000)>>16;
			ePyObject tuple = PyTuple_New(4);
			eDVBServicePMTHandler::program program;
			eDVBServicePMTHandler &h = m_timeshift_active ? m_service_handler_timeshift : m_service_handler;
			if (!h.getProgramInfo(program))
			{
				if (program.textPid==pid) // teletext
					PyTuple_SET_ITEM(tuple, 0, PyLong_FromLong(1)); // type teletext
				else
					PyTuple_SET_ITEM(tuple, 0, PyLong_FromLong(0)); // type dvb
				PyTuple_SET_ITEM(tuple, 1, PyLong_FromLong(pid)); // pid
				PyTuple_SET_ITEM(tuple, 2, PyLong_FromLong((data&0xFF00)>>8)); // composition_page / page
				PyTuple_SET_ITEM(tuple, 3, PyLong_FromLong(data&0xFF)); // ancillary_page / magazine
				return tuple;
			}
		}
	}
	Py_RETURN_NONE;
}

PyObject *eDVBServicePlay::getSubtitleList()
{
	if (!m_teletext_parser && m_external_subtitles.empty())
		Py_RETURN_NONE;

	ePyObject l = PyList_New(0);
	std::set<int> added_ttx_pages;

	eDVBServicePMTHandler &h = m_timeshift_active ? m_service_handler_timeshift : m_service_handler;
	eDVBServicePMTHandler::program program;
	bool program_info = m_teletext_parser && !h.getProgramInfo(program);
	if (m_teletext_parser && !program_info)
		eDebug("getting program info failed.");
	if (program_info)
	{
		for (std::vector<eDVBServicePMTHandler::subtitleStream>::iterator it(program.subtitleStreams.begin());
			it != program.subtitleStreams.end(); ++it)
		{
			switch(it->subtitling_type)
			{
				case 0x01: // ebu teletext subtitles
				{
					int page_number = it->teletext_page_number & 0xFF;
					int magazine_number = it->teletext_magazine_number & 7;
					int hash = magazine_number << 8 | page_number;
					if (added_ttx_pages.find(hash) == added_ttx_pages.end())
					{
						ePyObject tuple = PyTuple_New(5);
						PyTuple_SET_ITEM(tuple, 0, PyLong_FromLong(1));
						PyTuple_SET_ITEM(tuple, 1, PyLong_FromLong(it->pid));
						PyTuple_SET_ITEM(tuple, 2, PyLong_FromLong(page_number));
						PyTuple_SET_ITEM(tuple, 3, PyLong_FromLong(magazine_number));
						PyTuple_SET_ITEM(tuple, 4, PyUnicode_FromString(it->language_code.c_str()));
						PyList_Append(l, tuple);
						Py_DECREF(tuple);
						added_ttx_pages.insert(hash);
					}
					break;
				}
				case 0x10 ... 0x13:
				case 0x20 ... 0x23: // dvb subtitles
				{
					ePyObject tuple = PyTuple_New(5);
					PyTuple_SET_ITEM(tuple, 0, PyLong_FromLong(0));
					PyTuple_SET_ITEM(tuple, 1, PyLong_FromLong(it->pid));
					PyTuple_SET_ITEM(tuple, 2, PyLong_FromLong(it->composition_page_id));
					PyTuple_SET_ITEM(tuple, 3, PyLong_FromLong(it->ancillary_page_id));
					PyTuple_SET_ITEM(tuple, 4, PyUnicode_FromString(it->language_code.c_str()));
					PyList_Insert(l, 0, tuple);
					Py_DECREF(tuple);
					break;
				}
			}
		}
	}

	if (m_teletext_parser)
	{
		std::set<eDVBServicePMTHandler::subtitleStream> &subs =
			m_teletext_parser->m_found_subtitle_pages;
		for (std::set<eDVBServicePMTHandler::subtitleStream>::iterator it(subs.begin());
			it != subs.end(); ++it)
		{
			int page_number = it->teletext_page_number & 0xFF;
			int magazine_number = it->teletext_magazine_number & 7;
			int hash = magazine_number << 8 | page_number;
			if (added_ttx_pages.find(hash) == added_ttx_pages.end())
			{
				ePyObject tuple = PyTuple_New(5);
				PyTuple_SET_ITEM(tuple, 0, PyLong_FromLong(1));
				PyTuple_SET_ITEM(tuple, 1, PyLong_FromLong(it->pid));
				PyTuple_SET_ITEM(tuple, 2, PyLong_FromLong(page_number));
				PyTuple_SET_ITEM(tuple, 3, PyLong_FromLong(magazine_number));
				PyTuple_SET_ITEM(tuple, 4, PyUnicode_FromString("und"));  // undetermined
				PyList_Append(l, tuple);
				Py_DECREF(tuple);
			}
		}
	}

	/* the subtitle files: (2, 100 + index, type, 0, language, for the deaf, name), as in servicemp3 */
	for (unsigned int i = 0; i < m_external_subtitles.size(); ++i)
	{
		const externalSubtitle &s = m_external_subtitles[i];
		ePyObject tuple = PyTuple_New(7);
		PyTuple_SET_ITEM(tuple, 0, PyLong_FromLong(2));
		PyTuple_SET_ITEM(tuple, 1, PyLong_FromLong(100 + i));
		PyTuple_SET_ITEM(tuple, 2, PyLong_FromLong(s.type));
		PyTuple_SET_ITEM(tuple, 3, PyLong_FromLong(0));
		PyTuple_SET_ITEM(tuple, 4, PyUnicode_DecodeUTF8(s.language.data(), s.language.size(), "replace"));
		PyTuple_SET_ITEM(tuple, 5, PyLong_FromLong((s.flags & 2) ? 1 : 0));
		PyTuple_SET_ITEM(tuple, 6, PyUnicode_DecodeUTF8(s.name.data(), s.name.size(), "replace"));
		PyList_Append(l, tuple);
		Py_DECREF(tuple);
	}

	return l;
}

static bool hdsJurnalSubtitrariDetaliat()
{
	/* Same startup setting as Components/HdsJurnale.py::detaliatActiv. */
	static const bool activ = []() {
		const char *nivel = std::getenv("ENIGMA_DEBUG_LVL");
		return nivel && *nivel;
	}();
	return activ;
}

static int64_t hdsPereteMs();

void eDVBServicePlay::newSubtitlePage(const eDVBTeletextSubtitlePage &page)
{
	if (m_subtitle_widget)
	{
		pts_t pos = 0;
		if (m_decoder)
			m_decoder->getPTS(0, pos);
		if (hdsJurnalSubtitrariDetaliat())
			eDebug("got new subtitle page %lld %lld %d", (long long)pos, (long long)page.m_pts, page.m_have_pts);
		/* translation: the text goes to Components/HdsTraducereSubtitrari.py now, before its PTS, so that the translation
		   can be ready when the page is shown */
		m_subtitle_widget->prefetchText(page, ((page.m_have_pts && pos) ? (int)((page.m_pts - pos) / 90) : 0) + m_native_subtitle_delay_ms);
		m_subtitle_pages.push_back(NativePage<eDVBTeletextSubtitlePage>(page, hdsPereteMs()));
		checkSubtitleTiming();
	}
}

static int64_t hdsPereteMs();

void eDVBServicePlay::hdsSubtitrareLiniste(int ms)
{
	m_subtitle_fara_pts_de_la_ms = 0;
	if (hdsRedareDinFisier())
	{
		int64_t pana = hdsPereteMs() + ms;
		if (pana > m_subtitle_liniste_pana_ms)
			m_subtitle_liniste_pana_ms = pana;
	}
	if (m_subtitle_widget)
		checkSubtitleTiming();
}

void eDVBServicePlay::checkSubtitleTiming()
{
	if (hdsJurnalSubtitrariDetaliat())
		eDebug("checkSubtitleTiming");
	if (!m_subtitle_widget)
		return;
	while (1)
	{
		enum { TELETEXT, DVB } type;
		eDVBTeletextSubtitlePage page;
		eDVBSubtitlePage dvb_page;
		pts_t show_time;
		int64_t arrival_ms;
		if (!m_subtitle_pages.empty())
		{
			page = m_subtitle_pages.front();
			arrival_ms = m_subtitle_pages.front().arrival_ms;
			type = TELETEXT;
			show_time = page.m_pts;
		}
		else if (!m_dvb_subtitle_pages.empty())
		{
			dvb_page = m_dvb_subtitle_pages.front();
			arrival_ms = m_dvb_subtitle_pages.front().arrival_ms;
			type = DVB;
			show_time = dvb_page.m_show_time;
		}
		else
			return;

		/* the decision: lib/service/hdssubtitraresincron.h (paused: nothing until PLAY; playback from a file: a
		   window of 180 s instead of 20 s, a quiet time after a new decoder, a jump and PLAY, a short wait for a
		   missing PTS; on a channel as before) */
		hdssub::Stare stare;
		stare.pauza = hdsRedareOprita();
		stare.din_fisier = hdsRedareDinFisier();
		stare.acum_ms = hdsPereteMs();
		stare.liniste_pana_ms = m_subtitle_liniste_pana_ms;
		stare.fara_pts_de_la_ms = m_subtitle_fara_pts_de_la_ms;
		pts_t pos = 0;
		stare.are_pts = !stare.pauza && m_decoder && m_decoder->getPTS(0, pos) == 0 && pos != 0;
		stare.pos = pos;
		hdssub::Hotarare h = hdssub::hotarare(stare, type != TELETEXT || page.m_have_pts, show_time,
			m_native_subtitle_delay_ms, arrival_ms);
		m_subtitle_fara_pts_de_la_ms = stare.fara_pts_de_la_ms;

		if (hdsJurnalSubtitrariDetaliat() ||
			(std::strcmp(h.motiv, "late") && std::strcmp(h.motiv, "on time") && std::strcmp(h.motiv, "subtitle delay")))
			eDebug("%lld %lld: %s", (long long)pos, (long long)show_time, h.motiv);
		if (h.fel == hdssub::STAI)
		{
			m_subtitle_sync_timer->stop();
			return;
		}
		if (h.fel == hdssub::ARATA)
		{
			if (type == TELETEXT)
			{
				if (hdsJurnalSubtitrariDetaliat())
					eDebug("display teletext subtitle page %lld", (long long)show_time);
				m_subtitle_widget->setPage(page);
				m_subtitle_pages.pop_front();
			}
			else
			{
				if (hdsJurnalSubtitrariDetaliat())
					eDebug("display dvb subtitle Page %lld", (long long)show_time);
				m_subtitle_widget->setPage(dvb_page);
				m_dvb_subtitle_pages.pop_front();
			}
		} else
		{
			if (hdsJurnalSubtitrariDetaliat())
				eDebug("start subtitle delay %d", h.ms);
			m_subtitle_sync_timer->start(h.ms, 1);
			break;
		}
	}
}

void eDVBServicePlay::newDVBSubtitlePage(const eDVBSubtitlePage &p)
{
	if (m_subtitle_widget)
	{
		pts_t pos = 0;
		if (m_decoder)
			m_decoder->getPTS(0, pos);
		if (hdsJurnalSubtitrariDetaliat())
			eDebug("got new subtitle page %lld %lld", (long long)pos, (long long)p.m_show_time);
		/* OCR: the page goes to recognition now, before its PTS, so that its text can be ready when it is shown */
		m_subtitle_widget->prefetchPage(p, (pos ? (int)((p.m_show_time - pos) / 90) : 0) + m_native_subtitle_delay_ms);
		m_dvb_subtitle_pages.push_back(NativePage<eDVBSubtitlePage>(p, hdsPereteMs()));
		checkSubtitleTiming();
	}
}

/* ---------------------------------------------------------------- subtitle files (iservice.h, hdssubtitrareceas.h) */

static std::string hdsTextPython(PyObject *o)
{
	if (!o || !PyUnicode_Check(o))
		return std::string();
	const char *utf8 = PyUnicode_AsUTF8(o);
	if (utf8)
		return std::string(utf8);
	PyErr_Clear();
	ePyObject octeti = PyUnicode_AsEncodedString(o, "utf-8", "replace");
	if (!octeti)
	{
		PyErr_Clear();
		return std::string();
	}
	std::string rezultat(PyBytes_AsString(octeti), PyBytes_Size(octeti));
	Py_DECREF(octeti);
	return rezultat;
}

static long hdsIntregPython(PyObject *o, long implicit)
{
	if (!o || !PyLong_Check(o))
		return implicit;
	long v = PyLong_AsLong(o);
	if (v == -1 && PyErr_Occurred())
	{
		PyErr_Clear();
		return implicit;
	}
	return v;
}

static int64_t hdsPereteMs()
{
	struct timespec t;
	clock_gettime(CLOCK_MONOTONIC, &t);
	return (int64_t)t.tv_sec * 1000 + t.tv_nsec / 1000000;
}

/* the limits keep a broken or huge list from filling the memory of the receiver (as in servicemp3) */
static const unsigned int HDS_MAX_FISIERE = 64;
static const unsigned int HDS_MAX_REPLICI = 200000;
static const size_t HDS_MAX_TEXT_REPLICA = 2000;
/* on a channel the delay is the clock at the start of the film: a film that started hours ago, a long recording */
static const int HDS_MAX_INTARZIERE_MS = 12 * 3600 * 1000;

RESULT eDVBServicePlay::setExternalSubtitles(ePyObject entries)
{
	if (!entries || !PySequence_Check(entries))
		return -1;
	ePyObject lista = PySequence_Fast(entries, "a list of subtitle files");
	if (!lista)
	{
		PyErr_Clear();
		return -1;
	}
	std::string activ = (m_external_active >= 0 && m_external_active < (int)m_external_subtitles.size()) ?
		m_external_subtitles[m_external_active].name : std::string();
	std::vector<externalSubtitle> noi;
	Py_ssize_t n = PySequence_Fast_GET_SIZE(lista);
	for (Py_ssize_t i = 0; i < n && noi.size() < HDS_MAX_FISIERE; ++i)
	{
		PyObject *e = PySequence_Fast_GET_ITEM(lista, i);
		if (!PyTuple_Check(e) || PyTuple_Size(e) < 4)
			continue;
		externalSubtitle s;
		s.name = hdsTextPython(PyTuple_GET_ITEM(e, 0));
		s.language = hdsTextPython(PyTuple_GET_ITEM(e, 1));
		s.type = (int)hdsIntregPython(PyTuple_GET_ITEM(e, 2), 0);
		s.flags = (int)hdsIntregPython(PyTuple_GET_ITEM(e, 3), 0);
		s.loaded = false;
		if (s.name.empty())
			continue;
		if (s.language.empty())
			s.language = "und";
		/* a file already known keeps its lines */
		for (unsigned int k = 0; k < m_external_subtitles.size(); ++k)
			if (m_external_subtitles[k].name == s.name && m_external_subtitles[k].loaded)
			{
				s.cues.swap(m_external_subtitles[k].cues);
				s.loaded = true;
				break;
			}
		noi.push_back(s);
	}
	Py_DECREF(lista);
	m_external_subtitles.swap(noi);
	int acum = -1;
	if (!activ.empty())
		for (unsigned int k = 0; k < m_external_subtitles.size(); ++k)
			if (m_external_subtitles[k].name == activ)
				acum = k;
	if (m_external_active >= 0 && acum < 0)
	{
		/* the file shown is no longer in the list */
		m_external_shown.clear();
		if (m_subtitle_widget)
			m_subtitle_widget->clearPage();
	}
	m_external_active = acum;
	if (m_external_subtitles.empty())
	{
		/* no files: the clock and the settings start again with the next file */
		m_external_timer->stop();
		m_external_clock.reset();
		m_subtitle_delay_ms = 0;
		m_subtitle_speed = 1.0;
	}
	else
		externalTick();
	eDebug("[eDVBServicePlay] subtitle files: %d", (int)m_external_subtitles.size());
	return 0;
}

RESULT eDVBServicePlay::setExternalSubtitleCues(int index, ePyObject cues)
{
	if (index < 0 || index >= (int)m_external_subtitles.size() || !cues || !PySequence_Check(cues))
		return -1;
	ePyObject lista = PySequence_Fast(cues, "a list of subtitle lines");
	if (!lista)
	{
		PyErr_Clear();
		return -1;
	}
	std::vector<eHdsReplicaExterna> replici;
	Py_ssize_t n = PySequence_Fast_GET_SIZE(lista);
	replici.reserve(n < (Py_ssize_t)HDS_MAX_REPLICI ? n : HDS_MAX_REPLICI);
	for (Py_ssize_t i = 0; i < n && replici.size() < HDS_MAX_REPLICI; ++i)
	{
		PyObject *e = PySequence_Fast_GET_ITEM(lista, i);
		if (!PyTuple_Check(e) || PyTuple_Size(e) < 3)
			continue;
		eHdsReplicaExterna c;
		c.start_ms = (int)hdsIntregPython(PyTuple_GET_ITEM(e, 0), -1);
		c.end_ms = (int)hdsIntregPython(PyTuple_GET_ITEM(e, 1), -1);
		c.text = hdsTextPython(PyTuple_GET_ITEM(e, 2));
		int top = PyTuple_Size(e) > 3 ? PyObject_IsTrue(PyTuple_GET_ITEM(e, 3)) : 0;
		if (top < 0)
		{
			PyErr_Print();
			continue;
		}
		c.top = top != 0;
		if (c.start_ms < 0 || c.end_ms <= c.start_ms || c.text.empty())
			continue;
		if (c.text.size() > HDS_MAX_TEXT_REPLICA)
			c.text.resize(HDS_MAX_TEXT_REPLICA);
		replici.push_back(c);
	}
	Py_DECREF(lista);
	std::stable_sort(replici.begin(), replici.end(),
		[](const eHdsReplicaExterna &a, const eHdsReplicaExterna &b) { return a.start_ms < b.start_ms; });
	externalSubtitle &s = m_external_subtitles[index];
	s.cues.swap(replici);
	s.loaded = true;
	eDebug("[eDVBServicePlay] subtitle file %d (%s): %d lines", index, s.name.c_str(), (int)s.cues.size());
	if (index == m_external_active)
	{
		m_external_shown.clear();
		if (m_subtitle_widget)
			m_subtitle_widget->clearPage();
	}
	externalTick();
	return 0;
}

/* one reading of the clock: the play position on a recording, the PTS of the decoder on a channel and in timeshift */
int64_t eDVBServicePlay::externalClock()
{
	/* PAUSE (a recording, the timeshift buffer): the clock stays; without this, a decoder that gives no PTS while
	   paused (a timeshift paused before its first picture) moved it by the time that passed, so the lines went on */
	if (hdsRedareOprita() && m_external_clock.valid())
	{
		m_external_clock.tine(hdsPereteMs());
		return m_external_clock.ms();
	}
	bool inregistrare = m_is_pvr && !m_is_stream && !m_timeshift_active;
	pts_t v = 0;
	bool are = false;
	if (inregistrare)
		are = getPlayPosition(v) == 0;
	else if (m_decoder)
		are = m_decoder->getPTS(0, v) == 0 && v != 0;
	bool salt = inregistrare || m_timeshift_active || m_timeshift_active != m_external_timeshift;
	m_external_timeshift = m_timeshift_active;
	bool valid = m_external_clock.valid();
	bool avea = m_external_clock.areCitire();
	int lipituri = m_external_clock.lipituri();
	m_external_clock.sample(hdsPereteMs(), are, (int64_t)v,
		inregistrare ? eHdsCeasSubtitrare::SURSA_POZITIE : eHdsCeasSubtitrare::SURSA_PTS, salt);
	if (!valid || avea != are)
		eDebug("[eDVBServicePlay] subtitle clock at %lld ms: %s", (long long)m_external_clock.ms(),
			are ? (inregistrare ? "the play position of the recording" : "the PTS of the decoder") : "no reading, the time that passes");
	if (m_external_clock.lipituri() != lipituri)
		eDebug("[eDVBServicePlay] subtitle clock: the PTS jumped %lld ms more than the time that passed, the time that passed is used",
			(long long)m_external_clock.ultimulSaltMs());
	return m_external_clock.ms();
}

/* the time of the file now (reads the clock) */
int64_t eDVBServicePlay::externalFileMs()
{
	return hdsTimpFisier(externalClock(), m_subtitle_delay_ms, m_subtitle_speed);
}

/* The lines of the chosen file at the time of the file now, then a wake-up for the next change (the next line that
   starts or the first one on screen that ends, at most half a second later). The clock is read on every wake-up, also
   while no file is shown, so that it follows the PTS without a gap. Paused: nothing on screen. */
void eDVBServicePlay::externalTick()
{
	m_external_timer->stop();
	if (m_external_subtitles.empty())
		return;
	int64_t acum = externalFileMs();
	if (m_external_active < 0 || m_external_active >= (int)m_external_subtitles.size() || !m_subtitle_widget)
	{
		m_external_timer->start(500, true);
		return;
	}
	if (m_external_clock.paused())
	{
		if (!m_external_shown.empty())
		{
			m_external_shown.clear();
			m_subtitle_widget->clearPage();
		}
		m_external_timer->start(500, true);
		return;
	}
	const std::vector<eHdsReplicaExterna> &c = m_external_subtitles[m_external_active].cues;
	std::vector<int> active;
	hdsReplicaActive(c, acum, active);
	if (active != m_external_shown)
		showExternalCues(active, acum);
	int64_t pana = 500;
	size_t urmatoarea = hdsReplicaUrmatoare(c, acum);
	if (urmatoarea < c.size() && c[urmatoarea].start_ms - acum < pana)
		pana = c[urmatoarea].start_ms - acum;
	for (unsigned int k = 0; k < active.size(); ++k)
		if (c[active[k]].end_ms - acum < pana)
			pana = c[active[k]].end_ms - acum;
	/* the time of the file runs at 1 / speed of the clock */
	pana = (int64_t)(pana * m_subtitle_speed);
	if (pana < 10)
		pana = 10;
	if (pana > 500)
		pana = 500;
	m_external_timer->start((int)pana, true);
}

void eDVBServicePlay::showExternalCues(const std::vector<int> &cues, int64_t now_ms)
{
	m_external_shown = cues;
	if (!m_subtitle_widget || m_external_active < 0)
		return;
	if (cues.empty())
	{
		/* the end of the line (with the translation on, its translation keeps its time) */
		m_subtitle_widget->endPage();
		return;
	}
	const std::vector<eHdsReplicaExterna> &c = m_external_subtitles[m_external_active].cues;
	gRGB rgbcol(0xD0,0xD0,0xD0);
	ePangoSubtitlePage pagina;
	int64_t sfarsit = c[cues[0]].end_ms;
	for (unsigned int k = 0; k < cues.size(); ++k)
	{
		const eHdsReplicaExterna &x = c[cues[k]];
		size_t inceput = 0;
		while (inceput <= x.text.size())
		{
			size_t capat = x.text.find('\n', inceput);
			if (capat == std::string::npos)
				capat = x.text.size();
			std::string rand = x.text.substr(inceput, capat - inceput);
			if (!rand.empty())
				pagina.m_elements.push_back(ePangoSubtitlePageElement(rgbcol, rand));
			inceput = capat + 1;
		}
		if (x.top)
			pagina.m_top = true;
		if (x.end_ms < sfarsit)
			sfarsit = x.end_ms;
	}
	/* the next wake-up takes the page away at the end of the line; the widget's own timeout is only a guard, long
	   enough for a paused timeshift */
	pagina.m_timeout = (int)((sfarsit - now_ms) * m_subtitle_speed) + 60000;
	pagina.m_show_pts = 0;
	m_subtitle_widget->setPage(pagina);
	m_subtitle_widget->show();
}

RESULT eDVBServicePlay::setNativeSubtitleDelay(int ms)
{
	if (ms < -10000 || ms > 10000)
		return -1;
	m_native_subtitle_delay_ms = ms;
	/* Re-evaluate the original PTS of queued pages; never accumulate the offset in the pages. */
	if (m_external_active < 0)
	{
		m_subtitle_sync_timer->stop();
		checkSubtitleTiming();
	}
	eDebug("[eDVBServicePlay] native subtitle delay %d ms", ms);
	return 0;
}

int eDVBServicePlay::getNativeSubtitleDelay()
{
	return m_native_subtitle_delay_ms;
}

RESULT eDVBServicePlay::setSubtitleDelay(int ms)
{
	if (ms > HDS_MAX_INTARZIERE_MS)
		ms = HDS_MAX_INTARZIERE_MS;
	if (ms < -HDS_MAX_INTARZIERE_MS)
		ms = -HDS_MAX_INTARZIERE_MS;
	m_subtitle_delay_ms = ms;
	externalTick();
	return 0;
}

int eDVBServicePlay::getSubtitleDelay()
{
	return m_subtitle_delay_ms;
}

RESULT eDVBServicePlay::setSubtitleSpeed(double factor)
{
	if (!(factor >= 0.5 && factor <= 2.0))
		return -1;
	/* the line on screen stays: the time of the file now is kept, the delay follows the new speed */
	if (!m_external_subtitles.empty())
	{
		int64_t ceas = externalClock();
		int64_t fisier = hdsTimpFisier(ceas, m_subtitle_delay_ms, m_subtitle_speed);
		int64_t intarziere = ceas - (int64_t)(fisier * factor + (fisier < 0 ? -0.5 : 0.5));
		if (intarziere > HDS_MAX_INTARZIERE_MS)
			intarziere = HDS_MAX_INTARZIERE_MS;
		if (intarziere < -HDS_MAX_INTARZIERE_MS)
			intarziere = -HDS_MAX_INTARZIERE_MS;
		m_subtitle_delay_ms = (int)intarziere;
	}
	m_subtitle_speed = factor;
	externalTick();
	return 0;
}

double eDVBServicePlay::getSubtitleSpeed()
{
	return m_subtitle_speed;
}

RESULT eDVBServicePlay::setSubtitleClockPaused(int paused)
{
	if (m_external_subtitles.empty())
		return -1;
	/* the clock is read first, so that it stops (or goes on) from now */
	externalClock();
	m_external_clock.setPaused(paused != 0);
	eDebug("[eDVBServicePlay] subtitle clock %s at %lld ms", paused ? "paused" : "running", (long long)m_external_clock.ms());
	externalTick();
	return 0;
}

int eDVBServicePlay::getSubtitleClockPaused()
{
	return m_external_clock.paused() ? 1 : 0;
}

int eDVBServicePlay::getSubtitleClock()
{
	if (m_external_subtitles.empty())
		return -1;
	return (int)externalClock();
}

RESULT eDVBServicePlay::jumpSubtitle(int direction)
{
	if (m_external_active < 0 || m_external_active >= (int)m_external_subtitles.size())
		return -1;
	const std::vector<eHdsReplicaExterna> &c = m_external_subtitles[m_external_active].cues;
	int64_t ceas = externalClock();
	int tinta = hdsTintaSalt(c, hdsTimpFisier(ceas, m_subtitle_delay_ms, m_subtitle_speed), direction);
	if (tinta < 0)
		return -1;
	int64_t intarziere = ceas - (hdsTimpCeas(c[tinta].start_ms, 0, m_subtitle_speed));
	if (intarziere > HDS_MAX_INTARZIERE_MS || intarziere < -HDS_MAX_INTARZIERE_MS)
		return -1;
	m_subtitle_delay_ms = (int)intarziere;
	eDebug("[eDVBServicePlay] subtitle line %d now (delay %d ms)", tinta, m_subtitle_delay_ms);
	externalTick();
	return 0;
}

std::string eDVBServicePlay::getSubtitleCueText(int which)
{
	if (m_external_active < 0 || m_external_active >= (int)m_external_subtitles.size())
		return "";
	const std::vector<eHdsReplicaExterna> &c = m_external_subtitles[m_external_active].cues;
	int64_t t = externalFileMs();
	if (which == 0)
	{
		std::vector<int> active;
		hdsReplicaActive(c, t, active);
		int i = active.empty() ? (int)hdsReplicaUrmatoare(c, t) - 1 : active[0];
		return (i >= 0 && i < (int)c.size()) ? c[i].text : "";
	}
	size_t i = hdsReplicaUrmatoare(c, t);
	return i < c.size() ? c[i].text : "";
}

int eDVBServicePlay::getAC3Delay()
{
	if (m_dvb_service)
		return m_dvb_service->getCacheEntry(eDVBService::cAC3DELAY);
	else if (m_decoder)
		return m_decoder->getAC3Delay();
	else
		return 0;
}

int eDVBServicePlay::getPCMDelay()
{
	if (m_dvb_service)
		return m_dvb_service->getCacheEntry(eDVBService::cPCMDELAY);
	else if (m_decoder)
		return m_decoder->getPCMDelay();
	else
		return 0;
}

void eDVBServicePlay::setAC3Delay(int delay)
{
	if (m_dvb_service)
		m_dvb_service->setCacheEntry(eDVBService::cAC3DELAY, delay ? delay : -1);
	if (m_decoder) {
		std::string config_delay;
		int config_delay_int = 0;
		if(ePythonConfigQuery::getConfigValue("config.av.generalAC3delay", config_delay) == 0)
			config_delay_int = atoi(config_delay.c_str());
		m_decoder->setAC3Delay(delay + config_delay_int);
	}
}

void eDVBServicePlay::setPCMDelay(int delay)
{
	if (m_dvb_service)
		m_dvb_service->setCacheEntry(eDVBService::cPCMDELAY, delay ? delay : -1);
	if (m_decoder) {
		std::string config_delay;
		int config_delay_int = 0;
		if(ePythonConfigQuery::getConfigValue("config.av.generalPCMdelay", config_delay) == 0)
			config_delay_int = atoi(config_delay.c_str());
		else
			config_delay_int = 0;
		m_decoder->setPCMDelay(delay + config_delay_int);
	}
}

void eDVBServicePlay::video_event(struct iTSMPEGDecoder::videoEvent event)
{
	/* pasiv: marimea vine numai din eveniment (nicio cerere in plus la decodor cat porneste imaginea) */
	m_hds_zap.imagine(event.type == iTSMPEGDecoder::videoEvent::eventSizeChanged ? event.width : -1,
		event.type == iTSMPEGDecoder::videoEvent::eventSizeChanged ? event.height : -1);
	/* RPA0612A (AS568): pe DM900/DM920 placa pune la loc fereastra mica la primul cadru; ecranul intreg din nou */
	if (m_is_primary && event.type != iTSMPEGDecoder::videoEvent::eventGammaChanged)
		eVideoWidget::hdsDupaCadru(0);
	switch(event.type) {
		case iTSMPEGDecoder::videoEvent::eventSizeChanged:
			m_event((iPlayableService*)this, evVideoSizeChanged);
			break;
		case iTSMPEGDecoder::videoEvent::eventFrameRateChanged:
			m_event((iPlayableService*)this, evVideoFramerateChanged);
			break;
		case iTSMPEGDecoder::videoEvent::eventProgressiveChanged:
			m_event((iPlayableService*)this, evVideoProgressiveChanged);
			break;
		case iTSMPEGDecoder::videoEvent::eventGammaChanged:
			m_event((iPlayableService*)this, evVideoGammaChanged);
			break;
		default:
			break;
	}
}

RESULT eDVBServicePlay::stream(ePtr<iStreamableService> &ptr)
{
	ptr = this;
	return 0;
}

PyObject *eDVBServicePlay::getStreamingData()
{
	eDVBServicePMTHandler::program program;
	if (m_service_handler.getProgramInfo(program))
	{
		Py_RETURN_NONE;
	}

	ePyObject r = program.createPythonObject();
	ePtr<iDVBDemux> demux;
	if (!m_service_handler.getDataDemux(demux))
	{
		uint8_t demux_id;
		if (!demux->getCADemuxID(demux_id))
			PutToDict(r, "demux", demux_id);
	}

	return r;
}


DEFINE_REF(eDVBServicePlay)

PyObject *eDVBService::getInfoObject(const eServiceReference &ref, int w)
{
	switch (w)
	{
	case iServiceInformation::sTransponderData:
		return eStaticServiceDVBInformation().getInfoObject(ref, w);
	default:
		break;
	}
	return iStaticServiceInformation::getInfoObject(ref, w);
}

eAutoInitPtr<eServiceFactoryDVB> init_eServiceFactoryDVB(eAutoInitNumbers::service+1, "eServiceFactoryDVB");

void eDVBServicePlay::hdsSpeechPESData(const __u8 *data, int size)
{
 if (m_hds_speech_copy && size > 0) m_hds_speech_copy->feedPes(data, size);
}
void eDVBServicePlay::hdsStopSpeechPES()
{
 m_hds_speech_release.disconnect();
 m_hds_speech_read_conn = 0;
 if (m_hds_speech_reader) m_hds_speech_reader->stop();
 m_hds_speech_reader = 0; // closes the fd before the lease can be reused
 if (m_hds_speech_copy) m_hds_speech_copy->stop();
 m_hds_speech_pid = -1;
 m_hds_speech_demux = 0;
}
void eDVBServicePlay::hdsReleaseSpeechPES()
{
 hdsStopSpeechPES();
 m_hds_speech_cedat = true; // until the speech consumer acknowledges Stop; no reacquire during PiP/record allocation
}
