/* Modified by moneasoftware.com and hdsatelit.com, 2026 */
#ifndef __dvb_frontend_h
#define __dvb_frontend_h

#include <lib/dvb/idvb.h>
#include <lib/base/hdscalculator.h>

class eDVBFrontendParameters: public iDVBFrontendParameters
{
	DECLARE_REF(eDVBFrontendParameters);
	union
	{
		eDVBFrontendParametersSatellite sat;
		eDVBFrontendParametersCable cable;
		eDVBFrontendParametersTerrestrial terrestrial;
		eDVBFrontendParametersATSC atsc;
	};
	int m_type;
	int m_flags;
public:
	eDVBFrontendParameters();
	~eDVBFrontendParameters()
	{
	}

	SWIG_VOID(RESULT) getSystem(int &SWIG_OUTPUT) const;
	SWIG_VOID(RESULT) getDVBS(eDVBFrontendParametersSatellite &SWIG_OUTPUT) const;
	SWIG_VOID(RESULT) getDVBC(eDVBFrontendParametersCable &SWIG_OUTPUT) const;
	SWIG_VOID(RESULT) getDVBT(eDVBFrontendParametersTerrestrial &SWIG_OUTPUT) const;
	SWIG_VOID(RESULT) getATSC(eDVBFrontendParametersATSC &SWIG_OUTPUT) const;

	RESULT setDVBS(const eDVBFrontendParametersSatellite &p, bool no_rotor_command_on_tune=false);
	RESULT setLnbProbe(int volts, bool tone)
	{
		if (m_type != iDVBFrontend::feSatellite || (volts != 13 && volts != 18))
			return -1;
		sat.lnbProbeVoltage = volts;
		sat.lnbProbeTone = tone;
		return 0;
	}
	RESULT setDVBC(const eDVBFrontendParametersCable &p);
	RESULT setDVBT(const eDVBFrontendParametersTerrestrial &p);
	RESULT setATSC(const eDVBFrontendParametersATSC &p);
	SWIG_VOID(RESULT) getFlags(unsigned int &SWIG_NAMED_OUTPUT(flags)) const { flags = m_flags; return 0; }
	RESULT setFlags(unsigned int flags) { m_flags = flags; return 0; }
#ifndef SWIG
	RESULT calculateDifference(const iDVBFrontendParameters *parm, int &, bool exact) const;

	RESULT getHash(unsigned long &) const;
	RESULT calcLockTimeout(unsigned int &) const;
#endif
};

/* HDSatelit: tuner status read counters (lib/dvb/hdscitirifrontend.h), from Python:
   enigma.getFrontendReadCounts() -> {"cereri", "din_memorie", "ioctl", "ioctl_direct", "erori", "us_ioctl",
   "ttl_ms", "ttl_lent_ms"}; unsigned 32-bit wrapping numbers (deltas are used) */
PyObject *getFrontendReadCounts();

/* Scope the initial live service request to the calling thread. Returns the previous value. */
bool hdsSetStartupTune(bool active);

#ifndef SWIG

#include <lib/dvb/sec.h>
#include <lib/dvb/hdsurmamotor.h>
#include <lib/dvb/hdsjurnaltuner.h>
#include <lib/dvb/hdscitirifrontend.h>
#include <lib/dvb/hdsstatdvb5.h>
#include <lib/dvb/hdsunicable.h>
class eSecCommandList;

class eDVBFrontend: public iDVBFrontend, public sigc::trackable
{
public:
	/* Monotonic timestamps, no extra driver reads. SEC includes motor confirmation. */
	struct TimpiZap
	{
		long long pornire_ms, sec_start_ms, sec_gata_ms, comanda_ms, lock_ms;
		TimpiZap(): pornire_ms(0), sec_start_ms(0), sec_gata_ms(0), comanda_ms(0), lock_ms(0) {}
	};
	enum {
		NEW_CSW,
		NEW_UCSW,
		NEW_TONEBURST,
		CSW,                  // state of the committed switch
		UCSW,                 // state of the uncommitted switch
		TONEBURST,            // current state of toneburst switch
		NEW_ROTOR_CMD,        // prev sent rotor cmd
		NEW_ROTOR_POS,        // new rotor position (not validated)
		ROTOR_CMD,            // completed rotor cmd (finalized)
		ROTOR_POS,            // current rotor position
		LINKED_PREV_PTR,      // prev double linked list (for linked FEs)
		LINKED_NEXT_PTR,      // next double linked list (for linked FEs)
		SATPOS_DEPENDS_PTR,   // pointer to FE with configured rotor (with twin/quattro lnb)
		FREQ_OFFSET,          // current frequency offset
		CUR_VOLTAGE,          // current voltage
		CUR_TONE,             // current continuous tone
		SATCR,                // current SatCR
		FREQ_INVERSAT,        // HDS (RPA0612A): 1 = LNB oscillator above frequency (C-band), FREQ_OFFSET is subtracted from IF
		NUM_DATA_ENTRIES
	};
	sigc::signal<void(iDVBFrontend*)> m_stateChanged;
private:
	DECLARE_REF(eDVBFrontend);
	bool m_simulate;
	bool m_enabled;
	int m_type;
	eDVBFrontend *m_simulate_fe; // only used to set frontend type in dvb.cpp
	int m_dvbid;
	int m_slotid;
	int m_fd;
	bool m_rotor_mode;
	/* HDS (RPA0612A): current tune belongs to driver blind scan (tune(parameters, true)) */
	bool m_blindscan;
	bool m_need_rotor_workaround;
	bool m_can_handle_dvbs2;
	int m_delsys_types; // one bit per iDVBFrontend type this tuner can switch to (DTV_ENUM_DELSYS)
	bool m_multistream; // FE_CAN_MULTISTREAM: stream filter (ISI) and PLS can be requested
	bool m_dvbt2;       // DTV_ENUM_DELSYS has SYS_DVBT2 (log only: DVB-T2 tune is attempted anyway)
	int m_dvb_api;      // DTV_API_VERSION read from frontend (major << 8 | minor), 0 = unread
	bool m_hds_s2x = false; // DTV_ENUM_DELSYS has DVB-S2X (hdsms::SISTEM_S2X)
	int m_hds_fbc_set;  // Driver-confirmed group, -1 without FBC
	int m_hds_tipuri_alese; // types selected in Python on a tuner without a mode file (lib/dvb/hdstipales.h), -1 unspecified
	char m_filename[128];
	char m_description[128];
#if HAVE_DVB_API_VERSION < 3
	int m_secfd;
	char m_sec_filename[128];
#endif
	FRONTENDPARAMETERS parm;
	union {
		eDVBFrontendParametersSatellite sat;
		eDVBFrontendParametersCable cab;
		eDVBFrontendParametersTerrestrial ter;
		eDVBFrontendParametersATSC atsc;
	} oparm;

	int m_state;
	ePtr<iDVBSatelliteEquipmentControl> m_sec;
	ePtr<eSocketNotifier> m_sn;
	int m_tuning;
	ePtr<eTimer> m_timeout, m_tuneTimer;
	ePtr<eTimer> m_hds_usb_recovery;
	bool m_hds_usb_removed = false;
	std::string m_hds_usb_identity;
	std::string m_hds_usb_primary, m_hds_usb_satellite;
	int m_hds_usb_primary_types = 0;
	int hdsSelectUsbInput(bool reopen);
	void hdsUsbRemoved();
	void hdsUsbRecover();

	eSecCommandList m_sec_sequence;

	long m_data[NUM_DATA_ENTRIES];

	int m_idleInputpower[2];  // 13V .. 18V
	int m_runningInputpower;

	int m_timeoutCount; // needed for timeout
	int m_retryCount; // diseqc retry for rotor
	bool m_hds_rotor_locked; // HDSatelit: IF_TUNER_LOCKED_GOTO found signal after motor movement
	/* Consecutive misses and provisional lock in the current rotor search window. */
	int m_hds_rotor_fara_blocare;
	bool m_hds_rotor_blocare_vazuta;
	/* HDSatelit (motor trace, lib/dvb/hdsurmamotor.h): last tuner tuning, requester, and sec.cpp
	   motor decision; carried along by sequence commands */
	hdsurma::Acordare m_hds_acordare;
	hdsjtuner::Stare m_hds_jurnal; // HDSatelit: tuner log (lib/dvb/hdsjurnaltuner.h)
	TimpiZap m_hds_timpi_zap;
	hdsunicable::Alimentare m_hds_alimentare;
	/* HDSatelit (0.7.4, cable zapping): what enigma2 set on the currently open tuner descriptor to avoid resending
	   on every tune: delivery system (SYS_DVBC_ANNEX_A, SYS_DVBT, SYS_DVBT2; -1 = unknown) and antenna power
	   disabled ("off" written to active_antenna_power). Checked on open, on close, and on driver reject. The
	   system cannot be changed by another process while the descriptor is open (dvb-core allows only one
	   writable descriptor per tuner and rejects FE_SET_PROPERTY on read-only ones); the antenna file is written
	   only by setVoltage in the image. */
	int m_hds_sistem_pus;
	bool m_hds_antena_oprita;
	/* HDSatelit: status read cache (lib/dvb/hdscitirifrontend.h): one read per value per second, shared across
	   all readers; direct = uncached (SEC loop, timeout()) */
	hdscitiri::Memorie m_hds_citiri;
	/* XBS8: source of quality and error counters when driver provides only DVBv5 statistics
	   (lib/dvb/hdsstatdvb5.h) */
	hdsstat::Stare m_hds_stat;
	hdscitiri::Asincron<hdsstat::Stare> m_hds_citiri_fundal;
	bool m_hds_mn88472;
	unsigned int hdsCitesteBrut(int fel, bool direct, int &err);
	int hdsCiteste(int type, bool direct);

	void feEvent(int);
	void timeout();
	void tuneLoop();  // called by m_tuneTimer
	int tuneLoopInt();
	void setFrontend(bool recvEvents=true);
	void hdsComandaTuner(bool recvEvents);
	/* HDSatelit (0.7.4, zap speed): non-waiting SEC sequence steps executed immediately from tune() (frontend.cpp) */
	void hdsSecPeLoc();
	void hdsRunStartupSwitch();
	/* HDSatelit (0.7.4, scan): during scan tuning (reason "scan") on satellite with 5 s timeout, status is read
	   after HDS_SCAN_VERIFICARE_MS without lock; if no signal and no carrier, tuning is timed out immediately (timeout())
	   instead of waiting 5 s (frontend.cpp, hdsScanVerifica) */
	enum { HDS_SCAN_VERIFICARE_MS = 3000 };
	bool m_hds_e_scanare;
	ePtr<eTimer> m_hds_scan_verificare;
	void hdsScanVerifica();
	// The scan timer is idle after lock. Reuse it for one satellite status check.
	unsigned m_hds_loss_event = 0, m_hds_loss_status = 0;
	hdsjurnal::Frana m_hds_loss_log{30000};
	bool hdsDeferLoss(unsigned event, unsigned status);
	void hdsVerifyFrontend();
	void hdsLostLock();
	/* HDSatelit (0.8.0): command rejected by driver (FE_SET_PROPERTY / FE_SET_FRONTEND) or lock far from
	   requested frequency (lib/dvb/hdsscanreguli.h): no locks are accepted until the next command (setFrontend), tuner
	   events are read and discarded, and tuning fails when the SEC sequence finishes its steps (m_timeout set to 0
	   ms). */
	bool m_hds_fara_prindere;
	void hdsComandaRefuzata();
	void hdsCadeLaSfarsitulSecventei();
	bool hdsPrindereDeparte();
	bool setSecSequencePos(int steps);
	RESULT switchDeliverySystem(int type, bool t2 = false);
	static int PriorityOrder;
public:
		/* devicename: device opened instead of /dev/dvb/adapter<adap>/frontend<fe> (vtuner bridge: board
		   virtual frontend tunes via real USB tuner, lib/dvb/hdsvtuner.cpp); NULL = default */
	eDVBFrontend(int adap, int fe, int &ok, bool simulate=false, eDVBFrontend *simulate_fe=NULL, const char *devicename=NULL);
	virtual ~eDVBFrontend();
#if HDS_CALCULATOR
	/* LNX3112A: the number over all the cards of the computer; the tuner on each card is frontend0 (eDVBAdapterLinux::scanDevices) */
	void setHdsNumar(int nr) { m_dvbid = m_slotid = nr; }
#endif

	int readInputpower();
	bool hdsSameFbcSet(const eDVBFrontend &other) const
	{
		return m_type == feSatellite && other.m_type == feSatellite
			&& m_hds_fbc_set >= 0 && m_hds_fbc_set == other.m_hds_fbc_set;
	}
	RESULT getFrontendType(int &type);
	RESULT tune(const iDVBFrontendParameters &where, bool blindscan = false);
	RESULT prepare_sat(const eDVBFrontendParametersSatellite &, unsigned int timeout);
	RESULT prepare_cable(const eDVBFrontendParametersCable &);
	RESULT prepare_terrestrial(const eDVBFrontendParametersTerrestrial &);
	RESULT prepare_atsc(const eDVBFrontendParametersATSC &);
	RESULT connectStateChange(const sigc::slot<void(iDVBFrontend*)> &stateChange, ePtr<eConnection> &connection);
	RESULT getState(int &state);
	RESULT setTone(int tone);
	RESULT setVoltage(int voltage);
	RESULT sendDiseqc(const eDVBDiseqcCommand &diseqc);
	/* HDSatelit (motor trace): send tied to the tuning that queued it (SEC sequence) or 0 (direct send) */
	RESULT hdsSendDiseqc(const eDVBDiseqcCommand &diseqc, const hdsurma::Acordare *acordare);
	hdsurma::Acordare &hdsAcordare() { return m_hds_acordare; }
	const TimpiZap &hdsTimpiZap() const { return m_hds_timpi_zap; }
	bool hdsComandaAcceptata() const { return !m_hds_fara_prindere; }
	int m_hds_reincercare_s = 0;
	bool m_hds_direct_retry = false;
	// Allow time for a motor move, but never carry a raw session over to an unrelated late tune.
	long long m_hds_raw_until = 0;
	void hdsRawReleased(long long now) { m_hds_raw_until = now + 120000; }
	bool hdsTakeRawRelease(long long now)
	{
		const bool recent = m_hds_raw_until > now;
		m_hds_raw_until = 0;
		return recent;
	}
	RESULT hdsReiaScanarea(const iDVBFrontendParameters &parametri);
	bool hdsPlsRootNativ(const eDVBFrontendParametersSatellite &sat) const;
	/* tuner that locks a 16/32APSK carrier only when the right modulation is requested (hdsms::apskCereS2x) */
	bool hdsApskCuS2x() const;
	/* HDSatelit (0.7.4, zap speed): false when /tmp/hds-zap-vechi exists; zapping then behaves as in 0.7.3 (SEC sequence strictly
	   timer-driven, PMT only after PAT). Used for before/after benchmarking on the same image; file is never created by the
	   image itself. */
	static bool hdsZapRapid();
	/* HDSatelit: retune current parameters using last successful satellite tuning (oparm.sat),
	   like kernel retune on signal loss; `motiv` enters motor trace. hdsPoateReacorda: tuner is open and its
	   last tuning matches `orbital`. hdsReacordeaza: 0 = tuned, -2 = cannot retune, otherwise tune() status code */
	bool hdsPoateReacorda(int orbital);
	int hdsReacordeaza(int orbital, const char *motiv);
	RESULT sendToneburst(int burst);
	RESULT setSEC(iDVBSatelliteEquipmentControl *sec);
	RESULT setSecSequence(eSecCommandList &list);
	int hdsMotorPasViu(bool east, int steps);
	RESULT getData(int num, long &data);
	RESULT setData(int num, long val);

	int readFrontendData(int type); // bitErrorRate, signalPower, signalQualitydB, signalQuality, locked, synced
	void getFrontendStatus(ePyObject dest);
	void getTransponderData(ePyObject dest, bool original);
	void getFrontendData(ePyObject dest);

	int isCompatibleWith(ePtr<iDVBFrontendParameters> &feparm);
	int getDVBID() { return m_dvbid; }
	int hdsFbcAutoMask = 0;
	int hdsFbcRootSlot = -1;
	void hdsFbcLeaseStop();
	int getSlotID() { return m_slotid; }
	bool setSlotInfo(ePyObject obj); // get a tuple (slotid, slotdescr)
	void setHdsTipuriAlese(int masca) { m_hds_tipuri_alese = masca < 0 ? -1 : masca; }
	static void setTypePriorityOrder(int val) { PriorityOrder = val; }
	static int getTypePriorityOrder() { return PriorityOrder; }

	void reopenFrontend();
	int openFrontend();
	int closeFrontend(bool force=false, bool no_delayed=false);
	const char *getDescription() const { return m_description; }
	bool is_simulate() const { return m_simulate; }
};

#endif // SWIG
#endif
