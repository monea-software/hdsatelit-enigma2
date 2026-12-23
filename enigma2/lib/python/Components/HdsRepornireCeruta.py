# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsRepornireCeruta.py: who stopped the interface with "killall -9 enigma2". Many plugins and panels written for other
# images restart the interface like this (after an installation, a new list, a theme). SIGKILL cannot be caught, so tools/enigma2.sh
# saw only the 137 code and wrote "stopped unexpectedly; cause: stopped with SIGKILL from outside": in 0.8.0 receiver
# logs there were 79 such stops per day, from 31 receivers, counted as crashes, without knowing who requested them.
#
# Here, for commands given from the interface (os.system, os.popen, subprocess, Console, eConsoleAppContainer), a command that
# stops enigma2 (killall/pkill ... enigma2, kill ... $(pidof enigma2)) writes the requested restart sign beforehand
# (/tmp/hds-repornire-ceruta, ASI7: time= and by=), with the plugin that issued it. enigma2.sh reads it after exit (at most
# 120 s) and writes "enigma2 stopped on request, not a crash (code 137, requested by plugin X: killall -9
# enigma2)". The command runs unchanged; a mistake here never stops the command.
#
# RPC1312A (13.12.2026, report guard): cache clearing requested by a plugin on the interface thread ("sync; echo
# 3 > /proc/sys/vm/drop_caches", CacheFlush at boot and on the blue key) held the interface for up to 56 s (56 of receivers,
# 189 of log packets 05-12.12). os.system with ONLY sync and drop_caches, called from the main thread, now runs in
# the background, in order, on a single thread, and returns 0 immediately; the rest of the commands remain synchronous.

import os
import re
import sys
import time
import threading

SEMN = "/tmp/hds-repornire-ceruta"
# killall/pkill with enigma2 as name (not enigma2.sh, not enigma2-plugin-...), kill on pidof enigma2
_OPRESTE = re.compile(
	r"\b(?:killall|pkill)\b[^;&|\n]*?(?<![\w./-])enigma2(?![\w.-])"
	r"|\bkill\b[^;&|\n]*?(?:\$\(\s*pidof\s+enigma2\s*\)|`\s*pidof\s+enigma2\s*`)")
# before killall/pkill/kill found by _OPRESTE: start of command, a shell separator, "-c" (sh -c), a word that starts a
# command, then at most some prefixes and the program path. Otherwise the word is an argument of another command (grep
# -E 'killall enigma2|init 4' in assistance, 05.12 AS495) and the interface does not stop.
_INAINTE_COMANDA = re.compile(
	r"(?:^|[;&|(`{\n]|\$\(|(?<![\w-])-c|\b(?:then|do|else|exec|nohup|sudo|busybox|xargs|time|env))"
	r"\s*(?:(?:sudo|nohup|exec|busybox|env|setsid|nice(?:\s+-n\s*-?\d+|\s+-\d+)?|ionice(?:\s+-\S+)*"
	r"|timeout(?:\s+-[sk]\s*\S+|\s+-\S+)*\s+\d+[smhd]?)\s+)*(?:/[\w.+-]+)*/?$")
_PERMISE = re.compile(r"[^A-Za-z0-9 ._+:/-]")
_PLUGIN = re.compile(r"/Plugins/(?:Extensions|SystemPlugins)/([^/]+)/")
# a piece of command that only writes to disk and clears cache (no output to read, no effect on the interface)
_GOLIRE = re.compile(r"(?:(?:/usr)?/s?bin/)?sync|echo\s+[123]\s*>\s*/proc/sys/vm/drop_caches")
_REDIRECT = re.compile(r"(?:\s+(?:[12]?>>?\s*/dev/null|2>&1))*$")
_coadaFundal = []
_lacatFundal = threading.Lock()
_firFundal = None
_instalat = False


def _inceputComanda(text, poz):
	"""Does the word at pos start a command? In text between quotes only when quotes are the script of -c (sh -c
	'sleep 2; killall -9 enigma2'), and there it is counted from the start of the script."""
	# the previous text, with common quotes replaced by "x" (a ";" or "|" inside them does not separate commands),
	# and the quote opening the -c script counted as start of command
	masca = []
	ghilimea = None
	script = False
	i = 0
	while i < poz:
		c = text[i]
		if ghilimea:
			if c == ghilimea:
				ghilimea = None
				masca.append("x")
			else:
				masca.append(c if script else "x")
		elif c in "'\"":
			ghilimea = c
			script = re.search(r"(?<![\w-])-c\s*$", "".join(masca)) is not None
			masca.append(";" if script else "x")
		elif c == "\\" and i + 1 < poz:
			masca.append("xx")
			i += 1
		else:
			masca.append(c)
		i += 1
	if ghilimea and not script:
		return False
	return _INAINTE_COMANDA.search("".join(masca)) is not None


def _comandaOprire(text):
	"""First match of _OPRESTE that is actually a command (not an argument), otherwise None."""
	for m in _OPRESTE.finditer(text):
		if _inceputComanda(text, m.start()):
			return m
	return None


def comandaText(cmd):
	"""Text of a command: string, bytes or list of arguments (subprocess, eConsoleAppContainer.execute)."""
	try:
		if isinstance(cmd, bytes):
			return cmd.decode("utf-8", "replace")
		if isinstance(cmd, str):
			return cmd
		if isinstance(cmd, (list, tuple)):
			return " ".join(comandaText(x) for x in cmd)
	except Exception:
		pass
	return ""


def opresteInterfata(text):
	"""Does the command stop enigma2 (interface restart done by plugins)? Expensive search only when both words appear.
	Only killall/pkill/kill started as a command; words in arguments of another command (a search pattern) are not."""
	return bool(text) and "enigma2" in text and "kill" in text and _comandaOprire(text) is not None


def cine(cadre=None):
	"""The plugin from the stack that issued the command ("plugin X"), otherwise the interface file, otherwise "interface"."""
	try:
		f = cadre if cadre is not None else sys._getframe(2)
		fisier = None
		while f is not None:
			# module name first: a .pyc-only plugin can have in its code the path from where it was compiled
			modul = f.f_globals.get("__name__", "") or ""
			if modul.startswith(("Plugins.Extensions.", "Plugins.SystemPlugins.")) and modul.count(".") >= 2:
				return "plugin " + modul.split(".")[2]
			nume = f.f_code.co_filename or ""
			m = _PLUGIN.search(nume)
			if m:
				return "plugin " + m.group(1)
			if modul == "Components.HdsApelLent" or nume.replace("\\", "/").endswith("/Components/HdsApelLent.py"):
				# Measures someone else's call; is not the author of the stop command.
				f = f.f_back
				continue
			if fisier is None and nume and not nume.endswith("HdsRepornireCeruta.py") and "/python3" not in nume:
				fisier = nume.split("/python/")[-1]
			f = f.f_back
		return fisier or "interfata"
	except Exception:
		return "interfata"


def scrieSemn(text, de, semn=None, ora=None):
	"""Mark read by enigma2.sh (time in seconds since 1970, by= only the letters it also keeps)."""
	try:
		semn = semn or SEMN
		comanda = " ".join(text.split())
		m = _comandaOprire(comanda) or _OPRESTE.search(comanda)
		if m:
			comanda = m.group(0)
		# enigma2.sh keeps 80 letters: the command remains whole, the name of the requester is shortened
		comanda = _PERMISE.sub("", comanda)[:60]
		de = "%s: %s" % (_PERMISE.sub("", de)[:max(1, 78 - len(comanda))], comanda)
		nou = semn + ".nou"
		with open(nou, "w") as f:
			f.write("ora=%d\nde=%s\n" % (int(ora if ora is not None else time.time()), de))
		os.rename(nou, semn)
		print("[HdsRepornireCeruta] %s" % de)
		return True
	except Exception as e:
		print("[HdsRepornireCeruta] semnul nu s-a scris: %s" % e)
		return False


def vede(cmd):
	"""Called before every command; never throws."""
	try:
		text = comandaText(cmd)
		if opresteInterfata(text):
			scrieSemn(text, cine())
	except Exception:
		pass


# VIT2212A (22.12.2026): these calls were seen with sys.addaudithook. Python calls such a function for EVERY audited operation, and id() is
# one of them: with the two hooks of the image (here and in HdsJurnalDosare) one id() cost 2.3 microseconds on the PC instead of
# 0.1, ~160 of them in one channel change, thousands in a list. Now only the watched functions of os pass through here.
def inainteDe(nume, vede, eveniment=None):
	"""os.<nume> first tells vede("os.<nume>", arguments), in the form of the audit events of Python; the call itself is not changed."""
	original = getattr(os, nume)
	eveniment = eveniment or "os." + nume

	def argumente(a, k):
		if nume == "rmdir":
			fd = k.get("dir_fd")
			return (a[0] if a else k["path"], -1 if fd is None else fd)
		if nume in ("rename", "replace"):
			fd1, fd2 = k.get("src_dir_fd"), k.get("dst_dir_fd")
			return (a[0] if a else k["src"], a[1] if len(a) > 1 else k["dst"], -1 if fd1 is None else fd1, -1 if fd2 is None else fd2)
		return a

	def apel(*a, **k):
		try:
			vede(eveniment, argumente(a, k))
		except Exception:
			pass
		return original(*a, **k)
	apel.__name__ = apel.__qualname__ = nume
	apel.__doc__ = original.__doc__
	apel._hds_original = original
	# os, posix and the modules already loaded that took the function by its name ("from os import rmdir": Tools/Directories.py, Harddisk.py)
	for modul in list(sys.modules.values()):
		try:
			nume_modul = vars(modul)
			if nume_modul.get(nume) is original:
				nume_modul[nume] = apel
		except Exception:
			continue
	# shutil asks these sets whether a function accepts dir_fd
	for multime in ("supports_dir_fd", "supports_fd", "supports_follow_symlinks"):
		cunoscute = getattr(os, multime, None)
		if isinstance(cunoscute, set) and original in cunoscute:
			cunoscute.add(apel)
	return apel


def auditSemnal(eveniment, argumente):
	"""Direct plugin calls do not pass through the command launcher."""
	if eveniment != "os.kill":
		return
	try:
		pid, semnal = argumente
		# Signal zero is a check; other signals can be diagnostic or a real crash.
		if pid == os.getpid() and semnal in (1, 9, 15):
			scrieSemn("os.kill enigma2 semnal %d" % semnal, cine())
	except Exception:
		pass


def numaiGolireCache(text):
	"""Does the command have only sync and echo N > /proc/sys/vm/drop_caches (with ; && || or newline between them)?"""
	if not text or "sync" not in text and "drop_caches" not in text:
		return False
	parti = [p.strip() for p in re.split(r";|&&|\|\||\n", text)]
	parti = [p for p in parti if p]
	return bool(parti) and all(_GOLIRE.fullmatch(_REDIRECT.sub("", p)) for p in parti)


def _lucreazaFundal():
	global _firFundal
	while True:
		with _lacatFundal:
			if not _coadaFundal:
				_firFundal = None
				return
			functie, a, k = _coadaFundal.pop(0)
		try:
			functie(*a, **k)
		except Exception as e:
			print("[HdsRepornireCeruta] golirea cache-ului in fundal: %s" % e)


def inFundal(functie, a, k):
	"""Puts command in the background thread queue (order is preserved); True if it started or was already running."""
	global _firFundal
	with _lacatFundal:
		_coadaFundal.append((functie, a, k))
		if _firFundal is not None:
			return True
		try:
			_firFundal = threading.Thread(target=_lucreazaFundal, name="hds-golire-cache")
			_firFundal.daemon = True
			_firFundal.start()
			return True
		except Exception:
			_coadaFundal.pop()
			_firFundal = None
			return False


def _infasoara(functie, alege, fundal=False):
	def comanda(*a, **k):
		cmd = alege(a, k)
		vede(cmd)
		if fundal:
			try:
				if threading.current_thread() is threading.main_thread() and numaiGolireCache(comandaText(cmd)):
					if inFundal(functie, a, k):
						return 0
			except Exception:
				pass
		return functie(*a, **k)
	comanda.__name__ = getattr(functie, "__name__", "comanda")
	comanda.__doc__ = getattr(functie, "__doc__", None)
	comanda._hds_original = functie
	return comanda


def instaleaza(enigma=None):
	"""Only once, at interface startup (mytest.py)."""
	global _instalat
	if _instalat:
		return
	_instalat = True
	# Before the syscall; installed before any plugin is loaded, so none has kept the original. Does not change the signal and does
	# not claim to see a SIGKILL sent by another process.
	inainteDe("kill", auditSemnal)
	primul = lambda a, k: a[0] if a else k.get("cmd", k.get("command", k.get("args")))
	os.system = _infasoara(os.system, primul, fundal=True)
	os.popen = _infasoara(os.popen, primul)
	try:
		import subprocess
		init = subprocess.Popen.__init__

		def __init__(self, *a, **k):
			vede(a[0] if a else k.get("args"))
			return init(self, *a, **k)
		subprocess.Popen.__init__ = __init__
	except Exception as e:
		print("[HdsRepornireCeruta] subprocess: %s" % e)
	try:
		if enigma is None:
			import enigma
		clasa = enigma.eConsoleAppContainer
		executa = clasa.execute
		clasa.execute = _infasoara(executa, lambda a, k: list(a[1:]))
	except Exception:
		# native type from eConsoleImpl (mytest.py) does not receive attributes: command is seen in Components.Console (ePopen,
		# eBatch passes through it); a plugin that calls eConsoleAppContainer().execute directly remains unseen
		try:
			from Components import Console
			ePopen = Console.Console.ePopen
			if not hasattr(ePopen, "_hds_original"):
				Console.Console.ePopen = _infasoara(ePopen, lambda a, k: a[1] if len(a) > 1 else k.get("cmd"))
		except Exception as e:
			print("[HdsRepornireCeruta] Console: %s" % e)
