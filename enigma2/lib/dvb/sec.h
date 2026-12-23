/* Modified by moneasoftware.com and hdsatelit.com, 2026 */
#ifndef __dvb_sec_h
#define __dvb_sec_h

#include <lib/dvb/idvb.h>
#include <list>

#ifndef SWIG
class eDVBFrontend;

class eSecCommand
{
public:
	enum { modeStatic, modeDynamic };
	enum {
		NONE, SLEEP, SET_VOLTAGE, SET_TONE, GOTO,
		SEND_DISEQC, SEND_TONEBURST, SET_FRONTEND,
		SET_TIMEOUT, IF_TIMEOUT_GOTO, 
		IF_VOLTAGE_GOTO, IF_NOT_VOLTAGE_GOTO,
		SET_POWER_LIMITING_MODE,
		SET_ROTOR_DISEQC_RETRYS, IF_NO_MORE_ROTOR_DISEQC_RETRYS_GOTO,
		MEASURE_IDLE_INPUTPOWER, MEASURE_RUNNING_INPUTPOWER,
		IF_MEASURE_IDLE_WAS_NOT_OK_GOTO, IF_INPUTPOWER_DELTA_GOTO,
		UPDATE_CURRENT_ROTORPARAMS, INVALIDATE_CURRENT_ROTORPARMS,
		UPDATE_CURRENT_SWITCHPARMS, INVALIDATE_CURRENT_SWITCHPARMS,
		IF_ROTORPOS_VALID_GOTO,
		IF_TUNER_LOCKED_GOTO,
		IF_TONE_GOTO, IF_NOT_TONE_GOTO,
		START_TUNE_TIMEOUT,
		SET_ROTOR_MOVING,
		SET_ROTOR_STOPPED,
		DELAYED_CLOSE_FRONTEND,
		/* HDSatelit (lib/dvb/hdsrotire.h): end of motor 18 V hold, before target voltage;
		   changes nothing on the wire, motor trace only */
		HDS_ROTIRE_GATA,
		/* HDSatelit (lib/dvb/hdsrotire.h): target signal test before motor command (val: started, locked,
		   no signal); changes nothing on the wire, motor trace only */
		HDS_PROBA_SEMNAL,
		/* UNR1: remaining wait from physical power startup. */
		HDS_UNICABLE_PORNIRE,
		/* ZGM1 (lib/dvb/hdsrotire.h): in the signal loop after motor command, retuning when the tuner saw
		   nothing of consecutive read values (tuners that scan only once, like hi3716 on ZGEMMA H8.2H Plus) */
		HDS_REACORDARE_ROTOR,
		HDS_SWITCH_POWER_WAIT
	};
	int cmd;
	struct rotor
	{
		union {
			int deltaA;   // difference in mA between running and stopped rotor
			int lastSignal;
		};
		int okcount;  // counter
		int steps;    // goto steps
		int direction;
	};
	struct pair
	{
		union
		{
			int voltage;
			int tone;
			int val;
		};
		int steps;
	};
	union
	{
		int val;
		int steps;
		int timeout;
		int voltage;
		int tone;
		int toneburst;
		int msec;
		int mode;
		rotor measure;
		eDVBDiseqcCommand diseqc;
		pair compare;
	};
	eSecCommand( int cmd )
		:cmd(cmd)
	{}
	eSecCommand( int cmd, int val )
		:cmd(cmd), val(val)
	{}
	eSecCommand( int cmd, eDVBDiseqcCommand diseqc )
		:cmd(cmd), diseqc(diseqc)
	{}
	eSecCommand( int cmd, rotor measure )
		:cmd(cmd), measure(measure)
	{}
	eSecCommand( int cmd, pair compare )
		:cmd(cmd), compare(compare)
	{}
	eSecCommand()
		:cmd(NONE)
	{}
};

class eSecCommandList
{
	typedef std::list<eSecCommand> List;
	List secSequence;
public:
	typedef List::iterator iterator;
private:
	iterator cur;
public:
	// Only an accepted 6B/6E frame can survive replacement of this tune.
	bool rotorSent = false;
	eSecCommandList()
		:cur(secSequence.end())
	{
	}
	void push_front(const eSecCommand &cmd)
	{
		secSequence.push_front(cmd);
	}
	void push_back(const eSecCommand &cmd)
	{
		secSequence.push_back(cmd);
	}
	void push_back(eSecCommandList &list)
	{
		secSequence.insert(end(), list.begin(), list.end());
	}
	void clear()
	{
		rotorSent = false;
		secSequence.clear();
		cur=secSequence.end();
	}
	inline iterator &current()
	{
		return cur;
	}
	inline iterator begin()
	{
		return secSequence.begin();
	}
	inline iterator end()
	{
		return secSequence.end();
	}
	int size() const
	{
		return secSequence.size();
	}
	operator bool() const
	{
		return secSequence.size();
	}
	eSecCommandList &operator=(const eSecCommandList &lst)
	{
		rotorSent = lst.rotorSent;
		secSequence = lst.secSequence;
		cur = begin();
		return *this;
	}
};
#endif

class eDVBSatelliteDiseqcParameters
{
#ifdef SWIG
	eDVBSatelliteDiseqcParameters();
	~eDVBSatelliteDiseqcParameters();
#endif
public:
	enum { AA=0, AB=1, BA=2, BB=3, SENDNO=4 /* and 0xF0 .. 0xFF*/  };	// DiSEqC Parameter
	enum t_diseqc_mode { NONE=0, V1_0=1, V1_1=2, V1_2=3, SMATV=4 };	// DiSEqC Mode
	enum t_toneburst_param { NO=0, A=1, B=2 };
#ifndef SWIG
	__u8 m_committed_cmd;
	t_diseqc_mode m_diseqc_mode;
	t_toneburst_param m_toneburst_param;

	__u8 m_repeats;	// for cascaded switches
	bool m_use_fast;	// send no DiSEqC on H/V or Lo/Hi change
	bool m_seq_repeat;	// send the complete DiSEqC Sequence twice...
	__u8 m_command_order;
	/* 	diseqc 1.0)
			0) commited, toneburst
			1) toneburst, committed
		diseqc > 1.0)
			2) committed, uncommitted, toneburst
			3) toneburst, committed, uncommitted
			4) uncommitted, committed, toneburst
			5) toneburst, uncommitted, committed */
	__u8 m_uncommitted_cmd;	// state of the 4 uncommitted switches..
#endif
};

class eDVBSatelliteSwitchParameters
{
#ifdef SWIG
	eDVBSatelliteSwitchParameters();
	~eDVBSatelliteSwitchParameters();
#endif
public:
	enum t_22khz_signal {	HILO=0, ON=1, OFF=2	}; // 22 Khz
	enum t_voltage_mode	{	HV=0, _14V=1, _18V=2, _0V=3, HV_13=4 }; // 14/18 V
#ifndef SWIG
	t_voltage_mode m_voltage_mode;
	t_22khz_signal m_22khz_signal;
	__u8 m_rotorPosNum; // 0 is disable.. then use gotoxx
#endif
};

class eDVBSatelliteRotorParameters
{
#ifdef SWIG
	eDVBSatelliteRotorParameters();
	~eDVBSatelliteRotorParameters();
#endif
public:
	enum { NORTH, SOUTH, EAST, WEST };
	enum { FAST, SLOW };
#ifndef SWIG
	eDVBSatelliteRotorParameters() { setDefaultOptions(); }

	struct eDVBSatelliteRotorInputpowerParameters
	{
		bool m_use;	// can we use rotor inputpower to detect rotor running state ?
		__u8 m_delta;	// delta between running and stopped rotor
		unsigned int m_turning_speed; // SLOW, FAST, or fast turning epoch
	};
	eDVBSatelliteRotorInputpowerParameters m_inputpower_parameters;

	struct eDVBSatelliteRotorGotoxxParameters
	{
		__u8 m_lo_direction;	// EAST, WEST
		__u8 m_la_direction;	// NORT, SOUTH
		double m_longitude;	// longitude for gotoXX? function
		double m_latitude;	// latitude for gotoXX? function
	};
	eDVBSatelliteRotorGotoxxParameters m_gotoxx_parameters;

	void setDefaultOptions() // set default rotor options
	{
		m_inputpower_parameters.m_turning_speed = FAST; // fast turning
		m_inputpower_parameters.m_use = true;
		m_inputpower_parameters.m_delta = 60;
		m_gotoxx_parameters.m_lo_direction = EAST;
		m_gotoxx_parameters.m_la_direction = NORTH;
		m_gotoxx_parameters.m_longitude = 0.0;
		m_gotoxx_parameters.m_latitude = 0.0;
	}
#endif
};

class eDVBSatelliteLNBParameters
{
#ifdef SWIG
	eDVBSatelliteLNBParameters();
	~eDVBSatelliteLNBParameters();
#endif
public:
	enum t_12V_relais_state { OFF=0, ON };
#ifndef SWIG
	t_12V_relais_state m_12V_relais_state;	// 12V relais output on/off

	int m_slot_mask; // useable by slot ( 1 | 2 | 4...)

	unsigned int m_lof_hi,	// for 2 band universal lnb 10600 Mhz (high band offset frequency)
				m_lof_lo,	// for 2 band universal lnb  9750 Mhz (low band offset frequency)
				m_lof_threshold;	// for 2 band universal lnb 11750 Mhz (band switch frequency)

	bool m_increased_voltage; // use increased voltage ( 14/18V )
	int m_lof_by_polarisation; // 0 band, 1 H/V, 2 H/L and V/R
	int hdsLof(unsigned int frequency, int polarisation) const
	{
		if (m_lof_by_polarisation)
		{
			if (polarisation < 0 || polarisation > (m_lof_by_polarisation == 2 ? 3 : 1))
				return -1;
			return (polarisation & 1) ? m_lof_lo : m_lof_hi;
		}
		return frequency > m_lof_threshold ? m_lof_hi : m_lof_lo;
	}

	std::map<int, eDVBSatelliteSwitchParameters> m_satellites;
	eDVBSatelliteDiseqcParameters m_diseqc_parameters;
	eDVBSatelliteRotorParameters m_rotor_parameters;

	int m_prio; // to override automatic tuner management ... -1 is Auto
#endif
public:
#define guard_offset_min -8000
#define guard_offset_max 8000
#define guard_offset_step 8000
#define MAX_SATCR 32
#define MAX_LNBNUM 32

	int SatCR_positions;
	int SatCR_idx;
	int SatCR_format;
	int SatCR_pin;
	int SatCR_position;
	unsigned int SatCRvco;
	unsigned int UnicableTuningWord;
	unsigned int UnicableConfigWord;
	int old_frequency;
	int old_polarisation;
	int old_orbital_position;
	int guard_offset_old;
	int guard_offset;
	int LNBNum;
};

class eDVBRegisteredFrontend;
#ifndef SWIG
namespace hdsurma { struct Acordare; }
#endif

/* HDSatelit: m_rotorMoving is a bitmask in an int, so that is how many slots we can track */
#define HDS_MAX_ROTOR_SLOTS 32

class eDVBSatelliteEquipmentControl: public iDVBSatelliteEquipmentControl
{
	DECLARE_REF(eDVBSatelliteEquipmentControl);
public:
	enum {
		DELAY_AFTER_CONT_TONE_DISABLE_BEFORE_DISEQC=0,  // delay after continuous tone disable before diseqc command
		DELAY_AFTER_FINAL_CONT_TONE_CHANGE, // delay after continuous tone change before tune
		DELAY_AFTER_FINAL_VOLTAGE_CHANGE, // delay after voltage change at end of complete sequence
		DELAY_BETWEEN_DISEQC_REPEATS, // delay between repeated diseqc commands
		DELAY_AFTER_LAST_DISEQC_CMD, // delay after last diseqc command
		DELAY_AFTER_TONEBURST, // delay after toneburst
		DELAY_AFTER_ENABLE_VOLTAGE_BEFORE_SWITCH_CMDS, // delay after enable voltage before transmit toneburst/diseqc
		DELAY_BETWEEN_SWITCH_AND_MOTOR_CMD, // delay after transmit toneburst / diseqc and before transmit motor command
		DELAY_AFTER_VOLTAGE_CHANGE_BEFORE_MEASURE_IDLE_INPUTPOWER, // delay after voltage change before measure idle input power
		DELAY_AFTER_ENABLE_VOLTAGE_BEFORE_MOTOR_CMD, // delay after enable voltage before transmit motor command
		DELAY_AFTER_MOTOR_STOP_CMD, // delay after transmit motor stop
		DELAY_AFTER_VOLTAGE_CHANGE_BEFORE_MOTOR_CMD, // delay after voltage change before transmit motor command
		DELAY_BEFORE_SEQUENCE_REPEAT, // delay before the complete sequence is repeated (when enabled)
		MOTOR_COMMAND_RETRIES, // max transmit tries of rotor command when the rotor dont start turning (with power measurement)
		MOTOR_RUNNING_TIMEOUT, // max motor running time before timeout
		DELAY_AFTER_VOLTAGE_CHANGE_BEFORE_SWITCH_CMDS, // delay after change voltage before transmit toneburst/diseqc
		DELAY_AFTER_DISEQC_RESET_CMD,
		DELAY_AFTER_DISEQC_PERIPHERIAL_POWERON_CMD,
		MAX_PARAMS
	};
private:
#ifndef SWIG
	static eDVBSatelliteEquipmentControl *instance;
	eDVBSatelliteLNBParameters m_lnbs[144]; // i think its enough
	int m_lnbidx; // current index for set parameters
	std::map<int, eDVBSatelliteSwitchParameters>::iterator m_curSat;
	eSmartPtrList<eDVBRegisteredFrontend> &m_avail_frontends, &m_avail_simulate_frontends;
	int m_rotorMoving;
	int m_not_linked_slot_mask;
	bool m_canMeasureInputPower;
	bool hdsMultipleRotors(int slot_mask) const;
	/* HDSatelit: what the motor knows about current movement, so TV screen and web
	   interface show true figures (from where, to where, elapsed time), not a blind animation.
	   Completed in prepare(), where curRotorPos / orbital_position / RotorCmd / mrt are known; clock
	   starts only when frontend actually issues SET_ROTOR_MOVING. */
	struct hdsRotorMove
	{
		int valid;
		int root, lnb; // Physical route of the automatic movement.
		bool measured;
		int from_orbital;   /* tenths of a degree, -1 = unknown (after startup, until first confirmation) */
		int to_orbital;     /* tenths of a degree */
		int rotor_cmd;      /* 16-bit gotoxx value, or stored position number */
		int uses_gotoxx;    /* 1 = command 6E (angle), 0 = command 6B (stored position) */
		int seconds;        /* maximum time calculated by sec.cpp (mrt) */
		long long start_ms; /* 0 = has not started yet */
		long long stop_ms;  /* 0 = has not stopped yet */
		int arrived;        /* 0 = stopped otherwise, 1 = SET_ROTOR_STOPPED without signal, 2 = after signal */
		int tinere_ms;      /* how long 18 V is held after command (target on 13 V), 0 = none */
		int rotire;         /* 0 = none, 1 = 18 V hold in progress, 2 = finished */
	};
	hdsRotorMove m_hds_rotor[HDS_MAX_ROTOR_SLOTS];
	static long long hdsNowMs();
#endif
#ifdef SWIG
	eDVBSatelliteEquipmentControl();
	~eDVBSatelliteEquipmentControl();
#endif
	static int m_params[MAX_PARAMS];
public:
#ifndef SWIG
	eDVBSatelliteEquipmentControl(eSmartPtrList<eDVBRegisteredFrontend> &avail_frontends, eSmartPtrList<eDVBRegisteredFrontend> &avail_simulate_frontends);
	RESULT prepare(iDVBFrontend &frontend, FRONTENDPARAMETERS &parm, const eDVBFrontendParametersSatellite &sat, int frontend_id, unsigned int tunetimeout);
	bool hdsMayMove(const eDVBFrontendParametersSatellite &sat, eDVBFrontend *fe, int slot_mask);
	void prepareTurnOffSatCR(iDVBFrontend &frontend, int satcr); // used for unicable
	int canTune(const eDVBFrontendParametersSatellite &feparm, iDVBFrontend *, int frontend_id, int *highest_score_lnb=0);
	bool currentLNBValid() { return m_lnbidx > -1 && m_lnbidx < (int)(sizeof(m_lnbs) / sizeof(eDVBSatelliteLNBParameters)); }
	// Use the LNB selected for this tune, including the FBC root and shared route.
	bool hdsSatelitCuMotor(const eDVBFrontendParametersSatellite &sat, iDVBFrontend *fe, int slot_mask);
#endif
	static eDVBSatelliteEquipmentControl *getInstance() { return instance; }
	static void setParam(int param, int value);
	RESULT clear();
/* LNB Specific Parameters */
	RESULT addLNB();
	RESULT setLNBSlotMask(int slotmask);
	RESULT setLNBLOFL(int lofl);
	RESULT setLNBLOFH(int lofh);
	RESULT setLNBThreshold(int threshold);
	RESULT setLNBLofByPolarisation(bool enabled);
	RESULT setLNBLofByPolarisationMode(int mode);
	RESULT setLNBIncreasedVoltage(bool onoff);
	RESULT setLNBPrio(int prio);
	RESULT setLNBNum(int LNBNum);
/* DiSEqC Specific Parameters */
	RESULT setDiSEqCMode(int diseqcmode);
	RESULT setToneburst(int toneburst);
	RESULT setRepeats(int repeats);
	RESULT setCommittedCommand(int command);
	RESULT setUncommittedCommand(int command);
	RESULT setCommandOrder(int order);
	RESULT setFastDiSEqC(bool onoff);
	RESULT setSeqRepeat(bool onoff); // send the complete switch sequence twice (without rotor command)
/* Rotor Specific Parameters */
	RESULT setLongitude(float longitude);
	RESULT setLatitude(float latitude);
	RESULT setLoDirection(int direction);
	RESULT setLaDirection(int direction);
	RESULT setUseInputpower(bool onoff);
	RESULT setInputpowerDelta(int delta);  // delta between running and stopped rotor
	RESULT setRotorTurningSpeed(int speed);  // set turning speed..
/* Unicable Specific Parameters */
	RESULT setLNBSatCR(int SatCR_idx);
	RESULT setLNBSatCRvco(int SatCRvco);
	RESULT setLNBSatCRpositions(int SatCR_positions);
	/* format: 0 = EN50494, 1 = EN50607; PIN: -1 = off, 0..255 = active. */
	RESULT setLNBSatCRformat(int format);
	RESULT setLNBSatCRpin(int pin);
	/* Position 0 preserves automatic mapping by LNB number. */
	RESULT setLNBSatCRposition(int position);
	RESULT getLNBSatCR();
	RESULT getLNBSatCRvco();
	RESULT getLNBSatCRpositions();
	RESULT getLNBSatCRformat();
	RESULT getLNBSatCRpin();
	RESULT getLNBSatCRposition();
/* Satellite Specific Parameters */
	RESULT addSatellite(int orbital_position);
	RESULT setVoltageMode(int mode);
	RESULT setToneMode(int mode);
	RESULT setRotorPosNum(int rotor_pos_num);
/* Tuner Specific Parameters */
	RESULT setTunerLinked(int from, int to);
	RESULT setTunerDepends(int from, int to);
	void setSlotNotLinked(int tuner_no);
	/* HDSatelit: is position (tenths of a degree) set on any LNB? (FastScan skips unset satellites) */
	bool isOrbitalPositionConfigured(int orbital_position);
	/* VSZ1412A: does any LNB have at least one satellite? (without any, tuner configuration is completely missing) */
	bool hdsVreunSatelitSetat();

	void setRotorMoving(int, bool); // called from the frontend's
	bool isRotorMoving();
	bool canMeasureInputPower() { return m_canMeasureInputPower; }
/* HDSatelit: motor movement status, read from Python (TV screen and web route). All return
   simple numbers to pass through SWIG without any new structure.
   hdsNoteRotorMovement is called from prepare(); it is public also for emulator tests, which have no motor. */
	void hdsNoteRotorMovement(int slot, int from_orbital, int to_orbital, int rotor_cmd, int uses_gotoxx, int seconds);
	int hdsRotorMovingSlot();            /* first slot moving now, -1 if none */
	int hdsRotorInfoValid(int slot);     /* 1 if we know something about the slot's last movement */
	int hdsRotorFromOrbital(int slot);   /* tenths of a degree, -1 unknown */
	int hdsRotorToOrbital(int slot);     /* tenths of a degree, -1 unknown */
	int hdsRotorCmd(int slot);           /* value of sent command, -1 unknown */
	int hdsRotorUsesGotoxx(int slot);    /* 1 = 6E (angle), 0 = 6B (saved position) */
	int hdsRotorSeconds(int slot);       /* maximum time calculated by sec.cpp, in seconds */
	int hdsRotorElapsedMs(int slot);     /* since when it is moving, -1 if not started */
	int hdsRotorStoppedMs(int slot);     /* since when it stopped, -1 if still moving or not started */
/* HDSatelit: a stop is not always an arrival. setRotorMoving(slot, false) also comes
   from closeFrontend (standby), from tune() (zap during movement), and from Python shutdown, and at max time the
   sequence also gives SET_ROTOR_STOPPED, without signal. For motor speed to be learned only from true arrivals,
   SET_ROTOR_STOPPED from frontend.cpp passes through here (stop plus flag); it is public also for emulator tests. */
	void hdsNoteRotorArrived(int slot, int locked); /* stops movement and logs it as an arrival (locked: 1 = with signal) */
	int hdsRotorArrived(int slot);       /* 0 = stopped otherwise or still moving, 1 = arrival without signal, 2 = with signal */
/* HDSatelit: motor position held by core, i.e., ROTOR_POS and ROTOR_CMD on the tuner
   chain root of the slot (same path as in prepare()). getData/setData do not pass through SWIG, so this is the only way
   they reach Python.
   - forgetting: after each manual move from "Antenna setup" (step, move, go to position N), otherwise sec.cpp:735 no
     longer sends command on next tune to the same satellite and antenna stays where user left it;
   - reading and playback: confirmed position is remembered between startups (Components/HdsMotorPozitie.py), so the first
     tune after startup does not send a motor command when antenna is already there.
   Written also on simulated frontends, so the allocation check (canTune) works with the same position. */
	int hdsForgetRotorPosition(int slot);                              /* 1 if slot exists, otherwise 0 */
	int hdsKnownRotorPosition(int slot);                               /* ROTOR_POS in tenths of a degree, -1 unknown */
	int hdsKnownRotorCmd(int slot);                                    /* ROTOR_CMD, -1 unknown */
	int hdsRestoreRotorPosition(int slot, int orbital, int rotor_cmd); /* 1 if slot exists, otherwise 0 */
/* HDSatelit (motor trace, lib/dvb/hdsurmamotor.h): announced request from Python before anything that can move the
   antenna (motor web page, screens); enters trace rows while valid (ttl_ms, at most 10 minutes). Trace is in
   /home/root/logs/hds-motor.log (and .1). */
	void hdsMotorCerere(const char *text, int ttl_ms);
/* HDSatelit: motor tuner stays without signal on the satellite the kernel
   thinks the antenna is already on, so tuning sends nothing to the motor (goto_omis). When,
   it decides Components/HdsMotorPozitie.py; here only: assumed position is looked at and the used tuner tunes
   again on its last tuning (same sequence: two stops, then command to the same satellite), without stopping
   the program or recording holding the channel. 1 = started, 0 = tuner not used, -1 = unknown slot, -2 = last
   tuning not on `orbital` or tuner is closed (position remains), -3 = tuning error.
   hdsMotorReaducere: previous "restore" row (phase, attempt, satellite, times in ms, -1 = unknown). */
	int hdsReaduceAntena(int slot, int orbital);
	int hdsMotorPasViu(int slot, bool east, int steps);
	void hdsMotorReaducere(int slot, const char *faza, int incercare, int orbital, int fara_semnal_ms, int dupa_ms,
		int mers_ms, int urmatoarea_s, int cod);
/* HDSatelit (lib/dvb/hdsrotire.h): on tuners that do not measure motor current, motor rotates at
   18 V; towards a 13 V target, 18 V is held for the duration of the estimated move. Move time model
   (Components/HdsMotorViteza.py) and visible arc margins (Components/HdsMotorPlafon.py) are set by
   Python: hdsSetRotorModel: speeds in thousandths of a motor degree per second; hdsSetRotorArc: motor
   angles at arc margins, tenths of a degree, east positive (west >= east = unknown). hdsRotorTinereMs: slot's
   last move hold, 0 = none (an arrival held by 18 V does not tell motor speed). hdsRotireLa18V: 1 if slot motor
   rotates at 18 V (and manual commands must also start it at 18 V), 0 otherwise. */
	void hdsSetRotorModel(int slot, int viteza_est_mgrade, int viteza_vest_mgrade);
	void hdsSetRotorArc(int slot, int vest_zecimi, int est_zecimi);
	int hdsRotorTinereMs(int slot);
	int hdsRotireLa18V(int slot);
/* HDSatelit (lib/dvb/hdsrotire.h): motor satellite transponders, for signal probe guard before command (twin
   on another satellite). hdsSetRotorTransponders: "orbital polarization frecventa_khz rate;..." (empty = unknown:
   no probe); hdsRotorTransponders: how many are set on slot, -1 = not set. */
	void hdsSetRotorTransponders(int slot, const char *lista);
	int hdsRotorTransponders(int slot);
#ifndef SWIG
	/* called by frontend.cpp at HDS_ROTIRE_GATA: motor movement finished */
	void hdsRotireGata(int slot, const hdsurma::Acordare *acordare);
#endif
#ifndef SWIG
	/* called by frontend.cpp at HDS_PROBA_SEMNAL (phase = hdsrotire::PROBA_*): motor movement finished */
	void hdsProbaSemnal(int slot, int faza, const hdsurma::Acordare *acordare);
#endif
};

#endif
