# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsMedia.py: files shown by the media player (Plugins/Extensions/MediaPlayer) and the photo viewer
# (Plugins/Extensions/PicturePlayer), in a single place for TV screens and the web interface
# (Plugins/Extensions/HdsWebControl/media_web.py, pages /player and /photos).
#
# - Extensions of each screen and the model (regex) of its file list: TV screens take MODEL_PLAYER and
#   MODEL_POZE from here (same models as before, so the TV shows the same files). The web page uses the
#   same extensions, verified on the name suffix.
# - Row order: cheieSortare, same as Components/FileList.sortKey (case-insensitive, no diacritics).
# - Roots for web: mounted disks (harddiskmanager.getMountedPartitions, as a list of devices on the TV), WITHOUT
#   internal memory "/" and nothing from /etc, /home, /root, /proc, /dev, /sys, /tmp, /var, /usr, /bin, /sbin,
#   /lib, /boot (on the TV the player also shows "Internal memory"; it is not reachable from the network).
# - caleSigura: guard for a path from the network (no "." and "..", os.path.realpath under a root, so a
#   symbolic link exiting is refused, only screen extensions).
# - listeazaDosar: folders and files of a folder, as a TV list (all folders, files with screen extension),
#   with size and date. Reads disk: in web interface, runs on a separate thread.
# - fisiereDeSters: what "delete file" from the player menu deletes (MediaPlayer.deleteFile, offlineOperations
#   -> deleteFromDisk from lib/service): a .ts recording with its old pieces (.001, .002 ...), .meta, .ap, .sc, .cuts and
#   .eit (servicedvb.cpp, getListOfFilenames), any other player file with .cuts, the marks and the place where you
#   left off (servicemp3.cpp). Playlists (m3u, pls, e2pls) do not have deletion on TV ("You cannot delete this").
#
# The file imports only os, stat and unicodedata on load: PC tests load it without a receiver. Harddisk and HdsNavigator
# are taken in functions.

import os
import stat
from unicodedata import normalize, combining

# media player: same extensions as its list on the TV (m3u, pls and e2pls are playlists, type 4098)
EXTENSII_PLAYER = ("mp2", "mp3", "ogg", "ts", "wav", "wave", "m3u", "pls", "e2pls", "mpg", "mpeg", "vob", "avi", "divx",
	"m4v", "mkv", "webm", "mka", "flv", "3gp", "ogv", "opus", "aac", "ac3", "dts", "mp4", "m4a", "dat", "flac", "mov", "m2ts")
LISTE_REDARE = ("m3u", "pls", "e2pls")
# photo viewer
EXTENSII_POZE = ("jpeg", "jpg", "jpe", "png", "bmp", "gif")
TIPURI_POZE = {"jpeg": "image/jpeg", "jpg": "image/jpeg", "jpe": "image/jpeg", "png": "image/png", "bmp": "image/bmp",
	"gif": "image/gif"}

MODEL_PLAYER = r"(?i)^.*\.(" + "|".join(EXTENSII_PLAYER) + ")"
MODEL_POZE = r"(?i)^.*\.(" + "|".join(EXTENSII_POZE) + ")"

# labels of picture details (INFO key, Pic_Exif), after the filename, in the order of ePicLoad.getInfo
ETICHETE_EXIF = ("EXIF-Version:", "Make:", "Camera:", "Date/Time:", "Width / Height:", "Flash used:", "Orientation:",
	"User Comments:", "Metering Mode:", "Exposure Program:", "Light Source:", "CompressedBitsPerPixel:",
	"ISO Speed Rating:", "X-Resolution:", "Y-Resolution:", "Resolution Unit:", "Brightness:", "Exposure Time:",
	"Exposure Bias:", "Distance:", "CCD-Width:", "ApertureFNumber:")

MAX_CALE = 1024
# entries read from a folder (a huge folder does not hold the thread indefinitely)
MAX_INTRARI = 5000

INTERZISE = ("/etc", "/home", "/root", "/proc", "/dev", "/sys", "/tmp", "/var", "/usr", "/bin", "/sbin", "/lib", "/boot")
# device order, as in the list on the TV (Components/FileList.STORAGE_ORDER)
ORDINE_DISPOZITIVE = {"usb": 0, "hdd": 1, "card": 2, "dvd": 3, "net": 4, "flash": 5}


def extensie(nume):
	"""Name suffix (without dot, lowercase), or "" without suffix."""
	baza = os.path.basename(nume or "")
	return baza.rsplit(".", 1)[-1].lower() if "." in baza else ""


def cheieSortare(nume):
	"""Row order, same as Components/FileList.sortKey: case-insensitive and no diacritics."""
	return "".join(c for c in normalize("NFKD", nume) if not combining(c)).casefold()


def _parti(cale):
	return cale.replace("\\", "/").split("/") if os.sep == "\\" else cale.split("/")


def interzis(real):
	"""True for a real path where the web interface has no business: system root and its folders."""
	if real == "/":
		return True
	for p in INTERZISE:
		if real == p or real.startswith(p + "/"):
			return True
	# /run is for the system, except /run/media (where sticks with stable names are mounted in /media)
	return real.startswith("/run/") and not real.startswith("/run/media/")


def _partitii():
	from Components.Harddisk import harddiskmanager
	return harddiskmanager.getMountedPartitions()


def radacini(partitii=None, tabel=None):
	"""Disks from which the web interface can choose: [{"path", "real", "name", "type"}], in the order on the TV.
	Without internal memory "/" and without a system location (FORBIDDEN); a disk seen twice (stable name and real
	location) appears once."""
	from Components.HdsNavigator import deviceKind, deviceName, readMountTable
	if partitii is None:
		partitii = _partitii()
	if tabel is None:
		tabel = readMountTable()
	rez = []
	vazute = set()
	for n, p in enumerate(partitii):
		mp = getattr(p, "mountpoint", None)
		if not mp:
			continue
		cale = mp.rstrip("/") or "/"
		if cale == "/":
			continue
		try:
			real = os.path.realpath(cale)
		except (OSError, ValueError):
			continue
		if interzis(real) or real in vazute or not os.path.isdir(real):
			continue
		vazute.add(real)
		fel = deviceKind(cale, getattr(p, "device", None), tabel)
		nume = deviceName(cale, getattr(p, "description", ""), getattr(p, "device", None), fel, tabel)
		rez.append((ORDINE_DISPOZITIVE.get(fel, 9), n, {"cale": cale, "real": real, "nume": nume, "fel": fel}))
	rez.sort(key=lambda x: x[:2])
	return [x[2] for x in rez]


def radacinaPentru(real, rad):
	"""Root (from `rad`) holding the real path `real`, or None."""
	for r in rad:
		if real == r["real"] or real.startswith(os.path.join(r["real"], "")):
			return r
	return None


def caleSigura(cale, rad, extensii=None, dosar=False):
	"""(path, real) if `cale` (Python path from network) is a file with one of `extensii` (or a folder, with folder=True)
	under one of the `rad` roots; otherwise None. No "." and "..", the real path (followed links) must remain under
	the root, and the suffix is required for both the requested and real name."""
	if not cale or len(cale) > MAX_CALE or "\0" in cale or not os.path.isabs(cale):
		return None
	if any(x in (".", "..") for x in _parti(cale)):
		return None
	try:
		real = os.path.realpath(cale)
	except (OSError, ValueError):
		return None
	if interzis(real) or radacinaPentru(real, rad) is None:
		return None
	if dosar:
		return (cale, real) if os.path.isdir(real) else None
	if extensii is not None and (extensie(cale) not in extensii or extensie(real) not in extensii):
		return None
	return (cale, real) if os.path.isfile(real) else None


def listeazaDosar(dosar, extensii, rad=None):
	"""(folders, files, truncated) from `dosar` (Python path): folders = [(name, path)], files = [(name, path, size,
	date)], each in cheieSortare order, like the TV list: all folders, files with one of `extensii`. With `rad`,
	a symbolic link leading outside the roots is not shown. truncated = True if the folder has more than
	MAX_INTRARI entries. None if the folder cannot be read."""
	try:
		nume = os.listdir(dosar)
	except OSError:
		return None
	taiat = len(nume) > MAX_INTRARI
	dosare = []
	fisiere = []
	for n in nume[:MAX_INTRARI]:
		cale = os.path.join(dosar, n)
		try:
			st = os.stat(cale)
		except OSError:
			continue
		if rad is not None and os.path.islink(cale):
			try:
				real = os.path.realpath(cale)
			except (OSError, ValueError):
				continue
			if interzis(real) or radacinaPentru(real, rad) is None:
				continue
		if stat.S_ISDIR(st.st_mode):
			dosare.append((n, cale))
		elif stat.S_ISREG(st.st_mode) and extensie(n) in extensii:
			fisiere.append((n, cale, st.st_size, int(st.st_mtime)))
	dosare.sort(key=lambda x: cheieSortare(x[0]))
	fisiere.sort(key=lambda x: cheieSortare(x[0]))
	return dosare, fisiere, taiat


# recordings (DVB service, lib/service/servicedvb.cpp): files that go with them
EXTENSII_DVB = ("ts",)
INSOTITE_DVB = (".meta", ".ap", ".sc", ".cuts", ".hdsdecodare")
# old parts of a split recording (enigma 1): at most this many
MAX_BUCATI = 999


def fisiereDeSters(real):
	"""Paths the receiver deletes for file `real` (real path, already verified with caleSigura), in the order
	from lib/service, only those that exist: the file, then .001 chunks... (up to the first missing one), .meta,
	.ap, .sc, .cuts, .hdsdecoding, .eit for a .ts recording; the file and .cuts for others. [] for a playlist."""
	ext = extensie(real)
	if ext in LISTE_REDARE or not ext:
		return []
	cai = [real]
	if ext in EXTENSII_DVB:
		for n in range(1, MAX_BUCATI + 1):
			bucata = "%s.%03d" % (real, n)
			if not os.path.isfile(bucata):
				break
			cai.append(bucata)
		cai += [real + x for x in INSOTITE_DVB]
		cai.append(real[:-len(ext) - 1] + ".eit")
	else:
		cai.append(real + ".cuts")
	return [cai[0]] + [c for c in cai[1:] if os.path.lexists(c)]


def pozeDinDosar(dosar):
	"""Picture paths from a folder, in the order of the list on the TV (only names, without reading each file:
	the viewer skips what is not a picture). [] if the folder cannot be read."""
	try:
		nume = os.listdir(dosar)
	except OSError:
		return []
	pastrate = [n for n in nume[:MAX_INTRARI] if extensie(n) in EXTENSII_POZE]
	pastrate.sort(key=cheieSortare)
	return [os.path.join(dosar, n) for n in pastrate]
