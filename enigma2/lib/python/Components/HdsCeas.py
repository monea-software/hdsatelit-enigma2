# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsCeas.py: receiver clock (NTP, transponder time, fake-hwclock).
#
# Why: without a hardware clock, the clock started from an old time at every boot and stayed that way (hours behind).
#   - Receiver has no hardware clock (RTC): at boot time comes from /etc/fake-hwclock.data, i.e., last saved time. It
#     was saved only at clean shutdown (rc0/rc6), and after unplugging it remained the time from image build.
#   - NTP didn't work at all: nothing started it, and "Date and time" screen called `ntpdate`, which is not in the image.
#   - Transponder time does not move the clock: lib/dvb/dvbtime.cpp thought the time from fake-hwclock was good (it is after 2004) and
#     saved the difference as "correction". Fixed in C++ (m_time_confirmed, hdsConfirmTime).
#
# What this module does:
#   1. Settings (config.hds_time; same keys as in old Screens/Time.py, so saved settings remain): sync_mode
#        "auto" (default): Internet (NTP), and while NTP hasn't succeeded in the last NTP_RECENT_S seconds, transponder
#                   time; "ntp": Internet only; "dvb": transponder only. "manual" (old, did nothing) no longer
#                   exists: a saved "manual" value becomes "auto" (ConfigSelection.setValue).
#        ntp_server the NTP server.
#   2. NTP synchronization at startup and periodically, WITHOUT stopping startup: the process (ntpdate if it exists, otherwise ntpd
#      from BusyBox with -n -q) runs through eConsoleAppContainer, i.e., outside the main thread, and is stopped
#      after TIMP_MAXIM_NTP_S seconds (net: ntpd -q from BusyBox stops itself with SIGALRM, i.e., code 142, when the server does
#      not respond in 10 s; networking/ntpd.c, alarm(10)). Without network: increasingly rare attempts (INCERCARI_S), then at 15
#      minutes; after a success, at DUPA_SUCCES_S. After an unsuccessful attempt the next one goes to another server
#      (serverIncercare: chosen server, then SERVERE_REZERVA, in turn); after a success again the chosen server (0.7.8, GBT:
#      support 751207, Germany, ro.pool.ntp.org without response three times in a row after startup).
#   7. After a sudden shutdown (0.7.8, GBT): hds-jurnal leaves in SEMN_OPRIRE_BRUSCA (RAM) the time of the last sign of
#      life from before (last row of the interface and system log). At the first reliable startup time, randOprireBrusca
#      writes in hds-caderi.log how long the receiver stayed without a started kernel: until kernel startup (reliable
#      time minus uptime). After reset the startup clock comes from fake-hwclock, so only now it can be calculated;
#      a board reboot (watchdog, kernel) returns in 1-2 minutes, a longer pause means power off, power button or a startup
#      stopped before the kernel (support 751207: 5 hard reboots in an hour, without any trace).
#   3. After success: C++ learns the time is valid (eDVBLocalTimeHandler.hdsConfirmTime: first transponder no longer shifts
#      it, EPG learns), time is saved to fake-hwclock, and in "auto" mode, transponder time is disabled while NTP is fresh.
#   4. fake-hwclock saved periodically (SALVARE_S), after each synchronization and at enigma2 exit (mytest.py), only when the
#      time is reliable (see below), in the format of the OE script (`date -u '+%Y-%m-%d %H:%M:%S'`), atomic (.new + fsync
#      + rename). Without "force", an older time than the saved one is not written (like `fake-hwclock save`); reliable time is written
#      regardless.
#   5. Status for the "Date and time" screen (Screens/Time.py) and the /clock web page (HdsWebControl/ceas_web.py).
#   6. Third source, time via HTTPS from our server (from 0.7.6, CLK; 1265 error: a Ustym 4K PRO remained ~4 h 48 min behind,
#      without NTP and without satellite): after EVERY failed NTP attempt, as long as the time is not secure and the
#      source is "auto" or "ntp", a HEAD request to ADRESA_HTTPS (our feed), on a thread. From the Date header of the
#      response (any HTTP code, and 403/404 have it) plus half the round-trip time, the server time is found. Over
#      PRAG_HTTPS_S the clock moves (time.clock_settime); above or below the threshold, the time becomes secure as after
#      NTP (hdsConfirmTime, saved secure time), so retries stop by themselves. No new setting and no extra timer: at
#      most one request per failed NTP attempt (INCERCARI_S steps, then at 15 minutes), none after the time is
#      secure. Certificate: so the time can be read even with the clock wrong by years, the context (contextHttps)
#      verifies the chain and server name, but not the validity dates (X509_V_FLAG_NO_CHECK_TIME from OpenSSL, only for
#      this request). When the flag cannot be set, the source is not used at all (never without
#      verification). Transponder time remains on in "auto" (HTTPS time has a one-second step; transponder matches
#      it, lib/dvb/dvbtime.cpp, MATCH).
#   8. Clock that refuses to stay moved (107816 assist, Vu+ Solo 4K, Broadcom): a backward clock move is cancelled
#      by system in a few ms (even with enigma2 stopped, so not by our code), yet ntpd -q still exits with 0.
#      Before it wrote "NTP succeeded, clock moved by 0.0 s", and the wrong time (1045 s ahead) became safe and
#      got saved, so it returned at every boot. Now NTP time is anchored from ntpd output ("offset -1042.39s":
#      clock at process start plus offset plus elapsed) and tied to monotonic clock (ora_buna); move considered
#      done only when clock reaches it (PRAG_MUTARE_S), and once more after VERIFICARE_MS (cancellation comes
#      after first read). Otherwise: result is "failed: receiver clock could not be moved", C++ gets good time
#      (hdsConfirmTimeAt: anchor and RTC for next boot), and all saves (fake-hwclock, safe time, periodic, on
#      shutdown) write good time, not the lagging clock (oraBuna). Transponder time stays stopped while NTP
#      responds. Same after HTTPS move. No prompt, no reboot: clock converges at next boot. When transponder
#      time moves clock while ntpd runs (m_timeUpdated), offset no longer relative to clock at process start: attempt
#      not anchored (no result, confirmation, or save), transponder time stops and NTP resumes after one second.
#      Together with CSC1012A (module that rolls clock back, AS884): offset comes from Executor proof
#      (abatereNtp). With proof the verdict above is given at once; a backward step over PRAG_MODUL_S then gets CSC
#      module remedy as follow-up (_coordonare["urmare"]), which does not hold "in progress" while only waiting
#      for its first check and, if it fails, keeps verdict and saved good time. Without proof CSC path unchanged.
#
# Secure time and provisional time: time from a SINGLE transponder is PROVISIONAL (lib/dvb/dvbtime.cpp,
# hdsceas::decide); it becomes SECURE only via NTP, RTC, or two different tuning multiplexes. Hence:
#   - fake-hwclock (and SAVED RELIABLE TIME, CALE_ORA_SIGURA, read by C++ at startup as the lower limit) are written ONLY when
#     the time is reliable: periodically, at exit and on the spot upon switching to reliable time (m_timeUpdated signal).
#     While the time is provisional nothing is written. The image no longer has the /etc/rc0.d shutdown script and
#     rc6.d/K25fake-hwclock, which wrote any time (meta-local, fake-hwclock.bbappend), so the saves here are the only ones. Reliable
#     time is written "forced" (it is better than any time saved before, even from the future, for example one set
#     by hand with `fake-hwclock save` or left from an older image).
#   - the state (provisional, secure, and from where) is visible on the "Date and time" screen and in /clock.
#
# The file does not import anything from enigma2 on load: PC tests use it directly.

import calendar
import math
import os
import re
import sys
import time
import threading
import _thread

CALE_FAKE_HWCLOCK = "/etc/fake-hwclock.data"
CALE_ORA_SIGURA = "/etc/hds-ora-sigura.data"   # same path as HDS_ORA_SIGURA from lib/dvb/dvbtime.cpp
FORMAT_FAKE_HWCLOCK = "%Y-%m-%d %H:%M:%S"

# time states, as in lib/dvb/dvbtime.h (hdsceas::Stare, eDVBLocalTimeHandler.hdsTimeState())
NECUNOSCUTA, SALVATA, PROVIZORIE, SIGURA_INTERNET, SIGURA_TRANSPONDERE, SIGURA_RTC = range(6)
NUME_STARI = ("necunoscuta", "salvata", "provizorie", "sigura_internet", "sigura_transpondere", "sigura_rtc")

PROGRAME_NTPDATE = ("/usr/bin/ntpdate", "/usr/sbin/ntpdate")
PROGRAME_NTPD = ("/usr/sbin/ntpd", "/usr/bin/ntpd", "/sbin/ntpd", "/bin/ntpd")

PRIMA_INCERCARE_S = 0            # network is already up; retries cover delayed connection
INCERCARI_S = (20, 40, 80, 160, 300, 600, 900)   # after consecutive failures; then every 900 s
DUPA_SUCCES_S = 3600             # periodic synchronization
NTP_RECENT_S = 3 * 3600          # in "auto", transponder time stays disabled as long as the last NTP success is newer than this
TIMP_MAXIM_NTP_S = 30            # NTP process stops after this
COD_NTP_FARA_RASPUNS = 142       # BusyBox ntpd -q: SIGALRM (128 + 14) after 10 s without any response
NTP_FARA_RASPUNS_S = 10
# after a failed attempt, in turn (chosen server remains first and returns after a success)
SERVERE_REZERVA = ("pool.ntp.org", "time.cloudflare.com", "time.google.com")
SEMN_OPRIRE_BRUSCA = "/var/run/hds-oprire-brusca"   # written by hds-jurnal (layer) after an unclean shutdown
CADERI = "/home/root/logs/hds-caderi.log"
SALVARE_S = 30 * 60              # fake-hwclock salvat periodic
SALVARE_OPRIRE_S = 2.0           # blocked disk does not hold the thread that closes the interface
PRAG_MUTARE_S = 2.0              # Clock further than found time (NTP, HTTPS): move not done (point 8)
VERIFICARE_MS = 1500             # Second move check (on Vu+ Solo 4K cancellation arrives at ~6 ms after move)
VERIFICARE_PORNIRE_S = 60        # Time set by boot script (hds-ceas-pornire, does not read ntpd output) verified
                                 # after that with NTP from here, not just after an hour (point 8)

MODURI = ("auto", "ntp", "dvb")
MOD_IMPLICIT = "auto"


def N_(text):
	"""Catalog mark, translated by ConfigSelection or the web page on display."""
	return text


SERVERE = (
	("ro.pool.ntp.org", N_("ro.pool.ntp.org (România)")),
	("europe.pool.ntp.org", N_("europe.pool.ntp.org (Europa)")),
	("pool.ntp.org", N_("pool.ntp.org (Global)")),
	("time.cloudflare.com", "time.cloudflare.com"),
	("time.google.com", "time.google.com"),
)
SERVER_IMPLICIT = "ro.pool.ntp.org"

# third source: time from our server's Date header (point 6 from header)
ADRESA_HTTPS = "https://stb.hdsatelit.com/feed/"
GAZDA_HTTPS = "stb.hdsatelit.com"
PROGRAM_HTTPS = "https"          # last["program"] / https["program"]: time came via HTTPS, not NTP
AGENT_HTTPS = "hdsatelit-receptor/1"   # like HdsLoculInternet.AGENT
PRAG_HTTPS_S = 120               # clock moves only over this much (like hdsclock::TOLERANTA_S from lib/dvb/dvbtime.h)
TIMP_CERERE_HTTPS_S = 10
DUS_INTORS_MAXIM_S = 10          # a slower response does not provide a sufficiently good time
X509_V_FLAG_NO_CHECK_TIME = 0x200000   # OpenSSL >= 1.1.0: chain and name verified, validity dates not


def _(text):
	try:
		import builtins
		return builtins._(text)
	except (AttributeError, ImportError, NameError):
		return text


def _jurnal(text):
	print("[HdsCeas] %s" % text)


def textMod(mod):
	return {
		"auto": _("Internet, apoi transponder"),
		"ntp": _("Numai Internet (NTP)"),
		"dvb": _("Numai transponder (satelit, cablu)"),
	}.get(mod, mod)


def alegeriMod():
	return [(m, textMod(m)) for m in MODURI]


def serverValid(server):
	"""A hostname or address, nothing else: works as a single argument, without a command interpreter."""
	import re
	return bool(server) and re.match(r"^[A-Za-z0-9][A-Za-z0-9.:\-]{0,252}$", server) is not None


def initConfig():
	"""config.hds_time.sync_mode and .ntp_server (same keys as before). Can be called any number of times."""
	from Components.config import config
	if "hds_time" in config.content.items:
		return
	from Components.config import ConfigSubsection, ConfigSelection, ConfigYesNo
	config.hds_time = ConfigSubsection()
	config.hds_time.sync_mode = ConfigSelection(default=MOD_IMPLICIT, choices=alegeriMod())
	config.hds_time.ntp_server = ConfigSelection(default=SERVER_IMPLICIT, choices=list(SERVERE))
	config.hds_time.ntp_tara = ConfigYesNo(default=False)
	config.hds_time.ora_12 = ConfigYesNo(default=False)


def serverTara(tara):
	"""Regional pool from an ISO code; without verified country, the global pool is used."""
	if isinstance(tara, str) and len(tara) == 2 and tara.isascii() and tara.isalpha():
		return tara.lower() + ".pool.ntp.org"
	return "pool.ntp.org"


def taraNtp():
	"""Only responses already received for geolocation; does not start requests or disk reads."""
	try:
		from Components import HdsLimbaTara
		tara = HdsLimbaTara.stare().get("tara")
		if tara:
			return tara
	except (ImportError, AttributeError):
		pass
	try:
		import json
		from Components import HdsFusTara
		raspuns = HdsFusTara.stare().get("raspuns")
		if raspuns and raspuns[0] == 200:
			return json.loads(raspuns[1]).get("tara", "")
	except (ImportError, AttributeError, ValueError, TypeError):
		pass
	return ""


def _config():
	from Components.config import config
	initConfig()
	return config.hds_time


# ---------------------------------------------------------------- fake-hwclock

def salveazaCeas(acum=None, cale=None, forteaza=False):
	"""Write current time (UTC) to fake-hwclock in OE script format, atomically. Without `forteaza`, do not write a time older
	than the one already saved (like `fake-hwclock save`: the saved time is the lower bound for the real time at the next
	boot). Returns (written, reason)."""
	cale = cale or CALE_FAKE_HWCLOCK
	acum = time.time() if acum is None else acum
	text = time.strftime(FORMAT_FAKE_HWCLOCK, time.gmtime(acum))
	if not forteaza:
		vechi = citesteCeasSalvat(cale)
		if vechi is not None and vechi > acum:
			return False, "ora salvata (%s) e dupa ora de acum" % time.strftime(FORMAT_FAKE_HWCLOCK, time.gmtime(vechi))
	nou = cale + ".nou"
	try:
		with open(nou, "w") as f:
			f.write(text + "\n")
			f.flush()
			os.fsync(f.fileno())
		os.replace(nou, cale)
	except (OSError, IOError) as e:
		try:
			os.remove(nou)
		except OSError:
			pass
		return False, str(e)
	try:
		fd = os.open(os.path.dirname(cale) or ".", os.O_RDONLY)
		try:
			os.fsync(fd)
		finally:
			os.close(fd)
	except (OSError, AttributeError):
		pass
	return True, text


def citesteCeasSalvat(cale=None):
	"""Time from fake-hwclock (UTC seconds) or None."""
	import calendar
	cale = cale or CALE_FAKE_HWCLOCK
	try:
		with open(cale, "r") as f:
			text = f.read(64).strip()
		return calendar.timegm(time.strptime(text, FORMAT_FAKE_HWCLOCK))
	except (OSError, IOError, ValueError):
		return None


# ---------------------------------------------------------------- synchronization

def comandaNtp(server, exista=None):
	"""argv for eConsoleAppContainer.execute (program, argv0, arguments) or None when no program exists.
	ntpdate: -b shifts clock at once, -u unprivileged port, -t 5 seconds per response. BusyBox ntpd: -n
	foreground, -q exits after setting time (at large difference shifts at once), -p server."""
	exista = exista or (lambda cale: os.access(cale, os.X_OK))
	for p in PROGRAME_NTPDATE:
		if exista(p):
			return (p, p, "-b", "-u", "-t", "5", server)
	for p in PROGRAME_NTPD:
		if exista(p):
			return (p, p, "-n", "-q", "-p", server)
	return None


def offsetDinIesire(text):
	"""Last offset (seconds, NTP time minus clock) from NTP program output, or None. ntpd from BusyBox, on stderr: "ntpd:
	setting time to 2026-12-07 20:53:59.765470 (offset -3.125072s)" (tested on SF8008 with argv from comandaNtp);
	ntpdate: "step time server ... offset -1042.390 sec"."""
	gasite = re.findall(r"offset[:\s]+([-+]?\d+(?:\.\d+)?)", text or "")
	if not gasite:
		return None
	try:
		return float(gasite[-1])
	except ValueError:
		return None


def contextHttps(ssl_=None):
	"""TLS context of the time request: requested certificate, chain to a known authority, and server name
	verified, ONLY validity dates not (the clock to be verified is the wrong one itself). Throws when flag cannot
	be set: then HTTPS source is not used (no path without verification)."""
	if ssl_ is None:
		import ssl as ssl_
	ctx = ssl_.create_default_context()
	ctx.check_hostname = True
	ctx.verify_mode = ssl_.CERT_REQUIRED
	ctx.verify_flags = ctx.verify_flags | X509_V_FLAG_NO_CHECK_TIME
	if not (int(ctx.verify_flags) & X509_V_FLAG_NO_CHECK_TIME) or not ctx.check_hostname or \
			ctx.verify_mode != ssl_.CERT_REQUIRED:
		raise ValueError("verificarea fara data nu se poate pune")
	return ctx


def dataDinAntet(text):
	"""HTTP Date header (RFC 7231, e.g., "Sun, 15 Nov 2026 08:43:12 GMT") in UTC seconds, or None."""
	if not text:
		return None
	try:
		from email.utils import parsedate_tz, mktime_tz
		t = parsedate_tz(str(text).strip())
		return None if t is None else int(mktime_tz(t))
	except (TypeError, ValueError, OverflowError):
		return None


# failure reasons, for humans ("Date and time" screen, /clock)
def _motivHttps(cod):
	return {
		"context": _("Certificatul nu se poate verifica pe acest receptor fără oră."),
		"certificat": _("Certificatul serverului nu a trecut verificarea."),
		"retea": _("Serverul HD Satelit nu a răspuns (fără rețea sau fără acces la Internet)."),
		"lent": _("Serverul HD Satelit a răspuns prea încet pentru o oră exactă."),
		"fara_data": _("Răspunsul serverului nu are ora."),
		"ceas": _("Ceasul receptorului nu a putut fi mutat."),
	}.get(cod, cod)


def citesteDataHttps(adresa=None, timp=TIMP_CERERE_HTTPS_S, mono=None, deschide=None, context=None):
	"""Blocking, wire-only. A HEAD request; -> {"ok": True, "ora_server": ..., "mono": ..., "dus_intors": ...}
	(server time at monotonic clock moment `mono`, when the response arrived) or {"ok": False, "code": ..., "detail": ...}.
	The Date header has a one-second step (server time is in [Date, Date + 1)): the middle, plus half the round-trip."""
	mono = mono or time.monotonic
	adresa = adresa or ADRESA_HTTPS
	try:
		ctx = context if context is not None else contextHttps()
	except Exception as e:
		return {"ok": False, "cod": "context", "detaliu": "%s: %s" % (type(e).__name__, e)}
	try:
		from urllib.request import Request, urlopen
		from urllib.error import HTTPError
	except ImportError:  # Python 2, PC only
		from urllib2 import Request, urlopen, HTTPError
	if deschide is None:
		def deschide(cerere, timp_, ctx_):
			return urlopen(cerere, timeout=timp_, context=ctx_)
	cerere = Request(adresa, headers={"User-Agent": AGENT_HTTPS, "Accept-Encoding": "identity"})
	cerere.get_method = lambda: "HEAD"
	m0 = mono()
	try:
		r = deschide(cerere, timp, ctx)
		try:
			antet = r.headers.get("Date")
		finally:
			r.close()
	except HTTPError as e:
		# 3xx left, 403, 404, 5xx: server response still has Date header
		antet = e.headers.get("Date") if getattr(e, "headers", None) is not None else None
	except Exception as e:
		fel = None
		try:
			from Components import HdsCeasHttps
			fel = HdsCeasHttps.felCertificat(e)
		except Exception:
			fel = "certificat" if "certif" in str(e).lower() else None
		return {"ok": False, "cod": "certificat" if fel else "retea", "detaliu": "%s: %s" % (type(e).__name__, e)}
	m1 = mono()
	dus_intors = m1 - m0
	if dus_intors > DUS_INTORS_MAXIM_S:
		return {"ok": False, "cod": "lent", "detaliu": "%.1f s" % dus_intors}
	data = dataDinAntet(antet)
	if data is None:
		return {"ok": False, "cod": "fara_data", "detaliu": repr(antet)[:80]}
	return {"ok": True, "ora_server": data + 0.5 + dus_intors / 2.0, "mono": m1, "dus_intors": dus_intors}


def oraPornirii(cale="/run/hds-ceas-pornire.json", boot="/proc/sys/kernel/random/boot_id", mono=None, perete=None):
	"""Only confirmation of this boot, still fresh and matched with current clock."""
	import json
	try:
		with open(cale) as f:
			r = json.load(f)
		with open(boot) as f:
			identitate = f.read().strip()
		varsta = (time.monotonic() if mono is None else mono) - float(r["mono"])
		acum = time.time() if perete is None else perete
		if r.get("boot") == identitate and r.get("sursa") in ("ntp", "https") and 0 <= varsta <= 120 and \
				abs(acum - float(r["ora"]) - varsta) <= 2:
			return r
	except (OSError, ValueError, TypeError, KeyError):
		pass
	return None


def puneCeas(secunde):
	"""Move system clock (CLOCK_REALTIME) to `secunde` UTC. Raise on failure."""
	time.clock_settime(time.CLOCK_REALTIME, float(secunde))


def _firNou(functie):
	import threading
	t = threading.Thread(target=functie, name="HdsCeasHttps")
	t.daemon = True
	t.start()


def _peFirulPrincipal(functie):
	import threading
	principal = getattr(threading, "main_thread", None)
	if principal is not None and threading.current_thread() is principal():
		functie()
		return
	from twisted.internet import reactor
	reactor.callFromThread(functie)


# A large backward correction is verified on the monotonic clock before confirmation.
PRAG_MODUL_S = 120
TOLERANTA_MODUL_S = 2.0
VERIFICARE_MODUL_MS = 400
LIMITA_CITIRE_MODUL_S = 5


def abatereNtp(text):
	"""Only the offset of a correction announced by the program, not a query message."""
	for rand in reversed(text.splitlines()):
		if not any(x in rand.lower() for x in ("setting time", "step time", "adjust time")):
			continue
		m = re.search(r"offset\s+([+-]?[0-9]+(?:\.[0-9]+)?)", rand, re.I)
		if m:
			v = float(m.group(1))
			if math.isfinite(v):
				return v
	return None


class ExecutorModulCeas(object):
	"""Script validated by API, with timeout and reaping, on worker.
	Does not use an intermediate shell, does not read settings, and does not keep private
	output. Callback comes only after script exit: an old stop cannot follow a start.
	"""
	def __init__(self, fir=None, pe_fir=None, popen=None):
		self.fir = fir or _firNou
		self.pe_fir = pe_fir or _peFirulPrincipal
		self.popen = popen
		self.neincheiat = False
		self.proces = None

	def porneste(self, argv, gata):
		def lucru():
			import subprocess
			import signal
			p = None
			cod = -1
			try:
				p = (self.popen or subprocess.Popen)(list(argv[1:]), executable=argv[0],
					stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
					start_new_session=True)
				self.proces = p
				try:
					cod = p.wait(timeout=12)
				except subprocess.TimeoutExpired:
					os.killpg(p.pid, getattr(signal, "SIGKILL", 9))
					# No success callback before reaping. And wait has timeout.
					p.wait(timeout=3)
			except Exception as e:
				_jurnal("scriptul modulului pentru ceas: %s" % type(e).__name__)
				if p is not None and p.poll() is None:
					# We do not announce that a script has finished if it can still execute stop.
					try:
						p.kill()
						p.wait(timeout=3)
					except Exception:
						self.neincheiat = True
			self.pe_fir(lambda: gata(cod, ""))
		try:
			self.fir(lucru)
		except Exception:
			return False
		return True


def identitateProceseCeas(sistem, pids):
	"""PID, executable, and boot time from /proc; a reused PID is not the same module."""
	rezultat = []
	try:
		for pid in sorted(pids):
			prefix = "/proc/%d/" % int(pid)
			stat = sistem.citeste(prefix + "stat", 4096)
			# comm can contain spaces and parentheses. After the last parenthesis follows field 3.
			pornit = int(stat.rsplit(")", 1)[1].split()[19])
			exe = sistem.legatura(prefix + "exe")
			rezultat.append((int(pid), exe, pornit))
	except (OSError, ValueError, IndexError, TypeError):
		return None
	return tuple(rezultat) if rezultat else None


class ModulPentruCeas(object):
	"""Local adapter over module API. Reads and operation construction are on thread.
	Generation and identity are verified again in the operation plan, before the
	script. Own stop leaves existing mark, as guard not to start the module in NTP
	window. A new user command invalidates return, including in case of same choice.
	"""
	def __init__(self, api=None, sistem=None, cititor=None, executor=None, temporizator=None):
		if api is None:
			from Components import HdsModuleAcces as api
		self.api = api
		self.sistem = sistem or api.SistemAcces()
		self.cititor = cititor or api.CitirePeFir()
		self.executor = executor
		self.temporizator = temporizator
		self._anulat = False
		self._script_neincheiat = None
		self._constructie = None
		self._operatia = None

	def citeste(self, gata):
		api, sistem = self.api, self.sistem
		generatie = api.generatie()
		if api.in_curs() is not None:
			gata(None)
			return

		def lucru():
			for fel in api.feluri(sistem):
				st = api.citeste(sistem, fel)
				e = st.ales_emulator()
				if e is not None and e.pids and e.verificabil and not api.oprit_de_om(sistem, fel):
					procese = identitateProceseCeas(sistem, e.pids)
					if procese is None:
						continue
					return {"fel": fel, "sufix": e.sufix, "cale": e.cale,
						"pids": tuple(e.pids), "procese": procese, "generatie": generatie}
			return None

		def primit(r, eroare):
			gata(r if eroare is None and api.generatie() == generatie and api.in_curs() is None else None)
		if not self.cititor.porneste(lucru, primit):
			gata(None)

	def anuleazaCitirea(self):
		self.cititor.opreste()

	def anuleazaOprirea(self):
		self._anulat = True

	def curataOprireaProprie(self, identitate):
		"""Restores initial intent after failure, without deleting stop or new human choice.
		Works even after mainloop: only chosen link and RAM mark, via existing API.
		"""
		api = self.api
		try:
			if api.generatie() != identitate["generatie"]:
				return False
			curenta = api.in_curs()
			if curenta is not None and curenta is not self._operatia:
				return False
			alegere = self.sistem.legatura(api.DOSAR_SCRIPTURI + "/" + identitate["fel"])
			if os.path.basename(alegere) != os.path.basename(identitate["cale"]):
				return False
			api.tine_minte_oprirea({"ok": True, "fel": identitate["fel"], "motiv": "pornit"}, self.sistem)
			return True
		except (OSError, ValueError, KeyError):
			return False


	def operatie(self, actiune, identitate, gata):
		self._anulat = False
		punte = self
		api, sistem = self.api, self.sistem
		asteptata = identitate["generatie"]
		if self._script_neincheiat is not None:
			if self._script_neincheiat.proces.poll() is None:
				gata({"ok": False, "motiv": "ceas_script_neincheiat"})
				return
			self._script_neincheiat = None
		if api.generatie() != asteptata or api.in_curs() is not None:
			gata({"ok": False, "motiv": "stare_schimbata"})
			return

		class OperatieCeas(api.Operatie):
			def _citeste_plan(op, s):
				st = api.citeste(s, op.fel)
				e = st.ales_emulator()
				op.ceas_admis = (e is not None and e.sufix == identitate["sufix"] and
					e.cale == identitate["cale"] and e.verificabil and
					((tuple(e.pids) == identitate["pids"] and
						identitateProceseCeas(s, e.pids) == identitate["procese"]) if actiune == "opreste" else True) and
					(not api.oprit_de_om(s, op.fel) if actiune == "opreste" else True))
				return st

			def _planifica(op, st):
				if punte._anulat or not op.ceas_admis or api.generatie() != asteptata:
					op._termina(False, "stare_schimbata")
					return False
				return super(OperatieCeas, op)._planifica(st)

			def _cu_pcsc(op):
				# This was already active: return does not install services or packages.
				pass

			def _urmatorul(op):
				if op.gata:
					return
				if not op._pasi:
					op._termina(True, op._final[0], nume=op._final[1], ramane_ales=op._ramane_ales)
					return
				fel_pas, sufix, cuvant = op._pasi.pop(0)
				if fel_pas != "script" or cuvant not in ("stop", "start"):
					op._termina(False, "stare_schimbata")
					return

				def primit(argv):
					if punte._anulat or api.generatie() != asteptata:
						op._termina(False, "stare_schimbata")
					else:
						op._fa_pasul("script", sufix, cuvant, argv)
				# argv_pregatit would adjust settings. Clock reversion uses only
				# the verified script, keeping the module configuration intact.
				op._pe_fir(lambda s: api.argv_script(s, op.fel, sufix, cuvant), primit, sufix)

			def _script_gata(op, pas, cod, iesire):
				if getattr(op.executor, "neincheiat", False):
					punte._script_neincheiat = op.executor
					op._termina(False, "ceas_script_neincheiat")
				else:
					super(OperatieCeas, op)._script_gata(pas, cod, iesire)

			def _termen(op):
				# Own executor has timeout and wait. API cannot release reservation
				# before it, otherwise a slow stop would follow a start.
				if op._pas is None:
					super(OperatieCeas, op)._termen()

			def _termina(op, ok, motiv, **extra):
				if op.gata:
					return
				if (not ok and actiune == "porneste" and getattr(op, "ceas_admis", False)
						and api.generatie() == asteptata):
					# Temporary stop does not become a permanent manual stop
					# when return fails. Initial intent remains: module was started.
					api.tine_minte_oprirea({"ok": True, "fel": op.fel, "motiv": "pornit"}, op.sistem)
				if ok and motiv in ("pornit", "ruleaza_deja"):
					api.tine_minte_oprirea({"ok": True, "fel": op.fel, "motiv": "pornit"}, op.sistem)
					motiv = "ceas_pornit"
				elif motiv == "nu_a_pornit":
					# No automatic library installation or other relaunch.
					motiv = "ceas_nu_a_pornit"
				super(OperatieCeas, op)._termina(ok, motiv, **extra)

		def rezultat(r):
			self._operatia = None
			r = dict(r)
			r["generatie"] = api.generatie()
			gata(r)

		semn = self._constructie = object()
		ceas_constructie = [None]

		def expirat():
			if self._constructie is not semn:
				return
			self._constructie = None
			self.cititor.opreste()
			gata({"ok": False, "motiv": "stare_schimbata"})

		def construit(op, eroare):
			if self._constructie is not semn:
				return
			self._constructie = None
			ceas_constructie[0].opreste()
			if eroare is not None:
				gata({"ok": False, "motiv": "necunoscut"})
			elif self._anulat or api.generatie() != asteptata or api.in_curs() is not None:
				gata({"ok": False, "motiv": "stare_schimbata"})
			else:
				self._operatia = op
				op.porneste()
		ceas_constructie[0] = (self.temporizator or api.Temporizator)(LIMITA_CITIRE_MODUL_S, expirat)
		if not self.cititor.porneste(lambda: OperatieCeas(actiune, fel=identitate["fel"],
				sufix=identitate["sufix"], sistem=sistem, la_final=rezultat,
				executor=self.executor or ExecutorModulCeas(), temporizator=self.temporizator,
				limita=20), construit):
			self._constructie = None
			ceas_constructie[0].opreste()
			gata({"ok": False, "motiv": "ocupat"})


class Executor(object):
	"""start(argv, la_final) -> object with stop(); la_final(code) comes on thread enigma2. No command interpreter."""

	def porneste(self, argv, la_final):
		from enigma import eConsoleAppContainer
		c = eConsoleAppContainer()

		iesire = [""]

		def date(text):
			if isinstance(text, bytes):
				text = text.decode("ascii", "replace")
			iesire[0] = (iesire[0] + text)[-8192:]

		def inchis(cod):
			del c.appClosed[:]
			del c.dataAvail[:]
			la_final(cod, abatereNtp(iesire[0]))

		c.dataAvail.append(date)
		c.appClosed.append(inchis)
		if c.execute(*argv):
			del c.appClosed[:]
			del c.dataAvail[:]
			return None
		return c


def _timerEnigma():
	from enigma import eTimer
	return eTimer()


def _handler():
	try:
		from enigma import eDVBLocalTimeHandler
		return eDVBLocalTimeHandler.getInstance()
	except Exception:
		return None


def stareOra(h):
	"""Time state from C++ (UNKNOWN .. SIGURA_RTC) or None when it cannot be determined."""
	if h is None:
		return None
	try:
		cod = int(h.hdsTimeState())
		return cod if 0 <= cod < len(NUME_STARI) else None
	except Exception:
		return None


def oraSigura(h):
	"""Is time reliable (NTP, two transponders, or RTC)? No response from C++: no (nothing is written)."""
	cod = stareOra(h)
	if cod is not None:
		return cod >= SIGURA_INTERNET
	try:
		return h is not None and bool(h.hdsTimeConfirmed())
	except Exception:
		return False


_lacatOrdine = threading.Lock()
_lacatSalvare = threading.Lock()
_serieSalvare = 0
_ultimeleSalvari = {}
_cereriSalvare = {}
_salvareInCurs = False


def _ordineSalvare():
	global _serieSalvare
	with _lacatOrdine:
		_serieSalvare += 1
		return _serieSalvare


def salveazaOraSigura(acum=None, cale_ceas=None, cale_sigura=None, _ordine=None):
	"""Current time, known safe, in fake-hwclock (boot clock) and in CALE_ORA_SIGURA (C++ lower bound
	at boot), both "forced". Returns (written, reason)."""
	acum = time.time() if acum is None else acum
	cheie = (cale_ceas or CALE_FAKE_HWCLOCK, cale_sigura or CALE_ORA_SIGURA)
	ordine = _ordineSalvare() if _ordine is None else _ordine
	with _lacatSalvare:
		if ordine < _ultimeleSalvari.get(cheie, -1):
			return True, "inlocuita de o salvare mai noua"
		if cheie not in _ultimeleSalvari and len(_ultimeleSalvari) >= 64:
			_ultimeleSalvari.pop(next(iter(_ultimeleSalvari)))
		_ultimeleSalvari[cheie] = ordine
		scris1, motiv1 = salveazaCeas(acum, cheie[0], forteaza=True)
		scris2, motiv2 = salveazaCeas(acum, cheie[1], forteaza=True)
		if scris1 and scris2:
			return True, motiv1
		return False, motiv1 if not scris1 else motiv2


def salveazaOraInFundal(acum, cale_ceas, cale_sigura):
	"""A single active write; repeated requests keep the last confirmed time."""
	global _serieSalvare, _salvareInCurs
	cheie = (cale_ceas, cale_sigura)
	with _lacatOrdine:
		if cheie not in _cereriSalvare and len(_cereriSalvare) >= 8:
			return False
		_serieSalvare += 1
		_cereriSalvare[cheie] = (acum, _serieSalvare)
		if not _salvareInCurs:
			_salvareInCurs = True
			try:
				_thread.start_new_thread(_scrieOreleInFundal, ())
			except Exception:
				_salvareInCurs = False
				return False
	return True


def _scrieOreleInFundal():
	global _salvareInCurs
	while True:
		with _lacatOrdine:
			if not _cereriSalvare:
				_salvareInCurs = False
				return
			cheie = next(iter(_cereriSalvare))
			acum, ordine = _cereriSalvare.pop(cheie)
		try:
			scris, motiv = salveazaOraSigura(acum, *cheie, _ordine=ordine)
			if not scris:
				_jurnal("salvarea pe fir: fake-hwclock nesalvat: %s" % motiv)
		except Exception as eroare:
			_jurnal("salvarea pe fir: %s" % type(eroare).__name__)


_salvareOprire = [None]


def salveazaLaOprire(acum=None, cale_ceas=None, cale_sigura=None, suport=None):
	"""Final save has timeout; old files remain until atomic replacement."""
	import threading
	suport = _salvareOprire if suport is None else suport
	stare = suport[0]
	if stare is None:
		# Time status and its value are already read on the interface thread.
		argumente = (time.time() if acum is None else acum, cale_ceas, cale_sigura)
		rezultat = [False]

		def scrie():
			try:
				scris, motiv = salveazaOraSigura(*argumente)
				rezultat[0] = scris
				if not scris:
					_jurnal("la oprire: fake-hwclock nesalvat: %s" % motiv)
			except Exception as e:
				_jurnal("la oprire: salvarea ceasului: %r" % (e,))

		fir = threading.Thread(target=scrie, name="HdsCeas-oprire", daemon=True)
		try:
			fir.start()
		except RuntimeError as e:
			_jurnal("la oprire: firul salvarii ceasului nu a pornit: %s" % e)
			return False
		stare = (fir, rezultat)
		suport[0] = stare
	fir, rezultat = stare
	fir.join(SALVARE_OPRIRE_S)
	if fir.is_alive():
		_jurnal("la oprire: discul inca asteapta salvarea ceasului dupa %.1f s; continua inchiderea" % SALVARE_OPRIRE_S)
	return rezultat[0]


# ---------------------------------------------------------------- sudden shutdown before (point 7 in header)

PRAG_REPORNIRE_PLACA_S = 120     # watchdog (60 s without feeding) plus boot until kernel
_LUNI = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def citesteUptime(cale="/proc/uptime"):
	"""Seconds from kernel boot or None."""
	try:
		with open(cale) as f:
			return float(f.read().split()[0])
	except (IOError, OSError, ValueError, IndexError):
		return None


def oraIso(text):
	"""2026-11-17T14:00:49Z (interface lines, UTC) -> seconds, or None."""
	try:
		return calendar.timegm(time.strptime((text or "").strip(), "%Y-%m-%dT%H:%M:%SZ"))
	except (ValueError, OverflowError):
		return None


def oraSyslog(text, acum):
	"""Nov 17 15:00:53 (system log: local time, no year) -> seconds, or None. Year of current; last year when it would
	come out later than one day from now (December shutdown, reliable time in January)."""
	m = re.match(r"^([A-Z][a-z]{2}) +(\d{1,2}) (\d\d):(\d\d):(\d\d)$", (text or "").strip())
	if not m or m.group(1) not in _LUNI:
		return None
	luna = _LUNI.index(m.group(1)) + 1
	an = time.localtime(acum).tm_year
	for a in (an, an - 1):
		try:
			t = time.mktime((a, luna, int(m.group(2)), int(m.group(3)), int(m.group(4)), int(m.group(5)), 0, 0, -1))
		except (ValueError, OverflowError):
			return None
		if t <= acum + 86400:
			return t
	return None


def citesteSemnOprire(cale):
	"""hds-jurnal mark (key=value lines: interface=, messages=) as dictionary, or None when missing."""
	try:
		with open(cale) as f:
			text = f.read(4096)
	except (IOError, OSError):
		return None
	d = {}
	for rand in text.splitlines():
		if "=" in rand:
			k, v = rand.split("=", 1)
			d[k.strip()] = v.strip()
	return d


def randOprireBrusca(acum, uptime, semn):
	"""Line text from hds-caderi.log (without the leading time) or None when it cannot be calculated. now = safe
	time, uptime = kernel seconds, sign = citesteSemnOprire."""
	if not semn or uptime is None or uptime < 0:
		return None
	interfata = oraIso(semn.get("interfata"))
	messages = oraSyslog(semn.get("messages"), acum)
	ultime = [t for t in (interfata, messages) if t is not None]
	if not ultime:
		return None
	ultim = max(ultime)
	pornire = acum - uptime
	pauza = int(round(pornire - ultim))
	surse = []
	if interfata is not None:
		surse.append("interfata %s UTC" % time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(interfata)))
	if messages is not None:
		surse.append("jurnalul sistemului %s UTC" % time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(messages)))
	# only a hint: last mark time can be up to ~30 s before shutdown (lines not yet written to disk)
	if pauza < 0:
		fel = "ora ultimului semn e dupa pornire, deci ceasul de atunci mergea inainte: pauza nu se poate socoti"
	elif pauza <= PRAG_REPORNIRE_PLACA_S:
		fel = ("indiciu: se potriveste cu o repornire a placii (ceasul de garda, nucleul sau o repornire ceruta fara oprirea "
			"curata)")
	else:
		fel = ("indiciu: mai lung decat o repornire a placii, deci mai degraba curentul oprit, butonul de pornire sau o "
			"pornire oprita inainte de nucleu")
	return ("oprirea brusca de dinainte: %d s fara nucleu pornit, de la ultimul semn de viata (%s) pana la pornirea "
		"nucleului (%s UTC = ora sigura de acum minus uptime %d s; daca ceasul de atunci era in urma, pauza e mai mica); %s"
		% (pauza, ", ".join(surse), time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(pornire)), int(uptime), fel))


def scrieOprireBrusca(acum, semn=SEMN_OPRIRE_BRUSCA, caderi=CADERI, uptime=citesteUptime):
	"""At first reliable time after boot: if hds-jurnal left the abrupt shutdown mark, the line in hds-caderi.log
	and mark deleted (only once, and when it cannot be calculated). Returns written text or None."""
	d = citesteSemnOprire(semn)
	if d is None:
		return None
	text = randOprireBrusca(acum, uptime(), d)
	try:
		os.remove(semn)
	except OSError:
		pass
	if not text:
		return None
	with open(caderi, "a") as f:
		f.write("%s %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(acum)), text))
	return text


class Sincronizator(object):
	def __init__(self, fabrica_timer=None, executor=None, mono=None, perete=None, handler=None, cale_ceas=None,
			exista=None, config=None, cale_sigura=None, citeste_data_https=None, pune_ceas=None, fir=None, pe_fir=None, modul=None):
		# third source (HTTPS): request (on thread), clock shift, thread, and return on enigma2 thread
		self.citeste_data_https = citeste_data_https or citesteDataHttps
		self.pune_ceas = pune_ceas or puneCeas
		self.fir = fir or _firNou
		self.pe_fir = pe_fir or _peFirulPrincipal
		self.https_in_curs = False
		self._inchis = False
		self._ntp_semn = None
		self._ntp_neincheiat = None
		self._ntp_pid_asteptat = -1
		self._dupa_inchidere = []
		self._asteapta_pornirea = []
		self.timerPornire = (fabrica_timer or _timerEnigma)()
		self.timerPornire.callback.append(self._elibereazaPornirea)
		self._coordonare = None
		self._corectie_neconfirmata = False
		self._modul = modul
		self.timerModul = (fabrica_timer or _timerEnigma)()
		self.timerModul.callback.append(self._pasModul)
		# previous abrupt shutdown (point 7 from header); paths and uptime change only in tests
		self.semn_oprire = SEMN_OPRIRE_BRUSCA
		self.caderi = CADERI
		self.uptime = citesteUptime
		self.https = {"rezultat": "niciuna", "ora": 0, "program": PROGRAM_HTTPS, "server": GAZDA_HTTPS, "pas_s": 0.0,
			"motiv": "", "detaliu": "", "mutat": False}
		self.fabrica_timer = fabrica_timer or _timerEnigma
		self.executor = executor or Executor()
		self.mono = mono or time.monotonic
		self.perete = perete or time.time
		self._handler = handler
		self.cale_ceas = cale_ceas or CALE_FAKE_HWCLOCK
		# next to fake-hwclock (on receiver: /etc/hds-ora-sigura.data, CALE_ORA_SIGURA)
		self.cale_sigura = cale_sigura or os.path.join(os.path.dirname(self.cale_ceas) or ".",
			os.path.basename(CALE_ORA_SIGURA))
		self.exista = exista
		self._cfg = config
		self.proces = None
		self.inceput = None          # (wall, mono) at process startup
		self.expirat = False
		self.esecuri = 0
		self.ntp_reusit_mono = None
		self.dvb_pornit = None
		self.stare_vazuta = None     # last seen time status (for immediate save upon switching to reliable time)
		self.nesalvat_scris = None   # status for which "unsaved" was already written to log
		self.in_confirmare = False
		self.ultima = {"rezultat": "niciuna", "ora": 0, "server": "", "program": "", "pas_s": 0.0, "motiv": ""}
		self.ora_buna = None         # (time, monotonic): last Internet time found (NTP, HTTPS), point 8 from head
		self.de_verificat = None     # "ntp" / "https": move to verify again after VERIFICARE_MS
		self.mutat_de_cpp = False    # C++ moved clock (m_timeUpdated) while NTP running: offset can no longer be anchored
		self.timerVerificare = self.fabrica_timer()
		self.timerVerificare.callback.append(self._verificaMutarea)
		self.timerNtp = self.fabrica_timer()
		self.timerNtp.callback.append(self.sincronizeaza)
		self.timerLimita = self.fabrica_timer()
		self.timerLimita.callback.append(self._limita)
		self.timerSalvare = self.fabrica_timer()
		self.timerSalvare.callback.append(self._salvarePeriodica)
		self.timerSursa = self.fabrica_timer()
		self.timerSursa.callback.append(self.aplicaSursa)
		self.timerSursa.callback.append(self.verificaStare)

	# ---- settings ----

	def cfg(self):
		return self._cfg if self._cfg is not None else _config()

	def mod(self):
		v = self.cfg().sync_mode.value
		return v if v in MODURI else MOD_IMPLICIT

	def server(self):
		if bool(getattr(getattr(self.cfg(), "ntp_tara", None), "value", False)):
			return serverTara(taraNtp())
		return (self.cfg().ntp_server.value or "").strip()

	def serverIncercare(self):
		"""Server of the current attempt: the chosen one; after consecutive failures, one by one and SERVERE_REZERVA (excluding the chosen one),
		then the chosen one again. After a success (failures = 0) the chosen one again. No new settings: the user sees their chosen server as before."""
		ales = self.server()
		lista = [ales] + [x for x in SERVERE_REZERVA if x != ales]
		return lista[self.esecuri % len(lista)]

	def handler(self):
		return self._handler if self._handler is not None else _handler()

	# ---- startup ----

	def porneste(self):
		c = self.cfg()
		try:
			c.sync_mode.addNotifier(self._modSchimbat, initial_call=False)
			c.ntp_server.addNotifier(self._serverSchimbat, initial_call=False)
			if hasattr(c, "ntp_tara"):
				c.ntp_tara.addNotifier(self._serverSchimbat, initial_call=False)
		except (AttributeError, TypeError):
			pass
		self.aplicaSursa()
		if self.mod() in ("auto", "ntp"):
			r = oraPornirii(mono=self.mono(), perete=self.perete())
			if r is not None:
				h = self.handler()
				if h is not None and hasattr(h, "hdsConfirmTime"):
					h.hdsConfirmTime()
				if r["sursa"] == "ntp":
					self.ntp_reusit_mono = self.mono()
					self._rezultat("reusit", self.server(), "ntpd", "")
				else:
					self._rezultatHttps("reusit")
				self.aplicaSursa()
			self.timerNtp.start((VERIFICARE_PORNIRE_S if r is not None else PRIMA_INCERCARE_S) * 1000, True)
		self.timerSalvare.start(SALVARE_S * 1000, False)
		# in "auto", transponder time starts by itself when NTP is no longer fresh; also here, time status (reserve
		# for the signal below)
		self.timerSursa.start(10 * 60 * 1000, False)
		# switch to reliable time (two transponders, NTP) is saved immediately: C++ sends m_timeUpdated
		h = self.handler()
		try:
			h.m_timeUpdated.get().append(self._laOraNoua)
		except Exception as e:
			_jurnal("m_timeUpdated: %r" % (e,))
		self.verificaStare()
		# At boot we do not wait for UDP expiration to also try HTTPS time.
		self._dupaEsecNtp()
		_jurnal("pornit: sursa %s, server %s, ora %s" % (self.mod(), self.server(), self.numeStare()))

	def _modSchimbat(self, element=None):
		self.aplicaSursa()
		self.timerNtp.stop()
		if self.mod() in ("auto", "ntp") and self.proces is None:
			self.timerNtp.start(1000, True)

	def _serverSchimbat(self, element=None):
		self._modSchimbat()

	def ntpProaspat(self):
		return self.ntp_reusit_mono is not None and self.mono() - self.ntp_reusit_mono < NTP_RECENT_S

	def aplicaSursa(self):
		"""Transponder time: enabled in "dvb", disabled in "ntp"; in "auto" enabled as long as NTP has not succeeded recently."""
		mod = self.mod()
		dvb = mod == "dvb" or (mod == "auto" and not self.ntpProaspat())
		h = self.handler()
		if h is not None:
			try:
				h.setUseDVBTime(dvb)
			except Exception as e:
				_jurnal("setUseDVBTime: %r" % (e,))
		if dvb != self.dvb_pornit:
			_jurnal("ora din transponder %s" % ("pornita" if dvb else "oprita"))
		self.dvb_pornit = dvb

	# ---- NTP ----

	def inCurs(self):
		return self.proces is not None or (self._coordonare is not None and not self._urmareInAsteptare())

	def _urmareInAsteptare(self):
		"""The CSC module remedy started after a CEA verdict (point 8) that still only waits for its first clock check:
		nothing runs yet, so it does not count as "in progress" and a new synchronisation replaces it."""
		c = self._coordonare
		return c is not None and bool(c.get("urmare")) and c.get("faza") == "verifica"

	def sincronizeaza(self, _reluare=False):
		"""An NTP attempt now (and from "Sync now"). Returns (started, message)."""
		if self._inchis:
			return False, _("Sincronizarea a fost anulată.")
		if self._ntp_neincheiat is not None:
			# kill() closes pipes; only waitpid of this child confirms exit.
			iesit = False
			if self._ntp_pid_asteptat > 0:
				try:
					iesit = os.waitpid(self._ntp_pid_asteptat, getattr(os, "WNOHANG", 1))[0] > 0
				except ChildProcessError:
					iesit = True
				except (OSError, AttributeError):
					pass
			if not iesit:
				return False, _("Programul NTP nu a pornit.")
			self._ntp_neincheiat = None
		if not _reluare and self._urmareInAsteptare():
			# the follow-up has not touched the module yet; this attempt gives its own verdict (and follow-up)
			self.timerModul.stop()
			self._coordonare = None
			_jurnal("coordonarea modulului cu NTP: urmarea lasata, incepe o sincronizare noua")
		if self.proces is not None or (self._coordonare is not None and not _reluare):
			return True, _("Sincronizarea este deja în curs.")
		if self.mod() == "dvb":
			return False, _("Sursa aleasă este numai transponderul: ora se ia la acordul pe un canal.")
		if not serverValid(self.server()):
			self._rezultat("esuat", self.server(), "", _("Numele serverului NTP nu este valid."))
			return False, self.ultima["motiv"]
		server = self.serverIncercare()
		argv = comandaNtp(server, self.exista)
		if argv is None:
			self._rezultat("esuat", server, "", _("Imaginea nu are niciun program NTP (ntpdate sau ntpd)."))
			if not _reluare:
				self._programeaza(False)
				self._dupaEsecNtp()
			return False, self.ultima["motiv"]
		self.timerNtp.stop()
		self.expirat = False
		self.mutat_de_cpp = False
		self.inceput = (self.perete(), self.mono(), server, os.path.basename(argv[0]))
		semn = self._ntp_semn = object()
		try:
			proces = self.executor.porneste(argv, lambda cod, dovada=None: self._laSfarsit(cod, dovada, semn))
		except Exception as e:
			_jurnal("pornirea NTP: %s" % type(e).__name__)
			proces = None
		# Even artificial executors can finish right from start().
		if self._ntp_semn is not semn:
			return True, _("Se sincronizează ora cu %s.") % server
		if proces is None:
			self._ntp_semn = None
			self.inceput = None
			self._rezultat("esuat", server, os.path.basename(argv[0]), _("Programul NTP nu a pornit."))
			if not _reluare:
				self._programeaza(False)
				self._dupaEsecNtp()
			return False, self.ultima["motiv"]
		self.proces = proces
		self.timerLimita.start(TIMP_MAXIM_NTP_S * 1000, True)
		return True, _("Se sincronizează ora cu %s.") % server

	def _limita(self):
		"""The NTP process passed TIMP_MAXIM_NTP_S (net: ntpd -q from BusyBox exits by itself after 10 s, ntpdate after -t).
		eConsoleAppContainer.kill() (lib/base/console.cpp) closes pipes before the process exits, so it never sends appClosed
		and does not perform waitpid (zombie process): it would remain "in progress" forever, without retries. Therefore:
		  1. SIGKILL directly to process (its group, as in console.cpp), with pipes open: pipes close, container
		     does waitpid and sends appClosed, and _atEnd runs on the usual path (no zombies);
		  2. if appClosed does not arrive in 5 s (or pid is unknown), kill() on container and _atEnd(-1) called from
		here. A delayed appClosed after step 2 does nothing (_atEnd exits when start is None)."""
		if self.proces is None:
			return
		if not self.expirat:
			self.expirat = True
			try:
				pid = int(self.proces.getPID())
			except Exception:
				pid = -1
			if pid > 0:
				import signal
				sigkill = getattr(signal, "SIGKILL", 9)
				try:
					os.killpg(pid, sigkill)
				except (OSError, AttributeError):
					try:
						os.kill(pid, sigkill)
					except OSError as e:
						_jurnal("SIGKILL procesului NTP %d: %s" % (pid, e))
				self.timerLimita.start(5000, True)
				return
		try:
			self._ntp_pid_asteptat = int(self.proces.getPID())
		except Exception:
			self._ntp_pid_asteptat = -1
		try:
			self.proces.kill()
		except Exception as e:
			_jurnal("oprirea procesului NTP: %r" % (e,))
		# Container closes pipes without appClosed. We do not authorize another NTP
		# until process exit confirmation; an old result does not belong to a new request.
		self._ntp_neincheiat = self._ntp_semn
		self._laSfarsit(-1)

	def _laSfarsit(self, cod, dovada=None, semn=None):
		if semn is not None and semn is not self._ntp_semn:
			if semn is self._ntp_neincheiat:
				self._ntp_neincheiat = None
			return
		self._ntp_semn = None
		self.timerLimita.stop()
		self.proces = None
		inceput = self.inceput
		self.inceput = None
		if inceput is None:
			return
		p0, m0, server, program = inceput
		pas = (self.perete() - p0) - (self.mono() - m0)
		if isinstance(dovada, str):
			# an executor that hands over the raw program output instead of the offset (the Executor gives the number)
			dovada = abatereNtp(dovada)
		if dovada is not None and not (isinstance(dovada, (int, float)) and math.isfinite(dovada)):
			dovada = None
		if self._inchis and self._coordonare is None:
			self._inchidereGata()
			return
		c = self._coordonare
		if c is not None and c.get("faza") == "ntp":
			c["final"] = (cod, inceput, pas)
			c["faza"] = "restabileste"
			if cod == 0 and not self.expirat:
				acum = self.mono()
				if dovada is not None:
					# point 8: the anchor is the NTP time, so a step undone again (Broadcom) is not taken as stable
					c["ora"] = (p0 + dovada + (acum - m0), acum)
					c["ancora"] = c["ora"]
				# a retry that announces no step still has to agree with the first NTP time, not with whatever the clock says now
				if not self._oraStabila(c):
					self._esecModul(c, "ceasul nu corespunde NTP dupa oprire")
					return
			else:
				c["eroare"] = "NTP nereusit"
			self._restabilesteModul(c)
			return
		if cod == 0 and not self.expirat and self.mutat_de_cpp:
			# Point 8: transponder time moved clock (or attempted: m_timeUpdated also after cancelled move) while
			# ntpd running, so offset no longer relative to clock at process start. No result, no confirmation,
			# no save: server responded, so transponder time stops and NTP resumes after one second.
			self.ntp_reusit_mono = self.mono()
			self.aplicaSursa()
			_jurnal("NTP (%s, %s): ora din transponder a mutat ceasul cat rula ntpd; reiau sincronizarea" % (server, program))
			self.timerNtp.start(1000, True)
			return
		if dovada is None:
			corectie = pas
			if cod == 0 and not self.expirat and corectie < -PRAG_MODUL_S:
				self._corectie_neconfirmata = True
				# Program offset remains proof even if another process already canceled the step.
				acum = self.mono()
				ancora = self.perete()
				# the offline deadline covers only the NTP request; the steps from here have their own and release the waiters
				self.timerPornire.stop()
				self._coordonare = {"faza": "verifica", "ancora": (ancora, acum),
					"final": (cod, inceput, corectie), "oprit": False}
				self.timerModul.start(VERIFICARE_MODUL_MS, True)
				return
			self._finalNtp(cod, inceput, pas)
			return
		# point 8 with the CSC proof: the NTP time is known (clock at process start + offset + elapsed), so the verdict
		# and the good time are given now; a large backward step also gets the CSC module remedy, as a follow-up
		acum = self.mono()
		ora = (p0 + dovada + (acum - m0), acum) if cod == 0 and not self.expirat else None
		urmare = (ora is not None and dovada < -PRAG_MODUL_S and not self._inchis and self._coordonare is None and
			self.mod() != "dvb")
		self._finalNtp(cod, inceput, pas, ora=ora, offset=dovada, elibereaza=not urmare)
		if urmare and self._coordonare is None and self.proces is None:
			self.timerPornire.stop()
			self._coordonare = {"faza": "verifica", "ancora": ora, "final": (cod, inceput, dovada), "oprit": False,
				"urmare": True}
			self.timerModul.start(VERIFICARE_MODUL_MS, True)
		elif urmare:
			self._elibereazaPornirea()

	def _finalNtp(self, cod, inceput, pas, ora=None, offset=None, elibereaza=True):
		"""ora: (NTP time, monotonic at that time) when the program's offset is known (point 8), else None (as before:
		the clock is the good time)."""
		p0, m0, server, program = inceput

		if cod == 0 and not self.expirat:
			self._corectie_neconfirmata = False
			# Point 8: NTP time from program output mapped to monotonic. No offset (clock was good, nothing to move): as
			# before, clock is good time.
			ora_acum = None
			mutat = True
			if ora is not None:
				ora_acum = ora[0] + (self.mono() - ora[1])
				self.ora_buna = (ora_acum, self.mono())
				mutat = abs(ora_acum - self.perete()) <= PRAG_MUTARE_S
			else:
				self.ora_buna = None
			self.ntp_reusit_mono = self.mono()     # Server responded: transponder time stays stopped and unmoved
			if mutat:
				self._rezultat("reusit", server, program, "", pas)
			else:
				self._rezultat("esuat", server, program, _motivHttps("ceas"), pas)
			h = self.handler()
			self._confirma(h, ora_acum, mutat)
			# NTP time is safe: fake-hwclock and safe time saved, "forced" (good time, not lagging clock)
			self._salveazaSigur("NTP")
			self.stare_vazuta = stareOra(h)
			self._reprogrameazaImport()
			self._oprireBrusca()
			self.aplicaSursa()
			if mutat:
				_jurnal("NTP reusit (%s, %s), ceasul mutat cu %.1f s" % (server, program, pas if abs(pas) >= 0.05 else 0.0))
				if offset is not None and abs(offset) > PRAG_MUTARE_S:
					self._verificaDupa("ntp")
			else:
				_jurnal(self._textNemutat("NTP (%s, %s)" % (server, program), ora_acum))
			self._programeaza(True)
			# internet works: timezone via internet, if not yet found at boot (once per boot, only as long as human hasn't
			# chosen it; Components/HdsFusTara.py)
			try:
				from Components import HdsFusTara
				HdsFusTara.dupaNtp()
			except Exception as e:
				_jurnal("fusul dupa NTP: %r" % (e,))
			# and antenna location via internet, if not found at boot (Components/HdsLoculInternet.py, LOC2)
			try:
				from Components import HdsLoculInternet
				HdsLoculInternet.dupaNtp()
			except Exception as e:
				_jurnal("locul dupa NTP: %r" % (e,))
		else:
			fara_raspuns = cod == COD_NTP_FARA_RASPUNS and program == "ntpd"
			if self.expirat or fara_raspuns:
				motiv = _("Serverul nu a răspuns în %d de secunde (fără rețea sau fără acces la Internet).") % (
					TIMP_MAXIM_NTP_S if self.expirat else NTP_FARA_RASPUNS_S)
			else:
				motiv = _("Programul NTP a ieșit cu codul %s.") % cod
			self._rezultat("esuat", server, program, motiv)
			_jurnal("NTP nereusit (%s, %s): %s" % (server, program, "timp depasit" if self.expirat else
				("fara raspuns in %d s (cod %s)" % (NTP_FARA_RASPUNS_S, cod) if fara_raspuns else "cod %s" % cod)))
			self._programeaza(False)
			self._dupaEsecNtp()

		if elibereaza:
			self._elibereazaPornirea()

	def _oraStabila(self, c):
		ora, mono = c["ancora"]
		return abs(self.perete() - (ora + self.mono() - mono)) <= TOLERANTA_MODUL_S

	def _esecModul(self, c, motiv):
		if self._coordonare is not c:
			return
		_jurnal("coordonarea modulului cu NTP: %s" % motiv)
		c["final"] = (-1, c["final"][1], c["final"][2])
		c["eroare"] = motiv
		if not c.get("urmare"):
			# a follow-up keeps the verdict of its NTP (point 8): the server did answer
			self.ntp_reusit_mono = None
			self.aplicaSursa()
		if c.get("oprit") and c.get("faza") != "porneste":
			self._restabilesteModul(c)
		else:
			self._incheieModul(c)

	def _incheieModul(self, c):
		if self._coordonare is not c:
			return
		self.timerModul.stop()
		self._coordonare = None
		cod, inceput, pas = c["final"]
		if self._inchis:
			self._inchidereGata()
			return
		if c.get("urmare") and (c.get("eroare") or c.get("faza") == "verifica"):
			# follow-up of a point 8 verdict: the clock stayed (first check), or the module remedy failed. The verdict,
			# ora_buna and the saved good time stay; only the next attempt is planned.
			if c.get("eroare"):
				_jurnal("coordonarea modulului cu NTP: ramane rezultatul NTP de dinainte (%s)" % self.ultima.get("rezultat"))
			self._programeaza(True)
			self._elibereazaPornirea()
			return
		self._finalNtp(cod, inceput, pas, ora=c.get("ora"))
		if c.get("eroare"):
			self.ultima["motiv"] = _("Corecția orei sau revenirea modulului nu a putut fi confirmată.")

	def _pasModul(self):
		c = self._coordonare
		if c is None:
			return
		faza = c["faza"]
		if faza == "verifica":
			if self._oraStabila(c):
				self._incheieModul(c)
				return
			try:
				if self._modul is None:
					self._modul = ModulPentruCeas()
				c["faza"] = "citeste"
				self.timerModul.start(LIMITA_CITIRE_MODUL_S * 1000, True)
				self._modul.citeste(lambda r: self._modulCitit(c, r))
			except Exception as e:
				self._esecModul(c, type(e).__name__)
		elif faza == "citeste":
			self._modul.anuleazaCitirea()
			self._esecModul(c, "termen citire")
		elif faza == "verifica_final":
			if not self._oraStabila(c):
				self._esecModul(c, "ceasul a revenit dupa pornire")
			else:
				self._incheieModul(c)

	def _modulCitit(self, c, identitate):
		if self._coordonare is not c or c["faza"] != "citeste":
			return
		self.timerModul.stop()
		if not identitate or self._inchis or self.mod() == "dvb":
			self._esecModul(c, "modul absent, ocupat sau sincronizare anulata")
			return
		c["identitate"] = dict(identitate)
		c["faza"] = "opreste"
		try:
			self._modul.operatie("opreste", c["identitate"], lambda r: self._modulOprit(c, r))
		except Exception as e:
			self._esecModul(c, type(e).__name__)

	def _modulOprit(self, c, r):
		if self._coordonare is not c or c["faza"] != "opreste":
			return
		if r.get("generatie") is not None:
			c["identitate"]["generatie"] = r["generatie"]
		# Even a failed stop might have partially halted the module. Reverting
		# revalidates the choice and the lack of process via the same API.
		c["oprit"] = r.get("motiv") != "stare_schimbata"
		if not r.get("ok") or self._inchis or self.mod() == "dvb":
			self._esecModul(c, "oprire nereusita sau anulare")
			return
		c["faza"] = "ntp"
		pornit, mesaj = self.sincronizeaza(_reluare=True)
		if not pornit:
			self._esecModul(c, "NTP nu a pornit")

	def _restabilesteModul(self, c):
		if self._coordonare is not c:
			return
		c["faza"] = "porneste"
		try:
			self._modul.operatie("porneste", c["identitate"], lambda r: self._modulPornit(c, r))
		except Exception as e:
			self._esecModul(c, type(e).__name__)

	def _modulPornit(self, c, r):
		if self._coordonare is not c or c["faza"] != "porneste":
			return
		c["oprit"] = False
		if not r.get("ok"):
			if hasattr(self._modul, "curataOprireaProprie"):
				identitate = dict(c["identitate"])
				if r.get("generatie") is not None:
					identitate["generatie"] = r["generatie"]
				self._modul.curataOprireaProprie(identitate)
			self._esecModul(c, "revenire neconfirmata: %s" % r.get("motiv"))
		elif c.get("eroare") or self._inchis:
			self._incheieModul(c)
		else:
			c["faza"] = "verifica_final"
			self.timerModul.start(VERIFICARE_MODUL_MS, True)


	def inainteDePornireaModulului(self, gata):
		"""Hook for auto-start: asynchronous wait, including offline."""
		if self._inchis:
			return False
		# Join a running correction even when a synchronisation succeeded recently (the follow-up of point 8 too, which inCurs
		# does not count while it only waits for its first check). After a failed attempt the clock has its own retry planned.
		lucreaza = self.proces is not None or self._coordonare is not None
		if self.mod() == "dvb" or (not lucreaza and (self.ntpProaspat() or self.ultima["rezultat"] == "esuat")):
			gata()
			return True
		prima = not self._asteapta_pornirea
		self._asteapta_pornirea.append(gata)
		if prima and self._coordonare is None:
			self.timerPornire.start((TIMP_MAXIM_NTP_S + 5) * 1000, True)
		if not lucreaza:
			pornit, mesaj = self.sincronizeaza()
			if not pornit:
				self._elibereazaPornirea()
		return True

	def _elibereazaPornirea(self):
		self.timerPornire.stop()
		asteptatori, self._asteapta_pornirea = self._asteapta_pornirea, []
		if not self._inchis:
			for gata in asteptatori:
				try:
					gata()
				except Exception as e:
					_jurnal("pornirea dupa ceas: %s" % type(e).__name__)

	def pregatesteOprirea(self, gata=None):
		"""Called BEFORE quitMainloop; compensation still needs the GUI loop. done()
		comes after checking the revert (or after cancellation by user choice).
		"""
		self._inchis = True
		self.timerNtp.stop()
		self.timerPornire.stop()
		self._asteapta_pornirea = []
		if gata is not None:
			self._dupa_inchidere.append(gata)
		c = self._coordonare
		if c is None:
			if self.proces is not None:
				self._limita()
			else:
				self._inchidereGata()
			return
		if c["faza"] == "opreste" and hasattr(self._modul, "anuleazaOprirea"):
			self._modul.anuleazaOprirea()
		if c["faza"] == "ntp":
			self._limita()
		elif c["faza"] in ("verifica", "citeste", "verifica_final"):
			if c["faza"] == "citeste":
				self._modul.anuleazaCitirea()
			self._incheieModul(c)

	def _inchidereGata(self):
		if self._coordonare is not None or self.proces is not None:
			return
		asteptatori, self._dupa_inchidere = self._dupa_inchidere, []
		for gata in asteptatori:
			try:
				gata()
			except Exception as e:
				_jurnal("inchiderea dupa ceas: %s" % type(e).__name__)


	# ---- third source: time via HTTPS from our server (point 6 in header) ----

	def _dupaEsecNtp(self):
		"""After a failed NTP attempt: a HEAD request on a thread, only while time is not secure, source is "auto" or "ntp" and
		none is already running. -> True if it started it."""
		if self._inchis or self._corectie_neconfirmata or self._coordonare is not None or self.mod() not in ("auto", "ntp") or self.https_in_curs or self.oraSigura():
			return False
		self.https_in_curs = True
		citeste = self.citeste_data_https

		def lucru():
			try:
				r = citeste()
			except Exception as e:
				r = {"ok": False, "cod": "retea", "detaliu": "%s: %s" % (type(e).__name__, e)}
			try:
				self.pe_fir(lambda: self._dupaHttps(r))
			except Exception as e:
				self.https_in_curs = False
				_jurnal("ora prin HTTPS: intoarcerea pe firul enigma2: %r" % (e,))

		try:
			self.fir(lucru)
		except Exception as e:
			self.https_in_curs = False
			_jurnal("ora prin HTTPS: firul nu a pornit: %r" % (e,))
			return False
		return True

	def _rezultatHttps(self, rezultat, motiv="", detaliu="", pas=0.0, mutat=False):
		self.https = {"rezultat": rezultat, "ora": self.perete(), "program": PROGRAM_HTTPS, "server": GAZDA_HTTPS,
			"pas_s": pas, "motiv": motiv, "detaliu": detaliu, "mutat": mutat}

	def _dupaHttps(self, r):
		"""On the enigma2 thread, with the HEAD request response."""
		self.https_in_curs = False
		if self._inchis or self._corectie_neconfirmata or self._coordonare is not None:
			return False
		r = r or {}
		if not r.get("ok"):
			cod = r.get("cod") or "retea"
			self._rezultatHttps("esuat", _motivHttps(cod), r.get("detaliu") or "")
			_jurnal("ora prin HTTPS (%s) nereusita: %s (%s)" % (GAZDA_HTTPS, cod, r.get("detaliu") or ""))
			return False
		# meanwhile NTP started again or time became secure (NTP, two transponders): response no longer needed (or
		# user chose only transponder in the meantime)
		if self.mod() not in ("auto", "ntp"):
			_jurnal("ora prin HTTPS lasata: sursa aleasa e numai transponderul")
			return False
		if self.proces is not None or self.oraSigura():
			_jurnal("ora prin HTTPS lasata: %s" % ("NTP lucreaza" if self.proces is not None else "ora e deja sigura"))
			return False
		ora_server = r["ora_server"] + (self.mono() - r["mono"])
		pas = ora_server - self.perete()
		mutat = abs(pas) > PRAG_HTTPS_S
		nemutat = False
		if mutat:
			try:
				self.pune_ceas(ora_server)
			except Exception as e:
				self._rezultatHttps("esuat", _motivHttps("ceas"), "%s: %s" % (type(e).__name__, e))
				_jurnal("ora prin HTTPS: ceasul nu a putut fi mutat cu %.0f s: %r" % (pas, e))
				return False
			# Point 8: move can be cancelled without error (Vu+ Solo 4K)
			self.ora_buna = (ora_server, self.mono())
			nemutat = abs(ora_server - self.perete()) > PRAG_MUTARE_S
		h = self.handler()
		self._confirma(h, ora_server if mutat else None, not nemutat)
		self._salveazaSigur("HTTPS")
		self.stare_vazuta = stareOra(h)
		self._reprogrameazaImport()
		self._oprireBrusca()
		if nemutat:
			self._rezultatHttps("esuat", _motivHttps("ceas"), pas=pas)
			_jurnal(self._textNemutat("ora prin HTTPS (%s)" % GAZDA_HTTPS, ora_server))
		elif mutat:
			self._rezultatHttps("reusit", pas=pas, mutat=True)
			_jurnal("ora prin HTTPS (%s, sursa a treia, NTP nereusit): ceasul mutat cu %.0f s (dus-intors %.2f s)" % (
				GAZDA_HTTPS, pas, r.get("dus_intors", 0.0)))
			self._verificaDupa("https")
		else:
			self._rezultatHttps("reusit", pas=pas, mutat=False)
			_jurnal("ora prin HTTPS (%s, sursa a treia, NTP nereusit): ceasul se potriveste (%.1f s, sub pragul de %d s), "
				"nemutat; ora sigura" % (GAZDA_HTTPS, pas, PRAG_HTTPS_S))
		self.aplicaSursa()
		try:
			from Components import HdsFusTara
			HdsFusTara.dupaNtp()
		except Exception as e:
			_jurnal("fusul dupa HTTPS: %r" % (e,))
		try:
			from Components import HdsLoculInternet
			HdsLoculInternet.dupaNtp()
		except Exception as e:
			_jurnal("locul dupa HTTPS: %r" % (e,))
		return True

	# ---- Clock that refuses to stay moved (point 8 from head) ----

	def _confirma(self, h, ora, mutat=True):
		"""C++ determines time is safe (Internet). With found time (NTP with offset, HTTPS moved) and binary
		knowing hdsConfirmTimeAt: C++ anchor is found time, RTC receives it when clock has stayed far from it. On older
		binary: hdsConfirmTime as before, but only when clock actually moved (else wrong time would become safe)."""
		if h is None:
			return
		self.in_confirmare = True     # m_timeUpdated comes from confirmation itself: save performed by caller, once
		try:
			if ora is not None and hasattr(h, "hdsConfirmTimeAt"):
				h.hdsConfirmTimeAt(int(ora))
			elif mutat and hasattr(h, "hdsConfirmTime"):
				h.hdsConfirmTime()
		except Exception as e:
			_jurnal("hdsConfirmTime: %r" % (e,))
		finally:
			self.in_confirmare = False

	def _oraAflata(self):
		"""(last Internet time mapped to monotonic clock; True when clock far from it: over PRAG_MUTARE_S
		plus crystal drift, 100 ppm) or (None, False)."""
		if self.ora_buna is None:
			return None, False
		ora, mono = self.ora_buna
		scurs = self.mono() - mono
		buna = ora + scurs
		return buna, abs(buna - self.perete()) > PRAG_MUTARE_S + abs(scurs) / 10000.0

	def oraBuna(self):
		"""Time to save: clock as before; when clock stayed far from last Internet time (ora_buna),
		that time: clock that wouldn't move back no longer saved as safe time."""
		buna, departe = self._oraAflata()
		return buna if departe else self.perete()

	def _textNemutat(self, sursa, ora):
		return ("%s: ora din Internet aflata, dar ceasul NU s-a mutat la ea (ramane cu %+.0f s fata de ea; pe unele receptoare, "
			"de pilda Vu+ Solo 4K, ceasul nu poate fi dat inapoi cat ruleaza); salvata ora buna, nu ceasul, pentru pornirea "
			"urmatoare" % (sursa, self.perete() - ora))

	def _verificaDupa(self, sursa):
		"""Second move check after VERIFICARE_MS: cancellation can arrive after first clock read."""
		self.de_verificat = sursa
		self.timerVerificare.start(VERIFICARE_MS, True)

	def _verificaMutarea(self):
		sursa, self.de_verificat = self.de_verificat, None
		buna, departe = self._oraAflata()
		if sursa is None or not departe:
			return
		# Move cancelled after first read: result tells truth, C++ and files get good time
		if sursa == "ntp" and self.ultima.get("rezultat") == "reusit":
			self.ultima = dict(self.ultima, rezultat="esuat", motiv=_motivHttps("ceas"))
		elif sursa == "https" and self.https.get("rezultat") == "reusit":
			self.https = dict(self.https, rezultat="esuat", motiv=_motivHttps("ceas"), mutat=False)
		self._confirma(self.handler(), buna, False)
		self._salveazaSigur("verificarea mutarii")
		self.stare_vazuta = self.stareCod()
		_jurnal(self._textNemutat("verificarea mutarii (%s, dupa %d ms)" % (sursa, VERIFICARE_MS), buna))

	def _rezultat(self, rezultat, server, program, motiv, pas=0.0):
		self.ultima = {"rezultat": rezultat, "ora": self.perete(), "server": server, "program": program, "pas_s": pas,
			"motiv": motiv}

	def _programeaza(self, reusit):
		if self._inchis or self.mod() not in ("auto", "ntp"):
			return
		if reusit:
			self.esecuri = 0
			secunde = DUPA_SUCCES_S
		else:
			secunde = INCERCARI_S[min(self.esecuri, len(INCERCARI_S) - 1)]
			self.esecuri += 1
		self.timerNtp.start(secunde * 1000, True)

	# ---- fake-hwclock (secure time only) ----

	def stareCod(self):
		return NECUNOSCUTA if self._corectie_neconfirmata else stareOra(self.handler())

	def numeStare(self):
		cod = self.stareCod()
		return NUME_STARI[cod] if cod is not None else "necunoscuta (fara C++)"

	def oraSigura(self):
		return not self._corectie_neconfirmata and oraSigura(self.handler())

	def _salveazaSigur(self, cand):
		"""Schedule safe time on worker; C++ state and clock read on interface (good time, point 8)."""
		pornit = salveazaOraInFundal(self.oraBuna(), self.cale_ceas, self.cale_sigura)
		if not pornit:
			_jurnal("%s: salvarea ceasului pe fir se reia la urmatoarea confirmare" % cand)
		self.nesalvat_scris = None
		return pornit

	def _nesalvat(self, cand):
		"""Time not secure: nothing is written; one log line per state."""
		cod = self.stareCod()
		if self.nesalvat_scris != cod:
			self.nesalvat_scris = cod
			_jurnal("%s: fake-hwclock nescris, ora nu e sigura (%s)" % (cand, self.numeStare()))

	def verificaStare(self):
		"""Upon switching to secure time (or changing its source), time is saved immediately."""
		if self._corectie_neconfirmata:
			return
		cod = self.stareCod()
		inainte = self.stare_vazuta
		self.stare_vazuta = cod
		if cod is not None and cod >= SIGURA_INTERNET and cod != inainte:
			_jurnal("ora sigura (%s): salvata" % NUME_STARI[cod])
			self._salveazaSigur("trecerea la ora sigura")
			self._reprogrameazaImport()
			self._oprireBrusca()

	def _reprogrameazaImport(self):
		"""Already loaded timer can be calculated with fake-hwclock. Does not import or start the plugin."""
		if self._inchis or not self.oraSigura():
			return
		try:
			plugin = sys.modules.get('Plugins.Extensions.EPGImport.plugin')
			timer = getattr(plugin, 'autoStartTimer', None)
			actualizeaza = getattr(timer, 'update', None)
			if callable(actualizeaza):
				actualizeaza()
				_jurnal('timerul importului EPG recalculat dupa ora sigura')
		except Exception as e:
			_jurnal('timerul importului EPG: %s' % type(e).__name__)

	def _oprireBrusca(self):
		"""At secure time: the line of the previous sudden stop in hds-caderi.log, once (the RAM flag is cleared)."""
		try:
			scris = scrieOprireBrusca(self.perete(), semn=self.semn_oprire, caderi=self.caderi, uptime=self.uptime)
			if scris:
				_jurnal(scris)
		except Exception as e:
			_jurnal("oprirea brusca de dinainte: %r" % (e,))

	def _laOraNoua(self):
		"""From C++ (m_timeUpdated), on the enigma2 thread, after the clock or its state has changed."""
		if self.in_confirmare:
			return
		if self.proces is not None:
			self.mutat_de_cpp = True     # Point 8: running NTP process offset no longer relative to clock at startup
		try:
			self.verificaStare()
		except Exception as e:
			_jurnal("verificaStare: %r" % (e,))

	def _salvarePeriodica(self):
		if self._corectie_neconfirmata:
			return
		if self.oraSigura():
			self._salveazaSigur("salvarea periodica")
		else:
			self._nesalvat("salvarea periodica")

	def laOprire(self):
		self.pregatesteOprirea()
		c = self._coordonare
		if (c is not None and c["faza"] in ("ntp", "porneste") and
				hasattr(self._modul, "curataOprireaProprie")):
			# If the old caller has already left the mainloop, we do not let
			# the temporary stop block the start at the next interface.
			self._modul.curataOprireaProprie(c["identitate"])

		for t in (self.timerNtp, self.timerLimita, self.timerSalvare, self.timerSursa, self.timerVerificare):
			try:
				t.stop()
			except Exception:
				pass
		if self.proces is not None:
			try:
				self.proces.kill()
			except Exception:
				pass
		if self.oraSigura():
			if not hasattr(self, "_salvareLaOprire"):
				self._salvareLaOprire = [None]
			if salveazaLaOprire(self.oraBuna(), self.cale_ceas, self.cale_sigura, self._salvareLaOprire):
				_jurnal("la oprire: ora sigura salvata (%s)" % self.numeStare())
		else:
			self.nesalvat_scris = None
			self._nesalvat("la oprire")

	# ---- status, for screen and web ----

	def stare(self):
		h = self.handler()
		cod = self.stareCod()
		confirmata = None
		if cod is not None:
			confirmata = cod >= SIGURA_INTERNET
		else:
			try:
				if h is not None and hasattr(h, "hdsTimeConfirmed"):
					confirmata = bool(h.hdsTimeConfirmed())
			except Exception:
				confirmata = None
		u = dict(self.ultima)
		hs = dict(self.https)
		salvat = citesteCeasSalvat(self.cale_ceas)
		# HTTPS line sits next to the NTP one in ultima_text ("Date and time" screen, /clock and help show it without another field)
		ultima_text = textUltima(u, self.perete())
		text_https = textHttps(hs, self.perete())
		if text_https:
			ultima_text = ultima_text + " " + text_https
		return {
			"mod": self.mod(),
			"mod_text": textMod(self.mod()),
			"server": self.cfg().ntp_server.value,
			"server_tara": bool(getattr(getattr(self.cfg(), "ntp_tara", None), "value", False)),
			"server_efectiv": self.server(),
			"in_curs": self.inCurs(),
			"confirmata": confirmata,
			"stare_cod": cod,
			"stare_ceas": NUME_STARI[cod] if cod is not None else "",
			"transponder_pornit": bool(self.dvb_pornit),
			"ultima": u,
			"ultima_text": ultima_text,
			"sursa_text": textSursa(cod, u, hs),
			"https": hs,
			"https_text": text_https,
			"https_in_curs": self.https_in_curs,
			"salvat": salvat or 0,
			"sigura_salvata": citesteCeasSalvat(self.cale_sigura) or 0,
			"esecuri": self.esecuri,
			# timezone by internet (Components/HdsFusTara.py), so help can see if it was found and why not
			"fus_automat": fusAutomat(),
			"fus_motiv": _motivFus(),
		}


def textDurataScurta(secunde):
	secunde = abs(int(round(secunde)))
	if secunde < 60:
		return _("%d s") % secunde
	minute = secunde // 60
	if minute < 60:
		return _("%d min") % minute
	ore, minute = divmod(minute, 60)
	if ore < 48:
		return _("%d h %d min") % (ore, minute)
	return _("%d zile") % (ore // 24)


def textUltima(u, acum):
	if u.get("rezultat") == "niciuna":
		return _("Încă nicio sincronizare prin Internet de la pornire.")
	cand = time.strftime("%H:%M", time.localtime(u.get("ora") or acum))
	if u.get("rezultat") == "reusit":
		pas = u.get("pas_s") or 0.0
		text = _("Sincronizat prin Internet la %s (%s).") % (cand, u.get("server", ""))
		if abs(pas) >= 1:
			text += " " + (_("Ceasul a fost mutat înainte cu %s.") if pas > 0 else _("Ceasul a fost mutat înapoi cu %s.")) % \
				textDurataScurta(pas)
		return text
	return _("Ultima încercare prin Internet, la %s, nu a reușit: %s") % (cand, u.get("motiv", ""))


def textHttps(hs, acum):
	"""Third source line (time via HTTPS from our server) or "" when not yet requested."""
	if not hs or hs.get("rezultat") not in ("reusit", "esuat"):
		return ""
	cand = time.strftime("%H:%M", time.localtime(hs.get("ora") or acum))
	if hs.get("rezultat") == "reusit":
		pas = hs.get("pas_s") or 0.0
		if hs.get("mutat"):
			return (_("Ora luată prin HTTPS de la serverul HD Satelit la %s: ceasul a fost mutat înainte cu %s.") if pas > 0
				else _("Ora luată prin HTTPS de la serverul HD Satelit la %s: ceasul a fost mutat înapoi cu %s.")) % (
				cand, textDurataScurta(pas))
		return _("Ora verificată prin HTTPS cu serverul HD Satelit la %s: ceasul era bun.") % cand
	return _("Ora prin HTTPS de la serverul HD Satelit, la %s, nu a reușit: %s") % (cand, hs.get("motiv", ""))


def textStare(cod):
	"""Time state on the "Date and time" screen and in /clock."""
	if cod == SIGURA_RTC:
		return _("Ora sigură (ceasul receptorului)")
	if cod == SIGURA_TRANSPONDERE:
		return _("Ora sigură (două transpondere)")
	if cod == SIGURA_INTERNET:
		return _("Ora sigură (Internet)")
	if cod == PROVIZORIE:
		return _("Ora provizorie (de la un transponder)")
	if cod == SALVATA:
		return _("Ora nu este încă sigură: vine din ultima oră salvată. Primul canal o pune provizoriu, iar Internetul "
			"sau un al doilea transponder o confirmă.")
	if cod == NECUNOSCUTA:
		return _("Ora nu este cunoscută încă: se ia de la primul canal sau prin Internet.")
	return ""


def _dinHttps(u, hs):
	"""Secure time comes from HTTPS (last confirmation), not from NTP?"""
	if not hs or hs.get("rezultat") != "reusit":
		return False
	return not (u.get("rezultat") == "reusit" and (u.get("ora") or 0) >= (hs.get("ora") or 0))


def textSursa(cod, u, hs=None):
	if cod == SIGURA_INTERNET and _dinHttps(u, hs):
		return _("Ora sigură (Internet, prin HTTPS de la serverul HD Satelit)")
	if cod is not None:
		return textStare(cod)
	if _dinHttps(u, hs):                 # no C++ (PC probes)
		return _("Ora sigură (Internet, prin HTTPS de la serverul HD Satelit)")
	if u.get("rezultat") == "reusit":    # no C++ (PC probes): only what Python knows
		return textStare(SIGURA_INTERNET)
	return ""


# ---------------------------------------------------------------- unique object and what calls mytest.py, screen and web

_unic = [None]


def sincronizator():
	if _unic[0] is None:
		_unic[0] = Sincronizator()
	return _unic[0]


def porneste():
	"""From mytest.py, after session start."""
	initConfig()
	sincronizator().porneste()


def laOprire():
	"""From mytest.py, after exiting the main loop. Time is saved only when secure."""
	if _unic[0] is not None:
		_unic[0].laOprire()
	elif oraSigura(_handler()):
		salveazaLaOprire()
	else:
		_jurnal("la oprire: fake-hwclock nescris, ora nu e sigura")


def pregatesteOprirea(gata):
	"""Caller postpones quitMainloop until done, while GUI can check compensation."""
	if _unic[0] is None:
		gata()
	else:
		_unic[0].pregatesteOprirea(gata)


def inainteDePornireaModulului(gata):
	"""Automatic start of a module: gata() at once without a running clock service, else when the time is known."""
	if _unic[0] is None:
		gata()
		return True
	return _unic[0].inainteDePornireaModulului(gata)


def stare():
	return sincronizator().stare()


def sincronizeazaAcum():
	return sincronizator().sincronizeaza()


# ---------------------------------------------------------------- time zone (same as in "Date and time" screen)

def fusSistem():
	"""PLO1312A: programele de birou (HD Satelit Windows si Linux) urmeaza fusul orar al calculatorului, nu un fus ales ca pe receptor."""
	import os
	import sys
	return sys.platform == "win32" or os.environ.get("HDS_PROGRAM") == "linux"


def fusuri():
	"""Timezone names, as in "Date and time" screen (config.timezone.val, from /etc/timezone.xml)."""
	if fusSistem():
		return [fusCurent()]
	try:
		from Components.config import config
		return [c for c in config.timezone.val.choices if c]
	except Exception:
		return []


def fusCurent():
	if fusSistem():
		return time.tzname[1 if time.localtime().tm_isdst > 0 else 0]
	try:
		from Components.config import config
		return config.timezone.val.value
	except Exception:
		return ""


def fusAutomat():
	"""True while timezone is found by internet (config.timezone.automat, Components/HdsFusTara.py)"""
	if fusSistem():
		return True
	try:
		from Components import HdsFusTara
		return HdsFusTara.automat()
	except Exception:
		return True


def _motivFus():
	"""what the timezone discovery did at this boot (chosen reason or why it wasn't found)"""
	try:
		from Components import HdsFusTara
		s = HdsFusTara.stare()
		return ("%s: %s" % (s["fus"], s["motiv"])) if s["fus"] else (s["motiv"] or s["stare"])
	except Exception:
		return ""


def textFus():
	"""timezone status line, for screen and web"""
	import sys
	if fusSistem():
		return "%s: %s" % ("Windows" if sys.platform == "win32" else "Linux", fusCurent())
	try:
		from Components import HdsFusTara
		return HdsFusTara.textStare()
	except Exception:
		return ""


def seteaza(mod=None, server=None, fus=None, fus_automat=None, server_tara=None, ora_12=None):
	"""Changes and saves clock settings (web). Returns (success, message). A foreign value changes nothing. A user-chosen
	timezone remains (config.timezone.automat False); fus_automat True returns it to the one found by internet."""
	from Components.config import config, configfile
	if fusSistem():
		fus = fus_automat = None
	c = _config()
	if mod is not None and mod not in MODURI:
		return False, _("Sursa aleasă nu este una din cele permise.")
	if server is not None and server not in [s[0] for s in SERVERE]:
		return False, _("Serverul NTP ales nu este unul din cele permise.")
	if server_tara is not None and not isinstance(server_tara, bool):
		return False, _("Invalid choice for the regional NTP server.")
	if ora_12 is not None and not isinstance(ora_12, bool):
		return False, _("Alegerea pentru ceasul de 12 ore nu este validă.")
	if fus is not None:
		lista = fusuri()
		if fus not in lista:
			return False, _("Fusul orar ales nu există pe acest receptor.")
	if fus_automat is not None and not isinstance(fus_automat, bool):
		return False, _("Alegerea pentru fusul orar după internet nu este una din cele permise.")
	if fus is not None and fus != config.timezone.val.value:
		config.timezone.val.value = fus      # notification from SetupDevices applies it immediately
		config.timezone.val.save()
		if not fus_automat:
			from Components import HdsFusTara
			HdsFusTara.omulAAles()
	if server is not None and server != c.ntp_server.value:
		c.ntp_server.value = server
		c.ntp_server.save()
	if server_tara is not None:
		c.ntp_tara.value = server_tara
		c.ntp_tara.save()
	if ora_12 is not None:
		c.ora_12.value = ora_12
		c.ora_12.save()
	if mod is not None and mod != c.sync_mode.value:
		c.sync_mode.value = mod
		c.sync_mode.save()
	if fus_automat is not None:
		from Components import HdsFusTara
		el = config.timezone.content.items.get("automat")
		if el is not None and bool(el.value) != fus_automat:
			el.value = fus_automat
			el.save()
			if fus_automat:
				HdsFusTara.porneste()
	configfile.save()
	return True, _("Salvat.")
