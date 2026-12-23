#ifndef __db_h
#define __db_h

#ifndef SWIG
#include <lib/dvb/idvb.h>
#include <lib/base/eptrlist.h>
#include <set>
#include <stdio.h>
class ServiceDescriptionSection;
#endif

class eDVBDB: public iDVBChannelList
{
	DECLARE_REF(eDVBDB);
	static eDVBDB *instance;
	friend class eDVBDBQuery;
	friend class eDVBDBBouquetQuery;
	friend class eDVBDBSatellitesQuery;
	friend class eDVBDBProvidersQuery;

	struct channel
	{
		ePtr<iDVBFrontendParameters> m_frontendParameters;
	};
	
	std::map<eDVBChannelID, channel> m_channels;
	
	std::map<eServiceReferenceDVB, ePtr<eDVBService> > m_services;
	
	std::map<std::string, eBouquet> m_bouquets;
#ifndef SWIG
	void hdsScrieServicelist(FILE *f, bool versiune5);
#endif
#ifdef SWIG
	eDVBDB();
	~eDVBDB();
#endif
public:
	/* Private HDS bit (0x40000000), persisted in f: from lamedb; name and identity remain for retrieval. */
	enum { hdsServiciuLipsa = 1073741824 };
// iDVBChannelList
	RESULT removeFlags(unsigned int flagmask, int dvb_namespace=-1, int tsid=-1, int onid=-1, unsigned int orb_pos=0xFFFFFFFF);
	RESULT removeServices(int dvb_namespace=-1, int tsid=-1, int onid=-1, unsigned int orb_pos=0xFFFFFFFF);
	RESULT removeService(const eServiceReference &service);
	PyObject *hdsSatelliteServiceCounts() const;
	/* After replacing a satellite's channels: remove only the DVB references missing from bouquets. */
	int hdsCurataCanaleCautate(unsigned int orbpos, bool pastreazaSursele = false);
	RESULT addFlag(const eServiceReference &service, unsigned int flagmask);
	RESULT removeFlag(const eServiceReference &service, unsigned int flagmask);
	PyObject *readSatellites(SWIG_PYOBJECT(ePyObject) sat_list, SWIG_PYOBJECT(ePyObject) sat_dict, SWIG_PYOBJECT(ePyObject) tp_dict);
	PyObject *readTerrestrials(SWIG_PYOBJECT(ePyObject) ter_list, SWIG_PYOBJECT(ePyObject) tp_dict);
	PyObject *readCables(SWIG_PYOBJECT(ePyObject) cab_list, SWIG_PYOBJECT(ePyObject) tp_dict);
#ifndef SWIG
	void hdsFotografieServicii(std::map<eServiceReferenceDVB, ePtr<eDVBService> > &servicii) const;
	int hdsMarcheazaLipsuri(const eDVBChannelID &chid, iDVBFrontendParameters *parametri,
		const std::set<int> &prezente, const std::map<eServiceReferenceDVB, ePtr<eDVBService> > &vechi);
	RESULT removeFlags(unsigned int flagmask, eDVBChannelID chid, unsigned int orb_pos);
	RESULT removeServices(eDVBChannelID chid, unsigned int orb_pos);
	RESULT removeServices(iDVBFrontendParameters *feparm);
	/* The same cleaning after a search, with the list from before it (`before`) and what the search found (`found`).
	   `onlyBefore`: a search of a few transponders drops only entries of services it took out of the list, never the
	   rest of the satellite. A service found under another reference (same name, same satellite) keeps its place.
	   `read`: the transponders whose PAT and SDT were read complete, with the services in them (SID). Only these can take
	   an entry out, and only a service that is not in them any more; without an answer (rain, cable out, a transponder that
	   was not searched) or without `read` (FastScan) the bouquets stay as they are, as in 0.8.0. */
	typedef std::map<eServiceReferenceDVB, ePtr<eDVBService> > hdsServicii;
	int hdsCurataCanaleCautate(unsigned int orbpos, bool pastreazaSursele, const hdsServicii &before,
		const hdsServicii &found, bool onlyBefore, const std::map<eDVBChannelID, std::set<int> > &read);

	RESULT addChannelToList(const eDVBChannelID &id, iDVBFrontendParameters *feparm);
	RESULT removeChannel(const eDVBChannelID &id);

	RESULT getChannelFrontendData(const eDVBChannelID &id, ePtr<iDVBFrontendParameters> &parm);
	
	RESULT addService(const eServiceReferenceDVB &referenc, eDVBService *service);
	RESULT getService(const eServiceReferenceDVB &reference, ePtr<eDVBService> &service);
	RESULT flush();

	RESULT startQuery(ePtr<iDVBChannelListQuery> &query, eDVBChannelQuery *q, const eServiceReference &source);

	RESULT getBouquet(const eServiceReference &ref, eBouquet* &bouquet);
//////
	void loadBouquet(const char *path);
	eServiceReference searchReference(int tsid, int onid, int sid);
	eDVBDB();
	virtual ~eDVBDB();
#endif
	void loadServicelist(const char *filename);
	static eDVBDB *getInstance() { return instance; }
	unsigned int hdsNumarServicii() const { return m_services.size(); }
	void reloadServicelist();
	void saveServicelist();
	void saveServicelist(const char *file);
	void reloadBouquets();
	PyObject *hdsSatelitiBuchete();
	/* HDSatelit: the channel numbers of the bouquets given again (getChannelNum), as in OE-Alliance; db.cpp */
	void renumberBouquet();
	/* HDSatelit: the bouquet calls of the common enigma2 plugin interface, with the names and arguments the bouquet
	   plugins use (IPTV and terrestrial bouquet makers, backups). Written here (db.cpp). The list of references is
	   checked whole before anything changes; only userbouquet.* and subbouquet.* files are created or deleted.
	   - addOrUpdateBouquet: the bouquet gets exactly these services; a new one is added to bouquets.tv/.radio
	     (at the start with isAddedFirst); the second form makes the file name userbouquet.<name>.tv/.radio (type 2 = radio);
	   - appendServicesToBouquet: the services put at the start of an existing bouquet (-1 when there is none);
	   - removeBouquet: every userbouquet.* / subbouquet.* file whose name the regular expression finds is deleted and
	     taken out of bouquets.tv/.radio;
	   - getFlag: the flags of a service in lamedb (0 when it is not there); isCrypted: the service is known scrambled. */
	RESULT addOrUpdateBouquet(const std::string &name, const std::string &filename, SWIG_PYOBJECT(ePyObject) services, bool isAddedFirst = false);
	RESULT addOrUpdateBouquet(const std::string &name, SWIG_PYOBJECT(ePyObject) services, const int type, bool isAddedFirst = false);
	RESULT appendServicesToBouquet(const std::string &filename, SWIG_PYOBJECT(ePyObject) services);
	RESULT removeBouquet(const std::string &filename_regex);
	int getFlag(const eServiceReference &service);
	bool isCrypted(const eServiceReference &service);
	void parseServiceData(ePtr<eDVBService> s, std::string str);
};

#ifndef SWIG
	// we have to add a possibility to invalidate here.
class eDVBDBQueryBase: public iDVBChannelListQuery
{
	DECLARE_REF(eDVBDBQueryBase);
protected:
	ePtr<eDVBDB> m_db;
	ePtr<eDVBChannelQuery> m_query;
	eServiceReference m_source;
public:
	eDVBDBQueryBase(eDVBDB *db, const eServiceReference &source, eDVBChannelQuery *query);
	virtual int compareLessEqual(const eServiceReferenceDVB &a, const eServiceReferenceDVB &b);
};

class eDVBDBQuery: public eDVBDBQueryBase
{
	std::map<eServiceReferenceDVB, ePtr<eDVBService> >::iterator m_cursor;
public:
	eDVBDBQuery(eDVBDB *db, const eServiceReference &source, eDVBChannelQuery *query);
	RESULT getNextResult(eServiceReferenceDVB &ref);
};

class eDVBDBBouquetQuery: public eDVBDBQueryBase
{
	std::list<eServiceReference> m_snapshot;
	std::list<eServiceReference>::iterator m_cursor;
public:
	eDVBDBBouquetQuery(eDVBDB *db, const eServiceReference &source, eDVBChannelQuery *query);
	RESULT getNextResult(eServiceReferenceDVB &ref);
};

class eDVBDBListQuery: public eDVBDBQueryBase
{
protected:
	std::list<eServiceReferenceDVB> m_list;
	std::list<eServiceReferenceDVB>::iterator m_cursor;
public:
	eDVBDBListQuery(eDVBDB *db, const eServiceReference &source, eDVBChannelQuery *query);
	RESULT getNextResult(eServiceReferenceDVB &ref);
	int compareLessEqual(const eServiceReferenceDVB &a, const eServiceReferenceDVB &b);
};

class eDVBDBSatellitesQuery: public eDVBDBListQuery
{
public:
	eDVBDBSatellitesQuery(eDVBDB *db, const eServiceReference &source, eDVBChannelQuery *query);
};

class eDVBDBProvidersQuery: public eDVBDBListQuery
{
public:
	eDVBDBProvidersQuery(eDVBDB *db, const eServiceReference &source, eDVBChannelQuery *query);
};
#endif // SWIG

#endif
