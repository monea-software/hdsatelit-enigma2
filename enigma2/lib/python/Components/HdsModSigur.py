# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsModSigur.py: interface safe mode, after repeated unexpected shutdowns.
#
# tools/enigma2.sh.in counts the unexpected shutdowns of enigma2 (in /tmp/hds-enigma2.caderi, seconds from receiver startup)
# and, from the 5-th in 10 minutes, sets the /tmp/hds-mod-sigur. flag. As long as the flag exists, enigma2 starts with
# HDS_MOD_SIGUR=1 in the environment, and this module says what changes in that process:
#   - PluginComponent skips the external plugins named by the crash; all of them when safe mode itself went down unnamed.
#   - skin.py does not read /etc/enigma2/skin_user.xml, and user-downloaded fonts are not registered; the skin is
#     HDSatelit/skin.xml as it is on disk, thus with the palette and display chosen in the skin settings (HdsSkinSetari, of the
#     image, writes them directly into skin.xml);
#   - the first screen is the safe mode message (Screens/HdsModSigur.py), with the choices "Start normally", "Restore
#     previous settings" and "See what happened"; the same in the web interface (/safe-mode). The state
# is taken from the process environment, not from the flag: the process remains in safe mode until the interface restarts.
#
# Image plugins: the Plugins/<type>/<name> folders of the packages that were in the image at build time, according to
# opkg lists (/var/lib/opkg/info/<package>.list). Image packages come from the license list made at build time
# (/usr/share/hdsatelit/licente/lista.json, "installed" key); without it (images from before 0.1.6) the enigma2-hdsatelit
# and hdsatelit-skin packages are taken, the only ones with plugins in the image. A plugin copied manually or from a
# package installed after writing is not in these lists. Without any opkg list (emulator) it cannot be said which are
# the image's: then nothing stops and the screen says so.
#
# Previous settings: at every startup enigma2.sh keeps a copy of settings in RAM, taken after the enigma2_pre_start.sh
# hook, so with the settings the interface starts with (/tmp/hds-setari-la-pornire, 0600). After 10 minutes of running
# the same process (so without unexpected shutdown), only outside safe mode, the copy becomes
# /etc/enigma2/settings.bune: a write to internal memory at an interface startup with different settings than the disk copy,
# nothing when they are the same. "Previous settings" are therefore those of the last interface startup that ran for 10 minutes.
#
# Choices do not change anything on the spot: they write the request to RAM (/tmp/hds-mod-sigur.cerere: "normal" or
# "settings") and request an interface restart. enigma2.sh makes the request at the next startup and only then deletes the flag
# and the counter and writes the exit line in the shutdown log (/home/root/logs/hds-caderi.log). Settings are not written
# from here: on clean exit configfile.save() would overwrite it with the settings from memory. If the restart is refused
# (TryQuitMainloop asks when a recording is in progress or near), the request is deleted and safe mode
# continues. Second stage (enigma2.sh): when safe mode also stops unexpectedly 3 times, the previous settings are restored
# automatically, once, and safe mode continues; the flag receives the lines "shutdown=" and "automatic=".
#
# What happened: the counter in RAM, the shutdown log and the last error report in /home/root/logs (XML written by
# main/bsod.cpp, with the enigma2 log in CDATA at the beginning, or the text written by mytest.py when a screen does not
# open). From it, the Python error is extracted (type, message, location), the extension in which it appeared or, in case
# of a crash in native code, the last extension that wrote to the log. Log lines are shown only in raw text, without
# lines with the web token or passwords (a report can have the entire settings).
#
# THREAD: state() reads small files (shutdown log of at most 64 KiB, the beginning of an XML report or the end of a
# text report) when opening the screen or page; the raw text is read on a thread (peFir), and the result is put on the
# screen from the enigma2 thread, with a eTimer. Opkg lists (a few hundred small files) are read only once per process,
# only in safe mode. The settings copy is written on a separate thread. The module imports nothing from enigma2
# at load: PC tests provide their paths through the constants below.

from functools import lru_cache
import io
import json
import os
import re
import threading
import time

VAR_MEDIU = "HDS_MOD_SIGUR"
RAM = "/tmp"
SEMN = RAM + "/hds-mod-sigur"
CERERE = RAM + "/hds-mod-sigur.cerere"
CADERI = RAM + "/hds-enigma2.caderi"
SETARI_PORNIRE = RAM + "/hds-setari-la-pornire"
# result of the last settings copy (one word, in RAM): only for those looking at the receiver
COPIE_FACUTA = RAM + "/hds-setari-bune.facut"
SETARI = "/etc/enigma2/settings"
SETARI_BUNE = SETARI + ".bune"
SETARI_DINAINTE = SETARI + ".inainte-de-mod-sigur"
DOSAR_JURNALE = "/home/root/logs"
JURNAL_CADERI = DOSAR_JURNALE + "/hds-caderi.log"
LISTA_LICENTE = "/usr/share/hdsatelit/licente/lista.json"
OPKG_INFO = "/var/lib/opkg/info"
PREFIX_PLUGINURI = "/usr/lib/enigma2/python/Plugins/"
PREFIX_PYTHON = "/usr/lib/enigma2/python/"
# packages with plugins in the image, when the license list is missing
PACHETE_REZERVA = ("enigma2-hdsatelit", "hdsatelit-skin")
CHEIE_JETON = "config.plugins.hdswebcontrol.token"

# same values as in enigma2.sh (HDS_MOD_SIGUR_PRAG, HDS_MOD_SIGUR_PRAG2, 600s counter window)
PRAG = 5
PRAG2 = 3
FEREASTRA_S = 600
COPIE_DUPA_S = 600
MAX_CITIRE = 256 * 1024
# an XML report from bsod.cpp starts with the header and log (the 16 KiB ring from bsod.cpp); the attachments
# after (settings, packages, Python file sums) are not read
MAX_CITIRE_XML = 64 * 1024
MAX_SETARI = 1024 * 1024
MAX_LISTA = 4 * 1024 * 1024
MAX_PACHETE = 3000
# how many rows are shown: shutdowns from the log, log rows checked before the error, raw text
MAX_EVENIMENTE = 8
MAX_RANDURI_JURNAL = 8
MAX_BRUT_RANDURI = 400
# from an error report, the raw text has the last rows of the log (before them is the interface boot)
MAX_BRUT_RAPORT = 60
MAX_RAPOARTE_BRUTE = 2
# phrase below the message: how many letters from the names of stopped extensions (the rest: "and N more"); the full list is in
# "See what happened". Measured with the skin font: fits in 4 rows in all languages, including the second stage phrase.
MAX_NUME_EXPLICATIE = 64
# how long the enigma2 thread waits between two looks at the thread reading the raw text
PAS_FIR_MS = 50

NUME_PACHET = re.compile(r"^[A-Za-z0-9][A-Za-z0-9+._-]{0,127}$")
NUME_PLUGIN = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.+-]{0,127}$")
RAPORT = re.compile(r"^enigma2_crash_(\d+)\.log$")
# rows that are never shown: a report can have full settings (sendAnonCrashlog=false), thus also the web token,
# passwords, PIN codes (ParentalControl setuppin/servicepin), Wi-Fi key (psk), other keys and secrets. The rule is
# the same for /safe-mode and for the log pages (HdsJurnale.faraSecrete). Besides words from anywhere in the row:
# a key or a PIN written with spaces around = or : ("api_key = x", "pin = 1234", "cheie_api: x"), password in the
# address ("&pwd=x", "?auth=x", "http://ion:parola@..."), Authorization, Bearer and Cookie headers. Short words
# (key, pin, pass, pwd) are taken only with = after them, so that "KEY: 352" or "keyboard = us" remains.
SECRET = re.compile(
	r"(?i)(token|password|passwd|passphrase|parola|psk|secret"
	r"|pin(?:[.][0-9]+)*\s*="
	r"|key(?:[.][0-9]+)*\s*="
	r"|(?:api|access|private|auth)[ _.-]?key\s*[=:]"
	r"|\bchei[ae](?:[ _.-]?api)?\s*[=:]"
	r"|(?<![a-z0-9])(?:pass|pwd)\s*="
	r"|[?&;](?:pass|pwd|pw|auth|sid|sessionid|sig|signature)="
	r"|\bauthorization\s*[=:]"
	r"|\bbearer\s+[a-z0-9._~+/=-]{6,}"
	r"|\b(?:set-)?cookie\s*:"
	r"|[a-z][a-z0-9+.-]*://[^/\s:@]+:[^/\s@]+@)")
RAND_JURNAL = re.compile(r"^(\d{4})-(\d\d)-(\d\d) (\d\d):(\d\d)(?::(\d\d))? (.*)$")
# ASI7: also the row of a requested restart (code 143, SIGTERM from outside: tools/enigma2.sh.in), shown as "stopped on request"
OPRIRE = re.compile(r"enigma2 (?:s-a oprit neasteptat|oprita la cerere, nu e o cadere) \(cod (\d+)")
CADRU = re.compile(r'File "([^"]+)", line (\d+), in (.+?)\s*$')
EXCEPTIE = re.compile(r"^\s*(?:[<\[][^>\]]*[>\]]\s*)?([A-Za-z_][A-Za-z0-9_.]*(?:Error|Exception|Exit|Interrupt|"
	r"Iteration|Warning|Fault))(?::\s?(.*))?$")
# label of a log line ("[NumeExtensie] ..."), after the time put by ENIGMA_DEBUG_TIME ("< 123.456> ")
ETICHETA = re.compile(r"^\s*(?:<[^>]{0,40}>\s*)?\[([A-Za-z0-9_][A-Za-z0-9_.+-]{0,63})\]")
# header of the text report written by mytest.py (handleScreenCrash), before the Traceback
ANTET_RAPORT_TEXT = ("HD Satelit:", "Ecran: ", "Eroare: ")
# report of an error from an external plugin (Components/HdsPluginExtern.ANTET, same text): the interface continued,
# so it is not the cause of a shutdown; ultimaEroare skips it
ANTET_PLUGIN_EXTERN = b"HD Satelit: raport de eroare, plugin extern"

NORMAL, BUN, ATENTIE, RAU, STINS = "normal", "bun", "atentie", "rau", "stins"

_lacat = threading.Lock()
_imagine = {"calculat": False, "set": None, "sursa": None}
_oprite = []
_ceas = {"t": None, "legatura": None}
# clocks and links of current reading threads (kept alive until the end)
_fire = []


def N_(text):
	"""Marker for xgettext (--keyword=N_), no effect: table texts are translated upon use."""
	return text


def _t(text):
	"""Translation enigma2 (_ function from builtins), or the text itself on PC."""
	if not text:
		return text or ""
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


def _formaRo(unu, multe, n):
	"""Without Components/HdsPlural (module loaded alone): plural from the catalog installed by enigma2, if any; otherwise
	the Romanian form (msgids are in Romanian): one for n == 1, otherwise many, without "de" ("20 channels")."""
	try:
		import builtins
		f = getattr(getattr(builtins.__dict__.get("_"), "__self__", None), "ngettext", None)
		if f is not None:
			return f(unu, multe, n)
	except Exception:
		pass
	return unu if n == 1 else multe


def ngettext(unu, multe, n):
	"""Translated plural (Components/HdsPlural.ngettext: forms from the language's Plural-Forms, returned as Form, whose % works
	even when the form for 1 does not have the number, like "un canal" from ro.po). Without the Components package (PC tests),
	the Romanian form above. The name is the one known by xgettext."""
	try:
		from Components.HdsPlural import ngettext as plural
	except ImportError:
		return _formaRo(unu, multe, n)
	return plural(unu, multe, n)


def _cuNumar(text, n):
	"""The text with the number added, if the chosen form has it (the singular can be "once", without a number)."""
	return text % n if "%d" in text else text


def _log(text):
	print("[HdsModSigur] %s" % text)


def _ora(secunde, forma="%d.%m.%Y, %H:%M"):
	""""31.12.2026, 14:30" (receiver time) from seconds since 1970, or "" if not possible."""
	try:
		return time.strftime(forma, time.localtime(secunde))
	except (ValueError, OSError, OverflowError, TypeError):
		return ""


# ------------------------------------------------------------------ process state

def activ(mediu=None):
	"""True when this enigma2 process started in safe mode (HDS_MOD_SIGUR=1 set by enigma2.sh)."""
	return (os.environ if mediu is None else mediu).get(VAR_MEDIU) == "1"


def semnPus():
	"""Flag in RAM: the next interface boot is also in safe mode."""
	return os.path.exists(SEMN)


def citesteSemn(cale=None):
	"""Sign written by enigma2.sh: {"time": seconds from 1970 or None, "stops": how many stops there were and in safe mode
	("stop=" lines), "automatic": None or {"res": "yes" / "missing" / step that didn't work, "when": time in words}}."""
	text = _citesteText(cale or SEMN, 4096, coada=False) or ""
	rez = {"ora": None, "opriri": 0, "automat": None}
	for rand in text.split("\n"):
		if rand.startswith("ora="):
			v = rand[4:].strip()
			if v.isdigit():
				rez["ora"] = int(v)
		elif rand.startswith("oprire="):
			rez["opriri"] += 1
		elif rand.startswith("automat=") and rez["automat"] is None:
			parti = rand[8:].split()
			cand = _ora(int(parti[1])) if len(parti) > 1 and parti[1].isdigit() else ""
			rez["automat"] = {"rez": parti[0] if parti else "", "cand": cand}
	return rez


def oraSemn(cale=None):
	"""Seconds (receiver clock, no timezone) when enigma2.sh set the flag, from the "ora=" row, or None."""
	return citesteSemn(cale)["ora"]


def cerereLasata(cale=None):
	"""The request word awaiting restart ("normal", "setari", "automat"), or "" if none."""
	text = _citesteText(cale or CERERE, 64, coada=False) or ""
	return text.strip().split("\n")[0][:12] if text.strip() else ""


# ------------------------------------------------------------------ image plugins

def _pacheteImagine(lista=None):
	"""(packages, source): packages in the image according to the license list ("lista") or backup ones ("rezerva")."""
	lista = lista or LISTA_LICENTE
	try:
		if os.path.getsize(lista) <= MAX_LISTA:
			with io.open(lista, "r", encoding="utf-8") as f:
				date = json.load(f)
			instalate = date.get("instalate") if isinstance(date, dict) else None
			if isinstance(instalate, list):
				pachete = [p for p in instalate[:MAX_PACHETE] if isinstance(p, str) and NUME_PACHET.match(p)]
				if pachete:
					return pachete, "lista"
	except (IOError, OSError) as e:
		if getattr(e, "errno", None) != 2:        # missing (images before 0.1.6) is not an error
			_log("lista pachetelor imaginii nu se poate citi: %s" % e)
	except ValueError as e:
		_log("lista pachetelor imaginii nu se poate citi: %s" % e)
	return list(PACHETE_REZERVA), "rezerva"


def pluginuriDinListe(pachete, info=None, prefix=None):
	"""(set of "<type>/<name>", how many lists were read) from the opkg lists of the given packages."""
	info = info or OPKG_INFO
	prefix = prefix or PREFIX_PLUGINURI
	gasite = set()
	citite = 0
	for pachet in pachete:
		try:
			with io.open(os.path.join(info, pachet + ".list"), "r", encoding="utf-8", errors="surrogateescape") as f:
				text = f.read(MAX_LISTA)
		except (IOError, OSError):
			continue
		citite += 1
		if prefix not in text:
			continue
		for rand in text.split("\n"):
			cale = rand.split("\t", 1)[0].strip()
			if not cale.startswith(prefix):
				continue
			parti = cale[len(prefix):].split("/")
			# only files in a plugin folder (Plugins/<type>/<name>/...), not the __init__.py of the type
			if len(parti) >= 3 and parti[0] and parti[1]:
				gasite.add(parti[0] + "/" + parti[1])
	return gasite, citite


# PRF0312B (03.12.2026): at interface boot, SystemInfo (HdsFunctiiImagine.disponibil) requests image plugins
# and pluginuriDinListe read the .list file of each image package: ~1.9s on the interface thread on ZGEMMA H8.2H
# Plus (16-17 samples of the main thread at 10 per second). The result is remembered in RAM (/tmp, lost on receiver
# reboot) along with the input flag: license list, opkg status file (rewritten at any package installation,
# update, or deletion), opkg lists folder, and backup package lists (those that bring the image plugins). On an
# interface reboot with the same flag, no list is read; any change in packages changes the flag and the list is
# read again, as before. Empty paths are taken at call from RAM and OPKG_INFO (tests move them).
CACHE_PLUGINURI = None
OPKG_STARE = None


def _caleCachePluginuri():
	return CACHE_PLUGINURI or os.path.join(RAM, "hds-pluginuri-imagine.json")


def _semnPluginuri():
	semn = []
	cai = [LISTA_LICENTE, OPKG_STARE or os.path.join(os.path.dirname(OPKG_INFO), "status"), OPKG_INFO]
	cai += [os.path.join(OPKG_INFO, p + ".list") for p in PACHETE_REZERVA]
	for cale in cai:
		try:
			st = os.stat(cale)
		except OSError:
			semn.append(None)
			continue
		semn.append([st.st_mtime_ns, st.st_size, st.st_ino])
	return semn


def _pluginuriDinCache(semn, cale=None):
	try:
		with io.open(cale or _caleCachePluginuri(), "r", encoding="utf-8") as f:
			date = json.load(f)
		if date.get("semn") != semn or not isinstance(date.get("set"), list) or date.get("sursa") not in ("lista", "rezerva"):
			return None
		gasite = set(p for p in date["set"] if isinstance(p, str))
		return (gasite, date["sursa"]) if gasite else None
	except (IOError, OSError, ValueError, AttributeError, TypeError):
		return None


def _scriePluginuriCache(semn, gasite, sursa, cale=None):
	cale = cale or _caleCachePluginuri()
	try:
		with io.open(cale + ".nou", "w", encoding="utf-8") as f:
			json.dump({"semn": semn, "set": sorted(gasite), "sursa": sursa}, f)
		os.replace(cale + ".nou", cale)
	except (IOError, OSError, TypeError, ValueError):
		try:
			os.remove(cale + ".nou")
		except OSError:
			pass


def pluginuriImagine(lista=None, info=None, din_nou=False):
	"""(set of "<type>/<name>" or None, source): plugins that came with the image. None = cannot be determined (no
	opkg list of image packages). Calculated once per process (and remembered in /tmp as long as packages do not change)."""
	with _lacat:
		if _imagine["calculat"] and not din_nou and lista is None and info is None:
			return _imagine["set"], _imagine["sursa"]
	semn = None
	if lista is None and info is None:
		semn = _semnPluginuri()
		stiut = None if din_nou else _pluginuriDinCache(semn)
		if stiut is not None:
			with _lacat:
				_imagine.update(calculat=True, set=stiut[0], sursa=stiut[1])
			return stiut
	pachete, sursa = _pacheteImagine(lista)
	gasite, citite = pluginuriDinListe(pachete, info)
	if not gasite and sursa == "lista":
		gasite, citite = pluginuriDinListe(PACHETE_REZERVA, info)
		sursa = "rezerva"
	# no list, or lists without any plugin (e.g., enigma2-hdsatelit.list missing or truncated): it cannot be said
	# which are from the image, so nothing is stopped (otherwise the image's web interface would also stop)
	rez = (gasite, sursa) if gasite else (None, None)
	if not gasite:
		_log("pluginurile imaginii nu se pot afla (%d liste opkg citite, niciun plugin in ele): nu se opreste nimic"
			% citite)
	if lista is None and info is None:
		with _lacat:
			_imagine.update(calculat=True, set=rez[0], sursa=rez[1])
		if gasite and semn is not None and semn == _semnPluginuri():
			_scriePluginuriCache(semn, gasite, sursa)
	return rez


@lru_cache(maxsize=1)
def _extensiiDinCaderi(cale):
	"""The launcher updates this marker between processes, never during discovery."""
	text = _citesteText(cale, 4096, coada=False) or ""
	# Ignore any partial line at the read limit.
	return frozenset(line.removeprefix("plugin=") for line in text.split("\n")[:-1] if line.startswith(("plugin=", "pastrat=")))


def pluginPermis(fel, nume):
	"""Keep bundled plugins and any plugin without evidence from this crash loop."""
	if not activ():
		return True
	try:
		imagine, _sursa = pluginuriImagine()
	except Exception as e:
		_log("pluginurile imaginii: %s" % e)
		return True
	if imagine is None:
		return True
	cheie = "%s/%s" % (fel, nume)
	# "*": safe mode itself went down without naming a plugin (tools/enigma2.sh.in), so only the bundled ones are loaded.
	# "pastrat=": the one kept for the first such start (MOHBoot on a receiver started from it), unless a line names it.
	numite = _extensiiDinCaderi(SEMN)
	if cheie in imagine or cheie not in numite and ("*" not in numite or "pastrat=" + cheie in numite):
		return True
	with _lacat:
		if cheie not in _oprite:
			_oprite.append(cheie)
			_log("extensia %s nu porneste in modul sigur (ramane instalata)" % cheie)
	return False


def oprite():
	"""Plugins stopped in this process: ["<type>/<name>"], in order of discovery."""
	with _lacat:
		return list(_oprite)


def numeExtensie(cheie):
	"""„Extensions/NumeX” -> „NumeX”."""
	return (cheie or "").split("/", 1)[-1]


def pluginuriPeDisc(prefix=None):
	"""{name: "<type>/<name>"} for Plugins/<type>/<name> folders on disk (a few dozen, names only)."""
	prefix = prefix or PREFIX_PLUGINURI
	rez = {}
	try:
		feluri = os.listdir(prefix)
	except (IOError, OSError):
		return rez
	for fel in feluri:
		try:
			nume = os.listdir(os.path.join(prefix, fel))
		except (IOError, OSError):
			continue
		for n in nume:
			if NUME_PLUGIN.match(n) and n != "__pycache__" and not n.endswith((".py", ".pyc", ".pyo")):
				rez.setdefault(n, fel + "/" + n)
	return rez


# ------------------------------------------------------------------ opririle

def _citesteText(cale, maxim=MAX_CITIRE, coada=True):
	"""File text (at most `maxim` bytes; with `coada`, the end of it), or None."""
	try:
		with open(cale, "rb") as f:
			if coada:
				try:
					f.seek(0, 2)
					marime = f.tell()
					if marime > maxim:
						f.seek(marime - maxim)
					else:
						f.seek(0)
				except (IOError, OSError):
					pass
			date = f.read(maxim)
	except (IOError, OSError):
		return None
	return date.decode("utf-8", "replace")


def _citesteRaport(cale):
	"""Text of an error report: for bsod.cpp XML, the beginning (header and log are first, large attachments come
	after), for mytest.py text, the end (Traceback is at the end). None if it cannot be read."""
	try:
		with open(cale, "rb") as f:
			inceput = f.read(MAX_CITIRE_XML)
			if inceput.lstrip()[:1] == b"<":
				return inceput.decode("utf-8", "replace")
			f.seek(0, 2)
			marime = f.tell()
			if marime <= len(inceput):
				return inceput.decode("utf-8", "replace")
			f.seek(max(0, marime - MAX_CITIRE))
			return f.read(MAX_CITIRE).decode("utf-8", "replace")
	except (IOError, OSError):
		return None


def _uptime():
	try:
		with open("/proc/uptime", "rb") as f:
			return int(float(f.read().split()[0]))
	except (IOError, OSError, ValueError, IndexError):
		return None


def opririRecente(acum=None, cale=None):
	"""[(seconds since shutdown, code)] from the RAM counter, only those from the last 10 minutes, new ones first. A requested
	shutdown (third word "oprire": SIGTERM without watchdog) is not a crash: it is not counted, as in tools/enigma2.sh.in."""
	text = _citesteText(cale or CADERI, 64 * 1024) or ""
	acum = _uptime() if acum is None else acum
	rez = []
	for rand in text.split("\n"):
		parti = rand.split()
		if len(parti) < 2 or not parti[0].isdigit() or not parti[1].isdigit() or parti[2:3] == ["oprire"]:
			continue
		t, cod = int(parti[0]), int(parti[1])
		if acum is None or (t <= acum and acum - t <= FEREASTRA_S):
			rez.append((0 if acum is None else acum - t, cod))
	rez.reverse()
	return rez


# what the enigma2 exit code means, in words (codes counted by enigma2.sh)
TEXTE_COD = {
	5: N_("eroare în programul interfeței"),
	134: N_("cădere în program (oprire forțată)"),
	137: N_("oprită după ecranul de eroare"),
	139: N_("cădere în program (acces greșit la memorie)"),
	143: N_("nu mai răspundea și a fost oprită de paznicul receptorului"),
}


# 0.3.0: cause of each shutdown, written by enigma2.sh at the end of the row ("; cause: <type>[: <details>]", from
# the file left by bsodFatal, main/bsod.cpp); the row states the cause in words, the note below it the location (file and
# line of the Python error, library where the program crashed). Old rows, without cause, remain with the code text.
CAUZA = re.compile(r"; cauza: ([a-z+]+)(?:: (.*))?$")
LOC_CPP = re.compile(r"\bin ([A-Za-z0-9._+/-]+)")
TEXTE_CAUZA = {
	"python": N_("eroare în codul Python al interfeței"),
	"c++": N_("cădere în programul interfeței"),
	"placa": N_("cădere în placa 2D (accelerarea s-a oprit singură)"),
	"eroare": N_("eroare fatală în programul interfeței"),
	"oprire": N_("oprită la cerere, nu e o cădere"),
	"memorie": N_("oprită de sistem: memoria s-a terminat"),
	"paznic": N_("nu mai răspundea și a fost oprită de paznicul receptorului"),
	"necunoscuta": N_("oprită fără raport de eroare"),
}


def cauzaDinRand(rest):
	"""-> (type, location) from the log row: type is a key from TEXTE_CAUZA (or None for an old row), location is the
	technical text (file and line of Python error, crash library) or ""."""
	if "; cauza: oprita cu SIGKILL din afara" in (rest or ""):
		# RPT2212A: "killall -9 enigma2" from an installation script, a panel or telnet. The row had no known cause, so the code 137
		# was shown as "stopped after the error screen".
		return "oprire", ""
	m = CAUZA.search(rest or "")
	if not m:
		return None, ""
	fel, amanunte = m.group(1), (m.group(2) or "").strip()
	if fel == "c++":
		loc = LOC_CPP.search(amanunte)
		if "hiaccel" in amanunte or "placii 2D" in amanunte:
			fel = "placa"
		return fel, loc.group(1) if loc else ""
	if fel not in TEXTE_CAUZA:
		return None, ""
	return fel, amanunte if fel == "python" else ""


def textCod(cod):
	if cod in TEXTE_COD:
		return _t(TEXTE_COD[cod])
	if cod > 128:
		return _t("oprită de semnalul %d") % (cod - 128)
	return _t("oprită cu codul %d") % cod


def _data(an, luna, zi, ora, minut):
	return "%s.%s.%s, %s:%s" % (zi, luna, an, ora, minut)


# rows written by enigma2.sh about safe mode, in the order they are searched (longest
# first): (row start, type, text)
INTAMPLARI = (
	("modul sigur: iesire", "iesire", N_("ieșire din modul sigur")),
	("setarile de dinainte puse inapoi singure", "setari", N_("setările de dinainte puse înapoi singure")),
	("setarile de dinainte nu s-au pus inapoi singure", "setari",
		N_("setările de dinainte nu s-au putut pune înapoi singure")),
	("setarile de dinainte puse inapoi", "setari", N_("setările de dinainte puse înapoi")),
	("setarile de dinainte nu s-au pus inapoi", "setari", N_("setările de dinainte nu s-au putut pune înapoi")),
)


def evenimente(cale=None, maxim=MAX_EVENIMENTE):
	"""Latest events from the shutdown log, newest first: [{"when", "type", "text", "code"}] (for shutdowns and
	"placa_2d": shutdown occurred with 2D acceleration enabled; noted on a sub-line so the row remains intact). type:
	"shutdown", "mod_sigur", "mod_sigur_opriri" (safe mode also stopped), "exit", "settings"; other types of rows
	(merging settings from copy, 2D acceleration) remain only in the raw text."""
	text = _citesteText(cale or JURNAL_CADERI, 64 * 1024) or ""
	rez = []
	for rand in reversed(text.split("\n")):
		m = RAND_JURNAL.match(rand.strip())
		if not m:
			continue
		an, luna, zi, ora, minut, _sec, rest = m.groups()
		cand = _data(an, luna, zi, ora, minut)
		o = OPRIRE.search(rest)
		ev = None
		if o:
			cod = int(o.group(1))
			cauza, loc = cauzaDinRand(rest)
			ev = {"cand": cand, "fel": "oprire", "cod": cod, "text": _t(TEXTE_CAUZA[cauza]) if cauza else textCod(cod),
				"placa_2d": "placa 2D folosita" in rest, "cauza": cauza, "loc": loc}
		else:
			for inceput, fel, descriere in INTAMPLARI:
				if rest.startswith(inceput):
					ev = {"cand": cand, "fel": fel, "cod": None, "text": _t(descriere)}
					break
			if ev is None and rest.startswith("modul sigur:"):
				if "si in modul sigur" in rest:
					ev = {"cand": cand, "fel": "mod_sigur_opriri", "cod": None,
						"text": _t("oprit și în modul sigur, setările de dinainte se pun înapoi singure")}
				else:
					ev = {"cand": cand, "fel": "mod_sigur", "cod": None, "text": _t("pornit în modul sigur")}
		if ev is None:
			continue
		rez.append(ev)
		if len(rez) >= maxim:
			break
	return rez


# ------------------------------------------------------------------ error reports

def rapoarte(dosare=None):
	"""Error reports, new ones first: [(path, time)]; time is from the filename (seconds)."""
	gasite = []
	for dosar in (dosare or (DOSAR_JURNALE, RAM)):
		try:
			nume = os.listdir(dosar)
		except (IOError, OSError):
			continue
		for n in nume:
			m = RAPORT.match(n)
			if m:
				gasite.append((os.path.join(dosar, n), int(m.group(1))))
	gasite.sort(key=lambda x: x[1], reverse=True)
	return gasite


def _jurnalDinRaport(text):
	"""(enigma2 log, written date, screen, written error) from the text of a report: bsod.cpp XML (log in CDATA)
	or mytest.py text (header "HD Satelit:", "Screen:", "Error:", then Traceback; header is not log and
	is not included)."""
	data = ecran = eroare = ""
	m = re.search(r"<crashdate>([^<]{1,60})</crashdate>", text)
	if m:
		data = m.group(1).strip()
	i = text.find("<enigma2crashlog>")
	if i >= 0:
		j = text.find("</enigma2crashlog>", i)
		corp = text[i + len("<enigma2crashlog>"):j if j >= 0 else len(text)]
		# "]]> in the log is written as "]]]]><![CDATA[>" (main/xmlgenerator.cpp)
		corp = corp.replace("]]]]><![CDATA[>", "\x00")
		corp = corp.replace("<![CDATA[", "").replace("]]>", "").replace("\x00", "]]>")
		return corp.strip("\n"), data, ecran, eroare
	randuri_ = text.split("\n")
	k = 0
	while k < len(randuri_) and k < 6 and (randuri_[k].startswith(ANTET_RAPORT_TEXT) or not randuri_[k].strip()):
		if randuri_[k].startswith("Ecran: "):
			ecran = randuri_[k][7:].strip()
		elif randuri_[k].startswith("Eroare: "):
			eroare = randuri_[k][8:].strip()
		k += 1
	return "\n".join(randuri_[k:]), data, ecran, eroare


def _numeEcran(text):
	"""„<class 'Screens.PositionerSetup.HdsPositionerSetup'>” -> „HdsPositionerSetup”."""
	m = re.search(r"'([A-Za-z0-9_.]+)'", text or "")
	return (m.group(1) if m else (text or "")).split(".")[-1]


def _caleScurta(cale):
	if cale.startswith(PREFIX_PYTHON):
		return cale[len(PREFIX_PYTHON):]
	return cale


def analizaEroare(jurnal):
	"""Last Python error from a log text: {"fel", "mesaj", "cadre": [(path, line, function)],
	"randuri": last rows before it}, or None if the log has no Traceback."""
	randuri_ = jurnal.split("\n")
	poz = -1
	for k in range(len(randuri_) - 1, -1, -1):
		if "Traceback (most recent call last):" in randuri_[k]:
			poz = k
			break
	if poz < 0:
		return None
	cadre = []
	fel = mesaj = ""
	for rand in randuri_[poz + 1:poz + 400]:
		c = CADRU.search(rand)
		if c:
			cadre.append((c.group(1), int(c.group(2)), c.group(3)))
			continue
		if not cadre:
			continue
		e = EXCEPTIE.match(rand)
		if e and not rand.startswith((" ", "\t")):
			fel, mesaj = e.group(1), (e.group(2) or "").strip()
			break
		if rand and not rand.startswith((" ", "\t")):
			# a row without indentation that is not a known exception: "Name: message"
			m = re.match(r"^([A-Za-z_][A-Za-z0-9_.]*): (.*)$", rand)
			if m:
				fel, mesaj = m.group(1), m.group(2).strip()
			break
	inainte = [r.rstrip() for r in randuri_[max(0, poz - 60):poz] if r.strip() and not SECRET.search(r)]
	return {"fel": fel, "mesaj": mesaj, "cadre": cadre, "randuri": inainte[-MAX_RANDURI_JURNAL:]}


def ultimeleRanduri(jurnal, n=MAX_RANDURI_JURNAL):
	"""Last rows of a crash log without a Python error (a signal in native code): those before the
	registers written by main/bsod.cpp ("PC: ..."), without empty rows; and rows with passwords or keys (RULE 0,
	ASI7: shown only on receiver, on TV and in the safe mode web page)."""
	randuri_ = jurnal.split("\n")
	for k in range(len(randuri_) - 1, -1, -1):
		if randuri_[k].lstrip().startswith("PC: "):
			randuri_ = randuri_[:k]
			break
	randuri_ = [r.rstrip() for r in randuri_ if r.strip() and r.strip() != "-------"]
	return randuri_[-n:]


def extensieDinJurnal(randuri_, pe_disc):
	""""<type>/<name>" of the last extension that wrote to the given rows ("[NumeExtensie] ..."), searching from
	the end; "" if no row has an extension label from disk (`pe_disc`: {name: "<type>/<name>"})."""
	for rand in reversed(randuri_ or []):
		m = ETICHETA.match(rand)
		if m and m.group(1) in pe_disc:
			return pe_disc[m.group(1)]
	return ""


def analizaRaport(cale, ora=None, imagine=None, pe_disc=None):
	"""Summary of an error report, for screen and web, or None if it cannot be read."""
	text = _citesteRaport(cale)
	if text is None:
		return None
	jurnal, data, ecran, eroare = _jurnalDinRaport(text)
	e = analizaEroare(jurnal) or {"fel": "", "mesaj": "", "cadre": [], "randuri": ultimeleRanduri(jurnal)}
	rez = {"cale": cale, "ora": ora, "cand": "", "ecran": _numeEcran(ecran) if ecran else "", "fel": e["fel"],
		"mesaj": e["mesaj"] or ("" if e["fel"] else eroare), "loc": "", "rand": 0, "functie": "", "extensie": "",
		"extensie_imagine": None, "extensie_jurnal": "", "randuri": e["randuri"]}
	rez["cand"] = (_ora(ora) if ora else "") or data
	# location: last frame in enigma2 code (not from Python library); extension: last frame from a plugin
	loc = None
	for cadru in e["cadre"]:
		if cadru[0].startswith(PREFIX_PYTHON):
			loc = cadru
		if cadru[0].startswith(PREFIX_PLUGINURI):
			parti = cadru[0][len(PREFIX_PLUGINURI):].split("/")
			if len(parti) >= 3 and NUME_PLUGIN.match(parti[1]):
				rez["extensie"] = parti[0] + "/" + parti[1]
	if loc is None and e["cadre"]:
		loc = e["cadre"][-1]
	if loc is not None:
		rez["loc"], rez["rand"], rez["functie"] = _caleScurta(loc[0]), loc[1], loc[2]
	# no extension in Traceback (a crash in native code): last extension that wrote to the log before the error
	if not rez["extensie"] and rez["randuri"]:
		rez["extensie_jurnal"] = extensieDinJurnal(rez["randuri"], pluginuriPeDisc() if pe_disc is None else pe_disc)
	ext = rez["extensie"] or rez["extensie_jurnal"]
	if ext and imagine is not None:
		rez["extensie_imagine"] = ext in imagine
	return rez


def ePluginExtern(cale):
	"""The report is of an error from an external plugin, after which the interface continued (beginning of the file)."""
	try:
		with open(cale, "rb") as f:
			return f.read(len(ANTET_PLUGIN_EXTERN)) == ANTET_PLUGIN_EXTERN
	except (IOError, OSError):
		return False


def ultimaEroare(imagine=None, pe_disc=None):
	for cale, ora in [r for r in rapoarte() if not ePluginExtern(r[0])][:3]:
		r = analizaRaport(cale, ora, imagine, pe_disc)
		if r is not None:
			return r
	return None


# ------------------------------------------------------------------ settings copy

def copie(cale=None):
	"""{"exists", "when"}: previous settings copy (settings.bune) and its timestamp."""
	cale = cale or SETARI_BUNE
	try:
		st = os.stat(cale)
	except OSError:
		return {"exista": False, "cand": ""}
	if st.st_size <= 0:
		return {"exista": False, "cand": ""}
	return {"exista": True, "cand": _ora(st.st_mtime)}


def facCopia(pornire=None, bune=None, facuta=None, mediu=None):
	"""The settings copy used at interface boot becomes settings.bune. Called once per process, after 10 minutes of
	runtime. Returns a word: "done", "la_fel" (same as on disk, nothing written), "mod_sigur", "missing" (no RAM
	copy: interface did not boot via enigma2.sh), "corrupt" (no config rows), "error". The word remains in RAM
	(COPIE_FACUTA), only for those viewing on the receiver."""
	pornire, bune, facuta = pornire or SETARI_PORNIRE, bune or SETARI_BUNE, facuta or COPIE_FACUTA
	if activ(mediu):
		return "mod_sigur"
	try:
		with open(pornire, "rb") as f:
			date = f.read(MAX_SETARI + 1)
	except (IOError, OSError):
		return "lipsa"
	if len(date) > MAX_SETARI or not re.search(br"(?m)^config\.", date):
		return "stricata"
	try:
		with open(bune, "rb") as f:
			vechi = f.read(MAX_SETARI + 1)
	except (IOError, OSError):
		vechi = None
	rez = "la_fel"
	if vechi != date:
		nou = bune + ".nou"
		try:
			fd = os.open(nou, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_BINARY", 0), 0o600)
			try:
				os.write(fd, date)
				os.fsync(fd)
			finally:
				os.close(fd)
			os.replace(nou, bune)
		except (IOError, OSError) as e:
			_log("copia setarilor nu s-a scris: %s" % e)
			try:
				os.remove(nou)
			except OSError:
				pass
			return "eroare"
		rez = "facuta"
	try:
		with io.open(facuta, "w", encoding="utf-8", newline="\n") as f:
			f.write(u"%s\n" % rez)
	except (IOError, OSError):
		pass
	return rez


def _laCeas():
	def lucru():
		try:
			_log("copia setarilor de dinainte: %s" % facCopia())
		except Exception as e:
			_log("copia setarilor de dinainte: %s" % e)
	t = threading.Thread(target=lucru, name="HdsModSigurCopie")
	t.daemon = True
	t.start()


def _programeazaCopia():
	from enigma import eTimer
	t = eTimer()
	try:
		_ceas["legatura"] = t.timeout.connect(_laCeas)
	except AttributeError:
		t.callback.append(_laCeas)
	t.start(COPIE_DUPA_S * 1000, True)
	_ceas["t"] = t


# ------------------------------------------------------------------ thread reads

def peFir(lucru, gata, fabrica_ceas=None):
	"""work() on a separate thread; done(result, error) on thread enigma2, from a eTimer that watches the thread every
	PAS_FIR_MS. `eroare` is None when work() finished successfully. Returns the thread."""
	if fabrica_ceas is None:
		from enigma import eTimer as fabrica_ceas
	rez = {}

	def fir():
		try:
			rez["gata"] = lucru()
		except Exception as e:
			rez["eroare"] = e

	ceas = fabrica_ceas()
	pastrat = [ceas, None]

	def verifica():
		if "gata" not in rez and "eroare" not in rez:
			return
		ceas.stop()
		with _lacat:
			if pastrat in _fire:
				_fire.remove(pastrat)
		try:
			gata(rez.get("gata"), rez.get("eroare"))
		except Exception as e:
			_log("citirea de pe fir: %s" % e)

	try:
		ceas.callback.append(verifica)
	except AttributeError:
		pastrat[1] = ceas.timeout.connect(verifica)
	with _lacat:
		_fire.append(pastrat)
	t = threading.Thread(target=fir, name="HdsModSigurCitire")
	t.daemon = True
	t.start()
	ceas.start(PAS_FIR_MS, False)
	return t


# ------------------------------------------------------------------ startup (mytest.py)

def porneste():
	"""Called from mytest.py after the session is created. In safe mode, returns the screen class that opens first; otherwise,
	schedules the settings copy in 10 minutes and returns None. Does not raise."""
	este = activ()
	try:
		from Components.SystemInfo import SystemInfo
		SystemInfo["HdsModSigur"] = este
	except Exception as e:
		_log("SystemInfo: %s" % e)
	if este:
		imagine, sursa = pluginuriImagine()
		_log("pornit in modul sigur; pluginurile imaginii dupa %s, oprite: %s" % (
			sursa or "nimic (nu se poate afla)", ", ".join(oprite()) or "niciunul"))
		try:
			from Screens.HdsModSigur import HdsModSigur
			return HdsModSigur
		except Exception as e:
			_log("ecranul: %s" % e)
			return None
	try:
		_programeazaCopia()
	except Exception as e:
		_log("copia setarilor nu s-a programat: %s" % e)
	return None


# ------------------------------------------------------------------ selections

def _sterge(*cai):
	for cale in cai:
		try:
			os.remove(cale)
		except OSError:
			pass


def _scrieCererea(cuvant):
	try:
		with io.open(CERERE, "w", encoding="utf-8", newline="\n") as f:
			f.write(u"%s\n" % cuvant)
		return True
	except (IOError, OSError) as e:
		_log("cererea %s: %s" % (cuvant, e))
		return False


def _setariPuseSingure(s=None):
	a = (s if s is not None else {"automat": citesteSemn()["automat"]}).get("automat") or {}
	return a.get("rez") == "da"


def pornesteNormal():
	""""Start normally": "normal" request for enigma2.sh. (ok, text). The flag and counter are deleted by enigma2.sh at
	the next boot, when it makes the request."""
	if not _scrieCererea("normal"):
		return False, textCerereNescrisa()
	return True, _t("La repornire pornesc toate extensiile.")


def punInapoiSetarile():
	""""Restore previous settings": "setari" request for enigma2.sh, only with settings.bune and only if settings
	were not already restored automatically. (ok, text)."""
	if _setariPuseSingure():
		return False, textSetariDejaPuse()
	c = copie()
	if not c["exista"]:
		return False, textFaraCopie()
	if not _scrieCererea("setari"):
		return False, textCerereNescrisa()
	return True, _t("La repornire se pun înapoi setările din %s.") % c["cand"]


def anuleazaCererea():
	"""Restart was refused: the request is no longer made, safe mode continues."""
	_sterge(CERERE)


def repornireCuIntrebare(sesiune):
	"""True when the interface restart requires confirmation on TV (TryQuitMainloop asks when a recording is in progress
	or starts in less than 6 minutes, or when there are background tasks)."""
	try:
		nav = sesiune.nav
		if nav.getRecordings():
			return True
		urmatoarea = nav.RecordTimer.getNextRecordingTime()
		if urmatoarea > 0 and urmatoarea - time.time() < 360:
			return True
	except Exception:
		pass
	try:
		from Components.Task import job_manager
		if job_manager.getPendingJobs():
			return True
	except Exception:
		pass
	return False


def codRepornire():
	try:
		from Components.HdsPlatforma import dreamOaspete
	except ImportError:
		return 3
	return 2 if dreamOaspete() else 3


def reporneste(sesiune, dupa_ms=0, la_refuz=None):
	"""Delay for the web reply and cancel the pending action if the restart is refused."""
	if sesiune is None:
		return False

	def refuzata(*_a):
		anuleazaCererea()
		_log("repornirea interfetei nu s-a facut: cererea stearsa, modul sigur continua")
		if la_refuz is not None:
			la_refuz()

	def acum():
		from Screens.Standby import TryQuitMainloop
		sesiune.openWithCallback(refuzata, TryQuitMainloop, codRepornire())

	if dupa_ms <= 0:
		acum()
		return True
	from enigma import eTimer
	t = eTimer()
	try:
		_ceas["repornire_legatura"] = t.timeout.connect(acum)
	except AttributeError:
		t.callback.append(acum)
	t.start(dupa_ms, True)
	_ceas["repornire"] = t
	return True


# ------------------------------------------------------------------ texts (same on TV and web)

def titlu():
	return _t("Mod sigur")


def textMesaj():
	return _t("Receptorul a căzut de mai multe ori la pornire. Am pornit în mod sigur.")


def textFaraCopie():
	"""Response to settings choice when no copy exists (OK on the dimmed row, web button)."""
	return _t("Nu se poate încă: nu există o copie a setărilor. Alege „Pornește normal” sau „Vezi ce s-a întâmplat”.")


def textNuSePoate(s):
	"""Response to OK on settings choice when not possible (dimmed row)."""
	return textSetariDejaPuse() if _setariPuseSingure(s) else textFaraCopie()


def textSetariDejaPuse():
	return _t("Nu mai e nevoie: setările de dinainte sunt deja puse înapoi.")


def textCerereNescrisa():
	return _t("Cererea nu s-a putut scrie în memoria receptorului.")


def textRepornireRefuzata():
	return _t("Interfața nu s-a repornit, deci alegerea nu s-a făcut. Receptorul rămâne în modul sigur; poți alege din "
		"nou.")


def textPentruExtensii(mediu=None):
	"""Phrase for the Extensions screen and page in safe mode, or "" otherwise."""
	if not activ(mediu):
		return ""
	n = len(oprite())
	if not n:
		return _t("Mod sigur. Nu am oprit nicio extensie.")
	return _cuNumar(ngettext("Mod sigur: o extensie instalată de tine e oprită acum, nu ștearsă.",
		"Mod sigur: %d extensii instalate de tine sunt oprite acum, nu șterse.", n), n)


def textPanou(mediu=None):
	"""Web panel banner (plugin.py, /api/statusinfo) while the interface is in safe mode, or "" otherwise. Environment variable
	only: the panel requests it every 3 s."""
	if not activ(mediu):
		return ""
	return _t("Receptorul e în modul sigur. Vezi ce s-a întâmplat și alege cum continui.")


def textPentruFonturi(mediu=None):
	"""Phrase for the Fonts screen and page in safe mode, or "" otherwise."""
	if not activ(mediu):
		return ""
	return _t("Mod sigur: fonturile descărcate nu sunt încărcate acum; rămân pe receptor și pornesc după ieșire.")


def _listaScurta(nume, max_litere=MAX_NUME_EXPLICATIE):
	"""Names, as many as fit in `max_litere` (at least one), then "and N more"."""
	ales = []
	for n in nume:
		if ales and len(", ".join(ales + [n])) > max_litere:
			break
		ales.append(n)
	rest = len(nume) - len(ales)
	text = ", ".join(ales)
	if rest:
		text += " " + _cuNumar(ngettext("și încă una", "și încă %d", rest), rest)
	return text


def textExplicatie(s):
	"""Phrase below the message: how many stops occurred, settings reverted automatically, and extensions stopped (first names;
	full list in "What happened")."""
	fraze = []
	n = s.get("recente") or 0
	if n > 0:
		fraze.append(_cuNumar(ngettext("Interfața s-a oprit neașteptat o dată în ultimele 10 minute.",
			"Interfața s-a oprit neașteptat de %d ori în ultimele 10 minute.", n), n))
	a = s.get("automat") or {}
	if a.get("rez") == "da":
		fraze.append(_t("Modul sigur s-a oprit și el, așa că am pus înapoi singur setările de dinainte."))
	elif a:
		fraze.append(_t("Modul sigur s-a oprit și el, dar setările de dinainte nu s-au putut pune înapoi."))
	nume = [numeExtensie(c) for c in s.get("oprite") or []]
	if s.get("imagine_necunoscuta"):
		fraze.append(_t("Nu am putut afla care extensii vin cu imaginea, așa că au pornit toate."))
	elif nume:
		fraze.append(_t("Am oprit temporar următoarele extensii: %s.") % _listaScurta(nume))
	else:
		fraze.append(_t("Nu am oprit nicio extensie."))
	return " ".join(fraze)


ALEGERI = ("normal", "setari", "detalii", "asistenta")


def alegeri(s):
	"""[(key, title, description, se_poate)] for the on-screen list and web buttons."""
	full = codRepornire() == 2
	c = s.get("copie") or {}
	if _setariPuseSingure(s):
		setari, poate = _t("Setările de dinainte sunt deja puse înapoi: receptorul le-a pus singur, după ce și modul "
			"sigur s-a oprit neașteptat."), False
	elif c.get("exista"):
		setari, poate = (_t("Pune înapoi setările din %s și repornește receptorul. Setările de acum rămân păstrate într-o copie.")
			if full else _t("Pune înapoi setările din %s, salvate după 10 minute de mers fără cădere, apoi repornește "
			"interfața. Setările de acum rămân păstrate într-o copie.")) % c.get("cand"), True
	else:
		setari, poate = _t("Nu există încă o copie a setărilor. Receptorul o face singur după 10 minute de mers fără "
			"cădere."), False
	return [
		("normal", _t("Pornește normal"), _t("Repornește receptorul cu toate extensiile. După 5 căderi în 10 minute revine în modul sigur.") if full else
			_t("Repornește interfața cu toate extensiile. Dacă eroarea apare din nou de "
			"5 ori în 10 minute, receptorul revine singur în modul sigur."), True),
		("setari", _t("Pune înapoi setările de dinainte"), setari, poate),
		("detalii", _t("Vezi ce s-a întâmplat"), _t("Ultima eroare pe scurt, opririle din ultima vreme și extensiile "
			"oprite."), True),
		# HBC1112A: when the interface crashes repeatedly, the user cannot reach the menu; the assistant screen opens from here (conditions and
		# startup remain the user's, as everywhere: nothing starts without them).
		("asistenta", _t("Cere ajutor de la distanță"), _t("Deschide asistența de la distanță: citești condițiile și o "
			"pornești tu, apoi echipa se uită la receptor. În modul sigur interfața nu pornește canalul și nici HbbTV."),
			True),
	]


def stare():
	"""Everything shown on the screen and web page."""
	este = activ()
	imagine, sursa = pluginuriImagine() if este else (None, None)
	semn = citesteSemn()
	st = {
		"activ": este,
		"semn": semnPus(),
		"cerere": cerereLasata(),
		"prag": PRAG,
		"recente": len(opririRecente()),
		"evenimente": evenimente(),
		"oprite": oprite(),
		"imagine_necunoscuta": bool(este and imagine is None),
		"sursa_imagine": sursa,
		"copie": copie(),
		"automat": semn["automat"],
		"opriri_mod_sigur": semn["opriri"],
		"ultima": ultimaEroare(imagine),
	}
	# The report is from before the stop that set the flag (watchdog, code 143, does not leave a report): both times
	# are seconds since 1970 (report name, "ora=" row of the flag), so the timezone does not matter.
	u = st["ultima"]
	if u and u.get("ora") and semn["ora"]:
		u["vechi"] = semn["ora"] - u["ora"] > 120
	# The RAM counter is cleared upon exiting safe mode: after it, the number is "since exit", not of the last
	# 10 minutes (previous stops remain in the list below).
	for ev in st["evenimente"]:
		if ev["fel"] == "oprire":
			break
		if ev["fel"] == "iesire":
			st["dupa_iesire"] = True
			break
	return st


def _textLoc(u):
	if not u.get("loc"):
		return ""
	t = _t("%s, rândul %d") % (u["loc"], u["rand"])
	if u.get("functie") and u["functie"] not in ("<module>",):
		t += _t(", în %s") % u["functie"]
	return t


def _textExtensie(cheie, u, s):
	nume = numeExtensie(cheie)
	if not nume:
		return ""
	if cheie in (s.get("oprite") or []):
		return _t("%s, instalată de tine, oprită acum") % nume
	if u.get("extensie_imagine") is True:
		return _t("%s, a imaginii") % nume
	if u.get("extensie_imagine") is False:
		return _t("%s, instalată de tine") % nume
	return nume


def randuri(s):
	"""Rows of the "What happened" screen and web page:
	("title", text): group name;
	("row", label, value, tone): a value in words, colored by tone;
	("line", text): an element of the list above (a stopped extension), in the values
	column; ("note", text): technical explanation of the row above,
	smaller. Log rows are not here: they are raw text (BLUE key, "Raw text" section in web)."""
	R = []
	R.append(("titlu", _t("Opririle interfeței")))
	n = s.get("recente") or 0
	eticheta = _t("De la ieșirea din modul sigur") if s.get("dupa_iesire") else _t("În ultimele 10 minute")
	R.append(("rand", eticheta, _cuNumar(ngettext("o oprire neașteptată", "%d opriri neașteptate", n), n) if n else
		_t("niciuna"), RAU if n >= PRAG else (ATENTIE if n else BUN)))
	for ev in s.get("evenimente") or []:
		ton = RAU if ev["fel"] == "oprire" else (ATENTIE if ev["fel"] in ("mod_sigur", "mod_sigur_opriri") else NORMAL)
		if ev.get("cauza") == "oprire":
			ton = NORMAL          # Stop requested (SIGTERM without watchdog): not a crash.
		text = ev["text"] + (" (%s %d)" % (_t("cod"), ev["cod"]) if ev.get("cod") is not None else "")
		R.append(("rand", ev["cand"], text, ton))
		if ev.get("loc"):
			R.append(("nota", (_t("Locul erorii: %s") if ev.get("cauza") == "python" else _t("Locul căderii: %s")) %
				ev["loc"]))
		if ev.get("placa_2d") and ev.get("cauza") not in ("placa",):
			R.append(("nota", _t("Placa 2D lucra în acel moment, dar oprirea nu e pusă pe seama ei.") if ev.get("cauza")
				else _t("Placa 2D lucra în acel moment.")))
	if not s.get("evenimente"):
		R.append(("rand", _t("Jurnalul opririlor"), _t("gol"), STINS))

	R.append(("titlu", _t("Ultima eroare")))
	u = s.get("ultima")
	if not u:
		R.append(("rand", _t("Raportul de eroare"), _t("nu există"), STINS))
	else:
		cand = u.get("cand") or _t("nu se știe")
		if u.get("vechi"):
			cand = _t("%s, înaintea ultimei opriri (ea nu a lăsat raport)") % cand
		R.append(("rand", _t("Când"), cand, ATENTIE if u.get("vechi") else NORMAL))
		if u.get("ecran"):
			R.append(("rand", _t("Ecranul"), u["ecran"], NORMAL))
		if u.get("fel") or u.get("mesaj"):
			R.append(("rand", _t("Eroarea"), ": ".join(x for x in (u.get("fel"), u.get("mesaj")) if x), RAU))
		else:
			R.append(("rand", _t("Eroarea"), _t("cădere în programul receptorului"), RAU))
			R.append(("nota", _t("În codul nativ, fără eroare Python; registrele sunt în textul brut.")))
		loc = _textLoc(u)
		if loc:
			R.append(("rand", _t("Locul"), loc, NORMAL))
		if u.get("extensie"):
			R.append(("rand", _t("Extensia"), _textExtensie(u["extensie"], u, s), ATENTIE))
		elif u.get("extensie_jurnal"):
			R.append(("rand", _t("Ultima extensie din jurnal"), _textExtensie(u["extensie_jurnal"], u, s), ATENTIE))
			R.append(("nota", _t("A scris în jurnal chiar înainte de cădere.")))
		if u.get("randuri"):
			R.append(("nota", _t("Ultimele rânduri din jurnal, dinaintea erorii, sunt în textul brut.")))

	R.append(("titlu", _t("Modul sigur")))
	if s.get("activ"):
		R.append(("rand", _t("Starea"), _t("pornit acum"), ATENTIE))
	elif s.get("semn"):
		R.append(("rand", _t("Starea"), _t("pornește la repornirea interfeței"), ATENTIE))
	else:
		R.append(("rand", _t("Starea"), _t("oprit"), BUN))
	if s.get("activ"):
		if s.get("imagine_necunoscuta"):
			R.append(("rand", _t("Extensii oprite"), _t("niciuna (nu se poate afla care sunt ale imaginii)"), ATENTIE))
		else:
			nume = [numeExtensie(c) for c in s.get("oprite") or []]
			k = len(nume)
			R.append(("rand", _t("Extensii oprite"), _cuNumar(ngettext("o extensie", "%d extensii", k), k) if k else _t("niciuna"),
				ATENTIE if k else NORMAL))
			for x in nume:
				R.append(("linie", x))
	c = s.get("copie") or {}
	R.append(("rand", _t("Copia setărilor"), (_t("făcută pe %s") % c["cand"]) if c.get("exista") else _t("nu există încă"),
		BUN if c.get("exista") else STINS))
	a = s.get("automat") or {}
	if a:
		if a.get("rez") == "da":
			R.append(("rand", _t("Puse înapoi singure"), a.get("cand") or _t("da"), ATENTIE))
		else:
			R.append(("rand", _t("Puse înapoi singure"), _t("nu s-a putut (copia lipsea)") if a.get("rez") == "lipsa" else
				_t("nu s-a putut (memoria plină?)"), RAU))
		R.append(("nota", _cuNumar(ngettext("După o oprire neașteptată și în modul sigur.",
			"După %d opriri neașteptate și în modul sigur.", s.get("opriri_mod_sigur") or PRAG2),
			s.get("opriri_mod_sigur") or PRAG2)))
	cerere = s.get("cerere")
	if cerere == "setari":
		R.append(("rand", _t("La repornire"), _t("se pun înapoi setările de dinainte"), ATENTIE))
	elif cerere == "normal":
		R.append(("rand", _t("La repornire"), _t("pornește normal, cu toate extensiile"), ATENTIE))
	elif cerere == "automat":
		R.append(("rand", _t("La repornire"), _t("se pun înapoi singure setările de dinainte"), ATENTIE))
	return R


# ------------------------------------------------------------------ raw text

def _faraSecrete(text):
	return "\n".join(r for r in text.split("\n") if not SECRET.search(r))


def _coada(text, n=MAX_BRUT_RANDURI):
	randuri_ = text.rstrip("\n").split("\n")
	return "\n".join(randuri_[-n:])


def textBrutRaport(text):
	"""Raw text of a report: for bsod.cpp XML, the enigma2 log (without Python file sums and without the rest of the
	attachments, which do not say what happened); for mytest.py text, everything."""
	if "<enigma2crashlog>" not in text:
		return text
	return _jurnalDinRaport(text)[0]


def titluPagina(titlu_, pagina, total):
	"""Title of the raw text on TV: short name and "(n/m)"; path is in the first line of the text."""
	return "%s (%d/%d)" % (titlu_, pagina, total)


def titluRaport(ora):
	""""Error report, 31.12.2026, 14:30:05": with seconds, because two stops can leave reports in the same minute."""
	cand = _ora(ora, "%d.%m.%Y, %H:%M:%S") if ora else ""
	return (_t("Raport de eroare, %s") % cand) if cand else _t("Raport de eroare")


def paginiBrute(cu_text=True):
	"""[(title, path, text)] for raw text (blue key on TV, web list), full (RULE 0, ASI7). Title is short (no path).
	Without `cu_text` only the file list (empty text), without reading them. With text, reads are a few tens of KiB:
	on the receiver it is called on a thread (peFir)."""
	pagini = []
	t = _citesteText(JURNAL_CADERI, 64 * 1024) if cu_text else ""
	pagini.append((_t("Jurnalul opririlor"), JURNAL_CADERI, "" if not cu_text else
		(_coada(t) if t else _t("Fișierul nu există: nicio oprire neașteptată scrisă."))))
	for cale, ora in rapoarte()[:MAX_RAPOARTE_BRUTE]:
		t = _citesteRaport(cale) if cu_text else ""
		if t is not None:
			pagini.append((titluRaport(ora), cale,
				_coada(textBrutRaport(t), MAX_BRUT_RAPORT) if cu_text else ""))
	t = _citesteText(CADERI, 16 * 1024) if cu_text else ""
	pagini.append((_t("Numărătoarea opririlor"), CADERI, "" if not cu_text else
		(_t("Fiecare rând: secunde de la pornirea receptorului și codul opririi.") + "\n\n" + t.strip() if t and t.strip()
		else _t("Goală: nicio oprire numărată de la ultima pornire a receptorului."))))
	return pagini
