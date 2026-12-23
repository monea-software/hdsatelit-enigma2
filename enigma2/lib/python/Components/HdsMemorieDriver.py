# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsMemorieDriver.py: the largest free chunk of kernel vmalloc memory and the full, unseen reboot of
# the receiver, in standby, when the chunk is too small.
#
# Why: at every stop of the enigma2 process, the video driver (HiSilicon) loses a 4 MB zone from vmalloc, until the
# receiver reboots. The platform daemon (showiframe) requests 33 MB in one chunk at its startup (34611200 bytes,
# lib/dvb/hdspazavideo.h); without it, radio station pictures and movies don't work until the receiver reboots. Restarting
# the interface doesn't help (the zones remain lost); rebooting the receiver does.
#
# MEASUREMENT (masoara, bucataLibera): the gaps between occupied zones in /proc/vmallocinfo, only in the kernel VMALLOC
# interval. vmallocinfo also lists modules (under lowmem; on Viper 4K V20 0xbe800000-0xbfe00000), and the gap from there to
# the beginning of the interval (~530 MB) is not memory where anything can be mapped. Interval: end = VMALLOC_END of ARM
# kernels on 32 bits (0xff800000, as in "Virtual kernel memory layout" at boot) or, on other architectures or when an entry
# exceeds it, the largest address listed; beginning = end - VmallocTotal (/proc/meminfo). VmallocChunk doesn't help: the
# 4.4 kernel writes it 0. Zones freed but not yet cleaned by the kernel are not listed; the kernel cleans them before
# refusing a mapping, so they count as free. A single reading is not trusted when it comes out below the threshold (Samples):
# with the TV on, the chunk drops often for a moment, so below the threshold it is read at every heartbeat of the watchdog
# and trusted only after one minute of consecutive readings below the threshold; above the threshold, one reading per minute.
#
# PRAG_KB (40 MB): below this, the chunk is definitely not enough (showiframe requests 33 MB; the rest is margin).
#
# The user never sees a message about this memory: the value appears only in the "Memory" screen in system
# info, in the watchdog screen and page (stare()), and in the watchdog log.
#
# a) After an update (reboot after installation from Screens/HdsActualizari.py, POST /api/updates-restart and
#    quick update from HdsWebControl/actualizari_web.py): codRepornireDupaActualizare() gives 2 (whole receiver)
#    when memory is below threshold and no recording is running, otherwise 3 (interface only, as before; with a
#    recording in progress TryQuitMainloop asks and waits as before). The path is still TryQuitMainloop.
# b) Reboot in standby (config.hds_paznic.repornire_noapte, Factory Yes; the setting name remained from when it was done
#    only at night): whenever the receiver stays in standby without interruption for at least STANDBY_MINIM_S (a short
#    exit from standby starts nothing), with memory below threshold or with picture and movie memory missing (watchdog
#    status, memorie_es=missing; trusted only if the receiver was awake in this boot, i.e., CALE_MINIM exists: after
#    a boot directly into standby the daemon doesn't have the mapping yet, and an older watchdog writes it as missing),
#    without recordings in progress or in the next INREGISTRARE_CURAND_S, without
#    a reboot question on screen, without background tasks and without image tasks (lucrariImagine), only after
#    UPTIME_MINIM_S from boot and with the clock set. Guard against chain reboots (CALE_NOAPTE, on internal memory):
#    at most once per receiver boot (the boot_id from request) and at least PAUZA_S between two reboots from here (a
#    clock behind the written time = too early). The value used is the smallest between the current measurement
#    and the smallest measured outside standby in this receiver boot (CALE_MINIM, written by heartbeat, pasMasuratoare):
#    in standby the decoder releases its mappings (on Viper 4K V20 62 MB in standby vs 45,7 MB with the TV
#    on, in the same boot), so in standby the measurement comes out better than with the TV on. Before rebooting,
#    the standby sign is written in CALE_NOAPTE; at the next boot (starts), with the fresh sign, the receiver enters
#    standby as if after a timer. The TV does not turn on: at boot nothing goes on CEC towards it, and entering standby
#    sends <Standby> only when the receiver was the active source (Components/HdsStandbyTv.py). c) The movie
# (or internet channel) that doesn't start due to lack of decoder memory (servicemp3: type "decoder", platform
#    daemon mapping missing; Components/HdsFilmRedare.py): the player requests refacereFilm(). With the same guards
#    as b), without the standby ones (hotarareFilm: receiver awake, on for at least FILM_UPTIME_MINIM_S, clock set,
#    once per boot and PAUZA_S from the last reboot from here, whatever it was, no recordings now or in the next
#    INREGISTRARE_CURAND_S, no reboot question, no tasks; mapping actually missing, not unread), the receiver reboots
#    entirely (TryQuitMainloop 2, after FILM_ARATARE_S with a short phrase on screen) and after boot starts the
#    movie (CALE_FILM, read once by starts(); movie in movie player, channel in its place), after the daemon has
#    its mapping (at most FILM_ASTEPTARE_S). When the mapping is back, the movie starts again, without reboot. No
#    reboot that cannot be done is called a failure: "The movie cannot start now." remains on screen. The standby
#    reboot setting does not stop c): the user requested the movie right now, and without a reboot it won't
# start. Every full reboot requested from here writes a row in the watchdog log (reason and measured value).
#
# First Amiko Viper 4K (V10, Components/HdsPlatforma.py, 0.6.3): the platform daemon is not the Dinobot showiframe
# and does not map 34611200 memory (enigma2 is not even built there with write protection, configure.ac). On V10 a), b)
# and c) the receiver never reboots (after an update only the interface restarts, as before 0.5.9); the measurement
# remains, only as information. If the V10 driver also crashes without its own memory, it is visible on the device
# (tester list) and protection is then handled by its daemon, not this one.
#
# Boards that are not HiSilicon (0.8.0): Dreambox DM900 and DM920, Vu+ 4K and other Broadcoms have the decoder with its own
# memory, and vmalloc is almost full from startup due to the board's mapped zones (DM900: VmallocChunk 36640 KB, DM920: 39308
# KB at rest, under PRAG_KB). There, a), b) and c) never reboot the receiver (_hisilicon, same sign as
# SystemInfo["HiSilicon"]); the measurement remains only as information.
#
# TEST on receiver (without corrupting memory): CALE_PROBA (/tmp, so it disappears by itself upon receiver reboot)
# with lines "prag_mb=N" (test threshold, 1-1024), "uptime_min_s=N" (how long the receiver must have run before
# rebooting to standby or for a movie, 0-86400), "standby_min_s=N" (how long it must stay in standby, 0-3600) and
# "dry=1" (dry test: where the receiver would reboot, only the line "Dry TEST" is written in the watchdog log;
# after an update only the interface restarts then, and in standby and for a movie nothing, once per interface
# startup, respectively for each movie). Nothing else.
#
# The file does not import anything from enigma2 on load: PC tests use it directly.

import json
import os
import threading
import time

PRAG_KB = 40 * 1024             # below that chunk it definitely won't fit (showiframe requests 34611200 bytes in one chunk)
MARIME_ES = 34611200            # shared memory of the video driver with showiframe (lib/dvb/hdspazavideo.h)
VMALLOC_END_ARM32 = 0xff800000  # arch/arm/include/asm/pgtable.h; Viper 4K V20: "vmalloc : 0xe0800000 - 0xff800000"
VARSTA_MASURATOARE_S = 60
ESANTION_S = 60                 # above threshold: one reading per minute (one vmallocinfo reading takes ~20 ms on Viper 4K V20)
CONFIRMARE_S = 10               # below threshold: one reading at every watchdog heartbeat
CONFIRMARI = 6                  # how many consecutive readings below threshold (one minute) until memory is considered below threshold

CALE_VMALLOCINFO = "/proc/vmallocinfo"
CALE_MEMINFO = "/proc/meminfo"
CALE_BOOT_ID = "/proc/sys/kernel/random/boot_id"
CALE_UPTIME = "/proc/uptime"
CALE_JURNAL = "/home/root/hds-watchdog.log"     # watchdog log (HdsPaznic.CALE_JURNAL)
CALE_MINIM = "/tmp/hds-memorie-minim"           # "boot_id liber_kb": the lowest measurement outside of standby
CALE_NOAPTE = "/home/root/hds-repornire-noapte"  # last standby reboot and standby flag (JSON)
CALE_PROBA = "/tmp/hds-memorie-proba"

COD_RECEPTOR = 2                # TryQuitMainloop: receiver reboot (enigma2.sh: /sbin/reboot)
COD_INTERFATA = 3               # TryQuitMainloop: interface restart

STANDBY_MINIM_S = 5 * 60        # how long the receiver stays in standby, without interruption, before reboot
INREGISTRARE_CURAND_S = 30 * 60  # no recording starting in this many seconds
UPTIME_MINIM_S = 2 * 3600       # no standby reboot earlier than this from receiver boot
PAUZA_S = 6 * 3600              # at least this much between two standby reboots (safeguard against chain reboots)
STANDBY_PROASPAT_S = 30 * 60    # standby flag older than this (wall clock) is ignored
CEAS_IN_URMA_S = 6 * 3600       # with different boot_id: how far behind the clock can be after boot (fake-hwclock)
SEMN_RAMAS_S = 5 * 60           # standby flag from the same boot, older than this: reboot was not performed
VERIFICARE_S = 60               # how often the heartbeat checks for standby reboot (standby is monitored at every heartbeat)
REPORNIRE_STANDBY_IMPLICIT = True

CALE_FILM = "/home/root/hds-film-dupa-repornire"  # movie to start after reboot for it (JSON)
FILM_UPTIME_MINIM_S = 5 * 60    # c): no movie reboot earlier than this from receiver boot
FILM_ARATARE_S = 3              # how long the short phrase stays on screen before reboot
FILM_ASTEPTARE_S = 90           # after boot: how long to wait for daemon mapping before starting movie anyway
FILM_PAS_MS = 1000              # how often to check, after boot, for mapping and main bar
REINCERCARE_S = 60              # same movie started again without reboot: at most once in this time
FAPTA_REPORNESTE = "reporneste"
FAPTA_REINCEARCA = "reincearca"
FAPTA_NIMIC = "nimic"
MOTIV_STANDBY = "standby"       # "reason" in CALE_NOAPTE: why the last reboot from here was performed (missing = standby)
MOTIV_FILM = "film"
MOTIV_DRIVER = "driver"     # NVR0612A: board driver locked (Components/HdsPazaDriverPlaca.py)


def _(text):
	try:
		import builtins
		return builtins._(text)
	except (AttributeError, ImportError, NameError):
		return text


def _log(text):
	print("[HdsMemorieDriver] %s" % text)


# ---------------------------------------------------------------- the measurement

def zone(date):
	"""Zones listed in vmallocinfo (bytes or text): [(start, end)], ordered. Corrupted lines are skipped."""
	if isinstance(date, bytes):
		date = date.decode("ascii", "replace")
	rez = []
	for rand in date.splitlines():
		p = rand.split()
		if len(p) < 2:
			continue
		a, semn, b = p[0].partition("-")
		if not semn:
			continue
		try:
			a, b = int(a, 16), int(b, 16)
			int(p[1])
		except ValueError:
			continue
		if b > a:
			rez.append((a, b))
	rez.sort()
	return rez


def vmallocTotalKb(date):
	"""VmallocTotal from /proc/meminfo (kB), or None."""
	if isinstance(date, bytes):
		date = date.decode("ascii", "replace")
	for rand in date.splitlines():
		if rand.startswith("VmallocTotal:"):
			try:
				return int(rand.split()[1])
			except (IndexError, ValueError):
				return None
	return None


def esteArm32(masina):
	m = (masina or "").lower()
	return m.startswith("arm") and not m.startswith("arm64")


def intervalVmalloc(zone_, total_kb, masina):
	"""(start, end) of the VMALLOC interval, or None without zones or without VmallocTotal."""
	if not zone_ or not total_kb or total_kb <= 0:
		return None
	sus = max(b for a, b in zone_)
	sfarsit = VMALLOC_END_ARM32 if (esteArm32(masina) and sus <= VMALLOC_END_ARM32) else sus
	inceput = sfarsit - int(total_kb) * 1024
	if inceput < 0:
		inceput = 0
	return inceput, sfarsit


def bucataLibera(date_vmalloc, date_meminfo, masina):
	"""The largest free chunk in the VMALLOC interval. -> {'liber_kb', 'start', 'end', 'total_kb', 'areas', 'es'} (es
	= how many MARIME_ES mappings are listed) or None when it cannot be calculated. Do not discard."""
	try:
		z = zone(date_vmalloc)
		total = vmallocTotalKb(date_meminfo)
		iv = intervalVmalloc(z, total, masina)
		if iv is None:
			return None
		inceput, sfarsit = iv
		gol = 0
		capat = inceput
		n = 0
		for a, b in z:
			if b <= inceput or a >= sfarsit:
				continue
			n += 1
			a = max(a, inceput)
			if a > capat:
				gol = max(gol, a - capat)
			capat = max(capat, min(b, sfarsit))
		if sfarsit > capat:
			gol = max(gol, sfarsit - capat)
		if not n:
			return None
		text = date_vmalloc.decode("ascii", "replace") if isinstance(date_vmalloc, bytes) else date_vmalloc
		es = sum(1 for r in text.splitlines() if len(r.split()) > 1 and r.split()[1] == str(MARIME_ES))
		return {"liber_kb": gol // 1024, "inceput": inceput, "sfarsit": sfarsit, "total_kb": total, "zone": n, "es": es}
	except Exception as e:
		_log("masuratoarea: %r" % (e,))
		return None


def _citeste(cale, maxim):
	with open(cale, "rb") as f:
		return f.read(maxim)


def masoara(cale_vmalloc=None, cale_meminfo=None, masina=None):
	"""Current measurement, read from /proc. -> dict (bucataLibera) or None. Do not discard."""
	try:
		date_v = _citeste(cale_vmalloc or CALE_VMALLOCINFO, 4 * 1024 * 1024)
		date_m = _citeste(cale_meminfo or CALE_MEMINFO, 16384)
	except (IOError, OSError) as e:
		_log("nu pot citi memoria nucleului: %s" % e)
		return None
	if masina is None:
		try:
			masina = os.uname()[4]
		except (AttributeError, OSError):
			masina = ""
	return bucataLibera(date_v, date_m, masina)


_cache = {"ora": None, "m": None}


def masuratoare(ceas=None, cititor=None):
	"""Measurement, redone at most once every VARSTA_MASURATOARE_S (monotonic clock)."""
	ceas = ceas or time.monotonic
	acum = ceas()
	if _cache["ora"] is None or acum - _cache["ora"] >= VARSTA_MASURATOARE_S or acum < _cache["ora"]:
		_cache["m"] = (cititor or masoara)()
		_cache["ora"] = acum
	return _cache["m"]


class Esantioane(object):
	"""Trusted measurement, from readings taken at the watchdog tick. A single reading is not enough: with the TV on, the
	largest chunk often drops for a moment (a transient driver mapping, or vmallocinfo read in chunks while it changes; on
	Viper 4K V20 one reading out of seven, up to half). Above the threshold, a reading is trusted immediately and is redone
	once every ESANTION_S; below the threshold, it is read at every tick (CONFIRMARE_S) and is trusted only after CONFIRMS
	consecutive readings below the threshold (one minute), with the largest value among them. Upon entering or exiting standby,
	everything starts over (the decoder frees or rebuilds its mappings)."""

	def __init__(self, ceas=None, masura=None, prag_=None, pe_fir=False):
		self.ceas = ceas or time.monotonic
		self.masura = masura or masoara
		self.prag = prag_ or prag
		self.standby = None
		self.ultima = None      # monotonic clock of the last reading
		self.sub = []           # readings below threshold, consecutive, not yet believed (at most CONFIRMATIONS)
		self.buna = None        # trusted measurement in the current state (dict from bucataLibera)
		# pe_fir (watchdog on the receiver, samples()): the reading is done on a thread and taken at the next tick. On Octagon
		# SF8008 measure() takes ~31 ms (vmallocinfo alone 24 ms, measured), meaning one
		# frame skipped on the main thread at every reading. Tests build Samples without pe_fir: immediate reading, as before.
		self.pe_fir = pe_fir
		self._fir = None
		self._gata = None       # (standby at start of reading, measurement), set by thread

	def pas(self, standby):
		"""A heartbeat (10 s). -> believed measurement now, or None. Do not discard."""
		try:
			acum = self.ceas()
			standby = bool(standby)
			if standby != self.standby:
				self.standby, self.ultima, self.sub, self.buna = standby, None, [], None
			if self.ultima is not None and 0 <= acum - self.ultima < (CONFIRMARE_S if self.sub else ESANTION_S):
				return self.buna
			gata, m = self._masoara(standby)
			if not gata:
				return self.buna
			self.ultima = acum
			if not m or m.get("liber_kb") is None:
				return self.buna
			if not subPrag(m, self.prag()):
				self.sub, self.buna = [], m
			else:
				self.sub = (self.sub + [m])[-CONFIRMARI:]
				if len(self.sub) >= CONFIRMARI:
					self.buna = max(self.sub, key=lambda x: x["liber_kb"])
		except Exception as e:
			_log("citirea memoriei: %r" % (e,))
		return self.buna

	def _masoara(self, standby):
		"""(done, measurement). Without pe_fir: immediate reading. With pe_fir: result of the reading started at a previous tick, if
		it is done and from the same state (standby or not); otherwise it starts the reading (if one is not already running)
		and returns (False, None): the measurement comes at the next tick (10 s), with the same trust rules."""
		if not self.pe_fir:
			return True, self.masura()
		gata = self._gata
		if gata is not None:
			self._gata = None
			if gata[0] == standby:
				return True, gata[1]
		fir = self._fir
		if fir is None or not fir.is_alive():
			def lucru(starea=standby):
				try:
					m = self.masura()
				except Exception as e:
					_log("citirea memoriei pe fir: %r" % (e,))
					m = None
				self._gata = (starea, m)
			fir = threading.Thread(target=lucru, name="HdsMemorieDriver")
			fir.daemon = True
			self._fir = fir
			fir.start()
		return False, None

	def valoare(self, standby=None):
		"""Believed measurement, only if from the requested state (None = any)."""
		if standby is not None and bool(standby) != self.standby:
			return None
		return self.buna


_esantioane = [None]


def esantioane():
	if _esantioane[0] is None:
		_esantioane[0] = Esantioane(pe_fir=True)
	return _esantioane[0]


def proba(cale=None):
	"""Test values from CALE_PROBA: {'prag_kb', 'uptime_min_s', 'standby_min_s', 'dry'}; only what is correctly written."""
	rez = {}
	try:
		with open(cale or CALE_PROBA, "r", encoding="utf-8") as f:
			text = f.read(512)
	except (IOError, OSError):
		return rez
	for rand in text.splitlines():
		cheie, semn, valoare = rand.partition("=")
		cheie, valoare = cheie.strip(), valoare.strip()
		if not semn:
			continue
		if cheie == "prag_mb" and valoare.isdigit() and 1 <= int(valoare) <= 1024:
			rez["prag_kb"] = int(valoare) * 1024
		elif cheie == "uptime_min_s" and valoare.isdigit() and int(valoare) <= 86400:
			rez["uptime_min_s"] = int(valoare)
		elif cheie == "standby_min_s" and valoare.isdigit() and int(valoare) <= 3600:
			rez["standby_min_s"] = int(valoare)
		elif cheie == "uscat" and valoare == "1":
			rez["uscat"] = True
	return rez


def prag(cale_proba=None):
	return proba(cale_proba).get("prag_kb", PRAG_KB)


def subPrag(m, prag_kb=None):
	"""True / False; None when there is no measurement (then nothing is done)."""
	if not m or m.get("liber_kb") is None:
		return None
	return m["liber_kb"] < (PRAG_KB if prag_kb is None else prag_kb)


def mb(kb):
	return int(kb) // 1024


# ---------------------------------------------------------------- texts (only information, no message)

def textValoare(liber_kb, prag_kb):
	"""Status line (screen and watchdog page)."""
	return _("Memoria decodorului: cea mai mare bucată liberă are %d MB (prag %d MB).") % (mb(liber_kb), mb(prag_kb))


def textEliberare(activ):
	"""What happens to memory when it runs out: after standby reboot setting."""
	if activ:
		return _("Memoria decodorului se eliberează singură în standby.")
	return _("Memoria decodorului se eliberează la o repornire a receptorului.")


def stare(m=None, prag_kb=None, cale_proba=None, activ=None):
	"""For information screens and pages: {'liber_kb', 'prag_kb', 'sub_prag', 'text', 'release'}. Below the threshold, the
	text also receives the release sentence. Do not discard."""
	rez = {"liber_kb": -1, "prag_kb": PRAG_KB, "sub_prag": False, "text": "", "eliberare": ""}
	try:
		if m is None:
			# believed measurement from heartbeat; without it (before the first minute), a reading of at most one minute
			m = esantioane().valoare() or masuratoare()
		p = prag(cale_proba) if prag_kb is None else prag_kb
		rez["prag_kb"] = p
		if not m:
			return rez
		rez["liber_kb"] = int(m["liber_kb"])
		rez["sub_prag"] = bool(subPrag(m, p))
		rez["text"] = textValoare(m["liber_kb"], p)
		if rez["sub_prag"]:
			rez["eliberare"] = textEliberare(activaStandby() if activ is None else activ)
			rez["text"] += " " + rez["eliberare"]
	except Exception as e:
		_log("starea: %r" % (e,))
	return rez


# ---------------------------------------------------------------- watchdog log

def scrieJurnal(text, cale=None, ceas=None):
	"""A line in the watchdog log, in its format ("YYYY-MM-DD HH:MM:SS text"). Do not discard."""
	t = (ceas or time.time)()
	rand = "%s %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(t)), text)
	try:
		fd = os.open(cale or CALE_JURNAL, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644)
		try:
			os.write(fd, rand.encode("utf-8", "replace"))
		finally:
			os.close(fd)
		return True
	except (IOError, OSError) as e:
		_log("jurnalul paznicului: %s" % e)
		return False


def randJurnal(motiv, m, prag_kb, acum_kb=None, lipsa_es=False):
	"""acum_kb: measurement in standby, when the value used is the lowest from outside standby. lipsa_es: picture
	and movie memory is missing (watchdog state)."""
	rand = "repornesc receptorul (%s): cea mai mare bucata libera din vmalloc %d KB, prag %d KB" % (
		motiv, int(m["liber_kb"]) if m else -1, int(prag_kb))
	if m and acum_kb is not None and int(acum_kb) != int(m["liber_kb"]):
		rand += " (cea mai mica in afara standby-ului; acum %d KB)" % int(acum_kb)
	if lipsa_es:
		rand += "; memoria pozelor si a filmelor lipseste"
	return rand


# ---------------------------------------------------------------- a) reboot after an update

def hotarareActualizare(m, prag_kb, inregistrari):
	"""COD_RECEPTOR when memory is below threshold and no recording works; otherwise COD_INTERFATA (as before)."""
	if inregistrari:
		return COD_INTERFATA
	if subPrag(m, prag_kb):
		return COD_RECEPTOR
	return COD_INTERFATA


def _inregistrariAcum(sesiune):
	"""How many recordings are running now (enigma2 session); -1 when it cannot be read (then it does not reboot entirely)."""
	nav = getattr(sesiune, "nav", None)
	if nav is None:
		try:
			import NavigationInstance
			nav = NavigationInstance.instance
		except ImportError:
			nav = None
	if nav is None:
		return -1
	try:
		return len(nav.getRecordings() or [])
	except Exception:
		return -1


_ultim = [COD_INTERFATA]


def ultimulCod():
	"""Code given by the last call of codRepornireDupaActualizare (quick update message)."""
	return _ultim[0]


def codRepornireDupaActualizare(sesiune=None, m=None, prag_kb=None, inregistrari=None, jurnal=None):
	"""Code for TryQuitMainloop after an installed update. The measurement is read now (not from cache). At
	COD_RECEPTOR it writes the line in the watchdog log. Do not discard: at any COD_INTERFATA error."""
	# 0.7.7 (DRV): the update changed the board driver (Components/HdsActualizari.SEMN_DRIVER_NOU): the new
	# driver loads only at receiver startup, so the entire receiver, whatever the memory (an ongoing recording
	# asks it TryQuitMainloop, and the quick update waits for its end, as before)
	try:
		if _driverNou():
			_ultim[0] = COD_RECEPTOR
			_log("dupa actualizare: driverul placii s-a schimbat, repornesc receptorul")
			return COD_RECEPTOR
	except Exception as e:
		_log("driverul placii: %r" % (e,))
	if _dreamOaspete():
		_ultim[0] = COD_RECEPTOR
		return COD_RECEPTOR
	try:
		if m is None:
			# believed measurement from outside standby (a moment of low memory does not reboot the receiver); without it,
			# a reading now
			m = esantioane().valoare(False) or masoara()
		p = prag() if prag_kb is None else prag_kb
		if inregistrari is None:
			inregistrari = _inregistrariAcum(sesiune)
		cod = hotarareActualizare(m, p, inregistrari != 0)
		if cod == COD_RECEPTOR and not _cuMemorieEs():
			_log("dupa actualizare: memoria e sub prag, dar placa nu are memoria demonului sau nu e HiSilicon (V10, ZGEMMA H8, Dreambox): numai interfata")
			_ultim[0] = COD_INTERFATA
			return COD_INTERFATA
		if cod == COD_RECEPTOR and proba().get("uscat"):
			(jurnal or scrieJurnal)("PROBA uscata: " + randJurnal("dupa actualizare", m, p) + "; repornesc numai interfata")
			_log("proba uscata dupa actualizare: as reporni receptorul, repornesc numai interfata")
			_ultim[0] = COD_INTERFATA
			return COD_INTERFATA
		_ultim[0] = cod
		if cod == COD_RECEPTOR:
			(jurnal or scrieJurnal)(randJurnal("dupa actualizare", m, p))
			_log("dupa actualizare: repornesc receptorul (%d KB liberi dintr-o bucata, prag %d KB)" % (m["liber_kb"], p))
		elif m is not None and subPrag(m, p):
			_log("dupa actualizare: memoria e sub prag, dar merge o inregistrare: numai interfata")
		return cod
	except Exception as e:
		_log("codul repornirii: %r" % (e,))
		_ultim[0] = COD_INTERFATA
		return COD_INTERFATA


def _dreamOaspete():
	try:
		from Components.HdsPlatforma import dreamOaspete
	except ImportError:
		return False
	return dreamOaspete()


def _driverNou():
	"""True while a board driver installed at current boot awaits receiver reboot (0.7.7, DRV);
	without update module (PC tests) False, no line in log"""
	try:
		from Components.HdsActualizari import repornire_receptor_ceruta
	except ImportError:
		return False
	return repornire_receptor_ceruta()


def textRepornire(cod):
	if cod == COD_RECEPTOR:
		try:
			if _driverNou():
				from Components.HdsActualizari import text_driver_nou
				return text_driver_nou(numaratoare=True)
		except Exception:
			pass
		if _dreamOaspete():
			return _("Actualizarea s-a instalat.") + " " + _("Receptorul repornește...")
		return _("Actualizarea s-a instalat. Receptorul se repornește acum, ca să elibereze memoria decodorului.")
	return _("Actualizarea s-a instalat. Interfața se repornește acum.")


# ---------------------------------------------------------------- lowest measurement outside of standby

def bootId(cale=None):
	try:
		with open(cale or CALE_BOOT_ID, "r", encoding="utf-8") as f:
			return f.read(64).strip() or "?"
	except (IOError, OSError):
		return "?"


def citesteMinim(cale=None, boot=None):
	"""Lowest measurement (KB) taken outside standby in this receiver boot, or None."""
	try:
		with open(cale or CALE_MINIM, "r", encoding="utf-8") as f:
			b, liber = f.read(128).split()
		return int(liber) if b == (boot or bootId()) else None
	except (IOError, OSError, ValueError):
		return None


def noteazaMinim(liber_kb, cale=None, boot=None):
	"""Keeps the lowest measurement outside standby (writes only when it drops). Do not discard."""
	try:
		liber_kb = int(liber_kb)
		if liber_kb < 0:
			return
		vechi = citesteMinim(cale, boot)
		if vechi is not None and vechi <= liber_kb:
			return
		cale = cale or CALE_MINIM
		with open(cale + ".nou", "w", encoding="utf-8") as f:
			f.write("%s %d\n" % (boot or bootId(), liber_kb))
		os.replace(cale + ".nou", cale)
	except (IOError, OSError, ValueError, TypeError) as e:
		_log("cea mai mica masuratoare: %r" % (e,))


_minimLacat = threading.Lock()
_minimCereri = {}
_minimInLucru = False


def noteazaMinimFundal(liber_kb, cale=None, boot=None):
	"""Writing the minimum from watchdog heartbeat; gathers values until disk finishes."""
	global _minimInLucru
	cheie = (cale, boot)
	with _minimLacat:
		_minimCereri[cheie] = min(liber_kb, _minimCereri.get(cheie, liber_kb))
		if _minimInLucru:
			return
		_minimInLucru = True
	def lucru():
		global _minimInLucru
		while True:
			with _minimLacat:
				if not _minimCereri:
					_minimInLucru = False
					return
				cheie = next(iter(_minimCereri))
				valoare = _minimCereri.pop(cheie)
			try:
				noteazaMinim(valoare, *cheie)
			except Exception as e:
				_log("minimul pe fir: %s" % type(e).__name__)
	try:
		import _thread
		_thread.start_new_thread(lucru, ())
	except Exception:
		with _minimLacat:
			_minimInLucru = False


def pasMasuratoare(standby, cale_minim=None, boot=None, esant=None, pe_fir=False):
	"""From watchdog heartbeat (10 s): memory readings (Samples, also in standby, for reboot) and, outside
	standby, the lowest believed measurement from this boot. Nothing on screen. Do not discard."""
	from Components.HdsResursePC import pePC
	if pePC():
		return
	try:
		s = bool(standby())
		m = (esant or esantioane()).pas(s)
		if not s and m and m.get("liber_kb") is not None:
			(noteazaMinimFundal if pe_fir else noteazaMinim)(m["liber_kb"], cale_minim, boot)
	except Exception as e:
		_log("cea mai mica masuratoare: %r" % (e,))


# ---------------------------------------------------------------- b) reboot to standby

def initConfig():
	"""config.hds_paznic.repornire_noapte (in the watchdog subsection, with its settings)."""
	from Components.config import config, ConfigYesNo
	from Components import HdsPaznic
	HdsPaznic.initConfig()
	if "repornire_noapte" not in config.hds_paznic.dict():
		config.hds_paznic.repornire_noapte = ConfigYesNo(default=REPORNIRE_STANDBY_IMPLICIT)


def activaStandby():
	try:
		initConfig()
		from Components.config import config
		return bool(config.hds_paznic.repornire_noapte.value)
	except Exception as e:
		_log("setarea repornirii in standby: %r" % (e,))
		return False


def hotarareStandby(activ, standby_s, local, acum, ultima, boot, uptime_s, m, prag_kb, inregistrari, urmatoarea,
		intrebare, lucrari, lipsa_es=False, standby_minim=None, uptime_minim=None):
	"""Reboot in standby, no effects. standby_s = how many seconds the receiver has been in standby without interruption
	(None = awake); local = time.localtime(now); last = line from CALE_NOAPTE ({} if none); boot = current
	boot_id; lipsa_es = picture and movie memory is missing, seen after the receiver was awake in this boot.
	-> (True, "") or (False, short reason)."""
	if not activ:
		return False, "oprita din setari"
	if standby_s is None:
		return False, "receptorul nu e in standby"
	if standby_s < (STANDBY_MINIM_S if standby_minim is None else standby_minim):
		return False, "in standby de prea putin timp"
	if local.tm_year < 2024:
		return False, "ceasul nu e potrivit"
	ultima = ultima or {}
	if ultima.get("boot") and ultima.get("boot") == boot:
		return False, "o data pe pornire"
	try:
		ora = float(ultima.get("ora") or 0)
	except (TypeError, ValueError):
		ora = 0
	if ora > 0 and acum - ora < PAUZA_S:
		# and with clock behind written time (after boot, before NTP): too early
		return False, "alta repornire de curand"
	if uptime_s is None or uptime_s < (UPTIME_MINIM_S if uptime_minim is None else uptime_minim):
		return False, "pornit de prea putin timp"
	if not lipsa_es:
		if not m:
			return False, "memoria nu se poate masura"
		if not subPrag(m, prag_kb):
			return False, "memoria e peste prag"
	if inregistrari is None or inregistrari != 0:
		return False, "inregistrare in curs"
	if urmatoarea and urmatoarea > 0 and urmatoarea - acum < INREGISTRARE_CURAND_S:
		return False, "inregistrare in urmatoarele 30 de minute"
	if intrebare:
		return False, "intrebare de repornire pe ecran"
	if lucrari:
		return False, "lucrare in curs: %s" % ", ".join(lucrari)
	return True, ""


def citesteNoaptea(cale=None):
	try:
		with open(cale or CALE_NOAPTE, "r", encoding="utf-8") as f:
			d = json.loads(f.read(4096))
		return d if isinstance(d, dict) else {}
	except (IOError, OSError, ValueError):
		return {}


def scrieNoaptea(d, cale=None):
	cale = cale or CALE_NOAPTE
	try:
		with open(cale + ".nou", "w", encoding="utf-8") as f:
			f.write(json.dumps(d, sort_keys=True))
			f.flush()
			os.fsync(f.fileno())
		os.replace(cale + ".nou", cale)
		return True
	except (IOError, OSError) as e:
		_log("nu pot scrie %s: %s" % (cale, e))
		return False


def uptime(cale=None):
	try:
		with open(cale or CALE_UPTIME, "r", encoding="utf-8") as f:
			return float(f.read(64).split()[0])
	except (IOError, OSError, ValueError, IndexError):
		return None


def lucrariImagine():
	"""Image tasks running now: short names. Each is asked separately; an error in one does not stop the others
	(and does not count it as ongoing)."""
	rez = []
	for nume, functie in _LUCRARI:
		try:
			if functie():
				rez.append(nume)
		except Exception as e:
			_log("lucrarea %s: %r" % (nume, e))
	return rez


def _scanareDetaliata():
	"""Detailed scan (channel by channel collection), started from menu or web."""
	from Components import HdsCulegereTotala
	return bool(HdsCulegereTotala.in_curs())


CALE_CULEGERE_NOAPTE = "/tmp/hds-culegere.pid"   # nightly detailed scan started from outside enigma2


def _scanareDeNoapte(cale=None):
	"""Nightly detailed scan schedule (separate process): its file with pid, with process alive."""
	try:
		with open(cale or CALE_CULEGERE_NOAPTE, "r", encoding="utf-8") as f:
			pid = int(f.read(32).split()[0])
	except (IOError, OSError, ValueError, IndexError):
		return False
	return pid > 0 and os.path.exists("/proc/%d" % pid)


def _semnOcupat():
	"""Watchdog busy flag: channel scan, track reading, antenna rotation."""
	from Components import HdsPaznic
	motive, pana = HdsPaznic.bataie().semn()
	return bool(motive)


def _copiaSetarilor():
	"""Settings backup (and the automatic, daily one)."""
	from Components import HdsCopieSetari
	return bool(HdsCopieSetari.ocupat())


def _actualizarile():
	"""Searching or installing an update and quick update (daily check is a search)."""
	from Components import HdsActualizari
	a = HdsActualizari.actualizari
	return bool(a.ocupat() or getattr(a, "rapid", False))


# The guide (Components/HdsEpgSalvare.py) is written upon entering standby and once every 6 hours, on its thread, in a
# few seconds (STANDBY_MINIM_S covers the one from entry), and enigma2 writes it anyway upon exit: it does not stop
# the reboot. Tasks from job_manager are given by stareReceptor. Transmissions to the browser and local relays are
# enigma2 recordings (nav.getRecordings), so they are covered by the recording condition.
_LUCRARI = [
	("scanarea detaliata", _scanareDetaliata),
	("scanarea detaliata de noapte", _scanareDeNoapte),
	("scanare, piste sau antena", _semnOcupat),
	("copia setarilor", _copiaSetarilor),
	("actualizarile", _actualizarile),
]


def _masuraStandby():
	"""Believed measurement in standby (Samples, from heartbeat), or None."""
	return esantioane().valoare(True)


def _cuMemorieEs():
	"""True only when reboots from here make sense on the board: a HiSilicon board (_hisilicon; False on Dreambox and
	other Broadcoms) and HdsPlatforma.cuMemorieEs() (False on V10 and ZGEMMA H8). True when the platform module cannot
	load (previous behavior)."""
	from Components.HdsResursePC import pePC
	if pePC() or not _hisilicon():
		return False
	try:
		try:
			from Components import HdsPlatforma
		except ImportError:      # PC tests load the file alone, without Components package
			import importlib.util
			spec = importlib.util.spec_from_file_location("HdsPlatforma", os.path.join(os.path.dirname(
				os.path.abspath(__file__)), "HdsPlatforma.py"))
			HdsPlatforma = importlib.util.module_from_spec(spec)
			spec.loader.exec_module(HdsPlatforma)
		return HdsPlatforma.cuMemorieEs()
	except Exception as e:
		_log("platforma: %r" % (e,))
		return True


# the signs of the HiSilicon boards, same as SystemInfo["HiSilicon"] and Hds/DabT2/sesiuni8001.SEMNE_HISILICON (also written here:
# the file arrives alone, as a test package, on images where sesiuni8001 does not have them)
SEMNE_HISILICON = ("proc/hisi", "proc/msp", "usr/bin/hihalt", "usr/lib/hisilicon")


def _hisilicon(radacina=None):
	"""True on HiSilicon boards, the only ones where the video driver loses vmalloc areas (SEMNE_HISILICON). On Broadcom
	(Dreambox DM900 and DM920, Vu+ 4K) the decoder has its own memory, and vmalloc is almost full from startup with the board's
	mapped areas (DM900: VmallocChunk 36640 KB at rest): there the measurement remains information, it does not reboot anything.
	Without /proc/stb (PC emulator, an unread state): True, as before. root: a fake receiver (tests from PC; default
	HDS_PAZA_RADACINA, like HdsPlatforma). The board does not change while the receiver is running: it is read once (the interface
	thread no longer touches the disk)."""
	rad = radacina or os.environ.get("HDS_PAZA_RADACINA") or "/"
	if rad not in _placaHisi:
		_placaHisi[rad] = (any(os.path.exists(os.path.join(rad, c)) for c in SEMNE_HISILICON) or
			not os.path.isdir(os.path.join(rad, "proc", "stb")))
	return _placaHisi[rad]


_placaHisi = {}


def _memoriaEsLipsa():
	"""Picture and movie memory is missing now (state written by watchdog, from a live watchdog)."""
	from Components import HdsPaznic
	s = HdsPaznic.stareEs()
	return bool(s.get("ruleaza")) and s.get("memorie_es") == HdsPaznic.MEMORIE_ES_LIPSA


class RepornireStandby(object):
	"""Reboot in standby, requested from the watchdog tick (HdsPaznic.Tick.step, at 10 s): standby is monitored at
	every tick, the rest at most once every VERIFICARE_S."""

	def __init__(self, ceas=None, ceas_perete=None, activ=None, standby=None, masura=None, receptor=None, lucrari=None,
			cale_noapte=None, cale_proba=None, uptime_=None, reporneste=None, jurnal=None, minim=None, boot=None,
			lipsa_es=None, memorie_es=None):
		self.ceas = ceas or time.monotonic
		self.ceasPerete = ceas_perete or time.time
		self.activ = activ or activaStandby
		self.standby = standby or _inStandby
		self.masura = masura or _masuraStandby
		self.receptor = receptor or _stareReceptor
		self.lucrari = lucrari or lucrariImagine
		self.caleNoapte = cale_noapte
		self.caleProba = cale_proba
		self.uptime = uptime_ or uptime
		self.reporneste = reporneste or _repornesteReceptorul
		self.jurnal = jurnal or scrieJurnal
		self.minim = minim or citesteMinim
		self.boot = boot or bootId
		self.lipsaEs = lipsa_es or _memoriaEsLipsa
		# False on V10, ZGEMMA H8 and on boards that are not HiSilicon (Dreambox DM900/DM920, Vu+ 4K): no reboot from here
		self.cuMemorieEs = memorie_es or _cuMemorieEs
		self.standbyDe = None   # monotonic clock from which the receiver stays in standby without interruption (None = awake)
		self.ultima = None
		self.motiv = ""
		self.ceruta = False     # reboot (or dry run) requested by this process: nothing more until exit

	def pas(self):
		"""-> True when reboot requested. Do not discard."""
		try:
			acum_m = self.ceas()
			if self.standby():
				if self.standbyDe is None or acum_m < self.standbyDe:
					self.standbyDe = acum_m
			else:
				self.standbyDe = None
			if self.ultima is not None and 0 <= acum_m - self.ultima < VERIFICARE_S:
				return False
			self.ultima = acum_m
			self._semnRamas()
			return self._verifica(acum_m)
		except Exception as e:
			_log("repornirea in standby: %r" % (e,))
			return False

	def _semnRamas(self):
		"""Standby flag written in this boot, but receiver is still running (TryQuitMainloop did not close):
		remove it, so a later, manual boot does not enter standby."""
		d = citesteNoaptea(self.caleNoapte)
		if d.get("standby") and d.get("boot") == self.boot() and self.ceasPerete() - float(d.get("ora", 0)) > SEMN_RAMAS_S:
			d["standby"] = 0
			scrieNoaptea(d, self.caleNoapte)
			_log("repornirea in standby nu s-a facut: semnul standby scos")

	def _verifica(self, acum_m):
		if self.ceruta or not self.cuMemorieEs():
			return False
		pr = proba(self.caleProba)
		activ = bool(self.activ())
		standby_s = None if self.standbyDe is None else acum_m - self.standbyDe
		standby_minim = pr.get("standby_min_s", STANDBY_MINIM_S)
		# expensive queries (vmallocinfo, recordings, tasks) only with setting enabled, after standby minutes
		if not activ or standby_s is None or standby_s < standby_minim:
			return False
		acum = self.ceasPerete()
		local = time.localtime(acum)
		d = citesteNoaptea(self.caleNoapte)
		boot = self.boot()
		m = self.masura()
		acumKb = m["liber_kb"] if m else None
		ziua = self.minim()
		if m and ziua is not None and ziua < m["liber_kb"]:
			m = dict(m, liber_kb=ziua)
		# missing picture memory is trusted only if the receiver was awake in this boot (there is a trusted measurement from
		# outside standby): after a boot directly into standby the daemon does not perform its mapping until the first channel,
		# and the r6 watchdog would write it as missing (without this guard: a reboot every PAUZA_S while in standby)
		lipsa = bool(self.lipsaEs()) and ziua is not None
		p = pr.get("prag_kb", PRAG_KB)
		r = self.receptor() or {}
		da, motiv = hotarareStandby(activ, standby_s, local, acum, d, boot, self.uptime(), m, p,
			r.get("inregistrari", -1), r.get("urmatoarea", 0), r.get("intrebare_pe_tv", False),
			list(r.get("lucrari_nume") or []) + self.lucrari(), lipsa, standby_minim, pr.get("uptime_min_s"))
		if not da:
			if motiv != self.motiv:
				_log("repornirea in standby nu se face: %s" % motiv)
			self.motiv = motiv
			return False
		self.ceruta = True
		if pr.get("uscat"):
			# dry run: all the way, without disk flag and without reboot (once per interface boot)
			self.jurnal("PROBA uscata: " + randJurnal("in standby", m, p, acumKb, lipsa) + "; nu repornesc")
			_log("proba uscata: as reporni receptorul acum (%s KB, prag %d KB)" % (m["liber_kb"] if m else "?", p))
			return True
		if not scrieNoaptea({"zi": time.strftime("%Y-%m-%d", local), "ora": int(acum), "standby": 1,
				"liber_kb": int(m["liber_kb"]) if m else -1, "prag_kb": int(p), "boot": boot, "lipsa_es": int(lipsa),
					"motiv": MOTIV_STANDBY},
				self.caleNoapte):
			# without disk flag it could reboot in a loop or wake the TV: do not reboot
			self.ceruta = False
			return False
		self.jurnal(randJurnal("in standby", m, p, acumKb, lipsa))
		_log("in standby: repornesc receptorul (%s KB liberi dintr-o bucata, prag %d KB)" % (m["liber_kb"] if m else "?", p))
		self.reporneste()
		return True


def _inStandby():
	from Screens import Standby
	return Standby.inStandby is not None


def _stareReceptor():
	"""Recordings, next recording, reboot query, and background tasks (HdsAlimentare)."""
	from Screens import Standby
	s = getattr(Standby.inStandby, "session", None)
	if s is None:
		return {}
	from Components.HdsAlimentare import stareReceptor
	r = stareReceptor(s, Standby=Standby)
	r["lucrari_nume"] = ["lucrari in fundal (%d)" % r["lucrari"]] if r.get("lucrari") else []
	return r


def _repornesteReceptorul():
	"""Safe image path (TryQuitMainloop 2, like Reboot from menu): in standby, without recordings and tasks, it
	closes itself and enigma2.sh reboots the receiver."""
	from Screens import Standby
	s = getattr(Standby.inStandby, "session", None)
	if s is None:
		_log("repornirea in standby: fara sesiune")
		return
	# if the Standby screen were to close on exit, waking up sends nothing via CEC (like a timer)
	try:
		from Components import HdsStandbyTv
		HdsStandbyTv.trezitDeTemporizator()
	except Exception as e:
		_log("CEC la repornire: %r" % (e,))
	s.open(Standby.TryQuitMainloop, COD_RECEPTOR)


_repornire = [None]


def repornireStandby():
	if _repornire[0] is None:
		_repornire[0] = RepornireStandby()
	return _repornire[0]


# ---------------------------------------------------------------- c) the movie that does not start due to lack of memory

def numarMapari(date_vmalloc):
	"""How many MARIME_ES mappings vmallocinfo lists (like hisiCountEsMaps from lib/dvb/hdspazavideo.h)."""
	if isinstance(date_vmalloc, bytes):
		date_vmalloc = date_vmalloc.decode("ascii", "replace")
	n = 0
	for rand in (date_vmalloc or "").splitlines():
		p = rand.split()
		if len(p) > 1 and p[0].startswith("0x") and p[1] == str(MARIME_ES):
			n += 1
	return n


def mapareEs(cale=None):
	"""1 when the platform daemon has the movie memory mapping (vmallocinfo lists it), 0 when not, -1 when vmallocinfo
	cannot be read (then it is unknown, so nothing is rebooted). Read now, not from cache."""
	try:
		date = _citeste(cale or CALE_VMALLOCINFO, 4 * 1024 * 1024)
	except (IOError, OSError) as e:
		_log("nu pot citi vmallocinfo: %s" % e)
		return -1
	if not date:
		return -1
	return 1 if numarMapari(date) >= 1 else 0


def hotarareFilm(standby, local, acum, ultima, boot, uptime_s, mapare, inregistrari, urmatoarea, intrebare, lucrari,
		uptime_minim=None):
	"""What is done for a movie (or internet channel) refused due to lack of decoder memory, without effects.
	mapping = mapareEs() now; last = line from CALE_NOAPTE ({} if none); boot = current boot_id.
	-> (FAPTA_REPORNESTE | FAPTA_REINCEARCA | FAPTA_NIMIC, short reason)."""
	if standby:
		return FAPTA_NIMIC, "receptorul e in standby"
	if mapare == 1:
		# mapping was done in the meantime (e.g., after a boot directly into standby): movie starts again, without reboot
		return FAPTA_REINCEARCA, "maparea e la loc"
	if mapare != 0:
		return FAPTA_NIMIC, "memoria nucleului nu se poate citi"
	if uptime_s is None or uptime_s < (FILM_UPTIME_MINIM_S if uptime_minim is None else uptime_minim):
		return FAPTA_NIMIC, "pornit de prea putin timp"
	if local.tm_year < 2024:
		return FAPTA_NIMIC, "ceasul nu e potrivit"
	ultima = ultima or {}
	if ultima.get("boot") and ultima.get("boot") == boot:
		return FAPTA_NIMIC, "o data pe pornire"
	try:
		ora = float(ultima.get("ora") or 0)
	except (TypeError, ValueError):
		ora = 0
	if ora > 0 and acum - ora < PAUZA_S:
		# and with the clock behind the written time: too early (guard against reboot loops)
		return FAPTA_NIMIC, "alta repornire de curand"
	if inregistrari is None or inregistrari != 0:
		return FAPTA_NIMIC, "inregistrare in curs"
	if urmatoarea and urmatoarea > 0 and urmatoarea - acum < INREGISTRARE_CURAND_S:
		return FAPTA_NIMIC, "inregistrare in urmatoarele 30 de minute"
	if intrebare:
		return FAPTA_NIMIC, "intrebare de repornire pe ecran"
	if lucrari:
		return FAPTA_NIMIC, "lucrare in curs: %s" % ", ".join(lucrari)
	return FAPTA_REPORNESTE, ""


def citesteFilm(cale=None):
	try:
		with open(cale or CALE_FILM, "r", encoding="utf-8") as f:
			d = json.loads(f.read(8192))
		return d if isinstance(d, dict) else {}
	except (IOError, OSError, ValueError):
		return {}


def scrieFilm(d, cale=None):
	return scrieNoaptea(d, cale or CALE_FILM)


def stergeFilm(cale=None):
	try:
		os.remove(cale or CALE_FILM)
	except OSError:
		pass


def _stareReceptorSesiune(sesiune):
	"""Recordings, next recording, reboot query, and background tasks, from the given session."""
	from Screens import Standby
	from Components.HdsAlimentare import stareReceptor
	r = stareReceptor(sesiune, Standby=Standby)
	r["lucrari_nume"] = ["lucrari in fundal (%d)" % r["lucrari"]] if r.get("lucrari") else []
	return r


def _programeaza(secunde, functie):
	"""function() after `secunde`, on the enigma2 thread (eTimer held until called)."""
	from enigma import eTimer
	t = eTimer()
	tinut = [t]

	def gata():
		tinut[0].stop()
		tinut[:] = []
		functie()
	t.callback.append(gata)
	t.start(int(secunde * 1000), True)
	_tinute.append(tinut)


_tinute = []
programeaza = _programeaza


def _repornesteDinSesiune(sesiune):
	"""Safe image path (TryQuitMainloop 2, like Reboot from menu); the remembered channel is written on close."""
	from Screens import Standby
	sesiune.open(Standby.TryQuitMainloop, COD_RECEPTOR)


class RefacereFilm(object):
	"""Player request for a movie refused with "decoder" type. All dependencies can be provided (tests from PC)."""

	def __init__(self, ceas_perete=None, uptime_=None, boot=None, mapare=None, masura=None, receptor=None, lucrari=None,
			standby=None, cale_noapte=None, cale_film=None, cale_proba=None, jurnal=None, programeaza=None,
			reporneste=None, ceas=None, memorie_es=None):
		self.ceasPerete = ceas_perete or time.time
		self.cuMemorieEs = memorie_es or _cuMemorieEs
		self.ceas = ceas or time.monotonic
		self.uptime = uptime_ or uptime
		self.boot = boot or bootId
		self.mapare = mapare or mapareEs
		self.masura = masura or masoara
		self.receptor = receptor or _stareReceptorSesiune
		self.lucrari = lucrari or lucrariImagine
		self.standby = standby or _inStandby
		self.caleNoapte = cale_noapte
		self.caleFilm = cale_film
		self.caleProba = cale_proba
		self.jurnal = jurnal or scrieJurnal
		self.programeaza = programeaza or _programeaza
		self.reporneste = reporneste or _repornesteDinSesiune
		self.ceruta = False     # reboot requested by this process: nothing more until exit
		self.motiv = ""
		self.reincercat = None  # (movie, monotonic clock) of the last boot again without reboot

	def cere(self, sesiune, ref_text, canal=False, tehnic=""):
		"""-> FAPTA_REPORNESTE (short phrase on screen, reboot after FILM_ARATARE_S), FAPTA_REINCEARCA (movie
		starts again now) or FAPTA_NIMIC (only "Movie cannot start now."). Do not discard."""
		try:
			if self.ceruta:
				return FAPTA_REPORNESTE
			if not self.cuMemorieEs():
				self.motiv = "placa fara memoria demonului sau nu e HiSilicon (V10, ZGEMMA H8, Dreambox)"
				_log("filmul: nu repornesc (%s)" % self.motiv)
				return FAPTA_NIMIC
			pr = proba(self.caleProba)
			acum = self.ceasPerete()
			local = time.localtime(acum)
			mapare = self.mapare()
			if "unreadable" in (tehnic or "") and mapare != 1:
				# servicemp3 could not read vmallocinfo: it is unknown that memory is missing
				mapare = -1
			r = self.receptor(sesiune) or {}
			lucrari = list(r.get("lucrari_nume") or []) + self.lucrari()
			fapta, motiv = hotarareFilm(self.standby(), local, acum, citesteNoaptea(self.caleNoapte), self.boot(),
				self.uptime(), mapare, r.get("inregistrari", -1), r.get("urmatoarea", 0), r.get("intrebare_pe_tv", False),
				lucrari, pr.get("uptime_min_s"))
			if fapta == FAPTA_REINCEARCA:
				# only once per movie in a minute: otherwise a persistent refusal would start the movie in a loop
				m_acum = self.ceas()
				din_nou = self.reincercat is not None and self.reincercat[0] == ref_text
				if din_nou and 0 <= m_acum - self.reincercat[1] < REINCERCARE_S:
					fapta, motiv = FAPTA_NIMIC, "pornit din nou de curand"
				else:
					self.reincercat = (ref_text, m_acum)
					_log("filmul: %s, il pornesc din nou" % motiv)
					return fapta
			m = self.masura()
			p = pr.get("prag_kb", PRAG_KB)
			if fapta == FAPTA_NIMIC:
				self.motiv = motiv
				self.jurnal("filmul nu porneste: memoria pozelor si a filmelor lipseste; nu repornesc: %s" % motiv)
				_log("filmul: nu repornesc (%s)" % motiv)
				return fapta
			if pr.get("uscat"):
				self.jurnal("PROBA uscata: " + randJurnal("pentru un film", m, p, lipsa_es=True) + "; nu repornesc")
				_log("proba uscata: as reporni receptorul pentru film")
				return FAPTA_NIMIC
			boot = self.boot()
			if not scrieNoaptea({"zi": time.strftime("%Y-%m-%d", local), "ora": int(acum), "standby": 0,
					"liber_kb": int(m["liber_kb"]) if m else -1, "prag_kb": int(p), "boot": boot, "lipsa_es": 1,
					"motiv": MOTIV_FILM}, self.caleNoapte):
				# without disk flag it could reboot in a loop: do not reboot
				return FAPTA_NIMIC
			scrieFilm({"ref": str(ref_text or ""), "canal": int(bool(canal)), "ora": int(acum), "boot": boot},
				self.caleFilm)
			self.ceruta = True
			self.jurnal(randJurnal("pentru un film", m, p, lipsa_es=True))
			_log("repornesc receptorul pentru film (%s)" % (ref_text,))
			self.programeaza(FILM_ARATARE_S, lambda: self.reporneste(sesiune))
			return FAPTA_REPORNESTE
		except Exception as e:
			_log("refacerea pentru film: %r" % (e,))
			return FAPTA_NIMIC


_refacere = [None]


def refacereFilm(sesiune, ref_text, canal=False, tehnic=""):
	"""From players (Screens/InfoBarGenerics.InfoBarFilmRefuz, MediaPlayer): a movie refused with "decoder" type."""
	if _refacere[0] is None:
		_refacere[0] = RefacereFilm()
	return _refacere[0].cere(sesiune, ref_text, canal, tehnic)


def ultimaEliberare(cale=None):
	"""(time, reason) of the last reboot performed from here (MOTIV_STANDBY, MOTIV_FILM or MOTIV_DRIVER), or None. For Information >
	Memory."""
	d = citesteNoaptea(cale)
	try:
		ora = int(d.get("ora") or 0)
	except (TypeError, ValueError):
		ora = 0
	if ora <= 0:
		return None
	return ora, (d.get("motiv") if d.get("motiv") in (MOTIV_FILM, MOTIV_DRIVER) else MOTIV_STANDBY)


def textUltimaEliberare(cale=None):
	"""Date and time of the last reboot from here and its reason (for a movie / in standby), or "" if none."""
	u = ultimaEliberare(cale)
	if u is None:
		return ""
	ora, motiv = u
	cand = time.strftime("%d.%m.%Y %H:%M", time.localtime(ora))
	if motiv == MOTIV_DRIVER:
		return "%s, %s" % (cand, _("pentru decodorul plăcii blocat"))
	return "%s, %s" % (cand, _("pentru un film") if motiv == MOTIV_FILM else _("în standby"))


# ---------------------------------------------------------------- boot

def _semnProaspat(d, ceas_perete=None, boot=None, uptime_s=None):
	"""The sign written before a reboot from here is from the previous boot: written now at most STANDBY_PROASPAT_S
	after the wall clock (which after boot comes from fake-hwclock and can be behind: one hour back is received), or
	another kernel boot (boot_id changed), just started, with the clock still behind (before NTP)."""
	varsta = (ceas_perete or time.time)() - float(d.get("ora", 0))
	if -3600 <= varsta <= STANDBY_PROASPAT_S:
		return True
	boot = boot or bootId()
	up = uptime() if uptime_s is None else uptime_s
	return bool(d.get("boot")) and d.get("boot") != boot and up is not None and up <= STANDBY_PROASPAT_S and \
		-CEAS_IN_URMA_S <= varsta < 0


def standbyLaPornire(cale=None, ceas_perete=None, boot=None, uptime_s=None):
	"""Standby sign left by the reboot in standby: True when it is fresh (and it deletes it). Fresh = another kernel
	boot (boot_id changed) of at most STANDBY_PROASPAT_S, or written now at most STANDBY_PROASPAT_S after the wall clock
	(which after boot comes from fake-hwclock and can be behind: one hour back is received). Do not discard."""
	try:
		d = citesteNoaptea(cale)
		if not d.get("standby"):
			return False
		d["standby"] = 0
		scrieNoaptea(d, cale)
		return _semnProaspat(d, ceas_perete, boot, uptime_s)
	except Exception as e:
		_log("semnul standby: %r" % (e,))
		return False


def filmLaPornire(cale=None, ceas_perete=None, boot=None, uptime_s=None):
	"""Movie left by the reboot for it ({'ref', 'channel'}), when the flag is fresh and from another kernel
	boot; otherwise None. The flag is deleted anyway (only once). Do not discard."""
	try:
		d = citesteFilm(cale)
		if not d:
			return None
		stergeFilm(cale)
		boot = boot or bootId()
		if not d.get("ref") or not d.get("boot") or d.get("boot") == boot:
			# same boot: reboot was not performed (a "No" query); nothing to start later
			return None
		if not _semnProaspat(d, ceas_perete, boot, uptime_s):
			return None
		return {"ref": str(d["ref"]), "canal": bool(d.get("canal"))}
	except Exception as e:
		_log("filmul de dupa repornire: %r" % (e,))
		return None


class ReluareFilm(object):
	"""After reboot for movie: waits for the main bar and daemon mapping (at most FILM_ASTEPTARE_S, on monotonic clock), then
	starts the movie in the movie player or the channel in its place (only if the user hasn't chosen something else in the
	meantime). While waiting, the player says nothing about the "decoder" type (reluareInCurs)."""

	def __init__(self, film, ceas=None, mapare=None, bara=None, deschide=None, porneste=None, curent=None,
			esuat=None, standby=None):
		self.film = film
		self.ceas = ceas or time.monotonic
		self.mapare = mapare or mapareEs
		self.bara = bara or _baraPrincipala
		self.deschide = deschide or _deschideFilm
		self.porneste = porneste or _pornesteCanal
		self.curent = curent or _serviciulCurent
		self.esuat = esuat or _serviciulEsuat
		self.standby = standby or _inStandby
		self.de_la = None
		self.gata = False

	def pas(self):
		"""-> True when finished (movie started, or nothing left to do). Do not discard."""
		if self.gata:
			return True
		try:
			acum = self.ceas()
			if self.de_la is None:
				self.de_la = acum
			if self.standby():
				_log("dupa repornirea pentru film: receptorul e in standby, nu pornesc nimic")
				self.gata = True
				return True
			bara = self.bara()
			if bara is None:
				return False
			mapat = self.mapare() == 1
			if not mapat and acum - self.de_la < FILM_ASTEPTARE_S:
				return False
			if not mapat:
				_log("dupa repornirea pentru film: maparea lipseste dupa %d s; pornesc oricum" % FILM_ASTEPTARE_S)
			ref = self.film["ref"]
			if self.film.get("canal"):
				cur = self.curent(bara)
				if cur is None or (cur == ref and self.esuat(bara)):
					_log("dupa repornirea pentru film: pornesc din nou canalul")
					self.porneste(bara, ref)
			else:
				_log("dupa repornirea pentru film: deschid filmul")
				self.deschide(bara, ref)
			self.gata = True
			return True
		except Exception as e:
			_log("reluarea filmului: %r" % (e,))
			self.gata = True
			return True


def _baraPrincipala():
	from Screens.InfoBar import InfoBar
	return InfoBar.instance


def _deschideFilm(bara, ref):
	from enigma import eServiceReference
	from Screens.InfoBar import MoviePlayer
	from Tools import Notifications
	Notifications.AddNotification(MoviePlayer, eServiceReference(ref))


def _pornesteCanal(bara, ref):
	from enigma import eServiceReference
	bara.session.nav.playService(eServiceReference(ref))


def _serviciulCurent(bara):
	r = bara.session.nav.getCurrentlyPlayingServiceReference()
	return r.toString() if r is not None else None


def _serviciulEsuat(bara):
	"""The current channel was refused by servicemp3 due to lack of decoder memory."""
	from Components import HdsFilmRedare
	s = bara.session.nav.getCurrentService()
	return HdsFilmRedare.esteDecodor(HdsFilmRedare.verdictDinInfo(s and s.info()))


_reluare = [None]


def reluareInCurs():
	"""True while, after reboot for movie, the movie has not yet been started again."""
	r = _reluare[0]
	return r is not None and not r.gata


def _pornesteReluarea(film):
	from enigma import eTimer
	r = ReluareFilm(film)
	_reluare[0] = r
	t = eTimer()

	def pas():
		if r.pas():
			t.stop()
			_tinute[:] = [x for x in _tinute if x is not tinut]
	tinut = [t]
	t.callback.append(pas)
	t.start(FILM_PAS_MS, False)
	_tinute.append(tinut)


def porneste():
	"""From HdsPaznic.start (mytest.py, after session start): setting and, after a reboot in standby, standby."""
	from Components.HdsResursePC import pePC
	if pePC():
		return
	try:
		initConfig()
	except Exception as e:
		_log("setarea: %r" % (e,))
	# NVR0612A (AS535): board driver blocked after starting a channel -> reboot receiver, once (HdsPazaDriverPlaca)
	try:
		from Components import HdsPazaDriverPlaca
		HdsPazaDriverPlaca.porneste()
	except Exception as e:
		_log("paza driverului placii: %r" % (e,))
	if standbyLaPornire() or (_dreamOaspete() and standbyLaPornire(CALE_NOAPTE + ".actualizare")):
		_log("pornit dupa repornirea in standby: intru in standby")
		try:
			from Tools import Notifications
			import Screens.Standby
			Notifications.AddNotification(Screens.Standby.Standby)
		except Exception as e:
			_log("standby la pornire: %r" % (e,))
		stergeFilm()
		return
	film = filmLaPornire()
	if film:
		_log("pornit dupa repornirea pentru film: il pornesc cand demonul are maparea")
		try:
			_pornesteReluarea(film)
		except Exception as e:
			_log("filmul dupa repornire: %r" % (e,))
