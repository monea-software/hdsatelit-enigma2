# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsProcFundal.py: reads from HiSilicon driver files (/proc/msp/..., /proc/hisi/...) made on the main interface
# thread pass through a background thread, like in Components/HdsSunet.py (avplay). On Octagon SF8008 a read
# from /proc/msp remained stuck in the kernel and held the interface until the watchdog stopped it.
#
# read(function, path, *arguments): the module's read function (same result format as before) runs in a daemon
# thread, awaited at most ASTEPTARE_S (a good read from /proc takes under a millisecond); otherwise, it returns what
# was last read for the same path and arguments (None at start = unknown). A read that does not finish in TIMP_S marks
# the driver as "blocked" as long as its thread is still there: no other thread is started (otherwise blocked threads
# would accumulate) and only what is already read is returned. When the read finishes, even late, the driver is no longer
# blocked: a slow read once (during fast channel changes) is not allowed to hold until the interface restarts, because
# then the image list refuses everything ("receiver cannot be verified"). Only one read thread at a time.
# Periodic reads from HdsEcranNegru pass through the worker for other paths as well. We do not extend this rule
# to other module initializations: they do not retry a missing result. For these, standard files keep their
# direct contract. On other threads, the read remains synchronous. Node guarding is done in the worker.
# The file imports nothing from enigma2.

import os
import _thread
import struct
import threading
import time
import types

ASTEPTARE_S = 0.2
TIMP_S = 1.0
# path parts of driver files (and under a test root: <folder>/proc/msp/...)
DRIVER = ("/proc/msp/", "/proc/hisi/")

# Files in /proc/stb that are not read, a single list for the image's Python (Components/HdsHdmiDate.py,
# Components/HdsAsistentaBroker.py); tools/hds-raport.sh.in is in shell and keeps the same list, and the test
# compares them. On HiSilicon, read functions from hi_dvb stop the kernel on some SF8008 boards (proc_audio_*_read,
# proc_video_alpha_read, proc_video_zapmode_read: a new Oops for each file). *_choices lists are read: Components/AVSwitch.py
# reads them at every startup. On any board: *_apply (read can trigger something) and *event* (read can wait).
VIDEO_OPRITE_HISILICON = ("alpha", "zapmode")

_STARE = {"fir": None, "pornit_t": 0.0, "blocat": False, "cale": ""}
_CITITE = {}
_CITITE_LA = {}
_CERERI_MEMO = {}
MEMORARE_S = 1.0
MAX_CERERI_MEMO = 32
MAX_CITITE_MEMO = 256
_LACAT = threading.Lock()
_TREZESTE = threading.Event()
_lucratorPornit = False
_cerereLucrator = None
_generatiiPeriodice = {}


def _jurnal(text):
	print("[HdsProcFundal] %s" % text)


def eDriver(cale):
	"""Route MSP, HiSilicon and native HDMI reads through the worker, including test roots."""
	try:
		c = str(cale).replace("\\", "/")
	except Exception:
		return False
	return c.endswith("/dev/hi_hdmi") or any(d in c for d in DRIVER)


def eHiSilicon(radacina=""):
	"""True on HiSilicon boards: they have /proc/msp. root moves the search into a test folder."""
	return os.path.isdir(os.path.join(radacina or "/", "proc", "msp"))


def nodOprit(cale, hisilicon):
	"""True for a file in /proc/stb that is not read. path: absolute, under a test root, or relative to /proc/stb ("audio/ac3");
	an absolute path from elsewhere is not a node."""
	c = str(cale).replace("\\", "/")
	i = c.find("proc/stb/")
	if i >= 0:
		c = c[i + len("proc/stb/"):]
	elif c.startswith("/"):
		return False
	c = c.strip("/")
	nume = c.rsplit("/", 1)[-1]
	if nume.endswith("_apply") or "event" in nume:
		return True
	if not hisilicon:
		return False
	if c.startswith("audio/"):
		return not nume.endswith("_choices")
	return c.startswith("video/") and nume in VIDEO_OPRITE_HISILICON


def blocat():
	"""True as long as a driver read does not respond for more than TIMP_S."""
	with _LACAT:
		_verificaFirulSubLacat()
		return _STARE["blocat"]


def _verificaFirul():
	with _LACAT:
		_verificaFirulSubLacat()


def _verificaFirulSubLacat():
	# Called only with the lock taken; monotonic time does not jump on clock matching.
	fir = _STARE["fir"]
	if fir is None or not fir.is_alive():
		if _STARE["blocat"]:
			_STARE["blocat"] = False
			_jurnal("citirea lui %s s-a terminat dupa %.1f s: citesc din nou driverul" % (_STARE["cale"], time.monotonic() - _STARE["pornit_t"]))
		return
	if not _STARE["blocat"] and time.monotonic() - _STARE["pornit_t"] > TIMP_S:
		_STARE["blocat"] = True
		_jurnal("citirea lui %s nu raspunde de %.1f s: nu mai citesc driverul cat timp nu se termina"
			% (_STARE["cale"], time.monotonic() - _STARE["pornit_t"]))


def _peFirulPrincipal():
	try:
		return threading.current_thread() is threading.main_thread()
	except AttributeError:
		return isinstance(threading.current_thread(), threading._MainThread)


def _citestePermis(functie, argumente):
	# Only /proc/stb nodes require guarding; we do not confuse a regular file with a relative node.
	cale = str(argumente[0]).replace("\\", "/")
	if "proc/stb/" in cale:
		if nodOprit(cale, False) or (nodOprit(cale, True) and eHiSilicon()):
			return None
	return functie(*argumente)


def _citesteInFir(cheie, functie, argumente, primita=None):
	while True:
		t0 = time.monotonic()
		try:
			date = _citestePermis(functie, argumente)
		except Exception:
			date = None
		durata = time.monotonic() - t0
		if durata > TIMP_S:
			_jurnal("citirea lui %s a durat %.1f s" % (argumente[0] if argumente else "?", durata))
		with _LACAT:
			if primita is not None:
				primita._rezultat = date
				primita = None
			if type(cheie[2]) is tuple:
				if cheie not in _CITITE and len(_CITITE) >= MAX_CITITE_MEMO:
					veche = next(iter(_CITITE))
					_CITITE.pop(veche, None)
					_CITITE_LA.pop(veche, None)
				_CITITE[cheie] = date
				_CITITE_LA[cheie] = time.monotonic()
			_STARE["blocat"] = False
			if not _CERERI_MEMO:
				return
			cheie = next(iter(_CERERI_MEMO))
			functie, argumente = _CERERI_MEMO.pop(cheie)
			_STARE.update(cheie=cheie, cale=str(argumente[0]), pornit_t=time.monotonic())


class _CitireRapida:
	"""A request from the single worker, without Thread.start confirmation on the interface."""
	def __init__(self, cheie, functie, argumente):
		global _lucratorPornit, _cerereLucrator
		self._gata = threading.Event()
		self._rezultat = None
		self._argumente = (cheie, functie, argumente)
		if not _lucratorPornit:
			_thread.start_new_thread(_buclaCitiri, ())
			_lucratorPornit = True
		_cerereLucrator = self
		_TREZESTE.set()

	def _ruleaza(self):
		try:
			_citesteInFir(*self._argumente, primita=self)
		finally:
			self._argumente = None
			self._gata.set()

	def is_alive(self):
		return not self._gata.is_set()

	def join(self, secunde=None):
		self._gata.wait(secunde)


def _buclaCitiri():
	global _cerereLucrator
	# A single thread registered in threading, kept as long as the process lives.
	threading.current_thread().name = "HdsProcFundal"
	while True:
		_TREZESTE.wait()
		with _LACAT:
			cerere, _cerereLucrator = _cerereLucrator, None
			_TREZESTE.clear()
		if cerere is not None:
			try:
				cerere._ruleaza()
			except Exception as eroare:
				_jurnal("citirea pe fir: %s" % type(eroare).__name__)


def citesteMemorat(functie, cale, *argumente):
	"""Repeated converter reads: last result, without expected start/join. Only the
	driver has this contract. The rest and callers from the worker remain synchronous."""
	if not eDriver(cale) or not _peFirulPrincipal():
		return citeste(functie, cale, *argumente)
	return _memorat(functie, cale, argumente)


def citestePeriodic(functie, cale, *argumente):
	"""Callers returning periodically receive the last snapshot, without initial wait."""
	if not _peFirulPrincipal():
		return _citestePermis(functie, (cale,) + argumente)
	modul = getattr(functie, '__module__', '')
	return _memorat(functie, cale, argumente, _generatiiPeriodice.get(modul, 0))


def invalideazaPeriodic(modul):
	"""A new zap cannot receive the result of a read started on the old channel."""
	with _LACAT:
		_generatiiPeriodice[modul] = _generatiiPeriodice.get(modul, 0) + 1
		for tabela in (_CITITE, _CITITE_LA, _CERERI_MEMO):
			for cheie in list(tabela):
				if len(cheie) == 4 and cheie[0] == modul:
					tabela.pop(cheie, None)


class _IdentitateCititor:
	# Strong references prevent reuse of an id while the key is in cache. We do
	# not call __hash__/__eq__ of a callable provided by the caller.
	def __init__(self, functie):
		if type(functie) is types.MethodType:
			self.obiect, self.functie = functie.__self__, functie.__func__
		else:
			self.obiect, self.functie = None, functie

	def __hash__(self):
		return hash((id(self.obiect), id(self.functie)))

	def __eq__(self, alta):
		return type(alta) is _IdentitateCititor and self.obiect is alta.obiect and self.functie is alta.functie


def _fotografieArgumente(argumente):
	"""Key and copy for simple values, exact list/tuple/dict/bytearray. Dict
	order and container aliases are observable by the reader, so they enter the key.
	Arbitrary types, cycles, and requests over 4096 values/32 levels or 64 KiB do
	not have a safe copy contract: internal TypeError, without caller's __hash__,
	__deepcopy__ or repr hooks on the interface. The synchronous contract of
	other calls does not pass through this helper.
	"""
	copiate, active = {}, set()
	buget = [4096, 65536]

	def copiaza(valoare, nivel=0):
		buget[0] -= 1
		if buget[0] < 0 or nivel > 32:
			raise TypeError
		tip = type(valoare)
		if tip in (str, bytes, bytearray):
			buget[1] -= len(valoare) * (4 if tip is str else 1)
		elif tip is int:
			buget[1] -= (valoare.bit_length() + 7) // 8
		if buget[1] < 0:
			raise TypeError
		if tip in (type(None), bool, int, str, bytes):
			return (tip, valoare), valoare
		# NaN has no value equality; the identity of a NaN key in a dict changes
		# the search result. We use the route without memoization.
		if tip in (float, complex) and valoare != valoare:
			raise TypeError
		if tip is float:
			return (tip, struct.pack('!d', valoare)), valoare
		if tip is complex:
			return (tip, struct.pack('!dd', valoare.real, valoare.imag)), valoare
		if tip not in (list, tuple, dict, bytearray):
			raise TypeError(tip)
		ident = id(valoare)
		if ident in active:
			raise TypeError
		if ident in copiate:
			numar, copie = copiate[ident]
			return ('ref', numar), copie
		numar = len(copiate)
		copiate[ident] = (numar, None)
		active.add(ident)
		if tip is bytearray:
			continut = bytes(valoare)
			copie = bytearray(continut)
		elif tip is dict:
			perechi = [(copiaza(k, nivel + 1), copiaza(v, nivel + 1)) for k, v in valoare.items()]
			continut = tuple((k[0], v[0]) for k, v in perechi)
			copie = dict((k[1], v[1]) for k, v in perechi)
		else:
			elemente = [copiaza(v, nivel + 1) for v in valoare]
			continut = tuple(v[0] for v in elemente)
			copie = tip(v[1] for v in elemente)
		active.remove(ident)
		copiate[ident] = (numar, copie)
		return (tip, numar, continut), copie

	try:
		return copiaza(argumente)
	finally:
		# Break the recursive closure's cycle immediately, including failed snapshots.
		del copiaza


def _pregatesteCererea(functie, cale, argumente):
	toate = (cale,) + tuple(argumente)
	try:
		identitate, copie = _fotografieArgumente(toate)
	except TypeError:
		# Compatibility for objects without a copy contract: old loan, but
		# single request, never result in cache or deduplication by
		# path. Only read can receive the result of its own capped wait;
		# periodic callers need simple values for a reusable snapshot.
		identitate, copie = object(), toate
	return (getattr(functie, '__module__', ''), _IdentitateCititor(functie), identitate), copie


def _memorat(functie, cale, argumente, generatie=None):
	cheie, toate = _pregatesteCererea(functie, cale, argumente)
	if generatie is not None:
		cheie += (generatie,)
	with _LACAT:
		_verificaFirulSubLacat()
		acum = time.monotonic()
		if cheie in _CITITE_LA and 0 <= acum - _CITITE_LA[cheie] < MEMORARE_S:
			return _CITITE.get(cheie)
		fir = _STARE["fir"]
		if fir is None or not fir.is_alive():
			_CERERI_MEMO.pop(cheie, None)
			try:
				_STARE.update(pornit_t=acum, cale=str(cale), cheie=cheie)
				_STARE["fir"] = _CitireRapida(cheie, functie, toate)
			except Exception:
				_STARE.update(fir=None, blocat=False)
		elif cheie != _STARE.get("cheie") and len(_CERERI_MEMO) < MAX_CERERI_MEMO:
			_CERERI_MEMO[cheie] = (functie, toate)
		return _CITITE.get(cheie)


def citeste(functie, cale, *argumente):
	"""Driver and periodic HdsEcranNegru reads: background on the interface, waited at most ASTEPTARE_S.
	On busy, last result or None. The rest keep the existing synchronous contract."""
	toate = (cale,) + tuple(argumente)
	if not eDriver(cale) and getattr(functie, "__module__", "") != "Components.HdsEcranNegru":
		return functie(*toate)
	if not _peFirulPrincipal():
		return _citestePermis(functie, toate)
	cheie, toate = _pregatesteCererea(functie, cale, argumente)
	nou = None
	with _LACAT:
		_verificaFirulSubLacat()
		if not _STARE["blocat"]:
			fir = _STARE["fir"]
			if fir is None or not fir.is_alive():
				try:
					nou = _CitireRapida(cheie, functie, toate)
					_STARE["fir"], _STARE["pornit_t"], _STARE["cale"] = nou, time.monotonic(), str(cale)
					_STARE["cheie"] = cheie
				except Exception:
					_STARE.update({"fir": None, "pornit_t": 0.0, "blocat": False, "cale": ""})
					nou = None
	# Neither the reader nor its wait hold the result lock.
	if nou is not None:
		nou.join(ASTEPTARE_S)
		_verificaFirul()
	with _LACAT:
		return nou._rezultat if nou is not None and type(cheie[2]) is not tuple else _CITITE.get(cheie)
