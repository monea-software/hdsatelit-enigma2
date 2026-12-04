# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsProcFundal.py: citirile din fisierele driverului HiSilicon (/proc/msp/..., /proc/hisi/...) facute pe firul
# principal al interfetei trec printr-un fir de fundal, ca la Components/HdsSunet.py (avplay). Pe Octagon SF8008 o
# citire din /proc/msp a ramas blocata in nucleu si a tinut interfata pe loc pana a oprit-o paznicul.
#
# citeste(functie, cale, *argumente): functia de citire a modulului (aceeasi forma a rezultatului ca pana acum) se
# ruleaza intr-un fir daemon, asteptat cel mult ASTEPTARE_S (o citire buna din /proc ia sub o milisecunda); altfel se
# intoarce ce s-a citit ultima data pentru aceeasi cale si aceleasi argumente (None la inceput = nu se stie). O citire
# care nu se termina in TIMP_S marcheaza driverul "blocat" cat timp firul ei e tot acolo: nu se mai porneste niciun fir
# (altfel s-ar strange fire blocate) si se intoarce numai ce e citit deja. Cand citirea se termina, chiar tarziu, driverul
# nu mai e blocat: o citire lenta o data (la schimbari repezi de canal) nu are voie sa tina pana la repornirea interfetei,
# ca atunci lista imaginilor refuza tot ("receptorul nu se poate verifica"). Un singur fir de citire odata.
# Citirile periodice din HdsEcranNegru trec prin lucrator si pentru celelalte cai. Nu extindem aceasta regula la
# initializarile celorlalte module: ele nu reincearca un rezultat lipsa. Pentru acestea, fisierele obisnuite isi
# pastreaza contractul direct. Pe alte fire citirea ramane sincrona. Paza nodurilor se face in lucrator.
# Fisierul nu importa nimic din enigma2.

import os
import _thread
import threading
import time

ASTEPTARE_S = 0.2
TIMP_S = 1.0
# partile de cale ale fisierelor driverului (si sub o radacina de proba: <dosar>/proc/msp/...)
DRIVER = ("/proc/msp/", "/proc/hisi/")

# Fisierele din /proc/stb care nu se citesc, o singura lista pentru Python-ul imaginii (Components/HdsHdmiDate.py,
# Components/HdsAsistentaBroker.py); tools/hds-raport.sh.in e in shell si tine aceeasi lista, iar proba le compara.
# Pe HiSilicon functiile de citire din hi_dvb opresc nucleul pe unele placi SF8008 (proc_audio_*_read, proc_video_alpha_read,
# proc_video_zapmode_read: un Oops nou la fiecare fisier). Listele *_choices se citesc: Components/AVSwitch.py le citeste la
# fiecare pornire. Pe orice placa: *_apply (citirea poate declansa ceva) si *event* (citirea poate astepta).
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
	"""True pentru un fisier al driverului (/proc/msp, /proc/hisi), si sub o radacina de proba."""
	try:
		c = str(cale).replace("\\", "/")
	except Exception:
		return False
	return any(d in c for d in DRIVER)


def eHiSilicon(radacina=""):
	"""True pe placile HiSilicon: au /proc/msp. radacina muta cautarea intr-un dosar de proba."""
	return os.path.isdir(os.path.join(radacina or "/", "proc", "msp"))


def nodOprit(cale, hisilicon):
	"""True pentru un fisier din /proc/stb care nu se citeste. cale: absoluta, sub o radacina de proba sau relativa la /proc/stb
	("audio/ac3"); o cale absoluta din alta parte nu e un nod."""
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
	"""True cat timp o citire a driverului nu raspunde de mai mult de TIMP_S."""
	with _LACAT:
		_verificaFirulSubLacat()
		return _STARE["blocat"]


def _verificaFirul():
	with _LACAT:
		_verificaFirulSubLacat()


def _verificaFirulSubLacat():
	# Apelat numai cu lacatul luat; timpul monoton nu sare la potrivirea ceasului.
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
	# Numai nodurile /proc/stb cer paza; nu confundam un fisier obisnuit cu un nod relativ.
	cale = str(argumente[0]).replace("\\", "/")
	if "proc/stb/" in cale:
		if nodOprit(cale, False) or (nodOprit(cale, True) and eHiSilicon()):
			return None
	return functie(*argumente)


def _citesteInFir(cheie, functie, argumente):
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
	"""O cerere a lucratorului unic, fara confirmarea Thread.start pe interfata."""
	def __init__(self, cheie, functie, argumente):
		global _lucratorPornit, _cerereLucrator
		self._gata = threading.Event()
		self._argumente = (cheie, functie, argumente)
		if not _lucratorPornit:
			_thread.start_new_thread(_buclaCitiri, ())
			_lucratorPornit = True
		_cerereLucrator = self
		_TREZESTE.set()

	def _ruleaza(self):
		try:
			_citesteInFir(*self._argumente)
		finally:
			self._argumente = None
			self._gata.set()

	def is_alive(self):
		return not self._gata.is_set()

	def join(self, secunde=None):
		self._gata.wait(secunde)


def _buclaCitiri():
	global _cerereLucrator
	# Un singur fir inregistrat in threading, pastrat cat traieste procesul.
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
	"""Citiri repetate ale convertoarelor: ultimul rezultat, fara start/join asteptat.
	Numai driverul are acest contract. Restul si apelantii de pe lucrator raman sincroni."""
	if not eDriver(cale) or not _peFirulPrincipal():
		return citeste(functie, cale, *argumente)
	return _memorat(functie, cale, argumente)


def citestePeriodic(functie, cale, *argumente):
	"""Apelantii care revin periodic primesc ultima fotografie, fara asteptare initiala."""
	if not _peFirulPrincipal():
		return _citestePermis(functie, (cale,) + argumente)
	modul = getattr(functie, '__module__', '')
	return _memorat(functie, cale, argumente, _generatiiPeriodice.get(modul, 0))


def invalideazaPeriodic(modul):
	"""Un zap nou nu poate primi rezultatul unei citiri incepute pe canalul vechi."""
	with _LACAT:
		_generatiiPeriodice[modul] = _generatiiPeriodice.get(modul, 0) + 1
		for tabela in (_CITITE, _CITITE_LA, _CERERI_MEMO):
			for cheie in list(tabela):
				if len(cheie) == 4 and cheie[0] == modul:
					tabela.pop(cheie, None)


def _memorat(functie, cale, argumente, generatie=None):
	toate = (cale,) + tuple(argumente)
	cheie = (getattr(functie, "__module__", ""), getattr(functie, "__name__", ""), toate)
	try:
		hash(cheie)
	except TypeError:
		cheie = (getattr(functie, "__module__", ""), getattr(functie, "__name__", ""), str(cale)) if generatie is not None else (getattr(functie, "__name__", ""), str(cale))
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
	"""Driverul si citirile periodice HdsEcranNegru: fundal pe interfata, asteptat cel mult ASTEPTARE_S.
	La ocupare, ultimul rezultat sau None. Restul pastreaza contractul sincron existent."""
	toate = (cale,) + tuple(argumente)
	if not eDriver(cale) and getattr(functie, "__module__", "") != "Components.HdsEcranNegru":
		return functie(*toate)
	if not _peFirulPrincipal():
		return _citestePermis(functie, toate)
	try:
		cheie = (getattr(functie, "__module__", ""), getattr(functie, "__name__", ""), toate)
		hash(cheie)
	except TypeError:
		cheie = (getattr(functie, "__name__", ""), str(cale))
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
	# Nici cititorul, nici asteptarea lui nu tin lacatul rezultatelor.
	if nou is not None:
		nou.join(ASTEPTARE_S)
		_verificaFirul()
	with _LACAT:
		return _CITITE.get(cheie)
