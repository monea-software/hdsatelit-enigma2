/* Modificat de moneasoftware.com si hdsatelit.com, 2026 */
#include <lib/dvb/dvb.h>
#include <lib/dvb/db.h>
#include <lib/components/scan.h>
#include <lib/base/eerror.h>
#include <lib/dvb/scan.h>
#include <lib/dvb/hdsatsc.h>

/* HDSatelit: steagul trece neschimbat la eDVBScan::start */
static_assert((int)eComponentScan::hdsNitInformativ == (int)eDVBScan::hdsNitInformativ, "steagul NIT informativ");

DEFINE_REF(eComponentScan);

void eComponentScan::scanEvent(int evt)
{
//	eDebug("scan event %d!", evt);

	switch(evt)
	{
		case eDVBScan::evtFinish:
		{
			m_done = 1;
			if (m_defer)
				m_scan->releaseResources();
			else
				m_failed = saveResults();
			break;
		}
		case eDVBScan::evtNewService:
			newService();
			return;
		case eDVBScan::evtFail:
			eDebug("scan failed.");
			m_failed = 1;
			m_done = 1;
			break;
		case eDVBScan::evtUpdate:
			break;
	}
	statusChanged();
}

eComponentScan::eComponentScan(): m_done(-1), m_failed(0)
{
}

eComponentScan::~eComponentScan()
{
}

void eComponentScan::clear()
{
	m_initial.clear();
}

void eComponentScan::addInitial(const eDVBFrontendParametersSatellite &p)
{
	ePtr<eDVBFrontendParameters> parm = new eDVBFrontendParameters();
	parm->setDVBS(p);
	m_initial.push_back(parm);
}

void eComponentScan::addInitial(const eDVBFrontendParametersCable &p)
{
	ePtr<eDVBFrontendParameters> parm = new eDVBFrontendParameters();
	parm->setDVBC(p);
	m_initial.push_back(parm);
}

void eComponentScan::addInitial(const eDVBFrontendParametersTerrestrial &p)
{
	ePtr<eDVBFrontendParameters> parm = new eDVBFrontendParameters();
	parm->setDVBT(p);
	m_initial.push_back(parm);
}

void eComponentScan::addInitial(const eDVBFrontendParametersATSC &p)
{
	ePtr<eDVBFrontendParameters> parm = new eDVBFrontendParameters();
	parm->setATSC(p);
	m_initial.push_back(parm);
}


int eComponentScan::start(int feid, int flags, int networkid)
{
	if (networkid)
		eDebug("scan: network id %d is not used, every network is read", networkid);
	return start(feid, flags);
}

int eComponentScan::start(int feid, int flags)
{
	if (m_initial.empty())
		return -2;

	if (m_done != -1)
		return -1;

	m_done = 0;
	ePtr<eDVBResourceManager> mgr;

	eDVBResourceManager::getInstance(mgr);

	eUsePtr<iDVBChannel> channel;

	if (mgr->allocateRawChannel(channel, feid))
	{
		eDebug("scan: allocating raw channel (on frontend %d) failed!", feid);
		return -1;
	}

	std::list<ePtr<iDVBFrontendParameters> > list;
	m_scan = new eDVBScan(channel);
	m_scan->connectEvent(sigc::mem_fun(*this, &eComponentScan::scanEvent), m_scan_event_connection);

	m_flags = flags;
	if (!m_defer) clearNewFlags();

	m_scan->start(m_initial, flags);

	return 0;
}

int eComponentScan::getProgress()
{
	if (!m_scan)
		return 0;
	int done, total, services;
	m_scan->getStats(done, total, services);
	if (!total)
		return 0;
	return done * 100 / total;
}

int eComponentScan::getNumServices()
{
	if (!m_scan)
		return 0;
	int done, total, services;
	m_scan->getStats(done, total, services);
	return services;
}

int eComponentScan::getTranspondersDone()
{
	if (!m_scan)
		return 0;
	int done, total, services;
	m_scan->getStats(done, total, services);
	return done;
}

int eComponentScan::getTranspondersTotal()
{
	if (!m_scan)
		return 0;
	int done, total, services;
	m_scan->getStats(done, total, services);
	return total;
}

int eComponentScan::getTranspondersUnavailable()
{
	if (!m_scan)
		return 0;
	return m_scan->getNumUnavailable();
}

int eComponentScan::getLastServiceType()
{
	if (!m_scan)
		return -1;
	return m_scan->getLastServiceType();
}

int eComponentScan::getNewServices()
{
	if (!m_scan)
		return -1;
	return m_scan->getNumNewServices();
}

PyObject *eComponentScan::getFoundServices()
{
	if (!m_scan)
		return PyList_New(0);
	return m_scan->getFoundServices();
}

PyObject *eComponentScan::getScrambledServiceKeys()
{
	if (!m_scan)
		return PySet_New(nullptr);
	return m_scan->getScrambledServiceKeys();
}

PyObject *eComponentScan::getScannedTransponders()
{
	if (!m_scan)
		return PyList_New(0);
	return m_scan->getScannedTransponders();
}

PyObject *eComponentScan::getNetworks()
{
	if (!m_scan)
		return PyList_New(0);
	return m_scan->getNetworks();
}

int eComponentScan::isDone()
{
	return m_done;
}

bool eComponentScan::hdsFaraTuner()
{
	return m_scan && m_scan->hdsFaraTuner();
}

void eComponentScan::hdsPauza(bool da)
{
	if (!m_scan || (m_done && !hdsFaraTuner()))
		return;
	if (!da)
		m_done = m_failed = 0;
	// Reluarea poate incheia sincron trecerea si elibera componenta din Python.
	ePtr<eComponentScan> componenta = this;
	m_scan->hdsPauza(da);
}

int eComponentScan::getError()
{
	return m_failed;
}

void eComponentScan::getLastServiceName(std::string &string)
{
	if (!m_scan)
		return;
	m_scan->getLastServiceName(string);
}

RESULT eComponentScan::getFrontend(ePtr<iDVBFrontend> &fe)
{
	if (m_scan)
		return m_scan->getFrontend(fe);
	fe = 0;
	return -1;
}

RESULT eComponentScan::getCurrentTransponder(ePtr<iDVBFrontendParameters> &tp)
{
	if (m_scan)
		return m_scan->getCurrentTransponder(tp);
	tp = 0;
	return -1;
}


void eComponentScan::deferResults(bool defer)
{
	if (m_done == -1) m_defer = defer;
}

int eComponentScan::saveResults()
{
	if (!m_scan || m_done != 1 || m_failed) return -1;
	if (m_saved) return 0;
	ePtr<iDVBChannelList> db;
	ePtr<eDVBResourceManager> res;

	int err;
	if ((err = eDVBResourceManager::getInstance(res)) != 0)
	{
		eDebug("no resource manager");
		return 2;
	} else if ((err = res->getChannelList(db)) != 0)
	{
		return 3;
		eDebug("no channel list");
	} else
	{
		if (m_defer) clearNewFlags();
		m_scan->insertInto(db);
		m_saved = true;
		db->flush();
		eDebug("scan done!");
	}
	return m_failed ? -1 : 0;
}

void eComponentScan::clearNewFlags()
{
	if (!(m_flags & scanRemoveServices))
	{
		ePtr<iDVBChannelList> db;
		ePtr<eDVBResourceManager> res;
		int err;
		if ((err = eDVBResourceManager::getInstance(res)) != 0)
			eDebug("no resource manager");
		else if ((err = res->getChannelList(db)) != 0)
			eDebug("no channel list");
		else
		{
			if (m_initial.size() > 1)
			{
				ePtr<iDVBFrontendParameters> tp = m_initial.first();
				int type;
				if (tp && !tp->getSystem(type))
				{
					switch(type)
					{
						case iDVBFrontend::feSatellite:
						{
							eDVBFrontendParametersSatellite parm;
							tp->getDVBS(parm);
							db->removeFlags(eDVBService::dxNewFound, -1, -1, -1, parm.orbital_position);
							break;
						}
						case iDVBFrontend::feCable:
							db->removeFlags(eDVBService::dxNewFound, 0xFFFF0000, -1, -1, -1);
							break;
						case iDVBFrontend::feTerrestrial:
							db->removeFlags(eDVBService::dxNewFound, 0xEEEE0000, -1, -1, -1);
							break;
						case iDVBFrontend::feATSC:
							/* semnul "toate canalele ATSC" (lib/dvb/hdsatsc.h), nu un spatiu de nume */
							db->removeFlags(eDVBService::dxNewFound, (int)hdsatsc::HDS_ATSC_TOATE, -1, -1, -1);
							break;
					}
				}
			}
		}
	}
}
