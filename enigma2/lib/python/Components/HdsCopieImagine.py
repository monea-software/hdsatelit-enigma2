# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsCopieImagine.py: COMPLETE copy of the running image (kernel and entire system, with settings, channels,
# and plugins), made by the receiver on a USB stick or disk, in a file that is restored via stick image installation
# (Menu > Settings > Software & Firmware > New image from stick, Screens/HdsSoftwareUpdate.py). Requested by
# JAKITAKI (Satedu p=68457, 08.11.2026, and our forum 768 #1572, 10.11.2026): "Full Backup" without a separate
# plugin. Screen: Screens/HdsCopieImagine.py; web pair: HdsWebControl/copie_imagine_web.py (/image-backup).
#
# FORMAT = of our site images for the same model (hdsatelit-image.bb, hds_marcaj_model_zip): a zip <name>_mmc.zip
# with e2/update/imageversion (one line), e2/update/kernel.bin, e2/update/rootfs.tar.bz2 and
# e2/update/hdsatelit-model (marker). Marker = rules file of the running image (/etc/hdsatelit-model, written at
# build time from the same lines as the site marker) plus imageversion=, kernel_sha256= and rootfs_sha256=. Installation
# verifies it like the one on the site: HdsPazaModel.verificaPachet (marker vs. receiver fingerprint),
# then SHA-256 sums of the files. The zip sits in the ROOT of the stick, where installation looks for it.
#
# How it's done (known mechanism of complete copies eMMC, written from scratch here):
#   1. kernel: read from the booted slot partition (kernel= from /proc/cmdline, otherwise kernel_part= from rules), only as much as
#      the uImage header specifies (64 bytes + size from header), like the kernel.bin file on the site. Without a uImage header, nothing
#      is guessed: the backup is not performed.
#   2. system: root mounted again (mount --bind /) in a folder in /tmp, so only the root filesystem, with sub-mount folders
#      (/dev with static nodes, /media, /tmp empty), excluding /proc, /sys, sticks, or disks. The tar archive (GNU format,
#      "./..." names, like on the site) is bz2 compressed and written DIRECTLY to the zip on the stick, with the SHA-256
#      sum calculated on the fly: nothing in /tmp (RAM), nothing on internal memory (REGULI-FLASH-RECEPTOR, rule 1). The
#      active swap file is excluded. A file disappearing between listing and reading is skipped; one that shrinks
#      during reading is padded with zeros (archive remains valid).
#   3. verification, like installation, FROM STICK: file is written to disk (fsync), its pages are cleared from memory,
#      then the zip is read again: structure (kernel.bin and rootfs.tar.bz2 in e2/update), marker keys, SHA-256 sums re-read
#      and, finally, marker vs. receiver (same installation function, with receiver fingerprint). Only then does the working
#      name <name>.zip.partial (which installation does not see) become <name>.zip. Stopping and errors in 1-2 steps
#      delete the working file. What verification finds it DOES NOT delete: the file remains on the stick, and the message
#      says what is wrong and the file name. Intact (good sums, only receiver doesn't match) remains under its name; corrupted
#      (structure, marker, or sums) remains under the working name, which installation does not see. Started from a multiboot
#      location with the kernel in a partition other than the base one (Vu+ Duo 4K Lite, locations 2-8: kernel=/dev/mmcblk0p5..p11),
#      the image has a different kernel location than the marker (its rules, base location); matching with the
#      receiver is then that of the boot guard (HdsPazaModel.comparaPornire: only location partitions can differ).
#      Until 0.7.6, verification required strict matching of installed packages, failed on the kernel location, and
#      deleted the just-made copy. Package installation remains strict. The copy only
# READS from the receiver; it writes nothing to internal memory. It does not start ofgwrite.
#
# Models: eMMC HiSilicon (format above) and, from 0.7.5, Vu+ 4K (family=broadcom; JAKITAKI, Satedu, 14.11.2026). On Vu+,
# the format is that of the Vu+ stick, like OE-Alliance (Screens/ImageBackup.py) and our site zips: <name>_usb.zip
# with vuplus/<model>/imageversion, kernel_auto.bin (zImage, trimmed to header size), rootfs.tar.bz2, reboot.update and
# the marker. Without initrd_auto.bin, splash_auto.bin and WITHOUT mkpart.update (it would rebuild partitions): the copy
# restores only the kernel and system. It is restored like the Vu+ image from the site: zip unzipped on the stick,
# then receiver booted with the stick (Vu+ loader; menu installation looks for kernel.bin and doesn't
# see it). Other Broadcoms on eMMC (family=broadcom, not Vu+) have the format of their site archive: same zip as on
# HiSilicon (imageversion, kernel.bin, rootfs.tar.bz2, marker), but in the model folder from the image recipe (IMAGEDIR
# from hdsatelit-image.bb, like OE-Alliance archives for these devices): AX HD51 hd51/, GigaBlue UHD Quad 4K Pro
# gigablue/quad4kpro/, Dreambox DM900 and DM920 dm900/ and dm920/ (DOSARE_MODEL). Menu installation (New image from
# stick) looks for kernel.bin and rootfs.tar.bz2 in any folder of the zip, so it sees it and restores it like the site
# archive. Without manufacturer boot files (boot, gpt, bolt, rescue, splash on GigaBlue): the copy restores only the
# kernel and system. Until 0.7.6, any Broadcom received the Vu+ format (vuplus/<machine>, kernel_auto.bin), which neither
# menu installation nor these receivers' loaders read. A Broadcom without a known format in DOSARE_MODEL has no
# copy (NU_FORMA), with the text of models without copy: an archive without the right folder could not be restored. NAND
# Vu+ Solo SE, Solo2, Duo2 and Zero: HdsCopieNand makes root_cfe_auto.bin UBI and kernel_cfe_auto.bin gzip/ELF,
# only when mounting and current geometry match the board profile. NeoBoot (/.multinfo) remains separate. Vu+ 4K
# with kexec multiboot (OE-Alliance kexec-multiboot; from 0.8.0, marci70, LinuxSat 164248 #973647, Ultimo 4K location 2): any
# location boots via the kexec kernel in the kernel partition (mmcblk0p1 on Solo/Uno/Ultimo 4K), so /proc/cmdline
# always has kexec=1, and the booted image's kernel is the FILE kernel= from STARTUP_N, counted from the root of the partition
# in root=: /linuxrootfsN/zImage (memory), <model>/linuxrootfsN/zImage (USB), /zImage (Recovery, location 0,
# rootsubdir=linuxrootfs0 = flash root). With rootsubdir=linuxrootfsN, the booted system is the location's folder itself,
# so the kernel is /zImage in the running system (same path copied by the OE-Alliance copy tool: cp /zImage). The copy takes
# the whole file (nucleuLocKexec, citesteNucleuFisier), not the kernel partition, which belongs to the kexec kernel. From
# Recovery, the folders of other locations (linuxrootfsN from flash root) do not enter the archive. The format remains
# that of the Vu+ stick; textGata and textPunere say that, when put with the stick, the copy replaces multiboot (it also
# writes the kernel partition,
# where the kexec kernel resides). Refusal (NU_KEXEC) remains only when the kernel file is not found or
# lacks zImage/uImage header. NO: image booted from a disk or stick folder by a multiboot program of the image in memory (MOH
# Boot: / on disk, image in memory on /oldroot, moh_image= in /proc/cmdline). The running kernel is that of the image in
# memory, and the image archive lacks its kernel (no /boot), so a complete copy would have another image's kernel.
# Refusal comes before copying, with its text (NU_DOSAR). /oldroot enters empty anyway (EMPTY), like /run.
# Kernel: kernel= from /proc/cmdline when it exists (booted slot, and from stick: /dev/sdaK on SF8008), otherwise
# kernel_part from rules. When kernel= names something other than a partition, the copy is not made: until 14.11.2026 it fell
# on kernel_part, i.e., on the kernel of ANOTHER image when booting from a location on the stick (typhoones12, SF8008).
# Without kernel=, kernel_part is taken only when booting from the base location of the rules (root= missing or rootfs_part, without
# any subfolder other than linuxrootfs1); from another location without kernel= in the command line (Components/HdsPornireMultipla
# also receives emmcflash0.kernelN locations) kernel_part would be the base location's kernel, of another image, so the
# copy is not made. Without
# the rules file (PC emulator, another image) the copy is not made: a zip without a marker could not be installed.
#
# The file imports nothing from enigma2 upon loading; `radacina` (rules files, cmdline, mounts) and
# `radacina_arhivei` (what is archived) are provided from PC tests (tests/test_copie_imagine_074.py).

import bz2
import hashlib
import gzip
import io
import os
import re
import shutil
import stat
import struct
import subprocess
import tarfile
import threading
import time
import zipfile
import zlib

from Components import HdsPazaModel as P


def _(text):
	try:
		import builtins
		return builtins._(text)
	except (AttributeError, ImportError, NameError):
		return text


SUBCALE = "e2/update"
NUME_KERNEL = "kernel.bin"
NUME_ROOTFS = "rootfs.tar.bz2"
NUME_VERSIUNE = "imageversion"
NUME_MARCAJ = P.NUME_MARCAJ
SUFIX_ZIP = "_mmc.zip"
SUFIX_LUCRU = ".partial"
PREFIX = "hdsatelit-"
CUVANT_COPIE = "-copie-"
DOSAR_LEGARE = "/tmp/hds-copie-imagine-radacina"
MAGIC_UIMAGE = b"\x27\x05\x19\x56"
ANTET_UIMAGE = 64
# zImage ARM (Vu+ 4K kernel): 0x016F2818 signature at 0x24, start and end (little-endian) at 0x28 and 0x2C
MAGIC_ZIMAGE = b"\x18\x28\x6f\x01"
ANTET_NUCLEU = 64
NUCLEU_MAXIM = 64 * 1024 * 1024
BLOC = 1024 * 1024
NIVEL_BZ2 = 9
# files without which the image does not boot (REGULI-FLASH-RECEPTOR, rule 7)
OBLIGATORII = ("./sbin/init", "./sbin/ldconfig", "./usr/bin/enigma2")
# folders included empty, as in the site image: on our image /run is on root (not in RAM), and on the test receiver (11.11.2026)
# it had 408 running entries (pids, udev base, avahi); restored, they would break service startup /oldroot:
# under a multiboot program is the image in memory (with its settings); never included in the backup
GOALE = ("./run", "./oldroot")
# requests to restore settings backup (Components/HdsCopieSetari: cerere, inceputa.json) are not included: restored with the
# full backup, the first boot would overwrite it with a copy of the settings
FARA = ("./home/root/hds-restaurare/cerere", "./home/root/hds-restaurare/inceputa.json")
# full backup signature in the tag: stick installation (Screens/HdsSoftwareUpdate.esteCopieCompleta) restores it
# exactly as it was made, without the current settings backup. In the tag, not in the filename: the name can be changed
# by the user, and the tag is the very file that the installation reads and verifies (reguliValide ignores extra keys).
CHEIE_COPIE = "copie_completa"
GHID_EGAMIBOOT = "EgamiBoot.txt"
# requested location: kernel + 60 % of root bytes (on site bz2 gives 41 %) + reserve; during writing, under REZERVA_MINIMA
# free the copy stops (stick is not filled to the end)
RAPORT_LOC = 0.6
REZERVA_LOC = 64 * 1024 * 1024
REZERVA_MINIMA = 16 * 1024 * 1024
LIMITA_FARA_ZIP64 = 1536 * 1024 * 1024
_USB_RX = re.compile(r"^/dev/sd[a-z]+[0-9]*$")
# root= from /proc/cmdline naming an internal memory partition (boot from folder: _pornireDinDosar)
_MEMORIE_RX = re.compile(r"^/dev/mmcblk[0-9]+p[0-9]+$")
_NUME_RX = re.compile(r"[^A-Za-z0-9_.+-]")
_KERNEL_RX = re.compile(r"^mmcblk[0-9]+p[0-9]+$")
# kernel= from /proc/cmdline: a memory partition or from a stick (SF8008 USB slots: /dev/sdaK)
_KERNEL_CMDLINE_RX = re.compile(r"^/dev/(mmcblk[0-9]+p[0-9]+|sd[a-z]+[0-9]+)$")

# Backup FORMATS (same table for writing and verification): zip folder, kernel name, suffix, extra files
FORMA_EMMC = {"fel": "emmc", "subcale": "e2/update", "kernel": "kernel.bin", "sufix": "_mmc.zip", "in_plus": ()}
# reboot.update: like all Vu+ 4K zips on the site (machine from OE-Alliance layer); without it, the loader asks for confirmation
FORMA_VUPLUS = {"fel": "vuplus", "subcale": "vuplus/%s", "kernel": "kernel_auto.bin", "sufix": "_usb.zip",
	"in_plus": (("reboot.update", "This file forces a reboot after the update.\n"),)}
# Map machinebuild to the image recipe's IMAGEDIR. Only back up the running system and kernel.
DOSARE_MODEL = {"ax51": "hd51", "gbquad4kpro": "gigablue/quad4kpro", "dm900": "dm900", "dm920": "dm920",
	"novaler4k": "multibox", "novaler4kpro": "multiboxpro", "novaler4kse": "multiboxse",
	"pulse4k": "pulse4k", "pulse4kmini": "pulse4kmini", "gi11000": "et1x000",
	# Zgemma eMMC layouts from airdigital-oem.inc. Several H9 builds share a recovery directory.
	"zgemmah7": "zgemma/h7", "zgemmah17combo": "zgemma/h17", "zgemmah17twin": "zgemma/h17twin",
	"zgemmah92hse": "h9se", "zgemmah9sse": "h9se",
	"zgemmah9combo": "h9combo", "zgemmah9twin": "h9combo",
	"zgemmah9twinse": "h9combose", "zgemmah9combose": "h9combose",
	"zgemmah11s": "h11", "zgemmah112h": "h11",
	# Zgemma H17 TWIN (MDC1912B, 19.12.2026): the same h17 machine as the COMBO, site archive folder zgemma/h17twin
	"zgemmah17twin": "zgemma/h17twin",
	# GigaBlue UHD X3 4K (RZC0612A, 06.12.2026; published on site 05.12): hdsatelit-0.8.0-gbx34k-*.zip archive has
	# gigablue/x34k/{kernel.bin (zImage), rootfs.tar.bz2, imageversion, hdsatelit-model} plus manufacturer boot files
	# (boot, gpt, rescue, splash), which are not included in the backup, like Quad 4K Pro; IMAGEDIR:gbx34k from recipe
	"gbx34k": "gigablue/x34k",
	# Axas E4HD Ultra 4K (MDA1912B, 19.12.2026): IMAGEDIR:e4hdultra = "e4hd" (ceryon-oem.inc), kernel.bin and rootfs.tar.bz2
	# like AX HD51
	"e4hdultra": "e4hd",
	# WWIO BRE2ZE 4K (BRZ2012A, 20.12.2026): IMAGEDIR bre2ze4k (hdsatelit-image.bb, gfutures-oem.inc), like AX HD51
	"bre2ze4k": "bre2ze4k"}

# One contract is separate from generic eMMC. Recovery receives rootfs-one.tar.bz2.
FORMA_DREAMONE = {"fel": "dreamone", "subcale": "dreamone", "kernel": "kernel.bin",
	"rootfs": "rootfs-one.tar.bz2", "sufix": "_mmc.zip",
	"in_plus": (("dreamone_READ.ME", _("Pentru recuperarea Dreambox One, alege rootfs-one.tar.bz2 din această arhivă în pagina recuperării.\n")),)}
NU_DREAM = "dreamone-sursa-invalida"
NU_DREAM_ASTEAPTA = "dreamone-verificare"
_DREAM_CMD = ("logo=osd0,loaded,0x7f800000 vout=1080p60hz,enable hdmimode=1080p60hz "
	"fb_width=1280 fb_height=720  console=ttyS0,1000000 root=/dev/mmcblk0p7 rootwait rootfstype=ext4 no_console_suspend")
_DREAM_CAI = ("etc/hdsatelit-model", "boot/Image.gz-4.9", "boot/dreamone.dtb",
	"var/lib/opkg/info/kernel-image.postinst", "usr/sbin/flash-kernel", "usr/bin/enigma2", "usr/bin/enigma2.sh",
	"sbin/init", "sbin/ldconfig", "lib/modules/4.9/extra/core/meson64.ko",
	"lib/modules/4.9/extra/stb/stb-core.ko", "lib/modules/4.9/extra/fp/fp-dev.ko")
_dream_lacat = threading.Lock()
_dream_stare = {"cheie": None, "gata": False, "bun": False, "activ": False}

# One contract is separate from generic eMMC. Recovery receives rootfs-one.tar.bz2.
FORMA_DREAMONE = {"fel": "dreamone", "subcale": "dreamone", "kernel": "kernel.bin",
	"rootfs": "rootfs-one.tar.bz2", "sufix": "_mmc.zip",
	"in_plus": (("dreamone_READ.ME", _("Pentru recuperarea Dreambox One, alege rootfs-one.tar.bz2 din această arhivă în pagina recuperării.\n")),)}
NU_DREAM = "dreamone-sursa-invalida"
NU_DREAM_ASTEAPTA = "dreamone-verificare"
_DREAM_CMD = ("logo=osd0,loaded,0x7f800000 vout=1080p60hz,enable hdmimode=1080p60hz "
	"fb_width=1280 fb_height=720  console=ttyS0,1000000 root=/dev/mmcblk0p7 rootwait rootfstype=ext4 no_console_suspend")
_DREAM_CAI = ("etc/hdsatelit-model", "boot/Image.gz-4.9", "boot/dreamone.dtb",
	"var/lib/opkg/info/kernel-image.postinst", "usr/sbin/flash-kernel", "usr/bin/enigma2", "usr/bin/enigma2.sh",
	"sbin/init", "sbin/ldconfig", "lib/modules/4.9/extra/core/meson64.ko",
	"lib/modules/4.9/extra/stb/stb-core.ko", "lib/modules/4.9/extra/fp/fp-dev.ko")
_dream_lacat = threading.Lock()
_dream_stare = {"cheie": None, "gata": False, "bun": False, "activ": False}

PAS_NUCLEU, PAS_SISTEM, PAS_VERIFICARE = 1, 2, 3
PASI = 3

# why the backup cannot be performed on this receiver (suport())
NU_REGULI = "fara-reguli"
NU_VUPLUS = "vuplus"  # up to 0.7.4; from 0.7.5 Vu+ 4K has the copy (FORMA_VUPLUS), remains only for old text
NU_NAND = "nand"
NU_LOC = "loc-fara-partitie"
NU_DOSAR = "pornire-din-dosar"
NU_FORMA = "fara-forma"  # Broadcom without known archive format (DOSARE_MODEL)
NU_FORMA_MESON = "forma-meson64"
NU_KEXEC = "kexec-fara-nucleu"  # Vu+ 4K kexec: slot kernel file not found (nucleuLocKexec)

# kexec slot folders in flash root (Recovery): belong to other images, not included in Recovery backup
_LOC_KEXEC_RX = re.compile(r"^linuxrootfs[0-9]+$")

# what step 3 verification found (EroareCopie.fisier): corrupted file remains under working name, intact one under its name
FISIER_STRICAT = "stricat"
FISIER_INTREG = "intreg"


class Oprita(Exception):
	"""User stopped the backup."""


class EroareCopie(Exception):
	"""An error with text for the user (without the 'Copy failed:' beginning in front). `fisier` only for what the
	check from step 3 finds: FISIER_STRICAT or FISIER_INTREG (file remains on stick); None otherwise."""

	def __init__(self, text="", fisier=None):
		Exception.__init__(self, text)
		self.fisier = fisier


# ------------------------------------------------------------------------------------------- receiver

def _cale(radacina, rel):
	return os.path.join(radacina or "/", rel.lstrip("/"))


def _citesteText(cale, maxim=65536):
	try:
		with open(cale, "rb") as f:
			return f.read(maxim).decode("utf-8", "replace")
	except OSError:
		return None


def textReguli(radacina=None):
	"""Rules file of the running image, as text (None when missing)."""
	return _citesteText(_cale(radacina, P.FISIER_REGULI), P.MARIME_MAXIMA_TEXT)


def _reguliCopie(radacina=None):
	# Old bases do not know meson64 in generic guard. Installation remains untouched.
	r = P.cheiValori(textReguli(radacina) or "")
	if r.get("familie") == "meson64":
		if r.get("format") == "1" and r.get("distro") == "hdsatelit" and all(r.get(k) for k in P.CHEI_REGULI):
			return r
		return {}
	return P.citesteReguli(radacina)


def _modelDream(r):
	return (r.get("familie") == "meson64" and r.get("format") == "1" and r.get("distro") == "hdsatelit"
		and all(r.get(k) == "dreamone" for k in ("machine", "machinebuild", "model_id", "boxtype")))


def _citesteDream(cale, maxim):
	with open(cale, "rb") as f:
		a = os.fstat(f.fileno())
		b = f.read(maxim + 1)
		z = os.fstat(f.fileno())
		if len(b) > maxim or len(b) != a.st_size or (a.st_size, a.st_mtime_ns, a.st_ino) != (z.st_size, z.st_mtime_ns, z.st_ino):
			raise ValueError("sursa schimbata")
		return b


def _componenteDream(nucleu, dtb):
	# Image.gz remains identical. Decompression verifies CRC and ARM64 header.
	with gzip.GzipFile(fileobj=io.BytesIO(nucleu)) as f:
		antet = f.read(64)
		if len(antet) != 64 or antet[56:60] != b"ARMd":
			raise ValueError("nucleu ARM64 invalid")
		n = len(antet)
		while True:
			b = f.read(BLOC)
			if not b:
				break
			n += len(b)
			if n > 256 * BLOC:
				raise ValueError("nucleu prea mare")
	if len(dtb) < 40:
		raise ValueError("DTB trunchiat")
	magic, total, so, sto, reserve, version, compatible, _cpu, ss, size = struct.unpack_from(">10I", dtb)
	if (magic != 0xd00dfeed or total != len(dtb) or version != 17 or compatible > 17
		or reserve < 40 or so + size > total or sto + ss > total):
		raise ValueError("DTB invalid")
	# One/Two have the same generic model in DTB. Exact identity comes from root rules.
	if b"g12b_w400_a\0" not in dtb or b"amlogic, g12b\0" not in dtb:
		raise ValueError("DTB nepotrivit")


def _impacheteazaDream(nucleu, dtb):
	_componenteDream(nucleu, dtb)
	h = hashlib.sha1()
	for parte in (nucleu, b"", dtb):
		h.update(parte)
		h.update(struct.pack("<I", len(parte)))
	antet = (b"ANDROID!" + struct.pack("<10I", len(nucleu), 0x1080000, 0, 0x1000000, len(dtb),
		0x1000000, 0x100, 2048, 0, 0) + b"one".ljust(16, b"\0") + _DREAM_CMD.encode("ascii").ljust(512, b"\0")
		+ h.digest().ljust(32, b"\0") + bytes(1024))
	def pagina(b):
		return b + bytes((-len(b)) % 2048)
	return pagina(antet) + pagina(nucleu) + pagina(dtb)


def _desfaceDream(date):
	if len(date) < 2048 or date[:8] != b"ANDROID!":
		raise ValueError("antet bootimg invalid")
	ks, ka, rs, ra, ds, da, ta, page, v, unused = struct.unpack_from("<10I", date, 8)
	if (not 0 < ks <= NUCLEU_MAXIM or not 0 < ds <= 4 * BLOC or rs != 0 or page != 2048
		or (ka, ra, da, ta, v, unused) != (0x1080000, 0x1000000, 0x1000000, 0x100, 0, 0)
		or date[48:64] != b"one".ljust(16, b"\0")):
		raise ValueError("bootimg nepotrivit pentru One")
	doff = page + ((ks + page - 1) // page) * page
	nucleu, dtb = date[page:page + ks], date[doff:doff + ds]
	if _impacheteazaDream(nucleu, dtb) != date:
		raise ValueError("bootimg trunchiat sau schimbat")
	return nucleu, dtb


def _planDream(radacina):
	r = _reguliCopie(radacina)
	if not r or not _modelDream(r):
		raise ValueError("modelul radacinii nu este One")
	for rel in _DREAM_CAI:
		if not os.path.isfile(_cale(radacina, rel)):
			raise ValueError("componenta lipsa: " + rel)
	for rel in ("boot/Image.gz-4.9", "boot/dreamone.dtb"):
		if os.path.commonpath((os.path.realpath(radacina or "/"), os.path.realpath(_cale(radacina, rel)))) != os.path.realpath(radacina or "/"):
			raise ValueError("nucleu din alta radacina")
	hook = _citesteDream(_cale(radacina, "var/lib/opkg/info/kernel-image.postinst"), 65536)
	if b"flash-kernel" not in hook or b"/boot/Image.gz-4.9" not in hook or b"root=/dev/mmcblk0p7" not in hook:
		raise ValueError("mecanismul recuperarii lipseste")
	if not any(os.path.isfile(_cale(radacina, rel)) for rel in
		("usr/lib/enigma2/python/Components/HdsPazaModel.py", "usr/lib/enigma2/python/Components/HdsPazaModel.pyc")):
		raise ValueError("garda lipseste")
	k = _citesteDream(_cale(radacina, "boot/Image.gz-4.9"), NUCLEU_MAXIM)
	d = _citesteDream(_cale(radacina, "boot/dreamone.dtb"), 4 * BLOC)
	return _impacheteazaDream(k, d)


def _semnaturaDream(radacina):
	rez = [os.path.realpath(radacina or "/")]
	for rel in _DREAM_CAI + ("usr/lib/enigma2/python/Components/HdsPazaModel.py", "usr/lib/enigma2/python/Components/HdsPazaModel.pyc"):
		try:
			s = os.stat(_cale(radacina, rel))
			rez.append((s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns))
		except OSError:
			rez.append(None)
	return tuple(rez)


def _suportDream(radacina):
	cheie = _semnaturaDream(radacina)
	with _dream_lacat:
		if _dream_stare["cheie"] == cheie and _dream_stare["gata"]:
			return (True, "") if _dream_stare["bun"] else (False, NU_DREAM)
		if _dream_stare["activ"]:
			return False, NU_DREAM_ASTEAPTA
		_dream_stare.update(cheie=cheie, gata=False, bun=False, activ=True)
	def verifica():
		bun = False
		try:
			_planDream(radacina)
			bun = _semnaturaDream(radacina) == cheie
		except (OSError, ValueError, EOFError, zlib.error):
			pass
		finally:
			with _dream_lacat:
				_dream_stare.update(gata=True, bun=bun, activ=False)
	try:
		threading.Thread(target=verifica, name="HdsCopieDreamVerificare", daemon=True).start()
	except RuntimeError:
		with _dream_lacat:
			_dream_stare.update(gata=False, activ=False)
		return False, NU_DREAM
	return False, NU_DREAM_ASTEAPTA


def forma(reguli):
	"""Select the model's backup layout, or None for an unsupported board."""
	# This model's archive has bootimg and rootfs-one/two, not generic eMMC format.
	if (reguli or {}).get("familie") == "meson64":
		return dict(FORMA_DREAMONE) if _modelDream(reguli) else None
	if P.nand(reguli):
		from Components import HdsCopieNand
		return HdsCopieNand.forma(reguli)
	# Older Multibox markers omit the board family. Prefer the known machine layout.
	masina = (reguli or {}).get("machinebuild", "")
	if masina in DOSARE_MODEL:
		f = dict(FORMA_EMMC, subcale=DOSARE_MODEL[masina])
		if f["subcale"] in ("zgemma/h7", "zgemma/h17", "zgemma/h17twin"):
			f["sufix"] = "_multi.zip"
		elif f["subcale"] in ("multibox", "multiboxpro", "multiboxse", "h9se", "h9combo", "h9combose", "h11"):
			f.update(kernel="uImage", sufix="_multi.zip")
		elif masina in ("pulse4k", "pulse4kmini"):
			f["kernel"] = "uImage"
		elif masina == "gi11000":
			f["sufix"] = "_usb.zip"
		return f
	if not P.broadcom(reguli):
		return FORMA_EMMC
	if masina.startswith("vu"):
		f = dict(FORMA_VUPLUS)
		f["subcale"] = f["subcale"] % masina[2:]
		return f
	return None


def nucleuDinCmdline(cmdline):
	"""(are_kernel, partition): are_kernel = /proc/cmdline has kernel=; partition = "mmcblk0p13" / "sda1" when kernel=
	names a partition, "" otherwise (a file, UUID, kexec)."""
	for cuvant in (cmdline or "").split():
		if cuvant.startswith("kernel="):
			m = _KERNEL_CMDLINE_RX.match(cuvant[7:])
			return True, (m.group(1) if m else "")
	return False, ""


def _pornireFaraPartitie(radacina, cmdline):
	"""True when the booted kernel does not reside in a partition: kexec (Vu+ 4K with multiboot), NeoBoot (/.multinfo, like
	ofgwrite guard), or kernel= that is not a partition."""
	cuvinte = (cmdline or "").split()
	if "kexec=1" in cuvinte or os.path.exists(_cale(radacina, ".multinfo")):
		return True
	are, kp = nucleuDinCmdline(cmdline)
	return are and not kp


def _kexec(cmdline):
	"""True when booting via Vu+ 4K multiboot kexec kernel (kexec=1 in /proc/cmdline, in any slot)."""
	return "kexec=1" in (cmdline or "").split()


def _parametru(cmdline, cheie):
	"""Value of the first key= from /proc/cmdline; "" when missing."""
	for cuvant in (cmdline or "").split():
		if cuvant.startswith(cheie + "="):
			return cuvant[len(cheie) + 1:]
	return ""


def _subdosarKexec(cmdline):
	"""rootsubdir= of the kexec slot, without / at ends; "" at Recovery (linuxrootfs0 or missing: flash root)."""
	sub = _parametru(cmdline, "rootsubdir").strip("/")
	return "" if sub in ("", "linuxrootfs0") else sub


def _nucleuFisierBun(cale):
	"""File has header zImage or uImage, and size from header fits in file (file is at most NUCLEU_MAXIM)."""
	try:
		marime_fisier = os.path.getsize(cale)
		with open(cale, "rb") as f:
			marime = marimeUimage(f.read(ANTET_NUCLEU))
	except OSError:
		return False
	return marime is not None and ANTET_NUCLEU < marime <= marime_fisier <= NUCLEU_MAXIM


def nucleuLocKexec(radacina, cmdline):
	"""Path of the kexec kernel file in the running system: kernel= without the slot subdirectory
	(rootsubdir=linuxrootfs2, kernel=/linuxrootfs2/zImage -> /zImage; Recovery: kernel=/zImage -> /zImage); no kernel=
	in command line (some initramfs do not keep it), /zImage, as in kexec-multiboot form. "" without kexec=1, when
	kernel= is outside the slot folder, when the file is missing or lacks a kernel header."""
	if not _kexec(cmdline):
		return ""
	sub = _subdosarKexec(cmdline)
	kernel = _parametru(cmdline, "kernel").lstrip("/")
	if not kernel:
		rel = "zImage"
	elif not sub:
		rel = kernel
	elif kernel.startswith(sub + "/"):
		rel = kernel[len(sub) + 1:]
	else:
		return ""
	if any(p in ("", ".", "..") for p in rel.split("/")):
		return ""
	cale = _cale(radacina, rel)
	return cale if os.path.isfile(cale) and _nucleuFisierBun(cale) else ""


def locuriKexecVecine(radacina_arhivei, cmdline):
	"""Started from kexec Recovery (flash root), root contains the folders of other slots (linuxrootfsN): their paths, so they are not
	included in the backup. [] in any other slot (the running system is the slot folder itself) and without kexec."""
	if not _kexec(cmdline) or _subdosarKexec(cmdline):
		return []
	try:
		nume = os.listdir(radacina_arhivei)
	except OSError:
		return []
	return [os.path.join(radacina_arhivei, n) for n in sorted(nume)
		if _LOC_KEXEC_RX.match(n) and os.path.isdir(os.path.join(radacina_arhivei, n))]


def _dispozitivRadacina(radacina=None):
	"""Device mounted on / (last row for / from /proc/mounts, not the boot rootfs); "" when missing."""
	dispozitiv = ""
	for d, punct, tip in montari(radacina):
		if punct == "/" and tip != "rootfs":
			dispozitiv = d
	return dispozitiv


def _pornireDinDosar(radacina, cmdline):
	"""True when the image runs from a disk or stick folder, started by a multiboot bootloader from
	memory, with that image's kernel (MOH Boot). Signs, any: moh_image= in /proc/cmdline (MOH Boot overlays
	/proc/cmdline with its own file), a mount on /oldroot (image from memory, moved there) or / on a USB disk
	when root= names an internal memory partition. Stick slots with their kernel (root= and kernel= on
	/dev/sd*), memory slots and root=UUID are not touched."""
	cuvinte = (cmdline or "").split()
	if any(c.startswith("moh_image=") for c in cuvinte):
		return True
	if any(punct == "/oldroot" for _d, punct, _t in montari(radacina)):
		return True
	root = next((c[5:] for c in cuvinte if c.startswith("root=")), "")
	return bool(_MEMORIE_RX.match(root) and _USB_RX.match(_dispozitivRadacina(radacina)))


def _pornireEgamiBoot(radacina):
	"""Only a mounted guest has the same device and inode as the running root."""
	dosar = _cale(radacina, "media/egamiboot/EgamiBootI")
	try:
		nume = os.listdir(dosar)
		rad = os.stat(radacina or "/")
	except OSError:
		return False
	for loc in nume:
		try:
			info = os.stat(os.path.join(dosar, loc), follow_symlinks=False)
		except OSError:
			continue
		if stat.S_ISDIR(info.st_mode) and os.path.samestat(rad, info):
			return True
	return False


def suport(radacina=None):
	return _suport(radacina, _pornireEgamiBoot(radacina))


def _suport(radacina, egamiboot):
	"""Use the same boot detection result for eligibility and archive creation."""
	reguli = _reguliCopie(radacina)
	if not reguli:
		return False, NU_REGULI
	if P.nand(reguli):
		try:
			from Components import HdsCopieNand
			HdsCopieNand.plan(reguli, radacina)
		except (ImportError, OSError, ValueError):
			return False, NU_NAND
		return True, ""
	if forma(reguli) is None:
		return False, NU_FORMA_MESON if reguli.get("familie") == "meson64" else NU_FORMA
	if forma(reguli)["fel"] == "dreamone":
		return _suportDream(radacina)
	cmdline = _citesteText(_cale(radacina, "proc/cmdline"), 4096) or ""
	if os.path.exists(_cale(radacina, ".multinfo")):
		return False, NU_LOC
	if _kexec(cmdline):
		# Vu+ 4K: the slot kernel is its own file; without it (or on a receiver other than Vu+) it is not performed.
		if forma(reguli)["fel"] != FORMA_VUPLUS["fel"]:
			return False, NU_LOC
		if not nucleuLocKexec(radacina, cmdline):
			return False, NU_KEXEC
	elif _pornireFaraPartitie(radacina, cmdline):
		return False, NU_LOC
	if not egamiboot and _pornireDinDosar(radacina, cmdline):
		return False, NU_DOSAR
	return True, ""


def textSuport(motiv):
	if motiv == NU_DREAM_ASTEAPTA:
		return _("Verific nucleul și fișierele recuperării Dreambox One. Lista discurilor rămâne disponibilă.")
	if motiv == NU_DREAM:
		return _("Nucleul sau fișierele recuperării acestei imagini Dreambox One lipsesc ori nu se potrivesc. Copia completă nu a fost validată.")
	if motiv == NU_FORMA_MESON:
		return _("Forma copiei complete pentru acest model nu este încă pregătită: nucleul și arhiva sistemului "
			"au alt format. Detectarea stickurilor este afișată separat. Copia setărilor rămâne disponibilă.")
	if motiv == NU_VUPLUS:
		return _("Pe receptoarele Vu+ copia completă a imaginii nu se poate face încă. Fă copia setărilor (Meniu, Setări, "
			"Software & Firmware, Copia setărilor): ea păstrează canalele, setările și pluginurile, iar imaginea o iei de pe site.")
	if motiv == NU_LOC:
		return _("Imaginea rulează dintr-un loc de pornire multiplă al cărui nucleu nu stă într-o partiție, deci copia ei "
			"nu s-ar putea pune înapoi. Copia setărilor păstrează canalele, setările și pluginurile. Pentru copia completă, "
			"pornește imaginea HD Satelit din memoria receptorului.")
	if motiv == NU_KEXEC:
		return _("Imaginea rulează dintr-un loc de pornire multiplă Vu+, dar fișierul nucleului acestui loc (zImage din "
			"dosarul locului) nu s-a găsit, deci copia nu s-ar putea pune înapoi. Fă copia setărilor (Meniu, Setări, "
			"Software & Firmware, Copia setărilor): ea păstrează canalele, setările și pluginurile.")
	if motiv == NU_DOSAR:
		return _("Imaginea rulează dintr-un dosar de pe disc sau de pe stick (pornire multiplă, de pildă MOH Boot), cu "
			"nucleul imaginii din memoria receptorului, deci o copie completă nu s-ar putea pune înapoi corect. Fă copia "
			"setărilor (Meniu, Setări, Software & Firmware, Copia setărilor): ea păstrează canalele, setările și pluginurile.")
	if motiv in (NU_NAND, NU_FORMA):
		return _("Pe acest receptor copia completă a imaginii nu se poate face încă. Fă copia setărilor (Meniu, Setări, "
			"Software & Firmware, Copia setărilor): ea păstrează canalele, setările și pluginurile, iar imaginea o iei de pe site.")
	return _("Imaginea care rulează nu spune pentru ce receptor este, deci copia ei nu s-ar putea pune înapoi. Copia "
		"completă se face numai pe imaginea HD Satelit pornită din memoria receptorului.")


def setariLaRefuz(motiv):
	"""Slot without copyable kernel: direct access to settings backup via TV and web."""
	return motiv in (NU_LOC, NU_KEXEC, NU_DOSAR)


def dispozitivNucleu(reguli, cmdline):
	"""mmcblk0p9 / sda1: the booted kernel partition (kernel= from /proc/cmdline: chosen slot, and stick slots), otherwise,
	only when cmdline has no kernel=, kernel_part= from rules. "" when kernel= does not name a partition, when rules
	have no eMMC partition and when, without kernel=, the boot is not from the base slot of the rules: root= other than
	/dev/<rootfs_part> or rootsubdir= other than linuxrootfs1 (then kernel_part would be another slot's kernel)."""
	if (reguli or {}).get("machine") in ("osmio4k", "osmio4kplus", "osmini4k"):
		from Tools.BlockDevices import nativeImagePair
		pereche = nativeImagePair(cmdline, reguli)
		return pereche[0][5:] if pereche else ""
	are, kp = nucleuDinCmdline(cmdline)
	if are:
		return kp
	r = reguli or {}
	candidat = r.get("kernel_part", "")
	if not _KERNEL_RX.match(candidat):
		return ""
	cuvinte = (cmdline or "").split()
	root = next((c[5:] for c in cuvinte if c.startswith("root=")), "")
	subdosar = next((c[11:] for c in cuvinte if c.startswith("rootsubdir=")), "")
	if (root and r.get("rootfs_part") and root != "/dev/" + r["rootfs_part"]) or (subdosar and subdosar != P.SUBDOSAR_BAZA):
		return ""
	return candidat


def marimeUimage(antet):
	"""Kernel bytes after uImage header (64 + data size) or ARM zImage (end - start, from header); None
	without one of them."""
	if len(antet) >= ANTET_UIMAGE and antet[:4] == MAGIC_UIMAGE:
		return ANTET_UIMAGE + struct.unpack(">I", antet[12:16])[0]
	if len(antet) >= 0x30 and antet[0x24:0x28] == MAGIC_ZIMAGE:
		inceput, sfarsit = struct.unpack("<II", antet[0x28:0x30])
		return sfarsit - inceput if sfarsit > inceput else None
	return None


def citesteNucleu(cale_dispozitiv):
	"""Kernel from partition, cut to size from uImage header. EroareCopie when it cannot be read or has no header."""
	try:
		with open(cale_dispozitiv, "rb") as f:
			antet = f.read(ANTET_NUCLEU)
			marime = marimeUimage(antet)
			if marime is None:
				raise EroareCopie(_("Nucleul receptorului nu are forma cunoscută, deci copia nu se poate face."))
			f.seek(0, os.SEEK_END)
			partitie = f.tell()
			if marime <= ANTET_NUCLEU or marime > min(partitie, NUCLEU_MAXIM):
				raise EroareCopie(_("Nucleul receptorului nu are forma cunoscută, deci copia nu se poate face."))
			f.seek(0)
			date = f.read(marime)
	except EroareCopie:
		raise
	except OSError:
		raise EroareCopie(_("Nucleul receptorului nu se poate citi, deci copia nu se poate face."))
	if len(date) != marime:
		raise EroareCopie(_("Nucleul receptorului nu se poate citi, deci copia nu se poate face."))
	return date


def citesteNucleuFisier(cale):
	"""Kernel of kexec location (location's zImage file), WHOLE, as with OE-Alliance copy tool (cp /zImage): a
	file has no partition remainder to cut. EroareCopie when missing, cannot be read or has no kernel header."""
	if not cale or not _nucleuFisierBun(cale):
		raise EroareCopie(_("Nucleul receptorului nu are forma cunoscută, deci copia nu se poate face."))
	try:
		with open(cale, "rb") as f:
			date = f.read(NUCLEU_MAXIM + 1)
	except OSError:
		raise EroareCopie(_("Nucleul receptorului nu se poate citi, deci copia nu se poate face."))
	if not ANTET_NUCLEU < len(date) <= NUCLEU_MAXIM or marimeUimage(date[:ANTET_NUCLEU]) is None:
		raise EroareCopie(_("Nucleul receptorului nu se poate citi, deci copia nu se poate face."))
	return date


def montari(radacina=None):
	"""[(device, point, type)] from /proc/mounts (decoded point: \\040 = space)."""
	text = _citesteText(_cale(radacina, "proc/mounts"), 262144) or ""
	rez = []
	for rand in text.splitlines():
		parti = rand.split()
		if len(parti) < 3:
			continue
		punct = re.sub(r"\\([0-7]{3})", lambda m: chr(int(m.group(1), 8)), parti[1])
		rez.append((parti[0], punct, parti[2]))
	return rez


def _campMontare(text):
	return re.sub(r"\\([0-7]{3})", lambda m: chr(int(m.group(1), 8)), text)


def _montariCopie(radacina=None):
	"""Block identity and mount options, without assuming the /dev/root source name."""
	text = _citesteText(_cale(radacina, "proc/self/mountinfo"), 262144) or ""
	rez = []
	for rand in text.splitlines():
		stanga, separator, dreapta = rand.partition(" - ")
		a, b = stanga.split(), dreapta.split()
		if not separator or len(a) < 6 or len(b) < 3 or not re.fullmatch(r"[0-9]+:[0-9]+", a[2]):
			continue
		rez.append({"dispozitiv": _campMontare(b[1]), "punct": _campMontare(a[4]), "tip": b[0],
			"numar": a[2], "radacina": _campMontare(a[3]), "optiuni": set(a[5].split(",") + b[2].split(","))})
	if rez:
		return rez
	optiuni = {}
	for rand in (_citesteText(_cale(radacina, "proc/mounts"), 262144) or "").splitlines():
		a = rand.split()
		if len(a) >= 4:
			optiuni[_campMontare(a[1])] = set(a[3].split(","))
	return [{"dispozitiv": _campMontare(d), "punct": p, "tip": t, "numar": "", "radacina": "/",
		"optiuni": optiuni.get(p, set())} for d, p, t in montari(radacina)]


def _dispozitivMontarii(montare, radacina=None):
	"""The real name from sysfs has priority over the device alias from mountinfo."""
	numar = montare["numar"]
	if numar and os.path.isdir(_cale(radacina, "sys/dev/block")):
		text = _citesteText(_cale(radacina, "sys/dev/block/%s/uevent" % numar), 8192) or ""
		for rand in text.splitlines():
			if rand.startswith("DEVNAME=") and re.fullmatch(r"[A-Za-z0-9_.-]+", rand[8:]):
				return "/dev/" + rand[8:]
		return ""
	d = montare["dispozitiv"]
	if d.startswith("/dev/"):
		# Resolution occurs in the root provided by the test, never in the PC's /dev.
		cale = os.path.realpath(_cale(radacina, d))
		if _USB_RX.fullmatch(d):
			return d
		nume = os.path.basename(cale)
		if re.fullmatch(r"(?:sd[a-z]+[0-9]*|mmcblk[0-9]+(?:p[0-9]+)?)", nume):
			return "/dev/" + nume
	return d if d.startswith("/dev/mmcblk") else ""


def _partitiiNemontate(radacina=None, montari_copie=None):
	montari_copie = _montariCopie(radacina) if montari_copie is None else montari_copie
	montate = {_dispozitivMontarii(m, radacina) for m in montari_copie}
	numere = {m["numar"] for m in montari_copie if m["numar"]}
	rez = []
	for rand in (_citesteText(_cale(radacina, "proc/partitions")) or "").splitlines():
		a = rand.split()
		if len(a) != 4 or not re.fullmatch(r"sd[a-z]+[0-9]+", a[3]):
			continue
		if "/dev/" + a[3] in montate or ":".join(a[:2]) in numere:
			continue
		try:
			rez.append((a[3], int(a[2]) * 1024))
		except ValueError:
			pass
	return rez


def _octetiLiberi(punct):
	try:
		return shutil.disk_usage(punct).free  # statvfs: f_bavail * f_frsize
	except OSError:
		return 0


def _nume(punct):
	return os.path.basename(punct.rstrip("/")) or punct


def _gb(octeti):
	return "%.1f GB" % (octeti / 1e9)


_ultimaMontare = -30.0


def cautaPartitii(radacina=None, manager=None, acum=None):
	"""Resumes normal mounting, without formatting or changing the chosen slots."""
	global _ultimaMontare
	acum = time.monotonic() if acum is None else acum
	if acum - _ultimaMontare < 30:
		return
	if manager is None:
		if radacina is not None:
			return
		try:
			from Components.Harddisk import harddiskmanager as manager
		except ImportError:
			return
	from Components import HdsMontareDiscuri as M
	_ultimaMontare = acum
	montate = {os.path.basename(_dispozitivMontarii(m, radacina)) for m in _montariCopie(radacina)}
	text = _citesteText(_cale(radacina, "proc/partitions")) or ""
	for rand in text.splitlines():
		date = rand.split()
		if len(date) != 4 or not re.fullmatch(r"sd[a-z]+[0-9]+", date[3]):
			continue
		dev = date[3]
		if dev in montate or dev in M._demontate:
			continue
		if not manager.knownPartition(dev):
			manager.addHotplugPartition(dev)
	manager.mountPending()


def locEstimat():
	"""Counts on the thread only the current image, without disks or other boot slots."""
	try:
		from Components.HdsStocareDisc import cere
		def numara():
			exclus = {os.path.realpath(p) for d, p, t in montari() if p != "/"}
			exclus.update(("/proc", "/sys", "/dev", "/tmp"))
			exclus.update(_swapuri())
			exclus.update(locuriKexecVecine("/", _citesteText("/proc/cmdline")))
			octeti, _intrari = numaraRadacina("/", exclus)
			return NUCLEU_MAXIM + int(octeti * RAPORT_LOC) + REZERVA_LOC
		rez = cere("copie-loc-estimat", numara, termen=15, varsta=300)
		return rez["valoare"] if rez["stare"] == "gata" else 0
	except ImportError:
		return 0


def _radacinaInDosar(punct, radacina=None):
	"""AS366 (02.12.2026, Vu+ Duo 4K SE booted from stick): True when / is the kexec location (rootsubdir=) from the very
	partition mounted on `punct` (image booted from stick, the only stick being its own): the folder location seen under `punct`
	is exactly / (the same st_dev and st_ino), and `punct` is a different folder than /, so the zip written in `punct` stays
	outside the tree linked with mount --bind / and is not included in the copy. Without rootsubdir= (Recovery, internal memory)
	or when `punct` is exactly /, False: mounting is skipped
	as before. 0.8.0 (HDD0312A): without rootsubdir= (ZGEMMA booted from stick: initramfs reads STARTUP itself, /proc/cmdline remains
	root=ubi0:rootfs) the subfolder of the location is taken from the root field of / in /proc/self/mountinfo (HdsStocare.subdosarRadacina);
	the stick partition is then mounted a second time on a name in /media (Harddisk.addSystemDisk).
	Bind mounts with other names are also identified from mountinfo, with the same device and inode test."""
	# A bind can have any folder name. Mount coordinates
	# have priority over command line slot conventions.
	montate = _montariCopie(radacina)
	rad_m = next((m for m in reversed(montate) if m["punct"] == "/"), None)
	dest_m = next((m for m in reversed(montate) if m["punct"] == punct), None)
	identificate = rad_m and dest_m and rad_m["numar"] and dest_m["numar"]
	if identificate:
		if (rad_m["numar"] != dest_m["numar"] or dest_m["radacina"] != "/"
				or rad_m["radacina"] == "/"):
			return False
		sub = rad_m["radacina"].lstrip("/")
	else:
		sub = _subdosarKexec(_citesteText(_cale(radacina, "proc/cmdline"), 4096) or "")
	if not sub and not identificate:
		try:
			from Components.HdsStocare import subdosarRadacina
			sub = subdosarRadacina(_citesteText(_cale(radacina, "proc/self/mountinfo"), 65536) or "")
		except ImportError:
			sub = ""
	if not sub:
		return False
	try:
		loc = os.stat(os.path.join(punct, sub))
		rad = os.stat("/")
		sus = os.stat(punct)
	except OSError:
		return False
	return (loc.st_dev, loc.st_ino) == (rad.st_dev, rad.st_ino) and (sus.st_dev, sus.st_ino) != (rad.st_dev, rad.st_ino)


def medii(radacina=None, root_dev=None, diagnostic=None):
	"""Sticks and USB disks that can be written to: [{"id": point, "name": text, "free": bytes}]. Only
	/dev/sd* (as installation guard, Tools/MediuImagine), never internal memory or the root device (except the
	whole partition of the stick from which the Vu+ kexec slot boots, _radacinaInDosar, AS366); a device mounted
	twice appears once."""
	try:
		cautaPartitii(radacina)
	except Exception as eroare:
		print("[HdsCopieImagine] cautarea partitiilor: %s" % eroare)
	necesar = locEstimat()
	if root_dev is None:
		try:
			root_dev = os.stat("/").st_dev
		except OSError:
			root_dev = None
	vazute = set()
	rez = []
	motive = []
	def omite(text):
		motive.append(_("%s, montat în %s (%s): %s") % (
			dispozitiv or montare["dispozitiv"], montare["punct"], montare["tip"], text))
	montari_copie = _montariCopie(radacina)
	# Mounting the entire filesystem has priority over bind aliases in subfolders.
	for montare in sorted(montari_copie, key=lambda m: m["radacina"] != "/"):
		punct = montare["punct"]
		dispozitiv = _dispozitivMontarii(montare, radacina)
		cheie = montare["numar"] or dispozitiv
		if dispozitiv.startswith("/dev/mmcblk"):
			omite(_("Memoria internă sau cardul nu este un disc USB pentru copie."))
			continue
		if not _USB_RX.fullmatch(dispozitiv):
			if montare["dispozitiv"].startswith("/dev/") and not dispozitiv:
				omite(_("Dispozitivul montat nu mai este disponibil."))
			continue
		if cheie in vazute:
			continue
		if punct == "/":
			omite(_("Discul conține întregul sistem pornit; copia nu poate fi scrisă în el."))
			continue
		try:
			dev = os.stat(punct).st_dev
			if montare["numar"] and "%s:%s" % (os.major(dev), os.minor(dev)) != montare["numar"]:
				omite(_("Discul nu mai este montat în locul afișat."))
				continue
			if root_dev is not None and dev == root_dev and not _radacinaInDosar(punct, radacina):
				omite(_("Discul conține întregul sistem pornit; copia nu poate fi scrisă în el."))
				continue
		except OSError:
			omite(_("Discul nu mai este montat în locul afișat."))
			continue
		if "ro" in montare["optiuni"]:
			omite(_("Discul este montat numai citire; copia are nevoie de scriere."))
			continue
		if not os.access(punct, os.W_OK):
			omite(_("Nu există permisiune de scriere pe discul montat."))
			continue
		vazute.add(cheie)
		liber = _octetiLiberi(punct)
		try:
			total = shutil.disk_usage(punct).total
		except OSError:
			total = 0
		text = _("%s (%s total, %s liberi)") % (_nume(punct), _gb(total), _gb(liber))
		if necesar:
			text += _("; necesari aproximativ %s") % _gb(necesar)
			if liber < necesar:
				text += _("; nu este loc suficient pe acest disc")
		rez.append({"id": punct, "nume": text, "liber": liber, "total": total, "necesar_estimat": necesar,
			"dispozitiv": dispozitiv})
	if diagnostic is not None:
		nemontate = _partitiiNemontate(radacina, montari_copie)
		if nemontate:
			motive.insert(0, _("Partiții USB detectate, dar nemontate: %s. Le verific în fundal.") % ", ".join(p for p, n in nemontate))
		diagnostic["motive"] = list(dict.fromkeys(motive))
		diagnostic["text"] = "\n".join(diagnostic["motive"])
		if not rez and not motive:
			diagnostic["text"] = _("Nu este detectat niciun disc USB montat pentru copie. Lista se reface singură.")
	return rez


def stareMedii(radacina=None, root_dev=None):
	"""A single scan for the list and its explanation, identical on TV and web."""
	rez = {"text": "", "motive": []}
	rez["medii"] = medii(radacina, root_dev, diagnostic=rez)
	return rez


def textPartitii(radacina=None):
	rez = ["%s (%s)" % (nume, _gb(marime)) for nume, marime in _partitiiNemontate(radacina)]
	return _("Partiții încă nemontate: %s. Le verific în fundal. Locurile se pot vedea și în Montarea discurilor.") % ", ".join(rez) if rez else ""


def mediuImplicit(lista):
	"""The slot with the most free space (the user has no choice when having only one stick)."""
	return max(lista, key=lambda m: m["liber"]) if lista else None


def mediuAles(lista, ales):
	"""Keeps the slot choice; a full disk automatically yields to another with sufficient space."""
	curent = next((m for m in lista if m["id"] == ales), None)
	bun = [m for m in lista if m.get("liber", 0) >= m.get("necesar_estimat", 0)]
	if curent is not None and (curent in bun or not bun):
		return curent
	return mediuImplicit(bun or lista)


def _swapuri(radacina=None):
	text = _citesteText(_cale(radacina, "proc/swaps"), 8192) or ""
	return set(r.split()[0] for r in text.splitlines()[1:] if r.split())


def backupName():
	try:
		from Components.config import config
		return bool(config.usage.hds_backup_english_name.value)
	except (ImportError, AttributeError, KeyError):
		return False


def setBackupName(value):
	from Components.config import config, configfile
	config.usage.hds_backup_english_name.value = bool(value)
	config.usage.hds_backup_english_name.save()
	configfile.save()


def numeCopie(versiune, masina, acum=None, backup=None):
	"""„hdsatelit-0.7.4-viper4kv20-backup-20261111-1930”: same format as images on the site (installation extracts version
	and date from it), with „backup” in the name."""
	t = time.localtime(acum if acum is not None else time.time())
	nume = "%s%s-%s%s%s" % (PREFIX, versiune or "0", masina or "receptor", CUVANT_COPIE, time.strftime("%Y%m%d-%H%M", t))
	if backupName() if backup is None else backup:
		nume = "backup_" + nume.replace(CUVANT_COPIE, "-")
	return _NUME_RX.sub("", nume)


_COPIE_EXISTENTA_RX = re.compile(
	r"(?:backup_)?hdsatelit-[A-Za-z0-9_.+-]+-\d{8}-\d{4}(?:-loc[0-9]+)?(?:_mmc|_usb)\.zip(?:\.partial)?\Z")
# A plain _multi.zip may be an installer. Only include explicitly named backups in the deletion list.
_COPIE_MULTI_RX = re.compile(
	r"(?:backup_hdsatelit-[A-Za-z0-9_.+-]+|hdsatelit-[A-Za-z0-9_.+-]+-copie)"
	r"-\d{8}-\d{4}(?:-loc[0-9]+)?_multi\.zip(?:\.partial)?\Z")


def copiiExistente(punct):
	"""Copies made by this function, found in the root of location `punct` (name after numeCopie; only regular files):
	[{"name", "path", "size", "date"}], newest first. A file with a different name is never included."""
	rez = []
	try:
		nume = os.listdir(punct)
	except OSError:
		return rez
	for n in nume:
		if not (_COPIE_EXISTENTA_RX.match(n) or _COPIE_MULTI_RX.match(n)):
			continue
		cale = os.path.join(punct, n)
		try:
			if os.path.islink(cale) or not os.path.isfile(cale):
				continue
			st = os.stat(cale)
		except OSError:
			continue
		rez.append({"nume": n, "cale": cale, "marime": st.st_size, "data": st.st_mtime})
	rez.sort(key=lambda c: (-c["data"], c["nume"]))
	return rez


def textCopii(punct):
	"""The „backups made here” row, so the user knows where they are (screen and web); "" when none."""
	lista = copiiExistente(punct)
	if not lista:
		return ""
	return _("Copii făcute aici: %d, ocupă %s (%s).") % (
		len(lista), _gb(sum(c["marime"] for c in lista)), ", ".join(c["nume"] for c in lista[:5]) + (", ..." if len(lista) > 5 else ""))


def stergeCopii(punct):
	"""Deletes copies from `punct` (only those with the name from copiiExistente). (ok, text) for screen and web."""
	with _lacat:
		if _stare["lucreaza"]:
			return False, _("Copia se face acum. Așteaptă să se termine.")
	if not any(m["id"] == punct for m in medii()):
		return False, _("Alege un stick sau un disc USB din listă.")
	lista = copiiExistente(punct)
	if not lista:
		return False, _("Nu e nicio copie făcută aici.")
	sterse, octeti = 0, 0
	for c in lista:
		try:
			os.remove(c["cale"])
		except OSError:
			continue
		sterse += 1
		octeti += c["marime"]
	_fsyncDosar(punct)
	if not sterse:
		return False, _("Copiile nu s-au putut șterge. Verifică dacă stickul e doar pentru citire.")
	return True, _("Copii șterse: %d, eliberați %s. Poți face acum o copie nouă.") % (sterse, _gb(octeti))


def marcaj(text_reguli, versiune_imagine, sume):
	"""Copy marker: rules of the running image, as such, plus imageversion= and sums (like hds_marcaj_model_zip)."""
	baza = text_reguli if text_reguli.endswith("\n") else text_reguli + "\n"
	return baza + "%s=da\nimageversion=%s\nkernel_sha256=%s\nrootfs_sha256=%s\n" % (
		CHEIE_COPIE, versiune_imagine, sume["kernel_sha256"], sume["rootfs_sha256"])


# ------------------------------------------------------------------------------------------- writing

class _ScriitorBz2(object):
	"""File-object for tarfile: compresses bz2, writes to `dest` (zip entry) and calculates SHA-256 of what it writes."""

	def __init__(self, dest, verifica=None):
		self._dest = dest
		self._comp = bz2.BZ2Compressor(NIVEL_BZ2)
		self.sha = hashlib.sha256()
		self.scrisi = 0
		self._verifica = verifica

	def _scrie(self, date):
		if date:
			self._dest.write(date)
			self.sha.update(date)
			self.scrisi += len(date)
			if self._verifica is not None:
				self._verifica(self.scrisi)

	def write(self, date):
		self._scrie(self._comp.compress(date))
		return len(date)

	def termina(self):
		self._scrie(self._comp.flush())


class _CititorFix(object):
	"""Reads exactly `marime` bytes from a file: if the file has shortened, the rest is zero; if it has grown, it is truncated.
	Counts bytes in progress."""

	def __init__(self, f, marime, progres, oprit, strict=False):
		self._f = f
		self._strict = strict
		self._identity = self._stat() if strict else None
		if strict and self._identity[0] != marime:
			raise EroareCopie(_('Source files changed during backup. Stop other operations on that slot and try again.'))
		self._rest = marime
		self._progres = progres
		self._oprit = oprit

	def _stat(self):
		s = os.fstat(self._f.fileno())
		return s.st_size, s.st_mtime_ns, s.st_ino, s.st_dev

	def read(self, n=-1):
		if self._oprit is not None and self._oprit():
			raise Oprita()
		if n is None or n < 0 or n > self._rest:
			n = self._rest
		if n <= 0:
			return b""
		date = self._f.read(n)
		if self._strict and (len(date) < n or self._stat() != self._identity):
			raise EroareCopie(_('Source files changed during backup. Stop other operations on that slot and try again.'))
		if len(date) < n:
			date += b"\0" * (n - len(date))
		self._rest -= n
		if self._progres is not None:
			self._progres["gata"] = self._progres.get("gata", 0) + n
		return date


def numaraRadacina(radacina_arhivei, exclus=()):
	"""(bytes in regular files, number of entries) under `radacina_arhivei`, without following links."""
	octeti = intrari = 0
	vazute = set()  # hard links are read only once
	for dosar, dosare, fisiere in os.walk(radacina_arhivei):
		dosare.sort()
		_tai(radacina_arhivei, dosar, dosare, exclus)
		for nume in dosare + fisiere:
			intrari += 1
			cale = os.path.join(dosar, nume)
			if cale in exclus:
				continue
			try:
				st = os.lstat(cale)
			except OSError:
				continue
			if stat.S_ISREG(st.st_mode):
				if st.st_nlink > 1:
					if (st.st_dev, st.st_ino) in vazute:
						continue
					vazute.add((st.st_dev, st.st_ino))
				octeti += st.st_size
	return octeti, intrari + 1


def _tai(radacina_arhivei, dosar, dosare, exclus=()):
	"""os.walk no longer enters EMPTY folders (they enter the archive only as a folder) nor those in `exclus` (they do not
	enter at all: folders of other kexec locations, locuriKexecVecine)."""
	rel = os.path.relpath(dosar, radacina_arhivei)
	baza = "." if rel == "." else "./" + rel.replace(os.sep, "/")
	dosare[:] = [d for d in dosare if baza + "/" + d not in GOALE and os.path.join(dosar, d) not in exclus]


def scrieArhiva(tar, radacina_arhivei, progres=None, oprit=None, exclus=(), strict=False):
	"""The entire root in `tar`, in folder order: „.” first, then each folder with its entries. Returns
	(names „./...” seen among MANDATORY, number of skipped files)."""
	vazute = set()
	sarite = 0

	def adauga(cale, arc):
		nonlocal sarite
		if oprit is not None and oprit():
			raise Oprita()
		try:
			info = tar.gettarinfo(cale, arcname=arc)
		except OSError:
			if strict:
				raise EroareCopie(_("Un fișier al imaginii a dispărut în timpul copiei. Încearcă din nou."))
			sarite += 1
			return
		if info is None:  # socket: does not enter the archive.
			return
		if arc in FARA:
			return
		if arc in OBLIGATORII:
			vazute.add(arc)
		if info.isreg():
			try:
				f = open(cale, "rb")
			except OSError:
				if strict or arc in OBLIGATORII:
					raise EroareCopie(_('A source file could not be read. Check the source disk and try again.'))
				sarite += 1
				return
			with f:
				tar.addfile(info, _CititorFix(f, info.size, progres, oprit, strict))
		else:
			tar.addfile(info)

	adauga(radacina_arhivei, ".")
	for dosar, dosare, fisiere in os.walk(radacina_arhivei):
		dosare.sort()
		fisiere.sort()
		rel = os.path.relpath(dosar, radacina_arhivei)
		baza = "." if rel == "." else "./" + rel.replace(os.sep, "/")
		for nume in dosare + fisiere:
			cale = os.path.join(dosar, nume)
			if cale in exclus:
				continue
			adauga(cale, baza + "/" + nume)
		_tai(radacina_arhivei, dosar, dosare, exclus)
	return vazute, sarite


def _legatSub(punct, radacina=None):
	"""True when something is mounted on `punct`. /proc/mounts shows the true path: on the receiver /tmp is a link
	to /var/volatile/tmp (found on the test receiver, 11.11.2026), so the path is also compared with resolved links."""
	cai = {punct, os.path.realpath(punct)}
	return any(p in cai for _d, p, _t in montari(radacina))


def legaRadacina(dosar=DOSAR_LEGARE):
	"""Root mounted again in `dosar` (mount --bind /). A link left over from a failed copy is removed first; if the
	link cannot be proven, it is also removed (nothing left mounted)."""
	if _legatSub(dosar):
		dezlegaRadacina(dosar)
	os.makedirs(dosar, exist_ok=True)
	if subprocess.call(["mount", "--bind", "/", dosar]) != 0 or not _legatSub(dosar):
		dezlegaRadacina(dosar)
		raise EroareCopie(_("Sistemul nu s-a putut pregăti pentru copiere, deci copia nu se poate face."))
	return dosar


def dezlegaRadacina(dosar=DOSAR_LEGARE):
	for argumente in (["umount", dosar], ["umount", "-l", dosar]):
		if not _legatSub(dosar) and not os.path.ismount(dosar):
			break
		subprocess.call(argumente)
	try:
		if not _legatSub(dosar) and not os.path.ismount(dosar):
			os.rmdir(dosar)
	except OSError:
		pass


def _intrare(nume, subcale=SUBCALE):
	"""Zip entry: <subpath>/<name> (e2/update or vuplus/<model>), current time, 0644 permissions, no compression (bz2
	is already compressed)."""
	info = zipfile.ZipInfo(subcale + "/" + nume, time.localtime(time.time())[:6])
	info.compress_type = zipfile.ZIP_STORED
	info.external_attr = (stat.S_IFREG | 0o644) << 16
	return info


def _sterge(cale):
	try:
		os.remove(cale)
	except OSError:
		pass


def _scoateDinMemorie(cale):
	"""File pages written to disk and removed from memory: subsequent reading comes from the stick."""
	try:
		fd = os.open(cale, os.O_RDONLY)
		try:
			os.fsync(fd)
			if hasattr(os, "posix_fadvise"):
				os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED)
		finally:
			os.close(fd)
	except OSError:
		pass


def scrieZip(f, nucleu, radacina_arhivei, text_reguli, versiune_imagine, octeti, progres=None, oprit=None, exclus=(),
		verificaLoc=None, fel=None, strict=False):
	"""Copy zip in the file-object `f` (file on the stick; in the test on the test receiver, without a stick, ssh output to PC):
	imageversion, kernel.bin, rootfs.tar.bz2 (GNU tar -> bz2, with SHA-256 on the fly) and the marker. Returns the
	number of skipped files; EroareCopie when boot files are missing."""
	fel = fel or FORMA_EMMC
	sc = fel["subcale"]
	sume = {"kernel_sha256": hashlib.sha256(nucleu).hexdigest()}
	with zipfile.ZipFile(f, "w", allowZip64=True) as z:
		if fel.get("ghid_egamiboot"):
			z.writestr(GHID_EGAMIBOOT, fel["ghid_egamiboot"])
		z.writestr(_intrare(NUME_VERSIUNE, sc), versiune_imagine + "\n")
		z.writestr(_intrare(fel["kernel"], sc), nucleu)
		for nume_plus, text_plus in fel["in_plus"]:
			z.writestr(_intrare(nume_plus, sc), text_plus)
		with z.open(_intrare(fel.get("rootfs", NUME_ROOTFS), sc), "w", force_zip64=octeti > LIMITA_FARA_ZIP64) as dest:
			scriitor = _ScriitorBz2(dest, verificaLoc)
			with tarfile.open(fileobj=scriitor, mode="w|", format=tarfile.GNU_FORMAT) as tar:
				tar.copybufsize = BLOC  # 1 MiB chunks: fewer passes through Python, interface remains alive.
				vazute, sarite = scrieArhiva(tar, radacina_arhivei, progres, oprit, exclus, strict)
			scriitor.termina()
		lipsa = [n[2:] for n in OBLIGATORII if n not in vazute]
		if lipsa:
			raise EroareCopie(_("În sistem lipsesc fișiere de pornire (%s), deci copia nu ar porni.") % ", ".join(lipsa))
		sume["rootfs_sha256"] = scriitor.sha.hexdigest()
		if fel["fel"] == "dreamone":
			# Recovery does not use the generic menu sign; rules must remain identical to the root.
			text_marcaj = text_reguli.rstrip("\n") + "\nimageversion=%s\nkernel_sha256=%s\nrootfs_sha256=%s\n" % (
				versiune_imagine, sume["kernel_sha256"], sume["rootfs_sha256"])
		else:
			text_marcaj = marcaj(text_reguli, versiune_imagine, sume)
		z.writestr(_intrare(NUME_MARCAJ, sc), text_marcaj)
	return sarite


def _verificaDream(cale, radacina=None, amprenta=None, progres=None, oprit=None, la_inceput=None):
	def continua():
		if oprit is not None and oprit():
			raise Oprita()
	def suma(f):
		h = hashlib.sha256()
		while True:
			continua()
			b = f.read(BLOC)
			if not b:
				return h.hexdigest()
			h.update(b)
			if progres is not None:
				progres["gata"] = progres.get("gata", 0) + len(b)
	try:
		with zipfile.ZipFile(cale) as z:
			sc = "dreamone/"
			cerute = {sc + n for n in ("kernel.bin", "rootfs-one.tar.bz2", "imageversion", NUME_MARCAJ)}
			names = z.namelist()
			if len(names) != len(set(names)) or not cerute <= set(names) or set(names) - cerute - {sc + "dreamone_READ.ME"}:
				raise ValueError("structura One invalida")
			if z.getinfo(sc + NUME_MARCAJ).file_size > P.MARIME_MAXIMA_TEXT or z.getinfo(sc + "imageversion").file_size > 512:
				raise ValueError("marcaj prea mare")
			text = z.read(sc + NUME_MARCAJ).decode("utf-8")
			m = P.cheiValori(text)
			if not _modelDream(m) or not all(m.get(k) for k in P.CHEI_REGULI):
				raise ValueError("modelul copiei nu este One")
			version = z.read(sc + "imageversion").decode("utf-8").strip()
			if not version or m.get("imageversion") != version or _NUME_RX.search(version):
				raise ValueError("versiune invalida")
			if la_inceput:
				la_inceput(sum(z.getinfo(sc + n).file_size for n in ("kernel.bin", "rootfs-one.tar.bz2")))
			for name, key in (("kernel.bin", "kernel_sha256"), ("rootfs-one.tar.bz2", "rootfs_sha256")):
				with z.open(sc + name) as f:
					if suma(f) != m.get(key):
						raise ValueError("suma gresita: " + name)
			if z.getinfo(sc + "kernel.bin").file_size > NUCLEU_MAXIM + 5 * BLOC:
				raise ValueError("bootimg prea mare")
			k, d = _desfaceDream(z.read(sc + "kernel.bin"))
			vazute = set()
			asteptate = {"boot/Image.gz-4.9": hashlib.sha256(k).hexdigest(), "boot/dreamone.dtb": hashlib.sha256(d).hexdigest()}
			fara_sume = {k: v for k, v in m.items() if k not in ("imageversion", "kernel_sha256", "rootfs_sha256")}
			with z.open(sc + "rootfs-one.tar.bz2") as f, bz2.open(f) as bf, tarfile.open(fileobj=bf, mode="r|") as t:
				for i in t:
					continua()
					n = i.name[2:] if i.name.startswith("./") else i.name
					if n in vazute or n.startswith("/") or ".." in n.split("/"):
						raise ValueError("cale repetata sau invalida")
					vazute.add(n)
					if n in asteptate:
						if not i.isfile() or suma(t.extractfile(i)) != asteptate[n]:
							raise ValueError("nucleul nu apartine radacinii")
					if n == "etc/hdsatelit-model":
						if not i.isfile() or i.size > P.MARIME_MAXIMA_TEXT or P.cheiValori(t.extractfile(i).read().decode("utf-8")) != fara_sume:
							raise ValueError("modelul radacinii difera")
					if n == "var/lib/opkg/info/kernel-image.postinst":
						if not i.isfile() or i.size > 65536:
							raise ValueError("mecanismul recuperarii invalid")
						hook = t.extractfile(i).read()
						if any(x not in hook for x in (b"flash-kernel", b"/boot/Image.gz-4.9", b"root=/dev/mmcblk0p7")):
							raise ValueError("mecanismul recuperarii nepotrivit")
				# Requests the end of the bz2 stream as well, including CRC, not just the logical tar end.
				while bf.read(BLOC):
					continua()
			if set(_DREAM_CAI) - vazute or not ({"usr/lib/enigma2/python/Components/HdsPazaModel.py", "usr/lib/enigma2/python/Components/HdsPazaModel.pyc"} & vazute):
				raise ValueError("componente de recuperare lipsa")
			r = _reguliCopie(radacina)
			if not r or not _modelDream(r) or fara_sume != r:
				raise ValueError("copia este pentru alt model")
			if amprenta is not None and amprenta.get("model_id") != "dreamone":
				raise ValueError("receptorul nu este One")
	except (OSError, ValueError, EOFError, KeyError, tarfile.TarError, zipfile.BadZipFile, zlib.error) as error:
		raise EroareCopie(_("Verificarea copiei Dreambox One a eșuat. Fișierul nu poate fi folosit pentru recuperare.")) from error
	return True


def _copieDream(punct, progres, oprit, radacina, radacina_arhivei, amprenta, acum, sursa):
	inceput = time.time()
	legat = creat = False
	lucru = None
	def continua():
		if oprit is not None and oprit():
			raise Oprita()
	try:
		if sursa:
			raise EroareCopie(textSuport(NU_DOSAR))
		continua()
		if radacina_arhivei is None:
			radacina_arhivei = legaRadacina()
			legat = True
		progres.update(pas=PAS_NUCLEU, gata=0, total=0, inceput=time.time())
		nucleu = _planDream(radacina_arhivei)
		if _reguliCopie(radacina) != _reguliCopie(radacina_arhivei):
			raise ValueError("radacina copiata difera de imagine")
		semnatura = _semnaturaDream(radacina_arhivei)
		if not os.path.isdir(punct) or os.path.realpath(punct) == os.path.realpath(radacina_arhivei):
			raise ValueError("destinatie invalida")
		text = textReguli(radacina_arhivei)
		versiune = P.versiuneAcum(radacina_arhivei) or _reguliCopie(radacina_arhivei).get("version", "")
		nume = numeCopie(versiune, "dreamone", acum) + FORMA_DREAMONE["sufix"]
		cale = os.path.join(punct, nume)
		lucru = cale + SUFIX_LUCRU
		if os.path.lexists(cale) or os.path.lexists(lucru):
			raise ValueError("destinatia exista")
		exclus = {_cale(radacina_arhivei, s) for s in _swapuri(radacina)}
		# In tests or in a root on disk, the destination does not enter its own backup.
		if os.path.commonpath((os.path.realpath(punct), os.path.realpath(radacina_arhivei))) == os.path.realpath(radacina_arhivei):
			exclus.add(os.path.realpath(punct))
		octeti, _intrari = numaraRadacina(radacina_arhivei, exclus)
		if _octetiLiberi(punct) < len(nucleu) + int(octeti * RAPORT_LOC) + REZERVA_LOC:
			raise EroareCopie(_("Pe discul ales nu este destul loc pentru copia Dreambox One."))
		continua()
		progres.update(pas=PAS_SISTEM, gata=0, total=octeti, inceput=time.time())
		def loc(_scrisi):
			continua()
			if _octetiLiberi(punct) < REZERVA_MINIMA:
				raise EroareCopie(_("Discul s-a umplut în timpul copiei Dreambox One."))
		with open(lucru, "xb") as f:
			creat = True
			sarite = scrieZip(f, nucleu, radacina_arhivei, text, nume[:-len(FORMA_DREAMONE["sufix"])],
				octeti, progres, oprit, exclus, loc, FORMA_DREAMONE, strict=True)
			f.flush()
			os.fsync(f.fileno())
		if _semnaturaDream(radacina_arhivei) != semnatura:
			raise ValueError("sursa schimbata")
		progres.update(pas=PAS_VERIFICARE, gata=0, inceput=time.time())
		_verificaDream(lucru, radacina, amprenta, progres, oprit)
		continua()
		marime = os.path.getsize(lucru)
		if os.path.lexists(cale):
			raise ValueError("destinatia exista")
		os.rename(lucru, cale)
		creat = False
		_fsyncDosar(punct)
		return {"cale": cale, "nume": nume, "marime": marime, "secunde": time.time() - inceput, "sarite": sarite, "fel": "dreamone"}
	except (OSError, ValueError, EOFError, zlib.error) as error:
		raise EroareCopie(_("Copia Dreambox One nu s-a făcut: sursa sau discul ales nu mai poate fi folosit. Niciun fișier parțial nu este prezentat ca o copie reușită.")) from error
	finally:
		if creat:
			_sterge(lucru)
		if legat:
			dezlegaRadacina(radacina_arhivei)


def faCopia(punct, progres=None, oprit=None, radacina=None, radacina_arhivei=None, amprenta=None, acum=None, sursa=None):
	"""Full copy on `punct`. `progres` (dict shared with screen): step, total, done, started. `oprit()` = True stops.
	`radacina` / `radacina_arhivei` / `amprenta`: only for PC tests (without them: receiver, with root
	binding). Returns {"path", "name", "size", "seconds", "skipped"}; raises EroareCopie or Stopped."""
	progres = progres if progres is not None else {}
	if (_reguliCopie(radacina) or {}).get("familie") == "meson64":
		return _copieDream(punct, progres, oprit, radacina, radacina_arhivei, amprenta, acum, sursa)
	inceput = time.time()

	def pas(n, total=0):
		progres.update({"pas": n, "total": total, "gata": 0, "inceput": time.time()})

	def verificaOprit():
		if oprit is not None and oprit():
			raise Oprita()

	egamiboot = _pornireEgamiBoot(radacina)
	ok, motiv = _suport(radacina, egamiboot)
	if not ok:
		raise EroareCopie(textSuport(motiv))
	if P.nand(P.citesteReguli(radacina)):
		from Components import HdsCopieNand
		if sursa:
			raise EroareCopie(textSuport(NU_LOC))
		try:
			return HdsCopieNand.copie(__import__(__name__, fromlist=['faCopia']), punct, radacina=radacina,
				radacina_arhivei=radacina_arhivei, amprenta=amprenta, progres=progres, oprit=oprit, acum=acum)
		except (OSError, ValueError) as error:
			print('[HdsCopieImagine] NAND: %s' % (str(error) if isinstance(error, HdsCopieNand.NandInvalida) else type(error).__name__))
			raise EroareCopie(_("Sistemul nu s-a putut pregăti pentru copiere, deci copia nu se poate face.")) from error
	text_reguli = textReguli(radacina)
	reguli = P.citesteReguli(radacina)
	versiune = (sursa.get("name") if sursa else None) or P.versiuneAcum(radacina) or reguli.get("version", "")
	if sursa:
		text_reguli += "\nbackup_source_slot=%s\nbackup_source_name=%s\n" % (sursa["slot"], sursa["name"])
	nume = numeCopie(versiune, reguli.get("machinebuild", ""), acum)
	if sursa:
		nume += "-loc" + sursa["slot"]
	fel = forma(reguli)
	if not os.path.isdir(punct):
		raise EroareCopie(_("Stickul ales nu mai este în receptor."))
	cale_zip = os.path.join(punct, nume + fel["sufix"])
	cale_lucru = cale_zip + SUFIX_LUCRU

	# step 1: kernel
	pas(PAS_NUCLEU)
	cmdline = _citesteText(_cale(radacina, "proc/cmdline"), 4096) or ""
	kexec = bool(sursa["kexec"]) if sursa else _kexec(cmdline)
	if sursa:
		cmdline = sursa["cmdline"]
		radacina_arhivei = sursa["root"]
		nucleu = citesteNucleuFisier(sursa["kernel"]) if sursa["kernel_file"] else citesteNucleu(sursa["kernel"])
	elif kexec:
		# Vu+ 4K kexec: the slot kernel file (kernel partition is the kexec kernel's).
		nucleu = citesteNucleuFisier(nucleuLocKexec(radacina, cmdline))
	else:
		kp = dispozitivNucleu(reguli, cmdline)
		if not kp:
			raise EroareCopie(_("Nucleul receptorului nu se poate citi, deci copia nu se poate face."))
		nucleu = citesteNucleu(_cale(radacina, "dev/" + kp))
	kexec_slot = bool(kexec and re.fullmatch(r"(?:[a-z0-9_-]+/)?linuxrootfs[1-9]", _subdosarKexec(cmdline)))
	if egamiboot and not sursa:
		# The host supplies the running kernel. Restore this guest through the boot manager.
		text_reguli += "\nbackup_boot=egamiboot\n"
		fel = dict(fel, ghid_egamiboot=_ghidEgamiBoot())
	elif kexec_slot:
		text_reguli += "\nbackup_boot=kexec-slot\n"
	verificaOprit()

	legat = False
	try:
		if radacina_arhivei is None:
			radacina_arhivei = legaRadacina()
			legat = True
		exclus = set(os.path.join(radacina_arhivei, s.lstrip("/")) for s in _swapuri(radacina))
		exclus.update(locuriKexecVecine(radacina_arhivei, cmdline))
		octeti, _intrari = numaraRadacina(radacina_arhivei, exclus)
		necesar = len(nucleu) + int(octeti * RAPORT_LOC) + REZERVA_LOC
		liber = _octetiLiberi(punct)
		if liber < necesar:
			raise EroareCopie(_("Pe stick nu e destul loc: copia are nevoie de cam %s, iar liberi sunt %s.") % (
				_gb(necesar), _gb(liber)))
		verificaOprit()

		# step 2: system, written directly to zip, on stick.
		pas(PAS_SISTEM, octeti)

		ultim = [0]

		def verificaLoc(scrisi):
			if scrisi - ultim[0] >= 32 * BLOC:
				ultim[0] = scrisi
				if _octetiLiberi(punct) < REZERVA_MINIMA:
					raise EroareCopie(_("Stickul s-a umplut în timpul copiei. Fă loc pe el sau folosește alt stick."))

		try:
			with open(cale_lucru, "wb") as f:
				sarite = scrieZip(f, nucleu, radacina_arhivei, text_reguli, nume, octeti, progres, oprit, exclus,
					verificaLoc, fel, strict=bool(sursa))
		except OSError as eroare:
			raise EroareCopie(_("Scrierea pe stick a căzut (%s). Verifică stickul și încearcă din nou.") % (
				eroare.strerror or eroare.__class__.__name__))
	except BaseException:
		_sterge(cale_lucru)
		raise
	finally:
		if legat:
			dezlegaRadacina(radacina_arhivei)

	# step 3: verification from stick, as in installation; what it finds does not delete the file (_keep).
	try:
		_scoateDinMemorie(cale_lucru)
		verifica(cale_lucru, radacina=radacina, amprenta=amprenta, progres=progres, oprit=oprit,
			la_inceput=lambda total: pas(PAS_VERIFICARE, total), fel=fel)
		os.rename(cale_lucru, cale_zip)
		_fsyncDosar(punct)
	except EroareCopie as eroare:
		if eroare.fisier is None:
			_sterge(cale_lucru)
			raise
		print("[HdsCopieImagine] verificarea copiei: %s" % (str(eroare).splitlines() or [""])[0])
		raise EroareCopie(_pastreaza(eroare, cale_lucru, cale_zip, punct), eroare.fisier)
	except BaseException:
		_sterge(cale_lucru)
		raise
	return {"cale": cale_zip, "nume": os.path.basename(cale_zip), "marime": os.path.getsize(cale_zip),
		"secunde": time.time() - inceput, "sarite": sarite, "fel": fel["fel"], "kexec": kexec, "kexec_slot": kexec_slot,
		"egamiboot": bool(fel.get("ghid_egamiboot"))}


def _fsyncDosar(punct):
	try:
		fd = os.open(punct, os.O_RDONLY)
		try:
			os.fsync(fd)
		finally:
			os.close(fd)
	except OSError:
		pass


def _pastreaza(eroare, cale_lucru, cale_zip, punct):
	"""The file where the check found something remains on the stick. Whole (FISIER_INTREG: good sums, only matching with the
	receiver) receives its name, so the user can use it; broken remains under the working name (.partial), which the
	installation does not see, so it is not put back by mistake. Returns the error text with the remaining file name."""
	cale = cale_lucru
	if eroare.fisier == FISIER_INTREG:
		try:
			os.rename(cale_lucru, cale_zip)
			cale = cale_zip
			_fsyncDosar(punct)
		except OSError:
			pass
	text = str(eroare)
	if os.path.exists(cale):
		text += "\n" + _("Fișierul a rămas pe stick: %s.") % os.path.basename(cale)
	return text


def verifica(cale_zip, radacina=None, amprenta=None, progres=None, oprit=None, la_inceput=None, fel=None):
	"""Installation check on the zip on the stick: structure (folder and form name: e2/update or vuplus/<model>),
	marker keys, SHA-256 sums re-read, then the marker against the receiver (HdsPazaModel.verificaPachet, like installation).
	Sums come before the receiver, so the message says if the file is whole. Started from a multiboot location
	(fingerprint["multiboot"]), the image may have a different kernel location than the marker: then the match is the
	boot guard (HdsPazaModel.comparaPornire), where only location partitions can differ. EroareCopie at any mismatch,
	with .file = FISIER_STRICAT (structure, marker, sums) or FISIER_INTREG (receiver only)."""
	if (fel or {}).get("fel") == "dreamone" or (_reguliCopie(radacina) or {}).get("familie") == "meson64":
		return _verificaDream(cale_zip, radacina, amprenta, progres, oprit, la_inceput)
	fel = fel or FORMA_EMMC
	sc = fel["subcale"]
	rootfs = fel.get("rootfs", NUME_ROOTFS)
	try:
		with zipfile.ZipFile(cale_zip) as z:
			nume = set(z.namelist())
			if fel.get("ghid_egamiboot") and (GHID_EGAMIBOOT not in nume or
					z.read(GHID_EGAMIBOOT) != fel["ghid_egamiboot"].encode("utf-8")):
				raise EroareCopie(_("Copia de pe stick nu e întreagă (lipsește %s).") % GHID_EGAMIBOOT, FISIER_STRICAT)
			for n in (NUME_VERSIUNE, fel["kernel"], rootfs, NUME_MARCAJ) + tuple(p[0] for p in fel["in_plus"]):
				if sc + "/" + n not in nume:
					raise EroareCopie(_("Copia de pe stick nu e întreagă (lipsește %s).") % n, FISIER_STRICAT)
			text_marcaj = z.read(sc + "/" + NUME_MARCAJ).decode("utf-8", "replace")
			m = P.cheiValori(text_marcaj)
			if not P.reguliValide(m, cu_sume=True):
				raise EroareCopie(_("Instalarea nu ar primi copia: %s") % P.textRefuz(P.REFUZ_MARCAJ_STRICAT),
					FISIER_STRICAT)
			intrari = [z.getinfo(sc + "/" + fel["kernel"]), z.getinfo(sc + "/" + rootfs)]
			total = sum(i.file_size for i in intrari)
			if la_inceput is not None:
				la_inceput(total)
			sume = {}
			for cheie, info in zip(("kernel_sha256", "rootfs_sha256"), intrari):
				h = hashlib.sha256()
				with z.open(info) as f:
					while True:
						if oprit is not None and oprit():
							raise Oprita()
						bucata = f.read(BLOC)
						if not bucata:
							break
						h.update(bucata)
						if progres is not None:
							progres["gata"] = progres.get("gata", 0) + len(bucata)
				sume[cheie] = h.hexdigest()
			gresite = P.sumeGresite(m, sume)
			if gresite:
				raise EroareCopie(_("Copia de pe stick nu are sumele de control scrise (%s). Încearcă din nou, pe alt "
					"stick.") % ", ".join(gresite), FISIER_STRICAT)
	except (zipfile.BadZipFile, OSError, KeyError) as eroare:
		raise EroareCopie(_("Copia de pe stick nu se poate citi înapoi (%s). Încearcă din nou, pe alt stick.") % (
			getattr(eroare, "strerror", None) or eroare.__class__.__name__), FISIER_STRICAT)
	# file is whole; now mark against receiver, like installation, with guard tolerance for the multiboot slot.
	a = amprenta if amprenta is not None else P.amprenta(radacina)
	cod, text, _m = P.verificaPachet(text_marcaj, a=a)
	if cod != P.PACHET_BUN and not (a.get("multiboot") and not P.comparaPornire(m, a)):
		raise EroareCopie(_("Instalarea nu ar primi copia: %s") % text, FISIER_INTREG)
	return True


# ------------------------------------------------------------------------------------------- thread work (TV + web)

_lacat = threading.Lock()
_stare = {"lucreaza": False, "oprit": False, "progres": {}, "mediu": "", "rezultat": None, "inceput": 0}


def ocupat():
	return _stare["lucreaza"]


def _textDurata(secunde):
	secunde = max(1, int(secunde + 0.999))
	if secunde < 60:
		return _("%d s") % secunde
	return _("%d min") % ((secunde + 59) // 60)


def _textProcent(progres, trecut):
	total = int((progres or {}).get("total") or 0)
	gata = min(int((progres or {}).get("gata") or 0), total)
	if total <= 0:
		return ""
	mb = 1024 * 1024
	text = _("%d %% (%d din %d MB).") % (gata * 100 // total, gata // mb, (total + mb - 1) // mb)
	if gata >= total:
		return text
	if trecut >= 5 and gata > 0:
		return text + " " + _("Mai durează cam %s.") % _textDurata((total - gata) * trecut / float(gata))
	return text + " " + _("Se măsoară viteza…")


def textPas(progres, acum=None):
	"""„Step 2 of 3: ... 45 % (210 of 467 MB). About 6 min remaining.”"""
	pas = (progres or {}).get("pas") or PAS_NUCLEU
	trecut = (acum if acum is not None else time.time()) - ((progres or {}).get("inceput") or time.time())
	if pas == PAS_NUCLEU:
		return _("Pasul 1 din 3: se citește nucleul și se socotește mărimea sistemului.")
	if pas == PAS_SISTEM:
		text = _("Pasul 2 din 3: se copiază sistemul pe stick (canalele, setările și pluginurile sunt în el).")
	else:
		text = _("Pasul 3 din 3: copia se citește înapoi de pe stick și se verifică, ca la instalare.")
	procent = _textProcent(progres, trecut)
	return text + (" " + procent if procent else "")


def textKexec():
	"""How to restore a backup made from a Vu+ 4K kexec slot: the stick writes the kernel partition (where the kexec kernel
	resides, OE-Alliance kexec-multiboot-recovery: mmcblk0p1 on Solo/Uno/Ultimo 4K) and the system from memory, thus replacing the
	multiboot. Deduced from the OE-Alliance script, not measured on a device. Short: it also stays in the fixed screen row."""
	return _("Copia e făcută dintr-un loc de pornire multiplă: pusă cu stickul, se scrie în memoria principală și "
		"înlocuiește pornirea multiplă (celelalte locuri nu mai pornesc).")


def textRestaurareKexec():
	return _("Păstrează fișierul ZIP întreg pe un disc USB extern. Din locul Kexec pe care vrei să-l înlocuiești, deschide "
		"Meniu > Setări > Software și firmware > Instalează o imagine de pe USB și alege fișierul ZIP. Se înlocuiește numai locul pornit; "
		"Recovery și celelalte locuri se păstrează. Copiile vechi fără marcajul locului Kexec trebuie verificate separat.")


def _salvataIn(r):
	"""Where the backup remained: stick or disk, so it can be found even after two days."""
	cale = r.get("cale")
	return " " + _("Salvată pe stick sau disc, în %s.") % os.path.dirname(cale) if cale else ""


def _ghidEgamiBoot():
	return _("Restaurarea copiei în EgamiBoot\n\n"
		"Nu folosi Recovery sau instalarea de pe stick. Poți suprascrie imaginea din flash și pierde pornirea multiplă.\n\n"
		"1. Pornește imaginea din flash care gestionează EgamiBoot.\n"
		"2. Copiază fișierul ZIP întreg, fără să-l dezarhivezi, în /media/egamiboot/EgamiBootUpload/\n"
		"3. În EgamiBoot, alege instalarea locală, selectează acest ZIP și dă imaginii un nume nou. "
		"Păstrează imaginile existente. Dacă ți se cere, refuză preluarea setărilor din flash. Copia are deja setările tale.\n"
		"4. La repornire, alege imaginea cu numele nou în EgamiBoot.\n\n"
		"Dacă EgamiBoot nu recunoaște arhiva, oprește-te și cere asistență. Nu scrie copia în flash.\n")


def _textEgamiBoot():
	return _("Pune copia înapoi prin EgamiBoot. Citește EgamiBoot.txt din ZIP. Dacă folosești Recovery, poți pierde pornirea multiplă.")


def textGata(r):
	return _textGataFaraLoc(r) + _salvataIn(r)


def _textGataFaraLoc(r):
	if r.get("egamiboot"):
		return _("Copia e gata: %s (%d MB), făcută în %s.") % (r["nume"],
			(r["marime"] + BLOC - 1) // BLOC, _textDurata(r["secunde"])) + " " + _textEgamiBoot()
	if r.get("fel") == "dreamone":
		return _("Copia e gata: %s (%d MB), făcută în %s.") % (r["nume"],
			(r["marime"] + BLOC - 1) // BLOC, _textDurata(r["secunde"])) + " " + textRecuperareDream()
	if r.get("fel") == "vuplus" and r.get("kexec_slot"):
		return _("Copia e gata: %s (%d MB), făcută în %s.") % (r["nume"],
			(r["marime"] + 1024 * 1024 - 1) // (1024 * 1024), _textDurata(r["secunde"])) + " " + textRestaurareKexec()
	if r.get("fel") == "vuplus":
		text = _("Copia e gata: %s (%d MB), făcută în %s. Se pune înapoi ca imaginea Vu+ de pe site: dezarhivezi fișierul "
			"pe un stick FAT32 (dosarul vuplus ajunge în rădăcina stickului), oprești receptorul, pui stickul și îl pornești."
			) % (r["nume"], (r["marime"] + 1024 * 1024 - 1) // (1024 * 1024), _textDurata(r["secunde"]))
		return text + (" " + textKexec() if r.get("kexec") else "")
	return _("Copia e gata: %s (%d MB), făcută în %s. Se pune înapoi din Meniu, Setări, Software & Firmware, Instalează o imagine "
		"de pe USB.") % (r["nume"], (r["marime"] + 1024 * 1024 - 1) // (1024 * 1024), _textDurata(r["secunde"]))


def textDespre(radacina=None):
	if (forma(_reguliCopie(radacina)) or {}).get("fel") == "dreamone":
		return _("Copia Dreambox One păstrează imaginea, canalele, setările și pluginurile.")
	if _pornireEgamiBoot(radacina):
		return _("Copia imaginii pornite prin EgamiBoot păstrează canalele, setările și pluginurile tale.")
	return _("Copia completă are tot ce e pe receptor: imaginea, canalele, setările, pluginurile și modulele de acces. "
		"Se face pe un stick sau un disc USB, ca un fișier pe care instalarea de pe stick îl pune înapoi exact cum e acum. "
		"Receptorul rămâne pornit cât se face copia.")


def textRecuperareDream():
	return _("Pe Dreambox One alegi rootfs-one.tar.bz2 din copia dezarhivată pe PC în pagina recuperării Dreambox. Restaurarea fizică este neprobată.")


def textPunere(radacina=None):
	"""Override the default restore hint on the receiver and web page."""
	f = forma(_reguliCopie(radacina))
	if f and f["fel"] == "dreamone":
		return textRecuperareDream()
	if _pornireEgamiBoot(radacina):
		return _textEgamiBoot()
	if not f or f["fel"] not in (FORMA_VUPLUS["fel"], "vuplus-nand"):
		return ""
	cmdline = _citesteText(_cale(radacina, "proc/cmdline"), 4096)
	if _kexec(cmdline) and re.fullmatch(r"(?:[a-z0-9_-]+/)?linuxrootfs[1-9]", _subdosarKexec(cmdline)):
		return textRestaurareKexec()
	text = _("Pe Vu+ copia se pune înapoi ca imaginea de pe site: dezarhivezi fișierul pe un stick FAT32, oprești "
		"receptorul, pui stickul și îl pornești.")
	if _kexec(_citesteText(_cale(radacina, "proc/cmdline"), 4096)):
		text += " " + textKexec()
	return text


def textParole():
	"""Row about passwords, on screen and web page (decision from 11.11.2026: short, no alarm)."""
	return _("Copia are și parolele (Wi-Fi, interfața web, modulele de acces), deci păstrează stickul ca pe o cheie.")


def _ruleaza(punct, loc=""):
	r = None
	try:
		try:
			os.nice(10)  # on Linux only this thread: interface remains alive.
		except OSError:
			pass
		if loc:
			from Components.HdsCopieLoc import source
			try:
				with source(loc) as origin:
					rez = faCopia(punct, _stare["progres"], lambda: _stare["oprit"], sursa=origin)
			except ValueError as error:
				raise EroareCopie(_(str(error)))
		else:
			rez = faCopia(punct, _stare["progres"], lambda: _stare["oprit"])
		r = {"ok": True, "mesaj": textGata(rez), "nume": rez["nume"], "marime": rez["marime"], "fel": rez.get("fel")}
	except Oprita:
		r = {"ok": False, "mesaj": _("Copia a fost oprită. Fișierul început s-a șters; pe receptor nu s-a schimbat nimic.")}
	except EroareCopie as eroare:
		if eroare.fisier:
			# file remained on stick: backup was written, verification found something.
			r = {"ok": False, "mesaj": _("Copia s-a scris pe stick, dar verificarea de la sfârșit a găsit o problemă: %s"
				) % eroare}
		else:
			r = {"ok": False, "mesaj": _("Copia nu s-a făcut: %s") % eroare}
	except Exception as eroare:
		print("[HdsCopieImagine] copia a cazut: %r" % (eroare,))
		r = {"ok": False, "mesaj": _("Copia nu s-a făcut: eroare pe receptor (%s).") % eroare.__class__.__name__}
	finally:
		with _lacat:
			_stare["rezultat"] = r
			_stare["lucreaza"] = False


# clock on the enigma2 thread showing the message at the end (backup works even with screen closed); backup thread does not touch
# the interface.
_ceas = []


def _pornesteCeasul():
	try:
		from enigma import eTimer
	except Exception:  # outside enigma2 (tests, python3 on receiver) there is no clock and no message.
		return
	if not _ceas:
		t = eTimer()
		try:
			legatura = t.timeout.connect(_verificaSfarsit)
		except AttributeError:
			t.callback.append(_verificaSfarsit)
			legatura = None
		_ceas[:] = [t, legatura]
	_ceas[0].start(1000, False)


# open screens (Screens/HdsCopieImagine.py): while one is open, the result is seen in it, without the message above.
ecrane = []


def _verificaSfarsit():
	if _stare["lucreaza"]:
		return
	_ceas[0].stop()
	if _stare["rezultat"] is not None and not ecrane:
		mesajTelevizor(_stare["rezultat"])


def locuriCopie():
	from Components.HdsCopieLoc import enabled, slots
	result = dict(slots.read(), enabled=enabled())
	result['current'] = _('Running image')
	result['rows'] = [dict(r, label=_('Slot %(slot)s: %(name)s') % {'slot': r['id'], 'name': r['name']}) for r in result['rows']]
	return result


def porneste(punct, loc=""):
	"""(True, text) when the backup started on its thread; (False, reason) otherwise."""
	if loc:
		from Components.HdsCopieLoc import enabled
		if not enabled():
			return False, _("Enable backups of other slots in OSD preferences first.")
	ok, motiv = suport()
	if not ok:
		return False, textSuport(motiv)
	if not any(m["id"] == punct for m in medii()):
		return False, _("Alege un stick sau un disc USB din listă.")
	with _lacat:
		if _stare["lucreaza"]:
			return False, _("Copia se face deja.")
		_stare.update({"lucreaza": True, "oprit": False, "progres": {"pas": PAS_NUCLEU, "inceput": time.time()},
			"mediu": punct, "loc": loc, "rezultat": None, "inceput": time.time()})
	fir = threading.Thread(target=_ruleaza, args=(punct, loc), name="HdsCopieImagine")
	fir.daemon = True
	fir.start()
	_pornesteCeasul()
	return True, _("Copia a pornit. Nu scoate stickul până nu scrie „Copia e gata”.")


def opreste():
	if _stare["lucreaza"]:
		_stare["oprit"] = True
		return True
	return False


def stare():
	"""Shared state for screen and web: working, step text, result of the last backup."""
	with _lacat:
		lucreaza = _stare["lucreaza"]
		progres = dict(_stare["progres"])
		rezultat = _stare["rezultat"]
		mediu = _stare["mediu"]
		oprit = _stare["oprit"]
	return {"lucreaza": lucreaza, "oprit": oprit, "pas": progres.get("pas") or 0, "pasi": PASI,
		"text": textPas(progres) if lucreaza else "", "mediu": mediu, "loc": _stare.get("loc", ""), "rezultat": rezultat}


def mesajTelevizor(r):
	"""At the end, a short message on TV (backup works even with screen closed); on the enigma2 thread."""
	try:
		from Screens.MessageBox import MessageBox
		from Tools import Notifications
		Notifications.AddPopup(r["mesaj"], MessageBox.TYPE_INFO if r["ok"] else MessageBox.TYPE_ERROR, 20,
			"HdsCopieImagine")
	except Exception as eroare:
		print("[HdsCopieImagine] mesajul de la sfarsit: %r" % (eroare,))
