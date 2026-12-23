# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsAnuntStocare.py: the on-screen announcement when the user inserts or removes a stick, hard disk, or card (from 0.8.0).
#
# Why: a new stick inserted into the receiver was met either with nothing (when a menu was in front), or with
# a red error ("No displayable files found on this medium"), without its name and size and without saying what
# can be done with it. On removal, nothing appeared. A FAT32 stick received recordings and timeshift without a
# word about the 4 GB file limit: timeshift stopped silently after ~40 minutes, and recording with "Disk full?".
#
# Ce face:
# - on insertion (kernel events, from Plugins/SystemPlugins/Hotplug): after the receiver mounted the disk, ONE announcement
#   per disk (not one per partition), OVER any screen (Screens/HdsAnuntStocare.py, non-modal window): name and size,
#   and an extra row only when there is something to know: FAT32 (4 GB limit), unreadable disk, read-only disk.
#   INFO or EPG key, while the announcement is on screen, opens the disk page (Screens/HarddiskSetup: model, size, status and
#   formatting);
# - on removal: an announcement with the name of the removed disk; if recordings were saved on it, it says so;
# - in standby, at startup and with the option off (config.usage.hds_anunt_stocare, Yes by default) nothing appears on screen;
#   last announcements remain for the web page (/storage, "Last disks inserted and removed" card);
# - while formatting or checking from our menu (Components/HdsDiscuri) runs, nothing is announced: partitions disappear and appear
#   again without the user having touched the disk;
# - FAT32 at timeshift (Screens/InfoBarGenerics.startTimeshift -> pauzaPornita): a rare clock reads the timeshift file
#   size ONLY when the location is FAT; at 4 GB it says what happened. On recording (RecordTimer.gotRecordEvent ->
#   mesajEroareScriere) the text says the true cause: FAT32 limit, not "Disk full?".
# - the service says that it does not write the timeshift any more (evHdsTimeshiftEnded, lib/service/servicedvb.cpp: storage
#   almost full, 4 GB on FAT, disk gone) -> pauzaOprita: why, once, on screen and on the web page.
#
# The file imports nothing from enigma2 at load: PC tests directly use the clean functions (discDin, citesteDisc,
# textPunere, textScoatere, mesajEroareScriere), with /sys and /proc/mounts provided by them.

import os
import re
import time

# how long to wait after the last event of a disk until announcement: system mounts, then enigma2 gives the stable name
# (Hotplug.MOUNT_WAIT_MS = 2000) and reads the disk on its thread
ASTEPTARE_PUNERE_MS = 5000
# if partitions exist, but none is mounted yet: still that many attempts, at that much time
REINCERCARI = 3
REINCERCARE_MS = 3000
# how long the disk manager still works on mounting (retries at 5, 15 and 30 s): at most that many extra waits
REINCERCARI_MONTARE = 10
# events from the first seconds of the session are from disks that wake up late at startup: no announcement
LINISTE_LA_PORNIRE_S = 30
# margin below the limit from which the file is considered to have reached it
MARGINE_LIMITA = 4 * 1024 * 1024
ASTEPTARE_SCOATERE_MS = 1200
DURATA_ANUNT_MS = 12000
DURATA_LIMITA_MS = 30000
MAX_ULTIMELE = 8
# a file on FAT does not exceed 4 GiB - 1
LIMITA_FAT = 4 * 1024 ** 3 - 1
FS_FAT = ("vfat", "msdos")
NUME_FS = {"vfat": "FAT32", "msdos": "FAT", "ntfs": "NTFS", "ntfs3": "NTFS", "fuseblk": "NTFS", "exfat": "exFAT"}
# timeshift clock on FAT
PAZA_PAUZA_MS = 20000
IGNORATE = ("loop", "ram", "mtdblock", "romblock", "zram", "dm-", "nbd", "sr")

PUS, FAT, NECITIT, NUMAI_CITIRE, SCOS = "pus", "fat", "necitit", "numai_citire", "scos"

_stare = {"sesiune": None, "pornit_la": 0.0}
_ceasuri = {}       # disk -> eTimer
_incercari = {}     # disk -> how many retries were made
_cunoscute = {}     # disk -> last read (citesteDisc), for the name at removal
_ultimele = []      # newest first: {"when", "type", "disk", "text"}
_numaiCitire = set()
_asteaptaCitire = set()
_ceasCitire = None
_avertizate = set() # FAT points already mentioned at timeshift/recording start
_paza = {"ceas": None, "bara": None, "loc": None}
_liniste = {}       # disk -> time of the last event received during our formatting/checking
LINISTE_DUPA_LUCRARE_S = 20


def N_(text):
	return text


def _t(text):
	try:
		import builtins
		return builtins._(text)
	except (AttributeError, ImportError, NameError):
		return text


def _jurnal(text):
	print("[HdsAnuntStocare] %s" % text)


# ---------------------------------------------------------------- clean functions (PC tests)

def discDin(device):
	"""Full disk of a device name: sda1 -> sda, mmcblk1p2 -> mmcblk1, nvme0n1p1 -> nvme0n1, sda -> sda.
	"" for non-disk (loop, ram, mtdblock, sr)."""
	device = (device or "").replace("/dev/", "")
	if not device or device.startswith(IGNORATE):
		return ""
	if device.startswith(("mmcblk", "nvme")):
		cap, sep, coada = device.rpartition("p")
		if sep and coada.isdigit() and cap[-1:].isdigit():
			return cap
		return device
	return device.rstrip("0123456789") or device


def _citeste(cale):
	try:
		with open(cale, "r", encoding="utf-8", errors="replace") as f:
			return f.read().strip()
	except (OSError, IOError):
		return ""


def marime(octeti):
	"""Size as written on the disk box (decimal): 124 GB, 2 TB, 512 MB."""
	try:
		octeti = int(octeti)
	except (TypeError, ValueError):
		return ""
	if octeti <= 0:
		return ""
	if octeti >= 1000 ** 4:
		v = octeti / float(1000 ** 4)
		return ("%.1f TB" % v).replace(".0 TB", " TB")
	if octeti >= 1000 ** 3:
		return "%d GB" % int(round(octeti / float(1000 ** 3)))
	return "%d MB" % max(1, int(round(octeti / float(1000 ** 2))))


def _montariDisc(disc, cale_mounts="/proc/mounts"):
	"""[(partition, mountpoint, type, numai_citire)] for disk mounts, in the order from /proc/mounts."""
	rez = []
	try:
		with open(cale_mounts, "r", encoding="utf-8", errors="surrogateescape") as f:
			randuri = f.readlines()
	except (OSError, IOError):
		return rez
	for linie in randuri:
		p = linie.split()
		if len(p) < 4 or not p[0].startswith("/dev/"):
			continue
		if discDin(p[0]) != disc:
			continue
		rez.append((p[0][5:], p[1].replace("\\040", " "), p[2], "ro" in p[3].split(",")))
	return rez


def citesteDisc(disc, sys_block="/sys/block", cale_mounts="/proc/mounts"):
	"""Disk info without touching it (only /sys and /proc/mounts): None when it no longer exists."""
	baza = os.path.join(sys_block, disc)
	if not disc or not os.path.isdir(baza):
		return None
	fabricant = _citeste(os.path.join(baza, "device", "vendor"))
	model = _citeste(os.path.join(baza, "device", "model")) or _citeste(os.path.join(baza, "device", "name"))
	nume = " ".join(x for x in (fabricant, model) if x and x.lower() not in ("usb", "generic", "ata"))
	try:
		octeti = int(_citeste(os.path.join(baza, "size")) or 0) * 512
	except ValueError:
		octeti = 0
	try:
		partitii = sorted(x for x in os.listdir(baza) if x.startswith(disc) and os.path.isdir(os.path.join(baza, x)))
	except OSError:
		partitii = []
	montari = _montariDisc(disc, cale_mounts)
	feluri = []
	for _dev, _punct, fel, _ro in montari:
		if fel not in feluri:
			feluri.append(fel)
	return {
		"disc": disc,
		"nume": nume,
		"octeti": octeti,
		"marime": marime(octeti),
		"partitii": partitii,
		"montari": montari,
		"puncte": [m[1] for m in montari],
		"feluri": feluri,
		"numai_citire": bool(montari) and all(m[3] for m in montari),
	}


def numeAfisat(d):
	"""“Kingston DataTraveler 3.0, 124 GB”; without model: “disk sda, 124 GB”."""
	nume = d.get("nume") or _t("disc %s") % d.get("disc", "")
	return "%s, %s" % (nume, d["marime"]) if d.get("marime") else nume


def felPunere(d):
	"""Announcement case upon insertion, from disk reading."""
	if not d.get("montari"):
		return NECITIT
	if d.get("numai_citire"):
		return NUMAI_CITIRE
	# FAT only when everything mounted from the disk is FAT (an ext4 disk with a small FAT boot partition is not “FAT32”)
	if all(f in FS_FAT for f in d.get("feluri", ())) and d.get("octeti", 0) > LIMITA_FAT:
		return FAT
	return PUS


def textPunere(d):
	"""(type, announcement text). A sentence with the name; an extra line only when there is something to know."""
	fel = felPunere(d)
	text = _t("Stocare nouă: %s.") % numeAfisat(d)
	if fel == FAT:
		text += "\n" + _t("Este FAT32: o înregistrare se oprește la 4 GB (cam 40 de minute HD). Din Detalii o poți formata ext4.")
	elif fel == NECITIT:
		text += "\n" + _t("Receptorul nu o poate citi: nu are un sistem de fișiere cunoscut. Din Detalii o poți formata.")
	elif fel == NUMAI_CITIRE:
		text += "\n" + _t("Se poate numai citi, nu și scrie.")
	return fel, text


def textScoatere(d, loc_inregistrari=""):
	"""Announcement text upon removal; `loc_inregistrari`: recording path (an extra line when it was on the removed disk)."""
	text = _t("Stocare scoasă: %s.") % numeAfisat(d)
	if d.get("are_inregistrari") or (loc_inregistrari and _subPunct(loc_inregistrari, d.get("puncte") or ())):
		text += "\n" + _t("Înregistrările și pauza emisiunii nu mai au unde se salva până o pui la loc.")
	return text


def textStareDisc(d):
	"""For the disk page (Screens/HarddiskSetup): current filesystem and mount point; "" if no disk."""
	if not d:
		return ""
	if not d.get("montari"):
		return _t("Acum: receptorul nu îl poate citi (fără un sistem de fișiere cunoscut). Formatarea îl face bun de folosit.")
	_dev, punct, fel, _ro = d["montari"][-1]
	text = _t("Acum: %s, montat în %s.") % (NUME_FS.get(fel, fel), punct)
	if d.get("numai_citire"):
		text += " " + _t("Se poate numai citi, nu și scrie.")
	elif felPunere(d) == FAT:
		text += " " + _t("Pe FAT32 o înregistrare se oprește la 4 GB; pentru înregistrări lungi formatează-l ext4.")
	return text


def _subPunct(cale, puncte):
	cale = cale.rstrip("/") + "/"
	if cale.startswith("/hdd/"):
		cale = "/media" + cale
	return any(cale.startswith(p.rstrip("/") + "/") for p in puncte if p and p != "/")


def felSistem(cale, cale_mounts="/proc/mounts", realpath=None):
	"""File system type holding `cale` ("" when not found)."""
	try:
		from Components import HdsStocare
		rand = HdsStocare.montarePentru(cale, HdsStocare._montari(cale_mounts), realpath)
	except Exception:
		rand = None
	return rand[1] if rand else ""


def atinsLimitaFat(fel, octeti_fisier):
	return fel in FS_FAT and (octeti_fisier or 0) >= LIMITA_FAT - MARGINE_LIMITA


def discDisparut(cale_fisier, cale_mounts="/proc/mounts", cale_partitii="/proc/partitions", realpath=None):
	"""RPA0612A (AS560, JAKITAKI, H9S SE, 05.12.2026 20:47:25Z): stick disappeared during recording (same
	second as eth0 link drop: power or cable), and the window said "Disk full?". True when the disk being written
	to is gone: recording folder no longer exists, or the mount holding it belongs to a /dev/sdXN device (or
	card) no longer in /proc/partitions (kernel removes it instantly, mount remains until Hotplug unmounts),
	or recording reached / (mount was unmounted)."""
	dosar = os.path.dirname(cale_fisier) or "/"
	try:
		from Components import HdsStocare
		rand = HdsStocare.montarePentru(dosar, HdsStocare._montari(cale_mounts), realpath)
	except Exception:
		rand = None
	exterior = dosar.startswith(("/media/", "/hdd/", "/mnt/", "/autofs/"))
	if rand is None:
		return exterior and not os.path.isdir(dosar)
	punct, _fel, dispozitiv = rand
	nume = os.path.basename(dispozitiv or "")
	if (dispozitiv or "").startswith("/dev/") and (nume.startswith("sd") or nume.startswith("mmcblk1")):
		try:
			with open(cale_partitii, "r") as f:
				partitii = set(rand_.split()[-1] for rand_ in f.read().splitlines()[2:] if rand_.split())
		except (OSError, IOError, IndexError):
			return False
		return nume not in partitii
	# a folder from the stick or disk that ended up on /: mount was unmounted
	return exterior and punct == "/"


def mesajEroareScriere(cale_fisier, fel=None, octeti=None, liber=None, disparut=None):
	"""Recording write error text, with true cause when available: disk disappeared (removed or no power,
	RPA0612A), 4 GB limit of FAT32 (file reached it), disk full (under 64 MB free) or, otherwise, the old text.
	`fel`, `octeti`, `liber`, `disparut`: test data."""
	dosar = os.path.dirname(cale_fisier) or "/"
	if disparut is None:
		# with test data (type, bytes, free) the disk is the one given by the test, so it is no longer searched on PC
		disparut = fel is None and octeti is None and liber is None and discDisparut(cale_fisier)
	if disparut:
		return _t("Înregistrarea s-a oprit: stickul sau discul pe care se înregistra nu mai este în receptor (a fost scos sau "
			"a rămas fără curent). Discul nu este plin. Pune-l la loc și pornește din nou înregistrarea.")
	if fel is None:
		fel = felSistem(dosar)
	if octeti is None:
		try:
			octeti = os.path.getsize(cale_fisier)
		except OSError:
			octeti = 0
	if atinsLimitaFat(fel, octeti):
		return _t("Înregistrarea s-a oprit la 4 GB: discul este FAT32, iar pe FAT32 un fișier nu poate fi mai mare. Discul nu este plin. "
			"Pentru înregistrări lungi formatează-l ext4: Meniu > Setări > Înregistrări și discuri > Formatarea discului.")
	if liber is None:
		try:
			st = os.statvfs(dosar)
			liber = st.f_bavail * st.f_frsize
		except OSError:
			liber = None
	if liber is not None and liber < 64 * 1024 * 1024:
		return _t("Înregistrarea s-a oprit: discul este plin. Șterge înregistrări vechi sau alege alt disc.")
	return _t("Write error while recording. Disk full?\n")


def textLimitaPauza():
	return _t("Pauza emisiunii s-a oprit la 4 GB: discul este FAT32, iar pe FAT32 un fișier nu poate fi mai mare. Ce a urmat nu s-a mai salvat. "
		"Din Detalii îl poți formata ext4.")


def textPauzaPlin():
	return _t("Pauza emisiunii s-a oprit: stickul sau discul este aproape plin. Șterge înregistrări vechi sau alege alt disc.")


def textAvertizareFat():
	return _t("Discul este FAT32: pauza emisiunii și o înregistrare țin cel mult 4 GB (cam 40 de minute pe un canal HD).")


def fisierPauza(loc, listdir=None, stat=None):
	"""Size of the current timeshift file: newest “timeshift.XXXXXX” in `loc` (excluding helper files;
	an old 4 GB file left from a crash does not count); 0 when none."""
	nou = None
	try:
		nume = (listdir or os.listdir)(loc)
	except OSError:
		return 0
	for n in nume:
		if not n.startswith("timeshift.") or n.count(".") != 1:
			continue
		try:
			st = (stat or os.stat)(os.path.join(loc, n))
		except OSError:
			continue
		if nou is None or st.st_mtime >= nou.st_mtime:
			nou = st
	return nou.st_size if nou is not None else 0


# ---------------------------------------------------------------- link with enigma2

def pornit():
	try:
		from Components.config import config
		return bool(config.usage.hds_anunt_stocare.value)
	except Exception:
		return True


def _inStandby():
	try:
		from Screens import Standby
		return Standby.inStandby is not None
	except Exception:
		return False


def _lucrareDisc(disc=None):
	"""Does the formatting or checking from our menu work on this disk now? (another disk inserted or removed in the meantime is announced)"""
	try:
		from Components import HdsDiscuri
		if not HdsDiscuri.inLucru():
			return False
		lucru = HdsDiscuri.stareLucru() or {}
		return disc is None or not lucru.get("dispozitiv") or discDin(lucru.get("dispozitiv")) == disc
	except Exception:
		return False


def _inMontare(disc):
	"""Does the disk manager have anything left to mount from this disk (pending partition or scheduled mount)?"""
	try:
		from Components.Harddisk import harddiskmanager as hm
		chei = list(getattr(hm, "pending", {})) + list(getattr(hm, "mount_timers", {}))
		return any(isinstance(c, str) and ":" not in c and discDin(c) == disc for c in chei)
	except Exception:
		return False


def _areInregistrari(d):
	"""Is the recording location on this disk? Determined while the disk is inserted (actual path: /media/hdd can be a link to
	/media/sda1) and remembered for the removal announcement."""
	try:
		loc = _locInregistrari()
		if _subPunct(loc, d.get("puncte") or ()):
			return True
		return bool(d.get("puncte")) and _subPunct(os.path.realpath(loc), d["puncte"])
	except Exception:
		return False


def _locInregistrari():
	try:
		from Components.config import config
		return config.usage.default_path.value or "/hdd/movie/"
	except Exception:
		return "/hdd/movie/"


def _noteaza(fel, disc, text):
	_ultimele.insert(0, {"cand": int(time.time()), "fel": fel, "disc": disc, "text": text})
	del _ultimele[MAX_ULTIMELE:]
	_jurnal("%s %s: %s" % (fel, disc, text.replace("\n", " | ")))


def _arata(text, disc, detalii, durata_ms=DURATA_ANUNT_MS):
	"""On screen, over any screen; nothing in standby, without session or with option disabled."""
	s = _stare["sesiune"]
	if s is None or _inStandby() or not pornit():
		return False
	try:
		from Screens import HdsAnuntStocare as F
		F.arata(s, text, disc if detalii else None, durata_ms)
		return True
	except Exception as e:
		_jurnal("anuntul: %r" % (e,))
		return False


def _programeaza(disc, ms, functie):
	from enigma import eTimer
	vechi = _ceasuri.pop(disc, None)
	if vechi is not None:
		vechi.stop()
	ceas = eTimer()
	ceas.callback.append(lambda: functie(disc))
	ceas.start(int(ms), True)
	_ceasuri[disc] = ceas


def eveniment(actiune, device):
	"""From Hotplug.handleEvent, for every kernel disk or partition event: "add" / "remove"."""
	disc = discDin(device)
	if not disc:
		return
	acum = time.monotonic()
	if _lucrareDisc(disc):
		# our formatting / checking removes and adds partitions; disk remains known with its previous state
		_liniste[disc] = acum
		return
	if acum - _liniste.get(disc, -LINISTE_DUPA_LUCRARE_S) < LINISTE_DUPA_LUCRARE_S:
		# last events of the same task (partition table re-read): new state is remembered, no announcement
		d = citesteDisc(disc)
		if d is not None:
			d["anuntat"] = True
			_cunoscute[disc] = d
		return
	if actiune == "add":
		_incercari[disc] = 0
		_programeaza(disc, ASTEPTARE_PUNERE_MS, _laPunere)
	elif actiune == "remove":
		# only the disappearance of the entire disk is announced (a partition removed by external formatting is not)
		_programeaza(disc, ASTEPTARE_SCOATERE_MS, _laScoatere)


def _laPunere(disc):
	_ceasuri.pop(disc, None)
	try:
		d = citesteDisc(disc)
		if d is None:
			return
		if _lucrareDisc(disc):
			d["anuntat"] = True
			_cunoscute[disc] = d
			_liniste[disc] = time.monotonic()
			return
		vechi = _cunoscute.get(disc)
		if not d["octeti"]:
			# card reader without card: not a storage; if it had a mounted card, the card was removed ("change" event)
			if vechi is not None and vechi.get("montari"):
				_cunoscute.pop(disc, None)
				_anuntaScoatere(disc, vechi)
			return
		n = _incercari.get(disc, 0)
		if not d["montari"] and (n < REINCERCARI or (_inMontare(disc) and n < REINCERCARI_MONTARE)):
			# mount not yet done: wait (large disks, mount check, manager retries)
			_incercari[disc] = n + 1
			_programeaza(disc, REINCERCARE_MS, _laPunere)
			return
		d["are_inregistrari"] = _areInregistrari(d)
		_cunoscute[disc] = d
		if d["montari"]:
			_curataPauze()
		if time.time() - _stare["pornit_la"] < LINISTE_LA_PORNIRE_S:
			# disk woke up late at receiver boot: it was already inserted, no announcement
			d["anuntat"] = True
			return
		if vechi is not None and vechi.get("anuntat") and vechi.get("montari") == d["montari"]:
			# same disk, same state (a "change" event without change): announcement not repeated
			d["anuntat"] = True
			return
		d["anuntat"] = True
		fel, text = textPunere(d)
		if fel == NUMAI_CITIRE:
			# The monitor also covers boot, bind mounts and remounts without a hotplug event.
			_verificaCitire()
			return
		_noteaza(fel, disc, text)
		_arata(text, disc, True)
	except Exception as e:
		_jurnal("punerea %s: %r" % (disc, e))


def _curataPauze():
	"""the timeshift buffers an interrupted interface left on this disk go away (on a thread)"""
	try:
		from Components import HdsTimeshiftRamas
		HdsTimeshiftRamas.curata()
	except Exception as e:
		_jurnal("pauzele ramase: %r" % (e,))


def _laScoatere(disc):
	_ceasuri.pop(disc, None)
	try:
		if citesteDisc(disc) is not None:
			return  # disk is still there: only one partition disappeared
		_anuntaScoatere(disc, _cunoscute.pop(disc, None) or {"disc": disc, "nume": "", "marime": "", "puncte": []})
	except Exception as e:
		_jurnal("scoaterea %s: %r" % (disc, e))


def _anuntaScoatere(disc, d):
	_numaiCitire.difference_update([dev for dev in _numaiCitire if discDin(dev) == disc])
	_asteaptaCitire.intersection_update(_numaiCitire)
	text = textScoatere(d, _locInregistrari())
	_noteaza(SCOS, disc, text)
	_arata(text, disc, False)


def _verificaCitire():
	"""Read mount flags without touching sleeping disks. Group simultaneous errors on screen."""
	try:
		ro = set()
		rw = set()
		with open("/proc/mounts", encoding="utf-8", errors="replace") as f:
			for line in f:
				fields = line.split()
				if len(fields) < 4 or not fields[1].startswith(("/media/", "/run/media/", "/mnt/")):
					continue
				if not re.fullmatch(r"/dev/(?:sd[a-z]+\d*|mmcblk\d+(?:p\d+)?|nvme\d+n\d+(?:p\d+)?)", fields[0]):
					continue
				if fields[2] in ("iso9660", "squashfs", "erofs"):
					continue
				dev = fields[0][5:]
				(ro if "ro" in fields[3].split(",") else rw).add(dev)
		# A read-only bind alone does not mean the underlying volume failed.
		ro -= rw
		_numaiCitire.intersection_update(ro)
		new = sorted(dev for dev in ro - _numaiCitire if not _lucrareDisc(discDin(dev)))
		for dev in new:
			_noteaza(NUMAI_CITIRE, discDin(dev), _textCitire(dev))
		_numaiCitire.update(new)
		# The web history stays live in standby. Only show unresolved errors on wake.
		_asteaptaCitire.intersection_update(ro)
		_asteaptaCitire.update(new)
		if _asteaptaCitire and not _inStandby():
			devices = sorted(_asteaptaCitire)
			_arata(_textCitire(", ".join(devices)), discDin(devices[0]), len(devices) == 1, DURATA_LIMITA_MS)
			_asteaptaCitire.clear()
	except Exception as e:
		_jurnal("read-only monitor: %r" % (e,))


def _textCitire(dev):
	return _t("Numai citire (%s). Receptorul nu mai poate salva fișiere aici.") % dev


def porneste(session):
	"""At session start: already inserted disks are remembered (their names, for removal), without any announcement."""
	_stare["sesiune"] = session
	_stare["pornit_la"] = time.time()
	global _ceasCitire
	if _ceasCitire is None:
		from enigma import eTimer
		_ceasCitire = eTimer()
		_ceasCitire.callback.append(_verificaCitire)
		_ceasCitire.start(15000, False)
	try:
		for disc in os.listdir("/sys/block"):
			if discDin(disc) != disc:
				continue
			d = citesteDisc(disc)
			if d is not None and (d["montari"] or d["partitii"]):
				d["anuntat"] = True
				d["are_inregistrari"] = _areInregistrari(d)
				_cunoscute[disc] = d
	except Exception as e:
		_jurnal("pornirea: %r" % (e,))


def deschideDetalii(session, disc):
	"""INFO or EPG key on announcement: disk page (model, size, state, formatting); if no known disk, “Recording location”."""
	try:
		# hard disks and sticks, as in Menu > Disk formatting (Components/HdsDiscuri.discuriOferite; only /sys)
		from Components import HdsDiscuri
		from Screens.HarddiskSetup import HarddiskSetup
		hd = HdsDiscuri.discul(disc)
		if hd is not None:
			session.open(HarddiskSetup, hd, HarddiskSetup.HARDDISK_INITIALIZE)
			return True
		from Screens.HdsLocInregistrari import HdsLocInregistrari
		session.open(HdsLocInregistrari)
		return True
	except Exception as e:
		_jurnal("detaliile %s: %r" % (disc, e))
		return False


def stareWeb():
	"""For /api/storage (the “Last disks inserted and removed” card in /storage)."""
	return {"pornit": pornit(), "ultimele": [dict(x) for x in _ultimele]}


def setPornit(da):
	"""From web page: “On-screen announcement when inserting or removing storage” option (same as in menu)."""
	from Components.config import config, configfile
	config.usage.hds_anunt_stocare.value = bool(da)
	config.usage.hds_anunt_stocare.save()
	configfile.save()
	return stareWeb()


# ---------------------------------------------------------------- FAT32: broadcast pause and recording

def _discPentruLoc(loc):
	try:
		from Components import HdsStocare
		rand = HdsStocare.montarePentru(loc)
		return discDin(rand[2]) if rand else ""
	except Exception:
		return ""


def avertizeazaFat(loc):
	"""At start of timeshift or recording on FAT: once per disk (until interface restart), short announcement
	with 4 GB limit. -> True when location is FAT."""
	try:
		if felSistem(loc) not in FS_FAT:
			return False
		disc = _discPentruLoc(loc)
		if disc not in _avertizate and _arata(textAvertizareFat(), disc, bool(disc)):
			_avertizate.add(disc)
			_jurnal("FAT %s: anuntul limitei de 4 GB aratat la pornirea pe %s" % (disc, loc))
		return True
	except Exception as e:
		_jurnal("avertizarea FAT: %r" % (e,))
		return False


def pauzaPornita(bara, loc):
	"""From InfoBarTimeshift.startTimeshift, after timeshift started: only on FAT, 4 GB limit announcement and clock."""
	try:
		_oprestePaza()
		if not avertizeazaFat(loc):
			return
		from enigma import eTimer
		ceas = eTimer()
		ceas.callback.append(_pasPaza)
		_paza.update({"ceas": ceas, "bara": bara, "loc": loc})
		ceas.start(PAZA_PAUZA_MS, False)
	except Exception as e:
		_jurnal("paza pauzei: %r" % (e,))


def _oprestePaza():
	ceas = _paza.get("ceas")
	if ceas is not None:
		ceas.stop()
	_paza.update({"ceas": None, "bara": None, "loc": None})


def _pasPaza():
	try:
		bara, loc = _paza["bara"], _paza["loc"]
		if bara is None or not getattr(bara, "timeshift_enabled", 0):
			_oprestePaza()
			return
		if fisierPauza(loc) >= LIMITA_FAT - MARGINE_LIMITA:
			disc = _discPentruLoc(loc)
			_oprestePaza()
			text = textLimitaPauza()
			_noteaza("limita", disc, text)
			_arata(text, disc, bool(disc), DURATA_LIMITA_MS)
	except Exception as e:
		_jurnal("pasul pazei: %r" % (e,))
		_oprestePaza()


def pauzaOprita():
	"""LOT2212C (AS1431): evHdsTimeshiftEnded, from InfoBarTimeshift. The buffer keeps what it has, so only its writing ended. A
	disk that was removed or went read-only has its own announcement."""
	from Components import HdsStocare, HdsTimeshiftRamas
	cale = HdsTimeshiftRamas.alNostru()
	if not cale or (_ultimele and _ultimele[0]["fel"] == "limita" and time.time() - _ultimele[0]["cand"] < 60):
		return		# the clock of pauzaPornita was first
	loc = os.path.dirname(cale)
	liber = HdsStocare.liberOcteti(loc)
	try:
		octeti = os.path.getsize(cale)
	except OSError:
		octeti = 0
	if atinsLimitaFat(felSistem(loc), octeti):
		text = textLimitaPauza()
	elif liber is not None and liber < HdsStocare.MINIM_LIBER_TIMESHIFT:
		text = textPauzaPlin()
	else:
		_jurnal("pauza nu se mai scrie in %s (%d MB, liber %s)" % (cale, octeti >> 20, liber))
		return
	_oprestePaza()
	disc = _discPentruLoc(loc)
	_noteaza("limita", disc, text)
	_arata(text, disc, bool(disc), DURATA_LIMITA_MS)


def _reseteaza():
	"""only for tests"""
	global _ceasCitire
	if _ceasCitire is not None:
		_ceasCitire.stop()
		_ceasCitire = None
	_numaiCitire.clear()
	_asteaptaCitire.clear()
	_stare.update({"sesiune": None, "pornit_la": 0.0})
	_ceasuri.clear()
	_incercari.clear()
	_cunoscute.clear()
	del _ultimele[:]
	_avertizate.clear()
	_liniste.clear()
	_oprestePaza()
