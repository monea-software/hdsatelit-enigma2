/* Modified by moneasoftware.com and hdsatelit.com, 2026 */
#ifndef __lib_dvb_frontendparms_h
#define __lib_dvb_frontendparms_h

#include <lib/python/swig.h>

class SatelliteDeliverySystemDescriptor;
class CableDeliverySystemDescriptor;
class TerrestrialDeliverySystemDescriptor;

struct eDVBFrontendParametersSatellite
{
#ifndef SWIG
	void set(const SatelliteDeliverySystemDescriptor  &);
#endif
	enum {
		Polarisation_Horizontal, Polarisation_Vertical, Polarisation_CircularLeft, Polarisation_CircularRight
	};

	enum {
		Inversion_Off, Inversion_On, Inversion_Unknown
	};

	enum {
		FEC_Auto, FEC_1_2, FEC_2_3, FEC_3_4, FEC_5_6, FEC_7_8, FEC_8_9, FEC_3_5, FEC_4_5, FEC_9_10, FEC_None=15
	};

	enum {
		System_DVB_S, System_DVB_S2
	};

	enum {
		Modulation_Auto, Modulation_QPSK, Modulation_8PSK, Modulation_QAM16,
		Modulation_16APSK=4, Modulation_32APSK=5
	};

	// dvb-s2
	enum {
		RollOff_alpha_0_35, RollOff_alpha_0_25, RollOff_alpha_0_20, RollOff_auto
	};

	enum {
		Pilot_Off, Pilot_On, Pilot_Unknown
	};

	// DVB-S2 multistream (lib/dvb/hdsmultistream.h): is_id 0..255 or No_Stream_Id_Filter, pls_mode, 18-bit pls_code;
	// t2mi_plp_id / t2mi_pid: from lamedb and satellites.xml; sent to driver on DVB-S2 tune as in OE-Alliance
	// (frontend.cpp, DTV_ISDBT_SB_SEGMENT_IDX), and T2-MI capable drivers decapsulate in hardware
	enum {
		No_Stream_Id_Filter = -1
	};

	enum {
		PLS_Root, PLS_Gold, PLS_Combo, PLS_Unknown
	};
	enum {
		PLS_Default_Gold_Code, PLS_Default_Root_Code
	};

	enum {
		No_T2MI_PLP_Id = -1, T2MI_Default_Pid = 4096
	};

	bool no_rotor_command_on_tune;
#ifndef SWIG
	// Finder only. Use existing padding, keep all published field offsets.
	unsigned char lnbProbeVoltage;
	bool lnbProbeTone;
#endif
	unsigned int frequency, symbol_rate;
	int polarisation, fec, inversion, orbital_position, system, modulation, rolloff, pilot;
	int is_id, pls_mode, pls_code, t2mi_plp_id, t2mi_pid;

#ifndef SWIG
	// structure lacks a constructor (resides in unions: eDVBFrontendParameters, eDVBFrontend::oparm), so every place
	// reconstructing it calls this function; Python-instantiated objects receive the same defaults via %extend
	void setMultistreamDefaults()
	{
		lnbProbeVoltage = 0;
		lnbProbeTone = false;
		is_id = No_Stream_Id_Filter;
		pls_mode = PLS_Gold;
		pls_code = 0;
		t2mi_plp_id = No_T2MI_PLP_Id;
		t2mi_pid = T2MI_Default_Pid;
	}
	// stream filter or PLS sequence: only then is DTV_STREAM_ID sent to the driver
	bool needsStreamSelection() const;
#endif
};
#ifdef SWIG
%extend eDVBFrontendParametersSatellite {
	eDVBFrontendParametersSatellite()
	{
		eDVBFrontendParametersSatellite *p = new eDVBFrontendParametersSatellite();
		p->is_id = eDVBFrontendParametersSatellite::No_Stream_Id_Filter;
		p->pls_mode = eDVBFrontendParametersSatellite::PLS_Gold;
		p->pls_code = 0;
		p->t2mi_plp_id = eDVBFrontendParametersSatellite::No_T2MI_PLP_Id;
		p->t2mi_pid = eDVBFrontendParametersSatellite::T2MI_Default_Pid;
		return p;
	}
}
#endif
SWIG_ALLOW_OUTPUT_SIMPLE(eDVBFrontendParametersSatellite);

struct eDVBFrontendParametersCable
{
#ifndef SWIG
	void set(const CableDeliverySystemDescriptor  &);
#endif
	enum {
		Inversion_Off, Inversion_On, Inversion_Unknown
	};

	enum {
		FEC_Auto, FEC_1_2, FEC_2_3, FEC_3_4, FEC_5_6, FEC_7_8, FEC_8_9, FEC_None=15
	};

	enum {
		Modulation_Auto, Modulation_QAM16, Modulation_QAM32, Modulation_QAM64, Modulation_QAM128, Modulation_QAM256
	};

	unsigned int frequency, symbol_rate;
	int modulation, inversion, fec_inner;
};
SWIG_ALLOW_OUTPUT_SIMPLE(eDVBFrontendParametersCable);

struct eDVBFrontendParametersTerrestrial
{
#ifndef SWIG
	void set(const TerrestrialDeliverySystemDescriptor  &);
#endif
	// new values (DVB-T2) are added after Auto: legacy values in lamedb and terrestrial.xml remain intact
	// (lib/dvb/hdsterestru.h)
	enum {
		Bandwidth_8MHz, Bandwidth_7MHz, Bandwidth_6MHz, Bandwidth_Auto, Bandwidth_5MHz, Bandwidth_1_712MHz,
		Bandwidth_10MHz
	};

	enum {
		FEC_1_2, FEC_2_3, FEC_3_4, FEC_5_6, FEC_7_8, FEC_Auto, FEC_8_9 = 7, FEC_3_5, FEC_4_5
	};

	enum {
		TransmissionMode_2k, TransmissionMode_8k, TransmissionMode_Auto, TransmissionMode_4k, TransmissionMode_1k,
		TransmissionMode_16k, TransmissionMode_32k
	};

	enum {
		GuardInterval_1_32, GuardInterval_1_16, GuardInterval_1_8, GuardInterval_1_4, GuardInterval_Auto,
		GuardInterval_1_128, GuardInterval_19_128, GuardInterval_19_256
	};

	enum {
		Hierarchy_None, Hierarchy_1, Hierarchy_2, Hierarchy_4, Hierarchy_Auto
	};

	enum {
		Modulation_QPSK, Modulation_QAM16, Modulation_QAM64, Modulation_Auto, Modulation_QAM256
	};

	enum {
		Inversion_Off, Inversion_On, Inversion_Unknown
	};

	// system: DVB-T or DVB-T2; plp_id: selected PLP (0..255, DVB-T2 only) or No_PLP_Id = default PLP
	enum {
		System_DVB_T, System_DVB_T2
	};

	enum {
		No_PLP_Id = -1
	};

	unsigned int frequency;
	int bandwidth;
	int code_rate_HP, code_rate_LP;
	int modulation;
	int transmission_mode;
	int guard_interval;
	int hierarchy;
	int inversion;
	int system;
	int plp_id;

#ifndef SWIG
	// structure lacks a constructor (resides in unions, like satellite): every place reconstructing it calls this function;
	// Python-instantiated objects receive the same defaults via %extend
	void setDVBT2Defaults()
	{
		system = System_DVB_T;
		plp_id = No_PLP_Id;
	}
#endif
};
#ifdef SWIG
%extend eDVBFrontendParametersTerrestrial {
	eDVBFrontendParametersTerrestrial()
	{
		eDVBFrontendParametersTerrestrial *p = new eDVBFrontendParametersTerrestrial();
		p->system = eDVBFrontendParametersTerrestrial::System_DVB_T;
		p->plp_id = eDVBFrontendParametersTerrestrial::No_PLP_Id;
		return p;
	}
}
#endif
SWIG_ALLOW_OUTPUT_SIMPLE(eDVBFrontendParametersTerrestrial);

// ATSC (North America, South Korea): over-the-air 8VSB and American cable QAM (Annex B) on USB tuners. Values,
// lamedb line `a`, and namespace: lib/dvb/hdsatsc.h (same format as OE-Alliance lists). No constructor (resides
// in unions, like the others); Python-instantiated objects receive defaults via %extend.
struct eDVBFrontendParametersATSC
{
	enum {
		Inversion_Off, Inversion_On, Inversion_Unknown
	};

	enum {
		System_ATSC, System_DVB_C_ANNEX_B
	};

	enum {
		Modulation_Auto, Modulation_QAM16, Modulation_QAM32, Modulation_QAM64, Modulation_QAM128, Modulation_QAM256,
		Modulation_VSB_8, Modulation_VSB_16
	};

	unsigned int frequency;
	int modulation, inversion, system;
};
#ifdef SWIG
%extend eDVBFrontendParametersATSC {
	eDVBFrontendParametersATSC()
	{
		eDVBFrontendParametersATSC *p = new eDVBFrontendParametersATSC();
		p->frequency = 0;
		p->modulation = eDVBFrontendParametersATSC::Modulation_Auto;
		p->inversion = eDVBFrontendParametersATSC::Inversion_Unknown;
		p->system = eDVBFrontendParametersATSC::System_ATSC;
		return p;
	}
}
#endif
SWIG_ALLOW_OUTPUT_SIMPLE(eDVBFrontendParametersATSC);

#endif
