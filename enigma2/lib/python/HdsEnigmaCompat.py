# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Stratul de compatibilitate al modulului enigma pentru pluginurile scrise pentru interfata comuna enigma2.

Se cheama o singura data, din coada lui enigma.py (o pune acolo enigma_py_patcher.py la constructie):
aplica(globals() ale modulului enigma). Reguli:
- pune numai nume care LIPSESC; nimic din ce exporta deja C++-ul nu se inlocuieste;
- pune numai ce spune adevarul pe receptorul nostru. Numele pe care pluginurile le cauta ca sa afle daca imaginea
  stie ceva (loadSVG = desen SVG, setAnimation_* = animatiile ferestrelor) NU se pun: un plugin le-ar crede si s-ar
  strica (YouTube ar cere temele SVG);
- nu importa enigma (enigma.py e inca la jumatate cand se cheama); primeste globals() ale lui.
Ce pune (de ce, cine il cere):
- eAVControl (getInstance; getResolutionX/Y, getAspect, getFrameRate, getProgressive, getVideoMode din /proc, restul
  trimis lui eAVSwitch): pluginurile IPTV (XKlass, XStreamity) si altele il cer cand nu gasesc eAVSwitch;
- getE2Rev (versiunea), getPeerStreamingBoxes (lista goala: nu cautam alte receptoare in retea): interfata web straina, Partnerbox
  le importa la pornire si fara ele nu pornesc deloc;
- eListbox.goTop/goBottom/goLineUp/goLineDown/goPageUp/goPageDown/goLeft/goRight/goPageLeft/goPageRight/goFirst/goLast,
  numele noi ale directiilor (moveBottom, movePageUp...) si getCurrentPage: listele pluginurilor noi;
- pNavigation.isRealRecording... (felurile inregistrarilor, ca numere), evenimentele iPlayableService /
  iRecordableService pe care receptorul nostru nu le trimite (numere care nu se intalnesc niciodata: pluginul care le
  asculta nu mai cade la deschidere, iar evenimentul nu vine, ca pana acum);
- eDVBDB.setLoadUnlinkedUserbouquets si saveIptvServicelist (fara efect: listele noastre nu au aceste parti);
- RT_HALIGN_BIDI (= alinierea implicita);
- eStreamServer (0.7.8: getInstance; getConnectedClients, stopStreamClient, stopStream): serverul de flux de pe portul
  8001 al imaginii e scris in Python (Hds/DabT2/server8001.py), nu in C++, deci numele lipsea. Il cer temele straine
  (convertorul ClientsStreaming, pictograma "stream" din addon-ul ServiceInfoBar), pluginurile si cateva module ale
  noastre. Lista are numai clientii din retea: releele receptorului (Stream Relay pentru televizor, DAB+, DVB-T2) sunt
  felul in care televizorul reda acele canale, nu clienti (OE-Alliance le numara si pe ele, de pe 127.0.0.1). La coada,
  telefoanele cu un canal transcodat pe 8002 (Vu+ cu codor), cu semnul 1 al codorului, ca la OE-Alliance.
- iPlayableServicePtr.setQpipMode(value, audio) (05.12.2026, QPP0512A): pluginurile de sunet extern peste canalul de
  satelit (Alkuds/IPAudioPlus, IPAudio) elibereaza sunetul serviciului redat cu setQpipMode(False, False) si il iau inapoi
  cu setQpipMode(False, True); fara metoda refuzau sunetul extern („This image could not release satellite audio”).
  La serviciul DVB merge prin getInfoObject(sHdsServiceAudioOff / sHdsServiceAudioOn) (lib/service/servicedvb.cpp,
  hdsCedeazaSunetul): decodorul placii fara PID de sunet, audio0 inchis, imaginea si timeshift-ul raman. value (modul
  QPiP al altor receptoare) nu schimba nimic aici; la celelalte servicii (filme, IPTV) nu face nimic, ca acolo.
"""

_PROC_VMPEG = "/proc/stb/vmpeg/0/"
_SERVER_FLUX = "Hds.DabT2.server8001"

# RSF1512A (15.12.2026, rapoartele SF8008 "zap lent" si "tasta peste N s"): temele straine (AglareBase.getVideoData, cate
# un ConditionalShowHide pe fiecare pictograma HDR/4K/HD/SD/1080/720/progresiv) cer eAVControl de zeci de ori la acelasi
# eveniment al serviciului (evEnd si evStart chiar in zap, evUpdatedInfo, evVideoSizeChanged), iar fiecare cerere citea
# din nou cinci fisiere /proc/stb/vmpeg/0/* pe firul interfetei (pe HiSilicon, in timpul schimbarii decodorului, citirea
# asteapta driverul). Din rapoarte: zapDown 1,9 s si 4,8 s pe SF8008 cu Aglare, "firul principal ocupat" in _citeste pe 9
# modele (sf8008, novaler4kpro, gbquad4kpro...). Acum un fisier se citeste cel mult o data intr-o trimitere de eveniment
# (Navigation.hdsNumarEveniment) si cel mult o data la VALABIL_S secunde: cererile de la acelasi eveniment primesc aceeasi
# valoare (decodorul nu se schimba in mijlocul trimiterii), evenimentul urmator (inclusiv cel video) citeste din nou.
# OE-Alliance (lib/driver/avcontrol.cpp) citeste fisierul la fiecare apel; noi il citim o data pe eveniment.
VALABIL_S = 0.5
_cititeVideo = {}
try:
	from time import monotonic as _ceas
except ImportError:  # Python 2: numai probele vechi
	from time import time as _ceas


def _citeste(cale):
	try:
		with open(cale) as f:
			return f.read().strip()
	except (IOError, OSError):
		return None


def _numarEveniment():
	"""Numarul trimiterii de eveniment curente a serviciului (Navigation._dispatch il creste), sau None inainte de
	navigatie. Fara import: modulul NavigationInstance e deja incarcat cand temele cer imaginea."""
	import sys
	m = sys.modules.get("NavigationInstance")
	nav = getattr(m, "instance", None) if m is not None else None
	return getattr(nav, "hdsNumarEveniment", None)


def _citesteVideo(cale):
	"""_citeste pentru fisierele decodorului cerute de eAVControl: o citire pe trimitere de eveniment si pe VALABIL_S."""
	acum = _ceas()
	numar = _numarEveniment()
	tinut = _cititeVideo.get(cale)
	if tinut is not None and tinut[1] == numar and 0 <= acum - tinut[0] < VALABIL_S:
		return tinut[2]
	text = _citeste(cale)
	_cititeVideo[cale] = (acum, numar, text)
	return text


def _int(cale, baza, implicit, citeste=None):
	text = (citeste or _citeste)(cale)
	if not text:
		return implicit
	try:
		return int(text, baza)
	except ValueError:
		return implicit


def _faAVControl(g):
	eAVSwitch = g.get("eAVSwitch")

	class eAVControl(object):
		"""Ce citesc pluginurile despre imaginea de acum, din /proc ca decodorul; restul merge la eAVSwitch."""
		_instanta = None

		@classmethod
		def getInstance(cls):
			if cls._instanta is None:
				cls._instanta = cls()
			return cls._instanta

		def getResolutionX(self, defaultVal=0, flags=0):
			return _int(_PROC_VMPEG + "xres", 16, defaultVal, _citesteVideo)

		def getResolutionY(self, defaultVal=0, flags=0):
			return _int(_PROC_VMPEG + "yres", 16, defaultVal, _citesteVideo)

		def getAspect(self, defaultVal=0, flags=0):
			return _int(_PROC_VMPEG + "aspect", 16, defaultVal, _citesteVideo)

		def getFrameRate(self, defaultVal=50000, flags=0):
			return _int(_PROC_VMPEG + "framerate", 10, defaultVal, _citesteVideo)

		def getProgressive(self, flags=0):
			return bool(_int(_PROC_VMPEG + "progressive", 16, 0, _citesteVideo))

		def getVideoMode(self, defaultVal="", flags=0):
			# modul iesirii il scrie chiar imaginea (rezolutia automata): citit pe loc, ca inainte
			return _citeste("/proc/stb/video/videomode") or defaultVal

		def __getattr__(self, nume):
			if nume.startswith("_") or eAVSwitch is None:
				raise AttributeError(nume)
			return getattr(eAVSwitch.getInstance(), nume)

	return eAVControl


def _serverFlux():
	"""Modulul serverului de flux, numai daca l-a incarcat deja imaginea (fara import: enigma.py e inca la jumatate cand
	se pune stratul, iar un plugin care cheama mai devreme primeste lista goala, ca la un server fara clienti)."""
	import sys
	return sys.modules.get(_SERVER_FLUX)


_PROC_TCP = ("/proc/net/tcp", "/proc/net/tcp6")
_PORT_TRANSCODARE = 8002
_TRANSCODARE = "Plugins.Extensions.HdsWebControl.flux_transcodare_web"


def _adresaHex(text):
	"""Adresa din /proc/net/tcp (cuvinte de 32 de biti in ordinea masinii, little-endian pe receptoare) ca text."""
	import socket
	b = bytes.fromhex(text)
	b = b"".join(b[i:i + 4][::-1] for i in range(0, len(b), 4))
	if len(b) == 16 and b[:12] == b"\0" * 10 + b"\xff\xff":
		b = b[12:]
	return socket.inet_ntop(socket.AF_INET if len(b) == 4 else socket.AF_INET6, b)


def _clientiTranscodare():
	"""[(adresa, referinta, 1)] pentru telefoanele care primesc un canal transcodat pe 8002 (transtreamproxy, Vu+ cu
	codor; legaturile stabilite din /proc/net/tcp si tcp6, fara cele de pe receptor). Referinta e a sesiunii de
	transcodare (HdsWebControl/flux_transcodare_web.py) cand e una singura, altfel goala. 1 = cu codorul, ca la OE-Alliance.
	Ca acestea sa se numere ca inainte in HdsCommon.stream_clients (care le citea din /proc cat lipsea eStreamServer)."""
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
		"""Ca eStreamServer din OE-Alliance, peste serverul Python de pe 8001 (Hds/DabT2/server8001.py). Se cheama din
		firul enigma2, ca acolo."""
		_instanta = None

		@classmethod
		def getInstance(cls):
			if cls._instanta is None:
				cls._instanta = cls()
			return cls._instanta

		def getConnectedClients(self):
			"""[(adresa, referinta, 0)] pentru fiecare client din retea al serverului 8001 (0 = fara transcodare), apoi
			[(adresa, referinta, 1)] pentru telefoanele cu canal transcodat pe 8002."""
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
			"""Opreste primul client (ca la OE-Alliance), nu pe toti."""
			m = _serverFlux()
			try:
				if m is not None:
					m.opreste_clientul()
			except Exception:
				pass

	return eStreamServer


def _listbox(eListbox):
	"""Numele noi ale directiilor, puse pe cele pe care le avem (lista noastra e verticala: stanga/dreapta = cate un rand)."""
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
	"""setQpipMode(value, audio=True) pentru iPlayableServicePtr; None cand nucleul n-are comenzile (nu se pune)."""
	oprit = getattr(iServiceInformation, "sHdsServiceAudioOff", None)
	pornit = getattr(iServiceInformation, "sHdsServiceAudioOn", None)
	if oprit is None or pornit is None:
		return None

	def setQpipMode(self, value=False, audio=True):
		"""Sunetul serviciului redat: audio=False il da altui program (decodorul placii fara PID de sunet, imaginea ramane),
		audio=True il ia inapoi, pe pista de dinainte. value nu schimba nimic. Intoarce None, ca in interfata comuna."""
		info = self.info()
		if info is not None:
			info.getInfoObject(pornit if audio else oprit)

	return setQpipMode


# felurile inregistrarilor, cu aceleasi numere ca in interfata comuna (biti)
_FELURI_INREGISTRARE = (
	("isRealRecording", 0x01), ("isStreaming", 0x02), ("isPseudoRecording", 0x04), ("isUnknownRecording", 0x08),
	("isFromTimer", 0x10), ("isFromInstantRecording", 0x20), ("isFromEPGrefresh", 0x40),
	("isFromSpecialJumpFastZap", 0x80), ("isAnyRecording", 0xFF),
)

# evenimentele pe care receptorul nostru nu le trimite; primesc numere negative, care nu vin niciodata
_EVENIMENTE = {
	# evNewProgramInfo: din 0.7.5 in nucleu (lib/service/iservice.h); ramane aici pentru nucleele mai vechi
	"iPlayableService": ("evNewProgramInfo", "evGstreamerPlayStarted", "evFccFailed", "evUpdateTags", "evUpdateIDv3Cover",
		"evGstreamerStart", "evResumed", "evStreamError", "evTimeshiftError"),
	"iRecordableService": ("evTuneStart", "evPvrTuneStart", "evRecordAborted", "evGstRecordEnded", "evPvrEof",
		"errNoCiConnected", "errNoProgramInfo"),
}


def aplica(g):
	"""Pune in g (globals() ale lui enigma) numele care lipsesc. Intoarce lista numelor puse (pentru jurnal si probe)."""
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
