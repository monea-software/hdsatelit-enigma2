# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsAccesCanale - FTA or encrypted, remembered per channel, for the bottom bar, large bar, and detailed display.
#
# Nothing appears on screen until the channel status is known; then FTA or encrypted, after analysis. A status found during
# a previous viewing is shown immediately.
#
# CAUSE: until the PMT arrives, the kernel returns sIsCrypted = -1 (lib/service/servicedvb.cpp, getInfo), and the converter
# considered "not encrypted" = FTA. Now there are three states: unknown (nothing on screen), "fta", "encrypted". What the analysis
# finds (sIsCrypted 0/1 or the CAIDs from the PMT) is shown immediately and remembered here; at zap, until the analysis arrives,
# the remembered status is shown, and without it, nothing. The current status always overrides the remembered
# one. The current status calculation resides in Components/Converter/HdsCommon.py (Reader.acces), which also runs on other images:
# there, without this module, nothing is remembered, but FTA is still no longer shown before analysis.
#
# THE FILE: /etc/enigma2/hds_acces_canale.json, {"v": 1, "c": {key: "f" | "c"}}, the key from
# HdsIndexCanale.cheie_din_ref ("sid:ns:tsid:onid"), at most MAX_CANALE (oldest go first). Written atomically (temporary
# + fsync + os.replace), only when something changed, at most once every INTARZIERE_S (like the track database).
# Does not depend on the "Read tracks on viewing" setting: it is only what was seen on
# screen. A file that could not be read is not overwritten (Components/HdsFisierSigur.py): read error = read-only
# until a good read (memory is then merged over the file); corrupted JSON = set aside as .corrupted-AAAALLZZ
# before the first write.
#
# SINGLE DATABASE: memory() now gives the MemorieBaza adapter over Components/HdsBazaCanale.py (ca group); there,
# access is noted only by the unified collector (Components/HdsCulegereCanale.py), after PMT. The Memory class and the file
# above remain for migration (read without write) and for the case where the single database does not load.
#
# THE TOP PART IS CLEAN (no enigma): tests on PC in
# test_acces_canale.py.

from __future__ import absolute_import

import json
import os

try:
	from Components import HdsIndexCanale as _X
	from Components import HdsFisierSigur as _S
except ImportError:  # on PC, in tests, Components is actually the module folder.
	import HdsIndexCanale as _X
	import HdsFisierSigur as _S

CALE = "/etc/enigma2/hds_acces_canale.json"
VERSIUNE = 1
MAX_CANALE = 20000
MAX_OCTETI = 2 * 1024 * 1024
INTARZIERE_S = 30

FTA = "fta"
CRIPTAT = "criptat"
STARI = (FTA, CRIPTAT)
_COD = {FTA: "f", CRIPTAT: "c"}
_STARE = {"f": FTA, "c": CRIPTAT}


def _jurnal(text):
	print("[HdsAccesCanale] %s" % text)


def cheie(ref_text):
	"""DVB channel key ("sid:ns:tsid:onid") or None (recordings, files, network streams)."""
	try:
		k = _X.cheie_din_ref(ref_text)
	except Exception:
		return None
	return k if k and k.count(":") == 3 else None


def _programatorEnigma(functie, secunde):
	"""A single call, after `secunde`, on thread enigma2 (eTimer); on PC it does not exist, so None."""
	try:
		from enigma import eTimer
	except ImportError:
		return None
	t = eTimer()
	t.callback.append(functie)
	t.start(int(secunde * 1000), True)
	return t


class Memorie(object):
	"""Remembered channel state. `schedule(function, seconds)` schedules the write for later (default is eTimer); when it
	returns None, the write happens immediately."""

	def __init__(self, cale=CALE, programeaza=None, monoton=None, ceas=None):
		self.cale = cale
		self._programeaza = programeaza or _programatorEnigma
		self._date = None
		self._murdar = False
		self._cronometru = None
		self.fisier = _S.FisierJson(cale, MAX_OCTETI, VERSIUNE, jurnal=_jurnal, monoton=monoton, ceas=ceas)

	def _citeste(self):
		"""-> {key: code}; empty also on failed read (its state remains in self.file)."""
		date = {}
		obiect = self.fisier.citeste()
		if obiect is None:
			return date
		canale = obiect.get("c")
		if not isinstance(canale, dict):
			self.fisier.stricat("\"c\" nu e un obiect")
			return date
		for k, v in canale.items():
			if isinstance(k, str) and 0 < len(k) <= 40 and v in _STARE:
				date[k] = v
		while len(date) > MAX_CANALE:
			del date[next(iter(date))]
		return date

	def _reciteste(self):
		"""A new read; only if successful, what was found in memory is merged over the file."""
		disc = self._citeste()
		if self.fisier.stare == _S.CITIT:
			self._date = _S.uneste_peste(disc, self._date or {}, MAX_CANALE)

	def _toate(self):
		if self._date is None:
			self._date = self._citeste()
		elif self.fisier.la_timp():
			self._reciteste()
		return self._date

	def stare(self, cheie_canal):
		""""fta", "encrypted" or None (unknown)."""
		if not cheie_canal:
			return None
		return _STARE.get(self._toate().get(cheie_canal))

	def numar(self):
		return len(self._toate())

	def toate(self):
		"""{key: "fta" | "encrypted"}, a copy (for migration to the unique base)."""
		return dict((k, _STARE[v]) for k, v in self._toate().items())

	def noteaza(self, cheie_canal, stare):
		"""Remembers the state found now. -> True if something changed."""
		if not cheie_canal or stare not in _COD:
			return False
		date = self._toate()
		cod = _COD[stare]
		if date.get(cheie_canal) == cod:
			return False
		date.pop(cheie_canal, None)
		date[cheie_canal] = cod           # At the end: oldest go first when the list is full.
		while len(date) > MAX_CANALE:
			del date[next(iter(date))]
		self._murdar = True
		self._programeazaScrierea()
		return True

	def _programeazaScrierea(self):
		if self._cronometru is not None:
			return
		try:
			self._cronometru = self._programeaza(self._laTimp, INTARZIERE_S)
		except Exception as eroare:
			_jurnal("nu pot programa scrierea: %s" % eroare)
			self._cronometru = None
		if self._cronometru is None:
			self.salveaza()

	def _laTimp(self):
		self._cronometru = None
		self.salveaza()

	def salveaza(self):
		"""Writes the file, atomically, if something changed. -> True if it wrote."""
		if not self._murdar:
			return False
		if not self.fisier.poate_scrie(self._reciteste):
			return False
		text = json.dumps({"v": VERSIUNE, "c": self._toate()}, separators=(",", ":"), sort_keys=False)
		temporar = self.cale + ".nou"
		try:
			dosar = os.path.dirname(self.cale)
			if dosar and not os.path.isdir(dosar):
				os.makedirs(dosar)
			with open(temporar, "wb") as f:
				f.write(text.encode("utf-8"))
				f.flush()
				os.fsync(f.fileno())
			os.replace(temporar, self.cale)
			self.fisier.scris()
		except (IOError, OSError) as eroare:
			_jurnal("nu pot scrie %s: %s" % (self.cale, eroare))
			try:
				os.remove(temporar)
			except OSError:
				pass
			return False
		self._murdar = False
		return True


def _stare_din_rand(rec):
	ca = rec.get("ca") if rec else None
	if isinstance(ca, list) and ca and ca[0] in (0, 1) and not isinstance(ca[0], bool):
		return CRIPTAT if ca[0] == 1 else FTA
	return None


# While unified collection (Components/HdsCulegereCanale.py) is running, access is noted only by it, after PMT; noting from
# display would incorrectly count a CAID from lamedb as verified before the PMT.
_NOTARE = {"din_afisaj": True}


def lasa_notarea_culegerii():
	"""Called by unified collection at boot: from now on, access is noted only by it."""
	_NOTARE["din_afisaj"] = False


class MemorieBaza(object):
	"""Memory adapter over the unique base (Components/HdsBazaCanale.py, ca group), with the same methods as Memory: state
	is read from the base, row unpacked only on demand; note writes ca group only when unified collection is not running.
	Disk write belongs to the base (threshold, standby, shutdown)."""

	def __init__(self, B, b=None):
		self._B = B
		self._b = b
		self._vedere = None

	def _baza(self):
		if self._b is None:
			self._b = self._B.baza()
		return self._b

	def _privire(self):
		if self._vedere is None:
			self._vedere = self._B.Vedere(self._baza(), _stare_din_rand, ("ca",), ("ca",))
		return self._vedere

	def stare(self, cheie_canal):
		""""fta", "encrypted" or None (unknown)."""
		if not cheie_canal:
			return None
		return self._privire().get(cheie_canal)

	def numar(self):
		return len(self._privire())

	def toate(self):
		return dict(self._privire().items())

	def noteaza(self, cheie_canal, stare):
		"""-> True if the base changed. Nothing while unified collection is running (it notes access after PMT)."""
		if not cheie_canal or stare not in _COD or not _NOTARE["din_afisaj"]:
			return False
		return self._baza().actualizeaza(cheie_canal, {"ca": [1 if stare == CRIPTAT else 0, []]}, "v")

	def salveaza(self):
		return self._baza().salveaza(self._B.PRAG)


_MEMORIE = []


def memorie():
	"""Process memory: adapter over the unique base; old memory (previous file) only if the unique base does
	not load."""
	if not _MEMORIE:
		try:
			try:
				from Components import HdsBazaCanale as B
			except ImportError:  # on PC, in tests, Components is actually the module folder.
				import HdsBazaCanale as B
			_MEMORIE.append(MemorieBaza(B))
		except Exception as e:
			_jurnal("baza unica: %s; memoria de dinainte" % e)
			_MEMORIE.append(Memorie())
	return _MEMORIE[0]


def acces(ref_text, acum):
	"""Display state for channel `ref_text`: `acum` ("fta"/"encrypted", found from PMT), remembered on the spot; and when
	`acum` is None (analysis hasn't arrived yet), the remembered state or None (nothing on screen)."""
	k = cheie(ref_text)
	m = memorie()
	if acum in STARI:
		if k:
			m.noteaza(k, acum)
		return acum
	return m.stare(k) if k else None
