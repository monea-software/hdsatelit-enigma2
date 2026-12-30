# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Is there room for the new system? Asked BEFORE the image that runs is erased.

VAL2712A (28.12.2026; Eduard: nobody may be left without both images). The menus of 0.8.2 install over the image that
runs. On a partition shared by several images (linuxrootfsN) the writing program erases that one first and only then
unpacks the new one: with the partition almost full it stops in the middle and nothing starts any more. 0.8.3 asks for
the room in the writing program itself; this is the same question for 0.8.2, with the program left as it is.

    room  = what is free on the partition + what the image that runs takes there (it is erased);
            the whole partition when the system does not sit in linuxrootfsN (then the whole partition is erased)
    need  = the unpacked archive, in blocks of 4 KiB, + REZERVA_KIB for the settings that come back; and its entries

The size of the unpacked archive comes from the signed list ("desfacut_kib", "desfacut_intrari") when it has it;
otherwise the archive is read once to its end, which takes a minute or two, only when the room is not surely enough.
Nothing is written here. When something cannot be read, the answer is "necunoscut" and the installation goes on as
before: this module only stops what surely does not fit, or an archive that is damaged.

Used by Components/HdsImagineOnline.py and Screens/HdsSoftwareUpdate.py (its web page has the same methods)."""

import bz2
import os
import re
import stat
import tarfile
import time

REZERVA_KIB = 32 * 1024
ORI_ARHIVA = 5  # our systems unpack to 2.6 times the archive; five times is surely enough, nothing is read then
INTRARI_REZERVA = 200
NUME_ROOTFS = "rootfs.tar.bz2"
BLOC = 256 * 1024

BUN, LOC, INTRARI, STRICATA, OPRIT, NECUNOSCUT = "bun", "loc", "intrari", "stricata", "oprit", "necunoscut"


def N_(text):
	return text


# texts that the catalogs of 0.8.2 already have, in every language of the menus
T_LOC = N_("Pe disc nu e destul loc: trebuie %s, sunt liberi %s.")
T_STERGE = N_("Locurile de pornire împart același spațiu. În meniul Repornește în altă imagine vezi cât ocupă fiecare și poți șterge un loc nefolosit.")
T_STRICATA = N_("Arhiva primită e stricată.")
T_NIMIC = N_("Nu s-a instalat nimic.")


def _t(text):
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


class Oprit(Exception):
	"""The person stopped it (EXIT, red, web)."""


class Stricata(Exception):
	"""The archive cannot be read to its end."""


class _Citire(object):
	"""The packed file, with the progress and the stop asked at every piece."""

	def __init__(self, f, total, oprit, progres):
		self.f, self.total, self.oprit, self.progres = f, total, oprit, progres
		self.n, self.spus = 0, 0.0

	def read(self, n=-1):
		if self.oprit and self.oprit():
			raise Oprit()
		date = self.f.read(n)
		self.n += len(date)
		acum = time.monotonic()
		if self.progres and (acum - self.spus >= 0.5 or not date):
			self.spus = acum
			self.progres(self.n, self.total)
		return date


def nevoie(cale, oprit=None, progres=None):
	"""(KiB, entries) of the unpacked system, read from the archive to its end. Oprit, Stricata, or OSError of the stick."""
	kib = intrari = 0
	with open(cale, "rb") as brut:
		sursa = _Citire(brut, os.fstat(brut.fileno()).st_size, oprit, progres)
		try:
			with bz2.BZ2File(sursa) as desfacut:
				with tarfile.open(fileobj=desfacut, mode="r|", bufsize=BLOC) as arhiva:
					while True:
						m = arhiva.next()
						if m is None:
							break
						arhiva.members = []  # 18,000 of them are not kept in the memory of the receiver
						intrari += 1
						if m.isdir():
							kib += 4
						elif m.issym():
							kib += 4 if len(m.linkname) >= 60 else 0
						elif m.isreg():
							kib += (m.size + 4095) // 4096 * 4
				while desfacut.read(BLOC):  # the checksums of the packer are at the end
					pass
		except (EOFError, tarfile.TarError, ValueError) as e:
			raise Stricata("%s: %s" % (type(e).__name__, e))
		except OSError as e:
			if e.errno is None:  # "Invalid data stream" of bz2, not an error of the stick
				raise Stricata(str(e))
			raise
	if not intrari:
		raise Stricata("empty")
	return kib + intrari * 48 // 1024, intrari


def _montari(rad):
	"""The folders under which something else is mounted: a partition of images can be mounted a second time under /media."""
	rez = set()
	with open(os.path.join(rad, "proc/self/mounts")) as f:
		for rand in f:
			parti = rand.split(" ")
			if len(parti) > 1:
				rez.add(re.sub(r"\\([0-7]{3})", lambda m: chr(int(m.group(1), 8)), parti[1]).rstrip("/") or "/")
	return rez


def ocupat(rad="/", oprit=None, montari=None):
	"""(KiB, entries) that the erasing of the system that runs gives back. The other mounts are not followed."""
	if montari is None:
		montari = _montari(rad)
	kib = intrari = 0
	dev = os.lstat(rad).st_dev
	dosare = [rad]
	while dosare:
		if oprit and oprit():
			raise Oprit()
		dosar = dosare.pop()
		try:
			nume = os.listdir(dosar)
		except OSError:
			continue
		for n in nume:
			cale = os.path.join(dosar, n)
			try:
				st = os.lstat(cale)
			except OSError:
				continue
			if st.st_dev != dev:
				continue
			if stat.S_ISDIR(st.st_mode):
				if cale in montari:
					continue
				dosare.append(cale)
				kib += st.st_blocks // 2
				intrari += 1
			else:
				# a file with a second name elsewhere is not freed: only its share is counted
				kib += st.st_blocks // 2 // max(1, st.st_nlink)
				intrari += 0 if st.st_nlink > 1 else 1
	return kib, intrari


def tinta(argumente):
	"""(partition, place) out of the arguments of the writing program: ("mmcblk0p16", 2); place 0 = the whole partition. On the HiSilicon
	models the arguments are "-r -k -m2": the program takes the partition that runs, then the name is "". None = no system is written."""
	if isinstance(argumente, str):
		argumente = argumente.split()
	disp, loc = None, 0
	for a in argumente or ():
		if a.startswith("-r"):
			disp = a[2:]
		elif re.match(r"-[cm][0-9]+\Z", a):
			loc = max(loc, int(a[2:]))
	return disp, loc


def loc_liber(loc, rad="/", oprit=None):
	"""(KiB, entries or None) for the new system on the partition of the one that runs."""
	fs = os.statvfs(rad)
	liber = fs.f_bfree * fs.f_frsize // 1024
	if not loc:
		return fs.f_blocks * fs.f_frsize // 1024, fs.f_files or None
	kib, intrari = ocupat(rad, oprit)
	return liber + kib, (fs.f_ffree + intrari) if fs.f_files else None


def sigur(argumente, dosar, rad="/"):
	"""True when there is nothing to measure: NAND, no system archive, a partition that cannot be read, or so much free room that even
	without the image that runs it is enough. One statvfs: it may be asked on the thread of the interface."""
	try:
		partitie, loc = tinta(argumente)
		cale = os.path.join(dosar, NUME_ROOTFS)
		if partitie is None or partitie.startswith("mtd") or not os.path.isfile(cale):
			return True
		fs = os.statvfs(rad)
		return (fs.f_bfree if loc else fs.f_blocks) * fs.f_frsize // 1024 > os.path.getsize(cale) // 1024 * ORI_ARHIVA + REZERVA_KIB
	except Exception:
		return True


def verifica(argumente, dosar, stiut=None, oprit=None, progres=None, rad="/", jurnal=None):
	"""{"fel": BUN | LOC | INTRARI | STRICATA | OPRIT | NECUNOSCUT, "trebuie_mb", "liber_mb", "partitie", "loc"}.

	`argumente` = the ones given to the writing program, `dosar` = the folder with rootfs.tar.bz2, `stiut` = the picture of the
	signed list, when its sum was verified. NAND and packages without that archive are not measured (BUN)."""
	spune = jurnal or (lambda text: None)
	partitie, loc = tinta(argumente)
	rez = {"fel": BUN, "trebuie_mb": 0, "liber_mb": 0, "partitie": partitie, "loc": loc}
	cale = os.path.join(dosar, NUME_ROOTFS)
	if partitie is None or partitie.startswith("mtd") or not os.path.isfile(cale):
		return rez
	if sigur(argumente, dosar, rad):
		spune("locul pentru imaginea noua: sigur destul")
		return rez
	try:
		arhiva_kib = os.path.getsize(cale) // 1024
		liber, intrari_libere = loc_liber(loc, rad, oprit)
		rez["liber_mb"] = liber // 1024
		if liber > arhiva_kib * ORI_ARHIVA + REZERVA_KIB:
			spune("locul pentru imaginea noua: %d MB, sigur destul" % (liber // 1024))
			return rez
		kib = (stiut or {}).get("desfacut_kib")
		intrari = (stiut or {}).get("desfacut_intrari")
		if type(kib) is not int or type(intrari) is not int or kib < arhiva_kib or intrari <= 0:
			kib, intrari = nevoie(cale, oprit, progres)
	except Oprit:
		rez["fel"] = OPRIT
		return rez
	except Stricata as e:
		spune("arhiva imaginii noi e stricata: %s" % e)
		rez["fel"] = STRICATA
		return rez
	except Exception as e:
		spune("locul pentru imaginea noua nu s-a putut masura: %s: %s" % (type(e).__name__, e))
		rez["fel"] = NECUNOSCUT
		return rez
	rez["trebuie_mb"] = (kib + REZERVA_KIB + 1023) // 1024
	if kib + REZERVA_KIB > liber:
		rez["fel"] = LOC
	elif intrari_libere is not None and intrari + INTRARI_REZERVA > intrari_libere:
		rez["fel"] = INTRARI
	spune("locul pentru imaginea noua pe %s, locul %d: trebuie %d MB si %d fisiere, sunt %d MB si %s: %s" % (
		partitie, loc, rez["trebuie_mb"], intrari, rez["liber_mb"], intrari_libere, rez["fel"]))
	return rez


def text(rez):
	"""What the person reads when the installation stops here; "" when it goes on. OPRIT has the text of the caller."""
	fel = rez.get("fel")
	if fel == STRICATA:
		return "%s %s" % (_t(T_STRICATA), _t(T_NIMIC))
	if fel not in (LOC, INTRARI):
		return ""
	parti = [_t(T_NIMIC)]
	if fel == LOC:
		parti.insert(0, _t(T_LOC) % ("%d MB" % rez["trebuie_mb"], "%d MB" % rez["liber_mb"]))
	if rez.get("loc"):
		parti.append(_t(T_STERGE))
	return " ".join(parti)
