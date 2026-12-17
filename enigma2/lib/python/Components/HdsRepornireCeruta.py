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
#
# RPC1312A (13.12.2026, paznicul rapoartelor): golirea cache-ului ceruta de un plugin de pe firul interfetei
# („sync; echo 3 > /proc/sys/vm/drop_caches”, CacheFlush la pornire si la tasta albastra) tinea interfata pana la 56 s
# (56 de receptoare, 189 de pachete de jurnal 05-12.12). os.system cu NUMAI sync si drop_caches, chemat de pe firul
# principal, ruleaza acum in fundal, in ordine, pe un singur fir, si intoarce 0 pe loc; restul comenzilor raman sincrone.

import os
import re
import sys
import time
import threading

SEMN = "/tmp/hds-repornire-ceruta"
# killall/pkill cu enigma2 ca nume (nu enigma2.sh, nu enigma2-plugin-...), kill pe pidof enigma2
_OPRESTE = re.compile(
	r"\b(?:killall|pkill)\b[^;&|\n]*?(?<![\w./-])enigma2(?![\w.-])"
	r"|\bkill\b[^;&|\n]*?(?:\$\(\s*pidof\s+enigma2\s*\)|`\s*pidof\s+enigma2\s*`)")
# inaintea lui killall/pkill/kill gasit de _OPRESTE: inceputul comenzii, un separator de shell, „-c” (sh -c), un cuvant
# care porneste o comanda, apoi cel mult niste prefixe si calea programului. Altfel cuvantul e argumentul altei comenzi
# (grep -E 'killall enigma2|init 4' in asistenta, 05.12 AS495) si interfata nu se opreste.
_INAINTE_COMANDA = re.compile(
	r"(?:^|[;&|(`{\n]|\$\(|(?<![\w-])-c|\b(?:then|do|else|exec|nohup|sudo|busybox|xargs|time|env))"
	r"\s*(?:(?:sudo|nohup|exec|busybox|env|setsid|nice(?:\s+-n\s*-?\d+|\s+-\d+)?|ionice(?:\s+-\S+)*"
	r"|timeout(?:\s+-[sk]\s*\S+|\s+-\S+)*\s+\d+[smhd]?)\s+)*(?:/[\w.+-]+)*/?$")
_PERMISE = re.compile(r"[^A-Za-z0-9 ._+:/-]")
_PLUGIN = re.compile(r"/Plugins/(?:Extensions|SystemPlugins)/([^/]+)/")
# o bucata de comanda care numai scrie pe disc si goleste cache-ul (fara iesire de citit, fara efect asupra interfetei)
_GOLIRE = re.compile(r"(?:(?:/usr)?/s?bin/)?sync|echo\s+[123]\s*>\s*/proc/sys/vm/drop_caches")
_REDIRECT = re.compile(r"(?:\s+(?:[12]?>>?\s*/dev/null|2>&1))*$")
_coadaFundal = []
_lacatFundal = threading.Lock()
_firFundal = None
_instalat = False


def _inceputComanda(text, poz):
	"""Cuvantul de la poz porneste o comanda? Intr-un text intre ghilimele numai cand ghilimelele sunt scriptul lui -c
	(sh -c 'sleep 2; killall -9 enigma2'), iar acolo se socoteste de la inceputul scriptului."""
	# textul de dinainte, cu ghilimelele obisnuite inlocuite prin „x” (un „;” sau „|” din ele nu desparte comenzi),
	# iar ghilimeaua care deschide scriptul lui -c socotita inceput de comanda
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
	"""Prima potrivire a lui _OPRESTE care chiar e o comanda (nu un argument), altfel None."""
	for m in _OPRESTE.finditer(text):
		if _inceputComanda(text, m.start()):
			return m
	return None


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
	"""Comanda opreste enigma2 (repornirea interfetei facuta de pluginuri)? Cautarea scumpa numai cand apar ambele cuvinte.
	Numai killall/pkill/kill pornite ca o comanda; cuvintele din argumentele altei comenzi (un model de cautare) nu."""
	return bool(text) and "enigma2" in text and "kill" in text and _comandaOprire(text) is not None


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
			if modul == "Components.HdsApelLent" or nume.replace("\\", "/").endswith("/Components/HdsApelLent.py"):
				# Masoara apelul altcuiva; nu este autorul comenzii de oprire.
				f = f.f_back
				continue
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
		m = _comandaOprire(comanda) or _OPRESTE.search(comanda)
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


def auditSemnal(eveniment, argumente):
	"""Apelurile directe ale pluginurilor nu trec prin lansatorul de comenzi."""
	if eveniment != "os.kill":
		return
	try:
		pid, semnal = argumente
		# Semnalul zero este o verificare; celelalte semnale pot fi diagnostic sau o cadere reala.
		if pid == os.getpid() and semnal in (1, 9, 15):
			scrieSemn("os.kill enigma2 semnal %d" % semnal, cine())
	except Exception:
		pass


def numaiGolireCache(text):
	"""Comanda are numai sync si echo N > /proc/sys/vm/drop_caches (cu ; && || sau rand nou intre ele)?"""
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
	"""Pune comanda in coada firului de fundal (ordinea se pastreaza); True daca a pornit sau era pornit."""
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
	"""O singura data, la pornirea interfetei (mytest.py)."""
	global _instalat
	if _instalat:
		return
	_instalat = True
	# Auditul se executa inainte de syscall, inclusiv pentru referinte os.kill pastrate de plugin inaintea noastra.
	# Nu schimba semnalul si nu pretinde sa vada un SIGKILL trimis de alt proces.
	sys.addaudithook(auditSemnal)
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
		# tipul nativ din eConsoleImpl (mytest.py) nu primeste atribute: comanda se vede in Components.Console (ePopen,
		# eBatch trece prin el); un plugin care cheama direct eConsoleAppContainer().execute ramane nevazut
		try:
			from Components import Console
			ePopen = Console.Console.ePopen
			if not hasattr(ePopen, "_hds_original"):
				Console.Console.ePopen = _infasoara(ePopen, lambda a, k: a[1] if len(a) > 1 else k.get("cmd"))
		except Exception as e:
			print("[HdsRepornireCeruta] Console: %s" % e)
