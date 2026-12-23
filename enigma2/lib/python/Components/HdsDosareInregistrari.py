# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsDosareInregistrari.py: recording folders ("Recording Locations"). Single logic for the TV screen
# (Screens/RecordPaths.py, RecordPathsSettings; entryID RecordPaths) and for the /recording-locations
# web page (Plugins/Extensions/HdsWebControl/disc_web.py).
#
# Screen rows (after config.usage.setup_level, as on TV):
#   - Expert: "Default movie location" (config.usage.default_path), "Timer record location" (timer_path), "Instant
#     record location" (instantrec_path); otherwise only "Movie location" (default_path);
#   - always "Timeshift location" (timeshift_path).
# Choices for each row: remembered folders (config.movielist.videodirs, for timeshift
# config.usage.allowed_timeshift_paths) plus the current value; for timer and immediate recording, previously, and the
# three styles <Default movie location>, <Current movielist location>, <Last timer location>. A new
# folder is chosen by navigating (Screens/LocationBox.py, MovieLocationBox and TimeshiftLocationBox): the root is the
# list of mounted disks (harddiskmanager.getMountedPartitions, like FileList), without system folders (DOSARE_OPRITE,
# same as inhibitDirs from LocationBox); the chosen folder is added to the remembered list (autoAdd). For timeshift,
# under MIN_LIBER_TIMESHIFT_MB free, a confirmation is requested (minFree from TimeshiftLocationBox, same
# limit as in servicedvb.cpp). A folder that is not writable is not added (checkReadWriteDir). Saving: values set
# in config.usage.* and save() each (RecordPathsSettings.save).
# From the navigator menu (editDir): new folder in the current folder (only a name, no path), deleting an empty folder
# and removing a folder from the remembered list, both after a prompt.
#
# File imports nothing from enigma2 on load: PC tests provide settings, disks, and their navigator.

import os

# Screens/LocationBox.py: inhibitDirs from MovieLocationBox and TimeshiftLocationBox (test compares them).
DOSARE_OPRITE = ("/bin", "/boot", "/dev", "/etc", "/lib", "/proc", "/sbin", "/sys", "/usr", "/var")
# TimeshiftLocationBox: minFree (MB, 1 MB = 1000000 bytes, like LocationBox.select)
MIN_LIBER_TIMESHIFT_MB = 1024

RAND_IMPLICIT = "implicit"
RAND_TEMPORIZATOR = "temporizator"
RAND_IMEDIAT = "imediat"
RAND_TIMESHIFT = "timeshift"
RANDURI = (RAND_IMPLICIT, RAND_TEMPORIZATOR, RAND_IMEDIAT, RAND_TIMESHIFT)


def _(text):
	try:
		import builtins
		return builtins._(text)
	except (AttributeError, ImportError, NameError):
		return text


def N_(text):
	"""Marker for xgettext (--keyword=N_), no effect: texts are translated upon use."""
	return text


STILURI = (
	("<default>", N_("<Default movie location>")),
	("<current>", N_("<Current movielist location>")),
	("<timer>", N_("<Last timer location>")),
)
CHEI_STILURI = tuple(k for k, _t in STILURI)


def _config(config=None):
	if config is None:
		from Components.config import config
	return config


def stiluri():
	"""Styles as ConfigSelection choices: (key, translated text)."""
	return [(k, _(t)) for k, t in STILURI]


def expert(config=None):
	return _config(config).usage.setup_level.index >= 2


# ------------------------------------------------------------------ choices (RecordPathsSettings.initConfigList)

def _cuNumeDiscuri(values):
	try:
		from Components.Harddisk import storagePathName
	except ImportError:
		return values
	result = []
	for value in values:
		if isinstance(value, tuple):
			result.append(value)
		else:
			text = storagePathName(value)
			result.append((value, text) if text != value else value)
	return result


def alegeriImplicit(config=None, valoare=None):
	"""Remembered folders, plus current value of default location, if missing from them."""
	config = _config(config)
	tmp = config.movielist.videodirs.value
	valoare = config.usage.default_path.value if valoare is None else valoare
	if valoare not in tmp:
		tmp = tmp[:]
		tmp.append(valoare)
	return _cuNumeDiscuri(tmp)


def alegeriCuStiluri(valoare, config=None):
	"""For timer and instant recording: styles, then remembered folders (and current value)."""
	config = _config(config)
	tmp = config.movielist.videodirs.value
	if valoare not in tmp and valoare not in CHEI_STILURI:
		tmp = tmp[:]
		tmp.append(valoare)
	return stiluri() + _cuNumeDiscuri(tmp)


def alegeriTimeshift(valoare, config=None):
	"""Allowed folders for timeshift, plus current value."""
	config = _config(config)
	tmp = config.usage.allowed_timeshift_paths.value
	if valoare not in tmp:
		tmp = tmp[:]
		tmp.append(valoare)
	return _cuNumeDiscuri(tmp)


def _setare(rand, config):
	u = config.usage
	return {RAND_IMPLICIT: u.default_path, RAND_TEMPORIZATOR: u.timer_path, RAND_IMEDIAT: u.instantrec_path,
		RAND_TIMESHIFT: u.timeshift_path}[rand]


def alegeri(rand, valoare, config=None):
	if rand == RAND_IMPLICIT:
		return alegeriImplicit(config, valoare)
	if rand == RAND_TIMESHIFT:
		return alegeriTimeshift(valoare, config)
	return alegeriCuStiluri(valoare, config)


def randuriVazute(config=None):
	"""Screen rows, in order, by user level."""
	if expert(config):
		return (RAND_IMPLICIT, RAND_TEMPORIZATOR, RAND_IMEDIAT, RAND_TIMESHIFT)
	return (RAND_IMPLICIT, RAND_TIMESHIFT)


def eticheta(rand, config=None):
	"""Text of the row on TV."""
	if rand == RAND_IMPLICIT:
		return _("Default movie location") if expert(config) else _("Movie location")
	return {RAND_TEMPORIZATOR: _("Timer record location"), RAND_IMEDIAT: _("Instant record location"),
		RAND_TIMESHIFT: _("Timeshift location")}[rand]


def titluAlegere(rand, config=None):
	"""Top text of the folder selection screen (LocationBox), for that row."""
	if rand == RAND_IMPLICIT:
		return eticheta(rand, config)
	return {RAND_TEMPORIZATOR: _("Initial location in new timers"),
		RAND_IMEDIAT: _("Location for instant recordings"),
		RAND_TIMESHIFT: _("Where to save temporary timeshift recordings?")}[rand]


def textAlegere(alegere):
	"""(key, text) for a choice: styles have their own text, folders are displayed as such."""
	if isinstance(alegere, tuple):
		return alegere[0], alegere[1]
	return alegere, alegere


def randuri(config=None):
	"""[{key, text, value, choices: [[key, text]], titlu_alegere}] for screen and page."""
	config = _config(config)
	rez = []
	for rand in randuriVazute(config):
		valoare = _setare(rand, config).value
		rez.append({
			"cheie": rand,
			"text": eticheta(rand, config),
			"valoare": valoare,
			"alegeri": [list(textAlegere(a)) for a in alegeri(rand, valoare, config)],
			"titlu_alegere": titluAlegere(rand, config),
		})
	return rez


# ------------------------------------------------------------------ verification and saving

def poateScrie(valoare):
	"""RecordPathsSettings.checkReadWriteDir: a style or a folder that is writable (fileExists(x, "w"))."""
	if valoare in CHEI_STILURI:
		return True
	try:
		return bool(valoare) and os.access(valoare, os.W_OK)
	except (OSError, TypeError, ValueError):
		return False


def textNuSePoateScrie(dosar):
	return _("The directory %s is not writable.\nMake sure you select a writable directory instead.") % dosar


def salveaza(implicit, temporizator, imediat, timeshift, config=None):
	"""RecordPathsSettings.save: the four values set and saved (save() each)."""
	u = _config(config).usage
	u.default_path.value = implicit
	u.timer_path.value = temporizator
	u.instantrec_path.value = imediat
	u.timeshift_path.value = timeshift
	u.default_path.save()
	u.timer_path.save()
	u.instantrec_path.save()
	u.timeshift_path.save()


def valori(config=None):
	u = _config(config).usage
	return {RAND_IMPLICIT: u.default_path.value, RAND_TEMPORIZATOR: u.timer_path.value,
		RAND_IMEDIAT: u.instantrec_path.value, RAND_TIMESHIFT: u.timeshift_path.value}


def listaTinuta(rand, config=None):
	"""The remembered list of the row (bookmarks in LocationBox): videodirs, for timeshift allowed_timeshift_paths."""
	config = _config(config)
	return config.usage.allowed_timeshift_paths if rand == RAND_TIMESHIFT else config.movielist.videodirs


def adaugaInLista(element, dosar):
	"""LocationBox.selectConfirmed with autoAdd: the chosen folder is added to the list, sorted, and the list is saved."""
	semne = element.value[:]
	if dosar not in semne:
		semne.append(dosar)
		semne.sort()
	if semne != element.value:
		element.value = semne
		element.save()


def scoateDinLista(element, dosar):
	"""Removing a folder from the remembered list (LocationBox.removeBookmark, then saving the list)."""
	semne = [x for x in element.value if x != dosar]
	if semne != element.value:
		element.value = semne
		element.save()
		return True
	return False


# ------------------------------------------------------------------ navigation (LocationBox, FileList)

def dosarOprit(cale):
	"""FileList.inParentDirs(path, inhibitDirs): the real path starts with one of the system folders."""
	real = os.path.realpath(cale)
	return any(real.startswith(p) for p in DOSARE_OPRITE)


def _cuBara(cale):
	return os.path.join(cale, "")


def radacini(hm=None, navigator=None, ordine=None, tabel=None):
	"""Mounted disks, as the first page of the navigator (FileList.changeDir(None)): [{path, name, type}],
	removable ones first, internal memory last."""
	if hm is None:
		from Components.Harddisk import harddiskmanager as hm
	if navigator is None:
		from Components import HdsNavigator as navigator
	if ordine is None:
		from Components.FileList import STORAGE_ORDER as ordine
	tabel = navigator.readMountTable() if tabel is None else tabel
	discuri = []
	for p in hm.getMountedPartitions():
		if not p.mountpoint:
			continue
		cale = _cuBara(p.mountpoint)
		if dosarOprit(cale):
			continue
		fel = navigator.deviceKind(cale, p.device, tabel)
		nume = navigator.deviceName(cale, p.description, p.device, fel, tabel)
		discuri.append((ordine.get(fel, 9), len(discuri), {"cale": cale, "nume": nume, "fel": fel}))
	discuri.sort(key=lambda d: d[:2])
	return [d[2] for d in discuri]


def _sub(cale, baza):
	cale, baza = os.path.realpath(cale), os.path.realpath(baza)
	return cale == baza or cale.startswith(baza.rstrip(os.sep) + os.sep)


def dosarPermis(cale, radacini_=None, **k):
	"""The path (with the separator at the end) if it is a folder reached by navigating: under one of the mounted
	disks (and after links), not a system folder, no "..", no control characters; otherwise None."""
	if not cale or not os.path.isabs(cale) or any(c in cale for c in "\x00\r\n"):
		return None
	if ".." in cale.replace("\\", "/").split("/"):
		return None
	cale = _cuBara(os.path.normpath(cale))
	if not os.path.isdir(cale) or dosarOprit(cale):
		return None
	for r in (radacini(**k) if radacini_ is None else radacini_):
		if cale.startswith(r["cale"]) and _sub(cale, r["cale"]):
			return cale
	return None


def cheieSortare(nume):
	try:
		from Components.FileList import sortKey
		return sortKey(nume)
	except Exception:
		return nume.casefold()


def dosare(cale, radacini_):
	"""Folders in `cale` (no files), like FileList with showFiles=False: [{path, name}], without system ones, and
	parent: a path, or None when parent is the list of disks (from the root of a disk)."""
	try:
		nume = os.listdir(cale)
	except OSError:
		nume = []
	rez = []
	for n in sorted(nume, key=cheieSortare):
		c = os.path.join(cale, n, "")
		if os.path.isdir(c) and not dosarOprit(c):
			rez.append({"cale": c, "nume": n})
	parinte = None
	if not any(r["cale"] == cale for r in radacini_):
		p = _cuBara(os.path.dirname(cale.rstrip(os.sep)) or os.sep)
		if p != cale and any(p.startswith(r["cale"]) for r in radacini_):
			parinte = p
	return {"dosare": rez, "parinte": parinte}


def liberMB(cale):
	try:
		s = os.statvfs(cale)
		return (s.f_bavail * s.f_bsize) // 1000000
	except (OSError, AttributeError):
		return None


def destulLocTimeshift(cale):
	"""TimeshiftLocationBox.select: no prompt only with more than MIN_LIBER_TIMESHIFT_MB free."""
	liber = liberMB(cale)
	return liber is not None and liber > MIN_LIBER_TIMESHIFT_MB


def faDosar(parinte, nume, esteNumeBun=None):
	"""LocationBox.createDirCallback: a single new name in the current folder. (True, path) or (False, reason)."""
	if esteNumeBun is None:
		from Components.HdsNavigator import isSafeName as esteNumeBun
	if not esteNumeBun(nume):
		try:
			from Components.HdsNavigator import unsafeNameMessage
			return False, unsafeNameMessage()
		except ImportError:
			return False, _("The name cannot contain / or \\, cannot start with a dot and must fit in 255 characters.")
	cale = os.path.join(parinte, nume)
	if os.path.exists(cale):
		return False, _("The path %s already exists.") % cale
	try:
		os.mkdir(cale)
	except OSError:
		return False, _("Creating directory %s failed.") % cale
	return True, _cuBara(cale)


def stergeDosar(cale, config=None):
	"""LocationBox.removeDirCallback: only an empty folder (rmdir); also removed from the remembered folder list."""
	try:
		os.rmdir(cale)
	except OSError:
		return False, _("Removing directory %s failed. (Maybe not empty.)") % cale
	try:
		scoateDinLista(_config(config).movielist.videodirs, cale)
	except Exception as eroare:
		print("[HdsDosareInregistrari] lista dosarelor: %s" % eroare)
	return True, ""
