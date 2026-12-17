# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Optional content resolution and driver-advertised automatic deinterlacing."""
import os

_control = None
DEINTERLACE = "/proc/stb/vmpeg/0/deinterlace"


def N_(text):
	return text


ROWS = (("auto_resolution", "hds_auto_resolution", N_("Resolution follows the video")),
	("deinterlace", "hds_auto_deinterlace", N_("Automatic deinterlacing")))
DESCRIPTION = N_("Folosește modurile televizorului sau, dacă acesta nu le declară, lista receptorului. HDMI se poate resincroniza la schimbarea imaginii.")


def read(path):
	try:
		with open(path) as stream:
			return stream.read(8192).strip()
	except OSError:
		return ""


def deinterlaceOffered(path=DEINTERLACE):
	return os.path.exists(path) and "auto" in read(path + "_choices").split()


def initConfig():
	from Components import HdsModJoc
	HdsModJoc.initConfig()
	from Components import HdsHdmiBanda
	HdsHdmiBanda.initConfig()
	from Components import HdsHdmi4kStabil
	HdsHdmi4kStabil.initConfig()
	from Components.config import config, ConfigYesNo
	for key, attr, label in ROWS:
		if attr not in config.av.dict():
			element = ConfigYesNo(default=False)
			setattr(config.av, attr, element)
			element.addNotifier(changed, initial_call=False)


def elements():
	try:
		from Components.config import config
		from Components import VideoOutput
		output = VideoOutput.videoOutput
		if output is None or output.simulation:
			return []
		from Components import HdsHdmiBanda
		from Components import HdsHdmi4kStabil
		from Components import HdsModJoc
		return [(key, label, getattr(config.av, attr)) for key, attr, label in ROWS
			if (bool(output.choices.get("videomode")) if key == "auto_resolution" else deinterlaceOffered())] + HdsHdmiBanda.elements() + HdsHdmi4kStabil.elements(output) + HdsModJoc.elements()
	except (ImportError, AttributeError):
		return []


def values():
	from Components.config import config
	return tuple(bool(getattr(config.av, attr).value) for key, attr, label in ROWS)


def chooseMode(modes, preferred, height, progressive, rate, parts):
	"""Exact content mode; without EDID use the driver's list, as the manual video screen does."""
	if height <= 0 or rate <= 0 or progressive not in (0, 1):
		return None
	# Interlaced video can report frames (25) or fields (50) per second.
	hz = rate / 1000.0
	if progressive == 0 and hz <= 30.1:
		hz *= 2
	nearest = min((24, 25, 30, 50, 60), key=lambda n: abs(n - hz))
	if abs(nearest - hz) > 0.6:
		return None
	target = "%d%s" % (height, "p" if progressive else "i")
	allowed = preferred or modes
	for mode in modes:
		group, frequency = parts(mode)
		if mode in allowed and group == target and frequency == str(nearest):
			return mode
	return None


class Controller:
	def __init__(self, session, output, options=values, timer=None, blocked=None, deinterlace=DEINTERLACE):
		self.session, self.output, self.options = session, output, options
		self.timer = timer
		self.blocked = blocked or self.busy
		self.deinterlace = deinterlace
		self.savedMode, self.savedDeinterlace = None, None
		self.lastSample = None
		self.samples = 0
		self.lastMode = None
		self.failed = None
		self.refused = None
		self.fixedAtApply = None

	def fixedMode(self):
		try:
			from Components.config import config
			return config.av.hds_videomode.value
		except (ImportError, AttributeError):
			return None

	def busy(self):
		try:
			from Screens import Standby
			if Standby.inStandby:
				return True
		except ImportError:
			pass
		name = getattr(getattr(self.session, "current_dialog", None), "__class__", type(None)).__name__
		return name not in ("InfoBar", "MoviePlayer", "HdsYouTubeRedare")

	def sample(self):
		from enigma import iServiceInformation
		service = self.session.nav.getCurrentService()
		info = service.info() if service else None
		ref = self.session.nav.getCurrentlyPlayingServiceReference()
		if not info or not ref:
			return None
		return (ref.toString(), info.getInfo(iServiceInformation.sVideoHeight),
			info.getInfo(iServiceInformation.sProgressive), info.getInfo(iServiceInformation.sFrameRate))

	def schedule(self, *args):
		if self.timer and (any(self.options()) or self.savedMode is not None or self.savedDeinterlace is not None):
			self.timer.start(500, True)

	def writeDeinterlace(self, value):
		try:
			if value not in read(self.deinterlace + "_choices").split():
				return False
			with open(self.deinterlace, "w") as stream:
				stream.write(value)
			return True
		except OSError:
			return False

	def restoreMode(self):
		if self.savedMode is None:
			return
		self.output.restore(self.savedMode)
		mode = self.savedMode.get("videomode")
		if mode in self.output.choices.get("videomode", ()):
			self.output.write("videomode", mode)
		self.savedMode, self.lastMode = None, None

	def step(self, sample=None):
		auto, deinterlace = self.options()
		if self.blocked():
			if self.timer and (auto or deinterlace or self.savedMode is not None or self.savedDeinterlace is not None):
				self.timer.start(2000, True)
			return
		if self.savedMode is not None and self.fixedMode() != self.fixedAtApply:
			# A confirmed manual change made while this controller was paused is the new baseline.
			self.savedMode, self.lastMode, self.refused = None, None, None
		if not auto:
			self.restoreMode()
		if not deinterlace and self.savedDeinterlace is not None:
			if self.writeDeinterlace(self.savedDeinterlace):
				self.savedDeinterlace = None
		if deinterlace and deinterlaceOffered(self.deinterlace):
			current = read(self.deinterlace)
			if current != "auto" and current in read(self.deinterlace + "_choices").split():
				if self.savedDeinterlace is None:
					self.savedDeinterlace = current
				self.writeDeinterlace("auto")
		if auto:
			try:
				sample = self.sample() if sample is None else sample
				if sample != self.lastSample:
					self.lastMode, self.refused = None, None
				self.samples = self.samples + 1 if sample == self.lastSample else 1
				self.lastSample = sample
				if sample and self.samples >= 2:
					self.output.readPreferred()
					from Components.VideoOutput import modeParts
					mode = chooseMode(self.output.choices.get("videomode", ()), self.output.preferred,
						*sample[1:], parts=modeParts)
					if mode and mode != self.lastMode and mode != self.refused:
						if self.savedMode is None:
							self.savedMode = {k:v for k,v in self.output.snapshot().items() if k.startswith("videomode")}
							self.fixedAtApply = self.fixedMode()
						if self.output.apply({"videomode":mode, "rate_by_channel":False}) and self.output.write("videomode",mode):
							self.lastMode = mode
							print("[HdsVideoContinut] video mode %s" % mode)
						else:
							self.refused = mode
							self.restoreMode()
					elif not mode:
						self.restoreMode()
				self.failed = None
			except Exception as error:
				if type(error).__name__ != self.failed:
					print("[HdsVideoContinut] %s" % type(error).__name__)
				self.failed = type(error).__name__
		if self.timer and (auto or deinterlace):
			self.timer.start(2000, True)


def changed(*args):
	if _control:
		_control.schedule()


def porneste(session):
	global _control
	if _control is not None:
		return _control
	from Components import VideoOutput
	from enigma import eTimer
	if VideoOutput.videoOutput is None or VideoOutput.videoOutput.simulation:
		return None
	initConfig()
	from Components import HdsModJoc
	HdsModJoc.start(session)
	from Components import HdsHdmiBanda
	HdsHdmiBanda.start(session, VideoOutput.videoOutput)
	from Components import HdsHdmi4kStabil
	HdsHdmi4kStabil.start(session, VideoOutput.videoOutput)
	timer = eTimer()
	_control = Controller(session, VideoOutput.videoOutput, timer=timer)
	timer.callback.append(_control.step)
	session.nav.event.append(_control.schedule)
	if any(values()):
		_control.schedule()
	return _control
