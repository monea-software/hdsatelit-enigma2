# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsMontareDiscuri.py: "Disk mounting" (0.7.5, tamiciav7 and darog69 request: a stick appears as /media/hdd and the
# user has no way to move it to /media/usb or /media/mmc, nor to unmount it). Single logic for the TV screen
# (Screens/HdsMontareDiscuri.py) and the /mount-disks web page (HdsWebControl/montare_web.py):
#   - lista(): receiver's sticks, USB/SATA hard disks, and SD cards (not internal memory), with current
#     location in /media and location choices; the disk the image boots from has a read-only row (see
#     below, boot disk section).
#   - starts(LOC, disk, name): chosen location is remembered by UUID (Harddisk.setMediaName, /etc/enigma2/hds-media-names.json,
#     remains after reboot) and applied NOW: disk exits and re-enters Harddisk list, same path as removing and
#     inserting a stick (system mount from /run/media remains untouched); recording folders, schedules
#     (HdsLocInregistrari.mutaCaiMedia), and TV guide location (config.misc.hds_epg_loc) follow the disk.
#   - starts(UNMOUNT, disk): clean unmount (sync, then umount without -l: an open file stops unmount and names
#     are put back), after which the disk can be removed; remains unmounted until removed, until "Mount back",
#     or until reboot.
#   - starts(MOUNT, disk): remounting a disk unmounted from here, at the chosen location.
# Refusal (on TV and web) as long as a recording or timeshift writes to disk (Harddisk.mediaNameBusy). On
# unmount, swap started on disk (HdsDiscuri.folosire) stops first (SPK0912S, HdsSwap.opresteSwapDisc); refuse only if
# it cannot be stopped. Disk work runs on a thread (HdsStocareDisc.cere, with
# timeout), and enigma2-related stuff (Harddisk list, settings, schedules) on the interface thread, collected by
# an eTimer. File imports nothing from enigma2 on load: PC tests provide disk manager, thread, and their timer.

import os
import base64
import ast
import json
import threading
import copy
import sys
import tempfile
import uuid
import re
import subprocess
import time

LOC = "loc"
DEMONTARE = "demontare"
MONTARE = "montare"
SCHIMB_HDD = "schimb_hdd"
RECUPERARE = "recuperare"
COPIE_INTEGRALA = "copie_integrala"
OPRESTE_RECUPERARE = "opreste_recuperare"
FELURI = (LOC, DEMONTARE, MONTARE, SCHIMB_HDD, RECUPERARE, COPIE_INTEGRALA, OPRESTE_RECUPERARE)

IN_LUCRU = "in_lucru"
GATA = "gata"
EROARE = "eroare"

TERMEN_FIR_S = 30
TERMEN_DEMONTARE_S = 180
TERMEN_UMOUNT_S = 20
# after disk re-enters list: how long to wait for new name (scheduleMount + mount plan).
TERMEN_NUME_S = 20
INTARZIERE_MONTARE_MS = 3000
PAS_MS = 250
# how long the result of the last task remains on the page.
VARSTA_LUCRU_S = 600

SYS_BLOCK = "/sys/class/block/"
# 0.8.0 (MNT1): old sysfs (Vu+ Duo2, kernel 3.13) lacks /sys/class/block; partition then stays under disk here.
SYS_BLOCK_VECHI = "/sys/block/"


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


def _bloc(dispozitiv):
	"""Disk or partition sysfs folder, in both forms (Tools.BlockDevices.sysBlockPath)."""
	return _blocuri().sysBlockPath(dispozitiv, os.path.exists, SYS_BLOCK, SYS_BLOCK_VECHI)
MEDIA = "/media/"
HDD = "/media/hdd"
_DISPOZITIV_RX = re.compile(r"^(sd[a-z]+[0-9]*|mmcblk[0-9]+(p[0-9]+)?|nvme[0-9]+n[0-9]+(p[0-9]+)?)$")

# disks unmounted from here and still present: device -> {"name", "label", "sd", "physdev", "loc"}.
_demontate = {}
_stare = {"lucru": None, "gen": 0, "ceas": None}


def _(text):
	try:
		import builtins
		return builtins._(text)
	except (AttributeError, ImportError, NameError):
		return text


def _jurnal(text):
	print("[HdsMontareDiscuri] %s" % text)


def _hm(hm=None):
	if hm is not None:
		return hm
	from Components.Harddisk import harddiskmanager
	return harddiskmanager


def _H():
	from Components import Harddisk
	return Harddisk


def _recuperare():
	try:
		from Components import HdsRecuperareDisc
		return HdsRecuperareDisc
	except ImportError:
		import importlib.util
		spec = importlib.util.spec_from_file_location("hds_recuperare_disc", os.path.join(os.path.dirname(__file__), "HdsRecuperareDisc.py"))
		m = importlib.util.module_from_spec(spec)
		spec.loader.exec_module(m)
		return m


def _diagnosticDisc(dispozitiv):
	cale = "/dev/" + discul(dispozitiv)
	if not os.path.exists(cale):
		return None
	try:
		return _recuperare().verificaScriere(cale)
	except (OSError, ValueError):
		return {"suspect": True, "probleme": ["SOURCE_UNREADABLE"], "ext": []}


def _copieIntegrala(r, l):
	def progres(pos, verifica):
		if verifica:
			l["mesaj"] = _("Verific copia integrală. %d din %d octeți.") % (pos, r.s.marime)
		else:
			l["mesaj"] = _("Copiez tot discul. %d din %d octeți.") % (pos, r.s.marime)
	try:
		r.copiaza(l["oprire"], progres)
	except InterruptedError:
		if not l["oprire"].is_set():
			raise
	if r.stare["gata"]:
		l["mesaj"] = _("Copie integrală verificată. Vezi stare.json pentru detalii.")
		if r.stare["indicii_dcim"]:
			l["mesaj"] += " " + _("Urmele DCIM nu confirmă recuperarea dosarului.")
	else:
		l["mesaj"] = _("Recuperarea a fost oprită. Poți relua pe același suport.")
	l["mesaj"] += " " + r.dosar
	l.update(stare=GATA, sfarsit=time.time())


def _pornesteRecuperare(dispozitiv, destinatie, hm, integrala=False):
	if inLucru():
		return False, _("Se lucrează deja la un disc. Așteaptă să se termine.")
	parts = _partitiiAle(hm)
	if (not dispozitivBun(dispozitiv) or estePornirea(dispozitiv, hm, parts.get(dispozitiv)) or
		dispozitiv not in parts and (not _prezent(dispozitiv) or not any(_felFizic(dispozitiv)[:3]))):
		return False, _("Discul ales nu mai este conectat. Alege din nou.")
	if not dispozitivBun(destinatie) or destinatie not in parts or discul(destinatie) == discul(dispozitiv) or estePornirea(destinatie, hm, parts.get(destinatie)):
		return False, _("Destinația este pe discul sursă. Alege alt suport.")
	loc = getattr(parts[destinatie], "mountpoint", "")
	if not loc:
		return False, _("Alege un dosar de pe alt suport montat.")
	l = {"fel": RECUPERARE, "dispozitiv": dispozitiv, "stare": IN_LUCRU,
		"mesaj": _("Se recuperează numai prin citire. Poți opri și relua pe același suport."),
		"oprire": threading.Event(), "sfarsit": None}
	_stare["lucru"] = l
	def lucru():
		r = None
		copie = None
		try:
			R = _recuperare()
			# The manager can retain a stale mountpoint after a disk is unplugged.
			montata = False
			with open("/proc/mounts", encoding="utf8") as mounts:
				for line in mounts:
					p = line.split()
					if len(p) > 3 and os.path.realpath(p[0]) == "/dev/" + destinatie and "rw" in p[3].split(","):
						montata |= os.path.realpath(p[1].replace("\\040", " ")) == os.path.realpath(loc)
					if len(p) > 3 and p[0].startswith("/dev/") and discul(os.path.basename(os.path.realpath(p[0]))) == discul(dispozitiv) and "rw" in p[3].split(","):
						raise ValueError(_("Originalul este montat cu scriere. Demontează-l înaintea recuperării."))
			with R.Sursa("/dev/" + discul(dispozitiv)) as s:
				if s.bloc and not montata:
					raise ValueError(_("Alege un dosar de pe alt suport montat."))
				R.altaDestinatie(s, loc)
				reluare = None
				veche = None
				imagine = None
				for folder in sorted(os.listdir(loc)):
					if not folder.startswith("HDS-recuperare-"):
						continue
					cale = os.path.join(loc, folder, "stare.json")
					if os.path.islink(os.path.dirname(cale)) or os.path.islink(cale):
						continue
					try:
						with open(cale, encoding="utf8") as f:
							d = json.load(f)
					except (OSError, ValueError):
						continue
					if not isinstance(d, dict) or d.get("versiune") != 1:
						continue
					if d.get("amprenta") != s.amprenta:
						if not integrala and "parti" not in d and d.get("sursa") == s.cale:
							veche = os.path.dirname(cale)
						continue
					if ("parti" in d) == integrala and reluare is None:
						reluare = os.path.dirname(cale)
					elif not integrala and "parti" in d and d.get("gata") and imagine is None:
						imagine = (os.path.dirname(cale), d)
				if integrala:
					r = R.Recuperare(s, loc, reluare, integrala=True)
					l["dosar"] = r.dosar
					_copieIntegrala(r, l)
					return
				if imagine:
					copie = R._Imagine(s, *imagine, oprire=l["oprire"])
					r = R.Recuperare(s, loc, reluare, copie=copie)
				else:
					r = R.Recuperare(s, loc, reluare or veche)
				r.stare["sursa"] = s.cale
				r.retine()
				l["dosar"] = r.dosar
				# Export readable files before the full scan.
				l["mesaj"] = _("Se exportă fișierele cu lanțuri verificate, fără suprascriere.")
				r.fisiere(l["oprire"])
				while r.pas(l["oprire"]):
					l["mesaj"] = _("Scanare numai pentru citire: %d / %d octeți. Exportul urmează; scanarea nu este o copie integrală.") % (r.stare["pozitie"], s.marime)
				if not l["oprire"].is_set():
					l["mesaj"] = _("Se exportă fișierele cu lanțuri verificate, fără suprascriere.")
					r.fisiere(l["oprire"])
				l["diagnostic"] = r.stare["diagnostic"]
				l["mesaj"] = R.textDiagnostic(l["diagnostic"]) + " " + (_("Recuperarea a fost oprită. Poți relua pe același suport.") if l["oprire"].is_set() else
					_("Scanare încheiată; fișiere exportate: %d. Urmele și structurile găsite nu dovedesc recuperarea dosarului căutat." ) % len(r.stare["exportate"]))
				if r.stare["erori"]:
					l["mesaj"] += " " + _("Unele lanțuri sunt invalide; detaliile și numele originale sunt în stare.json pe destinație.")
				l["mesaj"] += " " + r.dosar
				l.update(stare=GATA, sfarsit=time.time())
		except InterruptedError as e:
			l.update(stare=GATA if l["oprire"].is_set() else EROARE, mesaj=str(e), sfarsit=time.time())
		except Exception as e:
			l.update(stare=EROARE, mesaj=str(e), sfarsit=time.time())
		finally:
			if r is not None:
				r.close()
			if copie is not None:
				copie.close()
	l["fir"] = threading.Thread(target=lucru, name="hds-recuperare-disc", daemon=True)
	l["fir"].start()
	return True, l["mesaj"]


def dispozitivBun(dispozitiv):
	return bool(dispozitiv) and _DISPOZITIV_RX.match(dispozitiv) is not None


def discul(dispozitiv):
	"""sdb1 -> sdb, mmcblk1p1 -> mmcblk1, nvme0n1p2 -> nvme0n1 (whole disk, for HdsDiscuri.folosire)."""
	m = re.match(r"^(mmcblk[0-9]+|nvme[0-9]+n[0-9]+)(p[0-9]+)?$", dispozitiv or "")
	if m:
		return m.group(1)
	return re.sub(r"[0-9]+$", "", dispozitiv or "")


def _marime(dispozitiv):
	"""3.8 GB / 224 GB / 734 MB, as in Recording location and file browser (HdsNavigator.formatSize): one decimal
	under 10, with comma. Previously decimals were cut and a 4 GB stick (3.8 GB) appeared as 3 GB."""
	try:
		with open(_bloc(dispozitiv) + "/size") as f:
			n = float(int(f.read().strip()) * 512)
	except (OSError, ValueError):
		return ""
	for unitate in ("B", "kB", "MB", "GB"):
		if n < 1024:
			break
		n /= 1024.0
	else:
		unitate = "TB"
	if unitate == "B":
		return "%d B" % n
	text = ("%.1f" % n) if n < 10 else ("%d" % round(n))
	return "%s %s" % (text.replace(".", ","), unitate)


def _prezent(dispozitiv):
	return os.path.exists(_bloc(dispozitiv))


def _feluri(p):
	return bool(getattr(p, "usb", False) or getattr(p, "sata", False)), bool(getattr(p, "sd", False))


def _partitiiAle(hm, sarite=None):
	"""Stick/disk/card partitions known to the manager (listed or still awaiting name): {device: p}.
	`sarite` (dict, optional) receives {device: reason} for partitions with disk names left aside."""
	H = _H()
	rez = {}
	for p in list(hm.partitions) + list(hm.pending.values()):
		dev = getattr(p, "device", None)
		if not dev or not dispozitivBun(dev):
			continue
		if getattr(p, "is_cdrom", False) or getattr(p, "has_partitions", False):
			continue
		motiv = ""
		mediu, sd = _feluri(p)
		if not getattr(p, "is_hotplug", False):
			motiv = MOTIV_FARA_HOTPLUG
		elif not (mediu or sd):
			motiv = "nici USB, nici SATA, nici card SD (physdev %s)" % getattr(p, "physdev", "?")
		elif H.isBootSlot(dev):
			motiv = "loc de pornire al unei imagini"
		if motiv:
			if sarite is not None and dev not in rez:
				sarite.setdefault(dev, motiv)
			continue
		rez.setdefault(dev, p)
		if sarite is not None:
			sarite.pop(dev, None)
	return rez


# ------------------------------------------------------------------ mounted disks that the manager does not know 0.7.7
# (DRG, darog69, Vu+ Duo4K, forum 789 #2619): page /mount-disks said "no disk" even though the hard disk was in /media/hdd
# and the stick in /media/usb. The list comes from the disk manager, which at boot could remove a partition from the lists
# when its preparation timed out (Harddisk.retryLater resumes it now). So that the page and screen no longer say "no
# disk" when a disk is mounted: the list also takes disks mounted in /media or /run/media that the manager does not know
# (from /proc/mounts and /sys), and the interface puts them back into the manager itself (reparaNecunoscute, without
# any press); in the log, a row for each skipped disk, with the reason (once per disk and reason).

PAUZA_REPARARE_S = 60
# 16.11 (DRG2, darog69 789 #2882, Vu+ Duo4K): a partition the manager keeps without is_hotplug (fixed partition) has no
# location choices; if mounted in /media or /run/media and on USB/SATA/card, it still appears in the list (as unknown disk), no
# longer silently skipped. Those skipped for other reasons (boot location, neither USB nor SATA) remain skipped.
MOTIV_FARA_HOTPLUG = "nu vine din lista de discuri conectate (is_hotplug)"
_jurnalizate = set()
_reparate = {}


def _jurnalOData(dispozitiv, motiv):
	if (dispozitiv, motiv) in _jurnalizate:
		return
	_jurnalizate.add((dispozitiv, motiv))
	_jurnal("%s: %s" % (dispozitiv, motiv))


def _felFizic(dispozitiv):
	"""(usb, sata, sd, physdev) after disk /sys path, like HarddiskManager.addHotplugPartition."""
	H = _H()
	try:
		# Harddisk path (same os.path on receiver; tests give it a fake filesystem).
		physdev = getattr(H, "path", os.path).realpath("/sys/block/" + discul(dispozitiv) + "/device")[4:]
	except (OSError, ValueError):
		physdev = ""
	usb = "/usb" in physdev
	sata = not usb and H.isSataPhysdev(physdev)
	sd = not usb and not sata and H.isSdCard(dispozitiv)
	return usb, sata, sd, physdev


def _montateNecunoscute(cunoscute, hm):
	"""{device: [locations]}: stick/disk/card partitions mounted in /media or /run/media that the manager doesn't
	have (neither in partitions nor in pending). Not the image boot disk, not a boot location, not internal memory."""
	H = _H()
	locuri = {}
	for sursa, loc in H.readMounts():
		if not sursa.startswith("/dev/"):
			continue
		dev = sursa[len("/dev/"):]
		if not dispozitivBun(dev) or dev in cunoscute:
			continue
		if not (loc.startswith(MEDIA) or loc.startswith(H.SYSTEM_MOUNT_BASE)):
			continue
		if loc not in locuri.setdefault(dev, []):
			locuri[dev].append(loc)
	# stable names made as links (when bind mount failed): /media/hdd -> /run/media/hdd-sda1.
	esteAlias = getattr(H, "isAliasOf", None)
	try:
		nume_media = sorted(getattr(H, "listdir", os.listdir)(MEDIA)) if esteAlias is not None else []
	except OSError:
		nume_media = []
	for dev, l in locuri.items():
		for nume in nume_media:
			alias = MEDIA + nume
			try:
				if alias not in l and any(esteAlias(alias, x) for x in list(l)):
					l.append(alias)
			except Exception as e:
				_jurnalOData(alias, "legatura necitita: %r" % (e,))
	rez = {}
	for dev, l in sorted(locuri.items()):
		if discul(dev) == getattr(hm, "system_disk", None) or H.isBootSlot(dev):
			continue
		usb, sata, sd, physdev = _felFizic(dev)
		if not (usb or sata or sd):
			_jurnalOData(dev, "montat in %s, dar nu e stick, disc USB/SATA sau card SD (physdev %s)" % (", ".join(l), physdev or "?"))
			continue
		_jurnalOData(dev, "montat in %s, dar managerul de discuri nu-l are in liste" % ", ".join(l))
		rez[dev] = sorted(l, key=_ordineLoc)
	return rez


def _ordineLoc(loc):
	"""Location shown first: a stable name from /media (hdd, usb, usb2.., mmc; recordings go there), then others from
	/media, then /run/media; for the same type, real mount before link. Previously order was alphabetical, and for a stick
	lost by manager and mounted on /media/hdd, the shown location was the label link (/media/HDSATELIT), not /media/hdd."""
	H = _H()
	nume = loc[len(MEDIA):].rstrip("/") if loc.startswith(MEDIA) else ""
	try:
		# Harddisk path (same os.path on receiver; tests give it a fake filesystem).
		legatura = getattr(H, "path", os.path).islink(loc)
	except OSError:
		legatura = False
	return (not loc.startswith(MEDIA), nume not in getattr(H, "BIND_NAMES", ()), legatura, loc)


def reparaNecunoscute(randuri, hm=None, acum=None):
	"""On interface thread, after lista(): mounted disks the manager doesn't know ("unknown" rows) re-enter
	its list, like on stick insertion, without file search window; at most once per minute for the same
	disk. Returns re-inserted devices."""
	hm = _hm(hm)
	acum = time.monotonic() if acum is None else acum
	puse = []
	for r in randuri or []:
		if r.get("diagnostic", {}).get("suspect"):
			continue
		dev = r.get("dispozitiv")
		if r.get("pornire"):
			# boot disk exited from manager: mounted again on the boot path (Harddisk.addSystemDisk).
			if not r.get("nemontat") or not dispozitivBun(dev) or inLucru():
				continue
			if dev in _reparate and acum - _reparate[dev] < PAUZA_REPARARE_S:
				continue
			_reparate[dev] = acum
			try:
				if _monteazaPornirea(hm, dev):
					puse.append(dev)
			except Exception as e:
				_jurnal("%s: montarea discului de pornire: %r" % (dev, e))
			continue
		if not r.get("necunoscut") or not dispozitivBun(dev) or inLucru():
			continue
		if dev in _reparate and acum - _reparate[dev] < PAUZA_REPARARE_S:
			continue
		_reparate[dev] = acum
		try:
			if dev in hm.pending or any(getattr(p, "device", None) == dev for p in hm.partitions):
				continue
			hm.addHotplugPartition(dev)
			p = hm.pending.get(dev)
			if p is None:
				_jurnal("%s: managerul de discuri nu l-a primit inapoi" % dev)
				continue
			p.notify_mount = False
			hm.scheduleMount(dev, 500)
			_jurnal("%s: pus din nou in lista managerului de discuri" % dev)
			puse.append(dev)
		except Exception as e:
			_jurnal("%s: punerea inapoi in lista: %r" % (dev, e))
	return puse


# ------------------------------------------------------------------ boot disk 0.7.8
# (MDP; Vu+ 4K started from a kexec location on a USB disk, same for any location on disk with rootsubdir): the disk from
# which the image boots is mounted a second time, whole, on a name in /media (Harddisk.addSystemDisk), and the manager keeps
# it as SystemDiskPartition, with is_hotplug. The list took it as a stick, with location choices and Unmount: a chosen
# location removed it from the manager (umount -l /media/hdd), and the manager did not receive it back (system disk is on
# its blacklist), so the disk remained unmounted until interface reboot and recordings had nowhere to go. Now its row is
# read-only (name Boot disk, location, where recordings are saved), location and unmounting are refused in web too,
# and when it is not mounted on any name in /media (first mount failed) it mounts itself back, on the path from boot.

def _partitiaPornirii(hm):
	"""Partition of the disk the image boots from (Harddisk: system_partition, from HdsStocare.discRadacina) or None."""
	dev = getattr(hm, "system_partition", None)
	return dev if dispozitivBun(dev) else None


def estePornirea(dispozitiv, hm=None, p=None):
	"""Partition is of the disk the image boots from: manager partition signature (SystemDiskPartition) or name
	kept by manager, even when partition exited lists."""
	if p is not None and getattr(p, "system_disk", False):
		return True
	hm = _hm(hm)
	if not dispozitivBun(dispozitiv):
		return False
	return dispozitiv == _partitiaPornirii(hm) or discul(dispozitiv) == getattr(hm, "system_disk", None)


def _pornireInLucru(hm, dispozitiv):
	"""Boot disk mounting is started (mount command or its plan in manager queue, or, for ZGEMMA stick,
	the reserve waiting for boot disks: manager's "system:<partition>" timer, HDD0312A)."""
	if dispozitiv in (getattr(hm, "busy", None) or {}):
		return True
	if ("sistem:%s" % dispozitiv) in (getattr(hm, "mount_timers", None) or {}):
		return True
	return any(t and t[0] == ("sistem", dispozitiv) for t in list(getattr(hm, "_mount_plan_queue", None) or []))


def _randPornire(H, dispozitiv, p, listat, hm=None):
	"""Boot disk row: no choices and no unmount. `p` None: partition not in manager (unmounted)."""
	loc = (getattr(p, "mountpoint", "") or "") if listat else ""
	rand = {"dispozitiv": dispozitiv, "nume": "%s (%s)" % (_("Discul de pornire"), dispozitiv),
		"eticheta": H.deviceLabel(dispozitiv), "marime": _marime(dispozitiv), "sistem": H.deviceFsType(dispozitiv),
		"stare": "montat" if listat else "se_monteaza", "loc": loc,
		"locuri": [m for m in H.findMountpoints(dispozitiv) if m.startswith(MEDIA)], "ales": "", "alegeri": [],
		"sd": False, "poate_demonta": False, "poate_monta": False, "pornire": True}
	if getattr(p, "date_imagine", None) or getattr(hm, "system_root_data", False):
		rand["date_imagine"] = True
		if not listat and not _pornireInLucru(hm, dispozitiv):
			rand["stare"] = "nefolosit"
	if p is None:
		rand["nemontat"] = True
	return rand


def _monteazaPornirea(hm, dispozitiv):
	"""On interface thread: boot disk, exited from manager, is mounted again on boot path
	(Harddisk.addSystemDisk: its name from /media, after mount it enters manager as Boot Disk)."""
	if dispozitiv in hm.pending or any(getattr(p, "device", None) == dispozitiv for p in hm.partitions):
		return False
	if _pornireInLucru(hm, dispozitiv):
		return False
	if getattr(hm, "system_root_data", False) and getattr(hm, "system_data_status", "") == "nefolosit":
		return False
	radacina = hm.externalRoot()
	if not radacina or radacina.get("partitie") != dispozitiv:
		_jurnalOData(dispozitiv, "discul de pornire nemontat, dar nu stiu de unde porneste imaginea")
		return False
	if hm.addSystemDisk(radacina) is False:
		return False
	_jurnal("%s: discul de pornire nu era montat in /media; il montez la loc" % dispozitiv)
	return True


def _locInregistrari():
	"""Recording location from settings (config.usage.default_path), on interface thread; empty string when unreadable."""
	try:
		from Components.config import config
		return config.usage.default_path.value or ""
	except Exception:
		return ""


def _peLoc(cale, rand):
	"""`cale` (/hdd/movie/ or /media/hdd/movie/) stays on one of the locations in /media of the row."""
	t = (cale or "").rstrip("/")
	if t == "/hdd" or t.startswith("/hdd/"):
		t = HDD + t[len("/hdd"):]
	for loc in [rand.get("loc") or ""] + list(rand.get("locuri") or []):
		loc = loc.rstrip("/")
		if loc.startswith(MEDIA) and (t == loc or t.startswith(loc + "/")):
			return True
	return False


def textPornire():
	"""Why boot disk has no choices (its note and refusal of location/unmount)."""
	return _("Imaginea pornește de pe acest disc, de aceea rămâne montat cât merge receptorul: nu se demontează și "
		"nu i se schimbă locul de aici.")


def notaRand(rand, locInregistrari=None):
	"""Row note, on interface thread (screen and web page): for boot disk, why it has no choices and, when applicable,
	that recordings are saved on it; otherwise empty string."""
	if (rand or {}).get("diagnostic"):
		return _recuperare().textDiagnostic(rand["diagnostic"])
	if not (rand or {}).get("pornire"):
		return ""
	text = textPornire()
	if rand.get("date_imagine"):
		return text + " " + _("Dosarul de lucru este în imaginea de pe USB. Nu este loc pentru înregistrări sau copii de siguranță; datele lui nu se păstrează la reinstalare.")
	cale = (locInregistrari or _locInregistrari)()
	if cale and rand.get("stare") == "montat" and _peLoc(cale, rand):
		text += " " + _("Înregistrările se salvează pe el, în %s.") % cale
	return text


def _numele(p, dispozitiv, eticheta):
	try:
		from Components.HdsLocInregistrari import numeDispozitiv
		return numeDispozitiv(getattr(p, "description", ""), dispozitiv, getattr(p, "removable", None), eticheta)
	except Exception:
		return "%s (%s)" % (eticheta or _("USB Stick"), dispozitiv)


def lista(hm=None):
	"""Screen rows (on a thread: reads /dev, /sys and /proc/mounts). Each: device, name, label, size, system, status
	(mounted / se_monteaza / unmounted), location (/media/<name> now), chosen (remembered name, empty =
	Automatic), choices [[value, text]], sd, poate_demonta, poate_monta."""
	hm = _hm(hm)
	H = _H()
	for dev in list(_demontate):
		if not _prezent(dev):
			_demontate.pop(dev, None)
	rez = []
	sarite = {}
	partitii = _partitiiAle(hm, sarite)
	for dev, motiv in sorted(sarite.items()):
		_jurnalOData(dev, "sarit din lista: %s" % motiv)
	pornire = _partitiaPornirii(hm)
	if pornire:
		_demontate.pop(pornire, None)
	for dev, p in sorted(partitii.items()):
		if dev in _demontate:
			continue
		listat = p in hm.partitions
		if estePornirea(dev, hm, p):
			rez.append(_randPornire(H, dev, p, listat, hm))
			continue
		eticheta = H.deviceLabel(dev)
		mediu, sd = _feluri(p)
		loc = (getattr(p, "mountpoint", "") or "") if listat else ""
		info = hm.mediaNameInfo(dev) if mediu else {"valoare": "", "alegeri": []}
		alegeri = []
		for valoare, text in info.get("alegeri") or []:
			alegeri.append([valoare, _("Automat") if not valoare else text])
		rez.append({"dispozitiv": dev, "nume": _numele(p, dev, eticheta), "eticheta": eticheta, "marime": _marime(dev),
			"sistem": H.deviceFsType(dev), "stare": "montat" if listat else "se_monteaza", "loc": loc,
			"oferta": info.get("oferta", ""), "locuri": [m for m in H.findMountpoints(dev)], "ales": info.get("valoare", ""), "alegeri": alegeri, "sd": sd,
			"poate_demonta": listat, "poate_monta": False, "schimb_hdd": mediu and listat and loc.rstrip("/") != HDD})
	if pornire and pornire not in partitii and _prezent(pornire):
		# left aside by _partitiiAle (e.g., on SD card) or exited from manager (first mount failed, or removed from
		# lists): in the second case reparaNecunoscute mounts it back.
		p = next((x for x in hm.partitions if getattr(x, "device", None) == pornire), None) or hm.pending.get(pornire)
		rand = _randPornire(H, pornire, p, p is not None and p in hm.partitions, hm)
		if p is None and _pornireInLucru(hm, pornire):
			rand.pop("nemontat", None)
		rez.append(rand)
	for dev, d in sorted(_demontate.items()):
		rez.append({"dispozitiv": dev, "nume": d["nume"], "eticheta": d["eticheta"], "marime": _marime(dev),
			"sistem": H.deviceFsType(dev), "stare": "demontat", "loc": "", "locuri": H.findMountpoints(dev),
			"ales": "", "alegeri": [], "sd": d["sd"], "poate_demonta": False, "poate_monta": not d["sd"]})
	try:
		sarite_de_tot = set(d for d, motiv in sarite.items() if motiv != MOTIV_FARA_HOTPLUG)
		necunoscute = _montateNecunoscute(set(partitii) | set(_demontate) | sarite_de_tot, hm)
	except Exception as e:
		_jurnal("discurile montate necunoscute: %r" % (e,))
		necunoscute = {}
	for dev, locuri in necunoscute.items():
		eticheta = H.deviceLabel(dev)
		sd = _felFizic(dev)[2]
		loc = next((x for x in locuri if x.startswith(MEDIA)), locuri[0])
		rez.append({"dispozitiv": dev, "nume": _numele(None, dev, eticheta), "eticheta": eticheta, "marime": _marime(dev),
			"sistem": H.deviceFsType(dev), "stare": "montat", "loc": loc, "locuri": locuri, "ales": "", "alegeri": [],
			"sd": sd, "poate_demonta": False, "poate_monta": False, "necunoscut": True})
	# A FAT rejected on mount can be missing from partitions and pending. Remains
	# visible for diagnostic/recovery, without automatically re-entering on mount.
	try:
		blocuri = os.listdir(SYS_BLOCK)
	except OSError:
		blocuri = []
	cunoscute = {r["dispozitiv"] for r in rez}
	for dev in sorted(blocuri):
		if dev in cunoscute or not dispozitivBun(dev) or estePornirea(dev, hm) or H.isBootSlot(dev):
			continue
		if not os.path.exists(_bloc(dev) + "/partition"):
			continue
		if not any(_felFizic(dev)[:3]):
			continue
		eticheta = H.deviceLabel(dev)
		rez.append({"dispozitiv": dev, "nume": _numele(None, dev, eticheta), "eticheta": eticheta, "marime": _marime(dev),
			"sistem": H.deviceFsType(dev), "stare": "demontat", "loc": "", "locuri": [], "ales": "", "alegeri": [],
			"sd": _felFizic(dev)[2], "poate_demonta": False, "poate_monta": False})
	_sfatDiscPrincipal(rez, hm, H)
	for row in rez:
		row["loc_afisat"] = getattr(H, "storagePathName", lambda p, d: p)(row.get("loc", ""), row.get("dispozitiv"))
		if not row.get("pornire"):
			d = _diagnosticDisc(row["dispozitiv"])
			if d:
				row["diagnostic"] = d
				if d["suspect"]:
					row.update(alegeri=[], poate_monta=False, schimb_hdd=False)
			row["poate_recupera"] = True
	for row in rez:
		row["destinatii_recuperare"] = [[r["dispozitiv"], r["nume"]] for r in rez if r.get("loc") and
			not r.get("pornire") and not r.get("diagnostic", {}).get("suspect") and discul(r["dispozitiv"]) != discul(row["dispozitiv"])]
	return rez


def _sfatDiscPrincipal(rez, hm, H):
	"""0.8.0 (SBD1, coordinator decision 24.11): when /media/hdd is held by an SD card and a real disk is connected on
	another name, the disk row says it can make it the main disk (choose /media/hdd); nothing moves by itself. 0.8.0
	(HDD0312A): same when /media/hdd is held by the stick from which a ZGEMMA boots (Harddisk.system_fallback, reserve
	until the user puts another disk): the disk row put later says that at the next reboot it takes /media/hdd itself
	(sfat_hdd = "boot"); not even then does anything move now."""
	try:
		cine = getattr(hm, "mediaPlaceOwner", None)
		proprietar = cine(HDD) if cine is not None else None
		if not proprietar:
			return
		rezerva = getattr(hm, "system_fallback", False) and proprietar == _partitiaPornirii(hm)
		if not rezerva and not H.isCardPartition(proprietar):
			return
		candidati = []
		for row in rez:
			dev = row.get("dispozitiv")
			p = next((x for x in hm.partitions if getattr(x, "device", None) == dev), None)
			if row.get("pornire") or row.get("stare") != "montat" or row.get("sd") or dev == proprietar or p is None:
				continue
			if (row.get("loc") or "").rstrip("/") == HDD:
				continue
			if rezerva:
				# only where true: the disk has no other manually chosen name, is not a card (the card leaves /media/hdd to the disk),
				# and is not waiting for another owner stored in hds-disc-hdd (hddOwnerWaits)
				if (row.get("ales") or "") not in ("", "hdd") or H.isCardPartition(dev):
					continue
				asteapta = getattr(hm, "hddOwnerWaits", None)
				uuid = getattr(H, "deviceUuid", lambda d: None)(dev)
				if asteapta is not None and uuid and asteapta(uuid):
					continue
				candidati.append((not uuid or uuid != getattr(hm, "hdd_uuid", ""), bool(getattr(p, "removable", True)), dev, row))
			# text only, does not move anything: also for USB disks that claim to be removable; only when hdd can be chosen
			elif any(c and c[0] == "hdd" for c in row.get("alegeri") or []):
				row["sfat_hdd"] = True
		if candidati:
			# at reboot /media/hdd is taken by one alone, in manager order (Harddisk.pendingOrder: partition stored in hds-disc-hdd
			# first, then fixed disk before removable, then by name): only on that one is it written that it will switch itself
			min(candidati, key=lambda c: (c[0], c[1], c[2]))[3]["sfat_hdd"] = "pornire"
	except Exception as e:
		_jurnal("sfatul discului principal: %r" % (e,))


def textStare(rand):
	"""The status of a row, in words."""
	if rand["stare"] == "nefolosit":
		return _("Dosarul de lucru al imaginii nu este folosit în /media/hdd.")
	if rand["stare"] == "demontat":
		if rand.get("sd"):
			return _("Demontat. Poți scoate cardul; ca să-l montezi la loc, scoate-l și pune-l din nou.")
		return _("Demontat. Poți scoate discul în siguranță.")
	if rand["stare"] == "se_monteaza":
		return _("Se montează...")
	text = _("Montat în %s") % rand["loc"] if rand.get("loc") else _("Montat")
	if rand.get("sfat_hdd") == "pornire":
		text += " " + _("Acum /media/hdd e pe stickul de pe care pornește imaginea. După următoarea repornire a receptorului, /media/hdd trece singur pe acest disc.")
	elif rand.get("sfat_hdd"):
		text += " " + _("Cardul ține acum /media/hdd. Dacă vrei înregistrările pe acest disc, alege pentru el /media/hdd; se schimbă la repornirea receptorului.")
	return text


# ------------------------------------------------------------------ who uses the disk

def textStareAfisat(rand):
	text = textStare(rand)
	return text.replace(rand["loc"], rand.get("loc_afisat", rand["loc"])) if rand.get("loc") else text


def motivRefuz(dispozitiv, fel, hm=None, folosire=None):
	"""Refusal text, or "" when possible. On the interface thread (recordings and timeshift enigma2). `folosire`:
	[(key, text)] from HdsDiscuri.usage, read on thread (only at unmount)."""
	hm = _hm(hm)
	if fel == MONTARE:
		return ""
	try:
		ocupat = hm.mediaNameBusy(dispozitiv)
	except Exception as e:
		_jurnal("mediaNameBusy %s: %r" % (dispozitiv, e))
		ocupat = False
	if ocupat:
		return _("O înregistrare sau timeshift-ul scrie acum pe acest disc. Încearcă după ce se termină.")
	for cheie, text in folosire or []:
		if cheie in ("swap", "inregistrare", "timeshift"):
			return text
	return ""


def _citesteFolosire(dispozitiv, inregistrari):
	from Components import HdsDiscuri
	return HdsDiscuri.folosire(discul(dispozitiv), inregistrari)


def _opresteSwap(dispozitiv):
	from Components import HdsSwap
	return HdsSwap.opresteSwapDisc(dispozitiv)


def _inregistrari():
	try:
		from Components import HdsDiscuri
		return HdsDiscuri.stareInregistrari()
	except Exception:
		return {}


# ------------------------------------------------------------------ disk work (on thread)

def _ruleaza(argumente, termen=TERMEN_UMOUNT_S):
	"""(code, output) without shell; HDS_PROBA_MOUNT=1 (probes) only writes the command."""
	if os.environ.get("HDS_PROBA_MOUNT"):
		_jurnal("PROBA: %s" % " ".join(argumente))
		return 0, ""
	try:
		p = subprocess.run(list(argumente), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=termen)
		return p.returncode, p.stdout.decode("utf-8", "replace").strip()
	except (OSError, ValueError, subprocess.SubprocessError) as e:
		return 1, str(e)


def demonteazaPeFir(dispozitiv, ruleaza=None, montari=None):
	"""sync, then umount on each partition location: first the name from /media (bind mounts), then the system
	mount from /run/media; deepest first. -> {"good", "unmounted", "exit"}. Without -l: an open file stops unmounting."""
	ruleaza = ruleaza or _ruleaza
	if montari is None:
		montari = _H().findMountpoints(dispozitiv)
	ruleaza(("sync",))
	demontate = []
	for loc in sorted(montari, key=lambda x: (not x.startswith(MEDIA), -len(x))):
		if loc in ("/", ""):
			continue
		cod, iesire = ruleaza(("umount", loc))
		if cod != 0:
			_jurnal("umount %s: %s %s" % (loc, cod, iesire))
			return {"bun": False, "demontate": demontate, "iesire": iesire}
		demontate.append(loc)
	return {"bun": True, "demontate": demontate, "iesire": ""}


# ------------------------------------------------------------------ after disk: recording paths and TV guide

def mutaCaile(vechi, nou, muta=None, ghid=None):
	"""Recording folders, schedules and TV guide location follow the disk, from `vechi` to `nou` (/media/...).
	/hdd is link to /media/hdd: when the disk leaves /media/hdd, the /hdd/... paths also follow it."""
	if not vechi or not nou or vechi.rstrip("/") == nou.rstrip("/"):
		return []
	if muta is None:
		from Components.HdsLocInregistrari import mutaCaiMedia as muta
	schimbate = []
	try:
		schimbate += muta(vechi, nou)
		if vechi.rstrip("/") == HDD:
			schimbate += muta("/hdd", nou)
	except Exception as e:
		_jurnal("caile %s -> %s: %r" % (vechi, nou, e))
	if (ghid or _mutaGhidul)(vechi.rstrip("/"), nou.rstrip("/")):
		schimbate.append("ghid")
	return schimbate


def _mutaGhidul(vechi, nou):
	try:
		from Components.config import config
		from Components import HdsEpgSalvare
		el = getattr(config.misc, "hds_epg_loc", None)
		if el is None or el.value != vechi:
			return False
		el.setChoices(HdsEpgSalvare.alegeri(nou), default=HdsEpgSalvare.INTERN)
		el.value = nou
		el.save()
		return True
	except Exception as e:
		_jurnal("ghidul %s -> %s: %r" % (vechi, nou, e))
		return False


# ------------------------------------------------------------------ job (one at a time)

def stareLucru():
	l = _stare["lucru"]
	if l is not None and l["stare"] != IN_LUCRU and time.time() - (l.get("sfarsit") or 0) > VARSTA_LUCRU_S:
		_stare["lucru"] = l = None
	return l


def inLucru():
	l = _stare["lucru"]
	return l is not None and l["stare"] == IN_LUCRU


def _termina(l, bun, mesaj):
	if _stare["lucru"] is not l:
		return
	l.update(stare=GATA if bun else EROARE, mesaj=mesaj, sfarsit=time.time())
	_jurnal("%s %s: %s" % (l["fel"], l["dispozitiv"], mesaj))
	ceas = _stare.get("ceas")
	if ceas is not None:
		ceas.stop()


def _ceasNou(functie):
	from enigma import eTimer
	t = eTimer()
	t.callback.append(functie)
	return t


def porneste(fel, dispozitiv, nume=None, hm=None, cere=None, ceas=None, oferta=None):
	"""Starts the task (on the interface thread). -> (good, message): good=False with the reason when it does not start.
	Status is read with stareLucru() (screen and page track it)."""
	hm = _hm(hm)
	if fel == OPRESTE_RECUPERARE:
		l = stareLucru()
		if l and l["fel"] == RECUPERARE and l["dispozitiv"] == dispozitiv and l["stare"] == IN_LUCRU:
			l["oprire"].set()
			return True, _("Oprirea recuperării a fost cerută. Starea rămâne pe destinație.")
		return False, _("Nu rulează o recuperare pentru acest disc.")
	if fel in (RECUPERARE, COPIE_INTEGRALA):
		return _pornesteRecuperare(dispozitiv, nume, hm, fel == COPIE_INTEGRALA)
	if fel == SCHIMB_HDD:
		return _pornesteSchimb(dispozitiv, hm)
	if fel not in FELURI or not dispozitivBun(dispozitiv):
		return False, _("Discul ales nu mai este conectat. Alege din nou.")
	if fel in (LOC, DEMONTARE) and estePornirea(dispozitiv, hm, _partitiiAle(hm).get(dispozitiv)):
		# 0.7.8 (MDP): also from web; boot disk remains mounted (see boot disk section)
		return False, textPornire()
	if inLucru():
		return False, _("Se lucrează deja la un disc. Așteaptă să se termine.")
	if fel == MONTARE:
		if dispozitiv not in _demontate:
			return False, _("Discul ales nu mai este conectat. Alege din nou.")
	elif dispozitiv not in _partitiiAle(hm):
		return False, _("Discul ales nu mai este conectat. Alege din nou.")
	if fel == LOC and not isinstance(nume, str):
		return False, _("Alege un nume din listă.")
	motiv = motivRefuz(dispozitiv, LOC if fel == LOC else fel, hm)
	if motiv:
		return False, motiv
	if cere is None:
		from Components.HdsStocareDisc import cere
	_stare["gen"] += 1
	l = {"fel": fel, "dispozitiv": dispozitiv, "nume": nume, "oferta": oferta, "stare": IN_LUCRU, "mesaj": _("Se lucrează..."),
		"timp": time.time(), "sfarsit": None, "gen": _stare["gen"], "pas": "fir", "pana": 0, "vechi": ""}
	_stare["lucru"] = l
	cheie = ("montare-discuri", l["gen"])
	if fel == LOC:
		pana = time.monotonic() + TERMEN_FIR_S
		optiuni = {"oferta": oferta} if oferta is not None else {}
		functie = lambda: hm.setMediaName(dispozitiv, nume, valid=lambda: time.monotonic() < pana, **optiuni)
	elif fel == DEMONTARE:
		inregistrari = _inregistrari()
		def functie():
			# on thread: nothing from enigma2 (mediaNameBusy was asked above, on the interface thread)
			folosire = _citesteFolosire(dispozitiv, inregistrari)
			refuz = next((text for cheie, text in folosire if cheie in ("inregistrare", "timeshift")), "")
			if refuz:
				return {"refuz": refuz}
			if any(cheie == "swap" for cheie, _text in folosire):
				# SPK0912S (09.12.2026, GI S 8120: stick removed with swap running on it = Kernel panic): "Unmount" first stops
				# the swap on disk (swapoff while stick is still in receiver), then unmounts; if it cannot be stopped, the refusal
				# from before, with the reason
				oprit = _opresteSwap(dispozitiv)
				if not oprit.get("bun"):
					return {"refuz": oprit.get("text") or next(text for cheie, text in folosire if cheie == "swap")}
			rez = demonteazaPeFir(dispozitiv)
			rez["diagnostic"] = _diagnosticDisc(dispozitiv)
			return rez
	else:
		functie = lambda: None
	if fel in (LOC, MONTARE):
		initiala = functie
		def functie():
			d = _diagnosticDisc(dispozitiv)
			if d and d["suspect"]:
				return {"refuz_structuri": _recuperare().textDiagnostic(d)}
			return initiala()
	l["cheie"] = cheie
	l["cere"] = cere
	# SPK0912S: at unmount, swapoff moves back to memory what was on the stick (can take time from a slow stick)
	cere(cheie, functie, termen=TERMEN_DEMONTARE_S if fel == DEMONTARE else TERMEN_FIR_S, varsta=VARSTA_LUCRU_S)
	if ceas is None:
		ceas = _ceasNou(lambda: pas(hm))
	_stare["ceas"] = ceas
	ceas.start(PAS_MS, False)
	return True, l["mesaj"]


def pas(hm=None, stare=None, acum=None):
	"""A step of the task, on the interface thread (its eTimer starts, or the probes)."""
	hm = _hm(hm)
	if getattr(hm, "_hds_schimb", None) is not None:
		_pasSchimb(hm)
		return
	l = _stare["lucru"]
	if l is None or l["stare"] != IN_LUCRU:
		ceas = _stare.get("ceas")
		if ceas is not None:
			ceas.stop()
		return
	acum = time.monotonic() if acum is None else acum
	if l["pas"] == "fir":
		if stare is None:
			from Components.HdsStocareDisc import stare
		rez = stare(l["cheie"])
		if rez is None or rez["stare"] == "asteapta":
			return
		if rez["stare"] != "gata":
			_termina(l, False, _("Discul nu răspunde la timp. Încearcă din nou."))
			return
		_dupaFir(l, rez["valoare"], hm, acum)
	elif l["pas"] == "identitate":
		if stare is None:
			from Components.HdsStocareDisc import stare
		rez = stare(l["cheie_identitate"])
		if rez is None or rez["stare"] == "asteapta":
			return
		v = rez.get("valoare") or {}
		p = v.get("partitie")
		if rez["stare"] != "gata" or not v.get("bun") or not any(x is p for x in list(hm.partitions) + list(hm.pending.values())) or not hm.mediaNameOfferValid(l["dispozitiv"], l["oferta"], connection=l["dupa_identitate"] == "loc", readUuid=False):
			_termina(l, False, _("Discul s-a schimbat sau oferta a expirat. Actualizează lista discurilor și alege din nou."))
			return
		if l["dupa_identitate"] == "loc":
			l["identitate_loc"] = True
			_dupaFir(l, l.pop("rezultat_loc"), hm, acum)
		else:
			_incheieNumele(l, hm, acum)
	elif l["pas"] == "nume":
		_asteaptaNumele(l, hm, acum)


def _partitiaListata(hm, dispozitiv):
	return next((p for p in hm.partitions if getattr(p, "device", None) == dispozitiv and getattr(p, "is_hotplug", False)), None)


def _reintra(hm, dispozitiv, p):
	"""The disk exits and enters the Harddisk list again, like when removing and inserting a stick: old names from /media
	are removed (links and bind mounts; system mount from /run/media remains), and the mount plan gives it the chosen name
	(Harddisk.freeMediaName takes the chosen one first)."""
	physdev = getattr(p, "physdev", None) if p is not None else None
	hm.removeHotplugPartition(dispozitiv)
	hm.addHotplugPartition(dispozitiv, physdev or None)
	hm.scheduleMount(dispozitiv, INTARZIERE_MONTARE_MS)


def _dupaFir(l, valoare, hm, acum):
	dispozitiv = l["dispozitiv"]
	if isinstance(valoare, dict) and valoare.get("refuz_structuri"):
		_termina(l, False, valoare["refuz_structuri"])
		return
	if l["fel"] == LOC:
		valoare = valoare or {}
		if not valoare.get("result"):
			_termina(l, False, valoare.get("message") or _("Numele nu se poate schimba acum."))
			return
		if l.get("oferta") is not None and not l.pop("identitate_loc", False):
			l["rezultat_loc"] = valoare
			_cereIdentitate(l, hm, "loc")
			return
		if valoare.get("dupa_repornire"):
			# 0.8.0 (SBD1): the location is held by the card or boot disk; the name changes at the next boot. Paths
			# (recordings, timers, guide) do not move now (chosen name is still the card's): Harddisk.applyPendingPaths
			# moves them after reboot, when the disk receives the name
			_termina(l, True, valoare.get("message") or "")
			return
		p = _partitiaListata(hm, dispozitiv)
		if p is None:
			# still mounting: takes the chosen name at the mount announcement
			_termina(l, True, _("Locul a fost salvat. Discul îl primește când termină de montat."))
			return
		if motivRefuz(dispozitiv, LOC, hm):
			_termina(l, True, _("Locul a fost salvat. Se folosește la următoarea punere a discului (acum o "
				"înregistrare scrie pe el)."))
			return
		l["vechi"] = getattr(p, "mountpoint", "") or ""
		_reintra(hm, dispozitiv, p)
		l.update(pas="nume", pana=acum + TERMEN_NUME_S, mesaj=_("Se montează pe locul ales..."))
		return
	if l["fel"] == DEMONTARE:
		valoare = valoare or {}
		if valoare.get("refuz"):
			_termina(l, False, valoare["refuz"])
			return
		p = _partitiaListata(hm, dispozitiv) or _partitiiAle(hm).get(dispozitiv)
		if not valoare.get("bun"):
			# an open file: names that managed to unmount are put back
			if valoare.get("demontate") and not (valoare.get("diagnostic") or {}).get("suspect"):
				_reintra(hm, dispozitiv, p)
			_termina(l, False, _("Discul e folosit de un program și nu s-a putut demonta. Oprește redarea sau "
				"pluginul care îl folosește și încearcă din nou."))
			return
		H = _H()
		eticheta = H.deviceLabel(dispozitiv)
		_demontate[dispozitiv] = {"nume": _numele(p, dispozitiv, eticheta), "eticheta": eticheta,
			"sd": bool(getattr(p, "sd", False)), "physdev": getattr(p, "physdev", None), "loc": getattr(p, "mountpoint", "")}
		hm.removeHotplugPartition(dispozitiv)
		# a bind name unmounted leaves an empty folder in /media: without it, /hdd/movie would lead to internal memory
		for loc in valoare.get("demontate") or []:
			if loc.startswith(MEDIA):
				hm.removeEmptyDir(loc)
		mesaj = _("Discul a fost demontat. Îl poți scoate în siguranță.")
		if _ghidulPe(getattr(p, "mountpoint", "")):
			mesaj += " " + _("Ghidul TV se păstra pe el; până îl pui la loc, receptorul îl ține în memoria internă.")
		_termina(l, True, mesaj)
		return
	# MONTARE
	d = _demontate.pop(dispozitiv, None) or {}
	hm.addHotplugPartition(dispozitiv, d.get("physdev") or None)
	hm.scheduleMount(dispozitiv, 500)
	l.update(pas="nume", pana=acum + TERMEN_NUME_S, mesaj=_("Se montează..."))


def _ghidulPe(loc):
	try:
		from Components.config import config
		return bool(loc) and config.misc.hds_epg_loc.value.rstrip("/") == loc.rstrip("/")
	except Exception:
		return False


def _asteaptaNumele(l, hm, acum):
	dispozitiv = l["dispozitiv"]
	p = _partitiaListata(hm, dispozitiv)
	if p is None:
		if acum >= l["pana"]:
			_termina(l, False, _("Discul nu s-a montat la timp. Scoate-l și pune-l din nou."))
		return
	if l.get("oferta") is not None:
		_cereIdentitate(l, hm, "nume")
		return
	_incheieNumele(l, hm, acum)


def _cereIdentitate(l, hm, dupa):
	# Only the worker reads the UUID; a late photo does not authorize mounting.
	l.update(pas="identitate", dupa_identitate=dupa, cheie_identitate=("montare-identitate", l["gen"], dupa))
	def citeste():
		p = hm.mediaPartition(l["dispozitiv"])
		return {"bun": hm.mediaNameOfferValid(l["dispozitiv"], l["oferta"], connection=dupa == "loc"), "partitie": p}
	l["cere"](l["cheie_identitate"], citeste, termen=TERMEN_FIR_S, varsta=VARSTA_LUCRU_S)


def _incheieNumele(l, hm, acum):
	p = _partitiaListata(hm, l["dispozitiv"])
	if p is None:
		_termina(l, False, _("Discul ales nu mai este conectat. Alege din nou."))
		return
	nou = getattr(p, "mountpoint", "") or ""
	schimbate = mutaCaile(l["vechi"], nou) if l["vechi"] else []
	if l["fel"] == MONTARE:
		_termina(l, True, _("Discul a fost montat în %s.") % nou)
		return
	mesaj = _("Discul este acum în %s.") % nou
	if schimbate:
		mesaj += " " + _("Dosarele înregistrărilor și locul ghidului TV merg după el.")
	_termina(l, True, mesaj)


def textLucru(l=None):
	l = l if l is not None else stareLucru()
	return (l or {}).get("mesaj", "")

# ------------------------------------------------------------------ recoverable explicit hdd exchange

_HDD_JOURNAL = "/etc/enigma2/hds-hdd-transactie.json"
_schimb = None
_iesireSchimb = None
_caiNerecuperate = ()
_TERMEN_OPRIRE_S = 2.0
_REIA_SALVAREA_S = 5.0


class RefuzSchimb(Exception):
	pass


def _mutaHdd(cale, mutari):
	if isinstance(cale, (list, tuple)):
		return type(cale)(_mutaHdd(x, mutari) for x in cale)
	if isinstance(cale, str):
		for vechi, nou in sorted(mutari, key=lambda x: -len(x[0])):
			if cale == vechi or cale.startswith(vechi + "/"):
				return nou + cale[len(vechi):]
	return cale


def schimbPeCale(cale):
	l = _schimb
	locuri = l["locuri"] if l is not None else _caiNerecuperate
	return any(cale == x or cale.startswith(x + "/") for x in locuri)


class _HddIO:
	"""Only disk operations. No native objects are used by this adapter."""
	def __init__(self, H=None):
		self.H = H or _H()

	def citeste(self, cale):
		try:
			with open(cale, "rb") as f:
				return f.read()
		except FileNotFoundError:
			return None

	def scrie(self, cale, data):
		# The journal and its temporary copy may contain saved settings.
		vechi = os.stat(cale) if os.path.exists(cale) else None
		mod = vechi.st_mode & 0o7777 if vechi is not None else 0o600
		fd, nou = tempfile.mkstemp(prefix=".hds-hdd-", dir=os.path.dirname(cale))
		try:
			with os.fdopen(fd, "wb") as f:
				f.write(data)
				f.flush()
				os.fsync(f.fileno())
			os.chmod(nou, mod)
			if vechi is not None and hasattr(os, "chown"):
				os.chown(nou, vechi.st_uid, vechi.st_gid)
			os.replace(nou, cale)
			self.sincronizeaza(os.path.dirname(cale))
			if self.citeste(cale) != data:
				raise OSError("Write verification failed")
		finally:
			if os.path.exists(nou):
				os.unlink(nou)

	def sincronizeaza(self, dosar):
		if os.name == "posix":
			fd = os.open(dosar or ".", os.O_RDONLY)
			try:
				os.fsync(fd)
			finally:
				os.close(fd)

	def sterge(self, cale):
		if os.path.lexists(cale):
			os.unlink(cale)
		self.sincronizeaza(os.path.dirname(cale))

	def fel(self, cale):
		if any(m.rstrip("/") == cale for s, m in self.H.readMounts()):
			return "montare"
		if os.path.islink(cale):
			return "legatura"
		if os.path.isdir(cale):
			return "dosar" if os.listdir(cale) else "gol"
		return "fisier" if os.path.lexists(cale) else "liber"

	def proprietar(self, cale):
		if os.path.islink(cale) and not os.path.exists(cale):
			return ""
		real = os.path.realpath(cale)
		randuri = [(s, m.rstrip("/")) for s, m in self.H.readMounts() if real == m.rstrip("/") or real.startswith(m.rstrip("/") + "/")]
		if not randuri:
			return ""
		sursa, loc = max(randuri, key=lambda x: len(x[1]))
		return os.path.basename(os.path.realpath(sursa)) if sursa.startswith("/dev/") else ""

	def identitate(self, dev):
		return self.H.deviceUuid(dev) if _prezent(dev) else None

	def amprenta(self, cale):
		if self.fel(cale) == "liber":
			return None
		s = os.lstat(cale)
		if self.fel(cale) == "montare":
			s = os.stat(cale)
		return [self.fel(cale), s.st_dev, s.st_ino, self.proprietar(cale) if self.fel(cale) == "montare" else ""]

	def muta(self, sursa, tinta, fel):
		# Replayed after a crash: the move may already have completed.
		if fel == "montare":
			if self.fel(sursa) != "montare" and self.fel(tinta) == "montare":
				return
			if self.fel(tinta) not in ("liber", "gol"):
				raise OSError("Destination contains data")
			os.makedirs(tinta, exist_ok=True)
			cod, _iesire = _ruleaza(("mount", "--move", sursa, tinta))
			if cod or self.fel(sursa) == "montare" or self.fel(tinta) != "montare":
				raise OSError("Mount move refused")
		else:
			if not os.path.lexists(sursa) and os.path.lexists(tinta):
				return
			if self.fel(tinta) == "gol":
				os.rmdir(tinta)
			if os.path.lexists(tinta):
				raise OSError("Destination is occupied")
			os.rename(sursa, tinta)
		self.sincronizeaza(MEDIA.rstrip("/"))

	def legaturi(self, mutari, sarite):
		rez = []
		for nume in os.listdir(MEDIA):
			cale = MEDIA + nume
			if cale in sarite or not os.path.islink(cale):
				continue
			vechi = os.readlink(cale)
			absolut = os.path.normpath(os.path.join(MEDIA, vechi))
			nou = _mutaHdd(absolut, mutari)
			if nou != absolut:
				rez.append((cale, vechi, nou))
		return rez

	def temporarLegatura(self, cale):
		return os.path.join(os.path.dirname(cale), ".hds-schimb-alias-" + uuid.uuid4().hex)

	def leaga(self, cale, tinta, precedent=None, temporar=None):
		nou = temporar or self.temporarLegatura(cale)
		if os.path.lexists(nou):
			if not os.path.islink(nou) or os.readlink(nou) not in (tinta, precedent):
				raise OSError("Temporary link occupied")
			os.unlink(nou)
		try:
			os.symlink(tinta, nou)
			if precedent is not None and self.tinta(cale) != precedent:
				raise OSError("Alias changed outside transaction")
			os.replace(nou, cale)
			self.sincronizeaza(MEDIA.rstrip("/"))
		finally:
			if os.path.islink(nou):
				os.unlink(nou)

	def curataLegatura(self, cale, tinte, temporar=None):
		if temporar is None:
			return
		nou = temporar
		if os.path.lexists(nou):
			if not os.path.islink(nou) or os.readlink(nou) not in tinte:
				raise OSError("Temporary link changed outside transaction")
			os.unlink(nou)

	def tinta(self, cale):
		return os.readlink(cale) if os.path.islink(cale) else None

	def ancora(self, sursa, tinta):
		if self.fel(tinta) != "liber":
			raise OSError("Anchor occupied")
		os.mkdir(tinta)
		cod, _iesire = _ruleaza(("mount", "--bind", sursa, tinta))
		if cod or self.fel(tinta) != "montare":
			raise OSError("Anchor mount refused")

	def scoateGol(self, cale):
		if self.fel(cale) == "gol":
			os.rmdir(cale)

	def scoateAncora(self, cale):
		if self.fel(cale) == "montare":
			cod, _iesire = _ruleaza(("umount", cale))
			if cod or self.fel(cale) == "montare":
				raise OSError("Anchor unmount refused")
		if self.fel(cale) == "gol":
			os.rmdir(cale)


class TranzactieHdd:
	"""Write-ahead undo journal. Every mutation is replayable in reverse order."""
	def __init__(self, io=None, jurnal=None):
		self.io = io or _HddIO()
		self.jurnal = jurnal or _HDD_JOURNAL
		self.date = {"versiune": 1, "gata": False, "operatii": [], "fisiere": {}, "ancore": []}

	def retine(self):
		data = json.dumps(self.date, ensure_ascii=True, sort_keys=True).encode("ascii")
		self.io.scrie(self.jurnal, data)
		if self.io.citeste(self.jurnal) != data:
			raise OSError("Journal write not verified")

	def fisier(self, cale):
		if cale not in self.date["fisiere"]:
			data = self.io.citeste(cale)
			self.date["fisiere"][cale] = {"vechi": self._text(data), "nou": self._text(data)}

	@staticmethod
	def _text(data):
		return None if data is None else base64.b64encode(data).decode("ascii")

	@staticmethod
	def _octeti(text):
		return None if text is None else base64.b64decode(text, validate=True)

	def scrie(self, cale, data):
		self.fisier(cale)
		valori = self.date["fisiere"][cale]
		if self.io.citeste(cale) != self._octeti(valori["nou"]):
			raise OSError("File changed outside transaction")
		# A crash after this intent can leave either the verified predecessor or new bytes.
		valori["precedent"] = valori["nou"]
		valori["nou"] = self._text(data)
		self.retine()
		self.io.scrie(cale, data)
		if self.io.citeste(cale) != data:
			raise OSError("Transaction write not verified")

	def muta(self, sursa, tinta):
		fel = self.io.fel(sursa)
		if fel == "liber":
			return
		if fel == "fisier" or self.io.fel(tinta) not in ("liber", "gol"):
			raise OSError("Unsafe media destination")
		op = {"sursa": sursa, "tinta": tinta, "fel": fel, "gol": self.io.fel(tinta) == "gol", "amprenta": self.io.amprenta(sursa)}
		self.date["operatii"].append(op)
		self.retine()
		self.io.muta(sursa, tinta, fel)

	def leaga(self, cale, vechi, nou):
		op = {"sursa": cale, "fel": "alias", "vechi": vechi, "nou": nou}
		if hasattr(self.io, "temporarLegatura"):
			op["temporar"] = self.io.temporarLegatura(cale)
		self.date["operatii"].append(op)
		self.retine()
		self._leagaOp(op, nou, vechi)

	def _leagaOp(self, op, tinta, precedent):
		kwargs = {"temporar": op["temporar"]} if "temporar" in op else {}
		self.io.leaga(op["sursa"], tinta, precedent, **kwargs)

	def ancora(self, sursa, tinta):
		if self.io.fel(tinta) != "liber":
			raise OSError("Anchor already occupied")
		self.date["ancore"].append({"cale": tinta, "dev": self.io.proprietar(sursa)})
		self.retine()
		self.io.ancora(sursa, tinta)

	def curata(self):
		for ancora in reversed(self.date["ancore"]):
			cale = ancora["cale"]
			if self.io.fel(cale) == "montare" and self.io.proprietar(cale) != ancora["dev"]:
				raise OSError("Anchor replaced outside transaction")
			if self.io.fel(cale) not in ("liber", "gol", "montare"):
				raise OSError("Anchor contains unrelated data")
			self.io.scoateAncora(cale)
		for op in self.date["operatii"]:
			if op["fel"] == "alias":
				kwargs = {"temporar": op["temporar"]} if "temporar" in op else {}
				self.io.curataLegatura(op["sursa"], (op["vechi"], op["nou"]), **kwargs)
		self.io.sterge(self.jurnal)

	def confirma(self):
		self.date["gata"] = True
		self.retine()
		self.curata()

	def revino(self):
		# Keep the journal on every refusal; the next instance retries it.
		for op in reversed(self.date["operatii"]):
			if op["fel"] == "alias":
				actual = self.io.tinta(op["sursa"])
				if actual == op["nou"]:
					self._leagaOp(op, op["vechi"], op["nou"])
				elif actual != op["vechi"]:
					raise OSError("Alias changed outside transaction")
			elif self.io.amprenta(op["sursa"]) == op["amprenta"]:
				continue
			elif self.io.amprenta(op["tinta"]) == op["amprenta"]:
				self.io.muta(op["tinta"], op["sursa"], op["fel"])
				if not op["gol"]:
					self.io.scoateGol(op["tinta"])
			elif op["fel"] == "montare" and self.io.fel(op["sursa"]) in ("liber", "gol") and self.io.fel(op["tinta"]) in ("liber", "gol"):
				# Kernel mounts have disappeared after a complete reboot.
				if not op["gol"]:
					self.io.scoateGol(op["tinta"])
			else:
				raise OSError("Media object changed outside transaction")
		for cale, valori in self.date["fisiere"].items():
			vechi, nou = self._octeti(valori["vechi"]), self._octeti(valori["nou"])
			actual = self.io.citeste(cale)
			if actual not in (vechi, nou, self._octeti(valori.get("precedent", valori["vechi"]))):
				raise OSError("File changed outside transaction")
			if actual != vechi:
				if vechi is None:
					self.io.sterge(cale)
				else:
					self.io.scrie(cale, vechi)
			if self.io.citeste(cale) != vechi:
				raise OSError("Recovery write not verified")
		self.curata()

	def recupereaza(self):
		data = self.io.citeste(self.jurnal)
		if data is None:
			return True
		self.date = json.loads(data.decode("ascii"))
		self._valideazaJurnal()
		if self.date["gata"]:
			for cale, valori in self.date["fisiere"].items():
				actual = self.io.citeste(cale)
				nou = self._octeti(valori["nou"])
				if actual not in (nou, self._octeti(valori["vechi"]), self._octeti(valori.get("precedent", valori["vechi"]))):
					raise OSError("Committed file changed outside transaction")
				if actual != nou:
					if nou is None:
						self.io.sterge(cale)
					else:
						self.io.scrie(cale, nou)
				if self.io.citeste(cale) != nou:
					raise OSError("Committed write not verified")
			self.curata()
		else:
			self.revino()
		return True

	def _valideazaJurnal(self):
		if self.date.get("versiune") != 1:
			raise ValueError("Unknown hdd transaction")
		# Recovery accepts only names created by this component.
		def media(cale):
			if not isinstance(cale, str) or os.path.dirname(cale) != MEDIA.rstrip("/"):
				return False
			nume = os.path.basename(cale)
			return nume not in (".", "..") and 1 <= len(nume) <= 255 and all(ord(c) >= 32 and c not in "/\\\x7f" for c in nume)
		for op in self.date["operatii"]:
			if not media(op["sursa"]) or op["fel"] not in ("alias", "legatura", "montare", "dosar", "gol"):
				raise ValueError("Invalid recovery operation")
			if op["fel"] != "alias" and not media(op["tinta"]):
				raise ValueError("Invalid recovery destination")
			if "temporar" in op and (not media(op["temporar"]) or not re.fullmatch(r"\.hds-schimb-alias-[0-9a-f]{32}", os.path.basename(op["temporar"]))):
				raise ValueError("Invalid temporary recovery link")
		for ancora in self.date["ancore"]:
			cale = ancora["cale"]
			if not media(cale) or not os.path.basename(cale).startswith("hds-schimb-"):
				raise ValueError("Invalid recovery anchor")
		allowed = {"settings", "timers.xml", "hds-media-names.json", "hds-disc-hdd"}
		for cale in self.date["fisiere"]:
			if os.path.dirname(cale) != os.path.dirname(self.jurnal) or os.path.basename(cale) not in allowed:
				raise ValueError("Invalid recovery file")


def recupereazaHdd(io=None, jurnal=None, doar_verifica=False):
	try:
		if doar_verifica:
			return (io or _HddIO()).citeste(jurnal or _HDD_JOURNAL) is None
		return TranzactieHdd(io, jurnal).recupereaza()
	except Exception as e:
		_jurnal("recuperarea schimbului hdd: %s" % type(e).__name__)
		return False


def renuntaHdd(io=None, jurnal=None):
	"""Launcher only, after repeated refusals: each file saved by the exchange returns to the side of the journal (before the exchange,
	or after it once confirmed), unless it was changed since. No mount or folder is touched; the launcher puts the journal aside."""
	t = TranzactieHdd(io, jurnal)
	try:
		t.date = json.loads((t.io.citeste(t.jurnal) or b"").decode("ascii"))
		t._valideazaJurnal()
		fisiere = list(t.date["fisiere"].items())
	except Exception as e:
		_jurnal("jurnalul schimbului hdd nu se poate citi: %s" % type(e).__name__)
		return False
	bun = True
	for cale, valori in fisiere:
		try:
			tinta = t._octeti(valori["nou" if t.date["gata"] else "vechi"])
			actual = t.io.citeste(cale)
			if actual == tinta or actual not in [t._octeti(valori[c]) for c in ("vechi", "nou", "precedent") if c in valori]:
				continue
			if tinta is None:
				t.io.sterge(cale)
			else:
				t.io.scrie(cale, tinta)
		except Exception as e:
			_jurnal("%s dupa schimbul hdd: %s" % (os.path.basename(cale), type(e).__name__))
			bun = False
	return bun


def _planSchimb(hm, dispozitiv, io):
	d = _diagnosticDisc(dispozitiv)
	if d and d["suspect"]:
		raise RefuzSchimb(_recuperare().textDiagnostic(d))
	H = _H()
	p = _partitiaListata(hm, dispozitiv)
	if p is None or estePornirea(dispozitiv, hm, p):
		raise RefuzSchimb(textPornire())
	sursa = (p.mountpoint or "").rstrip("/")
	if not sursa.startswith(MEDIA) or os.path.dirname(sursa) != MEDIA.rstrip("/") or sursa == HDD:
		raise RefuzSchimb(_("The selected disk is no longer mounted at the displayed location. Select it again."))
	uuid = io.identitate(dispozitiv)
	if not uuid or io.proprietar(sursa) != dispozitiv:
		raise RefuzSchimb(_("Discul ales nu mai este conectat. Alege din nou."))
	fel = io.fel(HDD)
	ocupant = io.proprietar(HDD) if fel in ("montare", "legatura") else ""
	if ocupant and estePornirea(ocupant, hm):
		raise RefuzSchimb(textPornire())
	if fel == "montare" and not ocupant or fel == "fisier":
		raise RefuzSchimb(_("/media/hdd is used by the system and cannot be reassigned safely."))
	if ocupant and not io.identitate(ocupant):
		raise RefuzSchimb(_("The disk currently using /media/hdd could not be identified. Its data have been kept."))
	if ocupant == dispozitiv:
		raise RefuzSchimb(_("This disk already uses /media/hdd."))
	liber = None
	for nume in list(getattr(H, "MEDIA_NAMES", ("usb2", "usb3", "usb4"))):
		cale = MEDIA + nume
		if cale not in (sursa, HDD) and io.fel(cale) == "liber" and hm.mediaAssignmentFree(nume, ""):
			liber = cale
			break
	if fel != "liber" and liber is None:
		raise RefuzSchimb(_("There is no free name under /media for the data currently at /media/hdd."))
	mutari_fizice = ([(HDD, liber), ("/hdd", liber)] if fel != "liber" else []) + [(sursa, HDD)]
	# A bare folder is not a recording disk. The factory /hdd path stays usable.
	mutari = ([(HDD, liber), ("/hdd", liber)] if ocupant else []) + [(sursa, HDD)]
	return {"disc": dispozitiv, "uuid": uuid, "sursa": sursa, "ocupant": ocupant, "ocupant_uuid": io.identitate(ocupant) if ocupant else "",
		"liber": liber, "fel": fel, "mutari": mutari, "epg_mutari": mutari_fizice,
		"aliasuri": io.legaturi(mutari_fizice, (HDD, sursa, liber)),
		"ancora": MEDIA + "hds-schimb-ales", "ancora_veche": MEDIA + "hds-schimb-vechi"}


def textSchimbHdd(rand):
	return _("Use /media/hdd for this disk (keep existing data)")


def _descrieSchimb(plan):
	if plan["fel"] == "liber":
		return _("The selected disk will use /media/hdd. Nothing will be formatted.")
	if plan["ocupant"]:
		return _("/media/hdd is used by %s. It will remain accessible at %s; the selected disk will use /media/hdd. Nothing will be formatted.") % (plan["ocupant"], plan["liber"])
	return _("A folder or link already exists at /media/hdd. It will be kept at %s, then the selected disk will use /media/hdd. Nothing will be deleted.") % plan["liber"]


def _setariSchimb():
	from Components.config import config, configfile
	campuri = []
	for grup, nume in (("usage", ("default_path", "instantrec_path", "timer_path", "timeshift_path", "allowed_timeshift_paths")),
			("movielist", ("videodirs", "last_videodir", "last_timer_videodir")),
			("misc", ("hds_epg_loc", "epgcache_filename", "epgcachepath"))):
		for cheie in nume:
			el = getattr(getattr(config, grup, None), cheie, None)
			if el is not None:
				campuri.append(el)
	el = getattr(getattr(getattr(config, "plugins", None), "epgimport", None), "pathdb", None)
	if el is not None:
		campuri.append(el)
	return config, configfile, campuri


def _timerBytes(timer):
	"""Run the existing serializer on main, with a private memory-only IO table."""
	# Do not change the global method, its globals or the saveTimer contract.
	import types
	buf = []
	class Fisier:
		def write(self, data):
			buf.append(data)
		def flush(self):
			pass
		def fileno(self):
			return 0
		def close(self):
			pass
	func = getattr(timer, "_hds_original_saveTimer", timer.saveTimer).__func__
	if func.__module__ != "RecordTimer":
		raise RuntimeError("Timer serializer changed by a plugin")
	globale = dict(func.__globals__)
	globale["open"] = lambda *a, **k: Fisier()
	globale["os"] = types.SimpleNamespace(path=os.path, fsync=lambda *a: None, replace=lambda *a: None,
		unlink=lambda *a: None, open=lambda *a: 0, close=lambda *a: None, O_RDONLY=os.O_RDONLY)
	copie = types.FunctionType(func.__code__, globale, func.__name__, func.__defaults__, func.__closure__)
	copie(timer)
	if not buf or not all(isinstance(x, bytes) for x in buf):
		raise RuntimeError("Timer snapshot missing")
	return b"".join(buf)


def _elementeSchimb(l, mutari):
	# Save current and saved values independently, preserving an open screen's draft.
	from Components import HdsEpgSalvare as E
	precedent = E._stare["scriu"]
	E._stare["scriu"] = True
	try:
		for el in l["elemente"]:
			grup = getattr(l["config"], "misc", None)
			epg = [getattr(grup, n, None) for n in ("hds_epg_loc", "epgcache_filename", "epgcachepath")]
			epg.append(getattr(getattr(getattr(l["config"], "plugins", None), "epgimport", None), "pathdb", None))
			mutari_element = l["plan"]["epg_mutari"] if any(el is e for e in epg) else mutari
			locatii = copy.deepcopy(el.locations) if hasattr(el, "locations") else None
			vechi = [x[0] for x in locatii if x[3]] if locatii is not None else copy.deepcopy(el.value)
			salvat = el.saved_value
			nou = _mutaHdd(vechi, mutari_element)
			valoare_salvata = (ast.literal_eval(salvat) if locatii is not None else el.fromstring(salvat)) if salvat is not None else el.default
			nou_salvat = _mutaHdd(valoare_salvata, mutari_element)
			if nou == vechi and nou_salvat == valoare_salvata:
				continue
			alegeri = None
			if hasattr(el, "choices") and isinstance(nou, str):
				lipsa = [x for x in dict.fromkeys((nou, nou_salvat)) if x not in el.choices]
				if lipsa:
					alegeri = copy.deepcopy(el.choices)
					el.setChoices(list(el.choices.choices) + [(x, x) for x in lipsa], default=el.default)
			if locatii is None:
				el.value = nou
			else:
				# ConfigLocations.value consults mounts; update its plain rows only.
				el.locations = [[_mutaHdd(x[0], mutari_element), _mutaHdd(x[1], mutari_element)] + x[2:] for x in locatii]
			el.saved_value = el.tostring(nou_salvat) if nou_salvat != el.default or getattr(el, "save_forced", False) else None
			l["memorie"].append((el, vechi, salvat, copy.deepcopy(nou), el.saved_value, alegeri, locatii, copy.deepcopy(el.locations) if locatii is not None else None))
		for timer in l["temporizatoare"]:
			vechi = getattr(timer, "dirname", None)
			nou = _mutaHdd(vechi, mutari)
			if nou != vechi:
				timer.dirname = nou
				l["timer_memorie"].append((timer, vechi, nou))
	finally:
		E._stare["scriu"] = precedent


def _revinoMemorie(l):
	from Components import HdsEpgSalvare as E
	precedent = E._stare["scriu"]
	E._stare["scriu"] = True
	try:
		for el, vechi, salvat, nou, nou_salvat, alegeri, locatii, locatii_noi in reversed(l["memorie"]):
			if alegeri is not None:
				el.choices = alegeri
			if locatii is not None:
				if el.locations == locatii_noi:
					el.locations = locatii
			elif el.value == nou:
				el.value = vechi
			if el.saved_value == nou_salvat:
				el.saved_value = salvat
		for timer, vechi, nou in l["timer_memorie"]:
			if timer.dirname == nou:
				timer.dirname = vechi
	finally:
		E._stare["scriu"] = precedent


def _epgSchimb(l, cale):
	from Components import HdsEpgSalvare as E
	cache = E._cache()
	if cache is None and E.inchis():
		from enigma import eEPGCache
		cache = eEPGCache.getInstance()
	if cache is not None and cale:
		cache.setCacheFile(cale)


def _leagaIesireaSchimb():
	global _iesireSchimb
	if _iesireSchimb is not None:
		return
	from Components.PluginComponent import plugins
	from Plugins.Plugin import PluginDescriptor
	def iesire(reason, **kwargs):
		if reason == 1:
			incheieSchimbul()
	p = PluginDescriptor(name="HDS HDD", where=PluginDescriptor.WHERE_AUTOSTART, fnc=iesire, needsRestart=False, internal=True)
	plugins.addPlugin(p)
	from Components import HdsEpgSalvare as E
	E._la_oprire.append(incheieSchimbul)
	_iesireSchimb = p


def incheieSchimbul():
	"""Drain completed steps; retain the journal and reservations on a bounded exit."""
	l = _schimb
	if l is None:
		return True
	pana = time.monotonic() + _TERMEN_OPRIRE_S
	while _schimb is l:
		l["notificare"].clear()
		_pasSchimb(l["hm"])
		if _schimb is l:
			if time.monotonic() >= pana:
				l["oprire_abandonata"] = True
				l["bun"] = False
				l["hm"].media_recovery_error = True
				l["mesaj"] = _("Disk exchange is pending recovery. The journal and original data have been kept.")
				if _stare.get("ceas") is not None:
					_stare["ceas"].stop()
				l["poarta"].set()
				_jurnal("hdd exchange shutdown deadline reached; journal and writers retained")
				return False
			l["notificare"].wait(0.02)
	return True


def _pornesteSchimb(dispozitiv, hm):
	global _schimb
	if getattr(hm, "media_recovery_error", False):
		return False, _("A previous disk exchange must be recovered before another mount. Data have been kept.")
	if inLucru() or _schimb is not None:
		return False, _("Se lucrează deja la un disc. Așteaptă să se termine.")
	if not dispozitivBun(dispozitiv) or _partitiaListata(hm, dispozitiv) is None:
		return False, _("Discul ales nu mai este conectat. Alege din nou.")
	if estePornirea(dispozitiv, hm, _partitiaListata(hm, dispozitiv)):
		return False, textPornire()
	if getattr(hm, "busy", {}) or getattr(hm, "_mount_plan_queue", []):
		return False, _("A disk is being mounted. Wait until it finishes, then select it again.")
	try:
		from Components.config import TranzactieSetari
		_leagaIesireaSchimb()
		config, configfile, elemente = _setariSchimb()
		rezervare = TranzactieSetari()
	except Exception:
		return False, _("Other settings are being saved. Try again when they finish.")
	try:
		import NavigationInstance
		timers = NavigationInstance.instance.RecordTimer
	except (ImportError, AttributeError):
		timers = None
	if timers is not None:
		try:
			baza_timers = _timerBytes(timers)
		except Exception:
			rezervare.inchide()
			return False, _("A plugin is saving the timers. The disk exchange cannot start safely yet.")
	try:
		baza_config = config.pickle().encode("utf-8", "surrogateescape")
	except Exception:
		rezervare.inchide()
		return False, _("Settings could not be prepared for the disk exchange. Data have been kept.")
	_stare["gen"] += 1
	l = {"fel": SCHIMB_HDD, "dispozitiv": dispozitiv, "hm": hm, "stare": IN_LUCRU,
		"mesaj": _("Preparing to use /media/hdd..."), "gen": _stare["gen"], "timp": time.time(), "sfarsit": None,
		"rezervare": rezervare, "config": config, "configfile": configfile, "elemente": elemente,
		"timers": timers, "temporizatoare": list(timers.timer_list) if timers else [],
		"memorie": [], "timer_memorie": [], "inregistrari": _inregistrari(), "locuri": (HDD, "/hdd", _partitiaListata(hm, dispozitiv).mountpoint),
		"raspuns": None, "cerere": None, "poarta": threading.Event(), "notificare": threading.Event(),
		"sfarsit_fir": threading.Event(), "epg": None, "epg_pusa": False, "manager_pus": False, "timer_salvat": None, "timer_dernier": None, "timer_nou": False, "memorie_aplicata": False, "rezervare_inchisa": False,
		"fisier_config": configfile.CONFIG_FILE, "fisier_timer": timers.Filename if timers is not None else None,
		"salvari_straine": {}, "baza_config": baza_config, "baza_timers": baza_timers if timers is not None else None}
	if timers is not None:
		l["timer_original"] = timers.saveTimer
		timers._hds_original_saveTimer = timers.saveTimer
		def salveaza():
			l["timer_salvat"] = _timerBytes(timers)
			l["timer_dernier"] = l["timer_salvat"]
			l["timer_nou"] = l["memorie_aplicata"]
		l["timer_writer"] = salveaza
		timers.saveTimer = salveaza
	_stare["lucru"] = _schimb = l
	hm._hds_schimb = l
	try:
		_stare["ceas"] = _ceasNou(lambda: _pasSchimb(hm))
		l["fir"] = threading.Thread(target=_firSchimb, args=(l,), name="hds-hdd", daemon=False)
		l["fir"].start()
		_stare["ceas"].start(PAS_MS, False)
	except Exception:
		if l.get("fir") is not None and l["fir"].is_alive():
			incheieSchimbul()
			return True, l["mesaj"]
		_elibereazaTimers(l)
		rezervare.inchide(fortat=True)
		_schimb = hm._hds_schimb = None
		_stare["lucru"] = None
		return False, _("The disk exchange could not start. Please try again.")
	return True, l["mesaj"]


def _intreaba(l, fel, date=None):
	if l.get("oprire_abandonata"):
		raise OSError("Hdd exchange shutdown pending recovery")
	l["cerere"] = (fel, date)
	l["notificare"].set()
	l["poarta"].wait()
	l["poarta"].clear()
	if l.get("oprire_abandonata"):
		raise OSError("Hdd exchange shutdown pending recovery")
	rez = l["raspuns"]
	l["raspuns"] = None
	if isinstance(rez, Exception):
		raise rez
	return rez


def _raspundeSchimb(l, raspuns):
	l["cerere"] = None
	l["notificare"].clear()
	l["raspuns"] = raspuns
	l["poarta"].set()


def _firSchimb(l):
	# Wait for earlier settings writers before reading any journal or undo snapshot.
	return l["rezervare"].ruleaza(_schimbaPeDisc, l)


def _schimbaPeDisc(l):
	hm = l["hm"]
	H = _H()
	io = _HddIO(H)
	t = TranzactieHdd(io)
	try:
		with hm.media_name_lock, hm.media_allocation_lock:
			if not t.recupereaza():
				raise OSError("Previous exchange pending")
			t = TranzactieHdd(io)
			l["tranzactie_proprie"] = True
			p = l["plan"] = _planSchimb(hm, l["dispozitiv"], io)
			for cale in (H.MEDIA_NAMES_FILE, H.HDD_UUID_FILE, l["fisier_config"]):
				if os.path.dirname(cale) != os.path.dirname(_HDD_JOURNAL) or os.path.islink(cale):
					raise OSError("Configuration storage is not local")
				t.fisier(cale)
			if l["fisier_timer"] is not None:
				if os.path.dirname(l["fisier_timer"]) != os.path.dirname(_HDD_JOURNAL) or os.path.islink(l["fisier_timer"]):
					raise OSError("Timer storage is not local")
				t.fisier(l["fisier_timer"])
			for dev in (p["disc"], p["ocupant"]):
				if dev and _citesteFolosire(dev, l["inregistrari"]):
					raise RefuzSchimb(_("A recording, timeshift or another program is using this disk. Wait until it finishes."))
			t.retine()
			t.ancora(p["sursa"], p["ancora"])
			if p["fel"] in ("montare", "dosar", "gol") or p["ocupant"]:
				t.ancora(HDD, p["ancora_veche"])
			_intreaba(l, "pregatit", p)
			if io.identitate(p["disc"]) != p["uuid"] or io.proprietar(p["sursa"]) != p["disc"]:
				raise OSError("Selected disk disappeared")
			if p["ocupant"] and io.identitate(p["ocupant"]) != p["ocupant_uuid"]:
				raise OSError("Occupant disappeared")
			if p["fel"] != "liber":
				t.muta(HDD, p["liber"])
			t.muta(p["sursa"], HDD)
			for cale, vechi, nou in p["aliasuri"]:
				t.leaga(cale, vechi, nou)
			if io.proprietar(HDD) != p["disc"] or io.identitate(p["disc"]) != p["uuid"]:
				raise OSError("Selected disk not mounted at hdd")
			scrieri = _intreaba(l, "mutat", p)
			if l["fisier_timer"] is not None:
				cale = l["fisier_timer"]
				baza = l["timer_inainte"] or t._octeti(t.date["fisiere"][cale]["vechi"]) or l["baza_timers"]
				scrieri.append((cale, _caiTimerSalvate(baza, p["mutari"])))
			values = dict(hm.media_names)
			if p["ocupant_uuid"]:
				values[p["ocupant_uuid"]] = os.path.basename(p["liber"])
			values[p["uuid"]] = "hdd"
			scrieri += [(H.MEDIA_NAMES_FILE, (json.dumps(values, ensure_ascii=False, sort_keys=True) + "\n").encode("utf-8")),
				(H.HDD_UUID_FILE, (p["uuid"] + "\n").encode("ascii"))]
			while True:
				if io.identitate(p["disc"]) != p["uuid"] or p["ocupant"] and io.identitate(p["ocupant"]) != p["ocupant_uuid"]:
					raise RefuzSchimb(_("A disk was disconnected during the exchange. Data have been kept."))
				_scrieLot(t, scrieri)
				scrieri = _intreaba(l, "scris", values)
				if scrieri is None:
					break
			# Commit stays journaled until main consumes all queued final saves.
			t.date["gata"] = True
			t.retine()
			while True:
				scrieri = _intreaba(l, "comis", values)
				if scrieri is None:
					break
				_scrieLot(t, scrieri)
			t.curata()
			l["jurnal_eliberat"] = True
			l["bun"] = True
	except Exception as e:
		l["eroare"] = type(e).__name__
		if isinstance(e, RefuzSchimb):
			l["motiv"] = str(e)
		try:
			jurnal = io.citeste(t.jurnal)
			durabil = json.loads(jurnal.decode("ascii")) if jurnal else t.date
			l["comis"] = bool(durabil.get("gata")) if l.get("tranzactie_proprie") else False
			if l["comis"]:
				while True:
					scrieri = _intreaba(l, "comis", values)
					if scrieri is None:
						break
					_scrieLot(t, scrieri)
			else:
				_intreaba(l, "revenire")
				if l.get("tranzactie_proprie"):
					t.date["gata"] = False
					t.revino()
					l["jurnal_eliberat"] = True
				while True:
					scrieri = _intreaba(l, "revenit")
					if scrieri is None:
						break
					for rand in scrieri:
						cale, data = rand[:2]
						data = _dateScriere(io, cale, data, rand[2] if len(rand) > 2 else False)
						io.scrie(cale, data)
						if io.citeste(cale) != data:
							raise OSError("Final rollback save failed")
		except Exception as recuperare:
			l["eroare"] += "/" + type(recuperare).__name__
		l["bun"] = False
	finally:
		try:
			l["recuperare_necesara"] = (io.citeste(_HDD_JOURNAL) is not None or
				l.get("tranzactie_proprie") and not l.get("jurnal_eliberat"))
		except Exception:
			l["recuperare_necesara"] = True
		l["sfarsit_fir"].set()
		l["notificare"].set()


def _pasSchimb(hm):
	global _schimb, _caiNerecuperate
	l = getattr(hm, "_hds_schimb", None)
	if l is None or l.get("oprire_abandonata"):
		return
	if l["sfarsit_fir"].is_set():
		hm.media_recovery_error = bool(l.get("recuperare_necesara"))
		if hm.media_recovery_error:
			_caiNerecuperate = l["locuri"]
		else:
			_caiNerecuperate = ()
		if not l.get("bun") and not l.get("comis"):
			if not l.get("memorie_revenita_final"):
				_revinoMemorie(l)
				# Keep the cache on its original disk anchor if physical undo failed.
				if not hm.media_recovery_error:
					if l["epg_pusa"]:
						_epgSchimb(l, l["epg"])
					_restoreEpg(l)
				l["memorie_revenita_final"] = True
			if not l.get("refuz_logat"):
				_jurnal("schimb hdd refuzat: %s" % l.get("eroare", "eroare"))
				l["refuz_logat"] = True
			mesaj = l.get("motiv") or _("The disk exchange did not finish. Data have been kept; the original locations will be recovered before the next mount.")
		elif l.get("bun"):
			mesaj = _descrieSchimb(l["plan"]) + " " + _("The disk exchange is complete.")
		else:
			mesaj = _("The disks have been exchanged. The final save will be checked again at the next startup.")
		if not l["rezervare_inchisa"] and not _inchideRezervareaSchimb(l):
			return
		if l.get("salvare_esuata"):
			mesaj = _("Some settings could not be saved. Check the disk and save again.")
		_elibereazaTimers(l)
		l["sfarsit"] = time.time()
		_stare["lucru"] = l
		_schimb = hm._hds_schimb = None
		_termina(l, l.get("bun", False), mesaj)
		return
	cerere = l.get("cerere")
	if cerere is None:
		return
	fel, p = cerere
	try:
		if fel == "revenire":
			_revinoMemorie(l)
			l["memorie"], l["timer_memorie"] = [], []
			l["scrieri_revenire"] = []
			try:
				actual = l["config"].pickle().encode("utf-8", "surrogateescape")
				if actual != l["baza_config"]:
					l["scrieri_revenire"] = [(l["configfile"].CONFIG_FILE, actual)]
			except Exception as e:
				_jurnal("snapshot la revenire: %s" % type(e).__name__)
			if l["timer_dernier"] is not None:
				l["timer_salvat"] = _caiTimerSalvate(l["timer_dernier"], [(b, a) for a, b in l["plan"]["mutari"]]) if l["timer_nou"] else l["timer_dernier"]
			_raspundeSchimb(l, True)
		elif fel == "revenit":
			scrieri = l.pop("scrieri_revenire", []) + _culegeSalvariSchimb(l, True)
			if l["timer_salvat"] is not None:
				scrieri.append((l["timers"].Filename, l["timer_salvat"]))
				l["timer_salvat"] = None
			if scrieri:
				_raspundeSchimb(l, scrieri)
			else:
				_raspundeSchimb(l, None)
		elif fel == "pregatit":
			for dev in (p["disc"], p["ocupant"]):
				if dev and estePornirea(dev, hm):
					raise RefuzSchimb(textPornire())
				if dev and hm.mediaNameBusy(dev):
					raise RefuzSchimb(_("O înregistrare sau timeshift-ul scrie acum pe acest disc. Încearcă după ce se termină."))
			l["locuri"] = tuple(set(l["locuri"]) | {a for a, b, c in p["aliasuri"]})
			if p["liber"]:
				l["locuri"] += (p["liber"],)
			from Components import HdsEpgSalvare as E
			l["epg"] = E._stare["cale"]
			l["epg_scriu"] = E._stare["scriu"]
			ancore = [(p["sursa"], p["ancora"])]
			if p["fel"] in ("montare", "dosar", "gol") or p["ocupant"]:
				ancore += [(HDD, p["ancora_veche"]), ("/hdd", p["ancora_veche"])]
			cale = _mutaHdd(l["epg"], ancore)
			if cale == l["epg"] and _mutaHdd(l["epg"], p["epg_mutari"]) != l["epg"]:
				raise RuntimeError("EPG location is being refreshed")
			if cale != l["epg"]:
				_epgSchimb(l, cale)
				l["epg_pusa"] = True
			# The existing EPG monitor must not reload either disk during a move.
			E._stare["cale"] = None
			E._stare["scriu"] = True
			l["mesaj"] = _descrieSchimb(p)
			_raspundeSchimb(l, True)
		elif fel == "mutat":
			if l["timers"] is not None:
				l["temporizatoare"] = list(l["timers"].timer_list) + list(l["timers"].processed_timers)
			_elementeSchimb(l, p["mutari"])
			scrieri = [(l["configfile"].CONFIG_FILE, l["config"].pickle().encode("utf-8", "surrogateescape"))]
			l["timer_inainte"] = l["timer_salvat"]
			l["timer_salvat"] = None
			l["memorie_aplicata"] = True
			_raspundeSchimb(l, scrieri)
		elif fel in ("scris", "comis"):
			scrieri = _culegeSalvariSchimb(l, fel == "comis")
			if l["timer_salvat"] is not None:
				scrieri.append((l["timers"].Filename, l["timer_salvat"]))
				l["timer_salvat"] = None
			if scrieri:
				_raspundeSchimb(l, scrieri)
			elif fel == "scris":
				_raspundeSchimb(l, None)
			else:
				p = l["plan"]
				if not l["manager_pus"]:
					_hmDupaSchimb(hm, p, pvalori=cerere[1])
					cale = _mutaHdd(l["epg"], p["epg_mutari"])
					_epgSchimb(l, cale)
					_restoreEpg(l, cale)
					l["manager_pus"] = True
					try:
						_H().storageNamesChanged()
						for part in list(hm.partitions):
							if getattr(part, "device", None) in (p["disc"], p["ocupant"]):
								hm.on_partition_list_change("change", part)
					except Exception as e:
						_jurnal("notificarea schimbului: %s" % type(e).__name__)
				scrieri = _culegeSalvariSchimb(l, True)
				if l["timer_salvat"] is not None:
					scrieri.append((l["fisier_timer"], l["timer_salvat"]))
					l["timer_salvat"] = None
				if scrieri:
					_raspundeSchimb(l, scrieri)
					return
				# Keep both writers reserved until the worker has retired the journal.
				_raspundeSchimb(l, None)
	except Exception as e:
		_raspundeSchimb(l, e)


def _restoreEpg(l, cale=None):
	if "epg_scriu" in l:
		from Components import HdsEpgSalvare as E
		E._stare["cale"] = l["epg"] if cale is None else cale
		E._stare["scriu"] = l["epg_scriu"]


def _inchideRezervareaSchimb(l):
	# Even a failed rollback must keep an owner until the last queued save is consumed.
	if time.monotonic() < l.get("reia_final_dupa", 0):
		return False
	scrieri = l.pop("scrieri_finale", [])
	try:
		scrieri += _culegeSalvariSchimb(l, True)
		if l["timer_salvat"] is not None:
			scrieri.append((l["fisier_timer"], l["timer_salvat"]))
			l["timer_salvat"] = None
		if not scrieri and (not l.get("recuperare_necesara") or l.get("fisiere_eliberate")):
			l["rezervare_inchisa"] = l["rezervare"].inchide()
			return l["rezervare_inchisa"]
	except Exception:
		l["salvare_esuata"] = True
		l["bun"] = False
		if not scrieri and (not l.get("recuperare_necesara") or l.get("fisiere_eliberate")):
			l["rezervare_inchisa"] = l["rezervare"].inchide(fortat=True)
			return l["rezervare_inchisa"]
		# Snapshot failure cannot release writers while file replay is still possible.
	l["sfarsit_fir"].clear()
	l["notificare"].clear()
	def salveaza():
		try:
			io = _HddIO()
			t = TranzactieHdd(io)
			data = io.citeste(t.jurnal)
			if data is not None:
				t.date = json.loads(data.decode("ascii"))
				t._valideazaJurnal()
				# An undo can fail on a mount before it reaches the saved files.
				# Restore/verify the chosen direction, then durably retire file replay.
				for cale, valori in t.date["fisiere"].items():
					actual = io.citeste(cale)
					if actual not in tuple(t._octeti(valori[k]) for k in ("vechi", "nou", "precedent") if k in valori):
						raise OSError("Pending recovery file changed externally")
					tinta = t._octeti(valori["nou" if t.date["gata"] else "vechi"])
					if actual != tinta:
						if tinta is None:
							io.sterge(cale)
						else:
							io.scrie(cale, tinta)
					if io.citeste(cale) != tinta:
						raise OSError("Pending recovery direction not verified")
				# New ordinary saves must never be compared with obsolete journal bytes.
				t.date["fisiere"] = {}
				t.retine()
			# Also retry a failed directory fsync after an unlink that already happened.
			if hasattr(io, "sincronizeaza"):
				io.sincronizeaza(os.path.dirname(t.jurnal))
			l["recuperare_necesara"] = data is not None
			l["fisiere_eliberate"] = True
			for rand in scrieri:
				cale, data = rand[:2]
				data = _dateScriere(io, cale, data, rand[2] if len(rand) > 2 else False)
				io.scrie(cale, data)
				if io.citeste(cale) != data:
					raise OSError("Final failure save not verified")
		except Exception:
			l["salvare_esuata"] = True
			l["bun"] = False
			l["esecuri_finale"] = l.get("esecuri_finale", 0) + 1
			l["reia_final_dupa"] = time.monotonic() + (_REIA_SALVAREA_S if l["esecuri_finale"] > 1 else 0)
			l["scrieri_finale"] = scrieri
		finally:
			l["sfarsit_fir"].set()
			l["notificare"].set()
	l["fir"] = threading.Thread(target=l["rezervare"].ruleaza, args=(salveaza,), name="hds-hdd-final", daemon=False)
	try:
		l["fir"].start()
	except Exception:
		l["salvare_esuata"] = True
		l["bun"] = False
		l["esecuri_finale"] = l.get("esecuri_finale", 0) + 1
		l["reia_final_dupa"] = time.monotonic() + (_REIA_SALVAREA_S if l["esecuri_finale"] > 1 else 0)
		l["scrieri_finale"] = scrieri
		l["sfarsit_fir"].set()
		l["notificare"].set()
	return False


def _hmDupaSchimb(hm, plan, pvalori):
	hm.media_names = pvalori
	hm.hdd_uuid = plan["uuid"]
	for p in hm.partitions:
		if getattr(p, "device", None) == plan["disc"]:
			p.mountpoint = HDD
		elif plan["ocupant"] and getattr(p, "device", None) == plan["ocupant"]:
			p.mountpoint = plan["liber"]
	for nom in ("aliases", "chosen_aliases", "label_aliases", "media_stable"):
		d = getattr(hm, nom, {})
		for dev, cale in list(d.items()):
			d[dev] = _mutaHdd(cale, plan["mutari"])
	for dev, liens in getattr(hm, "media_alias_targets", {}).items():
		hm.media_alias_targets[dev] = {_mutaHdd(a, plan["mutari"]): _mutaHdd(b, plan["mutari"]) for a, b in liens.items()}



def _elibereazaTimers(l):
	timers = l.get("timers")
	if timers is not None and timers.saveTimer is l.get("timer_writer"):
		timers.saveTimer = l["timer_original"]
		del timers._hds_original_saveTimer



def recuperareLaPornire(hm=None, continua=None):
	"""Bounded startup wait; slow recovery resumes enumeration on main, never on IO."""
	rezultat = []
	gata = threading.Event()
	def citeste():
		try:
			# Replay belongs to the launcher, before any settings consumer exists.
			bun = recupereazaHdd(_HddIO(sys.modules.get("Components.Harddisk")), None, True)
			metadata = (hm.readHddUuid(), hm.readMediaNames()) if bun and hm is not None else ("", {})
			rezultat.append((bun, metadata))
		except Exception:
			rezultat.append((False, ("", {})))
		finally:
			gata.set()
	fir = threading.Thread(target=citeste, name="hds-hdd-recovery", daemon=True)
	fir.start()
	gata.wait(0.02)
	def consuma():
		if not gata.is_set():
			return
		if getattr(hm, "_hds_recovery_timer", None) is not None:
			hm._hds_recovery_timer.stop()
			hm._hds_recovery_timer = None
		bun, metadata = rezultat[0]
		hm.media_recovery_error = not bun
		hm.hdd_uuid, hm.media_names = metadata
		if continua is not None:
			continua()
	if hm is not None:
		if gata.is_set():
			consuma()
		else:
			hm._hds_recovery_delayed = True
			hm._hds_recovery_timer = _ceasNou(consuma)
			hm._hds_recovery_timer.start(PAS_MS, False)
	return bool(gata.is_set() and rezultat and rezultat[0][0])



def _caiTimerSalvate(data, mutari):
	from xml.etree import ElementTree as ET
	from xml.sax.saxutils import escape
	ET.fromstring(data)
	text = data.decode("utf-8", "surrogateescape")
	def rand(m):
		tag = m.group(0)
		node = ET.fromstring(tag[:-1].rstrip("/") + "/>")
		vechi = node.get("location")
		if node.get("location_raw"):
			vechi = base64.b64decode(node.get("location_raw"), validate=True).decode("utf-8", "surrogateescape")
		nou = _mutaHdd(vechi, mutari)
		if nou == vechi:
			return tag
		sigur = "".join(c if ord(c) >= 32 and not 0xD800 <= ord(c) <= 0xDFFF and ord(c) not in (0xFFFE, 0xFFFF) else "?" for c in nou)
		atribut = ' location="' + escape(sigur, {'"': '&quot;'}) + '"'
		if sigur != nou:
			atribut += ' location_raw="' + base64.b64encode(nou.encode("utf-8", "surrogateescape")).decode("ascii") + '"'
		tag = re.sub(r"\s+location(?:_raw)?=([\"']).*?\1", "", tag, flags=re.S)
		final = "/>" if tag.endswith("/>") else ">"
		return tag[:-len(final)] + atribut + final
	return re.sub(r"<timer(?=\s|>)[^>]*>", rand, text).encode("utf-8", "surrogateescape")


def _dateScriere(io, cale, data, canal=False):
	if canal:
		from Components.config import _canalDinBaza
		baza = io.citeste(cale) or b""
		data = _canalDinBaza(data.decode("utf-8", "surrogateescape"), baza.decode("utf-8", "surrogateescape")).encode("utf-8", "surrogateescape")
	return data


def _scrieLot(t, scrieri):
	for rand in scrieri:
		cale, data = rand[:2]
		data = _dateScriere(t.io, cale, data, rand[2] if len(rand) > 2 else False)
		if cale in t.date["fisiere"]:
			t.scrie(cale, data)
		else:
			t.io.scrie(cale, data)
			if t.io.citeste(cale) != data:
				raise OSError("Independent save not verified")



def _culegeSalvariSchimb(l, final):
	rez = []
	for cale, data, canal in l["rezervare"].preia():
		if cale == l["fisier_config"]:
			rez.append((cale, data, canal))
		else:
			l["salvari_straine"][cale] = l["salvari_straine"].get(cale, True) and canal
	if final and l["salvari_straine"]:
		data = l["config"].pickle().encode("utf-8", "surrogateescape")
		rez.extend((cale, data, canal) for cale, canal in l["salvari_straine"].items())
		l["salvari_straine"].clear()
	return rez


def _recupereazaInainteDeInterfata(jurnal, lucrare=recupereazaHdd):
	"""Standalone launcher entry: no Enigma2 module or object may be imported."""
	class Montari:
		@staticmethod
		def readMounts():
			with open("/proc/mounts", encoding="utf-8", errors="surrogateescape") as f:
				return [(p[0], re.sub(r"\\([0-7]{3})", lambda m: chr(int(m[1], 8)), p[1]))
					for p in (line.split() for line in f) if len(p) >= 2]
	return lucrare(_HddIO(Montari), jurnal)


if __name__ == "__main__":
	_LUCRARI = {"recupereaza-hdd": recupereazaHdd, "renunta-hdd": renuntaHdd}
	if len(sys.argv) != 3 or sys.argv[1] not in _LUCRARI:
		raise SystemExit(2)
	raise SystemExit(0 if _recupereazaInainteDeInterfata(sys.argv[2], _LUCRARI[sys.argv[1]]) else 1)
