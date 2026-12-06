/* Modificat de moneasoftware.com si hdsatelit.com, 2026 */
#include <lib/nav/core.h>
#include <lib/service/servicefcc.h>
#include <lib/base/eerror.h>
#include <lib/python/python.h>

eNavigation *eNavigation::instance = 0;

void eNavigation::serviceEvent(iPlayableService* service, int event)
{
	if (m_runningService && service != m_runningService)
	{
		eDebug("nav: event %d for other service", event);
		return;
	}
	m_event(event);
}

void eNavigation::recordEvent(iRecordableService* service, int event)
{
	if (m_recordings.find(service) == m_recordings.end())
	{
		eDebug("nav: event for non registered recording service");
		return;
	}
	m_record_event(service, event);
}

RESULT eNavigation::playService(const eServiceReference &service)
{
	if (m_video_target < 0 || m_video_target > 3)
		return -1;
	stopServiceForZap();
	
	ASSERT(m_servicehandler);
	RESULT res = 0;
	eFCCServiceManager *fcc = eFCCServiceManager::getInstance();
	if (m_video_target || !fcc->takePrepared(service, m_runningService))
	{
		fcc->cleanupFCCService();
		res = m_servicehandler->play(service, m_runningService);
	}
	if (m_runningService)
	{
		if (m_video_target && m_runningService->setTarget(m_video_target))
		{
			m_runningService = 0;
			return -1;
		}
		m_runningService->connectEvent(sigc::mem_fun(*this, &eNavigation::serviceEvent), m_service_event_conn);
		res = m_runningService->start();
	}
	return res;
}

RESULT eNavigation::connectEvent(const sigc::slot<void(int)> &event, ePtr<eConnection> &connection)
{
	connection = new eConnection(this, m_event.connect(event));
	return 0;
}

RESULT eNavigation::connectRecordEvent(const sigc::slot<void(ePtr<iRecordableService>, int)> &event, ePtr<eConnection> &connection)
{
	connection = new eConnection(this, m_record_event.connect(event));
	return 0;
}

RESULT eNavigation::getCurrentService(ePtr<iPlayableService> &service)
{
	service = m_runningService;
	return 0;
}

RESULT eNavigation::stopService(void)
{
	/* Standby/player exit gives background tuners back. A zap keeps predictions
	 * until takePrepared decides whether the next channel is already ready. */
	if (!m_video_target && !m_fcc_zapping)
		eFCCServiceManager::getInstance()->cleanupFCCService();
		/* check if there is a running service... */
	if (!m_runningService)
		return 1;

	ePtr<iPlayableService> tmp = m_runningService;
	m_runningService=0;
	tmp->stop();

	/* send stop event */
	m_event(iPlayableService::evEnd);

		/* kill service. */
	m_service_event_conn = 0;
	return 0;
}

RESULT eNavigation::stopServiceForZap()
{
	bool wasZapping = m_fcc_zapping;
	m_fcc_zapping = true;
	int r = stopService();
	m_fcc_zapping = wasZapping;
	return r;
}

RESULT eNavigation::recordService(const eServiceReference &ref, ePtr<iRecordableService> &service, bool simulate)
{
	if (!simulate) eFCCServiceManager::getInstance()->cleanupFCCService();
	ASSERT(m_servicehandler);
	RESULT res = m_servicehandler->record(ref, service);
	/* EPG (0.7.7, asistenta 058499): inregistrarea simulata reusita nu mai scrie randul (EPGImport verifica asa fiecare
	   canal din rytec.channels.xml, 10.431 intr-un import, si umplea hds-interfata.log); esecul si cea adevarata raman */
	if (!simulate || res)
		eDebug("record: %d", res);
	if (res)
		service = 0;
	else
	{
		if (simulate)
			m_simulate_recordings.insert(service);
		else
		{
			ePtr<eConnection> conn;
			service->connectEvent(sigc::mem_fun(*this, &eNavigation::recordEvent), conn);
			m_recordings[service]=conn;
		}
	}
	return res;
}

RESULT eNavigation::stopRecordService(ePtr<iRecordableService> &service)
{
	service->stop();
	std::set<ePtr<iRecordableService> >::iterator it =
		m_simulate_recordings.find(service);
	if (it != m_simulate_recordings.end())
	{
		m_simulate_recordings.erase(it);
		return 0;
	}
	else
	{
		std::map<ePtr<iRecordableService>, ePtr<eConnection> >::iterator it =
			m_recordings.find(service);
		if (it != m_recordings.end())
		{
			m_recordings.erase(it);
			/* send stop event */
			m_record_event(service, iRecordableService::evEnd);
			return 0;
		}
	}

	eDebug("try to stop non running recording!!");  // this should not happen
	return -1;
}

PyObject *eNavigation::getRecordings(bool simulate)
{
	ePyObject result = PyList_New(simulate ? m_simulate_recordings.size() : m_recordings.size());
	int pos=0;
	if (simulate)
		for (std::set<ePtr<iRecordableService> >::iterator it(m_simulate_recordings.begin()); it != m_simulate_recordings.end(); ++it)
			PyList_SET_ITEM(result, pos++, NEW_iRecordableServicePtr(*it));
	else
		for (std::map<ePtr<iRecordableService>, ePtr<eConnection> >::iterator it(m_recordings.begin()); it != m_recordings.end(); ++it)
			PyList_SET_ITEM(result, pos++, NEW_iRecordableServicePtr(it->first)); 
	return result;
}

RESULT eNavigation::pause(int dop)
{
	if (!m_runningService)
		return -1;
	ePtr<iPauseableService> p;
	if (m_runningService->pause(p))
		return -2;
	if (dop)
		return p->pause();
	else
		return p->unpause();
}

eNavigation::eNavigation(iServiceHandler *serviceHandler, int video_target): m_video_target(video_target)
{
	ASSERT(serviceHandler);
	m_servicehandler = serviceHandler;
	if (m_video_target == 0 && !instance)
		instance = this;
}

eNavigation::~eNavigation()
{
	/* Withdraw before stopService can dispatch callbacks into native clients. */
	if (instance == this)
		instance = 0;
	stopService();
}

DEFINE_REF(eNavigation);
