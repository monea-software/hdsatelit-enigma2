# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsDvbIDate: what DVB-I found at the last reload, in a small file, read by the channel list, info
# bar, internet fallback, and web page, without reading large lists (up to 4 MB) on the enigma2 thread.
#
#   CALE_STARE written by the DVB-I plugin (Plugins/SystemPlugins/HdsDvbI/plugin.py) after each reload: {"time",
#                   "lists": [{"address", "name", "ok", "tv", "radio", "regions": [...], "long"}], "channels":
#                    [{"id", "name", "url", "type", "lcn", "nr", "list", "sat"}], "links":
#                    {satellite key: {"name", "url", "id"}}} "sat" is the
#                   binding key (SID:TSID:ONID:NS, Components/HdsDvbILegare.key) when the channel is also on
#                   satellite; "nr" is the position in the DVB-I bouquet (number seen in the list, in
#                   LCN order). EPG2 (0.7.7): channels that failed the home test remain here with "hidden" (status)
#                   and "nr" None (not in bouquet); "removed": {"clip": n, "test": n} = addresses from lists that are
#                   not channels (clips, test images), which do not enter the bouquet or here.
#   CALE_INCERCARI written by the home stream test (Components/HdsDvbIIncercare): {url: [status, code, time, type]}
#                   (DRM1, 0.8.0: type = FEL_INCERCARE; previous images wrote only [status, code, time]). By
#                   address, not by id: a reload does not lose what was found.
#
# On the interface, readers use the snapshot prepared in the background. Workers and write transactions read synchronously
# after the file mark. The module does not import enigma2: publishing is injected by the plugin.
from __future__ import absolute_import, unicode_literals

import json
import copy
import errno
import os
import re
import tempfile
import threading
import time

try:
	from Tools import HdsFlashRar
except ImportError:  # on PC, in tests that load only this module: written directly
	HdsFlashRar = None


def _vie(cale):
	"""The newest copy of the file: in RAM while its flash copy waits (Tools/HdsFlashRar.py)."""
	return cale if HdsFlashRar is None else HdsFlashRar.cale_vie(cale)


def N_(text):
	"""Marker for xgettext (--keyword=N_), no effect: text is translated upon use."""
	return text


# Text in the TV bar instead of signal (Components/Converter/HdsInfo.py ViaInternetText; that folder is not read
# by xgettext, so the text stays here).
T_PRIN_INTERNET = N_("prin internet")

CALE_STARE = "/etc/enigma2/hdsdvbi-stare.json"
CALE_INCERCARI = "/etc/enigma2/hdsdvbi-incercari.json"
# All countries can gather thousands of radio and TV stations. The old
# ceiling eliminates results even from the just-verified batch (e.g., 2900 channels).
# Lists from multiple countries must keep their diagnostics after verification.
MAX_INCERCARI = 20000

_CACHE = {}
_SCRIERE = threading.RLock()
_FARA_ORA = re.compile(b'"ora": [0-9.]+')      # when the lists were read: alone it does not deserve a write on flash
_fotografii = None
_vederi = {}


def _nu_modifica(*args, **kwargs):
	raise TypeError("fotografie DVB-I doar pentru citire")


class _DictionarCitire(dict):
	__setitem__ = __delitem__ = clear = pop = popitem = setdefault = update = __ior__ = _nu_modifica

	def __deepcopy__(self, memo):
		return copy.deepcopy(dict(self), memo)


class _ListaCitire(list):
	__setitem__ = __delitem__ = append = extend = insert = pop = remove = clear = sort = reverse = __iadd__ = __imul__ = _nu_modifica

	def __deepcopy__(self, memo):
		return copy.deepcopy(list(self), memo)


def _ingheata(date):
	if isinstance(date, (_DictionarCitire, _ListaCitire)):
		return date
	if isinstance(date, dict):
		return _DictionarCitire((k, _ingheata(v)) for k, v in date.items())
	if isinstance(date, list):
		return _ListaCitire(_ingheata(v) for v in date)
	return date


_GOL_LISTA = _ListaCitire()
_GOL_DICT = _DictionarCitire()


def _vedere(cale):
	if _peInterfata() and cale in _fotografii.cai:
		return _fotografii.date.get(cale, _GOL_DICT)
	with _SCRIERE:
		date = _dateCititor(cale)
		veche = _vederi.get(cale)
		if veche is None or veche[0] is not date:
			veche = (date, _ingheata(date))
			_vederi[cale] = veche
		return veche[1]


def _semn(cale):
	try:
		st = os.stat(_vie(cale))
		return (st.st_mtime_ns, st.st_size, st.st_ino)
	except OSError as eroare:
		if eroare.errno in (errno.ENOENT, errno.ENOTDIR):
			return None
		raise


class _Fotografii(object):
	"""A single disk reader; only the main one publishes the complete snapshot."""
	def __init__(self, publica, schimbat):
		self.publica, self.schimbat = publica, schimbat
		self.cai = (CALE_STARE, CALE_INCERCARI)
		self.lacat = threading.Lock()
		self.trezire = threading.Event()
		self.activ = True
		self.ruleaza = True
		self.generatie = 0
		self.instalata = -1
		self.date = {}
		self.urluri = {}
		self.pregatita = None
		self.vazute = None
		self.fir = threading.Thread(target=self._lucreaza, name="HdsDvbI-date", daemon=True)

	def invalideaza(self, cale):
		if cale in self.cai:
			with self.lacat:
				self.generatie += 1
			self.trezire.set()

	def opreste(self):
		with self.lacat:
			self.activ = False
			self.generatie += 1
		self.trezire.set()

	def gata(self):
		with self.lacat:
			return self.activ and self.instalata == self.generatie

	def _instaleaza(self, generatie, semne, date, urluri):
		with self.lacat:
			if not self.activ or generatie != self.generatie:
				return
			self.date, self.urluri = date, urluri
			self.instalata = generatie
		if self.schimbat is not None:
			self.schimbat()

	def _lucreaza(self):
		with _SCRIERE:
			for cale in self.cai:
				_curataResturi(cale)
		while True:
			with self.lacat:
				if not self.activ:
					self.ruleaza = False
					return
			self.trezire.clear()
			try:
				semne = tuple(_semn(c) for c in self.cai)
				with self.lacat:
					if self.vazute != semne:
						self.generatie += 1
						self.vazute = semne
					generatie = self.generatie
				marca = (generatie, semne)
				if marca != self.pregatita:
					date = dict((c, _citesteJson(c, {}, strict=True)) for c in self.cai)
					# A replacement during parsing cannot publish data under the new mark.
					if semne != tuple(_semn(c) for c in self.cai):
						self.trezire.set()
					else:
						stare = date[self.cai[0]]
						canale = stare.get("canale", [])
						legaturi = stare.get("legaturi", {})
						if (not isinstance(canale, list) or not isinstance(legaturi, dict) or
								any(not isinstance(c, dict) or not isinstance(c.get("url", ""), str) for c in canale) or
								any(not isinstance(l, dict) for l in legaturi.values())):
							raise ValueError("forma starii")
						urluri = dict((c.get("url"), c) for c in canale)
						# Recursive preparation stays on the worker, never at every GUI event.
						self.publica(self._instaleaza, generatie, semne, _ingheata(date), urluri)
						self.pregatita = marca
			except (IOError, OSError, ValueError, TypeError):
				# Good snapshot remains for display; reserve waits for certain data.
				with self.lacat:
					if self.instalata == self.generatie:
						self.generatie += 1
			# Detects replacements made outside the process, without GUI wait.
			self.trezire.wait(2.0)


def pornesteCitirea(publica, schimbat=None):
	"""Call on main, publish=reactor.callFromThread. Does not read disk."""
	global _fotografii
	if _fotografii is not None:
		with _fotografii.lacat:
			if not _fotografii.activ and _fotografii.ruleaza:
				# Stopping during a read does not start a second reader.
				_fotografii.activ = True
				_fotografii.generatie += 1
				_fotografii.publica, _fotografii.schimbat = publica, schimbat
				_fotografii.pregatita = None
				_fotografii.trezire.set()
	if _fotografii is None or not _fotografii.activ:
		_fotografii = _Fotografii(publica, schimbat)
		_fotografii.fir.start()
	return _fotografii


def opresteCitirea():
	if _fotografii is not None:
		_fotografii.opreste()


def invalideaza(cale=None):
	if _fotografii is not None:
		_fotografii.invalideaza(cale or CALE_STARE)


def _peInterfata():
	return _fotografii is not None and threading.current_thread() is threading.main_thread()


def _dateCititor(cale):
	if _peInterfata() and cale in _fotografii.cai:
		return _fotografii.date.get(cale, {})
	return _citesteJson(cale, {})


def _cunoscuta():
	return not _peInterfata() or _fotografii.gata()


def _citesteJson(cale, gol, strict=False):
	"""Synchronous read for worker and write transaction, not for GUI."""
	try:
		st = os.stat(_vie(cale))
		semn = (st.st_mtime_ns, st.st_size, st.st_ino)
	except OSError as eroare:
		if strict and eroare.errno not in (errno.ENOENT, errno.ENOTDIR):
			raise
		_CACHE.pop(cale, None)
		return gol
	vechi = _CACHE.get(cale)
	if vechi is not None and vechi[0] == semn:
		return vechi[1]
	try:
		# Close file before parsing: the writer can replace it in the meantime.
		with _SCRIERE:
			# FLH2112A: again under the lock: the RAM copy may have just moved to flash
			with open(_vie(cale), encoding="utf-8") as f:
				text = f.read()
		date = json.loads(text)
		if not isinstance(date, type(gol)):
			raise ValueError("forma")
	except (IOError, OSError, ValueError):
		if strict:
			raise
		return gol
	_CACHE[cale] = (semn, date)
	return date


_curatate = set()


def _curataResturi(cale):
	"""Sweep only this writer's mkstemp files once, under the shared write lock."""
	if cale not in (CALE_STARE, CALE_INCERCARI) or cale in _curatate:
		return
	prefix = os.path.basename(cale) + "."
	try:
		with os.scandir(os.path.dirname(cale)) as intrari:
			for intrare in intrari:
				if not intrare.name.startswith(prefix) or not re.fullmatch(r"[a-z0-9_]{8}\.nou", intrare.name[len(prefix):]):
					continue
				try:
					if intrare.is_file(follow_symlinks=False):
						os.unlink(intrare.path)
				except OSError:
					continue
		_curatate.add(cale)
	except OSError:
		pass


def scrieJson(cale, date, rar=False):
	"""Serialized write, with its own temporary file and atomic replacement. rar: the live copy stays in RAM and reaches the
	flash rarely (Tools/HdsFlashRar.py)."""
	with _SCRIERE:
		_curataResturi(cale)
		nou = None
		try:
			if rar and HdsFlashRar is not None and HdsFlashRar.potrivit(cale):
				HdsFlashRar.scrie(cale, json.dumps(date).encode("utf-8"), _FARA_ORA if cale == CALE_STARE else None)
				_CACHE.pop(cale, None)
				invalideaza(cale)
				return True
			fd, nou = tempfile.mkstemp(prefix=os.path.basename(cale) + ".", suffix=".nou",
				dir=os.path.dirname(os.path.abspath(cale)))
			with os.fdopen(fd, "w", encoding="utf-8") as f:
				json.dump(date, f)
				f.flush()
				os.fsync(f.fileno())
			os.replace(nou, cale)
			_CACHE.pop(cale, None)
			invalideaza(cale)
			return True
		except (IOError, OSError, TypeError, ValueError) as eroare:
			print("[HdsDvbIDate] scrierea %s: %s" % (cale, eroare))
			return False
		finally:
			if nou is not None:
				try:
					os.unlink(nou)
				except OSError:
					pass


# ------------------------------------------------------------------ list status
def stare(cale=None):
	return _vedere(cale or CALE_STARE)


def aplicatiiHbbtv(sursa, cale=None):
	"""Only addresses of the requested channel application, without copying all channels at every TV event."""
	stare = _dateCititor(cale or CALE_STARE)
	legaturi = stare.get("hbbtv", {})
	urluri = legaturi.get(sursa, []) if isinstance(legaturi, dict) else []
	# A new list: the caller cannot modify the readers' common snapshot.
	return list(urluri[:8]) if isinstance(urluri, list) else []


def canale(cale=None):
	return stare(cale).get("canale", _GOL_LISTA)


def canal(id_canal, cale=None):
	for c in canale(cale):
		if c.get("id") == id_canal:
			return c
	return None


def legaturi(cale=None):
	return stare(cale).get("legaturi", _GOL_DICT)


def _cheieRef(ref):
	"""Binding key from a service reference ('1:0:19:283D:3FB:1:C00000:0:0:0:'), without the namespace
	bottom part; None for other references."""
	p = (ref or "").split(":")
	if len(p) < 7 or p[0] != "1":
		return None
	try:
		sid, tsid, onid, ns = (int(x, 16) for x in p[3:7])
	except ValueError:
		return None
	return "%X:%X:%X:%X" % (sid, tsid, onid, ns & 0xFFFF0000)


def legaturaRef(ref, cale=None):
	"""{"name", "url", "id"} for the satellite channel that also has an internet variant, otherwise None."""
	cale = cale or CALE_STARE
	# Reserve does not start until stream diagnostics are also known.
	if cale == CALE_STARE and not _cunoscuta():
		return None
	leg = _dateCititor(cale).get("legaturi") or {}
	if not leg:
		return None
	cheie = _cheieRef(ref if isinstance(ref, str) else _text(ref))
	return copy.deepcopy(leg.get(cheie)) if cheie else None


def areInternet(ref, cale=None):
	if (cale is None or cale == CALE_STARE) and not _cunoscuta():
		return None
	return legaturaRef(ref, cale) is not None


def urlDinRef(ref):
	"""Decode a native or external DVB-I service URL using the bouquet encoding."""
	p = (ref if isinstance(ref, str) else _text(ref)).split(":")
	if len(p) < 11 or p[0] not in ("4097", "5002"):
		return ""
	return p[10].replace("%3a", ":").replace("%3A", ":").replace("%20", " ").replace("%25", "%")


_INDEX = {"lista": None, "dupa_url": {}}


def canalUrl(url, cale=None):
	"""DVB-I channel with given address (from current status), or None; index by address is rebuilt only when
	status changes (channel list and web page ask for each row)."""
	if not url:
		return None
	cale = cale or CALE_STARE
	if _peInterfata() and cale == CALE_STARE:
		return copy.deepcopy(_fotografii.urluri.get(url))
	lista = _dateCititor(cale).get("canale") or []
	if _INDEX["lista"] is not lista:
		_INDEX["dupa_url"] = dict((c.get("url"), c) for c in lista)
		_INDEX["lista"] = lista
	return copy.deepcopy(_INDEX["dupa_url"].get(url))


# DVI2 (0.8.0, Eduard 26.11.2026 17:34): channels stopped for user's country remain in list (can be started with VPN), with label
# "works only in <country>" when their list is from a country other than the chosen one ("country" at channel, written by DVB-I
# plugin); otherwise old label, "stopped in your country".
T_DOAR_IN = N_("merge doar în %s")


def doarIn(url, cale=None, stare=None, cod=None):
	"""DVI2: country name (translated) for "works only in <country>" label of a channel stopped for user's country,
	or "" (other status, list country unknown or even chosen country). status: attempt status, when the caller already
	has it (channel list: one less file read per row)."""
	if (stare if stare is not None else stareUrl(url)[0]) != "oprit_tara":
		return ""
	if accesRefuzat(url, cod):
		return ""
	c = canalUrl(url, cale)
	tara = (c or {}).get("tara") or ""
	if not tara:
		return ""
	try:
		from Components.HdsDvbISetari import numeTara
		return numeTara(tara)
	except Exception:
		return tara


def candidatZap(ref):
	"""Use only the in-memory index on the GUI. A worker checks membership at cold start."""
	url = urlDinRef(ref)
	if not url.startswith(("http://", "https://")):
		return ""
	if _fotografii is not None and _fotografii.gata() and url not in _fotografii.urluri:
		return ""
	return url


def esteDvbI(ref, cale=None):
	"""True for a DVB-I channel on internet; None until first known snapshot on GUI."""
	if (cale is None or cale == CALE_STARE) and not _cunoscuta():
		return None
	return canalUrl(urlDinRef(ref), cale) is not None


def areDvbI(ref, cale=None):
	"""True for satellite channel that also has an internet variant and for the DVB-I channel itself (DVB-I label
	in bar and list). None on GUI while snapshot is unknown; plugin announces when it can be re-read."""
	if (cale is None or cale == CALE_STARE) and not _cunoscuta():
		return None
	return legaturaRef(ref, cale) is not None or esteDvbI(ref, cale)


def refuriCuInternet(cale=None):
	"""Keys of all bound satellite channels (for the mark in channel list)."""
	return set(legaturi(cale))


def _text(ref):
	try:
		return ref.toString()
	except Exception:
		return str(ref or "")


# ------------------------------------------------------------------ home attempts
def incercari(cale=None):
	return copy.deepcopy(_dateCititor(cale or CALE_INCERCARI))


def stareUrl(url, cale=None):
	"""(status, code, time) for stream address; ("", 0, 0) when not attempted."""
	v = _dateCititor(cale or CALE_INCERCARI).get(url)
	if isinstance(v, list) and len(v) >= 3:
		return v[0], v[1], v[2]
	return "", 0, 0


def codHttpRefuz(info):
	"""Code masked by player, including when manifest works but a segment is refused."""
	try:
		from enigma import iServiceInformation
		motiv = info.getInfoString(iServiceInformation.sUser + 15) if info else ""
		campuri = (motiv or "").split("|", 3)
		if len(campuri) == 4 and campuri[3] in (
				"stream-error http-401", "stream-error http-403", "stream-error http-451"):
			return int(campuri[3][-3:])
	except Exception:
		pass
	return 0


# DRM1: the fourth field of an attempt = its type; FEL_INCERCARE: the attempt that also checks the manifest for DRM.
# An attempt with three fields is written by an older image (0.7.9 and older): its "works" does not know about DRM.
FEL_INCERCARE = 4


def incercareVeche(url, cale=None):
	"""Retry results predating DRM, HLS media playlists or DASH initialization checks."""
	v = _dateCititor(cale or CALE_INCERCARI).get(url)
	return isinstance(v, list) and len(v) >= 3 and (len(v) == 3 or
		not isinstance(v[3], int) or v[3] < FEL_INCERCARE)


STARE_DRM = "drm"   # Components/HdsDvbIIncercare.DRM (here without import: channel list and player ask often).


def protejatDrm(url, cale=None):
	"""DRM1: True when local attempt found the DVB-I channel stream encrypted with DRM (player then says
	"Protected channel (DRM)" and doesn't start it again). url can come from a reference path (with %3a)."""
	if not url:
		return False
	try:
		inc = _dateCititor(cale or CALE_INCERCARI)
		for u in _formeUrl(url):
			v = inc.get(u)
			if isinstance(v, list) and len(v) >= 3:
				return v[0] == STARE_DRM
		return False
	except Exception:
		return False


def _formeUrl(url):
	"""address as given, then decoded as when writing the bouquet (%3a, %20, %25: urlDinRef), then fully decoded (a
	reference path can come decoded by the kernel); no repetitions"""
	forme = [url, url.replace("%3a", ":").replace("%3A", ":").replace("%20", " ").replace("%25", "%")]
	# TDN0212G: and without headers added by lists after # or | (User-Agent, Referer): DRM test in HdsFilmRedare notes the
	# clean address, and HdsIptvReconectare asks with the full address from the reference.
	forme += [f.split("#", 1)[0].split("|", 1)[0] for f in list(forme)]
	try:
		from urllib.parse import unquote
	except ImportError:  # Python 2
		from urllib import unquote
	forme.append(unquote(url))
	rez = []
	for f in forme:
		if f not in rez:
			rez.append(f)
	return rez


def noteazaIncercari(rezultate, cale=None, acum=None):
	"""results = {url: (status, code)}; writes them over the old ones (other addresses remain). -> True if written."""
	cale = cale or CALE_INCERCARI
	acum = int(time.time() if acum is None else acum)
	# TDN0212G: reading, changing, and writing under the same lock (RLock, scrieJson takes it again): the DVB-I plugin,
	# HdsDvbIRezerva, and the DRM test from HdsFilmRedare write from different threads, and a note must not be lost
	with _SCRIERE:
		d = dict(_citesteJson(cale, {}))
		for url, (st, cod) in rezultate.items():
			d[url] = [st, int(cod), acum, FEL_INCERCARE]
		if len(d) > MAX_INCERCARI:
			# Oldest ones leave.
			for url in sorted(d, key=lambda u: d[u][2])[:len(d) - MAX_INCERCARI]:
				d.pop(url, None)
		# FLH2112A: during a check of the lists this was a 45 KB fsync on flash every ~100 s
		return scrieJson(cale, d, rar=True)


def ascunse(cale=None):
	"""EPG2: {status: count} for channels hidden from bouquet at last write (didn't pass local attempt)."""
	n = {}
	for c in canale(cale):
		st = c.get("ascuns") or ""
		if st:
			n[st] = n.get(st, 0) + 1
	return n


def scoase(cale=None):
	"""EPG2: {type: count} for addresses removed from lists at last download (clips, test images)."""
	v = stare(cale).get("scoase")
	return dict((k, int(x)) for k, x in v.items()) if isinstance(v, dict) else {}


def rezumat(cale_stare=None, cale_incercari=None):
	"""{status: count} for current channels of the list ("" = unattempted)."""
	n = {}
	for c in canale(cale_stare):
		st = stareUrl(c.get("url", ""), cale_incercari)[0]
		n[st] = n.get(st, 0) + 1
	return n


T_ACCES_REFUZAT = N_("acces refuzat")


def accesRefuzat(url, cod=None):
	"""401/403 do not prove a geographic restriction."""
	return (stareUrl(url)[1] if cod is None else cod) in (401, 403)
