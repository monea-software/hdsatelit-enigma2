# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Signal history on positions and transponders: for each satellite position and each transponder, date
of the first and last signal caught by this receiver, number of days caught, and best quality.

Used by "Update tracks" (Components/HdsPisteCanale.py: query for positions where the receiver never
caught a signal), motor screen (Screens/HdsDishMotor.py: last signal on target position), satellite
list, and web page (/api/history-signal, HdsWebControl/istoric_semnal_web.py).

FILE: /etc/enigma2/hds_istoric_semnal.json, ASCII only:
  {"type": "hds-istoric-semnal", "v": 1, "written":
   <seconds>, "tp": {"ns:tsid:onid": [first, last, days,
   quality, snr]}, "pos": {"192": [first, last, days,
  quality, snr]}} first / last: seconds of first and last signal; days: number of calendar days caught (once
  per day, not per channel change, so file does not grow over years); quality: best, in percent (-1 = unknown);
  snr: best signal/noise ratio, in tenths of dB (-1 = unknown). Transponder key is from Components/HdsBazaCanale.py
  ("ns:tsid:onid", hex, no leading zeros); position is in tenths of a degree (ns >> 16, 192 = 19.2 degrees
  East), only for satellite (cable and terrestrial have only transponders).
  Size: ~45 bytes per transponder; MAX_TP transponders and MAX_OCTETI limit (transponder with oldest
  last signal leaves).

WRITING (rare, to avoid wear on stick and flash memory): atomic (.nou, fsync, os.replace), on a separate
thread (snapshot taken on caller thread, no serialization there). First catch of a transponder or position
is written within at most SCRIERE_NOU_S (a scan or full pass = one write); the rest (last day, days, better
quality) at most once per calendar day; at interface shutdown and before backup only what is unwritten.
An unset clock (before 2026) records nothing.

READING: once, at first use. Missing file = empty history; corrupted JSON = set aside as .stricat-YYYYMMDD,
then empty history; read error, higher v, or file too large = read-only (no overwriting).

WHO RECORDS: listener on navigation (Tracker: zap, detailed scan, track collection) and any scan, at the
end of each pass (Components/ServiceScan.py -> noteaza_scanarea: transponders the tuner tuned to, from
getScannedTransponders; one write per scan), plus DVB-T2 / DAB+ scan via satellite (position only).

ORIGIN OF POSITIONS (/etc/enigma2/hds_origine_pozitii.json, ASCII only, written atomically):
  {"type": "hds-origine-pozitii", "v": 1, "written": <seconds>, "brought": {"300": [seconds,
  "import"]}} satellite positions whose channels entered the list without scanning on this receiver:
  import (Components/HdsImportSurse.py, screen, web page and first boot) and list packages
  (Components/DreamInfoHandler.mergeServices). Only NEW positions in the list are noted (those that were already there
  remain as they were: scanned here or unknown) and positions no longer in the list are removed. The sign in the Satellites
  list, on the channel page and the question before "Update tracks" (aduse_fara_semnal) concern ONLY positions brought
  this way for which the receiver has never received a signal; a position with unknown origin (e.g., scanned before
  history) receives no sign. The settings copy (Components/HdsCopieSetari.py) restores everything in etc/enigma2,
  therefore this copy file as well; a copy made by import (hds-backup-setari-*) also has it, and the import return
  restores it.

TOP PART IS CLEAN (no enigma): tested on PC (tests/test_istoric_semnal.py, tests/test_semnal_scanare.py).
Navigation listener (Tracker) receives events, clock, and service from outside."""

from __future__ import absolute_import

import errno
import json
import os
import threading
import time

CALE = "/etc/enigma2/hds_istoric_semnal.json"
FEL = "hds-istoric-semnal"
VERSIUNE = 1
MAX_TP = 20000
MAX_POZ = 3600
MAX_OCTETI = 2 * 1024 * 1024
DATA_MIN = 1767225600            # beginning of 2026 (UTC): an older clock is not set
SCRIERE_NOU_S = 120              # first catch: written within at most this
ESECURI_MAX = 3                  # failed consecutive writes after which history remains only in memory
VERIFICARE_MS = 2000             # after evTunedIn, tuner status read once
POZ_CABLU = 0xFFFF
POZ_TERESTRU = 0xEEEE
SISTEM_SATELIT = 0               # iDVBFrontend.feSatellite, first field from getScannedTransponders

CALE_LAMEDB = "/etc/enigma2/lamedb"
CALE_ORIGINE = "/etc/enigma2/hds_origine_pozitii.json"
NUME_ORIGINE = "hds_origine_pozitii.json"
FEL_ORIGINE = "hds-origine-pozitii"
VERSIUNE_ORIGINE = 1
MAX_OCTETI_ORIGINE = 256 * 1024
MAX_LAMEDB = 64 * 1024 * 1024    # a larger channel list is not read for positions


def _(text):
	"""Image translation (builtins._ set by Components/Language.py); on PC, text as is."""
	try:
		import builtins
		f = builtins.__dict__.get("_")
	except Exception:
		f = None
	if f is None or f is _:
		return text
	return f(text)


def ngettext(unu, multe, n):
	"""Translated plural (Components/HdsPlural.ngettext); on PC, Romanian form (singular with letters comes from ro.po)."""
	try:
		from Components.HdsPlural import ngettext as plural
	except ImportError:
		try:
			from HdsPlural import ngettext as plural
		except ImportError:
			plural = None
	if plural is not None:
		try:
			return plural(unu, multe, n)
		except Exception:
			pass
	return unu if n == 1 else multe


def _jurnal(text):
	try:
		print("[HdsIstoricSemnal] %s" % text)
	except Exception:
		pass


# ------------------------------------------------------------------ keys and values

def cheie_tp(ns, tsid, onid):
	"""-> "ns:tsid:onid" (hex, lowercase, no leading zeros), as in channel database."""
	return "%x:%x:%x" % (ns & 0xFFFFFFFF, tsid & 0xFFFF, onid & 0xFFFF)


def pozitie_din_ns(ns):
	"""DVB namespace -> satellite position in tenths (0-3599), or None (cable, terrestrial, other)."""
	try:
		p = (int(ns) >> 16) & 0xFFFF
	except (TypeError, ValueError):
		return None
	return p if 0 <= p < 3600 else None


def din_ref(ref):
	"""Service reference (text) -> (ns, tsid, onid) or None (stream, empty or corrupted reference)."""
	if not ref:
		return None
	parti = str(ref).split(":")
	if len(parti) < 10 or (len(parti) > 10 and parti[10]):
		return None
	try:
		if int(parti[0]) != 1:
			return None
		tsid, onid, ns = int(parti[4], 16), int(parti[5], 16), int(parti[6], 16)
	except ValueError:
		return None
	if not ns and not tsid and not onid:
		return None
	return ns, tsid, onid


def _intreg(v, mic, mare):
	if isinstance(v, bool) or not isinstance(v, (int, float)) or v != v:
		return None
	v = int(v)
	return v if mic <= v <= mare else None


def curata_intrare(v, acum=None):
	"""An entry from file -> [first, last, days, quality, snr] or None (bad format, dates outside window)."""
	if not isinstance(v, list) or len(v) != 5:
		return None
	acum = int(acum if acum is not None else time.time())
	# clock not yet set (boot without network): no top margin, otherwise all history would be discarded
	sus = acum + 86400 if acum >= DATA_MIN else 2 ** 31
	prima, ultima = _intreg(v[0], DATA_MIN, sus), _intreg(v[1], DATA_MIN, sus)
	zile = _intreg(v[2], 1, 10 ** 6)
	cal, snr = _intreg(v[3], -1, 100), _intreg(v[4], -1, 10000)
	if None in (prima, ultima, zile, cal, snr) or ultima < prima:
		return None
	return [prima, ultima, zile, cal, snr]


def _zi(t):
	"""Local calendar day of a moment (YYYYMMDD, number)."""
	z = time.localtime(t)
	return z.tm_year * 10000 + z.tm_mon * 100 + z.tm_mday


def calitate_din_stare(d):
	"""getFrontendStatus() dictionary -> (caught, quality %, snr tenths dB); quality and snr -1 when unknown."""
	if not isinstance(d, dict) or not d:
		return False, -1, -1
	stare = str(d.get("tuner_state") or "").upper()
	if stare:
		prins = stare == "LOCKED"
	else:
		prins = bool(d.get("tuner_locked"))
	cal = d.get("tuner_signal_quality")
	# same percentage as the bar on TV and antenna page (HdsWebControl/scanare_web.py, percentage)
	cal = -1 if _intreg(cal, 0, 65535) is None else max(0, min(100, int(cal) * 100 // 65536))
	snr = d.get("tuner_signal_quality_db")
	# kernel gives hundredths of dB (0x12345678 = unknown)
	snr = -1 if _intreg(snr, 0, 100000) is None else int(round(int(snr) / 10.0))
	return prins, cal, min(snr, 10000)


def _uneste(vechi, acum, cal, snr):
	"""Entry after a new lock -> (entry, change: None / "new" / "day" / "mai_bun")."""
	if vechi is None:
		return [acum, acum, 1, cal, snr], "nou"
	prima, ultima, zile, c0, s0 = vechi
	schimbare = None
	if _zi(acum) != _zi(ultima) and acum > ultima:
		ultima, zile = acum, zile + 1
		schimbare = "zi"
	if acum < prima:
		prima = acum
		schimbare = schimbare or "zi"
	if cal > c0 or snr > s0:
		c0, s0 = max(c0, cal), max(s0, snr)
		schimbare = schimbare or "mai_bun"
	if schimbare is None:
		return vechi, None
	return [prima, ultima, zile, c0, s0], schimbare


# ------------------------------------------------------------------ history

class Istoric(object):
	"""History in memory, with rare disk writing. clock: current seconds (time.time); thread: function(work) that starts
	writing (implicitly a new thread; in tests, immediate)."""

	def __init__(self, cale=CALE, ceas=None, fir=None):
		self.cale = cale
		self.ceas = ceas or time.time
		self.fir = fir
		self.tp = {}
		self.poz = {}
		self.numai_citire = False
		self.oprit = False
		self.incarcat = False
		self.citit = False           # file was missing or read entirely: what is not in history was truly never caught
		self.notari_scanare = 0      # transponders and positions noted from scans (log, tests)
		self.versiune = 0            # increases with every change in memory
		self.versiune_scrisa = 0
		self.nou = False             # a first unwritten catch
		self.zi_scrisa = None        # date of last write
		self.termen_nou = None       # when the first catch must be written
		self._lacat = threading.Lock()
		self._lacatCitire = threading.Lock()
		self._citirePornita = False
		self.scrieri = 0
		self.esecuri = 0             # consecutive failed writes (ESECURI_MAX = read-only)

	# ---- reading

	def incarca(self):
		"""File reading, only once (and when incarca_in_fundal starts it: whoever comes in the meantime waits)."""
		if self.incarcat:
			return
		with self._lacatCitire:
			if self.incarcat:
				return
			try:
				self._incarca()
			finally:
				self.incarcat = True

	def incarca_in_fundal(self):
		"""At startup: reading on a thread (a large history of thousands of transponders requires a few tenths of a second
		on the receiver), so the first note on the interface thread finds it ready."""
		if self.incarcat or self._citirePornita:
			return
		self._citirePornita = True
		def citeste():
			try:
				self.incarca()
			finally:
				self._citirePornita = False
		try:
			import _thread
			_thread.start_new_thread(citeste, ())
		except RuntimeError:
			self._citirePornita = False
			_jurnal("citirea istoricului asteapta un fir disponibil")

	def _incarca(self):
		try:
			with open(self.cale, "rb") as f:
				date = f.read(MAX_OCTETI + 1)
		except (IOError, OSError) as e:
			if getattr(e, "errno", None) != errno.ENOENT:
				_jurnal("citire: %s; numai citire" % e)
				self.numai_citire = True
			else:
				self.citit = True
			return
		if len(date) > MAX_OCTETI:
			_jurnal("fisier prea mare; numai citire")
			self.numai_citire = True
			return
		try:
			d = json.loads(date.decode("utf-8"))
		except (ValueError, UnicodeDecodeError, RecursionError):
			self._deoparte()
			return
		if not isinstance(d, dict) or d.get("fel") != FEL:
			self._deoparte()
			return
		v = d.get("v")
		if not isinstance(v, int) or v > VERSIUNE:
			_jurnal("versiune %r; numai citire" % (v,))
			self.numai_citire = True
			return
		acum = self.ceas()
		for nume, tinta, maxim in (("tp", self.tp, MAX_TP), ("poz", self.poz, MAX_POZ)):
			sursa = d.get(nume)
			if not isinstance(sursa, dict):
				continue
			for k, val in sursa.items():
				if len(tinta) >= maxim:
					break
				if not isinstance(k, str) or len(k) > 32:
					continue
				if nume == "poz":
					p = _intreg(int(k) if k.isdigit() else None, 0, 3599)
					if p is None:
						continue
					k = p
				c = curata_intrare(val, acum)
				if c is not None:
					tinta[k] = c
		scris = d.get("scris")
		if _intreg(scris, DATA_MIN, int(acum) + 86400) is not None:
			self.zi_scrisa = _zi(scris)
		self.citit = True

	def _deoparte(self):
		"""Corrupted JSON: set aside (hard link, file remains in place until first write), empty history."""
		tinta = "%s.stricat-%s" % (self.cale, time.strftime("%Y%m%d"))
		try:
			if not os.path.exists(tinta):
				os.link(self.cale, tinta)
			_jurnal("fisier stricat, pus deoparte: %s" % tinta)
		except OSError as e:
			_jurnal("fisier stricat, nu s-a putut pune deoparte (%s); numai citire" % e)
			self.numai_citire = True

	# ---- notation

	def noteaza(self, ns, tsid, onid, calitate=-1, snr=-1, acum=None):
		"""A signal caught on a transponder. -> True if something changed in memory. Do not discard."""
		try:
			k = cheie_tp(ns, tsid, onid)
		except Exception as e:
			_jurnal("noteaza: %s" % e)
			return False
		return self._noteaza(k, pozitie_din_ns(ns), calitate, snr, acum, "noteaza")

	def noteaza_pozitie(self, poz, calitate=-1, snr=-1, acum=None):
		"""Signal caught on a satellite position without transponder key (tuner tuned, but transponder gave no
		tables: DVB-T2 / DAB+ scan via satellite, a transponder without PAT/SDT). -> True if something changed."""
		p = _intreg(poz, 0, 3599)
		if p is None:
			return False
		return self._noteaza(None, p, calitate, snr, acum, "noteaza_pozitie")

	def _noteaza(self, k, poz, calitate, snr, acum, nume):
		try:
			self.incarca()
			acum = int(self.ceas() if acum is None else acum)
			if acum < DATA_MIN:
				return False
			cal = _intreg(calitate, -1, 100)
			cal = -1 if cal is None else cal
			s = _intreg(snr, -1, 10000)
			s = -1 if s is None else s
			schimbat = False
			for tinta, cheie, maxim in ((self.tp, k, MAX_TP), (self.poz, poz, MAX_POZ)):
				if cheie is None:
					continue
				vechi = tinta.get(cheie)
				if vechi is None and len(tinta) >= maxim:
					self._scoateCelMaiVechi(tinta)
				nou, schimbare = _uneste(vechi, acum, cal, s)
				if schimbare is None:
					continue
				tinta[cheie] = nou
				schimbat = True
				if schimbare == "nou":
					self.nou = True
			if schimbat:
				self.versiune += 1
				if self.nou and self.termen_nou is None:
					self.termen_nou = acum + SCRIERE_NOU_S
			return schimbat
		except Exception as e:
			_jurnal("%s: %s" % (nume, e))
			return False

	def noteaza_ref(self, ref, calitate=-1, snr=-1, acum=None):
		t = din_ref(ref)
		if t is None:
			return False
		return self.noteaza(t[0], t[1], t[2], calitate, snr, acum)

	@staticmethod
	def _scoateCelMaiVechi(tinta):
		k = min(tinta, key=lambda c: tinta[c][1])
		del tinta[k]

	# ---- writing

	def murdar(self):
		return self.versiune != self.versiune_scrisa

	def trebuie_scris(self, acum=None):
		"""First catch after SCRIERE_NOU_S; the rest only on a different day than the last write."""
		if not self.murdar() or self.numai_citire or self.oprit:
			return False
		acum = self.ceas() if acum is None else acum
		if self.nou and self.termen_nou is not None and acum >= self.termen_nou:
			return True
		return not self.nou and self.zi_scrisa != _zi(acum)

	def poate(self, acum=None):
		"""Called after every note and at tracker clock: writes only when necessary. -> True if started."""
		if self.trebuie_scris(acum):
			return self.salveaza()
		return False

	def salveaza(self, sincron=False):
		"""Writing what is unwritten (interface shutdown, backup, or poate()). -> True if started (or done)."""
		if not self.murdar() or self.numai_citire or self.oprit:
			return False
		acum = int(self.ceas())
		d = {"fel": FEL, "v": VERSIUNE, "scris": acum, "tp": dict(self.tp),
			"poz": dict((str(p), v) for p, v in self.poz.items())}
		versiune = self.versiune
		self.nou = False
		self.termen_nou = None
		self.zi_scrisa = _zi(acum)
		self.versiune_scrisa = versiune

		def lucru():
			if self._scrie(d):
				self.esecuri = 0
				return
			self.esecuri += 1
			if self.esecuri >= ESECURI_MAX:
				# disk full or read-only: no attempt at every zap; history remains in memory until reboot
				self.numai_citire = True
				_jurnal("%d scrieri cazute la rand; numai citire pana la repornirea interfetei" % self.esecuri)
			elif self.versiune_scrisa == versiune:
				# remains to be written at the next opportunity, nothing lost silently
				self.versiune_scrisa = -1
				self.zi_scrisa = None
		if sincron:
			lucru()
		elif self.fir is not None:
			self.fir(lucru)
		else:
			t = threading.Thread(target=lucru, name="hds-istoric-semnal")
			t.daemon = True
			t.start()
		return True

	def _scrie(self, d):
		nou = self.cale + ".nou"
		with self._lacat:
			try:
				date = json.dumps(d, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode("ascii")
				if len(date) > MAX_OCTETI:
					date = self._taie(d)
				with open(nou, "wb") as f:
					f.write(date)
					f.flush()
					os.fsync(f.fileno())
				os.replace(nou, self.cale)
				self.scrieri += 1
				return True
			except Exception as e:
				_jurnal("scriere: %s" % e)
				try:
					os.remove(nou)
				except OSError:
					pass
				return False

	@staticmethod
	def _taie(d):
		"""Over MAX_OCTETI: transponders with the oldest last signal leave, until it fits."""
		tp = d["tp"]
		chei = sorted(tp, key=lambda k: tp[k][1])
		while chei:
			chei = chei[len(chei) // 10 + 1:]
			d2 = dict(d, tp=dict((k, tp[k]) for k in chei))
			date = json.dumps(d2, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode("ascii")
			if len(date) <= MAX_OCTETI:
				return date
		return json.dumps(dict(d, tp={}), ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode("ascii")

	def opreste_scrierile(self):
		"""Before factory reset and flash: no writing until interface reboot."""
		self.oprit = True

	def uita(self):
		"""History deleted (from web page, e.g., after moving settings to another receiver). -> True."""
		self.incarca()
		if self.numai_citire:
			return False
		self.tp, self.poz = {}, {}
		self.versiune += 1
		self.salveaza()
		return True

	# ---- questions

	def stiut(self):
		"""History has at least one satellite position (otherwise it cannot be said that a position never caught a signal)."""
		self.incarca()
		return bool(self.poz)

	def pozitie(self, poz):
		self.incarca()
		return self.poz.get(poz)

	def transponder(self, ns, tsid, onid):
		self.incarca()
		return self.tp.get(cheie_tp(ns, tsid, onid))

	def prinsa(self, poz):
		"""True = position had signal on this receiver; False = never (and history knows other positions); None =
		unknown (empty history, or not a satellite position)."""
		if not isinstance(poz, int) or not 0 <= poz < 3600:
			return None
		self.incarca()
		if not self.poz:
			return None
		return poz in self.poz

	def transpondere_pe_pozitie(self, poz):
		self.incarca()
		return sorted((k, v) for k, v in self.tp.items() if pozitie_din_ns(int(k.split(":")[0], 16)) == poz)

	def rezumat(self):
		"""For web page: positions, from east to west, with number of caught transponders."""
		self.incarca()
		pe_poz = {}
		for k in self.tp:
			try:
				p = pozitie_din_ns(int(k.split(":")[0], 16))
			except ValueError:
				p = None
			if p is not None:
				pe_poz[p] = pe_poz.get(p, 0) + 1
		rez = []
		for p in sorted(self.poz, key=lambda x: -(x if x <= 1800 else x - 3600)):
			prima, ultima, zile, cal, snr = self.poz[p]
			rez.append({"pozitie": p, "pozitie_text": text_pozitie(p), "prima": prima, "ultima": ultima, "zile": zile,
				"calitate": cal, "snr": snr, "transpondere": pe_poz.get(p, 0), "text": text_istoric(self.poz[p]),
				"transpondere_text": text_transpondere(pe_poz.get(p, 0))})
		return rez


# ------------------------------------------------------------------ texts

def text_pozitie(poz):
	try:
		from Components import HdsIndexCanale as X
	except ImportError:
		try:
			import HdsIndexCanale as X
		except ImportError:
			X = None
	if X is not None:
		try:
			return X.text_pozitie(poz)
		except Exception:
			pass
	if not isinstance(poz, int):
		return u""
	return u"%.1f%s" % ((poz if poz <= 1800 else 3600 - poz) / 10.0, u"E" if poz <= 1800 else u"W")


def text_data(t):
	return time.strftime("%d.%m.%Y", time.localtime(t))


def text_istoric(intrare):
	"""Entry of a position or transponder -> short text for human."""
	if intrare is None:
		return _("Niciun semnal prins până acum pe acest receptor")
	prima, ultima, zile, cal, snr = intrare
	text = _("Ultimul semnal: %s") % text_data(ultima) + u" · " + (_("prins într-o zi") if zile == 1 else
		ngettext("prins în %d zi", "prins în %d zile", zile) % zile)
	if cal >= 0:
		text += u" · " + _("calitatea cea mai bună %d %%") % cal
	return text


def text_transpondere(n):
	"""How many caught transponders a position has: "one transponder", "12 transponders" (plural from translation)."""
	return ngettext("%d transponder", "%d transpondere", n) % n


def text_aduse(pozitii):
	"""History page: positions brought from another list, without signal on this receiver (same flag as in Satellites
	list); empty string when none."""
	pozitii = sorted(pozitii or (), key=lambda x: -(x if x <= 1800 else x - 3600))
	if not pozitii:
		return u""
	lista = u", ".join(text_pozitie(p) for p in pozitii[:24]) + (u", …" if len(pozitii) > 24 else u"")
	return _("Din altă listă, fără semnal aici: %s.") % lista


def text_neprinse(pozitii):
	"""Question before "Update tracks" when some positions never caught a signal."""
	n = len(pozitii)
	lista = u", ".join(text_pozitie(p) for p in pozitii[:8]) + (u", …" if n > 8 else u"")
	return (_("Acest receptor nu a prins niciodată semnal pe o poziție: %s.") % lista if n == 1 else
		ngettext("Acest receptor nu a prins niciodată semnal pe %d poziție: %s.",
			"Acest receptor nu a prins niciodată semnal pe %d poziții: %s.", n) % (n, lista))


# ------------------------------------------------------------------ receiver history

_ISTORIC = {"i": None}


def istoric():
	if _ISTORIC["i"] is None:
		_ISTORIC["i"] = Istoric()
	return _ISTORIC["i"]


def la_oprire():
	"""Interface shutdown: what is unwritten, immediately."""
	i = _ISTORIC["i"]
	return i.salveaza(sincron=True) if i is not None else False


def inainte_de_copie():
	i = _ISTORIC["i"]
	return i.salveaza(sincron=True) if i is not None else False


def opreste_scrierile():
	istoric().opreste_scrierile()
	origine().oprit = True


# ------------------------------------------------------------------ scanning

def noteaza_scanarea(randuri, ist=None, sfarsit=False):
	"""Kernel lines after a scan pass (eComponentScan.getScannedTransponders: system, position, frequency,
	polarization, symbols, tuned, are_id, ns, tsid, onid, ...): every transponder the tuner tuned to enters history,
	with its key when it provided tables, otherwise (satellite) only the position. Quality is unknown here (-1).
	end=True (last pass or scan stopped): what is new is written once, so that a whole scan is a single
	write. -> how many tuned transponders were found in lines. Do not discard."""
	try:
		ist = ist if ist is not None else istoric()
		n = 0
		for r in randuri or ():
			try:
				t = tuple(r)
				sistem, poz, acordat, are_id = t[0], t[1], t[5], t[6]
				# namespace also comes with a flag from kernel (cable: 0xFFFF0000)
				ns, tsid, onid = int(t[7]) & 0xFFFFFFFF, int(t[8]) & 0xFFFF, int(t[9]) & 0xFFFF
			except (TypeError, ValueError, IndexError):
				continue
			if not acordat:
				continue
			n += 1
			if are_id and (ns or tsid or onid):
				ist.noteaza(ns, tsid, onid)
			elif sistem == SISTEM_SATELIT and not isinstance(sistem, bool):
				ist.noteaza_pozitie(poz)
		ist.notari_scanare += n
		if sfarsit:
			if ist.nou:
				ist.salveaza()
			else:
				ist.poate()
		return n
	except Exception as e:
		_jurnal("scanarea: %s" % e)
		return 0


# ------------------------------------------------------------------ origin of positions

def pozitii_lamedb(cale):
	"""Satellite positions (tenths of a degree, 0-3599) of transponders from a lamedb in format 4 ("transponders"
	section, key rows ns:tsid:onid). Missing file = empty set; unread, too large, or without header = None
	(unknown what it was)."""
	try:
		if os.path.getsize(cale) > MAX_LAMEDB:
			return None
		with open(cale, "rb") as f:
			date = f.read(MAX_LAMEDB + 1)
	except (IOError, OSError) as e:
		return set() if getattr(e, "errno", None) == errno.ENOENT else None
	if not date.startswith(b"eDVB services /4/"):
		return set() if not date.strip() else None
	rez = set()
	in_tp = False
	for rand in date.split(b"\n"):
		if not in_tp:
			if rand.strip() == b"transponders":
				in_tp = True
			continue
		if rand.startswith(b"end"):
			break
		if not rand or rand[:1] in (b"\t", b" ", b"/"):
			continue
		try:
			p = pozitie_din_ns(int(rand.split(b":", 1)[0], 16))
		except ValueError:
			continue
		if p is not None:
			rez.add(p)
	return rez


class Origine(object):
	"""Positions added to the channel list without scanning on this receiver (see file header). Read once; written
	atomically on the thread that changes it (import has its own thread)."""

	def __init__(self, cale=CALE_ORIGINE, ceas=None):
		self.cale = cale
		self.ceas = ceas or time.time
		self.adus = {}
		self.incarcat = False
		self.oprit = False
		self._lacat = threading.Lock()

	def incarca(self):
		if self.incarcat:
			return
		with self._lacat:
			if not self.incarcat:
				self.adus = self._citeste(self.cale)
				self.incarcat = True

	@staticmethod
	def _citeste(cale):
		"""File -> {position: [seconds, type]}; missing, corrupt, or other type = {} (origin unknown: no sign)."""
		try:
			with open(cale, "rb") as f:
				date = f.read(MAX_OCTETI_ORIGINE + 1)
		except (IOError, OSError) as e:
			if getattr(e, "errno", None) != errno.ENOENT:
				_jurnal("originea: %s" % e)
			return {}
		if len(date) > MAX_OCTETI_ORIGINE:
			return {}
		try:
			d = json.loads(date.decode("utf-8"))
		except (ValueError, UnicodeDecodeError, RecursionError):
			_jurnal("originea: fisier stricat, ignorat")
			return {}
		if not isinstance(d, dict) or d.get("fel") != FEL_ORIGINE or not isinstance(d.get("v"), int) \
				or d.get("v") > VERSIUNE_ORIGINE or not isinstance(d.get("adus"), dict):
			return {}
		rez = {}
		for k, v in d["adus"].items():
			p = _intreg(int(k), 0, 3599) if isinstance(k, str) and k.isdigit() else None
			if p is None or len(rez) >= MAX_POZ:
				continue
			cand = _intreg(v[0], 0, 2 ** 31) if isinstance(v, list) and len(v) == 2 else None
			fel = v[1] if cand is not None and isinstance(v[1], str) and len(v[1]) <= 16 else None
			if fel is not None:
				rez[p] = [cand, fel]
		return rez

	def aduse(self):
		self.incarca()
		return self.adus

	def adusa(self, poz):
		return poz in self.aduse()

	def dupa_lista_noua(self, inainte, dupa, fel, acum=None):
		"""Channel list just replaced without scanning: before / after = its positions (pozitii_lamedb). New positions become
		brought (type: "import", "defaults"); those that were already there remain as they were; those gone from the list also leave
		from here. before None (old list unread): nothing new is noted (it is not known what it was). -> new brought positions."""
		if dupa is None or self.oprit:
			return set()
		self.incarca()
		acum = int(self.ceas() if acum is None else acum)
		vechi = self.adus
		noi = set() if inainte is None else set(dupa) - set(inainte)
		adus = dict((p, v) for p, v in vechi.items() if p in dupa and p not in noi)
		for p in noi:
			adus[p] = [acum, str(fel)[:16]]
		if adus != vechi:
			self.adus = adus
			self._scrie(adus, acum)
		return noi

	def pune(self, adus, acum=None):
		"""Origin taken from elsewhere (import backup, upon its restoration): {position: [seconds, type]}
		or {} (backup lacked the file: origin is unknown)."""
		if self.oprit:
			return
		self.incarca()
		adus = dict(adus or {})
		if adus != self.adus:
			self.adus = adus
			self._scrie(adus, int(self.ceas() if acum is None else acum))

	def _scrie(self, adus, acum):
		d = {"fel": FEL_ORIGINE, "v": VERSIUNE_ORIGINE, "scris": acum,
			"adus": dict((str(p), v) for p, v in sorted(adus.items()))}
		nou = self.cale + ".nou"
		with self._lacat:
			try:
				date = json.dumps(d, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode("ascii")
				with open(nou, "wb") as f:
					f.write(date)
					f.flush()
					os.fsync(f.fileno())
				os.replace(nou, self.cale)
				return True
			except Exception as e:
				_jurnal("originea, scriere: %s" % e)
				try:
					os.remove(nou)
				except OSError:
					pass
				return False


_ORIGINE = {"o": None}


def origine():
	if _ORIGINE["o"] is None:
		_ORIGINE["o"] = Origine()
	return _ORIGINE["o"]


def _origine_in(dosar):
	"""Origin related to the list in `dosar`: the receiver's for /etc/enigma2, a separate one otherwise (tests)."""
	cale = os.path.join(dosar, NUME_ORIGINE)
	if os.path.normpath(cale) == os.path.normpath(CALE_ORIGINE):
		return origine()
	return Origine(cale)


def lista_noua(dosar, inainte, fel):
	"""After lamedb from `dosar` was replaced without scanning (import, a list package): new positions in the list are
	noted as brought. before: pozitii_lamedb from before replacement. -> new brought positions. Do not discard."""
	try:
		return _origine_in(dosar).dupa_lista_noua(inainte, pozitii_lamedb(os.path.join(dosar, "lamedb")), fel)
	except Exception as e:
		_jurnal("originea: %s" % e)
		return set()


def originea_din_copie(dosar, dosar_copie):
	"""Restoration of an import from the receiver's backup (hds-backup-setari-*): origin from then, from the backup,
	or unknown when the backup lacks it. Do not discard."""
	try:
		_origine_in(dosar).pune(Origine._citeste(os.path.join(dosar_copie, NUME_ORIGINE)))
	except Exception as e:
		_jurnal("originea din copie: %s" % e)


def aduse_fara_semnal(pozitii, ist=None, org=None):
	"""Among the given positions (tenths of a degree), those whose channels came from another list (Origin) and on which
	this receiver has never received a signal. Empty set when unknown: position with unknown origin (scanned here,
	or from before the history), history unread. Nothing is signed out of ignorance. Do not discard."""
	try:
		aduse = (org if org is not None else origine()).aduse()
		if not aduse:
			return set()
		ist = ist if ist is not None else istoric()
		ist.incarca()
		if not ist.citit:
			return set()
		return set(p for p in pozitii if isinstance(p, int) and p in aduse and p not in ist.poz)
	except Exception as e:
		_jurnal("aduse fara semnal: %s" % e)
		return set()


class Urmaritor(object):
	"""Listener on navigation: at evTunedIn, after VERIFICARE_MS, tuner state read once; signal locked =
	noted. Without any reading every second; an exception never escapes to C++."""

	def __init__(self, nav, ist=None, fabrica_ceas=None, evenimente=None, pe_nav=True):
		if evenimente is None:
			from enigma import iPlayableService as evenimente
		if fabrica_ceas is None:
			from enigma import eTimer as fabrica_ceas
		self.nav = nav
		self.ev = evenimente
		self.ist = ist if ist is not None else istoric()
		self.ceas = fabrica_ceas()
		self.ceas.callback.append(self._verifica)
		# first lock is written at SCRIERE_NOU_S even if no zap follows
		self.ceasScriere = fabrica_ceas()
		self.ceasScriere.callback.append(self._scrie)
		# pe_nav=False: events come from collection (Components/HdsCulegereCanale.Collection._event), so that
		# only one listener remains on navigation
		self.pe_nav = pe_nav
		self._prag_ref, self._prag_tp = None, None
		if pe_nav:
			self.nav.event.append(self._eveniment)

	def eveniment(self, ev):
		self._eveniment(ev)

	def _eveniment(self, ev):
		try:
			if ev == getattr(self.ev, "evTunedIn", None):
				self._prag_ref, self._prag_tp = None, None
				self.ceas.start(VERIFICARE_MS, True)
			elif ev == getattr(self.ev, "evEnd", None) or ev == getattr(self.ev, "evTuneFailed", None):
				self.ceas.stop()
		except Exception as e:
			_jurnal("eveniment: %s" % e)

	def _verifica(self):
		try:
			ref = self.nav.getCurrentlyPlayingServiceReference()
			service = self.nav.getCurrentService()
			fe = service.frontendInfo() if service is not None else None
			d = fe.getFrontendStatus() if fe is not None else None
			self._noteazaPrag(ref, fe, d)
			prins, cal, snr = calitate_din_stare(d)
			if prins and ref is not None:
				self.ist.noteaza_ref(ref.toString(), cal, snr)
			if not self.ist.poate() and self.ist.termen_nou is not None:
				ramas = max(1.0, self.ist.termen_nou - self.ist.ceas())
				self.ceasScriere.start(int(ramas * 1000) + 500, True)
		except Exception as e:
			_jurnal("verificare: %s" % e)

	def _noteazaPrag(self, ref, fe, d):
		try:
			# Same measurement, without another driver read: threshold observed on the watched program.
			if ref is not None and fe is not None and hasattr(fe, "getTransponderData"):
				if self._prag_ref != ref.toString():
					self._prag_ref = ref.toString()
					self._prag_tp = fe.getTransponderData(True)
				from Components.HdsRezervaSemnal import store, key
				if key(self._prag_tp):
					store().sample(("live", id(self)), self._prag_tp, d, moving=_seMisca())
					self.ceas.start(VERIFICARE_MS, True)
		except Exception as e:
			_jurnal("pragul observat: %s" % e)

	def _scrie(self):
		try:
			self.ist.poate()
		except Exception as e:
			_jurnal("scriere: %s" % e)

	def opreste(self):
		self.ceas.stop()
		self.ceasScriere.stop()
		if self.pe_nav:
			try:
				self.nav.event.remove(self._eveniment)
			except ValueError:
				pass


def _seMisca():
	"""antenna motor is moving now (HdsMotorStare.seMisca: without status texts when nothing is moving; an image without
	it: stareMotor, as before)"""
	from Components import HdsMotorStare as M
	f = getattr(M, "seMisca", None)
	if f is not None:
		return f()
	return bool(M.stareMotor().get("se_misca"))


_URMARITOR = {"u": None}


def porneste(nav, pe_nav=True):
	"""Once (from Components/HdsCulegereCanale.start, with pe_nav=False: events are provided by the collection). Do not
	discard."""
	if _URMARITOR["u"] is None:
		try:
			_URMARITOR["u"] = Urmaritor(nav, pe_nav=pe_nav)
			istoric().incarca_in_fundal()
		except Exception as e:
			_jurnal("pornire: %s" % e)
	return _URMARITOR["u"]
