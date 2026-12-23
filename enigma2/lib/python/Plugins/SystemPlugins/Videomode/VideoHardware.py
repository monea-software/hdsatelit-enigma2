# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
# Plugins request the list of modes and temporary HDMI mode switching. Use
# only the modes offered by VideoOutput, without other saved settings. Names
# requested by plugins made for OE-Alliance (rates, modes, widescreen_modes, isModeAvailable, isWidescreenMode,
# getPortList) are made from the same list as getModeList and setMode, so everything that shows rates
# receives setMode. Components/AVSwitch.py sends them here too.

# resolutions without widescreen (outside them, the screen is 16:9)
SD = ("576p", "576i", "480p", "480i")


def _iesirea():
	"""(VideoOutput module, output on) or (module, None) when the output is not on"""
	from Components import VideoOutput
	return VideoOutput, VideoOutput.videoOutput


def _alegereaSalvata(VideoOutput, output):
	"""((resolution, frequency), mode, by channel) for the choice saved in Settings > Video, with the resolution and
	frequency as shown by config.av.videomode and config.av.videorate to plugins ("50Hz", "60Hz", ... or "auto"
	with "Frequency by channel"); None when nothing is saved"""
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
		"""[(resolution, [frequencies])], only for the existing digital output."""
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
		"""{resolution: {"50Hz": {50: driver mode}, "60Hz": {60: ...}, ...}} for digital output: exactly
		the pairs that setMode receives (the first driver mode for each resolution and frequency, like setMode);
		{} without video output"""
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
		"""{"HDMI": [resolutions from rates, in the order from Settings > Video]}; {} without modes"""
		groups = list(self.rates)
		return {"HDMI": groups} if groups else {}

	@property
	def widescreen_modes(self):
		return tuple(group for group in self.modes.get("HDMI", []) if group not in SD)

	def isModeAvailable(self, port, mode, rate, availableModes=None):
		"""True when setMode(port, mode, rate) has something to write (availableModes, requested by some plugins, does not change anything: the
		list is the one from rates)"""
		return port in ("HDMI", "DVI") and rate in self.rates.get(mode, {})

	def isWidescreenMode(self, port, mode):
		return mode in self.widescreen_modes

	def getPortList(self):
		return list(self.modes)

	def setMode(self, port, mode, rate):
		"""Temporarily apply resolution and frequency; False for an unsupported choice."""
		if port not in ("HDMI", "DVI"):
			return False
		from Components import VideoOutput
		output = VideoOutput.videoOutput
		if output is None:
			return False
		# Return to the saved choice (the plugin read it from config.av.videomode / videorate before a temporary change):
		# the saved mode is restored with "Frequency by channel" saved, and when the frequency is "auto" or when the TV
		# does not declare the mode. Still unsaved.
		saved = _alegereaSalvata(VideoOutput, output)
		if saved is not None and (mode, str(rate)) == saved[0]:
			return output.apply({"videomode": saved[1], "rate_by_channel": saved[2]})
		rate = str(rate).removesuffix("Hz")
		# Does not guess the frequency for "auto" or "multi" and does not choose a fallback.
		for value in output.screenModes():
			if mode not in (value, VideoOutput.groupKey(value)):
				continue
			if VideoOutput.modeParts(value)[1] == rate:
				return output.apply({"videomode": value, "rate_by_channel": False})
		return False


video_hw = VideoHardware()
