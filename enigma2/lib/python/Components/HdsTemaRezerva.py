# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""The interface without HDSatelit/skin.xml (RPT2212A; dm920, vusolo2 and vuultimo4k, reports 12-21.12.2026).

An installer of another author deleted the main file of the theme of the image, or left it cut. With it went the fonts, the colours and
the window style: every start ended in a FATAL error, safe mode included. Now skin.py loads instead skin_rezerva.xml, the beginning of
that file kept outside the theme folder, and takes the screens from skin_simplu.xml, which has all of them. When the whole folder is
gone, the screens are the old ones of skin_default.xml and the fonts those of /usr/share/fonts. After the start the user is asked
whether to repair the image (Components/HdsActualizari.reparaImaginea, the same as in Software update and on the web page).

This module is imported by skin.py while the interface starts: nothing from enigma2 at the top."""
import os
from xml.etree.ElementTree import ParseError

TEMA = "HDSatelit/skin.xml"
ECRANE = "HDSatelit/skin_simplu.xml"
REZERVA = "skin_rezerva.xml"
ASTEPTARE_S = 120
_stare = {"eroare": "", "cale": "", "stricat": False, "ecrane": True}


def lipsa():
	"""Why the theme of the image could not be read, "" when it was."""
	return _stare["eroare"]


def pune(incarca, dom_skins, surse, cale, dosar_fonturi, eroare, jurnal=print):
	"""Called by skin.py instead of the theme that did not load: incarca is its loadSkin, dom_skins and surse its lists, cale
	the full path of the theme file. Does not throw."""
	_stare.update(eroare=str(eroare) or type(eroare).__name__, cale=cale, stricat=isinstance(eroare, ParseError))
	dosar = os.path.dirname(cale)
	ecrane = any(surse.get(id(r)) == ECRANE for _p, r in dom_skins)
	if not ecrane:
		try:
			incarca(ECRANE)
			ecrane = True
		except Exception as e:
			jurnal("tema de rezerva: fara ecranele din %s: %s" % (ECRANE, e))
	try:
		radacina = incarca(REZERVA)
	except Exception as e:
		jurnal("tema de rezerva nu s-a incarcat: %s" % e)
		return
	# it stands for the theme file: its pictures and fonts are in the theme folder
	dom_skins[-1] = (dosar + "/", radacina)
	surse[id(radacina)] = TEMA
	for font in radacina.iter("font"):
		nume = os.path.basename(font.get("filename") or "")
		if nume and not os.path.isfile(os.path.join(dosar, font.get("filename"))) and os.path.isfile(os.path.join(dosar_fonturi, nume)):
			font.set("filename", nume)
	_stare["ecrane"] = ecrane
	if not ecrane:
		# the screens of skin_default.xml are drawn for 720x576, the resolution before any theme
		for iesire in radacina.findall("output"):
			radacina.remove(iesire)
	jurnal("tema de rezerva pusa in locul lui %s" % TEMA)


def pregatesteRepararea():
	"""Before an image repair, which puts back only missing files: a theme file whose XML is broken is put aside. True when it was."""
	cale = _stare["cale"]
	if not _stare["stricat"] or not os.path.isfile(cale):
		return False
	try:
		os.replace(cale, cale + ".stricat")
		return True
	except OSError as e:
		print("[HdsTemaRezerva] %s" % e)
		return False


def _raspuns(da):
	if not da:
		return
	try:
		from Components import HdsActualizari as A
		from Plugins.Extensions.HdsWebControl.actualizari_web import reporneste_rapid
		from Screens.HdsActualizari import HdsActualizari
		from Screens.InfoBar import InfoBar
		sesiune = InfoBar.instance.session
		A.actualizari.reparaImaginea(reporneste_rapid(lambda: sesiune))
		# the screen says what is being done and what was put back
		sesiune.open(HdsActualizari)
	except Exception as e:
		print("[HdsTemaRezerva] repararea imaginii: %r" % (e,))


def intreaba(t):
	"""One question after the start, with texts the image already has; t: the translation function."""
	from Components import HdsActualizari as A
	from Screens.MessageBox import MessageBox
	from Tools import Notifications
	intrebare = "%s?" % t(A.TITLU_REPARA)
	if _stare["ecrane"]:
		text = "%s%s\n\n%s\n\n%s" % (t("The skin has errors, the receiver keeps working:\n"), TEMA, t(A.TEXT_REPARA_NOTA), intrebare)
	else:
		# the message box of skin_default.xml has room for two rows
		text = "%s\n%s" % (TEMA, intrebare)
	Notifications.AddNotificationWithCallback(_raspuns, MessageBox, text, type=MessageBox.TYPE_YESNO, timeout=ASTEPTARE_S,
		timeout_default=False)
