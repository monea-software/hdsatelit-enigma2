# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsJurnale.py: system logs and crash logs. A single logic for on-screen displays (Screens/LogManager.py:
# HdsLogManager, LogInfo, HdsLogManagerViewLog; Screens/HdsCrashlogAutoSubmit.py) and for web pages
# /system-logs and /crash-logs (Plugins/Extensions/HdsWebControl/jurnale_sistem_web.py).
#
# - initConfig(): config.logmanager (debugloglimit, daysloglimit), done at first use; on the TV it cannot be changed from any
#   screen, the "Information" screen shows them. initConfigCadere(): config.plugins.crashlogautosubmit
#   (sendAnonCrashlog, addNetwork), with the names required by main/bsod.cpp, which reads them directly from /etc/enigma2/settings.
# - initConfigDetaliat(), puneJurnalDetaliat(): "Detailed log" (config.crash.enabledebug, read by tools/enigma2.sh.in at
#   interface boot), changed from Log Manager (GREEN) and from /system-logs; pazaDetaliat() and start() (from
#   mytest.py) keep enigma2-debug.log under PLAFON_DETALIAT.
#   The check is done in config.content.items: ConfigSubsection.__getattr__ raises KeyError, not AttributeError.
# - listaJurnale(): files in CALE_JURNALE, newest first. citesteJurnal(): text of a log, at most
#   MARIME_MAX_AFISATA bytes from the end (like on TV). stergeFisier(): deletion, after the screen prompt.
# - foldereCandidate(), cautaJurnaleCadere(): enigma2_crash_*.log logs from CALE_PRINCIPALA (where bsod.cpp writes), from
#   any folder under /media and /run/media, from /home/root and from /tmp.
# - For the web interface: caleJurnal(name) and caleCadere(path) provide the path only for a file in the current list,
#   without symbolic links and without paths outside the above folders; faraSecrete() removes rows with the web token
#   or passwords (same rule as raw text in safe mode, Components/HdsModSigur.py).
#
# The file imports nothing from enigma2 on load: PC tests load it without a receiver.

import os
import time

CALE_JURNALE = "/home/root/logs/"
# a larger log is read only at the last portion
MARIME_MAX_AFISATA = 512 * 1024

# crash logs: bsod.cpp writes to CRASH_LOG_DIR = /home/root/logs (mytest.py same, hds-watchdog.py creates the folder)
CALE_PRINCIPALA = "/home/root/logs"
FOLDERE_DE_BAZA = ("/media", "/run/media")
FOLDERE_SUPLIMENTARE = ("/home/root", "/tmp")
PREFIX_CADERE = "enigma2_crash_"
SUFIX_CADERE = ".log"

LIMITA_DEPANARE_IMPLICITA = 5
ZILE_IMPLICITE = 14

# "Detailed log" (config.crash.enabledebug, read by tools/enigma2.sh.in at interface boot): the file where enigma2 writes
# with ENIGMA_DEBUG_LVL=4 and its guard (pazaDetaliat): over PLAFON_DETALIAT only the last PASTREAZA_DETALIAT
# bytes remain; a size read at PAZA_DETALIAT_MS. The boot script sets a threshold only in the diagnostic image
# (HDS_DEPANARE) and only at boot; with the setting, without the guard, the log would grow without limit in internal memory.
CALE_DETALIAT = "/home/root/logs/enigma2-debug.log"
PLAFON_DETALIAT = 8 * 1024 * 1024   # same threshold as the diagnostic image in enigma2.sh.in
PASTREAZA_DETALIAT = 4 * 1024 * 1024
PAZA_DETALIAT_MS = 5 * 60 * 1000


def _(text):
	try:
		import builtins
		return builtins._(text)
	except (AttributeError, ImportError, NameError):
		return text


# ------------------------------------------------------------------ settings

def initConfig(config=None):
	"""config.logmanager: how many debug logs to keep and after how many days to delete old ones."""
	if config is None:
		from Components.config import config
	if "logmanager" in config.content.items:
		return
	from Components.config import ConfigSubsection, ConfigNumber
	config.logmanager = ConfigSubsection()
	config.logmanager.debugloglimit = ConfigNumber(default=LIMITA_DEPANARE_IMPLICITA)
	config.logmanager.daysloglimit = ConfigNumber(default=ZILE_IMPLICITE)


def initConfigCadere(config=None):
	"""config.plugins.crashlogautosubmit: EXACT names required by bsod.cpp, do not rename."""
	if config is None:
		from Components.config import config
	if "crashlogautosubmit" in config.plugins.content.items:
		return
	from Components.config import ConfigSubsection, ConfigYesNo
	config.plugins.crashlogautosubmit = ConfigSubsection()
	config.plugins.crashlogautosubmit.sendAnonCrashlog = ConfigYesNo(default=True)
	config.plugins.crashlogautosubmit.addNetwork = ConfigYesNo(default=False)


def initConfigDetaliat(config=None):
	"""config.crash.enabledebug: "Detailed log" (line 825 from TODO, P4). The name is the one read by tools/enigma2.sh.in
	(grep "^config.crash.enabledebug=true" in /etc/enigma2/settings): enabled, the next interface writes to
	CALE_DETALIAT with ENIGMA_DEBUG_LVL=4. Disabled by default; does not enter the settings copy (HdsCopieSetari.SCOT)."""
	if config is None:
		from Components.config import config
	try:
		return config.crash.enabledebug          # already done (ConfigSubsection gives KeyError when missing)
	except (AttributeError, KeyError):
		pass
	from Components.config import ConfigSubsection, ConfigYesNo
	if "crash" not in config.content.items:
		config.crash = ConfigSubsection()
	if "enabledebug" not in config.crash.content.items:
		config.crash.enabledebug = ConfigYesNo(default=False)
	return config.crash.enabledebug


def jurnalDetaliat(config=None):
	"""True when detailed log is enabled (for next interface startup)."""
	try:
		return bool(initConfigDetaliat(config).value)
	except Exception:
		return False


def puneJurnalDetaliat(pornit, config=None, configfile=None):
	"""Starts or stops detailed log and writes /etc/enigma2/settings immediately (startup script reads
	the file, not memory). Returns new value."""
	element = initConfigDetaliat(config)
	element.value = bool(pornit)
	element.save()
	if configfile is None:
		from Components.config import configfile
	configfile.save()
	return element.value


def detaliatActiv():
	"""True when current interface writes detailed log (ENIGMA_DEBUG_LVL from its environment, set by enigma2.sh)."""
	return bool(os.environ.get("ENIGMA_DEBUG_LVL"))


def pazaDetaliat(cale=None, plafon=None, pastreaza=None):
	"""Keeps CALE_DETALIAT under PLAFON_DETALIAT: over it, only the last PASTREAZA_DETALIAT bytes remain (from a
	line start), with a line in front saying the beginning was cut. enigma2 writes to the file with ">>" (O_APPEND):
	after cutting, its new lines go to the new end; those written at the exact moment of cutting may be lost. Returns
	the cut size (0 when nothing was cut)."""
	cale = cale or CALE_DETALIAT
	plafon = PLAFON_DETALIAT if plafon is None else plafon
	pastreaza = PASTREAZA_DETALIAT if pastreaza is None else pastreaza
	try:
		if os.path.islink(cale):
			return 0
		marime = os.path.getsize(cale)
	except OSError:
		return 0
	if marime <= plafon:
		return 0
	try:
		with open(cale, "r+b") as f:
			f.seek(max(0, marime - pastreaza))
			coada = f.read(pastreaza)
			rand = coada.find(b"\n")
			if 0 <= rand < len(coada) - 1:
				coada = coada[rand + 1:]
			antet = ("[HdsJurnale] %s: inceputul jurnalului (%d KB) s-a taiat, raman ultimii %d KB\n" % (
				time.strftime("%Y-%m-%d %H:%M:%S"), marime // 1024, len(coada) // 1024)).encode("ascii")
			f.seek(0)
			f.write(antet + coada)
			f.truncate()
		return marime
	except OSError as e:
		print("[HdsJurnale] paza jurnalului detaliat:", e)
		return 0


class _PazaDetaliat(object):
	"""A size read at PAZA_DETALIAT_MS (and one at 20 s after boot). Always runs, even with the setting
	off: a log left large from a previous boot is also cut; costs a stat()."""

	def __init__(self):
		from enigma import eTimer
		self.ceas = eTimer()
		self.ceas.callback.append(self.pas)
		self.ceas.start(20000, True)

	def pas(self):
		try:
			taiat = pazaDetaliat()
			if taiat:
				print("[HdsJurnale] jurnalul detaliat avea %d KB: taiat" % (taiat // 1024))
		finally:
			self.ceas.start(PAZA_DETALIAT_MS, True)


_paza = []


def porneste():
	"""From mytest.py, once: detailed log size guard."""
	if not _paza:
		_paza.append(_PazaDetaliat())


def limite(config=None):
	"""(debug logs kept, days) from config.logmanager, as in "Information" screen."""
	if config is None:
		initConfig()
		from Components.config import config
	try:
		return int(config.logmanager.debugloglimit.value), int(config.logmanager.daysloglimit.value)
	except Exception:
		return LIMITA_DEPANARE_IMPLICITA, ZILE_IMPLICITE


# ------------------------------------------------------------------ system logs

def listaJurnale(dosar=None):
	"""[(mtime, name, size)] for files in folder, newest first. A missing folder (emulator, receiver with nothing
	written yet) gives empty list."""
	dosar = dosar or CALE_JURNALE
	try:
		intrari = []
		for nume in os.listdir(dosar):
			cale = os.path.join(dosar, nume)
			if os.path.isfile(cale):
				intrari.append((os.path.getmtime(cale), nume, os.path.getsize(cale)))
		intrari.sort(reverse=True)
		return intrari
	except OSError:
		return []


def textRand(nume, marime, mtime):
	"""Row in screen list: name, size in KB and date."""
	return "%s   (%.0f KB, %s)" % (nume, marime / 1024.0, time.strftime("%Y-%m-%d %H:%M", time.localtime(mtime)))


def textData(mtime):
	return time.strftime("%Y-%m-%d %H:%M", time.localtime(mtime))


def citesteJurnal(cale, limita=None):
	"""Text of a log; over `limita` bytes only the last portion, with a mark at the beginning (like on TV)."""
	limita = MARIME_MAX_AFISATA if limita is None else limita
	if cale.endswith("hds-interfata.log"):
		try:
			# FLH2112A: the last rows of the interface log are in RAM until someone reads it
			from Tools.HdsJurnalInterfata import pe_disc
			pe_disc()
		except Exception:
			pass
	try:
		marime = os.path.getsize(cale)
		with open(cale, "r", encoding="utf-8", errors="replace") as f:
			if marime > limita:
				f.seek(marime - limita)
				continut = _("[... începutul jurnalului e omis, fișier prea mare ...]\n") + f.read()
			else:
				continut = f.read()
	except OSError as eroare:
		continut = _("Nu am putut citi fișierul: %s") % eroare
	return continut or _("(jurnal gol)")


def stergeFisier(cale):
	"""Delete file (after screen prompt); True if it no longer exists."""
	try:
		os.remove(cale)
	except OSError:
		pass
	return not os.path.lexists(cale)


def informatii(jurnale=None, config=None):
	"""(folder, how many files, MB total, debug logs kept, days) for "Information" screen."""
	jurnale = listaJurnale() if jurnale is None else jurnale
	total = sum(marime for _m, _n, marime in jurnale)
	pastrate, zile = limite(config)
	return CALE_JURNALE, len(jurnale), total / (1024.0 * 1024.0), pastrate, zile


# ------------------------------------------------------------------ system log and services (0.6.7)

FISIER_SYSLOG = "/etc/syslog-startup.conf"


def rotireJurnal(cale=None):
	"""(file, KB per file, old files) from /etc/syslog-startup.conf (busybox syslogd), or None"""
	try:
		with open(cale or FISIER_SYSLOG, encoding="utf-8", errors="replace") as f:
			text = f.read(8192)
	except (OSError, IOError):
		return None
	v = {}
	for rand in text.splitlines():
		cheie, semn, rest = rand.partition("=")
		if semn and not cheie.strip().startswith("#"):
			v[cheie.strip()] = rest.split("#", 1)[0].strip()
	try:
		return v.get("LOGFILE", ""), int(v.get("ROTATESIZE", "0")), int(v.get("ROTATEGENS", "0"))
	except ValueError:
		return None


def textJurnalSistem(cale=None):
	"""Where the system log is kept, in plain language"""
	r = rotireJurnal(cale)
	if not r or not r[0]:
		return _("Jurnalul sistemului nu se păstrează pe disc în această imagine.")
	fisier, kb, vechi = r
	return _("%s, păstrat pe disc: %d fișiere vechi de câte %d KB; după o oprire necurată, copia lui în "
		"messages.cadere.") % (fisier, vechi, kb)


def randuriInformatii(cale_syslog=None, servicii=None):
	"""[(label, text)] in addition to information(): system log and system services (watchdog
	status, Components/HdsPaznic.stareServicii)"""
	if servicii is None:
		try:
			from Components import HdsPaznic
			servicii = HdsPaznic.stareServicii()["text"]
		except Exception:
			servicii = ""
	rez = [(_("Jurnalul sistemului"), textJurnalSistem(cale_syslog))]
	if servicii:
		rez.append((_("Serviciile de sistem"), servicii))
	return rez


# ------------------------------------------------------------------ crash logs

def asiguraDirectorPrincipal():
	"""Does CALE_PRINCIPALA if missing (on screen opening); never crashes."""
	try:
		if not os.path.isdir(CALE_PRINCIPALA):
			os.makedirs(CALE_PRINCIPALA, exist_ok=True)
	except OSError:
		pass


def foldereCandidate():
	candidate = [CALE_PRINCIPALA]
	for baza in FOLDERE_DE_BAZA:
		try:
			for nume in os.listdir(baza):
				cale = os.path.join(baza, nume)
				if os.path.isdir(cale) and cale not in candidate:
					candidate.append(cale)
		except OSError:
			pass
	for cale in FOLDERE_SUPLIMENTARE:
		if cale not in candidate:
			candidate.append(cale)
	return candidate


def esteJurnalCadere(nume):
	return nume.startswith(PREFIX_CADERE) and nume.endswith(SUFIX_CADERE)


def cautaJurnaleCadere(foldere=None):
	"""[(path, name, size, mtime)] for enigma2_crash_*.log files in all candidate folders, newest first.
	A folder that cannot be read does not stop searching in others."""
	gasite = []
	vazute = set()
	for folder in (foldereCandidate() if foldere is None else foldere):
		try:
			nume_fisiere = os.listdir(folder)
		except OSError:
			continue
		for nume in nume_fisiere:
			if not esteJurnalCadere(nume):
				continue
			cale = os.path.join(folder, nume)
			if cale in vazute:
				continue
			vazute.add(cale)
			try:
				stare = os.stat(cale)
			except OSError:
				continue
			gasite.append((cale, nume, stare.st_size, stare.st_mtime))
	gasite.sort(key=lambda t: t[3], reverse=True)
	return gasite


# ------------------------------------------------------------------ web interface guard

def _inauntru(cale, dosar):
	real = os.path.realpath(cale)
	baza = os.path.realpath(dosar)
	return real == baza or real.startswith(baza.rstrip(os.sep) + os.sep)


def caleJurnal(nume, dosar=None, jurnale=None):
	"""Path of log `nume` from CALE_JURNALE, only if it is in the current list, is not a symbolic link and remains in the
	folder; otherwise None."""
	dosar = dosar or CALE_JURNALE
	if not nume or "/" in nume or "\\" in nume or nume in (".", "..") or "\x00" in nume:
		return None
	jurnale = listaJurnale(dosar) if jurnale is None else jurnale
	if nume not in [n for _m, n, _s in jurnale]:
		return None
	cale = os.path.join(dosar, nume)
	if os.path.islink(cale) or not _inauntru(cale, dosar) or not os.path.isfile(cale):
		return None
	return cale


def caleCadere(cale, gasite=None):
	"""Path of a crash log, only if it is in the current list (cautaJurnaleCadere), is not a symbolic link and its
	folder is one of the candidate folders; otherwise None."""
	if not cale or "\x00" in cale or ".." in cale.replace(os.sep, "/").split("/"):
		return None
	gasite = cautaJurnaleCadere() if gasite is None else gasite
	if cale not in [g[0] for g in gasite]:
		return None
	dosar = os.path.dirname(cale)
	if os.path.islink(cale) or not os.path.isfile(cale) or not _inauntru(cale, dosar):
		return None
	if not esteJurnalCadere(os.path.basename(cale)):
		return None
	return cale


def faraSecrete(text):
	"""Full text of the log (RULE 0, ASI7: in image nothing is masked until after 1.0; before, lines with web
	token, passwords, PIN codes and keys were removed). Name remains for the web page calling it."""
	return text
