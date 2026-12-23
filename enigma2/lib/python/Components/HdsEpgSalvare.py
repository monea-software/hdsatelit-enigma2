# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsEpgSalvare.py: where the guide (EPG) is kept between boots and when it is written.
#
# Cause, read on the receiver: config.misc.epgcache_filename was "/hdd/epg.dat", meaning on the stick or disk mounted in
# /media/hdd.. Without it (receivers without disk: /media is in memory and /media/hdd does not exist) eEPGCache::save
# from lib/dvb/epgcache.cpp could not write, so the guide was lost at every interface restart. With a stick, load() deleted
# the file as it read it: as long as the interface runs, epg.dat does not exist anywhere, and an unclean shutdown (crash, watchdog,
# init 4, power cut) lost the entire guide.
# Now:
# - PATH (/home/root/epg.dat), on internal memory, always there. Not in /etc/enigma2: settings copy
#   (Components/HdsCopieSetari.py) takes the whole folder, so also a few MB of guide. A path chosen by the user in settings remains;
# - at boot, when the path has no file, a guide remaining on the old path (CALE_VECHE, from the previous version) is moved
#   to it (muta_vechiul), otherwise the guide would be lost once, at the reboot after the update;
# - file writing and reading (C++): in <path>.new and rename over it, with fsync; reading no longer deletes it;
# - when writing: at interface exit (as before: reboot, shutdown, receiver reboot from menu), at standby entry,
#   and once every SALVARE_ORE hours (eEPGCache.requestSave, on the guide thread). Not every minute: a write is a
#   few MB (measured on receiver: 602112 o and 6873088 o). 0.7.5 (EPS,
# 13.11.2026): THE PLACE CHOSEN BY THE USER. The "Where to keep the TV guide" setting (config.misc.hds_epg_loc, in
# setup.xml usage, therefore also in web at /settings?id=usage): "internal" (PATH, default) or the mount point of a stick or disk
# from /media (<mount>/epg.dat). Cause of request: EPGImport with "Path DB EPG" writes the choice only in config.plugins.epgimport.pathdb,
# which no one reads, and stops /home in the choice; config.misc.epgcache_filename never changes. Now:
# - at Save (Setup, web) the guide is moved: safe copy (.nou, fsync, replace) to the new location, setCacheFile, requestSave, the old one
#   deleted; an unmounted disk, read-only, or without MIN_LIBER does not receive the guide;
# - the chosen stick is missing (at boot or removed while running): the guide is kept in PATH, a short message once; the choice remains
#   saved (in the list: "not connected now"); at boot the message comes only after AMANARE_S, only if the disk is still missing (a disk
#   mounted a few seconds after the interface does not give a message); stick returns: the guide is read from it
#   (eEPGCache.load), not written over it, and the copy remaining in PATH is deleted (a stick returned without a guide receives the guide,
#   as per choice);
# - Disk free space counts the guide already written there (it is replaced);
# - Change made by a plugin (config.misc.epgcache_filename, config.plugins.epgimport.pathdb, config.misc.epgcachepath
#   from OE-Alliance compatibility) is passed to our setting: under /media = that disk, anything else = internal
#   memory; plugin defaults (/etc/enigma2/epg.dat) move nothing (only changes, not first read);
# - Effective path is set (and saved) in config.misc.epgcache_filename and plugin settings, so they see the true location.
# Module imports nothing from enigma on load (PC samples: tests/test_reparatii_tv_0320.py, tests/test_epg_loc_075.py).

import os
import shutil
import threading

_oprire = threading.Event()
_cache_vazut = False
_iesire_legata = False
_la_oprire = []


def inchis():
	"""Python signal, readable by workers without touching enigma2 objects."""
	return _oprire.is_set()


def _opreste():
	# No join, disk, or worker waiting on exit path.
	if inchis():
		return
	_oprire.set()
	for f in tuple(_la_oprire):
		try:
			f()
		except Exception as e:
			print("[HdsEpgSalvare] oprirea: %s" % type(e).__name__)


def _leaga_iesirea():
	global _iesire_legata
	if _iesire_legata:
		return
	import atexit
	atexit.register(_opreste)
	try:
		from twisted.internet import reactor
		reactor.addSystemEventTrigger("before", "shutdown", _opreste)
	except ImportError:
		pass
	_iesire_legata = True

CALE_NAND = "/home/root/epg.dat"
# DHB0412A (04.12.2026): Dreambox DM500HD variant B (variant=nand-small in /etc/hdsatelit-model) has entire system in
# internal memory and only ~8 MiB writable, while guide is up to 7 MB (measured on receiver). There, internal guide
# stays in RAM (/var/volatile) and is rebuilt from satellite after receiver restart; kept between boots only on a
# user-selected disk (config.misc.hds_epg_loc), as before.
CALE_RAM = "/var/volatile/epg.dat"


def cale_interna(fisier_model="/etc/hdsatelit-model"):
	"""CALE_RAM on a receiver with variant=small-nand, otherwise CALE_NAND (as before)"""
	try:
		with open(fisier_model, "r") as f:
			if any(r.strip() == "varianta=nand-mica" for r in f):
				return CALE_RAM
	except (IOError, OSError):
		pass
	return CALE_NAND


CALE = cale_interna()
CALE_VECHE = "/hdd/epg.dat"
SALVARE_ORE = 6
# FLH2112A: on the internal memory one write is the whole guide, 7-50 MB: four times a day and at every standby it was the
# largest thing written there. In CALE_NAND the periodic write waits until the file is a day old and the standby one half a
# day (once a day in practice; a power cut after standby loses at most the guide of that half day, collected again from the
# channels); the interface exit, a stick or a disk: written as before.
NAND_CEAS_ORE = 23
NAND_STANDBY_ORE = 12
INTERN = "intern"
MEDIA = "/media"
NUME_FISIER = "epg.dat"
MIN_LIBER = 16 * 1024 * 1024
MONTARI = "/proc/mounts"
AMANARE_S = 30  # At boot, "disk not connected" message only if missing after so many seconds
FARA_DISC = ("tmpfs", "devtmpfs", "autofs", "proc", "sysfs", "squashfs", "overlay", "ramfs")

_stare = {"ceas": None, "standby": False, "cale": None, "scriu": False, "anuntat": None, "legat_disc": False,
	"legat_pluginuri": False, "verificare": None, "amanare": None}


def _jurnal(text):
	print("[HdsEpgSalvare] %s" % text)


def muta_vechiul(cale, vechi=CALE_VECHE):
	"""The guide written by the previous version on the old path is moved to `cale`, only once: only when `cale` has no file
	and the old one does. The copy is made in <path>.nou, with fsync, and moved over (os.replace), then the old one is
	deleted. -> True if it was moved. Do not throw: boot does not depend on it."""
	try:
		# OPT1 (0.8.0): first `cale` (internal memory, usually has the file): without realpath on the old path (/hdd -> /media/hdd,
		# a sleeping disk or a mount in progress holds the stat for whole seconds; receiver logs: 55 of receivers, at
		# ~21 s after boot). Same result: with `cale` existence it returned False anyway.
		if not cale or os.path.exists(cale):
			return False
		if os.path.realpath(cale) == os.path.realpath(vechi):
			return False
		if not os.path.isfile(vechi):
			return False
		dosar = os.path.dirname(cale)
		if dosar and not os.path.isdir(dosar):
			return False
		nou = cale + ".nou"
		shutil.copyfile(vechi, nou)
		with open(nou, "rb+") as f:
			os.fsync(f.fileno())
		os.replace(nou, cale)
		try:
			os.remove(vechi)
		except OSError as e:
			_jurnal("cel vechi ramane: %s" % e)
		_jurnal("ghidul mutat de pe %s pe %s" % (vechi, cale))
		return True
	except Exception as e:
		_jurnal("mutarea ghidului vechi: %r" % (e,))
		try:
			os.remove(cale + ".nou")
		except OSError:
			pass
		return False


def _prea_devreme(ore):
	"""True when the guide is kept in the internal memory and its file is newer than `ore` hours."""
	if (_stare["cale"] or CALE) != CALE_NAND:
		return False
	try:
		import time
		return 0 <= time.time() - os.stat(CALE_NAND).st_mtime < ore * 3600
	except OSError:
		return False


def salveaza():
	"""Request guide thread to write file now (lib/dvb/epgcache.cpp, Message::save). -> True if requested; False
	without running thread (time not yet valid) or with enigma without requestSave."""
	try:
		cache = _cache()
		cere = getattr(cache, "requestSave", None)
		if cere is None:
			return False
		return bool(cere())
	except Exception as e:
		_jurnal("salvarea: %r" % (e,))
		return False


# ---------------------------------------------------------------- user-selected location (0.7.5)

def _t(text):
	try:
		return _(text)  # noqa: F821 (gettext from enigma2)
	except Exception:
		return text


def montari(fisier=None):
	"""Disks mounted under /media, from /proc/mounts: [(point, numai_citire)], without /media itself and without memory
	systems. A disk mounted twice appears once (first point)."""
	rez = []
	vazute = set()
	try:
		with open(fisier or MONTARI) as f:
			randuri = f.read().splitlines()
	except (IOError, OSError):
		return rez
	for rand in randuri:
		parti = rand.split()
		if len(parti) < 4:
			continue
		dispozitiv, punct, fel, optiuni = parti[0], parti[1].replace("\\040", " "), parti[2], parti[3]
		if fel in FARA_DISC or not punct.startswith(MEDIA + "/") or dispozitiv in vazute:
			continue
		vazute.add(dispozitiv)
		rez.append((punct.rstrip("/"), "ro" in optiuni.split(",")))
	return rez


def _punct_pentru(cale, lista=None):
	"""The mount point from /media that holds `cale` (the longest one), or None."""
	if lista is None:
		lista = montari()
	bun = None
	for punct, _ro in lista:
		if cale == punct or cale.startswith(punct + "/"):
			if bun is None or len(punct) > len(bun):
				bun = punct
	return bun


def loc_din_cale(cale):
	"""Path written by a plugin -> our choice: under /media = disk (mounted or not), otherwise internal memory."""
	if not cale:
		return INTERN
	cale = str(cale).strip()
	try:
		dosar = os.path.dirname(cale) if cale.endswith(".dat") else cale
		if os.path.exists(dosar):
			dosar = os.path.realpath(dosar)  # /hdd -> /media/hdd
	except Exception:
		dosar = cale
	dosar = dosar.rstrip("/")
	if not dosar.startswith(MEDIA + "/"):
		return INTERN
	punct = _punct_pentru(dosar)
	if punct:
		return punct
	return MEDIA + "/" + dosar[len(MEDIA) + 1:].split("/")[0]  # /media/usb, even if currently missing


def problema_loc(loc, lista=None):
	"""None if the guide can be kept on `loc`, otherwise the reason: "missing", "numai_citire" or "full"."""
	if loc == INTERN:
		return None
	if lista is None:
		lista = montari()
	ro = dict(lista).get(loc)
	if ro is None:
		return "lipsa"
	if ro or not os.access(loc, os.W_OK):
		return "numai_citire"
	try:
		st = os.statvfs(loc)
		liber = st.f_bavail * st.f_frsize
		try:
			liber += os.path.getsize(os.path.join(loc, NUME_FISIER))  # guide there is replaced, its space is free
		except OSError:
			pass
		if liber < MIN_LIBER:
			return "plin"
	except (OSError, AttributeError):
		pass
	return None


def cale_pentru(loc, lista=None):
	"""-> (file path, issue): on disk only when writable there, otherwise PATH and reason."""
	problema = problema_loc(loc, lista)
	if loc == INTERN or problema:
		return CALE, problema
	return os.path.join(loc, NUME_FISIER), None


def _nume_disc(punct, cu_nume=True):
	if not cu_nume:
		return punct
	try:
		from Components.Harddisk import harddiskmanager
		for p in harddiskmanager.getMountedPartitions():
			if (p.mountpoint or "").rstrip("/") == punct and p.description:
				return "%s (%s)" % (p.description, punct)
	except Exception:
		pass
	return punct


def alegeri(pastrat=None, lista=None, cu_nume=True, nume=None):
	"""Setting choices: internal memory, each mounted disk (with its name), and the chosen one, even if it is missing
	now. cu_nume=False: without Components.Harddisk (at boot, before it is loaded; names come at _link). `nume`: {point: name}
	already found (on a thread, _refresh_on_thread), instead of _disk_name."""
	if lista is None:
		lista = montari()
	rez = [(INTERN, _t("Memoria internă"))]
	puncte = [p for p, _ro in lista]
	for punct in puncte:
		rez.append((punct, nume[punct] if nume is not None and punct in nume else _nume_disc(punct, cu_nume)))
	if pastrat and pastrat != INTERN and pastrat not in puncte and pastrat.startswith(MEDIA + "/"):
		rez.append((pastrat, _t("%s (nu e conectat acum)") % pastrat))
	return rez


def _copiaza_sigur(sursa, tinta):
	"""source -> target via <target>.nou, fsync and replace. -> True if target now has the copy."""
	nou = tinta + ".nou"
	try:
		if not sursa or not os.path.isfile(sursa) or os.path.realpath(sursa) == os.path.realpath(tinta):
			return False
		shutil.copyfile(sursa, nou)
		with open(nou, "rb+") as f:
			os.fsync(f.fileno())
		os.replace(nou, tinta)
		return True
	except Exception as e:
		_jurnal("copia ghidului %s -> %s: %r" % (sursa, tinta, e))
		try:
			os.remove(nou)
		except OSError:
			pass
		return False


def fisier_citibil(cale):
	"""Header required by eEPGCache::load (byte order and ENIGMA_EPG_V7), read without changing file."""
	try:
		with open(cale, "rb") as f:
			cap = f.read(17)
		return len(cap) == 17 and cap[4:] == b"ENIGMA_EPG_V7" and int.from_bytes(cap[:4], "little") == 0x98765432
	except (IOError, OSError):
		return False


def _cache():
	global _cache_vazut
	if inchis() or threading.current_thread() is not threading.main_thread():
		return None
	_leaga_iesirea()
	try:
		from enigma import eEPGCache
		cache = eEPGCache.getInstance()
	except Exception:
		return None
	if cache is not None:
		_cache_vazut = True
	elif _cache_vazut:
		_opreste()
	return cache


def _anunta(problema):
	if problema == "lipsa":
		text = _t("Discul ales pentru ghidul TV nu este conectat. Ghidul se păstrează în memoria internă până îl conectezi din nou.")
	else:
		text = _t("Pe discul ales pentru ghidul TV nu se poate scrie. Ghidul se păstrează în memoria internă.")
	_jurnal("anunt: %s" % problema)
	try:
		from Tools import Notifications
		from Screens.MessageBox import MessageBox
		Notifications.AddPopup(text, MessageBox.TYPE_INFO, 10, "HdsEpgSalvare")
	except Exception as e:
		_jurnal("mesajul: %r" % (e,))


def _oglindeste(cale):
	"""Effective path, seen by plugins: config.misc.epgcache_filename, pathdb and epgcachepath, set and saved (plugin
	screen shows true location, and cancel there does not move guide). Without our notifications (_state["writing"])."""
	try:
		from Components.config import config
	except Exception:
		return
	_stare["scriu"] = True
	try:
		el = getattr(config.misc, "epgcache_filename", None)
		if el is not None and (el.value != cale or el.saved_value != cale):
			el.value = cale
			el.save()
		el = getattr(getattr(getattr(config, "plugins", None), "epgimport", None), "pathdb", None)
		if el is not None and el.value != cale:
			el.value = cale
			el.save()
		el = getattr(config.misc, "epgcachepath", None)
		dosar = os.path.dirname(cale) + "/"
		if el is not None and el.value != dosar and el.value.rstrip("/") != os.path.dirname(cale):
			el.value = dosar
			el.save()
	except Exception as e:
		_jurnal("oglinda: %r" % (e,))
	finally:
		_stare["scriu"] = False


def _amana_anuntul():
	"""-> True if the check after AMANARE_S has started (it announces, if the disk is still missing)."""
	try:
		from enigma import eTimer
		if _stare["amanare"] is None:
			t = eTimer()
			t.callback.append(_verifica)
			_stare["amanare"] = t
		_stare["amanare"].start(AMANARE_S * 1000, True)
		return True
	except Exception as e:
		_jurnal("amanarea mesajului: %r" % (e,))
		return False


def _sterge_ramas(tinta):
	"""Guide is on disk and read from there: copy left in internal memory (written while disk was missing) is deleted,
	so flash does not hold old guide in vain. Only when disk has a good guide."""
	if tinta == CALE or not os.path.isfile(CALE) or not fisier_citibil(tinta):
		return
	try:
		os.remove(CALE)
		_jurnal("ghidul ramas in memoria interna sters (ghidul e pe %s)" % tinta)
	except OSError as e:
		_jurnal("ghidul ramas in memoria interna: %s" % e)


_aplicare_in_curs = False
_aplicare_ceruta = None


def _pregateste_aplicarea(loc, actuala, motiv):
	"""Disk only: verify, migrate, and copy. No enigma2 object on worker."""
	tinta, problema = cale_pentru(loc)
	fel = "nimic"
	if tinta != actuala:
		if actuala is None:
			muta_vechiul(tinta, CALE_VECHE)
			if tinta != CALE:
				muta_vechiul(tinta, CALE)
				_sterge_ramas(tinta)
			fel = "initial"
		elif motiv == "alegere" or (tinta != CALE and not fisier_citibil(tinta)):
			mutat = _copiaza_sigur(actuala, tinta)
			if mutat:
				try:
					os.remove(actuala)
				except OSError as e:
					_jurnal("cel vechi ramane: %s" % e)
			fel = "mutat"
		elif tinta != CALE:
			_sterge_ramas(tinta)
			fel = "revenit"
		else:
			fel = "intern"
	return loc, tinta, problema, fel, motiv


def _aplica_citirea(date):
	loc, tinta, problema, fel, motiv = date
	cache = _cache()
	if inchis():
		return _stare["cale"]
	actuala = _stare["cale"]
	_oglindeste(tinta)
	if problema:
		if _stare["anuntat"] != loc:
			if not (actuala is None and problema == "lipsa" and _amana_anuntul()):
				_stare["anuntat"] = loc
				_anunta(problema)
	else:
		_stare["anuntat"] = None
	if fel == "nimic":
		return tinta
	if cache is not None:
		cache.setCacheFile(tinta)
		if fel in ("mutat", "intern"):
			cache.requestSave()
		elif fel in ("revenit", "initial"):
			# On first read on thread, auto-load may already be passed.
			cerere = getattr(cache, "load", None) or getattr(cache, "loadLater", None)
			if cerere is not None:
				cerere()
	_stare["cale"] = tinta
	_jurnal("ghidul: %s (%s)" % (tinta, motiv))
	return tinta


def _aplica_pe_fir(reactor, loc, motiv):
	global _aplicare_in_curs, _aplicare_ceruta
	if _aplicare_ceruta == (loc, "alegere"):
		motiv = "alegere"
	_aplicare_ceruta = (loc, motiv)
	if _aplicare_in_curs or inchis():
		return
	_aplicare_in_curs = True
	_aplicare_ceruta = None
	actuala = _stare["cale"]

	def gata(date, eroare):
		global _aplicare_in_curs, _aplicare_ceruta
		try:
			if not inchis():
				if eroare is None:
					_aplica_citirea(date)
				else:
					_jurnal("locul ghidului: %r" % (eroare,))
					if hasattr(reactor, "callLater"):
						reactor.callLater(3, aplica)
		finally:
			_aplicare_in_curs = False
		urmatoarea = _aplicare_ceruta
		_aplicare_ceruta = None
		if urmatoarea is not None and not inchis():
			_aplica_pe_fir(reactor, *urmatoarea)

	def lucru():
		date = eroare = None
		try:
			if not inchis():
				date = _pregateste_aplicarea(loc, actuala, motiv)
		except Exception as e:
			eroare = e
		reactor.callFromThread(gata, date, eroare)

	try:
		reactor.callInThread(lucru)
	except Exception as e:
		_aplicare_in_curs = False
		_jurnal("locul ghidului pe fir: %r" % (e,))


def aplica(motiv="auto"):
	"""Put guide on chosen location (config.misc.hds_epg_loc), if possible, otherwise on PATH. reason: "choice" (user
	saved: guide from memory moves there) or "auto" (boot, disk inserted/removed, clock, standby). -> effective path."""
	cache = _cache()
	if inchis() or threading.current_thread() is not threading.main_thread():
		return _stare["cale"]
	try:
		from Components.config import config
		loc = config.misc.hds_epg_loc.value
	except Exception:
		loc = INTERN
	if MONTARI == "/proc/mounts" and cache is not None:
		try:
			from twisted.internet import reactor
		except ImportError:
			pass
		else:
			_aplica_pe_fir(reactor, loc, motiv)
			return _stare["cale"] or CALE
	tinta, problema = cale_pentru(loc)
	actuala = _stare["cale"]
	_oglindeste(tinta)
	if problema:
		if _stare["anuntat"] != loc:
			# at boot a stick or disk can be mounted a few seconds after the interface (hotplug): message only after
			# AMANARE_S, only if missing and then (_check); when it appears, _at_disk takes it without any message
			if not (actuala is None and problema == "lipsa" and _amana_anuntul()):
				_stare["anuntat"] = loc
				_anunta(problema)
	else:
		_stare["anuntat"] = None
	if tinta == actuala:
		return tinta
	if actuala is None:
		# boot: guide left on /hdd/epg.dat (old versions) or in internal memory before choosing disk
		muta_vechiul(tinta, CALE_VECHE)
		if tinta != CALE:
			muta_vechiul(tinta, CALE)
			_sterge_ramas(tinta)
		if cache is not None:
			cache.setCacheFile(tinta)
		_jurnal("ghidul: %s" % tinta)
	elif motiv == "alegere" or (tinta != CALE and not fisier_citibil(tinta)):
		# user chose another location, or chosen disk returned without guide: guide moves there (copy, then memory one)
		mutat = _copiaza_sigur(actuala, tinta)
		if cache is not None:
			cache.setCacheFile(tinta)
			cache.requestSave()
		if mutat:
			try:
				os.remove(actuala)
			except OSError as e:
				_jurnal("cel vechi ramane: %s" % e)
		_jurnal("ghidul mutat pe %s (%s)" % (tinta, "ales de om" if motiv == "alegere" else "discul a revenit"))
	elif tinta != CALE:
		# chosen disk returned: its guide is the good one (the one in memory has only what was gathered while it was missing)
		if cache is not None:
			cache.setCacheFile(tinta)
			# eEPGCache::loadLater is called load in Python (lib/python/enigma_python.i: %rename(load))
			cerere = getattr(cache, "load", None) or getattr(cache, "loadLater", None)
			if cerere is not None:
				cerere()
			else:
				_jurnal("fara load in enigma: ghidul stickului nu se poate citi din nou")
		_jurnal("discul a revenit, ghidul citit de pe %s" % tinta)
		_sterge_ramas(tinta)
	else:
		# chosen disk missing (or unwritable): guide from memory is written to PATH
		if cache is not None:
			cache.setCacheFile(tinta)
			cache.requestSave()
		_jurnal("ghidul scris pe %s (%s)" % (tinta, problema))
	_stare["cale"] = tinta
	return tinta


def _reimprospateaza(lista=None, nume=None):
	try:
		from Components.config import config
		el = config.misc.hds_epg_loc
		# The saved choice was restored by creeaza_setarea. Here the current value
		# counts, including "internal" chosen while the inventory was on the thread.
		pastrat = el.value
		el.setChoices(alegeri(pastrat, lista=lista, nume=nume), default=INTERN)
		if pastrat and el.value != pastrat:
			el.value = pastrat
	except Exception as e:
		_jurnal("alegerile: %r" % (e,))


# OPT1 (0.8.0, Eduard 28.11.2026 08:58): at boot (starts -> _link) the choices with disk names read /proc/mounts (mounts)
# and, for each disk, once more through Components.Harddisk (getMountedPartitions) on the interface thread; reading /proc/mounts
# takes whole seconds while a mount (stick, disk, network) holds the mount lock. In receiver logs: 92 of receivers, median
# 4 s, up to 11 s, at ~20 s after boot. Now the reads (mounts and names) go on a thread, and the choices are put on the
# interface thread (reactor.callFromThread, as at _at_disk). What the user sees remains: until then the choices are those
# put at creeaza_setarea (same places, without disk names), then the same as before.
def _citeste_alegerile():
	"""On thread: (list of mounts, {point: disk name})."""
	lista = montari()
	return lista, dict((punct, _nume_disc(punct)) for punct, _ro in lista)


_inventar_lacat = threading.Lock()
_inventar_cerut = threading.Event()
_inventar_generatie = 0
_inventar_pornit = False


def _opreste_inventarul():
	# Wake worker from rest; a read already entered in system does
	# not wait on exit, and its result can no longer reach configuration.
	_inventar_cerut.set()


_la_oprire.append(_opreste_inventarul)


def _pune_inventarul(generatie, date, eroare):
	if inchis() or generatie != _inventar_generatie:
		return
	if eroare is not None:
		_jurnal("alegerile: %r" % (eroare,))
	else:
		_reimprospateaza(*date)


def _citeste_inventarul(reactor):
	"""Single dedicated worker, no waiting for UI or guide writing."""
	global _inventar_pornit
	try:
		while True:
			_inventar_cerut.wait()
			with _inventar_lacat:
				if inchis():
					return
				generatie = _inventar_generatie
				_inventar_cerut.clear()
			date = eroare = None
			try:
				date = _citeste_alegerile()
			except Exception as e:
				eroare = e
			if not inchis():
				try:
					reactor.callFromThread(_pune_inventarul, generatie, date, eroare)
				except Exception as e:
					_jurnal("livrarea alegerilor: %r" % (e,))
			date = eroare = None
	finally:
		with _inventar_lacat:
			_inventar_pornit = False


def _reimprospateaza_pe_fir():
	global _inventar_generatie, _inventar_pornit
	if inchis():
		return
	if threading.current_thread() is not threading.main_thread():
		try:
			from twisted.internet import reactor
			reactor.callFromThread(_reimprospateaza_pe_fir)
		except ImportError:
			pass
		return
	# Temporary root of CLI/tests remains synchronous. On real
	# system not even existence check of mounts is done on UI.
	if MONTARI != "/proc/mounts":
		_reimprospateaza()
		return
	try:
		from twisted.internet import reactor
	except ImportError:
		return
	with _inventar_lacat:
		if inchis():
			return
		_inventar_generatie += 1
		_inventar_cerut.set()
		if _inventar_pornit:
			return
		_inventar_pornit = True
		try:
			import _thread
			_thread.start_new_thread(_citeste_inventarul, (reactor,))
		except Exception as e:
			_inventar_pornit = False
			_jurnal("alegerile pe fir: %r" % (e,))


def _cand_salveaza(el):
	if _stare["scriu"]:
		return
	aplica("alegere")


def creeaza_setarea(cale_ghid=None):
	"""From mytest.py, immediately after config.misc.epgcache_filename and before plugins: setting location, saved choice
	kept when disk missing, passing old user-chosen path into setting and effective path into epgcache_filename."""
	from Components.config import config, ConfigSelection

	class AlegereLocGhid(ConfigSelection):
		# move happens on Save (Green on TV, "Save" in web), not on every left/right press
		def save(self):
			ConfigSelection.save(self)
			_cand_salveaza(self)

	# Real mounts come after boot, on worker. ConfigSelection keeps
	# saved value even if its disk hasn't appeared yet.
	lista_initiala = [] if MONTARI == "/proc/mounts" else None
	el = AlegereLocGhid(default=INTERN, choices=alegeri(cu_nume=False, lista=lista_initiala))
	# saved even when "intern": no saved value = setting didn't exist yet (only then old path is taken)
	el.save_forced = True
	config.misc.hds_epg_loc = el
	salvat = el.saved_value
	if salvat and el.value != salvat:
		el.setChoices(alegeri(salvat, cu_nume=False, lista=lista_initiala), default=INTERN)
		el.value = salvat
	if not salvat and cale_ghid is not None:
		vechi = cale_ghid.value
		if vechi and vechi not in (CALE, CALE_VECHE):
			loc = loc_din_cale(vechi)
			if loc != INTERN:
				el.setChoices(alegeri(loc, cu_nume=False, lista=lista_initiala), default=INTERN)
				el.value = loc
				ConfigSelection.save(el)
				_jurnal("calea aleasa inainte (%s) trece in setare: %s" % (vechi, loc))
	if cale_ghid is not None:
		# location held by our setting; epgcache_filename shows effective path. ConfigText does not notify on .value
		# = ..., so plugin change is seen at save() (and cancel puts it back, to effective path saved by _mirror)
		cale_ghid.callNotifiersOnSaveAndCancel = True
	if lista_initiala is not None:
		_oglindeste(CALE)
	else:
		_oglindeste(cale_pentru(el.value)[0])
	return el


def la_calea_ghidului(el):
	"""Notifier config.misc.epgcache_filename (mytest.setEPGCachePath). First call: guide on chosen location.
	Then: plugin changed path -> pass to our setting and guide moves."""
	if _stare["scriu"]:
		return
	if _stare["cale"] is None:
		aplica()
		return
	_din_plugin(el.value)


def _din_plugin(cale):
	if _stare["scriu"] or not cale:
		return
	try:
		from Components.config import config
		setarea = config.misc.hds_epg_loc
	except Exception:
		return
	if _stare["cale"] and str(cale).strip() == _stare["cale"]:
		# effective path, set by us in plugin settings (_mirror): a save or cancel there is not a choice (otherwise,
		# with chosen stick missing, PATH would seem "internal memory" and stick choice would be lost)
		_oglindeste(_stare["cale"])
		return
	loc = loc_din_cale(cale)
	_jurnal("locul ghidului schimbat dintr-un plugin: %s -> %s" % (cale, loc))
	if loc != setarea.value:
		setarea.setChoices(alegeri(loc), default=INTERN)
		setarea.value = loc
		setarea.save()  # move guide (apply("choice"))
	else:
		_oglindeste(cale_pentru(loc)[0])


def _la_pathdb(el):
	_din_plugin(el.value)


def _la_epgcachepath(el):
	_din_plugin(os.path.join(el.value or "", NUME_FISIER))


def _verifica():
	"""Location again (disk inserted or removed, clock, standby), only after boot has placed the guide (la_calea_ghidului); does
	not crash: the guide write after it does not depend on it."""
	if _stare["cale"] is None:
		return
	try:
		aplica()
	except Exception as e:
		_jurnal("verificarea locului: %r" % (e,))


def _la_disc(*argumente):
	# disks mounted and removed on their thread: checked now and once more in 3 s
	if inchis():
		return
	if threading.current_thread() is not threading.main_thread():
		try:
			from twisted.internet import reactor
			reactor.callFromThread(_la_disc, *argumente)
		except ImportError:
			pass
		return
	_cache()
	if inchis():
		return
	_reimprospateaza_pe_fir()
	_verifica()
	try:
		from enigma import eTimer
		if _stare["verificare"] is None:
			t = eTimer()
			t.callback.append(lambda: (_reimprospateaza_pe_fir(), _verifica()))
			_stare["verificare"] = t
		_stare["verificare"].start(3000, True)
	except Exception:
		pass


def _leaga():
	"""After reading plugins: disks inserted/removed and plugin location settings (only changes)."""
	if not _stare["legat_disc"]:
		try:
			from Components.Harddisk import harddiskmanager
			harddiskmanager.on_partition_list_change.append(_la_disc)
			_stare["legat_disc"] = True
		except Exception as e:
			_jurnal("discurile: %r" % (e,))
	if not _stare["legat_pluginuri"]:
		try:
			from Components.config import config
			# ConfigText/ConfigDirectory do not notify on .value = ...: plugin that saves (Green) notifies via save()
			el = getattr(getattr(getattr(config, "plugins", None), "epgimport", None), "pathdb", None)
			if el is not None:
				el.callNotifiersOnSaveAndCancel = True
				el.addNotifier(_la_pathdb, initial_call=False)
			el = getattr(config.misc, "epgcachepath", None)
			if el is not None:
				el.callNotifiersOnSaveAndCancel = True
				el.addNotifier(_la_epgcachepath, initial_call=False)
			_stare["legat_pluginuri"] = True
		except Exception as e:
			_jurnal("pluginurile: %r" % (e,))
	_reimprospateaza_pe_fir()
	_oglindeste(_stare["cale"] or cale_pentru(INTERN)[0])


_spatiu_ocupat = False


def _alege_automat(point):
	"""Apply through the regular EPG save hook, without replacing an external choice."""
	from Components.config import config, configfile
	el = config.misc.hds_epg_loc
	if el.value == INTERN and not el.isChanged() and point in el.choices:
		el.value = point
		el.save()
		configfile.save()


def _verifica_spatiu():
	global _spatiu_ocupat
	if _spatiu_ocupat or inchis():
		return
	from Components import HdsAplicatiiStick as storage
	if not storage.automat():
		return
	from twisted.internet import reactor

	def done(point, guide):
		global _spatiu_ocupat
		_spatiu_ocupat = False
		if inchis() or not storage.automat() or not point:
			return
		try:
			from Components import HdsVodPoze
			HdsVodPoze.prefera(point)
			if guide and not _aplicare_in_curs:
				_alege_automat(point)
		except Exception as e:
			_jurnal("storage selection: %r" % (e,))

	def worker():
		point, guide = "", False
		try:
			point = storage.elibereaza()
			if point and not inchis():
				target, problem = cale_pentru(point)
				guide = not problem and not os.path.lexists(target) and not os.path.lexists(target + ".nou")
		except Exception as e:
			_jurnal("storage: %r" % (e,))
		reactor.callFromThread(done, point, guide)

	_spatiu_ocupat = True
	try:
		reactor.callInThread(worker)
	except Exception as e:
		_spatiu_ocupat = False
		_jurnal("storage worker: %r" % (e,))


def _laCeas():
	_verifica()
	if not _prea_devreme(NAND_CEAS_ORE) and salveaza():
		_jurnal("ghidul se scrie (dupa ceas)")


def _laStandby(element=None):
	# config.misc.standbyCounter increases on every standby entry: guide is written then (after standby power is often cut
	# from socket); first location (stick removed without us knowing)
	_verifica()
	if not _prea_devreme(NAND_STANDBY_ORE) and salveaza():
		_jurnal("ghidul se scrie (standby)")


def _ceasSpatiu(element=None):
	"""Start the one-minute free-space check (FAQ1612G) only while the user keeps the automatic move on; stop it
	when the option is turned off. Nothing runs for receivers where the option stays off (the factory value)."""
	try:
		from Components import HdsAplicatiiStick as storage
		pornit = bool(element.value) if element is not None else storage.automat()
		timer = _stare.get("spatiu")
		if pornit and timer is None and not inchis():
			from enigma import eTimer
			# Check the saved flag only. Filesystem work stays on the worker.
			timer = eTimer()
			timer.callback.append(_verifica_spatiu)
			timer.start(60000, False)
			_stare["spatiu"] = timer
		elif not pornit and timer is not None:
			timer.stop()
			_stare["spatiu"] = None
	except Exception as e:
		_jurnal("spatiu: %r" % (e,))


def porneste():
	"""Rare guide writing: once every SALVARE_ORE hours and at standby entry; disks and plugins (_link).
	Called once, from mytest.py, after reading plugins."""
	_cache()
	if inchis() or threading.current_thread() is not threading.main_thread():
		return
	try:
		from enigma import eTimer
		if _stare["ceas"] is None:
			ceas = eTimer()
			ceas.callback.append(_laCeas)
			ceas.start(SALVARE_ORE * 3600 * 1000, False)
			_stare["ceas"] = ceas
			# Check the saved flag only. Filesystem work stays on the worker.
			timer = eTimer()
			timer.callback.append(_verifica_spatiu)
			timer.start(60000, False)
			_stare["spatiu"] = timer
	except Exception as e:
		_jurnal("ceasul: %r" % (e,))
	# FAQ1612G: the free-space check runs only while the automatic move is on, and follows the setting.
	_ceasSpatiu()
	try:
		from Components.config import config
		if not _stare.get("spatiu_notificare"):
			config.usage.hds_spatiu_automat.addNotifier(_ceasSpatiu, initial_call=False)
			_stare["spatiu_notificare"] = True
	except Exception as e:
		_jurnal("spatiu: %r" % (e,))
	try:
		from Components.config import config
		if not _stare["standby"]:
			config.misc.standbyCounter.addNotifier(_laStandby, initial_call=False)
			_stare["standby"] = True
	except Exception as e:
		_jurnal("standby: %r" % (e,))
	_leaga()
