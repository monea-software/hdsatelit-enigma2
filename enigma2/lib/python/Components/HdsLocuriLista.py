# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsLocuriLista: locations added by extensions to the channel list on satellites, like a satellite: a row at the same level as Astra or
# Cable, with the extension folders under it, channels in real bouquets, started via the usual list, with the location label to the right
# of the row (and in the user's mixed bouquets). Nothing in the list logic knows what extension it is; IPTV has its own path, made beforehand.
#
# What an extension does: at WHERE_AUTOSTART (also called at installation, with needsRestart=False) it calls register(...) with its location. The registry
# stays on disk (/etc/enigma2/hds_locuri/<id>.json), with what is needed for the location to be cleaned up even when the extension is no longer there:
# - Root bouquet and group prefix (folders under the row), linked from bouquets.tv or bouquets.radio;
# - Path marker: a piece of the address of each channel of the location (usually a local address 127.0.0.1:<port>/<path>/);
# - Label (to the right of the row) and type (in the list panel), provided by the extension, already translated;
# - the picon folder, when the extension brings its own picons (filename: as in Renderer/Picon.nume_sigle). Two
# things remain only in memory: la_intrare (called when the user enters a location folder, so the group fills up then, not all at
# once) and text_gol (what the user sees over an empty group, "Loading..." or the error).
#
# Uninstalling: the package deletes only its files. Upon opening the list and after opkg (Components/HdsExtensiiLucru.py), curataOrfane()
# finds the locations whose plugin folder no longer exists and removes everything: the row from the index, the groups and channel rows from
# any bouquet, and from Favorites (a channel without its extension would no longer start, and the user wouldn't know why). Then it reloads the
# bouquets, so the kernel doesn't write them back from memory.
#
# The file imports nothing from enigma2 on load: PC tests provide the folders via parameters.
import json
import os
import re
import time
import threading
import _thread
import weakref
import copy
import hashlib

try:
	from Components import HdsCapLista as _Cap
except ImportError:  # PC tests
	_Cap = None

DIRECTOR = "/etc/enigma2"
DOSAR = "/etc/enigma2/hds_locuri"
PLUGINURI = "/usr/lib/enigma2/python/Plugins"
_ID = re.compile(r"^[a-z0-9_]{1,32}\Z")
_FISIER = re.compile(r"^[A-Za-z0-9_.\-]{1,100}\Z")
_PLUGIN = re.compile(r"^(?:Extensions|SystemPlugins)/[A-Za-z0-9_]{1,64}\Z")
_MARCAJ = re.compile(r"^127\.0\.0\.1:[0-9]{1,5}/[A-Za-z0-9_\-]{1,32}/\Z")
_BUCHET = re.compile(r'FROM BOUQUET "([^"/]{1,100})"')
MODURI = {"tv": 1, "radio": 2}

_VII = {}          # id -> {"la_intrare": f, "text_gol": f}: what the extension provided in this session
_CACHE = {"semn": None, "locuri": []}
_CACHE_BUCHETE = {}
_MAX_BUCHETE = 128
_BUCHETE_LACAT = threading.Lock()
_foto = None
_fotoSimpla = False
_fotoInCurs = None
_fotoLa = -1000.0
_fotoGeneratie = 0
_fotoTimer = None
_fotoCai = None
_fotoClienti = []
FOTO_S = 1.0


def pregateste(dupa=None, dosar=None, pluginuri=None, director=None):
	"""Reads for the list on the worker; publishing and rebuilding the list on the interface."""
	global _fotoTimer, _fotoCai
	if threading.current_thread() is not threading.main_thread():
		return False
	if _fotoTimer is None:
		try:
			from enigma import eTimer
			timer = eTimer()
			timer.callback.append(_preiaFoto)
			_fotoTimer = timer
		except (ImportError, AttributeError):
			return False
		_fotoCai = (dosar or DOSAR, pluginuri or PLUGINURI, director or DIRECTOR)
	if dupa is not None:
		vii = [w for w in _fotoClienti if w() is not None]
		_fotoClienti[:] = vii
		if not any(w() == dupa for w in vii):
			_fotoClienti.append(weakref.WeakMethod(dupa))
	_cereFoto()
	return True


def _cereFoto():
	global _fotoInCurs, _fotoLa
	if _fotoTimer is None:
		return
	if _fotoInCurs is not None:
		# If timer start failed, we resume collection, not reading.
		try:
			_fotoTimer.start(50, False)
		except Exception:
			pass
		return
	if time.monotonic() - _fotoLa < FOTO_S:
		return
	cerere = {"gata": False, "generatie": _fotoGeneratie, "cai": _fotoCai}
	_fotoInCurs = cerere
	def citeste():
		try:
			dosar, pluginuri, director = cerere["cai"]
			registru, semn = _registruFoto(dosar)
			locuri = [d for d in registru if os.path.isdir(os.path.join(pluginuri, d["plugin"]))]
			cai = [os.path.join(director, d["buchet"]) for d in locuri]
			inainte = tuple(_semn(cale) for cale in cai)
			semne = tuple((d["id"], _semnBuchet(cale, s)) for d, cale, s in zip(locuri, cai, inainte))
			sigle = [d["sigle"] for d in locuri if d.get("sigle") and os.path.isdir(d["sigle"])]
			if inainte != tuple(_semn(cale) for cale in cai) or semn != _inventarRegistru(dosar):
				raise _LecturaInstabila()
			with _BUCHETE_LACAT:
				active = set(cai)
				for cale in tuple(_CACHE_BUCHETE):
					if cale not in active:
						_CACHE_BUCHETE.pop(cale, None)
			cerere["foto"] = (locuri, semne, sigle)
			cerere["simpla"] = all(type(v) in (str, int, float, bool, type(None)) for d in locuri for v in d.values())
		except Exception as eroare:
			cerere["eroare"] = type(eroare).__name__
		finally:
			cerere["gata"] = True
	try:
		_thread.start_new_thread(citeste, ())
	except Exception:
		_fotoInCurs = None
		_fotoLa = time.monotonic()
		return
	try:
		_fotoTimer.start(50, False)
	except Exception:
		# Request remains unique until picked up at the next list call.
		pass


def _preiaFoto():
	global _foto, _fotoSimpla, _fotoInCurs, _fotoLa
	cerere = _fotoInCurs
	if cerere is None:
		_cereFoto()
		return
	if not cerere["gata"]:
		return
	_fotoInCurs = None
	_fotoTimer.stop()
	if cerere["generatie"] != _fotoGeneratie:
		_fotoLa = -1000.0
		_cereFoto()
		return
	_fotoLa = time.monotonic()
	if "foto" not in cerere:
		_jurnal("citirea locurilor pe fir: %s" % cerere.get("eroare", "necunoscuta"))
		return
	schimbat = _foto != cerere["foto"]
	_foto = cerere["foto"]
	_fotoSimpla = cerere.get("simpla", False)
	_puneInCapLista(_foto[0])
	if schimbat:
		for w in list(_fotoClienti):
			dupa = w()
			if dupa is not None:
				try:
					dupa()
				except Exception as eroare:
					_jurnal("refacerea listei: %s" % type(eroare).__name__)


def _invalideazaFoto():
	global _fotoGeneratie, _fotoLa
	_fotoGeneratie += 1
	_fotoLa = -1000.0


def _jurnal(text):
	print("[HdsLocuriLista] %s" % text)


def _semn(cale):
	try:
		st = os.stat(cale)
		return (st.st_dev, st.st_ino, st.st_size,
			getattr(st, "st_mtime_ns", st.st_mtime), getattr(st, "st_ctime_ns", st.st_ctime))
	except (FileNotFoundError, NotADirectoryError):
		return None


class _LecturaInstabila(Exception):
	"""Reading resumes on the worker, the published snapshot remains intact."""


def _inventarRegistru(dosar):
	"""Directory date alone does not detect rewriting of an existing JSON."""
	inainte = _semn(dosar)
	try:
		nume = sorted(n for n in os.listdir(dosar) if n.endswith(".json"))
	except FileNotFoundError:
		if inainte is not None:
			raise _LecturaInstabila()
		nume = []
	semne = tuple((n, _semn(os.path.join(dosar, n))) for n in nume)
	if inainte != _semn(dosar) or any(s is None for n, s in semne):
		raise _LecturaInstabila()
	return (os.path.abspath(dosar), inainte, semne)


def _registruFoto(dosar):
	"""Single registry kept; copy does not lend mutable objects to the caller."""
	global _CACHE
	semn = _inventarRegistru(dosar)
	cache = _CACHE
	if semn != cache["semn"]:
		locuri = _citesteRegistrul(dosar)
		if not getattr(locuri, "complet", True) or semn != _inventarRegistru(dosar):
			raise _LecturaInstabila()
		cache = {"semn": semn, "locuri": locuri}
		_CACHE = cache
	return copy.deepcopy(cache["locuri"]), semn


def _semnBuchet(cale, semn):
	"""Content decides rebuild; fingerprint is calculated only after metadata change."""
	if semn is None:
		with _BUCHETE_LACAT:
			_CACHE_BUCHETE.pop(cale, None)
		return None
	with _BUCHETE_LACAT:
		cache = _CACHE_BUCHETE.get(cale)
	if cache is not None and cache[0] == semn:
		return cache[1]
	text = _citeste(cale)
	if text is None or semn != _semn(cale):
		raise _LecturaInstabila()
	amprenta = hashlib.sha256(text.encode("utf-8", "surrogateescape")).digest()
	with _BUCHETE_LACAT:
		# Excess does not evict warm entries on every traversal.
		if cale in _CACHE_BUCHETE or len(_CACHE_BUCHETE) < _MAX_BUCHETE:
			_CACHE_BUCHETE[cale] = (semn, amprenta)
	return amprenta


def _scrie(cale, text):
	"""Atomic: a bouquet cut in half would lose channels."""
	nou = cale + ".nou"
	with open(nou, "w", encoding="utf-8", errors="surrogateescape", newline="") as f:
		f.write(text)
		f.flush()
		os.fsync(f.fileno())
	os.replace(nou, cale)


def _citeste(cale):
	try:
		with open(cale, encoding="utf-8", errors="surrogateescape", newline="") as f:
			return f.read()
	except (IOError, OSError):
		return None


def _valid(d):
	return (isinstance(d, dict) and bool(_ID.match(str(d.get("id")))) and d.get("mod") in MODURI and bool(_FISIER.match(str(d.get("buchet"))))
		and bool(_FISIER.match(str(d.get("prefix")))) and bool(_MARCAJ.match(str(d.get("marcaj")))) and bool(_PLUGIN.match(str(d.get("plugin"))))
		and isinstance(d.get("nume"), str) and bool(d["nume"]))


class _Registru(list):
	# Iteration for cleaning orphans keeps exactly the existing rules.
	complet = True


def _citesteRegistrul(dosar=DOSAR):
	rez = _Registru()
	try:
		nume = sorted(os.listdir(dosar))
	except (FileNotFoundError, NotADirectoryError):
		return rez
	except OSError:
		rez.complet = False
		return rez
	for n in nume:
		if not n.endswith(".json"):
			continue
		try:
			d = json.loads(_citeste(os.path.join(dosar, n)) or "")
		except ValueError:
			rez.complet = False
			continue
		if _valid(d):
			rez.append(d)
	return rez


def locuri(mod=None, dosar=DOSAR, pluginuri=PLUGINURI):
	"""Locations in the registry whose extensions exist, in stable order. Read again only when the registry changes."""
	if threading.current_thread() is threading.main_thread():
		if _fotoTimer is None and dosar == DOSAR and pluginuri == PLUGINURI:
			pregateste()
		if _fotoCai is not None and _fotoCai[:2] == (dosar, pluginuri):
			_cereFoto()
			lista = _foto[0] if _foto is not None else ()
			if _fotoSimpla:
				return [dict(d) for d in lista if mod is None or d["mod"] == mod]
			return copy.deepcopy([d for d in lista if mod is None or d["mod"] == mod])
	registru, semn = _registruFoto(dosar)
	_puneInCapLista(registru)
	rez = [d for d in registru if os.path.isdir(os.path.join(pluginuri, d["plugin"]))]
	return [d for d in rez if mod is None or d["mod"] == mod]


def _puneInCapLista(lista):
	if _Cap is not None:
		_Cap.CAI_EXTRA[:] = [d["marcaj"] for d in lista]


def inregistreaza(id_loc, nume, mod, buchet, prefix, marcaj, eticheta, plugin, fel="", sigle="", la_intrare=None, text_gol=None,
		dosar=DOSAR, director=DIRECTOR, date_radio=None):
	"""Location of an extension. Can be called at every boot: writes only what changed. -> True if something changed on disk
	(then the caller reloads bouquets, after writing its groups: reincarca()).
	date_radio(path) -> {"text", "track", "rass"} or None: text of a location channel for the radio screen and page, when the extension knows
	it (Components/HdsRadioDate.rds). Only memory reads: called on the interface thread."""
	d = {"id": id_loc, "nume": nume, "mod": mod, "buchet": buchet, "prefix": prefix, "marcaj": marcaj, "eticheta": eticheta, "plugin": plugin,
		"fel": fel, "sigle": sigle}
	if not _valid(d):
		_jurnal("loc respins: %r" % (id_loc,))
		return False
	_VII[id_loc] = {"la_intrare": la_intrare, "text_gol": text_gol, "date_radio": date_radio}
	schimbat = False
	os.makedirs(dosar, exist_ok=True)
	cale = os.path.join(dosar, id_loc + ".json")
	text = json.dumps(d, ensure_ascii=False, sort_keys=True)
	if _citeste(cale) != text:
		_scrie(cale, text)
		_CACHE["semn"] = None
		_invalideazaFoto()
		schimbat = True
	if sigle:
		try:
			os.makedirs(sigle, exist_ok=True)
		except OSError as e:
			_jurnal("dosarul siglelor: %s" % e)
	return _leagaIndex(d, director) or schimbat


def _randIndex(d):
	return '#SERVICE 1:7:%d:0:0:0:0:0:0:0:FROM BOUQUET "%s" ORDER BY bouquet\r\n' % (MODURI[d["mod"]], d["buchet"])


def _leagaIndex(d, director=DIRECTOR):
	"""Root row in bouquets.<mode>, at the end: user channel numbers do not move. Kernel loads a bouquet only via index."""
	cale = os.path.join(director, "bouquets." + d["mod"])
	text = _citeste(cale)
	if text is None:
		text = "#NAME Bouquets (%s)\r\n" % ("TV" if d["mod"] == "tv" else "Radio")
	if ('FROM BOUQUET "%s"' % d["buchet"]) in text:
		return False
	if text and not text.endswith("\n"):
		text += "\r\n"
	_scrie(cale, text + _randIndex(d))
	return True


def refRadacina(d):
	return '1:7:%d:0:0:0:0:0:0:0:FROM BOUQUET "%s" ORDER BY bouquet' % (MODURI[d["mod"]], d["buchet"])


def fisierDinCale(cale):
	m = _BUCHET.search(cale or "")
	return m.group(1) if m else None


def locDosar(cale, mod=None):
	"""Location to which a folder (root or group) belongs, or None."""
	fisier = fisierDinCale(cale)
	if not fisier:
		return None
	for d in locuri(mod):
		if fisier == d["buchet"] or fisier.startswith(d["prefix"]):
			return d
	return None


def locCanal(cale, mod=None):
	"""Location of a channel, by the address part; also works in user's mixed bouquets."""
	if not cale:
		return None
	c = cale.replace("%3a", ":").replace("%3A", ":")
	for d in locuri(mod):
		if d["marcaj"] in c:
			return d
	return None


def etichete():
	"""[(marker, label)] for ServiceList.setPathLabel."""
	return [(d["marcaj"], d["eticheta"]) for d in locuri() if d.get("eticheta")]


def dosareSigle():
	if _fotoCai is not None and threading.current_thread() is threading.main_thread():
		_cereFoto()
		return list(_foto[2]) if _foto is not None else []
	return [d["sigle"] for d in locuri() if d.get("sigle") and os.path.isdir(d["sigle"])]


def semnatura(mod=None):
	"""Changes when locations or their top folders change: satellite list is rebuilt."""
	if _fotoCai is not None and threading.current_thread() is threading.main_thread():
		_cereFoto()
		if _foto is None:
			return ()
		ident = {d["id"] for d in _foto[0] if mod is None or d["mod"] == mod}
		return tuple(s for s in _foto[1] if s[0] in ident)
	return tuple((d["id"], _semnBuchet(os.path.join(DIRECTOR, d["buchet"]),
		_semn(os.path.join(DIRECTOR, d["buchet"])))) for d in locuri(mod))


def laIntrare(cale, gata):
	"""The user enters a location folder. `gata()`: on thread enigma2, when the group has changed. -> True when the extension has taken over the
	entry (the list no longer enters the folder)."""
	d = locDosar(cale)
	f = (_VII.get(d["id"]) or {}).get("la_intrare") if d else None
	if f is None:
		return False
	try:
		return bool(f(fisierDinCale(cale), gata))
	except Exception as e:
		_jurnal("la intrare: %s: %s" % (type(e).__name__, e))
		return False


def textGol(cale):
	"""What the user sees over an empty group: "Loading...", error, or nothing."""
	d = locDosar(cale)
	f = (_VII.get(d["id"]) or {}).get("text_gol") if d else None
	if f is None:
		return ""
	try:
		return f(fisierDinCale(cale)) or ""
	except Exception as e:
		_jurnal("text gol: %s: %s" % (type(e).__name__, e))
		return ""


def dateRadio(cale):
	"""Text provided by the extension for one of its channels, or None. Without stream path (a regular channel) it searches for nothing."""
	if not cale:
		return None
	d = locCanal(cale)
	f = (_VII.get(d["id"]) or {}).get("date_radio") if d else None
	if f is None:
		return None
	try:
		return f(cale)
	except Exception as e:
		_jurnal("date radio: %s: %s" % (type(e).__name__, e))
		return None


def reincarca():
	"""Bouquets back in the kernel. On the enigma2 thread."""
	try:
		from enigma import eDVBDB
		eDVBDB.getInstance().reloadBouquets()
	except Exception as e:
		_jurnal("reincarcarea: %s: %s" % (type(e).__name__, e))


def _curataBuchet(text, marcaj_codat, buchet, prefix):
	"""Text of a bouquet without location rows: channels (by address) and links to its folders, with description below them."""
	rez = []
	sari = False
	schimbat = False
	for r in text.splitlines(True):
		if r.startswith("#SERVICE"):
			m = _BUCHET.search(r)
			fisier = m.group(1) if m else None
			sari = marcaj_codat in r.lower() or fisier == buchet or (fisier is not None and fisier.startswith(prefix))
			if sari:
				schimbat = True
				continue
		elif r.startswith("#DESCRIPTION") and sari:
			sari = False
			continue
		else:
			sari = False
		rez.append(r)
	return ("".join(rez), schimbat)


def _stergeLoc(d, director=DIRECTOR):
	marcaj = d["marcaj"].replace(":", "%3a").lower()
	try:
		nume = os.listdir(director)
	except OSError:
		return
	for n in nume:
		cale = os.path.join(director, n)
		if n == d["buchet"] or n.startswith(d["prefix"]):
			try:
				os.unlink(cale)
			except OSError as e:
				_jurnal("%s: %s" % (n, e))
			continue
		if n.endswith((".tv", ".radio")) and os.path.isfile(cale):
			text = _citeste(cale)
			if text is None:
				continue
			nou, schimbat = _curataBuchet(text, marcaj, d["buchet"], d["prefix"])
			if schimbat:
				_scrie(cale, nou)


def grupeLipsa(dosar=DOSAR, director=DIRECTOR, pluginuri=PLUGINURI):
	"""EDC1312A (13.12.2026, EDT0712A C7): a location's groups are written to disk only when the user enters them (la_intrare),
	and PC editors (E-Channelizer, dreamboxEDIT) drop FROM BOUQUET rows whose file is missing upon saving: after a send
	from PC, "Online Radio" remained only with Favorites. Here, each root group without a file receives an empty one (#NAME with
	the name from #DESCRIPTION), with the old time (1 Jan. 2000), so the extension fills it only upon entry (a "fresh" group
	would no longer be requested). Disk only, no reload: the kernel already shows the empty group. -> files written."""
	scrise = []
	for d in locuri(dosar=dosar, pluginuri=pluginuri):
		text = _citeste(os.path.join(director, d["buchet"]))
		lipsa = {}           # file -> name from #DESCRIPTION (or the file)
		fisier = None
		for r in (text or "").splitlines():
			if r.startswith("#SERVICE"):
				m = _BUCHET.search(r)
				fisier = m.group(1) if m and m.group(1).startswith(d["prefix"]) and _FISIER.match(m.group(1)) else None
				if fisier is not None and fisier not in lipsa and not os.path.exists(os.path.join(director, fisier)):
					lipsa[fisier] = fisier
				else:
					fisier = None
			elif r.startswith("#DESCRIPTION") and fisier is not None:
				nume = r[12:].lstrip(": ").strip()
				if nume:
					lipsa[fisier] = nume
				fisier = None
		for fisier, nume in lipsa.items():
			cale = os.path.join(director, fisier)
			try:
				_scrie(cale, "#NAME %s\r\n" % nume)
				os.utime(cale, (_ORA_VECHE, _ORA_VECHE))
				scrise.append(fisier)
			except OSError as e:
				_jurnal("grupa goala %s: %s" % (fisier, e))
	if scrise:
		_jurnal("grupe goale scrise pentru editoarele de pe PC: %s" % ", ".join(scrise))
	return scrise


_ORA_VECHE = 946684800      # 01.01.2000: older than any "fresh" one from an extension


def _grupeRadacina(text, prefix):
	"""Location group files linked from root, in order."""
	rez = []
	for r in (text or "").splitlines():
		if r.startswith("#SERVICE"):
			m = _BUCHET.search(r)
			if m and m.group(1).startswith(prefix):
				rez.append(m.group(1))
	return rez


def _marcajNumit(text):
	"""A marker with the name written in the SERVICE row (1:64:...::Name): that's how PC editors write it; extensions leave it empty."""
	for r in (text or "").splitlines():
		if r.startswith("#SERVICE 1:64:"):
			campuri = r[9:].split(":", 11)
			if len(campuri) > 11 and campuri[11].strip():
				return True
	return False


def radaciniEditate(dosar=DOSAR, director=DIRECTOR, pluginuri=PLUGINURI, liniste=30, acum=None):
	"""EDC1312A-2 (13.12.2026, EDT0712A C1/C6 for locations): a location's root (Online Radio, terrestrial DAB+) is written by the
	extension only at boot. dreamboxEDIT drops FROM BOUQUET rows (only markers remain), E-Channelizer moves markers up; both write with
	LF, the extension and kernel with CRLF. Here: a good root (CRLF or with groups and without named marker) is kept in hds_locuri/<id>.root;
	one written by an editor (without CRLF and without groups or with named marker), quiet for `liniste` seconds, is replaced from
	the copy. Disk only; reload is done by the caller, on the interface thread. -> root files replaced."""
	acum = time.time() if acum is None else acum
	puse = []
	for d in locuri(dosar=dosar, pluginuri=pluginuri):
		cale = os.path.join(director, d["buchet"])
		text = _citeste(cale)
		if not text:
			continue
		copie = os.path.join(dosar, d["id"] + ".radacina")
		grupe = _grupeRadacina(text, d["prefix"])
		editat = "\r\n" not in text and (not grupe or _marcajNumit(text))
		if not editat:
			if grupe and _citeste(copie) != text:
				try:
					_scrie(copie, text)
				except OSError as e:
					_jurnal("copia radacinii %s: %s" % (d["id"], e))
			continue
		vechi = _citeste(copie)
		if not vechi or vechi == text or not _grupeRadacina(vechi, d["prefix"]):
			continue
		try:
			if acum - os.path.getmtime(cale) < liniste:
				continue
			_scrie(cale, vechi)
			puse.append(d["buchet"])
		except OSError as e:
			_jurnal("radacina %s: %s" % (d["id"], e))
	if puse:
		_jurnal("radacini puse la loc dupa un editor de pe PC: %s" % ", ".join(puse))
	return puse


def curataOrfane(dosar=DOSAR, director=DIRECTOR, pluginuri=PLUGINURI):
	"""Locations without extension: removed entirely. -> True if something was cleaned (bouquets reloaded)."""
	if not os.path.isdir(dosar):
		return False
	orfane = [d for d in _citesteRegistrul(dosar) if not os.path.isdir(os.path.join(pluginuri, d["plugin"]))]
	if not orfane:
		return False
	for d in orfane:
		_jurnal("extensia %s nu mai e: scot locul %s" % (d["plugin"], d["id"]))
		_stergeLoc(d, director)
		_VII.pop(d["id"], None)
		try:
			os.unlink(os.path.join(dosar, d["id"] + ".json"))
		except OSError as e:
			_jurnal("registrul: %s" % e)
		try:
			os.unlink(os.path.join(dosar, d["id"] + ".radacina"))
		except FileNotFoundError:
			pass
		except OSError as e:
			_jurnal("copia radacinii: %s" % e)
	_CACHE["semn"] = None
	_invalideazaFoto()
	if dosar == DOSAR:
		reincarca()
	return True
