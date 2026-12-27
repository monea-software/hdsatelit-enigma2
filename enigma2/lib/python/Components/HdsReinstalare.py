# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsReinstalare.py: packages from the settings backup reinstalled from feeds after a new image, with no human intervention.
# Restoring the backup (Components/HdsCopieSetari.py, with enigma2 stopped, before the interface) cannot install from
# the internet: the network might not be ready, and the image's external plugin feed is only written by the interface
# (Components/HdsPluginuriExterne.py). It leaves only the queue
#   here: /home/root/hds-restaurare/de-reinstalat.json {"pachete": [[name, type]], "legaturi": {rel: target}, "incercari",
#                                                  "boot", "puse", "lipsa", "nereusite"}
#   /home/root/hds-restaurare/config-acces/ access module configurations (etc/tuxbox/config), copied byte-by-byte
#                                                  during restoration without being read
#   /home/root/hds-restaurare/pluginuri.tar.gz extension data, fully validated, applied after installation; the saved
#                                                  .ipk has priority over the feed, except for a backup from a different
#                                                  base (pluginuri-alta-baza flag): then the feed is first type:
# "acces" (a conditional access module package from the backup, when the backup is from a different image base: its binaries
# won't work here, so they aren't copied) or "plugin" (a user-installed plugin from the backup
# list). After the interface starts (starts from HdsCopieSetari.porneste) and after the required network reboot, on
# a separate thread: opkg update, then opkg install for each missing name (access modules first), queue written after
# each package (a power failure loses nothing). After access modules: configurations and chosen link
# (/etc/init.d/<type> -> <type>.<x>) applied over what the installation wrote, then the chosen module started.
# At the end, plugins are reloaded, a single interface reboot if any plugin requires it, and a short message: what
# was installed, what doesn't exist for this image (only after a successful opkg update), what
# couldn't be installed. Without network or with opkg busy: retried at the next receiver boot, up to MAX_INCERCARI
# times. The module imports nothing from enigma2 on load (PC tests use it directly with the rad parameter).
import gzip
import json
import os
import re
import shutil
import subprocess
import threading
import time

COADA = "de-reinstalat.json"
REZULTAT = "reinstalare.json"
DOSAR_CONFIG = "config-acces"
CONFIG_ACCES = "etc/tuxbox/config"
# FAE1612S (AS1034): the module configurations outside etc/tuxbox/config that a copy put back (CCcam.cfg, the keys owned
# by a module package, conffiles) are kept the same way, by their path from the root, and put back over the feed install
DOSAR_CONFIG_ALTE = "config-acces-alte"
# present only while a package is being installed: an interrupted install may have left its defaults in place
SEMN_CONFIG = "config-acces.in-lucru"
TIPAR_CONFIG_ALTE = re.compile(r"^(etc|usr/keys|var/keys)/[A-Za-z0-9._+-][A-Za-z0-9._+/-]{0,200}$")
FEL_ACCES = "acces"
# 0.7.6 (RSC): module that backup has only through its configurations (etc/tuxbox/config/<module>.*), without package: does
# not install itself (maybe user removed it), but asks, with Yes, when feed has it.
FEL_ACCES_INTREBARE = "acces-intrebare"
FEL_PLUGIN = "plugin"
# CPS0612A (06.12.2026, .122 test): package of a library missing from access modules put back on the same base
# (pcsc-lite-lib after step on 0.8.0; HdsCopieSetari._check_dependencies). Put from feed before modules, with its exact
# name; after successful installation the chosen module starts again. Not a module: doesn't enter messages and nothing
# is asked; result remains in log and reinstalare.json (dependinte_puse, dependinte_lipsa, dependinte_nereusite).
FEL_DEPENDINTA = "dependinta"
PREFIX_PLUGIN = "enigma2-plugin-"
# 0.7.6 (RSC, 430032 support): package of an access module from copy is searched in feed and by its name with us
# (pachet_din_feed): copy can have a module put from another feed or by a panel, with another name for the same
# module. Without any module name written here (like HdsImportExtra): module packages are recognized by
# category (enigma2-plugin-<category>-<rest>, category of form TIPAR_CATEGORIE_ACCES, like HdsPachete), module by word.
TIPAR_CATEGORIE_ACCES = re.compile(r"^[a-z]+cams$")
TIPAR_CUVANT_MODUL = re.compile(r"cams?d?[0-9]*$")   # like HdsCopieSetari._module_name
# start of a module package name from another feed: [enigma2-[plugin-]]<category, singular or plural>-
TIPAR_INCEPUT_STRAIN = re.compile(r"^(?:enigma2-(?:plugin-)?)?[a-z]+cams?-")
TIPAR_PACHET = re.compile(r"^[a-z0-9][a-z0-9+.-]{1,120}$")
TIPAR_LEGATURA = re.compile(r"^etc/(init\.d/[A-Za-z][A-Za-z0-9_-]{0,31}|rc[0-6S]\.d/[SK][0-9]{2}[A-Za-z][A-Za-z0-9_-]{0,31})$")
INIT_D = "/etc/init.d/"
TIPAR_TINTA = re.compile(r"^(\.\./init\.d/|%s)?[A-Za-z][A-Za-z0-9._+-]{0,95}$" % re.escape(INIT_D))
MAX_INCERCARI = 5
MAX_PACHETE = 200
INTARZIERE_S = 60
TERMEN_UPDATE_S = 300
TERMEN_INSTALARE_S = 600


def _(text):
	try:
		import builtins
		return builtins._(text)
	except (AttributeError, ImportError, NameError):
		return text


def _jurnal(text):
	print("[HdsReinstalare] %s" % text)


def _c(rad, rel):
	return os.path.join(rad or "/", *rel.split("/"))


def dosar(rad="/"):
	return _c(rad, "home/root/hds-restaurare")


def _scrie_json(cale, date):
	nou = cale + ".nou"
	d = os.path.dirname(cale)
	if not os.path.isdir(d):
		os.makedirs(d)
	with open(nou, "w", encoding="ascii") as f:
		json.dump(date, f, ensure_ascii=True, indent=1, sort_keys=True)
		f.flush()
		os.fsync(f.fileno())
	os.replace(nou, cale)


def _citeste_json(cale):
	try:
		with open(cale, "r", encoding="ascii", errors="replace") as f:
			date = json.load(f)
		return date if isinstance(date, dict) else None
	except (OSError, IOError, ValueError):
		return None


def _boot_id(rad):
	try:
		with open(_c(rad, "proc/sys/kernel/random/boot_id"), "r") as f:
			return f.read(64).strip()
	except (OSError, IOError):
		return ""


# ---------------------------------------------------------------- opkg status

def _strofe(rad):
	try:
		with open(_c(rad, "var/lib/opkg/status"), "r", encoding="utf-8", errors="replace") as f:
			text = f.read(8 * 1024 * 1024)
	except (OSError, IOError):
		return []
	rez = []
	for strofa in re.split(r"\n\s*\n", text):
		campuri = {}
		for rand in strofa.splitlines():
			if ":" in rand and rand[:1] not in " \t":
				k, v = rand.split(":", 1)
				campuri[k.strip().lower()] = v.strip()
		if campuri.get("package"):
			rez.append(campuri)
	return rez


def _instalat(campuri):
	stare = campuri.get("status", "").split()
	return "installed" in stare and "not-installed" not in stare


def instalate(rad="/"):
	return set(c["package"] for c in _strofe(rad) if _instalat(c))


def pluginuri_puse_de_om(rad="/", exclus=()):
	"""User-installed plugins (enigma2-plugin-*): installed, not as dependencies (Auto-Installed), with a different
	installation time than image packages (all packages in a flashed image have the same timestamp, that of the
	build: the most common). `exclus`: names to exclude (access module packages, which have their own copy)."""
	strofe = [c for c in _strofe(rad) if _instalat(c)]
	ore = {}
	for c in strofe:
		t = c.get("installed-time", "")
		ore[t] = ore.get(t, 0) + 1
	ora_imaginii = max(ore, key=lambda t: ore[t]) if ore else ""
	rez = []
	for c in strofe:
		n = c["package"]
		if not n.startswith(PREFIX_PLUGIN) or not TIPAR_PACHET.match(n) or n in exclus:
			continue
		if c.get("auto-installed", "").lower() == "yes":
			continue
		if len(strofe) > 1 and c.get("installed-time", "") == ora_imaginii:
			continue
		rez.append(n)
	return sorted(set(rez))[:MAX_PACHETE]


def pluginuri_neterminate(rad="/"):
	"""RSC2012A (H8.2H Plus .107, 16-17.12): plugins of a restored copy that are not installed yet: still in the queue
	(waiting for network or a free opkg), or given up (nereusite) in the last result. A copy made in the
	meantime keeps them in its plugin list, so a reinstall that did not finish no longer shrinks the list for good
	(the 17.12 copy remembered 3 plugins of the 11 the 16.12 copy had). Installed ones are left out (the normal list has
	them); names only, sorted, at most MAX_PACHETE."""
	rez = set()
	coada = citeste(rad) or {}
	for p in coada.get("pachete") or []:
		if isinstance(p, (list, tuple)) and len(p) == 2 and p[1] == FEL_PLUGIN:
			rez.add(p[0])
	ultim = _citeste_json(os.path.join(dosar(rad), REZULTAT)) or {}
	feluri = coada.get("feluri") or {}
	# only the ones that failed: "lipsa" (not in this image's feed) stays out, otherwise a plugin the feed no longer has
	# would come back in every copy for good
	for n in ultim.get("nereusite") or []:
		if isinstance(n, str) and feluri.get(n, FEL_PLUGIN) == FEL_PLUGIN:
			rez.add(n)
	acum = instalate(rad)
	return sorted(n for n in rez if isinstance(n, str) and n.startswith(PREFIX_PLUGIN) and TIPAR_PACHET.match(n)
		and n not in acum)[:MAX_PACHETE]


def _in_liste(rad):
	"""Package names from lists downloaded by opkg (lists_dir from /etc/opkg, default /var/lib/opkg/lists)."""
	lists = "var/lib/opkg/lists"
	try:
		from Components import HdsPachete as P
	except ImportError:
		try:
			import HdsPachete as P
		except ImportError:
			P = None
	if P is not None:
		try:
			lists = P.citeste_configurarea(rad).lists_dir.lstrip("/")
		except Exception:
			pass
	nume = set()
	d = _c(rad, lists)
	try:
		fisiere = sorted(os.listdir(d))
	except OSError:
		return nume
	for n in fisiere:
		cale = os.path.join(d, n)
		if not os.path.isfile(cale):
			continue
		try:
			with open(cale, "rb") as f:
				date = f.read(64 * 1024 * 1024)
			if date[:2] == b"\x1f\x8b":
				date = gzip.decompress(date)
		except (OSError, IOError, EOFError, ValueError):
			continue
		nume.update(re.findall(r"^Package:\s*(\S+)", date.decode("utf-8", "replace"), re.M))
	return nume


def rest_acces(nume):
	"""<rest> from enigma2-plugin-<category>-<rest> when category is of access modules; "" otherwise."""
	parti = (nume or "").split("-")
	if len(parti) > 3 and nume.startswith(PREFIX_PLUGIN) and TIPAR_CATEGORIE_ACCES.match(parti[2]):
		return "-".join(parti[3:])
	return ""


def familie_modul(nume):
	"""Module name from a package or config file name: the last word ending in cam, cams, or camd (with or
	without digits) that is not the category (TIPAR_CATEGORIE_ACCES format); "" if none. No name list."""
	gasit = ""
	for cuvant in re.split(r"[^a-z0-9]+", (nume or "").lower()):
		if cuvant and TIPAR_CUVANT_MODUL.search(cuvant) and not TIPAR_CATEGORIE_ACCES.match(cuvant):
			gasit = cuvant
	return gasit


def pachet_din_feed(nume, disponibile, familie=True):
	"""The package from `disponibile` for the access module `nume` from the copy (a package name or just the module
	name), or None: same name; our package with the same remainder (<foreign-category>-<remainder> ->
	enigma2-plugin-<our-category>-<remainder>); then, with `familie`, our package of the same module (remainder equals the module,
	otherwise the first remainder <module>-*)."""
	if not nume:
		return None
	if nume in disponibile:
		return nume
	ale_noastre = {}
	for n in disponibile:
		r = rest_acces(n)
		if r:
			ale_noastre.setdefault(r, []).append(n)
	m = TIPAR_INCEPUT_STRAIN.match(nume)
	rest = rest_acces(nume) or (nume[m.end():] if m else "")
	if rest and rest in ale_noastre:
		return sorted(ale_noastre[rest])[0]
	if not familie:
		return None
	modul = familie_modul(nume)
	if not modul:
		return None
	if modul in ale_noastre:
		return sorted(ale_noastre[modul])[0]
	rude = sorted(n for r, lista in ale_noastre.items() if r.startswith(modul + "-") for n in lista)
	return rude[0] if rude else None


def tinta_acces(nume, acum, disponibile):
	"""Which package provides the `nume` module from the copy: the same package (installed or from feed, and under our name), otherwise its relative
	(same module) already installed, otherwise the relative from the feed, otherwise itself."""
	return (pachet_din_feed(nume, acum, False) or pachet_din_feed(nume, disponibile, False)
		or pachet_din_feed(nume, acum) or pachet_din_feed(nume, disponibile) or nume)


# ---------------------------------------------------------------- queue (written by restore, without network)

def _policy():
	try:
		from Components import HdsPluginPolicy as module
	except ImportError:
		import HdsPluginPolicy as module
	return module


def adauga_exacta(rad, wanted):
	if not isinstance(wanted, list) or len(wanted) > MAX_PACHETE or not all(_policy().removable(n) for n in wanted):
		raise ValueError('invalid plugin selection')
	adauga(rad, [(n, FEL_PLUGIN) for n in wanted])
	queue = citeste(rad) or {}
	queue['exact'] = sorted(set(wanted))
	queue.setdefault('pachete', [])
	queue.setdefault('legaturi', {})
	queue.setdefault('feluri', {})
	queue.setdefault('incercari', 0)
	for key in ('puse', 'lipsa', 'nereusite', 'ipk_lipsa'):
		queue.setdefault(key, [])
	_scrie_json(os.path.join(dosar(rad), COADA), queue)


def citeste(rad="/"):
	return _citeste_json(os.path.join(dosar(rad), COADA))


def adauga(rad, pachete, legaturi=None, fisiere_config=None):
	"""Queue [(name, type)] (no duplicates) and selected module links; likewise FEL_ACCES copies module configurations
	(CONFIG_ACCES) byte-by-byte to DOSAR_CONFIG, to be restored after installation. Returns the count
	of new names added."""
	rad = rad or "/"
	coada = citeste(rad) or {}
	lista = [list(p) for p in coada.get("pachete", []) if isinstance(p, list) and len(p) == 2]
	vazute = set(p[0] for p in lista)
	noi = 0
	for nume, fel in pachete:
		if fel in (FEL_ACCES, FEL_ACCES_INTREBARE, FEL_PLUGIN, FEL_DEPENDINTA) and TIPAR_PACHET.match(nume or "") \
				and nume not in vazute \
				and len(lista) < MAX_PACHETE:
			lista.append([nume, fel])
			vazute.add(nume)
			noi += 1
	leg = dict(coada.get("legaturi") or {})
	for rel, tinta in (legaturi or {}).items():
		if TIPAR_LEGATURA.match(rel) and TIPAR_TINTA.match(tinta or ""):
			leg[rel] = tinta
	if not lista:
		return 0
	coada.update(pachete=lista, legaturi=leg)
	coada["feluri"] = dict(coada.get("feluri") or {}, **dict(lista))
	coada.setdefault("incercari", 0)
	coada.setdefault("boot", "")
	for k in ("puse", "lipsa", "nereusite", "ipk_lipsa"):
		coada.setdefault(k, [])
	alte = [f for f in list(coada.get("config_alte") or []) + list(fisiere_config or [])
		if isinstance(f, str) and TIPAR_CONFIG_ALTE.match(f) and ".." not in f.split("/")]
	if alte:
		coada["config_alte"] = sorted(set(alte))
	if any(f in (FEL_ACCES, FEL_ACCES_INTREBARE) for _n, f in lista):
		_pastreaza_config(rad, coada.get("config_alte") or ())
	_scrie_json(os.path.join(dosar(rad), COADA), coada)
	return noi


def _pastreaza_config(rad, alte=()):
	"""etc/tuxbox/config -> DOSAR_CONFIG, file by file, as-is (shutil.copyfile; nothing opened as text). `alte`:
	the other configuration files (root-relative paths, FAE1612S) -> DOSAR_CONFIG_ALTE."""
	try:
		os.remove(os.path.join(dosar(rad), SEMN_CONFIG))
	except OSError:
		pass
	tinta_alte = os.path.join(dosar(rad), DOSAR_CONFIG_ALTE)
	shutil.rmtree(tinta_alte, ignore_errors=True)
	for rel in alte:
		c = _c(rad, rel)
		if os.path.isfile(c) and not os.path.islink(c):
			t = os.path.join(tinta_alte, *rel.split("/"))
			os.makedirs(os.path.dirname(t), exist_ok=True)
			shutil.copyfile(c, t)
			shutil.copymode(c, t)
	sursa = _c(rad, CONFIG_ACCES)
	tinta = os.path.join(dosar(rad), DOSAR_CONFIG)
	shutil.rmtree(tinta, ignore_errors=True)
	if not os.path.isdir(sursa) or os.path.islink(sursa):
		return 0
	n = 0
	for d, dosare, fisiere in os.walk(sursa):
		dosare[:] = [x for x in dosare if not os.path.islink(os.path.join(d, x))]
		rel = os.path.relpath(d, sursa)
		for f in fisiere:
			c = os.path.join(d, f)
			if os.path.isfile(c) and not os.path.islink(c):
				t = os.path.join(tinta, rel, f)
				if not os.path.isdir(os.path.dirname(t)):
					os.makedirs(os.path.dirname(t))
				shutil.copyfile(c, t)
				shutil.copymode(c, t)
				n += 1
	return n


def _pune_config_inapoi(rad, semne=None):
	"""DOSAR_CONFIG -> etc/tuxbox/config, overwriting what the installation wrote (only files that differ, compared byte-by-byte
	by filecmp, without interpretation; `semne`: files whose stat did not change are not read). Returns the number of files placed."""
	import filecmp
	n = 0
	for sursa, tinta in ((os.path.join(dosar(rad), DOSAR_CONFIG), _c(rad, CONFIG_ACCES)),
			(os.path.join(dosar(rad), DOSAR_CONFIG_ALTE), _c(rad, ""))):
		n += _pune_dosar_inapoi(sursa, tinta, filecmp, semne)
	return n


def _pune_dosar_inapoi(sursa, tinta, filecmp, semne=None):
	n = 0
	for d, _dosare, fisiere in os.walk(sursa):
		rel = os.path.relpath(d, sursa)
		for f in fisiere:
			c = os.path.join(d, f)
			t = os.path.normpath(os.path.join(tinta, rel, f))
			if os.path.islink(t):
				continue
			if semne and t in semne and os.path.isfile(t) and _semn_fisier(t) == semne[t]:
				continue
			if os.path.isfile(t) and filecmp.cmp(c, t, shallow=False):
				continue
			if not os.path.isdir(os.path.dirname(t)):
				os.makedirs(os.path.dirname(t))
			nou = t + ".hds-nou"
			shutil.copyfile(c, nou)
			shutil.copymode(c, nou)
			os.replace(nou, t)
			n += 1
	return n


def _semn_fisier(cale):
	s = os.lstat(cale)
	return s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns, s.st_mode


class ConfigurariPastrate(object):
	"""ACM2212A (looked for after AS1301): around each package install the module configuration of NOW is kept and put back, not
	the one of the settings copy. The queue can wait (no network, a package the feed does not have yet) and the person goes
	on editing meanwhile: a reader added after the restore was lost at the next start of the interface, and removed folders
	came back. The state of the copy is used only when an install was cut short. A module that is already installed gets
	nothing back: the feed packages and the import never write over a configuration that exists."""

	def __init__(self, rad):
		self.rad = rad
		self.puse = 0
		self.semne = {}
		self.netinute = set()   # flash full: tried again before the next package
		self.semn = os.path.join(dosar(rad), SEMN_CONFIG)
		self.perechi = [p for p in ((os.path.join(dosar(rad), DOSAR_CONFIG), _c(rad, CONFIG_ACCES)),
			(os.path.join(dosar(rad), DOSAR_CONFIG_ALTE), _c(rad, ""))) if os.path.isdir(p[0])]
		if os.path.exists(self.semn):
			self._inapoi()

	def _tine(self, sursa, cale, rel):
		"""current file -> kept folder, only when it changed since the last look"""
		import filecmp
		try:
			semn = _semn_fisier(cale)
			if self.semne.get(cale) == semn and cale not in self.netinute:
				return
			self.semne[cale] = semn   # also when it cannot be kept: untouched by the install = never replaced
			self.netinute.add(cale)
			t = os.path.join(sursa, rel)
			if not os.path.isfile(t) or not filecmp.cmp(cale, t, shallow=False):
				os.makedirs(os.path.dirname(t), exist_ok=True)
				shutil.copyfile(cale, t + ".hds-nou")
				os.replace(t + ".hds-nou", t)
			shutil.copymode(cale, t)
			self.netinute.discard(cale)
		except OSError as eroare:
			_jurnal("configurarea de acum: %s" % eroare.__class__.__name__)

	def _acum(self):
		for sursa, tinta in self.perechi:
			if tinta == _c(self.rad, CONFIG_ACCES):
				if not os.path.isdir(tinta) or os.path.islink(tinta):
					continue
				for d, dosare, fisiere in os.walk(tinta):
					dosare[:] = [x for x in dosare if not os.path.islink(os.path.join(d, x))]
					for f in fisiere:
						c = os.path.join(d, f)
						if os.path.isfile(c) and not os.path.islink(c):
							self._tine(sursa, c, os.path.relpath(c, tinta))
			for d, _dosare, fisiere in os.walk(sursa):
				for f in fisiere:
					rel = os.path.relpath(os.path.join(d, f), sursa)
					c = os.path.join(tinta, rel)
					if not os.path.isfile(c) or os.path.islink(c):
						os.remove(os.path.join(d, f))   # removed by the person since then
					elif tinta != _c(self.rad, CONFIG_ACCES):
						self._tine(sursa, c, rel)

	def _inapoi(self):
		self.puse += _pune_config_inapoi(self.rad, self.semne)
		try:
			os.remove(self.semn)
		except OSError:
			pass

	def ruleaza(self, lucru):
		"""lucru() installs a package; what it writes over the person's files does not stay"""
		if not self.perechi:
			return lucru()
		self._acum()
		try:
			with open(self.semn, "w"):
				pass
		except OSError as eroare:
			_jurnal("semnul configurarii: %s" % eroare.__class__.__name__)
		try:
			return lucru()
		finally:
			self._inapoi()


TIPAR_SCRIPT_PACHET = re.compile(r"^/?etc/init\.d/([A-Za-z][A-Za-z0-9_-]{0,31})\.([A-Za-z0-9][A-Za-z0-9._+-]{0,63})$")
SUFIX_GOL = "None"

# Common with manual selection; only disk operations on worker threads.
_ZAVOR_ALEGERI = threading.RLock()
_ALEGERI = {}


def _semn_alegere(cale):
	try:
		tinta = os.readlink(cale) if os.path.islink(cale) else ""
		try:
			s = os.lstat(cale)
			semn = (s.st_dev, s.st_ino, s.st_mtime_ns)
		except OSError:
			semn = None
		return tinta, semn, _ALEGERI.get(os.path.abspath(cale), 0)
	except OSError:
		return None, None, _ALEGERI.get(os.path.abspath(cale), 0)


def _alegeri_acum(rad, legaturi):
	"""Snapshot before opkg; includes types absent from old backup."""
	with _ZAVOR_ALEGERI:
		relative = {r for r in (legaturi or {}) if TIPAR_LEGATURA.match(r)}
		try:
			relative.update("etc/init.d/" + n for n in os.listdir(_c(rad, "etc/init.d"))
				if TIPAR_LEGATURA.match("etc/init.d/" + n) and os.path.islink(_c(rad, "etc/init.d/" + n))
				and os.path.basename(os.readlink(_c(rad, "etc/init.d/" + n))).startswith(n + "."))
		except OSError:
			pass
		return {_c(rad, r): _semn_alegere(_c(rad, r)) for r in relative}


def _pastreaza_alegerea(cale, alegeri, tinta=None):
	if alegeri is None:
		return False
	# Caller holds lock until after atomic replacement.
	acum = _semn_alegere(cale)
	if cale in alegeri and acum != alegeri[cale]:
		return True
	if _ALEGERI.get(os.path.abspath(cale), 0):
		return True
	ales = acum[0] or ""
	if ales.endswith("." + SUFIX_GOL) and os.path.basename(os.path.dirname(cale)) == "init.d":
		try:
			from Components.HdsModuleAcces import SEMN_NICIUNUL
		except ImportError:
			from HdsModuleAcces import SEMN_NICIUNUL
		rad = os.path.dirname(os.path.dirname(os.path.dirname(cale)))
		if os.path.exists(_c(rad, SEMN_NICIUNUL.lstrip("/") + os.path.basename(cale))):
			return True
	return bool(ales and not ales.endswith("." + SUFIX_GOL)
		and ales != tinta and os.path.isfile(os.path.join(os.path.dirname(cale), os.path.basename(ales))))


def alege_scriptul(rad, pachet, alegeri=None):
	"""0.7.6 (RSC): chosen link of type (etc/init.d/<type>) to script <type>.<x> of package just placed, only when type doesn't
	have a chosen script that exists (missing, empty spot <type>.None or a script that no longer exists): a module placed
	from feed under our name has a different script than the one in backup, and package doesn't choose itself. Returns how
	many links placed."""
	n = 0
	try:
		with open(_c(rad, "var/lib/opkg/info/%s.list" % pachet), "r", encoding="utf-8", errors="replace") as f:
			randuri = f.read(256 * 1024).splitlines()
	except (OSError, IOError):
		return 0
	for rand in randuri:
		m = TIPAR_SCRIPT_PACHET.match(rand.split("\t", 1)[0].strip())
		if not m or m.group(2) == SUFIX_GOL or not os.path.isfile(_c(rad, "etc/init.d/%s.%s" % m.groups())):
			continue
		cale = _c(rad, "etc/init.d/" + m.group(1))
		with _ZAVOR_ALEGERI:
			if _pastreaza_alegerea(cale, alegeri):
				continue
			n += _alege_scriptul_la_scriere(rad, cale, m)
	return n


def _alege_scriptul_la_scriere(rad, cale, m):
	"""Under lock: verification and writing are the same operation."""
	try:
		if os.path.lexists(cale) and not os.path.islink(cale):
			return 0
		tinta = os.readlink(cale) if os.path.islink(cale) else ""
		if tinta and not tinta.endswith("." + SUFIX_GOL) and os.path.isfile(_c(rad, "etc/init.d/" + os.path.basename(tinta))):
			return 0
		nou = cale + ".hds-nou"
		if os.path.lexists(nou):
			os.remove(nou)
		os.symlink("%s.%s" % m.groups(), nou)
		os.replace(nou, cale)
		return 1
	except (OSError, NotImplementedError, AttributeError):
		return 0


def _pune_legaturile(rad, legaturi, alegeri=None):
	"""Chosen links restored. Chosen link of a type (etc/init.d/<type>) only to a script that exists now: a
	package that didn't install (not in feed, or its script has a different name here) doesn't leave a link
	to nothing, and previous choice remains."""
	n = 0
	for rel, tinta in sorted((legaturi or {}).items()):
		if not TIPAR_LEGATURA.match(rel) or not TIPAR_TINTA.match(tinta or ""):
			continue
		if rel.startswith("etc/init.d/") and not os.path.isfile(_c(rad, "etc/init.d/" + os.path.basename(tinta))):
			continue
		cale = _c(rad, rel)
		with _ZAVOR_ALEGERI:
			if _pastreaza_alegerea(cale, alegeri, tinta):
				continue
			n += _pune_legatura_la_scriere(cale, tinta)
	return n


def _pune_legatura_la_scriere(cale, tinta):
	"""Atomic replacement under the same lock as manual selection."""
	try:
		if os.path.lexists(cale) and not os.path.islink(cale):
			return 0
		if os.path.islink(cale) and os.readlink(cale) == tinta:
			return 0
		nou = cale + ".hds-nou"
		if os.path.lexists(nou):
			os.remove(nou)
		os.symlink(tinta, nou)
		os.replace(nou, cale)
		return 1
	except (OSError, NotImplementedError, AttributeError):
		return 0


# ---------------------------------------------------------------- work (on a separate thread, after interface startup)

def _opkg(rad, opkg):
	if opkg:
		return list(opkg)
	cale = os.environ.get("HDS_OPKG") or _c(rad, "usr/bin/opkg")
	return [cale] if os.path.isfile(cale) else None


def _cu_lista(comanda, ruleaza, rad="/"):
	"""COR2412A: each opkg started here, on a worker, works on a list beside the good one; everything is on the disk before the queue
	(written with fsync) and the message say that the package is there (HdsPachete.cu_lista)"""
	try:
		from Components.HdsPachete import cu_lista
	except ImportError:
		from HdsPachete import cu_lista
	return cu_lista(comanda, ruleaza, rad)


def _ruleaza(comanda, termen):
	def ruleaza(comanda):
		try:
			return subprocess.run(comanda, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=termen).returncode
		except Exception:
			return -1
	return _cu_lista(comanda, ruleaza)


def _copie():
	try:
		from Components import HdsCopieSetari as C
	except ImportError:
		import HdsCopieSetari as C
	return C


_TVHUB = "enigma2-plugin-subscription-tvhub"
_LIBCURL = "libcurl4"


def _restaurat(nume, prezente):
	return nume in prezente and (nume != _TVHUB or _LIBCURL in prezente)


def _cerute(nume, prezente):
	"""TVHub 0.1.321 needs libcurl.so.4 but its package has no Depends field."""
	if _TVHUB not in nume:
		return nume
	return list(dict.fromkeys(n for n in [_LIBCURL] + nume if n not in prezente))


def _reinstaleaza_plugin(rad, nume, comanda, disponibile, actualizat, ultima, acum):
	"""User data comes after installation, including when extension already exists."""
	try:
		instalat = nume in acum
		C = _copie()
		# from a copy on another image base, the package comes first from the feed (made for the current base); .ipk saved
		# only when the feed doesn't have it, and only if it doesn't have programs made for the old base (ipk_din_copie)
		din_feed = nume in disponibile and getattr(C, "pluginuri_de_pe_alta_baza", lambda _r: False)(rad)
		local = None if instalat or din_feed else getattr(C, "ipk_din_copie", lambda _r, _n: None)(rad, nume)
		if not instalat and not local and nume not in disponibile:
			return ("lipsa" if actualizat else "nereusite" if ultima else "amanat"), False
		schimbat = not _restaurat(nume, acum)
		if schimbat:
			# Resolve by package identity before substituting the saved IPK path.
			cerute = [local if local and n == nume else n for n in _cerute([nume], acum)]
			if comanda is None or _ruleaza(comanda + ["install"] + cerute, TERMEN_INSTALARE_S) != 0:
				return ("nereusite" if ultima else "amanat"), False
			if nume == _TVHUB and not _restaurat(nume, instalate(rad)):
				return ("nereusite" if ultima else "amanat"), False
		n = getattr(C, "pune_date_plugin", lambda _r, _n: 0)(rad, nume)
		return "gata", schimbat or bool(n)
	except Exception as eroare:
		_jurnal("datele extensiei %s: %s" % (nume, eroare.__class__.__name__))
		return ("nereusite" if ultima else "amanat"), False


def lucreaza(rad="/", opkg=None, porneste_modulul=None):
	"""Process queue. Returns None (nothing to do), {"status": "postponed"} (no network or opkg busy: retry at
	next boot) or final result {"status": "done", "installed", "missing", "failed", "access", "plugins"} (written
	also in RESULT, for message; queue and config backup are deleted)."""
	rad = rad or "/"
	cale = os.path.join(dosar(rad), COADA)
	coada = citeste(rad)
	if not coada or (not coada.get("pachete") and coada.get("exact") is None):
		return None
	alegeri = _alegeri_acum(rad, coada.get("legaturi"))
	comanda = _opkg(rad, opkg)
	removed, not_removed = [], []
	if coada.get('exact') is not None:
		wanted = coada['exact']
		if not isinstance(wanted, list) or len(wanted) > MAX_PACHETE or not all(_policy().removable(n) for n in wanted):
			raise ValueError('invalid plugin selection')
		if comanda is None:
			return {'stare': 'amanat'}
		for name in _policy().extras(coada['exact'], instalate(rad)):
			code = _ruleaza(comanda + ['remove', name], TERMEN_INSTALARE_S)
			if code == 0 and name not in instalate(rad):
				removed.append(name)
			else:
				not_removed.append(name)
	boot = _boot_id(rad)
	if boot != coada.get("boot") or not boot:
		coada["incercari"] = int(coada.get("incercari") or 0) + 1
		coada["boot"] = boot
	_scrie_json(cale, coada)
	ultima = coada["incercari"] >= MAX_INCERCARI
	coada.setdefault("ipk_lipsa", [])
	coada.setdefault("feluri", dict(coada["pachete"]))
	actualizat = comanda is not None and _ruleaza(comanda + _argumenteUpdate(rad), TERMEN_UPDATE_S) == 0
	disponibile = _in_liste(rad)
	acum = instalate(rad)
	pachete = sorted(coada.get("pachete", []), key=lambda p: {FEL_DEPENDINTA: 0, FEL_ACCES: 1}.get(p[1], 2))
	config = ConfigurariPastrate(rad)
	amanate = []
	acces_puse = 0
	acces_noi = []
	dependinte_noi = 0
	for nume, fel in pachete:
		if fel == FEL_DEPENDINTA:
			# CPS0612A: exact name, from feed; "missing" only after a list brought now.
			for k in ("dependinte_puse", "dependinte_lipsa", "dependinte_nereusite"):
				coada.setdefault(k, [])
			if nume in acum:
				pass
			elif nume not in disponibile:
				if actualizat:
					coada["dependinte_lipsa"].append(nume)
				elif ultima:
					coada["dependinte_nereusite"].append(nume)
				else:
					amanate.append([nume, fel])
			elif comanda is not None and config.ruleaza(
					lambda: _ruleaza(comanda + ["install", nume], TERMEN_INSTALARE_S)) == 0:
				_jurnal("biblioteca modulelor de acces pusa din feed: %s" % nume)
				coada["dependinte_puse"].append(nume)
				dependinte_noi += 1
			elif ultima:
				coada["dependinte_nereusite"].append(nume)
			else:
				amanate.append([nume, fel])
		elif fel == FEL_ACCES_INTREBARE:
			# only the prompt (res["acces_de_pus"]), when the module is not on the receiver and the feed has it;
			# any package of the same module already installed arrives (the copy only knew the configurations, not the package)
			tinta = pachet_din_feed(nume, acum) or tinta_acces(nume, acum, disponibile)
			if tinta in acum:
				pass
			elif tinta in disponibile:
				coada.setdefault("de_intrebat", [])
				if nume not in coada["de_intrebat"]:
					coada["de_intrebat"].append(nume)
			elif not actualizat and not ultima:
				amanate.append([nume, fel])
		elif fel == FEL_PLUGIN:
			stare, schimbat = config.ruleaza(
				lambda: _reinstaleaza_plugin(rad, nume, comanda, disponibile, actualizat, ultima, acum))
			if stare == "gata":
				if schimbat and nume not in coada["puse"]:
					coada["puse"].append(nume)
			elif stare == "amanat":
				amanate.append([nume, fel])
			else:
				if nume not in coada[stare]:
					coada[stare].append(nume)
				if stare == "lipsa" and nume not in coada["ipk_lipsa"]:
					coada["ipk_lipsa"].append(nume)
		elif tinta_acces(nume, acum, disponibile) in acum:
			acces_puse += 1
		elif tinta_acces(nume, acum, disponibile) not in disponibile:
			# "does not exist" only after a list brought now; otherwise it might be a network issue.
			if actualizat:
				coada["lipsa"].append(nume)
			elif ultima:
				coada["nereusite"].append(nume)
			else:
				amanate.append([nume, fel])
		elif comanda is not None and config.ruleaza(lambda: _ruleaza(
				comanda + ["install", tinta_acces(nume, acum, disponibile)], TERMEN_INSTALARE_S)) == 0:
			tinta = tinta_acces(nume, acum, disponibile)
			if tinta != nume:
				_jurnal("modulul de acces din copie %s: pus din feed ca %s" % (nume, tinta))
				coada.setdefault("inlocuite", {})[nume] = tinta
			coada["puse"].append(tinta)
			acces_noi.append(tinta)
			acces_puse += 1
		elif ultima:
			coada["nereusite"].append(nume)
		else:
			amanate.append([nume, fel])
		coada["pachete"] = [p for p in coada["pachete"] if p[0] != nume]
		_scrie_json(cale, dict(coada, pachete=coada["pachete"] + amanate))
	if acces_puse or coada.get("legaturi"):
		try:
			n = config.puse
			m = _pune_legaturile(rad, coada.get("legaturi"), alegeri)
			m += sum(alege_scriptul(rad, x, alegeri) for x in acces_noi)
			_jurnal("modulele de acces: %d fisiere de configurare si %d legaturi puse din nou dupa instalare" % (n, m))
		except Exception as eroare:
			_jurnal("configurarile modulelor: %s" % eroare.__class__.__name__)
	if (acces_puse or dependinte_noi) and porneste_modulul is not None:
		try:
			porneste_modulul(rad)
		except Exception as eroare:
			_jurnal("pornirea modulului: %s" % eroare.__class__.__name__)
	if amanate:
		coada["pachete"] = amanate
		_scrie_json(cale, coada)
		_jurnal("raman %d pachete pentru pornirea urmatoare" % len(amanate))
		return {"stare": "amanat"}
	feluri = coada["feluri"]
	rez = {"stare": "gata", "puse": coada["puse"], "lipsa": coada["lipsa"], "nereusite": coada["nereusite"],
		"ipk_lipsa": coada["ipk_lipsa"],
		"pluginuri": [n for n in coada["puse"] if feluri.get(n) == FEL_PLUGIN], "cand": int(time.time()),
		"aratat": False}
	rez['sterse_exact'] = removed
	rez['nesterse_exact'] = not_removed
	# access modules from the copy that are not on the receiver: those that exist (or can exist) in the feed are set
	# to Yes (prompt on TV and button on web page, pune_modulele); those the feed does not have are only mentioned
	rez["acces_de_pus"] = [n for n in coada["nereusite"] if feluri.get(n) == FEL_ACCES] + [n for n in
		coada.get("de_intrebat") or [] if n not in coada["nereusite"]]
	rez["acces_lipsa"] = [n for n in coada["lipsa"] if feluri.get(n) == FEL_ACCES]
	if coada.get("inlocuite"):
		rez["inlocuite"] = coada["inlocuite"]
	for k in ("dependinte_puse", "dependinte_lipsa", "dependinte_nereusite"):
		if coada.get(k):
			rez[k] = coada[k]
	if coada.get("dependinte_lipsa") or coada.get("dependinte_nereusite"):
		_jurnal("bibliotecile modulelor de acces: nu exista in feed %s; nereusite %s" % (
			", ".join(coada.get("dependinte_lipsa") or []) or "-", ", ".join(coada.get("dependinte_nereusite") or []) or "-"))
	if rez["acces_de_pus"]:
		rez["legaturi"] = coada.get("legaturi") or {}
	_scrie_json(os.path.join(dosar(rad), REZULTAT), rez)
	try:
		os.remove(cale)
	except OSError:
		pass
	if not rez["acces_de_pus"]:
		# kept configurations remain for Yes: installation then places them again over what package writes.
		shutil.rmtree(os.path.join(dosar(rad), DOSAR_CONFIG), ignore_errors=True)
		shutil.rmtree(os.path.join(dosar(rad), DOSAR_CONFIG_ALTE), ignore_errors=True)
	_jurnal("gata: puse %d, nu exista pentru imaginea aceasta %d, nereusite %d" % (len(rez["puse"]), len(rez["lipsa"]),
		len(rez["nereusite"])))
	return rez


def _scurt(nume):
	"""Displayed name: without enigma2-plugin-<category>-."""
	if nume.startswith(PREFIX_PLUGIN):
		rest = nume[len(PREFIX_PLUGIN):]
		return rest.split("-", 1)[1] if "-" in rest else rest
	return nume


def nota_coada(rad="/"):
	"""Note in restore message when queue has something; "" otherwise."""
	return _("Pluginurile și modulele de acces se pun din nou din internet sau din copie, cu setările lor.") if citeste(rad) else ""


def randuri_mesaj(rez):
	"""One row for each result type, with its type: [(success / warning / error, text)]."""
	randuri = []
	if rez.get('sterse_exact'):
		randuri.append(('succes', _('Extra optional plugins removed: %s.') % ', '.join(rez['sterse_exact'])))
	if rez.get('nesterse_exact'):
		randuri.append(('avertisment', _('These plugins could not be removed; package dependencies remain protected: %s.') % ', '.join(rez['nesterse_exact'])))
	acces_lipsa = set(rez.get("acces_lipsa") or [])
	acces_de_pus = set(rez.get("acces_de_pus") or [])
	lipsa = [n for n in rez.get("lipsa") or [] if n not in acces_lipsa]
	nereusite = [n for n in rez.get("nereusite") or [] if n not in acces_de_pus]
	if rez.get("puse"):
		randuri.append(("succes", _("Pluginurile din copia setărilor, puse din nou: %s.") % ", ".join(_scurt(n) for n in rez["puse"])))
	if acces_de_pus:
		randuri.append(("eroare", _("Modulul de acces din copie nu e instalat încă: %s.") % ", ".join(
			_scurt(n) for n in rez["acces_de_pus"])))
	if acces_lipsa:
		randuri.append(("avertisment", _("Modulul de acces din copie nu există pentru imaginea aceasta: %s. Setările lui au "
			"rămas pe receptor.") % ", ".join(_scurt(n) for n in rez["acces_lipsa"])))
	if lipsa:
		randuri.append(("avertisment", _("Nu există încă pentru imaginea aceasta: %s.") % ", ".join(_scurt(n) for n in lipsa)))
	if rez.get("ipk_lipsa"):
		randuri.append(("avertisment", _("Lipsește și fișierul .ipk din copie pentru: %s.") % ", ".join(_scurt(n) for n in rez["ipk_lipsa"])))
	if nereusite:
		randuri.append(("eroare", _("Nu s-au putut instala acum: %s.") % ", ".join(_scurt(n) for n in nereusite)))
	return randuri


# ---------------------------------------------------------------- access modules from the copy, set to Yes (0.7.6, RSC)

def module_de_pus(rad="/"):
	"""Access modules from backup that could not be installed (reinstallation finished without them, but feed might have them):
	name from backup; [] otherwise."""
	rez = _citeste_json(os.path.join(dosar(rad), REZULTAT)) or {}
	return [n for n in rez.get("acces_de_pus") or [] if isinstance(n, str) and TIPAR_PACHET.match(n)]


def intrebare_module(nume):
	"""Prompt on TV and web page for modules in `nume`; "" if none."""
	if not nume:
		return ""
	scurte = ", ".join(_scurt(n) for n in nume)
	if len(nume) == 1:
		return _("Modulul %s din copie nu e instalat. Îl pun acum?") % scurte
	return _("Modulele %s din copie nu sunt instalate. Le pun acum?") % scurte


def pune_modulele(rad="/", opkg=None, porneste_modulul=None):
	"""Yes response: opkg update, then each module from module_de_pus from the feed (same name or ours, tinta_acces), saved
	configurations restored over what the installation wrote, selected links and module started. The result of the
	reinstallation is updated (TV and web page read the same file). Returns {"placed", "failed", "missing"} (names
	from copy; for placed, the name of the placed package)."""
	rad = rad or "/"
	cale_rez = os.path.join(dosar(rad), REZULTAT)
	rez = _citeste_json(cale_rez) or {}
	de_pus = module_de_pus(rad)
	r = {"puse": [], "nereusite": [], "lipsa": []}
	if not de_pus:
		return r
	alegeri = _alegeri_acum(rad, rez.get("legaturi"))
	comanda = _opkg(rad, opkg)
	actualizat = comanda is not None and _ruleaza(comanda + _argumenteUpdate(rad), TERMEN_UPDATE_S) == 0
	disponibile = _in_liste(rad)
	acum = instalate(rad)
	inlocuite = dict(rez.get("inlocuite") or {})
	config = ConfigurariPastrate(rad)
	for nume in de_pus:
		tinta = tinta_acces(nume, acum, disponibile)
		if tinta in acum:
			r["puse"].append(tinta)
		elif tinta not in disponibile:
			r["lipsa" if actualizat else "nereusite"].append(nume)
			continue
		elif comanda is not None and config.ruleaza(
				lambda: _ruleaza(comanda + ["install", tinta], TERMEN_INSTALARE_S)) == 0:
			r["puse"].append(tinta)
		else:
			r["nereusite"].append(nume)
			continue
		if tinta != nume:
			inlocuite[nume] = tinta
	if r["puse"]:
		with _ZAVOR_ALEGERI:
			r["alegere_pastrata"] = any(_pastreaza_alegerea(c, alegeri,
				(rez.get("legaturi") or {}).get(os.path.relpath(c, rad).replace(os.sep, "/"))) for c in alegeri
				if os.path.dirname(c) == _c(rad, "etc/init.d"))
		try:
			n = config.puse
			m = _pune_legaturile(rad, rez.get("legaturi"), alegeri)
			m += sum(alege_scriptul(rad, x, alegeri) for x in r["puse"])
			_jurnal("modulele de acces puse la cerere: %s; %d fisiere de configurare si %d legaturi puse din nou" % (
				", ".join(r["puse"]), n, m))
		except Exception as eroare:
			_jurnal("configurarile modulelor: %s" % eroare.__class__.__name__)
		if porneste_modulul is not None and not r["alegere_pastrata"]:
			try:
				porneste_modulul(rad)
			except Exception as eroare:
				_jurnal("pornirea modulului: %s" % eroare.__class__.__name__)
	rez["puse"] = list(rez.get("puse") or []) + [n for n in r["puse"] if n not in (rez.get("puse") or [])]
	rez["nereusite"] = [n for n in rez.get("nereusite") or [] if n not in de_pus] + r["nereusite"]
	rez["lipsa"] = list(rez.get("lipsa") or []) + r["lipsa"]
	rez["acces_lipsa"] = list(rez.get("acces_lipsa") or []) + r["lipsa"]
	rez["acces_de_pus"] = r["nereusite"]
	if inlocuite:
		rez["inlocuite"] = inlocuite
	rez["raspuns"] = "" if r["nereusite"] else "da"
	if not r["nereusite"]:
		rez.pop("legaturi", None)
		shutil.rmtree(os.path.join(dosar(rad), DOSAR_CONFIG), ignore_errors=True)
		shutil.rmtree(os.path.join(dosar(rad), DOSAR_CONFIG_ALTE), ignore_errors=True)
	_scrie_json(cale_rez, rez)
	_jurnal("modulele din copie la cerere: puse %d, nu exista %d, nereusite %d" % (len(r["puse"]), len(r["lipsa"]),
		len(r["nereusite"])))
	return r


def mesaj_module(r):
	"""Text after Yes (TV and web page)."""
	randuri = []
	if r.get("mesaj"):
		return r["mesaj"]
	if r.get("puse"):
		text = (_("Modulul de acces e instalat: %s. Alegerea ta a rămas păstrată.") if r.get("alegere_pastrata") else
			_("Modulul de acces e pus și pornit: %s."))
		randuri.append(text % ", ".join(_scurt(n) for n in r["puse"]))
	if r.get("lipsa"):
		randuri.append(_("Modulul de acces din copie nu există pentru imaginea aceasta: %s. Setările lui au rămas pe "
			"receptor.") % ", ".join(_scurt(n) for n in r["lipsa"]))
	if r.get("nereusite"):
		randuri.append(_("Modulul %s nu s-a putut instala acum (fără internet sau feedul nu răspunde). Te întreb din nou la "
			"următoarea pornire.") % ", ".join(_scurt(n) for n in r["nereusite"]))
	return "\n".join(randuri)


def refuza_modulele(rad="/"):
	"""No answer: TV no longer asks; web page keeps button."""
	cale_rez = os.path.join(dosar(rad), REZULTAT)
	rez = _citeste_json(cale_rez)
	if rez and rez.get("acces_de_pus"):
		rez["raspuns"] = "nu"
		_scrie_json(cale_rez, rez)


def de_intrebat(rad="/"):
	"""Modules to ask now on TV: those to install, if user didn't say No and we didn't ask at this
	receiver boot; [] otherwise."""
	rez = _citeste_json(os.path.join(dosar(rad), REZULTAT)) or {}
	if rez.get("raspuns") == "nu" or (rez.get("intrebat") and rez.get("intrebat") == _boot_id(rad)):
		return []
	return module_de_pus(rad)


_MODULE = []
_CITIRE_MODULE = []
_CACHE_MODULE = {"nume": [], "mesaj": "", "eroare": False, "cand": 0}
_GENERATIE_MODULE = 0
_ULTIM_MODULE = None


def _citeste_starea_modulelor():
	nume = module_de_pus("/")
	rez = _citeste_json(os.path.join(dosar("/"), REZULTAT)) or {}
	text, eroare = mesaj(rez) if nume else "", False
	if _ULTIM_MODULE and _ULTIM_MODULE[0] == tuple(nume):
		text, eroare = _ULTIM_MODULE[1:]
	return {"nume": nume, "mesaj": text, "eroare": eroare, "cand": time.monotonic()}


def stare_module_pe_fir():
	"""Interface receives a snapshot; disk read only on worker thread."""
	try:
		import enigma
	except ImportError:
		# Consumer without Enigma2 interface (local tools).
		return _citeste_starea_modulelor()
	if not _CITIRE_MODULE and not _MODULE and time.monotonic() - _CACHE_MODULE["cand"] >= 1:
		from Components.HdsImportSurse import Lucrare
		generatie = _GENERATIE_MODULE
		_CITIRE_MODULE.append(None)
		def gata(st, eroare):
			del _CITIRE_MODULE[:]
			if not _MODULE and generatie == _GENERATIE_MODULE:
				if eroare:
					_CACHE_MODULE.update(mesaj=_("Starea modulelor din copie nu se poate citi acum. Copia a rămas păstrată."),
						eroare=True, cand=time.monotonic())
				else:
					_CACHE_MODULE.update(st)
		try:
			l = Lucrare(_citeste_starea_modulelor, gata)
			if _CITIRE_MODULE:
				_CITIRE_MODULE[0] = l
		except Exception:
			del _CITIRE_MODULE[:]
			_CACHE_MODULE.update(mesaj=_("Starea modulelor din copie nu se poate citi acum. Copia a rămas păstrată."),
				eroare=True, cand=time.monotonic())
	return dict(_CACHE_MODULE, nume=list(_CACHE_MODULE["nume"]))


def _alt_modul_ales():
	"""Only metadata and links, on worker thread, before opkg."""
	rez = _citeste_json(os.path.join(dosar("/"), REZULTAT)) or {}
	with _ZAVOR_ALEGERI:
		for rel, tinta in (rez.get("legaturi") or {}).items():
			if not TIPAR_LEGATURA.match(rel) or not rel.startswith("etc/init.d/"):
				continue
			cale = _c("/", rel)
			if not os.path.islink(cale):
				continue
			ales = os.path.basename(os.readlink(cale))
			if ales != os.path.basename(tinta) and not ales.endswith("." + SUFIX_GOL) \
					and os.path.isfile(_c("/", "etc/init.d/" + ales)):
				return True
	return False


def module_in_lucru():
	return bool(_MODULE)


def porneste_modulele(la_sfarsit=None):
	"""pune_modulele on a separate thread (opkg can take minutes), from the TV prompt or web page; at the end,
	a window on the TV with mesaj_module and la_sfarsit(r). False if already working."""
	global _GENERATIE_MODULE
	if _MODULE:
		return False
	from Components.HdsCopieSetari import _porneste_modulul
	from Components.HdsImportSurse import Lucrare

	def gata(r, eroare):
		global _ULTIM_MODULE
		del _MODULE[:]
		if eroare:
			_jurnal("modulele la cerere s-au oprit")
			r = {"puse": [], "lipsa": [], "nereusite": list(_CACHE_MODULE["nume"]),
				"mesaj": _("Modulul nu s-a putut porni acum. Încearcă din nou."), "eroare": True}
		else:
			r, st = r
			_CACHE_MODULE.update(st)
		text = mesaj_module(r or {})
		_ULTIM_MODULE = (tuple(_CACHE_MODULE["nume"]), text,
			bool(r.get("nereusite") or r.get("lipsa") or r.get("eroare")))
		_CACHE_MODULE.update(mesaj=text, eroare=_ULTIM_MODULE[2], cand=time.monotonic())
		if text:
			from Tools import Notifications
			from Screens.MessageBox import MessageBox
			Notifications.AddPopup(text, MessageBox.TYPE_ERROR if _ULTIM_MODULE[2] else MessageBox.TYPE_INFO,
				20, "HdsReinstalareModule", titlu=_("Copia setărilor"))
		if la_sfarsit is not None:
			la_sfarsit(r)
	def lucru():
		if _alt_modul_ales():
			r = {"puse": [], "lipsa": [], "nereusite": [], "eroare": True,
				"mesaj": _("Ai ales deja alt modul. Instalarea din copie nu a pornit, ca să păstreze alegerea ta. Copia a rămas păstrată.")}
		else:
			r = pune_modulele("/", porneste_modulul=_porneste_modulul)
		return r, _citeste_starea_modulelor()
	_MODULE.append(None)
	_GENERATIE_MODULE += 1
	try:
		l = Lucrare(lucru, gata)
		if _MODULE:
			_MODULE[0] = l
	except Exception:
		del _MODULE[:]
		raise
	return True


def _intreaba_modulele(session, randuri=None):
	"""Yes prompt for modules in the copy (de_intrebat), without timeout; `randuri`: result rows to show
	below it, when they come in the same window."""
	nume = de_intrebat("/")
	if not nume:
		return
	cale_rez = os.path.join(dosar("/"), REZULTAT)
	rez = _citeste_json(cale_rez) or {}
	rez["intrebat"] = _boot_id("/")
	_scrie_json(cale_rez, rez)
	from Tools import Notifications
	from Screens.MessageBox import MessageBox

	def raspuns(da):
		if da:
			porneste_modulele()
		else:
			refuza_modulele("/")
	optiuni = {"titlu": _("Copia setărilor")}
	if randuri:
		optiuni["puncte"] = randuri
	Notifications.AddNotificationWithCallback(raspuns, MessageBox, intrebare_module(nume), type=MessageBox.TYPE_YESNO,
		default=True, **optiuni)


def mesaj(rez):
	"""Short text on screen after work; empty when nothing to say."""
	return "\n".join(t for _f, t in randuri_mesaj(rez))


def fereastra(rez, nota=None):
	"""What MessageBox receives after reinstallation: rows, without paragraph, and window type is the worst of them."""
	randuri = randuri_mesaj(rez)
	felurile = [f for f, _t in randuri]
	fel = "eroare" if "eroare" in felurile else "avertisment" if "avertisment" in felurile else "succes"
	# nota (the restart that follows) comes first: a long list goes on several pages (RET2212)
	return {"text": nota or "", "titlu": _("Copia setărilor"), "fel": fel, "puncte": randuri}


# ---------------------------------------------------------------- on receiver

_VII = []


def porneste(session, rezultat_copie=None):
	"""From HdsCopieSetari.start: after INTARZIERE_S (network and external feed written by mytest.py), work on a
	separate thread; nothing if the restore just requested a reboot for the network (queue waits for next boot)."""
	if rezultat_copie and rezultat_copie.get("repornire") == "ceruta":
		return
	_arata(session)
	if not citeste() or _VII:
		return
	from enigma import eTimer
	ceas = eTimer()

	def incepe():
		from Components.HdsCopieSetari import _porneste_modulul
		from Components.HdsImportSurse import Lucrare
		_VII.append(Lucrare(lambda: lucreaza("/", porneste_modulul=_porneste_modulul),
			lambda rez, eroare: _gata(session, rez, eroare)))
	try:
		ceas._legatura = ceas.timeout.connect(incepe)
	except AttributeError:
		ceas.callback.append(incepe)
	ceas.start(INTARZIERE_S * 1000, True)
	_VII.append(ceas)


def asteapta_pluginuri(rad):
	"""Both queues can queue new actions for the copied keys."""
	coada = citeste(rad) or {}
	if coada.get("exact") is not None or any(fel == FEL_PLUGIN for nume, fel in coada.get("pachete", [])):
		return True
	for lista in (_citeste_lista(_c(rad, PACHETE_COPIE)), _citeste_json(os.path.join(dosar(rad), COADA_PACHETE))):
		if lista and any(n.startswith(PREFIX_PLUGIN) for n in lista.get("pachete", [])):
			return True
	return False


def _gata(session, rez, eroare):
	del _VII[:]
	if eroare:
		_jurnal("lucrul s-a oprit: %s" % eroare)
		return
	if rez and rez.get("stare") == "gata" and _arata(session) is not False:
		_copie().verifica_taste_restaurate()


def _arata(session):
	"""Reinstallation result, once; then, as long as an access module from backup is not installed, Yes
	question (once per receiver boot, until successful Yes or No). When both come now: a single window,
	question with result rows under it."""
	try:
		intrebare_cu_randuri = _arata_rezultatul(session)
	except Exception as eroare:
		_jurnal("rezultatul: %s" % eroare.__class__.__name__)
		intrebare_cu_randuri = None
	if intrebare_cu_randuri is False:
		return False   # And key verification waits for plugin loading on restart.
	try:
		_intreaba_modulele(session, intrebare_cu_randuri)
	except Exception as eroare:
		_jurnal("intrebarea modulelor: %s" % eroare.__class__.__name__)


def _arata_rezultatul(session):
	"""Result window; returns its rows when module question takes them (single window), False when interface
	restarts, None otherwise."""
	cale = os.path.join(dosar("/"), REZULTAT)
	rez = _citeste_json(cale)
	if not rez or rez.get("aratat"):
		return None
	rez["aratat"] = True
	_scrie_json(cale, rez)
	repornire = False
	if rez.get("pluginuri"):
		try:
			from Components.HdsExtensiiLucru import reincarcaPluginuri
			repornire = reincarcaPluginuri()
		except Exception as eroare:
			_jurnal("reincarcarea pluginurilor: %s" % eroare.__class__.__name__)
	if not mesaj(rez):
		return None
	from Tools import Notifications
	from Screens.MessageBox import MessageBox
	if repornire:
		from Components import HdsRepornireHotarata
		HdsRepornireHotarata.anunta(session, 3, fereastra(rez, _("Interfața repornește o dată acum, ca pluginurile noi să se încarce.")))
		return False
	if de_intrebat("/"):
		# row "not installed yet" is said by the question itself.
		randul_modulului = randuri_mesaj({"acces_de_pus": rez.get("acces_de_pus") or []})
		return [x for x in randuri_mesaj(rez) if x not in randul_modulului]
	f = fereastra(rez)
	Notifications.AddPopup(f.pop("text"), MessageBox.TYPE_INFO, 20, "HdsReinstalare", **f)
	return None


def _argumenteUpdate(rad="/"):
	"""OPK1 (0.8.0): ['update'], or ['-f', <conf>, 'update'] when a dead foreign source is skipped (HdsSurseOpkg)"""
	try:
		try:
			from Components import HdsSurseOpkg
		except ImportError:
			import HdsSurseOpkg
		return HdsSurseOpkg.argumente_update(rad)
	except Exception as e:
		print("[HdsSurseOpkg] %r" % (e,))
		return ["update"]


# ---------------------------------------------------------------- packages from the copy (REI0712A, 07.12.2026)
# Why: test on .122 (SCR0712A, 07.12): after "New image from internet" on the bridge, the queue above received only user-installed
# plugins (enigma2-plugin-*, not Auto-Installed); any other user-installed package (tools, python libraries) and packages
# brought by updates (ffmpeg, hds-software-video and bridge video libraries) were missing on the new image. On .122, the 24
# Update brought them back (via hdsatelit-base), but only because the new image requires them; the rest was lost. The copy (HdsCopieSetari)
# puts the PACHETE_COPIE list in settings.tar.gz (lista_pachete_copie: packages installed with a time other than the image
# time, i.e., put by user or updates, with their dependencies, and those still waiting in the queue). The restore writes
# it to /etc/enigma2 like any file there, and the image's 0.8.0 from 27.11, which doesn't know about it: the list waits
# there for the first update with this code. At interface startup (porneste_pachete), this receiver's list becomes
# COADA_PACHETE, and what is missing and exists in the feed is installed automatically, without prompts (lucreaza_pachete):
#   - only when the image is at the feed level (PACHETE_IMAGINE do not have a newer version in the lists): otherwise, packages
#     from the feed, made for the new image, would install over the old one and bring an update in pieces outside the menu
#     (image plugins request enigma2-hdsatelit without a version, so the opkg plan shows nothing). The queue waits
#     for the menu update and resumes on subsequent startups;
#   - only packages whose opkg plan (install --noaction) installs only new packages, without startup packages: nothing updated,
#     downgraded, or removed from what is installed;
#   - never packages that write to startup partitions (TIPAR_PORNIRE, and as dependencies: kernel, bootloader, boot logo,
#     ofgwrite, image selection): we do not break the user's receiver; neither access modules (they have their own queue),
#     nor copy plugins (the queue above);
#   - only on the copy's receiver (same fingerprint and model, as settings and modules); on another, the list is cleared;
#   - before every opkg: no menu update and no other opkg in progress (otherwise it resumes on the next startup);
#     installation in batches of LOT_PACHETE, without a timeout (opkg stopped halfway leaves broken packages), and
#     only as long as REZERVA_LOC bytes remain free for the menu update;
#   - a package that fails during INCERCARI_PACHET installation or exits the queue; the queue closes ZILE_PACHETE days after
#     the copy or after PORNIRI_PACHETE boots; what is not in the feed after a successful opkg update exits
# the queue. The result stays in the log ("[HdsReinstalare] packages from copy: ...") and in REZULTAT_PACHETE; plugins put
# here load (and the interface restarts once, when requested), with the same window as the queue above.
PACHETE_COPIE = "etc/enigma2/hds-pachete-copie.json"
COADA_PACHETE = "pachete-copie.json"
REZULTAT_PACHETE = "pachete-copie-rezultat.json"
FORMAT_PACHETE = 1
MAX_PACHETE_COPIE = 2000
MAX_LISTA_OCTETI = 512 * 1024
ZILE_PACHETE = 45
PORNIRI_PACHETE = 30
INCERCARI_PACHET = 3
LOT_PACHETE = 10
REZERVA_LOC = 100 * 1024 * 1024
INTARZIERE_PACHETE_S = 150
REINCERCARE_PACHETE_S = 60
ORA_VALIDA = 1600000000
PACHETE_IMAGINE = ("enigma2-hdsatelit", "hdsatelit-base")
# HdsActualizari._NUME_PORNIRE startup names, plus kernel, kexec, and image selection; linux-firmware-*
# no (files in /lib/firmware, for user adapters)
TIPAR_PORNIRE = re.compile(r"^(?:kernel-image|kernel-vmlinux|kernel-devicetree|kernel-dtb|kernel-[0-9]|kernel$|u-?boot|"
	r"kexec-|ofgwrite|uimage|linux-(?!firmware))|bootloader|bootlogo|bootargs|-loader|fastboot|initrd|initramfs|multiboot|"
	r"startup|partition|recovery|flash|devicetree|-dtb$")
TIPAR_PLAN = re.compile(r"^(Upgrading|Downgrading|Removing|Installing)\s+(\S+)")
# CAN2212A: empty transitional packages of the image (0.8.0 had a file in them, now in no package); an extension that declares that
# it replaces them may take their place.
INLOCUIBILE = frozenset(("enigma2-hdsatelit-oaweather-compat",))


def _ora_imaginii(strofe):
	ore = {}
	for c in strofe:
		t = c.get("installed-time", "")
		ore[t] = ore.get(t, 0) + 1
	return max(ore, key=lambda t: ore[t]) if ore else ""


def _de_sarit(nume):
	"""Packages that the copy list never installs: access module packages, those that write to startup and the empty ones."""
	return bool(nume in INLOCUIBILE or rest_acces(nume) or familie_modul(nume) or TIPAR_INCEPUT_STRAIN.match(nume) or TIPAR_PORNIRE.search(nume))


def _din_coada(rad, acum):
	"""Packages still waiting in COADA_PACHETE (unexpired): enter the next copy as well, so a new image written in the
	meantime does not lose them."""
	coada = _citeste_json(os.path.join(dosar(rad), COADA_PACHETE)) or {}
	try:
		creat = int(coada.get("creat") or 0)
	except (TypeError, ValueError):
		creat = 0
	if not coada or acum - creat > ZILE_PACHETE * 86400:
		return []
	return [n for n in coada.get("pachete") or [] if isinstance(n, str) and TIPAR_PACHET.match(n)]


def lista_pachete_copie(rad="/", model="", amprenta="", exclus=(), acum=None):
	"""Content of PACHETE_COPIE (bytes, ASCII JSON) or None when there is nothing to install: packages installed with an
	installation time other than the image's (most common; put by user or an update, including as dependencies) and
	those waiting in COADA_PACHETE, without `exclus` (copy plugins and access module packages) and without _de_sarit. "when"
	= copy time: the queue deadline is calculated from it."""
	acum = int(time.time() if acum is None else acum)
	strofe = [c for c in _strofe(rad) if _instalat(c)]
	if len(strofe) < 2:
		return None
	ora = _ora_imaginii(strofe)
	exclus = set(exclus or ())
	nume = set(c["package"] for c in strofe if c.get("installed-time", "") != ora)
	nume.update(_din_coada(rad, acum))
	nume = sorted(n for n in nume if TIPAR_PACHET.match(n) and n not in exclus and not _de_sarit(n))
	if not nume:
		return None
	return json.dumps({"format": FORMAT_PACHETE, "model": model or "", "amprenta": amprenta or "", "cand": acum,
		"pachete": nume[:MAX_PACHETE_COPIE]}, ensure_ascii=True, indent=0, sort_keys=True).encode("ascii")


def _citeste_lista(cale):
	try:
		with open(cale, "rb") as f:
			date = f.read(MAX_LISTA_OCTETI + 1)
		if len(date) > MAX_LISTA_OCTETI:
			return None
		d = json.loads(date.decode("ascii"))
	except (OSError, IOError, ValueError, UnicodeError):
		return None
	if not isinstance(d, dict) or d.get("format") != FORMAT_PACHETE or not isinstance(d.get("pachete"), list):
		return None
	d["pachete"] = [n for n in d["pachete"] if isinstance(n, str) and TIPAR_PACHET.match(n) and not _de_sarit(n)]
	d["pachete"] = sorted(set(d["pachete"]))[:MAX_PACHETE_COPIE]
	return d


def pregateste_pachete(rad="/", amprenta="", model="", acum=None):
	"""The list from /etc/enigma2 (placed there by the restore) becomes COADA_PACHETE, only on the copy's receiver; the list is
	deleted from /etc/enigma2 in any case (even when it is not its own), so it does not pass into a new copy. The queue deadline starts
	at the copy time ("when"), if it is a valid time. Returns how many packages entered the queue (None without a list)."""
	rad = rad or "/"
	cale = _c(rad, PACHETE_COPIE)
	if not os.path.isfile(cale):
		return None
	d = _citeste_lista(cale)
	n = 0
	if d is None:
		_jurnal("pachetele din copie: lista nu se poate citi; o sterg")
	elif not amprenta or d.get("amprenta") != amprenta or (d.get("model") or "") != (model or ""):
		_jurnal("pachetele din copie: lista e a altui receptor; o sterg")
	elif d["pachete"]:
		acum = int(time.time() if acum is None else acum)
		cand = d.get("cand")
		creat = cand if isinstance(cand, int) and cand > ORA_VALIDA else acum
		coada = _citeste_json(os.path.join(dosar(rad), COADA_PACHETE)) or {}
		vechi = [x for x in coada.get("pachete") or [] if isinstance(x, str)]
		coada.update(pachete=sorted(set(vechi) | set(d["pachete"]))[:MAX_PACHETE_COPIE], porniri=0, boot="", creat=creat)
		_scrie_json(os.path.join(dosar(rad), COADA_PACHETE), coada)
		n = len(d["pachete"])
		_jurnal("pachetele din copie: %d in coada" % n)
	try:
		os.remove(cale)
	except OSError:
		pass
	return n


def _ruleaza_iesire(comanda, termen):
	try:
		r = subprocess.run(comanda, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=termen)
		return r.returncode, r.stdout.decode("utf-8", "replace")
	except Exception:
		return -1, ""


def _ruleaza_pana_la_capat(comanda):
	"""opkg that changes something: no timeout and no signal (stopped halfway would leave unpacked packages and unwritten
	status; like HdsAsistentaBroker._ruleazaOpkg from 0.7.7)."""
	def ruleaza(comanda):
		try:
			return subprocess.Popen(comanda, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
				stdin=subprocess.DEVNULL).wait()
		except Exception:
			return -1
	return _cu_lista(comanda, ruleaza)


def _plan_curat(comanda, nume, acum):
	"""True when `opkg install --noaction <name>` works and only installs new packages, none for startup or modules (only
	Installing, no Upgrading, Downgrading, Removing, except the empty packages from INLOCUIBILE)."""
	cod, text = _ruleaza_iesire(comanda + ["install", "--noaction"] + list(nume), TERMEN_UPDATE_S)
	if cod != 0:
		return False
	for rand in text.splitlines():
		m = TIPAR_PLAN.match(rand.strip())
		if m and m.group(1) != "Installing" and m.group(2) in INLOCUIBILE:
			continue  # opkg says "Upgrading <the empty package> (...) to <the extension> (...)"
		if m and (m.group(1) != "Installing" or m.group(2) in acum or _de_sarit(m.group(2))):
			return False
	return True


def _liste(rad):
	"""{name: [version, size]} with the newest version from the lists downloaded by opkg (all sources)."""
	try:
		from Components import HdsPachete as P
	except ImportError:
		import HdsPachete as P
	lists = "var/lib/opkg/lists"
	try:
		lists = P.citeste_configurarea(rad).lists_dir.lstrip("/")
	except Exception:
		pass
	rez = {}
	d = _c(rad, lists)
	try:
		fisiere = sorted(os.listdir(d))
	except OSError:
		return rez
	for n in fisiere:
		cale = os.path.join(d, n)
		if not os.path.isfile(cale):
			continue
		try:
			with open(cale, "rb") as f:
				date = f.read(64 * 1024 * 1024)
			if date[:2] == b"\x1f\x8b":
				date = gzip.decompress(date)
		except (OSError, IOError, EOFError, ValueError):
			continue
		for strofa in re.split(r"\n\s*\n", date.decode("utf-8", "replace")):
			p = re.search(r"^Package:\s*(\S+)", strofa, re.M)
			v = re.search(r"^Version:\s*(\S+)", strofa, re.M)
			s = re.search(r"^Size:\s*([0-9]+)", strofa, re.M)
			if not p or not v:
				continue
			vechi = rez.get(p.group(1))
			if vechi is None or P.compara_versiuni(v.group(1), vechi[0]) > 0:
				rez[p.group(1)] = [v.group(1), int(s.group(1)) if s else 0]
	return rez


def _imagine_in_urma(rad, liste):
	"""The first from PACHETE_IMAGINE that has a newer version in the lists than the installed one (menu update not
	yet installed), or ""."""
	try:
		from Components import HdsPachete as P
	except ImportError:
		import HdsPachete as P
	instalate_v = dict((c["package"], c.get("version", "")) for c in _strofe(rad) if _instalat(c))
	for n in PACHETE_IMAGINE:
		if n in instalate_v and n in liste and P.compara_versiuni(liste[n][0], instalate_v[n]) > 0:
			return n
	return ""


def _loc_liber(rad):
	try:
		s = os.statvfs(rad)
		return s.f_bavail * s.f_frsize
	except (AttributeError, OSError):
		return None


def _opkg_liber():
	"""False when a menu update or other opkg is currently working (then the queue waits for the next startup)."""
	try:
		from Components import HdsActualizari as A
	except ImportError:
		try:
			import HdsActualizari as A
		except ImportError:
			return True
	try:
		return not A.actualizari.ocupat() and not A.opkg_ocupat()
	except Exception:
		return True


def lucreaza_pachete(rad="/", opkg=None, acum=None, liber=None):
	"""COADA_PACHETE works (on a separate thread). Returns None (nothing to do), {"stare": "amanat", ...} (no opkg,
	no network, opkg busy, image not yet updated, no space, or failed packages that resume) or
	{"stare": "gata", ...} (queue deleted). "puse_acum": packages installed in this step (for plugin messages)."""
	rad = rad or "/"
	liber = liber or _opkg_liber
	cale = os.path.join(dosar(rad), COADA_PACHETE)
	coada = _citeste_json(cale)
	if not coada:
		return None
	acum_t = int(time.time() if acum is None else acum)
	pachete = [n for n in coada.get("pachete") or [] if isinstance(n, str) and TIPAR_PACHET.match(n) and not _de_sarit(n)]
	puse = [n for n in coada.get("puse") or [] if isinstance(n, str)]
	lipsa = [n for n in coada.get("lipsa") or [] if isinstance(n, str)]
	nereusite = [n for n in coada.get("nereusite") or [] if isinstance(n, str)]
	incercari = dict((k, v) for k, v in (coada.get("incercari") or {}).items() if isinstance(v, int)) \
		if isinstance(coada.get("incercari"), dict) else {}
	puse_acum = []
	boot = _boot_id(rad)
	if boot != coada.get("boot") or not boot:
		coada["porniri"] = int(coada.get("porniri") or 0) + 1
		coada["boot"] = boot
	try:
		creat = int(coada.get("creat") or acum_t)
	except (TypeError, ValueError):
		creat = acum_t
	vechi = acum_t - creat > ZILE_PACHETE * 86400 or coada["porniri"] > PORNIRI_PACHETE

	def pastreaza(ramase, motiv, **extra):
		_scrie_json(cale, dict(coada, pachete=ramase, puse=sorted(set(puse)), lipsa=sorted(set(lipsa)),
			nereusite=sorted(set(nereusite)), incercari=incercari))
		if motiv:
			_jurnal("pachetele din copie: %d raman (%s): %s" % (len(ramase), motiv, ", ".join(ramase[:40])))
		return dict({"stare": "amanat", "puse": sorted(set(puse)), "ramase": ramase, "puse_acum": puse_acum}, **extra)

	def gata(neinstalate):
		rez = {"stare": "gata", "puse": sorted(set(puse)), "lipsa": sorted(set(lipsa)), "nereusite": sorted(set(nereusite)),
			"neinstalate": sorted(neinstalate), "puse_acum": puse_acum, "cand": acum_t}
		_scrie_json(os.path.join(dosar(rad), REZULTAT_PACHETE), rez)
		try:
			os.remove(cale)
		except OSError:
			pass
		_jurnal("pachetele din copie: gata, puse %d (%s), nu exista pentru imaginea aceasta %d, cazute %d (%s), "
			"neinstalate %d (%s)" % (len(rez["puse"]), ", ".join(rez["puse"][:40]), len(rez["lipsa"]),
			len(rez["nereusite"]), ", ".join(rez["nereusite"][:20]), len(neinstalate), ", ".join(sorted(neinstalate)[:40])))
		return rez
	acum0 = instalate(rad)   # a single status read (the queue can have hundreds of names)
	pachete = [n for n in pachete if not _restaurat(n, acum0) and n not in nereusite]
	if not pachete:
		return gata([])
	if vechi:
		_jurnal("pachetele din copie: au trecut %d zile de la copie sau %d porniri; renunt" % (ZILE_PACHETE, PORNIRI_PACHETE))
		return gata(pachete)
	comanda = _opkg(rad, opkg)
	if comanda is None or not liber():
		return pastreaza(pachete, "")
	_scrie_json(cale, dict(coada, pachete=pachete))
	if _ruleaza(comanda + _argumenteUpdate(rad), TERMEN_UPDATE_S) != 0:
		return pastreaza(pachete, "opkg update nereusit")
	liste = _liste(rad)
	# A partially restored TVHub may only need the library from the feed.
	lipsa.extend(n for n in pachete if n not in liste and n not in acum0)
	pachete = [n for n in pachete if n in liste or n in acum0]
	if not pachete:
		return gata([])
	in_urma = _imagine_in_urma(rad, liste)
	if in_urma:
		return pastreaza(pachete, "asteapta actualizarea din meniu: %s e mai nou in feed" % in_urma)
	if not liber():
		return pastreaza(pachete, "")
	acum_inst = instalate(rad)
	# Check the entire request first, then isolate packages that would change existing installations.
	def plan_curat(nume):
		cerute = _cerute(nume, acum_inst)
		return not cerute or _plan_curat(comanda, cerute, acum_inst)

	if plan_curat(pachete):
		curate = list(pachete)
	else:
		curate = []
		for n in pachete:
			if not liber():
				return pastreaza(pachete, "")
			if plan_curat([n]):
				curate.append(n)
	# Reserve three times the download size, counting a shared dependency only once.
	loc = _loc_liber(rad)
	alese = []
	socotite = set()
	nevoie = 0

	def marime(n):
		return 3 * sum(liste.get(x, (None, 0))[1] for x in _cerute([n], acum_inst) if x not in socotite)

	for n in sorted(curate, key=marime):
		cost = marime(n)
		if loc is None or loc - nevoie - cost >= REZERVA_LOC:
			alese.append(n)
			socotite.update(_cerute([n], acum_inst))
			nevoie += cost
	fara_loc = [n for n in curate if n not in alese]
	incercate = []
	dupa = acum_inst
	for i in range(0, len(alese), LOT_PACHETE):
		if not liber():
			break
		lot = alese[i:i + LOT_PACHETE]
		cerute = _cerute(lot, dupa)
		if cerute:
			_ruleaza_pana_la_capat(comanda + ["install"] + cerute)
		incercate.extend(lot)
		dupa = instalate(rad)
		# a batch of multiple packages from which none were installed: likely network or opkg, not the packages; does not
		# count as an attempt and the rest of the batches wait for the next startup
		tot_lotul = len(lot) > 1 and not any(n in dupa for n in lot)
		for n in lot:
			if _restaurat(n, dupa):
				puse.append(n)
				puse_acum.append(n)
				incercari.pop(n, None)
			elif not tot_lotul:
				incercari[n] = incercari.get(n, 0) + 1
				if incercari[n] >= INCERCARI_PACHET:
					nereusite.append(n)
		_scrie_json(cale, dict(coada, pachete=[n for n in pachete if n not in puse and n not in nereusite],
			puse=sorted(set(puse)), lipsa=sorted(set(lipsa)), nereusite=sorted(set(nereusite)), incercari=incercari))
		if tot_lotul:
			break
	dupa = instalate(rad)
	ramase = [n for n in pachete if not _restaurat(n, dupa) and n not in nereusite]
	if not ramase:
		return gata([])
	motive = []
	if [n for n in ramase if n not in curate]:
		motive.append("planul ar schimba pachete instalate")
	if fara_loc:
		motive.append("fara loc pentru %d" % len(fara_loc))
	if [n for n in ramase if n in incercate]:
		motive.append("cazute la instalare, se reiau")
	if [n for n in ramase if n in alese and n not in incercate]:
		motive.append("opkg ocupat")
	return pastreaza(ramase, ", ".join(motive) or "se reiau")


_VII_PACHETE = []


def _arata_pluginurile(session, pluginuri):
	"""Plugins put by the package queue: are loaded; when requested, the interface restarts once, with the same window
	as the plugin queue (randuri_mesaj, window)."""
	from Tools import Notifications
	from Screens.MessageBox import MessageBox
	repornire = False
	try:
		from Components.HdsExtensiiLucru import reincarcaPluginuri
		repornire = reincarcaPluginuri()
	except Exception as eroare:
		_jurnal("reincarcarea pluginurilor: %s" % eroare.__class__.__name__)
	if repornire:
		from Components import HdsRepornireHotarata
		HdsRepornireHotarata.anunta(session, 3, fereastra({"puse": pluginuri},
			_("Interfața repornește o dată acum, ca pluginurile noi să se încarce.")))
		return True
	f = fereastra({"puse": pluginuri})
	Notifications.AddPopup(f.pop("text"), MessageBox.TYPE_INFO, 20, "HdsReinstalarePachete", **f)


def porneste_pachete(session, rezultat_copie=None, amprenta="", model=""):
	"""From HdsCopieSetari.porneste, at every interface startup: the list from /etc/enigma2 becomes the queue (only on
	the copy's receiver), then, after INTARZIERE_PACHETE_S, lucreaza_pachete on a separate thread; while the plugin queue
	is working, it resumes at REINCERCARE_PACHETE_S. Nothing if the restore just requested a restart for the network."""
	if rezultat_copie and rezultat_copie.get("repornire") == "ceruta":
		return
	try:
		pregateste_pachete("/", amprenta, model)
	except Exception as eroare:
		_jurnal("lista pachetelor din copie: %s" % eroare.__class__.__name__)
	if _VII_PACHETE or not _citeste_json(os.path.join(dosar("/"), COADA_PACHETE)):
		return
	from enigma import eTimer
	ceas = eTimer()

	def incepe():
		if _VII:
			ceas.start(REINCERCARE_PACHETE_S * 1000, True)   # plugin queue is still working
			return
		from Components.HdsImportSurse import Lucrare

		def la_sfarsit(rez, eroare):
			del _VII_PACHETE[:]
			if eroare:
				_jurnal("pachetele din copie: lucrul s-a oprit: %s" % eroare)
				return
			pluginuri = [n for n in (rez or {}).get("puse_acum") or [] if n.startswith(PREFIX_PLUGIN)]
			if pluginuri:
				try:
					if _arata_pluginurile(session, pluginuri):
						return
				except Exception as e:
					_jurnal("pluginurile puse din lista copiei: %s" % e.__class__.__name__)
					return
			if rez and rez.get("stare") == "gata":
				_copie().verifica_taste_restaurate()
		_VII_PACHETE.append(Lucrare(lambda: lucreaza_pachete("/"), la_sfarsit))
	try:
		ceas._legatura = ceas.timeout.connect(incepe)
	except AttributeError:
		ceas.callback.append(incepe)
	ceas.start(INTARZIERE_PACHETE_S * 1000, True)
	_VII_PACHETE.append(ceas)
