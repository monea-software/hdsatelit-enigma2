# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Compatibility layer of the enigma module for plugins written for the common enigma2 interface.

Called once, from enigma.py queue (placed there by enigma_py_patcher.py at build time):
apply(module globals of enigma). Rules:
- add only names that are MISSING; nothing already exported by C++ is replaced;
- add only what is true on our receiver. Names that plugins look for to find out if the image knows something
  (loadSVG = SVG drawing, setAnimation_* = window animations) are NOT added: a plugin would believe them and break
  (YouTube would request SVG themes);
- do not import enigma (enigma.py is still halfway through when called); receive its globals(). What
it adds (why, who requests it):
- eAVControl (getInstance; getResolutionX/Y, getAspect, getFrameRate, getProgressive, getVideoMode from /proc, the rest
  sent to eAVSwitch): IPTV plugins (XKlass, XStreamity) and others request it when they don't find eAVSwitch;
- getE2Rev (version), getPeerStreamingBoxes (empty list: we don't look for other receivers on the network): foreign web interface, Partnerbox imports
  them at startup and without them they don't start at all;
- eListbox.goTop/goBottom/goLineUp/goLineDown/goPageUp/goPageDown/goLeft/goRight/goPageLeft/goPageRight/goFirst/goLast,
  new direction names (moveBottom, movePageUp...) and getCurrentPage: new plugin lists;
- pNavigation.isRealRecording... (recording types, as numbers), iPlayableService / iRecordableService
  events that our receiver does not send (numbers that are never encountered: the plugin listening to them no
  longer crashes on opening, and the event does not come, as before);
- eDVBDB.setLoadUnlinkedUserbouquets and saveIptvServicelist (no effect: our lists don't have these parts);
- RT_HALIGN_BIDI (= default alignment);
- eStreamServer (0.7.8: getInstance; getConnectedClients, stopStreamClient, stopStream): the stream server on port
  8001 of the image is written in Python (Hds/DabT2/server8001.py), not in C++, so the name was missing. Foreign
  themes request it (ClientsStreaming converter, "stream" icon from ServiceInfoBar addon), plugins and some
  of our modules. The list has only network clients: receiver relays (Stream Relay for TV, DAB+, DVB-T2) are how
  the TV plays those channels, not clients (OE-Alliance counts them too, from 127.0.0.1). At the end, phones
  with a transcoded channel on 8002 (Vu+ with encoder), with encoder sign 1, like in OE-Alliance.
- iPlayableServicePtr.setQpipMode(value, audio) (05.12.2026, QPP0512A): external sound plugins over the satellite channel
  (Alkuds/IPAudioPlus, IPAudio) release the sound of the played service with setQpipMode(False, False) and take it back with
  setQpipMode(False, True); without the method they refused external sound ("This image could not release satellite
  audio"). For DVB service it works via getInfoObject(sHdsServiceAudioOff / sHdsServiceAudioOn) (lib/service/servicedvb.cpp,
  hdsCedeazaSunetul): board decoder without audio PID, audio0 closed, image and timeshift remain. value (QPiP mode
  of other receivers) changes nothing here; for other services (movies, IPTV) it does nothing, as there.
"""

_PROC_VMPEG = "/proc/stb/vmpeg/0/"
_SERVER_FLUX = "Hds.DabT2.server8001"

# A decoder read can wait for the driver during a channel change. Keep the
# synchronous per-event cache only for callers outside the GUI event loop.
_VIDEO_MODE = "/proc/stb/video/videomode"
_video = None
VALABIL_S = 0.5
_cititeVideo = {}
try:
	from time import monotonic as _ceas
except ImportError:  # Python 2: only old tests
	from time import time as _ceas


def _citeste(cale):
	try:
		with open(cale) as f:
			return f.read().strip()
	except (IOError, OSError):
		return None


def _navigatie():
	# Do not import NavigationInstance while enigma.py is being initialized.
	import sys
	return getattr(sys.modules.get("NavigationInstance"), "instance", None)


def _serviciu(nav):
	# A retry or A -> B -> A has a new generation even with an identical reference.
	return (id(nav), getattr(nav, "hdsGeneratieZap", 0), id(getattr(nav, "currentlyPlayingServiceReference", None)))


def _fotografieVideo():
	# Only plain data crosses the worker boundary. Publish the entire frame together.
	date = {_PROC_VMPEG + nume: _citeste(_PROC_VMPEG + nume)
		for nume in ("xres", "yres", "aspect", "framerate", "progressive")}
	date[_VIDEO_MODE] = _citeste(_VIDEO_MODE)
	return date


class _VideoTema:
	def __init__(self, fundal):
		self.lucrator = fundal.Citire(_fotografieVideo, self.publica)
		self.serviciu = self.eveniment = self.la = None
		self.date = {}

	def publica(self, date, eroare):
		nav = _navigatie()
		if self.serviciu == _serviciu(nav):
			self.date = date or {}
			self.la = _ceas()
			# A size change during a slow read needs a fresh sample even if
			# the converter will not poll again until the next second.
			if self.reia:
				self.cere(getattr(nav, "hdsNumarEveniment", None))

	def cere(self, numar):
		self.reia = False
		self.eveniment = numar
		self.lucrator.cere()

	def citeste(self, cale, nav):
		serviciu = _serviciu(nav)
		numar = getattr(nav, "hdsNumarEveniment", None)
		if self.serviciu != serviciu:
			# Citire discards the in-flight answer and retains only the latest request.
			self.serviciu = serviciu
			self.date = {}
			self.la = None
		elif self.lucrator.cerere is not None:
			if self.eveniment != numar:
				self.reia = True
			return self.date.get(cale)
		elif self.la is not None and self.eveniment == numar and 0 <= _ceas() - self.la < VALABIL_S:
			return self.date.get(cale)
		self.cere(numar)
		return self.date.get(cale)


def _citesteVideo(cale):
	global _video
	import sys
	nav = _navigatie()
	fundal = sys.modules.get("Components.HdsDateFundal")
	if getattr(fundal, "interfataPornita", False):
		import threading
		if threading.current_thread() is threading.main_thread():
			if _video is None:
				_video = _VideoTema(fundal)
			return _video.citeste(cale, nav)
	if cale == _VIDEO_MODE:
		return _citeste(cale)
	acum = _ceas()
	numar = (getattr(nav, "hdsNumarEveniment", None), _serviciu(nav))
	tinut = _cititeVideo.get(cale)
	if tinut is not None and tinut[1] == numar and 0 <= acum - tinut[0] < VALABIL_S:
		return tinut[2]
	text = _citeste(cale)
	_cititeVideo[cale] = (acum, numar, text)
	return text


def _int(cale, baza, implicit):
	text = _citesteVideo(cale)
	if not text:
		return implicit
	try:
		return int(text, baza)
	except ValueError:
		return implicit


def _faAVControl(g):
	eAVSwitch = g.get("eAVSwitch")

	class eAVControl(object):
		"""Decoder values for skin converters. Forward other requests to eAVSwitch."""
		_instanta = None

		@classmethod
		def getInstance(cls):
			if cls._instanta is None:
				cls._instanta = cls()
			return cls._instanta

		def getResolutionX(self, defaultVal=0, flags=0):
			return _int(_PROC_VMPEG + "xres", 16, defaultVal)

		def getResolutionY(self, defaultVal=0, flags=0):
			return _int(_PROC_VMPEG + "yres", 16, defaultVal)

		def getAspect(self, defaultVal=0, flags=0):
			return _int(_PROC_VMPEG + "aspect", 16, defaultVal)

		def getFrameRate(self, defaultVal=50000, flags=0):
			return _int(_PROC_VMPEG + "framerate", 10, defaultVal)

		def getProgressive(self, flags=0):
			return bool(_int(_PROC_VMPEG + "progressive", 16, 0))

		def getVideoMode(self, defaultVal="", flags=0):
			return _citesteVideo(_VIDEO_MODE) or defaultVal

		def __getattr__(self, nume):
			if nume.startswith("_") or eAVSwitch is None:
				raise AttributeError(nume)
			return getattr(eAVSwitch.getInstance(), nume)

	return eAVControl


def _serverFlux():
	"""Stream server module, only if the image has already loaded it (no import: enigma.py is still halfway through when
	the layer is applied, and a plugin calling earlier receives an empty list, like a server without clients)."""
	import sys
	return sys.modules.get(_SERVER_FLUX)


_PROC_TCP = ("/proc/net/tcp", "/proc/net/tcp6")
_PORT_TRANSCODARE = 8002
_TRANSCODARE = "Plugins.Extensions.HdsWebControl.flux_transcodare_web"


def _adresaHex(text):
	"""Address from /proc/net/tcp (32-bit words in machine order, little-endian on receivers) as text."""
	import socket
	b = bytes.fromhex(text)
	b = b"".join(b[i:i + 4][::-1] for i in range(0, len(b), 4))
	if len(b) == 16 and b[:12] == b"\0" * 10 + b"\xff\xff":
		b = b[12:]
	return socket.inet_ntop(socket.AF_INET if len(b) == 4 else socket.AF_INET6, b)


def _clientiTranscodare():
	"""[(address, reference, 1)] for phones receiving a transcoded channel on 8002 (transtreamproxy, Vu+ with encoder;
	established connections from /proc/net/tcp and tcp6, without those on the receiver). Reference is the transcoding
	session (HdsWebControl/flux_transcodare_web.py) when there is only one, otherwise empty. 1 = with encoder, like in OE-Alliance. So
	that these are counted as before in HdsCommon.stream_clients (which read them from /proc while eStreamServer was missing)."""
	import sys
	m = sys.modules.get(_TRANSCODARE)
	sesiuni = list(getattr(m, "_SESIUNI", None) or []) if m is not None else []
	if not sesiuni:
		# transtreamproxy uses the board's encoder. Without it there cannot be
		# an encoded stream; do not scan both TCP tables from every GUI poll.
		# Keep a live session authoritative even while device nodes disappear.
		import os
		if not (os.path.isdir("/proc/stb/encoder/0") or os.path.exists("/dev/bcm_enc0")):
			return []
	rez = []
	for cale in _PROC_TCP:
		text = _citeste(cale)
		for rand in (text or "").splitlines()[1:]:
			parti = rand.split()
			if len(parti) < 4 or parti[3] != "01":
				continue
			try:
				adresa, port = parti[1].rsplit(":", 1)
				if int(port, 16) != _PORT_TRANSCODARE:
					continue
				client = _adresaHex(parti[2].rsplit(":", 1)[0])
			except (ValueError, OSError):
				continue
			if client.startswith("127.") or client == "::1":
				continue
			rez.append(client)
	ref = str(getattr(sesiuni[0], "ref", "") or "") if len(sesiuni) == 1 else ""
	return [(client, ref, 1) for client in rez]


def _faStreamServer():
	class eStreamServer(object):
		"""Like eStreamServer from OE-Alliance, over the Python server on 8001 (Hds/DabT2/server8001.py). Called from
		enigma2 thread, like there."""
		_instanta = None

		@classmethod
		def getInstance(cls):
			if cls._instanta is None:
				cls._instanta = cls()
			return cls._instanta

		def getConnectedClients(self):
			"""[(address, reference, 0)] for each network client of the 8001 server (0 = no transcoding), then
			[(address, reference, 1)] for phones with transcoded channel on 8002."""
			m = _serverFlux()
			try:
				rez = list(m.clienti_din_retea()) if m is not None else []
			except Exception:
				rez = []
			try:
				rez.extend(_clientiTranscodare())
			except Exception:
				pass
			return rez

		def stopStreamClient(self, remotehost, serviceref):
			m = _serverFlux()
			try:
				return bool(m.opreste_clientul(remotehost, serviceref)) if m is not None else False
			except Exception:
				return False

		def stopStream(self):
			"""Stop the first client (like in OE-Alliance), not all of them."""
			m = _serverFlux()
			try:
				if m is not None:
					m.opreste_clientul()
			except Exception:
				pass

	return eStreamServer


def _listbox(eListbox):
	"""New direction names, placed on the ones we have (our list is vertical: left/right = one row each)."""
	directii = {
		"moveBottom": "moveEnd", "moveFirst": "moveTop", "moveLast": "moveEnd",
		"movePageUp": "pageUp", "movePageDown": "pageDown",
		"moveLeft": "moveUp", "moveRight": "moveDown",
		"movePageLeft": "pageUp", "movePageRight": "pageDown",
		"refresh": "justCheck",
	}
	for nou, vechi in directii.items():
		if not hasattr(eListbox, nou) and hasattr(eListbox, vechi):
			setattr(eListbox, nou, getattr(eListbox, vechi))
	pasi = {
		"goTop": "moveTop", "goBottom": "moveBottom", "goLineUp": "moveUp", "goLineDown": "moveDown",
		"goPageUp": "movePageUp", "goPageDown": "movePageDown", "goLeft": "moveLeft", "goRight": "moveRight",
		"goPageLeft": "movePageLeft", "goPageRight": "movePageRight", "goFirst": "moveFirst", "goLast": "moveLast",
	}
	for metoda, directie in pasi.items():
		if not hasattr(eListbox, metoda) and hasattr(eListbox, directie):
			setattr(eListbox, metoda, (lambda d: lambda self: self.moveSelection(getattr(eListbox, d)))(directie))
	if not hasattr(eListbox, "getCurrentPage") and hasattr(eListbox, "getItemsPerPage"):
		def getCurrentPage(self):
			pe_pagina = self.getItemsPerPage()
			return self.getCurrentIndex() // pe_pagina + 1 if pe_pagina > 0 else 0
		eListbox.getCurrentPage = getCurrentPage


def _faSetQpipMode(iServiceInformation):
	"""setQpipMode(value, audio=True) for iPlayableServicePtr; None when the kernel lacks the commands (not added)."""
	oprit = getattr(iServiceInformation, "sHdsServiceAudioOff", None)
	pornit = getattr(iServiceInformation, "sHdsServiceAudioOn", None)
	if oprit is None or pornit is None:
		return None

	def setQpipMode(self, value=False, audio=True):
		"""Played service sound: audio=False gives it to another program (board decoder without audio PID, image remains),
		audio=True takes it back, on the previous track. value changes nothing. Returns None, as in the common interface."""
		info = self.info()
		if info is not None:
			info.getInfoObject(pornit if audio else oprit)

	return setQpipMode


# recording types, with the same numbers as in the common interface (bits)
_FELURI_INREGISTRARE = (
	("isRealRecording", 0x01), ("isStreaming", 0x02), ("isPseudoRecording", 0x04), ("isUnknownRecording", 0x08),
	("isFromTimer", 0x10), ("isFromInstantRecording", 0x20), ("isFromEPGrefresh", 0x40),
	("isFromSpecialJumpFastZap", 0x80), ("isAnyRecording", 0xFF),
)

# events that our receiver does not send; receive negative numbers, which never come
_EVENIMENTE = {
	# evNewProgramInfo: from 0.7.5 in kernel (lib/service/iservice.h); remains here for older kernels
	"iPlayableService": ("evNewProgramInfo", "evGstreamerPlayStarted", "evFccFailed", "evUpdateTags", "evUpdateIDv3Cover",
		"evGstreamerStart", "evResumed", "evStreamError", "evTimeshiftError"),
	"iRecordableService": ("evTuneStart", "evPvrTuneStart", "evRecordAborted", "evGstRecordEnded", "evPvrEof",
		"errNoCiConnected", "errNoProgramInfo"),
}


def aplica(g):
	"""Put missing names in g (enigma globals). Returns the list of added names (for log and tests)."""
	puse = []

	def pune(nume, valoare):
		if nume not in g:
			g[nume] = valoare
			puse.append(nume)

	widget = g.get("eWidget")
	if widget is not None:
		for name in ("GRADIENT_OFF", "GRADIENT_VERTICAL", "GRADIENT_HORIZONTAL",
			"RADIUS_TOP_LEFT", "RADIUS_TOP_RIGHT", "RADIUS_TOP", "RADIUS_BOTTOM_LEFT",
			"RADIUS_BOTTOM_RIGHT", "RADIUS_BOTTOM", "RADIUS_LEFT", "RADIUS_RIGHT", "RADIUS_ALL"):
			if hasattr(widget, name):
				pune(name, getattr(widget, name))

	pune("eAVControl", _faAVControl(g))
	versiune = g.get("getEnigmaVersionString")
	pune("getE2Rev", (lambda: versiune()) if versiune else (lambda: ""))
	pune("getPeerStreamingBoxes", lambda: [])
	pune("eStreamServer", _faStreamServer())
	if "RT_HALIGN_LEFT" in g:
		pune("RT_HALIGN_BIDI", g["RT_HALIGN_LEFT"])

	eListbox = g.get("eListbox")
	if eListbox is not None:
		inainte = set(dir(eListbox))
		_listbox(eListbox)
		puse.extend("eListbox." + x for x in sorted(set(dir(eListbox)) - inainte))

	pNavigation = g.get("pNavigation")
	if pNavigation is not None:
		for nume, valoare in _FELURI_INREGISTRARE:
			if not hasattr(pNavigation, nume):
				setattr(pNavigation, nume, valoare)
				puse.append("pNavigation." + nume)

	numar = -1000
	for clasa, nume_ev in _EVENIMENTE.items():
		c = g.get(clasa)
		if c is None:
			continue
		for nume in nume_ev:
			numar -= 1
			if not hasattr(c, nume):
				setattr(c, nume, numar)
				puse.append(clasa + "." + nume)

	iPlayableServicePtr = g.get("iPlayableServicePtr")
	iServiceInformation = g.get("iServiceInformation")
	if iPlayableServicePtr is not None and iServiceInformation is not None and not hasattr(iPlayableServicePtr, "setQpipMode"):
		metoda = _faSetQpipMode(iServiceInformation)
		if metoda is not None:
			setattr(iPlayableServicePtr, "setQpipMode", metoda)
			puse.append("iPlayableServicePtr.setQpipMode")

	eDVBDB = g.get("eDVBDB")
	if eDVBDB is not None:
		for nume in ("setLoadUnlinkedUserbouquets", "saveIptvServicelist"):
			if not hasattr(eDVBDB, nume):
				setattr(eDVBDB, nume, lambda self, *a: None)
				puse.append("eDVBDB." + nume)
	return puse
