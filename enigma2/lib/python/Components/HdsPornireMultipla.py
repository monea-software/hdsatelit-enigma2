# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsPornireMultipla.py: Starts other images (Menu > Standby and restart), without a screen. It is used by the screen
# on the receiver (Screens/HdsPornireMultipla.py) and the web page /power (HdsWebControl/alimentare_web.py, flash
# card), so both show the same images and write the same
# way. Already installed Kexec is read from STARTUP and initramfs, and the GPT
# scheme from the real names boot/kernelN/rootfsN. There is no closed list
# of models. Chkroot scheme (MLB0912A, 09.12.2026: Amiko Viper 4K V20/V30/V40, Protek 4K X2 and the other Dinobot
# u57/u571, Dreambox DM820/DM900/DM920, ET11000): startup partition others/startup or mmcblk0boot1, common kernel, current
# location from /proc/self/mountinfo (see "chkroot" below). Inventory of schemes by model: work-session/parallel-1111b/
# round-0013/MLB0912A/INVENTAR.md (hdsatelit-tools).
# The choice uses the same screen, same writing, and regular restart.
#
# Octagon SF8008, SF8008 MINI and the first Amiko Viper 4K (V10, machine viper4k, same board) have four image
# slots in memory: kernel in linuxkernel1-4 (mmcblk0p12-p15) and system in the userdata partition subfolder
# linuxrootfs1-4 (mmcblk0p16); V10 and Uclan Ustym 4K PRO (bootargs.bin, emmc_partitions.xml and loader identical
# to SF8008) use the same memory partition; GigaBlue UHD TRIO 4K the same (same blkdevparts in bootargs.bin, same
# emmc_partitions.xml and boot.img, but different fastboot.bin: unmeasured on a device). The loader
# reads the STARTUP file from the bootoptions partition (FAT, mmcblk0p3, mounted at /boot) at startup, next to which
# are STARTUP_1..4 (memory slots), STARTUP_5..6 (stick) and STARTUP_RECOVERY, placed by the manufacturer. Choosing
# an image = STARTUP_N copied byte by byte over STARTUP, then restart; nothing else is written (bootargs and p1-p11
# remain untouched).
#
# SAFETY (is receiver startup):
# - only one slot is written with a known format, with a valid kernel (uImage header with good CRC, as much as fits in the partition) and system
#   with sbin/init; otherwise the slot is shown with the reason or not shown at all (empty slots);
# - in memory: target emmcflash0.linuxkernelK, root and kernel are /dev/mmcblk0pN,
#   rootsubdir=linuxrootfsK. Partitions come from the names in blkdevparts,
#   with the same table as the current command line;
# - on card or USB stick, known format: boot usb0.sdaK 'root=/dev/sdaM [rootfstype=ext4] kernel=/dev/sdaK rootwait ...', without
#   rootsubdir, same blkdevparts. Linux does not distinguish between card and stick here (both are /dev/sd*), so texts say
#   "card or stick". The sda name is written in STARTUP_N, and at boot, disks can change their names. With a single sd* disk,
#   even sda, selection copies STARTUP_N as before. With multiple disks (MBT0412A, 04.12.2026: Hizqeel forum 683, airforce,
#   AS162, AS364: "cannot be selected: multiple drives connected", images on the card could no longer be booted from our
#   list, although other images boot them) the slot is also chosen: when the slot's kernel resolves root=UUID= (NewMB
#   OE-Alliance initramfs, proven with nucleuCuUuid, or the kernel booted now with /dev/.newMB-uuid) and the partition UUID
#   is unique, STARTUP receives the same line with root=UUID=<uuid> instead of root=/dev/sdXN (_radacinaStabila, _cuRadacina),
#   so the root no longer depends on disk order; otherwise exact copy, like other images, and the previous question tells
#   the user what to do if it doesn't boot (AVERTISMENT_DISCURI). PARTUUID= is not written: NewMB /init does not know
#   it and would boot slot 1 from memory. The kernel (usb0.sdaK) is read by the bootloader itself, by its name; with
#   multiple disks this remains unmeasured on a receiver;
# - with internal kernel, the system can reside on a USB ext4 partition, in linuxrootfsN;
#   target and kernel must name the same internal partition;
# - root=UUID is resolved without cache and must be unique. UUID support is proven by the slot's kernel, not by a file in
#   the chosen image: it is the currently booted kernel (with root=UUID or /dev/.newMB-uuid), or the kernel in the
#   slot's partition contains the initramfs that sets /dev/.newMB-uuid (nucleuCuUuid; disk slots of other images use the
#   common kernel from linuxkernel1, so an image booted from another memory slot does not run it);
# - another format is shown with the reason, not selected;
# - card or stick partitions are read from where the system has already mounted them; otherwise they are mounted read-only
#   (ro,noload: without replaying the ext4 journal) and unmounted immediately. Nothing is written to them;
# - old STARTUP remains in STARTUP.hds-inainte; writing: STARTUP.hds-nou, fsync, rename (os.replace) over STARTUP, sync,
#   then read back and compared; on mismatch, the old one is restored;
# - the written directory is the startup partition proven in /proc/mounts or
#   the flash root exposed by kexec, with existing initramfs and startup templates.
#
# Vu+ 4K with kexec (placed by another image; STARTUP.cpio.gz initramfs from flash root):
# - in any booted slot, including from USB, initramfs puts the entire flash root at /boot (bind or move), with STARTUP,
#   STARTUP_N, STARTUP_RECOVERY and STARTUP.cpio.gz; /proc/cmdline starts with kexec=1, has kernel= and rootsubdir= from
#   STARTUP, and root= is the found device (a root=UUID=... from STARTUP appears here as /dev/sdXN);
# - memory slots: kernel=/linuxrootfsN/zImage root=/dev/mmcblk0pX rootsubdir=linuxrootfsN; Recovery (slot 0 in
#   list): kernel=/zImage ... rootsubdir=linuxrootfs0; USB or HDD slots, N from 4:
#   kernel=<model>/linuxrootfsN/zImage root=UUID=<uuid> rootsubdir=<model>/linuxrootfsN [rootwait=40], with kernel=
#   counted from the root of the partition in root=;
# - UUID=/PARTUUID= are searched by initramfs with blkid, so such a location is chosen even with multiple disks connected; a
#   kernel or disk not found at startup leads back to Recovery, it does not leave it without an image.
# The started location is recognized by partition (resolved UUID), subfolder, and kernel, not by the text in root=.
#
# Qviart DUAL 4K UHD (machine dagsmv200, MACHINEBUILD=dual OEM=dags in command line; 0.7.5): different scheme, ONLY here.
# - The bootloader boots the slot written in the FIRST BYTE of the "flag" partition (mmcblk0p22 in blkdevparts): 0 =
#   Android (kernel in boot partition), 1-4 = Linux. Manufacturer's bootargs.bin has for each slot K its command
#   (bootcmd_enigmaK: kernel from linuxkernelK, p26-p29) and command line (bootargs_enigmaK: root=rootfs (p30),
#   rootsubdir=linuxrootfsK). The OE-Alliance image for this model reads the current slot from this byte and writes it upon
#   selection (Tools/MultiBoot.py: DUAL_BOOT_FILE = /dev/block/by-name/flag, pack("B", slot)).
# - The list is made from blkdevparts (not from STARTUP files): slots 1-4 with valid kernel and system with sbin/init
#   in rootfs/linuxrootfsK (same check as SF8008), plus Android (slot 0) when the boot partition has a valid uImage kernel.
#   The current slot is taken from the command line (rootsubdir and kernel), as with other models.
# - The choice writes A SINGLE BYTE (0-4) at the beginning of the flag partition, and nothing else: no STARTUP, no other
#   partitions. Before: the device is the flag partition itself from blkdevparts (and /dev/block/by-name/flag, if it exists,
#   leads to it), it is a block device of 1 MiB in /proc/partitions; opened without O_CREAT and without O_TRUNC; after:
#   fsync, read back and compared; on a mismatch, the old byte is put back. "No" to the restart question puts back the old byte.
#
# AX HD51 / Mut@nt HD51 and related ones with FAT boot partition (0.7.5, darog69, support 801539): GPT without blkdevparts,
# p1 boot, p2 linuxkernel + p3 linuxrootfs = location 1 (rootsubdir=linuxrootfs1), p4-p6 linuxkernel2-4 + p8 userdata =
# locations 2-4 (rootsubdir=linuxrootfsK). Files placed by hdemmc OE-Alliance class: STARTUP_LINUX_<loc>_BOXMODE_<mod> (mod
# 1 and 12 = two video memory partitions); older images put STARTUP_<loc>. As in Tools/MultiBoot.py OE-Alliance:
# location = parts[1], mod = parts[3] from rsplit("_", 3); the choice copies the location file over STARTUP. From each
# location, only one file is shown: the one with the mod from the current command line (boxmode=N), otherwise STARTUP_<loc>;
# a location that has only the other mod's file is not shown (choosing it would secretly change the memory partition).
#
# Maxytec / Novaler Multibox 4K, SE and PRO (multibox, multiboxse, multiboxpro machines; NOV0212A, 02.12.2026, MAHDI-DZ, support
# 034682: "Restart in another image" shows 0 locations): bootoptions partition (FAT, mounted at /boot) has from the manufacturer
# STARTUP_LINUX_1..8, STARTUP_ANDROID*, STARTUP_RECOVERY, STARTUP_ONCE and bootmenu.conf, and each STARTUP_LINUX_<loc>
# has TWO lines: "bootcmd=setenv bootargs $(bootargs) $(bootargs_common); mmc read 0 0x1000000 <sector> <number>; bootm
# 0x1000000; run bootcmd_fallback" and "bootargs=root=/dev/mmcblk0p23 rootsubdir=linuxrootfs<loc> rootfstype=ext4
# kernel=/dev/mmcblk0p19..22" (locations 1-4 in userdata; 5 in e2tv, with kernel from linuxkernel1; 6-8 on a USB disk, root=UUID=...
# rootwait, also with kernel from linuxkernel1). blkdevparts is not in the file (it is given by the manufacturer's bootargs)
# and is taken from the current command line. The form is recognized by content (citesteStartup), not by model: the
# location is good only if the sector in "mmc read" is indeed the beginning of the partition from kernel= (linuxkernelK
# in blkdevparts) and the number of sectors fits in it (verificaFastboot / _kernelFastboot). The choice copies the location
# file over STARTUP, like the other bootoptions schemes. Recovery uses the manufacturer's STARTUP_ONCE; Android
# remains a persistent choice from STARTUP_ANDROID, only when the boot partition has the Android header.
#
# Reading the list can mount many partitions, so the screen and web page do it on a separate thread. The choice verifies again only
# the chosen location (locations(only=...)), so it remains short on thread enigma2.
#
# The file imports nothing from enigma2 on load: PC tests give `radacina` (a fake receiver) and
# `monteaza` (mounting partitions).

import os
import errno
import json
import base64
import hashlib
import threading
import re
import stat
import struct
import subprocess
import zlib
import threading

_kexec_actualizare_lock = threading.Lock()

FISIER_STARTUP = "STARTUP"
RECOVERY = "STARTUP_RECOVERY"
O_DATA = "STARTUP_ONCE"
# Manufacturer loader (BLD5, forum 948 #3651): on receivers with a bootoptions partition (Octagon SF8008, Amiko Viper
# 4K V10, Uclan Ustym 4K PRO and other HiSilicon models with the same layout), the manufacturer sets STARTUP_RECOVERY
# with this exact text (read in SF8008 and Ustym 4K PRO reports from 18.11.2026); when booted, the receiver enters
# the loader menu (USB Multiboot Image Upgrade). The path also used by OE-Alliance boot managers on these models:
# STARTUP_RECOVERY is copied byte-by-byte to STARTUP_ONCE (single boot), STARTUP remains untouched, so the next
# boot reverts to the current image. Nothing else is written (bootargs, loader, and other partitions remain untouched).
LOC_INCARCATOR = "incarcator"
FORMA_INCARCATOR = re.compile(br"^boot to recovery menu\r?\n?$")
FORMA_RECOVERY_FASTBOOT = re.compile(
	br"bootcmd=(?:setenv vfd_msg rcvy; *)?(?:setenv notee y; *)?"
	br"setenv bootargs \$\(bootargs_common\); *mmc read 0 (0x[0-9a-fA-F]+) (0x[0-9a-fA-F]+) "
	br"(0x[0-9a-fA-F]+); *bootm (0x[0-9a-fA-F]+)\r?\n?")
FORMA_ANDROID_FASTBOOT = re.compile(
	r"(?:setenv vfd_msg andr; *)?setenv bootargs \$\(bootargs\) \$\(bootargs_common\); *"
	r"run bootcmd_android; *run bootcmd_fallback")
LOC_RECOVERY = "0"
COPIE = "STARTUP.hds-inainte"
NOU = "STARTUP.hds-nou"
ABSENT = b"HDS-FARA-STARTUP\n"
MAXIM_STARTUP = 4096
UIMAGE_MAGIC = 0x27051956
TINTA_EMMC = re.compile(r"^boot emmcflash0\.linuxkernel([1-9])$")
# GigaBlue UHD Quad 4K Pro: eight slots, target with ":" (manufacturer's boot.bin); AX HD51: slot 1 without digit
# (emmcflash0.linuxkernel, kernel in linuxkernel, system in linuxrootfs/linuxrootfs1)
TINTA_GPT_SUBDOSAR = re.compile(r"emmcflash0\.linuxkernel([1-9][0-9]?)?:?")
# STARTUP_<slot> and STARTUP_LINUX_<slot>_BOXMODE_<mode> (hdemmc OE-Alliance class, AX HD51)
NUME_STARTUP = re.compile(r"^STARTUP_([0-9]+)$", re.I)
NUME_STARTUP_MOD = re.compile(r"^STARTUP_LINUX_([0-9]+)_BOXMODE_([0-9]+)$", re.I)
# Maxytec / Novaler Multibox (see header): STARTUP_LINUX_<slot> without mode, using the manufacturer's fastboot format
NUME_STARTUP_LINUX = re.compile(r"^STARTUP_LINUX_([0-9]+)$", re.I)
FORMA_FASTBOOT = re.compile(r"bootcmd=([ -~]*)\r?\nbootargs=([ -~]*)\r?\n?")
MMC_CITIRE = re.compile(r"\bmmc read 0 0x([0-9a-fA-F]{1,8}) 0x([0-9a-fA-F]{1,8}) 0x([0-9a-fA-F]{1,8}) *;")
TINTA_FASTBOOT = "fastboot"
RADACINA_MINIMA = 64 * 1024 * 1024   # a smaller system partition cannot hold an image
MOD_CMDLINE = re.compile(r"\bboxmode=([0-9]{1,3})\b")
TINTA_DISC = re.compile(r"^usb0\.sda([1-9][0-9]*)$")
PARTITIE_SDA = re.compile(r"^/dev/sda[1-9][0-9]*$")
PARTITIE_SCOASA = re.compile(r"^/dev/((?:sd[a-z]+|mmcblk[0-9]+p)[1-9][0-9]*)$")
UUID_DISC = re.compile(r"^UUID=([0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12})$")
# PARTUUID: GPT (like a UUID) or MBR (disk signature and partition number).
PARTUUID_DISC = re.compile(r"^PARTUUID=([0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}|[0-9a-fA-F]{8}-[0-9a-fA-F]{2})$")
SUBDOSAR_DISC = re.compile(r"^linuxrootfs[1-9][0-9]*$")
# Kexec: and <model>/linuxrootfsN (slots on USB or HDD created by other images), single level, no ..
SUBDOSAR_KEXEC = re.compile(r"^(?:[A-Za-z0-9_-]+/)?linuxrootfs[1-9][0-9]*$")
LINIE = re.compile(r"^boot (\S+) '([ -&(-~]*)'\n?$")
OPTIUNI_CITIRE = "ro,noload"
# Qviart DUAL 4K ("flag" scheme, above)
FLAG_PARTITIE = "flag"
FLAG_LEGATURA = "dev/block/by-name/flag"
FLAG_MARIME = 1024 * 1024
FLAG_LOCURI = (1, 2, 3, 4)
LOC_ANDROID = 0
ANDROID = "Android"
LOC_ANDROID_SD = "android-sd"
_flagVechi = []   # [(device, previous byte)]: last choice, for back()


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


def N_(text):
	"""Marker for xgettext (--keyword=N_): text is translated at use."""
	return text


def _(text):
	try:
		import builtins
		return builtins._(text)
	except (AttributeError, ImportError, NameError):
		return text


OPRIRE_SD = N_("Oprire completă")
NOTA_ANDROID_SD = N_("Pentru Android, scoate cardul SD numai după oprirea completă a receptorului. Pentru HD Satelit, pune cardul la loc cât receptorul este oprit.")
INTREBARE_ANDROID_SD = N_("Oprești receptorul? După oprirea completă, scoate cardul SD și pornește receptorul pentru Android.")
NOTA_ANDROID_GT = N_("Android rămâne selectat pe stick. Pentru a reveni, alege HD Satelit din meniul de pornire.")
TITLU = N_("Repornește în altă imagine")
NOTA = N_("Alegi imaginea și apeși OK: receptorul repornește în ea. Lista arată imaginile instalate în memoria "
	"receptorului.")
CAUT = N_("Caut imaginile instalate...")
RAND = N_("Locul %(loc)s: %(imagine)s")
RAND_ACUM = N_("Locul %(loc)s: %(imagine)s, pornită acum")
RAND_STRICAT = N_("Locul %(loc)s: %(imagine)s, nu poate porni")
RAND_STICK = N_("Pe card sau stick: %(imagine)s, pornită acum")
RAND_DISC = N_("Locul %(loc)s, pe card sau stick: %(imagine)s")
RAND_DISC_ACUM = N_("Locul %(loc)s, pe card sau stick: %(imagine)s, pornită acum")
RAND_DISC_STRICAT = N_("Locul %(loc)s, pe card sau stick: %(imagine)s, nu poate porni")
RAND_DISC_REFUZ = N_("Locul %(loc)s, pe card sau stick: %(imagine)s, nu se alege: %(motiv)s")
MOTIV_DISCURI = N_("mai multe discuri puse")
MOTIV_FORMA = N_("formă necunoscută")
MOTIV_PARTITIE = N_("partiția nu este prezentă sau UUID-ul nu este unic")
MOTIV_CITIRE = N_("nu pot citi partiția imaginii")
MOTIV_UUID = N_("suportul UUID al nucleului ales nu este dovedit")
# Slots on a disk that is not currently connected (AS561, 06.12.2026, tickets 460259 and 936993, Novaler Multibox 4K, DZ: "show 7 slots,
# delete the empty ones"; STARTUP_LINUX_6..12 with root=UUID of a removed USB disk). By default they remain visible, with the reason
# (previous behavior: the user learns the disk must be connected); with the setting enabled (YELLOW on screen, switch in web page
# /power) they no longer appear, not even in the web interface. A UUID found on two disks or a partition of a different format
# remains visible with the reason.
BUTON_ASCUNDE_FARA_DISC = N_("Ascunde locurile fără disc")
BUTON_ARATA_FARA_DISC = N_("Arată locurile fără disc")
NOTA_DISC = N_("Alegi imaginea și apeși OK: receptorul repornește în ea. Lista arată imaginile din memoria receptorului "
	"și de pe card sau stick.")
NOTA_DISCURI = N_("Sunt mai multe discuri puse în receptor, iar la pornire numele lor se pot încurca. Scoate discurile de "
	"care nu ai nevoie: lista se actualizează singură.")
PE_STICK = N_("Imaginea de acum rulează de pe card sau stick, dar nu îi găsesc locul printre cele de pornire.")
NICIUNA = N_("Nu am găsit alte imagini instalate, nici în memorie, nici pe card sau stick.")
NEVERIFICAT = N_("Nu am putut verifica pornirea multiplă. Nu se poate alege altă imagine acum.")
NOTA_O_DATA = N_("Altă imagine a cerut ca următoarea pornire să fie o singură dată în imaginea ei. Imaginea aleasă aici "
	"pornește la repornirea de după aceea.")
# Vu+ 4K with kexec: boot failed on a location other than the one in STARTUP (pornireCazuta, below)
NOTA_CAZUT_DISC = N_("La ultima pornire, discul imaginii alese (locul %(loc)s) nu a fost găsit la timp, așa că receptorul a "
	"pornit imaginea din locul %(acum)s.")
NOTA_CAZUT_DOSAR = N_("La ultima pornire, dosarul imaginii alese (locul %(loc)s) lipsea, așa că receptorul a pornit imaginea "
	"din locul %(acum)s.")
NOTA_CAZUT_ALEGE = N_("O poți alege din nou din listă.")
NOTA_CAZUT_RECOVERY_USB = N_("La ultima pornire, un disc USB avea fișierul STARTUP_RECOVERY, deci receptorul a trecut pe "
	"locul %(acum)s. Scoate fișierul sau discul, apoi alege din nou imaginea.")
INTREBARE = N_("Receptorul repornește în imaginea %s. Continui?")
# MBT0412A: a slot on a card or stick chosen with multiple disks connected (the row has "disks"); set after QUESTION, on the receiver and
# in the web interface
AVERTISMENT_DISCURI = N_("Dacă nu pornește, scoate celelalte discuri și repornește receptorul.")
BUTON = N_("Pornește")
DEJA = N_("Aceasta e imaginea pornită acum.")
PASTREAZA = N_("Keep this image selected")
PASTRATA = N_("This image remains selected. No restart is needed.")
REFUZ = N_("Imaginea din locul %s nu poate porni (lipsește nucleul sau sistemul), deci nu o aleg.")
REFUZ_DISCURI = N_("Sunt mai multe discuri puse în receptor, iar la pornire numele lor se pot încurca și receptorul n-ar "
	"mai porni. Scoate discurile de care nu ai nevoie, apoi alege din nou.")
REFUZ_FORMA = N_("Locul %s are o formă de pornire pe care nu o cunosc, deci nu îl aleg.")
REFUZ_MOTIV = N_("Locul %(loc)s nu se alege: %(motiv)s.")
NEGASIT = N_("Locul ales nu mai e în listă. Deschide din nou lista.")
EROARE = N_("Nu am putut scrie alegerea, deci receptorul rămâne în imaginea de acum.")
FARA_NUME = N_("Imagine fără nume")
RAND_INCARCATOR = N_("Pornește în încărcător")
INTREBARE_INCARCATOR = N_("Receptorul repornește o singură dată în încărcătorul producătorului (meniul în care se pun "
	"imagini de pe stick). Pornirea următoare revine singură în imaginea de acum. Continui?")
GATA_INCARCATOR = N_("Receptorul repornește în încărcător. Pornirea următoare revine în imaginea de acum.")
FARA_INCARCATOR = N_("Încărcătorul nu se poate porni de aici pe acest receptor.")
# MLB0912A, chkroot (Dinobot, Dreambox DM9x0, ET11000): the current image resides at the root of the system partition, not in a slot
RAND_RADACINA = N_("În memorie, fără loc: %(imagine)s, pornită acum")
RAND_REFUZ = N_("Locul %(loc)s: %(imagine)s, nu se alege: %(motiv)s")
MOTIV_RADACINA = N_("o imagine stă la rădăcina partiției și pornește mereu prima")
MOTIV_FARA_LOC1 = N_("partiția nu are locul 1, iar pornirea ar muta toate imaginile în el")
NOTA_RADACINA = N_("Imaginea pornită acum stă la rădăcina memoriei, nu într-un loc, iar receptorul o pornește mereu pe ea, "
	"oricare loc ai alege.")


def _log(text):
	print("[HdsPornireMultipla] %s" % text)


def _cale(radacina, rel):
	return os.path.join(radacina or "/", rel.lstrip("/"))


def _citeste(cale, maxim=65536):
	try:
		with open(cale, "rb") as f:
			return f.read(maxim)
	except (IOError, OSError):
		return None


def _text(cale, maxim=65536):
	d = _citeste(cale, maxim)
	return d.decode("utf-8", "replace") if d is not None else ""


# ------------------------------------------------------------------ command line and partitions

def parametri(text):
	"""key=value from the command line (first occurrence wins)."""
	p = {}
	for cuv in (text or "").split():
		k, semn, v = cuv.partition("=")
		if semn and k not in p:
			p[k] = v
	return p


def _mmcIntern(dispozitiv, radacina=None):
	return _blocuri().isInternalMmcPartition(dispozitiv, radacina)


def partitii(blkdevparts):
	"""blkdevparts=mmcblk0:1M(boot),...,-(userdata) -> ("mmcblk0", [(name, marime_octeti or None)])."""
	disc, semn, lista = (blkdevparts or "").partition(":")
	if not semn:
		return None, []
	rez = []
	for bucata in lista.split(","):
		m = re.match(r"^(-|\d+)([KMG]?)\(([A-Za-z0-9_]+)\)$", bucata.strip())
		if not m:
			return None, []
		if m.group(1) == "-":
			marime = None
		else:
			marime = int(m.group(1)) * {"": 1, "K": 1024, "M": 1024 * 1024, "G": 1024 * 1024 * 1024}[m.group(2)]
		rez.append((m.group(3), marime))
	return disc, rez


def dispozitivPartitie(blkdevparts, nume):
	"""(/dev/mmcblk0pN, size) for the partition named `nume`; (None, None) when missing."""
	disc, lista = partitii(blkdevparts)
	for i, (n, marime) in enumerate(lista):
		if n == nume:
			return "/dev/%sp%d" % (disc, i + 1), marime
	return None, None


def linieComanda(radacina=None):
	return _text(_cale(radacina, "proc/cmdline"), 16384).strip()


def _oaspeteXC(radacina=None):
	"""XCB1712A: the image runs as a guest in the X-CYBER XC boot chain (Components/HdsPazaModel.oaspeteXC): the XC boot
	menu selects the image, and the XCSTARTUP partition is not written from here. Without HdsPazaModel (bridge): False."""
	try:
		from Components import HdsPazaModel
	except ImportError:
		return False
	f = getattr(HdsPazaModel, "oaspeteXC", None)
	return bool(f and f(radacina))


def _stareGtMedia(radacina=None, numai=None):
	# XCB1712A: a guest in the XC chain (X-CYBER): no places and no write at all (neither bootoptions nor STARTUP)
	if _oaspeteXC(radacina):
		return {"locuri": [], "pe_stick": False, "eroare": False, "gtmedia": True, "xc": True}
	identitate = _text(_cale(radacina, "etc/hdsatelit-model"), 16384)
	# TV boxes HK1 BOX S905X3 (hk1box, AML1312A) and Mecool K5 (mecoolk5, MCK1312A): boots only from card/stick, eMMC belongs to Android; no image slots
	# and no writing at all (neither GT Media menu nor bootoptions/STARTUP). STARNET
	# Twin 4000 (starnet-twin4000, TWF1712A): the same, it starts only from the USB stick
	# X96 mini (x96mini, CTV1912A): the card slots belong to the amlx3sd boot menu and recovery of the card itself
	# HK1 RBOX R1 (hk1rboxr1, RBX2012A): one raw image (loader + system) on the eMMC or the card, no slots
	if re.search(r"(?m)^machinebuild=['\"]?(?:hk1box|mecoolk5|starnet-twin4000|x96mini|hk1rboxr1)['\"]?\s*$", identitate):
		return {"locuri": [], "pe_stick": True, "eroare": False, "gtmedia": True, "cutie_card": True}
	if not re.search(r"(?m)^machinebuild=['\"]?(?:gtcombo|gtxcombo|xcyber)['\"]?\s*$", identitate):
		return None
	from Components.HdsGtMediaBoot import stare
	return stare(radacina, numai) or {"locuri": [], "pe_stick": False, "eroare": False, "gtmedia": True}


def disponibil(radacina=None):
	"""Receiver capability: bootoptions or kexec boot already installed.
	Does not install or initialize multiboot."""
	if _dreamBoot(radacina):
		return True
	gtmedia = _stareGtMedia(radacina)
	if gtmedia is not None:
		return bool(gtmedia["locuri"])
	if _baPrezent(radacina):
		return True
	if _dual(radacina):
		return True
	dev, _m = dispozitivPartitie(parametri(linieComanda(radacina)).get("blkdevparts", ""), "bootoptions")
	if dev or _dosarKexec(radacina) or os.path.exists(_cale(radacina, "dev/block/by-name/bootoptions")):
		return True
	# MLB0912A: chkroot (Dinobot u57/u571, Dreambox DM820/DM900/DM920, ET11000): boot partition unmounted;
	# the list mounts it read-only when opened
	if chkrootBoot(radacina):
		return True
	boot = dosarBoot(radacina)
	if boot and any(_verificaNativ(citesteStartup(date), {}, radacina) for _n, _fisier, date in startupuri(boot, radacina)):
		return True
	# GigaBlue UHD Quad 4K Pro (0.7.5): the boot partition (FAT, manufacturer's STARTUP_1..8) can remain
	# unmounted; with slots named in GPT (linuxkernel1 and userdata; for AX HD51 linuxkernel and linuxrootfs) the list
	# mounts it on demand (_openBoot)
	return bool(not boot and _gptSubdosare(radacina))


# ------------------------------------------------------------------ STARTUP files

def citesteStartup(date):
	"""Bytes of a STARTUP_N -> {"target", "arguments", "p"} or None when it does not have the `boot TARGET '...'` format."""
	if date is None or len(date) > MAXIM_STARTUP:
		return None
	try:
		text = date.decode("ascii")
	except UnicodeDecodeError:
		return None
	# Some bootloaders store the boot command inside a literal setenv assignment.
	outer = re.fullmatch(r'setenv STARTUP "(boot [^"\r\n]+)"\n?', text)
	if outer:
		text = outer.group(1)
	m = LINIE.match(text)
	mmc = None
	if m:
		tinta, argumente = m.group(1), m.group(2)
	elif re.fullmatch(r"[A-Za-z0-9_./:=,+ -]+\n?", text):
		# The kexec loader reads parameters directly from STARTUP.
		tinta, argumente = "", text.strip()
	else:
		# Maxytec / Novaler Multibox: "bootcmd=..." and "bootargs=..." (header); target is just a sign (not part of another scheme)
		f = FORMA_FASTBOOT.fullmatch(text)
		if not f:
			return None
		citiri = MMC_CITIRE.findall(f.group(1))
		if len(citiri) == 1:
			mmc = tuple(int(x, 16) for x in citiri[0])
		tinta, argumente = TINTA_FASTBOOT, f.group(2).strip()
	chei = [c.split("=", 1)[0] for c in argumente.split() if "=" in c]
	sensibile = ("root", "kernel", "rootsubdir", "rootfstype", "blkdevparts",
		"userdataroot", "userdatasubdir", "initrd")
	repetate = any(chei.count(k) > 1 for k in sensibile)
	st = {"tinta": tinta, "argumente": argumente,
		"p": parametri(argumente), "repetate": repetate}
	if tinta == TINTA_FASTBOOT:
		st["forma"] = "fastboot"
		st["mmc"] = mmc      # (address, sector, number of sectors) from the single "mmc read", or None
	return st


def _subKexec(sub):
	"""linuxrootfs0 means the flash root itself (Recovery)."""
	return "" if sub in ("", "linuxrootfs0") else sub


def _parametriKexec(st, radacina=None):
	"""Installed kexec format, with the kernel kept in the image folder -> (partition from root=, subdirectory); None otherwise. kernel=
	can be written with or without / at the beginning; its path relative to the partition root: _relativeKernel."""
	if not st or st["tinta"] or st.get("repetate"):
		return None
	p = st["p"]
	sub = _subKexec(p.get("rootsubdir", ""))
	nucleu = p.get("kernel", "")
	if not sub:
		if nucleu != "/zImage":
			return None
	elif not SUBDOSAR_KEXEC.fullmatch(sub) or nucleu.lstrip("/") != sub + "/zImage":
		return None
	if p.get("rootfstype", "ext4") != "ext4" or p.get("initrd", "/STARTUP.cpio.gz").lstrip("/") != "STARTUP.cpio.gz":
		return None
	ref = p.get("root", "")
	dev = ref if _mmcIntern(ref, radacina) else _radacinaDisc(ref, radacina)
	if not dev:
		return None
	return dev, sub


def _nucleuRelativ(st):
	"""kernel= from template, calculated from the root of the partition in root= (as the initramfs reads it)."""
	return st["p"].get("kernel", "").lstrip("/")


def _aceeasiPartitie(a, b, radacina=None):
	"""Two root= references (/dev/..., UUID=..., PARTUUID=...) name the same partition."""
	if not a or not b:
		return False
	if a == b:
		return True
	da = a if _mmcIntern(a, radacina) else _radacinaDisc(a, radacina)
	db = b if _mmcIntern(b, radacina) else _radacinaDisc(b, radacina)
	return bool(da) and da == db


def _acumKexec(st, cmd, radacina=None):
	"""The template describes the current boot: same partition (the initramfs puts the found device in the command line, not the
	UUID written in STARTUP), same subdirectory and, when the command line has it, the same kernel."""
	p = st["p"]
	if _subKexec(p.get("rootsubdir", "")) != _subKexec(cmd.get("rootsubdir", "")):
		return False
	# Some initramfs do not keep kernel= in the command line exposed to the image.
	if cmd.get("kernel") and p.get("kernel", "").lstrip("/") != cmd["kernel"].lstrip("/"):
		return False
	return _aceeasiPartitie(p.get("root", ""), cmd.get("root", ""), radacina)


def _sabloane(dosar):
	"""STARTUP_<digits>, then Recovery as slot 0 (only when a true STARTUP_0 does not exist): [(slot, file, bytes)]."""
	rez = startupuri(dosar)
	if not any(n == LOC_RECOVERY for n, _f, _d in rez):
		date = _citeste(os.path.join(dosar, RECOVERY), MAXIM_STARTUP + 1)
		if date is not None:
			rez.insert(0, (LOC_RECOVERY, RECOVERY, date))
	return rez


def _dosarKexec(radacina=None):
	"""Flash root exposed by the loader at /boot, not a slot folder. Must have the kexec initramfs and at least one good
	kexec template. Proof that it is indeed the current boot root: kexec=1 in the command line (the initramfs always
	rewrites it this way and always puts the flash root at /boot), or a template describing the current boot, or booting
	directly from flash."""
	cmd = parametri(linieComanda(radacina))
	sub_curent = bool(_subKexec(cmd.get("rootsubdir", "")))
	for rand in _text(_cale(radacina, "proc/mounts")).splitlines():
		c = rand.split()
		if (len(c) < 4 or c[1] not in ("/boot", "/") or c[2] != "ext4" or "rw" not in c[3].split(",") or
			not _mmcIntern(c[0], radacina)):
			continue
		if c[1] == "/" and sub_curent:
			continue
		dosar = _cale(radacina, c[1])
		initrd = os.path.join(dosar, "STARTUP.cpio.gz")
		if os.path.islink(initrd) or _citeste(initrd, 2) != b"\x1f\x8b":
			continue
		for _n, _fisier, date in _sabloane(dosar):
			st = citesteStartup(date)
			if _parametriKexec(st, radacina) and (_acumKexec(st, cmd, radacina) or
				(cmd.get("kexec") == "1" and c[1] == "/boot") or
				(not sub_curent and cmd.get("root") == c[0] and radacinaValida(_cale(radacina, "/")))):
				return dosar
	return None


def _nucleuKexec(cale, marime_partitie=None):
	"""ARM zImage header and declared length, without executing the kernel."""
	if os.path.islink(cale) or (marime_partitie is None and not os.path.isfile(cale)):
		return False
	antet = _citeste(cale, 48)
	if not antet or len(antet) < 48:
		return False
	magie, inceput, sfarsit = struct.unpack("<III", antet[36:48])
	marime = os.path.getsize(cale) if marime_partitie is None else marime_partitie
	return magie == 0x016f2818 and 0 < sfarsit - inceput <= marime


def verificaEmmc(st, cmd):
	"""Slot K in memory, with known format and same partitions as now -> (K, kernel device, its size,
	root device, subdirectory); None otherwise."""
	if not st or st.get("repetate"):
		return None
	m = TINTA_EMMC.match("boot " + st["tinta"])
	if not m:
		return None
	k = m.group(1)
	p = st["p"]
	blk = p.get("blkdevparts", "")
	if not blk or blk != cmd.get("blkdevparts"):
		return None
	nucleu, marime = dispozitivPartitie(blk, "linuxkernel" + k)
	rad, _m = dispozitivPartitie(blk, "userdata")
	if not nucleu or not rad or p.get("kernel") != nucleu or p.get("root") != rad:
		return None
	if p.get("rootsubdir") != "linuxrootfs" + k or p.get("rootfstype", "ext4") != "ext4":
		return None
	return k, nucleu, marime, rad, p["rootsubdir"]


def _partitieDupaDispozitiv(blkdevparts, dispozitiv):
	"""(name, start in bytes, size in bytes or None) for /dev/<disk>pN from blkdevparts; None when not there."""
	disc, lista = partitii(blkdevparts)
	m = re.fullmatch(r"/dev/%sp([1-9][0-9]*)" % re.escape(disc or "-"), dispozitiv or "")
	if not m or int(m.group(1)) > len(lista):
		return None
	inceput = 0
	for nume, marime in lista[:int(m.group(1)) - 1]:
		if marime is None:
			return None
		inceput += marime
	nume, marime = lista[int(m.group(1)) - 1]
	return nume, inceput, marime


def _nucleuFastboot(st, cmd):
	"""Maxytec / Novaler format (header): the partition in kernel= is linuxkernelK in the current blkdevparts, and the
	single "mmc read" in bootcmd reads from its very beginning at most what it has -> (device, size, K); None otherwise."""
	if not st or st.get("forma") != "fastboot" or st.get("repetate") or not st.get("mmc"):
		return None
	info = _partitieDupaDispozitiv(cmd.get("blkdevparts", ""), st["p"].get("kernel", ""))
	if not info or not re.fullmatch(r"linuxkernel[1-9]", info[0]) or info[2] is None:
		return None
	_adresa, sector, numar = st["mmc"]
	if sector * 512 != info[1] or numar <= 0 or numar * 512 > info[2]:
		return None
	# size given to the kernel: how much the loader reads (number of sectors), not the whole partition
	return st["p"]["kernel"], min(numar * 512, info[2]), info[0][len("linuxkernel"):]


def verificaFastboot(st, cmd, radacina=None):
	"""Maxytec / Novaler location with system in memory: kernel after _nucleuFastboot, root= an internal partition
	from blkdevparts (not a kernel, not one smaller than RADACINA_MINIMA: userdata at 1-4 locations, e2tv at 5), rootsubdir
	linuxrootfsN, ext4 -> (K, kernel device, its size, root device, subdirectory); None otherwise. Locations with root=
	on disk (UUID) are handled by verificaDisc."""
	nucleu = _nucleuFastboot(st, cmd)
	if not nucleu:
		return None
	p = st["p"]
	if p.get("rootfstype", "ext4") != "ext4" or not SUBDOSAR_DISC.fullmatch(p.get("rootsubdir", "")):
		return None
	rad = p.get("root", "")
	info = _partitieDupaDispozitiv(cmd.get("blkdevparts", ""), rad)
	if not info or info[0].startswith("linuxkernel") or (info[2] is not None and info[2] < RADACINA_MINIMA):
		return None
	return nucleu[2], nucleu[0], nucleu[1], rad, p["rootsubdir"]


def _radacinaDisc(referinta, radacina=None):
	"""External partition named directly or via a unique UUID or PARTUUID, without cache. The current sdX name does not matter: the
	UUID and PARTUUID remain the same regardless of how the disk is named at boot."""
	if PARTITIE_SCOASA.fullmatch(referinta) and not _mmcIntern(referinta, radacina):
		return referinta
	m = UUID_DISC.fullmatch(referinta)
	cheie, fals = "UUID", "dev/uuid/"
	if not m:
		m = PARTUUID_DISC.fullmatch(referinta)
		cheie, fals = "PARTUUID", "dev/partuuid/"
	if not m:
		return ""
	valoare = m.group(1).lower()
	if radacina:
		# The fake receiver does not run tools on computer disks.
		_de, part = discuriScoase(radacina)
		gasite = ["/dev/" + n for n in part
			if _text(_cale(radacina, fals + n)).strip().lower() == valoare]
	else:
		# All devices in /proc/partitions except raw NAND views (romblock*, mtdblock*), so uniqueness is
		# judged between the same devices as before: blkid without devices also reads the end of romblock9
		# (ZGEMMA H8), where the driver gives an I/O error on every search.
		toate = _dispozitiveFaraNand()
		if not toate:
			return ""
		try:
			date = subprocess.check_output(["blkid", "-c", "/dev/null",
				"-t", cheie + "=" + valoare, "-o", "device"] + toate,
				stderr=subprocess.DEVNULL, timeout=5)
			gasite = date.decode("ascii").split()
		except (OSError, ValueError, subprocess.SubprocessError):
			return ""
	return gasite[0] if len(gasite) == 1 and PARTITIE_SCOASA.fullmatch(gasite[0]) and not _mmcIntern(gasite[0], radacina) else ""


def _dispozitiveFaraNand():
	"""/dev/<name> for everything in /proc/partitions, excluding romblock* and mtdblock* (blkid would read their end)."""
	rez = []
	for rand in _text("/proc/partitions").splitlines():
		c = rand.split()
		if len(c) == 4 and c[2].isdigit() and not re.match(r"^(?:romblock|mtdblock)[0-9]+$", c[3]):
			rez.append("/dev/" + c[3])
	return rez


def _uuidDovedit(st, cmd, radacina):
	"""The capacity belongs to the location's kernel. Evidence: (1) is the very kernel booted now, and now the root is UUID=
	or its initramfs set /dev/.newMB-uuid; (2) the kernel from the location partition itself contains the initramfs that
	sets /dev/.newMB-uuid (nucleuCuUuid). The second is for disk locations of other images, which all use the common kernel
	from linuxkernel1, when the current image runs with a different kernel (Wlad, Amiko Viper 4K V10, support 366732,
	13.11.2026: from slot 3 all 14 images on disk were refused, although they boot). PARTUUID is not proven for the initramfs
	of the locations in bootoptions (it only searches for the UUID), so such a location is shown but not selectable."""
	p = st["p"]
	if PARTUUID_DISC.fullmatch(p.get("root", "")):
		return False
	if not UUID_DISC.fullmatch(p.get("root", "")):
		return True
	if p.get("kernel") == cmd.get("kernel") and (
		bool(UUID_DISC.fullmatch(cmd.get("root", ""))) or
		os.path.exists(_cale(radacina, "dev/.newMB-uuid"))):
		return True
	nucleu = p.get("kernel", "")
	# MBT0412A: and the kernel on the card or stick of the usb0.sdaK format (kernel= is the partition from the target)
	if not PARTITIE_NUCLEU.fullmatch(nucleu) and not (nucleu and nucleu == _nucleuTinta(st)):
		return False
	return nucleuCuUuid(_cale(radacina, nucleu), _marimePartitie(nucleu, radacina))


def _uuidUnic(dev, radacina=None):
	"""UUID of the filesystem on the external `dev` partition (lowercase), only when no other partition has it (cloned
	partitions have the same UUID, and the NewMB /init then refuses to boot); "" otherwise. Read-only (blkid)."""
	if not PARTITIE_SCOASA.fullmatch(dev or ""):
		return ""
	if radacina:
		uuid = _text(_cale(radacina, "dev/uuid/" + dev[5:])).strip().lower()
	else:
		try:
			uuid = subprocess.check_output(["blkid", "-c", "/dev/null", "-s", "UUID", "-o", "value", dev],
				stderr=subprocess.DEVNULL, timeout=5).decode("ascii").strip().lower()
		except (OSError, ValueError, subprocess.SubprocessError):
			return ""
	if not UUID_DISC.fullmatch("UUID=" + uuid):
		return ""
	return uuid if _radacinaDisc("UUID=" + uuid, radacina) == dev else ""


def _radacinaStabila(cmd, nucleu, marime, dev, radacina=None):
	"""MBT0412A: "UUID=<uuid>" for a location written with the name sdXN (or mmcblkNpM), when it is proven that the location's kernel
	finds it by UUID regardless of how the disks are named at boot: the partition UUID is unique (_uuidUnic), and the kernel is the one
	booted now with root=UUID= or with /dev/.newMB-uuid, or it contains the initramfs NewMB (nucleuCuUuid) itself. "" otherwise:
	then the selection copies STARTUP_N exactly, like the other images."""
	uuid = _uuidUnic(dev, radacina)
	if not uuid or not nucleu:
		# in log: why the choice copied STARTUP_N with the disk name (blkid no response, cloned UUID or missing)
		_log("mai multe discuri, %s: fara UUID unic, deci copia exacta a locului" % dev)
		return ""
	acum = nucleu == cmd.get("kernel") and (bool(UUID_DISC.fullmatch(cmd.get("root", ""))) or
		os.path.exists(_cale(radacina, "dev/.newMB-uuid")))
	if not acum and not nucleuCuUuid(_cale(radacina, nucleu), marime):
		_log("mai multe discuri, %s: nucleul %s nu dovedeste root=UUID=, deci copia exacta a locului" % (dev, nucleu))
		return ""
	return "UUID=" + uuid


# root= as a whole parameter: at the beginning, after a space, after the quote of the `boot TARGET '...'` format or after "bootargs="
# (Maxytec / Novaler); does not catch userdataroot=
_ROOT_IN_STARTUP = re.compile(r"(?<![^ '=])root=([^ '\r\n]+)")


def _cuRadacina(date, ref):
	"""Bytes of STARTUP_N with root= changed to `ref`, the rest byte-by-byte the same; None when root= does not appear exactly
	once or when the new file is not read as the same slot (same target, same parameters except root=)."""
	try:
		text = date.decode("ascii")
	except (AttributeError, UnicodeDecodeError):
		return None
	gasite = list(_ROOT_IN_STARTUP.finditer(text))
	if len(gasite) != 1:
		return None
	m = gasite[0]
	nou = (text[:m.start(1)] + ref + text[m.end(1):]).encode("ascii")
	vechi, st = citesteStartup(date), citesteStartup(nou)
	if not vechi or not st or vechi.get("repetate") or st.get("repetate") or st["tinta"] != vechi["tinta"]:
		return None
	if st["p"].get("root") != ref:
		return None
	fara = lambda p: dict((k, v) for k, v in p.items() if k != "root")
	if fara(st["p"]) != fara(vechi["p"]):
		return None
	return nou


def verificaDisc(st, cmd, radacina=None, cuUuid=True, rezolva=None):
	"""Separate USB kernel or internal kernel with USB system in linuxrootfsN.
	Returns (kernel, root); without rootwait or with other partitions, None. `cuUuid=False`: only the form, without proof of UUID
	support (like an empty location with a known form so it is not shown, whatever the currently booted kernel)."""
	if not st or st.get("repetate"):
		return None
	rezolva = rezolva or _radacinaDisc
	p = st["p"]
	if st.get("forma") == "fastboot":
		# Maxytec / Novaler: internal kernel (linuxkernelK, _fastbootKernel) and system on disk in linuxrootfsN
		if p.get("rootfstype", "ext4") != "ext4" or "rootwait" not in st["argumente"].split():
			return None
		nucleu = _nucleuFastboot(st, cmd)
		rad = rezolva(p.get("root", ""), radacina)
		if not nucleu or not rad or not SUBDOSAR_DISC.fullmatch(p.get("rootsubdir", "")):
			return None
		return (nucleu[0], rad) if not cuUuid or _uuidDovedit(st, cmd, radacina) else None
	blk = p.get("blkdevparts", "")
	if not blk or blk != cmd.get("blkdevparts"):
		return None
	if p.get("rootfstype", "ext4") != "ext4" or "rootwait" not in st["argumente"].split():
		return None
	emmc = TINTA_EMMC.fullmatch("boot " + st["tinta"])
	if emmc:
		nucleu, _m = dispozitivPartitie(blk, "linuxkernel" + emmc.group(1))
		rad = rezolva(p.get("root", ""), radacina)
		if (not nucleu or not nucleu.startswith("/dev/mmcblk0p") or
			p.get("kernel") != nucleu or not rad):
			return None
		if not SUBDOSAR_DISC.fullmatch(p.get("rootsubdir", "")):
			return None
		if p.get("userdataroot", p["root"]) != p["root"]:
			return None
		return (nucleu, rad) if not cuUuid or _uuidDovedit(st, cmd, radacina) else None
	m = TINTA_DISC.match(st["tinta"])
	if not m:
		return None
	nucleu = "/dev/sda" + m.group(1)
	rad = p.get("root", "")
	# MBT0412A: and root=UUID= (written by another image, or by us at a choice with multiple disks): partition found by UUID
	# (unique), with the slot's kernel proven (_provenUuid; AS437 saw that the format only accepted /dev/sdaM until now)
	cu_uuid = bool(UUID_DISC.fullmatch(rad))
	if cu_uuid:
		rad = rezolva(rad, radacina)
	if p.get("kernel") != nucleu or not rad or (not cu_uuid and not PARTITIE_SDA.match(rad)) or rad == nucleu:
		return None
	if "rootsubdir" in p:
		return None
	date = p.get("userdataroot")
	if date is not None and not PARTITIE_SDA.match(date) and not UUID_DISC.fullmatch(date):
		return None
	if cu_uuid and cuUuid and not _uuidDovedit(st, cmd, radacina):
		return None
	return nucleu, rad


def discuriScoase(radacina=None):
	"""From /proc/partitions, which shows only disks with support: ([sd* disks], {partition: size in bytes}). Also includes
	mmcblkNpM partitions of cards seen as mmc (N >= 1), for slots with a different format."""
	discuri, partitii_ = [], {}
	for rand in _text(_cale(radacina, "proc/partitions")).splitlines():
		c = rand.split()
		if len(c) != 4 or not c[2].isdigit():
			continue
		if re.match(r"^sd[a-z]+$", c[3]):
			discuri.append(c[3])
		elif PARTITIE_SCOASA.match("/dev/" + c[3]) and not _mmcIntern("/dev/" + c[3], radacina):
			partitii_[c[3]] = int(c[2]) * 1024
	return sorted(discuri), partitii_


def semnDiscuri(radacina=None):
	"""Which disks are currently connected: list is rebuilt when it changes."""
	return tuple(discuriScoase(radacina)[0])


def nucleuValid(cale, marime_partitie):
	"""Kernel uImage header: magic, header CRC, size that fits in the partition."""
	antet = _citeste(cale, 64)
	if not antet or len(antet) < 64:
		return False
	magie, hcrc, _t, marime = struct.unpack(">IIII", antet[:16])
	if magie != UIMAGE_MAGIC or marime <= 0:
		return False
	if zlib.crc32(antet[:4] + b"\0\0\0\0" + antet[8:]) & 0xffffffff != hcrc:
		return False
	return marime_partitie is None or marime + 64 <= marime_partitie


# Proof of UUID support in a slot's kernel (not the currently booted one). The OE-Alliance multiboot initramfs (/init:
# resolve_root_device for root=UUID=, then mark_new_multiboot with `touch /dev/.newMB-uuid`) resides in the kernel:
# uImage -> zImage -> gzip compressed Image -> in Image cpio newc archive (gzip compressed or not). Measured on our Amiko
# Viper 4K kernel.bin (0.7.3): 14.6 MB Image, 3.6 MB gzip initramfs with 596 files. The code already believes the
# same sign for the currently booted kernel, and another image's manager writes UUID slots only after it. The sign is
# searched ONLY in the init file of a cpio archive, streams must be complete (gzip with good CRC), and any error
# means "unproven". Other compression types (xz, lzo, lz4) remain unproven: the slot is shown but not selectable.
PARTITIE_NUCLEU = re.compile(r"^/dev/mmcblk0p[1-9][0-9]*$")
SEMN_UUID = b"/dev/.newMB-uuid"
NUCLEU_MAXIM = 32 * 1024 * 1024
DECOMPRIMAT_MAXIM = 64 * 1024 * 1024
INCERCARI_GZIP = 64
INCERCARI_CPIO = 256
INTRARI_CPIO = 100000
_nucleeUuid = {}   # (path, hcrc, dcrc, size) -> True/False; choice re-verifies without decompressing again


def _gzipuri(buf, maxim=DECOMPRIMAT_MAXIM, incercari=INCERCARI_GZIP):
	"""Complete gzip streams in `buf` (each at most `maximum` bytes decompressed), in order. A false start or a cut
	stream (without end or with wrong CRC) is skipped."""
	vedere = memoryview(buf)
	i, n = 0, 0
	while n < incercari:
		i = buf.find(b"\x1f\x8b\x08", i)
		if i < 0:
			return
		n += 1
		d = zlib.decompressobj(16 + zlib.MAX_WBITS)
		try:
			iesire = d.decompress(vedere[i:], maxim)
		except zlib.error:
			iesire = None
		if iesire is not None and d.eof:
			yield iesire
			i = len(buf) - len(d.unused_data)
		else:
			i += 3


def _initCuSemn(buf):
	"""Does an archive cpio newc exist in `buf` whose init file (usual) contains SEMN_UUID?"""
	i, n = 0, 0
	while n < INCERCARI_CPIO:
		i = buf.find(b"070701", i)
		if i < 0:
			return False
		n += 1
		j = i
		for _k in range(INTRARI_CPIO):
			antet = buf[j:j + 110]
			if len(antet) < 110 or antet[:6] != b"070701" or not re.fullmatch(rb"[0-9A-Fa-f]{104}", antet[6:]):
				break
			mod, marime, nume_lung = int(antet[14:22], 16), int(antet[54:62], 16), int(antet[94:102], 16)
			if nume_lung < 1 or j + 110 + nume_lung > len(buf):
				break
			nume = buf[j + 110:j + 110 + nume_lung - 1]
			inceput = (j + 110 + nume_lung + 3) & ~3
			if inceput + marime > len(buf):
				break
			if nume == b"TRAILER!!!":
				break
			if nume.lstrip(b"./") == b"init" and mod & 0o170000 == 0o100000 and SEMN_UUID in buf[inceput:inceput + marime]:
				return True
			j = (inceput + marime + 3) & ~3
		i += 6
	return False


def _initramfsCuSemn(continut):
	"""Content of a uImage (without header): uncompressed Image, zImage with gzip Image, gzip or uncompressed initramfs."""
	if _initCuSemn(continut):
		return True
	for imagine in _gzipuri(continut):
		if _initCuSemn(imagine):
			return True
		for arhiva in _gzipuri(imagine):
			if _initCuSemn(arhiva):
				return True
	return False


def nucleuCuUuid(cale, marime_partitie):
	"""The uImage kernel from `cale` (header and CRC of good data, as much as fits in the partition) has the multiboot
	initramfs that resolves root=UUID= and sets /dev/.newMB-uuid.. The result is remembered after the header (CRCs
	and size), so the second question (selection, on the enigma2 thread) reads only the 64 bytes of the header."""
	if not marime_partitie or not nucleuValid(cale, marime_partitie):
		return False
	antet = _citeste(cale, 64)
	_magie, hcrc, _t, marime, _inc, _intr, dcrc = struct.unpack(">7I", antet[:28])
	if marime > NUCLEU_MAXIM:
		return False
	cheie = (cale, hcrc, dcrc, marime)
	if cheie in _nucleeUuid:
		return _nucleeUuid[cheie]
	date = _citeste(cale, 64 + marime)
	if not date or len(date) != 64 + marime:
		return False
	rez = False
	continut = date[64:]   # a single copy (7-8 MB on the receiver)
	del date
	if zlib.crc32(continut) & 0xffffffff == dcrc:
		try:
			rez = _initramfsCuSemn(continut)
		except (MemoryError, ValueError, zlib.error) as e:
			_log("nucleul %s: %r" % (cale, e))
	_nucleeUuid[cheie] = rez
	_log("nucleul %s: suportul UUID %s" % (cale, "dovedit (initramfs cu /dev/.newMB-uuid)" if rez else "nedovedit"))
	return rez


def radacinaValida(dosar):
	return os.path.lexists(os.path.join(dosar, "sbin", "init"))


def _cheiValori(text):
	d = {}
	for rand in text.splitlines():
		k, semn, v = rand.partition("=")
		if semn and k.strip() not in d:
			d[k.strip()] = v.strip()
	return d


def _versiuneOpkg(dosar, versiune_imagine=""):
	# Status shows installed packages; control files might be old.
	text = _text(os.path.join(dosar, "var", "lib", "opkg", "status"), 8 * 1024 * 1024)
	pachete = {}
	for strofa in re.split(r"\r?\n\s*\r?\n", text):
		campuri = {}
		for rand in strofa.splitlines():
			k, semn, v = rand.partition(":")
			if semn and not rand.startswith((" ", "\t")):
				campuri[k.lower()] = v.strip()
		nume = campuri.get("package", "")
		stare = campuri.get("status", "").split()
		if nume not in ("enigma2-hdsatelit", "enigma2") or "installed" not in stare:
			continue
		v = campuri.get("version", "").split(":")[-1]
		m = re.fullmatch(r"([0-9]{1,3}(?:\.[0-9]{1,3}){2,3})(?:[+-].*)?", v)
		if m:
			pachete[nume] = m.group(1)
	# The generic package may have an interface version different from the image's.
	return pachete.get("enigma2-hdsatelit") or versiune_imagine or pachete.get("enigma2", "")


def numeImagine(dosar):
	"""Image name and version from a root (etc/image-version, etc/issue): "HD Satelit 0.6.18"."""
	iv = _cheiValori(_text(os.path.join(dosar, "etc", "image-version")))
	info = _cheiValori(_text(os.path.join(dosar, "usr", "lib", "enigma.info")))
	info.update(_cheiValori(_text(os.path.join(dosar, "usr", "lib", "enigma.conf"))))
	info = {k: v.strip("\"'") for k, v in info.items()}
	nume = (info.get("displaydistro") or info.get("distro") or
		iv.get("imagename") or iv.get("distro") or iv.get("creator") or "")
	versiune = info.get("imgversion") or iv.get("imageversion", "")
	if info.get("imgrevision"):
		versiune = "%s.%s" % (versiune, info["imgrevision"])
	if "".join(nume.lower().split()) == "hdsatelit":
		try:
			from Components.HdsJurnalVersiuni import versiune_din_build
		except ImportError:
			from HdsJurnalVersiuni import versiune_din_build
		# Packages and image-version change on update; base metadata does not.
		versiune_fisier = versiune_din_build(iv.get("version", ""))
		for cheie in ("imageversion", "version"):
			v = iv.get(cheie, "")
			if not versiune_fisier and re.fullmatch(r"[0-9]+(?:\.[0-9]+)+", v):
				versiune_fisier = v
		nume = "HD Satelit"
		versiune = _versiuneOpkg(dosar, versiune_fisier) or _cheiValori(
			_text(os.path.join(dosar, "etc", "hdsatelit-model"))).get("version", "") or versiune
	if not versiune and re.match(r"^\d+(\.\d+)+$", iv.get("version", "")):
		versiune = iv["version"]
	if not nume:
		rand = _text(os.path.join(dosar, "etc", "issue"), 4096).strip().splitlines()
		nume = re.sub(r"\\[a-zA-Z]|%[a-z]", "", rand[0] if rand else "").strip()
	nume = re.sub(r"[^\w .,:()+-]", "", nume, flags=re.UNICODE).strip()[:40]
	if versiune and versiune not in nume:
		nume = "%s %s" % (nume, versiune[:20])
	return nume.strip() or _(FARA_NUME)


def _partitieNume(nume, radacina=None, cuBlkid=True):
	"""Internal partition with the required GPT name. A repeated name is not used. `cuBlkid=False`: only sysfs (PARTNAME),
	without blkid (capacity at interface startup, on the main thread)."""
	gasite = []
	# 0.8.0 (MNT1): also on old sysfs, without /sys/class/block (partitions under disk in /sys/block)
	B = _blocuri()
	dosar, vechi = _cale(radacina, "sys/class/block"), _cale(radacina, "sys/block")
	try:
		partitii_ = B.sysBlockNames(None, None, dosar, vechi)
	except OSError:
		partitii_ = []
	emmc = sorted(part for part in partitii_ if _mmcIntern("/dev/" + part, radacina))
	for part in emmc:
		if _cheiValori(_text(B.sysBlockPath(part, None, dosar, vechi) + "/uevent")).get("PARTNAME") == nume:
			gasite.append("/dev/" + part)
	# eMMC partitions only, given explicitly: blkid without devices also reads the end of romblock9 on NAND (ZGEMMA
	# H8: 3 lines of I/O error and ~0.5 s on the main thread at each search, 4 searches at interface startup).
	if not gasite and not radacina and emmc and cuBlkid:
		try:
			date = subprocess.check_output(["blkid", "-c", "/dev/null", "-t",
				"PARTLABEL=" + nume, "-o", "device"] + ["/dev/" + p for p in emmc],
				stderr=subprocess.DEVNULL, timeout=5)
			gasite = [dev for dev in date.decode("ascii").split()
				if _mmcIntern(dev, radacina)]
		except (OSError, ValueError, subprocess.SubprocessError):
			pass
	return gasite[0] if len(gasite) == 1 else ""


def _dispozitivBoot(radacina=None):
	dev, _m = dispozitivPartitie(parametri(linieComanda(radacina)).get("blkdevparts", ""), "bootoptions")
	if dev:
		return dev
	if os.path.exists(_cale(radacina, "dev/block/by-name/bootoptions")):
		return "/dev/block/by-name/bootoptions"
	# MLB0912A: chkroot (others / mmcblk0boot1) before the GPT name "boot": on Dinobot "boot" is the loader (1 MiB, not FAT)
	chk = chkrootBoot(radacina)
	if chk:
		return chk
	return _partitieNume("boot", radacina)


def _marimePartitie(dispozitiv, radacina=None):
	"""Size in bytes of the /dev/<name> partition from /proc/partitions, or None."""
	for rand in _text(_cale(radacina, "proc/partitions")).splitlines():
		c = rand.split()
		if len(c) == 4 and c[3] == dispozitiv[5:] and c[2].isdigit():
			return int(c[2]) * 1024
	return None


def _gptSubdosare(radacina=None):
	"""GigaBlue UHD Quad 4K Pro scheme: without blkdevparts in the command line, with GPT partitions boot, linuxkernel1
	and userdata (kernels in linuxkernelK, systems in userdata/linuxrootfsK). AX HD51: slot 1 in linuxkernel
	and linuxrootfs (no digit), slots 2-4 in linuxkernel2-4 and userdata."""
	if parametri(linieComanda(radacina)).get("blkdevparts"):
		return False
	primul = _partitieNume("linuxkernel1", radacina) or (
		_partitieNume("linuxkernel", radacina) and _partitieNume("linuxrootfs", radacina))
	separate = _partitieNume("kernel1", radacina) and _partitieNume("rootfs1", radacina)
	return bool(_partitieNume("boot", radacina) and ((primul and _partitieNume("userdata", radacina)) or separate))


def verificaGptSubdosar(st, cmd, radacina=None):
	"""Slot K of the GigaBlue UHD Quad 4K Pro scheme (boot.bin from manufacturer's initrd_gbquad4kpro_20260508r0, and
	command line of a real Quad 4K Pro): `boot emmcflash0.linuxkernelK: 'root=/dev/mmcblk0p13
	rootsubdir=linuxrootfsK kernel=/dev/mmcblk0p<K+3> rootwait rw ...'`, with ":" after the target and no blkdevparts.
	Kernel and root are verified by GPT name (linuxkernelK, userdata), not by numbers. -> (K, kernel, size, root,
	subdirectory) or None.
	AX HD51 (hdemmc OE-Alliance class): slot 1 is `boot emmcflash0.linuxkernel 'root=/dev/mmcblk0p3
	rootsubdir=linuxrootfs1 kernel=/dev/mmcblk0p2 ...'`, so target without digit = slot 1, with kernel in GPT partition
	linuxkernel and system in GPT partition linuxrootfs (not in userdata)."""
	if not st or st.get("repetate"):
		return None
	p = st["p"]
	if p.get("blkdevparts") or cmd.get("blkdevparts"):
		return None
	m = TINTA_GPT_SUBDOSAR.fullmatch(st["tinta"])
	if not m or p.get("rootfstype", "ext4") != "ext4":
		return None
	k = m.group(1) or "1"
	if p.get("rootsubdir") != "linuxrootfs" + k:
		return None
	if m.group(1):
		nucleu, rad = _partitieNume("linuxkernel" + k, radacina), _partitieNume("userdata", radacina)
	else:
		nucleu, rad = _partitieNume("linuxkernel", radacina), _partitieNume("linuxrootfs", radacina)
	if not nucleu or not rad or p.get("kernel") != nucleu or p.get("root") != rad:
		return None
	marime = _marimePartitie(nucleu, radacina)
	return (k, nucleu, marime, rad, p["rootsubdir"]) if marime else None


def locGptPornit(cmdline, radacina=None):
	"""Read-only confirmation of the running subdirectory slot against unique GPT partition names."""
	campuri = [v.split("=", 1) for v in (cmdline or "").split() if "=" in v]
	if any(sum(k == c for k, _v in campuri) > 1 for c in ("root", "kernel", "rootsubdir", "rootfstype", "kexec")):
		return None
	p = dict(campuri)
	if p.get("kexec") == "1" or p.get("blkdevparts"):
		return None
	m = re.fullmatch(r"linuxrootfs([1-8])", p.get("rootsubdir", ""))
	if not m:
		return None
	k = m.group(1)
	for tinta in (["emmcflash0.linuxkernel" + k + ":", "emmcflash0.linuxkernel"] if k == "1" else
			["emmcflash0.linuxkernel" + k + ":"]):
		loc = verificaGptSubdosar({"tinta": tinta, "p": p}, p, radacina or "/")
		if loc:
			return loc
	return None


# ------------------------------------------------------------------ chkroot (MLB0912A, 09.12.2026)
# Amiko Viper 4K V20/V30/V40, Protek 4K X2 and other Dinobot boards u57/u571 (AS819, support 590023: on V40 the menu was
# missing), Dreambox DM820/DM900/DM920 and Galaxy Innovations ET11000. OE-Alliance "chkrootmb" scheme: the manufacturer's
# loader ALWAYS boots the same kernel (Dinobot: "kernel" partition, p9), and the initramfs from the kernel
# (initramfs-chkroot / chkroot-multiboot) chooses the system:
# - boot partition is vfat: on Dinobot the partition named "others" (or "startup") in blkdevparts / GPT, with label CHKROOT
#   (on V40 p11, 166 MB; on V20 without remaining RAM it may be missing entirely, so it is requested in /proc/partitions and
#   with the FAT boot sector); "other2" and Dreambox DM820/DM7080/DM900/DM920, ET11000 (and relatives) use the hardware
#   partition mmcblk0boot1 of the eMMC memory (the initramfs sets force_ro=0 at every boot);
# - STARTUP_N has only parameters, without "boot TARGET": `kernel=/dev/mmcblk0p9 root=/dev/mmcblk0p10 rootsubdir=linuxrootfsN`
#   (ticket 590023). The initramfs reads only root=, rootsubdir=, rootfstype= from STARTUP; kernel= does not matter;
# - Booting: with rootsubdir in STARTUP and without the linuxrootfs1 folder, it moves the partition root to linuxrootfs1 itself; with
#   an image at the partition root (sbin/ldconfig present), it boots that, regardless of STARTUP; otherwise, it boots
#   rootsubdir if it has sbin/ldconfig, otherwise the first valid linuxrootfs1..20, and writes the booted location file to STARTUP;
# - /proc/cmdline remains the bootloader's (root=/dev/mmcblk0p10, no rootsubdir): the current location is visible ONLY from
#   /proc/self/mountinfo, the "root" field of the / mount (/linuxrootfsN), as set by initramfs with mount --bind. The
# choice: STARTUP_N copied byte-by-byte over STARTUP, like in other schemes; nothing else. A valid location = its folder has
# etc, sbin/ldconfig (what initramfs looks for) and sbin/init. With the current image at the partition root and linuxrootfs1
# already there, initramfs would boot that one too: other locations are shown with the reason, without a choice.
CHKROOT_NUME = ("others", "startup")
CHKROOT_BOOT1 = "/dev/mmcblk0boot1"
CHKROOT_BOOT1_RO = "sys/block/mmcblk0boot1/force_ro"
# Machines where the OE-A initramfs looks for STARTUP on mmcblk0boot1 (OE-A selector: model dm820|dm7080|dm900|dm920,
# boxtype beyonwizu4|et11000|sf4008); our machine names in /etc/hdsatelit-model
CHKROOT_BOOT1_MASINI = ("dm820", "dm7080", "dm900", "dm920", "et1x000", "et11000", "beyonwizu4", "sf4008")
CHKROOT_SUBDOSAR = re.compile(r"^linuxrootfs([1-9][0-9]?)$")
CHKROOT_VALID = ("sbin/ldconfig", "sbin/init")
FEL_CHKROOT = "chkroot"
SECTOR_FAT = 512


def _inPartitii(dispozitiv, radacina=None):
	"""The device /dev/<name> appears in /proc/partitions (not just named in blkdevparts)."""
	nume = (dispozitiv or "")[5:]
	return bool(nume) and any(len(c) == 4 and c[3] == nume and c[2].isdigit()
		for c in (rand.split() for rand in _text(_cale(radacina, "proc/partitions")).splitlines()))


def _sectorFat(cale):
	"""The first sector belongs to a FAT filesystem (55 AA signature and FAT12/16/32 in header). Read-only, 512 bytes."""
	d = _citeste(cale, SECTOR_FAT)
	if not d or len(d) < SECTOR_FAT or d[510:512] != b"\x55\xaa":
		return False
	return d[54:59] in (b"FAT12", b"FAT16", b"FAT  ") or d[82:87] == b"FAT32"


def _masiniReceptor(radacina=None):
	"""Receiver name: machine= and machinebuild= from /etc/hdsatelit-model, /proc/stb/info/model and boxtype."""
	reguli = _cheiValori(_text(_cale(radacina, "etc/hdsatelit-model")))
	nume = {reguli.get("machine", ""), reguli.get("machinebuild", "")}
	for rel in ("proc/stb/info/model", "proc/stb/info/boxtype"):
		nume.update(_text(_cale(radacina, rel), 256).split())
	return set(n.strip().lower() for n in nume if n.strip())


def chkrootBoot(radacina=None):
	"""The chkroot boot partition device (see above) or "": others/startup (blkdevparts or PARTNAME from sysfs), other2
	or machines with mmcblk0boot1. Only /proc, sysfs and the first sector: nothing mounted, no blkid (runs at
	interface startup too). Never when booting via kexec."""
	cmd = parametri(linieComanda(radacina))
	if cmd.get("kexec") == "1":
		return ""
	for nume in CHKROOT_NUME:
		dev, _m = dispozitivPartitie(cmd.get("blkdevparts", ""), nume)
		dev = dev or _partitieNume(nume, radacina, cuBlkid=False)
		if dev and _inPartitii(dev, radacina) and _sectorFat(_cale(radacina, dev)):
			return dev
	boot1 = bool(_partitieNume("other2", radacina, cuBlkid=False)) or bool(_masiniReceptor(radacina) & set(CHKROOT_BOOT1_MASINI))
	if boot1 and _inPartitii(CHKROOT_BOOT1, radacina) and _sectorFat(_cale(radacina, CHKROOT_BOOT1)):
		return CHKROOT_BOOT1
	return ""


def _radacinaChkroot(ref, radacina=None):
	"""The partition from root= of a STARTUP_N chkroot: internal (mmcblk0pN from /proc/partitions, at least RADACINA_MINIMA,
	not the boot partition) or from disk ONLY with UUID= (unique, no cache): the initramfs skips moving to linuxrootfs1 only at
	UUID=, and its mount does not know PARTUUID=; "" otherwise."""
	if _mmcIntern(ref, radacina):
		marime = _marimePartitie(ref, radacina)
		if not marime or marime < RADACINA_MINIMA or ref == chkrootBoot(radacina):
			return ""
		return ref
	return _radacinaDisc(ref, radacina) if UUID_DISC.fullmatch(ref or "") else ""


def verificaChkroot(st, cmd, radacina=None):
	"""Location K of the chkroot scheme -> (K, kernel, None, root, linuxrootfsK); None otherwise. Only on a receiver with
	a chkroot boot partition (chkrootBoot), only the form with empty parameters (no "boot TARGET", no bootcmd), root=
	systems partition, rootsubdir=linuxrootfsK, ext4. kernel= (which initramfs doesn't use) can be missing; when present,
	it must be an internal partition (not a zImage path, as in kexec). The kernel is the common one, already booted, so its
	header is not checked."""
	if not st or st.get("repetate") or st["tinta"] or st.get("forma"):
		return None
	p = st["p"]
	m = CHKROOT_SUBDOSAR.fullmatch(p.get("rootsubdir", ""))
	if not m or p.get("rootfstype", "ext4") != "ext4" or "initrd" in p:
		return None
	nucleu = p.get("kernel", "")
	if nucleu and not (PARTITIE_NUCLEU.fullmatch(nucleu) and _mmcIntern(nucleu, radacina)):
		return None
	if not chkrootBoot(radacina):
		return None
	rad = _radacinaChkroot(p.get("root", ""), radacina)
	if not rad or rad == nucleu:
		return None
	if not nucleu:
		nucleu, _m = dispozitivPartitie(cmd.get("blkdevparts", ""), "kernel")
		nucleu = nucleu or ""
	return m.group(1), nucleu, None, rad, p["rootsubdir"]


def montareRadacina(radacina=None):
	"""(device, root field) of the / mount from /proc/self/mountinfo: ("/dev/mmcblk0p10", "/linuxrootfs1") when the chkroot
	initramfs has booted a location, ("/dev/mmcblk0p10", "/") when the image is at the partition root; ("", "") when it cannot
	be read. After switch_root, mountinfo starts with the initial root ("rootfs", below the real one): the LAST mount on / is
	taken, excluding rootfs (MLB0912A review; that's how mountinfo looks on ZGEMMA H8, also with initramfs)."""
	dev, sub, numar = "", "", ""
	for rand in _text(_cale(radacina, "proc/self/mountinfo")).splitlines():
		parti = rand.split(" - ", 1)
		if len(parti) != 2:
			continue
		a, b = parti[0].split(), parti[1].split()
		if len(a) >= 5 and len(b) >= 2 and a[4] == "/" and b[0] != "rootfs":
			dev, sub, numar = b[1], a[3].replace("\\040", " "), a[2]
	# The kernel can expose /dev/root instead of the partition name. Match the
	# final mount by major:minor, since cmdline may refer to an earlier root.
	if dev == "/dev/root":
		for rand in _text(_cale(radacina, "proc/partitions")).splitlines():
			c = rand.split()
			if len(c) == 4 and c[2].isdigit() and c[0] + ":" + c[1] == numar:
				dev = "/dev/" + c[3]
				break
	return dev, sub


def _verificaNativ(st, cmd, radacina=None):
	"""Existing bootoptions scheme, kernelN/rootfsN named in GPT, linuxkernelK with userdata/linuxrootfsK named in
	GPT (GigaBlue UHD Quad 4K Pro) or chkroot (MLB0912A, above)."""
	emmc = verificaEmmc(st, cmd)
	if emmc:
		return emmc
	chk = verificaChkroot(st, cmd, radacina)
	if chk:
		return chk
	gpt = verificaGptSubdosar(st, cmd, radacina)
	if gpt:
		return gpt
	fastboot = verificaFastboot(st, cmd, radacina)
	if fastboot:
		return fastboot
	if not st or st.get("repetate") or st["p"].get("rootsubdir"):
		return None
	m = re.fullmatch(r"emmcflash0\.kernel([1-9][0-9]*):?", st["tinta"])
	if not m or st["p"].get("rootfstype", "ext4") != "ext4":
		return None
	n = m.group(1)
	nucleu, rad = _partitieNume("kernel" + n, radacina), _partitieNume("rootfs" + n, radacina)
	if not nucleu or not rad or st["p"].get("root") != rad or st["p"].get("kernel", nucleu) != nucleu:
		return None
	marime = _marimePartitie(nucleu, radacina)
	return (n, nucleu, marime, rad, "") if marime else None


def dosarBoot(radacina=None):
	"""Mount point of the bootoptions partition from /proc/mounts (vfat, rw), with root; None when not mounted."""
	dream = _dreamBoot(radacina)
	if dream:
		return dream
	dev = _dispozitivBoot(radacina)
	if not dev:
		return None
	tinta = os.path.realpath(_cale(radacina, dev))
	for rand in _text(_cale(radacina, "proc/mounts")).splitlines():
		c = rand.split()
		if len(c) < 4 or c[2] != "vfat" or "rw" not in c[3].split(","):
			continue
		if c[0] == dev or os.path.realpath(_cale(radacina, c[0])) == tinta:
			return _cale(radacina, c[1])
	return None


def _monteazaReal(dispozitiv, fel, optiuni=None):
	"""Mount in a /tmp folder -> (folder, unmount) or (None, None). No options, simple mount (a second mount of
	p16 with -o ro gives EBUSY on kernel 4.4, when p16 is already mounted)."""
	import tempfile
	d = tempfile.mkdtemp(prefix="hds-pornire-", dir="/tmp")
	cerere = ["mount", "-t", fel] + (["-o", optiuni] if optiuni else []) + [dispozitiv, d]
	try:
		cod = subprocess.call(cerere, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
	except OSError:
		cod = -1
	if cod != 0:
		os.rmdir(d)
		return None, None

	def demonteaza():
		subprocess.call(["umount", d], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
		try:
			os.rmdir(d)
		except OSError:
			pass
	return d, demonteaza


def _boot1Scriere(radacina=None):
	"""mmcblk0boot1 (chkroot on Dreambox DM9x0, ET11000): force_ro must be 0 for the partition to be writable.
	Initramfs sets it at every boot; if it remained 1, we set it to 0, as the scheme does. True when writable."""
	cale = _cale(radacina, CHKROOT_BOOT1_RO)
	if _text(cale, 16).strip() == "0":
		return True
	try:
		with open(cale, "w") as f:
			f.write("0\n")
	except (IOError, OSError) as e:
		_log("mmcblk0boot1 force_ro: %r" % (e,))
		return False
	return _text(cale, 16).strip() == "0"


def _deschideBoot(radacina, monteaza, numaiCitire=False):
	"""(bootoptions folder, unmounts or None); (None, None) when it cannot be proven. `numaiCitire`: list; the chkroot
	partition (not mounted by the system) is then mounted ro, so that reading the list does not write anything to it (vfat
	mounted rw marks its boot sector)."""
	# XCB1712A: on the X-CYBER guest, XCSTARTUP belongs to the XC boot menu: neither mounted nor written from here
	if _oaspeteXC(radacina):
		_log("oaspete in lantul XC (X-CYBER): partitia de pornire nu se deschide")
		return None, None
	d = dosarBoot(radacina) or _dosarKexec(radacina)
	if not d and numaiCitire:
		# GHS2812A: the kernel turns a FAT partition with errors read only (errors=remount-ro). A second mount is then refused
		# (EBUSY) and the list came out empty, so what the system has mounted is read as it is.
		d = _dosarBootMontat(radacina)
		if d and os.path.basename(d).startswith("hds-pornire-"):
			d = None		# the mount of another thread (TV and web at once), which takes it away when it is done
	if d:
		return d, None
	chk = chkrootBoot(radacina)
	if chk:
		if chk == CHKROOT_BOOT1 and not numaiCitire and not _boot1Scriere(radacina):
			return None, None
		if radacina and monteaza is None:
			return None, None
		dispozitiv = _cale(radacina, chk) if radacina else chk
		return (monteaza or _monteazaReal)(dispozitiv, "vfat", "ro" if numaiCitire else None)
	if radacina:
		return None, None
	dev = _dispozitivBoot()
	if not dev:
		return None, None
	return (monteaza or _monteazaReal)(dev, "vfat")


def modPornire(radacina=None):
	"""Memory mode from the current command line (hd51_4.boxmode=N on AX HD51) or "" when absent."""
	m = MOD_CMDLINE.search(linieComanda(radacina))
	return str(int(m.group(1))) if m else ""


def _bootNecitit(dosar):
	"""The folder of the boot files, or every one of them, gives a read error: nothing is known about the other images."""
	try:
		nume = [n for n in os.listdir(dosar) if NUME_STARTUP.match(n) or NUME_STARTUP_MOD.match(n) or NUME_STARTUP_LINUX.match(n)]
	except OSError:
		return True
	return bool(nume) and all(_citeste(os.path.join(dosar, n), 1) is None for n in nume)


def startupuri(dosar, radacina=None):
	"""[(N, filename, bytes)], one file for each location N, in numerical order: STARTUP_<N> or STARTUP_LINUX_<N>_BOXMODE_<mode>
	(AX HD51). With mode-specific files: the one with the mode from the current command line (no boxmode in
	command line: mode 1, the factory one); otherwise STARTUP_<N>; a location with only another mode is excluded.
	STARTUP_LINUX_<N> without mode (Maxytec / Novaler Multibox, see header) only for a location without the two above.
	STARTUP_RECOVERY, STARTUP_ONCE, STARTUP_ANDROID and names with DISABLE are not locations."""
	try:
		nume = os.listdir(dosar)
	except OSError:
		return []
	mod = None
	simple, pe_mod, linux, cu_mod = {}, {}, {}, set()
	for n in nume:
		if "DISABLE" in n.upper():
			continue
		m = NUME_STARTUP.match(n)
		if m:
			simple.setdefault(str(int(m.group(1))), n)
			continue
		m = NUME_STARTUP_MOD.match(n)
		if m:
			cu_mod.add(str(int(m.group(1))))
			if mod is None:
				mod = modPornire(radacina) or "1"
			if str(int(m.group(2))) == mod:
				pe_mod.setdefault(str(int(m.group(1))), n)
			continue
		m = NUME_STARTUP_LINUX.match(n)
		if m:
			linux.setdefault(str(int(m.group(1))), n)
	# A location with mode-specific files (AX HD51) does not take STARTUP_LINUX_<N> without mode: the location with only another mode remains hidden
	for loc in cu_mod:
		linux.pop(loc, None)
	rez = []
	for loc in set(simple) | set(pe_mod) | set(linux):
		n = pe_mod.get(loc) or simple.get(loc) or linux[loc]
		date = _citeste(os.path.join(dosar, n), MAXIM_STARTUP + 1)
		if date is not None:
			rez.append((loc, n, date))
	rez.sort(key=lambda x: int(x[0]))
	return rez


# ------------------------------------------------------------------ currently booted location, compared to
# STARTUP_N. Another image's tool can leave a mixed pair in STARTUP: the kernel of one location and the system of another (Octagon
# SF8008 with 11 locations on stick, boot reports 761249 and 486541: target usb0.sda3 and kernel=/dev/sda3 of STARTUP_6
# with root=/dev/sda10 of STARTUP_9; choose() from here copies STARTUP_N byte by byte). When the other location's kernel can
# boot our image, writing the image to the current location would put our kernel over the other location's kernel.
# startupuriCitite reads ONLY STARTUP_N files, from the mounted boot partition (ro or rw) or mounted now only for reading (ro)
# and unmounted immediately; it writes nothing and does not call locations() (that one mounts the location partitions and writes the
# list log). locPornit tells, only from data, which location the current kernel and system are from.

def _dosarBootMontat(radacina=None):
	"""Mount point of the boot partition (vfat), mounted rw or ro; None when not mounted."""
	dream = _dreamBoot(radacina)
	if dream:
		return dream
	dev = _dispozitivBoot(radacina)
	if not dev:
		return None
	tinta = os.path.realpath(_cale(radacina, dev))
	for rand in _text(_cale(radacina, "proc/mounts")).splitlines():
		c = rand.split()
		if len(c) < 3 or c[2] != "vfat":
			continue
		if c[0] == dev or os.path.realpath(_cale(radacina, c[0])) == tinta:
			return _cale(radacina, c[1].replace("\\040", " "))
	return None


def startupuriCitite(radacina=None, monteaza=None):
	"""[(N, filename, bytes)] STARTUP_N from the boot partition (startups), READ ONLY; None when the partition cannot
	be read. Unmounted: mounted as ro (`mount(device, "vfat", "ro")`) and unmounted immediately."""
	boot, demonteaza = _dosarBootMontat(radacina), None
	if not boot:
		if radacina:
			return None
		dev = _dispozitivBoot()
		if not dev:
			return None
		boot, demonteaza = (monteaza or _monteazaReal)(dev, "vfat", "ro")
		if not boot:
			return None
	try:
		try:
			os.listdir(boot)
		except OSError:
			return None
		return startupuri(boot, radacina)
	finally:
		if demonteaza:
			demonteaza()


def _nucleuTinta(st):
	"""The partition from which the bootloader takes the kernel of a location on a stick (usb0.sdaK target -> /dev/sdaK); "" for other targets."""
	m = TINTA_DISC.match(st["tinta"])
	return "/dev/sda" + m.group(1) if m else ""


def locPornit(cmd, fisiere, radacina=None):
	"""Where the kernel and system are currently booted from. `cmd`: command line parameters (parameters()), `fisiere`:
	startupuriCitite(). -> {"kernel": [N, ...] locations using the partition from kernel= (via target usb0.sdaK or via kernel=),
	"system": [N, ...] locations with the same root= and rootsubdir=, "location": the booted location or "" (all locations referencing
	the current kernel or system have the exact current pair, without another target), "mixed": True when the kernel belongs to one
	location and the system to another single location, "fara_forma": [N, ...] skipped ones}. Windows line endings and trailing spaces do
	not matter here (only the kernel and system are searched); STARTUP_N with duplicate keys or without the `boot TARGET '...'` format are skipped and
	named in fara_forma."""
	nucleu_acum, rad_acum, sub_acum = cmd.get("kernel", ""), cmd.get("root", ""), cmd.get("rootsubdir", "")
	nucleu, sistem, perechi, fara_forma = [], [], [], []
	for n, _nume, date in fisiere or ():
		st = citesteStartup((date or b"").replace(b"\r", b"").rstrip() + b"\n")
		if not st or st.get("repetate"):
			fara_forma.append(n)
			continue
		p, incarcat = st["p"], _nucleuTinta(st)
		are_nucleu = bool(nucleu_acum) and nucleu_acum in (p.get("kernel"), incarcat)
		# MBT0412A: booted with root=UUID= (choice with multiple disks) from a STARTUP_N written with the disk name:
		# same partition (blkid, read-only), not the same text
		radacina_loc = p.get("root", "")
		acelasi = radacina_loc == rad_acum or (bool(radacina_loc) and
			bool(re.match(r"^(?:PART)?UUID=", rad_acum) or re.match(r"^(?:PART)?UUID=", radacina_loc)) and
			_aceeasiPartitie(radacina_loc, rad_acum, radacina))
		are_sistem = bool(rad_acum) and acelasi and p.get("rootsubdir", "") == sub_acum
		if are_nucleu:
			nucleu.append(n)
		if are_sistem:
			sistem.append(n)
		if are_nucleu and are_sistem and p.get("kernel") == nucleu_acum and incarcat in ("", nucleu_acum):
			perechi.append(n)
	bun = bool(perechi) and set(nucleu) == set(perechi) and set(sistem) == set(perechi)
	return {"nucleu": nucleu, "sistem": sistem, "loc": perechi[0] if bun else "",
		"amestec": not bun and len(nucleu) == 1 and len(sistem) == 1 and nucleu != sistem, "fara_forma": fara_forma}


# ------------------------------------------------------------------ list of locations

def _montateInfo(text, radacina, sub):
	"""{device: folder} from /proc/self/mountinfo: only mounts showing the whole partition (root field is "/"). 0.7.7
	(UPD, Wlad, forum 948 #2639, Viper 4K V10): since 0.7.5 /media/hdd, /media/usb.. are bind mounts (c03fa5342,
	Harddisk.bindName), not links. Booted from a disk location (root=UUID, rootsubdir=linuxrootfsN), the booted image disk
	is mounted only as / (location subfolder), and /media/hdd becomes a bind of /: in /proc/mounts it still appears as
	/dev/sdc1, but shows only linuxrootfsN. Taken as the whole partition, all disk locations were counted as empty and
	hidden ("Multiboot no longer sees the stick"). Such a bind is skipped, and the partition is mounted as before 0.7.4."""
	rez = {}
	for rand in text.splitlines():
		parti = rand.split(" - ", 1)
		if len(parti) != 2:
			continue
		a, b = parti[0].split(), parti[1].split()
		if len(a) < 5 or len(b) < 2 or b[0] != "ext4":
			continue
		punct = a[4].replace("\\040", " ")
		if a[3] != "/" or (punct == "/" and sub):
			continue
		if b[1] not in rez:
			rez[b[1]] = _cale(radacina, punct)
	return rez


def _montate(radacina):
	"""{device: folder} from /proc/self/mountinfo (only whole partition mounts, _mountedInfo) or, without it, from
	/proc/mounts, with root."""
	rez = {}
	sub = parametri(linieComanda(radacina)).get("rootsubdir", "") not in ("", "linuxrootfs0")
	info = _text(_cale(radacina, "proc/self/mountinfo"))
	if info.strip():
		return _montateInfo(info, radacina, sub)
	for rand in _text(_cale(radacina, "proc/mounts")).splitlines():
		c = rand.split()
		if len(c) < 4 or c[2] != "ext4" or (c[1] == "/" and sub):
			continue
		if c[0] not in rez:
			rez[c[0]] = _cale(radacina, c[1].replace("\\040", " "))
	return rez


def _dispozitiveMontate(radacina):
	"""All devices from /proc/mounts, and the one of the / root when it is only a subfolder of the partition."""
	return set(rand.split()[0] for rand in _text(_cale(radacina, "proc/mounts")).splitlines() if rand.split())


def _deschideDisc(dispozitiv, montate, radacina, monteaza, oriunde=()):
	"""Folder of a partition on a card or stick: where the system mounted it or mounted now only for reading -> (folder,
	unmount or None); (None, None) when it cannot be mounted. A partition already mounted elsewhere (e.g., the /
	root of the image booted from USB, which is just its subfolder) is mounted simply, without options: a second
	ro mount of a partition mounted rw gives EBUSY on 4.x kernels."""
	if dispozitiv in montate:
		return montate[dispozitiv], None
	optiuni = None if dispozitiv in oriunde else OPTIUNI_CITIRE
	return (monteaza or _monteazaReal)(_cale(radacina, dispozitiv) if radacina else dispozitiv, "ext4", optiuni)


def _rand(n, nume_fisier, date, imagine, acum=False, alegere=False, strica=False, motiv=""):
	return {"loc": n, "fel": "stick", "imagine": imagine, "acum": acum, "alegere": alegere, "strica": strica, "motiv": motiv,
		"fisier": nume_fisier, "date": date}


def sablonFabrica(n):
	"""(target, root) from the factory template for the location on card or stick `n`, or None. The factory puts STARTUP_5 and
	onwards on the receiver with two partitions per location, kernel and root: 5 -> sda1/sda2, 6 -> sda3/sda4, 7 ->
	sda5/sda6 ... 24 -> sda39/sda40 (AS388, ustym4kpro 0.8.0: templates 7-24 from 05.11.2025 looked like unnamed images on
	a card with a single NTFS partition). A location with its partitions present is read like any other location."""
	try:
		k = int(n)
	except (TypeError, ValueError):
		return None
	if not 5 <= k <= 99:
		return None
	return ("usb0.sda%d" % (2 * k - 9), "/dev/sda%d" % (2 * k - 8))


def setareAscundeFaraDisc():
	"""Setting "Hide locations without disk" (config.misc.hds_pornire_ascunde_fara_disc, No by default)."""
	from Components.config import config, ConfigYesNo
	if not hasattr(config.misc, "hds_pornire_ascunde_fara_disc"):
		config.misc.hds_pornire_ascunde_fara_disc = ConfigYesNo(default=False)
	return config.misc.hds_pornire_ascunde_fara_disc


def ascundeFaraDisc():
	"""The setting above; False when enigma2 config is missing (PC tests, command line tools)."""
	try:
		return bool(setareAscundeFaraDisc().value)
	except Exception:
		return False


def schimbaAscundeFaraDisc(valoare):
	"""Sets the setting (YELLOW screen, /power web page) and saves it to settings. -> new value."""
	s = setareAscundeFaraDisc()
	s.value = bool(valoare)
	s.save()
	from Components.config import configfile
	configfile.save()
	print("[HdsPornireMultipla] ascunde locurile fara disc: %s" % s.value)
	return s.value


def _discLipsa(ref, partitii_, radacina=None):
	"""The location disk is not present at all: the partition /dev/sdXN (or card) named directly is missing from
	/proc/partitions, or no device has the UUID / PARTUUID from root=. Two disks with the same UUID or a failed read: False."""
	if PARTITIE_SCOASA.fullmatch(ref or ""):
		return ref[5:] not in partitii_
	m = UUID_DISC.fullmatch(ref or "")
	cheie, fals = "UUID", "dev/uuid/"
	if not m:
		m = PARTUUID_DISC.fullmatch(ref or "")
		cheie, fals = "PARTUUID", "dev/partuuid/"
	if not m:
		return False
	valoare = m.group(1).lower()
	if radacina:
		_de, part = discuriScoase(radacina)
		return not any(_text(_cale(radacina, fals + x)).strip().lower() == valoare for x in part)
	toate = _dispozitiveFaraNand()
	if not toate:
		return True
	try:
		iesire = subprocess.run(["blkid", "-c", "/dev/null", "-t", cheie + "=" + valoare, "-o", "device"] + toate,
			stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=5)
	except (OSError, ValueError, subprocess.SubprocessError):
		return False
	# blkid: 0 = found, 2 = no device with the requested label; otherwise (an error) leaves the location shown
	return iesire.returncode == 2 and not iesire.stdout.strip()


def _locDisc(n, nume_fisier, date, st, cmd, discuri, partitii_, montate, radacina, monteaza, oriunde=None, ascunse=None,
		rezolva=None, lipseste=None):
	"""Row of a location not in memory (card, stick, or unknown format); None when the location is empty or its disk is not inserted
	(factory STARTUP_5 and STARTUP_6 are present on any receiver, even without a disk). `ascunse`: {location: reason for not
	appearing}, for the list log (_listLog)."""
	if ascunse is None:
		ascunse = {}
	p = st["p"] if st else {}
	ref = p.get("root", "")
	rezolva = rezolva or _radacinaDisc
	dev = rezolva(ref, radacina)
	curent = cmd.get("root", "")
	aceeasi = bool(ref) and (ref == curent or bool(dev) and dev == rezolva(curent, radacina))
	if (st and not st.get("repetate") and aceeasi and
		p.get("kernel") == cmd.get("kernel") and
		p.get("rootsubdir") == cmd.get("rootsubdir")):
		return _rand(n, nume_fisier, date, numeImagine(_cale(radacina, "/")), acum=True)
	# Only empty factory templates can be missing without explanation (SDV0312A: also 7..24, not just 5 and 6).
	sablon = sablonFabrica(n)
	fabrica = (st and sablon == (st["tinta"], ref) and "rootsubdir" not in p and
		bool(verificaDisc(st, cmd, radacina, rezolva=rezolva)))
	if not dev or dev[5:] not in partitii_:
		if fabrica:
			ascunse[n] = {"de_ce": "sablonul fabricii, fara disc", "partitia": dev or ref}
			return None
		if ascundeFaraDisc() and (lipseste(ref) if lipseste else _discLipsa(ref, partitii_, radacina)):
			ascunse[n] = {"de_ce": "discul locului nu e pus (setarea Ascunde locurile fara disc)", "partitia": dev or ref}
			return None
		return _rand(n, nume_fisier, date, _(FARA_NUME), motiv=MOTIV_PARTITIE)
	sub = p.get("rootsubdir", "")
	if sub and not SUBDOSAR_DISC.fullmatch(sub):
		return _rand(n, nume_fisier, date, _(FARA_NUME), motiv=MOTIV_FORMA)
	if oriunde is None:
		oriunde = _dispozitiveMontate(radacina)
	dosar, demonteaza = _deschideDisc(dev, montate, radacina, monteaza, oriunde)
	if not dosar:
		return _rand(n, nume_fisier, date, _(FARA_NUME), motiv=MOTIV_CITIRE)
	try:
		sistem = os.path.join(dosar, sub) if sub else dosar
		# The subfolder must not exit the partition mounted via a link.
		baza, real = os.path.realpath(dosar), os.path.realpath(sistem)
		if real != baza and not real.startswith(baza + os.sep):
			return _rand(n, nume_fisier, date, _(FARA_NUME), motiv=MOTIV_FORMA)
		# First only the form: an empty location with a known form is not shown, even if the kernel UUID support is not
		# yet proven (from Wlad's slot 3, empty locations 19..28 appeared as "Unnamed image").
		forma = verificaDisc(st, cmd, radacina, cuUuid=False, rezolva=rezolva)
		if forma and forma[1] != dev:
			return _rand(n, nume_fisier, date, _(FARA_NUME), motiv=MOTIV_PARTITIE)
		if not os.path.isdir(os.path.join(sistem, "etc")):
			if forma:
				try:
					are = any(x.startswith("linuxrootfs") for x in os.listdir(dosar))
				except OSError:
					are = False
				ascunse[n] = {"de_ce": "gol: fara etc", "partitia": dev, "dosar": dosar, "sistem": sistem,
					"montata": dev in montate, "are_linuxrootfs": are}
				return None
			return _rand(n, nume_fisier, date, _(FARA_NUME), motiv=MOTIV_FORMA)
		imagine = numeImagine(sistem)
		if forma and not _uuidDovedit(st, cmd, radacina):
			forma = None
		if not forma:
			motiv = MOTIV_UUID if st and not _uuidDovedit(st, cmd, radacina) else MOTIV_FORMA
			return _rand(n, nume_fisier, date, imagine, motiv=motiv)
		nucleu, _rad = forma
		marime = partitii_.get(nucleu[5:])
		if nucleu.startswith("/dev/mmcblk0p") and st.get("forma") == "fastboot":
			marime = (_nucleuFastboot(st, cmd) or (nucleu, None, ""))[1]
		elif nucleu.startswith("/dev/mmcblk0p"):
			_m, marime = dispozitivPartitie(p["blkdevparts"], st["tinta"].split(".")[1])
		bun = radacinaValida(sistem) and nucleuValid(_cale(radacina, nucleu), marime)
		if not nucleu.startswith("/dev/mmcblk0p") and nucleu[5:] not in partitii_:
			bun = False
		# UUID does not depend on disk order. The sd* name does, like in the old form.
		unul = bool(UUID_DISC.fullmatch(ref)) or discuri == ["sda"] and dev.startswith("/dev/sda")
		# MBT0412A: with multiple disks (or a single disk that is not sda), the location written by name is also selected, like
		# other images; choose() writes root=UUID= when the location kernel knows it (_stableRoot), otherwise the exact copy,
		# and the question receives AVERTISMENT_DISCURI. Only the kernel and its size remain in the row for choose().
		rand = _rand(n, nume_fisier, date, imagine, alegere=bool(bun), strica=not bun)
		rand["radacina"] = dev
		if bun and not unul:
			rand["discuri"] = True
			rand["nucleu"], rand["marime_nucleu"] = nucleu, marime
		return rand
	finally:
		if demonteaza:
			demonteaza()


def _inPartitie(baza, cale):
	"""`cale` remains in the partition mounted at `baza` even after links (without .. and without external links)."""
	baza, real = os.path.realpath(baza), os.path.realpath(cale)
	return real == baza or real.startswith(baza.rstrip(os.sep) + os.sep)


def _locKexec(n, fisier, date, cmd, montate, radacina, monteaza, oriunde=None):
	"""Row of a kexec location: from memory, Recovery (location 0, flash root) or from USB/HDD (<model>/linuxrootfsN)."""
	st = citesteStartup(date)
	pereche = _parametriKexec(st, radacina)
	if not pereche:
		return None
	dev, sub = pereche
	if not any(len(c) == 4 and c[3] == dev[5:]
		for c in (rand.split() for rand in _text(_cale(radacina, "proc/partitions")).splitlines())):
		return None
	if oriunde is None:
		oriunde = _dispozitiveMontate(radacina)
	dosar, demonteaza = _deschideDisc(dev, montate, radacina, monteaza, oriunde)
	if not dosar:
		return _rand(n, fisier, date, _(FARA_NUME), motiv=MOTIV_CITIRE)
	try:
		sistem = os.path.join(dosar, sub) if sub else dosar
		nucleu = os.path.join(dosar, _nucleuRelativ(st))
		# An image folder or a kernel cannot exit the partition read via a link.
		if (os.path.islink(sistem) or not _inPartitie(dosar, sistem) or not _inPartitie(dosar, nucleu) or
			not os.path.isdir(os.path.join(sistem, "etc"))):
			return None
		acum = _acumKexec(st, cmd, radacina)
		bun = radacinaValida(sistem) and _nucleuKexec(nucleu)
		extern = not _mmcIntern(dev, radacina)
		# UUID= and PARTUUID= are searched by the kexec initramfs using blkid, in both stages: disk order does not matter. A /dev/sdXN
		# name written directly depends on it: with a single disk, even sda, exact copy; with multiple (MBT0412A) the location is
		# also selected, and choose() writes root=UUID=<uuid> when the partition UUID is unique, otherwise the exact copy, with
		# AVERTISMENT_DISCURI in the question.
		stabil = bool(UUID_DISC.fullmatch(st["p"]["root"]) or PARTUUID_DISC.fullmatch(st["p"]["root"]))
		sigur = not extern or stabil or (dev.startswith("/dev/sda") and semnDiscuri(radacina) == ("sda",))
		return {"loc": n, "fel": "kexec", "imagine": numeImagine(sistem), "acum": acum,
			"alegere": bool(bun and not acum), "strica": not bun,
			"motiv": "", "extern": extern, "discuri": bool(bun and not sigur),
			"fisier": fisier, "date": date, "radacina": dev}
	finally:
		if demonteaza:
			demonteaza()


# ------------------------------------------------------------------ kexec boot failed on another location (Vu+
# 4K) The kexec initramfs (init-kexec.sh and init-kexec-startup.sh from kexec-multiboot, OE-Alliance) boots the location
# from STARTUP (once STARTUP_ONCE, which it deletes). When it does not find the location disk in time (rootwait= from
# STARTUP; without it 10 x 200 ms in initramfs without a boot menu waiting for the disk) or its folder, it boots the
# flash root (rootsubdir=linuxrootfs0, Recovery) and adds error=::scan_device_fails and/or :subdir_missing to the command
# line, and STARTUP remains on the selected location: the user ends up in another image without knowing why. Here, ONLY
# the command line, STARTUP, and useful rows from kexec-multiboot.log are read (the initramfs writes it at every boot in
# the flash root, i.e., in /boot); nothing is written to the boot partition. The list and web page state what happened,
# the list log keeps the evidence for the report. Without
# error=, nothing is assumed. Older loaders (without a boot menu) search at every boot, on sda, sda1 ... sdd1,
# for a STARTUP_RECOVERY file and, if found, copy STARTUP_RECOVERY from flash over STARTUP: a forgotten rescue stick
# in the receiver sends it to Recovery at every boot. It is only visible in the log (copying STARTUP_RECOVERY into
# STARTUP). Stage 1 clears the log at every boot; out of caution, only its tail is read and only the current boot
# (from the last row of stage 1 coming after rows of stage 2).
JURNAL_KEXEC = "kexec-multiboot.log"
ERORI_KEXEC = ("scan_device_fails", "subdir_missing")
RAND_JURNAL_KEXEC = re.compile(r"loading STARTUP|not found|fallback|booting kernel|bootmenu exit code|is not present|"
	r"STARTUP_RECOVERY found|copying STARTUP_RECOVERY", re.I)
RECOVERY_DE_PE_USB = "copying startup_recovery into startup"
UUID_IN_TEXT = re.compile(r"((?:PART)?UUID=)[\"']?[0-9A-Za-z-]+")
MAXIM_RANDURI_KEXEC = 12
MAXIM_JURNAL_KEXEC = 65536


def _coadaJurnalKexec(cale):
	"""Rows of the current boot from kexec-multiboot.log (last MAXIM_JURNAL_KEXEC bytes), read-only."""
	try:
		with open(cale, "rb") as f:
			f.seek(0, os.SEEK_END)
			marime = f.tell()
			f.seek(max(0, marime - MAXIM_JURNAL_KEXEC))
			text = f.read(MAXIM_JURNAL_KEXEC).decode("utf-8", "replace")
	except (IOError, OSError):
		return []
	randuri, etapa2 = [], False
	for rand in text.splitlines():
		if "1ST STAGE" in rand and etapa2:
			randuri, etapa2 = [], False
		etapa2 = etapa2 or "2ND STAGE" in rand
		randuri.append(rand)
	return randuri


def _locAles(date, fisiere):
	"""Location described by STARTUP: STARTUP_N with the same bytes, then with the same root=, subfolder and kernel, then the number
	from rootsubdir=...linuxrootfsN; "" when unknown."""
	if not date:
		return ""
	for n, _f, d in fisiere:
		if d == date:
			return str(n)
	st = citesteStartup(date)
	# MBT0412A: the choice with multiple disks writes STARTUP_N with root=UUID= instead of the disk name
	radacina_scrisa = (st or {}).get("p", {}).get("root", "")
	if UUID_DISC.fullmatch(radacina_scrisa):
		for n, _f, d in fisiere:
			if _cuRadacina(d, radacina_scrisa) == date:
				return str(n)
	if not st or st["tinta"] or st.get("repetate"):
		return ""
	p = st["p"]
	cheie = (p.get("root", ""), _subKexec(p.get("rootsubdir", "")), p.get("kernel", "").lstrip("/"))
	for n, _f, d in fisiere:
		s = citesteStartup(d)
		if s and not s.get("repetate") and (s["p"].get("root", ""), _subKexec(s["p"].get("rootsubdir", "")),
			s["p"].get("kernel", "").lstrip("/")) == cheie:
			return str(n)
	m = re.search(r"linuxrootfs([0-9]{1,3})$", p.get("rootsubdir", ""))
	return str(int(m.group(1))) if m else ""


def _pornireKexec(boot, fisiere, cmd):
	"""What the current boot says to kexec, read-only: {"error": error= from command line, "selected": location from
	STARTUP, "o_data": initramfs booted from STARTUP_ONCE, "recovery_usb": STARTUP_RECOVERY copied over STARTUP because
	a USB disk had the STARTUP_RECOVERY file, "log": useful rows from kexec-multiboot.log, with hidden UUID}."""
	jurnal, o_data, recovery_usb = [], False, False
	for rand in _coadaJurnalKexec(os.path.join(boot, JURNAL_KEXEC)):
		if RAND_JURNAL_KEXEC.search(rand):
			mic = rand.lower()
			o_data = o_data or "loading startup_once" in mic
			recovery_usb = recovery_usb or RECOVERY_DE_PE_USB in mic
			jurnal.append(UUID_IN_TEXT.sub(r"\1<ascuns>", rand.strip())[:200])
	return {"eroare": cmd.get("error", ""), "ales": _locAles(_citeste(os.path.join(boot, FISIER_STARTUP),
		MAXIM_STARTUP + 1), fisiere), "o_data": o_data, "recovery_usb": recovery_usb,
		"jurnal": jurnal[-MAXIM_RANDURI_KEXEC:]}


def pornireCazuta(rez, pornire):
	"""{"location", "current", "type" (disk, folder or recovery_usb), "choose"} when the kexec initramfs booted a different location
	than the chosen one and said why: error= in command line (disk, folder) or STARTUP_RECOVERY copied over STARTUP due to a USB disk with
	the STARTUP_RECOVERY file (recovery_usb, the previously chosen location is no longer known); None otherwise: without proof, with
	STARTUP_ONCE used at boot, with the location from STARTUP unknown or with the booted location not found in the list."""
	if not pornire or pornire.get("o_data"):
		return None
	lista = rez.get("locuri", [])
	acum = [l["loc"] for l in lista if l.get("acum")]
	if len(acum) != 1:
		return None
	if pornire.get("recovery_usb"):
		return {"loc": "", "acum": acum[0], "fel": "recovery_usb", "alege": False}
	erori = pornire.get("eroare", "").split(":")
	if not any(e in erori for e in ERORI_KEXEC):
		return None
	loc = pornire.get("ales", "")
	if not loc or acum[0] == loc:
		return None
	ales = [l for l in lista if l["loc"] == loc]
	return {"loc": loc, "acum": acum[0], "fel": "disc" if "scan_device_fails" in erori else "dosar",
		"alege": bool(ales and ales[0].get("alegere"))}


FEL_BA = "barryallen"
BA_BUTON = N_("Pregătește alegerea")
BA_NOTA = N_("Barry Allen: cererea pregătită este separată de imaginea pornită. Alegerea automată la expirarea timpului nu este confirmată. Receptorul nu repornește.")
BA_INTREBARE = N_("Pregătești cererea Barry Allen pentru %s? Alegerea automată la expirarea timpului nu este confirmată. Receptorul nu repornește.")
BA_GATA = N_("Cererea Barry Allen a fost salvată și recitită. Alegerea automată la expirarea timpului rămâne neconfirmată. Receptorul nu repornește.")
BA_EROARE = N_("Nu am putut confirma salvarea cererii Barry Allen. Recitește lista înainte de altă alegere.")
BA_INDISPONIBIL = N_("Gazda sau mediul Barry Allen nu este disponibil în forma verificată.")
BA_FORMA = N_("Această formă Barry Allen nu are un contract de alegere verificat.")
BA_FISIER = N_("Fișierul cererii Barry Allen lipsește sau are un format nevalid.")
BA_LINK = N_("Imaginea este o legătură sau nu are un sistem validat.")
BA_SPATII = N_("Numele cu spații sau caractere speciale nu are un format de pornire verificat.")
BA_OCUPAT = N_("O cerere Barry Allen se salvează deja. Așteaptă terminarea.")
BA_SCHIMBAT = N_("Lista sau cererea Barry Allen s-a schimbat. Recitește lista.")
BA_RAND = N_("Barry Allen: %s")
BA_PORNITA = N_("pornită acum")
BA_CERUTA = N_("cerere pregătită")
BA_INITIALA = N_("selecție inițială din jurnal")
_baLock = threading.Lock()
_baFundal = threading.Lock()


def _baPrezent(radacina=None):
	# Signs specific to the existing installation. We do not search for devices and do not mount the host.
	return (os.path.lexists(_cale(radacina, "media/ba/ba.sh")) or
		(os.path.lexists(_cale(radacina, ".bainfo")) and
		parametri(linieComanda(radacina)).get("root") == "/dev/mmcblk0p2"))


def _baFisier(cale, maxim=1024):
	"""Only regular file, no links; without blocking on FIFO/devices."""
	try:
		s = os.lstat(cale)
		if not stat.S_ISREG(s.st_mode) or s.st_nlink != 1 or s.st_size > maxim:
			return None
		fd = os.open(cale, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))
		with os.fdopen(fd, "rb") as f:
			if (os.fstat(f.fileno()).st_ino, os.fstat(f.fileno()).st_dev) != (s.st_ino, s.st_dev):
				return None
			date = f.read(maxim + 1)
			return date if len(date) <= maxim else None
	except OSError:
		return None


def _baNume(date):
	if not isinstance(date, bytes) or len(date) > 201 or not re.fullmatch(rb"[^\x00-\x1f\x7f/\\]+\n", date):
		return None
	try:
		nume = date[:-1].decode("ascii")
	except UnicodeError:
		return None
	return nume if nume not in (".", "..") and nume == nume.strip() else None


def _baInitiala(baza):
	"""Read the recorded menu highlight, never a prediction of the next boot."""
	jurnal = _baFisier(os.path.join(baza, ".balog"), 65536)
	if not jurnal or not re.search(rb"(?m)^Barry Allen V12\.91(?: |$)", jurnal):
		return None
	rezumate = re.findall(rb"(?m)^from: [0-9]+ images boot: ([0-9]+) named: ([^\r\n]+)$", jurnal)
	if len(rezumate) != 1:
		return None
	index, nume = rezumate[0]
	# Manual key events can precede the menu dump in buffered logs.
	prefix = index + b": "
	if [r for r in jurnal.splitlines() if r.startswith(prefix)] == [prefix + nume]:
		return _baNume(nume + b"\n")
	return None


def _baMontari(radacina):
	rez = []
	for rand in _text(_cale(radacina, "proc/self/mountinfo")).splitlines():
		parti = rand.split(" - ", 1)
		if len(parti) != 2:
			continue
		a, b = parti[0].split(), parti[1].split()
		if len(a) < 6 or len(b) < 3 or b[0] != "ext4":
			continue
		rez.append((a[3].replace("\\040", " "), a[4].replace("\\040", " "), b[1], a[5], b[2]))
	return rez


def _baStare(radacina=None, numai=None):
	rez = {"schema": FEL_BA, "locuri": [], "pe_stick": True, "eroare": False,
		"cerere": None, "implicit": None, "contract_urmatoare": False, "motiv_ba": ""}
	baza = _cale(radacina, "media/ba")
	lista = os.path.join(baza, "ba")
	try:
		montari = _baMontari(radacina)
		medii = [m for m in montari if m[1] == "/media/ba"]
		if (not medii or len({m[:3] for m in medii}) != 1 or medii[-1][0] != "/" or
			not re.fullmatch(r"/dev/(?:sd[a-z]|mmcblk1p)[1-9][0-9]*", medii[-1][2]) or
			os.path.islink(_cale(radacina, "media")) or
			os.path.islink(baza) or os.path.islink(lista) or not os.path.isdir(lista) or
			_text(_cale(radacina, "proc/stb/info/model"), 64).strip() not in ("dm900", "dm920") or
			not re.search(r"(?m)\bmmcblk0p2\s*$", _text(_cale(radacina, "proc/partitions"))) or
			parametri(linieComanda(radacina)).get("root") != "/dev/mmcblk0p2"):
			raise ValueError(BA_INDISPONIBIL)
		mediu = medii[-1]
		radacini = [m for m in montari if m[1] == "/"]
		if radacini:
			rad = radacini[-1]
		else:
			# After root change, mountinfo may omit even the / mount. We then
			# request the current device from mounts and the name from .bainfo.
			curente = [r.split() for r in _text(_cale(radacina, "proc/mounts")).splitlines()
				if len(r.split()) >= 4 and r.split()[1:3] == ["/", "ext4"]]
			if not curente:
				raise ValueError(BA_INDISPONIBIL)
			curenta = curente[-1]
			if curenta[0] == mediu[2]:
				n = _baNume(_baFisier(_cale(radacina, ".bainfo"), 201))
				if not n or n == "Flash":
					raise ValueError(BA_FORMA)
				rad = ("/ba/" + n, "/", curenta[0], curenta[3], curenta[3])
			else:
				rad = ("/", "/", curenta[0], curenta[3], curenta[3])
		if rad[2] == mediu[2] and rad[0].startswith("/ba/"):
			pornita = rad[0][4:]
			if (_baNume((pornita + "\n").encode("ascii")) != pornita or
				_baNume(_baFisier(_cale(radacina, ".bainfo"), 201)) != pornita):
				raise ValueError(BA_FORMA)
			rez["gazda"] = False
		elif rad[0] == "/" and rad[2] in ("/dev/mmcblk0p2", "/dev/root"):
			pornita = "Flash"
			rez["gazda"] = True
		else:
			raise ValueError(BA_INDISPONIBIL)
		versiune = _baFisier(os.path.join(baza, "ba.sh"), 131072)
		if not versiune or not re.search(rb"(?m)^BAVERSION=12\.91\r?$", versiune):
			rez["motiv_ba"] = BA_FORMA
		# Do not read the PIN or infer a default from .baboot.
		if any(os.path.lexists(os.path.join(baza, n)) for n in (".balocked", ".wwbootmanager", "boot")):
			rez["motiv_ba"] = BA_FORMA
		if "rw" not in mediu[3].split(",") or "rw" not in mediu[4].split(","):
			rez["motiv_ba"] = BA_INDISPONIBIL
		cerere = _baFisier(os.path.join(baza, "baboot.ini"), 201)
		nume = _baNume(cerere)
		rez["cerere"] = nume
		numeImagini = sorted(n for n in os.listdir(lista) if not n.startswith(".") and n != "Flash")
		if numai is None:
			rez["initiala_jurnal"] = _baInitiala(baza)
		if nume not in ["Flash"] + numeImagini:
			rez["motiv_ba"] = BA_FISIER
		# Hash the full script once per scan, not once for every image.
		semnVersiune = hashlib.sha256(versiune).digest() if versiune else None
		for n in ["Flash"] + numeImagini:
			loc = "ba:" + n
			if numai is not None and loc != str(numai):
				continue
			dosar = os.path.join(lista, n)
			motiv = rez["motiv_ba"]
			if n != "Flash":
				if (os.path.islink(dosar) or not os.path.isdir(dosar) or
					_baNume(_baFisier(os.path.join(dosar, ".bainfo"), 201)) != n or
					os.path.islink(os.path.join(dosar, "boot")) or not os.path.isdir(os.path.join(dosar, "boot"))):
					motiv = BA_LINK
			if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.~-]{0,199}", n):
				motiv = BA_SPATII
			# Include the original request, mount and selected directory identity.
			s = os.lstat(baza if n == "Flash" else dosar)
			snapshot = repr((montari, rad, n, s.st_dev, s.st_ino, cerere, semnVersiune, motiv)).encode("utf-8")
			rez["locuri"].append({"loc": loc, "imagine": n, "fel": FEL_BA, "acum": n == pornita,
				"alegere": False, "pregatire": not bool(motiv), "ceruta": n == nume,
				"implicit": None, "motiv": motiv, "date": hashlib.sha256(snapshot).digest()})
	except (OSError, ValueError, UnicodeError) as exc:
		rez["eroare"] = True
		rez["motiv_ba"] = str(exc) if str(exc) in (BA_FORMA, BA_INDISPONIBIL) else BA_INDISPONIBIL
	return rez


def semnLista(radacina=None):
	"""Track partition changes and the shared TV/web filter even if disk names stay the same."""
	discuri, part = discuriScoase(radacina)
	semn = tuple(discuri), tuple(sorted(part.items())), ascundeFaraDisc()
	if _generatieLocuri:
		semn = (semn, _generatieLocuri)
	if not _baPrezent(radacina):
		return semn
	st = _baStare(radacina)
	return semn, st.get("motiv_ba"), st.get("initiala_jurnal"), tuple((l["loc"], l["date"]) for l in st["locuri"])


def baPregateste(loc, radacina=None, asteptat=None):
	"""Only the proven request name+LF; not the default choice nor the reboot."""
	if not _baLock.acquire(False):
		return False, _(BA_OCUPAT)
	temp = None
	try:
		st = _baStare(radacina, numai=loc)
		l = next((l for l in st["locuri"] if l["loc"] == str(loc)), None)
		if st["eroare"] or not l or not l["pregatire"]:
			return False, _((l.get("motiv") if l else "") or st.get("motiv_ba") or BA_INDISPONIBIL)
		if asteptat is None or (l["date"], l["imagine"]) != asteptat:
			return False, _(BA_SCHIMBAT)
		baza = _cale(radacina, "media/ba")
		tinta = os.path.join(baza, "baboot.ini")
		import tempfile
		fd, temp = tempfile.mkstemp(prefix=".hds-ba-", dir=baza)
		date = (l["imagine"] + "\n").encode("ascii")
		with os.fdopen(fd, "wb") as f:
			f.write(date)
			f.flush()
			os.fsync(f.fileno())
		# Reread before rename: list change or another request invalidates the confirmation.
		nou = _baStare(radacina, numai=loc)
		if nou != st:
			return False, _(BA_SCHIMBAT)
		os.replace(temp, tinta)
		temp = None
		if os.name != "nt":
			fd = os.open(baza, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
			try:
				os.fsync(fd)
			finally:
				os.close(fd)
		if _baFisier(tinta, 201) != date:
			return False, _(BA_EROARE)
		return True, _(BA_GATA)
	except (OSError, ValueError, UnicodeError):
		return False, _(BA_EROARE)
	finally:
		if temp:
			try:
				os.unlink(temp)
			except OSError:
				pass
		_baLock.release()


def baPregatesteFundal(loc, asteptat=None, rezultat=None, radacina=None, fir=None, interfata=None):
	if not _baFundal.acquire(False):
		return False, _(BA_OCUPAT)
	fir, interfata = fir or _pePeFir, interfata or _peInterfata
	eliberat = [False]
	def elibereaza():
		if not eliberat[0]:
			eliberat[0] = True
			_baFundal.release()
	def gata(ok, text):
		elibereaza()
		if rezultat is not None:
			rezultat(ok, text)
	def lucru():
		try:
			ok, text = baPregateste(loc, radacina, asteptat)
		except Exception:
			ok, text = False, _(BA_EROARE)
		try:
			interfata(gata, ok, text)
		except Exception:
			elibereaza()
	try:
		fir(lucru)
	except Exception:
		elibereaza()
		return False, _(BA_EROARE)
	return True, ""


def locuri(radacina=None, monteaza=None, numai=None):
	"""{"locuri": [...], "pe_stick": bool, "eroare": bool}. Each location: location, image, now, choice (can be written), type
	(emmc / stick, meaning anything not from memory), corrupt, reason (why it is not chosen). Empty locations (without root) do not
	appear. `numai`: only that location (the choice verifies it again)."""
	if _dreamBoot(radacina):
		return _dreamLocuri(radacina, monteaza, numai)
	gtmedia = _stareGtMedia(radacina, numai)
	if gtmedia is not None:
		return gtmedia
	if _baPrezent(radacina):
		return _baStare(radacina, numai)
	dual = _dual(radacina)
	if dual:
		return _locuriFlag(dual, radacina, monteaza, numai)
	cmd = parametri(linieComanda(radacina))
	rez = {"locuri": [], "pe_stick": False, "eroare": False}
	# Only a full inventory may share lookups. Selection always probes the disk again.
	from functools import lru_cache
	rezolva = lru_cache(None)(_radacinaDisc) if numai is None else _radacinaDisc
	pe_stick = bool(rezolva(cmd.get("root", ""), radacina))
	boot, demonteazaBoot = _deschideBoot(radacina, monteaza, numaiCitire=True)
	if not boot:
		rez["eroare"] = True
		return rez
	kexec = boot == _dosarKexec(radacina)
	chk = "" if kexec else chkrootBoot(radacina)
	try:
		# Recovery (location 0) only at kexec: there is an image in the flash root; at bootoptions it is the factory menu.
		fisiere = _sabloane(boot) if kexec else startupuri(boot, radacina)
		if not kexec and not fisiere and _bootNecitit(boot):
			rez["eroare"] = True
		o_data = kexec and os.path.lexists(os.path.join(boot, O_DATA))
		incarcator = None if kexec or numai is not None else _incarcatorDin(boot, radacina)
		android = None if kexec or numai not in (None, "0", 0) else _androidFastboot(boot, cmd, radacina)
		pornire = _pornireKexec(boot, fisiere, cmd) if kexec and numai is None else None
		# MBT0412A: current STARTUP, only for the list log (AS437: "its boot slot cannot be found" could not be clarified
		# without it)
		activ = None if kexec or numai is not None else _citeste(os.path.join(boot, FISIER_STARTUP), MAXIM_STARTUP + 1)
	finally:
		if demonteazaBoot:
			demonteazaBoot()
	if numai is not None:
		fisiere = [x for x in fisiere if x[0] == str(numai)]
	ascunse = {}
	if kexec:
		montate = _montate(radacina)
		oriunde = _dispozitiveMontate(radacina)
		for n, fisier, date in fisiere:
			try:
				loc = _locKexec(n, fisier, date, cmd, montate, radacina, monteaza, oriunde)
			except (IOError, OSError) as e:
				_log("locul %s: %r" % (n, e))
				rez["eroare"] = True
				continue
			if loc:
				rez["locuri"].append(loc)
			else:
				ascunse[n] = {"de_ce": "kexec: forma, partitia sau dosarul imaginii"}
		rez["pe_stick"] = any(l.get("extern") and l["acum"] for l in rez["locuri"])
		# STARTUP_ONCE (set by another image) has priority at the next boot; it is not ours, so we only report it.
		rez["o_data"] = o_data
		if numai is None:
			rez["pornire"] = pornire
			rez["cazut"] = pornireCazuta(rez, pornire)
			if rez['cazut']:
				for l in rez['locuri']:
					l['pastreaza'] = bool(l.get('acum') and not l.get('strica') and not l.get('motiv'))
			_jurnalLista(rez, cmd, montate, ascunse, [n for n, _f, _d in fisiere], radacina)
		return rez
	emmc, altele, chkroot = [], [], []
	for n, nume_fisier, date in fisiere:
		st = citesteStartup(date)
		c = verificaChkroot(st, cmd, radacina) if chk else None
		# The initramfs copies STARTUP_K (K from linuxrootfsK) over STARTUP after boot: only STARTUP_K is location K
		if c and c[0] == str(n):
			chkroot.append((n, nume_fisier, date, c))
			continue
		e = _verificaNativ(st, cmd, radacina)
		if e:
			emmc.append((n, nume_fisier, date, e))
		elif date.strip() and (not date.startswith(b"boot emmcflash0.") or
			re.search(rb"\broot=(?:/dev/(?:sd|mmcblk[1-9])|UUID=|PARTUUID=)", date)):
			altele.append((n, nume_fisier, date, st))
	rez["pe_stick"] = pe_stick
	montate = _montate(radacina)
	if altele:
		discuri, partitii_ = discuriScoase(radacina)
		oriunde = _dispozitiveMontate(radacina)
		from contextlib import ExitStack

		@lru_cache(None)
		def lipseste(ref):
			return _discLipsa(ref, partitii_, radacina)

		# A bind of the active subdirectory is not the whole volume. Keep each
		# temporary mount until its last row has been read, including on errors.
		with ExitStack() as cleanup:
			@lru_cache(None)
			def monteazaDisc(dev, fel, optiuni):
				dosar, demonteaza = (monteaza or _monteazaReal)(dev, fel, optiuni)
				if demonteaza:
					cleanup.callback(demonteaza)
				return dosar, None

			for n, nume_fisier, date, st in altele:
				try:
					l = _locDisc(n, nume_fisier, date, st, cmd, discuri, partitii_, montate, radacina,
						monteazaDisc, oriunde, ascunse, rezolva, lipseste)
				except (IOError, OSError) as e:
					_log("locul %s: %r" % (n, e))
					l = _rand(n, nume_fisier, date, _(FARA_NUME), motiv=MOTIV_CITIRE)
				if l:
					rez["locuri"].append(l)
					if l.get("motiv") == MOTIV_CITIRE:
						rez["citire_incompleta"] = True
	_locuriEmmc(rez, emmc, cmd, montate, radacina, monteaza)
	if chkroot:
		_locuriChkroot(rez, chkroot, montate, radacina, monteaza, ascunse, numai)
	rez["locuri"].sort(key=lambda l: int(l["loc"] or 0))
	if android:
		rez["locuri"].append(android)
	if pe_stick and numai is None and not any(l["acum"] for l in rez["locuri"]):
		rez["locuri"].insert(0, {"loc": "", "fel": "stick", "imagine": numeImagine(_cale(radacina, "/")),
			"acum": True, "alegere": False, "fara_loc": True})
	if numai is None:
		_jurnalLista(rez, cmd, montate, ascunse, [n for n, _f, _d in fisiere], radacina, activ=_startupActiv(activ, fisiere))
		if incarcator:
			# row at the end of the list; it is not a location (does not enter "locations", so not in location choice either)
			rez["incarcator"] = incarcator
	return rez


def _placaFastboot(cmd, radacina=None):
	"""Manufacturer's internal scheme, not a STARTUP file from some disk."""
	disc, lista = partitii(cmd.get("blkdevparts", ""))
	if disc != "mmcblk0" or len(lista) != 23 or not _mmcIntern("/dev/mmcblk0p4", radacina):
		return False
	if len({nume for nume, _marime in lista}) != len(lista):
		return False
	return all(lista[n - 1][0] == nume for n, nume in ((3, "recovery"), (4, "bootoptions"),
		(10, "boot"), (13, "system"), (19, "linuxkernel1"), (20, "linuxkernel2"),
		(21, "linuxkernel3"), (22, "linuxkernel4"), (23, "userdata")))


def _recuperareFastboot(date, cmd, radacina=None):
	if not date or not _placaFastboot(cmd, radacina):
		return False
	m = FORMA_RECOVERY_FASTBOOT.fullmatch(date)
	if not m:
		return False
	adresa, sector, numar, pornire = (int(x, 16) for x in m.groups())
	info = _partitieDupaDispozitiv(cmd.get("blkdevparts", ""), "/dev/mmcblk0p3")
	return bool(info and info[2] and adresa == pornire == 0x1000000 and sector * 512 == info[1]
		and numar * 512 == info[2])


def _androidFastboot(boot, cmd, radacina=None):
	if not _placaFastboot(cmd, radacina):
		return None
	date = _citeste(os.path.join(boot, "STARTUP_ANDROID"), MAXIM_STARTUP + 1)
	st = citesteStartup(date)
	if not st or st.get("forma") != "fastboot" or st.get("repetate"):
		return None
	text = date.decode("ascii")
	m = FORMA_FASTBOOT.fullmatch(text)
	if not m or not FORMA_ANDROID_FASTBOOT.fullmatch(m.group(1)):
		return None
	p = st["p"]
	chei = [b.split("=", 1)[0] for b in st["argumente"].split()]
	permise = {"androidboot.hardware", "androidboot.serialno", "androidboot.selinux", "hbcomp", "androidboot.dtbo_idx"}
	if len(chei) != len(set(chei)) or set(chei) - permise or any("=" not in b for b in st["argumente"].split()):
		return None
	if p.get("androidboot.selinux") != "disabled" or p.get("androidboot.hardware", "bigfish") != "bigfish":
		return None
	if p.get("hbcomp", "/dev/block/mmcblk0p13") != "/dev/block/mmcblk0p13":
		return None
	if not re.fullmatch(r"[A-Za-z0-9]{1,64}", p.get("androidboot.serialno", "0")) or not re.fullmatch(
		r"[0-9]{1,3}", p.get("androidboot.dtbo_idx", "0")):
		return None
	if _citeste(_cale(radacina, "dev/mmcblk0p10"), 8) != b"ANDROID!":
		return None
	return _rand("0", "STARTUP_ANDROID", date, ANDROID, alegere=True) | {"fel": "android-fastboot"}


def _incarcatorDin(boot, radacina=None):
	""""Boot into bootloader" row from the opened bootoptions partition, or None when STARTUP_RECOVERY is missing or does not have
	the manufacturer's form."""
	date = _citeste(os.path.join(boot, RECOVERY), MAXIM_STARTUP + 1)
	if date is None or not (FORMA_INCARCATOR.match(date) or
		_recuperareFastboot(date, parametri(linieComanda(radacina)), radacina)):
		return None
	return {"loc": LOC_INCARCATOR, "fel": "incarcator", "imagine": _(RAND_INCARCATOR), "acum": False, "alegere": True,
		"fisier": RECOVERY, "date": date}


# ------------------------------------------------------------------ list log (USI, 16.11.2026) Wlad
# (forum 948 #2869, Viper 4K V10, 0.7.6): "MultiBoot sees the stick, but not the images on it"; from the code and sources it
# is not clear why (USI-STATUS, part 5). Each full read of the list (screen and /power, on their thread) writes once,
# in RAM, what it decided for each STARTUP_N and why, with the read partitions and the boot disk; the receiver report
# (tools/hds-raport.sh) adds it, so any report has it. When all locations of a mounted partition are hidden as empty and there
# is no linuxrootfs* in the read folder (a different folder than the partition was read), the receiver sends a report by
# itself, once per boot (like Components/HdsProcesorRaport.py: reason=multi-boot, trigger=automatic; the server receives it
# unchanged). The user does nothing.
FISIER_LISTA = "var/run/hds-pornire-multipla.txt"
SEMN_RAPORT = "var/run/hds-pornire-multipla.raportat"
PROGRAM_RAPORT = "/usr/bin/hds-raport.sh"
MAXIM_JURNAL = 8192


def _radacinaExterna():
	"""Boot disk after Components/HdsStocare.discRadacina (read once, from /sys), as text."""
	try:
		from Components.HdsStocare import discRadacina
		r = discRadacina()
	except Exception as e:
		return "necitit (%s)" % e.__class__.__name__
	if not r:
		return "nu (memoria interna, toata partitia, disc sub 16 GB sau alta forma)"
	return "partitia %s, discul %s, dosarul %s" % (r.get("partitie"), r.get("disc"), r.get("subdosar"))


def _trimiteRaport():
	"""Automatic report, detached (does not hold the list): same channel as the processor report."""
	if not os.path.isfile(PROGRAM_RAPORT):
		return False
	env = dict(os.environ, HDS_RAPORT_MOTIV="pornire-multipla", HDS_RAPORT_DECLANSARE="automata")
	subprocess.Popen(["/bin/sh", PROGRAM_RAPORT, "raport", "manual"], env=env, stdin=subprocess.DEVNULL,
		stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True, start_new_session=True)
	return True


# PC tests provide their functions
radacinaExterna = _radacinaExterna
trimiteRaport = _trimiteRaport


def partitiiCuToateAscunse(rez, ascunse):
	"""Mounted partitions whose locations are all hidden as empty, with no linuxrootfs* in the read folder; a location shown
	from the partition (chosen or with reason) means the folder was the right one."""
	pe_partitie = {}
	for a in ascunse.values():
		if a.get("de_ce", "").startswith("gol") and a.get("montata"):
			p = pe_partitie.setdefault(a["partitia"], {"are": False})
			p["are"] = p["are"] or bool(a.get("are_linuxrootfs"))
	return sorted(dev for dev, p in pe_partitie.items() if not p["are"])


def _startupActiv(activ, fisiere):
	"""Current STARTUP log line (bootoptions): boot parameters and location with same bytes (or same location
	with root=UUID=, written by multi-disk selection); None if no file."""
	if not activ:
		return None
	st = citesteStartup(activ.replace(b"\r", b"").rstrip() + b"\n")
	if not st:
		return "STARTUP de acum: forma necunoscuta (%d octeti)" % len(activ)
	ales = ""
	for n, _f, d in fisiere:
		if d == activ or (UUID_DISC.fullmatch(st["p"].get("root", "")) and _cuRadacina(d, st["p"]["root"]) == activ):
			ales = str(n)
			break
	p = st["p"]
	return "STARTUP de acum: tinta=%s root=%s kernel=%s rootsubdir=%s, %s" % (st["tinta"] or "-",
		p.get("root", ""), p.get("kernel", ""),
		p.get("rootsubdir", ""), ("la fel ca STARTUP_%s" % ales) if ales else "niciun STARTUP_N la fel")


def _jurnalLista(rez, cmd, montate, ascunse, numere, radacina=None, activ=None):
	"""Once per full list read: decisions in RAM (FISIER_LISTA) and, if needed, automatic report (once per boot,
	SEMN_RAPORT in RAM). Any error remains here: the list does not stop because of the log."""
	rele = []
	try:
		randuri = ["lista pornirii multiple, uptime %s" % (_text(_cale(radacina, "proc/uptime"), 64).split(" ")[0] or "?"),
			"linia de comanda: " + " ".join("%s=%s" % (k, cmd[k]) for k in ("root", "rootsubdir", "kernel", "kexec", "error")
				if k in cmd),
			"discul pornirii (HdsStocare.discRadacina): %s" % radacinaExterna(),
			"/dev/.newMB-uuid: %s" % ("da" if os.path.exists(_cale(radacina, "dev/.newMB-uuid")) else "nu")]
		if activ:
			randuri.append(activ)
		randuri += ["montata: %s -> %s" % (d, m) for d, m in sorted(montate.items())]
		dupa_loc = dict((str(l.get("loc")), l) for l in rez.get("locuri", []))
		# The detailed log is bounded and may not reach the last slots on large disks.
		motive = {}
		pozitie = len(randuri)
		for n in numere:
			l = dupa_loc.get(str(n))
			if l:
				parti = ["loc %s: aratat" % n, l.get("fel", ""), "imagine=%s" % l.get("imagine", "")]
				parti += [cuvant for cheie, cuvant in (("acum", "acum"), ("alegere", "se alege"), ("strica", "stricat")) if l.get(cheie)]
				if l.get("motiv"):
					parti.append("motiv=%s" % l["motiv"])
				if l.get("radacina"):
					parti.append("partitia=%s" % l["radacina"])
				if l.get("discuri"):
					parti.append("mai multe discuri: la alegere root=UUID= daca nucleul il stie, altfel copia exacta")
			else:
				a = ascunse.get(n) or {"de_ce": "gol in memorie sau alta forma"}
				motive[a["de_ce"]] = motive.get(a["de_ce"], 0) + 1
				parti = ["loc %s: ascuns" % n, a["de_ce"]] + ["%s=%s" % (k, a[k]) for k in
					("partitia", "dosar", "sistem", "montata", "are_linuxrootfs") if k in a]
			randuri.append(", ".join(str(p) for p in parti if p != ""))
		total = sum(motive.values())
		rezumat = "STARTUP=%d, aratate=%d, ascunse=%d" % (len(numere), len(numere) - total, total)
		randuri[pozitie:pozitie] = [rezumat] + ["%s=%d" % item for item in sorted(motive.items())]
		pornire = rez.get("pornire")
		if pornire:
			# kexec: location from STARTUP, boot failed on another location and what the initramfs wrote (pornireCazuta)
			randuri.append("STARTUP: locul %s%s" % (pornire.get("ales") or "necunoscut",
				", pornit din STARTUP_ONCE" if pornire.get("o_data") else ""))
			cazut = rez.get("cazut")
			if cazut and cazut["fel"] == "recovery_usb":
				randuri.append("PORNIRE CAZUTA: STARTUP_RECOVERY copiat peste STARTUP (fisierul STARTUP_RECOVERY pe un disc USB), "
					"pornit locul %(acum)s" % cazut)
			elif cazut:
				randuri.append("PORNIRE CAZUTA: ales locul %(loc)s, pornit locul %(acum)s (%(fel)s)" % cazut)
			randuri += ["kexec-multiboot.log: %s" % r for r in pornire.get("jurnal", [])]
		rele = partitiiCuToateAscunse(rez, ascunse)
		if rele:
			randuri.append("ANORMAL: toate locurile ascunse, fara linuxrootfs in dosarul citit: %s" % " ".join(rele))
		cale = _cale(radacina, FISIER_LISTA)
		with open(cale + ".nou", "w", encoding="utf-8") as f:
			f.write(("\n".join(randuri) + "\n")[:MAXIM_JURNAL])
		os.replace(cale + ".nou", cale)
	except Exception as e:
		_log("jurnalul listei: %r" % (e,))
	if not rele:
		return
	semn = _cale(radacina, SEMN_RAPORT)
	if os.path.exists(semn):
		return
	try:
		with open(semn, "w") as f:
			f.write(" ".join(rele) + "\n")
		trimis = trimiteRaport()
		_log("toate locurile de pe %s ascunse; raportul automat: %s" % (" ".join(rele), "pornit" if trimis else "fara program"))
	except Exception as e:
		_log("raportul automat al listei: %r" % (e,))


def _locuriEmmc(rez, emmc, cmd, montate, radacina, monteaza):
	"""Memory locations. With current image on SD card or USB stick, userdata partition is not mounted by system:
	mounted read-only. With current image in memory, standard mount as always (second mount of the same partition)."""
	if not emmc:
		return
	montari = {}
	try:
		for n, nume_fisier, date, (k, nucleu, marime, rad, sub) in emmc:
			if rad not in montari:
				dispozitiv = _cale(radacina, rad) if radacina else rad
				if rad in montate or rad == cmd.get("root"):
					montari[rad] = (monteaza or _monteazaReal)(dispozitiv, "ext4")
				else:
					montari[rad] = (monteaza or _monteazaReal)(dispozitiv, "ext4", OPTIUNI_CITIRE)
			dosar_rad = montari[rad][0]
			if not dosar_rad:
				# Maxytec: partition other than userdata (e2tv of location 5), which is not mounted = empty location, not an
				# error; userdata that does not mount remains an error (even when current boot is from location 5 or disk).
				info = _partitieDupaDispozitiv(cmd.get("blkdevparts", ""), rad)
				if (info and info[0] != "userdata" and rad != cmd.get("root") and
						(citesteStartup(date) or {}).get("forma") == "fastboot"):
					continue
				rez["eroare"] = True
				continue
			sistem = os.path.join(dosar_rad, sub)
			if not os.path.isdir(os.path.join(sistem, "etc")):
				continue  # empty slot
			acum = (cmd.get("root") == rad and cmd.get("rootsubdir", "") == sub and
				(cmd.get("kernel") == nucleu or not sub and not cmd.get("kernel")))
			# zImage: kernelN/rootfsN without subfolder and GPT scheme without blkdevparts (Quad 4K Pro, linuxrootfsK);
			# with blkdevparts (SF8008 and relatives) only uImage, as before.
			bun = radacinaValida(sistem) and (nucleuValid(_cale(radacina, nucleu), marime) or (
				(not sub or not cmd.get("blkdevparts")) and _nucleuKexec(_cale(radacina, nucleu), marime)))
			rez["locuri"].append({"loc": n, "fel": "emmc", "imagine": numeImagine(sistem), "acum": acum,
				"alegere": bool(bun and not acum), "strica": not bun, "fisier": nume_fisier, "date": date})
	finally:
		for d, demonteaza in montari.values():
			if demonteaza:
				demonteaza()


def _locuriChkroot(rez, lista, montate, radacina, monteaza, ascunse=None, numai=None):
	"""Chkroot locations (MLB0912A, see verificaChkroot): linuxrootfsK folder of the partition from root=; empty (without etc) = does
	not appear; good = etc, sbin/ldconfig and sbin/init. Current location = mounting its / with the root /linuxrootfsK field on the
	same partition (montareRadacina). Current image at the partition root: without linuxrootfs1, the initramfs moves it at the next boot
	to the 1 location, so the location row 1 is it; with linuxrootfs1 already there, the initramfs would boot it again, so it appears
	without a location, and the other locations have the reason and are not selected. Partitions are read from where the system mounted
	them; otherwise mounted (booted root = simple mount, other = read-only) and unmounted immediately."""
	if ascunse is None:
		ascunse = {}
	dev_acum, sub_acum = montareRadacina(radacina)
	oriunde = _dispozitiveMontate(radacina)
	montari = {}
	try:
		for n, nume_fisier, date, (k, _nucleu, _marime, rad, sub) in lista:
			if rad not in montari:
				if rad in montate:
					montari[rad] = (montate[rad], None)
				elif rad == dev_acum and sub_acum == "/":
					# A full root mount is already accessible even under /dev/root.
					montari[rad] = (_cale(radacina, "/"), None)
				else:
					dispozitiv = _cale(radacina, rad) if radacina else rad
					optiuni = None if rad in oriunde or rad == dev_acum else OPTIUNI_CITIRE
					montari[rad] = (monteaza or _monteazaReal)(dispozitiv, "ext4", optiuni)
			dosar = montari[rad][0]
			if not dosar:
				rez["locuri"].append(_rand(n, nume_fisier, date, _(FARA_NUME), motiv=MOTIV_CITIRE) | {"fel": FEL_CHKROOT})
				continue
			sistem = os.path.join(dosar, sub)
			if os.path.islink(sistem) or not _inPartitie(dosar, sistem) or not os.path.isdir(os.path.join(sistem, "etc")):
				ascunse[n] = {"de_ce": "chkroot: gol (fara etc)", "partitia": rad, "dosar": dosar, "sistem": sistem}
				continue
			acum = _aceeasiPartitie(dev_acum, rad, radacina) and sub_acum.strip("/") == sub
			bun = all(os.path.lexists(os.path.join(sistem, x)) for x in CHKROOT_VALID)
			# initramfs rules on location partition: an image at its root (sbin/ldconfig) always boots first; without linuxrootfs1
			# and without UUID= in root=, boot moves EVERYTHING (and other locations) to linuxrootfs1, so the chosen location would
			# no longer exist (MLB0912A review).
			motiv = ""
			if os.path.lexists(os.path.join(dosar, "sbin", "ldconfig")):
				motiv = MOTIV_RADACINA
			elif not os.path.isdir(os.path.join(dosar, "linuxrootfs1")) and not UUID_DISC.fullmatch(
					citesteStartup(date)["p"].get("root", "")):
				motiv = MOTIV_FARA_LOC1
			rez["locuri"].append({"loc": n, "fel": FEL_CHKROOT, "imagine": numeImagine(sistem), "acum": acum,
				"alegere": bool(bun and not acum and not motiv), "strica": not bun, "motiv": "" if acum else motiv,
				"fisier": nume_fisier, "date": date, "radacina": rad, "extern": not _mmcIntern(rad, radacina)})
		# current image at partition root (root field "/", no subfolder).
		la_radacina = sub_acum == "/" and any(_aceeasiPartitie(dev_acum, rad, radacina) for rad in montari)
		if la_radacina:
			dosar = next((montari[r][0] for r in montari if _aceeasiPartitie(dev_acum, r, radacina)), None)
			are_1 = bool(dosar) and os.path.isdir(os.path.join(dosar, "linuxrootfs1"))
			nume = numeImagine(_cale(radacina, "/"))
			unu = [l for l in rez["locuri"] if l["loc"] == "1"]
			fisier_1 = [x for x in lista if x[0] == "1"]
			if not are_1 and not unu and fisier_1 and (numai is None or str(numai) == "1"):
				# the initramfs moves it to linuxrootfs1 at the next boot: it is slot 1
				n, nume_fisier, date, c = fisier_1[0]
				rez["locuri"].append({"loc": "1", "fel": FEL_CHKROOT, "imagine": nume, "acum": True, "alegere": False,
					"strica": False, "motiv": "", "fisier": nume_fisier, "date": date, "radacina": c[3], "extern": False,
					"blocheaza": True})
			elif numai is None:
				rez["locuri"].append({"loc": "", "fel": FEL_CHKROOT, "imagine": nume, "acum": True, "alegere": False,
					"fara_loc": True, "radacina_chkroot": True, "blocheaza": True})
			# the other locations of this partition already have the reason (MOTIV_RADACINA, the rules above)
	finally:
		for _d, demonteaza in montari.values():
			if demonteaza:
				demonteaza()


IMAGINE_INACTIVA = N_("Imagine dezactivată")
STERGE_INTREBARE = N_("Ștergi definitiv imaginea și toate datele din locul %(loc)s (%(imagine)s)?")
STERGE_GATA = N_("Am șters imaginea din locul %s.")
STERGE_REFUZ = N_("Locul nu mai poate fi șters. Verifică din nou lista.")
STERGE_EROARE = N_("Ștergerea nu s-a încheiat. Verifică din nou locul.")
_lockLoc = threading.Lock()
_generatieLocuri = 0


def intrebareStergere(l, tradu=None):
	return (tradu or _)(STERGE_INTREBARE) % l


# ------------------------------------------------------------------ optional copy before deleting a slot (FAG1612O)
# AS1033 (13.12.2026, support 320210, vuduo4klite 0.8.0): the deletion of a slot (FAO1612B, BLUE / "Delete" in the web
# card) may first copy the slot folder into a .tar.gz on the HDD (/media/hdd/hdsatelit-copii). The choice appears only
# when /media/hdd is mounted rw; without an HDD the question stays as it was. If the copy fails or does not fit, nothing
# is deleted.
STERGE_DOAR = N_("Șterge")
STERGE_CU_COPIE = N_("Copiază pe HDD, apoi șterge")
COPIEZ = N_("Copiez locul %s pe HDD...")
COPIE_GATA = N_("Copia e pe HDD: %s")
COPIE_FARA_HDD = N_("Nu găsesc HDD-ul pentru copie, deci nu șterg nimic.")
COPIE_FARA_LOC = N_("Pe HDD nu e destul loc pentru copie, deci nu șterg nimic.")
COPIE_EROARE = N_("Copia pe HDD nu a mers, deci nu șterg nimic.")
DOSAR_COPII = "hdsatelit-copii"
HDD = "/media/hdd"


class _CopieEsuata(Exception):
	"""The copy before deleting failed: the text says why; nothing was deleted."""


def discCopie(radacina=None):
	"""The HDD folder for slot copies (/media/hdd mounted rw, per /proc/mounts), or None. Cheap: one small file read."""
	for rand in _text(_cale(radacina, "proc/mounts")).splitlines():
		c = rand.split()
		if len(c) >= 4 and c[1] == HDD and "rw" in c[3].split(","):
			d = _cale(radacina, HDD)
			if os.path.isdir(d):
				return d
	return None


def _numeCopie(loc, imagine):
	import time
	curat = re.sub(r"[^A-Za-z0-9._-]+", "-", imagine or "imagine").strip("-")[:60] or "imagine"
	return "loc%s-%s-%s.tar.gz" % (loc, curat, time.strftime("%Y%m%d-%H%M"))


def _copiazaLoc(cale, loc, imagine, radacina=None):
	"""Copies the slot folder `cale` into a .tar.gz on the HDD. Returns the archive path; raises _CopieEsuata (a partial
	archive is removed)."""
	import tarfile
	hdd = discCopie(radacina)
	if not hdd:
		raise _CopieEsuata(_(COPIE_FARA_HDD))
	dosar = os.path.join(hdd, DOSAR_COPII)
	try:
		os.makedirs(dosar, exist_ok=True)
		import shutil
		liber = shutil.disk_usage(dosar).free
	except OSError as e:
		_log("slot copy: %r" % e)
		raise _CopieEsuata(_(COPIE_EROARE))
	try:
		from Components import HdsJurnalSistem as J
		marime = J._marimeDosar(cale)
	except Exception:
		marime = 0
	if marime and liber < marime:
		raise _CopieEsuata(_(COPIE_FARA_LOC))
	tinta = os.path.join(dosar, _numeCopie(loc, imagine))
	temp = tinta + ".nou"
	try:
		# gzip level 1: the receiver CPU is slow, the HDD has room; links are stored as links, never followed
		with tarfile.open(temp, "w:gz", compresslevel=1) as t:
			t.add(cale, arcname=os.path.basename(cale.rstrip("/\\")))
		os.replace(temp, tinta)
	except Exception as e:
		_log("slot %s copy: %r" % (loc, e))
		try:
			os.unlink(temp)
		except OSError:
			pass
		raise _CopieEsuata(_(COPIE_EROARE))
	_log("slot %s copied to %s" % (loc, tinta))
	return tinta


def _montariLocuri(radacina):
	"""Keep mount roots as well as targets to detect bind mounts in both directions."""
	rez = []
	for line in _text(_cale(radacina, "proc/self/mountinfo"), 1048576).splitlines():
		a, sep, b = line.partition(" - ")
		a, b = a.split(), b.split()
		if sep and len(a) >= 6 and len(b) >= 2 and b[0] != "rootfs":
			rez.append((a[2], a[3].replace("\\040", " "), a[4].replace("\\040", " "), b[0], b[1]))
	return rez


def _locuriPartajate(stare, radacina, monteaza, stergere=None):
	"""Resolve the same shared directories for the interactive list and a confirmed removal."""
	global _generatieLocuri
	from Components import HdsJurnalSistem as J
	montari = _montariLocuri(radacina)
	root = next((m for m in reversed(montari) if m[2] == "/"), None)
	if not root or root[3] != "ext4" or not SUBDOSAR_KEXEC.fullmatch(root[1][1:]):
		return False
	ident, curent, _punct, _fs, dev = root
	cmd = parametri(linieComanda(radacina))
	if dev == "/dev/root":
		dev = cmd.get("root", "")
	if not _mmcIntern(dev, radacina) and not re.fullmatch(r"/dev/(?:sd[a-z]+|mmcblk[0-9]+p)[0-9]+", dev):
		return False
	if radacina and monteaza is None:
		return False
	boot, inchide = _deschideBoot(radacina, monteaza, numaiCitire=True)
	if not boot:
		return False
	try:
		sabloane = startupuri(boot, radacina)
		protejate = {curent[1:], cmd.get("rootsubdir", "").strip("/")}
		for nume in (FISIER_STARTUP, O_DATA):
			cale = os.path.join(boot, nume)
			if nume == O_DATA and not os.path.lexists(cale):
				continue
			st = citesteStartup(_citeste(cale, MAXIM_STARTUP + 1))
			if not st or st.get("repetate") or not st["p"].get("root"):
				protejate.add("*")
				continue
			p = st["p"]
			protejate.add(p.get("rootsubdir", "").strip("/"))
			protejate.add(os.path.dirname(p.get("kernel", "").strip("/")))
		chk = bool(chkrootBoot(radacina))
	finally:
		if inchide:
			inchide()
	# A fresh non-recursive mount for removal does not inherit mounts under /boot.
	vederi = {} if stergere else _montate(radacina)
	if dev in vederi:
		dosar, inchide = vederi[dev], None
	else:
		dosar, inchide = (monteaza or _monteazaReal)(_cale(radacina, dev), "ext4")
	if not dosar:
		return False
	try:
		prefix = os.path.dirname(curent[1:])
		baza = os.path.join(dosar, prefix) if prefix else dosar
		if os.path.islink(baza) or os.path.islink(os.path.join(dosar, curent[1:])):
			return False
		if not radacina and not os.path.samefile(os.path.join(dosar, curent[1:]), "/"):
			return False
		dupaLoc = {l["loc"]: l for l in stare["locuri"]}
		# Some managers remove the template when disabling a slot. Only consider
		# an orphan with both etcx and a system tree beside the running image.
		numere = {n for n, _fisier, _date in sabloane}
		for nume in os.listdir(baza):
			m = re.fullmatch(r"linuxrootfs([1-9][0-9]{0,2})", nume)
			if m and m[1] not in numere and m[1] not in dupaLoc:
				sabloane.append((m[1], "", None))
		for n, fisier, date in sabloane:
			if n == "0" or (stergere and n != stergere[0]):
				continue
			if date is None:
				sub = (prefix + "/" if prefix else "") + "linuxrootfs" + n
			else:
				st = citesteStartup(date)
				if not st or st.get("repetate"):
					continue
				p = st["p"]
				sub = p.get("rootsubdir", "")
				if (not SUBDOSAR_KEXEC.fullmatch(sub) or os.path.dirname(sub) != prefix or
					not _aceeasiPartitie(p.get("root"), dev, radacina)):
					continue
			nume = os.path.basename(sub)
			cale = os.path.join(baza, nume)
			if os.path.islink(cale) or not os.path.isdir(cale) or os.path.ismount(cale):
				continue
			info = os.lstat(cale)
			if info.st_dev != os.stat(baza).st_dev:
				continue
			l = dupaLoc.get(n)
			if not l:
				# A disabled image keeps its data but has etcx instead of etc.
				if date is None and (os.path.islink(os.path.join(cale, "sbin")) or not radacinaValida(cale)):
					continue
				etcx = os.path.join(cale, "etcx")
				if not os.path.isdir(etcx) or os.path.islink(etcx) or os.path.lexists(os.path.join(cale, "etc")):
					continue
				l = dict(_rand(n, fisier, date, _(IMAGINE_INACTIVA), strica=True), fel="emmc")
				stare["locuri"].append(l)
			if l.get("date") != date:
				continue
			# Never traverse a second mount below a slot when counting or deleting.
			puncte = [m[2].rstrip("/") + "/" + sub for m in montari if m[0] == ident and m[1] == "/"]
			if any(t == q or t.startswith(q + "/") for _, _, t, _, _ in montari for q in puncte):
				continue
			if not stergere:
				octeti = J._marimeDosar(cale)
				if octeti:
					l["mb"] = max(1, (octeti + 500000) // 1000000)
			if (l.get("acum") or "*" in protejate or sub in protejate or
				(chk and nume == "linuxrootfs1") or nume != "linuxrootfs" + n):
				continue
			# Also reject a slot in use through a bind mount elsewhere.
			if any(d == ident and (s == "/" + sub or s.startswith("/" + sub + "/"))
					for d, s, _, _, _ in montari):
				continue
			semn = (n, date, l["imagine"], info.st_dev, info.st_ino, info.st_ctime_ns)
			if not stergere:
				l["stergere"] = semn
			elif semn == stergere[1]:
				import shutil
				# FAG1612O: optional copy on the HDD first; a failed copy raises and nothing is deleted
				copie = stergere[2] if len(stergere) > 2 else None
				if copie is not None and copie.get("cere"):
					copie["cale"] = _copiazaLoc(cale, n, l.get("imagine"), radacina)
				try:
					shutil.rmtree(cale)
				finally:
					_generatieLocuri += 1
					J.invalideazaSpatiu()
				return True
		return False
	finally:
		if inchide:
			inchide()


def locuriCuSpatiu(stare, radacina=None, monteaza=None):
	if not stare.get("schema") and not stare.get("eroare"):
		try:
			initial = len(stare["locuri"])
			_locuriPartajate(stare, radacina, monteaza)
			if len(stare["locuri"]) != initial:
				stare["locuri"].sort(key=lambda l: int(l["loc"] or 0))
		except (OSError, ImportError) as e:
			_log("slot sizes: %r" % e)
	return stare


def stergeLocPartajat(loc, asteptat, radacina=None, monteaza=None, copie=False):
	"""Re-read both boot selection and directory identity after confirmation. `copie`: a .tar.gz of the slot on the HDD
	first (FAG1612O); nothing is deleted when the copy fails."""
	if not asteptat or not _lockLoc.acquire(False):
		return False, _(STERGE_REFUZ)
	try:
		if _alegereFundal or _OPERATIE.get("lucreaza"):
			return False, _(STERGE_REFUZ)
		stare = locuri(radacina, monteaza)
		if stare.get("schema") or stare.get("eroare"):
			return False, _(STERGE_REFUZ)
		infoCopie = {"cere": bool(copie)}
		if _locuriPartajate(stare, radacina, monteaza, (loc, asteptat, infoCopie)):
			text = _(STERGE_GATA) % loc
			if infoCopie.get("cale"):
				text += " " + _(COPIE_GATA) % infoCopie["cale"]
			return True, text
		return False, _(STERGE_REFUZ)
	except _CopieEsuata as e:
		return False, str(e)
	except Exception as e:
		_log("slot removal: %r" % e)
		return False, _(STERGE_EROARE)
	finally:
		_lockLoc.release()


def stergeLocFundal(loc, asteptat, rezultat, copie=False):
	def lucru():
		_peInterfata(rezultat, *stergeLocPartajat(loc, asteptat, copie=copie))
	try:
		_pePeFir(lucru)
		return True, ""
	except RuntimeError:
		return False, _(STERGE_EROARE)


def randuri(stare):
	"""Row texts, in the order of the slots."""
	rez = []
	for l in stare.get("locuri", []):
		d = {"loc": l["loc"], "imagine": l["imagine"]}
		if l.get("fel") in (LOC_ANDROID_SD, "android-gt"):
			rez.append(l["imagine"])
		elif l.get("fel") == FEL_BA:
			text = _(BA_RAND) % l["imagine"]
			semne = ([(BA_PORNITA)] if l["acum"] else []) + ([BA_CERUTA] if l.get("ceruta") else [])
			if l["imagine"] == stare.get("initiala_jurnal"):
				semne.append(BA_INITIALA)
			if l.get("motiv"):
				semne.append(l["motiv"])
			rez.append(text + (" (" + "; ".join(_(s) for s in semne) + ")" if semne else ""))
		elif l.get("radacina_chkroot"):
			rez.append(_(RAND_RADACINA) % d)
		elif l.get("fara_loc"):
			rez.append(_(RAND_STICK) % d)
		elif l["fel"] == "stick" or l.get("extern"):
			# kexec locations from USB or HDD have the same texts (already translated) as locations from SD card or stick.
			if l["acum"]:
				rez.append(_(RAND_DISC_ACUM) % d)
			elif l.get("strica"):
				rez.append(_(RAND_DISC_STRICAT) % d)
			elif l.get("motiv"):
				d["motiv"] = _(l["motiv"])
				rez.append(_(RAND_DISC_REFUZ) % d)
			else:
				rez.append(_(RAND_DISC) % d)
		elif l["acum"]:
			rez.append(_(RAND_ACUM) % d)
		elif l.get("strica"):
			rez.append(_(RAND_STRICAT) % d)
		elif l.get("motiv") and l.get("fel") == FEL_CHKROOT:
			# MLB0912A: in memory, with the reason (current image at root, partition unread).
			d["motiv"] = _(l["motiv"])
			rez.append(_(RAND_REFUZ) % d)
		else:
			rez.append(_(RAND) % d)
		if l.get("mb"):
			rez[-1] = "%d MB   %s" % (l["mb"], rez[-1])
	return rez


def maiMulteDiscuri(stare):
	"""A location is not selectable because multiple disks are inserted: list is worth refreshing when disks are changed."""
	return any(l.get("motiv") == MOTIV_DISCURI for l in stare.get("locuri", []))


def nota(stare):
	"""Text below the list."""
	if stare.get("limita_usb_gt"):
		return _("Meniul de pornire GT Media acceptă cel mult %d imagini pe stick. Alege imaginea din acel meniu.") % stare["limita_usb_gt"]
	if stare.get("schema") == FEL_BA:
		return (_(stare["motiv_ba"]) + " " if stare.get("motiv_ba") else "") + _(BA_NOTA)
	lista = stare.get("locuri", [])
	if stare.get("gtmedia"):
		if any(l["fel"] == LOC_ANDROID_SD for l in lista):
			return _(NOTA_ANDROID_SD)
		if stare.get("preferinte_gt"):
			from Components.HdsGtMediaBoot import MOTIV_MENIU
			return _(MOTIV_MENIU)
	if any(l["alegere"] for l in lista):
		text = [_(NOTA_DISC if any((l["fel"] == "stick" or l.get("extern")) and
			not l.get("fara_loc") for l in lista) else NOTA)]
	elif any(l.get("motiv") for l in lista):
		text = []
	elif stare.get("eroare") and all(l.get("fara_loc") for l in lista):
		# the boot partition or the one of the images could not be read: nothing is known about other images
		text = [_(NEVERIFICAT)]
	else:
		text = [_(NICIUNA)]
	if maiMulteDiscuri(stare):
		text.append(_(NOTA_DISCURI))
	if any(l.get("blocheaza") for l in lista):
		text.append(_(NOTA_RADACINA))
	elif any(l.get("fara_loc") for l in lista):
		text.append(_(PE_STICK))
	if stare.get("o_data"):
		text.append(_(NOTA_O_DATA))
	cazut = stare.get("cazut")
	if cazut:
		# first: is the reason why the user is in a different image than the selected one. When the note already says what
		# to do (You can select it again, select the image again), it takes the place of the usual prompt (NOTE / NOTA_DISC),
		# to fit in the screen box.
		sablon = {"disc": NOTA_CAZUT_DISC, "recovery_usb": NOTA_CAZUT_RECOVERY_USB}.get(cazut["fel"], NOTA_CAZUT_DOSAR)
		try:
			primul = [_(sablon) % cazut]
		except (KeyError, ValueError, TypeError):
			# a translation with other keys does not stop the list: Romanian text.
			primul = [sablon % cazut]
		if cazut.get("alege"):
			primul.append(_(NOTA_CAZUT_ALEGE))
		if (cazut.get("alege") or cazut["fel"] == "recovery_usb") and text and text[0] in (_(NOTA), _(NOTA_DISC)):
			text = text[1:]
		text = primul + text
	return " ".join(text)


def intrebare(l, tradu=None):
	"""Question before rebooting into the `l` location (row from locations() or from public()): QUESTION, plus
	AVERTISMENT_DISCURI when the location is selected with multiple disks inserted (MBT0412A). `tradu`: web page translation."""
	t = tradu or _
	if l.get("fel") == LOC_ANDROID_SD:
		return t(INTREBARE_ANDROID_SD)
	text = t(INTREBARE) % l["imagine"]
	if l.get("fel") == "android-gt":
		text += " " + t(NOTA_ANDROID_GT)
	if l.get("discuri"):
		text += " " + t(AVERTISMENT_DISCURI)
	return text


def textRefuz(l):
	"""Why location `l` is not chosen: text on screen, at OK, and from web."""
	if l.get("motiv") == MOTIV_DISCURI:
		return _(REFUZ_DISCURI)
	if l.get("motiv") == MOTIV_FORMA:
		return _(REFUZ_FORMA) % l["loc"]
	if l.get("motiv"):
		return _(REFUZ_MOTIV) % {"loc": l["loc"], "motiv": _(l["motiv"])}
	return _(REFUZ) % l["loc"]


def publice(stare):
	"""State without file bytes, for web."""
	return {"pe_stick": stare.get("pe_stick", False), "eroare": stare.get("eroare", False),
		"schema": stare.get("schema"), "cerere": stare.get("cerere"), "implicit": stare.get("implicit"),
		"titlu": _(BA_BUTON) if stare.get("schema") == FEL_BA else "",
		"contract_urmatoare": stare.get("contract_urmatoare"),
		"mai_multe_discuri": maiMulteDiscuri(stare),
		"locuri": [{"loc": l["loc"], "imagine": l["imagine"], "acum": l["acum"], "alegere": l["alegere"],
			"sterge": bool(l.get("stergere")), "pastreaza": bool(l.get('pastreaza')), "pregatire": bool(l.get("pregatire")),
			"ceruta": bool(l.get("ceruta")), "implicit": l.get("implicit"),
			"buton": _(OPRIRE_SD) if l["fel"] == LOC_ANDROID_SD else _(BA_BUTON) if l.get("pregatire") else "",
			"fel": l["fel"], "strica": bool(l.get("strica")), "discuri": bool(l.get("discuri")),
			"refuz": "" if l["acum"] or l["alegere"] or not (l.get("strica") or l.get("motiv")) else textRefuz(l)}
			for l in stare.get("locuri", [])],
		"randuri": randuri(stare), "nota": nota(stare),
		"incarcator": {"loc": LOC_INCARCATOR, "rand": _(RAND_INCARCATOR)} if stare.get("incarcator") else None}


# ------------------------------------------------------------------ writing

class _OfertaBoot(str):
	"""Keep the error string API. Only the confirmation callback receives the snapshot."""


def _spatiuDisc(cale):
	try:
		s = os.statvfs(cale)
		bloc = s.f_frsize or s.f_bsize
		return s.f_bavail * bloc, bloc
	except (AttributeError, OSError):
		return None, 1


def _necesarBoot(boot, plan, bloc):
	# A replacement needs the whole temporary file before releasing the old blocks.
	def alocat(n):
		return (n + bloc - 1) // bloc * bloc

	varf = folosit = 0
	for nume, date in plan:
		folosit += alocat(len(date))
		varf = max(varf, folosit)
		try:
			folosit -= alocat(os.path.getsize(os.path.join(boot, nume)))
		except OSError:
			pass
	return varf


def _inventarBackup(sursa):
	"""Snapshot regular files and directories only. Never follow links or cross mounts."""
	disc = os.stat(os.path.dirname(sursa)).st_dev
	lista = []

	def adauga(rel):
		cale = os.path.join(sursa, rel) if rel else sursa
		s = os.lstat(cale)
		dosar = stat.S_ISDIR(s.st_mode)
		if s.st_dev != disc or not (dosar or rel and stat.S_ISREG(s.st_mode)):
			raise OSError("invalid backup entry")
		# FAT inode numbers can change when a temporary boot mount is reopened.
		lista.append((rel, dosar, s.st_size, s.st_mtime_ns))
		if dosar:
			for nume in sorted(os.listdir(cale)):
				adauga(os.path.join(rel, nume))

	adauga("")
	return disc, lista


def _discBackup(boot, radacina, inventar, ales=None):
	montari = []
	for rand in _text(_cale(radacina, "proc/mounts")).splitlines():
		c = rand.split()
		if len(c) < 4 or "rw" not in c[3].split(",") or not re.fullmatch(r"/dev/sd[a-z]+[0-9]*", c[0]):
			continue
		punct = c[1].replace("\\040", " ")
		if re.fullmatch(r"/media/[^/]+", punct) and punct not in ("/media/.", "/media/.."):
			montari.append((punct, c[0]))
	for punct, dev in sorted(montari, key=lambda x: x[0] != "/media/hdd"):
		cale = _cale(radacina, punct)
		try:
			s = os.lstat(cale)
			if not stat.S_ISDIR(s.st_mode) or not os.access(cale, os.W_OK):
				continue
			if not radacina and (s.st_dev == os.stat(boot).st_dev or
					(s.st_dev != os.stat(dev).st_rdev and not os.path.ismount(cale))):
				continue
			identitate = (punct, dev, s.st_dev, s.st_ino)
			if ales is not None:
				if identitate == ales:
					return identitate
				continue
			liber, bloc = _spatiuDisc(cale)
			necesar = sum(bloc if dosar else (n + bloc - 1) // bloc * bloc for _, dosar, n, *_ in inventar[1])
			if liber is not None and liber >= necesar:
				return identitate
		except OSError:
			continue


def _md5Boot(cale):
	md5 = hashlib.md5()
	with open(cale, "rb") as f:
		for date in iter(lambda: f.read(65536), b""):
			md5.update(date)
	return md5.digest()


def _mutaBackup(boot, radacina, oferta):
	import shutil
	import tempfile
	disc, inventar, destinatie, _ = oferta
	sursa = os.path.join(boot, "backup")
	suport = _cale(radacina, disc[0])
	dest = _cale(radacina, destinatie)
	temp = tempfile.mkdtemp(prefix=".hds-boot-", dir=suport)
	try:
		for rel, dosar, *_ in inventar[1][1:]:
			src, dst = os.path.join(sursa, rel), os.path.join(temp, rel)
			if dosar:
				os.mkdir(dst, 0o700)
				continue
			with open(src, "rb") as f, open(dst, "xb") as g:
				shutil.copyfileobj(f, g, 65536)
				g.flush()
				os.fsync(g.fileno())
		if os.path.lexists(dest) or not _discBackup(boot, radacina, inventar, disc):
			raise OSError("destination changed")
		for rel, dosar, *_ in inventar[1]:
			if not dosar and _md5Boot(os.path.join(sursa, rel)) != _md5Boot(os.path.join(temp, rel)):
				raise OSError("MD5")
		os.rename(temp, dest)
	except (OSError, RecursionError):
		shutil.rmtree(temp, ignore_errors=True)
		raise
	# Keep the entire verified copy even if removing an original fails.
	if hasattr(os, "sync"):
		os.sync()
	if not _discBackup(boot, radacina, inventar, disc) or _inventarBackup(sursa) != inventar:
		raise OSError("backup or disk changed")
	for rel, dosar, *_ in reversed(inventar[1]):
		(os.rmdir if dosar else os.unlink)(os.path.join(sursa, rel) if rel else sursa)
	_log("backup -> %s" % dest)


def _bootPlin(boot, radacina, mutare=None):
	nume = "/data" if boot == _cale(radacina, "data") else "/boot"
	mari = []
	oferta = None
	try:
		with os.scandir(boot) as intrari:
			for f in intrari:
				if f.is_file(follow_symlinks=False):
					mari.append((f.stat().st_size, f.name))
		inventar = _inventarBackup(os.path.join(boot, "backup"))
		fisiere = [(n, "backup/" + rel.replace(os.sep, "/")) for rel, dosar, n, *_ in inventar[1] if not dosar]
		mari.extend(fisiere)
		disc = any(n for n, _ in fisiere) and _discBackup(boot, radacina, inventar)
		if disc:
			dest = disc[0] + "/backup"
			numar = 0
			while os.path.lexists(_cale(radacina, dest)):
				numar += 1
				dest = disc[0] + "/backup-boot-%d" % numar
			oferta = (disc, inventar, dest, _spatiuDisc(boot)[0])
	except (OSError, RecursionError):
		pass
	if oferta and mutare and mutare[:3] == oferta[:3]:
		try:
			_mutaBackup(boot, radacina, oferta)
			return None
		except (OSError, RecursionError) as exc:
			_log("backup: %r" % exc)
			return _("Mutarea sau verificarea MD5 a copiei a eșuat. Verifică discul și încearcă din nou.")
	text = _("Nu este loc suficient în %s.") % nume
	for n, cale in sorted(mari, reverse=True)[:3]:
		text += "\n%s (%d KiB)" % (cale, (n + 1023) // 1024)
	if oferta:
		text = _OfertaBoot(text + "\n" + _("Mut %s/backup în %s și continui alegerea? Verific copia prin MD5 înainte să șterg originalul.") % (nume, dest))
		text.mutare = oferta
	elif any(cale.startswith("backup/") for _, cale in mari):
		text += "\n" + _("Conectează un HDD sau un stick USB cu spațiu liber și încearcă din nou.")
	return text


def _pregatesteBoot(boot, plan, radacina, mutare):
	for nume, date in plan:
		temp = os.path.join(boot, NOU if nume == FISIER_STARTUP else nume + ".nou")
		try:
			s = os.lstat(temp)
			if stat.S_ISREG(s.st_mode) and not s.st_size:
				os.unlink(temp)
		except OSError:
			pass
	liber, bloc = _spatiuDisc(boot)
	# A real ENOSPC (e.g. directory allocation) can precede a zero free block count.
	# Honor that offer too, unless the user has already freed space in the meantime.
	neschimbat = mutare and (liber is None or mutare[3] is not None and liber <= mutare[3])
	if neschimbat or liber is not None and liber < _necesarBoot(boot, plan, bloc):
		mesaj = _bootPlin(boot, radacina, mutare)
		if mesaj:
			return mesaj
		liber, bloc = _spatiuDisc(boot)
		if liber is not None and liber < _necesarBoot(boot, plan, bloc):
			return _bootPlin(boot, radacina)


def _scrieAtomic(dosar, nume, date):
	"""Flush the new file before replacing the target and verify the result."""
	temp = os.path.join(dosar, NOU if nume == FISIER_STARTUP else nume + ".nou")
	tinta = os.path.join(dosar, nume)
	try:
		with open(temp, "wb") as f:
			f.write(date)
			f.flush()
			os.fsync(f.fileno())
		os.replace(temp, tinta)
	except OSError:
		try:
			os.unlink(temp)
		except OSError:
			pass
		raise
	try:
		fd = os.open(dosar, os.O_RDONLY)
		try:
			os.fsync(fd)
		finally:
			os.close(fd)
	except OSError:
		pass
	if hasattr(os, "sync"):
		os.sync()
	try:
		fd = os.open(tinta, os.O_RDONLY)
		try:
			os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED)
		finally:
			os.close(fd)
	except (AttributeError, OSError):
		pass
	return _citeste(tinta, MAXIM_STARTUP + 1) == date


def _restaureazaStartup(boot, vechi):
	if vechi != ABSENT:
		return _scrieAtomic(boot, FISIER_STARTUP, vechi)
	try:
		os.unlink(os.path.join(boot, FISIER_STARTUP))
	except FileNotFoundError:
		pass
	if hasattr(os, "sync"):
		os.sync()
	return not os.path.exists(os.path.join(boot, FISIER_STARTUP))


# ------------------------------------------------------------------ Qviart DUAL 4K: partitia flag


SEMN_ALEGERE = "var/run/hds-startup-in-asteptare.json"


def _semnAlegere(vechi, nou, radacina=None, gt_uuid=None):
	"""Keep rollback data in RAM for the current Linux boot only."""
	boot_id = _text(_cale(radacina, "proc/sys/kernel/random/boot_id"), 80).strip()
	if not re.fullmatch(r"[0-9a-fA-F-]{36}", boot_id):
		_log("revenire STARTUP: boot_id indisponibil")
		return gt_uuid is None
	cale = _cale(radacina, SEMN_ALEGERE)
	date = {"boot_id": boot_id, "cmdline": linieComanda(radacina),
		"vechi": base64.b64encode(vechi).decode("ascii"), "nou": base64.b64encode(nou).decode("ascii")}
	if gt_uuid:
		date["gt_uuid"] = gt_uuid
	try:
		os.makedirs(os.path.dirname(cale), exist_ok=True)
		with open(cale + ".nou", "w") as f:
			json.dump(date, f)
			f.flush()
			os.fsync(f.fileno())
		os.replace(cale + ".nou", cale)
		return True
	except (OSError, ValueError) as e:
		_log("revenire STARTUP: %r" % e)
		return False


def reiaPornireIntrerupta(radacina=None, monteaza=None):
	"""Restores selection before a failed exit. Does not touch a selection written in the meantime by another program."""
	if os.path.exists(_cale(radacina, DREAM_JURNAL)):
		return _dreamInapoi(radacina)
	cale = _cale(radacina, SEMN_ALEGERE)
	if not os.path.exists(cale):
		return False
	boot, demonteaza = None, None
	try:
		date = json.loads(_text(cale, 20000))
		if not isinstance(date, dict):
			raise ValueError("invalid STARTUP journal")
		if (date.get("boot_id") != _text(_cale(radacina, "proc/sys/kernel/random/boot_id"), 80).strip() or
			date.get("cmdline") != linieComanda(radacina)):
			os.unlink(cale)
			return False
		vechi = base64.b64decode(date["vechi"], validate=True)
		nou = base64.b64decode(date["nou"], validate=True)
		if not nou or len(nou) > MAXIM_STARTUP or len(vechi) > MAXIM_STARTUP:
			raise ValueError("invalid STARTUP journal")
		if "gt_uuid" in date:
			pref = (_stareGtMedia(radacina, "0") or {}).get("preferinte_gt")
			if (not pref or pref["uuid"] != date["gt_uuid"] or nou != pref["optiuni"]["0"] or
				vechi not in pref["optiuni"].values()):
				return False
			boot = pref["boot"]
		else:
			boot, demonteaza = _deschideBoot(radacina, monteaza)
		if not boot:
			return False
		if _citeste(os.path.join(boot, FISIER_STARTUP), MAXIM_STARTUP + 1) != nou:
			os.unlink(cale)
			return False
		if vechi != nou and not _restaureazaStartup(boot, vechi):
			return False
		os.unlink(cale)
		_log("STARTUP pus inapoi dupa iesirea intrerupta in aceeasi pornire")
		return True
	except (OSError, ValueError, KeyError, TypeError) as e:
		_log("reluarea pornirii: %r" % e)
		return False
	finally:
		if demonteaza:
			demonteaza()


# Dream GPT: /data contains STARTUP_N and bootloader menu configuration.
# Selection belongs to the backend common to screen and /power page.
DREAM_CONFIG = "bootconfig.txt"
DREAM_JURNAL = "var/run/hds-dreamboot-in-asteptare.json"


def _dreamBoot(radacina=None):
	if not (_masiniReceptor(radacina) & {"dreamone", "dreamtwo"}):
		return None
	d = _cale(radacina, "data")
	return d if os.path.isfile(os.path.join(d, DREAM_CONFIG)) else None


def _dreamSectiune(config, startup):
	"""Index of the section that boots the STARTUP partition, independent of location order."""
	if not startup or startup.get("repetate"):
		return None
	p = startup["p"]
	m = re.fullmatch(r"/dev/mmcblk([01])p([1-9][0-9]*)", p.get("root", ""))
	if not m:
		return None
	sectiuni = re.split(br"(?m)^\[[^\r\n]+\]\r?$", config)[1:]
	potrivite = []
	for i, sectiune in enumerate(sectiuni):
		comenzi = re.findall(br"(?m)^cmd=([^\r\n]+)", sectiune)
		if len(comenzi) != 1:
			continue
		cmd = comenzi[0].decode("ascii", "replace")
		if p.get("rootsubdir"):
			bun = ("root=" + p["root"] in cmd.split() and
				"rootsubdir=" + p["rootsubdir"] in cmd.split())
		elif m[1] == "0":
			bun = bool(re.search(r"\bmmc\s+1:" + m[2] + r"\b", cmd))
		else:
			bun = bool(re.search(r"\bmmc\s+0:1\b", cmd) and re.search(r"/kernel" + m[2] + r"\.img\b", cmd))
		if bun:
			potrivite.append(i)
	return potrivite[0] if len(potrivite) == 1 else None


def _dreamLocuri(radacina=None, monteaza=None, numai=None):
	boot = _dreamBoot(radacina)
	rez = {"locuri": [], "pe_stick": False, "eroare": False, "schema": "dream-gpt"}
	config = _citeste(os.path.join(boot, DREAM_CONFIG), MAXIM_STARTUP + 1) if boot else None
	if not config or len(config) > MAXIM_STARTUP:
		rez["eroare"] = True
		return rez
	cmd = parametri(linieComanda(radacina))
	for n, fisier, date in startupuri(boot, radacina):
		if numai is not None and str(numai) != n:
			continue
		st = citesteStartup(date)
		idx = _dreamSectiune(config, st)
		if idx is None:
			continue
		p = st["p"]
		d, demonteaza = None, None
		try:
			d, demonteaza = (monteaza or _monteazaReal)(
				_cale(radacina, p["root"]) if radacina else p["root"], "ext4", OPTIUNI_CITIRE)
			if not d:
				rez["eroare"] = True
				continue
			sub = p.get("rootsubdir", "")
			if sub and not re.fullmatch(r"linuxrootfs[1-9][0-9]*", sub):
				continue
			sistem = os.path.join(d, sub)
			if not os.path.isdir(os.path.join(sistem, "etc")):
				continue
			acum = cmd.get("root") == p["root"] and cmd.get("rootsubdir", "") == sub
			bun = radacinaValida(sistem)
			rez["locuri"].append({"loc": n, "fel": "dream-gpt", "imagine": numeImagine(sistem),
				"acum": acum, "alegere": bool(bun and not acum), "strica": not bun,
				"fisier": fisier, "date": date, "sectiune": idx, "config": config})
			if acum and p["root"].startswith("/dev/mmcblk1"):
				rez["pe_stick"] = True
		except (IOError, OSError) as e:
			_log("Dream GPT: %r" % (e,))
			rez["eroare"] = True
		finally:
			if demonteaza:
				demonteaza()
	return rez


def _dreamAlege(loc, radacina, monteaza, asteptat, mutare=None):
	lista = _dreamLocuri(radacina, monteaza, numai=loc)["locuri"]
	if not lista:
		return False, _(NEGASIT)
	l = lista[0]
	if asteptat is not None and (l["date"], l["imagine"]) != asteptat:
		return False, _(NEGASIT)
	if l["acum"]:
		return False, _(DEJA)
	if not l["alegere"]:
		return False, textRefuz(l)
	boot = _dreamBoot(radacina)
	config = l["config"]
	if len(re.findall(br"(?m)^default=[0-9]+\r?$", config)) != 1:
		return False, _(EROARE)
	nou_config = re.sub(br"(?m)^(default=)[0-9]+(?=\r?$)", lambda m: m[1] + str(l["sectiune"]).encode(), config)
	vechi = _citeste(os.path.join(boot, FISIER_STARTUP), MAXIM_STARTUP + 1)
	vechi = ABSENT if vechi is None else vechi
	# Reread after mounting location: we do not overwrite a generation changed in the meantime.
	if (_citeste(os.path.join(boot, l["fisier"]), MAXIM_STARTUP + 1) != l["date"] or
		_citeste(os.path.join(boot, DREAM_CONFIG), MAXIM_STARTUP + 1) != config):
		return False, _(NEGASIT)
	plan = ((FISIER_STARTUP, l["date"]), (DREAM_CONFIG, nou_config))
	mesaj = _pregatesteBoot(boot, plan, radacina, mutare)
	if mesaj:
		return False, mesaj
	jurnal = {"boot_id": _text(_cale(radacina, "proc/sys/kernel/random/boot_id"), 80).strip(),
		"cmdline": linieComanda(radacina), "vechi": [base64.b64encode(x).decode("ascii") for x in (vechi, config)],
		"nou": [base64.b64encode(x).decode("ascii") for x in (l["date"], nou_config)]}
	cale = _cale(radacina, DREAM_JURNAL)
	scriere = False
	try:
		os.makedirs(os.path.dirname(cale), exist_ok=True)
		with open(cale + ".nou", "w") as f:
			json.dump(jurnal, f)
			f.flush()
			os.fsync(f.fileno())
		os.replace(cale + ".nou", cale)
		scriere = True
		if not _scrieAtomic(boot, FISIER_STARTUP, l["date"]):
			raise OSError("STARTUP")
		if not _scrieAtomic(boot, DREAM_CONFIG, nou_config):
			raise OSError("bootconfig")
		return True, l["imagine"]
	except (IOError, OSError) as e:
		_log("Dream GPT alegere: %r" % (e,))
		try:
			if not _restaureazaStartup(boot, vechi) or not _scrieAtomic(boot, DREAM_CONFIG, config):
				raise OSError("restaurare incompleta")
			if os.path.exists(cale):
				os.unlink(cale)
		except (IOError, OSError) as eroare:
			_log("Dream GPT revenire: %r" % (eroare,))
			return False, _(EROARE)
		if scriere and e.errno == errno.ENOSPC:
			return False, _bootPlin(boot, radacina)
		return False, _(EROARE)


def _dreamInapoi(radacina=None):
	cale = _cale(radacina, DREAM_JURNAL)
	boot = _dreamBoot(radacina)
	try:
		j = json.loads(_text(cale, 30000))
		if (j["boot_id"] != _text(_cale(radacina, "proc/sys/kernel/random/boot_id"), 80).strip() or
			j["cmdline"] != linieComanda(radacina)):
			os.unlink(cale)
			return False
		if not boot:
			return False
		vechi = [base64.b64decode(x, validate=True) for x in j["vechi"]]
		nou = [base64.b64decode(x, validate=True) for x in j["nou"]]
		if len(vechi) != 2 or len(nou) != 2:
			return False
		curent = [_citeste(os.path.join(boot, n), MAXIM_STARTUP + 1) for n in (FISIER_STARTUP, DREAM_CONFIG)]
		# Even a transaction interrupted between the two writes can be restored.
		if any(c not in (v, n, None if v == ABSENT else v) for c, v, n in zip(curent, vechi, nou)):
			return False
		if not _restaureazaStartup(boot, vechi[0]) or not _scrieAtomic(boot, DREAM_CONFIG, vechi[1]):
			return False
		os.unlink(cale)
		return True
	except (IOError, OSError, ValueError, KeyError, TypeError) as e:
		_log("Dream GPT inapoi: %r" % (e,))
		return False


def _dual(radacina=None):
	"""(command line, partition flag device) on Qviart DUAL 4K: MACHINEBUILD=dual and OEM=dags in command line,
	and in blkdevparts flag (1 MiB), linuxkernel1-4 and rootfs. None on any other receiver."""
	cmd = parametri(linieComanda(radacina))
	if cmd.get("MACHINEBUILD") != "dual" or cmd.get("OEM") != "dags":
		return None
	blk = cmd.get("blkdevparts", "")
	dev, marime = dispozitivPartitie(blk, FLAG_PARTITIE)
	if not dev or marime != FLAG_MARIME or not dispozitivPartitie(blk, "rootfs")[0]:
		return None
	if not all(dispozitivPartitie(blk, "linuxkernel%d" % k)[0] for k in FLAG_LOCURI):
		return None
	return cmd, dev


def _flagSigur(dev, radacina=None):
	"""Write path of flag partition, only if it is indeed it: /dev/mmcblk0pN, in /proc/partitions with 1 MiB,
	/dev/block/by-name/flag (when it exists) leads to it and is a block device (on the fake receiver for tests: a regular
	file). None otherwise."""
	if not re.fullmatch(r"/dev/mmcblk0p[1-9][0-9]*", dev or ""):
		return None
	if not any(len(c) == 4 and c[3] == dev[5:] and c[2] == str(FLAG_MARIME // 1024)
		for c in (rand.split() for rand in _text(_cale(radacina, "proc/partitions")).splitlines())):
		return None
	cale = _cale(radacina, dev)
	legatura = _cale(radacina, FLAG_LEGATURA)
	if os.path.lexists(legatura) and os.path.realpath(legatura) != os.path.realpath(cale):
		return None
	try:
		mod = os.stat(cale).st_mode
	except OSError:
		return None
	bun = stat.S_ISREG(mod) if radacina else stat.S_ISBLK(mod)
	return cale if bun else None


def _citesteFlag(cale):
	"""First byte of flag partition (0-255) or None."""
	d = _citeste(cale, 1)
	return d[0] if d and len(d) == 1 else None


def _scrieFlag(cale, valoare):
	"""A single byte at the beginning of the partition: without O_CREAT (a wrong path does not become a new file) and without O_TRUNC;
	fsync, then read back. True if identical."""
	if isinstance(valoare, bool) or not isinstance(valoare, int) or not 0 <= valoare <= 255:
		return False
	fd = os.open(cale, os.O_WRONLY | getattr(os, "O_BINARY", 0))
	try:
		if os.lseek(fd, 0, os.SEEK_SET) != 0 or os.write(fd, bytes((valoare,))) != 1:
			return False
		os.fsync(fd)
	finally:
		os.close(fd)
	try:
		fd = os.open(cale, os.O_RDONLY)
		try:
			os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED)
		finally:
			os.close(fd)
	except (AttributeError, OSError):
		pass
	return _citesteFlag(cale) == valoare


def _locuriFlag(dual, radacina=None, monteaza=None, numai=None):
	"""DUAL 4K locations from blkdevparts: 1-4 in rootfs/linuxrootfsK (like SF8008 locations), then Android (location 0)
	when boot partition has a valid uImage kernel. Without STARTUP files."""
	cmd = dual[0]
	blk = cmd["blkdevparts"]
	rad, _m = dispozitivPartitie(blk, "rootfs")
	rez = {"locuri": [], "pe_stick": False, "eroare": False}
	emmc = []
	for k in FLAG_LOCURI:
		if numai is not None and str(numai) != str(k):
			continue
		nucleu, marime = dispozitivPartitie(blk, "linuxkernel%d" % k)
		emmc.append((str(k), FLAG_PARTITIE, b"flag=%d\n" % k, (str(k), nucleu, marime, rad, "linuxrootfs%d" % k)))
	_locuriEmmc(rez, emmc, cmd, _montate(radacina), radacina, monteaza)
	for l in rez["locuri"]:
		l["fel"] = "flag"
	if numai is None or str(numai) == str(LOC_ANDROID):
		nucleu, marime = dispozitivPartitie(blk, "boot")
		if nucleu and dispozitivPartitie(blk, "system")[0] and nucleuValid(_cale(radacina, nucleu), marime):
			rez["locuri"].append({"loc": str(LOC_ANDROID), "fel": "flag", "imagine": ANDROID, "acum": False,
				"alegere": True, "strica": False, "fisier": FLAG_PARTITIE, "date": b"flag=0\n"})
	rez["locuri"].sort(key=lambda l: int(l["loc"]))
	return rez


def _alegeFlag(l, radacina=None):
	"""Write location number (0-4) in the first byte of the flag partition. (True, image) or (False, reason)."""
	dual = _dual(radacina)
	loc = str(l.get("loc", ""))
	valoare = int(loc) if loc.isdigit() and len(loc) == 1 else -1
	if not dual or not (valoare == LOC_ANDROID or valoare in FLAG_LOCURI):
		return False, _(EROARE)
	cale = _flagSigur(dual[1], radacina)
	if not cale:
		return False, _(EROARE)
	vechi = None
	try:
		vechi = _citesteFlag(cale)
		if vechi is None:
			return False, _(EROARE)
		if not _scrieFlag(cale, valoare):
			_scrieFlag(cale, vechi)
			return False, _(EROARE)
	except (IOError, OSError) as e:
		_log("flag: %r" % e)
		if vechi is not None:
			try:
				_scrieFlag(cale, vechi)
			except (IOError, OSError):
				pass
		return False, _(EROARE)
	del _flagVechi[:]
	_flagVechi.append((dual[1], vechi))
	_log("flag = %d (%s), inainte %d" % (valoare, l["imagine"], vechi))
	return True, l["imagine"]


def _inapoiFlag(radacina=None):
	"""Flag byte from before the last selection, put back. True if restored."""
	dual = _dual(radacina)
	if not dual or not _flagVechi or _flagVechi[0][0] != dual[1]:
		return False
	cale = _flagSigur(dual[1], radacina)
	if not cale:
		return False
	try:
		ok = _scrieFlag(cale, _flagVechi[0][1])
	except (IOError, OSError) as e:
		_log("flag inapoi: %r" % e)
		return False
	if ok:
		del _flagVechi[:]
	_log("flag pus inapoi: %s" % ok)
	return ok


def opresteAndroidSD(sesiune, asteptat, radacina=None, **optiuni):
	"""The C20 SD-first hook has no one-shot Android selector."""
	from Components import HdsAlimentare
	st = _stareGtMedia(radacina, LOC_ANDROID_SD)
	if not st or not any((l["date"], l["imagine"]) == asteptat for l in st["locuri"]):
		return False
	return HdsAlimentare.deschide(sesiune, "oprire", **optiuni)


def _alegeGtMedia(st, loc, asteptat, radacina):
	from Components.HdsGtMediaBoot import MOTIV_MENIU
	pref = st.get("preferinte_gt")
	l = next((x for x in st["locuri"] if x["loc"] == str(loc)), None)
	if not pref or not l or not (l["fel"] == "android-gt" or l.get("pastreaza")):
		return False, _(MOTIV_MENIU)
	if asteptat is not None and (l["date"], l["imagine"]) != asteptat:
		return False, _(NEGASIT)
	boot, vechi, nou = pref["boot"], pref["activ"], pref["optiuni"][l["loc"]]
	# The USB menu matches complete records. STARTUP_ONCE is reserved for recovery.
	if not l.get("pastreaza") and not _semnAlegere(vechi, nou, radacina, gt_uuid=pref["uuid"]):
		return False, _(EROARE)
	try:
		if (_citeste(os.path.join(boot, FISIER_STARTUP)) != vechi or
			_citeste(os.path.join(boot, l["fisier"])) != nou or os.path.lexists(os.path.join(boot, O_DATA))):
			return False, _(EROARE)
		if nou == vechi or _scrieAtomic(boot, FISIER_STARTUP, nou):
			return True, l["imagine"]
	except OSError as e:
		_log("GT Media STARTUP: %r" % e)
	try:
		if _citeste(os.path.join(boot, FISIER_STARTUP)) == nou:
			_restaureazaStartup(boot, vechi)
	except OSError as e:
		_log("GT Media rollback: %r" % e)
	return False, _(EROARE)


def alege(loc, radacina=None, monteaza=None, asteptat=None, revenire=False, mutare=None):
	"""Write STARTUP from STARTUP_<loc> after re-verifying the location. (True, image) or (False, reason)."""
	if not _lockLoc.acquire(False):
		return False, _(EROARE)
	try:
		return _alegeLoc(loc, radacina, monteaza, asteptat, revenire, mutare)
	finally:
		_lockLoc.release()


def _alegeLoc(loc, radacina, monteaza, asteptat, revenire, mutare=None):
	if _dreamBoot(radacina):
		return _dreamAlege(loc, radacina, monteaza, asteptat, mutare)
	gtmedia = _stareGtMedia(radacina, loc)
	if gtmedia is not None:
		return _alegeGtMedia(gtmedia, loc, asteptat, radacina)
	stare = locuri(radacina, monteaza, numai=loc)
	gasit = [l for l in stare["locuri"] if l["loc"] == str(loc)]
	if not gasit:
		return False, _(NEGASIT)
	l = gasit[0]
	if asteptat is not None and (l.get("date"), l["imagine"]) != asteptat:
		return False, _(NEGASIT)
	if l["acum"]:
		stare = locuri(radacina, monteaza)
		curente = [x for x in stare['locuri'] if x['loc'] == str(loc) and x.get('pastreaza')]
		if not curente or curente[0].get('date') != l.get('date'):
			return False, _(DEJA)
		l = curente[0]
	if not l["alegere"] and not l.get('pastreaza'):
		return False, textRefuz(l)
	if l["fel"] == "flag":
		return _alegeFlag(l, radacina)
	boot, demonteaza = _deschideBoot(radacina, monteaza)
	if not boot:
		return False, _(EROARE)
	try:
		date = _citeste(os.path.join(boot, l["fisier"]), MAXIM_STARTUP + 1)
		st, cmd = citesteStartup(date), parametri(linieComanda(radacina))
		if date != l["date"]:
			return False, _(EROARE)
		scris = date   # MBT0412A: STARTUP_N exact, or with root=UUID= (_stableRoot) when multiple disks are present.
		if l["fel"] == "android-fastboot":
			if not _androidFastboot(boot, cmd, radacina):
				return False, _(EROARE)
		elif l["fel"] == "emmc":
			if not _verificaNativ(st, cmd, radacina):
				return False, _(EROARE)
		elif l["fel"] == FEL_CHKROOT:
			# MLB0912A: same file, same form; location was re-verified by locations(only=loc) above.
			c = verificaChkroot(st, cmd, radacina)
			if not c or c[3] != l.get("radacina") or c[0] != str(loc):
				return False, _(EROARE)
		elif l["fel"] == "kexec":
			nou = _locKexec(str(loc), l["fisier"], date, cmd,
				_montate(radacina), radacina, monteaza)
			valida_acum = bool(nou and l.get('pastreaza') and nou.get('acum') and not nou.get('strica') and not nou.get('motiv'))
			if (not nou or not (nou["alegere"] or valida_acum) or nou.get("radacina") != l.get("radacina") or
				nou["imagine"] != l["imagine"]):
				return False, textRefuz(nou) if nou else _(NEGASIT)
			if nou.get("discuri"):
				# kexec initramfs searches for UUID= with blkid; kernel= is counted from partition root, so it remains valid.
				uuid = _uuidUnic(nou["radacina"], radacina)
				scris = (_cuRadacina(date, "UUID=" + uuid) if uuid else None) or date
				if scris == date:
					_log("mai multe discuri, %s: fara UUID unic, deci copia exacta a locului" % nou["radacina"])
		elif not verificaDisc(st, cmd, radacina):
			return False, _(EROARE)
		if l["fel"] == "stick":
			# Disk can be removed or UUID can point to another medium between read and
			# selection. We reread the system too, not just the STARTUP form.
			discuri, part = discuriScoase(radacina)
			nou = _locDisc(str(loc), l["fisier"], date, st, cmd, discuri, part,
				_montate(radacina), radacina, monteaza)
			if not nou or not nou["alegere"]:
				return False, textRefuz(nou) if nou else _(NEGASIT)
			if nou.get("radacina") != l.get("radacina") or nou["imagine"] != l["imagine"]:
				return False, _(EROARE)
			if nou.get("discuri"):
				ref = _radacinaStabila(cmd, nou.get("nucleu", ""), nou.get("marime_nucleu"), nou["radacina"], radacina)
				scris = (_cuRadacina(date, ref) if ref else None) or date
		vechi = _citeste(os.path.join(boot, FISIER_STARTUP), MAXIM_STARTUP + 1)
		vechi = ABSENT if vechi is None else vechi
		mesaj = _pregatesteBoot(boot, ((COPIE, vechi), (FISIER_STARTUP, scris)), radacina, mutare)
		if mesaj:
			return False, mesaj
		if not _scrieAtomic(boot, COPIE, vechi):
			return False, _(EROARE)
		if revenire and not _semnAlegere(vechi, scris, radacina):
			return False, _(EROARE)
		if not _scrieAtomic(boot, FISIER_STARTUP, scris):
			_restaureazaStartup(boot, vechi)
			return False, _(EROARE)
		_log("STARTUP = %s (%s)%s" % (l["fisier"], l["imagine"], "" if scris == date else
			", cu root=UUID= in loc de numele discului (mai multe discuri)"))
		return True, l["imagine"]
	except (IOError, OSError) as e:
		_log("scrierea: %r" % e)
		if e.errno == errno.ENOSPC:
			return False, _bootPlin(boot, radacina)
		return False, _(EROARE)
	finally:
		if demonteaza:
			demonteaza()


def inapoi(radacina=None, monteaza=None):
	"""STARTUP back from STARTUP.hds-inainte (reboot was stopped on screen). True if restored. On
	DUAL 4K: flag byte from before selection."""
	if os.path.exists(_cale(radacina, DREAM_JURNAL)):
		return _dreamInapoi(radacina)
	if _stareGtMedia(radacina, "0") is not None:
		return reiaPornireIntrerupta(radacina, monteaza)
	if _dual(radacina):
		return _inapoiFlag(radacina)
	boot, demonteaza = _deschideBoot(radacina, monteaza)
	if not boot:
		return False
	try:
		vechi = _citeste(os.path.join(boot, COPIE), MAXIM_STARTUP + 1)
		if vechi is None or vechi != ABSENT and not citesteStartup(vechi):
			return False
		ok = _restaureazaStartup(boot, vechi)
		_log("STARTUP pus inapoi: %s" % ok)
		return ok
	except (IOError, OSError) as e:
		_log("inapoi: %r" % e)
		return False
	finally:
		if demonteaza:
			demonteaza()


def reporneste(sesiune, loc, dupa_ms=0, fabrica_ceas=None, radacina=None, monteaza=None, Standby=None, asteptat=None, mutare=None):
	"""Writes the choice, then TryQuitMainloop(2) on the receiver (after `dupa_ms`). If the user says No to the question
	on the screen (a recording, a job), the window closes with a callback and STARTUP is put back; at Yes enigma2 it exits and
	the callback does not come. (True, image) or (False, reason)."""
	if sesiune is None or _alegereFundal:
		return False, _(EROARE)
	stare = locuri(radacina, monteaza, numai=loc)
	curenta = any(l['loc'] == str(loc) and l.get('acum') for l in stare.get('locuri', ()))
	ok, text = alege(loc, radacina, monteaza, asteptat=asteptat, revenire=not curenta, mutare=mutare)
	if not ok:
		return ok, text
	if curenta:
		return True, _(PASTRATA)
	return _repornesteAles(sesiune, text, dupa_ms, fabrica_ceas, Standby,
		lambda *_a: inapoi(radacina, monteaza))


def _repornesteAles(sesiune, text, dupa_ms, fabrica_ceas, Standby, renuntat):

	def acum():
		try:
			S = Standby
			if S is None:
				from Screens import Standby as S
			sesiune.openWithCallback(renuntat, S.TryQuitMainloop, 2)
		except Exception as e:
			_log("repornirea: %r" % e)
			renuntat()

	if dupa_ms <= 0:
		acum()
	else:
		from Components import HdsAlimentare
		HdsAlimentare.programeaza(acum, dupa_ms, fabrica_ceas, nume="pornire-multipla")
	return True, text


_alegereFundal = {}


def repornesteFundal(sesiune, loc, dupa_ms=0, fabrica_ceas=None, radacina=None, monteaza=None,
		Standby=None, asteptat=None, rezultat=None, fir=None, interfata=None, mutare=None):
	"""Same selection and reboot; write and cancel on worker, result on interface."""
	if sesiune is None or _alegereFundal or _OPERATIE.get("lucreaza"):
		return False, _(EROARE)
	fir, interfata = fir or _pePeFir, interfata or _peInterfata
	_alegereFundal["ocupat"] = True

	def anunta(ok, text):
		if rezultat is not None:
			rezultat(ok, text)

	def pusLaLoc(ok):
		_alegereFundal.clear()
		if not ok:
			anunta(False, _(EROARE))

	def renuntat(*_a):
		def pune():
			try:
				ok = inapoi(radacina, monteaza)
			except Exception as exc:
				_log("alegerea inapoi: %r" % exc)
				ok = False
			interfata(pusLaLoc, ok)
		try:
			fir(pune)
		except Exception:
			pusLaLoc(False)

	def gata(ok, text, curenta):
		if not ok:
			_alegereFundal.clear()
			anunta(False, text)
			return
		if curenta:
			_alegereFundal.clear()
			anunta(True, _(PASTRATA))
			return
		try:
			_repornesteAles(sesiune, text, dupa_ms, fabrica_ceas, Standby, renuntat)
		except Exception:
			renuntat()
			anunta(False, _(EROARE))
			return
		anunta(True, text)

	def lucreaza():
		curenta = False
		try:
			stare = locuri(radacina, monteaza, numai=loc)
			curenta = any(l['loc'] == str(loc) and l.get('acum') for l in stare.get('locuri', ()))
			ok, text = alege(loc, radacina, monteaza, asteptat=asteptat, revenire=not curenta, mutare=mutare)
		except Exception as exc:
			_log("alegerea: %r" % exc)
			ok, text = False, _(EROARE)
		interfata(gata, ok, text, curenta)

	try:
		fir(lucreaza)
	except Exception:
		_alegereFundal.clear()
		return False, _(EROARE)
	return True, ""

# ------------------------------------------------------------------ boot into loader (BLD5) Round
# 2: writing and putting back runs on a thread (mount, fsync, sync do not hold the interface), the result comes back on
# the interface thread; STARTUP_ONCE from before is kept whole (until MAXIM_O_DATA) and only once for the entire operation:
# a second request before reboot does not take the command written by the first as "old".
MAXIM_O_DATA = 1024 * 1024
GATA_DEJA_INCARCATOR = N_("Pornirea în încărcător se pregătește deja.")
NEREPUS_INCARCATOR = N_("Nu am putut anula pornirea în încărcător: la pornirea următoare receptorul poate intra în "
	"încărcător. Încearcă din nou, din Repornește în altă imagine.")
_OPERATIE = {}   # "working": a thread is writing now; "old", "written": state from before and what we put, until reboot or No.


def _stergeTemp(boot):
	try:
		os.unlink(os.path.join(boot, O_DATA + ".nou"))
	except OSError:
		pass


def _citesteOData(boot):
	"""(True, bytes of STARTUP_ONCE or ABSENT) or (False, None) when file exists but cannot be read entirely."""
	cale = os.path.join(boot, O_DATA)
	if not os.path.lexists(cale):
		return True, ABSENT
	try:
		with open(cale, "rb") as f:
			date = f.read(MAXIM_O_DATA + 1)
	except (IOError, OSError) as e:
		_log("incarcator: STARTUP_ONCE necitit: %r" % e)
		return False, None
	if len(date) > MAXIM_O_DATA:
		return False, None
	return True, date


def _scrieOData(boot, date):
	"""STARTUP_ONCE.new, fsync, rename over STARTUP_ONCE, sync, read back entirely. True if identical."""
	temp = os.path.join(boot, O_DATA + ".nou")
	tinta = os.path.join(boot, O_DATA)
	try:
		with open(temp, "wb") as f:
			f.write(date)
			f.flush()
			os.fsync(f.fileno())
		os.replace(temp, tinta)
		if hasattr(os, "sync"):
			os.sync()
	except (IOError, OSError) as e:
		_log("incarcator: %r" % e)
		_stergeTemp(boot)
		return False
	ok, citit = _citesteOData(boot)
	return ok and citit == date


def _puneOData(boot, vechi):
	"""STARTUP_ONCE as before: old bytes or its absence. True if as it was."""
	if vechi == ABSENT:
		try:
			os.unlink(os.path.join(boot, O_DATA))
		except FileNotFoundError:
			pass
		except OSError as e:
			_log("incarcator inapoi: %r" % e)
			return False
		if hasattr(os, "sync"):
			os.sync()
		return not os.path.lexists(os.path.join(boot, O_DATA))
	return _scrieOData(boot, vechi)


def _alegeIncarcator(radacina, monteaza, asteptat):
	if _dual(radacina):
		return False, _(FARA_INCARCATOR), None
	boot, demonteaza = _deschideBoot(radacina, monteaza)
	if not boot:
		return False, _(EROARE), None
	try:
		if boot == _dosarKexec(radacina):
			return False, _(FARA_INCARCATOR), None
		l = _incarcatorDin(boot, radacina)
		if not l:
			return False, _(FARA_INCARCATOR), None
		if asteptat is not None and l["date"] != asteptat:
			return False, _(NEGASIT), None
		ok, acum = _citesteOData(boot)
		if not ok:
			return False, _(EROARE), None
		if _OPERATIE.get("scris") is not None and acum == _OPERATIE["scris"]:
			vechi = _OPERATIE["vechi"]   # a previous request already set it: initial state remains.
		else:
			vechi = acum
		if acum != l["date"] and not _scrieOData(boot, l["date"]):
			_puneOData(boot, acum)
			return False, _(EROARE), None
		_log("STARTUP_ONCE = %s (incarcatorul, o singura pornire)" % RECOVERY)
		return True, _(GATA_INCARCATOR), (vechi, l["date"])
	finally:
		if demonteaza:
			demonteaza()


def alegeIncarcator(radacina=None, monteaza=None, asteptat=None):
	"""STARTUP_ONCE = STARTUP_RECOVERY (byte by byte), after a re-read. (True, text, (old, written)) or (False, reason,
	None); `vechi` = STARTUP_ONCE from the start of the operation (ABSENT when it was not), `scris` = bytes put, for
	inapoiIncarcator. STARTUP is not touched. Does not raise exceptions (mount, /tmp full, read: reason ERROR)."""
	try:
		return _alegeIncarcator(radacina, monteaza, asteptat)
	except Exception as e:
		_log("incarcator: %r" % e)
		return False, _(EROARE), None


def inapoiIncarcator(vechi, scris, radacina=None, monteaza=None):
	"""Reboot was stopped on screen: STARTUP_ONCE back as it was, only if it is still the one written by us. STARTUP and
	STARTUP.hds-inainte are not touched. True if restored. Does not raise exceptions."""
	try:
		boot, demonteaza = _deschideBoot(radacina, monteaza)
		if not boot:
			return False
		try:
			ok, acum = _citesteOData(boot)
			if not ok:
				return False
			if acum != scris:
				# someone else wrote STARTUP_ONCE in the meantime: we do not touch it, and our state no longer matters.
				_OPERATIE.pop("vechi", None)
				_OPERATIE.pop("scris", None)
				return False
			ok = _puneOData(boot, vechi)
			_log("STARTUP_ONCE pus inapoi: %s" % ok)
			if ok:
				_OPERATIE.pop("vechi", None)
				_OPERATIE.pop("scris", None)
			return ok
		finally:
			if demonteaza:
				demonteaza()
	except Exception as e:
		_log("incarcator inapoi: %r" % e)
		return False


def _pePeFir(lucru):
	import _thread
	_thread.start_new_thread(lucru, ())


def _peInterfata(functie, *argumente):
	from twisted.internet import reactor
	reactor.callFromThread(functie, *argumente)


def pornesteIncarcator(sesiune, dupa_ms=0, fabrica_ceas=None, radacina=None, monteaza=None, Standby=None, asteptat=None,
		rezultat=None, fir=None, interfata=None):
	"""Like reboot(), for loader. Writing (alegeIncarcator) runs on a thread; on the interface thread follows
	TryQuitMainloop(2) after `dupa_ms` and result(ok, text). At No on the screen only STARTUP_ONCE is put back, also on a
	thread. Returns immediately (True, text) when work has started, (False, reason) otherwise. `fir` and `interfata`: for tests."""
	if sesiune is None:
		return False, _(EROARE)
	if _OPERATIE.get("lucreaza") or _alegereFundal:
		return False, _(GATA_DEJA_INCARCATOR)
	fir = fir or _pePeFir
	interfata = interfata or _peInterfata
	_OPERATIE["lucreaza"] = True

	def gata(ok, text, inainte):
		_OPERATIE.pop("lucreaza", None)
		if not ok:
			if rezultat:
				rezultat(False, text)
			return
		vechi, scris = inainte
		_OPERATIE["vechi"], _OPERATIE["scris"] = vechi, scris

		def pusLaLoc(ok):
			_OPERATIE.pop("lucreaza", None)
			if not ok and rezultat:
				rezultat(False, _(NEREPUS_INCARCATOR))

		def renuntat(*_a):
			_OPERATIE["lucreaza"] = True   # a new selection waits for the end of restoration.

			def pune():
				interfata(pusLaLoc, inapoiIncarcator(vechi, scris, radacina, monteaza))
			try:
				fir(pune)
			except Exception as e:
				_log("incarcator inapoi: %r" % e)
				pusLaLoc(False)

		def acum():
			try:
				S = Standby
				if S is None:
					from Screens import Standby as S
				sesiune.openWithCallback(renuntat, S.TryQuitMainloop, 2, spreRecuperare=True)
			except Exception as e:
				_log("repornirea: %r" % e)
				renuntat()

		if dupa_ms <= 0:
			acum()
		else:
			from Components import HdsAlimentare
			HdsAlimentare.programeaza(acum, dupa_ms, fabrica_ceas, nume="pornire-incarcator")
		if rezultat:
			rezultat(True, text)

	def lucreaza():
		ok, text, inainte = alegeIncarcator(radacina, monteaza, asteptat)
		interfata(gata, ok, text, inainte)

	try:
		fir(lucreaza)
	except Exception as e:
		_OPERATIE.pop("lucreaza", None)
		_log("incarcator: %r" % e)
		return False, _(EROARE)
	return True, _(GATA_INCARCATOR)

# ------------------------------------------------------------------ installation of kexec multi-boot on Vu+ 4K
# (KXC, 15.11.2026; forum 1269 and two Vu+ 4K testers). Files come from the kexec-multiboot-<machine> package of the
# external feed (recipe oe-build/meta-external-plugins/recipes-kernel/kexec-multiboot, from github.com/oe-alliance/
# kexec-multiboot, GPL-2.0 and MIT): /usr/bin/kernel_auto.bin
# (board kernel with first-stage initramfs and boot menu), /usr/bin/STARTUP.cpio.gz (second stage) and
# /usr/share/kexec-multiboot/model (machine for which they are).
# Format: like the OE-Alliance manager (KexecInit). The current image remains in the flash root as Recovery
# (location 0, rootsubdir=linuxrootfs0, its kernel copied to /zImage); 1-3 locations (linuxrootfsN in flash root) remain
# empty for new images (Online Images writes them there), and locations on USB or HDD are used by other images. Nothing
# is copied. Steps, each verified before the next; writing the kernel partition is LAST:
#  1. board in /proc/device-tree/bolt/board is a known Vu+ 4K (partitions from table below, same as
#     in authors' kexec-multiboot-recovery script), and package model file says same machine;
#  2. receiver boots directly from flash (root= from command line is board root partition and / is mounted ext4 rw from it),
#     without kexec=1 and without rootsubdir, without STARTUP* in / and in /boot: an already set multiboot is not touched;
#  3. kernel_auto.bin is an ARM zImage that fits in kernel partition, STARTUP.cpio.gz is gzip, and in kernel partition there is
#     now an ARM zImage (proof that it is indeed the kernel partition); enough space in / for copy;
#  4. /zImage = current kernel partition, read back and compared; /STARTUP.cpio.gz copied and compared;
#  5. STARTUP_RECOVERY, STARTUP_1..3 and STARTUP written atomically (_writeAtomic);
#  6. kernel_auto.bin written in kernel partition, fsync, read back and compared; on mismatch, old kernel is written
#     back and files put by us are deleted (receiver remains as it was). After
# reboot, Reboot into another image shows Recovery (current image); empty locations do not appear.
KEXEC_PLACI = {   # BOLT board -> (machine, kernel partition, root partition)
	"solo4k": ("vusolo4k", "mmcblk0p1", "mmcblk0p4"),
	"uno4k": ("vuuno4k", "mmcblk0p1", "mmcblk0p4"),
	"uno4kse": ("vuuno4kse", "mmcblk0p1", "mmcblk0p4"),
	"ultimo4k": ("vuultimo4k", "mmcblk0p1", "mmcblk0p4"),
	"zero4k": ("vuzero4k", "mmcblk0p4", "mmcblk0p7"),
	"duo4k": ("vuduo4k", "mmcblk0p6", "mmcblk0p9"),
	"duo4kse": ("vuduo4kse", "mmcblk0p6", "mmcblk0p9"),
}
KEXEC_NUCLEU = "usr/bin/kernel_auto.bin"
KEXEC_INITRD = "usr/bin/STARTUP.cpio.gz"
KEXEC_MODEL = "usr/share/kexec-multiboot/model"
KEXEC_MANIFEST = 'usr/share/kexec-multiboot/payload.json'
KEXEC_FARA_MANIFEST = N_('Pachetul încărcătorului nu are manifestul verificat pentru acest model. Actualizează pachetul modelului.')
KEXEC_ACTUALIZARE = N_('Actualizează încărcătorul Kexec')
KEXEC_ACT_DESPRE = N_('Se actualizează doar încărcătorul din partiția nucleului. Se păstrează o copie verificată a încărcătorului vechi. Recovery, șabloanele STARTUP și imaginile se păstrează.')
KEXEC_ACT_INTREBARE = N_('Actualizez încărcătorul Kexec din partiția nucleului? Nu opri receptorul în timpul scrierii. Continui?')
KEXEC_PACHET = "kexec-multiboot-%s"
KEXEC_COPIE = "zImage"
KEXEC_GAZDA_MANIFEST = "STARTUP.hds-kexec-gazda.json"
_kexecLucrare = _kexec_actualizare_lock
# Sign-file put by tester: until first test on a real Vu+ 4K the entry (Power menu, card in /power)
# appears only with it or with machine package already installed (KXH 15.11.2026).
KEXEC_SEMN_PROBA = "etc/enigma2/hds-kexec-proba"
KEXEC_MARGINE = 4 * 1024 * 1024        # space left free in / after copies.
KEXEC_NUCLEU_MAXIM = 64 * 1024 * 1024  # no Vu+ 4K kernel partition is larger.
KEXEC_SABLOANE = (
	(RECOVERY, "kernel=/zImage root=/dev/%(rad)s rootsubdir=linuxrootfs0"),
	("STARTUP_1", "kernel=/linuxrootfs1/zImage root=/dev/%(rad)s rootsubdir=linuxrootfs1"),
	("STARTUP_2", "kernel=/linuxrootfs2/zImage root=/dev/%(rad)s rootsubdir=linuxrootfs2"),
	("STARTUP_3", "kernel=/linuxrootfs3/zImage root=/dev/%(rad)s rootsubdir=linuxrootfs3"),
	(FISIER_STARTUP, "kernel=/zImage root=/dev/%(rad)s rootsubdir=linuxrootfs0"),
)
KEXEC_TITLU = N_("Pornire multiplă Vu+ (Kexec)")
KEXEC_DESPRE = N_("Pornirea multiplă Kexec ține mai multe imagini pe receptor. Imaginea de acum rămâne în memorie ca "
	"Recovery, iar în locurile 1, 2 și 3 (și pe stick sau HDD) poți pune alte imagini. Alegi imaginea din Repornește în "
	"altă imagine sau din meniul de la pornire (tasta MENU). Instalarea descarcă fișierele, scrie încărcătorul Kexec în "
	"partiția nucleului (nucleul de acum rămâne păstrat pentru Recovery) și repornește receptorul.")
KEXEC_BUTON = N_("Instalează")
KEXEC_INTREBARE = N_("Instalez pornirea multiplă Kexec? Receptorul scrie încărcătorul Kexec în partiția nucleului și "
	"repornește. Nu-l opri în timpul instalării. Continui?")
KEXEC_DESCARC = N_("Descarc fișierele pornirii multiple...")
KEXEC_SCRIU = N_("Instalez pornirea multiplă. Nu opri receptorul...")
KEXEC_GATA = N_("Pornirea multiplă Kexec e instalată. Receptorul repornește.")
KEXEC_DEJA = N_("Pornirea multiplă Kexec e deja instalată pe acest receptor.")
KEXEC_RAMAS = N_("Kexec startup files are present, but this boot is not using Kexec. Restart into Kexec or restore the loader before installing again. The installation is stopped to protect the existing images.")
KEXEC_NU_FLASH = N_("Receptorul nu pornește acum direct din memoria lui, deci nu instalez pornirea multiplă.")
KEXEC_NU_VU = N_("Pornirea multiplă Kexec se instalează numai pe receptoarele Vu+ 4K.")
KEXEC_FARA_PACHET = N_("Nu am putut descărca fișierele pornirii multiple. Verifică internetul și încearcă din nou.")
KEXEC_ALT_MODEL = N_("Fișierele pornirii multiple sunt pentru alt receptor, deci nu le scriu.")
KEXEC_FISIERE_RELE = N_("Fișierele pornirii multiple nu sunt bune, deci nu le scriu.")
KEXEC_NUCLEU_NECUNOSCUT = N_("Nu recunosc nucleul din partiția receptorului, deci nu scriu nimic.")
KEXEC_LOC = N_("Nu e destul loc liber în memoria receptorului pentru copia nucleului.")
KEXEC_EROARE = N_("Instalarea nu a reușit. Receptorul rămâne cum era.")
KEXEC_NEREPUS = N_("Scrierea nucleului a eșuat și nucleul vechi nu s-a putut pune la loc. Nu reporni receptorul: pune "
	"imaginea Vu+ pe un stick USB și pornește receptorul de pe el.")

KEXEC_SCOATE = N_("Dezinstalează Kexec")
KEXEC_SCOATE_INTREBARE = N_("Dezinstalez Kexec și refac pornirea directă în imaginea Recovery? Celelalte imagini rămân pe disc, dar intrările lor de pornire sunt scoase. Nu opri receptorul. Continui?")
KEXEC_SCOATE_GATA = N_("Kexec este dezinstalat. Nucleul Recovery este verificat în partiție. Poți reporni receptorul.")
KEXEC_SCOATE_REFUZ = N_("Nu am o copie verificată a nucleului acestui receptor. Nu dezinstalez Kexec. Pornește imaginea Recovery sau cere asistență.")
KEXEC_SCOATE_EROARE = N_("Nu am terminat dezinstalarea. Copia nucleului și intrările de pornire sunt păstrate. Nu reporni receptorul; cere asistență.")


def _kexecDateGazda(radacina=None):
    placa = kexecPlaca(radacina)
    if placa is None:
        return None
    masina, nucleu, rad = placa
    cmd = parametri(linieComanda(radacina))
    recovery = (cmd.get("kexec") == "1" and cmd.get("root") == "/dev/" + rad and
        cmd.get("rootsubdir") == "linuxrootfs0" and cmd.get("kernel") == "/zImage")
    if not recovery and not _kexecDinFlash(rad, radacina):
        return None
    # Recovery is the flash root itself; we do not write from linuxrootfs1..N or USB.
    mounts = [c.split() for c in _text(_cale(radacina,"proc/mounts")).splitlines()]
    if not any(len(c)>=4 and c[1]=="/" and c[0] in ("/dev/"+rad,"/dev/root") and
            c[2]=="ext4" and "rw" in c[3].split(",") for c in mounts):
        return None
    dosar = _cale(radacina,"/")
    meta = os.path.join(dosar,KEXEC_GAZDA_MANIFEST)
    copie = os.path.join(dosar,KEXEC_COPIE)
    if os.path.islink(meta) or os.path.islink(copie):
        return None
    try:
        m=json.loads(_citeste(meta,4097).decode("utf-8"))
        size=_marimePartitie("/dev/"+nucleu,radacina)
        if (m.get("v")!=1 or m.get("masina")!=masina or m.get("nucleu")!=nucleu or m.get("rad")!=rad or
            not size or size > KEXEC_NUCLEU_MAXIM or m.get("marime")!=size or os.path.getsize(copie)!=size or
            not re.match(r"^[0-9a-f]{64}$",m.get("sha256","")) or
            not re.match(r"^[0-9a-f]{64}$",m.get("incarcator_sha256",""))):
            return None
        return dosar,m
    except (ValueError,TypeError,AttributeError,OSError):
        return None


def kexecDezinstalabil(radacina=None):
    return _kexecDateGazda(radacina) is not None


def kexecDezinstaleaza(radacina=None):
    """Restore with readback before removing STARTUP. Repeatable after a stop between the two steps."""
    if not _kexecLucrare.acquire(False):
        return False,_(KEXEC_SCOATE_EROARE)
    try:
        gazda = _kexecDateGazda(radacina)
        if gazda is None:
            _log("kexec dezinstalare refuz: gazda sau manifest neconfirmat; placa=%r cmd=%r" % (kexecPlaca(radacina), {k:v for k,v in parametri(linieComanda(radacina)).items() if k in ("root","rootsubdir","kernel","kexec")}))
            return False,_(KEXEC_SCOATE_REFUZ)
        dosar,m=gazda
        dispozitiv=_cale(radacina,"dev/"+m["nucleu"])
        copie=os.path.join(dosar,KEXEC_COPIE)
        if os.path.islink(dispozitiv) or not _kexecDispozitiv(dispozitiv,radacina) or not _nucleuKexec(copie):
            _log("kexec dezinstalare refuz: dispozitiv sau antet zImage nevalid")
            return False,_(KEXEC_SCOATE_REFUZ)
        vechi=_citeste(copie,m["marime"]+1)
        acum=_citeste(dispozitiv,m["marime"])
        if not vechi or len(vechi)!=m["marime"] or hashlib.sha256(vechi).hexdigest()!=m["sha256"]:
            _log("kexec dezinstalare refuz: copia gazdei este taiata sau sha256 difera de instalare")
            return False,_(KEXEC_SCOATE_REFUZ)
        if not acum or len(acum)!=m["marime"] or hashlib.sha256(acum).hexdigest() not in (m["sha256"],m["incarcator_sha256"]):
            _log("kexec dezinstalare refuz: partitia nucleului difera de incarcatorul instalat si de gazda")
            return False,_(KEXEC_SCOATE_REFUZ)
        # File snapshot allows restoring entries if a deletion fails. We do not touch images.
        fisiere={}
        for name in os.listdir(dosar):
            if not name.startswith("STARTUP") or name==KEXEC_GAZDA_MANIFEST:
                continue
            f=os.path.join(dosar,name)
            if os.path.islink(f) or not os.path.isfile(f) or os.path.getsize(f)>KEXEC_NUCLEU_MAXIM:
                return False,_(KEXEC_SCOATE_REFUZ)
            fisiere[name]=_citeste(f,KEXEC_NUCLEU_MAXIM+1)
            if fisiere[name] is None:
                return False,_(KEXEC_SCOATE_REFUZ)
        try:
            # Fsync + full read. If it fails, bootloader is put back, and STARTUP remains.
            if not _kexecScriePartitie(dispozitiv,vechi):
                raise OSError("kernel readback")
        except OSError as eroare:
            _log("kexec dezinstalare: restaurare nucleu esuata "+type(eroare).__name__)
            try:
                if not _kexecScriePartitie(dispozitiv,acum):
                    _log("kexec dezinstalare: revenirea incarcatorului nu este confirmata")
            except OSError:
                _log("kexec dezinstalare: revenirea incarcatorului a esuat")
            return False,_(KEXEC_SCOATE_EROARE)
        try:
            for name in fisiere:
                os.unlink(os.path.join(dosar,name))
            if hasattr(os,"sync"): os.sync()
            os.unlink(os.path.join(dosar,KEXEC_GAZDA_MANIFEST))
            if hasattr(os,"sync"): os.sync()
        except OSError as eroare:
            _log("kexec dezinstalare: scoatere STARTUP esuata "+type(eroare).__name__)
            # Original kernel is already verified. We keep manifest for resumption; we restore deleted entries.
            for name,data in fisiere.items():
                try: _kexecScrieFisier(os.path.join(dosar,name),data)
                except OSError: _log("kexec dezinstalare: intrare nerestaurata "+name)
            return False,_(KEXEC_SCOATE_EROARE)
        _log("kexec dezinstalat: masina=%s nucleu=%s sha256=%s" % (m["masina"],m["nucleu"],m["sha256"]))
        return True,_(KEXEC_SCOATE_GATA)
    finally:
        _kexecLucrare.release()


def kexecPlaca(radacina=None):
	"""(machine, kernel partition, root partition) for a known Vu+ 4K, otherwise None."""
	placa = _text(_cale(radacina, "proc/device-tree/bolt/board"), 64).replace("\0", "").strip().lower()
	return KEXEC_PLACI.get(placa)


def _kexecDinFlash(rad, radacina=None):
	"""Booted directly from board root partition: root= from command line and / mounted ext4 rw from it (or /dev/root)."""
	cmd = parametri(linieComanda(radacina))
	if cmd.get("root") != "/dev/" + rad or cmd.get("rootsubdir") or cmd.get("kexec"):
		return False
	for rand in _text(_cale(radacina, "proc/mounts")).splitlines():
		c = rand.split()
		if len(c) >= 4 and c[1] == "/" and c[0] in ("/dev/" + rad, "/dev/root") and c[2] == "ext4" and \
			"rw" in c[3].split(","):
			return True
	return False


def _kexecPusDeja(radacina=None):
	if parametri(linieComanda(radacina)).get("kexec") == "1" or _dosarKexec(radacina):
		return True
	nume = (FISIER_STARTUP, RECOVERY, O_DATA, "STARTUP_1", "STARTUP.cpio.gz")
	return any(os.path.lexists(_cale(radacina, os.path.join(d, n))) for d in ("", "boot") for n in nume)


def kexecStare(radacina=None):
	"""{"vu4k", "installable", "machine", "package", "files", "shown", "reason"}. installable: Vu+ 4K known,
	booted directly from flash, without multi-boot. files: package is installed and is for this machine. shown:
	installable and (files or tester sign KEXEC_SEMN_PROBA): menu entry and card in web. reason: why it does not install."""
	p = kexecPlaca(radacina)
	if not p:
		return {"vu4k": False, "instalabil": False, "masina": "", "pachet": "", "fisiere": False, "aratat": False,
			"motiv": KEXEC_NU_VU}
	masina, _nucleu, rad = p
	rez = {"vu4k": True, "instalabil": False, "masina": masina, "pachet": KEXEC_PACHET % masina, "fisiere": False,
		"motiv": ""}
	if _kexecPusDeja(radacina):
		activ = parametri(linieComanda(radacina)).get("kexec") == "1" or _dosarKexec(radacina)
		rez["motiv"] = KEXEC_DEJA if activ else KEXEC_RAMAS
	elif not _kexecDinFlash(rad, radacina):
		rez["motiv"] = KEXEC_NU_FLASH
	else:
		rez["instalabil"] = True
	rez["fisiere"] = (_text(_cale(radacina, KEXEC_MODEL), 64).strip() == masina and
		os.path.isfile(_cale(radacina, KEXEC_NUCLEU)) and os.path.isfile(_cale(radacina, KEXEC_INITRD)))
	rez["dezinstalabil"] = kexecDezinstalabil(radacina)
	rez["aratat"] = rez["instalabil"] and (rez["fisiere"] or os.path.isfile(_cale(radacina, KEXEC_SEMN_PROBA)))
	rez['actualizare'] = bool(parametri(linieComanda(radacina)).get('kexec') == '1' and _dosarKexec(radacina))
	if rez['actualizare']:
		rez['aratat'] = bool(rez['fisiere'] or os.path.isfile(_cale(radacina, KEXEC_SEMN_PROBA)))
		rez['fisiere'] = rez['fisiere'] and _kexecManifest(radacina, masina) is not None
	rez["aratat"] = bool(rez["aratat"] or rez["dezinstalabil"])
	return rez


def kexecInstalabil(radacina=None):
	"""For SystemInfo["HdsKexecInstalabil"] (entry in Power menu and card in web): only with the package
	installed or with the tester sign (kexecStare, shown)."""
	try:
		return kexecStare(radacina)["aratat"]
	except Exception as e:
		_log("kexec: %r" % (e,))
		return False


def kexecComandaPachet(masina):
	"""Command that brings machine package from external feed (run by screen or web, not here)."""
	if masina not in [v[0] for v in KEXEC_PLACI.values()]:
		raise ValueError(masina)
	# RPA0612A: a /etc/opkg/*.conf with CRLF would hide opkg sources; it is cleaned before (HdsSurseOpkg.CAPETE_SH)
	try:
		from Components.HdsSurseOpkg import CAPETE_SH
	except ImportError:  # PC tests: module loaded from the Components folder
		from HdsSurseOpkg import CAPETE_SH
	return "%s; opkg update; opkg install %s" % (CAPETE_SH, KEXEC_PACHET % masina)


def _kexecDispozitiv(cale, radacina):
	"""The kernel partition is a block device (on PC, in tests, a regular file under `radacina`)."""
	try:
		m = os.lstat(cale).st_mode
	except OSError:
		return False
	return stat.S_ISBLK(m) or (radacina is not None and stat.S_ISREG(m))


def _kexecScrieFisier(cale, date):
	with open(cale + ".nou", "wb") as f:
		f.write(date)
		f.flush()
		os.fsync(f.fileno())
	os.replace(cale + ".nou", cale)
	return _citeste(cale, len(date) + 1) == date


def _kexecScriePartitie(cale, date):
	"""Without O_CREAT and without O_TRUNC; fsync, then read back and compared."""
	fd = os.open(cale, os.O_RDWR)
	try:
		os.lseek(fd, 0, os.SEEK_SET)
		scris = 0
		while scris < len(date):
			n = os.write(fd, date[scris:])
			if n <= 0:
				raise IOError('kernel write made no progress')
			scris += n
		os.fsync(fd)
	finally:
		os.close(fd)
	if hasattr(os, "sync"):
		os.sync()
	return _citeste(cale, len(date)) == date


def _kexecManifest(radacina, masina):
	try:
		p = _cale(radacina, KEXEC_MANIFEST)
		if os.path.islink(p): return None
		d = json.loads(_text(p, 2048))
		if d.get('v') != 1 or d.get('model') != masina or not re.fullmatch('[0-9a-f]{40}', d.get('revision', '')):
			return None
		for k in ('kernel_sha256', 'initrd_sha256'):
			if not re.fullmatch('[0-9a-f]{64}', d.get(k, '')): return None
		return d
	except (OSError, ValueError, TypeError, AttributeError):
		return None


def kexecActualizeaza(radacina=None):
	if not _kexec_actualizare_lock.acquire(False):
		return False, _('Încărcătorul Kexec se actualizează deja. Așteaptă terminarea.')
	try:
		return _kexecActualizeaza(radacina)
	finally:
		_kexec_actualizare_lock.release()


def _kexecActualizeaza(radacina=None):
	"""Worker-only loader transaction. No Recovery, startup or slot writes."""
	import hashlib
	import tempfile
	try:
		st = kexecStare(radacina)
		if not st.get('actualizare') or not st['aratat']:
			return False, _('Actualizarea cere un receptor pornit cu Kexec și pachetul modelului său.')
		masina, kernel, _root = kexecPlaca(radacina)
		manifest = _kexecManifest(radacina, masina)
		if manifest is None:
			return False, _(KEXEC_FARA_MANIFEST)
		dosar = _dosarKexec(radacina)
		nou = _citeste(_cale(radacina, KEXEC_NUCLEU), KEXEC_NUCLEU_MAXIM + 1)
		initrd = _citeste(os.path.join(dosar, 'STARTUP.cpio.gz'), KEXEC_NUCLEU_MAXIM + 1)
		if (not nou or hashlib.sha256(nou).hexdigest() != manifest['kernel_sha256']
			or not initrd or hashlib.sha256(initrd).hexdigest() != manifest['initrd_sha256']
			or not _nucleuKexec(_cale(radacina, KEXEC_NUCLEU))):
			return False, _('Fișierele încărcătorului nu corespund manifestului sau etapei de pornire instalate. Nu s-a scris nimic.')
		tinta = _cale(radacina, 'dev/' + kernel)
		marime = _marimePartitie('/dev/' + kernel, radacina)
		if (not marime or marime > KEXEC_NUCLEU_MAXIM or len(nou) > marime or
			not _kexecDispozitiv(tinta, radacina) or not _nucleuKexec(tinta, marime)):
			return False, _(KEXEC_NUCLEU_NECUNOSCUT)
		vechi = _citeste(tinta, marime)
		if len(vechi) != marime: return False, _(KEXEC_NUCLEU_NECUNOSCUT)
		if vechi[:len(nou)] == nou:
			return True, _('Încărcătorul Kexec corespunde deja pachetului verificat.')
		copii = os.path.join(dosar, 'hds-kexec-copii')
		if os.path.islink(copii): raise IOError('backup directory is a link')
		os.makedirs(copii, mode=0o700, exist_ok=True)
		nume = hashlib.sha256(vechi).hexdigest() + '.bin'
		backup = os.path.join(copii, nume)
		fd, temporar = tempfile.mkstemp(prefix='.loader-', dir=copii)
		try:
			with os.fdopen(fd, 'wb') as f:
				f.write(vechi); f.flush(); os.fsync(f.fileno())
			os.replace(temporar, backup)
			if os.name != 'nt':
				dirfd = os.open(copii, os.O_RDONLY | os.O_DIRECTORY)
				try: os.fsync(dirfd)
				finally: os.close(dirfd)
		finally:
			if os.path.exists(temporar): os.unlink(temporar)
		if _citeste(backup, marime + 1) != vechi: raise IOError('backup verification failed')

		gazda = _kexecDateGazda(radacina)
		meta = os.path.join(gazda[0], KEXEC_GAZDA_MANIFEST) if gazda else None
		meta_vechi = _citeste(meta, 4097) if meta else None
		if meta:
			meta_nu = dict(gazda[1])
			meta_nu['incarcator_sha256'] = hashlib.sha256(nou + vechi[len(nou):]).hexdigest()
		try:
			if not _kexecScriePartitie(tinta, nou): raise IOError('loader verification failed')
			if meta and not _kexecScrieFisier(meta, json.dumps(meta_nu, sort_keys=True).encode('ascii')):
				raise IOError('host manifest verification failed')
		except Exception as e:
			_log('kexec upgrade write failed: %s' % type(e).__name__)
			try:
				if not _kexecScriePartitie(tinta, vechi): raise IOError('rollback verification failed')
				if meta and not _kexecScrieFisier(meta, meta_vechi): raise IOError('host manifest rollback failed')
			except Exception:
				return False, _('Încărcătorul nu s-a putut restabili. Nu reporni receptorul. Copia verificată este în %s.') % backup
			return False, _('Actualizarea a eșuat. Încărcătorul anterior a fost restabilit și verificat.')
		return True, _('Încărcătorul Kexec a fost actualizat și verificat. Se va folosi la următoarea repornire.')
	except Exception as e:
		_log('kexec upgrade preflight failed: %s' % type(e).__name__)
		return False, _('Actualizarea încărcătorului nu s-a putut pregăti. Nu s-a scris partiția nucleului.')


def kexecInstaleaza(radacina=None):
	"""Steps from section header. (True, text) or (False, reason); at False receiver remains as it was."""
	st = kexecStare(radacina)
	if not st["instalabil"]:
		return False, _(st["motiv"] or KEXEC_EROARE)
	masina, nucleu, rad = kexecPlaca(radacina)
	if _text(_cale(radacina, KEXEC_MODEL), 64).strip() != masina:
		return False, _(KEXEC_ALT_MODEL if os.path.isfile(_cale(radacina, KEXEC_MODEL)) else KEXEC_FARA_PACHET)
	nou = _citeste(_cale(radacina, KEXEC_NUCLEU), KEXEC_NUCLEU_MAXIM + 1)
	initrd = _citeste(_cale(radacina, KEXEC_INITRD), KEXEC_NUCLEU_MAXIM + 1)
	dispozitiv = _cale(radacina, "dev/" + nucleu)
	marime = _marimePartitie("/dev/" + nucleu, radacina)
	if not nou or not initrd or initrd[:2] != b"\x1f\x8b" or not _nucleuKexec(_cale(radacina, KEXEC_NUCLEU)) or \
		not marime or len(nou) > marime:
		return False, _(KEXEC_FISIERE_RELE)
	if marime > KEXEC_NUCLEU_MAXIM or not _kexecDispozitiv(dispozitiv, radacina) or \
		not _nucleuKexec(dispozitiv, marime):
		return False, _(KEXEC_NUCLEU_NECUNOSCUT)
	vechi = _citeste(dispozitiv, marime)
	if not vechi or len(vechi) != marime:
		return False, _(KEXEC_NUCLEU_NECUNOSCUT)
	dosar = _cale(radacina, "/")
	try:
		sv = os.statvfs(dosar)
		if sv.f_bavail * sv.f_frsize < marime + len(initrd) + KEXEC_MARGINE:
			return False, _(KEXEC_LOC)
	except (AttributeError, OSError):
		pass
	puse = []
	try:
		for nume, date in ((KEXEC_COPIE, vechi), ("STARTUP.cpio.gz", initrd)):
			puse.append(nume)
			if not _kexecScrieFisier(os.path.join(dosar, nume), date):
				raise IOError("%s nu se citeste inapoi la fel" % nume)
		manifest = {"v":1,"masina":masina,"nucleu":nucleu,"rad":rad,"marime":marime,
			"sha256":hashlib.sha256(vechi).hexdigest(),
			"incarcator_sha256":hashlib.sha256(nou+vechi[len(nou):]).hexdigest()}
		puse.append(KEXEC_GAZDA_MANIFEST)
		if not _kexecScrieFisier(os.path.join(dosar,KEXEC_GAZDA_MANIFEST),json.dumps(manifest,sort_keys=True).encode("ascii")):
			raise OSError("manifest readback")
		for nume, sablon in KEXEC_SABLOANE:
			puse.append(nume)
			if not _scrieAtomic(dosar, nume, (sablon % {"rad": rad} + "\n").encode("ascii")):
				raise IOError("%s nu se citeste inapoi la fel" % nume)
		try:
			bun = _kexecScriePartitie(dispozitiv, nou)
		except (IOError, OSError) as e:
			_log("kexec: scrierea partitiei nucleului: %r" % (e,))
			bun = False
		if not bun:
			_log("kexec: partitia nucleului nu se citeste inapoi la fel; pun la loc nucleul vechi")
			try:
				restaurat = _kexecScriePartitie(dispozitiv, vechi)
			except (IOError, OSError):
				restaurat = False
			if not restaurat:
				# /zImage and STARTUP* remain: with them receiver can be repaired from stick.
				_log("kexec: NUCLEUL VECHI NU S-A PUTUT PUNE LA LOC; raman /%s si STARTUP*" % KEXEC_COPIE)
				return False, _(KEXEC_NEREPUS)
			raise IOError("partitia nucleului")
	except (IOError, OSError) as e:
		_log("kexec: %r" % (e,))
		for nume in puse:
			for n in (nume, nume + ".nou", NOU if nume == FISIER_STARTUP else None):
				if n:
					try:
						os.remove(os.path.join(dosar, n))
					except OSError:
						pass
		return False, _(KEXEC_EROARE)
	_log("kexec instalat pe %s: %s in %s (%d o), nucleul vechi in /%s" % (masina, KEXEC_NUCLEU, nucleu, len(nou), KEXEC_COPIE))
	return True, _(KEXEC_GATA)


_RECUPERARE_PORNITA = False


def tintaDupaRecovery(stare):
	"""Only one location recognized and available after a proven kexec failure, never STARTUP_ONCE."""
	cazut = stare.get("cazut") or {}
	if not cazut.get("alege") or stare.get("o_data") or cazut.get("acum") != "0":
		return None
	for loc in stare.get("locuri", ()):
		if loc.get("loc") == cazut.get("loc") and loc.get("alegere") and not loc.get("acum"):
			return loc
	return None


def pornesteRecuperare(sesiune, activ=None, radacina=None, monteaza=None, fir=None, interfata=None, notifica=None):
	"""Optional question, once per Linux boot. List is read on thread, without stopping interface."""
	global _RECUPERARE_PORNITA
	if activ is None:
		from Components.HdsStandbyTv import initConfig
		initConfig()
		from Components.config import config
		activ = config.hds_standby.intreaba_dupa_recovery.value
	if not activ or sesiune is None or _RECUPERARE_PORNITA:
		return False
	_RECUPERARE_PORNITA = True
	fir, interfata = fir or _pePeFir, interfata or _peInterfata

	def arata(loc):
		from Screens.MessageBox import MessageBox
		def gata(ok, text):
			if not ok:
				sesiune.open(MessageBox, text, type=MessageBox.TYPE_ERROR)
		def raspuns(da):
			if da:
				ok, text = repornesteFundal(sesiune, loc["loc"], radacina=radacina, monteaza=monteaza,
					asteptat=(loc.get("date"), loc["imagine"]), rezultat=gata, fir=fir, interfata=interfata)
				if not ok:
					gata(False, text)
		f = notifica
		if f is None:
			from Tools.Notifications import AddNotificationWithCallback
			f = AddNotificationWithCallback
		f(raspuns, MessageBox, _("The last start fell back to Recovery. Restart in the selected image (slot %s)?") %
			loc["loc"], type=MessageBox.TYPE_YESNO, default=False)

	def citeste():
		try:
			loc = tintaDupaRecovery(locuri(radacina, monteaza))
			if loc is None:
				return
			boot_id = _text(_cale(radacina, "proc/sys/kernel/random/boot_id"), 80).strip()
			if not re.fullmatch(r"[0-9a-fA-F-]{36}", boot_id):
				return
			cale = _cale(radacina, "var/run/hds-recovery-intrebat")
			if _text(cale, 80).strip() == boot_id:
				return
			os.makedirs(os.path.dirname(cale), exist_ok=True)
			with open(cale, "w") as f:
				f.write(boot_id)
			interfata(arata, loc)
		except Exception as e:
			_log("intrebarea Recovery: %r" % e)

	fir(citeste)
	return True
