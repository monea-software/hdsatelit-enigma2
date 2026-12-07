# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Iesirea video pe Dreambox One si Dreambox Two (Amlogic S922X, familia meson64; MES0412A, 04.12.2026).

Driverul Dream de pe aceste receptoare nu face /proc/stb/video (videomode, videomode_choices, videomode_preferred):
iesirea HDMI se schimba prin /sys/class/display/mode, cu nume ca "1080p50hz", iar modurile pe care le ia televizorul
se citesc din /sys/class/amhdmitx/amhdmitx0/disp_cap (cel preferat cu "*"). Components/VideoOutput.py citeste si
scrie numai /proc/stb/video/<nume>; numele acelea se traduc aici, ca ecranele (Setari > Video, asistentul de pornire,
schimbarea dupa canal) sa ramana neschimbate. Dupa o schimbare a modului, stratul video se pune iar pe tot ecranul
(/sys/class/video/axis, in pixelii noului mod). Pe celelalte receptoare activ() e False si nimic nu se schimba.

Raportul imaginii (4:3 / 16:9) il pune lib/driver/avswitch.cpp in /sys/class/video/screen_mode, iar fereastra video
din meniuri lib/gui/evideo.cpp, in /sys/class/video/axis si axis_pip.
"""
import os

DISPLAY_MODE = "/sys/class/display/mode"
DISP_CAP = "/sys/class/amhdmitx/amhdmitx0/disp_cap"
AXA = "/sys/class/video/axis"
PROC_VIDEO = "/proc/stb/video/"
# un mod fara frecventa in nume are frecventa aceasta (ca in VideoOutput.IMPLIED_RATES): 1080p = 1080p 60 Hz
IMPLICIT = {"2160": "60", "1080": "60", "720": "60", "576": "50", "480": "60"}
# modurile iesirii Amlogic pe Two/One, in numele imaginii (lista fixa: driverul nu are fisier cu ele)
MODURI = ("480i", "576i", "480p", "576p", "720p50", "720p", "1080i50", "1080i", "1080p24", "1080p25", "1080p30",
	"1080p50", "1080p", "2160p24", "2160p25", "2160p30", "2160p50", "2160p")
NUMITE = {"pal": "576i50hz", "ntsc": "480i60hz"}
MARIMI = {"480": (720, 480), "576": (720, 576), "720": (1280, 720), "1080": (1920, 1080), "2160": (3840, 2160)}


def activ(radacina=""):
	"""True pe un receptor cu iesirea Amlogic (/sys/class/display/mode) si fara /proc/stb/video/videomode"""
	return os.path.exists(radacina + DISPLAY_MODE) and not os.path.exists(radacina + PROC_VIDEO + "videomode")


def _desparte(mod):
	"""("1080", "p", "50") din "1080p50" sau "1080p50hz"; None pentru alt nume"""
	mod = (mod or "").strip().lower()
	if mod.endswith("hz"):
		mod = mod[:-2]
	i = 0
	while i < len(mod) and mod[i].isdigit():
		i += 1
	if not i or i >= len(mod) or mod[i] not in "ip":
		return None
	rezolutie, scanare, frecventa = mod[:i], mod[i], mod[i + 1:]
	if frecventa and not frecventa.isdigit():
		return None
	return rezolutie, scanare, frecventa


def laNoi(mod):
	"""numele driverului -> numele imaginii: "1080p50hz" -> "1080p50", "1080p60hz" -> "1080p", "576i50hz" -> "576i";
	None pentru ce nu e un mod al nostru (smpte, "null" = iesirea oprita)"""
	parti = _desparte(mod)
	if not parti:
		return None
	rezolutie, scanare, frecventa = parti
	if rezolutie not in IMPLICIT:
		return None
	if not frecventa or frecventa == IMPLICIT[rezolutie]:
		return rezolutie + scanare
	return rezolutie + scanare + frecventa


def laDriver(mod):
	"""numele imaginii -> numele driverului: "1080p50" -> "1080p50hz", "1080p" -> "1080p60hz", "pal" -> "576i50hz";
	None pentru un nume necunoscut"""
	if mod in NUMITE:
		return NUMITE[mod]
	parti = _desparte(mod)
	if not parti:
		return None
	rezolutie, scanare, frecventa = parti
	if rezolutie not in IMPLICIT:
		return None
	return "%s%s%shz" % (rezolutie, scanare, frecventa or IMPLICIT[rezolutie])


def _citeste(cale):
	try:
		with open(cale) as f:
			return f.read()
	except (IOError, OSError):
		return None


def _scrie(cale, text):
	try:
		with open(cale, "w") as f:
			f.write(text)
		return True
	except (IOError, OSError) as err:
		print("[HdsIesireMeson] scrierea %s in %s a cazut: %s" % (text, cale, err))
		return False


def moduriTelevizor(radacina=""):
	"""modurile pe care le ia televizorul (disp_cap), in numele imaginii, cel preferat ("*") primul; [] fara televizor"""
	text = _citeste(radacina + DISP_CAP) or ""
	moduri = []
	preferat = None
	for rand in text.split():
		mod = laNoi(rand.replace("*", ""))
		if not mod or mod not in MODURI or mod in moduri:
			continue
		if "*" in rand and preferat is None:
			preferat = mod
		moduri.append(mod)
	if preferat:
		moduri.remove(preferat)
		moduri.insert(0, preferat)
	return moduri


def citeste(nume, radacina=""):
	"""textul pe care VideoOutput l-ar citi din /proc/stb/video/<nume>; None pentru un fisier care nu exista aici"""
	if nume == "videomode":
		return laNoi(_citeste(radacina + DISPLAY_MODE))
	if nume == "videomode_choices":
		return " ".join(MODURI)
	if nume in ("videomode_preferred", "videomode_edid"):
		moduri = moduriTelevizor(radacina)
		return " ".join(moduri) if moduri else None
	return None


def scrie(nume, valoare, radacina=""):
	"""ce VideoOutput ar scrie in /proc/stb/video/<nume>; True cand a ajuns la driver"""
	if nume != "videomode":
		print("[HdsIesireMeson] %s nu exista pe acest receptor, nescris" % nume)
		return False
	mod = laDriver(valoare)
	if not mod:
		print("[HdsIesireMeson] modul %s nu se cunoaste, nescris" % valoare)
		return False
	if not _scrie(radacina + DISPLAY_MODE, mod):
		return False
	# stratul video pe tot ecranul noului mod
	latime, inaltime = MARIMI.get(_desparte(mod)[0], (1920, 1080))
	_scrie(radacina + AXA, "0 0 %d %d" % (latime - 1, inaltime - 1))
	print("[HdsIesireMeson] iesirea video %s (%s)" % (valoare, mod))
	return True
