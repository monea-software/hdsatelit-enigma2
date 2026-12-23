/* Modificat de moneasoftware.com si hdsatelit.com, 2026 */
#ifndef __lib_components_scan_h
#define __lib_components_scan_h

#include <lib/base/object.h>
#include <lib/dvb/idvb.h>

class eDVBScan;

class eComponentScan: public sigc::trackable, public iObject
{
	DECLARE_REF(eComponentScan);
#ifndef SWIG
	void scanEvent(int event);
	ePtr<eConnection> m_scan_event_connection;
	ePtr<eDVBScan> m_scan;
	
	int m_done, m_failed;
	bool m_defer = false, m_saved = false;
	int m_flags = 0;
	void clearNewFlags();
	eSmartPtrList<iDVBFrontendParameters> m_initial;
#endif
public:
	eComponentScan();
	~eComponentScan();
	
	PSignal0<void> statusChanged;
	PSignal0<void> newService;
	
		/* progress between 0 and 100 */
	int getProgress();
	
		/* get number of services */
	int getNumServices();
	
		/* true when done or error */
	int isDone();
	
		/* get last added service */
	void getLastServiceName(std::string &SWIG_OUTPUT);
	
	int getError();
	bool hdsFaraTuner();
	void hdsPauza(bool da);
	void deferResults(bool defer);
	int saveResults();

		/* HDSatelit: counters for the scan screen (time left, "12 of 89", final summary) */
		/* transponders finished (scanned + without signal) */
	int getTranspondersDone();
		/* finished + still to scan; grows when a NIT brings new transponders */
	int getTranspondersTotal();
		/* transponders without signal (tuning failed) */
	int getTranspondersUnavailable();
		/* DVB service type of the last added service, -1 when none */
	int getLastServiceType();
		/* services that were not in the channel list before this scan; -1 until the scan has finished */
	int getNewServices();
		/* every service read in this scan, old and new, and every transponder tried (lib/dvb/scan.h);
		   read only, empty lists before start */
	PyObject *getFoundServices();
		/* Keys of services marked scrambled by SDT or PMT, matching fields 0..4 of getFoundServices. */
	PyObject *getScrambledServiceKeys();
	PyObject *getScannedTransponders();
		/* every network whose NIT the scan read (network id and name, announced transponders, logical channel
		   numbers; lib/dvb/scan.h), read only, empty list before start */
	PyObject *getNetworks();

	void clear();
	void addInitial(const eDVBFrontendParametersSatellite &p);
	void addInitial(const eDVBFrontendParametersCable &p);
	void addInitial(const eDVBFrontendParametersTerrestrial &p);
	void addInitial(const eDVBFrontendParametersATSC &p);
	
		/* please keep the flags in sync with lib/dvb/scan.h ! */
	enum { scanNetworkSearch=1, scanRemoveServices=4, scanDontRemoveFeeds=8, scanDontRemoveUnscanned=16, clearToScanOnFirstNIT = 32, scanOnlyFree = 64,
		/* HDSatelit: NIT citit numai pentru informatie (cablu pe o frecventa), lib/dvb/scan.h */
		hdsNitInformativ = 128 };

	int start(int feid, int flags=0 );
		/* RPT2212A: networkid is the third value given by extensions written for the other images (Abertis 1.5-1.6: start(feid, flags, 0));
		   without it their scan ended with a TypeError. This scan reads every network, as with 0. A function of its own, so the one
		   above keeps its symbol for compiled extensions. */
	int start(int feid, int flags, int networkid);
	SWIG_VOID(RESULT) getFrontend(ePtr<iDVBFrontend> &SWIG_OUTPUT);
	SWIG_VOID(RESULT) getCurrentTransponder(ePtr<iDVBFrontendParameters> &SWIG_OUTPUT);
};

#endif
