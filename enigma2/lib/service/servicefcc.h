/* Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 * DVB services prepared by the FCC driver and the API requested by plugins.
 */
#ifndef HDS_SERVICE_FCC_H
#define HDS_SERVICE_FCC_H
#include <lib/service/iservice.h>
#include <lib/python/connections.h>
#ifndef SWIG
#include <map>
#include <lib/service/servicedvb.h>
#include <lib/service/hdsfccdriver.h>
class eDVBServiceFCC;
#endif

class eFCCServiceManager
#ifndef SWIG
	: public sigc::trackable
#endif
{
#ifdef SWIG
	eFCCServiceManager();
	~eFCCServiceManager();
#else
	eFCCServiceManager();
	struct Entry {
		ePtr<eDVBServiceFCC> service;
		ePtr<eConnection> connection;
		int state = 0;
	};
	std::map<eServiceReference, Entry> services;
	bool enabled = false;
	void event(iPlayableService *service, int ev);
#endif
public:
	enum { fcc_state_preparing = 0, fcc_state_decoding = 1, fcc_state_failed = 2 };
	static eFCCServiceManager *getInstance();
	bool isAvailable() const;
	int getFCCDeviceCount() const;
	void setFCCEnable(int enable);
	bool isEnable() const;
	PSignal1<void, int> m_fcc_event;
	SWIG_VOID(RESULT) playFCCService(const eServiceReference &ref, ePtr<iPlayableService> &SWIG_OUTPUT);
	RESULT stopFCCService(const eServiceReference &ref);
	RESULT stopFCCService();
	RESULT cleanupFCCService();
	PyObject *getFCCServiceList();
	void printFCCServices();
#ifndef SWIG
	static bool checkAvailable(const eServiceReference &ref);
	bool takePrepared(const eServiceReference &ref, ePtr<iPlayableService> &out);
	void track(const eServiceReference &ref, eDVBServiceFCC *service);
	void released(eDVBServiceFCC *service);
#endif
};

#ifndef SWIG
class eDVBServiceFCC: public eDVBServicePlay {
	hdsfcc::Session session;
	bool background = false, started = false, stopped = false, failed = false, fccVideo = false;
	void normalDecoder();
protected:
	void serviceEvent(int event) override;
	void updateDecoder(bool sendSeekableStateChanged = false) override;
	void decoderCreated() override;
	void acquireDecodeDemux(eDVBServicePMTHandler &handler) override;
public:
	eDVBServiceFCC(const eServiceReference &ref, eDVBService *service);
	~eDVBServiceFCC() override;
	RESULT start() override;
	RESULT stop() override;
	RESULT setTarget(int target) override;
	void prepareInBackground() { background = true; m_is_primary = 0; }
	bool ready() const { return !stopped && !failed && session.ready(); }
	void promote() { background = false; m_is_primary = 1; }
	void disableFCC();
	int locked() { return getFrontendInfo(iDVBFrontend_ENUMS::locked) == 1; }
};
#endif
#endif
