# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# salvare.py: downloaded file -> a subtitle next to the movie.
#
# - zip archives (subs.ro, SubDL): the appropriate subtitle is chosen (movie's SxxEyy episode, then SRT, then the largest),
#   with protection against bloated archives (at most MAX_OCTETI unzipped per file, at most MAX_MEMBRI members); RAR and 7z are
#   not opened (unrar is not free), with a message;
# - name: movie name, two-letter language and extension ("movie.ro.srt"), so the image reader
#   (Components/HdsSubtitrariFilm.py) finds it itself and knows its language; an existing file is never overwritten
#   ("movie.ro.2.srt");
# - writing: atomic (.new + os.replace); if the movie folder is not writable (read-only disk, network), in DOSARE_REZERVA,
#   with the path in the message. The
# user's file does not change: bytes are written as they came (encoding is chosen by the reader).

import io
import os
import re
import zipfile

from . import limbi as LB

EXTENSII = (".srt", ".sub", ".ass", ".ssa", ".vtt", ".smi", ".sami", ".txt", ".mpl")
MAX_OCTETI = 5 * 1024 * 1024
MAX_MEMBRI = 200
# (folder, mount point that must exist or None): /media/hdd only if it is actually a mounted disk, otherwise the folder
# would be created on the root in eMMC (and would be hidden later under the disk mounted later)
DOSARE_REZERVA = (("/media/hdd/subtitrari", "/media/hdd"), ("/tmp/hds-subtitrari", None))


def montat(cale):
	"""A mount point actually mounted (/media/hdd can be a link to /run/media/...: ismount on the link gives
	False, so on the real path). Used also by tv.py (channel subtitles folder)."""
	return os.path.ismount(os.path.realpath(cale))


class EroareSalvare(Exception):
	"""Text for the user."""


def _t(text):
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


def _episod(nume):
	m = re.search(r"(?i)S(\d{1,2})[ ._-]?E(\d{1,3})|(\d{1,2})x(\d{2,3})", nume or "")
	if not m:
		return None
	return (int(m.group(1) or m.group(3)), int(m.group(2) or m.group(4)))


def dinArhiva(octeti, nume, film=None):
	"""-> (subtitle bytes, its name). A zip archive is opened; a text file passes as is."""
	if octeti[:4] == b"Rar\x21":       # RAR archive flag
		raise EroareSalvare(_t("Arhiva e RAR; receptorul deschide numai arhive ZIP."))
	if octeti[:6] == b"7z\xbc\xaf\x27\x1c":
		raise EroareSalvare(_t("Arhiva e 7z; receptorul deschide numai arhive ZIP."))
	if octeti[:4] != b"PK\x03\x04":
		if len(octeti) > MAX_OCTETI:
			raise EroareSalvare(_t("Fișierul primit e prea mare pentru o subtitrare."))
		return octeti, nume
	try:
		z = zipfile.ZipFile(io.BytesIO(octeti))
		membri = [m for m in z.infolist()[:MAX_MEMBRI] if not m.is_dir()]
	except (zipfile.BadZipFile, OSError, ValueError):
		raise EroareSalvare(_t("Arhiva primită e stricată."))
	subtitrari = [m for m in membri if os.path.splitext(m.filename)[1].lower() in EXTENSII and 0 < m.file_size <= MAX_OCTETI]
	if not subtitrari:
		interzise = [m for m in membri if os.path.splitext(m.filename)[1].lower() in (".rar", ".7z")]
		if interzise:
			raise EroareSalvare(_t("Arhiva are înăuntru o arhivă RAR sau 7z; receptorul deschide numai ZIP."))
		raise EroareSalvare(_t("Arhiva nu are nicio subtitrare."))
	dorit = _episod((film or {}).get("release") or (film or {}).get("nume"))

	def cheie(m):
		ep = _episod(os.path.basename(m.filename))
		return (
			0 if (dorit and ep == dorit) else (1 if not dorit or ep is None else 2),
			0 if m.filename.lower().endswith(".srt") else 1,
			-m.file_size,
		)
	ales = sorted(subtitrari, key=cheie)[0]
	try:
		with z.open(ales) as f:
			date = f.read(MAX_OCTETI + 1)
	except (zipfile.BadZipFile, OSError, RuntimeError, NotImplementedError):
		raise EroareSalvare(_t("Subtitrarea din arhivă nu se poate citi."))
	if len(date) > MAX_OCTETI:
		raise EroareSalvare(_t("Subtitrarea din arhivă e prea mare."))
	return date, os.path.basename(ales.filename)


def numeFisier(cale_film, limba, nume_sursa, exista=os.path.exists):
	"""New path next to the movie: "movie.ro.srt", or "movie.ro.2.srt" if it already exists."""
	dosar = os.path.dirname(cale_film)
	baza = os.path.splitext(os.path.basename(cale_film))[0]
	ext = os.path.splitext(nume_sursa or "")[1].lower()
	if ext not in EXTENSII:
		ext = ".srt"
	doua = LB.DOUA.get(limba) or "und"
	cale = os.path.join(dosar, "%s.%s%s" % (baza, doua, ext))
	n = 2
	while exista(cale) and n < 100:
		cale = os.path.join(dosar, "%s.%s.%d%s" % (baza, doua, n, ext))
		n += 1
	return cale


def _scrie(cale, octeti):
	nou = cale + ".nou"
	fd = os.open(nou, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
	try:
		rest = octeti
		while rest:
			rest = rest[os.write(fd, rest):]
		os.fsync(fd)
	finally:
		os.close(fd)
	os.replace(nou, cale)


def salveaza(octeti, nume_sursa, cale_film, limba):
	"""-> (written path, message for the user). Next to the movie, otherwise in a backup folder."""
	cale = numeFisier(cale_film, limba, nume_sursa)
	try:
		_scrie(cale, octeti)
		return cale, _t("Subtitrarea s-a salvat lângă film: %s") % os.path.basename(cale)
	except (OSError, IOError):
		try:
			os.unlink(cale + ".nou")
		except OSError:
			pass
	for dosar, montare in DOSARE_REZERVA:
		if montare and not montat(montare):
			continue
		try:
			if not os.path.isdir(dosar):
				os.makedirs(dosar)
			cale = numeFisier(os.path.join(dosar, os.path.basename(cale_film)), limba, nume_sursa)
			_scrie(cale, octeti)
			return cale, _t("Dosarul filmului nu se poate scrie; subtitrarea s-a salvat în %s") % cale
		except (OSError, IOError):
			continue
	raise EroareSalvare(_t("Subtitrarea nu s-a putut salva nicăieri."))
