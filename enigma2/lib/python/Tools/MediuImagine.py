# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Where image files stay before ofgwrite: only a USB disk (/dev/sd*) or RAM (tmpfs) is received and, only for "New
image" from the internet, the safe internal place (see INTERNAL PLACE).
No enigma imports, so it can be tested on PC.

ofgwrite -r read the archive from /root, i.e., from mmcblk0p10, the very partition it was overwriting;
the root ended up empty and the receiver did not boot ("No valid root found")."""
import os
import posixpath
import re
import subprocess
import sys

PERMIS_USB = "usb"
PERMIS_RAM = "ram"
REFUZ_INTERN = "intern"
REFUZ_NECUNOSCUT = "necunoscut"
REFUZ_LIPSA = "lipsa"

FISIERE_IMAGINE = ("kernel.bin", "rootfs.tar.bz2")

_ESCAPARE_RX = re.compile(r"\\([0-7]{3})")
_USB_RX = re.compile(r"^/dev/sd[a-z]+[0-9]*$")


def _decodeaza(camp):
	return _ESCAPARE_RX.sub(lambda m: chr(int(m.group(1), 8)), camp)


def citesteMontari(text):
	"""(device, punct_montare, type) for each row in /proc/mounts; \\040 becomes space"""
	montari = []
	for linie in text.splitlines():
		campuri = linie.split()
		if len(campuri) >= 3:
			montari.append((_decodeaza(campuri[0]), _decodeaza(campuri[1]), campuri[2]))
	return montari


def montareaCaii(cale, montari):
	"""the mount holding the path: the longest point containing it; at equal lengths the row below wins"""
	aleasa = None
	for dispozitiv, punct, tip in montari:
		punct = posixpath.normpath(punct)
		if punct == "/" or cale == punct or cale.startswith(punct + "/"):
			if aleasa is None or len(punct) >= len(aleasa[1]):
				aleasa = (dispozitiv, punct, tip)
	return aleasa


# KEXEC LOCATION ON STICK (ASF0312A, 03.12.2026; a tester with Vu+ Duo 4K SE): the image boots from the kexec location on the
# stick (root=/dev/sda1 rootsubdir=duo4kse/linuxrootfs4 kexec=1), and the full copy resides on the SAME partition (also
# mounted at /media/hdd), outside the location folder. Previously, the same st_dev with / meant refusal, and the text
# said "internal memory". ofgwrite 5.0.4 (our recipe, 9ef59e0) receives here -rsda1 -k -sduo4kse/linuxrootfs
# -m4 (HdsSoftwareUpdate.tintaScrierii, "kexec_usb"): it mounts sda1 at /oldroot_remount and deletes
# ONLY /oldroot_remount/duo4kse/linuxrootfs4/ (flash_unpack_rootfs), then unpacks there and places the kernel
# in .../linuxrootfs4/zImage; mounting the stick with the package moves it untouched into the new root. Thus, only files
# outside the booted location folder pass to the same partition; those inside it (under /, or under
# /media/hdd/duo4kse/linuxrootfs4) remain refused: they would be deleted before being read. The booted location is
# recognized by inode (the folder with the same st_dev and st_ino as /), not by name, and the command line must specify
# the exact kexec location on this stick partition. Any mismatch or error: refusal, as before.
_SUBDOSAR_KEXEC_USB_RX = re.compile(r"^(?:[A-Za-z0-9_-]{1,40}/)?linuxrootfs[1-9][0-9]?$")


def _citesteCmdline():
	try:
		with open("/proc/cmdline", encoding="utf-8", errors="surrogateescape") as f:
			return f.read()
	except Exception:
		return ""


def locKexecStick(dispozitivReal, cmdline=None, realpath=os.path.realpath):
	"""The rootsubdir of the kexec location on the stick currently running, when its root resides on `dispozitivReal` (/dev/sdXN);
	"" otherwise (different boot, different partition, unclear command line)."""
	try:
		campuri = [c.split("=", 1) for c in (_citesteCmdline() if cmdline is None else cmdline).split() if "=" in c]
		p = {}
		for cheie, valoare in campuri:
			if cheie in p and cheie in ("kexec", "root", "rootsubdir"):
				return ""
			p[cheie] = valoare
		sub, root = p.get("rootsubdir", ""), p.get("root", "")
		if p.get("kexec") != "1" or not _SUBDOSAR_KEXEC_USB_RX.match(sub) or not _USB_RX.match(root):
			return ""
		dispozitive = set([dispozitivReal])
		if dispozitivReal.startswith("/dev/"):
			# /proc/mounts can provide /dev/disk/by-uuid/... or another link to the same partition.
			dispozitive.add(posixpath.normpath(realpath(dispozitivReal)))
		if not any(_USB_RX.match(d) for d in dispozitive) or (root not in dispozitive and
				posixpath.normpath(realpath(root)) not in dispozitive):
			return ""
		return sub
	except Exception:
		return ""


def dispozitivUsb(dispozitiv, realpath=os.path.realpath):
	"""True when `dispozitiv` (from /proc/mounts) is a stick partition or USB disk (/dev/sdXN, also via link)."""
	try:
		if not dispozitiv:
			return False
		if _USB_RX.match(dispozitiv):
			return True
		return dispozitiv.startswith("/dev/") and bool(_USB_RX.match(posixpath.normpath(realpath(dispozitiv))))
	except Exception:
		return False


def _cheie(s):
	return (s.st_dev, getattr(s, "st_ino", None))


def inLoculPornit(cale, punct, stat=os.stat):
	"""True when `cale` (real path, under mount point `punct`) is the root of the running image or resides under it:
	it or a parent folder, up to and including `punct`, has the same st_dev and st_ino as /. On any error: True."""
	try:
		radacina = _cheie(stat("/"))
		if radacina[1] is None:
			return True
		c = posixpath.normpath(cale)
		punct = posixpath.normpath(punct)
		if c != punct and not c.startswith(punct.rstrip("/") + "/"):
			return True
		while True:
			if _cheie(stat(c)) == radacina:
				return True
			if c == punct or c == "/":
				return False
			c = posixpath.dirname(c)
	except Exception:
		return True


def _peLocKexecInAfara(reala, dispozitivReal, punct, cmdline, realpath, stat, montari=None, montare=None):
	"""True when `reala` resides on the partition of the kexec location booted from the stick, but outside the location folder
	(see KEXEC LOCATION ON STICK): the folder <point>/<rootsubdir> is exactly / (inode), the path to it does not pass through links
	or another mount (so <point> is the entire stick partition, not a folder linked from the booted location), and `reala` is not in it."""
	sub = locKexecStick(dispozitivReal, cmdline, realpath)
	if not sub or punct == "/":
		return False
	loc = posixpath.join(punct, sub)
	try:
		if posixpath.normpath(realpath(loc)) != loc:
			return False
		if montari is not None and montareaCaii(loc, montari) != montare:
			return False
		if _cheie(stat(loc)) != _cheie(stat("/")) or _cheie(stat("/"))[1] is None:
			return False
	except Exception:
		return False
	return not inLoculPornit(reala, punct, stat)


# INTERNAL LOCATION (MIG0312A, 03.12.2026: "New image" should no longer mandatorily require a stick, where
# it is safe). On eMMC memories with multi-boot, the partition named "userdata" (in blkdevparts from /proc/cmdline or in the GPT table)
# holds the linuxrootfsN locations and free space that does not belong to any location. ofgwrite 5.0.4 (9ef59e0, same on all bases
# from 0.7.0; our patches do not touch the deletion) writes a location with a subfolder, deleting ONLY
# /oldroot_remount/linuxrootfsN/ (flash_unpack_rootfs, when /proc/cmdline has rootsubdir= and writing without subfolder verification
# was not requested), and a partition that is neither the kernel nor the system of the written location is not touched at all. So,
# without a stick, the archive, settings copy, and scriere.json can reside in <entire userdata>/hdsatelit/, in two forms:
#   "same": userdata is exactly the partition of the booted system (SF8008 and relatives, GB Trio 4K): root=<userdata>
#              rootsubdir=linuxrootfsN, without kexec; the folder resides outside the booted location folder (by inode, as with the
#              kexec location on the stick), and <point>/linuxrootfsN is exactly / (the point is the entire partition, not a
#   linked folder); "other": userdata is a different partition than the booted system and kernel (AX HD51 / Mut@nt HD51 from location
#              1), or data from the GPT kernel/rootfs/data scheme (DM900/DM920). The GPT name is confirmed on
# the booted disk. The partition is mounted a second time, entirely, in PUNCT_LOC_INTERN: under /media, which ofgwrite moves entirely
# into the new root; after the move, the stop-without-archive patch stops everything before deletion if the archive is no longer
# visible. Excluded: a partition without a confirmed data role, kexec (Vu+ 4K), NAND, a single system partition (Amiko Viper 4K V20).
# RAM is not used for the image: on SF8008 (.134, 03.12) /var/volatile has 458 MiB and MemAvailable 326 MiB with interface
# booted, and the archive and extracted package require ~257 MiB twice; the copy and scriere.json must survive the reboot anyway.
PERMIS_INTERN = "intern-sigur"
PUNCT_LOC_INTERN = "/media/hds-loc-intern"
SYS_CLASS_BLOCK = "/sys/class/block"
_MMC_PARTITIE_RX = re.compile(r"^/dev/(mmcblk[0-9]{1,2})p([0-9]{1,3})$")
_SUBDOSAR_LOC_RX = re.compile(r"^linuxrootfs[1-9]$")
_NUME_BLK_RX = re.compile(r"\(([^)]*)\)")


def _campuriCmdline(text):
	"""{key: value} from /proc/cmdline; None when a location key appears twice (unclear line)."""
	p = {}
	for cuvant in (text or "").split():
		if "=" not in cuvant:
			continue
		cheie, valoare = cuvant.split("=", 1)
		if cheie in p and cheie in ("kexec", "root", "rootsubdir", "kernel", "blkdevparts"):
			return None
		p[cheie] = valoare
	return p


def _numeDinBlkdevparts(blkdevparts, disc):
	"""[partition name 1, 2, ...] of disk `disc` from blkdevparts=mmcblk0:1M(boot),...,-(userdata); [] without it."""
	for parte in (blkdevparts or "").split(";"):
		if ":" not in parte:
			continue
		d, lista = parte.split(":", 1)
		if d == disc:
			return [m.group(1) for m in (_NUME_BLK_RX.search(x) for x in lista.split(",")) if m]
	return []


def _numeGpt(nume, sysBlock=SYS_CLASS_BLOCK):
	"""PARTNAME from /sys/class/block/<name>/uevent (GPT table); "" when missing."""
	try:
		with open(posixpath.join(sysBlock, nume, "uevent"), encoding="utf-8", errors="replace") as f:
			for rand in f:
				if rand.startswith("PARTNAME="):
					return rand.strip().split("=", 1)[1]
	except Exception:
		pass
	return ""


def partitiiGptPeDisc(disc, sysBlock=SYS_CLASS_BLOCK):
	"""{device name: PARTNAME} only from the requested disk; also old sysfs, without class/block.
	On kernels without PARTNAME, blkid reads only these partitions, without cache or searching other
	disks. Tests with their own sysfs do not read computer devices."""
	if not re.fullmatch(r"mmcblk[0-9]{1,2}", disc):
		return {}
	vechi = posixpath.join(posixpath.dirname(posixpath.dirname(sysBlock)), "block", disc)
	try:
		nume = os.listdir(sysBlock)
	except OSError:
		try:
			nume = os.listdir(vechi)
		except OSError:
			return {}
	rx = re.escape(disc) + r"p[1-9][0-9]{0,2}"
	intrare = dict((n, n) for n in nume if re.fullmatch(rx, n))
	sb = sysBlock.replace("\\", "/").rstrip("/")
	if not intrare and sb.endswith("sys/class/block"):
		# DAT1412A: the Dreambox One/Two kernel names partitions in sysfs by label; keys remain <disk>pN (from
		# /proc/partitions by major:minor), the label is read from the entry with the label.
		try:
			for p in _blocuri().diskPartitions(disc, sb[:-len("sys/class/block")] or "/"):
				if re.fullmatch(rx, p["device"]):
					intrare[p["device"]] = p["sysfs"]
		except Exception:
			intrare = {}
	nume = sorted(intrare)
	if not nume or len(nume) > 64:
		return {}
	rez = {}
	for n in nume:
		eticheta = _numeGpt(intrare[n], sysBlock) or (intrare[n] if intrare[n] != n else "")
		if not eticheta:
			eticheta = _numeGpt(n, vechi)
		rez[n] = eticheta
	if sysBlock == SYS_CLASS_BLOCK and any(not n for n in rez.values()):
		try:
			date = subprocess.check_output(["blkid", "-c", "/dev/null", "-o", "export"] +
				["/dev/" + n for n in nume], stderr=subprocess.DEVNULL, timeout=5).decode("utf-8", "replace")
			for bloc in date.split("\n\n"):
				campuri = dict(r.split("=", 1) for r in bloc.splitlines() if "=" in r)
				n = campuri.get("DEVNAME", "")[5:] if campuri.get("DEVNAME", "").startswith("/dev/") else ""
				if n in rez and not rez[n]:
					rez[n] = campuri.get("PARTLABEL", "")
		except (OSError, ValueError, subprocess.SubprocessError):
			pass
	return rez


def _unicaGpt(partitii, eticheta):
	gasite = ["/dev/" + n for n, v in partitii.items() if v == eticheta]
	return gasite[0] if len(gasite) == 1 else ""


def _userdataPeDisc(campuri, disc, sysBlock=SYS_CLASS_BLOCK, gpt=None):
	"""/dev/<disk>pN for the partition named exactly "userdata" of the disk, from blkdevparts or GPT; "" when there is not exactly
	one."""
	nume = _numeDinBlkdevparts(campuri.get("blkdevparts", ""), disc)
	gasite = ["/dev/%sp%d" % (disc, i + 1) for i, n in enumerate(nume) if n == "userdata"]
	if not nume:
		return _unicaGpt(partitiiGptPeDisc(disc, sysBlock) if gpt is None else gpt, "userdata")
	return gasite[0] if len(gasite) == 1 else ""


def locIntern(cmdline=None, sysBlock=SYS_CLASS_BLOCK):
	"""Safe internal location of the receiver (see INTERNAL LOCATION): {"device": /dev/mmcblkXpN (userdata/data), "type": "same"
	or "other", "subfolder": linuxrootfsN or ""}; None when it does not exist (kexec, root outside eMMC, no userdata,
	userdata is the kernel, unclear command line) or on any error."""
	try:
		campuri = _campuriCmdline(_citesteCmdline() if cmdline is None else cmdline)
		if campuri is None or "kexec" in campuri:
			return None
		root, kernel, sub = campuri.get("root", ""), campuri.get("kernel", ""), campuri.get("rootsubdir", "")
		m = _MMC_PARTITIE_RX.match(root)
		if not m:
			return None
		if "blkdevparts" in campuri and not _numeDinBlkdevparts(campuri["blkdevparts"], m.group(1)):
			return None
		# A single read per call, without cache: the names used come from the same table.
		gpt = partitiiGptPeDisc(m.group(1), sysBlock) if not campuri.get("blkdevparts") else {}
		userdata = _userdataPeDisc(campuri, m.group(1), sysBlock, gpt)
		if not userdata and not campuri.get("blkdevparts") and not sub:
			# DM900/DM920: librecovery creates kernel p1, rootfs p2, data p3.
			# Logs confirm /data ext4 separately; we do not assume the role by partition number.
			prefix = "/dev/" + m.group(1) + "p"
			if (root == prefix + "2" and kernel in ("", prefix + "1") and
					_unicaGpt(gpt, "kernel") == prefix + "1" and _unicaGpt(gpt, "rootfs") == root and
					_unicaGpt(gpt, "data") == prefix + "3"):
				return {"dispozitiv": prefix + "3", "fel": "alta", "subdosar": ""}
		if not userdata or userdata == kernel:
			return None
		if userdata == root:
			if not _SUBDOSAR_LOC_RX.match(sub):
				return None
			return {"dispozitiv": userdata, "fel": "aceeasi", "subdosar": sub}
		if sub:
			# HD51 location 1: linuxrootfs1 is in p3 linuxrootfs, userdata separate in p8.
			if (campuri.get("blkdevparts") or sub != "linuxrootfs1" or
					_unicaGpt(gpt, "linuxrootfs") != root or _unicaGpt(gpt, "linuxkernel") != kernel):
				return None
		return {"dispozitiv": userdata, "fel": "alta", "subdosar": ""}
	except Exception:
		return None


def _acelasiDispozitiv(a, b, realpath=os.path.realpath):
	try:
		return bool(a) and bool(b) and (a == b or posixpath.normpath(realpath(a)) == posixpath.normpath(realpath(b)))
	except Exception:
		return False


def _peLocIntern(reala, dispozitivReal, punct, peRadacina, cmdline, realpath, stat, montari, montare, sysBlock):
	"""True when `reala` resides in the safe internal location (see INTERNAL LOCATION). peRadacina: the folder has the same st_dev as /."""
	li = locIntern(cmdline, sysBlock)
	if not li or punct == "/" or not _acelasiDispozitiv(dispozitivReal, li["dispozitiv"], realpath):
		return False
	if li["fel"] == "alta":
		# The entire ext4 partition has the root inode 2. A bind of a subfolder would place the copy in a
		# different place than the one searched at the first boot, even if the device is the correct one.
		try:
			return not peRadacina and montare[2] == "ext4" and stat(punct).st_ino == 2
		except (OSError, AttributeError):
			return False
	if not peRadacina:
		return False
	loc = posixpath.join(punct, li["subdosar"])
	try:
		if posixpath.normpath(realpath(loc)) != loc:
			return False
		if montari is not None and montareaCaii(loc, montari) != montare:
			return False
		if _cheie(stat(loc)) != _cheie(stat("/")) or _cheie(stat("/"))[1] is None:
			return False
	except Exception:
		return False
	return not inLoculPornit(reala, punct, stat)


def monteazaLocIntern(li, punct=PUNCT_LOC_INTERN, textMontari=None, ruleaza=subprocess.call, realpath=os.path.realpath):
	"""Mounts the internal location partition (entirely) at `punct`, if it is not already there. (point, None) or (None, reason). Does not
	mount over something else."""
	try:
		if not li:
			return None, "fara loc intern"
		if textMontari is None:
			with open("/proc/mounts", encoding="utf-8", errors="surrogateescape") as f:
				textMontari = f.read()
		for dispozitiv, p, tip in citesteMontari(textMontari):
			if posixpath.normpath(p) == punct:
				if _acelasiDispozitiv(dispozitiv, li["dispozitiv"], realpath):
					if tip != "ext4" or os.stat(punct).st_ino != 2:
						return None, "montarea nu e partitia intreaga"
					return punct, None
				return None, "punctul e ocupat de %s" % dispozitiv
		os.makedirs(punct, exist_ok=True)
		if ruleaza(["/bin/mount", "-t", "ext4", "-o", "rw,noatime", li["dispozitiv"], punct], stdin=subprocess.DEVNULL,
				stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) != 0:
			try:
				os.rmdir(punct)
			except OSError:
				pass
			return None, "montarea a cazut"
		return punct, None
	except Exception as e:
		return None, "montarea: %s" % e.__class__.__name__


def demonteazaLocIntern(punct=PUNCT_LOC_INTERN, textMontari=None, ruleaza=subprocess.call):
	"""Unmounts the internal location (only our point); True when it is no longer mounted."""
	try:
		if textMontari is None:
			with open("/proc/mounts", encoding="utf-8", errors="surrogateescape") as f:
				textMontari = f.read()
		if not any(posixpath.normpath(p) == punct for _d, p, _t in citesteMontari(textMontari)):
			return True
		if ruleaza(["/bin/umount", punct], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
				stderr=subprocess.DEVNULL) != 0:
			return False
		try:
			os.rmdir(punct)
		except OSError:
			pass
		return True
	except Exception:
		return False


def verificaMediuScriere(cale, textMontari=None, realpath=os.path.realpath, stat=os.stat, cmdline=None,
		sysBlock=SYS_CLASS_BLOCK, cuLocIntern=False):
	"""(allowed, reason, device, punct_montare) for the folder with kernel.bin and rootfs.tar.bz2. Refuses
	everything residing on eMMC, on the root device, or on something unknown; any error means refusal. kernel.bin
	and rootfs.tar.bz2 must reside on the same mount as the folder: a link to /root does not pass. Exceptions: kexec
	location on stick, with the folder outside the location folder (see KEXEC LOCATION ON STICK), and safe internal location
	(see INTERNAL LOCATION, PERMIS_INTERN), only when requested by the caller (cuLocIntern: "New image" from the internet;
	the "New image from stick" screen remains as it was); `cmdline` (/proc/cmdline) and `sysBlock` provide them to the tests."""
	try:
		reala = posixpath.normpath(realpath(cale))
		if not reala.startswith("/"):
			return False, REFUZ_LIPSA, None, None
		if textMontari is None:
			with open("/proc/mounts", encoding="utf-8", errors="surrogateescape") as f:
				textMontari = f.read()
		montari = citesteMontari(textMontari)
		montare = montareaCaii(reala, montari)
		if montare is None:
			return False, REFUZ_NECUNOSCUT, None, None
		dispozitiv, punct, tip = montare
		devFolder = stat(reala).st_dev
		devRadacina = stat("/").st_dev
		dispozitivReal = dispozitiv
		if dispozitiv.startswith("/dev/"):
			dispozitivReal = posixpath.normpath(realpath(dispozitiv))
		peLocKexec = False
		peLocIntern = False
		if devFolder == devRadacina:
			if _peLocKexecInAfara(reala, dispozitivReal, punct, cmdline, realpath, stat, montari, montare):
				peLocKexec = True
			elif cuLocIntern and \
					_peLocIntern(reala, dispozitivReal, punct, True, cmdline, realpath, stat, montari, montare, sysBlock):
				peLocIntern = True
			else:
				return False, REFUZ_INTERN, dispozitiv, punct
		elif cuLocIntern and dispozitivReal.startswith("/dev/mmcblk") and \
				_peLocIntern(reala, dispozitivReal, punct, False, cmdline, realpath, stat, montari, montare, sysBlock):
			peLocIntern = True
		if punct == "/":
			return False, REFUZ_INTERN, dispozitiv, punct
		for d in (dispozitiv, dispozitivReal):
			if (d.startswith("/dev/mmcblk") and not peLocIntern) or d == "/dev/root":
				return False, REFUZ_INTERN, dispozitiv, punct
		for nume in FISIERE_IMAGINE:
			fisier = posixpath.join(reala, nume)
			fisierReal = posixpath.normpath(realpath(fisier))
			montareFisier = montareaCaii(fisierReal, montari)
			if (peLocKexec or peLocIntern) and fisierReal != fisier and montareFisier == montare and \
					inLoculPornit(fisierReal, punct, stat):
				# a link from the good folder to a file in the booted location folder: that is where it gets deleted first
				return False, REFUZ_INTERN, dispozitiv, punct
			if fisierReal == fisier and montareFisier == montare:
				continue
			devFisier = stat(fisierReal).st_dev
			if montareFisier != montare or devFisier != devFolder:
				motiv = REFUZ_INTERN if devFisier == devRadacina else REFUZ_NECUNOSCUT
				return False, motiv, montareFisier[0], montareFisier[1]
		if peLocIntern:
			return True, PERMIS_INTERN, dispozitiv, punct
		if tip == "tmpfs":
			return True, PERMIS_RAM, dispozitiv, punct
		if _USB_RX.match(dispozitivReal):
			return True, PERMIS_USB, dispozitiv, punct
		return False, REFUZ_NECUNOSCUT, dispozitiv, punct
	except Exception:
		return False, REFUZ_LIPSA, None, None


# STICK NAME: ofgwrite started from the system does "mkdir -p /newroot/<stick mount point>" via shell (ofgwrite.c,
# umount_rootfs). Without quotes, on a stick with a space in the label (/run/media/HD SATELIT-sda1) the folder is not created,
# the mount move fails without stopping anything, the root is deleted, and tar no longer finds the archive: the receiver
# remains without a system. The image patch adds quotes; in the binary, the string SIR_OFGWRITE_REPARAT remains. With the
# repaired program, only signs that break and quotes are refused; with the unrepaired (or unread) one, only letters, digits and / .
# _ - + , : @ =. ofgwrite takes the mount point from ANY mount of the same device (the last one wins), so all are checked.
CALE_OFGWRITE_BIN = "/usr/bin/ofgwrite_bin"
SIR_OFGWRITE_REPARAT = b'mkdir -p "/newroot/%s"'
REFUZ_SPATII = "spatii"
REFUZ_SEMNE = "semne"

_PUNCT_SIGUR_RX = re.compile(r"^[A-Za-z0-9/._+,:@=-]+$")
_RUPE_GHILIMELE_RX = re.compile(r'["$`\\\r\n]')


def ofgwriteReparat(cale=CALE_OFGWRITE_BIN):
	"""True only if the ofgwrite binary requests the mount folder with quotes; absence or a read error: False."""
	try:
		with open(cale, "rb") as f:
			return SIR_OFGWRITE_REPARAT in f.read()
	except Exception:
		return False


def motivPunct(punct, reparat):
	"""None if ofgwrite can use the mount point; otherwise REFUZ_SPATII or REFUZ_SEMNE."""
	if reparat:
		if not _RUPE_GHILIMELE_RX.search(punct):
			return None
	elif _PUNCT_SIGUR_RX.fullmatch(punct):
		return None
	return REFUZ_SPATII if re.search(r"\s", punct) else REFUZ_SEMNE


def verificaNumeStick(cale, textMontari=None, reparat=None, realpath=os.path.realpath):
	"""(None, None) if ofgwrite can write from `cale`; otherwise (REFUZ_SPATII / REFUZ_SEMNE / REFUZ_LIPSA, the mount
	point that does not work). The path mount and all other mounts of the same device are checked."""
	try:
		if reparat is None:
			reparat = ofgwriteReparat()
		reala = posixpath.normpath(realpath(cale))
		if textMontari is None:
			with open("/proc/mounts", encoding="utf-8", errors="surrogateescape") as f:
				textMontari = f.read()
		montari = citesteMontari(textMontari)
		montare = montareaCaii(reala, montari)
		if montare is None:
			return REFUZ_LIPSA, None
		puncte = [montare[1]] + [p for d, p, t in montari if d == montare[0] and p != montare[1]]
		for punct in puncte:
			motiv = motivPunct(punct, reparat)
			if motiv:
				return motiv, punct
		return None, None
	except Exception:
		return REFUZ_LIPSA, None


# A stick with spaces or signs in the label is not refused and not renamed: its mount is moved to a folder without them, and
# the link from /media leads further to it. The user sees nothing. The label on the stick remains the same, so at the
# next mount (reboot, stick removed and put back) the folder bears its name again, and the move is done again before
# writing. It is possible only when the path passes through a link from /media: paths held by the screen remain good.
DOSAR_MEDIA = "/media"
_FARA_SEMNE_RX = re.compile(r"[^A-Za-z0-9._+,:@=-]")


def mutaMontarea(punct, dosarMedia=DOSAR_MEDIA, dosarTmp="/tmp", ruleaza=subprocess.call):
	"""Moves the `punct` mount next to it, into a folder without spaces and without signs, and remakes the links from /media. True if it
	moved; without a link or with the location occupied, nothing is touched."""
	parinte, nume = posixpath.split(punct)
	nou = posixpath.join(parinte, _FARA_SEMNE_RX.sub("", nume))
	if nou == punct or not _PUNCT_SIGUR_RX.fullmatch(nou):
		return False
	legaturi = []
	for n in os.listdir(dosarMedia):
		loc = posixpath.join(dosarMedia, n)
		if os.path.islink(loc) and posixpath.normpath(os.path.realpath(loc)) == punct:
			legaturi.append(loc)
	if not legaturi:
		return False
	if os.path.ismount(nou) or os.path.islink(nou):
		return False
	os.makedirs(nou, exist_ok=True)
	if os.listdir(nou):
		return False
	temporare = []
	try:
		for loc in legaturi:
			temporar = "%s.hds%d" % (loc, os.getpid())
			if os.path.lexists(temporar):
				os.remove(temporar)
			os.symlink(nou, temporar)
			temporare.append((temporar, loc))
	except OSError:
		for temporar, _loc in temporare:
			os.remove(temporar)
		os.rmdir(nou)
		raise
	if ruleaza(["/bin/mount", "-o", "move", punct, nou], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
			stderr=subprocess.DEVNULL) != 0:
		for temporar, _loc in temporare:
			os.remove(temporar)
		os.rmdir(nou)
		return False
	for temporar, loc in temporare:
		os.replace(temporar, loc)
	# mount.sh deletes the folder written in its file from /tmp upon stick removal
	fisier = posixpath.join(dosarTmp, ".automount-" + nume)
	if os.path.exists(fisier):
		with open(fisier, "w", encoding="utf-8") as f:
			f.write(posixpath.basename(nou) + "\n")
	os.rmdir(punct)
	return True


def pregatesteNumeStick(cale):
	"""(reason, point) like verificaNumeStick, after the mount with spaces or signs has been moved. The refusal remains only if the
	move did not work: then ofgwrite does not start."""
	motiv, punct = verificaNumeStick(cale)
	if motiv not in (REFUZ_SPATII, REFUZ_SEMNE) or posixpath.normpath(os.path.realpath(cale)) == posixpath.normpath(cale):
		return motiv, punct
	try:
		mutaMontarea(punct)
	except Exception as eroare:
		print("[MediuImagine] montarea %s nu s-a mutat: %s" % (punct, eroare))
	return verificaNumeStick(cale)



def _blocuri():
	"""Tools.BlockDevices (0.8.0, MNT1), and when the file runs alone (python3 MediuImagine.py) or is loaded by tests
	without the Tools package: BlockDevices.py nearby"""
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
	baza = os.path.join(os.path.dirname(os.path.abspath(__file__)), "BlockDevices")
	spec = importlib.util.spec_from_file_location("hds_block_devices", baza + (".py" if os.path.exists(baza + ".py") else ".pyc"))
	m = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(m)
	sys.modules["hds_block_devices"] = m
	return m


VITEZE_USB = ((20000, "USB 3.2"), (10000, "USB 3.1"), (5000, "USB 3.0"), (480, "USB 2.0"), (1, "USB 1.1"))


def versiuneUsb(cale, clasa="/sys/class/block", bloc="/sys/block"):
	""""USB 3.0" or "USB 2.0": the speed at which the stick is currently working, from sysfs. A USB 3 stick put into a USB 2 port
	shows 2.0, which is exactly what matters to the user. None when it is not on USB or cannot be read."""
	try:
		with open("/proc/mounts", encoding="utf-8", errors="surrogateescape") as f:
			montare = montareaCaii(posixpath.normpath(os.path.realpath(cale)), citesteMontari(f.read()))
		# 0.8.0 (MNT1): also on the old sysfs (Vu+ Duo2, without /sys/class/block): the stick location from /sys/block/<disk>/device
		loc = _blocuri().sysBlockDevicePath(posixpath.basename(montare[0]), None, None, clasa, bloc)
		while len(loc) > 1:
			fisier = posixpath.join(loc, "speed")
			if os.path.exists(fisier):
				with open(fisier) as f:
					viteza = float(f.read().strip())
				for prag, nume in VITEZE_USB:
					if viteza >= prag:
						return nume
				return None
			loc = posixpath.dirname(loc)
	except Exception:
		pass
	return None


if __name__ == "__main__":
	if len(sys.argv) != 2:
		print("folosire: python3 MediuImagine.py <folderul cu kernel.bin si rootfs.tar.bz2>")
		sys.exit(2)
	permis, motiv, dispozitiv, punct = verificaMediuScriere(sys.argv[1])
	if permis:
		motivNume, punctNume = verificaNumeStick(sys.argv[1])
		if motivNume:
			permis, motiv, punct = False, motivNume, punctNume
	print("%s: %s%s" % ("PERMIS" if permis else "REFUZAT", motiv, " (%s pe %s)" % (dispozitiv, punct) if dispozitiv else ""))
	sys.exit(0 if permis else 1)
