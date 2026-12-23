# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# Automatic CPU report for sustained load on the main thread or a Python worker.
#
# The original Solo SE issue used 95-99% of one core, half of it in the kernel.
# A single thread must reach PRAG (80% of a core) for DURATA_S (2 minutes, monotonic clock).
# Sample for FEREASTRA_S seconds, then use the boot report channel once per boot
# (tools/hds-raport.sh, "raport manual", motiv=procesor, declansare=automata).
#
# What the window collects (technical data only, from process enigma2; nothing about channels, settings or access modules):
# - times of all enigma2 threads (/proc/self/task/*/stat: name, state, time in user and kernel) at start
#   and end, as percentage of a core;
# - Python stack of the main thread, SAMPLES times: faulthandler is registered on SIGNAL (SIGRTMIN+8, its file in /tmp), and
#   signals are sent by a separate sh process at real times; faulthandler handle writes stacks without GIL, so a sample is
#   captured even when C++ holds the GIL (e.g., in tuner ioctl), not just between Python calls. Top frame and first three
#   frames are counted; paths are truncated as in the startup report (after enigma2/python/), a frame with "cam" in path is
#   just "(access-module)"; 0.7.7: faulthandler
#   writes ONLY the stack of the thread receiving the signal (all_threads=False). With all threads, the handle read without
#   lock even the frames of threads running Python code at the same time, and on the test receiver such a sample stopped enigma2 (SIGSEGV
#   in libpython, 1 in ~318) while the internet guide thread was working. The report used only the main thread stack anyway.
#   The signal sent to the process (kill PID) is received by the main thread (226 out of 226 on the test receiver); a stack not ending in
#   <module> (mytest.py) belongs to another thread, is counted separately and does not enter the ranking;
# - ranking of all processes (/proc/*/stat at start and end; on one tester time was in user across the whole
#   system, so it must be checked if it's another process); name of an access module is just "access-module";
# - tuner state reading counters (enigma.getFrontendReadCounts(), lib/dvb/hdscitirifrontend.h): requests, how many
#   came from memory, ioctls, time spent in ioctl;
# - C++ main loop counters (enigma.getMainloopCounts(), lib/base/ebase.cpp): rounds, polls without wait and those
#   returned immediately, sleep time in poll(), timers, activations; on descriptor activations and unsolicited errors,
#   with its path from /proc/PID/fd. Why: on Vu+ Duo 4K the main thread stays 85-99% in the C++ loop (Python stack always
#   in eApp.poll) and only this way can one see which descriptor or timer is holding it;
# - /proc/interrupts and /proc/stat at start and end (interrupts that increased the most).
#
# The calculation part (reading texts from /proc, threshold, stacks, report text) does not require enigma2: it can be tested
# separately.

import os
import re
import time

PRAG = 0.80              # of a core's time
DURATA_S = 120           # uninterrupted for this long
PAS_S = 10               # how often the main thread is measured
FEREASTRA_S = 10         # collection window
ESANTIOANE = 40          # main thread stacks in the window (one signal every 250 ms)
SEMNAL_PESTE_RTMIN = 8   # SIGRTMIN+7 is for the watchdog (mytest.py), +8 for the processor report
CLK = 100                # ticks per second (USER_HZ)
MAX_STIVA = 6            # frames counted together (3 were not enough to see who calls, e.g., for gettext)
MAX_RANDURI = 25         # rows in each ranking
MAX_FD = 8               # descriptors shown from the main loop

PROGRAM = "/usr/bin/hds-raport.sh"
FISIER_STIVE = "/tmp/hds-procesor-stive.txt"
FISIER_RAPORT = "/tmp/hds-procesor-raport.txt"
SEMN_FACUT = "/tmp/hds-procesor-raport.facut"

_urmaritor = None


# ---------------------------------------------------------------- reading texts from /proc (without enigma2)

def fir_din_stat(text):
	"""(name, state, utime, stime) from /proc/<pid>/task/<tid>/stat; name can contain spaces and parentheses"""
	i, j = text.find("("), text.rfind(")")
	if i < 0 or j < i:
		return None
	camp = text[j + 2:].split()
	if len(camp) < 13:
		return None
	try:
		return text[i + 1:j], camp[0], int(camp[11]), int(camp[12])
	except ValueError:
		return None


def intreruperi(text):
	"""{label: (total on all processors, name)} from /proc/interrupts"""
	rez = {}
	randuri = text.splitlines()
	if not randuri:
		return rez
	n = len(randuri[0].split())
	for r in randuri[1:]:
		p = r.split()
		if len(p) < 2 or not p[0].endswith(":"):
			continue
		cifre = []
		for x in p[1:1 + n]:
			if x.isdigit():
				cifre.append(int(x))
			else:
				break
		rez[p[0][:-1]] = (sum(cifre), " ".join(p[1 + len(cifre):]))
	return rez


_MODUL_ACCES = re.compile(r"cam|cardd([^a-z]|$)|card[_.-]?serv|(^|[^a-z])[gs]box|newcs([^a-z]|$)|cs3[0-9][0-9]x|"
	r"radegast|smartcard", re.I)


def nume_proces(nume):
	"""process name for report: that of an access module (format from hds-raport.sh) is "access-module" """
	return "modul-acces" if _MODUL_ACCES.search(nume or "") else nume


def cresteri_intreruperi(a, b, maxim=8):
	"""[(label, name, increase)] largest increases between two readings"""
	rez = []
	for k, (v, nume) in b.items():
		d = v - a.get(k, (0, ""))[0]
		if d > 0:
			rez.append((k, nume, d))
	rez.sort(key=lambda x: -x[2])
	return rez[:maxim]


def procesor_total(text):
	"""(busy, total) in ticks, from the first "cpu" row of /proc/stat"""
	for r in text.splitlines():
		p = r.split()
		if p and p[0] == "cpu":
			v = [int(x) for x in p[1:] if x.isdigit()]
			idle = v[3] + (v[4] if len(v) > 4 else 0)
			return sum(v) - idle, sum(v)
	return 0, 0


class Prag(object):
	"""main thread over THRESHOLD uninterrupted DURATA_S, with monotonic clock: add(now, accumulated ticks)
	-> True when reached (once, until reset)"""

	def __init__(self, prag=PRAG, durata=DURATA_S, clk=CLK):
		self.prag, self.durata, self.clk = prag, durata, clk
		self.ultima = None      # (now, ticks)
		self.de_la = None       # since when it is above threshold
		self.parte = 0.0        # last measured part

	def adauga(self, acum, ticks):
		if self.ultima is None:
			self.ultima = (acum, ticks)
			return False
		t0, k0 = self.ultima
		self.ultima = (acum, ticks)
		dt = acum - t0
		if dt <= 0 or ticks < k0:
			self.de_la = None
			return False
		self.parte = (ticks - k0) / float(self.clk) / dt
		if self.parte < self.prag:
			self.de_la = None
			return False
		if self.de_la is None:
			self.de_la = t0
		return acum - self.de_la >= self.durata


# ---------------------------------------------------------------- stacks (faulthandler form)

# Python 3.14 also writes the thread name: "Thread 0x... [name] (most recent call first):"
_CAP = re.compile(r"^(?:Current thread|Thread) (0x[0-9A-Fa-f]+)(?: \[[^\]]*\])? \(most recent call first\):\s*$")
# single thread (all_threads=False): the thread that received the signal, without address
_CAP_UNUL = re.compile(r"^Stack \(most recent call first\):\s*$")
_CADRU = re.compile(r'^  File "([^"]*)", line (\d+) in (\S+)\s*$')
MAX_CADRE_FAULTHANDLER = 100   # faulthandler does not write more than this (3.14 truncates without sign)


# FIR1512A (15.12.2026): a path is truncated only once (dict); on Zgemma H8.2H a sample of the ~60 Python threads
# took 57 ms with GIL held (regex and lower on each frame), 40 samples in window; remembered: 12 ms.
_CAI_TAIATE = {}


def cale_curata(cale):
	"""path truncated as in startup report (rp_stive): after enigma2/python/ or python3.N/, otherwise "(other file)"; any
	path with "cam" is "(access-module)" """
	rez = _CAI_TAIATE.get(cale)
	if rez is None:
		rez = _cale_curata(cale)
		if len(_CAI_TAIATE) < 2048:
			_CAI_TAIATE[cale] = rez
	return rez


def _cale_curata(cale):
	if "cam" in cale.lower():
		return "(modul-acces)"
	for semn in ("enigma2/python/",):
		i = cale.find(semn)
		if i >= 0:
			return cale[i + len(semn):]
	m = re.search(r"python3(?:\.\d+)?/", cale)
	if m:
		return cale[m.start():]
	return "(alt fisier)"


def _blocuri(text):
	"""[(ident, frames, bottom function)] from faulthandler writes: ident from header of all threads, None from header of a single
	thread (all_threads=False); frames as "path:line function", top frame first; bottom function is that of the last read frame
	(None without Python frames)"""
	rez, cur = [], None
	for r in text.splitlines():
		m = _CAP.match(r)
		if m or _CAP_UNUL.match(r):
			if cur is not None:
				rez.append(cur)
			cur = [int(m.group(1), 16) if m else None, [], None]
			continue
		if cur is None:
			continue
		m = _CADRU.match(r)
		if m:
			c = cale_curata(m.group(1))
			cur[1].append(c if c == "(modul-acces)" else "%s:%s %s" % (c, m.group(2), m.group(3)))
			cur[2] = m.group(3)
		elif r.strip() == "<no Python frame>":
			cur[1].append("(fara cadru Python)")
			cur[2] = None
		elif not r.strip():
			rez.append(cur)
			cur = None
	if cur is not None:
		rez.append(cur)
	return [tuple(b) for b in rez]


def stive_principal(text, ident):
	"""(stacks of thread with identifier ident, how many single-thread stacks belonged to another thread). A single-thread stack
	(all_threads=False: of the thread that received the signal) belongs to the main thread when it ends in <module> (mytest.py) or has
	as many frames as faulthandler writes at most (truncated); one from a thread started via threading ends in _bootstrap and is
	counted separately, without entering the ranking."""
	rez, alt_fir = [], 0
	for fir, cadre, jos in _blocuri(text):
		if fir is not None:
			if fir == ident:
				rez.append(cadre)
		elif jos == "<module>" or len(cadre) >= MAX_CADRE_FAULTHANDLER:
			rez.append(cadre)
		else:
			alt_fir += 1
	return rez, alt_fir


def stive_fir(text, ident):
	"""list of stacks (each: [top frame, ...] as "path:line function") of the thread with identifier ident, from
	all faulthandler writes in the text (and single-thread ones, after stive_principal)"""
	return stive_principal(text, ident)[0]


def clasamente(stive, adancime=MAX_STIVA):
	"""(top frame -> number, first `adancime` frames -> number), descending"""
	sus, lant = {}, {}
	for s in stive:
		if not s:
			s = ["(gol)"]
		sus[s[0]] = sus.get(s[0], 0) + 1
		k = " <- ".join(s[:adancime])
		lant[k] = lant.get(k, 0) + 1
	return (sorted(sus.items(), key=lambda x: (-x[1], x[0])), sorted(lant.items(), key=lambda x: (-x[1], x[0])))


# ---------------------------------------------------------------- stacks of other Python threads (TODO 17.11 06:45, STV)

PRAG_FIR_ALT = 0.05      # another thread enters the report when it holds at least this much of a core
MAX_FIRE_ALTE = 3        # how many other threads with stack in the report
MAX_ESANTIOANE_ALTE = 40


def cadre_din_frame(frame, adancime=MAX_STIVA + 4):
	"""frames of a Python thread as in faulthandler stacks, "path:line function", top frame first (at most `adancime`)"""
	rez = []
	while frame is not None and len(rez) < adancime:
		c = cale_curata(frame.f_code.co_filename or "")
		rez.append(c if c == "(modul-acces)" else "%s:%d %s" % (c, frame.f_lineno or 0, frame.f_code.co_name))
		frame = frame.f_back
	return rez


def _fire_python():
	"""Map Python frame identifiers to Linux TIDs and thread names in this process."""
	import sys
	import threading
	fire = {th.ident: (getattr(th, "native_id", None), th.name) for th in threading.enumerate()}
	completeaza = getattr(sys.modules.get("Tools.HdsFirFundal"), "fireActive", None)
	return completeaza(fire) if completeaza else fire


def _nume_fir(nume):
	# Only technical labels belong in the automatic report, never URLs or assignments.
	if not isinstance(nume, str) or not re.fullmatch(r"[a-zA-Z0-9_ .()-]+", nume):
		return ""
	return nume_proces(re.sub(r"\b(?:\d+\.){3}\d+\b", "x.x.x.x", nume))[:40].strip()


def esantion_alte_fire(cadre=None, fire=None, exclus=()):
	"""[(tid, name, frames)] of Python threads outside those in `exclus` (identifiers). Read from the process itself, with
	sys._current_frames (takes the Python lock, so it has no signal handler risk): called from the report thread, not the
	main one. frames: {ident: frame}; threads: {ident: (tid, name)} (probes)."""
	if cadre is None:
		import sys
		cadre = sys._current_frames()
	if fire is None:
		fire = _fire_python()
	rez = []
	for ident, frame in cadre.items():
		if ident in exclus or ident not in fire:
			continue
		tid, nume = fire[ident]
		rez.append((tid, nume, cadre_din_frame(frame)))
	return rez


def text_alte_fire(esantioane, fire_a, fire_b, dt, clk=CLK, prag=PRAG_FIR_ALT, maxim=MAX_FIRE_ALTE):
	"""section with Python stack of threads that held the processor (excluding the main one): for each thread with at least
	`prag` in a core in the window, first frames, with how many samples had the same stack. samples: list of lists of (tid,
	name, frames); returns the lines (empty list when no thread passes the threshold)."""
	if dt <= 0:
		return []
	mostre = {}
	for es in esantioane:
		for tid, nume, cadre in es:
			if tid:
				mostre.setdefault(tid, []).append((nume, cadre))
	ocupate = []
	for tid, b in fire_b.items():
		a = fire_a.get(tid)
		if a and tid in mostre:
			p = ((b[2] + b[3]) - (a[2] + a[3])) / float(clk) / dt
			if p >= prag:
				ocupate.append((p, tid, b[0]))
	ocupate.sort(key=lambda x: -x[0])
	# Native-only threads must not use up the limited number of Python stack slots.
	r = []
	for p, tid, nume in ocupate[:maxim]:
		stive = mostre[tid]
		eticheta = _nume_fir(stive[-1][0]) or nume_proces(nume)[:16]
		sus, lant = clasamente([cadre for _, cadre in stive])
		r.append("-- stiva Python a firului %s (tid %d, %.0f%% dintr-un nucleu, %d esantioane)" % (eticheta, tid, p * 100, len(stive)))
		r += ["%3d %s" % (n, k) for k, n in lant[:5]]
		r.append("")
	return r


# ---------------------------------------------------------------- report text

def _dif32(a, b, cheie):
	try:
		return (int(b[cheie]) - int(a[cheie])) & 0xFFFFFFFF
	except (KeyError, TypeError, ValueError):
		return None


_CHEI_BUCLA = ("runde", "poll_zero", "poll_imediat", "us_poll", "timere", "activari", "python", "erori_necerute")


def _evenimente(masca):
	"""POLLIN|POLLPRI... from mask (Linux values, same on ARM and MIPS)"""
	nume = ((0x001, "IN"), (0x002, "PRI"), (0x004, "OUT"), (0x008, "ERR"), (0x010, "HUP"), (0x020, "NVAL"))
	try:
		masca = int(masca)
	except (TypeError, ValueError):
		return "?"
	rez = [n for b, n in nume if masca & b]
	rest = masca & ~0x3f
	if rest:
		rez.append("0x%x" % rest)
	return "|".join(rez) or "0"


def text_bucla(a, b, dt, cai=None):
	"""rows of the main loop section from two enigma.getMainloopCounts() readings; paths: {fd: path}"""
	r = ["-- bucla principala C++ (lib/base/ebase.cpp), pe secunda"]
	if not a or not b or dt <= 0:
		r.append("contoarele buclei nu se pot citi")
		return r
	d = dict((k, _dif32(a, b, k)) for k in _CHEI_BUCLA)
	if None in d.values():
		r.append("contoarele buclei nu se pot citi")
		return r
	r.append("runde=%.0f poll_fara_asteptare=%.0f poll_intors_imediat=%.0f temporizatoare=%.0f activari=%.0f "
		"python=%.0f erori_necerute=%.0f" % (d["runde"] / dt, d["poll_zero"] / dt, d["poll_imediat"] / dt,
		d["timere"] / dt, d["activari"] / dt, d["python"] / dt, d["erori_necerute"] / dt))
	# time in poll() is sleep (or system call); remainder up to 100% of thread time is work
	r.append("timp_in_poll=%.0f ms/s (somn sau apel de sistem; firul lucreaza restul)" % (d["us_poll"] / 1000.0 / dt))
	fa, fb = a.get("fd") or {}, b.get("fd") or {}
	randuri = []
	for fd, vb in fb.items():
		va = fa.get(fd, (0, 0, 0, 0))
		try:
			act = (int(vb[0]) - int(va[0])) & 0xFFFFFFFF
			err = (int(vb[1]) - int(va[1])) & 0xFFFFFFFF
		except (TypeError, ValueError, IndexError):
			continue
		if act or err:
			randuri.append((act + err, act, err, fd, vb))
	randuri.sort(key=lambda x: (-x[0], x[3]))
	if randuri:
		r.append("descriptorii cei mai activi (fd: activari/s, erori necerute/s, ultimele revents / cerute, calea):")
	for _, act, err, fd, vb in randuri[:MAX_FD]:
		cale = (cai or {}).get(fd) or "?"
		r.append("fd %s: %.1f/s, %.1f/s, %s / %s, %s" % (fd, act / dt, err / dt, _evenimente(vb[2]), _evenimente(vb[3]),
			cale))
	return r


_CAI_TEHNICE = ("/dev/", "/proc/", "/sys/", "socket:", "pipe:", "anon_inode:", "/run/", "/var/run/", "/tmp/")


def cale_sigura(cale):
	"""technical paths only (devices, /proc, sockets, pipes); a user file (a recording, a movie from disk) does
	not enter the report, appears only as "(file)" """
	return cale if cale.startswith(_CAI_TEHNICE) else "(fisier)"


def cai_descriptori(pid, fd_uri):
	"""{fd: path from /proc/PID/fd} (a socket or pipe appear as socket:[N] / pipe:[N])"""
	rez = {}
	for fd in fd_uri:
		try:
			rez[fd] = cale_sigura(os.readlink("/proc/%d/fd/%d" % (pid, int(fd))))
		except (OSError, ValueError, TypeError):
			rez[fd] = "(inchis)"
	return rez


def text_raport(fire_a, fire_b, dt, intr_a, intr_b, proc_a, proc_b, fe_a, fe_b, stive, pid, parte, clk=CLK,
		procese_a=None, procese_b=None, bucla_a=None, bucla_b=None, cai=None, alt_fir=0, alte_fire=None,
		nume_fire=None, declansator=None):
	"""report section text; threads_*: {tid: (name, state, utime, stime)}; alt_fir: samples received by another thread"""
	r = ["procesor_fereastra_s=%.1f" % dt, "procesor_prag=%d%%/%ds" % (int(PRAG * 100), DURATA_S),
		"fir_principal_ultima_masura=%d%%" % int(round(parte * 100))]
	if declansator:
		tid, nume, consum = declansator
		r.append("fir_declansator_tid=%d python=%s ultima_masura=%.0f%%" % (tid, _nume_fir(nume), consum * 100))
	ocupat = procesor_total(proc_b)[0] - procesor_total(proc_a)[0]
	total = procesor_total(proc_b)[1] - procesor_total(proc_a)[1]
	if total > 0:
		r.append("procesor_total_ocupat=%d%%" % int(round(100.0 * ocupat / total)))
	r.append("")
	r.append("-- firele enigma2 (procent dintr-un nucleu: in program + in nucleu; starea la sfarsit)")
	randuri = []
	for tid, b in fire_b.items():
		a = fire_a.get(tid)
		if not a or dt <= 0:
			continue
		u = (b[2] - a[2]) * 100.0 / clk / dt
		s = (b[3] - a[3]) * 100.0 / clk / dt
		nume = _nume_fir((nume_fire or {}).get(tid))
		randuri.append((u + s, "%s%-8d %-16s %s %5.1f%% = %5.1f + %5.1f%s" % ("*" if tid == pid else " ", tid,
			nume_proces(b[0])[:16], b[1], u + s, u, s, " python=" + nume if nume else "")))
	randuri.sort(key=lambda x: -x[0])
	r += [x[1] for x in randuri[:MAX_RANDURI]]
	r.append("")
	r.append("-- procesele (procent dintr-un nucleu, tot sistemul)")
	rp = []
	for pid_, b in (procese_b or {}).items():
		a = (procese_a or {}).get(pid_)
		if not a or dt <= 0 or a[0] != b[0]:
			continue
		t = ((b[2] + b[3]) - (a[2] + a[3])) * 100.0 / clk / dt
		if t > 0:
			rp.append((t, "%-8d %-16s %5.1f%%" % (pid_, nume_proces(b[0])[:16], t)))
	rp.sort(key=lambda x: -x[0])
	r += [x[1] for x in rp[:MAX_RANDURI]] or ["(niciun proces cu timp in fereastra)"]
	r.append("")
	r.append("-- citirile starii tunerelor (lib/dvb/hdscitirifrontend.h), pe secunda")
	if fe_a and fe_b and dt > 0:
		d = dict((k, _dif32(fe_a, fe_b, k)) for k in ("cereri", "din_memorie", "ioctl", "ioctl_direct", "erori", "us_ioctl"))
		if None not in d.values():
			r.append("cereri=%.1f din_memorie=%.1f ioctl=%.1f directe=%.1f erori=%d" % (d["cereri"] / dt,
				d["din_memorie"] / dt, d["ioctl"] / dt, d["ioctl_direct"] / dt, d["erori"]))
			r.append("timp_in_ioctl=%.1f ms/s (%.1f%% dintr-un nucleu) cost_mediu=%s us ttl_ms=%s/%s" % (
				d["us_ioctl"] / 1000.0 / dt, d["us_ioctl"] / 10000.0 / dt,
				int(d["us_ioctl"] / d["ioctl"]) if d["ioctl"] else "-", fe_b.get("ttl_ms"), fe_b.get("ttl_lent_ms")))
	else:
		r.append("contoarele nu se pot citi")
	r.append("")
	if bucla_a is not None or bucla_b is not None:
		r += text_bucla(bucla_a, bucla_b, dt, cai)
		r.append("")
	r.append("-- intreruperile care au crescut (pe secunda)")
	for k, nume, d in cresteri_intreruperi(intr_a, intr_b):
		r.append("%s %s %.1f" % (k, nume, d / dt if dt > 0 else 0))
	r.append("")
	sus, lant = clasamente(stive)
	r.append("-- stiva firului principal: %d esantioane (cadrul de sus)%s" % (len(stive),
		("; %d primite de alt fir, sarite" % alt_fir) if alt_fir else ""))
	r += ["%3d %s" % (n, k) for k, n in sus[:MAX_RANDURI]]
	r.append("")
	r.append("-- stiva firului principal (primele %d cadre)" % MAX_STIVA)
	r += ["%3d %s" % (n, k) for k, n in lant[:MAX_RANDURI]]
	if alte_fire:
		r.append("")
		r += alte_fire
	return "\n".join(r).rstrip("\n") + "\n"


# ---------------------------------------------------------------- on receiver

def _citeste(cale, maxim=262144):
	"""FIR1512A: os.open/os.read instead of open() in text mode (like PRF0212A in watchdog): on Zgemma H8.2H the
	~150 /proc/N/stat of a snapshot: 270 ms -> 67 ms, enigma2 threads: 75 ms -> 17 ms."""
	try:
		fd = os.open(cale, os.O_RDONLY)
	except (IOError, OSError):
		return ""
	try:
		date = b""
		while len(date) < maxim:
			bucata = os.read(fd, maxim - len(date))
			if not bucata:
				break
			date += bucata
		return date.decode("utf-8", "replace").replace("\r\n", "\n").replace("\r", "\n")
	except (IOError, OSError):
		return ""
	finally:
		os.close(fd)


def procese():
	"""{pid: (name, state, utime, stime)} of all processes"""
	rez = {}
	try:
		nume = os.listdir("/proc")
	except OSError:
		return rez
	for p in nume:
		if p.isdigit():
			v = fir_din_stat(_citeste("/proc/%s/stat" % p, 4096))
			if v:
				rez[int(p)] = v
	return rez


def fire(pid):
	rez = {}
	baza = "/proc/%d/task" % pid
	try:
		tid_uri = os.listdir(baza)
	except OSError:
		return rez
	for t in tid_uri:
		if t.isdigit():
			v = fir_din_stat(_citeste("%s/%s/stat" % (baza, t), 4096))
			if v:
				rez[int(t)] = v
	return rez


def _contoare_frontend():
	try:
		import enigma
		d = enigma.getFrontendReadCounts()
		return d if isinstance(d, dict) else None
	except Exception:
		return None


def _contoare_bucla():
	try:
		import enigma
		d = enigma.getMainloopCounts()
		return d if isinstance(d, dict) else None
	except Exception:
		# an image built without loop counters (lib/base/ebase.cpp)
		return None


def _instantaneu_proc(pid):
	"""snapshot part read only from /proc (works in another process too)"""
	return {"t": time.monotonic(), "fire": fire(pid), "procese": procese(),
		"intr": intreruperi(_citeste("/proc/interrupts")), "stat": _citeste("/proc/stat", 4096)}


# FIR1512A (15.12.2026): on receiver, reading /proc for the snapshot (all processes, enigma2 threads, interrupts) is
# done in a separate python3 process, with lowered priority (nice 10): only C++ counters and JSON response reading
# remain in enigma2. On H8 a snapshot took ~350 ms of Python in enigma2 (twice per report). Without /proc/<pid>/task
# (PC, probes) or if the process does not respond, reading remains in the process, as before.
PROCES_SEPARAT = True
TERMEN_PROCES_S = 30
PYTHON = "/usr/bin/python3"


def _interpretor():
	import sys
	nume = os.path.basename(sys.executable or "").lower()
	if nume in ("python3", "python") or (nume.startswith("python3.") and nume[8:].isdigit()):
		return sys.executable
	return PYTHON if os.access(PYTHON, os.X_OK) else None


def _instantaneu_din_proces(pid):
	"""{t, threads, processes, intr, stat} read by a separate python3, or None (then reading is done in-process)"""
	if not PROCES_SEPARAT or not os.path.isdir("/proc/%d/task" % pid):
		return None
	python = _interpretor()
	if python is None:
		return None
	import json
	import subprocess
	dosar = os.path.dirname(os.path.abspath(__file__))
	cod = ("import os,sys,json;os.nice(10);sys.path.insert(0,sys.argv[1]);import HdsProcesorRaport as R;"
		"json.dump(R._instantaneu_json(int(sys.argv[2])),sys.stdout)")
	try:
		p = subprocess.Popen([python, "-I", "-c", cod, dosar, str(pid)], stdin=subprocess.DEVNULL,
			stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, close_fds=True)
	except (OSError, ValueError):
		return None
	try:
		iesire, _e = p.communicate(timeout=TERMEN_PROCES_S)
	except Exception:
		try:
			p.kill()
			p.wait()
		except Exception:
			pass
		return None
	if p.returncode != 0:
		return None
	try:
		d = json.loads(iesire.decode("utf-8", "replace"))
		return {"t": float(d["t"]), "fire": dict((int(k), tuple(v)) for k, v in d["fire"].items()),
			"procese": dict((int(k), tuple(v)) for k, v in d["procese"].items()),
			"intr": dict((k, tuple(v)) for k, v in d["intr"].items()), "stat": d["stat"]}
	except (ValueError, KeyError, TypeError, AttributeError):
		return None


def _instantaneu_json(pid):
	"""in the separate process: /proc snapshot with text keys (JSON)"""
	d = _instantaneu_proc(pid)
	return {"t": d["t"], "fire": dict((str(k), v) for k, v in d["fire"].items()),
		"procese": dict((str(k), v) for k, v in d["procese"].items()), "intr": d["intr"], "stat": d["stat"]}


def _instantaneu(pid):
	d = _instantaneu_din_proces(pid) or _instantaneu_proc(pid)
	d["fe"] = _contoare_frontend()
	d["bucla"] = _contoare_bucla()
	return d


class Urmaritor(object):
	def __init__(self, pid=None):
		self.pid = pid or os.getpid()
		self.prag = Prag()
		self._total = Prag(durata=0)
		self._praguri = {}
		self.declansator = None
		self.semnal = None
		self.fisier = None
		self.oprit = False
		self.alte = []
		self._reactor = None
		self._fir = None
		self._trezire = None
		self._anulare = None
		self._oprire = None
		self._emitator = None

	def inregistreaza(self):
		"""Prepares link with main thread, without opening file on GUI."""
		if self._reactor is not None or self.oprit:
			return
		import threading
		from twisted.internet import reactor
		self.ident = threading.main_thread().ident
		self._trezire = threading.Event()
		self._anulare = threading.Event()
		self._oprire = reactor.addSystemEventTrigger("before", "shutdown", self.opreste)
		self._reactor = reactor

	def porneste(self):
		"""A single worker prepares the file and then measures, after recording."""
		if self._fir is not None or self.oprit:
			return
		self.inregistreaza()
		import threading
		from Tools.HdsFirFundal import FirFundal
		def lucreaza():
			# Only the worker and its children; GUI thread remains at its priority.
			try:
				os.setpriority(os.PRIO_PROCESS, threading.get_native_id(), 10)
			except (AttributeError, OSError):
				pass
			self._pregateste_si_ruleaza()
		self._fir = FirFundal(target=lucreaza, name="hds-procesor-raport")
		try:
			self._fir.start()
		except Exception:
			self.opreste()
			self._scoate_oprirea()
			raise

	def opreste(self):
		"""Does not wait for disk or collection on the main thread."""
		self.oprit = True
		if self._trezire is not None:
			self._trezire.set()
			self._anulare.set()

	def _scoate_oprirea(self):
		if self._oprire is not None:
			oprire = self._oprire
			self._oprire = None
			try:
				self._reactor.removeSystemEventTrigger(oprire)
			except ValueError:
				# Twisted already consumed the callback when shutdown started.
				pass

	def _activeaza(self, semnal, fd, handler):
		"""On main; integer descriptor avoids fileno/flush performed by register on a file."""
		if self.oprit:
			return
		try:
			# Only the thread receiving the signal, without unsafe reading of all threads.
			handler.register(semnal, file=fd, all_threads=False, chain=False)
			self.semnal = semnal
		except Exception as e:
			self.oprit = True
			# Also covers a runtime that partially installed the handler before the error.
			try:
				handler.unregister(semnal)
			except Exception:
				# We keep the descriptor if the handler cannot be removed.
				self.semnal = semnal
			print("[HdsProcesorRaport] inregistrarea: %s" % e)
		finally:
			self._trezire.set()

	def _pregateste_si_ruleaza(self):
		try:
			import faulthandler
			import signal
			semnal = int(signal.SIGRTMIN) + SEMNAL_PESTE_RTMIN
			if self.oprit:
				return
			self.fisier = open(FISIER_STIVE, "w")
			self.fisier.flush()
			fd = self.fisier.fileno()
			if not self.oprit:
				self._reactor.callFromThread(self._activeaza, semnal, fd, faulthandler)
			self._trezire.wait()
			if not self.oprit and self.semnal is not None:
				self._bucla()
		except Exception as e:
			print("[HdsProcesorRaport] pregatirea sau masurarea: %s" % e)
		finally:
			self.oprit = True
			# We keep the emitter's ownership even after a measurement
			# error. Only confirmed shutdown allows handler removal and closing.
			try:
				self._opreste_emitator()
				if self.semnal is not None:
					faulthandler.unregister(self.semnal)
					self.semnal = None
				if self.fisier is not None:
					self.fisier.close()
					self.fisier = None
			except Exception as e:
				print("[HdsProcesorRaport] eliberarea: %s" % e)
			self._reactor.callFromThread(self._scoate_oprirea)

	def _opreste_emitator(self):
		"""On the same worker: no release while the child can still send signals."""
		p = self._emitator
		if p is None:
			return
		import builtins
		_ = getattr(builtins, "_", lambda text: text)
		eroare = None
		diagnosticate = set()
		while self._emitator is not None:
			mort = False
			try:
				mort = p.poll() is not None
			except Exception as e:
				if not isinstance(e, InterruptedError):
					eroare = eroare or e
					if "poll" not in diagnosticate:
						print("[HdsProcesorRaport] " + (_("Starea emițătorului de semnale: %s") % e))
						diagnosticate.add("poll")
			if not mort:
				try:
					p.kill()
				except Exception as e:
					if not isinstance(e, InterruptedError):
						eroare = eroare or e
						if "kill" not in diagnosticate:
							print("[HdsProcesorRaport] " + (_("Oprirea emițătorului de semnale: %s") % e))
							diagnosticate.add("kill")
			try:
				p.wait()
			except InterruptedError:
				pass
			except ChildProcessError:
				# ECHILD: the held child was already reaped, can no longer emit.
				self._emitator = None
			except Exception as e:
				eroare = eroare or e
				if "wait" not in diagnosticate:
					print("[HdsProcesorRaport] " + (_("Așteptarea emițătorului de semnale: %s") % e))
					diagnosticate.add("wait")
				if mort:
					# poll already confirmed child termination/reaping.
					self._emitator = None
			else:
				self._emitator = None
			if self._emitator is not None:
				# Cancellation is already signaled: Event.wait on it would spin the loop. We do
				# not start another thread/process and do not flood the log on persistent errors.
				time.sleep(0.25)
		if eroare is not None:
			raise eroare

	def _fir_ocupat(self, acum):
		# Use process time only to skip the scan on idle receivers. Track each
		# worker independently and discard its history as soon as it disappears.
		proces = fir_din_stat(_citeste("/proc/%d/stat" % self.pid, 4096))
		if not proces or not self._total.adauga(acum, proces[2] + proces[3]):
			self._praguri.clear()
			return None
		active = {}
		for ident, (tid, nume) in _fire_python().items():
			if not tid or tid == self.pid or ident == self.ident:
				continue
			stat = fir_din_stat(_citeste("/proc/%d/task/%d/stat" % (self.pid, tid), 4096))
			if not stat:
				continue
			cheie = (ident, tid)
			prag = active[cheie] = self._praguri.get(cheie) or Prag()
			if prag.adauga(acum, stat[2] + stat[3]):
				return tid, nume, prag.parte
		self._praguri = active
		return None

	def _bucla(self):
		while not self.oprit:
			if self._anulare is None:
				time.sleep(PAS_S)
			elif self._anulare.wait(PAS_S):
				return
			if self.oprit:
				return
			v = fir_din_stat(_citeste("/proc/%d/task/%d/stat" % (self.pid, self.pid), 4096))
			if not v:
				continue
			acum = time.monotonic()
			principal = self.prag.adauga(acum, v[2] + v[3])
			if not principal:
				self.declansator = self._fir_ocupat(acum)
			if principal or self.declansator:
				if self.oprit or os.path.exists(SEMN_FACUT):
					self.oprit = True
					return
				try:
					self.culege_si_trimite()
				except Exception as e:
					print("[HdsProcesorRaport] culegerea: %s" % e)
				self.oprit = True

	def _esantioneaza(self):
		"""SAMPLES signals from a separate process, at real time, in FEREASTRA_S seconds"""
		import subprocess
		import threading
		pas_us = int(FEREASTRA_S * 1000000 / ESANTIOANE)
		cmd = ("i=0; while [ $i -lt %d ]; do kill -%d %d 2>/dev/null || exit 0; usleep %d 2>/dev/null || "
			"sleep %.2f 2>/dev/null || sleep 1; i=$((i+1)); done" % (ESANTIOANE, self.semnal, self.pid, pas_us,
			pas_us / 1000000.0))
		p = subprocess.Popen(["/bin/sh", "-c", cmd], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
			stderr=subprocess.DEVNULL, close_fds=True)
		self._emitator = p
		try:
			self.alte = []
			limita = time.monotonic() + FEREASTRA_S * 6
			pauza = float(FEREASTRA_S) / ESANTIOANE
			exclus = (self.ident, threading.get_ident())
			# while the process sends signals, from the report thread we also take the stacks of other Python threads (STV)
			while not self.oprit and p.poll() is None and time.monotonic() < limita:
				if len(self.alte) < MAX_ESANTIOANE_ALTE:
					try:
						self.alte.append(esantion_alte_fire(exclus=exclus))
					except Exception as e:
						print("[HdsProcesorRaport] stivele celorlalte fire: %s" % e)
						self.alte = [[] for _ in range(MAX_ESANTIOANE_ALTE)]
				time.sleep(pauza)
		finally:
			self._opreste_emitator()

	def culege_si_trimite(self):
		import subprocess
		with open(SEMN_FACUT, "w") as f:
			f.write("%d\n" % int(time.time()))
		self.fisier.seek(0)
		self.fisier.truncate()
		self.fisier.flush()
		a = _instantaneu(self.pid)
		self._esantioneaza()
		b = _instantaneu(self.pid)
		self.fisier.flush()
		stive, alt_fir = stive_principal(_citeste(FISIER_STIVE, 2 * 1024 * 1024), self.ident)
		fd_uri = list(((b.get("bucla") or {}).get("fd") or {}).keys())
		nume_fire = {tid: nume for tid, nume in _fire_python().values() if tid}
		nume_fire.update((tid, nume) for es in self.alte for tid, nume, _ in es if tid)
		text = text_raport(a["fire"], b["fire"], b["t"] - a["t"], a["intr"], b["intr"], a["stat"], b["stat"], a["fe"],
			b["fe"], stive, self.pid, self.prag.parte, procese_a=a["procese"], procese_b=b["procese"],
			bucla_a=a.get("bucla"), bucla_b=b.get("bucla"), cai=cai_descriptori(self.pid, fd_uri), alt_fir=alt_fir,
			alte_fire=text_alte_fire(self.alte, a["fire"], b["fire"], b["t"] - a["t"]),
			nume_fire=nume_fire, declansator=self.declansator)
		with open(FISIER_RAPORT, "w") as f:
			f.write(text)
		try:
			os.remove(FISIER_STIVE)
		except OSError:
			pass
		if os.path.isfile(PROGRAM):
			env = dict(os.environ, HDS_RAPORT_MOTIV="procesor", HDS_RAPORT_DECLANSARE="automata",
				HDS_RAPORT_PROCESOR=FISIER_RAPORT)
			subprocess.run(["/bin/sh", PROGRAM, "raport", "manual"], env=env, stdin=subprocess.DEVNULL,
				stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=600)
		print("[HdsProcesorRaport] raportul de procesor scris (%d esantioane)" % len(stive))


def porneste():
	"""from mytest.py, on the main thread, once per process"""
	global _urmaritor
	if _urmaritor is not None:
		return
	u = Urmaritor()
	u.inregistreaza()
	_urmaritor = u
	u.porneste()
