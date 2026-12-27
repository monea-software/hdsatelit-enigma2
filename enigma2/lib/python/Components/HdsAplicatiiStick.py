# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
#
# NAV8 (0.8.0, Eduard 26.11.2026 07:50: "But can't it install on stick or external hdd?"): large apps (now the web navigator)
# are installed on a stick or USB disk when they do not fit in internal memory (ZGEMMA H8: rootfs has ~173 MB free, navigator
# requires ~170). How OE-Alliance images also do "install to USB": opkg with its own destination (opkg install -d), then
# links from internal memory to files on the stick (like ipkg-link / GNU stow), so the program starts from where it looks
# for it (/usr/bin, /usr/lib, /usr/libexec, /usr/share). The stick must have a file system with links and permissions
# (ext2/3/4 and other Linux ones); on FAT32, exFAT or NTFS packages cannot be unpacked.
#
# The /usr links pass through a SINGLE stable link in internal memory, ROOT (/etc/hds-stick/radacina -> <stick>/hds-aplicatii),
# so a stick mounted elsewhere next time (/media/usb instead of /media/hdd) links again by changing only that link. The opkg destination
# does NOT pass through it (STK0612A, below): it is the real path of the stick. The stick is recognized by the
# hds/id file (the same number also in /etc/hds-stick/id). Without the stick, the links remain broken (Enigma2 does not use them;
# the browser is a separate process) and the opkg destination is removed so that updates do not write anything. Separate from the
# second part of the Vu+ Solo SE (Components/HdsParteaDoua: different destination, different inventory, different files).
import os
import posixpath
import re
import subprocess
import threading
import time



def _(text):
    """Translation of messages upon use; PC tools keep the source."""
    try:
        from builtins import _ as translate
    except ImportError:
        return text
    return translate(text)

DOSAR = "etc/hds-stick"
RADACINA = "etc/hds-stick/radacina"          # stable link to <stick>/hds-aplicatii
FISIER_ID = "etc/hds-stick/id"
FISIER_LEGATURI = "etc/hds-stick/legaturi"
FISIER_PACHETE = "etc/hds-stick/pachete"     # STK0512A: packages on the stick, at the last linking
# STK0512A (05.12.2026): opkg reads /etc/opkg/*.conf in alphabetical order, and the FIRST destination read is the default one.
# "hds-stick.conf" came before opkg.conf (where `dest root /` is), so while the stick was linked, any `opkg install` without -d
# (Extensions, drivers, languages, image update) put new packages on the stick, without links (proven with opkg 0.10.0 from
# the image: "Installing ... on hdsstick"). The current name comes after opkg.conf; the old one is removed at the first
# repair (interface startup, stick inserted or removed).
OPKG_CONF = "etc/opkg/zz-hds-stick.conf"
OPKG_CONF_VECHI = "etc/opkg/hds-stick.conf"
DEST = "hdsstick"
DOSAR_STICK = "hds-aplicatii"
# STK0612A (06.12.2026, AS543 on a Vu+ Solo2 0.8.0): opkg destination was the stable link. opkg 0.10.0 unpacks with
# ARCHIVE_EXTRACT_UNLINK, and for a HARDLINK entry libarchive checks the hard link target and DELETES any symbolic link in
# the middle of the path (check_symlinks_fsobj), then creates missing folders: /etc/hds-stick/radacina became a real folder
# in internal memory and the rest of the package (browser, ~170 MB) would have been unpacked there. Proven in the virtual
# receiver with the image's opkg (R/STK0612A/proba_cauza_hardlink.py). Now the opkg destination is the real path
# of the stick (<point>/hds-aplicatii, without any link in it); package lists therefore have either the stable path (those
# put from 0.8.0) or the real path from then: relDinLista reads both.
_PREFIX_LISTA = re.compile(r"^(?:/etc/hds-stick/radacina|/[^\t]*?/" + re.escape(DOSAR_STICK) + r")(?=/|$)")
# file systems on which opkg can unpack packages (library links, execution bit)
FS_BUNE = ("ext2", "ext3", "ext4", "btrfs", "xfs", "f2fs", "jfs", "reiserfs", "nilfs2")
FS_FARA_LEGATURI = ("vfat", "msdos", "exfat", "fuseblk", "ntfs", "ntfs3")
DISPOZITIV_USB = r"^/dev/sd[a-z]+[0-9]*$"
# only these roots are linked; /etc only files that do not exist (base configuration remains base)
RADACINI = ("usr/", "etc/")
REZERVA_STICK_MIB = 64
# in internal memory, space remains for settings, channel list, guide, and updates (H8: "leave room for settings")
REZERVA_INTERN_MIB = 64
EXTENSIE_MIB = 16
# where the installation goes (planLoc)
INTERN, STICK, FARA_STICK, STICK_LIPSA = "intern", "stick", "fara-stick", "stick-lipsa"


def _c(rad, rel):
	return os.path.join(rad or "/", *rel.split("/"))


def _caleStabila():
	return "/" + RADACINA


def _decodeaza(text):
	return text.replace("\\040", " ").replace("\\011", "\t").replace("\\012", "\n").replace("\\134", "\\")


def montari(rad=None):
	rez = []
	try:
		with open(_c(rad, "proc/mounts"), encoding="utf-8", errors="replace") as f:
			for rand in f:
				p = rand.split()
				if len(p) >= 4:
					rez.append((_decodeaza(p[0]), _decodeaza(p[1]), p[2], p[3]))
	except (IOError, OSError):
		pass
	return rez


def liberMib(cale):
	try:
		s = os.statvfs(cale)
	except (OSError, AttributeError):
		return -1
	return s.f_bavail * s.f_frsize // (1024 * 1024)


def automat():
	"""Only act on a saved choice, never while browsing settings."""
	try:
		from Components.config import config
		return config.usage.hds_spatiu_automat.saved_value == "true"
	except (ImportError, AttributeError):
		return False


def _plin(rad):
	try:
		st = os.statvfs(_c(rad, ""))
		used = st.f_blocks - st.f_bfree
		return (st.f_blocks > 0 and st.f_frsize > 0 and st.f_bavail >= 0 and
			(used > 9 * st.f_bavail or st.f_bavail * st.f_frsize < 100_000_000))
	except (AttributeError, OSError):
		return False


def _disc(disp):
	return re.sub(r"p\d+$" if disp.startswith("/dev/mmcblk") else r"\d+$", "", disp)


def _stocari(rad=None):
	"""[(device, point, fs, rw)]: USB/SATA sticks and disks mounted in /media or /run/media, once per device
	(point in /media first: /media/hdd is the name seen by the user)"""
	pe_disp = {}
	mounts = montari(rad)
	root = next((d for d, p, f, o in mounts if p == "/"), "")
	for disp, punct, fs, opt in mounts:
		if not (punct.startswith("/media/") or punct.startswith("/run/media/")):
			continue
		card = re.fullmatch(r"/dev/(mmcblk\d+)(?:p\d+)?", disp)
		if card:
			# SD slots and onboard eMMC can use either index. Keep a paired card
			# visible after automatic migration has been switched off.
			if not (automat() or idLegat(rad)) or _citeste(_c(rad, "sys/block/%s/device/type" % card[1])) != "SD":
				continue
		elif not re.match(os.environ.get("HDS_STICK_DISPOZITIV") or DISPOZITIV_USB, disp):
			continue
		if _disc(disp) == _disc(root):
			continue
		rw = "ro" not in opt.split(",")
		vechi = pe_disp.get(disp)
		if vechi is None or (vechi[1].startswith("/run/") and punct.startswith("/media/")):
			pe_disp[disp] = (disp, punct, fs, rw)
	return sorted(pe_disp.values(), key=lambda x: x[1])


def locuri(rad=None, liber=None):
	"""Storage where it can be installed: [{point, fs, liber_mib, device}], most space first. `liber` (tests)
	replaces statvfs."""
	rez = []
	for disp, punct, fs, rw in _stocari(rad):
		if fs not in FS_BUNE or not rw:
			continue
		cale = _c(rad, punct.lstrip("/"))
		l = liber(cale) if liber else liberMib(cale)
		if l < 0:
			continue
		rez.append({"punct": punct, "fs": fs, "liber_mib": l, "dispozitiv": disp})
	rez.sort(key=lambda x: -x["liber_mib"])
	return rez


def numeFs(fs):
	"""file system name as the user knows it"""
	return {"vfat": "FAT32", "msdos": "FAT", "exfat": "exFAT", "fuseblk": "NTFS", "ntfs": "NTFS", "ntfs3": "NTFS"}.get(fs, fs)


def stocariFaraLegaturi(rad=None):
	"""Inserted sticks that cannot be used for apps (FAT32, exFAT, NTFS): [{point, fs}]"""
	return [{"punct": p, "fs": fs} for _d, p, fs, _rw in _stocari(rad) if fs in FS_FARA_LEGATURI]


def _citeste(cale):
	try:
		with open(cale, encoding="utf-8") as f:
			return f.read().strip()
	except (IOError, OSError):
		return ""


def idLegat(rad=None):
	v = _citeste(_c(rad, FISIER_ID))
	return v if re.match(r"^[A-Za-z0-9-]{8,64}$", v) else ""


def gasesteStick(rad=None):
	"""Mount point of the linked stick (the one with hds-aplicatii/hds/id = /etc/hds-stick/id), or "" """
	ident = idLegat(rad)
	if not ident:
		return ""
	for _d, punct, _fs, _rw in _stocari(rad):
		if _citeste(os.path.join(_c(rad, punct.lstrip("/")), DOSAR_STICK, "hds", "id")) == ident:
			return punct
	return ""


def _scrieAtomic(cale, text):
	os.makedirs(os.path.dirname(cale), exist_ok=True)
	nou = cale + ".nou"
	with open(nou, "w", encoding="utf-8", newline="\n") as f:
		f.write(text)
		f.flush()
		os.fsync(f.fileno())
	os.replace(nou, cale)


def _scrieDacaAltfel(cale, text):
	if _citeste(cale) == text.strip():
		return False
	_scrieAtomic(cale, text)
	return True


def _numaiDosare(cale):
	"""True when under `cale` there is no file and no link (only empty folders)"""
	for _d, _ds, fisiere in os.walk(cale):
		if fisiere:
			return False
	for d, ds, _f in os.walk(cale):
		if any(os.path.islink(os.path.join(d, x)) for x in ds):
			return False
	return True


def _dosarDeoparte(rad):
	"""STK0612A: ROOT is a real folder in internal memory (left by opkg when the destination went through the link, see
	_PREFIX_LIST). Only deleted with empty folders; with files, it is moved aside, whole, next
	to it (root.folder-<date>), so nothing is lost and the link can be remade. Returns the new name or ""."""
	cale = _c(rad, RADACINA)
	if not os.path.isdir(cale) or os.path.islink(cale):
		if os.path.lexists(cale) and not os.path.islink(cale):
			# a regular file in place of the link: also moved aside
			nou = cale + ".fisier-" + time.strftime("%Y%m%d-%H%M%S")
			os.replace(cale, nou)
			print("[HdsAplicatiiStick] %s era fisier, mutat la %s" % (cale, nou))
			return nou
		return ""
	if _numaiDosare(cale):
		import shutil
		shutil.rmtree(cale)
		print("[HdsAplicatiiStick] %s era dosar gol in memoria interna: sters" % cale)
		return ""
	nou = cale + ".dosar-" + time.strftime("%Y%m%d-%H%M%S")
	os.rename(cale, nou)
	print("[HdsAplicatiiStick] %s era dosar cu fisiere in memoria interna: mutat la %s" % (cale, nou))
	return nou


def _legaturaStabila(rad, punct):
	"""ROOT -> <point>/hds-aplicatii (changed only when different; atomic, via rename). A real folder found in its
	place (STK0612A) is removed first (_folderAside)."""
	cale = _c(rad, RADACINA)
	# relative (../../media/hdd/hds-aplicatii): leads to the same place even in a test or copy root
	tinta = posixpath.relpath(punct.rstrip("/") + "/" + DOSAR_STICK, "/" + posixpath.dirname(RADACINA))
	try:
		if os.readlink(cale) == tinta:
			return False
	except OSError:
		pass
	_dosarDeoparte(rad)
	os.makedirs(os.path.dirname(cale), exist_ok=True)
	nou = cale + ".nou"
	if os.path.lexists(nou):
		if os.path.isdir(nou) and not os.path.islink(nou):
			import shutil
			shutil.rmtree(nou)
		else:
			os.remove(nou)
	os.symlink(tinta, nou)
	os.replace(nou, cale)
	return True


def destinatieReala(rad, punct):
	"""STK0612A: the real path (without links) of the hds-aplicatii folder on the stick mounted at `punct`, as the receiver sees
	it ("/media/hdd/hds-aplicatii"), or "" when the stick is not mounted there now, the folder is missing or is a link, or the
	path has spaces (opkg.conf cannot write them). This is the opkg destination: libarchive no longer has any link to delete."""
	if not punct or not any(p == punct for _d, p, _fs, _rw in _stocari(rad)):
		return ""
	baza = os.path.realpath(_c(rad, ""))
	real = os.path.realpath(_c(rad, punct.lstrip("/")))
	d = os.path.join(real, DOSAR_STICK)
	if not os.path.isdir(d) or os.path.islink(d):
		return ""
	rel = os.path.relpath(real, baza).replace(os.sep, "/")
	if rel == "." or rel.startswith("../") or rel == "..":
		return ""
	cale = "/" + rel.strip("/") + "/" + DOSAR_STICK
	if re.search(r"\s", cale):
		return ""
	return cale


def puneDestinatiaOpkg(rad, pornita, punct=None):
	"""Writes the stick's opkg destination (started) or removes it. STK0612A: the destination is the real path of the
	stick (destinatieReala), not the stable link; when the linked stick is not mounted or its folder is missing, the destination
	exits (an installation to a missing stick would write to internal memory, /media is on root). Returns True when changed."""
	vechi = _c(rad, OPKG_CONF_VECHI)
	if os.path.lexists(vechi):
		# STK0512A: the old name made the stick the default destination of any opkg install
		os.remove(vechi)
	cale = _c(rad, OPKG_CONF)
	scrisa = _destinatieScrisa(rad)
	real = ""
	if pornita:
		real = destinatieReala(rad, punct or gasesteStick(rad))
	if real:
		schimbat = _scrieDacaAltfel(cale, "# HD Satelit: aplicatiile instalate pe stick (numai cat stickul e pus)\n"
			"dest %s %s\n" % (DEST, real))
	else:
		schimbat = os.path.lexists(cale)
		if schimbat:
			os.remove(cale)
	if scrisa and scrisa != real:
		_curataUrmaInterna(rad, scrisa)
	return schimbat


def _prefixNou(cale, real):
	"""`cale` from a list or from Conffiles, with the real prefix `real` when it had an OLD real prefix (other mount
	point); None when it remains as is (stable link, current prefix, other path)"""
	m = _PREFIX_LISTA.match(cale)
	if not m or m.group(0) in (real, _caleStabila()):
		return None
	return real + cale[m.end():]


def aliniazaListe(rad, real):
	"""STK0612A: lists (.list) and Conffiles from the stick's opkg database have the installation destination path in front.
	After the stick was mounted elsewhere (/media/usb instead of /media/hdd), opkg would delete or update files at the old
	path (proven: a deleted extension remained on the stick). Before opkg (destinatieGata) and at repair, the old real prefix becomes
	the current one; those with a stable link (from 0.8.0) remain, they go through it. The hds/prefix sign on the stick skips
	reading when nothing has changed. Returns how many files were rewritten."""
	if not real or not real.startswith("/") or not real.rstrip("/").endswith("/" + DOSAR_STICK):
		return 0
	baza = _c(rad, real.strip("/"))
	semn = os.path.join(baza, "hds", "prefix")
	if _citeste(semn) == real:
		return 0
	dosar = os.path.join(baza, "var", "lib", "opkg")
	rescrise = 0
	fisiere = []
	try:
		fisiere = [os.path.join(dosar, "info", n) for n in sorted(os.listdir(os.path.join(dosar, "info"))) if n.endswith(".list")]
	except OSError:
		pass
	for cale in fisiere:
		try:
			with open(cale, encoding="utf-8", errors="surrogateescape") as f:
				randuri = f.read().split("\n")
		except (IOError, OSError):
			continue
		noi, schimbat = [], False
		for r in randuri:
			camp, sep, rest = r.partition("\t")
			nou = _prefixNou(camp, real)
			if nou is not None:
				r, schimbat = nou + sep + rest, True
			noi.append(r)
		if schimbat:
			_scrieAtomicOctet(cale, "\n".join(noi))
			rescrise += 1
	stare = os.path.join(dosar, "status")
	try:
		with open(stare, encoding="utf-8", errors="surrogateescape") as f:
			randuri = f.read().split("\n")
	except (IOError, OSError):
		randuri = None
	if randuri is not None:
		noi, schimbat = [], False
		for r in randuri:
			if r.startswith(" /"):
				camp, sep, rest = r[1:].partition(" ")
				nou = _prefixNou(camp, real)
				if nou is not None:
					r, schimbat = " " + nou + sep + rest, True
			noi.append(r)
		if schimbat:
			_scrieAtomicOctet(stare, "\n".join(noi))
			rescrise += 1
	if os.path.isdir(os.path.join(baza, "hds")):
		_scrieAtomic(semn, real + "\n")
	if rescrise:
		print("[HdsAplicatiiStick] listele de pe stick aduse la %s: %d fisiere" % (real, rescrise))
	return rescrise


def _scrieAtomicOctet(cale, text):
	"""like _writeAtomic, with bytes preserved (filenames in lists can have any bytes)"""
	nou = cale + ".nou"
	with open(nou, "w", encoding="utf-8", errors="surrogateescape", newline="") as f:
		f.write(text)
		f.flush()
		os.fsync(f.fileno())
	os.replace(nou, cale)


def _destinatieScrisa(rad):
	"""hdsstick destination path from the stick's opkg file, or "" """
	for rand in _citeste(_c(rad, OPKG_CONF)).splitlines():
		p = rand.split()
		if len(p) >= 3 and p[0] == "dest" and p[1] == DEST:
			return p[2]
	return ""


def _curataUrmaInterna(rad, cale):
	"""STK0612A: With the stick removed and the opkg destination still set, any opkg command (including
	`opkg update`) creates <point>/hds-aplicatii/var/lib/opkg with an empty state in internal memory (/media is at root; proven
	in virtual receiver). It is only deleted when nothing is mounted outside the root and it contains no files (i.e., no packages).
	Do not discard."""
	try:
		if not cale.startswith("/") or not cale.rstrip("/").endswith("/" + DOSAR_STICK) or cale.startswith("/etc/"):
			return False
		for _d, p, _fs, _o in montari(rad):
			if p not in ("/", "") and (cale == p or cale.startswith(p.rstrip("/") + "/")):
				return False
		d = _c(rad, cale.strip("/"))
		if not os.path.isdir(d) or os.path.islink(d):
			return False
		for dd, ds, fs in os.walk(d):
			if any(os.path.islink(os.path.join(dd, x)) for x in ds):
				return False
			for f in fs:
				p = os.path.join(dd, f)
				if os.path.islink(p) or os.path.getsize(p) > 0:
					return False
		import shutil
		shutil.rmtree(d)
		print("[HdsAplicatiiStick] urma goala a destinatiei opkg din memoria interna stearsa: %s" % cale)
		return True
	except Exception as e:
		print("[HdsAplicatiiStick] urma destinatiei: %r" % (e,))
		return False


def destinatieGata(rad=None):
	"""STK0612A: Just before ANY opkg command to hdsstick (install, update, remove; TV, web page, manually added browser,
	calibration): the connected stick is mounted, it has the hds-aplicatii folder, the stable link is a link (a folder found in its place
	is removed), and the opkg destination is the real path of the stick. Otherwise, the opkg destination is unset so that opkg does not
	write anything to internal memory. A guard for location, not safety: it protects the receiver's small internal memory.
	None = done, otherwise text for the user."""
	text = _("Stickul ales pentru instalare nu mai este pus sau nu mai poate fi scris. Pune-l la loc și instalează din nou.")
	try:
		punct = gasesteStick(rad) if idLegat(rad) else ""
		real = destinatieReala(rad, punct) if punct else ""
		if not real:
			puneDestinatiaOpkg(rad, False)
			return text
		_legaturaStabila(rad, punct)
		puneDestinatiaOpkg(rad, True, punct)
		if not os.path.islink(_c(rad, RADACINA)) or not os.path.isfile(_c(rad, OPKG_CONF)):
			puneDestinatiaOpkg(rad, False)
			return text
		aliniazaListe(rad, real)
		return None
	except Exception as e:
		print("[HdsAplicatiiStick] destinatieGata: %r" % (e,))
		try:
			puneDestinatiaOpkg(rad, False)
		except Exception:
			pass
		return text


def _idNou():
	try:
		with open("/proc/sys/kernel/random/uuid") as f:
			return f.read().strip()
	except (IOError, OSError):
		import random
		return "%08x-%04x-%04x" % (random.getrandbits(32), random.getrandbits(16), random.getrandbits(16))


def leaga(punct, rad=None):
	"""Prepares the stick from `punct` (hds-aplicatii folder and its number) and links it to the receiver. If a stick is already
	linked and inserted, it keeps that one. (ok, point or message)"""
	vechi = gasesteStick(rad)
	if vechi:
		# STK0612A: opkg destination (real path) before the link, then the guard: without a destination, nothing is installed.
		puneDestinatiaOpkg(rad, True, vechi)
		_legaturaStabila(rad, vechi)
		if destinatieGata(rad):
			return False, _("stocarea %s nu se poate folosi (lipseste, e numai pentru citire sau nu are legaturi)") % vechi
		return True, vechi
	if not any(l["punct"] == punct for l in locuri(rad)):
		return False, _("stocarea %s nu se poate folosi (lipseste, e numai pentru citire sau nu are legaturi)") % punct
	d = os.path.join(_c(rad, punct.lstrip("/")), DOSAR_STICK)
	ident = _citeste(os.path.join(d, "hds", "id"))
	if not re.match(r"^[A-Za-z0-9-]{8,64}$", ident):
		ident = _idNou()
		_scrieAtomic(os.path.join(d, "hds", "id"), ident + "\n")
	_scrieAtomic(_c(rad, FISIER_ID), ident + "\n")
	puneDestinatiaOpkg(rad, True, punct)
	_legaturaStabila(rad, punct)
	if destinatieGata(rad):
		return False, _("stocarea %s nu se poate folosi (lipseste, e numai pentru citire sau nu are legaturi)") % punct
	return True, punct


# ---------------------------------------------------------------- packages on stick and links

def _dosarOpkg(rad):
	return os.path.join(_c(rad, RADACINA), "var", "lib", "opkg")


def instalate(rad=None):
	"""{name: version} from the destination status on the stick (empty without stick)"""
	rez = {}
	try:
		with open(os.path.join(_dosarOpkg(rad), "status"), encoding="utf-8", errors="replace") as f:
			strofe = f.read().split("\n\n")
	except (IOError, OSError):
		return rez
	for s in strofe:
		d = {}
		for rand in s.splitlines():
			k, _sep, v = rand.partition(":")
			if _sep and not rand.startswith(" "):
				d[k.strip().lower()] = v.strip()
		st = d.get("status", "").split()
		if d.get("package") and "installed" in st and "not-installed" not in st:
			rez[d["package"]] = d.get("version", "")
	return rez


def relDinLista(rand):
	"""The path of a row from a package's list (.list) on the stick relative to the hds-aplicatii folder ("usr/bin/x"), without the
	destination prefix: stable link (packages installed since 0.8.0) or the real path of the stick (from STK0612A, any mount point
	since then). "" for the folder itself, None for a path that is not part of the destination."""
	cale = (rand or "").split("\t", 1)[0].strip()
	m = _PREFIX_LISTA.match(cale)
	if not m:
		return None
	return cale[m.end():].strip("/")


def fisiereDestinatie(rad=None):
	"""{relative path: package} for files (and links) of packages on the stick, only under ROOTS"""
	info = os.path.join(_dosarOpkg(rad), "info")
	rez = {}
	try:
		nume = sorted(n for n in os.listdir(info) if n.endswith(".list"))
	except OSError:
		return rez
	baza = _c(rad, RADACINA)
	for n in nume:
		try:
			with open(os.path.join(info, n), encoding="utf-8", errors="replace") as f:
				randuri = f.read().splitlines()
		except (IOError, OSError):
			continue
		for r in randuri:
			r = relDinLista(r)
			if not r or ".." in r.split("/") or not r.startswith(RADACINI):
				continue
			p = os.path.join(baza, *r.split("/"))
			if os.path.isdir(p) and not os.path.islink(p):
				continue
			rez.setdefault(r, n[:-5])
	return rez


def _tinta(rel):
	return _caleStabila().rstrip("/") + "/" + rel


def _aNoastra(cale, tinta):
	try:
		return os.path.islink(cale) and os.readlink(cale) == tinta
	except OSError:
		return False


def _peStick(cale, rad=None):
	"""True when `cale` (a path in internal memory) leads, through links, to the folder on the stick"""
	try:
		r = os.path.realpath(cale)
		s = os.path.realpath(_c(rad, RADACINA))
	except OSError:
		return False
	return r == s or r.startswith(s.rstrip("/") + "/")


def citesteInventar(rad=None):
	rez = {}
	try:
		with open(_c(rad, FISIER_LEGATURI), encoding="utf-8") as f:
			for rand in f:
				p = rand.rstrip("\n").split("\t")
				if len(p) == 2 and p[0] and p[1]:
					rez[p[0]] = p[1]
	except (IOError, OSError):
		pass
	return rez


def _scrieInventar(rad, inv):
	_scrieDacaAltfel(_c(rad, FISIER_LEGATURI), "".join("%s\t%s\n" % (k, inv[k]) for k in sorted(inv)))


def legaturiDorite(rad=None, inventar=None):
	"""({path: target}, [conflicts]): for each file on the stick, the highest folder that does not exist in internal memory
	(or is already our link); when all parents exist as base folders, the file itself. A path occupied by the base (file
	or foreign link) is a conflict: the base file remains, I do not overwrite it."""
	inventar = inventar or {}
	dorite, conflicte = {}, []
	for rel in sorted(fisiereDestinatie(rad)):
		parti = rel.split("/")
		for i in range(2, len(parti) + 1):
			p = "/".join(parti[:i])
			if p in dorite:
				break
			full = _c(rad, p)
			t = _tinta(p)
			if not os.path.lexists(full) or _aNoastra(full, t) or (p in inventar and _aNoastra(full, inventar[p])):
				dorite[p] = t
				break
			if i < len(parti) and os.path.isdir(full) and not _peStick(full, rad):
				continue
			conflicte.append(p)
			break
	return dorite, sorted(set(conflicte))


def reconciliaza(rad=None, numai_scoate=False):
	"""Brings links from internal memory to the package lists on the stick. Removes only the links from the inventory
	that are still ours. {"added", "removed", "conflicts"}"""
	inv = citesteInventar(rad)
	dorite, conflicte = ({}, []) if numai_scoate else legaturiDorite(rad, inv)
	puse, scoase = [], []
	for rel in sorted(inv, key=lambda x: -x.count("/")):
		if dorite.get(rel) == inv[rel]:
			continue
		full = _c(rad, rel)
		if _aNoastra(full, inv[rel]):
			os.remove(full)
			scoase.append(rel)
		del inv[rel]
	for rel in sorted(dorite, key=lambda x: x.count("/")):
		full = _c(rad, rel)
		if _aNoastra(full, dorite[rel]):
			inv[rel] = dorite[rel]
			continue
		parinte = os.path.dirname(full)
		if os.path.lexists(full) or not os.path.isdir(parinte) or _peStick(parinte, rad):
			conflicte.append(rel)
			continue
		os.symlink(dorite[rel], full)
		inv[rel] = dorite[rel]
		puse.append(rel)
	_scrieInventar(rad, inv)
	if not numai_scoate and gasesteStick(rad):
		# STK0512A: package names on the stick remain known in internal memory even when the stick is removed (pachetPeStickLipsa)
		_scrieDacaAltfel(_c(rad, FISIER_PACHETE), "".join("%s\n" % n for n in sorted(instalate(rad))))
	return {"puse": puse, "scoase": scoase, "conflicte": sorted(set(conflicte))}


def _ruleaza(argv, timp=120):
	try:
		return subprocess.run(argv, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=timp).returncode
	except (OSError, subprocess.SubprocessError):
		return -1


def dupaInstalare(rad=None):
	"""After opkg install -d: links, then library and font cache (package scripts ran
	before the links existed)"""
	r = reconciliaza(rad)
	if not rad or rad == "/":
		if os.access("/sbin/ldconfig", os.X_OK):
			_ruleaza(["/sbin/ldconfig"], 120)
		if os.access("/usr/bin/fc-cache", os.X_OK):
			_ruleaza(["/usr/bin/fc-cache", "-s"], 300)
	return r


def repara(rad=None):
	"""At interface boot and every time a stick is inserted or removed: links the apps stick (wherever it is mounted now), sets the opkg
	destination and links; without a stick it removes the opkg destination. Returns WITHOUT (nothing on stick), STICK or STICK_LIPSA. Do
	not discard."""
	try:
		if not idLegat(rad):
			puneDestinatiaOpkg(rad, False)
			return "fara"
		punct = gasesteStick(rad)
		if not punct:
			puneDestinatiaOpkg(rad, False)
			return STICK_LIPSA
		# STK0512A/STK0612A: opkg destination first (old name out, real path in) and then the link: otherwise, a link
		# that cannot be made (a folder in its place) leaves the old name, meaning the stick is the default destination.
		puneDestinatiaOpkg(rad, True, punct)
		_legaturaStabila(rad, punct)
		try:
			# an opkg started now would rewrite the status with old paths at exit; destinatieGata aligns them before
			# the next opkg to the stick
			if not _opkgOcupat(rad):
				aliniazaListe(rad, destinatieReala(rad, punct) or _destinatieScrisa(rad))
		except Exception as e:
			print("[HdsAplicatiiStick] listele de pe stick: %r" % (e,))
		reconciliaza(rad)
		return STICK
	except Exception as e:
		print("[HdsAplicatiiStick] repara: %r" % (e,))
		try:
			puneDestinatiaOpkg(rad, False)
		except Exception:
			pass
		return "eroare"


def reparaRepede(rad=None):
	"""As repair, without link reconciliation (which reads all lists on the stick): only the stable link to the linked
	stick, wherever it is mounted now, and the opkg destination. For the first reading of plugins (PluginComponent), on
	the interface thread; full reconciliation remains at session boot (HdsLimbaRestaurare). Do not discard."""
	try:
		if not idLegat(rad):
			puneDestinatiaOpkg(rad, False)
			return "fara"
		punct = gasesteStick(rad)
		if not punct:
			puneDestinatiaOpkg(rad, False)
			return STICK_LIPSA
		puneDestinatiaOpkg(rad, True, punct)
		_legaturaStabila(rad, punct)
		return STICK
	except Exception as e:
		print("[HdsAplicatiiStick] reparaRepede: %r" % (e,))
		try:
			puneDestinatiaOpkg(rad, False)
		except Exception:
			pass
		return "eroare"


def peStickLipsa(pachet, rad=None):
	"""True when `pachet` was installed on the linked stick, and the stick is not inserted now (its links lead nowhere)"""
	if not idLegat(rad) or gasesteStick(rad):
		return False
	# The link inventory remains in internal memory: the program (usr/bin/<package>) is our link to the stick
	rel = "usr/bin/" + pachet
	return citesteInventar(rad).get(rel, "").startswith(_caleStabila() + "/")


def gbNecesari(trebuie_octeti):
	"""How many GB the stick must have at least (rounded up, minimum 1)"""
	mib = trebuie_octeti // (1024 * 1024) + REZERVA_STICK_MIB
	return max(1, (mib + 1023) // 1024)


def _preferaDisc(plan, rad, liber, trebuie_octeti):
	"""Keep room for updates when a large optional install would leave little flash.

	This is only a preference. Preserve the existing internal plan if there is
	no better compatible disk, including when a previously paired disk is away.
	"""
	intern = plan["liber_intern_mib"]
	# Only large installs (16 MiB or more) justify using a removable disk.
	if intern < 0 or trebuie_octeti < 16 * 1024 ** 2 or intern - plan["trebuie_mib"] >= 100:
		return
	legat = None
	if idLegat(rad):
		legat = gasesteStick(rad)
		if not legat:
			return
	for disc in locuri(rad, liber):
		if legat is not None and disc["punct"] != legat:
			continue
		if disc["liber_mib"] > intern and disc["liber_mib"] >= plan["trebuie_mib"] + REZERVA_STICK_MIB:
			plan.update(unde=STICK, punct=disc["punct"], liber_stick_mib=disc["liber_mib"])
			return


def planLoc(trebuie_octeti, rad=None, liber_intern=None, liber=None):
	"""Where an app is installed from `trebuie_octeti` (unpacked): {"where": INTERNAL / STICK / FARA_STICK / STICK_LIPSA,
	"point": chosen stick, "liber_intern_mib", "liber_stick_mib", "trebuie_mib", "gb": GB needed on stick,
	"fara_legaturi": FAT32/NTFS sticks inserted}. Same answer for TV card, web page and installation."""
	trebuie_mib = trebuie_octeti // (1024 * 1024) + 1
	if liber_intern is None:
		liber_intern = liberMib(_c(rad, ""))
	d = {"unde": FARA_STICK, "punct": "", "liber_intern_mib": liber_intern, "liber_stick_mib": -1,
		"trebuie_mib": trebuie_mib, "gb": gbNecesari(trebuie_octeti), "fara_legaturi": stocariFaraLegaturi(rad)}
	if idLegat(rad):
		# Applications go on the same stick as previous ones (only one, so that links remain simple)
		punct = gasesteStick(rad)
		if not punct:
			d["unde"] = STICK_LIPSA
			return d
		l = liber(_c(rad, punct.lstrip("/"))) if liber else liberMib(_c(rad, punct.lstrip("/")))
		d.update(punct=punct, liber_stick_mib=l)
		d["unde"] = STICK if l >= trebuie_mib + REZERVA_STICK_MIB else FARA_STICK
		return d
	fits = liber_intern >= trebuie_mib + REZERVA_INTERN_MIB
	if liber_intern < 0 or (fits and not (automat() and _plin(rad))):
		d["unde"] = INTERN
		_preferaDisc(d, rad, liber, trebuie_octeti)
		return d
	if fits:
		d["unde"] = INTERN
	for l in locuri(rad, liber):
		if l["liber_mib"] >= trebuie_mib + REZERVA_STICK_MIB:
			d.update(unde=STICK, punct=l["punct"], liber_stick_mib=l["liber_mib"])
			return d
	return d


# ---------------------------------------------------------------- STK0512A: any package from feed
# Eduard, 05.12.2026 08:47: "for all receivers that have small flash storage, and our image takes up all the space, how does it later
# get the rest from the feed, where does it install it? Does it go on the stick?" The NAV8 path (opkg -d hdsstick and links in /usr
# and /etc) is now for any package placed by the user from Extensions (TV and web page): when it doesn't fit in internal memory
# with REZERVA_INTERN_MIB and a good stick is plugged in, the package and its new dependencies go on that same stick. On a receiver with
# space, nothing changes: internal memory first, and a linked stick (browser, calibration) does not pull small packages (planLoc
# of large applications would have sent them there). Without stick: internal, as before, as much as fits with REZERVA_MINIMA_MIB;
# otherwise a message, without half-installation.

# the feed does not have Installed-Size: unpacked size = .ipk x FACTOR_DESFACUT. Measured on 05.12.2026 (R/STK0512A,
# all feed packages 0.8.0 a16 and external feed, occupancy in blocks of 4 KiB): median 1,95 (all) - 4,33 (mips32el), weighted
# 1,9-3,1; on UBIFS (small memory) files are also compressed, so 4 does not remain below what is actually written
FACTOR_DESFACUT = 4
# Without a stick, opkg does not start below this: opkg state and lists also grow, and an ENOSPC in the middle leaves the package half-installed
# (until now nothing is checked: opkg does not know the size without Installed-Size).
REZERVA_MINIMA_MIB = 4
# Files in /lib: the kernel loads them at startup or when the device is connected (before the stick) and they need depmod;
# links are made only under /usr and /etc (ROOTS). They remain in internal memory.
PREFIXE_INTERNE = ("kernel-module-", "firmware-", "linux-firmware")
# At least one block per package (state files and opkg lists)
BLOC_MIN = 4096


def numaiIntern(nume):
	return (nume or "").startswith(PREFIXE_INTERNE)


def nevoiePachete(pachete):
	"""Estimated unpacked bytes for packages installing now (objects with .size and .marime_instalat)"""
	total = 0
	for p in pachete:
		instalat = int(getattr(p, "marime_instalat", 0) or 0)
		ipk = int(getattr(p, "marime", 0) or 0)
		total += max(instalat, ipk * FACTOR_DESFACUT, BLOC_MIN)
	return total


def _locStick(punct, rad=None, liber=None):
	"""liber_mib of the stick from `punct` when it is good (file system with links, writing), otherwise None"""
	for l in locuri(rad, liber):
		if l["punct"] == punct:
			return l["liber_mib"]
	return None


def planPachet(trebuie_octeti, rad=None, liber_intern=None, liber=None, numai_intern=False):
	"""Where any package from the feed goes (STK0512A), unpacked `trebuie_octeti`. Same dictionary as planLoc, plus "missing" (linked
	stick is not inserted) and "rezerva_mib". Order: INTERNAL when it remains REZERVA_INTERN_MIB (as before); otherwise STICK on
	the linked stick (inserted and with space), and without a linked stick on the first good stick with space; otherwise INTERNAL
	if it fits with REZERVA_MINIMA_MIB (behavior until now without stick); otherwise STICK_LIPSA (linked stick is not inserted)
	or FARA_STICK (no space anywhere; "point" = full linked stick). `numai_intern`: drivers and firmware."""
	trebuie_mib = trebuie_octeti // (1024 * 1024) + 1
	if liber_intern is None:
		liber_intern = liberMib(_c(rad, ""))
	d = {"unde": FARA_STICK, "punct": "", "liber_intern_mib": liber_intern, "liber_stick_mib": -1,
		"trebuie_mib": trebuie_mib, "gb": gbNecesari(trebuie_octeti), "fara_legaturi": stocariFaraLegaturi(rad),
		"lipsa": False, "rezerva_mib": REZERVA_STICK_MIB, "numai_intern": bool(numai_intern)}
	prefer_external = not numai_intern and trebuie_octeti >= EXTENSIE_MIB * 1024 ** 2 and automat() and _plin(rad)
	if liber_intern < 0 or (liber_intern >= trebuie_mib + REZERVA_INTERN_MIB and not prefer_external):
		d["unde"] = INTERN
		if not numai_intern:
			_preferaDisc(d, rad, liber, trebuie_octeti)
		return d
	if not numai_intern:
		if idLegat(rad):
			# A single stick for everything on the stick, so that links remain simple (like for NAV8 applications)
			punct = gasesteStick(rad)
			if punct:
				l = _locStick(punct, rad, liber)
				d.update(punct=punct, liber_stick_mib=-1 if l is None else l)
				if l is not None and l >= trebuie_mib + REZERVA_STICK_MIB:
					d["unde"] = STICK
					return d
			else:
				d["lipsa"] = True
		else:
			for l in locuri(rad, liber):
				if l["liber_mib"] >= trebuie_mib + REZERVA_STICK_MIB:
					d.update(unde=STICK, punct=l["punct"], liber_stick_mib=l["liber_mib"])
					return d
	if liber_intern >= trebuie_mib + REZERVA_MINIMA_MIB:
		d["unde"] = INTERN
		return d
	d["unde"] = STICK_LIPSA if d["lipsa"] else FARA_STICK
	return d


def identitate(punct, rad=None):
	"""(device, (st_dev, st_ino) of the point, stick number): same stick before opkg as at confirmation"""
	cale = _c(rad, punct.lstrip("/"))
	try:
		st = os.stat(cale)
		inod = [st.st_dev, st.st_ino]
	except OSError:
		inod = None
	disp = next((d for d, p, _fs, _o in montari(rad) if p == punct), "")
	ident = _citeste(os.path.join(cale, DOSAR_STICK, "hds", "id"))
	return [disp, inod, ident if re.match(r"^[A-Za-z0-9-]{8,64}$", ident) else ""]


def acelasiStick(a, b):
	"""Two identities (identity()) are the same stick: same device and same point (st_dev, st_ino), and the stick number
	is the same when both have it (the first installation writes it only after confirmation, in link)"""
	if not a or not b or list(a[:2]) != list(b[:2]):
		return False
	return not (a[2] and b[2]) or a[2] == b[2]


def locLaFel(a, b):
	"""Two confirmed locations (locConfirmat) are the same location: same type, same point and same stick"""
	a, b = a or {}, b or {}
	if a.get("unde") != b.get("unde") or a.get("punct") != b.get("punct"):
		return False
	return a.get("unde") != STICK or acelasiStick(a.get("identitate"), b.get("identitate"))


def locConfirmat(loc, trebuie_octeti, rad=None):
	"""What holds the plan confirmed by the user (compared before opkg and when the plan is rebuilt from the new list)"""
	return {"nevoie": int(trebuie_octeti), "unde": loc["unde"], "punct": loc["punct"],
		"identitate": identitate(loc["punct"], rad) if loc["unde"] == STICK else None}


def pregatestePachete(confirmat, rad=None, liber=None):
	"""Just before opkg -d hdsstick: same stick as at confirmation, still good and with space; links it (hds-aplicatii
	folder, number, /etc/hds-stick/radacina, opkg destination). None = ready, otherwise text for user."""
	punct = confirmat.get("punct") or ""
	trebuie_mib = int(confirmat.get("nevoie") or 0) // (1024 * 1024) + 1
	l = _locStick(punct, rad, liber) if punct else None
	if l is None:
		return _("Stickul ales pentru instalare nu mai este pus sau nu mai poate fi scris. Pune-l la loc și instalează din nou.")
	if l < trebuie_mib + REZERVA_STICK_MIB:
		return _("Pe stickul de la %s nu mai e loc: trebuie %d MB liberi.") % (punct, trebuie_mib + REZERVA_STICK_MIB)
	if not acelasiStick(identitate(punct, rad), confirmat.get("identitate")):
		return _("Locul instalării s-a schimbat (alt stick). Instalează din nou.")
	ok, ales = leaga(punct, rad)
	if not ok or ales != punct:
		return _("Stickul ales pentru instalare nu mai este pus sau nu mai poate fi scris. Pune-l la loc și instalează din nou.")
	return None


def _stari(rad=None):
	"""{package: list of words from Status} from the stick's opkg database"""
	rez = {}
	try:
		with open(os.path.join(_dosarOpkg(rad), "status"), encoding="utf-8", errors="replace") as f:
			strofe = f.read().split("\n\n")
	except (IOError, OSError):
		return rez
	for s in strofe:
		d = {}
		for rand in s.splitlines():
			k, _sep, v = rand.partition(":")
			if _sep and not rand.startswith(" "):
				d[k.strip().lower()] = v.strip()
		if d.get("package"):
			rez[d["package"]] = d.get("status", "").split()
	return rez


def nedesfacute(rad=None):
	"""Packages on the stick left "unpacked" / "half-configured": their postinst ran before the links"""
	return sorted(n for n, st in _stari(rad).items() if st[-1:] and st[-1] in ("unpacked", "half-configured"))


def fisiereInAfara(nume=None, rad=None):
	"""[(package, path)] files of packages on the stick that are not under /usr or /etc (no links are made for them)"""
	info = os.path.join(_dosarOpkg(rad), "info")
	rez = []
	try:
		liste = sorted(n for n in os.listdir(info) if n.endswith(".list"))
	except OSError:
		return rez
	for n in liste:
		if nume is not None and n[:-5] not in nume:
			continue
		try:
			with open(os.path.join(info, n), encoding="utf-8", errors="replace") as f:
				randuri = f.read().splitlines()
		except (IOError, OSError):
			continue
		for r in randuri:
			r = r.split("\t", 1)[0].strip()
			rel = relDinLista(r)
			if rel is None:
				rel = r.lstrip("/")
			p = os.path.join(_c(rad, RADACINA), *rel.split("/")) if rel else ""
			if rel and not rel.startswith(RADACINI) and not (os.path.isdir(p) and not os.path.islink(p)):
				rez.append((n[:-5], "/" + rel))
	return rez


def _opkg():
	for p in ("/usr/bin/opkg", "/bin/opkg"):
		if os.access(p, os.X_OK):
			return p
	return ""


def dupaPachete(rad=None, ruleaza=None):
	"""After opkg on stick (install or update): links, ldconfig and fc-cache (dupaInstalare), then `opkg
	configure` for packages left unpacked (their scripts ran when links did not exist yet: a postinst writing to
	/usr/lib/enigma2/... would fail), and at the end files without a link. Do not discard.
	{"installed", "removed", "conflicts", "configured", "failed", "in_afara"}"""
	try:
		r = reconciliaza(rad)
	except Exception as e:  # noqa: BLE001  (the result is provided by the stick's opkg database)
		print("[HdsAplicatiiStick] legaturile dupa opkg: %r" % (e,))
		r = {"puse": [], "scoase": [], "conflicte": []}
	if (not rad or rad == "/") and r["puse"]:
		# like dupaInstalare, but fc-cache (can take minutes on receiver) only when fonts have arrived
		if os.access("/sbin/ldconfig", os.X_OK):
			_ruleaza(["/sbin/ldconfig"], 120)
		if any("/fonts" in "/" + p for p in r["puse"]) and os.access("/usr/bin/fc-cache", os.X_OK):
			_ruleaza(["/usr/bin/fc-cache", "-s"], 300)
	r["configurate"], r["nereusite"] = [], []
	ramase = nedesfacute(rad)
	program = _opkg()
	for n in ramase:
		if not program:
			r["nereusite"].append(n)
			continue
		from Components.HdsPachete import cu_lista
		cod = cu_lista([program, "configure", n], lambda a: (ruleaza or _ruleaza)(a, 600), rad or "/")         # COR2412A
		(r["configurate"] if cod == 0 else r["nereusite"]).append(n)
	r["in_afara"] = fisiereInAfara(rad=rad)
	return r


def pachetPeStickLipsa(nume, rad=None):
	"""True when `nume` was on the linked stick at the last linking, and the stick is not inserted now (like peStickLipsa, for any
	package): a re-installation would put it a second time, in internal memory"""
	if not idLegat(rad) or gasesteStick(rad):
		return False
	try:
		with open(_c(rad, FISIER_PACHETE), encoding="utf-8") as f:
			return nume in set(r.strip() for r in f)
	except (IOError, OSError):
		return False


def textPeStickLipsa():
	return _("Extensia e pusă pe stick, iar stickul nu e pus acum. Pune stickul la loc: extensia merge din nou, fără "
		"instalare.")


def textLocPachet(loc):
	"""The value of the "Installation location" row in the confirmation window (TV and web page)"""
	ramas = max(0, loc["liber_stick_mib"] - loc["trebuie_mib"])
	return _("pe stick (%s), rămân %s liberi; extensia merge cât stickul e pus") % (loc["punct"], _mib(ramas))


def _mib(mib):
	if mib >= 1024:
		return ("%.1f GB" % (mib / 1024.0)).replace(".", ",")
	return "%d MB" % mib


def textNuIncapePachet(loc):
	"""What the user sees when the package has nowhere to go (STK0512A): how much is needed, how much is free, and what to do, in short"""
	if loc["unde"] == STICK_LIPSA:
		return _("Nu încape în memoria internă, iar stickul pe care receptorul pune extensiile nu e pus acum. Pune stickul la "
			"loc și instalează din nou.")
	text = _("Nu încape în memoria internă: trebuie %d MB, sunt %d MB liberi.") % (
		loc["trebuie_mib"] + REZERVA_MINIMA_MIB, max(0, loc["liber_intern_mib"]))
	if loc.get("numai_intern"):
		return text + " " + _("Driverele, modulele de acces și limbile rămân în memoria internă: șterge o extensie de care nu "
			"ai nevoie și încearcă din nou.")
	if loc["punct"]:
		return text + " " + _("Pe stickul de la %s nu mai e loc: trebuie %d MB liberi.") % (
			loc["punct"], loc["trebuie_mib"] + REZERVA_STICK_MIB)
	fat = loc.get("fara_legaturi") or []
	if fat:
		return text + " " + _("Stickul de la %s este %s: din Meniu > Setări > Înregistrări și discuri > Formatarea discului îl "
			"poți formata ext4 (se șterge tot de pe el), apoi instalează din nou și extensia se pune pe el.") % (fat[0]["punct"], numeFs(fat[0]["fs"]))
	return text + " " + _("Pune în receptor un stick sau un disc USB formatat ext4, cu cel puțin %d GB liberi, și instalează "
		"din nou: extensia se pune singură pe el.") % loc["gb"]


# ---------------------------------------------------------------- STK0612A: what must stay in internal memory AS543
# (06.12.2026, Vu+ Solo2 0.8.0): as long as hds-stick.conf came before opkg.conf (fixed in STK0512A), any opkg install
# without -d put packages on the stick: access modules (OSCam, NCam) and their libraries, languages, help, OCR, new update
# packages. They don't work from the stick (modules start before the stick, languages are searched in internal memory,
# image packages are not allowed to leave with the stick). mutaInterne moves them automatically to internal memory, with
# their files and opkg database entry, only when they fit (reserve REZERVA_MINIMA_MIB, like an installation without a stick);
# applications placed on the stick by choice (browser, calibration, large extensions from Extensions) remain, linked. Same
# for packages in a root.folder-* folder (moved aside by _folderAside): their files are already in internal memory, so
# they move to root by renaming, without extra space.

PREFIXE_INTERNE_MUTARE = PREFIXE_INTERNE + ("enigma2-plugin-softcams-", "softcam-", "hdsatelit-ajutor", "hds-ocr",
	"enigma2-locale-")
_LIMBA_IMAGINII = re.compile(r"^enigma2-hdsatelit-po-[a-z]{2,3}$")
# Applications put on the stick by choice (NAV8, CAL0312A): remain there, linked
CU_VOIE_PE_STICK = ("hds-navigator", "hds-calibration-assets")


def trebuieIntern(nume, imagine=(), pe_stick=()):
	"""The package does not work from the stick: drivers and firmware, access modules, languages and help, OCR, or it is part
	of the image (`imagine` manifest)"""
	if not nume or nume in CU_VOIE_PE_STICK:
		return False
	if nume.startswith(PREFIXE_INTERNE + ("enigma2-plugin-softcams-", "softcam-")):
		return True
	if nume in pe_stick:
		return False
	return nume.startswith(PREFIXE_INTERNE_MUTARE) or bool(_LIMBA_IMAGINII.match(nume)) or nume in imagine


def _strofe(cale):
	"""[(name, text)] from the opkg status file `cale` (the stanza text exactly)"""
	try:
		with open(cale, encoding="utf-8", errors="surrogateescape") as f:
			text = f.read()
	except (IOError, OSError):
		return []
	rez = []
	for s in text.split("\n\n"):
		s = s.strip("\n")
		m = re.search(r"^Package:\s*(\S+)", s, re.M)
		if m:
			rez.append((m.group(1), s))
	return rez


def _camp(strofa, cheie):
	m = re.search(r"^%s:[ \t]*(.*)$" % re.escape(cheie), strofa, re.M | re.I)
	return m.group(1).strip() if m else ""


def _depinde(strofa):
	"""The name from Depends (without versions and alternatives)"""
	rez = []
	for parte in _camp(strofa, "Depends").split(","):
		n = parte.split("|")[0].strip().split(" ")[0].split("(")[0].strip()
		if n:
			rez.append(n)
	return rez


def _optiuneOpkg(rad, nume, implicit):
	"""`option <name>` from /etc/opkg/*.conf (last found), otherwise `implicit`"""
	val = implicit
	d = _c(rad, "etc/opkg")
	try:
		fisiere = sorted(n for n in os.listdir(d) if n.endswith(".conf"))
	except OSError:
		return val
	for n in fisiere:
		for rand in _citeste(os.path.join(d, n)).splitlines():
			p = rand.split()
			if len(p) >= 3 and p[0] == "option" and p[1] == nume:
				val = p[2]
	return val


def _opkgOcupat(rad=None):
	"""Runs an opkg (its lock is held, after /proc/locks), without taking the lock; False when it cannot be known"""
	cale = _c(rad, _optiuneOpkg(rad, "lock_file", "/run/opkg.lock").lstrip("/"))
	try:
		st = os.stat(cale)
		cheie = "%02x:%02x:%d" % (os.major(st.st_dev), os.minor(st.st_dev), st.st_ino)
		with open(_c(rad, "proc/locks"), encoding="ascii", errors="replace") as f:
			text = f.read(1 << 16)
	except (OSError, AttributeError):
		return False
	for rand in text.splitlines():
		p = rand.split()
		for x in p:
			if x.count(":") == 2:
				a, b, ino = x.split(":")
				try:
					if "%02x:%02x:%d" % (int(a, 16), int(b, 16), int(ino)) == cheie:
						return True
				except ValueError:
					pass
	return False


def _lacatOpkg(rad):
	"""lockf on the opkg lock while databases are changing (an opkg started then waits or fails with "Could not lock", does not
	write over); None when an opkg is already running"""
	cale = _c(rad, _optiuneOpkg(rad, "lock_file", "/run/opkg.lock").lstrip("/"))
	try:
		os.makedirs(os.path.dirname(cale), exist_ok=True)
		fd = os.open(cale, os.O_RDWR | os.O_CREAT, 0o644)
	except OSError:
		return None
	try:
		import fcntl
		fcntl.lockf(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
	except ImportError:
		pass
	except (IOError, OSError):
		os.close(fd)
		return None
	return fd


def _liberIntern(rad):
	return liberMib(_c(rad, ""))


def _marimeMib(fisiere):
	total = 0
	for cale in fisiere:
		try:
			st = os.lstat(cale)
		except OSError:
			continue
		total += max(BLOC_MIN, (st.st_size + BLOC_MIN - 1) // BLOC_MIN * BLOC_MIN)
	return total // (1024 * 1024) + 1


def _randuriLista(cale):
	try:
		with open(cale, encoding="utf-8", errors="surrogateescape") as f:
			return [r for r in f.read().split("\n") if r.strip()]
	except (IOError, OSError):
		return []


def _scoateDinStare(cale, nume):
	strofe = _strofe(cale)
	ramase = [s for n, s in strofe if n not in nume]
	if len(ramase) != len(strofe):
		_scrieAtomicOctet(cale, "".join(s + "\n\n" for s in ramase))


def _mutaUnPachet(rad, sursa, db_sursa, nume, strofa, info_rad, stare_rad, inventar, redenumeste=False):
	"""Moves package `nume` from destination `sursa` (real folder: stick or root.folder-*) to root: files (by renaming
	on the same disk, otherwise copy), entry from opkg database (stanza, info/<name>.*, list with root paths).
	Returns "" or the reason why it remained (nothing changed)."""
	import shutil
	info_sursa = os.path.join(db_sursa, "info")
	randuri = _randuriLista(os.path.join(info_sursa, nume + ".list"))
	intrari = []
	for r in randuri:
		camp, sep, rest = r.partition("\t")
		rel = relDinLista(camp)
		if rel is None:
			rel = camp.strip().lstrip("/")
		if not rel or ".." in rel.split("/"):
			continue
		intrari.append((rel, sep + rest))
	# First the check: no root path occupied by anything other than our links or folders
	for rel, _x in intrari:
		src = os.path.join(sursa, *rel.split("/"))
		dst = _c(rad, rel)
		if _subLegaturaNoastra(rad, rel) or (os.path.islink(dst) and os.readlink(dst).startswith(_caleStabila() + "/")):
			# The path (or a parent) is our link to the stick: the location in internal memory is free
			continue
		if os.path.isdir(src) and not os.path.islink(src):
			if os.path.lexists(dst) and not os.path.isdir(dst):
				return "%s ocupat in memoria interna" % rel
			continue
		if not os.path.lexists(src):
			continue
		if not (os.path.islink(src) or os.path.isfile(src)):
			return "%s nu e fisier obisnuit" % rel
		if os.path.lexists(dst) and not (os.path.islink(dst) and inventar.get(rel) == os.readlink(dst)):
			if not (os.path.islink(dst) and os.readlink(dst).startswith(_caleStabila() + "/")):
				return "%s exista deja in memoria interna" % rel
	# Files, folders first (short before long); from stick copy (different disk), from root.folder-* rename
	acelasi = redenumeste
	for rel, _x in sorted(intrari, key=lambda x: x[0].count("/")):
		src = os.path.join(sursa, *rel.split("/"))
		dst = _c(rad, rel)
		# A parent that is our link to the stick becomes a real folder (other packages receive deeper links
		# at reconciliation)
		parti = rel.split("/")
		for i in range(1, len(parti)):
			p = _c(rad, "/".join(parti[:i]))
			if os.path.islink(p) and os.readlink(p).startswith(_caleStabila() + "/"):
				os.remove(p)
			if not os.path.lexists(p):
				os.mkdir(p, 0o755)
		if os.path.isdir(src) and not os.path.islink(src):
			if os.path.islink(dst):
				os.remove(dst)
			if not os.path.lexists(dst):
				os.mkdir(dst, os.stat(src).st_mode & 0o7777)
			continue
		if not os.path.lexists(src):
			continue
		if os.path.islink(dst):
			os.remove(dst)
		if acelasi:
			os.rename(src, dst)
		elif os.path.islink(src):
			os.symlink(os.readlink(src), dst)
		else:
			nou = dst + ".hds-muta"
			shutil.copy2(src, nou)
			os.replace(nou, dst)
	# Root opkg database: info/<name>.*, list with root paths, stanza (Conffiles with root paths)
	os.makedirs(info_rad, exist_ok=True)
	for n in os.listdir(info_sursa):
		if n.startswith(nume + ".") and n[len(nume) + 1:] and "." not in n[len(nume) + 1:] and n != nume + ".list":
			shutil.copy2(os.path.join(info_sursa, n), os.path.join(info_rad, n))
	_scrieAtomicOctet(os.path.join(info_rad, nume + ".list"), "".join("/%s%s\n" % (rel, rest) for rel, rest in intrari))
	conf = []
	for r in strofa.split("\n"):
		if r.startswith(" /"):
			camp, sep, rest = r[1:].partition(" ")
			rel = relDinLista(camp)
			if rel is not None:
				r = " /" + rel + sep + rest
		conf.append(r)
	strofe = [s for n, s in _strofe(stare_rad) if n != nume] + ["\n".join(conf)]
	_scrieAtomicOctet(stare_rad, "".join(s + "\n\n" for s in strofe))
	# From the old destination: stanza, info, remaining files (those copied from the stick)
	_scoateDinStare(os.path.join(db_sursa, "status"), (nume,))
	for n in os.listdir(info_sursa):
		if n.startswith(nume + ".") and "." not in n[len(nume) + 1:]:
			try:
				os.remove(os.path.join(info_sursa, n))
			except OSError:
				pass
	if not acelasi:
		for rel, _x in sorted(intrari, key=lambda x: -x[0].count("/")):
			src = os.path.join(sursa, *rel.split("/"))
			try:
				if os.path.islink(src) or os.path.isfile(src):
					os.remove(src)
				elif os.path.isdir(src):
					os.rmdir(src)
			except OSError:
				pass
	return ""


def _subLegaturaNoastra(rad, rel):
	"""A parent folder of `rel` in internal memory is our link to the stick"""
	parti = rel.split("/")
	for i in range(1, len(parti)):
		p = _c(rad, "/".join(parti[:i]))
		try:
			if os.path.islink(p) and os.readlink(p).startswith(_caleStabila() + "/"):
				return True
		except OSError:
			return False
	return False


def _stergeDinSursa(sursa, db, nume, fisiere=True):
	"""Package `nume` exits from destination `sursa`: stanza from status, info/<name>.* and (files) files from its list,
	only those under `sursa`"""
	info = os.path.join(db, "info")
	randuri = _randuriLista(os.path.join(info, nume + ".list")) if fisiere else []
	_scoateDinStare(os.path.join(db, "status"), (nume,))
	try:
		for n in os.listdir(info):
			if n.startswith(nume + ".") and "." not in n[len(nume) + 1:]:
				try:
					os.remove(os.path.join(info, n))
				except OSError:
					pass
	except OSError:
		pass
	rels = []
	for r in randuri:
		rel = relDinLista(r.split("	", 1)[0])
		if rel and ".." not in rel.split("/"):
			rels.append(rel)
	for rel in sorted(rels, key=lambda x: -x.count("/")):
		p = os.path.join(sursa, *rel.split("/"))
		try:
			if os.path.islink(p) or os.path.isfile(p):
				os.remove(p)
			elif os.path.isdir(p):
				os.rmdir(p)
		except OSError:
			pass


def _stergeDeoparte(sursa, rez):
	"""root.folder-* without any package: remains of a failed installation (files without a list, unpacked by opkg before it
	failed) are nobody's; the folder is ours (_folderAside), it leaves entirely, with the size in the log"""
	import shutil
	resturi = _marimeMib([os.path.join(d, f) for d, _ds, fs in os.walk(sursa) for f in fs]) - 1
	shutil.rmtree(sursa, ignore_errors=True)
	rez.setdefault("sterse", []).append("%s (%d MB)" % (os.path.basename(sursa), max(0, resturi)))


def _deMutat(strofe_sursa, inst_rad, imagine, in_afara=(), pe_stick=()):
	"""[(name, essential)]: packages to move (trebuieIntern, or with files outside /usr and /etc) and their dependencies found
	there too, in order of dependencies (them first). essential = without it a module, a language, a driver does not work (small reserve,
	like an installation); otherwise only part of the image manifest (large reserve, internal memory does not fill up)."""
	pe_loc = dict(strofe_sursa)
	alese, ordine = {}, []

	def adauga(n, esential, cale=()):
		if n not in pe_loc or n in cale:
			return
		if n in alese:
			alese[n] = alese[n] or esential
			return
		for d in _depinde(pe_loc[n]):
			if d not in inst_rad:
				adauga(d, esential, cale + (n,))
		alese[n] = esential
		ordine.append(n)
	for n, s in strofe_sursa:
		st = _camp(s, "Status").split()
		if "installed" in st and "not-installed" not in st and (trebuieIntern(n, imagine, pe_stick) or n in in_afara):
			adauga(n, trebuieIntern(n, pe_stick=pe_stick) or n in in_afara)
	return [(n, alese[n]) for n in ordine]


def mutaInterne(rad=None, imagine=(), liber=None):
	"""STK0612A: moves to internal memory packages from the stick (and from root.folder-*) that do not work from there, when they fit.
	On a thread, with its opkg lock. {"moved": [...], "remained": {name: reason}, "duplicated": [...]} or {"stopped": reason}.
	`liber` (tests): function that gives free MiB in internal memory."""
	rez = {"mutate": [], "ramase": {}, "dublate": []}
	# Additions removed from the image for space have an authorized external destination. They
	# are not packages that accidentally ended up on the stick in old versions.
	try:
		from Components.HdsCompletariAutomate import pachete
		pe_stick = pachete(rad or '/')
	except ImportError:
		pe_stick = ()
	surse = []
	punct = gasesteStick(rad) if idLegat(rad) else ""
	real = destinatieReala(rad, punct) if punct else ""
	if real:
		baza = _c(rad, real.strip("/"))
		surse.append((baza, os.path.join(baza, "var", "lib", "opkg")))
	d = _c(rad, DOSAR)
	try:
		for n in sorted(os.listdir(d)):
			if n.startswith("radacina.dosar-") and os.path.isdir(os.path.join(d, n)):
				surse.append((os.path.join(d, n), os.path.join(d, n, "var", "lib", "opkg")))
	except OSError:
		pass
	if not surse:
		return rez
	info_rad = _c(rad, _optiuneOpkg(rad, "info_dir", "/var/lib/opkg/info").lstrip("/"))
	stare_rad = _c(rad, _optiuneOpkg(rad, "status_file", "/var/lib/opkg/status").lstrip("/"))
	lacat = _lacatOpkg(rad)
	if lacat is None:
		return {"oprit": "opkg lucreaza acum"}
	try:
		for sursa, db in surse:
			strofe = _strofe(os.path.join(db, "status"))
			# The stick is a different disk (copy, with space calculated); root.folder-* is already in internal memory (rename)
			acelasi = not (real and sursa == surse[0][0])
			if not strofe:
				if acelasi:
					_stergeDeoparte(sursa, rez)
				continue
			inst_rad = dict((n, s) for n, s in _strofe(stare_rad) if "installed" in _camp(s, "Status").split())
			inventar = citesteInventar(rad)
			pe_loc = dict(strofe)
			in_afara = set(x for x, _c in fisiereInAfara(rad=rad)) if real and sursa == surse[0][0] else set()
			for n, esential in _deMutat(strofe, inst_rad, imagine, in_afara, pe_stick=pe_stick):
				if n in inst_rad:
					# It is also in the root (put a second time there): the copy from the source leaves entirely (stanza, info, its files),
					# the one in the root remains
					_stergeDinSursa(sursa, db, n)
					rez["dublate"].append(n)
					continue
				fisiere = []
				for r in _randuriLista(os.path.join(db, "info", n + ".list")):
					rel = relDinLista(r.split("\t", 1)[0])
					if rel:
						p = os.path.join(sursa, *rel.split("/"))
						if not os.path.isdir(p) or os.path.islink(p):
							fisiere.append(p)
				if not acelasi:
					trebuie = _marimeMib(fisiere) + (REZERVA_MINIMA_MIB if esential else REZERVA_INTERN_MIB)
					l = liber(rad) if liber else _liberIntern(rad)
					if l >= 0 and l < trebuie:
						rez["ramase"][n] = "trebuie %d MB, sunt %d MB liberi" % (trebuie, l)
						continue
				try:
					motiv = _mutaUnPachet(rad, sursa, db, n, pe_loc[n], info_rad, stare_rad, inventar, acelasi)
				except (IOError, OSError) as e:
					motiv = "%s" % e
				if motiv:
					rez["ramase"][n] = motiv
				else:
					rez["mutate"].append(n)
					inst_rad[n] = pe_loc[n]
			if acelasi and not _strofe(os.path.join(db, "status")):
				_stergeDeoparte(sursa, rez)
	finally:
		os.close(lacat)
	if rez["mutate"] or rez["dublate"] or rez.get("sterse"):
		try:
			reconciliaza(rad)
		except Exception as e:
			print("[HdsAplicatiiStick] legaturile dupa mutare: %r" % (e,))
		if (not rad or rad == "/") and os.access("/sbin/ldconfig", os.X_OK):
			_ruleaza(["/sbin/ldconfig"], 120)
		print("[HdsAplicatiiStick] mutate in memoria interna: %s; dublate scoase: %s; ramase: %s; dosare sterse: %s" % (
			", ".join(rez["mutate"]) or "-", ", ".join(rez["dublate"]) or "-", rez["ramase"] or "-",
			", ".join(rez.get("sterse") or []) or "-"))
	return rez


# Only dedicated caches, never the settings, recordings or plugin tree as a whole.
_IMAGINI = (
	("usr/share/enigma2/picon", "picon"),
	("etc/enigma2/picon", "hds-picon"),
	("etc/enigma2/hds_iptv/sigle", "hds-iptv-sigle"),
	("etc/enigma2/hds-dvbi-independent-picon", "hds-dvbi-independent-picon"),
	("etc/enigma2/poster", "poster"),
	("usr/share/enigma2/poster", "hds-poster"),
)
_EXT = "usr/lib/enigma2/python/Plugins/Extensions/"


def _inventarDosar(src):
	"""Detect writers, links and nested mounts before retiring a local copy."""
	import stat
	dev = os.stat(src).st_dev
	items = {}
	def visit(path):
		with os.scandir(path) as entries:
			for entry in entries:
				s = os.lstat(entry.path)
				if s.st_dev != dev or not (stat.S_ISDIR(s.st_mode) or stat.S_ISREG(s.st_mode)):
					raise OSError("unexpected mount, link or special file")
				items[os.path.relpath(entry.path, src)] = (s.st_ino, s.st_size, s.st_mtime_ns)
				if stat.S_ISDIR(s.st_mode):
					visit(entry.path)
	visit(src)
	return items


def _copie(src, dst):
	import shutil
	shutil.copyfile(src, dst)
	with open(dst, "rb+") as f:
		os.fsync(f.fileno())
	shutil.copystat(src, dst)
	return dst


def _necesar(rad, manual):
	if not manual:
		return automat() and _plin(rad)
	return 0 <= _liberIntern(rad) < 100


def _transfer(rad, punct, identity, rel, target, link=None, commit=None, owned=None, manual=False):
	"""Stage on the destination. Switch only after a complete copy on the same mount."""
	import shutil
	import tempfile
	src = _c(rad, rel)
	dst = _c(rad, punct.lstrip("/") + "/" + target)
	old = src + ".hds-local"
	if os.path.islink(src) or not os.path.isdir(src) or os.path.lexists(old) or os.path.lexists(dst):
		return False
	if os.stat(src).st_dev != os.stat(rad or "/").st_dev or os.path.realpath(src) != os.path.abspath(src):
		return False
	items = _inventarDosar(src)
	if owned is not None:
		for path in items:
			if (rel + "/" + path.replace(os.sep, "/") not in owned and
					"__pycache__" not in path.split(os.sep) and not os.path.isdir(os.path.join(src, path))):
				return False
	size = sum(v[1] for v in items.values())
	if not size or (commit and size < EXTENSIE_MIB * 1024 ** 2):
		return False
	mount = _c(rad, punct.lstrip("/"))
	def present():
		return (manual or automat()) and acelasiStick(identity, identitate(punct, rad))
	if not present() or liberMib(mount) < REZERVA_STICK_MIB + 1 + size // (1024 ** 2):
		return False
	parent = os.path.dirname(dst)
	if os.path.realpath(parent) != os.path.abspath(parent):
		return False
	if commit and (not leaga(punct, rad)[0] or gasesteStick(rad) != punct):
		return False
	os.makedirs(parent, exist_ok=True)
	if os.stat(parent).st_dev != identity[1][0]:
		return False
	with tempfile.TemporaryDirectory(prefix=".hds-transfer-", dir=parent) as tmp:
		stage = os.path.join(tmp, "data")
		shutil.copytree(src, stage, symlinks=True, copy_function=_copie)
		copied = _inventarDosar(stage)
		if items.keys() != copied.keys() or any(v[1] != copied[k][1] for k, v in items.items()
				if not os.path.isdir(os.path.join(src, k))):
			return False
		if not present() or os.path.lexists(dst) or not _necesar(rad, manual):
			return False
		os.rename(stage, dst)
		try:
			os.rename(src, old)
			try:
				os.symlink(link or dst, src, target_is_directory=True)
				if not os.path.samefile(src, dst) or _inventarDosar(old) != items or not present():
					raise OSError("source or mount changed")
				if commit:
					commit()
			except Exception:
				if os.path.islink(src):
					os.unlink(src)
				os.rename(old, src)
				raise
		except Exception:
			if present() and not os.path.lexists(old):
				os.rename(dst, stage)
			raise
	if present():
		shutil.rmtree(old)
	print("[HdsAplicatiiStick] %s -> %s (%d MiB)" % (rel, dst, size // 1024 ** 2))
	return True


def _inscrieExtensie(rad, point, name, stanza, rows, info, status, rel):
	"""Move the opkg record last, under its lock. Keep original metadata until then."""
	base = destinatieReala(rad, point)
	if not base or gasesteStick(rad) != point:
		raise OSError("storage disconnected")
	db = _dosarOpkg(rad)
	target = os.path.join(db, "info")
	dest_status = os.path.join(db, "status")
	os.makedirs(target, exist_ok=True)
	previous = ""
	if os.path.exists(dest_status):
		with open(dest_status, encoding="utf-8", errors="surrogateescape") as f:
			previous = f.read()
	if re.search(r"^Package:\s*%s\s*$" % re.escape(name), previous, re.M):
		raise OSError("package already present")
	inventory = citesteInventar(rad)
	packages = _c(rad, FISIER_PACHETE)
	before = _citeste(packages)
	files = [n for n in os.listdir(info) if n.startswith(name + ".") and "." not in n[len(name) + 1:]]
	if name + ".list" not in files or any(os.path.lexists(os.path.join(target, n)) for n in files):
		raise OSError("metadata already present")
	try:
		for n in files:
			dest = os.path.join(target, n)
			if n == name + ".list":
				_scrieAtomicOctet(dest, "".join(base + "/" + r.lstrip("/") + "\n" for r in rows))
			else:
				_copie(os.path.join(info, n), dest)
		_scrieAtomicOctet(dest_status, (previous.rstrip("\n") + "\n\n" if previous else "") + stanza + "\n\n")
		_scrieInventar(rad, {**inventory, rel: _tinta(rel)})
		_scrieDacaAltfel(packages, "".join(n + "\n" for n in sorted(instalate(rad))))
		if gasesteStick(rad) != point or name not in instalate(rad):
			raise OSError("storage disconnected")
		entries = _strofe(status)
		if (name, stanza) not in entries:
			raise OSError("package list changed")
		_scrieAtomicOctet(status, "".join(s + "\n\n" for n, s in entries if n != name))
	except Exception:
		_scrieInventar(rad, inventory)
		_scrieDacaAltfel(packages, before + "\n")
		if gasesteStick(rad) == point:
			_scrieAtomicOctet(dest_status, previous)
			for n in files:
				try:
					os.unlink(os.path.join(target, n))
				except OSError:
					pass
		raise
	for n in files:
		try:
			os.unlink(os.path.join(info, n))
		except OSError as e:
			print("[HdsAplicatiiStick] %s: %s" % (n, e))


def _extensiiMari(rad, point, identity, imagine, manual=False):
	"""Only optional packages wholly contained in one Extensions directory."""
	if (idLegat(rad) and gasesteStick(rad) != point) or _opkgOcupat(rad) or re.search(r"\s", point):
		return
	if imagine is None:
		try:
			from Components import HdsModSigur
			from Components.HdsPluginPolicy import PROTECTED
			packages, source = HdsModSigur._pacheteImagine(_c(rad, HdsModSigur.LISTA_LICENTE.lstrip("/")))
			if source != "lista":
				return
			imagine = set(packages).union(PROTECTED)
		except (ImportError, OSError):
			return
	if not imagine:
		return
	info = _c(rad, _optiuneOpkg(rad, "info_dir", "/var/lib/opkg/info").lstrip("/"))
	status = _c(rad, _optiuneOpkg(rad, "status_file", "/var/lib/opkg/status").lstrip("/"))
	fd = _lacatOpkg(rad)
	if fd is None:
		return
	moved = False
	try:
		for name, stanza in _strofe(status):
			if not re.fullmatch(r"enigma2-plugin-extensions-[\w+.-]+", name) or trebuieIntern(name, imagine):
				continue
			if "installed" not in _camp(stanza, "Status").split() or "\nConffiles:" in stanza:
				continue
			rows = _randuriLista(os.path.join(info, name + ".list"))
			paths = [r.split("\t")[0].strip("/") for r in rows]
			paths = [p for p in paths if not _EXT.startswith(p + "/")]
			if not paths or any(not p.startswith(_EXT) or ".." in p.split("/") for p in paths):
				continue
			rel = _EXT + paths[0][len(_EXT):].split("/")[0]
			if not re.fullmatch(r"[\w-]+", rel[len(_EXT):]) or any(p != rel and not p.startswith(rel + "/") for p in paths):
				continue
			if not _necesar(rad, manual) or not acelasiStick(identity, identitate(point, rad)):
				break
			src = _c(rad, rel)
			if os.path.islink(src) or not os.path.isdir(src):
				continue
			if _marimeMib(_c(rad, p) for p in paths) < EXTENSIE_MIB:
				continue
			if not idLegat(rad) and os.path.lexists(_c(rad, point.lstrip("/") + "/" + DOSAR_STICK)):
				break
			def register():
				_inscrieExtensie(rad, point, name, stanza, rows, info, status, rel)

			if _transfer(rad, point, identity, rel, DOSAR_STICK + "/" + rel,
					_c(rad, RADACINA + "/" + rel), register, set(paths), manual):
				moved = True
	except OSError as e:
		print("[HdsAplicatiiStick] opkg: %s" % e)
	finally:
		os.close(fd)
	return moved


_transfer_lock = threading.Lock()


def elibereaza(rad=None, imagine=None, manual=False):
	"""Serialize the one-shot action with automatic EPG and cache migration."""
	if not _transfer_lock.acquire(False):
		return ""
	try:
		return _elibereaza(rad, imagine, manual)
	finally:
		_transfer_lock.release()


def _elibereaza(rad, imagine, manual):
	if not _necesar(rad, manual):
		return ""
	options = []
	bound = gasesteStick(rad)
	for dev, point, fs, rw in _stocari(rad):
		if manual and not re.fullmatch(DISPOZITIV_USB, dev):
			continue
		if not rw or fs not in FS_BUNE + FS_FARA_LEGATURI or not point.startswith("/media/"):
			continue
		path = _c(rad, point.lstrip("/"))
		if os.path.islink(path) or not os.path.isdir(path):
			continue
		if (not rad or rad == "/") and os.stat(path).st_dev == os.stat("/").st_dev:
			continue
		free = liberMib(path)
		if free > REZERVA_STICK_MIB:
			options.append((point == bound, fs in FS_BUNE, free, point, dev))
	if not options:
		return ""
	_paired, linux, _free, point, dev = max(options)
	identity = identitate(point, rad)
	if identity[0] != dev or not identity[1]:
		return ""
	moved = False
	images = _IMAGINI
	if manual:
		images = [(rel, name) for rel, name in images if "poster" not in rel]
		images.append(("picon", "hds-root-picon"))
	for rel, target in images:
		try:
			if not _necesar(rad, manual):
				break
			# Preserve a pre-existing USB picon collection, including custom logos.
			if manual and os.path.lexists(_c(rad, point.lstrip("/") + "/" + target)):
				target = "hds-local-" + target
			if _transfer(rad, point, identity, rel, target, manual=manual):
				moved = True
		except OSError as e:
			print("[HdsAplicatiiStick] %s: %s" % (rel, e))
	if linux and _necesar(rad, manual):
		moved = _extensiiMari(rad, point, identity, imagine, manual) or moved
	if manual and not moved:
		return ""
	return point if acelasiStick(identity, identitate(point, rad)) else ""
