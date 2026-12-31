# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsStocare.py: "is there a real disk there?" for recordings and timeshift.
#
# Why: on Viper 4K V20 /media is a tmpfs of 64 KB, so /media/hdd (and /hdd, link to it) looks like
# a disk, but it is RAM. The default recording location (/hdd/movie/, Tools/Directories.py) passed the old check
# (fileExists(path, 'w'): tmpfs is writable), the recording started and failed immediately with "Write error while
# recording. Disk full?". Here the location is checked after /proc/mounts: not in RAM, not on the receiver's internal
# memory (root; a recording would fill it), with a minimum size. When it is not a real disk, the recording does not
# start and the user receives a clear message (RecordTimer.py, Screens/InfoBarGenerics.py).
#
# Same rule as in Components/HdsFonturiGoogle.py (_altaPartitie, _esteInMemorie); I do not import it from there, because
# those are internal functions of another module, with their own tests. To be unified in one place.
#
# Root on an external disk (discRadacina): the image can boot from a USB or SATA disk (multi-boot: root=UUID=... rootsubdir=linuxrootfs14
# in /proc/cmdline, /dev/sdc1 on / in /proc/mounts). The root is then a SUBFOLDER of the partition, which an image write deletes
# along with everything in it (ofgwrite, flash_ext4.c: rm on /oldroot_remount/<subfolder>). The remaining space is the top of the
# partition, outside the subfolder: Components/Harddisk.py mounts it a second time on a stable name. Through that mount, the disk
# is a good location; through the root mount (/home/root/, /movie) the location receives the image motive. Root in the
# receiver's internal memory, and with multiple image locations on it, remains the internal motive, as before.
#
# The file does not import anything from enigma2 on load: PC tests use it directly.

import os
import sys
import re

# File systems residing in RAM: do not survive even a reboot (as in HdsFonturiGoogle.py).
FS_IN_MEMORIE = ("tmpfs", "ramfs", "devtmpfs", "overlay", "squashfs", "rootfs")
# Below that it's not a recording location (/media tmpfs has 64 KB; one HD minute is ~50 MB).
MINIM_DISC = 64 * 1024 * 1024
# Recommended capacity only; boot-device identity must never depend on this threshold.
MINIM_RADACINA = 16 * 1000 ** 3
# On the image disk a recording does not start below that: it also holds receiver settings
LIBER_MINIM_RADACINA = 2 * 1024 ** 3
# read-only bit from statvfs.f_flag (os.ST_RDONLY does not exist on PC)
ST_RDONLY = 1
_ATA_RX = re.compile(r"/ata[0-9]+/")
_DISC_SD_RX = re.compile(r"^sd[a-z]+$")
_DISC_MMC_RX = re.compile(r"^mmcblk[0-9]+$")
# rootsubdir=linuxrootfs14 (disk locations with STARTUP) or, for Vu+ 4K USB/HDD kexec locations, a model folder in front:
# rootsubdir=uno4kse/linuxrootfs5 (Components/HdsPornireMultipla.SUBDOSAR_KEXEC; USI 16.11.2026: without it the partition
# would not mount entirely, /media/hdd ended up linked to / (location folder) and recordings were refused as on
# internal memory, although other images record on the same disk, at the top of the partition)
_SUBDOSAR_RX = re.compile(r"(?:^|\s)rootsubdir=((?:[A-Za-z0-9_-]{1,40}/)?[A-Za-z0-9_]+)(?:\s|$)")
# 0.8.0 (HDD0312A, 03.12.2026, .129 ZGEMMA H8.2H Plus booted from stick): when booting from stick on ZGEMMA h8/h8se
# (Components/HdsPornireStick) the kernel initramfs from internal memory reads STARTUP from stick by itself and boots
# <p2>/linuxrootfsN, and /proc/cmdline remains root=ubi0:rootfs, without rootsubdir=. The subfolder is then only
# visible in /proc/self/mountinfo: root field of the / row (e.g., /linuxrootfs1). Only image locations (linuxrootfsN, with
# model folder in front for kexec), not any subfolder.
_SUBDOSAR_INFO_RX = re.compile(r"^(?:[A-Za-z0-9_-]{1,40}/)?linuxrootfs[0-9]{1,2}$")
CALE_MOUNTINFO = "/proc/self/mountinfo"
# Working data of the USB image on the entire partition. /run enters empty in the
# full copy (HdsCopieImagine.EMPTY); reinstallation deletes this folder too.
DOSAR_DATE_IMAGINE = "/run/hds-date-imagine"
# image folders and their data, at the top of a multi-boot partition
_DOSAR_IMAGINE_RX = re.compile(r"^(linuxrootfs[0-9]+|userdata[0-9]*)$")


def _blocuri():
	"""Tools.BlockDevices (0.8.0, MNT1: paths in sysfs and on old kernels), and when the file runs alone (python3
	<file>.py) or is loaded without the Tools package: the file from Tools nearby"""
	import sys
	m = sys.modules.get("hds_block_devices")
	if m is not None:
		return m
	try:
		from Tools import BlockDevices as m
		if hasattr(m, "sysBlockPath"):
			return m
	except ImportError:
		pass
	import importlib.util
	baza = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "Tools", "BlockDevices")
	spec = importlib.util.spec_from_file_location("hds_block_devices", baza + (".py" if os.path.exists(baza + ".py") else ".pyc"))
	m = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(m)
	sys.modules["hds_block_devices"] = m
	return m


def _(text):
	try:
		import builtins
		return builtins._(text)
	except (AttributeError, ImportError, NameError):
		return text


def _montari(cale_mounts="/proc/mounts"):
	lista = []
	try:
		with open(cale_mounts, "r", encoding="utf-8", errors="surrogateescape") as f:
			for linie in f:
				parti = linie.split()
				if len(parti) >= 3:
					lista.append((parti[1].replace("\\040", " "), parti[2], parti[0]))
	except (OSError, IOError):
		pass
	return lista


def _potrivire(cale, lista, realpath=None):
	"""Row from `lista` (first mount point) that holds `cale`: the longest suitable point; for equal points, the later
	mount, which covers the previous one, like "rootfs /" followed by "/dev/mmcblk0p10 /". None if there is none."""
	cale = (realpath or os.path.realpath)(cale)
	potrivit = None
	for rand in lista:
		punct = rand[0]
		if cale == punct or cale.startswith(punct.rstrip("/") + "/") or punct == "/":
			if potrivit is None or len(punct) >= len(potrivit[0]):
				potrivit = rand
	return potrivit


def montarePentru(cale, montari=None, realpath=None):
	"""(point, type, device) of the mount that holds `cale`, or None."""
	return _potrivire(cale, montari if montari is not None else _montari(), realpath)


def _optiuniMontari(cale_mounts="/proc/mounts"):
	"""[(point, set of options)] from /proc/mounts."""
	lista = []
	try:
		with open(cale_mounts, "r", encoding="utf-8", errors="surrogateescape") as f:
			for linie in f:
				parti = linie.split()
				if len(parti) >= 4:
					lista.append((parti[1].replace("\\040", " "), set(parti[3].split(","))))
	except (OSError, IOError):
		pass
	return lista


def montataNumaiCitire(cale, optiuni=None, realpath=None):
	"""True when the mount that holds `cale` has the ro option in /proc/mounts. A FAT with an error (errors=remount-ro) receives only
	the superblock flag from the kernel: /proc/mounts shows it, and statvfs.f_flag might not show it."""
	m = _potrivire(cale, optiuni if optiuni is not None else _optiuniMontari(), realpath)
	return m is not None and "ro" in m[1]


def _citesteSys(cale):
	try:
		with open(cale, "r", encoding="utf-8", errors="replace") as f:
			return f.read().strip()
	except (OSError, IOError):
		return ""


def _cmdline():
	return _citesteSys("/proc/cmdline")


def _discExtern(disc, real, citeste):
	"""Disk is not internal memory: sd* on USB or an ATA port, mmcblk only card (device/type SD; eMMC internal
	memory is MMC). Anything else (ubi, mtd, an unknown name) remains internal memory."""
	if _DISC_SD_RX.match(disc):
		return "/usb" in real or _ATA_RX.search(real + "/") is not None
	if _DISC_MMC_RX.match(disc):
		return citeste("/sys/block/%s/device/type" % disc) == "SD"
	return False


_radacina = {}


def uitaRadacina():
	"""For tests: root disk does not change while receiver is running, so it is found only once."""
	_radacina.clear()


def dateRadacina(cmdline=None, st_dev=None, realpath=None, citeste=None, mountinfo=None):
	"""Data backup only, never a safe backup destination: entire ext
	USB partition proven by st_dev, sysfs and mountinfo. No disk reads."""
	proba = cmdline is not None or st_dev is not None
	if not proba and "date" in _radacina:
		return _radacina["date"]
	try:
		rez = _afla(cmdline, st_dev, None, realpath, citeste,
			"" if proba and mountinfo is None else mountinfo, numai_date=True)
		if rez and not rez.get("dosar_date"):
			rez = None
	except (OSError, IOError, AttributeError, ValueError, TypeError):
		rez = None
	if not proba:
		_radacina["date"] = rez
	return rez


def dateImagineMontate(radacina, punct, mountinfo=None):
	"""The exact bind of the dedicated folder, not another mount of the same partition."""
	rand = None
	for linie in (_citesteSys(CALE_MOUNTINFO) if mountinfo is None else mountinfo).splitlines():
		campuri = linie.split()
		if len(campuri) >= 10 and campuri[4] == punct:
			rand = campuri
	if not rand or "-" not in rand:
		return False
	sep = rand.index("-")
	return bool(len(rand) > sep + 3 and rand[2] == radacina.get("dev") and rand[3] == DOSAR_DATE_IMAGINE
		and "rw" in rand[5].split(",") and rand[sep + 1] in ("ext2", "ext3", "ext4")
		and "ro" not in rand[sep + 3].split(","))


def pregatesteDateImagine(radacina, valid=lambda: True):
	"""On worker: no RAM, links or foreign folder; only small local writes.
	An existing folder must have our mark. Nothing is deleted."""
	if radacina.get("dosar_date") != DOSAR_DATE_IMAGINE or not valid():
		return False
	try:
		dev = os.stat("/").st_dev
		if "%d:%d" % (os.major(dev), os.minor(dev)) != radacina.get("dev"):
			return False
		for cale in ("/run", DOSAR_DATE_IMAGINE, DOSAR_DATE_IMAGINE + "/movie"):
			if os.path.islink(cale):
				return False
			if os.path.lexists(cale) and (not os.path.isdir(cale) or os.stat(cale).st_dev != dev):
				return False
		if not os.path.isdir("/run") or montataNumaiCitire("/run"):
			return False
		v = os.statvfs("/run")
		if v.f_flag & ST_RDONLY:
			return False
		marcaj = DOSAR_DATE_IMAGINE + "/.hds-date"
		if os.path.isdir(DOSAR_DATE_IMAGINE):
			if os.path.islink(marcaj) or _citesteSys(marcaj) != "hds-date-1":
				return False
		else:
			if not valid():
				return False
			os.mkdir(DOSAR_DATE_IMAGINE, 0o700)
			with open(marcaj, "x", encoding="ascii") as f:
				f.write("hds-date-1\n")
		if not valid():
			return False
		os.makedirs(DOSAR_DATE_IMAGINE + "/movie", exist_ok=True)
		return valid()
	except (OSError, IOError, AttributeError, ValueError):
		return False


def subdosarRadacina(mountinfo, dev=None):
	"""Partition subfolder where root resides, from /proc/self/mountinfo text: root field of the last row with mount
	point / (a later mount covers the previous one), without / at the beginning; "" when root is the whole partition,
	when the field is not in the form of an image location or when missing. `dev`: "major:minor" of root; then
	only that device's row is taken."""
	gasit = ""
	for rand in (mountinfo or "").splitlines():
		parti = rand.split(" - ", 1)[0].split()
		if len(parti) < 5 or parti[4] != "/":
			continue
		if dev is not None and parti[2] != dev:
			continue
		gasit = parti[3]
	sub = gasit.strip("/")
	if not sub or not _SUBDOSAR_INFO_RX.match(sub):
		return ""
	return sub


def discRadacina(cmdline=None, st_dev=None, statvfs=None, realpath=None, citeste=None, mountinfo=None):
	"""{partition, disk, subfolder, real} when image boots from an external disk, from a partition
	subfolder, otherwise None. Name comes from root numbers (stat, /sys/dev/block), not from /proc/mounts nor from
	root= : there can be /dev/root or UUID=... Only /sys and /proc, so it works on enigma2 thread; only once.
	Subfolder comes from rootsubdir= (/proc/cmdline); without it, from /proc/self/mountinfo (ZGEMMA stick boot,
	HDD0312A), and then the result also has "backup": True: boot disk takes /media/hdd only when no other disk takes
	it (Components/Harddisk.addSystemDisk). `mountinfo`: /proc/self/mountinfo text, for tests; in tests (cmdline or st_dev
	given) without it the actual file is not read."""
	proba = cmdline is not None or st_dev is not None
	if "rez" in _radacina and not proba:
		return _radacina["rez"]
	rez = None
	try:
		rez = _afla(cmdline, st_dev, statvfs, realpath, citeste, "" if proba and mountinfo is None else mountinfo)
	except (OSError, IOError, AttributeError, ValueError, TypeError):
		rez = None
	if not proba:
		_radacina["rez"] = rez
	return rez


def _blocRadacina(st_dev, realpath, citeste):
	citeste = citeste or _citesteSys
	realpath = realpath or os.path.realpath
	if st_dev is None:
		st_dev = os.stat("/").st_dev
	mare, mic = os.major(st_dev), os.minor(st_dev)
	if not mare:
		# overlay, ubifs, nfs: no block device
		return None
	# 0.8.0 (MNT1): on old sysfs (Vu+ Duo2) link leads to /sys/block/sda/sda1; bus location from .../device
	real = _blocuri().physicalBlockPath(realpath("/sys/dev/block/%d:%d" % (mare, mic)), realpath)
	parti = real.split("/")
	if "block" not in parti or parti.index("block") + 1 >= len(parti):
		return None
	disc, partitie = parti[parti.index("block") + 1], parti[-1]
	if not _discExtern(disc, real, citeste):
		return None
	return disc, partitie, real, mare, mic


def discPartajatMontat():
	"""Only for mounting, not for image copies. When booting from a non-standard
	subfolder, we also request mounting of the entire external partition."""
	bloc = _blocRadacina(None, None, None)
	if not bloc:
		return None
	disc, partitie, real, mare, mic = bloc
	montari = {m[0]: m for m in _montariCuRadacina(_citesteSys(CALE_MOUNTINFO))}
	rad = montari.get("/")
	if not rad or rad[2] != "%d:%d" % (mare, mic) or rad[3] == "/" or rad[1] not in ("ext2", "ext3", "ext4"):
		return None
	for punct, fel, dev, baza, opt in montari.values():
		if (punct.startswith("/media/") and baza == "/" and (fel, dev) == rad[1:3]
			and "rw" in opt and "ro" not in opt):
			return {"partitie": partitie, "disc": disc, "subdosar": rad[3][1:], "real": real, "rezerva": True}
	return None


def _afla(cmdline, st_dev, statvfs, realpath, citeste, mountinfo=None, numai_date=False):
	bloc = _blocRadacina(st_dev, realpath, citeste)
	if not bloc:
		return None
	disc, partitie, real, mare, mic = bloc
	cmd = _cmdline() if cmdline is None else cmdline
	gasit = _SUBDOSAR_RX.search(cmd or "")
	if gasit is None:
		if mountinfo is None:
			mountinfo = _citesteSys(CALE_MOUNTINFO)
		sub = subdosarRadacina(mountinfo, "%d:%d" % (mare, mic))
		if sub:
			# ZGEMMA from stick (HDD0312A): same location as for rootsubdir=, but disk holds /media/hdd only as backup
			return {"partitie": partitie, "disc": disc, "subdosar": sub, "real": real, "rezerva": True}
		if numai_date and _DISC_SD_RX.match(disc) and "/usb" in real:
			# Root field must be exactly /, on the real device of /. An unknown
			# subfolder, NFS, NAND or RAM does not become backup.
			rand = None
			for linie in (mountinfo or "").splitlines():
				parti_m = linie.split()
				if len(parti_m) >= 10 and parti_m[4] == "/":
					rand = parti_m
			if rand and rand[2] == "%d:%d" % (mare, mic) and rand[3] == "/":
				sep = rand.index("-") if "-" in rand else -1
				if sep >= 6 and len(rand) > sep + 2 and rand[sep + 1] in ("ext2", "ext3", "ext4"):
					return {"partitie": partitie, "disc": disc, "subdosar": "", "real": real,
						"rezerva": True, "dosar_date": DOSAR_DATE_IMAGINE, "dev": "%d:%d" % (mare, mic)}
		# image occupies the whole partition: writing an image deletes everything on it, so there is no remaining location there
		return None
	# Disk identity protects both mounting and formatting. Available
	# space is checked separately, when starting a recording.
	return {"partitie": partitie, "disc": disc, "subdosar": gasit.group(1), "real": real}


def _inDosarImagine(cale, punct, radacina, realpath=None):
	"""Path, seen through the second partition mount, leads to the current image folder or another image on disk. At kexec
	(subfolder <model>/linuxrootfsN) the entire <model> folder holds the image locations."""
	cale = (realpath or os.path.realpath)(cale)
	primul = cale[len(punct.rstrip("/")):].lstrip("/").split("/")[0]
	al_imaginii = (radacina.get("subdosar") or "").split("/")[0]
	return bool(al_imaginii) and primul == al_imaginii or _DOSAR_IMAGINE_RX.match(primul) is not None


def _montariCuRadacina(text):
	"""Mount coordinates in partition, including for bind and chroot."""
	lista = []
	for linie in (text or "").splitlines():
		campuri = linie.split()
		try:
			sep = campuri.index("-")
		except ValueError:
			continue
		if sep < 6 or len(campuri) <= sep + 3:
			continue
		def cale(camp):
			return re.sub(r"\\([0-7]{3})", lambda m: chr(int(m.group(1), 8)), camp)
		rad, punct = cale(campuri[3]), cale(campuri[4])
		if any(not p.startswith("/") or any(c in (".", "..", "") for c in p[1:].split("/"))
			for p in (rad, punct) if p != "/"):
			continue
		lista.append((punct, campuri[sep + 1], campuri[2], rad,
			set(campuri[5].split(",")) | set(campuri[sep + 3].split(","))))
	return lista


def _datePersistenteLangaImagine(cale, montare, dev, realpath=None):
	"""Check only for recordings, without expanding the backup contract.

	A common device does not mean internal memory. We require sysfs proof
	of the external disk and the real subfolder from mountinfo. Path is
	translated through its mount root, so that no bind hides another image.
	"""
	realpath = realpath or os.path.realpath
	try:
		lista = _montariCuRadacina(_citesteSys(CALE_MOUNTINFO))
		if not lista:
			return None
		mare, mic = os.major(dev), os.minor(dev)
		if not mare:
			return False, "intern"
		real = _blocuri().physicalBlockPath(realpath("/sys/dev/block/%d:%d" % (mare, mic)), realpath)
		parti = real.split("/")
		if "block" not in parti or parti.index("block") + 1 >= len(parti):
			return False, "intern"
		if not _discExtern(parti[parti.index("block") + 1], real, _citesteSys):
			return False, "intern"
		rad = _potrivire("/", lista, lambda p: p)
		tinta = _potrivire(cale, lista, realpath)
		identitate = "%d:%d" % (mare, mic)
		if (not rad or not tinta or rad[2] != identitate or tinta[2] != identitate
			or rad[1] not in ("ext2", "ext3", "ext4") or tinta[1] != rad[1]
			or not montare or tinta[:2] != montare[:2]):
			return False, "intern"
		if rad[3] == "/":
			# Image occupies the entire partition, without a persistent location next to it.
			return False, "imagine"
		relativ = realpath(cale)[len(tinta[0].rstrip("/")):].lstrip("/")
		pe_partitie = tinta[3].rstrip("/") + "/" + relativ
		dosare = pe_partitie.lstrip("/").split("/")
		if dosare[0] == rad[3].lstrip("/").split("/")[0] or any(_DOSAR_IMAGINE_RX.match(d) for d in dosare):
			return False, "imagine"
		# Another image may have a different container. We look only at system
		# directory metadata, through a visible mount of the entire partition.
		varfuri = [p for p in lista if p[2] == identitate and p[1] == rad[1] and p[3] == "/"
			and _potrivire(p[0], lista, realpath) == p]
		if not varfuri:
			return False, "intern"
		varf = next((p[0] for p in varfuri if os.stat(p[0]).st_dev == dev), None)
		if varf is None:
			return False, "intern"
		for i in range(1, len(dosare) + 1):
			parinte = varf.rstrip("/") + "/" + "/".join(dosare[:i])
			if os.path.isdir(parinte + "/etc/enigma2") and os.path.isdir(parinte + "/usr/lib/enigma2"):
				return False, "imagine"
		if "ro" in tinta[4] or "rw" not in tinta[4]:
			return False, "numai_citire"
		return True, ""
	except (OSError, IOError, AttributeError, ValueError, TypeError):
		return False, "intern"


def verificaDisc(cale, montari=None, dev_radacina=None, statvfs=None, realpath=None, radacina=None, optiuni=None):
	"""(good, reason): reason is an empty string when the location is a real disk, otherwise one of missing, ram,
	internal, image, small, full, numai_citire, write. `cale` is the recordings folder (or timeshift). Extra
	parameters are for PC tests (`radacina`: result of discRadacina; False: root in internal memory; `optiuni`:
	result of _mountOptions). Reading touches the disk and is called on the working thread; for collection,
	cereVerificare is used."""
	if not cale:
		return False, "lipsa"
	montare = sys.modules.get("Components.HdsMontareDiscuri")
	if montare is not None and montare.schimbPeCale(cale):
		return False, "lipsa"
	statvfs = statvfs or getattr(os, "statvfs", None)
	if not cale or not os.path.isdir(cale):
		return False, "lipsa"
	if sys.platform == "win32" or os.environ.get("HDS_PROGRAM") == "linux":
		# WIN1112D (HD Satelit Windows), PCL2412A (HD Satelit Linux): no mounts of the program's own and no internal memory; the disk of the
		# computer is a real disk when it has room
		try:
			import shutil
			if shutil.disk_usage(cale).free < (1 << 30):
				return False, "plin"
			return (True, "") if os.access(cale, os.W_OK) else (False, "scriere")
		except (OSError, IOError):
			return False, "lipsa"
	m = montarePentru(cale, montari, realpath)
	if m is not None and m[1] in FS_IN_MEMORIE:
		return False, "ram"
	pe_radacina = False
	try:
		if dev_radacina is None:
			dev_radacina = os.stat("/").st_dev
		pe_radacina = os.stat(cale).st_dev == dev_radacina
	except (OSError, IOError):
		return False, "lipsa"
	if pe_radacina:
		if radacina is False:
			return False, "intern"
		if radacina is None:
			radacina = discRadacina() or dateRadacina()
		if not radacina:
			bun, motiv = _datePersistenteLangaImagine(cale, m, dev_radacina, realpath) or (False, "intern")
			if not bun:
				return False, motiv
		elif radacina.get("dosar_date"):
			return False, "imagine"
		elif m is None or m[0] == "/" or _inDosarImagine(cale, m[0], radacina, realpath):
			# through root mount, or through second mount in an image folder: writing an image deletes it
			return False, "imagine"
		else:
			# Already known slots keep the old contract when mountinfo is
			# missing; when it exists, we also check binds or other containers.
			rez = _datePersistenteLangaImagine(cale, m, dev_radacina, realpath)
			if rez is not None and not rez[0]:
				return rez
	try:
		s = statvfs(cale)
		if s.f_blocks * s.f_frsize < MINIM_DISC:
			return False, "mic"
		if pe_radacina and int(s.f_bavail) * int(s.f_frsize) < LIBER_MINIM_RADACINA:
			return False, "plin"
	except (OSError, IOError, AttributeError, TypeError):
		return False, "lipsa"
	if int(getattr(s, "f_flag", 0) or 0) & ST_RDONLY or montataNumaiCitire(cale, optiuni, realpath):
		return False, "numai_citire"
	if not os.access(cale, os.W_OK):
		# kernel puts a FAT with an error (errors=remount-ro) to read-only by itself, and statvfs continues
		if int(getattr(s, "f_flag", 0) or 0) & ST_RDONLY or montataNumaiCitire(cale, optiuni, realpath):
			return False, "numai_citire"
		return False, "scriere"
	return True, ""


def cereVerificare(cale):
	"""Verification for callers that can collect the result later.

	Does not change the synchronous verificaDisc contract: an ongoing read does not mean the location
	specifically chosen by the user must be replaced with another.
	"""
	from Components import HdsStocareDisc
	return HdsStocareDisc.cere(("verifica_disc", cale), lambda: verificaDisc(cale))


def textMotiv(motiv, cale):
	if motiv == "se_citeste":
		return _("Se citește discul...")
	if motiv == "nu_raspunde":
		return _("Discul nu răspunde.")
	return {
		"lipsa": _("locul „%s” nu există: nu este montat niciun disc acolo"),
		"ram": _("locul „%s” este în memoria RAM a receptorului, nu pe un disc"),
		"intern": _("locul „%s” este pe memoria internă a receptorului, prea mică pentru înregistrări"),
		"imagine": _("locul „%s” este în dosarul imaginii, care se șterge la o actualizare"),
		"mic": _("discul din „%s” are mai puțin de 64 MB"),
		"plin": _("pe discul din „%s” au rămas mai puțin de 2 GB liberi"),
		"numai_citire": _("pe „%s” se poate numai citi, nu și scrie"),
		"scriere": _("pe „%s” nu se poate scrie"),
	}.get(motiv, _("locul „%s” nu este un disc")) % cale


def mesajInregistrare(motiv, cale):
	return _("Înregistrarea nu poate porni: %s. Conectează un disc sau un stick USB și alege-l ca loc pentru "
		"înregistrări.") % textMotiv(motiv, cale)


def mesajTimeshift(motiv, cale):
	return _("Timeshift nu poate porni: %s. Conectează un disc sau un stick USB și alege-l ca loc pentru "
		"timeshift.") % textMotiv(motiv, cale)


# ---------------------------------------------------------------- pause (timeshift) refused by kernel
#
# The kernel does not grant pause to a service without a video track (timeshift; also when playing a file). Upon actual
# start (startTimeshift) it refuses the chosen location if missing (config.usage.timeshift_path), statfs failed or under 1 GB
# free. Python receives None from timeshift or a non-zero code from startTimeshift, so the cause is sought here, in the same
# order, so the user knows what to do, not just "channel cannot be paused".

# Mirror of the threshold in eDVBServicePlay::startTimeshift (f_bavail * f_bsize under 1024*1024*1024 -> no pause); changes
# only together with it. Kernel statfs and os.statvfs give the same f_bsize (on ext4 and FAT equal to f_frsize).
MINIM_LIBER_TIMESHIFT = 1024 * 1024 * 1024
TS_FARA_VIDEO = "fara_video"
TS_LOC = "loc"
TS_SPATIU = "spatiu"


def liberOcteti(cale, statvfs=None):
	"""Free bytes on the `cale` location for a regular program (f_bavail * f_bsize, like the kernel), or None."""
	statvfs = statvfs or getattr(os, "statvfs", None)
	try:
		s = statvfs(cale)
		return int(s.f_bavail) * int(s.f_bsize)
	except (OSError, IOError, AttributeError, TypeError, ValueError):
		return None


def locPornireTimeshift(usage):
	"""Reserved for a single boot, without changing the saved path."""
	loc = usage.timeshift_path.value
	if not loc or loc.rstrip("/") not in ("/hdd", "/media/hdd"):
		return loc
	montari = _montari()
	m = montarePentru(loc, montari)
	if not m or (m[0] != "/" and m[1] not in FS_IN_MEMORIE):
		return loc
	# /media/net can even be a local partition. We do not scan networks and
	# do not search for other disks except those allowed for timeshift.
	try:
		permise = usage.allowed_timeshift_paths.value
	except (AttributeError, KeyError, OSError):
		return loc
	for cale in permise:
		if not isinstance(cale, str) or not cale.startswith("/") or cale.rstrip("/") in ("/hdd", "/media/hdd"):
			continue
		tinta = montarePentru(cale, montari, lambda p: p.rstrip("/"))
		if not tinta or tinta[0] == "/" or not tinta[2].startswith("/dev/"):
			continue
		if montarePentru(cale, montari) != tinta:
			continue
		if verificaDisc(cale, montari)[0] and (liberOcteti(cale) or 0) >= MINIM_LIBER_TIMESHIFT:
			return cale
	return loc


def cauzaFaraTimeshift(cale, are_video, montari=None, dev_radacina=None, statvfs=None, realpath=None):
	"""Why the service did not give pause: (TS_FARA_VIDEO, None) without video track; (TS_LOC, reason) when the location
	is not a real disk (verificaDisc; and the missing path, like for the kernel's failed statfs); (TS_SPATIU, free
	bytes) under MINIM_LIBER_TIMESHIFT; ("", None) when no cause is seen (playing a file, other kernel state)."""
	if not are_video:
		return TS_FARA_VIDEO, None
	bun, motiv = verificaDisc(cale, montari, dev_radacina, statvfs, realpath)
	if not bun:
		return TS_LOC, motiv
	liber = liberOcteti(cale, statvfs)
	if liber is not None and liber < MINIM_LIBER_TIMESHIFT:
		return TS_SPATIU, liber
	return "", None


def esteStick(cale, montari=None, realpath=None, sys_block="/sys/block"):
	"""True when the `cale` location is on a stick or card reader (/sys/block/<disk>/removable = 1, as in
	Components/HdsDiscuri.py), False on a hard disk or when unknown."""
	import re
	m = montarePentru(cale, montari, realpath)
	if m is None:
		return False
	nume = os.path.basename(m[2] or "")
	potrivit = re.match(r"^(sd[a-z]+|mmcblk[0-9]+)", nume)
	if not potrivit:
		return False
	try:
		with open(os.path.join(sys_block, potrivit.group(1), "removable"), "r", encoding="utf-8", errors="replace") as f:
			return f.read().strip() == "1"
	except (OSError, IOError):
		return False


def mesajTimeshiftFaraVideo():
	return _("Pauza merge numai la canalele cu imagine: posturile de radio nu se pot pune pe pauză.")


def mesajTimeshiftSpatiu(cale, liber, stick=None):
	"""Pause does not start: under 1 GB free on its location. stick: True on a stick, False on a disk, None: found from path."""
	if stick is None:
		stick = esteStick(cale)
	mb = max(0, int(liber) // (1024 * 1024))
	if stick:
		text = _("Nu e destul loc pentru pauză pe stick: trebuie cel puțin 1 GB liber, acum sunt %d MB.") % mb
	else:
		text = _("Nu e destul loc pentru pauză pe disc: trebuie cel puțin 1 GB liber, acum sunt %d MB.") % mb
	return (text + "\n\n" + _("Fă loc ștergând înregistrările de care nu mai ai nevoie, din lista 'Filme și înregistrări'.")
		+ "\n\n" + _("Detaliu tehnic: %s") % (_("locul pauzei este %s") % cale))
