# Copyright (C) 2026 moneasoftware.com and hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Bitrate measured by the image engine, shared between visible labels."""
from enigma import eTimer, iServiceInformation
from Components.Converter.Converter import Converter
from Components.Element import cached
from enigma import eTimer, iServiceInformation

_S_VIDEO = getattr(iServiceInformation, "sVideoBitrate", None)
_S_AUDIO = getattr(iServiceInformation, "sAudioBitrate", None)
_S_TAG = getattr(iServiceInformation, "sTagBitrate", None)
_S_INALTIME = getattr(iServiceInformation, "sVideoHeight", None)


def _citeste(info, cheie):
	try:
		return int(info.getInfo(cheie)) if info is not None and cheie is not None else -1
	except (AttributeError, TypeError, ValueError, RuntimeError):
		return -1


def debite(info):
	video, audio = _citeste(info, _S_VIDEO), _citeste(info, _S_AUDIO)
	if video <= 0 and audio <= 0:
		tag = _citeste(info, _S_TAG)
		if tag > 0:
			return (tag // 1000, max(0, audio)) if _citeste(info, _S_INALTIME) > 0 else (video, tag // 1000)
	return video, audio

_S_VIDEO = getattr(iServiceInformation, "sVideoBitrate", None)
_S_AUDIO = getattr(iServiceInformation, "sAudioBitrate", None)
_S_TAG = getattr(iServiceInformation, "sTagBitrate", None)
_S_INALTIME = getattr(iServiceInformation, "sVideoHeight", None)
MIN_VALID_KBPS = (100, 8)


def _citeste(info, cheie):
	if info is None or cheie is None:
		return -1
	try:
		valoare = info.getInfo(cheie)
		if valoare == -2:
			valoare = info.getInfoString(cheie)
		valoare = int(valoare)
		return valoare if -1 <= valoare <= 1000000000 else -1
	except (AttributeError, TypeError, ValueError, RuntimeError):
		return -1


def debite(info):
	"""Video and audio in kbit/s; -1 means the engine does not have the measurement."""
	video, sunet = _citeste(info, _S_VIDEO), _citeste(info, _S_AUDIO)
	if video > 0 or sunet > 0:
		return video, sunet
	total = _citeste(info, _S_TAG)
	if total > 0:
		total //= 1000
		return (total, max(0, sunet)) if _citeste(info, _S_INALTIME) > 0 else (video, total)
	return video, sunet


class BitrateEngine:
	def __init__(self):
		self.users = []
		self.running = False
		self.sref = None
		self.vcur = self.acur = -1
		self.pollHist = [[], []]
		self.pollTimer = eTimer()
		self.pollTimer.callback.append(self.pollService)

	def attach(self, user):
		if user not in self.users:
			self.users.append(user)
		if not self.running:
			self.running = True
			self.pollTimer.start(1000)
			self.pollService()

	def detach(self, user):
		if user in self.users:
			self.users.remove(user)
		if not self.users:
			self.stop()

	def notify(self):
		for user in tuple(self.users):
			try:
				user() if callable(user) else user.refresh()
			except Exception:
				from Components.Element import reportElementError
				reportElementError(user)

	def getService(self):
		try:
			from NavigationInstance import instance
			return instance.getCurrentService() if instance is not None else None
		except (ImportError, AttributeError, RuntimeError):
			return None

	def update(self):
		self.pollService()

	def stop(self):
		self.pollTimer.stop()
		self.running = False
		self.sref = None
		self.vcur = self.acur = -1
		self.pollHist = [[], []]

	def pollService(self):
		service = self.getService()
		try:
			info = service.info() if service is not None else None
			cheie = getattr(iServiceInformation, "sServiceref", None)
			ref = info.getInfoString(cheie) if info is not None and cheie is not None else None
		except (AttributeError, RuntimeError):
			info = ref = None
		if ref != self.sref:
			self.sref = ref
			self.pollHist = [[], []]
		self.vcur, self.acur = debite(info)
		for index, valoare in enumerate((self.vcur, self.acur)):
			if valoare > 0:
				self.pollHist[index].append(valoare)
				del self.pollHist[index][:-60]
		self.notify()


engine = BitrateEngine()


class BitrateInfo(Converter):
	def __init__(self, type):
		Converter.__init__(self, type)
		self.type = type
		self._gol = False

	def refresh(self):
		Converter.changed(self, (self.CHANGED_POLL,))

	@cached
	def getText(self):
		if self._gol:
			return ""
		video, sunet = engine.vcur, engine.acur
		if self.type in ("Video", "VideoValue"):
			return ("%d" if self.type.endswith("Value") else "%d kbit/s") % video if video > 0 else ""
		if self.type in ("Audio", "AudioValue"):
			return ("%d" if self.type.endswith("Value") else "%d kbit/s") % sunet if sunet > 0 else ""
		return "  ".join(parte for parte in (
			"V: %d kbit/s" % video if video > 0 else "",
			"A: %d kbit/s" % sunet if sunet > 0 else "") if parte)

	text = property(getText)

	@cached
	def getBoolean(self):
		if self._gol:
			return False
		return engine.vcur > 0 if self.type in ("Video", "VideoValue") else engine.acur > 0 if self.type in ("Audio", "AudioValue") else engine.vcur > 0 or engine.acur > 0

	boolean = property(getBoolean)

	def changed(self, what):
		if what[0] != self.CHANGED_POLL:
			self._gol = what[0] == self.CHANGED_CLEAR
		Converter.changed(self, what)

	def doSuspend(self, suspended):
		engine.detach(self.refresh) if suspended else engine.attach(self.refresh)

	def destroy(self):
		engine.detach(self.refresh)
