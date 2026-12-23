# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Channel startup database: technical channel values (resolution, encoding, tracks, PIDs, access, HbbTV) found
by Detailed Scan on a test receiver, cleaned of any personal data and merged into the receiver's unique
database (Components/HdsBazaCanale.py).

FILES (same format: JSONL in gzip; header {"type":"hds-baza-canale","v":1,"written":<first day of month>,
"startup":"YYYY.MM.D","channels":N,"transponders":M,"rezerve_duble":[...]}, rows with type 2, then {"end":N}):
  image ${datadir}/enigma2/hds-baza-pornire.jsonl.gz came with the image (data/, dist_pkgdata_DATA) stb
  /etc/enigma2/hds_baza_pornire_stb.jsonl.gz taken from stb.hdsatelit.com, only with the setting "Get channel
           database from stb.hdsatelit.com" enabled (config.usage.hds_baza_stb, disabled by default)

MERGING (Merge, in chunks: each step() does at most `bucata` rows; database clocks from Components/
HdsCulegereCanale.py start it after migration, only after a clean boot and outside of a recording):
  - a file is merged when its md5 differs from the one noted in the database header (pornire_md5 / pornire_stb_md5): so at first
    boot, after an update that brings a different database, and after a new download; otherwise it is not read;
  - files are merged in version order; one older than the newest merged database (pornire_versiune) is skipped, and the one
    from the stb is also skipped when it is older than the one in the image;
  - ONLY where the receiver knows nothing: a receiver value always beats a startup one (HdsBazaCanale.castiga_nou), so
    what the receiver collects itself remains; between two startup databases, the newest wins;
  - reserve key: a row whose channel is missing from lamedb, but has in lamedb a single service on the same reserve key
    (onid:tsid:sid@pos), is merged under the key from lamedb (different namespace, e.g., different frequency); keys from
    the file's "rezerve_duble" do not match like this (it is not guessed);
  - at the end, for each service in lamedb, the only other database row on the same reserve key is moved under
    its key and merged with its row, if it already has one (BazaCanale.find(..., reserve=True), only with
    a single service in lamedb on it): this is how old receiver rows match after a scan on other frequencies,
    and their values beat the startup ones;
  - waits for the clock (before 2026, or behind the database month, data would come out unknown) and a database
    that is writing (read-only or writes stopped: nothing, tried at next boot);
  - The md5 is noted only after a file is merged to the end (end row with the correct number); it hits the disk
    with the next database write (a single write at threshold, not one per
chunk). MEMORY: the file is read row by row from gzip (nothing whole in memory), at most HdsBazaCanale.MAX_CITIT bytes
decompressed and rows of at most RAND_CITIT; lamedb is read entirely row by row (keys and a map of integers).
THREAD (from database clocks, Merge(thread=fir_unire)): lamedb is read and decompressed on a thread (citeste_lamedb_pe_fir,
with kernel in-place write protection), and the database reserve key map is also made on the thread, from a copy of
the keys (HdsBazaCanale.BazaCanale.pregateste_rezerva): on 0.7.6 both sat in a single step on the interface
thread, at every boot and after every lamedb change (3 s with 23 920 of services on Octagon, 9,4 s on a u57).

DOWNLOAD (download, blocking, in a thread; Daily starts it from the database tick): first the published checksum
(<url>.sha256); if it is the same as the stb file on the receiver, nothing is taken and nothing is written (eMMC).
Otherwise the file (HTTPS with verified certificate, at most MARIME_GZ_MAX), its checksum, the gzip decompressed
and verified in memory (header, ASCII rows under RAND_CITIT, end), then atomic write (.new + fsync + replace + fsync on
folder). Daily: first look at PRIMA_S after clocks start, then once every 24 hours (3 hours after a failed attempt);
state stays only in memory, so after a reboot only the checksum is taken again (64 bytes).

The top part is clean (no enigma): tests on PC in
test_baza_pornire_*.py.
"""

from __future__ import absolute_import

import gzip
import hashlib
import io
import json
import os
import sys
import threading
import time
import zlib

try:
	from Components import HdsBazaCanale as B
except ImportError:  # on PC, in tests, Components is actually the module folder.
	import HdsBazaCanale as B

NUME_IMAGINE = "hds-baza-pornire.jsonl.gz"
CALE_IMAGINE_IMPLICITA = "/usr/share/enigma2/" + NUME_IMAGINE
CALE_STB = "/etc/enigma2/hds_baza_pornire_stb.jsonl.gz"
CALE_LAMEDB = "/etc/enigma2/lamedb"
URL = "https://stb.hdsatelit.com/receptor/canale/baza.jsonl.gz"
MARIME_GZ_MAX = 4 * 1024 * 1024
MARIME_LAMEDB_MAX = 32 * 1024 * 1024
TIMP_DESCARCARE = 20.0
BUCATA = 200
BUCATA_REZERVE = 500
# merge cut by time (Merge with felie_s, from database clocks): read rows are merged MINI_UNIRE at a time, and the step
# stops when the slice passes. On a receiver processor, a row merged over an existing one takes ~2-3 ms (200 rows: 0,5 s; in
# enigma2, with Python lock shared, 1,5-3 s). By time, not by number: when another Python thread (e.g., IPTV EPG) holds
# the lock, a chunk by number lengthens (measured on a u57: 20 rows = up to 632 ms), a time slice does not
MINI_UNIRE = 5
# lamedb reading on a thread (Merge with thread, from database clocks): a pause of CEDEAZA_S every CEDEAZA_LA services, so
# the interface thread can take the Python lock quickly; a read caught by an lamedb write is retried at most INCERCARI_LAMEDB
# times, PAUZA_LAMEDB_S apart, and at handover (interface thread) a signature changed since then retries it at most
# RECITIRI_LAMEDB times
CEDEAZA_LA = 256
CEDEAZA_S = 0.001
INCERCARI_LAMEDB = 3
PAUZA_LAMEDB_S = 1.0
RECITIRI_LAMEDB = 2

PRIMA_S = 300
INTERVAL_S = 24 * 3600
REINCERCARE_S = 3 * 3600

# results of a file (Merge.res)
LIPSESTE = "lipseste"
LA_ZI = "la zi"
UNIT = "unit"
SARIT = "sarit"
RESPINS = "respins"
STRICAT = "stricat"
CEAS = "ceas"
NESCRIS = "nescris"
# download results
NOU = "nou"
EROARE = "eroare"

SURSE = (("imagine", "pornire_md5"), ("stb", "pornire_stb_md5"))


def _jurnal(text):
	print("[HdsBazaPornire] %s" % text)


def _t(text):
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


def N_(text):
	"""Marker for xgettext (--keyword=N_): texts given to tr() in texte_despre are translated upon use."""
	return text


def cale_imagine():
	"""File that came with the image: ${datadir}/enigma2/hds-baza-pornire.jsonl.gz."""
	try:
		from enigma import eEnv
		return eEnv.resolve("${datadir}/enigma2/" + NUME_IMAGINE)
	except Exception:
		return CALE_IMAGINE_IMPLICITA


# ---------------------------------------------------------------- files

def md5_fisier(cale):
	"""md5 (hex) of a file, read in chunks; None if missing or unreadable."""
	h = hashlib.md5()
	try:
		with open(cale, "rb") as f:
			for bucata in iter(lambda: f.read(65536), b""):
				h.update(bucata)
	except (IOError, OSError):
		return None
	return h.hexdigest()


def sha256_fisier(cale):
	h = hashlib.sha256()
	try:
		with open(cale, "rb") as f:
			for bucata in iter(lambda: f.read(65536), b""):
				h.update(bucata)
	except (IOError, OSError):
		return None
	return h.hexdigest()


def antet_valid(o):
	"""Header of a boot base: object with type, known v, full write, text version."""
	return isinstance(o, dict) and o.get("fel") == B.FEL and isinstance(o.get("v"), int) and \
		not isinstance(o.get("v"), bool) and 1 <= o["v"] <= B.VERSIUNE and isinstance(o.get("scris"), int) and \
		not isinstance(o.get("scris"), bool) and isinstance(o.get("pornire"), str) and 0 < len(o["pornire"]) <= 32


def antet(cale):
	"""Header (first row) of a boot base in gzip, or None (missing, corrupted, other type)."""
	try:
		with gzip.open(cale, "rb") as f:
			linie = f.readline(B.RAND_CITIT + 1)
	except (IOError, OSError, EOFError, zlib.error):
		return None
	if not linie.endswith(b"\n"):
		return None
	try:
		o = json.loads(linie.decode("ascii"))
	except (ValueError, UnicodeDecodeError):
		return None
	return o if antet_valid(o) else None


def cheie_versiune(a):
	"""Version order ("YYYY.MM.N"), then month; a text not in this format comes before all others."""
	if not a:
		return ((), 0)
	try:
		v = tuple(int(x) for x in a.get("pornire", "").split("."))
	except ValueError:
		v = ()
	return (v, a.get("scris", 0))


def amprenta(cale):
	"""[mtime, size] of a file (lamedb), or None."""
	try:
		st = os.stat(cale)
	except (IOError, OSError):
		return None
	return [int(st.st_mtime), int(st.st_size)]


def _semnatura(st):
	return (getattr(st, "st_mtime_ns", int(st.st_mtime * 1e9)), st.st_size, st.st_ino)


def semnatura_lamedb(cale):
	"""(mtime_ns, size, inode) of the file, or None: the kernel writes lamedb in-place (lib/dvb/db.cpp, fopen "w"), so a
	write changes the date and, most of the time, the size, while the inode remains."""
	try:
		return _semnatura(os.stat(cale))
	except (IOError, OSError):
		return None


class Lamedb(object):
	"""Services from lamedb, read row by row: keys (database key format) and, on each reserve key, the
	namespace of the only service (>= 0) or minus the number of services (more). complete: service "end" row
	read; sign: signature of the opened file (fstat), same before and after reading, otherwise None. yield=True
	(reading on thread): a pause of CEDEAZA_S every CEDEAZA_LA services."""

	def __init__(self, cale=CALE_LAMEDB, cedeaza=False):
		self.chei = []
		self.multime = set()
		self.harta = {}
		self.citit = False
		self.complet = False
		self.semn = None
		self._cedeaza = cedeaza
		self._unice = None
		if cale is None:
			return
		try:
			if os.path.getsize(cale) > MARIME_LAMEDB_MAX:
				_jurnal("lamedb prea mare; fara potrivirea pe cheia de rezerva")
				return
			with io.open(cale, "r", encoding="utf-8", errors="replace") as f:
				inainte = _semnatura(os.fstat(f.fileno()))
				self._citeste(f)
				if inainte == _semnatura(os.fstat(f.fileno())):
					self.semn = inainte
			self.citit = True
		except (IOError, OSError):
			pass

	@classmethod
	def gol(cls):
		"""A lamedb without services (like a missing one): without matching on the backup key."""
		return cls(None)

	def _citeste(self, f):
		for linie in f:
			if linie.strip() == "services":
				break
		i = 0
		cedeaza = self._cedeaza
		for linie in f:
			s = linie.strip()
			if s == "end":
				self.complet = True
				break
			if i % 3 == 0:
				parti = s.split(":")
				if len(parti) >= 4:
					try:
						sid, ns, tsid, onid = [int(x, 16) for x in parti[:4]]
					except ValueError:
						sid = None
					if sid is not None:
						self._adauga("%x:%x:%x:%x" % (sid, ns, tsid, onid), ns)
				if cedeaza and i % (3 * CEDEAZA_LA) == 0:
					time.sleep(CEDEAZA_S)
			i += 1

	def _adauga(self, k, ns):
		if k in self.multime:
			return
		self.multime.add(k)
		self.chei.append(k)
		r = B.cheie_rezerva(k)
		if r is None:
			return
		e = self.harta.get(r)
		self.harta[r] = ns if e is None else (-2 if e >= 0 else e - 1)

	def unice(self):
		"""[(key, backup key)] of services unique on their backup key, in lamedb order: those that the merge looks
		for in the base at the end. Done once (on the thread that read the lamedb, when read on a thread)."""
		u = self._unice
		if u is None:
			u = []
			n = 0
			for k in self.chei:
				r = B.cheie_rezerva(k)
				if r is not None and self.harta.get(r, -1) >= 0:
					u.append((k, r))
				n += 1
				if self._cedeaza and n % CEDEAZA_LA == 0:
					time.sleep(CEDEAZA_S)
			self._unice = u
		return u

	def singurul(self, rezerva):
		"""Key of the single service in lamedb on the backup key, or None."""
		e = self.harta.get(rezerva)
		if e is None or e < 0:
			return None
		parti, _poz = rezerva.split("@", 1)
		onid, tsid, sid = [int(x, 16) for x in parti.split(":")]
		return "%x:%x:%x:%x" % (sid, e, tsid, onid)


def cheie_potrivita(k, lamedb, duble):
	"""Key under which row k is merged on this receiver: k itself, or the key from lamedb of the single service with the
	same backup key (when k is missing from lamedb and the backup key is not duplicate in the file)."""
	if lamedb is None or not lamedb.chei or k in lamedb.multime:
		return k
	r = B.cheie_rezerva(k)
	if r is None or r in duble:
		return k
	return lamedb.singurul(r) or k


def citeste_lamedb_pe_fir(cale, incercari=INCERCARI_LAMEDB, pauza=PAUZA_LAMEDB_S, dormi=None):
	"""Lamedb read from a thread (Merge with thread). The kernel writes lamedb in-place, so a read from a thread other than
	the interface one can catch the file halfway; only a read with the same signature (mtime_ns, size, inode) on the
	descriptor before and after and on the path after is accepted, and with the service "end" row (without it only at the
	last attempt, as the interface thread would have read it: a broken file, but one that no longer changes); otherwise it is
	read again after `pauza`. Missing or too large: like on the interface thread. -> Lamedb, or Lamedb.empty() when the file
	changed at every attempt (merge proceeds without matching on the reserve key, and database clocks retry it at tick: lamedb
	fingerprint has changed)."""
	dormi = dormi or time.sleep
	for i in range(incercari):
		l = Lamedb(cale, cedeaza=True)
		if not l.citit:
			return l
		if l.semn is not None and l.semn == semnatura_lamedb(cale) and (l.complet or i == incercari - 1):
			l.unice()
			return l
		if i < incercari - 1:
			dormi(pauza)
	_jurnal("lamedb s-a schimbat in timpul fiecarei citiri; unirea merge fara potrivirea pe cheia de rezerva")
	return Lamedb.gol()


# ---------------------------------------------------------------- merging in pieces

class Unire(object):
	"""Merging startup databases into database `b`, in chunks (see module header). step() -> True while there is work
	to do; res = {"image": state, "stb": state, "reserves": number of moved rows}; numbers = {source: (added,
	changed, rejected)}.
	thread: function(work) -> started thread (with is_alive), for heavy work that does not touch the database: lamedb
	reading (citeste_lamedb_pe_fir, started at the first step) and database reserve key map (BazaCanale.pregateste_rezerva,
	from key copy). While the thread works, step() does nothing, returns True and sets wait = True (caller returns later,
	without spinning); only chunks that touch the database remain on the caller thread. thread None: everything in-place,
	as before (merge(), tests).
	felie_s: a step stops after this many seconds (rows of a chunk are merged MINI_UNIRE at a time, reserve keys one
	by one), and the rest remains for the next step; database budget is adjusted once every `bucata` rows. felie_s None:
	steps by number, as before. The result is the same with and without thread and slice."""

	def __init__(self, b, cale_imagine_=None, cale_stb=CALE_STB, cale_lamedb=CALE_LAMEDB, bucata=BUCATA, fir=None,
			felie_s=None):
		self.b = b
		self.cai = {"imagine": cale_imagine_ or cale_imagine(), "stb": cale_stb}
		self.cale_lamedb = cale_lamedb
		self.bucata = max(1, int(bucata))
		self.rez = {}
		self.numere = {}
		self.gata = False
		self.asteapta = False
		self._fir = fir
		self.felie_s = felie_s
		self._cron = getattr(time, "monotonic", time.time)
		self._citire = None
		self._recitiri = 0
		# database reserve key map before reserve keys: on thread (with thread) or in-place (without thread), but always first:
		# without map, candidat_rezerva searches key by key over the whole database (good for a note, not for thousands of keys)
		self._rezerva_gata = False
		self._ramase = None
		self._curent = None
		self._alegere = None
		self._lamedb = None
		self._rezerve = None

	# -------------------------------------------- steps

	def pas(self):
		self.asteapta = False
		if self.gata:
			return False
		try:
			return self._pas()
		except Exception as e:
			_jurnal("unirea: %s: %s" % (type(e).__name__, e))
			self._inchide()
			return self._sfarsit()

	def _pas(self):
		b = self.b
		if b.stare_scriere()[0] != B.SCRIE:
			for sursa, _cheie in SURSE:
				self.rez.setdefault(sursa, NESCRIS)
			self._inchide()
			return self._sfarsit()
		if self._ramase is None:
			if self._fir is not None:
				if self._alegere is None:
					self._porneste_citirea(alegere=True)
					return self._asteapta()
				if not self._alegere["gata"]:
					return self._asteapta()
				if "eroare" in self._alegere:
					raise self._alegere["eroare"]
				self._ramase = self._alege(self._alegere["date"])
				self._alegere = None
			else:
				self._ramase = self._alege()
				return True
		if self._curent is not None:
			self._bucata()
			return True
		if self._ramase:
			if self._lamedb_gata() is None:
				return self._asteapta()
			self._incepe(self._ramase.pop(0))
			return True
		return self._pas_rezerve()

	def _sfarsit(self):
		self.gata = True
		return False

	def _asteapta(self):
		self.asteapta = True
		return True

	def _lamedb_citit(self):
		if self._lamedb is None:
			self._lamedb = Lamedb(self.cale_lamedb)
		return self._lamedb

	def _porneste_citirea(self, alegere=False):
		c = {"gata": False}

		def lucreaza():
			try:
				if alegere:
					c["date"] = self._dateDeAles()
				c["lamedb"] = citeste_lamedb_pe_fir(self.cale_lamedb)
			except BaseException as e:
				c["eroare"] = e
			finally:
				c["gata"] = True
		self._citire = c
		if alegere:
			self._alegere = c
		try:
			c["fir"] = self._fir(lucreaza)
		except Exception as e:
			if alegere:
				self.rez.update((s, NESCRIS) for s, _k in SURSE)
				raise
			# without thread (e.g., too many threads): the rest of the merge in-place, as before
			_jurnal("unirea: firul nu a pornit (%s); citesc pe loc" % e)
			self._fir = None
			self._citire = None

	def _lamedb_gata(self):
		"""Lamedb for the current step, or None while the thread reads it. Without thread: read in-place, as before. At
		handover (on the caller thread) the file signature is verified one more time: an lamedb written after reading is read
		again (at most RECITIRI_LAMEDB times, then merge proceeds without matching on the reserve key)."""
		if self._lamedb is not None:
			return self._lamedb
		if self._fir is None:
			return self._lamedb_citit()
		c = self._citire
		if c is None:
			self._porneste_citirea()
			return None
		fir = c.get("fir")
		if fir is not None and fir.is_alive():
			return None
		self._citire = None
		if "eroare" in c:
			raise c["eroare"]
		l = c.get("lamedb")
		if l is None:
			raise RuntimeError("citirea lamedb pe fir nu a dat nimic")
		if l.citit and l.semn != semnatura_lamedb(self.cale_lamedb):
			if self._recitiri < RECITIRI_LAMEDB:
				self._recitiri += 1
				self._porneste_citirea()
				return None
			_jurnal("lamedb s-a schimbat dupa fiecare citire; unirea merge fara potrivirea pe cheia de rezerva")
			l = Lamedb.gol()
		self._lamedb = l
		return l

	def _lamedb_neschimbat(self):
		"""With thread (merge takes minutes on a large list): before each new chunk and reserve keys, an lamedb written
		in the meantime (a scan, channel editor) is read again, so that the reserve key match does not take a
		"single" key from an old list (at most RECITIRI_LAMEDB times in the whole merge). -> True = can proceed
		with the held lamedb; False = reading again started (step waits). Without thread: True, as before."""
		l = self._lamedb
		if self._fir is None or l is None or not l.citit or self._recitiri >= RECITIRI_LAMEDB:
			return True
		if l.semn == semnatura_lamedb(self.cale_lamedb):
			return True
		self._recitiri += 1
		self._lamedb = None
		self._porneste_citirea()
		return False

	def _dateDeAles(self):
		date = {}
		for sursa, _cheie in SURSE:
			cale = self.cai[sursa]
			md5 = md5_fisier(cale)
			date[sursa] = (md5, antet(cale) if md5 is not None else None)
		return date

	def _alege(self, date=None):
		"""Files to be merged now, in version order."""
		if date is None:
			date = self._dateDeAles()
		b = self.b
		acum = b._ceas()
		alese = []
		antete = {}
		for sursa, cheie_md5 in SURSE:
			cale = self.cai[sursa]
			md5, a = date[sursa]
			if md5 is None:
				self.rez[sursa] = LIPSESTE
				continue
			if a is None:
				self.rez[sursa] = RESPINS
				_jurnal("%s: antetul nu e al unei baze de pornire (%s)" % (sursa, cale))
				continue
			antete[sursa] = a
			if b.antet_pornire(cheie_md5) == md5:
				self.rez[sursa] = LA_ZI
				continue
			if acum < B.DATA_MIN or a["scris"] > acum + B.ZI_S:
				self.rez[sursa] = CEAS
				_jurnal("%s asteapta ceasul receptorului (%d, baza din %d)" % (sursa, int(acum), a["scris"]))
				continue
			alese.append((cheie_versiune(a), sursa, cale, md5, a))
		if "stb" in antete and "imagine" in antete and cheie_versiune(antete["stb"]) < cheie_versiune(antete["imagine"]):
			alese = [x for x in alese if x[1] != "stb"]
			if self.rez.get("stb") is None:
				self.rez["stb"] = SARIT
				_jurnal("baza de pe stb (%s) e mai veche decat cea din imagine (%s); nu se uneste" % (
					antete["stb"]["pornire"], antete["imagine"]["pornire"]))
		unita = b.antet_pornire("pornire_versiune")
		if isinstance(unita, str) and unita:
			prag = cheie_versiune({"pornire": unita, "scris": 0})[0]
			for x in list(alese):
				if x[0][0] < prag:
					alese.remove(x)
					self.rez[x[1]] = SARIT
					_jurnal("%s: baza %s e mai veche decat cea unita (%s); nu se uneste" % (x[1], x[4]["pornire"], unita))
		alese.sort(key=lambda x: x[0])
		return [x[1:] for x in alese]

	def _incepe(self, ales):
		sursa, cale, md5, a = ales
		try:
			f = gzip.open(cale, "rb")
		except (IOError, OSError) as e:
			self.rez[sursa] = STRICAT
			_jurnal("%s: nu pot deschide %s: %s" % (sursa, cale, e))
			return
		stare = {"mare": False}
		linii = B._linii_marginite(f, stare)
		self._curent = {"sursa": sursa, "md5": md5, "antet": a, "f": f, "linii": linii, "stare": stare, "n": 0,
			"sfarsit": None, "numere": [0, 0, 0], "antet_citit": False,
			"duble": frozenset(x for x in a.get("rezerve_duble", ()) if isinstance(x, str))}
		self._lamedb_citit()

	def _inchide(self):
		c = self._curent
		self._curent = None
		if c is not None:
			try:
				c["f"].close()
			except Exception:
				pass

	def _bucata(self):
		"""At most `bucata` rows from the current file, merged in a single database call; at the end of the file,
		end verification and note in header. With felie_s, read rows remain in c["good"] and are merged over multiple
		steps (_merge_good), before reading others."""
		c = self._curent
		if c.get("bune"):
			self._uneste_bune(c)
			return
		if not self._lamedb_neschimbat() or self._lamedb_gata() is None:
			self.asteapta = True
			return
		lamedb = self._lamedb
		bune = []
		citite = 0
		terminat = False
		try:
			for linie in c["linii"]:
				citite += 1
				if not c["antet_citit"]:
					c["antet_citit"] = True
				else:
					s = self._rand(c, linie, lamedb)
					if s is not None:
						bune.append(s)
				if citite >= self.bucata:
					break
			else:
				terminat = True
		except (IOError, OSError, EOFError, zlib.error) as e:
			self.rez[c["sursa"]] = STRICAT
			_jurnal("%s: gzip stricat: %s" % (c["sursa"], e))
			self._inchide()
			return
		c["bune"] = bune
		c["terminat"] = terminat
		self._uneste_bune(c)

	def _uneste_bune(self, c):
		"""Read rows of the chunk: all at once (without slice, as before) or in MINI_UNIRE increments until the slice expires;
		the base budget is matched only after the last rows of the chunk, like a merge from a single call (same result)."""
		bune = c["bune"]
		limita = None if self.felie_s is None else self._cron() + self.felie_s
		while bune:
			if limita is None:
				parte, bune = bune, []
			else:
				parte, bune = bune[:MINI_UNIRE], bune[MINI_UNIRE:]
			c["bune"] = bune
			n = self.b.uneste_linii_pornire(parte, buget=not bune)
			for i in range(3):
				c["numere"][i] += n[i]
			if bune and self._cron() >= limita:
				return
		if c["terminat"]:
			self._gata_fisier(c)

	@staticmethod
	def _rand(c, linie, lamedb):
		"""A data row -> text to be merged (with the key matched on lamedb), or None (empty, end)."""
		s = linie.strip()
		if not s:
			return None
		if s.startswith('{"sfarsit":'):
			try:
				c["sfarsit"] = json.loads(s).get("sfarsit")
			except (ValueError, AttributeError):
				c["sfarsit"] = -1
			return None
		c["n"] += 1
		m = B._RE_CHEIE_RAND.match(s)
		if m and m.group(1) == "k":
			k = m.group(2)
			nou = cheie_potrivita(k, lamedb, c["duble"])
			if nou != k:
				s = '{"k":"%s"%s' % (nou, s[m.end(2) + 1:])
		return s

	def _gata_fisier(self, c):
		self._inchide()
		sursa = c["sursa"]
		self.numere[sursa] = tuple(c["numere"])
		if c["stare"]["mare"]:
			self.rez[sursa] = RESPINS
			_jurnal("%s: peste %d octeti desfacuti; nu se noteaza" % (sursa, B.MAX_CITIT))
			return
		if c["sfarsit"] != c["n"]:
			self.rez[sursa] = STRICAT
			_jurnal("%s: taiat (sfarsit %r, %d randuri); nu se noteaza" % (sursa, c["sfarsit"], c["n"]))
			return
		cheie_md5 = dict(SURSE)[sursa]
		self.b.noteaza_antet_pornire(cheie_md5, c["md5"])
		unita = self.b.antet_pornire("pornire_versiune")
		if not isinstance(unita, str) or cheie_versiune(c["antet"]) >= cheie_versiune({"pornire": unita, "scris": 0}):
			self.b.noteaza_antet_pornire("pornire_versiune", c["antet"]["pornire"])
		self.rez[sursa] = UNIT
		a, s, r = c["numere"]
		_jurnal("%s %s unita: %d canale adaugate, %d completate, %d respinse" % (sursa, c["antet"]["pornire"], a, s, r))

	def _pas_rezerve(self):
		"""Rows remaining under an old key after a scan: moved under the key from lamedb and merged with its row (one
		chunk per step). With thread: first lamedb and base backup key map, done on thread."""
		lamedb = self._lamedb_gata()
		if lamedb is None or (self._rezerve is None and not self._lamedb_neschimbat()):
			return self._asteapta()
		unice = lamedb.unice()
		if not self._rezerva_gata and unice:
			if not self.b.pregateste_rezerva(self._fir):
				return self._asteapta()
			self._rezerva_gata = True
		if self._rezerve is None:
			self._rezerve = {"i": 0, "mutate": 0}
		r = self._rezerve
		b = self.b
		i = r["i"]
		capat = min(len(unice), i + BUCATA_REZERVE)
		limita = None if self.felie_s is None else self._cron() + self.felie_s
		while i < capat:
			# only services unique on their backup key in lamedb (unique), in lamedb order; and when k already has
			# a row (e.g., from the boot base): the receiver's old row is merged into it, with the usual rule (what
			# the receiver knows wins)
			k, rez = unice[i]
			i += 1
			if b.candidat_rezerva_cunoscut(k, rez) is not None:
				b.cauta(k, rezerva=True)
				r["mutate"] += 1
			if limita is not None and self._cron() >= limita:
				break
		r["i"] = i
		if i < len(unice):
			return True
		self.rez["rezerve"] = r["mutate"]
		if r["mutate"]:
			_jurnal("cheia de rezerva: %d randuri mutate sub cheia din lamedb" % r["mutate"])
		return self._sfarsit()


def uneste(b, **arg):
	"""Merge from a chunk (tests, callers without clock). -> Merge.res."""
	u = Unire(b, **arg)
	while u.pas():
		pass
	return u.rez


# ---------------------------------------------------------------- verification and download

def verifica_gz(octeti, limita=None):
	"""A startup database file (gzip bytes) verified in memory: header, ASCII rows under RAND_CITIT, at most
	MAX_CITIT decompressed bytes, end with the correct number. -> (header, number of rows) or ValueError."""
	limita = min(B.MAX_CITIT, B.MAX_CITIT if limita is None else limita)
	stare = {"mare": False}
	n = 0
	desfacuti = 0
	sfarsit = None
	a = None
	try:
		with gzip.GzipFile(fileobj=io.BytesIO(octeti), mode="rb") as f:
			for linie in B._linii_marginite(f, stare):
				desfacuti += len(linie)
				if desfacuti > limita:
					stare["mare"] = True
					break
				if not linie.endswith("\n") or len(linie) > B.RAND_CITIT + 1 or not linie.isascii():
					raise ValueError("rand prea lung sau care nu e ASCII")
				if a is None:
					a = json.loads(linie)
					if not antet_valid(a):
						raise ValueError("antetul nu e al unei baze de pornire")
					continue
				if sfarsit is not None:
					raise ValueError("randuri dupa sfarsit")
				o = json.loads(linie)
				if not isinstance(o, dict):
					raise ValueError("rand care nu e obiect")
				if "sfarsit" in o:
					sfarsit = o["sfarsit"]
					continue
				if "k" not in o and "tp" not in o:
					raise ValueError("rand fara cheie")
				n += 1
	except (IOError, OSError, EOFError, zlib.error) as e:
		raise ValueError("gzip stricat: %s" % e)
	if stare["mare"]:
		raise ValueError("peste %d octeti desfacuti" % limita)
	if a is None or sfarsit != n:
		raise ValueError("taiat (sfarsit %r, %d randuri)" % (sfarsit, n))
	return a, n


def _citeste_url(url, timp, limita):
	from urllib.request import Request, urlopen
	cerere = Request(url, headers={"User-Agent": "hdsatelit-receptor/1", "Accept-Encoding": "identity"})
	r = urlopen(cerere, timeout=timp)
	try:
		lung = r.headers.get("Content-Length")
		if lung and lung.isdigit() and int(lung) > limita:
			raise ValueError("prea mare (%s octeti)" % lung)
		date = r.read(limita + 1)
	finally:
		r.close()
	if len(date) > limita:
		raise ValueError("prea mare (peste %d octeti)" % limita)
	if lung and lung.isdigit() and int(lung) != len(date):
		raise ValueError("taiat pe drum (%d din %s octeti)" % (len(date), lung))
	return date


def _mesaj_eroare(e):
	"""Text "clock is behind" when the certificate fails due to the clock (Components/HdsCeasHttps.py), otherwise
	the error name."""
	try:
		from Components import HdsCeasHttps
		text = HdsCeasHttps.mesaj(e)
		if text:
			return text
	except Exception:
		pass
	return "%s: %s" % (type(e).__name__, e)


def scrie_atomic(cale, octeti):
	"""Temporary file next to the good one, fsync, os.replace, fsync on folder."""
	nou = cale + ".nou"
	try:
		with open(nou, "wb") as f:
			f.write(octeti)
			f.flush()
			os.fsync(f.fileno())
		os.replace(nou, cale)
	except BaseException:
		try:
			os.remove(nou)
		except OSError:
			pass
		raise
	try:
		fd = os.open(os.path.dirname(cale) or ".", os.O_RDONLY)
		try:
			os.fsync(fd)
		finally:
			os.close(fd)
	except (OSError, AttributeError):
		pass


def descarca(url=URL, cale=CALE_STB, timp=TIMP_DESCARCARE, citeste_url=None, cale_imagine_=None):
	"""Database on stb, verified, written only if it changed. Blocking: separate thread. -> (state, message); state NEW
	(written), LA_ZI (same checksum, nothing written), SKIPPED (older than the one in the image) or ERROR."""
	citeste_url = citeste_url or _citeste_url
	try:
		suma = citeste_url(url + ".sha256", timp, 512).decode("ascii", "replace").strip().split()
	except Exception as e:
		return EROARE, "suma: %s" % _mesaj_eroare(e)
	suma = suma[0].lower() if suma else ""
	if len(suma) != 64 or any(c not in "0123456789abcdef" for c in suma):
		return EROARE, "suma publicata nu e valida"
	if sha256_fisier(cale) == suma:
		return LA_ZI, "aceeasi baza ca pe receptor"
	try:
		corp = citeste_url(url, timp, MARIME_GZ_MAX)
	except Exception as e:
		return EROARE, "baza: %s" % _mesaj_eroare(e)
	if hashlib.sha256(corp).hexdigest() != suma:
		return EROARE, "suma nu se potriveste"
	try:
		a, n = verifica_gz(corp)
	except ValueError as e:
		return EROARE, "baza respinsa: %s" % e
	din_imagine = antet(cale_imagine_ or cale_imagine())
	if din_imagine and cheie_versiune(a) < cheie_versiune(din_imagine):
		return SARIT, "baza %s e mai veche decat cea din imagine (%s)" % (a["pornire"], din_imagine["pornire"])
	try:
		scrie_atomic(cale, corp)
	except (IOError, OSError) as e:
		return EROARE, "scriere: %s" % e
	return NOU, "baza %s, %d canale" % (a["pornire"], n)


class Zilnic(object):
	"""Daily download, with setting enabled: step(now, active) from the base tick (once per minute), in the interface
	thread; download runs in a thread. step returns NEW only once after a new download (caller re-runs merge)."""

	def __init__(self, descarca_=None, fir=None, ceas=None):
		self._descarca = descarca_ or descarca
		self._fir = fir or _fir_daemon
		self._ceas = ceas or time.time
		self.inceput = self._ceas()
		self.ultima = None          # (when, state, message)
		self._lucru = None
		self._rezultat = None
		self.descarcari = 0

	def e_timpul(self, acum):
		if acum - self.inceput < PRIMA_S and acum >= self.inceput:
			return False
		if self.ultima is None:
			return True
		la, stare = self.ultima[0], self.ultima[1]
		if acum < la:
			return True
		return acum - la >= (REINCERCARE_S if stare == EROARE else INTERVAL_S)

	def in_curs(self):
		return self._lucru is not None and self._lucru.is_alive()

	def pas(self, activ):
		acum = self._ceas()
		rez = self._rezultat
		if rez is not None and not self.in_curs():
			self._rezultat = None
			self._lucru = None
			self.ultima = (acum, rez[0], rez[1])
			_jurnal("stb: %s (%s)" % (rez[0], rez[1]))
			if rez[0] == NOU:
				return NOU
		if not activ or self.in_curs() or not self.e_timpul(acum):
			return None
		self.descarcari += 1
		self._lucru = self._fir(self._lucreaza)
		return None

	def _lucreaza(self):
		try:
			self._rezultat = self._descarca()
		except Exception as e:
			self._rezultat = (EROARE, "%s: %s" % (type(e).__name__, e))


def _fir_daemon(functie, nume="hds-baza-stb"):
	t = threading.Thread(target=functie, name=nume)
	t.daemon = True
	t.start()
	return t


def fir_unire(functie):
	"""Merge thread (Merge(thread=...), from base clocks): lamedb reading and backup key map."""
	return _fir_daemon(functie, "hds-baza-unire")


# ---------------------------------------------------------------- setting and texts

def initConfig():
	"""config.usage.hds_baza_stb: "Get channel database from stb.hdsatelit.com", disabled by default (a daily
	download only if the user wants it). Called from Components/UsageConfig.py, so the row in setup.xml can find it."""
	from Components.config import config, ConfigYesNo
	u = config.usage
	if "hds_baza_stb" not in u.content.items:
		u.hds_baza_stb = ConfigYesNo(default=False)
	return u.hds_baza_stb


def stb_activ():
	"""Setting enabled? Any failed read means disabled. Called at every tick: the settings module is taken from sys.modules
	(on the receiver it is loaded from boot), without an import that, if failed, would be searched again every time."""
	try:
		m = sys.modules.get("Components.config")
		return m is not None and m.config.usage.hds_baza_stb.value is True
	except Exception:
		return False


def texte_despre(traducere=None, cale_imagine_=None, cale_stb=CALE_STB):
	"""Rows for "About image" (and web page /information/about, which takes the screen text)."""
	tr = traducere or _t
	rez = []
	a = antet(cale_imagine_ or cale_imagine())
	if a:
		rez.append(tr(N_("Baza de canale din imagine: %s (canale: %d)")) % (a["pornire"], a.get("canale", 0)))
	s = antet(cale_stb)
	if s and (not a or cheie_versiune(s) > cheie_versiune(a)):
		rez.append(tr(N_("Baza de canale de pe stb.hdsatelit.com: %s (canale: %d)")) % (s["pornire"], s.get("canale", 0)))
	return rez
