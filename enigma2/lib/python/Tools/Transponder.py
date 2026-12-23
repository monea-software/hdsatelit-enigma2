# Modified by moneasoftware.com and hdsatelit.com, 2026
from enigma import eDVBFrontendParametersSatellite, eDVBFrontendParametersCable, eDVBFrontendParametersTerrestrial
from Components.NimManager import nimmanager

def ConvertToHumanReadable(tp, type = None):
	if tp is None:
		return {}

	def text(cheie, tabel):
		v = tp.get(cheie)
		return "" if v is None else tabel.get(v, str(v))

	ret = { }
	if type is None:
		type = tp.get("tuner_type", "None")
	if type == "DVB-S":
		ret["tuner_type"] = _("Satellite")
		ret["inversion"] = text("inversion", {
			eDVBFrontendParametersSatellite.Inversion_Unknown : _("Auto"),
			eDVBFrontendParametersSatellite.Inversion_On : _("On"),
			eDVBFrontendParametersSatellite.Inversion_Off : _("Off")})
		ret["fec_inner"] = text("fec_inner", {
			eDVBFrontendParametersSatellite.FEC_None : _("None"),
			eDVBFrontendParametersSatellite.FEC_Auto : _("Auto"),
			eDVBFrontendParametersSatellite.FEC_1_2 : "1/2",
			eDVBFrontendParametersSatellite.FEC_2_3 : "2/3",
			eDVBFrontendParametersSatellite.FEC_3_4 : "3/4",
			eDVBFrontendParametersSatellite.FEC_5_6 : "5/6",
			eDVBFrontendParametersSatellite.FEC_7_8 : "7/8",
			eDVBFrontendParametersSatellite.FEC_3_5 : "3/5",
			eDVBFrontendParametersSatellite.FEC_4_5 : "4/5",
			eDVBFrontendParametersSatellite.FEC_8_9 : "8/9",
			eDVBFrontendParametersSatellite.FEC_9_10 : "9/10"})
		ret["modulation"] = text("modulation", {
			eDVBFrontendParametersSatellite.Modulation_Auto : _("Auto"),
			eDVBFrontendParametersSatellite.Modulation_QPSK : "QPSK",
			eDVBFrontendParametersSatellite.Modulation_QAM16 : "QAM16",
			eDVBFrontendParametersSatellite.Modulation_8PSK : "8PSK",
			eDVBFrontendParametersSatellite.Modulation_16APSK : "16APSK",
			eDVBFrontendParametersSatellite.Modulation_32APSK : "32APSK"})
		position = tp.get("orbital_position")
		try:
			position = int(position)
		except (TypeError, ValueError, OverflowError):
			ret["orbital_position"] = ""
		else:
			ret["orbital_position"] = nimmanager.getSatName(position)
		ret["polarization"] = text("polarization", {
			eDVBFrontendParametersSatellite.Polarisation_Horizontal : _("Horizontal"),
			eDVBFrontendParametersSatellite.Polarisation_Vertical : _("Vertical"),
			eDVBFrontendParametersSatellite.Polarisation_CircularLeft : _("Circular left"),
			eDVBFrontendParametersSatellite.Polarisation_CircularRight : _("Circular right")})
		ret["system"] = text("system", {
			eDVBFrontendParametersSatellite.System_DVB_S : "DVB-S",
			eDVBFrontendParametersSatellite.System_DVB_S2 : "DVB-S2"})
		if ret["system"] == "DVB-S2":
			ret["rolloff"] = text("rolloff", {
				eDVBFrontendParametersSatellite.RollOff_alpha_0_35 : "0.35",
				eDVBFrontendParametersSatellite.RollOff_alpha_0_25 : "0.25",
				eDVBFrontendParametersSatellite.RollOff_alpha_0_20 : "0.20"})
			ret["pilot"] = text("pilot", {
				eDVBFrontendParametersSatellite.Pilot_Unknown : _("Auto"),
				eDVBFrontendParametersSatellite.Pilot_On : _("On"),
				eDVBFrontendParametersSatellite.Pilot_Off : _("Off")})
	elif type == "DVB-C":
		ret["tuner_type"] = _("Cable")
		ret["modulation"] = text("modulation", {
			eDVBFrontendParametersCable.Modulation_Auto: _("Auto"),
			eDVBFrontendParametersCable.Modulation_QAM16 : "QAM16",
			eDVBFrontendParametersCable.Modulation_QAM32 : "QAM32",
			eDVBFrontendParametersCable.Modulation_QAM64 : "QAM64",
			eDVBFrontendParametersCable.Modulation_QAM128 : "QAM128",
			eDVBFrontendParametersCable.Modulation_QAM256 : "QAM256"})
		ret["inversion"] = text("inversion", {
			eDVBFrontendParametersCable.Inversion_Unknown : _("Auto"),
			eDVBFrontendParametersCable.Inversion_On : _("On"),
			eDVBFrontendParametersCable.Inversion_Off : _("Off")})
		ret["fec_inner"] = text("fec_inner", {
			eDVBFrontendParametersCable.FEC_None : _("None"),
			eDVBFrontendParametersCable.FEC_Auto : _("Auto"),
			eDVBFrontendParametersCable.FEC_1_2 : "1/2",
			eDVBFrontendParametersCable.FEC_2_3 : "2/3",
			eDVBFrontendParametersCable.FEC_3_4 : "3/4",
			eDVBFrontendParametersCable.FEC_5_6 : "5/6",
			eDVBFrontendParametersCable.FEC_7_8 : "7/8",
			eDVBFrontendParametersCable.FEC_8_9 : "8/9"})
	elif type == "DVB-T":
		# DVB-T2 values (256QAM, 1/128, 32k...) are in the structure after Auto; an unknown value is shown as a number, it does
		# not stop the screen
		T = eDVBFrontendParametersTerrestrial
		t2 = tp.get("system") == T.System_DVB_T2
		ret["tuner_type"] = _("Terrestrial")
		ret["system"] = text("system", {T.System_DVB_T: "DVB-T", T.System_DVB_T2: "DVB-T2"})
		ret["plp_id"] = ""
		if t2:
			ret["plp_id"] = text("plp_id", {-1: _("Auto")})
		elif tp.get("system") == T.System_DVB_T:
			ret["plp_id"] = _("Auto")
		ret["bandwidth"] = text("bandwidth", {
			T.Bandwidth_Auto : _("Auto"),
			T.Bandwidth_8MHz : "8 MHz",
			T.Bandwidth_7MHz : "7 MHz",
			T.Bandwidth_6MHz : "6 MHz",
			T.Bandwidth_5MHz : _("5 MHz"),
			T.Bandwidth_10MHz : _("10 MHz"),
			T.Bandwidth_1_712MHz : "1,712 MHz"})
		fec = {
			T.FEC_Auto : _("Auto"),
			T.FEC_1_2 : "1/2",
			T.FEC_2_3 : "2/3",
			T.FEC_3_4 : "3/4",
			T.FEC_5_6 : "5/6",
			T.FEC_7_8 : "7/8",
			T.FEC_8_9 : "8/9",
			T.FEC_3_5 : "3/5",
			T.FEC_4_5 : "4/5"}
		ret["code_rate_lp"] = text("code_rate_lp", fec)
		ret["code_rate_hp"] = text("code_rate_hp", fec)
		ret["constellation"] = text("constellation", {
			T.Modulation_Auto : _("Auto"),
			T.Modulation_QPSK : "QPSK",
			T.Modulation_QAM16 : "QAM16",
			T.Modulation_QAM64 : "QAM64",
			T.Modulation_QAM256 : "QAM256"})
		ret["transmission_mode"] = text("transmission_mode", {
			T.TransmissionMode_Auto : _("Auto"),
			T.TransmissionMode_1k : "1k",
			T.TransmissionMode_2k : "2k",
			T.TransmissionMode_4k : "4k",
			T.TransmissionMode_8k : "8k",
			T.TransmissionMode_16k : "16k",
			T.TransmissionMode_32k : "32k"})
		ret["guard_interval"] = text("guard_interval", {
			T.GuardInterval_Auto : _("Auto"),
			T.GuardInterval_1_32 : "1/32",
			T.GuardInterval_1_16 : "1/16",
			T.GuardInterval_1_8 : "1/8",
			T.GuardInterval_1_4 : "1/4",
			T.GuardInterval_1_128 : "1/128",
			T.GuardInterval_19_128 : "19/128",
			T.GuardInterval_19_256 : "19/256"})
		ret["hierarchy_information"] = text("hierarchy_information", {
			T.Hierarchy_Auto : _("Auto"),
			T.Hierarchy_None : _("None"),
			T.Hierarchy_1 : "1",
			T.Hierarchy_2 : "2",
			T.Hierarchy_4 : "4"})
		ret["inversion"] = text("inversion", {
			T.Inversion_Unknown : _("Auto"),
			T.Inversion_On : _("On"),
			T.Inversion_Off : _("Off")})
	elif type == "ATSC":
		# ATS0312A: numbers from lib/dvb/hdsatsc.h (eDVBFrontendParametersATSC), written here so the module loads even on a
		# binary without the ATSC structure
		ret["tuner_type"] = "ATSC"
		ret["modulation"] = text("modulation", {0: _("Auto"), 1: "QAM16", 2: "QAM32", 3: "QAM64", 4: "QAM128",
			5: "QAM256", 6: "8VSB", 7: "16VSB"})
		ret["system"] = text("system", {0: "ATSC", 1: _("Cablu SUA (QAM)")})
		ret["inversion"] = text("inversion", {2: _("Auto"), 1: _("On"), 0: _("Off")})
		canal = canalAtsc(tp.get("frequency"))
		if canal:
			ret["channel"] = str(canal)
	else:
		print("ConvertToHumanReadable: no or unknown type in tpdata dict!")
	for x in list(tp.keys()):
		if x not in ret:
			ret[x] = tp[x]
	return ret

def canalAtsc(frecventa):
	"""ATS0312A: FCC broadcast channel (2-69, 6 MHz) of a frequency in Hz, as hdsatsc::canalDinFrecventa; None if
	it is not within 1 MHz of a channel center."""
	try:
		hz = int(frecventa)
	except (TypeError, ValueError):
		return None
	for canal in range(2, 70):
		if canal <= 4:
			centru = 57000000 + (canal - 2) * 6000000
		elif canal <= 6:
			centru = 79000000 + (canal - 5) * 6000000
		elif canal <= 13:
			centru = 177000000 + (canal - 7) * 6000000
		else:
			centru = 473000000 + (canal - 14) * 6000000
		if abs(hz - centru) <= 1000000:
			return canal
	return None


# names required by plugins: terrestrial channels in Europe
def getChannelNumber(frequency, nim):
	mhz = frequency / 1000000.0 if frequency > 1000000 else frequency / 1000.0
	if 174 < mhz < 230:
		d = mhz + 1.5
		return str(int(((d - 177.5) / 7) + 5))
	if 470 <= mhz < 863:
		return str(int((mhz - 474) / 8) + 21)
	return ""


def channel2frequency(channel, nim):
	channel = int(channel)
	if 5 <= channel <= 12:
		return (177500 + 7000 * (channel - 5)) * 1000
	if 21 <= channel <= 69:
		return (474000 + 8000 * (channel - 21)) * 1000
	return None


def supportedChannels(nim):
	return True
