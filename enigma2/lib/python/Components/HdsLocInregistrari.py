# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsLocInregistrari.py: recording location and connected disks. A single logic for the TV screen
# (Screens/HdsLocInregistrari.py) and for the web page /storage (Plugins/Extensions/HdsWebControl/stocare_web.py).
#
# - candidati(): mounted partitions on which one can record, from harddiskmanager.getMountedPartitions(), without
#   root, without what stays in RAM and without network shares (statvfs on a crashed share can block a thread
#   indefinitely). On the interface thread only the inventory from memory is given. necitite(): USB
#   sticks and disks that no one mounted (unknown file system or missing).
# - cereStare(): free space and real disk check (Components/HdsStocare.verificaDisc) for each candidate and for
#   the current location, on a separate thread: on a FAT stick the first reading of free space can traverse the entire
#   FAT table, whole seconds. At most one reading thread at a time, with a timeout. A new reading is requested
#   when opening the screen, at a choice or when disks change, without periodic rereading.
# - foloseste(): runs in a separate thread to create the "movie" folder on the chosen disk (never formats) and verifies it;
#   settings are changed on the enigma2 thread when the result is collected by an eTimer (pull, not push: reactor.callFromThread
#   does not promptly wake the image reactor loop, see ScreenshotResource in HdsWebControl/plugin.py). At most one
#   preparation at a time. Changed settings: config.usage.default_path (<disk>/movie/), instantrec_path and timer_path
#   (back to "<default>" if they pointed elsewhere), timeshift_path (<disk>/, only if the current location is not a valid
#   disk), config.movielist.videodirs and allowed_timeshift_paths (location added), last_videodir (only if it no longer
#   exists). When the chosen disk is the one on /media/hdd and default_path is /hdd/movie/ (same path via symlink), the setting
#   remains as is: only the folder is created.
# - texts(): screen and page phrases, understandable to anyone, with the technical explanation separate (shown
#   smaller); explanations about location and disks are also given separately (the web page shows disks in a table).
#
# Single disk choice (when the recording location is not a good disk):
# - each disk has an identity (identitate(): filesystem UUID from /dev/disk/by-uuid, otherwise the real mount path), and the
#   last used disk is remembered in config.usage.hds_disc_inregistrari (setareDisc(), defined at first use; aplicaLoc
#   sets it after every successful preparation, tineMinte after every recording started on a valid disk, regardless of
#   how the location was chosen). The names /media/usb, /media/usb2 depend on the order in which disks appear, the identity
#   does not. A remembered disk with less than LIBER_MINIM_RETINUT free space is not automatically selected.
# - decizie(): after a finished scan, what the receiver does automatically: nothing (location is good), the remembered disk,
#   the only valid disk, a prompt (multiple disks, none remembered) or "no disk". When a timer starts, it does not
#   prompt (someone might not be at the TV): it takes the disk with the most free space.
# - alegeInFundal(): same decision without any screen, from a eTimer (reading and preparation on threads), for
#   timers (RecordTimer.hdsVerificaDisc) and for scheduling a recording (RecordTimer.record, via laProgramare()).
#   enigma2 notifications are shown only when the bar is above (not in standby, not with the guide open), so the
#   automatic part cannot wait for a screen; the "Recording location" screen is put in notifications only for the
#   question and for "no disk". After a successful choice, a short message.
# - the screen (Screens/HdsLocInregistrari.py) does the same thing when opened from the red key, from timeshift, or from
#   notifications; from the menu it shows the disk that will be used, without "nowhere to go".
#
# The disk from which the image starts (Components/HdsStocare.discRadacina, Components/Harddisk.addSystemDisk): appears like any disk,
# under the name Startup disk, and the movie folder stays at the top of the partition, outside the image folder, so it remains
# even after an update. If no other good disk is remembered, the receiver chooses it itself, without asking: it is large and has
# no 4 GB limit of a FAT32 stick (decision, DE_CE_PORNIRE). While a recording is running on it, a clock stops it under
# LIBER_OPRIRE free (pazesteDiscPornire): the same disk also holds the receiver settings.
#
# What is shown about each disk (fisaDisc): type, link (link(), from /sys), file system, free space and size, if
# the image starts from it; from the menu, the first FISE_PE_ECRAN in the details box, the others in the explanation
# of their row, and on the web page for all.
#
# A stick that the core set to read-only after an error (reason numai_citire): the repair row (ACT_REPARA) starts
# the existing check (Components/HdsDiscuri.check), after which the stick can be written to again.
#
# On the interface thread, paths are compared only as text and with the aliases of the last read. realpath, free space, and
# write tests run in the background. Results arriving after the deadline do not change the choice.
#
# The file imports nothing from enigma2 on load: PC tests provide the disk manager, settings, disk reads,
# and their clock.

import os
import re
import sys
import threading
import time

# how long a name scan from /media is kept, if explicitly requested
VARSTA_STARE = 20
# after a failed scan (thread exception), how long until another thread is started: the screen and page keep asking, but
# without a new thread for every prompt
VARSTA_ESEC = 5
# A slow scan or test does not keep the screen open indefinitely.
TERMEN_IO_S = 2.0
# the eTimer step that collects the preparation result and applies settings on the enigma2 thread
PAS_CULEGERE_MS = 200
DOSAR_FILME = "movie"
# the locations where disks and sticks are mounted (stable names from Components/Harddisk.py, udev mounts, fstab);
# something else mounted from a disk (e.g., files linked in a container) is not a recording location
PREFIXE_LOCURI = ("/media/", "/run/media/", "/mnt/", "/autofs/")
# paths where realpath is safe on the enigma2 thread (local disks; /hdd is a symlink to /media/hdd), if the mount
# table does not show a network share there
PREFIXE_LOCALE = ("/media/", "/run/media/", "/mnt/", "/hdd/")
STILURI_CALE = ("<default>", "<current>", "<timer>")
# a file on vfat cannot exceed 4 GB: a recording stops there (note shown only on larger disks)
LIMITA_FAT = 4 * 1024 ** 3

# screen purpose: where the user came from (red button, a starting timer, timeshift, menu, or a
# recording just scheduled from the guide, list, or web)
SCOP_MENIU = "meniu"
SCOP_INREGISTRARE = "inregistrare"
SCOP_TEMPORIZATOR = "temporizator"
SCOP_TIMESHIFT = "timeshift"
SCOP_PROGRAMARE = "programare"
SCOPURI = (SCOP_MENIU, SCOP_INREGISTRARE, SCOP_TEMPORIZATOR, SCOP_TIMESHIFT, SCOP_PROGRAMARE)

# row actions
ACT_FOLOSESTE = "foloseste"
ACT_ACTUAL = "actual"
ACT_CONTINUA = "continua"
ACT_INCHIDE = "inchide"
# a stick or disk the receiver cannot read: the row opens the existing format screen
# (Screens/HarddiskSetup.py, with filesystem choice and its prompt); nothing is formatted here
ACT_FORMATEAZA = "formateaza"
# a stick set to read-only by the kernel: the row starts the existing check (Components/HdsDiscuri.verifica)
ACT_REPARA = "repara"
ACT_NUME_MEDIA = "nume_media"

# disk type (fisaDisc)
TIP_STICK = "stick"
TIP_DISC = "disc"
TIP_CARD = "card"
TIP_RETEA = "retea"
# how many disk cards fit in the screen details box, next to location explanations (5 rows)
FISE_PE_ECRAN = 3
# speed from /sys/.../speed (Mb/s) of the USB device -> negotiated link
LEGATURI_USB = {"1.5": "USB 1.1", "12": "USB 1.1", "480": "USB 2.0", "5000": "USB 3.0", "10000": "USB 3.1", "20000": "USB 3.2"}
SISTEME_FISIERE = {"vfat": "FAT32", "msdos": "FAT", "ntfs": "NTFS", "ntfs3": "NTFS", "fuseblk": "NTFS", "exfat": "exFAT"}
# reasons why a disk is not good, but free space can be read
MOTIVE_CU_SPATIU = ("numai_citire", "plin")

# decision after a scan (decizie())
DEC_BUN = "bun"             # location is a good disk: nothing to do
DEC_DISC = "disc"           # a disk is used automatically
DEC_INTREABA = "intreaba"   # multiple good disks, none remembered
DEC_NICIUNUL = "niciunul"   # no good disk why
# the disk was taken (in decizie and preparation; None = chosen by user from list)
DE_CE_RETINUT = "retinut"   # disk used last time
DE_CE_SINGUR = "singur"     # the only good connected disk
DE_CE_LIBER = "liber"       # for a timer, with multiple disks: the one with the most free space
DE_CE_ALES = "ales"         # chosen by user at prompt (screen opened from red button, timeshift, scheduling)
DE_CE_PORNIRE = "pornire"   # disk from which the image boots, no other disk remembered

# setting that remembers the recording disk (identitate())
SETARE_DISC = "hds_disc_inregistrari"
# notification ID with the "Recording location" screen (same as in RecordTimer.hdsVerificaDisc): a single screen
ID_ECRAN = "HdsFaraDisc"
ID_MESAJ = "HdsLocAles"
# how long the message after a background choice stays on screen (phrase and explanation with menu path)
MESAJ_FUNDAL_S = 10
# step and deadline for background choice
PAS_FUNDAL_MS = 250
TERMEN_FUNDAL_S = 90
FUNDAL_CITIRE = "citire"
FUNDAL_PREGATIRE = "pregatire"
# protection against a screen loop -> "location is good" -> red button -> screen: how many times the screen can close itself with
# "location is good" for the same location, within an interval
INCHIDERI_BUN = 3
INTERVAL_INCHIDERI_S = 10
# the remembered disk is taken automatically only if it has space for a recording (about a quarter of an hour on an HD
# channel); with less, standard rules apply (only good disk, prompt, for a timer the one with the most free space)
LIBER_MINIM_RETINUT = 1024 ** 3

_DISC_RX = re.compile(r"^(sd[a-z]+|hd[a-z]+|vd[a-z]+|mmcblk[0-9]+|nvme[0-9]+n[0-9]+)")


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


def _(text):
	try:
		import builtins
		return builtins._(text)
	except (AttributeError, ImportError, NameError):
		return text


def N_(text):
	"""Marker for xgettext (po/Makefile.am, --keyword=N_), no effect: table texts are translated upon use."""
	return text


PRIMA_FRAZA = {
	SCOP_MENIU: N_("Nu am unde să înregistrez."),
	SCOP_INREGISTRARE: N_("Nu am unde să înregistrez."),
	SCOP_TEMPORIZATOR: N_("O înregistrare programată nu poate porni: nu am unde să înregistrez."),
	SCOP_TIMESHIFT: N_("Nu am unde să salvez timeshift-ul."),
	SCOP_PROGRAMARE: N_("Nu am unde să salvez înregistrarea programată."),
}

# after "Connect a USB stick or external hard disk.": what happens when the user connects it
DUPA_CONECTARE = {
	SCOP_MENIU: "",
	SCOP_INREGISTRARE: N_("Când îl conectezi, pornesc singur înregistrarea."),
	SCOP_TEMPORIZATOR: N_("Când îl conectezi, înregistrarea programată pornește singură."),
	SCOP_TIMESHIFT: N_("Când îl conectezi, pornesc singur timeshift-ul."),
	SCOP_PROGRAMARE: N_("Conectează-l înainte de ora înregistrării."),
}


def _stocare():
	from Components import HdsStocare
	return HdsStocare


def marime(octeti):
	"""Decimal units, like the physical capacity beside the recording device."""
	if octeti is None:
		return ""
	n = max(0, float(octeti))
	for unit in ("B", "kB", "MB", "GB", "TB"):
		if n < 1000 or unit == "TB":
			break
		n /= 1000.0
	if unit == "B":
		return "%d B" % n
	from Components.HdsGrade import numar
	return "%s %s" % (numar(n, 1), unit)


def _cuPunct(fraza):
	"""Capital first letter and period at the end (textMotiv from HdsStocare gives a phrase fragment)."""
	fraza = (fraza or "").strip()
	if not fraza:
		return ""
	fraza = fraza[:1].upper() + fraza[1:]
	return fraza if fraza.endswith(".") else fraza + "."


def _canonic(cale, realpath=None):
	"""Real path, without "/" at the end (/hdd/movie/ and /media/hdd/movie are the same location via symlinks)."""
	if not cale:
		return ""
	try:
		return ((realpath or os.path.realpath)(cale).rstrip("/")) or "/"
	except (OSError, ValueError, TypeError):
		return cale.rstrip("/") or "/"


def _sub(cale, punct):
	"""path is a dot or inside it (both canonical)."""
	return bool(cale and punct) and (cale == punct or cale.startswith(punct.rstrip("/") + "/"))


def _tabel():
	from Components import HdsNavigator
	return HdsNavigator.readMountTable()


def _deRetea(cale, tabel):
	"""path is on a network share or under autofs, according to the mount table (text, without any disk access)."""
	from Components import HdsNavigator
	t = (cale or "").rstrip("/") or "/"
	if t == "/hdd" or t.startswith("/hdd/"):
		t = "/media/hdd" + t[4:]
	if t == "/autofs" or t.startswith("/autofs/"):
		return True
	punct = ""
	for k in tabel:
		if (t == k or t.startswith(k.rstrip("/") + "/")) and len(k) > len(punct):
			punct = k
	sursa, fel = tabel.get(punct, ("", ""))
	return HdsNavigator.isNetworkSource(sursa, fel) or fel == "autofs"


def _canonicSigur(cale, realpath=None, tabel=None):
	"""As _canonical, but realpath only on local disk paths; a network path remains text (without "/" at the end). For
	the enigma2 thread."""
	if not cale:
		return ""
	text = cale.rstrip("/") or "/"
	if realpath is not None:
		if tabel is not None and _deRetea(text, tabel):
			return text
		return _canonic(cale, realpath)
	if text == "/hdd" or text.startswith("/hdd/"):
		text = "/media/hdd" + text[4:]
	for c in _inventar["cand"]:
		punct = c["punct"].rstrip("/")
		if _sub(text, punct):
			return (c.get("real") or punct).rstrip("/") + text[len(punct):]
	return text


# ------------------------------------------------------------------ disks

def discul(dispozitiv):
	"""sda1 -> sda, mmcblk1p1 -> mmcblk1 (disk from /sys/block)."""
	m = _DISC_RX.match(dispozitiv or "")
	return m.group(1) if m else ""


def esteAmovibil(dispozitiv, citeste=None):
	"""/sys/block/<disk>/removable: 1 for sticks, 0 for hard disks; None if unknown."""
	d = discul(dispozitiv)
	if not d:
		return None
	try:
		if citeste is not None:
			text = citeste("/sys/block/%s/removable" % d)
		else:
			with open("/sys/block/%s/removable" % d) as f:
				text = f.read()
		return text.strip() == "1"
	except (IOError, OSError, ValueError):
		return None


def etichetaDinMontare(real, dispozitiv):
	"""Disk label, from udev mount: /run/media/<label>-<device> (Components/Harddisk.py); empty
	string for other mounts, for a disk without a label (/run/media/sda1), and for FAT "NO NAME"."""
	cale = (real or "").rstrip("/")
	baza, sufix = os.path.basename(cale), "-%s" % (dispozitiv or "")
	if not dispozitiv or not cale.startswith("/run/media/") or len(baza) <= len(sufix) or not baza.endswith(sufix):
		return ""
	eticheta = baza[:-len(sufix)].strip()
	return "" if eticheta.upper().replace("_", " ") == "NO NAME" else eticheta


def etichetaDispozitiv(dispozitiv, real=""):
	"""Filesystem label, including when the mount does not contain it in the name."""
	try:
		from Components.Harddisk import deviceLabel
		eticheta = deviceLabel(dispozitiv) if dispozitiv else ""
	except (ImportError, AttributeError):
		eticheta = ""
	return eticheta or etichetaDinMontare(real, dispozitiv)


_numeInfo = {}


def numeMedia(dispozitiv, hm=None):
	"""Same name choices from /media for TV and web page."""
	gol = {"valoare": "", "alegeri": [], "amanat": False, "mesaj": ""}
	if not dispozitiv:
		return gol
	try:
		if hm is None:
			from Components.Harddisk import harddiskmanager as hm
		if threading.current_thread() is not threading.main_thread():
			info = hm.mediaNameInfo(dispozitiv)
			_numeInfo[dispozitiv] = info
			return info
		if dispozitiv in _numeInfo:
			return dict(_numeInfo[dispozitiv])
		from Components import HdsStocareDisc
		rez = HdsStocareDisc.cere(("nume-media-info", dispozitiv), lambda: hm.mediaNameInfo(dispozitiv),
			termen=TERMEN_IO_S, varsta=VARSTA_STARE)
		return rez.get("valoare") or gol
	except (ImportError, AttributeError):
		return gol


_numeLucru = None


def alegeNumeMedia(dispozitiv, nume, hm=None, oferta=None):
	"""Saves the choice via the disk manager; it verifies the name and disk usage."""
	global _numeLucru
	from Components import HdsStocareDisc
	if _numeLucru is not None and HdsStocareDisc.activ(("nume-media-salveaza", _numeLucru["id"])):
		return {"result": False, "message": _("Se salvează alegerea..."), "in_lucru": False,
			"dispozitiv": dispozitiv}
	try:
		manager_dat = hm is not None
		if hm is None:
			from Components.Harddisk import harddiskmanager as hm
		_numeLucru = {"dispozitiv": dispozitiv, "nume": nume, "hm": hm, "oferta": oferta, "id": time.monotonic()}
		pana = _numeLucru["id"] + TERMEN_IO_S
		optiuni = {"oferta": oferta} if oferta is not None else {}
		if not manager_dat:
			optiuni["valid"] = lambda: time.monotonic() < pana
		salveaza = lambda: hm.setMediaName(dispozitiv, nume, **optiuni)
		HdsStocareDisc.cere(("nume-media-salveaza", _numeLucru["id"]), salveaza,
			termen=TERMEN_IO_S, varsta=3600)
		return stareNumeMedia()
	except (ImportError, AttributeError):
		return {"result": False, "message": _("Numele nu se poate schimba acum."), "amanat": False}


def stareNumeMedia():
	if _numeLucru is None:
		return None
	from Components import HdsStocareDisc
	l = _numeLucru
	rez = HdsStocareDisc.stare(("nume-media-salveaza", l["id"]))
	if rez is None:
		return {"result": False, "message": _("Numele nu se poate schimba acum."), "in_lucru": False,
			"dispozitiv": l["dispozitiv"]}
	if rez["stare"] == "asteapta":
		return {"result": True, "message": _("Se salvează alegerea..."), "in_lucru": True,
			"dispozitiv": l["dispozitiv"]}
	if rez["stare"] != "gata":
		return {"result": False, "message": _("Discul nu răspunde."), "in_lucru": False,
			"dispozitiv": l["dispozitiv"]}
	valoare = rez["valoare"]
	if valoare.get("result") and l["dispozitiv"] in _numeInfo and (l.get("oferta") is None or
		_numeInfo[l["dispozitiv"]].get("oferta") == l["oferta"]):
		info = dict(_numeInfo[l["dispozitiv"]])
		info.update(valoare=l["nume"], amanat=bool(valoare.get("amanat")), mesaj=valoare.get("message") or "")
		_numeInfo[l["dispozitiv"]] = info
	return dict(valoare, in_lucru=False, dispozitiv=l["dispozitiv"])


def mutaCaiMedia(vechi, nou, config=None, configfile=None, temporizatoare=None):
	"""Keeps chosen folders and schedules when a name disappears from /media. Only the exact path and its folders.
	`temporizatoare`: RecordTimer object (timer_list, saveTimer), without changing already prepared files."""
	vechi, nou = (vechi or "").rstrip("/"), (nou or "").rstrip("/")
	if not vechi or not nou or vechi == nou:
		return []
	if config is None:
		config = getattr(_modulSetari(), "config", None)

	def muta(cale):
		if isinstance(cale, str) and (cale == vechi or cale.startswith(vechi + "/")):
			return nou + cale[len(vechi):]
		return cale

	schimbate = []
	for sectiune, nume_setari in (("usage", ("default_path", "instantrec_path", "timer_path", "timeshift_path",
			"allowed_timeshift_paths")), ("movielist", ("videodirs", "last_videodir"))):
		try:
			grup = getattr(config, sectiune)
		except (AttributeError, KeyError):
			continue
		for nume in nume_setari:
			try:
				element = getattr(grup, nume)
				valoare = element.value
			except (AttributeError, KeyError):
				continue
			dest = [muta(cale) for cale in valoare] if isinstance(valoare, (list, tuple)) else muta(valoare)
			if isinstance(valoare, tuple):
				dest = tuple(dest)
			if dest != valoare:
				element.value = dest
				element.save()
				schimbate.append(nume)
	if schimbate:
		if configfile is None:
			configfile = getattr(_modulSetari(), "configfile", None)
		if configfile is not None:
			configfile.save()
	if temporizatoare is None:
		navigare = getattr(sys.modules.get("NavigationInstance"), "instance", None)
		temporizatoare = getattr(navigare, "RecordTimer", None)
	programari_schimbate = False
	for timer in list(getattr(temporizatoare, "timer_list", None) or []):
		cale = getattr(timer, "dirname", None)
		dest = muta(cale)
		if dest != cale:
			timer.dirname = dest
			programari_schimbate = True
	if programari_schimbate:
		temporizatoare.saveTimer()
		schimbate.append("temporizatoare")
	return schimbate


def numeDispozitiv(descriere, dispozitiv, amovibil=None, eticheta="", cale=None):
	"""Name shown to the user: disk label, when it has one ("HD SATELIT (sda1)"); otherwise the model read from the device
	("Cruzer Blade (sda1)"), or its type ("USB Stick (sda1)", "Hard disk (sdb1)") when the model is missing or
	generic, meaningless to the user ("USB_DRIVE", "Flash Disk"; Components/HdsNavigator.isGenericModel, same type
	as in the file navigator)."""
	if cale:
		try:
			from Components.Harddisk import storagePathName
			text = storagePathName(cale, dispozitiv)
			if text != cale:
				return text
		except ImportError:
			pass
	from Components import HdsNavigator
	model = (descriere or "").split(" (Partition")[0].strip()
	if eticheta:
		model = eticheta
	elif not model or model.startswith("External Storage") or HdsNavigator.isGenericModel(model):
		model = _("USB Stick") if amovibil else _("Harddisk")
	else:
		# descriptions of fixed locations in Components/Harddisk.py ("Harddisk", "USB Stick", "Card") have translations;
		# in models read from /sys, "_" replaces space
		model = _(model).replace("_", " ")
	if dispozitiv:
		return "%s (%s)" % (model, dispozitiv)
	return model


def felDisc(dispozitiv, amovibil=None):
	"""Disk type, by name and /sys/block/<disk>/removable; empty string when unknown."""
	if (dispozitiv or "").startswith("mmcblk"):
		return TIP_CARD
	if amovibil is None:
		return ""
	return TIP_STICK if amovibil else TIP_DISC


def legatura(dispozitiv, realpath=None, citeste=None):
	"""USB 2.0, USB 3.0, SATA or empty string: negotiated speed of the USB device (speed file, going up from the disk folder in /sys),
	ATA port; empty string when it cannot be determined for sure. Only /sys, so it works on the enigma2 thread."""
	d = discul(dispozitiv)
	if not d or d.startswith("mmcblk"):
		return ""
	citeste = citeste or _stocare()._citesteSys
	try:
		cale = (realpath or os.path.realpath)("/sys/block/%s/device" % d)
		if "/usb" not in cale:
			return "SATA" if re.search(r"/ata[0-9]+/", cale + "/") else ""
		while "/usb" in cale:
			viteza = citeste(cale + "/speed")
			if viteza:
				return LEGATURI_USB.get(viteza.strip(), "")
			cale = cale.rsplit("/", 1)[0]
	except Exception as eroare:
		print("[HdsLocInregistrari] legatura lui %s: %s" % (d, eroare))
	return ""


def _textFel(tip):
	return {TIP_STICK: _("USB Stick"), TIP_DISC: _("Harddisk"), TIP_CARD: _("Card"), TIP_RETEA: _("Rețea")}.get(tip, "")


def fisaDisc(d, cu_liber=True):
	"""What the disk is, in short: type, link, filesystem, free space and size (`cu_liber`: web page table has them
	in their column), if the image boots from it."""
	parti = [_textFel(d.get("tip")), d.get("legatura") or ""]
	if d.get("eticheta"):
		parti.append(_("eticheta %s") % d["eticheta"])
	fel = d.get("fel") or ""
	parti.append(SISTEME_FISIERE.get(fel, fel))
	if cu_liber and d.get("liber") is not None:
		parti.append(_("liber %s din %s") % (marime(d["liber"]), marime(d.get("total"))))
	elif cu_liber and d.get("total"):
		parti.append(marime(d["total"]))
	if d.get("imagine"):
		parti.append(_("de aici pornește imaginea"))
	return ", ".join(x for x in parti if x)


def _marimeNecitit(dispozitiv, citeste=None):
	"""Size of an unmounted partition, from /sys/class/block/<partition>/size (on old sysfs /sys/block/<disk>/<partition>; 512-byte sectors), or None."""
	try:
		# 0.8.0 (MNT1): also on old sysfs (Vu+ Duo2): /sys/block/<disk>/<partition>
		text = (citeste or _stocare()._citesteSys)(_blocuri().sysBlockPath(dispozitiv) + "/size")
		return int(text) * 512 if text else None
	except (ValueError, TypeError, AttributeError):
		return None


def _uuidDin(dispozitiv):
	"""Filesystem UUID from /dev/<device> (Components/Harddisk.deviceUuid: udev links from
	/dev/disk/by-uuid, without process), or None."""
	if not dispozitiv:
		return None
	try:
		from Components.Harddisk import deviceUuid
	except ImportError:
		return None
	try:
		return deviceUuid(dispozitiv)
	except Exception:
		return None


def identitate(dispozitiv, real, uuid=None):
	""""uuid:<UUID>" or, when UUID is unknown, "loc:<real mount path>" (on receiver /run/media/<label>-sda1). Stable names
	(/media/usb, /media/usb2) are not good here: they depend on the order in which disks appear."""
	u = (uuid or _uuidDin)(dispozitiv) if dispozitiv else None
	if u:
		return "uuid:%s" % u
	return ("loc:%s" % real) if real else ""


def _locRetea(punct):
	"""(id, name, type) of a network location good for recordings, mounted at point, or None."""
	try:
		from Components import HdsStocareRetea
		return HdsStocareRetea.pentruInregistrari(punct)
	except Exception:
		return None


def _candidatiPeFir(hm=None, tabel=None, realpath=None, citeste=None, uuid=None):
	"""[{point, real, device, name, type, id}] for mounted partitions that can be recorded on. `punct` is the
	stable name (/media/hdd, /media/usb, ...) from Components/Harddisk.py; taken once for the same real location; only
	under PREFIXE_LOCURI. `id` is identity() (the remembered disk)."""
	if hm is None:
		from Components.Harddisk import harddiskmanager as hm
	from Components import HdsNavigator
	if tabel is None:
		tabel = HdsNavigator.readMountTable()
	in_memorie = _stocare().FS_IN_MEMORIE
	rez = []
	vazute = set()
	try:
		partitii = list(hm.getMountedPartitions())
	except Exception as eroare:
		print("[HdsLocInregistrari] lista partitiilor: %s" % eroare)
		return rez
	for p in partitii:
		punct = (getattr(p, "mountpoint", None) or "").rstrip("/")
		if not punct:
			continue
		# network shares exit before realpath (lstat on a dead share can block the enigma2 thread); an unmounted autofs
		# location also exits (realpath would mount it)
		sursa, fel = tabel.get(punct, ("", ""))
		if HdsNavigator.isNetworkSource(sursa, fel):
			# a network location mounted from Network Locations and passed the write and speed test
			# (Components/HdsStocareRetea.pentruInregistrari, text and memory only): without realpath
			retea = _locRetea(punct)
			if retea is not None and punct not in vazute:
				vazute.add(punct)
				rez.append({"punct": punct, "real": punct, "dispozitiv": "", "nume": retea[1], "fel": fel,
					"id": "retea:" + retea[0], "tip": TIP_RETEA, "legatura": "", "imagine": False, "eticheta": ""})
			continue
		if fel in in_memorie or fel == "autofs":
			continue
		real = _canonic(punct, realpath)
		if real == "/" or not any((x + "/").startswith(pr) for x in (punct, real) for pr in PREFIXE_LOCURI):
			continue
		sursa, fel = tabel.get(real, (sursa, fel))
		if HdsNavigator.isNetworkSource(sursa, fel) or fel in in_memorie:
			continue
		if real in vazute:
			continue
		vazute.add(real)
		dispozitiv = getattr(p, "device", None) or ""
		amovibil = getattr(p, "removable", None)
		if amovibil is None and dispozitiv:
			amovibil = esteAmovibil(dispozitiv, citeste)
		eticheta = etichetaDispozitiv(dispozitiv, real)
		rez.append({
			"punct": punct,
			"real": real,
			"dispozitiv": dispozitiv,
			# the startup disk has its name, translated now: isGenericModel (Latin letters only) would take it in Russian as a
			# meaningless model, and the partition description is made at load
			"nume": "%s (%s)" % (_("Discul de pornire"), dispozitiv) if getattr(p, "system_disk", False) else
				numeDispozitiv(getattr(p, "description", ""), dispozitiv, amovibil, eticheta, punct),
			"eticheta": eticheta,
			"fel": fel,
			"id": identitate(dispozitiv, real, uuid),
			"tip": felDisc(dispozitiv, amovibil),
			"legatura": legatura(dispozitiv, citeste=citeste) if dispozitiv else "",
			"imagine": bool(getattr(p, "system_disk", False)),
			# HDD0312A: the stick from which a ZGEMMA boots holds /media/hdd only as a backup; in decizie it is a regular disk
			"rezerva": bool(getattr(p, "fallback", False)),
			"eroare_montare": dict((getattr(hm, "mount_errors", None) or {}).get(dispozitiv) or {}),
		})
	return rez


def _necititePeFir(hm=None, fel_fs=None):
	"""[{device, name}] for USB partitions that no one has mounted and are no longer pending (udev does
	not know their filesystem, and the own mount from Components/Harddisk.py gave up)."""
	if hm is None:
		from Components.Harddisk import harddiskmanager as hm
	if fel_fs is None:
		from Components.Harddisk import deviceFsType as fel_fs
	try:
		from Components.Harddisk import NOT_MOUNTED_FS
	except ImportError:
		NOT_MOUNTED_FS = ("swap",)
	rez = []
	asteptare = getattr(hm, "pending", None) or {}
	ocupate = set(getattr(hm, "busy", None) or {}) | set(getattr(hm, "mount_timers", None) or {})
	for dispozitiv in sorted(asteptare.keys()):
		if discul(dispozitiv) == getattr(hm, "system_disk", None):
			continue
		p = asteptare[dispozitiv]
		if discul(dispozitiv) == getattr(hm, "system_disk", None) or getattr(p, "system_disk", False):
			continue
		if not getattr(p, "usb", False) or getattr(p, "has_partitions", False) or getattr(p, "is_cdrom", False):
			continue
		if dispozitiv in ocupate:
			continue
		try:
			fel = fel_fs(dispozitiv)
		except Exception:
			fel = None
		if fel in NOT_MOUNTED_FS:
			continue
		amovibil = getattr(p, "removable", None)
		eticheta = etichetaDispozitiv(dispozitiv)
		rez.append({
			"dispozitiv": dispozitiv,
			"nume": numeDispozitiv(getattr(p, "description", ""), dispozitiv, amovibil, eticheta),
			"eticheta": eticheta,
			"fel": fel or "",
			"tip": felDisc(dispozitiv, amovibil),
			"legatura": legatura(dispozitiv),
			"total": _marimeNecitit(dispozitiv),
			"eroare_montare": dict((getattr(hm, "mount_errors", None) or {}).get(dispozitiv) or {}),
		})
	return rez


_inventar = {"cand": [], "necit": []}


def candidati(hm=None, tabel=None, realpath=None, citeste=None, uuid=None):
	"""The screen uses the last scan inventory; the real scan runs only in the background."""
	if any(v is not None for v in (hm, tabel, realpath, citeste, uuid)):
		return _candidatiPeFir(hm, tabel, realpath, citeste, uuid)
	return [dict(c) for c in _inventar["cand"]]


def necitite(hm=None, fel_fs=None):
	if hm is not None or fel_fs is not None:
		return _necititePeFir(hm, fel_fs)
	return [dict(c) for c in _inventar["necit"]]


# ------------------------------------------------------------------ current location

def locInregistrari(config=None, preferat=None, poateScrie=None):
	"""Folder where a recording started now with the red button would go, following the same rule as
	InfoBarInstantRecord.instantRecord: the instant recording location, or the default location if that is missing."""
	if config is None:
		from Components.config import config
	valoare = config.usage.instantrec_path.value
	cale = preferat(valoare) if preferat is not None else _caleSetare(valoare, config)
	if not cale or (poateScrie is not None and not poateScrie(cale)):
		cale = config.usage.default_path.value
	return cale


def _caleSetare(valoare, config):
	if valoare == "<default>":
		return None
	if valoare in ("<current>", "<timer>"):
		nume = "last_videodir" if valoare == "<current>" else "last_timer_videodir"
		try:
			return getattr(config.movielist, nume).value
		except (AttributeError, KeyError):
			return None
	return valoare


def locTimeshift(config=None):
	if config is None:
		from Components.config import config
	return config.usage.timeshift_path.value


def locTemporizator(dirname=None, config=None, poateScrie=None):
	"""Where a scheduled recording would go now: its folder, if it can be written to, otherwise the default location (like
	RecordTimerEntry.calculateFilename)."""
	if config is None:
		from Components.config import config
	cale = _caleSetare(dirname, config)
	if cale and (poateScrie is None or poateScrie(cale)):
		return cale
	return config.usage.default_path.value


def _modulSetari():
	"""Components.config, if loaded. Enigma2 loads it at startup, before any screen; without it (PC
	tests) it does not try an import at every call: texte() runs at every screen clock tick, and a failed
	import searches all paths again."""
	return sys.modules.get("Components.config")


def setareDisc(config=None):
	"""config.usage.hds_disc_inregistrari: identity of the disk last used for recordings. Defined here,
	at first use (ConfigSubsection loads the saved value then); None when settings cannot be used (PC
	tests without Components.config)."""
	if config is None:
		config = getattr(_modulSetari(), "config", None)
		if config is None:
			return None
	u = getattr(config, "usage", None)
	if u is None:
		return None
	try:
		return getattr(u, SETARE_DISC)
	except (AttributeError, KeyError):
		pass
	ConfigText = getattr(_modulSetari(), "ConfigText", None)
	if ConfigText is None:
		return None
	try:
		setattr(u, SETARE_DISC, ConfigText(default=""))
		return getattr(u, SETARE_DISC)
	except Exception as eroare:
		print("[HdsLocInregistrari] setarea discului: %s" % eroare)
		return None


def discRetinut(config=None):
	"""Identity of the remembered disk, or ""."""
	s = setareDisc(config)
	try:
		return (s.value or "") if s is not None else ""
	except Exception:
		return ""


def _identitateProvizorie(veche, noua):
	"""A temporary scan without UUID cannot replace an already remembered UUID.
	We do not deduce identity from the mount path: another disk might be there
	now. The next background inventory can confirm the UUID, without waiting here.
	"""
	return (veche or "").startswith("uuid:") and (noua or "").startswith("loc:")


def _poateScrie(cale):
	try:
		return os.path.isdir(cale) and os.access(cale, os.W_OK)
	except (OSError, TypeError, ValueError):
		return False


# ------------------------------------------------------------------ reading (on a thread)

def _spatiu(cale, statvfs=None):
	statvfs = statvfs or getattr(os, "statvfs", None)
	try:
		s = statvfs(cale)
		return int(s.f_bavail) * int(s.f_frsize), int(s.f_blocks) * int(s.f_frsize)
	except Exception:
		return None, None


def citesteStare(cand, cale_loc, verifica=None, statvfs=None, isdir=None, realpath=None):
	"""The actual scan (touches disks, so only on a thread): {loc, disks}. `cand` is the list from candidati(). loc["punct"]:
	the disk currently being saved to (location is good); loc["pe_disc"]: the disk the location leads to, even when the location
	is not good (e.g., /hdd/movie/ on the stick on /media/hdd, without the movie folder)."""
	verifica = verifica or _stocare().verificaDisc
	isdir = isdir or os.path.isdir
	real_loc = _canonic(cale_loc, realpath)
	bun, motiv = verifica(cale_loc)
	loc = {"cale": cale_loc, "bun": bool(bun), "motiv": motiv, "liber": None, "total": None, "punct": None,
		"pe_disc": None}
	if bun:
		loc["liber"], loc["total"] = _spatiu(cale_loc, statvfs)
	discuri = []
	for c in cand:
		d = dict(c)
		b, m = verifica(c["punct"] + "/")
		d["bun"], d["motiv"] = bool(b), m
		d["liber"], d["total"] = _spatiu(c["punct"], statvfs) if b or m in MOTIVE_CU_SPATIU else (None, None)
		if m == "numai_citire" and c.get("dispozitiv"):
			# protected by its switch (/sys/block/<disk>/ro): the check would be useless
			d["protejat"] = _stocare()._citesteSys("/sys/block/%s/ro" % discul(c["dispozitiv"])) == "1"
		try:
			d["are_movie"] = bool(isdir(c["punct"] + "/" + DOSAR_FILME))
		except (OSError, TypeError, ValueError):
			d["are_movie"] = False
		pe_el = _sub(real_loc, c.get("real") or _canonic(c["punct"], realpath))
		d["folosit"] = bool(bun) and pe_el
		if d["folosit"]:
			loc["punct"] = c["punct"]
		if pe_el and loc["pe_disc"] is None:
			loc["pe_disc"] = c["punct"]
		discuri.append(d)
	return {"loc": loc, "discuri": discuri}


_zavor = threading.Lock()
_citire = {"rez": None, "cheie": None, "timp": 0.0, "in_lucru": False, "esec": 0.0,
	"inceput": 0.0, "expirat": False, "generatie": 0}


def _citesteCompleta(cand, cale_loc):
	cand = _candidatiPeFir()
	necit = _necititePeFir()
	for c in cand:
		c["nume_media"] = numeMedia(c.get("dispozitiv"))
	with _zavor:
		if not _citire["expirat"] and time.monotonic() - _citire["inceput"] < TERMEN_IO_S:
			_inventar["cand"], _inventar["necit"] = list(cand), list(necit)
	rez = citesteStare(cand, cale_loc)
	rez["cand"], rez["necit"] = cand, necit
	return rez


def _stareTermen(cand, cale_loc):
	cand = candidati() or cand
	return {"loc": {"cale": cale_loc, "bun": False, "motiv": "termen", "liber": None, "total": None,
		"punct": None, "pe_disc": None}, "discuri": [dict(c, bun=False, motiv="termen", liber=None,
			total=None, are_movie=None, folosit=False) for c in cand], "cand": list(cand),
		"necit": necitite(), "termen": True}


def _citesteSiTine(cheie, cand, cale_loc, citeste):
	with _zavor:
		generatie = _citire["generatie"]
	try:
		rez = citeste(cand, cale_loc)
	except Exception as eroare:
		print("[HdsLocInregistrari] citirea discurilor: %s" % eroare)
		rez = None
	with _zavor:
		if generatie != _citire["generatie"]:
			return
		if _citire["expirat"] or (_citire["inceput"] and time.monotonic() - _citire["inceput"] >= TERMEN_IO_S):
			_citire["expirat"] = True
			_citire["in_lucru"] = False
			return
		if rez is not None:
			_citire["rez"] = rez
			_citire["cheie"] = cheie
			_citire["timp"] = time.time()
			_citire["esec"] = 0.0
			if "cand" in rez:
				_inventar["cand"] = list(rez["cand"])
				_inventar["necit"] = list(rez.get("necit") or [])
		else:
			_citire["esec"] = time.time()
			_citire["expirat"] = True
		_citire["in_lucru"] = False


def _pornesteFir(tinta, *argumente):
	fir = threading.Thread(target=tinta, args=argumente)
	fir.daemon = True
	fir.start()


def _cheie(cand, cale_loc):
	return (cale_loc, tuple((c["punct"], c.get("dispozitiv")) for c in cand))


def cereStare(cand, cale_loc, din_nou=False, acum=None, citeste=None, porneste=None):
	"""Gives the result from memory immediately even if the scan is in progress. The first request or din_nou starts a thread. After the
	deadline, it does not wait and does not restart the scan itself. A blocked thread is not duplicated."""
	acum = time.time() if acum is None else acum
	cheie = _cheie(cand, cale_loc) if citeste is not None else (cale_loc, "inventar")
	with _zavor:
		if din_nou and not _citire["in_lucru"]:
			_citire["expirat"] = False
		if _citire["in_lucru"] and time.monotonic() - _citire["inceput"] >= TERMEN_IO_S:
			_citire["expirat"] = True
		if _citire["expirat"]:
			return _stareTermen(cand, cale_loc), False
		rez = _citire["rez"] if _citire["cheie"] == cheie else None
		vechi = rez is None or din_nou
		pornesc = vechi and not _citire["in_lucru"]
		if pornesc:
			_citire["in_lucru"] = True
			_citire["inceput"] = time.monotonic()
		in_lucru = _citire["in_lucru"]
	if pornesc:
		try:
			(porneste or _pornesteFir)(_citesteSiTine, cheie, list(cand), cale_loc, citeste or _citesteCompleta)
		except Exception as eroare:
			print("[HdsLocInregistrari] firul de citire nu a pornit: %s" % eroare)
			with _zavor:
				_citire["in_lucru"] = False
				_citire["expirat"] = True
			in_lucru = False
	return rez, in_lucru


def uitaCitirea():
	"""After a change (disk chosen, disk inserted or removed): the next request scans again."""
	with _zavor:
		if not _citire["in_lucru"]:
			_citire["expirat"] = False
			_citire["inceput"] = 0.0
			_citire["generatie"] += 1
		_citire["rez"] = None
		_citire["cheie"] = None
		_citire["timp"] = 0.0
		_citire["esec"] = 0.0


# ------------------------------------------------------------------ preparing the chosen disk (on a thread)

def motivEroare(eroare):
	"""Reason for a write error, after errno: "file" (movie exists but is not a folder), "full", "numai_citire"
	(stick write-protected or mounted read-only after errors), otherwise "write"."""
	import errno
	return {
		errno.EEXIST: "fisier",
		errno.ENOTDIR: "fisier",
		errno.ENOSPC: "plin",
		errno.EROFS: "numai_citire",
	}.get(getattr(eroare, "errno", None), "scriere")


def pregatesteDisc(punct, cale_timeshift, ultimul_dosar, verifica=None, isdir=None, mkdir=None):
	"""Creates the movie folder on the chosen disk, if missing (without deleting or formatting anything), and verifies it.
	Returns {good, reason, folder, created, timeshift_bun, ultimul_bun, error}."""
	proba_scriere = verifica is None
	verifica = verifica or _stocare().verificaDisc
	isdir = isdir or os.path.isdir
	mkdir = mkdir or os.mkdir
	dosar = punct.rstrip("/") + "/" + DOSAR_FILME
	rez = {"dosar": dosar + "/", "facut": False, "bun": False, "motiv": "", "eroare": "", "timeshift_bun": False,
		"ultimul_bun": False}
	bun, motiv = verifica(punct.rstrip("/") + "/")
	if not bun:
		rez["motiv"] = motiv
		return rez
	try:
		if not isdir(dosar):
			mkdir(dosar, 0o755)
			rez["facut"] = True
	except (OSError, IOError) as eroare:
		rez["motiv"] = motivEroare(eroare)
		# technical text (in English) goes only to the log; the user sees the reason (textMotivDisc)
		rez["eroare"] = str(eroare)[:160]
		print("[HdsLocInregistrari] %s: %s" % (dosar, eroare))
		return rez
	bun, motiv = verifica(dosar + "/")
	rez["bun"], rez["motiv"] = bool(bun), motiv
	if bun and proba_scriere:
		try:
			import tempfile
			fd, cale_proba = tempfile.mkstemp(prefix=".hds-proba-", dir=dosar)
			try:
				if os.write(fd, b"\0" * 4096) != 4096:
					raise OSError("proba de scriere incompleta")
				os.fsync(fd)
			finally:
				os.close(fd)
				os.unlink(cale_proba)
		except (OSError, IOError) as eroare:
			rez["bun"], rez["motiv"] = False, motivEroare(eroare)
			return rez
	if cale_timeshift:
		rez["timeshift_bun"] = bool(verifica(cale_timeshift)[0])
	try:
		rez["ultimul_bun"] = bool(ultimul_dosar) and bool(isdir(ultimul_dosar))
	except (OSError, TypeError, ValueError):
		rez["ultimul_bun"] = False
	return rez


def _adaugaLoc(element, cale, realpath=None, tabel=None):
	"""Add path to ConfigLocations list if not already present (setValue preserves hidden locations of
	currently removed disks)."""
	valoare = list(element.value)
	real = _canonicSigur(cale, realpath, tabel)
	if any(_canonicSigur(v, realpath, tabel) == real for v in valoare):
		return False
	element.value = valoare + [cale]
	element.save()
	return True


def aplicaLoc(punct, pregatire, scop=SCOP_MENIU, config=None, configfile=None, realpath=None, tabel=None, ident=None,
		ales_de_om=False):
	"""On enigma2 thread: settings for the chosen disk after preparation. Returns list of changed settings; in
	preparation["dosar_setare"] sets the recording folder as written in settings (/hdd/movie/ remains /hdd/movie/), so
	texts write the path the same everywhere. `ident` (identity()) becomes the remembered disk."""
	if config is None:
		from Components.config import config
	if configfile is None:
		from Components.config import configfile
	def locul(cale):
		# on enigma2 thread only safe realpath: network paths in settings remain text
		return _canonicSigur(cale, realpath, tabel)
	u = config.usage
	dosar = pregatire["dosar"]
	real_dosar = locul(dosar)
	real_punct = locul(punct)
	schimbate = []
	if locul(u.default_path.value) != real_dosar:
		u.default_path.value = dosar
		u.default_path.save()
		schimbate.append("default_path")
	for nume in ("instantrec_path", "timer_path"):
		element = getattr(u, nume)
		v = element.value
		if v == "<default>":
			continue
		if v not in STILURI_CALE and _sub(locul(v), real_punct):
			continue
		element.value = "<default>"
		element.save()
		schimbate.append(nume)
	# timeshift moves to the chosen disk only if its current location is not a good disk (or if the user came from there)
	if scop == SCOP_TIMESHIFT or not pregatire.get("timeshift_bun"):
		loc_ts = punct.rstrip("/") + "/"
		if locul(u.timeshift_path.value) != real_punct:
			u.timeshift_path.value = loc_ts
			u.timeshift_path.save()
			schimbate.append("timeshift_path")
		if _adaugaLoc(u.allowed_timeshift_paths, loc_ts, realpath, tabel):
			schimbate.append("allowed_timeshift_paths")
	try:
		ml = config.movielist
		if _adaugaLoc(ml.videodirs, u.default_path.value, realpath, tabel):
			schimbate.append("videodirs")
		if not pregatire.get("ultimul_bun") and locul(ml.last_videodir.value) != real_dosar:
			ml.last_videodir.value = u.default_path.value
			ml.last_videodir.save()
			schimbate.append("last_videodir")
	except (AttributeError, KeyError):
		# config.movielist exists only after loading Screens/MovieSelection.py (ConfigSubsection gives KeyError
		# for a missing key)
		pass
	if ident:
		s = setareDisc(config)
		# Explicit choice replaces the old disk even if the new UUID is missing.
		if s is not None and s.value != ident and (ales_de_om or not _identitateProvizorie(s.value, ident)):
			s.value = ident
			s.save()
			schimbate.append(SETARE_DISC)
	if schimbate:
		configfile.save()
	pregatire["dosar_setare"] = u.default_path.value
	print("[HdsLocInregistrari] recordings on %s (%s), changed: %s" % (punct, dosar, ", ".join(schimbate) or "-"))
	return schimbate


_lucru = {"stare": None, "punct": None, "nume": None, "scop": SCOP_MENIU, "rez": None, "aplicat": False,
	"schimbate": [], "timp": 0.0, "id": "", "de_ce": None, "inceput": 0.0, "fir_activ": False,
	"generatie": 0}
_ceasuri = []       # eTimer that collects the preparation (kept here, otherwise GC would collect it)
LUCRU_GATA = "gata"
LUCRU_IN_LUCRU = "in_lucru"
LUCRU_EROARE = "eroare"


def _pregatesteSiTine(punct, cale_timeshift, ultimul_dosar, pregateste):
	with _zavor:
		generatie = _lucru["generatie"]
	try:
		rez = pregateste(punct, cale_timeshift, ultimul_dosar)
	except Exception as eroare:
		print("[HdsLocInregistrari] pregatirea lui %s: %s" % (punct, eroare))
		rez = {"bun": False, "motiv": "scriere", "eroare": str(eroare)[:160], "dosar": punct.rstrip("/") + "/movie/"}
	with _zavor:
		if generatie != _lucru["generatie"]:
			return
		_lucru["fir_activ"] = False
		if _lucru["stare"] != LUCRU_IN_LUCRU or time.monotonic() - _lucru["inceput"] >= TERMEN_IO_S:
			_lucru["rez"] = {"bun": False, "motiv": "termen"}
			_lucru["stare"] = LUCRU_EROARE
			return
		_lucru["rez"] = rez
		_lucru["stare"] = LUCRU_GATA if rez.get("bun") else LUCRU_EROARE


def _ceasEnigma(functie):
	from enigma import eTimer
	ceas = eTimer()
	ceas.callback.append(functie)
	return ceas


def foloseste(punct, cand, scop=SCOP_MENIU, config=None, pregateste=None, porneste=None, ceas=None, de_ce=None):
	"""Starts preparation of disk `punct` (one of candidates()). (True, "") if it started, otherwise (False, reason in
	plain language). On thread enigma2. `de_ce` (DE_CE_*) tells the texts after whether the receiver took the disk by
	itself or the user chose it at the prompt (None: chosen from menu or web page)."""
	alesi = [c for c in cand if c["punct"] == punct]
	if not alesi:
		return False, _("Discul ales nu mai este conectat. Alege din nou.")
	if config is None:
		from Components.config import config
	try:
		ultimul = config.movielist.last_videodir.value
	except (AttributeError, KeyError):
		ultimul = ""
	with _zavor:
		if _lucru["stare"] == LUCRU_IN_LUCRU or _lucru["fir_activ"]:
			return False, _("Se pregătește deja un disc. Așteaptă puțin.")
		_lucru.update({"stare": LUCRU_IN_LUCRU, "punct": punct, "nume": alesi[0]["nume"], "scop": scop, "rez": None,
			"aplicat": False, "schimbate": [], "timp": time.time(), "id": alesi[0].get("id") or "", "de_ce": de_ce,
			"inceput": time.monotonic(), "fir_activ": True, "generatie": _lucru["generatie"] + 1})
	try:
		(porneste or _pornesteFir)(_pregatesteSiTine, punct, config.usage.timeshift_path.value, ultimul,
			pregateste or pregatesteDisc)
	except Exception as eroare:
		print("[HdsLocInregistrari] firul de pregatire nu a pornit: %s" % eroare)
		with _zavor:
			_lucru["stare"] = LUCRU_EROARE
			_lucru["fir_activ"] = False
			_lucru["rez"] = {"bun": False, "motiv": "scriere", "eroare": str(eroare)[:160], "dosar": ""}
		return False, _("Nu am putut pregăti discul. Încearcă din nou.")
	# collection: an eTimer on the enigma2 thread, until preparation is ready (runs even after closing the screen)
	try:
		c = (ceas or _ceasEnigma)(culege)
		del _ceasuri[:]
		_ceasuri.append(c)
		c.start(PAS_CULEGERE_MS, False)
	except Exception as eroare:
		print("[HdsLocInregistrari] ceasul culegerii: %s" % eroare)
	return True, ""


def culege(config=None, configfile=None, realpath=None):
	"""On enigma2 thread: if preparation finished and settings are not yet applied, it applies them (once).
	Returns preparation state (new dictionary) or None if none requested."""
	with _zavor:
		if _lucru["stare"] is None:
			return None
		if _lucru["stare"] == LUCRU_IN_LUCRU and time.monotonic() - _lucru["inceput"] >= TERMEN_IO_S:
			_lucru["stare"] = LUCRU_EROARE
			_lucru["rez"] = {"bun": False, "motiv": "termen"}
		stare = _lucru["stare"]
		gata = stare == LUCRU_GATA and not _lucru["aplicat"]
		if gata:
			_lucru["aplicat"] = True
		punct, rez, scop, ident = _lucru["punct"], _lucru["rez"], _lucru["scop"], _lucru.get("id")
		de_ce = _lucru.get("de_ce")
	if stare != LUCRU_IN_LUCRU:
		# only stopped: collect() can run from this eTimer, and its object is not deleted during the call; it
		# is replaced at the next preparation
		for c in _ceasuri:
			try:
				c.stop()
			except Exception:
				pass
	if gata:
		# CRF (forum 1276): who chose the location, read before (location notification makes it "human" at save) and set after
		s_cine = setareCine(config)
		cine_inainte = (s_cine.value or "") if s_cine is not None else ""
		try:
			schimbate = aplicaLoc(punct, rez, scop, config, configfile, realpath, ident=ident,
				ales_de_om=de_ce in (None, DE_CE_ALES))
			noteazaDupaAlegere(de_ce, cine_inainte, config, configfile)
		except Exception as eroare:
			print("[HdsLocInregistrari] setarile pentru %s: %s" % (punct, eroare))
			with _zavor:
				_lucru["stare"] = LUCRU_EROARE
				rez = dict(rez or {})
				rez["eroare"] = str(eroare)[:160]
				_lucru["rez"] = rez
			schimbate = []
		with _zavor:
			_lucru["schimbate"] = schimbate
		uitaCitirea()
	return stareLucru()


def stareLucru():
	"""{status, point, name, scope, res, applied, changed, id, de_ce} of the last preparation, or None."""
	with _zavor:
		if _lucru["stare"] is None:
			return None
		d = dict(_lucru)
		d["rez"] = dict(_lucru["rez"]) if _lucru["rez"] else None
		d["schimbate"] = list(_lucru["schimbate"])
		return d


def uitaLucrul():
	"""For tests."""
	with _zavor:
		_lucru.update({"stare": None, "punct": None, "nume": None, "scop": SCOP_MENIU, "rez": None, "aplicat": False,
			"schimbate": [], "timp": 0.0, "id": "", "de_ce": None, "inceput": 0.0, "fir_activ": False,
			"generatie": _lucru["generatie"] + 1})
	del _ceasuri[:]


_alegereRetea = None
_ceasAlegereRetea = []


def alegeRetea(ident, gata=None, sesiune=None):
	"""After testing the network location, prepare the folder and apply the same choice as on disk."""
	global _alegereRetea
	if _alegereRetea is not None:
		return {"ok": False, "mesaj": _("Se pregătește deja un disc. Așteaptă puțin.")}
	from Components import HdsStocareDisc
	cheie = ("alege-retea", ident, time.monotonic())

	def candidat():
		from Components import HdsStocareRetea as R
		loc = R.locuri().dupaId(ident)
		if loc is None:
			return None
		montat, punct = R.esteMontat(loc)
		info = R.pentruInregistrari(punct) if montat else None
		if info is None:
			return None
		return {"punct": punct, "real": punct, "nume": info[1], "fel": info[2], "dispozitiv": "",
			"id": "retea:" + info[0], "tip": TIP_RETEA, "legatura": "", "imagine": False}

	def termina(ok, mesaj):
		global _alegereRetea
		lucrare = _alegereRetea
		_alegereRetea = None
		if lucrare is not None:
			lucrare["ceas"].stop()
		if gata is not None:
			gata({"ok": bool(ok), "mesaj": mesaj})

	def pas():
		if _alegereRetea is None:
			return
		lucrare = _alegereRetea
		if lucrare.get("punct") is None:
			rez = HdsStocareDisc.stare(cheie)
			if rez is None or rez["stare"] == "asteapta":
				lucrare["ceas"].start(PAS_CULEGERE_MS, True)
				return
			if rez["stare"] != "gata" or not rez.get("valoare"):
				termina(False, _("Discul nu răspunde.") if rez["stare"] == "termen" else _("Locul din rețea nu este pregătit pentru înregistrări."))
				return
			c = rez["valoare"]
			pornit, mesaj = foloseste(c["punct"], [c], SCOP_MENIU)
			if not pornit:
				termina(False, mesaj)
				return
			lucrare["punct"] = c["punct"]
		else:
			rez = culege()
			if rez is None or rez.get("punct") != lucrare["punct"]:
				termina(False, _("Nu am putut pregăti discul. Încearcă din nou."))
				return
			if rez["stare"] != LUCRU_IN_LUCRU:
				text, detaliu = textLucru(rez)
				termina(rez["stare"] == LUCRU_GATA and rez.get("aplicat"), " ".join(x for x in (text, detaliu) if x))
				return
		lucrare["ceas"].start(PAS_CULEGERE_MS, True)

	try:
		ceas = _ceasEnigma(pas)
		_alegereRetea = {"ceas": ceas, "punct": None}
		_ceasAlegereRetea[:] = [ceas]
		HdsStocareDisc.cere(cheie, candidat, termen=TERMEN_IO_S, varsta=3600)
		ceas.start(PAS_CULEGERE_MS, True)
	except Exception:
		_alegereRetea = None
		return {"ok": False, "mesaj": _("Nu am putut pregăti discul. Încearcă din nou.")}
	return {"ok": True, "in_lucru": True, "mesaj": _("Se pregătește locul înregistrărilor...")}


# ------------------------------------------------------------------ texts

def textMotivDisc(motiv):
	"""Why a connected disk cannot be used, in short."""
	return {
		"ram": _("este în memoria RAM a receptorului"),
		"intern": _("este memoria internă a receptorului"),
		"imagine": _("este în dosarul imaginii, care se șterge la o actualizare"),
		"mic": _("are mai puțin de 64 MB"),
		"scriere": _("pe el nu se poate scrie"),
		"lipsa": _("nu mai răspunde"),
		"termen": _("Discul nu răspunde."),
		"fisier": _("pe el există un fișier movie, care nu este dosar"),
		"plin": _("este plin"),
		"numai_citire": _("pe el se poate numai citi, nu și scrie"),
	}.get(motiv, _("nu se poate folosi"))


def drumMeniu():
	"""Where to change the location on the TV, with menu names as shown (translated)."""
	return _("Poți alege alt loc din Meniu, „%s”, „%s”, „%s”.") % (_("Settings"), _("Recording & Storage Setup"),
		_("Locul înregistrărilor"))


# where it saves, after a choice made by the receiver or at the prompt (textAutomat)
TEXT_SALVARE = {
	SCOP_TIMESHIFT: N_("Timeshift-ul se salvează pe „%s”."),
	SCOP_TEMPORIZATOR: N_("Înregistrarea programată se salvează pe „%s”."),
	SCOP_PROGRAMARE: N_("Înregistrările programate se salvează pe „%s”."),
}
DE_CE_TEXT = {
	DE_CE_RETINUT: N_("Este discul folosit data trecută."),
	DE_CE_SINGUR: N_("Este singurul stick sau disc conectat."),
	DE_CE_LIBER: N_("Dintre discurile conectate, are cel mai mult loc liber."),
	DE_CE_ALES: N_("Țin minte alegerea."),
	DE_CE_PORNIRE: N_("De pe el pornește imaginea. Înregistrările stau în afara imaginii, deci rămân și după o actualizare."),
}


def textAutomat(lucru):
	"""(text, detail) after a successful preparation started by the receiver itself or after a prompt (work["de_ce"]): where it
	saves, why there, what was done on the disk, and where the location changes."""
	nume = lucru.get("nume") or lucru.get("punct") or ""
	rez = lucru.get("rez") or {}
	text = _(TEXT_SALVARE.get(lucru.get("scop"), N_("Înregistrările se salvează pe „%s”."))) % nume
	parti = []
	de_ce = DE_CE_TEXT.get(lucru.get("de_ce"))
	if de_ce:
		parti.append(_(de_ce))
	if rez.get("facut"):
		parti.append(_("Am făcut pe el dosarul movie."))
	parti.append(drumMeniu())
	return text, " ".join(parti)


def textLucru(lucru):
	"""(text, detail) for the status of a preparation (screen and web page). On error, detail is the reason in
	plain language; the technical error text remains in the log (pregatesteDisc). A preparation started by the
	receiver itself or after a prompt (de_ce), outside the menu, ends with textAutomat."""
	if not lucru:
		return "", ""
	nume = lucru.get("nume") or lucru.get("punct") or ""
	rez = lucru.get("rez") or {}
	if lucru["stare"] == LUCRU_IN_LUCRU:
		return _("Se pregătește „%s”...") % nume, ""
	if lucru["stare"] == LUCRU_GATA and lucru.get("aplicat"):
		if lucru.get("de_ce") and lucru.get("scop") != SCOP_MENIU:
			return textAutomat(lucru)
		# path as written in settings, same as in texts() (/hdd/movie/, not /media/hdd/movie/)
		detaliu = _("Dosarul înregistrărilor: %s.") % (rez.get("dosar_setare") or rez.get("dosar", ""))
		if "timeshift_path" in (lucru.get("schimbate") or []):
			detaliu += " " + _("Tot aici se salvează și timeshift-ul.")
		return _("Gata. Înregistrările se salvează acum pe „%s”.") % nume, detaliu
	if lucru["stare"] == LUCRU_GATA:
		return _("Se pregătește „%s”...") % nume, ""
	if rez.get("motiv") == "termen":
		return _("Discul nu răspunde."), _("Încearcă din nou după ce verifici conexiunea discului.")
	detaliu = _cuPunct(textMotivDisc(rez["motiv"])) if rez.get("motiv") else ""
	return _("Nu am putut pregăti „%s” pentru înregistrări.") % nume, detaliu


def disculLocului(cale, cand, realpath=None, tabel=None):
	"""(point, root): the disk point on `cand` to which `cale` leads, and when the folder does not yet exist (/hdd/movie/
	on the stick on /media/hdd), and if `cale` is indeed its root; (None, False) if the location is not on any. Do
	not touch disks: realpath only on local paths."""
	if not cale:
		return None, False
	real = _canonicSigur(cale, realpath, tabel)
	for c in cand:
		r = c.get("real") or c["punct"]
		if _sub(real, r):
			return c["punct"], real == r.rstrip("/")
	return None, False


# ------------------------------------------------------------------ the decision

def _liber(d):
	return d.get("liber") or 0


def decizie(stare, retinut="", scop=SCOP_INREGISTRARE):
	"""What the receiver does by itself after a finished reading (cereStare): {type, disk, disks, de_ce}.
	- DEC_BUN: location is a good disk;
	- DEC_DISC: `disc` is used by itself: the remembered one (DE_CE_RETINUT), the only good disk (DE_CE_SINGUR)
	  or, when starting a timer with multiple disks and none remembered, the one with the most free space
	  (DE_CE_LIBER: maybe no one is at the TV to answer);
	- DEC_INTREABA: `discuri`, the good ones, first the one with the most free space;
	- DEC_NICIUNUL.
	None if there is no reading."""
	if not stare:
		return None
	loc = stare.get("loc") or {}
	rez = {"fel": DEC_NICIUNUL, "disc": None, "discuri": [], "de_ce": None}
	if loc.get("bun"):
		rez["fel"] = DEC_BUN
		return rez
	buni = [d for d in (stare.get("discuri") or []) if d.get("bun")]
	if retinut:
		tinut = [d for d in buni if d.get("id") == retinut and (d.get("liber") is None or
			d["liber"] >= LIBER_MINIM_RETINUT)]
		if tinut:
			rez.update(fel=DEC_DISC, disc=tinut[0], de_ce=DE_CE_RETINUT)
			return rez
	# a network location (id "network:...") is taken alone only when it is the remembered one (specifically chosen by human): otherwise a
	# NAS with lots of free space would always win, even when the server is off at recording time; at the prompt it appears after disks
	locale = [d for d in buni if not str(d.get("id") or "").startswith("retea:")]
	# HDD0312A: not the ZGEMMA stick (reserve): a real disk next to it does not lose to it without a prompt
	pornire = [d for d in locale if d.get("imagine") and not d.get("rezerva")]
	if pornire:
		# without prompt: it is the large disk from which the image starts, without the 4 GB limit of a FAT32 stick
		rez.update(fel=DEC_DISC, disc=pornire[0], de_ce=DE_CE_PORNIRE)
	elif len(locale) == 1:
		rez.update(fel=DEC_DISC, disc=locale[0], de_ce=DE_CE_SINGUR)
	elif len(locale) > 1:
		# sorting preserves the order of disks (hdd, usb, ...) at equal free space
		dupa_loc = sorted(locale, key=_liber, reverse=True)
		if scop == SCOP_TEMPORIZATOR:
			rez.update(fel=DEC_DISC, disc=dupa_loc[0], de_ce=DE_CE_LIBER)
		else:
			rez.update(fel=DEC_INTREABA, discuri=dupa_loc + [d for d in buni if d not in locale])
	elif buni and scop != SCOP_TEMPORIZATOR:
		rez.update(fel=DEC_INTREABA, discuri=sorted(buni, key=_liber, reverse=True))
	return rez


_inchideri = {}


def inchidereBunPermisa(cale, acum=None):
	"""The screen opened for a bad location finds out on reading that the location is good (a disk inserted just then) and closes
	itself, and whoever opened it starts again. If this repeats INCHIDERI_BUN times in INTERVAL_INCHIDERI_S seconds for the
	same location (the check from the thread enigma2 does not match the one from the thread), the screen remains open."""
	acum = time.time() if acum is None else acum
	recente = [t for t in _inchideri.get(cale, []) if 0 <= acum - t < INTERVAL_INCHIDERI_S]
	if len(recente) >= INCHIDERI_BUN:
		_inchideri[cale] = recente
		print("[HdsLocInregistrari] %s: the screen found the place good %d times in %d s, it stays open" % (cale,
			len(recente), INTERVAL_INCHIDERI_S))
		return False
	recente.append(acum)
	_inchideri[cale] = recente
	return True


# ------------------------------------------------------------------ what the screen and page show

def texte(stare, cand, necit, scop=SCOP_MENIU, cale=None, motiv=None, se_citeste=False, folosit_punct=None,
		realpath=None, retinut=None, automat_oprit=False):
	"""What the screen and page show: {title, text, detail, detaliu_loc, rows: [{text, action, point, detail}], good, automatic,
	question, search}. `cauta`: location not yet known (disks are being read). `stare` is the result of cereStare (or None while reading), `cand` the list from candidates(),
	`necit` from unread(); `cale` and `motiv` come from whoever opened the screen (red button: the folder and reason from
	verificaDisc). `folosit_punct`: the disk chosen right now (the screen, after "Ready"), shown as the current location while
	reading again. `detaliu_loc` has only the explanations about the location (the web page shows the disk status in its
	table). `retinut`: the identity of the remembered disk (None: from settings).
	When the location is not good, the texts follow decision(). From the menu (and on the web page, and in the scheduled recordings
	list): the disk that will be used alone for the first recording ("automatic", with "good" True: nothing to fix)
	or the question; "nowhere to record" only when there is no good disk. For other purposes, the screen works
	alone (Screens/HdsLocInregistrari.py): until a new read it shows searching (`stare` None), then preparation, question,
	or "no disk". `automat_oprit`: automatic preparation failed, so all good disks to choose from are shown."""
	if scop not in SCOPURI:
		scop = SCOP_MENIU
	if retinut is None:
		retinut = discRetinut()
	singur = scop != SCOP_MENIU
	loc = (stare or {}).get("loc") or {}
	discuri = (stare or {}).get("discuri")
	if cale is None:
		cale = loc.get("cale") or ""
	citit = stare is not None and loc.get("cale") == cale
	if citit:
		# the reading from the thread is newer than what the person who opened the screen knew
		motiv = loc.get("motiv") or ""
	if discuri is None:
		# reading not ready: known disks, without space and without verification
		discuri = [dict(c, bun=None, motiv="", liber=None, total=None, are_movie=None,
			folosit=bool(folosit_punct) and c["punct"] == folosit_punct) for c in cand]
	rai = [d for d in discuri if d.get("bun") is False]
	de_reparat = [d for d in rai if d.get("motiv") == "numai_citire" and d.get("dispozitiv") and not d.get("imagine") and
		not d.get("protejat")]
	# not yet known: menu before first reading (reason None); screen working alone, until a read of its location is
	# finished (otherwise it would show "nowhere to record" for a moment, then prepare the disk)
	necunoscut = motiv is None or (singur and not citit)
	loc_bun = not necunoscut and motiv == ""
	dec = None
	if not necunoscut and not loc_bun:
		dec = decizie({"loc": {"bun": False}, "discuri": discuri}, retinut, scop)
	automat = None
	intrebare = False
	bun = loc_bun
	randuri = []
	detalii_loc = []
	detalii_disc = []
	titlu = _("Locul înregistrărilor")
	if (stare or {}).get("termen"):
		text = _("Discul nu răspunde.")
		detalii_loc.append(_("Încearcă din nou după ce verifici conexiunea discului."))
	elif necunoscut:
		text = _("Caut un stick USB sau un hard disk...") if singur else _("Se citesc discurile...")
	elif loc_bun:
		folosit = [d for d in discuri if d.get("folosit")]
		if scop == SCOP_TIMESHIFT:
			# from timeshift, the location is that of timeshift (config.usage.timeshift_path)
			if folosit:
				text = _("Timeshift-ul se salvează pe „%s”.") % folosit[0]["nume"]
			else:
				text = _("Timeshift-ul se salvează în %s.") % cale
			detalii_loc.append(_("Dosarul timeshift-ului: %s.") % cale)
		else:
			if folosit:
				text = _("Înregistrările se salvează pe „%s”.") % folosit[0]["nume"]
			else:
				text = _("Înregistrările se salvează în %s.") % cale
			detalii_loc.append(_("Dosarul înregistrărilor: %s.") % cale)
		if loc.get("liber") is not None:
			detalii_loc.append(_("Liber: %s din %s.") % (marime(loc["liber"]), marime(loc["total"])))
	elif dec["fel"] == DEC_DISC and not automat_oprit:
		d = dec["disc"]
		automat = d["punct"]
		if singur:
			# The screen starts the preparation right now; textLucru shows it until it is ready.
			text = _("Se pregătește „%s”...") % d["nume"]
		else:
			bun = True
			text = _("Înregistrările se vor salva pe „%s”.") % d["nume"]
			if d.get("are_movie"):
				detalii_loc.append(_("La prima înregistrare îl aleg singur."))
			else:
				detalii_loc.append(_("La prima înregistrare îl aleg singur și fac pe el dosarul movie."))
			if d.get("liber") is not None:
				detalii_loc.append(_("Liber: %s din %s.") % (marime(d["liber"]), marime(d["total"])))
	elif dec["fel"] in (DEC_INTREABA, DEC_DISC):
		intrebare = True
		if dec["fel"] == DEC_DISC:
			# automatic preparation failed: all good disks, to be chosen by human
			text = _("Nu am putut pregăti „%s” pentru înregistrări.") % dec["disc"]["nume"]
			detalii_loc.append(_("Alege alt disc sau încearcă din nou."))
		else:
			if scop == SCOP_TIMESHIFT:
				text = _("Am găsit mai multe discuri. Pe care salvez timeshift-ul?")
			else:
				text = _("Am găsit mai multe discuri. Pe care salvez înregistrările?")
			# the path from the menu is told by the message after choice (textAutomat): here is room for bad disks
			detalii_loc.append(_("Țin minte discul ales."))
	else:
		# no good disk: "nowhere to record", with what to do
		if rai:
			a_doua = _("Pe discurile conectate nu se poate înregistra.")
		elif necit:
			a_doua = (necit[0].get("eroare_montare") or {}).get("motiv") or (
				_("%s este conectat, dar receptorul nu îl poate citi.") % necit[0]["nume"])
		else:
			a_doua = _("Nu am găsit niciun stick USB sau hard disk.")
		text = _(PRIMA_FRAZA[scop]) + " " + a_doua
		detalii_loc.append(_("Conectează un stick USB sau un hard disk extern."))
		if DUPA_CONECTARE.get(scop):
			detalii_loc.append(_(DUPA_CONECTARE[scop]))
		probleme = len(rai) + len(necit)
		if probleme <= 1:
			# advice about internal memory, and with a bad or unread disk connected; with two or more, their explanations
			# (below) are the useful ones and they wouldn't all fit in the box (5 lines in German and Russian)
			detalii_loc.append(_("Nu înregistra în memoria internă a receptorului: e prea mică și receptorul se poate "
				"bloca."))
		if not probleme and cale and motiv and motiv != "lipsa":
			# nothing connected, location set manually in RAM or on internal memory: technical explanation
			detalii_loc.append(_cuPunct(_stocare().textMotiv(motiv, cale)))
	if loc_bun and singur:
		# the location became good while the screen was open (a disk inserted now): whoever opened it can go further
		randuri.append({"text": _("Continuă"), "actiune": ACT_CONTINUA, "punct": None, "detaliu": ""})
	if intrebare:
		for d in (dec["discuri"] or sorted([x for x in discuri if x.get("bun")], key=_liber, reverse=True)):
			randuri.append({"text": _randIntrebare(d), "actiune": ACT_FOLOSESTE, "punct": d["punct"],
				"detaliu": _detaliuRand(d, cu_liber=False)})
	elif not necunoscut and not (singur and automat):
		for d in discuri:
			if d.get("bun") is False:
				continue
			# the free space of the disk being saved to (now or at first recording) is already in the detail: its row
			# explanation doesn't say it again
			if loc_bun and d.get("folosit"):
				randuri.append({"text": _("„%s”: aici se salvează acum") % d["nume"], "actiune": ACT_ACTUAL,
					"punct": d["punct"], "detaliu": _detaliuRand(d, cu_liber=loc.get("liber") is None)})
			elif automat and d["punct"] == automat:
				# from menu: the disk chosen alone at first recording; OK prepares it from now
				randuri.append({"text": _("„%s”: aici se vor salva") % d["nume"], "actiune": ACT_FOLOSESTE,
					"punct": d["punct"], "detaliu": _detaliuRand(d, cu_liber=d.get("liber") is None)})
			elif loc_bun or automat:
				if scop == SCOP_TIMESHIFT:
					rand = _("Folosește „%s” pentru timeshift și înregistrări") % d["nume"]
				else:
					rand = _("Folosește „%s” pentru înregistrări") % d["nume"]
				randuri.append({"text": rand, "actiune": ACT_FOLOSESTE, "punct": d["punct"], "detaliu": _detaliuRand(d)})
	for d in rai:
		detalii_disc.append(_("„%s” nu se poate folosi: %s.") % (d["nume"], textMotivDisc(d.get("motiv"))))
		if (d.get("eroare_montare") or {}).get("motiv"):
			detalii_disc.append(d["eroare_montare"]["motiv"])
	if not necunoscut and not (singur and automat):
		# the kernel puts a stick with an error on read-only by itself; after verification it can be written again (explanation, in its
		# row: detail box is already full in German and Russian)
		for d in de_reparat:
			randuri.append({"text": _("Repară „%s”") % d["nume"], "actiune": ACT_REPARA, "punct": None,
				"disc": discul(d["dispozitiv"]), "detaliu": _("Verifică stick-ul, îi repară erorile și se poate scrie "
					"din nou pe el. Nu se formatează nimic.")})
	for n in necit:
		eroare_montare = n.get("eroare_montare") or {}
		if eroare_montare.get("motiv"):
			detalii_disc.append(eroare_montare["motiv"])
		else:
			detalii_disc.append(_("%s nu poate fi citit de receptor. Îl poți formata aici sau pe un calculator, ca FAT32. "
				"Formatarea șterge tot de pe el.") % n["nume"])
		# path to formatting ('Format' row), only after reading and not while the screen is preparing another disk by itself
		disc_intreg = discul(n.get("dispozitiv"))
		if disc_intreg and not eroare_montare and not necunoscut and not (singur and automat):
			randuri.append({"text": _("Formatează „%s”") % n["nume"], "actiune": ACT_FORMATEAZA, "punct": None,
				"disc": disc_intreg, "detaliu": _("Deschide formatarea. Înainte să șteargă ceva, receptorul te întreabă.")})
	if se_citeste and stare is None and cand and not necunoscut:
		detalii_disc.append(_("Se citesc discurile..."))
	if scop == SCOP_MENIU and not necunoscut:
		for d in discuri:
			info = numeMedia(d.get("dispozitiv"))
			if not info.get("alegeri"):
				continue
			ales = info.get("valoare") or ""
			text_nume = next((a[1] for a in info["alegeri"] if a[0] == ales), _("Automat"))
			randuri.append({"text": _("Numele în /media (%s): %s") % (d["dispozitiv"], text_nume),
				"actiune": ACT_NUME_MEDIA, "punct": d["punct"], "dispozitiv": d["dispozitiv"], "nume": d["nume"],
				"detaliu": info.get("mesaj") or _("Alege numele sub care apare discul în /media. Automat păstrează alegerea receptorului.")})
	randuri.append({"text": _("Închide"), "actiune": ACT_INCHIDE, "punct": None, "detaliu": ""})
	fise = []
	if scop == SCOP_MENIU and not necunoscut:
		# from menu: what each disk is; what doesn't fit in the detail box, in its row explanation
		bune = [d for d in discuri if d.get("bun") is not False]
		fise = [_("„%s”: %s.") % (d["nume"], fisaDisc(d)) for d in bune[:FISE_PE_ECRAN]]
		for d in bune[FISE_PE_ECRAN:]:
			for r in randuri:
				if r["punct"] == d["punct"]:
					r["detaliu"] = ("%s. %s" % (fisaDisc(d), r["detaliu"])).strip()
	return {"titlu": titlu, "text": text, "detaliu": " ".join(x for x in detalii_loc + detalii_disc if x),
		"detaliu_loc": " ".join(x for x in detalii_loc if x), "randuri": randuri, "bun": bun, "automat": automat,
		"intrebare": intrebare, "cauta": necunoscut, "fise": fise}


def _randIntrebare(d):
	"""A disk's row at prompt: name, free space and size (on the same row, so disks can be compared)."""
	if d.get("liber") is not None:
		return _("„%s”, liber %s din %s") % (d["nume"], marime(d["liber"]), marime(d["total"]))
	return "„%s”" % d["nume"]


def _detaliuRand(d, cu_liber=True):
	"""Explanation of the chosen row: free space (if not already in row), what is done on the disk and, on a FAT32 disk
	larger than 4 GB, how much a recording can hold (a vfat file does not exceed 4 GB, and the recording is not split into
	pieces)."""
	parti = []
	if cu_liber and d.get("liber") is not None:
		parti.append(_("Liber: %s din %s.") % (marime(d["liber"]), marime(d["total"])))
	elif cu_liber and d.get("bun") is None:
		parti.append(_("Se citește discul..."))
	if d.get("folosit"):
		pass
	elif d.get("are_movie"):
		parti.append(_("Dosarul movie există deja pe el."))
	else:
		parti.append(_("Se face pe el dosarul movie. Nu se șterge nimic."))
	if d.get("fel") == "vfat" and (d.get("total") or 0) > LIMITA_FAT:
		parti.append(_("FAT32 nu poate salva o înregistrare mai mare de 4 GB. Receptorul nu o împarte în fișiere. Pentru înregistrări lungi, alege un disc ext4."))
	return " ".join(parti)


# ------------------------------------------------------------------ background selection (no screen)

_fundal = {"pas": None, "scop": SCOP_TEMPORIZATOR, "cale": "", "motiv": None, "cand": [], "timp": 0.0, "arata": True,
	"punct": None}
_ceasFundal = []    # background choice eTimer (kept here, otherwise GC would collect it)


def inFundal():
	"""Background selection step (FUNDAL_CITIRE, FUNDAL_PREGATIRE) or None."""
	return _fundal["pas"]


def alegeInFundal(cale, scop=SCOP_TEMPORIZATOR, arata=True, ceas=None, acum=None):
	"""On thread enigma2, without any screen: read disks again (on a thread) and make a decision. A disk to be used
	alone (the remembered one, the only good one or, on a timer, the one with the most free space) is prepared (on a
	thread) and receives settings, then a short message. For the prompt and for "no disk", the "Recording
	location" screen in notifications, if `arata`. Only one at a time: False if another is in progress or could not start."""
	montare = sys.modules.get("Components.HdsMontareDiscuri")
	if montare is not None and montare.schimbPeCale(cale or ""):
		return False
	acum = time.time() if acum is None else acum
	if _fundal["pas"] is not None and 0 <= acum - _fundal["timp"] < TERMEN_FUNDAL_S:
		return False
	try:
		cand = candidati()
	except Exception as eroare:
		print("[HdsLocInregistrari] alegerea in fundal, discurile: %s" % eroare)
		return False
	_fundal.update({"pas": FUNDAL_CITIRE, "scop": scop if scop in SCOPURI else SCOP_TEMPORIZATOR, "cale": cale or "",
		"motiv": None, "cand": cand, "timp": acum, "arata": bool(arata), "punct": None})
	# Each new choice re-reads the disks; the clock below collects only the result.
	cereStare(cand, _fundal["cale"], din_nou=True)
	try:
		c = (ceas or _ceasEnigma)(pasFundal)
		del _ceasFundal[:]
		_ceasFundal.append(c)
		c.start(PAS_FUNDAL_MS, False)
	except Exception as eroare:
		print("[HdsLocInregistrari] ceasul alegerii in fundal: %s" % eroare)
		_fundal["pas"] = None
		return False
	return True


def _gataFundal():
	_fundal["pas"] = None
	# only off: pasFundal runs right from this eTimer (like collect)
	for c in _ceasFundal:
		try:
			c.stop()
		except Exception:
			pass


def pasFundal(acum=None, anunta=None, deschide=None, retinut=None):
	"""A background selection step (from its eTimer, on thread enigma2). Returns the step where it stopped (None:
	done). `anunta` and `deschide` are for tests (the short message and the notification screen). An exception stops
	the selection (with a line in the log): otherwise it would repeat at every clock tick, until TERMEN_FUNDAL_S;
	timer retry or a new schedule starts it again."""
	try:
		return _pasFundal(acum, anunta, deschide, retinut)
	except Exception as eroare:
		print("[HdsLocInregistrari] choosing the disk in the background: %s" % eroare)
		_gataFundal()
		return None


def _pasFundal(acum, anunta, deschide, retinut):
	acum = time.time() if acum is None else acum
	pas = _fundal["pas"]
	if pas is None:
		_gataFundal()
		return None
	if not 0 <= acum - _fundal["timp"] < TERMEN_FUNDAL_S:
		print("[HdsLocInregistrari] choosing the disk in the background: no result in %d s" % TERMEN_FUNDAL_S)
		_gataFundal()
		return None
	scop, cale = _fundal["scop"], _fundal["cale"]
	if pas == FUNDAL_CITIRE:
		stare, se_citeste = cereStare(_fundal["cand"], cale)
		if stare is None or se_citeste:
			return pas
		if "cand" in stare:
			_fundal["cand"] = stare["cand"]
		_fundal["motiv"] = (stare.get("loc") or {}).get("motiv")
		dec = decizie(stare, discRetinut() if retinut is None else retinut, scop)
		if dec["fel"] == DEC_BUN:
			_gataFundal()
			return None
		if dec["fel"] == DEC_DISC:
			pornit, _mesaj = foloseste(dec["disc"]["punct"], _fundal["cand"], scop, de_ce=dec["de_ce"])
			if not pornit:
				# another disk is preparing right now (screen or web page): after it, reading starts again
				return pas
			_fundal["pas"] = FUNDAL_PREGATIRE
			_fundal["punct"] = dec["disc"]["punct"]
			return FUNDAL_PREGATIRE
		_gataFundal()
		if _fundal["arata"]:
			(deschide or deschideEcran)(cale, _fundal["motiv"], scop)
		return None
	lucru = culege()
	al_meu = lucru is not None and lucru.get("punct") == _fundal["punct"]
	if al_meu and (lucru["stare"] == LUCRU_IN_LUCRU or (lucru["stare"] == LUCRU_GATA and not lucru.get("aplicat"))):
		return pas
	_gataFundal()
	if not al_meu:
		return None
	if lucru["stare"] == LUCRU_GATA:
		if not _fundal["arata"]:
			# a retry of the same timer: the message was shown once (RecordTimer.hdsVerificaDisc)
			return None
		text, detaliu = textLucru(lucru)
		if anunta is not None:
			anunta(text, detaliu)
		else:
			anuntaScurt(text, detaliu, scop)
	elif _fundal["arata"]:
		# preparation failed (stick write-protected, full): screen shows why and disks to choose from
		(deschide or deschideEcran)(cale, _fundal["motiv"], scop)
	return None


def uitaFundal():
	"""For tests."""
	_fundal.update({"pas": None, "scop": SCOP_TEMPORIZATOR, "cale": "", "motiv": None, "cand": [], "timp": 0.0,
		"arata": True, "punct": None})
	del _ceasFundal[:]
	_inchideri.clear()


def anuntaScurt(text, detaliu="", scop=SCOP_TEMPORIZATOR):
	"""The message after a background selection: shown when the bar is on top and closes itself after
	MESAJ_FUNDAL_S. In the "Recording location" screen (phrase above, explanation below), not in a MessageBox: its
	text box has three lines, and the explanation with the menu path would not fit."""
	try:
		from Tools import Notifications
	except ImportError:
		return False
	try:
		from Screens.HdsLocInregistrari import HdsLocInregistrari
	except ImportError:
		HdsLocInregistrari = None
	if HdsLocInregistrari is None:
		from Screens.MessageBox import MessageBox
		Notifications.AddPopup(text=text, type=MessageBox.TYPE_INFO, timeout=MESAJ_FUNDAL_S, id=ID_MESAJ)
		return True
	Notifications.RemovePopup(ID_MESAJ)
	Notifications.AddNotificationWithID(ID_MESAJ, HdsLocInregistrari, None, None, scop, mesaj=(text, detaliu))
	return True


def deschideEcran(cale, motiv, scop):
	"""The "Recording location" screen via notifications, only one at a time (ID_ECRAN): for the prompt, for "no disk"
	and after a failed preparation."""
	try:
		from Tools import Notifications
		from Screens.HdsLocInregistrari import HdsLocInregistrari
	except ImportError:
		return False
	if [x for x in Notifications.current_notifications if x[0] == ID_ECRAN] or \
			[x for x in Notifications.notifications if x[4] == ID_ECRAN]:
		return False
	Notifications.AddNotificationWithID(ID_ECRAN, HdsLocInregistrari, cale, motiv, scop)
	return True


def tineMinte(cale, config=None, configfile=None, cand=None, realpath=None, tabel=None):
	"""After a recording starts on a good disk (RecordTimer.hdsVerificaDisc): its disk becomes the remembered
	one, and when the location was chosen from "Recording paths" or the timer window. On thread enigma2:
	read only /proc/mounts, /sys and /dev/disk/by-uuid; write settings only on change. True if it
	changed."""
	s = setareDisc(config)
	if s is None:
		return False
	if cand is None:
		cand = candidati()
	punct, _radacina = disculLocului(cale, cand, realpath, tabel)
	ident = [c.get("id") or "" for c in cand if c["punct"] == punct][:1]
	if not ident or not ident[0] or s.value == ident[0] or _identitateProvizorie(s.value, ident[0]):
		return False
	s.value = ident[0]
	s.save()
	if configfile is None:
		configfile = getattr(_modulSetari(), "configfile", None)
	if configfile is not None:
		configfile.save()
	print("[HdsLocInregistrari] recording on %s: this disk is remembered (%s)" % (punct, ident[0]))
	return True


# ------------------------------------------------------------------ startup disk guard

# below this much free on the disk from which the image starts, a recording started on it stops: the same disk also holds
# receiver settings, and a full disk would corrupt them at the next save
LIBER_OPRIRE = 1024 ** 3
PAS_PAZA_MS = 60000
ID_MESAJ_PAZA = "HdsDiscPornirePlin"
_ceasPaza = []      # watchdog eTimer (kept here, otherwise GC would collect it)


def _peDisculPornirii(cale, cand=None, realpath=None, tabel=None):
	"""`cale` leads to the disk from which the image starts (in the disk list, with image true). Without any disk touch on a
	network path (_canonicalSafe)."""
	if not cale:
		return False
	cand = candidati() if cand is None else cand
	punct, _radacina = disculLocului(cale, cand, realpath, tabel)
	return bool(punct) and any(c["punct"] == punct and c.get("imagine") for c in cand)


def pazesteDiscPornire(cale, ceas=None):
	"""After a recording starts on a good disk (RecordTimer.hdsVerificaDisc): if it is the boot disk, the watchdog timer runs
	as long as the recording lasts. True if the timer started now."""
	try:
		if _ceasPaza or not _peDisculPornirii(cale):
			return False
		c = (ceas or _ceasEnigma)(pasPaza)
		_ceasPaza.append(c)
		c.start(PAS_PAZA_MS, False)
		return True
	except Exception as eroare:
		print("[HdsLocInregistrari] paza discului de pornire: %s" % eroare)
		return False


def inregistrariPeDisculPornirii(temporizatoare=None, cand=None, realpath=None, tabel=None):
	"""Recordings running now on the boot disk."""
	if temporizatoare is None:
		import NavigationInstance
		temporizatoare = NavigationInstance.instance.RecordTimer.timer_list
	cand = candidati() if cand is None else cand
	return [t for t in temporizatoare if not getattr(t, "justplay", False) and t.isRunning() and
		_peDisculPornirii(getattr(t, "Filename", ""), cand, realpath, tabel)]


def _opresteInregistrarea(timer):
	"""Stops the current recording. removeEntry would also delete the repetition of a daily or weekly scheduled recording; this
	way, it remains for next time (Timer.doActivate: processRepeated), when the disk might have space again."""
	import NavigationInstance
	lista = NavigationInstance.instance.RecordTimer
	if getattr(timer, "repeated", 0):
		timer.autoincrease = False
		timer.abort()
		lista.timeChanged(timer)
		lista.saveTimer()
	else:
		lista.removeEntry(timer)


def _anuntaPaza():
	try:
		from Screens.MessageBox import MessageBox
		from Tools import Notifications
		Notifications.AddPopup(text=_("Am oprit înregistrarea: pe discul de pornire a rămas mai puțin de 1 GB liber. Fă loc "
			"ștergând înregistrările de care nu mai ai nevoie."), type=MessageBox.TYPE_ERROR, timeout=0, id=ID_MESAJ_PAZA)
	except ImportError:
		pass


def pasPaza(liber=None, inregistrari=None, opreste=None, anunta=None):
	"""A watchdog step, from its eTimer; statvfs is requested in the background, with a short
	result. Without recordings on the boot disk the timer stops; below LIBER_OPRIRE free they stop, with a message. Returns how many
	stopped. Timeshift does not stop here: it needs the human watching, and at 3 GB per hour it does not reach full disk."""
	try:
		lista = inregistrariPeDisculPornirii() if inregistrari is None else inregistrari
		if not lista:
			for c in _ceasPaza:
				c.stop()
			del _ceasPaza[:]
			return 0
		if liber is None:
			from Components import HdsStocareDisc
			s = HdsStocareDisc.statvfs("/")
			liber = int(s.f_bavail) * int(s.f_bsize) if s is not None else None
		if liber is None or liber >= LIBER_OPRIRE:
			return 0
		print("[HdsLocInregistrari] the disk the image runs from is almost full (%d MB): stopping %d recordings" % (
			liber // (1024 * 1024), len(lista)))
		for t in lista:
			(opreste or _opresteInregistrarea)(t)
		(anunta or _anuntaPaza)()
		return len(lista)
	except Exception as eroare:
		print("[HdsLocInregistrari] paza discului de pornire: %s" % eroare)
		return 0


def uitaPaza():
	"""For tests."""
	del _ceasPaza[:]


def laProgramare(dirname=None, justplay=False):
	"""The hook in RecordTimer.record, after a new timer was set (from guide, from list, from web): if its location
	is not a good disk, the disk is chosen now, not at recording time (alegeInFundal, "schedule" scope)."""
	if justplay:
		return False
	try:
		cale = locTemporizator(dirname)
	except Exception as eroare:
		print("[HdsLocInregistrari] locul inregistrarii programate: %s" % eroare)
		return False
	return alegeInFundal(cale, SCOP_PROGRAMARE)


# ------------------------------------------------------------------ large disk, chosen automatically (CRF, forum 1276, TODO 12.11 15:44)
#
# When the first hard disk (or a large disk) is connected and the recording location is still on a stick, on a card, or nowhere, and the user hasn't
# chosen the location themselves, recordings move automatically to the large disk, with a short message, only once: after moving, the location is on
# the large disk, so nothing moves again; if the user then chooses another location (screen, web page, Recording folders), the config.usage.hds_loc_ales_de
# mark becomes "user" and the receiver no longer moves anything itself. The mark: "" (nothing known, receiver brought up to date: only the
# factory location is considered unchosen), "receiver" (chosen automatically) or "user". Nothing to confirm (rule 1f): the move is to a better
# disk, and the menu path for another location is in the message.
#
# Startup: Components/Harddisk.py calls pazesteDiscMare(harddiskmanager) after creating the manager; a look at PRIMA_MARE_S after
# startup (disks connected from the beginning) and one at INTARZIERE_MARE_S after each disk is added. Disk reading runs on a thread
# (cereStare), preparation as well (uses, collects), like the background choice.

DE_CE_MARE = "mare"         # large disk connected now, location was on stick, card or nowhere, user didn't choose another
SETARE_CINE = "hds_loc_ales_de"
CINE_OM = "om"
CINE_RECEPTOR = "receptor"
DE_CE_SINGURE = (DE_CE_SINGUR, DE_CE_LIBER, DE_CE_PORNIRE, DE_CE_MARE)
# a stick or card larger than that is also a good location for long recordings
MARIME_DISC_MARE = 250 * 1000 ** 3
PRIMA_MARE_S = 60
INTARZIERE_MARE_S = 10
PAS_MARE_MS = 250
TERMEN_MARE_S = 90

DE_CE_TEXT[DE_CE_MARE] = N_("Este discul cel mare legat acum; până acum înregistrările nu aveau un loc ales de tine.")


def setareCine(config=None):
	"""config.usage.hds_loc_ales_de, defined at first use (as setareDisc); None without Components.config."""
	if config is None:
		config = getattr(_modulSetari(), "config", None)
		if config is None:
			return None
	u = getattr(config, "usage", None)
	if u is None:
		return None
	try:
		return getattr(u, SETARE_CINE)
	except (AttributeError, KeyError):
		pass
	ConfigText = getattr(_modulSetari(), "ConfigText", None)
	if ConfigText is None:
		return None
	try:
		setattr(u, SETARE_CINE, ConfigText(default=""))
		return getattr(u, SETARE_CINE)
	except Exception as eroare:
		print("[HdsLocInregistrari] setarea alegerii: %s" % eroare)
		return None


def _scrieCine(valoare, config=None, configfile=None):
	s = setareCine(config)
	if s is None or s.value == valoare:
		return False
	s.value = valoare
	s.save()
	try:
		if configfile is None:
			from Components.config import configfile
		configfile.save()
	except Exception:
		pass
	return True


def alesDeOm(config=None):
	"""True when the recording location was chosen by the human (human sign), or when the sign is missing and the location is no longer the factory one."""
	if config is None:
		config = getattr(_modulSetari(), "config", None)
		if config is None:
			return True
	s = setareCine(config)
	cine = (s.value or "") if s is not None else ""
	if cine == CINE_OM:
		return True
	if cine == CINE_RECEPTOR:
		return False
	el = config.usage.default_path
	return (el.value or "").rstrip("/") != (getattr(el, "default", "") or "").rstrip("/")


def cineDupaAlegere(de_ce, inainte):
	"""Sign after a successful preparation: the remembered disk keeps the previous sign; single choices give receiver, the
	rest (menu, web page, prompt response) human."""
	if de_ce == DE_CE_RETINUT:
		return inainte
	return CINE_RECEPTOR if de_ce in DE_CE_SINGURE else CINE_OM


def eDiscMare(d):
	return d.get("tip") == TIP_DISC or (d.get("total") or 0) >= MARIME_DISC_MARE


def decizieDiscMare(stare, ales_de_om):
	"""After a read (cereStare): {type: DEC_DISC, disk, disks: [], de_ce: DE_CE_MARE} when the location must automatically switch to the
	large disk, otherwise None. Not when the human chose the location, not when the location is already on a large disk or in a good location
	outside disks (network, other folder), not on a disk with less than LIBER_MINIM_RETINUT free."""
	if not stare or ales_de_om:
		return None
	loc = stare.get("loc") or {}
	discuri = stare.get("discuri") or []
	if loc.get("bun"):
		folosit = [d for d in discuri if d.get("folosit")]
		if not folosit or eDiscMare(folosit[0]):
			return None
	mari = [d for d in discuri if d.get("bun") and not d.get("folosit") and d.get("tip") != TIP_RETEA and
		not str(d.get("id") or "").startswith("retea:") and eDiscMare(d) and
		(d.get("liber") is None or d["liber"] >= LIBER_MINIM_RETINUT)]
	if not mari:
		return None
	cel_mare = sorted(mari, key=lambda d: (d.get("total") or 0, _liber(d)), reverse=True)[0]
	return {"fel": DEC_DISC, "disc": cel_mare, "discuri": [], "de_ce": DE_CE_MARE}


_mare = {"pas": None, "cand": [], "timp": 0.0, "punct": None, "cale": "", "ultima_cale": None, "legat": False}
_ceasMare = []      # [schedule clock, step clock] (kept here, otherwise GC would collect them)


def _omSchimbaLocul(element=None):
	"""The notification of config.usage.default_path (and on save: Recording paths, RecordPaths, web): a new path is the human's
	choice. collect() then sets the true flag after a preparation (cineDupaAlegere)."""
	try:
		valoare = element.value if element is not None else None
	except Exception:
		return
	if valoare is None or valoare == _mare["ultima_cale"]:
		return
	_mare["ultima_cale"] = valoare
	_scrieCine(CINE_OM)


def _leagaNotificarea(config=None):
	if _mare["legat"]:
		return
	if config is None:
		config = getattr(_modulSetari(), "config", None)
		if config is None:
			return
	try:
		el = config.usage.default_path
	except (AttributeError, KeyError):
		return
	_mare["ultima_cale"] = el.value
	try:
		el.callNotifiersOnSaveAndCancel = True
		el.addNotifier(_omSchimbaLocul, initial_call=False)
		_mare["legat"] = True
	except Exception as eroare:
		print("[HdsLocInregistrari] notificarea locului: %s" % eroare)


def noteazaDupaAlegere(de_ce, inainte, config=None, configfile=None):
	"""From collect(), after settings are applied: the flag of who chose (cineDupaAlegere) and the path kept by the notification. Do not throw:
	an error here does not break the choice made."""
	try:
		_scrieCine(cineDupaAlegere(de_ce, inainte), config, configfile)
		if config is None:
			from Components.config import config
		_mare["ultima_cale"] = config.usage.default_path.value
	except Exception as eroare:
		print("[HdsLocInregistrari] semnul alegerii: %s" % eroare)


def pazesteDiscMare(hm, ceas=None):
	"""From Components/Harddisk.py, after manager does: disks set and a look after boot. False on PC (no eTimer)."""
	try:
		hm.on_partition_list_change.append(_laSchimbareDiscuri)
	except Exception as eroare:
		print("[HdsLocInregistrari] discul mare: %s" % eroare)
		return False
	return _programeazaMare(PRIMA_MARE_S, ceas)


def _laSchimbareDiscuri(actiune, partitie=None):
	if actiune == "add":
		_programeazaMare(INTARZIERE_MARE_S)


def _programeazaMare(secunde, ceas=None):
	try:
		if not _ceasMare:
			_ceasMare.append((ceas or _ceasEnigma)(pornesteDiscMare))
		_ceasMare[0].start(int(secunde * 1000), True)
		return True
	except Exception as eroare:
		print("[HdsLocInregistrari] ceasul discului mare: %s" % eroare)
		return False


def pornesteDiscMare(acum=None, config=None, ceas=None):
	"""From the schedule's eTimer: reading disks on thread, then steps from pasDiscMare. False when there is nothing to do."""
	acum = time.time() if acum is None else acum
	_leagaNotificarea(config)
	if _mare["pas"] is not None and 0 <= acum - _mare["timp"] < TERMEN_MARE_S:
		return False
	if inFundal() is not None or alesDeOm(config):
		return False
	if config is None:
		from Components.config import config
	cale = config.usage.default_path.value
	_mare.update({"pas": FUNDAL_CITIRE, "cand": candidati(), "timp": acum, "punct": None, "cale": cale})
	cereStare(_mare["cand"], cale, din_nou=True)
	try:
		while len(_ceasMare) < 2:
			_ceasMare.append((ceas or _ceasEnigma)(pasDiscMare))
		_ceasMare[1].start(PAS_MARE_MS, False)
	except Exception as eroare:
		print("[HdsLocInregistrari] pasii discului mare: %s" % eroare)
		_mare["pas"] = None
		return False
	return True


def _gataMare():
	_mare["pas"] = None
	for c in _ceasMare[1:]:
		try:
			c.stop()
		except Exception:
			pass


def pasDiscMare(acum=None, anunta=None, config=None):
	"""A step (from steps eTimer, on enigma2 thread). -> step it remained in, None when finished."""
	try:
		return _pasDiscMare(acum, anunta, config)
	except Exception as eroare:
		print("[HdsLocInregistrari] the large disk: %s" % eroare)
		_gataMare()
		return None


def _pasDiscMare(acum, anunta, config):
	acum = time.time() if acum is None else acum
	pas = _mare["pas"]
	if pas is None or not 0 <= acum - _mare["timp"] < TERMEN_MARE_S:
		_gataMare()
		return None
	if pas == FUNDAL_CITIRE:
		stare, se_citeste = cereStare(_mare["cand"], _mare["cale"])
		if stare is None or se_citeste:
			return pas
		if stare.get("termen"):
			_gataMare()
			return None
		if "cand" in stare:
			_mare["cand"] = stare["cand"]
		dec = decizieDiscMare(stare, alesDeOm(config))
		if dec is None:
			_gataMare()
			return None
		pornit, _mesaj = foloseste(dec["disc"]["punct"], _mare["cand"], SCOP_INREGISTRARE, config=config, de_ce=DE_CE_MARE)
		if not pornit:
			# another disk is preparing right now: at the next disk inserted or at reboot it looks again
			_gataMare()
			return None
		_mare["pas"] = FUNDAL_PREGATIRE
		_mare["punct"] = dec["disc"]["punct"]
		return FUNDAL_PREGATIRE
	lucru = culege(config)
	al_meu = lucru is not None and lucru.get("punct") == _mare["punct"] and lucru.get("de_ce") == DE_CE_MARE
	if al_meu and (lucru["stare"] == LUCRU_IN_LUCRU or (lucru["stare"] == LUCRU_GATA and not lucru.get("aplicat"))):
		return pas
	_gataMare()
	if al_meu and lucru["stare"] == LUCRU_GATA:
		text, detaliu = textAutomat(lucru)
		if anunta is not None:
			anunta(text, detaliu)
		else:
			anuntaScurt(text, detaliu, SCOP_INREGISTRARE)
	return None


def uitaDiscMare():
	"""For tests."""
	_mare.update({"pas": None, "cand": [], "timp": 0.0, "punct": None, "cale": "", "ultima_cale": None, "legat": False})
	del _ceasMare[:]
