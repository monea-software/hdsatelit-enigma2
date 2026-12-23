# Copyright (C) 2026 moneasoftware.com and hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Current audio track and effectively started subtitle, from the image service."""
import sys
from Components.Converter.Converter import Converter
from Components.Converter.Poll import Poll
from Components.Converter import HdsCommon as C
from Components.Element import cached


class TrackInfo(Poll, Converter):
	def __init__(self, token):
		if token not in ("Audio", "AudioCodec", "AudioLang", "Subtitle", "SubtitleLang", "SubtitleType"):
			raise ValueError("Tip de pista necunoscut: %s" % token)
		Converter.__init__(self, token)
		Poll.__init__(self)
		self._fel = token
		self._gol = False
		self.poll_interval = 1000

	def _audio(self, service):
		try:
			from Components.HdsPisteLimbi import audioTracks
			audio = audioTracks(service)
			if audio is None:
				return "", ""
			numar, index = int(audio.getNumberOfTracks()), int(audio.getCurrentTrack())
			if not 0 <= index < numar:
				return "", ""
			pista = audio.getTrackInfo(index)
			return C.audio_codec(pista.getDescription()), C.language_name(pista.getLanguage())
		except (AttributeError, TypeError, ValueError, RuntimeError):
			return "", ""

	def _subtitrare(self, service):
		# Service list/cache can exist even with subtitles turned off.
		modul = sys.modules.get("Components.HdsPisteLimbi")
		bara = modul.infobarActiv() if modul is not None else C._proprietar(None)
		if bara is None:
			return None
		navigare = getattr(self.source, "navcore", None)
		if navigare is not None and navigare is not getattr(getattr(bara, "session", None), "nav", None):
			return None
		pista = C.piste_subtitrare_pornita(bara)
		if not isinstance(pista, (tuple, list)) or len(pista) < 4:
			return None
		try:
			sub = service.subtitle()
			lista = sub.getSubtitleList() if sub is not None else []
			for rand in (lista or [])[:256]:
				if isinstance(rand, (tuple, list)) and len(rand) >= 5 and C.same_sub(pista, rand):
					return rand
			# Files next to the movie can be started without being in the engine list.
			return pista if len(pista) >= 5 and int(pista[0]) == 2 else None
		except (AttributeError, TypeError, ValueError, RuntimeError):
			return None

	@cached
	def getText(self):
		service = getattr(self.source, "service", None)
		if self._gol or service is None:
			return ""
		if self._fel.startswith("Audio"):
			codec, limba = self._audio(service)
			return codec if self._fel == "AudioCodec" else limba if self._fel == "AudioLang" else " | ".join(v for v in (codec, limba) if v)
		pista = self._subtitrare(service)
		if pista is None:
			return ""
		try:
			fel = int(pista[0])
			tip = {0: "DVB", 1: "teletext"}.get(fel, "")
			if fel == 2:
				tip = C.SUB_FILE_KIND.get(int(pista[2]), "")
			limba = C.language_name(pista[4])
			return tip if self._fel == "SubtitleType" else limba if self._fel == "SubtitleLang" else " | ".join(v for v in (tip, limba) if v)
		except (TypeError, ValueError):
			return ""

	text = property(getText)

	def changed(self, what):
		if what[0] != self.CHANGED_POLL:
			self._gol = what[0] == self.CHANGED_CLEAR
		Converter.changed(self, what)

	def doSuspend(self, suspended):
		self.poll_enabled = not suspended and self._fel.startswith("Subtitle")
		if not suspended:
			self.poll()
