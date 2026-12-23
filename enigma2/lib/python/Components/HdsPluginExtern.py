# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsPluginExtern.py: an error in an external plugin no longer restarts the interface; the user sees the cause on the screen, and the
# team receives the error report (from 0.7.0).
#
# lib/python/python.cpp (ePython::call) calls handle(type, value, stack, call, log) when a Python function called from
# C++ (a clock, a key, the output of a program started with eConsoleAppContainer) ends with an exception; call is the
# "(PyObject_CallObject(...) failed)" line that C++ writes to the log, log is the end of the log before the error
# (the 16 KiB ring of main/bsod.cpp). If the stack passes through a plugin that did not come with the image (a
# Plugins/Extensions/<Name>/ or Plugins/SystemPlugins/<Name>/ folder that is not in PLUGINURI_IMAGINE), handle()
# returns its name: C++ prints the stack to the log as before and continues, without the crash screen and without
# restart. Exception from a list cursor move (selectionChanged method called from C++, 0.7.8) receives
# NUME_SELECTIE: still no restart, but no report and no message ("list cursor move" section). Otherwise it
# returns None and everything remains as before (bsodFatal). Do not throw.
#
# Image plugins: a fixed list (PLUGINURI_IMAGINE), with folders from the source's lib/python/Plugins and the skin package
# plugin; test test_eroare_plugin_extern_070.py keeps it up to date with folders from the source. Any other plugin folder
# is external, as are those from our external plugin feed. Chosen plugin: the deepest external frame in the stack (closest
# to the error location); the path is searched anywhere in the filename (a .pyc has the path of the machine it was
# compiled on).
#
# Report (common specification with server): key=value
# header in order ANTET_CHEI, an empty line, then sections [stiva], [jurnal], [fisiere], [pluginuri_externe], [surse_opkg],
# [jurnal_cadere]. Sent anonymously (no registration, no beta tester agreement) via report-plugin route, with the same
# client as Components/HdsBetaTester.py (urllib). Response {"ok", "code", "vreau_fisierele"}; with
# vreau_fisierele, the package with plugin files (tar.gz, filtered: PachetFisiere) via report-plugin-files route.
# An unsent report (no internet, 5xx, 404, 408, 429) stays in DOSAR_COADA and is retried at 15 minutes, at most 20
# times; another 4xx deletes it.
#
# How much is done, in an interface session, for a plugin:
#   - at every error: the decision (name), the row in the log and, if the current screen crashed while opening, its closing;
#   - a new signature (plugin, exception type, last frame in plugin, message without numbers and paths): the crash
#     log (enigma2_crash_<time>.log, text format of crashed screens from mytest.py, with ANTET header and "Plugin
#     extern: <Name>" row) and the report;
#   - first plugin error: small message on screen (Screens/HdsAnuntRetea): title, cause (CAUZE), "The receiver
#     continues." and the team's phrase, after server response or after at most ASTEPTARE_RASPUNS_S seconds;
#   - over ERORI_PE_MINUT plugin errors in one minute: only one line in the log.
#
# Half-open screen: Session.open (mytest.py) already catches the error from __init__ and from the skin. An error after the
# screen has become the current one (onExecBegin, onShown, show) exits Session.open, which sets the hdsDeschidereEsuata flag;
# with it, keys no longer reach anywhere. After an external plugin error, that screen closes (session.close), and the user
# remains in the previous screen. What the plugin changed before the error is not undone.
#
# THREAD: trateaza() runs on thread enigma2, in the middle of a C++ call: only the decision and cheap composition
# (stack, cause, signature, known header). The crash log, ID, versions, opkg, file list with sha256, sending,
# package, and queue run on a thread (Work, LucruCoada); no HTTP request on thread enigma2. Screen closing and
# the message come from a eTimer. The module imports nothing from enigma2 on load (PC tests); ROOT puts a folder
# in front of system paths, only for tests.
#
# PluginComponent calls raporteazaIncarcare for any plugin that fails to load,
# including image ones. Same report, with load cause, no new message, and
# no screen closing. The name comes from the list, not guessed from the stack.

import atexit
import errno
import gzip
import hashlib
import io
import json
import os
import platform
import re
import stat
import sys
import tarfile
import tempfile
import threading
import time
import traceback

from Tools.HardwareInfo import getModelName
from Tools.HdsFirFundal import FirFundal

RADACINA = ""
SERVER = "https://stb.hdsatelit.com/api/testeri/"
RUTA_RAPORT = "raport-plugin"
RUTA_FISIERE = "raport-plugin-fisiere"
DOSAR_JURNALE = "/home/root/logs"
DOSAR_REZERVA = "/tmp"
DOSAR_COADA = "/home/root/logs/rapoarte-pluginuri"
FISIER_ID = "/etc/enigma2/hds-raport-plugin.id"
PREFIX_PLUGINURI = "/usr/lib/enigma2/python/Plugins/"
# external themes (Components/HdsTemaExterna.py) use the same channel: path = Themes/<theme_folder>
FEL_TEME = "Teme"
PREFIX_TEME = "/usr/share/enigma2/"
OPKG_STATUS = "/var/lib/opkg/status"
OPKG_INFO = "/var/lib/opkg/info"
OPKG_LISTE = "/var/lib/opkg/lists"
OPKG_CONF = "/etc/opkg"
IMAGE_VERSION = "/etc/image-version"
ENIGMA_INFO = "/usr/lib/enigma.info"

# same beginning as crashed screens from mytest.py ("HD Satelit: error report, protected screen"), so tools reading
# logs know it; Components/HdsBetaTester.py and Components/HdsModSigur.py distinguish it by this.
ANTET = "HD Satelit: raport de eroare, plugin extern"

DURATA_MESAJ_MS = 15000
ASTEPTARE_RASPUNS_S = 8
PAS_CEAS_MS = 250
ERORI_PE_MINUT = 5
JURNAL_RANDURI = 300
MESAJ_MAX = 300
# a stack row (source row, ^~~~ underline below it) longer than this is truncated: plugins with code
# hidden in a single row (exec on tens of KB of base64) made every report and crash log ~65 KB.
RAND_STIVA_MAX = 500
CORP_MAX = 1024 * 1024
FISIER_MAX = 5 * 1024 * 1024
FARA_EXTENSIE_MAX = 256 * 1024
PACHET_MAX = 20 * 1024 * 1024
FISIERE_MAX = 2048
INTRARI_MAX = 8192
COADA_MAX = 10
COADA_OCTETI = 5 * 1024 * 1024
COADA_INCERCARI = 20
COADA_PAS_MS = 15 * 60 * 1000
TIMP_CERERE_S = 30

ANTET_CHEI = ("format", "cheie", "receptor_anonim", "model", "imagine", "build", "enigma2", "python", "ora",
	"functionare_s", "plugin", "cale", "pachet", "pachet_versiune", "pachet_sursa", "plugin_versiune",
	"amprenta_fisiere", "semnatura", "cauza", "exceptie", "mesaj", "erori_sesiune")
SECTIUNI = ("stiva", "jurnal", "fisiere", "pluginuri_externe", "surse_opkg", "jurnal_cadere")
# only when they have something, after SECTIONS (MI9: accompanying files of some plugins, INSOTITOARE).
SECTIUNI_OPTIONALE = ("insotitoare",)

# Plugins/<type>/<name> folders of the image: lib/python/Plugins from source and the hdsatelit-skin package (HdsSkinSetari).
PLUGINURI_IMAGINE = frozenset((
	"Extensions/HdsCutListEditor",
	"Extensions/HdsImportSetari",
	"Extensions/HdsNavigator",
	"Extensions/HdsSkinSetari",
	"Extensions/HdsWebControl",
	"Extensions/MediaPlayer",
	"Extensions/MediaScanner",
	"Extensions/PicturePlayer",
	"SystemPlugins/DiseqcTester",
	"SystemPlugins/HdsDvbI",
	"SystemPlugins/Hotplug",
	"SystemPlugins/Satfinder",
	"SystemPlugins/SkinSelector",
	"SystemPlugins/Videomode",
))
FELURI = ("Extensions", "SystemPlugins")

# causes (specification, section 4), in the order they are attempted; no invented cause: otherwise "internal".
CAUZE = ("octeti-text", "python2", "modul-lipsa", "tema", "internet", "fisier", "interna")
# On load, the reason for the user already exists in the plugin list.
CAUZA_INCARCARE = "incarcare"
_OCTETI_TEXT = re.compile(r"can't concat (?:str|bytes) to (?:bytes|str)|can only concatenate str \(not \"bytes\"\) to str"
	r"|'str' object has no attribute 'decode'|'bytes' object has no attribute 'encode'|a bytes-like object is required"
	r"|cannot use a (?:string|bytes) pattern on a (?:bytes|string)-like object")
# NB2 (0.7.6, report 266302): also file, cmp, coerce, apply, buffer, intern, reduce (same names as translator,
# Components/HdsPython2Traducere._NUME_PY2); NeoBoot v10 `open = file` resulted in "internal".
_PYTHON2_NUME = re.compile(r"name '(?:unicode|basestring|xrange|raw_input|long|unichr|execfile|reload|file|cmp|coerce|apply|"
	r"buffer|intern|reduce)' is not defined")
_INTERNET = frozenset(("URLError", "HTTPError", "timeout", "TimeoutError", "ConnectionError", "gaierror", "SSLError"))
_FISIER = frozenset(("FileNotFoundError", "PermissionError", "IsADirectoryError"))

_CADRU = re.compile(r"/Plugins/(Extensions|SystemPlugins)/([^/]+)/")

# file package (specification, section 5).
EXTENSII = frozenset((".py", ".pyc", ".pyo", ".so", ".xml", ".json", ".png", ".jpg", ".jpeg", ".svg", ".gif", ".po",
	".mo", ".txt", ".md", ".sh", ".conf", ".ini", ".cfg", ".html", ".css", ".js", ".ttf"))
# Images and fonts of a theme do not consume the budget for XML and diagnostic code.
EXTENSII_VIZUALE_TEMA = frozenset((".png", ".jpg", ".jpeg", ".svg", ".gif", ".ttf"))
# a row with a password, a token or a key with a value; the key can be in quotes (JSON).
_SECRET_RAND = re.compile(r"(?i)(?:pass|passwd|password|pwd|token|secret|apikey|api_key)[\"']?\s*[=:](.*)")

# MI9 (0.7.6, TODO NB2 15.11 11:27): files outside the plugin folder that explain why it crashed, put in the report
# as [insotitoare] section (in report text: server receives in the file package only files under the plugin folder,
# without .log). NeoBoot: image change script (switch_image.py, in Extensions/NeoBootAurora or on the image
# disk, /media/<loc>/.neoboot-aurora) and its log (/tmp/neoboot-aurora-sync.log; log 2130, report 497094: image
# change exits with error on Vu+ Solo 4K, and the script and log were not coming in the report). Key:
# plugin (Extensions/<name>); values: paths or glob patterns. A .log file is taken only from the queue.
INSOTITOARE = {
	"Extensions/NeoBoot": (
		PREFIX_PLUGINURI + "Extensions/NeoBootAurora/switch_image.py",
		"/media/*/.neoboot-aurora/switch_image.py",
		"/tmp/neoboot-aurora-sync.log",
	),
}
INSOTITOR_MAX = 64 * 1024          # a script: at most this much, from the beginning.
JURNAL_INSOTITOR_MAX = 20 * 1024   # a log: the last this many bytes.
INSOTITOARE_MAX = 4                # files on report (there can be multiple disks with .neoboot-aurora).

# user data mask (like tools/hds-raport.sh.in): full web addresses, IPv4 a.b.x.x, MAC with manufacturer, e-mail.
_URL = re.compile(r"\b[A-Za-z][A-Za-z0-9+.-]*://[^\s\"'<>]+")
_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_MAC = re.compile(r"(?<![0-9A-Fa-f:])([0-9A-Fa-f]{2})[:-]([0-9A-Fa-f]{2})[:-]([0-9A-Fa-f]{2})(?:[:-][0-9A-Fa-f]{2}){3}"
	r"(?![0-9A-Fa-f:])")
_IP4 = re.compile(r"(?<![0-9.])([0-9]{1,3})\.([0-9]{1,3})\.[0-9]{1,3}\.[0-9]{1,3}(?![0-9.])")
_IP6 = re.compile(r"(?<![0-9A-Za-z:])(?:[0-9A-Fa-f]{1,4}:){5,7}[0-9A-Fa-f]{1,4}(?![0-9A-Za-z:])")
_PAROLA_IN_ADRESA = re.compile(r"(://)[^/@\s]*@")

_lacat = threading.Lock()
_pluginuri = {}             # name -> {"hours": [], "errors": 0, "signatures": set(), "shown": False}
_asteptari = []             # messages waiting for server response and threads still working.
_deInchis = [False]
_iesireAJPan = [None]
_ceas = [None]
# TRD6 (MI9): "translated it" / "could not translate" messages after translation requested by a python2 crash (anuntaTraducere).
_anunturiTraducere = []
_ceasCoada = [None]
_firCoada = [None]
_porniriRapoarte = None
_opkg = {}                  # what was read once from opkg (on thread): "status", "folders".
_PORNIRE_MODUL = time.monotonic()


def _jurnal(text):
	print("[HdsPluginExtern] %s" % text)


def _r(cale):
	return RADACINA + cale if RADACINA else cale


# ------------------------------------------------------------------ image software changed under the 0.7.7
# interface (UPD, 683170 support, 2445 tester package, TODO 16.11 00:10): an opkg that changed enigma2-hdsatelit while the
# interface is running (an extension that pulls it, support, command line, reinstallation after settings copy) leaves a
# different program on disk than the one started. C++ plugins and new Python modules, loaded then into the old process, crash
# (ImportError "undefined symbol: _ZN7eThread4killEv", ServiceApp r11 made on 0.7.6 in enigma2 0.7.5): the error comes from
# the mix, not the plugin, so the external plugin report is not sent, and Extensions no longer re-read plugins and
# restart the interface (Components/HdsExtensiiLucru.reincarcaPluginuri).
EXECUTABIL_PORNIT = "/proc/self/exe"
_STERS = " (deleted)"


def imagineSchimbataPeDisc(exe=None, citesteLegatura=None, stare=None):
	"""True when the enigma2 program on disk is no longer the one running in this process. It is taken from the process, not
	from the version written on disk: opkg unarchives with unlink, so the new program has a different inode, and /proc/self/exe still
	leads to the started one (with " (deleted)" when its path is no longer its own). Only in the enigma2 process; in any other process
	(PC tests) and at any read error: False. Do not raise."""
	exe = exe or EXECUTABIL_PORNIT
	citesteLegatura = citesteLegatura or os.readlink
	stare = stare or os.stat
	try:
		cale = citesteLegatura(exe)
	except (OSError, ValueError, NotImplementedError):
		return False
	sters = cale.endswith(_STERS)
	if sters:
		cale = cale[:-len(_STERS)]
	if os.path.basename(cale) != "enigma2":
		return False
	if sters:
		return True
	try:
		pornit, pe_disc = stare(exe), stare(cale)
	except OSError:
		return True       # program is no longer at its path.
	return (pornit.st_dev, pornit.st_ino) != (pe_disc.st_dev, pe_disc.st_ino)


# ------------------------------------------------------------------ the decision

def pluginDinCale(cale):
	"""(type, name) of the external plugin from a file path, or None (image plugin or not in a plugin folder)."""
	m = None
	for m in _CADRU.finditer((cale or "").replace("\\", "/")):
		pass
	if m is None or "%s/%s" % (m.group(1), m.group(2)) in PLUGINURI_IMAGINE:
		return None
	return m.group(1), m.group(2)


def cadre(stiva):
	"""(file, row) for each stack frame, from the C++ call to the error site."""
	rez = []
	while stiva is not None:
		rez.append((stiva.tb_frame.f_code.co_filename, stiva.tb_lineno or 0))
		stiva = stiva.tb_next
	return rez


def pluginDinStiva(stiva):
	"""Name of the external plugin of the deepest external frame in the stack, or None."""
	p = _pluginSiCadru(stiva)
	return p[1] if p else None


def _pluginSiCadru(stiva):
	"""(type, name, file relative to Plugins/, row) for the deepest external frame, or None."""
	gasit = None
	while stiva is not None:
		cale, rand = stiva.tb_frame.f_code.co_filename, stiva.tb_lineno or 0
		p = pluginDinCale(cale)
		# Bytecode, Cython and exec may retain a build path with directories.
		# Require both installed module identifiers to agree and never override
		# an explicit plugin path, including a plugin shipped with the image.
		if p is None and "/Plugins/" not in cale.replace("\\", "/"):
			date = stiva.tb_frame.f_globals
			fisier, modul = date.get("__file__"), date.get("__name__")
			identitate = pluginDinCale(fisier) if isinstance(fisier, str) else None
			if identitate is not None and isinstance(modul, str):
				prefix = "Plugins.%s.%s" % identitate
				sursa = cale.replace("\\", "/")
				baza = fisier.replace("\\", "/").rsplit("/", 1)[-1].split(".", 1)[0]
				compilat = (fisier.endswith(".so") and sursa.rsplit("/", 1)[-1] in (baza + ".py", baza + ".pyx"))
				# Some extensions are imported directly from their own directory.
				direct = (compilat and not modul.startswith("Plugins.") and modul.rsplit(".", 1)[-1] == baza
					and getattr(sys.modules.get(modul), "__dict__", None) is date)
				din_pachet = modul == prefix or modul.startswith(prefix + ".")
				if direct or din_pachet:
					cale, p = fisier, identitate
		if p is not None:
			cale = cale.replace("\\", "/")
			gasit = (p[0], p[1], cale[cale.rindex("/Plugins/") + len("/Plugins/"):], rand)
		stiva = stiva.tb_next
	return gasit


# ------------------------------------------------------------------ converters and renderers of external themes (0.7.8) An
# external theme brings files in its package to Components/Converter, Renderer or Sources (CobaltFHD:
# Converter/FhromaExtra). An exception from them on a C++ call (converter's Poll timer, an event) has no frame in Plugins/,
# so it restarted the interface, and the theme was rejected at the next startup (Vu+ Duo 4K SE, 0.7.7, FhromaExtra.py:72
# AttributeError). As with OE-Alliance images (config.crash.bsodpython off), the error is written to the log and the interface
# continues: only that element remains empty; the report goes to the theme channel (Themes/<its folder>). The file belongs to
# the theme when the opkg package containing it is not the Components/Element.py package (the image); manually placed files,
# without a package, remain as before. Matching is by name, without extension: themes often bring only .pyc/.pyo,
# and co_filename can be the path on the author's computer.
_CADRU_COMPONENTA = re.compile(r"/Components/(Converter|Renderer|Sources)/([^/]+?)\.py[co]?$")
PREFIX_COMPONENTE = "/usr/lib/enigma2/python/Components/"
COMPONENTA_IMAGINE = "Element"
FELURI_COMPONENTE = ("Converter", "Renderer", "Sources")
# image packages, and when they don't have Element.py (image theme, theme compatibility).
PACHETE_IMAGINE = ("enigma2-hdsatelit", "hdsatelit-", "hds-")


def componenteTeme():
	"""{"Converter/X": (type, name)} for files in Components/{Converter,Renderer,Sources} of opkg packages that are not
	image ones; (FEL_TEME, theme folder) when the package has a folder in /usr/share/enigma2, otherwise
	(FEL_TEME, package). Once per process."""
	with _lacat:
		if "componente" in _opkg:
			return _opkg["componente"]
	pe_pachet = {}
	imagine = set()
	try:
		liste = sorted(n for n in os.listdir(_r(OPKG_INFO)) if n.endswith(".list"))
	except OSError:
		liste = []
	for n in liste:
		text = _citeste(os.path.join(OPKG_INFO, n), 4 * 1024 * 1024)
		if PREFIX_COMPONENTE not in text:
			continue
		pachet = n[:-5]
		for rand in text.splitlines():
			cale = rand.split("\t", 1)[0].strip()
			if not cale.startswith(PREFIX_COMPONENTE):
				continue
			parti = os.path.splitext(cale[len(PREFIX_COMPONENTE):])[0].split("/")
			if parti == [COMPONENTA_IMAGINE]:
				imagine.add(pachet)
			elif len(parti) == 2 and parti[0] in FELURI_COMPONENTE and parti[1] and parti[1] != "__init__":
				pe_pachet.setdefault(pachet, set()).add(parti[0] + "/" + parti[1])
	teme = {}
	for cheie, pachet in dosarePachete().items():
		if cheie.startswith(FEL_TEME + "/"):
			teme.setdefault(pachet, cheie[len(FEL_TEME) + 1:])
	rez = {}
	for pachet in sorted(pe_pachet):
		if pachet in imagine or pachet.startswith(PACHETE_IMAGINE):
			continue
		for cheie in pe_pachet[pachet]:
			rez.setdefault(cheie, (FEL_TEME, teme.get(pachet) or pachet))
	if not imagine:
		# without image package in lists (broken lists): cannot distinguish, remains as before.
		rez = {}
	with _lacat:
		_opkg["componente"] = rez
	return rez


def _temaSiCadru(stiva):
	"""(FEL_TEME, theme name, "Components/<type>/<file>", row) for the deepest frame in a converter, renderer
	or source brought by an external theme, or None."""
	gasit = None
	componente = None
	for cale, rand in cadre(stiva):
		m = _CADRU_COMPONENTA.search((cale or "").replace("\\", "/"))
		if m is None:
			continue
		if componente is None:
			componente = componenteTeme()
		t = componente.get(m.group(1) + "/" + m.group(2))
		if t is not None:
			gasit = (t[0], t[1], "Components/%s/%s.py" % (m.group(1), m.group(2)), rand)
	return gasit


# "Cls.method() missing 1 required positional argument", "f() takes 2 positional arguments but 3 were given": name of the called function.
_APEL_GRESIT = re.compile(r"^([\w.<>]+)\(\) (?:missing \d+ required|takes \d+|takes from|takes no |got an unexpected keyword|got multiple values)")


def _actiuneDinStiva(stiva):
	"""Only accept actual key dispatch frames, never arbitrary timed or web calls."""
	modul = sys.modules.get("Components.ActionMap")
	if not hasattr(modul, "NumberActionMap"):
		return None, None
	normal = modul.ActionMap.action.__code__
	numeric = modul.NumberActionMap.action.__code__
	harta = apel = None
	while stiva is not None:
		if stiva.tb_frame.f_code is normal or stiva.tb_frame.f_code is numeric:
			date = stiva.tb_frame.f_locals
			harta, apel = date.get("self"), date.get("functie")
		stiva = stiva.tb_next
	return harta, apel


def _modulActiune(nume):
	"""A native plugin may register its module as 'main' instead of its full package name."""
	if not isinstance(nume, str):
		return None
	modul = sys.modules.get(nume)
	cale = getattr(modul, "__file__", None)
	if not isinstance(cale, str) or not cale.startswith(PREFIX_PLUGINURI) or modul.__name__ != nume:
		return None
	p = pluginDinCale(cale)
	if p is None:
		return None
	prefix = "Plugins.%s.%s" % p
	if nume == prefix or nume.startswith(prefix + "."):
		return p
	if cale.endswith(".so") and nume == os.path.basename(cale).split(".")[0]:
		return p
	return None


def _cadruActiune(stiva):
	"""Check the actual callback when a native method supplies no usable Python frame."""
	_, apel = _actiuneDinStiva(stiva)
	nume = getattr(apel, "__module__", None)
	p = _modulActiune(nume)
	if p is None:
		return None
	modul = sys.modules[nume]
	functie = getattr(apel, "__func__", apel)
	if getattr(functie, "__globals__", None) is not vars(modul):
		# A native method may have no globals. Reject an unrelated module of the same name.
		clasa = type(getattr(apel, "__self__", None))
		if vars(modul).get(clasa.__name__) is not clasa:
			return None
	rand = getattr(getattr(functie, "__code__", None), "co_firstlineno", 0)
	return p[0], p[1], modul.__file__[len(PREFIX_PLUGINURI):], rand


def _pluginDinApel(tip, valoare, stiva):
	"""TypeError when calling an external plugin function (wrong arguments): the stack has no frame from the plugin because the function failed
	to start. For example, the image closes a crashed screen with close() without a value, while the plugin callback requires one (Session.processDelay
	-> callback(*retval)). The called function is searched for by name in the deepest frame's variables; if it belongs to an external plugin, it
	returns (type, name, relative file, first line of the function), otherwise None."""
	if stiva is None or not issubclass(tip, TypeError):
		return None
	m = _APEL_GRESIT.match(_text(valoare))
	if m is None:
		return None
	cerut = m.group(1)
	while stiva.tb_next is not None:
		stiva = stiva.tb_next
	for x in list(stiva.tb_frame.f_locals.values()):
		f = getattr(x, "__func__", x)
		cod = getattr(f, "__code__", None)
		if cod is None or getattr(f, "__qualname__", None) not in (cerut, cerut.rsplit(".", 1)[-1]) and getattr(f, "__name__", None) != cerut:
			continue
		p = pluginDinCale(cod.co_filename)
		if p is not None:
			cale = cod.co_filename.replace("\\", "/")
			return (p[0], p[1], cale[cale.rindex("/Plugins/") + len("/Plugins/"):], cod.co_firstlineno)
	return None


def cauza(tip, valoare):
	"""Cause code (CAUSES), based on exception type and message."""
	clase = set(c.__name__ for c in getattr(tip, "__mro__", (tip,)))
	mesaj = _text(valoare)
	if clase & {"TypeError", "AttributeError"} and _OCTETI_TEXT.search(mesaj):
		return "octeti-text"
	if "SyntaxError" in clase and pluginDinCale(getattr(valoare, "filename", None) or ""):
		return "python2"
	if "NameError" in clase and _PYTHON2_NUME.search(mesaj):
		return "python2"
	if clase & {"ModuleNotFoundError", "ImportError"}:
		return "modul-lipsa"
	if "SkinError" in clase:
		return "tema"
	if clase & _INTERNET:
		return "internet"
	if clase & _FISIER or ("OSError" in clase and getattr(valoare, "errno", None) in (errno.ENOSPC, errno.EROFS)):
		return "fisier"
	return "interna"


def _text(valoare):
	try:
		return str(valoare)
	except Exception:
		return ""


def semnatura(nume, tip, cadru, mesaj):
	"""sha256 hex of: the plugin, exception type, last frame from the plugin (relative file:line), message without paths and numbers.
	The same error produces the same signature on any receiver."""
	curat = re.sub(r"\S*[/\\]\S*", "", mesaj or "")
	curat = " ".join(re.sub(r"[0-9]+", "", curat).split())
	text = "\n".join((nume, getattr(tip, "__name__", str(tip)), cadru, curat))
	return hashlib.sha256(text.encode("utf-8", "replace")).hexdigest()


# ------------------------------------------------------------------ moving a list cursor (forum 1671, 0.7.8) C++ signal
# eListbox.selectionChanged calls the selectionChanged method of the list component (Renderer/Listbox, ConfigList,
# MenuList, ServiceList, EpgList, MovieList, HelpMenuList), and it calls the screens, via onSelectionChanged. An exception
# from there (index of an emptied list, a closed screen, a row without an element, a lost source) reached here without an external
# plugin in the stack and restarted the interface, with recordings and timeshift running: over 20 restarts from
# ConfigList.handleInputHelpers at testers on 0.7.4, Listbox without source at a SF8008 on 0.7.6. Now C++ writes the stack
# to the log and the interface continues (like OE-Alliance, config.crash.bsodpython): that move no longer calls its
# callbacks after the crashed one, the next one calls them again. No report, no message on screen and no closing of the
# screen (it's not a plugin); an external plugin in the stack has priority (its report). A single line in the log per
# signature (type and location), without files written from the interface thread: hds-caderi.log remains for true crashes.
# Recognition: the first frame of the stack (function called from C++) is a method named SELECTION; all image components linked
# to the signal use this name (test_sel_selectie_lista_078 test searches for them in the source).
SELECTIE = "selectionChanged"
# The name given to C++ (the line "error in the external plugin %s: no restart of the user interface"); with spaces and parentheses,
# so it cannot be a plugin folder.
NUME_SELECTIE = "(no plugin: list selection change)"
SELECTIE_SCRISE_MAX = 64
_selectieScrise = set()


def selectieLista(tip, stiva):
	"""(error location "Fisier.py:line", class) when the exception came out of a list cursor move, otherwise None. Class:
	the deepest screen in the stack (a class with Screen among bases), otherwise the class of the deepest frame with
	self. Only types are read, not object attributes (a foreign __getattr__ is not called)."""
	if stiva is None or tip is None or not issubclass(tip, Exception):
		return None
	if stiva.tb_frame.f_code.co_name != SELECTIE:
		return None
	loc, ecran, clasa = "", "", ""
	while stiva is not None:
		cadru = stiva.tb_frame
		cale = cadru.f_code.co_filename.replace("\\", "/")
		loc = "%s:%d" % (cale.rsplit("/python/", 1)[-1], stiva.tb_lineno or 0)
		eu = cadru.f_locals.get("self")
		if eu is not None:
			t = type(eu)
			clasa = t.__name__
			if any(b.__name__ == "Screen" for b in t.__mro__):
				ecran = clasa
		stiva = stiva.tb_next
	return loc, ecran or clasa


def _dupaSelectie(tip, valoare, loc, ecran):
	"""Log line, once per signature (exception type and location); the full stack is written by C++ after us."""
	nume = getattr(tip, "__name__", str(tip))
	sem = (nume, loc)
	if sem in _selectieScrise:
		return
	if len(_selectieScrise) < SELECTIE_SCRISE_MAX:
		_selectieScrise.add(sem)
	_jurnal("eroare la mutarea cursorului unei liste (%s %s: %s; in %s): interfata merge mai departe, fara repornire"
		% (loc, nume, unRand(_text(valoare), MESAJ_MAX), ecran or "?"))


def _swapActiv(valoare):
	"""Kernel refusal to clear virtual memory is an expected protection."""
	if not isinstance(valoare, PermissionError) or valoare.errno != errno.EPERM or not valoare.filename:
		return False
	try:
		with open(_r('/proc/swaps'), 'r', encoding='utf-8', errors='replace') as f:
			randuri = f.read(65536).splitlines()[1:]
		for rand in randuri:
			parti = rand.split()
			if not parti:
				continue
			cale = parti[0].replace('\\040', ' ')
			if cale == valoare.filename:
				return True
			try:
				if os.path.samefile(cale, valoare.filename):
					return True
			except OSError:
				pass
	except OSError:
		pass
	return False


def _dialogIesireAJPan(stiva):
	"""Identify the active owner of the failed exit action, including wrapped callbacks."""
	from Components.ActionMap import ActionMap
	actiune = None
	while stiva is not None:
		if stiva.tb_frame.f_code is ActionMap.action.__code__:
			actiune = stiva.tb_frame.f_locals
		stiva = stiva.tb_next
	if not actiune or actiune.get("action") not in ("cancel", "exit", "back", "close"):
		return None
	sesiune = _sesiune()
	ecran = getattr(sesiune, "current_dialog", None)
	if ecran is None or not sesiune.in_exec or not ecran.execing:
		return None
	harta = actiune["self"]
	apel = harta.actions.get(actiune["action"])
	if getattr(apel, "__self__", None) is ecran or (isinstance(ecran, dict) and any(x is harta for x in dict.values(ecran))):
		return ecran
	return None


def trateaza(tip, valoare, stiva, apel=None, jurnal=None):
	"""Called from C++ (ePython::call) with the exception caught. External plugin name (interface continues),
	NUME_SELECTIE for an error moving a list cursor (likewise, no report) or None (as before: crash screen
	and restart). Does not throw."""
	try:
		# Requested exit (sys.exit) is not an error: remains as before.
		if tip is None or issubclass(tip, (SystemExit, KeyboardInterrupt)):
			return None
		p = _pluginSiCadru(stiva) or _pluginDinApel(tip, valoare, stiva) or _cadruActiune(stiva) or _temaSiCadru(stiva)
	except Exception as e:
		_jurnal("stiva nu se poate citi: %r" % (e,))
		return None
	if p is None:
		try:
			s = selectieLista(tip, stiva)
		except Exception as e:
			_jurnal("stiva mutarii cursorului nu se poate citi: %r" % (e,))
			return None
		if s is None:
			return None
		try:
			_dupaSelectie(tip, valoare, s[0], s[1])
		except Exception as e:
			# Log line must not trigger a restart.
			_jurnal("dupa eroarea la mutarea cursorului: %r" % (e,))
		return NUME_SELECTIE
	fel, nume, fisier, rand = p
	# AJPan File Manager can hit a misspelled return on EXIT. Never replay the action.
	if (fel == "Extensions" and nume == "AJPan" and tip is NameError
			and getattr(valoare, "name", None) == "reutrn" and not _coadaOprita[0]):
		try:
			ecran = _dialogIesireAJPan(stiva)
			if ecran is not None:
				_iesireAJPan[0] = ecran
		except Exception as e:
			_jurnal("AJPan exit action: %r" % (e,))
	try:
		if nume == "FileCommander" and _swapActiv(valoare):
			from Tools import Notifications
			from Screens.MessageBox import MessageBox
			Notifications.AddPopup(_("Fișierul este folosit ca memorie virtuală și a fost păstrat. Oprește memoria virtuală înainte de ștergere."),
				type=MessageBox.TYPE_INFO, timeout=12, id="HdsSwapActiv")
			_jurnal("FileCommander: fisierul de memorie virtuala activ a fost pastrat; ecranul ramane deschis")
			return nume
		_dupaDecizie(fel, nume, "%s:%d" % (fisier, rand), tip, valoare, stiva, apel, jurnal)
	except Exception as e:
		# What follows the decision (log, report, message) must not trigger a restart.
		_jurnal("dupa eroarea pluginului %s: %r" % (nume, e))
		if _iesireAJPan[0] is not None:
			# A failed report may have skipped the usual timer start.
			try:
				_programeaza()
			except Exception:
				_iesireAJPan[0] = None
	return nume


def ascultatorCazut(apel):
	"""From the `except` block calling service listeners (Navigation.dispatchEvent, ServiceEventTracker.event), with
	the caught exception. When the stack passes through an external plugin: report as from C++ (handles), stack in log,
	True, and the loop continues with other listeners. Previously, the error propagated to C++ and subsequent listeners
	did not receive the event: zap, audio track selection, automatic AC3 output, or channel volume could be missing
	(GigaBlue UHD TRIO 4K, sound lost on zap along with VFDControl error, forum 588). Otherwise False: error propagates
	as before (crash screen for image code). Does not raise."""
	try:
		tip, valoare, stiva = sys.exc_info()
		if tip is None:
			return False
		nume = trateaza(tip, valoare, stiva, apel, None)
		if not nume:
			return False
		stiva_text = _textExceptie(tip, valoare, stiva).rstrip()
		print("[HdsPluginExtern] %s: eroare in pluginul extern %s, ceilalti ascultatori merg mai departe" % (apel, nume))
		print(stiva_text)
		return True
	except Exception as e:
		_jurnal("ascultatorul cazut: %r" % (e,))
		return False


def raporteazaIncarcare(fel, nume, tip, valoare, stiva, etapa="import"):
	"""Any plugin crashed on load: same anonymous report, on thread. Does not raise."""
	try:
		if tip is None or issubclass(tip, (SystemExit, KeyboardInterrupt)):
			return
		if "%s/%s" % (fel, nume) not in PLUGINURI_IMAGINE and motivIncompatibil(valoare):
			return raporteazaRefuz(fel, nume, valoare, incarcare=True)
		# Native import and descriptor can crash without a plugin frame.
		# SyntaxError has file and line in the exception, not in the stack.
		baza = "%s/%s/" % (fel, nume)
		ultim = baza + "plugin.py:0"
		pozitii = cadre(stiva)
		if isinstance(valoare, SyntaxError):
			pozitii.append((valoare.filename or "", valoare.lineno or 0))
		for cale, rand in pozitii:
			cale = cale.replace("\\", "/")
			semn = "/Plugins/" + baza
			if semn in cale:
				ultim = "%s:%d" % (cale.rsplit("/Plugins/", 1)[1], rand)
		cadru = "incarcare/%s:%s" % (etapa, ultim)
		apel = "Incarcare %s/%s: %s" % (fel, nume, etapa)
		_dupaDecizie(fel, nume, cadru, tip, valoare, stiva, apel, None,
			incarcare=True)
	except Exception as e:
		_jurnal("raportul incarcarii pluginului %s: %r" % (nume, e))


_actiuneEsuata = [None]


def _retineActiune(fel, nume, stiva):
	"""Remember one activation, not just a reusable screen or a plugin name."""
	if _coadaOprita[0] or threading.current_thread() is not threading.main_thread():
		return
	harta, _ = _actiuneDinStiva(stiva)
	if harta is None:
		return
	sesiune = _sesiune()
	ecran = getattr(sesiune, "current_dialog", None)
	active = getattr(ecran, "active_components", None)
	if (active and sesiune.in_exec and ecran.execing and any(x is harta for x in active)
			and _modulActiune(type(ecran).__module__) == (fel, nume)):
		# Arm the same one-shot timer even if composing or starting the report fails.
		_programeaza()
		_actiuneEsuata[0] = (ecran, active, harta, sys.modules[type(ecran).__module__])


def _inchideActiune(sesiune):
	cerere, _actiuneEsuata[0] = _actiuneEsuata[0], None
	if cerere is None or sesiune is None:
		return
	ecran, active, harta, modul = cerere
	try:
		if (sesiune.current_dialog is ecran and sesiune.in_exec and ecran.execing
				and ecran.active_components is active and any(x is harta for x in active)
				and sys.modules.get(type(ecran).__module__) is modul):
			sesiune.close(ecran)
	except Exception as e:
		_jurnal("closing failed plugin action: %r" % (e,))


def _dupaDecizie(fel, nume, cadru, tip, valoare, stiva, apel, jurnal,
		acum=None, mono=None, incarcare=False):
	acum = time.time() if acum is None else acum
	mono = time.monotonic() if mono is None else mono
	st = _pluginuri.setdefault(nume, {"ore": [], "erori": 0, "semnaturi": set(), "aratat": False})
	st["erori"] += 1
	st["ore"] = [t for t in st["ore"] if mono - t < 60] + [mono]
	if not incarcare:
		_deInchis[0] = True
		try:
			_retineActiune(fel, nume, stiva)
		except Exception as e:
			_jurnal("identifying failed plugin action: %r" % (e,))
	if len(st["ore"]) > ERORI_PE_MINUT:
		_jurnal("peste %d erori intr-un minut in pluginul extern %s: interfata merge mai departe" % (ERORI_PE_MINUT, nume))
		_programeaza()
		return
	mesaj = _text(valoare)
	sem = semnatura(nume, tip, cadru, mesaj)
	if sem in st["semnaturi"]:
		_jurnal("eroare din nou in pluginul extern %s: interfata merge mai departe" % nume)
		_programeaza()
		return
	st["semnaturi"].add(sem)
	if imagineSchimbataPeDisc():
		# 0.7.7 (UPD): old process with new image program on disk; interface restart fixes it, report would be false.
		_jurnal("eroare in pluginul extern %s dupa schimbarea programului imaginii pe disc (interfata trebuie repornita): "
			"raportul nu pleaca" % nume)
		_programeaza()
		return
	cod = CAUZA_INCARCARE if incarcare else cauza(tip, valoare)
	if cod == "modul-lipsa":
		# A Python module from our feed installs itself (Components/HdsModuleLipsa.py); report goes out anyway.
		try:
			from Components import HdsModuleLipsa
			HdsModuleLipsa.dinExceptie(valoare, (PREFIX_TEME if fel == FEL_TEME else PREFIX_PLUGINURI + fel + "/") + nume, nume)
		except Exception as e:
			_jurnal("modulul lipsa: %r" % (e,))
	ecran = cauzaEcran(cod, valoare)
	if cod == "python2" and fel in FELURI:
		# TRD6 (MI9): the image translates the entire plugin on a thread and reads the list again; the user is notified when ready
		# (anuntaTraducere). Report keeps the python2 cause (server's fixed list).
		try:
			from Components import HdsPython2Traducere
			if HdsPython2Traducere.traduceDupaCadere(fel, nume, PREFIX_PLUGINURI + fel + "/" + nume, valoare):
				ecran = "python2-traducere"
		except Exception as e:
			_jurnal("traducerea dupa cadere: %r" % (e,))
	raport = compuneRaport(fel, nume, cod, sem, tip, valoare, stiva, apel, jurnal, st["erori"], acum, mono)
	_jurnal("eroare in pluginul extern %s (%s): interfata merge mai departe; jurnalul si raportul pe fir" % (nume, cod))
	lucru = Lucru(raport)
	lucru.start()
	arata = not incarcare and not st["aratat"]
	if arata:
		st["aratat"] = True
	_asteptari.append({"nume": nume, "cauza": ecran, "lucru": lucru, "termen": mono + ASTEPTARE_RASPUNS_S,
		"arata": arata})
	_programeaza()


def cauzaEcran(cod, valoare):
	"""Screen text code: as in the report, except for a module linked to another Python (Components/HdsAltPython), which
	remains missing-module in the report (server's fixed list, section 4) and has its own text on screen."""
	try:
		from Components import HdsAltPython
	except ImportError:
		HdsAltPython = None
	try:
		if HdsAltPython is not None and HdsAltPython.versiuneDinExceptie(valoare):
			return "alt-python"
	except Exception:
		pass
	return cod


def motivIncompatibil(valoare):
	"""Short reason only for incompatibility proven by the loader."""
	try:
		from Components import HdsAltPython
		e = HdsAltPython.exceptieDinLant(valoare)
		if e is not None:
			v = e.hdsAltPython
			if re.fullmatch(r"\d+\.\d+", v):
				return _("făcut pentru Python %s, imaginea are Python %s") % (v, HdsAltPython.textVersiune(HdsAltPython.ACUM))
			return _("făcut pentru altă versiune de Python")
	except Exception:
		pass
	vazute = set()
	for _i in range(16):
		if valoare is None or id(valoare) in vazute:
			break
		vazute.add(id(valoare))
		if isinstance(valoare, ImportError) and re.search(
				r"\.so(?:\.\d+)*: (?:ELF file data encoding not (?:little|big)-endian|wrong ELF class: ELFCLASS(?:32|64))", str(valoare)):
			return _("fișier binar făcut pentru altă arhitectură")
		valoare = getattr(valoare, "__cause__", None) or getattr(valoare, "__context__", None)
	return ""


def raporteazaRefuz(fel, nume, valoare, acum=None, mono=None, incarcare=False):
	"""An external plugin that the loader (Components/PluginComponent.py) did not start because one of its modules is
	made for a different Python (value: exception, with module path in .path): crash log and report, as with an error,
	once per signature per session, without on-screen message (given by the list of plugins that failed to load). True
	if a report was started. Does not raise."""
	try:
		if "%s/%s" % (fel, nume) in PLUGINURI_IMAGINE:
			return False
		acum = time.time() if acum is None else acum
		mono = time.monotonic() if mono is None else mono
		cale = (getattr(valoare, "path", None) or getattr(valoare, "filename", None) or "").replace("\\", "/")
		cadru = (cale[cale.rindex("/Plugins/") + len("/Plugins/"):] if "/Plugins/" in cale else cale.rsplit("/", 1)[-1]) \
			or "%s/%s" % (fel, nume)
		cadru += ":0"
		st = _pluginuri.setdefault(nume, {"ore": [], "erori": 0, "semnaturi": set(), "aratat": False})
		st["erori"] += 1
		tip = type(valoare)
		sem = semnatura(nume, tip, cadru, _text(valoare))
		if sem in st["semnaturi"]:
			return False
		st["semnaturi"].add(sem)
		cod = CAUZA_INCARCARE if incarcare else cauza(tip, valoare)
		raport = compuneRaport(fel, nume, cod, sem, tip, valoare, getattr(valoare, "__traceback__", None), None, None,
			st["erori"], acum, mono, neincarcat=True)
		_jurnal("pluginul extern %s nu s-a incarcat (%s): raportul pe fir" % (nume, cod))
		lucru = Lucru(raport)
		lucru.start()
		# No message, but tracked like the others: a report left in queue (usually network not ready when plugins
		# are read) starts the queue timer, does not wait for next boot.
		_asteptari.append({"nume": nume, "cauza": cod, "lucru": lucru, "termen": mono + ASTEPTARE_RASPUNS_S, "arata": False})
		try:
			_programeaza()
		except Exception as e:
			_jurnal("ceasul raportului pluginului %s: %r" % (nume, e))
		return True
	except Exception as e:
		_jurnal("raportul pluginului %s care nu s-a incarcat: %r" % (nume, e))
		return False


# ------------------------------------------------------------------ plugin holding the interface (PZI0612A, 06.12.2026)
# Components/HdsPaznic.SupraveghetorPluginExtern sees an external plugin holding the main thread (or processor, with its
# threads) for at least HdsPaznic.PRAG_RAPORT_PLUGIN_S seconds. Until now, the watchdog waited at most 10 minutes
# and stopped the interface, and the team received nothing: at THAMER 7 Channels on Novaler 4K PRO (05.12) the plugin package
# was searched for manually. Now the plugin report is sent with cause CAUZA_TINE: main thread stack (and plugin threads,
# when they hold the processor), how long it lasted, watchdog log and, at server request, the file package (same filters
# as for errors). No crash log (it's not a crash) and no message from this module: the message is given
# by HdsPaznic. A single report per signature (plugin and frame through which the thread entered it) in one receiver startup,
# and over interface restarts: state stays in REPORTED (in RAM). A lost report (interface stopped while sending)
# is not counted, so it goes again at the next lock.
# THREAD: raporteazaTineInterfata is called from the watchdog's monitoring thread, while the main thread is held:
# only cheap composition, no imports, no eTimer, no _plugins and _waits (they belong to the main thread). Frames come
# already copied, as (file, line, function). Source lines, log and the rest go on the Work thread (pe_fir).
CAUZA_TINE = "tine-interfata"
EXCEPTIE_TINE = "TineInterfata"
RAPORTATE = "/var/run/hds-plugin-tine.raportate"
RAPORTATE_MAX = 64
JURNAL_PAZNIC_MAX = 16000
_lacatRaportate = threading.Lock()


class _Raportat(object):
	"""In place of the Work thread, when the same signature has already left in this boot: same form (.gata, .ok,
	.in_coada), plus .vechi."""

	def __init__(self, stare):
		self.gata = True
		self.ok = stare == TRIMIS
		self.in_coada = stare == "coada"
		self.vechi = True


def citesteRaportate(cale=None):
	"""{signature: state} (state: SENT or "queue"). Does not raise."""
	rez = {}
	try:
		with open(cale or RAPORTATE, "r") as f:
			for rand in f.read(65536).splitlines():
				parti = rand.split("\t")
				if len(parti) == 2 and re.fullmatch(r"[0-9a-f]{64}", parti[0]) and parti[1] in (TRIMIS, "coada"):
					rez[parti[0]] = parti[1]
	except (IOError, OSError):
		pass
	return rez


def noteazaRaportat(sem, stare, cale=None):
	"""State of a report from the plugin holding the interface, for subsequent interface boots. Does not raise."""
	cale = cale or RAPORTATE
	with _lacatRaportate:
		toate = citesteRaportate(cale)
		toate.pop(sem, None)
		toate[sem] = stare
		randuri = ["%s\t%s" % kv for kv in list(toate.items())[-RAPORTATE_MAX:]]
		try:
			with open(cale + ".nou", "w") as f:
				f.write("\n".join(randuri) + "\n")
			os.replace(cale + ".nou", cale)
		except (IOError, OSError) as e:
			_jurnal("rapoartele pluginurilor care tin interfata: %s" % e)


def _cadruDeIntrare(fel, nume, cadre):
	"""'Type/Name/fisier.py:line' for the first frame (from mytest.py to current location) from the plugin: the location
	through which the thread entered the plugin, the same at every look (the deepest changes at every sample)."""
	for fisier, rand, _functie in cadre or ():
		p = pluginDinCale(fisier)
		if p == (fel, nume):
			cale = fisier.replace("\\", "/")
			return "%s:%d" % (cale[cale.rindex("/Plugins/") + len("/Plugins/"):], rand)
	return "%s/%s/?:0" % (fel, nume)


def _textCadre(cadre, surse=False):
	"""Frames (file, line, function), from mytest.py to current location, as in traceback; with sources=True and line
	from file (only on Work thread: reads from disk)."""
	randuri = []
	for fisier, rand, functie in cadre or ():
		randuri.append('  File "%s", line %d, in %s' % (fisier, rand, functie))
		if surse:
			try:
				import linecache
				text = linecache.getline(fisier, rand).strip()
			except Exception:
				text = ""
			if text:
				randuri.append("    " + (text if len(text) <= RAND_STIVA_MAX else text[:RAND_STIVA_MAX] + " ..."))
	return randuri


def textTineInterfata(fel, nume, cadre, secunde, fire=None, surse=False):
	"""Stack text for report: how long it lasted, main thread stack and plugin threads (threads: [(name, frames)])."""
	randuri = ["Pluginul extern %s/%s tine firul principal al interfetei de %d s; paznicul asteapta." % (fel, nume,
		int(secunde)), "Firul principal, de la mytest.py la locul de acum:"]
	randuri += _textCadre(cadre, surse)
	for nume_fir, cadre_fir in fire or ():
		randuri.append("Firul %s:" % nume_fir)
		randuri += _textCadre(cadre_fir, surse)
	return "\n".join(randuri)


def _coadaJurnal(cale, maxim=JURNAL_PAZNIC_MAX):
	try:
		with open(cale, "rb") as f:
			try:
				f.seek(-maxim, os.SEEK_END)
			except (IOError, OSError):
				f.seek(0)
			return f.read(maxim).decode("utf-8", "replace")
	except (IOError, OSError):
		return ""


def raporteazaTineInterfata(fel, nume, cadre, secunde, fire=None, jurnal=None, raportate=None, acum=None, mono=None,
		porneste=True):
	"""Report of the external plugin holding the interface (section above), from the watchdog's monitoring thread.
	frames: [(file, line, function)] of the main thread, from mytest.py to current location; threads: [(thread name,
	frames)] of plugin threads holding the processor; log: watchdog log (its queue goes into [log]). Returns
	started Work thread, a _Reported when signature already left, or None. start=False: composed report, not started
	(probes). Does not raise."""
	try:
		acum = time.time() if acum is None else acum
		mono = time.monotonic() if mono is None else mono
		if "%s/%s" % (fel, nume) in PLUGINURI_IMAGINE:
			return None
		mesaj = "firul principal tinut de pluginul extern %d s" % int(secunde)
		sem = semnatura(nume, EXCEPTIE_TINE, _cadruDeIntrare(fel, nume, cadre), mesaj)
		vechi = citesteRaportate(raportate).get(sem)
		if vechi is not None and porneste:
			_jurnal("pluginul extern %s tine interfata: raportul acestei semnaturi a plecat deja (%s)" % (nume, vechi))
			return _Raportat(vechi)
		antet = dict((k, "") for k in ANTET_CHEI)
		antet.update({"format": "1", "cheie": os.urandom(16).hex(), "python": platform.python_version(),
			"ora": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(acum)), "plugin": nume, "cale": "%s/%s" % (fel, nume),
			"semnatura": sem, "cauza": CAUZA_TINE, "exceptie": EXCEPTIE_TINE, "mesaj": unRand(mesaj, MESAJ_MAX),
			"erori_sesiune": "1"})
		stiva = textTineInterfata(fel, nume, cadre, secunde, fire)
		raport = {"antet": antet, "mono": mono, "acum": acum, "stiva": stiva, "jurnal_brut": "",
			"jurnal_cadere": "%s\nPlugin extern: %s\n%s" % (ANTET, nume, stiva), "fara_jurnal_cadere": True}

		def pe_fir(r):
			# On Work thread: source lines and watchdog log queue (only disk reads).
			r["stiva"] = textTineInterfata(fel, nume, cadre, secunde, fire, surse=True)
			r["jurnal_cadere"] = "%s\nPlugin extern: %s\n%s" % (ANTET, nume, r["stiva"])
			if jurnal:
				r["jurnal_brut"] = _coadaJurnal(jurnal)

		def dupa(lucru):
			if lucru.ok is True:
				noteazaRaportat(sem, TRIMIS, raportate)
			elif lucru.in_coada:
				noteazaRaportat(sem, "coada", raportate)

		raport["pe_fir"] = pe_fir
		raport["dupa"] = dupa
		if not porneste:
			return raport
		_jurnal("pluginul extern %s tine interfata de %d s: raportul pe fir" % (nume, int(secunde)))
		lucru = Lucru(raport)
		lucru.start()
		return lucru
	except Exception as e:
		_jurnal("raportul pluginului %s care tine interfata: %r" % (nume, e))
		return None


def trimiteCoadaAcum(intarziere_s=0):
	"""Queue of reports sent now, on a thread (after a restart caused by a plugin holding the interface, so the remaining
	report doesn't wait for the 15-minute timer). Does not raise."""
	try:
		ciclu = _cicluCoada[0]

		def lucru():
			if intarziere_s:
				time.sleep(intarziere_s)
			if _firCoada[0] is not None and _firCoada[0].is_alive():
				return
			_lucruCoada(ciclu)

		fir = threading.Thread(target=lucru, name="hds-plugin-coada-acum")
		fir.daemon = True
		fir.start()
		return True
	except Exception as e:
		_jurnal("coada rapoartelor, acum: %r" % (e,))
		return False


# ------------------------------------------------------------------ report: composition (enigma2 thread, cheap)

def _textExceptie(tip, valoare, stiva):
	try:
		return "".join(traceback.format_exception(tip, valoare, stiva))
	except Exception:
		from Components.HdsPaznic import exceptieRezerva
		return exceptieRezerva(tip, valoare, stiva)


def stivaText(tip, valoare, stiva):
	"""traceback.format_exception in a text, with lines longer than RAND_STIVA_MAX truncated (the beginning and how many
	characters were cut remain); frames, files, lines and the message at the end all remain."""
	randuri = []
	try:
		from Components.HdsContextComponente import dinStiva
		for context in dinStiva(stiva):
			randuri.append("Componenta tema: " + context)
	except Exception:
		# Additional diagnostic cannot replace the initial exception.
		pass
	for rand in _textExceptie(tip, valoare, stiva).split("\n"):
		if len(rand) > RAND_STIVA_MAX:
			rand = "%s ... [%d semne taiate]" % (rand[:RAND_STIVA_MAX], len(rand) - RAND_STIVA_MAX)
		randuri.append(rand)
	return "\n".join(randuri)


def unRand(text, maxim=None):
	"""Value of a header line: no line endings, no = at the beginning."""
	text = " ".join((text or "").replace("\r", " ").replace("\n", " ").split())
	text = text.lstrip("=").strip()
	return text[:maxim] if maxim else text


def masca(text):
	"""User data hidden (like tools/hds-raport.sh.in): web addresses, e-mails, MAC (manufacturer remains), IPv4
	(a.b remains), IPv6."""
	text = _URL.sub("<adresa ascunsa>", text or "")
	text = _EMAIL.sub("<ascuns>", text)
	text = _MAC.sub(lambda m: "%s:%s:%s:xx:xx:xx" % m.groups(), text)
	text = _IP4.sub(lambda m: "%s.%s.x.x" % m.groups(), text)
	return _IP6.sub("<ascuns>", text)


def textJurnalCadere(nume, tip, valoare, stiva, neincarcat=False):
	"""Crash log text (and [jurnal_cadere] section): header, plugin, stack."""
	stare = "Stare plugin: incompatibil (neincarcat)\n" if neincarcat else ""
	return "%s\nPlugin extern: %s\n%s%s" % (ANTET, nume, stare, stivaText(tip, valoare, stiva))


def compuneRaport(fel, nume, cod, sem, tip, valoare, stiva, apel, jurnal, erori, acum, mono, neincarcat=False):
	"""What is known without reading anything from disk; the rest is filled by the thread (completes)."""
	antet = dict((k, "") for k in ANTET_CHEI)
	antet.update({"format": "1", "cheie": os.urandom(16).hex(), "python": platform.python_version(),
		"ora": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(acum)), "plugin": nume, "cale": "%s/%s" % (fel, nume),
		"semnatura": sem, "cauza": cod, "exceptie": getattr(tip, "__name__", str(tip)),
		"mesaj": unRand(masca(_text(valoare)), MESAJ_MAX), "erori_sesiune": str(erori)})
	stiva_text = stivaText(tip, valoare, stiva).rstrip("\n")
	if neincarcat:
		stiva_text = "Stare plugin: incompatibil (neincarcat)\n" + stiva_text
		antet["mesaj"] = unRand("Stare plugin: incompatibil (neincarcat); %s; %s" % (
			motivIncompatibil(valoare), antet["mesaj"]), MESAJ_MAX)
	if apel:
		stiva_text += "\n" + apel
	cadere = textJurnalCadere(nume, tip, valoare, stiva, neincarcat)
	return {"antet": antet, "mono": mono, "acum": acum, "stiva": stiva_text, "jurnal_brut": jurnal or "",
		"jurnal_cadere": cadere}


# ------------------------------------------------------------------ report: what the thread reads

def _citeste(cale, maxim=1024 * 1024):
	try:
		with open(_r(cale), "rb") as f:
			return f.read(maxim).decode("utf-8", "replace")
	except (IOError, OSError):
		return ""


def idAnonim():
	"""sha256 hex of the token made once per installation (FISIER_ID), nothing from the device; the token is made when needed."""
	cale = _r(FISIER_ID)
	jeton = _citeste(FISIER_ID, 256).strip()
	if not re.match(r"\A[0-9a-f]{32}\Z", jeton):
		jeton = os.urandom(16).hex()
		try:
			with open(cale + ".nou", "w") as f:
				f.write(jeton + "\n")
			os.rename(cale + ".nou", cale)
		except (IOError, OSError) as e:
			_jurnal("jetonul raportului nu se poate scrie: %s" % e)
	return hashlib.sha256(jeton.encode("ascii")).hexdigest()


def _valoareInfo(text, cheie):
	m = re.search(r"(?m)^%s=(.*)$" % re.escape(cheie), text)
	return m.group(1).strip().strip("'\"") if m else ""


def model():
	return getModelName(RADACINA)


def buildSiVersiune():
	"""(build, version) from version= line of /etc/image-version: 16 digits = type, x, y, z of one digit + date; 19 digits
	= type of one digit, x, y, z of two (like Components/HdsJurnalVersiuni and tools/hds-raport.sh.in)."""
	build = re.sub(r"[^0-9]", "", _valoareInfo(_citeste(IMAGE_VERSION, 4096), "version"))
	versiune = ""
	if len(build) == 16 and build[0] == "0":
		versiune = "%d.%d.%d" % (int(build[1]), int(build[2]), int(build[3]))
	elif len(build) == 19 and build[0] == "0":
		versiune = "%d.%d.%d" % (int(build[1:3]), int(build[3:5]), int(build[5:7]))
	return build, versiune


def functionare(mono):
	"""Seconds from enigma2 process start until error (starttime from /proc/self/stat; monotonic clock is the
	one from system boot)."""
	try:
		stat = _citeste("/proc/self/stat", 4096)
		campuri = stat[stat.rindex(")") + 2:].split()
		pornit = int(campuri[19]) / float(os.sysconf("SC_CLK_TCK"))
		if 0 <= mono - pornit < 10 * 365 * 86400:
			return str(int(mono - pornit))
	except (ValueError, IndexError, OSError, AttributeError):
		pass
	return str(int(max(0, mono - _PORNIRE_MODUL)))


def statusOpkg():
	"""{package: version} from status; a new installation invalidates version memory."""
	try:
		stampila = _stareFisier(os.stat(_r(OPKG_STATUS)))
	except OSError:
		stampila = None
	with _lacat:
		if "status" in _opkg and _opkg.get("status-stampila") == stampila:
			return _opkg["status"]
	rez = {}
	pachet = None
	for rand in _citeste(OPKG_STATUS, 16 * 1024 * 1024).splitlines():
		if rand.startswith("Package:"):
			pachet = rand[8:].strip()
		elif rand.startswith("Version:") and pachet:
			rez[pachet] = rand[8:].strip()
		elif not rand.strip():
			pachet = None
	with _lacat:
		_opkg["status"] = rez
		_opkg["status-stampila"] = stampila
	return rez


def dosarePachete():
	"""{"<type>/<name>": package} from opkg lists (once per process)."""
	with _lacat:
		if "dosare" in _opkg:
			return _opkg["dosare"]
	rez = {}
	try:
		liste = sorted(n for n in os.listdir(_r(OPKG_INFO)) if n.endswith(".list"))
	except OSError:
		liste = []
	for n in liste:
		text = _citeste(os.path.join(OPKG_INFO, n), 4 * 1024 * 1024)
		if PREFIX_PLUGINURI not in text and PREFIX_TEME not in text:
			continue
		for rand in text.splitlines():
			cale = rand.split("\t", 1)[0].strip()
			if cale.startswith(PREFIX_PLUGINURI):
				parti = cale[len(PREFIX_PLUGINURI):].split("/")
				if len(parti) >= 3 and parti[0] in FELURI and parti[1]:
					rez.setdefault(parti[0] + "/" + parti[1], n[:-5])
			elif cale.startswith(PREFIX_TEME):
				parti = cale[len(PREFIX_TEME):].split("/")
				if len(parti) >= 2 and parti[0]:
					rez.setdefault(FEL_TEME + "/" + parti[0], n[:-5])
	with _lacat:
		_opkg["dosare"] = rez
	return rez


def sursaPachet(pachet):
	"""Name of the opkg source (file in /var/lib/opkg/lists) containing the package, or ""."""
	if not pachet:
		return ""
	cauta = "Package: %s\n" % pachet
	try:
		liste = sorted(os.listdir(_r(OPKG_LISTE)))
	except OSError:
		return ""
	for n in liste:
		text = _citeste(os.path.join(OPKG_LISTE, n), 16 * 1024 * 1024)
		if text.startswith(cauta) or ("\n" + cauta) in text:
			return unRand(n, 60)
	return ""


_VERSIUNE_COD = re.compile(r"(?im)^[ \t]*(?:__version__|version|plugin_version|VERSION)[ \t]*=[ \t]*[\"']([^\"'\n]{1,40})[\"']")
_VERSIUNE_RAND = re.compile(r"(?im)^[ \t#]*version[ \t]*[:=][ \t]*[\"']?([0-9][0-9A-Za-z._+-]{0,39})")


def versiunePlugin(dosar):
	"""Version written by plugin: version.txt / VERSION, __version__ / VERSION in plugin.py, Version line; or ""."""
	for n in ("version.txt", "VERSION", "version", "Version.txt"):
		text = _citeste(os.path.join(dosar, n), 4096).strip()
		if text:
			return unRand(text.splitlines()[0], 40)
	for n in ("plugin.py", "__init__.py"):
		text = _citeste(os.path.join(dosar, n), 256 * 1024)
		m = _VERSIUNE_COD.search(text) or _VERSIUNE_RAND.search(text)
		if m:
			return unRand(m.group(1), 40)
	return ""


def motivOmis(nume, cale_disc, marime, date=None):
	"""Why a file is not included in the package: "possibly secret", "too large", "other type"; None if included."""
	mic = nume.lower()
	# RULE 0 (Eduard, 21.11.2026): no secret filters; files leave as they are (FPR6 round 2).
	if marime > FISIER_MAX:
		return "prea mare"
	ext = os.path.splitext(mic)[1]
	if not ext:
		if marime >= FARA_EXTENSIE_MAX:
			return "prea mare"
	elif ext not in EXTENSII:
		return "alt fel"
	return None


def _valoare(rest):
	"""Value after = or : : string between quotes, otherwise first word (until space , ; } ] #)."""
	rest = rest.lstrip()
	if rest[:1] in ("\"", "'"):
		sfarsit = rest.find(rest[0], 1)
		return rest[1:sfarsit] if sfarsit > 0 else rest[1:]
	return re.split(r"[\s,;}\]#]", rest, 1)[0]


def sha256Fisier(cale_disc):
	h = hashlib.sha256()
	with open(cale_disc, "rb") as f:
		while True:
			b = f.read(65536)
			if not b:
				break
			h.update(b)
	return h.hexdigest()


def _legatura(stare):
	return stat.S_ISLNK(stare.st_mode) or bool(getattr(stare, "st_file_attributes", 0) & 0x400)


def _caleFaraLegaturi(cale):
	"""Check parents too, including junction on Windows."""
	cale = os.path.abspath(cale)
	parti = []
	while True:
		parti.append(cale)
		parinte = os.path.dirname(cale)
		if parinte == cale:
			break
		cale = parinte
	for cale in reversed(parti):
		if _legatura(os.lstat(cale)):
			raise OSError("legatura")
	return os.lstat(parti[0])


def _stareFisier(s):
	return s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns


def _citesteSigur(cale, maxim):
	"""Single limited read, no links; on receiver each parent is opened with NOFOLLOW and dir_fd."""
	initial = _caleFaraLegaturi(cale)
	if not stat.S_ISREG(initial.st_mode) or initial.st_nlink != 1 or initial.st_size > maxim:
		raise OSError("fisier nepermis sau prea mare")
	fd = None
	try:
		if os.open in os.supports_dir_fd:
			parti = os.path.abspath(cale).split(os.sep)
			fd = os.open(os.sep, os.O_RDONLY | os.O_DIRECTORY)
			for parte in parti[1:-1]:
				nou = os.open(parte, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
				os.close(fd)
				fd = nou
			nou = os.open(parti[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
			os.close(fd)
			fd = nou
		else:
			fd = os.open(cale, os.O_RDONLY | getattr(os, "O_BINARY", 0))
		with os.fdopen(fd, "rb") as f:
			fd = None
			inainte = os.fstat(f.fileno())
			# NTFS can keep old times in directory entry until all handles are closed.
			verifica = 3 if os.name == "nt" else 5
			if not stat.S_ISREG(inainte.st_mode) or _stareFisier(initial)[:verifica] != _stareFisier(inainte)[:verifica]:
				raise OSError("fisier schimbat")
			date = f.read(maxim + 1)
			dupa = os.fstat(f.fileno())
		if len(date) > maxim or _stareFisier(inainte) != _stareFisier(dupa) or len(date) != dupa.st_size:
			raise OSError("fisier schimbat la citire")
		if _stareFisier(dupa)[:verifica] != _stareFisier(_caleFaraLegaturi(cale))[:verifica]:
			raise OSError("cale schimbata la citire")
		return date
	finally:
		if fd is not None:
			os.close(fd)


class _Fotografie(list):
	"""Report metadata and archive bytes have the same lifetime."""
	def __init__(self):
		list.__init__(self)
		self.date = {}
		self.identitate = []
		self.completa = True


def _manifestSkin(cale_plugin, dosar):
	"""skin.xml identity only with owner, version, and installed sum. Does not guess by mtime."""
	if not cale_plugin.startswith(FEL_TEME + "/"):
		return None
	pachet = dosarePachete().get(cale_plugin, "")
	versiune = statusOpkg().get(pachet)
	if not re.fullmatch(r"[a-z0-9][a-z0-9+.-]*", pachet) or not versiune:
		return None
	cale = (PREFIX_TEME + cale_plugin[len(FEL_TEME) + 1:] + "/skin.xml").lstrip("/")
	try:
		lista = _citesteSigur(_r(OPKG_INFO + "/" + pachet + ".list"), 4 * 1024 * 1024).decode("utf-8")
		sume = _citesteSigur(_r(OPKG_INFO + "/" + pachet + ".md5sums"), 4 * 1024 * 1024).decode("utf-8")
	except (OSError, UnicodeError):
		return None
	if cale not in [r.split("\t", 1)[0].strip().lstrip("/") for r in lista.splitlines()]:
		return None
	gasite = []
	for rand in sume.splitlines():
		m = re.fullmatch(r"([0-9a-fA-F]{32})\s+\*?(.+)", rand)
		if m and m.group(2).removeprefix("./").lstrip("/") == cale:
			gasite.append(m.group(1).lower())
	if len(gasite) != 1:
		return None
	return gasite[0], "manifest:%s:%s:%s" % (pachet, versiune, gasite[0])


# FPR6 (SRV): package data files (anything except code) that the plugin can rewrite itself on each receiver (settings, lists,
# xml, theme skin.xml). Their identity in the fingerprint comes from the package list (.list: package and version), because
# .md5sums is usually missing on receivers (SF8008: 0 .md5sums files, 619 .list). When .md5sums exists, only it decides
# if the file was rewritten locally (content does not leave in archive); without it, content leaves as before. Changed code remains visible (fingerprint and archive),
# and scripts without extension (bin/tool).
COD_PLUGIN = frozenset((".py", ".pyc", ".pyo", ".so", ".sh", ".js", ".pl", ".lua", ""))


def _manifestPachet(cale_plugin):
	"""(package, version, {path from root put by package}, {path: md5}) for the plugin or theme from cale_plugin, from .list
	(mandatory) and .md5sums (when it exists: only unique sums of files from .list), or None without owner, version
	or .list."""
	pachet = dosarePachete().get(cale_plugin, "")
	versiune = statusOpkg().get(pachet)
	if not re.fullmatch(r"[a-z0-9][a-z0-9+.-]*", pachet) or not versiune:
		return None
	try:
		lista = _citesteSigur(_r(OPKG_INFO + "/" + pachet + ".list"), 4 * 1024 * 1024).decode("utf-8")
	except (OSError, UnicodeError):
		return None
	try:
		sume = _citesteSigur(_r(OPKG_INFO + "/" + pachet + ".md5sums"), 4 * 1024 * 1024).decode("utf-8")
	except (OSError, UnicodeError):
		sume = ""
	puse = set(r.split("\t", 1)[0].strip().lstrip("/") for r in lista.splitlines())
	rez = {}
	dubluri = set()
	for rand in sume.splitlines():
		m = re.fullmatch(r"([0-9a-fA-F]{32})\s+\*?(.+)", rand)
		if not m:
			continue
		cale = m.group(2).removeprefix("./").lstrip("/")
		if cale in rez:
			dubluri.add(cale)
		rez[cale] = m.group(1).lower()
	return pachet, versiune, puse, dict((c, v) for c, v in rez.items() if c in puse and c not in dubluri)


def _componenteFotografiei(cale_plugin, manifest, rez):
	"""Code owned by the theme package, kept as data for diagnostic, without import."""
	if not cale_plugin.startswith(FEL_TEME + "/") or manifest is None or not rez.completa:
		return
	proprietari = componenteTeme()
	nume_tema = cale_plugin.split("/", 1)[1]
	existente = set(r[0] for r in rez)
	octeti = sum(len(date) for date in rez.date.values())
	numar = 0
	for cale in sorted(manifest[2]):
		prefix = PREFIX_COMPONENTE.lstrip("/")
		if not cale.startswith(prefix):
			continue
		rest = cale[len(prefix):]
		m = re.fullmatch(r"(Converter|Renderer|Sources)/([A-Za-z_][A-Za-z_0-9]*)\.(py|pyc|pyo|so)", rest)
		if m is None or m.group(2) == "__init__":
			continue
		cheie = m.group(1) + "/" + m.group(2)
		if proprietari.get(cheie) != (FEL_TEME, nume_tema):
			continue
		rel = cale_plugin + "/_hds_componente/" + rest
		if rel in existente:
			continue
		if numar >= 64 or len(rez) >= FISIERE_MAX:
			if len(rez) < FISIERE_MAX:
				limita = (cale_plugin + "/_hds_componente/<limita>", 0, "omis: limita componentelor", "")
				rez.append(limita)
				rez.identitate.append(limita[:3])
			break
		numar += 1
		disc = _r("/" + cale)
		try:
			s = _caleFaraLegaturi(disc)
			if not stat.S_ISREG(s.st_mode) or s.st_nlink != 1:
				continue
			date = None
			motiv = motivOmis(rest, disc, s.st_size, b"")
			if not motiv and s.st_size > PACHET_MAX - octeti:
				motiv = "buget componente al temei"
			if not motiv:
				date = _citesteSigur(disc, min(FISIER_MAX, PACHET_MAX - octeti))
				motiv = motivOmis(rest, disc, len(date), date)
			semn = "omis: " + motiv if motiv else hashlib.sha256(date).hexdigest()
			marime = s.st_size
			if not motiv:
				rez.date[rel] = date
				octeti += len(date)
		except OSError:
			marime, semn = 0, "omis: componenta necitita"
		rez.append((rel, marime, semn, disc))
		rez.identitate.append((rel, marime, semn))


def fisierePlugin(cale_plugin):
	"""Limited snapshot: list compatible with report, kept bytes, separate identity for local skin."""
	rez = _Fotografie()
	parti = cale_plugin.split("/")
	if len(parti) != 2 or parti[0] not in FELURI + (FEL_TEME,) or not parti[1] or parti[1] in (".", ".."):
		return rez
	if any(c in cale_plugin for c in ("\\", "\0", "\n", "\r", "\t")):
		return rez
	baza = _r(PREFIX_TEME if parti[0] == FEL_TEME else PREFIX_PLUGINURI)
	dosar = os.path.join(baza, parti[1] if parti[0] == FEL_TEME else cale_plugin)
	try:
		if not stat.S_ISDIR(_caleFaraLegaturi(dosar).st_mode):
			return rez
	except OSError:
		return rez
	manifest = _manifestSkin(cale_plugin, dosar)
	sume_pachet = _manifestPachet(cale_plugin)
	# Path from receiver root of the folder (as in .md5sums).
	radacina_pachet = (PREFIX_TEME + parti[1] if parti[0] == FEL_TEME else PREFIX_PLUGINURI + cale_plugin).strip("/")
	de_vazut = [(dosar, 0)]
	intrari = octeti = octeti_vizuali = 0
	while de_vazut and rez.completa:
		radacina, adancime = de_vazut.pop()
		try:
			_caleFaraLegaturi(radacina)
			with os.scandir(radacina) as it:
				copii = []
				for e in it:
					intrari += 1
					if intrari > INTRARI_MAX:
						rez.completa = False
						break
					copii.append(e.name)
			for n in sorted(copii):
				if n == "__pycache__" or any(c in n for c in ("\n", "\r", "\t", "\\")):
					continue
				disc = os.path.join(radacina, n)
				try:
					s = _caleFaraLegaturi(disc)
					if stat.S_ISDIR(s.st_mode):
						if adancime >= 32:
							rez.completa = False
						else:
							de_vazut.append((disc, adancime + 1))
						continue
					if not stat.S_ISREG(s.st_mode) or s.st_nlink != 1:
						continue
					if len(rez) >= FISIERE_MAX:
						rez.completa = False
						break
					rel = cale_plugin + "/" + os.path.relpath(disc, dosar).replace("\\", "/")
					marime, date = s.st_size, None
					# Name and size filter does not need content.
					motiv = motivOmis(n, disc, marime, b"")
					vizual = parti[0] == FEL_TEME and os.path.splitext(n.lower())[1] in EXTENSII_VIZUALE_TEMA
					if not motiv and vizual and marime > PACHET_MAX // 3 - octeti_vizuali:
						motiv = "buget vizual al temei; pastrate XML si codul"
					if not motiv:
						if marime > PACHET_MAX - octeti:
							rez.completa = False
							break
						date = _citesteSigur(disc, min(FISIER_MAX, PACHET_MAX - octeti))
						octeti += len(date)
						if vizual:
							octeti_vizuali += len(date)
						motiv = motivOmis(n, disc, marime, date)
					sha = hashlib.sha256(date).hexdigest() if date is not None else ""
					semn = "omis: " + motiv if motiv else sha
					identitate = (rel, marime, sha or semn)
					if manifest and disc == os.path.join(dosar, "skin.xml"):
						identitate = (rel, 0, manifest[1])
						if date is not None and hashlib.md5(date).hexdigest() != manifest[0]:
							# Report keeps proof of change, archive does not take local text.
							semn = "omis: rescris local sha256 " + sha
					elif sume_pachet is not None and os.path.splitext(n.lower())[1] not in COD_PLUGIN and (radacina_pachet + "/"
							+ os.path.relpath(disc, dosar).replace("\\", "/")) in sume_pachet[2]:
						# FPR6: same package version gives same fingerprint on any receiver (identity from .list).
						identitate = (rel, 0, "manifest:%s:%s" % (sume_pachet[0], sume_pachet[1]))
						instalat = sume_pachet[3].get(radacina_pachet + "/" + os.path.relpath(disc, dosar).replace("\\", "/"))
						if instalat is not None and date is not None and hashlib.md5(date).hexdigest() != instalat:
							semn = "omis: rescris local sha256 " + sha
						elif instalat is None and parti[0] == FEL_TEME and disc == os.path.join(dosar, "skin.xml") and date is not None:
							# Theme skin.xml, no sum to compare: content does not leave (as in PXR1).
							semn = "omis: sursa neverificata sha256 " + sha
					elif parti[0] == FEL_TEME and disc == os.path.join(dosar, "skin.xml") and date is not None:
						# Without verifiable original, hash remains distinct, content does not leave.
						semn = "omis: sursa neverificata sha256 " + sha
					if not semn.startswith("omis:"):
						rez.date[rel] = date
					rez.append((rel, marime, semn, disc))
					rez.identitate.append(identitate)
				except OSError:
					rel = cale_plugin + "/" + os.path.relpath(disc, dosar).replace("\\", "/")
					# Do not follow a link and do not read its target.
					if os.path.islink(disc):
						continue
					rez.append((rel, 0, "omis: necitit", disc))
					rez.identitate.append((rel, 0, "omis: necitit"))
		except OSError:
			rez.completa = False
	_componenteFotografiei(cale_plugin, sume_pachet, rez)
	if not rez.completa:
		rez.append((cale_plugin + "/<limita>", 0, "omis: limita fotografiei", ""))
		rez.identitate.append(rez[-1][:3])
	rez.sort(key=lambda x: x[0])
	rez.identitate.sort()
	return rez


# HdsDeschidereAmanata uses it for the log; report attachments no longer go through it (RULE 0, FPR6)
def _faraSecrete(text):
	"""Lines with a password, token, or key with value replaced, then user data mask."""
	randuri = []
	for rand in text.splitlines():
		m = _SECRET_RAND.search(rand)
		randuri.append("<rand ascuns: posibil secret>" if m and _valoare(m.group(1)) else rand)
	return masca("\n".join(randuri))


def fisiereInsotitoare(cale_plugin):
	"""[(path on receiver, size, text)] for ATTACHMENTS[cale_plugin]: startup script (INSOTITOR_MAX), log
	at the end (JURNAL_INSOTITOR_MAX), without secrets and with user data hidden; no links, no binaries."""
	import glob
	rez = []
	for tipar in INSOTITOARE.get(cale_plugin, ()):
		cai = sorted(glob.glob(_r(tipar))) if "*" in tipar else [_r(tipar)]
		for disc in cai:
			if len(rez) >= INSOTITOARE_MAX:
				return rez
			try:
				if os.path.islink(disc) or not os.path.isfile(disc):
					continue
				marime = os.path.getsize(disc)
				with open(disc, "rb") as f:
					if disc.endswith(".log") and marime > JURNAL_INSOTITOR_MAX:
						f.seek(marime - JURNAL_INSOTITOR_MAX)
						date = f.read(JURNAL_INSOTITOR_MAX)
						date = date[date.find(b"\n") + 1:]
					else:
						date = f.read(INSOTITOR_MAX)
			except (IOError, OSError):
				continue
			if b"\0" in date[:8192]:
				continue
			cale = disc[len(RADACINA):] if RADACINA and disc.startswith(RADACINA) else disc
			rez.append((cale.replace("\\", "/"), marime, date.decode("utf-8", "replace")))
	return rez


def textInsotitoare(insotitoare):
	"""Text of [companions] section: "== <path> (<size> bytes)" and content, for each file."""
	return "\n\n".join("== %s (%d octeti)\n%s" % (cale, marime, text.rstrip("\n")) for cale, marime, text in insotitoare)


def amprenta(fisiere):
	"""sha256 of sorted identity: real source, with installed identity for skin.xml from manifest."""
	identitate = getattr(fisiere, "identitate", fisiere)
	return hashlib.sha256("".join("%s %d %s\n" % f[:3] for f in identitate).encode("utf-8", "replace")).hexdigest()


def pluginuriExterne(fara, pachete, versiuni):
	"""Other installed external plugins: "path<TAB>package<TAB>version" (trailing spaces removed)."""
	rez = []
	for fel in FELURI:
		try:
			nume = sorted(os.listdir(_r(PREFIX_PLUGINURI + fel)))
		except OSError:
			continue
		for n in nume:
			cheie = "%s/%s" % (fel, n)
			if cheie == fara or cheie in PLUGINURI_IMAGINE or n == "__pycache__":
				continue
			if not os.path.isdir(_r(PREFIX_PLUGINURI + cheie)):
				continue
			pachet = pachete.get(cheie, "")
			rez.append(("%s\t%s\t%s" % (cheie, pachet, versiuni.get(pachet, "") if pachet else "")).rstrip("\t"))
	return rez


def surseOpkg():
	"""Sources from /etc/opkg/*.conf: "name address", without user and password in address."""
	rez = []
	try:
		nume = sorted(n for n in os.listdir(_r(OPKG_CONF)) if n.endswith(".conf"))
	except OSError:
		nume = []
	for n in nume:
		for rand in _citeste(os.path.join(OPKG_CONF, n), 64 * 1024).splitlines():
			m = re.match(r"\s*src(?:/gz)?\s+(\S+)\s+(\S+)", rand)
			if m:
				linie = "%s %s" % (m.group(1), _PAROLA_IN_ADRESA.sub(r"\1", m.group(2)))
				if linie not in rez:
					rez.append(linie)
	return rez


def jurnalCurat(brut):
	"""Last JURNAL_RANDURI lines of the log, without lines with passwords, keys and conditional access
	(beta tester log rules), with user data hidden."""
	randuri = (brut or "").replace("\r", "").split("\n")
	if len(brut or "") >= 16000 and len(randuri) > 1:
		randuri = randuri[1:]             # full ring: first line is cut
	try:
		from Components import HdsBetaTester as B
		pastrat = [r for r in randuri if not (B.esteDeAcces(r) or B._SECRET.search(r))]
	except Exception:
		pastrat = [r for r in randuri if not re.search(r"(?i)pass|parol|token|secret|key|cheie|psk", r)]
	pastrat = [masca(r)[:1000] for r in pastrat if r.strip()]
	return pastrat[-JURNAL_RANDURI:]


def completeaza(raport):
	"""On thread: everything read from disk (header, [files], [pluginuri_externe], [surse_opkg], [log])."""
	a = raport["antet"]
	a["receptor_anonim"] = idAnonim()
	a["model"] = model()
	a["build"], a["imagine"] = buildSiVersiune()
	versiuni = statusOpkg()
	a["enigma2"] = unRand(versiuni.get("enigma2-hdsatelit") or versiuni.get("enigma2", ""), 80)
	a["functionare_s"] = functionare(raport["mono"])
	pachete = dosarePachete()
	a["pachet"] = pachete.get(a["cale"], "")
	a["pachet_versiune"] = unRand(versiuni.get(a["pachet"], ""), 80) if a["pachet"] else ""
	a["pachet_sursa"] = sursaPachet(a["pachet"])
	a["plugin_versiune"] = versiunePlugin(PREFIX_PLUGINURI + a["cale"])
	fisiere = fisierePlugin(a["cale"])
	a["amprenta_fisiere"] = amprenta(fisiere)
	raport["fisiere"] = fisiere
	raport["sectiuni"] = {
		"stiva": masca(raport["stiva"]),
		"jurnal": "\n".join(jurnalCurat(raport["jurnal_brut"])),
		"fisiere": "\n".join("%s\t%d\t%s" % f[:3] for f in fisiere),
		"pluginuri_externe": "\n".join(pluginuriExterne(a["cale"], pachete, versiuni)),
		"surse_opkg": "\n".join(surseOpkg()),
		"jurnal_cadere": masca(raport["jurnal_cadere"]).rstrip("\n"),
	}
	insotitoare = fisiereInsotitoare(a["cale"])
	if insotitoare:
		raport["sectiuni"]["insotitoare"] = textInsotitoare(insotitoare)
	return raport


def textRaport(antet, sectiuni):
	"""Header (ANTET_CHEI), an empty line, then [section] with its content, separated by an empty line."""
	randuri = ["%s=%s" % (k, unRand(antet.get(k, ""))) for k in ANTET_CHEI]
	corp = "\n\n".join("[%s]\n%s" % (s, sectiuni.get(s, "").strip("\n")) if sectiuni.get(s, "").strip("\n")
		else "[%s]" % s for s in SECTIUNI)
	for s in SECTIUNI_OPTIONALE:
		if sectiuni.get(s, "").strip("\n"):
			corp += "\n\n[%s]\n%s" % (s, sectiuni[s].strip("\n"))
	return "\n".join(randuri) + "\n\n" + corp + "\n"


def construieste(raport):
	"""Report text, at most CORP_MAX bytes: [log] is cut first (old lines), then [files]."""
	sectiuni = dict(raport["sectiuni"])
	text = textRaport(raport["antet"], sectiuni)
	for s in ("insotitoare", "jurnal", "fisiere", "pluginuri_externe", "stiva"):
		while len(text.encode("utf-8")) > CORP_MAX and sectiuni.get(s):
			randuri = sectiuni[s].split("\n")
			sectiuni[s] = "\n".join(randuri[len(randuri) // 2 + 1:]) if len(randuri) > 1 else ""
			text = textRaport(raport["antet"], sectiuni)
	date = text.encode("utf-8")
	if len(date) > CORP_MAX:
		text = date[:CORP_MAX].decode("utf-8", "ignore")
	return text


def pachetFisiere(fisiere):
	"""tar.gz with files that go in (paths relative to Plugins/), or None over PACHET_MAX."""
	alese = [f for f in fisiere if not f[2].startswith("omis:")]
	if not isinstance(fisiere, _Fotografie) or not fisiere.completa or sum(f[1] for f in alese) > PACHET_MAX:
		return None
	b = io.BytesIO()
	with tarfile.open(fileobj=b, mode="w:gz") as tar:
		for rel, marime, semn, _disc in alese:
			date = fisiere.date.get(rel)
			if date is None or len(date) != marime or hashlib.sha256(date).hexdigest() != semn:
				return None
			info = tarfile.TarInfo(rel)
			info.size = marime
			info.mode = 0o644
			tar.addfile(info, io.BytesIO(date))
	date = b.getvalue()
	return date if len(date) <= PACHET_MAX else None


# ------------------------------------------------------------------ sending (on thread)

def _posteazaHttp(url, date, antete, timp=TIMP_CERERE_S):
	"""POST with beta tester report client (urllib, verified certificate). (HTTP code, response); code 0 = no
	connection."""
	from urllib.request import Request, urlopen
	from urllib.error import HTTPError
	h = {"User-Agent": "hdsatelit-receptor/1", "Accept": "application/json"}
	h.update(antete)
	try:
		r = urlopen(Request(url, data=date, method="POST", headers=h), timeout=timp)
		try:
			return r.getcode(), r.read(65536)
		finally:
			r.close()
	except HTTPError as e:
		try:
			corp = e.read(65536)
		except Exception:
			corp = b""
		return e.code, corp
	except Exception as e:
		_jurnal("trimiterea la %s: %s" % (url.rsplit("/", 1)[-1], e))
		return 0, b""


_posteaza = [_posteazaHttp]


def _json(octeti):
	try:
		o = json.loads(octeti.decode("utf-8"))
		return o if isinstance(o, dict) else {}
	except (ValueError, UnicodeDecodeError, AttributeError):
		return {}


TRIMIS, LASAT, MAI_TARZIU = "trimis", "lasat", "mai-tarziu"


def hotarare(cod, raspuns):
	"""SENT (2xx with ok), MAI_TARZIU (no connection, 5xx, 404, 408, 429: remains in queue), LEFT (other 4xx)."""
	if 200 <= cod < 300:
		return TRIMIS if raspuns.get("ok") is True else LASAT
	if cod == 0 or cod >= 500 or cod in (404, 408, 429):
		return MAI_TARZIU
	return LASAT


def trimiteText(text):
	"""(decision, response) for a report text."""
	cod, octeti = _posteaza[0](SERVER + RUTA_RAPORT, gzip.compress(text.encode("utf-8")),
		{"Content-Type": "text/plain; charset=utf-8", "Content-Encoding": "gzip"})
	raspuns = _json(octeti)
	return hotarare(cod, raspuns), raspuns


def trimiteFisiere(cod_raport, cheie, fisiere, activ=None):
	activ = activ or (lambda: True)
	if not activ():
		return False
	date = pachetFisiere(fisiere)
	if not activ():
		return False
	if date is None:
		_jurnal("pachetul de fisiere trece de %d MB: se trimite numai raportul" % (PACHET_MAX // 1048576))
		return False
	cod, _octeti = _posteaza[0](SERVER + RUTA_FISIERE, date, {"Content-Type": "application/gzip",
		"X-HDS-Cod": str(cod_raport), "X-HDS-Cheie": cheie})
	return 200 <= cod < 300


def _valoareAntet(text, cheie):
	cap = text.split("\n\n", 1)[0]
	return _valoareInfo(cap, cheie)


def dupaRaspuns(text, ce, raspuns, fisiere=None, activ=None):
	"""Same snapshot as report; on retry, check list as well, not just version identity."""
	activ = activ or (lambda: True)
	if activ() and ce == TRIMIS and raspuns.get("vreau_fisierele") is True:
		cale = _valoareAntet(text, "cale")
		if fisiere is None:
			fisiere = fisierePlugin(cale)
			lista = "\n".join("%s\t%d\t%s" % f[:3] for f in fisiere)
			veche = text.split("\n[fisiere]\n", 1)
			if len(veche) != 2 or veche[1].split("\n\n[", 1)[0].rstrip("\n") != lista:
				return
		if amprenta(fisiere) == _valoareAntet(text, "amprenta_fisiere"):
			trimiteFisiere(raspuns.get("cod", ""), _valoareAntet(text, "cheie"), fisiere, activ)


class Lucru(object):
	"""Report thread: crash log, completion, sending, package, queue. .gata, .ok (True = server responded
	ok), .in_coada."""

	def __init__(self, raport):
		self.raport = raport
		self.gata = False
		self.ok = None
		self.in_coada = False
		self.cale_jurnal = None
		self.text = ""
		self.ciclu = _cicluCoada[0]
		tinta = self.run
		def lucreaza():
			try:
				os.setpriority(os.PRIO_PROCESS, threading.get_native_id(), 10)
			except (AttributeError, OSError):
				pass
			tinta()
		self.fir = FirFundal(target=lucreaza, name="hds-plugin-extern")

	def start(self):
		global _porniriRapoarte
		try:
			self.fir.start()
		except RuntimeError as e:
			if str(e) != "can't start new thread" or threading.current_thread() is not threading.main_thread():
				raise
			# Only the UI can arm the retry timer. Keep normal starts immediate.
			try:
				if _porniriRapoarte is None:
					from Tools.HdsFirFundal import CoadaPornire
					_porniriRapoarte = CoadaPornire(ERORI_PE_MINUT, 1, .1, ASTEPTARE_RASPUNS_S)
				self.fir.start(amanator=_porniriRapoarte, la_esec=self._refuz)
			except Exception as eroare:
				self._refuz(self.fir, eroare)

	def _refuz(self, fir, eroare):
		self.ok = False
		self.gata = True
		antet = self.raport.get("antet", {})
		st = _pluginuri.get(antet.get("plugin"))
		if st is not None:
			st["semnaturi"].discard(antet.get("semnatura"))
		_jurnal("raport nepornit: %s" % type(eroare).__name__)

	def run(self):
		try:
			if not self.activ():
				return
			nume = self.raport["antet"]["plugin"]
			# PZI0612A: report of the plugin holding the interface finishes stack (source lines) and log on thread,
			# without crash log (not a crash).
			pe_fir = self.raport.pop("pe_fir", None)
			if pe_fir is not None:
				pe_fir(self.raport)
			if not self.raport.get("fara_jurnal_cadere"):
				self.cale_jurnal = scrieJurnalText(self.raport["jurnal_cadere"], self.raport["acum"])
				_jurnal("jurnalul de cadere al pluginului %s: %s" % (nume, self.cale_jurnal or "nescris"))
			completeaza(self.raport)
			self.text = construieste(self.raport)
			if not self.activ():
				return
			ce, raspuns = trimiteText(self.text)
			if not self.activ():
				return
			_jurnal("raportul pluginului %s: %s%s" % (nume, ce, (", codul " + str(raspuns.get("cod"))) if ce == TRIMIS else ""))
			if ce == TRIMIS:
				self.ok = True
				dupaRaspuns(self.text, ce, raspuns, self.raport["fisiere"], self.activ)
			else:
				self.ok = False
				if ce == MAI_TARZIU:
					self.in_coada = puneInCoada(self.text, self.raport["antet"]["cheie"], self.raport["acum"])
		except Exception as e:
			_jurnal("raportul: %r" % (e,))
			self.ok = False
		finally:
			# Do not keep bytes of an already sent archive until interface closes.
			self.raport.pop("fisiere", None)
			self.gata = True
			dupa = self.raport.pop("dupa", None)
			if dupa is not None:
				try:
					dupa(self)
				except Exception as e:
					_jurnal("dupa raport: %r" % (e,))

	def activ(self):
		return not _coadaOprita[0] and self.ciclu == _cicluCoada[0]


# ------------------------------------------------------------------ crash log (on thread)

def scrieJurnalText(text, acum=None, dosare=None):
	"""enigma2_crash_<time>.log (like bsod.cpp and mytest.py), in the first writable folder. Path, or None."""
	acum = time.time() if acum is None else acum
	for dosar in (dosare or (_r(DOSAR_JURNALE), _r(DOSAR_REZERVA))):
		try:
			if not os.path.isdir(dosar):
				os.makedirs(dosar)
			ora = int(acum)
			for _i in range(10):
				cale = os.path.join(dosar, "enigma2_crash_%d.log" % ora)
				try:
					# "x": do not overwrite another crash log from the same second.
					with open(cale, "x", encoding="utf-8", errors="backslashreplace") as f:
						f.write(text)
					return cale
				except FileExistsError:
					ora += 1
		except (IOError, OSError) as e:
			_jurnal("jurnalul nu se poate scrie in %s: %s" % (dosar, e))
	return None


# ------------------------------------------------------------------ queue (on thread)

_NUME_COADA = re.compile(r"\A(\d{10,})-([0-9a-f]{32})-(\d+)\.txt\.gz\Z")
_lacatCoada = threading.RLock()
_cicluCoada = [0]
_versiuneCoada = [0]
_coadaOprita = [False]


def coada():
	"""[(name, time, key, attempts)] from DOSAR_COADA, oldest first."""
	try:
		_caleFaraLegaturi(_r(DOSAR_COADA))
		nume = os.listdir(_r(DOSAR_COADA))
	except OSError:
		return []
	rez = []
	for n in nume:
		m = _NUME_COADA.match(n)
		if m:
			rez.append((n, int(m.group(1)), m.group(2), int(m.group(3))))
	rez.sort(key=lambda x: (x[1], x[0]))
	return rez


def puneInCoada(text, cheie, acum=None):
	"""Unsent report in queue; oldest ones exit after COADA_MAX reports or COADA_OCTETI. True if it remained."""
	dosar = _r(DOSAR_COADA)
	nume = "%d-%s-0.txt.gz" % (int(time.time() if acum is None else acum), cheie)
	if not re.fullmatch(r"[0-9a-f]{32}", cheie):
		return False
	nou = None
	with _lacatCoada:
		try:
			os.makedirs(dosar, exist_ok=True)
			_caleFaraLegaturi(dosar)
			fd, nou = tempfile.mkstemp(prefix=".hds-", suffix=".nou", dir=dosar)
			with os.fdopen(fd, "wb") as f:
				f.write(gzip.compress(text.encode("utf-8")))
			os.replace(nou, os.path.join(dosar, nume))
			with _lacat:
				_versiuneCoada[0] += 1
				_coadaGoala[0] = False
		except (IOError, OSError) as e:
			_jurnal("coada rapoartelor: %s" % e)
			return False
		finally:
			if nou is not None:
				try:
					os.remove(nou)
				except OSError:
					pass
		stricteCoada()
		return os.path.exists(os.path.join(dosar, nume))


def stricteCoada():
	with _lacatCoada:
		_stricteCoada()


def _stricteCoada():
	toate = coada()
	marimi = {}
	for n, _o, _c, _i in toate:
		try:
			marimi[n] = os.path.getsize(os.path.join(_r(DOSAR_COADA), n))
		except OSError:
			marimi[n] = 0
	while toate and (len(toate) > COADA_MAX or sum(marimi[x[0]] for x in toate) > COADA_OCTETI):
		_sterge(toate.pop(0)[0])


def _sterge(nume):
	try:
		if not _NUME_COADA.fullmatch(nume):
			return
		_caleFaraLegaturi(_r(DOSAR_COADA))
		os.remove(os.path.join(_r(DOSAR_COADA), nume))
	except OSError:
		pass


def trimiteCoada(activ=None):
	"""A pass through the queue: sent or refused -> deleted; otherwise one extra attempt (after COADA_INCERCARI, deleted).
	(sent, remaining)."""
	trimise = 0
	activ = activ or (lambda: True)
	for n, ora, cheie, incercari in coada():
		if not activ():
			break
		cale = os.path.join(_r(DOSAR_COADA), n)
		try:
			stare = _stareFisier(os.lstat(cale))
			date = _citesteSigur(cale, COADA_OCTETI)
			with gzip.GzipFile(fileobj=io.BytesIO(date)) as f:
				brut = f.read(CORP_MAX + 1)
			if len(brut) > CORP_MAX:
				raise ValueError("raport prea mare")
			text = brut.decode("utf-8", "replace")
		except (IOError, OSError, EOFError, ValueError):
			if activ():
				_sterge(n)
			continue
		if not activ():
			break
		ce, raspuns = trimiteText(text)
		if not activ():
			break
		with _lacatCoada:
			try:
				# A report replaced while HTTP was waiting remains for the next pass.
				if _stareFisier(os.lstat(cale)) != stare:
					continue
				if ce == MAI_TARZIU and incercari + 1 < COADA_INCERCARI:
					os.replace(cale, os.path.join(_r(DOSAR_COADA), "%d-%s-%d.txt.gz" % (ora, cheie, incercari + 1)))
					continue
				_sterge(n)
			except OSError:
				continue
		if ce == TRIMIS:
			trimise += 1
			dupaRaspuns(text, ce, raspuns, activ=activ)
	return trimise, len(coada())


# FRZ 0.7.7 (tester package 2445, Vu+ Uno 4K SE 0.7.6: interface thread 5.1 s in os.listdir <- queue <- start, 20 s after
# boot, when internal memory is occupied by booting everything): queue folder is no longer read on interface thread. start sets
# timer without reading anything; at each tick the queue thread sends what it finds and says how many remain, and timer stops at
# the tick after an empty queue.
_coadaGoala = [False]


def _lucruCoada(ciclu=None):
	ciclu = _cicluCoada[0] if ciclu is None else ciclu
	def activ():
		return not _coadaOprita[0] and ciclu == _cicluCoada[0]
	with _lacat:
		versiune = _versiuneCoada[0]
	try:
		trimise, ramase = trimiteCoada(activ)
		with _lacat:
			if activ() and versiune == _versiuneCoada[0]:
				_coadaGoala[0] = ramase == 0
		_jurnal("coada rapoartelor: %d trimise, %d raman" % (trimise, ramase))
	except Exception as e:
		_jurnal("coada rapoartelor: %r" % (e,))


def porneste():
	"""From mytest.py, at interface startup: COADA_PAS_MS clock, without reading the queue folder here (its thread reads it
	at the first tick and stops the clock if empty). Does not throw."""
	try:
		_coadaOprita[0] = False
		_pornesteCeasCoada()
	except Exception as e:
		_jurnal("pornirea cozii: %r" % (e,))


def _opresteFirele():
	"""At interpreter exit, do not touch interface objects anymore."""
	_coadaOprita[0] = True
	_cicluCoada[0] += 1


def opreste():
	"""On interface thread: invalidate work and old messages, without join or disk reads."""
	global _porniriRapoarte
	_opresteFirele()
	_actiuneEsuata[0] = None
	if _porniriRapoarte is not None:
		_porniriRapoarte.opreste()
		_porniriRapoarte = None
	for loc in (_ceasCoada, _ceas):
		if loc[0] is not None:
			loc[0].stop()
			loc[0] = None
	_asteptari[:] = []
	_deInchis[0] = False
	_iesireAJPan[0] = None


atexit.register(_opresteFirele)


def _pornesteCeasCoada():
	if _coadaOprita[0]:
		return
	_coadaGoala[0] = False      # A new report in queue: timer no longer stops after seeing it empty.
	if _ceasCoada[0] is None:
		from enigma import eTimer
		t = eTimer()
		t.callback.append(_ticCoada)
		_ceasCoada[0] = t
		t.start(COADA_PAS_MS, False)


def _ticCoada():
	if _coadaOprita[0] or _ceasCoada[0] is None:
		return
	if _firCoada[0] is not None and _firCoada[0].is_alive():
		return
	if _coadaGoala[0]:
		# Thread found queue empty at the previous tick (FRZ 0.7.7: no os.listdir on interface thread).
		_ceasCoada[0].stop()
		_ceasCoada[0] = None
		return
	from Tools.HdsFirFundal import FirFundal
	def lucreaza(ciclu=_cicluCoada[0]):
		try:
			os.setpriority(os.PRIO_PROCESS, threading.get_native_id(), 10)
		except (AttributeError, OSError):
			pass
		_lucruCoada(ciclu)
	fir = FirFundal(target=lucreaza, name="hds-plugin-coada")
	_firCoada[0] = fir
	try:
		fir.start()
	except RuntimeError as e:
		_firCoada[0] = None
		if str(e) != "can't start new thread":
			raise
		# The repeating timer will retry. Leave the on-disk queue untouched.
		_jurnal("coada rapoartelor asteapta un fir disponibil")
		return


# ------------------------------------------------------------------ message and screen left halfway (enigma2 thread)

def textCauza(cod):
	return {
		"octeti-text": _("Pluginul a fost scris pentru alt fel de imagine și nu înțelege încă un răspuns al receptorului."),
		# MI9 (TODO NB2 15.11 11:27): image translates Python 2 plugins itself (on import and from source, when reading
		# list); python2 cause at runtime means a part that translation didn't catch.
		"python2": _("Pluginul are o parte scrisă pentru imaginile vechi (Python 2), pe care imaginea nu a putut-o traduce singură."),
		# TRD6: translation of the entire plugin started after error; message after comes from anuntaTraducere.
		"python2-traducere": _("Pluginul are o parte scrisă pentru imaginile vechi (Python 2). Imaginea îl traduce acum și îți spune când îl poți deschide din nou."),
		"modul-lipsa": _("Pluginului îi lipsește o componentă de care are nevoie."),
		"tema": _("Pluginul cere un ecran pe care tema de acum nu îl are."),
		"internet": _("Pluginul nu a putut lua date de pe internet."),
		"fisier": _("Pluginul nu a găsit un fișier sau nu a putut scrie pe disc."),
		"alt-python": _("Pluginul are o parte făcută pentru altă versiune de Python și nu poate rula pe această imagine."),
	}.get(cod) or _("Pluginul a avut o eroare internă.")


def textMesaj(nume, cod, primit):
	"""Title, cause, "The receiver continues." and team phrase (received: server responded ok)."""
	echipa = _("Echipa HD Satelit a primit datele erorii și va încerca să o rezolve.") if primit else \
		_("Datele erorii ajung la echipa HD Satelit imediat ce receptorul are internet.")
	text = "%s\n%s %s %s" % (_("Pluginul extern %s a avut o eroare.") % nume, textCauza(cod),
		_("Receptorul merge mai departe."), echipa)
	vpn = sugestie(nume)
	return "%s\n%s" % (text, vpn) if vpn else text


# 0.8.1 (TODO 17.11 16:04, AS62, GigaBlue UHD Trio 4K): user had installed external plugin Wireguard (made for different
# Python, doesn't start) to have VPN, even though image has its own VPN. A third-party plugin with "vpn", "wireguard", or "openvpn"
# in name that doesn't work receives in reason (list of plugins that cannot be opened, on TV and web) and in error message
# the path to image's VPN; only when image actually has it (SystemInfo["HdsVpn"]: openvpn or wg programs).
_PLUGIN_VPN = re.compile(r"(?i)vpn|wireguard|openvpn|wg-quick")


def sugestieVpn(nume, cale=""):
	"""Line pointing to the image VPN for an incompatible third-party VPN plugin; "" when it doesn't match
	(different plugin type, image plugin, image without VPN programs). Do not discard."""
	try:
		if not _PLUGIN_VPN.search("%s %s" % (nume or "", cale or "")):
			return ""
		if (nume or "") in set(c.split("/")[-1] for c in PLUGINURI_IMAGINE):
			return ""
		from Components.SystemInfo import SystemInfo
		if not SystemInfo.get("HdsVpn"):
			return ""
		return _("VPN-ul imaginii merge și fără acest plugin: %s.") % " > ".join(
			(_("Settings"), _("Network & Internet"), "VPN"))
	except Exception:
		return ""


# TDN0112S (TODO 15.11 11:05, MCX, plugin report 641467, SF8008 0.7.5): user copied the Kodi startup plugin from another
# image (Extensions/Kodi, Python 3.13 .pyc only), which cannot run here, even though the image has Media Center (Kodi) in
# Applications (rule 12.11 20:28: our own first). A third-party plugin with "kodi" in the name or path that fails to load or
# crashes receives, alongside the reason (list of plugins that cannot be opened, on TV and web) and in the error message, the
# path to Media Center; only when the Media Center card is visible in Applications (installed or in the model feed).
_PLUGIN_KODI = re.compile(r"(?i)kodi")


def sugestieMediaCenter(nume, cale=""):
	"""Line pointing to Media Center from Applications for an incompatible third-party Kodi plugin; "" when it doesn't
	match (different plugin type, our Media Center, card not seen on this model). Do not discard."""
	try:
		text = "%s %s" % (nume or "", cale or "")
		if not _PLUGIN_KODI.search(text) or "HdsMediaCenter" in text:
			return ""
		if (nume or "") in set(c.split("/")[-1] for c in PLUGINURI_IMAGINE):
			return ""
		from Components import HdsAplicatii as A
		card = None
		for x in A.MAGAZIN_IMAGINE:
			if x.get("id") == "media-center":
				card = A.magazinBun(x)
				break
		if card is None:
			return ""
		catalog = None
		try:
			from Components import HdsExtensiiLucru as L
			catalog = L.catalogLaZi()   # Only the cached directory; opkg lists are not read on the interface thread.
		except Exception:
			pass
		if A.stareMagazin(card, catalog) not in (A.INSTALAT, A.ACTUALIZARE, A.DISPONIBIL):
			return ""
		return _("Media Center (Kodi) is already in the image: %s.") % " > ".join((_("Aplicații"), "Media Center"))
	except Exception:
		return ""


def sugestie(nume, cale=""):
	"""Path to what the image has instead of the incompatible third-party plugin (VPN, Media Center); "" if not applicable."""
	return sugestieVpn(nume, cale) or sugestieMediaCenter(nume, cale)


def textTraducere(nume, tradus):
	"""TRD6: message after the translation requested by a python2 runtime error."""
	if tradus:
		return _("Imaginea a tradus pluginul extern %s din Python 2. Deschide-l din nou.") % nume
	return _("Imaginea nu a putut traduce singură pluginul extern %s din Python 2. Echipa HD Satelit are datele erorii.") % nume


def anuntaTraducere(nume, tradus):
	"""TRD6: from Components/HdsPython2Traducere.py (on the interface thread, when reading the list), after the translation requested by a
	python2 runtime error: message for the user, shown by the message clock (dupaEroare). Do not discard."""
	try:
		_anunturiTraducere.append((nume, bool(tradus)))
		_jurnal("pluginul extern %s: %s" % (nume, "tradus din Python 2 dupa eroare" if tradus else "netradus dupa eroare"))
		_programeaza()
	except Exception as e:
		_jurnal("mesajul traducerii pentru %s: %r" % (nume, e))


def _sesiune():
	try:
		from Screens.InfoBar import InfoBar
		return InfoBar.instance.session if InfoBar.instance is not None else None
	except Exception:
		return None


def _programeaza():
	"""After C++ finishes the call: screen left halfway, then messages waiting for the server response."""
	if _coadaOprita[0]:
		return
	if _ceas[0] is None:
		from enigma import eTimer
		t = eTimer()
		t.callback.append(dupaEroare)
		_ceas[0] = t
	_ceas[0].start(0, True)


def dupaEroare(sesiune=None, mono=None):
	"""Clock on the enigma2 thread. True if it still has to wait (clock restarts)."""
	if _coadaOprita[0]:
		return False
	sesiune = sesiune or _sesiune()
	if _deInchis[0] or _iesireAJPan[0] is not None:
		_deInchis[0] = False
		iesire, _iesireAJPan[0] = _iesireAJPan[0], None
		if sesiune is not None:
			try:
				if not inchideEcranPeJumatate(sesiune) and iesire is not None:
					if sesiune.current_dialog is iesire and sesiune.in_exec and iesire.execing:
						sesiune.close(iesire)
			except Exception as e:
				_jurnal("closing dialog after plugin error: %r" % (e,))
	mono = time.monotonic() if mono is None else mono
	_inchideActiune(sesiune)
	for a in list(_asteptari):
		lucru = a["lucru"]
		if a["arata"] and (lucru.gata or mono >= a["termen"]):
			a["arata"] = False
			primit = lucru.gata and lucru.ok is True
			try:
				if sesiune is not None:
					from Screens import HdsAnuntRetea
					HdsAnuntRetea.arata(sesiune, textMesaj(a["nume"], a["cauza"], primit), "", DURATA_MESAJ_MS)
					_jurnal("mesajul pentru %s pe ecran (%s)" % (a["nume"], "raportul primit" if primit else
						"fara raspuns de la server"))
			except Exception as e:
				_jurnal("mesajul pentru %s: %r" % (a["nume"], e))
		if not a["arata"] and lucru.gata:
			_asteptari.remove(a)
			if lucru.in_coada:
				try:
					_pornesteCeasCoada()
				except Exception as e:
					_jurnal("coada rapoartelor: %r" % (e,))
	# TRD6: the message after translation comes after the error message of the same plugin, not before it.
	in_asteptare = set(a["nume"] for a in _asteptari if a["arata"])
	for anunt in list(_anunturiTraducere):
		nume, tradus = anunt
		if nume in in_asteptare:
			continue
		_anunturiTraducere.remove(anunt)
		try:
			if sesiune is not None:
				from Screens import HdsAnuntRetea
				HdsAnuntRetea.arata(sesiune, textTraducere(nume, tradus), "", DURATA_MESAJ_MS)
		except Exception as e:
			_jurnal("mesajul traducerii pentru %s: %r" % (nume, e))
	if (_asteptari or _anunturiTraducere) and _ceas[0] is not None:
		_ceas[0].start(PAS_CEAS_MS, True)
	return bool(_asteptari or _anunturiTraducere)


def inchideEcranPeJumatate(sesiune):
	"""The current screen crashed while opening (flag set by Session.open): it closes, the user remains in the previous
	one. True if it closed."""
	ecran = getattr(sesiune, "current_dialog", None)
	if ecran is None or not getattr(ecran, "hdsDeschidereEsuata", False):
		return False
	ecran.hdsDeschidereEsuata = False
	if not getattr(sesiune, "in_exec", False):
		return False
	_jurnal("ecranul %s a cazut cand pornea: se inchide" % ecran.__class__.__name__)
	sesiune.close(ecran)
	return True
