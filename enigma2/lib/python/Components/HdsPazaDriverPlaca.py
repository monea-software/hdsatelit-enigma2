# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsPazaDriverPlaca.py: HiSilicon board driver locked (decoder no longer works at all), seen after starting a channel, and
# full reboot of the receiver, only once, with a phrase on the screen in the menu language.
#
# WHY (NVR0612A, from AS535, 05.12.2026, Novaler 4K PRO d7293ccd): after a sudden power outage, the board driver process (the
# one that has libHA.AUDIO.* sound decoders in maps: exe "/dev/exe (deleted)" on Novaler, ZGEMMA H8/H9, PULSe; /usr/bin/libreader
# on SF8008 and others with libreader) stayed at 0 processor ticks with the channel on, even though ~130 kbit/s were coming
# on the sound PID: no sound on any channel, no successful zap, for hours. Restarting the interface does not restart that
# process; only rebooting the receiver (after it: 18 ticks / 5 s with a radio, sound). The user doesn't know this must be done.
#
# MEASUREMENT (measured on 06.12: healthy H8.2H Plus with a DVB FTA channel 119-123 ticks / 5 s, SF8008 with IPTV 34-37, Novaler
# ~43 (AS519); locked 0): after starting a channel, at PRIMA_MASURA_S and at A_DOUA_MASURA_S one window of FEREASTRA_S seconds
# each: driver process ticks (utime + stime from /proc/<pid>/stat). The driver is "locked" only when BOTH windows give 0 and, at each
# measurement, the channel is the same and is a real DVB channel (not stream, not file), with the tuner locked on signal, unencrypted
# (sIsCrypted 0: a coded channel without decryption can leave the decoder without work), with a sound PID, without timeshift
# (pause stops the decoder) and outside standby. Any other state stops the series without a verdict. The third step,
# only after two measurements with 0: a PES filter to the channel demux (DMX_OUT_TAP, as in AS535) on the sound PID,
# read after DATE_S: under DATE_MINIM bytes, or without any PES start in them, the channel is not broadcasting or is scrambled, so it
# is not a locked driver and nothing is done.
#
# WHAT IS DONE (same safeguards as for rebooting for a movie from Components/HdsMemorieDriver.py, hotarareFilm): receiver
# awake, on for at least UPTIME_MINIM_S, clock set, no recordings now or in the next 30 minutes, no reboot question on
# screen, no tasks; an update already waiting for a receiver reboot (SEMN_DRIVER_NOU) leaves it to that. SAFEGUARD
# AGAINST CHAIN REBOOTS: same state on internal memory as the other reboots here (CALE_NOAPTE from HdsMemorieDriver,
# reason MOTIV_DRIVER): at most once per receiver boot and at least PAUZA_S (6 hours) from the last reboot made from
# here, whatever it was. With safeguards passed: TEXT_REPORNESTE on screen ARATARE_S seconds, then
# TryQuitMainloop 2 (Receiver reboot). If a safeguard stops it (second time in 6 hours: reboot didn't help; a recording):
# TEXT_DE_MANA on screen, once per interface boot, and the row in the watchdog log. No loop: after reboot, another lock
# in less than 6 hours gives only the message.
#
# Boards that are not HiSilicon (Broadcom, Dreambox): nothing (_hisilicon from HdsMemorieDriver). Without the driver process
# (no libHA.AUDIO library in maps): nothing.
#
# The top part does not import enigma: PC tests (tests/test_nvr0612a_driver_blocat_080.py) use it directly.

import json
import os
import re
import threading
import time

PRIMA_MASURA_S = 12          # after evStart: channel has time to tune and start the decoder
A_DOUA_MASURA_S = 30
FEREASTRA_S = 5              # how long a measure lasts (two tick readings)
UPTIME_MINIM_S = 60          # no reboot earlier than this from receiver boot
ARATARE_S = 8                # how long the phrase stays on screen before reboot
MESAJ_DE_MANA_S = 30
SEMN_DECODOR = b"libHA.AUDIO."
MAPS_MAX_OCTETI = 1048576
DATE_S = 2                   # how long the PES filter of the confirmation stays open
DATE_MINIM = 2000            # below this many bytes in DATE_S on PID: channel without broadcast (128 kbit/s MPEG sound gives ~32000)
# start of a PES packet with sound or image: always there in a clear stream, so its absence means scrambled bytes. "Unencrypted" above is
# only "no CA descriptor in the PMT", which a BISS feed does not have either: the decoder is idle, not locked (RCA2212A B1).
PES_CLAR = re.compile(rb"\x00\x00\x01[\xbd\xc0-\xef\xfd]")
DEMUX = "/dev/dvb/adapter0/demux%d"
TAMPON_DATE = 1 << 20

FAPTA_REPORNESTE = "reporneste"
FAPTA_MESAJ = "mesaj"
FAPTA_NIMIC = "nimic"

def N_(text):
	return text


TEXT_REPORNESTE = N_("Sunetul și imaginea nu pornesc: decodorul plăcii s-a blocat. Receptorul se repornește acum, o singură dată, ca să-l pornească din nou.")
TEXT_DE_MANA = N_("Sunetul și imaginea nu pornesc: decodorul plăcii s-a blocat. Repornește receptorul (sau scoate-l din priză 10 secunde) ca să pornească din nou.")


def _(text):
	try:
		import builtins
		return builtins._(text)
	except (AttributeError, ImportError, NameError):
		return text


def _log(text):
	print("[HdsPazaDriverPlaca] %s" % text)


def _md():
	"""Components/HdsMemorieDriver (guards, reboot state, guard log); on PC the file next to it."""
	try:
		from Components import HdsMemorieDriver
		return HdsMemorieDriver
	except ImportError:
		import importlib.util
		spec = importlib.util.spec_from_file_location("HdsMemorieDriver", os.path.join(os.path.dirname(
			os.path.abspath(__file__)), "HdsMemorieDriver.py"))
		m = importlib.util.module_from_spec(spec)
		spec.loader.exec_module(m)
		return m


# ---------------------------------------------------------------- driver process and its ticks

def gasestePid(rad="/"):
	"""Driver process PID: first process with a libHA.AUDIO.* library in maps, or None."""
	proc = os.path.join(rad, "proc")
	try:
		pids = sorted((p for p in os.listdir(proc) if p.isdigit()), key=int)
	except OSError:
		return None
	for p in pids:
		try:
			with open(os.path.join(proc, p, "maps"), "rb") as f:
				if SEMN_DECODOR in f.read(MAPS_MAX_OCTETI):
					return int(p)
		except (IOError, OSError):
			continue
	return None


def ticuri(pid, rad="/"):
	"""utime + stime of the process (/proc/<pid>/stat, fields 14 and 15), or None (process gone)."""
	try:
		with open(os.path.join(rad, "proc", str(pid), "stat"), "rb") as f:
			text = f.read(4096).decode("latin-1")
		# process name (field 2) can have spaces: fields are counted after the last parenthesis
		rest = text[text.rindex(")") + 2:].split()
		return int(rest[11]) + int(rest[12])
	except (IOError, OSError, ValueError, IndexError):
		return None


def deschidePid(demux, pid):
	"""PES filter to output (DMX_OUT_TAP, like eDVBPESReader and Components/HdsAnalizaFlux) on the given PID, non-blocking."""
	import fcntl
	import struct
	from Components.HdsDvbIoctl import Dmx
	dmx = Dmx()
	fd = os.open(DEMUX % int(demux), os.O_RDONLY | getattr(os, "O_NONBLOCK", 0))
	try:
		try:
			fcntl.ioctl(fd, dmx.set_buffer_size, TAMPON_DATE)
		except (IOError, OSError):
			pass
		# pid, frontend input (0), tap output (1), DMX_PES_OTHER (20), DMX_IMMEDIATE_START (4)
		fcntl.ioctl(fd, dmx.set_pes_filter, struct.pack("=H2xIIII", int(pid), 0, 1, 20, 4))
	except Exception:
		os.close(fd)
		raise
	return fd


def citestePid(fd, maxim=64):
	"""Bytes collected by the filter (read non-blocking, at most `maxim` pieces), then the filter closed; 0 when they are scrambled
	(PES_CLAR). An exceeded buffer (EOVERFLOW) means data arrived: it is counted as full."""
	import errno
	n, clar = 0, False
	try:
		for _i in range(maxim):
			try:
				b = os.read(fd, 65536)
			except OSError as e:
				if getattr(e, "errno", None) == getattr(errno, "EOVERFLOW", 75):
					n += TAMPON_DATE
					continue
				break
			if not b:
				break
			n += len(b)
			clar = clar or PES_CLAR.search(b) is not None
	finally:
		try:
			os.close(fd)
		except OSError:
			pass
	return n if clar else 0


# ---------------------------------------------------------------- channel status and decision

def stareBuna(s):
	"""s: current status dictionary (see stareServiciu). -> (True, "") when the measurement makes sense, otherwise (False, reason)."""
	if not s:
		return False, "fara canal"
	if s.get("standby"):
		return False, "standby"
	if not s.get("dvb"):
		return False, "nu e canal DVB"
	if s.get("timeshift"):
		return False, "timeshift"
	if s.get("criptat"):
		return False, "canal criptat"
	if not s.get("tuner_blocat"):
		return False, "tunerul nu e blocat pe semnal"
	if (s.get("pid_sunet") or -1) <= 0:
		# the process measured is the one of the sound decoders
		return False, "fara PID de sunet"
	return True, ""


def hotarare(md, standby, local, acum, ultima, boot, uptime_s, inregistrari, urmatoarea, intrebare, lucrari, driver_nou):
	"""What is done for the blocked driver, without effects. md = HdsMemorieDriver (watchdog constants).
	-> (FAPTA_REPORNESTE | FAPTA_MESAJ | FAPTA_NIMIC, short reason)."""
	if standby:
		return FAPTA_NIMIC, "receptorul e in standby"
	if driver_nou:
		return FAPTA_NIMIC, "o actualizare asteapta deja repornirea receptorului"
	if uptime_s is None or uptime_s < UPTIME_MINIM_S:
		return FAPTA_NIMIC, "pornit de prea putin timp"
	ultima = ultima or {}
	if ultima.get("boot") and ultima.get("boot") == boot:
		return FAPTA_MESAJ, "o data pe pornire"
	try:
		ora = float(ultima.get("ora") or 0)
	except (TypeError, ValueError):
		ora = 0
	if local.tm_year < 2024:
		# wrong clock (no internet after sudden power loss): pause cannot be calculated, so only message
		return FAPTA_MESAJ, "ceasul nu e potrivit"
	if ora > 0 and acum - ora < md.PAUZA_S:
		return FAPTA_MESAJ, "alta repornire de curand"
	if inregistrari is None or inregistrari != 0:
		return FAPTA_MESAJ, "inregistrare in curs"
	if urmatoarea and urmatoarea > 0 and urmatoarea - acum < md.INREGISTRARE_CURAND_S:
		return FAPTA_MESAJ, "inregistrare in urmatoarele 30 de minute"
	if intrebare:
		return FAPTA_NIMIC, "intrebare de repornire pe ecran"
	if lucrari:
		return FAPTA_MESAJ, "lucrare in curs: %s" % ", ".join(lucrari)
	return FAPTA_REPORNESTE, ""


class Paza(object):
	"""Series of measurements after starting a channel and action. All dependencies can be provided (tests
	from PC): status() -> current channel dictionary (the "ref" key distinguishes it); schedule(seconds, function);
	pid() -> driver PID or None; tick(pid) -> ticks or None; receiver() -> {"recordings", "next", "intrebare_pe_tv",
	"lucrari_nume"}; show(text, seconds); restart()."""

	def _sigur(self, functie):
		"""Job given to schedule: an exception (channel status, /proc, demux) is written to the log and stops the series, it does
		not reach the enigma2 loop (as in RefacereFilm.request)."""
		def lucrare():
			try:
				functie()
			except Exception as e:
				self.motiv = "eroare: %r" % (e,)
				_log("seria oprita: %r" % (e,))
		return lucrare

	def _programeaza(self, secunde, functie):
		self.programeaza(secunde, self._sigur(functie))

	def __init__(self, stare, programeaza, pid=None, tic=None, receptor=None, arata=None, reporneste=None, md=None,
			ceas_perete=None, uptime_=None, boot=None, lucrari=None, cale_noapte=None, jurnal=None, driver_nou=None,
			deschide_pid=None, citeste_pid=None):
		self.md = md or _md()
		self.deschidePid = deschide_pid or deschidePid
		self.citestePid = citeste_pid or citestePid
		self.stare = stare
		self.programeaza = programeaza
		self.pid = pid or gasestePid
		self.tic = tic or ticuri
		self.receptor = receptor or (lambda: {})
		self.arata = arata or (lambda text, secunde: None)
		self.reporneste = reporneste or (lambda: None)
		self.ceasPerete = ceas_perete or time.time
		self.uptime = uptime_ or self.md.uptime
		self.boot = boot or self.md.bootId
		self.lucrari = lucrari or self.md.lucrariImagine
		self.caleNoapte = cale_noapte
		self.jurnal = jurnal or self.md.scrieJurnal
		self.driverNou = driver_nou or self.md._driverNou
		self.generatie = 0
		self.ceruta = False      # reboot requested: nothing more until exit
		self.mesajSpus = False   # TEXT_DE_MANA once per interface startup
		self.sanatosSpus = False
		self.motiv = ""

	# serie: evStart -> masura 1 (PRIMA_MASURA_S .. +FEREASTRA_S) -> masura 2 (A_DOUA_MASURA_S .. +FEREASTRA_S) -> hotarare
	def canalPornit(self):
		self.generatie += 1
		g = self.generatie
		self._programeaza(PRIMA_MASURA_S, lambda: self._incepe(g, 1, None))

	def canalOprit(self):
		self.generatie += 1

	def _stareaAcum(self, ref):
		s = self.stare() or {}
		ok, motiv = stareBuna(s)
		if ok and ref is not None and s.get("ref") != ref:
			ok, motiv = False, "alt canal"
		return ok, motiv, s

	def _incepe(self, g, n, ref, reluat=False):
		if g != self.generatie or self.ceruta:
			return
		ok, motiv, s = self._stareaAcum(ref)
		if not ok:
			self.motiv = motiv
			return
		pid = self.pid()
		if pid is None:
			self.motiv = "fara procesul driverului"
			if not reluat:		# it is being searched on a thread (_pidDriver)
				self._programeaza(CAUTARE_S, lambda: self._incepe(g, n, ref, True))
			return
		t0 = self.tic(pid)
		if t0 is None:
			return
		ref = s.get("ref")
		self._programeaza(FEREASTRA_S, lambda: self._termina(g, n, ref, pid, t0))

	def _termina(self, g, n, ref, pid, t0):
		if g != self.generatie or self.ceruta:
			return
		ok, motiv, s = self._stareaAcum(ref)
		if not ok:
			self.motiv = motiv
			return
		t1 = self.tic(pid)
		if t1 is None:
			return
		if t1 - t0 > 0:
			self.motiv = "driverul lucreaza (%d tic in %d s)" % (t1 - t0, FEREASTRA_S)
			if not self.sanatosSpus:
				# once per interface boot, so the log shows the guard is running and how much the driver works
				self.sanatosSpus = True
				_log("%s, pid %d, canalul %s" % (self.motiv, pid, ref))
			return
		_log("masura %d: driverul (pid %d) 0 tic in %d s cu canalul pornit (%s)" % (n, pid, FEREASTRA_S, ref))
		if n == 1:
			self._programeaza(max(0, A_DOUA_MASURA_S - PRIMA_MASURA_S - FEREASTRA_S), lambda: self._incepe(g, 2, ref))
			return
		self._confirmaDate(g, ref, pid, s)

	def _confirmaDate(self, g, ref, pid, s):
		"""Third step: data is actually coming on the channel PID (a channel without broadcast on a good transponder also
		leaves the decoder idle, but it is not a locked driver): a PES filter to the channel demux, read after DATE_S."""
		pid_date = s.get("pid_sunet")
		demux = s.get("demux")
		if demux is None or (pid_date or -1) <= 0:
			self.motiv = "demuxul canalului nu se stie"
			_log("fara confirmarea datelor (%s): nimic" % self.motiv)
			return
		try:
			fd = self.deschidePid(demux, pid_date)
		except Exception as e:
			self.motiv = "filtrul PES: %r" % (e,)
			_log("fara confirmarea datelor (%s): nimic" % self.motiv)
			return

		def gata():
			octeti = self.citestePid(fd)
			if g != self.generatie or self.ceruta:
				return
			ok, motiv, _s = self._stareaAcum(ref)
			if not ok:
				self.motiv = motiv
				return
			if octeti < DATE_MINIM:
				self.motiv = "PID-ul %d fara date clare (%d octeti in %d s): canal fara emisie sau codat, nu driver blocat" % (pid_date, octeti, DATE_S)
				_log(self.motiv)
				return
			_log("PID-ul %d: %d octeti in %d s, decodorul tot 0 tic" % (pid_date, octeti, DATE_S))
			self._blocat(ref, pid)
		self._programeaza(DATE_S, gata)

	def _blocat(self, ref, pid):
		md = self.md
		acum = self.ceasPerete()
		local = time.localtime(acum)
		r = self.receptor() or {}
		lucrari = list(r.get("lucrari_nume") or []) + list(self.lucrari() or [])
		try:
			standby = bool(self.stare().get("standby"))
		except Exception:
			standby = False
		fapta, motiv = hotarare(md, standby, local, acum, md.citesteNoaptea(self.caleNoapte), self.boot(), self.uptime(),
			r.get("inregistrari", -1), r.get("urmatoarea", 0), r.get("intrebare_pe_tv", False), lucrari, self.driverNou())
		self.motiv = motiv
		rand = "driverul placii blocat (pid %d, 0 tic in doua masuri de %d s, canalul %s)" % (pid, FEREASTRA_S, ref)
		if fapta == FAPTA_NIMIC:
			_log("%s; nimic: %s" % (rand, motiv))
			return fapta
		if fapta == FAPTA_MESAJ:
			if not self.mesajSpus:
				self.mesajSpus = True
				self.jurnal("%s; nu repornesc: %s" % (rand, motiv))
				self.arata(_(TEXT_DE_MANA), MESAJ_DE_MANA_S)
			_log("%s; numai mesajul: %s" % (rand, motiv))
			return fapta
		if md.proba(None).get("uscat"):
			self.jurnal("PROBA uscata: %s; nu repornesc" % rand)
			return FAPTA_NIMIC
		boot = self.boot()
		if not md.scrieNoaptea({"zi": time.strftime("%Y-%m-%d", local), "ora": int(acum), "standby": 0, "liber_kb": -1,
				"prag_kb": -1, "boot": boot, "motiv": md.MOTIV_DRIVER}, self.caleNoapte):
			# without disk sign it could reboot in a chain: only message
			self.mesajSpus = True
			self.arata(_(TEXT_DE_MANA), MESAJ_DE_MANA_S)
			return FAPTA_MESAJ
		self.ceruta = True
		self.jurnal("%s; repornesc receptorul" % rand)
		_log("%s; repornesc receptorul" % rand)
		self.arata(_(TEXT_REPORNESTE), ARATARE_S + 5)
		self._programeaza(ARATARE_S, self.reporneste)
		return fapta


# ---------------------------------------------------------------- link with enigma2

def _stareServiciu():
	"""Current channel state, from NavigationInstance (enigma2 thread)."""
	import NavigationInstance
	from enigma import eServiceReference, iServiceInformation
	from Screens import Standby
	s = {"standby": Standby.inStandby is not None}
	nav = NavigationInstance.instance
	if nav is None:
		return s
	ref = nav.getCurrentlyPlayingServiceReference()
	service = nav.getCurrentService()
	if ref is None or service is None:
		return s
	s["ref"] = ref.toString()
	s["dvb"] = ref.type == eServiceReference.idDVB and not ref.getPath() and not (ref.flags & eServiceReference.isGroup)
	info = service.info()
	if info is not None:
		s["criptat"] = info.getInfo(iServiceInformation.sIsCrypted) == 1
		s["pid_video"] = info.getInfo(iServiceInformation.sVideoPID)
		s["pid_sunet"] = info.getInfo(iServiceInformation.sAudioPID)
	try:
		st = service.stream()
		d = st.getStreamingData() if st is not None else None
		if d and d.get("demux") is not None and int(d.get("demux")) >= 0:
			s["demux"] = int(d.get("demux"))
	except Exception:
		pass
	try:
		ts = service.timeshift()
		s["timeshift"] = bool(ts is not None and ts.isTimeshiftActive())
	except Exception:
		s["timeshift"] = False
	try:
		fe = service.frontendInfo()
		d = fe.getFrontendStatus() if fe is not None else None
	except Exception:
		d = None
	if d:
		stare = str(d.get("tuner_state") or "").upper()
		s["tuner_blocat"] = stare == "LOCKED" or (stare not in ("FAILED", "LOSTLOCK", "TUNING") and bool(d.get("tuner_locked")))
	return s


def _receptor():
	from Screens.InfoBar import InfoBar
	sesiune = InfoBar.instance and InfoBar.instance.session
	if sesiune is None:
		return {"inregistrari": -1}
	return _md()._stareReceptorSesiune(sesiune)


def _arata(text, secunde):
	from Tools import Notifications
	from Screens.MessageBox import MessageBox
	Notifications.RemovePopup(id="HdsPazaDriverPlaca")
	Notifications.AddPopup(text=text, type=MessageBox.TYPE_INFO, timeout=secunde, id="HdsPazaDriverPlaca")


def _reporneste():
	from Components import HdsRepornireHotarata
	from Screens.InfoBar import InfoBar
	if InfoBar.instance is not None:
		HdsRepornireHotarata.reporneste(InfoBar.instance.session, _md().COD_RECEPTOR)


_paza = [None]
_pidCache = [None]
_cautare = {"fir": None, "la": None}
CAUTARE_RARA_S = 600.0		# the driver process was not found: not searched again sooner
CAUTARE_S = 2				# how long the guard waits for the search


def _pidDriver(gaseste=None, ceas=time.monotonic):
	"""PID remembered as long as the process still exists. Searched on a thread: reading the maps of every process may wait for
	one that is stuck in its storage, and this runs on the main loop a few seconds after a zap. None until it is found."""
	p = _pidCache[0]
	if p is not None and ticuri(p) is not None:
		return p
	_pidCache[0] = None
	fir, acum = _cautare["fir"], ceas()
	if (fir is not None and fir.is_alive()) or (_cautare["la"] is not None and acum - _cautare["la"] < CAUTARE_RARA_S):
		return None
	_cautare["la"] = acum

	def cauta():
		_pidCache[0] = (gaseste or gasestePid)()
	_cautare["fir"] = threading.Thread(target=cauta, name="HdsPidDriver", daemon=True)
	_cautare["fir"].start()
	return None


def porneste():
	"""From HdsMemorieDriver.start (HdsPaznic.start, mytest.py): only on HiSilicon boards, the channel listener."""
	md = _md()
	if not md._hisilicon() or _paza[0] is not None:
		return
	try:
		import NavigationInstance
		from enigma import iPlayableService
		nav = NavigationInstance.instance
		if nav is None:
			return
		paza = Paza(_stareServiciu, md.programeaza, pid=_pidDriver, receptor=_receptor, arata=_arata, reporneste=_reporneste,
			md=md)
		pornit = iPlayableService.evStart
		oprit = getattr(iPlayableService, "evEnd", None)

		def eveniment(ev):
			try:
				if ev == pornit:
					paza.canalPornit()
				elif ev == oprit:
					paza.canalOprit()
			except Exception as e:
				_log("evenimentul %r: %r" % (ev, e))
		nav.event.append(eveniment)
		_paza[0] = (paza, eveniment)
		_log("pornita")
	except Exception as e:
		_log("nu porneste: %r" % (e,))
