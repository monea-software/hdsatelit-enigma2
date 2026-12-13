# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsStocare.py: „e acolo un disc adevarat?” pentru inregistrari si timeshift.
#
# De ce: pe Viper 4K V20 /media e un tmpfs de 64 KB, deci /media/hdd (si /hdd, legatura spre el)
# arata a disc, dar e memorie RAM. Locul implicit al inregistrarilor (/hdd/movie/, Tools/Directories.py) trecea de
# verificarea veche (fileExists(cale, 'w'): tmpfs-ul se poate scrie), inregistrarea pornea si cadea imediat cu „Write
# error while recording. Disk full?”. Aici locul e verificat dupa /proc/mounts: nu in RAM, nu pe memoria interna a
# receptorului (radacina; o inregistrare ar umple-o), cu o marime minima. Cand nu e un disc adevarat, inregistrarea nu
# porneste si omul primeste un mesaj limpede (RecordTimer.py, Screens/InfoBarGenerics.py).
#
# Aceeasi regula ca in Components/HdsFonturiGoogle.py (_altaPartitie, _esteInMemorie); nu o import de acolo, pentru
# ca acelea sunt functii interne ale altui modul, cu probele lor. De unit intr-un singur loc.
#
# Radacina pe un disc extern (discRadacina): imaginea poate porni de pe un disc USB sau SATA (pornire multipla: root=UUID=...
# rootsubdir=linuxrootfs14 in /proc/cmdline, /dev/sdc1 pe / in /proc/mounts). Radacina e atunci un SUBDOSAR al partitiei, pe
# care scrierea unei imagini il sterge cu tot ce e in el (ofgwrite, flash_ext4.c: rm pe /oldroot_remount/<subdosar>). Locul care
# ramane e varful partitiei, in afara subdosarului: Components/Harddisk.py il monteaza a doua oara pe un nume stabil. Prin acea
# montare discul e un loc bun; prin montarea radacinii (/home/root/, /movie) locul primeste motivul imagine. Radacina in
# memoria interna a receptorului, si cu mai multe locuri de imagini pe ea, ramane motivul intern, ca inainte.
#
# Fisierul nu importa nimic din enigma2 la incarcare: probele de pe PC il folosesc direct.

import os
import sys
import re

# Sistemele de fisiere care stau in RAM: nu supravietuiesc nici macar unei reporniri (ca in HdsFonturiGoogle.py).
FS_IN_MEMORIE = ("tmpfs", "ramfs", "devtmpfs", "overlay", "squashfs", "rootfs")
# Sub atat nu e un loc de inregistrari (tmpfs-ul de /media are 64 KB; un minut HD are ~50 MB).
MINIM_DISC = 64 * 1024 * 1024
# Recommended capacity only; boot-device identity must never depend on this threshold.
MINIM_RADACINA = 16 * 1000 ** 3
# Pe discul imaginii nu se porneste o inregistrare sub atat: el tine si setarile receptorului
LIBER_MINIM_RADACINA = 2 * 1024 ** 3
# bitul de numai citire din statvfs.f_flag (os.ST_RDONLY nu exista pe PC)
ST_RDONLY = 1
_ATA_RX = re.compile(r"/ata[0-9]+/")
_DISC_SD_RX = re.compile(r"^sd[a-z]+$")
_DISC_MMC_RX = re.compile(r"^mmcblk[0-9]+$")
# rootsubdir=linuxrootfs14 (locurile de pe disc cu STARTUP) sau, la locurile kexec de pe USB/HDD ale Vu+ 4K, un dosar al
# modelului in fata: rootsubdir=uno4kse/linuxrootfs5 (Components/HdsPornireMultipla.SUBDOSAR_KEXEC; USI 16.11.2026: fara el
# partitia nu se monta intreaga, /media/hdd ajungea legat de / (dosarul locului) si inregistrarile erau refuzate ca pe
# memoria interna, desi celelalte imagini inregistreaza pe acelasi disc, in varful partitiei)
_SUBDOSAR_RX = re.compile(r"(?:^|\s)rootsubdir=((?:[A-Za-z0-9_-]{1,40}/)?[A-Za-z0-9_]+)(?:\s|$)")
# 0.8.0 (HDD0312A, 03.12.2026, .129 ZGEMMA H8.2H Plus pornit de pe stick): la pornirea de pe stick a ZGEMMA h8/h8se
# (Components/HdsPornireStick) initramfs-ul nucleului din memoria interna citeste singur STARTUP de pe stick si porneste
# <p2>/linuxrootfsN, iar /proc/cmdline ramane root=ubi0:rootfs, fara rootsubdir=. Subdosarul se vede atunci numai in
# /proc/self/mountinfo: campul root al randului lui / (de pilda /linuxrootfs1). Numai locurile de imagini (linuxrootfsN, cu
# dosarul modelului in fata la kexec), nu orice subdosar.
_SUBDOSAR_INFO_RX = re.compile(r"^(?:[A-Za-z0-9_-]{1,40}/)?linuxrootfs[0-9]{1,2}$")
CALE_MOUNTINFO = "/proc/self/mountinfo"
# Date de lucru ale imaginii USB pe intreaga partitie. /run intra gol in copia
# completa (HdsCopieImagine.GOALE); reinstalarea sterge si acest dosar.
DOSAR_DATE_IMAGINE = "/run/hds-date-imagine"
# dosarele imaginilor si ale datelor lor, in varful unei partitii cu pornire multipla
_DOSAR_IMAGINE_RX = re.compile(r"^(linuxrootfs[0-9]+|userdata[0-9]*)$")


def _blocuri():
	"""Tools.BlockDevices (0.8.0, MNT1: caile din sysfs si pe nucleele vechi), si cand fisierul ruleaza singur (python3
	<fisier>.py) sau e incarcat fara pachetul Tools: fisierul din Tools de langa"""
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
	"""Randul din `lista` (punctul de montare primul) care tine `cale`: cel mai lung punct potrivit; la puncte egale, montarea
	de mai tarziu, care o acopera pe cea dinainte, ca „rootfs /” urmat de „/dev/mmcblk0p10 /”. None daca nu e niciunul."""
	cale = (realpath or os.path.realpath)(cale)
	potrivit = None
	for rand in lista:
		punct = rand[0]
		if cale == punct or cale.startswith(punct.rstrip("/") + "/") or punct == "/":
			if potrivit is None or len(punct) >= len(potrivit[0]):
				potrivit = rand
	return potrivit


def montarePentru(cale, montari=None, realpath=None):
	"""(punct, fel, dispozitiv) al montarii care tine `cale`, sau None."""
	return _potrivire(cale, montari if montari is not None else _montari(), realpath)


def _optiuniMontari(cale_mounts="/proc/mounts"):
	"""[(punct, multimea optiunilor)] din /proc/mounts."""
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
	"""True cand montarea care tine `cale` are optiunea ro in /proc/mounts. Un FAT cu o eroare (errors=remount-ro) primeste de la
	nucleu numai steagul superblocului: /proc/mounts il arata, iar statvfs.f_flag poate sa nu-l arate."""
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
	"""Discul nu e memoria interna: sd* pe USB sau pe un port ATA, mmcblk numai card (device/type SD; memoria interna
	eMMC are MMC). Orice altceva (ubi, mtd, un nume necunoscut) ramane memorie interna."""
	if _DISC_SD_RX.match(disc):
		return "/usb" in real or _ATA_RX.search(real + "/") is not None
	if _DISC_MMC_RX.match(disc):
		return citeste("/sys/block/%s/device/type" % disc) == "SD"
	return False


_radacina = {}


def uitaRadacina():
	"""Pentru probe: discul radacinii nu se schimba cat merge receptorul, deci se afla o singura data."""
	_radacina.clear()


def dateRadacina(cmdline=None, st_dev=None, realpath=None, citeste=None, mountinfo=None):
	"""Numai rezerva de date, niciodata destinatie sigura de backup: intreaga
	partitie ext USB dovedita de st_dev, sysfs si mountinfo. Fara citiri de disc."""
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
	"""Bindul exact al dosarului dedicat, nu alta montare a aceleiasi partitii."""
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
	"""Pe worker: fara RAM, legaturi ori dosar strain; numai scrieri locale mici.
	Un dosar existent trebuie sa aiba marcajul nostru. Nimic nu se sterge."""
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
	"""Subdosarul partitiei pe care sta radacina, din textul lui /proc/self/mountinfo: campul root al ultimului rand cu
	punctul de montare / (o montare mai tarzie o acopera pe cea dinainte), fara / la inceput; "" cand radacina e toata
	partitia, cand campul nu are forma unui loc de imagine sau cand lipseste. `dev`: "major:minor" al radacinii; atunci se
	ia numai randul acelui dispozitiv."""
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
	"""{partitie, disc, subdosar, real} cand imaginea porneste de pe un disc extern, dintr-un subdosar al
	partitiei, altfel None. Numele vine din numerele radacinii (stat, /sys/dev/block), nu din /proc/mounts si nici din
	root= : acolo pot sta /dev/root sau UUID=... Numai /sys si /proc, deci merge pe firul enigma2; o singura data.
	Subdosarul vine din rootsubdir= (/proc/cmdline); fara el, din /proc/self/mountinfo (pornirea de pe stick a ZGEMMA,
	HDD0312A), iar atunci rezultatul are si "rezerva": True: discul de pornire ia /media/hdd numai cand nu-l ia alt disc
	(Components/Harddisk.addSystemDisk). `mountinfo`: textul lui /proc/self/mountinfo, pentru probe; in probe (cmdline sau
	st_dev dat) fara el nu se citeste fisierul adevarat."""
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


def _afla(cmdline, st_dev, statvfs, realpath, citeste, mountinfo=None, numai_date=False):
	citeste = citeste or _citesteSys
	realpath = realpath or os.path.realpath
	if st_dev is None:
		st_dev = os.stat("/").st_dev
	mare, mic = os.major(st_dev), os.minor(st_dev)
	if not mare:
		# overlay, ubifs, nfs: fara dispozitiv de bloc
		return None
	# 0.8.0 (MNT1): pe sysfs-ul vechi (Vu+ Duo2) legatura duce in /sys/block/sda/sda1; locul pe magistrala din .../device
	real = _blocuri().physicalBlockPath(realpath("/sys/dev/block/%d:%d" % (mare, mic)), realpath)
	parti = real.split("/")
	if "block" not in parti or parti.index("block") + 1 >= len(parti):
		return None
	disc, partitie = parti[parti.index("block") + 1], parti[-1]
	if not _discExtern(disc, real, citeste):
		return None
	cmd = _cmdline() if cmdline is None else cmdline
	gasit = _SUBDOSAR_RX.search(cmd or "")
	if gasit is None:
		if mountinfo is None:
			mountinfo = _citesteSys(CALE_MOUNTINFO)
		sub = subdosarRadacina(mountinfo, "%d:%d" % (mare, mic))
		if sub:
			# ZGEMMA de pe stick (HDD0312A): acelasi loc ca la rootsubdir=, dar discul tine /media/hdd numai ca rezerva
			return {"partitie": partitie, "disc": disc, "subdosar": sub, "real": real, "rezerva": True}
		if numai_date and _DISC_SD_RX.match(disc) and "/usb" in real:
			# Campul root trebuie sa fie exact /, pe dispozitivul real al lui /.
			# Un subdosar necunoscut, NFS, NAND sau RAM nu devine rezerva.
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
		# imaginea ocupa toata partitia: scrierea unei imagini sterge tot de pe ea, deci acolo nu e niciun loc care ramane
		return None
	# Identitatea discului protejeaza si montarea, si formatarea. Spatiul
	# disponibil se verifica separat, la pornirea unei inregistrari.
	return {"partitie": partitie, "disc": disc, "subdosar": gasit.group(1), "real": real}


def _inDosarImagine(cale, punct, radacina, realpath=None):
	"""Calea, vazuta prin a doua montare a partitiei, duce in dosarul imaginii de acum sau al altei imagini de pe disc. La
	kexec (subdosar <model>/linuxrootfsN) tot dosarul <model> tine locurile imaginilor."""
	cale = (realpath or os.path.realpath)(cale)
	primul = cale[len(punct.rstrip("/")):].lstrip("/").split("/")[0]
	al_imaginii = (radacina.get("subdosar") or "").split("/")[0]
	return bool(al_imaginii) and primul == al_imaginii or _DOSAR_IMAGINE_RX.match(primul) is not None


def _montariCuRadacina(text):
	"""Coordonatele montarii in partitie, inclusiv pentru bind si chroot."""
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
	"""Verificare numai pentru inregistrari, fara a largi contractul de backup.

	Un dispozitiv comun nu inseamna memorie interna. Cerem dovada sysfs a
	discului extern si subdosarul real din mountinfo. Calea este tradusa prin
	radacina montarii ei, astfel incat nici un bind nu ascunde alta imagine.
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
			# Imaginea ocupa intreaga partitie, fara loc persistent langa ea.
			return False, "imagine"
		relativ = realpath(cale)[len(tinta[0].rstrip("/")):].lstrip("/")
		pe_partitie = tinta[3].rstrip("/") + "/" + relativ
		dosare = pe_partitie.lstrip("/").split("/")
		if dosare[0] == rad[3].lstrip("/").split("/")[0] or any(_DOSAR_IMAGINE_RX.match(d) for d in dosare):
			return False, "imagine"
		# O alta imagine poate avea alt container. Privim numai metadatele
		# directoarelor de sistem, printr-o montare vizibila a partitiei intregi.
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
	"""(bun, motiv): motiv e sir gol cand locul e un disc adevarat, altfel unul din lipsa, ram, intern, imagine, mic,
	plin, numai_citire, scriere. `cale` e dosarul inregistrarilor (sau al timeshift-ului). Parametrii in plus sunt
	pentru probele de pe PC (`radacina`: rezultatul lui discRadacina; False: radacina in memoria interna; `optiuni`:
	rezultatul lui _optiuniMontari). Citirea atinge discul si se cheama pe firul de lucru; pentru culegere se
	foloseste cereVerificare."""
	if not cale:
		return False, "lipsa"
	montare = sys.modules.get("Components.HdsMontareDiscuri")
	if montare is not None and montare.schimbPeCale(cale):
		return False, "lipsa"
	statvfs = statvfs or getattr(os, "statvfs", None)
	if not cale or not os.path.isdir(cale):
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
			# prin montarea radacinii, sau prin a doua montare in dosarul unei imagini: scrierea unei imagini il sterge
			return False, "imagine"
		else:
			# Sloturile deja cunoscute pastreaza contractul vechi cand mountinfo
			# lipseste; cand exista, verificam si bindurile ori alte containere.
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
		# nucleul pune singur pe numai citire un FAT cu o eroare (errors=remount-ro), iar statvfs merge mai departe
		if int(getattr(s, "f_flag", 0) or 0) & ST_RDONLY or montataNumaiCitire(cale, optiuni, realpath):
			return False, "numai_citire"
		return False, "scriere"
	return True, ""


def cereVerificare(cale):
	"""Verificarea pentru apelanti care pot culege rezultatul ulterior.

	Nu schimba contractul sincron verificaDisc: o citire in curs nu inseamna
	ca locul ales anume de om trebuie inlocuit cu altul.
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


# ---------------------------------------------------------------- pauza (timeshift) refuzata de nucleu
#
# Nucleul nu da pauza unui serviciu fara pista video (timeshift; si la redarea unui fisier). La pornirea efectiva
# (startTimeshift) refuza locul ales lipsa (config.usage.timeshift_path), statfs nereusit sau sub 1 GB liberi. Python
# primeste None de la timeshift sau un cod nenul de la startTimeshift, deci cauza se cauta aici, in aceeasi ordine,
# ca omul sa afle ce sa faca, nu ca "canalul nu poate fi pus pe pauza".

# Oglinda pragului din eDVBServicePlay::startTimeshift (f_bavail * f_bsize sub 1024*1024*1024 -> fara pauza); se schimba
# numai impreuna cu el. statfs din nucleu si os.statvfs dau acelasi f_bsize (pe ext4 si FAT egal cu f_frsize).
MINIM_LIBER_TIMESHIFT = 1024 * 1024 * 1024
TS_FARA_VIDEO = "fara_video"
TS_LOC = "loc"
TS_SPATIU = "spatiu"


def liberOcteti(cale, statvfs=None):
	"""Octetii liberi pe locul `cale` pentru un program obisnuit (f_bavail * f_bsize, ca nucleul), sau None."""
	statvfs = statvfs or getattr(os, "statvfs", None)
	try:
		s = statvfs(cale)
		return int(s.f_bavail) * int(s.f_bsize)
	except (OSError, IOError, AttributeError, TypeError, ValueError):
		return None


def cauzaFaraTimeshift(cale, are_video, montari=None, dev_radacina=None, statvfs=None, realpath=None):
	"""De ce nu a dat serviciul pauza: (TS_FARA_VIDEO, None) fara pista video; (TS_LOC, motiv) cand locul nu e un disc
	adevarat (verificaDisc; si calea care lipseste, ca la statfs-ul nereusit al nucleului); (TS_SPATIU, octeti liberi)
	sub MINIM_LIBER_TIMESHIFT; ("", None) cand nu se vede nicio cauza (redarea unui fisier, alta stare a nucleului)."""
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
	"""True cand locul `cale` e pe un stick sau un cititor de carduri (/sys/block/<disc>/removable = 1, ca in
	Components/HdsDiscuri.py), False pe un hard disk sau cand nu se stie."""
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
	"""Pauza nu porneste: sub 1 GB liberi pe locul ei. stick: True pe un stick, False pe un disc, None: se afla din cale."""
	if stick is None:
		stick = esteStick(cale)
	mb = max(0, int(liber) // (1024 * 1024))
	if stick:
		text = _("Nu e destul loc pentru pauză pe stick: trebuie cel puțin 1 GB liber, acum sunt %d MB.") % mb
	else:
		text = _("Nu e destul loc pentru pauză pe disc: trebuie cel puțin 1 GB liber, acum sunt %d MB.") % mb
	return (text + "\n\n" + _("Fă loc ștergând înregistrările de care nu mai ai nevoie, din lista 'Filme și înregistrări'.")
		+ "\n\n" + _("Detaliu tehnic: %s") % (_("locul pauzei este %s") % cale))
