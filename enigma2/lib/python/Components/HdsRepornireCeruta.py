# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsRepornireCeruta.py: cine a oprit interfata cu „killall -9 enigma2”. Multe pluginuri si panouri scrise pentru celelalte
# imagini repornesc interfata asa (dupa o instalare, o lista noua, o tema). SIGKILL nu se poate prinde, deci tools/enigma2.sh
# vedea numai codul 137 si scria „s-a oprit neasteptat; cauza: oprita cu SIGKILL din afara”: in jurnalele receptoarelor
# 0.8.0 erau 79 de asemenea opriri pe zi, de la 31 de receptoare, numarate drept caderi, fara sa se stie cine le-a cerut.
#
# Aici, la comenzile date din interfata (os.system, os.popen, subprocess, Console, eConsoleAppContainer), o comanda care
# opreste enigma2 (killall/pkill ... enigma2, kill ... $(pidof enigma2)) scrie inainte semnul repornirii cerute
# (/tmp/hds-repornire-ceruta, ASI7: ora= si de=), cu pluginul care a dat-o. enigma2.sh il citeste dupa iesire (cel mult
# 120 s) si scrie „enigma2 oprita la cerere, nu e o cadere (cod 137, ceruta de plugin X: killall -9 enigma2)”.
# Comanda ruleaza neschimbata; o greseala aici nu opreste niciodata comanda.

import os
import re
import sys
import time

SEMN = "/tmp/hds-repornire-ceruta"
# killall/pkill cu enigma2 ca nume (nu enigma2.sh, nu enigma2-plugin-...), kill pe pidof enigma2
_OPRESTE = re.compile(
	r"\b(?:killall|pkill)\b[^;&|\n]*?(?<![\w./-])enigma2(?![\w.-])"
	r"|\bkill\b[^;&|\n]*?(?:\$\(\s*pidof\s+enigma2\s*\)|`\s*pidof\s+enigma2\s*`)")
_PERMISE = re.compile(r"[^A-Za-z0-9 ._+:/-]")
_PLUGIN = re.compile(r"/Plugins/(?:Extensions|SystemPlugins)/([^/]+)/")
_instalat = False


def comandaText(cmd):
	"""Textul unei comenzi: sir, octeti sau lista de argumente (subprocess, eConsoleAppContainer.execute)."""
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
	"""Comanda opreste enigma2 (repornirea interfetei facuta de pluginuri)? Cautarea scumpa numai cand apar ambele cuvinte."""
	return bool(text) and "enigma2" in text and "kill" in text and _OPRESTE.search(text) is not None


def cine(cadre=None):
	"""Pluginul din stiva care a dat comanda ("plugin X"), altfel fisierul interfetei, altfel "interfata"."""
	try:
		f = cadre if cadre is not None else sys._getframe(2)
		fisier = None
		while f is not None:
			# numele modulului intai: un plugin numai .pyc poate avea in cod calea de unde a fost compilat
			modul = f.f_globals.get("__name__", "") or ""
			if modul.startswith(("Plugins.Extensions.", "Plugins.SystemPlugins.")) and modul.count(".") >= 2:
				return "plugin " + modul.split(".")[2]
			nume = f.f_code.co_filename or ""
			m = _PLUGIN.search(nume)
			if m:
				return "plugin " + m.group(1)
			if fisier is None and nume and not nume.endswith("HdsRepornireCeruta.py") and "/python3" not in nume:
				fisier = nume.split("/python/")[-1]
			f = f.f_back
		return fisier or "interfata"
	except Exception:
		return "interfata"


def scrieSemn(text, de, semn=None, ora=None):
	"""Semnul citit de enigma2.sh (ora in secunde de la 1970, de= numai literele pe care le pastreaza si el)."""
	try:
		semn = semn or SEMN
		comanda = " ".join(text.split())
		m = _OPRESTE.search(comanda)
		if m:
			comanda = m.group(0)
		# enigma2.sh pastreaza 80 de litere: comanda ramane intreaga, numele celui care a cerut-o se scurteaza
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
	"""Chemat inaintea fiecarei comenzi; nu arunca niciodata."""
	try:
		text = comandaText(cmd)
		if opresteInterfata(text):
			scrieSemn(text, cine())
	except Exception:
		pass


def _infasoara(functie, alege):
	def comanda(*a, **k):
		vede(alege(a, k))
		return functie(*a, **k)
	comanda.__name__ = getattr(functie, "__name__", "comanda")
	comanda.__doc__ = getattr(functie, "__doc__", None)
	comanda._hds_original = functie
	return comanda


def instaleaza(enigma=None):
	"""O singura data, la pornirea interfetei (mytest.py)."""
	global _instalat
	if _instalat:
		return
	_instalat = True
	primul = lambda a, k: a[0] if a else k.get("cmd", k.get("command", k.get("args")))
	os.system = _infasoara(os.system, primul)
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
		# tipul nativ din eConsoleImpl (mytest.py) nu primeste atribute: comanda se vede in Components.Console (ePopen,
		# eBatch trece prin el); un plugin care cheama direct eConsoleAppContainer().execute ramane nevazut
		try:
			from Components import Console
			ePopen = Console.Console.ePopen
			if not hasattr(ePopen, "_hds_original"):
				Console.Console.ePopen = _infasoara(ePopen, lambda a, k: a[1] if len(a) > 1 else k.get("cmd"))
		except Exception as e:
			print("[HdsRepornireCeruta] Console: %s" % e)
