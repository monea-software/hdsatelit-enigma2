# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Limited proc inventory, without opening targets and without external processes.

The enumerated number and sampled classes have distinct coverage. A descriptor
may disappear or be reused between calls; differences do not assign owners.
"""
import errno
import json
import os
import threading
import time

MAX_INTRARI = 8192
MAX_TINTE = 64
MAX_TINTA = 256
BUGET_S = 0.25
INTERVAL_S = 30.0
RACIRE_S = 60.0


def _utc():
	return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _eroare(e):
	return {"error": type(e).__name__, "errno": getattr(e, "errno", None)}


def _citeste(cale, maxim):
	with open(cale, "r", encoding="utf-8", errors="replace") as f:
		text = f.read(maxim + 1)
	if len(text) > maxim:
		raise ValueError("proc prea mare")
	return text


def _identitate(baza, pid):
	text = _citeste(os.path.join(baza, "stat"), 4096)
	# comm may contain spaces and parentheses. Field 22 is the 20th after comm.
	inceput, sfarsit = text.find("("), text.rfind(")")
	if int(text[:inceput].strip()) != pid or sfarsit <= inceput:
		raise ValueError("PID invalid")
	return {"pid": pid, "starttime": int(text[sfarsit + 1:].split()[19])}


def _limite(baza):
	for rand in _citeste(os.path.join(baza, "limits"), 8192).splitlines():
		if rand.startswith("Max open files"):
			valori = rand[len("Max open files"):].split()
			return {"soft": int(valori[0]) if valori[0] != "unlimited" else "unlimited",
				"hard": int(valori[1]) if valori[1] != "unlimited" else "unlimited"}
	raise ValueError("limita lipsa")


def _tip(tinta):
	if tinta.startswith("socket:["):
		return "socket"
	if tinta.startswith("pipe:["):
		return "pipe"
	if tinta.startswith("anon_inode:"):
		return tinta if tinta in ("anon_inode:[eventfd]", "anon_inode:[eventpoll]",
			"anon_inode:inotify", "anon_inode:[timerfd]", "anon_inode:[signalfd]") else "anon_inode"
	if tinta.startswith("/"):
		return "path"  # No stat/open: can be a file, device, directory, or deleted file.
	return "other"


def esantion(proc="/proc", pid=None, masca=None, stop=None, buget=BUGET_S):
	"""Only on worker. Budget checked between syscalls, does not interrupt a blocked syscall."""
	pid = os.getpid() if pid is None else int(pid)
	baza = os.path.join(proc, str(pid))
	inceput = time.monotonic()
	r = {"utc": _utc(), "monotonic": inceput, "state": "unavailable", "pid": pid,
		"count": None, "enumeration_complete": False, "types": {}, "targets": {},
		"sampled": 0, "vanished": 0, "denied": 0, "types_complete": False,
		"observer_fd_possible": pid == os.getpid()}

	def verifica():
		if stop is not None and stop.is_set():
			raise InterruptedError("cancelled")
		if time.monotonic() - inceput >= buget:
			raise TimeoutError("budget")

	try:
		verifica()
		r["identity"] = _identitate(baza, pid)
		verifica()
		try:
			r["limits"] = _limite(baza)
		except (OSError, ValueError, IndexError) as e:
			r["limits_error"] = _eroare(e)
			if getattr(e, "errno", None) in (errno.EMFILE, errno.ENFILE):
				raise
		verifica()
		nume = []
		with os.scandir(os.path.join(baza, "fd")) as it:
			for intrare in it:
				verifica()
				if intrare.name.isdigit():
					if len(nume) >= MAX_INTRARI:
						break
					nume.append(intrare.name)
			else:
				r["enumeration_complete"] = True
		r["count"] = len(nume)
		# Stable order makes the same FDs comparable; new ones from the top are included.
		nume.sort(key=int)
		selectate = nume if len(nume) <= MAX_TINTE else nume[:MAX_TINTE // 2] + nume[-MAX_TINTE // 2:]
		for fd in selectate:
			verifica()
			try:
				tinta = os.readlink(os.path.join(baza, "fd", fd))
				tip = _tip(tinta)
				# Mask before ceiling and memory, no truncated secret fragment.
				curat = masca(tinta) if masca is not None else None
				if curat is None:
					raise ValueError("masca lipsa")
				r["targets"][fd] = {"type": tip, "target": curat[:MAX_TINTA],
					"truncated": len(curat) > MAX_TINTA}
				r["types"][tip] = r["types"].get(tip, 0) + 1
				r["sampled"] += 1
			except OSError as e:
				if e.errno == errno.ENOENT:
					r["vanished"] += 1
				elif e.errno in (errno.EACCES, errno.EPERM):
					r["denied"] += 1
				else:
					raise
		verifica()
		identitate_finala = _identitate(baza, pid)
		verifica()
		if identitate_finala != r["identity"]:
			r.update(state="identity_changed", count=None, targets={}, types={}, sampled=0)
			return r
		r["state"] = "ok"
		r["types_complete"] = r["enumeration_complete"] and r["sampled"] == r["count"]
	except (OSError, ValueError, IndexError) as e:
		r.update(_eroare(e))
		r["state"] = ("cancelled" if isinstance(e, InterruptedError) else
			"timeout" if isinstance(e, TimeoutError) else
			"emfile" if getattr(e, "errno", None) in (errno.EMFILE, errno.ENFILE) else "unavailable")
		# No unverified identity provides targets or differences.
		r.update(targets={}, types={}, sampled=0, types_complete=False)
	r["duration_ms"] = round((time.monotonic() - inceput) * 1000, 3)
	return r


def diferenta(vechi, nou):
	if not vechi or any(x.get("state") != "ok" for x in (vechi, nou)) or vechi.get("identity") != nou.get("identity"):
		return {"comparable": False}
	a, b = vechi["targets"], nou["targets"]
	r = {"comparable": True, "previous_utc": vechi["utc"], "scope": "sampled_fd_targets",
		"added": {k: v for k, v in b.items() if k not in a},
		"removed": {k: v for k, v in a.items() if k not in b},
		"changed": {k: {"before": a[k], "after": b[k]} for k in a.keys() & b.keys() if a[k] != b[k]}}
	if vechi["enumeration_complete"] and nou["enumeration_complete"]:
		r["count_delta"] = nou["count"] - vechi["count"]
	r["type_deltas_sampled"] = {k: nou["types"].get(k, 0) - vechi["types"].get(k, 0)
		for k in vechi["types"].keys() | nou["types"].keys()}
	return r


def _tipuriLaLimita():
	"""Sample slots without opening a directory, importing modules or retaining paths."""
	tipuri = {}
	try:
		limita = os.sysconf("SC_OPEN_MAX")
	except (AttributeError, OSError, ValueError):
		return {}
	n = min(limita, MAX_TINTE)
	pana = time.monotonic() + BUGET_S
	for i in range(n):
		if time.monotonic() >= pana:
			break
		try:
			tip = _tip(os.readlink("/proc/self/fd/%d" % (i * limita // n)))
		except OSError:
			continue
		tipuri[tip] = tipuri.get(tip, 0) + 1
	return tipuri


class Inventar(object):
	"""A worker without a queue; the caller does not wait for I/O and does not open files."""
	def __init__(self):
		self.lacat = threading.Lock()
		self.activ = False
		self.urmator = 0.0
		self.ultim = None
		self.stare = {"state": "not_sampled"}
		self.presiune = None
		self.generatie = 0

	def eroare(self, e, operatie, jurnal):
		if getattr(e, "errno", None) in (errno.EMFILE, errno.ENFILE):
			self._laLimita(e.errno, operatie, jurnal)

	def _laLimita(self, cod, operatie, jurnal, faza=None):
		with self.lacat:
			acum = time.monotonic()
			anunta = self.stare.get("state") != "emfile" or acum >= self.urmator
			self.generatie += 1
			self.urmator = acum + RACIRE_S
			self.stare = dict(state="emfile", utc=_utc(), pid=os.getpid(), operation=operatie, errno=cod,
				cached_utc=self.ultim.get("utc") if self.ultim else None)
			r = dict(self.stare)
			if faza:
				r["phase"] = faza
			if self.ultim:
				r.update(cached_identity=self.ultim.get("identity"), cached_count=self.ultim.get("count"),
					cached_limits=self.ultim.get("limits"))
		if anunta:
			# The network or command worker can still read proc links at EMFILE.
			r["sampled_types"] = _tipuriLaLimita()
			with self.lacat:
				self.presiune = r
			self._scrie(jurnal, r)

	@staticmethod
	def _scrie(jurnal, r):
		try:
			text = json.dumps(r, ensure_ascii=True, sort_keys=True)
			# hds-interfata.log drops whole lines above 16 KiB. Keep the full
			# masked sample in memory for info, but always log a usable summary.
			if len(text) > 15000:
				rezumat = dict(r, targets_omitted=True)
				rezumat.pop("targets", None)
				rezumat["delta"] = {k: v for k, v in r.get("delta", {}).items()
					if k not in ("added", "removed", "changed")}
				text = json.dumps(rezumat, ensure_ascii=True, sort_keys=True)
			jurnal("FD " + text)
		except Exception:
			pass  # The existing stdout path may be closed; we do not open another.

	def cere(self, operatie, faza, masca, jurnal, stop=None, proc="/proc", pid=None):
		with self.lacat:
			if self.activ or time.monotonic() < self.urmator or (stop is not None and stop.is_set()):
				return
			self.activ = True
			self.urmator = time.monotonic() + INTERVAL_S
			generatie = self.generatie

		def lucru():
			try:
				r = esantion(proc, pid, masca, stop)
				if r["state"] == "emfile":
					self._laLimita(r["errno"], operatie, jurnal, faza)
					return
				r.update(operation=operatie, phase=faza)
				with self.lacat:
					r["delta"] = diferenta(self.ultim, r)
					if r["state"] == "ok":
						self.ultim = r
					# Do not delete an EMFILE that appeared more recently in another thread.
					if self.generatie == generatie:
						self.stare = {k: r[k] for k in ("state", "utc", "pid")}
				self._scrie(jurnal, r)
			except Exception as e:
				with self.lacat:
					self.stare = dict(state="unavailable", **_eroare(e))
			finally:
				with self.lacat:
					self.activ = False

		try:
			fir = threading.Thread(target=lucru, name="hds-inventar-fd", daemon=True)
			fir.start()
		except Exception as e:
			with self.lacat:
				self.activ = False
				self.stare = dict(state="start_failed", **_eroare(e))
			self.eroare(e, operatie, jurnal)

	def raport(self):
		with self.lacat:
			# Published references are immutable after the sample ends.
			return {"current": dict(self.stare), "worker_active": self.activ, "last_sample": self.ultim,
				"last_pressure": self.presiune}
