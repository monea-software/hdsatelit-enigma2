/* Modified by moneasoftware.com and hdsatelit.com, 2026 */
#ifndef __servicedvbrecord_h
#define __servicedvbrecord_h

#include <lib/service/iservice.h>
#include <lib/dvb/idvb.h>

#include <lib/dvb/pmt.h>
#include <lib/dvb/eit.h>
#include <set>

#include <lib/service/servicedvb.h>

class eDVBServiceRecord: public eDVBServiceBase,
	public iRecordableService, 
	public iStreamableService,
	public iSubserviceList,
	public sigc::trackable
{
	DECLARE_REF(eDVBServiceRecord);
public:
	RESULT connectEvent(const sigc::slot<void(iRecordableService*, int)> &event, ePtr<eConnection> &connection);
	RESULT prepare(const char *filename, time_t begTime, time_t endTime, int eit_event_id, const char *name, const char *descr, const char *tags);
	RESULT prepareStreaming();
	RESULT start(bool simulate=false);
	RESULT stop();
	RESULT stream(ePtr<iStreamableService> &ptr);
	RESULT getError(int &error) { error = m_error; return 0; }
	RESULT frontendInfo(ePtr<iFrontendInformation> &ptr);
	RESULT subServices(ePtr<iSubserviceList> &ptr);
	RESULT setYieldsToZap(bool yields);
	RESULT setDecodareMaiTarziu(bool on, bool pe_televizor);

		// iStreamableService
	PyObject *getStreamingData();

		// iSubserviceList
	int getNumberOfSubservices();
	RESULT getSubservice(eServiceReference &subservice, unsigned int n);
private:
	enum { stateIdle, statePrepared, stateRecording };
	bool m_simulate;
	int m_state, m_want_record;
	friend class eServiceFactoryDVB;
	eDVBServiceRecord(const eServiceReferenceDVB &ref);
	
	eDVBServiceEITHandler m_event_handler;
	
	eServiceReferenceDVB m_ref;
	
	ePtr<iDVBTSRecorder> m_record;
	ePtr<eConnection> m_con_record_event;
	
	int m_recording, m_tuned, m_error;
	std::set<int> m_pids_active;
	std::string m_filename;

	std::map<int,pts_t> m_event_timestamps;
	int m_target_fd;
	int m_streaming;
	int m_last_event_id;
	
	int doPrepare();
	int doRecord();
	/* PIDs stored in lamedb (c: lines), for the local stream in the pipe (8001 server) */
	void adaugaPidTinuteMinte(std::set<int> &pids);

		/* "decode later" (setDecodareMaiTarziu): the flag, the service was on TV at boot and what was last written
		   in <file>.hdsdecodare (it is rewritten only when it changes) */
	bool m_decodare_mai_tarziu;
	bool m_decodare_pe_televizor;
		/* SoftCSA (lib/dvb/csasession.h): a recording or a stream of the stream server (8001) of a CSA-ALT service gets
		   the stream descrambled, by a session of its own; only with a softcam which already gave control words over the
		   socket (an active session without keys would turn the scrambled packets into null packets), never for
		   "decode later" */
	ePtr<eDVBCSASession> m_csa_session;
	void standardCsaReady(const eServiceReferenceDVB &ref);
	void softCsaRecord(const eDVBServicePMTHandler::program &program);
		/* a control word of this service came: softCsaRecord again, when the PMT came before the first word */
	void cwForRecord(eServiceReferenceDVB ref, int parity, const char *cw, uint16_t caid, uint32_t service_id);
	std::string m_decodare_scris;
	void scrieDecodare(const eDVBServicePMTHandler::program &program, const std::set<int> &pids);

			/* events */
	void serviceEvent(int event);
		/* FAN1612N: depth of serviceEvent (events of m_service_handler) on the stack; stop() frees the tuner at once
		   only outside them, so the PMT handler never loses its channel in the middle of its own event */
	int m_in_service_event;
	void serviceEventInner(int event);
	sigc::signal<void(iRecordableService*, int)> m_event;
	
			/* recorder events */
	void recordEvent(int event);

			/* eit updates */
	void gotNewEvent();
	void saveCutlist();
};

#endif
