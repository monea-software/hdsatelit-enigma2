# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsTimpCautare.py - how long a transponder takes during channel scanning on this receiver, learned from previous scans.
#
# Why: the remaining scan time (Components/ServiceScan.py) was calculated only from the current scan's transponders, so every
# scan started with "calculating" and remembered nothing; the first transponder of each satellite (with antenna rotation)
# was not included in the estimate at all.
#
# What the module does:
#   - remembers seconds per transponder per scan type: key "<type>:<position>:<mode>", with type = sat / cable /
#     terrestrial, orbital position (tenths) only for satellite, mode = network (with NIT, new transponders) or simple;
#   - average is kept as a moving average (newest scan weighs most), capped at MASURATORI_MAX
#     measurements, so an antenna or LNB change is seen after a few scans;
#   - estimate for a key: its measurements; otherwise average of other keys of same type and mode, then same
#     type; without any measurement, starting values PORNIRE_S (assumptions, replaced by first scan);
#   - antenna rotation time between two satellites comes from learned motor speed (Components/HdsMotorViteza.py, via
#     Components/HdsCulegereTotala.secunde_mutare), not from
# here. Storage: /etc/enigma2/hds-cautare-timpi.json, written once at the end of a scan pass, in .nou then
# os.replace. On import, nothing from enigma is touched.
import json
import os
import time
import threading

FISIER = "/etc/enigma2/hds-cautare-timpi.json"
# assumptions before first measured scan (seconds per transponder: tuning, PAT/SDT/NIT tables, and
# transponders without signal, which wait until the end of their time)
PORNIRE_S = {"sat": 6.0, "cablu": 3.0, "terestru": 4.0}
# how much a new measurement weighs against the previous average, when there are already many
MASURATORI_MAX = 40
SECUNDE_MIN = 0.3
SECUNDE_MAX = 120.0
# how many transponders "weigh" the learned values next to those measured in current scan (ServiceScan.py): after
# a few transponders, current scan rhythm counts more
GREUTATE_INVATAT = 2.0
# motor model (matching from learned moves) is taken at most once every so many seconds: estimates are requested
# several times per second, and learned moves change only upon arrival
MODEL_VALABIL_S = 30.0


def jurnal(text):
	print("[HdsTimpCautare] %s" % text)


def cheie(fel, pozitie=None, retea=False):
	"""scan key: sat:192:retea, cable:-:simplu"""
	poz = str(int(pozitie)) if fel == "sat" and pozitie is not None else "-"
	return "%s:%s:%s" % (fel, poz, "retea" if retea else "simplu")


class Timpi(object):
	"""seconds on transponder learned, by key, kept in `fisier`"""

	def __init__(self, fisier=None):
		self.fisier = fisier or FISIER
		self.chei = self._citeste()
		self._scriereLacat = threading.Lock()
		self._scriereAsteapta = None
		self._scrierePornita = False

	def _citeste(self):
		try:
			with open(self.fisier, encoding="utf-8") as f:
				date = json.load(f)
		except (IOError, OSError):
			return {}
		except Exception as e:
			jurnal("fisierul timpilor cautarii e stricat, il ignor: %r" % (e,))
			return {}
		chei = {}
		for k, v in (date.get("chei") or {}).items():
			try:
				s, n = float(v["s"]), int(v["n"])
			except (TypeError, ValueError, KeyError):
				continue
			if SECUNDE_MIN <= s <= SECUNDE_MAX and n > 0:
				chei[str(k)] = {"s": s, "n": min(n, MASURATORI_MAX)}
		return chei

	def scrie(self, chei=None):
		nou = self.fisier + ".nou"
		try:
			with open(nou, "w", encoding="utf-8") as f:
				json.dump({"versiune": 1, "chei": self.chei if chei is None else chei}, f, sort_keys=True)
				f.flush()
				os.fsync(f.fileno())
			os.replace(nou, self.fisier)
			return True
		except Exception as e:
			jurnal("timpii cautarii nu au putut fi scrisi: %r" % (e,))
			try:
				os.remove(nou)
			except OSError:
				pass
			return False

	def scrie_in_fundal(self):
		"""Last snapshot awaits a single writer, without fsync on interface."""
		with self._scriereLacat:
			self._scriereAsteapta = {k: dict(v) for k, v in self.chei.items()}
			if self._scrierePornita:
				return True
			self._scrierePornita = True
			try:
				import _thread
				_thread.start_new_thread(self._scrieFundal, ())
			except RuntimeError:
				self._scrierePornita = False
				jurnal("salvarea timpilor asteapta un fir disponibil")
				return False
		return True

	def _scrieFundal(self):
		while True:
			with self._scriereLacat:
				chei = self._scriereAsteapta
				self._scriereAsteapta = None
				if chei is None:
					self._scrierePornita = False
					return
			self.scrie(chei)

	def estimare(self, k):
		"""(seconds per transponder, source): "measured" (the key itself), "similar" (same type and mode, other satellite,
		or same type), "startup" (no measurement)"""
		v = self.chei.get(k)
		if v:
			return v["s"], "masurat"
		fel, _poz, mod = (k.split(":") + ["", "", ""])[:3]
		for potrivire in (lambda c: c.startswith(fel + ":") and c.endswith(":" + mod), lambda c: c.startswith(fel + ":")):
			alese = [v for c, v in self.chei.items() if potrivire(c)]
			n = sum(v["n"] for v in alese)
			if n:
				return sum(v["s"] * v["n"] for v in alese) / n, "asemanator"
		return PORNIRE_S.get(fel, PORNIRE_S["sat"]), "pornire"

	def invata(self, k, secunde):
		"""measurements of a pass for key `k` (list of seconds per transponder); returns new average or None.
		Does not write to disk (scrie() once, at pass end)."""
		bune = [float(s) for s in secunde if SECUNDE_MIN <= float(s) <= SECUNDE_MAX]
		if not bune:
			return None
		v = self.chei.get(k)
		s, n = (v["s"], v["n"]) if v else (0.0, 0)
		for x in bune:
			n = min(n + 1, MASURATORI_MAX)
			s += (x - s) / n
		self.chei[k] = {"s": round(s, 2), "n": n}
		return self.chei[k]["s"]


_timpi = None


def timpi():
	global _timpi
	if _timpi is None:
		_timpi = Timpi()
	return _timpi


def _culegere():
	try:
		from Components import HdsCulegereTotala as C
	except ImportError:
		import HdsCulegereTotala as C
	return C


_model = [None, 0.0]


def modelMotor():
	"""{t0, speed} from learned motor moves (or their assumptions), kept MODEL_VALABIL_S; None on error"""
	acum = time.monotonic()
	if _model[0] is None or acum - _model[1] > MODEL_VALABIL_S:
		try:
			C = _culegere()
			_model[0], _model[1] = C.Receptor(None).model_motor(), acum
		except Exception as e:
			jurnal("modelul motorului: %r" % (e,))
			return None
	return _model[0]


def secundeMutare(de_la, la, model=None):
	"""how long antenna rotation takes between two orbital positions (tenths), by learned motor speed (or its
	assumptions); 0 on same position; None if uncalculatable. `model` = modelMotor() taken once by caller."""
	if de_la is None or la is None or de_la == la:
		return 0.0
	try:
		model = model or modelMotor()
		if model is None:
			return None
		return float(_culegere().secunde_mutare(de_la, la, model))
	except Exception as e:
		jurnal("durata rotirii: %r" % (e,))
		return None
