# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsFontInterfata: interface font, chosen from the fonts delivered with the image (all under SIL Open Font License
# 1.1, unchanged, with the license next to them in /usr/share/fonts). Same logic for the TV screen
# (Screens/HdsFontInterfata.py) and for the web page /interface-font (HdsWebControl/font_interfata_web.py).
#
# How to change the font: the skin registers the names HdsRegular, HdsBold, HdsCond (and Regular, Bold, RegularHD,
# Fixed) with Open Sans at boot. lib/gdi/font.cpp puts each addFont at the head of the list and searches for the name from
# the head, so a new addFont with the same name wins for everything drawn after it: the choice applies immediately
# (screens opened from now on) and at every boot, after the skin (Screens/FontSetup.aplicaScalareFonturi,
# from Components/SetupDevices). A family without a condensed variant leaves HdsCond on Open Sans
# Condensed. No file reaches addFont without the check from Components/HdsFonturiGoogle.verificaFisierFont (a file that
# is not a font causes eFatal in font.cpp).
#
# The module does not import anything from enigma2 on load: PC tests provide addFont, verification, and config.
import os

DIR_FONTURI = "/usr/share/fonts"
DIR_SKIN = "/usr/share/enigma2/HDSatelit/fonts"
IMPLICIT = "opensans"

# file role -> names from the skin that it takes
NUME_SKIN = {
	"regular": ("HdsRegular", "Regular", "RegularHD"),
	"bold": ("HdsBold", "Bold"),
	"cond": ("HdsCond", "Fixed"),
}
ROLURI = ("regular", "bold", "cond")


def N_(text):
	"""Marker for xgettext (--keyword=N_): texts are translated upon use."""
	return text


# Families, in the order from the list. `limbi` = menu languages whose letters are present in ALL family files
# (tools/acoperire_limbi.py, with fontTools; test test_ecrane_vechi_2_fonturi.py checks them against delivered files).
# Arabic is written anyway with the skin's fallback font (HdsScripturi).
FAMILII = (
	{"id": "opensans", "nume": "Open Sans", "autor": "The Open Sans Project Authors",
	 "fisiere": {"regular": "HdsRegular.ttf", "bold": "HdsBold.ttf", "cond": "HdsCond.ttf"}, "licenta": "OFL.txt",
	 "descriere": N_("Fontul din fabrică: rotund și liniștit, cu toate literele imaginii, latine, chirilice și grecești."),
	 "limbi": "bg ca cs da de el en es et fi fr fy hr hu is it lt lv nl no pl pt ro ru sk sl sq sr sv tr uk uz"},
	{"id": "atkinson", "nume": "Atkinson Hyperlegible", "autor": "Braille Institute of America",
	 "fisiere": {"regular": "AtkinsonHyperlegible-Regular.ttf", "bold": "AtkinsonHyperlegible-Bold.ttf", "cond": None},
	 "licenta": "AtkinsonHyperlegible-OFL.txt",
	 "descriere": N_("Desenat ca literele să nu se încurce (I, l și 1, O și 0): cel mai ușor de citit de departe. "
		"Numai litere latine; textele mici rămân cu Open Sans îngust."),
	 "limbi": "ca cs da de en es et fi fr fy hr hu is it lt lv nl no pl pt ro sl sq sv uz"},
	{"id": "barlow", "nume": "Barlow", "autor": "The Barlow Project Authors",
	 "fisiere": {"regular": "Barlow-Regular.ttf", "bold": "Barlow-Bold.ttf", "cond": "BarlowSemiCondensed-Regular.ttf"},
	 "licenta": "Barlow-OFL.txt",
	 "descriere": N_("Litere înguste, cu colțuri rotunjite, ca pe indicatoarele rutiere: încape mult text pe un rând. "
		"Numai litere latine."),
	 "limbi": "ca cs da de en es et fi fr fy hr hu is it lt lv nl no pl pt ro sk sl sq sv tr uz"},
	{"id": "ptsans", "nume": "PT Sans", "autor": "ParaType",
	 "fisiere": {"regular": "PT_Sans-Web-Regular.ttf", "bold": "PT_Sans-Web-Bold.ttf", "cond": "PT_Sans-Narrow-Web-Regular.ttf"},
	 "licenta": "PT_Sans-OFL.txt",
	 "descriere": N_("Litere calde, ușor de citit, cu toate literele chirilice: potrivit și pentru meniurile în rusă, "
		"ucraineană și sârbă."),
	 "limbi": "bg ca cs da de en es et fi fr fy hr hu is it lt lv nl no pl pt ro ru sk sl sq sr sv tr uk uz"},
)
FAMILIE_CJK = {
	"id": "notocjk", "nume": "Noto Sans CJK SC Regular", "autor": "The Noto Project Authors",
	"fisiere": {"regular": "NotoSansCJKsc-Regular.otf", "bold": "NotoSansCJKsc-Regular.otf", "cond": "NotoSansCJKsc-Regular.otf"},
	"licenta": "NotoSansCJK-OFL.txt",
	"descriere": "简体中文 · 繁體中文 · 日本語 · 한국어",
	"limbi": "zh en ru",
}
# The optional package does not increase the base image and does not offer a choice without an installed file.
if os.path.isfile(os.path.join(DIR_FONTURI, FAMILIE_CJK["fisiere"]["regular"])):
	FAMILII += (FAMILIE_CJK,)
LIMBI_FARA_LITERE_PROPRII = ("ar", "ka", "zh")  # ka, zh: letters from the language package font (Components/HdsLimbaFont.py)


def familie(fid):
	for f in FAMILII:
		if f["id"] == fid:
			return f
	return None


def cale(fid, rol, dir_fonturi=DIR_FONTURI, dir_skin=DIR_SKIN):
	"""Family file for role; None when the family does not have the role (then it remains Open Sans). Open Sans is taken from
	the skin folder (the one registered at boot), otherwise from /usr/share/fonts."""
	f = familie(fid)
	if f is None:
		return None
	nume = f["fisiere"].get(rol)
	if not nume:
		return None
	if fid == IMPLICIT:
		p = os.path.join(dir_skin, nume)
		if os.path.isfile(p):
			return p
	return os.path.join(dir_fonturi, nume)


def marime(fid, dir_fonturi=DIR_FONTURI, dir_skin=DIR_SKIN):
	"""Bytes of the family files on disk (0 when missing)."""
	total = 0
	vazute = set()
	for rol in ROLURI:
		p = cale(fid, rol, dir_fonturi, dir_skin)
		if p and p not in vazute and os.path.isfile(p):
			vazute.add(p)
			total += os.path.getsize(p)
	return total


def _verificare():
	from Components.HdsFonturiGoogle import verificaFisierFont
	return verificaFisierFont


def disponibil(fid, dir_fonturi=DIR_FONTURI, dir_skin=DIR_SKIN, verifica=None):
	"""(True, "") if each family file exists and is a good font; otherwise (False, reason)."""
	f = familie(fid)
	if f is None:
		return False, N_("Fontul acesta nu există în imagine.")
	verifica = verifica or _verificare()
	vazute = set()
	for rol in ROLURI:
		p = cale(fid, rol, dir_fonturi, dir_skin)
		if p is None or p in vazute:
			continue
		vazute.add(p)
		if not os.path.isfile(p):
			return False, N_("Lipsește un fișier al fontului.")
		r = verifica(p)
		if not r.get("bun"):
			return False, N_("Un fișier al fontului e stricat.")
	return True, ""


def codLimba(config=None):
	"""Menu language code (ro from ro_RO)."""
	try:
		if config is None:
			# language of current texts (English when the chosen one lacks a catalog; Components/Language.limbaInterfata)
			import sys
			lg = sys.modules.get("Components.Language")
			ui = lg.limbaInterfata() if lg is not None and hasattr(lg, "limbaInterfata") else ""
			if ui:
				return ui.split("_")[0].lower()
			from Components.config import config
		return str(config.osd.language.value).split("_")[0].lower()
	except Exception:
		return "ro"


def potrivit(fid, limba):
	"""True if the family has all the letters of the menu language."""
	f = familie(fid)
	if f is None:
		return False
	return limba in LIMBI_FARA_LITERE_PROPRII or limba in f["limbi"].split()


def initConfig(config=None):
	if config is None:
		from Components.config import config
	if "osd" not in config.content.items:
		from Components.config import ConfigSubsection
		config.osd = ConfigSubsection()
	if "hds_font_interfata" not in config.osd.content.items:
		from Components.config import ConfigSelection
		config.osd.hds_font_interfata = ConfigSelection(default=IMPLICIT, choices=[(f["id"], f["nume"]) for f in FAMILII])
	return config.osd.hds_font_interfata


def ales(config=None):
	v = initConfig(config).value
	return v if familie(v) is not None else IMPLICIT


def _addFont():
	from enigma import addFont
	return addFont


def inregistreaza(fid, addFont=None, verifica=None, dir_fonturi=DIR_FONTURI, dir_skin=DIR_SKIN):
	"""Gives the skin name (HdsRegular, HdsBold, HdsCond...) to the family files. A role without a file in the family takes
	Open Sans (like when switching back from a font with a condensed variant to one without). (True, "") or (False, reason)."""
	bun, motiv = disponibil(fid, dir_fonturi, dir_skin, verifica)
	if not bun:
		return False, motiv
	addFont = addFont or _addFont()
	for rol in ROLURI:
		p = cale(fid, rol, dir_fonturi, dir_skin) or cale(IMPLICIT, rol, dir_fonturi, dir_skin)
		if p is None or not os.path.isfile(p):
			continue
		for nume in NUME_SKIN[rol]:
			addFont(p, nume, 100, False)
	print("[HdsFontInterfata] fontul interfetei: %s" % fid)
	return True, ""


_proba = {}


def aliasProba(fid, rol, addFont=None, verifica=None, dir_fonturi=DIR_FONTURI, dir_skin=DIR_SKIN):
	"""A name only for testing (HdsProba_<family>_<role>), registered only once, so the test shows the family without
	changing the interface. A missing role takes Open Sans; None if the file is not good."""
	cheie = (fid, rol)
	if cheie in _proba:
		return _proba[cheie]
	p = cale(fid, rol, dir_fonturi, dir_skin) or cale(IMPLICIT, rol, dir_fonturi, dir_skin)
	verifica = verifica or _verificare()
	if p is None or not os.path.isfile(p) or not verifica(p).get("bun"):
		_proba[cheie] = None
		return None
	nume = "HdsProba_%s_%s" % (fid, rol)
	(addFont or _addFont())(p, nume, 100, False)
	_proba[cheie] = nume
	return nume


def aplicaLaPornire(config=None, addFont=None):
	"""After skin: the chosen font, if it is not the factory one (that one was set by the skin)."""
	fid = ales(config)
	if fid == IMPLICIT:
		return False
	bun, motiv = inregistreaza(fid, addFont)
	if not bun:
		print("[HdsFontInterfata] %s nu se poate folosi (%s): ramane Open Sans" % (fid, motiv))
	return bun


def seteaza(fid, config=None, addFont=None, verifica=None, configfile=None, limba=None, dir_fonturi=DIR_FONTURI,
		dir_skin=DIR_SKIN):
	"""Choose interface font: verified, saved and put in place. (True, name) or (False, reason)."""
	f = familie(fid)
	if f is None:
		return False, N_("Fontul acesta nu există în imagine.")
	limba = limba or codLimba(config)
	if not potrivit(fid, limba):
		return False, N_("Fontul acesta nu are toate literele limbii meniului.")
	bun, motiv = inregistreaza(fid, addFont, verifica, dir_fonturi, dir_skin)
	if not bun:
		return False, motiv
	el = initConfig(config)
	el.value = fid
	el.save()
	if configfile is None:
		try:
			from Components.config import configfile
		except ImportError:
			configfile = None
	if configfile is not None:
		configfile.save()
	return True, f["nume"]


def textMarime(octeti):
	if octeti >= 1024 * 1024:
		return ("%.1f MB" % (octeti / 1048576.0)).replace(".", ",")
	return "%d KB" % max(1, int(round(octeti / 1024.0)))


def textLitere(fid, traducere=None):
	t = traducere or (lambda s: s)
	limbi = familie(fid)["limbi"].split()
	parti = [t(N_("latine"))]
	if "ru" in limbi:
		parti.append(t(N_("chirilice")))
	if "el" in limbi:
		parti.append(t(N_("grecești")))
	if "zh" in limbi:
		parti.append("CJK")
	return ", ".join(parti)


def stare(config=None, traducere=None, limba=None, dir_fonturi=DIR_FONTURI, dir_skin=DIR_SKIN):
	"""For the web page: families, current choice and menu language."""
	t = traducere or (lambda s: s)
	limba = limba or codLimba(config)
	acum = ales(config)
	familii = []
	for f in FAMILII:
		familii.append({
			"id": f["id"], "nume": f["nume"], "autor": f["autor"], "descriere": t(f["descriere"]),
			"litere": textLitere(f["id"], t), "marime": textMarime(marime(f["id"], dir_fonturi, dir_skin)),
			"potrivit": potrivit(f["id"], limba), "ales": f["id"] == acum,
			"ingust": bool(f["fisiere"].get("cond")), "licenta": "SIL Open Font License 1.1",
		})
	return {"ales": acum, "limba": limba, "familii": familii}
