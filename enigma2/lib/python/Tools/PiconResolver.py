# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
# The search and memory of image logos remain here, separate from theme renderers. For
# the picon template, only picon is searched, on mounted disks and in fixed locations.
# Another set is searched only when its renderer explicitly requests that folder.
from collections import OrderedDict
from threading import Event, Lock, RLock
from Tools.Directories import fileExists, eEnv
import os
import time
import sys
import re


class _LucratorSigle:
	"""Start without waiting for the new thread's GIL; termination can be waited for only from outside the drawing."""
	def __init__(self, target, args=()):
		self._gata = Event()
		self._target, self._args = target, args

	def start(self):
		import _thread
		try:
			_thread.start_new_thread(self._ruleaza, ())
		except Exception:
			self._gata.set()
			raise

	def _ruleaza(self):
		try:
			self._target(*self._args)
		finally:
			self._gata.set()

	def is_alive(self):
		return not self._gata.is_set()

	def join(self, timeout=None):
		self._gata.wait(timeout)


def sigle_pornite():
	"""The "Channel logos (picons)" setting; without setting (PC tests, other code) or on any error: yes."""
	try:
		import sys
		return bool(sys.modules["Components.config"].config.usage.hds_piconuri.value)
	except Exception:
		return True


# Logo folders in search order; %s is the folder name.
CAI_SIGLE = (eEnv.resolve('${datadir}/enigma2/%s/'),
	'/media/hdd/%s/',
	'/media/usb/%s/',
	'/media/mmc/%s/',
	'/media/cf/%s/',
	'/%s/',
	'/data/%s/')
# mount roots; in tests they can be replaced with temporary folders
RADACINI_MEDIA = ("/media", "/run/media")
DOSARE_SIGLE = ("picon",)

# Plugins receive full paths here, without the template used by the Picon class.
searchPaths = tuple(cale % "picon" for cale in CAI_SIGLE)
_cai_pluginuri = []


def adaugaCaleSigle(cale):
	"""A plugin announces its logo folder, without modifying the image folders."""
	cale = os.fspath(cale)
	if not isinstance(cale, str) or not cale or not os.path.isabs(cale):
		return False
	cale = os.path.join(os.path.normpath(cale), "")
	with _zavor:
		if cale in _cai_pluginuri:
			return False
		_cai_pluginuri.append(cale)
		resetPiconPath()
	return True

# reference types of streams that also carry the DVB part (SID, TSID, ONID, namespace)
TIPURI_FLUX = ("4097", "5001", "5002", "5003", "8193", "8739")
# the players an IPTV source can use (Player and picons); the DVB part of the reference is the same for all three
TIPURI_PLAYER_IPTV = ("4097", "5001", "5002")
# radio service types (like the image's radio list)
TIPURI_RADIO = ("2", "a", "A")


def _dvb_releu_local(cale, baza):
	"""Return a canonical DVB reference only for the same service on a local HTTP relay."""
	from urllib.parse import unquote, urlsplit
	try:
		url = urlsplit(unquote(cale))
		if url.scheme != "http" or url.hostname not in ("127.0.0.1", "localhost", "::1"):
			return ""
		if url.username is not None or url.port == 0:
			return ""
		canal = unquote(url.path)
		if not re.fullmatch(r"/1:0:(?:[0-9A-Fa-f]{1,8}:){8}", canal):
			return ""
		campuri = canal[1:-1].split(":")
		if any(int(campuri[i], 16) != int(baza[i], 16) for i in (3, 4, 5)):
			return ""
		return ":".join("%X" % int(c, 16) for c in campuri) + ":"
	except ValueError:
		return ""


def nume_sigle(sref):
	"""Filename (without .png) tried for a reference, in order: exact, with service type 1, for streams with
	reference type 1. Empty list for a reference without DVB fields."""
	campuri = str(sref or "").split(":", 11)
	if len(campuri) < 10:
		return []
	baza = campuri[:10]
	cale = campuri[10] if len(campuri) > 10 else ""
	nume = []

	def adauga(c):
		n = "_".join(c).rstrip("_")
		if n and n not in nume:
			nume.append(n)
	adauga(baza)
	if baza[2] not in ("1", "0"):
		c = list(baza)
		c[2] = "1"
		adauga(c)
	# Same IPTV channel under the other two players: logos saved for one player stay visible after a player switch.
	if baza[0] in TIPURI_PLAYER_IPTV:
		for tip in TIPURI_PLAYER_IPTV:
			if tip != baza[0]:
				c = list(baza)
				c[0] = tip
				adauga(c)
	if baza[0] in TIPURI_FLUX:
		c = list(baza)
		c[0] = "1"
		adauga(c)
		if c[2] not in ("1", "0"):
			c[2] = "1"
			adauga(c)
	# Some lists have the subnet in the last four digits of the namespace.
	for c in list(nume):
		campuri = c.split("_")
		try:
			namespace = int(campuri[6], 16)
		except (ValueError, IndexError):
			continue
		if namespace & 0xffff:
			campuri[6] = "%X" % (namespace & 0xffff0000)
			adauga(campuri)
	# Keep all outer matches first, including player and namespace variants.
	# Only a path starting with an encoded DVB type can carry a relay reference.
	if cale and ("/1%" in cale or "%2f1%" in cale.lower()):
		dvb = _dvb_releu_local(cale, baza)
		if dvb:
			for n in nume_sigle(dvb):
				if n not in nume:
					nume.append(n)
	return nume


def nume_dupa_canal(nume):
	"""Logo name by channel: ASCII without diacritics, lowercase letters and digits."""
	import unicodedata
	text = unicodedata.normalize("NFKD", str(nume or "")).encode("ascii", "ignore").decode("ascii")
	for semn, cuvant in (("&", "and"), ("+", "plus"), ("*", "star")):
		text = text.replace(semn, cuvant)
	return "".join(c for c in text.lower() if "a" <= c <= "z" or "0" <= c <= "9")


def nume_cautate_canal(nume):
	"""Full name, then without quality suffix, if it exists."""
	n = nume_dupa_canal(nume)
	rez = [n] if n else []
	for coada in ("fhd", "uhd", "hd", "sd", "4k"):
		if n.endswith(coada) and len(n) > len(coada):
			rez.append(n[:-len(coada)])
			break
	return rez


def nume_canal(sref):
	"""Name from the service list; for streams, also the name added after the address from the reference."""
	try:
		from enigma import eServiceCenter, eServiceReference
		ref = eServiceReference(sref)
		info = eServiceCenter.getInstance().info(ref)
		nume = info.getName(ref) if info else ""
		if nume:
			return nume
	except Exception:
		pass
	campuri = str(sref or "").split(":", 11)
	if campuri[0] in TIPURI_FLUX and len(campuri) > 11:
		from urllib.parse import unquote
		return unquote(campuri[11])
	return ""


_dosare = {}
_cautari = OrderedDict()
_zavor = RLock()
_generatie = 0
_manager_disc = None
# OPT1 (0.8.0, Eduard 28.11.2026 08:58): folder -> list of folders before resetPiconPath. The channel list calls resetPiconPath
# on every open (ServiceList.onShow), so the first icon after the refresh rebuilds the list on the interface thread
# (_cai_sigle: /proc/mounts, disks, isdir on each mount): in receiver logs 0.7.9, 35 of receivers with "isdir <- _existente
# <- Screen.show/execBegin" and 9 in _montari_sigle. Now, while the background thread rebuilds the list, the previous one is
# used (without disk); if the new list turns out different, search results are forgotten (generation increases), so no icon
# remains found or unfound after the old list. Without the old list (first boot) it remains as before.
_vechi = {}
MAX_CAUTARI = 2048
VIATA_CAUTARII = 60


def generatie_sigle():
	"""Number of disk or icon changes; no disk access."""
	return _generatie


def _disc_schimbat(fel, partitie):
	if fel in ("add", "remove", "change"):
		resetPiconPath()


def _leaga_discurile():
	global _manager_disc
	if _manager_disc is None:
		try:
			from Components.Harddisk import harddiskmanager
			if _disc_schimbat not in harddiskmanager.on_partition_list_change:
				harddiskmanager.on_partition_list_change.append(_disc_schimbat)
			_manager_disc = harddiskmanager
		except (ImportError, AttributeError):
			pass


def _montari_sigle():
	"""Known mounts and usual locations, without traversing disks."""
	_leaga_discurile()
	montari = set()
	if _manager_disc is not None:
		try:
			montari.update(p.mountpoint for p in
				_manager_disc.getMountedPartitions() if p.mountpoint)
		except (AttributeError, OSError):
			pass
	# Include si montarile facute manual, in afara managerului de discuri.
	try:
		with open("/proc/mounts", "r") as f:
			for linie in f:
				campuri = linie.split()
				if len(campuri) > 1:
					cale = campuri[1]
					for cod, semn in (("\\040", " "), ("\\011", "\t"),
						("\\134", "\\")):
						cale = cale.replace(cod, semn)
					montari.add(cale)
	except OSError:
		pass
	for radacina in RADACINI_MEDIA:
		try:
			intrari = os.listdir(radacina)
		except OSError:
			continue
		for intrare in intrari:
			cale = os.path.join(radacina, intrare)
			montari.add(cale)
			# Network and user mounts have one more level.
			if intrare in ("net", "autofs") or radacina == "/run/media":
				try:
					montari.update(os.path.join(cale, n) for n in os.listdir(cale))
				except OSError:
					pass
	return sorted(montari)


# HDSatelit 0.7.6 (FRZ, report 2149, SF8008 0.7.5): the interface thread stayed 12,2 s at boot with the frame in isdir <- Screen.execBegin
# (first icon of the bar). dosare_sigle performed isdir on <mount>/picon for EVERY mount from /proc/mounts, on the thread requesting
# the icon, and again every minute: a dead network mount (cifs, nfs, autofs trying to mount) or a sleeping disk holds stat() for
# whole seconds. Now network mounts are checked only on a background thread, and after the first list (local disks only) the
# one-minute refresh also runs on the background thread: whoever requests an icon receives the list available until then.
FS_RETEA = frozenset(("cifs", "smb3", "smbfs", "nfs", "nfs4", "autofs", "fuse.sshfs", "sshfs", "davfs", "fuse.davfs2",
	"fuse.rclone", "9p", "ncpfs", "afs", "ceph", "glusterfs", "fuse.glusterfs"))
DOSARE_RETEA = ("/media/net/", "/media/autofs/", "/autofs/", "/mnt/net/", "/mnt/autofs/")
_fire_sigle = {}        # folder -> the thread that rebuilds its list


def _montari_retea():
	"""Network mount paths in /proc/mounts (by filesystem type)."""
	rez = set()
	try:
		with open("/proc/mounts", "r") as f:
			for linie in f:
				campuri = linie.split()
				if len(campuri) > 2 and campuri[2] in FS_RETEA:
					cale = campuri[1]
					for cod, semn in (("\\040", " "), ("\\011", "\t"), ("\\134", "\\")):
						cale = cale.replace(cod, semn)
					rez.add(os.path.normpath(cale))
	except OSError:
		pass
	return rez


def _e_retea(cale, retea):
	"""True when the folder is on a network mount (or under usual network folders)."""
	c = os.path.normpath(cale)
	if any((c.replace(os.sep, "/") + "/").startswith(d) for d in DOSARE_RETEA):
		return True
	while c:
		if c in retea:
			return True
		sus = os.path.dirname(c)
		if sus == c:
			break
		c = sus
	return False


def _cai_sigle(dosar):
	"""(local paths, network paths) in search order: image folders, then mounts."""
	montari = _montari_sigle()
	retea = _montari_retea()
	altele = [c % dosar for c in CAI_SIGLE]
	altele.extend(os.path.join(m, dosar, "") for m in montari)
	if dosar == "picon":
		with _zavor:
			altele.extend(_cai_pluginuri)
	locale, de_retea = [], []
	for cale in altele:
		# Internal data may appear after init; their first check remains on the worker.
		(de_retea if cale.replace(os.sep, "/").startswith("/data/") or _e_retea(cale, retea) else locale).append(cale)
	return locale, de_retea, altele


def _existente(cai):
	gasite, vazute = [], set()
	for cale in cai:
		cale = os.path.join(os.path.normpath(cale), "")
		if os.path.isdir(cale):
			cheie = os.path.normcase(os.path.realpath(cale))
			if cheie not in vazute:
				vazute.add(cheie)
				gasite.append(cale)
	return gasite


def _reface(dosar):
	"""On the background thread: full list (and network mounts), cached if disks have not changed in the meantime."""
	global _generatie
	try:
		acum = time.time()
		with _zavor:
			generatie = _generatie
		_locale, _retea, toate = _cai_sigle(dosar)
		gasite = _existente(toate)
		with _zavor:
			if generatie == _generatie:
				precedent = _dosare.get(dosar)
				vechi = _vechi.pop(dosar, precedent[1] if precedent is not None else None)
				_dosare[dosar] = (acum, gasite)
				if vechi is not None and list(vechi) != list(gasite):
					# OPT1: searches performed with the old list are no longer valid
					_generatie += 1
					_cautari.clear()
					_index.clear()
					_index_cerut.clear()
				return True
	except Exception as e:
		print("[PiconResolver] dosarele de sigle: %s" % e)
	return False


def _reface_pregatit(dosar):
	"""Boot preparation thread: a resetPiconPath that arrived while working (ServiceList.onShow, plugin) discards the result, so
	it resumes, at most 3 times, until a list remains for whoever requests the first icon."""
	for _ in range(3):
		if _reface(dosar):
			return
		with _zavor:
			if dosar in _dosare:
				return


def _porneste_refacerea(dosar, tinta=None):
	with _zavor:
		fir = _fire_sigle.get(dosar)
		if fir is not None and fir.is_alive():
			return False
		fir = _LucratorSigle(target=tinta or _reface, args=(dosar,))
		_fire_sigle[dosar] = fir
	fir.start()
	return True


def pregateste_sigle(dosar="picon"):
	"""JRZ0112D (e8bb06f6, 41aacdae; SF8008 and 12 models, 0.8.0): the first list of icon folders was made on the interface thread,
	at the first icon requested from Screen.execBegin (isdir on every disk and mount, seconds on a sleeping disk or slow usb). Started from
	mytest immediately after the theme, the list is made on the background thread; whoever requests an icon finds the list ready (or makes
	the list itself, as before, if the thread hasn't finished). It does not wait and does not touch the disk on the caller's thread."""
	with _zavor:
		if dosar in _dosare or dosar in _vechi:
			return False
	try:
		return _porneste_refacerea(dosar, _reface_pregatit)
	except Exception:
		return False


# SGL0712A (07.12.2026; forum 787, Vu+ Zero 4K, 0.8.0 with Update 6): from 03edbbeb3 the channel list no longer calls
# resetPiconPath on open (AS399: the large index was re-read every time, ~10 s of processor). With this, the folder
# re-verification at open, which 0.7.9 always did, is also gone: an icon folder that appeared after the first list (stick
# mounted after hotplug event, or after the list made at boot) was missing until the one-minute refresh. Now opening the
# list re-verifies ONLY the folders, on the background thread, via path OPT1 (_vechi): the list so far remains to be used, and
# the generation increases only if the list turns out different (then the channel list redraws itself). The index and
# search results remain untouched, so a warm open does not search or re-read anything extra.
REVERIFICARE_DOSARE_S = 2.0


def reverifica_dosare(dosar="picon"):
	"""Opening the channel list: the folder list is rebuilt on the background thread if it is at least
	REVERIFICARE_DOSARE_S seconds old. No disk and no waiting on the caller's thread."""
	with _zavor:
		e = _dosare.get(dosar)
		if e is None or 0 <= time.time() - e[0] < REVERIFICARE_DOSARE_S:
			return False
		fir = _fire_sigle.get(dosar)
		if fir is not None and fir.is_alive():
			return False
		_vechi[dosar] = list(e[1])
		del _dosare[dosar]
	try:
		return _porneste_refacerea(dosar, _reface_pregatit)
	except Exception:
		with _zavor:
			if dosar not in _dosare and dosar in _vechi:
				_dosare[dosar] = (time.time(), _vechi.pop(dosar))
		return False


def dosare_sigle(dosar="picon"):
	"""Common folders; rebuilt at hotplug, list opening or after one minute (after the first list: on a background thread)."""
	acum = time.time()
	with _zavor:
		e = _dosare.get(dosar)
		generatie = _generatie
		vechi = _vechi.get(dosar) if e is None else None
	if e is not None and 0 <= acum - e[0] < 60:
		return e[1]
	if e is not None:
		_porneste_refacerea(dosar)
		return e[1]
	if vechi is not None:
		# OPT1: after resetPiconPath, the previous list while the thread rebuilds it (up, at _vechi)
		_porneste_refacerea(dosar)
		return list(vechi)
	locale, de_retea, _toate = _cai_sigle(dosar)
	gasite = _existente(locale)
	with _zavor:
		if generatie == _generatie:
			# with network mounts, the local list holds until the thread completes it (without waiting for the minute)
			_dosare[dosar] = (acum - (60 if de_retea else 0), gasite)
	if de_retea:
		_porneste_refacerea(dosar)
	return gasite


def getPiconPath(context=None):
	"""First existing icon folder or empty text; the image uses the same folders in all screens."""
	dosare = dosare_sigle()
	return dosare[0] if dosare else ""


# ASF0312A (03.12.2026; after Update 3, Vu+ Solo SE and Octagon SF8008, confirmed by two testers): icons in the channel list
# appeared at 1-2 s after EVERY open. The list calls resetPiconPath(lista_veche=True) at every open (ServiceList.onShow),
# and the generation increased every time: worker results (cauta_sigla_fundal, from JR7) and the index in memory, linked
# to the generation, were no longer valid, so the list was drawn without icons until the next tick (1,5 s). Other
# OE-Alliance images do not forget icons at list open (only when changing icon settings). Now, at open, the generation
# remains: known icons are shown immediately, and what could have changed is checked again in the background (folders,
# index and searches older than the open); the generation increases only when the folder list turns out different
# (_reface) or at a normal reset (hotplug, plugins, icon installation). An icon changed on disk appears at the next tick,
# as before; an unchanged one no longer disappears at all.
_reverifica = [0.0]     # the (monotonic) clock of the last list open: searches and index older than that are re-verified
# the number of list opens (written only by the interface thread), enters revizie_fundal: the list clears its image cache
# (ServiceList.hdsSigle -> invalidatePicons) and requests icons again, which come immediately from the results so far, and
# requests start the re-verification; without it an icon put on disk between two opens would not be requested at all
_deschideri = [0]


def resetPiconPath(lista_veche=False):
	"""Forget folders and results, including misses, for all screens. `lista_veche` (OPT1): folders so far remain to be used
	while the background thread rebuilds them (no disk on the thread requesting the icon), and results remain to be shown while
	re-verifying (ASF0312A, above)."""
	global _generatie
	with _zavor:
		if lista_veche:
			_reverifica[0] = time.monotonic()
			_deschideri[0] += 1
		else:
			_generatie += 1
		# OPT1: with lista_veche (channel list open, no disk change) the current list remains to be used while the background
		# thread rebuilds it (up, at _vechi); otherwise (hotplug, plugins, icon installation) as before
		_vechi.clear()
		if lista_veche:
			for d, e in _dosare.items():
				_vechi[d] = list(e[1])
		_dosare.clear()
		_cautari.clear()
		# index is re-read at the first miss after (no pause): disks have changed. At list open (ASF0312A) the current index
		# remains to be used while it is re-read in the background (cere_index sees it as older than _reverifica)
		if not lista_veche:
			_index.clear()
		_index_cerut.clear()


# HDSatelit 0.7.8 (PCN6, report robiul, forum 1591 #3354): icons named by reference, but written differently than exact search
# requires (lowercase letters in hex fields, .PNG, leading zeros) were not seen. The exact search above remains unchanged.
# In addition, a background thread reads local icon folders (os.listdir; network mounts do not) and keeps an index in memory:
# normalized name -> file path. The interface thread does NOT perform any disk access for the index: it reads it only when the exact search found nothing,
# and a match from the index does not enter the results memory (no extra check on the next call). As long as the index
# is not ready, the result is exactly the old one. The index does not clear memory and does not change the generation.
_index = {}             # folder -> (generation, clock, [normalized name table -> path, ...], all folders found)
_fire_index = {}        # folder -> the thread that reads the index
_index_cerut = {}       # folder -> clock of the last thread start
_citiri_index = {}      # last reading started; an older one does not publish over it
_zavor_index = Lock()   # only acquire(False): the interface thread never waits
_revizie_index = [0]    # increases when a published index differs from the previous one
VIATA_INDEXULUI = 60    # seconds; after that the index is re-read in the background, at the next request
PAUZA_INDEXULUI = 1.5   # seconds between two thread starts for the same folder
_NUME_CANONIC = re.compile(r"(?:0|[1-9A-F][0-9A-F]*)(?:_(?:0|[1-9A-F][0-9A-F]*))+\Z")


def _normalizat(baza):
	"""Index key of a filename without extension: hex fields without leading zeros, with uppercase letters;
	any other name with lowercase letters. Same function for files and searched names."""
	campuri = baza.split("_")
	if len(campuri) > 1:
		try:
			return "_".join("%X" % int(c, 16) for c in campuri)
		except ValueError:
			pass
	return baza.lower()


def _cheie_index(baza):
	# Already canonical references do not require int conversions for each field.
	if _NUME_CANONIC.fullmatch(baza):
		return baza
	return _normalizat(baza)


def _semn_dosar(cale):
	s = os.stat(cale)
	return (s.st_dev, s.st_ino, s.st_mtime_ns, s.st_ctime_ns)


def revizie_index():
	"""Number of icon index changes; memory only."""
	return _revizie_index[0]


_DOSAR_LAMEDB = "/etc/enigma2"
_TV = (1, 0x19, 0x16, 0x1F, 0x11)


def _sigle_dvb(tabele):
	"""Group local TV logos by triplet, retaining directory order for ties."""
	grupe = {}
	for tabela in tabele:
		for cheie, cale in tabela.items():
			if not cheie.startswith("1_0_") or not cheie.endswith("_0_0_0"):
				continue
			try:
				tip, sid, tsid, onid, ns = (int(x, 16) for x in cheie.split("_")[2:-3])
			except ValueError:
				continue
			if tip in _TV and sid:
				grupe.setdefault((sid, tsid, onid), []).append((ns, tip, cale))
	return grupe


def _apropiata(grupa, ns, tip):
	"""Prefer the exact namespace, then the nearest satellite within one degree."""
	orbita = ns >> 16
	ales, scor = "", None
	for alt, fel, cale in grupa:
		dist = 0
		if alt != ns:
			poz = alt >> 16
			if not (0 <= orbita < 3600 and 0 <= poz < 3600):
				continue
			d = abs(orbita - poz)
			dist = min(d, 3600 - d)
			if dist > 10:
				continue
		rang = (alt != ns, dist, fel != tip, fel != 1, fel, alt)
		if scor is None or rang < scor:
			ales, scor = cale, rang
	return ales


def _semn_lamedb():
	for nume in ("lamedb5", "lamedb"):
		try:
			return nume, _semn_dosar(os.path.join(_DOSAR_LAMEDB, nume))
		except OSError:
			continue


def _nume_complet(nume):
	"""Keep non-Latin letters when matching service names across transponders."""
	import unicodedata
	text = unicodedata.normalize("NFKD", nume or "").casefold()
	return "".join(c for c in text if c.isalnum() or c in "+&*")


def _aceeasi_sigla(a, b):
	"""Identical duplicates are common in DVB packs. Only compare small local files."""
	try:
		marime = os.path.getsize(a)
		if marime != os.path.getsize(b) or not 0 < marime <= 256 * 1024:
			return False
		with open(a, "rb") as f, open(b, "rb") as g:
			return f.read(marime) == g.read(marime)
	except OSError:
		return False


def _dupa_lamedb(grupe):
	"""Reuse the scan reader on the index worker. Skip conflicting logo names."""
	from Components.HdsCautareTv import citeste_lamedb
	dupa_nume, lipsa = {}, {}
	for (ns, tsid, onid), servicii in (citeste_lamedb(_DOSAR_LAMEDB) or {}).items():
		for sid, (nume, tip) in servicii.items():
			if tip not in _TV:
				continue
			n = _nume_complet(nume)
			if len(n) < 4:
				continue
			k = (sid, tsid, onid)
			cale = _apropiata(grupe.get(k, ()), ns, tip)
			if not cale:
				lipsa[k + (ns,)] = n
			else:
				veche = dupa_nume.setdefault(n, cale)
				if veche and veche != cale and not _aceeasi_sigla(veche, cale):
					dupa_nume[n] = ""
	return dupa_nume, {k: dupa_nume[n] for k, n in lipsa.items() if dupa_nume.get(n)}


def _tabela_locala(cale, memorate, subdosar):
	"""Cache each immediate subdirectory separately, including changes inside it."""
	semn = _semn_dosar(cale)
	veche = memorate.get(cale)
	if veche and veche[0] == semn:
		return veche
	fisiere, copii = [], []
	with os.scandir(cale) as it:
		for e in it:
			if e.is_symlink():
				continue
			if e.is_file(follow_symlinks=False):
				if e.name.lower().endswith(".png"):
					fisiere.append(e.name)
			elif not subdosar and e.is_dir(follow_symlinks=False) and not e.name.startswith("."):
				copii.append(os.path.join(cale, e.name, ""))
	tabela = {}
	for fisier in sorted(fisiere):
		baza = fisier[:-4]
		if subdosar:
			for cheie in nume_cautate_canal(baza):
				tabela.setdefault(cheie, cale + fisier)
		elif baza:
			tabela.setdefault(_cheie_index(baza), cale + fisier)
	return semn if _semn_dosar(cale) == semn else None, tabela, sorted(copii)


def _citeste_index(dosar):
	"""On the background thread: lists LOCAL icon folders and publishes the index, if disks have not changed in the meantime.
	Folders on network mounts do not enter the index: there, only the exact search on HEAD remains."""
	try:
		citire = _citiri_index.get(dosar, 0) + 1
		_citiri_index[dosar] = citire
		generatie = _generatie
		dosare = dosare_sigle(dosar)
		retea = _montari_retea()
		tabele = []
		precedent = _index.get(dosar)
		memorate = precedent[5] if precedent is not None and precedent[0] == generatie and len(precedent) > 5 else {}
		detalii, copii = {}, []
		for cale in dosare:
			if _e_retea(cale, retea) or _e_retea(os.path.realpath(cale), retea):
				continue
			try:
				detalii[cale] = _tabela_locala(cale, memorate, False)
			except OSError:
				continue
			tabele.append(detalii[cale][1])
			if dosar == "picon":
				for sub in detalii[cale][2]:
					if _e_retea(sub, retea) or _e_retea(os.path.realpath(sub), retea) or os.path.islink(sub):
						continue
					try:
						detalii[sub] = _tabela_locala(sub, memorate, True)
						copii.append(detalii[sub][1])
					except OSError:
						continue
		semn = _semn_lamedb() if dosar == "picon" and tabele else None
		if precedent and len(precedent) > 8 and precedent[8] == semn and precedent[5] == detalii and precedent[3] == tuple(dosare):
			dvb = precedent[6]
		else:
			grupe = _sigle_dvb(tabele)
			nume, lipsa = {}, {}
			if grupe and semn:
				try:
					nume, lipsa = _dupa_lamedb(grupe)
				except Exception as e:
					print("[PiconResolver] lamedb: %s" % type(e).__name__)
			dvb = (grupe, nume, lipsa)
		if generatie != _generatie or _citiri_index.get(dosar) != citire:
			return
		vechi = _index.get(dosar)
		fisiere = frozenset(cale for tabela in tabele + copii for cale in tabela.values())
		_index[dosar] = (generatie, time.monotonic(), tabele, tuple(dosare), fisiere, detalii, dvb, copii, semn)
		if vechi is None or vechi[2] != tabele or vechi[6:8] != (dvb, copii):
			_revizie_index[0] += 1
	except Exception as e:
		print("[PiconResolver] indexul siglelor: %s" % e)
	finally:
		_fire_index.pop(dosar, None)


def cere_index(dosar="picon"):
	"""Starts reading the index in the background when missing or old. No disk and no waiting: memory only and, at
	most once every PAUZA_INDEXULUI seconds, starting a thread."""
	acum = time.monotonic()
	e = _index.get(dosar)
	# folders found in the meantime (e.g. a network mount found in the background) require index re-reading
	d = _dosare.get(dosar)
	if (e is not None and e[0] == _generatie and 0 <= acum - e[1] < VIATA_INDEXULUI and e[1] > _reverifica[0]
			and (d is None or tuple(d[1]) == e[3])):
		return False
	ultima = _index_cerut.get(dosar)
	if ultima is not None and 0 <= acum - ultima < PAUZA_INDEXULUI:
		return False
	if not _zavor_index.acquire(False):
		return False
	try:
		if dosar in _fire_index and _fire_index[dosar].is_alive():
			return False
		fir = _LucratorSigle(target=_citeste_index, args=(dosar,))
		_fire_index[dosar] = fir
		_index_cerut[dosar] = acum
	finally:
		_zavor_index.release()
	try:
		fir.start()
	except Exception as e:
		_fire_index.pop(dosar, None)
		print("[PiconResolver] firul indexului: %s" % e)
		return False
	return True


ASTEPTARE_INDEX_S = 10.0


def pregateste_index(dosar="picon"):
	"""VDU1412A 15.12 (boot stage, Components/HdsEtapaPornire.py): the index is read ON THE SPOT, on the caller's thread, before the
	interface, when no one is pressing anything. Otherwise, only the first channel list would start it (cere_index), and its publication
	(the revision always increases the first time, even with an empty index) redrew the open list: on Viper .122 the list appeared at
	~250 ms and kept changing until 0,6-1,1 s. If a thread is already reading it (started by the bar icon), it waits at most
	ASTEPTARE_INDEX_S (in the stage no one is pressing; vdu9: without waiting the step did nothing). -> True if ready."""
	if dosar in _index:
		return True
	fir = _fire_index.get(dosar)
	if fir is not None and fir.is_alive():
		fir.join(ASTEPTARE_INDEX_S)
		if dosar in _index or (_fire_index.get(dosar) is not None and _fire_index[dosar].is_alive()):
			return dosar in _index
	# vdu10 on .122: the thread started by the bar icon ends without publishing when the folder list is rebuilt in the
	# meantime (different generation); then the index is read here, at most twice
	for _i in range(2):
		_index_cerut[dosar] = time.monotonic()
		_citeste_index(dosar)
		if dosar in _index:
			return True
	return False


def sigla_din_index(sref, dosar="picon", nume=None):
	"""Icon path from the memory index (local folders only), or "". Without any disk access, without lock and without
	enigma services: the channel name is received already found (name), not requested here; eServiceCenter.info()
	on a recording (/media/net/.../film.ts) reads .meta from disk. References with file paths do not use the index: for
	them, only what the HEAD search finds remains."""
	e = _index.get(dosar)
	if e is None or e[0] != _generatie:
		return ""
	campuri = str(sref or "").split(":", 10)
	if len(campuri) > 10 and campuri[10].startswith("/"):
		return ""
	cautate = [_normalizat(n) for n in nume_sigle(sref)]
	dupa_nume = nume_cautate_canal(nume)
	cautate.extend(dupa_nume)
	for cheie in cautate:
		for tabela in e[2]:
			cale = tabela.get(cheie)
			if cale:
				return cale
	if len(e) < 8:
		return ""
	if e[7]:
		if dupa_nume and "plutotv" in dupa_nume[0]:
			dupa_nume.extend(nume_cautate_canal(dupa_nume[0].replace("plutotv", "")))
		for cheie in dupa_nume:
			for tabela in e[7]:
				if cheie in tabela:
					return tabela[cheie]
	if (len(campuri) >= 10 and campuri[:2] == ["1", "0"] and campuri[7:10] == ["0"] * 3
			and (len(campuri) == 10 or not campuri[10])):
		try:
			tip, sid, tsid, onid, ns = (int(x, 16) for x in campuri[2:7])
		except ValueError:
			return ""
		if tip in _TV and sid:
			grupe, nume_db, lipsa = e[6]
			k = (sid, tsid, onid)
			return (_apropiata(grupe.get(k, ()), ns, tip)
				or nume_db.get(_nume_complet(nume), "") or lipsa.get(k + (ns,), ""))
	return ""


def fisier_memorat(cale, dosar="picon"):
	"""Only a recent positive result; an unknown path remains to be verified."""
	e = _index.get(dosar)
	return bool(e is not None and len(e) > 4 and e[0] == _generatie
		and 0 <= time.monotonic() - e[1] < 2.0 and cale in e[4])


def nume_memorat(sref, dosar="picon"):
	"""Channel name found by the last search of this reference (results memory), or None. Memory only."""
	mem = _cautari.get((sref, dosar, None))
	return mem[2] if mem is not None and len(mem) > 2 else None


def _dosare_locuri():
	"""Icon folders of locations added by extensions (Components/HdsLocuriLista.py); JPEG can also be there."""
	try:
		from Components.HdsLocuriLista import dosareSigle
		return dosareSigle()
	except Exception:
		return []


def cauta_sigla(sref, dosar="picon", nume=None):
	"""Service icon path, or "" when there is none. By reference, then by explicit or found name."""
	if sref and not isinstance(sref, str) and hasattr(sref, "toString"):
		# eServiceReference received directly: str() does not give the reference
		sref = sref.toString()
	sref = str(sref or "")
	cheie = (sref, dosar, nume)
	acum = time.monotonic()
	with _zavor:
		mem = _cautari.get(cheie)
		if mem is not None:
			_cautari.move_to_end(cheie)
	if mem is not None and 0 <= acum - mem[0] < VIATA_CAUTARII:
		if not mem[1]:
			return _din_index(sref, dosar, mem[2] if len(mem) > 2 else nume) or _sigla_extensiei(sref, dosar)
		if fileExists(mem[1]):
			return mem[1]
	g = generatie_sigle()
	png = _cauta_locala(sref, dosar, nume)
	# channel name found at a miss is kept next to it: the index does not request it again
	canal = _canal_aflat.pop(sref, nume) if nume is None else nume
	with _zavor:
		if g == _generatie:
			_cautari[cheie] = (acum, png, canal)
			_cautari.move_to_end(cheie)
			while len(_cautari) > MAX_CAUTARI:
				_cautari.popitem(last=False)
	if png:
		return png
	return _din_index(sref, dosar, canal) or _sigla_extensiei(sref, dosar)


def _din_index(sref, dosar, nume):
	"""After an exact search miss: match from the memory index (no disk); requests re-reading it in the background
	when old (a deleted icon leaves the index at the next reading)."""
	try:
		png = sigla_din_index(sref, dosar, nume)
		cere_index(dosar)
		return png
	except Exception as e:
		print("[PiconResolver] indexul siglelor: %s" % e)
		return ""


_canal_aflat = {}       # reference -> channel name found by _cauta_locala, taken immediately by cauta_sigla


def _cauta_locala(sref, dosar, nume):
	cai = dosare_sigle(dosar)
	locuri = _dosare_locuri() if dosar == "picon" else []
	def gaseste(nume):
		for cale in cai:
			png = cale + nume + ".png"
			if fileExists(png):
				return png
		for cale in locuri:
			for extensie in (".png", ".jpg"):
				if fileExists(cale + nume + extensie):
					return cale + nume + extensie
		return ""

	for candidat in nume_sigle(sref):
		png = gaseste(candidat)
		if png:
			return png
	if nume is None:
		nume = nume_canal(sref)
		_canal_aflat[sref] = nume
	for candidat in nume_cautate_canal(nume):
		if candidat:
			png = gaseste(candidat)
			if png:
				return png
	return ""


def _sigla_extensiei(sref, dosar):
	# Icons brought in the background can appear between two local searches.
	if dosar == "picon":
		try:
			from Components import HdsIptvSigle
			return HdsIptvSigle.cautaFundal(sref)
		except Exception:
			pass
	return ""


_leaga_discurile()


def getPiconName(serviceRef):
	"""Name requested by plugins: service icon path (text), "" when there is none."""
	if not isinstance(serviceRef, str):
		serviceRef = serviceRef.toString() if hasattr(serviceRef, "toString") else str(serviceRef)
	return cauta_sigla(serviceRef) or ""


# Results for drawing are requested without any stat on the interface thread.
_cereri_fundal = OrderedDict()
_rezultate_fundal = OrderedDict()
_nume_fundal = OrderedDict()
_fir_fundal = False
_zavor_fundal = Lock()
_revizie_fundal = 0


# SGL0712A: a request that finds the results lock occupied (the worker is publishing right then) is not queued; so that a miss held by
# the native list until another event does not remain, their number enters the revision: the list requests again at the next tick.
_pierdute = [0]


def revizie_fundal():
	return _revizie_fundal + _deschideri[0] + _pierdute[0]


def _generatie_fundal():
	sigle = sys.modules.get("Components.HdsIptvSigle")
	return (_generatie, sigle.generatie() if sigle is not None else 0)


def _lucreaza_fundal(semn):
	global _fir_fundal, _revizie_fundal
	try:
		while True:
			with _zavor_fundal:
				if not _cereri_fundal:
					_fir_fundal = False
					return
				cheie, (ceruta, data) = _cereri_fundal.popitem(last=False)
			# SGL0712A (review V2): only a folder change (icon generation) makes the request old; an IPTV icon brought in the meantime (their
			# generation) does not discard the request, it searches with the current generation
			generatie = _generatie_fundal()
			if ceruta[0] != generatie[0]:
				continue
			sref, dosar, nume, fisier = cheie
			try:
				if fisier:
					png = next((c + fisier + ".png" for c in dosare_sigle(dosar)
						if fileExists(c + fisier + ".png")), "")
				else:
					png = _cauta_locala(sref, dosar, nume)
					if not png:
						png = sigla_din_index(sref, dosar, nume)
						# ASF0312A: the index can be the one from before the list re-open, not yet re-read; on the worker the
						# disk can be checked, so that a deleted icon does not remain found
						if png and not fileExists(png):
							png = ""
					png = png or _sigla_extensiei(sref, dosar)
				with _zavor_fundal:
					# with the same folders the result is published even if an IPTV icon arrived in the meantime (remains to be re-verified,
					# because its generation is the one from the start of the search); the revision increases only when what is shown changes
					if generatie[0] == _generatie_fundal()[0]:
						_rezultate_fundal[cheie] = (generatie, time.monotonic(), png)
						_rezultate_fundal.move_to_end(cheie)
						while len(_rezultate_fundal) > MAX_CAUTARI:
							_rezultate_fundal.popitem(last=False)
						# TAS2412A: "looks different" is told against what the screens were given with the request, not against "nothing yet".
						# With the index ready they already show this very logo, and one more revision made the channel list throw away and decode
						# again all its logos, then draw itself whole, at every new row the cursor reached (101 times for 100 rows down).
						if data != png:
							_revizie_fundal += 1
			except Exception as e:
				print("[PiconResolver] cautarea in fundal: %s" % type(e).__name__)
	finally:
		with _zavor_fundal:
			if _fir_fundal is semn:
				_fir_fundal = False


def cauta_sigla_fundal(sref, dosar="picon", nume=None, fisier=None):
	"""Last match, and at the first request empty text until search. Bytes and paths on the worker only. The
	channel name is found here, on the Enigma2 thread, never on the worker. `fisier` requests a fixed name, like picon_default."""
	global _fir_fundal
	if hasattr(sref, "toString"):
		sref = sref.toString()
	if nume is None and not fisier:
		cheie_nume = (str(sref or ""), dosar)
		mem_nume = _nume_fundal.get(cheie_nume)
		if mem_nume is not None and 0 <= time.monotonic() - mem_nume[0] < VIATA_CAUTARII:
			nume = mem_nume[1]
		else:
			campuri = str(sref or "").split(":", 10)
			# info() of a recording would read .meta on NAS; DVB reference remains in memory.
			nume = "" if len(campuri) > 10 and campuri[10].startswith("/") else nume_canal(sref)
			_nume_fundal[cheie_nume] = (time.monotonic(), nume)
			_nume_fundal.move_to_end(cheie_nume)
			while len(_nume_fundal) > MAX_CAUTARI:
				_nume_fundal.popitem(last=False)
	cheie = (str(sref or ""), dosar, nume, fisier)
	acum, generatie = time.monotonic(), _generatie_fundal()
	# SGL0712A (review V2): the result with the same folders (generation[0]) is shown even after an IPTV icon brought in the meantime
	# (generation[1]); if the whole generation is different, it is requested again in the background, but the seen icon does not disappear
	# until then. The local index has its own worker. Continues even when the exact search waits for a NAS.
	if not fisier:
		cere_index(dosar)
	if not _zavor_fundal.acquire(False):
		# SGL0712A: the known result is given even without a lock (a dictionary read, under GIL), so that the seen icon does not
		# disappear; only a request that had to be queued is counted as lost
		mem = _rezultate_fundal.get(cheie)
		png = mem[2] if mem is not None and mem[0][0] == generatie[0] else ""
		if not png and not fisier:
			png = sigla_din_index(sref, dosar, nume)
		if not (mem is not None and mem[0] == generatie and 0 <= acum - mem[1] < VIATA_CAUTARII and mem[1] > _reverifica[0]):
			_pierdute[0] += 1
		return png
	try:
		mem = _rezultate_fundal.get(cheie)
		png = mem[2] if mem is not None and mem[0][0] == generatie[0] else ""
		if not png and not fisier:
			png = sigla_din_index(sref, dosar, nume)
		if mem is not None and mem[0] == generatie and 0 <= acum - mem[1] < VIATA_CAUTARII and mem[1] > _reverifica[0]:
			return png
		# SGL0712A: the newest request without a result is served first (rows drawn now, not those requested by another screen before);
		# a re-verification (result already shown, only old) goes to the queue, so as not to pass ahead of rows without an icon. The worker
		# takes from the front, and when the queue is full what is in the back exits
		# what the caller shows until the answer; None when two callers were given different things (then any answer is news)
		asteapta = _cereri_fundal.get(cheie)
		_cereri_fundal[cheie] = (generatie, png if asteapta is None or asteapta[1] == png else None)
		_cereri_fundal.move_to_end(cheie, last=not (mem is None or mem[0][0] != generatie[0]))
		while len(_cereri_fundal) > MAX_CAUTARI:
			_cereri_fundal.popitem(last=True)
		if not _fir_fundal:
			# Thread.start waits for the first execution of the new thread; here we do not wait for its GIL.
			import _thread
			_fir_fundal = object()
			try:
				_thread.start_new_thread(_lucreaza_fundal, (_fir_fundal,))
			except Exception:
				_fir_fundal = False
		return png
	finally:
		_zavor_fundal.release()


class PiconResolver:
	@staticmethod
	def getPngName(sRef, nameCache, findPicon):
		cheie = sRef if isinstance(sRef, str) else sRef.toString() if hasattr(sRef, "toString") else str(sRef)
		png = nameCache.get(cheie, "")
		if png and fileExists(png):
			return png
		nameCache.pop(cheie, None)
		png = getPiconName(cheie)
		# The folder chosen by the plugin is verified only through the function provided by it.
		if not png and findPicon is not None:
			for nume in nume_sigle(cheie):
				png = findPicon(nume)
				if png:
					break
		if png:
			nameCache[cheie] = png
		# A miss is not memorized: a disk or an icon can appear later.
		return png or ""
