# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsImportSurse.py: sources for channel and settings import and the import itself, without a screen. The "Import channels
# and settings" screen (Plugins/Extensions/HdsImportSetari/plugin.py) and the /import web page
# (Plugins/Extensions/HdsWebControl/scanare_import_web.py) use them, so both see the same sources and perform the same import.
#
# Sources are only what exists at the moment of searching:
#   - mounted media, read from /proc/mounts (on V20 the stick is at /run/media/<label>-sda1, not at /media/usb):
#     first sticks and cards, then disks, then other partitions of internal memory; on each, up to DEPTH
#     folders down: a folder with lamedb / settings (flat copy or etc/enigma2 taken as-is), the etc/enigma2
#     folder of another image (slots, OpenMultiBoot, NeoBoot, root copies) and copy archives (.tar.gz,
#     .tgz, .tar, .tar.bz2, .tar.xz, and .zip from 0.7.5/0.7.6: copies of some images are zip) that have
#     inside a folder with lamedb or settings;
#   - Backups created by the receiver before an import or update (/etc/enigma2/hds-backup-setari-*),
#     at the end: they can be used to revert an import. When the image boots from a stick
# or disk (a USB location), its other partitions are still the user's stick, not the receiver's memory, and the
# root partition mounted elsewhere (a disk location, /media/hdd) is also scanned, excluding the currently booted
# location (media with discul_pornirii, _own_keys). Under an image root, system folders are not traversed; complete
# copies of other images (with TV guide, /home, modules) are read up to MAX_ARHIVA_MEDIU, after small copies on the
# same medium, and at a limit, the copy found up to that point remains. Each skipped mount and each scanned
# medium leaves a log entry. Locations of other images in receiver
# memory (multi-boot with rootsubdir=linuxrootfsN: Ustym 4K PRO, SF8008, V10, Trio 4K, HD51), without stick:
# surse_memorie, "memory" medium. The partition of the locations is mounted READ-ONLY in its own folder in /tmp
# for the duration of the scan and again for the import (monteaza_numai_citire), then unmounted; the currently
# booted location is skipped. Nothing is written to memory partitions. Skipped:
# amiko/ folder (Maintenance Mode files), hidden and Windows system folders, symbolic links, and conditional
# access module folders, recognized without knowing their names (by their file naming patterns and standard
# locations, see _module_name and _access_loc): they do not become sources, are not read, and are not shown.
# Archives are judged by content: a conditional access module archive lacks lamedb or settings, so it is not a
# source and nothing from it is shown. Nothing is written to the medium.
# Files of the access modules of a copy that is a source (from under another image's root or from its archive, locations
# HdsImportExtra.LOCURI_ACCES) are copied as is at import, with the "access" choice (rule from 31.10.2026), and module
# packages are installed again (HdsImportExtra.importa_acces). The source keeps only a bool about them; they are extracted
# from the archive only at preparation, when the choice is made, in <preparation folder>/extra.
#
# Import copies only LISTA_ALBA (channels, bouquets, timers); from settings it takes only tuner keys (CHEI_TUNERE)
# and safe menu settings (Components/HdsImportExtra.CHEI_SIGURE, verified against currently allowed values), which
# go into settings.din-copie (Components/HdsSetariDinCopie.py), not settings. Also from the copy, via
# Components/HdsImportExtra.py: picons (only from one folder, with limits), the list of installed plugins (matched with
# the receiver's package sources, for the installation offer), and the network (read here, applied on the enigma2 thread
# by Components/HdsImportRetea.py, with a fallback to the previous one if it fails) and access modules
# (HdsImportExtra.importa_acces: files as is, packages reinstalled; the module chosen in the copy is selected here on the
# enigma2 thread, in incheie_importul). The skin is not imported. An archive is treated as external: at most MAX_MEMBRI
# members and MAX_DECOMPRIMAT decompressed bytes are read, only regular files from the whitelist found in the search
# folder are written, each directly into <preparation_folder>/<name> (no extractall, so no paths taken from the archive),
# at most MAX_OCTETI in total. Each preparation writes to its own folder (/tmp/hds-import.<n>) and moves it to
# /tmp/hds-import only if it is the newest, so two preparations do not mix their files. A lamedb that does not start
# with its header is not copied.
#
# Before import, a backup of the files that the import replaces (copie_de_siguranta): folder
# /etc/enigma2/hds-backup-setari-<date>, with channels, bouquets, timers, and settings; only the last PASTRATE_COPII
# are kept. A half-written lamedb (lib/dvb/db.cpp writes non-atomically) is copied as is, with a note:
# the very receiver with the broken list needs the import, so it is no reason for refusal.
#
# Origin of positions (Components/HdsIstoricSemnal.py, hds_origine_pozitii.json): satellite positions entering the list via import
# are marked as brought from another list (the sign in the Satellites list, as long as the receiver has not received them);
# restoring an import from the receiver's copy puts back the origin from the copy, which has it (copie_de_siguranta takes it).
#
# After writing: bouquet rows not belonging to the channel list are put back, at the end, in the index taken from the copy
# (randuri_buchete_imagine, pune_la_loc_buchetele_imaginii): image bouquets, which it and its extensions write from their
# state, not from the list (userbouquet.hds*: IPTV, DVB-I, DAB+ and DVB-T2 from satellite; extension locations from
# hds_locuri, for example Online Radio), from any source; user bouquets not depending on lamedb (only internet streams,
# bouquets from it or empty, as with internet lists, Components/HdsListeInternet.py), only when the source is not a copy
# of this receiver: returning to a copy brings the list exactly as it was. Files from the source are copied as before, except
# for image bouquets already on the receiver (buchete_imagine_pe_receptor): his remain, with their sub-bouquets, not those from
# the copy. In the result, "buchete_pastrate" (not counted as brought). Then index rows of the copy pointing to a userbouquet
# without a file on the receiver are removed (scoate_randurile_fara_fisier): the bouquet would have nothing to open.
# Bouquet names (TIPAR_BUCHET) receive letters with diacritics, spaces, and &, as in regular lists (from 0.7.7); a name read
# from a FAT stick mounted with iocharset=iso8859-1 (latin-1 bytes) is written to the receiver in UTF-8 (buchet_latin1).
# Imported timers also enter the memory list of RecordTimer (incarca_temporizatoarele, in incheie_importul), otherwise
# the interface output would overwrite them: the remaining list is the union of those on the receiver with those from the copy, without duplicates (timers.xml imported is replaced by this
# union at the first save). Tuner keys put by some images under config.Nims.N.dvbs.* are brought to the image's format, and
# default values of the source image that differ from this one are written (chei_setari_cu_note,
# chei_tuner_imagine). An archive without lamedb or settings directly, but with a copy archive inside (the scheduled copy of
# an image), is searched one level deeper (cuprins_arhiva, _scoate_membrul). At first boot, with a prompt, the same
# import starts Components/HdsImportAltaImagine.py.
#
# Threads: on the enigma2 thread remain only text_setari_acum() (config.pickle(), before starting the thread: the
# config tree is not read from another thread) and channel list reloading (reincarca_canale(), after). Search
# (cauta_surse), preparation (pregateste), backup, and import (importa) read and write to disks, so they run on a
# separate thread (Lucrare; porneste_importul links them). One import at a time, from TV or web: the lock (ocupa
# / elibereaza) is returned only at the end of the thread, and while a preparation or import is running, ocupa() does
# not give it to anyone else. The file imports nothing from enigma2 on load: PC probes use it directly.

import glob
import hashlib
import json
import os
import posixpath
import re
import shutil
import stat
import subprocess
import sys
import threading
import time
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

CALE_ETC = "/etc/enigma2"
CALE_MOUNTS = "/proc/mounts"
CALE_SYS_BLOCK = "/sys/block"
DOSAR_TMP = "/tmp/hds-import"
# 0.7.5 (MA9, Bogdanici13, forum 795, TODO 09.11 16:54): backup archive sent from the computer, from the /import web page.
# It stays in /tmp (receiver memory, until reboot), one at a time: a new archive replaces the previous one. It appears in
# the source list as the computer medium, on TV and web, and is imported like a backup from a stick.
DOSAR_CALCULATOR = "/tmp/hds-import-calculator"
PREFIX_COPIE_RECEPTOR = "hds-backup-setari-"

ADANCIME = 3                  # how deep to search on a medium (root = 0)
MAX_DOSARE = 600              # folders read on a medium
MAX_INTRARI = 5000            # entries read from a single folder (a picon/ folder can have tens of thousands)
TERMEN_S = 20.0               # entire search
MAX_ARHIVA = 32 * 1024 * 1024  # archive sent from the computer (kept in memory); on medium, over it = large archive.
# A tar archive from a stick or disk is read from there, in chunks, so it can be larger: complete backups of other images
# also have the TV guide (epg.dat from etc/enigma2), /home, and modules. Large ones are read after others on the same medium
# (cauta_pe_mediu), so as not to take time from small backups.
MAX_ARHIVA_MEDIU = 256 * 1024 * 1024
MAX_MEMBRI = 20000
MAX_OCTETI = 32 * 1024 * 1024  # total files written from an archive
MAX_DECOMPRIMAT = 512 * 1024 * 1024  # how much is decompressed from an archive, during search and preparation
MAX_EXTRA = 4 * 1024 * 1024  # a network file or a package list from an archive
MAX_INTERIOARE = 3            # archives inside a searched archive (the scheduled backup of an image has one)
PASTRATE_COPII = 5            # import backups kept in /etc/enigma2 (the newest ones)
SEMN_LISTA_PROPRIE = "hds-lista-proprie"          # BQI1912A: in the copy of the user's own list (outside the rotation)
FISIER_LISTA_IMPORTATA = "hds_import_lista.json"  # BQI1912A: signature of the list the last import put in place
REZERVA_SPATIU = 1024 * 1024  # space left free on /etc/enigma2 after the settings backup
# enters the backup without the web interface token (it is only for this receiver) and without debug enabled
CHEI_SCOASE_DIN_COPIE = ("config.plugins.hdswebcontrol.token", "config.crash.enabledebug")

FS_MEDII = ("vfat", "msdos", "exfat", "ntfs", "ntfs3", "fuseblk", "ext2", "ext3", "ext4", "hfsplus", "btrfs", "xfs",
	"f2fs", "tntfs", "texfat", "ufsd", "sdfat")
# Via FUSE (exFAT and NTFS on kernels without drivers): fuseblk, or with the subtype set by the mount program
# (fuseblk.exfat, fuse.exfat, fuseblk.ntfs-3g); the source remains the device (/dev/sda1).
PREFIXE_FS_FUSE = ("fuseblk.", "fuse.")
TIPAR_DISPOZITIV = re.compile(r"^/dev/(sd[a-z]+|hd[a-z]+|mmcblk\d+|nvme\d+n\d+)(?:p?\d+)?$")
SUFIXE_ARHIVA = (".tar.gz", ".tgz", ".tar", ".tar.bz2", ".tbz2", ".tar.xz", ".txz")
# rootfs of an image (from complete image backups): it is not a settings backup and is read very slowly (bz2/xz)
TIPAR_ROOTFS = re.compile(r"^rootfs[^/]*\.(tar|tgz|tbz2|txz)", re.I)
# System folders under an image root (rootfs of another mounted location, a root backup): settings backups are not
# stored there, and descending into them would take up the folder budget and search time.
DOSARE_SISTEM = ("bin", "boot", "dev", "lib", "lib32", "lib64", "media", "mnt", "proc", "run", "sbin", "srv", "sys",
	"tmp", "usr", "var")
# Receiver working mounts in an hds-* folder in /tmp (/tmp is a link to /var/volatile/tmp): multi-boot list
# (Components/HdsPornireMultipla.py, hds-pornire-*), image backup (hds-copie-imagine-radacina). They are not media:
# they last a few seconds, and a search that would read them could stop their unmounting.
TIPAR_MONTARE_LUCRU = re.compile(r"^(?:/var/volatile)?/tmp/hds-[^/]+/?$")
# 0.7.7: locations of other images in receiver memory. Their partition (userdata on SF8008 and related, p3 and p8 on HD51)
# is mounted by the system only as / (subfolder of the booted location) or not at all. It is mounted in DOSAR_MEMORIE % <partition>
# (does not start with hds-import: curata_tmp deletes /tmp/hds-import.*): a partition already mounted with simple mount (a
# second mount with -o ro gives EBUSY on kernel 4.4) and then `mount -o remount,bind,ro` only on it, on the real path (busybox
# searches in /proc/mounts /var/volatile/tmp/..., not /tmp/..., and otherwise does nothing); a partition not mounted with
# ro,noload. Without "ro" proven in mountinfo for our mount: unmounted and skipped (tested on receiver: writing through it fails
# with Read-only file system, and / remains rw).
DOSAR_MEMORIE = "/tmp/hds-locuri-ro-%s"
CALE_MOUNTINFO = "/proc/self/mountinfo"
TIPAR_PARTITIE_MEMORIE = re.compile(r"^/dev/mmcblk0p[1-9][0-9]*$")
CALE_GAZDA = "/oldroot"
# HD Satelit OS (OSL2812A): the settings and the home folder of the running image are folders of its data partition (HDS-DATE) mounted
# there, so they are not a medium with the channels "of another image".
LOCURI_PROPRII = (CALE_ETC, "/home/root")
TIPAR_LOC_MEMORIE = re.compile(r"^linuxrootfs[1-9][0-9]*$")
TERMEN_MEMORIE_S = 5.0          # searching in memory locations, from TERMEN_S
# 0.7.5/0.7.6 (SMB, TODO 15.11 06:20 (import .zip)): copies of some images are zip archives. The zip is read via _ArhivaZip,
# with the same format as tarfile (members, extractfile), so searching and preparation are the same. A zip is judged by its
# contents (list at the end, without decompression), not by size: images to be written from a stick are zip files of hundreds
# of MB without lamedb and are skipped without a message. From the zip, only extracted files are decompressed (MAX_OCTETI).
SUFIXE_ZIP = (".zip",)
MAX_ZIP = 4 * 1024 * 1024 * 1024    # size of a zip on disk (FAT32 does not have files larger than this)
DOSARE_SARITE = ("amiko", "system volume information", "lost+found", "recycler", "recycled")
# Conditional access modules are not recognized by a list of names, but by how they name their files and folders:
# a word (letters and numbers, between signs) ending in "cam", "cams" or "camd", with digits at the end or not
# ("…cam", "…cams", "…camd", "…cam2"); "camera", "campion" or "campina" do not match. Plus
# the standard configuration location, etc/tuxbox/config. The program folder of common modules (usr/<type>s,
# the type name in plural) ends in "cams", so the name rule catches it. The same rule, written separately to
# work alone, in Components/HdsCopieSetari.py (_nume_de_modul).
TIPAR_CUVANT_ACCES = re.compile(r"cams?d?[0-9]*$")
LOCURI_ACCES = ("/etc/tuxbox/config/",)

FISIERE_CANALE = ("lamedb", "lamedb5", "bouquets.tv", "bouquets.radio")
FISIERE_TEMPORIZATOARE = ("timers.xml", "autotimer.xml")
NUME_ORIGINE = "hds_origine_pozitii.json"    # Components/HdsIstoricSemnal.NUME_ORIGINE
NUME_SETARI = ("settings", "settings-fara-token")
# 0.7.7 (BQN, support 365893): the name of a bouquet file is judged by what it is not allowed to have, not by a list
# of allowed letters. Common lists have diacritics in their names (Türksat, TurkmenÄlem), spaces, &, apostrophes, or
# parentheses; the old pattern, ASCII only, left them out during import and in the backup, and their row remained in
# bouquets.tv (the bouquet disappeared without any message). Refused: / and \ (paths), quotes (end the name in the
# FROM BOUQUET row read by the kernel), : and % (the kernel writes them in the reference as %xx and
# decodes them on reading, lib/service/service.cpp, so the index row would no longer have the same name as the file),
# control characters (and C1), line breaks seen by splitlines (U+2028, U+2029), and bytes that are not UTF-8 (surrogateescape
# surrogates: cannot be written to log and JSON). At most MAX_OCTETI_NUME UTF-8 bytes: together with ".new" of
# atomic writes, it fits in 255, the limit of a filename.
MAX_OCTETI_NUME = 250
_TIPAR_NUME_BUCHET = re.compile('^userbouquet\\.[^\\x00-\\x1f\\x7f-\\x9f/\\\\":%\\u2028\\u2029\\ud800-\\udfff]+'
	'\\.(tv|radio)\\Z')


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


class _NumeBuchet(object):
	"""TIPAR_BUCHET: match(name) like a re pattern (None or the match), with length counted in UTF-8 bytes."""

	def match(self, nume):
		if not isinstance(nume, str):
			return None
		m = _TIPAR_NUME_BUCHET.match(nume)
		if m is None or len(nume.encode("utf-8")) > MAX_OCTETI_NUME:
			return None
		return m


TIPAR_BUCHET = _NumeBuchet()
TIPAR_RAND_INDEX = re.compile(r'^#SERVICE\s+1:7:\d+:.*FROM BOUQUET\s+"([^"]+)"', re.I)
INDEXURI_BUCHETE = ("bouquets.tv", "bouquets.radio")
PREFIX_BUCHET_IMAGINE = "userbouquet.hds_"
# 0.7.7: bouquets remaining in the index after import (randuri_buchete_imagine). Image ones:
# userbouquet.hds* (hdsiptv, hdsdvbi, hds_dab, hds_t2, hds_abertis; like Components/HdsBucheteOrfane.PREFIX_PROPRII)
# and roots of extension locations (Components/HdsLocuriLista.py, /etc/enigma2/hds_locuri/<id>.json, "bouquet" field).
PREFIX_BUCHETE_IMAGINE = "userbouquet.hds"
# IPTV from an HD copy Satelit (Components/HdsIptvSurse.py): accounts and their channels in hds_iptv/, groups in
# subbouquet.hdsiptv_*. Without them, the userbouquet.hdsiptv.tv root brought from the copy shows groups that do not open.
DOSAR_IPTV = "hds_iptv"
BUCHET_IPTV = "userbouquet.hdsiptv.tv"
TIPAR_GRUPA_IPTV = re.compile(r"^subbouquet\.hdsiptv_[A-Za-z0-9_.\-]{1,200}\.tv\Z")
TIPAR_FISIER_IPTV = re.compile(r"^(?:surse|(?:canale|filme|grupe-filme|grupe)-[0-9a-f]{8})\.json\Z")
TIPAR_FISIER_SURSA_IPTV = re.compile(r"^(?:canale|filme|grupe-filme|grupe)-([0-9a-f]{8})\.json\Z")
MAX_FISIER_IPTV = 32 * 1024 * 1024
MAX_TOTAL_IPTV = 96 * 1024 * 1024   # all IPTV extracted from an archive (in /tmp, in RAM)
DOSAR_LOCURI = "hds_locuri"
MAX_LOC = 64 * 1024           # a file of the channel list location
# registry, not the user's: favorites come from the source, the last scan belongs to the old list
BUCHETE_LISTEI = ("userbouquet.favourites.tv", "userbouquet.favourites.radio", "userbouquet.LastScanned.tv",
	"userbouquet.LastScanned.radio")
TIPAR_SERVICIU = re.compile(r"^#SERVICE ", re.I)
TIPAR_ETICHETA = re.compile(r"^#SERVICE\s+1:64:", re.I)
TIPAR_TRIMITERE = re.compile(r"^#SERVICE\s+1:7:", re.I)
ANTET_LAMEDB = {"lamedb": "eDVB services /4/", "lamedb5": "eDVB services /5/"}
CHEI_TUNERE = ("config.Nims.",)
TIPAR_CHEIE_NIMS = re.compile(r"^config\.Nims\.(\d+)\.(.+)$")
SUBSECTIUNI_ALTE_TUNERE = ("dvbc.", "dvbt.", "atsc.")
# names under config.Nims.N that say the tuner is satellite (NimManager.py, DVB-S branch)
CHEI_SATELIT = ("diseqcMode", "diseqcA", "diseqcB", "diseqcC", "diseqcD", "simpleSingleSendDiSEqC",
	"simpleDiSEqCSetVoltageTone", "simpleDiSEqCOnlyOnSatChange", "simpleDiSEqCSetCircularLNB", "positionerMode",
	"longitude", "longitudeOrientation", "latitude", "latitudeOrientation", "advanced", "connectedTo", "diseqc13V",
	"toneAmplitude", "powerMeasurement", "powerThreshold", "turningSpeed", "fastTurningBegin", "fastTurningEnd",
	"tuningstepsize", "rotorPositions", "turningspeedH", "turningspeedV", "userSatellitesList")
# signs in settings of images with default diseqcMode "single": one is recognized by backup keys,
# saved images, and the restore wizard, another by "dvbs."
SEMNE_SINGLE = ("config.backupmanager.", "config.imagemanager.", "config.misc.restorewizardrun")
SEMNE_MOD_SIMPLU = ("config.plugins.autobackup.",)
METADATE_ANTENA = ("etc/image-version", "etc/os-release")
MAX_METADATE_ANTENA = 8192
SURSA_NIM = "usr/lib/enigma2/python/Components/NimManager.py"
MAX_SURSA_NIM = 512 * 1024

ORDINE_MEDIU = {"calculator": -1, "retea": 0, "stick": 0, "disc": 1, "dosar": 2, "intern": 2, "memorie": 3, "receptor": 4}
# import choices: (key, source field that must be true for the choice to make sense)
ALEGERI = (("canale", "canale"), ("tunere", "setari"), ("temporizatoare", "temporizatoare"), ("retea", "retea"),
	("picon", "picon"), ("generale", "setari"), ("acces", "acces"), ("pachete", "pachete"))
# network is chosen manually (changing it can interrupt the connection to the web page); plugins mean only the
# offer; access modules: files copied as is and packages re-installed (HdsImportExtra.importa_acces)
ALEGERI_IMPLICITE = {"canale": True, "tunere": True, "temporizatoare": False, "retea": False, "picon": True,
	"generale": True, "acces": True, "pachete": True}


def _(text):
	try:
		import builtins
		return builtins._(text)
	except (AttributeError, ImportError, NameError):
		return text


def _jurnal(text):
	print("[HdsImportSurse] %s" % text)


def _extra():
	"""Components/HdsImportExtra.py; without the Components package (PC tests), the file next to it."""
	try:
		from Components import HdsImportExtra
		return HdsImportExtra
	except ImportError:
		modul = sys.modules.get("hds_import_extra")
		if modul is None:
			import importlib.util
			spec = importlib.util.spec_from_file_location("hds_import_extra",
				os.path.join(os.path.dirname(os.path.abspath(__file__)), "HdsImportExtra.py"))
			modul = importlib.util.module_from_spec(spec)
			sys.modules["hds_import_extra"] = modul
			spec.loader.exec_module(modul)
		return modul


def _iptv():
	"""Components/HdsIptvSurse.py; without the Components package (PC tests), the file next to it."""
	try:
		from Components import HdsIptvSurse
		return HdsIptvSurse
	except ImportError:
		modul = sys.modules.get("HdsIptvSurse") or sys.modules.get("hds_iptv_surse")
		if modul is None:
			import importlib.util
			spec = importlib.util.spec_from_file_location("hds_iptv_surse",
				os.path.join(os.path.dirname(os.path.abspath(__file__)), "HdsIptvSurse.py"))
			modul = importlib.util.module_from_spec(spec)
			sys.modules["hds_iptv_surse"] = modul
			spec.loader.exec_module(modul)
		return modul


def _rel_extra(norm):
	"""The part at the end of the path of an archive member that is a network file or a package list
	(HdsImportExtra.fel_extra): (backup root, rel) or None."""
	parti = norm.split("/")
	X = _extra()
	for i in range(len(parti)):
		rel = "/".join(parti[i:])
		if X.fel_extra(rel):
			return "/".join(parti[:i]), rel
	return None


def _forma_ro(unu, multe, n):
	"""Without Components/HdsPlural (module loaded alone): plural from the catalog installed by enigma2, if any; otherwise
	the Romanian form (msgids are in Romanian): one for n == 1, otherwise many, without "de" ("20 channels")."""
	try:
		import builtins
		f = getattr(getattr(builtins.__dict__.get("_"), "__self__", None), "ngettext", None)
		if f is not None:
			return f(unu, multe, n)
	except Exception:
		pass
	return unu if n == 1 else multe


def ngettext(unu, multe, n):
	"""Translated plural (Components/HdsPlural.ngettext: forms from the language's Plural-Forms, returned as Form, whose % works
	even when the form for 1 does not have the number, like "un canal" from ro.po). Without the Components package (PC tests),
	the Romanian form above. The name is the one known by xgettext."""
	try:
		from Components.HdsPlural import ngettext as plural
	except ImportError:
		return _forma_ro(unu, multe, n)
	return plural(unu, multe, n)


# ---------------------------------------------------------------- filenames

def fisier_permis(nume):
	"""Name of a file in the import whitelist (name only, no folder)."""
	return (nume in FISIERE_CANALE or nume in FISIERE_TEMPORIZATOARE or nume in NUME_SETARI
		or bool(TIPAR_BUCHET.match(nume)) or buchet_latin1(nume) is not None)


def buchet_latin1(nume):
	"""UTF-8 name of a bouquet read from a FAT stick: receiver kernels mount FAT with iocharset=iso8859-1 (SF8008:
	/media/hdd), so a userbouquet.Türksat.tv file put from a computer comes with ü as a latin-1 byte, i.e., a name that is
	not UTF-8 (surrogates in Python), and the row in bouquets.tv requires it in UTF-8. Also UTF-8 read as latin-1 (below).
	None when the name is already good or does not become a good bouquet name (TIPAR_BUCHET)."""
	if not isinstance(nume, str) or not nume.startswith("userbouquet."):
		return None
	try:
		nume.encode("utf-8")
	except UnicodeEncodeError:
		try:
			reparat = nume.encode("utf-8", "surrogateescape").decode("latin-1")
		except UnicodeError:
			return None
		return reparat if TIPAR_BUCHET.match(reparat) else None
	# 0.7.7 (UTF): FAT sticks are now mounted with utf8. A file written by the receiver to the stick before (FTP, Samba, copied
	# from the receiver, with iso8859-1 mount) has UTF-8 bytes in FAT as latin-1 letters, so it comes as TÃ¼rksat: the name
	# which, written back in latin-1, is good UTF-8 and different from it is the true name (the one in bouquets.tv).
	try:
		reparat = nume.encode("latin-1").decode("utf-8")
	except UnicodeError:
		return None
	return reparat if reparat != nume and TIPAR_BUCHET.match(reparat) else None


def nume_tinta(nume):
	"""settings-without-token (manual backup format) is imported as settings; a bouquet with a name in latin-1 (FAT stick), with
	the UTF-8 name (buchet_latin1)."""
	if nume in NUME_SETARI:
		return "settings"
	return buchet_latin1(nume) or nume


def _nume_de_modul(nume):
	"""A word from `nume` (split by any non-alphanumeric sign) has the form of conditional access module
	names (TIPAR_CUVANT_ACCES)."""
	return any(TIPAR_CUVANT_ACCES.search(c) for c in re.split(r"[^a-z0-9]+", nume.lower()))


def _loc_acces(cale):
	"""`cale` passes through one of the standard conditional access module locations (LOCURI_ACCES)."""
	c = "/" + cale.replace("\\", "/").strip("/") + "/"
	return any(loc in c for loc in LOCURI_ACCES)


def _are_cam(nume):
	"""The name or path (of an archive member) is that of a conditional access module, by name or by location."""
	return _nume_de_modul(nume) or _loc_acces(nume)


def _are_cam_fisier(cale):
	"""_are_cam for a file in the whitelist (fisier_permis) from an archive: a user bouquet (TIPAR_BUCHET) is judged only by its
	folders and location, not by name. The name comes from what the user wrote (Webcams, Live cam) and may have the form of module
	names, but the file is a channel list (as in Components/HdsCopieSetari.py). Otherwise, the bouquet was missing from the archive
	contents (number of bouquets shown to the user), although extracting from the archive took it."""
	dosar, nume = posixpath.split(cale)
	if TIPAR_BUCHET.match(nume) or buchet_latin1(nume) is not None:
		return bool(dosar and _nume_de_modul(dosar)) or _loc_acces(cale)
	return _are_cam(cale)


def _sarit(nume):
	n = nume.lower()
	return n.startswith(".") or n.startswith("$") or n in DOSARE_SARITE or _are_cam(n)


def este_arhiva(nume):
	"""An archive is judged by its contents, not by name: a channel backup that has an access module word in its name
	("…before-<module>…") is good, and a module archive does not have lamedb or settings, so it does not become a source
	(cuprins_arhiva). Tar or zip."""
	return este_tar(nume) or este_zip(nume)


def este_tar(nume):
	return nume.lower().endswith(SUFIXE_ARHIVA)


def este_zip(nume):
	return nume.lower().endswith(SUFIXE_ZIP)


class _MembruZip(object):
	"""A zip member as a tarfile member (name, size, mode, offset_data, isreg). Names with backslashes (some Windows programs)
	are written with /; folders, symbolic links (in external_attr), and encrypted members are not regular files,
	so they are never read. offset_data is 0: zip files are not decompressed in order, only what is extracted."""

	def __init__(self, info):
		self.info = info
		nume = info.filename
		if not info.flag_bits & 0x800:
			# Without the UTF-8 flag (bit 11), zipfile reads names as cp437, but Linux-made zips have it in UTF-8:
			# userbouquet.Türksat.tv became userbouquet.T├╝rksat.tv and no longer matched the row in bouquets.tv. A true
			# cp437 name (Türksat from Windows) is not valid UTF-8 after conversion, so it remains as read by zipfile.
			try:
				nume = nume.encode("cp437").decode("utf-8")
			except (UnicodeEncodeError, UnicodeDecodeError):
				pass
		self.name = nume.replace("\\", "/")
		mod = (info.external_attr >> 16) & 0xFFFF
		self._legatura = bool(mod) and stat.S_ISLNK(mod)
		self._dosar = info.filename.endswith(("/", "\\")) or (bool(mod) and stat.S_ISDIR(mod))
		self._criptat = bool(info.flag_bits & 0x1)
		self.mode = (mod & 0o7777) or 0o644
		self.size = info.file_size
		self.offset_data = 0

	def isreg(self):
		return not (self._dosar or self._legatura or self._criptat)

	isfile = isreg

	def isdir(self):
		return self._dosar


class _ArhivaZip(object):
	"""A zip opened as a tarfile.TarFile, as long as I use search and preparation: members in order,
	extractfile, with."""

	def __init__(self, cale):
		import zipfile
		self._z = zipfile.ZipFile(cale)

	def __iter__(self):
		for info in self._z.infolist():
			yield _MembruZip(info)

	def extractfile(self, membru):
		if not membru.isreg():
			return None
		return self._z.open(membru.info)

	def close(self):
		self._z.close()

	def __enter__(self):
		return self

	def __exit__(self, *exc):
		self.close()


class _Arhive(object):
	"""Instead of the tarfile module when reading backups: open(path) opens a zip with _ArhivaZip and everything else (including
	internal archives, passed as fileobj) with tarfile."""

	def __getattr__(self, nume):
		import tarfile
		return getattr(tarfile, nume)

	def open(self, name=None, mode="r", fileobj=None, **kw):
		import tarfile
		if fileobj is None and name and este_zip(os.path.basename(name)):
			return _ArhivaZip(name)
		return tarfile.open(name, mode, fileobj=fileobj, **kw)


def _arhive():
	return _Arhive()


def zip_pare_copie(cale):
	"""The list from the end of the zip (without decompression) has an import file or a backup tar archive. False for zips
	that are not backups (images to be written to stick, picons): they are skipped without a message. True even when the
	zip cannot be read: the reason is given by cuprins_arhiva."""
	import zipfile
	try:
		with zipfile.ZipFile(cale) as z:
			for i, info in enumerate(z.infolist()):
				if i >= 20000:
					return True
				nume = posixpath.basename(info.filename.replace("\\", "/"))
				if fisier_permis(nume):
					return True
				# scheduled backup of an image (a backup tar archive inside); the rootfs of an image is not a backup
				if este_tar(nume) and 0 < info.file_size <= MAX_ARHIVA and not nume.lower().startswith("rootfs"):
					return True
	except Exception:
		return True
	return False


def _normalizat(nume):
	"""The path of an archive member, without "./" at the beginning, or None for an absolute path or one with ".."."""
	if not nume or nume.startswith("/") or "\\" in nume:
		return None
	parti = [p for p in nume.split("/") if p not in ("", ".")]
	if not parti or ".." in parti:
		return None
	return "/".join(parti)


def cuprins_dosar(nume_fisiere):
	"""{"channels", "lamedb", "settings", "timers", "bouquets"} for file names in a folder, or None when the
	folder has neither channels (lamedb) nor settings. "lamedb": list in the format the image reads (lib/dvb/db.cpp
	only reads lamedb, format 4; lamedb5 alone does not bring channels)."""
	nume = set(nume_fisiere)
	canale = bool(nume & set(FISIERE_CANALE[:2]))
	setari = bool(nume & set(NUME_SETARI))
	if not (canale or setari):
		return None
	return {
		"canale": canale,
		"lamedb": "lamedb" in nume,
		"lamedb5": "lamedb5" in nume,
		"setari": setari,
		"temporizatoare": bool(nume & set(FISIERE_TEMPORIZATOARE)),
		"buchete": len([n for n in nume if TIPAR_BUCHET.match(n) or buchet_latin1(n)]),
	}


# ---------------------------------------------------------------- mounted media

def _montari(cale_mounts):
	"""[(device, mountpoint, type)] from /proc/mounts, in mount order."""
	lista = []
	try:
		with open(cale_mounts, "r", encoding="utf-8", errors="surrogateescape") as f:
			for rand in f:
				parti = rand.split()
				if len(parti) >= 3:
					lista.append((parti[0], parti[1].replace("\\040", " "), parti[2]))
	except (OSError, IOError):
		pass
	return lista


def disc_din_dispozitiv(dispozitiv):
	"""/dev/sda1 -> sda, /dev/mmcblk1p1 -> mmcblk1, /dev/nvme0n1p2 -> nvme0n1; None for anything else."""
	m = TIPAR_DISPOZITIV.match(dispozitiv or "")
	return m.group(1) if m else None


def _citeste_sys(cale):
	try:
		with open(cale, "r") as f:
			return f.read().strip()
	except (OSError, IOError):
		return ""


def este_amovibil(disc, sys_block=CALE_SYS_BLOCK, citeste=None, realpath=None):
	"""Stick or card: /sys/block/<disk>/removable = 1, device path goes through USB, or an mmcblk card that
	is not the onboard memory (that is distinguished in medii(), by root)."""
	citeste = citeste or _citeste_sys
	realpath = realpath or os.path.realpath
	if citeste(posixpath.join(sys_block, disc, "removable")) == "1":
		return True
	try:
		# 0.8.0 (MNT1): also on the old sysfs (Vu+ Duo2), where the disk location comes only from /sys/block/<disk>/device
		if "/usb" in _blocuri().physicalBlockPath(realpath(posixpath.join(sys_block, disc)), realpath, sys_block):
			return True
	except (OSError, ValueError):
		pass
	return disc.startswith("mmcblk")


def eticheta(punct, dispozitiv):
	"""Short name of the media: the last name from the mount point, without the device suffix
	(/run/media/STICK-sda1 -> STICK)."""
	baza = posixpath.basename(punct.rstrip("/")) or punct
	sufix = "-" + posixpath.basename(dispozitiv or "")
	if len(baza) > len(sufix) and baza.endswith(sufix):
		baza = baza[:-len(sufix)]
	return baza


def medii_de_proba(text):
	"""Media from the HDS_COPIE_MEDII variable ("<folder>|<stick or disk>|<label>;...", same as in
	Components/HdsCopieSetari.py), only for testing: in the emulator, a bound folder appears in /proc/mounts as the
	machine's disk, and container folders would also appear as disks. init does not set it."""
	rez = []
	for parte in (text or "").split(";"):
		if not parte.strip():
			continue
		bucati = parte.split("|")
		punct = bucati[0]
		fel = bucati[1] if len(bucati) > 1 and bucati[1] in ("stick", "disc") else "stick"
		eticheta_ = bucati[2] if len(bucati) > 2 else posixpath.basename(punct.rstrip("/\\"))
		if os.path.isdir(punct):
			rez.append({"punct": punct, "dispozitiv": "", "fel": fel, "eticheta": eticheta_})
	rez.sort(key=lambda m: ORDINE_MEDIU[m["fel"]])
	return rez


def fel_fs_mediu(fel_fs):
	"""File system type of a stick, card, or disk (FS_MEDII, or FUSE with subtype: PREFIXE_FS_FUSE)."""
	f = (fel_fs or "").lower()
	return f in FS_MEDII or f.startswith(PREFIXE_FS_FUSE)


def _radacini_montari(cale_mountinfo):
	"""{mount point: root field from mountinfo} (which folder of the partition the mount shows: "/" = entire partition); {}
	when the file is missing."""
	rez = {}
	try:
		with open(cale_mountinfo, "r", encoding="utf-8", errors="surrogateescape") as f:
			for rand in f:
				a = rand.split(" - ", 1)[0].split()
				if len(a) >= 5:
					rez.setdefault(a[4].replace("\\040", " "), a[3].replace("\\040", " "))
	except (OSError, IOError):
		pass
	return rez


def _peCalculator():
	"""HD Satelit on a computer (Windows, Linux, OS): the texts speak about the computer, not about a receiver."""
	try:
		from Components.HdsResursePC import pePC
		return pePC()
	except ImportError:
		return False


def _inWindows():
	"""Inside HD Satelit Windows: there is no table of mounts there, the drives are asked from Windows (Components/HdsWindowsInfo.medii)."""
	return sys.platform == "win32" and os.environ.get("HDS_PC") == "1"


def medii_windows():
	"""The sticks, the external disks and the person's own folders (Downloads, Desktop, Documents) of a Windows computer, in the form of medii(). WIN3012A: until 0.8.2.1 no
	stick was ever found there, whatever it had on it."""
	from Components import HdsWindowsInfo
	rez = [{"punct": punct, "dispozitiv": "", "fel": fel, "eticheta": nume} for punct, fel, nume in HdsWindowsInfo.medii()]
	for m in rez:
		if m["fel"] == "dosar":
			m["adancime"] = 2     # a backup that was downloaded, or unpacked there; not every folder of the person
	rez.sort(key=lambda m: ORDINE_MEDIU[m["fel"]])
	return rez


def medii(cale_mounts=CALE_MOUNTS, sys_block=CALE_SYS_BLOCK, citeste=None, realpath=None, discul_pornirii=False,
		cale_mountinfo=None, jurnal=None):
	"""Media scanned: [{"point", "device", "type" (stick / disk / internal), "label"}], sticks first, then
	disks, then other internal memory partitions; a device mounted twice appears once. The receiver root
	is not a source. With HDS_COPIE_MEDII set (probes only) and /proc/mounts implicit: media from variable
	(medii_de_proba). discul_pornirii
	(import scan): when the image boots from a stick or disk (a USB or HDD location, root=/dev/sdaN), its other
	partitions are still the user's stick or disk, judged like any stick or disk; "internal" remains only
	the onboard memory (mmcblk). The root partition mounted ENTIRELY and elsewhere (e.g., /media/hdd at a disk location,
	mountinfo root field = "/") also enters, with "root": True; the currently booted location is skipped
	during scan (_own_keys), so the image does not find itself. log (list, optional) receives one line for
	each block device mount that does not become a medium, with the reason."""
	if cale_mounts == CALE_MOUNTS and os.environ.get("HDS_COPIE_MEDII"):
		return medii_de_proba(os.environ["HDS_COPIE_MEDII"])
	if cale_mounts == CALE_MOUNTS and _inWindows():
		return medii_windows()
	montari = _montari(cale_mounts)
	dispozitiv_radacina = None
	for disp, punct, _fel in montari:
		if punct == "/":
			dispozitiv_radacina = disp
	disc_radacina = disc_din_dispozitiv(dispozitiv_radacina)
	radacini = {}
	if discul_pornirii:
		if cale_mountinfo is None and cale_mounts == CALE_MOUNTS:
			cale_mountinfo = "/proc/self/mountinfo"
		radacini = _radacini_montari(cale_mountinfo) if cale_mountinfo else {}

	def sarit(disp, punct, fel_fs, motiv):
		if jurnal is not None:
			jurnal.append("%s %s (%s): %s" % (disp, punct, fel_fs, motiv))

	rez = []
	vazute = set()
	feluri_disc = {}
	for disp, punct, fel_fs in montari:
		disc = disc_din_dispozitiv(disp)
		if disc is None or punct == "/":
			continue
		if not fel_fs_mediu(fel_fs):
			sarit(disp, punct, fel_fs, "felul sistemului de fisiere")
			continue
		if punct in LOCURI_PROPRII:
			sarit(disp, punct, fel_fs, "dosarul imaginii pornite")
			continue
		if TIPAR_MONTARE_LUCRU.match(punct):
			sarit(disp, punct, fel_fs, "montare de lucru a receptorului")
			continue
		radacina_intreaga = False
		if disp == dispozitiv_radacina:
			if radacini.get(punct) != "/":
				sarit(disp, punct, fel_fs, "partitia imaginii pornite (numai locul ei)")
				continue
			radacina_intreaga = True
		if punct.startswith(("/boot", "/proc", "/sys", "/dev")):
			sarit(disp, punct, fel_fs, "loc al sistemului")
			continue
		# same file system mounted twice = same root (device and inode); a "bind" mount of another folder
		# on it has a different inode and remains; a file mounted over a file is not media
		try:
			st = os.stat(punct)
			if not stat.S_ISDIR(st.st_mode):
				continue
			cheie = (st.st_dev, st.st_ino)
		except OSError:
			cheie = disp
		if cheie in vazute:
			continue
		vazute.add(cheie)
		if disc == disc_radacina and (not discul_pornirii or disc.startswith("mmcblk")):
			fel = "intern"
		else:
			if disc not in feluri_disc:
				feluri_disc[disc] = "stick" if este_amovibil(disc, sys_block, citeste, realpath) else "disc"
			fel = feluri_disc[disc]
		m = {"punct": punct, "dispozitiv": disp, "fel": fel, "eticheta": eticheta(punct, disp)}
		if radacina_intreaga:
			m["radacina"] = True
		rez.append(m)
	rez.sort(key=lambda m: ORDINE_MEDIU[m["fel"]])
	return rez


def nume_mediu(mediu):
	fel = mediu.get("fel")
	nume = mediu.get("eticheta") or mediu.get("punct") or ""
	if fel == "stick":
		if (mediu.get("dispozitiv") or "").startswith("/dev/mmcblk"):
			return _("Card de memorie „%s”") % nume
		return _("Stick USB „%s”") % nume
	if fel == "disc":
		return _("Disc „%s”") % nume
	if fel == "intern":
		return _("Memoria receptorului, partiția „%s”") % nume
	if fel == "memorie":
		# location of another image in memory (surse_memorie); the location is visible in the source row (linuxrootfsN/etc/enigma2)
		return _("Memoria receptorului")
	if fel == "calculator":
		return _("Trimisă din calculator")
	if fel == "dosar":
		return _("Folder %s") % nume
	if fel == "retea":
		return _("Receiver in the network: %s") % nume
	if _peCalculator():
		return _("Backups made on this computer")
	return _("Copiile de siguranță de pe receptor")


# ---------------------------------------------------------------- image from which a folder originates

def identifica_distributie(cale_radacina):
	"""Image name from the root of a backup (etc/image-version, etc/issue, etc/os-release), or ""."""
	etc = os.path.join(cale_radacina, "etc")
	try:
		with open(os.path.join(etc, "image-version"), "r", encoding="utf-8", errors="replace") as f:
			info = {}
			for rand in f:
				if "=" in rand:
					k, v = rand.strip().split("=", 1)
					info[k.lower()] = v.strip("\"'")
		nume = info.get("creator") or info.get("distro") or info.get("distroname") or ""
		versiune = info.get("imageversion") or info.get("version") or ""
		if nume:
			return ("%s %s" % (nume, versiune)).strip()[:60]
	except (OSError, IOError, ValueError):
		pass
	for nume_fisier in ("issue", "issue.net"):
		try:
			with open(os.path.join(etc, nume_fisier), "r", encoding="utf-8", errors="replace") as f:
				curat = re.sub(r"\\[a-zA-Z]", "", f.readline().strip()).strip()
			if curat and not curat.startswith("Poky"):
				return curat[:60]
		except (OSError, IOError):
			pass
	try:
		with open(os.path.join(etc, "os-release"), "r", encoding="utf-8", errors="replace") as f:
			for rand in f:
				if rand.startswith("PRETTY_NAME="):
					return rand.split("=", 1)[1].strip("\"'\n")[:60]
	except (OSError, IOError):
		pass
	return ""


# ---------------------------------------------------------------- search

def _prea_mult_decomprimat(m, max_decomprimat):
	"""The member exceeds the decompressed byte limit: tarfile reads the archive in order, and offset_data + size is how
	much has been decompressed to its end."""
	return getattr(m, "offset_data", 0) + max(0, getattr(m, "size", 0)) > max_decomprimat


def _loc_acces_membru(norm):
	"""The path of an archive member passes through one of the access module file locations (under any root)."""
	c = "/" + norm + "/"
	return any("/" + loc + "/" in c for loc in _extra().LOCURI_ACCES)


def _membri_arhiva(t, nume_arhiva, max_membri, termen, max_decomprimat, interioare=None, extra=None, acces=None):
	"""{folder: {name}} with files from the whitelist of an opened archive (`t`, read in order), or None when a limit
	is exceeded. In `interioare` (if provided) it puts members that are themselves backup archives (regular files, not links,
	at most MAX_ARHIVA), in `extra` the paths of network files and package lists (_rel_extra), and in `acces` the paths of
	regular files from access module locations (only to be counted under the backup root; they are not extracted and do not
	end up in the source). At a limit
	(members, decompressed bytes, timeout), the folder with lamedb or settings found up to that point remains: complete
	backups of other images have etc/enigma2 and the TV guide, /home or modules after, and the backup is not lost because
	of them (preparation stops at the same limit, _scoate_din_arhiva). Without such a folder: None."""
	pe_dosare = {}

	def la_limita(motiv):
		if _cel_mai_bun_dosar(pe_dosare) is not None:
			_jurnal("arhivă citită până la limită %s (%s); copia găsită până acolo rămâne" % (nume_arhiva, motiv))
			return pe_dosare
		_jurnal("arhivă sărită %s: %s" % (nume_arhiva, motiv))
		return None

	for i, m in enumerate(t):
		if i >= max_membri:
			return la_limita("prea mulți membri")
		if _prea_mult_decomprimat(m, max_decomprimat):
			return la_limita("prea mare după decomprimare")
		if termen is not None and i % 50 == 49 and time.time() > termen:
			return la_limita("s-a terminat timpul căutării")
		if not m.isreg():
			continue
		norm = _normalizat(m.name)
		if norm is None:
			continue
		dosar, nume = posixpath.split(norm)
		if fisier_permis(nume) and not _are_cam_fisier(norm):
			pe_dosare.setdefault(dosar, set()).add(nume)
		elif (acces is not None and len(acces) < _extra().MAX_FISIERE_ACCES and _loc_acces_membru(norm)
				and m.size <= _extra().MAX_FISIER_ACCES):
			acces.append(norm)
		elif (extra is not None and len(extra) < 64 and not _are_cam(norm) and 0 < m.size <= MAX_EXTRA
				and _rel_extra(norm)):
			extra.append(norm)
		elif (interioare is not None and este_tar(nume) and not nume.startswith(".") and not _are_cam(norm)
				and 0 < m.size <= MAX_ARHIVA):
			interioare.append(norm)
	return pe_dosare


def _cel_mai_bun_dosar(pe_dosare, extra=None, acces=None):
	bune = [(d, cuprins_dosar(n), len(n)) for d, n in (pe_dosare or {}).items()]
	bune = [b for b in bune if b[1]]
	if not bune:
		return None
	bune.sort(key=lambda b: (not b[0].endswith("etc/enigma2"), not b[0].endswith("enigma2"), -b[2], b[0]))
	dosar, cuprins = bune[0][0], bune[0][1]
	cuprins["extra"] = extra_sub_radacina(dosar, extra or ())
	cuprins["acces"] = len(acces_sub_radacina(dosar, acces or ()))
	return dosar, cuprins


def acces_sub_radacina(dosar, membri):
	"""Paths under the backup root (its etc/enigma2, like extra_sub_radacina) of `membri` that are
	access module files (HdsImportExtra.este_loc_acces); a flat backup has no root, so none."""
	X = _extra()
	rad = X.radacina_copiei(dosar)
	if rad is None:
		return []
	rez = []
	for norm in membri:
		if rad and not norm.startswith(rad + "/"):
			continue
		rel = norm[len(rad) + 1:] if rad else norm
		if X.este_loc_acces(rel):
			rez.append(rel)
	return rez


def extra_sub_radacina(dosar, membri):
	"""Paths under the backup root (HdsImportExtra.radacina_copiei(folder); for a flat backup, the archive
	root) of `membri` that are network files or package lists."""
	X = _extra()
	rad = X.radacina_copiei(dosar) or ""
	rez = []
	for norm in membri:
		if rad and not norm.startswith(rad + "/"):
			continue
		rel = norm[len(rad) + 1:] if rad else norm
		if X.fel_extra(rel) and rel not in rez:
			rez.append(rel)
	return sorted(rez)


def _cuprins_interior(tarfile, cale, membru, max_membri, termen, max_decomprimat):
	"""Content of archive `membru` found in archive `cale` (scheduled image copy: the dated archive contains
	<name>-AutoBackup<MAC>.tar.gz, without folder), read as a stream, with the same limits. (folder, content) or None."""
	with tarfile.open(cale, "r:*") as t:
		for m in t:
			if m.isreg() and _normalizat(m.name) == membru:
				f = t.extractfile(m)
				if f is None:
					return None
				extra = []
				acces = []
				with tarfile.open(fileobj=f, mode="r|*") as interior:
					pe_dosare = _membri_arhiva(interior, "%s/%s" % (os.path.basename(cale), membru), max_membri,
						termen, max_decomprimat, extra=extra, acces=acces)
				return _cel_mai_bun_dosar(pe_dosare, extra, acces)
	return None


def _motiv_necitita(eroare):
	"""Reason type for an archive that cannot be read (necitite, text_necitite)."""
	import tarfile
	if isinstance(eroare, tarfile.ReadError):
		mesaj = str(eroare).lower()
		# truncated archive: tarfile says "unexpected end of data" or "truncated", otherwise it is not a tar archive
		return "rupta" if ("end of data" in mesaj or "truncated" in mesaj) else "nu_e_tar"
	if isinstance(eroare, (EOFError, tarfile.TarError)):
		return "rupta"
	if isinstance(eroare, OSError) and eroare.__class__.__name__ not in ("BadGzipFile", "LZMAError"):
		return "mediu"
	return "rupta"


def cuprins_arhiva(cale, max_membri=MAX_MEMBRI, termen=None, max_decomprimat=MAX_DECOMPRIMAT, necitite=None):
	"""(folder from archive, its content) for the folder with the most import files that has lamedb or settings
	(etc/enigma2 first), or None: broken archive, without such, with too many members, with too many decompressed
	bytes, or scan reached `termen` (time.time()) in the middle. When the archive does not have such directly, but
	contains other copy archives (scheduled image copy), it searches one level deeper, in at most MAX_INTERIOARE
	of them; then the content also has "internal" (member name). unread (list, optional) receives (archive name,
	reason) when the archive cannot be read at all or is too large for the scan: the user finds out why their copy
	does not appear (821342 assistance: tar.tar skipped without any message)."""
	tarfile = _arhive()
	if este_zip(os.path.basename(cale)) and not zip_pare_copie(cale):
		return None
	interioare = []
	extra = []
	acces = []
	try:
		with tarfile.open(cale, "r:*") as t:
			pe_dosare = _membri_arhiva(t, os.path.basename(cale), max_membri, termen, max_decomprimat, interioare,
				extra, acces)
	except Exception as eroare:  # tarfile.TarError, EOFError, OSError, zlib.error, lzma.LZMAError
		_jurnal("arhivă necitită %s: %s" % (os.path.basename(cale), eroare.__class__.__name__))
		if necitite is not None:
			necitite.append((os.path.basename(cale), _motiv_necitita(eroare)))
		return None
	if pe_dosare is None:
		# too many members or too much to decompress; the search timeout reached is not the archive's fault
		if necitite is not None and not (termen is not None and time.time() > termen):
			necitite.append((os.path.basename(cale), "prea_mare"))
		return None
	gasit = _cel_mai_bun_dosar(pe_dosare, extra, acces)
	if gasit:
		return gasit
	for membru in interioare[:MAX_INTERIOARE]:
		if termen is not None and time.time() > termen:
			break
		try:
			gasit = _cuprins_interior(tarfile, cale, membru, max_membri, termen, max_decomprimat)
		except Exception as eroare:  # internal archive corrupted
			_jurnal("arhivă necitită %s/%s: %s" % (os.path.basename(cale), membru, eroare.__class__.__name__))
			continue
		if gasit:
			cuprins = dict(gasit[1])
			cuprins["interioara"] = membru
			return gasit[0], cuprins
	return None


def _timp(cale):
	try:
		return os.path.getmtime(cale)
	except OSError:
		return 0


def _sursa(mediu, cale, fel, cuprins, timp, rel, imagine="", dosar_arhiva=""):
	interioara = cuprins.get("interioara", "") if fel == "arhiva" else ""
	try:
		ex = _extra().cuprins_extra(cale, fel, cale if fel == "arhiva" else "", cuprins.get("extra") or ())
	except Exception as eroare:
		_jurnal("părțile de lângă canale %s: %s" % (os.path.basename(cale), eroare.__class__.__name__))
		ex = {"retea": False, "picon": False, "pachete": False, "acces": False}
	if fel == "dosar":
		id_sursa = cale
	elif interioara:
		id_sursa = cale + "#" + interioara + "!" + dosar_arhiva
	else:
		id_sursa = cale + "#" + dosar_arhiva
	return {
		"id": id_sursa,
		"cale": cale,
		"fel": fel,
		"dosar_arhiva": dosar_arhiva,
		"arhiva_interioara": interioara,
		"mediu": mediu["fel"],
		"mediu_nume": nume_mediu(mediu),
		"punct": mediu.get("punct", ""),
		"rel": rel,
		"imagine": imagine,
		"timp": timp,
		"canale": cuprins["canale"],
		"lamedb": cuprins.get("lamedb", cuprins["canale"]),
		"lamedb5": bool(cuprins.get("lamedb5")),
		"setari": cuprins["setari"],
		"temporizatoare": cuprins["temporizatoare"],
		"buchete": cuprins["buchete"],
		"retea": bool(ex.get("retea")),
		"picon": bool(ex.get("picon")),
		"pachete": bool(ex.get("pachete")),
		# access module files: only if they exist (no path, no name)
		"acces": bool(cuprins.get("acces")) if fel == "arhiva" else bool(ex.get("acces")),
		"extra": list(cuprins.get("extra") or []) if fel == "arhiva" else [],
	}


def _timp_dosar(dosar, nume):
	return max([_timp(os.path.join(dosar, n)) for n in nume if n in FISIERE_CANALE or n in NUME_SETARI] or [0])


def _intrari(dosar, termen, max_intrari=MAX_INTRARI):
	"""(files, folders, archives) of a folder, chosen first by name and then by entry type given by readdir
	(os.scandir: no stat on each entry, so a folder with thousands of images does not cost thousands of reads
	on the stick): whitelist files, folders not skipped by name (amiko/, hidden, Windows, conditional access
	modules), backup archives ("._name.tar.gz" is the sidecar file left by macOS on a FAT stick, not an archive).
	Symbolic links are not included. At most max_intrari entries; None if the folder cannot be read."""
	fisiere, dosare, arhive = [], [], []
	try:
		with os.scandir(dosar) as it:
			for i, e in enumerate(it):
				if i >= max_intrari or (i % 200 == 199 and time.time() > termen):
					break
				n = e.name
				permis = fisier_permis(n)
				arhiva = not permis and este_arhiva(n) and not n.startswith(".")
				try:
					if e.is_symlink():
						continue
					if permis or arhiva:
						if e.is_file(follow_symlinks=False):
							(fisiere if permis else arhive).append(n)
					elif not _sarit(n) and not _loc_acces(os.path.join(dosar, n)) and e.is_dir(follow_symlinks=False):
						dosare.append(n)
				except OSError:
					continue
	except OSError:
		return None
	return sorted(fisiere), sorted(dosare), sorted(arhive)


def _cheie_dosar(cale):
	try:
		st = os.stat(cale)
		return (st.st_dev, st.st_ino)
	except OSError:
		return None


def _chei_proprii():
	"""(device, inode) of the root and /etc/enigma2 of the booted image: on the root partition mounted entirely (media
	with "root"), the currently booted location is not another image's backup and is not read."""
	return set(k for k in (_cheie_dosar("/"), _cheie_dosar(CALE_ETC)) if k)


def _radacina_imagine(dosare):
	"""The folder has the form of an image root (etc next to usr, bin or sbin): rootfs of another location, a copy of
	the root."""
	return "etc" in dosare and any(n in dosare for n in ("usr", "bin", "sbin"))


def _antena_din_loc(sursa, mediu):
	"""Inspect a live slot while mounted. Keep only the slot label and satellite tuner indices."""
	if not sursa["setari"] or sursa["fel"] != "dosar":
		return
	rel = sursa["rel"].replace("\\", "/")
	if mediu["fel"] == "memorie" and rel == "etc/enigma2":
		loc = mediu["eticheta"]
	else:
		loc, _, rest = rel.partition("/")
		if rest != "etc/enigma2" or not TIPAR_LOC_MEMORIE.fullmatch(loc):
			return
	cale = _fisier_setari(sursa["cale"])
	if not cale or os.path.islink(cale) or _cheie_dosar(sursa["cale"]) in _chei_proprii():
		return
	try:
		# Do not load unrelated settings or unrestricted files during discovery.
		if os.path.getsize(cale) > MAX_OCTETI:
			return
		chei, _notes = chei_tuner_imagine(_citeste_settings(cale, CHEI_TUNERE))
	except (OSError, ValueError):
		return
	tunere = set()
	for k in chei:
		m = TIPAR_CHEIE_NIMS.match(k)
		if m and (m.group(2).split(".", 1)[0] in CHEI_SATELIT or
				(m.group(2) == "configMode" and chei[k] in ("simple", "advanced"))):
			slot = m.group(1)
			if chei.get("config.Nims.%s.configMode" % slot) != "nothing":
				tunere.add(slot)
	if tunere:
		sursa["loc_antena"] = loc
		sursa["tunere_slot"] = sorted(tunere)


def _sursa_radacina(mediu, dosar, rel, termen, proprii):
	"""Inspect only the settings directory under this image root."""
	etc = posixpath.join(dosar, "etc")
	e2 = posixpath.join(etc, "enigma2")
	if os.path.islink(etc) or os.path.islink(e2) or (proprii and _cheie_dosar(e2) in proprii):
		return None
	intrari = _intrari(e2, termen)
	cuprins = cuprins_dosar(intrari[0]) if intrari else None
	if cuprins:
		return _sursa(mediu, e2, "dosar", cuprins, _timp_dosar(e2, intrari[0]),
			posixpath.join(rel, "etc", "enigma2"), identifica_distributie(dosar))


def numai_in_cloud(stare_fisier):
	"""A file that OneDrive (or another cloud) shows in the folder without keeping it on this computer: opened, it would be downloaded, and the search would wait for it.
	Windows: FILE_ATTRIBUTE_OFFLINE, _RECALL_ON_OPEN, _RECALL_ON_DATA_ACCESS; asking for the attributes does not download anything. Elsewhere always False."""
	return bool(getattr(stare_fisier, "st_file_attributes", 0) & (0x1000 | 0x40000 | 0x400000))


def cauta_pe_mediu(mediu, termen, adancime=ADANCIME, max_dosare=MAX_DOSARE, max_arhiva=MAX_ARHIVA_MEDIU, necitite=None,
		proprii=None, stare=None):
	"""Sources on a medium, scanned in breadth up to `adancime` folders under its root, up to `termen`;
	unread (list, optional): skipped archives, with reason (cuprins_arhiva). Under an image root, system folders
	are not traversed (DOSARE_SISTEM, etc). In a folder, the newest archives are read first; those older than
	MAX_ARHIVA (up to max_arhiva) after the rest of the medium, with remaining time; an image rootfs is not read.
	own: (device, inode) of folders not read (currently booted location, _own_keys). status (dict, optional)
	receives "folders" (how many read) and "archives" (how many searched)."""
	radacina = mediu["punct"]
	adancime = mediu.get("adancime", adancime)
	gasite = []
	coada = [(radacina, 0)]
	citite = 0
	cercetate = [0]
	mari = []

	def cerceteaza(cale, rel, n, mare=False):
		lung = len(necitite) if necitite is not None else 0
		cercetate[0] += 1
		gasit = cuprins_arhiva(cale, termen=termen, necitite=necitite)
		if necitite is not None and len(necitite) > lung:
			# name with its folder, as in the source list
			necitite[-1] = (posixpath.join(rel, n), necitite[-1][1])
		elif mare and not gasit and necitite is not None and time.time() > termen:
			necitite.append((posixpath.join(rel, n), "prea_mare"))
		if gasit:
			gasite.append(_sursa(mediu, cale, "arhiva", gasit[1], _timp(cale), posixpath.join(rel, n),
				dosar_arhiva=gasit[0]))

	while coada and citite < max_dosare and time.time() < termen:
		dosar, nivel = coada.pop(0)
		if proprii and _cheie_dosar(dosar) in proprii:
			continue
		citite += 1
		intrari = _intrari(dosar, termen)
		if intrari is None:
			continue
		fisiere, dosare, arhive = intrari
		rel = os.path.relpath(dosar, radacina).replace(os.sep, "/")
		rel = "" if rel == "." else rel
		# a folder with backup files (or another image's etc/enigma2 under it): source; it does not search further under it, except
		# for the media root, where other backups may reside
		cuprins = cuprins_dosar(fisiere)
		if cuprins:
			gasite.append(_sursa(mediu, dosar, "dosar", cuprins, _timp_dosar(dosar, fisiere), rel))
			if nivel > 0:
				continue
		if "etc" in dosare:
			sursa = _sursa_radacina(mediu, dosar, rel, termen, proprii)
			if sursa:
				gasite.append(sursa)
				if nivel > 0:
					continue
		if nivel < adancime:
			sistem = DOSARE_SISTEM + ("etc",) if _radacina_imagine(dosare) else ()
			coada.extend((posixpath.join(dosar, n), nivel + 1) for n in dosare if n not in sistem)
		for n in sorted(arhive, key=lambda n: (-_timp(os.path.join(dosar, n)), n)):
			if time.time() >= termen:
				break
			if este_tar(n) and TIPAR_ROOTFS.match(n):
				continue
			cale = posixpath.join(dosar, n)
			try:
				stare_fisier = os.stat(cale)
			except OSError:
				continue
			marime = stare_fisier.st_size
			if numai_in_cloud(stare_fisier):
				if necitite is not None:
					necitite.append((posixpath.join(rel, n), "cloud"))
				continue
			limita = MAX_ZIP if este_zip(n) else max_arhiva
			if not 0 < marime <= limita:
				if necitite is not None and marime > limita:
					necitite.append((posixpath.join(rel, n), "prea_mare"))
				continue
			if not este_zip(n) and marime > MAX_ARHIVA:
				mari.append((cale, rel, n))
				continue
			cerceteaza(cale, rel, n)
	# large archives (complete backups of other images), after the rest of the media, newest first
	for cale, rel, n in sorted(mari, key=lambda x: -_timp(x[0])):
		if time.time() >= termen:
			if necitite is not None:
				necitite.append((posixpath.join(rel, n), "prea_mare"))
			continue
		cerceteaza(cale, rel, n, mare=True)
	if stare is not None:
		stare.update(dosare=citite, arhive=cercetate[0])
	# etc/enigma2 found from an image root and then again as a folder: the first one remains (it has the image name)
	unice = []
	vazute = set()
	for s in gasite:
		if s["id"] not in vazute:
			vazute.add(s["id"])
			_antena_din_loc(s, mediu)
			unice.append(s)
	unice.sort(key=lambda s: -s["timp"])
	return unice


def copii_receptor(dosar_etc=CALE_ETC):
	"""Receiver backups (hds-backup-setari-*), newest first."""
	mediu = {"fel": "receptor", "punct": dosar_etc, "eticheta": ""}
	rez = []
	for dosar in glob.glob(os.path.join(dosar_etc, PREFIX_COPIE_RECEPTOR + "*")):
		if not os.path.isdir(dosar) or os.path.islink(dosar):
			continue
		try:
			nume = [n for n in os.listdir(dosar) if os.path.isfile(os.path.join(dosar, n))]
		except OSError:
			continue
		cuprins = cuprins_dosar(nume)
		if cuprins:
			rez.append(_sursa(mediu, dosar, "dosar", cuprins, _timp_dosar(dosar, nume), os.path.basename(dosar)))
	rez.sort(key=lambda s: -s["timp"])
	return rez


def copii_calculator(termen, dosar=DOSAR_CALCULATOR, necitite=None):
	"""Archive sent from the computer (salveaza_din_calculator), as the computer media source; [] when it is not."""
	if not os.path.isdir(dosar) or os.path.islink(dosar):
		return []
	return cauta_pe_mediu({"fel": "calculator", "punct": dosar, "eticheta": ""}, termen, adancime=0, necitite=necitite)


def sterge_din_calculator(dosar=DOSAR_CALCULATOR):
	"""Deletes archives sent from the computer (only files in their folder). Returns how many were deleted."""
	n = 0
	try:
		nume = os.listdir(dosar)
	except OSError:
		return 0
	for x in nume:
		cale = os.path.join(dosar, x)
		if os.path.isfile(cale) and not os.path.islink(cale):
			try:
				os.remove(cale)
				n += 1
			except OSError:
				pass
	return n


def nume_din_calculator(nume):
	"""Name of the sent file, without folders and without characters that have no business in a name; "" when it is not an archive."""
	nume = posixpath.basename((u"%s" % (nume or "")).replace("\\", "/")).strip()
	nume = "".join(c for c in nume if c.isprintable() and c not in '<>:"|?*')
	if not nume or nume.startswith(".") or len(nume) > 200 or not este_arhiva(nume):
		return ""
	return nume


def salveaza_din_calculator(nume, date, dosar=DOSAR_CALCULATOR, max_arhiva=MAX_ARHIVA):
	"""Writes the archive sent from the web page to DOSAR_CALCULATOR (replacing the previous one) and verifies on the spot that it has
	a channel list or settings (cuprins_arhiva). Returns the path; ValueError with text for the user when it is not good."""
	n = nume_din_calculator(nume)
	if not n:
		raise ValueError(_("Alege o arhivă de copie: .tar.gz, .tgz, .tar, .tar.bz2, .tar.xz sau .zip."))
	if not date:
		raise ValueError(_("Fișierul trimis e gol."))
	if len(date) > max_arhiva:
		raise ValueError(_("Arhiva e prea mare: cel mult %d MB.") % (max_arhiva // (1024 * 1024)))
	if os.path.islink(dosar):
		raise ValueError(_("Arhiva nu se poate scrie pe receptor."))
	os.makedirs(dosar, exist_ok=True)
	try:
		os.chmod(dosar, 0o700)
	except OSError:
		pass
	sterge_din_calculator(dosar)
	cale = os.path.join(dosar, n)
	parte = cale + ".part"
	try:
		with open(parte, "wb") as f:
			f.write(date)
		os.replace(parte, cale)
	except (IOError, OSError):
		try:
			os.remove(parte)
		except OSError:
			pass
		raise ValueError(_("Arhiva nu se poate scrie pe receptor."))
	necitite = []
	gasit = cuprins_arhiva(cale, termen=time.time() + TERMEN_S, necitite=necitite)
	if not gasit:
		try:
			os.remove(cale)
		except OSError:
			pass
		motiv = text_necitite([("", n, necitite[-1][1])]) if necitite else []
		raise ValueError(motiv[0] if motiv else _("În arhivă nu am găsit o listă de canale sau setări."))
	return cale


# ---------------------------------------------------------------- locations of other images in receiver memory

_LOCURI_MONTATE = {}    # mount folder -> how many searches and imports use it now
_ZAVOR_LOCURI = threading.Lock()


def _montari_info(cale_mountinfo=CALE_MOUNTINFO):
	"""[(root field, point, mount options, type, device)] from mountinfo, in order; [] when missing."""
	rez = []
	try:
		with open(cale_mountinfo, "r", encoding="utf-8", errors="surrogateescape") as f:
			for rand in f:
				a, semn, b = rand.partition(" - ")
				a, b = a.split(), b.split()
				if semn and len(a) >= 6 and len(b) >= 2:
					rez.append((a[3].replace("\\040", " "), a[4].replace("\\040", " "), a[5], b[0], b[1]))
	except (OSError, IOError):
		pass
	return rez


def _locuri_din_startup():
	"""[(root=, rootsubdir=)] from boot files of locations (STARTUP_N, STARTUP_LINUX_N_BOXMODE_M), read with
	Components/HdsPornireMultipla.py from the already mounted boot partition (nothing mounted, nothing written): at HD51 location 1 is
	on a different partition (p3) than locations 2-4 (p8). [] when they cannot be read."""
	try:
		from Components import HdsPornireMultipla as P
		# STARTUP can be read even when the boot partition is mounted read-only.
		boot = P.dosarBoot() or P._dosarBootMontat()
		if not boot:
			return []
		rez = []
		for _n, _fisier, date in P.startupuri(boot):
			st = P.citesteStartup(date)
			if st and not st.get("repetate"):
				rez.append((st["p"].get("root", ""), st["p"].get("rootsubdir", "")))
		return rez
	except Exception as eroare:
		_jurnal("locurile din memorie, fisierele de pornire: %s" % eroare.__class__.__name__)
		return []


def locuri_memorie(cale_mountinfo=CALE_MOUNTINFO, din_startup=None):
	"""Onboard memory partitions (/dev/mmcblk0pN) with other image locations:
	[{"device", "fs", "base", "mount", "subfolders", "now"}]. From the / row in mountinfo (root field /linuxrootfsN
	= rootsubdir: root partition) and from boot files (_locuri_din_startup). "base": where the whole partition is seen: an
	entire mount already done by the system (flash root at /boot at kexec), otherwise DOSAR_MEMORIE, to be mounted ("mount").
	"now": subfolder of the booted location (only on the root partition). Root mounted entirely as / (without rootsubdir)
	is not included. Other entire partitions are included only if STARTUP explicitly names them as root;
	a declaration mixed with subfolders keeps only the search of subfolders."""
	info = _montari_info(cale_mountinfo)
	radacini = [x for x in info if x[1] == "/"]
	if not radacini:
		return []
	camp_root, _p, _o, _fs, dev_rad = radacini[-1]
	sub_acum = camp_root.strip("/")
	perechi = [(dev_rad, None)] if sub_acum else []
	intregi_startup = set()
	cu_subdosar = set()
	for dev, sub in (din_startup or _locuri_din_startup)():
		if TIPAR_LOC_MEMORIE.match(sub or ""):
			perechi.append((dev, sub))
			cu_subdosar.add(dev)
		elif sub == "" and TIPAR_PARTITIE_MEMORIE.match(dev or "") and dev != dev_rad:
			intregi_startup.add(dev)
	for dev in sorted(intregi_startup):
		if dev in cu_subdosar:
			_jurnal("memory slot mixed whole-root/subdirectory declaration: %s; whole-root ignored" % dev)
		else:
			perechi.append((dev, ""))
	rez = []
	pe_dispozitiv = {}
	for dev, sub in perechi:
		if not TIPAR_PARTITIE_MEMORIE.match(dev or "") or (dev == dev_rad and not sub_acum):
			continue
		if dev not in pe_dispozitiv:
			montari = [x for x in info if x[4] == dev]
			intregi = [x[1] for x in montari if x[0] == "/" and x[1] != "/" and not TIPAR_MONTARE_LUCRU.match(x[1])]
			loc = {"dispozitiv": dev, "fs": montari[0][3] if montari else "ext4",
				"baza": intregi[0] if intregi else DOSAR_MEMORIE % posixpath.basename(dev), "monteaza": not intregi,
				"subdosare": [], "acum": sub_acum if dev == dev_rad else ""}
			pe_dispozitiv[dev] = loc
			rez.append(loc)
		if sub == "":
			pe_dispozitiv[dev]["intreg"] = True
		if sub and sub not in pe_dispozitiv[dev]["subdosare"]:
			pe_dispozitiv[dev]["subdosare"].append(sub)
	return rez


def _ruleaza(comanda):
	try:
		return subprocess.call(comanda, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
	except OSError:
		return -1


def _numai_citire(real, dispozitiv, info):
	"""The mount above in `real` is of the device and read-only (mount options, not superblock)."""
	ale_lui = [x for x in info if x[1] == real]
	return bool(ale_lui) and ale_lui[-1][4] == dispozitiv and "ro" in ale_lui[-1][2].split(",")


def _demonteaza(real, ruleaza, cale_mountinfo):
	for _i in range(4):    # and mounts placed one over another
		if not [x for x in _montari_info(cale_mountinfo) if x[1] == real]:
			return
		if ruleaza(["umount", real]) != 0:
			ruleaza(["umount", "-l", real])


def demonteaza_locul(dosar, ruleaza=None, cale_mountinfo=CALE_MOUNTINFO):
	"""Unmounts a location folder from memory and deletes the empty folder (os.rmdir: never with what is inside)."""
	_demonteaza(os.path.realpath(dosar), ruleaza or _ruleaza, cale_mountinfo)
	try:
		os.rmdir(dosar)
	except OSError:
		pass


def monteaza_numai_citire(dispozitiv, fs, dosar, ruleaza=None, cale_mountinfo=CALE_MOUNTINFO):
	"""Partition of locations in memory mounted ONLY read-only in its folder (DOSAR_MEMORIE % <partition>). True only when
	mountinfo shows our mount with "ro"; otherwise nothing remains mounted. Nothing is written to the partition: one already
	mounted (rw, like /) receives a second simple mount (same superblock, without journal replay), made immediately ro only
	for it (remount,bind,ro, on the real path); an unmounted one is mounted ro,noload (without ext4 journal replay)."""
	ruleaza = ruleaza or _ruleaza
	if fs != "ext4" or not TIPAR_PARTITIE_MEMORIE.match(dispozitiv or "") or \
			dosar != DOSAR_MEMORIE % posixpath.basename(dispozitiv):
		return False
	try:
		os.makedirs(dosar, 0o700, exist_ok=True)
	except OSError:
		return False
	real = os.path.realpath(dosar)
	if real == os.path.realpath("/"):
		return False
	info = _montari_info(cale_mountinfo)
	if [x for x in info if x[1] == real]:
		# left over from an interface stopped during search: good only if it is of the partition and only read-only
		if _numai_citire(real, dispozitiv, info):
			return True
		_demonteaza(real, ruleaza, cale_mountinfo)
		info = _montari_info(cale_mountinfo)
		if [x for x in info if x[1] == real]:
			return False
	if [x for x in info if x[4] == dispozitiv]:
		if ruleaza(["mount", "-t", fs, dispozitiv, real]) == 0:
			ruleaza(["mount", "-o", "remount,bind,ro", real])
	else:
		ruleaza(["mount", "-t", fs, "-o", "ro,noload", dispozitiv, real])
	if _numai_citire(real, dispozitiv, _montari_info(cale_mountinfo)):
		return True
	_jurnal("montarea numai pentru citit a lui %s nu s-a dovedit; nu citesc nimic de acolo" % dispozitiv)
	demonteaza_locul(dosar, ruleaza, cale_mountinfo)
	return False


class _LocMontat(object):
	"""Partition of a location in memory mounted read-only for the duration of the block (search, import); mem None = nothing
	to mount (partition is already seen entirely). Search and import can run at the same time: a single mount, unmounted
	by the last one to exit. `with _LocMontat(mem) as montat:` (False = unmounted, nothing is read)."""

	def __init__(self, mem):
		self.mem = mem
		self.luat = False

	def __enter__(self):
		if not self.mem:
			return True
		d = self.mem.get("dosar") or ""
		with _ZAVOR_LOCURI:
			n = _LOCURI_MONTATE.get(d, 0)
			if n == 0 and not monteaza_numai_citire(self.mem.get("dispozitiv") or "", self.mem.get("fs") or "ext4", d):
				return False
			_LOCURI_MONTATE[d] = n + 1
		self.luat = True
		return True

	def __exit__(self, *exc):
		if self.luat:
			d = self.mem.get("dosar") or ""
			with _ZAVOR_LOCURI:
				n = _LOCURI_MONTATE.get(d, 1) - 1
				if n > 0:
					_LOCURI_MONTATE[d] = n
				else:
					_LOCURI_MONTATE.pop(d, None)
					demonteaza_locul(d)
		return False


def _numar_loc(sub):
	try:
		return int(sub[len("linuxrootfs"):])
	except ValueError:
		return 0


def surse_memorie(termen, cautate=(), necitite=None, cale_mountinfo=CALE_MOUNTINFO, din_startup=None):
	"""Sources from other image locations in receiver memory (locuri_memorie), "memory" media, without the currently booted
	location (its subfolder and the device/inode key of /). The partition is mounted read-only for the duration of the
	search and unmounted at the end; the source keeps "memory" (device, type, folder), so the import mounts it again.
	searched: devices already searched as media (partition mounted entirely at /media/hdd), skipped here. necitite (list,
	optional) receives (location, archive name, reason)."""
	rez = []
	proprii = None
	gazda = None
	# A multiboot guest may have no STARTUP entries. The host is already
	# mounted, sometimes on the guest's own device. Never remount it.
	if time.time() < termen and os.path.isdir(CALE_GAZDA) and not os.path.islink(CALE_GAZDA):
		if any(m[1] == CALE_GAZDA for m in _montari_info(cale_mountinfo)):
			proprii = _chei_proprii()
			if _cheie_dosar(CALE_GAZDA) not in proprii:
				gazda = _sursa_radacina({"punct": CALE_GAZDA, "fel": "memorie"}, CALE_GAZDA,
					os.path.basename(CALE_GAZDA), termen, proprii)
				if gazda:
					rez.append(gazda)
	for loc in locuri_memorie(cale_mountinfo, din_startup):
		dev = loc["dispozitiv"]
		if dev in cautate or time.time() >= termen:
			continue
		mem = {"dispozitiv": dev, "fs": loc["fs"], "dosar": loc["baza"]} if loc["monteaza"] else None
		with _LocMontat(mem) as montat:
			if not montat:
				_jurnal("locurile din memorie: %s nu s-a putut monta numai pentru citit; sărit" % dev)
				continue
			if proprii is None:
				proprii = _chei_proprii()
			baza = loc["baza"]
			if loc.get("intreg"):
				subdosare = [""]
			else:
				try:
					in_baza = [n for n in os.listdir(baza) if TIPAR_LOC_MEMORIE.match(n)]
				except OSError:
					in_baza = []
				subdosare = sorted(set(loc["subdosare"]) | set(in_baza), key=_numar_loc)
			for sub in subdosare:
				punct = os.path.join(baza, sub)
				if (sub == loc["acum"] and not loc.get("intreg")) or os.path.islink(punct) or not os.path.isdir(punct) or time.time() >= termen:
					continue
				eticheta_loc = sub or posixpath.basename(dev)
				sarite, cifre = [], {}
				gasite = cauta_pe_mediu({"punct": punct, "dispozitiv": dev, "fel": "memorie", "eticheta": eticheta_loc}, termen,
					necitite=sarite, proprii=proprii, stare=cifre)
				_jurnal("locul %s din memorie (%s, %s): %d dosare citite, %d arhive cercetate, %d surse" % (sub, dev,
					"montat numai pentru citit" if mem else baza, cifre.get("dosare", 0), cifre.get("arhive", 0),
					len(gasite)))
				if necitite is not None:
					necitite.extend((sub, posixpath.join(sub, nume), motiv) for nume, motiv in sarite)
				for s in gasite:
					if gazda and s["id"] == gazda["id"]:
						continue
					s["rel"] = posixpath.join(sub, s["rel"]) if s.get("rel") else sub
					s["punct"] = baza
					if mem:
						s["memorie"] = dict(mem)
					rez.append(s)
	return rez


def _receptoarele_din_retea(termen):
	"""On a computer: the receivers of the home network that give their channel list (Components/HdsCanaleRetea.py), asked while the sticks are searched. Returns a
	function(unread) that waits for them and gives the sources, or None (a receiver keeps its own ways)."""
	if not _peCalculator() or (os.environ.get("HDS_COPIE_MEDII") and not os.environ.get("HDS_RECEPTOARE_PROBA")):
		return None
	from Components import HdsCanaleRetea
	rez, cu_parola = [], []

	def lucru():
		try:
			rez.extend(HdsCanaleRetea.surse(termen, cu_parola))
		except Exception as eroare:
			_jurnal("receivers in the network: %r" % (eroare,))
	fir = threading.Thread(target=lucru, name="hds-import-retea", daemon=True)
	fir.start()

	def gata(necitite):
		fir.join(max(0.0, termen - time.time()) + 5.0)
		necitite.extend((nume, ip, "parola") for nume, ip in cu_parola)
		return list(rez)
	return gata


def cauta_surse(cale_mounts=CALE_MOUNTS, sys_block=CALE_SYS_BLOCK, dosar_etc=CALE_ETC, termen_s=TERMEN_S,
		citeste=None, realpath=None, necitite=None, dosar_calculator=DOSAR_CALCULATOR, cale_mountinfo=None, memorie=None):
	"""All sources, in the order shown: sticks (newest backups first), disks, internal memory, other image locations
	in memory (surse_memorie), receiver backups. Runs on a separate thread. necitite (list, optional) receives
	(media, archive name, reason) for backup archives that cannot be read (text_necitite); the same list remains
	in _NECITITE, from where porneste_cautarea takes it (the call signature from Lucrare remains the old one).
	memory: locations in memory are searched (None: only on the receiver, with real /proc/mounts)."""
	termen = time.time() + termen_s
	surse = []
	vazute = set()
	colector = []
	# first the archive sent just now from the computer (/import web page)
	for s in copii_calculator(termen, dosar_calculator):
		if s["id"] not in vazute:
			vazute.add(s["id"])
			surse.append(s)
	# a log row for each skipped mount and for each searched media: the receiver report says by itself why a
	# backup does not appear
	din_retea = _receptoarele_din_retea(termen) if cale_mounts == CALE_MOUNTS else None
	sarite_medii = []
	lista_medii = medii(cale_mounts, sys_block, citeste, realpath, discul_pornirii=True, cale_mountinfo=cale_mountinfo,
		jurnal=sarite_medii)
	for rand in sarite_medii:
		_jurnal("montare sărită: %s" % rand)
	# Locations of other images in receiver memory (multiboot), excluding USB sticks and already searched media: first
	# (takes a moment, with their timeout), so large sticks and disks don't delay the process; they appear later in the list.
	if memorie is None:
		memorie = cale_mounts == CALE_MOUNTS and not os.environ.get("HDS_COPIE_MEDII")
	din_memorie, sarite_memorie = [], []
	if memorie:
		try:
			cautate = set(m.get("dispozitiv") for m in lista_medii if m.get("dispozitiv"))
			din_memorie = surse_memorie(min(termen, time.time() + TERMEN_MEMORIE_S), cautate, sarite_memorie,
				cale_mountinfo or CALE_MOUNTINFO)
		except Exception as eroare:
			_jurnal("locurile din memorie: %s" % eroare)
	proprii = _chei_proprii() if any(m.get("radacina") for m in lista_medii) else None
	for mediu in lista_medii:
		sarite = []
		cifre = {}
		gasite = cauta_pe_mediu(mediu, termen, necitite=sarite, proprii=proprii if mediu.get("radacina") else None,
			stare=cifre)
		_jurnal("mediul %s (%s, %s%s): %d dosare citite, %d arhive cercetate, %d surse, %d arhive sărite%s" % (
			mediu.get("punct"), mediu.get("dispozitiv") or "-", mediu.get("fel"),
			", partiția rădăcinii" if mediu.get("radacina") else "", cifre.get("dosare", 0), cifre.get("arhive", 0),
			len(gasite), len(sarite), ", timpul căutării s-a terminat" if time.time() >= termen else ""))
		colector.extend((mediu.get("eticheta") or "", nume, motiv) for nume, motiv in sarite)
		for s in gasite:
			if s["id"] not in vazute:
				vazute.add(s["id"])
				surse.append(s)
	if din_retea is not None:
		for s in din_retea(colector):
			if s["id"] not in vazute:
				vazute.add(s["id"])
				surse.insert(sum(1 for x in surse if x["mediu"] in ("calculator", "retea")), s)
	colector.extend(sarite_memorie)
	for s in din_memorie:
		if s["id"] not in vazute:
			vazute.add(s["id"])
			surse.append(s)
	for s in copii_receptor(dosar_etc):
		if s["id"] not in vazute:
			vazute.add(s["id"])
			surse.append(s)
	_NECITITE[:] = colector
	if necitite is not None:
		necitite.extend(colector)
	return surse


_NECITITE = []    # Archives skipped during the last search (cauta_surse), for porneste_cautarea.


# ---------------------------------------------------------------- source texts

def data_text(timp):
	if not timp:
		return ""
	return time.strftime("%d.%m.%Y %H:%M", time.localtime(timp))


def text_sursa(s):
	"""Short source name (selection list, "Source" row)."""
	nume = s.get("rel") or posixpath.basename(s.get("cale", ""))
	if s.get("mediu") == "receptor":
		return _("Copia din %s") % data_text(s.get("timp"))
	if s.get("imagine"):
		return "%s (%s)" % (s["imagine"], nume)
	return nume


def cuprins_text(s):
	parti = []
	if s.get("canale"):
		parti.append(_("canale"))
	if s.get("buchete"):
		parti.append(_("buchete: %d") % s["buchete"])
	if s.get("setari"):
		parti.append(_("setări"))
	if s.get("temporizatoare"):
		parti.append(_("înregistrări programate"))
	if s.get("retea"):
		parti.append(_("rețea"))
	if s.get("picon"):
		parti.append(_("piconuri"))
	if s.get("acces"):
		parti.append(_("module de acces"))
	if s.get("pachete"):
		parti.append(_("lista pluginurilor"))
	return ", ".join(parti)


def descriere_sursa(s):
	"""Text below the list for the selected source: location, copy type, date, contents."""
	if s.get("fel") == "retea":
		return "%s\n%s." % (s.get("mediu_nume", ""), cuprins_text(s))
	if s.get("fel") == "arhiva":
		fel = _("arhivă de copie")
	elif s.get("imagine"):
		fel = _("dosarul etc/enigma2 al imaginii %s") % s["imagine"]
	else:
		fel = _("dosar de copie")
	# On media, the path under its root is used (stick is already named at the start); receiver copy: folder name.
	loc = s.get("rel") or posixpath.basename(s.get("cale", "").rstrip("/")) or s.get("cale", "")
	return _("%s, %s: %s\nDin %s. Are: %s.") % (s.get("mediu_nume", ""), fel, loc, data_text(s.get("timp")),
		cuprins_text(s))


def eticheta_alegere(cheie):
	"""Selection name, identical on TV and /import web page."""
	return {
		"canale": _("Canale și buchete"),
		"tunere": _("Setările antenei"),
		"temporizatoare": _("Înregistrări programate"),
		"retea": _("Rețea și Wi-Fi"),
		"picon": _("Piconuri"),
		"generale": _("Setări generale"),
		"acces": _("Module de acces"),
		"pachete": _("Pluginuri"),
	}[cheie]


def ajutor_alegere(cheie):
	"""Help row for a selection on TV; same text appears below its box on the /import web page."""
	return {
		"tunere": _("Tunerele, LNB-urile, DiSEqC și motorul antenei, din copie."),
		"temporizatoare": _("Înregistrările programate în copie."),
		"retea": _("Cablul și Wi-Fi-ul din copie. Fără legătură cu ele, rămâne rețeaua de acum."),
		"picon": _("The picons from the picon folder of the backup.") if _peCalculator() else _("Piconurile din dosarul picon al copiei, în memoria receptorului."),
		"generale": _("Fusul orar, ecranul și alte setări din copie. Limba nu se schimbă."),
		"acces": _("Fișierele modulelor de acces, copiate așa cum sunt, și modulele, instalate din nou din sursele de "
			"pachete."),
		"pachete": _("Pluginurile din copie, oferite după import ca să le instalezi."),
	}.get(cheie, "")


def text_fara_surse():
	if _peCalculator():
		text = _("No backup of the channels was found. Connect to this computer a USB stick that has one: the etc/enigma2 folder of another image, a folder with lamedb and "
			"bouquets.tv, or a backup archive (.tar.gz or .zip). A receiver in your home network is found too, while it is on. Then choose “%s”.") % _("Caută din nou")
		if _inWindows():
			text += " " + _("Backups in Downloads, Desktop and Documents are found as well.")
		return text
	return _("Nu am găsit nicio copie a canalelor. Pune în receptor un stick USB care are o copie: dosarul "
		"etc/enigma2 al altei imagini, un dosar cu lamedb și bouquets.tv sau o arhivă de copie (.tar.gz sau .zip), apoi "
		"alege „Caută din nou”.")


def text_se_cauta():
	if _peCalculator():
		return _("Searching for backups on sticks and disks, and for receivers in your home network…")
	return _("Se caută copiile pe stick-uri, discuri și în memoria receptorului…")


def text_confirmare():
	"""The question before an import; %s = the short name of the source."""
	if _peCalculator():
		return _("The chosen channels and settings are replaced with those from “%s”. The current ones stay in a backup on this computer. Continue?")
	return _("Canalele și setările alese se înlocuiesc cu cele din „%s”. Cele de acum rămân într-o copie de "
		"siguranță pe receptor. Continui?")


def text_necitite(necitite):
	"""Rows below the source list for skipped copy archives: [(media, name, reason)] -> [text]."""
	motive = {
		"nu_e_tar": _("nu e o arhivă tar sau tar.gz (poate e alt fel de arhivă, cu nume schimbat)"),
		"rupta": _("e ruptă: copiată sau descărcată pe jumătate"),
		"mediu": _("nu se poate citi de pe stick sau disc"),
		# Search limits changed (MAX_ARHIVA_MEDIU, MAX_MEMBRI): text without digits, already translated.
		"prea_mare": _("arhiva e prea mare"),
	}
	randuri = []
	in_cloud = [nume for _mediu, nume, motiv in necitite or [] if motiv == "cloud"]
	if in_cloud:      # one row for all: a person can have dozens, and none of them may be a backup
		randuri.append(_("Only in OneDrive, not on this computer, so not searched: %s. Download them in Windows, then search again.") % (", ".join(in_cloud[:3]) + (", …" if len(in_cloud) > 3 else "")))
	for _mediu, nume, motiv in necitite or []:
		if motiv == "cloud":
			continue
		if motiv == "parola":      # (name of the receiver, its address, "parola"): Components/HdsCanaleRetea.py
			from Components import HdsCanaleRetea
			randuri.append(HdsCanaleRetea.text_parola(_mediu, nume))
			continue
		randuri.append(_("Arhiva %s nu apare în listă: %s.") % (nume, motive.get(motiv, motive["rupta"])))
	return randuri


def alegeri_surse(surse):
	"""Selection list rows: [(text, id)], with each media title (None key) above its sources."""
	randuri = []
	ultim = None
	for s in surse:
		if s["mediu_nume"] != ultim:
			ultim = s["mediu_nume"]
			randuri.append((ultim + ":", None))
		randuri.append(("   " + text_sursa(s), s["id"]))
	return randuri


# ---------------------------------------------------------------- preparation and import

class _InLucru(object):
	"""Counts currently running preparations and imports (ocupa() does not lock while one is running)."""

	def __enter__(self):
		with _ZAVOR:
			_STARE["in_lucru"] = _STARE.get("in_lucru", 0) + 1
		return self

	def __exit__(self, *exc):
		with _ZAVOR:
			_STARE["in_lucru"] = max(0, _STARE.get("in_lucru", 0) - 1)
		return False


def pregateste(sursa, dest=DOSAR_TMP, max_membri=MAX_MEMBRI, max_octeti=MAX_OCTETI,
		max_decomprimat=MAX_DECOMPRIMAT, cu_acces=False):
	"""(import folder, None) or (None, reason). A folder is used in place; from an archive, only regular
	files from the whitelist found in the search folder are written, first to this preparation folder
	(`dest`.<n>), which becomes `dest` only if no newer preparation has started. `cu_acces` (access
	selection): also access module files under the copy root, as is, in <folder>/extra/<path>. Runs on a separate
	thread."""
	with _InLucru():
		return _pregateste(sursa, dest, max_membri, max_octeti, max_decomprimat, cu_acces)


def _pregateste(sursa, dest, max_membri, max_octeti, max_decomprimat, cu_acces=False):
	if sursa.get("fel") == "dosar":
		if not os.path.isdir(sursa.get("cale", "")):
			return None, _("dosarul nu mai există: %s") % sursa.get("cale", "")
		return sursa["cale"], None
	din_retea = sursa.get("fel") == "retea"
	tarfile = _arhive()
	cale = sursa.get("cale", "")
	try:
		if not din_retea and os.path.getsize(cale) > (MAX_ZIP if este_zip(os.path.basename(cale)) else MAX_ARHIVA_MEDIU):
			return None, _("arhiva e prea mare")
	except OSError:
		return None, _("arhiva nu mai există: %s") % cale
	with _ZAVOR_TMP:
		_GENERATIE[0] += 1
		a_mea = _GENERATIE[0]
	lucru = "%s.%d" % (dest, a_mea)
	shutil.rmtree(lucru, ignore_errors=True)
	try:
		os.makedirs(lucru)
		os.chmod(lucru, 0o700)    # can receive the copy's wpa_supplicant.conf
	except OSError as eroare:
		return None, str(eroare)
	extra = sursa.get("extra") or ()
	interioara = sursa.get("arhiva_interioara") or ""
	if din_retea:
		from Components import HdsCanaleRetea
		rez = HdsCanaleRetea.descarca(sursa, lucru)
	elif interioara:
		# scheduled image copy: first the internal archive, into a preparation file, then the files within it
		cale_interioara = os.path.join(lucru, ".interioara.tar")
		rez = _scoate_membrul(tarfile, cale, interioara, cale_interioara, max_membri, max_decomprimat)
		if rez is None:
			rez = _scoate_din_arhiva(tarfile, cale_interioara, sursa.get("dosar_arhiva", ""), lucru, max_membri,
				max_octeti, max_decomprimat, extra, cu_acces and sursa.get("acces"))
		try:
			os.remove(cale_interioara)
		except OSError:
			pass
	else:
		rez = _scoate_din_arhiva(tarfile, cale, sursa.get("dosar_arhiva", ""), lucru, max_membri, max_octeti,
			max_decomprimat, extra, cu_acces and sursa.get("acces"))
	if rez is not None:
		shutil.rmtree(lucru, ignore_errors=True)
		return None, rez
	with _ZAVOR_TMP:
		cea_mai_noua = _GENERATIE[0] == a_mea
		if cea_mai_noua:
			shutil.rmtree(dest, ignore_errors=True)
			try:
				os.rename(lucru, dest)
			except OSError as eroare:
				shutil.rmtree(lucru, ignore_errors=True)
				return None, str(eroare)
	if not cea_mai_noua:
		shutil.rmtree(lucru, ignore_errors=True)
		return None, _("între timp s-a pregătit altă copie")
	return dest, None


def _scoate_membrul(tarfile, cale, membru, tinta, max_membri, max_decomprimat):
	"""Writes to `tinta` the regular member `membru` of archive `cale` (at most MAX_ARHIVA bytes); None if successful, otherwise
	the reason."""
	try:
		with tarfile.open(cale, "r:*") as t:
			for i, m in enumerate(t):
				if i >= max_membri:
					return _("arhiva are prea multe fișiere")
				if _prea_mult_decomprimat(m, max_decomprimat):
					return _("arhiva e prea mare după decomprimare")
				if not m.isreg() or _normalizat(m.name) != membru:
					continue
				if m.size > MAX_ARHIVA:
					return _("arhiva e prea mare")
				f = t.extractfile(m)
				if f is None:
					break
				with open(tinta, "wb") as g:
					ramas = m.size
					while ramas > 0:
						bucata = f.read(min(65536, ramas))
						if not bucata:
							break
						g.write(bucata)
						ramas -= len(bucata)
				return None
	except Exception as eroare:  # tarfile.TarError, EOFError, OSError, zlib.error, lzma.LZMAError
		return _("arhiva nu se poate citi (%s)") % eroare.__class__.__name__
	return _("arhiva nu are fișiere de canale sau de setări")


def _scoate_din_arhiva(tarfile, cale, dosar_arhiva, lucru, max_membri, max_octeti, max_decomprimat, extra=(),
		cu_acces=False):
	"""Writes to `lucru` the files from the whitelist found in `dosar_arhiva`, and in `lucru`/extra the `extra` files
	(paths under copy root: network, package lists) and, with `cu_acces`, the access module files under the copy root
	(HdsImportExtra.este_loc_acces), as is, with their limits (MAX_FISIERE_ACCES, MAX_FISIER_ACCES, MAX_TOTAL_ACCES;
	anything exceeding these is ignored, without error); None if successful, otherwise the reason. At member or decompressed
	byte limit, with lamedb or settings already written (as in search, _membri_arhiva): what was written remains
	and preparation continues."""
	scrise = 0
	esentiale = 0
	total = 0
	X = _extra()
	rad_copie = X.radacina_copiei(dosar_arhiva)
	cu_acces = bool(cu_acces) and rad_copie is not None
	acces_scrise = 0
	acces_total = 0
	iptv_total = 0
	rad = rad_copie or ""
	# network files and package lists found during search: in <lucru>/extra/<path under copy root>
	dorite = dict(((rad + "/" + rel) if rad else rel, rel) for rel in (extra or ()) if _extra().fel_extra(rel))
	try:
		with tarfile.open(cale, "r:*") as t:
			for i, m in enumerate(t):
				if i >= max_membri or _prea_mult_decomprimat(m, max_decomprimat):
					if esentiale:
						_jurnal("arhivă scoasă până la limită %s: %d fișiere" % (os.path.basename(cale), scrise))
						break
					if i >= max_membri:
						return _("arhiva are prea multe fișiere")
					return _("arhiva e prea mare după decomprimare")
				norm = _normalizat(m.name)
				if norm is None or not m.isreg():
					continue
				# Identity remains tied to the same root as settings, including in nested archives.
				rel_meta = norm[len(rad) + 1:] if rad and norm.startswith(rad + "/") else norm if not rad else ""
				# Keep only the literal defaults and digest, never extract executable source.
				if rel_meta == SURSA_NIM and rad_copie is not None and 0 < m.size <= MAX_SURSA_NIM:
					with t.extractfile(m) as f:
						profil = _profil_nim(f.read(MAX_SURSA_NIM + 1))
					tinta = os.path.join(lucru, ".identitate-antena")
					os.makedirs(tinta, mode=0o700, exist_ok=True)
					with open(os.path.join(tinta, "nim.json"), "w", encoding="utf-8") as g:
						json.dump(profil, g)
					continue
				if rel_meta in METADATE_ANTENA and 0 < m.size <= MAX_METADATE_ANTENA:
					f = t.extractfile(m)
					if f is not None:
						tinta = os.path.join(lucru, ".identitate-antena", *rel_meta.split("/"))
						os.makedirs(os.path.dirname(tinta), mode=0o700, exist_ok=True)
						with open(tinta, "wb") as g:
							g.write(f.read(MAX_METADATE_ANTENA))
					continue
				dosar, nume = posixpath.split(norm)
				rel_acces = None
				if cu_acces and (not rad or norm.startswith(rad + "/")):
					rel_acces = norm[len(rad) + 1:] if rad else norm
					if not X.este_loc_acces(rel_acces):
						rel_acces = None
				if rel_acces is not None:
					# access module file: written as is (bytes from archive, without being read as text)
					if (acces_scrise >= X.MAX_FISIERE_ACCES or m.size > X.MAX_FISIER_ACCES
							or acces_total + m.size > X.MAX_TOTAL_ACCES):
						continue
					f = t.extractfile(m)
					if f is None:
						continue
					tinta = os.path.join(lucru, "extra", *rel_acces.split("/"))
					os.makedirs(os.path.dirname(tinta), mode=0o700, exist_ok=True)
					with open(tinta, "wb") as g:
						shutil.copyfileobj(f, g, 65536)
					os.chmod(tinta, 0o755 if m.mode & 0o111 else 0o600)
					acces_scrise += 1
					acces_total += m.size
					continue
				if norm in dorite and not _are_cam(norm) and 0 < m.size <= MAX_EXTRA:
					total += m.size
					if total > max_octeti:
						return _("fișierele din arhivă sunt prea mari")
					f = t.extractfile(m)
					if f is not None:
						tinta = os.path.join(lucru, "extra", *dorite[norm].split("/"))
						os.makedirs(os.path.dirname(tinta), mode=0o700, exist_ok=True)
						with open(tinta, "wb") as g:
							g.write(f.read(m.size))
					continue
				dosar_iptv = posixpath.join(dosar_arhiva, DOSAR_IPTV) if dosar_arhiva else DOSAR_IPTV
				if ((dosar == dosar_arhiva and TIPAR_GRUPA_IPTV.match(nume))
						or (dosar == dosar_iptv and TIPAR_FISIER_IPTV.match(nume))):
					# HD Satelit copy IPTV (importa_iptv): with its own cap, without stopping the preparation
					if m.size > MAX_FISIER_IPTV or iptv_total + m.size > MAX_TOTAL_IPTV:
						continue
					f = t.extractfile(m)
					if f is None:
						continue
					tinta = os.path.join(lucru, nume) if dosar == dosar_arhiva else os.path.join(lucru, DOSAR_IPTV, nume)
					os.makedirs(os.path.dirname(tinta), mode=0o700, exist_ok=True)
					with open(tinta, "wb") as g:
						shutil.copyfileobj(f, g, 65536)
					os.chmod(tinta, 0o600)
					iptv_total += m.size
					continue
				if dosar != dosar_arhiva or not fisier_permis(nume):
					continue
				total += max(0, m.size)
				if total > max_octeti:
					return _("fișierele din arhivă sunt prea mari")
				f = t.extractfile(m)
				if f is None:
					continue
				tinta = os.path.join(lucru, nume_tinta(nume))
				with open(tinta + ".nou", "wb") as g:
					ramas = m.size
					while ramas > 0:
						bucata = f.read(min(65536, ramas))
						if not bucata:
							break
						g.write(bucata)
						ramas -= len(bucata)
				os.replace(tinta + ".nou", tinta)
				scrise += 1
				if nume == "lamedb" or nume in NUME_SETARI:
					esentiale += 1
	except Exception as eroare:  # tarfile.TarError, EOFError, OSError, zlib.error, lzma.LZMAError
		return _("arhiva nu se poate citi (%s)") % eroare.__class__.__name__
	if not scrise:
		return _("arhiva nu are fișiere de canale sau de setări")
	return None


def curata_tmp(dest=DOSAR_TMP):
	"""Deletes files extracted from an archive (in RAM) after import, and remaining preparation folders."""
	shutil.rmtree(dest, ignore_errors=True)
	for dosar in glob.glob(glob.escape(dest) + ".*"):
		if os.path.isdir(dosar) and not os.path.islink(dosar):
			shutil.rmtree(dosar, ignore_errors=True)


def lamedb_valid(cale, nume="lamedb"):
	antet = ANTET_LAMEDB.get(nume, ANTET_LAMEDB["lamedb"])
	try:
		with open(cale, "r", encoding="utf-8", errors="replace") as f:
			return f.readline().strip() == antet
	except (OSError, IOError):
		return False


def lamedb_intreg(cale, nume="lamedb"):
	"""Format 4: header and the two sections (transponders, services) closed with "end" (lib/dvb/db.cpp,
	saveServicelist); a half-written lamedb lacks these."""
	if not lamedb_valid(cale, nume):
		return False
	try:
		capete = 0
		with open(cale, "r", encoding="utf-8", errors="replace") as f:
			for rand in f:
				if rand.rstrip("\r\n") == "end":
					capete += 1
		return capete >= 2
	except (OSError, IOError):
		return False


# ---------------------------------------------------------------- backup before import

def lamedb5_in_4(cale):
	"""Converts v5 text contract to v4, without changing the source
	copy. Unknown forms are rejected entirely, no silent parameter loss."""
	with open(cale, "rb") as f:
		date = f.read(MAX_OCTETI + 1)
	if len(date) > MAX_OCTETI:
		raise ValueError("marime")
	text = date.decode("utf-8").replace("\r\n", "\n")
	if not text.startswith("eDVB services /5/\n"):
		raise ValueError("antet")
	transpondere, servicii, referinte = {}, [], set()
	final = re.search(r"(?m)^# done\. (\d+) channels and (\d+) services\s*$", text)
	if final is None or text[final.end():].strip():
		raise ValueError("final incomplet")
	cap = re.compile(r"[0-9a-fA-F]+:[0-9a-fA-F]+:[0-9a-fA-F]+\Z")
	ref = re.compile(r"[0-9a-fA-F]+:[0-9a-fA-F]+:[0-9a-fA-F]+:[0-9a-fA-F]+:\d+:\d+:[0-9a-fA-F]+\Z")
	for rand in text.splitlines()[1:]:
		if not rand or rand.startswith("#"):
			continue
		if rand.startswith("t:"):
			identitate, separator, parametri = rand[2:].partition(",")
			if not separator or not cap.fullmatch(identitate) or identitate in transpondere:
				raise ValueError("transponder")
			bucati = parametri.split(",")
			fel, sep, valori = bucati[0].partition(":")
			if not sep or fel not in ("s", "c", "t", "a") or not re.fullmatch(r"-?\d+(?::-?\d+)+", valori):
				raise ValueError("parametri")
			if len(bucati) > 1:
				if fel != "s" or len(valori.split(":")) != 11:
					raise ValueError("optiuni")
				optiuni = {}
				for bucata in bucati[1:]:
					k, sep, v = bucata.partition(":")
					if not sep or k in optiuni or k not in ("MIS/PLS", "T2MI") or not re.fullmatch(r"-?\d+(?::-?\d+)+", v):
						raise ValueError("optiune necunoscuta")
					if len(v.split(":")) != (3 if k == "MIS/PLS" else 2):
						raise ValueError("optiune incompleta")
					optiuni[k] = v
				valori += ":" + optiuni.get("MIS/PLS", "-1:0:1")
				if "T2MI" in optiuni:
					valori += ":" + optiuni["T2MI"]
			transpondere[identitate] = "\t%s %s" % (fel, valori)
		elif rand.startswith("s:"):
			m = re.fullmatch(r's:([^,]+),"(.*)",(.*)', rand)
			if not m or not ref.fullmatch(m.group(1)) or m.group(1) in referinte:
				raise ValueError("serviciu")
			identitate, nume, atribute = m.groups()
			referinte.add(identitate)
			servicii.append((identitate, nume, atribute or "p:"))
		else:
			raise ValueError("rand necunoscut")
	if (int(final.group(1)), int(final.group(2))) != (len(transpondere), len(servicii)):
		raise ValueError("numar incomplet")
	if any(":".join(s[0].split(":")[1:4]) not in transpondere for s in servicii):
		raise ValueError("transponder lipsa")
	randuri = ["eDVB services /4/", "transponders"]
	for identitate, parametri in transpondere.items():
		randuri.extend((identitate, parametri, "/"))
	randuri.extend(("end", "services"))
	for serviciu in servicii:
		randuri.extend(serviciu)
	randuri.append("end")
	return "\n".join(randuri) + "\n"


def servicii_lamedb(cale):
	"""References brought in, read on the import thread. The kernel does not replace an already present service."""
	rez = []
	with open(cale, "r", encoding="utf-8", errors="replace") as f:
		servicii, rand_serviciu = False, 0
		for rand in f:
			rand = rand.rstrip("\r\n")
			if not servicii:
				servicii = rand == "services"
				continue
			if rand == "end":
				break
			if rand_serviciu == 0:
				campuri = rand.split(":")
				if len(campuri) >= 6:
					try:
						sid, spatiu, tsid, onid = (int(v, 16) for v in campuri[:4])
						rez.append("1:0:%X:%X:%X:%X:%X:0:0:0:" % (int(campuri[4]), sid, tsid, onid, spatiu))
					except ValueError:
						pass
			rand_serviciu = (rand_serviciu + 1) % 3
	return rez


def text_setari_acum(dosar_etc=CALE_ETC):
	"""settings for backup: current config tree (config.pickle(), what enigma2 would write on exit), otherwise
	the file on disk; None if neither exists. On the enigma2 thread, before starting the import thread: config
	is not read from another thread. Components.config is used only if already loaded (always on receiver)."""
	modul = sys.modules.get("Components.config")
	if modul is not None:
		try:
			text = modul.config.pickle()
			if text:
				return text
		except Exception as eroare:
			_jurnal("config.pickle: %s" % eroare)
	try:
		with open(os.path.join(dosar_etc, "settings"), "r", encoding="utf-8", errors="surrogateescape") as f:
			return f.read()
	except (OSError, IOError):
		return None


def _fara_chei_scoase(text):
	randuri = [r for r in text.splitlines() if r.split("=", 1)[0].strip() not in CHEI_SCOASE_DIN_COPIE]
	return "\n".join(randuri) + ("\n" if randuri else "")


def _spatiu_liber(dosar):
	try:
		st = os.statvfs(dosar)
		return st.f_bavail * st.f_frsize
	except (AttributeError, OSError):
		return None  # without statvfs (PC) it cannot be determined; copy is attempted


def _fisiere_de_copiat(dosar_etc):
	# origin of positions (Components/HdsIstoricSemnal.py) works with the list: import return restores it
	nume = [n for n in FISIERE_CANALE + FISIERE_TEMPORIZATOARE + (NUME_ORIGINE,)]
	try:
		nume += sorted(n for n in os.listdir(dosar_etc) if TIPAR_BUCHET.match(n))
	except OSError:
		pass
	rez = []
	for n in nume:
		cale = os.path.join(dosar_etc, n)
		if os.path.isfile(cale) and not os.path.islink(cale):
			rez.append((cale, n))
	return rez


def copii_vechi_de_sters(dosar_etc=CALE_ETC, pastrate=PASTRATE_COPII):
	"""hds-backup-setari-* folders on the receiver except for the newest `pastrate` (name contains date, so name order
	is chronological order). BQI1912A: the copy holding the user's own list (SEMN_LISTA_PROPRIE, at most one) is kept
	outside the rotation, so trying many lists in a row never loses the list the user had before."""
	dosare = sorted(d for d in glob.glob(os.path.join(dosar_etc, PREFIX_COPIE_RECEPTOR + "*"))
		if os.path.isdir(d) and not os.path.islink(d) and not os.path.isfile(os.path.join(d, SEMN_LISTA_PROPRIE)))
	return dosare[:-pastrate] if pastrate > 0 and len(dosare) > pastrate else []


def _semn_radacini(dest):
	"""BQI1912A: signature of the user's root bouquets (with their order) in both indexes; image bouquets, extension
	locations, favourites and the last scan are left out (modules and the kernel rewrite them on their own)."""
	locuri = locuri_extensii(dest)
	parti = []
	for index in INDEXURI_BUCHETE:
		try:
			with open(os.path.join(dest, index), "r", encoding="utf-8", errors="surrogateescape") as f:
				text = f.read()
		except (OSError, IOError):
			continue
		for rand in text.splitlines():
			nume = _buchet_din_rand(rand)
			if nume and not nume.startswith(PREFIX_BUCHETE_IMAGINE) and nume not in locuri and nume not in BUCHETE_LISTEI:
				parti.append(index + "/" + nume)
	return hashlib.sha256("\n".join(parti).encode("utf-8", "surrogateescape")).hexdigest() if parti else ""


def _tine_minte_lista_proprie(dest, folder, semn_inainte):
	"""BQI1912A: after a list replaced the one on the receiver. When the replaced list was the user's own (not the
	untouched result of the previous import), the copy made before this import is marked as the one kept outside the
	rotation (the mark moves from any older copy). Then the signature of the list now in place is remembered."""
	if not folder:
		return
	try:
		with open(os.path.join(dest, FISIER_LISTA_IMPORTATA), "r", encoding="utf-8") as f:
			anterior = json.loads(f.read(4096)).get("semn")
	except (OSError, IOError, ValueError, AttributeError):
		anterior = None
	if folder and semn_inainte and semn_inainte != anterior and os.path.isdir(folder):
		try:
			for d in glob.glob(os.path.join(dest, PREFIX_COPIE_RECEPTOR + "*")):
				semn = os.path.join(d, SEMN_LISTA_PROPRIE)
				if os.path.normpath(d) != os.path.normpath(folder) and os.path.isfile(semn):
					os.remove(semn)
			with open(os.path.join(folder, SEMN_LISTA_PROPRIE), "w", encoding="utf-8") as f:
				f.write("list kept outside the rotation of import copies\n")
		except (OSError, IOError) as eroare:
			_jurnal("copia listei proprii: %s" % eroare)
	try:
		cale = os.path.join(dest, FISIER_LISTA_IMPORTATA)
		with open(cale + ".nou", "w", encoding="utf-8") as f:
			f.write(json.dumps({"semn": _semn_radacini(dest)}))
		os.replace(cale + ".nou", cale)
	except (OSError, IOError) as eroare:
		_jurnal("semnul listei importate: %s" % eroare)


def scoate_buchetele_vechi(dest, indexuri, in_copie, aduse=()):
	"""BQI1912A (forum 588, sosozah): after a list replaced the indexes (`indexuri`: the ones copied from the source),
	the user bouquet files the new indexes no longer reach are removed, as on other images: only the new list's bouquets
	remain. Before this, the bouquet guard (HdsReparaBuchete) linked them back next to the new list. Only files proven in
	the safety copy (`in_copie`: names copied there) are removed, and only of the kind (tv / radio) whose index was
	replaced; the copy stays a source in Import, so the old list comes back with OK. Kept: files brought by the source
	(`aduse`), image bouquets (userbouquet.hds*, extension locations), favourites and the last scan, and anything still
	reached from an index (kept streams, image roots, sub-bouquets). Returns the removed names."""
	tipuri = set(i.rsplit(".", 1)[1] for i in indexuri)
	if not tipuri:
		return []
	locuri = locuri_extensii(dest)
	atinse, coada = set(), list(INDEXURI_BUCHETE)
	while coada:
		nume = coada.pop()
		if nume in atinse:
			continue
		atinse.add(nume)
		try:
			with open(os.path.join(dest, nume), "r", encoding="utf-8", errors="surrogateescape") as f:
				text = f.read()
		except (OSError, IOError):
			continue
		for rand in text.splitlines():
			copil = _buchet_din_rand(rand)
			if copil and "/" not in copil:
				coada.append(copil)
				coada.append(_decodat_ca_nucleul(copil))
	in_copie, aduse = set(in_copie or ()), set(aduse or ())
	scoase = []
	try:
		nume_disc = sorted(os.listdir(dest))
	except OSError:
		return scoase
	for nume in nume_disc:
		if (not TIPAR_BUCHET.match(nume) or nume.rsplit(".", 1)[1] not in tipuri or nume in atinse or nume in aduse
				or nume not in in_copie or nume.startswith(PREFIX_BUCHETE_IMAGINE) or nume in locuri
				or nume in BUCHETE_LISTEI):
			continue
		cale = os.path.join(dest, nume)
		if os.path.islink(cale) or not os.path.isfile(cale):
			continue
		try:
			os.remove(cale)
			scoase.append(nume)
		except OSError as eroare:
			_jurnal("buchetul vechi %s: %s" % (nume, eroare))
	return scoase


def copie_de_siguranta(dosar_etc=CALE_ETC, text_setari=None, note=None, pastrate=PASTRATE_COPII):
	"""Copy of files that the import might replace, into a new folder dosar_etc/hds-backup-setari-<date>:
	channel list, bouquets, timers, and settings (`text_setari`, without CHEI_SCOASE_DIN_COPIE). Returns (folder,
	copied files, error). Error (import doesn't start) = lack of space or a file that couldn't be copied. An
	incomplete lamedb is copied as is and receives a note in `note`: not a reason for refusal, as the receiver with
	the broken list is exactly what needs the import. After a successful copy, only the last `pastrate` remain.
	Runs on the import thread (files only)."""
	de_copiat = _fisiere_de_copiat(dosar_etc)
	necesar = REZERVA_SPATIU + len(text_setari or "")
	for cale, _nume in de_copiat:
		try:
			necesar += os.path.getsize(cale)
		except OSError:
			pass
	liber = _spatiu_liber(dosar_etc)
	if liber is not None and liber < necesar:
		return None, [], _("spațiu insuficient pe %s") % dosar_etc
	baza = os.path.join(dosar_etc, PREFIX_COPIE_RECEPTOR + time.strftime("%Y%m%d_%H%M%S"))
	dosar = baza
	nr = 1
	while os.path.exists(dosar):
		nr += 1
		dosar = "%s-%d" % (baza, nr)
	try:
		os.makedirs(dosar)
	except OSError as eroare:
		return None, [], str(eroare)
	copiate, necopiate = [], []
	for cale, nume in de_copiat:
		try:
			shutil.copy2(cale, os.path.join(dosar, nume))
			copiate.append(nume)
		except (OSError, IOError):
			necopiate.append(nume)
	if text_setari is not None:
		try:
			with open(os.path.join(dosar, "settings"), "wb") as f:
				f.write(_fara_chei_scoase(text_setari).encode("utf-8", "surrogateescape"))
				f.flush()
				os.fsync(f.fileno())
			copiate.append("settings")
		except (OSError, IOError, UnicodeEncodeError):
			necopiate.append("settings")
	if necopiate:
		return dosar, copiate, ngettext("%d fișier nu s-a putut copia (%s)", "%d fișiere nu s-au putut copia (%s)",
			len(necopiate)) % (len(necopiate), ", ".join(necopiate[:5]))
	# only format 4 (lamedb) can be verified: its sections close with "end"; lamedb5 lacks them, and the image does not write
	# it (lib/dvb/db.cpp), so one found on the receiver belongs to another image and enters the copy without verification
	if "lamedb" in copiate and not lamedb_intreg(os.path.join(dosar, "lamedb"), "lamedb"):
		if note is not None:
			note.append(_("Lista de canale de acum (%s) nu era întreagă; a intrat în copie așa cum era.") % "lamedb")
	for vechi in copii_vechi_de_sters(dosar_etc, pastrate):
		shutil.rmtree(vechi, ignore_errors=True)
	return dosar, copiate, None


def _copiaza(sursa, destinatie, mesaje):
	"""Copies a regular file; a symbolic link is skipped (it would bring the content of another receiver file)."""
	if os.path.islink(sursa):
		mesaje.append(_("Sărit (e un link simbolic, nu un fișier real): %s") % sursa)
		return False
	shutil.copy2(sursa, destinatie + ".nou")
	os.replace(destinatie + ".nou", destinatie)
	return True


def _fisier_setari(dosar):
	for nume in NUME_SETARI:
		cale = os.path.join(dosar, nume)
		if os.path.isfile(cale):
			return cale
	return None


def _litera_tuner(slot):
	try:
		n = int(slot)
	except ValueError:
		return slot
	return chr(ord("A") + n) if 0 <= n < 26 else slot


def _profil_nim(date):
	"""Read literal declarations only. Never load a module from the source image."""
	import io
	valori = {}
	# Tokenize rather than parse the entire module: older hosts use Python 2 syntax.
	# Drop comments, ignore quoted examples and reject conflicting declarations.
	try:
		import tokenize
		rand = []
		for token in tokenize.generate_tokens(io.StringIO(date.decode("utf-8", "replace")).readline):
			if token.type in (tokenize.NL, tokenize.COMMENT, tokenize.INDENT, tokenize.DEDENT):
				continue
			if token.type != tokenize.NEWLINE:
				rand.append(token.string)
				continue
			text, rand = "".join(rand), []
			m = re.fullmatch(r"\w+\.(diseqc[A-D]|diseqcMode|sat\.configMode|longitude|latitude)=(.*)", text)
			if not m:
				continue
			camp, expr = m.groups()
			v = None
			if camp in ("sat.configMode", "diseqcMode"):
				match = re.fullmatch(r"""ConfigSelection\(\w+,(?:default=)?['"](\w+)['"]\)""", expr)
				permise = ("simple", "nothing", "advanced") if camp == "sat.configMode" else (
					"single", "toneburst_a_b", "diseqc_a_b", "diseqc_a_b_c_d", "positioner", "positioner_select")
				if match and match[1] in permise:
					v = match[1]
			elif camp in ("longitude", "latitude"):
				match = re.fullmatch(r"ConfigFloat\(default=\[(\d{1,3}),(\d{1,3})\](?:,limits=\[[\d,()]+\])?\)", expr)
				if match:
					v = "%d.%03d" % (int(match[1]), int(match[2]))
			else:
				match = re.fullmatch(r"""getConfigSatlist\(['"]?([0-9]{1,4})['"]?,\w+\)""", expr)
				if not match:
					match = re.fullmatch(r"""ConfigSatlist\((?:list=\w+,)?default=['"]?([0-9]{1,4})['"]?(?:,list=\w+)?\)""", expr)
				if match and (int(match[1]) < 3600 or int(match[1]) == 3601):
					v = str(int(match[1]))
			if valori.setdefault(camp, v) != v:
				valori[camp] = None
	except ImportError:
		pass
	except (tokenize.TokenError, SyntaxError, UnicodeError, ValueError):
		valori.clear()
	return {"sha256": hashlib.sha256(date).hexdigest(),
		"valori": {k: v for k, v in valori.items() if v is not None}}


def _profil_gazda(rad, arhiva):
	try:
		cale = os.path.join(os.path.realpath(rad), "nim.json" if arhiva else os.path.normpath(SURSA_NIM))
		if not stat.S_ISREG(os.lstat(cale).st_mode) or os.path.realpath(cale) != cale:
			return {}
		with open(cale, "rb") as f:
			date = f.read(MAX_SURSA_NIM + 1)
		if len(date) <= MAX_SURSA_NIM:
			return json.loads(date) if arhiva else _profil_nim(date)
	except (OSError, ValueError, ImportError):
		pass
	return {}


def schema_antena(dosar, sursa=None):
	"""Profile verified from copy metadata, never from the displayed label or model."""
	if (sursa or {}).get("fel") == "arhiva":
		rad = os.path.join(dosar, ".identitate-antena")
	elif os.path.basename(dosar) == "enigma2" and os.path.basename(os.path.dirname(dosar)) == "etc":
		rad = os.path.dirname(os.path.dirname(dosar))
	else:
		return {}
	dovezi = []
	identitati = set()
	for rel in METADATE_ANTENA:
		cale = os.path.join(rad, *rel.split("/"))
		try:
			if os.path.islink(cale) or os.path.getsize(cale) > MAX_METADATE_ANTENA:
				continue
			with open(cale, "rb") as f:
				date = f.read(MAX_METADATE_ANTENA + 1)
			if len(date) > MAX_METADATE_ANTENA:
				continue
		except OSError:
			continue
		info = dict(rand.split("=", 1) for rand in date.decode("utf-8", "replace").splitlines() if "=" in rand)
		# Hardware manufacturer fields do not identify the distribution.
		for k in ("distro", "creator") if rel.endswith("image-version") else ("ID",):
			v = info.get(k, "").strip().strip("\"'").lower()
			if v:
				identitati.add("dream" if v in ("dreambox", "dreambox os", "dreambox image", "opendreambox",
					"dream property gmbh", "dream multimedia") else "alta")
		dovezi.append({"fisier": rel, "sha256": hashlib.sha256(date).hexdigest()})
	if identitati == {"dream"}:
		profil = _profil_gazda(rad, (sursa or {}).get("fel") == "arhiva")
		if profil:
			dovezi.append({"fisier": SURSA_NIM, "sha256": profil["sha256"]})
		return {"id": "dream-flat-1", "provenienta": dovezi, "valori": profil.get("valori", {})}
	return {}


def _sloturi_alese(tunere):
	"""None = all, empty set = none. Does not turn a partial selection into True."""
	if tunere is True:
		return None
	if isinstance(tunere, (list, tuple, set)):
		return {str(s) for s in tunere if type(s) is int and s >= 0 or isinstance(s, str) and s.isdigit()}
	return set()


def _porturi_gazda(rez, prefix, slot, valori, implicite, note):
	"""Explicit ports win even if a conflicting default occurs earlier in port order."""
	mod = rez.get(prefix + "diseqcMode")
	porturi = {"single": "A", "toneburst_a_b": "AB", "diseqc_a_b": "AB",
		"diseqc_a_b_c_d": "ABCD"}.get(mod, "")
	if not mod:
		# Without a switch mode we can only check the assignments actually present.
		porturi = [p for p in "ABCD" if prefix + "diseqc" + p in rez]
		if porturi or rez.get(prefix + "configMode") == "simple":
			note.append(_("Tunerul %s: modul de conectare a antenei lipsește din copie. "
				"Verifică setările tunerului.") % _litera_tuner(slot))
	folosite = {}
	for p in sorted(porturi, key=lambda p: prefix + "diseqc" + p not in rez):
		camp = "diseqc" + p
		k = prefix + camp
		v = str(rez.get(k, valori.get(camp, ""))).strip()
		if not re.fullmatch("[0-9]{1,4}", v) or (int(v) >= 3600 and int(v) != 3601):
			# Omitting a key would resurrect the previous local assignment after restart.
			rez[k] = "3601"
			note.append(_("Tunerul %s: nu am putut stabili satelitul pentru portul %s. "
				"Am lăsat portul neconectat. Verifică setările tunerului.") % (_litera_tuner(slot), p))
			continue
		v = str(int(v))
		if v in folosite:
			rez[k] = "3601"
			note.append(_("Tunerul %s: același satelit apare pe porturile %s și %s. "
				"Am lăsat portul %s neconectat. Verifică setările tunerului.") % (_litera_tuner(slot), folosite[v], p, p))
			continue
		if v != "3601":
			folosite[v] = p
		if k not in rez:
			implicite.append(k)
		rez[k] = v


def chei_tuner_imagine(chei, toate=None, radacini=(), legate_fbc=(), schema=None, alese=None, raport=None):
	"""Tuner keys from another image's settings, brought to this image's format. ({key: value}, note).
	- some images put satellite under config.Nims.N.dvbs.* (cable, terrestrial, ATSC under dvbc., dvbt., atsc.);
	  this image and others keep it directly under config.Nims.N. "dvbs." is removed (directly written key wins, if
	  both exist); dvbc., dvbt. and atsc. are not brought (different names and values than the image's).
	- settings has only values different from the image that wrote it, and those differ: configMode is "simple"
	  on other known images, "nothing" here (except first satellite tuner, "simple"); diseqcMode is
	  "single" on some (those with "dvbs." and those with SEMNE_SINGLE), "diseqc_a_b" on others and here.
	  Only recognized schema signs complete the mode. An unknown source keeps explicit keys. Profile
	  with verified metadata resolves satellite mode, ports, and coordinates separately.
	  An HD Satelit copy (has config.hds* keys) is not completed: its default values are those of this
	image. `toate`: all keys from source settings (image signs); default `chei`.
	`radacini`: physical satellite entries proven by receiver topology."""
	toate = chei if toate is None else toate
	chei = {k: v for k, v in chei.items() if alese is None or
		(TIPAR_CHEIE_NIMS.match(k) and TIPAR_CHEIE_NIMS.match(k).group(1) in alese)}
	radacini = tuple(s for s in radacini if alese is None or str(s) in alese)
	note = []
	rez = {}
	alte_tunere = 0
	cu_dvbs = False
	for k, v in chei.items():
		m = TIPAR_CHEIE_NIMS.match(k)
		if not m:
			rez[k] = v
			continue
		slot, rest = m.groups()
		if rest.startswith("dvbs."):
			cu_dvbs = True
			continue
		if rest.startswith(SUBSECTIUNI_ALTE_TUNERE):
			alte_tunere += 1
			continue
		rez[k] = v
	for k, v in chei.items():
		m = TIPAR_CHEIE_NIMS.match(k)
		if m and m.group(2).startswith("dvbs."):
			rez.setdefault("config.Nims.%s.%s" % (m.group(1), m.group(2)[5:]), v)
	if alte_tunere:
		note.append(_("Setările tunerelor de cablu și terestre din copie nu se aduc (sunt scrise altfel)."))
	if any(k.startswith("config.hds") for k in toate):
		return rez, note
	dream = (schema or {}).get("id") == "dream-flat-1" and not cu_dvbs
	if dream:
		implicite, coordonate = [], []
		sloturi = {TIPAR_CHEIE_NIMS.match(k).group(1) for k in rez if TIPAR_CHEIE_NIMS.match(k)}
		sloturi.update(str(s) for s in radacini)
		for slot in sorted(sloturi, key=int):
			prefix = "config.Nims.%s." % slot
			if str(slot) in {str(s) for s in legate_fbc}:
				continue
			valori = schema.get("valori", {})
			mod_sat = rez.pop(prefix + "sat.configMode", None)
			if rez.get(prefix + "configMode") in (None, "multi"):
				rez.pop(prefix + "configMode", None)
				if mod_sat is not None:
					rez[prefix + "configMode"] = mod_sat
				elif "sat.configMode" in valori:
					rez[prefix + "configMode"] = valori["sat.configMode"]
					implicite.append(prefix + "configMode")
			for k in list(rez):
				if k.startswith((prefix + "cable.", prefix + "terrest.")):
					del rez[k]
			if rez.get(prefix + "configMode") in (None, "simple"):
				k = prefix + "diseqcMode"
				if k not in rez and "diseqcMode" in valori and (rez.get(prefix + "configMode") == "simple"
						or any(prefix + "diseqc" + p in rez for p in "ABCD")):
					rez[k] = valori["diseqcMode"]
					implicite.append(k)
				_porturi_gazda(rez, prefix, slot, valori, implicite, note)
				if rez.get(k) in ("positioner", "positioner_select"):
					for camp in ("latitude", "longitude"):
						if prefix + camp not in rez and camp in valori:
							rez[prefix + camp] = valori[camp]
							implicite.append(prefix + camp)
			for k in list(rez):
				if not k.startswith(prefix) or k.rsplit(".", 1)[-1] not in ("latitude", "longitude"):
					continue
				v = rez[k].strip()
				try:
					if not re.fullmatch(r"\d{1,3}(?:\.\d{1,9})?", v):
						raise ValueError()
					valoare = Decimal(v)
					latitudine = k.endswith(".latitude")
					if not (0 <= valoare <= 90 if latitudine else 0 <= valoare < 360):
						raise ValueError()
					valoare = valoare.quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)
					if not latitudine and valoare >= 360:
						raise ValueError()
					rez[k] = format(valoare, ".3f")
					coordonate.append(k)
				except (ValueError, InvalidOperation):
					del rez[k]
					if k in implicite:
						implicite.remove(k)
					note.append(_("Tunerul %s: o coordonată din copie nu este validă; nu am aplicat-o.") % _litera_tuner(slot))
		if implicite:
			note.append(_("Am păstrat valorile implicite verificate ale sursei pentru antenă: %d.") % len(implicite))
		if coordonate:
			note.append(_("Am convertit coordonatele zecimale ale antenei la precizia receptorului: %d.") % len(coordonate))
		if raport is not None:
			raport.update(schema=schema["id"], provenienta=schema["provenienta"],
				implicite={k: rez[k] for k in implicite}, coordonate={k: rez[k] for k in coordonate},
				tunere=sorted(sloturi, key=int))
		return rez, note
	single = cu_dvbs or any(k.startswith(SEMNE_SINGLE) for k in toate)
	sloturi = {}
	legate = {str(slot) for slot in legate_fbc}
	for k in rez:
		m = TIPAR_CHEIE_NIMS.match(k)
		if m:
			sloturi.setdefault(m.group(1), set()).add(m.group(2).split(".", 1)[0])
	for slot in sorted(sloturi, key=lambda s: int(s) if s.isdigit() else 999):
		campuri = sloturi[slot]
		if not campuri & set(CHEI_SATELIT):
			continue
		# A linked demodulator has no independent input. Leftover LNB keys
		# cannot establish that an independent tuner was selected in the copy.
		if slot in legate:
			continue
		cheie_mod = "config.Nims.%s.configMode" % slot
		if (single or any(k.startswith(SEMNE_MOD_SIMPLU) for k in toate)) and cheie_mod not in rez:
			rez[cheie_mod] = "simple"
			note.append(_("Tunerul %s: modul lui lipsea din copie; am pus modul simplu, cel implicit în imaginea "
				"veche.") % _litera_tuner(slot))
		cheie_diseqc = "config.Nims.%s.diseqcMode" % slot
		if single and rez.get(cheie_mod) == "simple" and cheie_diseqc not in rez:
			rez[cheie_diseqc] = "single"
			note.append(_("Tunerul %s: DiSEqC lipsea din copie; am pus un singur LNB, cum e implicit în imaginea "
				"veche.") % _litera_tuner(slot))
	# Only known source and physical roots can complete the unwritten default. We
	# do not complete a root with explicit keys or a copy with an active root.
	if single and radacini and not any(rez.get("config.Nims.%s.configMode" % s,
			"simple" if s == min(radacini) else "nothing") in ("simple", "advanced") for s in radacini):
		for slot in radacini:
			prefix = "config.Nims.%s." % slot
			if any(k.startswith(prefix) for k in chei):
				continue
			rez.update({prefix + "configMode": "simple", prefix + "diseqcMode": "single",
				prefix + "diseqcA": "192"})
			note.append(_("Tunerul %s: copia nu avea chei salvate; am păstrat valorile implicite ale sursei: "
				"mod simplu, un LNB, 19,2°E.") % _litera_tuner(str(slot)))
	if not single and any(TIPAR_CHEIE_NIMS.match(k) and
			TIPAR_CHEIE_NIMS.match(k).group(2).split(".", 1)[0] in CHEI_SATELIT for k in rez):
		note.append(_("Implicitele sursei nu sunt verificate; am adus numai setările explicite ale tunerelor."))
	return rez, note


def _citeste_settings(cale, prefixe=None):
	toate = {}
	with open(cale, "r", encoding="utf-8", errors="replace") as f:
		for rand in f:
			rand = rand.strip()
			if (prefixe and not rand.startswith(prefixe)) or "=" not in rand:
				continue
			k, v = rand.split("=", 1)
			toate[k.strip()] = v
	return toate


def chei_setari_cu_note(cale, tunere, generale, radacini=(), legate_fbc=(), schema=None, raport=None):
	"""({key: value}, note) from source settings, only tuner keys (passed through chei_tuner_imagine). General
	settings no longer come from here, but from the HdsImportExtra.CHEI_SIGURE whitelist (_importa); `generale`
	remains for old callers and adds nothing."""
	prefixe = CHEI_TUNERE if tunere else ()
	if not prefixe:
		return {}, []
	toate = _citeste_settings(cale)
	chei = dict((k, v) for k, v in toate.items() if k.startswith(prefixe))
	if not tunere:
		return chei, []
	tuner = dict((k, v) for k, v in chei.items() if k.startswith(CHEI_TUNERE))
	restul = dict((k, v) for k, v in chei.items() if not k.startswith(CHEI_TUNERE))
	tuner, note = chei_tuner_imagine(tuner, toate, radacini, legate_fbc, schema, _sloturi_alese(tunere), raport)
	restul.update(tuner)
	return restul, note


def chei_setari(cale, tunere, generale):
	"""{key: value} from source settings, only with chosen prefixes (chei_setari_cu_note, without notes)."""
	return chei_setari_cu_note(cale, tunere, generale)[0]


def _buchet_din_rand(rand):
	"""Filename from "#SERVICE 1:7:...:FROM BOUQUET "userbouquet.x.tv" ORDER BY bouquet", or None."""
	m = TIPAR_RAND_INDEX.match(rand.strip())
	return m.group(1) if m else None


def locuri_extensii(dest=CALE_ETC):
	"""Root bouquets of extension locations (Components/HdsLocuriLista.py, e.g., Online Radio:
	userbouquet.radioonline.radio): written and linked by the extension from its state, not from the channel list."""
	rez = set()
	dosar = os.path.join(dest, DOSAR_LOCURI)
	try:
		nume = os.listdir(dosar)
	except OSError:
		return rez
	for n in nume:
		if not n.endswith(".json"):
			continue
		try:
			with open(os.path.join(dosar, n), "r", encoding="utf-8", errors="replace") as f:
				d = json.loads(f.read(MAX_LOC))
		except (OSError, IOError, ValueError):
			continue
		buchet = d.get("buchet") if isinstance(d, dict) else None
		if isinstance(buchet, str) and TIPAR_BUCHET.match(buchet):
			rez.add(buchet)
	return rez


def nu_depinde_de_lista(cale):
	"""Bouquet does not depend on channel list (lamedb): has only internet streams and references to other bouquets
	(IPTV, Online Radio, and DVB-I have sub-bouquets), or is empty; tags (1:64) do not matter. Same sign as internet
	lists (Components/HdsListeInternet._fara_lista). A file that cannot be read: False."""
	try:
		with open(cale, "r", encoding="utf-8", errors="surrogateescape") as f:
			for rand in f:
				r = rand.strip()
				if not TIPAR_SERVICIU.match(r) or TIPAR_ETICHETA.match(r):
					continue
				mic = r.lower()
				if "%3a//" in mic or "http" in mic or TIPAR_TRIMITERE.match(r):
					continue
				return False
	except (OSError, IOError):
		return False
	return True


def buchete_imagine_pe_receptor(dest=CALE_ETC):
	"""Names of image bouquets currently on the receiver (userbouquet.hds* and extension location roots, locuri_extensii).
	Import does not replace them with those from the copy."""
	locuri = locuri_extensii(dest)
	try:
		nume = os.listdir(dest)
	except OSError:
		return set()
	return set(n for n in nume if TIPAR_BUCHET.match(n) and (n.startswith(PREFIX_BUCHETE_IMAGINE) or n in locuri)
		and os.path.isfile(os.path.join(dest, n)))


def randuri_buchete_imagine(dest=CALE_ETC, ale_omului=True):
	"""{index: [rows]}: rows from current bouquets.tv / bouquets.radio pointing to bouquets not belonging to
	the channel list and whose file exists, in order: image's (userbouquet.hds*: IPTV, DVB-I, DAB+ and DVB-T2
	from satellite, placed by their modules, and extension location roots, locuri_extensii) and, with `ale_omului`,
	user bouquets not depending on lamedb (nu_depinde_de_lista; without BUCHETE_LISTEI). Read before import
	replaces the index."""
	rez = {}
	locuri = locuri_extensii(dest)
	for index in INDEXURI_BUCHETE:
		try:
			with open(os.path.join(dest, index), "r", encoding="utf-8", errors="surrogateescape") as f:
				randuri = f.read().splitlines()
		except (OSError, IOError):
			continue
		ale = []
		vazute = set()
		for rand in randuri:
			nume = _buchet_din_rand(rand)
			if not nume or nume in vazute or "/" in nume or not os.path.isfile(os.path.join(dest, nume)):
				continue
			if nume.startswith(PREFIX_BUCHETE_IMAGINE) or nume in locuri or (ale_omului and TIPAR_BUCHET.match(nume)
					and nume not in BUCHETE_LISTEI and nu_depinde_de_lista(os.path.join(dest, nume))):
				vazute.add(nume)
				ale.append(rand.rstrip())
		if ale:
			rez[index] = ale
	return rez


def pune_la_loc_buchetele_imaginii(dest, ale_imaginii, nume_adaugate=None):
	"""After import replaces index with copy's: rows from randuri_buchete_imagine missing from it are added at the
	end, in order, each in the index it belonged to (otherwise IPTV, Online Radio, DVB-I, DAB+ and DVB-T2 satellite lists
	and user streams would disappear from the channel list, and the "added once" sign would not add them again).
	Returns how many rows were added; their names go into `nume_adaugate`, if provided."""
	adaugate = 0
	for index, randuri in (ale_imaginii or {}).items():
		cale = os.path.join(dest, index)
		try:
			with open(cale, "r", encoding="utf-8", errors="surrogateescape", newline="") as f:
				text = f.read()
		except (OSError, IOError):
			continue
		are = set(n for n in (_buchet_din_rand(r) for r in text.splitlines()) if n)
		lipsa = []
		for r in randuri:
			nume = _buchet_din_rand(r)
			if nume and nume not in are:
				are.add(nume)
				lipsa.append(r)
		if not lipsa:
			continue
		capat = "\r\n" if "\r\n" in text else "\n"   # bouquets written by enigma2 have CRLF (lib/dvb/db.cpp)
		if text and not text.endswith("\n"):
			text += capat
		text += capat.join(lipsa) + capat
		try:
			with open(cale + ".nou", "w", encoding="utf-8", errors="surrogateescape", newline="\n") as f:
				f.write(text)
			os.replace(cale + ".nou", cale)
			adaugate += len(lipsa)
			if nume_adaugate is not None:
				nume_adaugate.extend(_buchet_din_rand(r) for r in lipsa)
		except (OSError, IOError) as eroare:
			_jurnal("buchetele imaginii în %s: %s" % (index, eroare))
	return adaugate


def _decodat_ca_nucleul(nume):
	"""Name from reference as opened by the kernel: %xx decoded (lib/service/service.cpp, decode)."""
	return re.sub(r"%([0-9A-Fa-f]{2})", lambda m: chr(int(m.group(1), 16)), nume) if "%" in nume else nume


def _citeste_surse_iptv(cale):
	"""(document, accepted sources) from surse.json; ({}, []) when missing or unreadable."""
	try:
		with open(cale, "r", encoding="utf-8") as f:
			date = json.load(f)
	except (OSError, IOError, ValueError):
		return {}, []
	if not isinstance(date, dict) or not isinstance(date.get("surse"), list):
		return {}, []
	I = _iptv()
	return date, [s for s in date["surse"] if I._sursaAcceptata(s)]


def _copiaza_iptv(sursa, tinta, mod):
	"""An IPTV file of the copy, with given permissions (0600 accounts and channels, 0644 groups); True if written."""
	try:
		if not os.path.isfile(sursa) or os.path.islink(sursa) or os.path.getsize(sursa) > MAX_FISIER_IPTV:
			return False
		with open(sursa, "rb") as f:
			octeti = f.read()
		nou = tinta + ".nou"
		fd = os.open(nou, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mod)
		with os.fdopen(fd, "wb") as g:
			g.write(octeti)
		os.chmod(nou, mod)
		os.replace(nou, tinta)
		return True
	except (OSError, IOError) as eroare:
		_jurnal("IPTV din copie, %s: %s" % (os.path.basename(tinta), eroare))
		return False


def _identitate_iptv(I, s):
	"""Same subscription under different id (identitati.json, a transfer collision): playlist by identitatePlaylist, Stalker
	portal by portal and MAC, as in HdsIptvSurse.adaugaSursa and sursaNouaStalker; otherwise None."""
	try:
		if s.get("fel") == "m3u" and not str(s.get("adresa") or "").startswith("/"):
			return ("m3u", I.identitatePlaylist(s.get("adresa") or ""))
		if s.get("fel") == "stalker":
			portal = I.identitatePortal(s.get("portal"))
			return ("stalker", portal, I.macCurat(s.get("mac"))) if portal else None
	except Exception:
		return None
	return None


def importa_iptv(dosar, dest=CALE_ETC):
	"""IPTV of an HD copy Satelit (`dosar`/hds_iptv/surse.json, channels of each source, subbouquet.hdsiptv_*) brought to the receiver
	without deleting existing ones: sources from the copy that are not on the receiver (different id and, for playlist and portal,
	different subscription) are added to the queue,
	with their files (channels, movies, groups), up to the source limit; receiver's own remain as they are. Groups from the copy
	missing on the receiver are copied, then the root and groups are rebuilt from all sources (HdsIptvSurse.scrieBuchete) and the
	root is linked in bouquets.tv (leagaIndex). Files only, on the import thread. -> {"sources": added, "groups": copied}."""
	rez = {"surse": 0, "grupe": 0}
	din_copie = os.path.join(dosar, DOSAR_IPTV)
	_doc_copie, surse_copie = _citeste_surse_iptv(os.path.join(din_copie, "surse.json"))
	if not surse_copie:
		return rez
	I = _iptv()
	dosar_iptv = os.path.join(dest, DOSAR_IPTV)
	with I._LACAT:
		vechi = (I.DIRECTOR, I.DOSAR)
		I.DIRECTOR, I.DOSAR = dest, dosar_iptv
		try:
			I._asiguraDosar()
			doc, surse = _citeste_surse_iptv(os.path.join(dosar_iptv, "surse.json"))
			are = set(s["id"] for s in surse)
			identitati = set(filter(None, (_identitate_iptv(I, s) for s in surse)))
			noi = []
			for s in surse_copie:
				ident = _identitate_iptv(I, s)
				if s["id"] in are or (ident and ident in identitati) or len(surse) + len(noi) >= I.MAX_SURSE:
					continue
				are.add(s["id"])
				if ident:
					identitati.add(ident)
				noi.append(s)
			if noi:
				ids = set(s["id"] for s in noi)
				try:
					nume = os.listdir(din_copie)
				except OSError:
					nume = []
				for n in sorted(nume):
					m = TIPAR_FISIER_SURSA_IPTV.match(n)
					if m and m.group(1) in ids:
						_copiaza_iptv(os.path.join(din_copie, n), os.path.join(dosar_iptv, n), 0o600)
				# receiver document remains (its fields and rows the reader doesn't understand)
				I.scrieSurse(surse + noi)
				rez["surse"] = len(noi)
			# groups of added sources (subbouquet.hdsiptv_<id>_<crc>.tv); scrieBuchete rebuilds them anyway from
			# channels, so no receiver group is touched
			ids = tuple(I.PREFIX_GRUPA + s["id"] + "_" for s in noi)
			try:
				grupe = [n for n in os.listdir(dosar) if TIPAR_GRUPA_IPTV.match(n) and ids and n.startswith(ids)]
			except OSError:
				grupe = []
			for n in sorted(grupe):
				tinta = os.path.join(dest, n)
				if not os.path.exists(tinta) and _copiaza_iptv(os.path.join(dosar, n), tinta, 0o644):
					rez["grupe"] += 1
			if noi or rez["grupe"]:
				I.scrieBuchete()
				I.leagaIndex()
		except Exception as eroare:
			_jurnal("IPTV din copie: %s" % eroare)
		finally:
			I.DIRECTOR, I.DOSAR = vechi
	if rez["surse"] or rez["grupe"]:
		_jurnal("IPTV din copie: %d surse adaugate, %d grupe copiate" % (rez["surse"], rez["grupe"]))
	return rez


def scoate_randurile_fara_fisier(dest, indexuri, scoase=None):
	"""After import has written copy indexes (`indexuri`, from INDEXURI_BUCHETE): their rows pointing to a
	userbouquet whose file is not on the receiver (missing from copy or import couldn't take it) are removed, so the
	bouquet doesn't remain in the list unable to open. Image's remain (userbouquet.hds*, roots from hds_locuri),
	list's (favorites, last scan: kernel rebuilds them) and rows with path names. Rest of text remains byte for
	byte. Returns how many rows were removed; their names go into `scoase`, if provided."""
	locuri = locuri_extensii(dest)
	n = 0
	for index in indexuri:
		cale = os.path.join(dest, index)
		try:
			with open(cale, "r", encoding="utf-8", errors="surrogateescape", newline="") as f:
				text = f.read()
		except (OSError, IOError):
			continue
		randuri = text.split("\n")
		ramase = []
		for rand in randuri:
			nume = _buchet_din_rand(rand)
			if (nume and nume.startswith("userbouquet.") and "/" not in nume
					and not nume.startswith(PREFIX_BUCHETE_IMAGINE) and nume not in locuri and nume not in BUCHETE_LISTEI
					and not os.path.isfile(os.path.join(dest, nume))
					and not os.path.isfile(os.path.join(dest, _decodat_ca_nucleul(nume)))):
				n += 1
				if scoase is not None:
					scoase.append(nume)
				continue
			ramase.append(rand)
		if len(ramase) == len(randuri):
			continue
		try:
			with open(cale + ".nou", "w", encoding="utf-8", errors="surrogateescape", newline="") as f:
				f.write("\n".join(ramase))
			os.replace(cale + ".nou", cale)
		except (OSError, IOError) as eroare:
			_jurnal("randurile fara fisier din %s: %s" % (index, eroare))
	return n


def incarca_temporizatoarele(cale, rt=None, creeaza=None):
	"""Imported scheduled recordings (timers.xml) also enter RecordTimer's memory list, without duplicates (same
	service, same start and end), as in loadTimer (record with ignoreTSC, no save), then a save. Without
	this, RecordTimer would write the memory list over the imported file at interface exit (shutdown -> saveTimer).
	On enigma2 thread. Returns how many were added."""
	import xml.etree.ElementTree as ET
	if rt is None:
		import NavigationInstance
		nav = NavigationInstance.instance
		rt = getattr(nav, "RecordTimer", None) if nav is not None else None
	if rt is None:
		return 0
	if creeaza is None:
		from RecordTimer import createTimer as creeaza
	try:
		radacina_xml = ET.parse(cale).getroot()
	except Exception as eroare:  # ET.ParseError, OSError
		_jurnal("timers.xml importat necitit: %s" % eroare.__class__.__name__)
		return 0
	vazute = set()
	for t in list(getattr(rt, "timer_list", [])) + list(getattr(rt, "processed_timers", [])):
		try:
			vazute.add((str(t.service_ref), int(t.begin), int(t.end)))
		except (AttributeError, TypeError, ValueError):
			continue
	adaugate = 0
	for el in radacina_xml.findall("timer"):
		try:
			t = creeaza(el)
			cheie = (str(t.service_ref), int(t.begin), int(t.end))
		except Exception as eroare:  # missing or wrong attributes in another image's timers.xml
			_jurnal("temporizator sărit: %s" % eroare.__class__.__name__)
			continue
		if cheie in vazute:
			continue
		vazute.add(cheie)
		rt.record(t, True, dosave=False)
		adaugate += 1
	if adaugate:
		rt.saveTimer()
	return adaugate


def importa(dosar, alegeri, dest=CALE_ETC, copie=None, setari=None, reincarca=None, text_setari=None, sursa=None,
		context=None, dest_picon=None, catalog=None, radacina_pregatita=None, rad_sistem="/", opkg=None):
	"""Import from `dosar` to `dest`, after selections ({"channels", "tuners", "timers", "network",
	"picon", "general", "access", "packages"}: bool). `rad_sistem`, `opkg`: receiver root and opkg command for
	access modules (only probes change them). `sursa`: selected source (picon, network, and plugin list locations);
	`context`: what was read on thread enigma2 before (context_import: allowed values of safe settings).
	First, backup of current files: copy(dest) -> (folder, files, error), implicit copie_de_siguranta
	with `text_setari`; with error, the import does not start. Then channels and bouquets, timers, and
	settings keys in settings.in-copy. Returns {"ok", "messages", "channels", "settings",
	"timers"}; "channels" > 0 requires channel list reload, which is done on thread enigma2
	(incheie_importul); `reincarca`, if provided, is called here (probes). Runs on the import thread: files only."""
	with _InLucru():
		return _importa(dosar, alegeri, dest, copie, setari, reincarca, text_setari, sursa, context, dest_picon,
			catalog, radacina_pregatita, rad_sistem, opkg)


def _importa(dosar, alegeri, dest, copie, setari, reincarca, text_setari, sursa=None, context=None, dest_picon=None,
		catalog=None, radacina_pregatita=None, rad_sistem="/", opkg=None):
	note_copie = []
	if copie is None:
		def copie(d):
			return copie_de_siguranta(d, text_setari=text_setari, note=note_copie)
	if setari is None:
		from Components import HdsSetariDinCopie as setari
	mesaje = []
	rez = {"ok": False, "mesaje": mesaje, "canale": 0, "setari": 0, "temporizatoare": 0}
	if not os.path.isdir(dosar):
		mesaje.append(_("Dosarul sursă nu există: %s") % dosar)
		return rez
	try:
		os.makedirs(dest, exist_ok=True)
	except OSError as eroare:
		mesaje.append(str(eroare))
		return rez
	# BQI1912A: signature of the user's list before anything is written (own list or the previous import's result)
	semn_inainte = _semn_radacini(dest) if alegeri.get("canale") else ""
	# backup of current files: only what the import overwrites
	folder, fisiere, eroare = copie(dest)
	if eroare:
		mesaje.append(_("Importul nu a pornit: copia de siguranță a setărilor de acum nu s-a putut face (%s).")
			% eroare)
		return rez
	if folder:
		rez["copie"] = data_text(_timp_dosar(folder, fisiere))      # as the copy is named in the source list
		rez["copie_canale"] = bool(set(fisiere) & set(FISIERE_CANALE[:2]))
	if fisiere:
		# folder name is sufficient: copy stays next to settings, in /etc/enigma2, and appears in source list
		mesaje.append(_("Copia de siguranță de acum: %s (%s).") % (os.path.basename(folder or ""),
			ngettext("%d fișier", "%d fișiere", len(fisiere)) % len(fisiere)))
	mesaje.extend(note_copie)
	importate = []
	indexuri_copiate, aduse = [], set()
	if alegeri.get("canale"):
		# user's only when source is not a copy of this receiver (return brings the list exactly as it was in the copy)
		din_copia_receptorului = isinstance(sursa, dict) and sursa.get("mediu") == "receptor"
		ale_imaginii = randuri_buchete_imagine(dest, ale_omului=not din_copia_receptorului)
		# image bouquets on the receiver remain its own; those from the copy (another HD Satelit receiver, an older copy) do
		# not replace them: IPTV has its sub-bouquets and sources only here, DVB-I, Online Radio and relays likewise
		ale_receptorului = buchete_imagine_pe_receptor(dest)
		pozitii_inainte = _pozitii_lamedb(os.path.join(dest, "lamedb"))
		lamedb_copiat = False
		copiate = 0
		indexuri_copiate = []
		aduse = set()
		for nume in FISIERE_CANALE:
			cale = os.path.join(dosar, nume)
			if not os.path.isfile(cale):
				continue
			if nume in ANTET_LAMEDB and (not lamedb_valid(cale, nume) or nume == "lamedb" and not lamedb_intreg(cale)):
				mesaje.append(_("Sărit: %s nu este o listă de canale bună.") % nume)
				continue
			if _copiaza(cale, os.path.join(dest, nume), mesaje):
				copiate += 1
				lamedb_copiat = lamedb_copiat or nume == "lamedb"
				if nume in INDEXURI_BUCHETE:
					indexuri_copiate.append(nume)
		if not lamedb_copiat and os.path.isfile(os.path.join(dosar, "lamedb5")):
			try:
				text4 = lamedb5_in_4(os.path.join(dosar, "lamedb5"))
				cale4 = os.path.join(dest, "lamedb")
				with open(cale4 + ".nou", "w", encoding="utf-8", newline="\n") as f:
					f.write(text4)
					f.flush()
					os.fsync(f.fileno())
				os.replace(cale4 + ".nou", cale4)
				lamedb_copiat = True
				copiate += 1
				rez["baza_canale"] = "lamedb5"
				mesaje.append(_("Lista lamedb5 a fost convertită în formatul receptorului."))
			except (OSError, UnicodeError, ValueError):
				mesaje.append(_("Lista lamedb5 are o formă necunoscută sau incompletă; baza de canale a rămas cea de dinainte."))
		rez.setdefault("baza_canale", "lamedb4" if lamedb_copiat else "neschimbata")
		if lamedb_copiat:
			rez["_servicii_inlocuite"] = servicii_lamedb(os.path.join(dest, "lamedb"))
			_noteaza_originea(dest, dosar, pozitii_inainte, sursa)
		neluate = []
		imported_tv = set()
		buchete_novaler = set()
		for cale in sorted(glob.glob(os.path.join(dosar, "userbouquet.*"))):
			nume = nume_tinta(os.path.basename(cale))
			if nume in ale_receptorului:
				neluate.append(nume)
				continue
			if TIPAR_BUCHET.match(nume) and os.path.isfile(cale) and _copiaza(cale, os.path.join(dest, nume), mesaje):
				copiate += 1
				aduse.add(nume)
				if nume.endswith(".tv"):
					imported_tv.add(nume)
				if nume.startswith("userbouquet.novaler4k_"):
					buchete_novaler.add(nume)
		if imported_tv and not din_copia_receptorului:
			# Restore missing regional IDs before the normal TV/web bouquet reload.
			try:
				from Components.HdsGhidRegional import regionalReferences
				regionalReferences(dest, imported=imported_tv, previous=folder, repaired=[])
			except Exception as error:
				_jurnal("regional EPG: %s" % error.__class__.__name__)
		# Use the installed database before the first reload. A local restore must stay byte-exact.
		if buchete_novaler and not din_copia_receptorului:
			try:
				from Components import HdsReparaBuchete
				HdsReparaBuchete.repara(dest, doar_referinte=buchete_novaler, copie_in=folder)
			except (ImportError, OSError, ValueError) as eroare:
				_jurnal("Bouquet reference update skipped: %s" % type(eroare).__name__)
		if neluate:
			_jurnal("buchetele imaginii rămân cele de pe receptor, nu cele din copie: %s" % ", ".join(neluate))
		# copy of an HD Satelit image: IPTV accounts and their groups, alongside what the receiver has (not in its place); not from
		# a channel list downloaded from the internet (Components/HdsListeInternet.py)
		de_pe_internet = isinstance(sursa, dict) and sursa.get("mediu") == "internet"
		iptv = {"surse": 0, "grupe": 0} if de_pe_internet else importa_iptv(dosar, dest)
		if iptv["surse"] or iptv["grupe"]:
			rez["iptv"] = iptv
			copiate += iptv["surse"] + iptv["grupe"]
		rez["canale"] = copiate
		if copiate:
			importate.append(ngettext("canale și buchete (%d fișier)", "canale și buchete (%d fișiere)", copiate)
				% copiate)
			pastrate = []
			pune_la_loc_buchetele_imaginii(dest, ale_imaginii, pastrate)
			if pastrate:
				rez["buchete_pastrate"] = pastrate
				_jurnal("buchete păstrate în index (nu țin de lista de canale): %s" % ", ".join(pastrate))
			fara_fisier = []
			scoate_randurile_fara_fisier(dest, indexuri_copiate, fara_fisier)
			if fara_fisier:
				_jurnal("randuri scoase din index (fisierul buchetului nu e in copie sau nu s-a putut lua): %s"
					% ", ".join(fara_fisier))
			if not lamedb_copiat and os.path.isfile(os.path.join(dosar, "lamedb5")):
				mesaje.append(_("Copia are numai lamedb5, pe care această imagine nu îl citește: lista de canale a "
					"rămas cea de dinainte."))
		else:
			mesaje.append(_("Sursa aleasă nu are canale."))
	if alegeri.get("temporizatoare"):
		n = 0
		for nume in FISIERE_TEMPORIZATOARE:
			cale = os.path.join(dosar, nume)
			if os.path.isfile(cale) and _copiaza(cale, os.path.join(dest, nume), mesaje):
				n += 1
		rez["temporizatoare"] = n
		if n:
			importate.append(ngettext("înregistrări programate (%d fișier)", "înregistrări programate (%d fișiere)", n)
				% n)
	if importate:
		mesaje.append(_("Importate: %s.") % ", ".join(importate))
	if rez["canale"]:
		# BQI1912A: rows that are not UTF-8 (lists from other images or PC editors) rewritten before enigma2 reads them
		try:
			from Components import HdsReparaBuchete
			utf8 = HdsReparaBuchete.liste_in_utf8(dest)
			if utf8:
				rez["utf8"] = utf8
		except ImportError:
			pass
	if rez["canale"] and reincarca is not None:
		_aplica_baza_vie(rez, reincarca)
	cale_setari = _fisier_setari(dosar)
	if (alegeri.get("tunere") or alegeri.get("generale")) and cale_setari:
		raport_antena = {"schema": "neidentificata", "provenienta": [], "implicite": [], "coordonate": []}
		chei, note_tunere = chei_setari_cu_note(cale_setari, alegeri.get("tunere"), False,
			(context or {}).get("radacini_satelit", ()), (context or {}).get("legate_fbc", ()),
			schema_antena(dosar, sursa) if alegeri.get("tunere") else None, raport_antena)
		mesaje.extend(note_tunere)
		n_antena = len(chei)
		raport_antena["chei"] = sorted(chei)
		rez["note_tunere"] = note_tunere
		if alegeri.get("generale"):
			sigure, lasate = _extra().chei_sigure(_citeste_settings(cale_setari), (context or {}).get("setari"))
			rez["setari_generale"] = len(sigure)
			rez["setari_lasate"] = lasate
			chei.update(sigure)
		if chei:
			in_asteptare, eroare = setari.scrie(chei)
			if eroare:
				mesaje.append(_("Setările alese nu s-au putut pregăti (%s); setările receptorului au rămas "
					"neschimbate.") % eroare)
			else:
				rez["setari"] = len(chei)
				rez["setari_antena"] = n_antena
				rez["antena"] = raport_antena
				rez["note_tunere"] = note_tunere
				mesaje.append(_("Setări pregătite: %d. Se aplică după repornirea interfeței.") % len(chei))
				if in_asteptare > len(chei):
					mesaje.append(_("Setări importate care așteaptă repornirea interfeței: %d.") % in_asteptare)
	_importa_extra(dosar, alegeri, rez, sursa, context, dest_picon, catalog, radacina_pregatita)
	_importa_acces(dosar, alegeri, rez, sursa, radacina_pregatita, rad_sistem, opkg)
	acces = rez.get("acces") or {}
	rez["ok"] = bool(rez["canale"] or rez["setari"] or rez.get("temporizatoare") or rez.get("picon")
		or rez.get("_retea") or (rez.get("pachete") or {}).get("total") or acces.get("copiate")
		or acces.get("puse"))
	if rez.get("canale_aplicate") is False:
		rez["_ok_inainte_reincarcare"] = rez["ok"]
		rez["ok"] = False
	if not rez["ok"]:
		mesaje.append(_("Nu s-a importat nimic."))
	elif rez["canale"] and indexuri_copiate:
		# BQI1912A: the list replaces the old one, only after a good import (a failed one is put back from the copy)
		scoase = scoate_buchetele_vechi(dest, indexuri_copiate, fisiere, aduse)
		if scoase:
			rez["buchete_vechi_scoase"] = scoase
			_jurnal("buchetele listei vechi scoase (sunt in copia %s): %s" % (os.path.basename(folder or ""),
				", ".join(scoase)))
			mesaje.append(_("Buchetele listei vechi care nu sunt în lista nouă au fost scoase: %d. Le aduci înapoi "
				"alegând la import copia de siguranță de mai sus.") % len(scoase))
		_tine_minte_lista_proprie(dest, folder, semn_inainte)
	return rez


def _importa_extra(dosar, alegeri, rez, sursa, context, dest_picon, catalog, radacina_pregatita):
	"""Picons, plugin list and network from copy (HdsImportExtra), on import thread. Network is only read here:
	plan (with Wi-Fi password) stays in rez["_retea"], which incheie_importul removes before the result reaches the
	common state, and is applied on the enigma2 thread (Components/HdsImportRetea.py)."""
	if not sursa or not any(alegeri.get(k) for k in ("picon", "pachete", "retea")):
		return
	X = _extra()
	mesaje = rez["mesaje"]
	fel = sursa.get("fel")
	try:
		if fel == "arhiva":
			loc = X.locuri_extra(sursa.get("cale", ""), "arhiva", sursa.get("cale", ""),
				radacina_pregatita or os.path.join(dosar, "extra"))
		else:
			loc = X.locuri_extra(sursa.get("cale", dosar), "dosar")
	except Exception as eroare:
		_jurnal("locurile din copie: %s" % eroare.__class__.__name__)
		return
	if alegeri.get("picon") and loc.get("picon"):
		r = X.copiaza_piconuri(loc["picon"], dest_picon or X.DEST_PICON)
		rez["picon"] = r["copiate"]
		if r["copiate"]:
			mesaje.append(_("Piconuri aduse: %d.") % r["copiate"])
		if r["oprit"] == "spatiu":
			mesaje.append(_("Piconurile nu încap în memoria receptorului; au rămas pe stick sau pe disc."))
		elif r["oprit"] == "limita":
			mesaje.append(_("Copia are mai multe piconuri decât încap; am adus o parte."))
	if alegeri.get("pachete") and loc.get("pachete"):
		nume, total = X.citeste_pachete(loc["pachete"])
		potrivite = {"oferite": [], "instalate": 0, "lipsa": len(nume), "fara_lista": True}
		if nume:
			try:
				if catalog is None:
					try:
						from Components import HdsPachete
					except ImportError:
						HdsPachete = None
					catalog = HdsPachete.incarca() if HdsPachete is not None else None
				if catalog is not None:
					potrivite = X.potriveste_pachete(nume, catalog)
			except Exception as eroare:
				_jurnal("sursele de pachete: %s" % eroare.__class__.__name__)
		potrivite["total"] = total
		rez["pachete"] = potrivite
		if total:
			mesaje.append(_("Pluginuri în copie: %d; în sursele receptorului și neinstalate: %d.")
				% (total, len(potrivite["oferite"])))
	if alegeri.get("retea"):
		try:
			plan = X.citeste_retea(loc.get("retea"))
		except Exception as eroare:
			_jurnal("rețeaua din copie: %s" % eroare.__class__.__name__)
			plan = None
		if plan and (plan.get("cablu") or plan.get("wifi")):
			rez["_retea"] = plan
		else:
			mesaje.append(_("Copia nu are setări de rețea pe care să le pot folosi."))


def _importa_acces(dosar, alegeri, rez, sursa, radacina_pregatita, rad_sistem="/", opkg=None):
	"""Access modules from the backup (HdsImportExtra.importa_acces), on the import thread, with the "access" choice: files
	under the backup root (another image folder on media or, for an archive, <preparation>/extra), its package lists. Only package
	numbers and names end up in res["acces"]; the module to be chosen is in res["_acces_alege"], extracted by
	incheie_importul (the choice is made on the enigma2 thread)."""
	if not sursa or not alegeri.get("acces"):
		return
	X = _extra()
	fel = sursa.get("fel")
	try:
		if fel == "arhiva":
			rad_copie = radacina_pregatita or os.path.join(dosar, "extra")
			loc = X.locuri_extra(sursa.get("cale", ""), "arhiva", sursa.get("cale", ""), rad_copie)
		else:
			rad_copie = X.radacina_copiei(sursa.get("cale", dosar))
			loc = X.locuri_extra(sursa.get("cale", dosar), "dosar")
		if not rad_copie:
			return
		r = X.importa_acces(rad_copie, loc.get("pachete") or [], rad_sistem, opkg)
	except Exception as eroare:
		_jurnal("modulele de acces: %s" % eroare.__class__.__name__)
		rez["mesaje"].append(_("Modulele de acces nu s-au putut aduce din copie."))
		return
	alege = r.pop("alege", None)
	if alege:
		rez["_acces_alege"] = alege
	rez["acces"] = r
	rez["mesaje"].extend(X.texte_acces(r))


def _istoric_semnal():
	try:
		from Components import HdsIstoricSemnal as I
	except ImportError:
		try:
			import HdsIstoricSemnal as I
		except ImportError:
			return None
	return I


def _pozitii_lamedb(cale):
	"""Satellite positions from the current channel list (Components/HdsIstoricSemnal.pozitii_lamedb), or None."""
	I = _istoric_semnal()
	try:
		return I.pozitii_lamedb(cale) if I is not None else None
	except Exception as eroare:
		_jurnal("pozitiile listei: %s" % eroare.__class__.__name__)
		return None


def _noteaza_originea(dest, dosar, inainte, sursa):
	"""The channel list just imported (Components/HdsIstoricSemnal.py, origin of positions): new positions in the list are
	brought from another list; those that were already there remain as they were. Restoring an import from the receiver backup
	restores the origin from the backup (or nothing, for a backup without it). On the import thread; does not throw."""
	I = _istoric_semnal()
	if I is None:
		return
	try:
		if (sursa or {}).get("mediu") == "receptor":
			I.originea_din_copie(dest, dosar)
		else:
			noi = I.lista_noua(dest, inainte, "import")
			_jurnal("pozitii aduse noi in lista: %d" % len(noi))
	except Exception as eroare:
		_jurnal("originea pozitiilor: %s" % eroare.__class__.__name__)


def reincarca_canale(servicii=()):
	"""Reload the channel list and bouquets from /etc/enigma2 (enigma2 thread)."""
	from enigma import eDVBDB
	db = eDVBDB.getInstance()
	if not db:
		return False
	if servicii:
		from enigma import eServiceReference
		for ref in servicii:
			db.removeService(eServiceReference(ref))
	db.reloadServicelist()
	db.reloadBouquets()
	return True


def _aplica_baza_vie(rez, reincarca):
	"""Confirm RAM before callback, save, or reboot. Can be resumed on failure."""
	try:
		reusit = bool(reincarca())
	except Exception as eroare:
		_jurnal("reîncărcarea listei: %s" % eroare.__class__.__name__)
		reusit = False
	rez["reincarcat"] = reusit
	rez["canale_aplicate"] = reusit
	if reusit:
		rez.setdefault("mesaje", []).append(_("Lista de canale s-a reîncărcat."))
		if "_ok_inainte_reincarcare" in rez:
			rez["ok"] = rez.pop("_ok_inainte_reincarcare")
	else:
		rez.setdefault("_ok_inainte_reincarcare", rez.get("ok", False))
		rez["ok"] = False
		rez.setdefault("mesaje", []).append(_("Fișierele canalelor sunt copiate, dar lista nu s-a încărcat în memorie. Reia importul înainte de repornire."))
	return reusit


def pregateste_si_importa(sursa, alegeri, text_setari=None, anulat=None, dest_tmp=DOSAR_TMP, dest=CALE_ETC,
		context=None, dest_picon=None, catalog=None, rad_sistem="/", opkg=None):
	"""All import work on its own thread: source preparation, import (without reloading the list), then deletion of files
	extracted from the archive. `anulat` (threading.Event): set before import (screen closed while the backup was being
	prepared), nothing else is written to the receiver. Source from a memory location ("memorie"): its partition mounted read-only
	for the duration of the entire import, then unmounted."""
	mem = sursa.get("memorie") if isinstance(sursa, dict) else None
	with _InLucru(), _LocMontat(mem if isinstance(mem, dict) else None) as montat:
		try:
			if not montat:
				return {"ok": False, "mesaje": [_("Importul nu a pornit: %s.") % (_("dosarul nu mai există: %s")
					% sursa.get("cale", ""))]}
			dosar, motiv = pregateste(sursa, dest_tmp, cu_acces=bool(alegeri.get("acces")))
			if dosar is None:
				return {"ok": False, "mesaje": [_("Importul nu a pornit: %s.") % motiv]}
			if anulat is not None and anulat.is_set():
				return {"ok": False, "anulat": True, "mesaje": [_("Importul s-a oprit înainte să schimbe ceva.")]}
			adaugate, inlocuite = [], []
			if sursa.get("fel") == "retea" and alegeri.get("canale"):
				# the list of a receiver of the home is added to what the person has on this computer
				from Components import HdsCanaleRetea
				adaugate, inlocuite = HdsCanaleRetea.pastreaza_ale_omului(dosar, dest, sursa["receptor"])
			rez = importa(dosar, alegeri, dest=dest, text_setari=text_setari, sursa=sursa, context=context,
				dest_picon=dest_picon, catalog=catalog,
				radacina_pregatita=os.path.join(dosar, "extra") if sursa.get("fel") == "arhiva" else None,
				rad_sistem=rad_sistem, opkg=opkg)
			if (adaugate or inlocuite) and rez.get("canale"):
				rez["adaugate"], rez["inlocuite"] = adaugate, inlocuite
				rez["mesaje"].append(HdsCanaleRetea.text_adaugate(adaugate, inlocuite))
			return rez
		finally:
			curata_tmp(dest_tmp)


def context_import(alegeri):
	"""On the enigma2 thread, before the import thread: what cannot be read from another thread (config tree:
	allowed values of safe settings and video modes declared by the TV)."""
	context = {}
	if alegeri.get("tunere"):
		try:
			from Components.NimManager import nimmanager
			context["radacini_satelit"] = tuple(t.slot for t in nimmanager.nim_slots
				if t.isCompatible("DVB-S") and getattr(t, "fbc_role", 0) in (0, 1))
			context["legate_fbc"] = tuple(t.slot for t in nimmanager.nim_slots
				if t.isCompatible("DVB-S") and getattr(t, "fbc_role", 0) == 2)
		except Exception as eroare:
			_jurnal("topologia tunerelor: %s" % eroare.__class__.__name__)
	if alegeri.get("generale"):
		try:
			context["setari"] = _extra().context_setari()
		except Exception as eroare:
			_jurnal("setările sigure: %s" % eroare.__class__.__name__)
			context["setari"] = {}
	return context


def incheie_importul(rez, eroare=None, reincarca=None, incarca=None, dest=CALE_ETC, dupa=None, aplica_retea=None,
		alege_modul=None):
	"""On thread enigma2, at the end of the import thread: channel list reload (if channels were written) and timers
	(incarca_temporizatoarele, if timers.xml was written), then network from copy, if any (Components/HdsImportRetea.apply,
	with rollback to the previous one if it fails; takes up to a minute), then the access module selected in the
	copy, if any (alege_modul_de_acces, Components/HdsModuleAcces.Operation), and only then the lock released,
	result remembered for screen and web and after(result). Returns the result (without network and without
	module to select: the final one)."""
	if not isinstance(rez, dict):
		rez = {"ok": False, "mesaje": [_("Importul s-a oprit: %s.") % (eroare or _("eroare necunoscută"))]}
	if rez.get("canale") and not rez.get("reincarcat"):
		servicii = rez.get("_servicii_inlocuite") or ()
		if reincarca is None:
			reincarca = (lambda: reincarca_canale(servicii)) if servicii else reincarca_canale
		if not _aplica_baza_vie(rez, reincarca):
			# No success callback that would save or reboot with the old database.
			elibereaza(rez)
			if dupa is not None:
				dupa(rez)
			return rez
	rez.pop("_servicii_inlocuite", None)
	if rez.get("temporizatoare"):
		try:
			n = (incarca or incarca_temporizatoarele)(os.path.join(dest, "timers.xml"))
			rez["temporizatoare_noi"] = n
			_jurnal("înregistrări programate adăugate în listă: %d" % n)
		except Exception as e:
			_jurnal("înregistrările programate: %s" % e)
	plan = rez.pop("_retea", None)
	modul = rez.pop("_acces_alege", None)

	def gata_tot(r):
		elibereaza(r)
		if dupa is not None:
			dupa(r)

	def final(r):
		if modul:
			alege_modul_de_acces(modul, r, gata_tot, alege_modul)
		else:
			gata_tot(r)

	if not plan:
		final(rez)
		return rez

	def gata_retea(stare):
		rez["retea"] = stare
		rez.setdefault("mesaje", []).extend(stare.get("mesaje") or [])
		if stare.get("adus"):
			rez["ok"] = True
		final(rez)

	try:
		if aplica_retea is None:
			from Components.HdsImportRetea import aplica as aplica_retea
		aplica_retea(plan, gata_retea)
	except Exception as e:
		_jurnal("rețeaua: %s" % e.__class__.__name__)
		gata_retea({"adus": False, "mesaje": [_("Rețeaua din copie nu s-a aplicat; a rămas cea de dinainte.")]})
	return rez


def alege_modul_de_acces(modul, rez, gata, alege_modul=None):
	"""On the enigma2 thread: the module chosen in the backup ({"fel", "sufix", "nume", "reporneste"}, HdsImportExtra.modul_de_ales)
	chosen and started here as from the modules screen (Components/HdsModuleAcces.Operatie: stops the current module, changes
	the link, starts the new module; "reporneste" when it was already the chosen one, because its files have changed),
	then gata(rez), only once. `alege_modul(modul, la_final)` only for testing."""
	terminat = []
	mesaje = rez.setdefault("mesaje", [])

	def la_final(rezultat):
		if terminat:
			return
		terminat.append(True)
		if (rezultat or {}).get("ok"):
			mesaje.append(_("Modulul ales în imaginea veche, %s, e ales și aici și pornit.") % modul.get("nume", ""))
			rez.setdefault("acces", {})["ales"] = modul.get("nume", "")
		else:
			mesaje.append(_("Modulul %s nu a pornit acum; îl pornești din Meniu, Acces condiționat, Module de acces "
				"condiționat.") % modul.get("nume", ""))
		gata(rez)

	try:
		if alege_modul is None:
			from Components import HdsModuleAcces

			def alege_modul(m, la_final):
				o = HdsModuleAcces.Operatie("reporneste" if m.get("reporneste") else "alege", m["fel"], m["sufix"],
					la_final=la_final)
				o.porneste()   # kept alive by HdsModuleAcces while working (_curenta, the current script)
		alege_modul(modul, la_final)
	except Exception as e:
		_jurnal("alegerea modulului: %s" % e.__class__.__name__)
		la_final({"ok": False})


# ---------------------------------------------------------------- common state (TV and web)

_STARE = {"surse": None, "cand": 0, "cauta": False, "ocupat": False, "ultimul": None, "in_lucru": 0, "necitite": []}
_ZAVOR = threading.Lock()
_ZAVOR_TMP = threading.Lock()    # the /tmp/hds-import folder: which preparation takes it
_GENERATIE = [0]                 # number of the last started preparation
_VII = []    # search and import in progress: The Job (with its eTimer) kept alive until the end


def stare():
	return _STARE


def ocupat():
	"""A reserved import or an import thread that is still working."""
	return bool(_STARE["ocupat"] or _STARE.get("in_lucru"))


def ocupa():
	"""True if the import was reserved for the caller; False if one is already running or if a thread of an
	older import is still working (e.g., the screen closed during preparation)."""
	with _ZAVOR:
		if _STARE["ocupat"] or _STARE.get("in_lucru"):
			return False
		_STARE["ocupat"] = True
		return True


def elibereaza(rezultat=None):
	with _ZAVOR:
		_STARE["ocupat"] = False
		if rezultat is not None:
			_STARE["ultimul"] = rezultat


def alegeri_efective(alegeri, sursa):
	"""Import choices, excluding those the source cannot provide."""
	rez = dict((cheie, bool(alegeri.get(cheie)) and bool(sursa and sursa.get(camp))) for cheie, camp in ALEGERI)
	if rez.get("tunere") and isinstance(alegeri.get("tunere"), (list, tuple, set)):
		rez["tunere"] = sorted(_sloturi_alese(alegeri["tunere"]), key=int)
	return rez


def sursa_dupa_id(id_sursa, surse=None):
	for s in (surse if surse is not None else (_STARE["surse"] or [])):
		if s["id"] == id_sursa:
			return s
	return None


class Lucrare(object):
	"""function() on a separate thread; la_sfarsit(rezultat, eroare) on the enigma2 thread, checked by an eTimer at 100 ms. The
	object must be kept alive by the caller until the end (otherwise the eTimer is garbage collected)."""

	def __init__(self, functie, la_sfarsit, interval_ms=100):
		from enigma import eTimer
		self._rez = {}
		self._la_sfarsit = la_sfarsit
		self._ceas = eTimer()
		try:
			self._legatura = self._ceas.timeout.connect(self._verifica)
		except AttributeError:
			self._ceas.callback.append(self._verifica)
		try:
			fir = threading.Thread(target=self._ruleaza, args=(functie,), name="HdsImportSurse")
			fir.daemon = True
			fir.start()
		except (RuntimeError, OSError, MemoryError):
			# Keep the same finalization path, after the constructor returns. The
			# caller can release its state; the work does not move to the interface thread.
			self._rez = {"gata": True, "e": _("Nu sunt resurse libere pentru această operație. Încearcă din nou după încheierea operațiilor în curs.")}
		self._ceas.start(interval_ms, False)

	def _ruleaza(self, functie):
		try:
			self._rez["r"] = functie()
		except Exception as eroare:
			self._rez["e"] = str(eroare)
		self._rez["gata"] = True

	def _verifica(self):
		if not self._rez.get("gata"):
			return
		self._ceas.stop()
		la_sfarsit, self._la_sfarsit = self._la_sfarsit, None
		if la_sfarsit is not None:
			la_sfarsit(self._rez.get("r"), self._rez.get("e"))

	def opreste(self):
		"""The result is no longer desired (screen closed); the thread finishes its work on its own."""
		self._la_sfarsit = None
		self._ceas.stop()


def porneste_cautarea(la_sfarsit=None):
	"""Starts searching for sources (if one is not already running) and keeps the result in the common state; la_sfarsit(surse)
	is called on the enigma2 thread. Returns the Job, or None if a search is already running."""
	with _ZAVOR:
		if _STARE["cauta"]:
			return None
		_STARE["cauta"] = True

	lucrare = []
	terminat = []

	del _NECITITE[:]

	def _gata(surse, eroare):
		if eroare:
			_jurnal("căutarea surselor: %s" % eroare)
		_STARE.update(surse=surse or [], cand=time.time(), cauta=False, necitite=list(_NECITITE))
		terminat.append(True)
		for l in lucrare:
			if l in _VII:
				_VII.remove(l)
		if la_sfarsit is not None:
			la_sfarsit(_STARE["surse"])

	try:
		l = Lucrare(cauta_surse, _gata)
	except Exception:
		_STARE["cauta"] = False
		raise
	if not terminat:
		lucrare.append(l)
		_VII.append(l)
	return l


def porneste_importul(sursa, alegeri, la_sfarsit=None, anulat=None):
	"""On the enigma2 thread: reserves the import (None if one is already running), gets the current settings text (text_setari_acum),
	starts pregateste_si_importa on its own thread; at the end, still on the enigma2 thread, incheie_importul (channel list,
	lock) and la_sfarsit(rezultat). The Job stays in _VII until the end, so a screen closed in the meantime does not leave
	the lock taken nor half-written files: the lock is released only when the thread has finished."""
	if not ocupa():
		return None
	lucrare = []
	terminat = []

	def _gata(rez, eroare):
		terminat.append(True)
		for l in lucrare:
			if l in _VII:
				_VII.remove(l)

		def dupa(rezultat):
			if la_sfarsit is not None:
				la_sfarsit(rezultat)
		incheie_importul(rez, eroare, dupa=dupa)

	try:
		text = text_setari_acum()
		context = context_import(alegeri)
		l = Lucrare(lambda: pregateste_si_importa(sursa, alegeri, text, anulat, context=context), _gata)
	except Exception as eroare:
		elibereaza({"ok": False, "mesaje": [_("Importul nu a pornit: %s.") % eroare]})
		raise
	if not terminat:
		lucrare.append(l)
		_VII.append(l)
	return l
