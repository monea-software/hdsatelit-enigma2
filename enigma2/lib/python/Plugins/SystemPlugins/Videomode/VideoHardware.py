# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
# Pluginurile cer lista modurilor si schimbarea temporara a modului HDMI.
# Foloseste numai modurile oferite de VideoOutput, fara alte setari salvate.
# Numele cerute de pluginurile facute pentru OE-Alliance (rates, modes, widescreen_modes, isModeAvailable,
# isWidescreenMode, getPortList) se fac din aceeasi lista ca getModeList si setMode, deci tot ce arata rates
# primeste setMode. Components/AVSwitch.py le trimite tot aici.

# rezolutiile fara ecran lat (in afara lor, ecranul e 16:9)
SD = ("576p", "576i", "480p", "480i")


def _iesirea():
	"""(modulul VideoOutput, iesirea pornita) sau (modulul, None) cand iesirea nu e pornita"""
	from Components import VideoOutput
	return VideoOutput, VideoOutput.videoOutput


def _alegereaSalvata(VideoOutput, output):
	"""((rezolutie, frecventa), mod, dupa canal) pentru alegerea salvata in Setari > Video, cu rezolutia si frecventa
	cum le arata config.av.videomode si config.av.videorate pluginurilor ("50Hz", "60Hz", ... sau "auto" cu
	"Frecventa dupa canal"); None cand nu e nimic salvat"""
	element = VideoOutput.configElement("hds_videomode")
	if element is None or not element.value:
		return None
	saved = element.value
	byElement = VideoOutput.configElement(VideoOutput.VideoOutput.RATE_ATTR)
	byChannel = bool(byElement is not None and byElement.value)
	group, value = output.splitMode(output.choices.get("videomode", []), saved, byChannel)
	if value == VideoOutput.AUTO_RATE:
		rate = VideoOutput.AUTO_RATE
	else:
		rate = VideoOutput.modeParts(value)[1]
		rate = rate + "Hz" if rate else ""
	return (group, rate), saved, byChannel


class VideoHardware:
	def getModeList(self, port):
		"""[(rezolutie, [frecvente])], numai pentru iesirea digitala existenta."""
		if port not in ("HDMI", "DVI"):
			return []
		from Components import VideoOutput
		output = VideoOutput.videoOutput
		if output is None:
			return []
		result = []
		for value in output.screenModes():
			group = VideoOutput.groupKey(value)
			rate = VideoOutput.modeParts(value)[1]
			entry = next((item for item in result if item[0] == group), None)
			if entry is None:
				entry = (group, [])
				result.append(entry)
			if rate and rate + "Hz" not in entry[1]:
				entry[1].append(rate + "Hz")
		return result

	@property
	def rates(self):
		"""{rezolutie: {"50Hz": {50: modul driverului}, "60Hz": {60: ...}, ...}} pentru iesirea digitala: exact
		perechile pe care setMode le primeste (primul mod al driverului pentru fiecare rezolutie si frecventa, ca
		setMode); {} fara iesire video"""
		VideoOutput, output = _iesirea()
		if output is None:
			return {}
		result = {}
		for value in output.screenModes():
			rate = VideoOutput.modeParts(value)[1]
			if not rate or not rate.isdigit():
				continue
			entry = result.setdefault(VideoOutput.groupKey(value), {})
			entry.setdefault(rate + "Hz", {int(rate): value})
		return result

	@property
	def modes(self):
		"""{"HDMI": [rezolutiile din rates, in ordinea din Setari > Video]}; {} fara moduri"""
		groups = list(self.rates)
		return {"HDMI": groups} if groups else {}

	@property
	def widescreen_modes(self):
		return tuple(group for group in self.modes.get("HDMI", []) if group not in SD)

	def isModeAvailable(self, port, mode, rate, availableModes=None):
		"""True cand setMode(port, mode, rate) are ce scrie (availableModes, cerut de unele pluginuri, nu schimba nimic:
		lista e cea din rates)"""
		return port in ("HDMI", "DVI") and rate in self.rates.get(mode, {})

	def isWidescreenMode(self, port, mode):
		return mode in self.widescreen_modes

	def getPortList(self):
		return list(self.modes)

	def setMode(self, port, mode, rate):
		"""Aplica temporar rezolutia si frecventa; False pentru o alegere neacceptata."""
		if port not in ("HDMI", "DVI"):
			return False
		from Components import VideoOutput
		output = VideoOutput.videoOutput
		if output is None:
			return False
		# Intoarcerea la alegerea salvata (pluginul a citit-o din config.av.videomode / videorate inainte de o schimbare
		# temporara): se pune la loc modul salvat cu "Frecventa dupa canal" salvata, si cand frecventa e "auto" sau cand
		# televizorul nu declara modul. Tot nesalvat.
		saved = _alegereaSalvata(VideoOutput, output)
		if saved is not None and (mode, str(rate)) == saved[0]:
			return output.apply({"videomode": saved[1], "rate_by_channel": saved[2]})
		rate = str(rate).removesuffix("Hz")
		# Nu ghiceste frecventa pentru "auto" sau "multi" si nu alege o rezerva.
		for value in output.screenModes():
			if mode not in (value, VideoOutput.groupKey(value)):
				continue
			if VideoOutput.modeParts(value)[1] == rate:
				return output.apply({"videomode": value, "rate_by_channel": False})
		return False


video_hw = VideoHardware()
