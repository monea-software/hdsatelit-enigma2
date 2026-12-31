# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsPaznic.py: the connection between enigma2 and the receiver guard (hds-watchdog.py, hdsatelit-watchdog recipe).
#
# Why: during a multi-satellite scan with a motor, the guard stopped enigma2 halfway through. The guard looks only at the
# web interface (/api/statusinfo): if it was silent for 60 seconds, it
# sent SIGTERM. The web interface runs on the same loop as enigma2, so any long operation on the main thread (a motor move,
# a difficult tuning) made it silent, and the guard took this as a freeze.
#
# What this module does (the guard reads, writes nothing to enigma2):
#   1. HEARTBEAT: every BATAIE_S seconds, a eTimer from the main thread writes CALE_BATAIE (/var/run is in RAM on the
#      receiver) with the process pid, monotonic clock (time.monotonic(), i.e., CLOCK_MONOTONIC, same for all processes;
#      does not jump when time is moved by NTP or transponder) and "busy" sign. If the main thread blocks, the
#      heartbeat stops. It is the second sign of life, besides the web interface: the watchdog restarts the interface only
#      when BOTH are silent (or only the heartbeat, when web interface is turned off in settings), never only on web silence.
#   2. "BUSY" SIGN: scanning (Components/ServiceScan), reading tracks (HdsPisteCanale.Update) and rotating antenna (isRotorMoving,
#      read at every heartbeat) tell until when (monotonic clock) the watchdog should wait, even if the heartbeat stopped.
#      The sign is written ON THE SPOT at the beginning (not at the next heartbeat), so it is on disk even when the thread
#      blocks immediately after boot. As long as work lasts, every heartbeat extends it; a forgotten recording (work stopped
#      without free()) falls by itself after OCUPAT_MAXIM_S.
#   3. SETTINGS (config.hds_paznic): the watchdog reads them from /etc/enigma2/settings, where enigma2 writes only the
#      changed values. The default values here are the same as those in hds-watchdog.py (INTERFATA_IMPLICIT,
#      ASTEPTARE_IMPLICITA_S, ASTEPTARI_PERMISE_S); test_paznic_sistem test compares them.
#   4. STATUS: the watchdog writes CALE_STARE at every check; "Receiver watchdog" screen (Screens/HdsPaznic.py) and
#      /watchdog web page (HdsWebControl/paznic_web.py) read it from here, with the same texts.
#   5. PLAYBACK (watchdog 5 level: video decoder that no longer starts due to lack of memory in kernel):
#      every heartbeat also writes what the interface is playing (playback=tv: a service with video track, outside standby;
#      radio, standby, nothing) and if a recording is running or starts in INREGISTRARE_CURAND_S seconds (recording=1). The
#      watchdog restarts the receiver for the decoder only with playback=tv and recording=0; when they are missing or
#      cannot be read (playback= empty, recording=-1) it restarts nothing. Also here encrypted= (1/0, -1 unknown) and
#      video= (width of decoded image, 0 or -1 without image): it reads them only on boot report (tools/hds-raport.sh),
#      to distinguish a clear TV channel without image (decoder held by another program) from an encrypted one.
#   6. IMAGE AND MOVIE MEMORY: when the platform daemon could not map the memory at startup
#      through which the video driver receives radio station images and movies, the watchdog writes in status
#      memorie_es=lipsa and memorie_es_cheie=<daemon_pid>. enigma2 then stops writing to video0 and audio0 (the kernel would
#      crash, lib/dvb/hdspazavideo.h), so radio images and movies do not work until the receiver is restarted. No
#      message on TV: the watchdog screen and page show the status as information (stare()["avertisment"]), and the
#      restart in standby (point 7) counts it as memory below threshold.
#   7. DECODER MEMORY (Components/HdsMemorieDriver.py): the largest free chunk in vmalloc, measured before the failure
#      in point 6. The heartbeat keeps the smallest measurement from outside standby and prompts a restart in standby
#      (config.hds_paznic.repornire_noapte); stare() provides the value (memorie_driver) for the screen and web.
#      No message on TV.
#   8. SETTINGS ON DISK: after every heartbeat, settings saved in memory from the last write (a confirmed menu, volume)
#      are written to /etc/enigma2/settings (Components/config.py, salveazaSchimbarile), only when something changed; last
#      channel remains as it is on disk (held by Components/HdsCanalTinut.py, after 60 s on screen). Why: settings writes the clean exit of enigma2, and the watchdog stops an interface that no longer
#      responds with SIGTERM (twisted loop does not catch the signal, so the process dies on the spot) and then SIGKILL,
#      without clean exit: what was only in memory was lost. The blocked main thread changes nothing anymore, so everything
#      saved before the block is already on disk (except the last at most BATAIE_S seconds).
#   9. EXTERNAL PLUGINS HOLDING THE MAIN THREAD: someone else's plugin sometimes does a long task right on the main thread
#      (AJPanel counts all files in a folder before copying; others call
#      opkg with os.system or read an address without timeout). On other images the interface freezes until it finishes; with us
#      the watchdog stopped it after 120 s without a heartbeat. A watchdog thread (SupraveghetorPluginExtern) checks every
#      PAS_PLUGIN_EXTERN_S seconds: when the heartbeat is missing for PRAG_PLUGIN_EXTERN_S and the main thread stack
#      passes through an external plugin (HdsPluginExtern.pluginDinCale), it sets the "busy" flag
#      plugin-extern:<name> for DURATA_PLUGIN_EXTERN_S, with the OLD heartbeat in the file (a silence remains a silence),
#      and extends it as long as the plugin is still working, at most TOTAL_PLUGIN_EXTERN_S from the last heartbeat. Afterwards,
#      or when the main thread is no longer in an external plugin, the flag is removed and the watchdog does what it does
#      for any hang (stacks, restart). The first new heartbeat removes the flag and logs how long the plugin held
#      the thread. Front display (0.7.4): while the watchdog waits, on the 4-digit display it writes TEXT_AFISAJ_PLUGIN ("bUSY"),
#      from the watchdog thread (the usual display drawing runs on the main thread, which is held), once per silence; not while
#      waiting and not on color displays (on them the entire main thread draws). The first new heartbeat refreshes
#      the display immediately (HdsAfisaj.actualizeaza). Known plugins move heavy work to a thread anyway
#      (Components/HdsFirPluginuri.py), so for them the main thread does not end up being held.
#      9b (0.7.8): the same flag when the main thread is NOT in an external plugin, but is working starved (its time of
#      processor from /proc/self/task/<tid>/stat increases between two looks, but under PRAG_PRINCIPAL_PLIN cores), and the threads of an
#      external plugin (their stack passes through the plugin) have taken at least PRAG_FIRE_PLUGIN cores in the meantime: a plugin with
#      many processor threads (Bouquet Maker Xtream logos, 20 PIL threads on 2 cores) leaves the main thread too little processor,
#      so a web page of a few seconds exceeded 120 s and the watchdog stopped an interface that was running. The main thread that is not
#      working at all (waiting for a lock, is blocked) or has plenty of processor (our own loop) does not receive the flag: the
#      watchdog does what it used to do. Same thresholds (DURATA_PLUGIN_EXTERN_S, TOTAL_PLUGIN_EXTERN_S). 9c (PZI0612A,
#      06.12.2026): after PRAG_RAPORT_PLUGIN_S of waiting, the plugin report starts (cause "hold-interface", with the stack and its
#      package), and after blocking, the user sees a small message: which plugin, how much, that we didn't stop anything and what we
#      are doing (section "point 9c" below). The plugin is not deactivated.
#  10. WHO IS HOLDING THE MAIN THREAD (0.7.5, PRN batch: hangs in the first minutes on Viper 4K V10, SF8008, Trio, Ustym).
#      The 10 s heartbeat and the watchdog threshold (120 s) do not see silences of a few seconds, when keys queue up and the
#      spinner appears. A TIC_S clock on the main thread (only in memory) and the watchdog thread (at PAS_FIR_S) write a
#      line in the watchdog log for any silence of ~PRAG_FIR_OCUPAT_S (measured between heartbeats, +-1 s, so from ~2 s): how much,
#      how long after boot, and the code location
#      (FirOcupat). At the first heartbeat, a line with the boot duration and its slow steps (pasPornire, from
#      PluginComponent and mytest.py), and at every TryQuitMainloop a line with the code and open screens (cerereIesire).
#      The watchdog log always goes into the beta tester's package, so the next package says by itself who it was.
#  11. STACKS OF ALL THREADS AT GUARD'S REQUEST (0.7.7): an image thread (StiveLaCerere, started from the head
#      of mytest.py) waits on pipe CALE_CERERE_STIVE and writes the stacks of all threads read from Python, in
#      faulthandler format, to the end of the stack file. The guard asks him first; faulthandler signals from mytest.py
#      remain for the interface that holds the Python lock (then this thread cannot respond).
#
# The adapter guard (hardware watchdog, 60 s) and shutdown on a kernel freeze (thread in D state) remain always on; the
# setting here concerns only the interface restart when it no longer responds.
#
# The file does not import anything from enigma2 on load: PC tests use it directly.

import os
import re
import sys
import threading
import time


def exceptieRezerva(tip, valoare, stiva):
	"""Keep the original frames even when Python cannot decode instruction positions."""
	randuri = ["Traceback (most recent call last):\n"]
	while stiva is not None:
		cod = stiva.tb_frame.f_code
		randuri.append('  File "%s", line %s, in %s\n' % (cod.co_filename, stiva.tb_lineno or "?", cod.co_name))
		stiva = stiva.tb_next
	try:
		mesaj = str(valoare)
	except Exception:
		mesaj = "<unprintable>"
	randuri.append("%s: %s\n" % (getattr(tip, "__name__", "Exception"), mesaj))
	return "".join(randuri)


def scrieExceptie(tip, valoare, stiva, cale=None):
	"""Complete test before PyErr_Print/bsodFatal, independent of the 16 KiB C++ ring."""
	import traceback
	cale = cale or os.environ.get("HDS_CADERE_PYTHON", "/tmp/hds-cadere.python")
	nou = cale + ".nou"
	try:
		with os.fdopen(os.open(nou, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
			f.write("pid=%d\nparinte=%d\nfel=python\n" % (os.getpid(), os.getppid()))
			try:
				with open("/proc/uptime") as up:
					f.write("uptime=%s\n" % up.read().split()[0])
			except OSError:
				f.write("uptime=necunoscut\n")
			try:
				traceback.print_exception(tip, valoare, stiva, file=f)
			except Exception:
				f.write(exceptieRezerva(tip, valoare, stiva))
			f.flush()
			os.fsync(f.fileno())
		os.replace(nou, cale)
		return True
	except Exception:
		return False


def instaleazaExceptii():
	"""PyErr_Print calls sys.excepthook before bsodFatal sends SIGKILL."""
	import sys
	vechi = sys.excepthook
	if getattr(vechi, "_hds_exceptie", False):
		return

	# Some plugins omit bytecode positions. CPython's traceback iterator then
	# raises StopIteration before print_exc, extract_tb or format_exc can finish.
	# Return missing positions only for that instruction, preserving tb_lineno.
	import traceback
	pozitie = getattr(traceback, "_get_code_position", None)
	if callable(pozitie) and not getattr(pozitie, "_hds_pozitie", False):
		def pozitieCod(cod, indice):
			try:
				return pozitie(cod, indice)
			except StopIteration:
				return (None, None, None, None)
		pozitieCod._hds_pozitie = True
		traceback._get_code_position = pozitieCod

	def pastreaza(tip, valoare, stiva):
		scrieExceptie(tip, valoare, stiva)
		vechi(tip, valoare, stiva)
	pastreaza._hds_exceptie = True
	sys.excepthook = pastreaza

CALE_BATAIE = "/var/run/hds-paznic.bataie"
CALE_STARE = "/var/run/hds-paznic.stare"
CALE_JURNAL = "/home/root/hds-watchdog.log"
# 0.7.6 (WDG): the requested exit flag, written when the main loop has stopped (iesireInceputa); hds-watchdog.py stops the
# process that does not exit in IESIRE_CERUTA_S seconds from it (430032 assistance, interface restart with a foreign theme)
CALE_IESIRE = "/var/run/hds-paznic.iesire"

BATAIE_S = 10                   # how often the main loop writes the heartbeat
DURATA_SCANARE_S = 20 * 60      # how long the watchdog waits after the last heartbeat of a scan (a motor move, a difficult tuning)
DURATA_PISTE_S = 10 * 60        # reading tracks: on each transponder it waits for the motor as long as it moves, then 30s for the signal
DURATA_MOTOR_S = 6 * 60         # a rotation from one end to the other, at the lowest speed assumed by the kernel
DURATA_PLUGINURI_S = 5 * 60     # list of plugins read again: how long the import of a single plugin can take
TOTAL_PLUGINURI_S = 20 * 60     # the entire reading, no matter how many slow plugins the user has; a plugin that does not exit stops everything
OCUPAT_MAXIM_S = 6 * 3600       # a "busy" recording older than this is considered forgotten and is removed
INREGISTRARE_CURAND_S = 10 * 60 # a recording starting in this many seconds counts as an ongoing recording

# what the interface is playing (playing= in heartbeat)
REDARE_TV = "tv"
REDARE_RADIO = "radio"
REDARE_STANDBY = "standby"
REDARE_NIMIC = "nimic"
REDARI = (REDARE_TV, REDARE_RADIO, REDARE_STANDBY, REDARE_NIMIC)

# same values as in hds-watchdog.py (test_paznic_sistem test compares them)
INTERFATA_IMPLICIT = True
ASTEPTARE_IMPLICITA_S = 120
ASTEPTARI_PERMISE_S = (60, 120, 300)
# AVH0112A (01.12.2026, support AS348): "Force restart when shutdown hangs" (config.hds_paznic.repornire_fortata). The
# shutdown script /etc/init.d/hds-oprire-paza (hdsatelit-watchdog r28) reads it from settings: only the line
# "config.hds_paznic.repornire_fortata=false" stops it, so the absence of the line (factory value) = Yes.
REPORNIRE_FORTATA_IMPLICIT = True

# image and movie memory (memorie_es= in watchdog status)
MEMORIE_ES_LIPSA = "lipsa"

# reasons in the "busy" flag (short words, no spaces; the watchdog writes them in the log as they are)
MOTIV_SCANARE = "scanare"
MOTIV_PISTE = "piste"
MOTIV_MOTOR = "motor"
MOTIV_OARBA = "oarba"           # blind scan on satellite (Components/HdsCautareOarba.py)
MOTIV_PLUGINURI = "pluginuri"   # list of plugins read again (Components/PluginComponent.py); plugins:<folder> how long that one takes to import
CHEIE_PLUGINURI = "lista-pluginuri"
MOTIV_PLUGIN_EXTERN = "plugin-extern"   # plugin-extern:<folder>: an external plugin holds the main thread (point 9)
MOTIV_ACTUALIZARE = "actualizare"   # opkg installs an update (Components/HdsActualizari.py, 0.7.4): an enigma2 exit would stop it
CHEIE_PLUGIN_EXTERN = "plugin-extern"

# point 9: external plugins that hold the main thread
PRAG_PLUGIN_EXTERN_S = 2 * BATAIE_S + 5    # two missed heartbeats and a bit: a task of a few seconds is not counted
PAS_PLUGIN_EXTERN_S = 5                    # how often the monitoring thread checks
DURATA_PLUGIN_EXTERN_S = 60                # how long the watchdog waits after each check where the plugin is still working
TOTAL_PLUGIN_EXTERN_S = 10 * 60            # at most this much from the last heartbeat; after, the watchdog does what it does for any freeze
TEXT_AFISAJ_PLUGIN = "bUSY"                # on the 4-digit display how long the watchdog waits (reads "busy") point
# 9c (PZI0612A, 06.12.2026): report of the plugin holding the interface and the message afterwards
PRAG_RAPORT_PLUGIN_S = ASTEPTARE_IMPLICITA_S   # from when the plugin holds the thread the report starts (watchdog's default threshold)
CALE_PLUGIN_TINUT = "/var/run/hds-paznic.plugin"   # marker (RAM): plugin, how long it held, report, message shown
PLUGIN_TINUT_ARATA_S = 30 * 60             # after restart, message only for a freeze finished by at most this much
DURATA_MESAJ_PLUGIN_MS = 20000             # how long the small message stays on screen
INTARZIERE_MESAJ_PLUGIN_MS = 15000         # after restart: message comes after the interface has settled
INTARZIERE_COADA_PLUGIN_S = 60             # after restart: report queue goes out after the network is ready
ASTEAPTA_RAPORT_PLUGIN_S = 2 * BATAIE_S    # plugin finished on its own: message waits for server response at most this much
ASTEPT = "astept"
# point 9b: threads of an external plugin hold the processor, and the main thread works slowly (0.7.8)
PRAG_FIRE_PLUGIN = 0.5                     # how much processor (in cores) the plugin threads take between two checks to count
PRAG_PRINCIPAL_PLIN = 0.6                  # the main thread that takes this much or more is not starved: the silence is its own
CALE_FIR_STAT = "/proc/self/task/%d/stat"


# MemTotal is the general criterion; older models require the same care even with more RAM.
MODELE_RAM_PUTIN = frozenset(("dm800se", "dm800sev2", "dm800", "dm500hd",
	"dm500hdv2", "dm7020hd", "dm7020hdv2", "vusolo", "vuduo"))
_memoriePutina = None
_infoBarLa = 0.0
_pornireDurata = 0.0


def memoriePutina():
	global _memoriePutina
	if _memoriePutina is None:
		_memoriePutina = False
		try:
			with open("/proc/meminfo") as f:
				for rand in f:
					if rand.startswith("MemTotal:"):
						_memoriePutina = 0 < int(rand.split()[1]) < 300 * 1024
						break
		except (OSError, ValueError):
			pass
		if not _memoriePutina:
			for cale in ("/proc/stb/info/model", "/proc/stb/info/boxtype"):
				try:
					with open(cale) as f:
						model = f.read(64).strip().lower().replace("-", "").replace(" ", "")
					if model in MODELE_RAM_PUTIN:
						_memoriePutina = True
						break
				except OSError:
					pass
	return _memoriePutina


def infoBarPornit():
	global _infoBarLa
	if not _infoBarLa:
		_infoBarLa = monotonic()
		bataie().scrie()
		pregatire = sys.modules.get("Tools.HdsImportPregatit")
		if getattr(pregatire, "_pregatireAmanata", False):
			pregatire._pregatireAmanata = False
			dupaPornire(pregatire.pregateste)


def pornireInCurs(liniste=120):
	return not _infoBarLa or monotonic() < _infoBarLa + liniste


def lucruLung(functie):
	"""The flag belongs to the GUI thread; an import on a worker does not create heartbeats."""
	from functools import wraps
	@wraps(functie)
	def apel(*args, **kwargs):
		if _unic[0] is None or _unic[0].timer is None or threading.current_thread() is not threading.main_thread():
			return functie(*args, **kwargs)
		cheie = object()
		ocupat(cheie, "incarcare:" + functie.__name__, 600)
		try:
			return functie(*args, **kwargs)
		finally:
			liber(cheie)
	return apel


def dupaPornire(functie, modul=None):
	"""Wait for InfoBar and initial silence; only the import runs on the worker.
	eTimer and component configuration remain on the GUI.
	"""
	from enigma import eTimer
	ceas = eTimer()
	gata = threading.Event()
	stare = [False, None]
	def importa():
		try:
			__import__(modul)
		except Exception as e:
			stare[1] = e
		finally:
			gata.set()
	def pas():
		if pornireInCurs():
			ceas.start(1000, True)
			return
		if modul and not stare[0]:
			stare[0] = True
			threading.Thread(target=importa, daemon=True).start()
		if modul and not gata.is_set():
			ceas.start(1000, True)
			return
		_amanate.discard(ceas)
		try:
			if stare[1] is not None:
				raise stare[1]
			functie()
		except Exception as e:
			_jurnal("pornire amanata: %s" % type(e).__name__)
	ceas.callback.append(pas)
	_amanate.add(ceas)
	ceas.start(1000, True)


_amanate = set()


def _(text):
	try:
		import builtins
		return builtins._(text)
	except (AttributeError, ImportError, NameError):
		return text


def monotonic():
	return time.monotonic()


def _jurnal(text):
	print("[HdsPaznic] %s" % text)


# ---------------------------------------------------------------- settings

def initConfig():
	"""config.hds_paznic: "Restart interface when it stops responding", "Wait before restart", and "Force
	restart when shutdown hangs"."""
	from Components.config import config
	if "hds_paznic" not in config.content.items:
		from Components.config import ConfigSubsection, ConfigYesNo, ConfigSelection
		config.hds_paznic = ConfigSubsection()
		config.hds_paznic.interfata = ConfigYesNo(default=INTERFATA_IMPLICIT)
		config.hds_paznic.asteptare = ConfigSelection(default=str(ASTEPTARE_IMPLICITA_S), choices=alegeriAsteptare())
	# separately, as in HdsMemorieDriver (repornire_noapte): the subsection can be done before, without this setting
	if not hasattr(config.hds_paznic, "repornire_fortata"):   # SetareLipsa e AttributeError
		try:
			from Components.config import ConfigYesNo
		except ImportError:   # only PC tests, with a config without ConfigYesNo
			return
		config.hds_paznic.repornire_fortata = ConfigYesNo(default=REPORNIRE_FORTATA_IMPLICIT)


def alegeriAsteptare():
	return [(str(s), textDurata(s)) for s in ASTEPTARI_PERMISE_S]


def textDurata(secunde):
	secunde = int(round(secunde))
	if secunde < 90:
		if secunde == 60:
			return _("un minut")
		return _("%d secunde") % secunde
	minute = int(round(secunde / 60.0))
	if minute == 1:
		return _("un minut")
	return _("%d minute") % minute


# ---------------------------------------------------------------- "busy" flag and heartbeat

class Bataie(object):
	""""Busy" register and heartbeat written to disk. A single object per process (bataie())."""

	def __init__(self, cale=None, ceas=None, pid=None, rotor=None, redare=None, standby=None, imagine=None, setari=None,
			acordare=None, fundal=False):
		self.cale = cale or CALE_BATAIE
		self.setari = setari if setari is not None else _salveazaSetarile
		self.eroareSetari = None
		self.ceas = ceas or monotonic
		self.pid = pid if pid is not None else os.getpid()
		self.rotor = rotor if rotor is not None else _rotorSeMisca
		self.redare = redare if redare is not None else _redareAcum
		self.imagine = imagine if imagine is not None else _imagineAcum
		self.redareFel = ""     # one of the PLAYBACKS at the last read; "" = unknown
		self.inregistrare = -1  # 1: recording now or soon, 0: none, -1: unknown
		self.criptat = -1       # current service: 1 encrypted, 0 clear, -1 unknown (tools/hds-raport.sh)
		self.video = -1         # width of the decoded image of the current service; 0 or -1: no image tuned=:
		# why the current channel (no. 77, 09.11.2026) does not start: "no image" reports showed the decoder stopped, but
		# the cause was tuning (a tuner not set for the channel's satellite); without the interface log, it was not visible.
		# Names from Components/HdsEcranNegru.py (configuration, fara_tuner, tuning, fara_pat, fara_sid, fara_pmt), empty
		# when there is no error or it is unknown.
		self.acordare = acordare if acordare is not None else _acordareAcum
		self.acord = ""
		self.eroareRedare = None
		self.ocupat = {}        # key -> [reason, durata_s, start, pana_la]
		self.eroareScriere = None
		self.timer = None
		self.scrieri = 0
		# point 9: the registry and file are also accessed from the watchdog thread; ultimaBataie = clock of the last write from
		# the main thread (the watchdog thread writes with it, not with its own time)
		self.lacat = threading.RLock()
		self.ultimaBataie = None
		self.primaBataie = None
		self._scrieFundal = fundal
		self._scriereConditie = threading.Condition()
		self._scriereCeruta = None
		self._scriitorPornit = False
		self._scriereActiva = False
		self._scriereStop = False
		self.supraveghetor = None
		# point 9c: the monitoring thread wrote the marker of the plugin holding the interface; the first new heartbeat reads it
		self.pluginTinut = False
		self.pluginTinutDe = None
		# point 10: the 1s clock and the monitoring thread that says who holds the main thread
		self.firOcupat = None
		self.timerTic = None
		# decoder memory: the smallest measurement is kept only outside standby
		self.standby = standby if standby is not None else _inStandby

	# ---- registry ----

	def incepe(self, cheie, motiv, durata_s):
		"""A long task starts (or continues): the watchdog waits at least durata_s from the last heartbeat. Written on the spot."""
		with self.lacat:
			acum = self.ceas()
			vechi = self.ocupat.get(cheie)
			inceput = vechi[2] if vechi else acum
			self.ocupat[cheie] = [motiv, float(durata_s), inceput, acum + float(durata_s)]
			self.scrie(acum)

	def termina(self, cheie):
		"""The task finished (or stopped): its sign disappears. Written on the spot."""
		with self.lacat:
			if self.ocupat.pop(cheie, None) is not None:
				self.scrie()

	def _curata(self, acum):
		for cheie, (motiv, durata, inceput, pana) in list(self.ocupat.items()):
			if acum - inceput > OCUPAT_MAXIM_S:
				_jurnal("semnul „ocupat” %s (%s) tine de peste %d ore, il scot" % (cheie, motiv, OCUPAT_MAXIM_S // 3600))
				del self.ocupat[cheie]
			else:
				# as long as the task is still recorded, every heartbeat extends it
				self.ocupat[cheie][3] = acum + durata

	def semn(self, acum=None):
		"""(reasons, pana_la): reasons for ongoing tasks, without repetitions, and the furthest deadline (0 = nothing)."""
		if acum is None:
			acum = self.ceas()
		motive = []
		pana = 0.0
		for motiv, durata, inceput, pana_la in self.ocupat.values():
			if pana_la <= acum:
				continue
			if motiv not in motive:
				motive.append(motiv)
			pana = max(pana, pana_la)
		return motive, pana

	# ---- beat ----

	def pas(self):
		"""A heartbeat (from eTimer, on the main thread). Never throw: an error here must not leave the watchdog without
		a heartbeat due to a heartbeat defect itself, when the web interface is off."""
		try:
			acum = self.ceas()
			try:
				rotor = self.rotor()
			except Exception as e:
				rotor = False
				_jurnal("rotirea antenei nu se poate citi: %r" % (e,))
			self.citesteRedarea()
			with self.lacat:
				if rotor:
					vechi = self.ocupat.get(MOTIV_MOTOR)
					self.ocupat[MOTIV_MOTOR] = [MOTIV_MOTOR, float(DURATA_MOTOR_S), vechi[2] if vechi else acum,
						acum + DURATA_MOTOR_S]
				else:
					self.ocupat.pop(MOTIV_MOTOR, None)
				# point 9: the main thread is running again, so the external plugin has finished
				plugin = self.ocupat.pop(CHEIE_PLUGIN_EXTERN, None)
				if plugin is not None and self.ultimaBataie is not None:
					_jurnal("%s a tinut firul principal %d s; paznicul a asteptat" % (plugin[0], int(acum - self.ultimaBataie)))
				self._curata(acum)
				if self.primaBataie is None:
					self.primaBataie = acum
				self.scrie(acum)
			if plugin is not None:
				_afisajInapoi()
			# point 9c: the plugin left the thread in this process after starting the report: small message (once); as long as
			# the report is still sending, at most ASTEAPTA_RAPORT_PLUGIN_S, so the message says if the data arrived
			if self.pluginTinut:
				if self.pluginTinutDe is None:
					self.pluginTinutDe = acum
				asteapta = acum - self.pluginTinutDe < ASTEAPTA_RAPORT_PLUGIN_S
				if dupaPluginTinut(self.pid, acum, asteapta=asteapta) != ASTEPT:
					self.pluginTinut = False
					self.pluginTinutDe = None
		except Exception as e:
			_jurnal("bataia: %r" % (e,))
		self.verificaMemoriaDriver()
		self.salveazaSetarile()
		self.asiguraJurnalulInterfetei()

	def asiguraJurnalulInterfetei(self):
		"""Thread that moves the interface output to hds-interfata.log (Tools/HdsJurnalInterfata.ensure): stopped, starts
		again; blocked, it says where it hangs. What was done remains in the watchdog log (AS351 assistance, 02.12.2026: interface
		log stopped without a trace). Do not discard."""
		try:
			from Tools import HdsJurnalInterfata
			text = HdsJurnalInterfata.asigura()
		except Exception as e:
			text = "jurnalul interfetei: %r" % (e,)
		if text:
			_jurnal(text)
			# and in hds-paznic.log (C++ log thread): when the interface log thread is stuck, the line above does
			# not reach hds-interfata.log
			try:
				from Components import HdsJurnal
				HdsJurnal.avert("paznic", "HdsJurnalInterfata", text)
			except Exception:
				pass

	def salveazaSetarile(self):
		"""Point 8: settings saved in memory from the last write reach the disk, after the heartbeat (a slow write to internal
		memory does not delay the heartbeat). An error enters the log only once, until it works again. Do not throw."""
		try:
			self.setari()
			if self.eroareSetari is not None:
				_jurnal("setarile se scriu din nou pe disc")
			self.eroareSetari = None
		except Exception as e:
			if self.eroareSetari is None:
				_jurnal("setarile nu s-au scris pe disc: %r" % (e,))
			self.eroareSetari = repr(e)

	def verificaMemoriaDriver(self):
		"""Decoder memory (Components/HdsMemorieDriver.py): memory readings (believed only after a minute below
		threshold), the lowest measurement outside standby and restart in standby. Nothing on screen. Do not discard."""
		from Components.HdsResursePC import pePC
		if pePC():
			return
		try:
			from Components import HdsMemorieDriver as M
		except ImportError:
			return
		try:
			M.pasMasuratoare(self.standby, pe_fir=True)
			M.repornireStandby().pas()
		except Exception as e:
			_jurnal("memoria decodorului: %r" % (e,))

	def citesteRedarea(self):
		"""redareFel and recording from self.playback(); on any error or foreign response: "unknown" (a single line in
		the log until the next successful read). Do not discard."""
		try:
			fel, inregistrare = self.redare()
			if fel not in REDARI or inregistrare not in (0, 1):
				raise ValueError("raspuns strain: %r" % ((fel, inregistrare),))
			self.redareFel, self.inregistrare = fel, int(inregistrare)
			self.eroareRedare = None
		except Exception as e:
			self.redareFel, self.inregistrare = "", -1
			if self.eroareRedare is None:
				_jurnal("redarea nu se poate citi: %r" % (e,))
			self.eroareRedare = repr(e)
		# encrypted= and video= (boot report, tools/hds-raport.sh: TV channel without image); no log on error
		try:
			criptat, video = self.imagine()
			self.criptat = int(criptat) if int(criptat) in (0, 1) else -1
			self.video = int(video) if -1 <= int(video) <= 16384 else -1
		except Exception:
			self.criptat, self.video = -1, -1
		# tune= (startup report); only a short name of lowercase letters and _ enters the file
		try:
			acord = self.acordare()
			self.acord = acord if isinstance(acord, str) and len(acord) <= 20 and \
				all("a" <= c <= "z" or c == "_" for c in acord) else ""
		except Exception:
			self.acord = ""

	def text(self, acum, bataie=None):
		"""heartbeat: clock written in the heartbeat= field; default now (a real heartbeat, from the main thread)."""
		motive, pana = self.semn(acum)
		return ("pid=%d\nbataie=%.3f\nocupat=%s\nocupat_pana=%.3f\nredare=%s\ninregistrare=%d\ncriptat=%d\nvideo=%d\n"
			"acord=%s\nprima_bataie=%s\ninfobar=%.3f\npornire=%.3f\n"
			% (self.pid, acum if bataie is None else bataie, ",".join(motive), pana, self.redareFel, self.inregistrare,
			self.criptat, self.video, self.acord,
			"" if self.primaBataie is None else "%.3f" % self.primaBataie, _infoBarLa, _pornireDurata))

	def scrie(self, acum=None, bataieVeche=False):
		"""bataieVeche: writing the watchdog thread (point 9): only the "busy" flag is new, the heartbeat remains the one from the
		main thread, so the watchdog can see further from when the thread is silent."""
		if acum is None:
			acum = self.ceas()
		with self.lacat:
			if self._scriereStop:
				return
			text = self.text(acum, self.ultimaBataie if bataieVeche else None)
			if self._scrieFundal:
				# The time belongs to the UI heartbeat, never to the worker that arrives later at the disk.
				if not bataieVeche:
					self.ultimaBataie = acum
				self._cereScriere(text)
				return
			ok = self._scrieText(text)
			if ok and not bataieVeche:
				self.ultimaBataie = acum

	def _cereScriere(self, text):
		with self._scriereConditie:
			self._scriereCeruta = text
			if not self._scriitorPornit:
				try:
					import _thread
					_thread.start_new_thread(self._scrieInFir, ())
				except Exception as eroare:
					_jurnal("scriitorul bataii asteapta urmatoarea cerere: %s" % type(eroare).__name__)
					return
				self._scriitorPornit = True
			self._scriereConditie.notify()

	def _scrieInFir(self):
		threading.current_thread().name = 'HdsBataieDisc'
		while True:
			with self._scriereConditie:
				while self._scriereCeruta is None and not self._scriereStop:
					self._scriereConditie.wait()
				if self._scriereStop:
					self._scriereActiva = True
					break
				text, self._scriereCeruta = self._scriereCeruta, None
				self._scriereActiva = True
			try:
				self._scrieText(text)
			except Exception as eroare:
				_jurnal("scrierea bataii: %s" % type(eroare).__name__)
			finally:
				with self._scriereConditie:
					self._scriereActiva = False
					self._scriereConditie.notify_all()
		try:
			os.remove(self.cale)
		except OSError:
			pass
		finally:
			with self._scriereConditie:
				self._scriereActiva = self._scriitorPornit = False
				self._scriereConditie.notify_all()

	def asteaptaScrierea(self, timeout=2):
		with self._scriereConditie:
			return self._scriereConditie.wait_for(
				lambda: not self._scriereActiva and self._scriereCeruta is None and
					(not self._scriereStop or not self._scriitorPornit), timeout)

	def _scrieText(self, text):
		nou = self.cale + ".nou"
		try:
			with open(nou, "w") as f:
				f.write(text)
			os.replace(nou, self.cale)
			self.scrieri += 1
			if self.eroareScriere is not None:
				_jurnal("bataia se scrie din nou in %s" % self.cale)
			self.eroareScriere = None
			return True
		except (OSError, IOError) as e:
			if self.eroareScriere is None:
				_jurnal("nu pot scrie bataia in %s: %s" % (self.cale, e))
			self.eroareScriere = str(e)
			return False

	def porneste(self):
		from enigma import eTimer
		if self.timer is None:
			self.timer = eTimer()
			self.timer.callback.append(self.pas)
		self.pas()
		self.timer.start(BATAIE_S * 1000, False)
		if self.firOcupat is None:
			self.firOcupat = FirOcupat(ceas=self.ceas)
			self.timerTic = eTimer()
			self.timerTic.callback.append(self.firOcupat.tic)
		self.firOcupat.tic()
		self.timerTic.start(TIC_S * 1000, False)
		if self.supraveghetor is None:
			self.supraveghetor = SupraveghetorPluginExtern(self, raporteaza=_raportorTineInterfata(),
				marcaj=CALE_PLUGIN_TINUT)
			self.supraveghetor.porneste()

	def opreste(self):
		if self.timer is not None:
			self.timer.stop()
		if self.timerTic is not None:
			self.timerTic.stop()
		if self.supraveghetor is not None:
			self.supraveghetor.opreste()
			self.supraveghetor = None
		if self._scrieFundal:
			with self._scriereConditie:
				self._scriereStop = True
				self._scriereCeruta = None
				if not self._scriitorPornit:
					try:
						import _thread
						_thread.start_new_thread(self._scrieInFir, ())
						self._scriitorPornit = True
					except Exception as eroare:
						_jurnal("oprirea scriitorului bataii: %s" % type(eroare).__name__)
				self._scriereConditie.notify()
			return
		try:
			os.remove(self.cale)
		except OSError:
			pass


def textMemorieEs(activ=None):
	"""Information on the watchdog screen and page when image and movie memory is missing (no message on
	TV), with the release sentence after setting the reboot in standby."""
	text = _("Filmele și imaginea posturilor de radio nu pot porni acum; canalele TV merg.")
	try:
		from Components import HdsMemorieDriver
		text += " " + HdsMemorieDriver.textEliberare(HdsMemorieDriver.activaStandby() if activ is None else activ)
	except Exception:
		pass
	return text


def _inStandby():
	from Screens import Standby
	return Standby.inStandby is not None


def _rotorSeMisca():
	try:
		from enigma import eDVBSatelliteEquipmentControl
		sec = eDVBSatelliteEquipmentControl.getInstance()
	except Exception:
		return False
	if sec is None:
		return False
	return bool(sec.isRotorMoving())


def _redareAcum():
	"""(playback, recording) from enigma2. playback: "standby" while the Standby screen is open, "tv" for a service with a
	video track, "radio" for one without, "nothing" without a service. recording: 1 when a recording is running or starts in
	INREGISTRARE_CURAND_S seconds, otherwise 0. Discard if navigation is missing (the heartbeat then writes "unknown")."""
	import NavigationInstance
	nav = NavigationInstance.instance
	if nav is None:
		raise RuntimeError("navigatia nu e pornita")
	inregistrare = 0
	if nav.getRecordings():
		inregistrare = 1
	else:
		urmatoarea = nav.RecordTimer.getNextRecordingTime()
		if urmatoarea > 0 and urmatoarea - time.time() < INREGISTRARE_CURAND_S:
			inregistrare = 1
	from Screens import Standby
	if Standby.inStandby is not None:
		return REDARE_STANDBY, inregistrare
	serviciu = nav.getCurrentService()
	info = serviciu and serviciu.info()
	if not info:
		return REDARE_NIMIC, inregistrare
	from enigma import iServiceInformation
	return (REDARE_TV if info.getInfo(iServiceInformation.sVideoPID) > 0 else REDARE_RADIO), inregistrare


def _imagineAcum():
	"""(encrypted, video) of the current service, for the boot report (tools/hds-raport.sh): encrypted 1/0 (sIsCrypted), video
	= width of the decoded image (sVideoWidth; 0 or -1 while the decoder has not given any image). (-1, -1) without
	service."""
	import NavigationInstance
	nav = NavigationInstance.instance
	serviciu = nav and nav.getCurrentService()
	info = serviciu and serviciu.info()
	if not info:
		return -1, -1
	from enigma import iServiceInformation
	return (1 if info.getInfo(iServiceInformation.sIsCrypted) == 1 else 0), info.getInfo(iServiceInformation.sVideoWidth)


def _acordareAcum():
	"""Tuning error of the current service, for the boot report: name from Components/HdsEcranNegru.py for
	sDVBState (last event of eDVBServicePMTHandler: eventMisconfiguration = configuration, no tuner set
	for this channel; eventNoResources = fara_tuner, all busy; eventTuneFailed = tuning, no signal; ...). ""
	without service or when tuning worked."""
	import NavigationInstance
	nav = NavigationInstance.instance
	serviciu = nav and nav.getCurrentService()
	info = serviciu and serviciu.info()
	if not info:
		return ""
	from enigma import iServiceInformation
	from Components.HdsEcranNegru import eroare_acordare
	return eroare_acordare(info.getInfo(iServiceInformation.sDVBState)) or ""


# ---------------------------------------------------------------- point 9: external plugin on the main thread

def _cadrulFiruluiPrincipal():
	"""Current frame of the main thread (sys._current_frames), or None."""
	try:
		return sys._current_frames().get(threading.main_thread().ident)
	except Exception:
		return None


def _pluginDinCale(cale):
	"""(type, name) of the external plugin from a file path (same decision as external plugin reports)."""
	from Components.HdsPluginExtern import pluginDinCale
	return pluginDinCale(cale)


def pluginExternInStiva(cadru, pluginDinCale=None, adancime=200):
	"""Name of the external plugin of the deepest frame (the one working now) from the stack starting at `cadru`, or None
	when the stack does not pass through any external plugin."""
	pluginDinCale = pluginDinCale or _pluginDinCale
	while cadru is not None and adancime > 0:
		try:
			p = pluginDinCale(cadru.f_code.co_filename)
		except Exception:
			p = None
		if p:
			return p[1]
		cadru = cadru.f_back
		adancime -= 1
	return None


def _nativPrincipal():
	"""Main thread ID in the kernel (/proc/self/task/<tid>), or None."""
	return getattr(threading.main_thread(), "native_id", None)


def _fireAlte():
	"""[(kernel ID, top frame)] of Python threads, except the main one and the watching one."""
	cadre = sys._current_frames()
	eu, principal = threading.get_ident(), threading.main_thread().ident
	rez = []
	for t in threading.enumerate():
		if t.ident in (eu, principal):
			continue
		c = cadre.get(t.ident)
		n = getattr(t, "native_id", None)
		if c is not None and n:
			rez.append((n, c))
	return rez


def _cpuFir(nativ):
	"""Thread CPU time (utime + stime, in ticks), or None."""
	try:
		with open(CALE_FIR_STAT % nativ) as f:
			camp = f.read().rsplit(")", 1)[1].split()
		return int(camp[11]) + int(camp[12])
	except Exception:
		return None


def _ticuriPeSecunda():
	try:
		return float(os.sysconf("SC_CLK_TCK")) or 100.0
	except Exception:
		return 100.0


def _semnAfisaj():
	"""Function that writes TEXT_AFISAJ_PLUGIN on the 4-digit display, done on the main thread (imports here); it itself
	imports nothing new. Without a 4-digit display, in standby or on a color display it writes nothing. Do not discard."""
	try:
		from Components import HdsAfisaj, HdsAfisajLitere
		from Components import HdsAfisajCompat     # noqa: F401 (Display.write takes it from sys.modules)
	except Exception:
		return lambda: False
	octeti = HdsAfisajLitere.octetiText(TEXT_AFISAJ_PLUGIN).decode("latin-1")

	def scrie():
		try:
			a = HdsAfisaj._afisaj
			if a is None or type(a) is not HdsAfisaj.Afisaj or getattr(a, "inAsteptare", False):
				return False
			return bool(a.scrie(octeti))    # last = our text: the first step of the display writes again what it shows
		except Exception as e:
			_jurnal("semnul pe afisaj: %r" % (e,))
			return False
	return scrie


def _afisajInapoi():
	"""On the main thread, after the external plugin has released the thread: the display shows again what it was showing (its step now)."""
	try:
		from Components import HdsAfisaj
		HdsAfisaj.actualizeaza()
	except Exception as e:
		_jurnal("afisajul dupa pluginul extern: %r" % (e,))


# ---------------------------------------------------------------- point 9c: report and message (PZI0612A, 06.12.2026) Until
# now, when an external plugin held the main thread (THAMER 7 Channels on Novaler 4K PRO, 05.12: ~26 minutes of calculation
# every hour), the user saw 10 minutes the frozen screen, without any explanation, then restart; the team received
# nothing. Now:
#   - when the plugin holds the thread for PRAG_RAPORT_PLUGIN_S (watchdog default threshold), the watchdog thread starts
#     the plugin report (Components/HdsPluginExtern.raporteazaTineInterfata, cause "hold-interface", main thread
#     stack and file package), with good minutes before shutdown: after removing the flag, the watchdog stops the
#     interface in at most 15 s, too little for the report;
#   - the CALE_PLUGIN_TINUT flag (in RAM) holds the plugin, since it holds the thread, report status and if the watchdog gave up
#     (written BEFORE the flag disappears);
#   - the plugin finishes by itself: at the first new heartbeat, a small message on the screen (how long it held, data received);
#     the watchdog gives up and stops the interface: after reboot the same message, with "restarted interface" and "plugin remained
#     on". Nothing is deactivated (Eduard, 05.12 22:51). The watchdog screen and page show the last lock (state()). Without
# reporter and without mark (old tests), the watchdog does what it used to do.
_lacatMarcaj = threading.Lock()


def _cadreDinFir(cadru, adancime=200):
	"""[(file, line, function)] from the lowest frame (mytest.py) to `cadru`, copied on the spot (that thread
	continues). No imports: called from the watchdog thread."""
	rez = []
	while cadru is not None and adancime > 0:
		cod = getattr(cadru, "f_code", None)
		try:
			rand = int(getattr(cadru, "f_lineno", 0) or 0)
		except Exception:
			rand = 0
		rez.append((getattr(cod, "co_filename", None) or "?", rand, getattr(cod, "co_name", None) or "?"))
		cadru = getattr(cadru, "f_back", None)
		adancime -= 1
	rez.reverse()
	return rez


def pluginSiFelInStiva(cadru, pluginDinCale=None, adancime=200):
	"""(type, name) of the external plugin of the deepest frame in the stack, or None (like pluginExternInStiva, with the type)."""
	pluginDinCale = pluginDinCale or _pluginDinCale
	while cadru is not None and adancime > 0:
		try:
			p = pluginDinCale(cadru.f_code.co_filename)
		except Exception:
			p = None
		if p:
			return tuple(p[:2])
		cadru = cadru.f_back
		adancime -= 1
	return None


def scrieMarcaj(schimbari, cale=None, nou=False):
	"""Mark of the plugin holding the interface (key=value, in RAM): read, changed, written whole. new=True: another one
	instead of the old one. True if written. Do not throw."""
	cale = cale or CALE_PLUGIN_TINUT
	with _lacatMarcaj:
		d = {} if nou else (citesteCheiValori(cale) or {})
		for k, v in schimbari.items():
			d[k] = " ".join(str(v).split())
		try:
			with open(cale + ".nou", "w") as f:
				f.write("".join("%s=%s\n" % (k, d[k]) for k in sorted(d)))
			os.replace(cale + ".nou", cale)
			return True
		except (OSError, IOError) as e:
			_jurnal("marcajul pluginului care tine interfata: %s" % e)
			return False


def textMesajPluginTinut(d, repornit=False, pentruOm=True):
	"""Small message on screen (and line in the watchdog screen and page, with pentruOm=False) after a hang: which plugin, how
	much, what was done and what we are doing. d: flag."""
	nume = d.get("nume") or "?"
	durata = textDurata(_intreg(d.get("secunde")))
	if repornit:
		text = "%s %s" % (_("Pluginul %s a ținut receptorul ocupat %s, așa că am repornit interfața.") % (nume, durata),
			_("Pluginul a rămas pornit, nu am oprit nimic."))
	else:
		text = _("Pluginul %s a ținut receptorul ocupat %s. A terminat, iar receptorul merge mai departe.") % (nume, durata)
	raport = d.get("raport") or ""
	if raport == "trimis":
		echipa = _("Am primit datele și ne uităm cum îl facem să meargă fără blocări.")
	elif raport in ("pornit", "coada"):
		echipa = _("Datele ajung la noi imediat ce receptorul are internet, apoi ne uităm cum îl facem să meargă fără blocări.")
	else:
		echipa = _("Ne uităm cum îl facem să meargă fără blocări.")
	text = "%s %s" % (text, echipa)
	if pentruOm:
		text = "%s %s" % (text, _("Nu trebuie să faci nimic."))
	return text


def textPluginTinut(d):
	"""Line in the watchdog screen and page: last lock from an external plugin (from mark), or ""
	when none is finished in this receiver boot."""
	if not d or not d.get("nume") or (d.get("aratat") != "1" and d.get("terminat") != "1"):
		return ""
	ora = _intreg(d.get("ora"))
	cand = time.strftime("%d.%m %H:%M", time.localtime(ora)) if ora else "?"
	return "%s %s" % (_("Ultima blocare, %s:") % cand, textMesajPluginTinut(d, d.get("repornit") == "1", pentruOm=False))


def _arataMesajPlugin(text):
	"""Small message that closes itself (Screens/HdsAnuntRetea), on the main thread. True if shown."""
	try:
		from Screens.InfoBar import InfoBar
		sesiune = InfoBar.instance.session if InfoBar.instance is not None else None
		if sesiune is None:
			return False
		from Screens import HdsAnuntRetea
		HdsAnuntRetea.arata(sesiune, text, "", DURATA_MESAJ_PLUGIN_MS)
		return True
	except Exception as e:
		_jurnal("mesajul pluginului care a tinut interfata: %r" % (e,))
		return False


def dupaPluginTinut(pid, acum, cale=None, arata=None, ceasPerete=None, asteapta=False):
	"""On the main thread, at the first heartbeat after the plugin released the thread in the same process (interface was
	not stopped): small message, only once. The text; WAIT when waiting=True and report is still sending; None without message. Do
	not throw."""
	try:
		cale = cale or CALE_PLUGIN_TINUT
		d = citesteCheiValori(cale)
		if not d or _intreg(d.get("pid")) != pid or d.get("aratat") == "1":
			return None
		if asteapta and d.get("raport") == "pornit":
			return ASTEPT
		try:
			inceput = float(d.get("inceput") or 0)
		except ValueError:
			inceput = 0
		secunde = max(_intreg(d.get("secunde")), int(acum - inceput) if inceput else 0)
		schimbari = {"terminat": 1, "secunde": secunde, "ora": int((ceasPerete or time.time)())}
		scrieMarcaj(schimbari, cale)
		d.update(dict((k, str(v)) for k, v in schimbari.items()))
		text = textMesajPluginTinut(d, repornit=False)
		aratat = (arata or _arataMesajPlugin)(text)
		if not aratat and asteapta:
			return ASTEPT        # session not ready: again at the next heartbeat
		# shown=1 only after the message actually appeared (or after the last attempt), so it is not lost
		scrieMarcaj({"aratat": 1}, cale)
		jurnalPaznic("pluginul extern %s a tinut firul principal %d s si a terminat; raportul: %s; mesajul pe ecran: %s"
			% (d.get("nume"), secunde, d.get("raport") or "nu", "da" if aratat else "nu"))
		return text
	except Exception as e:
		_jurnal("dupa pluginul care a tinut interfata: %r" % (e,))
		return None


_ceasMesajPlugin = [None]


INCERCARI_MESAJ_PLUGIN = 8                 # after restart: how many attempts (at INTARZIERE_MESAJ_PLUGIN_MS) until the session appears


def incearcaMesajPlugin(text, cheie, ramase, cale=None, arata=None, din_nou=None):
	"""From eTimer, after reboot: the message; shown=1 in mark only after it appeared (or after the last attempt)
	and only if the mark is still of the same lock (key = (pid, start)). Otherwise try again. True = shown."""
	cale = cale or CALE_PLUGIN_TINUT
	aratat = (arata or _arataMesajPlugin)(text)
	if not aratat and ramase > 0:
		(din_nou or _programeazaMesajPlugin)(text, cheie, ramase - 1)
		return False
	d = citesteCheiValori(cale) or {}
	if (d.get("pid"), d.get("inceput")) == cheie:
		scrieMarcaj({"aratat": 1}, cale)
	jurnalPaznic("dupa repornire: mesajul pluginului %s pe ecran: %s" % (d.get("nume") or "?", "da" if aratat else
		"nu (sesiunea n-a fost gata)"))
	return aratat


def _programeazaMesajPlugin(text, cheie, ramase=INCERCARI_MESAJ_PLUGIN):
	"""Message after reboot, from an eTimer (interface just starting)."""
	from enigma import eTimer
	t = eTimer()
	t.callback.append(lambda: incearcaMesajPlugin(text, cheie, ramase))
	_ceasMesajPlugin[0] = t
	t.start(INTARZIERE_MESAJ_PLUGIN_MS, True)


def pluginTinutDeDinainte(pid=None, acum=None, cale=None, programeaza=None, coada=None):
	"""From start(), in the process started after the watchdog stopped the interface held by an external plugin: the
	message (with "restarted interface") and the report queue sent on the spot. Only once per flag, only for a hang
	finished by at most PLUGIN_TINUT_ARATA_S. The text, or None. Do not discard."""
	try:
		cale = cale or CALE_PLUGIN_TINUT
		pid = os.getpid() if pid is None else pid
		acum = monotonic() if acum is None else acum
		d = citesteCheiValori(cale)
		if not d or d.get("aratat") == "1" or _intreg(d.get("pid")) == pid:
			return None
		try:
			sfarsit = float(d.get("inceput") or 0) + _intreg(d.get("secunde"))
		except ValueError:
			sfarsit = -1
		if d.get("renuntat") != "1" or not 0 <= acum - sfarsit <= PLUGIN_TINUT_ARATA_S:
			scrieMarcaj({"aratat": 1}, cale)
			return None
		# only once per mark: this process takes it (restarted); shown=1 comes after the message actually appears
		scrieMarcaj({"repornit": 1}, cale)
		d.update({"repornit": "1"})
		text = textMesajPluginTinut(d, repornit=True)
		if d.get("raport") in ("pornit", "coada"):
			try:
				if coada is not None:
					coada()
				else:
					from Components import HdsPluginExtern
					HdsPluginExtern.trimiteCoadaAcum(INTARZIERE_COADA_PLUGIN_S)
			except Exception as e:
				_jurnal("coada rapoartelor dupa repornire: %r" % (e,))
		(programeaza or _programeazaMesajPlugin)(text, (d.get("pid"), d.get("inceput")))
		jurnalPaznic("dupa repornire: pluginul extern %s tinuse firul principal %d s (raportul: %s); mesajul urmeaza"
			% (d.get("nume"), _intreg(d.get("secunde")), d.get("raport") or "nu"))
		return text
	except Exception as e:
		_jurnal("pluginul care a tinut interfata, dupa repornire: %r" % (e,))
		return None


def _raportorTineInterfata():
	"""Function that starts the report of the plugin holding the interface, linked here, on the main thread (watchdog
	thread imports nothing). None without HdsPluginExtern."""
	try:
		from Components import HdsPluginExtern as E
	except Exception as e:
		_jurnal("raportul pluginului care tine interfata fara HdsPluginExtern: %r" % (e,))
		return None
	jurnal = os.environ.get("HDS_WATCHDOG_LOG", CALE_JURNAL)

	def raporteaza(fel, nume, cadre, secunde, fire):
		return E.raporteazaTineInterfata(fel, nume, cadre, secunde, fire, jurnal=jurnal)
	return raporteaza


class SupraveghetorPluginExtern(object):
	"""Point 9 from the head of the file. step() is a single look (tests call it directly); start() does it on its
	own thread, every PAS_PLUGIN_EXTERN_S seconds."""

	def __init__(self, bataie, cadru=None, pluginDinCale=None, semn=None, fire=None, cpu=None, principal=None,
			ticuri=None, raporteaza=None, marcaj=None, ceasPerete=None):
		self.b = bataie
		# point 9c: report(type, name, frames, seconds, threads) starts the report (Heartbeat.start gives the reporter
		# linked on the main thread); mark: mark path. Without them (old tests): no report, no mark.
		self.raporteaza = raporteaza
		self.marcaj = marcaj
		self.ceasPerete = ceasPerete or time.time
		self.raportPentru = None    # ultimaBataie of the silence for which the report started
		self.lucru = None           # report thread (or _Reported), with .ready, .ok, .in_coada
		self.stareRaport = ""       # "", "started", "sent", "queue", "left"
		self.fireRaport = False     # 9b: plugin threads hold the CPU, main thread runs slowly (not held)
		self.cadru = cadru or _cadrulFiruluiPrincipal
		self.semn = semn if semn is not None else _semnAfisaj()
		# point 9b: other threads, their CPU time, main thread (tests give them false)
		self.fire = fire or _fireAlte
		self.cpu = cpu or _cpuFir
		self.principal = principal or _nativPrincipal
		self.ticuri = ticuri or _ticuriPeSecunda()
		self.esantion = None    # (clock, {thread: ticks}) at the previous look, while the heartbeat
		# is silent the decision is made once, here, on the main thread: watchdog thread imports nothing (main thread can
		# be stuck even in a plugin import, with the import lock taken)
		if pluginDinCale is None:
			try:
				from Components.HdsPluginExtern import pluginDinCale
			except Exception as e:
				_jurnal("supravegherea pluginurilor externe fara HdsPluginExtern: %r" % (e,))
				pluginDinCale = lambda cale: None
		self.pluginDinCale = pluginDinCale
		self.anuntat = None     # (ultimaBataie, name) for which it was already written in the log
		self.stop = threading.Event()
		self.fir = None

	def _scoate(self, acum):
		if self.b.ocupat.pop(CHEIE_PLUGIN_EXTERN, None) is not None:
			self.b.scrie(acum, bataieVeche=True)

	def pas(self):
		"""Returns what it decided: "alive" (heartbeat is fresh), "not-a-plugin" (main thread is silent outside
		an external plugin: watchdog decides as for any silence), "wait:<name>", "too-much:<name>"."""
		b = self.b
		acum = b.ceas()
		ultima = b.ultimaBataie
		try:
			self._raportLaZi()
		except Exception as e:
			_jurnal("starea raportului pluginului: %r" % (e,))
		if ultima is None or acum - ultima < PRAG_PLUGIN_EXTERN_S:
			self.esantion = None
			return "viu"
		cadru = self.cadru()
		nume = pluginExternInStiva(cadru, self.pluginDinCale)
		fire = 0
		if not nume:
			try:
				nume, fire = self._pluginPeFire(acum)
			except Exception as e:
				_jurnal("firele pluginurilor externe: %r" % (e,))
				nume, fire = None, 0
		with b.lacat:
			if b.ultimaBataie != ultima:
				return "viu"
			if not nume:
				self._scoate(acum)
				return "nu-e-plugin"
			motiv = "%s:%s" % (MOTIV_PLUGIN_EXTERN, nume)
			if acum - ultima >= TOTAL_PLUGIN_EXTERN_S:
				# point 9c: mark for the message after reboot, BEFORE the sign disappears (after it the watchdog
				# stops the interface in at most one check); a small file in RAM
				try:
					self._renunta(nume, cadru, ultima, acum, fire)
				except Exception as e:
					_jurnal("marcajul pluginului care tine interfata: %r" % (e,))
				self._scoate(acum)
				if self.anuntat != (ultima, "prea-mult"):
					self.anuntat = (ultima, "prea-mult")
					_jurnal("%s %s de %d s, peste %d s: paznicul nu mai asteapta"
						% (motiv, "tine procesorul cu firele lui" if fire else "tine firul principal", int(acum - ultima),
						TOTAL_PLUGIN_EXTERN_S))
				return "prea-mult:" + nume
			pana = min(acum + DURATA_PLUGIN_EXTERN_S, ultima + TOTAL_PLUGIN_EXTERN_S)
			b.ocupat[CHEIE_PLUGIN_EXTERN] = [motiv, float(DURATA_PLUGIN_EXTERN_S), ultima, pana]
			b.scrie(acum, bataieVeche=True)
		if self.anuntat != (ultima, nume):
			self.anuntat = (ultima, nume)
			if fire:
				_jurnal("%s: %d fire ale pluginului tin procesorul, firul principal lucreaza incet de %d s; paznicul asteapta "
					"cel mult %d s de la ultima bataie" % (motiv, fire, int(acum - ultima), TOTAL_PLUGIN_EXTERN_S))
			else:
				_jurnal("%s tine firul principal de %d s; paznicul asteapta cel mult %d s de la ultima bataie"
					% (motiv, int(acum - ultima), TOTAL_PLUGIN_EXTERN_S))
			try:
				self.semn()
			except Exception:
				pass
		try:
			self._poateRaporta(nume, fire, cadru, ultima, acum)
		except Exception as e:
			_jurnal("raportul pluginului care tine interfata: %r" % (e,))
		return ("asteapta-fire:" if fire else "asteapta:") + nume

	# ---- point 9c: report and flag (watchdog thread: no imports, no eTimer) ----

	def _felSiFire(self, nume, cadru, fire):
		"""(type, [(thread, frames)]): plugin type (Extensions, SystemPlugins) and, when its threads hold the CPU (9b),
		their stacks."""
		p = pluginSiFelInStiva(cadru, self.pluginDinCale)
		fel = p[0] if p and p[1] == nume else None
		alte = []
		if fire or fel is None:
			for nativ, c in self.fire():
				q = pluginSiFelInStiva(c, self.pluginDinCale)
				if q and q[1] == nume:
					fel = fel or q[0]
					if fire:
						alte.append(("fir %s" % nativ, _cadreDinFir(c)))
		return fel, alte

	def _poateRaporta(self, nume, fire, cadru, ultima, acum):
		"""Plugin holds the thread for at least PRAG_RAPORT_PLUGIN_S: report (once per silence) and flag."""
		if self.raporteaza is None or self.raportPentru == ultima or acum - ultima < PRAG_RAPORT_PLUGIN_S:
			return
		self.raportPentru = ultima
		fel, alte = self._felSiFire(nume, cadru, fire)
		if fel is None:
			return
		self.lucru = self.raporteaza(fel, nume, _cadreDinFir(cadru), acum - ultima, alte)
		self.stareRaport = "pornit" if self.lucru is not None else ""
		self.fireRaport = bool(fire)
		if self.b.ultimaBataie != ultima:
			return      # main thread released the plugin just now: no mark, message no longer makes sense
		self._marcheaza(fel, nume, ultima, acum, nou=True)
		self._raportLaZi()
		_jurnal("pluginul extern %s tine firul principal de %d s: raportul %s" % (nume, int(acum - ultima),
			"pornit" if self.stareRaport == "pornit" else (self.stareRaport or "nepornit")))

	def _marcheaza(self, fel, nume, ultima, acum, nou=False, **alte):
		if self.marcaj is None:
			return
		date = {"pid": self.b.pid, "nume": nume, "inceput": "%.3f" % ultima, "secunde": int(acum - ultima),
			"raport": self.stareRaport, "ora": int(self.ceasPerete())}
		if fel is not None or nou:
			date["fel"] = fel or ""
		if nou:
			date.update({"renuntat": 0, "aratat": 0, "terminat": 0, "repornit": 0, "fire": int(self.fireRaport)})
		date.update(alte)
		# 9b: main thread is not held, only starved, so a heartbeat can come while plugin threads are still working:
		# no "finished" message in the same process (it would be untrue); report, mark and message after a reboot
		# remain
		if scrieMarcaj(date, self.marcaj, nou=nou) and not self.fireRaport:
			self.b.pluginTinut = True

	def _renunta(self, nume, cadru, ultima, acum, fire=0):
		"""Watchdog no longer waits: mark says the interface will be stopped (message after reboot)."""
		if self.marcaj is None:
			return
		nou = self.raportPentru != ultima
		fel = None
		if nou:
			self.fireRaport = bool(fire)
			fel, _alte = self._felSiFire(nume, cadru, 0)
		self._marcheaza(fel, nume, ultima, acum, nou=nou, renuntat=1)

	def _raportLaZi(self):
		"""Started report finished: its status in mark (sent, queue, released)."""
		lucru = self.lucru
		if lucru is None or self.stareRaport != "pornit" or not getattr(lucru, "gata", False):
			return
		self.stareRaport = "trimis" if lucru.ok is True else ("coada" if getattr(lucru, "in_coada", False) else "lasat")
		if self.marcaj is not None:
			d = citesteCheiValori(self.marcaj)
			if d and _intreg(d.get("pid")) == self.b.pid and d.get("inceput") == "%.3f" % self.raportPentru:
				scrieMarcaj({"raport": self.stareRaport}, self.marcaj)
		_jurnal("raportul pluginului care tine interfata: %s" % self.stareRaport)

	def _pluginPeFire(self, acum):
		"""Point 9b: (name, how many threads) of the external plugin whose threads took at least PRAG_FIRE_PLUGIN cores
		from the previous look, while the main thread also worked (its processor time increased); otherwise (None, 0).
		The first look of a silence only notes the times."""
		principal = self.principal()
		pluginuri = {}
		for nativ, cadru in self.fire():
			p = pluginExternInStiva(cadru, self.pluginDinCale)
			if p:
				pluginuri[nativ] = p
		ticuri = {}
		for nativ in list(pluginuri) + [principal]:
			t = self.cpu(nativ) if nativ else None
			if t is not None:
				ticuri[nativ] = t
		inainte, self.esantion = self.esantion, (acum, ticuri)
		if inainte is None or principal not in ticuri or principal not in inainte[1]:
			return None, 0
		# average from the previous look of the same silence, no matter how far: when the Python lock is highly sought and
		# this thread looks rarely, a rare look still says who took the CPU
		durata = acum - inainte[0]
		if durata <= 0:
			return None, 0
		principal_s = (ticuri[principal] - inainte[1][principal]) / self.ticuri
		if principal_s <= 0:
			return None, 0          # main thread did not work at all: it waits or is blocked, not starved
		if principal_s >= PRAG_PRINCIPAL_PLIN * durata:
			return None, 0          # main thread has CPU: the silence is its own (a loop of ours), as until now
		pe = {}
		for nativ, p in pluginuri.items():
			if nativ in ticuri and nativ in inainte[1]:
				d = ticuri[nativ] - inainte[1][nativ]
				if d > 0:
					s = pe.setdefault(p, [0, 0])
					s[0] += d
					s[1] += 1
		if not pe:
			return None, 0
		p, (d, n) = max(pe.items(), key=lambda x: x[1][0])
		if d / self.ticuri < PRAG_FIRE_PLUGIN * durata:
			return None, 0
		return p, n

	def _bucla(self):
		# at PAS_FIR_S: look at point 10; at PAS_PLUGIN_EXTERN_S: step() from above, as before
		pas_s = min(PAS_FIR_S, PAS_PLUGIN_EXTERN_S)
		trecut = 0.0
		inceput = monotonic()
		while not self.stop.wait(pas_s):
			# Reuse this heartbeat for slow UI calls. No extra sampling thread.
			sampler = sys.modules.get("Components.HdsApelLent")
			if getattr(sampler, "_activ", None) is not None:
				try:
					sampler._mostra()
				except Exception:
					pass
			# PLG 0.7.7: how long this thread stayed over pas_s to run again (Python lock held by other code)
			intarziere = monotonic() - inceput - pas_s
			fir = getattr(self.b, "firOcupat", None)
			if fir is not None:
				try:
					noteaza = getattr(fir, "intarzierePaznic", None)
					if noteaza is not None:
						noteaza(intarziere)
					fir.privire()
				except Exception as e:
					_jurnal("cine tine firul principal: %r" % (e,))
			trecut += pas_s
			if trecut + 1e-6 < PAS_PLUGIN_EXTERN_S:
				inceput = monotonic()
				continue
			trecut = 0.0
			try:
				self.pas()
			except Exception as e:
				_jurnal("supravegherea pluginurilor externe: %r" % (e,))
			inceput = monotonic()

	def porneste(self):
		if self.fir is None:
			self.fir = threading.Thread(target=self._bucla, name="HdsPaznicPluginExtern")
			self.fir.daemon = True
			self.fir.start()

	def opreste(self):
		self.stop.set()
		self.fir = None


# ---------------------------------------------------------------- point 10: who holds the main thread (0.7.5, PRN)

def jurnalPaznic(text, cale=None):
	"""A line "enigma2: ..." in the watchdog log (CALE_JURNAL), which always goes into the beta tester's package (no daily
	limit, Components/HdsBetaTester._newWatchdogLines), and the same text in the interface log. Opened, written to the end
	and closed at each line (the watchdog also writes to the end of the same file). Do not discard."""
	_jurnal(text)
	cale = cale or os.environ.get("HDS_WATCHDOG_LOG", CALE_JURNAL)
	try:
		with open(cale, "a") as f:
			f.write("%s enigma2: %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), text))
	except (OSError, IOError):
		pass


def _scurt(cale):
	"""File path without the installation folder: Components/HdsX.py, Plugins/Extensions/Y/plugin.py, python3.14/z.py."""
	cale = cale or "?"
	i = cale.rfind("/python/")
	if i >= 0:
		return cale[i + 8:]
	i = cale.find("/python3")
	return cale[i + 1:] if i >= 0 else cale


_BUCLA = ("e2reactor.py", "mytest.py", "twisted/")


def locDinCadru(cadru, adancime=200):
	"""Where the main thread is: (inner, entry) as texts "Fisier.py:line function" (inner = the frame working now, entry =
	the first frame after the enigma2 loop, i.e., who was called from C++), or None when the thread is in the C++ loop
	(top frame is e2reactor.py, poll: C++ code or a driver is working) or the frame is unknown."""
	if cadru is None:
		return None
	cod = cadru.f_code
	fisier = cod.co_filename or ""
	if fisier.endswith("e2reactor.py"):
		return None
	interior = "%s:%d %s" % (_scurt(fisier), cadru.f_lineno or 0, cod.co_name)
	intrare = interior
	c = cadru
	while c is not None and adancime > 0:
		f = c.f_code.co_filename or ""
		if any(b in f for b in _BUCLA):
			break
		intrare = "%s:%d %s" % (_scurt(f), c.f_lineno or 0, c.f_code.co_name)
		c = c.f_back
		adancime -= 1
	return interior, intrare


# HDSatelit 0.7.6 (FRZ, reports 2150, 2149, 2096): "isdir <- Screen.py execBegin" did not say who called isdir, and
# "os.stat <- ActionMap.action" with 2 looks in 11 s did not separate reading from GIL waiting or process scheduling. The
# line has the middle frame and the most seen place of other Python threads. Another thread's frame is an observation,
# not proof that it held the lock: a C call like time.sleep leaves the caller's frame in Python: one.
_ASTEAPTA = ("wait", "_wait_for_tstate_lock", "select", "poll", "accept", "recv", "recv_into", "readline", "sleep",
	"_worker", "join")
# PRF0312A (03.12.2026, receiver 29a50a83, SF8008, logs 15921-16023): at each boot the line named
# "hds-procesor-raport HdsProcesorRaport.py:485 _loop", and line 485 is time.sleep(PAS_S): the thread was sleeping in a C
# call, so its Python frame was the caller's (_loop), not "sleep". Now the source line is also read (linecache, only on
# the watchdog thread): a thread stopped in a wait call from C is no longer "observed" as working.
_APEL_ASTEPTARE = re.compile(r"(?:^|[^\w])(?:sleep|wait|wait_for|select|poll|accept|recv|recv_into|recvfrom|readline|"
	r"acquire|communicate|waitpid)\s*\(")


def _randAsteapta(cadru):
	"""True when the top frame line calls a wait from C (time.sleep, Event.wait, select, recv ...)."""
	try:
		import linecache
		text = linecache.getline(cadru.f_code.co_filename or "", cadru.f_lineno)
	except Exception:
		return False
	return bool(text) and bool(_APEL_ASTEPTARE.search(text.split("#", 1)[0]))


def _bibliotecaPython(scurt):
	return scurt.startswith("python3") or scurt.startswith("<frozen") or "/python3." in scurt or "twisted/" in scurt


def lantDinCadru(cadru, maxim=12):
	"""Callers without arguments or variables, for libraries and packaged modules."""
	rez = []
	while cadru is not None and len(rez) < maxim:
		cod = cadru.f_code
		if any(b in (cod.co_filename or '') for b in _BUCLA):
			break
		rez.append(('%s:%s %s' % (_scurt(cod.co_filename), cadru.f_lineno, cod.co_name))[:150].replace('\n', '?').replace('\r', '?'))
		cadru = cadru.f_back
	return ' <- '.join(rez)[:1500]


def mijlocDinCadru(cadru, adancime=200):
	"""Middle frame as text "Fisier.py:line function": above the inner one, the first from the image code or a plugin, other
	than the entry; None when the stack has no such thing (two frames, library only)."""
	loc = locDinCadru(cadru)
	if loc is None:
		return None
	interior, intrare = loc
	c = cadru.f_back
	while c is not None and adancime > 0:
		f = c.f_code.co_filename or ""
		if any(b in f for b in _BUCLA):
			return None
		text = "%s:%d %s" % (_scurt(f), c.f_lineno or 0, c.f_code.co_name)
		if text == intrare:
			return None
		if not _bibliotecaPython(_scurt(f)) and text != interior:
			return text
		c = c.f_back
		adancime -= 1
	return None


# TDN0112S (TODO 15.11 11:03 TSR; group 69f62f22 on 0.8.0: 16 freezes on 14 receivers, up to 35 s, only
# 'skin.py readSourceWidget'): when the main thread builds a skin screen, the row also states the skin component it is
# working on (screen, source, converter, renderer), read from the readSourceWidget frame variables; short text only, nothing
# extracted from the skin. A skin converter that reads disk or network during construction appears by name.
_CHEI_PIESA = (("name", "ecranul"), ("wsource", "sursa"), ("ctype", "convertorul"), ("wrender", "randatorul"))


def _textScurt(v, maxim=60):
	if not isinstance(v, str) or not v:
		return None
	return v[:maxim].replace(chr(10), "?").replace(chr(13), "?")


def piesaTemaDinCadru(cadru, adancime=200):
	"""'screen X, source S, converter C, renderer R' when the stack passes through skin.py readSourceWidget; otherwise None."""
	c = cadru
	while c is not None and adancime > 0:
		cod = c.f_code
		if cod.co_name == "readSourceWidget" and (cod.co_filename or "").replace("\\", "/").endswith("skin.py"):
			try:
				v = c.f_locals
				parti = []
				for cheie, eticheta in _CHEI_PIESA:
					x = _textScurt(v.get(cheie))
					if x:
						parti.append("%s %s" % (eticheta, x))
				return ", ".join(parti) or None
			except Exception:
				return None
		c = c.f_back
		adancime -= 1
	return None


def _ticuriFir(tid, root=None):
	"""utime+stime (ticks) of the process tid thread, from /proc/self/task/<tid>/stat, or None."""
	try:
		with open(os.path.join(root or _ROOT_PROC, "self", "task", str(int(tid)), "stat")) as f:
			camp = f.read(512).rsplit(")", 1)[1].split()
		return int(camp[11]) + int(camp[12])
	except Exception:
		return None


_ticuriVazute = {}


def _cadreleAltorFire(ticuri=None):
	"""[(thread name, top frame)] for Python threads other than the main and watchdog threads. JRZ0112C (7e9811f3,
	7f8170f4, f9946885, c2f6d02e, e323dc5b, 32074e65, 25de8f44, b9786e73, 90481fe6; 0.8.0): "busy" rows of 15-26 s named
	"hds-procesor-raport HdsProcesorRaport.py:485 _loop", i.e., a thread sleeping in time.sleep (C call, no Python
	frame of its own, thus escaped _WAIT). R/S state does not help: as far as the watchdog is concerned, any other Python thread
	is waiting for the lock (S). The thread's CPU time (utime+stime) is compared with the previous observation: a thread
	that did not use the CPU between two observations is no longer named; at the first observation or without /proc it
	remains as before."""
	try:
		ticuri = ticuri or _ticuriFir
		cadre = sys._current_frames()
		fire = dict((t.ident, t) for t in threading.enumerate())
		eu, principal = threading.get_ident(), threading.main_thread().ident
		rez, vazute = [], {}
		# PRN0712A (07.12.2026): neither the watchdog's hds-stive thread (StiveLaCerere): it only works when hds-watchdog requests
		# the stacks during the main thread's silence, so the "busy" row named it as the thread holding the lock (packets 18992, 19016,
		# 19056, 19146: "hds-stive HdsPaznic.py _loop (20)"), instead of the actual cause.
		servitor = getattr(_stiveLaCerere[0], "fir", None)
		for i, c in cadre.items():
			if i in (eu, principal):
				continue
			t = fire.get(i)
			if t is not None and t is servitor:
				continue
			nid = getattr(t, "native_id", None)
			acum = ticuri(nid) if nid is not None else None
			inainte = _ticuriVazute.get(nid)
			if acum is not None:
				vazute[nid] = acum
			if acum is not None and inainte is not None and acum <= inainte:
				continue
			rez.append((t.name if t is not None else "fir %s" % i, c))
		_ticuriVazute.clear()
		_ticuriVazute.update(vazute)
		return rez
	except Exception:
		return []


def locAltFir(cadru):
	"""Top location of another thread, or None when the thread is waiting (wait, get, select, sleep...) or looping."""
	if cadru is None:
		return None
	cod = cadru.f_code
	if cod.co_name in _ASTEAPTA:
		return None
	f = cod.co_filename or ""
	if any(b in f for b in _BUCLA):
		return None
	if _randAsteapta(cadru):
		return None
	return "%s:%d %s" % (_scurt(f), cadru.f_lineno or 0, cod.co_name)


def _secundeDeLaPornire():
	"""How many seconds the process has (field 22 of /proc/self/stat vs /proc/uptime), or None."""
	try:
		with open("/proc/self/stat") as f:
			camp = f.read().rsplit(")", 1)[1].split()
		with open("/proc/uptime") as f:
			up = float(f.read().split()[0])
		return max(0.0, up - int(camp[19]) / float(os.sysconf("SC_CLK_TCK")))
	except Exception:
		return None


PRAG_FIR_OCUPAT_S = 3.0         # the main thread is silent for this long (the 1 s clock did not tick): a row in the watchdog log.
INCA_OCUPAT_S = 60.0            # a silence lasting this long receives a row immediately (the watchdog can stop it at 120 s).
TIC_S = 1                       # the small clock on the main thread (memory only, nothing on disk).
PAS_FIR_S = 1                   # how often the watchdog thread checks it.
RANDURI_FIR_MAX = 20            # at most so many "busy" lines on PLG process
# 0.7.7 (lines of 3,0-3,6 s with a single look from 2186, 2206 packages and from 0.7.6: 2454, 2459, 2500): looks started only
# at PRAG_FIR_OCUPAT_S of silence, so at a silence of 3-4 s only one was the expected number and the line could not say if the
# main thread was working or waiting for the Python lock held by another thread. Now looks start from PRAG_PRIVIRI_S, and
# the line also says how long the watchdog itself stayed after the Python lock: a thread that cannot look at the second means
# someone else (another thread or C++) holds the lock without pause. The line is written as before: only when a look
# caught the silence at PRAG_FIR_OCUPAT_S or more (same number of lines, threshold RANDURI_FIR_MAX unchanged). The
# delay also includes the watchdog's scheduling or reads; it is not a separate measurement of the Python lock.
PRAG_PRIVIRI_S = 1.0
PRAG_ASTEPTARE_PAZNIC_S = 1.0
PRAG_PAS_PORNIRE_S = 3.0        # a startup step (import, AUTOSTART or SESSIONSTART of a plugin) that is longer enters the row.


# OPK0 (25.11.2026, tamiciav7: keys respond after 2-3 s, sometimes 10-15 s; logs only had the code location): next
# to the "busy" row and when load spikes, the receiver state from /proc, read on the watchdog thread (nothing on the
# main thread): load (/proc/loadavg), CPU percentage spent waiting for disk (iowait, /proc/stat), sectors written to
# disks (/proc/diskstats) and the top 3 processes by CPU (/proc/<pid>/stat), over the last ~10 s or during silence.
PAS_SISTEM_S = 5                # how often a system sample is taken (from the watchdog thread) PRF0112C:
# passing through all processes (/proc/<pid>/stat, ~150 files) at each sample held the watchdog thread at 3,6-10%
# of a core on ZGEMMA H8.2H Plus .129 (from 22% that the interface took at rest). Load, processor, disk and memory
# remain at PAS_SISTEM_S; processes are read at PAS_PROCESE_S and when they really need to be written (a load
# jump: a whole sample on the spot). Process percentages are calculated on the true interval between whole samples,
# so they remain correct.
PAS_PROCESE_S = 15
FEREASTRA_SISTEM_S = 10         # the time period over which differences are calculated, when not silent.
SALT_INCARCARE = 1.0            # 1-minute load increases by this much compared to the lowest in the last ~30 s: a row.
PAUZA_SALT_S = 120              # at most one spike row every this many seconds.
RANDURI_SALT_MAX = 20           # and at most this many per process.
_ROOT_PROC = "/proc"


def _citeste(cale):
	"""PRF0212A (02.12.2026): use os.open/os.read instead of open(); on ZGEMMA H8.2H Plus, open() in text mode costs ~1
	ms of CPU per file, os.read ~0,15 ms, and the process sample (at PAS_PROCESE_S) reads ~140 stat files. It
	throws OSError like open(); corrupted text is replaced (previously UnicodeDecodeError, also caught by callers)."""
	fd = os.open(cale, os.O_RDONLY | getattr(os, "O_BINARY", 0))
	try:
		parti = []
		while True:
			b = os.read(fd, 65536)
			if not b:
				break
			parti.append(b)
	finally:
		os.close(fd)
	return b"".join(parti).decode("utf-8", "replace")


def mostraMemorieProces(proc=None):
	"""Only current process counters, including on cores without smaps_rollup."""
	valori = {}
	try:
		with open((proc or _ROOT_PROC) + "/self/status", "r") as f:
			text = f.read(16384)
		for rand in text.splitlines():
			cheie, sep, rest = rand.partition(":")
			if sep and cheie in ("VmRSS", "VmHWM", "VmData", "VmSize", "VmSwap", "RssAnon", "RssFile", "RssShmem", "Threads"):
				c = rest.split()
				if ((cheie == "Threads" and len(c) == 1) or
						(cheie != "Threads" and len(c) == 2 and c[1] == "kB")) and c[0].isdigit():
					n = int(c[0])
					if n <= 2 ** 63 - 1:
						valori[cheie] = n
	except (OSError, ValueError):
		pass
	return valori if "VmRSS" in valori else {}


class MemorieProces(object):
	"""Memory evolution at five minutes, without object lists, paths or application data."""
	def __init__(self, scrie):
		self.scrie = scrie
		self.prima = None
		self.ultima = None
		self.rss = None

	def pas(self, mostra):
		m = mostra.get("memorie_proces")
		acum = mostra.get("t")
		if not m or acum is None or "VmRSS" not in m:
			return
		if "rss_kb" in mostra:
			self.rss = acum, mostra["rss_kb"]
		if self.ultima is not None and 0 <= acum - self.ultima < 300:
			return
		if self.prima is None:
			self.prima = (acum, m["VmRSS"])
		self.ultima = acum
		campuri = ["%s=%d%s" % (k, m[k], "" if k == "Threads" else "kB") for k in
			("VmRSS", "VmHWM", "VmData", "VmSize", "VmSwap", "RssAnon", "RssFile", "RssShmem", "Threads") if k in m]
		rand = "memorie proces: %s; diferenta_RSS=%+dkB in %ds" % (
			", ".join(campuri), m["VmRSS"] - self.prima[1], max(0, int(acum - self.prima[0])))
		if "memorie" in mostra:
			rand += "; sistem: libera=%dkB" % mostra["memorie"][0]
		if mostra.get("ram_kb"):
			rand += "; RAM kB: " + ", ".join("%s=%d" % item for item in mostra["ram_kb"].items())
		if self.rss and self.rss[1] and 0 <= acum - self.rss[0] <= 2 * PAS_PROCESE_S:
			rand += "; top RSS kB (%ds ago): " % (acum - self.rss[0]) + ", ".join("%s=%d" % item for item in self.rss[1])
		self.scrie(rand)


def mostraSistem(proc=None, ceas=None, procese=True):
	"""A sample: {t, load (3 values), cpu (total, iowait in ticks), written (sectors), processes {pid: (name, ticks)}}.
	What cannot be read is missing from the dict (no exceptions). processes=False: no traversal of all processes (light
	sample, PRF0112C: "processes" key missing)."""
	proc = proc or _ROOT_PROC
	m = {"t": (ceas or monotonic)()}
	memorie_proces = mostraMemorieProces(proc)
	if memorie_proces:
		m["memorie_proces"] = memorie_proces
	cu_procese = procese
	try:
		m["load"] = [float(x) for x in _citeste(proc + "/loadavg").split()[:3]]
	except Exception:
		pass
	try:
		for rand in _citeste(proc + "/stat").splitlines():
			if rand.startswith("cpu "):
				v = [int(x) for x in rand.split()[1:]]
				total = sum(v[:8])
				iowait = v[4] if len(v) > 4 else 0
				m["cpu"] = (total, iowait)
				if len(v) >= 4:
					m["cpu_lucru"] = (total, total - v[3] - iowait)
				break
	except Exception:
		pass
	try:
		citit = scris = 0
		for rand in _citeste(proc + "/diskstats").splitlines():
			c = rand.split()
			# entire disks and their partitions would count twice: only those without a trailing digit (sda, mmcblk0) or
			# mmcblkN (without pN).
			if len(c) > 9 and (not c[2][-1:].isdigit() or (c[2].startswith("mmcblk") and "p" not in c[2][6:])):
				scris += int(c[9])
				citit += int(c[5])
		m["scris"] = scris
		m["citit"] = citit
	except Exception:
		pass
	# OPT1 (0.8.0, Eduard 28.11.2026 08:58): memory and swap, so the "busy" row also states if the receiver was out
	# of memory (until now, sent logs had no sign of memory: JRN1, O5). kB from /proc/meminfo.
	try:
		mem = {}
		for rand in _citeste(proc + "/meminfo").splitlines():
			cheie, _sep, rest = rand.partition(":")
			if cheie in ("MemTotal", "MemAvailable", "MemFree", "Buffers", "Cached", "SwapTotal", "SwapFree", "CmaTotal", "CmaFree", "Shmem", "AnonPages", "Slab"):
				mem[cheie] = int(rest.split()[0])
		if "MemTotal" in mem:
			# CMA and shared pages overlap other counters. Keep the kernel values separate.
			m["ram_kb"] = {k: mem[k] for k in ("CmaTotal", "CmaFree", "AnonPages", "Shmem", "Cached", "Slab", "SwapTotal", "SwapFree") if k in mem}
			liber = mem.get("MemAvailable")
			if liber is None:
				liber = mem.get("MemFree", 0) + mem.get("Buffers", 0) + mem.get("Cached", 0)
			m["memorie"] = (liber, mem["MemTotal"], mem.get("SwapTotal", 0), mem.get("SwapFree", 0))
	except Exception:
		pass
	if cu_procese:
		procese = {}
		# Field 24 of stat is already in this sweep. Never open cmdline or smaps.
		rss = []
		try:
			page_kb = os.sysconf("SC_PAGE_SIZE") // 1024
		except (AttributeError, OSError, ValueError):
			page_kb = 0
		# Only sample storage counters under load, on the existing full sweep.
		masoara_io = bool(m.get("load") and m["load"][0] >= 4)
		blocate, trafic, navigator = [], {}, []
		buget_io = 64
		try:
			for n in os.listdir(proc):
				if not n.isdigit():
					continue
				try:
					t = _citeste("%s/%s/stat" % (proc, n))
					nume = t[t.index("(") + 1:t.rindex(")")]
					c = t[t.rindex(")") + 2:].split()
					procese[int(n)] = (nume, int(c[11]) + int(c[12]))
					if page_kb > 0 and len(c) > 21 and c[21].isdigit() and int(c[21]) and re.fullmatch(r"[a-zA-Z0-9._+-]{1,16}", nume):
						rss.append((int(c[21]) * page_kb, nume))
					if c[0] == "D" and len(blocate) < 5:
						blocate.append(nume)
					if len(navigator) < 5 and nume.startswith(("hds-navigator", "WPEWeb", "WPENetwork", "WPEGPU")):
						navigator.append("%s(%s)" % (nume, n))
					if masoara_io and buget_io and int(c[20]) > 0:
						# Ignore kernel threads. Pair PID with start time across samples.
						buget_io -= 1
						io = dict(line.split(":", 1) for line in _citeste("%s/%s/io" % (proc, n)).splitlines() if ":" in line)
						trafic[(int(n), c[19])] = (int(io["read_bytes"]), int(io["write_bytes"]))
				except Exception:
					continue
			m["procese"] = procese
			m["rss_kb"] = [(name, kb) for kb, name in sorted(rss, reverse=True)[:6]]
			if navigator:
				m["navigator"] = navigator
			if blocate:
				m["blocate"] = blocate
			if trafic:
				m["trafic"] = trafic
		except Exception:
			pass
	# The CPU of the entire enigma2 does not state how much the interface thread worked.
	try:
		baza = "%s/self/task/%d" % (proc, os.getpid())
		campuri = _citeste(baza + "/stat").rsplit(")", 1)[1].split()
		m["principal"] = (campuri[0], int(campuri[11]) + int(campuri[12]))
		asteapta = _citeste(baza + "/wchan").strip()
		if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.]{0,63}|0", asteapta):
			m["principal_wchan"] = asteapta
	except Exception:
		pass
	return m


def textSistem(veche, noua):
	"""Text "system: load 1.20 0.80 0.50, iowait 35%, written 2.4 MB in 10 s, processes: opkg 80%, enigma2 20%" (differences
	between two samples); '' when there is nothing to say."""
	parti = []
	if noua.get("load"):
		parti.append("incarcarea %s" % " ".join("%.2f" % x for x in noua["load"]))
	dt = noua.get("t", 0) - veche.get("t", 0) if veche else 0
	if veche and dt > 0:
		if veche.get("cpu") and noua.get("cpu"):
			total = noua["cpu"][0] - veche["cpu"][0]
			if total > 0:
				parti.append("iowait %d%%" % int(round(100.0 * (noua["cpu"][1] - veche["cpu"][1]) / total)))
		if veche.get("cpu_lucru") and noua.get("cpu_lucru"):
			total = noua["cpu_lucru"][0] - veche["cpu_lucru"][0]
			lucru = noua["cpu_lucru"][1] - veche["cpu_lucru"][1]
			if total > 0 and 0 <= lucru <= total:
				parti.append("procesor folosit %d%%" % int(round(100.0 * lucru / total)))
		if "scris" in veche and "scris" in noua:
			parti.append("scris %.1f MB in %d s" % ((noua["scris"] - veche["scris"]) * 512 / 1048576.0, int(round(dt))))
		if "citit" in veche and noua.get("citit", 0) > veche["citit"]:
			parti.append("citit %.1f MB" % ((noua["citit"] - veche["citit"]) / 2048.0))
		anterior = veche.get("trafic", {})
		top = []
		for cheie, (r, w) in noua.get("trafic", {}).items():
			if cheie in anterior:
				r0, w0 = anterior[cheie]
				if r >= r0 and w >= w0 and (r > r0 or w > w0):
					top.append((r - r0 + w - w0, noua["procese"][cheie[0]][0], r - r0, w - w0))
		if top:
			parti.append("I/O citit/scris: " + ", ".join("%s %d/%d KiB" % (name, r // 1024, w // 1024)
				for _, name, r, w in sorted(top, reverse=True)[:3]))
	if noua.get("navigator"):
		parti.append("navigator: " + ", ".join(noua["navigator"]))
	if noua.get("blocate"):
		parti.append("D: " + ", ".join(noua["blocate"]))
	if noua.get("memorie"):
		# OPT1: free memory now and swap used (from the new sample; does not request an old sample).
		liber, total, swap_total, swap_liber = noua["memorie"]
		parti.append("memorie libera %d din %d MB" % (liber // 1024, total // 1024))
		if swap_total > 0:
			parti.append("swap folosit %d din %d MB" % ((swap_total - swap_liber) // 1024, swap_total // 1024))
		else:
			parti.append("fara swap")
	if veche and dt > 0:
		if "principal" in veche and "principal" in noua:
			diferenta = noua["principal"][1] - veche["principal"][1]
			if diferenta >= 0:
				try:
					tic_principal = float(os.sysconf("SC_CLK_TCK"))
				except Exception:
					tic_principal = 100.0
				parti.append("fir principal %s %.0f%% dintr-un nucleu, asteapta %s" % (
					noua["principal"][0], 100.0 * diferenta / tic_principal / dt,
					noua.get("principal_wchan", "necunoscut")))
		vp, np_ = veche.get("procese") or {}, noua.get("procese") or {}
		if np_:
			try:
				tic = float(os.sysconf("SC_CLK_TCK"))
			except Exception:
				tic = 100.0
			crestere = []
			for pid, (nume, t) in np_.items():
				if pid in vp and vp[pid][0] == nume:
					if t > vp[pid][1]:
						crestere.append((t - vp[pid][1], nume))
				elif t > 0:
					# started between the two samples (opkg, a script): all its CPU is from the window.
					crestere.append((t, nume))
			crestere.sort(reverse=True)
			if crestere:
				parti.append("procese: " + ", ".join("%s %d%%" % (n, int(round(100.0 * d / tic / dt))) for d, n in crestere[:3]))
	return ("sistem: " + ", ".join(parti)) if parti else ""


# OPK1 (25.11.2026, tamiciav7: keys respond after 2-3 s, sometimes 10-15 s): delayed key in the watchdog log.
# lib/driver/rcinput.cpp (masoaraTasta) already compares the time set by the kernel in each remote control event with the
# time at which enigma2 reads it and writes "[delay] ... delay=N ms" to hds-taste.log (from 300 ms). That log competes for
# the 3 daily slots of the tester package, so it doesn't reach us; the watchdog log always leaves. On the monitoring
# thread (nothing on the main thread), at PAS_TASTE_S, only what was added to hds-taste.log since the last look is read;
# a delay of at least PRAG_TASTA_MS gives one line in the watchdog log, at most one at PAUZA_TASTA_S (those
# between them are counted in the next line).
CALE_TASTE = "hds-taste.log"
PRAG_TASTA_MS = 1000
PAUZA_TASTA_S = 10
PAS_TASTE_S = 5
CITIRE_TASTE_MAX = 64 * 1024
_RAND_INTARZIERE = re.compile(r"^(\S+) \[AVERT\] \[intarziere\] cod=(\d+) val=(\d+) intarziere=(\d+) ms")


def _caleTaste():
	return os.path.join(os.environ.get("HDS_JURNAL_DIR") or "/home/root/logs", CALE_TASTE)


class TasteIntarziate(object):
	"""From FirOcupat.look (monitoring thread). step() -> line written now, or None."""

	def __init__(self, ceas=None, scrie=None, cale=None):
		self.ceas = ceas or monotonic
		self.scrie = scrie or jurnalPaznic
		self.cale = cale or _caleTaste()
		self.loc = None          # up to where it was read (None: nothing yet; first observation skips what was there before).
		self.ultimaPrivire = None
		self.ultimRand = None
		self.sarite = 0
		self.rest = ""

	def pas(self):
		acum = self.ceas()
		if self.ultimaPrivire is not None and acum - self.ultimaPrivire < PAS_TASTE_S:
			return None
		self.ultimaPrivire = acum
		try:
			marime = os.path.getsize(self.cale)
		except OSError:
			self.loc, self.rest = 0, ""
			return None
		if self.loc is None:
			self.loc = marime
			return None
		if marime < self.loc:      # the file rotated (.log.1) or was deleted: from the beginning of the new one.
			self.loc, self.rest = 0, ""
		if marime == self.loc:
			return None
		inceput = max(self.loc, marime - CITIRE_TASTE_MAX)
		with open(self.cale, "rb") as f:
			f.seek(inceput)
			date = f.read(marime - inceput)
		self.loc = inceput + len(date)
		text = self.rest + date.decode("utf-8", "replace")
		randuri = text.split("\n")
		self.rest = randuri.pop()[-1024:]
		gasite = []
		for r in randuri:
			m = _RAND_INTARZIERE.match(r)
			if m and int(m.group(4)) >= PRAG_TASTA_MS:
				gasite.append((int(m.group(4)), m.group(1), int(m.group(2)), int(m.group(3))))
		if not gasite:
			return None
		if self.ultimRand is not None and acum - self.ultimRand < PAUZA_TASTA_S:
			self.sarite += len(gasite)
			return None
		ms, ora, cod, val = max(gasite)
		sarite = self.sarite + len(gasite) - 1
		self.sarite = 0
		self.ultimRand = acum
		rand = "tasta intarziata: cod=%d val=%d citita de interfata la %.1f s dupa ora nucleului (%s; firul principal ocupat)" % (
			cod, val, ms / 1000.0, ora)
		if sarite:
			rand += "; inca %d intarziate peste %.0f s de la randul dinainte" % (sarite, PRAG_TASTA_MS / 1000.0)
		self.scrie(rand)
		return rand


class FirOcupat(object):
	"""Point 10. tick() on the main thread (eTimer to TIC_S); look() on the monitoring thread, at PAS_FIR_S. When the main
	thread is silent for over PRAG_FIR_OCUPAT_S, each look takes its place from the stack (locDinCadru); when the silence
	ends, a line: how long it lasted, at what time from boot, and the most frequently seen location. If no look caught Python
	code (the main thread holds the Python lock in C++, so the monitoring thread cannot run), the line says "in C++": then
	the watchdog stacks (hds-watchdog.py, over 120 s) also have the threads seen by the kernel. Nothing on screen."""

	def __init__(self, ceas=None, cadru=None, scrie=None, varsta=None, alteFire=None, mostra=None, taste=None,
			mostraUsoara=None):
		self.ceas = ceas or monotonic
		# OPK0: system samples (those from the last ~30 s) and load spike rows.
		self.mostra = mostra or (lambda: mostraSistem(ceas=self.ceas))
		# PRF0112C: sample without processes between two full samples (only when the sample is not provided from outside, as in tests).
		self.mostraUsoara = mostraUsoara or (None if mostra else (lambda: mostraSistem(ceas=self.ceas, procese=False)))
		self.ultimaIntreaga = None
		self.mostre = []
		self.ultimSalt = None
		self.randuriSalt = 0
		self.cadru = cadru or _cadrulFiruluiPrincipal
		self.scrie = scrie or jurnalPaznic
		self.memorieProces = MemorieProces(self.scrie)
		self.varsta = varsta or _secundeDeLaPornire
		# OPK1: delayed key (hds-taste.log, rcinput.cpp) in the watchdog log
		self.taste = taste or TasteIntarziate(ceas=self.ceas, scrie=self.scrie)
		self.alteFire = alteFire or _cadreleAltorFire
		self.ultimTic = None
		self.inceput = None     # ultimTic from before the current silence
		self.priviri = {}
		self.mijloace = {}      # (interior, input) -> {middle: looks}
		self.altele = {}        # “thread name location” -> observations (other Python threads that were working).
		self.lanturi = {}
		self.piese = {}         # theme piece under construction (piesaTemaDinCadru) -> views
		self.anuntat = False    # the "still busy" row of the current silence.
		self.randuri = 0
		self.asteptat = 0.0     # the largest watchdog delay during the current silence.
		self._intarziere = None  # how long the watchdog thread stayed before the following look (intarzierePaznic)
		self.pragVazut = False   # a look caught the current silence at PRAG_FIR_OCUPAT_S or more (the line, as before)

	def tic(self):
		self.ultimTic = self.ceas()

	def _loc(self):
		"""(location text, observations in it, total observations): the entry (who was called from the loop) seen most often,
		with the inner frame most often seen below it; C++ when no Python frame was caught."""
		if not self.priviri:
			return "in C++ (bucla enigma2 sau un apel in driver)", 0, 0
		total = sum(self.priviri.values())
		pe_intrare = {}
		for loc, n in self.priviri.items():
			cheie = loc[1] if loc is not None else None
			pe_intrare[cheie] = pe_intrare.get(cheie, 0) + n
		intrare, n = max(pe_intrare.items(), key=lambda x: x[1])
		if intrare is None:
			return "in C++ (bucla enigma2 sau un apel in driver)", n, total
		interior = max(((loc[0], m) for loc, m in self.priviri.items() if loc is not None and loc[1] == intrare),
			key=lambda x: x[1])[0]
		if interior == intrare:
			return interior, n, total
		mijloace = self.mijloace.get((interior, intrare)) or {}
		mijloc = max(mijloace.items(), key=lambda x: x[1])[0] if mijloace else None
		if mijloc:
			return "%s <- %s <- %s" % (interior, mijloc, intrare), n, total
		return "%s <- %s" % (interior, intrare), n, total

	def _lacat(self, durata, total):
		"""Rare observations show a delay, without proving which thread held the lock."""
		asteptate = max(1.0, (durata - _pragPriviri() + TIC_S) / float(PAS_FIR_S or 1))
		if total * 2 >= asteptate:
			return ""
		if not self.altele:
			# PRN0712A (REV-PRN0712A G5): the delay remains in the row even when no other thread is named (e.g., only hds-stive was working,
			# and it is no longer named).
			return "; esantionare intarziata (%d priviri in loc de ~%d)" % (total, int(asteptate))
		loc, n = max(self.altele.items(), key=lambda x: x[1])
		return "; esantionare intarziata (%d priviri in loc de ~%d), alt fir observat: %s (%d)" % (total, int(asteptate), loc, n)

	def _rand(self, durata, inca=False):
		loc, n, total = self._loc()
		varsta = None
		try:
			varsta = self.varsta()
		except Exception:
			pass
		la = (" la %d s dupa pornirea interfetei" % int(varsta)) if varsta is not None else ""
		priviri = (" (%d din %d priviri)" % (n, total)) if total else ""
		fel = "inca ocupat de" if inca else "ocupat"
		asteptat = ("; paznicul a intarziat %.1f s (GIL, planificare sau I/O)" % self.asteptat) if self.asteptat >= PRAG_ASTEPTARE_PAZNIC_S else ""
		sistem = self._sistem(self.inceput)
		sistem = ("; " + sistem) if sistem else ""
		lant = max(self.lanturi.items(), key=lambda x: x[1])[0] if self.lanturi else ''
		context = ('; apelanti: ' + lant) if lant.count(' <- ') >= 3 else ''
		piese = getattr(self, "piese", None) or {}
		piesa = ('; tema: ' + max(piese.items(), key=lambda x: x[1])[0]) if piese else ''
		return "firul principal %s %.1f s%s: %s%s%s%s%s%s%s" % (fel, durata, la, loc, priviri, self._lacat(durata, total), asteptat,
			sistem, context, piesa)

	def _sistem(self, deLa=None):
		"""OPK0: system state from the sample taken before deLa (start of silence) or from now ~10 s, until now"""
		try:
			acum = self.mostra()
			veche = None
			limita = deLa if deLa is not None else acum["t"] - FEREASTRA_SISTEM_S
			if self.mostraUsoara is not None:
				# PRF0112C: process percentages require a process sample.
				veche = self._intreagaLa(limita)
			else:
				for m in self.mostre:
					if m["t"] <= limita:
						veche = m
			if veche is None and self.mostre:
				veche = self.mostre[0]
			return textSistem(veche, acum)
		except Exception:
			return ""

	def esantion(self):
		"""OPK0: from look(), on the monitoring thread: a sample at PAS_SISTEM_S; a line when the load on 1 minute jumps by
		SALT_INCARCARE compared to the lowest of the samples from now 10-30 s (at most one at PAUZA_SALT_S). -> the line"""
		acum = self.ceas()
		if self.mostre and acum - self.mostre[-1]["t"] < PAS_SISTEM_S:
			return None
		m = self._mostraLaPas(acum)
		# sample with the lowest load among those from 10-30 s ago (1-minute load rises slowly: 3 processes taking
		# all CPU raise it by ~1 in 30 s).
		veche = None
		for x in self.mostre:
			if x["t"] <= m["t"] - FEREASTRA_SISTEM_S and x.get("load") and (veche is None or x["load"][0] < veche["load"][0]):
				veche = x
		self.mostre.append(m)
		self.mostre = [x for x in self.mostre if m["t"] - x["t"] <= 3 * FEREASTRA_SISTEM_S]
		self.memorieProces.pas(m)
		if veche is None or not veche.get("load") or not m.get("load"):
			return None
		if m["load"][0] - veche["load"][0] < SALT_INCARCARE:
			return None
		if self.randuriSalt >= RANDURI_SALT_MAX or (self.ultimSalt is not None and acum - self.ultimSalt < PAUZA_SALT_S):
			return None
		self.ultimSalt = acum
		self.randuriSalt += 1
		vecheText, nouaText = veche, m
		if self.mostraUsoara is not None and "procese" not in m:
			# PRF0112C: a full sample immediately for processes, compared to the full sample closest to the old one.
			nouaText = self.mostra()
			self.ultimaIntreaga = acum
			self.mostre[-1] = nouaText
			vecheText = self._intreagaLa(veche["t"]) or veche
		rand = "incarcarea a sarit de la %.2f la %.2f in %d s; %s" % (veche["load"][0], m["load"][0],
			int(round(m["t"] - veche["t"])), textSistem(vecheText, nouaText))
		self.scrie(rand)
		return rand

	def _mostraLaPas(self, acum):
		"""Sample from PAS_SISTEM_S: full (with processes) once at PAS_PROCESE_S, otherwise light (PRF0112C)."""
		if self.mostraUsoara is None or self.ultimaIntreaga is None or acum - self.ultimaIntreaga >= PAS_PROCESE_S:
			m = self.mostra()
			if self.mostraUsoara is not None and "procese" in m:
				self.ultimaIntreaga = acum
			return m
		return self.mostraUsoara()

	def _intreagaLa(self, t):
		"""The newest process sample from t or before (otherwise the oldest with processes), or None."""
		cu = [x for x in self.mostre if "procese" in x]
		inainte = [x for x in cu if x["t"] <= t]
		return inainte[-1] if inainte else (cu[0] if cu else None)

	def _scrie(self, rand):
		if self.randuri >= RANDURI_FIR_MAX:
			return None
		self.randuri += 1
		if self.randuri == RANDURI_FIR_MAX:
			rand += "; ultimul rand de acest fel pana la repornirea interfetei"
		self.scrie(rand)
		return rand

	def intarzierePaznic(self, secunde):
		"""From the watchdog loop, before the observation: how long its thread waited over the step to run again (Python lock)."""
		self._intarziere = secunde

	def privire(self):
		"""An observation. -> the row written now, or None."""
		intarziere, self._intarziere = self._intarziere, None
		try:
			self.esantion()
		except Exception:
			pass
		try:
			self.taste.pas()
		except Exception:
			pass
		tic = self.ultimTic
		if tic is None:
			return None
		acum = self.ceas()
		if acum - tic >= _pragPriviri():
			if self.inceput != tic:
				self.inceput, self.priviri, self.anuntat = tic, {}, False
				self.mijloace, self.altele = {}, {}
				self.lanturi = {}
				self.piese = {}
				self.asteptat = 0.0
				self.pragVazut = False
			if intarziere is not None and intarziere > self.asteptat:
				self.asteptat = float(intarziere)
			if acum - tic >= PRAG_FIR_OCUPAT_S:
				self.pragVazut = True
			try:
				cadru = self.cadru()
				loc = locDinCadru(cadru)
				mijloc = mijlocDinCadru(cadru) if loc is not None else None
				lant = lantDinCadru(cadru)
				if lant and (lant in self.lanturi or len(self.lanturi) < 16):
					self.lanturi[lant] = self.lanturi.get(lant, 0) + 1
				piesa = piesaTemaDinCadru(cadru)
				if piesa and (piesa in self.piese or len(self.piese) < 16):
					self.piese[piesa] = self.piese.get(piesa, 0) + 1
			except Exception:
				loc, mijloc = None, None
			self.priviri[loc] = self.priviri.get(loc, 0) + 1
			if mijloc:
				m = self.mijloace.setdefault(loc, {})
				m[mijloc] = m.get(mijloc, 0) + 1
			try:
				for nume, c in self.alteFire():
					a = locAltFir(c)
					if a:
						cheie = "%s %s" % (nume, a)
						self.altele[cheie] = self.altele.get(cheie, 0) + 1
			except Exception:
				pass
			if not self.anuntat and acum - tic >= INCA_OCUPAT_S:
				self.anuntat = True
				return self._scrie(self._rand(acum - tic, inca=True))
			return None
		if self.inceput is None:
			return None
		# silence ended: from the last tick before to the first after, without the clock step.
		durata = max(0.0, tic - self.inceput - TIC_S)
		rand = None
		# (no observation during silence, start set from outside: as before).
		if durata >= PRAG_FIR_OCUPAT_S - TIC_S and not self.anuntat and (self.pragVazut or not self.priviri):
			rand = self._scrie(self._rand(durata))
		self.inceput, self.priviri, self.anuntat = None, {}, False
		self.mijloace, self.altele = {}, {}
		self.lanturi = {}
		self.piese = {}
		self.asteptat = 0.0
		self.pragVazut = False
		return rand


def _pragPriviri():
	"""from how much silence observations begin (at most the row threshold)."""
	return min(PRAG_PRIVIRI_S, PRAG_FIR_OCUPAT_S)


# slow startup steps (before the first beat the watchdog thread does not run: enigma2 loop is not yet running).
_pasiPornire = []


def pasPornire(fel, nume, secunde):
	"""From PluginComponent (import, autostart) and mytest.py (sessionstart), at first boot: a step longer than
	PRAG_PAS_PORNIRE_S is remembered for the boot line (randPornire, at the first beat). Do not throw."""
	try:
		if secunde >= PRAG_PAS_PORNIRE_S and len(_pasiPornire) < 50:
			_pasiPornire.append((float(secunde), str(nume), str(fel)))
			_jurnal("pornirea: %s (%s) a tinut %.1f s" % (nume, fel, secunde))
	except Exception:
		pass


def randPornire(varsta, pasi=None):
	"""Startup row text, or None when startup was short and without slow steps."""
	pasi = sorted(_pasiPornire if pasi is None else pasi, reverse=True)
	if not pasi and (varsta is None or varsta < 60):
		return None
	cat = ("pana la prima bataie %d s" % int(varsta)) if varsta is not None else "durata necunoscuta"
	lenti = ", ".join("%s (%s) %.1f s" % (n, f, s) for s, n, f in pasi[:5]) or "niciun pas mai lung de %d s" % int(PRAG_PAS_PORNIRE_S)
	return "pornirea interfetei: %s; pasii cei mai lenti: %s" % (cat, lenti)


def cerereIesire(cod, ecrane):
	"""From mytest.py, when TryQuitMainloop opens: a row with the requested code and open screens (who requested
	the restart). Exit proceeds unchanged; if the user answers No, the watchdog "exited" row does not follow."""
	try:
		# same numbers as in tools/enigma2.sh.in and Screens/Standby.py (QUIT_*).
		feluri = {0: "repornirea interfetei", 1: "oprire", 2: "repornirea receptorului", 3: "repornirea interfetei",
			4: "actualizarea afisajului din fata", 5: "cadere"}
		jurnalPaznic("cerere de iesire: cod %s (%s), ecranele: %s" % (cod, feluri.get(cod, "alt cod"),
			" > ".join(ecrane) or "niciunul"))
		_cerere[0] = (cod, list(ecrane))
		if cod == 3:
			# The visible screen need not be the requester. Skip Session wrappers
			# and record only the call sites, never arguments or source lines.
			cadru = sys._getframe(1)
			while cadru and cadru.f_code.co_filename.endswith("mytest.py") and cadru.f_code.co_name in ("open", "openWithCallback"):
				cadru = cadru.f_back
			if cadru is not sys._getframe(1):
				lant = lantDinCadru(cadru, maxim=6)
				if lant:
					jurnalPaznic("apelanti repornire interfata (cod 3): " + lant)
	except Exception:
		pass


# 0.7.6 (WDG): last exit request (code, screens) seen by cerereIesire, for the exit flag
_cerere = [None]


def _curat(text, maxim=160):
	"""A single row, without '=' at the beginning and without control characters, at most max characters (for the exit sign)."""
	return " ".join(str(text).split())[:maxim]


def _codIesireCeruta():
	"""The starting exit code: of the TryQuitMainloop window still open (Screens/Standby.py: inTryQuitMainloop and
	quitMainloopCode), otherwise None (quitMainloop called directly by a plugin, SIGTERM from outside: code is unknown)."""
	try:
		from Screens import Standby
		if getattr(Standby, "inTryQuitMainloop", False):
			return int(Standby.quitMainloopCode)
		# 0.7.7 (UPD, dorinelu forum 795 #2668): without a question (no recording) TryQuitMainloop closes before showing,
		# so inTryQuitMainloop is not set; the code now keeps it close(True) (Standby.iesireCeruta). Without it, the
		# receiver reboot hanging at exit reached only the interface restart after the watchdog.
		cod = getattr(Standby, "iesireCeruta", None)
		if cod is not None:
			return int(cod)
	except Exception:
		pass
	return None


def _temaAcum():
	try:
		from Components.config import config
		return config.skin.primary_skin.value
	except Exception:
		return ""


def textSemnIesire(pid, ceas, cod, tema, ecrane):
	"""Text of the requested exit flag: key=value lines, read by hds-watchdog.py (citeste_semn_iesire)."""
	return "pid=%d\nceruta=%.3f\ncod=%s\ntema=%s\necrane=%s\n" % (pid, ceas, "-" if cod is None else int(cod),
		_curat(tema), _curat(" > ".join(ecrane or []), 240))


def iesireInceputa(cale=None, ceas=None, pid=None, cod="implicit", tema=None):
	"""From mytest.py, immediately after runReactor(): main loop stopped and exit begins (saves, module shutdown, then
	Python shutdown). The flag (pid, monotonic clock, requested code, theme, screens) tells hds-watchdog.py that from now on
	the process must exit; if it does not exit in IESIRE_CERUTA_S seconds, it stops it and writes to hds-caderi.log. Written
	to RAM, atomic. Do not throw."""
	try:
		cale = cale or CALE_IESIRE
		if cod == "implicit":
			cod = _codIesireCeruta()
		ecrane = []
		cerere = _cerere[0]
		if cerere is not None and cod is not None and cerere[0] == cod:
			ecrane = cerere[1]
		text = textSemnIesire(os.getpid() if pid is None else pid, monotonic() if ceas is None else ceas, cod,
			_temaAcum() if tema is None else tema, ecrane)
		nou = cale + ".nou"
		with open(nou, "w") as f:
			f.write(text)
		os.rename(nou, cale)
	except Exception as e:
		_jurnal("semnul iesirii: %r" % (e,))


# 0.7.7 (IES, support 695315): foreign threads holding the exit. After "reached rl -1" (C++ saves done: channel list,
# EPG) Py_Finalize calls threading._shutdown, which waits WITHOUT a timeout for all non-daemon threads. A plugin or foreign
# theme holding a non-daemon thread indefinitely (a web server, a poster download) kept the process alive after exit, and
# the WDG guard stopped it only after IESIRE_CERUTA_S (45 s) from hds-watchdog.py: an interface restart from the menu took
# ~1,5 minutes. pazaFirelorLaIesire (from mytest.py, after iesireInceputa) replaces only the step at the tail of
# threading._shutdown (threading._thread_shutdown, Python 3.13 and newer), after the threading._register_atexit functions:
# non-daemon threads are waited for at most ASTEPTARE_FIRE_S seconds (as long as opkg runs, until it finishes, like
# at the watchdog); image threads (names start with PREFIXE_FIRE_IMAGINE: things with an end, for example the channel
# editor writing the list) are waited for further, until MARJA_PAZA_S before the guard, as before IES; the remaining ones are written (name, plugin, location) to the watchdog log and hds-caderi.log (the
# same line only once until receiver reboot) and are no longer waited for. Py_Finalize then treats them like daemon threads
# (they remain stopped when requesting the Python lock), and the rest of the exit proceeds as before: atexit functions
# (and flushing the interface log), stdout flushing, exit code set by enigma2. Nothing saved is lost: saves were done
# before, in mytest.py and in C++. The executor join guard also covers _python_exit from
# exit functions, which run before _thread_shutdown, and (AVH0112A) old copies of concurrent.futures from plugins, whose
# _python_exit from atexit calls join with a huge timeout. Other blocks in Py_Finalize remain at the 45 s guard.
ASTEPTARE_FIRE_S = 5.0          # how much longer the exit waits for non-daemon threads after saves.
PAZA_IESIRE_S = 45              # IESIRE_CERUTA_S from hds-watchdog.py, calculated from iesireInceputa
MARJA_PAZA_S = 5                # waiting ends this many seconds before the guard.
PAS_FIRE_S = 0.25               # how often it checks for expected threads
PREFIXE_FIRE_IMAGINE = ("Hds", "hds-")   # names of image threads (foreign threads are not used)
CALE_CADERI = "/home/root/logs/hds-caderi.log"
CALE_FIRE_IESIRE = "/tmp/hds-fire-iesire.semn"   # last line threads from hds-caderi.log (RAM: until reboot)
MAX_RAND_FIRE = 600
_pazaFire = [None]              # (installation's monotonous clock, threading._thread_shutdown from before)
_pazaPoolLa = [None]


def pazaAsteptariiPool():
	"""Keep executor exit functions, but bound their join without timeout."""
	vechi = threading.Thread.join
	if getattr(vechi, "_hds_pool_iesire", False):
		return

	def join(fir, timeout=None):
		# Only the exiting thread and only the executor hook. Save joins and all worker threads have the usual
		# contract. AVH0112A (AS348 support, packages 12023, 12170, 14995: Vu+ Zero 4K and DM920, 0.8.0): the old
		# concurrent.futures copy from the E2m3u2bouquet plugin (modules/futures/thread.py, _python_exit from atexit)
		# held the exit for over 45 s with up to 50 threads occupied with downloads; old copies call
		# t.join(sys.maxint), i.e., a huge timeout (on 32-bit ARM sys.maxsize = 2^31-1 s). A timeout exceeding the exit
		# budget is bounded like the join without timeout; a short one remains the caller's.
		if _pazaFire[0] is None or threading.get_ident() != threading.main_thread().ident:
			return vechi(fir, timeout)
		try:
			cadru = sys._getframe(1)
			pool = cadru.f_globals.get("_threads_queues")
			est = (cadru.f_code.co_name == "_python_exit" and cadru.f_globals.get("_shutdown") is True and
				pool is not None and fir in pool)
		except Exception:
			est = False
		if not est:
			return vechi(fir, timeout)
		acum = monotonic()
		if _pazaPoolLa[0] is None:
			_pazaPoolLa[0] = acum
		limita = _pazaFire[0][0] + PAZA_IESIRE_S - MARJA_PAZA_S
		if not alImaginii(fir):
			limita = min(limita, _pazaPoolLa[0] + ASTEPTARE_FIRE_S)
		try:
			scurt = timeout is not None and float(timeout) <= limita - acum
		except (TypeError, ValueError):
			scurt = True
		if scurt:
			return vechi(fir, timeout)
		ramase = asteaptaFirele([fir], max(0.0, limita - acum), _opkgOcupat)
		if ramase:
			try:
				cheie, text = textFireRamase(ramase)
				jurnalPaznic(text)
				scrieRandCaderi(text, cheie)
			except Exception:
				pass
		return None
	join._hds_pool_iesire = True
	threading.Thread.join = join


def fireleCareTinIesirea(fire=None, eu=None):
	"""Threads that threading._shutdown would wait for: non-daemon, alive, other than the exiting and main thread."""
	if fire is None:
		fire = threading.enumerate()
	if eu is None:
		eu = threading.current_thread()
	principal = threading.main_thread()
	rez = []
	for t in fire:
		try:
			if t is not eu and t is not principal and not t.daemon and t.is_alive():
				rez.append(t)
		except Exception:
			pass
	return rez


def alImaginii(fir):
	"""True for an image thread (by name, PREFIXE_FIRE_IMAGINE)."""
	return str(getattr(fir, "name", "") or "").startswith(PREFIXE_FIRE_IMAGINE)


def asteaptaFirele(fire, termen_s, ocupat=None, ceas=None, pas=PAS_FIRE_S):
	"""Wait for threads at most termen_s seconds; after the timeout, continue only as long as occupied() is true (opkg is running:
	an exit now would stop it halfway). -> threads still alive."""
	ceas = ceas or monotonic
	sfarsit = ceas() + max(0.0, termen_s)
	while True:
		vii = [t for t in fire if t.is_alive()]
		if not vii:
			return []
		ramas = sfarsit - ceas()
		if ramas <= 0:
			try:
				mai_asteapta = bool(ocupat is not None and ocupat())
			except Exception:
				mai_asteapta = False
			if not mai_asteapta:
				return vii
			ramas = pas
		try:
			vii[0].join(min(pas, ramas))
		except Exception:
			return [t for t in fire if t.is_alive()]


def _opkgOcupat():
	"""True while opkg is running (Components/HdsActualizari.instalare_in_curs)."""
	try:
		from Components.HdsActualizari import instalare_in_curs
		return bool(instalare_in_curs())
	except Exception:
		return False


def descriereFir(fir, cadru=None, pluginDinCale=None):
	"""A thread left briefly: the name (without access module names, as in the stack file), the external plugin in its stack,
	where it is now, and the first frame outside the Python library (whose code it is)."""
	text = _textFir(getattr(fir, "name", "?")) or "?"
	if cadru is None:
		return text
	try:
		plugin = pluginExternInStiva(cadru, pluginDinCale)
	except Exception:
		plugin = None
	if plugin:
		text += " [%s]" % _textFir(plugin)
	sus = "%s:%d %s" % (_scurt(cadru.f_code.co_filename), cadru.f_lineno or 0, cadru.f_code.co_name)
	text += " la %s" % sus
	c, adancime = cadru, 200
	while c is not None and adancime > 0:
		scurt = _scurt(c.f_code.co_filename)
		if not _bibliotecaPython(scurt):
			loc = "%s:%d %s" % (scurt, c.f_lineno or 0, c.f_code.co_name)
			if loc != sus:
				text += " din %s" % loc
			break
		c = c.f_back
		adancime -= 1
	return text


def textFireRamase(fire, cadre=None, pluginDinCale=None):
	"""(key, text) for remaining threads: key = their descriptions (same threads, same line), text = the line from
	logs, at most MAX_RAND_FIRE characters."""
	if cadre is None:
		try:
			cadre = sys._current_frames()
		except Exception:
			cadre = {}
	cheie = ", ".join(descriereFir(t, cadre.get(t.ident), pluginDinCale) for t in fire)
	text = "enigma2 pid=%d: iesirea nu mai asteapta firele non-daemon ramase dupa salvari (%d): %s" % (
		os.getpid(), len(fire), cheie)
	return cheie, text[:MAX_RAND_FIRE]


def scrieRandCaderi(text, cheie, cale=None, cale_semn=None):
	"""Line in hds-caderi.log ("YYYY-MM-DD HH:MM:SS text", like hds-watchdog.py and enigma2.sh), with fsync;
	same line (same key) only once until receiver reboot, so a frequent interface restart doesn't push real
	crashes out of the log. -> True if written. Do not raise."""
	cale = cale or os.environ.get("HDS_CADERI_JURNAL") or CALE_CADERI
	cale_semn = cale_semn or CALE_FIRE_IESIRE
	try:
		with open(cale_semn, encoding="utf-8", errors="replace") as f:
			if f.read() == cheie:
				return False
	except (OSError, IOError):
		pass
	try:
		dosar = os.path.dirname(cale)
		if dosar and not os.path.isdir(dosar):
			os.makedirs(dosar)
		with open(cale, "a", encoding="utf-8") as f:
			f.write("%s %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), text))
			f.flush()
			os.fsync(f.fileno())
	except (OSError, IOError):
		return False
	try:
		with open(cale_semn, "w", encoding="utf-8") as f:
			f.write(cheie)
	except (OSError, IOError):
		pass
	return True


def _asteaptaFireleLaIesire():
	"""threading._thread_shutdown as enigma2 exits (called by threading._shutdown from Py_Finalize): non-daemon threads
	waited for with timeout (image ones until near watchdog); remaining ones written and left.
	The decision does not depend on log writing."""
	# 0.7.8 (SSO): here the C++ saves finished (~eMain: channel list, guide); the exit line measures them
	_pasiIesire["fire"] = monotonic()
	if _pazaFire[0] is None:
		return None
	inceput, vechi = _pazaFire[0]
	try:
		pana_la_paza = PAZA_IESIRE_S - MARJA_PAZA_S - (monotonic() - inceput)
		fire = fireleCareTinIesirea()
		buget = ASTEPTARE_FIRE_S
		if _pazaPoolLa[0] is not None:
			buget = max(0.0, buget - (monotonic() - _pazaPoolLa[0]))
		ramase = asteaptaFirele(fire, max(0.0, min(buget, pana_la_paza)), _opkgOcupat) if fire else []
		ale_imaginii = [t for t in ramase if alImaginii(t)]
		if ale_imaginii:
			pana_la_paza = PAZA_IESIRE_S - MARJA_PAZA_S - (monotonic() - inceput)
			ramase = [t for t in ramase if not alImaginii(t)] + asteaptaFirele(ale_imaginii, max(0.0, pana_la_paza),
				_opkgOcupat)
	except Exception as e:
		_jurnal("firele la iesire: %r" % (e,))
		ramase = []
	# The installation may have a native child without an enumerable Python thread. Exit does not cut its writes.
	while _opkgOcupat():
		time.sleep(PAS_FIRE_S)
	if not ramase:
		# _thread.start_joinable_thread can create threads that do not appear in threading.enumerate(). After
		# the timeout wait, we do not return to _thread_shutdown, which would wait for them without timeout.
		return None
	try:
		cheie, text = textFireRamase(ramase)
		jurnalPaznic(text)
		scrieRandCaderi(text, cheie)
	except Exception as e:
		try:
			_jurnal("firele la iesire, jurnalul: %r" % (e,))
		except Exception:
			pass
	return None
_asteaptaFireleLaIesire._hds_iesire = True


def pazaFirelorLaIesire(modul=None, ceas=None):
	"""From mytest.py, after iesireInceputa: puts _waitThreadsAtExit in place of threading._thread_shutdown, for
	Py_Finalize. -> False when Python does not have that step (before 3.13): exit waits for threads as before. Do not throw."""
	modul = threading if modul is None else modul
	try:
		vechi = getattr(modul, "_thread_shutdown", None)
		if not callable(vechi):
			_jurnal("firele la iesire: fara threading._thread_shutdown (Python %s), le asteapta ca inainte"
				% sys.version.split()[0])
			return False
		if getattr(vechi, "_hds_iesire", False) is True:
			return True
		_pazaFire[0] = (monotonic() if ceas is None else ceas, vechi)
		modul._thread_shutdown = _asteaptaFireleLaIesire
		_pazaPoolLa[0] = None
		pazaAsteptariiPool()
		return True
	except Exception as e:
		_jurnal("firele la iesire: %r" % (e,))
		return False



# 0.7.8 (SSO, e-mails 6529 and 6531, Vu+ Solo SE): HOW LONG THE INTERFACE EXIT TAKES AND WHAT HOLDS IT. The user sees
# a black screen (or exit text) while the interface exits, but the logs didn't say which step holds: the "exited" line
# from hds-watchdog.py is written at the watchdog check (from 15 to 15 s), not at exit, from where 7-15 s was read
# instead of 3-9 s. Now each step has its own clock (time.monotonic), and at atexit (after C++ saves and after the
# IES thread guard) a line goes to the watchdog log (so into the beta tester
#   package) and hds-interfata.log: interface exit until Python cleanup: 1.6 s (code 3); slowest steps: C++ saves
# (...) 1.0 s, ... AFTER atexit there is still Python cleanup from Py_Finalize and kernel exit, which the line does
# not see: measured on two test ARM receivers, 0.7.7, most of the exit (3,0-3,5 s from 4,5-5,2 s), almost all
# in full GC passes over the entire heap. Therefore:
# - at atexit, the request time and atexit time (on /proc/uptime) are written to the exit flag (CALE_IESIRE), and enigma2.sh
#   writes the exact process end time (end= in /tmp/hds-enigma2.iesire); at the next boot the "previous
#   exit" line tells the true duration, from request until the process disappears, and how long the part after atexit took;
# - CURATENIE_RAPIDA: at atexit, after everything is saved (settings, lists, guide, CEC, logs), gc.freeze() moves
#   all objects to the permanent generation, so GC passes from Py_Finalize no longer traverse them. Remaining as
#   before: atexit functions registered before (log flushing, logging, weakref.finalize), stdout flushing, exit code
#   set by enigma2, flushing modules still used by others (their objects without cycles are destroyed by counting).
#   WHAT IS LOST (Python does not guarantee finalizers at exit anyway; test test_sso_pasi_iesire_078): objects caught in
#   cycles that are garbage at exit are no longer destroyed (both those left from before, and those that become
#   garbage at module flushing) nor those held only by a module dictionary that no one uses anymore (the
#   dictionary is in a cycle with its functions), for example globals from mytest.py. Memory
#   and open files are released by the kernel. Possible consequences: a file left open by a plugin does not flush
#   its buffer, and a child process started by a plugin through a eConsoleAppContainer held like that is no
#   longer stopped at interface restart (at shutdown and receiver reboot the system stops it; on test receivers enigma2
#   had no children when it was quiet). C++ objects linked to Python are destroyed less often after "reached rl -1",
#   so the 139 crashes at exit seen on the test receiver have fewer opportunities (DEDUCED).
# Steps: from user request (Screens/Standby.py, TryQuitMainloop.close: iesireCerutaLa) until quitMainloop
# (iesireQuitLa) = "text and CEC" (text on screen, CEC and HDMI messages at shutdown); until return from runReactor =
# "loop"; then each step from mytest.py (pasIesire after it: time from the previous mark); from the last Python step
# until thread watch in Py_Finalize = "C++ saves (channel list, guide)" (~eMain: lamedb, epg.dat, C++ levels); from there
# until atexit = "remaining threads" (EXIT thread watch; without it, old Python, the two in one step). An exit not
# coming from TryQuitMainloop (quitMainloop called by a plugin, SIGTERM) is measured from the end of the loop. Only clocks
# and one written line: what is saved and the order of steps does not change.
PRAG_PAS_IESIRE_S = 0.2         # shorter steps are not named in the line (only included in total)
CURATENIE_RAPIDA = True         # gc.freeze() at atexit, after saves (see above)
CALE_IESIRE_SH = "/tmp/hds-enigma2.iesire"   # mark written by enigma2.sh after exit (code, uptime, parent, end)
PASI_IESIRE_IN_RAND = 6         # how many slow steps are called
CEREREA_VECHE_S = 120           # a request time older than that is not of this exit
_pasiIesire = {"inceput": None, "ultim": None, "pasi": [], "cod": None, "fire": None, "inregistrat": False}


def _oraStandby(nume):
	"""Time (monotonic) set by Screens/Standby.py at exit request (iesireCerutaLa, iesireQuitLa), or None."""
	try:
		from Screens import Standby
		v = getattr(Standby, nume, None)
		return None if v is None else float(v)
	except Exception:
		return None


def incepePasiiIesirii(cod="implicit", ceas=None, cerere="implicit", quit_la="implicit", inregistreaza=True):
	"""From mytest.py, immediately after iesireInceputa (loop stopped): first steps from Standby.py times and the line at the
	end (atexit). Do not throw: exit does not depend on it."""
	try:
		if cod == "implicit":
			cod = _codIesireCeruta()
		acum = monotonic() if ceas is None else ceas
		cerere = _oraStandby("iesireCerutaLa") if cerere == "implicit" else cerere
		quit_la = _oraStandby("iesireQuitLa") if quit_la == "implicit" else quit_la
		if cerere is not None and not 0 <= acum - cerere <= CEREREA_VECHE_S:
			cerere = None
		pasi = []
		if cerere is not None:
			if quit_la is not None and cerere <= quit_la <= acum:
				pasi.append(("textul si CEC", quit_la - cerere))
				pasi.append(("bucla", acum - quit_la))
			else:
				pasi.append(("bucla", acum - cerere))
		_pasiIesire.update(inceput=acum if cerere is None else cerere, ultim=acum, pasi=pasi, cod=cod, fire=None)
		if inregistreaza and not _pasiIesire["inregistrat"]:
			import atexit
			atexit.register(laSfarsitulIesirii)
			_pasiIesire["inregistrat"] = True
	except Exception as e:
		_jurnal("pasii iesirii: %r" % (e,))


def pasIesire(nume, ceas=None):
	"""From mytest.py, after each exit step: time from previous mark, by step name. Do not raise."""
	try:
		if _pasiIesire["ultim"] is None:
			return
		acum = monotonic() if ceas is None else ceas
		_pasiIesire["pasi"].append((str(nume), max(0.0, acum - _pasiIesire["ultim"])))
		_pasiIesire["ultim"] = acum
	except Exception:
		pass


def randIesire(total, pasi, cod=None, prag=PRAG_PAS_IESIRE_S, cati=PASI_IESIRE_IN_RAND):
	"""Exit line text: total until atexit, code, and longest steps over threshold (longest first)."""
	lungi = sorted([(s, n) for n, s in pasi if s >= prag], key=lambda x: -x[0])[:cati]
	text = "iesirea interfetei pana la curatenia Python: %.1f s" % max(0.0, total)
	if cod is not None:
		text += " (cod %s)" % cod
	if lungi:
		return text + "; pasii cei mai lenti: " + ", ".join("%s %.1f s" % (n, s) for s, n in lungi)
	return text + "; niciun pas peste %.1f s" % prag


def pasiiIesirii(ceas=None):
	"""(total, steps) so far, with C++ steps and threads counted from the thread watch time; None before start."""
	if _pasiIesire["inceput"] is None or _pasiIesire["ultim"] is None:
		return None
	acum = monotonic() if ceas is None else ceas
	ultim, fire = _pasiIesire["ultim"], _pasiIesire["fire"]
	pasi = list(_pasiIesire["pasi"])
	if fire is not None and ultim <= fire <= acum:
		pasi.append(("salvarile C++ (lista de canale, ghidul)", fire - ultim))
		pasi.append(("firele ramase", acum - fire))
	else:
		pasi.append(("salvarile C++ si firele", max(0.0, acum - ultim)))
	return acum - _pasiIesire["inceput"], pasi


def _uptime():
	"""/proc/uptime as float (same clock as enigma2.sh), or None."""
	try:
		with open("/proc/uptime") as f:
			return float(f.read().split()[0])
	except (OSError, IOError, ValueError, IndexError):
		return None


def _citesteSemn(cale):
	"""Key=value lines of a small mark in RAM, as dict (empty if missing)."""
	d = {}
	try:
		with open(cale, encoding="utf-8", errors="replace") as f:
			text = f.read(4096)
	except (OSError, IOError):
		return d
	for rand in text.splitlines():
		cheie, semn, valoare = rand.partition("=")
		if semn:
			d[cheie.strip()] = valoare.strip()
	return d


def scrieOreleIesirii(inceput, ceas=None, cale=None, up=None, parinte=None):
	"""At atexit: request time and atexit time (on /proc/uptime) added to the exit flag, atomic, for the line at
	the next boot. New keys (cerere_up, atexit_up, parent) do not change what hds-watchdog.py and enigma2.sh read."""
	cale = cale or CALE_IESIRE
	acum = monotonic() if ceas is None else ceas
	up = _uptime() if up is None else up
	if up is None or inceput is None:
		return False
	try:
		with open(cale, encoding="utf-8", errors="replace") as f:
			text = f.read(4096)
	except (OSError, IOError):
		text = ""
	randuri = [r for r in text.splitlines() if r.partition("=")[0] not in ("cerere_up", "atexit_up", "parinte")]
	randuri += ["cerere_up=%.2f" % (up - max(0.0, acum - inceput)), "atexit_up=%.2f" % up,
		"parinte=%d" % (os.getppid() if parinte is None else parinte)]
	try:
		nou = cale + ".nou"
		with open(nou, "w") as f:
			f.write("\n".join(randuri) + "\n")
		os.replace(nou, cale)
		return True
	except (OSError, IOError):
		return False


def curatenieRapida(modul_gc=None):
	"""At atexit, after saves: gc.freeze() (see CURATENIE_RAPIDA). -> True if done."""
	if not CURATENIE_RAPIDA:
		return False
	try:
		g = modul_gc
		if g is None:
			import gc as g
		congeleaza = getattr(g, "freeze", None)
		if congeleaza is None:
			return False
		congeleaza()
		return True
	except Exception:
		return False


def laSfarsitulIesirii(ceas=None, scrie=None, modul_gc=None):
	"""atexit (runs first among atexit functions, being registered last): exit line until Python
	cleanup, times in exit mark, then fast cleanup. Only once. -> text or None. Do not raise."""
	try:
		rez = pasiiIesirii(ceas)
		if rez is None:
			return None
		inceput = _pasiIesire["inceput"]
		_pasiIesire["inceput"] = None
		text = randIesire(rez[0], rez[1], _pasiIesire["cod"])
		(scrie or jurnalPaznic)(text)
		scrieOreleIesirii(inceput, ceas)
		curatenieRapida(modul_gc)
		return text
	except Exception as e:
		try:
			_jurnal("randul iesirii: %r" % (e,))
		except Exception:
			pass
		return None


def randIesireDeDinainte(semn=None, semn_sh=None):
	"""At boot (starts, before deleting the mark): true duration of the previous process's exit, from times
	written at atexit and end written by enigma2.sh (same parent). -> text or None."""
	d = _citesteSemn(CALE_IESIRE) if semn is None else semn
	sh = _citesteSemn(os.environ.get("HDS_IESIRE", CALE_IESIRE_SH)) if semn_sh is None else semn_sh
	try:
		if not d.get("parinte") or d.get("parinte") != sh.get("parinte"):
			return None
		cerere, atexit_up, sfarsit = float(d["cerere_up"]), float(d["atexit_up"]), float(sh["sfarsit"])
	except (KeyError, ValueError):
		return None
	if not cerere <= atexit_up <= sfarsit or sfarsit - cerere > 600:
		return None
	return ("iesirea de dinainte (pid %s, cod %s): %.1f s de la cerere pana la sfarsitul procesului, din care %.1f s "
		"dupa atexit (curatenia Python si iesirea din nucleu)" % (d.get("pid", "?"), sh.get("cod", d.get("cod", "?")),
		sfarsit - cerere, sfarsit - atexit_up))


_unic = [None]


def _salveazaSetarile():
	"""Point 8, with configfile from enigma2. Without Components.config or without the function (other modules' tests on
	PC): nothing, no line in log."""
	try:
		from Components.config import configfile
	except ImportError:
		return
	scrie = getattr(configfile, "saveInBackground", None)
	if scrie is not None:
		scrie(pastreazaCanal=True)


def bataie():
	if _unic[0] is None:
		_unic[0] = Bataie(fundal=True)
	return _unic[0]


def porneste():
	"""From mytest.py, after session start: settings and heartbeat."""
	global _pornireDurata
	_pornireDurata = _secundeDeLaPornire() or 0.0
	# 0.7.8 (SSO): before, how long the previous process's exit actually took ("previous exit" line)
	try:
		rand = randIesireDeDinainte()
		if rand:
			jurnalPaznic(rand)
	except Exception as e:
		_jurnal("iesirea de dinainte: %r" % (e,))
	# 0.7.6 (WDG): exit mark left from the previous process no longer matters (hds-watchdog.py also asks for its pid)
	try:
		os.remove(CALE_IESIRE)
	except OSError:
		pass
	initConfig()
	# point 9c: after a restart caused by a plugin that held the interface, the message (once) and report queue
	pluginTinutDeDinainte()
	bataie().porneste()
	_jurnal("bataia pornita (%s, la %d s)" % (bataie().cale, BATAIE_S))
	# point 10: how long the boot and its slow steps (plugins) took, a line in the watchdog log
	try:
		rand = randPornire(_secundeDeLaPornire())
		if rand:
			jurnalPaznic(rand)
	except Exception as e:
		_jurnal("randul pornirii: %r" % (e,))
	# nightly restart setting and, after a nightly restart, entering standby
	try:
		from Components import HdsMemorieDriver
		HdsMemorieDriver.porneste()
	except Exception as e:
		_jurnal("memoria decodorului: %r" % (e,))


def opreste():
	"""From mytest.py, at enigma2 exit: heartbeat stops and its file is deleted (next process writes another)."""
	if _unic[0] is not None:
		_unic[0].opreste()


def ocupat(cheie, motiv, durata_s):
	"""For scanning, track reading, and other long things: never raise."""
	try:
		bataie().incepe(cheie, motiv, durata_s)
	except Exception as e:
		_jurnal("ocupat(%s): %r" % (cheie, e))


def liber(cheie):
	try:
		bataie().termina(cheie)
	except Exception as e:
		_jurnal("liber(%s): %r" % (cheie, e))


# ---------------------------------------------------------------- state, for screen and web

def citesteCheiValori(cale, maxim=4096):
	try:
		with open(cale, "r") as f:
			text = f.read(maxim)
	except (OSError, IOError):
		return None
	d = {}
	for rand in text.splitlines():
		cheie, semn, valoare = rand.partition("=")
		if semn:
			d[cheie.strip()] = valoare.strip()
	return d


def _intreg(valoare, implicit=0):
	try:
		return int(float(valoare))
	except (TypeError, ValueError):
		return implicit


def _procesExista(pid):
	return pid > 0 and os.path.exists("/proc/%d" % pid)


def textMotiv(motiv):
	if motiv.startswith(MOTIV_PLUGINURI + ":"):
		return _("încărcarea pluginului %s") % motiv.split(":", 1)[1]
	if motiv.startswith(MOTIV_PLUGIN_EXTERN + ":"):
		return _("pluginul extern %s") % motiv.split(":", 1)[1]
	return {
		MOTIV_SCANARE: _("scanarea canalelor"),
		MOTIV_PISTE: _("citirea pistelor canalelor"),
		MOTIV_MOTOR: _("rotirea antenei"),
		MOTIV_OARBA: _("căutarea oarbă pe satelit"),
		MOTIV_PLUGINURI: _("citirea listei de pluginuri"),
		MOTIV_ACTUALIZARE: _("instalarea actualizării software"),
	}.get(motiv, motiv)


def textMotive(motive):
	return ", ".join(textMotiv(m) for m in motive if m)


def stare(cale_stare=None, acum=None, pid_paznic_viu=None):
	"""Status for screen and web: simple dictionary, with text ready to show. Do not raise."""
	cale_stare = cale_stare or CALE_STARE
	acum = monotonic() if acum is None else acum
	viu = pid_paznic_viu or _procesExista
	d = citesteCheiValori(cale_stare)
	rez = {
		"ruleaza": False,
		"stare": "necunoscut",
		"text": "",
		"detaliu": "",
		"placa": False,
		"placa_secunde": 0,
		"ocupat": [],
		"ocupat_text": "",
		"ocupat_ramas_s": 0,
		"bataie_varsta_s": -1,
		"reporniri": 0,
		"ultima_actiune": "",
		"ultima_actiune_ora": 0,
		"verificat_acum_s": -1,
		"memorie_es": "",
		"memorie_es_cheie": "",
		"avertisment": "",
		"memorie_driver": {},
		"plugin_tinut": "",
	}
	# point 9c: last freeze from an external plugin (mark in RAM), as info line
	try:
		rez["plugin_tinut"] = textPluginTinut(citesteCheiValori(CALE_PLUGIN_TINUT))
	except Exception:
		pass
	# decoder memory (vmalloc) is measured here, on the receiver: does not depend on watchdog; info only
	try:
		from Components import HdsMemorieDriver
		rez["memorie_driver"] = HdsMemorieDriver.stare()
	except Exception:
		pass
	try:
		b = bataie()
		motive, pana = b.semn()
		rez["ocupat"] = motive
		rez["ocupat_text"] = textMotive(motive)
		rez["ocupat_ramas_s"] = int(max(0, pana - b.ceas())) if pana else 0
	except Exception:
		pass
	if not d:
		rez["text"] = _("Paznicul nu rulează sau nu a scris încă nicio stare (imagine fără el, sau pornirea abia a început).")
		return rez
	pid = _intreg(d.get("pid"))
	verificat = d.get("verificat")
	try:
		vechime = acum - float(verificat)
	except (TypeError, ValueError):
		vechime = -1
	rez["verificat_acum_s"] = int(vechime) if vechime >= 0 else -1
	rez["ruleaza"] = bool(viu(pid)) and 0 <= vechime <= 90
	rez["stare"] = d.get("stare", "necunoscut")
	rez["detaliu"] = d.get("detaliu", "")
	rez["placa"] = d.get("placa") == "1"
	rez["placa_secunde"] = _intreg(d.get("placa_secunde"))
	rez["bataie_varsta_s"] = _intreg(d.get("bataie_varsta"), -1)
	rez["reporniri"] = _intreg(d.get("reporniri"))
	rez["ultima_actiune"] = d.get("ultima_actiune", "")
	rez["ultima_actiune_ora"] = _intreg(d.get("ultima_actiune_ora"))
	if not rez["ocupat"] and d.get("ocupat"):
		rez["ocupat"] = [m for m in d.get("ocupat", "").split(",") if m]
		rez["ocupat_text"] = textMotive(rez["ocupat"])
		rez["ocupat_ramas_s"] = _intreg(d.get("ocupat_ramas"))
	rez["memorie_es"] = d.get("memorie_es", "")
	rez["memorie_es_cheie"] = d.get("memorie_es_cheie", "")
	# only from a live watchdog: an old status (watchdog stopped) says nothing about the current receiver
	if rez["ruleaza"] and rez["memorie_es"] == MEMORIE_ES_LIPSA:
		rez["avertisment"] = textMemorieEs()
	rez["text"] = textStare(rez)
	return rez


def stareServicii(cale_stare=None, acum=None, pid_paznic_viu=None):
	"""System services (D-Bus, avahi, hdsatelit.local name), from watchdog status (level 6 in
	hds-watchdog.py): {'running', 'services' (ok, restarted, failure or ''), 'detail', 'time' (last boot done by
	watchdog, wall clock, 0 = none), 'restarts', 'text'}. Do not raise."""
	rez = {"ruleaza": False, "servicii": "", "detaliu": "", "ora": 0, "reporniri": 0, "text": ""}
	try:
		d = citesteCheiValori(cale_stare or CALE_STARE) or {}
		if d:
			acum = monotonic() if acum is None else acum
			try:
				vechime = acum - float(d.get("verificat"))
			except (TypeError, ValueError):
				vechime = -1
			rez["ruleaza"] = bool((pid_paznic_viu or _procesExista)(_intreg(d.get("pid")))) and 0 <= vechime <= 90
			rez["servicii"] = d.get("servicii", "")
			rez["detaliu"] = d.get("servicii_detaliu", "")
			rez["ora"] = _intreg(d.get("servicii_ora"))
			rez["reporniri"] = _intreg(d.get("servicii_reporniri"))
	except Exception:
		pass
	rez["text"] = textServicii(rez)
	return rez


def textServicii(s):
	"""A line for "Log Information" and web page: system services in human-readable terms."""
	if not s.get("ruleaza") or not s.get("servicii"):
		return _("Paznicul nu a verificat încă serviciile de sistem (o face la 3 minute după pornire).")
	if s.get("servicii") == "esec":
		return _("Nu merg toate serviciile de sistem; paznicul încearcă din nou: %s") % (s.get("detaliu") or "")
	n = s.get("reporniri") or 0
	if n:
		ora = time.strftime("%d.%m %H:%M", time.localtime(s.get("ora"))) if s.get("ora") else "?"
		return _("Serviciile de sistem merg. Porniri făcute de paznic: %d, ultima la %s (vezi hds-servicii.log).") % (
			n, ora)
	return _("Serviciile de sistem (D-Bus, avahi, numele hdsatelit.local) merg.")


def stareEs(cale_stare=None, acum=None, pid_paznic_viu=None):
	"""Only image and movie memory, from watchdog state (for standby restart): {'running', 'memorie_es',
	'memorie_es_cheie'}; running = watchdog alive, with new state. Do not throw."""
	rez = {"ruleaza": False, "memorie_es": "", "memorie_es_cheie": ""}
	try:
		d = citesteCheiValori(cale_stare or CALE_STARE)
		if not d:
			return rez
		acum = monotonic() if acum is None else acum
		vechime = acum - float(d.get("verificat"))
		rez["ruleaza"] = bool((pid_paznic_viu or _procesExista)(_intreg(d.get("pid")))) and 0 <= vechime <= 90
		rez["memorie_es"] = d.get("memorie_es", "")
		rez["memorie_es_cheie"] = d.get("memorie_es_cheie", "")
	except Exception:
		pass
	return rez


def textStare(s):
	if not s.get("ruleaza"):
		return _("Paznicul nu rulează acum (fără stare nouă de peste un minut).")
	fel = s.get("stare")
	if fel == "oprit":
		text = _("Repornirea interfeței este oprită din setări. Paznicul plăcii rămâne pornit.")
	elif fel == "ocupat":
		text = _("Interfața lucrează la: %s. Paznicul așteaptă să termine.") % (s.get("ocupat_text") or _("un lucru lung"))
	elif fel == "fara-bataie":
		text = _("Paznicul așteaptă primul semn de viață al interfeței.")
	elif fel == "web-raspunde":
		text = _("Interfața nu a mai trimis semn de viață, dar interfața web răspunde. Paznicul nu o repornește.")
	elif fel == "limita-reporniri":
		text = _("Paznicul a oprit repornirile automate după două încercări în 30 de minute. Supravegherea plăcii continuă.")
	elif fel == "blocat":
		text = _("Interfața nu a mai răspuns. Paznicul a repornit-o.")
	else:
		text = _("Paznicul supraveghează interfața.")
	if s.get("placa"):
		text += " " + (_("Paznicul plăcii: pornit, %d secunde.") % s["placa_secunde"] if s.get("placa_secunde")
			else _("Paznicul plăcii: pornit."))
	return text


def ultimeleRanduriJurnal(cale=None, randuri=8, maxim=16384):
	"""Last lines from the watchdog log (technical texts, no diacritics), for screen and web."""
	cale = cale or CALE_JURNAL
	try:
		with open(cale, "rb") as f:
			try:
				f.seek(-maxim, os.SEEK_END)
			except (OSError, IOError):
				f.seek(0)
			date = f.read(maxim)
	except (OSError, IOError):
		return []
	text = date.decode("utf-8", "replace")
	return [r for r in text.splitlines() if r.strip()][-randuri:]


# ---------------------------------------------------------------- settings change (screen and web)

def seteaza(interfata=None, asteptare=None, noapte=None, fortat=None):
	"""Change and save settings (to disk, so the watchdog sees them at the next check). Returns (success, message).
	night = nightly restart when decoder memory is fragmented (Components/HdsMemorieDriver.py); forced = forced restart
	when receiver shutdown hangs (hds-oprire-paza, read from settings at shutdown)."""
	from Components.config import config, configfile
	initConfig()
	if fortat is not None:
		config.hds_paznic.repornire_fortata.value = bool(fortat)
		config.hds_paznic.repornire_fortata.save()
	if noapte is not None:
		from Components import HdsMemorieDriver
		HdsMemorieDriver.initConfig()
		config.hds_paznic.repornire_noapte.value = bool(noapte)
		config.hds_paznic.repornire_noapte.save()
	if asteptare is not None:
		try:
			secunde = int(asteptare)
		except (TypeError, ValueError):
			return False, _("Timpul de așteptare nu este unul din cele permise.")
		if secunde not in ASTEPTARI_PERMISE_S:
			return False, _("Timpul de așteptare nu este unul din cele permise.")
		config.hds_paznic.asteptare.value = str(secunde)
		config.hds_paznic.asteptare.save()
	if interfata is not None:
		config.hds_paznic.interfata.value = bool(interfata)
		config.hds_paznic.interfata.save()
	configfile.save()
	return True, _("Salvat. Paznicul folosește setarea de la următoarea verificare (cel mult 15 secunde).")


# ---------------------------------------------------------------- point 11: stacks of all threads, at watchdog request

CALE_CERERE_STIVE = "/tmp/hds-stive-%d.cerere"   # pipe (FIFO) on which hds-watchdog.py requests stacks; %d = enigma2 pid
PREFIX_CERERE_STIVE = "hds-stive-"
MAX_CADRE_STIVA = 100                             # how much faulthandler writes for a thread
SFARSIT_STIVE = "# sfarsit cererea "              # last line of the response, with request mark (watchdog looks for it)


def _textFir(nume):
	"""Thread name for the line with # (remains in the file on the receiver): letters, digits, and usual signs; an access
	module's is only "(access-module)"."""
	nume = "".join(c for c in str(nume)[:40] if c.isalnum() or c in " _.-()[]")
	return "(modul-acces)" if "cam" in nume.lower() else nume


def _numeFire():
	"""Snapshot names and native IDs without importing or taking the threading lock."""
	try:
		fire = {t.ident: (getattr(t, "native_id", None), t.name) for t in list(threading._active.values())}
		completeaza = getattr(sys.modules.get("Tools.HdsFirFundal"), "fireActive", None)
		if completeaza:
			fire = completeaza(fire)
		return fire
	except Exception:
		return {}


def textStive(cadre, nume=None, principal=None, eu=None, cerere=""):
	"""Thread stacks (frames: {ident: top frame}, like sys._current_frames()) in faulthandler format, which the
	boot report (tools/hds-raport.sh, rp_stive), beta tester package (HdsBetaTester.stiveCurate) and CPU report read:
	header "Thread 0x... (most recent call first):" (main thread "Current thread", like watchdog stacks until now),
	then ' File "path", line N in function', top frame first, at most MAX_CADRE_STIVA, and an empty line. The thread
	that writes does not appear. Thread names are on lines with #, which the readers above leave aside. Last line:
	SFARSIT_STIVE and request flag. Only things already loaded: nothing imported, no lock to take."""
	nume = nume or {}
	r = ["# stivele tuturor firelor Python ale enigma2, citite din Python la cererea paznicului"]
	for ident in sorted(cadre, key=lambda i: (i != principal, i)):
		if ident == eu:
			continue
		adresa = ident & 0xFFFFFFFFFFFFFFFF
		fir = nume.get(ident, "?")
		tid, nume_fir = fir if isinstance(fir, tuple) else (None, fir)
		eticheta = _textFir(nume_fir)
		if tid:
			sufix = " (tid %d)" % tid
			eticheta = eticheta[:40 - len(sufix)] + sufix
		r.append("# fir: %s" % eticheta)
		r.append("%s 0x%0*x (most recent call first):" % ("Current thread" if ident == principal else "Thread",
			8 if adresa < (1 << 32) else 16, adresa))
		c, n = cadre[ident], 0
		if c is None:
			r.append("  <no Python frame>")
		while c is not None and n < MAX_CADRE_STIVA:
			cod = c.f_code
			rand = c.f_lineno
			r.append('  File "%s", line %s in %s' % (cod.co_filename, rand if rand is not None else "???", cod.co_name))
			c = c.f_back
			n += 1
		r.append("")
	r.append(SFARSIT_STIVE + cerere)
	return "\n".join(r) + "\n"


def _semnCerere(date):
	"""request mark from what the watchdog wrote (last word, letters and digits only)"""
	cuvinte = date.decode("ascii", "replace").split()
	return "".join(c for c in cuvinte[-1] if c.isalnum())[:32] if cuvinte else ""


class StiveLaCerere(object):
	"""Point 11 (0.7.7). An image thread waits for watchdog requests (hds-watchdog.py, cere_stivele) on pipe CALE_CERERE_STIVE
	and writes the stacks of all Python threads to the end of the stack file, the same one that faulthandler receives in
	mytest.py, in the same format. Read from Python (sys._current_frames, with Python lock taken), the stacks of other threads
	do not change under reading; read from signal handler (faulthandler with all threads), while another thread runs Python code,
	they stopped enigma2 (SIGSEGV in libpython, 1 from ~318 on test receiver). When the Python lock is held (interface is actually stuck),
	the thread cannot respond, and the watchdog moves to faulthandler: then no other thread runs Python code."""

	def __init__(self, fd, cale=None, pid=None):
		self.fd = fd
		self.pid = pid or os.getpid()
		self.cale = cale or (CALE_CERERE_STIVE % self.pid)
		self.citire = None
		self.fir = None

	def deschide(self):
		"""This process's pipe, new; pipes left from processes that no longer exist are deleted."""
		dosar = os.path.dirname(self.cale) or "."
		try:
			for n in os.listdir(dosar):
				if not (n.startswith(PREFIX_CERERE_STIVE) and n.endswith(".cerere")):
					continue
				try:
					pid = int(n[len(PREFIX_CERERE_STIVE):-len(".cerere")])
				except ValueError:
					continue
				if pid != self.pid and not _procesExista(pid):
					try:
						os.remove(os.path.join(dosar, n))
					except OSError:
						pass
		except OSError:
			pass
		try:
			os.remove(self.cale)
		except OSError:
			pass
		os.mkfifo(self.cale, 0o600)
		# O_RDWR: opening does not wait for a writer, and reading waits (does not return EOF) after the watchdog closes
		self.citire = os.open(self.cale, os.O_RDWR)

	def raspunde(self, cerere=""):
		"""Stacks once, in a single write to the end of the file. Do not raise."""
		try:
			text = textStive(sys._current_frames(), _numeFire(), threading.main_thread().ident, threading.get_ident(),
				cerere)
		except Exception as e:
			text = "# stivele nu s-au putut citi: %s\n%s%s\n" % (type(e).__name__, SFARSIT_STIVE, cerere)
		date = text.encode("utf-8", "replace")
		try:
			while date:
				date = date[os.write(self.fd, date):]
		except OSError:
			pass

	def _bucla(self):
		while True:
			try:
				date = os.read(self.citire, 256)
			except OSError:
				return
			if not date:
				return
			self.raspunde(_semnCerere(date))

	def porneste(self):
		self.deschide()
		self.fir = threading.Thread(target=self._bucla, name="hds-stive")
		self.fir.daemon = True
		self.fir.start()


_stiveLaCerere = [None]


def pornesteStiveLaCerere(fisier):
	"""From mytest.py head, with stack file opened at the end (same as faulthandler). -> StiveLaCerere or None. Do
	not throw."""
	if _stiveLaCerere[0] is None:
		try:
			s = StiveLaCerere(fisier if isinstance(fisier, int) else fisier.fileno())
			s.porneste()
			_stiveLaCerere[0] = s
		except Exception as e:
			_jurnal("stivele la cererea paznicului: %r" % (e,))
	return _stiveLaCerere[0]
