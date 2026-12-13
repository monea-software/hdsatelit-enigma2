# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Geometria afisajului frontal, fara motorul de desen sau obiecte ale interfetei."""
import os
import re

MODELE = {"vusolo4k": (480, 320, 32), "vuuno4kse": (400, 240, 32),
	"vuduo4k": (480, 320, 32), "vuduo4kse": (480, 320, 32),
	"gbquad4kpro": (400, 240, 16), "gbquad4k": (400, 240, 16), "gbue4k": (220, 176, 16), "dm900": (400, 240, 16), "dm920": (400, 240, 16),
	"dm820": (96, 64, 16), "vuduo4klite": (400, 240, 16), "vuultimo4k": (800, 480, 32)}


def _citeste(cale):
	try:
		with open(cale, "r", encoding="ascii") as f:
			return f.read(256).strip()
	except (OSError, UnicodeError):
		return ""


def _model():
	try:
		from boxbranding import getMachineBuild
		return getMachineBuild().lower()
	except ImportError:
		model = _citeste("/proc/stb/info/model").lower()
		return "vu" + model if "vu" + model in MODELE else model


def detecteaza(radacina="/proc/stb/lcd", model=None, _citire=None):
	"""Datele driverului au intaietate; modelul e rezerva cand lipsesc."""
	citeste = _citeste if _citire is None else _citire
	model = (_model() if model is None else model).lower().replace(" ", "")
	texte = [citeste(os.path.join(radacina, n)) for n in ("xres", "yres", "bpp")]
	if all(texte):
		for baza in (16, 10):
			try:
				x, y, b = [int(t, baza) for t in texte]
			except ValueError:
				continue
			compact = ((model == "dm820" and (x, y, b) == (96, 64, 16)) or
				(model == "gbue4k" and (x, y, b) == (220, 176, 16)) or
				(model == "dreamtwo" and (x, y) == (240, 80) and b in (16, 24, 32)))
			if compact or (320 <= x <= 1920 and 180 <= y <= 1080 and b in (16, 24, 32)):
				return {"latime": x, "inaltime": y, "bpp": b}
		return None
	marime = MODELE.get(model)
	if marime:
		return {"latime": marime[0], "inaltime": marime[1], "bpp": marime[2]}
	return None


def pregateste():
	"""Fotografie imuabila completa pentru publicarea ulterioara pe GUI.

	Se apeleaza numai de lucrator. None este absenta confirmata de detector,
	nu semnul unei citiri inca neterminate.
	"""
	info = detecteaza()
	return tuple(info[n] for n in ("latime", "inaltime", "bpp")) if info is not None else None


def diagnostic(radacina="/"):
	"""Inventar numai din metadate: un framebuffer nu dovedeste un panou frontal.
	Nu deschide dispozitive, magistrale sau fisiere de identificare personala.
	"""
	def cale(rel):
		return os.path.join(radacina, rel)
	def numar(rel):
		t = _citeste(cale(rel))
		return int(t) if re.fullmatch(r"[0-9]{1,18}", t) else None
	noduri = [rel for rel in ("dev/dbox/lcd0", "dev/dbox/oled0", "dev/lcd0", "dev/vfd", "dev/fb0", "dev/fb1")
		if os.path.exists(cale(rel))]
	frames = []
	for i in range(8):
		rel = "sys/class/graphics/fb%d" % i
		if not os.path.isdir(cale(rel)):
			continue
		item = {"fb": i, "bpp": numar(rel + "/bits_per_pixel"), "stride": numar(rel + "/stride")}
		size = _citeste(cale(rel + "/virtual_size"))
		if re.fullmatch(r"[0-9]{1,5},[0-9]{1,5}", size):
			item["virtual"] = [int(x) for x in size.split(",")]
		driver = os.path.basename(os.path.realpath(cale(rel + "/device/driver")))
		if os.path.islink(cale(rel + "/device/driver")) and re.fullmatch(r"[a-zA-Z0-9_-]{1,40}", driver):
			item["driver"] = driver
		frames.append(item)
	return {"nodes": noduri, "framebuffers": frames, "panel_abi_confirmed": False}

# Duratele de pornire separa asteptarea de CPU, fara texte sau argumente private.
try:
	from Components.HdsMasuraTema import instaleazaMasuratori as _hdsLeagaMasuratori
except ImportError:
	pass
else:
	_hdsLeagaMasuratori(globals(), ['_citeste', '_model', 'detecteaza'])
