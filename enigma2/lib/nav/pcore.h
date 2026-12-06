/* Modificat de moneasoftware.com si hdsatelit.com, 2026 */
#ifndef __lib_nav_pcore_h
#define __lib_nav_pcore_h

#include <lib/nav/core.h>
#include <lib/python/connections.h>

/* a subset of eNavigation */

class pNavigation: public iObject, public sigc::trackable
{
	DECLARE_REF(pNavigation);
public:
	PSignal1<void, int> m_event;
	PSignal2<void, ePtr<iRecordableService>&, int> m_record_event;

	pNavigation(int video_target=0);
	
	RESULT playService(const eServiceReference &service);
	RESULT stopService();
	RESULT stopServiceForZap();
	RESULT pause(int p);
	SWIG_VOID(RESULT) getCurrentService(ePtr<iPlayableService> &SWIG_OUTPUT);

	SWIG_VOID(RESULT) recordService(const eServiceReference &ref, ePtr<iRecordableService> &SWIG_OUTPUT, bool simulate);
	RESULT stopRecordService(ePtr<iRecordableService> &service);
	PyObject *getRecordings(bool simulate=false);

private:
	ePtr<eNavigation> m_core;
	ePtr<eConnection> m_nav_event_connection, m_nav_record_event_connection;
	void navEvent(int event);
	void navRecordEvent(ePtr<iRecordableService>, int event);
};

#endif
