# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Curatarea zilnica, aleasa separat de golirea manuala a cache-urilor."""
import os
import math
import re
import stat
import threading
import time

def N_(text):
	return text


ZILE = 14
DESCRIERE = N_("Curățare automată: păstrează programările încheiate și jurnalele de cădere 14 zile. "
	"Copiile automate păstrează numărul ales la Copia setărilor; cele făcute de mână rămân.")
_S = {"session": None, "ceas": None, "fir": None}


def configuratie():
	from Components.config import config, ConfigSubsection, ConfigYesNo
	if "hds_curatenie_auto" not in config.content.items:
		config.hds_curatenie_auto = ConfigSubsection()
		config.hds_curatenie_auto.pornit = ConfigYesNo(default=False)
	return config.hds_curatenie_auto.pornit


def stare():
	return bool(configuratie().value)


def alege(da):
	if type(da) is not bool:
		raise ValueError("bool required")
	c = configuratie()
	c.value = da
	c.save()
	from Components.config import configfile
	configfile.save()
	_programare()
	return {"result": True, "pornit": da}


def curataProgramari(timer, acum=None):
	"""Numai lista incheiata; pastreaza repetitiile, cele dezactivate si istoricul recent."""
	limita = (time.time() if acum is None else acum) - ZILE * 86400
	vechi = list(timer.processed_timers)
	def pastreaza(t):
		try:
			sfarsit = float(t.end)
			return bool(t.disabled or t.repeated or not math.isfinite(sfarsit) or sfarsit >= limita or sfarsit <= 0)
		except (AttributeError, TypeError, ValueError):
			return True
	noi = [t for t in vechi if pastreaza(t)]
	if len(noi) == len(vechi):
		return 0
	timer.processed_timers = noi
	try:
		timer.saveTimer()
	except Exception:
		timer.processed_timers = vechi
		raise
	return len(vechi) - len(noi)


def fisiereDeschise(proc="/proc"):
	"""Numai inode-urile, fara nume de fisiere sau continut."""
	rez = set()
	for pid in os.listdir(proc):
		if not pid.isdigit():
			continue
		folder = os.path.join(proc, pid, "fd")
		try:
			for fd in os.listdir(folder):
				try:
					s = os.stat(os.path.join(folder, fd))
					rez.add((s.st_dev, s.st_ino))
				except FileNotFoundError:
					pass
		except FileNotFoundError:
			pass
	return rez


def curataJurnale(foldere, deschise, acum=None, rotite=False):
	"""Fisiere de cadere proprii, regulate, inchise, fara urmarirea legaturilor."""
	limita = (time.time() if acum is None else acum) - ZILE * 86400
	nr = 0
	for folder in set(foldere):
		try:
			fd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
		except OSError:
			continue
		try:
			for name in os.listdir(fd):
				if not (rotite and re.fullmatch(r"hds-[a-z0-9-]+\.log\.[1-9]\d*(?:\.gz)?", name)) and not re.fullmatch(r"enigma2_crash_[A-Za-z0-9_.-]+\.log", name):
					continue
				try:
					s = os.stat(name, dir_fd=fd, follow_symlinks=False)
					if not stat.S_ISREG(s.st_mode) or s.st_mtime >= limita:
						continue
					if deschise is None:
						# Scanning /proc is expensive. Only do it for an actual candidate.
						deschise = fisiereDeschise()
					if (s.st_dev, s.st_ino) in deschise:
						continue
					os.unlink(name, dir_fd=fd)
					nr += 1
				except OSError:
					pass
		finally:
			os.close(fd)
	return nr


def _disc():
	try:
		from Components import HdsJurnale, HdsCopieSetari
		nr = curataJurnale(HdsJurnale.foldereCandidate(), fisiereDeschise())
		copii = 0
		pastrate = int(HdsCopieSetari.config_copie().pastrate.value)
		for m in HdsCopieSetari.medii():
			if not stare():
				break
			copii += HdsCopieSetari.curata_automate(m["punct"], pastrate)
		print("[HdsCuratenieAutomata] jurnale=%d copii=%d" % (nr, copii))
	except Exception as e:
		print("[HdsCuratenieAutomata] disc: %s" % type(e).__name__)


def _pas():
	if not stare():
		return
	try:
		s = _S["session"]
		if not s.nav.getRecordings():
			nr = curataProgramari(s.nav.RecordTimer)
			print("[HdsCuratenieAutomata] programari=%d" % nr)
			if not _S["fir"] or not _S["fir"].is_alive():
				_S["fir"] = threading.Thread(target=_disc, daemon=True)
				_S["fir"].start()
	except Exception as e:
		print("[HdsCuratenieAutomata] programari: %s" % type(e).__name__)
	_programare(86400)


def _programare(secunde=300):
	if not _S["session"]:
		return
	if _S["ceas"]:
		_S["ceas"].stop()
	if stare():
		if _S["ceas"] is None:
			from enigma import eTimer
			_S["ceas"] = eTimer()
			_S["ceas"].callback.append(_pas)
		_S["ceas"].startLongTimer(secunde)


def porneste(session):
	_S["session"] = session
	configuratie()
	_programare()
