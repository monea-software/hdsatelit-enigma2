# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# film.py: what is known about the playing movie for subtitle searching: title and year from the filename
# (without quality, codec, release group), season and episode (S01E02, 1x02), "release" name (filename without
# extension, used to search subs.ro), and OpenSubtitles fingerprint ("moviehash": size plus 64-bit sum of
# the first and last 64 KB, read only from those two chunks, so it works on network movies too).

import os
import re
import struct

BUCATA = 64 * 1024

# words after the title in file names: from here on it is no longer the title
_OPRIRE = re.compile(r"(?i)^(?:\d{3,4}p|2160p|4k|uhd|hdr|hdr10|dv|bluray|blu-ray|bdrip|brrip|dvdrip|dvd|webrip|web-dl|web|"
	r"webdl|hdtv|hdrip|remux|x264|x265|h264|h265|hevc|avc|xvid|divx|aac|ac3|dts|ddp?5\.?1|atmos|proper|repack|"
	r"extended|unrated|limited|internal|multi|dubbed|subbed|ro|rosub|romanian|imax|10bit)$")
_AN = re.compile(r"^(19[2-9]\d|20[0-4]\d)$")
_EPISOD = re.compile(r"(?i)\bS(\d{1,2})[ ._-]?E(\d{1,3})\b|\b(\d{1,2})x(\d{2,3})\b")


def informatii(cale):
	"""-> {"path", "name" (file), "release" (name without extension), "title", "year" (text or ""), "season", "episode"
	(numbers or None)}."""
	nume = os.path.basename(cale or "")
	release = os.path.splitext(nume)[0]
	text = release
	sezon = episod = None
	m = _EPISOD.search(text)
	if m:
		sezon = int(m.group(1) or m.group(3))
		episod = int(m.group(2) or m.group(4))
		text_titlu = text[:m.start()]
	else:
		text_titlu = text
	cuvinte = [c for c in re.split(r"[\s._\[\]()]+", text_titlu) if c]
	titlu = []
	an = ""
	for c in cuvinte:
		if _AN.match(c) and titlu:
			an = c
			break
		if _OPRIRE.match(c) and titlu:
			break
		titlu.append(c)
	if not an:
		for c in cuvinte[len(titlu):]:
			if _AN.match(c):
				an = c
				break
	titlu_text = u" ".join(titlu).strip(" -") or release
	return {"cale": cale, "nume": nume, "release": release, "titlu": titlu_text, "an": an, "sezon": sezon,
		"episod": episod}


def amprenta(cale):
	"""OpenSubtitles fingerprint of the file (16 hexadecimal digits) and its size; (None, size) if the file is smaller
	than 128 KB or cannot be read."""
	try:
		marime = os.path.getsize(cale)
		if marime < 2 * BUCATA:
			return None, marime
		suma = marime
		with open(cale, "rb") as f:
			for pozitie in (0, marime - BUCATA):
				f.seek(pozitie)
				bucata = f.read(BUCATA)
				if len(bucata) < BUCATA:
					return None, marime
				suma += sum(struct.unpack("<%dQ" % (BUCATA // 8), bucata))
		return "%016x" % (suma & 0xFFFFFFFFFFFFFFFF), marime
	except (OSError, IOError, struct.error):
		return None, 0
