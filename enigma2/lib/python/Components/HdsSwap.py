# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsSwap.py: swap file (virtual memory) on a mounted disk. A single logic for the TV screen (Screens/SwapManager.py,
# Menu > Settings > Recordings & Storage > Swap File) and for the web page /swap
# (Plugins/Extensions/HdsWebControl/disc_web.py).
#
# - discuriMontate(): disks mounted from harddiskmanager.getMountedPartitions(), without / and /boot, only those whose
#   mount point is a folder; nothing detected here.
# - swapuriActive(): /proc/swaps, with spaces in paths decoded (\040, unescapeMountPath), otherwise an active swap from a stick
#   with space in the label would appear inactive.
# - activate(point): on the chosen disk, file CALE_SWAPFILE of MARIME_MB_IMPLICITA MB: fallocate, and if it fails (e.g.
#   on FAT) dd from /dev/zero; then permissions 600, mkswap and swapon. stop(point): swapoff on that file. Commands
#   run with Components.Console, as argument lists (program, argv0, arguments), without shell, one after another,
#   on thread enigma2, without stopping it. At most one job at a time (TV and web page share the same state).
# - stareLucru(): what is currently working or what finished last (web page shows it, screen reloads its list).
#
# 0.7.4 (Ozgur, Vu+ Solo SE on chkroot stick, 11.11.2026: other images start the swap partition from the stick by themselves,
# for us the screen didn't even see the stick, because Components/Harddisk.py keeps the whole system disk aside):
# - start() (from mytest.py): at 20 s and at 90 s after boot, on a thread, if no swap is running (zram
#   doesn't count), pornesteSingur() runs swapon on the first partition TYPE="swap" (blkid) on an external disk
#   /dev/sd*, first the one on the image disk; if none, on a swapfile.hds made from the screen (on the image
#   disk or on a mounted partition of an external disk). Swapon only: no mkswap, no deletions, no fstab writes.
#   Same rule for partition and file, without any setting: the found swap starts by itself at every receiver
#   boot (once, sign in /tmp: not on interface reboot); stopped from screen, remains stopped until next
#   boot (textPornire(), on TV and web).
# - the disk from which the image runs (root on USB, Components/HdsRadacinaUsb.descrieRadacina) appears in the list as a
#   location for swapfile.hds, with its own name (harddiskmanager calls it "Internal Flash"); internal memory never.
# - a running swap partition appears in the list (type="partition") and can be stopped: otherwise disk formatting would require stopping
#   it (HdsDiscuri.usage) from a screen that doesn't see it.
# - activate() first checks free space (file and a MARJA_MB backup).
#
# The file imports nothing from enigma2 at load: tests on PC give their disk manager and console.

import os
import re
import threading
import time

_lacat_swap_intern = threading.Lock()
_lacat_automat = threading.Lock()
_MODELE_SWAP_INTERN = ("h7", "h17", "zgemmah7", "zgemmah17combo", "zgemmah17twin")

CALE_SWAPFILE = "swapfile.hds"  # File name, created in root of chosen disk.
_SWAP_EXISTENT = "swapfile"
MARIME_MB_IMPLICITA = 512
MARJA_MB = 64  # Remaining free space on disk after swap file.
CALE_SWAPS = "/proc/swaps"
CALE_MOUNTS = "/proc/mounts"
EXCLUSE = ("/", "/boot")
FEL_FISIER = "fisier"
FEL_PARTITIE = "partitie"
# Partitions (or whole disks) on external USB/SATA disk; internal memory (mmcblk, mtd), zram and loop excluded.
_PARTITIE_RX = re.compile(r"/dev/sd[a-z]+[0-9]*\Z")
_CAMP_BLKID_RX = re.compile(r'\b([A-Z0-9_]+)="([^"\n]*)"')
# Filesystems not scanned for swapfile.hds at boot (in memory, network, fuse).
_FS_FARA_SWAP = ("tmpfs", "ramfs", "devtmpfs", "autofs", "nfs", "nfs4", "cifs", "smbfs", "smb3", "fuse", "fuseblk",
	"squashfs", "overlay", "proc", "sysfs")
INTARZIERI_PORNIRE_S = (20, 90)
PRAG_DISPONIBIL_KB = 60 * 1024


def pePC():
	# The standalone boot entry point sets up the package path in __main__.
	from Components.HdsResursePC import pePC as detecteaza
	return detecteaza()


LUCRU_IN_LUCRU = "in_lucru"
LUCRU_GATA = "gata"
LUCRU_EROARE = "eroare"
ACTIVEAZA = "activeaza"
OPRESTE = "opreste"

_OCTAL = re.compile(r"\\([0-7]{3})")

_stare = {"lucru": None}
_consola = [None]
_inventar = {"cauta": False, "discuri": [], "active": [], "semn": None, "eroare": False}
_citire = None
_revizie_inventar = 0


def semnDiscuri(hm=None):
	"""Manager list from memory; does not verify mount points."""
	manager = _hm(hm)
	return (id(manager), tuple((id(p), p.mountpoint, getattr(p, "device", None))
		for p in manager.partitions), _revizie_inventar)


def cereInventar(hm=None, reface=False):
	"""Read once at opening, after hotplug or command, on separate thread."""
	global _citire
	semn = semnDiscuri(hm)
	if _inventar["cauta"] or inLucru():
		return _inventar
	if not reface and _inventar["semn"] == semn:
		return _inventar
	_inventar.update(cauta=True, eroare=False)

	def citeste():
		active = swapuriActive()
		return discuri(hm, active), active

	def gata(rez, eroare):
		global _citire
		_citire = None
		_inventar.update(cauta=False, semn=semn, eroare=bool(eroare))
		if not eroare and rez is not None:
			_inventar.update(discuri=rez[0], active=rez[1])

	try:
		from Components.HdsImportSurse import Lucrare
		_citire = Lucrare(citeste, gata)
	except Exception:
		_inventar["cauta"] = False
		raise
	return _inventar


def _(text):
	try:
		import builtins
		return builtins._(text)
	except (AttributeError, ImportError, NameError):
		return text


def _decodeaza(cale):
	"""\\040 and other octal codes from /proc/swaps and /proc/mounts (like Components/Harddisk.unescapeMountPath)."""
	return _OCTAL.sub(lambda m: chr(int(m.group(1), 8)), cale)


def swapuriActive(cale_swaps=None):
	"""Swap files and partitions active now, from /proc/swaps (no command)."""
	active = []
	try:
		with open(cale_swaps or CALE_SWAPS, encoding="utf-8", errors="surrogateescape") as f:
			for linie in f.readlines()[1:]:
				parti = linie.split()
				if parti:
					active.append(_decodeaza(parti[0]))
	except OSError:
		pass
	return active


def _hm(hm=None):
	if hm is not None:
		return hm
	from Components.Harddisk import harddiskmanager
	return harddiskmanager


_radacina = {}


def _radacinaUsb():
	"""Where the image runs (Components/HdsRadacinaUsb.descrieRadacina: {"type": "usb", "disk": "sda", ...}, "nand"
	or "unknown"), read once: root does not move while interface runs. Only /proc and /sys, no commands."""
	if "rez" not in _radacina:
		try:
			from Components.HdsRadacinaUsb import descrieRadacina
			_radacina["rez"] = descrieRadacina()
		except Exception as eroare:
			print("[HdsSwap] radacina: %s" % eroare)
			_radacina["rez"] = {"fel": "necunoscut"}
	return _radacina["rez"]


def _dispozitiv(cale):
	return os.stat(cale).st_dev


def _liber(cale):
	"""Free bytes on `cale`'s disk, or None when they cannot be read (then the command decides)."""
	try:
		import shutil
		return shutil.disk_usage(cale).free
	except (OSError, ValueError, AttributeError):
		return None


class _DiscImagine(object):
	"""Row of disk running image (root on USB), with its name."""

	def __init__(self):
		self.mountpoint = "/"
		self.description = _("Discul USB al imaginii")


def _radacinaInLista(parti):
	"""Is image partition mounted elsewhere (e.g., /media/hdd)? Then keep only there. HDD0312A:
	not when swapfile.hds sits on / (created earlier on image disk, and on ZGEMMA on stick, whose stick is
	now mounted on /media/hdd): "/" row remains, so file can be stopped from screen and web page."""
	try:
		radacina = _dispozitiv("/")
	except OSError:
		return False
	if os.path.lexists("/" + CALE_SWAPFILE):
		return False
	for p in parti:
		try:
			if _dispozitiv(p.mountpoint) == radacina:
				return True
		except OSError:
			continue
	return False


def discuriMontate(hm=None, radacina=None):
	"""Mounted partitions where swap can be created: no / and /boot, only with folder mount point.
	When image runs from USB stick/disk (chkroot), its disk, first, as "/" (root, file goes to
	stick); internal memory (NAND, eMMC) never."""
	rezultat = []
	for partitie in _hm(hm).getMountedPartitions():
		if partitie.mountpoint and partitie.mountpoint not in EXCLUSE and os.path.isdir(partitie.mountpoint):
			rezultat.append(partitie)
	radacina = _radacinaUsb() if radacina is None else radacina
	if radacina.get("fel") == "usb" and not _radacinaInLista(rezultat):
		rezultat.insert(0, _DiscImagine())
	return rezultat


def estePartitie(punct):
	return bool(_PARTITIE_RX.match(punct or ""))


def caleSwap(punct):
	if estePartitie(punct):
		return punct
	return os.path.join(punct, CALE_SWAPFILE)


def numeDisc(partitie):
	return partitie.description or os.path.basename(partitie.mountpoint.rstrip("/")) or partitie.mountpoint


def _neluat(swap):
	"""Memory swap (zram) does not replace disk swap."""
	return os.path.basename(swap).startswith("zram")


def partitiiActive(active=None):
	"""Swap partitions currently active on external disk (from /proc/swaps): visible in list and can be stopped."""
	active = swapuriActive() if active is None else active
	return [a for a in active if estePartitie(a)]


def _caleActiva(punct, active):
	"""Resolve the actual active path, including a mount alias, without changing the creation target."""
	cale = caleSwap(punct)
	if estePartitie(punct):
		return cale
	for nume in (CALE_SWAPFILE, _SWAP_EXISTENT):
		for fisier in active:
			if os.path.basename(fisier) != nume:
				continue
			candidat = os.path.join(punct, nume)
			if fisier == candidat or _real(fisier) == _real(candidat):
				return fisier
			try:
				if os.path.samefile(fisier, candidat):
					return fisier
			except OSError:
				pass
	return cale


def discuri(hm=None, active=None):
	"""[{mount, name, path, active, type}] for mounted disks, in screen order, then active swap
	partitions (mount = device, e.g., /dev/sda3)."""
	active = swapuriActive() if active is None else active
	rez = []
	for p in discuriMontate(hm):
		cale = _caleActiva(p.mountpoint, active)
		rez.append({"punct": p.mountpoint, "nume": numeDisc(p), "cale": cale, "activ": cale in active,
			"fel": FEL_FISIER})
	for dev in partitiiActive(active):
		rez.append({"punct": dev, "nume": _("Partiția de swap %s") % os.path.basename(dev), "cale": dev, "activ": True,
			"fel": FEL_PARTITIE})
	return rez


def textRand(d):
	"""Screen list row: name, mount point, ACTIVE or inactive."""
	return "%s (%s): %s" % (d["nume"], d["punct"], _("ACTIV") if d["activ"] else _("inactiv"))


def textActive(active=None):
	active = swapuriActive() if active is None else active
	return _("Swap-uri active în acest moment: %s") % (", ".join(active) if active else _("niciunul"))


def textPornire():
	"""What the screen and /swap page say about auto-start (same msgid in TEXTE_PAGINA from disc_web.py)."""
	return _("O partiție de swap de pe un stick sau un disc și fișierul de swap făcut aici pornesc singure la fiecare "
		"pornire a receptorului, dacă nu e alt swap pornit. Oprit de aici, swap-ul rămâne oprit până la următoarea "
		"pornire.")


# ------------------------------------------------------------------ work

def stareLucru():
	return _stare["lucru"]


def inLucru():
	l = _stare["lucru"]
	return l is not None and l["stare"] == LUCRU_IN_LUCRU


def textLucru(lucru):
	"""Phrase for a job: in progress (same as on TV), finished successfully or with error."""
	if lucru is None:
		return ""
	punct = lucru["punct"]
	if lucru["stare"] == LUCRU_IN_LUCRU:
		if lucru["fel"] == ACTIVEAZA:
			return _("Se creează fișierul de swap pe %s ...") % punct
		return _("Se oprește swap-ul de pe %s ...") % punct
	if lucru["fel"] == ACTIVEAZA:
		if lucru["stare"] == LUCRU_GATA:
			return _("Swap-ul de pe %s e pornit.") % punct
		return _("Swap-ul nu a pornit pe %s (%s, codul %d).") % (punct, lucru.get("pas") or "", lucru.get("cod") or 0)
	if lucru["stare"] == LUCRU_GATA:
		return _("Swap-ul de pe %s s-a oprit.") % punct
	return _("Swap-ul de pe %s nu s-a oprit (codul %d).") % (punct, lucru.get("cod") or 0)


def _cons(consola=None):
	if consola is not None:
		return consola
	if _consola[0] is None:
		from Components.Console import Console
		_consola[0] = Console()
	return _consola[0]


def _incepe(fel, punct, gata):
	_stare["lucru"] = {"fel": fel, "punct": punct, "stare": LUCRU_IN_LUCRU, "pas": "", "cod": 0, "timp": time.time()}
	_stare["gata"] = gata


def _termina(stare, pas="", cod=0):
	global _revizie_inventar
	lucru = dict(_stare["lucru"], stare=stare, pas=pas, cod=cod)
	# A successful manual stop lasts until the next boot, including GUI restarts.
	if lucru["fel"] == OPRESTE and stare == LUCRU_GATA and "oprit" in _pornire:
		_pornire["oprit"] = True
		try:
			with open(CALE_SEMN_PORNIRE + ".oprit", "w"):
				pass
		except OSError as e:
			print("[HdsSwap] swapoff: %s" % e)
	_stare["lucru"] = lucru
	_inventar["semn"] = None
	_revizie_inventar += 1
	gata = _stare.pop("gata", None)
	if gata is not None:
		try:
			gata(lucru)
		except Exception as eroare:
			print("[HdsSwap] dupa lucrare: %s" % eroare)


def _discBun(punct, hm=None):
	return any(p.mountpoint == punct for p in discuriMontate(hm))


def _real(cale):
	try:
		return os.path.realpath(cale)
	except (OSError, ValueError):
		return cale


def esteActiv(cale, active=None):
	"""True when swap file `cale` is running (in /proc/swaps), and under another name of the same path: the mount point from
	harddiskmanager can be an alias of the location written in /proc/swaps."""
	active = swapuriActive() if active is None else active
	real = _real(cale)
	return any(x == cale or _real(x) == real for x in active)


def motivRefuz(cale, active=None, lstat=None):
	"""Why swap file `cale` is not being made now, or None. A running swap is not overwritten: on the receiver kernel
	(4.4) fallocate gives ETXTBSY, and dd would write zeros over the swap in use. A name that exists and is
	not a regular file (folder, symlink, device) is not touched: dd would write through the link elsewhere."""
	import stat
	active = swapuriActive() if active is None else active
	if esteActiv(cale, active) or (os.path.basename(cale) == CALE_SWAPFILE and
			_caleActiva(os.path.dirname(cale), active) in active):
		return _("Swap-ul e deja pornit pe acest disc.")
	try:
		st = (lstat or os.lstat)(cale)
	except OSError:
		return None
	if not stat.S_ISREG(st.st_mode):
		return _("Pe disc există deja %s și nu e un fișier obișnuit. Swap-ul nu se pornește.") % CALE_SWAPFILE
	return None


def _esteFat(punct):
	"""VFAT permissions are mount-wide. Only allow the exception on that filesystem."""
	try:
		with open(CALE_MOUNTS, encoding="utf-8", errors="surrogateescape") as f:
			for linie in f:
				p = linie.split()
				if len(p) >= 3 and p[2] == "vfat" and _real(_decodeaza(p[1])) == _real(punct):
					return True
	except OSError:
		pass
	return False


def activeaza(punct, gata=None, consola=None, hm=None, chmod=None, lstat=None):
	"""Reserve the disk before checking it. Never wait for a worker on the GUI thread."""
	if not _lacat_automat.acquire(False):
		return False, _("Se lucrează deja la un fișier de swap. Așteaptă să se termine.")
	try:
		return _activeaza(punct, gata, consola, hm, chmod, lstat)
	finally:
		_lacat_automat.release()


def _activeaza(punct, gata, consola, hm, chmod, lstat):
	"""Start job on disk `punct` (only one disk from discuriMontate). (True, text) if started, otherwise (False,
	reason). `gata(lucru)` is called at the end, on thread enigma2. Does not start over an already running swap
	nor over a swapfile.hds that is not a regular file (motivRefuz)."""
	if inLucru():
		return False, _("Se lucrează deja la un fișier de swap. Așteaptă să se termine.")
	if estePartitie(punct):
		# Partition is never formatted here; started, it's already in list; stopped, it starts at boot.
		if punct in partitiiActive():
			return False, _("Swap-ul e deja pornit pe acest disc.")
		return False, _("Partiția de swap pornește singură la următoarea pornire a receptorului.")
	if not _discBun(punct, hm):
		return False, _("Discul ales nu mai este montat. Alege din nou.")
	cale = caleSwap(punct)
	motiv = motivRefuz(cale, lstat=lstat)
	if motiv:
		return False, motiv
	nevoie = (MARIME_MB_IMPLICITA + MARJA_MB) * 1024 * 1024
	liber = None if os.path.isfile(cale) else _liber(punct)
	if liber is not None and liber < nevoie:
		return False, _("Pe disc nu e destul loc pentru swap: trebuie %d MB liberi.") % (MARIME_MB_IMPLICITA + MARJA_MB)
	cons = _cons(consola)
	chmod = chmod or os.chmod
	_incepe(ACTIVEAZA, punct, gata)

	def dupaSwapon(_date, cod, _extra=None):
		if cod == 0:
			tine(cale)
		_termina(LUCRU_GATA if cod == 0 else LUCRU_EROARE, "swapon", cod)

	def dupaMkswap(_date, cod, _extra=None):
		if cod != 0:
			_termina(LUCRU_EROARE, "mkswap", cod)
			return
		cons.ePopen(("swapon", "swapon", cale), dupaSwapon)

	def drepturi():
		try:
			chmod(cale, 0o600)
		except OSError as e:
			import errno
			if e.errno not in (errno.EPERM, errno.EOPNOTSUPP) or not _esteFat(punct):
				_termina(LUCRU_EROARE, "chmod", 1)
				return
		cons.ePopen(("mkswap", "mkswap", cale), dupaMkswap)

	def dupaDd(_date, cod, _extra=None):
		if cod != 0:
			_termina(LUCRU_EROARE, "dd", cod)
			return
		drepturi()

	def scrieZero():
		cons.ePopen(("dd", "dd", "if=/dev/zero", "of=" + cale, "bs=1M", "count=%d" % MARIME_MB_IMPLICITA), dupaDd)

	def dupaFallocate(_date, cod, _extra=None):
		if cod == 0:
			drepturi()
		else:
			scrieZero()

	if _esteFat(punct):
		scrieZero()
	else:
		cons.ePopen(("fallocate", "fallocate", "-l", "%dM" % MARIME_MB_IMPLICITA, cale), dupaFallocate)
	return True, textLucru(_stare["lucru"])


def opreste(punct, gata=None, consola=None, hm=None):
	"""swapoff on disk `punct`'s swap file (only one disk from discuriMontate) or on swap partition `punct`
	(/dev/sd..., only one running now). (True, text) or (False, reason)."""
	if inLucru() or _lacat_automat.locked():
		return False, _("Se lucrează deja la un fișier de swap. Așteaptă să se termine.")
	if estePartitie(punct):
		# Only one swap partition active now (from /proc/swaps).
		if punct not in partitiiActive():
			return False, _("Swap-ul de pe acest disc nu mai e pornit.")
	elif not _discBun(punct, hm):
		return False, _("Discul ales nu mai este montat. Alege din nou.")
	cons = _cons(consola)
	cale = _caleActiva(punct, swapuriActive())
	_incepe(OPRESTE, punct, gata)

	def dupaSwapoff(_date, cod, _extra=None):
		if cod == 0:
			# A manual activation may have retained the mount alias instead of the /proc/swaps path.
			elibereaza(cale)
			if os.path.basename(cale) == CALE_SWAPFILE and cale != caleSwap(punct):
				elibereaza(caleSwap(punct))
		_termina(LUCRU_GATA if cod == 0 else LUCRU_EROARE, "swapoff", cod)

	cons.ePopen(("swapoff", "swapoff", cale), dupaSwapoff)
	return True, textLucru(_stare["lucru"])


# ------------------------------------------------------------------ auto-start (0.7.4, Ozgur)

def _ruleaza(args):
	"""Command as argument list, no shell, with timeout (only on worker thread)."""
	import subprocess
	# 512 MB dd on slow stick takes ~45s (ZGEMMA H8.2H Plus, 11.5 MB/s).
	p = subprocess.run(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
		timeout=600 if args[:1] == ["dd"] else 30, check=False)
	return p.returncode, p.stdout.decode("utf-8", "replace")


def partitiiSwap(text, disc_radacina=None):
	"""From blkid output: partitions with TYPE="swap" on an external disk (/dev/sd*), first those on the image
	disk (disc_radacina, e.g. "sda"), then in name order. PC hibernation (swsuspend), zram, loop, mtd and internal
	memory (mmcblk) are not taken."""
	gasite = []
	for linie in (text or "").splitlines():
		sursa, sep, date = linie.partition(":")
		sursa = sursa.strip()
		if not sep or not estePartitie(sursa):
			continue
		if dict(_CAMP_BLKID_RX.findall(date)).get("TYPE") != "swap" or sursa in gasite:
			continue
		gasite.append(sursa)
	return sorted(gasite, key=lambda dev: (re.match(r"/dev/(sd[a-z]+)", dev).group(1) != disc_radacina, dev))


_MMC = re.compile(r"/dev/(mmcblk[0-9]+)(?:p[0-9]+)?")


def _cardSD(dev):
	"""Only SD media qualify, never the onboard eMMC. Also runs before the GUI loads."""
	m = _MMC.fullmatch(dev)
	return bool(m and _citesteSys("/sys/block/%s/device/type" % m.group(1)) == "SD")


def _semnaturaSwap(cale):
	"""Read only the Linux swap magic at the end of the first page."""
	import stat
	page = os.sysconf("SC_PAGESIZE") if hasattr(os, "sysconf") else 4096
	fd = os.open(cale, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))
	try:
		if not stat.S_ISREG(os.fstat(fd).st_mode):
			return False
		os.lseek(fd, page - 10, os.SEEK_SET)
		return os.read(fd, 10) == b"SWAPSPACE2"
	finally:
		os.close(fd)


def fisiereSwap(radacina=None, cale_mounts=None, lstat=None):
	"""Prefer native files, then signed swap files on mounted local media."""
	import stat
	lstat = lstat or os.lstat
	puncte = []
	if (radacina or {}).get("fel") == "usb":
		puncte.append("/")
	try:
		with open(cale_mounts or CALE_MOUNTS, encoding="utf-8", errors="surrogateescape") as f:
			for linie in f:
				p = linie.split()
				if len(p) < 3 or p[2] in _FS_FARA_SWAP or p[2].startswith("fuse."):
					continue
				punct = _decodeaza(p[1])
				if punct not in EXCLUSE and (estePartitie(p[0]) or _cardSD(p[0])):
					puncte.append(punct)
	except OSError:
		pass
	rez = []
	for nume in (CALE_SWAPFILE, _SWAP_EXISTENT):
		for punct in puncte:
			if nume == _SWAP_EXISTENT and not re.fullmatch(r"/(?:run/)?media/[^/]+", punct):
				continue
			cale = os.path.join(punct, nume)
			try:
				if cale not in rez and stat.S_ISREG(lstat(cale).st_mode):
					if nume == CALE_SWAPFILE or _semnaturaSwap(cale):
						rez.append(cale)
			except OSError:
				continue
	return rez


def pregatesteInstalarea(cale_memorie="/proc/meminfo"):
	"""On installation thread: memory snapshot and available swap before opkg."""
	def citeste():
		with open(cale_memorie, encoding="ascii") as f:
			return dict((p[0].rstrip(":"), int(p[1])) for p in (l.split() for l in f)
				if len(p) > 1 and p[0] in ("MemAvailable:", "MemFree:", "SwapTotal:", "SwapFree:"))
	inainte = citeste()
	zram = pornesteZram()
	swap = pornesteSingur()
	return {"inainte_kib": inainte, "dupa_kib": citeste(), "zram": zram, "swap": swap}


def _modelSwapIntern():
	for cale in ("/proc/stb/info/model", "/proc/stb/info/boxtype"):
		try:
			with open(cale, encoding="ascii", errors="replace") as f:
				model = f.read(80).strip().lower()
			if model in _MODELE_SWAP_INTERN:
				return model
		except OSError:
			pass
	return ""


def pornesteIntern(ruleaza=None, cale_swaps=None, model=None):
	"""Activate existing board GPT swap partition, without partition table or fstab."""
	with _lacat_swap_intern:
		return _pornesteIntern(ruleaza, cale_swaps, model)


def _pornesteIntern(ruleaza=None, cale_swaps=None, model=None):
	model = _modelSwapIntern() if model is None else model
	if model not in _MODELE_SWAP_INTERN:
		return {"stare": "nu"}
	ruleaza = ruleaza or _ruleaza
	try:
		cod, text = ruleaza(["blkid", "-t", "PARTLABEL=swap", "-o", "device"])
		if cod != 0:
			return {"stare": "nimic", "cod": cod}
		active = swapuriActive(cale_swaps)
		for dev in text.splitlines():
			dev = dev.strip()
			if re.fullmatch(r"/dev/mmcblk[0-9]+p[0-9]+", dev) is None:
				continue
			if dev in active:
				return {"stare": "deja", "swap": dev}
			cod, semn = ruleaza(["blkid", "-p", "-o", "export", dev])
			tip = dict(linie.split("=", 1) for linie in semn.splitlines() if "=" in linie).get("TYPE")
			if cod == 2 and not tip:
				cod, semn = ruleaza(["mkswap", dev])
				if cod != 0:
					return {"stare": "eroare", "pas": "mkswap", "cod": cod}
			elif cod != 0 or tip != "swap":
				return {"stare": "eroare", "pas": "semnatura", "cod": cod}
			cod, text = ruleaza(["swapon", dev])
			return {"stare": "pornit" if cod == 0 else "eroare", "swap": dev, "cod": cod}
		return {"stare": "nimic"}
	except Exception as e:
		return {"stare": "eroare", "motiv": type(e).__name__}


def pornesteSingur(ruleaza=None, cale_swaps=None, radacina=None, cale_mounts=None, lstat=None, usb=None):
	"""Serialize boot, hotplug and package-install workers, including the slow dd step."""
	if pePC():
		return {"stare": "pc"}
	with _lacat_automat:
		if inLucru() or _pornire.get("oprit"):
			return {"stare": "amanat"}
		return _pornesteDisc(ruleaza, cale_swaps, radacina, cale_mounts, lstat, usb)


def _pornesteDisc(ruleaza, cale_swaps, radacina, cale_mounts, lstat, usb):
	"""On worker thread: if no swap active, swapon on first working swap partition, then on
	swapfile.hds. {"status": "already" | "started" | "nothing", "swap": ..., "root": root type,
	"candidates": [...], "errors": [...]} (all in interface log, as tester report). swapon only."""
	intern = pornesteIntern(ruleaza, cale_swaps)
	if intern.get("stare") in ("pornit", "deja"):
		return intern
	if intern.get("stare") == "eroare":
		print("[HdsSwap] swap intern:", intern)
	active = [a for a in swapuriActive(cale_swaps) if not _neluat(a)]
	if active:
		return {"stare": "deja", "swap": active[0]}
	ruleaza = ruleaza or _ruleaza
	radacina = _radacinaUsb() if radacina is None else radacina
	disc = radacina.get("disc") if radacina.get("fel") == "usb" else None
	try:
		# External disks only: blkid without arguments also reads end of romblock9 (ZGEMMA H8 NAND flash, with 2
		# factory-marked bad blocks) and fills dmesg with "I/O error, dev romblock9".
		discuri = discuriBlkid()
		cod, text = ruleaza(["blkid"] + (discuri or [])) if discuri != [] else (2, "")
	except Exception as eroare:
		cod, text = -1, str(eroare)
	erori = []
	# blkid returns 2 when nothing found.
	candidati = partitiiSwap(text, disc) if cod == 0 else []
	if cod not in (0, 2):
		erori.append("blkid %s" % cod)
	candidati += fisiereSwap(radacina, cale_mounts, lstat)
	# SPK0912S: with "Auto swap on stick: No" it starts only swap on image disk.
	usb = usbAutomat() if usb is None else usb
	if not usb:
		candidati = [c for c in candidati if peDisculImaginii(c, radacina, cale_mounts)]
	urma = {"radacina": radacina.get("fel"), "candidati": list(candidati)}
	for swap in candidati:
		try:
			cod, text = ruleaza(["swapon", swap])
		except Exception as eroare:
			cod, text = -1, str(eroare)
		if cod == 0:
			tine(swap, cale_mounts)
			# SPK0912S: on a removable stick, the message "do not remove stick" (_dupaIncercare, _dupaStick)
			return dict(urma, stare="pornit", swap=swap, fel=FEL_PARTITIE if estePartitie(swap) else FEL_FISIER,
				erori=erori, avertizare=not peDisculImaginii(swap, radacina, cale_mounts))
		erori.append("swapon %s: %s %s" % (swap, cod, (text or "").strip()[:120]))
	# 0.8.0 (Eduard, 26.11.2026 22:37, ZGEMMA H8.2H Plus with 334 MB and no swap: "do it, I don't accept failure"):
	# on receivers with low memory, if no swap is found, swapfile.hds is created automatically on the first external disk with
	# space (ext2/3/4, xfs), then swapon; on the next boot, it finds fisiereSwap. SPK0912S:
	# only where RAM + zram are insufficient (trebuieStick: with zram enabled below PRAG_STICK_CU_ZRAM_MB); with "No" only on
	# the image disk
	if trebuieStick(cale_swaps):
		facut = faSingur(ruleaza, cale_mounts, radacina, numai_imaginea=not usb)
		if facut.get("swap"):
			return dict(urma, stare="pornit", swap=facut["swap"], fel=FEL_FISIER, facut=True, erori=erori,
				avertizare=not peDisculImaginii(facut["swap"], radacina, cale_mounts))
		erori += facut.get("erori", [])
	return dict(urma, stare="nimic", erori=erori)


PRAG_MEMORIE_SWAP_AUTOMAT_MB = 768
# NAV10 (0.8.0): also FAT32 sticks as they come from the store (vfat has bmap, so swapon works on a file created with dd),
# so the user doesn't have to format anything
_FS_SWAP_AUTOMAT = ("ext2", "ext3", "ext4", "xfs", "vfat")


def discuriBlkid():
	"""/dev/sd* on the receiver; None otherwise (tests on PC: blkid without arguments)."""
	import glob
	if not os.path.isfile("/proc/partitions"):
		return None
	return sorted(glob.glob("/dev/sd*"))


def memorieTotalaMb(cale="/proc/meminfo"):
	try:
		date = {}
		with open(cale) as f:
			for linie in f:
				if linie.startswith(("MemTotal:", "CmaTotal:")):
					date[linie.split(":", 1)[0]] = int(linie.split()[1])
		if "MemTotal" in date:
			return max(0, date["MemTotal"] - date.get("CmaTotal", 0)) // 1024
	except (OSError, ValueError, IndexError):
		pass
	return 1 << 30


def textStick():
	# The threshold excludes CMA; show the same RAM total as System Information.
	total = stareMemorie().get("MemTotal", 0) // 1024
	return _("The receiver has little memory (%d MB), so large applications (browser, HbbTV, YouTube) may run slowly or close. Insert a USB stick or disk with at least 1 GB free: the receiver will create swap memory on it automatically, with no buttons to press.") % (total or memorieTotalaMb())


# ------------------------------------------------------------------ SPK0912S (09.12.2026): zram first, stick second level
# Wlad, GI S 8120 (141 MiB), 09.12: swap made by itself on stick (above) + stick removed with receiver on =
# „Read-error on swap-device” and Kernel panic (init pages were on stick). Eduard, 09.12 21:48: on receivers with
# little memory:
#   1. zram (compressed swap in RAM) FIRST, with high priority (ZRAM_PRIORITATE), enabled alone at boot where the kernel has
#      it (/sys/block/zram0, otherwise modprobe zram); size: half of RAM, at most ZRAM_MAXIM_MB;
#   2. stick only as second level (default priority, negative, so used only when zram is full), created automatically only where RAM
#      + zram are insufficient (below PRAG_STICK_CU_ZRAM_MB; without zram the old 768 threshold remains), with the message
#      "do not remove stick while receiver is on" when inserted (textStickPus); stopped before unmounting (Disk mounting,
#      opresteSwapDisc) and at receiver shutdown (umountfs from rc0/rc6 runs swapoff -a after processes have stopped);
#   3. a Yes/No setting (SETARE_USB, "Automatic swap on stick", factory default Yes): No = nothing is created on a stick and
#      it doesn't start automatically (can be started from the screen); the disk from which the image runs (root on USB) remains
#      as before, as it cannot be removed while the image
# is running. Measurements from R/STADIU-SPK0912S.md: enigma2 on ZGEMMA H8.2H Plus (335 MiB, Python 3.14) VmRSS 172 MB + 11 MB
# in swap; enigma2's Python with all Tools/Components/Screens modules, under qemu-sh4: 73 MiB anonymous, compressed page
# by page 2.9 times (zlib 1; zram's LZO slightly less). So at 335 MiB RAM + zram is enough, at 141 MiB it is not.
PRAG_STICK_CU_ZRAM_MB = 300
ZRAM_MAXIM_MB = 256
ZRAM_MINIM_MB = 16
ZRAM_PRIORITATE = 100
# RAM reserved by the board can leave even a 1 GB receiver with very little memory for the interface.
ZRAM_DISPONIBILA_MB = 192
ZRAM_REVERIFICARE_S = 60
SYS_ZRAM = "/sys/block/zram0"
DEV_ZRAM = "/dev/zram0"
SETARE_USB = "hds_swap_usb_automat"
_SWAP_FLAG_PREFER = 0x8000
_SWAP_FLAG_PRIO_MASK = 0x7fff
_zram_zavor = threading.Lock()


def marimeZramMb(total_mb=None):
	"""zram size (uncompressed capacity): half of RAM, between ZRAM_MINIM_MB and ZRAM_MAXIM_MB."""
	total = memorieTotalaMb() if total_mb is None else total_mb
	return max(ZRAM_MINIM_MB, min(ZRAM_MAXIM_MB, total // 2))


def zramActiv(active=None, cale_swaps=None):
	"""zram enabled as swap (in /proc/swaps)."""
	active = swapuriActive(cale_swaps) if active is None else active
	return any(_neluat(a) for a in active)


def _citesteSys(cale):
	try:
		with open(cale) as f:
			return f.read().strip()
	except (OSError, ValueError):
		return None


def _scrieSys(cale, text):
	"""A SINGLE write, without "\\n": on the 2.6.32 kernel of GI S 8120 a write split into pieces (like `echo` from bash
	on musl: writev "16777216" + "\\n") ends up as two writes, and "\\n" alone is rejected (EINVAL). 0 or errno."""
	try:
		# O_TRUNC like `>` in shell (sysfs ignores it)
		fd = os.open(cale, os.O_WRONLY | os.O_TRUNC)
	except OSError as e:
		return e.errno or -1
	try:
		os.write(fd, text.encode("ascii"))
		return 0
	except OSError as e:
		return e.errno or -1
	finally:
		os.close(fd)


def _swaponPrioritate(dev, prioritate, ruleaza):
	"""swapon with priority: swapon(2) via libc (without depending on busybox options), then `swapon -p`, then without
	priority. (code, text)"""
	try:
		import ctypes
		import ctypes.util
		libc = ctypes.CDLL(ctypes.util.find_library("c") or None, use_errno=True)
		steaguri = _SWAP_FLAG_PREFER | (prioritate & _SWAP_FLAG_PRIO_MASK)
		if libc.swapon(dev.encode("utf-8"), steaguri) == 0:
			return 0, ""
		e = ctypes.get_errno()
		text = "swapon(2): %s" % (os.strerror(e) if e else "?")
	except (ImportError, OSError, AttributeError) as eroare:
		text = "ctypes: %s" % eroare
	cod, iesire = ruleaza(["swapon", "-p", str(prioritate), dev])
	if cod == 0:
		return 0, ""
	cod2, iesire2 = ruleaza(["swapon", dev])
	return cod2, "%s; swapon -p: %s %s; %s" % (text, cod, (iesire or "").strip()[:80], (iesire2 or "").strip()[:80])


ZRAM_MIPS_NUCLEU = (4, 10)
ZRAM_OPRIRE_KB = 8192


def zramSigur(masina=None, nucleu=None):
	"""ZRM2812A: not on a MIPS processor with a kernel before 4.10. zram writes the page that comes back through the address of the kernel, and the processors with
	aliases in the data cache (all our MIPS boards say so at the start) need it written back to the memory before the program reads it through its own address. The
	kernel puts that off until the page is mapped (__flush_dcache_page), and there it does it only while the page still has a mapping (page_mapping() in
	__update_cache, gone in 4.10); a page the program writes to leaves the swap cache first, so the program reads old bytes. A start with zram of a DM800SE with
	0.8.2 ended enigma2 three times, the watchdog three times, dbus and avahi; its starts without zram ended nothing (reports 686452, 284370, journal 48973).
	A swap on a disk is not touched by it: USB and SATA write into the memory itself. SH4 (GI S 8120) does it without asking for the mapping."""
	if masina is None or nucleu is None:
		try:
			u = os.uname()
		except (AttributeError, OSError):
			return True
		masina, nucleu = u.machine if masina is None else masina, u.release if nucleu is None else nucleu
	if not masina.startswith("mips"):
		return True
	m = re.match(r"(\d+)\.(\d+)", nucleu)
	return bool(m) and (int(m.group(1)), int(m.group(2))) >= ZRAM_MIPS_NUCLEU


def _opresteZramNesigur(cale_swaps, dev, ruleaza):
	"""The zram that a start script of an older image put on (hds-zram-pornire, Vu+ Solo): off, while little is in it. -> what is written in the log"""
	try:
		with open(cale_swaps or "/proc/swaps") as f:
			folosit = next((int(c[3]) for c in (l.split() for l in f) if len(c) > 3 and c[0] == dev), None)
	except (OSError, ValueError):
		return None
	if folosit is None:
		return None
	if folosit > ZRAM_OPRIRE_KB:
		return "left on, %d kB in it" % folosit
	cod, text = ruleaza(["swapoff", dev])
	return "stopped, %d kB were in it" % folosit if cod == 0 else "swapoff: %s %s" % (cod, (text or "").strip()[:80])


def pornesteZram(ruleaza=None, cale_swaps=None, sys_zram=None, dev=None, total_mb=None, swapon=None, are_module=None):
	"""On the worker thread: zram0 as swap with high priority, on receivers with low memory. {"status": "already" |
	"started" | "no" (enough memory) | "missing" (kernel lacks zram) | "busy" (zram0 used otherwise) | "error",
	...}. zram0 is resized only when not yet in use: disksize 0 (new modules) or initstate 0 (old compcache, GI S 8120:
	disksize can be changed until first use); one used otherwise is not touched."""
	if pePC():
		return {"stare": "pc"}
	ruleaza = ruleaza or _ruleaza
	sys_zram = sys_zram or SYS_ZRAM
	dev = dev or DEV_ZRAM
	total = memorieTotalaMb() if total_mb is None else total_mb
	if not zramSigur():
		with _zram_zavor:
			oprit = _opresteZramNesigur(cale_swaps, dev, ruleaza)
		if oprit:
			print("[HdsSwap] zram on this processor and kernel: %s" % oprit)
		return {"stare": "nesigur"}
	with _zram_zavor:
		if zramActiv(cale_swaps=cale_swaps):
			return {"stare": "deja"}
		if total >= PRAG_MEMORIE_SWAP_AUTOMAT_MB:
			disponibila = stareMemorie().get("MemAvailable")
			if disponibila is None or disponibila > ZRAM_DISPONIBILA_MB * 1024:
				return {"stare": "nu", "memorie_mb": total}
		if not os.path.isdir(sys_zram):
			if not (os.path.isfile("/proc/modules") if are_module is None else are_module):
				return {"stare": "lipsa"}
			try:
				cod, text = ruleaza(["modprobe", "zram"])
			except Exception as e:
				cod, text = -1, str(e)
			if not os.path.isdir(sys_zram):
				return {"stare": "lipsa", "modprobe": "%s %s" % (cod, (text or "").strip()[:80])}
		marime = marimeZramMb(total) * 1024 * 1024
		disksize = _citesteSys(os.path.join(sys_zram, "disksize"))
		initstate = _citesteSys(os.path.join(sys_zram, "initstate"))
		if not (disksize in (None, "", "0") or initstate == "0"):
			# resized by someone else and used (initstate 1): not ours
			return {"stare": "ocupat", "disksize": disksize}
		cod = _scrieSys(os.path.join(sys_zram, "disksize"), str(marime))
		# decision after reading back, not after the write code (a split write can set the size and return an error)
		disksize = _citesteSys(os.path.join(sys_zram, "disksize"))
		if disksize in (None, "", "0"):
			return {"stare": "eroare", "pas": "disksize", "cod": cod}
		cod, text = ruleaza(["mkswap", dev])
		if cod != 0:
			return {"stare": "eroare", "pas": "mkswap", "cod": cod, "text": (text or "").strip()[:120]}
		cod, text = (swapon or _swaponPrioritate)(dev, ZRAM_PRIORITATE, ruleaza)
		if cod != 0:
			return {"stare": "eroare", "pas": "swapon", "cod": cod, "text": (text or "").strip()[:160]}
		return {"stare": "pornit", "disksize": disksize}


def stareMemorie(cale_meminfo="/proc/meminfo", sys_zram=None):
	"""For the log (as a report to bring figures from the receiver): MemTotal, MemAvailable, SwapTotal, SwapFree in kB and
	what zram holds (uncompressed / compressed), if enabled."""
	rez = {}
	try:
		with open(cale_meminfo) as f:
			for linie in f:
				cheie = linie.split(":", 1)[0]
				if cheie in ("MemTotal", "CmaTotal", "MemAvailable", "MemFree", "SwapTotal", "SwapFree"):
					rez[cheie] = int(linie.split()[1])
	except (OSError, ValueError, IndexError):
		pass
	sys_zram = sys_zram or SYS_ZRAM
	mm = _citesteSys(os.path.join(sys_zram, "mm_stat"))
	if mm:
		parti = mm.split()
		if len(parti) >= 2:
			rez["zram_orig_kb"], rez["zram_compr_kb"] = int(parti[0]) // 1024, int(parti[1]) // 1024
	else:
		orig = _citesteSys(os.path.join(sys_zram, "orig_data_size"))
		compr = _citesteSys(os.path.join(sys_zram, "compr_data_size"))
		if orig and compr and orig.isdigit() and compr.isdigit():
			rez["zram_orig_kb"], rez["zram_compr_kb"] = int(orig) // 1024, int(compr) // 1024
	return rez


def setareUsb():
	"""config.usage.hds_swap_usb_automat (Yes/No, factory default Yes), created here on first request (not in UsageConfig,
	to avoid conflicts with other batches); None outside the receiver (tests on PC)."""
	try:
		from Components.config import config, ConfigYesNo
	except Exception:
		return None
	el = getattr(config.usage, SETARE_USB, None)
	if el is None:
		el = ConfigYesNo(default=True)
		setattr(config.usage, SETARE_USB, el)
	return el


def usbAutomat():
	el = setareUsb()
	return True if el is None else bool(el.value)


def textUsb(da=None):
	"""Setting row, the same on TV and on the /swap page."""
	da = usbAutomat() if da is None else da
	return _("Swap automat pe stick: %s") % (_("Da") if da else _("Nu"))


def textUsbExplicatie():
	return _("Cu Da, receptorul cu memorie puțină pune singur swap pe stick când nu-i ajunge memoria, și te anunță să nu "
		"scoți stickul cât e pornit. Cu Nu, swap-ul de pe stick pornește numai de aici. Swap-ul comprimat din memorie (zram) "
		"rămâne pornit oricum.")


def textZram(active=None, cale_swaps=None):
	if zramActiv(active, cale_swaps):
		return _("Swap comprimat în memorie (zram): pornit, folosit întâi.")
	return _("Swap comprimat în memorie (zram): nu e pornit.")


def textStickPus():
	return _("Receptorul folosește acum stickul ca memorie în plus (swap). Nu scoate stickul cât receptorul e pornit: "
		"întâi oprește receptorul sau alege Demontează în Montarea discurilor.")


def anuntaStickPus():
	"""On-screen message when swap is placed on a removable stick (on the enigma2 thread)."""
	if pePC():
		return
	try:
		from Tools import Notifications
		from Screens.MessageBox import MessageBox
		Notifications.AddPopup(textStickPus(), MessageBox.TYPE_INFO, 20, "HdsSwapStickPus")
	except Exception as e:
		print("[HdsSwap] anuntul pentru stickul pus: %s" % e)


def _cmaMare(mem):
	"""Some older 1 GiB kernels omit CmaTotal. Require actual pressure before using USB."""
	total = mem.get("MemTotal", 0)
	return 768 * 1024 <= total <= 1024 * 1024 and (
		"CmaTotal" not in mem or mem["CmaTotal"] >= total // 4)


def trebuieStick(cale_swaps=None, total_mb=None, active=None):
	"""Preserve the static thresholds and also account for low headroom despite zram."""
	if pePC():
		return False
	total = memorieTotalaMb() if total_mb is None else total_mb
	prag = PRAG_STICK_CU_ZRAM_MB if zramActiv(active, cale_swaps) else PRAG_MEMORIE_SWAP_AUTOMAT_MB
	if total < prag:
		return True
	if total > 1024:
		return False
	mem = stareMemorie()
	return _cmaMare(mem) and mem.get("MemAvailable", PRAG_DISPONIBIL_KB) < PRAG_DISPONIBIL_KB


def peDisculImaginii(swap, radacina=None, cale_mounts=None):
	"""Swap (partition /dev/sdXN or file) stays on the disk from which the image runs (root on USB)."""
	radacina = _radacinaUsb() if radacina is None else radacina
	if (radacina or {}).get("fel") != "usb":
		return False
	disc = radacina.get("disc") or ""
	if estePartitie(swap):
		return _eDinDisc(swap[5:], disc)
	if os.path.dirname(swap.replace(os.sep, "/")) in ("", "/"):
		return True
	return _eDinDisc(_dispozitivPentru(swap, cale_mounts), disc)


def anuntaStick():
	if pePC():
		return
	if not usbAutomat() or not trebuieStick():
		# SPK0912S: with "Automatic swap on stick: No", or when RAM + zram are sufficient (laStick no longer puts anything on the stick), the announcement
		# would promise something the receiver doesn't do (it is also called by the navigator, HdsNavigator/lansator.py)
		return
	try:
		from Tools import Notifications
		from Screens.MessageBox import MessageBox
		Notifications.AddPopup(textStick(), MessageBox.TYPE_INFO, 30, "HdsSwapStick")
	except Exception as e:
		print("[HdsSwap] anuntul pentru stick: %s" % e)


def _puncteSwapAutomat(linii, radacina=None):
	"""[(device, point)] where swapfile.hds can be created automatically: first root, when the image runs from a stick
	(NAV10: Vu+ Solo SE from the USB image has 559 MB and no other disk; root is mounted as /dev/root), then external
	partitions /dev/sd* mounted rw, with a filesystem from _FS_SWAP_AUTOMAT, excluding / and /boot."""
	rez = []
	for linie in linii:
		p = linie.split()
		if len(p) < 4 or p[2] not in _FS_SWAP_AUTOMAT or "ro" in p[3].split(","):
			continue
		punct = _decodeaza(p[1])
		if punct == "/":
			if (radacina or {}).get("fel") == "usb" and ("/", "/") not in rez:
				rez.insert(0, ("/", "/"))
			continue
		if not estePartitie(p[0]) or punct in EXCLUSE:
			continue
		rez.append((p[0], punct))
	return rez


def faSingur(ruleaza=None, cale_mounts=None, radacina=None, numai_imaginea=False):
	"""Create swap on a mounted local disk. Prefer 1 GiB on CMA-heavy boxes when space permits."""
	if pePC():
		return {"stare": "pc"}
	ruleaza = ruleaza or _ruleaza
	erori = []
	try:
		with open(cale_mounts or CALE_MOUNTS, encoding="utf-8", errors="surrogateescape") as f:
			linii = f.read().splitlines()
	except OSError as e:
		return {"erori": ["mounts: %s" % e]}
	vazute = set()
	for disp, punct in _puncteSwapAutomat(linii, radacina):
		if numai_imaginea and punct != "/":
			continue
		if disp in vazute:
			continue
		vazute.add(disp)
		loc_mb = (_liber(punct) or 0) // (1024 * 1024) - MARJA_MB
		if loc_mb < MARIME_MB_IMPLICITA:
			erori.append("%s: loc putin" % punct)
			continue
		cale = caleSwap(punct)
		if os.path.lexists(cale):
			continue
		marime = 1024 if loc_mb >= 1024 and _cmaMare(stareMemorie()) else MARIME_MB_IMPLICITA
		cod, text = ruleaza(["dd", "if=/dev/zero", "of=" + cale, "bs=1M", "count=%d" % marime])
		if cod != 0:
			erori.append("dd %s: %s %s" % (cale, cod, (text or "").strip()[-120:]))
			try:
				os.remove(cale)
			except OSError:
				pass
			continue
		try:
			os.chmod(cale, 0o600)
		except OSError:
			pass
		for comanda in (["mkswap", cale], ["swapon", cale]):
			cod, text = ruleaza(comanda)
			if cod != 0:
				erori.append("%s: %s %s" % (comanda[0], cod, (text or "").strip()[:120]))
				# NAV10: the file that doesn't work as swap (e.g., a filesystem without bmap) is not left on the stick
				try:
					os.remove(cale)
				except OSError:
					pass
				break
		else:
			print("[HdsSwap] swap facut singur: %s" % cale)
			tine(cale, cale_mounts)
			return {"swap": cale}
	return {"erori": erori or ["niciun disc extern cu loc"]}


_pornire = {"ceas": None, "lucru": None, "pas": 0}
# flag in /tmp (in memory, cleared on receiver reboot): attempts were made in this boot session, so an interface
# restart doesn't start a swap stopped from the screen (it remains stopped until the next boot)
CALE_SEMN_PORNIRE = "/tmp/hds-swap-pornire-facuta"
CALE_SWAP_TIMPURIU = "/tmp/hds-swap-timpuriu-stick"


def pornesteInainte(cale_setari="/etc/enigma2/settings"):
	"""Same swap boot, before interface imports on boards under 256 MiB."""
	if memorieTotalaMb() >= 256 or os.path.exists(CALE_SEMN_PORNIRE) or os.path.exists(CALE_SEMN_PORNIRE + ".oprit"):
		return {"stare": "nu"}
	# Config is not yet loaded. We only read the existing choice, without UI imports.
	usb = True
	try:
		with open(cale_setari, encoding="utf-8", errors="replace") as f:
			for rand in f:
				if rand.startswith("config.usage.hds_swap_usb_automat="):
					usb = rand.partition("=")[2].strip().lower() not in ("false", "0", "no")
	except OSError:
		pass
	try:
		pornesteZram()
	except Exception as e:
		print("[HdsSwap] zram inainte de interfata: %s" % type(e).__name__)
	rez = pornesteSingur(usb=usb)
	if rez.get("stare") == "pornit" and rez.get("avertizare"):
		try:
			with open(CALE_SWAP_TIMPURIU, "w") as f:
				f.write("1\n")
		except OSError:
			pass
	# Without end flag: disks that appear late and notification are handled in GUI.
	return rez


# NAV10 (0.8.0): stick inserted AFTER boot (announcement says „nothing to press”): on receivers with little memory and no
# swap, at STICK_ASTEPTARE_S after Hotplug announces it (mounting comes after), same pornesteSingur on a thread
STICK_ASTEPTARE_S = 15
_stick = {"ceas": None}


def _verificaPresiunea():
	"""Reuse the watchdog sample. Only dispatch disk work once per low-memory episode."""
	try:
		mostre = _pornire["paznic"].firOcupat.mostre
		mem = mostre[-1].get("memorie") if mostre else None
		if not mem:
			return
		if mem[0] >= PRAG_DISPONIBIL_KB:
			_pornire["presiune"] = False
			return
		if _pornire.get("presiune") or inLucru() or _pornire["lucru"] is not None or not usbAutomat():
			return
		_dupaStick()
		_pornire["presiune"] = True
	except Exception as e:
		print("[HdsSwap] MemAvailable: %r" % (e,))


def _urmaresteMemoria():
	"""No extra polling timer or worker. Hotplug still handles a disk inserted later."""
	if not _cmaMare(stareMemorie()):
		return
	from Components.HdsPaznic import bataie
	paznic = bataie()
	_pornire["paznic"] = paznic
	if _verificaPresiunea not in paznic.timer.callback:
		paznic.timer.callback.append(_verificaPresiunea)


def _legaHotplug():
	try:
		from Plugins.SystemPlugins.Hotplug.plugin import hotplugNotifier
	except Exception as e:
		print("[HdsSwap] hotplug: %r" % (e,))
		return
	if laStick not in hotplugNotifier:
		hotplugNotifier.append(laStick)


def trebuieSwapAcum(cale_swaps=None):
	"""Receiver where RAM + zram are insufficient (trebuieStick), with "Automatic swap on stick: Yes" and no disk swap
	enabled (zram doesn't replace it)."""
	if _pornire.get("oprit") or not trebuieStick(cale_swaps) or not usbAutomat():
		return False
	return not [a for a in swapuriActive(cale_swaps) if not _neluat(a)]


def laStick(device, stare):
	"""hotplugNotifier: "1" = stick or disk inserted, before mounting; otherwise removed (STK0612A: swapoff on the swap located on it)"""
	if pePC():
		return
	if stare != "1":
		laScoatere(device)
		return
	if not trebuieSwapAcum():
		return
	try:
		from enigma import eTimer
		if _stick["ceas"] is None:
			_stick["ceas"] = eTimer()
			try:
				_stick["legatura"] = _stick["ceas"].timeout.connect(_dupaStick)
			except AttributeError:
				_stick["ceas"].callback.append(_dupaStick)
		_stick["ceas"].start(STICK_ASTEPTARE_S * 1000, True)
	except Exception as e:
		print("[HdsSwap] stick: %r" % (e,))


def _dupaStick():
	if inLucru() or _pornire["lucru"] is not None or not trebuieSwapAcum():
		return
	from Components.HdsImportSurse import Lucrare

	def gata(rez, eroare):
		global _revizie_inventar
		_pornire["lucru"] = None
		print("[HdsSwap] stick pus: %s" % (eroare or rez))
		if rez and rez.get("stare") == "pornit":
			_inventar["semn"] = None
			_revizie_inventar += 1
			if rez.get("avertizare"):
				anuntaStickPus()
	_pornire["lucru"] = Lucrare(pornesteSingur, gata)


class PresiuneRam:
	"""Warn once per sustained episode, after cleanup, with hysteresis."""
	def __init__(self):
		self.scazut = 0
		self.anuntat = False
		self.trim = 0

	def pas(self, kb):
		if kb is None or kb >= 20 * 1024:
			self.scazut = 0
			if kb is not None and kb >= 48 * 1024:
				self.anuntat = False
			return False
		self.scazut += 1
		if self.scazut < 3 or self.anuntat:
			return False
		self.anuntat = True
		return True

	def masoara(self):
		import sys
		from Tools import HdsRam
		now = time.monotonic()
		HdsRam.retrage(now)
		index = sys.modules.get("Components.HdsIndexCanale")
		if index is not None:
			index.elibereaza_inactiv(now)
		kb = stareMemorie().get("MemAvailable")
		prepared = sys.modules.get("Components.HdsCodPregatit")
		if prepared is not None:
			prepared.elibereazaExpirate(now)
		if kb is not None and kb < 150 * 1024 and now >= self.trim:
			packages = sys.modules.get("Components.HdsPachete")
			if packages is not None:
				packages.elibereazaIndicii()
			self.trim = now + 120
			HdsRam.trim()
			kb = stareMemorie().get("MemAvailable")
		return kb

	def verifica(self):
		try:
			from Components.HdsImportSurse import Lucrare
			self.lucrare = Lucrare(self.masoara, self.gata)
		except Exception as e:
			self.gata(None, type(e).__name__)

	def gata(self, kb, eroare):
		self.lucrare = None
		self.ceas.start(30000, True)
		if self.pas(None if eroare else kb):
			try:
				from Tools import Notifications
				from Screens.MessageBox import MessageBox
				print("[HdsSwap] MemAvailable=%d KiB" % kb)
				Notifications.AddPopup(textRam(kb), MessageBox.TYPE_INFO, 20, "HdsRam")
			except Exception as e:
				print("[HdsSwap] RAM: %s" % e)

	def programeaza(self):
		from enigma import eTimer
		self.ceas = eTimer()
		try:
			self.legatura = self.ceas.timeout.connect(self.verifica)
		except AttributeError:
			self.ceas.callback.append(self.verifica)
		self.ceas.start(30000, True)


def textRam(kb):
	text = _("Memoria RAM disponibilă a scăzut la %d MB. Închide aplicațiile pe care nu le folosești, de exemplu navigatorul sau YouTube.") % (kb // 1024)
	if any(not _neluat(a) for a in swapuriActive()):
		return text + "\n" + _("Receptorul folosește deja memorie suplimentară pe disc. Lasă discul conectat.")
	if trebuieSwapAcum():
		return text + "\n" + _("Poți conecta un stick USB cu cel puțin 1 GB liber pentru memorie suplimentară.")
	return text


def porneste():
	"""Called from mytest.py: to INTARZIERI_PORNIRE_S after boot (second time for disks appearing later),
	pornesteSingur on a thread; once on receiver boot (CALE_SEMN_PORNIRE), not on every interface
	restart. On thread enigma2 only a clock; nothing on screen, result in log. NAV10: stick listener
	(laStick) is set on every interface restart."""
	if pePC():
		return
	_pornire["oprit"] = os.path.exists(CALE_SEMN_PORNIRE + ".oprit")
	_legaHotplug()
	try:
		from Tools.HdsRam import mic
		if mic() and "ram" not in _pornire:
			monitor = PresiuneRam()
			monitor.programeaza()
			_pornire["ram"] = monitor
	except Exception as e:
		print("[HdsSwap] RAM monitor: %s" % e)
	try:
		# STK0612A: file swaps already started (before an interface restart) have their descriptor again
		tineActive()
	except Exception as e:
		print("[HdsSwap] descriptorii swap-urilor: %r" % (e,))
	try:
		# SPK0912S: "Automatic swap on stick" setting (here, on the enigma2 thread) and zram now, on a thread, not at 20 s
		setareUsb()
		_pornesteZramAcum()
	except Exception as e:
		print("[HdsSwap] zram: %r" % (e,))
	if _pornire["oprit"]:
		return
	try:
		_urmaresteMemoria()
	except Exception as e:
		print("[HdsSwap] MemAvailable: %r" % (e,))
	if os.path.exists(CALE_SEMN_PORNIRE):
		print("[HdsSwap] pornirea singura s-a facut deja la aceasta pornire a receptorului")
		return
	from enigma import eTimer
	ceas = eTimer()
	try:
		_pornire["legatura"] = ceas.timeout.connect(_incearca)
	except AttributeError:
		ceas.callback.append(_incearca)
	# Allow a slow USB volume to appear up to two minutes after startup.
	timpi = INTARZIERI_PORNIRE_S
	if memorieTotalaMb() <= 1024:
		timpi += (120,)
	_pornire.update(ceas=ceas, pas=0, timpi=timpi)
	ceas.start(INTARZIERI_PORNIRE_S[0] * 1000, True)


def _pornesteZramAcum():
	"""zram on a thread, immediately (and at an interface restart: then it replies "already"); result and memory in log."""
	if _pornire.get("zram") is not None:
		return
	from Components.HdsImportSurse import Lucrare

	def gata(rez, eroare):
		_pornire["zram"] = None
		stare = (rez or {}).get("stare")
		if eroare or _pornire.get("zram_rez") != stare:
			print("[HdsSwap] zram: %s; memoria: %s" % (eroare or rez, stareMemorie()))
		_pornire["zram_rez"] = stare
		if rez and rez.get("stare") == "pornit":
			global _revizie_inventar
			_inventar["semn"] = None
			_revizie_inventar += 1
		if stare == "nu":
			# Pressure can come long after boot. On GUI only the clock; reading and commands remain on the thread.
			from enigma import eTimer
			if _pornire.get("zram_ceas") is None:
				_pornire["zram_ceas"] = eTimer()
				try:
					_pornire["zram_legatura"] = _pornire["zram_ceas"].timeout.connect(_pornesteZramAcum)
				except AttributeError:
					_pornire["zram_ceas"].callback.append(_pornesteZramAcum)
			_pornire["zram_ceas"].start(ZRAM_REVERIFICARE_S * 1000, True)
	_pornire["zram"] = Lucrare(pornesteZram, gata)


def _incearca():
	if _pornire["lucru"] is not None:
		# A hotplug/pressure job owns the callback and its timer until completion.
		_pornire["ceas"].start(STICK_ASTEPTARE_S * 1000, True)
		return
	if inLucru():
		_dupaIncercare({"stare": "amanat"}, None)
		return
	from Components.HdsImportSurse import Lucrare
	_pornire["lucru"] = Lucrare(_pornireSingura, _dupaIncercare)


def _pornireSingura():
	"""SPK0912S: first zram (if its thread in boot() is still running, its lock pornesteZram waits to finish, then replies
	"already"), so trebuieStick sees the zram; only then pornesteSingur."""
	try:
		pornesteZram()
	except Exception as e:
		print("[HdsSwap] zram inainte de pornirea singura: %r" % (e,))
	return pornesteSingur()


def _dupaIncercare(rez, eroare):
	global _revizie_inventar
	_pornire["lucru"] = None
	print("[HdsSwap] pornirea singura: %s" % (eroare or rez))
	if rez and rez.get("stare") == "pornit":
		# screen and page reread the list
		_inventar["semn"] = None
		_revizie_inventar += 1
	_pornire["pas"] += 1
	pas = _pornire["pas"]
	timpi = _pornire.get("timpi", INTARZIERI_PORNIRE_S)
	if (eroare or not rez or rez.get("stare") not in ("pornit", "deja")) and pas < len(timpi):
		_pornire["ceas"].start((timpi[pas] - timpi[pas - 1]) * 1000, True)
		return
	timpuriu = os.path.exists(CALE_SWAP_TIMPURIU)
	if timpuriu:
		try:
			os.unlink(CALE_SWAP_TIMPURIU)
		except OSError:
			pass
	if timpuriu or ((rez or {}).get("stare") == "pornit" and rez.get("avertizare")):
		# SPK0912S: swap was placed on a removable stick
		anuntaStickPus()
	if (rez or {}).get("stare") == "nimic" and trebuieStick() and not _cmaMare(stareMemorie()):
		# Eduard, 26.11.2026 22:41: "notify the user to insert stick if they don't have one" (SPK0912S: only where RAM + zram are
		# insufficient, and only with "Automatic swap on stick: Yes", see anuntaStick)
		anuntaStick()
	print("[HdsSwap] memoria dupa pornirea singura: %s" % stareMemorie())
	try:
		with open(CALE_SEMN_PORNIRE, "w") as f:
			f.write("%s\n" % (rez or {}).get("stare", "eroare"))
	except OSError as e:
		print("[HdsSwap] semnul pornirii: %s" % e)


# ------------------------------------------------------------------ STK0612A: stick removed with swap active on it
# AS543 (06.12.2026, Vu+ Solo2 0.8.0): swap created manually on /run/media/<label>-sda1/swapfile.hds remained active after the
# user removed the stick, with 258 of "Write-error on swap-device" (pages written there are lost, their processes crash). The
# system unmounts the stick lazily (umount -l, udev or Harddisk), and after that the path in /proc/swaps no longer leads
# to the file ("/swapfile.hds"), so swapoff on it no longer works. Therefore: after every swapon on a file, an open descriptor
# to it (keep); on disk removal (hotplug, laScoatere) swapoff on /proc/self/fd/N, which leads to the same file even after
# unmounting, on a thread (interface does not wait), then another location for swap, like at boot. A swap partition on a
# removed disk cannot be stopped (device no longer opens): it is attempted, and the response remains in the log.

_tinute = {}  # swap file path -> {"fd": open descriptor, "dev": partition it resides on (sda1)}
_PARTITIE_NUME_RX = re.compile(r"^(sd[a-z]+)[0-9]+$|^(mmcblk[0-9]+)p[0-9]+$")
_scoatere = {"in_lucru": set(), "lucrari": []}


def _dispozitivPentru(cale, cale_mounts=None):
	"""Resolve the backing disk or card partition from the longest matching mount point."""
	ales, disp = "", ""
	cale = cale.replace(os.sep, "/")
	try:
		with open(cale_mounts or CALE_MOUNTS, encoding="utf-8", errors="surrogateescape") as f:
			for linie in f:
				p = linie.split()
				if len(p) < 2:
					continue
				punct = _decodeaza(p[1]).replace(os.sep, "/").rstrip("/") or "/"
				if (cale == punct or cale.startswith(punct.rstrip("/") + "/")) and len(punct) >= len(ales):
					ales, disp = punct, (p[0][5:] if estePartitie(p[0]) or _MMC.fullmatch(p[0]) else "")
	except OSError:
		pass
	return disp


def tine(cale, cale_mounts=None):
	"""After swapon on a file: an open descriptor to it (without inheritance in child processes), so that swapoff can find the
	file even after the disk has been removed and lazily unmounted. Partitions do not (removed device can no longer be opened)."""
	if not cale or estePartitie(cale) or _neluat(cale) or cale in _tinute:
		return False
	try:
		fd = os.open(cale, os.O_RDONLY | getattr(os, "O_CLOEXEC", 0))
	except OSError as e:
		print("[HdsSwap] descriptorul pentru %s: %s" % (cale, e))
		return False
	_tinute[cale] = {"fd": fd, "disp": _dispozitivPentru(cale, cale_mounts)}
	return True


def elibereaza(cale):
	info = _tinute.pop(cale, None)
	if info is not None:
		try:
			os.close(info["fd"])
		except OSError:
			pass


def tineActive(cale_swaps=None, cale_mounts=None):
	"""At interface boot: descriptors for file swaps already started (their path still leads to the file)"""
	for cale in swapuriActive(cale_swaps):
		if not estePartitie(cale) and not _neluat(cale) and os.path.isfile(cale):
			tine(cale, cale_mounts)


def _eDinDisc(nume, device):
	"""partition `nume` (sda1) is exactly `device` or a partition of disk `device` (sda)"""
	if not nume or not device:
		return False
	if nume == device:
		return True
	m = _PARTITIE_NUME_RX.match(nume)
	return bool(m and (m.group(1) or m.group(2)) == device)


def _exista(nume):
	return os.path.exists("/sys/class/block/" + nume)


def swapuriScoase(device, active=None, exista=None, cale_mounts=None):
	"""Swaps to stop when disk or partition `device` (sda, sda1) has been removed: [{"path", "swapoff"}], with
	"swapoff" the path to give to swapoff (for held files, /proc/self/fd/N). And those whose disk no longer exists."""
	exista = exista or _exista
	active = swapuriActive() if active is None else active
	rez, vazute = [], set()
	for cale, info in sorted(_tinute.items()):
		disp = info.get("disp") or ""
		if disp and (_eDinDisc(disp, device) or not exista(disp)):
			rez.append({"cale": cale, "swapoff": "/proc/self/fd/%d" % info["fd"]})
			vazute.add(cale)
	for cale in active:
		if cale in vazute or _neluat(cale):
			continue
		if estePartitie(cale):
			nume = cale[5:]
			if _eDinDisc(nume, device) or not exista(nume):
				rez.append({"cale": cale, "swapoff": cale})
		elif os.path.isfile(cale):
			disp = _dispozitivPentru(cale, cale_mounts)
			if disp and (_eDinDisc(disp, device) or not exista(disp)):
				rez.append({"cale": cale, "swapoff": cale})
	return rez


def _swapoff(cale):
	"""swapoff(2) directly from the interface process (/proc/self/fd/N is its own), via libc; without ctypes, swapoff command with
	/proc/<pid>/fd/N. (code, text)"""
	try:
		import ctypes
		import ctypes.util
		libc = ctypes.CDLL(ctypes.util.find_library("c") or None, use_errno=True)
		if libc.swapoff(cale.encode("utf-8", "surrogateescape")) == 0:
			return 0, ""
		e = ctypes.get_errno()
		return e or -1, os.strerror(e) if e else "?"
	except (ImportError, OSError, AttributeError) as eroare:
		cale = cale.replace("/proc/self/", "/proc/%d/" % os.getpid())
		try:
			return _ruleaza(["swapoff", cale])
		except Exception as e:
			return -1, "%s; %s" % (eroare, e)


def opresteScoase(tinte, swapoff=None):
	"""On the worker thread: swapoff on each (swapuriScoase), then descriptor closed. [{"path", "code", "text"}]"""
	swapoff = swapoff or _swapoff
	rez = []
	for t in tinte:
		try:
			cod, text = swapoff(t["swapoff"])
		except Exception as e:
			cod, text = -1, str(e)
		rez.append({"cale": t["cale"], "cod": cod, "text": (text or "").strip()[:120]})
		# descriptor remains when swapoff failed for reasons other than "not a swap" (EINVAL): the retry path remains
		if t["cale"] in _tinute and cod in (0, 22):
			elibereaza(t["cale"])
	return rez


def _scoateSiAlege(tinte):
	rez = {"oprite": opresteScoase(tinte)}
	# like at boot: on a receiver with low memory, another disk with space receives the swap (or nothing, without a new message)
	if trebuieSwapAcum():
		rez["nou"] = pornesteSingur()
	return rez


def laScoatere(device):
	"""hotplug: disk or partition `device` has been removed. Swap on it stops immediately, on a thread (without waiting
	for the interface), then swap moves to another disk if the receiver needs it."""
	if pePC():
		return
	try:
		# Hotplug announces both the partition (sda1) and the disk (sda): a swap stops only once
		tinte = [t for t in swapuriScoase(device) if t["cale"] not in _scoatere["in_lucru"]]
	except Exception as e:
		print("[HdsSwap] stick scos: %r" % (e,))
		return
	if not tinte:
		return
	print("[HdsSwap] %s scos: opresc swap-ul %s" % (device, ", ".join(t["cale"] for t in tinte)))
	_scoatere["in_lucru"].update(t["cale"] for t in tinte)
	lucru = {}

	def gata(rez, eroare):
		global _revizie_inventar
		print("[HdsSwap] stick scos, swap: %s" % (eroare or rez))
		if ((rez or {}).get("nou") or {}).get("avertizare"):
			# SPK0912S: swap moved to another removable stick
			anuntaStickPus()
		for t in tinte:
			_scoatere["in_lucru"].discard(t["cale"])
		if lucru.get("l") in _scoatere["lucrari"]:
			_scoatere["lucrari"].remove(lucru["l"])
		_inventar["semn"] = None
		_revizie_inventar += 1
	try:
		from Components.HdsImportSurse import Lucrare
		# Work requires being kept alive until the end (its eTimer)
		lucru["l"] = Lucrare(lambda: _scoateSiAlege(tinte), gata)
		_scoatere["lucrari"].append(lucru["l"])
	except Exception as e:
		print("[HdsSwap] firul pentru swapoff: %r" % (e,))
		gata(_scoateSiAlege(tinte), None)


# ------------------------------------------------------------------ SPK0912S: stop before unmount
def opresteSwapDisc(dispozitiv, swapoff=None, active=None, cale_mounts=None):
	"""On the unmount worker thread (Components/HdsMontareDiscuri, "Unmount" on TV and in /mount-disks): swapoff on
	swaps from the disk of `dispozitiv` (sdb1 -> whole disk sdb), BEFORE umount, while the stick is still in the
	receiver (after removal pages on it cannot be read: Kernel panic on GI S 8120). What is in swap is moved back to
	memory (and zram); if it doesn't fit, swapoff errors out and the disk remains mounted.
	{"good": bool, "stopped": [{"path", "code", "text"}], "text": refusal reason}"""
	global _revizie_inventar
	nume = os.path.basename((dispozitiv or "").rstrip("/"))
	m = re.match(r"^(mmcblk[0-9]+|nvme[0-9]+n[0-9]+)(p[0-9]+)?$", nume)
	disc = m.group(1) if m else re.sub(r"[0-9]+$", "", nume)
	if not disc:
		return {"bun": True, "oprite": []}
	tinte = swapuriScoase(disc, active=active, exista=lambda n: True, cale_mounts=cale_mounts)
	if not tinte:
		return {"bun": True, "oprite": []}
	print("[HdsSwap] demontarea lui %s: opresc swap-ul %s" % (dispozitiv, ", ".join(t["cale"] for t in tinte)))
	oprite = opresteScoase(tinte, swapoff)
	_inventar["semn"] = None
	_revizie_inventar += 1
	rele = [o for o in oprite if o["cod"] != 0]
	if rele:
		return {"bun": False, "oprite": oprite, "text": _("Swap-ul de pe acest disc nu s-a putut opri (codul %d), deci "
			"discul rămâne montat. Încearcă din nou peste puțin timp.") % (rele[0]["cod"] if isinstance(rele[0]["cod"], int) else -1)}
	return {"bun": True, "oprite": oprite}


if __name__ == "__main__":
	import sys
	if sys.argv[1:2] == ["inainte"]:
		sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
		try:
			print("[HdsSwap] inainte de interfata: %s" % pornesteInainte(sys.argv[2] if len(sys.argv) > 2 else "/etc/enigma2/settings"))
		except Exception as e:
			print("[HdsSwap] inainte de interfata: %s" % type(e).__name__)
