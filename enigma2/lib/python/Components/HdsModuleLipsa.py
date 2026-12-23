# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsModuleLipsa.py: a plugin that crashes because it is missing a Python module (ModuleNotFoundError) receives the module automatically, from
# our feed, without asking and without restarting the interface (06.11.2026, missing-module-071 batch; Eduard: small modules in the image, large ones
# in the image feed, downloaded automatically when a plugin requests them).
#
# Module -> package map: MAP (data/hds-module-pachete.json, in /usr/share/enigma2), made from the .ipk packages of the
# work-session/oe-60/plugins-compat/tools/module_inventar.py feed (paths usr/lib/python3.14/...), not written by hand. Only a module from the
# map starts something; the names of other modules never reach opkg. 0.7.8
# (CM1, RaiPlay on chardet, 928793 report): the map in the image remained behind the feed (41 of python3 packages published after it did
# not reach plugins by themselves). Now the feed says by itself what it has: the Packages index of our sources has, in each package stanza,
# "Python-Modules: chardet" and "Libraries: libuchardet.so.0" (written at each publication by oe-build/feed_actualizare.py, scrie_index,
# from the package files). A module that the map in the image does not have is searched for in the lists downloaded by opkg update
# (_hartaFeed), only of our sources; the map in the image remains for the receiver without lists (without internet yet). Likewise, a
# plugin whose native module (.so) does not start because it is missing a library ("libuchardet.so.0: cannot open shared object file")
# receives the library through the same queue as access modules (cereBiblioteca): the one in the message and those that are still
# missing to the plugin's .so modules (Components/HdsBibliotecaLipsa.lipsaPlugin), then the plugin starts as after an installed module.
#
# When:
#   - when reading the plugin list (Components/PluginComponent.py: readPluginList -> dupaCitire): plugin that crashed on import with a module
#     from the map enters the queue; first read is at boot, before session, so the queue waits for start(session) from mytest.py and
#     INTARZIERE_PORNIRE_MS (interface first);
#   - on opening a plugin (Plugins/Plugin.py reportError), on a crashed screen (mytest.py handleScreenCrash) and on a C++ error
#     (Components/HdsPluginExtern.py): same queue, and at the end the message says "open it again". How:
# an opkg job of the extension manager (Components/HdsExtensiiLucru.Job: same queue for TV and web page, same hds-extensii.log log),
# one at a time. With opkg busy (another job, a list download, the opkg lock) it retries after PAS_ASTEPTARE_MS, without losing the
# attempt. Our source lists missing or older than VARSTA_LISTE_S: first opkg update, once per session; a failed download (e.g., without
# internet yet, at startup) is resumed MAX_ESECURI_LISTE times. The package is installed only if the newest version from all
# lists is in an HD Satelit feed (the external plugin feed or the image feed; opkg chooses the newest one itself, so otherwise
# it would take it from someone else's source). After installation, the plugin list is read again (Job);
# the plugin that is now loading enters the lists immediately (PluginComponent.activeazaAcum). On screen: the small image message
# (Screens/HdsAnuntRetea), non-modal: "Installing module X for Y.", then "Y is ready." or the reason. A package that the feed does
# not have is remembered on disk (LIPSA_FISIER): one day, without opkg update at every startup (0.7.5, see REINCERCARE_S).
# A single attempt per package and session; at most MAX_PE_PLUGIN packages for the same plugin; an already installed package, with the plugin still crashed
# on it, is not installed again (no loop). What happens is also visible on the web page: the reason in the list of plugins that do
# not open (textStare) and the current job in /extensions. Does not
# import anything from enigma at loading (tests on PC); ROOT puts a folder in front of system paths, only for tests. Do not discard.
import json
import os
import re
import sys
import time

RADACINA = ""
HARTA = "/usr/share/enigma2/hds-module-pachete.json"
# 0.7.4 (P4, Eduard 11.11.2026 21:55): old libraries of other programs (usually access modules) that the external feed has, with the
# package that brings them: a program that crashes on one of them (Components/HdsBibliotecaLipsa.py reads ELF header) receives
# it through the same queue (cereBiblioteca). Only the names from here reach opkg.
BIBLIOTECI = {
	"libcrypto.so.1.0.0": "openssl10-compat",
	"libssl.so.1.0.0": "openssl10-compat",
	# OpenSSL 1.0.2 with names from OE-Alliance (SONAME .so.1.0.2, programs made on images with 1.0.2): same ABI as openssl10-compat
	# libraries, and libcrypto1.0.2/libssl1.0.2 packages only have the link to them. Separate packages, because on a receiver that
	# already has openssl10-compat, the request for it brings nothing (installed) and the .so.1.0.2 name would remain missing.
	"libcrypto.so.1.0.2": "libcrypto1.0.2",
	"libssl.so.1.0.2": "libssl1.0.2",
	"libcrypto.so.1.1": "openssl11-compat",
	"libssl.so.1.1": "openssl11-compat",
	"libcrypto.so.3": "openssl3-compat",
	"libssl.so.3": "openssl3-compat",
	"libcrypt.so.1": "libxcrypt-compat",
	"ld-linux.so.3": "ld-linux-compat",
	"libcurl.so.4": "libcurl4",  # 13.11.2026: NCam_15.8 (RAED) also requests libcurl, which the external feed has (LIB)
	# CPS0612A (06.12.2026, test .122): after step on 0.8.0 (image from 27.11 does not have pcsc-lite-lib, the copy only replaced
	# the modules) oscam, ncam, oscam-emu and oscam-smod did not start; on receivers that did, the chosen module receives the
	# library itself at interface startup (HdsBibliotecaLipsa.verificaAlese), the chosen one later when it does not start
	"libpcsclite.so.1": "pcsc-lite-lib",
}
OPKG_INFO = "/var/lib/opkg/info"
INTARZIERE_PORNIRE_MS = 20000
PAS_ASTEPTARE_MS = 60000
PAS_URMATOR_MS = 1500
VARSTA_LISTE_S = 3 * 24 * 3600
MAX_PE_PLUGIN = 3
MAX_ESECURI_LISTE = 3
DURATA_MESAJ_MS = 9000
# 0.7.5 (support 821342, TODO 14.11 19:10): a package that the feed does not have (python3-fissix was missing from the 0.7.4 feed)
# started opkg update and "not installed: missing" at EVERY interface startup, because the result was kept only in memory. Now the
# missing package is remembered on disk (LIPSA_FISIER), with the time and sign of our source lists (semnListe). For
# REINCERCARE_S, at subsequent boots it does not start opkg update: with the same lists nothing is done, and with changed lists
# (someone else's opkg update, another feed) it searches in them, without downloading. After REINCERCARE_S, a full attempt, as before.
LIPSA_FISIER = "/etc/enigma2/hds-module-lipsa.json"
REINCERCARE_S = 24 * 3600
# OAW0712A (07.12.2026): and a FAILED installation is remembered there ("type": "failed", with the reason), not just missing from the
# feed. On 0.8.0 foreign theme (HdsPartiTema) requested OAWeather after every interface startup, and opkg crashed every time on the
# Conflicts of the subpackage enigma2-hdsatelit-oaweather-compat (AS594: dozens of attempts in hds-extensii.log, AS632: six, in
# two days), because the result lasted only for the session. Now, after a crash, at subsequent boots it does not try again as long
# as our source lists are the same and REINCERCARE_S have not passed; a new list (a repair in the feed, anyone's opkg update)
# brings a new attempt, and a successful installation clears the memory.
# 0.7.8 (CM1): fields from index stanzas (keys with lowercase letters, as in HdsPachete.citeste_strofe)
CAMP_MODULE = "python-modules"
CAMP_BIBLIOTECI = "libraries"
MAX_PLUGIN_SO = 64

_MODUL = re.compile(r"No module named '([^']+)'")
_IMPORT_OPRIT = re.compile(r"import of ([A-Za-z_][A-Za-z0-9_.]*) halted; None in sys\.modules")
_NUME = re.compile(r"^[A-Za-z_][A-Za-z0-9_.]{0,200}\Z")
# name of a shared library (libuchardet.so.0, libsrt.so.1.5, ld-linux.so.3), without path
_BIBLIOTECA = re.compile(r"^(?:lib|ld-)[A-Za-z0-9_+.\-]{0,200}\.so(?:\.[0-9]{1,9}){0,6}\Z")
# dlopen message (ImportError on importing a .so module, OSError from ctypes)
_BIBLIOTECA_LIPSA = re.compile(r"((?:lib|ld-)[A-Za-z0-9_+.\-]{0,200}\.so(?:\.[0-9]{1,9}){0,6}): cannot open shared object file")

_lipsa = [None]      # {package: {"when": time of first missing, "sign": semnListe()}}, read from LIPSA_FISIER once
_harta = [None]
_bibliotecileHartii = [None]   # {library: package} from MAP ("libraries", 0.7.8)
_feed = {"semn": None, "module": {}, "biblioteci": {}}   # from our source lists, read again when they change
_coada = []          # [{"package", "module", "plugins": {path: {"name", "when"}}}], in order of requests
_rezultat = {}       # package -> {"status": installed | failed | refused | missing | instalat_dar_cade, "reason": text}
_pePlugin = {}       # plugin path -> how many packages were installed for it in this session
_scanate = set()     # plugins whose .so modules have been read (cereBibliotecilePluginului), once per session
_stare = {"sesiune": None, "pornit": False, "ceas": None, "lucrare": None, "liste": False, "esecuri_liste": 0}


def N_(text):
	return text


def _t(text):
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


def _jurnal(text):
	print("[HdsModuleLipsa] %s" % text)


def _c(cale):
	return RADACINA + cale if RADACINA else cale


# ---------------------------------------------------------------- map and requests

def harta():
	"""{module: package} from MAP, read once; {} when missing or broken"""
	if _harta[0] is None:
		h, b = {}, {}
		try:
			with open(_c(HARTA), encoding="utf-8") as f:
				date = json.load(f)
			if date.get("format") == 1 and isinstance(date.get("module"), dict):
				h = dict((m, p) for m, p in date["module"].items() if _NUME.match(m) and _pachetBun(p))
				if isinstance(date.get("biblioteci"), dict):
					b = dict((n, p) for n, p in date["biblioteci"].items() if _BIBLIOTECA.match(n) and _pachetBun(p))
		except (OSError, ValueError, AttributeError) as e:
			_jurnal("harta %s: %s" % (HARTA, e))
		_harta[0] = h
		_bibliotecileHartii[0] = b
	return _harta[0]


def _citesteLista(cale, module, biblioteci):
	"""Python-Modules and Libraries fields from a Packages list downloaded by opkg: modules[module] = package (only python3-* and
	twistedsnmp* packages, like the map), libraries[library] = package; for the same name the first package remains."""
	pachet = None
	try:
		with open(cale, "r", encoding="utf-8", errors="replace") as fh:
			for r in fh:
				if not r.strip():
					pachet = None
					continue
				if r[:1] in " \t" or ":" not in r:
					continue
				camp, valoare = r.split(":", 1)
				camp = camp.strip().lower()
				if camp == "package":
					p = valoare.strip()
					pachet = p if _pachetBun(p) else None
				elif pachet is None:
					continue
				elif camp == CAMP_MODULE and pachet.startswith(("python3-", "twistedsnmp")):
					for m in valoare.split()[:200]:
						if _NUME.match(m):
							module.setdefault(m, pachet)
				elif camp == CAMP_BIBLIOTECI:
					for b in valoare.split()[:200]:
						if _BIBLIOTECA.match(b):
							biblioteci.setdefault(b, pachet)
	except (IOError, OSError) as e:
		_jurnal("lista %s: %r" % (cale, e))


def _hartaFeed(conf=None):
	"""({module: package}, {library: package}) from our source lists (_ourSource), read again only when the lists change
	(semnListe); ({}, {}) when they cannot be read. Others' sources do not matter: only what we publish."""
	try:
		conf = conf or _configurare()
		semn = semnListe(conf)
		if _feed["semn"] is not None and semn == _feed["semn"]:
			return _feed["module"], _feed["biblioteci"]
		module, biblioteci = {}, {}
		for n, a in sorted(conf.surse):
			if _sursaNoastra(conf, n, a):
				_citesteLista(os.path.join(_c(conf.lists_dir), n), module, biblioteci)
		_feed.update(semn=semn, module=module, biblioteci=biblioteci)
		return module, biblioteci
	except Exception as e:
		_jurnal("listele feedului: %r" % (e,))
		return {}, {}


def _prefix(modul, h):
	parti = modul.split(".")
	for i in range(len(parti), 0, -1):
		p = h.get(".".join(parti[:i]))
		if p:
			return p
	return None


def _pachetBun(nume):
	return isinstance(nume, str) and re.match(r"^[a-z0-9][a-z0-9+.\-]{0,120}\Z", nume) is not None


def modulDinEroare(eroare):
	"""name of the missing module from an exception (ModuleNotFoundError.name) or its text; None otherwise"""
	if isinstance(eroare, ImportError) and getattr(eroare, "name", None) and "No module named" in str(eroare):
		return eroare.name
	gasit = _MODUL.search(str(eroare or ""))
	if gasit is None:
		gasit = _IMPORT_OPRIT.search(str(eroare or ""))
	return gasit.group(1) if gasit else None


def pachetPentru(modul):
	"""package from the map for the module (longest prefix with dots: Crypto.Cipher -> Crypto), or None. First the
	map from the image (boot path, without lists); then our feed lists (0.7.8, Python-Modules field)."""
	if not modul or not _NUME.match(modul):
		return None
	return _prefix(modul, harta()) or _prefix(modul, _hartaFeed()[0])


def bibliotecaDinEroare(eroare):
	"""name of the missing library from the dlopen error ("libuchardet.so.0: cannot open shared object file"), or None"""
	gasit = _BIBLIOTECA_LIPSA.search(str(eroare or ""))
	return gasit.group(1) if gasit else None


def pachetBiblioteca(biblioteca):
	"""package from our feed for the library: LIBRARIES (old libraries of other programs, with their links), map
	from the image, then our feed lists (Libraries field); None for a bad or unknown name."""
	if not biblioteca or not _BIBLIOTECA.match(biblioteca):
		return None
	p = BIBLIOTECI.get(biblioteca)
	if p:
		return p
	harta()
	return (_bibliotecileHartii[0] or {}).get(biblioteca) or _hartaFeed()[1].get(biblioteca)


def hartaBiblioteci():
	"""{library: package} known (for HdsBibliotecaLipsa.lipsaPlugin): feed lists, map from image, LIBRARIES over"""
	harta()
	h = dict(_hartaFeed()[1])
	h.update(_bibliotecileHartii[0] or {})
	h.update(BIBLIOTECI)
	return h


def instalat(pachet):
	return os.path.exists(_c("%s/%s.control" % (OPKG_INFO, pachet)))


def cere(eroare, cale, nume, cand="incarcare"):
	"""Package queued for the plugin from `cale`, or None (module outside the map, already tried, already installed)."""
	try:
		if isinstance(eroare, FileNotFoundError) and eroare.filename in ("tesseract", "/usr/bin/tesseract"):
			from Components import HdsLimbaRestaurare
			return "tesseract" if HdsLimbaRestaurare.cereTesseract(RADACINA) else None
		modul = modulDinEroare(eroare)
		if modul is None:
			# 0.7.8 (CM1): a plugin .so module does not start because it is missing a library
			return cereBibliotecilePluginului(eroare, cale, nume, cand)
		pachet = pachetPentru(modul)
		if pachet is None:
			return None
		cale = cale or nume or ""
		if instalat(pachet):
			# package is on the receiver and the plugin still crashes on it: not an image missing; once in the log
			if _rezultat.get(pachet, {}).get("stare") != "instalat_dar_cade":
				_rezultat[pachet] = {"stare": "instalat_dar_cade", "motiv": str(eroare)}
				_jurnal("%s e instalat, dar %s tot nu gaseste %s" % (pachet, nume, modul))
			return None
		if pachet in _rezultat:
			return None
		if _pePlugin.get(cale, 0) >= MAX_PE_PLUGIN:
			return None
		el = next((x for x in _coada if x["pachet"] == pachet), None)
		if el is None:
			el = {"pachet": pachet, "modul": modul, "pluginuri": {}}
			_coada.append(el)
			_jurnal("in coada: %s (modulul %s, pentru %s)" % (pachet, modul, nume))
		el["pluginuri"].setdefault(cale, {"nume": nume or cale.rsplit("/", 1)[-1], "cand": cand})
		el.setdefault("module", set()).add(modul)
		if _stare["pornit"]:
			_programeaza(PAS_URMATOR_MS)
		return pachet
	except Exception as e:
		_jurnal("cere: %r" % (e,))
		return None


def cereBiblioteca(biblioteca, cale, nume, cand="program", dupa=None):
	"""The package from LIBRARIES queued for the program from `cale` (module `nume`), or None. `dupa()` is called after a
	successful installation (e.g., the access module starts again). Same rules as for ask(): one attempt per package and session, nothing
	for an already installed package."""
	try:
		pachet = pachetBiblioteca(biblioteca)
		if pachet is None or not _pachetBun(pachet):
			return None
		cale = cale or nume or ""
		if instalat(pachet):
			if pachet not in _rezultat:
				_rezultat[pachet] = {"stare": "instalat_dar_cade", "motiv": ""}
				_jurnal("%s e instalat, dar %s tot nu gaseste %s" % (pachet, nume, biblioteca))
			return None
		if pachet in _rezultat:
			return None
		el = next((x for x in _coada if x["pachet"] == pachet), None)
		if el is None:
			el = {"pachet": pachet, "modul": biblioteca, "fel": "biblioteca", "pluginuri": {}}
			_coada.append(el)
			_jurnal("in coada: %s (biblioteca %s, pentru %s)" % (pachet, biblioteca, nume))
		el["pluginuri"].setdefault(cale, {"nume": nume or cale.rsplit("/", 1)[-1], "cand": cand, "dupa": dupa})
		if _stare["pornit"]:
			_programeaza(PAS_URMATOR_MS)
		return pachet
	except Exception as e:
		_jurnal("cereBiblioteca: %r" % (e,))
		return None


def _bibliotecaPluginDinEroare(eroare, cale):
	prima = bibliotecaDinEroare(eroare)
	if prima is not None:
		return prima
	if not str(eroare or "").endswith(": undefined symbol: swr_convert"):
		return None
	# A media module omits DT_NEEDED for swresample: dlopen says the symbol, not the library.
	from Components.HdsBiblioteciMedia import necesara
	return necesara(_c(cale) if cale else "", eroare)


def cereBibliotecilePluginului(eroare, cale, nume, cand="incarcare"):
	"""0.7.8 (CM1): the plugin from `cale` crashed because one of its .so modules cannot find a library. In queue: library from
	its dlopen message (which only says the first one) and those still missing to the plugin's .so modules, when our feed has them
	(pachetBiblioteca), each once, in order in the log, like for access modules. After installation the plugin starts as after
	an installed module (dupaLucrare). Returns the first package queued, or None."""
	try:
		prima = _bibliotecaPluginDinEroare(eroare, cale)
		if prima is None:
			return None
		cale = cale or nume or ""
		if _pePlugin.get(cale, 0) >= MAX_PE_PLUGIN:
			return None
		cerute = [prima]
		if cale.startswith("/") and cale not in _scanate:
			# once per session and plugin: on list re-reads, the library from the message arrives
			_scanate.add(cale)
			try:
				from Components import HdsBibliotecaLipsa
			except ImportError:
				import HdsBibliotecaLipsa
			for b, _p in HdsBibliotecaLipsa.lipsaPlugin(cale, hartaBiblioteci(), MAX_PLUGIN_SO):
				if b not in cerute:
					cerute.append(b)
		puse = []
		ramase = MAX_PE_PLUGIN - _pePlugin.get(cale, 0)   # and here at most MAX_PE_PLUGIN packages for the same plugin
		for b in cerute:
			if len(puse) >= ramase:
				_jurnal("%s: cel mult %d pachete pentru un plugin; %s ramane" % (nume or cale, MAX_PE_PLUGIN, b))
				break
			p = cereBiblioteca(b, cale, nume, cand)
			if p and p not in puse:
				puse.append(p)
		if not puse and pachetBiblioteca(prima) is None and ("biblioteca:" + prima) not in _rezultat:
			# once per session: library is not in our feed (e.g., libavcodec.so.62, ffmpeg 8)
			_rezultat["biblioteca:" + prima] = {"stare": "lipsa", "motiv": ""}
			_jurnal("%s cere biblioteca %s, pe care feedul nostru nu o are" % (nume or cale, prima))
		return puse[0] if puse else None
	except Exception as e:
		_jurnal("cereBibliotecilePluginului: %r" % (e,))
		return None


def cerePachet(pachet, cine, nume, dupa=None):
	"""0.7.6 (NCP, TODO 15.11 10:27): a package of our feed queued for something other than a crashed plugin (e.g., the settings plugin
	of a foreign theme, Components/HdsPartiTema.py), or None. Silently: without the "Installing module ..." messages; `dupa(reusit)`
	is called at the end of the opkg job (True after installation, False when it failed) and tells the user what to say. Same rules as for ask(): only
	from the HD Satelit feed, one attempt per package and session, missing from feed remembered for one day, nothing if installed."""
	try:
		if not _pachetBun(pachet) or instalat(pachet) or pachet in _rezultat:
			return None
		cine = cine or nume or pachet
		el = next((x for x in _coada if x["pachet"] == pachet), None)
		if el is None:
			el = {"pachet": pachet, "modul": pachet, "fel": "pachet", "pluginuri": {}}
			_coada.append(el)
			_jurnal("in coada: %s (pentru %s)" % (pachet, nume or cine))
		el["pluginuri"].setdefault(cine, {"nume": nume or cine, "cand": "pachet", "dupa": dupa})
		if _stare["pornit"]:
			_programeaza(PAS_URMATOR_MS)
		return pachet
	except Exception as e:
		_jurnal("cerePachet: %r" % (e,))
		return None


def _dupaPachet(el, reusit):
	for cale, v in el["pluginuri"].items():
		if callable(v.get("dupa")):
			try:
				v["dupa"](reusit)
			except Exception as e:
				_jurnal("dupa %s: %r" % (cale, e))


def dupaCitire(plugins):
	"""After readPluginList: plugins that failed to import on a module in the map (errors with "module")."""
	try:
		for e in list(getattr(plugins, "erori", {}).values()):
			modul = e.get("modul") or modulDinEroare(e.get("mesaj"))
			if modul:
				cere(ImportError("No module named '%s'" % modul), e.get("path"), e.get("nume"), "incarcare")
			else:
				# 0.7.8 (CM1): a plugin .so module missing its library (dlopen message, kept in errors).
				cere(ImportError(e.get("mesaj")), e.get("path"), e.get("nume"), "incarcare")
	except Exception as e:
		_jurnal("dupaCitire: %r" % (e,))
	# The translator handles a missing OCR command internally, without raising an import error.
	# Check loaded descriptors on startup and after installs, including plugins shipped as bytecode.
	for plugin in getattr(plugins, "pluginList", ()):
		path = getattr(plugin, "path", None)
		if isinstance(path, str) and os.path.basename(path) in ("EsSubTranslator", "SubTranslator"):
			if not os.access(os.path.join(path, "bin", "reader"), os.X_OK):
				from Components import HdsLimbaRestaurare
				HdsLimbaRestaurare.cereTesseract(RADACINA)
				break


def dinExceptie(eroare, cale=None, nume=None):
	"""A plugin that failed to open (screen, function, C++ call) due to a missing module."""
	return cere(eroare, cale, nume, "deschidere")


def textStare(modul):
	"""Reason for the user from the list of plugins that won't open (TV and web), or None (remains "Module X missing")."""
	pachet = pachetPentru(modul)
	if pachet is None:
		return None
	if _stare["lucrare"] is not None and _stare["lucrare"]["pachet"] == pachet:
		return _t("Se instalează modulul %s") % modul
	if any(x["pachet"] == pachet for x in _coada):
		return _t("Modulul %s se instalează în curând") % modul
	r = _rezultat.get(pachet)
	if r and r["stare"] in ("esuat", "refuzat", "lipsa"):
		return _t("Lipsește modulul %s. Nu s-a putut instala: %s") % (modul, r["motiv"])
	if r and r["stare"] == "instalat_dar_cade" and r.get("motiv"):
		return _t("Pachetul %s este instalat, dar modulul %s nu se încarcă: %s") % (pachet, modul, r["motiv"])
	return None


# ---------------------------------------------------------------- work, one at a time

_serviciiInCurs = False
_serviciiPornite = False
_serviciiOprite = False
_modulePregatite = False


def _opresteServiciilePornirii():
	global _serviciiOprite
	_serviciiOprite = True


def _incarcaModulePornire():
	global _serviciiInCurs
	if _serviciiInCurs:
		return True
	try:
		from twisted.internet import reactor
	except ImportError:
		return False
	_serviciiInCurs = True

	def lucru():
		# These custom modules do not use enigma2/config on import. Their
		# startup (timers and events) occurs only in the callback.
		import importlib
		for nume in ("HdsModuleAcces", "HdsBibliotecaLipsa", "HdsSrvid", "HdsOrdineAcces"):
			try:
				importlib.import_module("Components." + nume)
			except Exception as e:
				_jurnal("incarcarea %s: %s" % (nume, type(e).__name__))
		reactor.callFromThread(gata)

	def gata():
		global _serviciiInCurs, _modulePregatite
		_serviciiInCurs = False
		_modulePregatite = True
		if not _serviciiOprite:
			porneste(_stare["sesiune"])

	try:
		reactor.addSystemEventTrigger("before", "shutdown", _opresteServiciilePornirii)
		reactor.callInThread(lucru)
	except Exception as e:
		_serviciiInCurs = False
		_jurnal("incarcarea serviciilor pe fir: %s" % type(e).__name__)
	return True


def porneste(session):
	"""Queue and services after session; heavy imports are prepared on a thread."""
	global _serviciiPornite
	_stare["sesiune"], _stare["pornit"] = session, True
	if _coada:
		_programeaza(INTARZIERE_PORNIRE_MS)
	if _serviciiPornite or _serviciiOprite:
		return
	if not _modulePregatite and not RADACINA and _incarcaModulePornire():
		return
	_serviciiPornite = True
	try:
		# The chosen access module that failed to start at receiver boot because it is missing a library from the feed (0.7.4, P4).
		from Components import HdsBibliotecaLipsa
		HdsBibliotecaLipsa.verificaAlese()
	except Exception as e:
		_jurnal("verificaAlese: %r" % (e,))
	try:
		# 0.7.5: the chosen module stopped by someone else during interface restart starts again, like at receiver boot.
		from Components import HdsModuleAcces
		HdsModuleAcces.dupa_pornirea_interfetei()
	except Exception as e:
		_jurnal("dupa_pornirea_interfetei: %r" % (e,))
	try:
		# 0.7.7 (MGR/PLAN-078 point 5): oscam.srvid2 from the channel list in the chosen module's folder, when the user lacks their own
		# file (Components/HdsSrvid.py), on a thread, after heavy boot work.
		from Components import HdsSrvid
		try:
			from twisted.internet import reactor
		except ImportError:
			HdsSrvid.porneste()
		else:
			reactor.callInThread(HdsSrvid.porneste)
	except Exception as e:
		_jurnal("HdsSrvid: %r" % (e,))
	try:
		# 0.8.0 (CAS1): access system order learned on the channel (Components/HdsOrdineAcces.py).
		from Components import HdsOrdineAcces
		HdsOrdineAcces.porneste(session)
	except Exception as e:
		_jurnal("HdsOrdineAcces: %r" % (e,))
	if _coada:
		_programeaza(INTARZIERE_PORNIRE_MS)


def _programeaza(ms):
	try:
		from enigma import eTimer
	except ImportError:
		return
	if _stare["ceas"] is None:
		_stare["ceas"] = eTimer()
		_stare["ceas"].callback.append(_urmatorul)
	if not _stare["ceas"].isActive():
		_stare["ceas"].start(ms, True)


def _X():
	from Components import HdsExtensiiLucru
	return HdsExtensiiLucru


def _opkgRuleaza():
	"""another opkg holds its lock (SSH, web, an update): same check as for updates
	(Components/HdsActualizari.opkg_ocupat: /run/opkg.lock, read from /proc/locks without taking the lock). Previously
	/var/run/opkg.lock was read, where the image's opkg never puts it, so no opkg was visible."""
	try:
		try:
			from Components.HdsActualizari import opkg_ocupat
		except ImportError:
			from HdsActualizari import opkg_ocupat
		return bool(opkg_ocupat(RADACINA or "/"))
	except Exception as e:
		_jurnal("zavorul opkg: %r" % (e,))
		return False


def _ocupat():
	try:
		X = _X()
		if X.lucrareInCurs() or X.descarcareInCurs():
			return True
	except Exception:
		pass
	return _opkgRuleaza()


def _configurare():
	from Components import HdsPachete
	return HdsPachete.citeste_configurarea(RADACINA or "/")


def _sursaNoastra(conf, nume, adresa):
	"""source is an HD Satelit feed: the image's (stb.hdsatelit.com, https) or the external plugin one, not one added by the user."""
	try:
		import types
		X = _X()
		return X.felFeed(types.SimpleNamespace(configurare=conf), nume, adresa) in (X.FEED_HDS, X.FEED_EXTERN)
	except Exception as e:
		_jurnal("sursa %s: %r" % (nume, e))
		return False


def semnListeNoastre(conf=None):
	"""{name: (mtime_ns, size, inode) or None} for each of our source lists (_sursaNoastra); taken right before opkg
	update, so listeBune can see which list wrote the download (no timer: opkg rewrites the list on every successful
	download, even with the same content)."""
	conf = conf or _configurare()
	rez = {}
	for n, a in conf.surse:
		if not _sursaNoastra(conf, n, a):
			continue
		try:
			st = os.stat(os.path.join(_c(conf.lists_dir), n))
			rez[n] = (st.st_mtime_ns, st.st_size, st.st_ino)
		except OSError:
			rez[n] = None
	return rez


def semnInainte():
	"""semnListeNoastre() before opkg update; None when unreadable (then listeBune requests code 0, as before)."""
	try:
		return semnListeNoastre()
	except Exception as e:
		_jurnal("listele inainte de opkg update: %r" % (e,))
		return None


def listeBune(cod, inainte):
	"""After opkg update: True when code is 0 or, with another code, when the download wrote at least one of our lists (its
	sign changed compared to `inainte`, taken with semnInainte). opkg update exits with 255 even when only a foreign source
	crashes (put by user, by a plugin or brought by settings copy, with its server stopped) or only one of ours (0.7.9, EXA7:
	on ZGEMMA H8.2H Plus the external plugin feed did not have the processor folder, 404); what we install ourselves (modules,
	libraries, drivers: Components/HdsDriverLipsa) comes only from our feed. A list of ours written now shows that the server
	responds and the internet works: we move on with the lists that are (package searched in them, origin), like the update from
	the menu (Components/HdsActualizari._after_update), without the false internet missing message and without 3 useless
	attempts. None written (no internet, server stopped): False, as before."""
	if cod == 0:
		return True
	if not inainte:
		return False
	try:
		acum = semnListeNoastre()
	except Exception as e:
		_jurnal("listele dupa opkg update: %r" % (e,))
		return False
	if set(acum) != set(inainte):
		return False
	scrise = sorted(n for n in acum if acum[n] is not None and acum[n] != inainte[n])
	if not scrise:
		return False
	cazute = sorted(set(acum) - set(scrise))
	if cazute:
		_jurnal("opkg update: cod %s; listele noastre descarcate: %s; nedescarcate: %s (merg mai departe cu listele care sunt)" % (
			cod, ", ".join(scrise), ", ".join(cazute)))
	else:
		_jurnal("opkg update: cod %s, dar listele feedului nostru s-au descarcat toate (a cazut numai o sursa straina)" % cod)
	return True


def listeVechi(conf=None, acum=None):
	"""True when one of our sources has no downloaded list or the list is older than VARSTA_LISTE_S."""
	conf = conf or _configurare()
	acum = time.time() if acum is None else acum
	noastre = [(n, a) for n, a in conf.surse if _sursaNoastra(conf, n, a)]
	if not noastre:
		return True
	for n, _a in noastre:
		f = os.path.join(_c(conf.lists_dir), n)
		try:
			if acum - os.path.getmtime(f) > VARSTA_LISTE_S:
				return True
		except OSError:
			return True
	return False


def candidati(pachet, conf=None):
	"""[(version, source, a_noastra)] for package, from all source lists, on receiver architectures"""
	from Components import HdsPachete as P
	conf = conf or _configurare()
	rez = []
	for n, a in conf.surse:
		f = os.path.join(_c(conf.lists_dir), n)
		if not os.path.isfile(f):
			continue
		try:
			for s in P.citeste_strofe(f):
				if s.get("package") == pachet and P._arhitectura_buna(s.get("architecture", ""), conf.arhitecturi):
					rez.append((s.get("version", ""), n, _sursaNoastra(conf, n, a)))
		except Exception as e:
			_jurnal("lista %s: %r" % (n, e))
	return rez


def provenienta(pachet, conf=None):
	"""(version to install, None) when the newest package version is in one of our feeds; otherwise (None, reason)."""
	from Components import HdsPachete as P
	c = candidati(pachet, conf)
	if not c:
		return None, "lipsa"
	cel_mai_nou = c[0]
	for x in c[1:]:
		if P.compara_versiuni(x[0], cel_mai_nou[0]) > 0 or (P.compara_versiuni(x[0], cel_mai_nou[0]) == 0 and x[2] and not cel_mai_nou[2]):
			cel_mai_nou = x
	if not cel_mai_nou[2]:
		return None, "straina"
	return cel_mai_nou[0], None


# ---------------------------------------------------------------- missing packages from feed, remembered between boots

def semnListe(conf=None):
	"""signature of our source lists: name, address, size, and time of each downloaded list. Changes on any opkg update
	that brings a different list and on feed address change."""
	conf = conf or _configurare()
	parti = []
	for n, a in sorted(conf.surse):
		if not _sursaNoastra(conf, n, a):
			continue
		try:
			st = os.stat(os.path.join(_c(conf.lists_dir), n))
			parti.append("%s|%s|%d|%d" % (n, a, st.st_size, int(st.st_mtime)))
		except OSError:
			parti.append("%s|%s|-" % (n, a))
	return ";".join(parti)


def _citesteLipsa():
	if _lipsa[0] is None:
		d = {}
		try:
			with open(_c(LIPSA_FISIER), encoding="utf-8") as f:
				date = json.load(f)
			for p, v in (date.get("pachete") or {}).items():
				if _pachetBun(p) and isinstance(v, dict) and isinstance(v.get("cand"), (int, float)):
					d[p] = {"cand": float(v["cand"]), "semn": str(v.get("semn", ""))}
					if v.get("fel") == "esuat":
						d[p].update(fel="esuat", motiv=str(v.get("motiv", ""))[:300])
		except FileNotFoundError:
			pass
		except (OSError, ValueError, AttributeError) as e:
			_jurnal("%s: %s" % (LIPSA_FISIER, e))
		_lipsa[0] = d
	return _lipsa[0]


def _scrieLipsa():
	cale = _c(LIPSA_FISIER)
	try:
		nou = cale + ".nou"
		with open(nou, "w", encoding="utf-8") as f:
			json.dump({"format": 1, "pachete": _citesteLipsa()}, f, sort_keys=True)
		os.replace(nou, cale)
	except OSError as e:
		_jurnal("nu pot scrie %s: %s" % (LIPSA_FISIER, e))


def lipsaRecenta(pachet, conf=None, acum=None):
	"""None when the package is not remembered as missing or REINCERCARE_S has passed (one full attempt); otherwise
	"same" (lists haven't changed since) or "changed" (searched in current lists, without opkg update)."""
	v = _citesteLipsa().get(pachet)
	acum = time.time() if acum is None else acum
	if v is None or not 0 <= acum - v["cand"] < REINCERCARE_S:
		return None
	return "aceleasi" if v["semn"] == semnListe(conf) else "schimbate"


def tineMinteLipsa(pachet, conf=None, acum=None):
	"""package missing from feed, with current list signature; time remains that of the first miss as long as REINCERCARE_S lasts."""
	d = _citesteLipsa()
	acum = time.time() if acum is None else acum
	v = d.get(pachet)
	cand = v["cand"] if v is not None and 0 <= acum - v["cand"] < REINCERCARE_S else acum
	d[pachet] = {"cand": cand, "semn": semnListe(conf)}
	_scrieLipsa()


def uitaLipsa(pachet):
	if _citesteLipsa().pop(pachet, None) is not None:
		_scrieLipsa()


def tineMinteEsuat(pachet, motiv, conf=None, acum=None):
	"""OAW0712A: package installation failed (opkg exited with error); remembered with current list signature and reason, like
	a feed miss (lipsaRecenta), with time of last failure."""
	d = _citesteLipsa()
	d[pachet] = {"cand": time.time() if acum is None else acum, "semn": semnListe(conf), "fel": "esuat",
		"motiv": str(motiv or "")[:300]}
	_scrieLipsa()


def motivEsuat(pachet):
	"""OAW0712A: reason for the last remembered failed installation ("" when it had no reason), or None (no failure remembered)."""
	v = _citesteLipsa().get(pachet)
	return v.get("motiv", "") if v is not None and v.get("fel") == "esuat" else None


def _textNeinstalat(el, motiv):
	if motiv != "lipsa":
		return _t("Altă sursă are o versiune mai nouă; nu o instalez singur.")
	if el.get("fel") == "biblioteca":
		return _t("Feedul HD Satelit nu are biblioteca.")
	return _t("Feedul HD Satelit nu are modulul.")


def _mesaj(text):
	s = _stare["sesiune"]
	if s is None or not text:
		return
	try:
		from Screens import HdsAnuntRetea
		HdsAnuntRetea.arata(s, text, "", DURATA_MESAJ_MS)
	except Exception as e:
		_jurnal("mesaj: %r" % (e,))


def _numePluginuri(el):
	return ", ".join(sorted(set(v["nume"] for v in el["pluginuri"].values())))


def _urmatorul():
	"""First package in queue: source list, origin, opkg task. Called by timer."""
	try:
		if not _coada or _stare["lucrare"] is not None:
			return
		if _ocupat():
			_programeaza(PAS_ASTEPTARE_MS)
			return
		el = _coada[0]
		conf = _configurare()
		amintire = lipsaRecenta(el["pachet"], conf)
		if amintire is not None:
			# missing from feed at a recent boot: no opkg update; with lists changed in the meantime, searched in them.
			versiune, motiv = provenienta(el["pachet"], conf) if amintire == "schimbate" else (None, "lipsa")
			if versiune is not None:
				_pornesteLucrarea(el, versiune)
				return
			_coada.pop(0)
			esuat = motivEsuat(el["pachet"]) if amintire == "aceleasi" else None
			if esuat is not None:
				# OAW0712A: failed at a recent boot, with same lists: same failure, no opkg.
				_rezultat[el["pachet"]] = {"stare": "esuat", "motiv": esuat or _t("Operațiunea nu a reușit.")}
				_jurnal("%s nu se instaleaza: a cazut la ultima incercare (%s); din nou cand se schimba listele sau peste %d ore" % (
					el["pachet"], esuat or "-", REINCERCARE_S // 3600))
				_programeaza(PAS_URMATOR_MS)
				return
			_rezultat[el["pachet"]] = {"stare": "lipsa" if motiv == "lipsa" else "refuzat", "motiv": _textNeinstalat(el, motiv)}
			if amintire == "schimbate" and motiv == "lipsa":
				tineMinteLipsa(el["pachet"], conf)
			_jurnal("%s nu se instaleaza: %s (tinut minte, listele %s; fara opkg update pana la %d ore)" % (
				el["pachet"], motiv, amintire, REINCERCARE_S // 3600))
			_programeaza(PAS_URMATOR_MS)
			return
		if not _stare["liste"] and listeVechi(conf):
			_stare["liste"] = True
			_actualizeazaListele()
			return
		versiune, motiv = provenienta(el["pachet"], conf)
		if versiune is None:
			if motiv == "lipsa" and not _stare["liste"]:
				# package might be new in feed: once, list again.
				_stare["liste"] = True
				_actualizeazaListele()
				return
			_coada.pop(0)
			_rezultat[el["pachet"]] = {"stare": "lipsa" if motiv == "lipsa" else "refuzat", "motiv": _textNeinstalat(el, motiv)}
			if motiv == "lipsa":
				tineMinteLipsa(el["pachet"], conf)
			_jurnal("%s nu se instaleaza: %s" % (el["pachet"], motiv))
			_programeaza(PAS_URMATOR_MS)
			return
		_pornesteLucrarea(el, versiune)
	except Exception as e:
		_jurnal("urmatorul: %r" % (e,))


def _actualizeazaListele():
	X = _X()
	_jurnal("opkg update inainte de instalare")
	inainte = semnInainte()
	d = X.pornesteDescarcarea()

	def gata(eveniment, parametru):
		if eveniment == X.IpkgComponent.EVENT_DONE:
			d.removeCallback(gata)
			if listeBune(parametru, inainte):
				_stare["esecuri_liste"] = 0
				_programeaza(PAS_URMATOR_MS)
				return
			_jurnal("opkg update: cod %s" % parametru)
			listaCazuta(X)
	d.addCallback(gata)


def listaCazuta(X=None):
	"""opkg update failed (no internet yet, at a boot with slow Wi-Fi; server not responding): retried at most
	MAX_ESECURI_LISTE times at PAS_ASTEPTARE_MS, without losing the package attempt; afterwards, queued packages remain
	uninstalled in this session, with the download reason (not "feed lacks module", which would be untrue)."""
	X = X or _X()
	_stare["esecuri_liste"] = _stare.get("esecuri_liste", 0) + 1
	if _stare["esecuri_liste"] < MAX_ESECURI_LISTE:
		_stare["liste"] = False
		_programeaza(PAS_ASTEPTARE_MS)
		return
	try:
		motiv = (X.STARE.get("descarcare") or {}).get("motiv") or _t("Operațiunea nu a reușit.")
	except Exception:
		motiv = _t("Operațiunea nu a reușit.")
	primul = _coada[0] if _coada else None
	for el in _coada:
		_rezultat[el["pachet"]] = {"stare": "esuat", "motiv": motiv}
	del _coada[:]
	_jurnal("listele surselor nu se descarca (%d incercari): %s" % (_stare["esecuri_liste"], motiv))
	if primul is not None and primul.get("fel") != "pachet":
		_mesaj(_t("Modulul %s nu s-a instalat: %s") % (primul["modul"], motiv))


def planModul(el, versiune):
	"""opkg task plan (Components/HdsExtensiiLucru.Lucrare) for the queued package."""
	X = _X()
	argumente = X.opkgArguments("install", [el["pachet"]])
	if argumente is None:
		return None
	if el.get("fel") == "pachet":
		titlu = el["pachet"]
	else:
		titlu = (_t("biblioteca %s") if el.get("fel") == "biblioteca" else _t("modulul %s")) % el["modul"]
	return {"fel": "instaleaza", "titlu": titlu, "nume": titlu, "subtitlu": _numePluginuri(el), "icoana": "altele", "randuri": [],
		"nota": "", "externe": [], "notaCuloare": "", "buton": N_("Instalează"), "argumente": argumente, "repornire": False,
		"pachete": [el["pachet"]], "tinte": [{"nume": el["pachet"], "titlu": el["pachet"], "la": versiune, "de": "", "acces": False}],
		"automat": True}


def _pornesteLucrarea(el, versiune):
	X = _X()
	plan = planModul(el, versiune)
	if plan is None:
		_coada.pop(0)
		_rezultat[el["pachet"]] = {"stare": "esuat", "motiv": _t("Numele pachetului nu este valid.")}
		return
	_stare["lucrare"] = el
	l = _lucrareModul(X, plan, el)

	def ascultator(eveniment, *date):
		if eveniment == "gata":
			l.lasa(ascultator)
			dupaLucrare(el, l)
	l.asculta(ascultator)
	_jurnal("instalez %s %s pentru %s" % (el["pachet"], versiune, _numePluginuri(el)))
	if el.get("fel") == "pachet":
		pass
	elif el.get("fel") == "biblioteca":
		_mesaj(_t("Se instalează biblioteca %s pentru %s.") % (el["modul"], _numePluginuri(el)))
	else:
		_mesaj(_t("Se instalează modulul %s pentru %s.") % (el["modul"], _numePluginuri(el)))
	l.porneste()


def _uitaImporturiLipsa(el):
	"""After installation, re-reads module folders and removes only the requested negative entries."""
	if el.get("fel") in ("biblioteca", "pachet"):
		return False
	# FileFinder can remember the miss even after installation if the folder
	# time hasn't changed at filesystem resolution. Live modules are not reloaded.
	from importlib import invalidate_caches
	invalidate_caches()
	schimbat = False
	for modul in el.get("module", (el["modul"],)):
		if modul in sys.modules and sys.modules[modul] is None:
			del sys.modules[modul]
			schimbat = True
	return schimbat


def _lucrareModul(X, plan, el):
	"""Scope negative import recovery to the installer's existing plugin read."""
	if el.get("fel") in ("biblioteca", "pachet"):
		return X.Lucrare(plan)

	class LucrareModul(X.Lucrare):
		def _gataVerificata(self, cod, verificare):
			# Use the same verified success conditions as Lucrare, without disk IO.
			tinte = self.plan.get("tinte") or []
			bune, rele, acum = verificare if verificare is not None else ([], tinte, None)
			facut = bool(bune) and len(bune) == len(tinte) and not rele
			reusit = cod == 0 and (not tinte or facut) and not self.oprit
			if cod == 255 and facut and self.schimbat and not self.oprit and self.neconfigurateInainte is not None:
				reusit = (X.numaiEroriVechi(self.linii, self.neconfigurateInainte) and acum is not None and
					bool(self.neconfigurateInainte) and not any(n not in self.neconfigurateInainte for n in acum))
			if not reusit or self._eroareSiguranta:
				return super()._gataVerificata(cod, verificare)
			from Components import PluginComponent
			importa = PluginComponent._importaPlugin

			def importaReinnoit(categorie, nume, cale, *args, **kwargs):
				if cale not in el["pluginuri"]:
					return importa(categorie, nume, cale, *args, **kwargs)
				_uitaImporturiLipsa(el)
				incercate = set()
				while True:
					try:
						return importa(categorie, nume, cale, *args, **kwargs)
					except ImportError as eroare:
						gasit = _IMPORT_OPRIT.search(str(eroare))
						modul = gasit.group(1) if gasit else None
						# Only an actual negative dependency encountered by this import.
						if not modul or modul in incercate or modul not in sys.modules or sys.modules[modul] is not None:
							raise
						incercate.add(modul)
						del sys.modules[modul]

			PluginComponent._importaPlugin = importaReinnoit
			try:
				return super()._gataVerificata(cod, verificare)
			finally:
				if PluginComponent._importaPlugin is importaReinnoit:
					PluginComponent._importaPlugin = importa

	return LucrareModul(plan)


def dupaLucrare(el, lucrare, plugins=None):
	"""End of opkg task: plugins that now load enter lists, screen message, next in queue."""
	try:
		if _coada and _coada[0] is el:
			_coada.pop(0)
		elif el in _coada:
			_coada.remove(el)
		_stare["lucrare"] = None
		rez = getattr(lucrare, "rezultat", None) or {}
		if not rez.get("reusit"):
			motiv = rez.get("stare") or _t("Operațiunea nu a reușit.")
			_rezultat[el["pachet"]] = {"stare": "esuat", "motiv": motiv}
			# OAW0712A: on disk, so next interface boot doesn't resume the same failed installation (a task stopped by user does not).
			if not getattr(lucrare, "oprit", False):
				tineMinteEsuat(el["pachet"], motiv)
			if el.get("fel") == "pachet":
				_jurnal("%s nu s-a instalat: %s" % (el["pachet"], motiv))
				_dupaPachet(el, False)
			elif el.get("fel") == "biblioteca":
				_mesaj(_t("Biblioteca %s nu s-a instalat: %s") % (el["modul"], motiv))
			else:
				_mesaj(_t("Modulul %s nu s-a instalat: %s") % (el["modul"], motiv))
			return
		_rezultat[el["pachet"]] = {"stare": "instalat", "motiv": ""}
		uitaLipsa(el["pachet"])
		if el.get("fel") == "pachet":
			_jurnal("%s instalat pentru %s" % (el["pachet"], _numePluginuri(el)))
			_dupaPachet(el, True)
			return
		pluginuri = el["pluginuri"]
		if el.get("fel") == "biblioteca":
			# programs (access modules) are not plugins to activate: each starts again via after(), but only after the last
			# library it is still waiting for (mgcamd requests three packages, so three elements in queue: a start after the first
			# would fail) 0.7.8 (CM1): libraries requested by plugins (when: load, open) go lower, like modules.
			programe = dict((c, v) for c, v in pluginuri.items() if v.get("cand") not in ("incarcare", "deschidere"))
			pluginuri = dict((c, v) for c, v in pluginuri.items() if c not in programe)
			if programe or not pluginuri:
				nume = []
				for cale, v in programe.items():
					if any(cale in x["pluginuri"] for x in _coada):
						continue
					nume.append(v["nume"])
					if callable(v.get("dupa")):
						try:
							v["dupa"]()
						except Exception as e:
							_jurnal("dupa %s: %r" % (cale, e))
				_jurnal("%s instalat; pornite din nou: %s" % (el["pachet"], ", ".join(sorted(set(nume))) or "-"))
				if nume:
					_mesaj(_t("Biblioteca %s s-a instalat; %s pornește din nou.") % (el["modul"], ", ".join(sorted(set(nume)))))
			if not pluginuri:
				return
		if plugins is None:
			from Components.PluginComponent import plugins
		erori = dict((e.get("path"), e) for e in getattr(plugins, "erori", {}).values())
		gata, cad, deschide = [], [], []
		for cale, v in pluginuri.items():
			_pePlugin[cale] = _pePlugin.get(cale, 0) + 1
			if v["cand"] == "deschidere":
				deschide.append(v["nume"])
			elif cale in erori:
				cad.append((v["nume"], erori[cale]))
			else:
				gata.append(cale)
		pornite = []
		if gata and hasattr(plugins, "activeazaAcum"):
			pornite = plugins.activeazaAcum(gata, _stare["sesiune"])
		if gata:
			# task result (web page, extensions screen opened): no "restart interface" for the plugin just started.
			rez.update(stare=_t("Gata"), butoane=[N_("Închide")], ales=0, repornire=False, culoare="bun")
		texte = []
		for cale in gata:
			texte.append(_t("%s este gata.") % pluginuri[cale]["nume"])
		for nume in deschide:
			if el.get("fel") == "biblioteca":
				texte.append(_t("Biblioteca %s s-a instalat. Deschide din nou %s.") % (el["modul"], nume))
			else:
				texte.append(_t("Modulul %s s-a instalat. Deschide din nou %s.") % (el["modul"], nume))
		for nume, e in cad:
			# another missing module: dupaCitire already queued it (and another library from feed, 0.7.8); otherwise the reason
			modul = e.get("modul")
			# dupaCitire has already resolved the package; use memory only here.
			pachet = (_prefix(modul, _harta[0] or {}) or _prefix(modul, _feed["module"])) if modul else None
			if not any(x["pachet"] == pachet for x in _coada) and not _bibliotecaInCoada(e):
				motiv = e.get("mesaj") or ""
				if pachet == el["pachet"]:
					_rezultat[pachet] = {"stare": "instalat_dar_cade", "motiv": motiv}
				detaliu = motiv if modul else ((motiv.splitlines() or [""])[0][:120])
				texte.append(_t("%s tot nu pornește: %s") % (nume, detaliu))
		_jurnal("%s instalat; gata: %s; pornite acum: %d" % (el["pachet"], ", ".join(gata) or "-", len(pornite or [])))
		_mesaj(" ".join(texte))
	except Exception as e:
		_jurnal("dupaLucrare: %r" % (e,))
	finally:
		if _coada:
			_programeaza(PAS_URMATOR_MS)


def _bibliotecaInCoada(eroare):
	"""a plugin error in the list is a missing library whose package is already waiting in the queue."""
	b = _bibliotecaPluginDinEroare((eroare or {}).get("mesaj"), (eroare or {}).get("path"))
	p = pachetBiblioteca(b) if b else None
	return p is not None and any(x["pachet"] == p for x in _coada)


def _reseteaza():
	"""For testing only: module status as at boot."""
	global _serviciiInCurs, _serviciiPornite, _serviciiOprite, _modulePregatite
	_serviciiInCurs = _serviciiPornite = _serviciiOprite = False
	_modulePregatite = False
	_harta[0] = None
	_bibliotecileHartii[0] = None
	_feed.update(semn=None, module={}, biblioteci={})
	_lipsa[0] = None
	del _coada[:]
	_rezultat.clear()
	_pePlugin.clear()
	_scanate.clear()
	_stare.update(sesiune=None, pornit=False, ceas=None, lucrare=None, liste=False, esecuri_liste=0)
