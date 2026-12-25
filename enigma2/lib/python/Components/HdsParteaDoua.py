# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# Common engine for additional languages on the stick.
# Base remains in NAND. Does not delete user files and does not
# move /usr. Feed, indexes and all packages are checked before opkg.
import json
import hashlib
import os
import random
import re
import subprocess
import sys
import time
import threading
import io
import tarfile
import copy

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
	return text


CONF = "etc/hdsatelit-partea-doua.conf"
DOSAR_NAND = "etc/hdsatelit-partea-doua"
FISIER_ID = "id"
FISIER_LEGATURI = "legaturi"
# STK0512A (05.12.2026): opkg takes as default destination the FIRST destination read from /etc/opkg/*.conf (in alphabetical
# order); "hdsatelit-partea-doua.conf" came before opkg.conf (`dest root /`), so while the second part was mounted any `opkg
# install` without -d put packages on the stick, without links. Current name comes after opkg.conf; the old one is removed
# when the destination is written or removed.
OPKG_CONF = "etc/opkg/zz-hdsatelit-partea-doua.conf"
OPKG_CONF_VECHI = "etc/opkg/hdsatelit-partea-doua.conf"
STARE = "tmp/hdsatelit-partea-doua.stare"
FISIER = "hdsatelit-partea-doua.img"
DEST = "partea2"
MONTARE_IMPLICIT = "media/hds-partea-doua"
# only these roots are linked (base: programs, libraries, data, Enigma2); /etc remains with the base in
# phase 1
RADACINI = ("usr/",)
REZERVA_MIB = 64
FS_STICK = ("vfat", "msdos", "exfat", "fuseblk", "ext2", "ext3", "ext4", "ntfs", "ntfs3")
# USB disks (and external SATA) appear as /dev/sdX; internal memory is mtd/ubi or mmcblk, so it never
# enters
DISPOZITIV_USB = r"^/dev/sd[a-z]+[0-9]*$"
# states (STARE, read by Enigma2 and web)
NEDESCRIS = "nedescris"      # model does not have the second part description: component does nothing
NELEGAT = "nelegat"          # no stick linked (as before)
LEGAT = "legat"              # linked stick is mounted and links are up to date
LIPSESTE = "lipseste"        # there is a linked stick, but I didn't find it at boot
STRICAT = "stricat"          # file on stick fails e2fsck or does not mount
REFUZURI = "refuzuri.json"
MESAJ_LIPSA = N_("Stickul cu partea a doua lipseste. Limbile de pe el nu sunt disponibile acum. Pune stickul si reporneste receptorul.")
MESAJ_LIMITA = N_("Acum sunt disponibile limbile. Navigatorul si recunoasterea textului nu sunt inca disponibile pentru acest model.")
MESAJ_STICK_NECESAR = N_("Lasă stickul în receptor. Rămâne necesar pentru limbile instalate pe el.")


def _t(text):
	try:
		return _(text)
	except NameError:
		return text


def radacinaNand(radacina=None):
	"""Only a known NAND root can receive the extension on the stick."""
	try:
		from Components.HdsRadacinaUsb import radacinaNand as verifica
	except ImportError:
		from HdsRadacinaUsb import radacinaNand as verifica
	return verifica(radacina or "/")


def _cale(radacina, rel):
	return os.path.join(radacina or "/", rel)


def radacinaImplicita():
	return os.environ.get("HDS_PARTEA_DOUA_RADACINA") or "/"


def citesteConf(radacina=None):
	"""Model description ({key: value}) or None when the model doesn't have it (component does nothing)"""
	try:
		with open(_cale(radacina, CONF), encoding="utf-8") as f:
			text = f.read()
	except (IOError, OSError):
		return None
	c = {}
	for rand in text.splitlines():
		rand = rand.strip()
		if not rand or rand.startswith("#") or "=" not in rand:
			continue
		k, v = rand.split("=", 1)
		c[k.strip()] = v.strip()
	for k, implicit in (("PRAG_MIB", "150"), ("MARIME_MIB", "1024"), ("ASTEAPTA_S", "10"), ("MONTARE", "/" + MONTARE_IMPLICIT)):
		c.setdefault(k, implicit)
	if not c.get("PACHET") or not c.get("SABLON"):
		return None
	return c


def _int(v, implicit=0):
	try:
		return int(v)
	except (TypeError, ValueError):
		return implicit


def montare(conf):
	return (conf or {}).get("MONTARE") or "/" + MONTARE_IMPLICIT


def _relMontare(conf):
	return montare(conf).lstrip("/")


# ---------------------------------------------------------------- internal memory and sticks

def liberMib(cale):
	try:
		s = os.statvfs(cale)
	except (OSError, AttributeError):
		return -1
	return s.f_bavail * s.f_frsize // (1024 * 1024)


def _decodeazaMount(text):
	return text.replace("\\040", " ").replace("\\011", "\t").replace("\\012", "\n").replace("\\134", "\\")


def montari(radacina=None):
	"""[(device, point, fs, options)] from /proc/mounts"""
	rez = []
	try:
		with open(_cale(radacina, "proc/mounts"), encoding="utf-8", errors="replace") as f:
			for rand in f:
				p = rand.split()
				if len(p) >= 4:
					rez.append((_decodeazaMount(p[0]), _decodeazaMount(p[1]), p[2], p[3]))
	except (IOError, OSError):
		pass
	return rez


# UUID of each candidate stick (device, point, file system), remembered while mounted (12.11.2026): screen (at
# 2 s) and web page (at 3 s) request the list constantly, and each request started a blkid on the main thread for
# each good stick (a new process every few seconds, up to 5 s wait when the stick responds slowly)
_identStickuri = {}


def candidati(radacina=None, conf=None, exclus=(), liber=None):
	"""Sticks on which the second part can be placed: mounted under /media or /run/media from USB disk type (/dev/sdX),
	writable, with a known file system, with free space >= MARIME_MIB + REZERVA_MIB, without the second part file already
	there (nothing is overwritten) and without points from `exclus` (e.g., the recordings folder). `liber` (tests) replaces
	statvfs. [{point, liber_mib, fs, device}] sorted by free space, the largest first."""
	conf = conf or citesteConf(radacina) or {}
	if not radacinaNand(radacina):
		return []
	nevoie = _int(conf.get("MARIME_MIB"), 1024) + REZERVA_MIB
	m = montare(conf)
	rez = []
	vazute = set()
	_identVechi, identNoi = dict(_identStickuri), {}
	for disp, punct, fs, opt in montari(radacina):
		if not punct.startswith(("/media/", "/run/media/")) or punct.rstrip("/") == m.rstrip("/") or punct in vazute:
			continue
		# HDS_PARTEA_DOUA_DISPOZITIV: only for container test, where "stick" is a loop file
		if not re.match(os.environ.get("HDS_PARTEA_DOUA_DISPOZITIV") or DISPOZITIV_USB, disp) or fs not in FS_STICK:
			continue
		if not os.environ.get("HDS_PARTEA_DOUA_DISPOZITIV") and not dispozitivUsb(disp, radacina):
			continue
		if "ro" in opt.split(","):
			continue
		if any(punct.rstrip("/") == e.rstrip("/") or punct.startswith(e.rstrip("/") + "/") or
				e.startswith(punct.rstrip("/") + "/") for e in exclus if e):
			continue
		cale = _cale(radacina, punct.lstrip("/"))
		if os.path.lexists(os.path.join(cale, FISIER)):
			continue
		l = liber(cale) if liber else liberMib(cale)
		if l < nevoie:
			continue
		vazute.add(punct)
		cheie = (radacina, disp, punct, fs)
		ident = _identVechi.get(cheie)
		if ident is None:
			cod, ident = _ruleaza(["blkid", "-s", "UUID", "-o", "value", disp], 5)
			if cod != 0 or not re.match(r"^[A-Za-z0-9-]{4,64}$", ident.strip()):
				continue
		identNoi[cheie] = ident
		rez.append({"punct": punct, "liber_mib": l, "fs": fs,
			"dispozitiv": disp, "ident": ident.strip()})
	# only good sticks seen now: one removed and another put in its place goes through a check without it, so blkid again
	_identStickuri.clear()
	_identStickuri.update(identNoi)
	rez.sort(key=lambda x: -x["liber_mib"])
	return rez


def dispozitivUsb(disp, radacina=None):
	if not re.match(DISPOZITIV_USB, disp):
		return False
	# 0.8.0 (MNT1): location on bus and on old sysfs (Vu+ Duo2), from /sys/block/<disk>/device
	cale = _blocuri().sysBlockDevicePath(os.path.basename(disp), None, None, _cale(radacina, "sys/class/block"), _cale(radacina, "sys/block"))
	return any(re.match(r"usb[0-9]+$", p) for p in cale.replace("\\", "/").split("/"))


def fisiereGasite(radacina=None, conf=None):
	"""Paths (with root) of hdsatelit-partea-doua.img files on mounted sticks, each file once. SCS0612A
	(06.12.2026, AS559, Vu+ Solo2): udev (/etc/udev/scripts/mount.sh, MOUNT_BASE=/run/media) mounts the stick at
	/run/media/<label>-sdX before Enigma2, and /media/hdd comes only from Enigma2; with only /media/ start (S05, before
	Enigma2) it never found the file and wrote "missing" at every boot. The same stick mounted in both places (after
	Enigma2 start) gives the same file: taken once (by device and inode), with the path seen first."""
	m = montare(conf)
	rez = []
	vazute = set()
	for disp, punct, fs, opt in montari(radacina):
		if not (punct.startswith("/media/") or punct.startswith("/run/media/")) or punct.rstrip("/") == m.rstrip("/"):
			continue
		if not dispozitivUsb(disp, radacina) and not os.environ.get("HDS_PARTEA_DOUA_DISPOZITIV"):
			continue
		c = os.path.join(_cale(radacina, punct.lstrip("/")), FISIER)
		if not os.path.isfile(c) or c in rez:
			continue
		try:
			st = os.stat(c)
			cheie = (st.st_dev, st.st_ino)
		except OSError:
			continue
		if cheie in vazute:
			continue
		vazute.add(cheie)
		rez.append(c)
	return rez


# ---------------------------------------------------------------- status in internal memory

def idLegat(radacina=None):
	try:
		with open(os.path.join(_cale(radacina, DOSAR_NAND), FISIER_ID), encoding="utf-8") as f:
			v = f.read().strip()
	except (IOError, OSError):
		return ""
	return v if re.match(r"^[A-Za-z0-9-]{8,64}$", v) else ""


def _scrieAtomic(cale, text):
	os.makedirs(os.path.dirname(cale), exist_ok=True)
	nou = cale + ".nou"
	with open(nou, "w", encoding="utf-8", newline="\n") as f:
		f.write(text)
		f.flush()
		os.fsync(f.fileno())
	os.replace(nou, cale)


def _scrieDacaAltfel(cale, text):
	"""Write only if changed (NAND memory: no writes at every boot)"""
	try:
		with open(cale, encoding="utf-8") as f:
			if f.read() == text:
				return False
	except (IOError, OSError):
		pass
	_scrieAtomic(cale, text)
	return True


def scrieStare(radacina, stare, **detalii):
	d = dict(detalii, stare=stare, ora=int(time.time()))
	try:
		_scrieAtomic(_cale(radacina, STARE), json.dumps(d, ensure_ascii=False, sort_keys=True) + "\n")
	except (IOError, OSError):
		pass
	return d


def citesteStare(radacina=None):
	try:
		with open(_cale(radacina, STARE), encoding="utf-8") as f:
			d = json.loads(f.read())
		return d if isinstance(d, dict) else {}
	except (IOError, OSError, ValueError):
		return {}


def esteMontat(radacina=None, conf=None):
	m = montare(conf).rstrip("/")
	return any(p.rstrip("/") == m for _d, p, _f, _o in montari(radacina))


def puneDestinatiaOpkg(radacina, conf, pornita):
	"""Opkg destination only while the file is mounted; otherwise remove it (opkg has nowhere to write in NAND)"""
	vechi = _cale(radacina, OPKG_CONF_VECHI)
	if os.path.lexists(vechi):
		os.remove(vechi)
	cale = _cale(radacina, OPKG_CONF)
	if pornita:
		return _scrieDacaAltfel(cale, "# HD Satelit: partea a doua a imaginii, pe stick (numai cat e montata)\n"
			"dest %s %s\n" % (DEST, montare(conf)))
	if os.path.lexists(cale):
		os.remove(cale)
		return True
	return False


# ---------------------------------------------------------------- links (like GNU stow)

def fisiereDestinatie(radacina, conf):
	"""Relative paths (without mount) of package files in destination, from its opkg lists, only under
	ROOTS; {path: package}"""
	rm = _relMontare(conf)
	dinfo = os.path.join(_cale(radacina, rm), "var", "lib", "opkg", "info")
	rez = {}
	try:
		nume = sorted(n for n in os.listdir(dinfo) if n.endswith(".list"))
	except OSError:
		return rez
	prefix = "/" + rm.rstrip("/") + "/"
	for n in nume:
		try:
			with open(os.path.join(dinfo, n), encoding="utf-8", errors="replace") as f:
				randuri = f.read().splitlines()
		except (IOError, OSError):
			continue
		for r in randuri:
			r = r.split("\t", 1)[0].strip()
			if r.startswith(prefix):
				r = r[len(prefix):]
			else:
				r = r.lstrip("/")
			if not r or ".." in r.split("/") or not r.startswith(RADACINI):
				continue
			# only files (and links) in destination; folders come by themselves
			p = os.path.join(_cale(radacina, rm), r)
			if os.path.isdir(p) and not os.path.islink(p):
				continue
			rez.setdefault(r, n[:-5])
	return rez


def _tinta(conf, rel):
	return montare(conf).rstrip("/") + "/" + rel


def _inMontare(cale, conf):
	"""True when `cale` leads (via links) to the mount point of the second part"""
	try:
		r = os.path.realpath(cale)
	except OSError:
		return False
	m = montare(conf).rstrip("/")
	return r == m or r.startswith(m + "/") or ("/" + _relMontare(conf).rstrip("/") + "/") in (r + "/")


def _esteANoastra(cale, tinta):
	try:
		return os.path.islink(cale) and os.readlink(cale) == tinta
	except OSError:
		return False


def legaturiDorite(radacina, conf, inventar=None):
	"""({relative path: target}, [conflicts]): for each file in destination, the highest folder (under
	ROOTS, never a root itself) that does not exist in internal memory or is already our link; if all parents
	exist as real folders, the file itself. A path occupied by base (file, folder put by someone else or
	foreign link) is a conflict."""
	inventar = inventar or {}
	dorite = {}
	conflicte = []
	for rel in sorted(fisiereDestinatie(radacina, conf)):
		parti = rel.split("/")
		gasit = None
		for i in range(2, len(parti) + 1):
			p = "/".join(parti[:i])
			if p in dorite:
				gasit = p
				break
			full = _cale(radacina, p)
			t = _tinta(conf, p)
			if not os.path.lexists(full) or _esteANoastra(full, t) or (p in inventar and _esteANoastra(full, inventar[p])):
				gasit = p
				break
			# a base folder (and a base link to a folder in internal memory): descend into it
			if i < len(parti) and os.path.isdir(full) and not _inMontare(full, conf):
				continue
			conflicte.append(p)
			break
		if gasit:
			dorite[gasit] = _tinta(conf, gasit)
	return dorite, sorted(set(conflicte))


def citesteInventar(radacina=None):
	rez = {}
	try:
		with open(os.path.join(_cale(radacina, DOSAR_NAND), FISIER_LEGATURI), encoding="utf-8") as f:
			for rand in f:
				p = rand.rstrip("\n").split("\t")
				if len(p) == 2 and p[0] and p[1]:
					rez[p[0]] = p[1]
	except (IOError, OSError):
		pass
	return rez


def _scrieInventar(radacina, inv):
	text = "".join("%s\t%s\n" % (k, inv[k]) for k in sorted(inv))
	_scrieDacaAltfel(os.path.join(_cale(radacina, DOSAR_NAND), FISIER_LEGATURI), text)


def reconciliaza(radacina=None, conf=None, numai_scoate=False):
	"""Brings links from internal memory to destination opkg lists (stick must be mounted; numai_scoate: removes
	them all, on unlinking). Removes only links from inventory that are still links to our target. Returns
	{"puse": [...], "scoase": [...], "conflicte": [...]}"""
	radacina = radacina or radacinaImplicita()
	conf = conf or citesteConf(radacina)
	inv = citesteInventar(radacina)
	if numai_scoate:
		dorite, conflicte = {}, []
	else:
		dorite, conflicte = legaturiDorite(radacina, conf, inv)
		if conflicte:
			return {"puse": [], "scoase": [], "conflicte": conflicte}
	scoase = []
	puse = []
	# first removal (a folder link can be replaced by deeper links, or vice versa)
	for rel in sorted(inv, key=lambda x: -x.count("/")):
		if dorite.get(rel) == inv[rel]:
			continue
		full = _cale(radacina, rel)
		if _esteANoastra(full, inv[rel]):
			os.remove(full)
			scoase.append(rel)
		del inv[rel]
	for rel in sorted(dorite, key=lambda x: x.count("/")):
		full = _cale(radacina, rel)
		if _esteANoastra(full, dorite[rel]):
			inv[rel] = dorite[rel]
			continue
		if os.path.lexists(full):
			conflicte.append(rel)
			continue
		parinte = os.path.dirname(full)
		if not os.path.isdir(parinte) or _inMontare(parinte, conf):
			conflicte.append(rel)
			continue
		os.symlink(dorite[rel], full)
		inv[rel] = dorite[rel]
		puse.append(rel)
	_scrieInventar(radacina, inv)
	return {"puse": puse, "scoase": scoase, "conflicte": sorted(set(conflicte))}


# ---------------------------------------------------------------- system commands

def _ruleaza(argv, timp=600):
	"""(code, output); code 127 when program is missing"""
	try:
		r = subprocess.run(argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=timp)
		return r.returncode, r.stdout.decode("utf-8", "replace")
	except FileNotFoundError:
		return 127, "%s lipseste" % argv[0]
	except subprocess.TimeoutExpired:
		return 124, "%s: timpul a expirat" % argv[0]


def ocupaOperatia(radacina=None):
	"""Lock on the entire operation, including between CLI and Enigma2 processes."""
	cale = _cale(radacina, "var/run/hds-partea-doua.lock")
	f = None
	try:
		os.makedirs(os.path.dirname(cale), exist_ok=True)
		f = open(cale, "a+b")
		try:
			import fcntl
			fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
		except ImportError:
			import msvcrt
			if os.fstat(f.fileno()).st_size == 0:
				f.write(b"0")
				f.flush()
			f.seek(0)
			msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
		return f
	except OSError:
		if f is not None:
			f.close()
		return None


def elibereazaOperatia(lacat):
	if lacat is None:
		return
	try:
		try:
			import fcntl
			fcntl.flock(lacat.fileno(), fcntl.LOCK_UN)
		except ImportError:
			import msvcrt
			lacat.seek(0)
			msvcrt.locking(lacat.fileno(), msvcrt.LK_UNLCK, 1)
	finally:
		lacat.close()


def _citesteId(radacina, conf):
	try:
		with open(os.path.join(_cale(radacina, _relMontare(conf)), "hds", "model"), encoding="utf-8") as f:
			if not conf.get("MODEL") or f.read().strip() != conf["MODEL"]:
				return ""
		with open(os.path.join(_cale(radacina, _relMontare(conf)), "hds", "id"), encoding="utf-8") as f:
			return f.read().strip()
	except (IOError, OSError):
		return ""


def verificaFisier(cale):
	"""e2fsck -p on unmounted file: 0/1/2 = good (2: repaired; on a loop file it does not require reboot), otherwise broken"""
	cod, iesire = _ruleaza(["e2fsck", "-p", cale], 300)
	return cod in (0, 1, 2), cod, iesire


def monteaza(cale, radacina=None, conf=None):
	m = _cale(radacina, _relMontare(conf))
	os.makedirs(m, exist_ok=True)
	cod, iesire = _ruleaza(["mount", "-t", "ext4", "-o", "loop,noatime", cale, m], 120)
	return cod == 0, iesire


def demonteaza(radacina=None, conf=None):
	if not esteMontat(radacina, conf):
		return True
	cod, _i = _ruleaza(["umount", _cale(radacina, _relMontare(conf))], 120)
	return cod == 0


# ---------------------------------------------------------------- startup, preparation, installation

def porneste(radacina=None, asteapta=None, dormi=time.sleep):
	"""At boot, before Enigma2: mount the linked stick and reconcile links. Do not discard."""
	radacina = radacina or radacinaImplicita()
	conf = citesteConf(radacina)
	if conf is None or not radacinaNand(radacina):
		puneDestinatiaOpkg(radacina, conf, False)
		return scrieStare(radacina, NEDESCRIS)
	ident = idLegat(radacina)
	if not ident:
		puneDestinatiaOpkg(radacina, conf, False)
		return scrieStare(radacina, NELEGAT, liber_intern_mib=liberMib(radacina))
	if esteMontat(radacina, conf) and _citesteId(radacina, conf) == ident:
		puneDestinatiaOpkg(radacina, conf, True)
		r = reconciliaza(radacina, conf)
		return scrieStare(radacina, LEGAT, conflicte=r["conflicte"])
	pana = time.time() + (_int(conf.get("ASTEAPTA_S"), 10) if asteapta is None else asteapta)
	vazute = set()
	ultima = ""
	while True:
		for c in fisiereGasite(radacina, conf):
			if c in vazute:
				continue
			vazute.add(c)
			bun, cod, iesire = verificaFisier(c)
			if not bun:
				ultima = "e2fsck %d: %s" % (cod, iesire.strip()[-200:])
				continue
			ok, iesire = monteaza(c, radacina, conf)
			if not ok:
				ultima = "mount: %s" % iesire.strip()[-200:]
				continue
			if _citesteId(radacina, conf) != ident:
				demonteaza(radacina, conf)
				continue
			puneDestinatiaOpkg(radacina, conf, True)
			r = reconciliaza(radacina, conf)
			return scrieStare(radacina, LEGAT, fisier=c, conflicte=r["conflicte"])
		if time.time() >= pana:
			break
		dormi(1)
	puneDestinatiaOpkg(radacina, conf, False)
	if ultima:
		return scrieStare(radacina, STRICAT, eroare=ultima)
	return scrieStare(radacina, LIPSESTE)


def _idNou():
	try:
		with open("/proc/sys/kernel/random/uuid") as f:
			return f.read().strip()
	except (IOError, OSError):
		return "%08x-%04x-%04x" % (random.getrandbits(32), random.getrandbits(16), random.getrandbits(16))


def pregateste(punct, radacina=None, progres=None, ident=None):
	radacina = radacina or radacinaImplicita()
	lacat = ocupaOperatia(radacina)
	if lacat is None:
		return False, _t("Alta operatie este in lucru sau interfata trebuie repornita.")
	try:
		return _pregateste(punct, radacina, progres, ident)
	finally:
		elibereazaOperatia(lacat)


def _pregateste(punct, radacina=None, progres=None, ident=None):
	"""Creates the ext4 file on the stick mounted at `punct` (from template, without deleting anything), verifies it, mounts it, and
	links it to the receiver. (ok, message)"""
	radacina = radacina or radacinaImplicita()
	conf = citesteConf(radacina)
	if conf is None:
		return False, _t("modelul nu are descrierea partii a doua")
	if not radacinaNand(radacina):
		return False, _t("Imaginea ruleaza deja de pe disc. Partea a doua nu este necesara.")
	progres = progres or (lambda t: None)
	if idLegat(radacina):
		return False, _t("Un stick este deja legat. Pune acel stick si reporneste receptorul.")
	if not any(c["punct"] == punct and (ident is None or c.get("ident") == ident)
			for c in candidati(radacina, conf, exclus=exclusInregistrari())):
		return False, _t("Stickul ales nu mai este disponibil sau nu are loc.")
	p = _cale(radacina, punct.lstrip("/"))
	final = os.path.join(p, FISIER)
	if os.path.lexists(final):
		return False, _t("pe stick exista deja %s; nu il suprascriu") % FISIER
	nevoie = _int(conf.get("MARIME_MIB"), 1024) + REZERVA_MIB
	if liberMib(p) < nevoie:
		return False, _t("pe stick nu sunt %d MiB liberi") % nevoie
	# Exclusive opening cannot truncate an existing file on FAT/exFAT.
	creat = False
	progres(_t("scriu fisierul pe stick"))
	try:
		with open(final, "xb") as f:
			creat = True
			r = subprocess.run(["unxz", "-c", _cale(radacina, conf["SABLON"].lstrip("/"))], stdout=f,
				stderr=subprocess.PIPE, timeout=1800)
			f.flush()
			os.fsync(f.fileno())
		if r.returncode:
			raise OSError("unxz: %s" % r.stderr.decode("utf-8", "replace")[-200:])
		progres(_t("verific fisierul"))
		bun, cod, iesire = verificaFisier(final)
		if not bun:
			raise OSError("e2fsck %d: %s" % (cod, iesire[-200:]))
	except (OSError, subprocess.SubprocessError) as e:
		try:
			if creat:
				os.remove(final)
		except OSError:
			pass
		return False, _t("fisierul nu s-a putut face: %s") % e
	progres(_t("leg stickul"))
	ok, iesire = monteaza(final, radacina, conf)
	if not ok:
		return False, _t("fisierul nu se monteaza: %s") % iesire.strip()[-200:]
	ident = _idNou()
	m = _cale(radacina, _relMontare(conf))
	_scrieAtomic(os.path.join(m, "hds", "id"), ident + "\n")
	_scrieAtomic(os.path.join(m, "hds", "model"), "%s\n" % (conf.get("MODEL") or ""))
	_scrieAtomic(os.path.join(_cale(radacina, DOSAR_NAND), FISIER_ID), ident + "\n")
	puneDestinatiaOpkg(radacina, conf, True)
	scrieStare(radacina, LEGAT, fisier=final)
	return True, _t("stickul e pregatit")


def instaleaza(fisiere, radacina=None, intrari=None, configurare=None):
	"""Installs given packages (already verified .ipk files) in the destination on the stick, then reconciles. Only
	with stick linked and mounted. (good, opkg output, linking result)"""
	radacina = radacina or radacinaImplicita()
	if not intrari or not configurare or len(fisiere) != len(intrari):
		return False, _t("Pachetele locale trebuie verificate din starea semnata."), None
	for cale, intrare in zip(fisiere, intrari):
		if not verificaPachet(cale, intrare):
			return False, _t("Un pachet nu este cel semnat. Nu se instaleaza."), None
	conf = citesteConf(radacina)
	if conf is None or not idLegat(radacina) or not esteMontat(radacina, conf) or \
			_citesteId(radacina, conf) != idLegat(radacina):
		return False, _t("stickul partii a doua nu e montat"), None
	argv = ["opkg", "-f", configurare, "--noaction", "install", "-d", DEST] + list(fisiere)
	cod, iesire = _ruleaza(argv, 600)
	if cod:
		return False, iesire, None
	# Private configuration has no sources. Opkg receives only verified files.
	argv.remove("--noaction")
	cod, iesire = _ruleaza(argv, 3600)
	A = _actualizari()
	A.P.pe_disc(radacina)        # COR2412A: this opkg writes only the list on the stick, never the one of the receiver
	status = os.path.join(_cale(radacina, _relMontare(conf)), "var/lib/opkg/status")
	inst = {s.get("package"): s.get("version") for s in A.P.citeste_strofe(status)
		if "installed" in s.get("status", "").split()}
	ramase = [x["nume"] for x in intrari if inst.get(x["nume"]) != x["versiune"]]
	if ramase:
		iesire += "\nPachete neinstalate complet: " + ", ".join(ramase)
	r = reconciliaza(radacina, conf)
	return cod == 0 and not ramase, iesire, r


def stare(radacina=None):
	"""What Enigma2 and web page know: boot status, model description, free memory, good sticks"""
	radacina = radacina or radacinaImplicita()
	conf = citesteConf(radacina)
	d = citesteStare(radacina)
	d["descris"] = conf is not None
	d["nand"] = radacinaNand(radacina)
	d["descris"] = d["descris"] and d["nand"]
	d["legat"] = bool(idLegat(radacina))
	d["montat"] = bool(conf) and esteMontat(radacina, conf)
	d["liber_intern_mib"] = liberMib(radacina)
	if conf:
		d["prag_mib"] = _int(conf.get("PRAG_MIB"), 150)
		d["marime_mib"] = _int(conf.get("MARIME_MIB"), 1024)
		d["candidati"] = [] if d["legat"] else candidati(radacina, conf, exclus=exclusInregistrari())
	return d


def candidatUnic(d):
	"""Direct command names only the single eligible medium, before linking."""
	c = d.get("candidati") or []
	if d.get("descris") and not d.get("legat") and not d.get("montat") and len(c) == 1:
		return dict(c[0])
	return None


def alegereDisponibila(d, punct, ident=None):
	return bool(d.get("descris") and not d.get("legat") and not d.get("montat") and
		any(c["punct"] == punct and (ident is None or c.get("ident") == ident)
			for c in d.get("candidati", [])))


def trebuieIntrebat(d, refuzat_la=0, acum=None, zile=30):
	"""Startup window: the model is described, free internal memory is below threshold, no stick connected, a good stick is inserted
	and the user hasn't said "Not now" in the last `zile` days"""
	acum = time.time() if acum is None else acum
	if not d.get("descris") or not d.get("nand") or d.get("legat") or not d.get("candidati"):
		return False
	if d.get("liber_intern_mib", -1) < 0 or d["liber_intern_mib"] >= d.get("prag_mib", 150):
		return False
	return not refuzat_la or acum - refuzat_la >= zile * 86400


def exclusInregistrari():
	try:
		from Components.config import config
		return (config.usage.default_path.value.rstrip("/"),)
	except (ImportError, AttributeError, KeyError):
		return ()


def refuzuri(radacina=None):
	try:
		with open(os.path.join(_cale(radacina, DOSAR_NAND), REFUZURI), encoding="utf-8") as f:
			d = json.load(f)
		return d if isinstance(d, dict) else {}
	except (OSError, ValueError):
		return {}


def refuza(candidati_alesi, radacina=None, acum=None):
	d = refuzuri(radacina)
	acum = int(time.time() if acum is None else acum)
	d = {k: v for k, v in d.items() if isinstance(v, int) and acum - v < 30 * 86400}
	for c in candidati_alesi:
		if c.get("ident"):
			d[c["ident"]] = acum
	_scrieAtomic(os.path.join(_cale(radacina, DOSAR_NAND), REFUZURI), json.dumps(d))


def oferta(radacina=None, acum=None):
	d = dict(stare(radacina))
	r = refuzuri(radacina)
	d["candidati"] = [c for c in d.get("candidati", [])
		if trebuieIntrebat(dict(d, candidati=[c]), r.get(c.get("ident"), 0), acum)]
	return d


def _actualizari():
	try:
		from Components import HdsActualizari as A
	except ImportError:
		import HdsActualizari as A
	return A


def _permisPeStick(nume):
	"""On the stick, only the second part metapackage and catalogs are audited (no scripts, faraScripturi)."""
	return nume == "hdsatelit-partea-doua-continut" or nume.startswith("enigma2-hdsatelit-po-")


def feedSemnat(A, adresa, server, surse, pc, credentiale=None, deschide=None):
	"""{name: strofa} from the receiver architecture Packages indices, each verified against the size and sum in
	the signed stare.json ("indices"); for the same name, the newest version, then the architecture with higher
	priority. ValueError when an index is not the signed one (or cannot be read)."""
	feed = {}
	for arh in sorted(set(s[2] for s in surse)):
		if arh not in pc.arhitecturi:
			continue
		x = (server.get("indexuri") or {}).get(arh) or {}
		corp, e = A._cere(adresa + "/" + arh + "/Packages", credentiale,
			deschide=deschide, maxim=32 * 1024 * 1024, accept="text/plain")
		# 0.7.5 (REL, TODO 13.11 03:05): an empty index (0 bytes, architecture without packages) is valid if stare.json signs it as such.
		if e or corp is None or len(corp) != x.get("marime") or hashlib.sha256(corp).hexdigest() != x.get("sha256"):
			raise ValueError(_t("Indexul pachetelor nu este cel semnat: ") + arh)
		for s in A.P.strofe_din_text(corp.decode("utf-8")):
			n = s.get("package", "")
			if not A.P.nume_valid(n) or s.get("architecture") != arh:
				continue
			vechi = feed.get(n)
			if vechi is None or A.P.compara_versiuni(s.get("version", ""), vechi["version"]) > 0 or \
					(s.get("version") == vechi["version"] and pc.arhitecturi[arh] > pc.arhitecturi[vechi["architecture"]]):
				feed[n] = s
	return feed


def planContinut(feed, instalate, cerute, A=None, permise=None):
	"""Closing dependencies from signed indices. Missing items stop installation. allowed(name): which packages are permitted
	in the plan; by default only those audited for the stick (_permisPeStick). Additions from internal
	memory (Components/HdsLimbaRestaurare.py) receive any signed package, like updates."""
	A = A or _actualizari()
	permise = permise or _permisPeStick
	plan = {}
	def satisface(n, op, v, versiuni):
		return n in versiuni and (not op or A._satisface(versiuni[n], op, v))
	def adauga(n, op="", v="", obligatoriu=False):
		s = feed.get(n)
		if not obligatoriu and satisface(n, op, v, instalate):
			return
		if n in plan:
			if not satisface(n, op, v, {n: plan[n]["version"]}):
				raise ValueError(_t("Dependinte incompatibile: ") + n)
			return
		if s is None or (op and not A._satisface(s.get("version", ""), op, v)):
			eroare = ValueError(_t("Pachetul lipseste din feedul semnat: ") + n)
			eroare.lipseste = n
			raise eroare
		if n in instalate and A.P.compara_versiuni(instalate[n], s["version"]) >= 0:
			return
		# Only metapackages and catalogs are audited on the stick.
		if not permise(n):
			raise ValueError(_t("Pachetul nu este inca auditat pentru stick: ") + n)
		plan[n] = s
		for grup in A._dependinte(s.get("depends")) + A._dependinte(s.get("pre-depends")):
			ales = next((x for x in grup if satisface(*x, instalate)), None)
			if ales:
				continue
			ales = next((x for x in grup if x[0] in feed and
				(not x[1] or A._satisface(feed[x[0]]["version"], x[1], x[2]))), None)
			if not ales:
				# CAN2112B: the message named only the package that asks; what the feed lacks is the other one
				lipseste = " | ".join(x[0] + (" (%s %s)" % (x[1], x[2]) if x[1] else "") for x in grup)
				eroare = ValueError(_t("Dependinta lipseste: ") + "%s > %s" % (n, lipseste))
				eroare.lipseste = lipseste
				raise eroare
			adauga(*ales)
	for n in cerute:
		adauga(n, obligatoriu=True)
	return [{"nume": n, "la": s["version"], "arhitectura": s["architecture"]}
		for n, s in sorted(plan.items())]


def verificaPachet(cale, intrare):
	A = _actualizari()
	try:
		return A._sha256_fisier(cale) == (intrare["sha256"], intrare["marime"])
	except (OSError, KeyError):
		return False


def faraScripturi(cale):
	"""Read IPK control without extraction. Any script requires separate audit."""
	with open(cale, "rb") as f:
		if f.read(8) != b"!<arch>\n":
			raise ValueError(_t("Format IPK necunoscut"))
		while True:
			h = f.read(60)
			if not h:
				break
			if len(h) != 60 or h[-2:] != b"`\n":
				raise ValueError(_t("Arhiva IPK stricata"))
			n = int(h[48:58].strip())
			nume = h[:16].strip().rstrip(b"/")
			if nume.startswith(b"control.tar"):
				if n > 4 * 1024 * 1024:
					raise ValueError(_t("Control IPK prea mare"))
				with tarfile.open(fileobj=io.BytesIO(f.read(n)), mode="r:*") as t:
					for x in t:
						if x.name.lstrip("./") not in ("", "control", "conffiles", "md5sums"):
							raise ValueError(_t("IPK cu script sau control neauditat: ") + x.name)
				return
			f.seek(n + n % 2, 1)
	raise ValueError(_t("Controlul IPK lipseste"))


def _localDeschide(dosar, adresa_baza):
	"""Same signature verification for the folder copied from PC."""
	def deschide(cerere, timeout=None):
		adresa = cerere.full_url
		prefix = adresa_baza.rstrip("/") + "/"
		if not adresa.startswith(prefix):
			raise OSError(_t("Adresa din afara dosarului offline"))
		rel = adresa[len(prefix):]
		if any(not re.match(r"^[A-Za-z0-9+._~-]+$", p) or p in (".", "..") for p in rel.split("/")):
			raise OSError(_t("Cale offline nepermisa"))
		return open(os.path.join(dosar, *rel.split("/")), "rb")
	return deschide


def actualizeazaContinut(radacina=None, progres=None, offline=None, lacat=None, cerute=(), deschide=None):
	"""open: reader of a non-network source already verified by the caller (the additions zip from the stick,
	Components/HdsLimbaRestaurare.SursaStick); signature, indices, and sums are verified just like online."""
	radacina = radacina or radacinaImplicita()
	propriu = lacat is None
	lacat = lacat if lacat is not None else ocupaOperatia(radacina)
	if lacat is None:
		return False, _t("Alta operatie este in lucru sau interfata trebuie repornita.")
	try:
		return _actualizeazaContinut(radacina, progres, offline, cerute, deschide)
	finally:
		if propriu:
			elibereazaOperatia(lacat)


def _actualizeazaContinut(radacina=None, progres=None, offline=None, cerute=(), deschide=None):
	"""Signature, indices, plan, SHA256, opkg test, installation without sources, links."""
	radacina = radacina or radacinaImplicita()
	progres = progres or (lambda text: None)
	conf = citesteConf(radacina)
	if not conf or not radacinaNand(radacina) or not esteMontat(radacina, conf) or \
			_citesteId(radacina, conf) != idLegat(radacina) or not idLegat(radacina):
		return False, _t("Stickul partii a doua nu este montat. Pune-l si reporneste receptorul.")
	A = _actualizari()
	pc = A.P.citeste_configurarea(radacina)
	canal, surse, baza = A.canalul(radacina, pc)
	# 0.7.9 (UNF9): the feed in addresses can also be a unique feed (different base than the written one); stare.json decides below
	scrisa = A.baza_receptorului(radacina)
	if canal not in ("public", "proba") or not surse or not A.baza_feed_potrivita(baza, scrisa):
		return False, _t("Sursa partii a doua lipseste sau cere o alta imagine.")
	adresa = A.adresa_stare(canal, baza).rsplit("/", 1)[0]
	deschide = deschide or (_localDeschide(offline, adresa) if offline else None)
	credentiale = A.citeste_netrc(radacina) if canal == "proba" and not deschide else None
	dosar = os.path.join(_cale(radacina, _relMontare(conf)), "hds", "descarcare")
	try:
		progres(_t("Verific semnatura feedului..."))
		server, eroare = A.descarca_stare(adresa + "/stare.json", credentiale, deschide=deschide)
		if eroare:
			raise ValueError(_t("Feedul nu poate fi verificat: ") + server.get("eroare", eroare))
		# VAN1 (0.8.0): imagine_noua only when it is also for this receiver (model left out by a version puts its
		# second part from the feed as before); architectures from arch.conf
		if A.motiv_baza(server, baza, scrisa) or A.imagine_noua_pentru(server, pc.arhitecturi) or \
				server.get("canal", canal) != canal:
			raise ValueError(_t("Continutul cere o alta imagine sau alt canal."))
		feed = feedSemnat(A, adresa, server, surse, pc, credentiale, deschide)
		inst = A.instalate(radacina, pc)
		usb = A.P.citeste_strofe(os.path.join(_cale(radacina, _relMontare(conf)), "var/lib/opkg/status"))
		pe_stick = {s["package"]: s.get("version", "") for s in usb if "installed" in s.get("status", "").split()}
		inst.update(pe_stick)
		plan = planContinut(feed, inst,
			[conf["PACHET"]] + sorted(pe_stick) + list(cerute), A)
		if not plan:
			r = reconciliaza(radacina, conf)
			return not r["conflicte"], _t("Continutul este la zi.") if not r["conflicte"] else _t("Conflict cu fisierele bazei.")
		intrari, e = A.pachete_semnate({"stare": server}, {"server": server, "pachete": plan})
		if e or A.pachete_straine(intrari, pc.arhitecturi):
			raise ValueError(e or _t("Pachete pentru alt model"))
		progres(_t("Descarc si verific pachetele pe stick..."))
		cai, e = A.descarca_pachete(intrari, adresa, credentiale, dosar, deschide)
		if e:
			raise ValueError(_t("Pachet neverificat sau descarcare oprita: ") + e[1])
		for cale in cai:
			faraScripturi(cale)
		info = os.path.join(_cale(radacina, _relMontare(conf)), "var/lib/opkg/info")
		if os.path.isdir(info) and any(n.endswith((".preinst", ".postinst", ".prerm", ".postrm"))
				for n in os.listdir(info)):
			raise ValueError(_t("Stickul contine scripturi de pachet care nu sunt auditate."))
		configurare = os.path.join(dosar, "opkg.conf")
		# Database state is only a copy, without scripts and without paths to NAND.
		baza_virtuala = os.path.join(dosar, "baza")
		copie = []
		for s in A.P.citeste_strofe(A._cale(radacina, pc.status_file)):
			if s.get("status", "").split()[-1:] == ["installed"]:
				copie.append("\n".join(k + ": " + v.replace("\n", "\n ") for k, v in s.items()))
		_scrieAtomic(os.path.join(baza_virtuala, "var/lib/opkg/status"), "\n\n".join(copie) + "\n\n")
		text = "dest baza %s\ndest %s %s\n" % (baza_virtuala, DEST, montare(conf))
		text += "".join("arch %s %d\n" % x for x in sorted(pc.arhitecturi.items()))
		text += "option lists_dir %s\n" % os.path.join(dosar, "liste-goale")
		_scrieAtomic(configurare, text)
		progres(_t("Instalez pachetele verificate..."))
		ok, iesire, r = instaleaza(cai, radacina, intrari, configurare)
		if not ok:
			raise ValueError(A.curata(iesire)[-300:])
		if r and r["conflicte"]:
			raise ValueError(_t("Continutul este pe stick, dar exista un conflict cu baza: ") + ", ".join(r["conflicte"][:3]))
		scrieStare(radacina, LEGAT, actualizare=server.get("actualizare"))
		return True, _t("Limbile sunt pe stick. Lasa stickul in receptor. Reporneste interfata pentru a le vedea.")
	except (OSError, ValueError, KeyError, tarfile.TarError) as e:
		return False, str(e)
	finally:
		A.goleste_dosarul(dosar)


def detaseazaPentruBaza(radacina=None):
	"""Database updates without following links to the stick."""
	radacina = radacina or radacinaImplicita()
	if not citesteConf(radacina) or not radacinaNand(radacina):
		return False
	reconciliaza(radacina, numai_scoate=True)
	return bool(idLegat(radacina))


def dupaActualizareaBazei(radacina=None, actualizeaza=True, lacat=None):
	radacina = radacina or radacinaImplicita()
	conf = citesteConf(radacina)
	if not conf or not radacinaNand(radacina) or not idLegat(radacina):
		return True, ""
	if not esteMontat(radacina, conf):
		return False, MESAJ_LIPSA
	try:
		if actualizeaza:
			return actualizeazaContinut(radacina, lacat=lacat)
		return True, ""
	finally:
		reconciliaza(radacina, conf)


class Lucrare:
	"""Same work for screen and web. The thread does not touch the Enigma2 interface."""
	def __init__(self):
		self.ocupat = False
		self.mesaj = ""
		self.bine = None
		self.lacat = threading.Lock()

	def porneste(self, punct=None, ident=None):
		# Reservation does not read the disk. The seen UUID is not deduced from the new state.
		if punct and not ident:
			return False
		with self.lacat:
			if self.ocupat:
				return False
			self.ocupat, self.bine, self.mesaj = True, None, ""
		def progres(text):
			self.mesaj = _t(text)
		def lucru():
			try:
				A = _actualizari()
				if A.opkg_ocupat() or getattr(A.actualizari, "faza", "liber") != "liber" or A.actualizari.repornire:
					self.bine, self.mesaj = False, _t("Alta operatie este in lucru sau interfata trebuie repornita.")
					return
				_identStickuri.clear()
				d = stare()
				if (punct and not alegereDisponibila(d, punct, ident)) or (not punct and not (d.get("descris") and d.get("nand") and d.get("legat") and d.get("montat"))):
					self.bine, self.mesaj = False, _t("Stickul ales nu mai este disponibil sau nu are loc.")
					return
				if punct:
					_identStickuri.clear()
					ok, mesaj = pregateste(punct, progres=progres, ident=ident)
					if not ok:
						self.bine, self.mesaj = False, mesaj
						return
				offline = None
				for _d, p, _f, _o in montari():
					c = os.path.join(p, "hdsatelit-partea-doua")
					if p.startswith("/media/") and os.path.isfile(os.path.join(c, "stare.json")):
						offline = c
						break
				self.bine, self.mesaj = actualizeazaContinut(progres=progres, offline=offline)
			except Exception as e:
				self.bine, self.mesaj = False, _t("Operatia s-a oprit: %s") % e
			finally:
				invalideazaStarea()
				with self.lacat:
					self.ocupat = False
		try:
			_inventar.comanda(lucru)
		except Exception:
			with self.lacat:
				self.ocupat = False
			return False
		return True


lucrare = Lucrare()


class Inventar:
	"""A single worker for inventory and TV/web commands; no GUI callbacks.

	The lock protects only small photos and requests, never I/O. Invalidation
	discards the result of a read started in the previous generation.
	"""
	PROASPAT_S = 10.0

	def __init__(self):
		self._cond = threading.Condition()
		self._fir = None
		self._oprit = False
		self._generatie = 0
		self._date = None
		self._refuzuri = {}
		self._pana = 0
		self._cerut = False
		self._comanda = None
		self._hotplug = False

	def _porneste(self):
		if self._fir is None:
			fir = threading.Thread(target=self._lucru, name="hds-partea-doua-stare", daemon=True)
			fir.start()
			self._fir = fir

	def invalideaza(self, *args):
		with self._cond:
			self._generatie += 1
			self._date = None
			self._pana = 0
			self._cerut = True
			self._cond.notify_all()

	def hotplug(self):
		# Harddisk is already initialized by the session. We do not import it via the web path.
		m = sys.modules.get("Components.Harddisk")
		lista = getattr(getattr(m, "harddiskmanager", None), "on_partition_list_change", None)
		if not self._hotplug and lista is not None:
			lista.append(self.invalideaza)
			self._hotplug = True

	def citeste(self):
		with self._cond:
			if self._date is None or time.monotonic() >= self._pana:
				self._cerut = True
				self._porneste()
				self._cond.notify_all()
				return {"in_pregatire": True, "candidati": []}
			return copy.deepcopy(self._date)

	def comanda(self, functie):
		with self._cond:
			if self._comanda is not None:
				raise RuntimeError("comanda deja rezervata")
			self._generatie += 1
			self._date = None
			self._comanda = functie
			self._porneste()
			self._cond.notify_all()

	def oferta(self):
		# Only the offer worker waits, neither GUI nor the reactor.
		with self._cond:
			while True:
				d = self.citeste()
				if not d.get("in_pregatire"):
					refuzate = dict(self._refuzuri)
					break
				self._cond.wait()
		d["candidati"] = [c for c in d.get("candidati", [])
			if trebuieIntrebat(dict(d, candidati=[c]), refuzate.get(c.get("ident"), 0))]
		return d

	def _lucru(self):
		while True:
			with self._cond:
				while not self._cerut and self._comanda is None and not self._oprit:
					self._cond.wait()
				if self._oprit:
					return
				comanda, self._comanda = self._comanda, None
				generatie = self._generatie
				self._cerut = False
			if comanda is not None:
				comanda()
				continue
			try:
				# A stick changed without an intermediate tick at the same point requires a new UUID.
				_identStickuri.clear()
				d = stare()
				r = refuzuri()
				d["in_pregatire"] = False
			except Exception:
				d = {"in_pregatire": False, "eroare_citire": True, "candidati": []}
				r = {}
			with self._cond:
				if generatie == self._generatie:
					self._date, self._refuzuri = d, r
					self._pana = time.monotonic() + self.PROASPAT_S
					# Ticks during the same read are satisfied by this result.
					self._cerut = False
				self._cond.notify_all()


_inventar = Inventar()


def invalideazaStarea():
	_inventar.invalideaza()


def ofertaFundal():
	return _inventar.oferta()


def starePublica():
	_inventar.hotplug()
	d = _inventar.citeste()
	d.update(ocupat=lucrare.ocupat, mesaj=_t(lucrare.mesaj), bine=lucrare.bine, limita=_t(MESAJ_LIMITA))
	d["stick_unic"] = candidatUnic(d)
	d["actiune_unic"] = (_t("Folosește stickul %s") % d["stick_unic"]["punct"]) if d["stick_unic"] else ""
	d["explicatie_stick"] = _t(MESAJ_STICK_NECESAR) if d.get("descris") else ""
	if d.get("legat") and not d.get("montat"):
		d["mesaj"] = _t(MESAJ_LIPSA)
	if d.get("in_pregatire") or d.get("eroare_citire"):
		d["mesaj"] = (d["mesaj"] if lucrare.ocupat and d["mesaj"] else _t("Se pregătește starea părții a doua...")) if d.get("in_pregatire") else _t("Starea părții a doua nu a putut fi citită. Încearcă recitirea.")
		d["limita"] = ""
	elif not d.get("descris"):
		d["mesaj"] = _t("Partea a doua se foloseste numai cu imaginea de baza in memoria interna mica.")
		d["limita"] = ""
	return d


def main(argv):
	rad = radacinaImplicita()
	if not argv:
		print("folosire: stare | porneste | candidati | pregateste <dosar> | leaga | actualizeaza [dosar-offline]")
		return 2
	c = argv[0]
	if c == "stare":
		print(json.dumps(stare(rad), ensure_ascii=False, sort_keys=True))
		return 0
	if c == "porneste":
		lacat = ocupaOperatia(rad)
		if lacat is None:
			print(_t("Alta operatie este in lucru sau interfata trebuie repornita."))
			return 1
		try:
			d = porneste(rad)
			print(d.get("stare"))
			return 0
		finally:
			elibereazaOperatia(lacat)
	if c == "candidati":
		print(json.dumps(candidati(rad), ensure_ascii=False))
		return 0
	if c == "actualizeaza" and len(argv) <= 2:
		ok, mesaj = actualizeazaContinut(rad, progres=lambda t: print(t, flush=True),
			offline=argv[1] if len(argv) == 2 else None)
		print(mesaj)
		return 0 if ok else 1
	if c == "pregateste" and len(argv) == 2:
		ok, mesaj = pregateste(argv[1], rad, progres=lambda t: print(t, flush=True))
		print(mesaj)
		return 0 if ok else 1
	if c == "leaga":
		lacat = ocupaOperatia(rad)
		if lacat is None:
			print(_t("Alta operatie este in lucru sau interfata trebuie repornita."))
			return 1
		try:
			conf = citesteConf(rad)
			if conf is None or not esteMontat(rad, conf) or not radacinaNand(rad):
				print("stickul nu e montat")
				return 1
			print(json.dumps(reconciliaza(rad, conf), ensure_ascii=False))
			return 0
		finally:
			elibereazaOperatia(lacat)
	if c == "instaleaza" and len(argv) >= 2:
		ok, iesire, r = instaleaza(argv[1:], rad)
		print(iesire)
		print(json.dumps(r, ensure_ascii=False))
		return 0 if ok else 1
	print("comanda necunoscuta: %s" % c)
	return 2


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
