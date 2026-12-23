/* Modified by moneasoftware.com and hdsatelit.com, 2026 */
#include <lib/dvb/dvb.h>
#include <lib/dvb/sec.h>
#include <lib/dvb/rotor_calc.h>
#include <lib/dvb/dvbtime.h>
#include <lib/dvb/hdsurmamotor.h>
#include <lib/dvb/hdsrotire.h>
#include <lib/dvb/hdsunicable.h>
#include <lib/dvb/hdsfrecventaif.h>
#include <lib/dvb/hdsmotorpozitie.h>

#include <set>
#include <errno.h>
#include <time.h>
#include <string.h>

#if HAVE_DVB_API_VERSION < 3
#define FREQUENCY Frequency
#else
#define FREQUENCY frequency
#endif
#include <lib/base/eerror.h>
#include <lib/base/hdsjurnal.h>

//#define SEC_DEBUG

#ifdef SEC_DEBUG
#define eSecDebug(arg...) eDebug(arg)
#else
#define eSecDebug(arg...)
#endif

DEFINE_REF(eDVBSatelliteEquipmentControl);

eDVBSatelliteEquipmentControl *eDVBSatelliteEquipmentControl::instance;

int eDVBSatelliteEquipmentControl::m_params[MAX_PARAMS];

/* Separate also for simulator: an allocation test does not modify antenna memory. */
static hdsmotorpozitie::Memorie<hdsrotire::Zona> s_hds_motoare[2][HDS_MAX_ROTOR_SLOTS];
static hdsmotorpozitie::Cheie hdsCheieMotor(const eDVBSatelliteLNBParameters &lnb)
{
	return hdsmotorpozitie::Cheie(lnb.m_diseqc_parameters.m_committed_cmd,
		lnb.m_diseqc_parameters.m_uncommitted_cmd, lnb.m_diseqc_parameters.m_toneburst_param,
		lnb.m_12V_relais_state);
}

bool eDVBSatelliteEquipmentControl::hdsMultipleRotors(int slot_mask) const
{
	std::set<hdsmotorpozitie::Cheie> motoare;
	for (int i = 0; i <= m_lnbidx; ++i)
		if ((m_lnbs[i].m_slot_mask & slot_mask) && !m_lnbs[i].m_satellites.empty() &&
			m_lnbs[i].m_diseqc_parameters.m_diseqc_mode == eDVBSatelliteDiseqcParameters::V1_2)
			motoare.insert(hdsCheieMotor(m_lnbs[i]));
	return motoare.size() > 1;
}
/*
   defaults are set in python lib/python/Components/NimManager.py
   in InitSecParams function via setParam call
*/

void eDVBSatelliteEquipmentControl::setParam(int param, int value)
{
	if (param >= 0 && param < MAX_PARAMS)
		m_params[param]=value;
}

eDVBSatelliteEquipmentControl::eDVBSatelliteEquipmentControl(eSmartPtrList<eDVBRegisteredFrontend> &avail_frontends, eSmartPtrList<eDVBRegisteredFrontend> &avail_simulate_frontends)
	:m_lnbidx((sizeof(m_lnbs) / sizeof(eDVBSatelliteLNBParameters))-1), m_curSat(m_lnbs[0].m_satellites.end()), m_avail_frontends(avail_frontends), m_avail_simulate_frontends(avail_simulate_frontends), m_rotorMoving(0)
{
	if (!instance)
		instance = this;
	memset(m_hds_rotor, 0, sizeof(m_hds_rotor));
	clear();
}

#define eSecDebugNoSimulate(x...) \
	do { \
		if (!simulate) \
			eSecDebug(x); \
	} while(0)
//		else
//		{
//			eDebugNoNewLine("SIMULATE:");
//			eDebug(x);
//		}

int eDVBSatelliteEquipmentControl::canTune(const eDVBFrontendParametersSatellite &sat, iDVBFrontend *fe, int slot_id, int *highest_score_lnb)
{
	bool simulate = ((eDVBFrontend*)fe)->is_simulate();
	bool direct_connected = m_not_linked_slot_mask & slot_id;
	int score=0, satcount=0;
	long linked_prev_ptr=-1, linked_next_ptr=-1, linked_csw=-1, linked_ucsw=-1, linked_toneburst=-1,
		fe_satpos_depends_ptr=-1, fe_rotor_pos=-1;
	bool linked_in_use = false;

	eSecDebugNoSimulate("direct_connected %d", !!direct_connected);

	fe->getData(eDVBFrontend::LINKED_PREV_PTR, linked_prev_ptr);
	fe->getData(eDVBFrontend::LINKED_NEXT_PTR, linked_next_ptr);
	fe->getData(eDVBFrontend::SATPOS_DEPENDS_PTR, fe_satpos_depends_ptr);

	// first we search the linkage base frontend and check if any tuner in prev direction is used
	while (linked_prev_ptr != -1)
	{
		eDVBRegisteredFrontend *linked_fe = (eDVBRegisteredFrontend*) linked_prev_ptr;
		if (linked_fe->m_inuse)
			linked_in_use = true;
		fe = linked_fe->m_frontend;
		linked_fe->m_frontend->getData(eDVBFrontend::LINKED_PREV_PTR, (long&)linked_prev_ptr);
	}

	fe->getData(eDVBFrontend::ROTOR_POS, fe_rotor_pos);
	int hds_root = static_cast<eDVBFrontend*>(fe)->getSlotID();
	bool hds_multi = hds_root >= 0 && hds_root < HDS_MAX_ROTOR_SLOTS && hdsMultipleRotors(slot_id);

	// now check also the linked tuners  is in use
	while (!linked_in_use && linked_next_ptr != -1)
	{
		eDVBRegisteredFrontend *linked_fe = (eDVBRegisteredFrontend*) linked_next_ptr;
		if (linked_fe->m_inuse)
			linked_in_use = true;
		linked_fe->m_frontend->getData(eDVBFrontend::LINKED_NEXT_PTR, (long&)linked_next_ptr);
	}

	// when a linked in use tuner is found we get the tuner data...
	if (linked_in_use)
	{
		fe->getData(eDVBFrontend::CSW, linked_csw);
		fe->getData(eDVBFrontend::UCSW, linked_ucsw);
		fe->getData(eDVBFrontend::TONEBURST, linked_toneburst);
	}

	if (highest_score_lnb)
		*highest_score_lnb = -1;

	eSecDebugNoSimulate("canTune %d", slot_id);

	for (int idx=0; idx <= m_lnbidx; ++idx )
	{
		bool rotor=false;
		eDVBSatelliteLNBParameters &lnb_param = m_lnbs[idx];
		if (lnb_param.m_lof_by_polarisation && lnb_param.hdsLof(sat.frequency, sat.polarisation) < 0)
			continue;
		bool is_unicable = lnb_param.SatCR_idx != -1;
		bool is_unicable_position_switch = lnb_param.SatCR_positions > 1;

		if ( lnb_param.m_slot_mask & slot_id ) // lnb for correct tuner?
		{
			int ret = 0;
			eDVBSatelliteDiseqcParameters &di_param = lnb_param.m_diseqc_parameters;

			eSecDebugNoSimulate("lnb %d found", idx);

			satcount += lnb_param.m_satellites.size();

			std::map<int, eDVBSatelliteSwitchParameters>::iterator sit =
				lnb_param.m_satellites.find(sat.orbital_position);
			if ( sit != lnb_param.m_satellites.end())
			{
				bool diseqc=false;
				long band=0,
					satpos_depends_ptr=fe_satpos_depends_ptr,
					csw = di_param.m_committed_cmd,
					ucsw = di_param.m_uncommitted_cmd,
					toneburst = di_param.m_toneburst_param,
					rotor_pos = fe_rotor_pos;
				if (hds_multi)
					rotor_pos = s_hds_motoare[simulate ? 1 : 0][hds_root].citeste(hdsCheieMotor(lnb_param),
						hdsmotorpozitie::Pozitie<hdsrotire::Zona>(fe_rotor_pos)).orbital;

				eSecDebugNoSimulate("sat %d found", sat.orbital_position);

				if (!lnb_param.m_lof_by_polarisation && sat.frequency > lnb_param.m_lof_threshold)
					band |= 1;
				if (!(sat.polarisation & eDVBFrontendParametersSatellite::Polarisation_Vertical))
					band |= 2;

				if (di_param.m_diseqc_mode >= eDVBSatelliteDiseqcParameters::V1_0)
				{
					diseqc=true;
					if ( di_param.m_committed_cmd < eDVBSatelliteDiseqcParameters::SENDNO )
						csw = 0xF0 | (csw << 2);

					if (di_param.m_committed_cmd <= eDVBSatelliteDiseqcParameters::SENDNO)
						csw |= band;

					if ( di_param.m_diseqc_mode == eDVBSatelliteDiseqcParameters::V1_2 )  // ROTOR
						rotor = true;

					ret = 10000;
				}
				else
				{
					csw = band;
					ret = 15000;
				}

				if (sat.no_rotor_command_on_tune && !rotor) {
					eSecDebugNoSimulate("no rotor but no_rotor_command_on_tune is set.. ignore lnb %d", idx);
					continue;
				}

				eSecDebugNoSimulate("ret1 %d", ret);

				if (linked_in_use && !is_unicable)
				{
					// compare tuner data
					if ( (csw != linked_csw) ||
						( diseqc && (ucsw != linked_ucsw || toneburst != linked_toneburst) ) ||
						( rotor && rotor_pos != sat.orbital_position ) )
					{
						ret = 0;
					}
					else
						ret += 15;
					eSecDebugNoSimulate("ret2 %d", ret);
				}
				else if ((satpos_depends_ptr != -1) && !(is_unicable && is_unicable_position_switch))
				{
					eSecDebugNoSimulate("satpos depends");
					eDVBRegisteredFrontend *satpos_depends_to_fe = (eDVBRegisteredFrontend*) satpos_depends_ptr;
					if (direct_connected) // current fe is direct connected.. (can turn the rotor)
					{
						if (satpos_depends_to_fe->m_inuse) // if the dependent frontend is in use?
						{
							if (!rotor || rotor_pos != sat.orbital_position) // new orbital position not equal to current orbital pos?
								ret = 0;
							else
								ret += 10;
						}
						eSecDebugNoSimulate("ret3 %d", ret);
					}
					else // current fe is dependent of another tuner ... (so this fe can't turn the rotor!)
					{
						// get current orb pos of the tuner with rotor connection
						satpos_depends_to_fe->m_frontend->getData(eDVBFrontend::ROTOR_POS, rotor_pos);
						if (!rotor || rotor_pos == -1 /* we dont know the rotor position yet */
							|| rotor_pos != sat.orbital_position ) // not the same orbital position?
						{
							ret = 0;
						}
					}
					eSecDebugNoSimulate("ret4 %d", ret);
				}

				if (ret && rotor && rotor_pos != -1)
					ret -= abs(rotor_pos-sat.orbital_position);

				eSecDebugNoSimulate("ret5 %d", ret);

				if (ret && !is_unicable)
				{
					int lof = lnb_param.hdsLof(sat.frequency, sat.polarisation);
					int tuner_freq = abs((int)sat.frequency - lof);
					if (tuner_freq < 900000 || tuner_freq > 2200000)
						ret = 0;
				}
				else if (ret && lnb_param.SatCR_format == hdsunicable::EN50607)
				{
					int banda = sat.frequency > lnb_param.m_lof_threshold ? 1 : 0;
					if (!(sat.polarisation & eDVBFrontendParametersSatellite::Polarisation_Vertical))
						banda |= 2;
					int lof = (banda & 1) ? lnb_param.m_lof_hi : lnb_param.m_lof_lo;
					hdsunicable::Comanda comanda;
					int pozitie = hdsunicable::pozitie(lnb_param.SatCR_format,
						lnb_param.SatCR_position, lnb_param.LNBNum, lnb_param.SatCR_positions);
					if (!hdsunicable::calculeaza(lnb_param.SatCR_format, lnb_param.SatCR_idx,
						lnb_param.SatCRvco, abs((int)sat.frequency - lof), banda, pozitie,
						lnb_param.SatCR_pin, comanda))
						ret = 0;
				}

				if (ret && lnb_param.m_prio != -1)
					ret = lnb_param.m_prio;

				eSecDebugNoSimulate("ret %d, score old %d", ret, score);
				if (ret > score)
				{
					score = ret;
					if (highest_score_lnb)
						*highest_score_lnb = idx;
				}
				eSecDebugNoSimulate("score new %d", score);
			}
		}
	}
	if (score && satcount)
	{
		if (score > (satcount-1))
			score -= (satcount-1);
		else
			score = 1; // min score
	}
	if (score && direct_connected)
		score += 5; // increase score for tuners with direct sat connection
	eSecDebugNoSimulate("final score %d", score);
	return score;
}

bool eDVBSatelliteEquipmentControl::hdsMayMove(const eDVBFrontendParametersSatellite &sat, eDVBFrontend *fe, int slot_mask)
{
	// A fixed LNB and a positioner may cover the same satellite on this input.
	// Check the actual route selected by prepare(), without updating rotor memory.
	if (sat.no_rotor_command_on_tune)
		return false;
	// Most inputs are fixed. Avoid a second scoring pass for those.
	int idx = 0;
	while (idx <= m_lnbidx && (!(m_lnbs[idx].m_slot_mask & slot_mask) ||
		m_lnbs[idx].m_diseqc_parameters.m_diseqc_mode != eDVBSatelliteDiseqcParameters::V1_2))
		++idx;
	if (idx > m_lnbidx)
		return false;
	int lnb = -1;
	if (!canTune(sat, fe, slot_mask, &lnb) || lnb < 0 ||
		m_lnbs[lnb].m_diseqc_parameters.m_diseqc_mode != eDVBSatelliteDiseqcParameters::V1_2)
		return false;

	long prev = -1, pos = -1;
	if (!(m_not_linked_slot_mask & slot_mask))
	{
		long depends = -1;
		fe->getData(eDVBFrontend::SATPOS_DEPENDS_PTR, depends);
		if (depends != -1)
			return false; // The secondary output cannot send a rotor command.
	}
	fe->getData(eDVBFrontend::LINKED_PREV_PTR, prev);
	while (prev != -1)
	{
		fe = reinterpret_cast<eDVBRegisteredFrontend*>(prev)->m_frontend;
		fe->getData(eDVBFrontend::LINKED_PREV_PTR, prev);
	}
	fe->getData(eDVBFrontend::ROTOR_POS, pos);
	const int root = fe->getSlotID();
	if (root >= 0 && root < HDS_MAX_ROTOR_SLOTS && hdsMultipleRotors(slot_mask))
		pos = s_hds_motoare[fe->is_simulate() ? 1 : 0][root].citeste(hdsCheieMotor(m_lnbs[lnb]),
			hdsmotorpozitie::Pozitie<hdsrotire::Zona>(pos)).orbital;
	return pos != sat.orbital_position;
}

bool need_turn_fast(int turn_speed)
{
	if (turn_speed == eDVBSatelliteRotorParameters::FAST)
		return true;
	else if (turn_speed != eDVBSatelliteRotorParameters::SLOW)
	{
		int begin = turn_speed >> 16; // high word is start time
		int end = turn_speed&0xFFFF; // low word is end time
		time_t now_time = ::time(0);
		tm nowTime;
		localtime_r(&now_time, &nowTime);
		int now = (nowTime.tm_hour + 1) * 60 + nowTime.tm_min + 1;
		bool neg = end <= begin;
		if (neg) {
			int tmp = begin;
			begin = end;
			end = tmp;
		}
		if ((now >= begin && now < end) ^ neg)
			return true;
	}
	return false;
}

#define VOLTAGE(x) (lnb_param.m_increased_voltage && !sat.lnbProbeVoltage ? iDVBFrontend::voltage##x##_5 : iDVBFrontend::voltage##x)

/* HDSatelit (lib/dvb/hdsrotire.h): motor model set from Python (key = tuner slot) and the area
   where the antenna might be when the core does not know its position (ends of an interrupted move; key = root
   slot of the tuner chain, where ROTOR_POS and ROTOR_CMD reside). The core has a single
   eDVBSatelliteEquipmentControl. */
static hdsrotire::Model s_hds_model[HDS_MAX_ROTOR_SLOTS];
static hdsrotire::Zona s_hds_zona[HDS_MAX_ROTOR_SLOTS];
/* transponders of the motor satellites, set from Python (key = tuner slot; persist even after clear(),
   like satellites.xml), and the clock of the ongoing signal test (key = tuner slot tuning) */
static hdsrotire::Transpondere s_hds_tp[HDS_MAX_ROTOR_SLOTS];
static long long s_hds_proba_ms[HDS_MAX_ROTOR_SLOTS];

static const hdsrotire::Model &hdsModelMotor(int slot, int radacina)
{
	static const hdsrotire::Model presupus;
	if (slot >= 0 && slot < HDS_MAX_ROTOR_SLOTS && s_hds_model[slot].pus)
		return s_hds_model[slot];
	if (radacina >= 0 && radacina < HDS_MAX_ROTOR_SLOTS && s_hds_model[radacina].pus)
		return s_hds_model[radacina];
	return presupus;
}

static const hdsrotire::Transpondere &hdsTranspondereMotor(int slot, int radacina)
{
	static const hdsrotire::Transpondere nepuse;
	if (slot >= 0 && slot < HDS_MAX_ROTOR_SLOTS && s_hds_tp[slot].pusa)
		return s_hds_tp[slot];
	if (radacina >= 0 && radacina < HDS_MAX_ROTOR_SLOTS && s_hds_tp[radacina].pusa)
		return s_hds_tp[radacina];
	return nepuse;
}

#define eDebugNoSimulate(x...) \
	do { \
		if (!simulate) \
			eDebug(x); \
	} while(0)
//		else
//		{
//			eDebugNoNewLine("SIMULATE:");
//			eDebug(x);
//		}

RESULT eDVBSatelliteEquipmentControl::prepare(iDVBFrontend &frontend, FRONTENDPARAMETERS &parm, const eDVBFrontendParametersSatellite &sat, int slot_id, unsigned int tunetimeout)
{
	bool simulate = ((eDVBFrontend*)&frontend)->is_simulate();
	int lnb_idx = -1;
	if (canTune(sat, &frontend, slot_id, &lnb_idx))
	{
		eDVBSatelliteLNBParameters &lnb_param = m_lnbs[lnb_idx];
		eDVBSatelliteDiseqcParameters &di_param = lnb_param.m_diseqc_parameters;
		eDVBSatelliteRotorParameters &rotor_param = lnb_param.m_rotor_parameters;

		std::map<int, eDVBSatelliteSwitchParameters>::iterator sit =
			lnb_param.m_satellites.find(sat.orbital_position);
		if ( sit != lnb_param.m_satellites.end())
		{
			eSecCommandList sec_sequence;
			eDVBSatelliteSwitchParameters &sw_param = sit->second;
			bool doSetFrontend = true;
			bool doSetVoltageToneFrontend = true;
			bool forceChanged = false;
			bool needDiSEqCReset = false;
			long band=0,
				voltage = iDVBFrontend::voltageOff,
				tone = iDVBFrontend::toneOff,
				csw = di_param.m_committed_cmd,
				ucsw = di_param.m_uncommitted_cmd,
				toneburst = di_param.m_toneburst_param,
				lastcsw = -1,
				lastucsw = -1,
				lastToneburst = -1,
				lastRotorCmd = -1,
				curRotorPos = -1,
				satposDependPtr = -1;
			iDVBFrontend *sec_fe=&frontend;
			eDVBRegisteredFrontend *linked_fe = 0;
			eDVBSatelliteDiseqcParameters::t_diseqc_mode diseqc_mode = di_param.m_diseqc_mode;
			eDVBSatelliteSwitchParameters::t_voltage_mode voltage_mode = sw_param.m_voltage_mode;
			bool diseqc13V = voltage_mode == eDVBSatelliteSwitchParameters::HV_13;
			bool is_unicable = lnb_param.SatCR_idx != -1;
			if (sat.lnbProbeVoltage)
			{
				// canTune allows sharing a band, but a probe can change either output.
				if (is_unicable)
					return -EINVAL;
				for (int direction : {eDVBFrontend::LINKED_PREV_PTR, eDVBFrontend::LINKED_NEXT_PTR})
				{
					iDVBFrontend *other = &frontend;
					long link = -1;
					while (!other->getData(direction, link) && link != -1)
					{
						eDVBRegisteredFrontend *peer = (eDVBRegisteredFrontend*)link;
						if (peer->m_inuse)
							return -EBUSY;
						other = peer->m_frontend;
					}
				}
			}
			hdsunicable::Comanda unicable_cmd;

			bool useGotoXX = false;
			int RotorCmd=-1;
			int send_mask = 0;

			lnb_param.guard_offset = 0; //HACK

			if (diseqc13V)
				voltage_mode = eDVBSatelliteSwitchParameters::HV;

			frontend.getData(eDVBFrontend::SATPOS_DEPENDS_PTR, satposDependPtr);

			if (!(m_not_linked_slot_mask & slot_id))  // frontend with direct connection?
			{
				long linked_prev_ptr;
				frontend.getData(eDVBFrontend::LINKED_PREV_PTR, linked_prev_ptr);
				while (linked_prev_ptr != -1)
				{
					linked_fe = (eDVBRegisteredFrontend*) linked_prev_ptr;
					sec_fe = linked_fe->m_frontend;
					sec_fe->getData(eDVBFrontend::LINKED_PREV_PTR, (long&)linked_prev_ptr);
				}
				if (satposDependPtr != -1)  // we dont need uncommitted switch and rotor cmds on second output of a rotor lnb
					diseqc_mode = eDVBSatelliteDiseqcParameters::V1_0;
				else {
					// in eDVBFrontend::tuneLoop we call closeFrontend and ->inc_use() in this this condition (to put the kernel frontend thread into idle state)
					// so we must resend all diseqc stuff (voltage is disabled when the frontend is closed)
					int state;
					sec_fe->getState(state);
					// Same FBC exception as when executing the sequence from frontend.cpp.
					if (!linked_fe->m_inuse && state != eDVBFrontend::stateIdle
						&& !static_cast<eDVBFrontend&>(frontend).hdsSameFbcSet(
							static_cast<eDVBFrontend&>(*sec_fe)))
						forceChanged = true;
				}
			}

			sec_fe->getData(eDVBFrontend::CSW, lastcsw);
			sec_fe->getData(eDVBFrontend::UCSW, lastucsw);
			sec_fe->getData(eDVBFrontend::TONEBURST, lastToneburst);
			sec_fe->getData(eDVBFrontend::ROTOR_CMD, lastRotorCmd);
			sec_fe->getData(eDVBFrontend::ROTOR_POS, curRotorPos);
			/* On a single motor path, exactly the memory so far remains. On
			   multiple paths, the frontend shows only the selected motor. */
			int hds_root = static_cast<eDVBFrontend*>(sec_fe)->getSlotID();
			if (diseqc_mode == eDVBSatelliteDiseqcParameters::V1_2 &&
				hds_root >= 0 && hds_root < HDS_MAX_ROTOR_SLOTS && hdsMultipleRotors(slot_id))
			{
				hdsmotorpozitie::Pozitie<hdsrotire::Zona> poz = s_hds_motoare[simulate ? 1 : 0][hds_root].alege(
					hdsCheieMotor(lnb_param), hdsmotorpozitie::Pozitie<hdsrotire::Zona>(curRotorPos, lastRotorCmd,
						simulate ? hdsrotire::Zona() : s_hds_zona[hds_root]));
				curRotorPos = poz.orbital;
				lastRotorCmd = poz.comanda;
				sec_fe->setData(eDVBFrontend::ROTOR_POS, curRotorPos);
				sec_fe->setData(eDVBFrontend::ROTOR_CMD, lastRotorCmd);
				if (!simulate)
					s_hds_zona[hds_root] = poz.zona;
			}

			if (lastcsw == lastucsw && lastToneburst == lastucsw && lastucsw == -1)
				needDiSEqCReset = true;

			if (!lnb_param.m_lof_by_polarisation && sat.frequency > lnb_param.m_lof_threshold)
				band |= 1;
			if (!(sat.polarisation & eDVBFrontendParametersSatellite::Polarisation_Vertical))
				band |= 2;

			int lof = lnb_param.hdsLof(sat.frequency, sat.polarisation);

			if(!is_unicable)
			{
				// calc Frequency
				int local= abs((int)sat.frequency
					- lof);
				parm.FREQUENCY = ((((local * 2) / 125) + 1) / 2) * 125;
				/* RPA0612A (AS562): in C band (signal below oscillator) f = LO - IF, so the frequency read after lock
				   decreases the IF (lib/dvb/hdsfrecventaif.h); Ku remains sat.frequency - IF, as before */
				bool hds_inversat = hdsfrecventaif::inversat(lof, (long)sat.frequency);
				frontend.setData(eDVBFrontend::FREQ_OFFSET,
					hdsfrecventaif::deplasare(lof, (long)sat.frequency, (long)parm.FREQUENCY, hds_inversat));
				frontend.setData(eDVBFrontend::FREQ_INVERSAT, hds_inversat ? 1 : 0);

				if ( voltage_mode == eDVBSatelliteSwitchParameters::_14V
					|| ( sat.polarisation & eDVBFrontendParametersSatellite::Polarisation_Vertical
						&& voltage_mode == eDVBSatelliteSwitchParameters::HV )  )
					voltage = VOLTAGE(13);
				else if ( voltage_mode == eDVBSatelliteSwitchParameters::_18V
					|| ( !(sat.polarisation & eDVBFrontendParametersSatellite::Polarisation_Vertical)
						&& voltage_mode == eDVBSatelliteSwitchParameters::HV )  )
					voltage = VOLTAGE(18);
				if ( (sw_param.m_22khz_signal == eDVBSatelliteSwitchParameters::ON)
					|| ( sw_param.m_22khz_signal == eDVBSatelliteSwitchParameters::HILO && (band&1) ) )
					tone = iDVBFrontend::toneOn;
				else if ( (sw_param.m_22khz_signal == eDVBSatelliteSwitchParameters::OFF)
					|| ( sw_param.m_22khz_signal == eDVBSatelliteSwitchParameters::HILO && !(band&1) ) )
					tone = iDVBFrontend::toneOff;
			}
			else
			{
				int pozitie = hdsunicable::pozitie(lnb_param.SatCR_format,
					lnb_param.SatCR_position, lnb_param.LNBNum, lnb_param.SatCR_positions);
				if (!hdsunicable::calculeaza(lnb_param.SatCR_format, lnb_param.SatCR_idx,
					lnb_param.SatCRvco, abs((int)sat.frequency - lof), band,
					pozitie, lnb_param.SatCR_pin, unicable_cmd))
					return -EINVAL;
				parm.FREQUENCY = unicable_cmd.frecventa_tuner;
				frontend.setData(eDVBFrontend::FREQ_INVERSAT, 0);
				lnb_param.UnicableTuningWord = unicable_cmd.tuning_word;
				/* Old formula remains identical for EN50494. */
				frontend.setData(eDVBFrontend::FREQ_OFFSET,
					lnb_param.SatCR_format == hdsunicable::EN50607 ? sat.frequency - parm.FREQUENCY :
					(unicable_cmd.tuning_word & 0x3FF) * 4000 + 1400000 + lof - 2 * parm.FREQUENCY);
				voltage = VOLTAGE(13);
			}
			frontend.setData(eDVBFrontend::SATCR, is_unicable ? hdsunicable::memoreaza(
				lnb_param.SatCR_format, lnb_param.SatCR_idx, lnb_param.SatCR_pin) : -1);

			// Invalidated ports require fresh selection, but an already powered fixed
			// switch may have lost the previous selection during its reset.
			if (needDiSEqCReset && !forceChanged && !is_unicable &&
				(diseqc_mode == eDVBSatelliteDiseqcParameters::V1_0 || diseqc_mode == eDVBSatelliteDiseqcParameters::V1_1) &&
				static_cast<eDVBFrontend&>(frontend).m_hds_direct_retry)
			{
				long supply = -1;
				sec_fe->getData(eDVBFrontend::CUR_VOLTAGE, supply);
				if (supply > iDVBFrontend::voltageOff)
					needDiSEqCReset = false;
			}

			if (diseqc_mode >= eDVBSatelliteDiseqcParameters::V1_0)
			{
				if ( di_param.m_committed_cmd < eDVBSatelliteDiseqcParameters::SENDNO )
					csw = 0xF0 | (csw << 2);

				if (di_param.m_committed_cmd <= eDVBSatelliteDiseqcParameters::SENDNO)
					csw |= band;

				bool send_csw =
					(di_param.m_committed_cmd != eDVBSatelliteDiseqcParameters::SENDNO);
				bool changed_csw = send_csw && (forceChanged || csw != lastcsw);

				bool send_ucsw =
					(di_param.m_uncommitted_cmd && diseqc_mode > eDVBSatelliteDiseqcParameters::V1_0);
				bool changed_ucsw = send_ucsw && (forceChanged || ucsw != lastucsw);

				bool send_burst =
					(di_param.m_toneburst_param != eDVBSatelliteDiseqcParameters::NO);
				bool changed_burst = send_burst && (forceChanged || toneburst != lastToneburst);

				/* send_mask
					1 must send csw
					2 must send ucsw
					4 send toneburst first
					8 send toneburst at end */
				if (changed_burst) // toneburst first and toneburst changed
				{
					if (di_param.m_command_order&1)
					{
						send_mask |= 4;
						if ( send_csw )
							send_mask |= 1;
						if ( send_ucsw )
							send_mask |= 2;
					}
					else
						send_mask |= 8;
				}
				if (changed_ucsw)
				{
					send_mask |= 2;
					if ((di_param.m_command_order&4) && send_csw)
						send_mask |= 1;
					if (di_param.m_command_order==4 && send_burst)
						send_mask |= 8;
				}
				if (changed_csw)
				{
					if ( di_param.m_use_fast
						&& di_param.m_committed_cmd < eDVBSatelliteDiseqcParameters::SENDNO
						&& (lastcsw & 0xF0)
						&& ((csw / 4) == (lastcsw / 4)) )
						eDebugNoSimulate("dont send committed cmd (fast diseqc)");
					else
					{
						send_mask |= 1;
						if (!(di_param.m_command_order&4) && send_ucsw)
							send_mask |= 2;
						if (!(di_param.m_command_order&1) && send_burst)
							send_mask |= 8;
					}
				}

#if 0
				eDebugNoNewLine("sendmask: ");
				for (int i=3; i >= 0; --i)
					if ( send_mask & (1<<i) )
						eDebugNoNewLine("1");
					else
						eDebugNoNewLine("0");
				eDebug("%s", "");
#endif
				if ( diseqc_mode == eDVBSatelliteDiseqcParameters::V1_2
					&& !sat.no_rotor_command_on_tune )
				{
					if (sw_param.m_rotorPosNum) // we have stored rotor pos?
						RotorCmd=sw_param.m_rotorPosNum;
					else  // we must calc gotoxx cmd
					{
						eDebugNoSimulate("Entry for %d,%d? not in Rotor Table found... i try gotoXX?", sat.orbital_position / 10, sat.orbital_position % 10 );
						useGotoXX = true;

						double	SatLon = abs(sat.orbital_position)/10.00,
								SiteLat = rotor_param.m_gotoxx_parameters.m_latitude,
								SiteLon = rotor_param.m_gotoxx_parameters.m_longitude;

						if ( rotor_param.m_gotoxx_parameters.m_la_direction == eDVBSatelliteRotorParameters::SOUTH )
							SiteLat = -SiteLat;

						if ( rotor_param.m_gotoxx_parameters.m_lo_direction == eDVBSatelliteRotorParameters::WEST )
							SiteLon = 360 - SiteLon;

						eDebugNoSimulate("siteLatitude = %lf, siteLongitude = %lf, %lf degrees", SiteLat, SiteLon, SatLon );
						double satHourAngle =
							calcSatHourangle( SatLon, SiteLat, SiteLon );
						eDebugNoSimulate("PolarmountHourAngle=%lf", satHourAngle );

						static int gotoXTable[10] =
							{ 0x00, 0x02, 0x03, 0x05, 0x06, 0x08, 0x0A, 0x0B, 0x0D, 0x0E };

						if (SiteLat >= 0) // Northern Hemisphere
						{
							int tmp=(int)round( fabs( 180 - satHourAngle ) * 10.0 );
							RotorCmd = (tmp/10)*0x10 + gotoXTable[ tmp % 10 ];

							if (satHourAngle < 180) // the east
								RotorCmd |= 0xE000;
							else					// west
								RotorCmd |= 0xD000;
						}
						else // Southern Hemisphere
						{
							if (satHourAngle < 180) // the east
							{
								int tmp=(int)round( fabs( satHourAngle ) * 10.0 );
								RotorCmd = (tmp/10)*0x10 + gotoXTable[ tmp % 10 ];
								RotorCmd |= 0xD000;
							}
							else // west
							{
								int tmp=(int)round( fabs( 360 - satHourAngle ) * 10.0 );
								RotorCmd = (tmp/10)*0x10 + gotoXTable[ tmp % 10 ];
								RotorCmd |= 0xE000;
							}
						}
						eDebugNoSimulate("RotorCmd = %04x", RotorCmd);
					}
				}

				if ( send_mask )
				{
					int diseqc_repeats = diseqc_mode > eDVBSatelliteDiseqcParameters::V1_0 ? di_param.m_repeats : 0;
					int vlt = iDVBFrontend::voltageOff;
					eSecCommand::pair compare;
					compare.steps = +3;
					compare.tone = iDVBFrontend::toneOff;
					sec_sequence.push_back( eSecCommand(eSecCommand::IF_TONE_GOTO, compare) );
					sec_sequence.push_back( eSecCommand(eSecCommand::SET_TONE, iDVBFrontend::toneOff) );
					sec_sequence.push_back( eSecCommand(eSecCommand::SLEEP, m_params[DELAY_AFTER_CONT_TONE_DISABLE_BEFORE_DISEQC]) );

					if (diseqc13V)
						vlt = iDVBFrontend::voltage13;
					else if ( RotorCmd != -1 && RotorCmd != lastRotorCmd )
					{
						if (rotor_param.m_inputpower_parameters.m_use && !is_unicable)
							vlt = VOLTAGE(18);  // in input power mode set 18V for measure input power
						else
							vlt = VOLTAGE(13);  // in normal mode start turning with 13V
					}
					else
						vlt = voltage;

					// check if voltage is already correct..
					// For a fixed cascade compare and drive the bus at the command voltage
					// through reset and repeats. Keep CSW and the final tune voltage vertical.
					if (vlt == VOLTAGE(13) && sw_param.m_voltage_mode == eDVBSatelliteSwitchParameters::HV
						&& diseqc_mode == eDVBSatelliteDiseqcParameters::V1_1 && !is_unicable
						&& send_ucsw && di_param.m_committed_cmd < eDVBSatelliteDiseqcParameters::SENDNO
						&& (send_mask & 3))
						vlt = VOLTAGE(18);
					compare.voltage = vlt;
					compare.steps = +7;
					sec_sequence.push_back( eSecCommand(eSecCommand::IF_VOLTAGE_GOTO, compare) );

					// check if voltage is disabled
					compare.voltage = iDVBFrontend::voltageOff;
					compare.steps = +4;
					sec_sequence.push_back( eSecCommand(eSecCommand::IF_VOLTAGE_GOTO, compare) );

					// voltage is changed... use DELAY_AFTER_VOLTAGE_CHANGE_BEFORE_SWITCH_CMDS
					sec_sequence.push_back( eSecCommand(eSecCommand::SET_VOLTAGE, vlt) );
					sec_sequence.push_back( eSecCommand(eSecCommand::SLEEP, m_params[DELAY_AFTER_VOLTAGE_CHANGE_BEFORE_SWITCH_CMDS]) );
					sec_sequence.push_back( eSecCommand(eSecCommand::GOTO, +3) );

					// Allow one default power-up interval per switch on a cold cascade.
					// Keep explicit timings and the jump offsets of both warm paths.
					int powerUpMs = m_params[DELAY_AFTER_ENABLE_VOLTAGE_BEFORE_SWITCH_CMDS];
					if (powerUpMs == 200 && !is_unicable && diseqc_mode == eDVBSatelliteDiseqcParameters::V1_1 &&
						di_param.m_uncommitted_cmd && di_param.m_committed_cmd < eDVBSatelliteDiseqcParameters::SENDNO)
						powerUpMs *= 2;
					sec_sequence.push_back( eSecCommand(eSecCommand::SET_VOLTAGE, vlt) );
					sec_sequence.push_back( eSecCommand(eSecCommand::SLEEP, powerUpMs) );

					/* UNR1: switch startup also respects the remaining ODU time. */
					if (is_unicable)
						sec_sequence.push_back( eSecCommand(eSecCommand::HDS_UNICABLE_PORNIRE, m_params[DELAY_AFTER_ENABLE_VOLTAGE_BEFORE_SWITCH_CMDS]) );
					else if (diseqc_mode == eDVBSatelliteDiseqcParameters::V1_0 || diseqc_mode == eDVBSatelliteDiseqcParameters::V1_1)
						// A replacement tune can skip the cancelled sequence's power-up sleep.
						sec_sequence.push_back( eSecCommand(eSecCommand::HDS_SWITCH_POWER_WAIT, m_params[DELAY_AFTER_ENABLE_VOLTAGE_BEFORE_SWITCH_CMDS]) );
					sec_sequence.push_back( eSecCommand(eSecCommand::INVALIDATE_CURRENT_SWITCHPARMS) );
					if (needDiSEqCReset)
					{
						eDVBDiseqcCommand diseqc;
						memset(diseqc.data, 0, MAX_DISEQC_LENGTH);
						diseqc.len = 3;
						diseqc.data[0] = 0xE0;
						diseqc.data[1] = 0;
						diseqc.data[2] = 0;
						// diseqc reset
						sec_sequence.push_back( eSecCommand(eSecCommand::SEND_DISEQC, diseqc) );
						sec_sequence.push_back( eSecCommand(eSecCommand::SLEEP, m_params[DELAY_AFTER_DISEQC_RESET_CMD]) );
						diseqc.data[2] = 3;
						// diseqc peripherial powersupply on
						sec_sequence.push_back( eSecCommand(eSecCommand::SEND_DISEQC, diseqc) );
						sec_sequence.push_back( eSecCommand(eSecCommand::SLEEP, m_params[DELAY_AFTER_DISEQC_PERIPHERIAL_POWERON_CMD]) );
					}

					for (int seq_repeat = 0; seq_repeat < (di_param.m_seq_repeat?2:1); ++seq_repeat)
					{
						if ( send_mask & 4 )
						{
							sec_sequence.push_back( eSecCommand(eSecCommand::SEND_TONEBURST, di_param.m_toneburst_param) );
							sec_sequence.push_back( eSecCommand(eSecCommand::SLEEP, m_params[DELAY_AFTER_TONEBURST]) );
						}

						int loops=0;

						if ( send_mask & 1 )
							++loops;
						if ( send_mask & 2 )
							++loops;

						loops <<= diseqc_repeats;

						for ( int i = 0; i < loops;)  // fill commands...
						{
							eDVBDiseqcCommand diseqc;
							memset(diseqc.data, 0, MAX_DISEQC_LENGTH);
							diseqc.len = 4;
							diseqc.data[0] = i ? 0xE1 : 0xE0;
							diseqc.data[1] = 0x10;
							if ( (send_mask & 2) && (di_param.m_command_order & 4) )
							{
								diseqc.data[2] = 0x39;
								diseqc.data[3] = ucsw;
							}
							else if ( send_mask & 1 )
							{
								diseqc.data[2] = 0x38;
								diseqc.data[3] = csw;
							}
							else  // no committed command confed.. so send uncommitted..
							{
								diseqc.data[2] = 0x39;
								diseqc.data[3] = ucsw;
							}
							sec_sequence.push_back( eSecCommand(eSecCommand::SEND_DISEQC, diseqc) );

							i++;
							if ( i < loops )
							{
								int cmd=0;
								if (diseqc.data[2] == 0x38 && (send_mask & 2))
									cmd=0x39;
								else if (diseqc.data[2] == 0x39 && (send_mask & 1))
									cmd=0x38;
								int tmp = m_params[DELAY_BETWEEN_DISEQC_REPEATS];
								if (cmd)
								{
									int delay = diseqc_repeats ? (tmp - 54) / 2 : tmp;  // standard says 100msek between two repeated commands
									sec_sequence.push_back( eSecCommand(eSecCommand::SLEEP, delay) );
									diseqc.data[2]=cmd;
									diseqc.data[3]=(cmd==0x38) ? csw : ucsw;
									sec_sequence.push_back( eSecCommand(eSecCommand::SEND_DISEQC, diseqc) );
									++i;
									if ( i < loops )
										sec_sequence.push_back( eSecCommand(eSecCommand::SLEEP, delay ) );
									else
										sec_sequence.push_back( eSecCommand(eSecCommand::SLEEP, m_params[DELAY_AFTER_LAST_DISEQC_CMD]) );
								}
								else  // delay 120msek when no command is in repeat gap
									sec_sequence.push_back( eSecCommand(eSecCommand::SLEEP, tmp) );
							}
							else
								sec_sequence.push_back( eSecCommand(eSecCommand::SLEEP, m_params[DELAY_AFTER_LAST_DISEQC_CMD]) );
						}

						if ( send_mask & 8 )  // toneburst at end of sequence
						{
							sec_sequence.push_back( eSecCommand(eSecCommand::SEND_TONEBURST, di_param.m_toneburst_param) );
							sec_sequence.push_back( eSecCommand(eSecCommand::SLEEP, m_params[DELAY_AFTER_TONEBURST]) );
						}

						if (di_param.m_seq_repeat && seq_repeat == 0)
							sec_sequence.push_back( eSecCommand(eSecCommand::SLEEP, m_params[DELAY_BEFORE_SEQUENCE_REPEAT]) );
					}
				}
			}
			else
			{
				sec_sequence.push_back( eSecCommand(eSecCommand::INVALIDATE_CURRENT_SWITCHPARMS) );
				csw = band;
			}

			// Keep the original IF, switch commands and orbital target. Both the
			// motor lock check and the ordinary final tune need the probe settings.
			if (sat.lnbProbeVoltage)
			{
				voltage = sat.lnbProbeVoltage == 13 ? iDVBFrontend::voltage13 : iDVBFrontend::voltage18;
				tone = sat.lnbProbeTone ? iDVBFrontend::toneOn : iDVBFrontend::toneOff;
			}

			/* Capture the cached SEC state before publishing the next switch state. */
			if (!simulate && !is_unicable && diseqc_mode == eDVBSatelliteDiseqcParameters::V1_0)
			{
				const int savedErrno = errno;
				long cachedVoltage = -1, cachedTone = -1;
				sec_fe->getData(eDVBFrontend::CUR_VOLTAGE, cachedVoltage);
				sec_fe->getData(eDVBFrontend::CUR_TONE, cachedTone);
				hdsjurnal::scrief("tuner", hdsjurnal::INFO, "plan-sec",
					"tuner=%d sec=%d lnb=%d pozitie=%d tensiune_cache=%ld ton_cache=%ld "
					"csw_cache=%ld csw_cerut=%ld ucsw_cache=%ld ucsw_cerut=%ld burst_cache=%ld "
					"tensiune_ceruta=%ld ton_cerut=%ld masca=%d fortat=%d reset=%d rapid=%d repetare=%d",
					((eDVBFrontend*)&frontend)->getSlotID(), ((eDVBFrontend*)sec_fe)->getSlotID(),
					lnb_idx, sat.orbital_position, cachedVoltage, cachedTone, lastcsw, csw,
					lastucsw, ucsw, lastToneburst, voltage, tone, send_mask,
					forceChanged, needDiSEqCReset, di_param.m_use_fast, di_param.m_seq_repeat);
				errno = savedErrno;
			}

			sec_fe->setData(eDVBFrontend::NEW_CSW, csw);
			sec_fe->setData(eDVBFrontend::NEW_UCSW, ucsw);
			sec_fe->setData(eDVBFrontend::NEW_TONEBURST, di_param.m_toneburst_param);

			if(is_unicable)
			{
				// check if voltage is disabled
				eSecCommand::pair compare;
				compare.steps = +3;
				compare.voltage = iDVBFrontend::voltageOff;
				sec_sequence.push_back( eSecCommand(eSecCommand::IF_NOT_VOLTAGE_GOTO, compare) );
				sec_sequence.push_back( eSecCommand(eSecCommand::SET_VOLTAGE, VOLTAGE(13)) );
				sec_sequence.push_back( eSecCommand(eSecCommand::SLEEP, m_params[DELAY_AFTER_ENABLE_VOLTAGE_BEFORE_SWITCH_CMDS] ) );

				/* UNR1: a new zap cannot shorten the startup initiated by the canceled one. */
				sec_sequence.push_back( eSecCommand(eSecCommand::HDS_UNICABLE_PORNIRE, m_params[DELAY_AFTER_ENABLE_VOLTAGE_BEFORE_SWITCH_CMDS]) );
				sec_sequence.push_back( eSecCommand(eSecCommand::SET_VOLTAGE, VOLTAGE(18)) );
				sec_sequence.push_back( eSecCommand(eSecCommand::SET_TONE, iDVBFrontend::toneOff) );
				/* UNI1: 18 V at least 75 ms before the command and at least 150 ms after it (lib/dvb/hdsunicable.h) */
				sec_sequence.push_back( eSecCommand(eSecCommand::SLEEP, hdsunicable::pauza18V(m_params[DELAY_AFTER_VOLTAGE_CHANGE_BEFORE_SWITCH_CMDS])) );

				eDVBDiseqcCommand diseqc;
				memset(diseqc.data, 0, MAX_DISEQC_LENGTH);
				diseqc.len = unicable_cmd.len;
				memcpy(diseqc.data, unicable_cmd.data, unicable_cmd.len);

				sec_sequence.push_back( eSecCommand(eSecCommand::SEND_DISEQC, diseqc) );
				sec_sequence.push_back( eSecCommand(eSecCommand::SLEEP, hdsunicable::pauzaDupaComanda(m_params[DELAY_AFTER_LAST_DISEQC_CMD])) );
				sec_sequence.push_back( eSecCommand(eSecCommand::SET_VOLTAGE, VOLTAGE(13)) );
				if ( RotorCmd != -1 && RotorCmd != lastRotorCmd && !rotor_param.m_inputpower_parameters.m_use)
					sec_sequence.push_back( eSecCommand(eSecCommand::SLEEP, m_params[DELAY_AFTER_VOLTAGE_CHANGE_BEFORE_MOTOR_CMD]) );  // wait 150msec after voltage change
			}

			eDebugNoSimulate("RotorCmd %02x, lastRotorCmd %02lx", RotorCmd, lastRotorCmd);
			// A tune replaces the SEC sequence, not necessarily the physical move.
			// Never treat a pending destination as a confirmed rotor position.
			int slot = static_cast<eDVBFrontend&>(frontend).getSlotID();
			hdsRotorMove *move = !simulate && slot >= 0 && slot < HDS_MAX_ROTOR_SLOTS
				&& (m_rotorMoving & (1U << slot)) ? &m_hds_rotor[slot] : 0;
			long long elapsed = move ? hdsNowMs() - move->start_ms : 0;
			if (move && (!move->valid || !move->start_ms || move->stop_ms || elapsed < 0 ||
				elapsed >= move->seconds * 1000LL || move->root != hds_root || move->lnb != lnb_idx ||
				move->measured != rotor_param.m_inputpower_parameters.m_use ||
				RotorCmd == -1 || RotorCmd == lastRotorCmd || move->to_orbital != sat.orbital_position ||
				move->rotor_cmd != RotorCmd || move->uses_gotoxx != useGotoXX))
			{
				setRotorMoving(slot, false);
				move = 0;
			}
			/* HDSatelit (motor trace): motor decision enters tuner tuning (sequence commands carry it along), and tuning
			   to the satellite where the core believes the antenna already is is logged: nothing is sent to the
			   motor then, no matter how far the antenna actually is (always on retuning, otherwise rarely) */
			if (!simulate)
			{
				hdsurma::Acordare &hds_a = ((eDVBFrontend*)&frontend)->hdsAcordare();
				hds_a.rotor_de_la = (int)curRotorPos;
				hds_a.rotor_cmd = RotorCmd;
				hds_a.rotor_cmd_vechi = (int)lastRotorCmd;
				if (!move && RotorCmd != -1 && RotorCmd != lastRotorCmd)
					hdsjurnal::scrief("motor-secventa", hdsjurnal::INFO, "asociere",
						"acord_mono=%.3f tuner=%d radacina=%d lnb=%d masca=%d ruta=%d/%d/%d/%d sat=%d memorie=%d cmd=%d usals=%d; plan, nu confirmare de trimitere sau receptie",
						hds_a.mono_s, ((eDVBFrontend*)&frontend)->getSlotID(), ((eDVBFrontend*)sec_fe)->getSlotID(),
						lnb_idx, lnb_param.m_slot_mask, di_param.m_committed_cmd, di_param.m_uncommitted_cmd,
						di_param.m_toneburst_param, lnb_param.m_12V_relais_state, sat.orbital_position,
						sw_param.m_rotorPosNum, RotorCmd, useGotoXX ? 1 : 0);
				if (RotorCmd != -1 && RotorCmd == lastRotorCmd)
					hdsurma::gotoOmis(((eDVBFrontend*)&frontend)->getSlotID(), hds_a, lastRotorCmd);
			}
			if (move)
			{
				const int remaining = move->seconds * 1000 - (int)elapsed;
				if (move->measured)
					hdsrotire::continuaMasurarea(sec_sequence, remaining, rotor_param.m_inputpower_parameters.m_delta);
				else
				{
					hdsrotire::Secventa resume;
					resume.tensiune = voltage;
					resume.v18 = VOLTAGE(18);
					resume.ton = tone;
					resume.diseqc13v = diseqc13V;
					resume.dupa_diseqc_ms = m_params[DELAY_AFTER_LAST_DISEQC_CMD];
					resume.dupa_tensiune_ms = m_params[DELAY_AFTER_FINAL_VOLTAGE_CHANGE];
					resume.dupa_ton_ms = m_params[DELAY_AFTER_FINAL_CONT_TONE_CHANGE];
					resume.tunetimeout = tunetimeout;
					hdsrotire::continuaRotirea(sec_sequence, resume, (int)elapsed, remaining,
						move->rotire == 1 ? move->tinere_ms : 0);
					doSetVoltageToneFrontend = doSetFrontend = false;
				}
				sec_sequence.rotorSent = true;
			}
			else
			if ( RotorCmd != -1 && RotorCmd != lastRotorCmd )
			{
				int mrt = m_params[MOTOR_RUNNING_TIMEOUT]; // in seconds!
				/* HDSatelit (lib/dvb/hdsrotire.h): on the branch without current measurement (and without Unicable),
				   the motor rotates at 18 V when the move is not 0 degrees; here: where the antenna starts, how far it has to travel,
				   and, towards a 13 V target, how long 18 V is held (capped lower with mrt). The measurement branch uses nothing. */
				hdsrotire::Plan hds_plan;
				int hds_proba = hdsrotire::PROBA_NECERUTA;
				int hds_slot = ((eDVBFrontend*)&frontend)->getSlotID();
				if (!rotor_param.m_inputpower_parameters.m_use && !is_unicable)
				{
					int hds_radacina = ((eDVBFrontend*)sec_fe)->getSlotID();
					bool hds_zona_ok = hds_radacina >= 0 && hds_radacina < HDS_MAX_ROTOR_SLOTS;
					hdsrotire::Zona hds_fara_zona;
					hdsrotire::Loc hds_loc = hdsrotire::loc(rotor_param.m_gotoxx_parameters.m_latitude,
						rotor_param.m_gotoxx_parameters.m_la_direction == eDVBSatelliteRotorParameters::SOUTH,
						rotor_param.m_gotoxx_parameters.m_longitude,
						rotor_param.m_gotoxx_parameters.m_lo_direction == eDVBSatelliteRotorParameters::WEST);
					hds_plan = hdsrotire::planifica((int)curRotorPos, sat.orbital_position, voltage == VOLTAGE(18) ? 1 : 0,
						hds_loc, hdsModelMotor(hds_slot, hds_radacina), hds_zona_ok ? s_hds_zona[hds_radacina] : hds_fara_zona);
					if (useGotoXX && hds_plan.plecare == hdsrotire::PLECARE_ZONA &&
						hds_zona_ok && s_hds_zona[hds_radacina].motor)
					{
						// After an interrupted move, allow travel from the farthest possible
						// motor angle at the slowest supported speed, then a full lock window.
						const double travel = hdsrotire::MARJA * hds_plan.grade / hdsrotire::VITEZA_MIN
							+ hdsrotire::REZERVA_MS / 1000.0;
						const int limit = static_cast<int>(travel) + 1 + hdsrotire::BUCLA_MIN_S;
						if (limit < mrt)
							mrt = limit;
					}
					if (!simulate && hds_zona_ok)
						s_hds_zona[hds_radacina] = hdsrotire::zonaDupa((int)curRotorPos, sat.orbital_position, hds_loc,
							s_hds_zona[hds_radacina]);
					/* unknown departure towards a 13 V target: first the target signal with antenna in place, only if
					   the transponder has no twin on another motor satellite (lib/dvb/hdsrotire.h) */
					if (hdsrotire::probaPosibila(hds_plan))
					{
						int hds_geaman = hdsrotire::areGeaman(hdsTranspondereMotor(hds_slot, hds_radacina), sat.orbital_position,
							sat.polarisation, (int)sat.frequency, (int)sat.symbol_rate);
						hds_proba = hds_geaman == 0 ? hdsrotire::PROBA_FACUTA
							: (hds_geaman > 0 ? hdsrotire::PROBA_GEAMAN : hdsrotire::PROBA_FARA_LISTA);
					}
				}
				eSecCommand::pair compare;
				if (!send_mask && !is_unicable)
				{
					compare.steps = +3;
					compare.tone = iDVBFrontend::toneOff;
					sec_sequence.push_back( eSecCommand(eSecCommand::IF_TONE_GOTO, compare) );
					sec_sequence.push_back( eSecCommand(eSecCommand::SET_TONE, iDVBFrontend::toneOff) );
					sec_sequence.push_back( eSecCommand(eSecCommand::SLEEP, m_params[DELAY_AFTER_CONT_TONE_DISABLE_BEFORE_DISEQC]) );

					compare.voltage = iDVBFrontend::voltageOff;
					compare.steps = +4;
					// the next is a check if voltage is switched off.. then we first set a voltage :)
					// else we set voltage after all diseqc stuff..
					sec_sequence.push_back( eSecCommand(eSecCommand::IF_NOT_VOLTAGE_GOTO, compare) );

					if (rotor_param.m_inputpower_parameters.m_use)
						sec_sequence.push_back( eSecCommand(eSecCommand::SET_VOLTAGE, VOLTAGE(18)) ); // set 18V for measure input power
					else if (hds_plan.pe18 && !diseqc13V)
						sec_sequence.push_back( eSecCommand(eSecCommand::SET_VOLTAGE, VOLTAGE(18)) ); // HDSatelit (motor-18v): motor at 18 V
					else
						sec_sequence.push_back( eSecCommand(eSecCommand::SET_VOLTAGE, VOLTAGE(13)) ); // in normal mode start turning with 13V

					sec_sequence.push_back( eSecCommand(eSecCommand::SLEEP, m_params[DELAY_AFTER_ENABLE_VOLTAGE_BEFORE_MOTOR_CMD]) ); // wait 750ms when voltage was disabled
					sec_sequence.push_back( eSecCommand(eSecCommand::GOTO, +9) );  // no need to send stop rotor cmd and recheck voltage
				}
				else
					sec_sequence.push_back( eSecCommand(eSecCommand::SLEEP, m_params[DELAY_BETWEEN_SWITCH_AND_MOTOR_CMD]) ); // wait 700ms when diseqc changed

				eDVBDiseqcCommand diseqc;
				memset(diseqc.data, 0, MAX_DISEQC_LENGTH);
				diseqc.len = 3;
				diseqc.data[0] = 0xE0;
				diseqc.data[1] = 0x31;	// positioner
				diseqc.data[2] = 0x60;	// stop
				sec_sequence.push_back( eSecCommand(eSecCommand::IF_ROTORPOS_VALID_GOTO, +5) );
				sec_sequence.push_back( eSecCommand(eSecCommand::SEND_DISEQC, diseqc) );
				sec_sequence.push_back( eSecCommand(eSecCommand::SLEEP, 50) );
				sec_sequence.push_back( eSecCommand(eSecCommand::SEND_DISEQC, diseqc) );
				// wait 150msec after send rotor stop cmd
				sec_sequence.push_back( eSecCommand(eSecCommand::SLEEP, m_params[DELAY_AFTER_MOTOR_STOP_CMD]) );

				diseqc.data[0] = 0xE0;
				diseqc.data[1] = 0x31;		// positioner
				if ( useGotoXX )
				{
					diseqc.len = 5;
					diseqc.data[2] = 0x6E;	// drive to angular position
					diseqc.data[3] = ((RotorCmd & 0xFF00) / 0x100);
					diseqc.data[4] = RotorCmd & 0xFF;
				}
				else
				{
					diseqc.len = 4;
					diseqc.data[2] = 0x6B;	// goto stored sat position
					diseqc.data[3] = RotorCmd;
					diseqc.data[4] = 0x00;
				}

			// use measure rotor input power to detect motor state
				if ( rotor_param.m_inputpower_parameters.m_use)
				{
					bool turn_fast = need_turn_fast(rotor_param.m_inputpower_parameters.m_turning_speed) && !is_unicable;
					eSecCommand::rotor cmd;
					eSecCommand::pair compare;
					if (turn_fast)
						compare.voltage = VOLTAGE(18);
					else
						compare.voltage = VOLTAGE(13);
					compare.steps = +3;
					sec_sequence.push_back( eSecCommand(eSecCommand::IF_VOLTAGE_GOTO, compare) );
					sec_sequence.push_back( eSecCommand(eSecCommand::SET_VOLTAGE, compare.voltage) );
			// measure idle power values
					compare.steps = -2;
					if (turn_fast) {
						sec_sequence.push_back( eSecCommand(eSecCommand::SLEEP, m_params[DELAY_AFTER_VOLTAGE_CHANGE_BEFORE_MEASURE_IDLE_INPUTPOWER]) );  // wait 150msec after voltage change
						sec_sequence.push_back( eSecCommand(eSecCommand::MEASURE_IDLE_INPUTPOWER, 1) );
						compare.val = 1;
						sec_sequence.push_back( eSecCommand(eSecCommand::IF_MEASURE_IDLE_WAS_NOT_OK_GOTO, compare) );
						sec_sequence.push_back( eSecCommand(eSecCommand::SET_VOLTAGE, VOLTAGE(13)) );
					}
					sec_sequence.push_back( eSecCommand(eSecCommand::SLEEP, m_params[DELAY_AFTER_VOLTAGE_CHANGE_BEFORE_MEASURE_IDLE_INPUTPOWER]) );  // wait 150msec before measure
					sec_sequence.push_back( eSecCommand(eSecCommand::MEASURE_IDLE_INPUTPOWER, 0) );
					compare.val = 0;
					sec_sequence.push_back( eSecCommand(eSecCommand::IF_MEASURE_IDLE_WAS_NOT_OK_GOTO, compare) );
			////////////////////////////
					sec_sequence.push_back( eSecCommand(eSecCommand::SET_ROTOR_DISEQC_RETRYS, m_params[MOTOR_COMMAND_RETRIES]) );  // 2 retries
					sec_sequence.push_back( eSecCommand(eSecCommand::INVALIDATE_CURRENT_ROTORPARMS) );
					sec_sequence.push_back( eSecCommand(eSecCommand::SEND_DISEQC, diseqc) );
					sec_sequence.push_back( eSecCommand(eSecCommand::SET_TIMEOUT, 40) );  // 2 seconds rotor start timout
			// rotor start loop
					sec_sequence.push_back( eSecCommand(eSecCommand::SLEEP, 50) );  // 50msec delay
					sec_sequence.push_back( eSecCommand(eSecCommand::MEASURE_RUNNING_INPUTPOWER) );
					cmd.direction=1;  // check for running rotor
					cmd.deltaA=rotor_param.m_inputpower_parameters.m_delta;
					cmd.steps=+5;
					cmd.okcount=0;
					sec_sequence.push_back( eSecCommand(eSecCommand::IF_INPUTPOWER_DELTA_GOTO, cmd ) );  // check if rotor has started
					sec_sequence.push_back( eSecCommand(eSecCommand::IF_TIMEOUT_GOTO, +2 ) );  // timeout .. we assume now the rotor is already at the correct position
					sec_sequence.push_back( eSecCommand(eSecCommand::GOTO, -4) );  // goto loop start
					sec_sequence.push_back( eSecCommand(eSecCommand::IF_NO_MORE_ROTOR_DISEQC_RETRYS_GOTO, turn_fast ? 10 : 9 ) );  // timeout .. we assume now the rotor is already at the correct position	
					sec_sequence.push_back( eSecCommand(eSecCommand::GOTO, -8) );  // goto loop start
			////////////////////
					sec_sequence.push_back( eSecCommand(eSecCommand::SET_ROTOR_MOVING) );
					if (turn_fast)
						sec_sequence.push_back( eSecCommand(eSecCommand::SET_VOLTAGE, VOLTAGE(18)) );
					sec_sequence.push_back( eSecCommand(eSecCommand::SET_TIMEOUT, mrt*20) );  // mrt is in seconds... our SLEEP time is 50ms.. so * 20
			// rotor running loop
					sec_sequence.push_back( eSecCommand(eSecCommand::SLEEP, 50) );  // wait 50msec
					sec_sequence.push_back( eSecCommand(eSecCommand::MEASURE_RUNNING_INPUTPOWER) );
					cmd.direction=0;  // check for stopped rotor
					cmd.steps=+3;
					sec_sequence.push_back( eSecCommand(eSecCommand::IF_INPUTPOWER_DELTA_GOTO, cmd ) );
					sec_sequence.push_back( eSecCommand(eSecCommand::IF_TIMEOUT_GOTO, +2 ) );  // timeout ? this should never happen
					sec_sequence.push_back( eSecCommand(eSecCommand::GOTO, -4) );  // running loop start
			/////////////////////
					sec_sequence.push_back( eSecCommand(eSecCommand::UPDATE_CURRENT_ROTORPARAMS) );
					sec_sequence.push_back( eSecCommand(eSecCommand::SET_ROTOR_STOPPED) );
				}
			// use normal motor turning mode
				else
				{
					if (curRotorPos != -1)
					{
						mrt = abs(curRotorPos - sat.orbital_position);
						if (mrt > 1800)
							mrt = 3600 - mrt;
						if (mrt % 10)
							mrt += 10; // round a little bit
						mrt *= 2000;  // (we assume a very slow rotor with just 0.5 degree per second here)
						mrt /= 10000;
						mrt += 3; // a little bit overhead
						// Stored positions can be farther apart mechanically than in orbit.
						// At 18 V the lock loop runs during travel. At 13 V it gets its
						// own minimum window after the hold in secventaFaraMasurare.
						if (!useGotoXX && hds_plan.pe18)
						{
							const int travel = (hds_plan.drum_ms + 999) / 1000;
							const int required = travel + (hds_plan.tinta18 ? 3 : 0);
							const int limit = m_params[MOTOR_RUNNING_TIMEOUT];
							if (required > mrt && limit > mrt)
								mrt = required < limit ? required : limit;
						}
					}
					doSetVoltageToneFrontend=false;
					doSetFrontend=false;
					/* HDSatelit (lib/dvb/hdsrotire.h): same sequence, with motor at 18 V when the move is not 0
					   degrees; towards a 13 V target, 18 V is held for the duration of the estimated move, then target voltage, tone, and
					   signal loop. Without 18 V (0 degrees) the sequence is exactly the previous one. */
					hdsrotire::plafoneaza(hds_plan, mrt);
					hdsrotire::Secventa hds_s;
					hds_s.comanda = &diseqc;
					hds_s.v13 = VOLTAGE(13);
					hds_s.v18 = VOLTAGE(18);
					hds_s.tensiune = voltage;
					hds_s.ton = tone;
					hds_s.diseqc13v = diseqc13V ? 1 : 0;
					hds_s.dupa_tensiune_ms = m_params[DELAY_AFTER_VOLTAGE_CHANGE_BEFORE_MOTOR_CMD];
					hds_s.dupa_diseqc_ms = m_params[DELAY_AFTER_LAST_DISEQC_CMD];
					hds_s.dupa_ton_ms = m_params[DELAY_AFTER_FINAL_CONT_TONE_CHANGE];
					hds_s.mrt_s = mrt;
					hds_s.tunetimeout = tunetimeout;
					hds_s.proba = hds_proba == hdsrotire::PROBA_FACUTA ? 1 : 0;
					hds_s.dupa_ton_oprit_ms = m_params[DELAY_AFTER_CONT_TONE_DISABLE_BEFORE_DISEQC];
					int hds_total_s = hdsrotire::secventaFaraMasurare(sec_sequence, hds_s, hds_plan);
					eDebug("set rotor timeout to %d seconds", mrt);
					if (hds_plan.pe18)
						eDebugNoSimulate("[SEC] hds motor pe 18 V: %.1f grade (plecare %d), tinta pe %d V, 18 V tinut %d ms, timpul maxim %d s, proba %d",
							hds_plan.grade, hds_plan.plecare, hds_plan.tinta18 ? 18 : 13, hds_plan.tinere_ms, hds_total_s, hds_proba);
					if (!simulate)
					{
						/* motor trace: rotation voltage enters the motor command row */
						hdsurma::Acordare &hds_r = ((eDVBFrontend*)&frontend)->hdsAcordare();
						hds_r.rotire_tensiune = hds_plan.pe18 ? 18 : 13;
						hds_r.rotire_tinta = voltage == VOLTAGE(18) ? 18 : 13;
						hds_r.rotire_plan_ms = (hds_plan.pe18 && !hds_plan.tinta18) ? hds_plan.tinere_ms : 0;
						hds_r.rotire_grade_zecimi = (int)(hds_plan.grade * 10.0 + 0.5);
						hds_r.rotire_plecare = hds_plan.plecare;
						hds_r.rotire_proba = hds_proba;
					}
					mrt = hds_total_s;
				}
				sec_fe->setData(eDVBFrontend::NEW_ROTOR_CMD, RotorCmd);
				sec_fe->setData(eDVBFrontend::NEW_ROTOR_POS, sat.orbital_position);
				/* HDSatelit: here we know everything the rotation screen needs: where we start
				   (curRotorPos, last confirmed position, -1 if none confirmed since startup), where we are
				   going, what command we placed on the wire, and what sec.cpp gives as maximum time.
				   Nothing is logged for simulated frontends, so a simple allocation check does not
				   erase information about a true movement in progress. */
				if (!simulate)
					hdsNoteRotorMovement(((eDVBFrontend*)&frontend)->getSlotID(), curRotorPos, sat.orbital_position, RotorCmd, useGotoXX ? 1 : 0, mrt);
				/* HDSatelit: how long 18 V is held after the command, for the trace and for Components/HdsMotorViteza.py
				   (an arrival held by 18 V does not tell motor speed) */
				if (!simulate && hds_slot >= 0 && hds_slot < HDS_MAX_ROTOR_SLOTS)
				{
					m_hds_rotor[hds_slot].root = hds_root;
					m_hds_rotor[hds_slot].lnb = lnb_idx;
					m_hds_rotor[hds_slot].measured = rotor_param.m_inputpower_parameters.m_use;
					m_hds_rotor[hds_slot].tinere_ms = (hds_plan.pe18 && !hds_plan.tinta18) ? hds_plan.tinere_ms : 0;
				}
			}

			if (doSetVoltageToneFrontend && !is_unicable)
			{
				eSecCommand::pair compare;
				compare.voltage = voltage;
				compare.steps = +3;
				sec_sequence.push_back( eSecCommand(eSecCommand::IF_VOLTAGE_GOTO, compare) ); // voltage already correct ?
				sec_sequence.push_back( eSecCommand(eSecCommand::SET_VOLTAGE, voltage) );
				sec_sequence.push_back( eSecCommand(eSecCommand::SLEEP, m_params[DELAY_AFTER_FINAL_VOLTAGE_CHANGE]) );
				compare.tone = tone;
				sec_sequence.push_back( eSecCommand(eSecCommand::IF_TONE_GOTO, compare) );
				sec_sequence.push_back( eSecCommand(eSecCommand::SET_TONE, tone) );
				sec_sequence.push_back( eSecCommand(eSecCommand::SLEEP, m_params[DELAY_AFTER_FINAL_CONT_TONE_CHANGE]) );
			}

			sec_sequence.push_back( eSecCommand(eSecCommand::UPDATE_CURRENT_SWITCHPARMS) );

			if (doSetFrontend)
			{
				sec_sequence.push_back( eSecCommand(eSecCommand::START_TUNE_TIMEOUT, tunetimeout) );
				sec_sequence.push_back( eSecCommand(eSecCommand::SET_FRONTEND, 1) );
			}

			sec_sequence.push_front( eSecCommand(eSecCommand::SET_POWER_LIMITING_MODE, eSecCommand::modeStatic) );
			sec_sequence.push_back( eSecCommand(eSecCommand::SLEEP, 500) );
			sec_sequence.push_back( eSecCommand(eSecCommand::SET_POWER_LIMITING_MODE, eSecCommand::modeDynamic) );

			frontend.setSecSequence(sec_sequence);

			return 0;
		}
	}
	eDebugNoSimulate("found no useable satellite configuration for %s freq %d%s %s on orbital position (%d)",
		sat.system ? "DVB-S2" : "DVB-S",
		sat.frequency,
		sat.polarisation == eDVBFrontendParametersSatellite::Polarisation_Horizontal ? "H" :
			sat.polarisation == eDVBFrontendParametersSatellite::Polarisation_Vertical ? "V" :
			sat.polarisation == eDVBFrontendParametersSatellite::Polarisation_CircularLeft ? "CL" : "CR",
		sat.modulation == eDVBFrontendParametersSatellite::Modulation_Auto ? "AUTO" :
			sat.modulation == eDVBFrontendParametersSatellite::Modulation_QPSK ? "QPSK" :
			sat.modulation == eDVBFrontendParametersSatellite::Modulation_8PSK ? "8PSK" : "QAM16",
		sat.orbital_position );
	return -1;
}

void eDVBSatelliteEquipmentControl::prepareTurnOffSatCR(iDVBFrontend &frontend, int satcr)
{
	eSecCommandList sec_sequence;
	hdsunicable::Comanda oprire;
	if (!hdsunicable::opreste(satcr, oprire))
		return;

	// check if voltage is disabled
	eSecCommand::pair compare;
	compare.steps = +9;	//only close frontend
	compare.voltage = iDVBFrontend::voltageOff;

	sec_sequence.push_back( eSecCommand(eSecCommand::IF_VOLTAGE_GOTO, compare) );
	sec_sequence.push_back( eSecCommand(eSecCommand::SET_VOLTAGE, iDVBFrontend::voltage13) );
	sec_sequence.push_back( eSecCommand(eSecCommand::SLEEP, m_params[DELAY_AFTER_ENABLE_VOLTAGE_BEFORE_SWITCH_CMDS]) );

	sec_sequence.push_back( eSecCommand(eSecCommand::SET_VOLTAGE, iDVBFrontend::voltage18_5) );
	sec_sequence.push_back( eSecCommand(eSecCommand::SET_TONE, iDVBFrontend::toneOff) );
	/* UNI1: same timings as for the tuning command (lib/dvb/hdsunicable.h) */
	sec_sequence.push_back( eSecCommand(eSecCommand::SLEEP, hdsunicable::pauza18V(m_params[DELAY_AFTER_VOLTAGE_CHANGE_BEFORE_SWITCH_CMDS])) );

	eDVBDiseqcCommand diseqc;
	memset(diseqc.data, 0, MAX_DISEQC_LENGTH);
	diseqc.len = oprire.len;
	memcpy(diseqc.data, oprire.data, oprire.len);

	sec_sequence.push_back( eSecCommand(eSecCommand::SEND_DISEQC, diseqc) );
	sec_sequence.push_back( eSecCommand(eSecCommand::SLEEP, hdsunicable::pauzaDupaComanda(m_params[DELAY_AFTER_LAST_DISEQC_CMD])) );
	sec_sequence.push_back( eSecCommand(eSecCommand::SET_VOLTAGE, iDVBFrontend::voltage13) );
	sec_sequence.push_back( eSecCommand(eSecCommand::DELAYED_CLOSE_FRONTEND) );

	frontend.setSecSequence(sec_sequence);
}

RESULT eDVBSatelliteEquipmentControl::clear()
{
	eSecDebug("eDVBSatelliteEquipmentControl::clear()");
	for (int i=0; i <= m_lnbidx; ++i)
	{
		m_lnbs[i].m_satellites.clear();
		m_lnbs[i].m_slot_mask = 0;
		m_lnbs[i].m_lof_by_polarisation = false;
		m_lnbs[i].m_prio = -1; // auto
		m_lnbs[i].SatCR_format = hdsunicable::EN50494;
		m_lnbs[i].SatCR_pin = -1;
		m_lnbs[i].SatCR_position = 0;
		m_lnbs[i].SatCR_positions = 1;
		m_lnbs[i].SatCR_idx = -1;
		m_lnbs[i].LNBNum = 1;
	}
	m_lnbidx=-1;

	m_not_linked_slot_mask=0;

	/* HDSatelit: positions are forgotten below, and antenna location may change: no zone */
	for (int i = 0; i < HDS_MAX_ROTOR_SLOTS; ++i)
	{
		m_hds_rotor[i].lnb = -1;
		s_hds_zona[i] = hdsrotire::Zona();
		for (int j = 0; j < 2; ++j)
			s_hds_motoare[j][i] = hdsmotorpozitie::Memorie<hdsrotire::Zona>();
	}

	//reset some tuner configuration
	for (eSmartPtrList<eDVBRegisteredFrontend>::iterator it(m_avail_frontends.begin()); it != m_avail_frontends.end(); ++it)
	{
		it->m_frontend->setData(eDVBFrontend::SATPOS_DEPENDS_PTR, -1);
		it->m_frontend->setData(eDVBFrontend::LINKED_PREV_PTR, -1);
		it->m_frontend->setData(eDVBFrontend::LINKED_NEXT_PTR, -1);
		it->m_frontend->setData(eDVBFrontend::ROTOR_POS, -1);
		it->m_frontend->setData(eDVBFrontend::ROTOR_CMD, -1);
		it->m_frontend->setData(eDVBFrontend::SATCR, -1);
	}

	for (eSmartPtrList<eDVBRegisteredFrontend>::iterator it(m_avail_simulate_frontends.begin()); it != m_avail_simulate_frontends.end(); ++it)
	{
		it->m_frontend->setData(eDVBFrontend::SATPOS_DEPENDS_PTR, -1);
		it->m_frontend->setData(eDVBFrontend::LINKED_PREV_PTR, -1);
		it->m_frontend->setData(eDVBFrontend::LINKED_NEXT_PTR, -1);
		it->m_frontend->setData(eDVBFrontend::ROTOR_POS, -1);
		it->m_frontend->setData(eDVBFrontend::ROTOR_CMD, -1);
		it->m_frontend->setData(eDVBFrontend::SATCR, -1);
	}

	return 0;
}

/* LNB Specific Parameters */
RESULT eDVBSatelliteEquipmentControl::addLNB()
{
	if ( (m_lnbidx+1) < (int)(sizeof(m_lnbs) / sizeof(eDVBSatelliteLNBParameters)))
		m_curSat=m_lnbs[++m_lnbidx].m_satellites.end();
	else
	{
		eDebug("no more LNB free... cnt is %d", m_lnbidx);
		return -ENOSPC;
	}
	eSecDebug("eDVBSatelliteEquipmentControl::addLNB(%d)", m_lnbidx);
	m_lnbs[m_lnbidx].m_lof_by_polarisation = false;
	return 0;
}

RESULT eDVBSatelliteEquipmentControl::setLNBSlotMask(int slotmask)
{
	eSecDebug("eDVBSatelliteEquipmentControl::setLNBSlotMask(%d)", slotmask);
	if ( currentLNBValid() )
		m_lnbs[m_lnbidx].m_slot_mask = slotmask;
	else
		return -ENOENT;
	return 0;
}

RESULT eDVBSatelliteEquipmentControl::setLNBLOFL(int lofl)
{
	eSecDebug("eDVBSatelliteEquipmentControl::setLNBLOFL(%d)", lofl);
	if ( currentLNBValid() )
		m_lnbs[m_lnbidx].m_lof_lo = lofl;
	else
		return -ENOENT;
	return 0;
}

RESULT eDVBSatelliteEquipmentControl::setLNBLOFH(int lofh)
{
	eSecDebug("eDVBSatelliteEquipmentControl::setLNBLOFH(%d)", lofh);
	if ( currentLNBValid() )
		m_lnbs[m_lnbidx].m_lof_hi = lofh;
	else
		return -ENOENT;
	return 0;
}

RESULT eDVBSatelliteEquipmentControl::setLNBThreshold(int threshold)
{
	eSecDebug("eDVBSatelliteEquipmentControl::setLNBThreshold(%d)", threshold);
	if ( currentLNBValid() )
		m_lnbs[m_lnbidx].m_lof_threshold = threshold;
	else
		return -ENOENT;
	return 0;
}

RESULT eDVBSatelliteEquipmentControl::setLNBLofByPolarisation(bool enabled)
{
	if (!currentLNBValid())
		return -ENOENT;
	m_lnbs[m_lnbidx].m_lof_by_polarisation = enabled;
	return 0;
}

RESULT eDVBSatelliteEquipmentControl::setLNBLofByPolarisationMode(int enabled)
{
	if (!currentLNBValid())
		return -ENOENT;
	if (enabled < 0 || enabled > 2)
		return -EINVAL;
	m_lnbs[m_lnbidx].m_lof_by_polarisation = enabled;
	return 0;
}

RESULT eDVBSatelliteEquipmentControl::setLNBIncreasedVoltage(bool onoff)
{
	eSecDebug("eDVBSatelliteEquipmentControl::setLNBIncreasedVoltage(%d)", onoff);
	if ( currentLNBValid() )
		m_lnbs[m_lnbidx].m_increased_voltage = onoff;
	else
		return -ENOENT;
	return 0;
}

RESULT eDVBSatelliteEquipmentControl::setLNBPrio(int prio)
{
	eSecDebug("eDVBSatelliteEquipmentControl::setLNBPrio(%d)", prio);
	if ( currentLNBValid() )
		m_lnbs[m_lnbidx].m_prio = prio;
	else
		return -ENOENT;
	return 0;
}

RESULT eDVBSatelliteEquipmentControl::setLNBNum(int LNBNum)
{
	eSecDebug("eDVBSatelliteEquipmentControl::setLNBNum(%d)", LNBNum);
	if(!((LNBNum >= 1) && (LNBNum <= MAX_LNBNUM)))
		return -EPERM;
	if ( currentLNBValid() )
		m_lnbs[m_lnbidx].LNBNum = LNBNum;
	else
		return -ENOENT;
	return 0;
}

/* DiSEqC Specific Parameters */
RESULT eDVBSatelliteEquipmentControl::setDiSEqCMode(int diseqcmode)
{
	eSecDebug("eDVBSatelliteEquipmentControl::setDiSEqcMode(%d)", diseqcmode);
	if ( currentLNBValid() )
		m_lnbs[m_lnbidx].m_diseqc_parameters.m_diseqc_mode = (eDVBSatelliteDiseqcParameters::t_diseqc_mode)diseqcmode;
	else
		return -ENOENT;
	return 0;
}

RESULT eDVBSatelliteEquipmentControl::setToneburst(int toneburst)
{
	eSecDebug("eDVBSatelliteEquipmentControl::setToneburst(%d)", toneburst);
	if ( currentLNBValid() )
		m_lnbs[m_lnbidx].m_diseqc_parameters.m_toneburst_param = (eDVBSatelliteDiseqcParameters::t_toneburst_param)toneburst;
	else
		return -ENOENT;
	return 0;
}

RESULT eDVBSatelliteEquipmentControl::setRepeats(int repeats)
{
	eSecDebug("eDVBSatelliteEquipmentControl::setRepeats(%d)", repeats);
	if ( currentLNBValid() )
		m_lnbs[m_lnbidx].m_diseqc_parameters.m_repeats=repeats;
	else
		return -ENOENT;
	return 0;
}

RESULT eDVBSatelliteEquipmentControl::setCommittedCommand(int command)
{
	eSecDebug("eDVBSatelliteEquipmentControl::setCommittedCommand(%d)", command);
	if ( currentLNBValid() )
		m_lnbs[m_lnbidx].m_diseqc_parameters.m_committed_cmd=command;
	else
		return -ENOENT;
	return 0;
}

RESULT eDVBSatelliteEquipmentControl::setUncommittedCommand(int command)
{
	eSecDebug("eDVBSatelliteEquipmentControl::setUncommittedCommand(%d)", command);
	if ( currentLNBValid() )
		m_lnbs[m_lnbidx].m_diseqc_parameters.m_uncommitted_cmd = command;
	else
		return -ENOENT;
	return 0;
}

RESULT eDVBSatelliteEquipmentControl::setCommandOrder(int order)
{
	eSecDebug("eDVBSatelliteEquipmentControl::setCommandOrder(%d)", order);
	if ( currentLNBValid() )
		m_lnbs[m_lnbidx].m_diseqc_parameters.m_command_order=order;
	else
		return -ENOENT;
	return 0;
}

RESULT eDVBSatelliteEquipmentControl::setFastDiSEqC(bool onoff)
{
	eSecDebug("eDVBSatelliteEquipmentControl::setFastDiSEqc(%d)", onoff);
	if ( currentLNBValid() )
		m_lnbs[m_lnbidx].m_diseqc_parameters.m_use_fast=onoff;
	else
		return -ENOENT;
	return 0;
}

RESULT eDVBSatelliteEquipmentControl::setSeqRepeat(bool onoff)
{
	eSecDebug("eDVBSatelliteEquipmentControl::setSeqRepeat(%d)", onoff);
	if ( currentLNBValid() )
		m_lnbs[m_lnbidx].m_diseqc_parameters.m_seq_repeat = onoff;
	else
		return -ENOENT;
	return 0;
}

/* Rotor Specific Parameters */
RESULT eDVBSatelliteEquipmentControl::setLongitude(float longitude)
{
	eSecDebug("eDVBSatelliteEquipmentControl::setLongitude(%f)", longitude);
	if ( currentLNBValid() )
		m_lnbs[m_lnbidx].m_rotor_parameters.m_gotoxx_parameters.m_longitude=longitude;
	else
		return -ENOENT;
	return 0;
}

RESULT eDVBSatelliteEquipmentControl::setLatitude(float latitude)
{
	eSecDebug("eDVBSatelliteEquipmentControl::setLatitude(%f)", latitude);
	if ( currentLNBValid() )
		m_lnbs[m_lnbidx].m_rotor_parameters.m_gotoxx_parameters.m_latitude=latitude;
	else
		return -ENOENT;
	return 0;
}

RESULT eDVBSatelliteEquipmentControl::setLoDirection(int direction)
{
	eSecDebug("eDVBSatelliteEquipmentControl::setLoDirection(%d)", direction);
	if ( currentLNBValid() )
		m_lnbs[m_lnbidx].m_rotor_parameters.m_gotoxx_parameters.m_lo_direction=direction;
	else
		return -ENOENT;
	return 0;
}

RESULT eDVBSatelliteEquipmentControl::setLaDirection(int direction)
{
	eSecDebug("eDVBSatelliteEquipmentControl::setLaDirection(%d)", direction);
	if ( currentLNBValid() )
		m_lnbs[m_lnbidx].m_rotor_parameters.m_gotoxx_parameters.m_la_direction=direction;
	else
		return -ENOENT;
	return 0;
}

RESULT eDVBSatelliteEquipmentControl::setUseInputpower(bool onoff)
{
	eSecDebug("eDVBSatelliteEquipmentControl::setUseInputpower(%d)", onoff);
	if ( currentLNBValid() )
		m_lnbs[m_lnbidx].m_rotor_parameters.m_inputpower_parameters.m_use=onoff;
	else
		return -ENOENT;
	return 0;
}

RESULT eDVBSatelliteEquipmentControl::setInputpowerDelta(int delta)
{
	eSecDebug("eDVBSatelliteEquipmentControl::setInputpowerDelta(%d)", delta);
	if ( currentLNBValid() )
		m_lnbs[m_lnbidx].m_rotor_parameters.m_inputpower_parameters.m_delta=delta;
	else
		return -ENOENT;
	return 0;
}

/* Unicable Specific Parameters */
RESULT eDVBSatelliteEquipmentControl::setLNBSatCR(int SatCR_idx)
{
	eSecDebug("eDVBSatelliteEquipmentControl::setLNBSatCR(%d)", SatCR_idx);
	if (!currentLNBValid())
		return -ENOENT;
	int limita = m_lnbs[m_lnbidx].SatCR_format == hdsunicable::EN50607 ? MAX_SATCR : 8;
	if (SatCR_idx < -1 || SatCR_idx >= limita)
		return -EPERM;
	m_lnbs[m_lnbidx].SatCR_idx = SatCR_idx;
	return 0;
}

RESULT eDVBSatelliteEquipmentControl::setLNBSatCRvco(int SatCRvco)
{
	eSecDebug("eDVBSatelliteEquipmentControl::setLNBSatCRvco(%d)", SatCRvco);
	if (!currentLNBValid())
		return -ENOENT;
	if(!((SatCRvco >= 950*1000) && (SatCRvco <= 2150*1000)))
		return -EPERM;
	if (!hdsunicable::valid(m_lnbs[m_lnbidx].SatCR_format,
		m_lnbs[m_lnbidx].SatCR_idx, m_lnbs[m_lnbidx].SatCR_pin))
		return -ENOENT;
	m_lnbs[m_lnbidx].SatCRvco = SatCRvco;
	return 0;
}

RESULT eDVBSatelliteEquipmentControl::setLNBSatCRpositions(int SatCR_positions)
{
	eSecDebug("eDVBSatelliteEquipmentControl::setLNBSatCRpositions(%d)", SatCR_positions);
	if (!currentLNBValid())
		return -ENOENT;
	int limita = m_lnbs[m_lnbidx].SatCR_format == hdsunicable::EN50607 ? 64 : 2;
	if (SatCR_positions < 1 || SatCR_positions > limita)
		return -EPERM;
	m_lnbs[m_lnbidx].SatCR_positions = SatCR_positions;
	return 0;
}

RESULT eDVBSatelliteEquipmentControl::setLNBSatCRformat(int format)
{
	if (!currentLNBValid())
		return -ENOENT;
	if (format != hdsunicable::EN50494 && format != hdsunicable::EN50607)
		return -EPERM;
	if (format == hdsunicable::EN50494 && (m_lnbs[m_lnbidx].SatCR_idx >= 8 ||
		m_lnbs[m_lnbidx].SatCR_positions > 2 || m_lnbs[m_lnbidx].SatCR_position > 2))
		return -EPERM;
	m_lnbs[m_lnbidx].SatCR_format = format;
	return 0;
}

RESULT eDVBSatelliteEquipmentControl::setLNBSatCRpin(int pin)
{
	if (!currentLNBValid())
		return -ENOENT;
	if (pin < -1 || pin > 255)
		return -EPERM;
	m_lnbs[m_lnbidx].SatCR_pin = pin;
	return 0;
}

RESULT eDVBSatelliteEquipmentControl::setLNBSatCRposition(int position)
{
	if (!currentLNBValid())
		return -ENOENT;
	int limita = m_lnbs[m_lnbidx].SatCR_format == hdsunicable::EN50607 ? 64 : 2;
	if (position < 0 || position > limita)
		return -EPERM;
	m_lnbs[m_lnbidx].SatCR_position = position;
	return 0;
}

RESULT eDVBSatelliteEquipmentControl::getLNBSatCRpositions()
{
	if ( currentLNBValid() )
		return m_lnbs[m_lnbidx].SatCR_positions;
	return -ENOENT;
}

RESULT eDVBSatelliteEquipmentControl::getLNBSatCR()
{
	if ( currentLNBValid() )
		return m_lnbs[m_lnbidx].SatCR_idx;
	return -ENOENT;
}

RESULT eDVBSatelliteEquipmentControl::getLNBSatCRvco()
{
	if ( currentLNBValid() )
		return m_lnbs[m_lnbidx].SatCRvco;
	return -ENOENT;
}

RESULT eDVBSatelliteEquipmentControl::getLNBSatCRformat()
{
	return currentLNBValid() ? m_lnbs[m_lnbidx].SatCR_format : -ENOENT;
}

RESULT eDVBSatelliteEquipmentControl::getLNBSatCRpin()
{
	return currentLNBValid() ? m_lnbs[m_lnbidx].SatCR_pin : -ENOENT;
}

RESULT eDVBSatelliteEquipmentControl::getLNBSatCRposition()
{
	return currentLNBValid() ? m_lnbs[m_lnbidx].SatCR_position : -ENOENT;
}

/* Satellite Specific Parameters */
RESULT eDVBSatelliteEquipmentControl::addSatellite(int orbital_position)
{
	eSecDebug("eDVBSatelliteEquipmentControl::addSatellite(%d)", orbital_position);
	if ( currentLNBValid() )
	{
		std::map<int, eDVBSatelliteSwitchParameters>::iterator it =
			m_lnbs[m_lnbidx].m_satellites.find(orbital_position);
		if ( it == m_lnbs[m_lnbidx].m_satellites.end() )
		{
			std::pair<std::map<int, eDVBSatelliteSwitchParameters>::iterator, bool > ret =
				m_lnbs[m_lnbidx].m_satellites.insert(
					std::pair<int, eDVBSatelliteSwitchParameters>(orbital_position, eDVBSatelliteSwitchParameters())
				);
			if ( ret.second )
				m_curSat = ret.first;
			else
				return -ENOMEM;
		}
		else
			return -EEXIST;
	}
	else
		return -ENOENT;
	return 0;
}

RESULT eDVBSatelliteEquipmentControl::setVoltageMode(int mode)
{
	eSecDebug("eDVBSatelliteEquipmentControl::setVoltageMode(%d)", mode);
	if ( currentLNBValid() && m_curSat != m_lnbs[m_lnbidx].m_satellites.end() )
		m_curSat->second.m_voltage_mode = (eDVBSatelliteSwitchParameters::t_voltage_mode)mode;
	else
		return -ENOENT;
	return 0;

}

RESULT eDVBSatelliteEquipmentControl::setToneMode(int mode)
{
	eSecDebug("eDVBSatelliteEquipmentControl::setToneMode(%d)", mode);
	if ( currentLNBValid() )
	{
		if ( m_curSat != m_lnbs[m_lnbidx].m_satellites.end() )
			m_curSat->second.m_22khz_signal = (eDVBSatelliteSwitchParameters::t_22khz_signal)mode;
		else
			return -EPERM;
	}
	else
		return -ENOENT;
	return 0;
}

RESULT eDVBSatelliteEquipmentControl::setRotorPosNum(int rotor_pos_num)
{
	eSecDebug("eDVBSatelliteEquipmentControl::setRotorPosNum(%d)", rotor_pos_num);
	// Zero is the angular calculation mark; memories have a single byte.
	if (rotor_pos_num < 0 || rotor_pos_num > 255)
		return -EINVAL;
	if ( currentLNBValid() )
	{
		if ( m_curSat != m_lnbs[m_lnbidx].m_satellites.end() )
			m_curSat->second.m_rotorPosNum=rotor_pos_num;
		else
			return -EPERM;
	}
	else
		return -ENOENT;
	return 0;
}

RESULT eDVBSatelliteEquipmentControl::setRotorTurningSpeed(int speed)
{
	eSecDebug("eDVBSatelliteEquipmentControl::setRotorTurningSpeed(%d)", speed);
	if ( currentLNBValid() )
		m_lnbs[m_lnbidx].m_rotor_parameters.m_inputpower_parameters.m_turning_speed = speed;
	else
		return -ENOENT;
	return 0;
}

struct sat_compare
{
	int orb_pos, lofl, lofh;
	sat_compare(int o, int lofl, int lofh)
		:orb_pos(o), lofl(lofl), lofh(lofh)
	{}
	sat_compare(const sat_compare &x)
		:orb_pos(x.orb_pos), lofl(x.lofl), lofh(x.lofh)
	{}
	bool operator < (const sat_compare & cmp) const
	{
		if (orb_pos == cmp.orb_pos)
		{
			if ( abs(lofl-cmp.lofl) < 200000 )
			{
				if (abs(lofh-cmp.lofh) < 200000)
					return false;
				return lofh<cmp.lofh;
			}
			return lofl<cmp.lofl;
		}
		return orb_pos < cmp.orb_pos;
	}
};

RESULT eDVBSatelliteEquipmentControl::setTunerLinked(int tu1, int tu2)
{
	eSecDebug("eDVBSatelliteEquipmentControl::setTunerLinked(%d, %d)", tu1, tu2);
	if (tu1 != tu2)
	{
		eDVBRegisteredFrontend *p1=NULL, *p2=NULL;
		eSmartPtrList<eDVBRegisteredFrontend>::iterator it(m_avail_frontends.begin());
		for (; it != m_avail_frontends.end(); ++it)
		{
			if (it->m_frontend->getSlotID() == tu1)
				p1 = *it;
			else if (it->m_frontend->getSlotID() == tu2)
				p2 = *it;
		}
		if (p1 && p2)
		{
			p1->m_frontend->setData(eDVBFrontend::LINKED_PREV_PTR, (long)p2);
			p2->m_frontend->setData(eDVBFrontend::LINKED_NEXT_PTR, (long)p1);
		}

		p1=p2=NULL;
		it=m_avail_simulate_frontends.begin();
		for (; it != m_avail_simulate_frontends.end(); ++it)
		{
			if (it->m_frontend->getSlotID() == tu1)
				p1 = *it;
			else if (it->m_frontend->getSlotID() == tu2)
				p2 = *it;
		}
		if (p1 && p2)
		{
			p1->m_frontend->setData(eDVBFrontend::LINKED_PREV_PTR, (long)p2);
			p2->m_frontend->setData(eDVBFrontend::LINKED_NEXT_PTR, (long)p1);
			return 0;
		}
	}
	return -1;
}

RESULT eDVBSatelliteEquipmentControl::setTunerDepends(int tu1, int tu2)
{
	eSecDebug("eDVBSatelliteEquipmentControl::setTunerDepends(%d, %d)", tu1, tu2);
	if (tu1 == tu2)
		return -1;

	eDVBRegisteredFrontend *p1=NULL, *p2=NULL;

	for (eSmartPtrList<eDVBRegisteredFrontend>::iterator it(m_avail_frontends.begin()); it != m_avail_frontends.end(); ++it)
	{
		if (it->m_frontend->getSlotID() == tu1)
			p1 = *it;
		else if (it->m_frontend->getSlotID() == tu2)
			p2 = *it;
	}
	if (p1 && p2)
	{
		p1->m_frontend->setData(eDVBFrontend::SATPOS_DEPENDS_PTR, (long)p2);
		p2->m_frontend->setData(eDVBFrontend::SATPOS_DEPENDS_PTR, (long)p1);
	}

	p1=p2=NULL;
	for (eSmartPtrList<eDVBRegisteredFrontend>::iterator it(m_avail_simulate_frontends.begin()); it != m_avail_simulate_frontends.end(); ++it)
	{
		if (it->m_frontend->getSlotID() == tu1)
			p1 = *it;
		else if (it->m_frontend->getSlotID() == tu2)
			p2 = *it;
	}
	if (p1 && p2)
	{
		p1->m_frontend->setData(eDVBFrontend::SATPOS_DEPENDS_PTR, (long)p2);
		p2->m_frontend->setData(eDVBFrontend::SATPOS_DEPENDS_PTR, (long)p1);
		return 0;
	}

	return -1;
}

void eDVBSatelliteEquipmentControl::setSlotNotLinked(int slot_no)
{
	eSecDebug("eDVBSatelliteEquipmentControl::setSlotNotLinked(%d)", slot_no);
	m_not_linked_slot_mask |= (1 << slot_no);
}

bool eDVBSatelliteEquipmentControl::isOrbitalPositionConfigured(int orbital_position)
{
	for (int i = 0; i <= m_lnbidx && i < (int)(sizeof(m_lnbs) / sizeof(m_lnbs[0])); ++i)
		if (m_lnbs[i].m_satellites.find(orbital_position) != m_lnbs[i].m_satellites.end())
			return true;
	return false;
}

bool eDVBSatelliteEquipmentControl::hdsVreunSatelitSetat()
{
	for (int i = 0; i <= m_lnbidx && i < (int)(sizeof(m_lnbs) / sizeof(m_lnbs[0])); ++i)
		if (!m_lnbs[i].m_satellites.empty())
			return true;
	return false;
}

bool eDVBSatelliteEquipmentControl::hdsSatelitCuMotor(const eDVBFrontendParametersSatellite &sat, iDVBFrontend *fe, int slot_mask)
{
	// A motor covering all positions can overlap an explicitly assigned fixed LNB.
	// Score the original request before restricting the retry to motor routes.
	int lnb = -1;
	return canTune(sat, fe, slot_mask, &lnb) && lnb >= 0 &&
		m_lnbs[lnb].m_diseqc_parameters.m_diseqc_mode == eDVBSatelliteDiseqcParameters::V1_2;
}

bool eDVBSatelliteEquipmentControl::isRotorMoving()
{
	return m_rotorMoving;
}

void eDVBSatelliteEquipmentControl::setRotorMoving(int slot_no, bool b)
{
	if (b)
		m_rotorMoving |= (1 << slot_no);
	else
		m_rotorMoving &= ~(1 << slot_no);
	/* HDSatelit: movement clock. We start when the frontend says the motor is actually spinning
	   (on the current measurement branch this happens only after current confirms start), and stop
	   when it says it ended. The record is kept after stopping, so the screen can show for another
	   couple of seconds that the antenna has arrived. */
	if (slot_no >= 0 && slot_no < HDS_MAX_ROTOR_SLOTS && m_hds_rotor[slot_no].valid)
	{
		if (b)
		{
			if (!m_hds_rotor[slot_no].start_ms)
				m_hds_rotor[slot_no].start_ms = hdsNowMs();
			m_hds_rotor[slot_no].stop_ms = 0;
			m_hds_rotor[slot_no].arrived = 0;
			/* 18 V hold starts together with movement */
			if (m_hds_rotor[slot_no].tinere_ms > 0 && !m_hds_rotor[slot_no].rotire)
				m_hds_rotor[slot_no].rotire = 1;
		}
		else
		{
			/* movement stopped during 18 V hold (zap, standby, Python shutdown) */
			if (m_hds_rotor[slot_no].rotire == 1)
			{
				m_hds_rotor[slot_no].rotire = 2;
				long hds_tinut = m_hds_rotor[slot_no].start_ms ? (long)(hdsNowMs() - m_hds_rotor[slot_no].start_ms) : -1;
				hdsurma::tensiuneRotire(slot_no, "intrerupta", m_hds_rotor[slot_no].tinere_ms, hds_tinut,
					m_hds_rotor[slot_no].to_orbital, -1, 0);
			}
			if (m_hds_rotor[slot_no].start_ms && !m_hds_rotor[slot_no].stop_ms)
				m_hds_rotor[slot_no].stop_ms = hdsNowMs();
		}
	}
}

/* --- HDSatelit: motor movement status, for TV screen and web route --- */

long long eDVBSatelliteEquipmentControl::hdsNowMs()
{
	struct timespec now;
	clock_gettime(CLOCK_MONOTONIC, &now);
	return (long long)now.tv_sec * 1000LL + now.tv_nsec / 1000000LL;
}

void eDVBSatelliteEquipmentControl::hdsNoteRotorMovement(int slot, int from_orbital, int to_orbital, int rotor_cmd, int uses_gotoxx, int seconds)
{
	if (slot < 0 || slot >= HDS_MAX_ROTOR_SLOTS)
		return;
	hdsRotorMove &m = m_hds_rotor[slot];
	m.valid = 1;
	m.root = m.lnb = -1;
	m.measured = false;
	m.from_orbital = from_orbital;
	m.to_orbital = to_orbital;
	m.rotor_cmd = rotor_cmd;
	m.uses_gotoxx = uses_gotoxx ? 1 : 0;
	m.seconds = seconds;
	m.start_ms = 0;
	m.stop_ms = 0;
	m.arrived = 0;
	m.tinere_ms = 0;
	m.rotire = 0;
}

/* HDSatelit: called by frontend.cpp at SET_ROTOR_STOPPED instead of setRotorMoving(slot, false). The flag is
   set only if the movement was ongoing just now (the stop is its own, not an older stop coming from another path). */
void eDVBSatelliteEquipmentControl::hdsNoteRotorArrived(int slot, int locked)
{
	if (slot < 0 || slot >= HDS_MAX_ROTOR_SLOTS)
		return;
	hdsRotorMove &m = m_hds_rotor[slot];
	bool in_mers = m.valid && m.start_ms && !m.stop_ms;
	setRotorMoving(slot, false);
	if (in_mers)
		m.arrived = locked ? 2 : 1;
}

int eDVBSatelliteEquipmentControl::hdsRotorArrived(int slot)
{
	if (!hdsRotorInfoValid(slot) || !m_hds_rotor[slot].stop_ms)
		return 0;
	return m_hds_rotor[slot].arrived;
}

int eDVBSatelliteEquipmentControl::hdsRotorMovingSlot()
{
	for (int slot = 0; slot < HDS_MAX_ROTOR_SLOTS; ++slot)
		if (m_rotorMoving & (1 << slot))
			return slot;
	return -1;
}

int eDVBSatelliteEquipmentControl::hdsRotorInfoValid(int slot)
{
	return (slot >= 0 && slot < HDS_MAX_ROTOR_SLOTS && m_hds_rotor[slot].valid) ? 1 : 0;
}

int eDVBSatelliteEquipmentControl::hdsRotorFromOrbital(int slot)
{
	return hdsRotorInfoValid(slot) ? m_hds_rotor[slot].from_orbital : -1;
}

int eDVBSatelliteEquipmentControl::hdsRotorToOrbital(int slot)
{
	return hdsRotorInfoValid(slot) ? m_hds_rotor[slot].to_orbital : -1;
}

int eDVBSatelliteEquipmentControl::hdsRotorCmd(int slot)
{
	return hdsRotorInfoValid(slot) ? m_hds_rotor[slot].rotor_cmd : -1;
}

int eDVBSatelliteEquipmentControl::hdsRotorUsesGotoxx(int slot)
{
	return hdsRotorInfoValid(slot) ? m_hds_rotor[slot].uses_gotoxx : 0;
}

int eDVBSatelliteEquipmentControl::hdsRotorSeconds(int slot)
{
	return hdsRotorInfoValid(slot) ? m_hds_rotor[slot].seconds : -1;
}

int eDVBSatelliteEquipmentControl::hdsRotorElapsedMs(int slot)
{
	if (!hdsRotorInfoValid(slot) || !m_hds_rotor[slot].start_ms)
		return -1;
	long long end = m_hds_rotor[slot].stop_ms ? m_hds_rotor[slot].stop_ms : hdsNowMs();
	long long value = end - m_hds_rotor[slot].start_ms;
	return value < 0 ? 0 : (int)value;
}

int eDVBSatelliteEquipmentControl::hdsRotorStoppedMs(int slot)
{
	if (!hdsRotorInfoValid(slot) || !m_hds_rotor[slot].stop_ms)
		return -1;
	long long value = hdsNowMs() - m_hds_rotor[slot].stop_ms;
	return value < 0 ? 0 : (int)value;
}

/* --- HDSatelit: motor position held by core --- */

/* slot frontend from a list and its tuner chain root, on the same path as prepare() (sec.cpp:343-351): a
   loopthrough tuner sends commands through the root, so ROTOR_POS and ROTOR_CMD reside there */
static eDVBFrontend *hdsSlotFrontend(eSmartPtrList<eDVBRegisteredFrontend> &list, int slot, int not_linked_mask, eDVBFrontend **root)
{
	for (eSmartPtrList<eDVBRegisteredFrontend>::iterator it(list.begin()); it != list.end(); ++it)
	{
		eDVBFrontend *fe = it->m_frontend;
		if (!fe || fe->getSlotID() != slot)
			continue;
		eDVBFrontend *sec_fe = fe;
		if (!(not_linked_mask & (1 << slot)))
		{
			long linked_prev_ptr = -1;
			fe->getData(eDVBFrontend::LINKED_PREV_PTR, linked_prev_ptr);
			while (linked_prev_ptr != -1)
			{
				eDVBRegisteredFrontend *linked_fe = (eDVBRegisteredFrontend*) linked_prev_ptr;
				sec_fe = linked_fe->m_frontend;
				sec_fe->getData(eDVBFrontend::LINKED_PREV_PTR, linked_prev_ptr);
			}
		}
		if (root)
			*root = sec_fe;
		return fe;
	}
	return 0;
}

int eDVBSatelliteEquipmentControl::hdsRestoreRotorPosition(int slot, int orbital, int rotor_cmd)
{
	if (slot < 0 || slot >= HDS_MAX_ROTOR_SLOTS)
		return 0;
	int found = 0;
	/* position set or forgotten from Python (manual moves, recall, played position): the zone of an interrupted
	   move no longer tells where the antenna is */
	s_hds_zona[slot] = hdsrotire::Zona();
	/* motor trace: previous believed position, for the row to show the change */
	int hds_de_la = hdsKnownRotorPosition(slot), hds_de_la_cmd = hdsKnownRotorCmd(slot);
	eSmartPtrList<eDVBRegisteredFrontend> *lists[2] = { &m_avail_frontends, &m_avail_simulate_frontends };
	for (int i = 0; i < 2; ++i)
	{
		eDVBFrontend *root = 0;
		eDVBFrontend *fe = hdsSlotFrontend(*lists[i], slot, m_not_linked_slot_mask, &root);
		if (!fe)
			continue;
		root->setData(eDVBFrontend::ROTOR_POS, orbital);
		root->setData(eDVBFrontend::ROTOR_CMD, rotor_cmd);
		if (root->getSlotID() >= 0 && root->getSlotID() < HDS_MAX_ROTOR_SLOTS)
			s_hds_zona[root->getSlotID()] = hdsrotire::Zona();
		if (fe != root)
		{
			fe->setData(eDVBFrontend::ROTOR_POS, orbital);
			fe->setData(eDVBFrontend::ROTOR_CMD, rotor_cmd);
		}
		if (i == 0)
			found = 1;
	}
	eDebug("[SEC] hds rotor position of slot %d set to %d (cmd %04x)", slot, orbital, rotor_cmd & 0xFFFF);
	if (found)
		hdsurma::pozitieCrezuta(slot, hds_de_la, hds_de_la_cmd, orbital, rotor_cmd);
	return found;
}

void eDVBSatelliteEquipmentControl::hdsMotorCerere(const char *text, int ttl_ms)
{
	hdsurma::anuntaCerere(text, ttl_ms);
}

int eDVBSatelliteEquipmentControl::hdsMotorPasViu(int slot, bool east, int steps)
{
	if (slot < 0 || slot >= HDS_MAX_ROTOR_SLOTS || isRotorMoving())
		return 0;
	for (eSmartPtrList<eDVBRegisteredFrontend>::iterator it(m_avail_frontends.begin()); it != m_avail_frontends.end(); ++it)
	{
		eDVBFrontend *fe = it->m_frontend;
		if (!fe || fe->getSlotID() != slot || it->m_inuse <= 0)
			continue;
		eDVBFrontend *root = 0;
		if (!hdsSlotFrontend(m_avail_frontends, slot, m_not_linked_slot_mask, &root) || !root)
			return 0;
		return root->hdsMotorPasViu(east, steps);
	}
	return 0;
}

int eDVBSatelliteEquipmentControl::hdsReaduceAntena(int slot, int orbital)
{
	if (slot < 0 || slot >= HDS_MAX_ROTOR_SLOTS)
		return -1;
	for (eSmartPtrList<eDVBRegisteredFrontend>::iterator it(m_avail_frontends.begin()); it != m_avail_frontends.end(); ++it)
	{
		eDVBFrontend *fe = it->m_frontend;
		if (!fe || fe->getSlotID() != slot)
			continue;
		if (it->m_inuse <= 0)
			return 0;
		if (!fe->hdsPoateReacorda(orbital))
			return -2;
		/* forgotten position (ROTOR_POS and ROTOR_CMD = -1, with its row behind): prepare() then sends the command */
		hdsurma::Motiv hds_motiv("readucere dupa pierderea semnalului");
		hdsRestoreRotorPosition(slot, -1, -1);
		return fe->hdsReacordeaza(orbital, "readucere dupa pierderea semnalului") ? -3 : 1;
	}
	return -1;
}

void eDVBSatelliteEquipmentControl::hdsMotorReaducere(int slot, const char *faza, int incercare, int orbital,
	int fara_semnal_ms, int dupa_ms, int mers_ms, int urmatoarea_s, int cod)
{
	hdsurma::readucere(slot, faza, incercare, orbital, hdsKnownRotorPosition(slot), fara_semnal_ms, dupa_ms, mers_ms,
		urmatoarea_s, cod);
}

/* --- HDSatelit (lib/dvb/hdsrotire.h): motor at 18 V on tuners without current measurement --- */

void eDVBSatelliteEquipmentControl::hdsSetRotorModel(int slot, int viteza_est_mgrade, int viteza_vest_mgrade)
{
	if (slot < 0 || slot >= HDS_MAX_ROTOR_SLOTS)
		return;
	s_hds_model[slot].puneViteze(viteza_est_mgrade, viteza_vest_mgrade);
	eDebug("[SEC] hds motor %d: viteza %.2f grade/s spre est, %.2f spre vest", slot, s_hds_model[slot].viteza_est,
		s_hds_model[slot].viteza_vest);
}

void eDVBSatelliteEquipmentControl::hdsSetRotorArc(int slot, int vest_zecimi, int est_zecimi)
{
	if (slot < 0 || slot >= HDS_MAX_ROTOR_SLOTS)
		return;
	s_hds_model[slot].puneArc(vest_zecimi, est_zecimi);
}

int eDVBSatelliteEquipmentControl::hdsRotorTinereMs(int slot)
{
	return hdsRotorInfoValid(slot) ? m_hds_rotor[slot].tinere_ms : 0;
}

int eDVBSatelliteEquipmentControl::hdsRotireLa18V(int slot)
{
	if (slot < 0 || slot >= HDS_MAX_ROTOR_SLOTS)
		return 0;
	int gasit = 0;
	for (int i = 0; i <= m_lnbidx && i < (int)(sizeof(m_lnbs) / sizeof(m_lnbs[0])); ++i)
	{
		eDVBSatelliteLNBParameters &lnb = m_lnbs[i];
		if (!(lnb.m_slot_mask & (1 << slot)) || lnb.m_diseqc_parameters.m_diseqc_mode != eDVBSatelliteDiseqcParameters::V1_2)
			continue;
		/* current measurement or Unicable/JESS: motor stays on the old path */
		if (lnb.m_rotor_parameters.m_inputpower_parameters.m_use || lnb.SatCR_idx != -1)
			return 0;
		gasit = 1;
	}
	return gasit;
}

void eDVBSatelliteEquipmentControl::hdsRotireGata(int slot, const hdsurma::Acordare *acordare)
{
	if (slot < 0 || slot >= HDS_MAX_ROTOR_SLOTS || m_hds_rotor[slot].rotire != 1)
		return;
	hdsRotorMove &m = m_hds_rotor[slot];
	m.rotire = 2;
	long tinut = m.start_ms ? (long)(hdsNowMs() - m.start_ms) : -1;
	eDebug("[SEC] hds motor %d: 18 V tinut %ld ms (estimat %d ms), urmeaza tensiunea tintei", slot, tinut, m.tinere_ms);
	hdsurma::tensiuneRotire(slot, "gata", m.tinere_ms, tinut, m.to_orbital, hdsKnownRotorPosition(slot), acordare);
}

void eDVBSatelliteEquipmentControl::hdsSetRotorTransponders(int slot, const char *lista)
{
	if (slot < 0 || slot >= HDS_MAX_ROTOR_SLOTS)
		return;
	int n = hdsrotire::puneTranspondere(s_hds_tp[slot], lista);
	eDebug("[SEC] hds motor %d: %d transpondere ale satelitilor motorului (paza probei de semnal)", slot, n);
}

int eDVBSatelliteEquipmentControl::hdsRotorTransponders(int slot)
{
	if (slot < 0 || slot >= HDS_MAX_ROTOR_SLOTS || !s_hds_tp[slot].pusa)
		return -1;
	return (int)s_hds_tp[slot].lista.size();
}

/* signal probe before command (lib/dvb/hdsrotire.h): started = clock only; caught and no signal = previous
   "proba_semnal" row, with duration. Caught: no motor command sent, assumed position becomes target
   (UPDATE_CURRENT_ROTORPARAMS follows in sequence). */
void eDVBSatelliteEquipmentControl::hdsProbaSemnal(int slot, int faza, const hdsurma::Acordare *acordare)
{
	if (slot < 0 || slot >= HDS_MAX_ROTOR_SLOTS)
		return;
	if (faza == hdsrotire::PROBA_PORNITA)
	{
		s_hds_proba_ms[slot] = hdsNowMs();
		return;
	}
	long durata = s_hds_proba_ms[slot] ? (long)(hdsNowMs() - s_hds_proba_ms[slot]) : -1;
	s_hds_proba_ms[slot] = 0;
	bool prinsa = faza == hdsrotire::PROBA_PRINSA;
	int spre = acordare ? acordare->orbital : (m_hds_rotor[slot].valid ? m_hds_rotor[slot].to_orbital : -1);
	eDebug("[SEC] hds motor %d: proba de semnal pe tinta (%d) %s dupa %ld ms", slot, spre,
		prinsa ? "prinsa, fara comanda de motor" : "fara semnal, urmeaza comanda de motor", durata);
	hdsurma::probaSemnal(slot, prinsa ? "prinsa" : "fara_semnal", hdsrotire::PROBA_PASI * 250L, durata, spre,
		hdsKnownRotorPosition(slot), acordare);
}

int eDVBSatelliteEquipmentControl::hdsForgetRotorPosition(int slot)
{
	return hdsRestoreRotorPosition(slot, -1, -1);
}

int eDVBSatelliteEquipmentControl::hdsKnownRotorPosition(int slot)
{
	eDVBFrontend *root = 0;
	if (slot < 0 || slot >= HDS_MAX_ROTOR_SLOTS || !hdsSlotFrontend(m_avail_frontends, slot, m_not_linked_slot_mask, &root))
		return -1;
	long value = -1;
	root->getData(eDVBFrontend::ROTOR_POS, value);
	return (int)value;
}

int eDVBSatelliteEquipmentControl::hdsKnownRotorCmd(int slot)
{
	eDVBFrontend *root = 0;
	if (slot < 0 || slot >= HDS_MAX_ROTOR_SLOTS || !hdsSlotFrontend(m_avail_frontends, slot, m_not_linked_slot_mask, &root))
		return -1;
	long value = -1;
	root->getData(eDVBFrontend::ROTOR_CMD, value);
	return (int)value;
}
