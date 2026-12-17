# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Citirea locurilor GT Media cu nucleu comun, fără montări sau scrieri.

Contract BSP: OE-Alliance meta-amlogic/gtmedia-emmc-slots.bbclass și
recipes-core/gtx-multiboot, revizia 4594621feb72df904b72ebd3ca40eb773a0e21c6.
Formatul XC și cardul C20 cu o singură rădăcină nu folosesc acest contract.
"""
import os
import re

MOTIV_MENIU = "Selectează locul din meniul de pornire GT Media."
# OE-Alliance gtx-bootmenu/startup.h reserves IDs above 32 for special entries.
MAX_USB = 32
MODELE = frozenset(("gtcombo", "gtxcombo"))


def _cale(radacina, cale):
	return os.path.join(radacina or "/", cale.lstrip("/"))


def _citeste(radacina, cale, limita=16384):
	try:
		with open(_cale(radacina, cale), "rb") as f:
			date = f.read(limita + 1)
		return date if len(date) <= limita else b""
	except OSError:
		return b""


def _text(radacina, cale, limita=16384):
	return _citeste(radacina, cale, limita).decode("utf-8", "replace").strip()


def _perechi(text):
	rez = {}
	for rand in text.splitlines():
		k, sep, v = rand.partition("=")
		if sep:
			rez[k.strip()] = v.strip().strip("\"'")
	return rez


def model(radacina=None):
	return _perechi(_text(radacina, "/etc/hdsatelit-model")).get("machinebuild", "")


def _legatura(radacina, cale, tinta):
	cale, tinta = _cale(radacina, cale), _cale(radacina, tinta)
	return os.path.islink(cale) and os.path.realpath(cale) == os.path.realpath(tinta)


def _start(radacina, dev, start, marime=None):
	prefix = "/sys/class/block/" + dev.rsplit("/", 1)[-1]
	if _text(radacina, prefix + "/start", 32) != str(start):
		return False
	return marime is None or _text(radacina, prefix + "/size", 32) == str(marime)


def _record(date, n, kernel):
	try:
		text = date.decode("ascii").strip()
	except UnicodeDecodeError:
		return None
	# These records are initramfs data, never shell commands.
	if not text or len(text) > 1024 or any(c in text for c in "\r\n;`$\\\"'"):
		return None
	p = {}
	for atom in text.split():
		k, sep, v = atom.partition("=")
		if k in p or k not in ("root", "rootsubdir", "kernel", "kernelpolicy", "rootfstype", "rw", "rootwait", "extra"):
			return None
		p[k] = v if sep else ""
	if (p.get("rootsubdir") != "linuxrootfs" + n or p.get("kernel") != kernel or
		p.get("kernelpolicy") != "slot1" or p.get("rootfstype") != "ext4" or
		p.get("rw") != "" or p.get("rootwait") != "" or p.get("extra", "true") != "true" or
		not re.fullmatch(r"UUID=[0-9A-Fa-f-]{8,40}", p.get("root", ""))):
		return None
	return p


def stare(radacina=None, numai=None):
	"""None pentru alt model; pe GT Media inventar numai citit, niciodată țintă de scriere."""
	if model(radacina) not in MODELE:
		return None
	rez = {"locuri": [], "pe_stick": False, "eroare": False, "gtmedia": True, "nativ": False}
	montari = []
	for rand in _text(radacina, "/proc/self/mountinfo", 131072).splitlines():
		c = rand.split()
		if len(c) < 10 or "-" not in c:
			continue
		s = c.index("-")
		if s + 2 < len(c) and not any("\\" in x for x in c[3:5]):
			montari.append((c[2], c[3], c[4], c[s + 1], c[s + 2]))
	curente = [x for x in montari if x[2] == "/" and x[3] == "ext4"]
	if len(curente) != 1:
		return rez
	major_minor, subdir, _m, _f, rootdev = curente[0]
	n = re.fullmatch(r"/linuxrootfs([1-9][0-9]?)", subdir)
	if not n:
		return rez
	if re.fullmatch(r"/dev/sd[a-z]+2", rootdev):
		bootdev, kernel = rootdev[:-1] + "1", rootdev[:-1] + "4"
		sysroot = os.path.realpath(_cale(radacina, "/sys/dev/block/" + major_minor)).replace("\\", "/")
		if "/usb" not in sysroot or not _start(radacina, rootdev, 1050624):
			return rez
		if not _start(radacina, bootdev, 2048) or not _start(radacina, kernel, 919552, 131072):
			return rez
		bootlabel, rootlabel, rez["pe_stick"] = "GTXBOOT", "GTX_OPENATV_USB", True
	elif rootdev == "/dev/mmcblk0p10":
		bootdev, kernel = "/dev/mmcblk0p1", "/dev/mmcblk0p9"
		if not _start(radacina, rootdev, 2293760) or not _start(radacina, kernel, 2162688, 131072):
			return rez
		bootlabel, rootlabel = "GTXSTARTUP", "GTXDATA"
	else:
		return rez
	if not (_legatura(radacina, "/dev/disk/by-label/" + bootlabel, bootdev) and
		_legatura(radacina, "/dev/disk/by-label/" + rootlabel, rootdev)):
		return rez
	if not _legatura(radacina, "/dev/block/by-name/linuxkernel", kernel):
		return rez
	if not _legatura(radacina, "/dev/block/by-name/bootoptions", bootdev):
		return rez
	boots = [x for x in montari if x[2] == "/run/gtx-boot" and x[3] == "vfat" and x[4] == bootdev]
	if len(boots) != 1 or _text(radacina, "/run/gtx-boot/gtx/raw-kernel-v1", 64) != "GTX raw kernel v1":
		return rez
	# Numai citirea antetului. Un dispozitiv de nucleu nu este deschis pentru scriere.
	try:
		with open(_cale(radacina, kernel), "rb") as f:
			if f.read(8) != b"ANDROID!":
				return rez
	except OSError:
		return rez
	recorduri = []
	uuid = None
	# Eight base records identify this layout. USB extensions may be sparse.
	limit = MAX_USB if rez["pe_stick"] else 8
	if int(n[1]) > limit:
		return rez
	for number in range(1, limit + 1):
		loc = str(number)
		path = "/run/gtx-boot/STARTUP_" + loc
		if number > 8 and loc != n[1] and not os.path.lexists(_cale(radacina, path)):
			continue
		date = _citeste(radacina, path, 1024)
		p = _record(date, loc, kernel)
		if not p or (uuid is not None and p["root"] != uuid):
			return rez
		uuid = p["root"]
		recorduri.append((loc, date))
	if not _legatura(radacina, "/dev/disk/by-uuid/" + uuid[5:], rootdev):
		return rez
	rez["nativ"] = True
	if rez["pe_stick"]:
		rez["limita_usb_gt"] = MAX_USB
	# Fără a monta partiții: frații apar numai dacă există deja o montare a întregului ext4.
	intreg = [x[2] for x in montari if x[0] == major_minor and x[1] == "/" and x[3] == "ext4" and x[2] != "/"]
	for loc, date in recorduri:
		if numai is not None and str(numai) != loc:
			continue
		acum = n.group(1) == loc
		sistem = "/" if acum else (intreg[0].rstrip("/") + "/linuxrootfs" + loc if len(intreg) == 1 else None)
		if not sistem or not os.path.exists(_cale(radacina, sistem + "/sbin/init")):
			continue
		info = _perechi(_text(radacina, sistem + "/etc/hdsatelit-model"))
		nume = (info.get("model", "") + " " + info.get("version", "")).strip() or "Enigma2"
		rez["locuri"].append({"loc": loc, "imagine": nume, "acum": acum, "alegere": False,
			"fel": "gtmedia", "strica": False, "motiv": MOTIV_MENIU, "date": date,
			"fisier": "STARTUP_" + loc, "radacina": sistem, "nucleu": kernel})
	return rez
