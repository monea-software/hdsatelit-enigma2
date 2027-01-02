# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Unified collection of live values of the running channel, in unique database (Components/HdsBazaCanale.py), and database
clocks (loading, writing, migrating, standby, shutdown).

WHAT IS COLLECTED (single listener on session.nav.event; values enter database via update, source "v"):
  evStart nothing read: ongoing reads stop, channel is marked "seen" (memory only), and image is read after
                 VIDEO_PORNIRE_MS (for drivers that announce nothing); evUpdatedInfo
  after LINISTE_MS without another evUpdatedInfo: access (sIsCrypted, CAIDs, ECM PIDs) and PIDs (PMT, PCR,
                 video, teletext, AIT from sAITPID), only when PMT is read (sPMTPID > 0; before that, data is
                 from cache); HbbTV from kernel (hb and ap groups, Components/HdsHbbtv.grupe_baza);
  evHBBTVInfo after HBBTV_MS: only hb and ap groups, from AIT read by kernel (hb = 1 only with an app to
                 start in AIT, hb = 0 only when PMT has no HbbTV AIT), on a DVB channel with PMT read;
                 tracks (audio languages, subtitles, teletext) after setting "Read tracks on viewing": off =
                 no tracks, channel = via kernel, transponder = and raw transponder PMT (source "p", with HbbTV),
                 as before (HdsPisteCanale.Culegator); image at
  VIDEO_MS after evVideoSizeChanged / ProgressiveChanged / FramerateChanged / GammaChanged: width, height,
                 progressive, fps, gamma, aspect, codec, only with height > 0 (decoder gave a frame); with height
                 0 (encrypted undecoded channel) only codec, as noted before, and only when database does not know
                 channel height (otherwise unseen image would take today's data). A known value
  is not replaced with "unknown", and a value equal to the one in database is just a confirmation in
  memory (HdsBazaCanale): one day of zapping on known channels writes nothing to disk. At the first note on a key without a row
  in database, the row left under the old key after a rescan on another frequency is merged under the new key (search
  with reserve=True), only when the database has a single other row on the reserve key, and lamedb a single service on it and
  that is the actual played channel.
  While collection runs, access is no longer noted from display (HdsAccesCanale.lasa_notarea_culegerii). After
  each note, listeners are called (asculta / nu_mai_asculta) with key and groups: this is how collection learns channel by channel
  (Components/HdsCulegereTotala.py) that a channel started by it is ready.

BASE CLOCKS (Boot):
  INCARCARE_MS after collection start (from channel list, after first screen): base().load(), with image
    version for header; file is read however by a thread started right at collection start (base().preload()),
    so that neither load(), nor the first screen requesting the base, read it on the interface
  thread; at each TIC_MS: retry() (only from read-only; base waits by itself between retries) and save(THRESHOLD)
    (writes only a dirty base, after threshold and under daily
  budget); MIGRARE_MS: migration from previous files (HdsBazaCanale.Migration), only after a clean boot (no
    unexpected interface crash in last FEREASTRA_CADERI_S seconds, after /tmp/hds-enigma2.caderi
    written by enigma2.sh) and outside a recording; otherwise, or with wrong receiver clock, it tries again
    at each tick. Migration runs in chunks: at most FELIE_MIGRARE_S work per clock call, then
    PAUZA_MIGRARE_MS for interface;
  after migration: merging boot base (Components/HdsBazaPornire.Merge), also in slices, with same conditions
    (clean boot, no recording), with PAUZA_UNIRE_MS between slices; lamedb reading and backup key map run on merge
    thread (BP.fir_unire), and while waiting for them, clock returns after ASTEPTARE_FIR_UNIRE_MS; resumes at tick after a new download from stb.hdsatelit.com, when
    lamedb has changed (a scan) or when it waited for clock or a writable base;
  at each tick, daily base download from stb (HdsBazaPornire.Daily), only with setting "Get channel base from
    stb.hdsatelit.com" turned on (factory off); standby:
  save(STANDBY) on base write thread, via config.misc.standbyCounter, with initial_call=False (otherwise it
    would write at every interface boot). On 0.7.5 writing was synchronous, on interface thread: fsync kept standby
    entry 7-9 s (watchdog report 2205, SF8008), and POWER pressed then did not respond. Writing remains atomic
    (.new, fsync, replace); while write thread is busy with another write, it resumes at REIA_STANDBY_MS (at most
    REIA_STANDBY_ORI times), until it starts or base is clean. Deep standby and reboot go through
    la_oprire(), which waits for thread (up to ASTEPTARE_OPRIRE_S) and writes synchronously
  what remained. Interface shutdown: la_oprire() from mytest.py. Factory reset and flash: opreste_scrierile();
  before pre-flash copy: inainte_de_copie().

Top part is clean: enigma (eTimer, iPlayableService, iServiceInformation, config) is imported late, so
module is tested on PC (test_culegere_canale.py).

With the base and standard file system, Startup installs the local adapter
LucruProces: reading, migrating, merging, confirmations, budget, and writing
run in a separate Python executable with low priority. Capture and application
use slices of 2 ms and at most 16 messages per tick; queues are bounded.
A version changed during capture resumes it; a row changed later remains
local, and a conflicting merge resumes without marking the header.
Atomic publishing requires GUI generation consent. Copy and stop drain
live notes; an error does not mark them as written. Injected executors
keep their initial contract described above.
"""

from __future__ import absolute_import

import errno
import os
import re
import time
import copy

try:
	from Components.HdsListeText import text_lista
except ImportError:
	from HdsListeText import text_lista

try:
	from Components import HdsBazaCanale as B
	from Components import HdsIndexCanale as X
	from Components import HdsPisteCanale as P
	from Components import HdsAccesCanale as A
	from Components import HdsBazaPornire as BP
except ImportError:  # on PC, in tests, Components is actually the module folder.
	import HdsBazaCanale as B
	import HdsIndexCanale as X
	import HdsPisteCanale as P
	import HdsAccesCanale as A
	import HdsBazaPornire as BP

LINISTE_MS = 2500
VIDEO_MS = 1500
HBBTV_MS = 500
VIDEO_PORNIRE_MS = 6000
INCARCARE_MS = 2000
# writing from standby, when the base write thread is busy with another write: a new attempt in this many ms
REIA_STANDBY_MS = 1000
REIA_STANDBY_ORI = 60
# at interface shutdown, while waiting for background write still in progress (then synchronous write of what remains)
ASTEPTARE_OPRIRE_S = 15.0
TIC_MS = 60000
MIGRARE_MS = 90000
FELIE_MIGRARE_S = 0.05
PAUZA_MIGRARE_MS = 20
# startup base merge while its thread reads lamedb or makes backup key map: looks again in this many ms
ASTEPTARE_FIR_UNIRE_MS = 250
# merging the startup base, between two slices (FELIE_MIGRARE_S of work): the interface thread remains free ~2/3 of the time (with
# 20 ms, as in migration, it stayed busy ~75% of the time while the merge lasted, and web requests ran at 1-1,5 s)
PAUZA_UNIRE_MS = 100

CALE_CADERI = "/tmp/hds-enigma2.caderi"
CALE_UPTIME = "/proc/uptime"
FEREASTRA_CADERI_S = 600
MAX_LAMEDB = 32 * 1024 * 1024

# sAspect (decoder codes, as in Converter/HdsCommon.py)
ASPECT_LAT = (3, 4, 7, 8, 0xB, 0xC, 0xF, 0x10)
ASPECT_43 = (1, 2, 5, 6, 9, 0xA, 0xD, 0xE)

# migration status in this boot
ASTEAPTA, AMANATA, IN_CURS, GATA = "asteapta", "amanata", "in-curs", "gata"


def _jurnal(text):
	print("[HdsCulegereCanale] %s" % text)


# ---------------------------------------------------------------- kernel values (clean)

def _info_int(info, c, nume):
	w = getattr(c, nume, None)
	if w is None or info is None:
		return -1
	try:
		v = info.getInfo(w)
	except Exception:
		return -1
	return v if isinstance(v, int) and not isinstance(v, bool) else -1


def _info_obiect(info, c, nume):
	w = getattr(c, nume, None)
	if w is None or info is None:
		return None
	try:
		return info.getInfoObject(w)
	except Exception:
		return None


def valori_video(info, c):
	"""vd group from decoder: [width, height, progressive, frames, gamma, aspect, codec]; with height 0 only
	codec; None if unknown (no image, radio)."""
	inaltime = _info_int(info, c, "sVideoHeight")
	tip = _info_int(info, c, "sVideoType")
	cod = X.COD_DIN_SVIDEOTYPE.get(tip, "alt" if tip >= 0 else "")
	if inaltime <= 0:
		return [-1, -1, -1, -1, -1, "", cod] if cod else None
	latime = _info_int(info, c, "sVideoWidth")
	progresiv = _info_int(info, c, "sProgressive")
	cadre = _info_int(info, c, "sFrameRate")
	gama = _info_int(info, c, "sGamma")
	a = _info_int(info, c, "sAspect")
	aspect = "16:9" if a in ASPECT_LAT else ("4:3" if a in ASPECT_43 else "")
	return [latime if latime > 0 else -1, inaltime, progresiv if progresiv in (0, 1) else -1, cadre if cadre > 0 else -1,
		gama if 0 <= gama <= 3 else -1, aspect, cod]


def _caid(v):
	try:
		c = int(v) & 0xFFFF
	except Exception:
		return 0
	return c


def valori_acces(info, c):
	"""ca group: [0 FTA / 1 encrypted, [[CAID, ECM PID], ...]] (PID -1 when unknown), or None while unknown."""
	perechi, vazute = [], set()
	obiect = _info_obiect(info, c, "sCAIDPIDs")
	for e in obiect if isinstance(obiect, (list, tuple)) else ():
		try:
			caid = _caid(e[0])
		except Exception:
			continue
		try:
			pid = int(e[1])
		except Exception:
			pid = -1
		if not 0 < pid < 0x1FFF:
			pid = -1
		if caid and (caid, pid) not in vazute:
			vazute.add((caid, pid))
			perechi.append([caid, pid])
	obiect = _info_obiect(info, c, "sCAIDs")
	caids = sorted(set(x for x in (_caid(v) for v in (obiect if isinstance(obiect, (list, tuple)) else ())) if x))
	cu_pid = set(p[0] for p in perechi)
	perechi.extend([x, -1] for x in caids if x not in cu_pid)
	criptat = _info_int(info, c, "sIsCrypted")
	if perechi or criptat == 1:
		return [1, sorted(perechi)]
	if criptat == 0:
		return [0, []]
	return None


def valori_pmt(info, c):
	"""pmt group: [PMT PID, PCR, video, video stream_type, teletext, AIT] (-1 = unknown; AIT 0 = no HbbTV AIT, from
	sAITPID), or None without PMT."""
	pmt = _info_int(info, c, "sPMTPID")
	if not 0 < pmt < 0x1FFF:
		return None

	def pid(nume):
		v = _info_int(info, c, nume)
		return v if 0 < v < 0x1FFF else -1
	ait = _info_int(info, c, "sAITPID")
	return [pmt, pid("sPCRPID"), pid("sVideoPID"), -1, pid("sTXTPID"), ait if 0 <= ait < 0x1FFF else -1]


_HBBTV = []


def _hbbtv():
	"""Components/HdsHbbtv (searched once), or None: without it collection continues, only without hb and ap
	groups from kernel."""
	if not _HBBTV:
		try:
			try:
				from Components import HdsHbbtv as H
			except ImportError:  # on PC, in tests, Components is actually the module folder.
				import HdsHbbtv as H
		except Exception as e:
			_jurnal("HdsHbbtv: %s" % e)
			H = None
		_HBBTV.append(H)
	return _HBBTV[0]


def valori_hbbtv(info, c):
	"""The hb and ap groups from the AIT read by the kernel (Components/HdsHbbtv.grupe_baza), only what is known; {} on a kernel without
	sAITPID, as long as the AIT has not been read or without the HdsHbbtv module."""
	H = _hbbtv()
	if H is None:
		return {}
	try:
		if not H.hbbtv_pornit():
			return {}  # HbbTV off or safe mode: AIT is not read, nothing is written about it in the base
		return H.grupe_baza(H.din_info(info, c))
	except Exception as e:
		_jurnal("HbbTV: %s" % e)
		return {}


def pistele(rec):
	"""Recording tracks (HdsPisteCanale.din_serviciu) -> the pi and hb groups of the base."""
	grupe = {}
	pi = dict((k, rec[k]) for k in ("a", "d", "x", "tt") if k in rec)
	if pi:
		grupe["pi"] = pi
	if "hb" in rec:
		grupe["hb"] = rec["hb"]
	return grupe


def pornire_curata(cale_caderi=CALE_CADERI, cale_uptime=CALE_UPTIME):
	"""True if the interface did not stop unexpectedly in the last FEREASTRA_CADERI_S seconds: the crash file
	has rows "<seconds from receiver boot> <code >". Without file: clean. With file, but without the boot clock
	(/proc/uptime), or file unread: cannot be known, so no. Seconds are taken as integers, as in enigma2.sh
	(cut -d. -f1 /proc/uptime), so the window is the same as the guard there."""
	try:
		with open(cale_caderi, "r") as f:
			text = f.read(16384)
	except (IOError, OSError) as e:
		return getattr(e, "errno", None) in (errno.ENOENT, errno.ENOTDIR)
	except ValueError:
		# bytes that are not text (UnicodeDecodeError): file cannot be read, so unknown
		return False
	try:
		with open(cale_uptime, "r") as f:
			acum = int(float(f.read(64).split()[0]))
	except (IOError, OSError, ValueError, IndexError):
		return False
	for linie in text.splitlines():
		parti = linie.split()
		try:
			t = float(parti[0])
		except (ValueError, IndexError):
			continue
		if t + FEREASTRA_CADERI_S >= acum:
			return False
	return True


def _servicii_lamedb(text):
	"""Service keys from lamedb, in base key format (services section, first row of each service:
	"sid:ns:tsid:onid:type:number")."""
	randuri = text.split("\n")
	n = len(randuri)
	i = 0
	while i < n and randuri[i].strip() != "services":
		i += 1
	i += 1
	while i < n and randuri[i].strip() != "end":
		parti = randuri[i].strip().split(":")
		i += 3
		if len(parti) < 4:
			continue
		try:
			sid, ns, tsid, onid = [int(x, 16) for x in parti[:4]]
		except ValueError:
			continue
		yield "%x:%x:%x:%x" % (sid, ns, tsid, onid)


def numara_rezerve_lamedb(text):
	"""{backup key: number of services in lamedb with it}."""
	rez = {}
	for k in _servicii_lamedb(text):
		r = B.cheie_rezerva(k)
		if r:
			rez[r] = rez.get(r, 0) + 1
	return rez


# a hex field of the service row, as read by the kernel (sscanf %x: spaces, sign, 0x, leading zeros, any letters)
_SPATII = r"[ \t\r\f\v]*"


def _cifre(v):
	return "".join("[%s%s]" % (c, c.upper()) if c.isalpha() else c for c in "%x" % v)


def _camp_hex(v):
	return _SPATII + r"[+-]?(?:0[xX])?0*" + _cifre(v) + _SPATII


def _rand_octeti(date, poz):
	"""The row containing the pos position, as text (same as in text_lista(date).split("\n"): decoding does not pass \n)."""
	a = date.rfind(b"\n", 0, poz) + 1
	b = date.find(b"\n", poz)
	return text_lista(date[a:b if b >= 0 else len(date)])


def _sectiune_servicii(date):
	"""Services section of a lamedb (bytes), as in _lamedb_services: (start of "services" row, its number, number
	of "end" row closing it or None); None without "services" row. Rows are searched by their bytes (a row
	with strip() == "services" contains them), then verified on text."""
	poz = 0
	while True:
		i = date.find(b"services", poz)
		if i < 0:
			return None
		if _rand_octeti(date, i).strip() == "services":
			break
		poz = i + 1
	a = date.rfind(b"\n", 0, i) + 1
	l0 = date.count(b"\n", 0, a)
	poz, linie = a, l0
	urm = date.find(b"\n", i)
	cauta = urm + 1 if urm >= 0 else len(date)
	while True:
		e = date.find(b"end", cauta)
		if e < 0:
			return a, l0, None
		inceput = date.rfind(b"\n", 0, e) + 1
		linie += date.count(b"\n", poz, inceput)
		poz = inceput
		if (linie - l0 - 1) % 3 == 0 and _rand_octeti(date, e).strip() == "end":
			return a, l0, linie
		urm = date.find(b"\n", e)
		if urm < 0:
			return a, l0, None
		cauta = urm + 1


def valoare_rezerva_lamedb(date, rezerva):
	"""harta_rezerve_lamedb(text_lista(date)).get(reserve), calculated only for this reserve key, without the whole map:
	an expression (in C, on bytes) selects rows with the same sid, tsid, and onid, written as the kernel reads them, and
	each is verified as in _services_lamedb (location in services section, strip, int(x, 16), cheie_rezerva). Rows that int()
	would receive, but the kernel does not read (_ between digits, digits or Unicode spaces), are not selected."""
	try:
		parti, _poz = rezerva.split("@", 1)
		onid, tsid, sid = [int(x, 16) for x in parti.split(":")]
	except (ValueError, AttributeError):
		return None
	sectiune = _sectiune_servicii(date)
	if sectiune is None:
		return None
	a, l0, capat = sectiune
	model = re.compile(("\n" + _camp_hex(sid) + ":[^:\n]*:" + _camp_hex(tsid) + ":" + _camp_hex(onid) +
		"(?=[:\n]|$)").encode("ascii"))
	n = 0
	ns = None
	poz, linie = a, l0
	for c in model.finditer(date, a):
		inceput = c.start() + 1
		linie += date.count(b"\n", poz, inceput)
		poz = inceput
		if (linie - l0 - 1) % 3 or (capat is not None and linie >= capat):
			continue
		p = _rand_octeti(date, inceput).strip().split(":")
		if len(p) < 4:
			continue
		try:
			v = [int(x, 16) for x in p[:4]]
		except ValueError:
			continue
		if B.cheie_rezerva("%x:%x:%x:%x" % tuple(v)) != rezerva:
			continue
		n += 1
		ns = v[1]
	if not n:
		return None
	return ns if n == 1 else -n


def citeste_harta_lamedb(cale, incercari=3, pauza=1.0, dormi=None):
	"""On a thread (RezerveLamedb with thread): the lamedb and its map. The kernel writes lamedb on the spot, so only one read is
	received with the same signature (mtime, size, inode) on the descriptor before and after and on the path, and with the "end"
	row of services (without it only at the last attempt, like on the interface thread). -> ((mtime, size), map) or None."""
	dormi = dormi or time.sleep
	for i in range(incercari):
		try:
			with open(cale, "rb") as f:
				st1 = os.fstat(f.fileno())
				date = f.read(MAX_LAMEDB)
				st2 = os.fstat(f.fileno())
			st3 = os.stat(cale)
		except (IOError, OSError):
			return None
		s1, s2, s3 = [(x.st_mtime, x.st_size, x.st_ino) for x in (st1, st2, st3)]
		if s1 == s2 == s3:
			sectiune = _sectiune_servicii(date)
			if (sectiune is not None and sectiune[2] is not None) or i == incercari - 1:
				return (st1.st_mtime, st1.st_size), harta_rezerve_lamedb(text_lista(date))
		if i < incercari - 1:
			dormi(pauza)
	return None


def harta_rezerve_lamedb(text):
	"""{backup key: namespace of the only service with it (>= 0), or minus number of services when there are many}:
	an integer per key, not the whole key, so the map remains small."""
	rez = {}
	for k in _servicii_lamedb(text):
		r = B.cheie_rezerva(k)
		if not r:
			continue
		e = rez.get(r)
		rez[r] = int(k.split(":")[1], 16) if e is None else (-2 if e >= 0 else e - 1)
	return rez


class RezerveLamedb(object):
	"""Services from lamedb on a reserve key: how many there are and, when there is only one, which one it is. lamedb is read only
	on demand (after a rescan, when the base has a row under another key) and again only when it has changed.
	thread: function(work) -> started thread; then the lamedb map is made on the thread (citeste_harta_lamedb), and until the
	response for a key is ready it is searched only for it (valoare_rezerva_lamedb, same response): on 0.7.6 a note at zap held
	the interface thread as long as reading the entire lamedb. thread None: as before."""

	def __init__(self, cale=os.path.join(B.DOSAR_VECHI, "lamedb"), fir=None):
		self.cale = cale
		self._semn = None
		self._harta = {}
		self.citiri = 0
		self.cautari = 0
		self._fir = fir
		self._lucru = None

	def _la_zi(self):
		try:
			st = os.stat(self.cale)
		except (IOError, OSError):
			return False
		semn = (st.st_mtime, st.st_size)
		if semn != self._semn:
			try:
				with open(self.cale, "rb") as f:
					text = text_lista(f.read(MAX_LAMEDB))
			except (IOError, OSError):
				return False
			self.citiri += 1
			self._harta = harta_rezerve_lamedb(text)
			self._semn = semn
		return True

	def _valoare(self, rezerva):
		"""Current lamedb map on backup key (namespace, minus number of services, or None)."""
		if self._fir is None:
			return self._harta.get(rezerva) if self._la_zi() else None
		try:
			st = os.stat(self.cale)
		except (IOError, OSError):
			return None
		semn = (st.st_mtime, st.st_size)
		if semn == self._semn:
			return self._harta.get(rezerva)
		l = self._lucru
		if l is not None and not (l.get("fir") is not None and l["fir"].is_alive()):
			self._lucru = None
			rez = l.get("rez")
			if rez is not None and rez[0] == semn:
				self.citiri += 1
				self._semn, self._harta = rez
				return self._harta.get(rezerva)
			l = None
		# first the answer (new thread would take Python lock while searching), then the thread making the map
		raspuns = self._o_cheie(rezerva)
		if l is None:
			self._porneste()
		return raspuns

	def _porneste(self):
		l = {}

		def lucreaza():
			try:
				l["rez"] = citeste_harta_lamedb(self.cale)
			except BaseException as e:
				l["eroare"] = "%s: %s" % (type(e).__name__, e)
		self._lucru = l
		try:
			l["fir"] = self._fir(lucreaza)
		except Exception as e:
			l["eroare"] = "firul nu a pornit: %s" % e

	def _o_cheie(self, rezerva):
		"""Answer for a single key, while map is made on thread: lamedb read on interface thread (reading is in C, and
		kernel writes it all from interface thread, so it doesn't mix), without its map."""
		try:
			with open(self.cale, "rb") as f:
				date = f.read(MAX_LAMEDB)
		except (IOError, OSError):
			return None
		self.cautari += 1
		return valoare_rezerva_lamedb(date, rezerva)

	def numar(self, rezerva):
		e = self._valoare(rezerva)
		if e is None:
			return 0
		return 1 if e >= 0 else -e

	def singurul(self, rezerva):
		"""Key of the only service in lamedb on backup key, or None (none or many)."""
		e = self._valoare(rezerva)
		if e is None or e < 0:
			return None
		try:
			parti, _poz = rezerva.split("@", 1)
			onid, tsid, sid = [int(x, 16) for x in parti.split(":")]
		except ValueError:
			return None
		return "%x:%x:%x:%x" % (sid, e, tsid, onid)


def versiune_imagine():
	"""Version from image small header, without journal loading."""
	try:
		try:
			from Components import HdsJurnalVersiuni as J
		except ImportError:  # on PC, in tests, Components is actually the module folder.
			import HdsJurnalVersiuni as J
		return J.versiune_din_build(J.build_curent())
	except Exception:
		return ""


def _proces():
	try:
		from Components import HdsCulegereProces
	except ImportError:
		import HdsCulegereProces
	return HdsCulegereProces


class _BazaProces(B.BazaCanale):
	"""Adapter of an existing instance; base identity and its readers remain.

	Only full work paths are replaced. Operations on a channel continue
	on GUI. Global class or base implementation does not change.
	"""
	def preincarca(self):
		return self._culegereProces.citeste()

	def incarca(self):
		if not self._culegereProces.citit:
			self._culegereProces.citeste()
		return self._stare

	def _asigura(self):
		self.incarca()

	def salveaza(self, motiv=B.PRAG, sincron=False):
		p = self._culegereProces
		if sincron:
			return p.goleste(motiv)
		return p.scrie(motiv)

	def pregateste_index(self):
		# Reader does not start a second Python parsing in parallel with the process.
		self.incarca()
		while not self._culegereProces.citit:
			if self._culegereProces.ultima_eroare:
				raise RuntimeError(self._culegereProces.ultima_eroare)
			yield

	def reincearca(self, acum=None):
		if self._stare == B.NUMAI_CITIRE and self._motiv in (B.NECITIT, B.DOSAR_LIPSA):
			acum = self._ceas() if acum is None else acum
			if self._reincercari < B.REINCERCARI_MAX and acum - self._ultima_incercare >= B.REINCERCARE_S:
				self._reincercari += 1
				self._ultima_incercare = acum
				return self._culegereProces.citeste()
		return False

	def la_oprire(self, asteapta_s=ASTEPTARE_OPRIRE_S):
		return self._culegereProces.inchide(asteapta_s)

	def opreste_scrierile(self):
		self._stare, self._motiv = B.OPRIT, None
		self._culegereProces.opreste()

	def _sterge(self, harta, k):
		nou = False
		if not self._culegereProces.citit and harta is self._c:
			nou = k not in self._culegereProces.uitate
			self._culegereProces.uitate.add(k)
		return B.BazaCanale._sterge(self, harta, k) or nou

	def uita(self, ref_sau_cheie=None):
		if ref_sau_cheie is None:
			p = self._culegereProces
			p.opreste()
			p.oprit = False
			if not p.citit:
				self._incarcat = True
				p.citit = True
				self._stare, self._motiv = B.SCRIE, None
				self._schimba()
		return B.BazaCanale.uita(self, ref_sau_cheie)


class LucruProces(object):
	"""Capture and application in slices; only the process does work on the entire base."""
	FELIE_S = 0.002
	MESAJE_TIC = 16
	PAUZA_MS = 1
	TERMEN_S = 600.0

	def __init__(self, b, fabrica, dosar):
		self.b, self.dosar = b, dosar
		self.citit = b._incarcat
		self.citire_anterioara = b._incarcare_index
		if self.citire_anterioara is not None:
			# An old generator, already suspended, no longer publishes over live notes.
			b._incarcat = True
		self.ceas = fabrica()
		self.ceas.callback.append(self.tic)
		self.g = 0
		self.lucru = None
		self.retras = None
		self.asteptate = {}
		self.uitate = set()
		self.oprit = False
		self.inchidere = False
		self.ultima_eroare = None
		self.pid = None
		self.masuratori = {}
		self.max_callback_ms = 0.0
		self.max_snapshot = 0
		self._cron = getattr(time, "perf_counter", time.time)

	def citeste(self):
		if self.oprit or self.citit and self.b._stare != B.NUMAI_CITIRE:
			return False
		if self.lucru is not None and self.lucru["op"] == "citeste":
			return True
		self.asteptate["citeste"] = {}
		self._continua()
		return True

	def scrie(self, motiv):
		b = self.b
		if self.oprit or motiv not in B.MOTIVE or b._stare == B.OPRIT:
			return False
		if not self.citit:
			self.citeste()
		elif not b._poate_scrie(motiv) or not b.murdar() or b._uitare_prea_deasa(motiv):
			return False
		elif motiv == B.PRAG and b._ceas() - b._ultima_scriere < b.prag_s():
			return False
		elif motiv == B.PRAG and b._contor._zi == B._zi(b._ceas()) and b._contor._octeti + b._octeti > B.BUGET_ZI:
			return False
		elif self.lucru is None and "scrie" not in self.asteptate:
			# FLH2112A: a few changed rows go to the small changes file from a thread; no child and no whole snapshot
			ok = b.scrie_schimbarile(motiv)
			if ok is not None:
				return ok
		vechi = self.asteptate.get("scrie", {}).get("motiv")
		self.asteptate["scrie"] = {"motiv": vechi if vechi is not None and motiv == B.PRAG else motiv}
		self._continua()
		return True

	def pregateste(self, op, argumente=None):
		if not self.oprit:
			self.asteptate[op] = argumente or {}
			self._continua()

	def _continua(self):
		if self.oprit or self.lucru is not None or not self.asteptate:
			return
		if self.retras is not None:
			if self.retras.fir.is_alive():
				self.ceas.start(self.PAUZA_MS, True)
				return
			self.retras = None
		if self.b._fir is not None and self.b._fir.is_alive():
			self.ceas.start(self.PAUZA_MS, True)
			return
		op = next((x for x in ("citeste", "scrie", "migreaza", "uneste") if x in self.asteptate), None)
		if self.inchidere and op in ("migreaza", "uneste"):
			self.asteptate.pop(op)
			self._continua()
			return
		if self.citire_anterioara is not None and not self.citire_anterioara[0].is_set():
			self.ceas.start(self.PAUZA_MS, True)
			return
		if op != "citeste" and not self.citit:
			self.citeste()
			return
		arg = self.asteptate.pop(op)
		b, H = self.b, _proces()
		if op == "scrie" and not b.murdar():
			self._continua()
			return
		if op == "scrie" and not b._poate_scrie(arg["motiv"]):
			self.ultima_eroare = "baza nu permite scrierea"
			return
		self.g += 1
		self.ultima_eroare = None
		r = {"v": H.PROTOCOL, "g": self.g, "op": op, "cale": os.path.abspath(b.cale), "acum": b._ceas(),
			"contor": b._contor.cale, "versiune": b.versiune, "scrisa": b.versiune_scrisa, "imagine": b._imagine,
			"contor_mem": [b._contor._zi, b._contor._scrieri, b._contor._octeti],
			"viu": b._viu_bun, "ultima": b._ultima_scriere, "reusita": b._ultima_scriere_reusita}
		r.update((k, v) for k, v in arg.items() if k != "raspuns")
		l = {"op": op, "arg": arg, "g": self.g, "v": b.versiune, "transport": H.Transport(r), "de_la": self._cron(),
			"snap": {"c": {}, "t": {}, "a": []}, "conf": {}, "sg": {}, "date": {"c": {}, "t": {}, "a": []},
			"asamblare": H.Asamblare(), "captura": None, "de_trimis": None, "meta": None, "inceput": False,
			"aplicare": None, "conflicte": False, "publicat": False}
		self.lucru = l
		l["opace_vii"] = b._altele
		if op != "citeste":
			l["captura"] = self._captura(l)
		self.ceas.start(self.PAUZA_MS, True)

	def _captura(self, l):
		b, H = self.b, _proces()
		yield ["antet", copy.deepcopy(b._antet)]
		for fel, harta in (("t", b._t), ("c", b._c)):
			for k, text in harta.items():
				l["snap"][fel][k] = text
				for m in H.parti(fel, k, text):
					yield m
		for i, text in enumerate(b._altele):
			l["snap"]["a"].append(text)
			for m in H.parti("a", str(i), text):
				yield m
		for fel, harta in (("conf", b._confirmat), ("sg", b._sg)):
			for k, valoare in harta.items():
				v = copy.deepcopy(valoare)
				l[fel][k] = v
				yield [fel, k, v]
		if b.versiune != l["v"]:
			raise RuntimeError("baza schimbata in timpul capturii")
		yield ["sfarsit"]

	def _reia(self):
		l = self.lucru
		self.asteptate.setdefault(l["op"], l["arg"])
		l["transport"].anuleaza()
		self.retras = l["transport"]
		self.lucru = None
		self._continua()

	def _verifica_meta(self, l, m):
		if m.get("g") != l["g"] or m.get("stare") not in (B.SCRIE, B.NUMAI_CITIRE, B.AMANAT, B.OPRIT) or not isinstance(m.get("antet"), dict) or type(m.get("viu")) is not bool or not isinstance(m.get("rez"), dict):
			raise ValueError("schema rezultatului")
		for camp in ("versiune", "scrisa", "rele", "v_fisier", "c", "t", "a"):
			if type(m.get(camp)) is not int or m[camp] < 0:
				raise ValueError("numar invalid")
		if m.get("motiv") is not None and (not isinstance(m["motiv"], str) or len(m["motiv"]) > 128):
			raise ValueError("motiv invalid")
		if any(type(m.get(k)) not in (int, float) or not 0 <= m[k] <= self.TERMEN_S * 2000 for k in ("cpu_ms", "wall_ms")):
			raise ValueError("masuratori invalide")
		if any(m[x] != len(l["date"][x]) for x in ("c", "t", "a")) or l["asamblare"].cheie is not None:
			raise ValueError("rezultat incomplet")

	def _primeste(self, l, m):
		if self.oprit or self.lucru is not l or self.g != l["g"]:
			raise ValueError("rezultat al unei generatii incheiate")
		if isinstance(m, list):
			if not l["inceput"] or l["meta"] is not None:
				raise ValueError("ordine rezultat")
			rand = l["asamblare"].primeste(m)
			if rand is not None:
				fel, k, text = rand
				if fel == "a":
					if k != str(len(l["date"]["a"])):
						raise ValueError("ordine randuri opace")
					l["date"]["a"].append(text)
				else:
					if k in l["date"][fel]:
						raise ValueError("cheie duplicata")
					potrivire = B._RE_CHEIE_RAND.match(text)
					if potrivire is not None:
						if potrivire.group(1) != ("k" if fel == "c" else "tp") or potrivire.group(2) != k:
							raise ValueError("cheia randului nu corespunde")
					else:
						o = B._loads(text) if len(text) <= B.RAND_CITIT else None
						if not isinstance(o, dict) or o.get("k" if fel == "c" else "tp") != k:
							raise ValueError("schema randului rezultat")
					l["date"][fel][k] = text
			return
		if not isinstance(m, dict) or type(m.get("g")) is not int or m["g"] != l["g"]:
			raise ValueError("generatie sau schema invalida")
		fel = m.get("fel")
		if fel == "inceput" and not l["inceput"] and m.get("v") == _proces().PROTOCOL and type(m.get("pid")) is int:
			l["inceput"] = True
			self.pid = m["pid"]
		elif fel == "pregatit" and l["inceput"] and l["meta"] is None:
			self._verifica_meta(l, m)
			self.masuratori[l["op"]] = {k: m[k] for k in ("cpu_ms", "wall_ms", "nice")}
			l["meta"] = m
			l["aplicare"] = self._aplica(l)
		elif fel == "scris" and l["publicat"] and type(m.get("ok")) is bool and m.get("versiune") == l["v"]:
			if type(m.get("versiune")) is not int or type(m.get("acum")) not in (int, float) or m["acum"] != l["transport"].cerere["acum"] or type(m.get("octeti")) is not int or not 0 <= m["octeti"] <= _proces().MAX_TOTAL:
				raise ValueError("schema scrierii")
			if not m["ok"]:
				raise IOError("scrierea separata a esuat: %s" % str(m.get("eroare", ""))[:512])
			b = self.b
			contor = m.get("contor_mem")
			if not isinstance(contor, list) or len(contor) != 3 or not isinstance(contor[0], str) or any(type(x) is not int or x < 0 for x in contor[1:]):
				raise ValueError("schema contorului")
			b._contor._zi, b._contor._scrieri, b._contor._octeti = contor
			b.versiune_scrisa = l["versiune_salvata"]
			b._dif_de_la, b._viu_semn = l["versiune_salvata"], m.get("semn")
			b._ultima_scriere = b._ultima_scriere_reusita = m["acum"]
			b._viu_bun, b._erori = True, 0
			self._gata(l)
		elif fel == "amanat" and l["op"] == "scrie" and not l["inceput"]:
			l["amanat"] = True
			self._gata(l)
		elif fel == "schimbat" and not l["inceput"]:
			self._reia()
		else:
			raise ValueError("raspuns neasteptat")

	def _aplica(self, l):
		b, op, date = self.b, l["op"], l["date"]
		for fel, harta in (("t", b._t), ("c", b._c)):
			inainte = l["snap"][fel]
			for k, text in date[fel].items():
				vechi = harta.get(k)
				if op == "citeste":
					if fel == "c" and k in self.uitate:
						b._dif["k", k] = b.versiune + 1
						yield None
						continue
					if vechi is not None:
						local, strain = B._loads(vechi), B._loads(text)
						if isinstance(local, dict) and isinstance(strain, dict):
							rec, _schimbat = b._uneste_rec(local, strain, b._ceas(), tp=fel == "t")
							text = B.rand_tp(rec) if fel == "t" else B.rand_canal(rec)
						else:
							text = vechi
				elif vechi != inainte.get(k):
					l["conflicte"] = True
					yield None
					continue
				if text != vechi:
					b._seteaza(harta, k, text)
					if op == "citeste" and vechi is None:
						# exactly the row on disk: not a change
						b._dif.pop(("k" if fel == "c" else "tp", k), None)
				yield None
			if op != "citeste":
				for k, text in inainte.items():
					if k not in date[fel]:
						if harta.get(k) == text:
							b._sterge(harta, k)
						else:
							l["conflicte"] = True
					yield None
		# Opaque lists do not change during a channel collection. List identity
		# is verified separately; its calculation also has yield points.
		vechi_opace = b._altele
		if op == "citeste" or b._altele is l.get("opace_vii"):
			b._altele = date["a"]
			for text in vechi_opace:
				b._octeti -= len(text) + 1
				yield None
			for text in date["a"]:
				b._octeti += len(text) + 1
				yield None
		if op == "citeste":
			m = l["meta"]
			b._incarcat = True
			self.citit = True
			b._incarcare_index = None
			b._stare, b._motiv = m["stare"], m["motiv"]
			b._viu_bun, b._v_fisier, b._rele_la_citire = m["viu"], m["v_fisier"], m["rele"]
			b._antet = m["antet"]
			b._viu_semn = m.get("semn")
			b._dif_de_la = -1
			b._dif_tot = 0 if m.get("dif") is None else -1
			for fel, k in m.get("dif") or ():
				b._dif.setdefault((fel, k), 0)
			b.versiune += m["versiune"]
			b._ultima_scriere = b._ceas()
			self.uitate.clear()
		elif op == "scrie":
			for fel, harta in (("conf", b._confirmat), ("sg", b._sg)):
				for k, valeur in l[fel].items():
					if harta.get(k) == valeur and b._c.get(k) == date["c"].get(k):
						harta.pop(k, None)
					yield None
		elif not l["conflicte"]:
			b._antet = l["meta"]["antet"]
		stabil = b.versiune == l["v"] and not l["conflicte"]
		if op == "citeste" or l["meta"]["versiune"] != l["v"]:
			b._schimba()
		if op == "citeste" and stabil and l["v"] == 0:
			b.versiune_scrisa = b.versiune
		l["versiune_salvata"] = b.versiune if stabil else l["v"]

	def _gata(self, l):
		l["transport"].anuleaza()
		self.lucru = None
		if l["op"] in ("uneste", "migreaza"):
			if l["conflicte"]:
				self.asteptate.setdefault(l["op"], l["arg"])
			else:
				l["arg"].get("raspuns", lambda x: None)(l["meta"]["rez"])
		if l["op"] == "scrie" and self.b.murdar() and not l.get("amanat"):
			self.asteptate.setdefault("scrie", l["arg"])
		self._continua()

	def tic(self):
		de_la = self._cron()
		try:
			l = self.lucru
			if self.oprit:
				return
			if l is None:
				self._continua()
				return
			if self._cron() - l["de_la"] > self.TERMEN_S:
				raise RuntimeError("termenul procesului depasit")
			t = l["transport"]
			if l["captura"] is not None and t.terminat.is_set():
				raise RuntimeError(t.eroare or "copil oprit in timpul capturii")
			for _i in range(self.MESAJE_TIC):
				if self._cron() - de_la >= self.FELIE_S:
					break
				if l["captura"] is not None:
					if self.b.versiune != l["v"]:
						self._reia()
						return
					if l["de_trimis"] is None:
						try:
							l["de_trimis"] = next(l["captura"])
						except StopIteration:
							l["captura"] = None
							continue
					self.max_snapshot = max(self.max_snapshot, len(repr(l["de_trimis"])))
					if not t.trimite(l["de_trimis"]):
						break
					l["de_trimis"] = None
				elif l["aplicare"] is not None:
					try:
						next(l["aplicare"])
					except StopIteration:
						l["aplicare"] = None
						if l["op"] == "scrie":
							if not t.trimite(["publica", l["g"]]):
								raise RuntimeError("coada publicarii ocupata")
							l["publicat"] = True
						else:
							self._gata(l)
							return
				else:
					date = t.primeste()
					if date is None:
						if t.terminat.is_set():
							raise RuntimeError(t.eroare or "copil fara rezultat complet")
						break
					self._primeste(l, _proces().desface(date))
					if self.lucru is not l:
						return
		except RuntimeError as e:
			if self.lucru is not None and self.lucru["captura"] is not None and "dictionary" in str(e):
				self._reia()
			else:
				self._eroare(e)
		except Exception as e:
			self._eroare(e)
		finally:
			self.max_callback_ms = max(self.max_callback_ms, (self._cron() - de_la) * 1000)
			if self.lucru is not None and not self.oprit:
				self.ceas.start(self.PAUZA_MS, True)

	def _eroare(self, e):
		self.ultima_eroare = str(e)
		_jurnal("procesul culegerii: %s" % e)
		l = self.lucru
		if l is not None:
			l["transport"].anuleaza()
			self.lucru = None
			if l["op"] == "scrie":
				self.b._eroare(e)
			elif l["op"] in ("uneste", "migreaza"):
				l["arg"].get("raspuns", lambda x: None)(None)
		self.asteptate.clear()

	def goleste(self, motiv=B.COPIE, asteapta_s=ASTEPTARE_OPRIRE_S):
		if self.oprit:
			return False
		termen = self._cron() + asteapta_s
		self.ultima_eroare = None
		self.scrie(motiv)
		if self.lucru is not None and self.lucru["op"] in ("migreaza", "uneste") and self.lucru["meta"] is None:
			# Speculative preparation does not hold up live note persistence.
			self._reia()
		while self._cron() < termen:
			l = self.lucru
			if l is not None:
				l["transport"].progres.clear()
			self.tic()
			if self.ultima_eroare:
				return False
			if self.citit and not self.b.murdar() and self.lucru is not None and self.lucru["op"] in ("migreaza", "uneste") and self.lucru["meta"] is None:
				return True
			if self.lucru is None:
				if self.citit and not self.b.murdar():
					return True
				if not self.scrie(motiv):
					return False
			l = self.lucru
			if l is not None:
				t = l["transport"]
				if l["captura"] is not None and t.intrare.full() or l["captura"] is None and l["aplicare"] is None and t.iesire.empty():
					t.progres.wait(0.01)
		return False

	def inchide(self, asteapta_s=ASTEPTARE_OPRIRE_S):
		self.inchidere = True
		if self.citit and not self.oprit:
			# VPR1912A: at the interface exit no screen waits for the main thread, so the base already read is written
			# directly, as before the child (the rows are already text: one snapshot of references and one atomic
			# write). Through the child the snapshot went there and back as messages: 7.5 s on a 2.5 MB base on the
			# Viper 4K V20, 5.7 s of it on this process, and the exit step reached its 15 s limit with the write unfinished.
			# Any piece of work still running is cancelled first (its child stopped, a write of it not published).
			self.opreste()
			self.b._oprire = True
			if not self.b.murdar():
				return True
			return B.BazaCanale.la_oprire(self.b, asteapta_s)
		ok = self.goleste(B.OPRIRE, asteapta_s)
		self.opreste()
		self.b._oprire = True
		return ok

	def opreste(self):
		self.oprit = True
		self.g += 1
		self.ceas.stop()
		self.asteptate.clear()
		if self.lucru is not None:
			self.lucru["transport"].anuleaza(asteapta=True)
			self.lucru = None
		if self.retras is not None:
			self.retras.anuleaza(asteapta=True)
			self.retras = None
		if self.b._fir is not None and self.b._fir.is_alive():
			self.b._fir.join(ASTEPTARE_OPRIRE_S)
			if self.b._fir.is_alive():
				raise RuntimeError("lucrul anterior nu s-a oprit")


class _PasiProces(object):
	def __init__(self, p, op, argumente):
		self.rez, self.gata, self.asteapta = None, False, True
		def raspuns(rez):
			self.rez, self.gata = rez, True
		argumente["raspuns"] = raspuns
		p.pregateste(op, argumente)

	def pas(self):
		return not self.gata


def _instaleaza_proces(b, fabrica, dosar):
	# Executors and file systems injected by callers keep their contract.
	if type(b) is not B.BazaCanale or type(b._fs) is not B.SistemFisiere or type(b._contor) is not B.ContorZi or b._porneste_fir is not B._fir_implicit:
		return getattr(b, "_culegereProces", None)
	p = LucruProces(b, fabrica, dosar)
	b._culegereProces = p
	b.__class__ = _BazaProces
	return p


# ---------------------------------------------------------------- gathering

class Culegere(P.Culegator):
	"""The collector unit. Raw transponder reading and stopping during "Update" (opreste_pentru) belong to
	HdsPisteCanale.Collector; here access, PIDs, and image are also collected, and tracks only after PMT on a DVB
	channel. During "Update" (pause) tracks are not read (it reads them itself), but access, PIDs, and image are.
	Writing to disk belongs to the base (Startup), not the collector."""

	def __init__(self, nav, b=None, fabrica_ceas=None, cititor=None, evenimente=None, info_const=None, ceasornic=None,
			mod=None, rezerve=None, fir=None):
		"""thread: function(work) -> started thread, for the lamedb map (RezerveLamedb, in _key); None = on the spot, as
		before."""
		if info_const is None:
			from enigma import iServiceInformation as info_const
		self.b = b if b is not None else B.baza()
		P.Culegator.__init__(self, nav, P.BazaUnica(B, self.b), fabrica_ceas, cititor, evenimente, info_const,
			ceasornic, mod)
		try:
			fabrica = fabrica_ceas or P._ceasEnigma
			self.ceasVideo = fabrica()
			self.ceasVideo.callback.append(self._citesteVideo)
			self.ceasHbbtv = fabrica()
			self.ceasHbbtv.callback.append(self._citesteHbbtv)
			self._ev_hbbtv = getattr(self.ev, "evHBBTVInfo", None)
			# HbbTV tracker (Components/HdsHbbtv.Tracker) receives events from here: a single listener
			self.urmaritor_hbbtv = None
			# same for signal history (Components/HdsIstoricSemnal.Urmaritor)
			self.urmaritor_semnal = None
			self._ev_video = tuple(x for x in (getattr(self.ev, n, None) for n in ("evVideoSizeChanged",
				"evVideoProgressiveChanged", "evVideoFramerateChanged", "evVideoGammaChanged")) if x is not None)
			self._fir = fir
			self.rezerve = rezerve if rezerve is not None else RezerveLamedb(fir=fir)
			self._chei = set()
			self.note = 0
		except Exception:
			# P.Collector already put _event in nav.event: a half-made listener would throw at every zap
			# (dispatchEvent is called from C++), so it withdraws, and caller switches to previous collection
			self._retrage(mod is None)
			raise

	def _retrage(self, cu_setarea):
		try:
			self.nav.event.remove(self._eveniment)
		except ValueError:
			pass
		if cu_setarea:
			try:
				lista = P.initConfig().notifiers
				while self.laSchimbareSetare in lista:
					lista.remove(self.laSchimbareSetare)
			except Exception as e:
				_jurnal("setarea culegerii: %s" % e)

	def laSchimbareSetare(self, *argumente):
		"""Track setting changed: only raw reading stops (access and image do not depend on setting)."""
		if self.mod() != P.CULEGERE_TRANSPONDER:
			self.cititor.opreste()

	def _eveniment(self, ev):
		# called from C++ (Navigation.dispatchEvent, without try): an exception escaped from here stops the interface
		try:
			e = self.ev
			if ev == e.evStart:
				self.ceas.stop()
				self.cititor.opreste()
				self.ceasHbbtv.stop()
				self.ceasVideo.start(VIDEO_PORNIRE_MS, True)
				self._vazut()
			elif ev == getattr(e, "evEnd", None):
				self.ceas.stop()
				self.cititor.opreste()
				self.ceasVideo.stop()
				self.ceasHbbtv.stop()
			elif ev == e.evUpdatedInfo:
				self.ceas.start(self.LINISTE_MS, True)
			elif ev in self._ev_video:
				self.ceasVideo.start(VIDEO_MS, True)
			elif self._ev_hbbtv is not None and ev == self._ev_hbbtv:
				H = _hbbtv()
				if H is not None and H.hbbtv_pornit():
					self.ceasHbbtv.start(HBBTV_MS, True)
				else:
					self.ceasHbbtv.stop()
			if self.urmaritor_hbbtv is not None:
				self.urmaritor_hbbtv.eveniment(ev)
			if self.urmaritor_semnal is not None:
				self.urmaritor_semnal.eveniment(ev)
		except Exception as ex:
			_jurnal("eveniment %s: %s" % (ev, ex))

	def _vazut(self):
		try:
			ref = self.nav.getCurrentlyPlayingServiceReference()
			if ref is not None:
				self.b.vazut(ref.toString(), self.ceasornic())
		except Exception as e:
			_jurnal("vazut: %s" % e)

	def _curent(self):
		"""(text reference, key, service) of the running channel, or None."""
		ref = self.nav.getCurrentlyPlayingServiceReference()
		service = self.nav.getCurrentService()
		text = ref.toString() if ref is not None else ""
		k = X.cheie_din_ref(text) if text else None
		if not k or service is None:
			return None
		return text, k, service

	def _cheia(self, k):
		"""First note on a key in this boot, only when base has no row for it (a miss: base backup key map
		is made only then): row left under key before a rescan merges under k, only with a single other row
		in base on backup key and with a single service in lamedb on it, which is k itself (when it is the
		old one, lamedb not written yet after rescan or old channel exists: not guessed)."""
		if k in self._chei:
			return
		self._chei.add(k)
		try:
			# without the reserve key map (before merging the startup base), candidat_rezerva searches only this key, and lamedb
			# is read entirely on thread (RezerveLamedb with thread): nothing heavy on the interface thread
			if self.b.contine(k) or self.b.candidat_rezerva(k) is None:
				return
			r = B.cheie_rezerva(k)
			if r and self.rezerve.singurul(r) == k:
				self.b.cauta(k, rezerva=True)
		except Exception as e:
			_jurnal("cheia de rezerva: %s" % e)

	def _noteaza(self, k, grupe):
		self._cheia(k)
		self.note += 1
		rez = self.b.actualizeaza(k, grupe, "v", self.ceasornic())
		_anunta(k, grupe)
		return rez

	def _citeste(self):
		try:
			curent = self._curent()
			if curent is None:
				return
			text, k, service = curent
			info = service.info()
			c = self.info_const
			dvb = P.transponder_din_ref(text) is not None
			pmt = valori_pmt(info, c)
			grupe = {}
			if dvb and pmt is not None:
				grupe["pmt"] = pmt
				ca = valori_acces(info, c)
				if ca is not None:
					grupe["ca"] = ca
			mod = self.mod()
			piste = mod != P.CULEGERE_OPRITA and not self.pauza
			if piste and (pmt is not None or not dvb):
				self.citiri += 1
				rec = P.din_serviciu(service, c)
				if rec is not None:
					grupe.update(pistele(rec))
			if dvb and pmt is not None:
				grupe.update(valori_hbbtv(info, c))
			if grupe:
				self._noteaza(k, grupe)
			if piste and dvb and mod == P.CULEGERE_TRANSPONDER:
				self._citesteTransponder(text, service)
		except Exception as e:
			_jurnal("culegere: %s" % e)

	def _citesteHbbtv(self):
		"""AIT read by kernel (evHBBTVInfo): only hb and ap groups, on a DVB channel with PMT read."""
		try:
			# Settings can change while the AIT timer is pending.
			H = _hbbtv()
			if H is None or not H.hbbtv_pornit():
				return
			curent = self._curent()
			if curent is None:
				return
			text, k, service = curent
			info = service.info()
			if P.transponder_din_ref(text) is None or valori_pmt(info, self.info_const) is None:
				return
			grupe = valori_hbbtv(info, self.info_const)
			if grupe:
				self._noteaza(k, grupe)
		except Exception as e:
			_jurnal("HbbTV: %s" % e)

	def _citesteVideo(self):
		try:
			curent = self._curent()
			if curent is None:
				return
			_text, k, service = curent
			vd = valori_video(service.info(), self.info_const)
			if vd is None:
				return
			if vd[1] <= 0:
				# only codec: nothing to say about a known image (neither confirmation, nor new data)
				self._cheia(k)
				if self._inaltime_stiuta(k):
					return
			self._noteaza(k, {"vd": vd})
		except Exception as e:
			_jurnal("imaginea: %s" % e)

	def _inaltime_stiuta(self, k):
		rec = self.b.cauta(k)
		vd = B.valoare_grupa(rec, "vd") if rec else None
		return isinstance(vd, list) and len(vd) > 1 and isinstance(vd[1], int) and vd[1] > 0

	def _programeazaScrierea(self):
		"""Disk writing belongs to the base (tick from Startup), not 30 s after each collection."""


# ---------------------------------------------------------------- base clocks

class Pornire(object):
	"""Loading, threshold writing, retrying, migration and standby of the base (see module header)."""

	def __init__(self, b, nav=None, fabrica_ceas=None, config_=None, curata=None, versiune=None, dosar=B.DOSAR_VECHI,
			migreaza=None, cronometru=None, unire=None, zilnic=None, stb_activ=None):
		"""migrate: a function in one piece (b, folder) -> {file: state}, instead of piece-by-piece migration (probe);
		timer: the clock of migration and merge slices (seconds, only differences); merge: b -> an object with pas()
		and res (default HdsBazaPornire.Merge on files in `dosar`); daily, stb_activ: downloading from stb and setting
		it (probe)."""
		self.b = b
		self.nav = nav
		self.curata = curata or pornire_curata
		self.versiune = versiune or versiune_imagine
		self.dosar = dosar
		self._migreaza = migreaza
		self._cronometru = cronometru or getattr(time, "monotonic", time.time)
		self._pasi = None
		self.migrare = ASTEAPTA
		self.unire = ASTEAPTA
		self._unire = unire or self._unire_implicita
		self._unirePasi = None
		self._reiaUnirea = False
		self.cale_lamedb = os.path.join(dosar, "lamedb")
		self._amprentaLamedb = None
		self.zilnic = zilnic or BP.Zilnic()
		self._stb_activ = stb_activ or BP.stb_activ
		fabrica = fabrica_ceas or P._ceasEnigma
		self.proces = _instaleaza_proces(b, fabrica, dosar)
		self.ceasIncarcare = fabrica()
		self.ceasIncarcare.callback.append(self._incarca)
		self.ceasMigrare = fabrica()
		self.ceasMigrare.callback.append(self._laMigrare)
		self.ceasTic = fabrica()
		self.ceasTic.callback.append(self._tic)
		self.ceasUnire = fabrica()
		self.ceasUnire.callback.append(self._laUnire)
		self.ceasStandby = fabrica()
		self.ceasStandby.callback.append(self._reiaStandby)
		self._standbyReluari = 0
		# the base file is now read on a thread (HdsBazaCanale.preload); load() from INCARCARE_MS waits for it
		try:
			self.b.preincarca()
		except Exception as e:
			_jurnal("citirea pe fir: %s" % e)
		self.ceasIncarcare.start(INCARCARE_MS, True)
		self.ceasMigrare.start(MIGRARE_MS, True)
		self.ceasTic.start(TIC_MS, False)
		try:
			if config_ is None:
				from Components.config import config as config_
			config_.misc.standbyCounter.addNotifier(self._laStandby, initial_call=False)
		except Exception as e:
			_jurnal("standby: %s" % e)

	def _incarca(self):
		try:
			# Reading the build header can stall on busy storage. Use the existing
			# pool and only publish the string on the UI thread. Database loading
			# is independent of this optional field in the next saved header.
			import sys
			reactor = sys.modules.get("twisted.internet.reactor")
			if self.versiune is versiune_imagine and reactor is not None:
				versiune, publica = self.versiune, self.b.seteaza_imagine
				def citeste():
					reactor.callFromThread(publica, versiune())
				reactor.callInThread(citeste)
			else:
				self.b.seteaza_imagine(self.versiune())
		except Exception as e:
			_jurnal("versiune: %s" % e)
		try:
			self.b.incarca()
		except Exception as e:
			_jurnal("incarcarea: %s" % e)

	def _laStandby(self, *argumente):
		"""Standby entry: base writing on its thread, without waiting on interface thread (see header)."""
		self._standbyReluari = 0
		self._scrieLaStandby()

	def _scrieLaStandby(self):
		try:
			if self.b.salveaza(B.STANDBY):
				return
			# save(STANDBY) already removed base from POSTPONED; dirty and with writes allowed means write
			# thread is busy with another write: retries a bit later, does not wait here
			if self.b.murdar() and self.b.stare_scriere()[0] == B.SCRIE and self._standbyReluari < REIA_STANDBY_ORI:
				self._standbyReluari += 1
				self.ceasStandby.start(REIA_STANDBY_MS, True)
		except Exception as e:
			_jurnal("scrierea la standby: %s" % e)

	def _reiaStandby(self):
		self._scrieLaStandby()

	def _permisa(self):
		if not self.curata():
			return False
		try:
			if self.nav is not None and self.nav.getRecordings():
				return False
		except Exception:
			pass
		return True

	def _incearcaMigrarea(self):
		if not self._permisa():
			if self.migrare == ASTEAPTA:
				_jurnal("migrarea amanata: oprire neasteptata recenta sau inregistrare in curs")
			self.migrare = AMANATA
			return
		self.migrare = IN_CURS
		if self._migreaza is not None:
			try:
				rez = self._migreaza(self.b, self.dosar)
			except Exception as e:
				_jurnal("migrarea: %s" % e)
				rez = None
			self._dupaMigrare(rez)
			return
		try:
			self._pasi = _PasiProces(self.proces, "migreaza", {"dosar": self.dosar}) if self.proces else B.Migrare(self.b, self.dosar)
		except Exception as e:
			_jurnal("migrarea: %s" % e)
			self._dupaMigrare(None)
			return
		self._pasMigrare()

	def _pasMigrare(self):
		"""Migration pieces as long as a slice lasts (FELIE_MIGRARE_S); if there is still work, the migration clock resumes it after
		PAUZA_MIGRARE_MS, so the interface does not stall (the watchdog restarts it after 60 s without beating)."""
		inceput = self._cronometru()
		try:
			while self._pasi.pas():
				if getattr(self._pasi, "asteapta", False):
					self.ceasMigrare.start(ASTEPTARE_FIR_UNIRE_MS, True)
					return
				if self._cronometru() - inceput >= FELIE_MIGRARE_S:
					self.ceasMigrare.start(PAUZA_MIGRARE_MS, True)
					return
		except Exception as e:
			_jurnal("migrarea: %s" % e)
		rez, self._pasi = self._pasi.rez, None
		self._dupaMigrare(rez)

	def _dupaMigrare(self, rez):
		# a file left for incorrect clock resumes at tick, in same boot; rest, at next boot
		if isinstance(rez, dict) and B.CEAS_NEPOTRIVIT in rez.values():
			self.migrare = AMANATA
		else:
			self.migrare = GATA
			if self.unire == ASTEAPTA:
				self.ceasUnire.start(PAUZA_MIGRARE_MS, True)

	def _laMigrare(self):
		try:
			if self.migrare == IN_CURS and self._pasi is not None:
				self._pasMigrare()
			elif self.migrare == ASTEAPTA:
				self._incearcaMigrarea()
		except Exception as e:
			_jurnal("migrarea: %s" % e)

	# ------------------------------------------------ startup base (Components/HdsBazaPornire.py)

	def _unire_implicita(self, b):
		if self.proces is not None:
			return _PasiProces(self.proces, "uneste", {"imagine_baza": BP.cale_imagine(),
				"stb": os.path.join(self.dosar, os.path.basename(BP.CALE_STB)), "lamedb": self.cale_lamedb})
		# lamedb reading and backup key map on merge thread, not interface thread (3-10 s on 0.7.6),
		# and steps cut after slice (a 200-row chunk took 0.5 s on receiver CPU, 1.5-3 s in enigma2)
		return BP.Unire(b, cale_stb=os.path.join(self.dosar, os.path.basename(BP.CALE_STB)), cale_lamedb=self.cale_lamedb,
			fir=BP.fir_unire, felie_s=FELIE_MIGRARE_S)

	def _incearcaUnirea(self):
		if not self._permisa():
			if self.unire == ASTEAPTA:
				_jurnal("unirea bazei de pornire amanata: oprire neasteptata recenta sau inregistrare in curs")
			self.unire = AMANATA
			return
		self.unire = IN_CURS
		self._reiaUnirea = False
		self._amprentaLamedb = BP.amprenta(self.cale_lamedb)
		try:
			self._unirePasi = self._unire(self.b)
		except Exception as e:
			_jurnal("unirea bazei de pornire: %s" % e)
			self._dupaUnire(None)
			return
		self._pasUnire()

	def _pasUnire(self):
		"""Like migration: as long as a slice lasts (FELIE_MIGRARE_S; merge steps are also cut by it), then the merge clock resumes it
		after PAUZA_UNIRE_MS. When the merge waits for its thread (waiting), the clock returns after ASTEPTARE_FIR_UNIRE_MS, without
		spinning on the interface thread."""
		inceput = self._cronometru()
		try:
			while self._unirePasi.pas():
				if getattr(self._unirePasi, "asteapta", False):
					self.ceasUnire.start(ASTEPTARE_FIR_UNIRE_MS, True)
					return
				if self._cronometru() - inceput >= FELIE_MIGRARE_S:
					self.ceasUnire.start(PAUZA_UNIRE_MS, True)
					return
		except Exception as e:
			_jurnal("unirea bazei de pornire: %s" % e)
		rez, self._unirePasi = getattr(self._unirePasi, "rez", None), None
		self._dupaUnire(rez)

	def _dupaUnire(self, rez):
		# a file that awaited clock or a writable base resumes at tick, in same boot
		if isinstance(rez, dict) and (BP.CEAS in rez.values() or BP.NESCRIS in rez.values()):
			self.unire = AMANATA
		else:
			self.unire = GATA

	def _laUnire(self):
		try:
			if self.unire == IN_CURS and self._unirePasi is not None:
				self._pasUnire()
			elif self.unire in (ASTEAPTA, AMANATA) and self.migrare == GATA:
				self._incearcaUnirea()
		except Exception as e:
			_jurnal("unirea bazei de pornire: %s" % e)

	def _ticUnire(self):
		"""Daily download (with setting enabled) and merge resumption after new base or changed lamedb."""
		if self.zilnic.pas(bool(self._stb_activ())) == BP.NOU:
			self._reiaUnirea = True
		if self.migrare != GATA or self.unire in (ASTEAPTA, IN_CURS):
			return
		if self.unire == GATA and (self._reiaUnirea or BP.amprenta(self.cale_lamedb) != self._amprentaLamedb):
			self.unire = AMANATA
		if self.unire == AMANATA:
			self._incearcaUnirea()

	def _tic(self):
		try:
			self.b.reincearca()
			if self.migrare == AMANATA:
				self._incearcaMigrarea()
		except Exception as e:
			_jurnal("tic: %s" % e)
		try:
			self._ticUnire()
		except Exception as e:
			_jurnal("tic, baza de pornire: %s" % e)
		try:
			self.b.salveaza(B.PRAG)
		except Exception as e:
			_jurnal("tic: %s" % e)


# ---------------------------------------------------------------- note listeners

_ASCULTATORI = []


def asculta(functie):
	"""function(key, groups) after each collection note (both when value equals base value, and when a volatile value awaits
	second viewing): channel-by-channel collection (Components/HdsCulegereTotala.py) finds out this way a channel is ready.
	Called on enigma2 thread; an exception from it remains here."""
	if functie not in _ASCULTATORI:
		_ASCULTATORI.append(functie)


def nu_mai_asculta(functie):
	while functie in _ASCULTATORI:
		_ASCULTATORI.remove(functie)


def _anunta(k, grupe):
	for functie in list(_ASCULTATORI):
		try:
			functie(k, grupe)
		except Exception as e:
			_jurnal("ascultatorul notelor: %s" % e)


# ---------------------------------------------------------------- links with the rest of the image

_STARE = {"culegere": None, "pornire": None}


def porneste(session):
	"""Only once (from the channel list, Screens/HdsCautareCanale.porneste_culegator): merged collection and base
	clocks. -> collection (has opreste_pentru, for "Update")."""
	if _STARE["culegere"] is None:
		b = B.baza()
		# first base clocks: if collector doesn't start, base still loads, writes and migrates, and previous
		# collection (chosen by caller) notes via adapters, with access noted from display as before
		if _STARE["pornire"] is None:
			_STARE["pornire"] = Pornire(b, session.nav)
		_STARE["culegere"] = Culegere(session.nav, b, fir=BP.fir_unire)
		A.lasa_notarea_culegerii()
		H = _hbbtv()
		if H is not None:
			try:
				_STARE["culegere"].urmaritor_hbbtv = H.porneste(session, pe_nav=False)
			except Exception as e:
				_jurnal("urmaritorul HbbTV: %s" % e)
		# Signal history by position and transponder: events from collection (only one listener on
		# navigation), tuner reading on zap.
		try:
			from Components import HdsIstoricSemnal
			_STARE["culegere"].urmaritor_semnal = HdsIstoricSemnal.porneste(session.nav, pe_nav=False)
		except Exception as e:
			_jurnal("istoricul semnalului: %s" % e)
	return _STARE["culegere"]


def activ():
	return _STARE["culegere"] is not None


def la_oprire():
	"""Stopping or restarting the interface (mytest.py, after runReactor): synchronous write only if the database is dirty."""
	_istoric("la_oprire")
	b = B.baza_existenta()
	# writing from standby now runs on thread and can last as long as fsync on flash (7-9 s measured on SF8008): shutdown waits
	# for it up to ASTEPTARE_OPRIRE_S, so a shutdown requested immediately after standby does not skip what was found before
	return b.la_oprire(ASTEPTARE_OPRIRE_S) if b is not None else False


def _istoric(nume):
	"""Signal history (Components/HdsIstoricSemnal.py) on shutdown, copy and reset; do not discard."""
	try:
		from Components import HdsIstoricSemnal
		getattr(HdsIstoricSemnal, nume)()
	except Exception as e:
		_jurnal("istoricul semnalului, %s: %s" % (nume, e))


def opreste_scrierile():
	"""Before factory reset and flash: no database writes until the interface restarts."""
	_istoric("opreste_scrierile")
	B.baza().opreste_scrierile()


class Scrieri(object):
	"""For the code in data/menu.xml (factory reset): Writes.stop() = opreste_scrierile()."""

	@staticmethod
	def opreste():
		opreste_scrierile()


def inainte_de_copie():
	"""Before backup: dirty database is now written so it is included in the copy."""
	_istoric("inainte_de_copie")
	b = B.baza_existenta()
	return b.salveaza(B.COPIE, sincron=True) if b is not None else False
