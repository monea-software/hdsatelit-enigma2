# Copyright (C) 2026 moneasoftware.com si hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Afise din serviciul propriu Despre film, fara cereri de retea pe firul GUI."""
from collections import OrderedDict
import os
import queue
import sys
import threading
import time
import weakref

MAX_CACHE = 128
MAX_CERERI = 8
PAUZA = 10.0
VARSTA = 3600.0
_cache = OrderedDict()
_asteapta = {}
_gata = []
_lacat = threading.Lock()
_coada = queue.Queue(MAX_CERERI)
_fir = None
_ultima = 0.0


def descriere(sursa, index=0):
	"""Instantaneu de text pe firul principal; niciun obiect enigma2 nu pleaca pe lucrator."""
	try:
		from Components import HdsDespreFilm as D
		if index == 0:
			event = getattr(sursa, "event", None)
			if event is None:
				service = getattr(sursa, "service", None)
				info = service.info() if service is not None and hasattr(service, "info") else None
				event = info.getEvent(0) if info is not None else None
			if event is not None:
				date = (event.getEventName(), event.getShortDescription(), event.getExtendedDescription(),
					event.getBeginTime(), event.getDuration())
			else:
				date = None
		else:
			date = None
		if date is None:
			from Components.HdsGhidTema import referinta
			from enigma import eEPGCache
			ref = referinta(sursa)
			rows = eEPGCache.getInstance().lookupEvent(["BDTSE", (ref, 0, -1, 24 * 60)]) if ref else ()
			b, d, t, s, e = rows[index] if rows and index < len(rows) else (0, 0, "", "", "")
			date = (t, s, e, b, d)
		t, s, e, b, d = date
		if not t:
			return None
		return str(t)[:512], str(s or "")[:2048], str(e or "")[:8192], int(b), int(d), D.limbaMeniului()
	except (AttributeError, TypeError, ValueError, IndexError, RuntimeError):
		return None


def citeste(cheie):
	from Components import HdsDespreFilm as D
	titlu, scurt, lung, inceput, durata, limba = cheie
	info = D.dinText(titlu, scurt, lung, inceput, durata)
	rez = D.cauta(info, limba=limba)
	if rez.get("stare") != "gata":
		return {}
	fisa = rez.get("fisa") or {}
	date = dict(fisa=fisa, poze={}, semne={})
	cale = fisa.get("afis")
	if not cale or not os.path.isfile(cale):
		cale = D.aduAfis(fisa.get("afis_adresa", ""))
	if not cale or not os.path.isfile(cale):
		date["afis_in_asteptare"] = bool(fisa.get("afis_adresa"))
		return date
	stat = os.stat(cale)
	date.update(poze={"poster": cale}, semne={"poster": (stat.st_mtime_ns, stat.st_size)})
	return date


def proceseaza():
	with _lacat:
		gata, _gata[:] = list(_gata), []
	for cheie, date in gata:
		if date is not None:
			_cache[cheie] = time.monotonic(), date
			_cache.move_to_end(cheie)
		while len(_cache) > MAX_CACHE:
			_cache.popitem(last=False)
		for ref in _asteapta.pop(cheie, ()):
			obj = ref()
			if obj is not None and getattr(obj, "_hds_afis_cerut", None) == cheie:
				try:
					obj.hdsMediaActualizata()
				except Exception:
					from Components.Element import reportElementError
					reportElementError(obj)


def _activ(cheie):
	return any(r() is not None and getattr(r(), "_hds_afis_cerut", None) == cheie for r in _asteapta.get(cheie, ()))


def _lucreaza():
	global _ultima
	while True:
		cheie = _coada.get()
		try:
			while _activ(cheie) and time.monotonic() - _ultima < PAUZA:
				time.sleep(max(0.0, min(1.0, PAUZA - (time.monotonic() - _ultima))))
			date = None
			if _activ(cheie):
				_ultima = time.monotonic()
				try:
					date = citeste(cheie)
				except Exception:
					date = {}
			with _lacat:
				_gata.append((cheie, date))
			try:
				reactor = sys.modules.get("twisted.internet.reactor")
				if reactor is not None:
					reactor.callFromThread(proceseaza)
			except Exception:
				pass
		finally:
			_coada.task_done()


def solicita(cheie, consumator):
	global _fir
	proceseaza()
	consumator._hds_afis_cerut = cheie
	if cheie is None:
		return None
	vechi = _cache.get(cheie)
	cale = (vechi[1].get("poze", {}).get("poster") if vechi else None)
	varsta = min(VARSTA, 60.0) if vechi and vechi[1].get("afis_in_asteptare") else VARSTA
	if vechi is not None and time.monotonic() - vechi[0] < varsta and (not cale or os.path.isfile(cale)):
		_cache.move_to_end(cheie)
		return vechi[1]
	if cheie not in _asteapta and len(_asteapta) < MAX_CERERI:
		_asteapta[cheie] = [weakref.ref(consumator)]
		if _fir is None:
			_fir = threading.Thread(target=_lucreaza, name="HdsAfiseTema", daemon=True)
			_fir.start()
		_coada.put_nowait(cheie)
	elif cheie in _asteapta and len(_asteapta[cheie]) < 64 and not any(r() is consumator for r in _asteapta[cheie]):
		_asteapta[cheie].append(weakref.ref(consumator))
	return vechi[1] if vechi else None
