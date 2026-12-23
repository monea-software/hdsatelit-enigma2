# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Own arbitration. Extension adapter uses only its entry points."""
import functools
import os
import sys
import threading
from contextlib import contextmanager

_lacat = threading.RLock()
_alegere = None
_tranzitie = False
_eroare = ""
_extensie = None
_generatie = 0
MODUL = "Plugins.Extensions.LCD4linux.plugin"
_RAME = ("SamsungDevice", "SamsungDevice2", "SamsungDevice3")


def N_(text):
	return text


TITLU = N_("Cine folosește afișajul")
EROARE = N_("Afișajul nu a fost eliberat. Alegerea se aplică după repornirea interfeței.")
ASTEPTARE = N_("Se schimbă cine folosește afișajul...")


def instalat():
	if MODUL in sys.modules:
		return True
	d = os.path.join(os.path.dirname(os.path.dirname(__file__)), "Plugins", "Extensions", "LCD4linux")
	return any(os.path.isfile(os.path.join(d, n)) for n in ("plugin.py", "plugin.pyc", "plugin.pyo"))


def dorit():
	from Components.HdsAfisajCompat import _valoare
	cfg = getattr(sys.modules.get("Components.config"), "config", None)
	return _valoare(_valoare(cfg, "hds_afisaj"), "stapan_afisaj", "auto")


def alegere():
	global _alegere
	if _alegere is None:
		from Components.HdsAfisajCompat import _valoare
		cfg = getattr(sys.modules.get("Components.config"), "config", None)
		if _valoare(cfg, "hds_afisaj") is None:
			return "auto"
		_alegere = dorit()
	return _alegere


def permiteImagine():
	return not _tranzitie and not _eroare and (alegere() != "plugin" or not instalat()) and not (
		alegere() == "imagine" and MODUL in sys.modules and _extensie is None)


def permiteExtensia():
	return not _tranzitie and not _eroare and alegere() != "imagine"


@contextmanager
def accesImagine():
	with _lacat:
		yield ramePermise()


def ramePermise():
	from Components.HdsAfisajCompat import _valoare
	m = sys.modules.get(MODUL)
	ocupat = alegere() == "auto" and _valoare(getattr(m, "LCD4linux", None), "Enable", False)
	return permiteImagine() and not ocupat


def stare():
	return dict(alegere=alegere(), dorit=dorit(), tranzitie=_tranzitie, eroare=_eroare)


class _Activare:
	"""Extension option remains saved; our shutdown does not overwrite it."""
	def __init__(self, original):
		self.original = original

	@property
	def value(self):
		return permiteExtensia() and (self.original.value or alegere() == "plugin")

	@value.setter
	def value(self, v):
		self.original.value = v

	# ConfigElement defines a descriptor, so __getattr__ cannot forward the stored preference.
	@property
	def saved_value(self):
		return self.original.saved_value

	@saved_value.setter
	def saved_value(self, v):
		self.original.saved_value = v

	def __getattr__(self, n):
		return getattr(self.original, n)

	def load(self):
		self.original.load()

	def save(self):
		self.original.save()

	def isChanged(self):
		return self.original.isChanged()

	def cancel(self):
		self.original.cancel()


def _pazeste(f, gol=None):
	@functools.wraps(f)
	def apel(*a, **k):
		if not _lacat.acquire(blocking=threading.current_thread() is not threading.main_thread()):
			return gol
		try:
			if permiteExtensia():
				return f(*a, **k)
			return gol
		finally:
			_lacat.release()
	return apel


def _scriereRama(modul, scrie):
	@functools.wraps(scrie)
	def transfer(*args, **kwargs):
		# Check under the same lock as disconnect. A new monitor can reuse the old USB address.
		if not args and "dev" not in kwargs:
			return scrie(*args, **kwargs)
		dev = args[0] if args else kwargs["dev"]
		if dev is not None and any(dev is getattr(modul, nume, None) for nume in _RAME):
			return scrie(*args, **kwargs)
	return _pazeste(transfer)


def adapteaza(modul):
	"""Contract for the separate version from the feed, without extension import or code."""
	global _extensie
	if getattr(modul, "_hdsStapan", False):
		return
	# References to external API, not implementations taken from the extension.
	puncte = {"writeLCD1": None, "writeLCD2": None, "writeLCD3": None,
		"writeHelligkeit": "", "doDPF": None, "getSamsungDevice": None,
		"getDpfDevice": None, "TFTCheck": None, "SamsungCheck": True,
		"DpfCheck": True, "DpfCheckSerial": None}
	if not all(callable(getattr(modul, n, None)) for n in puncte):
		raise RuntimeError("Contractul extensiei de afisaj s-a schimbat")
	from Components.HdsAfisaj import initConfig
	initConfig()
	alegere()
	for n, gol in puncte.items():
		setattr(modul, n, _pazeste(getattr(modul, n), gol))
	original = modul.LCD4linux.Enable
	activare = type("ActivareCompat", (_Activare, type(original)), {})(original)
	continut = getattr(modul.LCD4linux, "content", None)
	if continut is not None and hasattr(continut, "items"):
		continut.items["Enable"] = activare
	else:
		modul.LCD4linux.Enable = activare
	modul._hdsStapan = True
	_extensie = modul
	sistem = getattr(sys.modules.get("Components.SystemInfo"), "SystemInfo", None)
	if isinstance(sistem, dict):
		sistem["HdsAfisaj"] = True
	if callable(getattr(modul, "RunShell", None)):
		modul.RunShell = _pazeste(modul.RunShell)
	rama = getattr(modul, "Photoframe", None)
	if callable(getattr(rama, "write_jpg2frame", None)):
		scrie = rama.write_jpg2frame
		rama.write_jpg2frame = _scriereRama(modul, scrie) if hasattr(modul, "SamsungDevice") else _pazeste(scrie)
	serviciu = getattr(sys.modules.get("Components.HdsAfisajPagini"), "_serviciu", None)
	if serviciu is not None and alegere() != "imagine":
		schimba(alegere(), forteaza=True)


def _elibereazaExtensia():
	if _extensie is None:
		return
	for i, n in enumerate(_RAME, 1):
		dev = getattr(_extensie, n, None)
		if dev is None:
			continue
		tip = str(getattr(_extensie.LCD4linux, "LCDType%d" % i).value)[:1]
		if tip == "1":
			_extensie.dpf.close(dev)
		else:
			import usb.util
			usb.util.dispose_resources(dev)
		setattr(_extensie, n, None)
	if hasattr(_extensie, "AktHelligkeit"):
		_extensie.AktHelligkeit = []


def schimba(nou, reactor=None, forteaza=False):
	"""Close handles on the worker before allowing the other owner to write."""
	global _tranzitie, _eroare, _generatie
	vechi = alegere()
	if nou == vechi and not _tranzitie and not _eroare and not forteaza:
		return
	if permiteImagine():
		motor = getattr(sys.modules.get("Components.HdsAfisaj"), "_afisaj", None)
		live = getattr(motor, "live", None)
		if live is not None:
			live.aplica("nu")
	_tranzitie, _eroare = True, ""
	_generatie += 1
	nr = _generatie
	if reactor is None:
		from twisted.internet import reactor
	def lucru():
		eroare = ""
		try:
			with _lacat:
				from Components import HdsAfisajPagini as P
				serviciu = getattr(P, "_serviciu", None)
				if serviciu is not None:
					serviciu.lucrator._inchideRame()
				_elibereazaExtensia()
		except Exception as e:
			eroare = type(e).__name__
		reactor.callFromThread(gata, eroare)
	def gata(eroare):
		global _alegere, _tranzitie, _eroare
		if nr != _generatie:
			return
		_eroare = eroare
		if not eroare:
			_alegere = nou
		_tranzitie = False
		from Components import HdsAfisaj as A, HdsAfisajPagini as P
		A.actualizeaza()
		P.actualizeaza()
	reactor.callInThread(lucru)
