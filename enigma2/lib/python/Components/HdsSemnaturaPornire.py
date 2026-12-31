# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsSemnaturaPornire.py: the "HD Satelit <version> · moneasoftware.com & hdsatelit.com" line written over the boot
# image, while the interface loads. The image (/usr/share/backdrop.mvi) is placed by showiframe on the video layer, without
# any text in it; the line is drawn on the OSD, above it, by lib/gdi/ecranpornire.cpp (deseneazaSemnaturaPornire): a dark
# capsule, half-transparent, with centered text, at the bottom, in the same place over any image, and with the image version,
# so the user can see after an update that the new one was installed.
#
# How mytest.py calls it (three places, each in try/except: boot does not depend on it):
#   1. show() as early as possible, after profile("PYTHON_START"): OSD is then 720x576, and the capsule is made
#      at 1920x1080 measurements and placed scaled down (video board stretches OSD to full screen);
#   2. show() again after skin.loadSkinData(): skin changes OSD resolution, and gFBDC::setResolution clears
#      everything drawn, so the capsule is placed again, at skin resolution;
#   3. ascundeLaPrimulDesen() at the same time: at the first step of the main loop (when the first screen opens) it asks
#      the desktop to redraw the capsule location. Usually it is not even needed (resolution change makes the desktop redraw
#      the whole screen), but a skin with the boot resolution would not clear it otherwise.
#
# Text is not translated: at the first step the interface language is not yet loaded, and "HD Satelit 0.1.6" reads the
# same in any language. The font (HdsRegular from image) is registered here under the name HdsSemnatura, because at the
# first step the skin has not yet registered any font; addFont on a file that is not a font stops enigma2 (lib/gdi/font.cpp),
# so the file is verified beforehand (size and signature TrueType/OpenType).
# The module imports nothing from enigma on loading, so it can be tested on PC.
#
# 0.7.7 (OSD; e-mail 6416, Vu+ Solo SE; TODO 15.11 14:22): in the bottom right corner "Enigma2 is starting...", so the user
# knows the interface is loading. It is placed from mytest.py after skin.loadSkinData (arataColt, before show()): a small window
# on the desktop, with the same colors and same height as the signature, drawn on the spot (main loop not running yet); the
# drawing can clear the capsule, that's why show() comes after. It leaves with the signature, at the first step of the loop. Before
# the skin (first show()) there are no fonts and window styles, so the text appears from skin loading until the first screen.
# Interface language is not yet activated: language is read from settings (config.osd.language), translation from its gettext
# catalog, loaded separately (without changing interface language); without translation, English.

#
# HOT0212A (TDN0112S no 217; lme request, forum 1582 #2792): language flag of the chosen language, with the choice "Language
# flag on the startup screen" (config.usage.hds_steag_pornire, No by default; Settings and /settings?id=usage). Choice and language
# are read from the settings file (at startup config is not loaded), so after a language change the next startup shows the new
# language flag. Flags are those from the language list (data/countries, 60x40), chosen the same way as there: the part after "_"
# in the language code (ro_RO -> ro.png, fy_x-FY -> x-fy.png). Location: in the middle, just above the capsule with "HD Satelit
# <version>" (below it remain only 40 points to the screen edge) and below the startup bar panel (HdsBaraPornire.PANOU). It is
# placed with the corner text (after skin.loadSkinData) and leaves with it, at the first loop step.

import os
import re

SITURI = "moneasoftware.com & hdsatelit.com"
NUME_IMAGINE = "HD Satelit"
ALIAS_FONT = "HdsSemnatura"
FONTURI = (
	"/usr/share/fonts/HdsRegular.ttf",
	"/usr/share/enigma2/HDSatelit/fonts/HdsRegular.ttf",
)
IMAGE_VERSION = "/etc/image-version"
# a real font has tens of KB; below that the file is truncated
MARIME_MINIMA_FONT = 10 * 1024
SEMNATURI_FONT = (b"\x00\x01\x00\x00", b"OTTO", b"true", b"ttcf")
LUNGIME_BUILD = 16
# a part of the version with two digits (0.3.10): each part on two digits (Makefile.am, HdsJurnalVersiuni)
LUNGIME_BUILD_LUNG = 19


def N_(text):
	"""Marker for xgettext (po/Makefile.am, --keyword=N_), no effect: text is translated in textColt."""
	return text


# corner text: key (Romanian, like all image texts) and English fallback TRANSLATORS:
# at startup, in the bottom right corner, until the first screen ("Enigma2" remains as is; in Turkish promised
# "Enigma2 başlatılıyor...")
TEXT_COLT = N_("Enigma2 pornește...")
TEXT_COLT_EN = "Enigma2 is starting..."
CALE_SETARI = "/etc/enigma2/settings"
# 1920x1080 dimensions (like the signature in lib/gdi/ecranpornire.cpp: font 30, height 56, 40 from bottom, its
# colors); 48 from the right edge: screen safe area (like the top left spinner, main/enigma.cpp)
COLT_FONT = 30
COLT_INALTIME = 56
COLT_MARGINE_TEXT = 32
COLT_JOS = 40
COLT_DREAPTA = 48
COLT_FUNDAL = (10, 14, 26, 255 - 184)   # gRGB: fourth = transparency (0 full)
COLT_TEXT = (240, 246, 252, 0)
COLT_Z = 100

# flag (HOT0212A): measurements on 1920x1080; signature capsule has SEMN_INALTIME and is positioned at SEMN_JOS from the bottom
# edge (lib/gdi/ecranpornire.cpp); STEAG_SPATIU between flag and capsule
CHEIE_STEAG = "config.usage.hds_steag_pornire"
LIMBA_FABRICA = "ro_RO"
DOSARE_STEAGURI = ("/usr/share/enigma2/countries",)
STEAG_LATIME = 60
STEAG_INALTIME = 40
STEAG_SPATIU = 14
SEMN_INALTIME = 56
SEMN_JOS = 40

_font_pus = [False]
_ceasuri = []
_legaturi = []
_colt = []      # [window, label] visibility of the corner text
_steag = []     # [window, pixmap] while the flag is visible


def _jurnal(text):
	print("[HdsSemnaturaPornire] %s" % text)


def versiuneImagine(cale=IMAGE_VERSION):
	""""0.1.6" from the version= line of /etc/image-version (16 digits: type, major, minor, revision, build date
	and time; 19 digits when a part has two digits, "0.3.10"). Empty string if file is missing or line has a different
	format (other image, emulator)."""
	try:
		with open(cale, "rb") as f:
			text = f.read(4096).decode("utf-8", "replace")
	except (OSError, IOError):
		return ""
	for rand in text.splitlines():
		cheie, _semn, valoare = rand.partition("=")
		if cheie.strip() != "version":
			continue
		valoare = valoare.strip()
		if len(valoare) == LUNGIME_BUILD and valoare.isdigit():
			return "%s.%s.%s" % (valoare[1], valoare[2], valoare[3])
		if len(valoare) == LUNGIME_BUILD_LUNG and valoare.isdigit() and valoare.isascii():
			return "%d.%d.%d" % (int(valoare[1:3]), int(valoare[3:5]), int(valoare[5:7]))
		return ""
	return ""


def textSemnatura(versiune=None):
	"""Line written over the image: "HD Satelit 0.1.6 · moneasoftware.com & hdsatelit.com"; without known version,
	only the sites."""
	if versiune is None:
		from Components.HdsResursePC import versiunePC
		versiune = versiunePC() or versiuneImagine()
	if versiune:
		return "%s %s  ·  %s" % (NUME_IMAGINE, versiune, SITURI)
	return SITURI


def fontBun(cale):
	"""The file appears to be a full TrueType/OpenType font (size and first four bytes)."""
	try:
		if os.path.getsize(cale) < MARIME_MINIMA_FONT:
			return False
		with open(cale, "rb") as f:
			return f.read(4) in SEMNATURI_FONT
	except (OSError, IOError):
		return False


def _puneFont():
	if _font_pus[0]:
		return True
	from enigma import addFont
	for cale in FONTURI:
		if fontBun(cale):
			addFont(cale, ALIAS_FONT, 100, False)
			_font_pus[0] = True
			return True
	_jurnal("niciun font HdsRegular bun; se incearca fontul skinului")
	return False


def arata():
	"""Draw the signature on the OSD, at current resolution. True if drawn. Do not throw."""
	try:
		_puneFont()
		from enigma import deseneazaSemnaturaPornire
		cod = deseneazaSemnaturaPornire(textSemnatura())
		if cod:
			_jurnal("nedesenata (cod %d)" % cod)
		return cod == 0
	except Exception as eroare:
		_jurnal("nedesenata: %s" % eroare)
		return False


def valoareSetari(nume, cale=None):
	"""The value of key `nume` from the settings file, or "" (missing file, missing line: factory value)."""
	try:
		with open(cale or CALE_SETARI, "rb") as f:
			text = f.read(1024 * 1024).decode("utf-8", "replace")
	except (OSError, IOError):
		return ""
	for rand in text.splitlines():
		cheie, _semn, valoare = rand.partition("=")
		if cheie.strip() == nume:
			return valoare.strip()
	return ""


def limbaSetari(cale=None):
	"""config.osd.language from the settings file ("tr_TR"), or "" (file missing, line missing: factory language)."""
	return valoareSetari("config.osd.language", cale)


def steagPornit(cale=None):
	""""Language flag on the startup screen" choice from the settings file (Not factory: config does not write the factory
	value, so only the "=True" line enables it)."""
	return valoareSetari(CHEIE_STEAG, cale).lower() == "true"


def _dosareSteaguri():
	"""Theme flags folder (like language list, Screens/LanguageSelection.py), then the image's folder."""
	rez = []
	try:
		from Tools.Directories import resolveFilename, SCOPE_CURRENT_SKIN
		rez.append(os.path.dirname(resolveFilename(SCOPE_CURRENT_SKIN, "countries/ro.png")))
	except Exception:
		pass
	return rez + [d for d in DOSARE_STEAGURI if d not in rez]


def fisierSteag(limba=None, dosar=None):
	"""Path of the language flag "ro_RO" (the part after "_", in lowercase, like the language list), from `dosar` or from the
	flag folders; empty language = factory default; None when there is no flag for it."""
	limba = limba or LIMBA_FABRICA
	tara = (limba.split("_", 1)[1] if "_" in limba else limba).lower()
	if not re.match(r"^[a-z0-9-]{1,8}$", tara):
		return None
	for d in ([dosar] if dosar else _dosareSteaguri()):
		cale = os.path.join(d, tara + ".png")
		if os.path.isfile(cale):
			return cale
	return None


def arataSteag():
	"""After skin.loadSkinData, with choice enabled: chosen language flag above the signature (see header), drawn on the spot.
	True if placed. Do not throw. After it, show() must be called (desktop drawing may clear the capsule)."""
	try:
		if not steagPornit(CALE_SETARI):
			return False
		cale = fisierSteag(limbaSetari(CALE_SETARI))
		if not cale:
			_jurnal("niciun steag pentru limba %r" % limbaSetari(CALE_SETARI))
			return False
		from enigma import eWindow, ePixmap, eSize, ePoint, getDesktop
		from Tools.LoadPixmap import LoadPixmap
		desktop = getDesktop(0)
		marime = desktop.size()
		lw, lh = marime.width(), marime.height()
		if lw < 64 or lh < 64:
			return False
		fx, fy = lw / 1920.0, lh / 1080.0
		latime = max(1, int(round(STEAG_LATIME * fx)))
		inaltime = max(1, int(round(STEAG_INALTIME * fy)))
		fereastra = eWindow(desktop, COLT_Z)
		fereastra.setFlag(eWindow.wfNoBorder)
		try:
			fereastra.setAnimationMode(0)
		except Exception:
			pass
		fereastra.resize(eSize(latime, inaltime))
		fereastra.move(ePoint((lw - latime) // 2,
			lh - int(round((SEMN_JOS + SEMN_INALTIME + STEAG_SPATIU) * fy)) - inaltime))
		pixmap = ePixmap(fereastra.child())
		pixmap.move(ePoint(0, 0))
		pixmap.resize(eSize(latime, inaltime))
		try:
			pixmap.setScale(1)
		except Exception:
			pass
		pixmap.setPixmap(LoadPixmap(cale))
		fereastra.show()
		_steag[:] = [fereastra, pixmap]
		desktop.paint()
		_jurnal("steagul pus: %s" % os.path.basename(cale))
		return True
	except Exception as eroare:
		_jurnal("steagul nepus: %s" % eroare)
		return False


def ascundeSteag():
	"""Flag leaves (its place is redrawn at the next desktop draw). Do not throw."""
	if not _steag:
		return
	try:
		_steag[0].hide()
	except Exception as eroare:
		_jurnal("steagul nu s-a ascuns: %s" % eroare)
	del _steag[1:]
	del _steag[:]


def _dosarCataloage():
	try:
		from Tools.Directories import resolveFilename, SCOPE_LANGUAGE
		return resolveFilename(SCOPE_LANGUAGE, "")
	except Exception:
		return "/usr/share/enigma2/po/"


def textColt(limba=None, dosar=None):
	""""Enigma2 starting..." in the given language (default is the one from settings, "ro_RO" from factory): from the language's gettext catalog,
	loaded separately; a language without a catalog or without translation defaults to English (en catalog, then TEXT_COLT_EN). Do not discard."""
	if limba is None:
		from Components.HdsResursePC import pePC
		limba = limbaSetari() or ("en_EN" if pePC() else "ro_RO")     # LNX3112A: before a language was chosen a computer showed this in Romanian
	if limba.split("_")[0].lower() == "ro":
		return TEXT_COLT
	if dosar is None:
		dosar = _dosarCataloage()
	import gettext
	for coduri in ([limba], ["en_EN"]):
		try:
			t = gettext.translation("enigma2", dosar, languages=coduri, fallback=True).gettext(TEXT_COLT)
		except Exception:
			t = TEXT_COLT
		if t and t != TEXT_COLT:
			return t
	return TEXT_COLT_EN


def arataColt(text=None):
	"""After skin.loadSkinData: bottom right corner text (see header), drawn on the spot. True if placed. Do not
	throw. After it, show() must be called (desktop drawing may clear the capsule)."""
	try:
		from enigma import eWindow, eLabel, eSize, ePoint, gFont, gRGB, getDesktop
		if text is None:
			text = textColt()
		_puneFont()
		desktop = getDesktop(0)
		marime = desktop.size()
		lw, lh = marime.width(), marime.height()
		if lw < 64 or lh < 64:
			return False
		fx, fy = lw / 1920.0, lh / 1080.0
		inaltime = max(1, int(round(COLT_INALTIME * fy)))
		fereastra = eWindow(desktop, COLT_Z)
		fereastra.setFlag(eWindow.wfNoBorder)
		try:
			fereastra.setAnimationMode(0)
		except Exception:
			pass
		eticheta = eLabel(fereastra.child())
		# HdsRegular (signature alias) when it could be registered, otherwise the skin's regular font
		eticheta.setFont(gFont(ALIAS_FONT if _font_pus[0] else "Regular", max(8, int(round(COLT_FONT * fy)))))
		eticheta.setNoWrap(1)
		eticheta.resize(eSize(lw, inaltime))
		eticheta.setText(text)
		latimeText = eticheta.calculateSize().width()
		latime = min(lw - 2 * int(COLT_DREAPTA * fx), latimeText + 2 * int(round(COLT_MARGINE_TEXT * fx)))
		if latimeText <= 0 or latime <= 0:
			return False
		fereastra.resize(eSize(latime, inaltime))
		fereastra.move(ePoint(lw - latime - int(round(COLT_DREAPTA * fx)), lh - inaltime - int(round(COLT_JOS * fy))))
		fereastra.setBackgroundColor(gRGB(*COLT_FUNDAL))
		try:
			fereastra.setCornerRadius(inaltime // 2)
		except Exception:
			pass
		eticheta.move(ePoint(0, 0))
		eticheta.resize(eSize(latime, inaltime))
		eticheta.setHAlign(eLabel.alignCenter)
		eticheta.setVAlign(eLabel.alignCenter)
		eticheta.setForegroundColor(gRGB(*COLT_TEXT))
		eticheta.setBackgroundColor(gRGB(*COLT_FUNDAL))
		eticheta.setTransparent(1)
		fereastra.show()
		_colt[:] = [fereastra, eticheta]
		desktop.paint()
		_jurnal("textul din colt pus: %s" % text)
		return True
	except Exception as eroare:
		_jurnal("textul din colt nepus: %s" % eroare)
		return False


def ascundeColt():
	"""Corner window leaves (its place is redrawn at the next desktop draw). Do not throw."""
	if not _colt:
		return
	try:
		_colt[0].hide()
	except Exception as eroare:
		_jurnal("textul din colt nu s-a ascuns: %s" % eroare)
	del _colt[1:]     # label (window child) first, then window
	del _colt[:]


def _ascunde():
	try:
		from enigma import ascundeSemnaturaPornire
		ascundeSemnaturaPornire()
	except Exception as eroare:
		_jurnal("nu am putut cere redesenarea: %s" % eroare)
	ascundeColt()
	ascundeSteag()
	del _ceasuri[:]
	del _legaturi[:]


def ascundeLaPrimulDesen():
	"""At the first step of the main loop, the signature place is redrawn (see header). Do not throw."""
	try:
		from enigma import eTimer
		ceas = eTimer()
		try:
			ceas.callback.append(_ascunde)
		except AttributeError:
			_legaturi.append(ceas.timeout.connect(_ascunde))
		_ceasuri.append(ceas)
		ceas.start(0, True)
		return True
	except Exception as eroare:
		_jurnal("ascunderea nu s-a putut programa: %s" % eroare)
		return False
