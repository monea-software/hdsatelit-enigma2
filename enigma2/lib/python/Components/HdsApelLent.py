# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Apelurile care tin tastele la coada: durata si mostre de stiva, fara argumente sau variabile locale."""
import _thread
import sys
import time
import types
import threading
try:
	from time import thread_time as _cpuFir
except ImportError:
	_cpuFir = None

PRAG_S = 1.0
PAS_S = 0.25
_principal = threading.main_thread().ident
_activ = None
_pornit = False  # Compatibility with callers that inspect the former sampler flag.
_ultimul = -10.0
_sarite = 0


def _nume(functie):
	if isinstance(functie, types.MethodType):
		functie = functie.__func__
	if isinstance(functie, types.FunctionType):
		cod = functie.__code__
		return "%s:%d %s.%s" % (_cale(cod.co_filename), cod.co_firstlineno,
			functie.__module__ or "?", functie.__qualname__)
	return type(functie).__name__


def _cale(cale):
	cale = cale.replace("\\", "/")
	return cale.split("/python/", 1)[-1] if "/python/" in cale else cale.rsplit("/", 1)[-1]


def _mostra():
	activ = _activ
	if activ is None or time.monotonic() - activ["inceput"] < PRAG_S / 2:
		return
	cadru = sys._current_frames().get(_principal)
	try:
		locuri = []
		for _ in range(12):
			if cadru is None:
				break
			modul = cadru.f_globals.get("__name__", "?") if cadru.f_code.co_filename.startswith("<") else ""
			locuri.append("%s:%d %s%s" % (_cale(cadru.f_code.co_filename), cadru.f_lineno,
				(modul + ".") if isinstance(modul, str) and modul else "", cadru.f_code.co_name))
			cadru = cadru.f_back
		loc = " <- ".join(locuri)
		if loc:
			activ["numar"] += 1
			if loc not in activ["locuri"] and len(activ["locuri"]) < 4:
				activ["locuri"].append(loc)
	finally:
		del cadru


def identificaCerere(request, resursa):
	"""Numai segmente din registrul static al serverului; fara argumente, nume de fisiere sau antete."""
	if _thread.get_ident() != _principal or _activ is None:
		return
	try:
		nod = request.site.resource
		segmente = []
		for parte in request.path.split(b"/")[:4]:
			if not parte:
				continue
			copii = getattr(nod, "children", {})
			if parte not in copii:
				break
			segmente.append(parte.decode("ascii", "replace"))
			nod = copii[parte]
		metoda = request.method.decode("ascii", "replace")
		if metoda not in ("GET", "HEAD", "POST", "PUT", "DELETE", "OPTIONS"):
			metoda = "alta"
		_activ["cerere"] = "%s /%s resursa=%s.%s" % (metoda, "/".join(segmente),
			type(resursa).__module__, type(resursa).__qualname__)
	except Exception:
		pass


def cheama(functie, *args, **kwargs):
	"""Pastreaza rezultatul si exceptia apelului. Samplerul vede numai cod, niciodata obiecte Enigma2."""
	global _activ, _ultimul, _sarite
	if _thread.get_ident() != _principal or _activ is not None:
		return functie(*args, **kwargs)
	try:
		cpu = _cpuFir() if _cpuFir is not None else None
	except Exception:
		cpu = None
	activ = {"inceput": time.monotonic(), "locuri": [], "numar": 0}
	_activ = activ
	try:
		return functie(*args, **kwargs)
	finally:
		acum = time.monotonic()
		durata = acum - activ["inceput"]
		if durata >= PRAG_S and not activ["numar"]:
			# Short stalls can fall between heartbeats. Capture the caller
			# at return and distinguish it from an in-flight sample.
			try:
				_mostra()
				if activ["locuri"]:
					activ["locuri"][-1] = "return " + activ["locuri"][-1]
			except Exception:
				pass
		_activ = None
		if durata >= PRAG_S:
			if acum - _ultimul < 2.0:
				_sarite += 1
			else:
				_ultimul = acum
				try:
					try:
						cpu_ms = "%.1f" % ((_cpuFir() - cpu) * 1000) if cpu is not None else "necunoscut"
					except Exception:
						cpu_ms = "necunoscut"
					print("[HdsApelLent] apel=%.1f ms monoton=%.3f-%.3f functie=%s mostre=%d sarite=%d cpu_fir_ms=%s%s stiva=%s" % (
						durata * 1000, activ["inceput"], acum, _nume(functie), activ["numar"], _sarite,
						cpu_ms,
						(" cerere=" + activ["cerere"]) if "cerere" in activ else "",
						" | ".join(activ["locuri"]) or "fara mostra; firul de diagnostic nu a rulat in acest interval"))
					_sarite = 0
				except Exception:
					pass
