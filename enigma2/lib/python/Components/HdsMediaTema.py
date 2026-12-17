# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Pozele si fisele locale ale emisiunilor, pentru adaptoarele temelor.

Citirea discului este pe doi lucratori; firul interfetei primeste numai texte/cai.
Nu importa pluginul care a produs cache-ul si nu trimite cereri de retea.
"""
from collections import OrderedDict
import json
import os
import queue
import sys
import threading
import time
import unicodedata
import weakref

MAX_JSON = 64 * 1024
MAX_POZA = 8 * 1024 * 1024
MAX_FISIERE = 4096
MAX_CACHE = 128
MAX_CACHE_OCTETI = 4 * 1024 * 1024
MAX_CERERI = 32
VARSTA = 5.0
_cache = OrderedDict()
_asteapta = {}
_gata = []
_lacat = threading.Lock()
_coada = queue.Queue(MAX_CERERI)
_fire = []
_octeti = 0


def normaliza(text):
	text = unicodedata.normalize("NFKD", str(text or "")).casefold()
	return " ".join("".join(c if c.isalnum() else " " for c in text if not unicodedata.combining(c)).split())


def baze():
	loc = ""
	try:
		from Components.config import config
		loc = config.plugins.xtraEvent.loc.value or ""
	except (ImportError, AttributeError):
		pass
	if isinstance(loc, bytes):
		loc = os.fsdecode(loc)
	locuri = [loc] if isinstance(loc, str) and loc and os.path.isabs(loc) else []
	locuri.extend(("/tmp", "/media/hdd", "/media/usb"))
	rez = []
	for p in locuri:
		rez.append(os.path.normpath(os.path.join(p, "xtraEvent")))
		if os.path.basename(os.path.normpath(p)) == "xtraEvent":
			rez.append(os.path.normpath(p))
	return tuple(dict.fromkeys(rez))


def titlu(source, index=0):
	"""Numai pe firul principal: nu trimite obiecte enigma2 lucratorului de disc."""
	if source is None:
		return ""
	if index == 0:
		try:
			event = getattr(source, "event", None)
			if event is not None:
				return (event.getEventName() or "")[:512]
			service = getattr(source, "service", None)
			info = service.info() if service is not None and hasattr(service, "info") else None
			event = info.getEvent(0) if info is not None else None
			if event is not None:
				return (event.getEventName() or "")[:512]
		except Exception:
			pass
	try:
		from Components.Converter.HdsConvertoareStraine import emisiuni
		rows = emisiuni(source, min(10, max(1, index + 1)))
		return (rows[index][2] or "")[:512] if len(rows) > index else ""
	except Exception:
		return ""


def _gaseste(dosar, nume, extensii):
	if not nume or not os.path.isdir(dosar):
		return None
	# Mai intai numele literal fara separatori de cale, apoi comparatia Unicode.
	literal = str(nume).replace("/", " ").replace("\\", " ").strip()
	for ext in extensii:
		cale = os.path.join(dosar, literal + ext)
		if os.path.isfile(cale):
			return cale
	cheie = normaliza(nume)
	gasite = []
	with os.scandir(dosar) as fisiere:
		for n, f in enumerate(fisiere):
			if n >= MAX_FISIERE:
				break
			baza, ext = os.path.splitext(f.name)
			if ext.lower() in extensii and normaliza(baza) == cheie and f.is_file():
				gasite.append(f.path)
	return min(gasite) if gasite else None


def _infoCurat(date):
	rez = {}
	for cheie, valoare in list(date.items())[:64]:
		if not isinstance(cheie, str) or len(cheie) > 64:
			continue
		if isinstance(valoare, str):
			rez[cheie] = valoare[:8000].replace("\0", "")
		elif isinstance(valoare, (int, float, bool)) or valoare is None:
			rez[cheie] = valoare
		elif isinstance(valoare, list) and all(isinstance(x, str) for x in valoare[:20]):
			rez[cheie] = [x[:512].replace("\0", "") for x in valoare[:20]]
	return rez


def citeste(nume, dosare=None):
	"""Citire limitata de pe disc, fara enigma2; rezultatul este un dictionar Python simplu."""
	rez = {"titlu": str(nume or "")[:512], "info": {}, "poze": {}, "semne": {}}
	if not normaliza(nume):
		return rez
	for dosar in dosare if dosare is not None else baze():
		for fel in ("poster", "banner", "backdrop", "logo"):
			if fel in rez["poze"]:
				continue
			try:
				cale = _gaseste(os.path.join(dosar, fel), nume, (".jpg", ".jpeg", ".png"))
				st = os.stat(cale) if cale else None
				if st and 0 < st.st_size <= MAX_POZA:
					rez["poze"][fel] = cale
					rez["semne"][fel] = (st.st_mtime_ns, st.st_size)
			except OSError:
				pass
		if not rez["info"]:
			for sub in ("infos", "infosomdb"):
				try:
					cale = _gaseste(os.path.join(dosar, sub), nume, (".json",))
					if not cale or not 0 < os.stat(cale).st_size <= MAX_JSON:
						continue
					with open(cale, "rb") as f:
						date = f.read(MAX_JSON + 1)
					if len(date) > MAX_JSON:
						continue
					d = json.loads(date.decode("utf-8-sig"))
					if isinstance(d, dict):
						rez["info"] = _infoCurat(d)
						break
				except (OSError, ValueError, UnicodeError, RecursionError):
					pass
	return rez


def proceseaza():
	"""Predarea rezultatelor se cheama pe firul principal, inclusiv fara reactor in probe."""
	global _octeti
	with _lacat:
		gata, _gata[:] = list(_gata), []
	for cheie, date in gata:
		vechi = _cache.pop(cheie, None)
		if vechi:
			_octeti -= vechi[1].get("_greutate", 0)
		date["_greutate"] = 1024 + 4 * len(json.dumps(date.get("info", {}), ensure_ascii=False))
		_cache[cheie] = time.monotonic(), date
		_octeti += date["_greutate"]
		_cache.move_to_end(cheie)
		while _cache and (len(_cache) > MAX_CACHE or _octeti > MAX_CACHE_OCTETI):
			_veche, (_cand, rand) = _cache.popitem(last=False)
			_octeti -= rand.get("_greutate", 0)
		for ref in _asteapta.pop(cheie, ()):
			obj = ref()
			if obj is not None and getattr(obj, "_hds_media_cerut", None) == cheie:
				try:
					obj.hdsMediaActualizata()
				except Exception:
					from Components.Element import reportElementError
					reportElementError(obj)


def goleste():
	global _octeti
	_cache.clear()
	_octeti = 0


def _terminat(cheie, date):
	with _lacat:
		_gata.append((cheie, date))
	try:
		# Reactorul este instalat de pornirea interfetei. Un lucrator nu il importa si nu
		# incearca sa initializeze bucla sau modulele ei; fara el predarea ramane la tic.
		reactor = sys.modules.get("twisted.internet.reactor")
		if reactor is not None:
			reactor.callFromThread(proceseaza)
	except Exception:
		pass


def _lucrator():
	while True:
		cheie = _coada.get()
		try:
			try:
				date = citeste(cheie[1], cheie[0])
			except Exception:
				date = {"titlu": cheie[1], "info": {}, "poze": {}, "semne": {}}
			_terminat(cheie, date)
		finally:
			_coada.task_done()


def solicita(nume, consumator=None):
	"""Intoarce cache-ul imediat; actualizarea discului si notificarea sunt asincrone."""
	proceseaza()
	if not normaliza(nume):
		if consumator is not None:
			consumator._hds_media_cerut = None
		return None
	cheie = baze(), str(nume)[:512]
	if consumator is not None:
		consumator._hds_media_cerut = cheie
	vechi = _cache.get(cheie)
	if vechi is not None and time.monotonic() - vechi[0] < VARSTA:
		_cache.move_to_end(cheie)
		return vechi[1]
	if cheie not in _asteapta and len(_asteapta) < MAX_CERERI:
		_asteapta[cheie] = []
		if not _fire:
			for n in range(2):
				t = threading.Thread(target=_lucrator, name="HdsMediaTema%d" % n, daemon=True)
				_fire.append(t)
				t.start()
		_coada.put_nowait(cheie)
	if consumator is not None and cheie in _asteapta:
		lista = _asteapta[cheie]
		if len(lista) < 64 and not any(r() is consumator for r in lista):
			lista.append(weakref.ref(consumator))
	return vechi[1] if vechi else None
