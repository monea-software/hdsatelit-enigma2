/* Modified by moneasoftware.com and hdsatelit.com, 2026 */
#include <lib/dvb/dvb.h>
#include <lib/dvb/frontendparms.h>
#include <lib/dvb/hdsmultistream.h>
#include <lib/dvb/hdsfrecventaif.h>
#include <lib/dvb/hdsscanreguli.h>
#include <lib/dvb/hdst2mi.h>
#include <lib/dvb/hdsterestru.h>
#include <lib/dvb/hdsatsc.h>
#include <lib/dvb/hdstipales.h>
#include <lib/dvb/hdscalitate.h>
#include <lib/dvb/hdsstatdvb5.h>
#include <lib/base/hdsdm920.h>
#include <lib/base/eerror.h>
#include <lib/base/nconfig.h> // access to python config
#include <errno.h>
#include <time.h>
#include <unistd.h>
#include <fcntl.h>
#include <sys/ioctl.h>

#ifndef I2C_SLAVE_FORCE
#define I2C_SLAVE_FORCE	0x0706
#endif

#if HAVE_DVB_API_VERSION < 3
#include <ost/frontend.h>
#include <ost/sec.h>
#define QAM_AUTO				(Modulation)6
#define TRANSMISSION_MODE_AUTO	(TransmitMode)2
#define BANDWIDTH_AUTO			(BandWidth)3
#define GUARD_INTERVAL_AUTO		(GuardInterval)4
#define HIERARCHY_AUTO			(Hierarchy)4
#define parm_frequency parm.Frequency
#define parm_inversion parm.Inversion
#define parm_u_qpsk_symbol_rate parm.u.qpsk.SymbolRate
#define parm_u_qpsk_fec_inner parm.u.qpsk.FEC_inner
#define parm_u_qam_symbol_rate parm.u.qam.SymbolRate
#define parm_u_qam_fec_inner parm.u.qam.FEC_inner
#define parm_u_qam_modulation parm.u.qam.QAM
#define parm_u_ofdm_bandwidth parm.u.ofdm.bandWidth
#define parm_u_ofdm_code_rate_LP parm.u.ofdm.LP_CodeRate
#define parm_u_ofdm_code_rate_HP parm.u.ofdm.HP_CodeRate
#define parm_u_ofdm_constellation parm.u.ofdm.Constellation
#define parm_u_ofdm_transmission_mode parm.u.ofdm.TransmissionMode
#define parm_u_ofdm_guard_interval parm.u.ofdm.guardInterval
#define parm_u_ofdm_hierarchy_information parm.u.ofdm.HierarchyInformation
#else
#include <linux/dvb/frontend.h>
#define parm_frequency parm.frequency
#define parm_inversion parm.inversion
#define parm_u_qpsk_symbol_rate parm.u.qpsk.symbol_rate
#define parm_u_qpsk_fec_inner parm.u.qpsk.fec_inner
#define parm_u_qam_symbol_rate parm.u.qam.symbol_rate
#define parm_u_qam_fec_inner parm.u.qam.fec_inner
#define parm_u_qam_modulation parm.u.qam.modulation
#define parm_u_ofdm_bandwidth parm.u.ofdm.bandwidth
#define parm_u_ofdm_code_rate_LP parm.u.ofdm.code_rate_LP
#define parm_u_ofdm_code_rate_HP parm.u.ofdm.code_rate_HP
#define parm_u_ofdm_constellation parm.u.ofdm.constellation
#define parm_u_ofdm_transmission_mode parm.u.ofdm.transmission_mode
#define parm_u_ofdm_guard_interval parm.u.ofdm.guard_interval
#define parm_u_ofdm_hierarchy_information parm.u.ofdm.hierarchy_information
#if HAVE_DVB_API_VERSION < 5
	#define FEC_S2_QPSK_1_2 (fe_code_rate_t)(FEC_AUTO+1)
	#define FEC_S2_QPSK_2_3 (fe_code_rate_t)(FEC_S2_QPSK_1_2+1)
	#define FEC_S2_QPSK_3_4 (fe_code_rate_t)(FEC_S2_QPSK_2_3+1)
	#define FEC_S2_QPSK_5_6 (fe_code_rate_t)(FEC_S2_QPSK_3_4+1)
	#define FEC_S2_QPSK_7_8 (fe_code_rate_t)(FEC_S2_QPSK_5_6+1)
	#define FEC_S2_QPSK_8_9 (fe_code_rate_t)(FEC_S2_QPSK_7_8+1)
	#define FEC_S2_QPSK_3_5 (fe_code_rate_t)(FEC_S2_QPSK_8_9+1)
	#define FEC_S2_QPSK_4_5 (fe_code_rate_t)(FEC_S2_QPSK_3_5+1)
	#define FEC_S2_QPSK_9_10 (fe_code_rate_t)(FEC_S2_QPSK_4_5+1)
	#define FEC_S2_8PSK_1_2 (fe_code_rate_t)(FEC_S2_QPSK_9_10+1)
	#define FEC_S2_8PSK_2_3 (fe_code_rate_t)(FEC_S2_8PSK_1_2+1)
	#define FEC_S2_8PSK_3_4 (fe_code_rate_t)(FEC_S2_8PSK_2_3+1)
	#define FEC_S2_8PSK_5_6 (fe_code_rate_t)(FEC_S2_8PSK_3_4+1)
	#define FEC_S2_8PSK_7_8 (fe_code_rate_t)(FEC_S2_8PSK_5_6+1)
	#define FEC_S2_8PSK_8_9 (fe_code_rate_t)(FEC_S2_8PSK_7_8+1)
	#define FEC_S2_8PSK_3_5 (fe_code_rate_t)(FEC_S2_8PSK_8_9+1)
	#define FEC_S2_8PSK_4_5 (fe_code_rate_t)(FEC_S2_8PSK_3_5+1)
	#define FEC_S2_8PSK_9_10 (fe_code_rate_t)(FEC_S2_8PSK_4_5+1)
#else
	#define FEC_S2_QPSK_1_2 (fe_code_rate_t)(FEC_1_2)
	#define FEC_S2_QPSK_2_3 (fe_code_rate_t)(FEC_2_3)
	#define FEC_S2_QPSK_3_4 (fe_code_rate_t)(FEC_3_4)
	#define FEC_S2_QPSK_5_6 (fe_code_rate_t)(FEC_5_6)
	#define FEC_S2_QPSK_7_8 (fe_code_rate_t)(FEC_7_8)
	#define FEC_S2_QPSK_8_9 (fe_code_rate_t)(FEC_8_9)
	#define FEC_S2_QPSK_3_5 (fe_code_rate_t)(FEC_3_5)
	#define FEC_S2_QPSK_4_5 (fe_code_rate_t)(FEC_4_5)
	#define FEC_S2_QPSK_9_10 (fe_code_rate_t)(FEC_9_10)
#endif
#endif

#include <dvbsi++/satellite_delivery_system_descriptor.h>
#include <dvbsi++/cable_delivery_system_descriptor.h>
#include <dvbsi++/terrestrial_delivery_system_descriptor.h>

#define eDebugNoSimulate(x...) \
	do { \
		if (!m_simulate) \
			eDebug(x); \
	} while(0)
#if 0
		else \
		{ \
			eDebugNoNewLine("SIMULATE:"); \
			eDebug(x); \
		}
#endif

#define eDebugNoSimulateNoNewLine(x...) \
	do { \
		if (!m_simulate) \
			eDebugNoNewLine(x); \
	} while(0)
#if 0
		else \
		{ \
			eDebugNoNewLine("SIMULATE:"); \
			eDebugNoNewLine(x); \
		}
#endif

void eDVBDiseqcCommand::setCommandString(const char *str)
{
	if (!str)
		return;
	len=0;
	int slen = strlen(str);
	if (slen % 2)
	{
		eDebug("invalid diseqc command string length (not 2 byte aligned)");
		return;
	}
	if (slen > MAX_DISEQC_LENGTH*2)
	{
		eDebug("invalid diseqc command string length (string is to long)");
		return;
	}
	unsigned char val=0;
	for (int i=0; i < slen; ++i)
	{
		unsigned char c = str[i];
		switch(c)
		{
			case '0' ... '9': c-=48; break;
			case 'a' ... 'f': c-=87; break;
			case 'A' ... 'F': c-=55; break;
			default:
				eDebug("invalid character in hex string..ignore complete diseqc command !");
				return;
		}
		if ( i % 2 )
		{
			val |= c;
			data[i/2] = val;
		}
		else
			val = c << 4;
	}
	len = slen/2;
}

bool eDVBFrontendParametersSatellite::needsStreamSelection() const
{
	return hdsms::cereFlux(is_id, pls_mode, pls_code);
}

void eDVBFrontendParametersSatellite::set(const SatelliteDeliverySystemDescriptor &descriptor)
{
	// stream and PLS are not in descriptor 0x43: scan.cpp sets them from descriptor 0x79, if present
	setMultistreamDefaults();
	frequency    = descriptor.getFrequency() * 10;
	symbol_rate  = descriptor.getSymbolRate() * 100;
	polarisation = descriptor.getPolarization();
	fec = descriptor.getFecInner();
	if ( fec != eDVBFrontendParametersSatellite::FEC_None && fec > eDVBFrontendParametersSatellite::FEC_9_10 )
		fec = eDVBFrontendParametersSatellite::FEC_Auto;
	inversion = eDVBFrontendParametersSatellite::Inversion_Unknown;
	pilot = eDVBFrontendParametersSatellite::Pilot_Unknown;
	orbital_position  = ((descriptor.getOrbitalPosition() >> 12) & 0xF) * 1000;
	orbital_position += ((descriptor.getOrbitalPosition() >> 8) & 0xF) * 100;
	orbital_position += ((descriptor.getOrbitalPosition() >> 4) & 0xF) * 10;
	orbital_position += ((descriptor.getOrbitalPosition()) & 0xF);
	if (orbital_position && (!descriptor.getWestEastFlag()))
		orbital_position = 3600 - orbital_position;
	system = descriptor.getModulationSystem();
	modulation = descriptor.getModulation();
	if (system == eDVBFrontendParametersSatellite::System_DVB_S && modulation == eDVBFrontendParametersSatellite::Modulation_8PSK)
	{
		eDebug("satellite_delivery_descriptor non valid modulation type.. force QPSK");
		modulation=eDVBFrontendParametersSatellite::Modulation_QPSK;
	}
	rolloff = descriptor.getRollOff();
	if (system == eDVBFrontendParametersSatellite::System_DVB_S2)
	{
		eDebug("SAT DVB-S2 freq %d, %s, pos %d, sr %d, fec %d, modulation %d, rolloff %d",
			frequency,
			polarisation ? "hor" : "vert",
			orbital_position,
			symbol_rate, fec,
			modulation,
			rolloff);
	}
	else
	{
		eDebug("SAT DVB-S freq %d, %s, pos %d, sr %d, fec %d",
			frequency,
			polarisation ? "hor" : "vert",
			orbital_position,
			symbol_rate, fec);
	}
}

void eDVBFrontendParametersCable::set(const CableDeliverySystemDescriptor &descriptor)
{
	frequency = descriptor.getFrequency() / 10;
	symbol_rate = descriptor.getSymbolRate() * 100;
	fec_inner = descriptor.getFecInner();
	if ( fec_inner != eDVBFrontendParametersCable::FEC_None && fec_inner > eDVBFrontendParametersCable::FEC_8_9 )
		fec_inner = eDVBFrontendParametersCable::FEC_Auto;
	modulation = descriptor.getModulation();
	if ( modulation > 0x5 )
		modulation = eDVBFrontendParametersCable::Modulation_Auto;
	inversion = eDVBFrontendParametersCable::Inversion_Unknown;
	eDebug("Cable freq %d, mod %d, sr %d, fec %d",
		frequency,
		modulation, symbol_rate, fec_inner);
}

void eDVBFrontendParametersTerrestrial::set(const TerrestrialDeliverySystemDescriptor &descriptor)
{
	frequency = descriptor.getCentreFrequency() * 10;
	bandwidth = descriptor.getBandwidth();
	if ( bandwidth > 2 ) // 5Mhz forced to auto
		bandwidth = eDVBFrontendParametersTerrestrial::Bandwidth_Auto;
	code_rate_HP = descriptor.getCodeRateHpStream();
	if (code_rate_HP > 4)
		code_rate_HP = eDVBFrontendParametersTerrestrial::FEC_Auto;
	code_rate_LP = descriptor.getCodeRateLpStream();
	if (code_rate_LP > 4)
		code_rate_LP = eDVBFrontendParametersTerrestrial::FEC_Auto;
	transmission_mode = descriptor.getTransmissionMode();
	if (transmission_mode > 1) // TM4k forced to auto
		transmission_mode = eDVBFrontendParametersTerrestrial::TransmissionMode_Auto;
	guard_interval = descriptor.getGuardInterval();
	if (guard_interval > 3)
		guard_interval = eDVBFrontendParametersTerrestrial::GuardInterval_Auto;
	hierarchy = descriptor.getHierarchyInformation()&3;
	modulation = descriptor.getConstellation();
	if (modulation > 2)
		modulation = eDVBFrontendParametersTerrestrial::Modulation_Auto;
	inversion = eDVBFrontendParametersTerrestrial::Inversion_Unknown;
	// descriptor 0x5A is DVB-T only; DVB-T2 comes from the T2 descriptor (scan.cpp)
	setDVBT2Defaults();
	eDebug("Terr freq %d, bw %d, cr_hp %d, cr_lp %d, tm_mode %d, guard %d, hierarchy %d, const %d",
		frequency, bandwidth, code_rate_HP, code_rate_LP, transmission_mode,
		guard_interval, hierarchy, modulation);
}

eDVBFrontendParameters::eDVBFrontendParameters()
	:m_type(-1), m_flags(0)
{
}

DEFINE_REF(eDVBFrontendParameters);

RESULT eDVBFrontendParameters::getSystem(int &t) const
{
	if (m_type == -1)
		return -1;
	t = m_type;
	return 0;
}

RESULT eDVBFrontendParameters::getDVBS(eDVBFrontendParametersSatellite &p) const
{
	if (m_type != iDVBFrontend::feSatellite)
		return -1;
	p = sat;
	return 0;
}

RESULT eDVBFrontendParameters::getDVBC(eDVBFrontendParametersCable &p) const
{
	if (m_type != iDVBFrontend::feCable)
		return -1;
	p = cable;
	return 0;
}

RESULT eDVBFrontendParameters::getDVBT(eDVBFrontendParametersTerrestrial &p) const
{
	if (m_type != iDVBFrontend::feTerrestrial)
		return -1;
	p = terrestrial;
	return 0;
}

RESULT eDVBFrontendParameters::getATSC(eDVBFrontendParametersATSC &p) const
{
	if (m_type != iDVBFrontend::feATSC)
		return -1;
	p = atsc;
	return 0;
}

RESULT eDVBFrontendParameters::setDVBS(const eDVBFrontendParametersSatellite &p, bool no_rotor_command_on_tune)
{
	sat = p;
	// Never inherit a diagnostic command from a previous tune.
	sat.lnbProbeVoltage = 0;
	sat.lnbProbeTone = false;
	// Some lists write 2 for S2X. DVB API still uses SYS_DVBS2.
	if (sat.system == 2)
		sat.system = eDVBFrontendParametersSatellite::System_DVB_S2;
	hdsms::completeazaPlsSis(sat);
	sat.no_rotor_command_on_tune = no_rotor_command_on_tune;
	m_type = iDVBFrontend::feSatellite;
	return 0;
}

RESULT eDVBFrontendParameters::setDVBC(const eDVBFrontendParametersCable &p)
{
	cable = p;
	m_type = iDVBFrontend::feCable;
	return 0;
}

RESULT eDVBFrontendParameters::setDVBT(const eDVBFrontendParametersTerrestrial &p)
{
	terrestrial = p;
	m_type = iDVBFrontend::feTerrestrial;
	return 0;
}

/* ATSC (lib/dvb/hdsatsc.h): unknown values become Auto, and missing system is inferred from modulation (QAM = US
   cable, Annex B; VSB = ATSC over-the-air) */
RESULT eDVBFrontendParameters::setATSC(const eDVBFrontendParametersATSC &p)
{
	atsc = p;
	atsc.modulation = hdsatsc::modulatieNormalizata(p.modulation);
	atsc.inversion = hdsatsc::inversareNormalizata(p.inversion);
	atsc.system = hdsatsc::sistemNormalizat(p.system, atsc.modulation);
	m_type = iDVBFrontend::feATSC;
	return 0;
}

RESULT eDVBFrontendParameters::calculateDifference(const iDVBFrontendParameters *parm, int &diff, bool exact) const
{
	if (!parm)
		return -1;
	int type;
	if (parm->getSystem(type))
		return -1;
	if (type != m_type)
	{
		diff = 1<<30; // big difference
		return 0;
	}

	switch (type)
	{
	case iDVBFrontend::feSatellite:
	{
		eDVBFrontendParametersSatellite osat;
		if (parm->getDVBS(osat))
			return -2;

		if (sat.orbital_position != osat.orbital_position)
			diff = 1<<29;
		else if (sat.polarisation != osat.polarisation)
			diff = 1<<28;
		else if (!hdsms::acelasiFlux(hdsms::cheie(sat.is_id, sat.pls_mode, sat.pls_code),
				hdsms::cheie(osat.is_id, osat.pls_mode, osat.pls_code)))
			diff = 1<<26;  // different stream on same frequency: different channel (tuner sharing, scanning, removal from lamedb)
		else if (!hdst2mi::aceeasiSelectie(sat.t2mi_plp_id, sat.t2mi_pid, osat.t2mi_plp_id, osat.t2mi_pid))
			diff = 1<<26;  // different multiplex: NIT without T2-MI does not replace tuning with PLP/PID from list
		else if (exact && sat.fec != osat.fec && sat.fec != eDVBFrontendParametersSatellite::FEC_Auto && osat.fec != eDVBFrontendParametersSatellite::FEC_Auto)
			diff = 1<<27;
		else if (exact && sat.modulation != osat.modulation && sat.modulation != eDVBFrontendParametersSatellite::Modulation_Auto && osat.modulation != eDVBFrontendParametersSatellite::Modulation_Auto)
			diff = 1<<27;
		else
		{
			diff = abs((int)sat.frequency - (int)osat.frequency);
			diff += abs((int)sat.symbol_rate - (int)osat.symbol_rate);
		}
		return 0;
	}
	case iDVBFrontend::feCable:
		eDVBFrontendParametersCable ocable;
		if (parm->getDVBC(ocable))
			return -2;

		if (exact && cable.modulation != ocable.modulation
			&& cable.modulation != eDVBFrontendParametersCable::Modulation_Auto
			&& ocable.modulation != eDVBFrontendParametersCable::Modulation_Auto)
			diff = 1 << 29;
		else if (exact && cable.fec_inner != ocable.fec_inner && cable.fec_inner != eDVBFrontendParametersCable::FEC_Auto && ocable.fec_inner != eDVBFrontendParametersCable::FEC_Auto)
			diff = 1 << 27;
		else
		{
			diff = abs((int)cable.frequency - (int)ocable.frequency);
			diff += abs((int)cable.symbol_rate - (int)ocable.symbol_rate);
		}
		return 0;
	case iDVBFrontend::feTerrestrial:
		eDVBFrontendParametersTerrestrial oterrestrial;
		if (parm->getDVBT(oterrestrial))
			return -2;

		// DVB-T and DVB-T2 on the same frequency are two different tunings, as are two different selected PLPs (different
		// multiplex on same carrier), regardless of how the rest compares
		if (hdster::sistemNormalizat(oterrestrial.system) != hdster::sistemNormalizat(terrestrial.system))
			diff = 1 << 29;
		else if (!hdster::acelasiPlp(oterrestrial.plp_id, terrestrial.plp_id))
			diff = 1 << 28;
		else if (exact && oterrestrial.bandwidth != terrestrial.bandwidth &&
			oterrestrial.bandwidth != eDVBFrontendParametersTerrestrial::Bandwidth_Auto &&
			terrestrial.bandwidth != eDVBFrontendParametersTerrestrial::Bandwidth_Auto)
			diff = 1 << 30;
		else if (exact && oterrestrial.modulation != terrestrial.modulation &&
			oterrestrial.modulation != eDVBFrontendParametersTerrestrial::Modulation_Auto &&
			terrestrial.modulation != eDVBFrontendParametersTerrestrial::Modulation_Auto)
			diff = 1 << 30;
		else if (exact && oterrestrial.transmission_mode != terrestrial.transmission_mode &&
			oterrestrial.transmission_mode != eDVBFrontendParametersTerrestrial::TransmissionMode_Auto &&
			terrestrial.transmission_mode != eDVBFrontendParametersTerrestrial::TransmissionMode_Auto)
			diff = 1 << 30;
		else if (exact && oterrestrial.guard_interval != terrestrial.guard_interval &&
			oterrestrial.guard_interval != eDVBFrontendParametersTerrestrial::GuardInterval_Auto &&
			terrestrial.guard_interval != eDVBFrontendParametersTerrestrial::GuardInterval_Auto)
			diff = 1 << 30;
		else if (exact && oterrestrial.hierarchy != terrestrial.hierarchy &&
			oterrestrial.hierarchy != eDVBFrontendParametersTerrestrial::Hierarchy_Auto &&
			terrestrial.hierarchy != eDVBFrontendParametersTerrestrial::Hierarchy_Auto)
			diff = 1 << 30;
		else if (exact && oterrestrial.code_rate_LP != terrestrial.code_rate_LP &&
			oterrestrial.code_rate_LP != eDVBFrontendParametersTerrestrial::FEC_Auto &&
			terrestrial.code_rate_LP != eDVBFrontendParametersTerrestrial::FEC_Auto)
			diff = 1 << 30;
		else if (exact && oterrestrial.code_rate_HP != terrestrial.code_rate_HP &&
			oterrestrial.code_rate_HP != eDVBFrontendParametersTerrestrial::FEC_Auto &&
			terrestrial.code_rate_HP != eDVBFrontendParametersTerrestrial::FEC_Auto)
			diff = 1 << 30;
		else
			diff = abs((int)terrestrial.frequency - (int)oterrestrial.frequency) / 1000;
		return 0;
	case iDVBFrontend::feATSC:
	{
		eDVBFrontendParametersATSC oatsc;
		if (parm->getATSC(oatsc))
			return -2;
		diff = hdsatsc::diferenta(atsc.system, atsc.modulation, atsc.frequency, oatsc.system, oatsc.modulation,
			oatsc.frequency, exact);
		return 0;
	}
	default:
		return -1;
	}
	return 0;
}

RESULT eDVBFrontendParameters::getHash(unsigned long &hash) const
{
	switch (m_type)
	{
	case iDVBFrontend::feSatellite:
	{
		hash = (sat.orbital_position << 16);
		hash |= ((sat.frequency/1000)&0xFFFF)|((sat.polarisation&1) << 15);
		return 0;
	}
	case iDVBFrontend::feCable:
		hash = 0xFFFF0000;
		hash |= (cable.frequency/1000)&0xFFFF;
		return 0;
	case iDVBFrontend::feTerrestrial:
		hash = 0xEEEE0000;
		hash |= (terrestrial.frequency/1000000)&0xFFFF;
		return 0;
	case iDVBFrontend::feATSC:
		hash = hdsatsc::hash(atsc.system, atsc.modulation, atsc.frequency);
		return 0;
	default:
		return -1;
	}
}

RESULT eDVBFrontendParameters::calcLockTimeout(unsigned int &timeout) const
{
	switch (m_type)
	{
	case iDVBFrontend::feSatellite:
	{
			/* high symbol rate transponders tune faster, due to 
				requiring less zigzag and giving more symbols faster. 

				5s are definitely not enough on really low SR when
				zigzag has to find the exact frequency first.
			*/
		if (sat.symbol_rate > 20000000)
			timeout = 5000;
		else if (sat.symbol_rate > 10000000)
			timeout = 10000;
		else
			timeout = 20000;
		return 0;
	}
	case iDVBFrontend::feCable:
		timeout = 5000;
		return 0;
	case iDVBFrontend::feTerrestrial:
	case iDVBFrontend::feATSC:  // ATSC: waiting for terrestrial
		timeout = 5000;
		return 0;
	default:
		return -1;
	}
}

DEFINE_REF(eDVBFrontend);

int eDVBFrontend::PriorityOrder=0;

static int hdsGrupFbc(int adap, int fe)
{
	// Proc numbers internal tuners. We do not confuse a USB adapter with them.
	if (adap != 0)
		return -1;
	char cale[96];
	snprintf(cale, sizeof(cale), "/proc/stb/frontend/%d/fbc_set_id", fe);
	FILE *fisier = fopen(cale, "r");
	int rezultat = -1;
	if (fisier)
	{
		int grup;
		char rest;
		if (fscanf(fisier, "%d %c", &grup, &rest) == 1 && grup >= 0)
			rezultat = grup;
		fclose(fisier);
	}
	return rezultat;
}

eDVBFrontend::eDVBFrontend(int adap, int fe, int &ok, bool simulate, eDVBFrontend *simulate_fe, const char *devicename)
	:m_simulate(simulate), m_enabled(false), m_type(-1), m_simulate_fe(simulate_fe), m_dvbid(fe), m_slotid(fe)
	,m_fd(-1), m_rotor_mode(false), m_blindscan(false), m_need_rotor_workaround(false), m_can_handle_dvbs2(false), m_delsys_types(0)
	,m_multistream(false), m_dvbt2(false), m_dvb_api(0), m_hds_fbc_set(hdsGrupFbc(adap, fe)), m_hds_tipuri_alese(-1)
	,m_state(stateClosed), m_timeout(0), m_tuneTimer(0)
#if HAVE_DVB_API_VERSION < 3
	,m_secfd(-1)
#endif
{
#if HAVE_DVB_API_VERSION < 3
	sprintf(m_filename, "/dev/dvb/card%d/frontend%d", adap, fe);
	sprintf(m_sec_filename, "/dev/dvb/card%d/sec%d", adap, fe);
#else
	sprintf(m_filename, "/dev/dvb/adapter%d/frontend%d", adap, fe);
#endif
	if (devicename)
	{
		snprintf(m_filename, sizeof(m_filename), "%s", devicename);
		m_hds_usb_satellite = eDVBUsbAdapter::satelliteInput(devicename);
		if (!m_hds_usb_satellite.empty())
			m_hds_usb_primary = devicename;
	}
	m_timeout = eTimer::create(eApp);
	CONNECT(m_timeout->timeout, eDVBFrontend::timeout);

	m_tuneTimer = eTimer::create(eApp);
	CONNECT(m_tuneTimer->timeout, eDVBFrontend::tuneLoop);

	m_hds_e_scanare = false;
	m_hds_fara_prindere = false;
	m_hds_scan_verificare = eTimer::create(eApp);
	CONNECT(m_hds_scan_verificare->timeout, eDVBFrontend::hdsVerifyFrontend);
	m_hds_usb_recovery = eTimer::create(eApp);
	CONNECT(m_hds_usb_recovery->timeout, eDVBFrontend::hdsUsbRecover);

	for (int i=0; i<eDVBFrontend::NUM_DATA_ENTRIES; ++i)
		m_data[i] = -1;

	m_idleInputpower[0]=m_idleInputpower[1]=0;
	m_hds_rotor_locked = false;
	m_hds_rotor_fara_blocare = 0;
	m_hds_rotor_blocare_vazuta = false;
	m_hds_acordare.goleste();
	m_hds_sistem_pus = -1;
	m_hds_antena_oprita = false;
	m_hds_mn88472 = false;

	ok = !openFrontend();
	closeFrontend();
}

void eDVBFrontend::reopenFrontend()
{
	sleep(1);
	m_type = -1;
	openFrontend();
}

/* A split USB tuner has one lease. Changing setup must not interrupt an
   active recording. Move the descriptor only on open or a new tune, before
   any voltage, tone or delivery-system commands reach the device. */
int eDVBFrontend::hdsSelectUsbInput(bool reopen)
{
	if (m_hds_usb_satellite.empty())
		return 0;
	const std::string &path = m_can_handle_dvbs2 ? m_hds_usb_satellite : m_hds_usb_primary;
	if (path == m_filename)
		return 0;
	if (reopen && (closeFrontend(false, true) || m_fd >= 0))
		return -EBUSY;
	snprintf(m_filename, sizeof(m_filename), "%s", path.c_str());
	m_type = -1; // Refresh FE_GET_INFO, identity and API version on the new descriptor.
	if (reopen && openFrontend())
	{
		m_state = stateClosed;
		return -ENODEV;
	}
	return 0;
}

#if HAVE_DVB_API_VERSION >= 5
static bool hdsReadProperty(int fd, struct dtv_property &property, unsigned int command);

/* APK2112A, after OpenViX f2907d0e2 (GPL-2.0): a Vu+ tuner left on DVB-S2X by a 16/32APSK channel stays there over an
   interface restart, and FE_GET_INFO may then report another type. Back to DVB-S2 before reading it; no tuning. */
static void hdsIeseDinS2x(int fd, int dvbid)
{
	struct dtv_property p[2];
	if (!hdster::vuplus() || !hdsReadProperty(fd, p[0], DTV_DELIVERY_SYSTEM) || p[0].u.data != hdsms::SISTEM_S2X)
		return;
	memset(p, 0, sizeof(p));
	p[0].cmd = DTV_CLEAR;
	p[1].cmd = DTV_DELIVERY_SYSTEM, p[1].u.data = SYS_DVBS2;
	struct dtv_properties cmdseq;
	cmdseq.num = 2;
	cmdseq.props = p;
	if (::ioctl(fd, FE_SET_PROPERTY, &cmdseq) < 0)
		eWarning("frontend %d: DVB-S2X -> DVB-S2 la deschidere refuzat (%m)", dvbid);
	else
		eDebug("frontend %d: ramas pe DVB-S2X, readus pe DVB-S2", dvbid);
}
#endif

int eDVBFrontend::openFrontend()
{
	if (m_state != stateClosed)
		return -1;  // already opened

	if (!m_simulate && !m_hds_usb_removed)
		hdsSelectUsbInput(false);
	m_state=stateIdle;
	m_tuning=0;
	m_hds_citiri.goleste(); m_hds_citiri_fundal.goleste(); /* tuner reopened: nothing retained from before (hdscitirifrontend.h) */
	m_hds_stat.goleste();
	/* kernel may be on another delivery system after reopening: first tuning restores it, and setVoltage below
	   rewrites antenna power */
	m_hds_sistem_pus = -1;
	m_hds_antena_oprita = false;

#if HAVE_DVB_API_VERSION < 3
	FrontendInfo fe_info;
#else
	dvb_frontend_info fe_info;
#endif
	if (!m_simulate)
	{
		eDebug("opening frontend %d", m_dvbid);
		if (m_fd < 0)
		{
			m_fd = ::open(m_filename, O_RDWR|O_NONBLOCK);
			if (m_fd < 0)
			{
				hdsjtuner::deschidereCazuta(m_slotid, m_dvbid, errno);
				eWarning("failed! (%s) %m", m_filename);
				return -1;
			}
		}
		else
			eWarning("frontend %d already opened", m_dvbid);
		if (m_hds_usb_removed && !m_hds_usb_identity.empty())
		{
			if (::ioctl(m_fd, FE_GET_INFO, &fe_info) < 0 ||
				m_hds_usb_identity != std::string(fe_info.name, strnlen(fe_info.name, sizeof(fe_info.name))))
			{
				::close(m_fd);
				m_fd = -1;
				return -1;
			}
		}
		if (m_type == -1)
		{
#if HAVE_DVB_API_VERSION >= 5
			hdsIeseDinS2x(m_fd, m_dvbid);
#endif
			if (::ioctl(m_fd, FE_GET_INFO, &fe_info) < 0)
			{
				eWarning("ioctl FE_GET_INFO failed");
				::close(m_fd);
				m_fd = -1;
				return -1;
			}

			m_hds_usb_identity.assign(fe_info.name, strnlen(fe_info.name, sizeof(fe_info.name)));
			switch (fe_info.type)
			{
			case FE_QPSK:
				m_type = iDVBFrontend::feSatellite;
				break;
			case FE_QAM:
				m_type = iDVBFrontend::feCable;
				break;
			case FE_OFDM:
				m_type = iDVBFrontend::feTerrestrial;
				break;
			case FE_ATSC:
				/* ATS0312A: only frontends reporting as ATSC in FE_GET_INFO (USB sticks); SYS_DVBC_ANNEX_B
				   enumerated by other tuners remains unused, as before */
				m_type = iDVBFrontend::feATSC;
				break;
			default:
				eWarning("unknown frontend type.");
				::close(m_fd);
				m_fd = -1;
				return -1;
			}
			if (m_simulate_fe)
				m_simulate_fe->m_type = m_type;
			m_hds_mn88472 = strstr(fe_info.name, "MN88472") != 0;
			{
				static const char *const tipuri[] = {"satellite", "cable", "terrestrial", "atsc"};
				eDebugNoSimulate("detected %s frontend", m_type >= 0 && m_type < 4 ? tipuri[m_type] : "?");
			}
			m_delsys_types = 1 << m_type;
			m_hds_s2x = false;
#if HAVE_DVB_API_VERSION >= 5
			{
				// combined tuners report one type in FE_GET_INFO but can switch to others
				struct dtv_property p;
				struct dtv_properties cmdseq;
				memset(&p, 0, sizeof(p));
				p.cmd = DTV_ENUM_DELSYS;
				cmdseq.num = 1;
				cmdseq.props = &p;
				if (::ioctl(m_fd, FE_GET_PROPERTY, &cmdseq) >= 0)
				{
					for (unsigned int i = 0; i < p.u.buffer.len && i < (unsigned int)sizeof(p.u.buffer.data); ++i)
					{
						switch (p.u.buffer.data[i])
						{
						case SYS_DVBC_ANNEX_A:
						case SYS_DVBC_ANNEX_C:
							m_delsys_types |= 1 << iDVBFrontend::feCable;
							break;
						case SYS_DVBT2:
							m_dvbt2 = true;
							/* fall through */
						case SYS_DVBT:
							m_delsys_types |= 1 << iDVBFrontend::feTerrestrial;
							break;
						case SYS_DVBS:
						case SYS_DVBS2:
							m_delsys_types |= 1 << iDVBFrontend::feSatellite;
							break;
						case hdsms::SISTEM_S2X:
							m_hds_s2x = true;
							break;
						default:
							break;
						}
					}
				}
			}
			if (m_type == iDVBFrontend::feSatellite)
			{
				// DTV_STREAM_ID format (lib/dvb/hdsmultistream.h) based on running kernel: build headers may be newer
				// (5.12 in sysroot, 5.10 on receiver), and separate PLS property would abort all tuning on 5.10
				struct dtv_property p;
				struct dtv_properties cmdseq;
				memset(&p, 0, sizeof(p));
				p.cmd = DTV_API_VERSION;
				cmdseq.num = 1;
				cmdseq.props = &p;
				if (::ioctl(m_fd, FE_GET_PROPERTY, &cmdseq) >= 0)
					m_dvb_api = p.u.data & 0xFFFF;
				else
					eDebug("frontend %d: DTV_API_VERSION nu se poate citi (%m), DTV_STREAM_ID in forma 5.10", m_dvbid);
				m_multistream = (static_cast<unsigned int>(fe_info.caps) & hdsms::CAP_MULTISTREAM) != 0;
			}
#endif
			if (!m_hds_usb_satellite.empty() && m_hds_usb_primary == m_filename)
				m_hds_usb_primary_types = m_delsys_types;
			if (m_simulate_fe)
			{
				m_simulate_fe->m_hds_usb_primary_types = m_hds_usb_primary_types;
				m_simulate_fe->m_delsys_types = m_delsys_types;
				m_simulate_fe->m_dvbt2 = m_dvbt2;
				m_simulate_fe->m_hds_mn88472 = m_hds_mn88472;
				m_simulate_fe->m_multistream = m_multistream;
				m_simulate_fe->m_dvb_api = m_dvb_api;
				m_simulate_fe->m_hds_s2x = m_hds_s2x;
			}
			eDebugNoSimulate("frontend %d can tune types 0x%x%s", m_dvbid, m_delsys_types, m_dvbt2 ? ", DVB-T2" : "");
			if (!m_simulate)
				hdsjtuner::deschis(m_slotid, m_dvbid, fe_info.name, m_delsys_types, m_multistream, m_dvb_api);
			if (m_type == iDVBFrontend::feSatellite)
				eDebugNoSimulate("frontend %d: multistream %s, DVB API %d.%d", m_dvbid, m_multistream ? "da" : "nu",
					m_dvb_api >> 8, m_dvb_api & 0xFF);
		}

#if HAVE_DVB_API_VERSION < 3
		if (m_type == iDVBFrontend::feSatellite)
		{
				if (m_secfd < 0)
				{
					if (!m_simulate)
					{
						m_secfd = ::open(m_sec_filename, O_RDWR);
						if (m_secfd < 0)
						{
							eWarning("failed! (%s) %m", m_sec_filename);
							::close(m_fd);
							m_fd=-1;
							return -1;
						}
					}
				}
				else
					eWarning("sec %d already opened", m_dvbid);
		}
#endif

		m_sn = eSocketNotifier::create(eApp, m_fd, eSocketNotifier::Read, false);
		CONNECT(m_sn->activated, eDVBFrontend::feEvent);
		/* ATS0612A: vtuner bridge USB tuner is open: pump can feed stick stream to the board (lib/dvb/hdsvtuner.cpp) */
		eDVBUsbAdapter::tunerDeschis(m_filename, true);
	}

	setTone(iDVBFrontend::toneOff);
	setVoltage(iDVBFrontend::voltageOff);

	return 0;
}

int eDVBFrontend::closeFrontend(bool force, bool no_delayed)
{
	m_hds_usb_removed = false;
	m_hds_usb_recovery->stop();
	if (!force && m_data[CUR_VOLTAGE] != -1 && m_data[CUR_VOLTAGE] != iDVBFrontend::voltageOff)
	{
		long tmp = m_data[LINKED_NEXT_PTR];
		while (tmp != -1)
		{
			eDVBRegisteredFrontend *linked_fe = (eDVBRegisteredFrontend*)tmp;
			if (linked_fe->m_inuse)
			{
				eDebugNoSimulate("dont close frontend %d until the linked frontend %d in slot %d is still in use",
					m_dvbid, linked_fe->m_frontend->getDVBID(), linked_fe->m_frontend->getSlotID());
				return -1;
			}
			linked_fe->m_frontend->getData(LINKED_NEXT_PTR, tmp);
		}
	}

	if (m_fd >= 0)
	{
		eDebugNoSimulate("close frontend %d", m_dvbid);
		if (m_data[SATCR] != -1)
		{
			if (!no_delayed)
			{
				m_hds_scan_verificare->stop();
				m_sec->prepareTurnOffSatCR(*this, m_data[SATCR]);
				m_tuneTimer->start(0, true);
				if(!m_tuneTimer->isActive())
				{
					int timeout=0;
					eDebug("[turnOffSatCR] no mainloop");
					while(true)
					{
						timeout = tuneLoopInt();
						if (timeout == -1)
							break;
						usleep(timeout*1000); // blockierendes wait.. eTimer gibts ja nicht mehr
					}
				}
				else
					eDebug("[turnOffSatCR] running mainloop");
				return 0;
			}
			else
				m_data[ROTOR_CMD] = -1;
		}

		setTone(iDVBFrontend::toneOff);
		setVoltage(iDVBFrontend::voltageOff);
		m_tuneTimer->stop();
		m_hds_scan_verificare->stop();

		if (m_sec && !m_simulate)
			m_sec->setRotorMoving(m_slotid, false);
		m_hds_citiri.goleste(); m_hds_citiri_fundal.goleste(); /* tuner closed: nothing held (hdscitirifrontend.h) */
		if (!m_hds_usb_satellite.empty())
			eDVBUsbAdapter::tunerDeschis(m_filename, false);
		if (!::close(m_fd))
		{
			m_fd=-1;
			if (m_hds_usb_satellite.empty())
				eDVBUsbAdapter::tunerDeschis(m_filename, false);
		}
		else
			eWarning("couldnt close frontend %d", m_dvbid);
	}
	else if (m_simulate)
	{
		setTone(iDVBFrontend::toneOff);
		setVoltage(iDVBFrontend::voltageOff);
	}
#if HAVE_DVB_API_VERSION < 3
	if (m_secfd >= 0)
	{
		if (!::close(m_secfd))
			m_secfd=-1;
		else
			eWarning("couldnt close sec %d", m_dvbid);
	}
#endif
	m_sn=0;
	m_state = stateClosed;
	m_hds_sistem_pus = -1;
	m_hds_antena_oprita = false;

	return 0;
}

void eDVBFrontend::hdsFbcLeaseStop()
{
	// No consumer remains. A pending SEC step must not run after unlinking.
	m_tuneTimer->stop();
	m_timeout->stop();
	m_hds_scan_verificare->stop();
	m_sec_sequence.clear();
}

eDVBFrontend::~eDVBFrontend()
{
	m_data[LINKED_PREV_PTR] = m_data[LINKED_NEXT_PTR] = -1;
	closeFrontend();
}

void eDVBFrontend::hdsUsbRemoved()
{
	/* Only an existing USB frontend is retried. Internal tuners and new devices keep their normal lifecycle. */
	int adapter = 0, frontend = 0;
	if (sscanf(m_filename, "/dev/dvb/adapter%d/frontend%d", &adapter, &frontend) != 2 || adapter <= 0)
		return;
	m_hds_usb_removed = true;
	m_hds_usb_recovery->start(1000, true);
}

void eDVBFrontend::hdsUsbRecover()
{
	if (!m_hds_usb_removed)
		return;
	/* Release the old descriptor so dvb-core can finish removing the USB adapter. */
	m_sn = 0;
	if (m_fd >= 0)
	{
		::close(m_fd);
		m_fd = -1;
	}
	if (::access(m_filename, F_OK) < 0)
	{
		m_hds_usb_recovery->start(1000, true);
		return;
	}
	eDVBFrontendParameters requested;
	if (m_type == feSatellite) requested.setDVBS(oparm.sat);
	else if (m_type == feCable) requested.setDVBC(oparm.cab);
	else if (m_type == feTerrestrial) requested.setDVBT(oparm.ter);
	else if (m_type == feATSC) requested.setATSC(oparm.atsc);
	else return;
	m_state = stateClosed;
	if (openFrontend())
	{
		m_state = stateFailed;
		m_hds_usb_recovery->start(1000, true);
		return;
	}
	m_hds_usb_removed = false;
	eDebug("frontend %d: USB device returned, resuming the last tune", m_dvbid);
	tune(requested);
}

// A linked consumer needs the root switch state for SEC route validation.
static eDVBFrontend *hdsExclusiveSwitchRoot(eDVBFrontend *fe)
{
	eDVBFrontend *root = fe;
	for (int direction : {eDVBFrontend::LINKED_PREV_PTR, eDVBFrontend::LINKED_NEXT_PTR})
	{
		eDVBFrontend *end = fe;
		while (true)
		{
			long link;
			if (end->getData(direction, link))
				return nullptr;
			if (link == -1)
				break;
			auto *peer = reinterpret_cast<eDVBRegisteredFrontend *>(link);
			if (peer->m_inuse)
				return nullptr;
			end = peer->m_frontend;
		}
		if (direction == eDVBFrontend::LINKED_PREV_PTR)
			root = end;
	}
	return root;
}

void eDVBFrontend::feEvent(int w)
{
	while (1)
	{
#if HAVE_DVB_API_VERSION < 3
		FrontendEvent event;
#else
		dvb_frontend_event event;
#endif
		int res;
		int state;
		res = ::ioctl(m_fd, FE_GET_EVENT, &event);

		if (res)
		{
			if (errno == EINTR || errno == EOVERFLOW)
				continue;
			if (errno == ENODEV)
			{
				/* A removed device stays readable with an error. Stop its notifier before reporting failure. */
				if (m_sn)
					m_sn->stop();
				m_timeout->stop();
				m_tuneTimer->stop();
				m_hds_scan_verificare->stop();
				if (!m_hds_usb_removed)
					hdsUsbRemoved();
				if (m_state != stateFailed)
				{
					eWarning("frontend %d: device removed; event notifier stopped", m_dvbid);
					m_state = stateFailed;
					m_stateChanged(this);
				}
				break;
			}
			if (errno != EAGAIN)
				eDebug("frontend %d: FE_GET_EVENT failed (%m)", m_dvbid);
			break;
		}

		if (w < 0)
			continue;

		/* Loss notification can synchronously start another tuning, with SEC on timer. Remaining events belong
		   to old command until setFrontend flushes the queue and sends new command; neither LOCK nor TIMEOUT confirms it. */
		if (!m_simulate && m_state == stateTuning && !m_hds_timpi_zap.comanda_ms)
			continue;

		/* rejected command or out-of-range lock (m_hds_fara_prindere): until next command, events are read and
		   discarded (a lock left over from previous transponder no longer passes as lock for requested one) */
		if (m_hds_fara_prindere)
		{
			eDebug("(%d)fe event: status %x aruncat (comanda refuzata sau prindere departe)", m_dvbid, event.status);
			continue;
		}

#if HAVE_DVB_API_VERSION < 3
		if (event.type == FE_COMPLETION_EV)
#else
		eDebug("(%d)fe event: status %x, inversion %s, m_tuning %d", m_dvbid, event.status, (event.parameters.inversion == INVERSION_ON) ? "on" : "off", m_tuning);
		// During confirmation, even a queued LOCK can be stale. Drain the
		// burst and use the scheduled live read, without extending its deadline.
		if (m_state == stateLock && !m_hds_e_scanare && m_hds_scan_verificare->isActive() &&
			!(event.status & (FE_TIMEDOUT | FE_REINIT)))
			continue;
		if (event.status & FE_HAS_LOCK)
#endif
		{
			if (m_state == stateTuning && hdsPrindereDeparte())
			{
				/* locked far from requested frequency: treated as lost like tuning with no signal, via timeout() on timer
				   (without another tuning started from inside this loop) */
				hdsCadeLaSfarsitulSecventei();
				continue;
			}
			state = stateLock;
			m_tuning = 0;
			m_timeout->stop();
			m_hds_scan_verificare->stop();
		} else
		{
			if (m_tuning) {
				state = stateTuning;
#if HAVE_DVB_API_VERSION >= 3
				if (event.status & FE_TIMEDOUT) {
					eDebug("FE_TIMEDOUT! ..abort");
					m_tuneTimer->stop();
					timeout();
					return;
				}
				++m_tuning;
#else
				m_tuneTimer->stop();
				timeout();
#endif
			}
			else
			{
				// A second negative event after timeout is not a new loss of lock.
				// Keep the scheduled retry and still accept a late positive event.
				if (m_state == stateFailed)
					continue;
				/* DFE0312A (AS390, DM820 with si2183, 10914H2500): after initial lock, driver leaves an event without LOCK
				   (status 1) in queue; mistaken for signal loss, eDVBChannel retunes and picture appears only after ~5 s.
				   It is stale only if frontend is locked and current status (fresh FE_READ_STATUS, non-blocking) is also
				   locked; a failed read, simulation, or status without LOCK retains previous behavior (real loss,
				   antenna unplugged, drivers without current read). Subsequent queued events continue to be read.
				   [DFE0312A-START] */
				int hds_err = 0;
				bool hds_citit = m_state == stateLock && !m_simulate && m_fd >= 0;
				unsigned int hds_acum = hds_citit ? hdsCitesteBrut(hdscitiri::STARE, true, hds_err) : 0;
				if (hds_citit && !hds_err && (hds_acum & FE_HAS_LOCK)) /* [DFE0312A-END] */
				{
					eDebug("(%d)fe event: status %x vechi, starea de acum %x e prinsa: fara stateLostLock", m_dvbid,
						event.status, hds_acum);
					continue;
				}
#if HAVE_DVB_API_VERSION >= 3
				if (hds_citit && !hds_err && hdsDeferLoss(event.status, hds_acum))
					continue;
#endif
				hdsLostLock();
				continue;
			}
		}
		if (m_state != state)
		{
			if (state == stateLock && m_hds_timpi_zap.pornire_ms && !m_hds_timpi_zap.lock_ms)
				m_hds_timpi_zap.lock_ms = hdsjurnal::monotonMs();
			/* passive: no extra driver read at lock time (SNR is read by GUI when displayed) */
			if (state == stateLock && m_hds_jurnal.pornit_ms)
				hdsjtuner::prins(m_hds_jurnal, m_slotid, -1);
			m_hds_citiri.goleste(); m_hds_citiri_fundal.goleste(); /* state changed: retained values no longer belong to it (hdscitirifrontend.h) */
			m_state = state;
			m_stateChanged(this);
		}
	}
}

bool eDVBFrontend::hdsDeferLoss(unsigned event, unsigned status)
{
#if HAVE_DVB_API_VERSION >= 3
	if (m_type != feSatellite || m_blindscan || m_hds_e_scanare || !strcmp(m_hds_acordare.motiv, "scanare") ||
		((event | status) & (FE_TIMEDOUT | FE_REINIT)))
		return false;

	m_hds_loss_event = event;
	m_hds_loss_status = status;
	m_hds_scan_verificare->start(200, true);
	return m_hds_scan_verificare->isActive();
#else
	return false;
#endif
}

void eDVBFrontend::hdsVerifyFrontend()
{
	// A scan owns the timer only while acquiring lock. A zap, close, USB
	// removal or FBC lease release stops it before the frontend is reused.
	if (m_hds_e_scanare)
	{
		hdsScanVerifica();
		return;
	}
	if (m_state != stateLock || m_tuning || m_simulate || m_fd < 0 || m_type != feSatellite)
		return;

	int err = 0;
	unsigned status = hdsCitesteBrut(hdscitiri::STARE, true, err);
	unsigned long skipped = 0;
	if (m_hds_loss_log.lasa(skipped))
		hdsjurnal::scrief("tuner", hdsjurnal::INFO, "fe-sec",
			"slot=%d frontend=%d tp=%s event=0x%x status=0x%x recheck=0x%x errno=%d sec_timer=%d skipped=%lu",
			m_slotid, m_dvbid, m_hds_acordare.tp, m_hds_loss_event, m_hds_loss_status, status, err,
			m_tuneTimer->isActive() ? 1 : 0, skipped);
	if (err || !(status & FE_HAS_LOCK))
		hdsLostLock();
}

void eDVBFrontend::hdsLostLock()
{
	eDebug("stateLostLock");
	m_hds_scan_verificare->stop();
	if (!m_rotor_mode)
	{
		// a chain shared with a tuner in use keeps its switch state
		if (auto *root = hdsExclusiveSwitchRoot(this))
			root->m_data[CSW] = root->m_data[UCSW] = root->m_data[TONEBURST] = -1;
	}
	if (m_state == stateLostLock)
		return;
	hdsjtuner::pierdut(m_hds_jurnal, m_slotid);
	m_hds_citiri.goleste();
	m_hds_citiri_fundal.goleste();
	m_state = stateLostLock;
	m_stateChanged(this);
}

void eDVBFrontend::timeout()
{
	m_tuning = 0;
	m_hds_scan_verificare->stop();
	if (m_state == stateTuning)
	{
		if (m_hds_fara_prindere)
		{
			/* rejected command or out-of-range lock: reason already logged; driver state may belong to previous
			   transponder, so it is no longer read */
			m_hds_jurnal.pornit_ms = 0;
			m_hds_citiri.goleste(); m_hds_citiri_fundal.goleste();
			m_state = stateFailed;
			m_stateChanged(this);
			return;
		}
		// Lock may already be in driver while event is still in queue.
		int hds_err = 0;
		bool hds_citeste = !m_simulate && m_fd >= 0;
		int hds_stare = hds_citeste ? (int)hdsCitesteBrut(hdscitiri::STARE, true, hds_err) : -1;
		if (hds_citeste && !hds_err && (hds_stare & FE_HAS_LOCK) && !hdsPrindereDeparte())
		{
			if (m_hds_timpi_zap.pornire_ms && !m_hds_timpi_zap.lock_ms)
				m_hds_timpi_zap.lock_ms = hdsjurnal::monotonMs();
			if (m_hds_jurnal.pornit_ms)
				hdsjtuner::prins(m_hds_jurnal, m_slotid, -1);
			m_hds_citiri.goleste(); m_hds_citiri_fundal.goleste();
			m_state = stateLock;
			m_stateChanged(this);
			return;
		}
		/* failure path, after timeout (5-20 s): level distinguishes "nothing coming in" from "carrier present, but cannot decode";
		   direct read, bypassing tuner cache (lib/dvb/hdscitirifrontend.h) */
		hdsjtuner::faraSemnal(m_hds_jurnal, m_slotid, (hds_citeste && !hds_err) ? hds_stare : -1,
			(hds_citeste && m_hds_jurnal.pornit_ms) ? hdsCiteste(signalPower, true) : -1, hds_err);
		m_state = stateFailed;
		m_stateChanged(this);
	}
}

/* HDSatelit (0.7.4, scanning, 11.11.2026). A dead transponder with rate above 20000 kept scan waiting 5 s
   (timeout from calcLockTimeout); on Hotbird, for one tester, 52 transponders without signal out of 122 = ~260 s out
   of 13 minutes. During scan tuning (m_hds_e_scanare, from tune()), state is read once after HDS_SCAN_VERIFICARE_MS:
   without lock, without FE_HAS_SIGNAL, and without FE_HAS_CARRIER (driver sees nothing on frequency), tuning is
   failed immediately via timeout() (same path as at 5 s: another status read, "no signal after" log line, scan moves
   to next). With signal or carrier (weak transponder, still acquiring), it continues waiting up to 5 s as before. A
   failed read decides nothing. Zapping, recordings, and low symbol rates (10-20 s) are unaffected.
   WARNING: Octagon SF8008 driver (Si2166) never sets FE_HAS_SIGNAL and FE_HAS_CARRIER (11.11.2026: only SYNC while
   scanning, only LOCK when locked, and SYNC on dead transponders), so the rule there is a shorter timeout:
   "unlocked at 3 s = dead". On SF8008 test receiver, 467 tunings without DiSEqC and motor locked within at most 1.53 s from tune()
   (median 0.41 s), and after command driver locks in ~0.23 s; 3 s threshold leaves ~2x margin over slowest. */
void eDVBFrontend::hdsScanVerifica()
{
	if (m_simulate || m_state != stateTuning || !m_hds_e_scanare || m_fd < 0)
		return;
	int err = 0;
	int stare = (int)hdsCitesteBrut(hdscitiri::STARE, true, err);
	if (err || (stare & (FE_HAS_LOCK | FE_HAS_SIGNAL | FE_HAS_CARRIER)))
		return;
	eDebug("[SEC] scanare: fara semnal si fara purtatoare dupa %d ms (stare 0x%x), transponderul se da pierdut",
		(int)HDS_SCAN_VERIFICARE_MS, stare);
	m_timeout->stop();
	timeout();
}

#define INRANGE(X,Y,Z) (((X<=Y) && (Y<=Z))||((Z<=Y) && (Y<=X)) ? 1 : 0)

/* unsigned 32 bit division */
static inline uint32_t fe_udiv(uint32_t a, uint32_t b)
{
	return (a + b / 2) / b;
}

/* HDSatelit (lib/dvb/hdscitirifrontend.h): Python readers and converters receive the last measurement, and expired
   readings are requested on the native worker. No statistics ioctl on GUI, including the first request.
   The SEC loop and timeout() read directly (hdsCiteste(...,
   true)). HDSatelit (0.7.5, 13.11.2026, SEM): without signal locked (without FE_HAS_LOCK) level and quality are 0
   for all readers (info bar, second bar, list, signal screen, web). On the test receiver (Amiko, DVB-C/T2 tuner without cable) the
   driver gave 90% level and 2% quality (noise seen by AGC), and the screen said "no signal". The raw level remains
   in getFrontendStatus ("tuner_signal_power_raw"), for signal searching (Components/HdsGasireSemnal.py: level kept at
   ceiling with tuner unlocked). The state comes from the same memory per second (no extra reading while the tuner is
   locked, because "lock" is read anyway next to the level). A quality in dB without formula (0x12345678) remains as is. */
int eDVBFrontend::readFrontendData(int type)
{
	if (!m_simulate && (type == signalPower || type == signalQuality || type == signalQualitydB)
		&& !hdsCiteste(locked, false))
	{
		if (type == signalQualitydB && hdsCiteste(signalQualitydB, false) == 0x12345678)
			return 0x12345678;
		return 0;
	}
	return hdsCiteste(type, false);
}

/* XBS8: FE_GET_PROPERTY for DVBv5 statistics (lib/dvb/hdsstatdvb5.h takes ioctl as parameter) */
static int hdsIoctlStat(int fd, unsigned long cerere, struct dtv_properties *p)
{
	return ::ioctl(fd, cerere, p);
}

/* Raw device work has no reference to an Enigma object. The background
   reader opens its own readonly descriptor and owns private DVBv5 counters. */
static int hdsCitesteBrutFd(int fd, int fel, bool mn88472, hdsstat::Stare &stat, unsigned int &v)
{
	switch (fel)
	{
		case hdscitiri::BER:
			{
				if (mn88472 && !hdsstat::erori(hdsIoctlStat, fd, stat, v))
					return 0;
				uint32_t x = 0;
				int r = ::ioctl(fd, FE_READ_BER, &x);
				v = x;
				if (r < 0 && errno != ERANGE)
				{
					int e = errno ? errno : EIO;
					/* XBS8: DVBv5-only drivers (mn88472): errors from DTV_STAT_* (lib/dvb/hdsstatdvb5.h) */
					return hdsstat::erori(hdsIoctlStat, fd, stat, v) ? e : 0;
				}
				return 0; }
		case hdscitiri::SNR:
			{
				stat.snr_dvb5 = false;
				if (mn88472 && !hdsstat::calitate(hdsIoctlStat, fd, v))
				{
					stat.snr_dvb5 = true;
					return 0;
				}
				uint16_t x = 0;
				int r = ::ioctl(fd, FE_READ_SNR, &x);
				v = x;
				stat.snr_dvb5 = false;
				if (r < 0 && errno != ERANGE)
				{
					int e = errno ? errno : EIO;
					/* XBS8: DVBv5-only drivers (mn88472): DTV_STAT_CNR, already in hundredths of a dB */
					if (hdsstat::calitate(hdsIoctlStat, fd, v))
						return e;
					stat.snr_dvb5 = true;
				}
				return 0; }
		case hdscitiri::NIVEL:
			{
				if (mn88472 && !hdsstat::nivel(hdsIoctlStat, fd, v))
					return 0;
				uint16_t x = 0;
				int r = ::ioctl(fd, FE_READ_SIGNAL_STRENGTH, &x);
				v = x;
				if (r < 0 && errno != ERANGE)
				{
					int e = errno ? errno : EIO;
					/* XBS8: DVBv5-only drivers (mn88472): relative DTV_STAT_SIGNAL_STRENGTH, 0..65535 */
					return hdsstat::nivel(hdsIoctlStat, fd, v) ? e : 0;
				}
				return 0; }
		default:
			{
#if HAVE_DVB_API_VERSION < 3
				FrontendStatus x = 0;
#else
				fe_status_t x = (fe_status_t)0;
#endif
				int r = ::ioctl(fd, FE_READ_STATUS, &x);
				v = (unsigned int)x;
				return (r < 0 && errno != ERANGE) ? (errno ? errno : EIO) : 0; }
	}
}


unsigned int eDVBFrontend::hdsCitesteBrut(int fel, bool direct, int &err)
{
	const bool mn88472 = m_hds_mn88472;
	if (!direct)
	{
		auto r = m_hds_citiri_fundal.cere(m_fd >= 0 ? m_filename : "", hdscitiri::Fel(fel), m_hds_citiri.ttlMs(),
			[fel, mn88472](int fd, hdsstat::Stare &stat, unsigned int &v) {
				return hdsCitesteBrutFd(fd, fel, mn88472, stat, v);
			});
		err = r.err;
		if (fel == hdscitiri::SNR) m_hds_stat.snr_dvb5 = r.context.snr_dvb5;
		return r.val;
	}
	// SEC and tune timeout keep their explicit synchronous reads.
	hdscitiri::CeasMonoton ceas;
	const int fd = m_fd;
	return hdscitiri::cere(m_hds_citiri, hdscitiri::Fel(fel), true, ceas,
		[fd, fel, mn88472, this](unsigned int &v) {
			return hdsCitesteBrutFd(fd, fel, mn88472, m_hds_stat, v);
		}, err);
}

int eDVBFrontend::hdsCiteste(int type, bool direct)
{
	switch(type)
	{
		case bitErrorRate:
		{
			uint32_t ber=0;
			if (!m_simulate)
			{
				int err = 0;
				ber = hdsCitesteBrut(hdscitiri::BER, direct, err);
				if (err)
					eDebug("FE_READ_BER failed (%s)", strerror(err));
			}
			return ber;
		}
		case signalQuality:
		case signalQualitydB: /* this will move into the driver */
		{
			int sat_max = 1600; // for stv0288 / bsbe2
			int ter_max = 2400; // we assume a max of 24db here
			int cab_max = 4200; // we assume a max of 42db here
			int ret = 0x12345678;
			uint16_t snr=0;
			if (m_simulate)
				return 0;
			int hds_err = 0;
			snr = (uint16_t)hdsCitesteBrut(hdscitiri::SNR, direct, hds_err);
			if (hds_err)
				eDebug("FE_READ_SNR failed (%s)", strerror(hds_err));
			else if (m_hds_stat.snr_dvb5)
			{
				// XBS8: DTV_STAT_CNR (FE_READ_SNR rejected by driver), already in hundredths of a dB (lib/dvb/hdsstatdvb5.h)
				ret = snr;
			}
			else if (hdsdm920::calitate(m_description, snr, ret))
			{
				// Native DM920 Silicon tuners already report hundredths of dB.
			}
			else if (!strcmp(m_description, "BCM4501 (internal)"))
			{
				float SDS_SNRE = snr << 16;
				float snr_in_db;

				if (oparm.sat.system == eDVBFrontendParametersSatellite::System_DVB_S) // DVB-S1 / QPSK
				{
					static float SNR_COEFF[6] = {
						100.0 / 4194304.0,
						-7136.0 / 4194304.0,
						197418.0 / 4194304.0,
						-2602183.0 / 4194304.0,
						20377212.0 / 4194304.0,
						-37791203.0 / 4194304.0,
					};
					float fval1 = 12.44714 - (2.0 * log10(SDS_SNRE / 256.0)),
	    				  fval2 = pow(10.0, fval1)-1;
					fval1 = 10.0 * log10(fval2);

					if (fval1 < 10.0)
					{
						fval2 = SNR_COEFF[0];
						for (int i=1; i<6; ++i)
						{
							fval2 *= fval1;
							fval2 += SNR_COEFF[i];
						}
						fval1 = fval2;
					}
					snr_in_db = fval1;
				}
#if HAVE_DVB_API_VERSION >= 3
				else
				{
					float fval1 = SDS_SNRE / 268435456.0,
						  fval2, fval3, fval4;

					if (oparm.sat.modulation == eDVBFrontendParametersSatellite::Modulation_QPSK)
					{
						fval2 = 6.76;
						fval3 = 4.35;
					}
					else // 8PSK
					{
						fval1 *= 0.5;
						fval2 = 8.06;
						fval3 = 6.18;
					}
					fval4 = -10.0 * log10(fval1);
					fval1 = fval4;
					for (int i=0; i < 5; ++i)
						fval1 = fval4 - fval2 * log10(1.0+pow(10.0, (fval3-fval1)/fval2));
					snr_in_db = fval1;
				}
#endif
				sat_max = 1750;
				ret = (int)(snr_in_db * 100);
			}
			else if (strstr(m_description, "Alps BSBE1 C01A") ||
				strstr(m_description, "Alps -S(STV0288)"))
			{
				if (snr == 0)
					ret = 0;
				else if (snr == 0xFFFF) // i think this should not happen
					ret = 100*100;
				else
				{
					enum { REALVAL, REGVAL };
					const long CN_lookup[31][2] = {
						{20,8900}, {25,8680}, {30,8420}, {35,8217}, {40,7897},
						{50,7333}, {60,6747}, {70,6162}, {80,5580}, {90,5029},
						{100,4529}, {110,4080}, {120,3685}, {130,3316}, {140,2982},
						{150,2688}, {160,2418}, {170,2188}, {180,1982}, {190,1802},
						{200,1663}, {210,1520}, {220,1400}, {230,1295}, {240,1201},
						{250,1123}, {260,1058}, {270,1004}, {280,957}, {290,920},
						{300,890}
					};
					int add=strchr(m_description, '.') ? 0xA250 : 0xA100;
					long regval = 0xFFFF - ((snr / 3) + add), // revert some dvb api calulations to get the real register value
						Imin=0,
						Imax=30,
						i;
					if(INRANGE(CN_lookup[Imin][REGVAL],regval,CN_lookup[Imax][REGVAL]))
					{
						while((Imax-Imin)>1)
						{
							i=(Imax+Imin)/2;
							if(INRANGE(CN_lookup[Imin][REGVAL],regval,CN_lookup[i][REGVAL]))
								Imax = i;
							else
								Imin = i;
						}
						ret = (((regval - CN_lookup[Imin][REGVAL])
								* (CN_lookup[Imax][REALVAL] - CN_lookup[Imin][REALVAL])
								/ (CN_lookup[Imax][REGVAL] - CN_lookup[Imin][REGVAL]))
								+ CN_lookup[Imin][REALVAL]) * 10;
					}
					else
						ret = 100;
				}
			}
			else if (!strcmp(m_description, "Alps BSBE1 702A") ||  // some frontends with STV0299
				!strcmp(m_description, "Alps -S") ||
				!strcmp(m_description, "Philips -S") ||
				!strcmp(m_description, "LG -S") )
			{
				sat_max = 1500;
				ret = (int)((snr-39075)/17.647);
			} else if (!strcmp(m_description, "Alps BSBE2"))
			{
				ret = (int)((snr >> 7) * 10);
			} else if (!strcmp(m_description, "Philips CU1216Mk3"))
			{
				int mse = (~snr) & 0xFF;
				switch (parm_u_qam_modulation) {
				case QAM_16: ret = fe_udiv(1950000, (32 * mse) + 138) + 1000; break;
				case QAM_32: ret = fe_udiv(2150000, (40 * mse) + 500) + 1350; break;
				case QAM_64: ret = fe_udiv(2100000, (40 * mse) + 500) + 1250; break;
				case QAM_128: ret = fe_udiv(1850000, (38 * mse) + 400) + 1380; break;
				case QAM_256: ret = fe_udiv(1800000, (100 * mse) + 40) + 2030; break;
				default: break;
				}
			} else if (!strcmp(m_description, "Philips TU1216"))
			{
				snr = 0xFF - (snr & 0xFF);
				if (snr != 0)
					ret = 10 * (int)(-100 * (log10(snr) - log10(255)));
			}
			else if (strstr(m_description, "BCM4506") || strstr(m_description, "BCM4505"))
				ret = (snr * 100) >> 8;
			else if (!strcmp(m_description, "CXD1981"))
			{
				int mse = (~snr) & 0xFF;
				switch (parm_u_qam_modulation) {
					case QAM_16:
					case QAM_64:
					case QAM_256: ret = (int)(-950 * log(((double)mse) / 760)); break;
					case QAM_32:
					case QAM_128: ret = (int)(-875 * log(((double)mse) / 650)); break;

					default: break;
				}
			}
			// HiSilicon boards with libreader (Octagon SF8008, SF8008 MINI, the first Amiko Viper 4K): the driver gives the
			// SNR in 0.1 or 0.01 dB (lib/dvb/hdscalitate.h); other names are left as they were
			else
				hdscal::calitateTuner(m_description, snr, ret, sat_max, ter_max, cab_max);

			/* ATS0312A: au8522 and LGDT3306A report SNR in tenths of a dB (lib/dvb/hdsatsc.h); only on ATSC
			   tuners and only if no rule above read it */
			int atsc_max = hdsatsc::plafonCalitate(oparm.atsc.modulation, oparm.atsc.system);
			if (m_type == feATSC && ret == 0x12345678 && !hds_err)
				ret = hdsatsc::sutimiDinSnr(snr);

			if (type == signalQuality)
			{
				if (ret == 0x12345678) // no snr db calculation avail.. return untouched snr value..
					return snr;
				switch(m_type)
				{
					case feSatellite:
						return ret >= sat_max ? 65536 : ret * 65536 / sat_max;
					case feCable:
						return ret >= cab_max ? 65536 : ret * 65536 / cab_max;
					case feTerrestrial:
						return ret >= ter_max ? 65536 : ret * 65536 / ter_max;
					case feATSC:
						return ret >= atsc_max ? 65536 : ret * 65536 / atsc_max;
				}
			}
/* else
				eDebug("no SNR dB calculation for frontendtype %s yet", m_description); */
			return ret;
		}
		case signalPower:
		{
			uint16_t strength=0;
			bool citit = false;
			if (!m_simulate)
			{
				int err = 0;
				strength = (uint16_t)hdsCitesteBrut(hdscitiri::NIVEL, direct, err);
				if (err)
					eDebug("FE_READ_SIGNAL_STRENGTH failed (%s)", strerror(err));
				else
					citit = true;
			}
			if (!m_simulate && hdsdm920::nivelEstimat(m_description, strength))
			{
				// DM900/DM920 Broadcom FBC: no AGC in the driver, level estimated from the quality (lib/base/hdsdm920.h)
				int calitate16 = hdsCiteste(signalQuality, direct);
				int estimat = hdsdm920::nivelDinCalitate(calitate16);
				if (hdsdm920::jurnalAcum(m_slotid, ::time(0)))
				{
					int snr_err = 0;
					unsigned int snr_brut = hdsCitesteBrut(hdscitiri::SNR, false, snr_err);
					eDebug("[eDVBFrontend%d] %s: SNR brut %u (%d,%02d dB), calitate %d/65536, nivel brut %u, nivel estimat %d/65535",
						m_slotid, m_description, snr_brut, (int)((snr_brut * 100) >> 8) / 100, (int)((snr_brut * 100) >> 8) % 100,
						calitate16, (unsigned int)strength, estimat);
				}
				return estimat;
			}
			// a failed read (or simulated frontend) remains 0: on DM820 the byte is AGC gain, and 0 would result in full level
			if (!citit)
				return 0;
			return hdsdm920::nivel(m_description, strength);
		}
		case locked:
		{
#if HAVE_DVB_API_VERSION < 3
			FrontendStatus status=0;
#else
			fe_status_t status;
#endif
			if (!m_simulate)
			{
				int err = 0;
#if HAVE_DVB_API_VERSION < 3
				status = (FrontendStatus)hdsCitesteBrut(hdscitiri::STARE, direct, err);
#else
				status = (fe_status_t)hdsCitesteBrut(hdscitiri::STARE, direct, err);
#endif
				if (err)
					eDebug("FE_READ_STATUS failed (%s)", strerror(err));
				return !!(status&FE_HAS_LOCK);
			}
			return 1;
		}
		case synced:
		{
#if HAVE_DVB_API_VERSION < 3
			FrontendStatus status=0;
#else
			fe_status_t status;
#endif
			if (!m_simulate)
			{
				int err = 0;
#if HAVE_DVB_API_VERSION < 3
				status = (FrontendStatus)hdsCitesteBrut(hdscitiri::STARE, direct, err);
#else
				status = (fe_status_t)hdsCitesteBrut(hdscitiri::STARE, direct, err);
#endif
				if (err)
					eDebug("FE_READ_STATUS failed (%s)", strerror(err));
				return !!(status&FE_HAS_SYNC);
			}
			return 1;
		}
		case frontendNumber:
			return m_slotid;
	}
	return 0;
}

void PutToDict(ePyObject &dict, const char*key, long value)
{
	ePyObject item = PyLong_FromLong(value);
	if (item)
	{
		if (PyDict_SetItemString(dict, key, item))
			eDebug("put %s to dict failed", key);
		Py_DECREF(item);
	}
	else
		eDebug("could not create PyObject for %s", key);
}

void PutToDict(ePyObject &dict, const char*key, ePyObject item)
{
	if (item)
	{
		if (PyDict_SetItemString(dict, key, item))
			eDebug("put %s to dict failed", key);
		Py_DECREF(item);
	}
	else
		eDebug("invalid PyObject for %s", key);
}

void PutToDict(ePyObject &dict, const char*key, const char *value)
{
	ePyObject item = PyUnicode_FromString(value);
	if (item)
	{
		if (PyDict_SetItemString(dict, key, item))
			eDebug("put %s to dict failed", key);
		Py_DECREF(item);
	}
	else
		eDebug("could not create PyObject for %s", key);
}

// requested stream (driver does not return it: tuner's get_frontend is empty), so frontend read data also takes it
// from tuning parameters
static void PutMultistreamDataToDict(ePyObject &dict, const eDVBFrontendParametersSatellite &feparm)
{
	PutToDict(dict, "is_id", hdsms::isiNormalizat(feparm.is_id));
	PutToDict(dict, "pls_mode", feparm.pls_mode);
	PutToDict(dict, "pls_code", feparm.pls_code & hdsms::PLS_MASCA);
	PutToDict(dict, "t2mi_plp_id", feparm.t2mi_plp_id);
	PutToDict(dict, "t2mi_pid", feparm.t2mi_pid);
}

void PutSatelliteDataToDict(ePyObject &dict, eDVBFrontendParametersSatellite &feparm)
{
	PutToDict(dict, "tuner_type", "DVB-S");
	PutToDict(dict, "frequency", feparm.frequency);
	PutToDict(dict, "symbol_rate", feparm.symbol_rate);
	PutToDict(dict, "orbital_position", feparm.orbital_position);
	PutToDict(dict, "inversion", feparm.inversion);
	PutToDict(dict, "fec_inner", feparm.fec);
	PutToDict(dict, "modulation", feparm.modulation);
	PutToDict(dict, "polarization", feparm.polarisation);
	if (feparm.system == eDVBFrontendParametersSatellite::System_DVB_S2)
	{
		PutToDict(dict, "rolloff", feparm.rolloff);
		PutToDict(dict, "pilot", feparm.pilot);
	}
	PutToDict(dict, "system", feparm.system);
	PutMultistreamDataToDict(dict, feparm);
}

void PutTerrestrialDataToDict(ePyObject &dict, eDVBFrontendParametersTerrestrial &feparm)
{
	PutToDict(dict, "tuner_type", "DVB-T");
	PutToDict(dict, "frequency", feparm.frequency);
	PutToDict(dict, "bandwidth", feparm.bandwidth);
	PutToDict(dict, "code_rate_lp", feparm.code_rate_LP);
	PutToDict(dict, "code_rate_hp", feparm.code_rate_HP);
	PutToDict(dict, "constellation", feparm.modulation);
	PutToDict(dict, "transmission_mode", feparm.transmission_mode);
	PutToDict(dict, "guard_interval", feparm.guard_interval);
	PutToDict(dict, "hierarchy_information", feparm.hierarchy);
	PutToDict(dict, "inversion", feparm.inversion);
	PutToDict(dict, "system", hdster::sistemNormalizat(feparm.system));
	PutToDict(dict, "plp_id", hdster::plpNormalizat(feparm.system, feparm.plp_id));
}

void PutCableDataToDict(ePyObject &dict, eDVBFrontendParametersCable &feparm)
{
	PutToDict(dict, "tuner_type", "DVB-C");
	PutToDict(dict, "frequency", feparm.frequency);
	PutToDict(dict, "symbol_rate", feparm.symbol_rate);
	PutToDict(dict, "modulation", feparm.modulation);
	PutToDict(dict, "inversion", feparm.inversion);
	PutToDict(dict, "fec_inner", feparm.fec_inner);
}

/* ATSC: same keys as OE-Alliance lists (tuner_type "ATSC"; frequency in Hz, modulation, inversion, system) */
void PutATSCDataToDict(ePyObject &dict, eDVBFrontendParametersATSC &feparm)
{
	PutToDict(dict, "tuner_type", "ATSC");
	PutToDict(dict, "frequency", feparm.frequency);
	PutToDict(dict, "modulation", hdsatsc::modulatieNormalizata(feparm.modulation));
	PutToDict(dict, "inversion", hdsatsc::inversareNormalizata(feparm.inversion));
	PutToDict(dict, "system", hdsatsc::sistemNormalizat(feparm.system, feparm.modulation));
}

#if HAVE_DVB_API_VERSION >= 5
static void fillDictWithSatelliteData(ePyObject dict, const FRONTENDPARAMETERS &parm, struct dtv_property *p, long freq_offset, bool freq_inversat, int orb_pos, int polarization)
{
	long tmp=0;
	/* RPA0612A: in C-band (LNB oscillator above frequency) the read IF is subtracted (lib/dvb/hdsfrecventaif.h) */
	int frequency = hdsfrecventaif::frecventa(parm_frequency, freq_offset, freq_inversat);
	PutToDict(dict, "frequency", frequency);
	PutToDict(dict, "symbol_rate", parm_u_qpsk_symbol_rate);
	PutToDict(dict, "orbital_position", orb_pos);
	PutToDict(dict, "polarization", polarization);

	switch(parm_u_qpsk_fec_inner)
	{
	case FEC_1_2: tmp = eDVBFrontendParametersSatellite::FEC_1_2; break;
	case FEC_2_3: tmp = eDVBFrontendParametersSatellite::FEC_2_3; break;
	case FEC_3_4: tmp = eDVBFrontendParametersSatellite::FEC_3_4; break;
	case FEC_3_5: tmp = eDVBFrontendParametersSatellite::FEC_3_5; break;
	case FEC_4_5: tmp = eDVBFrontendParametersSatellite::FEC_4_5; break;
	case FEC_5_6: tmp = eDVBFrontendParametersSatellite::FEC_5_6; break;
	case FEC_7_8: tmp = eDVBFrontendParametersSatellite::FEC_7_8; break;
	case FEC_8_9: tmp = eDVBFrontendParametersSatellite::FEC_8_9; break;
	case FEC_9_10: tmp = eDVBFrontendParametersSatellite::FEC_9_10; break;
	case FEC_NONE: tmp = eDVBFrontendParametersSatellite::FEC_None; break;
	case FEC_AUTO: tmp = eDVBFrontendParametersSatellite::FEC_Auto; break;
	default: eDebug("got unsupported FEC from frontend! report as FEC_AUTO!\n");
	}
	PutToDict(dict, "fec_inner", tmp);

	switch (p[0].u.data)
	{
	default: eDebug("got unsupported system from frontend! report as DVBS!");
	case SYS_DVBS: tmp = eDVBFrontendParametersSatellite::System_DVB_S; break;
	case SYS_DVBS2:
	case hdsms::SISTEM_S2X: /* our DVB-S2 transponder, requested this way for 16/32APSK */
	{
		switch (p[2].u.data)
		{
		default: eDebug("got unsupported rolloff from frontend! report as 0_20!");
		case ROLLOFF_20: tmp = eDVBFrontendParametersSatellite::RollOff_alpha_0_20; break;
		case ROLLOFF_25: tmp = eDVBFrontendParametersSatellite::RollOff_alpha_0_25; break;
		case ROLLOFF_35: tmp = eDVBFrontendParametersSatellite::RollOff_alpha_0_35; break;
		}
		PutToDict(dict, "rolloff", tmp);

		switch (p[3].u.data)
		{
		case PILOT_OFF: tmp = eDVBFrontendParametersSatellite::Pilot_Off; break;
		case PILOT_ON: tmp = eDVBFrontendParametersSatellite::Pilot_On; break;
		case PILOT_AUTO: tmp = eDVBFrontendParametersSatellite::Pilot_Unknown; break;
		}
		PutToDict(dict, "pilot", tmp);

		tmp = eDVBFrontendParametersSatellite::System_DVB_S2; break;
	}
	}
	PutToDict(dict, "system", tmp);

	switch (p[1].u.data)
	{
	default: eDebug("got unsupported modulation from frontend! report as QPSK!");
	case QPSK: tmp = eDVBFrontendParametersSatellite::Modulation_QPSK; break;
	case PSK_8: tmp = eDVBFrontendParametersSatellite::Modulation_8PSK; break;
	case APSK_16: tmp = eDVBFrontendParametersSatellite::Modulation_16APSK; break;
	case APSK_32: tmp = eDVBFrontendParametersSatellite::Modulation_32APSK; break;
	}
	PutToDict(dict, "modulation", tmp);
}

#else
static void fillDictWithSatelliteData(ePyObject dict, const FRONTENDPARAMETERS &parm, long freq_offset, bool freq_inversat, int orb_pos, int polarization)
{
	long tmp=0;
	int frequency = hdsfrecventaif::frecventa(parm_frequency, freq_offset, freq_inversat);
	PutToDict(dict, "frequency", frequency);
	PutToDict(dict, "symbol_rate", parm_u_qpsk_symbol_rate);
	PutToDict(dict, "orbital_position", orb_pos);
	PutToDict(dict, "polarization", polarization);

	switch((int)parm_u_qpsk_fec_inner)
	{
	case FEC_1_2: tmp = eDVBFrontendParametersSatellite::FEC_1_2; break;
	case FEC_2_3: tmp = eDVBFrontendParametersSatellite::FEC_2_3; break;
	case FEC_3_4: tmp = eDVBFrontendParametersSatellite::FEC_3_4; break;
	case FEC_5_6: tmp = eDVBFrontendParametersSatellite::FEC_5_6; break;
	case FEC_7_8: tmp = eDVBFrontendParametersSatellite::FEC_7_8; break;
	case FEC_NONE: tmp = eDVBFrontendParametersSatellite::FEC_None; break;
	default:
	case FEC_AUTO: tmp = eDVBFrontendParametersSatellite::FEC_Auto; break;
#if HAVE_DVB_API_VERSION >=3
	case FEC_S2_8PSK_1_2:
	case FEC_S2_QPSK_1_2: tmp = eDVBFrontendParametersSatellite::FEC_1_2; break;
	case FEC_S2_8PSK_2_3:
	case FEC_S2_QPSK_2_3: tmp = eDVBFrontendParametersSatellite::FEC_2_3; break;
	case FEC_S2_8PSK_3_4:
	case FEC_S2_QPSK_3_4: tmp = eDVBFrontendParametersSatellite::FEC_3_4; break;
	case FEC_S2_8PSK_5_6:
	case FEC_S2_QPSK_5_6: tmp = eDVBFrontendParametersSatellite::FEC_5_6; break;
	case FEC_S2_8PSK_7_8:
	case FEC_S2_QPSK_7_8: tmp = eDVBFrontendParametersSatellite::FEC_7_8; break;
	case FEC_S2_8PSK_8_9:
	case FEC_S2_QPSK_8_9: tmp = eDVBFrontendParametersSatellite::FEC_8_9; break;
	case FEC_S2_8PSK_3_5:
	case FEC_S2_QPSK_3_5: tmp = eDVBFrontendParametersSatellite::FEC_3_5; break;
	case FEC_S2_8PSK_4_5:
	case FEC_S2_QPSK_4_5: tmp = eDVBFrontendParametersSatellite::FEC_4_5; break;
	case FEC_S2_8PSK_9_10:
	case FEC_S2_QPSK_9_10: tmp = eDVBFrontendParametersSatellite::FEC_9_10; break;
#endif
	}
	PutToDict(dict, "fec_inner", tmp);
#if HAVE_DVB_API_VERSION >=3
	PutToDict(dict, "modulation",
		parm_u_qpsk_fec_inner > FEC_S2_QPSK_9_10 ?
			eDVBFrontendParametersSatellite::Modulation_8PSK :
			eDVBFrontendParametersSatellite::Modulation_QPSK );
	if (parm_u_qpsk_fec_inner > FEC_AUTO)
	{
		switch(parm_inversion & 0xc)
		{
		default: // unknown rolloff
		case 0: tmp = eDVBFrontendParametersSatellite::RollOff_alpha_0_35; break;
		case 4: tmp = eDVBFrontendParametersSatellite::RollOff_alpha_0_25; break;
		case 8: tmp = eDVBFrontendParametersSatellite::RollOff_alpha_0_20; break;
		}
		PutToDict(dict, "rolloff", tmp);
		switch(parm_inversion & 0x30)
		{
		case 0: tmp = eDVBFrontendParametersSatellite::Pilot_Off; break;
		case 0x10: tmp = eDVBFrontendParametersSatellite::Pilot_On; break;
		case 0x20: tmp = eDVBFrontendParametersSatellite::Pilot_Unknown; break;
		}
		PutToDict(dict, "pilot", tmp);
		tmp = eDVBFrontendParametersSatellite::System_DVB_S2;
	}
	else
		tmp = eDVBFrontendParametersSatellite::System_DVB_S;
#else
	PutToDict(dict, "modulation", eDVBFrontendParametersSatellite::Modulation_QPSK );
	tmp = eDVBFrontendParametersSatellite::System_DVB_S;
#endif
	PutToDict(dict, "system", tmp);
}
#endif

static void fillDictWithCableData(ePyObject dict, const FRONTENDPARAMETERS &parm)
{
	long tmp=0;
#if HAVE_DVB_API_VERSION < 3
	PutToDict(dict, "frequency", parm_frequency);
#else
	PutToDict(dict, "frequency", parm_frequency/1000);
#endif
	PutToDict(dict, "symbol_rate", parm_u_qam_symbol_rate);
	switch(parm_u_qam_fec_inner)
	{
	case FEC_NONE: tmp = eDVBFrontendParametersCable::FEC_None; break;
	case FEC_1_2: tmp = eDVBFrontendParametersCable::FEC_1_2; break;
	case FEC_2_3: tmp = eDVBFrontendParametersCable::FEC_2_3; break;
	case FEC_3_4: tmp = eDVBFrontendParametersCable::FEC_3_4; break;
	case FEC_5_6: tmp = eDVBFrontendParametersCable::FEC_5_6; break;
	case FEC_7_8: tmp = eDVBFrontendParametersCable::FEC_7_8; break;
#if HAVE_DVB_API_VERSION >= 3
	case FEC_8_9: tmp = eDVBFrontendParametersCable::FEC_7_8; break;
#endif
	default:
	case FEC_AUTO: tmp = eDVBFrontendParametersCable::FEC_Auto; break;
	}
	PutToDict(dict, "fec_inner", tmp);
	switch(parm_u_qam_modulation)
	{
	case QAM_16: tmp = eDVBFrontendParametersCable::Modulation_QAM16; break;
	case QAM_32: tmp = eDVBFrontendParametersCable::Modulation_QAM32; break;
	case QAM_64: tmp = eDVBFrontendParametersCable::Modulation_QAM64; break;
	case QAM_128: tmp = eDVBFrontendParametersCable::Modulation_QAM128; break;
	case QAM_256: tmp = eDVBFrontendParametersCable::Modulation_QAM256; break;
	default:
	case QAM_AUTO:   tmp = eDVBFrontendParametersCable::Modulation_Auto; break;
	}
	PutToDict(dict, "modulation", tmp);
}

/* system and plp_id: what FE_GET_PROPERTY returned (DTV_DELIVERY_SYSTEM, DTV_STREAM_ID), or what was requested at tuning
   when driver doesn't provide them; bandwidth in Hz from DTV_BANDWIDTH_HZ (0 = unread: taken from legacy struct);
   frequency reported by tuner only when possible, otherwise tuned frequency (hdster::frecventaTunerului, same rule
   as scan save: a combined DVB-T2/C tuner may report a raw value) */
static void fillDictWithTerrestrialData(ePyObject dict, const FRONTENDPARAMETERS &parm, int system, int plp_id,
	unsigned int bandwidth_hz, unsigned int frecventa_acordata)
{
	long tmp=0;
	PutToDict(dict, "frequency", (long)hdster::frecventaTunerului(frecventa_acordata, parm_frequency));
	if (bandwidth_hz)
		tmp = hdster::latimeDinHz(bandwidth_hz);
	else switch (parm_u_ofdm_bandwidth)
	{
	case BANDWIDTH_8_MHZ: tmp = eDVBFrontendParametersTerrestrial::Bandwidth_8MHz; break;
	case BANDWIDTH_7_MHZ: tmp = eDVBFrontendParametersTerrestrial::Bandwidth_7MHz; break;
	case BANDWIDTH_6_MHZ: tmp = eDVBFrontendParametersTerrestrial::Bandwidth_6MHz; break;
#if HAVE_DVB_API_VERSION >= 5
	case BANDWIDTH_5_MHZ: tmp = eDVBFrontendParametersTerrestrial::Bandwidth_5MHz; break;
	case BANDWIDTH_10_MHZ: tmp = eDVBFrontendParametersTerrestrial::Bandwidth_10MHz; break;
	case BANDWIDTH_1_712_MHZ: tmp = eDVBFrontendParametersTerrestrial::Bandwidth_1_712MHz; break;
#endif
	default:
	case BANDWIDTH_AUTO: tmp = eDVBFrontendParametersTerrestrial::Bandwidth_Auto; break;
	}
	PutToDict(dict, "bandwidth", tmp);
	for (int hp = 0; hp < 2; ++hp)
	{
		switch (hp ? parm_u_ofdm_code_rate_HP : parm_u_ofdm_code_rate_LP)
		{
		case FEC_1_2: tmp = eDVBFrontendParametersTerrestrial::FEC_1_2; break;
		case FEC_2_3: tmp = eDVBFrontendParametersTerrestrial::FEC_2_3; break;
		case FEC_3_4: tmp = eDVBFrontendParametersTerrestrial::FEC_3_4; break;
		case FEC_5_6: tmp = eDVBFrontendParametersTerrestrial::FEC_5_6; break;
		case FEC_7_8: tmp = eDVBFrontendParametersTerrestrial::FEC_7_8; break;
#if HAVE_DVB_API_VERSION >= 5
		case FEC_8_9: tmp = eDVBFrontendParametersTerrestrial::FEC_8_9; break;
		case FEC_3_5: tmp = eDVBFrontendParametersTerrestrial::FEC_3_5; break;
		case FEC_4_5: tmp = eDVBFrontendParametersTerrestrial::FEC_4_5; break;
#endif
		default:
		case FEC_AUTO: tmp = eDVBFrontendParametersTerrestrial::FEC_Auto; break;
		}
		PutToDict(dict, hp ? "code_rate_hp" : "code_rate_lp", tmp);
	}
	switch (parm_u_ofdm_constellation)
	{
	case QPSK: tmp = eDVBFrontendParametersTerrestrial::Modulation_QPSK; break;
	case QAM_16: tmp = eDVBFrontendParametersTerrestrial::Modulation_QAM16; break;
	case QAM_64: tmp = eDVBFrontendParametersTerrestrial::Modulation_QAM64; break;
	case QAM_256: tmp = eDVBFrontendParametersTerrestrial::Modulation_QAM256; break;
	default:
	case QAM_AUTO: tmp = eDVBFrontendParametersTerrestrial::Modulation_Auto; break;
	}
	PutToDict(dict, "constellation", tmp);
	switch (parm_u_ofdm_transmission_mode)
	{
	case TRANSMISSION_MODE_2K: tmp = eDVBFrontendParametersTerrestrial::TransmissionMode_2k; break;
	case TRANSMISSION_MODE_8K: tmp = eDVBFrontendParametersTerrestrial::TransmissionMode_8k; break;
#if HAVE_DVB_API_VERSION >= 5
	case TRANSMISSION_MODE_4K: tmp = eDVBFrontendParametersTerrestrial::TransmissionMode_4k; break;
	case TRANSMISSION_MODE_1K: tmp = eDVBFrontendParametersTerrestrial::TransmissionMode_1k; break;
	case TRANSMISSION_MODE_16K: tmp = eDVBFrontendParametersTerrestrial::TransmissionMode_16k; break;
	case TRANSMISSION_MODE_32K: tmp = eDVBFrontendParametersTerrestrial::TransmissionMode_32k; break;
#endif
	default:
	case TRANSMISSION_MODE_AUTO: tmp = eDVBFrontendParametersTerrestrial::TransmissionMode_Auto; break;
	}
	PutToDict(dict, "transmission_mode", tmp);
	switch (parm_u_ofdm_guard_interval)
	{
		case GUARD_INTERVAL_1_32: tmp = eDVBFrontendParametersTerrestrial::GuardInterval_1_32; break;
		case GUARD_INTERVAL_1_16: tmp = eDVBFrontendParametersTerrestrial::GuardInterval_1_16; break;
		case GUARD_INTERVAL_1_8: tmp = eDVBFrontendParametersTerrestrial::GuardInterval_1_8; break;
		case GUARD_INTERVAL_1_4: tmp = eDVBFrontendParametersTerrestrial::GuardInterval_1_4; break;
#if HAVE_DVB_API_VERSION >= 5
		case GUARD_INTERVAL_1_128: tmp = eDVBFrontendParametersTerrestrial::GuardInterval_1_128; break;
		case GUARD_INTERVAL_19_128: tmp = eDVBFrontendParametersTerrestrial::GuardInterval_19_128; break;
		case GUARD_INTERVAL_19_256: tmp = eDVBFrontendParametersTerrestrial::GuardInterval_19_256; break;
#endif
		default:
		case GUARD_INTERVAL_AUTO: tmp = eDVBFrontendParametersTerrestrial::GuardInterval_Auto; break;
	}
	PutToDict(dict, "guard_interval", tmp);
	switch (parm_u_ofdm_hierarchy_information)
	{
		case HIERARCHY_NONE: tmp = eDVBFrontendParametersTerrestrial::Hierarchy_None; break;
		case HIERARCHY_1: tmp = eDVBFrontendParametersTerrestrial::Hierarchy_1; break;
		case HIERARCHY_2: tmp = eDVBFrontendParametersTerrestrial::Hierarchy_2; break;
		case HIERARCHY_4: tmp = eDVBFrontendParametersTerrestrial::Hierarchy_4; break;
		default:
		case HIERARCHY_AUTO: tmp = eDVBFrontendParametersTerrestrial::Hierarchy_Auto; break;
	}
	PutToDict(dict, "hierarchy_information", tmp);
	PutToDict(dict, "system", hdster::sistemNormalizat(system));
	PutToDict(dict, "plp_id", hdster::plpNormalizat(system, plp_id));
}

/* ATSC after lock: frequency and modulation reported by driver (FE_GET_FRONTEND), when reported; system as tuned */
static void fillDictWithATSCData(ePyObject dict, const FRONTENDPARAMETERS &parm, const eDVBFrontendParametersATSC &acordat)
{
	PutToDict(dict, "frequency", (long)(parm_frequency ? parm_frequency : acordat.frequency));
	int modulatie = hdsatsc::modulatieDinNucleu(parm.u.vsb.modulation);
	if (modulatie == hdsatsc::MOD_AUTO)
		modulatie = hdsatsc::modulatieNormalizata(acordat.modulation);
	PutToDict(dict, "modulation", modulatie);
	PutToDict(dict, "system", hdsatsc::sistemNormalizat(acordat.system, acordat.modulation));
}

void eDVBFrontend::getFrontendStatus(ePyObject dest)
{
	if (dest && PyDict_Check(dest))
	{
		const char *tmp = "UNKNOWN";
		switch(m_state)
		{
			case stateIdle:
				tmp="IDLE";
				break;
			case stateTuning:
				tmp="TUNING";
				break;
			case stateFailed:
				tmp="FAILED";
				break;
			case stateLock:
				tmp="LOCKED";
				break;
			case stateLostLock:
				tmp="LOSTLOCK";
				break;
			default:
				break;
		}
		PutToDict(dest, "tuner_state", tmp);
		// Keep the public countdown nonnegative. Python must not restart an exhausted channel.
		PutToDict(dest, "hds_reincercare_s", m_hds_reincercare_s < 0 ? 0 : m_hds_reincercare_s);
		PutToDict(dest, "hds_reincercare_epuizata", m_hds_reincercare_s < 0 ? 1 : 0);
		PutToDict(dest, "hds_comanda_refuzata", m_hds_fara_prindere ? 1 : 0);
		PutToDict(dest, "tuner_locked", readFrontendData(locked));
		PutToDict(dest, "tuner_synced", readFrontendData(synced));
		PutToDict(dest, "tuner_bit_error_rate", readFrontendData(bitErrorRate));
		PutToDict(dest, "tuner_signal_quality", readFrontendData(signalQuality));
		int sigQualitydB = readFrontendData(signalQualitydB);
		// Public dictionary preserves numeric signal fields even without dB read.
		PutToDict(dest, "tuner_signal_quality_db", sigQualitydB == 0x12345678 ? 0 : sigQualitydB);
		PutToDict(dest, "tuner_signal_power", readFrontendData(signalPower));
		/* SEM 0.7.5: level as reported by driver, even without lock (for signal finder only) */
		PutToDict(dest, "tuner_signal_power_raw", hdsCiteste(signalPower, false));
	}
}

/* HDSatelit: tuner status read counters (all tuners, lib/dvb/hdscitirifrontend.h), for CPU report
   (Components/HdsProcesorRaport.py). Unsigned 32-bit numbers that can wrap around: use differences.
   ttl_ms: cache TTL on standard I2C and on very slow I2C. */
PyObject *getFrontendReadCounts()
{
	hdscitiri::Contoare &c = hdscitiri::contoare();
	ePyObject d = PyDict_New();
	if (!d)
		Py_RETURN_NONE;
	PutToDict(d, "cereri", ePyObject(PyLong_FromUnsignedLong(c.cereri.load(std::memory_order_relaxed))));
	PutToDict(d, "din_memorie", ePyObject(PyLong_FromUnsignedLong(c.din_memorie.load(std::memory_order_relaxed))));
	PutToDict(d, "ioctl", ePyObject(PyLong_FromUnsignedLong(c.ioctl.load(std::memory_order_relaxed))));
	PutToDict(d, "ioctl_direct", ePyObject(PyLong_FromUnsignedLong(c.ioctl_direct.load(std::memory_order_relaxed))));
	PutToDict(d, "erori", ePyObject(PyLong_FromUnsignedLong(c.erori.load(std::memory_order_relaxed))));
	PutToDict(d, "us_ioctl", ePyObject(PyLong_FromUnsignedLong(c.us_ioctl.load(std::memory_order_relaxed))));
	PutToDict(d, "ttl_ms", (long)hdscitiri::TTL_MS);
	PutToDict(d, "ttl_lent_ms", (long)hdscitiri::TTL_LENT_MS);
	return d;
}

#if HAVE_DVB_API_VERSION >= 5
/* Each optional query has its own transaction. One unsupported command must not discard other readings. */
static bool hdsReadProperty(int fd, struct dtv_property &property, unsigned int command)
{
	memset(&property, 0, sizeof(property));
	property.cmd = command;
	struct dtv_properties request;
	request.num = 1;
	request.props = &property;
	if (::ioctl(fd, FE_GET_PROPERTY, &request) < 0 || property.result < 0)
	{
		property.result = -1;
		return false;
	}
	return true;
}
#endif

void eDVBFrontend::getTransponderData(ePyObject dest, bool original)
{
	if (dest && PyDict_Check(dest))
	{
		PutToDict(dest, "hds_modcod_read", (long)0);
		FRONTENDPARAMETERS front;
#if HAVE_DVB_API_VERSION >= 5
		struct dtv_property p[4] = {};
#endif
		// terrestrial: system and tuned PLP; if driver doesn't report them, they remain as requested at tuning
		int ter_system = oparm.ter.system, ter_plp = oparm.ter.plp_id;
		unsigned int ter_bw_hz = 0;
		if (m_simulate || m_fd == -1 || original)
			original = true;
		else if (ioctl(m_fd, FE_GET_FRONTEND, &front)<0)
		{
			eDebug("FE_GET_FRONTEND failed (%m)");
			original = true;
		}
#if HAVE_DVB_API_VERSION >= 5
		if (!original && m_type == feSatellite)
		{
			hdsReadProperty(m_fd, p[0], DTV_DELIVERY_SYSTEM);
			hdsReadProperty(m_fd, p[1], DTV_MODULATION);
			hdsReadProperty(m_fd, p[2], DTV_ROLLOFF);
			hdsReadProperty(m_fd, p[3], DTV_PILOT);
		}
		if (!original && m_type == feTerrestrial)
		{
			struct dtv_property tp[3];
			if (hdsReadProperty(m_fd, tp[0], DTV_DELIVERY_SYSTEM))
			{
				if (tp[0].u.data == SYS_DVBT2)
					ter_system = eDVBFrontendParametersTerrestrial::System_DVB_T2;
				else if (tp[0].u.data == SYS_DVBT)
					ter_system = eDVBFrontendParametersTerrestrial::System_DVB_T;
			}
			if (hdsReadProperty(m_fd, tp[1], DTV_STREAM_ID) &&
				ter_system == eDVBFrontendParametersTerrestrial::System_DVB_T2 && tp[1].u.data <= 255)
				ter_plp = tp[1].u.data;
			if (hdsReadProperty(m_fd, tp[2], DTV_BANDWIDTH_HZ))
				ter_bw_hz = tp[2].u.data;
		}
#endif
		PutToDict(dest, "transponder_data_original", (long)original);
		if (original)
		{
			switch(m_type)
			{
				case feSatellite:
					PutSatelliteDataToDict(dest, oparm.sat);
					break;
				case feCable:
					PutCableDataToDict(dest, oparm.cab);
					break;
				case feTerrestrial:
					PutTerrestrialDataToDict(dest, oparm.ter);
					break;
				case feATSC:
					PutATSCDataToDict(dest, oparm.atsc);
					break;
			}
		}
		else
		{
			FRONTENDPARAMETERS &parm = front;
			long tmp = eDVBFrontendParametersSatellite::Inversion_Unknown;
			switch(parm_inversion & 3)
			{
				case INVERSION_ON:
					tmp = eDVBFrontendParametersSatellite::Inversion_On;
					break;
				case INVERSION_OFF:
					tmp = eDVBFrontendParametersSatellite::Inversion_Off;
				default:
					break;
			}
			PutToDict(dest, "inversion", tmp);
			switch(m_type)
			{
				case feSatellite:
#if HAVE_DVB_API_VERSION >= 5
					fillDictWithSatelliteData(dest, parm, p, m_data[FREQ_OFFSET], m_data[FREQ_INVERSAT] == 1, oparm.sat.orbital_position, oparm.sat.polarisation);
					if (p[0].result < 0) PutToDict(dest, "system", oparm.sat.system);
					if (p[1].result < 0) PutToDict(dest, "modulation", oparm.sat.modulation);
					if (p[2].result < 0) PutToDict(dest, "rolloff", oparm.sat.rolloff);
					if (p[3].result < 0) PutToDict(dest, "pilot", oparm.sat.pilot);
					PutToDict(dest, "hds_modcod_read", (long)(p[0].result == 0 && p[1].result == 0));
#else
					fillDictWithSatelliteData(dest, parm, m_data[FREQ_OFFSET], m_data[FREQ_INVERSAT] == 1, oparm.sat.orbital_position, oparm.sat.polarisation);
#endif
					PutMultistreamDataToDict(dest, oparm.sat);
					break;
				case feCable:
					fillDictWithCableData(dest, parm);
					break;
				case feTerrestrial:
					fillDictWithTerrestrialData(dest, parm, ter_system, ter_plp, ter_bw_hz, oparm.ter.frequency);
					break;
				case feATSC:
					PutToDict(dest, "tuner_type", "ATSC");
					fillDictWithATSCData(dest, parm, oparm.atsc);
					break;
			}
		}
	}
}

void eDVBFrontend::getFrontendData(ePyObject dest)
{
	if (dest && PyDict_Check(dest))
	{
		const char *tmp=0;
		PutToDict(dest, "tuner_number", m_slotid);
		switch(m_type)
		{
			case feSatellite:
				tmp = "DVB-S";
				break;
			case feCable:
				tmp = "DVB-C";
				break;
			case feTerrestrial:
				tmp = "DVB-T";
				break;
			case feATSC:
				tmp = "ATSC";
				break;
			default:
				tmp = "UNKNOWN";
				break;
		}
		PutToDict(dest, "tuner_type", tmp);
	}
}

#ifndef FP_IOCTL_GET_ID
#define FP_IOCTL_GET_ID 0
#endif
int eDVBFrontend::readInputpower()
{
	if (m_simulate)
		return 0;
	int power=m_slotid;  // this is needed for read inputpower from the correct tuner !
	char proc_name[64];
	char proc_name2[64];
	sprintf(proc_name, "/proc/stb/frontend/%d/lnb_sense", m_slotid);
	sprintf(proc_name2, "/proc/stb/fp/lnb_sense%d", m_slotid);
	FILE *f;
	if ((f=fopen(proc_name, "r")) || (f=fopen(proc_name2, "r")))
	{
		if (fscanf(f, "%d", &power) != 1)
			eDebug("read %s failed!! (%m)", proc_name);
		else
			eDebug("%s is %d\n", proc_name, power);
		fclose(f);
	}
	else
	{
		// open front prozessor
		int fp=::open("/dev/dbox/fp0", O_RDWR);
		if (fp < 0)
		{
			eDebug("couldn't open fp");
			return -1;
		}
		static bool old_fp = (::ioctl(fp, FP_IOCTL_GET_ID) < 0);
		if ( ioctl( fp, old_fp ? 9 : 0x100, &power ) < 0 )
		{
			eDebug("FP_IOCTL_GET_LNB_CURRENT failed (%m)");
			return -1;
		}
		::close(fp);
	}

	return power;
}

bool eDVBFrontend::setSecSequencePos(int steps)
{
	eDebugNoSimulate("set sequence pos %d", steps);
	if (!steps)
		return false;
	while( steps > 0 )
	{
		if (m_sec_sequence.current() != m_sec_sequence.end())
			++m_sec_sequence.current();
		--steps;
	}
	while( steps < 0 )
	{
		if (m_sec_sequence.current() != m_sec_sequence.begin() && m_sec_sequence.current() != m_sec_sequence.end())
			--m_sec_sequence.current();
		++steps;
	}
	return true;
}

void eDVBFrontend::tuneLoop()
{
	tuneLoopInt();
}

int eDVBFrontend::tuneLoopInt()  // called by m_tuneTimer
{
	int delay=-1;
	eDVBFrontend *sec_fe = this;
	eDVBRegisteredFrontend *regFE = 0;
	long tmp = m_data[LINKED_PREV_PTR];
	while ( tmp != -1 )
	{
		eDVBRegisteredFrontend *prev = (eDVBRegisteredFrontend *)tmp;
		sec_fe = prev->m_frontend;
		tmp = prev->m_frontend->m_data[LINKED_PREV_PTR];
		if (tmp == -1 && sec_fe != this && !prev->m_inuse) {
			int state = sec_fe->m_state;
			// workaround to put the kernel frontend thread into idle state! An
			// FBC root powers the group even when not demodulating itself.
			if (state != eDVBFrontend::stateIdle && state != stateClosed
				&& !hdsSameFbcSet(*sec_fe))
			{
				sec_fe->closeFrontend(true);
				state = sec_fe->m_state;
			}
			// sec_fe is closed... we must reopen it here..
			if (state == stateClosed)
			{
				regFE = prev;
				prev->inc_use();
			}
		}
	}

	if ( m_sec_sequence && m_sec_sequence.current() != m_sec_sequence.end() )
	{
		if (!m_simulate && m_state == stateTuning && !m_hds_timpi_zap.sec_start_ms)
			m_hds_timpi_zap.sec_start_ms = hdsjurnal::monotonMs();
		long *sec_fe_data = sec_fe->m_data;
//		eDebugNoSimulate("tuneLoop %d\n", m_sec_sequence.current()->cmd);
		delay = 0;
		switch (m_sec_sequence.current()->cmd)
		{
			case eSecCommand::SLEEP:
				delay = m_sec_sequence.current()++->msec;
				eDebugNoSimulate("[SEC] sleep %dms", delay);
				break;
			case eSecCommand::HDS_UNICABLE_PORNIRE:
				delay = sec_fe->m_hds_alimentare.ramasa(m_sec_sequence.current()++->msec, hdsjurnal::monotonMs());
				eDebugNoSimulate("[SEC] Unicable pornire ramasa %dms", delay);
				break;
			case eSecCommand::HDS_SWITCH_POWER_WAIT:
				delay = sec_fe->m_hds_alimentare.remainingPowerUp(m_sec_sequence.current()++->msec, hdsjurnal::monotonMs());
				break;
			case eSecCommand::GOTO:
				if ( !setSecSequencePos(m_sec_sequence.current()->steps) )
					++m_sec_sequence.current();
				break;
			case eSecCommand::SET_VOLTAGE:
			{
				int voltage = m_sec_sequence.current()++->voltage;
				eDebugNoSimulate("[SEC] setVoltage %d", voltage);
				hdsjtuner::tensiune(m_hds_jurnal, voltage);
				sec_fe->setVoltage(voltage);
				break;
			}
			case eSecCommand::IF_VOLTAGE_GOTO:
			{
				eSecCommand::pair &compare = m_sec_sequence.current()->compare;
				if ( compare.voltage == sec_fe_data[CUR_VOLTAGE] && setSecSequencePos(compare.steps) )
					break;
				++m_sec_sequence.current();
				break;
			}
			case eSecCommand::IF_NOT_VOLTAGE_GOTO:
			{
				eSecCommand::pair &compare = m_sec_sequence.current()->compare;
				if ( compare.voltage != sec_fe_data[CUR_VOLTAGE] && setSecSequencePos(compare.steps) )
					break;
				++m_sec_sequence.current();
				break;
			}
			case eSecCommand::IF_TONE_GOTO:
			{
				eSecCommand::pair &compare = m_sec_sequence.current()->compare;
				if ( compare.tone == sec_fe_data[CUR_TONE] && setSecSequencePos(compare.steps) )
					break;
				++m_sec_sequence.current();
				break;
			}
			case eSecCommand::IF_NOT_TONE_GOTO:
			{
				eSecCommand::pair &compare = m_sec_sequence.current()->compare;
				if ( compare.tone != sec_fe_data[CUR_TONE] && setSecSequencePos(compare.steps) )
					break;
				++m_sec_sequence.current();
				break;
			}
			case eSecCommand::SET_TONE:
				eDebugNoSimulate("[SEC] setTone %d", m_sec_sequence.current()->tone);
				hdsjtuner::ton(m_hds_jurnal, m_sec_sequence.current()->tone);
				sec_fe->setTone(m_sec_sequence.current()++->tone);
				break;
			case eSecCommand::SEND_DISEQC:
			{
				const eDVBDiseqcCommand &frame = m_sec_sequence.current()->diseqc;
				const bool switchFrame = !m_simulate && (frame.data[0] == 0xe0 || frame.data[0] == 0xe1) &&
					((frame.len == 3 && frame.data[1] == 0 && (frame.data[2] == 0 || frame.data[2] == 3)) ||
					 (frame.len == 4 && frame.data[1] == 0x10 && (frame.data[2] == 0x38 || frame.data[2] == 0x39)));
				const long long started = switchFrame ? hdsjurnal::monotonMs() : 0;
				// The root drives the bus on behalf of the tuning frontend.
				const int result = sec_fe->hdsSendDiseqc(m_sec_sequence.current()->diseqc, &m_hds_acordare);
				if (frame.len >= 3 && frame.data[1] == 0x31)
					m_sec_sequence.rotorSent = !result && (frame.data[2] == 0x6B || frame.data[2] == 0x6E);
				if (switchFrame && result == 0)
				{
					// Async drivers can return before the last bit. Start the configured gap
					// after transmission (nine bits per byte including parity, 1.5 ms each).
					const int wireMs = (frame.len * 9 * 3 + 1) / 2;
					const long long elapsed = hdsjurnal::monotonMs() - started;
					if (elapsed >= 0 && elapsed < wireMs)
						delay = wireMs - static_cast<int>(elapsed);
				}
				hdsjtuner::diseqc(m_hds_jurnal, frame.data, frame.len);
				eDebugNoSimulateNoNewLine("[SEC] sendDiseqc: ");
				for (int i=0; i < m_sec_sequence.current()->diseqc.len; ++i)
				    eDebugNoSimulateNoNewLine("%02x", m_sec_sequence.current()->diseqc.data[i]);
			 	if (!memcmp(m_sec_sequence.current()->diseqc.data, "\xE0\x00\x00", 3))
					eDebugNoSimulate("(DiSEqC reset)");
				else if (!memcmp(m_sec_sequence.current()->diseqc.data, "\xE0\x00\x03", 3))
					eDebugNoSimulate("(DiSEqC peripherial power on)");
				else
					eDebugNoSimulate("%s", "");
				++m_sec_sequence.current();
				break;
			}
			case eSecCommand::SEND_TONEBURST:
				eDebugNoSimulate("[SEC] sendToneburst: %d", m_sec_sequence.current()->toneburst);
				hdsjtuner::toneburst(m_hds_jurnal, m_sec_sequence.current()->toneburst);
				sec_fe->sendToneburst(m_sec_sequence.current()++->toneburst);
				break;
			case eSecCommand::SET_FRONTEND:
			{
				int enableEvents = (m_sec_sequence.current()++)->val;
				eDebugNoSimulate("[SEC] setFrontend %d", enableEvents);
				setFrontend(enableEvents);
				break;
			}
			case eSecCommand::START_TUNE_TIMEOUT:
			{
				int tuneTimeout = m_sec_sequence.current()->timeout;
				eDebugNoSimulate("[SEC] startTuneTimeout %d", tuneTimeout);
				if (!m_simulate)
				{
					m_timeout->start(tuneTimeout, 1);
					if (m_hds_e_scanare && tuneTimeout > HDS_SCAN_VERIFICARE_MS)
						m_hds_scan_verificare->start(HDS_SCAN_VERIFICARE_MS, true);
				}
				++m_sec_sequence.current();
				break;
			}
			case eSecCommand::SET_TIMEOUT:
				m_timeoutCount = m_sec_sequence.current()++->val;
				eDebugNoSimulate("[SEC] set timeout %d", m_timeoutCount);
				break;
			case eSecCommand::IF_TIMEOUT_GOTO:
				if (!m_timeoutCount)
				{
					eDebugNoSimulate("[SEC] rotor timout");
					setSecSequencePos(m_sec_sequence.current()->steps);
				}
				else
					++m_sec_sequence.current();
				break;
			case eSecCommand::MEASURE_IDLE_INPUTPOWER:
			{
				int idx = m_sec_sequence.current()++->val;
				if ( idx == 0 || idx == 1 )
				{
					m_idleInputpower[idx] = sec_fe->readInputpower();
					eDebugNoSimulate("[SEC] idleInputpower[%d] is %d", idx, m_idleInputpower[idx]);
				}
				else
					eDebugNoSimulate("[SEC] idleInputpower measure index(%d) out of bound !!!", idx);
				break;
			}
			case eSecCommand::IF_MEASURE_IDLE_WAS_NOT_OK_GOTO:
			{
				eSecCommand::pair &compare = m_sec_sequence.current()->compare;
				int idx = compare.val;
				if ( !m_simulate && (idx == 0 || idx == 1) )
				{
					int idle = sec_fe->readInputpower();
					int diff = abs(idle-m_idleInputpower[idx]);
					if ( diff > 0)
					{
						eDebugNoSimulate("measure idle(%d) was not okay.. (%d - %d = %d) retry", idx, m_idleInputpower[idx], idle, diff);
						setSecSequencePos(compare.steps);
						break;
					}
				}
				++m_sec_sequence.current();
				break;
			}
			case eSecCommand::IF_TUNER_LOCKED_GOTO:
			{
				eSecCommand::rotor &cmd = m_sec_sequence.current()->measure;
				if (m_simulate)
				{
					setSecSequencePos(cmd.steps);
					break;
				}
				int signal = 0;
				/* direct reads (bypassing tuner cache): motor steps require current status */
				/* after a rejected command, driver state may belong to previous transponder */
				int isLocked = m_hds_fara_prindere ? 0 : hdsCiteste(locked, true);
				if (isLocked)
				{
					m_hds_rotor_fara_blocare = 0;
					m_hds_rotor_blocare_vazuta = true;
				}
				else
					++m_hds_rotor_fara_blocare;
				m_idleInputpower[0] = m_idleInputpower[1] = 0;
				--m_timeoutCount;
				if (!m_timeoutCount && m_retryCount > 0)
					--m_retryCount;
				if (isLocked && ((abs((signal = hdsCiteste(signalQualitydB, true)) - cmd.lastSignal) < 40) || !cmd.lastSignal))
				{
					if (cmd.lastSignal)
						eDebugNoSimulate("[SEC] locked step %d ok (%d %d)", cmd.okcount, signal, cmd.lastSignal);
					else
					{
						eDebugNoSimulate("[SEC] locked step %d ok", cmd.okcount);
						if (!cmd.okcount)
							cmd.lastSignal = signal;
					}
					++cmd.okcount;
					if (cmd.okcount > 4)
					{
						eDebugNoSimulate("ok > 4 .. goto %d\n", cmd.steps);
						setSecSequencePos(cmd.steps);
						m_hds_rotor_locked = true;
						if (!m_hds_timpi_zap.lock_ms)
						{
							m_hds_timpi_zap.lock_ms = hdsjurnal::monotonMs();
							if (!m_hds_timpi_zap.sec_gata_ms)
								m_hds_timpi_zap.sec_gata_ms = m_hds_timpi_zap.lock_ms;
						}
						/* Dish has arrived, but lock is far from the requested frequency: do not notify; subsequent steps
						   (retaining motor position, stopping motor) proceed, and tuning fails at the end of the sequence */
						if (hdsPrindereDeparte())
						{
							hdsCadeLaSfarsitulSecventei();
							break;
						}
						hdsjtuner::prins(m_hds_jurnal, m_slotid, signal);
						m_state = stateLock;
						m_stateChanged(this);
						feEvent(-1); // flush events
						m_sn->start();
						break;
					}
				}
				else
				{
					if (isLocked)
						eDebugNoSimulate("[SEC] rotor locked step %d failed (oldSignal %d, curSignal %d)", cmd.okcount, signal, cmd.lastSignal);
					else
						eDebugNoSimulate("[SEC] rotor locked step %d failed (not locked)", cmd.okcount);
					cmd.okcount=0;
					cmd.lastSignal=0;
				}
				++m_sec_sequence.current();
				break;
			}
			case eSecCommand::MEASURE_RUNNING_INPUTPOWER:
				m_runningInputpower = sec_fe->readInputpower();
				eDebugNoSimulate("[SEC] runningInputpower is %d", m_runningInputpower);
				++m_sec_sequence.current();
				break;
			case eSecCommand::SET_ROTOR_MOVING:
				// Switch selection has already run. A retune while turning must
				// not broadcast a peripheral reset on the same route.
				sec_fe_data[CSW] = sec_fe_data[NEW_CSW];
				sec_fe_data[UCSW] = sec_fe_data[NEW_UCSW];
				sec_fe_data[TONEBURST] = sec_fe_data[NEW_TONEBURST];
				m_hds_rotor_locked = false;
				m_hds_rotor_fara_blocare = 0;
				m_hds_rotor_blocare_vazuta = false;
				if (!m_simulate)
					m_sec->setRotorMoving(m_slotid, true);
				++m_sec_sequence.current();
				break;
			case eSecCommand::SET_ROTOR_STOPPED:
				if (!m_simulate)
				{
					/* HDSatelit: stopping from sequence indicates arrival (after signal, after motor current,
					   or at timeout); sec.cpp records it as such, so motor speed is learned only from arrivals */
					eDVBSatelliteEquipmentControl *hds_sec = eDVBSatelliteEquipmentControl::getInstance();
					if (hds_sec)
						hds_sec->hdsNoteRotorArrived(m_slotid, m_hds_rotor_locked ? 1 : 0);
					else
						m_sec->setRotorMoving(m_slotid, false);
				}
				m_hds_rotor_locked = false;
				++m_sec_sequence.current();
				break;
			case eSecCommand::IF_INPUTPOWER_DELTA_GOTO:
			{
				eSecCommand::rotor &cmd = m_sec_sequence.current()->measure;
				if (m_simulate)
				{
					setSecSequencePos(cmd.steps);
					break;
				}
				int idleInputpower = m_idleInputpower[ (sec_fe_data[CUR_VOLTAGE]&1) ? 0 : 1];
				const char *txt = cmd.direction ? "running" : "stopped";
				--m_timeoutCount;
				if (!m_timeoutCount && m_retryCount > 0)
					--m_retryCount;
				eDebugNoSimulate("[SEC] waiting for rotor %s %d, idle %d, delta %d",
					txt,
					m_runningInputpower,
					idleInputpower,
					cmd.deltaA);
				if ( (cmd.direction && abs(m_runningInputpower - idleInputpower) >= cmd.deltaA)
					|| (!cmd.direction && abs(m_runningInputpower - idleInputpower) <= cmd.deltaA) )
				{
					++cmd.okcount;
					eDebugNoSimulate("[SEC] rotor %s step %d ok", txt, cmd.okcount);
					if ( cmd.okcount > 6 )
					{
						eDebugNoSimulate("[SEC] rotor is %s", txt);
						if (setSecSequencePos(cmd.steps))
							break;
					}
				}
				else
				{
					eDebugNoSimulate("[SEC] rotor not %s... reset counter.. increase timeout", txt);
					cmd.okcount=0;
				}
				++m_sec_sequence.current();
				break;
			}
			case eSecCommand::IF_ROTORPOS_VALID_GOTO:
				if (sec_fe_data[ROTOR_CMD] != -1 && sec_fe_data[ROTOR_POS] != -1)
					setSecSequencePos(m_sec_sequence.current()->steps);
				else
					++m_sec_sequence.current();
				break;
			case eSecCommand::INVALIDATE_CURRENT_SWITCHPARMS:
				eDebugNoSimulate("[SEC] invalidate current switch params");
				sec_fe_data[CSW] = -1;
				sec_fe_data[UCSW] = -1;
				sec_fe_data[TONEBURST] = -1;
				++m_sec_sequence.current();
				break;
			case eSecCommand::UPDATE_CURRENT_SWITCHPARMS:
				sec_fe_data[CSW] = sec_fe_data[NEW_CSW];
				sec_fe_data[UCSW] = sec_fe_data[NEW_UCSW];
				sec_fe_data[TONEBURST] = sec_fe_data[NEW_TONEBURST];
				eDebugNoSimulate("[SEC] update current switch params");
				++m_sec_sequence.current();
				break;
			case eSecCommand::INVALIDATE_CURRENT_ROTORPARMS:
				eDebugNoSimulate("[SEC] invalidate current rotorparams");
				sec_fe_data[ROTOR_CMD] = -1;
				sec_fe_data[ROTOR_POS] = -1;
				++m_sec_sequence.current();
				break;
			case eSecCommand::UPDATE_CURRENT_ROTORPARAMS:
				sec_fe_data[ROTOR_CMD] = sec_fe_data[NEW_ROTOR_CMD];
				sec_fe_data[ROTOR_POS] = sec_fe_data[NEW_ROTOR_POS];
				eDebugNoSimulate("[SEC] update current rotorparams %d %04lx %ld", m_timeoutCount, sec_fe_data[ROTOR_CMD], sec_fe_data[ROTOR_POS]);
				++m_sec_sequence.current();
				break;
			case eSecCommand::SET_ROTOR_DISEQC_RETRYS:
				m_retryCount = m_sec_sequence.current()++->val;
				eDebugNoSimulate("[SEC] set rotor retries %d", m_retryCount);
				break;
			case eSecCommand::IF_NO_MORE_ROTOR_DISEQC_RETRYS_GOTO:
				if (!m_retryCount)
				{
					eDebugNoSimulate("[SEC] no more rotor retrys");
					setSecSequencePos(m_sec_sequence.current()->steps);
				}
				else
					++m_sec_sequence.current();
				break;
			case eSecCommand::SET_POWER_LIMITING_MODE:
			{
				if (!m_simulate)
				{
					char proc_name[64];
					sprintf(proc_name, "/proc/stb/frontend/%d/static_current_limiting", sec_fe->m_dvbid);
					FILE *f=fopen(proc_name, "w");
					if (f) // new interface exist?
					{
						bool slimiting = m_sec_sequence.current()->mode == eSecCommand::modeStatic;
						if (fprintf(f, "%s", slimiting ? "on" : "off") <= 0)
							eDebugNoSimulate("write %s failed!! (%m)", proc_name);
						else
							eDebugNoSimulate("[SEC] set %s current limiting", slimiting ? "static" : "dynamic");
						fclose(f);
					}
					else if (sec_fe->m_need_rotor_workaround)
					{
						char dev[16];
						int slotid = sec_fe->m_slotid;
						// FIXMEEEEEE hardcoded i2c devices for dm7025 and dm8000
						if (slotid < 2)
							{ if (snprintf(dev, sizeof(dev), "/dev/i2c-%d", slotid) >= (int)sizeof(dev)) dev[0] = 0; }
						else if (slotid == 2)
							sprintf(dev, "/dev/i2c-2"); // first nim socket on DM8000 use /dev/i2c-2
						else if (slotid == 3)
							sprintf(dev, "/dev/i2c-4"); // second nim socket on DM8000 use /dev/i2c-4
						int fd = ::open(dev, O_RDWR);

						unsigned char data[2];
						::ioctl(fd, I2C_SLAVE_FORCE, 0x10 >> 1);
						if(::read(fd, data, 1) != 1)
							eDebugNoSimulate("[SEC] error read lnbp (%m)");
						if ( m_sec_sequence.current()->mode == eSecCommand::modeStatic )
						{
							data[0] |= 0x80;  // enable static current limiting
							eDebugNoSimulate("[SEC] set static current limiting");
						}
						else
						{
							data[0] &= ~0x80;  // enable dynamic current limiting
							eDebugNoSimulate("[SEC] set dynamic current limiting");
						}
						if(::write(fd, data, 1) != 1)
							eDebugNoSimulate("[SEC] error write lnbp (%m)");
						::close(fd);
					}
				}
				++m_sec_sequence.current();
				break;
			}
			case eSecCommand::HDS_ROTIRE_GATA:
			{
				/* HDSatelit (lib/dvb/hdsrotire.h): motor 18 V hold has ended, target voltage
				   is next; nothing on the wire, motor trace line only */
				if (!m_simulate)
				{
					eDVBSatelliteEquipmentControl *hds_sec = eDVBSatelliteEquipmentControl::getInstance();
					if (hds_sec)
						hds_sec->hdsRotireGata(m_slotid, &m_hds_acordare);
				}
				++m_sec_sequence.current();
				break;
			}
			case eSecCommand::HDS_PROBA_SEMNAL:
			{
				/* HDSatelit (lib/dvb/hdsrotire.h): target signal check before motor command (running,
				   locked, no signal); nothing on the wire, check timer and motor trace line only */
				int hds_faza = m_sec_sequence.current()->val;
				if (!m_simulate)
				{
					eDVBSatelliteEquipmentControl *hds_sec = eDVBSatelliteEquipmentControl::getInstance();
					if (hds_sec)
						hds_sec->hdsProbaSemnal(m_slotid, hds_faza, &m_hds_acordare);
				}
				++m_sec_sequence.current();
				break;
			}
			case eSecCommand::HDS_REACORDARE_ROTOR:
			{
				// A lock during travel can disappear before the five confirming samples.
				// After a full window without lock, allow one-shot demodulators to search
				// again. The fresh status check still protects any carrier being acquired.
				int hds_pasi = m_sec_sequence.current()->val;
				if (m_hds_rotor_blocare_vazuta && hds_pasi > 0 && m_hds_rotor_fara_blocare >= hds_pasi)
				{
					eDebugNoSimulate("[SEC] transient rotor lock lost for %d samples", m_hds_rotor_fara_blocare);
					m_hds_rotor_blocare_vazuta = false;
				}
				if (!m_simulate && !m_hds_rotor_blocare_vazuta && hds_pasi > 0 && m_hds_rotor_fara_blocare >= hds_pasi)
				{
					int hds_err = 0;
					unsigned int hds_stare = hdsCitesteBrut(hdscitiri::STARE, true, hds_err);
					if (!hds_err && !(hds_stare & (FE_HAS_LOCK | FE_HAS_SIGNAL | FE_HAS_CARRIER)))
					{
						eDebugNoSimulate("[SEC] fara semnal de %d citiri (stare 0x%x): acordez din nou", m_hds_rotor_fara_blocare,
							hds_stare);
						setFrontend(false);
					}
					m_hds_rotor_fara_blocare = 0;
				}
				++m_sec_sequence.current();
				break;
			}
			case eSecCommand::DELAYED_CLOSE_FRONTEND:
			{
				eDebugNoSimulate("[SEC] delayed close frontend");
				closeFrontend(false, true);
				++m_sec_sequence.current();
				break;
			}
			default:
				eDebugNoSimulate("[SEC] unhandled sec command %d",
					++m_sec_sequence.current()->cmd);
				++m_sec_sequence.current();
		}
		if (!m_simulate)
			m_tuneTimer->start(delay,true);
	}
	else if (!m_simulate && m_hds_fara_prindere && m_state == stateTuning)
	{
		/* Sequence ended after a rejected command or an off-frequency lock (hdsCadeLaSfarsitulSecventei) */
		m_hds_scan_verificare->stop();
		m_timeout->start(0, true);
	}
	if (regFE)
		regFE->dec_use();
	if (m_simulate && m_sec_sequence.current() != m_sec_sequence.end())
		tuneLoop();
	return delay;
}

bool eDVBFrontend::hdsZapRapid()
{
	return ::access("/tmp/hds-zap-vechi", F_OK) != 0;
}

/* HDSatelit (0.7.4, zap speed, 11.11.2026). tune() started the SEC sequence only via m_tuneTimer (0 ms), meaning after the
   main loop finished everything following start() (zap Python code, expired timers): on the test receiver (Octagon SF8008) 38-321 ms elapsed
   between zap start and first sequence step, during which the tuner received nothing. Now, when the sequence up to the
   command (SET_FRONTEND) contains only simple steps (LNB voltage and tone, delays, state-based jumps) and pauses totaling
   at most PAUZE_MS (10 + 10 ms default), the entire chunk runs inline via tuneLoopInt (as if from the timer), and pauses
   sleep inline: the tuner receives the command before post-start() Python code and locks onto signal while the UI is busy.
   The rest of the sequence (500 ms pause, current limiting) remains timer-driven. All-or-nothing:
   with DiSEqC, toneburst, Unicable (18 V, command, back to 13 V), motor (current, waiting for signal: IF_TUNER_LOCKED_GOTO
   can announce "signal locked" before the tuning requester is listening, motor start and stop notify the UI), deferred
   shutdown, or a longer pause, the entire sequence runs on the timer as before; a sequence is not split in two (one
   piece inline, the rest after Python) to avoid extending voltage hold time between steps. Lookahead inspects the sequence
   in a straight line up to the command (pauses skipped by IF_*_GOTO are also counted, keeping the calculation safe).
   The timer remains armed with 0 ms (by tune() and every non-waiting tuneLoopInt step), so the step following the
   command is executed by the timer, as before. */
static bool hdsPasSimplu(int cmd)
{
	switch (cmd)
	{
	case eSecCommand::GOTO:
	case eSecCommand::SET_VOLTAGE:
	case eSecCommand::IF_VOLTAGE_GOTO:
	case eSecCommand::IF_NOT_VOLTAGE_GOTO:
	case eSecCommand::IF_TONE_GOTO:
	case eSecCommand::IF_NOT_TONE_GOTO:
	case eSecCommand::SET_TONE:
	case eSecCommand::SET_FRONTEND:
	case eSecCommand::START_TUNE_TIMEOUT:
	case eSecCommand::SET_TIMEOUT:
	case eSecCommand::IF_TIMEOUT_GOTO:
	case eSecCommand::INVALIDATE_CURRENT_SWITCHPARMS:
	case eSecCommand::UPDATE_CURRENT_SWITCHPARMS:
	case eSecCommand::INVALIDATE_CURRENT_ROTORPARMS:
	case eSecCommand::UPDATE_CURRENT_ROTORPARAMS:
	case eSecCommand::IF_ROTORPOS_VALID_GOTO:
	case eSecCommand::SET_ROTOR_DISEQC_RETRYS:
	case eSecCommand::IF_NO_MORE_ROTOR_DISEQC_RETRYS_GOTO:
	case eSecCommand::SET_POWER_LIMITING_MODE:
		return true;
	default:
		return false;
	}
}

static thread_local bool hdsStartupTune = false;

bool hdsSetStartupTune(bool active)
{
	bool previous = hdsStartupTune;
	hdsStartupTune = active;
	return previous;
}

/* At startup even the first zero-delay timer can sit behind seconds of UI work.
   Admit only a bounded, forward-only fixed switch plan up to SET_FRONTEND.
   Count both voltage branches. The default cold plan costs 515 ms at most
   (460 ms with tone and voltage initially off). Never split a rejected plan. */
static bool hdsStartupSwitch(eSecCommandList &plan)
{
	enum { maxSteps = 40 };
	int remaining = 600, steps = 0, furthest = 0, slept = 0;
	bool port = false;
	for (auto i = plan.current(); i != plan.end() && ++steps <= maxSteps; ++i)
	{
		switch (i->cmd)
		{
		case eSecCommand::SLEEP:
			if (i->msec < 0 || i->msec > remaining)
				return false;
			remaining -= i->msec;
			if (i->msec > slept)
				slept = i->msec;
			break;
		case eSecCommand::HDS_SWITCH_POWER_WAIT:
			/* It only completes a power-up: nothing after the cold path, at most its own time after the
			   warm ones, which skip the power-up sleep already counted above. */
			if (i->msec < 0 || i->msec - slept > remaining)
				return false;
			if (i->msec > slept)
				remaining -= i->msec - slept;
			break;
		case eSecCommand::SEND_DISEQC:
		{
			const auto &d = i->diseqc;
			if (d.len == 3 && d.data[0] == 0xe0 && d.data[1] == 0 &&
				(d.data[2] == 0 || d.data[2] == 3))
				break; // reset or peripheral power on
			if (d.len != 4 || (d.data[0] != 0xe0 && d.data[0] != 0xe1) ||
				d.data[1] != 0x10 || (d.data[2] != 0x38 && d.data[2] != 0x39))
				return false;
			port = true;
			break;
		}
		case eSecCommand::GOTO:
		case eSecCommand::IF_VOLTAGE_GOTO:
		case eSecCommand::IF_TONE_GOTO:
		{
			int jump = i->cmd == eSecCommand::GOTO ? i->steps : i->compare.steps;
			if (jump <= 0 || jump > maxSteps - steps)
				return false;
			if (steps + jump > furthest)
				furthest = steps + jump;
			break;
		}
		case eSecCommand::SET_POWER_LIMITING_MODE:
		case eSecCommand::SET_VOLTAGE:
		case eSecCommand::SET_TONE:
		case eSecCommand::INVALIDATE_CURRENT_SWITCHPARMS:
		case eSecCommand::UPDATE_CURRENT_SWITCHPARMS:
		case eSecCommand::START_TUNE_TIMEOUT:
			break;
		case eSecCommand::SET_FRONTEND:
			return port && i->val == 1 && furthest <= steps;
		default:
			return false;
		}
	}
	return false;
}

void eDVBFrontend::hdsRunStartupSwitch()
{
	hdsStartupTune = false;
	// Keep the real SEC interpreter, including its timer for the post-tune tail.
	while (m_state == stateTuning && m_sec_sequence.current() != m_sec_sequence.end())
	{
		const bool last = m_sec_sequence.current()->cmd == eSecCommand::SET_FRONTEND;
		const int delay = tuneLoopInt();
		if (last || delay < 0)
			return;
		if (delay > 0)
		{
			timespec wait = {0, delay * 1000000L};
			while (nanosleep(&wait, &wait) < 0)
				if (errno != EINTR)
					return; // tuneLoopInt already armed the timer
		}
	}
}

void eDVBFrontend::hdsSecPeLoc()
{
	enum { PAUZE_MS = 30, PASI_MAX = 40 };
	if (!m_sec_sequence || m_sec_sequence.current() == m_sec_sequence.end())
		return;
	if (hdsStartupTune && m_type == feSatellite && !strcmp(m_hds_acordare.motiv, "televizor")
		&& hdsStartupSwitch(m_sec_sequence))
		return hdsRunStartupSwitch();
	// All other tunes keep the short, simple-step path.
	int pauze = 0;
	bool comanda = false;
	for (eSecCommandList::iterator i = m_sec_sequence.current(); i != m_sec_sequence.end() && !comanda; ++i)
	{
		if (i->cmd == eSecCommand::SLEEP)
		{
			if (i->msec < 0)
				return;
			pauze += i->msec;
		}
		else if (!hdsPasSimplu(i->cmd))
			return;
		comanda = i->cmd == eSecCommand::SET_FRONTEND;
	}
	if (!comanda || pauze > PAUZE_MS)
		return;
	int dormit = 0;
	for (int pas = 0; pas < PASI_MAX; ++pas)
	{
		if (m_sec_sequence.current() == m_sec_sequence.end())
			return;
		const eSecCommand &c = *m_sec_sequence.current();
		if (c.cmd == eSecCommand::SLEEP)
		{
			/* Safety net: jump leading outside the verified chunk */
			if (c.msec < 0 || dormit + c.msec > PAUZE_MS)
				return;
			if (!m_hds_timpi_zap.sec_start_ms)
				m_hds_timpi_zap.sec_start_ms = hdsjurnal::monotonMs();
			eDebug("[SEC] sleep %dms (pe loc)", c.msec);
			if (c.msec > 0)
				usleep(c.msec * 1000);
			dormit += c.msec;
			++m_sec_sequence.current();
			continue;
		}
		if (!hdsPasSimplu(c.cmd))
			return;
		bool a_fost_comanda = c.cmd == eSecCommand::SET_FRONTEND;
		if (tuneLoopInt() != 0 || a_fost_comanda || m_state != stateTuning)
			return;
	}
}

void eDVBFrontend::hdsComandaTuner(bool recvEvents)
{
	/* Multiple commands may exist for the motor; the last one remains until signal is confirmed. */
	m_hds_timpi_zap.comanda_ms = hdsjurnal::monotonMs();
	if (recvEvents)
		m_hds_timpi_zap.sec_gata_ms = m_hds_timpi_zap.comanda_ms;
}

/* HDSatelit (0.8.0): driver rejected the command (unsupported parameters, tuner busy). Previously only perror
   was logged and tuning waited 5-20 s; meanwhile, a leftover lock from the previous transponder (event or timeout()
   read) was mistaken for the requested lock, and scanning wrote its tables under wrong parameters. Now no lock
   is considered until the next command (setFrontend clears the flag), and tuning fails as soon as the SEC
   sequence finishes its steps: on zap and non-motor scan the command is the last step, hence immediately; on
   motor, after remembered position and stop. A subsequent command (a retuned motor step) can still lock. */
void eDVBFrontend::hdsComandaRefuzata()
{
	hdsCadeLaSfarsitulSecventei();
}

/* No lock until next command; tuning fails via timer timeout() (with no other tuning started inside
   the event or sequence loop), now if the sequence has finished, otherwise at its end (tuneLoopInt) */
void eDVBFrontend::hdsCadeLaSfarsitulSecventei()
{
	m_hds_fara_prindere = true;
	if (m_simulate || m_state != stateTuning)
		return;
	m_hds_scan_verificare->stop();
	if (!m_sec_sequence || m_sec_sequence.current() == m_sec_sequence.end())
		m_timeout->start(0, true);
}

/* HDSatelit (0.8.0, lib/dvb/hdsscanreguli.h): upon lock during satellite scan tuning ("scanare" reason), frequency
   read from driver (FE_GET_FRONTEND, intermediate frequency) vs requested frequency, logged in the "prins" line in
   hds-tuner.log. Off-frequency (above max(20 MHz, 2 x rate)) and driver listed in HDS_FISIER_PRINDERE_DEPARTE: lock is
   marked lost to prevent another carrier's tables from entering the list under the requested parameters. File is missing
   by default, so logging only: each driver is benchmarked first, and one reporting frequency differently must not
   drop channels. Zap and recordings are untouched (one extra read during scan only). */
#define HDS_FISIER_PRINDERE_DEPARTE "/etc/enigma2/hds-prindere-departe"
bool eDVBFrontend::hdsPrindereDeparte()
{
	if (m_simulate || m_fd < 0 || m_type != feSatellite || strcmp(m_hds_acordare.motiv, "scanare"))
		return false;
	/* Driver blind scan locks anywhere in the requested slice: there "far" is the actual result (RPA0612A) */
	if (m_blindscan)
		return false;
	/* Unicable/JESS: every transponder arrives on the same user band frequency, so the reading cannot distinguish anything */
	if (m_data[SATCR] != -1)
		return false;
	long ceruta = (long)parm_frequency, citita = 0;
	FRONTENDPARAMETERS citit;
	memset(&citit, 0, sizeof(citit));
	if (::ioctl(m_fd, FE_GET_FRONTEND, &citit) == 0)
		citita = (long)citit.frequency;
	long rata = (long)oparm.sat.symbol_rate;
	int p = hdsscanreguli::prindere(ceruta, citita, rata);
	bool pierduta = false;
	if (p == hdsscanreguli::PRINDERE_DEPARTE)
	{
		FILE *f = fopen(HDS_FISIER_PRINDERE_DEPARTE, "r");
		if (f)
		{
			char lista[512];
			size_t n = fread(lista, 1, sizeof(lista) - 1, f);
			lista[n] = 0;
			fclose(f);
			pierduta = hdsscanreguli::driverInLista(lista, m_description);
		}
	}
	hdsjtuner::frecventaCitita(m_hds_jurnal, m_slotid, ceruta, citita, hdsscanreguli::pragDeparteKhz(rata), p, pierduta);
	eDebug("[SEC] scanare: frecventa citita %ld kHz, ceruta %ld kHz (%s)%s", citita, ceruta, hdsscanreguli::textPrindere(p),
		pierduta ? ": prinderea se da pierduta" : "");
	/* timeout() can also find LOCK before the event. Rejection remains valid until the next command. */
	if (pierduta)
		m_hds_fara_prindere = true;
	return pierduta;
}

void eDVBFrontend::setFrontend(bool recvEvents)
{
	if (!m_simulate)
	{
		eDebug("setting frontend %d", m_dvbid);
		m_hds_fara_prindere = false;  /* New command: its locks are considered again */
		if (recvEvents)
			m_sn->start();
		feEvent(-1); // flush events
#if HAVE_DVB_API_VERSION >= 5
		if (m_type == iDVBFrontend::feSatellite)
		{
			fe_rolloff_t rolloff = ROLLOFF_35;
			fe_pilot_t pilot = PILOT_OFF;
			fe_modulation_t modulation = QPSK;
			fe_delivery_system_t system = SYS_DVBS;
			switch(oparm.sat.system)
			{
			case eDVBFrontendParametersSatellite::System_DVB_S: system = SYS_DVBS; break;
			case eDVBFrontendParametersSatellite::System_DVB_S2: system = SYS_DVBS2; break;
			};
			switch(oparm.sat.modulation)
			{
			case eDVBFrontendParametersSatellite::Modulation_Auto:
			case eDVBFrontendParametersSatellite::Modulation_QPSK: modulation = QPSK; break;
			case eDVBFrontendParametersSatellite::Modulation_8PSK: modulation = PSK_8; break;
			case eDVBFrontendParametersSatellite::Modulation_QAM16: modulation = QAM_16; break;
			case eDVBFrontendParametersSatellite::Modulation_16APSK: modulation = APSK_16; break;
			case eDVBFrontendParametersSatellite::Modulation_32APSK: modulation = APSK_32; break;
			default:
				// Unknown value (e.g., from an imported list): QPSK as before; demodulator detects
				// modulation automatically
				eDebug("frontend %d: modulatie satelit necunoscuta %d, trimisa ca QPSK", m_dvbid, oparm.sat.modulation);
				modulation = QPSK;
				break;
			};
			switch(oparm.sat.pilot)
			{
			case eDVBFrontendParametersSatellite::Pilot_Off: pilot = PILOT_OFF; break;
			case eDVBFrontendParametersSatellite::Pilot_On: pilot = PILOT_ON; break;
			case eDVBFrontendParametersSatellite::Pilot_Unknown: pilot = PILOT_AUTO; break;
			};
			switch(oparm.sat.rolloff)
			{
			case eDVBFrontendParametersSatellite::RollOff_alpha_0_20: rolloff = ROLLOFF_20; break;
			case eDVBFrontendParametersSatellite::RollOff_alpha_0_25: rolloff = ROLLOFF_25; break;
			case eDVBFrontendParametersSatellite::RollOff_alpha_0_35: rolloff = ROLLOFF_35; break;
			};
			// Multistream exists only in DVB-S2: a transponder with stream or PLS is tuned as DVB-S2
			bool flux = oparm.sat.needsStreamSelection();
			// A non-multistream tuner receives only stream 0 with the default sequence (isCompatibleWith): tune without DTV_STREAM_ID
			if (flux && !hdsms::trimiteFlux(oparm.sat.is_id, oparm.sat.pls_mode, oparm.sat.pls_code, m_multistream))
				flux = false;
			if (flux && system == SYS_DVBS)
				system = SYS_DVBS2;
			struct dtv_property p[13];
			struct dtv_properties cmdseq;
			memset(p, 0, sizeof(p));
			cmdseq.props = p;
			p[0].cmd = DTV_CLEAR;
			// `system` stays DVB-S2: rolloff, pilot, stream and T2-MI below are sent the same way
			const bool apsk = modulation == APSK_16 || modulation == APSK_32;
			const bool vizat = hdsms::apskCereS2x(hdster::vuplus(), m_description, true, system == SYS_DVBS2, apsk);
			const bool s2x = vizat && m_hds_s2x;
			p[1].cmd = DTV_DELIVERY_SYSTEM,	p[1].u.data = s2x ? (unsigned int)hdsms::SISTEM_S2X : (unsigned int)system;
			if (apsk)
				eDebug("frontend %d (%s): APSK, DVB-S2X %s, sistem trimis %u", m_dvbid, m_description,
					m_hds_s2x ? "anuntat" : "neanuntat", p[1].u.data);
			if (vizat)
				hdsjtuner::cerereApsk(m_hds_jurnal, s2x);
			p[2].cmd = DTV_FREQUENCY,	p[2].u.data = parm_frequency;
			p[3].cmd = DTV_MODULATION,	p[3].u.data = modulation;
			p[4].cmd = DTV_SYMBOL_RATE,	p[4].u.data = parm_u_qpsk_symbol_rate;
			p[5].cmd = DTV_INNER_FEC,	p[5].u.data = parm_u_qpsk_fec_inner;
			p[6].cmd = DTV_INVERSION,	p[6].u.data = parm_inversion;
			if (system == SYS_DVBS2)
			{
				p[7].cmd = DTV_ROLLOFF,		p[7].u.data = rolloff;
				p[8].cmd = DTV_PILOT,		p[8].u.data = pilot;
				int n = 9;
				if (flux)
				{
					// Only changes relative to "no filter" are sent (lib/dvb/hdsmultistream.h); DTV_CLEAR sets "no
					// filter" since DVB API 5.9, and on older kernels the branch below (fluxImplicitDeTrimis) does so
					p[n].cmd = DTV_STREAM_ID;
					if (hdsms::plsSeparat(m_dvb_api))
					{
						p[n].u.data = hdsms::streamIdSeparat(oparm.sat.is_id);
						++n;
						int gold = hdsms::goldDeTrimis(oparm.sat.pls_mode, oparm.sat.pls_code);
						if (gold)
						{
							p[n].cmd = hdsms::PROPRIETATE_PLS;
							p[n].u.data = gold;
							++n;
						}
					}
					else
					{
						p[n].u.data = hdsms::streamIdCompatibil(oparm.sat.is_id, oparm.sat.pls_mode, oparm.sat.pls_code,
							hdsPlsRootNativ(oparm.sat));
						++n;
					}
					eDebug("frontend %d: flux %d, PLS %d/%d -> DTV_STREAM_ID 0x%x (DVB API %d.%d)", m_dvbid,
						hdsms::isiNormalizat(oparm.sat.is_id), oparm.sat.pls_mode, oparm.sat.pls_code, p[9].u.data,
						m_dvb_api >> 8, m_dvb_api & 0xFF);
				}
				else if (hdsms::fluxImplicitDeTrimis(m_dvb_api, m_multistream))
				{
					// Regular transponder on a kernel with DVB API below 5.9 (Dreambox DM820: 5.5): there DTV_CLEAR
					// leaves the property at 0, which the driver reads as "stream 0, PLS Root 0" and fails to lock
					// on any DVB-S2 transponder. Send what DTV_CLEAR sets on newer kernels: NO_STREAM_ID_FILTER
					p[n].cmd = DTV_STREAM_ID;
					p[n].u.data = hdsms::streamIdImpachetat(0, hdsms::MOD_GOLD, 0);  // AS236: 0x04000000 (stream 0, PLS Gold 0); 0xFFFFFFFF caused tune timeout on DM820
					eDebug("frontend %d: fara flux -> DTV_STREAM_ID 0x%x trimis anume (DVB API %d.%d)", m_dvbid, p[n].u.data,
						m_dvb_api >> 8, m_dvb_api & 0xFF);
					++n;
				}
#if defined DTV_ISDBT_SB_SEGMENT_IDX
				// T2-MI to driver as in OE-Alliance (same unused satellite field, same format): T2-MI-capable drivers (HiSilicon:
				// SF8008 family, /proc/stb/frontend/N/t2mi) decapsulate in hardware and provide the DVB-T2 stream from the
				// selected PLP, so a channel list with T2-MI on the transponder works as in other images. 0 = no T2-MI
				// (takes driver out of T2-MI mode after a T2-MI tune); other drivers ignore the field. Our relay (Hds/DabT2)
				// is untouched: its carriers have their own transponder without T2-MI fields.
				p[n].cmd = DTV_ISDBT_SB_SEGMENT_IDX;
				{
					int t2plp = oparm.sat.t2mi_plp_id, t2pid = oparm.sat.t2mi_pid;
					p[n].u.data = (t2plp >= 0 && t2plp <= 255 && t2pid > 0 && t2pid <= 0x1FFE) ?
						(0x80000000u | ((unsigned int)t2pid << 16) | (unsigned int)t2plp) : 0;
				}
				if (p[n].u.data)
					eDebug("frontend %d: T2-MI PLP %d PID %d -> 0x%x", m_dvbid, oparm.sat.t2mi_plp_id, oparm.sat.t2mi_pid,
						p[n].u.data);
				++n;
#endif
				p[n].cmd = DTV_TUNE;
				cmdseq.num = n + 1;
			}
			else
			{
				p[7].cmd = DTV_TUNE;
				cmdseq.num = 8;
			}
			hdsComandaTuner(recvEvents);
			if (ioctl(m_fd, FE_SET_PROPERTY, &cmdseq) == -1)
			{
				hdsjtuner::refuzat(m_hds_jurnal, m_slotid, "FE_SET_PROPERTY", errno);
				perror("FE_SET_PROPERTY failed");
				hdsComandaRefuzata();
				return;
			}
		}
		else if (m_type == iDVBFrontend::feTerrestrial)
		{
			// Terrestrial via properties (DVB API 5): FE_SET_FRONTEND does not carry the delivery system, and on a DVB-T/T2
			// tuner it leaves the one from the kernel cache. Values are those set by prepare_terrestrial in parm; bandwidth in
			// Hz (0 = Auto); DTV_STREAM_ID only for a selected PLP (DTV_CLEAR already set the default PLP)
			bool t2 = oparm.ter.system == eDVBFrontendParametersTerrestrial::System_DVB_T2;
			struct dtv_property p[14];
			struct dtv_properties cmdseq;
			memset(p, 0, sizeof(p));
			cmdseq.props = p;
			int n = 0;
			p[n++].cmd = DTV_CLEAR;
			p[n].cmd = DTV_DELIVERY_SYSTEM,	p[n++].u.data = t2 ? SYS_DVBT2 : SYS_DVBT;
			p[n].cmd = DTV_FREQUENCY,	p[n++].u.data = parm_frequency;
			p[n].cmd = DTV_BANDWIDTH_HZ,	p[n++].u.data = hdster::latimeHz(oparm.ter.bandwidth);
			p[n].cmd = DTV_CODE_RATE_HP,	p[n++].u.data = parm_u_ofdm_code_rate_HP;
			p[n].cmd = DTV_CODE_RATE_LP,	p[n++].u.data = parm_u_ofdm_code_rate_LP;
			p[n].cmd = DTV_MODULATION,	p[n++].u.data = parm_u_ofdm_constellation;
			p[n].cmd = DTV_TRANSMISSION_MODE,	p[n++].u.data = parm_u_ofdm_transmission_mode;
			p[n].cmd = DTV_GUARD_INTERVAL,	p[n++].u.data = parm_u_ofdm_guard_interval;
			p[n].cmd = DTV_HIERARCHY,	p[n++].u.data = parm_u_ofdm_hierarchy_information;
			p[n].cmd = DTV_INVERSION,	p[n++].u.data = parm_inversion;
			int plp = hdster::plpPentruDriver(oparm.ter.system, oparm.ter.plp_id, m_hds_mn88472 || hdster::vuplus());
			if (plp >= 0)
			{
				p[n].cmd = DTV_STREAM_ID;
				p[n++].u.data = plp;
			}
			p[n++].cmd = DTV_TUNE;
			cmdseq.num = n;
			eDebug("frontend %d: %s %d Hz, latime %d Hz, PLP %d", m_dvbid, t2 ? "DVB-T2" : "DVB-T", parm_frequency,
				hdster::latimeHz(oparm.ter.bandwidth), plp);
			hdsComandaTuner(recvEvents);
			if (ioctl(m_fd, FE_SET_PROPERTY, &cmdseq) == -1)
			{
				m_hds_sistem_pus = -1;
				hdsjtuner::refuzat(m_hds_jurnal, m_slotid, "FE_SET_PROPERTY", errno);
				perror("FE_SET_PROPERTY failed");
				hdsComandaRefuzata();
				return;
			}
			/* DTV_DELIVERY_SYSTEM above changed the kernel delivery system: next cable tune sets it again */
			m_hds_sistem_pus = t2 ? SYS_DVBT2 : SYS_DVBT;
		}
		else if (m_type == iDVBFrontend::feATSC)
		{
			/* ATS0312A: ATSC via properties (lib/dvb/hdsatsc.h): delivery system (SYS_ATSC or SYS_DVBC_ANNEX_B, depending on
			   list or modulation), frequency in Hz, modulation (VSB_8, VSB_16, QAM_64, QAM_256, QAM_AUTO) and inversion */
			int sistem = hdsatsc::sistemNucleu(oparm.atsc.system, oparm.atsc.modulation);
			struct dtv_property p[6];
			struct dtv_properties cmdseq;
			memset(p, 0, sizeof(p));
			cmdseq.props = p;
			int n = 0;
			p[n++].cmd = DTV_CLEAR;
			p[n].cmd = DTV_DELIVERY_SYSTEM,	p[n++].u.data = sistem;
			p[n].cmd = DTV_FREQUENCY,	p[n++].u.data = oparm.atsc.frequency;
			p[n].cmd = DTV_MODULATION,	p[n++].u.data = hdsatsc::modulatieNucleu(oparm.atsc.modulation, oparm.atsc.system);
			p[n].cmd = DTV_INVERSION,	p[n++].u.data = hdsatsc::inversareNucleu(oparm.atsc.inversion);
			p[n++].cmd = DTV_TUNE;
			cmdseq.num = n;
			eDebug("frontend %d: ATSC %u Hz, sistem %d, modulatie %d", m_dvbid, oparm.atsc.frequency, sistem,
				oparm.atsc.modulation);
			hdsComandaTuner(recvEvents);
			if (ioctl(m_fd, FE_SET_PROPERTY, &cmdseq) == -1)
			{
				hdsjtuner::refuzat(m_hds_jurnal, m_slotid, "FE_SET_PROPERTY", errno);
				perror("FE_SET_PROPERTY failed");
				hdsComandaRefuzata();
				return;
			}
		}
		else
#endif
		{
			hdsComandaTuner(recvEvents);
			if (ioctl(m_fd, FE_SET_FRONTEND, &parm) == -1)
			{
				hdsjtuner::refuzat(m_hds_jurnal, m_slotid, "FE_SET_FRONTEND", errno);
				perror("FE_SET_FRONTEND failed");
				hdsComandaRefuzata();
				return;
			}
		}
	}
}

RESULT eDVBFrontend::getFrontendType(int &t)
{
	if (m_type == -1)
		return -ENODEV;
	t = m_type;
	return 0;
}

bool eDVBFrontend::hdsPlsRootNativ(const eDVBFrontendParametersSatellite &sat) const
{
	return hdsms::rootNativPlsSis(sat, m_description, m_dvb_api);
}

bool eDVBFrontend::hdsApskCuS2x() const
{
	return hdsms::apskCereS2x(hdster::vuplus(), m_description, m_hds_s2x, true, true);
}

RESULT eDVBFrontend::prepare_sat(const eDVBFrontendParametersSatellite &feparm, unsigned int tunetimeout)
{
	int res;
	if (feparm.modulation == eDVBFrontendParametersSatellite::Modulation_16APSK ||
		feparm.modulation == eDVBFrontendParametersSatellite::Modulation_32APSK)
	{
		// APSK exists only in DVB-S2 (and requires DVB API 5); FEC is not checked here: the demodulator detects it automatically,
		// and a list with incorrect FEC should not drop a channel the tuner can lock onto
		if (feparm.system != eDVBFrontendParametersSatellite::System_DVB_S2)
		{
			eDebugNoSimulate("APSK necesita DVB-S2, acordare refuzata");
			return -EINVAL;
		}
#if HAVE_DVB_API_VERSION < 5
		eDebugNoSimulate("APSK necesita DVB API 5, acordare refuzata");
		return -EINVAL;
#endif
	}
	if (!m_sec)
	{
		eWarning("no SEC module active!");
		return -ENOENT;
	}
	res = m_sec->prepare(*this, parm, feparm, 1 << (hdsFbcRootSlot >= 0 ? hdsFbcRootSlot : m_slotid), tunetimeout);
	if (!res)
	{
#if HAVE_DVB_API_VERSION >= 3
		eDebugNoSimulate("prepare_sat System %d Freq %d Pol %d SR %d INV %d FEC %d orbpos %d system %d modulation %d pilot %d, rolloff %d, is_id %d, pls %d/%d",
			feparm.system,
			feparm.frequency,
			feparm.polarisation,
			feparm.symbol_rate,
			feparm.inversion,
			feparm.fec,
			feparm.orbital_position,
			feparm.system,
			feparm.modulation,
			feparm.pilot,
			feparm.rolloff,
			hdsms::isiNormalizat(feparm.is_id),
			feparm.pls_mode,
			feparm.pls_code);
#else
		eDebugNoSimulate("prepare_sat System %d Freq %d Pol %d SR %d INV %d FEC %d orbpos %d",
			feparm.system,
			feparm.frequency,
			feparm.polarisation,
			feparm.symbol_rate,
			feparm.inversion,
			feparm.fec,
			feparm.orbital_position);
#endif
		parm_u_qpsk_symbol_rate = feparm.symbol_rate;
		switch (feparm.inversion)
		{
			case eDVBFrontendParametersSatellite::Inversion_On:
				parm_inversion = INVERSION_ON;
				break;
			case eDVBFrontendParametersSatellite::Inversion_Off:
				parm_inversion = INVERSION_OFF;
				break;
			default:
			case eDVBFrontendParametersSatellite::Inversion_Unknown:
				parm_inversion = INVERSION_AUTO;
				break;
		}
		if (feparm.system == eDVBFrontendParametersSatellite::System_DVB_S)
		{
			switch (feparm.fec)
			{
				case eDVBFrontendParametersSatellite::FEC_None:
					parm_u_qpsk_fec_inner = FEC_NONE;
					break;
				case eDVBFrontendParametersSatellite::FEC_1_2:
					parm_u_qpsk_fec_inner = FEC_1_2;
					break;
				case eDVBFrontendParametersSatellite::FEC_2_3:
					parm_u_qpsk_fec_inner = FEC_2_3;
					break;
				case eDVBFrontendParametersSatellite::FEC_3_4:
					parm_u_qpsk_fec_inner = FEC_3_4;
					break;
				case eDVBFrontendParametersSatellite::FEC_5_6:
					parm_u_qpsk_fec_inner = FEC_5_6;
					break;
				case eDVBFrontendParametersSatellite::FEC_7_8:
					parm_u_qpsk_fec_inner = FEC_7_8;
					break;
				default:
					eDebugNoSimulate("no valid fec for DVB-S set.. assume auto");
				case eDVBFrontendParametersSatellite::FEC_Auto:
					parm_u_qpsk_fec_inner = FEC_AUTO;
					break;
			}
		}
#if HAVE_DVB_API_VERSION >= 3
		else // DVB_S2
		{
			switch (feparm.fec)
			{
				case eDVBFrontendParametersSatellite::FEC_1_2:
					parm_u_qpsk_fec_inner = FEC_S2_QPSK_1_2;
					break;
				case eDVBFrontendParametersSatellite::FEC_2_3:
					parm_u_qpsk_fec_inner = FEC_S2_QPSK_2_3;
					break;
				case eDVBFrontendParametersSatellite::FEC_3_4:
					parm_u_qpsk_fec_inner = FEC_S2_QPSK_3_4;
					break;
				case eDVBFrontendParametersSatellite::FEC_3_5:
					parm_u_qpsk_fec_inner = FEC_S2_QPSK_3_5;
					break;
				case eDVBFrontendParametersSatellite::FEC_4_5:
					parm_u_qpsk_fec_inner = FEC_S2_QPSK_4_5;
					break;
				case eDVBFrontendParametersSatellite::FEC_5_6:
					parm_u_qpsk_fec_inner = FEC_S2_QPSK_5_6;
					break;
				case eDVBFrontendParametersSatellite::FEC_7_8:
					parm_u_qpsk_fec_inner = FEC_S2_QPSK_7_8;
					break;
				case eDVBFrontendParametersSatellite::FEC_8_9:
					parm_u_qpsk_fec_inner = FEC_S2_QPSK_8_9;
					break;
				case eDVBFrontendParametersSatellite::FEC_9_10:
					parm_u_qpsk_fec_inner = FEC_S2_QPSK_9_10;
					break;
#if HAVE_DVB_API_VERSION >= 5
				// Channel lists generated by third-party software often set auto FEC on DVB-S2 as well; the driver detects it
				// automatically (on Vu+ Solo SE all channels on 42E were rejected before the tuner)
				case eDVBFrontendParametersSatellite::FEC_Auto:
					parm_u_qpsk_fec_inner = FEC_AUTO;
					break;
#endif
				default:
					eDebugNoSimulate("no valid fec for DVB-S2 set.. abort !!");
					return -EINVAL;
			}
#if HAVE_DVB_API_VERSION < 5
			parm_inversion = (fe_spectral_inversion_t)((feparm.rolloff << 2) | parm_inversion); // Hack.. we use bit 2..3 of inversion param for rolloff
			parm_inversion = (fe_spectral_inversion_t)((feparm.pilot << 4) | parm_inversion); // Hack.. we use bit 4..5 of inversion param for pilot
			if (feparm.modulation == eDVBFrontendParametersSatellite::Modulation_8PSK) 
			{
				parm_u_qpsk_fec_inner = (fe_code_rate_t)((int)parm_u_qpsk_fec_inner+9);
				// 8PSK fec driver values are decimal 9 bigger
			}
#endif
		}
#endif
		// FIXME !!! get frequency range from tuner
		if ( parm_frequency < 900000 || parm_frequency > 2200000 )
		{
			eDebugNoSimulate("%d mhz out of tuner range.. dont tune", parm_frequency/1000);
			return -EINVAL;
		}
		eDebugNoSimulate("tuning to %d mhz", parm_frequency/1000);
	}
	oparm.sat = feparm;
	return res;
}

RESULT eDVBFrontend::prepare_cable(const eDVBFrontendParametersCable &feparm)
{
#if HAVE_DVB_API_VERSION < 3
	parm_frequency = feparm.frequency;
#else
	parm_frequency = feparm.frequency * 1000;
#endif
	parm_u_qam_symbol_rate = feparm.symbol_rate;
	switch (feparm.modulation)
	{
	case eDVBFrontendParametersCable::Modulation_QAM16:
		parm_u_qam_modulation = QAM_16;
		break;
	case eDVBFrontendParametersCable::Modulation_QAM32:
		parm_u_qam_modulation = QAM_32;
		break;
	case eDVBFrontendParametersCable::Modulation_QAM64:
		parm_u_qam_modulation = QAM_64;
		break;
	case eDVBFrontendParametersCable::Modulation_QAM128:
		parm_u_qam_modulation = QAM_128;
		break;
	case eDVBFrontendParametersCable::Modulation_QAM256:
		parm_u_qam_modulation = QAM_256;
		break;
	default:
	case eDVBFrontendParametersCable::Modulation_Auto:
		parm_u_qam_modulation = QAM_AUTO;
		break;
	}
	switch (feparm.inversion)
	{
	case eDVBFrontendParametersCable::Inversion_On:
		parm_inversion = INVERSION_ON;
		break;
	case eDVBFrontendParametersCable::Inversion_Off:
		parm_inversion = INVERSION_OFF;
		break;
	default:
	case eDVBFrontendParametersCable::Inversion_Unknown:
		parm_inversion = INVERSION_AUTO;
		break;
	}
	switch (feparm.fec_inner)
	{
	case eDVBFrontendParametersCable::FEC_None:
		parm_u_qam_fec_inner = FEC_NONE;
		break;
	case eDVBFrontendParametersCable::FEC_1_2:
		parm_u_qam_fec_inner = FEC_1_2;
		break;
	case eDVBFrontendParametersCable::FEC_2_3:
		parm_u_qam_fec_inner = FEC_2_3;
		break;
	case eDVBFrontendParametersCable::FEC_3_4:
		parm_u_qam_fec_inner = FEC_3_4;
		break;
	case eDVBFrontendParametersCable::FEC_5_6:
		parm_u_qam_fec_inner = FEC_5_6;
		break;
	case eDVBFrontendParametersCable::FEC_7_8:
		parm_u_qam_fec_inner = FEC_7_8;
		break;
#if HAVE_DVB_API_VERSION >= 3
	case eDVBFrontendParametersCable::FEC_8_9:
		parm_u_qam_fec_inner = FEC_8_9;
		break;
#endif
	default:
	case eDVBFrontendParametersCable::FEC_Auto:
		parm_u_qam_fec_inner = FEC_AUTO;
		break;
	}
	eDebugNoSimulate("tuning to %d khz, sr %d, fec %d, modulation %d, inversion %d",
		parm_frequency/1000,
		parm_u_qam_symbol_rate,
		parm_u_qam_fec_inner,
		parm_u_qam_modulation,
		parm_inversion);
	oparm.cab = feparm;
	return 0;
}

/* ATS0312A: parm (legacy struct, FE_SET_FRONTEND and reads) receives frequency, modulation, and inversion; tuning is
   dispatched via properties (setFrontend) */
RESULT eDVBFrontend::prepare_atsc(const eDVBFrontendParametersATSC &feparm)
{
	eDVBFrontendParametersATSC p = feparm;
	p.modulation = hdsatsc::modulatieNormalizata(feparm.modulation);
	p.inversion = hdsatsc::inversareNormalizata(feparm.inversion);
	p.system = hdsatsc::sistemNormalizat(feparm.system, p.modulation);
	parm_frequency = p.frequency;
	parm.u.vsb.modulation = (fe_modulation_t)hdsatsc::modulatieNucleu(p.modulation, p.system);
	parm_inversion = (fe_spectral_inversion_t)hdsatsc::inversareNucleu(p.inversion);
	eDebugNoSimulate("tuning to %u Hz (ATSC, sistem %d, modulatie %d, inversare %d)", p.frequency, p.system, p.modulation,
		p.inversion);
	oparm.atsc = p;
	return 0;
}

RESULT eDVBFrontend::prepare_terrestrial(const eDVBFrontendParametersTerrestrial &feparm)
{
	parm_frequency = feparm.frequency;

	switch (feparm.bandwidth)
	{
	case eDVBFrontendParametersTerrestrial::Bandwidth_8MHz:
		parm_u_ofdm_bandwidth = BANDWIDTH_8_MHZ;
		break;
	case eDVBFrontendParametersTerrestrial::Bandwidth_7MHz:
		parm_u_ofdm_bandwidth = BANDWIDTH_7_MHZ;
		break;
	case eDVBFrontendParametersTerrestrial::Bandwidth_6MHz:
		parm_u_ofdm_bandwidth = BANDWIDTH_6_MHZ;
		break;
#if HAVE_DVB_API_VERSION >= 5
	case eDVBFrontendParametersTerrestrial::Bandwidth_5MHz:
		parm_u_ofdm_bandwidth = BANDWIDTH_5_MHZ;
		break;
	case eDVBFrontendParametersTerrestrial::Bandwidth_10MHz:
		parm_u_ofdm_bandwidth = BANDWIDTH_10_MHZ;
		break;
	case eDVBFrontendParametersTerrestrial::Bandwidth_1_712MHz:
		parm_u_ofdm_bandwidth = BANDWIDTH_1_712_MHZ;
		break;
#endif
	default:
	case eDVBFrontendParametersTerrestrial::Bandwidth_Auto:
		parm_u_ofdm_bandwidth = BANDWIDTH_AUTO;
		break;
	}
	switch (feparm.code_rate_LP)
	{
	case eDVBFrontendParametersTerrestrial::FEC_1_2:
		parm_u_ofdm_code_rate_LP = FEC_1_2;
		break;
	case eDVBFrontendParametersTerrestrial::FEC_2_3:
		parm_u_ofdm_code_rate_LP = FEC_2_3;
		break;
	case eDVBFrontendParametersTerrestrial::FEC_3_4:
		parm_u_ofdm_code_rate_LP = FEC_3_4;
		break;
	case eDVBFrontendParametersTerrestrial::FEC_5_6:
		parm_u_ofdm_code_rate_LP = FEC_5_6;
		break;
	case eDVBFrontendParametersTerrestrial::FEC_7_8:
		parm_u_ofdm_code_rate_LP = FEC_7_8;
		break;
#if HAVE_DVB_API_VERSION >= 5
	case eDVBFrontendParametersTerrestrial::FEC_8_9:
		parm_u_ofdm_code_rate_LP = FEC_8_9;
		break;
	case eDVBFrontendParametersTerrestrial::FEC_3_5:
		parm_u_ofdm_code_rate_LP = FEC_3_5;
		break;
	case eDVBFrontendParametersTerrestrial::FEC_4_5:
		parm_u_ofdm_code_rate_LP = FEC_4_5;
		break;
#endif
	default:
	case eDVBFrontendParametersTerrestrial::FEC_Auto:
		parm_u_ofdm_code_rate_LP = FEC_AUTO;
		break;
	}
	switch (feparm.code_rate_HP)
	{
	case eDVBFrontendParametersTerrestrial::FEC_1_2:
		parm_u_ofdm_code_rate_HP = FEC_1_2;
		break;
	case eDVBFrontendParametersTerrestrial::FEC_2_3:
		parm_u_ofdm_code_rate_HP = FEC_2_3;
		break;
	case eDVBFrontendParametersTerrestrial::FEC_3_4:
		parm_u_ofdm_code_rate_HP = FEC_3_4;
		break;
	case eDVBFrontendParametersTerrestrial::FEC_5_6:
		parm_u_ofdm_code_rate_HP = FEC_5_6;
		break;
	case eDVBFrontendParametersTerrestrial::FEC_7_8:
		parm_u_ofdm_code_rate_HP = FEC_7_8;
		break;
#if HAVE_DVB_API_VERSION >= 5
	case eDVBFrontendParametersTerrestrial::FEC_8_9:
		parm_u_ofdm_code_rate_HP = FEC_8_9;
		break;
	case eDVBFrontendParametersTerrestrial::FEC_3_5:
		parm_u_ofdm_code_rate_HP = FEC_3_5;
		break;
	case eDVBFrontendParametersTerrestrial::FEC_4_5:
		parm_u_ofdm_code_rate_HP = FEC_4_5;
		break;
#endif
	default:
	case eDVBFrontendParametersTerrestrial::FEC_Auto:
		parm_u_ofdm_code_rate_HP = FEC_AUTO;
		break;
	}
	switch (feparm.modulation)
	{
	case eDVBFrontendParametersTerrestrial::Modulation_QPSK:
		parm_u_ofdm_constellation = QPSK;
		break;
	case eDVBFrontendParametersTerrestrial::Modulation_QAM16:
		parm_u_ofdm_constellation = QAM_16;
		break;
	case eDVBFrontendParametersTerrestrial::Modulation_QAM64:
		parm_u_ofdm_constellation = QAM_64;
		break;
	case eDVBFrontendParametersTerrestrial::Modulation_QAM256:
		parm_u_ofdm_constellation = QAM_256;
		break;
	default:
	case eDVBFrontendParametersTerrestrial::Modulation_Auto:
		parm_u_ofdm_constellation = QAM_AUTO;
		break;
	}
	switch (feparm.transmission_mode)
	{
	case eDVBFrontendParametersTerrestrial::TransmissionMode_2k:
		parm_u_ofdm_transmission_mode = TRANSMISSION_MODE_2K;
		break;
	case eDVBFrontendParametersTerrestrial::TransmissionMode_8k:
		parm_u_ofdm_transmission_mode = TRANSMISSION_MODE_8K;
		break;
#if HAVE_DVB_API_VERSION >= 5
	case eDVBFrontendParametersTerrestrial::TransmissionMode_4k:
		parm_u_ofdm_transmission_mode = TRANSMISSION_MODE_4K;
		break;
	case eDVBFrontendParametersTerrestrial::TransmissionMode_1k:
		parm_u_ofdm_transmission_mode = TRANSMISSION_MODE_1K;
		break;
	case eDVBFrontendParametersTerrestrial::TransmissionMode_16k:
		parm_u_ofdm_transmission_mode = TRANSMISSION_MODE_16K;
		break;
	case eDVBFrontendParametersTerrestrial::TransmissionMode_32k:
		parm_u_ofdm_transmission_mode = TRANSMISSION_MODE_32K;
		break;
#endif
	default:
	case eDVBFrontendParametersTerrestrial::TransmissionMode_Auto:
		parm_u_ofdm_transmission_mode = TRANSMISSION_MODE_AUTO;
		break;
	}
	switch (feparm.guard_interval)
	{
		case eDVBFrontendParametersTerrestrial::GuardInterval_1_32:
			parm_u_ofdm_guard_interval = GUARD_INTERVAL_1_32;
			break;
		case eDVBFrontendParametersTerrestrial::GuardInterval_1_16:
			parm_u_ofdm_guard_interval = GUARD_INTERVAL_1_16;
			break;
		case eDVBFrontendParametersTerrestrial::GuardInterval_1_8:
			parm_u_ofdm_guard_interval = GUARD_INTERVAL_1_8;
			break;
		case eDVBFrontendParametersTerrestrial::GuardInterval_1_4:
			parm_u_ofdm_guard_interval = GUARD_INTERVAL_1_4;
			break;
#if HAVE_DVB_API_VERSION >= 5
		case eDVBFrontendParametersTerrestrial::GuardInterval_1_128:
			parm_u_ofdm_guard_interval = GUARD_INTERVAL_1_128;
			break;
		case eDVBFrontendParametersTerrestrial::GuardInterval_19_128:
			parm_u_ofdm_guard_interval = GUARD_INTERVAL_19_128;
			break;
		case eDVBFrontendParametersTerrestrial::GuardInterval_19_256:
			parm_u_ofdm_guard_interval = GUARD_INTERVAL_19_256;
			break;
#endif
		default:
		case eDVBFrontendParametersTerrestrial::GuardInterval_Auto:
			parm_u_ofdm_guard_interval = GUARD_INTERVAL_AUTO;
			break;
	}
	switch (feparm.hierarchy)
	{
		case eDVBFrontendParametersTerrestrial::Hierarchy_None:
			parm_u_ofdm_hierarchy_information = HIERARCHY_NONE;
			break;
		case eDVBFrontendParametersTerrestrial::Hierarchy_1:
			parm_u_ofdm_hierarchy_information = HIERARCHY_1;
			break;
		case eDVBFrontendParametersTerrestrial::Hierarchy_2:
			parm_u_ofdm_hierarchy_information = HIERARCHY_2;
			break;
		case eDVBFrontendParametersTerrestrial::Hierarchy_4:
			parm_u_ofdm_hierarchy_information = HIERARCHY_4;
			break;
		default:
		case eDVBFrontendParametersTerrestrial::Hierarchy_Auto:
			parm_u_ofdm_hierarchy_information = HIERARCHY_AUTO;
			break;
	}
	switch (feparm.inversion)
	{
	case eDVBFrontendParametersTerrestrial::Inversion_On:
		parm_inversion = INVERSION_ON;
		break;
	case eDVBFrontendParametersTerrestrial::Inversion_Off:
		parm_inversion = INVERSION_OFF;
		break;
	default:
	case eDVBFrontendParametersTerrestrial::Inversion_Unknown:
		parm_inversion = INVERSION_AUTO;
		break;
	}
	oparm.ter = feparm;
	oparm.ter.system = hdster::sistemNormalizat(feparm.system);
	oparm.ter.plp_id = hdster::plpNormalizat(feparm.system, feparm.plp_id);
	return 0;
}

/* When returning from terrestrial/cable, a Unicable LNB that starts in one second
   may already receive the command. Only for a zap with a single SCR command,
   without switch or motor. If it doesn't catch, eDVBChannel retries satellite
   tuning once, with full time. The physical power clock remains intact including
   at early FE_TIMEDOUT or when cancelling the zap. */
static void hdsRevenireUnicable(eSecCommandList &pasi)
{
	eSecCommand *pornire = 0, *limita = 0;
	int comenzi = 0;
	for (eSecCommandList::iterator i = pasi.begin(); i != pasi.end(); ++i)
	{
		switch (i->cmd)
		{
		case eSecCommand::HDS_UNICABLE_PORNIRE:
			if (pornire)
				return;
			pornire = &*i;
			break;
		case eSecCommand::START_TUNE_TIMEOUT:
			limita = &*i;
			break;
		case eSecCommand::SEND_DISEQC:
			++comenzi;
			break;
		case eSecCommand::SEND_TONEBURST:
		case eSecCommand::SET_ROTOR_MOVING:
			return;
		}
	}
	// With voltage off, sec.cpp has already set the configured pause after 13 V.
	if (!pornire || !limita || comenzi != 1 || pornire->msec < 0 || pornire->msec > 1000 || limita->timeout != 5000)
		return;
	*pornire = eSecCommand(eSecCommand::SLEEP, 1000 - pornire->msec);
	// 1000 + 75 + 150 + 1500 = 2725 ms. On restart the LNB had those 2700 ms.
	limita->timeout = 1500;
	eDebug("[SEC] Unicable: prima incercare dupa 1000 ms, reluare normala fara semnal");
}

RESULT eDVBFrontend::tune(const iDVBFrontendParameters &where, bool blindscan)
{
	m_hds_stat.goleste();
	m_hds_citiri.goleste(); m_hds_citiri_fundal.goleste();
	m_hds_timpi_zap = TimpiZap();
	if (!m_simulate)
		m_hds_timpi_zap.pornire_ms = hdsjurnal::monotonMs();
	unsigned int timeout = 5000;
	/* RPA0612A (AS562): OE-A Blindscan plugin (dmmBlindScan) requests driver blind scan from tuner with
	   tune(parameters, True) when NIM.supportsBlindScan() (Supports_Blind_Scan in /proc/bus/nim_sockets): driver searches
	   the requested slice autonomously and may take long, so timeout is 60 s, as in OE-A/PLi. Any other tune
	   (blindscan = false, default) remains as before. */
	m_blindscan = blindscan;
	eDebugNoSimulate("(%d)tune%s", m_dvbid, blindscan ? " (cautare oarba)" : "");

	m_timeout->stop();
	m_hds_scan_verificare->stop();
	m_hds_e_scanare = false;

	const bool revenire = m_type == feTerrestrial || m_type == feCable;
	int res=0;

	if (!m_sn && !m_simulate)
	{
		eDebug("no frontend device opened... do not try to tune !!!");
		res = -ENODEV;
		goto tune_error;
	}

	if (!m_hds_usb_satellite.empty())
	{
		int requested;
		if (where.getSystem(requested) || (requested == feSatellite) != m_can_handle_dvbs2)
			return -EINVAL;
		if (m_simulate)
			m_type = requested;
		else if ((res = hdsSelectUsbInput(true)) != 0)
			goto tune_error;
	}
	if (m_type == -1)
	{
		res = -ENODEV;
		goto tune_error;
	}

	{
		// On a hybrid tuner we select the required system directly, before voltage and DiSEqC.
		int type;
		if (!where.getSystem(type) && type == iDVBFrontend::feSatellite && m_type != type)
		{
			eDVBFrontendParametersSatellite sat;
			if (where.getDVBS(sat))
			{
				res = -EINVAL;
				goto tune_error;
			}
			res = switchDeliverySystem(type, sat.system == eDVBFrontendParametersSatellite::System_DVB_S2);
			if (res)
				goto tune_error;
		}
	}

	{
		// a tuner that does both cable and terrestrial gets its delivery system checked on every tune, because the
		// kernel may still be on the other one (for example after reopening); switchDeliverySystem sends it only when
		// it differs from the one set on this open descriptor (0.7.4)
		const int both = (1 << iDVBFrontend::feCable) | (1 << iDVBFrontend::feTerrestrial);
		int type;
		if (!where.getSystem(type) && (type == feCable || type == feTerrestrial)
			&& (m_type != type || (m_delsys_types & both) == both))
		{
			// Terrestrial requests the tuning delivery system directly (DVB-T or DVB-T2) so the driver does not switch through the other
			eDVBFrontendParametersTerrestrial ter;
			bool t2 = type == iDVBFrontend::feTerrestrial && !where.getDVBT(ter)
				&& hdster::sistemNormalizat(ter.system) == hdster::SISTEM_T2;
			res = switchDeliverySystem(type, t2);
			if (res)
				goto tune_error;
		}
	}

	if (!m_simulate)
		m_sn->stop();

	// Let SEC compare the pending destination before retiring an accepted move.
	if (!m_simulate && m_sec && (m_type != feSatellite || !m_sec_sequence.rotorSent))
		m_sec->setRotorMoving(m_slotid, false);
	m_sec_sequence.clear();

	where.calcLockTimeout(timeout);
	if (m_blindscan)
		timeout = 60000;

	switch (m_type)
	{
	case feSatellite:
	{
		eDVBFrontendParametersSatellite feparm;
		if (where.getDVBS(feparm))
		{
			eDebug("no dvbs data!");
			res = -EINVAL;
			goto tune_error;
		}
		if (m_rotor_mode != feparm.no_rotor_command_on_tune && !feparm.no_rotor_command_on_tune)
		{
			if (auto *sec_fe = hdsExclusiveSwitchRoot(this))
			{
				eDebug("(fe%d) reset diseqc after leave rotor mode!", m_dvbid);
				sec_fe->m_data[CSW] = sec_fe->m_data[UCSW] = sec_fe->m_data[TONEBURST] = -1;
				// Manual movement already invalidates the position via hdsForgetRotorPosition.
				eDebug("(fe%d) rotor position kept: %ld (cmd %04lx)", m_dvbid, sec_fe->m_data[ROTOR_POS], sec_fe->m_data[ROTOR_CMD] & 0xFFFF);
			}
		}
		m_rotor_mode = feparm.no_rotor_command_on_tune;
		if (!m_simulate)
		{
			m_hds_rotor_locked = false;
			m_hds_rotor_fara_blocare = 0;
			m_hds_rotor_blocare_vazuta = false;
			/* HDSatelit (motor trace): who requested tuning and toward what; sec.cpp adds the motor decision. With
			   stateLostLock state, tune() comes from eDVBChannel::frontendStateChanged (dvb.cpp, "lost lock, trying to
			   retune"): feEvent sets state and notifies the channel before any other tuning */
			m_hds_acordare.goleste();
			hdsurma::completeazaCine(m_hds_acordare,
				m_state == stateLostLock ? "reacordare dupa pierderea semnalului" : "acordare");
			hdsurma::textTp(m_hds_acordare.tp, sizeof(m_hds_acordare.tp), feparm.frequency, feparm.polarisation, feparm.symbol_rate);
			m_hds_acordare.orbital = feparm.orbital_position;
			hdsjtuner::acordareSat(m_hds_jurnal, m_slotid, feparm, m_state == stateLostLock);
		}
		res=prepare_sat(feparm, timeout);
		if (res)
			goto tune_error;
		/* Scan (scan.cpp sets "scanare" reason), only on 5 s timeout (symbol rate above 20000): low symbol rate zigzag
		   retains its timing; a tune with motor running (sec.cpp issued a new command) waits as before. DVB-S with
		   auto FEC also waits 5 s (SCV, 15.11.2026): there the demodulator tests code rates sequentially (in DVB-S2
		   FEC is in the frame header), and SF8008 locked this way in 1.9-4.9 s (tester logs, 30W: 12246 H 31428
		   auto in 4931 ms, 11342 V 34285 auto in 2131 ms); with the 3 s rule they were dropped during scan */
		m_hds_e_scanare = !m_simulate && timeout == 5000 && !strcmp(m_hds_acordare.motiv, "scanare") &&
			!(m_hds_acordare.rotor_cmd != -1 && m_hds_acordare.rotor_cmd != m_hds_acordare.rotor_cmd_vechi) &&
			!(feparm.system == eDVBFrontendParametersSatellite::System_DVB_S &&
				feparm.fec == eDVBFrontendParametersSatellite::FEC_Auto) && hdsZapRapid();

		break;
	}
	case feCable:
	{
		eDVBFrontendParametersCable feparm;
		if (where.getDVBC(feparm))
		{
			res = -EINVAL;
			goto tune_error;
		}
		if (!m_simulate)
			hdsjtuner::acordareCablu(m_hds_jurnal, m_slotid, feparm, m_state == stateLostLock);
		res=prepare_cable(feparm);
		if (res)
			goto tune_error;

		m_sec_sequence.push_back( eSecCommand(eSecCommand::START_TUNE_TIMEOUT, timeout) );
		// Combo tuner switched from T2 to cable: antenna power is turned off (setVoltage, hdsAlimentareAntena)
		m_sec_sequence.push_back( eSecCommand(eSecCommand::SET_VOLTAGE, iDVBFrontend::voltageOff) );
		m_sec_sequence.push_back( eSecCommand(eSecCommand::SET_FRONTEND, 1) );
		break;
	}
	case feTerrestrial:
	{
		eDVBFrontendParametersTerrestrial feparm;
		if (where.getDVBT(feparm))
		{
			eDebug("no -T data");
			res = -EINVAL;
			goto tune_error;
		}
		if (!m_simulate)
			hdsjtuner::acordareTerestru(m_hds_jurnal, m_slotid, feparm, m_state == stateLostLock);
		res=prepare_terrestrial(feparm);
		if (res)
			goto tune_error;

		std::string enable_5V;
		char configStr[255];
		snprintf(configStr, 255, "config.Nims.%d.terrestrial_5V", m_slotid);
		m_sec_sequence.push_back( eSecCommand(eSecCommand::START_TUNE_TIMEOUT, timeout) );
		ePythonConfigQuery::getConfigValue(configStr, enable_5V);
		if (enable_5V == "True")
			m_sec_sequence.push_back( eSecCommand(eSecCommand::SET_VOLTAGE, iDVBFrontend::voltage13) );
		else
			m_sec_sequence.push_back( eSecCommand(eSecCommand::SET_VOLTAGE, iDVBFrontend::voltageOff) );
		m_sec_sequence.push_back( eSecCommand(eSecCommand::SET_FRONTEND, 1) );

		break;
	}
	case feATSC:
	{
		eDVBFrontendParametersATSC feparm;
		if (where.getATSC(feparm))
		{
			eDebug("no ATSC data");
			res = -EINVAL;
			goto tune_error;
		}
		if (!m_simulate)
			hdsjtuner::acordareAtsc(m_hds_jurnal, m_slotid, feparm, m_state == stateLostLock);
		res = prepare_atsc(feparm);
		if (res)
			goto tune_error;
		m_sec_sequence.push_back( eSecCommand(eSecCommand::START_TUNE_TIMEOUT, timeout) );
		m_sec_sequence.push_back( eSecCommand(eSecCommand::SET_VOLTAGE, iDVBFrontend::voltageOff) );
		m_sec_sequence.push_back( eSecCommand(eSecCommand::SET_FRONTEND, 1) );
		break;
	}
	}

	// Planning has finished. A state callback may start another tune.
	m_hds_direct_retry = false;
	m_sec_sequence.current() = m_sec_sequence.begin();

	if (!m_simulate)
	{
		/* Inline only on tuning requested from outside the tuner event loop: after loss of lock (tune() from feEvent,
		   via eDVBChannel) or after failure (scan moves to next transponder from timeout()), sequence remains
		   timer-driven, as before */
		bool hds_pe_loc = m_state != stateLostLock && m_state != stateFailed && hdsZapRapid();
		if (revenire && m_type == feSatellite && hds_pe_loc && !blindscan && m_data[SATCR] != -1 &&
			m_data[CUR_VOLTAGE] == voltageOff && m_data[LINKED_PREV_PTR] == -1 &&
			m_data[LINKED_NEXT_PTR] == -1 && m_hds_acordare.rotor_cmd == -1 &&
			(!strcmp(m_hds_acordare.motiv, "televizor") || !strcmp(m_hds_acordare.motiv, "a doua fereastra")))
			hdsRevenireUnicable(m_sec_sequence);
		m_hds_citiri.goleste(); m_hds_citiri_fundal.goleste(); /* New tune: nothing retained from previous tune (hdscitirifrontend.h) */
		m_tuneTimer->start(0,true);
		m_tuning = 1;
		if (m_state != stateTuning)
		{
			m_state = stateTuning;
			m_stateChanged(this);
		}
		if (hds_pe_loc && m_state == stateTuning)
			hdsSecPeLoc();
	}
	else
		tuneLoop();

	return res;

tune_error:
	m_hds_direct_retry = false;
	if (!m_simulate && m_sec)
		m_sec->setRotorMoving(m_slotid, false);
	m_tuneTimer->stop();
	return res;
}

RESULT eDVBFrontend::connectStateChange(const sigc::slot<void(iDVBFrontend*)> &stateChange, ePtr<eConnection> &connection)
{
	connection = new eConnection(this, m_stateChanged.connect(stateChange));
	return 0;
}

// HDSatelit: terrestrial antenna power (5 V setting). On receivers with the file (SF8008 combo) voltage is not controlled
// by FE_SET_VOLTAGE, but via /proc/stb/frontend/<n>/active_antenna_power; where missing, it does nothing.
static void hdsAlimentareAntena(int slot, const char *stare)
{
	char nume[64];
	snprintf(nume, sizeof(nume), "/proc/stb/frontend/%d/active_antenna_power", slot);
	FILE *f = fopen(nume, "w");
	if (f)
	{
		fputs(stare, f);
		fclose(f);
	}
}

RESULT eDVBFrontend::setVoltage(int voltage)
{
	if (!m_simulate)
	{
		/* 0.7.4: "off" only when not already written by us on the currently open descriptor (cable sequence requested
		   it on every tune, thus on every zap); "on" (T2 with 5 V) is written as before, on every tune */
		if (voltage == voltageOff)
		{
			if (!m_hds_antena_oprita)
				hdsAlimentareAntena(m_slotid, "off");
			m_hds_antena_oprita = true;
		}
		else if (voltage == voltage13 && m_type == feTerrestrial)
		{
			hdsAlimentareAntena(m_slotid, "on");
			m_hds_antena_oprita = false;
		}
	}
	/* Without a satellite delivery system there is no LNB to turn off. Active antenna power above remains
	   separate. If driver accepted terrestrial power, we still send its disable command once. */
	if (voltage == voltageOff && (m_type == feCable || m_type == feTerrestrial || m_type == feATSC) &&
		!(m_delsys_types & (1 << feSatellite)) &&
		(m_data[CUR_VOLTAGE] == -1 || m_data[CUR_VOLTAGE] == voltageOff))
	{
		m_data[CSW] = m_data[UCSW] = m_data[TONEBURST] = -1;
		m_data[CUR_VOLTAGE] = voltageOff;
		return 0;
	}
	if ((m_type == feCable || m_type == feATSC) && voltage != voltageOff)
		return -1;
#if HAVE_DVB_API_VERSION < 3
	secVoltage vlt;
#else
	bool increased=false;
	fe_sec_voltage_t vlt;
#endif
	switch (voltage)
	{
	case voltageOff:
		m_data[CSW]=m_data[UCSW]=m_data[TONEBURST]=-1; // reset diseqc
		vlt = SEC_VOLTAGE_OFF;
		break;
	case voltage13_5:
#if HAVE_DVB_API_VERSION < 3
		vlt = SEC_VOLTAGE_13_5;
		break;
#else
		increased = true;
#endif
	case voltage13:
		vlt = SEC_VOLTAGE_13;
		break;
	case voltage18_5:
#if HAVE_DVB_API_VERSION < 3
		vlt = SEC_VOLTAGE_18_5;
		break;
#else
		increased = true;
#endif
	case voltage18:
		vlt = SEC_VOLTAGE_18;
		break;
	default:
		return -ENODEV;
	}
	if (m_simulate)
	{
		m_hds_alimentare.tensiune(voltage != voltageOff, true, hdsjurnal::monotonMs());
		m_data[CUR_VOLTAGE] = voltage;
		return 0;
	}
#if HAVE_DVB_API_VERSION < 3
	int result = ::ioctl(m_secfd, SEC_SET_VOLTAGE, vlt);
#else
	if (m_type == feSatellite && ::ioctl(m_fd, FE_ENABLE_HIGH_LNB_VOLTAGE, increased) < 0)
		perror("FE_ENABLE_HIGH_LNB_VOLTAGE");
	int result = ::ioctl(m_fd, FE_SET_VOLTAGE, vlt);
#endif
	const int err = result < 0 ? errno : 0;
	// SEC skips an unchanged value. A refused command must stay unknown so the next tune retries it.
	m_hds_alimentare.tensiune(voltage != voltageOff, result >= 0, hdsjurnal::monotonMs());
	m_data[CUR_VOLTAGE] = result < 0 ? -1 : voltage;
	static const char *const requested[] = {"0V", "13V", "18V", "13.5V", "18.5V"};
	hdsjurnal::scrief("tuner", result < 0 ? hdsjurnal::EROARE : hdsjurnal::INFO, "lnb-ioctl",
		"slot=%d frontend=%d tensiune ceruta=%s ioctl=%d errno=%d (acceptarea comenzii, nu masurare electrica)",
		m_slotid, m_dvbid, requested[voltage], result, err);
	if (err)
		errno = err;
	return result;
}

RESULT eDVBFrontend::getState(int &state)
{
	state = m_state;
	return 0;
}

RESULT eDVBFrontend::setTone(int t)
{
	if (m_type != feSatellite)
		return -1;
#if HAVE_DVB_API_VERSION < 3
	secToneMode_t tone;
#else
	fe_sec_tone_mode_t tone;
#endif
	switch (t)
	{
	case toneOn:
		tone = SEC_TONE_ON;
		break;
	case toneOff:
		tone = SEC_TONE_OFF;
		break;
	default:
		return -ENODEV;
	}
	if (m_simulate)
	{
		m_data[CUR_TONE] = t;
		return 0;
	}
#if HAVE_DVB_API_VERSION < 3	
	int result = ::ioctl(m_secfd, SEC_SET_TONE, tone);
#else	
	int result = ::ioctl(m_fd, FE_SET_TONE, tone);
#endif
	const int err = result < 0 ? errno : 0;
	m_data[CUR_TONE] = result < 0 ? -1 : t;
	hdsjurnal::scrief("tuner", result < 0 ? hdsjurnal::EROARE : hdsjurnal::INFO, "lnb-ioctl",
		"slot=%d frontend=%d ton22k cerut=%s ioctl=%d errno=%d (acceptarea comenzii, nu masurare electrica)",
		m_slotid, m_dvbid, t == toneOn ? "pornit" : "oprit", result, err);
	if (err)
		errno = err;
	return result;
}

#if HAVE_DVB_API_VERSION < 3 && !defined(SEC_DISEQC_SEND_MASTER_CMD)
	#define SEC_DISEQC_SEND_MASTER_CMD _IOW('o', 97, struct secCommand *)
#endif

RESULT eDVBFrontend::sendDiseqc(const eDVBDiseqcCommand &diseqc)
{
	return hdsSendDiseqc(diseqc, 0);
}

/* HDSatelit (motor trace, lib/dvb/hdsurmamotor.h): any motor message, whether from a tuning sequence or sent directly
   from Python, is logged after driver response: who requested it, on which tune, where kernel believed the dish was.
   The line goes to a non-blocking pipe; the main thread does not wait for disk I/O. */
static void hdsUrmaComanda(int slot, const eDVBDiseqcCommand &diseqc, int rezultat, const hdsurma::Acordare *acordare,
	const hdsurma::Acordare &ultima, long crezuta, long crezuta_cmd, int ret_driver)
{
	if (!hdsurma::esteMotor(diseqc.data, diseqc.len))
		return;
	if (acordare)
	{
		hdsurma::comandaTrimisa(slot, diseqc.data, diseqc.len, rezultat, "acordare", *acordare, acordare->rotor_de_la,
			acordare->rotor_cmd_vechi, ret_driver);
		return;
	}
	/* Direct transmission: channel and transponder belong to tuner's last tune, requester is current */
	hdsurma::Acordare a = ultima;
	a.rotor_de_la = a.rotor_cmd = a.rotor_cmd_vechi = -1;
	hdsurma::completeazaCine(a, "comanda directa");
	hdsurma::comandaTrimisa(slot, diseqc.data, diseqc.len, rezultat, "directa", a, crezuta, crezuta_cmd, ret_driver);
}

RESULT eDVBFrontend::hdsSendDiseqc(const eDVBDiseqcCommand &diseqc, const hdsurma::Acordare *acordare)
{
	if (m_simulate)
		return 0;
#if HAVE_DVB_API_VERSION < 3
	struct secCommand cmd;
	cmd.type = SEC_CMDTYPE_DISEQC_RAW;
	cmd.u.diseqc.cmdtype = diseqc.data[0];
	cmd.u.diseqc.addr = diseqc.data[1];
	cmd.u.diseqc.cmd = diseqc.data[2];
	cmd.u.diseqc.numParams = diseqc.len-3;
	memcpy(cmd.u.diseqc.params, diseqc.data+3, diseqc.len-3);
	int hds_ret = ::ioctl(m_secfd, SEC_DISEQC_SEND_MASTER_CMD, &cmd);
	int hds_rez = hdsurma::rezultatIoctl(hds_ret, errno);  /* Only < 0 is an error (hdsurmamotor.h) */
#else
	struct dvb_diseqc_master_cmd cmd;
	memcpy(cmd.msg, diseqc.data, diseqc.len);
	cmd.msg_len = diseqc.len;
	int hds_ret = ::ioctl(m_fd, FE_DISEQC_SEND_MASTER_CMD, &cmd);
	int hds_rez = hdsurma::rezultatIoctl(hds_ret, errno);  /* SF8008 (hi-dvb.ko) returns 1 on success */
#endif
	hdsUrmaComanda(m_slotid, diseqc, hds_rez, acordare, m_hds_acordare, m_data[ROTOR_POS], m_data[ROTOR_CMD],
		hds_ret > 0 ? hds_ret : 0);
	if (hds_rez)
		return -EINVAL;
	return 0;
}

/* Scan parameters remain as requested; local copy only prevents repeating dish movement. */
RESULT eDVBFrontend::hdsReiaScanarea(const iDVBFrontendParameters &parametri)
{
	eDVBFrontendParametersSatellite sat;
	eDVBFrontendParameters fara_motor;
	const iDVBFrontendParameters *cerere = &parametri;
	if (!parametri.getDVBS(sat))
	{
		fara_motor.setDVBS(sat, true);
		cerere = &fara_motor;
	}
	hdsurma::Motiv motiv("scanare");
	return tune(*cerere);
}

/* HDSatelit: oparm.sat is the last successful satellite tune (prepare_sat sets it at the
   end), i.e., that of the channel holding the tuner; tune() on it is what eDVBChannel does when losing lock (dvb.cpp),
   without stopping service or recording */
bool eDVBFrontend::hdsPoateReacorda(int orbital)
{
	return !m_simulate && m_sn && m_type == iDVBFrontend::feSatellite && oparm.sat.frequency > 0 &&
		oparm.sat.orbital_position == orbital;
}

int eDVBFrontend::hdsReacordeaza(int orbital, const char *motiv)
{
	if (!hdsPoateReacorda(orbital))
		return -2;
	ePtr<eDVBFrontendParameters> p = new eDVBFrontendParameters();
	/* With motor command: clear leftover no_rotor_command_on_tune from a non-motor tune */
	p->setDVBS(oparm.sat, false);
	hdsurma::Motiv hds_motiv(motiv);
	int res = tune(*p);
	return res > 0 ? -res : res;
}

#if HAVE_DVB_API_VERSION < 3 && !defined(SEC_DISEQC_SEND_BURST)
	#define SEC_DISEQC_SEND_BURST _IO('o', 96)
#endif
RESULT eDVBFrontend::sendToneburst(int burst)
{
	if (m_simulate)
		return 0;
#if HAVE_DVB_API_VERSION < 3
	secMiniCmd cmd = SEC_MINI_NONE;
#else
	fe_sec_mini_cmd_t cmd = SEC_MINI_A;
#endif
	if ( burst == eDVBSatelliteDiseqcParameters::A )
		cmd = SEC_MINI_A;
	else if ( burst == eDVBSatelliteDiseqcParameters::B )
		cmd = SEC_MINI_B;
#if HAVE_DVB_API_VERSION < 3
	if (::ioctl(m_secfd, SEC_DISEQC_SEND_BURST, cmd))
		return -EINVAL;
#else
	if (::ioctl(m_fd, FE_DISEQC_SEND_BURST, cmd))
		return -EINVAL;
#endif
	return 0;
}

RESULT eDVBFrontend::setSEC(iDVBSatelliteEquipmentControl *sec)
{
	m_sec = sec;
	return 0;
}

/* Finished step uses existing sequence, without tune, SET_FRONTEND, or voltage change. Band tone
   is restored after the message, and decoder and channel remain allocated. */
int eDVBFrontend::hdsMotorPasViu(bool east, int steps)
{
	if (steps < 1 || steps > 127 || m_type != feSatellite || m_state == stateClosed
		|| m_state == stateTuning || m_data[CUR_VOLTAGE] <= voltageOff
		|| (m_data[CUR_TONE] != toneOff && m_data[CUR_TONE] != toneOn)
		|| (m_sec_sequence && m_sec_sequence.current() != m_sec_sequence.end()))
		return 0;
	eDVBDiseqcCommand command;
	command.len = 4;
	command.data[0] = 0xE0;
	command.data[1] = 0x31;
	command.data[2] = east ? 0x68 : 0x69;
	command.data[3] = 256 - steps;
	eSecCommandList sequence;
	sequence.push_back(eSecCommand(eSecCommand::SET_TONE, toneOff));
	sequence.push_back(eSecCommand(eSecCommand::SLEEP, 25));
	sequence.push_back(eSecCommand(eSecCommand::SEND_DISEQC, command));
	sequence.push_back(eSecCommand(eSecCommand::SLEEP, 15));
	sequence.push_back(eSecCommand(eSecCommand::SET_TONE, m_data[CUR_TONE]));
	m_sec_sequence = sequence;
	m_tuneTimer->start(0, true);
	return 1;
}

RESULT eDVBFrontend::setSecSequence(eSecCommandList &list)
{
	if (m_data[SATCR] != -1 && m_sec_sequence.current() != m_sec_sequence.end())
		m_sec_sequence.push_back(list);
	else
		m_sec_sequence = list;
	return 0;
}

RESULT eDVBFrontend::getData(int num, long &data)
{
	if ( num < NUM_DATA_ENTRIES )
	{
		data = m_data[num];
		return 0;
	}
	return -EINVAL;
}

RESULT eDVBFrontend::setData(int num, long val)
{
	if ( num < NUM_DATA_ENTRIES )
	{
		m_data[num] = val;
		return 0;
	}
	return -EINVAL;
}

RESULT eDVBFrontend::switchDeliverySystem(int type, bool t2)
{
	if (type != iDVBFrontend::feCable && type != iDVBFrontend::feTerrestrial && type != iDVBFrontend::feSatellite)
		return -EINVAL;
	if (!(m_delsys_types & (1 << type)))
		return -EINVAL;
#if HAVE_DVB_API_VERSION >= 5
	/* HDSatelit (0.7.4): only when kernel is not already on requested delivery system. Previously ioctl was issued
	   on every tune, thus on every cable zap; any tuner ioctl waits on the semaphore held by kernel tuner thread while
	   driver is working, and a driver with set_property can propagate it to the tuner. What enigma2 set is
	   tracked in m_hds_sistem_pus and cleared on open, close, and rejection (then it is resent). */
	// The second parameter selects the second generation of the required family (T2 or S2).
	int sistem = type == iDVBFrontend::feCable ? SYS_DVBC_ANNEX_A : (t2 ? SYS_DVBT2 : SYS_DVBT);
	if (type == iDVBFrontend::feSatellite)
		sistem = t2 ? SYS_DVBS2 : SYS_DVBS;
	const char *nume = type == iDVBFrontend::feSatellite ? (t2 ? "DVB-S2" : "DVB-S") :
		(type == iDVBFrontend::feCable ? "DVB-C" : (t2 ? "DVB-T2" : "DVB-T"));
	if (!m_simulate && sistem != m_hds_sistem_pus)
	{
		struct dtv_property p[2];
		struct dtv_properties cmdseq;
		memset(p, 0, sizeof(p));
		p[0].cmd = DTV_CLEAR;
		p[1].cmd = DTV_DELIVERY_SYSTEM;
		p[1].u.data = sistem;
		cmdseq.num = 2;
		cmdseq.props = p;
		if (::ioctl(m_fd, FE_SET_PROPERTY, &cmdseq) < 0)
		{
			m_hds_sistem_pus = -1;
			// A single return to the old family selection. DTV_TUNE stays on S2.
			if (sistem == SYS_DVBS2 && (errno == EINVAL || errno == EOPNOTSUPP))
				return switchDeliverySystem(type, false);
			hdsjtuner::sistem(m_slotid, nume, errno);
			eWarning("frontend %d: setting the delivery system failed (%m)", m_dvbid);
			return -EINVAL;
		}
		m_hds_sistem_pus = sistem;
	}
	if (m_type != type)
	{
		eDebugNoSimulate("frontend %d switched to %s", m_dvbid, nume);
		if (!m_simulate)
			hdsjtuner::sistem(m_slotid, nume, 0);
	}
	m_type = type;
	return 0;
#else
	return m_type == type ? 0 : -EINVAL;
#endif
}

int eDVBFrontend::isCompatibleWith(ePtr<iDVBFrontendParameters> &feparm)
{
	int type;
	if (feparm->getSystem(type) || type < 0 || !(m_delsys_types & (1 << type)) || !m_enabled)
		return 0;
	if (type == eDVBFrontend::feSatellite)
	{
		ASSERT(m_sec);
		eDVBFrontendParametersSatellite sat_parm;
		int ret = feparm->getDVBS(sat_parm);
		ASSERT(!ret);
		if (sat_parm.system == eDVBFrontendParametersSatellite::System_DVB_S2 && !m_can_handle_dvbs2)
			return 0;
		// A tuner without FE_CAN_MULTISTREAM would lock onto another stream or nothing; however, stream 0 with default sequence
		// (":0:0:1" suffix from lists made on other images) is a regular transponder, as in OE-Alliance: tuner locks onto it tuned
		// without filter, and an idle multistream tuner is selected first (lib/dvb/hdsmultistream.h, tunerPrimeste and scorTuner)
		bool tuner_multistream = m_multistream && m_can_handle_dvbs2;
		if (!hdsms::tunerPrimeste(sat_parm.is_id, sat_parm.pls_mode, sat_parm.pls_code, tuner_multistream))
			return 0;
		// Transponder with T2-MI (channel lists from other images) works directly only on tuners with in-driver T2-MI decapsulation;
		// with mixed tuners it is not given to one without, and Hds/DabT2 routes the channel via relay when T2-MI tuner is
		// busy or cannot lock the satellite (lib/dvb/hdst2mi.h)
		if (!hdst2mi::tunerPrimeste(hdst2mi::areT2mi(sat_parm.system == eDVBFrontendParametersSatellite::System_DVB_S2,
				sat_parm.t2mi_plp_id, sat_parm.t2mi_pid), hdst2mi::tunerCuT2mi(m_dvbid), hdst2mi::receptorCuT2mi()))
			return 0;
		ret = m_sec->canTune(sat_parm, this, 1 << (hdsFbcRootSlot >= 0 ? hdsFbcRootSlot : m_slotid));
		if (ret > 1 && sat_parm.system == eDVBFrontendParametersSatellite::System_DVB_S && m_can_handle_dvbs2)
			ret -= 1;
		return hdsms::scorTuner(ret, sat_parm.is_id, sat_parm.pls_mode, sat_parm.pls_code, tuner_multistream);
	}
	// Multi-system tuner without mode file receives only user-selected delivery systems (lib/dvb/hdstipales.h)
	else if (type == eDVBFrontend::feCable)
		return hdstip::scor(type, m_hds_tipuri_alese, 2);  // more prio for cable frontends
	else if (type == eDVBFrontend::feTerrestrial)
		return hdstip::scor(type, m_hds_tipuri_alese, 1);
	else if (type == eDVBFrontend::feATSC)
		return 1;  // Only ATSC tuners have the bit set (m_delsys_types), so they do not compete with others
	return 0;
}

bool eDVBFrontend::setSlotInfo(ePyObject obj)
{
	ePyObject Id, Descr, Enabled, IsDVBS2, frontendId;
	if (!PyTuple_Check(obj) || PyTuple_Size(obj) != 5)
		goto arg_error;
	Id = PyTuple_GET_ITEM(obj, 0);
	Descr = PyTuple_GET_ITEM(obj, 1);
	Enabled = PyTuple_GET_ITEM(obj, 2);
	IsDVBS2 = PyTuple_GET_ITEM(obj, 3);
	frontendId = PyTuple_GET_ITEM(obj, 4);
	m_slotid = PyLong_AsLong(Id);
	if (!PyLong_Check(Id) || !PyUnicode_Check(Descr) || !PyBool_Check(Enabled) || !PyBool_Check(IsDVBS2) || !PyLong_Check(frontendId))
		goto arg_error;
	{
		// PyUnicode_AsUTF8 returns NULL for a str with surrogates (strcpy(NULL) stopped enigma2), and the
		// description comes from Python: it is copied with a bound, m_description is char[128]
		const char *descr = PyUnicode_AsUTF8(Descr);
		if (!descr)
		{
			PyErr_Clear();
			goto arg_error;
		}
		snprintf(m_description, sizeof(m_description), "%s", descr);
	}
	if (PyLong_AsLong(frontendId) == -1 || PyLong_AsLong(frontendId) != m_dvbid) {
//		eDebugNoSimulate("skip slotinfo for slotid %d, descr %s",
//			m_slotid, m_description);
		return false;
	}
	m_enabled = Enabled == Py_True;
	// HACK.. the rotor workaround is neede for all NIMs with LNBP21 voltage regulator...
	m_need_rotor_workaround = !!strstr(m_description, "Alps BSBE1") ||
		!!strstr(m_description, "Alps BSBE2") ||
		!!strstr(m_description, "Alps -S") ||
		!!strstr(m_description, "BCM4501");
	m_can_handle_dvbs2 = IsDVBS2 == Py_True;
	/* Only the selected input participates in real and simulated allocations. */
	if (m_hds_usb_primary_types)
		m_delsys_types = m_can_handle_dvbs2 ? (1 << feSatellite) : m_hds_usb_primary_types;
	eDebugNoSimulate("setSlotInfo for dvb frontend %d to slotid %d, descr %s, need rotorworkaround %s, enabled %s, DVB-S2 %s",
		m_dvbid, m_slotid, m_description, m_need_rotor_workaround ? "Yes" : "No", m_enabled ? "Yes" : "No", m_can_handle_dvbs2 ? "Yes" : "No" );
	return true;
arg_error:
	PyErr_SetString(PyExc_Exception,
		"eDVBFrontend::setSlotInfo must get a tuple with first param slotid, second param slot description and third param enabled boolean");
	return false;
}
