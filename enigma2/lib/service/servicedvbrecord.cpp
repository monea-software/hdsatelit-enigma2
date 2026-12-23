/* Modified by moneasoftware.com and hdsatelit.com, 2026 */
#include <lib/service/servicedvbrecord.h>
#include <lib/service/hdsfluxhttp.h>
#include <lib/base/eerror.h>
#include <lib/dvb/epgcache.h>
#include <lib/dvb/metaparser.h>
#include <lib/dvb/hdsurmamotor.h>
#include <lib/dvb/cahandler.h>
#include <lib/dvb_ci/dvbci.h>
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <unistd.h>

	/* for cutlist */
#include <byteswap.h>
#include <netinet/in.h>

#ifndef BYTE_ORDER
#error no byte order defined!
#endif

DEFINE_REF(eDVBServiceRecord);

eDVBServiceRecord::eDVBServiceRecord(const eServiceReferenceDVB &ref): m_ref(ref)
{
	CONNECT(m_service_handler.serviceEvent, eDVBServiceRecord::serviceEvent);
	CONNECT(m_event_handler.m_eit_changed, eDVBServiceRecord::gotNewEvent);
	m_state = stateIdle;
	m_want_record = 0;
	m_tuned = 0;
	m_target_fd = -1;
	m_error = 0;
	m_streaming = 0;
	m_simulate = false;
	m_last_event_id = -1;
	m_decodare_mai_tarziu = false;
	m_decodare_pe_televizor = false;
	if (auto ca = eDVBCAHandler::getInstance())
	{
		/* sigc::trackable: both are disconnected when this object goes away */
		ca->standardReady.connect(sigc::mem_fun(*this, &eDVBServiceRecord::standardCsaReady));
		ca->receivedCw.connect(sigc::mem_fun(*this, &eDVBServiceRecord::cwForRecord));
	}
	m_in_service_event = 0;
}

void eDVBServiceRecord::serviceEvent(int event)
{
	eDebug("RECORD service event %d", event);
	++m_in_service_event;
	serviceEventInner(event);
	--m_in_service_event;
}

void eDVBServiceRecord::serviceEventInner(int event)
{
	switch (event)
	{
	case eDVBServicePMTHandler::eventTuned:
	{
		eDebug("tuned..");
		m_tuned = 1;

			/* start feeding EIT updates */
		ePtr<iDVBDemux> m_demux;
		if (!m_service_handler.getDataDemux(m_demux))
		{
			eServiceReferenceDVB &ref = (eServiceReferenceDVB&) m_ref;
			int sid = ref.getParentServiceID().get();
			if (!sid)
				sid = ref.getServiceID().get();
			if ( ref.getParentTransportStreamID().get() &&
				ref.getParentTransportStreamID() != ref.getTransportStreamID() )
				m_event_handler.startOther(m_demux, sid);
			else
				m_event_handler.start(m_demux, sid);
		}

		if (m_state == stateRecording && m_want_record)
			doRecord();
		m_event((iRecordableService*)this, evTunedIn);
		break;
	}
	case eDVBServicePMTHandler::eventTuneFailed:
	{
		eDebug("record failed to tune");
		m_event((iRecordableService*)this, evTuneFailed);
		break;
	}
	case eDVBServicePMTHandler::eventNewProgramInfo:
	{
		if (m_state == stateIdle)
			doPrepare();
		else if (m_want_record) /* doRecord can be called from Prepared and Recording state */
			doRecord();
		m_event((iRecordableService*)this, evNewProgramInfo);
		break;
	}
	case eDVBServicePMTHandler::eventMisconfiguration:
		m_error = errMisconfiguration;
		m_event((iRecordableService*)this, evTuneFailed);
		break;
	case eDVBServicePMTHandler::eventNoResources:
		m_error = errNoResources;
		m_event((iRecordableService*)this, evTuneFailed);
		break;
	}
}

RESULT eDVBServiceRecord::prepare(const char *filename, time_t begTime, time_t endTime, int eit_event_id, const char *name, const char *descr, const char *tags)
{
	m_filename = filename;
	m_streaming = 0;
	
	if (m_state == stateIdle)
	{
		int ret = doPrepare();
		if (!ret)
		{
			eServiceReferenceDVB ref = m_ref.getParentServiceReference();
			ePtr<eDVBResourceManager> res_mgr;
			eDVBMetaParser meta;
			std::string service_data;
			if (!ref.valid())
				ref = m_ref;
			if (!eDVBResourceManager::getInstance(res_mgr))
			{
				ePtr<iDVBChannelList> db;
				if (!res_mgr->getChannelList(db))
				{
					ePtr<eDVBService> service;
					if (!db->getService(ref, service))
					{
						char tmp[255];
						sprintf(tmp, "f:%x", service->m_flags);
						service_data += tmp;
						// cached pids
						for (int x=0; x < eDVBService::cacheMax; ++x)
						{
							int entry = service->getCacheEntry((eDVBService::cacheID)x);
							if (entry != -1)
							{
								sprintf(tmp, ",c:%02d%04x", x, entry);
								service_data += tmp;
							}
						}
					}
				}
			}
			meta.m_time_create = begTime;
			meta.m_ref = m_ref;
			meta.m_data_ok = 1;
			meta.m_service_data = service_data;
			if (name)
				meta.m_name = name;
			if (descr)
				meta.m_description = descr;
			if (tags)
				meta.m_tags = tags;
			ret = meta.updateMeta(filename) ? -255 : 0;
			/* after ~eEPGCache (exit) getInstance() returns 0: meta written, without .eit */
			eEPGCache *epg = eEPGCache::getInstance();
			if (!ret && epg)
			{
				const eit_event_struct *event = 0;
				epg->Lock();
				if ( eit_event_id != -1 )
				{
					eDebug("query epg event id %d", eit_event_id);
					epg->lookupEventId(ref, eit_event_id, event);
				}
				if ( !event && (begTime != -1 && endTime != -1) )
				{
					time_t queryTime = begTime + ((endTime-begTime)/2);
					tm beg, end, query;
					localtime_r(&begTime, &beg);
					localtime_r(&endTime, &end);
					localtime_r(&queryTime, &query);
					eDebug("query stime %d:%d:%d, etime %d:%d:%d, qtime %d:%d:%d",
						beg.tm_hour, beg.tm_min, beg.tm_sec,
						end.tm_hour, end.tm_min, end.tm_sec,
						query.tm_hour, query.tm_min, query.tm_sec);
					epg->lookupEventTime(ref, queryTime, event);
				}
				if ( event )
				{
					eDebug("found event.. store to disc");
					std::string fname = filename;
					fname.erase(fname.length()-2, 2);
					fname+="eit";
					int fd = open(fname.c_str(), O_CREAT|O_WRONLY, 0777);
					if (fd>-1)
					{
						int evLen=HILO(event->descriptors_loop_length)+12/*EIT_LOOP_SIZE*/;
						int wr = ::write( fd, (unsigned char*)event, evLen );
						if ( wr != evLen )
							eDebug("eit write error (%m)");
						::close(fd);
					}
				}
				epg->Unlock();
			}
		}
		return ret;
	}
	return -1;
}

RESULT eDVBServiceRecord::prepareStreaming()
{
	m_filename = "";
	m_streaming = 1;
	if (m_state == stateIdle)
		return doPrepare();
	return -1;
}

RESULT eDVBServiceRecord::start(bool simulate)
{
	m_simulate = simulate;
	m_want_record = 1;
		/* when tune wasn't yet successfully, doRecord stays in "prepared"-state which is fine. */
	m_event((iRecordableService*)this, evStart);
	return doRecord();
}

RESULT eDVBServiceRecord::stop()
{
	if (!m_simulate)
		eDebug("stop recording!");
	if (m_state == stateRecording)
	{
		if (m_record)
		{
			m_record->stop();
			m_record->setDescrambler(0);
		}
		m_csa_session = 0;
	} else if (!m_simulate)
		eDebug("(was not recording)");
	// The output can already be open while waiting for the first PMT.
	if (m_target_fd >= 0)
	{
		::close(m_target_fd);
		m_target_fd = -1;
	}
	if (m_state == stateRecording)
	{
		saveCutlist();
		m_state = statePrepared;
	}
	if (m_state == statePrepared)
	{
		m_record = 0;
		m_state = stateIdle;
	}
	/* FAN1612N (assistance 375683, novaler4kpro 0.8.0): a stopped recording gives its tuner back now, as
	   eDVBServicePlay::stop does. Until now only the destructor freed the PMT handler, so a plugin which keeps the
	   object of its stopped capture (timeshift / AAC capture of the TV channel) kept tuner A: with one tuner, the
	   zap to another transponder got "allocate Channel: res -6". A later prepare()/start() tunes again (doPrepare
	   from stateIdle), so m_tuned goes back to 0. Inside an event of the PMT handler the channel stays until the
	   destructor, as before: the handler goes on using it after the event. */
	if (m_in_service_event == 0 && m_state == stateIdle)
	{
		m_service_handler.free();
		m_tuned = 0;
	}
	m_event((iRecordableService*)this, evRecordStopped);
	return 0;
}

int eDVBServiceRecord::doPrepare()
{
		/* allocate a ts recorder if we don't already have one. */
	if (m_state == stateIdle)
	{
		m_pids_active.clear();
		m_state = statePrepared;
		/* HDSatelit (engine trace): who requested tuning and for which channel; a record in a process pipe is the
		   transmission to the browser or a local stream (Components/HdsTransmisie.py, Hds/DabT2/server8001.py) */
		std::string hds_ref = m_ref.toString();
		const bool hds_teava = m_filename.compare(0, 14, "/proc/self/fd/") == 0;
		const char *hds_cine = m_streaming ? "flux (streamserver)"
			: (hds_teava ? "inregistrare intr-o teava (transmisie)" : "inregistrare");
		hdsurma::Motiv hds_motiv(hds_cine, hds_ref.c_str());
		// Serverul8001 and the transmission use the recorder in a pipe, without prepareStreaming.
		// The CA role is stream; the recorder mode and its decryption remain the same.
		m_service_handler.setAccessUsage((m_streaming || hds_teava) ? (1u << 7) : (1u << 1));
		if (!m_ref.path.empty())
		{
			// The factory admits local T2 streams only. Use a separate DVR input
			// so the selected SID keeps recording when the player goes away.
			if (m_simulate)
				return 0;
			eHdsFluxHttp *http = new eHdsFluxHttp();
			ePtr<iTsSource> source = http;
			if (http->open(m_ref.path))
				return -EINVAL;
			int result = m_service_handler.tuneExt(m_ref, 0, source, nullptr, nullptr, false, nullptr);
			// playSource signals state_ok synchronously. A failed demux allocation
			// may otherwise look like a successful tune without any data.
			if (!result && !m_tuned)
				return -ENODEV;
			return result;
		}
		return m_service_handler.tune(m_ref, 0, 0, m_simulate);
	}
	return 0;
}

void eDVBServiceRecord::adaugaPidTinuteMinte(std::set<int> &pids)
{
	eServiceReferenceDVB ref = m_ref.getParentServiceReference();
	if (!ref.valid())
		ref = m_ref;
	ePtr<eDVBResourceManager> res_mgr;
	ePtr<iDVBChannelList> db;
	ePtr<eDVBService> service;
	if (eDVBResourceManager::getInstance(res_mgr) || res_mgr->getChannelList(db) || db->getService(ref, service))
		return;
	for (int x = 0; x < eDVBService::cacheMax; ++x)
	{
		if (x == eDVBService::cVTYPE || x == eDVBService::cACHANNEL || x == eDVBService::cAC3DELAY
			|| x == eDVBService::cPCMDELAY)
			continue;
		int pid = service->getCacheEntry((eDVBService::cacheID)x);
		if (pid == -1)
			continue;
		if (x == eDVBService::cSUBTITLE)
			pid = (pid & 0xFFFF0000) >> 16;
		if (pid > 0 && pid < 0x1fff && pids.insert(pid).second)
			eDebug("RECORD: PID tinut minte %04x (c:%02d)", pid, x);
	}
}

int eDVBServiceRecord::doRecord()
{
	int err = doPrepare();
	if (err)
	{
		m_error = errTuneFailed;
		m_event((iRecordableService*)this, evRecordFailed);
		return err;
	}
	
	if (!m_tuned)
		return 0; /* try it again when we are tuned in */
	
	if (!m_record && m_tuned && !m_streaming && !m_simulate)
	{
		eDebug("Recording to %s...", m_filename.c_str());
		::remove(m_filename.c_str());
		int fd = ::open(m_filename.c_str(), O_WRONLY|O_CREAT|O_LARGEFILE, 0644);
		if (fd == -1)
		{
			eDebug("eDVBServiceRecord - can't open recording file!");
			m_error = errOpenRecordFile;
			m_event((iRecordableService*)this, evRecordFailed);
			return errOpenRecordFile;
		}

			/* turn off kernel caching strategies */
		posix_fadvise(fd, 0, 0, POSIX_FADV_RANDOM);

		ePtr<iDVBDemux> demux;
		if (m_service_handler.getDataDemux(demux))
		{
			eDebug("eDVBServiceRecord - NO DEMUX available!");
			::close(fd);
			m_error = errNoDemuxAvailable;
			m_event((iRecordableService*)this, evRecordFailed);
			return errNoDemuxAvailable;
		}
		demux->createTSRecorder(m_record);
		if (!m_record)
		{
			eDebug("eDVBServiceRecord - no ts recorder available.");
			::close(fd);
			m_error = errNoTsRecorderAvailable;
			m_event((iRecordableService*)this, evRecordFailed);
			return errNoTsRecorderAvailable;
		}
		m_record->setTargetFD(fd);
		m_record->setTargetFilename(m_filename.c_str());
		m_record->connectEvent(sigc::mem_fun(*this, &eDVBServiceRecord::recordEvent), m_con_record_event);

		m_target_fd = fd;
	}
	
	if (m_streaming)
	{
		m_state = stateRecording;
		eDebug("start streaming...");
	} else
	{
		eDebug("start recording...");

		eDVBServicePMTHandler::program program;
		if (m_service_handler.getProgramInfo(program))
			eDebug("getting program info failed.");
		else
		{
			std::set<int> pids_to_record;

			pids_to_record.insert(0); // PAT

			if (program.pmtPid != -1)
				pids_to_record.insert(program.pmtPid); // PMT

			int timing_pid = -1, timing_pid_type = -1;

			eDebugNoNewLine("RECORD: have %zd video stream(s)", program.videoStreams.size());
			if (!program.videoStreams.empty())
			{
				eDebugNoNewLine(" (");
				for (std::vector<eDVBServicePMTHandler::videoStream>::const_iterator
					i(program.videoStreams.begin()); 
					i != program.videoStreams.end(); ++i)
				{
					pids_to_record.insert(i->pid);
					
					if (timing_pid == -1)
					{
						timing_pid = i->pid;
						timing_pid_type = i->type;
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
					pids_to_record.insert(i->pid);
	
					if (timing_pid == -1)
					{
						timing_pid = i->pid;
						timing_pid_type = -1;
					}
				
					if (i != program.audioStreams.begin())
						eDebugNoNewLine(", ");
					eDebugNoNewLine("%04x", i->pid);
				}
				eDebugNoNewLine(")");
			}
			if (!program.subtitleStreams.empty())
			{
				eDebugNoNewLine(" (");
				for (std::vector<eDVBServicePMTHandler::subtitleStream>::const_iterator
					i(program.subtitleStreams.begin());
					i != program.subtitleStreams.end(); ++i)
				{
					pids_to_record.insert(i->pid);
	
					if (i != program.subtitleStreams.begin())
						eDebugNoNewLine(", ");
					eDebugNoNewLine("%04x", i->pid);
				}
				eDebugNoNewLine(")");
			}
			eDebugNoNewLine(", and the pcr pid is %04x", program.pcrPid);
			/* a service played from cached pids without a cached PCR (dxNoDVB) has pcrPid -1: never record PID -1 */
			if (program.pcrPid > 0 && program.pcrPid < 0x1fff)
				pids_to_record.insert(program.pcrPid);
			eDebug(", and the text pid is %04x", program.textPid);
			if (program.textPid != -1)
				pids_to_record.insert(program.textPid); // Videotext

			/* HDSatelit: a local stream in a process pipe (the image's 8001 server, Hds/DabT2/server8001.py) receives
			   the PIDs remembered in the service list (lamedb, c: rows), like the streamserver of other images. This
			   is how the data PID of a carrier on 30W arrives (entire terrestrial TS carried in PID, with stream_type
			   0x90 in PMT, which the PMT does not provide as image or sound), with the PMT read: the real
			   service's CA PMT goes to the access module, so an encrypted stream can be decrypted by the user's
			   module. File recordings remain unchanged. Without cVTYPE, cACHANNEL, cAC3DELAY, cPCMDELAY (they are
			   not PIDs); from cSUBTITLE only the PID (16-31 bits). */
			if (m_filename.compare(0, 14, "/proc/self/fd/") == 0)
				adaugaPidTinuteMinte(pids_to_record);

			/* "decode later": program and track ECM PIDs (from the real PMT; from cache the ECM PID is
			   -1), EIT and TDT for time and program; without EMM */
			if (m_decodare_mai_tarziu)
			{
				for (std::list<eDVBServicePMTHandler::program::capid_pair>::const_iterator i(program.caids.begin());
					i != program.caids.end(); ++i)
				{
					if (i->capid > 0x1f && i->capid < 0x1fff)
						pids_to_record.insert(i->capid);
				}
				pids_to_record.insert(0x12); // EIT
				pids_to_record.insert(0x14); // TDT / TOT
			}

				/* find out which pids are NEW and which pids are obsolete.. */
			std::set<int> new_pids, obsolete_pids;

			std::set_difference(pids_to_record.begin(), pids_to_record.end(), 
					m_pids_active.begin(), m_pids_active.end(),
					std::inserter(new_pids, new_pids.begin()));

			std::set_difference(
					m_pids_active.begin(), m_pids_active.end(),
					pids_to_record.begin(), pids_to_record.end(), 
					std::inserter(obsolete_pids, obsolete_pids.begin())
					);
			
			for (std::set<int>::iterator i(new_pids.begin()); i != new_pids.end(); ++i)
			{
				eDebug("ADD PID: %04x", *i);
				m_record->addPID(*i);
			}

			for (std::set<int>::iterator i(obsolete_pids.begin()); i != obsolete_pids.end(); ++i)
			{
				eDebug("REMOVED PID: %04x", *i);
				m_record->removePID(*i);
			}

			if (timing_pid != -1)
				m_record->setTimingPID(timing_pid, timing_pid_type);

			m_pids_active = pids_to_record;

			if (m_decodare_mai_tarziu && !m_simulate && m_filename.compare(0, 6, "/proc/") != 0)
				scrieDecodare(program, pids_to_record);

			softCsaRecord(program);

			if (m_state != stateRecording)
			{
				if (m_record->start())
				{
					m_error = errNoTsRecorderAvailable;
					m_event((iRecordableService*)this, evRecordFailed);
					return m_error;
				}
				m_state = stateRecording;
			}
		}
	}
	m_error = 0;
	m_event((iRecordableService*)this, evRecordRunning);
	return 0;
}

void eDVBServiceRecord::standardCsaReady(const eServiceReferenceDVB &ref)
{
	if (ref != m_ref || !m_record || !m_want_record || m_decodare_mai_tarziu || m_simulate ||
		(m_csa_session && m_csa_session->isActive()))
		return;
	auto ca = eDVBCAHandler::getInstance();
	uint32_t id = ca ? ca->standardId(ref) : 0;
	if (!id) return;
	auto ci = eDVBCIInterfaces::getInstance();
	if (ci && ci->isHandlerAssigned(&m_service_handler)) return;
	ePtr<eDVBCSASession> session = new eDVBCSASession(ref);
	if (!session->init() || !session->activateStandard(id)) return;
	// Attach only after confirmation; until then the recorder is passthrough.
	if (!m_record->setDescrambler(ePtr<iServiceScrambled>((iServiceScrambled*)session)))
		m_csa_session = session;
}

/* RCB2212A: softCsaRecord is called at the PMT, when a recording started with the TV on a free channel (or from standby)
   has no control word yet: cwProven() is false then and nobody tried again, so the whole file stayed scrambled (0.8.0
   accepted any word since the softcam connected). The words of this service prove the softcam; the session of this
   recording gets the word which came now from eDVBCWHandler (registerEngine), not from this signal. */
void eDVBServiceRecord::cwForRecord(eServiceReferenceDVB ref, int, const char *, uint16_t, uint32_t)
{
	if (m_csa_session || m_state != stateRecording || !m_want_record || m_decodare_mai_tarziu || m_simulate ||
		ref.getServiceID() != m_ref.getServiceID() || ref.getTransportStreamID() != m_ref.getTransportStreamID() ||
		ref.getOriginalNetworkID() != m_ref.getOriginalNetworkID())
		return;
	eDVBServicePMTHandler::program program;
	if (!m_service_handler.getProgramInfo(program))
		softCsaRecord(program);
}

void eDVBServiceRecord::softCsaRecord(const eDVBServicePMTHandler::program &program)
{
	standardCsaReady(m_ref); // a stream can start after live reception
	if (m_csa_session || !m_record || m_decodare_mai_tarziu || m_simulate || program.caids.empty())
		return;
	eDVBCAHandler *h = eDVBCAHandler::getInstance();
	if (!h || !h->softCsaReady() || !h->cwProven())
		return;
	uint16_t ecm_pid = 0, caid = 0;
	for (std::list<eDVBServicePMTHandler::program::capid_pair>::const_iterator i(program.caids.begin());
		i != program.caids.end(); ++i)
	{
		if ((i->caid >> 8) == 0x09 && i->capid > 0 && i->capid < 0x1fff)
		{
			ecm_pid = i->capid;
			caid = i->caid;
			break;
		}
	}
	if (!ecm_pid)
		return;
	ePtr<iDVBDemux> demux;
	if (m_service_handler.getDataDemux(demux) || !demux)
		return;
	m_csa_session = new eDVBCSASession(m_ref);
	if (!m_csa_session->init())
	{
		m_csa_session = 0;
		return;
	}
	/* inactive, the session passes the packets as they are; it turns itself on from the ECM (or at once, from the cache
	   of a service seen as CSA-ALT before) */
	if (m_record->setDescrambler(ePtr<iServiceScrambled>((iServiceScrambled*)m_csa_session)) < 0)
	{
		m_csa_session = 0;
		return;
	}
	eDebug("[eDVBServiceRecord] SoftCSA session for %s (%s), PID %04X", m_ref.toString().c_str(),
		m_filename.compare(0, 6, "/proc/") == 0 ? "stream" : "recording", ecm_pid);
	m_csa_session->startECMMonitor(demux, ecm_pid, caid);
}

RESULT eDVBServiceRecord::frontendInfo(ePtr<iFrontendInformation> &ptr)
{
	ptr = this;
	return 0;
}

RESULT eDVBServiceRecord::connectEvent(const sigc::slot<void(iRecordableService*, int)> &event, ePtr<eConnection> &connection)
{
	connection = new eConnection((iRecordableService*)this, m_event.connect(event));
	return 0;
}

RESULT eDVBServiceRecord::stream(ePtr<iStreamableService> &ptr)
{
	ptr = this;
	return 0;
}

extern void PutToDict(ePyObject &dict, const char*key, long val);  // defined in dvb/frontend.cpp

PyObject *eDVBServiceRecord::getStreamingData()
{
	eDVBServicePMTHandler::program program;
	if (!m_tuned || m_service_handler.getProgramInfo(program))
	{
		Py_RETURN_NONE;
	}

	ePyObject r = program.createPythonObject();
	ePtr<iDVBDemux> demux;
	if (!m_service_handler.getDataDemux(demux))
	{
		uint8_t demux_id;
		if (!demux->getCADemuxID(demux_id))
		{
			PutToDict(r, "demux", demux_id);
			const int adapter = eDVBResourceManager::adapterForDemux(demux);
			if (adapter >= 0)
				PutToDict(r, "adapter", adapter);
		}
	}

	return r;
}

void eDVBServiceRecord::recordEvent(int event)
{
	switch (event)
	{
	case iDVBTSRecorder::eventWriteError:
		eWarning("[eDVBServiceRecord] record write error");
		stop();
		m_event((iRecordableService*)this, evRecordWriteError);
		return;
	default:
		eDebug("unhandled record event %d", event);
	}
}

void eDVBServiceRecord::gotNewEvent()
{
	ePtr<eServiceEvent> event_now;
	m_event_handler.getEvent(event_now, 0);

	if (!event_now)
		return;

	int event_id = event_now->getEventId();

	pts_t p;
	
	if (m_record)
	{
		if (m_record->getCurrentPCR(p))
			eDebug("getting PCR failed!");
		else
		{
			m_event_timestamps[event_id] = p;
			eDebug("pcr of eit change: %llx", (unsigned long long)p);
		}
	}

	if (event_id != m_last_event_id)
		eDebug("[eDVBServiceRecord] now running: %s (%d seconds)", event_now->getEventName().c_str(), event_now->getDuration());
	
	m_last_event_id = event_id;

	m_event((iRecordableService*)this, evNewEventInfo);
}

void eDVBServiceRecord::saveCutlist()
{
			/* XXX: dupe of eDVBServicePlay::saveCuesheet, refactor plz */
	std::string filename = m_filename + ".cuts";

	eDVBTSTools tstools;
	
	if (tstools.openFile(m_filename.c_str()))
	{
		eDebug("[eDVBServiceRecord] saving cutlist failed because tstools failed");
		return;
	}
	
	FILE *f = fopen(filename.c_str(), "wb");

	if (f)
	{
		unsigned long long where;
		int what;

		for (std::map<int,pts_t>::iterator i(m_event_timestamps.begin()); i != m_event_timestamps.end(); ++i)
		{
			pts_t p = i->second;
			off_t offset = 0; // fixme, we need to note down both
			if (tstools.fixupPTS(offset, p))
			{
				eDebug("[eDVBServiceRecord] fixing up PTS failed, not saving");
				continue;
			}
			eDebug("fixed up %llx to %llx (offset %llx)", (unsigned long long)i->second, (unsigned long long)p, (unsigned long long)offset);
#if BYTE_ORDER == BIG_ENDIAN
			where = p;
#else
			where = bswap_64(p);
#endif
			what = htonl(2); /* mark */
			fwrite(&where, sizeof(where), 1, f);
			fwrite(&what, sizeof(what), 1, f);
		}
		fclose(f);
	}
	
}

RESULT eDVBServiceRecord::subServices(ePtr<iSubserviceList> &ptr)
{
	ptr = this;
	return 0;
}

RESULT eDVBServiceRecord::setYieldsToZap(bool yields)
{
	/* HDSatelit: a network stream that stops when the live service needs the tuner (lib/dvb/hdscedare.h) */
	m_service_handler.setYieldsToZap(yields);
	return 0;
}

RESULT eDVBServiceRecord::setDecodareMaiTarziu(bool on, bool pe_televizor)
{
	/* registration to the access module is decided at tuning (doPrepare): after it, the flag can no longer be changed,
	   only pe_televizor (which is only found at the start of recording) */
	if (m_streaming)
		return -1;
	if (m_state != stateIdle && on != m_decodare_mai_tarziu)
		return -1;
	m_decodare_mai_tarziu = on;
	m_decodare_pe_televizor = on && pe_televizor;
	if (m_state == stateIdle)
		m_service_handler.setDecodareMaiTarziu(on);
	return 0;
}

void eDVBServiceRecord::scrieDecodare(const eDVBServicePMTHandler::program &program, const std::set<int> &pids)
{
	/* <file>.hdsdecodare: key=value lines, ASCII only, read by the decoding program. "ecm_pid" has
	   PID:CAID pairs (one PID can serve multiple systems), "caid" the systems, each once */
	char tmp[64];
	std::string text = "# HDSatelit: inregistrare de decodat mai tarziu\n";
	text += "versiune=1\nstare=criptat\necm=pastrat\n";
	text += "serviciu=" + m_ref.toString() + "\n";
	snprintf(tmp, sizeof(tmp), "program=0x%04X\n", m_ref.getServiceID().get());
	text += tmp;
	if (program.pmtPid != -1)
	{
		snprintf(tmp, sizeof(tmp), "pmt_pid=0x%04X\n", program.pmtPid);
		text += tmp;
	}
	std::string caid, ecm;
	std::set<uint16_t> caid_vazut;
	std::set<std::pair<int, uint16_t> > ecm_vazut;
	for (std::list<eDVBServicePMTHandler::program::capid_pair>::const_iterator i(program.caids.begin());
		i != program.caids.end(); ++i)
	{
		if (caid_vazut.insert(i->caid).second)
		{
			snprintf(tmp, sizeof(tmp), "%s%04X", caid.empty() ? "" : ",", i->caid);
			caid += tmp;
		}
		if (i->capid > 0x1f && i->capid < 0x1fff && ecm_vazut.insert(std::make_pair(i->capid, i->caid)).second)
		{
			snprintf(tmp, sizeof(tmp), "%s0x%04X:%04X", ecm.empty() ? "" : ",", i->capid, i->caid);
			ecm += tmp;
		}
	}
	text += "caid=" + caid + "\n";
	text += "ecm_pid=" + ecm + "\n";
	std::string lista;
	for (std::set<int>::const_iterator i(pids.begin()); i != pids.end(); ++i)
	{
		snprintf(tmp, sizeof(tmp), "%s0x%04X", lista.empty() ? "" : ",", *i);
		lista += tmp;
	}
	text += "pid_inregistrate=" + lista + "\n";
	text += m_decodare_pe_televizor ? "pe_televizor_la_pornire=1\n" : "pe_televizor_la_pornire=0\n";
	if (text == m_decodare_scris)
		return;

	/* safe write: new file alongside, then swapped with the old one in one move */
	std::string cale = m_filename + ".hdsdecodare";
	std::string nou = cale + ".nou";
	FILE *f = fopen(nou.c_str(), "w");
	if (!f)
	{
		eWarning("[eDVBServiceRecord] %s nu se poate scrie (%m)", nou.c_str());
		return;
	}
	bool bun = fwrite(text.data(), 1, text.size(), f) == text.size();
	bun = (fflush(f) == 0) && bun;
	if (bun)
		fsync(fileno(f));
	bun = (fclose(f) == 0) && bun;
	if (!bun || ::rename(nou.c_str(), cale.c_str()) != 0)
	{
		eWarning("[eDVBServiceRecord] %s nu s-a scris (%m)", cale.c_str());
		::unlink(nou.c_str());
		return;
	}
	m_decodare_scris = text;
	eDebug("[eDVBServiceRecord] decodare mai tarziu: %s (ECM %s)", cale.c_str(), ecm.empty() ? "inca necunoscute" : ecm.c_str());
}

int eDVBServiceRecord::getNumberOfSubservices()
{
	ePtr<eServiceEvent> evt;
	if (!m_event_handler.getEvent(evt, 0))
		return evt->getNumOfLinkageServices();
	return 0;
}

RESULT eDVBServiceRecord::getSubservice(eServiceReference &sub, unsigned int n)
{
	ePtr<eServiceEvent> evt;
	if (!m_event_handler.getEvent(evt, 0))
	{
		if (!evt->getLinkageService(sub, m_ref, n))
			return 0;
	}
	sub.type=eServiceReference::idInvalid;
	return -1;
}
