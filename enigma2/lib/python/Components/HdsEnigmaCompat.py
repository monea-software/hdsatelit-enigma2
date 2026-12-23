# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsEnigmaCompat.py: small functions that plugins of other images take from the enigma module
# (`from enigma import getBoxType`) and which our kernel does not have. They are made here in Python, with names, arguments, and
# return values as in those, and put into enigma at boot (mytest.py, before plugins). A name that already exists in enigma
# is not changed, except for the inventory's own empty stub. Do not discard: a mistake here leaves only the name unset.
#
#   getBoxType() model (BoxInfo "model"), as in other images getBoxBrand()
#   brand (BoxInfo "brand") checkInternetAccess(host,
#   timeout=3) 0 works; 1 name does
#                                not resolve; 2 connection not made; 3 interface not started; 4 no network interface
#                                (same codes as in other images). Waits at most timeout seconds for
#                                the name (on a separate thread) and the same for the connection at each
#   address. detectImageType(path) image type after first bytes: 0 PNG, 1 JPEG, 2 BMP, 3 GIF, 4 SVG, 5 WEBP,
#   -1 other getPeerStreamingBoxes() [(url, label)] from the backup tuner inventory, only from
#   memory setSpinnerOnOff(enabled) plugins stop the spinner while something else runs; for us the kernel holds the
#   spinner, so it does nothing getBsodCounter() 0: kernel ends process on fatal crash, no counter
#   accessible from Python getE2Rev() package version enigma2 of the image (from opkg), for plugin reports; "" when unknown
#   eGetEnigmaDebugLvl() 0: kernel does not expose a numeric log level
#
# completeazaTwisted(): old HTTP names for plugins and addresses received as text.
import os
import socket
import sys

_DIR_RETEA = "/sys/class/net"


class _ChannelZapAnulat(Exception):
	pass


class _ChannelZapProxy:
	"""All operations on the native object are executed on the main thread."""
	def __init__(self, obiect, apel):
		self._obiect = obiect
		self._apel = apel

	def __getattr__(self, nume):
		return self._apel(lambda: getattr(self._obiect, nume))

	def __call__(self, *args, **kwargs):
		def desface(v):
			if isinstance(v, _ChannelZapProxy):
				return v._obiect
			if isinstance(v, (list, tuple)):
				return type(v)(desface(x) for x in v)
			if isinstance(v, dict):
				return {k: desface(x) for k, x in v.items()}
			return v
		return self._apel(lambda: self._obiect(*desface(args), **desface(kwargs)))

	def __bool__(self):
		return self._apel(lambda: bool(self._obiect))

	def __eq__(self, other):
		return self._apel(lambda: self._obiect == (other._obiect if isinstance(other, _ChannelZapProxy) else other))


def _channelZapRezolva(functii, session, service, anulat, diagnostic=None):
	"""Only resolver code and text results; no descriptor or reporter."""
	url = None
	motiv = None
	mesaj_propriu = False
	for functie in functii:
		if anulat.is_set():
			break
		try:
			rez = functie(session=session, service=service)
			if url is None and isinstance(rez, tuple) and len(rez) == 2 and isinstance(rez[0], str) and rez[0]:
				url = rez[0]
			elif isinstance(rez, tuple) and len(rez) == 2 and rez[1]:
				from Components import HdsReleuVideo as V
				motiv = V.motivResolver(rez[1])
				mesaj_propriu = functie is V.zap
		except _ChannelZapAnulat:
			break
		except Exception:
			# Neither the message, nor the traceback, nor the result are public.
			print("[Navigation] plugin de zap: apel esuat")
	if not url and motiv and not anulat.is_set():
		if diagnostic is not None:
			diagnostic(motiv)
		if session is not None and not mesaj_propriu:
			try:
				from Screens.MessageBox import MessageBox
				session.open(MessageBox, motiv, type=MessageBox.TYPE_ERROR, timeout=20)
			except _ChannelZapAnulat:
				pass
			except Exception:
				print("[Navigation] mesajul resolverului nu a fost afisat")
	return url


class ChannelZapRunner:
	"""At most two threads and the last request pending.

	A plugin's network cannot be forcibly interrupted. Upon cancellation it can no longer
	touch native objects or start the player. After a short delay, the new request
	gets a separate thread. If both threads are blocked, the original reference
	is played: we do not accumulate threads and do not block channel switching.
	"""
	def __init__(self):
		import threading
		from twisted.internet import reactor
		self._threading = threading
		self._reactor = reactor
		self._principal = threading.get_ident()
		self._lock = threading.Lock()
		self._curent = self._asteapta = None
		self._fire = 0
		self._verificare = False
		self.motiv = ""

	@property
	def ocupat(self):
		with self._lock:
			return bool(self._fire)

	def anuleaza(self):
		self.motiv = ""
		with self._lock:
			if self._curent is not None:
				self._curent.set()
			self._asteapta = None

	def porneste(self, functii, session, service, continua):
		self.anuleaza()
		self.motiv = ""
		cerere = (self._threading.Event(), functii, session, service, continua)
		with self._lock:
			self._curent = cerere[0]
			self._asteapta = cerere
			porneste = not self._fire
			if porneste:
				self._fire += 1
			verifica = not porneste and not self._verificare
			if verifica:
				self._verificare = True
		if porneste:
			return self._pornesteFir()
		if verifica:
			# On main; key burst keeps only the last request.
			self._reactor.callLater(0.05, self._deblocheaza)
		return 0

	def _pornesteFir(self):
		try:
			fir = self._threading.Thread(target=self._lucreaza, name="HdsChannelZap", daemon=True)
			fir.start()
		except Exception:
			with self._lock:
				self._fire -= 1
				cerere, self._asteapta = self._asteapta, None
			print("[Navigation] resolverul de zap nu a pornit")
			if cerere is not None:
				return self._gata(cerere[0], cerere[4], None)
		return 0

	def _deblocheaza(self):
		with self._lock:
			self._verificare = False
			if self._asteapta is None:
				return
			if self._fire < 2:
				self._fire += 1
				cerere = None
			else:
				cerere, self._asteapta = self._asteapta, None
		if cerere is None:
			self._pornesteFir()
		else:
			print("[Navigation] resolverele vechi ocupa firele; redare directa")
			self._gata(cerere[0], cerere[4], None)

	def _lucreaza(self):
		while True:
			with self._lock:
				cerere = self._asteapta
				self._asteapta = None
				if cerere is None:
					self._fire -= 1
					return
			try:
				url = self._rezolva(cerere)
			except BaseException:
				print("[Navigation] resolverul de zap a esuat")
				url = None
			self._reactor.callFromThread(self._gata, cerere[0], cerere[4], url)

	def _rezolva(self, cerere):
		# Separate frame: kept proxies do not pass to the next generation.
		from twisted.internet.threads import blockingCallFromThread
		anulat, functii, session, service, continua = cerere

		def apel(f):
			def principal():
				if anulat.is_set():
					raise _ChannelZapAnulat()
				return impacheteaza(f())
			if self._threading.get_ident() == self._principal:
				return principal()
			return blockingCallFromThread(self._reactor, principal)

		def impacheteaza(v):
			if v is None or type(v) in (bool, int, float, str, bytes):
				return v
			if type(v) in (tuple, list):
				return type(v)(impacheteaza(x) for x in v)
			return _ChannelZapProxy(v, apel)

		def diagnostic(text):
			def pastreaza():
				if not anulat.is_set():
					self.motiv = text
			self._reactor.callFromThread(pastreaza)
		return _channelZapRezolva(functii, impacheteaza(session), impacheteaza(service), anulat, diagnostic)

	def _gata(self, anulat, continua, url):
		if not anulat.is_set():
			return continua(url)


def getBoxType():
	from Components.SystemInfo import BoxInfo
	return BoxInfo.getItem("model") or ""


def getBoxBrand():
	from Components.SystemInfo import BoxInfo
	return BoxInfo.getItem("brand") or ""


def _stareLegatura(dosar=_DIR_RETEA):
	"""0 an interface (other than lo) is started; 3 are interfaces, but none started; 4 no interface"""
	try:
		nume = [n for n in os.listdir(dosar) if n != "lo"]
	except OSError:
		return 4
	if not nume:
		return 4
	for n in nume:
		try:
			with open(os.path.join(dosar, n, "operstate")) as f:
				stare = f.read().strip()
		except OSError:
			continue
		# "unknown": interfaces without status (ppp, tun) that are working
		if stare in ("up", "unknown"):
			return 0
	return 3


def _gazdaSiPort(host):
	text = str(host or "").strip()
	port = None
	if "://" in text:
		schema, text = text.split("://", 1)
		port = {"https": 443, "http": 80, "ftp": 21}.get(schema.lower())
	text = text.split("/", 1)[0].split("@")[-1]
	if text.startswith("["):
		gazda, _, rest = text[1:].partition("]")
		if rest.startswith(":") and rest[1:].isdigit():
			port = int(rest[1:])
	elif text.count(":") == 1:
		gazda, p = text.split(":")
		if p.isdigit():
			port = int(p)
	else:
		gazda = text
	return gazda, port or 80


def _rezolva(gazda, port, timeout, getaddrinfo=None):
	"""host addresses or error code (1 name does not resolve or does not respond within timeout seconds, 2 other error). getaddrinfo has no timeout:
	runs on a separate thread, and the calling thread waits at most timeout seconds."""
	import threading
	getaddrinfo = getaddrinfo or socket.getaddrinfo
	rez = {}

	def lucru():
		try:
			rez["adrese"] = getaddrinfo(gazda, port, 0, socket.SOCK_STREAM)
		except (socket.gaierror, UnicodeError):
			rez["cod"] = 1
		except OSError:
			rez["cod"] = 2
	fir = threading.Thread(target=lucru, name="checkInternetAccess")
	fir.daemon = True
	fir.start()
	fir.join(max(0.1, float(timeout or 0)))
	if "adrese" in rez:
		return rez["adrese"]
	return rez.get("cod", 1)


def checkInternetAccess(host, timeout=3):
	legatura = _stareLegatura()
	if legatura:
		return legatura
	gazda, port = _gazdaSiPort(host)
	if not gazda:
		return 1
	adrese = _rezolva(gazda, port, timeout)
	if isinstance(adrese, int):
		return adrese
	for familie, fel, proto, _nume, adresa in adrese:
		s = None
		try:
			s = socket.socket(familie, fel, proto)
			s.settimeout(timeout)
			s.connect(adresa)
			return 0
		except OSError:
			continue
		finally:
			if s is not None:
				s.close()
	return 2


def detectImageType(cale):
	try:
		with open(cale, "rb") as f:
			b = f.read(12)
	except (OSError, TypeError):
		return -1
	if len(b) <= 4:
		return -1
	if b[1:4] == b"PNG":
		return 0
	if (len(b) > 9 and b[6:10] == b"JFIF") or b[:3] == b"\xff\xd8\xff":
		return 1
	if b[:2] == b"BM":
		return 2
	if b[:3] == b"GIF":
		return 3
	if b[:1] == b"<" and b[1:4].lower() == b"svg":
		return 4
	if len(b) > 11 and b[:4] == b"RIFF" and b[8:12] == b"WEBP":
		return 5
	return -1


def getPeerStreamingBoxes():
	"""Same receivers as in tuner selection; does not import or start discovery."""
	rezerva = sys.modules.get("Components.HdsTunerRezerva")
	cautari = getattr(rezerva, "_CAUTARE", ())
	if not cautari:
		return []
	st = cautari[0].rezultat()
	return [(r["url"], rezerva.eticheta(r)) for r in st["receptoare"]]


def setPreferredTuner(index):
	"""Slot preference in memory, without saving settings.

	Caller restores previous preference in finally. A negative index chooses
	automatic allocation. Existing native names remain unchanged.
	"""
	from enigma import eDVBResourceManager
	eDVBResourceManager.getInstance().setPreferredTuner(index)


def setSpinnerOnOff(pornit):
	return None


def getBsodCounter():
	# bsod_active from C++ is a re-entry protection, and protected errors are not interface crashes.
	# There is no session BSOD counter exposed here; logs may be from older sessions.
	return 0


def getE2Rev():
	try:
		with open("/var/lib/opkg/info/enigma2-hdsatelit.control", encoding="utf-8", errors="replace") as f:
			for rand in f:
				if rand.startswith("Version:"):
					return rand.split(":", 1)[1].strip()
	except OSError:
		pass
	return ""


def eGetEnigmaDebugLvl():
	# Web interface reads it as information only. No readable level in the kernel.
	return 0


def loadSVG(filename, width=0, height=0, cached=True):
	from Tools.HdsSvg import loadSVG as incarca
	return incarca(filename, width, height, cached)


class eTuxtxtApp:
	@staticmethod
	def getInstance():
		from Components.HdsTuxtxtApp import instanta
		return instanta()


NUME = ("eTuxtxtApp", "loadSVG", "getBoxType", "getBoxBrand", "checkInternetAccess", "detectImageType", "getPeerStreamingBoxes", "setSpinnerOnOff", "getBsodCounter",
	"getE2Rev", "eGetEnigmaDebugLvl", "setPreferredTuner")


# ------------------------------------------------------------------ twisted: address as text
# Plugins written for Python 2 and migrated to Python 3 often provide the address as text: getPage("http://..."), downloadPage("http://...", path),
# resource.putChild("name", ...). Twisted requires bytes and crashes with TypeError. Here, text is converted to bytes (UTF-8) before the call;
# bytes proceed as before. It is set once (_textBytes per function).

def _octeti(x):
	return x.encode("utf-8") if isinstance(x, str) else x


def _primulOcteti(f):
	def apel(url, *a, **k):
		return f(_octeti(url), *a, **k)
	apel._textOcteti = True
	apel.__name__ = getattr(f, "__name__", "apel")
	apel.__doc__ = getattr(f, "__doc__", None)
	return apel


class _DupaImport(object):
	"""PRF0312A (03.12.2026): a function called once, right after a specific module is loaded (by anyone), without loading
	it itself. A finder placed first in sys.meta_path finds the specification through the others and wraps the loader."""

	def __init__(self, nume, functie):
		self.nume = nume
		self.functie = functie
		self.facut = False

	def find_spec(self, fullname, path=None, target=None):
		if fullname != self.nume or self.facut:
			return None
		spec = None
		for cautator in sys.meta_path:
			if cautator is self or not hasattr(cautator, "find_spec"):
				continue
			spec = cautator.find_spec(fullname, path, target)
			if spec is not None:
				break
		if spec is None or spec.loader is None or not hasattr(spec.loader, "exec_module"):
			return spec
		spec.loader = _IncarcatorDupa(spec.loader, self)
		return spec

	def chemat(self, modul):
		if self.facut:
			return
		self.facut = True
		try:
			sys.meta_path.remove(self)
		except ValueError:
			pass
		try:
			self.functie(modul)
		except Exception as e:
			print("[HdsEnigmaCompat] dupa importul %s: %r" % (self.nume, e))


class _IncarcatorDupa(object):
	def __init__(self, incarcator, dupa):
		self._incarcator = incarcator
		self._dupa = dupa

	def create_module(self, spec):
		return self._incarcator.create_module(spec)

	def exec_module(self, modul):
		self._incarcator.exec_module(modul)
		self._dupa.chemat(modul)

	def __getattr__(self, nume):
		return getattr(self._incarcator, nume)


def dupaImport(nume, functie):
	"""function(module) now, if the module is already loaded, otherwise right after its first import. -> True if it remained pending."""
	modul = sys.modules.get(nume)
	if modul is not None:
		functie(modul)
		return False
	sys.meta_path.insert(0, _DupaImport(nume, functie))
	return True


def _completeazaClient(client):
	"""getPage/downloadPage with text address and setURL, on already loaded twisted.web.client."""
	schimbate = []
	from Components import HdsTwistedCompat
	schimbate.extend(HdsTwistedCompat.completeaza())
	for nume in ("getPage", "downloadPage"):
		f = getattr(client, nume, None)
		if f is not None and not getattr(f, "_textOcteti", False):
			setattr(client, nume, _primulOcteti(f))
			schimbate.append(nume)
	fabrica = getattr(client, "HTTPClientFactory", None)
	pune_adresa = getattr(fabrica, "setURL", None)
	if pune_adresa is not None and not getattr(pune_adresa, "_textOcteti", False):
		def setURL(self, url):
			return pune_adresa(self, _octeti(url))
		setURL._textOcteti = True
		fabrica.setURL = setURL
		schimbate.append("HTTPClientFactory.setURL")
	return schimbate


def completeazaTwisted(lenes=True):
	"""Completes the old HTTP API for plugins. Returns changed names.

	PRF0312A (03.12.2026): in the image only this code imports twisted.web.client at startup (and with it the TLS
	chain); on ZGEMMA H8.2H Plus the Twisted startup step took 4.7 s. Now client completion is done right after the
	first import of twisted.web.client (by a plugin or by us), with the same result for the plugin; lazy=False = as before."""
	schimbate = []
	if lenes:
		# already loaded by someone: in sys.modules or as an attribute of the twisted.web package
		client = sys.modules.get("twisted.web.client") or getattr(sys.modules.get("twisted.web"), "client", None)
		try:
			if client is not None:
				schimbate.extend(_completeazaClient(client))
			else:
				dupaImport("twisted.web.client", _completeazaClient)
		except Exception as e:
			print("[HdsEnigmaCompat] twisted.web.client la import: %r" % (e,))
			lenes = client is not None
	if not lenes:
		try:
			from twisted.web import client
			schimbate.extend(_completeazaClient(client))
		except Exception as e:
			print("[HdsEnigmaCompat] twisted.web.client: %r" % (e,))
	try:
		from twisted.web import resource
		f = resource.Resource.putChild
		if not getattr(f, "_textOcteti", False):
			def putChild(self, path, child):
				return f(self, _octeti(path), child)
			putChild._textOcteti = True
			resource.Resource.putChild = putChild
			schimbate.append("putChild")
	except Exception as e:
		print("[HdsEnigmaCompat] twisted.web.resource: %r" % (e,))
	try:
		schimbate.extend(ceasJurnalHttpLaCerere())
	except Exception as e:
		print("[HdsEnigmaCompat] twisted.web.http: %r" % (e,))
	return schimbate


def ceasJurnalHttpLaCerere(http=None):
	"""PRF0212A (02.12.2026): twisted HTTP server access log time is done on demand, not via a self-restarting
	callLater(1). On ZGEMMA H8.2H Plus, at idle, the three web interface servers woke the main thread 3 times per
	second (HTTPFactory._updateLogDateTime, plus twisted's callLater queue), although twisted 26 writes the
	access log only with logPath (here never). log() sets the time on the spot, before the line, so an access
	log requested by a plugin has the same time (and exact, not up to a second behind). Returns changed names."""
	if http is None:
		from twisted.web import http
	fabrica = getattr(http, "HTTPFactory", None)
	data = getattr(http, "datetimeToLogString", None)
	vechi = getattr(fabrica, "_updateLogDateTime", None)
	jurnal = getattr(fabrica, "log", None)
	if fabrica is None or data is None or vechi is None or jurnal is None or getattr(vechi, "_laCerere", False):
		return []

	def _updateLogDateTime(self):
		self._logDateTime = data(self.reactor.seconds())

	def log(self, request):
		self._logDateTime = data(self.reactor.seconds())
		return jurnal(self, request)
	_updateLogDateTime._laCerere = True
	log._laCerere = True
	fabrica._updateLogDateTime = _updateLogDateTime
	fabrica.log = log
	return ["HTTPFactory.ceasJurnal"]


# constants on enigma classes requested by plugins (class, name, value): evGstRecordEnded = end of a recording made via GStreamer,
# evRecordAborted = a recording stopped by another image; the image never sends them, so the values are after the class's last
# event (evNewEventInfo = 9 in lib/service/iservice.h), so as not to be confused with a real one.
# eServiceReference.idServiceMP3 = 4097 (eServiceFactoryMP3::id = 0x1001 in lib/service/servicemp3.h) and noFlags = 0:
# FileCommander starts movies with eServiceReference(eServiceReference.idServiceMP3, eServiceReference.noFlags, path)
CONSTANTE = (("iRecordableService", "evGstRecordEnded", 100), ("iRecordableService", "evRecordAborted", 101),
	("eServiceReference", "idServiceMP3", 0x1001), ("eServiceReference", "noFlags", 0))

# Scaling with proportions already exists in the C++ list (lib/gui/elistboxcontent.h and .cpp). The
# alias is set only when the kernel exposes the name that performs the operation, without a fallback value.
ALIASURI = (("SCALE_ASPECT", "BT_KEEP_ASPECT_RATIO"),)


# ------------------------------------------------------------------ requestTsidOnid without argument (API1, 0.8.0) For
# us, the channel receives the function with the request: rawchannel.requestTsidOnid(function). In other images, the request is without an argument
# and the response comes on the channel signal receivedTsidOnid (connect / get().append), with (tsid, onid). TerrestrialScan crashed with
# "iDVBChannelPtr_requestTsidOnid expected 2 arguments, got 1" (4-6 receivers). Here, the request without an argument passes the signal as a
# function; the request with a function works as before.

class _Legatura(object):
	def __init__(self, semnal, fnc):
		self._semnal, self._fnc = semnal, fnc

	def disconnect(self):
		if self._fnc in self._semnal:
			self._semnal.remove(self._fnc)


class SemnalTsidOnid(list):
	"""receivedTsidOnid signal: a list of functions called with (tsid, onid)."""

	def get(self):
		return self

	def connect(self, fnc):
		self.append(fnc)
		return _Legatura(self, fnc)

	def __call__(self, tsid, onid):
		for fnc in list(self):
			fnc(tsid, onid)


_SEMNALE = {}


def _semnalTsidOnid(canal):
	try:
		s = canal.__dict__.get("_hdsSemnalTsidOnid")
		if s is None:
			s = SemnalTsidOnid()
			canal.__dict__["_hdsSemnalTsidOnid"] = s
		return s
	except (AttributeError, TypeError):
		return _SEMNALE.setdefault(id(canal), SemnalTsidOnid())


def completeazaTsidOnid(enigma):
	"""Returns True when it has set the form without argument on iDVBChannelPtr."""
	clasa = getattr(enigma, "iDVBChannelPtr", None)
	vechi = getattr(clasa, "requestTsidOnid", None)
	if vechi is None or getattr(vechi, "_hdsFaraArgument", False):
		return False

	def requestTsidOnid(self, callback=None):
		if callback is None:
			return vechi(self, _semnalTsidOnid(self))
		return vechi(self, callback)
	requestTsidOnid._hdsFaraArgument = True
	clasa.requestTsidOnid = requestTsidOnid
	if not hasattr(clasa, "receivedTsidOnid"):
		clasa.receivedTsidOnid = property(_semnalTsidOnid)
	return True


# ------------------------------------------------------------------ iTimeshiftService.isTimeshiftEnabled (API1, 0.8.0)
# IPAudio (plugin.py:262 ts.isTimeshiftEnabled()) and Obsidian subtitles (live.py:973) ask the current channel's pause interface if
# the pause has started (buffer is writing), not just if it is playing from it (isTimeshiftActive). Our kernel doesn't have the
# name; the state is held by the channel bar (InfoBarTimeshift.timeshift_enabled), for the on-screen channel, the only one plugins
# query. Without the bar (before it starts): how much is playing from the buffer.

def _timeshiftPornit(self):
	try:
		from Screens.InfoBar import InfoBar
		bara = InfoBar.instance
	except Exception:
		bara = None
	if bara is not None and hasattr(bara, "timeshift_enabled"):
		return bool(bara.timeshift_enabled)
	try:
		return bool(self.isTimeshiftActive())
	except Exception:
		return False


def completeazaTimeshift(enigma):
	clasa = getattr(enigma, "iTimeshiftServicePtr", None)
	if clasa is None or hasattr(clasa, "isTimeshiftEnabled"):
		return False
	clasa.isTimeshiftEnabled = _timeshiftPornit
	return True


def _firViu(self):
	return self.is_alive()


def completeazaFire():
	"""Historical name, with the same real thread status; without plugin modification."""
	import threading
	if not hasattr(threading.Thread, "isAlive"):
		threading.Thread.isAlive = _firViu
		return ["threading.Thread.isAlive"]
	return []


def completeaza(enigma=None):
	"""Sets missing names, constants, and aliases. Returns the list of those set."""
	from Tools.HdsUrlOpener import instaleaza
	instaleaza()
	from Tools.HdsLocaleCompat import instaleaza as cataloage
	cataloage()
	puse = completeazaFire()
	try:
		if enigma is None:
			import enigma
		for nume in NUME:
			vechi = getattr(enigma, nume, None)
			# The startup layer itself may already have the empty response, before mytest.
			stub_receptoare = (nume == "getPeerStreamingBoxes"
				and getattr(vechi, "__module__", None) == "HdsEnigmaCompat"
				and getattr(vechi, "__qualname__", None) == "aplica.<locals>.<lambda>")
			if not hasattr(enigma, nume) or stub_receptoare:
				setattr(enigma, nume, globals()[nume])
				puse.append(nume)
		for nume, original in ALIASURI:
			if not hasattr(enigma, nume) and hasattr(enigma, original):
				setattr(enigma, nume, getattr(enigma, original))
				puse.append(nume)
		# Masks are implemented by the native widget; plugins also import them from the module.
		widget = getattr(enigma, "eWidget", None)
		for nume in ("RADIUS_ALL", "RADIUS_TOP_LEFT", "RADIUS_TOP_RIGHT", "RADIUS_TOP",
			"RADIUS_BOTTOM_LEFT", "RADIUS_BOTTOM_RIGHT", "RADIUS_BOTTOM", "RADIUS_LEFT", "RADIUS_RIGHT"):
			if not hasattr(enigma, nume) and widget is not None and hasattr(widget, nume):
				setattr(enigma, nume, getattr(widget, nume))
				puse.append(nume)
		for clasa, nume, valoare in CONSTANTE:
			c = getattr(enigma, clasa, None)
			if c is not None and not hasattr(c, nume):
				setattr(c, nume, valoare)
				puse.append("%s.%s" % (clasa, nume))
		if completeazaTsidOnid(enigma):
			puse.append("iDVBChannelPtr.requestTsidOnid()")
		if completeazaTimeshift(enigma):
			puse.append("iTimeshiftServicePtr.isTimeshiftEnabled")
	except Exception as e:
		print("[HdsEnigmaCompat] %r" % (e,))
	return puse
