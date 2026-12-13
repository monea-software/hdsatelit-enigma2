/* Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 */
#include <lib/service/servicefcc.h>
#include <lib/dvb/dvb.h>
#include <lib/dvb/hdshbbtvpermis.h>
#include <lib/base/eerror.h>
#include <lib/base/nconfig.h>
#include <lib/base/hdsjurnal.h>
#include <lib/dvb/frontend.h>

namespace {
hdsfcc::Pool &driver() {
	static hdsfcc::System system;
	static hdsfcc::Pool pool(system);
	return pool;
}
}

eFCCServiceManager::eFCCServiceManager() {}

eFCCServiceManager *eFCCServiceManager::getInstance() {
	/* The DVB resources are process resources, like eServiceCenter. No dependency
	 * on a particular Python navigation object or on a receiver model name. */
	driver(); /* Construct the pool first, so sessions are destroyed before it. */
	static eFCCServiceManager manager;
	return &manager;
}

int eFCCServiceManager::getFCCDeviceCount() const { return driver().count(); }
bool eFCCServiceManager::isAvailable() const { return getFCCDeviceCount() > 0; }
bool eFCCServiceManager::isEnable() const { return enabled && isAvailable(); }

bool eFCCServiceManager::checkAvailable(const eServiceReference &ref) {
	if (!getInstance()->isEnable() || ref.type != eServiceFactoryDVB::id || !ref.path.empty() || ref.flags)
		return false;
	/* Radio, file playback and IP services have no FCC video to prepare. */
	int type = ((const eServiceReferenceDVB &)ref).getServiceType();
	return type != 2 && type != 10;
}

void eFCCServiceManager::setFCCEnable(int value) {
	enabled = value != 0 && isAvailable();
	if (!enabled) {
		cleanupFCCService();
		/* The playing service stays tuned. It switches to its ordinary decoder. */
		std::vector<ePtr<eDVBServiceFCC> > active;
		for (auto &item: services) active.push_back(item.second.service);
		/* Keep active ownership across repeated off/on toggles. A later PMT may
		 * enable FCC again on that same service, without another start(). */
		for (auto &service: active) service->disableFCC();
	}
}

RESULT eFCCServiceManager::playFCCService(const eServiceReference &ref, ePtr<iPlayableService> &out) {
	out = 0;
	if (!checkAvailable(ref)) return -1;
	auto existing = services.find(ref);
	if (existing != services.end()) {
		if (existing->second.state == fcc_state_failed) return -1;
		out = existing->second.service.operator->();
		return 0;
	}
	/* One driver slot is reserved for the visible channel, including a cold zap. */
	unsigned preparing = 0;
	for (auto &item: services) if (item.second.state != fcc_state_decoding) ++preparing;
	if (preparing >= unsigned(getFCCDeviceCount() - 1)) return -1;
	/* Construct our DVB service directly. The image is built without RTTI, and
	 * a service returned by an externally replaced factory cannot be downcast. */
	ePtr<eDVBService> data;
	ePtr<eDVBResourceManager> resources;
	ePtr<iDVBChannelList> channels;
	if (!eDVBResourceManager::getInstance(resources) && resources &&
		!resources->getChannelList(channels) && channels)
		channels->getService((const eServiceReferenceDVB &)ref, data);
	eDVBServiceFCC *service = new eDVBServiceFCC(ref, data);
	out = service;
	service->prepareInBackground();
	track(ref, service);
	Entry &entry = services[ref];
	entry.state = fcc_state_preparing;
	eDebug("[FCC] pregatire %s", ref.toString().c_str());
	int r = service->start();
	if (r) {
		stopFCCService(ref);
		out = 0;
	}
	return r;
}

void eFCCServiceManager::event(iPlayableService *service, int ev) {
	for (auto &item: services) if (item.second.service.operator->() == service) {
		if (item.second.state != fcc_state_decoding &&
			(ev == iPlayableService::evTuneFailed || ev == iPlayableService::evFccFailed))
			item.second.state = fcc_state_failed;
		/* Python may stop a service from this callback. Do not retain an iterator. */
		m_fcc_event(ev);
		return;
	}
}

void eFCCServiceManager::track(const eServiceReference &ref, eDVBServiceFCC *service) {
	Entry &entry = services[ref];
	entry.service = service;
	entry.state = fcc_state_decoding;
	service->connectEvent(sigc::mem_fun(*this, &eFCCServiceManager::event), entry.connection);
}

void eFCCServiceManager::released(eDVBServiceFCC *service) {
	for (auto it = services.begin(); it != services.end(); ++it)
		if (it->second.service.operator->() == service) { services.erase(it); return; }
}

RESULT eFCCServiceManager::stopFCCService(const eServiceReference &ref) {
	auto it = services.find(ref);
	if (it == services.end()) return -1;
	/* A plugin cleaning its prediction list cannot stop the channel being watched. */
	if (it->second.state == fcc_state_decoding) return 0;
	ePtr<eDVBServiceFCC> service = it->second.service;
	services.erase(it);
	return service->stop();
}

RESULT eFCCServiceManager::stopFCCService() {
	std::vector<eServiceReference> failed;
	for (auto &item: services) if (item.second.state == fcc_state_failed) failed.push_back(item.first);
	for (const auto &ref: failed) stopFCCService(ref);
	return 0;
}

RESULT eFCCServiceManager::cleanupFCCService() {
	std::vector<eServiceReference> pending;
	for (auto &item: services) if (item.second.state != fcc_state_decoding) pending.push_back(item.first);
	for (const auto &ref: pending) stopFCCService(ref);
	return 0;
}

bool eFCCServiceManager::takePrepared(const eServiceReference &ref, ePtr<iPlayableService> &out) {
	auto it = services.find(ref);
	if (checkAvailable(ref) && it != services.end() && it->second.state == fcc_state_preparing &&
		it->second.service->ready()) {
		it->second.state = fcc_state_decoding;
		it->second.service->promote();
		out = it->second.service.operator->();
		eDebug("[FCC] preluare fara reacordare %s", ref.toString().c_str());
		return true;
	}
	/* A miss must never leave the normal zap without a tuner. */
	cleanupFCCService();
	return false;
}

PyObject *eFCCServiceManager::getFCCServiceList() {
	PyObject *result = PyDict_New();
	if (!result) return nullptr;
	for (auto &item: services) {
		PyObject *value = Py_BuildValue("(ii)", item.second.state, item.second.service->locked());
		if (!value || PyDict_SetItemString(result, item.first.toString().c_str(), value) < 0) {
			Py_XDECREF(value); Py_DECREF(result); return nullptr;
		}
		Py_DECREF(value);
	}
	return result;
}

void eFCCServiceManager::printFCCServices() {
	for (auto &item: services)
		eDebug("[FCC] %s stare %d acordat %d", item.first.toString().c_str(), item.second.state, item.second.service->locked());
}

eDVBServiceFCC::eDVBServiceFCC(const eServiceReference &ref, eDVBService *service):
	eDVBServicePlay(ref, service), session(driver()) {}

eDVBServiceFCC::~eDVBServiceFCC() { session.reset(); }

RESULT eDVBServiceFCC::start() {
	ePtr<eDVBServiceFCC> keep(this);
	if (stopped) return -1;
	if (!started) {
		started = true;
		if (!background && !m_hds_video_target)
			eFCCServiceManager::getInstance()->track(m_reference, this);
		return eDVBServicePlay::start();
	}
	/* The PMT and tuner belong to this same instance. Only start its decoder. */
	if (!background) {
		m_soft_cw_after_ms = hdsjurnal::monotonMs();
		m_hds_zap.pornire((const eServiceReferenceDVB &)m_reference, true);
		m_hds_zap.eveniment(eDVBServicePMTHandler::eventTuned, getFrontendInfo(iDVBFrontend_ENUMS::frontendNumber));
		std::string value;
		bool citita = ePythonConfigQuery::getConfigValue("config.plugins.hdsnavigator.hbbtv", value) == 0;
		bool hbbtv = hdshbbtvpermis::citesteAit(citita, value,
			(citita && !value.empty()) ? std::string() : hdshbbtvpermis::citesteSettings(), getenv("HDS_MOD_SIGUR"));
		m_service_handler.setAITReading(hbbtv);
		m_service_handler.refreshAITReading();
		ePtr<iDVBDemux> demux;
		if (!m_service_handler.getDataDemux(demux) && demux) {
			const eServiceReferenceDVB &ref = (const eServiceReferenceDVB &)m_reference;
			int sid = ref.getParentServiceID().get();
			if (!sid) sid = ref.getServiceID().get();
			if (ref.getParentTransportStreamID().get() && ref.getParentTransportStreamID() != ref.getTransportStreamID())
				m_event_handler.startOther(demux, sid);
			else m_event_handler.start(demux, sid);
		}
		m_event(this, evStart);
		if (stopped) return -1;
		softCsaProgram();
		updateDecoder();
		if (stopped) return -1;
		m_event(this, evTunedIn);
		if (stopped) return -1;
		m_event(this, evUpdatedInfo);
		if (stopped) return -1;
		m_event(this, evNewProgramInfo);
	}
	return 0;
}

RESULT eDVBServiceFCC::setTarget(int target) {
	int r = eDVBServicePlay::setTarget(target);
	if (!r && target) {
		eFCCServiceManager::getInstance()->released(this);
		normalDecoder();
	}
	return r;
}

RESULT eDVBServiceFCC::stop() {
	ePtr<eDVBServiceFCC> keep(this);
	if (stopped) return 0;
	stopped = true;
	eFCCServiceManager::getInstance()->released(this);
	session.reset();
	return eDVBServicePlay::stop();
}

void eDVBServiceFCC::normalDecoder() {
	/* The FCC video object closes its descriptor without VIDEO_STOP. */
	if (fccVideo) { softCsaReleaseDecoder(); fccVideo = false; }
	session.reset();
}

void eDVBServiceFCC::disableFCC() {
	normalDecoder();
	if (!background && started && !stopped) eDVBServicePlay::updateDecoder();
}

void eDVBServiceFCC::serviceEvent(int event) {
	ePtr<eDVBServiceFCC> keep(this);
	if (stopped) return;
	if (!background) { eDVBServicePlay::serviceEvent(event); return; }
	m_tune_state = event;
	if (event == eDVBServicePMTHandler::eventNewProgramInfo)
		updateDecoder();
	else if (event == eDVBServicePMTHandler::eventNoResources || event == eDVBServicePMTHandler::eventNoPAT ||
		event == eDVBServicePMTHandler::eventNoPATEntry || event == eDVBServicePMTHandler::eventNoPMT ||
		event == eDVBServicePMTHandler::eventTuneFailed || event == eDVBServicePMTHandler::eventMisconfiguration) {
		failed = true; session.reset(); m_event(this, evTuneFailed);
	}
}

void eDVBServiceFCC::updateDecoder(bool seekable) {
	ePtr<eDVBServiceFCC> keep(this);
	if (stopped) return;
	if (m_hds_video_target || m_timeshift_active || m_soft_active || failed || !eFCCServiceManager::getInstance()->isEnable()) {
		normalDecoder();
		if (!background) eDVBServicePlay::updateDecoder(seekable);
		return;
	}
	/* A normal video decoder must close BEFORE FCC starts displaying. Its
	 * destructor sends VIDEO_STOP. The shared reset also restores subtitle
	 * selection when the next decoder is created. */
	if (m_decoder && !fccVideo) softCsaReleaseDecoder();
	eDVBServicePMTHandler::program program;
	if (m_service_handler.getProgramInfo(program)) return;
	eUsePtr<iDVBChannel> channel;
	ePtr<iDVBFrontend> frontend;
	int frontendId = -1;
	if (!m_service_handler.getChannel(channel) && channel && !channel->getFrontend(frontend) && frontend)
		frontendId = static_cast<eDVBFrontend *>(frontend.operator->())->getDVBID();
	bool wasReady = session.ready();
	if (program.videoStreams.empty() || session.configure(frontendId,
		program.videoStreams.front().pid, program.videoStreams.front().type, program.pcrPid)) {
		eDebug("[FCC] pregatire refuzata, redare DVB obisnuita pentru canalul afisat");
		failed = true; normalDecoder();
		if (!background) eDVBServicePlay::updateDecoder(seekable);
		m_event(this, evFccFailed);
		return;
	}
	if (background) {
		if (!wasReady) m_event(this, evTunedIn);
		return;
	}
	if (session.show()) {
		failed = true; normalDecoder(); eDVBServicePlay::updateDecoder(seekable);
		m_event(this, evFccFailed);
		return;
	}
	/* Allocate the primary decoder only after promotion. Audio/PCR/subtitles use
	 * the original DVB implementation; video is supplied by the FCC driver. */
	eDVBServicePlay::updateDecoder(seekable);
}

void eDVBServiceFCC::decoderCreated() {
	fccVideo = session.showing();
	m_decoder->setFCCVideo(fccVideo);
}

void eDVBServiceFCC::acquireDecodeDemux(eDVBServicePMTHandler &handler) {
	if (handler.getFCCDecodeDemux(m_decode_demux)) {
		eFCCServiceManager::getInstance()->cleanupFCCService();
		if (handler.getFCCDecodeDemux(m_decode_demux))
			eDebug("[FCC] demuxul decodorului nu poate fi alocat");
	}
}
