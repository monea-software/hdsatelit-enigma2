# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsTemaExterna.py: what a theme written by others needs, only while one is chosen. The theme remains the user's; if it doesn't work,
# the user finds out why on screen and the HD Satelit theme returns automatically, without reboot loops. The module loads only when
# choosing an external theme or with one chosen: with the HD Satelit theme (Classic, Pro) it does not load at all. It imports nothing from
# enigma2 at load (tests on PC).
#
# INCLUDES (puneIncluderile): <include filename="..." conditional="..."/> from the root is replaced, in its place, with the children
# of the included file's root. The file is searched near the one that includes it, then near the theme, then in the themes folder.
# A false condition leaves the include aside; the condition knows BoxInfo/SystemInfo and, like the eval from OE-Alliance, isfile(...)
# and open(...).read() (read only). A broken file, included in a loop or missing without a condition is a broken theme (EroareTema);
# missing with a true condition is skipped, like in
# OE-Alliance. A screen name written in multiple theme files remains only once, the one used by OE-Alliance
# (ecraneCaInOeAlliance: that of the theme file, then the include below); in the same file the first one wins, and between the theme and
# the HD Satelit backup the theme wins, as before.
#
# POSITIONS (rezolvaRelative): position="fill", "e-10", "c-624", "50%", "20*f" and any expression with + - * / and
# parentheses, relative to the parent (TV for a <screen>, screen for its elements). It is calculated on the expression tree,
# without eval; an unknown form remains as is and goes further as before (a row in the log).
#
# FONTS (fontBun, fontRezerva): a file that is not a font stops enigma2 from native code, so header and table are checked before
# addFont. A missing or broken font takes the place of its name with an image font with the same role.
#
# VERIFICATION (verify): before activation, without running anything from the theme: all XML, includes, resolution, fonts, required
# components. What does not belong to essential screens does not stop the theme, but is reported.
#
# ACTIVATION LOG (ACTIVATION): survives receiver reboot. It is written before choice and at each boot with the theme in test;
# without it written, the theme does not activate. After MAX_INCERCARI boots without finishing the test, the theme withdraws.
#
# SCREEN CRASHES (stivaDinTema): three screen errors in 30 seconds withdraw the theme only if at least one passes through the theme
# files (its folder or files of the opkg package that installed it: converters, renderers, its plugin). A plugin that crashes by itself
# (its constructor, whatever the theme) restarts the interface as before, but the user's theme remains (Obsidian-FHD withdrawn by
# OAWeatherOverview, 12.11.2026).
#
# REQUIRED NAMES (ImportComponente, puneNumeLipsa): converters and renderers from HdsConvertoareStraine and HdsRandatoareStraine are seen at import
# with the name from XML only when the file does not exist (a theme package that brings it remains its own and installs without conflict).
#
# PANELS WITH LAYOUT (panouFaraNume): <panel position=... size=...> without a name is a frame: children move relative to it; "left", "right", "top",
# "bottom", "fill" and sizes with "*" divide the remaining space.
#
# REPORT (trimiteRaport): on the plugin reports channel (Components/HdsPluginExtern.py), with theme files, only on thread. The
# sentence about the team is said only after the server response.

import copy
import hashlib
import json
import os
import posixpath
import re
import time
import sys
import xml.etree.ElementTree as ET
from importlib.machinery import EXTENSION_SUFFIXES

ACTIVARE = "/etc/enigma2/hds-tema-activare.json"
MAX_INCERCARI = 3
MAX_ADANCIME = 8
# bar, channel list, menu, settings, windows: without them the skin cannot be used
ESENTIALE = ("InfoBar", "SecondInfoBar", "ChannelSelection", "Menu", "Setup", "MessageBox", "ChoiceBox", "EPGSelection",
	"EventView", "Volume", "VirtualKeyBoard")
DOSAR_FONTURI = "/usr/share/fonts"
DOSAR_PYTHON = "/usr/lib/enigma2/python"
FONTURI_REZERVA = ("HdsRegular.ttf", "HdsBold.ttf", "HdsCond.ttf")
# reserve of a screen: how many missing components relative to elements with source means the skin screen cannot be used
FRACTIE_LIPSA = 2
MAX_ANUNTATE = 40


# what our modules provide, with the name from XML
CONVERTOARE_NOASTRE = frozenset(("CaidInfo2", "EGDescr", "EGVpn", "EMCEventName", "Status",
	"eCryptoInfo", "qatAccess", "qatEcmInfo", "qatServiceInfoEX", "MMTemp", "qatServiceName2", "qatReceiverInfo", "qatRouteInfo", "ExtraInfo", "E2MDBEventInfo", "RaedQuickServName2", "PinguServiceInfo", "FhromaExtra", "ClientsStreaming", "CpuUsage", "CryptoInfo", "EventInfo", "ExtendedServiceInfo", "HddState", "LayoutInfo", "MovieReference",
	"GeminiEvent", "PliExtraInfo", "RotorPosition", "ServiceName2", "ServiceOrbitalPosition", "StreamInfo", "TransponderInfo", "VAudioInfo", "VNetSpeedInfo", "VServiceInfo",
	"SCServicePosition", "AnalogClock", "ConfigEntryTestVisible", "ConverterRotator", "TextCase", "ReceiverInfo", "YWeather", "PumServiceInfos", "AglareServiceInfoEX", "OAWeather", "XWeather", "MSNWeather", "RouteInfo", "MXRouteInfo", "MetrixHDChannelCryptoInfo", "pliCaidDisplay", "MetrixHDRefString", "EMCClockToText", "xtraInfo", "AXBlueRefString", "AXBluePrimeTime",
	"EMCMovieInfo", "EMCServiceTime", "EventRating", "FNCpiLayInfo", "FNCpuUge", "MetrixHDServiceTime", "MetrixHDSTBinfo", "XionHDFServiceInfo",
	"AXBlueServiceName", "AXBlueServiceNameEventNobile", "AXBlueServiceInfo", "AXBlueCryptInfo", "AXBlueEmuInfo", "AXBlueCPUInfo", "AXBlueSTBinfo", "AXBlueBlinkingClock", "AXBlueReceiverInfo",
	"NitroAccess", "NitroBase", "NitroCPU", "NitroSpace", "NitroFHDReceiverInfo", "NitroExtra", "NitroTemp", "NitroMSNWeather", "EventName2", "MaggyEventName", "ServiceInfoEX", "PaxRefString", "PaxCaidDisplay", "pCaidInfo2", "HddSleepingState"))
# RunningText is not here: the image has it as a file (Components/Renderer/RunningText.py), with its options
RANDATOARE_NOASTRE = frozenset(("ScrollLabel", "iBackdrop", "zInfoEvents",
	"qatRunningText", "qatNxtEvnt", "ChannelNumber", "CiModuleControl", "NextEpgInfo", "NextEvents", "PiconBg", "Rectangle", "RegularLabel",
	"VRunningText", "VVolumeText", "VideoSize", "VolumeText", "Volume2Text", "Cover", "AudioIcon", "SingleEpgList", "AnalogClockLCD", "RatingIconLabel", "Bhclock",
	"iPosterX", "MetrixHDXPicon",
	"xtraPoster", "xtraNextEvents", "xtraNxtEvnt", "xtraBanner", "xtraBackdrop", "xtraParental", "xtraStar", "xtraStar2", "xtraLogo", "OAWeatherPixmap", "XWeatherPixmap", "MSNWeatherPixmap", "AXBlueEmptyEpg", "AXBlueNextEvents", "AXBluePrimeTime", "AXBlueRunningText", "AXBlueVolume", "NitroFHDRun", "NitroCI", "NitroRoll", "NitroPiconUni", "MaggyRunningText", "EGPoster", "EGPosterVod", "PosterX", "AglarePosterX"))
MODULE_NOASTRE = {"Converter": ("HdsConvertoareStraine", CONVERTOARE_NOASTRE), "Renderer": ("HdsRandatoareStraine", RANDATOARE_NOASTRE)}
# imports written for Python 2 in files brought by skins ("from Poll import Poll")
IMPORTURI_VECHI = {"Poll": "Components.Converter.Poll", "Converter": "Components.Converter.Converter", "Renderer": "Components.Renderer.Renderer"}


def N_(text):
	return text


class EroareTema(Exception):
	"""A skin that cannot be used; reason = the word from HdsSkinuri (TEXT_MOTIV)."""

	def __init__(self, motiv, detaliu=""):
		Exception.__init__(self, "%s: %s" % (motiv, detaliu))
		self.motiv = motiv
		self.detaliu = detaliu


MOTIV_XML = "xml"
MOTIV_INCLUDE = "include"
MOTIV_REZOLUTIE = "rezolutie"
# board does not receive skin resolution (hi_fb on HiSilicon: at most 1920x1080; Fury-FHD on 2K = 2560x1440, forum 948);
# detail: "<what remained on board>|<what skin requests>", e.g., "1920x1080|2560x1440"
MOTIV_REZOLUTIE_PLACA = "rezolutie_placa"
MOTIV_SCRIERE = "scriere"
MOTIV_DEZINSTALATA = "dezinstalata"
MOTIV_CADERE = "cadere"
MOTIV_ECRANE = "ecrane"
MOTIV_NU_E_SKIN = "nu_e_skin"


def _jurnal(text):
	print("[HdsTemaExterna] %s" % text)


def _t(text, traducere=None):
	if traducere is not None:
		try:
			return traducere(text)
		except Exception:
			return text
	try:
		import builtins
		return builtins._(text)
	except (AttributeError, ImportError, NameError):
		return text


# ------------------------------------------------------------------ includes

# OE-Alliance does eval(conditional) in skin.py, where isfile and pathExists are available, and open is Python's; skins
# written for it choose their files this way (Obsidian-FHD: weather bar only with OAWeather converter on receiver, system
# or skin fonts, styles chosen in its settings). Here only these questions about files are known, with the path given
# as text, and reading a file (open(path).read(), at most CITIRE_CONDITIE characters); nothing is written and nothing is run.
FUNCTII_FISIERE = {"isfile": os.path.isfile, "isdir": os.path.isdir, "exists": os.path.exists, "pathExists": os.path.exists,
	"fileExists": os.path.exists}
CITIRE_CONDITIE = 65536
# a skin asks for a converter or renderer file to know if the receiver has it (Obsidian-FHD: rotor line only with
# RotorPosition); those provided by our modules (MODULE_NOASTRE) have no file, but are on the receiver
_CALE_COMPONENTA = re.compile(r"/usr/lib/enigma2/python/Components/(Converter|Renderer)/(\w+)\.pyc?$")


def _fisierCeruta(functie, cale):
	"""Response to isfile(path) & co.; True also for the file of a component provided by our modules."""
	if functie(cale):
		return True
	m = _CALE_COMPONENTA.search(cale) if functie is not os.path.isdir else None
	return bool(m and m.group(1) in MODULE_NOASTRE and m.group(2) in MODULE_NOASTRE[m.group(1)][1])


def _functieFisier(func):
	"""The requested file function (isfile, os.path.isfile, pathExists...) or None."""
	import ast
	if isinstance(func, ast.Name):
		return FUNCTII_FISIERE.get(func.id)
	if isinstance(func, ast.Attribute) and func.attr in ("isfile", "isdir", "exists") and isinstance(func.value, ast.Attribute) \
			and func.value.attr == "path" and isinstance(func.value.value, ast.Name) and func.value.value.id == "os":
		return FUNCTII_FISIERE[func.attr]
	return None


def _citireFisier(nod, cutie):
	"""File text for open(path).read() or open(path, "r").read(); None when the node is not like that."""
	import ast
	if not (isinstance(nod, ast.Call) and isinstance(nod.func, ast.Attribute) and nod.func.attr == "read" and not nod.args
			and not nod.keywords):
		return None
	d = nod.func.value
	if not (isinstance(d, ast.Call) and isinstance(d.func, ast.Name) and d.func.id == "open" and not d.keywords and 1 <= len(d.args) <= 2):
		return None
	cale = _valoareConditie(d.args[0], cutie)
	mod = _valoareConditie(d.args[1], cutie) if len(d.args) == 2 else "r"
	if not isinstance(cale, str) or mod not in ("r", "rt"):
		raise ValueError("citire nepermisa")
	# a missing file raises the error, as in Python: the condition is then false (conditieIncludere)
	with open(cale, encoding="utf-8", errors="replace") as f:
		return f.read(CITIRE_CONDITIE)


def _valoareConditie(nod, cutie):
	import ast
	if isinstance(nod, ast.Expression):
		return _valoareConditie(nod.body, cutie)
	if isinstance(nod, ast.BoolOp):
		# as in Python: and stops at the first false, or at the first true (an open() after a false isfile is not read)
		sau = isinstance(nod.op, ast.Or)
		for v in nod.values:
			if bool(_valoareConditie(v, cutie)) == sau:
				return sau
		return not sau
	if isinstance(nod, ast.Call) and not nod.keywords and len(nod.args) == 1 and _functieFisier(nod.func) is not None:
		cale = _valoareConditie(nod.args[0], cutie)
		if not isinstance(cale, str):
			raise ValueError("cale nepermisa")
		return _fisierCeruta(_functieFisier(nod.func), cale)
	text = _citireFisier(nod, cutie)
	if text is not None:
		return text
	if isinstance(nod, ast.UnaryOp) and isinstance(nod.op, ast.Not):
		return not _valoareConditie(nod.operand, cutie)
	if isinstance(nod, ast.Compare) and len(nod.ops) == 1:
		a, b = _valoareConditie(nod.left, cutie), _valoareConditie(nod.comparators[0], cutie)
		op = nod.ops[0]
		if isinstance(op, ast.Eq):
			return a == b
		if isinstance(op, ast.NotEq):
			return a != b
		if isinstance(op, (ast.In, ast.NotIn)) and isinstance(b, (tuple, list, str)):
			return (a in b) if isinstance(op, ast.In) else (a not in b)
		raise ValueError("comparatie nepermisa")
	if isinstance(nod, ast.Constant) and isinstance(nod.value, (str, int, float, bool, type(None))):
		return nod.value
	if isinstance(nod, (ast.Tuple, ast.List)):
		return tuple(_valoareConditie(e, cutie) for e in nod.elts)
	if isinstance(nod, ast.Call) and isinstance(nod.func, ast.Attribute) and isinstance(nod.func.value, ast.Name) \
			and (nod.func.value.id, nod.func.attr) in (("BoxInfo", "getItem"), ("SystemInfo", "get"), ("BoxInfo", "get")) \
			and not nod.keywords and 1 <= len(nod.args) <= 2:
		return cutie.getItem(*[_valoareConditie(x, cutie) for x in nod.args])
	# str(...), (...).startswith("7."): only this much from calls; nothing else is run
	if isinstance(nod, ast.Call) and isinstance(nod.func, ast.Name) and nod.func.id == "str" and len(nod.args) == 1 and not nod.keywords:
		return str(_valoareConditie(nod.args[0], cutie))
	if isinstance(nod, ast.Call) and isinstance(nod.func, ast.Attribute) and nod.func.attr in ("startswith", "endswith", "lower", "upper", "strip") and not nod.keywords:
		v = _valoareConditie(nod.func.value, cutie)
		if isinstance(v, str):
			return getattr(v, nod.func.attr)(*[_valoareConditie(x, cutie) for x in nod.args])
	raise ValueError("expresie nepermisa")


def conditieIncludere(expresie, cutie=None):
	"""True if the include is taken (the expression over BoxInfo/SystemInfo and receiver files is true); False for a
	false expression or one we don't know: files made specifically for other images remain aside."""
	try:
		import ast
		if cutie is None:
			from Components.SystemInfo import BoxInfo as cutie
		return bool(_valoareConditie(ast.parse(expresie.strip(), mode="eval"), cutie))
	except Exception as e:
		_jurnal("conditional=%r nu se evalueaza, includerea ramane deoparte (%s)" % (expresie, e))
		return False


def verificaRezolutia(radacina):
	"""EroareTema when the skin requests a resolution that cannot be set (zero or negative): it would stop the display."""
	for c in radacina.findall("output"):
		if str(c.attrib.get("id") or "0") != "0":
			continue
		for r in c.findall("resolution"):
			try:
				bun = int(r.attrib.get("xres") or 720) > 0 and int(r.attrib.get("yres") or 576) > 0
			except ValueError:
				bun = False
			if not bun:
				raise EroareTema(MOTIV_REZOLUTIE, "%s x %s" % (r.attrib.get("xres"), r.attrib.get("yres")))


# RESOLUTION ON BOARD (R2K, 0.7.5): a theme can request an interface larger than what the board driver receives (Fury-FHD with
# "Skin Resolution" 2K requests 2560x1440; hi_fb.ko of HiSilicon receivers refuses any width over 1920, measured on Viper 4K
# V20 on 13.11.2026). At boot, before the theme loads, skin.py asks the board for the theme resolution
# (verificaRezolutiaPlacii, through gMainDC); if the driver refuses it, the theme does not load (it would be drawn on a smaller
# surface: corrupted screen), the interface remains on HD theme Satelit and the user finds out why. The theme choice remains:
# when the theme changes its file (user sets FHD in its settings), it starts automatically on the next restart. What remained on
# the board is remembered in REZOLUTIE_PLACA, so the selector and web page can say before restart (verify, textAvertisment).
REZOLUTIE_PLACA = "/etc/enigma2/hds-rezolutie-placa.json"
LATIME_HDS, INALTIME_HDS = 1920, 1080


def rezolutieCeruta(radacina):
	"""(width, height) from the skin's <output id="0"><resolution>, or None."""
	for c in radacina.findall("output"):
		if str(c.attrib.get("id") or "0") != "0":
			continue
		for r in c.findall("resolution"):
			try:
				return int(r.attrib.get("xres") or 720), int(r.attrib.get("yres") or 576)
			except ValueError:
				return None
	return None


def _rez(t):
	return "%dx%d" % (t[0], t[1])


def citesteRezolutiaPlacii(cale=None):
	"""(width, height) the largest the board supported at a rejection, or None (no rejections yet)."""
	try:
		with open(cale or REZOLUTIE_PLACA, encoding="utf-8") as f:
			d = json.load(f)
		m = d.get("maxim")
		return int(m[0]), int(m[1])
	except Exception:
		return None


def verificaRezolutiaPlacii(radacina, puneRezolutia, cale=None):
	"""skin.py, before loading the chosen skin: puneRezolutia(width, height) requests the resolution of the skin from the tuner and
	returns what it received (gMainDC.resolutionX/Y). EroareTema(MOTIV_REZOLUTIE_PLACA) when the driver refused it. Without <output>
	or when the tuner cannot be queried (puneRezolutia fails, returns None or 0), the skin proceeds as before."""
	cerut = rezolutieCeruta(radacina)
	if cerut is None:
		return
	try:
		primit = puneRezolutia(cerut[0], cerut[1])
	except Exception as e:
		_jurnal("rezolutia %s nu s-a putut cere placii: %s" % (_rez(cerut), e))
		return
	if not primit or not primit[0] or not primit[1]:
		return
	primit = (int(primit[0]), int(primit[1]))
	cale = cale or REZOLUTIE_PLACA
	if primit == cerut:
		# board received it: a stored lower limit is no longer true (new driver).
		m = citesteRezolutiaPlacii(cale)
		if m and (cerut[0] > m[0] or cerut[1] > m[1]):
			try:
				os.remove(cale)
			except OSError:
				pass
		return
	# at boot, the tuner is still in the initial mode of gFBDC (720x576), not the highest it can handle: it also queries
	# 1920x1080 (HD interface Satelit, set anyway immediately after, by loadSkinData), so the user knows the maximum capacity.
	if primit[0] < LATIME_HDS or primit[1] < INALTIME_HDS:
		try:
			p = puneRezolutia(LATIME_HDS, INALTIME_HDS)
			if p and p[0] and p[1]:
				primit = (int(p[0]), int(p[1]))
		except Exception:
			pass
	_jurnal("placa a refuzat %s (driverul interfetei), poate %s: tema nu se incarca" % (_rez(cerut), _rez(primit)))
	if _areUndeScrie(cale):
		try:
			with open(cale, "w", encoding="utf-8") as f:
				json.dump({"maxim": list(primit), "refuzat": list(cerut), "ora": int(time.time())}, f)
		except (IOError, OSError):
			pass
	raise EroareTema(MOTIV_REZOLUTIE_PLACA, "%s|%s" % (_rez(primit), _rez(cerut)))


def depasestePlaca(latime, inaltime, cale=None):
	"""The detail of the refusal ("1920x1080|2560x1440") when a skin of width x height exceeds what the tuner held from a
	previous refusal, otherwise "". Only a warning: at boot, the tuner decides (verificaRezolutiaPlacii)."""
	m = citesteRezolutiaPlacii(cale)
	if not m or not latime or not inaltime or (latime <= m[0] and inaltime <= m[1]):
		return ""
	return "%s|%s" % (_rez(m), _rez((latime, inaltime)))


def caleInclus(fisier, dosare, dosar_teme=None):
	"""The path of the included file or None. `dosare`: next to the one including it, then next to the skin; then the skins folder."""
	if fisier.startswith("/"):
		return fisier if os.path.isfile(fisier) else None
	for d in list(dosare) + ([dosar_teme] if dosar_teme else []):
		if d:
			cale = os.path.join(d, fisier)
			if os.path.isfile(cale):
				return cale
	return None


def _citesteXml(cale):
	"""ET.parse; a skin file with lines in the old language encoding (not UTF-8) is also read, as in skin.py
	(HdsSkinuri.citesteXml); without the module (probes with the file alone), ET.parse as before."""
	try:
		from Components.HdsSkinuri import citesteXml
	except ImportError:
		return ET.parse(cale).getroot()
	return citesteXml(cale)


def puneIncluderile(radacina, dosar_tema, fisier_tema, dosar_teme=None, cutie=None, _lant=None, _vazute=None, _dosar=None, _ordine=None):
	"""Replaces <include> with the children of the included files (and their inclusions). EroareTema for a missing, broken,
	circularly included, or too deeply nested file. A screen with the same name in multiple files remains only once, the one
	used by OE-Alliance (ecraneCaInOeAlliance); in the same file, the first one remains, as before."""
	lant = _lant if _lant is not None else (os.path.realpath(fisier_tema),)
	vazute = _vazute if _vazute is not None else set(lant)
	ordine = [] if _ordine is None else _ordine
	proprii = _primeleDinFisier(radacina)
	for el in list(radacina.findall("include")):
		poz = list(radacina).index(el)
		radacina.remove(el)
		fisier = (el.get("filename") or "").strip()
		conditie = el.get("conditional")
		if not fisier or (conditie and not conditieIncludere(conditie, cutie)):
			continue
		cale = caleInclus(fisier, [_dosar, dosar_tema], dosar_teme)
		if cale is None:
			if conditie:
				# with a true condition and no file: skipped, as in OE-Alliance (a row in the log, skin proceeds).
				_jurnal("include %s: conditia e adevarata, dar fisierul lipseste; se sare" % fisier)
				continue
			raise EroareTema(MOTIV_INCLUDE, fisier)
		real = os.path.realpath(cale)
		if real in lant:
			raise EroareTema(MOTIV_INCLUDE, "%s (se include pe sine)" % fisier)
		if real in vazute:
			continue
		if len(lant) > MAX_ADANCIME:
			raise EroareTema(MOTIV_INCLUDE, "%s (prea adanc)" % fisier)
		try:
			inclus = _citesteXml(cale)
		except Exception as e:
			raise EroareTema(MOTIV_INCLUDE, "%s: %s" % (fisier, str(e)[:160]))
		vazute.add(real)
		if inclus.find("include") is not None:
			puneIncluderile(inclus, dosar_tema, fisier_tema, dosar_teme, cutie, lant + (real,), vazute, os.path.dirname(cale), ordine)
		else:
			ordine.extend(_primeleDinFisier(inclus))
		for i, copil in enumerate(list(inclus)):
			radacina.insert(poz + i, copil)
	ordine.extend(proprii)
	if _ordine is None:
		ecraneCaInOeAlliance(radacina, ordine)


def _primeleDinFisier(radacina):
	"""The screens of a skin file, each name (with its id) only once: the first one, as before for us."""
	vazute, rez = set(), []
	for x in radacina:
		if x.tag != "screen":
			continue
		k = (x.attrib.get("name"), x.attrib.get("id"))
		if k not in vazute:
			vazute.add(k)
			rez.append(x)
	return rez


def ecraneCaInOeAlliance(radacina, ordine):
	"""Between skin files, as in OE-Alliance (skin.py, loadSkin: first the screens of the included files, in their order, then those of
	the file itself, and the same name replaces the previous one): the screen of the skin file wins, then the one from the inclusion
	below. Skins rely on this (Obsidian-FHD: skin_weather.xml places the weather bar over the empty space in skin_templates.xml,
	the Floating style replaces the channel list; another skin: its main menu, not the screen with the same name of a plugin
	from an included file). In the same file, the first one remains, as before. Here, where the first screen found wins, the ones that
	lose are removed. `ordine`: screens in the order of registration; the same name with a different id (different display)
	remains separate."""
	castig = {}
	for x in ordine:
		if x.attrib.get("name"):
			castig[(x.attrib.get("name"), x.attrib.get("id"))] = x
	for x in list(radacina):
		if x.tag != "screen":
			continue
		ales = castig.get((x.attrib.get("name"), x.attrib.get("id")))
		if ales is not None and ales is not x:
			radacina.remove(x)


# ------------------------------------------------------------------ positions

_FACTOR = [None]


def factorSkin():
	"""Screen scale relative to 720 lines (1 at 720p, 1.5 at 1080p), f from skins written with it."""
	if _FACTOR[0] is None:
		try:
			from enigma import getDesktop
			inaltime = getDesktop(0).size().height()
			_FACTOR[0] = inaltime / 720.0 if inaltime > 0 else 1.0
		except Exception:
			return 1.0
	return _FACTOR[0]


def _socoteste(nod):
	import ast
	if isinstance(nod, ast.Expression):
		return _socoteste(nod.body)
	if isinstance(nod, ast.Constant) and type(nod.value) in (int, float):
		return nod.value
	if isinstance(nod, ast.UnaryOp) and isinstance(nod.op, (ast.USub, ast.UAdd)):
		v = _socoteste(nod.operand)
		return -v if isinstance(nod.op, ast.USub) else v
	if isinstance(nod, ast.BinOp):
		a, b = _socoteste(nod.left), _socoteste(nod.right)
		if isinstance(nod.op, ast.Add):
			return a + b
		if isinstance(nod.op, ast.Sub):
			return a - b
		if isinstance(nod.op, ast.Mult):
			return a * b
		if isinstance(nod.op, ast.Div):
			return a / b
		if isinstance(nod.op, ast.FloorDiv):
			return a // b
	raise ValueError("expresie nepermisa")


def calculeaza(text):
	"""An expression with only numbers, + - * / and parentheses -> its number (integer, truncated), or None."""
	if not text or any(c not in "0123456789.+-*/() " for c in text) or "**" in text or len(text) > 80:
		return None
	import ast
	try:
		return int(_socoteste(ast.parse(text, mode="eval")))
	except (SyntaxError, ValueError, ArithmeticError, RecursionError):
		return None


def _cuvant(text, litera):
	"""True when `litera` is in the text as a standalone name (not inside another word)."""
	i = text.find(litera)
	while i != -1:
		inainte = text[i - 1] if i else " "
		dupa = text[i + 1] if i + 1 < len(text) else " "
		if not (inainte.isalnum() or inainte == "_") and not (dupa.isalnum() or dupa == "_"):
			return True
		i = text.find(litera, i + 1)
	return False


def _inlocuieste(text, litera, valoare):
	rez = []
	i = 0
	while i < len(text):
		c = text[i]
		if c == litera and not (i and (text[i - 1].isalnum() or text[i - 1] == "_")) and \
				not (i + 1 < len(text) and (text[i + 1].isalnum() or text[i + 1] == "_")):
			rez.append(valoare)
		else:
			rez.append(c)
		i += 1
	return "".join(rez)


def _componentaRelativa(s):
	s = s.strip()
	if not s or s == "center":
		return False
	return s.endswith("%") or _cuvant(s, "e") or _cuvant(s, "c") or _areFactor(s)


def _areFactor(s):
	return _cuvant(s, "f") and any(o in s for o in "*/")


def coordonata(s, parinte, pozitiva=True):
	"""A component ("c-624", "e-10", "50%", "20*f", "e-130*f") -> its number, as text; otherwise remains as is."""
	t = s.strip()
	if not _componentaRelativa(t):
		return s
	t = _inlocuieste(t, "e", "(%d)" % parinte)
	t = _inlocuieste(t, "c", "(%r)" % (parinte / 2.0))
	t = t.replace("%", "*%r" % (parinte / 100.0))
	t = _inlocuieste(t, "f", "(%r)" % float(factorSkin()))
	v = calculeaza(t)
	if v is None:
		return s
	return str(max(v, 0) if pozitiva else v)


def valoareCuFactor(v):
	"""Any attribute with f ("45*f", "Regular;20*f", "30*f,20*f", "poza.png:3*f,0") -> with numbers."""
	if ";" in v:
		nume, sep, rest = v.partition(";")
		return nume + sep + valoareCuFactor(rest)
	if ":" in v:
		inainte, sep, rest = v.rpartition(":")
		return inainte + sep + valoareCuFactor(rest)
	return ",".join(coordonata(p, 0, False) if _areFactor(p) else p for p in v.split(","))


_CUVINTE_POZITIE = ("left", "right", "top", "bottom")


def _pozitieCuCuvinte(v, latime, inaltime, marime):
	"""position="right,9", "left,1", "10,bottom": stuck to the parent's edge, with the element's size. Otherwise the value as is."""
	parti = [p.strip() for p in v.split(",")]
	if len(parti) != 2 or not any(p in _CUVINTE_POZITIE for p in parti):
		return v
	w, h = marime
	x = {"left": "0", "right": str(max(0, latime - w))}.get(parti[0], parti[0])
	y = {"top": "0", "bottom": str(max(0, inaltime - h))}.get(parti[1], parti[1])
	return "%s,%s" % (x, y)


def _lipitDeMargine(atribute, latime, inaltime):
	"""position="bottom" size="*,246": stuck to a parent edge, "*" = entire side. Otherwise the received list."""
	p = next((v.strip() for a, v in atribute if a == "position" and isinstance(v, str)), "")
	if p not in _CUVINTE_POZITIE:
		return atribute
	marime = next((v for a, v in atribute if a == "size" and isinstance(v, str)), "")
	cadru = (0, 0, latime, inaltime)
	(x, y, w, h), _ramas = _pozitieCopil(ET.Element("widget", {"position": p, "size": marime}), cadru, cadru)
	rez = [(a, "%d,%d" % (x, y) if a == "position" else "%d,%d" % (w, h) if a == "size" else v) for a, v in atribute]
	if not marime:
		rez.append(("size", "%d,%d" % (w, h)))
	return rez


def rezolvaRelative(atribute, latime, inaltime):
	"""List (attribute, value) with expressions -> same list with numbers (positions and sizes relative to a width x height parent);
	without anything to calculate, the received list itself."""
	atribute = _lipitDeMargine(atribute, latime, inaltime)
	if any(a == "position" and isinstance(v, str) and any(c in v for c in _CUVINTE_POZITIE) for a, v in atribute):
		marime = marimeDinAtribute(rezolvaRelative([x for x in atribute if x[0] == "size"], latime, inaltime), (0, 0))
		atribute = [(a, _pozitieCuCuvinte(v, latime, inaltime, marime) if a == "position" and isinstance(v, str) else v) for a, v in atribute]

	def relativ(a, v):
		return a in ("position", "size") and isinstance(v, str) and (v.strip() == "fill" or
			any(_componentaRelativa(p) for p in v.split(",")))

	def cuFactor(a, v):
		return a not in ("text", "title") and isinstance(v, str) and "f" in v and _areFactor(v)
	if not any(relativ(a, v) or cuFactor(a, v) for a, v in atribute):
		return atribute
	umple = any(a == "position" and isinstance(v, str) and v.strip() == "fill" for a, v in atribute)
	rez = []
	for a, v in atribute:
		if umple and a == "size":
			continue
		if a == "position" and umple:
			rez.append(("position", "0,0"))
			rez.append(("size", "%d,%d" % (latime, inaltime)))
			continue
		if relativ(a, v):
			parti = v.split(",")
			if len(parti) == 2:
				v = ",".join(coordonata(p, m) for p, m in zip(parti, (latime, inaltime)))
		elif cuFactor(a, v):
			v = valoareCuFactor(v)
		rez.append((a, v))
	return rez


def marimeDinAtribute(atribute, implicit):
	"""The size (width, height) from the size attribute, if numeric; otherwise `implicit`."""
	for a, v in atribute:
		if a == "size" and isinstance(v, str):
			try:
				x, y = v.split(",")
				return int(x), int(y)
			except ValueError:
				pass
	return implicit


def primaCuloare(s):
	"""A gradient ("#00718096,#00ffffff,horizontal", color names the same) -> first color; without comma, None."""
	if s and "," in s:
		return s.split(",")[0].strip()
	return None


# ------------------------------------------------------------------ panels with layout

CUVINTE_ASEZARE = ("left", "right", "top", "bottom", "fill")


def _masura(s, parinte):
	"""A size component: "*" or missing = None (everything remaining), otherwise its number."""
	s = (s or "").strip()
	if not s or s == "*":
		return None
	v = coordonata(s, parinte, False)
	try:
		return int(v)
	except ValueError:
		return None


def ridicaBara(ecran, y, inaltime, activ):
	"""Move a low window or its lower content once per toggle, in desktop pixels."""
	from enigma import ePoint
	pas = round(40 * inaltime / 1080)
	if y >= pas:
		return y - pas if activ else y
	initial = getattr(ecran, "_hdsBaraRidicata", None)
	if activ == (initial is not None):
		return y
	if activ:
		initial = {}
	for componenta in list(dict.values(ecran) if isinstance(ecran, dict) else ecran.values()) + ecran.renderer + ecran.additionalWidgets:
		w = getattr(componenta, "instance", None)
		if not hasattr(w, "position") or not hasattr(w, "move"):
			continue
		cheie = id(w)
		if activ:
			if cheie in initial:
				continue
			p = w.position()
			# Keep the middle of a full-screen layout intact except for poster
			# renderers and their captions (starting at 510 on a 1080-line screen).
			poster = type(componenta).__name__.lower().endswith(("poster", "logo", "star", "parental", "infoevents"))
			prag = inaltime * 45 // 100 if poster else inaltime * 2 // 3
			if y + p.y() < prag:
				continue
			initial[cheie] = p.y()
			w.move(ePoint(p.x(), p.y() - pas))
		elif cheie in initial:
			w.move(ePoint(w.position().x(), initial.pop(cheie)))
	ecran._hdsBaraRidicata = initial if activ else None
	return y


def cadruEcran(element, latime, inaltime):
	"""The place where a screen's children are placed: (0, 0, window width, window height)."""
	marime = (element.attrib.get("size") or "").split(",")
	if len(marime) == 2:
		w = _masura(marime[0], latime)
		h = _masura(marime[1], inaltime)
		return 0, 0, latime if w is None else w, inaltime if h is None else h
	return 0, 0, latime, inaltime


def panouFaraNume(panou, cale, cadru, cauta):
	"""Children of a nameless panel, as a list (element, path), with positions and sizes in window coordinates. Elements are children,
	originals remain untouched. `cauta(nume)`: (<screen>, path) or (None, None)."""
	loc = _pozitieCopil(panou, cadru, cadru)[0]
	return _aseaza(list(panou), cale, loc, cauta, panou.attrib.get("layout") == "stack", 0)


def _centru(s, parinte, marime):
	""""center", "center+20", "center-8" -> element centered in parent plus offset, at least 0; None otherwise."""
	if not s.startswith("center"):
		return None
	rest = s[6:].replace(" ", "")
	deplasare = calculeaza(rest) if rest else 0
	if deplasare is None or (rest and rest[0] not in "+-"):
		return None
	return max((parinte - marime) // 2 + deplasare, 0)


def _pozitieCopil(el, cadru, ramas):
	"""(x, y, width, height) of the child and the place remaining after it."""
	x0, y0, w0, h0 = cadru
	x, y, w, h = ramas
	p = (el.attrib.get("position") or ("fill" if el.tag == "panel" else "")).strip()
	marime = (el.attrib.get("size") or "").split(",")
	mw = _masura(marime[0], w) if len(marime) == 2 else None
	mh = _masura(marime[1], h) if len(marime) == 2 else None
	if p in CUVINTE_ASEZARE:
		if p == "left":
			mw = w if mw is None else mw
			return (x, y, mw, h), (x + mw, y, max(0, w - mw), h)
		if p == "right":
			mw = w if mw is None else mw
			return (x + w - mw, y, mw, h), (x, y, max(0, w - mw), h)
		if p == "top":
			mh = h if mh is None else mh
			return (x, y, w, mh), (x, y + mh, w, max(0, h - mh))
		if p == "bottom":
			mh = h if mh is None else mh
			return (x, y + h - mh, w, mh), (x, y, w, max(0, h - mh))
		return (x, y, w, h), ramas
	mw = w0 if mw is None else mw
	mh = h0 if mh is None else mh
	parti = [q.strip() for q in p.split(",")]
	if len(parti) == 2:
		px = _centru(parti[0], w0, mw)
		py = _centru(parti[1], h0, mh)
		if px is None:
			px = w0 - mw if parti[0] == "right" else _masura(parti[0], w0) or 0
		if py is None:
			py = h0 - mh if parti[1] == "bottom" else _masura(parti[1], h0) or 0
	else:
		px = py = 0
	return (x0 + px, y0 + py, mw, mh), ramas


def _aseaza(copii, cale, cadru, cauta, stiva, adancime):
	rez = []
	ramas = cadru
	if adancime > MAX_ADANCIME * 2:
		return rez
	for c in copii:
		if c.tag == "panel" and c.attrib.get("name"):
			p, pcale = cauta(c.attrib.get("name"))
			if p is not None:
				rez += _aseaza(list(p), pcale, ramas, cauta, False, adancime + 1)
			continue
		loc, dupa = _pozitieCopil(c, cadru, ramas)
		if c.tag == "panel":
			rez += _aseaza(list(c), cale, loc, cauta, c.attrib.get("layout") == "stack", adancime + 1)
		else:
			n = copy.copy(c)
			n.attrib = dict(c.attrib)
			n.attrib["position"] = "%d,%d" % (loc[0], loc[1])
			if c.attrib.get("size") or (c.attrib.get("position") or "").strip() in CUVINTE_ASEZARE:
				n.attrib["size"] = "%d,%d" % (loc[2], loc[3])
			rez.append((n, cale))
		if not stiva:
			ramas = dupa
	return rez


# ------------------------------------------------------------------ requested names

class ImportComponente(object):
	"""At the end of sys.meta_path, with an external skin chosen: what is not found as a file and our modules provide."""

	@classmethod
	def find_spec(cls, name, path=None, target=None):
		from importlib.machinery import ModuleSpec
		if name in IMPORTURI_VECHI:
			return ModuleSpec(name, cls)
		parti = name.split(".")
		if len(parti) == 3 and parti[0] == "Components" and parti[1] in MODULE_NOASTRE and parti[2] in MODULE_NOASTRE[parti[1]][1]:
			return ModuleSpec(name, cls)
		return None

	@classmethod
	def create_module(cls, spec):
		return None

	@classmethod
	def exec_module(cls, modul):
		import importlib
		import sys
		if modul.__name__ in IMPORTURI_VECHI:
			sys.modules[modul.__name__] = importlib.import_module(IMPORTURI_VECHI[modul.__name__])
			return
		_c, fel, nume = modul.__name__.split(".")
		sursa = importlib.import_module("Components.%s.%s" % (fel, MODULE_NOASTRE[fel][0]))
		setattr(modul, nume, getattr(sursa, nume))


def pornesteImportul():
	"""skin.py, when the external skin has loaded."""
	import sys
	if ImportComponente not in sys.meta_path:
		sys.meta_path.append(ImportComponente)


class _ControlImagine(object):
	"""What files brought by skins ask about the current image, from /proc/stb/vmpeg (without decoder, given values)."""
	_unic = None

	@classmethod
	def getInstance(cls):
		if cls._unic is None:
			cls._unic = cls()
		return cls._unic

	def _citeste(self, nume, baza, implicit):
		try:
			with open("/proc/stb/vmpeg/0/" + nume) as f:
				return int(f.read().strip(), baza)
		except (IOError, OSError, ValueError):
			return implicit

	def getResolutionX(self, implicit=0, *_a):
		return self._citeste("xres", 16, implicit)

	def getResolutionY(self, implicit=0, *_a):
		return self._citeste("yres", 16, implicit)

	def getFrameRate(self, implicit=0, *_a):
		return self._citeste("framerate", 10, implicit)

	def getProgressive(self, *_a):
		return self._citeste("progressive", 10, 0)

	def getAspect(self, implicit=0, *_a):
		return self._citeste("aspect", 16, implicit)


# what files brought by skins call on image elements and the image does not draw yet (corners, borders, outline): received, no effect.
_DECOR = {
	"eWidget": ("setCornerRadius", "setWidgetBorderColor", "setWidgetBorderWidth", "setPadding", "setBorderColor", "setBorderWidth"),
	"eLabel": ("setUnderline", "setTabWidth", "setAlphatest"),
	"ePixmap": ("setScale", "setScaleFlags"),
	"eListbox": ("setCornerRadius", "setItemCornerRadius", "setItemSpacing", "setMargin", "setScrollbarWidth", "setScrollbarRadius", "setScrollbarOffset",
		"setScrollbarBorderWidth", "setScrollbarForegroundColor", "setScrollbarBackgroundColor", "setScrollbarBorderColor", "setOrientation", "setItemWidth",
		"setTopIndex", "setPadding", "setSelectionZoom"),
}


# constants used by templates and files brought by skins; the image receives them and does not draw them (MultiContent).
_CONSTANTE = {"BT_ALPHATEST": 1, "BT_ALPHABLEND": 2, "BT_SCALE": 4, "BT_KEEP_ASPECT_RATIO": 8, "BT_FIXRATIO": 8, "BT_HALIGN_LEFT": 0, "BT_HALIGN_CENTER": 16,
	"BT_HALIGN_RIGHT": 32, "BT_VALIGN_TOP": 0, "BT_VALIGN_CENTER": 64, "BT_VALIGN_BOTTOM": 128, "BT_ALIGN_CENTER": 80, "RT_ELLIPSIS": 0, "RT_BLEND": 0}


def _puneDecor(enigma):
	def nimic(self, *a, **k):
		return None
	for n, v in _CONSTANTE.items():
		if not hasattr(enigma, n):
			setattr(enigma, n, v)
	# a filled rectangle is a label without text.
	if not hasattr(enigma, "eRectangle") and hasattr(enigma, "eLabel"):
		# a class of its own: the applets of Luka-FHD and Aglare-FHD stretch every eRectangle over the message window, and with the same class the 2 px
		# line, a label, was stretched too, white, over the question and its answers (AS1614)
		enigma.eRectangle = type("eRectangle", (enigma.eLabel,), {})
	for clasa, nume in _DECOR.items():
		c = getattr(enigma, clasa, None)
		if c is None:
			continue
		for n in nume:
			if not hasattr(c, n):
				setattr(c, n, nimic)
	# API1 (0.8.0): eLabel.setWrap(n) from other images (Obsidian renderers): 0 = single line, otherwise text wraps;
	# for us the same choice is setNoWrap.
	e = getattr(enigma, "eLabel", None)
	if e is not None and not hasattr(e, "setWrap") and hasattr(e, "setNoWrap"):
		e.setWrap = lambda self, n: self.setNoWrap(0 if n else 1)
	l = getattr(enigma, "eListbox", None)
	if l is not None and not hasattr(l, "orVertical"):
		l.orVertical = 0
	if l is not None and not hasattr(l, "orHorizontal"):
		l.orHorizontal = 1
	if l is not None and not hasattr(l, "getOrientation"):
		l.getOrientation = lambda self: 0
	if l is not None and not hasattr(l, "getItemHeight"):
		l.getItemHeight = lambda self: 0


def _lipseste(sectiune, nume):
	"""config.<section> gives KeyError for an unknown name, so hasattr is not enough."""
	try:
		getattr(sectiune, nume)
		return False
	except (KeyError, AttributeError):
		return True


def puneNumeLipsa(skin_globale=None):
	"""skin.loadSkinData, before extensions load: names imported by files brought by skins and their extensions, only if the image does
	not have them. Only with external skin chosen; changes nothing existing."""
	import sys
	import types
	if skin_globale is not None:
		skin_globale.setdefault("getSkinFactor", factorSkin)
		skin_globale.setdefault("applySkinFactor", aplicaFactor)
	try:
		import enigma
		if not hasattr(enigma, "eAVControl"):
			enigma.eAVControl = _ControlImagine
		_puneDecor(enigma)
	except Exception as e:
		_jurnal("eAVControl: %r" % (e,))
	try:
		from Tools import Directories as D
		for nou, vechi in (("SCOPE_GUISKIN", "SCOPE_CURRENT_SKIN"), ("SCOPE_ACTIVE_SKIN", "SCOPE_CURRENT_SKIN"), ("SCOPE_SKINS", "SCOPE_SKIN")):
			if not hasattr(D, nou):
				setattr(D, nou, getattr(D, vechi))
	except Exception as e:
		_jurnal("Directories: %r" % (e,))
	try:
		import ServiceReference as R
		if not hasattr(R, "resolveAlternate"):
			R.resolveAlternate = resolveAlternate
	except Exception as e:
		_jurnal("ServiceReference: %r" % (e,))
	try:
		from Tools import Transponder as P
		if not hasattr(P, "getChannelNumber"):
			P.getChannelNumber = lambda frecventa, nim: "0"
	except Exception as e:
		_jurnal("Transponder: %r" % (e,))
	try:
		from Components.Renderer import Picon as S
		if not hasattr(S, "getPiconName"):
			S.getPiconName = S.cauta_sigla
		if not hasattr(S, "searchPaths"):
			S.searchPaths = [c % "picon" for c in S.CAI_SIGLE]
		if not hasattr(S, "lastPiconPath"):
			S.lastPiconPath = None
	except Exception as e:
		_jurnal("Picon: %r" % (e,))
	try:
		from Components.config import config, ConfigYesNo, ConfigSelection
		u = config.usage
		for n, f in (("swap_snr_on_osd", lambda: ConfigYesNo(default=False)), ("swap_time_display_on_osd", lambda: ConfigSelection(default="0", choices=[("0", "0")])),
				("swap_media_time_display_on_osd", lambda: ConfigSelection(default="0", choices=[("0", "0")])),
				("swap_time_remaining_on_osd", lambda: ConfigSelection(default="0", choices=[("0", "0")])),
				("swap_time_display_on_vfd", lambda: ConfigSelection(default="0", choices=[("0", "0")]))):
			if _lipseste(u, n):
				setattr(u, n, f())
		# API1 (0.8.0): channel list and bar settings read by skin files (their converters, renderers, and settings plugins),
		# with the factory values therein. The image does not use them (our list has its own settings,
		# HdsAspectLista); without them, the skin's converter or renderer would crash on read.
		from Components.config import ConfigSelectionNumber
		for n, f in (("show_infobar_channel_number", lambda: ConfigYesNo(default=False)),
				("swap_time_remaining_on_vfd", lambda: ConfigSelection(default="0", choices=[("0", "0")])),
				("service_icon_enable", lambda: ConfigYesNo(default=False)),
				("servicename_fontsize", lambda: ConfigSelectionNumber(-10, 10, 1, default=0)),
				("serviceinfo_fontsize", lambda: ConfigSelectionNumber(-10, 10, 1, default=0)),
				("servicenum_fontsize", lambda: ConfigSelectionNumber(-10, 10, 1, default=0)),
				("progressinfo_fontsize", lambda: ConfigSelectionNumber(-10, 10, 1, default=0)),
				("servicelist_column", lambda: ConfigSelection(default="-1", choices=[("-1", "-1")])),
				("servicelist_picon_downsize", lambda: ConfigSelectionNumber(-10, 0, 1, default=-2)),
				("servicelist_picon_ratio", lambda: ConfigSelection(default="167", choices=[("167", "167")])),
				("serviceitems_per_page_twolines", lambda: ConfigSelectionNumber(4, 20, 1, default=12)),
				("servicelist_mode", lambda: ConfigSelection(default="standard", choices=[("standard", "standard")])),
				("servicelistpreview_mode", lambda: ConfigYesNo(default=False)),
				("show_channel_numbers_in_servicelist", lambda: ConfigYesNo(default=True)),
				("use_pig", lambda: ConfigYesNo(default=False)),
				("use_extended_pig", lambda: ConfigYesNo(default=False)),
				("use_extended_pig_channelselection", lambda: ConfigYesNo(default=False)),
				("numberzap_show_picon", lambda: ConfigYesNo(default=False)),
				("numberzap_show_servicename", lambda: ConfigYesNo(default=False)),
				("movieplayer_pvrstate", lambda: ConfigYesNo(default=False))):
			if _lipseste(u, n):
				setattr(u, n, f())
		if not _lipseste(config, "autolanguage"):
			for n in ("audio_epglanguage", "audio_epglanguage_alternative"):
				if _lipseste(config.autolanguage, n):
					setattr(config.autolanguage, n, ConfigSelection(default="", choices=[("", "")]))
	except Exception as e:
		_jurnal("config: %r" % (e,))
	for nume, continut in (("Tools.GetEcmInfo", {"GetEcmInfo": GetEcmInfo}), ("Tools.TextBoundary", {"getTextBoundarySize": getTextBoundarySize}),
			("Tools.Alternatives", {"GetWithAlternative": GetWithAlternative, "ResolveCiAlternative": lambda ref, *a, **k: ref, "CompareWithAlternatives": lambda x, y: x == y})):
		try:
			__import__(nume)
		except ImportError:
			m = types.ModuleType(nume)
			m.__dict__.update(continut)
			sys.modules[nume] = m
			import Tools
			setattr(Tools, nume.split(".")[1], m)
	# API1 (0.8.0): the relay under the old name, requested by skins (puneReleuNumeVechi, at the end of the file)
	try:
		from Components.config import config
		puneReleuNumeVechi(config)
	except Exception as e:
		_jurnal("releul: %r" % (e,))


class GetEcmInfo(object):
	"""Deferred compatibility, without importing the engine at module load."""
	def __new__(cls, *args, **kwargs):
		from Components.HdsEcmTema import GetEcmInfo as Implementare
		return Implementare(*args, **kwargs)


def getTextBoundarySize(instance, font, targetSize, text, nowrap=False):
	"""Size taken by text with the given font, in a targetSize box, measured by eLabel."""
	from enigma import eLabel
	eticheta = eLabel(instance)
	eticheta.setFont(font)
	if nowrap:
		eticheta.setNoWrap(1)
	eticheta.resize(targetSize)
	eticheta.setText(text)
	return eticheta.calculateSize()


def aplicaFactor(*valori):
	"""Values multiplied by factorSkin: one -> an integer, multiple -> a tuple; what is not a number remains."""
	f = factorSkin()
	if len(valori) == 1:
		return int(valori[0] * f + 0.5) if isinstance(valori[0], (int, float)) else valori[0]
	return tuple(int(v * f + 0.5) if isinstance(v, (int, float)) else v for v in valori)


def GetWithAlternative(service):
	"""For a group of alternatives (reference "1:134:...") the first service in the group, otherwise the reference as is."""
	if service.startswith("1:134:"):
		from enigma import eServiceCenter, eServiceReference
		lista = eServiceCenter.getInstance().list(eServiceReference(service))
		if lista:
			continut = lista.getContent("S")
			if continut:
				return continut[0]
	return service


def resolveAlternate(ref):
	from enigma import eServiceReference
	return eServiceReference(GetWithAlternative(ref.toString()))


# ------------------------------------------------------------------ fonts

def fontBun(cale):
	"""True when the file has the header and table of a TrueType/OpenType font that fit in it."""
	try:
		marime = os.path.getsize(cale)
		with open(cale, "rb") as f:
			cap = f.read(12)
			if len(cap) < 12:
				return False
			if cap[:4] == b"ttcf":
				return marime > 16
			if cap[:4] not in (b"\x00\x01\x00\x00", b"OTTO", b"true", b"typ1"):
				return False
			tabele = int.from_bytes(cap[4:6], "big")
			if tabele < 1 or tabele > 256 or marime < 12 + 16 * tabele:
				return False
			for _i in range(tabele):
				t = f.read(16)
				if len(t) < 16:
					return False
				if int.from_bytes(t[8:12], "big") + int.from_bytes(t[12:16], "big") > marime:
					return False
		return True
	except (IOError, OSError):
		return False


def fontRezerva(nume, dosar=None):
	"""Path of the image font with the same role for a skin font that is missing or corrupted, or None."""
	dosar = dosar or DOSAR_FONTURI
	n = (nume or "").lower()
	fel = FONTURI_REZERVA[0]
	if "bold" in n or "semi" in n or "medium" in n or "heavy" in n:
		fel = FONTURI_REZERVA[1]
	elif "cond" in n or "narrow" in n or "fixed" in n or "lcd" in n or "console" in n or "mono" in n:
		fel = FONTURI_REZERVA[2]
	cale = os.path.join(dosar, fel)
	return cale if os.path.isfile(cale) else None


def fontDinImagine(nume, skinuri):
	"""True when another file (HDSatelit, skin_default) has already provided the font with this name: that one remains."""
	for (_p, radacina) in skinuri:
		for c in radacina.findall("fonts"):
			for font in c.findall("font"):
				if font.attrib.get("name", "Regular") == nume:
					return True
	return False


# ------------------------------------------------------------------ fallback of a screen

def panouStandard(nume, latime):
	"""Data panel requested by Fury; own drawing, image time source."""
	if nume != "p700_DateMid":
		return None
	from xml.etree.ElementTree import Element, SubElement
	panou = Element("screen", {"name": nume, "hdsPanouStandard": "data"})
	widget = SubElement(panou, "widget", {
		"source": "global.CurrentTime", "render": "Label",
		"position": "40%,2%", "size": "26%,9%",
		"font": "Regular;%d" % max(16, min(36, int(latime) // 50)),
		"halign": "center", "valign": "center", "noWrap": "1",
		"transparent": "1", "foregroundColor": "#f0f0f0",
		"shadowColor": "#000000", "shadowOffset": "1,1"})
	SubElement(widget, "convert", {"type": "ClockToText"}).text = "DateNoDay"
	return panou


def strangeCopii(element, cautaPanou, copii, _vazute=None):
	"""Elements of a screen, with panels put back in place, in `copii`. A missing panel is skipped, as in expandPanels
	and OE-Alliance, and the assembly continues. Returns the name of the first missing panel, or None."""
	vazute = _vazute or frozenset()
	primul = None
	for copil in element:
		if copil.tag != "panel":
			copii.append(copil)
			continue
		nume = copil.attrib.get("name")
		if not nume:
			# frame: looks at its children.
			lipsa = strangeCopii(copil, cautaPanou, copii, vazute)
			primul = primul or lipsa
			continue
		if nume in vazute:
			continue
		panou = cautaPanou(nume)
		if panou is None:
			primul = primul or nume
			continue
		lipsa = strangeCopii(panou, cautaPanou, copii, vazute | {nume})
		primul = primul or lipsa
	return primul


# Include the receiver's plain Linux suffix when checking a theme on a PC.
_SUFIXE_COMPONENTE = (".py", ".pyc", ".so") + tuple(s for s in EXTENSION_SUFFIXES if s != ".so")
_moduleVazute = {}


def modulExista(fel, nume, dosar=None):
	"""Check for a built-in, Python or native component without executing theme code."""
	if not nume or "/" in nume or "." in nume:
		return False
	if fel in MODULE_NOASTRE and nume in MODULE_NOASTRE[fel][1]:
		return True
	if dosar is None and sys.modules.get("Components.%s.%s" % (fel, nume)) is not None:
		return True
	# Check the filesystem only once per component across screen openings.
	cheie = (fel, nume, dosar)
	if cheie not in _moduleVazute:
		baza = os.path.join(dosar or DOSAR_PYTHON, "Components", fel, nume)
		_moduleVazute[cheie] = any(os.path.isfile(baza + suffix) for suffix in _SUFIXE_COMPONENTE)
	return _moduleVazute[cheie]


def componenteLipsa(widget, dosar=None):
	"""Names of converters and renderers requested by an element that are not on the receiver."""
	lipsa = []
	r = widget.attrib.get("render")
	if r and not modulExista("Renderer", r, dosar):
		lipsa.append(r)
	for c in widget.findall("convert"):
		t = c.get("type")
		if t and not modulExista("Converter", t, dosar):
			lipsa.append(t)
	return lipsa


def esteLista(cheie, componenta):
	"""True for a screen list, without which the screen cannot be used; our elements (hds...) request nothing from the
	skin."""
	if cheie.lower().startswith("hds"):
		return False
	try:
		from enigma import eListbox
		if getattr(componenta, "GUI_WIDGET", None) is eListbox:
			return True
	except ImportError:
		pass
	return componenta.__class__.__name__ == "List" and hasattr(componenta, "list")


def numeListaEchivalent(ecran, nume, prezente=()):
	"""Links the old name of a list to the same screen list, without duplicating the GUI component.

	Pairs are known screen contracts, not a choice after the first list found. If the skin already
	shows both names or the screen has them separately, two independent lists are not mixed.
	"""
	if nume in ecran:
		return nume
	clasa = ecran.__class__.__name__
	perechi = {
		"DreamExplorerII": (("filelist", "TEMPfl"),),
		"TagEditor": (("taglist", "tags"),),
		"LocationBox": (("bookmarklist", "booklist"),),
		"CleanupWizard": (("config", "lista"),),
		"CiSelection": (("config", "entries"),),
	}
	for grup in perechi.get(clasa, ()):
		if nume not in grup:
			continue
		for alt in grup:
			if alt != nume and alt in ecran and alt not in prezente and esteLista(alt, ecran[alt]):
				return alt
	return nume


def _completeazaListaLipsa(ecran, copii, element):
	"""Places the real GUI list omitted by known templates into a free rectangle."""
	chei = {"MSNweatherNP": "currentData_allInfoList", "AutoBouquetsMaker_Menu": "config",
		"AtileHD_Config": "config", "AltCamManager": "list"}
	cheie = chei.get(ecran.__class__.__name__)
	if element is None or not cheie or cheie not in ecran:
		return copii
	componenta = ecran[cheie]
	sursa_meteo = ecran.__class__.__name__ == "MSNweatherNP" and esteLista(cheie, componenta) \
		and not hasattr(componenta, "GUIcreate") and hasattr(componenta, "list")
	if not esteLista(cheie, componenta) or not (hasattr(componenta, "GUIcreate") or sursa_meteo):
		return copii
	if any(w.tag == "widget" and cheie in (w.get("name"), w.get("source")) for w, _cale in copii):
		return copii
	if sursa_meteo:
		prezente = {w.get("source") for w, _cale in copii if w.tag == "widget" and w.get("render") == "Listbox"}
		if {"currentData_infoList", "currentData_WeatherinfoList"}.issubset(prezente):
			return copii
	if ecran.__class__.__name__ == "AltCamManager":
		anonime = [w for w, _cale in copii if w.tag == "widget" and not any(w.get(k) for k in ("name", "source", "render", "addon"))
			and "itemHeight" in w.attrib and "scrollbarMode" in w.attrib]
		if len(anonime) == 1:
			rez = []
			for w, cale in copii:
				if w is anonime[0]:
					w = copy.copy(w)
					w.attrib = dict(w.attrib)
					w.set("name", cheie)
				rez.append((w, cale))
			return rez
	try:
		if not element.get("size") and element.get("position") == "fill":
			from enigma import getDesktop
			marime = getDesktop(0).size()
			latime, inaltime = marime.width(), marime.height()
		else:
			latime, inaltime = (int(v.strip()) for v in element.get("size", "").split(","))
	except (ValueError, TypeError, AttributeError, ImportError, RuntimeError):
		return copii
	if not (480 <= latime <= 7680 and 240 <= inaltime <= 4320):
		return copii
	# Margins leave room for title and decor. Only widgets occupy space for content;
	# background images/eLabel do not remove the entire window surface.
	margine = max(12, latime // 40)
	zone = [(margine, max(40, inaltime // 12), latime - margine, inaltime - max(40, inaltime // 12))]
	for widget, _cale in copii:
		if widget.tag != "widget":
			continue
		try:
			atribute = dict(rezolvaRelative(list(widget.attrib.items()), latime, inaltime))
			x, y = (int(v.strip()) for v in atribute["position"].split(","))
			w, h = (int(v.strip()) for v in atribute["size"].split(","))
		except (ValueError, TypeError, KeyError):
			return copii
		if w <= 0 or h <= 0:
			continue
		x1, y1, x2, y2 = x - 8, y - 8, x + w + 8, y + h + 8
		noi = []
		for a, b, c, d in zone:
			if x2 <= a or x1 >= c or y2 <= b or y1 >= d:
				noi.append((a, b, c, d))
				continue
			for zona in ((a, b, c, min(d, y1)), (a, max(b, y2), c, d),
				(a, b, min(c, x1), d), (max(a, x2), b, c, d)):
				if zona[2] > zona[0] and zona[3] > zona[1]:
					noi.append(zona)
		zone = sorted(set(noi), key=lambda z: (z[2] - z[0]) * (z[3] - z[1]), reverse=True)[:16]
	if not zone:
		return copii
	a, b, c, d = max(zone, key=lambda z: (z[2] - z[0]) * (z[3] - z[1]))
	if c - a < latime // 3 or d - b < max(100, inaltime // 5):
		return copii
	widget = ET.Element("widget", {"name": cheie, "position": "%d,%d" % (a, b),
		"size": "%d,%d" % (c - a, d - b), "scrollbarMode": "showOnDemand", "zPosition": "2"})
	if sursa_meteo:
		del widget.attrib["name"]
		widget.set("source", cheie)
		widget.set("render", "Listbox")
		latime_rand = c - a
		inaltime_rand = max(30, min(52, inaltime // 20))
		coloana = latime_rand * 45 // 100
		ET.SubElement(widget, "convert", {"type": "TemplatedMultiContent"}).text = \
			'{"template":[MultiContentEntryText(pos=(4,0),size=(%d,%d),font=0,flags=RT_HALIGN_LEFT|RT_VALIGN_CENTER,text=0),' \
			'MultiContentEntryText(pos=(%d,0),size=(%d,%d),font=0,flags=RT_HALIGN_LEFT|RT_VALIGN_CENTER,text=1)],' \
			'"fonts":[gFont("Regular",%d)],"itemHeight":%d}' % \
			(coloana - 8, inaltime_rand, coloana + 4, latime_rand - coloana - 8, inaltime_rand,
			inaltime_rand - 8, inaltime_rand)
	return copii + [(widget, None)]


def _completeazaAnteteFisiere(ecran, copii, element):
	"""Headers with distinct sources receive one row from their own file panel."""
	if ecran.__class__.__name__ != "FileCommanderScreen" or element is None:
		return copii
	try:
		latime, inaltime = (int(v.strip()) for v in element.get("size", "").split(","))
	except (ValueError, TypeError):
		return copii
	if not (480 <= latime <= 7680 and 240 <= inaltime <= 4320):
		return copii

	def dreptunghi(widget):
		atribute = dict(rezolvaRelative(list(widget.attrib.items()), latime, inaltime))
		x, y = (int(v.strip()) for v in atribute["position"].split(","))
		w, h = (int(v.strip()) for v in atribute["size"].split(","))
		if x < 0 or y < 0 or w <= 0 or h <= 0 or x + w > latime or y + h > inaltime:
			raise ValueError("geometrie in afara ecranului")
		return x, y, w, h

	rez = list(copii)
	for parte in ("left", "right"):
		baza = "list_" + parte
		sursa = baza + "_head2"
		if sursa not in ecran or baza not in ecran or not esteLista(sursa, ecran[sursa]) \
				or not hasattr(ecran[baza], "GUIcreate"):
			continue
		if any(w.tag == "widget" and sursa in (w.get("name"), w.get("source")) for w, _ in rez):
			continue
		ancore = [(i, w, cale) for i, (w, cale) in enumerate(rez) if w.tag == "widget" and w.get("name") == baza]
		if len(ancore) != 1:
			continue
		i, corp, cale = ancore[0]
		try:
			x, y, w, h = dreptunghi(corp)
			rand = max(24, min(44, inaltime // 24))
			if w < 280 or h < rand * 5:
				continue
			ocupat = False
			for alt, _ in rez:
				if alt.tag != "widget" or alt is corp:
					continue
				a, b, c, d = dreptunghi(alt)
				if min(x + w, a + c) > max(x, a) and min(y + rand, b + d) > max(y, b):
					ocupat = True
					break
			if ocupat:
				continue
		except (ValueError, TypeError, KeyError):
			continue
		antet = ET.Element("widget", {"source": sursa, "render": "Listbox", "position": "%d,%d" % (x, y),
			"size": "%d,%d" % (w, rand), "selectionDisabled": "1", "scrollbarMode": "showNever"})
		for cheie in ("foregroundColor", "backgroundColor", "transparent", "zPosition"):
			if cheie in corp.attrib:
				antet.set(cheie, corp.get(cheie))
		coloane = (0, w * 28 // 100, w * 53 // 100, w)
		intrari = []
		for index, camp in enumerate((1, 11, 15)):
			intrari.append("MultiContentEntryText(pos=(%d,0),size=(%d,%d),font=0,flags=RT_HALIGN_LEFT|RT_VALIGN_CENTER,text=%d)" %
				(coloane[index] + 3, coloane[index + 1] - coloane[index] - 6, rand, camp))
		ET.SubElement(antet, "convert", {"type": "TemplatedMultiContent"}).text = \
			'{"template":[%s],"fonts":[gFont("Regular",%d)],"itemHeight":%d,"selectionEnabled":False}' % \
			(",".join(intrari), rand - 6, rand)
		nou = copy.copy(corp)
		nou.attrib = dict(corp.attrib)
		nou.set("position", "%d,%d" % (x, y + rand))
		nou.set("size", "%d,%d" % (w, h - rand))
		rez[i] = (nou, cale)
		rez.append((antet, None))
	return rez


def potrivesteListe(ecran, copii, element=None):
	"""Children (widget, path) with known lists linked to the real name; skin XML remains untouched."""
	prezente = {w.get("name") or w.get("source") for w, _cale in copii if w.tag == "widget"}
	rez = []
	for widget, cale in copii:
		w = widget
		if widget.tag == "widget":
			# Wizard template reserves the same place for simple list and configuration.
			# Our cleanup has a single step, with the category list instead of config.
			if ecran.__class__.__name__ == "CleanupWizard" and widget.get("source") == "list" \
					and "config" in prezente and "lista" in ecran:
				continue
			atribut = "name" if widget.get("name") else "source"
			nume = widget.get(atribut)
			nou = numeListaEchivalent(ecran, nume, prezente)
			if ecran.__class__.__name__ == "NumberZap" and atribut == "name" \
					and nume == "cnServiceName2" and nume not in ecran \
					and "servicename" in ecran and "servicename" not in prezente:
				# Same channel name updated at every digit, without a second component.
				nou = "servicename"
			if ecran.__class__.__name__ == "CleanupWizard" and nume == "text" \
					and "ghid" in ecran and "ghid" not in prezente:
				nou = "ghid"
			if atribut == "name" and nou != nume and not hasattr(ecran[nou], "GUIcreate"):
				nou = nume
			if nou != nume:
				w = copy.copy(widget)
				w.attrib = dict(widget.attrib)
				w.set(atribut, nou)
		rez.append((w, cale))
	return _completeazaListaLipsa(ecran, _completeazaAnteteFisiere(ecran, rez, element), element)


def _temperaturaCuUnitateSeparata(copii):
	"""Keep the original unit badge and fit the number in the adjacent label."""
	for unitate, cale in copii:
		if unitate.tag != "eLabel" or unitate.get("text") != "°C":
			continue
		if any(unitate.get(a) for a in ("conditional", "excludes", "objectTypes")):
			continue
		try:
			x, y = map(int, unitate.get("position", "").split(","))
			latime, inaltime = map(int, unitate.get("size", "").split(","))
		except ValueError:
			continue
		if latime <= 0 or inaltime <= 0:
			continue
		for i, (w, sursa) in enumerate(copii):
			if sursa != cale or w.tag != "widget" or w.get("render") != "Label" or len(w) != 1:
				continue
			if w[0].tag != "convert" or w[0].get("type") != "HdsSignal" or w[0].text != "Temperature":
				continue
			try:
				stanga, sus = map(int, w.get("position", "").split(","))
				latime_text, h = map(int, w.get("size", "").split(","))
			except ValueError:
				continue
			# Allow a small gap on either side, but never overlapping boxes.
			spatiu = max(stanga - (x + latime), x - (stanga + latime_text))
			if (sus, h) == (y, inaltime) and latime_text > 0 and 0 <= spatiu <= 4:
				# The panel and converter nodes may be shared by other screens.
				nou = copy.deepcopy(w)
				nou[0].text = "Temperature,Number"
				copii[i] = (nou, sursa)
				break


def pregatesteDateTema(ecran, copii):
	_temperaturaCuUnitateSeparata(copii)
	if ecran.__class__.__name__ == "InfoBarMetrixWeather1" or hasattr(ecran, "_hdsCampuriMeteo"):
		from Components.HdsCampuriMeteoTema import pregateste
		pregateste(ecran, [w.get("name") for w, _cale in copii if w.tag == "widget"])


def motivEcran(ecran, element, cautaPanou, dosar=None, detaliu=None):
	"""Why the skin screen cannot be used: ("panel", name), ("list", key), ("components", [name]) or None. Without building
	anything, so nothing to tear down. `detaliu` (a list, optional) receives the text for the report: what the skin lacks
	(the missing panel, the elements its screen has), so the report does not remain only with the reason (MI8, MERCUS-FHD,
	report 896135: "screen HdsAbout: list 'coloana1':" with nothing after).

	A missing panel is skipped, as in OE-Alliance (Nacht: 'ncht' logo and weather bar stay in the skin's optional parts, requested
	by almost all screens). The screen switches to reserve because of it only when a screen list remains without an element
	to show it (name or source on a list renderer): the missing panel was the list itself (menu_mainmenu without menulist, in
	a variant of the Maxy-FHD skin)."""
	copii = []
	panou = strangeCopii(element, cautaPanou, copii)
	copii = [w for w, _cale in potrivesteListe(ecran, [(w, None) for w in copii], element)]
	nume, surse, surseLista = set(), set(), set()
	lipsa = []
	cuSursa = 0
	for w in copii:
		if w.tag != "widget":
			continue
		n, s = w.attrib.get("name"), w.attrib.get("source")
		if n:
			nume.add(n)
		elif s:
			cuSursa += 1
			surse.add(s)
			if "list" in (w.attrib.get("render") or "").lower():
				surseLista.add(s)
			l = componenteLipsa(w, dosar)
			if l:
				lipsa += l
				if w.attrib.get("render") == "Listbox":
					return "componente", sorted(set(l))
	# A playlist from another release can require extra colour keys. Use
	# the plugin's own layout only when this specific screen cannot supply them.
	if ecran.__class__.__module__ == "Plugins.Extensions.IPTVPlayer.components.iptvplayerwidget" and (
			getattr(ecran, "skin", None) or getattr(ecran, "parsedSkin", None) is not None):
		missing = sorted(k for k in nume | surse if k.startswith("key_") and k.endswith("_ext") and k not in ecran)
		if missing:
			return "componente", missing
	# API1 (0.8.0): a screen that provides the same list under two names (hdsListeEchivalente, for example SkinSelector: SkinList and skins)
	# is good when the skin has either of them
	alternative = {}
	for grup in getattr(ecran, "hdsListeEchivalente", ()):
		for c in grup:
			alternative[c] = grup
	meteo_acoperite = set()
	if ecran.__class__.__name__ == "MSNweatherNP" and ("currentData_allInfoList" in surseLista or
			{"currentData_infoList", "currentData_WeatherinfoList"}.issubset(surseLista)):
		# The two public forms of current weather; forecasts have their own windows in the plugin.
		meteo_acoperite = {"currentData_infoList", "currentData_WeatherinfoList", "currentData_allInfoList",
			"dailyData_infoList", "hourlyData_infoList"}
	for cheie in ecran:
		if cheie in nume or not esteLista(cheie, ecran[cheie]):
			continue
		if cheie in getattr(ecran, "hdsListeOptionale", ()):
			continue
		if cheie in meteo_acoperite and not hasattr(ecran[cheie], "GUIcreate"):
			continue
		if cheie in alternative and any(c != cheie and (c in nume or c in surse) for c in alternative[cheie]):
			continue
		if cheie not in surse:
			_puneDetaliu(detaliu, textDetaliuLista(cheie, panou, nume))
			return "lista", cheie
		if panou is not None and cheie not in surseLista:
			_puneDetaliu(detaliu, "lipseste panoul %s (cu lista %s)" % (panou, cheie))
			return "panou", panou
	if lipsa and cuSursa and len(lipsa) * FRACTIE_LIPSA >= cuSursa:
		_puneDetaliu(detaliu, "componente lipsa: %s" % ", ".join(sorted(set(lipsa))[:ELEMENTE_IN_MESAJ]))
		return "componente", sorted(set(lipsa))
	return None


ELEMENTE_DETALIU = 8


def _puneDetaliu(detaliu, text):
	if detaliu is not None and text:
		detaliu.append(text)


def textDetaliuLista(cheie, panou, nume):
	"""For report: the screen list the skin does not have, the missing panel (usually the list was in it), and the first
	elements with names the screen has (it shows if the skin is made for another screen aspect)."""
	bucati = ["tema nu are elementul %s (lista ecranului)" % cheie]
	if panou is not None:
		bucati.append("lipseste panoul %s" % panou)
	are = sorted(nume)
	if are:
		rest = len(are) - ELEMENTE_DETALIU
		bucati.append("ecranul temei are: %s%s" % (", ".join(are[:ELEMENTE_DETALIU]), (" si inca %d" % rest) if rest > 0 else ""))
	else:
		bucati.append("ecranul temei nu are elemente cu nume")
	return "; ".join(bucati)


def textMotivEcran(motiv, traducere=None):
	"""The reason above, for the user."""
	fel, ce = motiv
	if fel == "cadere":
		return _t("ecranul temei nu s-a putut construi", traducere)
	if fel == "panou":
		return _t("lipsește o parte a temei", traducere)
	if fel == "lista":
		return _t("lista ecranului lipsește din temă", traducere)
	return _t("lipsesc componentele %s", traducere) % ", ".join(ce[:4])


# ------------------------------------------------------------------ pre-activation check

def _unFont(filename, dosar_tema, dosar_fonturi):
	for d in (dosar_tema, dosar_fonturi):
		cale = os.path.join(d, filename)
		if os.path.isfile(cale):
			return cale
	return None


def verifica(cale, root=None, dosar_fonturi=None, dosar_python=None, cutie=None):
	"""{"good", "reason", "detail", "width", "height", "fonts": [missing or corrupted], "components": [missing on essential
	screens], "screens": n}. Runs nothing from the skin. Only what makes the skin unusable rejects it."""
	rez = {"bun": False, "motiv": "", "detaliu": "", "latime": 0, "inaltime": 0, "fonturi": [], "componente": [], "ecrane": 0,
		"placa": ""}
	dosar = os.path.dirname(cale)
	try:
		radacina = _citesteXml(cale)
	except Exception as e:
		rez["motiv"], rez["detaliu"] = MOTIV_XML, str(e)[:200]
		return rez
	if radacina.tag != "skin":
		rez["motiv"] = MOTIV_NU_E_SKIN
		return rez
	try:
		puneIncluderile(radacina, dosar, cale, root, cutie)
	except EroareTema as e:
		rez["motiv"], rez["detaliu"] = e.motiv, e.detaliu
		return rez
	try:
		verificaRezolutia(radacina)
	except EroareTema as e:
		rez["motiv"], rez["detaliu"] = e.motiv, e.detaliu
		return rez
	for c in radacina.findall("output"):
		if str(c.attrib.get("id") or "0") == "0":
			for r in c.findall("resolution"):
				rez["latime"], rez["inaltime"] = int(r.attrib.get("xres") or 720), int(r.attrib.get("yres") or 576)
	# R2K: larger than the board held at a previous rejection (warning only; at boot the board decides).
	rez["placa"] = depasestePlaca(rez["latime"], rez["inaltime"])
	fonturi = dosar_fonturi or DOSAR_FONTURI
	for c in radacina.findall("fonts"):
		for font in c.findall("font"):
			f = font.attrib.get("filename", "")
			gasit = _unFont(f, dosar, fonturi) if f else None
			if gasit is None or not fontBun(gasit):
				rez["fonturi"].append(f)
	ecrane = dict((s.attrib.get("name", ""), s) for s in reversed(radacina.findall("screen")))
	rez["ecrane"] = len(ecrane)
	lipsa = set()
	for n in ESENTIALE:
		s = ecrane.get(n)
		if s is None:
			continue
		copii = []
		strangeCopii(s, lambda p: ecrane.get(p), copii)
		for w in copii:
			if w.tag == "widget":
				lipsa.update(componenteLipsa(w, dosar_python))
	rez["componente"] = sorted(lipsa)
	rez["bun"] = True
	return rez


def textAvertisment(v, traducere=None):
	"""What does not stop the skin, but the user should know, or ""."""
	texte = []
	if v.get("placa"):
		texte.append(textPlaca(v["placa"], traducere))
	if v.get("componente"):
		texte.append(_t("Tema nu e completă: lipsesc componentele %s. Ecranele care au nevoie de ele vin de la HD Satelit.",
			traducere) % ", ".join(v["componente"][:6]))
	return " ".join(texte)


def textPlaca(detaliu, traducere=None):
	"""The warning in the selector and web page for a skin larger than the board receives ("1920x1080|2560x1440")."""
	p = (detaliu.split("|") + ["", ""])[:2]
	return _t("Receptorul acesta arată interfața până la %s, iar tema cere %s: la repornire rămâne tema HD Satelit. "
		"Alege FHD (1920x1080) în setările temei.", traducere) % (p[0], p[1])


# ------------------------------------------------------------------ activation log

def citesteActivare(cale=None):
	try:
		with open(cale or ACTIVARE, encoding="utf-8") as f:
			d = json.load(f)
		return d if isinstance(d, dict) else None
	except (IOError, OSError, ValueError):
		return None


def noteazaPornire(aleasa, incarcata, refuz=None, mod_sigur=False, cale=None):
	"""Last two observed boots, with the choice and the actual reason for the reserve."""
	cale = (cale or ACTIVARE) + '.porniri'
	if not _areUndeScrie(cale):
		return False
	vechi = citesteActivare(cale) or {}
	porniri = vechi.get('porniri', [])
	if not isinstance(porniri, list):
		porniri = []
	refuz = refuz or {}
	motiv = 'mod_sigur' if mod_sigur else refuz.get('motiv', '')
	# A personal choice or a reserve without an observed cause does not become a crash attributed to the skin.
	porniri = porniri[-1:] + [{'aleasa': aleasa, 'incarcata': incarcata, 'motiv': motiv,
		'detaliu': str(refuz.get('detaliu', ''))[:400], 'ora': int(time.time()), 'pid': os.getpid()}]
	return scrieActivare({'porniri': porniri}, cale)


def actualizeazaPornire(aleasa, incarcata, motiv, detaliu='', cale=None):
	cale = (cale or ACTIVARE) + '.porniri'
	date = citesteActivare(cale) or {}
	porniri = date.get('porniri', [])
	if isinstance(porniri, list) and porniri and porniri[-1].get('aleasa') == aleasa:
		porniri[-1].update({'incarcata': incarcata, 'motiv': motiv, 'detaliu': str(detaliu)[:400]})
		return scrieActivare({'porniri': porniri}, cale)
	return False


def scrieActivare(date, cale=None):
	"""Atomic write, with data reached on disk before replacement. False when not possible."""
	cale = cale or ACTIVARE
	temp = cale + ".nou"
	try:
		with open(temp, "w", encoding="utf-8") as f:
			json.dump(date, f, ensure_ascii=False)
			f.flush()
			os.fsync(f.fileno())
		os.replace(temp, cale)
		return True
	except (IOError, OSError) as e:
		_jurnal("%s: %s" % (cale, e))
		try:
			os.unlink(temp)
		except OSError:
			pass
		return False


def amprentaFisier(cale):
	try:
		h = hashlib.sha256()
		with open(cale, "rb") as f:
			while True:
				b = f.read(65536)
				if not b:
					break
				h.update(b)
		return h.hexdigest()
	except (IOError, OSError):
		return ""


def _areUndeScrie(cale):
	"""On PC (probes) the settings folder does not exist: no log, no rejection."""
	return os.path.isdir(os.path.dirname(cale))


def pregatesteActivarea(valoare, cale_skin, cale=None):
	"""At choice, before the setting changes. False: cannot be remembered, so the skin does not activate."""
	cale = cale or ACTIVARE
	if not _areUndeScrie(cale):
		return True
	return scrieActivare({"skin": valoare, "stare": "proba", "incercari": 0, "amprenta": amprentaFisier(cale_skin),
		"ora": int(time.time())}, cale)


# 0.7.5 (MI6, 15.11.2026; report of external plugin 474751, ObelixFHD 4.2, Vu+ Duo 4K SE): a skin withdrawn after crashes
# (MOTIV_CADERE) went to the team as "refused: crash" without a reason, because the refusal is decided at the next boot, when the
# exception is no longer in hand. tools/enigma2.sh writes the cause of each unexpected exit: in RAM (EXIT, last exit:
# uptime=, type=, cause= as "python: Components/X.py:12 KeyError: 'a'" or "c++: signal 11, in ...") and at the end of the line
# in the small log ("; cause: ..."). cauzaCaderii gives it as a detail of the refusal, so the report, activation log, and skin
# page have it; the text on the TV remains that of the reason.
IESIRE = "/tmp/hds-enigma2.iesire"
CADERI_JURNAL = "/home/root/logs/hds-caderi.log"
CAUZA_MAXIM = 200
JURNAL_VECHI_S = 6 * 3600
_FARA_CADERE = ("repornire", "oprire", "receptor", "kodi")
_CONTROL = re.compile(r"[\x00-\x1f\x7f]+")


def _cauzaCurata(text):
	text = _CONTROL.sub(" ", str(text or "")).strip()
	if not text or text == "oprire":
		return ""
	return text[:CAUZA_MAXIM]


def cauzaCaderii(pornit=None, iesire=None, jurnal=None):
	"""Cause of the last unexpected interface stop, "" when unknown. started: seconds of uptime from the start of the skin probe; exit
	from RAM is taken only when it is from or after it. First the exit from RAM (a requested exit is not a crash), then the last
	row with the cause from the small log. Does not throw."""
	try:
		d = {}
		with open(iesire or IESIRE, encoding="utf-8", errors="replace") as f:
			for rand in f.read(4096).splitlines():
				k, semn, v = rand.partition("=")
				if semn:
					d[k.strip()] = v.strip()
		up = d.get("uptime", "")
		if d.get("fel") not in _FARA_CADERE and (pornit is None or (up.isdigit() and int(up) >= int(pornit))):
			c = _cauzaCurata(d.get("cauza"))
			if c:
				return c
	except (IOError, OSError, ValueError, TypeError):
		pass
	try:
		with open(jurnal or CADERI_JURNAL, "rb") as f:
			f.seek(0, 2)
			f.seek(max(0, f.tell() - 16384))
			randuri = f.read().decode("utf-8", "replace").splitlines()
		for rand in reversed(randuri):
			# ASI7: and the row of a requested reboot (stop cause, so "" below, as before).
			if ("s-a oprit neasteptat" in rand or "oprita la cerere" in rand) and "; cauza: " in rand:
				try:
					# a line from more than JURNAL_VECHI_S ago is no longer part of the skin test (newer time: the clock jumped, it is taken)
					if time.time() - time.mktime(time.strptime(rand[:19], "%Y-%m-%d %H:%M:%S")) > JURNAL_VECHI_S:
						break
				except (ValueError, OverflowError):
					pass
				c = _cauzaCurata(rand.rsplit("; cauza: ", 1)[1])
				if c:
					return c
				break
	except (IOError, OSError, ValueError):
		pass
	return ""


def laPornire(valoare, cale_skin, cale=None):
	"""Before the skin loads: None = loads; otherwise (reason, detail). Each boot in probe is remembered, so a
	skin that stops the receiver is not loaded endlessly."""
	cale = cale or ACTIVARE
	if not _areUndeScrie(cale):
		return None
	a = citesteActivare(cale) or {}
	amprenta = amprentaFisier(cale_skin)
	acelasi = a.get("skin") == valoare and a.get("amprenta") == amprenta
	if acelasi and a.get("stare") == "bun":
		return None
	if acelasi and a.get("stare") == "refuzat":
		return a.get("motiv") or MOTIV_CADERE, a.get("detaliu") or ""
	incercari = 1
	if acelasi and a.get("stare") == "proba":
		incercari = int(a.get("incercari") or 0) + 1
		if incercari > MAX_INCERCARI:
			return MOTIV_CADERE, cauzaCaderii()
	nou = {"skin": valoare, "stare": "proba", "incercari": incercari, "amprenta": amprenta, "ora": int(time.time()),
		"anuntate": a.get("anuntate", []) if acelasi else []}
	if a.get("skin") == valoare and a.get("lipsa_spusa"):
		# TEH0212B: the missing file of this choice is already stated; it remains stated even after the skin returns (marcheazaLipsa)
		nou["lipsa_spusa"] = True
	if not scrieActivare(nou, cale):
		return MOTIV_SCRIERE, ""
	return None


def stergereConfirmata(radacina, pachet, valoare):
	"""Recover a completed Extensions removal from older releases, including a rotated transaction."""
	if not re.fullmatch(r"enigma2-plugin-skins-[a-z0-9][a-z0-9+.-]*", pachet):
		return ""
	if os.path.lexists(os.path.join(radacina, "var/lib/opkg/info", pachet + ".list")):
		return ""
	activare = citesteActivare() or {}
	dupa = ""
	if activare.get("skin") == valoare and activare.get("amprenta"):
		dupa = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(int(activare.get("ora") or 0)))
	jurnal = os.path.join(radacina, "home/root/logs/hds-extensii.log")
	if not os.path.isfile(jurnal) or os.path.islink(jurnal):
		return ""
	inceput = rezultat = ""
	for cale in (jurnal + ".1", jurnal):
		if not os.path.isfile(cale) or os.path.islink(cale):
			continue
		with open(cale, "rb") as f:
			# Extensions rotates at 128 KiB. Never read an unbounded log during startup.
			f.seek(max(0, os.fstat(f.fileno()).st_size - 132 * 1024))
			date = f.read(132 * 1024).decode("utf-8", "replace")
		for rand in date.splitlines():
			if rand[19:25] != " ---- " or not re.fullmatch(r"\d{4}-\d\d-\d\d \d\d:\d\d:\d\d", rand[:19]):
				continue
			operatie = rand[25:].split()
			if inceput and operatie[:2] == ["cod", "0"] and rand[:19] >= inceput:
				rezultat = inceput
			inceput = ""
			if pachet in operatie:
				# A later install, failed removal or incomplete transaction invalidates the older match.
				rezultat = ""
				if operatie[:2] == ["sterge", "remove"] and rand[:19] >= dupa:
					inceput = rand[:19]
	return ("%s %s" % (rezultat, pachet)) if rezultat else ""


def marcheazaLipsa(valoare, cale=None):
	"""TEH0212B (TODO 15.11 no 98): skin.xml of the chosen skin is missing at boot, and the choice remains (HdsSkinuri.
	pastreazaAlegerea). True when the absence has already been reported to the user and the team for this choice (and after
	a receiver reboot); otherwise it remembers it in the activation log and returns False. The state, fingerprint, attempts, and skin
	announcements remain untouched, so the returning skin starts as before. A new choice (pregatesteActivarea) clears it."""
	cale = cale or ACTIVARE
	if not _areUndeScrie(cale):
		return False
	a = citesteActivare(cale) or {}
	if a.get("skin") == valoare and a.get("lipsa_spusa"):
		return True
	if a.get("skin") != valoare:
		# skin chosen by a panel, without log: a new one, in test, without fingerprint (laPornire takes it as the first boot)
		a = {"skin": valoare, "stare": "proba", "incercari": 0, "amprenta": "", "ora": int(time.time())}
	a["lipsa_spusa"] = True
	scrieActivare(a, cale)
	return False


def probaReusita(cale=None):
	"""Interface ran the entire probe time with the skin: boots are no longer counted."""
	cale = cale or ACTIVARE
	a = citesteActivare(cale)
	if a and a.get("stare") == "proba":
		a["stare"] = "bun"
		a["incercari"] = 0
		scrieActivare(a, cale)


def iesireCeruta(cale=None):
	"""Interface stopped on request (interface reboot, receiver shutdown): this boot is not counted."""
	cale = cale or ACTIVARE
	a = citesteActivare(cale)
	if a and a.get("stare") == "proba" and int(a.get("incercari") or 0) > 0:
		a["incercari"] = int(a["incercari"]) - 1
		scrieActivare(a, cale)


def marcheazaRefuz(valoare, motiv, detaliu="", cale=None, amprenta=None):
	"""Refusal remembered even after receiver reboot (the file in RAM is lost). fingerprint: of the skin file at refusal
	(HdsSkinuri.refuse; "" when missing), so laPornire gives it a new attempt when the file changes (TEH0212B); None =
	fingerprint from the choice, as before."""
	cale = cale or ACTIVARE
	if not _areUndeScrie(cale):
		return
	a = citesteActivare(cale) or {}
	if amprenta is None:
		amprenta = a.get("amprenta", "") if a.get("skin") == valoare else ""
	scrieActivare({"skin": valoare, "stare": "refuzat", "motiv": motiv, "detaliu": detaliu, "amprenta": amprenta,
		"ora": int(time.time())}, cale)


# Match HdsSkinuri.FARA_VINA_TEMEI for the ten-minute crash count.
_FARA_VINA_TEMEI = ("oprire", "paznic", "plugin")


def caderiRecente(acum, caderi, fereastra=600):
	"""Count unexplained exits in the recent window of the launcher's log."""
	n = 0
	try:
		with open(caderi, encoding="utf-8", errors="replace") as f:
			for rand in f:
				p = rand.split()
				if p and p[0].isdigit() and int(p[0]) + fereastra >= acum and (p[2:3] or [""])[0] not in _FARA_VINA_TEMEI:
					n += 1
	except (IOError, OSError):
		pass
	return n


# ------------------------------------------------------------------ report and message

def numeRaport(nume):
	"""Theme name as received by the server (letters, digits, _ . + -)."""
	return "".join(c if c.isalnum() and c.isascii() or c in "_.+-" else "_" for c in nume)[:80] or "tema"


def textRaport(nume, motiv, ecrane, avertismente):
	"""Log section of the report."""
	randuri = ["Tema: %s" % nume, "Motivul: %s" % motiv]
	for e in sorted(ecrane):
		randuri.append("Ecranul %s: %r" % (e, ecrane[e]))
	randuri += avertismente
	return "\n".join(randuri)


ELEMENTE_IN_MESAJ = 5


def detaliuLipsa(ecrane, cate=ELEMENTE_IN_MESAJ):
	"""The first `cate` missing elements from screens, in a short line: component (module path, so it is visible if it is
	a Converter or Renderer) and its screen, otherwise the beginning of the line; plus how many remain. "" when nothing is
	missing. For the report message and file enigma2_crash_*.log (support 430032, 15.11.2026: only the reason reached there,
	the list remained in the server log)."""
	vazute = []
	for ecran in sorted(ecrane or {}):
		for r in (ecrane[ecran] or {}).get("lipsa") or []:
			if "No module named" in r:
				ce = r.split("No module named", 1)[1].strip(" '\"")
			else:
				ce = r.split(": ", 1)[-1][:40]
			bucata = "%s (%s)" % (ce, ecran)
			if ce and bucata not in vazute and not any(v.startswith(ce + " (") for v in vazute):
				vazute.append(bucata)
	if not vazute:
		return ""
	rest = len(vazute) - cate
	return ", ".join(vazute[:cate]) + ((" si inca %d" % rest) if rest > 0 else "")


def trimiteRaport(nume, motiv, ecrane=None, avertismente=None, acum=None, mono=None, detaliu=None):
	"""Skin report, on the wire. Work of HdsPluginExtern (.done, .ok), or None when the same report has already left. Signature
	remains on the reason (the same report does not leave twice); the message also has the first missing elements, or `detaliu`
	when given (screen put on fallback: what the skin lacks, motivEcran)."""
	from Components import HdsPluginExtern as P
	acum = time.time() if acum is None else acum
	mono = time.monotonic() if mono is None else mono
	n = numeRaport(nume)
	sem = P.semnatura(n, EroareTema, "tema:" + motiv, motiv)
	eroare = EroareTema(motiv, detaliu or detaliuLipsa(ecrane))
	avertismente = list(avertismente or []) + (["Detaliu: %s" % detaliu] if detaliu else [])
	raport = P.compuneRaport(P.FEL_TEME, n, "tema", sem, EroareTema, eroare, None, None,
		textRaport(nume, motiv, ecrane or {}, avertismente), 1, acum, mono)
	lucru = P.Lucru(raport)
	lucru.start()
	return lucru


def dejaAnuntat(semn, cale=None):
	"""True when the message and report for `semn` have left for this version of the skin; otherwise it remembers it."""
	cale = cale or ACTIVARE
	a = citesteActivare(cale)
	if a is None:
		return False
	anuntate = a.get("anuntate") or []
	if semn in anuntate:
		return True
	a["anuntate"] = (anuntate + [semn])[-MAX_ANUNTATE:]
	scrieActivare(a, cale)
	return False


def textEchipa(primit, traducere=None):
	return _t("Echipa HD Satelit a primit datele erorii și va încerca să o rezolve.", traducere) if primit else \
		_t("Datele erorii ajung la echipa HD Satelit imediat ce receptorul are internet.", traducere)


def textStare(nume, ecrane, traducere=None):
	"""For selector and web page: what is not working from the on-screen theme, or ""."""
	if not ecrane:
		return ""
	rezerve = [e for e in ecrane if ecrane[e].get("rezerva")]
	lipsa = set()
	for e in ecrane.values():
		lipsa.update(e.get("lipsa", []))
	lipsa = componenteDinRaport(lipsa)
	bucati = []
	if rezerve:
		bucati.append(_t("Un ecran folosește aspectul HD Satelit", traducere) if len(rezerve) == 1 else _t("%d ecrane folosesc aspectul HD Satelit", traducere) % len(rezerve))
	if lipsa:
		bucati.append(_t("lipsesc: %s", traducere) % ", ".join(sorted(lipsa)[:6]))
	if not bucati:
		return ""
	return _t("Tema %s: %s.", traducere) % (nume, "; ".join(bucati))


def mesajEcran(nume, ecran, motiv_text, traducere=None):
	"""On-screen message when a theme screen has been replaced."""
	return _t("Tema %s nu are tot ce îi trebuie pentru ecranul %s: %s. Ecranul folosește aspectul HD Satelit. Receptorul merge "
		"mai departe.", traducere) % (nume, ecran, motiv_text)


class _Anunt(object):
	ceas = None
	lista = []


def _sesiune():
	try:
		from Screens.InfoBar import InfoBar
		return InfoBar.instance.session if InfoBar.instance is not None else None
	except Exception:
		return None


def mesajeCompatibilitate():
	"""The choice is read from memory, including for a message already awaiting the report response."""
	try:
		from Components.config import config
		return bool(config.usage.hds_teme_mesaje.value)
	except (ImportError, AttributeError):
		return True


def _ticAnunt():
	"""The message is shown after the server response arrives (or after at most how long the plugins wait)."""
	from Components import HdsPluginExtern as P
	acum = time.monotonic()
	for a in list(_Anunt.lista):
		lucru = a["lucru"]
		if lucru is None or lucru.gata or acum >= a["termen"]:
			_Anunt.lista.remove(a)
			primit = lucru is not None and lucru.gata and lucru.ok is True
			if a.get("fereastra"):
				try:
					_mesajRefuz(a["text"] + ("\n\n" + textEchipa(primit) if lucru is not None else ""))
				except Exception as e:
					_jurnal("mesajul temei retrase: %r" % (e,))
				continue
			if not mesajeCompatibilitate():
				continue
			sesiune = _sesiune()
			if sesiune is None:
				continue
			try:
				from Screens import HdsAnuntRetea
				text = a["text"] + ("\n" + textEchipa(primit) if lucru is not None else "")
				HdsAnuntRetea.arata(sesiune, text, "", P.DURATA_MESAJ_MS)
			except Exception as e:
				_jurnal("mesajul temei: %r" % (e,))
	if _Anunt.lista and _Anunt.ceas is not None:
		_Anunt.ceas.start(250, True)


def anunta(text, lucru, fereastra=False):
	"""Message on TV (thread enigma2): after the server response to the report `lucru`. `fereastra`: a window with OK, not the small message."""
	if not fereastra and not mesajeCompatibilitate():
		return
	from enigma import eTimer
	from Components import HdsPluginExtern as P
	_Anunt.lista.append({"text": text, "lucru": lucru, "termen": time.monotonic() + P.ASTEPTARE_RASPUNS_S, "fereastra": fereastra})
	if _Anunt.ceas is None:
		_Anunt.ceas = eTimer()
		_Anunt.ceas.callback.append(_ticAnunt)
	_Anunt.ceas.start(250, True)


def rezervaFolosita(nume, ecran, motiv):
	"""skin.readSkin, on the enigma2 thread: a theme screen has been replaced. Once per theme version for each
	screen: on-screen message and report, after the screen work is finished."""
	try:
		from enigma import eTimer
		_Ceasuri.lista.append((nume, ecran, motiv))
		if _Ceasuri.ceas is None:
			_Ceasuri.ceas = eTimer()
			_Ceasuri.ceas.callback.append(_dupaRezerva)
		_Ceasuri.ceas.start(1500, True)
	except Exception as e:
		_jurnal("rezerva ecranului %s: %r" % (ecran, e))


class _Ceasuri(object):
	ceas = None
	lista = []


def _dupaRezerva():
	lista, _Ceasuri.lista = _Ceasuri.lista, []
	for nume, ecran, motiv in lista:
		try:
			if dejaAnuntat("ecran:%s:%s" % (ecran, motiv[0])):
				continue
			text = textMotivEcran(motiv)
			lucru = trimiteRaport(nume, "ecranul %s: %s %r" % (ecran, motiv[0], motiv[1]), detaliu=detaliuRezerva(ecran))
			anunta(mesajEcran(nume, ecran, text), lucru)
		except Exception as e:
			_jurnal("rezerva ecranului %s: %r" % (ecran, e))


def detaliuRezerva(ecran):
	"""What the skin lacks for the screen put on fallback (skin.py keeps it in raportTema[screen]["detail"], from motivEcran), or ""."""
	try:
		import skin
		return ((getattr(skin, "raportTema", None) or {}).get(ecran) or {}).get("detaliu") or ""
	except Exception:
		return ""


def dupaRefuz(refuz, text):
	"""At session startup, after a theme was withdrawn: the report, then a single message with the reason and the phrase about the team, after the server response.
	The message reaches the user even without the report. Do not discard."""
	lucru = None
	if refuz.get("motiv") in (MOTIV_REZOLUTIE_PLACA, MOTIV_DEZINSTALATA):
		# Neither a driver limit nor a requested uninstall is a skin error.
		try:
			_mesajRefuz(text)
		except Exception as e:
			_jurnal("skin notification: %r" % (e,))
		return
	try:
		nume = (refuz.get("skin") or "").split("/")[0] or "tema"
		lucru = trimiteRaport(nume, "refuzata: %s %s" % (refuz.get("motiv", ""), refuz.get("detaliu", "")))
	except Exception as e:
		_jurnal("raportul temei retrase: %r" % (e,))
	try:
		anunta(text, lucru, True)
	except Exception as e:
		_jurnal("mesajul temei retrase: %r" % (e,))
		_mesajRefuz(text)


def _mesajRefuz(text):
	from Screens.MessageBox import MessageBox
	from Tools import Notifications
	Notifications.AddPopup(text, MessageBox.TYPE_WARNING, 0, "hds_skin_refuz")


def dupaProba(nume, ecrane, avertismente):
	"""After the test time, with the skin on screen: what elements could not be loaded, once per skin version. Replaced screens have
	their own message (rezervaFolosita)."""
	lipsa = set()
	for e in ecrane.values():
		lipsa.update(e.get("lipsa", []))
	if not lipsa or dejaAnuntat("elemente:%d" % len(lipsa)):
		return
	lucru = trimiteRaport(nume, "elemente care nu se pot afisa", ecrane, avertismente)
	# An element that our screen does not have is not seen as missing; the user finds out only when a theme component is missing.
	if componenteDinRaport(lipsa):
		anunta(_t("Tema %s are elemente pe care receptorul nu le poate afișa încă. Receptorul merge mai departe.") % nume, lucru)


def componenteDinRaport(lipsa):
	"""Names of components that are not on the receiver, from the report lines."""
	rez = set()
	for r in lipsa:
		if "No module named" in r:
			rez.add(r.split("No module named")[1].strip(" '\"").split(".")[-1])
	return rez


# ------------------------------------------------------------------ screen crashes: from the skin or something else

DOSAR_OPKG_INFO = "/var/lib/opkg/info"
_FISIER_IN_STIVA = re.compile(r'File "([^"]+)"')


def _faraPyc(cale):
	"""Source path for a .pyc (as it appears in the stack): /x/__pycache__/m.cpython-314.pyc and /x/m.pyc become /x/m.py."""
	if not cale.endswith(".pyc"):
		return cale
	dosar, nume = posixpath.split(cale)
	if posixpath.basename(dosar) == "__pycache__":
		dosar = posixpath.dirname(dosar)
		nume = nume.split(".")[0] + ".pyc"
	return posixpath.join(dosar, nume[:-1])


def pachetTemaDeSters(nume, tinte, radacina):
	"""Read only the targeted manifests before opkg removes them. Package and folder names can differ."""
	from Components import HdsPachete as P
	rel = "usr/share/enigma2/%s/skin.xml" % nume
	for tinta in tinte:
		pachet = tinta["nume"]
		if tinta.get("destinatie") == "hdsstick":
			from Components import HdsAplicatiiStick as stick
			info = os.path.join(stick._dosarOpkg(radacina), "info")
			cale = stick.relDinLista
		else:
			info = P._cale(radacina, P.citeste_configurarea(radacina).info_dir)
			cale = lambda r: r.split("\t", 1)[0].strip().lstrip("/")
		try:
			with open(os.path.join(info, pachet + ".list"), encoding="utf-8", errors="replace") as f:
				if any(cale(r) == rel for r in f):
					return pachet
		except OSError:
			continue
	return None


def fisierePachetTema(dosar_tema, info=None):
	"""Files of the opkg package that installed the skin (the one that has <dosar_tema>/skin.xml), with .pyc written as .py. Empty set for a
	manually installed skin."""
	info = info or DOSAR_OPKG_INFO
	skin_xml = dosar_tema.rstrip("/") + "/skin.xml"
	try:
		liste = sorted(n for n in os.listdir(info) if n.endswith(".list"))
	except OSError:
		return frozenset()
	for n in liste:
		try:
			with open(os.path.join(info, n), encoding="utf-8", errors="replace") as f:
				randuri = [r.split("\t")[0].strip() for r in f]
		except (IOError, OSError):
			continue
		if skin_xml in randuri:
			return frozenset(_faraPyc(r) for r in randuri if r)
	return frozenset()


def stivaDinTema(stiva, dosar_tema, info=None):
	"""True when the stack of a screen error passes through a theme file: under its folder or from its package."""
	dosar = dosar_tema.rstrip("/") + "/"
	fisiere = _FISIER_IN_STIVA.findall(stiva or "")
	if any(f.startswith(dosar) for f in fisiere):
		return True
	pachet = None
	for f in fisiere:
		if pachet is None:
			pachet = fisierePachetTema(dosar, info)
			if not pachet:
				return False
		if _faraPyc(f) in pachet:
			return True
	return False


# API1 (0.8.0, Eduard 28.11 11:53): stream relay module access under the previous name, ONLY under external theme. Image
# settings are config.misc.acces_streamrelay_url / _port (Components/HdsMutareSetari.py moved the old values to them); themes
# written for other images (Aglare ServName3 converter, AJPanel) read config.misc.<old_name>_streamrelay_url.getHTML() (host)
# and _port.value and crashed. Elements here are never saved and always show the current image setting value: url =
# host from the relay address (as a list of 4 numbers when it is an IPv4 address, as there), port = port.
PREFIX_RELEU_VECHI = "softcam"


def _gazdaReleu(config):
	try:
		from urllib.parse import urlparse
		text = str(config.misc.acces_streamrelay_url.value or "")
		return urlparse(text if "//" in text else "//" + text).hostname or "127.0.0.1"
	except Exception:
		return "127.0.0.1"


def puneReleuNumeVechi(config):
	from Components.config import ConfigElement

	class ReleuNumeVechi(ConfigElement):
		"""Relay setting under the old name: read-only, not saved, current image setting value."""

		def __init__(self, citeste, text):
			ConfigElement.__init__(self)
			self.__dict__["_citeste"] = citeste
			self.__dict__["_text"] = text
			self.save_disabled = True

		value = property(lambda self: self._citeste(), lambda self, v: None)
		saved_value = property(lambda self: None, lambda self, v: None)

		def getText(self):
			return self._text()

		getHTML = getText
		getMulti = lambda self, selected: ("text", self._text())

		def tostring(self, v):
			return str(v)

		def save(self):
			pass

		def load(self):
			pass

		def cancel(self):
			pass

	try:
		m = config.misc
		if _lipseste(m, "acces_streamrelay_url") or _lipseste(m, "acces_streamrelay_port"):
			return False

		def url():
			g = _gazdaReleu(config)
			parti = g.split(".")
			return [int(x) for x in parti] if len(parti) == 4 and all(x.isdigit() for x in parti) else g

		def port():
			try:
				return int(m.acces_streamrelay_port.value)
			except (TypeError, ValueError):
				return 17999
		pus = False
		for fel, citeste, text in (("url", url, lambda: _gazdaReleu(config)), ("port", port, lambda: str(port()))):
			nume = "%s_streamrelay_%s" % (PREFIX_RELEU_VECHI, fel)
			if _lipseste(m, nume):
				setattr(m, nume, ReleuNumeVechi(citeste, text))
				pus = True
		return pus
	except Exception as e:
		_jurnal("releul sub numele vechi: %r" % (e,))
		return False

# Startup durations separate CPU waiting, without private texts or arguments.
try:
	from Components.HdsMasuraTema import instaleazaMasuratori as _hdsLeagaMasuratori
except ImportError:
	pass
else:
	_hdsLeagaMasuratori(globals(), ['modulExista'])
