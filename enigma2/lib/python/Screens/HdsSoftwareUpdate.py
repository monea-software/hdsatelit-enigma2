# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsSoftwareUpdate.py — Image update HDSatelit directly from the interface, without external
# tricks (stick + Maintenance Mode remains only a safety net, not the normal path). Own
# 100% code, written from scratch.
#
# NAME: "Hds" at the beginning, NOT just "SoftwareUpdate" — found in emulator: skin.xml ALREADY
# has a `<screen name="SoftwareUpdate">` for the screen with the same name of other images (opkg PACKAGE update from
# feed, a DIFFERENT function from this). Enigma2 searches for the
# skin BY CLASS NAME, in skin.xml BEFORE trying the `skin` attribute from the Python class
# (skin.py, readSkin()) — with the old name, the screen would have opened with the WRONG skin
# (widgets feedstatus_*/package_*/activity/traffic_*, nothing that the code below uses),
# confirmed with the emulator log: "warning, skin is missing element detail/list". With the
# new name, without any collision, the skin from the class is used correctly (below).
#
# THE MECHANISM, from DIRECT research on the common machine layer
# (meta-dinobot/u57), valid identically for any DISTRO, therefore also for HDSatelit:
#   - an update package is a structure e2/update/kernel.bin + e2/update/rootfs.tar.bz2,
#     with a e2/update/imageversion file (A SINGLE ROW with image name/version, written
#     by dinobot-emmc-multiboot_image.bbclass image class — not "key=value" keys).
#   - The `ofgwrite` utility (already in the image, GPL-2.0, see hdsatelit-base.bb) writes the
#     kernel and rootfs to flash, with AUTOMATIC RECOGNITION of target devices in /proc/cmdline
#     — verified on the physical receiver (Amiko Viper 4K V20, u57): "Found
#     cmdLine kernel device: /dev/mmcblk0p9", "...rootfs device: /dev/mmcblk0p10". We do
#     NOT need to guess/hardcode device names — this is why the code below does NOT use "boxbranding"
#     (the module exists only as an optional attempt, without effect, elsewhere in our code
#     — the boxbranding package is not even in the RDEPENDS of the HDSatelit image; and
#     the "/etc/image-version" own HDSatelit, written by Makefile.am, does NOT have
#     the device keys — those only came from the image file before the first flash).
#   - Model guard (Components/HdsPazaModel.py): a package is verified and written only if it has
#     e2/update/hdsatelit-model (the marker placed during build), the marker matches the receiver
#     fingerprint (chip, deviceinfo header, partitions, board type from driver and label), and the SHA-256 sums
#     of kernel.bin and rootfs.tar.bz2 are those in the marker. The fingerprint is read once per scan,
#     for all packages in the list. The marker is not signed: the guard is against mistakes (a zip for another
#     receiver, a corrupted package), not against someone creating a fake marker.
#   - Clean folder: ofgwrite takes from a folder any file that looks like a kernel ("kernel" and ".bin" in the name,
#     uImage) or a system (rootfs.*, any *.tar.xz), and the last one found wins (find_image_files). That is why both
#     the package from the zip and the one from the e2/update folder on the stick are first copied to the
#     clean folder .hds-actualizare-extrasa/e2/update, only with the four package names; sums, simulation, and writing
#     are done only on that folder, and the simulation output must name exactly kernel.bin and rootfs.tar.bz2 from it.
#     Copying and sums run on a separate thread (HdsPazaModel.LucrareFundal), the result is collected with a eTimer;
#     just before writing, the marker, fingerprint, and files (size, time) are verified again to ensure they haven't
#     changed since the sums.
#   - Questions and refusals have their own window (Screens/HdsPazaModel.py): the skin message window
#     HDSatelit only has room for three rows.
#
# ATTENTION, found with direct proof: the output
# of `ofgwrite -n` (simulation, does NOT write anything — verified with unchanged uptime/PID/mtime/dmesg)
# still writes "Successfully flashed rootfs!"/"...kernel!" just like a REAL write — DECEPTIVE text.
# The code below does NOT show the user any success message based on that text: it only
# verifies, with its own logic, that the package was RECOGNIZED (kernel + rootfs + devices found,
# without "error"), shows the raw output to the user, honestly, and only then lets them decide
# separately, with a second explicit warning, if they proceed to the real write.
#
# The real write uses "init 4" before ofgwrite (tested procedure), NOT the "-f" flag
# of ofgwrite. "init 4" stops Enigma2 (and the entire 3 runlevel) — including the Python
# process running this screen — so the init-4+ofgwrite sequence cannot run as a normal,
# synchronous function in this process: it is started as a DETACHED shell command, in a
# new session, which survives the death of Enigma2 (init stops the entire process group
# of enigma2.sh). Its output is written to a log file on the SAME mounted medium
# (not in /tmp, which may not survive a real root write), for later control.
#
# TESTING: first emulator (ruleaza.sh) — the entire flow (scan, list, confirmation, simulation,
# reading the output), without any real write possible there (the ofgwrite binary does not exist in
# the emulator's x86 container — expected behavior, handled clearly in the interface, no crash). Tests
# on the physical receiver are done STRICTLY with the simulation ("-n"), never with the real write.

# GUARD: before unpacking and before each ofgwrite it is verified, with
# Tools/MediuImagine.py, that the files are on a USB stick (or in RAM). Once, an ofgwrite -r with the
# image in /root (on mmcblk0p10, the very root being overwritten) left the receiver without a
# system. Also there, the stick name (MediuImagine.pregatesteNumeStick): ofgwrite without the quote patch empties the root
# when the stick mount point has spaces; the mount moves itself to a folder without spaces, without any question.
# Only if the move fails, the package is not written and the user finds out what name to give the stick.
#
# Stick set by kernel to read-only after an error: the clean folder cannot be created on it, but the archive is read. With the fewest
# steps for the user: first another USB disk that the guard above accepts, on which one can write and which has space (the clean folder,
# settings copy, and log go there, without any question). The disk from which the image runs (first Viper 4K booted from an external
# disk) does not enter: it is the very root device, which ofgwrite overwrites, and the guard refuses it. Without another disk: a
# "Repair" row first in the list, with the same task as in Screens/HdsLocInregistrari.py, a single OK, then the list is read again.

import glob
import os
import posixpath
import re
import shlex
import shutil
import subprocess
import time
import zipfile
from collections import OrderedDict
from threading import RLock

from .Screen import Screen
from Components.ActionMap import ActionMap
from Components.MenuList import MenuList
from Components.Label import Label
from Components.Button import Button
from Components.ScrollLabel import ScrollLabel
from Components.Console import Console
from Components.Harddisk import harddiskmanager

from Screens.MessageBox import MessageBox
from Tools.MediuImagine import verificaMediuScriere, pregatesteNumeStick, versiuneUsb, REFUZ_INTERN, REFUZ_LIPSA, REFUZ_SPATII
try:
	# ASF0312A: the refusal text on the stick (the kexec location on the stick); a MediuImagine without them (old tests) leaves the text as it was
	from Tools.MediuImagine import dispozitivUsb, locKexecStick
except ImportError:
	def dispozitivUsb(_dispozitiv, *_a, **_k):
		return False

	def locKexecStick(*_a, **_k):
		return ""
from Components import HdsPazaModel


_proprietarActualizare = None
_rezervareOnline = None
_eliberariActualizare = []  # Screen.doClose clears __dict__; the clock must live even after the TV is turned off


def rezervaActualizarea(proprietar):
	"""A single check/installation from the stick, from TV or web, on the enigma2 thread.
	The existing busy state also stops starting an image from the internet."""
	global _proprietarActualizare, _rezervareOnline
	if _proprietarActualizare is proprietar:
		return True
	if _proprietarActualizare is not None:
		return False
	from Components.HdsImagineOnline import imagine_online
	if imagine_online.ocupat():
		return False
	_rezervareOnline = (imagine_online, imagine_online.faza, imagine_online.pas, imagine_online.mesaj)
	imagine_online.faza = "stick"
	imagine_online.pas = _("Este în curs o verificare sau o instalare de pe stick. Termină ori renunță la ea înainte de altă actualizare.")
	_proprietarActualizare = proprietar
	return True


def elibereazaActualizarea(proprietar):
	global _proprietarActualizare, _rezervareOnline
	if _proprietarActualizare is not proprietar:
		return
	if _rezervareOnline is not None:
		i, faza, pas, mesaj = _rezervareOnline
		if i.faza == "stick":
			i.faza, i.pas, i.mesaj = faza, pas, mesaj
	_proprietarActualizare = _rezervareOnline = None


def textActualizareOcupata():
	return _("Este în curs altă verificare sau instalare. Termină ori renunță la ea, apoi încearcă din nou.")


def elibereazaDupaLucrare(proprietar, lucrare):
	"""A cancelled thread may still close the last file; the next check waits for its end."""
	if _proprietarActualizare is not proprietar:
		return

	def elibereaza():
		elibereazaActualizarea(proprietar)
		callback = getattr(proprietar, "_actualizareEliberata", None)
		if callback is not None:
			callback()

	if lucrare is None or getattr(lucrare, "_rez", {}).get("gata"):
		elibereaza()
		return
	from enigma import eTimer
	ceas = eTimer()

	def gata():
		if lucrare._rez.get("gata"):
			ceas.stop()
			if pastrata in _eliberariActualizare:
				_eliberariActualizare.remove(pastrata)
			proprietar._eliberareActualizare = None
			elibereaza()

	try:
		legatura = ceas.timeout.connect(gata)
	except AttributeError:
		ceas.callback.append(gata)
		legatura = None
	pastrata = (ceas, legatura)
	_eliberariActualizare.append(pastrata)
	proprietar._eliberareActualizare = pastrata
	ceas.start(100, False)


NUME_KERNEL = "kernel.bin"
NUME_KERNEL_VUPLUS = HdsPazaModel.NUME_NUCLEU_VUPLUS  # Vu+ 4K archives (vuplus/<model>/), see _packageRoot
# Zgemma family archives H9 (h9se/, h9combo/, h9combose/: kernel in uImage, like the manufacturer's recovery menu; PUB0512C,
# 05.12.2026): accepted only when the folder also has our marker, so that other teams' archives remain untouched
NUME_KERNEL_UIMAGE = "uImage"
NUME_ROOTFS = "rootfs.tar.bz2"
NUME_VERSIUNE = "imageversion"
NUME_MARCAJ = HdsPazaModel.NUME_MARCAJ  # the receiver sign for which the package is intended
SUBCALE_UPDATE = ("e2", "update")  # standard .zip archive
# structure is searched in the disk root and in these folders, like other OE-Alliance images (dosareArhive)
DOSARE_ARHIVE = ("images", "downloaded_images", "imagebackups", "backup", "backups")
FOLDER_DEZARHIVARE = ".hds-actualizare-extrasa"  # the clean folder, on the same medium
NUME_PACHET = (NUME_KERNEL, NUME_ROOTFS, NUME_VERSIUNE, NUME_MARCAJ)
BLOC_COPIE = 1024 * 1024
BLOC_SINCRONIZARE = 8 * 1024 * 1024  # fsync at so many bytes written in the clean folder (see _copy) the
# simulation (ofgwrite -n) usually takes 10-20 s; after that it stops itself, with a message (it doesn't write anything, so it can stop)
LIMITA_SIMULARE_S = 120
CALE_OFGWRITE = "/usr/bin/ofgwrite"
CALE_CMDLINE = "/proc/cmdline"
CALE_ENIGMA2_ETC = "/etc/enigma2"
PREFIX_FOLDER_BACKUP = "hds-backup-setari-"

# V20 has a single kernel + system pair on eMMC (p9, p10). For
# multi-boot with linuxrootfsN we use -mN and verify the destinations against
# kernel= and root=. Without -m, the GPT scan can lose the kernel. An empty
# subfolder would mean deleting the entire userdata partition. Only
# the slot booted from memory is written, after testing the same package.
# Before writing, a copy of the user's data is made on the image medium, a flat folder
# hds-backup-setari-AAAALLZZ_HHMMSS/ with:
#   - the channel and timer files below and all userbouquet.*;
#   - settings from config.pickle() (the tree that enigma2 would write to output; the file on disk is written
#     non-atomically by saveToFile), without CHEI_SCOASE_DIN_COPIE;
#   - image data: hds_* files (channel data, channel database) and hdsatelit/ folder (track choices, startup
#     screen); without symbolic links and without temporary .nou / .nou.<nr> files. A file that exists and could
# not be copied, lack of space or an invalid lamedb (written just then by lib/dvb/db.cpp, also non-atomically;
# it retries once after PAUZA_RELUARE_LAMEDB) = failed copy: the write does not start without the question "Continue
# without copy?", with "No" chosen. HdsImportSetari calls the same function, with date_hds=False (only what the
# import overwrites, without hdsatelit/ on eMMC). The flat folder is not put back by itself: the files are taken from
# there manually.
FISIERE_SETARI_SIMPLE = ("lamedb", "lamedb5", "bouquets.tv", "bouquets.radio", "timers.xml", "autotimer.xml")
NUME_SETARI = "settings"
PREFIX_DATE_HDS = "hds_"
DOSAR_DATE_HDS = "hdsatelit"
# the web interface token is only for this receiver; debugging turned on would fill the disk with the log at startup
CHEI_SCOASE_DIN_COPIE = ("config.plugins.hdswebcontrol.token", "config.crash.enabledebug")
ANTET_LAMEDB = "eDVB services /4/"
PAUZA_RELUARE_LAMEDB = 2
REZERVA_SPATIU_COPIE = 1024 * 1024


def _hdsAfisajActualizare(pornita):
	"""The front display shows "UPD" while ofgwrite (Components/HdsAfisaj.py) is writing. Do not discard."""
	try:
		from Components import HdsAfisaj
		HdsAfisaj.actualizare(pornita)
	except Exception:
		pass


def _esteTemporar(nume):
	"""Files written halfway by atomic writers (.nou, .nou.<nr>, .bak.nou) do not enter the copy."""
	if nume.endswith(".nou"):
		return True
	baza, _punct, coada = nume.rpartition(".")
	return bool(baza) and coada.isdigit() and baza.endswith(".nou")


def _lamedbValid(cale):
	"""The first row is the 4 format header, and the transponders and services sections are closed with an "end"
	row each (lib/dvb/db.cpp, saveServicelist)."""
	try:
		with open(cale, "r", encoding="utf-8", errors="replace") as f:
			if f.readline().rstrip("\r\n") != ANTET_LAMEDB:
				return False
			capete = 0
			for rand in f:
				if rand.rstrip("\r\n") == "end":
					capete += 1
			return capete >= 2
	except OSError:
		return False


def _faraCheiScoase(text):
	""""key=value" rows without CHEI_SCOASE_DIN_COPIE; the rest unchanged."""
	randuri = []
	for rand in text.splitlines():
		cheie = rand.split("=", 1)[0].strip()
		if cheie in CHEI_SCOASE_DIN_COPIE:
			continue
		randuri.append(rand)
	return "\n".join(randuri) + ("\n" if randuri else "")


def _textSetari():
	"""settings for copy: config.pickle() on the enigma2 thread, otherwise the file on disk; None if neither
	exists. Returns the entire text, with keys removed only at write time."""
	try:
		from Components.config import config
		text = config.pickle()
		if text:
			return text
	except Exception:
		pass
	cale = os.path.join(CALE_ENIGMA2_ETC, NUME_SETARI)
	if not os.path.isfile(cale):
		return None
	with open(cale, "r", encoding="utf-8", errors="surrogateescape") as f:
		return f.read()


def _scrieTextSetari(cale, text):
	try:
		date = text.encode("utf-8", "surrogateescape")
	except UnicodeEncodeError:
		date = text.encode("utf-8", "replace")
	with open(cale, "wb") as f:
		f.write(date)
		f.flush()
		os.fsync(f.fileno())


def _fisiereDeCopiat(date_hds):
	"""[(cale_sursa, nume_relativ)]: only regular files, no symbolic links."""
	perechi = []
	for nume in FISIERE_SETARI_SIMPLE:
		perechi.append((os.path.join(CALE_ENIGMA2_ETC, nume), nume))
	for cale in sorted(glob.glob(os.path.join(CALE_ENIGMA2_ETC, "userbouquet.*"))):
		perechi.append((cale, os.path.basename(cale)))
	if date_hds:
		for cale in sorted(glob.glob(os.path.join(CALE_ENIGMA2_ETC, PREFIX_DATE_HDS + "*"))):
			perechi.append((cale, os.path.basename(cale)))
		dosar = os.path.join(CALE_ENIGMA2_ETC, DOSAR_DATE_HDS)
		if os.path.isdir(dosar) and not os.path.islink(dosar):
			for radacina, dosare, fisiere in os.walk(dosar):
				dosare[:] = sorted(d for d in dosare if not os.path.islink(os.path.join(radacina, d)))
				for nume in sorted(fisiere):
					cale = os.path.join(radacina, nume)
					perechi.append((cale, os.path.relpath(cale, CALE_ENIGMA2_ETC)))
	rezultat = []
	for cale, nume in perechi:
		if os.path.islink(cale) or not os.path.isfile(cale) or _esteTemporar(os.path.basename(cale)):
			continue
		rezultat.append((cale, nume))
	return rezultat


def _bazaCanalelor(cerere):
	"""Channel database (Components/HdsCulegereCanale.py) before copy ("copy": written now, if something changed,
	to be included in the copy) and before flash ("flash": no write until the interface restarts). Do not discard."""
	try:
		from Components import HdsCulegereCanale
		if cerere == "copie":
			HdsCulegereCanale.inainte_de_copie()
		else:
			HdsCulegereCanale.opreste_scrierile()
	except Exception as eroare:
		print("[HdsSoftwareUpdate] baza canalelor (%s): %s" % (cerere, eroare))


def _copieCompleta(mountpoint, copie=None):
	"""Settings copy (Components/HdsCopieSetari) just before installation, like the online image: the first boot of the new image
	puts the last copy from the stick. Without it, it would put an older one and what the user added since then (internet TV
	accounts, Favorites, plugin settings) would be lost. Returns None or the error text."""
	try:
		from Components import HdsCopieSetari
		# 0.7.4: plugins installed from files, which are not in feeds, enter the copy with their rebuilt package, like the online
		# image; only when the copy module knows the parameter (HdsCopieSetari.FA_COPIA_REFACE_PACHETE)
		kw = {"reface_pachete": True} if getattr(HdsCopieSetari, "FA_COPIA_REFACE_PACHETE", False) else {}
		rez = HdsCopieSetari.fa_copia(mountpoint, HdsCopieSetari.text_setari_acum(), fel="automata", **kw)
	except Exception as eroare:
		return str(eroare) or eroare.__class__.__name__
	if rez.get("ok") and rez.get("cale"):
		# with the restoration rules (like the online image): a copy that the first boot would refuse is a failed copy, and the
		# user is asked before losing anything
		try:
			eroare = HdsCopieSetari.verifica_punerea(rez["cale"])
			if not eroare and copie is not None:
				copie.append(rez["cale"])
			return eroare
		except Exception as eroare:
			return str(eroare) or eroare.__class__.__name__
	return " ".join(rez.get("mesaje") or []) or "?"


def _verificaCopieVuplus(cale, punct):
	try:
		from Components import HdsCopieSetari
		return bool(cale) and os.path.realpath(cale).startswith(os.path.realpath(punct).rstrip("/") + "/") and \
			not HdsCopieSetari.verifica_copia(cale) and not HdsCopieSetari.verifica_punerea(cale)
	except (OSError, ValueError, TypeError):
		return False


def _creeazaBackupSetari(mountpoint, date_hds=True):
	"""The copy from the header above, in a new folder on the given medium. Never discard; returns
	(dosar_sau_None, lista_fisierelor_copiate, eroare_sau_None). An error means an incomplete copy."""
	folder = os.path.join(mountpoint, PREFIX_FOLDER_BACKUP + time.strftime("%Y%m%d_%H%M%S"))
	copiate = []
	try:
		de_copiat = _fisiereDeCopiat(date_hds)
		text_setari = _textSetari()
	except (OSError, ValueError) as eroare:
		return None, copiate, str(eroare)
	necesar = REZERVA_SPATIU_COPIE + len(text_setari or "")
	for cale, _nume in de_copiat:
		try:
			necesar += os.path.getsize(cale)
		except OSError:
			pass
	if not _spatiuSuficient(mountpoint, necesar):
		return None, copiate, _("spațiu insuficient pe %s") % mountpoint
	try:
		os.makedirs(folder, exist_ok=True)
	except OSError as eroare:
		return None, copiate, str(eroare)
	necopiate = []
	for cale, nume in de_copiat:
		tinta = os.path.join(folder, nume)
		try:
			os.makedirs(os.path.dirname(tinta), exist_ok=True)
			shutil.copy2(cale, tinta)
			copiate.append(nume)
		except OSError:
			necopiate.append(nume)
	if text_setari is not None:
		try:
			_scrieTextSetari(os.path.join(folder, NUME_SETARI), _faraCheiScoase(text_setari))
			copiate.append(NUME_SETARI)
		except OSError:
			necopiate.append(NUME_SETARI)
	if "lamedb" in copiate and not _lamedbValid(os.path.join(folder, "lamedb")):
		time.sleep(PAUZA_RELUARE_LAMEDB)
		try:
			shutil.copy2(os.path.join(CALE_ENIGMA2_ETC, "lamedb"), os.path.join(folder, "lamedb"))
		except OSError:
			pass
		if not _lamedbValid(os.path.join(folder, "lamedb")):
			return folder, copiate, _("lista de canale (lamedb) nu e întreagă")
	if necopiate:
		return folder, copiate, _("%d fișiere nu s-au putut copia (%s)") % (len(necopiate), ", ".join(necopiate[:5]))
	return folder, copiate, None


# ---------------------------------------------------------------- package discovery

def _discuriMontate():
	"""Real mounted disks (HDD/USB), just like SwapManager.py — nothing invented here."""
	rezultat = []
	for partitie in harddiskmanager.getMountedPartitions():
		if partitie.mountpoint and partitie.mountpoint not in ("/", "/boot") and os.path.isdir(partitie.mountpoint):
			rezultat.append(partitie)
	return rezultat


def numeDinVersiune(continut):
	"""The image name from the text of an imageversion file, or None. Ours is a SINGLE row with the name/version (see
	the research in the file header) and remains as is. Copies made with the OE-Alliance image copy tool (Screens/ImageBackup.py)
	have the ini form: "[Image Version]", then distro=, displaydistro=, imageversion=7.6. (and below "[Enigma2
	Settings]"); there the name is "displaydistro imageversion" (or distro), taken only from the first section. Until
	0.8.0 the "New image from stick" list shows "[Image Version]" instead of the name for all these copies (TODO
	23.11 23:04, AS154, 653874 assistance, tamiciav7, SF8008 0.7.8)."""
	chei = {}
	for linie in (continut or "").splitlines():
		linie = linie.strip()
		if not linie:
			continue
		if linie.startswith("[") and linie.endswith("]"):
			if chei:
				break  # the next section (settings) is no longer the image name
			continue
		cheie, egal, valoare = linie.partition("=")
		if not egal:
			if chei:
				continue
			return linie
		chei.setdefault(cheie.strip().lower(), valoare.strip().strip("'\"").strip())
	if not chei:
		return None
	nume = chei.get("displaydistro") or chei.get("distro") or ""
	versiune = (chei.get("imageversion") or chei.get("imgversion") or "").rstrip(".")
	return ("%s %s" % (nume, versiune)).strip() or None


def _primaLinie(cale):
	"""The image name from e2/update/imageversion (numeDinVersiune), or None."""
	try:
		with open(cale, "r", encoding="utf-8", errors="replace") as f:
			return numeDinVersiune(f.read(HdsPazaModel.MARIME_MAXIMA_TEXT))
	except OSError:
		pass
	return None


def _textMarcaj(cale):
	"""The model marker text (at most HdsPazaModel.MARIME_MAXIMA_TEXT bytes), or None if missing."""
	try:
		if os.path.getsize(cale) > HdsPazaModel.MARIME_MAXIMA_TEXT:
			return ""
		with open(cale, "rb") as f:
			return f.read().decode("utf-8", "replace")
	except OSError:
		return None


def _candidatDinFolder(disc):
	"""None if <disk>/e2/update does not have the complete structure; otherwise a dict with the details. "cale_finala" (the clean
	folder) is ready only after copying."""
	cale_update = os.path.join(disc.mountpoint, *SUBCALE_UPDATE)
	cale_kernel = os.path.join(cale_update, NUME_KERNEL)
	cale_rootfs = os.path.join(cale_update, NUME_ROOTFS)
	if os.path.isfile(cale_kernel) and os.path.isfile(cale_rootfs):
		return {
			"tip": "folder",
			"disc": disc,
			"cale_update": cale_update,
			"cale_finala": None,
			"cale_zip": None,
			"versiune": _primaLinie(os.path.join(cale_update, NUME_VERSIUNE)),
			"marcaj": _textMarcaj(os.path.join(cale_update, NUME_MARCAJ)),
		}
	return None


def _candidatiVuplus(disc):
	rezultat = []
	for punct in dosareArhive(disc.mountpoint):
		rezultat.extend(_candidatiVuplusDin(disc, punct))
	return rezultat


def _candidatiVuplusDin(disc, punct):
	"""Packages unpacked in vuplus/<model>, only real directories and files from the medium."""
	rezultat = []
	radacina = os.path.join(punct, "vuplus")
	if os.path.islink(radacina) or os.path.ismount(radacina):
		return rezultat
	try:
		nume = sorted(os.listdir(radacina))
	except OSError:
		return rezultat
	for model in nume:
		cale = os.path.join(radacina, model)
		if not os.path.isdir(cale) or os.path.islink(cale) or os.path.ismount(cale):
			continue
		fisiere = [os.path.join(cale, n) for n in (NUME_KERNEL_VUPLUS, NUME_ROOTFS, NUME_VERSIUNE, NUME_MARCAJ)]
		if any(os.path.islink(p) for p in fisiere) or not all(os.path.isfile(p) for p in fisiere[:2]):
			continue
		rezultat.append({"tip": "folder", "disc": disc, "cale_update": cale, "cale_finala": None,
			"cale_zip": None, "nucleu_in_zip": NUME_KERNEL_VUPLUS,
			"versiune": _primaLinie(fisiere[2]), "marcaj": _textMarcaj(fisiere[3])})
	return rezultat


def numeNucleu(intrari, radacina):
	"""The kernel name in the `radacina` folder of the archive: kernel.bin, or kernel_auto.bin of Vu+ 4K archives only when
	the folder does not have kernel.bin (a folder with both remains with kernel.bin, as before), or uImage of Zgemma H9
	archives only when the folder has neither kernel.bin nor kernel_auto.bin, but has our marker (NUME_KERNEL_UIMAGE)."""
	if radacina + NUME_KERNEL in intrari:
		return NUME_KERNEL
	if radacina + NUME_KERNEL_VUPLUS not in intrari and radacina + NUME_KERNEL_UIMAGE in intrari and 			radacina + NUME_MARCAJ in intrari:
		return NUME_KERNEL_UIMAGE
	return NUME_KERNEL_VUPLUS


def esteVuplus(c):
	"""The package has the kernel in kernel_auto.bin (Vu+ 4K archives from the site)."""
	return c.get("nucleu_in_zip") == NUME_KERNEL_VUPLUS


REFUZ_COPIE_KEXEC_VECHE = "copie-kexec-veche"


def _copieKexecFaraPornire(c, a=None):
	"""Only explains the lack of proof from the old copy; does not grant installation permission."""
	try:
		m = HdsPazaModel.cheiValori(c.get("marcaj") or "")
		if m.get("copie_completa") != "da" or "backup_boot" in m or not _acelasiModel(c):
			return False
		if not (m.get("machinebuild", "").startswith("vu") and HdsPazaModel.broadcom(m) and not HdsPazaModel.nand(m)):
			return False
		cod, _text, _m = HdsPazaModel.verificaPachetLoc(c.get("marcaj"), a=a)
		if cod != HdsPazaModel.PACHET_BUN:
			return False
		t = tintaScrierii(_citesteCmdline())
		return t["fel"] in ("kexec", "kexec_usb") and t["loc"] in tuple("123456789") and \
			("/" not in t["subdosar"] or t["subdosar"].split("/")[0] == m["machinebuild"][2:])
	except Exception:
		return False


def textCopieKexecVeche():
	return _("Copia completă nu are datele care confirmă pornirea Kexec la crearea ei.") + "\n" + \
		_("Fă o copie nouă din Copia completă a imaginii, apoi alege copia nouă.") + "\n" + \
		_("Nu s-a instalat nimic pe receptor.")


def scurtRefuzPachet(c):
	"""The same short reason for the TV card and the web consumer."""
	cod = (c.get("paza") or (None,))[0]
	if cod == REFUZ_COPIE_KEXEC_VECHE:
		return _("Fă o copie nouă din Copia completă a imaginii")
	return HdsPazaModel.scurtRefuz(cod)


def modelPachetVuplus(c):
	"""The model declared by the manufacturer's installation form, for a package without an HDS marker."""
	if c.get("marcaj") is not None or not esteVuplus(c):
		return ""
	r = HdsPazaModel.citesteReguli() or {}
	model = r.get("machinebuild", "")
	if model not in HdsPazaModel.MODELE_SCRIERE_VUPLUS:
		return ""
	if c.get("radacina_in_zip") == "vuplus/%s/" % model[2:]:
		return model
	cale = c.get("cale_update") or ""
	if os.path.basename(cale.rstrip("/\\")) == model[2:] and \
			os.path.basename(os.path.dirname(cale.rstrip("/\\"))) == "vuplus":
		return model
	return ""


def _scriereVuplusPermisa(c):
	"""The model's own archive, with known sums and plan; no global opening."""
	try:
		if modelPachetVuplus(c):
			HdsPazaModel.tintaVuplus(_citesteCmdline(), HdsPazaModel.citesteReguli())
			return True
		return HdsPazaModel.scriereVuplusPermisa(c.get("marcaj"), _citesteCmdline())
	except Exception as eroare:
		print("[HdsSoftwareUpdate] Kexec backup gate: %s" % eroare.__class__.__name__)
		return False


def _acelasiModel(c):
	"""machinebuild from the package marker is exactly that of the running image (its rules); False at any lack or error."""
	try:
		masina = HdsPazaModel.cheiValori(c.get("marcaj") or "").get("machinebuild") or ""
		return bool(masina) and masina == (HdsPazaModel.citesteReguli() or {}).get("machinebuild")
	except Exception as eroare:
		print("[HdsSoftwareUpdate] modelul pachetului: %s" % eroare)
		return False


def _radacinaPachet(intrari):
	"""The folder in the archive that holds kernel.bin (or kernel_auto.bin, Vu+ 4K archives, or uImage with our marker, Zgemma H9
	archives: numeNucleu) and rootfs.tar.bz2:
	e2/update, like ours, or another folder (other teams' archives, <manufacturer>/<model>/, vuplus/<model>/). None if there
	is none. Written only after simulation."""
	toate = set(intrari)
	sufix = "/".join(SUBCALE_UPDATE) + "/"
	bune = []
	for n in intrari:
		for nucleu in (NUME_KERNEL, NUME_KERNEL_VUPLUS, NUME_KERNEL_UIMAGE):
			if n == nucleu or n.endswith("/" + nucleu):
				radacina = n[: -len(nucleu)]
				if radacina + NUME_ROOTFS in toate and numeNucleu(toate, radacina) == nucleu:
					bune.append(radacina)
	if len(bune) < 2:
		return bune[0] if bune else None
	# archive with multiple models: only this receiver's folder, otherwise it is not guessed
	model = (HdsPazaModel.citesteReguli() or {}).get("machinebuild", "")
	ale_lui = [r for r in bune if model and model in r.split("/")]
	if len(ale_lui) == 1:
		return ale_lui[0]
	ale_noastre = [r for r in bune if r.endswith(sufix)]
	return ale_noastre[0] if len(ale_noastre) == 1 else None


def dosareArhive(punct):
	"""Root and copy folders, including two levels for name and copy date."""
	dosare = [punct]
	def adauga(cale, nivel):
		if not os.path.isdir(cale) or os.path.islink(cale) or os.path.ismount(cale):
			return
		dosare.append(cale)
		if nivel:
			try:
				copii = sorted(os.listdir(cale))
			except OSError:
				return
			for nume in copii:
				adauga(os.path.join(cale, nume), nivel - 1)
	for nume in DOSARE_ARHIVE:
		adauga(os.path.join(punct, nume), 2)
	return dosare


def _candidatiDinZipuri(disc):
	""".zip archives in the disk root and in images/, downloaded_images/, imagebackups/ (dosareArhive) folders that
	contain, anywhere inside, kernel.bin and rootfs.tar.bz2 in the same folder (_packageRoot). Does not unzip now: only
	detects and reads the version. A folder that cannot be read does not hide the others."""
	rezultat = []
	for dosar in dosareArhive(disc.mountpoint):
		try:
			nume_fisiere = os.listdir(dosar)
		except OSError:
			continue
		rezultat.extend(_candidatiDinDosar(disc, dosar, nume_fisiere))
	return rezultat


_cacheZipuri = OrderedDict()
_zavorZipuri = RLock()
_MAX_CACHE_ZIPURI = 128


def _semnZip(cale):
	st = os.stat(cale)
	return (os.path.abspath(cale), st.st_size, st.st_mtime_ns, st.st_dev, st.st_ino, st.st_ctime_ns)


def _metadateZip(cale):
	"""Cache limited by path, size, and mtime; no disk, verdict, or installation status.
	Runs only on the worker. The lock avoids simultaneous reading from TV
	and web. File identity avoids reuse after replacing the stick or archive."""
	with _zavorZipuri:
		semn = _semnZip(cale)
		if semn in _cacheZipuri:
			_cacheZipuri.move_to_end(semn)
			return _cacheZipuri[semn]
		try:
			rezultat = _citesteMetadateZip(cale)
		except zipfile.BadZipFile:
			rezultat = None
		# An archive being copied does not leave an old entry in the cache.
		if _semnZip(cale) != semn:
			return None
		if rezultat is not None:
			# Compressed archive bytes, from the same fingerprint verified by the cache.
			rezultat["marime_arhiva"] = semn[1]
		for vechi in list(_cacheZipuri):
			if vechi[0] == semn[0]:
				del _cacheZipuri[vechi]
		_cacheZipuri[semn] = rezultat
		while len(_cacheZipuri) > _MAX_CACHE_ZIPURI:
			_cacheZipuri.popitem(last=False)
		return rezultat


def _candidatiDinDosar(disc, dosar, nume_fisiere):
	"""Packages from the .zip archives of a single folder (`nume_fisiere`: its content)."""
	rezultat = []
	for nume in sorted(nume_fisiere):
		if not nume.lower().endswith(".zip"):
			continue
		cale_zip = os.path.join(dosar, nume)
		if not os.path.isfile(cale_zip):
			continue
		try:
			metadate = _metadateZip(cale_zip)
			if metadate is not None:
				candidat = dict(metadate)
				candidat["disc"] = disc
				rezultat.append(candidat)
		except Exception as eroare:
			# Access errors are retried at the next scan.
			print("[HdsSoftwareUpdate] %s nu se poate citi: %s" % (nume, eroare))
	return rezultat


def _citesteMetadateZip(cale_zip):
	"""Only structure and small texts; does not read the kernel or rootfs."""
	with zipfile.ZipFile(cale_zip) as z:
		# names with backslash (archives made on Windows) are searched by the form with "/", but are read
		# by their true name
		originale = {}
		for n in z.namelist():
			originale.setdefault(n.replace("\\", "/"), n)
		radacina = _radacinaPachet(list(originale))
		if radacina is None:
			return None
		versiune = None
		nume_versiune = radacina + NUME_VERSIUNE
		if nume_versiune in originale:
			try:
				with z.open(originale[nume_versiune]) as f_versiune:
					continut = f_versiune.read(HdsPazaModel.MARIME_MAXIMA_TEXT).decode("utf-8", "replace")
				versiune = numeDinVersiune(continut)
			except Exception:
				versiune = None
		marcaj = None
		nume_marcaj = radacina + NUME_MARCAJ
		if nume_marcaj in originale:
			# a marker that cannot be read (encrypted, corrupted data) = corrupted marker, only for this zip
			try:
				info = z.getinfo(originale[nume_marcaj])
				if info.file_size > HdsPazaModel.MARIME_MAXIMA_TEXT:
					marcaj = ""
				else:
					marcaj = z.read(info).decode("utf-8", "replace")
			except Exception as eroare:
				print("[HdsSoftwareUpdate] marcajul din %s nu se poate citi: %s" % (os.path.basename(cale_zip), eroare))
				marcaj = ""
		return {
			"tip": "zip",
			"cale_finala": None,  # ready only after unzipping
			"cale_zip": cale_zip,
			"radacina_in_zip": radacina,
			"nucleu_in_zip": numeNucleu(originale, radacina),
			"versiune": versiune,
			"marcaj": marcaj,
		}


def pazaPachet(c, a=None):
	"""(code, text) of the model guard for a found package: its marker against this receiver, without sums. `a`: receiver
	fingerprint read once for the whole list (without it, it is read now). Vu+ archive with unconfirmed model or location: REFUZ_VUPLUS instead
	of the good verdict and the one without a marker (it does not pass even after a
	warning), and instead of another receiver when the marker is of the same model (on a Broadcom booted from another location the strict
	guard also refuses its archive); the other refusals (another model, corrupted marker) remain, so the user finds out the true reason."""
	try:
		cod, text, _marcaj = HdsPazaModel.verificaPachetLoc(c.get("marcaj"), a=a)
	except Exception as eroare:
		print("[HdsSoftwareUpdate] paza de model: %s" % eroare)
		cod, text = HdsPazaModel.REFUZ_NECITIT, HdsPazaModel.textRefuz(HdsPazaModel.REFUZ_NECITIT)
	if esteVuplus(c) and not _scriereVuplusPermisa(c) and \
			(cod in (HdsPazaModel.PACHET_BUN, HdsPazaModel.REFUZ_FARA_MARCAJ) or
			(cod == HdsPazaModel.REFUZ_ALT_RECEPTOR and _acelasiModel(c))):
		if cod == HdsPazaModel.PACHET_BUN and _copieKexecFaraPornire(c, a=a):
			return REFUZ_COPIE_KEXEC_VECHE, textCopieKexecVeche()
		return HdsPazaModel.REFUZ_VUPLUS, HdsPazaModel.textRefuz(HdsPazaModel.REFUZ_VUPLUS)
	if cod == HdsPazaModel.PACHET_BUN:
		text = HdsPazaModel.textModeleInstalare(HdsPazaModel.modeleInstalare(_marcaj))
	return cod, text


def cautaCandidati(discuri=None):
	"""All update packages on `discuri` (currently mounted media), each with a guard verdict ("guard"). The
	receiver fingerprint is read once for all packages. With `discuri` provided, the function only touches
	files, and for a stick with spaces in its name, mounting it (the web interface calls it on a separate thread)."""
	if discuri is None:
		discuri = _discuriMontate()
	candidati = []
	for disc in discuri:
		c = _candidatDinFolder(disc)
		if c:
			candidati.append(c)
		candidati.extend(_candidatiVuplus(disc))
		candidati.extend(_candidatiDinZipuri(disc))
	if candidati:
		try:
			a = HdsPazaModel.amprenta()
		except Exception as eroare:
			print("[HdsSoftwareUpdate] amprenta: %s" % eroare)
			a = None
		for c in candidati:
			c["paza"] = pazaPachet(c, a)
			c["nume_stick"] = pregatesteNumeStick(c["disc"].mountpoint)[0]
			c["usb"] = versiuneUsb(c["disc"].mountpoint)
			marcheazaMediu(c, discuri)
		asazaPachete(candidati)
	return candidati


# ---------------------------------------------------------------- Partition type on the stick (USB6, 22.11.2026).
# Wlad case (forum 948 #3681-#3683, support 036824, STAGE-AS101, Amiko Viper 4K V10): the stick had FAT32, but the MBR
# table showed it as type 07 (NTFS/exFAT). Linux mounted it, so the image saw the files, but the manufacturer's recovery
# (bootloader) looked at the table type and saw 0 MB. The fix was a single byte (type 0c). Here: for each
# mounted stick (/dev/sdXN, only primary partitions 1-4 from a clean MBR table), 1024 bytes are read from the entire disk
# (table and sector 1, where the GPT header would be) and 512 from the partition (boot sector, where it writes FAT32 /
# FAT16 / FAT12). ONLY FAT is repaired (Wlad's proven case; exFAT and NTFS are not touched), only when the mount type
# (vfat/msdos from /proc/mounts) also says FAT, only on MBR tables without any 0xEE entry and without an "EFI PART"
# header (a hybrid table is skipped entirely), and never on boot disks: the root disk (found from os.stat("/").st_dev
# and /sys/dev/block, as HdsStocare.discRadacina, not from /proc/mounts, where rootfs or /dev/root reside), the disk mounted
# on /boot, and any disk with STARTUP* files on any mounted partition; when the root disk cannot be found (overlay, loop,
# dm, /sys not responding), nothing is proposed or written. The user finds out on the screen and in the web interface and can press "Repair
# partition type": only the type byte in the table is written (like `sfdisk --part-type <disk> <nr> <type>`), after
# everything above is verified again right before writing, and the 0 sector of the disk and the partition sector
# must be identical to those seen (another stick with the same /dev/sdX is not touched); files remain. Internal memory (mmcblk) is
# never read or written. Reads and writes run on a separate thread (screen below with HdsPazaModel.LucrareFundal,
# actualizare_web same), never on the interface thread. They stay here, not in Components/HdsRecuperare.py, because that does
# not open anything from /dev (its guard, test_recuperare_hostname).
# FAT32 is set to 0x0C (FAT32 with LBA) and not to 0x0B: it is the type that worked for Wlad, any bootloader with LBA (all
# our receivers) accepts it, and 0x0B and 0x0C are both considered good during verification, so a stick with 0x0B is not
# touched. FAT16 -> 0x0E (with LBA), FAT12 -> 0x01.

# file system -> (matching MBR types, type set for repair); FAT only
TIPURI_BUNE = {
	"FAT32": ((0x0b, 0x0c), 0x0c),
	"FAT16": ((0x04, 0x06, 0x0e), 0x0e),
	"FAT12": ((0x01,), 0x01),
}
# mount type from /proc/mounts that matches a FAT system
MONTARI_FAT = ("vfat", "msdos")
NUME_TIP = {0x01: "FAT12", 0x04: "FAT16", 0x06: "FAT16", 0x07: "NTFS/exFAT", 0x0b: "FAT32", 0x0c: "FAT32 LBA",
	0x0e: "FAT16 LBA", 0x83: "Linux"}
_TIP_EXTINS_SAU_GPT = (0x00, 0x05, 0x0f, 0x85, 0xee, 0xef)


def sistemFisiere(sector):
	"""File system from the first sector of the partition: "FAT32", "FAT16", "FAT12", "exFAT", "NTFS" or ""."""
	if not sector or len(sector) < 512:
		return ""
	if sector[3:11] == b"EXFAT   ":
		return "exFAT"
	if sector[3:11] == b"NTFS    ":
		return "NTFS"
	if sector[510:512] != b"\x55\xaa":
		return ""
	if sector[82:87] == b"FAT32":
		return "FAT32"
	if sector[54:59] == b"FAT16":
		return "FAT16"
	if sector[54:59] == b"FAT12":
		return "FAT12"
	return ""


def imparteDispozitiv(dispozitiv):
	"""'/dev/sdb1' -> ('/dev/sdb', 1); only USB/SATA sd* disks and 1-4 partitions; otherwise (None, 0)."""
	d = (dispozitiv or "").strip()
	if d.startswith("/dev/"):
		d = d[5:]
	i = len(d)
	while i > 0 and d[i - 1].isdigit():
		i -= 1
	disc, nr = d[:i], d[i:]
	if not disc.startswith("sd") or not disc[2:].isalpha() or not nr or not 1 <= int(nr) <= 4:
		return None, 0
	return "/dev/" + disc, int(nr)


def montare(punct, mounts="/proc/mounts"):
	"""(device, mount type) for `punct`, from /proc/mounts (last mount on that point), or ("", "")."""
	punct = (punct or "").rstrip("/") or "/"
	rez = ("", "")
	try:
		with open(mounts, "r") as f:
			for rand in f:
				parti = rand.split()
				if len(parti) >= 3 and (parti[1].replace("\\040", " ").rstrip("/") or "/") == punct:
					rez = (parti[0], parti[2])
	except (IOError, OSError):
		pass
	return rez


def dispozitivMontare(punct, mounts="/proc/mounts"):
	"""Device mounted on `punct` (from /proc/mounts), or ""."""
	return montare(punct, mounts)[0]


def _citesteOcteti(cale, inceput, marime):
	try:
		with open(cale, "rb") as f:
			f.seek(inceput)
			return f.read(marime)
	except (IOError, OSError):
		return b""


def tabelaMbrCurata(octeti):
	"""True for an MBR table without GPT: signature 55 AA, no 0xEE entry (not even hybrid) and sector 1 without the "EFI
	PART" header. `octeti`: first 1024 bytes of the disk."""
	if len(octeti) < 512 or octeti[510:512] != b"\x55\xaa":
		return False
	b = bytearray(octeti)
	if any(b[446 + 16 * i + 4] == 0xee for i in range(4)):
		return False
	return octeti[512:520] != b"EFI PART"


def verificaTip(disc, nr, partitie):
	"""Partition type `nr` from the MBR table of `disc` versus the file system from `partitie` (paths: devices or,
	in tests, image files). -> dict {disk, nr, partition, type, fs, good, mbr, sector} when they don't match, otherwise
	None. FAT only, only on a clean MBR table (tabelaMbrCurata). "mbr" (entire 0 sector: disk signature, all
	entries) and "sector" (partition boot sector: label, serial number) are compared again right before writing
	(reparaTip), so that another stick receiving the same /dev/sdX is not touched."""
	inceput = _citesteOcteti(disc, 0, 1024)
	if not tabelaMbrCurata(inceput):
		return None
	tip = bytearray(inceput)[446 + 16 * (nr - 1) + 4]
	if tip in _TIP_EXTINS_SAU_GPT:
		return None
	sector = _citesteOcteti(partitie, 0, 512)
	fs = sistemFisiere(sector)
	if fs not in TIPURI_BUNE:
		return None
	potrivite, bun = TIPURI_BUNE[fs]
	if tip in potrivite:
		return None
	return {"disc": disc, "nr": nr, "partitie": partitie, "tip": tip, "fs": fs, "bun": bun, "mbr": bytes(inceput[:512]),
		"sector": bytes(sector)}


def _discDe(dispozitiv):
	"""'/dev/sda10' -> '/dev/sda' (any partition number), '' for the rest."""
	d = (dispozitiv or "").strip().rstrip("0123456789")
	return d if d.startswith("/dev/sd") and d[7:].isalpha() and d[7:] else ""


def discRadacina(st_dev=None, realpath=None, major=None, minor=None, mounts="/proc/mounts"):
	"""The sd* disk from which the image is running ('/dev/sda'), from the root numbers (os.stat("/").st_dev
	and /sys/dev/block/<major>:<minor>), like Components/HdsStocare.discRadacina, not from /proc/mounts; "" only when it is
	proven that the root is in internal memory (mmcblk*, mtdblock*, or without a block device with ubifs/jffs2); None when
	it cannot be found (os.major missing, error, overlay/nfs/tmpfs, loop, dm, md, any other name): then no repair is proposed
	or written."""
	major = major or getattr(os, "major", None)
	minor = minor or getattr(os, "minor", None)
	if major is None or minor is None:
		return None
	try:
		if st_dev is None:
			st_dev = os.stat("/").st_dev
		mare, mic = major(st_dev), minor(st_dev)
		if not mare:
			return "" if montare("/", mounts)[1] in ("ubifs", "jffs2") else None
		parti = (realpath or os.path.realpath)("/sys/dev/block/%d:%d" % (mare, mic)).split("/")
	except (OSError, IOError, ValueError, TypeError):
		return None
	if "block" not in parti or parti.index("block") + 1 >= len(parti):
		return None
	nume = parti[parti.index("block") + 1]
	if nume.startswith("mmcblk") or nume.startswith("mtdblock"):
		return ""
	if nume.startswith("sd") and nume[2:].isalpha():
		return "/dev/" + nume
	return None


def _montariSd(mounts):
	"""[(device, point)] for each /dev/sd* row from /proc/mounts."""
	rez = []
	try:
		with open(mounts, "r") as f:
			for rand in f:
				parti = rand.split()
				if len(parti) >= 2 and parti[0].startswith("/dev/sd"):
					rez.append((parti[0], parti[1].replace("\\040", " ")))
	except (IOError, OSError):
		pass
	return rez


def discuriPornire(mounts="/proc/mounts", st_dev=None, realpath=None, major=None, minor=None):
	"""Boot sd* disks, on which no repair is proposed or written: the one from which the image is running
	(discRadacina), the one mounted on /boot and any disk that has STARTUP* files on /boot or on ANY of its mounted
	partitions (each /dev/sd* row from /proc/mounts). None when the root disk cannot be found."""
	radacina = discRadacina(st_dev, realpath, major, minor, mounts)
	if radacina is None:
		return None
	rez = set()
	if radacina:
		rez.add(radacina)
	d = _discDe(dispozitivMontare("/boot", mounts))
	if d:
		rez.add(d)
	for dispozitiv, punct in [(dispozitivMontare("/boot", mounts), "/boot")] + _montariSd(mounts):
		try:
			if any(n.startswith("STARTUP") for n in os.listdir(punct)):
				d = _discDe(dispozitiv)
				if d:
					rez.add(d)
		except (IOError, OSError):
			# Without the list we cannot exclude STARTUP files from this disk.
			d = _discDe(dispozitiv)
			if d:
				rez.add(d)
	return rez


def _deReparat(punct, mounts, oprite):
	"""(disk, nr, device) for the stick mounted on `punct` if it can receive a repair (sd*1-4, mounted vfat/msdos, not
	a boot disk), otherwise None."""
	dispozitiv, fel = montare(punct, mounts)
	disc, nr = imparteDispozitiv(dispozitiv)
	if not disc or disc in oprite or fel not in MONTARI_FAT:
		return None
	return disc, nr, dispozitiv


def tipuriGresite(puncte, mounts="/proc/mounts", st_dev=None, realpath=None, major=None, minor=None):
	"""[info] for sticks mounted on `puncte` with the wrong partition type (see verificaTip), with an extra "point"; without
	boot disks (discuriPornire) and only with FAT mount. On the separate thread: reads /proc/mounts, the name from the
	root of each stick and how many 1,5 KB from each."""
	rez, vazute = [], set()
	oprite = discuriPornire(mounts, st_dev, realpath, major, minor)
	if oprite is None:
		return []
	for punct in puncte:
		gasit = _deReparat(punct, mounts, oprite)
		if gasit is None or gasit[:2] in vazute:
			continue
		disc, nr, dispozitiv = gasit
		vazute.add((disc, nr))
		try:
			info = verificaTip(disc, nr, dispozitiv)
		except Exception as eroare:
			print("[HdsSoftwareUpdate] tipul partitiei %s: %s" % (dispozitiv, eroare))
			info = None
		if info:
			info["punct"] = punct
			rez.append(info)
	return rez


def numeTip(tip):
	return "%02X" % tip + (" (%s)" % NUME_TIP[tip] if tip in NUME_TIP else "")


def textTipGresit(info, nume=""):
	"""Text for the user (screen and web): what doesn't match, what follows if it stays like this and what the repair does."""
	return _("Pe stickul „%s” partiția %d are sistemul de fișiere %s, dar tabela de partiții o arată ca tip %s. "
		"Recovery-ul producătorului nu vede atunci arhivele de pe stick (0 MB). Repară tipul partiției: schimb numai acest "
		"octet în %s, fișierele de pe stick rămân neatinse.") % (
		nume or info.get("punct") or info["partitie"], info["nr"], info["fs"], numeTip(info["tip"]), numeTip(info["bun"]))


def textRandTip(nume):
	return _("Repară tipul partiției pe „%s”") % nume


def reparaTip(info, mounts="/proc/mounts", st_dev=None, realpath=None, major=None, minor=None):
	"""Writes only the partition type byte to the MBR table (info from tipuriGresite, with "point", "mbr" and "sector"). Right
	before writing, it verifies everything again, with the same full list as during verification: the root disk can be found and the
	disk is not a boot disk (root, /boot, STARTUP* on any mounted partition), the mount is still FAT, the partition sector is the
	same byte for byte, and on the same open file the table is still a clean MBR, sector 0 is the same byte for byte and the type is
	the one seen. Without any of these, it does not write. -> (True, text) or (False, text). Runs on the separate thread."""
	schimbata = _("Tabela de partiții a stickului s-a schimbat între timp. Caută din nou software-ul.")
	if info.get("fs") not in TIPURI_BUNE or not 1 <= info.get("nr", 0) <= 4 or not info.get("punct") or \
			len(info.get("mbr") or b"") != 512 or len(info.get("sector") or b"") != 512:
		return False, schimbata
	oprite = discuriPornire(mounts, st_dev, realpath, major, minor)
	if oprite is None:
		return False, _("Nu pot afla de pe ce disc pornește receptorul, deci nu schimb tabela stickului.")
	if info["disc"] in oprite or _deReparat(info["punct"], mounts, oprite) != (info["disc"], info["nr"], info["partitie"]):
		return False, schimbata
	if _citesteOcteti(info["partitie"], 0, 512) != info["sector"]:
		return False, schimbata
	loc = 446 + 16 * (info["nr"] - 1) + 4
	try:
		with open(info["disc"], "r+b") as f:
			inceput = f.read(1024)
			if not tabelaMbrCurata(inceput) or inceput[:512] != info["mbr"] or bytearray(inceput)[loc] != info["tip"]:
				return False, schimbata
			# The sector must belong to the very disk opened for writing, not to
			# another device that received the partition name in the meantime.
			lba = int.from_bytes(inceput[loc + 4:loc + 8], "little")
			if lba < 2:
				return False, schimbata
			f.seek(lba * 512)
			if f.read(512) != info["sector"]:
				return False, schimbata
			f.seek(loc)
			f.write(bytearray([info["bun"]]))
			f.flush()
			os.fsync(f.fileno())
	except (IOError, OSError) as eroare:
		return False, _("Tipul partiției nu s-a putut schimba: %s") % (getattr(eroare, "strerror", None) or eroare)
	return True, _("Gata: partiția %d a stickului are acum tipul %s. Recovery-ul producătorului poate citi arhivele de pe "
		"el.") % (info["nr"], numeTip(info["bun"]))


def stickNumaiCitire(punct):
	"""True when `punct` can only be read: same verification as at the recording location (Components/HdsStocare.verificaDisc)."""
	try:
		from Components import HdsStocare
		return HdsStocare.verificaDisc(punct.rstrip("/") + "/")[1] == "numai_citire"
	except Exception as eroare:
		print("[HdsSoftwareUpdate] starea stickului: %s" % eroare)
		return False


def discDeReparat(disc):
	"""Entire disk to be verified ("sdb") for partition `disc`; "" without a device or with the stick protected by its switch, where
	verification would be useless."""
	try:
		from Components import HdsLocInregistrari, HdsStocare
		dispozitiv = getattr(disc, "device", None) or ""
		nume = HdsLocInregistrari.discul(dispozitiv) if dispozitiv else ""
		if not nume or HdsStocare._citesteSys("/sys/block/%s/ro" % nume) == "1":
			return ""
		return nume
	except Exception as eroare:
		print("[HdsSoftwareUpdate] discul de reparat: %s" % eroare)
		return ""


def _numeBunPentruOfgwrite(punct):
	"""Mount name, without moving anything: this disk is not the package's, and a recording can go on it."""
	from Tools.MediuImagine import verificaNumeStick
	return not verificaNumeStick(punct)[0]


def locDezarhivare(c, discuri):
	"""Another disk for the clean folder, when the package stick can only be read: received by the guard (a USB disk, not the root device),
	good for writing, with a good name for ofgwrite and with space for the package. None when there is none."""
	try:
		from Components import HdsStocare
		marime = _marimePachet(c)
	except Exception as eroare:
		print("[HdsSoftwareUpdate] alt disc: %s" % eroare)
		return None
	for disc in discuri:
		punct = disc.mountpoint
		if punct == c["disc"].mountpoint:
			continue
		try:
			permis, motiv, _d, _p = verificaMediuScriere(punct)
			if not permis or motiv != "usb" or not HdsStocare.verificaDisc(punct.rstrip("/") + "/")[0]:
				continue
			if not _numeBunPentruOfgwrite(punct) or not _spatiuSuficient(punct, marime):
				continue
		except Exception as eroare:
			print("[HdsSoftwareUpdate] alt disc %s: %s" % (punct, eroare))
			continue
		return punct
	return None


def marcheazaMediu(c, discuri):
	"""Puts into the package "numai_citire" (its stick), "loc_lucru" (where the clean folder is made; None: nowhere) and "disc_reparat" (what is verified
	at OK, when there is no other place)."""
	punct = c["disc"].mountpoint
	c["numai_citire"] = stickNumaiCitire(punct)
	c["loc_lucru"] = punct
	c["disc_reparat"] = ""
	if c["numai_citire"]:
		c["loc_lucru"] = locDezarhivare(c, discuri)
		if not c["loc_lucru"]:
			c["disc_reparat"] = discDeReparat(c["disc"])


def faraLoc(c):
	"""The package is on a read-only stick and there is no other disk where it can be prepared."""
	return bool(c.get("numai_citire")) and not c.get("loc_lucru")


def locLucru(c):
	return c.get("loc_lucru") or c["disc"].mountpoint


def numeMediu(c):
	return _(c["disc"].description) if c["disc"].description else c["disc"].mountpoint


def textStickCazut(c, cu_ok=True):
	"""Up in the list, when the package has nowhere to be prepared. `cu_ok`: and what OK does (web page has its own link, not OK)."""
	if c.get("disc_reparat"):
		text = _("Pe „%s” se poate numai citi, după o eroare a stickului, deci software-ul nu se poate pregăti pe el.") % numeMediu(c)
		if cu_ok:
			text += " " + _("Apasă OK: verific stickul, îi repar erorile și citesc lista din nou. Nu se formatează nimic.")
		return text
	return _("Pe „%s” se poate numai citi. Copiază software-ul pe alt stick și încearcă din nou.") % numeMediu(c)


def scurtNumeStick(motiv):
	"""Verdict from the list when the stick has a name with which ofgwrite cannot write (None: the name is good)."""
	if motiv == REFUZ_SPATII:
		return _("nu se poate instala: numele stickului are spații")
	if motiv:
		return _("nu se poate instala: numele stickului are semne neacceptate")
	return None


def _numePachet(c):
	"""Package name: archive, or e2/update folder"""
	if c["tip"] == "folder":
		return _("dosarul e2/update")
	return os.path.basename(c["cale_zip"])


def _numeSiVersiune(c):
	"""[package name, version]; version is missing when the name already contains it"""
	nume = _numePachet(c)
	versiune = c.get("versiune") or ""
	if versiune and versiune in nume:
		return [nume]
	return [nume, versiune or _("versiune necunoscută")]


# text rows and technical rows of the window for each question (Screens/HdsPazaModel.skinIntrebare)
RANDURI_VERIFICARE = (4, 0)
RANDURI_CONFIRMARE = (9, 4)


def textVerificare(c):
	"""Question before simulation, for package `c`"""
	return _("Software: %s") % "  ·  ".join(_numeSiVersiune(c)) + "\n" + \
		_("Acum se face numai o verificare (o simulare): nu se instalează nimic pe receptor. Continui?")


def discUsbTinta(cmdline=None):
	"""Root partition when the location currently running (and thus the one being written to) is on a USB disk: the location
	on the multi-boot stick or a kexec location on USB (tintaScrierii); "" otherwise or on any error."""
	try:
		t = tintaScrierii(_citesteCmdline() if cmdline is None else cmdline)
	except ValueError:
		return ""
	return t["radacina"] if t["fel"] in ("usb", "kexec_usb") else ""


def _textLocConfirmare(loc):
	"""Phrases about location from the last confirmation (MBW0912A, LOCATION WITHOUT rootsubdir): chkroot location, common kernel and the
	location chosen for the next boot, or the entire explicitly chosen partition; "" otherwise."""
	if not loc:
		return ""
	if loc.get("fel") == "intreg":
		return _("Ai ales instalarea pe toată partiția sistemelor: imaginile din celelalte locuri se șterg definitiv.")
	if loc.get("fel") != "chkroot":
		return ""
	text = _("Noul software se instalează numai în locul %s, cel pornit acum; imaginile din celelalte locuri nu se "
		"schimbă.") % loc["loc"]
	if loc.get("nucleu"):
		text += " " + _("Nucleul e comun tuturor imaginilor, iar al noului software e altul, deci se scrie și el: toate "
			"imaginile pornesc de acum cu el.")
	elif loc.get("nucleu") is False:
		text += " " + _("Nucleul, comun tuturor imaginilor, e deja același, deci nu se scrie.")
	if loc.get("urmator"):
		text += " " + _("La pornirea următoare receptorul pornește locul %s, ales înainte.") % loc["urmator"]
	return text


def textUltimaConfirmare(c, inregistrare=False, recuperare="", subdosar="", usb="", loc=None):
	"""Last confirmation: plain text (ends with the question), then, after an empty line, smaller rows: phrase with the
	folder for Maintenance Mode (`recuperare`, may be missing) and the package. `subdosar`: rootsubdir= from
	/proc/cmdline (first Viper 4K, V10: system in a subfolder, repair with manufacturer's archive); "" = a single
	pair of partitions (V20, V30, V40), text so far. `usb`: location partition on USB disk being written to (discUsbTinta);
	images in internal memory are not changed. `loc` (MBW0912A): chkroot location or entire explicitly chosen
	partition (_textLocConfirmare); then its phrase takes the place of the one about the pair."""
	text_loc = _textLocConfirmare(loc)
	sus = _("Atenție: o înregistrare este în curs chiar acum.") + "\n" if inregistrare else ""
	tehnic = (recuperare.strip() + "\n" if recuperare and recuperare.strip() else "") + \
		_("Software: %s") % "  ·  ".join(_numeSiVersiune(c))
	if esteCopieCompleta(c):
		pereche = _("Este o copie completă: se pune înapoi exact cum a fost făcută, cu setările, canalele și pluginurile ei. "
			"Setările de acum nu se mai copiază și nu se pun peste ea.")
		if text_loc:
			pereche += " " + text_loc
	elif text_loc:
		pereche = text_loc + " " + _("Înainte de instalare, setările și lista de canale se copiază pe stick.")
	elif usb:
		pereche = _("Noul software se instalează în locul celui care rulează acum, pe discul USB (%s). Imaginile din memoria internă nu se schimbă. Înainte de instalare, setările și lista de canale se copiază pe stick.") % usb
	elif subdosar:
		pereche = _("Noul software se instalează în locul celui care rulează acum (dosarul %s din memoria internă): dacă nu pornește, repararea se face de mână, cu arhiva de recuperare a producătorului pe un stick. Înainte de instalare, setările și lista de canale se copiază pe stick.") % subdosar
	else:
		pereche = _("Receptorul are o singură pereche de nucleu și sistem în memoria internă (fără multiboot): dacă noul software nu pornește, singura reparare este Maintenance Mode, de mână. Înainte de instalare, setările și lista de canale se copiază pe stick.")
	return sus + _("Noul software se instalează acum pe receptor. Nu opri receptorul din priză și nu scoate stickul cât timp se instalează; interfața se oprește, iar receptorul repornește singur la final.") + "\n" + pereche + "\n" + \
		_("Instalezi acum software-ul pe receptor?") + "\n\n" + tehnic


def _descriereCandidat(c):
	"""Package on a single text row: guard verdict (refusals start with "not written"), name, version and environment. It
	is the key for the row in the list; on screen the row is drawn by _intrariPachet."""
	sursa = numeMediu(c)
	parti = _numeSiVersiune(c) + [sursa]
	stick = scurtNumeStick(c.get("nume_stick"))
	if stick:
		parti.insert(0, stick)
	elif c.get("fel") == FEL_STRAINA:
		parti.insert(0, textScurtStrain(c))
	elif c.get("paza"):
		parti.insert(0, scurtRefuzPachet(c))
	return "  ·  ".join(parti)


# ---------------------------------------------------------------- order and status of packages (Eduard, 04.11.2026)
# Each image is its own card, with a colored sign in front and the status written in large: the newest compatible, then
# the other compatible ones, then the incompatible ones. The newest compatible stays first, so OK chooses it directly.
# Drawing: design-web-stitch/skin-pro/imagine-de-pe-stick.png.
FEL_NOUA = "noua"
FEL_BUNA = "buna"
FEL_STRAINA = "straina"
FEL_REA = "rea"
FEL_COPIE_VECHE = "copie_veche"
FEL_OPRITA = "oprita"


def pachetRefuzat(c):
	"""Refusals do not become installable by repairing the media, not even in the web interface."""
	return c.get("fel") in (FEL_REA, FEL_COPIE_VECHE, FEL_OPRITA)


_NUME_IMAGINE_RX = re.compile(r"hdsatelit-(\d+(?:\.\d+)+)(?:\S*?[-_](20\d{6})(?!\d))?", re.I)
_NUME_STRAIN_RX = re.compile(r"^([^\W\d][^-_]*)[-_ ]+(\d+(?:\.\d+)*)")
# copy of our image made with another tool: imageversion "HD Satelit 0.7.6" (displaydistro from usr/lib/enigma.info), "hdsatelit
# 0.7.6" (distro) or backup-HD_Satelit-0.7.6-...zip archive; official form hdsatelit-0.7.6 is that of _NUME_IMAGINE_RX version
# may be missing: on models without identity keys enigma.info has no imageversion=, so the copy writes
# "imageversion=." and the name remains only "HD Satelit"
_NUME_COPIE_HDS_RX = re.compile(r"(?<![^\W_])hd[ _]?satelit(?![^\W_])(?:[ _-]+v?(\d+(?:\.\d+)+))?", re.I)


def _literaMare(text):
	return text[:1].upper() + text[1:]


def versiuneSiData(c):
	"""((0, 7, 0), "20261104") from the image name (hdsatelit-0.7.0-viper4kv20-20261104); ((), "") for other names"""
	nume_zip = os.path.basename(c.get("cale_zip") or "")
	for text in (c.get("versiune") or "", nume_zip):
		m = _NUME_IMAGINE_RX.search(text)
		if m:
			return tuple(int(x) for x in m.group(1).split(".")), m.group(2) or ""
	return (), ""


def esteCopieCompleta(c):
	"""The package is a full copy made by the receiver (Components/HdsCopieImagine.py): the mark has copie_completa=yes.
	A full copy is put back exactly as it was made: without copying current settings before writing, therefore without
	putting it back at the first boot (decision from 11.11.2026, row 205). The sign is in the mark, not in the file name: the
	name can be changed by the user, the mark is the file that the installation reads and verifies anyway."""
	return HdsPazaModel.cheiValori(c.get("marcaj") or "").get("copie_completa") == "da"


def _copieCompletaVerificata(c, cale):
	"""Copy exception is decided after the extracted and verified mark, never after the old list."""
	return esteCopieCompleta(dict(c, marcaj=_textMarcaj(os.path.join(cale, NUME_MARCAJ))))


_COPIE_RX = re.compile(r"(?:-copie-|^backup_.*-)(20\d{6})-(\d{2})(\d{2})")


def _compatibil(c):
	return (c.get("paza") or (None,))[0] == HdsPazaModel.PACHET_BUN and not c.get("nume_stick")


def _deLaAltii(c):
	"""Image without sign and without HD Satelit name: from another team or from the manufacturer. It can be installed, but the user
	is notified at OK that we don't know if it is compatible: it is not ours and we cannot verify it (Eduard, 04.11.2026)."""
	return (c.get("paza") or (None,))[0] == HdsPazaModel.REFUZ_FARA_MARCAJ and not versiuneSiData(c)[0]


def _copieHds(c):
	"""(True, "0.7.6") when imageversion or archive name say it is our image copied with another tool (version can
	be ""), otherwise (False, "")"""
	gasit = False
	for text in (c.get("versiune") or "", os.path.basename(c.get("cale_zip") or "")):
		m = _NUME_COPIE_HDS_RX.search(text)
		if m:
			if m.group(1):
				return True, m.group(1)
			gasit = True
	return gasit, ""


def esteCopieHdsFaraSemn(c):
	"""Image without the model sign that is called HD Satelit: copy of our image made with another image's copy tool or
	OE-Alliance (backup-HD_Satelit-0.7.6-...zip). It remains unverified, like any image without a sign (it can be installed
	only after a warning), but the user is no longer told that it is not an HD Satelit image (TODO 23.11 23:04, AS154,
	tamiciav7: his copy of 0.7.6 was shown as others' image)."""
	return _deLaAltii(c) and _copieHds(c)[0]


def numeImagineStraina(c):
	"""Others' image name, as written in its files: imageversion, then archive name ("name-7.6-model-date" gives "name
	7.6"). The text comes from the archive, so it is cleaned; no image name is written in the code."""
	gasit, versiune = _copieHds(c)
	if gasit:
		return ("HD Satelit %s" % versiune).strip()
	nume_zip = os.path.splitext(os.path.basename(c.get("cale_zip") or ""))[0]
	curate = [re.sub(r"[^\w .+-]", "", t, flags=re.U).strip()[:60] for t in (c.get("versiune") or "", nume_zip) if "=" not in t]
	for text in curate:
		m = _NUME_STRAIN_RX.match(text)
		if m:
			return "%s %s" % (m.group(1), m.group(2))
	for text in curate:
		if text:
			return text
	return _numePachet(c)


def textImagineStraina(c):
	"""What the user is told about others' image: up in the list and in the warning at OK"""
	if esteCopieHdsFaraSemn(c):
		return _("Este o copie a imaginii %s făcută cu altă unealtă, fără semnul modelului. Nu știm pentru ce receptor a "
			"fost făcută.") % numeImagineStraina(c)
	return _("%s este o imagine a altei echipe. Verifică dacă este pentru modelul tău.") % numeImagineStraina(c)


def textAvertismentStrain(c):
	"""Ask only for the simulation. Writing requires separate consent."""
	return textImagineStraina(c) + "\n" + \
		_("Dacă nu este făcută pentru modelul acestui receptor, receptorul poate rămâne fără pornire până la recuperarea "
		"de pe stick.") + "\n" + \
		_("Dacă o instalezi, ea înlocuiește imaginea HD Satelit. Setările și lista de canale se copiază întâi pe stick.") + \
		"\n" + _("Receptorul simulează instalarea. Instalarea începe doar după confirmarea finală.")


def textScurtStrain(c):
	"""Small row of an unverified image card (and verdict on the web page)"""
	if esteCopieHdsFaraSemn(c):
		return _("Copie HD Satelit fără semnul modelului")
	return _("Imagine a altei echipe")


def asazaPachete(candidati):
	"""Order in the list and type of each package ("fel"), in the same list: compatibles first, newest first, then
	those from other teams and at the end the incompatible ones."""
	# at the same version and date, the archive name decides, in which the date is also at the end
	candidati.sort(key=lambda c: versiuneSiData(c) + (os.path.basename(c.get("cale_zip") or ""),), reverse=True)
	# full copies of images from the site: "newest" remains a true image, when there is one on the stick
	candidati.sort(key=lambda c: (1 if esteCopieCompleta(c) else 0) if _compatibil(c) else (2 if _deLaAltii(c) else 3))
	for i, c in enumerate(candidati):
		if _compatibil(c):
			c["fel"] = FEL_NOUA if i == 0 else FEL_BUNA
		elif _deLaAltii(c):
			c["fel"] = FEL_STRAINA
			c["paza"] = (c["paza"][0], textImagineStraina(c))
		elif (c.get("paza") or (None,))[0] == REFUZ_COPIE_KEXEC_VECHE:
			c["fel"] = FEL_COPIE_VECHE
		elif (c.get("paza") or (None,))[0] == HdsPazaModel.REFUZ_VUPLUS:
			c["fel"] = FEL_OPRITA
		else:
			c["fel"] = FEL_REA
	return candidati


def textGasite(n):
	"""Top row of the list"""
	if n == 1:
		return _("Am găsit o variantă de software. Apasă OK ca să fie verificată.")
	return _("Am găsit %d variante de software. Alege una și apasă OK ca să fie verificată.") % n


def textFel(fel):
	"""Status label, on the card and on the web page"""
	if fel == FEL_NOUA:
		return _("Cea mai nouă compatibilă")
	if fel == FEL_BUNA:
		return _("Compatibilă")
	if fel == FEL_STRAINA:
		return _("Neverificată")
	if fel == FEL_COPIE_VECHE:
		return _("Fă o copie nouă")
	if fel == FEL_OPRITA:
		return _("Instalare oprită")
	return _("Incompatibilă")


def titluPachet(c):
	"""Large row of the card: "HD Satelit 0.7.0, 04.11.2026"; package name when it is not an HD Satelit image"""
	versiune, data = versiuneSiData(c)
	if c.get("fel") == FEL_STRAINA:
		return _literaMare(numeImagineStraina(c))
	if esteCopieCompleta(c):
		m = _COPIE_RX.search(os.path.basename(c.get("cale_zip") or "") + " " + (c.get("versiune") or ""))
		if m:
			d = m.group(1)
			return _("Copia completă din %s") % ("%s.%s.%s, %s:%s" % (d[6:8], d[4:6], d[:4], m.group(2), m.group(3)))
		return _("Copia completă a imaginii")
	if not versiune:
		return _literaMare(_numePachet(c)) if c["tip"] == "folder" else _numePachet(c)
	titlu = "HD Satelit %s" % ".".join(str(x) for x in versiune)
	return titlu + (", %s.%s.%s" % (data[6:8], data[4:6], data[:4]) if data else "")


def detaliuPachet(c):
	"""Small row of the card: why it doesn't install, file name (if not already in title), stick and its speed"""
	parti = []
	if c.get("fel") == FEL_STRAINA:
		parti.append(textScurtStrain(c))
	elif not _compatibil(c):
		parti.append(_literaMare(scurtNumeStick(c.get("nume_stick")) or scurtRefuzPachet(c)))
	if faraLoc(c) and not pachetRefuzat(c):
		parti.append(_("Pe stick se poate numai citi"))
	if versiuneSiData(c)[0]:
		parti.append(_literaMare(_numePachet(c)) if c["tip"] == "folder" else _numePachet(c))
	parti.append(numeMediu(c))
	if c.get("usb"):
		parti.append(c["usb"])
	return "  ·  ".join(parti)


def categoriePachet(c):
	"""Type presented separately from the verdict. A copy mark does not grant permissions."""
	return _("Copie") if esteCopieCompleta(c) or c.get("fel") == FEL_COPIE_VECHE or esteCopieHdsFaraSemn(c) else _("Imagine")


def marimeArhiva(c):
	"""Only data read in the background, never stat/ZIP or installation requirements."""
	if c.get("tip") != "zip":
		return _("Dosar dezarhivat")
	n = c.get("marime_arhiva")
	if not isinstance(n, int) or isinstance(n, bool) or n < 0:
		return _("Mărime necunoscută")
	valoare, unitate = float(n), "B"
	for unitate in ("B", "KB", "MB", "GB", "TB"):
		if valoare < 1000 or unitate == "TB":
			break
		valoare /= 1000.0
	text = ("%.2f" % valoare).rstrip("0").rstrip(".") if unitate != "B" else str(n)
	return _("Arhivă: %s") % (text.replace(".", ",") + " " + unitate)


def rezumatPachet(c):
	return "  ·  ".join((categoriePachet(c), marimeArhiva(c), textFel(c.get("fel"))))


def detaliuSelectie(c):
	"""Full name and verdict remain accessible in the scrollable detail."""
	return "\n".join((rezumatPachet(c), _numePachet(c), detaliuPachet(c)))


# colors from the theme and reserve for another skin; card background and border, from the Stitch drawing
_CULORI_LISTA = {
	"fond": ("hdsPanelSolid", 0x10162A),
	"chenar": ("hdsTrack", 0x2A3350),
	"fond_ales": (None, 0x16234D),
	"chenar_ales": ("hdsBrand", 0x374EA1),
	"text": ("hdsText", 0xF2F4F8),
	"text_ales": ("hdsSelText", 0xFFFFFF),
	"mic": ("hdsText2", 0xC9D2E3),
	"sters": ("hdsLabel", 0xAEB9CC),
	"pe_verde": ("hdsPanelSolid", 0x10162A),
	"alb": ("white", 0xFFFFFF),
}
_CULOARE_FEL = {
	FEL_NOUA: ("hdsGood", 0x4FD18B),
	FEL_BUNA: (None, 0x3B82F6),
	FEL_STRAINA: ("hdsAmber", 0xF5B83D),
	FEL_REA: ("hdsBad", 0xFF6B5E),
	FEL_COPIE_VECHE: ("hdsAmber", 0xF5B83D),
	FEL_OPRITA: ("hdsAmber", 0xF5B83D),
}


def _culoareTema(nume, rezerva):
	if nume:
		try:
			from skin import colorNames
			return colorNames[nume].argb() & 0xFFFFFF
		except Exception:
			pass
	return rezerva


def _culoriLista():
	c = dict((k, _culoareTema(*v)) for k, v in _CULORI_LISTA.items())
	c.update(dict((k, _culoareTema(*v)) for k, v in _CULOARE_FEL.items()))
	return c


def _cartela(lat, inalt, gol, c, chenar, margine=0):
	"""Card rectangles: space below it and to the right (with the same background and on the chosen row, so it doesn't stick
	to the neighbor), border and background"""
	from Components.MultiContent import MultiContentEntryText as T
	sus = inalt - gol
	return [
		T(pos=(0, sus), size=(lat + margine, gol), font=0, text="", backcolor=c["fond"], backcolor_sel=c["fond"]),
		T(pos=(lat, 0), size=(margine, sus), font=0, text="", backcolor=c["fond"], backcolor_sel=c["fond"]),
		T(pos=(0, 0), size=(lat, sus), font=0, text="", backcolor=c["chenar"], backcolor_sel=c["chenar_ales"]),
		T(pos=(chenar, chenar), size=(lat - 2 * chenar, sus - 2 * chenar), font=0, text="", backcolor=c["fond"],
			backcolor_sel=c["fond_ales"]),
	]


def _intrariPachet(p, lat, inalt, f, c, margine=0):
	"""Two lines across the entire width; translations cannot push the title under a label."""
	from enigma import RT_HALIGN_LEFT, RT_VALIGN_CENTER
	from Components.MultiContent import MultiContentEntryText as T
	gol, chenar = max(1, int(6 * f)), max(1, int(2 * f))
	sus = inalt - gol
	semn, x = int(10 * f), int(14 * f)
	xt = x + semn + int(14 * f)
	fel = p.get("fel") or FEL_REA
	culoare = c[fel]
	lt = max(1, lat - xt - int(14 * f))
	titlu = c["sters"] if fel == FEL_REA else c["text"]
	mic = c["sters"] if fel == FEL_REA else c["mic"]
	st = RT_HALIGN_LEFT | RT_VALIGN_CENTER
	return [_descriereCandidat(p)] + _cartela(lat, inalt, gol, c, chenar, margine) + [
		T(pos=(x, (sus - semn) // 2), size=(semn, semn), font=0, text="", backcolor=culoare, backcolor_sel=culoare),
		T(pos=(xt, int(4 * f)), size=(lt, int(36 * f)), font=0, flags=st, text=titluPachet(p), color=titlu,
			color_sel=c["text_ales"], backcolor=c["fond"], backcolor_sel=c["fond_ales"]),
		T(pos=(xt, int(42 * f)), size=(lt, int(32 * f)), font=1, flags=st, text=rezumatPachet(p), color=mic,
			color_sel=c["mic"], backcolor=c["fond"], backcolor_sel=c["fond_ales"]),
	]


def _intrariSimple(text, lat, inalt, f, c, margine=0):
	"""Row without status ("Search for receiver software again", "Not found..."): card, small sign and text"""
	from enigma import RT_HALIGN_LEFT, RT_VALIGN_CENTER
	from Components.MultiContent import MultiContentEntryText as T
	gol, chenar = int(14 * f), max(2, int(3 * f))
	sus = inalt - gol
	semn, x = int(16 * f), int(33 * f)
	xt = x + semn + int(33 * f)
	return [text] + _cartela(lat, inalt, gol, c, chenar, margine) + [
		T(pos=(x, (sus - semn) // 2), size=(semn, semn), font=0, text="", backcolor=c["sters"], backcolor_sel=c["alb"]),
		T(pos=(xt, chenar), size=(max(10, lat - xt - int(26 * f)), sus - 2 * chenar), font=0, flags=RT_HALIGN_LEFT | RT_VALIGN_CENTER,
			text=text, color=c["text"], color_sel=c["text_ales"], backcolor=c["fond"], backcolor_sel=c["fond_ales"]),
	]


def _spatiuSuficient(mountpoint, octeti_necesari):
	try:
		st = os.statvfs(mountpoint)
		return (st.f_bavail * st.f_frsize) >= octeti_necesari
	except OSError:
		return True  # we don't block if we can't verify (better to try and fail clearly)


def _sincronizeaza(dest):
	"""What was written reaches the stick now, not when the kernel wants."""
	dest.flush()
	os.fsync(dest.fileno())


def _copiaza(sursa, dest, oprit=None, progres=None):
	"""Copying in chunks of 1 MiB; true `oprit()` (screen closed) stops copying. At each BLOC_SINCRONIZARE and at the end,
	fsync: the percentage shows the true write to the stick, not memory, and the sync from the start of the simulation
	(ofgwrite -n) no longer has hundreds of MB to write (on a slow stick it took minutes, without any sign on the screen).
	`progres["gata"]` increases with each chunk."""
	nesincronizat = 0
	while True:
		if oprit is not None and oprit():
			raise OSError("copierea a fost oprita")
		bucata = sursa.read(BLOC_COPIE)
		if not bucata:
			break
		dest.write(bucata)
		nesincronizat += len(bucata)
		if nesincronizat >= BLOC_SINCRONIZARE:
			_sincronizeaza(dest)
			nesincronizat = 0
		if progres is not None:
			progres["gata"] = progres.get("gata", 0) + len(bucata)
	_sincronizeaza(dest)


def _extrageZip(candidat, tinta, oprit=None, progres=None):
	"""Extracts only NUME_PACHET in the clean folder. Vu+ kernel enters as kernel.bin only after model gate and location."""
	radacina = candidat["radacina_in_zip"]
	if esteVuplus(candidat) and not _scriereVuplusPermisa(candidat):
		raise OSError(pazaPachet(candidat)[1])
	nucleu = candidat.get("nucleu_in_zip") or NUME_KERNEL
	with zipfile.ZipFile(candidat["cale_zip"]) as z:
		originale = {}
		for n in z.namelist():
			originale.setdefault(n.replace("\\", "/"), n)
		if esteVuplus(candidat):
			nume_marcaj = originale.get(radacina + NUME_MARCAJ)
			if not nume_marcaj and modelPachetVuplus(candidat):
				if any(radacina + n not in originale for n in (nucleu, NUME_ROOTFS)):
					raise OSError(_("Fișierele imaginii s-au schimbat. Reîncarcă lista."))
			elif not nume_marcaj or z.getinfo(nume_marcaj).file_size > HdsPazaModel.MARIME_MAXIMA_TEXT:
				raise OSError(_("Marcajul imaginii lipsește sau este prea mare. Reîncarcă lista și verifică din nou fișierul."))
			if nume_marcaj:
				actual = dict(candidat, marcaj=z.read(nume_marcaj).decode("utf-8", "replace"))
				if not _scriereVuplusPermisa(actual):
					raise OSError(_("Marcajul imaginii s-a schimbat. Reîncarcă lista și verifică din nou fișierul."))
		alese = [(nume_scurt, originale.get(radacina + (nucleu if nume_scurt == NUME_KERNEL else nume_scurt)))
			for nume_scurt in NUME_PACHET]
		alese = [(scurt, n) for scurt, n in alese if n is not None]
		if progres is not None:
			progres["total"] = sum(z.getinfo(n).file_size for _scurt, n in alese)
		for nume_scurt, nume_in_zip in alese:
			with z.open(nume_in_zip) as sursa, open(os.path.join(tinta, nume_scurt), "wb") as dest:
				_copiaza(sursa, dest, oprit, progres)


def _copiazaDosar(candidat, tinta, oprit=None, progres=None):
	"""Copies from the e2/update folder on the stick only the four package files (NUME_PACHET) into `tinta`."""
	if esteVuplus(candidat) and not _scriereVuplusPermisa(candidat):
		raise ValueError(pazaPachet(candidat)[1])
	if esteVuplus(candidat) and not _scriereVuplusPermisa(dict(candidat,
			marcaj=_textMarcaj(os.path.join(candidat["cale_update"], NUME_MARCAJ)))):
		raise ValueError(HdsPazaModel.textRefuz(HdsPazaModel.REFUZ_VUPLUS))
	nucleu = candidat.get("nucleu_in_zip", NUME_KERNEL)
	alese = [(n, nucleu if n == NUME_KERNEL else n) for n in NUME_PACHET
		if os.path.isfile(os.path.join(candidat["cale_update"], nucleu if n == NUME_KERNEL else n))]
	if progres is not None:
		progres["total"] = sum(os.path.getsize(os.path.join(candidat["cale_update"], n)) for _scurt, n in alese)
	for nume_scurt, nume_sursa in alese:
		with open(os.path.join(candidat["cale_update"], nume_sursa), "rb") as sursa, \
				open(os.path.join(tinta, nume_scurt), "wb") as dest:
			_copiaza(sursa, dest, oprit, progres)


def _pregatesteDosarCurat(candidat, oprit=None, progres=None):
	"""Clean package folder on the same medium (on a different disk when the stick is read-only: locLucru):
	<medium>/.hds-actualizare-extrasa/e2/update, cleared and filled only with package files (from zip or e2/update folder). Runs
	on a separate thread. Returns the folder path. `progres`: dict {"total", "done"} in bytes, read by the screen."""
	tinta = os.path.join(locLucru(candidat), FOLDER_DEZARHIVARE, *SUBCALE_UPDATE)
	if os.path.isdir(tinta):
		shutil.rmtree(tinta, ignore_errors=True)
	os.makedirs(tinta, exist_ok=True)
	if candidat["tip"] == "zip":
		_extrageZip(candidat, tinta, oprit, progres)
	else:
		_copiazaDosar(candidat, tinta, oprit, progres)
	return tinta


# -------------------------------------------------------------- verification steps, shown once per second

PAS_COPIERE, PAS_SUME, PAS_SIMULARE = 1, 2, 3
PASI_VERIFICARE = 3


def _durataText(secunde):
	"""“45 s”, “3 min”: elapsed or remaining time, rounded up to the minute after one minute."""
	secunde = max(1, int(secunde + 0.999))
	if secunde < 60:
		return _("%d s") % secunde
	return _("%d min") % ((secunde + 59) // 60)


def _textProcent(progres, trecut):
	"""“45 % (110 of 245 MB). About 2 min left.”; percentage only when total is known, remaining time after 3 s."""
	total = int((progres or {}).get("total") or 0)
	gata = min(int((progres or {}).get("gata") or 0), total)
	if total <= 0:
		return ""
	mb = 1024 * 1024
	text = _("%d %% (%d din %d MB).") % (gata * 100 // total, gata // mb, (total + mb - 1) // mb)
	if gata >= total:
		return text
	if trecut >= 3 and gata > 0:
		return text + " " + _("Mai durează cam %s.") % _durataText((total - gata) * trecut / float(gata))
	return text + " " + _("Se măsoară viteza stickului…")


def textPas(pas, progres=None, trecut=0, punct_numai_citire=""):
	"""Top screen text (and web page message) while step `pas` (PAS_*) is running; `trecut` in seconds."""
	if pas == PAS_COPIERE:
		if punct_numai_citire:
			text = _("Pasul 1 din 3: pe stick se poate numai citi, deci copiez software-ul într-un dosar curat pe „%s”.") % punct_numai_citire
		else:
			text = _("Pasul 1 din 3: se copiază software-ul într-un dosar curat.")
		procent = _textProcent(progres, trecut)
		return text + (" " + procent if procent else "")
	if pas == PAS_SUME:
		text = _("Pasul 2 din 3: se verifică dacă software-ul este întreg (sumele de control).")
		procent = _textProcent(progres, trecut)
		return text + (" " + procent if procent else "")
	# during simulation the text does not change: the ofgwrite window stays on top of the interface and shows the steps itself, and
	# an interface redraw during this can shift the displayed screen page
	return _("Pasul 3 din 3: programul de instalare verifică software-ul. Nu se instalează nimic pe receptor.") + " " + \
		_("De obicei durează sub un minut; după %d minute se oprește singură. EXIT o oprește oricând.") % (LIMITA_SIMULARE_S // 60)


# -------------------------------------------------------------- TV screen after a stopped simulation

FBIOGET_VSCREENINFO = 0x4600
FBIOPUT_VSCREENINFO = 0x4601
FBIO_SET_MANUAL_BLIT = 0x40014621  # _IOW('F', 0x21, __u8), as in lib/gdi/fb.cpp
FB_ACTIVATE_ALL = 64
LOC_ACTIVATE = 84  # in struct fb_var_screeninfo (160 bytes): after 8 fields, 4 x fb_bitfield and nonstd
CALE_FB = "/dev/fb0"


def citesteEcranul(cale=CALE_FB):
	"""Screen mode (struct fb_var_screeninfo) before simulation; None if it cannot be read. ofgwrite -n places
	its window over the interface, changing the mode (more pages, different page shown) and restores it only
	when finished."""
	try:
		import fcntl
		fd = os.open(cale, os.O_RDWR)
		try:
			return bytes(fcntl.ioctl(fd, FBIOGET_VSCREENINFO, bytes(160)))
		finally:
			os.close(fd)
	except Exception as e:
		print("[HdsSoftwareUpdate] modul ecranului nu s-a citit: %s" % e)
		return None


def punEcranulLaLoc(salvat, cale=CALE_FB):
	"""After a stopped simulation: the previous screen mode, as at the normal end of ofgwrite (close_framebuffer: FB_ACTIVATE_ALL,
	then without manual blit). Do not discard; True if successful."""
	if not salvat or len(salvat) < 160:
		return False
	try:
		import fcntl
		import struct
		date = bytearray(salvat)
		struct.pack_into("=I", date, LOC_ACTIVATE, FB_ACTIVATE_ALL)
		fd = os.open(cale, os.O_RDWR)
		try:
			fcntl.ioctl(fd, FBIOPUT_VSCREENINFO, bytes(date))
			try:
				fcntl.ioctl(fd, FBIO_SET_MANUAL_BLIT, b"\x00")
			except OSError:
				pass
		finally:
			os.close(fd)
		return True
	except Exception as e:
		print("[HdsSoftwareUpdate] modul ecranului nu s-a pus la loc: %s" % e)
		return False


def redeseneazaTotEcranul():
	"""The entire screen is redrawn on the next paint (like when changing resolution): the stopped ofgwrite window
	otherwise remains drawn over the interface where our screen does not cover (test on the test receiver, 11.11.2026)."""
	try:
		from enigma import getDesktop
		desktop = getDesktop(0)
		desktop.resize(desktop.size())
		# web page shutdown does not go through hide()/show() on the TV: painting is requested here
		desktop.paint()
	except Exception as e:
		print("[HdsSoftwareUpdate] redesenarea ecranului: %s" % e)


def _marimePachet(candidat):
	"""Bytes to copy to the clean folder (the entire zip, or package files from the folder)."""
	if candidat["tip"] == "zip":
		return os.path.getsize(candidat["cale_zip"])
	total = 0
	for nume_scurt in NUME_PACHET:
		cale = os.path.join(candidat["cale_update"], nume_scurt)
		if os.path.isfile(cale):
			total += os.path.getsize(cale)
	return total


def _fisiereGasiteDeOfgwrite(iesire):
	"""(kernels, systems): paths announced by ofgwrite at “Found kernel file:” and for system files (“Found rootfs file:”,
	“Found tar.xz rootfs file:”, “Found nfi file:”), in the order from the output (ofgwrite.c, find_image_files)."""
	nuclee, sisteme = [], []
	for rand in (iesire or "").splitlines():
		rand = rand.strip()
		for inceput, lista in (("Found kernel file: ", nuclee), ("Found rootfs file: ", sisteme),
				("Found tar.xz rootfs file: ", sisteme), ("Found nfi file: ", sisteme)):
			if rand.startswith(inceput):
				lista.append(rand[len(inceput):].strip())
	return nuclee, sisteme


def _ofgwriteAGasitPachetul(iesire, dosar):
	"""True only if the simulation found exactly one kernel and one system, i.e., kernel.bin and rootfs.tar.bz2 from `dosar`
	(ofgwrite writes the path after realpath)."""
	nuclee, sisteme = _fisiereGasiteDeOfgwrite(iesire)
	if len(nuclee) != 1 or len(sisteme) != 1:
		return False
	try:
		baza = os.path.realpath(dosar)
	except (OSError, ValueError):
		baza = dosar
	# A second mount of the USB device will not preserve this path after pivot_root.
	for line in (iesire or "").splitlines():
		if line.strip().startswith("Found mountpoint for rootfs file:"):
			mount = posixpath.normpath(line.split(":", 1)[1].strip())
			if not mount.startswith("/") or mount == "/" or not (baza == mount or baza.startswith(mount + "/")):
				return False
	return os.path.normpath(nuclee[0]) == os.path.normpath(os.path.join(baza, NUME_KERNEL)) and \
		os.path.normpath(sisteme[0]) == os.path.normpath(os.path.join(baza, NUME_ROOTFS))


def _citesteCmdline(cale=None):
	try:
		with open(cale or CALE_CMDLINE) as f:
			return f.read(4096)
	except (IOError, OSError, ValueError):
		return ""


def campCmdline(cmdline, cheie):
	"""Value of the first "key=..." word from /proc/cmdline, or "" """
	for cuvant in (cmdline or "").split():
		if cuvant.startswith(cheie + "="):
			return cuvant[len(cheie) + 1:]
	return ""


def subdosarRadacina(cmdline=None):
	"""rootsubdir= from /proc/cmdline (first Viper 4K, V10: "linuxrootfs1"), only letters, digits and _; "" when
	missing (V20, V30, V40) or malformed. Without `cmdline`, /proc/cmdline. is read"""
	v = campCmdline(_citesteCmdline() if cmdline is None else cmdline, "rootsubdir")
	return v if re.match(r"^[A-Za-z0-9_]{1,40}$", v) else ""


# WHERE TO WRITE (USI, 16.11.2026; space71, SatFan 3085, Uclan Ustym 4K PRO): always the currently running
# location, read from /proc/cmdline.. Until 0.7.6, any root on USB/UUID and any kexec boot stopped with “Image is
# running from an external disk”, and on multi-boot locations where other images write carelessly. Arguments are those
# used by other OE-Alliance images when writing the image, read in ofgwrite 5.0.4 (our recipe commit, 9ef59e0):
#   - single kernel-system pair: -r -k (ofgwrite finds partitions itself);
#   - memory location with rootsubdir (SF8008, Ustym 4K PRO, first Viper 4K): -r -k -mN;
#   - memory location of kexec boot (Vu+ 4K): -r<root partition> -k -mN. Without -r<partition>, at kexec=1 ofgwrite takes the
#     root from current root= (ofgwrite.c, “use kexec rootfs mode”), and the kernel is the <location>/zImage file;
#   - kexec location from USB/HDD (rootsubdir=<model>/linuxrootfsN, root=/dev/sdXN found by initramfs): as above, plus
#     -s<model>/linuxrootfs, the location folder;
#   - stick location of multi-boot with STARTUP (manufacturer STARTUP_5/6 on SF8008 and Ustym 4K PRO: root=/dev/sda2
#     kernel=/dev/sda1, without rootsubdir): -r<sda2> -k<sda1> -m0 (m0 = without subdirectory verification). Remains
# stopped, with the previous text: root on a USB disk on a receiver WITHOUT multi-boot (it is unknown what boots next,
# and ofgwrite would write to internal memory, a different image than the one running), kexec Recovery (flash root with
# STARTUP*), a location with a common kernel in memory and system on USB, and any unknown form. The package must not reside on
# the partition being written to (refuzTinta; the root is already guarded by Tools/MediuImagine).
_BLOC_EMMC = r"/dev/mmcblk0p[1-9][0-9]*"
_PARTITIE_USB = re.compile(r"^/dev/(sd[a-z])([1-9][0-9]?)$")
_SUBDOSAR_KEXEC_USB = re.compile(r"^(?:([A-Za-z0-9_-]{1,40})/)?linuxrootfs([1-9][0-9]?)$")
_EXTERNE = ("/dev/sd", "/dev/nvme", "/dev/mmcblk1", "/dev/disk/", "/dev/mapper/", "UUID=", "PARTUUID=")


def _discExternPornire(dispozitiv):
	from Tools.BlockDevices import isInternalMmcPartition
	if dispozitiv.startswith("/dev/mmcblk"):
		return not isInternalMmcPartition(dispozitiv)
	return dispozitiv.startswith(_EXTERNE)


def _textDiscExtern():
	return _("Imaginea rulează de pe un disc extern. Pornește imaginea din memoria internă și verifică din nou.")


def _textLocNesigur():
	return _("Slotul pornit din memoria internă nu poate fi stabilit sigur. Instalarea este oprită.")


def _pornireMultipla():
	"""True on receivers with multi-boot (bootoptions with STARTUP_N, kexec, flag scheme): SystemInfo["HdsMultiboot"],
	calculated at boot by Components/HdsPornireMultipla.available. Any error: False (thus refusal)."""
	try:
		from Components.SystemInfo import SystemInfo
		return bool(SystemInfo.get("HdsMultiboot"))
	except Exception as eroare:
		print("[HdsSoftwareUpdate] pornirea multipla: %s" % eroare)
		return False


def _tintaKexec(p):
	"""The kexec location currently running (kexec=1): from memory or USB/HDD. ValueError for Recovery and unknown forms."""
	sub, root, nucleu = p.get("rootsubdir", ""), p.get("root", ""), p.get("kernel", "")
	# some initramfs do not leave kernel= in the command line (Components/HdsPornireMultipla._currentKexec); when present, it is the location's own
	nucleu_bun = nucleu.lstrip("/") in ("", sub + "/zImage")
	if p.get("rootfstype", "ext4") == "ext4" and nucleu_bun:
		m = re.fullmatch(r"linuxrootfs([1-9])", sub)
		if m and re.fullmatch(_BLOC_EMMC, root):
			return {"fel": "kexec", "argumente": "-r%s -k -m%s" % (root[len("/dev/"):], m.group(1)), "subdosar": sub,
				"radacina": root, "nucleu": "/oldroot_remount/%s/zImage" % sub, "loc": m.group(1)}
		m = _SUBDOSAR_KEXEC_USB.fullmatch(sub)
		if m and _PARTITIE_USB.fullmatch(root):
			argumente = "-r%s -k" % root[len("/dev/"):]
			if m.group(1):
				argumente += " -s%s/linuxrootfs" % m.group(1)
			return {"fel": "kexec_usb", "argumente": "%s -m%s" % (argumente, m.group(2)), "subdosar": sub,
				"radacina": root, "nucleu": "/oldroot_remount/%s/zImage" % sub, "loc": m.group(2)}
	if _discExternPornire(root):
		raise ValueError(_textDiscExtern())
	raise ValueError(_textLocNesigur())


# BOOT GUARD (boot reports 761249 and 486541, Octagon SF8008 with 11 locations on stick): at the stick location,
# -r<sdaM> -k<sdaK> come directly from the command line's root= and kernel=, and the writing program writes exactly those partitions.
# Another image's tool may leave in STARTUP the kernel of one location with the system of another (kernel=/dev/sda3 of STARTUP_6
# with root=/dev/sda10 of STARTUP_9); if the interface boots like this, the installation would put our kernel over the kernel
# of location 6, and the simulation would pass. Writing therefore starts only when the current pair is indeed that of a STARTUP_N,
# read only (Components/HdsPornireMultipla.startupuriCitite and locPornit). Without STARTUP_N read: refusal. STARTUP is not
# repaired here (writing to the boot partition, the decision is separate).
class RefuzPornire(ValueError):
	"""Boot guard refusal: text for the user and diagnosis (HdsPornireMultipla.locPornit, plus the read key)."""

	def __init__(self, text, diagnostic=None):
		ValueError.__init__(self, text)
		self.diagnostic = diagnostic or {}


def _textPornireNeclara():
	return _("Pornirea receptorului este neclară. Instalarea este oprită.")


def _startupuriPornire():
	"""STARTUP_N from the boot partition, read-only (HdsPornireMultipla.startupuriCitite); None when they cannot
	be read or on any error. Tests replace it, like _multiBoot."""
	try:
		from Components import HdsPornireMultipla
		return HdsPornireMultipla.startupuriCitite()
	except Exception as eroare:
		print("[HdsSoftwareUpdate] fisierele de pornire: %s" % eroare)
		return None


_gardaJurnal = [None]


def _jurnalGarda(text):
	"""A line in the interface log, only when it changes (New image from internet window asks for the location
	every half second)."""
	if text != _gardaJurnal[0]:
		_gardaJurnal[0] = text
		print("[HdsSoftwareUpdate] garda pornirii: %s" % text)


def _gardaPornireStick(p):
	"""Stick location (_targetLocUsb): passes only when the currently booted kernel and system belong to the same STARTUP_N;
	otherwise RefuzPornire with the reason for the user (see BOOT GUARD)."""
	fisiere = _startupuriPornire()
	if not fisiere:
		_jurnalGarda("fisierele STARTUP_N nu se pot citi, deci nu se scrie")
		raise RefuzPornire(_textPornireNeclara(), {"citit": False})
	try:
		from Components import HdsPornireMultipla
		d = dict(HdsPornireMultipla.locPornit(p, fisiere), citit=True)
		pe_stick = _(HdsPornireMultipla.PE_STICK)
	except Exception as eroare:
		_jurnalGarda("%s" % eroare)
		raise RefuzPornire(_textPornireNeclara(), {"citit": False})
	_jurnalGarda("kernel=%s root=%s; locurile nucleului %s, ale sistemului %s, locul %s; STARTUP_N fara forma stiuta %s" % (
		p.get("kernel", ""), p.get("root", ""), d["nucleu"], d["sistem"], d["loc"] or "-", d.get("fara_forma", [])))
	if d["loc"]:
		return d
	if d["amestec"]:
		# two sentences: what happened and what the user should do (the internet window puts them in two boxes)
		locuri = {"nucleu": d["nucleu"][0], "sistem": d["sistem"][0]}
		d["motiv"] = _("Instalarea este oprită: receptorul a pornit cu nucleul locului %(nucleu)s și cu sistemul locului "
			"%(sistem)s, deci ar scrie peste nucleul locului %(nucleu)s.") % locuri
		d["ajutor"] = _("Alege locul %(sistem)s la Meniu > Standby și repornire > Repornește în altă imagine, apoi încearcă "
			"din nou.") % locuri
		raise RefuzPornire("%s %s" % (d["motiv"], d["ajutor"]), d)
	raise RefuzPornire("%s %s." % (pe_stick, _("Instalarea este oprită")), d)


def _tintaLocUsb(p, multiboot):
	"""Stick location of multi-boot with STARTUP (root=/dev/sdXM kernel=/dev/sdXK on the same disk, without rootsubdir),
	only on a multi-boot receiver; None otherwise."""
	root, nucleu = p.get("root", ""), p.get("kernel", "")
	r, k = _PARTITIE_USB.fullmatch(root), _PARTITIE_USB.fullmatch(nucleu)
	if "rootsubdir" in p or p.get("rootfstype", "ext4") != "ext4" or not r or not k or r.group(1) != k.group(1) or \
			r.group(2) == k.group(2):
		return None
	if not (_pornireMultipla() if multiboot is None else multiboot):
		return None
	_gardaPornireStick(p)
	return {"fel": "usb", "argumente": "-r%s -k%s -m0" % (root[len("/dev/"):], nucleu[len("/dev/"):]), "subdosar": "",
		"radacina": root, "nucleu": nucleu, "loc": ""}


def _radacinaMutataDeInitramfs(root, mounts="/proc/mounts", oaspete="/etc/.guest"):
	"""USB1 (27.11.2026): ZGEMMA H8.2H Plus / SE booted from stick. The kernel's initramfs from mtd8 reads STARTUP from the stick
	and moves the root to the stick (ext4, linuxrootfsN), but /proc/cmdline remains root=ubi0:rootfs. Without this guard,
	the installation started from the image on the stick would write to internal memory (mtd8, mtd9). True when the command line
	says a ubi root, but / is not ubifs, or when initramfs has set /etc/.guest."""
	if not root.startswith("ubi"):
		return False
	if os.path.exists(oaspete):
		return True
	tip = ""
	try:
		with open(mounts) as f:
			for rand in f:
				c = rand.split()
				if len(c) >= 3 and c[1] == "/":
					tip = c[2]
	except (IOError, OSError):
		return False
	return bool(tip) and tip not in ("ubifs", "rootfs")


# LOCATION WITHOUT rootsubdir (MBW0912A, 09.12.2026; AS819, Amiko Viper 4K V40: on 08.12 the menu installation deleted images
# from other locations). On multi-boot chkroot (Amiko Viper 4K V20/V30/V40, Protek 4K X2 and other Dinobots with "others"
# partition; Dreambox DM900/DM920, ET11000 with mmcblk0boot1; Components/HdsPornireMultipla.py, MLB0912A) the command line
# is the bootloader's: root=<system partition>, without rootsubdir. Initramfs mounts the system from
# <partition>/linuxrootfsN, so the booted location is seen ONLY in /proc/self/mountinfo (root field of /). Until A6 the
# "unique" branch gave -r -k without -m, and the writing program (5.0.4, flash_ext4.c) deleted the entire system partition,
# with all its locations. Now:
#   - / from /linuxrootfsN of the partition in root=: ONLY that folder is written, -r<partition> -c<N> -m<N> (the program switches
#     to chkroot mode and deletes and unarchives only linuxrootfsN). The kernel is common to all locations: -k<its partition>
#     is added ONLY when the package kernel differs from the one in the partition (argumenteScriere, read-only), and
#     the final confirmation states it; unknown or unreadable kernel partition = installation stops;
#   - / at the partition root, without other locations with images alongside (linuxrootfsN folders with etc): as before, -r -k;
#   - / at the partition root from root= with other locations alongside: LocNestabilit, installation stops. The user can
#     explicitly choose "entire partition" (Yes/No, No implicit), with the images being deleted; the choice holds only for the
#     same package and same boot (tintaAleasa). A location to choose is not offered: with an image at the partition root,
#     initramfs always boots it, so an image put in a location would not boot;
#   - / mounting unclear, or image booted on a partition other than the one in root= (e.g., a location on a USB disk):
#     LocNestabilit without choice, installation stops (the entire partition from root= would not even be the booted
# location). Without /proc/self/mountinfo (not a receiver: PC tests) the behavior remains as before A6.
CALE_MOUNTINFO = "/proc/self/mountinfo"
_LOC_MONTAT = re.compile(r"/linuxrootfs([1-9][0-9]?)")
_DOSAR_LOC = re.compile(r"linuxrootfs([1-9][0-9]?)")
NUCLEU_MAXIM_COMPARAT = 64 * 1024 * 1024


class LocNestabilit(ValueError):
	"""Booted location cannot be determined reliably on a partition that can hold multiple locations: installation
	stops. `intreg`: "entire partition" target, used ONLY after explicit user choice; `locuri`: images that would be deleted,
	[(N, name)]."""

	def __init__(self, text, intreg, locuri=()):
		ValueError.__init__(self, text)
		self.intreg = intreg
		self.locuri = list(locuri)


def _montareRadacina():
	"""(device, root field) of / mounting (Components/HdsPornireMultipla.montareRadacina: last mount on /, without
	“rootfs”); ("", "") when it cannot be understood; None when /proc/self/mountinfo does not exist (not a receiver).
	Tests replace it."""
	if not os.path.exists(CALE_MOUNTINFO):
		return None
	try:
		from Components.HdsPornireMultipla import montareRadacina
		return montareRadacina()
	except Exception as eroare:
		print("[HdsSoftwareUpdate] montarea lui /: %s" % eroare)
		return ("", "")


def _locuriLaRadacina(dosar="/"):
	"""Locations with an image next to the image booted at the partition root: [(N, image name)] for linuxrootfsN
	folders in `dosar` that have etc (as in Components/HdsPornireMultipla._locuriChkroot: without etc = empty location,
	does not matter). None on read error. Read-only; tests replace it."""
	try:
		nume = sorted(os.listdir(dosar))
	except OSError:
		return None
	rez = []
	for n in nume:
		m = _DOSAR_LOC.fullmatch(n)
		cale = os.path.join(dosar, n)
		if m and not os.path.islink(cale) and os.path.isdir(os.path.join(cale, "etc")):
			try:
				from Components.HdsPornireMultipla import numeImagine
				imagine = numeImagine(cale)
			except Exception:
				imagine = ""
			rez.append((int(m.group(1)), imagine or n))
	return sorted(rez)


def _nucleuComun(p):
	"""Common kernel partition on chkroot: kernel= from command line (internal partition), otherwise “kernel” from
	blkdevparts, otherwise GPT partition named “kernel” (sysfs, without blkid); "" when unknown."""
	nucleu = p.get("kernel", "")
	if re.fullmatch(_BLOC_EMMC, nucleu):
		return nucleu
	try:
		from Components import HdsPornireMultipla
		dev, _m = HdsPornireMultipla.dispozitivPartitie(p.get("blkdevparts", ""), "kernel")
		dev = dev or HdsPornireMultipla._partitieNume("kernel", cuBlkid=False)
	except Exception as eroare:
		print("[HdsSoftwareUpdate] partitia nucleului: %s" % eroare)
		dev = ""
	return dev if dev and re.fullmatch(_BLOC_EMMC, dev) else ""


def _textLocuriAlaturi(locuri):
	lista = ", ".join(_("locul %(loc)s: %(imagine)s") % {"loc": n, "imagine": nume} for n, nume in locuri)
	return _("Imaginea pornită acum stă la rădăcina partiției sistemelor, iar pe aceeași partiție mai sunt imagini în alte "
		"locuri (%s). Instalarea ar scrie toată partiția și le-ar șterge. Instalarea este oprită.") % lista


def _textMontareNeclara():
	return _("Nu pot stabili sigur din ce loc rulează imaginea pornită acum, iar instalarea pe toată partiția sistemelor ar "
		"putea șterge imaginile din celelalte locuri. Instalarea este oprită.")


def _tintaFaraSubdosar(p):
	"""Command line without rootsubdir (see LOCATION WITHOUT rootsubdir): “unique”, “chkroot” or LocNestabilit."""
	root = p.get("root", "")
	unic = {"fel": "unic", "argumente": "-r -k", "subdosar": "", "radacina": root, "nucleu": p.get("kernel", ""), "loc": ""}
	montare = _montareRadacina()
	if montare is None:
		return unic
	dev, sub = montare
	# “/dev/root”: root mounted by the kernel itself (without initramfs), i.e., the partition from root=
	if sub == "/" and dev in (root, "/dev/root"):
		locuri = _locuriLaRadacina("/")
		if locuri == []:
			return unic
		if locuri:
			raise LocNestabilit(_textLocuriAlaturi(locuri), dict(unic, fel="intreg"), locuri)
		raise LocNestabilit(_textMontareNeclara(), dict(unic, fel="intreg"))
	m = _LOC_MONTAT.fullmatch(sub or "")
	if m and dev and dev == root and re.fullmatch(_BLOC_EMMC, root) and p.get("rootfstype", "ext4") == "ext4":
		n = m.group(1)
		return {"fel": "chkroot", "argumente": "-r%s -c%s -m%s" % (root[len("/dev/"):], n, n),
			"subdosar": "linuxrootfs" + n, "radacina": root, "nucleu": _nucleuComun(p), "loc": n}
	if dev and dev != root and _discExternPornire(dev):
		# booted image resides on an external disk mounted over the root from root= (reports DM900/DM920 241497, 565117,
		# 287285, 363886: /dev/sda2 or /dev/mmcblk1p1 on /, with /media/ba): writing would take internal memory, a different
		# image than the one booted; same text as for any root on an external disk
		raise ValueError(_textDiscExtern())
	# booted image does not reside on the partition from root= or mounting is not understood: the entire partition from root= would not even be the
	# booted location, so it is not offered
	raise LocNestabilit(_textMontareNeclara(), None)


def tintaAleasa(cmdline, alegere=None, multiboot=None):
	"""tintaScrierii, plus “entire partition” when the user explicitly chose it for this boot: `alegere` is the (cmdline,
	package) pair from the moment of choice, and the "entire" target is given only when cmdline is the same. LocNestabilit otherwise."""
	try:
		return tintaScrierii(cmdline, multiboot)
	except LocNestabilit as e:
		if e.intreg and alegere and alegere[0] == cmdline:
			return e.intreg
		raise


def _nucleuLaFel(fisier, dispozitiv):
	"""True when partition `dispozitiv` starts exactly with the bytes of file `fisier` (package kernel), False when they differ,
	None when one of them cannot be read or the partition is not an internal one. Read-only, in chunks of 1 MiB."""
	if not dispozitiv or not re.fullmatch(_BLOC_EMMC, dispozitiv):
		return None
	try:
		marime = os.path.getsize(fisier)
		if marime <= 0 or marime > NUCLEU_MAXIM_COMPARAT:
			return None
		with open(fisier, "rb") as a, open(dispozitiv, "rb") as b:
			ramas = marime
			while ramas > 0:
				bucata = min(ramas, 1024 * 1024)
				x, y = a.read(bucata), b.read(bucata)
				if len(x) != bucata or len(y) != bucata:
					return None
				if x != y:
					return False
				ramas -= bucata
		return True
	except (IOError, OSError, ValueError):
		return None


def _textNucleuNecitit():
	return _("Nucleul este comun tuturor imaginilor de pe receptor, iar partiția lui nu se poate citi, deci nu știu dacă "
		"trebuie scris. Instalarea este oprită. Nu s-a instalat nimic.")


def argumenteScriere(t, cale_pachet):
	"""Writing arguments for target `t` and package from folder `cale_pachet` -> (arguments, nucleu_scris). For chkroot
	locations -k<common kernel> only when the package kernel differs from the one in the partition (nucleu_scris True/False);
	for other targets t["arguments"] and None. ValueError when the common kernel cannot be compared."""
	if t.get("fel") != "chkroot":
		return t["argumente"], None
	la_fel = _nucleuLaFel(os.path.join(cale_pachet, NUME_KERNEL), t.get("nucleu", ""))
	if la_fel is None:
		raise ValueError(_textNucleuNecitit())
	if la_fel:
		return t["argumente"], False
	return "%s -k%s" % (t["argumente"], t["nucleu"][len("/dev/"):]), True


def locUrmatorChkroot(t):
	"""Location chosen in STARTUP for the next boot, when it is different from the currently booted chkroot location (user chose
	another location and did not reboot): "N"; "" otherwise or on any error. Read-only (boot partition mounted ro and unmounted)."""
	if t.get("fel") != "chkroot":
		return ""
	try:
		from Components import HdsPornireMultipla as M
		boot, demonteaza = M._deschideBoot(None, None, numaiCitire=True)
		if not boot:
			return ""
		try:
			date = M._citeste(os.path.join(boot, M.FISIER_STARTUP), M.MAXIM_STARTUP + 1) or b""
		finally:
			if demonteaza:
				demonteaza()
		m = _DOSAR_LOC.fullmatch(M.parametri(date.decode("ascii", "replace")).get("rootsubdir", ""))
		return m.group(1) if m and m.group(1) != t.get("loc") else ""
	except Exception as eroare:
		print("[HdsSoftwareUpdate] STARTUP de acum: %s" % eroare)
		return ""


def tintaScrierii(cmdline, multiboot=None):
	"""Where the installation writes: the currently running location (see above). Returns {"type", "arguments", "subdir",
	"root", "kernel", "location"}; type: "unique", "memory", "kexec", "kexec_usb", "usb". ValueError with text for the
	user on an unsafe boot. `multiboot`: receiver multi-boot (None = SystemInfo, read only when needed)."""
	# XCB1712A: on the X-CYBER, a guest in the XC chain, the kernel and the slots are shared: nothing is written (HdsPazaModel.oaspeteXC)
	if HdsPazaModel.oaspeteXC():
		print("[HdsSoftwareUpdate] oaspete in lantul XC (X-CYBER): scrierea imaginii oprita")
		raise ValueError(HdsPazaModel.textOaspeteXC())
	chei = ("kernel", "root", "rootsubdir", "kexec", "rootfstype", "blkdevparts")
	campuri = [c.split("=", 1) for c in (cmdline or "").split() if "=" in c]
	if any(sum(k == cheie for k, _v in campuri) > 1 for cheie in chei):
		raise ValueError(_("Pornirea receptorului este neclară. Instalarea este oprită."))
	p = dict(campuri)
	from Components.HdsPazaModel import citesteReguli
	from Tools.BlockDevices import nativeImagePair
	reguli = citesteReguli() or {}
	if reguli.get("machinebuild") in HdsPazaModel.MODELE_SCRIERE_VUPLUS:
		return HdsPazaModel.tintaVuplus(cmdline, reguli)
	if reguli.get("machine") in ("osmio4k", "osmio4kplus", "osmini4k"):
		pereche = nativeImagePair(cmdline, reguli)
		if not pereche:
			raise ValueError(_textLocNesigur())
		nucleu, rad = pereche
		return {"fel": "unic", "argumente": "-r%s -k%s" % (rad[5:], nucleu[5:]), "subdosar": "",
			"radacina": rad, "nucleu": nucleu, "loc": ""}
	if p.get("kexec") == "1":
		return _tintaKexec(p)
	root = p.get("root", "")
	if _radacinaMutataDeInitramfs(root):
		raise ValueError(_textDiscExtern())
	if any(_discExternPornire(d) for d in (root, p.get("kernel", ""))):
		t = _tintaLocUsb(p, multiboot)
		if t:
			return t
		raise ValueError(_textDiscExtern())
	if "rootsubdir" not in p:
		return _tintaFaraSubdosar(p)
	if re.fullmatch(r"linuxrootfs[5-8]", p["rootsubdir"]):
		from Components.HdsPornireMultipla import locGptPornit
		loc_gpt = locGptPornit(cmdline)
		if not loc_gpt:
			raise ValueError(_textLocNesigur())
		loc, kernel, _marime, root, sub = loc_gpt
		return {"fel": "memorie", "argumente": "-r -k -m" + loc, "subdosar": sub, "radacina": root,
			"nucleu": kernel, "loc": loc}
	m = re.fullmatch(r"linuxrootfs([1-4])", p["rootsubdir"])
	if not m or not re.fullmatch(_BLOC_EMMC, root) or not re.fullmatch(_BLOC_EMMC, p.get("kernel", "")) or \
			p.get("kernel") == root or p.get("rootfstype", "ext4") != "ext4":
		raise ValueError(_textLocNesigur())
	return {"fel": "memorie", "argumente": "-r -k -m%s" % m.group(1), "subdosar": p["rootsubdir"], "radacina": root,
		"nucleu": p["kernel"], "loc": m.group(1)}


def _argumenteOfgwrite(cmdline, multiboot=None):
	"""ofgwrite arguments for the currently running location (tintaScrierii); ValueError on unsafe boot."""
	return tintaScrierii(cmdline, multiboot)["argumente"]


def _dispozitivReal(cale):
	try:
		return os.path.normpath(os.path.realpath(cale))
	except (OSError, ValueError):
		return cale


def refuzTinta(t, cale_pachet, verifica=None):
	"""Refusal text when the package resides on a partition being written to (kernel of a location on stick: sda1 at
	STARTUP_5); None otherwise. Location root is already refused by Tools/MediuImagine (same device as /)."""
	tinte = set(_dispozitivReal(d) for d in (t.get("radacina"), t.get("nucleu")) if d and d.startswith("/dev/"))
	if not tinte:
		return None
	try:
		_permis, _motiv, dispozitiv, punct = (verifica or verificaMediuScriere)(cale_pachet)
	except Exception as eroare:
		print("[HdsSoftwareUpdate] partitia pachetului: %s" % eroare)
		dispozitiv = punct = None
	if dispozitiv and t.get("fel") == "kexec_usb" and t.get("subdosar") and \
			_dispozitivReal(dispozitiv) == _dispozitivReal(t.get("radacina") or "") and punct and punct != "/":
		# ASF0312A: at the kexec location on stick, only the location folder is written (-s<model>/linuxrootfs -mN), not the
		# entire partition: package on the same partition passes only outside the <point>/<subdir> folder (and Tools/MediuImagine,
		# KEXEC LOCATION ON STICK, refuses it inside, by inode)
		loc = posixpath.join(posixpath.normpath(punct), t["subdosar"])
		try:
			real = posixpath.normpath(os.path.realpath(cale_pachet))
		except (OSError, ValueError):
			real = loc
		if real != loc and not real.startswith(loc + "/"):
			tinte.discard(_dispozitivReal(t.get("radacina")))
	if not dispozitiv or _dispozitivReal(dispozitiv) not in tinte:
		return None
	return _("Instalarea este oprită: software-ul stă chiar pe partiția în care se instalează (%s). Copiază-l pe alt stick și încearcă din nou. Nu s-a instalat nimic.") % dispozitiv


def _tinteDinIesire(randuri):
	"""{"kernel": set, "rootfs": set}: all destinations announced by ofgwrite (Found/Using cmdLine ... device, Using X as
	... device), from lines already written in lowercase."""
	tinte = {"kernel": set(), "rootfs": set()}
	for rand in randuri:
		m = re.fullmatch(r"(?:found|using) cmdline (kernel|rootfs) device: (\S+)", rand)
		if m:
			tinte[m.group(1)].add(m.group(2))
		m = re.fullmatch(r"using (\S+) as (kernel|rootfs) device", rand)
		if m:
			tinte[m.group(2)].add(m.group(1))
	return tinte


def _simulareLocPornireMultipla(randuri, t):
	"""Kexec locations and stick location (tintaScrierii): simulation must name exactly the kernel and root of the currently running
	location, and nothing else, and the current root must be exactly that (the booted location is written)."""
	if _tinteDinIesire(randuri) != {"kernel": {t["nucleu"].lower()}, "rootfs": {t["radacina"].lower()}}:
		return False
	if "current rootfs is: " + t["radacina"].lower() not in randuri:
		return False
	sloturi = set(r for r in randuri if r.startswith("flashing multiboot partition "))
	subdosare = set(r for r in randuri if r.startswith("current root sub dir is:"))
	if t["fel"] == "usb":
		return "flashing without rootsubdir check" in randuri and not sloturi and subdosare == {"current root sub dir is:"}
	return "kexec mode is: 1" in randuri and sloturi == {"flashing multiboot partition " + t["loc"]} and \
		subdosare == {"current root sub dir is: " + t["subdosar"].lower()}


def _simulareChkroot(randuri, t):
	"""Chkroot location (LOCATION WITHOUT rootsubdir): the program must have switched to chkroot mode, with the current location and written
	location both N (so it stops the interface and deletes only linuxrootfsN), root being the partition of the location and the kernel (the one
	from blkdevparts, and the one given with -k when writing) being the common kernel partition."""
	tinte = _tinteDinIesire(randuri)
	n = t["loc"]
	return bool(t.get("nucleu")) and tinte == {"kernel": {t["nucleu"].lower()}, "rootfs": {t["radacina"].lower()}} and 		"chkroot mode is: 1" in randuri and 		set(r for r in randuri if r.startswith("flashing multiboot partition ")) == {"flashing multiboot partition " + n} and 		set(r for r in randuri if r.startswith("current root sub dir is:")) == {"current root sub dir is: linuxrootfs" + n} and 		"detected slot number from currentslotcode: " + n in randuri and "force e2 stop: enabled" in randuri


def _simulareAratacorect(iesire, cmdline=None, multiboot=None, alegere=None):
	"""OWN verification, from text, that ofgwrite recognized the package — DO NOT trust its
	"success" text (identical in simulation and real writing). Requires explicit
	finding of the kernel, rootfs AND target devices, without any mention of error. With rootsubdir=,
	destinations must be exactly kernel= and root=. The number given
	via -m must correspond to the booted subdirectory. Kexec locations and stick one: _simulareLocPornireMultipla. Chkroot
	location: _simulareChkroot; “entire partition” only with `alegere` (tintaAleasa)."""
	txt = (iesire or "").lower()
	are_kernel = "found kernel file" in txt
	are_rootfs = any(s in txt for s in (
		"found rootfs file", "found ext4 rootfs", "found ext3 rootfs", "found ubi rootfs", "found ubifs rootfs"
	))
	cmdline = _citesteCmdline() if cmdline is None else cmdline
	try:
		t = tintaAleasa(cmdline, alegere, multiboot)
	except ValueError:
		return False
	if (HdsPazaModel.citesteReguli() or {}).get("machinebuild") in HdsPazaModel.MODELE_SCRIERE_VUPLUS:
		return bool(are_kernel and are_rootfs and HdsPazaModel.simulareVuplus(iesire, t))
	subdosar = subdosarRadacina(cmdline)
	if t["fel"] in ("kexec", "kexec_usb", "usb"):
		are_dispozitive = _simulareLocPornireMultipla([r.strip() for r in txt.splitlines()], t)
	elif t["fel"] == "chkroot":
		are_dispozitive = _simulareChkroot([r.strip() for r in txt.splitlines()], t)
	elif subdosar:
		kernel, radacina = campCmdline(cmdline, "kernel"), campCmdline(cmdline, "root")
		randuri = [r.strip() for r in txt.splitlines()]
		tinte = {"kernel": set(), "rootfs": set()}
		for rand in randuri:
			m = re.fullmatch(r"(?:found|using) cmdline (kernel|rootfs) device: (\S+)", rand)
			if m:
				tinte[m.group(1)].add(m.group(2))
			m = re.fullmatch(r"using (\S+) as (kernel|rootfs) device", rand)
			if m:
				tinte[m.group(2)].add(m.group(1))
		sloturi = [r for r in randuri if r.startswith("flashing multiboot partition ")]
		# With -m, the target subdirectory is linuxrootfsN. The Current line shows the
		# boot. The old form Using cmdLine remains readable for already saved tests.
		slot_corect = set(sloturi) == {"flashing multiboot partition " + subdosar[-1]} or \
			(not sloturi and "using cmdline kernel device: " + kernel.lower() in randuri)
		subdosare = {r for r in randuri if r.startswith("current root sub dir is:")}
		are_dispozitive = tinte == {"kernel": {kernel.lower()}, "rootfs": {radacina.lower()}} and \
			slot_corect and subdosare == {"current root sub dir is: " + subdosar.lower()}
	else:
		# Empty MTD fields are normal on eMMC. Require actual, unambiguous destinations.
		tinte = _tinteDinIesire([r.strip() for r in txt.splitlines()])
		kernels, roots = tinte["kernel"], tinte["rootfs"]
		are_dispozitive = len(kernels) == len(roots) == 1 and kernels != roots
		root = t.get("radacina", "")
		if re.fullmatch(_BLOC_EMMC, root):
			are_dispozitive = are_dispozitive and roots == {root}
			kernel = t.get("nucleu", "")
			disk = root.removeprefix("/dev/").rsplit("p", 1)[0]
			table = HdsPazaModel.partitiiDinCmdline(cmdline, disk) or []
			reguli = HdsPazaModel.citesteReguli() or {}
			nume = reguli.get("kernel_name") or "kernel"
			named = {"/dev/%sp%d" % (disk, i) for i, (name, _) in enumerate(table, 1) if name == nume}
			if not kernel and not named and (reguli.get("kernel_part") or "").startswith(disk + "p"):
				kernel = "/dev/" + reguli["kernel_part"]
			if named and (len(named) != 1 or kernels != named):
				return False
			if kernel and kernels != {kernel}:
				return False
			if not all(re.fullmatch(_BLOC_EMMC, dev) for dev in kernels):
				return False
	are_eroare = ("error" in txt) or ("not found" in txt) or ("missing" in txt) or ("no such file" in txt)
	are_eroare = are_eroare or "flashing currently not running image" in txt
	return bool(are_kernel and are_rootfs and are_dispozitive and not are_eroare)


# What ofgwrite says during simulation, in plain human language (Eduard, 04.11.2026: "everything it says must be translated
# into human language"). Meaningless lines are hidden; what is not in the table remains as is, at the end, so no error is lost.
_ANALIZA_FARA_ROST = re.compile(
	r"^(FBIO_|ofgwrite Utility|Author:|Based upon:|Use at your own risk|Don't use it|Flashing (rootfs|kernel)|Flash rootfs|Untar:|"
	r"Delete rootfs|Creating directory|"
	r"Searching image files|Found mounted |Found /proc/mtd|Device:|Using (kernel|rootfs) mtd device|Read /proc/cmdline|"
	r"Kexec mode|Chkroot mode|Current (rootfs|kernel|root sub dir) is:|Syncing filesystem|daemonize|Successfully|Checking E2|"
	r"E2 is stopped|Boxname detect|Flashing multiboot partition|Flashing without rootSubDir|Using user defined slot|Using user defined current slot code|Detected slot number|Current multiboot partition|Force E2 stop)", re.I)


def textNerecunoscut():
	return _("Software-ul nu a fost recunoscut corect de programul de instalare, deci nu se instalează. Pe receptor nu s-a schimbat nimic.")


def textOaspete():
	return _("Imaginea rulează ca oaspete într-un manager de multi-imagine. Instalarea de aici este oprită pentru a proteja imaginile. Folosește managerul din care ai pornit imaginea. Nu s-a scris nimic pe receptor.")


# NEO6 (NBT, TODO 16.11 06:05): started as guest in NeoBoot, the image has /.multinfo in the root (same sign as
# Components/HdsCopieImagine._bootWithoutPartition). ofgwrite refuses anyway, but the user only finds out after simulation, under
# "Found an error and stopped (code 1)". Now the sign is visible on the separate thread, before the clean folder and simulation,
# and the user receives textOaspete() directly (on the TV and web page, via the same screen method).
RADACINA_NEOBOOT = "/"
OASPETE = "oaspete"


def pornitCaOaspete(radacina=None):
	"""True when the image runs as guest in NeoBoot (/.multinfo); file reading, only on the separate thread."""
	return os.path.exists(os.path.join(radacina or RADACINA_NEOBOOT, ".multinfo"))


def pregatesteDacaNuEOaspete(candidat, oprit=None, progres=None):
	"""GUEST under NeoBoot (nothing copied), otherwise the clean package folder (_prepareCleanFolder)."""
	if pornitCaOaspete():
		return OASPETE
	return _pregatesteDosarCurat(candidat, oprit=oprit, progres=progres)


def _analizaRand(rand):
	"""The sentence for an ofgwrite line, "" if there is nothing to tell the user, None if the line is unknown"""
	m = re.match(r"Found (?:tar\.xz )?(kernel|rootfs|nfi) file: (.*)$", rand, re.I)
	if m:
		nume = os.path.basename(m.group(2).strip())
		if m.group(1).lower() == "kernel":
			return _("A găsit nucleul sistemului (%s).") % nume
		return _("A găsit sistemul (%s).") % nume
	m = re.match(r"Found (\w+) rootfs$", rand, re.I)
	if m:
		return _("Programul poate instala sistemul în acest format (%s).") % m.group(1)
	m = re.match(r"Found mountpoint for rootfs file: (.*)$", rand, re.I)
	if m:
		return _("Fișierele stau pe stick (%s).") % os.path.basename(m.group(1).strip())
	m = re.match(r"(?:Found|Using) cmdline (kernel|rootfs) device: (\S+)", rand, re.I)
	gpt = re.fullmatch(r"Using (\S+) as (kernel|rootfs) device", rand, re.I)
	if m or gpt:
		fel, dispozitiv = m.groups() if m else (gpt.group(2), gpt.group(1))
		loc = os.path.basename(dispozitiv)
		# kexec location: kernel is file /oldroot_remount/<loc>/zImage; stick location: partitions /dev/sd*
		kexec = re.match(r"/oldroot_remount/(.+)/zImage$", dispozitiv, re.I)
		if kexec and fel.lower() == "kernel":
			return _("Nucleul se va instala în dosarul %s, lângă sistem.") % kexec.group(1)
		if dispozitiv.startswith("/dev/sd"):
			if fel.lower() == "kernel":
				return _("Nucleul se va instala pe discul USB, pe partiția %s.") % loc
			return _("Sistemul se va instala pe discul USB, pe partiția %s.") % loc
		if fel.lower() == "kernel":
			return _("Nucleul se va instala în memoria internă, pe partiția %s.") % loc
		return _("Sistemul se va instala în memoria internă, pe partiția %s.") % loc
	jos = rand.lower()
	if 'the image runs from neoboot' in jos:
		return textOaspete()
	for semn, text in (
			("no kernel file was found", _("Nu a găsit nucleul sistemului în acest software.")),
			("no rootfs file was found", _("Nu a găsit sistemul în acest software.")),
			("no kernel device was found", _("Nu a găsit locul nucleului în memoria internă.")),
			("no rootfs device was found", _("Nu a găsit locul sistemului în memoria internă.")),
			("rootfs type is unknown", _("Nu recunoaște formatul sistemului.")),
			("kernel file is bigger", _("Nucleul este prea mare pentru locul lui din memoria internă.")),
			("rootfs file is bigger", _("Sistemul este prea mare pentru locul lui din memoria internă."))):
		if semn in jos:
			return text
	return "" if _ANALIZA_FARA_ROST.match(rand) else None


def analizaPeIntelesulOmului(iesire, cod, recunoscut=True):
	"""Text for "See what ofgwrite analyzed": the result, what it found, what is not translated, and that nothing was written"""
	randuri, necunoscute = [], []
	for rand in (iesire or "").splitlines():
		rand = rand.strip()
		if not rand:
			continue
		text = _analizaRand(rand)
		if text is None:
			necunoscute.append(rand)
		elif text and text not in randuri:
			randuri.append(text)
	if cod != 0:
		sus = _("A găsit o eroare și s-a oprit (codul %d).") % cod
	elif recunoscut:
		sus = _("Nu a găsit nicio eroare.")
	else:
		sus = textNerecunoscut()
	rez = [sus] + ["•  " + r for r in randuri]
	if necunoscute:
		rez += ["", _("Alte mesaje ale programului, netraduse:")] + necunoscute
	return "\n".join(rez + ["", _("Aceasta a fost numai o verificare: nu s-a instalat nimic pe receptor.")])


def skinActualizare(latime, inaltime):
	"""Screen skin, calculated at opening for `latime` x `inaltime` (layout is designed for 1920x1080:
	1500x820 window, 28 letters). No skin has a HdsSoftwareUpdate block, so this is used in any skin."""
	def x(v):
		return int(round(v * latime / 1920.0))

	def y(v):
		return int(round(v * inaltime / 1080.0))
	valori = {"fl": x(1800), "fh": y(820), "m": x(30), "cl": x(1740), "dy": y(20), "dh": y(140), "ly": y(170),
		"lh": y(560), "f": y(28), "ih": y(56), "fc": y(20), "by": y(755), "bl": x(360), "bh": y(50), "bf": y(26),
		"b2": x(410), "b3": x(790)}
	return """
	<screen name="HdsSoftwareUpdate" position="center,center" size="%(fl)d,%(fh)d" title="Instalează o imagine de pe USB">
		<widget name="detaliu" position="%(m)d,%(dy)d" size="%(cl)d,%(dh)d" font="Regular;%(f)d" />
		<widget name="lista" position="%(m)d,%(ly)d" size="%(cl)d,%(lh)d" font="Regular;%(f)d" itemHeight="%(ih)d" scrollbarMode="showOnDemand" />
		<widget name="iesire" position="%(m)d,%(ly)d" size="%(cl)d,%(lh)d" font="Console;%(fc)d" scrollbarMode="showOnDemand" />
		<widget name="key_red" position="%(m)d,%(by)d" size="%(bl)d,%(bh)d" zPosition="1" font="Regular;%(bf)d" halign="center" valign="center" backgroundColor="#9f1313" transparent="0" />
		<widget name="key_green" position="%(b2)d,%(by)d" size="%(bl)d,%(bh)d" zPosition="1" font="Regular;%(bf)d" halign="center" valign="center" backgroundColor="#1f771f" transparent="0" />
		<widget name="key_yellow" position="%(b3)d,%(by)d" size="%(bl)d,%(bh)d" zPosition="1" font="Regular;%(bf)d" halign="center" valign="center" backgroundColor="#a08000" transparent="0" />
	</screen>
	""" % valori


class HdsSoftwareUpdate(Screen):

	def __init__(self, session):
		try:
			from enigma import getDesktop
			marime = getDesktop(0).size()
			self.skin = skinActualizare(marime.width(), marime.height())
		except Exception:
			self.skin = skinActualizare(1920, 1080)
		Screen.__init__(self, session)
		self.setTitle(_("Instalează o imagine de pe USB"))
		self._console = Console()
		self._candidati = []
		self._reparari = []   # "Repair" lines at the top of the list: [{"disk", "name", "text"}]
		# USB6: sticks with wrong partition type (tipuriGresite, read on a separate thread)
		self._tipuri = []
		self._lucrareTip = None
		self._lucrareCautare = None
		self._notaTip = ""   # text of the last repair, kept across list redraws
		self._candidatAles = None
		self._ultimaIesire = ""
		self._arataCorect = False
		self._ocupat = False
		self._scriereRealaPornita = False
		self._faza = "cautare"
		# model guard: work on the separate thread (clean folder, then checksums) and file sign (size, time)
		# taken when checksums were good
		self._lucrare = None
		self._opreste = False
		self._semnVerificat = None
		self._analizaVazuta = False
		# card size until _prepareList (read from skin)
		self._latimeRand, self._inaltimeRand, self._scaraRand, self._margineRand = 1688, 124, 1.0, 24
		self._culoriRand = _culoriLista()
		self.onClose.append(self._laInchidere)

		self["detaliu"] = ScrollLabel(_("Se caută software de receptor pe stick și pe disc…"))
		from enigma import eListboxPythonMultiContent
		self["lista"] = MenuList([], content=eListboxPythonMultiContent)
		self["iesire"] = ScrollLabel("")
		self["iesire"].hide()
		self["key_red"] = Button(_("Înapoi"))
		self["key_green"] = Button("")
		self["key_yellow"] = Button(_("Reîncarcă"))

		self["actiuni"] = ActionMap(
			["OkCancelActions", "ColorActions", "DirectionActions"],
			{
				"cancel": self._inapoi,
				"red": self._inapoi,
				"ok": self._ok,
				"green": self._ok,
				"yellow": self._galben,
				"up": self._sus,
				"down": self._jos,
				"left": lambda: self["detaliu"].pageUp(),
				"right": lambda: self["detaliu"].pageDown(),
			}, -2)

		self.onLayoutFinish.append(self._pregatesteLista)
		self.onLayoutFinish.append(self._reincarca)
		getattr(self, "onLayoutFinish", []).append(self._cozileDetaliului)

	def _pregatesteLista(self):
		"""Fonts and card size, from the list width in the skin (on HD theme Satelit 1712 px, at 1920 on screen).
		Text size (Font size) increases both the letters and the card."""
		from enigma import getDesktop, gFont
		lista = self["lista"]
		try:
			import skin
			p = int(skin.getFontScalePercent())
		except Exception:
			p = 100
		scara = getDesktop(0).size().width() / 1920.0
		f = scara * p / 100.0
		self._inaltimeRand = int(88 * f)
		lista.l.setFont(0, gFont(skin.fontHds("Regular"), int(28 * f)))
		lista.l.setFont(1, gFont(skin.fontHds("Regular"), int(23 * f)))
		lista.l.setFont(2, gFont(skin.fontHds("Bold"), int(27 * f)))
		lista.l.setItemHeight(self._inaltimeRand)
		self._scaraRand = f
		latime = lista.instance.size().width()
		self._margineRand = int(24 * scara)
		self._latimeRand = latime - self._margineRand

	def _randPachet(self, c):
		return _intrariPachet(c, self._latimeRand, self._inaltimeRand, self._scaraRand, self._culoriRand, self._margineRand)

	def _randSimplu(self, text):
		return _intrariSimple(text, self._latimeRand, self._inaltimeRand, self._scaraRand, self._culoriRand, self._margineRand)

	def _cozileDetaliului(self):
		"""Enlarged text (Text size over 100 %, Components/HdsMarireText): the top detail also has room for the last
		row tails, from the 10 px free below it (at 125 % they were cut). At 100 % nothing changes."""
		try:
			from Components import HdsMarireText as MT
			from enigma import getDesktop
			MT.locPentruCozi(self["detaliu"].instance, max(1, 10 * getDesktop(0).size().height() // 1080))
		except Exception as e:
			print("[HdsSoftwareUpdate] textul marit: %s" % e)

	# -------------------------------------------------------------- list navigation

	def _detaliuRand(self):
		"""Top of the list, full text for the chosen row, on multiple lines, so it doesn't get cut: it doesn't fit on the card."""
		r = self._reparareSelectata()
		c = self._candidatSelectat()
		text = ""
		if r is not None:
			text = r["text"]
		elif c is not None and not pachetRefuzat(c) and faraLoc(c):
			text = textStickCazut(c)
		elif c is not None and c.get("fel") == FEL_STRAINA:
			text = textImagineStraina(c)
		elif c is not None and (c.get("paza") or (None,))[0] == HdsPazaModel.PACHET_BUN and c["paza"][1]:
			text = c["paza"][1]
		elif self._candidati:
			text = textGasite(len(self._candidati))
		if c is not None and r is None:
			text = detaliuSelectie(c) + "\n" + text
		if text:
			self["detaliu"].setText(text)
		if self._candidati:
			repara = r is not None or (c is not None and not pachetRefuzat(c) and bool(c.get("disc_reparat")))
			self._buton("key_green", _("Repară tipul partiției") if r is not None and r.get("tip") else (
				_("Repară stickul") if repara else _("Verifică software-ul")))
		elif r is not None:
			self._buton("key_green", _("Repară tipul partiției") if r.get("tip") else _("Repară stickul"))
		elif self._reparari:
			self._buton("key_green", "")

	def _sus(self):
		if not self._ocupat and self._faza == "lista":
			self["lista"].up()
			self._detaliuRand()
		elif self._faza in ("verificare", "rezultat"):
			# HDSatelit: simulation output can be longer than its box
			self["iesire"].pageUp()

	def _jos(self):
		if not self._ocupat and self._faza == "lista":
			self["lista"].down()
			self._detaliuRand()
		elif self._faza in ("verificare", "rezultat"):
			self["iesire"].pageDown()

	def _galben(self):
		"""Yellow button: after simulation shows or hides what ofgwrite analyzed; otherwise refreshes the list."""
		if self._scriereRealaPornita:
			return
		if self._faza == "rezultat":
			self._arataAnaliza(not self._analizaVazuta)
		else:
			self._reincarca()

	def _arataAnaliza(self, arata):
		"""What ofgwrite analyzed is only visible when the user asks for it (Eduard, 04.11.2026)."""
		self._analizaVazuta = arata
		if arata:
			self["lista"].hide()
			self["iesire"].show()
			self._buton("key_yellow", _("Ascunde ce a analizat ofgwrite"))
		else:
			self["iesire"].hide()
			self["lista"].show()
			self._buton("key_yellow", _("Vezi ce a analizat ofgwrite"))

	def _inapoi(self):
		"""Back / EXIT. After simulation returns to the list. During copying to the clean folder and checksums (separate thread)
		it closes the screen: _onClose stops the thread at the next chunk. During simulation (ofgwrite -n, writes nothing)
		it stops it and returns to the list."""
		if self._ocupat and self._faza == "verificare":
			self._oprireSimulare()
			return
		if self._faza == "rezultat" and not self._scriereRealaPornita:
			self._reincarca()
			return
		self._console.killAll()
		self.close()

	def _laInchidere(self):
		self._opreste = True
		self._opresteePas()
		lucrare = self._lucrare
		if self._lucrare is not None:
			self._lucrare.opreste()
			self._lucrare = None
		if getattr(self, "_lucrareTip", None) is not None:
			self._lucrareTip.opreste()
			self._lucrareTip = None
		if getattr(self, "_lucrareCautare", None) is not None:
			self._lucrareCautare.opreste()
			self._lucrareCautare = None
		if not self._scriereRealaPornita:
			elibereazaDupaLucrare(self, lucrare)

	def _oprit(self):
		return self._opreste

	def _buton(self, nume, text):
		"""Text of a colored button; without text the button is not shown (otherwise an empty colored box remains)."""
		self[nume].setText(text)
		if text:
			self[nume].show()
		else:
			self[nume].hide()

	def _marcheazaRefuzat(self, cod, text):
		"""The chosen package row now states the refusal found only after OK (bad checksum, changed files)."""
		c = self._candidatAles
		if c is None or not any(x is c for x in self._candidati):
			return
		c["paza"] = (cod, text)
		asazaPachete(self._candidati)
		self["lista"].setList(self._randuriLista())
		self["lista"].moveToIndex(0)

	# -------------------------------------------------------------- phase 1: search

	def _reincarca(self):
		"""Image list; last row, "Search for receiver software again", refreshes the list with OK (like the yellow button)."""
		if self._ocupat:
			return
		elibereazaActualizarea(self)
		self._faza = "lista"
		self["iesire"].hide()
		self["lista"].show()
		self["detaliu"].setText(_("Se caută software de receptor pe stick și pe disc…"))
		self._ocupat = True
		self._notaCautare = ""
		self["lista"].setList([])
		self._buton("key_green", "")
		try:
			from collections import namedtuple
			Disc = namedtuple("DiscCautare", "mountpoint description device")
			discuri = tuple(Disc(d.mountpoint, getattr(d, "description", ""), getattr(d, "device", None))
				for d in _discuriMontate())
			self._lucrareCautare = HdsPazaModel.LucrareFundal(
				lambda: cautaCandidati(discuri), self._dupaCautare)
		except Exception as eroare:
			self._dupaCautare(None, str(eroare))

	def _dupaCautare(self, candidati, eroare_cautare):
		self._lucrareCautare = None
		if self._opreste:
			return
		self._ocupat = False
		self._candidati = candidati or []
		self._reparari = self._randuriReparare()
		cauta_din_nou = self._randSimplu(_("Caută din nou software de receptor"))
		self._arataLista(eroare_cautare, cauta_din_nou)
		if getattr(self, "_notaCautare", ""):
			self["detaliu"].setText(self._notaCautare)
		self._pornesteTipuri()

	def _arataLista(self, eroare_cautare=None, cauta_din_nou=None):
		"""List and top text, from self._candidates and self._repairs (and after partition type verification)."""
		if cauta_din_nou is None:
			cauta_din_nou = self._randSimplu(_("Caută din nou software de receptor"))
		if self._candidati:
			self["lista"].setList(self._randuriLista())
			self["lista"].moveToIndex(0)
			self["detaliu"].setText(
				textGasite(len(self._candidati))
			)
			self._buton("key_green", _("Verifică software-ul"))
			self._detaliuRand()
		else:
			self["lista"].setList([self._randReparare(r) for r in self._reparari] +
				[self._randSimplu(_("Nu am găsit software de receptor pe stick sau pe disc.")), cauta_din_nou])
			self["lista"].moveToIndex(0)
			if self._reparari:
				self._detaliuRand()
			elif eroare_cautare is not None:
				self["detaliu"].setText(_("Eroare la căutare: %s") % eroare_cautare)
			else:
				self["detaliu"].setText(
					_("Pune un stick cu software de receptor: arhiva .zip de pe site sau dosarul e2/update cu kernel.bin și "
					  "rootfs.tar.bz2. Apoi apasă OK pe „Caută din nou software de receptor”.")
				)
			if not self._reparari:
				self._buton("key_green", "")
		self._buton("key_yellow", _("Reîncarcă"))

	def _randuriReparare(self):
		"""One "Repair" row for each read-only stick with a package that could be installed without another location;
		before them, one for each stick with the wrong partition type (USB6, with "type")."""
		rez = []
		if getattr(self, "_tipuri", None):
			rez = [{"disc": t["disc"], "nume": t.get("punct") or t["disc"], "text": textTipGresit(t), "tip": t}
				for t in self._tipuri]
		for c in self._candidati:
			if not pachetRefuzat(c) and faraLoc(c) and c.get("disc_reparat") and not any(r["disc"] == c["disc_reparat"] for r in rez):
				rez.append({"disc": c["disc_reparat"], "nume": numeMediu(c), "text": textStickCazut(c)})
		return rez

	def _randReparare(self, r):
		if r.get("tip"):
			return self._randSimplu(textRandTip(r["nume"]))
		return self._randSimplu(_("Repară „%s”") % r["nume"])

	def _randuriLista(self):
		return [self._randReparare(r) for r in self._reparari] + [self._randPachet(c) for c in self._candidati] + \
			[self._randSimplu(_("Caută din nou software de receptor"))]

	# -------------------------------------------------------------- partition type on the stick (USB6)

	def _pornesteTipuri(self):
		"""Partition type verification on mounted sticks, on a separate thread (tipuriGresite);
		media list is taken here, on thread enigma2."""
		if self._lucrareTip is not None:
			self._lucrareTip.opreste()
			self._lucrareTip = None
		try:
			puncte = [d.mountpoint for d in _discuriMontate()]
		except Exception as eroare:
			print("[HdsSoftwareUpdate] stickurile pentru tipul partitiei: %s" % eroare)
			return
		self._lucrareTip = HdsPazaModel.LucrareFundal(lambda: tipuriGresite(puncte), self._dupaTipuri)

	def _dupaTipuri(self, rezultat, eroare):
		self._lucrareTip = None
		if eroare:
			print("[HdsSoftwareUpdate] tipul partitiei: %s" % eroare)
		tipuri = rezultat or []
		nota, self._notaTip = getattr(self, "_notaTip", ""), ""
		if tipuri == self._tipuri or self._ocupat or self._faza != "lista":
			return
		self._tipuri = tipuri
		self._reparari = self._randuriReparare()
		self._arataLista()
		if nota:
			self["detaliu"].setText(nota)

	def _reparaTip(self, info):
		"""A single OK: writes the type byte on a separate thread, then reads the list again (and verifies the type again)."""
		if self._ocupat:
			return
		if self._lucrareTip is not None:
			self._lucrareTip.opreste()
		self._ocupat = True
		self["detaliu"].setText(_("Repar tipul partiției de pe stick…"))

		def gata(rezultat, eroare):
			self._lucrareTip = None
			self._ocupat = False
			bun = bool(rezultat and rezultat[0])
			text = rezultat[1] if rezultat else _("Tipul partiției nu s-a putut schimba: %s") % eroare
			# after a successful repair the row disappears; after an unsuccessful one it remains, and re-verification (same data)
			# does not redraw the list, so the error text remains at the top
			if bun:
				self._tipuri = []
			self._notaTip = text
			self._reincarca()
			self["detaliu"].setText(text)
		self._lucrareTip = HdsPazaModel.LucrareFundal(lambda: reparaTip(info), gata)

	def _reparareSelectata(self):
		index = self["lista"].getSelectionIndex()
		if 0 <= index < len(self._reparari):
			return self._reparari[index]
		return None

	def _candidatSelectat(self):
		index = self["lista"].getSelectionIndex() - len(self._reparari)
		if self._candidati and 0 <= index < len(self._candidati):
			return self._candidati[index]
		return None

	def _repara(self, disc):
		"""A single OK: same work and same waiting screen as the "Repair" row in Recording location."""
		from Screens.HdsLocInregistrari import pornesteReparare
		pornesteReparare(self.session, disc, self["detaliu"].setText, self._dupaReparare)

	def _dupaReparare(self, reusit=None):
		from Screens.HdsLocInregistrari import textDupaReparare
		self._reincarca()
		text = textDupaReparare(reusit)
		if text:
			# verification failed, was stopped, or timed out (HdsDiscuri.opresteLucru): what the user does next
			if reusit is False:
				text += "\n" + _("Dacă stickul nu se repară, pune alt stick (sau formatează-l pe calculator, cu FAT32), "
					"copiază din nou arhiva de pe site și încearcă iar.")
			self._notaCautare = text
			self["detaliu"].setText(text)

	# -------------------------------------------------------------- phase 2: direct choice and verification

	def _intreaba(self, callback, text, titlu, da, implicit_da, randuri):
		"""A "Yes" / "No" question in its own window (Screens/HdsPazaModel.HdsPazaModelIntrebare)."""
		from Screens.HdsPazaModel import HdsPazaModelIntrebare
		self.session.openWithCallback(callback, HdsPazaModelIntrebare, text, titlu, da=da, implicit_da=implicit_da,
			randuri_mesaj=randuri[0], randuri_tehnic=randuri[1])

	def _ok(self):
		if self._ocupat:
			return
		if self._faza == "lista":
			reparare = self._reparareSelectata()
			if reparare is not None:
				if reparare.get("tip"):
					self._reparaTip(reparare["tip"])
				else:
					self._repara(reparare["disc"])
				return
			candidat = self._candidatSelectat()
			if candidat is None:
				# "Search for receiver software again" (or the "Not found..." row)
				self._reincarca()
				return
			self._semnVerificat = None
			if not pachetRefuzat(candidat) and faraLoc(candidat):
				if candidat.get("disc_reparat"):
					self._repara(candidat["disc_reparat"])
				else:
					self["detaliu"].setText(textStickCazut(candidat))
				return
			if not rezervaActualizarea(self):
				self["detaliu"].setText(textActualizareOcupata())
				return
			if candidat.get("fel") == FEL_STRAINA:
				self._candidatAles = candidat
				self._intreaba(self._dupaConfirmareVerificare, textAvertismentStrain(candidat),
					textScurtStrain(candidat), _("Da, verifică"), False, RANDURI_CONFIRMARE)
				return
			cod, text = candidat.get("paza") or pazaPachet(candidat)
			if cod != HdsPazaModel.PACHET_BUN:
				self._refuzPaza(text, cod)
				return
			self._candidatAles = candidat
			# R25 (analysis "as simple as possible", 09.11.2026): verification writes nothing to the receiver, so OK starts it directly;
			# the only choice remains the last confirmation before writing (with "No" chosen), and the guard remains intact: model,
			# location, simulation, media, and copy
			self._pregatesteSiVerifica()
		elif self._faza == "rezultat" and self._arataCorect and not self._scriereRealaPornita:
			self._intreabaFlashReal()

	def _dupaConfirmareVerificare(self, raspuns):
		if not raspuns or self._candidatAles is None:
			elibereazaActualizarea(self)
			return
		self._pregatesteSiVerifica()

	def _refuzMediu(self, cale):
		"""None if files are on a USB stick (or in RAM); otherwise shows the refusal in the refusal window
		and returns the short refusal text. ofgwrite never starts after a refusal."""
		permis, motiv, dispozitiv, punct = verificaMediuScriere(cale)
		if permis:
			return self._refuzNumeStick(cale)
		if dispozitiv:
			unde = _("%s, montat pe %s") % (dispozitiv, punct)
		else:
			unde = cale
		# ASF0312A (Vu+ Duo 4K SE started from kexec location on stick, 03.12.2026): when the root device is the stick itself, the
		# text no longer says "internal memory": files are in the image started from the stick (location folder)
		peStick = motiv == REFUZ_INTERN and dispozitivUsb(dispozitiv)
		if peStick:
			scurt = _("Instalarea este oprită: fișierele imaginii stau chiar în imaginea pornită acum de pe stick (%s).") % unde
		elif motiv == REFUZ_INTERN:
			scurt = _("Instalarea este oprită: fișierele imaginii stau pe memoria internă a receptorului (%s).") % unde
		elif motiv == REFUZ_LIPSA:
			scurt = _("Instalarea este oprită: nu am putut verifica unde stau fișierele imaginii (%s).") % unde
		else:
			scurt = _("Instalarea este oprită: fișierele imaginii nu stau pe un stick USB (%s).") % unde
		# skin message window has room for three lines; full text goes to the refusal window
		cmdline = _citesteCmdline() if peStick else ""
		if peStick and _radacinaMutataDeInitramfs(campCmdline(cmdline, "root")):
			# REV-UNI-R9 (HDD0312A + ASF0312A): ZGEMMA started from stick. System is in <p2>/linuxrootfsN, and from HDD0312A the same
			# partition is also /media/hdd, where the full copy puts its zip. "Another stick" doesn't help: from the image on the
			# stick it doesn't install at all (tintaScrierii), so the explanation is its own text
			explicatie = _textDiscExtern()
		elif peStick and locKexecStick(dispozitiv, cmdline):
			# kexec location on stick: on the same stick, outside the location folder, it is possible (Tools/MediuImagine)
			explicatie = _(
				"Instalarea scrie peste imaginea pornită, deci ar șterge chiar fișierele pe care le citește și receptorul nu ar mai porni.\n\nCopiază software-ul (kernel.bin, rootfs.tar.bz2, imageversion) într-un dosar de pe stick din afara imaginii pornite (de pildă direct în rădăcina stickului) sau pe alt stick, apoi încearcă din nou. Nu s-a instalat nimic."
			)
		elif peStick:
			# system occupies the entire stick partition: on it there is no location outside the started image
			explicatie = _(
				"Instalarea scrie peste imaginea pornită, deci ar șterge chiar fișierele pe care le citește și receptorul nu ar mai porni.\n\nCopiază software-ul (kernel.bin, rootfs.tar.bz2, imageversion) pe alt stick, introdu-l și încearcă din nou. Nu s-a instalat nimic."
			)
		else:
			explicatie = _(
				"Imaginea trebuie să fie pe un stick USB. Din memoria internă nu se instalează niciodată: instalarea ar șterge chiar fișierele pe care le citește și receptorul nu ar mai porni.\n\nCopiază software-ul (kernel.bin, rootfs.tar.bz2, imageversion) pe un stick USB, introdu stickul și încearcă din nou. Nu s-a instalat nimic."
			)
		from Screens.HdsPazaModel import HdsPazaModelRefuz
		self.session.open(HdsPazaModelRefuz, scurt + "\n" + explicatie.replace("\n\n", "\n"),
			_("Instalarea este oprită"))
		return scurt

	def _refuzNumeStick(self, cale):
		"""None if ofgwrite can write from this stick (a mount with spaces moves itself, here, just before writing);
		otherwise shows in the refusal window what name the user should give the stick and returns the short text. With
		the repaired writing program, spaces also pass."""
		motiv, punct = pregatesteNumeStick(cale)
		if not motiv:
			return None
		nume = os.path.basename(punct or "") or cale
		if motiv == REFUZ_SPATII:
			scurt = _("Instalarea este oprită: numele stickului are spații (%s). Nu s-a instalat nimic.") % nume
		elif motiv == REFUZ_LIPSA:
			scurt = _("Instalarea este oprită: nu am putut verifica unde stau fișierele imaginii (%s).") % cale
		else:
			scurt = _("Instalarea este oprită: numele stickului are semne neacceptate (%s). Nu s-a instalat nimic.") % nume
		explicatie = _("Cu acest nume, instalarea ar șterge sistemul receptorului înainte să citească imaginea.") + "\n" + \
			_("Pune stickul în calculator, schimbă-i numele într-unul fără spații și fără semne (de exemplu "
				"HDSATELIT), apoi introdu-l din nou în receptor.")
		from Screens.HdsPazaModel import HdsPazaModelRefuz
		self.session.open(HdsPazaModelRefuz, scurt + "\n" + explicatie, _("Instalarea este oprită"))
		return scurt

	def _pregatesteSiVerifica(self):
		"""Clean package folder, on a separate thread, then checksums and simulation."""
		candidat = self._candidatAles
		# stick may have dropped after the list was read
		marcheazaMediu(candidat, _discuriMontate())
		if faraLoc(candidat):
			self._reincarca()
			return
		punct = locLucru(candidat)
		refuz = self._refuzMediu(punct)
		if refuz:
			self._eroareInapoiLaLista(refuz)
			return
		try:
			marime = _marimePachet(candidat)
		except OSError as eroare:
			self._eroareInapoiLaLista(_("Nu am putut dezarhiva software-ul: %s") % eroare)
			return
		if not _spatiuSuficient(punct, marime):
			self._eroareInapoiLaLista(_("Spațiu insuficient pe %s pentru dezarhivare.") % punct)
			return
		self._ocupat = True
		self._opreste = False
		progres = {}
		self._pornestePas(PAS_COPIERE, progres, punct if candidat.get("numai_citire") else "")
		self._buton("key_green", "")
		self._buton("key_yellow", "")
		self._lucrare = HdsPazaModel.LucrareFundal(
			lambda: pregatesteDacaNuEOaspete(candidat, oprit=self._oprit, progres=progres),
			lambda cale, eroare: self._dosarGata(candidat, cale, eroare))

	# -------------------------------------------------------------- step and percentage, once per second

	def _pornestePas(self, pas, progres=None, punct=""):
		"""Top text says the step (1-3 of 3), percentage, and remaining time, refreshed once per second; web page reads
		the same text. During simulation, the clock stops it after LIMITA_SIMULARE_S."""
		self._pas = (pas, progres if progres is not None else {}, time.time(), punct)
		self._textPas = None
		ceas = getattr(self, "_ceasPas", None)
		if ceas is None:
			try:
				from enigma import eTimer
				ceas = eTimer()
				try:
					self._legaturaPas = ceas.timeout.connect(self._bataiePas)
				except AttributeError:
					ceas.callback.append(self._bataiePas)
				self._ceasPas = ceas
			except Exception as e:
				print("[HdsSoftwareUpdate] ceasul pasilor: %s" % e)
				ceas = None
		self._bataiePas()
		if ceas is not None:
			ceas.start(1000, False)

	def _opresteePas(self):
		self._pas = None
		ceas = getattr(self, "_ceasPas", None)
		if ceas is not None:
			ceas.stop()

	def _bataiePas(self):
		pas = getattr(self, "_pas", None)
		if pas is None:
			self._opresteePas()
			return
		numar, progres, inceput, punct = pas
		trecut = max(0.0, time.time() - inceput)
		text = textPas(numar, progres, trecut, punct)
		if text != getattr(self, "_textPas", None):
			self._textPas = text
			self["detaliu"].setText(text)
		if numar == PAS_SIMULARE and trecut >= LIMITA_SIMULARE_S:
			self._oprireSimulare(depasita=True)

	def _dosarGata(self, candidat, cale, eroare):
		self._opresteePas()
		self._lucrare = None
		self._ocupat = False
		if cale == OASPETE and not eroare:
			# NEO6: under NeoBoot nothing is copied or simulated; text is that of row NeoBoot from simulation
			self._eroareInapoiLaLista(textOaspete())
			return
		if eroare or not cale:
			# stick dropped to read-only just now: list shows what can be done, instead of the raw error
			marcheazaMediu(candidat, _discuriMontate())
			if candidat.get("numai_citire"):
				self._reincarca()
				return
			self._eroareInapoiLaLista(_("Nu am putut dezarhiva software-ul: %s") % (eroare or "?"))
			return
		candidat["cale_finala"] = cale
		self._pornesteSumele(cale)

	# -------------------------------------------------------------- model guard (Components/HdsPazaModel.py)

	def _refuzPaza(self, text, cod=None):
		"""Guard refusal: at the top a short phrase saying it won't write, full text in the refusal window (skin
		message window only has room for three lines). Nothing starts after it."""
		if cod == REFUZ_COPIE_KEXEC_VECHE:
			sus = scurtRefuzPachet({"paza": (cod, text)}) + ". " + _("Nu s-a instalat nimic pe receptor.")
		elif cod is not None:
			sus = HdsPazaModel.randSusRefuz(cod)
		else:
			sus = text.split("\n")[0]
			nimic = _("Nu s-a instalat nimic pe receptor.")
			if nimic not in sus:
				sus = "%s %s" % (sus, nimic)
		self._eroareInapoiLaLista(sus)
		self._arataRefuzPaza(text)

	def _arataRefuzPaza(self, text):
		from Screens.HdsPazaModel import HdsPazaModelRefuz
		self.session.open(HdsPazaModelRefuz, text)

	def _pornesteSumele(self, cale):
		"""Mark from the package folder against the receiver (fast), then SHA-256 checksums on a separate thread; simulation
		starts only after checksums are good."""
		cod, text, marcaj = HdsPazaModel.verificaPachetLoc(_textMarcaj(os.path.join(cale, NUME_MARCAJ)))
		# The extracted marker takes precedence over the earlier directory listing.
		self._modeleAcceptate = None
		self._candidatAles["modele"] = HdsPazaModel.modeleInstalare(marcaj) if cod == HdsPazaModel.PACHET_BUN else None
		if self._primitDupaAvertisment(cod):
			# without a sign there are no checksums to verify; it is only remembered that files do not change until writing
			self._semnVerificat = (cale, HdsPazaModel.semnFisiere(cale))
			self._porneesteVerificare(cale)
			return
		if cod != HdsPazaModel.PACHET_BUN:
			self._refuzPaza(text, cod)
			return
		self._ocupat = True
		self._opreste = False
		progres = {}
		self._pornestePas(PAS_SUME, progres)
		self._buton("key_green", "")
		self._buton("key_yellow", "")
		semn = HdsPazaModel.semnFisiere(cale)
		self._lucrare = HdsPazaModel.LucrareFundal(
			lambda: HdsPazaModel.sumeSha256(cale, oprit=self._oprit, progres=progres),
			lambda sume, eroare: self._sumeGata(cale, marcaj, semn, sume, eroare))

	def _sumeGata(self, cale, marcaj, semn, sume, eroare):
		self._opresteePas()
		self._lucrare = None
		self._ocupat = False
		if eroare or sume is None:
			self._refuzPaza(_("Software-ul nu s-a putut citi de pe stick (%s).") % (eroare or "?") + "\n" +
				_("Nu s-a instalat nimic pe receptor."))
			return
		gresite = HdsPazaModel.sumeGresite(marcaj, sume)
		if gresite:
			text = HdsPazaModel.textRefuz(HdsPazaModel.REFUZ_SUMA, fisier=gresite)
			self._marcheazaRefuzat(HdsPazaModel.REFUZ_SUMA, text)
			self._refuzPaza(text, HdsPazaModel.REFUZ_SUMA)
			return
		if HdsPazaModel.semnFisiere(cale) != semn:
			text = HdsPazaModel.textRefuz(HdsPazaModel.REFUZ_SCHIMBAT)
			self._marcheazaRefuzat(HdsPazaModel.REFUZ_SCHIMBAT, text)
			self._refuzPaza(text, HdsPazaModel.REFUZ_SCHIMBAT)
			return
		self._semnVerificat = (cale, semn)
		self._porneesteVerificare(cale)

	def _primitDupaAvertisment(self, cod):
		"""Others' image, which the user received after the warning: also without a sign. If it has a sign in the meantime, it enters
		the usual guard."""
		return cod == HdsPazaModel.REFUZ_FARA_MARCAJ and (self._candidatAles or {}).get("fel") == FEL_STRAINA

	def _refuzPazaInainteDeScriere(self, cale):
		"""On thread enigma2, just before copy and init 4: mark, fingerprint, and files unchanged from checksums.
		Returns the refusal text (and shows it), or None."""
		# On NAND we do not start automatic writing, not even from a USB system.
		if HdsPazaModel.nand(HdsPazaModel.citesteReguli()):
			text = _("Instalarea din meniu nu este disponibilă pe acest model. "
				"Folosește arhiva pentru flash și metoda de instalare a receptorului. "
				"Imaginea USB se instalează din managerul de multi-imagine.")
			self._arataRefuzPaza(text)
			return text
		if esteVuplus(self._candidatAles or {}):
			actual = dict(self._candidatAles, marcaj=_textMarcaj(os.path.join(cale, NUME_MARCAJ)))
			if not _scriereVuplusPermisa(actual):
				text = pazaPachet(actual)[1] or HdsPazaModel.textRefuz(HdsPazaModel.REFUZ_VUPLUS)
				self._arataRefuzPaza(text)
				return text
		if (HdsPazaModel.citesteReguli() or {}).get("machinebuild") in HdsPazaModel.MODELE_SCRIERE_VUPLUS:
			try:
				t = tintaScrierii(_citesteCmdline())
				bun = HdsPazaModel.radacinaVuplusConfirmata(t) and _scriereVuplusPermisa(dict(self._candidatAles or {},
					marcaj=_textMarcaj(os.path.join(cale, NUME_MARCAJ))))
			except (ValueError, OSError):
				bun = False
			if not bun:
				text = HdsPazaModel.textRefuz(HdsPazaModel.REFUZ_VUPLUS)
				self._arataRefuzPaza(text)
				return text
		cod, text, _marcaj = HdsPazaModel.verificaPachetLoc(_textMarcaj(os.path.join(cale, NUME_MARCAJ)))
		trece = cod == HdsPazaModel.PACHET_BUN or self._primitDupaAvertisment(cod)
		if cod == HdsPazaModel.PACHET_BUN and HdsPazaModel.modeleInstalare(_marcaj) != getattr(self, "_modeleAcceptate", None):
			trece, text = False, HdsPazaModel.textRefuz(HdsPazaModel.REFUZ_SCHIMBAT)
		if trece and (not self._semnVerificat or self._semnVerificat[0] != cale or
				HdsPazaModel.semnFisiere(cale) != self._semnVerificat[1]):
			text = HdsPazaModel.textRefuz(HdsPazaModel.REFUZ_SCHIMBAT)
			trece = False
		if trece:
			return None
		self._arataRefuzPaza(text)
		return text.split("\n")[0]

	def _eroareInapoiLaLista(self, mesaj):
		"""Back in the list, with `mesaj` at the top; green and yellow buttons return (list is the same)."""
		elibereazaActualizarea(self)
		self._faza = "lista"
		self["iesire"].hide()
		self["lista"].show()
		self["detaliu"].setText(mesaj)
		self._buton("key_green", _("Verifică software-ul") if self._candidati else "")
		self._buton("key_yellow", _("Reîncarcă"))

	def _blocheazaScrierea(self, mesaj):
		self._arataCorect = False
		self["detaliu"].setText(mesaj)
		self._buton("key_green", "")

	# -------------------------------------------------------------- phase 3: verification (ofgwrite -n)

	def _porneesteVerificare(self, cale_pachet, loc_masurat=False):
		self._pornireVerificata = None
		refuz = self._refuzMediu(cale_pachet)
		if refuz:
			self._eroareInapoiLaLista(refuz)
			return
		cmdline = _citesteCmdline()
		try:
			tinta = tintaAleasa(cmdline, self._alegereIntreg(cale_pachet))
		except LocNestabilit as eroare:
			self._arataCorect = False
			if eroare.intreg:
				self._intreabaIntreg(eroare, cmdline, cale_pachet)
			else:
				self._eroareInapoiLaLista(str(eroare) + " " + _("Nu s-a instalat nimic pe receptor."))
			return
		except ValueError as eroare:
			self._arataCorect = False
			self._eroareInapoiLaLista(str(eroare))
			return
		if (HdsPazaModel.citesteReguli() or {}).get("machinebuild") in HdsPazaModel.MODELE_SCRIERE_VUPLUS and \
				not HdsPazaModel.radacinaVuplusConfirmata(tinta):
			self._eroareInapoiLaLista(HdsPazaModel.textRefuz(HdsPazaModel.REFUZ_VUPLUS))
			return
		refuz = refuzTinta(tinta, cale_pachet)
		if refuz:
			self._arataCorect = False
			self._eroareInapoiLaLista(refuz)
			return
		try:
			# MBW0912A: at the chkroot location the common kernel is written only when the package's is different (LOCATION WITHOUT rootsubdir)
			argumente, self._nucleuScris = argumenteScriere(tinta, cale_pachet)
		except ValueError as eroare:
			self._arataCorect = False
			self._eroareInapoiLaLista(str(eroare))
			return
		self._tintaSimulata = tinta
		if not loc_masurat and self._masoaraLocul(cale_pachet, argumente):
			return
		self._argumenteVerificate = argumente
		self._cmdlineVerificare = cmdline
		self._faza = "verificare"
		self._ocupat = True
		self["iesire"].hide()
		self["lista"].show()
		self["iesire"].setText("")
		self["lista"].setList([self._randPachet(self._candidatAles)] if self._candidatAles else [])
		self._buton("key_green", "")
		self._buton("key_yellow", "")
		comanda = "%s -n %s %s" % (CALE_OFGWRITE, argumente, shlex.quote(cale_pachet))
		# each simulation has its own number: the response of a stopped one (EXIT or too long), arrived late, no longer changes anything
		self._simulareNr = getattr(self, "_simulareNr", 0) + 1
		# and the simulation puts its window over the interface ("Check only, nothing is written", "Step 1 of 2"): its texts in the
		# human language (error 1201). ePopen does not receive the environment, so ofgwrite reads the file written
		# here (/tmp/.ofgwrite-texte); at any error the file is deleted and the window remains in English, as before
		try:
			from Components.HdsTexteOfgwrite import scrieTexteOfgwrite
			scrieTexteOfgwrite()
		except Exception as eroare:
			print("[HdsSoftwareUpdate] textele programului de instalare (verificarea): %s" % eroare)
		self._ecranInainte = citesteEcranul()
		self._pornestePas(PAS_SIMULARE)
		self._console.ePopen(comanda, self._verificareGata, ("simulare", self._simulareNr))

	def _masoaraLocul(self, cale_pachet, argumente):
		"""Room for the new system, asked before the one that runs is erased (VAL2712A, Components/HdsLocImagine.py). False: surely enough
		room, the simulation starts at once, as before. True: the archive is read once to its end, on a separate thread, with the
		percentage of step 2 and EXIT as at the sums; the verification goes on by itself, from its beginning, only when it fits."""
		try:
			from Components.HdsLocImagine import sigur, text, verifica
			if sigur(argumente, cale_pachet):
				return False
		except Exception as eroare:
			print("[HdsSoftwareUpdate] locul sistemului nou: %s" % eroare)
			return False
		self._ocupat = True
		self._opreste = False
		progres = {}
		self._pornestePas(PAS_SUME, progres)
		self._buton("key_green", "")
		self._buton("key_yellow", "")
		self._lucrare = HdsPazaModel.LucrareFundal(
			lambda: text(verifica(argumente, cale_pachet, None, self._oprit, lambda n, total: progres.update(gata=n, total=total),
				jurnal=lambda rand: print("[HdsSoftwareUpdate] %s" % rand))),
			lambda motiv, eroare: self._loculGata(cale_pachet, motiv, eroare))
		return True

	def _loculGata(self, cale_pachet, motiv, eroare):
		self._opresteePas()
		self._lucrare = None
		self._ocupat = False
		if eroare:
			print("[HdsSoftwareUpdate] locul sistemului nou nu s-a putut masura: %s" % eroare)
		if motiv:
			self._arataCorect = False
			self._eroareInapoiLaLista(motiv)
			return
		self._porneesteVerificare(cale_pachet, True)

	def _alegereIntreg(self, cale_pachet):
		"""Express choice "entire partition" (MBW0912A, LOCATION WITHOUT rootsubdir), only for this package: (cmdline, package)
		or None."""
		a = getattr(self, "_intregAles", None)
		try:
			return a if a and a[1] == os.path.realpath(cale_pachet) else None
		except (OSError, ValueError):
			return None

	def _intreabaIntreg(self, eroare, cmdline, cale_pachet):
		"""LocNestabilit: installation is stopped; user can expressly choose the entire partition (No implicit). On receiver and
		web page (adapter answers the same question)."""
		def raspuns(da):
			if da and self._candidatAles is not None and not self._scriereRealaPornita:
				self._intregAles = (cmdline, os.path.realpath(cale_pachet))
				self._porneesteVerificare(cale_pachet)
			else:
				self._intregAles = None
				self._eroareInapoiLaLista(str(eroare) + " " + _("Nu s-a instalat nimic pe receptor."))
		text = str(eroare) + "\n" + _("Poți instala totuși pe toată partiția sistemelor, dar imaginile din celelalte locuri se "
			"șterg definitiv. Instalez pe toată partiția?")
		self._intreaba(raspuns, text, _("Instalarea este oprită"), _("Da, instalează pe toată partiția"), False,
			RANDURI_CONFIRMARE)

	def _infoLoc(self):
		"""What the last confirmation says about location (textUltimaConfirmare, `loc`): chkroot location (both common kernel and
		the location chosen for next boot) or entire partition chosen expressly; None for other targets."""
		cale = (self._candidatAles or {}).get("cale_finala") or ""
		try:
			t = tintaAleasa(_citesteCmdline(), self._alegereIntreg(cale))
		except ValueError:
			return None
		if t.get("fel") == "chkroot":
			return {"fel": "chkroot", "loc": t["loc"], "nucleu": getattr(self, "_nucleuScris", None),
				"urmator": locUrmatorChkroot(t)}
		if t.get("fel") == "intreg":
			return {"fel": "intreg"}
		return None

	def _oprireSimulare(self, depasita=False):
		"""EXIT during simulation, or simulation longer than LIMITA_SIMULARE_S: ofgwrite -n writes nothing, so it
		stops anytime. Screen mode is restored (ofgwrite's window remained over the interface, which seemed
		frozen), and the user returns to the list with a message in simple words."""
		if self._faza != "verificare" or not self._ocupat:
			return
		self._opresteePas()
		self._simulareNr = getattr(self, "_simulareNr", 0) + 1
		self._console.killAll()
		punEcranulLaLoc(getattr(self, "_ecranInainte", None))
		self._ecranInainte = None
		redeseneazaTotEcranul()
		self._ocupat = False
		self._arataCorect = False
		self._pornireVerificata = None
		self.hide()
		self.show()
		if depasita:
			print("[HdsSoftwareUpdate] simularea a trecut de %d s: oprita" % LIMITA_SIMULARE_S)
			mesaj = _("Verificarea nu s-a terminat în %d minute și am oprit-o. Nu s-a instalat nimic pe receptor. "
				"Stickul poate fi prea lent sau poate avea erori: încearcă din nou, ori cu alt stick.") % (LIMITA_SIMULARE_S // 60)
		else:
			mesaj = _("Ai oprit verificarea. Nu s-a instalat nimic pe receptor.")
		self._eroareInapoiLaLista(mesaj)

	def _verificareGata(self, iesire, retval, extra_args=None):
		if isinstance(extra_args, tuple) and len(extra_args) == 2 and extra_args[0] == "simulare" and \
				extra_args[1] != getattr(self, "_simulareNr", 0):
			print("[HdsSoftwareUpdate] raspunsul unei simulari oprite (cod %s), lasat deoparte" % retval)
			return
		self._opresteePas()
		self._ecranInainte = None
		self._ocupat = False
		self._faza = "rezultat"
		# installer, even during verification, clears the screen when finished: without this only the changed texts remained, on black
		self.hide()
		self.show()
		self._ultimaIesire = iesire or _("(fără nicio ieșire de la ofgwrite)")
		cale = (self._candidatAles or {}).get("cale_finala") or ""
		cmdline = _citesteCmdline()
		self._arataCorect = retval == 0 and \
			_simulareAratacorect(self._ultimaIesire, cmdline, alegere=self._alegereIntreg(cale)) and \
			getattr(self, "_cmdlineVerificare", cmdline) == cmdline and \
			_ofgwriteAGasitPachetul(self._ultimaIesire, cale)
		self._pornireVerificata = (cmdline, os.path.realpath(cale)) if self._arataCorect else None
		self._arataAnaliza(False)
		print("[HdsSoftwareUpdate] simularea, cod %s:\n%s" % (retval, self._ultimaIesire))
		self["iesire"].setText(analizaPeIntelesulOmului(iesire, retval, self._arataCorect))
		if self._arataCorect:
			self["detaliu"].setText(_("Software-ul a fost recunoscut corect: nucleul, sistemul și partițiile lor au fost găsite. Apasă OK sau Verde ca să îl instalezi pe receptor."))
			self._buton("key_green", _("Instalează pe receptor"))
		else:
			self["detaliu"].setText(textNerecunoscut())
			self._buton("key_green", "")

	# -------------------------------------------------------------- phase 4: informed confirmation and real writing

	def _intreabaFlashReal(self):
		"""Last confirmation, in the question window, with "No" chosen: simple text at the top, folder for Maintenance
		Mode and smaller package, below."""
		refuz = HdsPazaModel.refuzLocScriere(getattr(self, "_tintaSimulata", None))
		if refuz:
			return self._blocheazaScrierea(refuz)
		inregistrare = False
		try:
			inregistrare = bool(self.session.nav.getRecordings())
		except Exception:
			pass
		modele = self._candidatAles.get("modele")
		text = textUltimaConfirmare(self._candidatAles, inregistrare, self._textRecuperare(), subdosarRadacina(),
			discUsbTinta(), loc=self._infoLoc())
		raspunde = self._dupaConfirmareFlashReal
		if modele:
			text = HdsPazaModel.textModeleInstalare(modele) + "\n" + text
			raspunde = lambda da: self._dupaConfirmareFlashReal(da, modele)
		self._intreaba(raspunde, text, _("Ultima confirmare"), _("Da, instalează acum"), False,
			(12, 4) if modele else RANDURI_CONFIRMARE)

	def _textRecuperare(self):
		"""Phrase with the folder on the stick where it looks for Maintenance Mode, calculated as
		showiframe (Components/HdsRecuperare.py, without reading internal memory). Empty in emulator or if something
		drops: confirmation never stops because of it."""
		try:
			from Components import HdsRecuperare
			if not HdsRecuperare.seAplica():
				return ""
			return HdsRecuperare.textConfirmare(HdsRecuperare.calculeaza()) + "\n\n"
		except Exception:
			return ""

	def _dupaConfirmareFlashReal(self, raspuns, modele=None):
		if raspuns is not True or self._candidatAles is None or self._scriereRealaPornita:
			return
		cale_pachet = self._candidatAles["cale_finala"]
		self._modeleAcceptate = modele
		refuz = self._refuzMediu(cale_pachet) or self._refuzPazaInainteDeScriere(cale_pachet)
		if refuz:
			self._blocheazaScrierea(refuz)
			return
		self._scriereRealaPornita = True  # a single real write per screen opening

		mountpoint = locLucru(self._candidatAles)
		self._copieVuplus = None
		if _copieCompletaVerificata(self._candidatAles, cale_pachet):
			# full copy already has its settings: without copying the current ones, so also without restoring them at the first boot
			self._pornesteScrierea(cale_pachet, mountpoint, _("Copia completă se pune înapoi exact cum a fost făcută; "
				"setările de acum nu se copiază."))
			return
		_bazaCanalelor("copie")
		folder_backup, fisiere_copiate, eroare_backup = _creeazaBackupSetari(mountpoint)
		vuplus = (HdsPazaModel.citesteReguli() or {}).get("machinebuild") in HdsPazaModel.MODELE_SCRIERE_VUPLUS
		copii = []
		eroare_backup = eroare_backup or (_copieCompleta(mountpoint, copii) if vuplus else _copieCompleta(mountpoint))
		if vuplus and not eroare_backup and (len(copii) != 1 or not _verificaCopieVuplus(copii[0], mountpoint)):
			eroare_backup = "copia nu mai este verificabila"
		if eroare_backup:
			if (HdsPazaModel.citesteReguli() or {}).get("machinebuild") in HdsPazaModel.MODELE_SCRIERE_VUPLUS:
				self._scriereRealaPornita = False
				self._blocheazaScrierea(_("Copia setărilor nu a trecut verificarea. Verifică stickul și încearcă din nou. Nu s-a instalat nimic pe receptor."))
				return
			# failed copy: writing waits for user response; implicit "No"
			self.session.openWithCallback(
				self._dupaIntrebareFaraCopie,
				MessageBox,
				_("Copia de siguranță nu s-a putut face (%s).\n\nContinui fără copie? Lista de canale, setările și datele canalelor se pierd la instalare.") % eroare_backup,
				MessageBox.TYPE_YESNO, default=False
			)
			return
		if fisiere_copiate:
			mesaj_backup = _("Setări/canale copiate în %s (%d fișiere).") % (folder_backup, len(fisiere_copiate))
		else:
			mesaj_backup = _("Niciun fișier de setări/canale găsit de copiat (receptor neconfigurat încă); nimic de pierdut.")
		self._copieVuplus = copii[0] if copii else None
		self._pornesteScrierea(cale_pachet, mountpoint, mesaj_backup)

	def _dupaIntrebareFaraCopie(self, raspuns):
		"""Response to "Continue without copy?". "No" (or closing the question) = nothing started; green button remains,
		so writing can be requested again after the stick is repaired."""
		if not raspuns or self._candidatAles is None:
			self._scriereRealaPornita = False
			self["detaliu"].setText(_("Instalarea nu a pornit, pentru că nu există copie de siguranță. Nu s-a instalat nimic pe receptor. Verifică stickul, apoi apasă din nou Verde."))
			return
		self._pornesteScrierea(self._candidatAles["cale_finala"], locLucru(self._candidatAles),
			_("Instalarea continuă fără copie de siguranță, cum ai ales."))

	def _pornesteScrierea(self, cale_pachet, mountpoint, mesaj_backup):
		cale_jurnal = os.path.join(mountpoint, "hds-actualizare-jurnal.txt")
		_hdsAfisajActualizare(True)
		refuz = self._porneesteFlashReal(cale_pachet, cale_jurnal)
		if refuz:
			_hdsAfisajActualizare(False)
			self._scriereRealaPornita = False
			self._blocheazaScrierea(refuz)
			return
		self["detaliu"].setText(
			mesaj_backup + "\n" +
			_("Instalarea a pornit (interfața se poate opri oricând, e normal). Jurnal: %s") % cale_jurnal
		)
		self._buton("key_green", "")
		self._buton("key_yellow", "")

	def _porneesteFlashReal(self, cale_pachet, cale_jurnal):
		"""Real command, DETACHED from this process: "init 4" stops Enigma2 (so this screen too) before ofgwrite
		can write. In new session (start_new_session): init stops the whole process group of enigma2.sh at level
		change, so a command started simply with "&" died with Enigma2, and ofgwrite didn't start: receiver
		remained with black screen, no interface (test on receiver, 04.11.2026). Not Console/ePopen, linked to
		the event loop of this process.
		Returns None if it started, or refusal text if the guard stopped the writing."""
		refuz = self._refuzMediu(cale_pachet) or self._refuzPazaInainteDeScriere(cale_pachet)
		if refuz:
			return refuz
		cmdline = _citesteCmdline()
		try:
			tinta = tintaAleasa(cmdline, self._alegereIntreg(cale_pachet))
		except ValueError as eroare:
			return str(eroare)
		refuz = refuzTinta(tinta, cale_pachet)
		if refuz:
			return refuz
		try:
			argumente, _nucleu = argumenteScriere(tinta, cale_pachet)
		except ValueError as eroare:
			return str(eroare)
		if tinta.get("fel") in ("chkroot", "intreg") and (argumente != getattr(self, "_argumenteVerificate", None) or
				not self._arataCorect or getattr(self, "_pornireVerificata", None) != (cmdline, os.path.realpath(cale_pachet))):
			# MBW0912A: chkroot location (with or without kernel) and entire partition only exactly as they passed verification
			return _("Slotul sau pachetul nu mai corespunde verificării. Verifică din nou software-ul înainte de instalare.")
		vuplus = (HdsPazaModel.citesteReguli() or {}).get("machinebuild") in HdsPazaModel.MODELE_SCRIERE_VUPLUS
		if vuplus and not _copieCompletaVerificata(self._candidatAles or {}, cale_pachet) and (
				not _verificaCopieVuplus(getattr(self, "_copieVuplus", None), locLucru(self._candidatAles))):
			return _("Copia setărilor nu a trecut verificarea. Verifică stickul și încearcă din nou. Nu s-a instalat nimic pe receptor.")
		if (vuplus or " -m" in argumente or getattr(self, "_pornireVerificata", None) is not None) and (not self._arataCorect or
				getattr(self, "_pornireVerificata", None) != (cmdline, os.path.realpath(cale_pachet))):
			return _("Slotul sau pachetul nu mai corespunde verificării. Verifică din nou software-ul înainte de instalare.")
		refuz = HdsPazaModel.refuzLocScriere(tinta)
		if refuz:
			return refuz
		try:
			jurnal = open(cale_jurnal, "wb")
		except OSError as eroare:
			print("[HdsSoftwareUpdate] jurnalul scrierii nu se poate deschide: %s" % eroare)
			return _("Pe stick nu se poate scrie, deci nu pornește instalarea. Pe receptor nu s-a schimbat nimic.")
		env_ofgwrite = None  # program window texts, in human language; without them, English. Command remains the same
		try:
			from Components.HdsTexteOfgwrite import scrieTexteOfgwrite
			env_ofgwrite = scrieTexteOfgwrite()
		except Exception as eroare:
			print("[HdsSoftwareUpdate] textele programului de instalare: %s" % eroare)
		_bazaCanalelor("flash")
		comanda = (
			"echo '[hds] init 4 (opresc Enigma2 ca sa nu concureze cu scrierea)'; "
			"init 4; "
			"sleep 3; "
			"echo '[hds] pornesc scrierea reala'; "
			"%s %s %s; "
			"echo \"[hds] ofgwrite s-a intors, cod: $?\""
		) % (CALE_OFGWRITE, argumente, shlex.quote(cale_pachet))
		with jurnal:
			subprocess.Popen(["/bin/sh", "-c", comanda], stdin=subprocess.DEVNULL, stdout=jurnal, stderr=subprocess.STDOUT,
				close_fds=True, start_new_session=True, env=env_ofgwrite)
		return None
