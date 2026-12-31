# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsListeImplicite.py: "Default channel lists" screen (Menu > Scanning, advanced mode; data/menu.xml, entryID
# default_lists). Previously, the entry opened the old wizard directly (Screens/ScanSetup.DefaultSatLists), which on
# an image without list packages showed an empty window, without a title, with a single row.
#
# Now the screen has the menu entry title and, in rows (arrows and OK only), what can be done: satellite,
# cable, or terrestrial scanning (only for tuners the receiver has) and import from a USB copy. If the
# image has list packages (.info files with "services" label in /usr/share/enigma2/defaults, those the
# old wizard looks for), the first row opens the old wizard. Package search reads only small .info
# files, without mount (the old wizard attempted a mount on /dev/mtdblock6 at opening).
#
# The same rows and texts are used by the /lists-defaults web page (HdsWebControl/scanare_liste_web.py), via the module
# functions below, which do not require a screen.

import os
import re

from Screens.Screen import Screen

DOSAR_LISTE = "/usr/share/enigma2/defaults"
TIPAR_LISTE = re.compile(r"<tag\s+type\s*=\s*[\"']services[\"']")
MARIME_INFO = 64 * 1024
# (key, required tuner type or None, screen module and class, type given to the screen, web page)
ACTIUNI = (
	# ready-made lists from known authors, downloaded from the internet (Components/HdsListeInternet.py)
	("internet", "DVB-S", "Screens.HdsListeInternet", "HdsListeInternet", None, "/lists-internet"),
	("satelit", "DVB-S", "Screens.ScanerSatelit", "ScanerSatelit", "satelit", "/scan/satelit/satelit"),
	("cablu", "DVB-C", "Screens.ScanerCablu", "ScanerCablu", "operator", "/scan/cablu/operator"),
	("terestru", "DVB-T", "Screens.ScanerTerestru", "ScanerTerestru", "regiune", "/scan/terestru/regiune"),
	("import", None, "Plugins.Extensions.HdsImportSetari.plugin", "HdsImportSetariScreen", None, "/import"),
)


def pe_calculator():
	"""HD Satelit on a computer (Windows, Linux, OS): most have no tuner, and the list serves the receiver of the house, through the network fallback tuner."""
	try:
		from Components.HdsResursePC import pePC
		return pePC()
	except Exception:
		return False


def _t(text):
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


def are_liste(dosar=DOSAR_LISTE, adancime=3):
	"""True if the image has channel list packages (what the old wizard would show)."""
	baza = dosar.rstrip(os.sep).count(os.sep)
	for radacina, dosare, fisiere in os.walk(dosar):
		if radacina.count(os.sep) - baza >= adancime:
			dosare[:] = []
		for nume in fisiere:
			if not nume.endswith(".info"):
				continue
			try:
				with open(os.path.join(radacina, nume), "r", encoding="utf-8", errors="replace") as f:
					if TIPAR_LISTE.search(f.read(MARIME_INFO)):
						return True
			except (OSError, IOError):
				pass
	return False


def texte_actiune(cheie):
	"""(row text, its explanation)."""
	if cheie == "import" and pe_calculator():
		return (_t("Import channels from a receiver or a stick"),
			_t("The channel list of a receiver in your home network, or a backup on a USB stick or on this computer."))
	return {
		"pachete": (_t("Instalează listele din imagine"),
			_t("Deschide asistentul listelor gata făcute din imagine.")),
		"internet": (_t("Descarcă o listă de canale de pe internet"),
			_t("Download a channel list matching your satellites. Your current list is kept; press YELLOW to restore it.")),
		"satelit": (_t("Caută canalele pe satelit"),
			_t("Deschide Scanare, Satelit, După satelit: toate transponderele unui satelit al antenei.")),
		"cablu": (_t("Caută canalele prin cablu"),
			_t("Deschide Scanare, Cablu, După operator: întâi operatorii din țara ta.")),
		"terestru": (_t("Caută canalele terestre"),
			_t("Deschide Scanare, Terestru, După regiune sau operator.")),
		"import": (_t("Importă canalele de pe un stick"),
			_t("Deschide Import canale și setări: o copie de pe stick sau din altă imagine.")),
	}[cheie]


def text_intro(cu_liste):
	if cu_liste:
		return _t("Imaginea are liste de canale gata făcute. Canalele se pot găsi și cu o scanare sau se pot aduce "
			"dintr-o copie de pe stick.")
	if pe_calculator() and not any(are_tuner(tip) for tip in ("DVB-S", "DVB-C", "DVB-T")):
		return _t("Download a ready-made channel list, or bring the channels of a receiver in your home network.")
	return _t("Download a ready-made channel list, scan for channels or import a backup from USB storage.")


def actiuni(are_tuner, cu_liste=False):
	"""Rows: [{"key", "text", "explanation", "web"}]; scans only for tuners the receiver has
	(are_tuner(type) -> bool), import always. On a computer the ready-made lists are always there: downloading one needs no tuner, and
	without the row a new installation had no way to a satellite list (0.8.2.1)."""
	rez = []
	if cu_liste:
		text, explicatie = texte_actiune("pachete")
		rez.append({"cheie": "pachete", "text": text, "explicatie": explicatie, "web": ""})
	for cheie, tip, _modul, _clasa, _fel, web in ACTIUNI:
		if tip is not None and not are_tuner(tip) and not (cheie == "internet" and pe_calculator()):
			continue
		text, explicatie = texte_actiune(cheie)
		rez.append({"cheie": cheie, "text": text, "explicatie": explicatie, "web": web})
	return rez


def are_tuner(tip):
	try:
		from Components.NimManager import nimmanager
		return bool(nimmanager.hasNimType(tip))
	except Exception:
		return True


def _nimic():
	pass


class HdsListeImplicite(Screen):
	"""Rows from actions(); OK or Green opens the highlighted row screen."""

	def __init__(self, session):
		Screen.__init__(self, session)
		from Components.ActionMap import ActionMap
		from Components.Label import Label
		from Components.Sources.List import List
		from Components.Sources.StaticText import StaticText
		from Screens.ScanerCablu import skin_rezerva, culoare_valoare, fonturi_texte, TASTE_RIDICATE
		self.skin = skin_rezerva("HdsListeImplicite", {"eticheta": 744})
		self._fonturi = fonturi_texte("HdsListeImplicite")
		self.cu_liste = are_liste()
		self.actiuni = actiuni(are_tuner, self.cu_liste)
		culoare = culoare_valoare()
		self["lista"] = List([(a["text"], a["cheie"], "", culoare) for a in self.actiuni], enableWrapAround=True)
		self["preview"] = Label("")
		self["stare"] = Label(_t("Alege cu săgețile și apasă OK."))
		self["key_red"] = StaticText(_t("Înapoi"))
		self["key_green"] = StaticText(_t("Deschide"))
		# unused keys remain empty (the fallback skin requires all four, without text they are not visible)
		self["key_yellow"] = StaticText("")
		self["key_blue"] = StaticText("")
		actiuni_taste = {
			"ok": self.deschide,
			"green": self.deschide,
			"cancel": self.close,
			"red": self.close,
			"up": self.sus,
			"down": self.jos,
			"upRepeated": self.sus,
			"downRepeated": self.jos,
			"left": _nimic,
			"right": _nimic,
		}
		actiuni_taste.update((nume, _nimic) for nume in TASTE_RIDICATE)
		self["actions"] = ActionMap(["OkCancelActions", "ColorActions", "DirectionActions"], actiuni_taste, -1)
		# menu entry title (data/menu.xml, default_lists): leads to cable, terrestrial, and import as well, not just
		# satellites
		self.setTitle(_t("Liste implicite de canale"))
		# highlighted row is known only after the list is drawn
		self.onLayoutFinish.append(self._arataExplicatia)

	def _cheie(self):
		curent = self["lista"].getCurrent()
		return curent[1] if curent else None

	def _arataExplicatia(self):
		cheie = self._cheie()
		explicatie = texte_actiune(cheie)[1] if cheie else ""
		self["preview"].setText(text_intro(self.cu_liste) + ("\n\n" + explicatie if explicatie else ""))
		# with enlarged fonts (Text size over 100 %) the text that no longer fits is written smaller
		from Screens.ScanerCablu import potriveste_textul
		for nume in ("preview", "stare"):
			potriveste_textul(self[nume], *self._fonturi[nume])

	def sus(self):
		self["lista"].selectPrevious()
		self._arataExplicatia()

	def jos(self):
		self["lista"].selectNext()
		self._arataExplicatia()

	def deschide(self):
		cheie = self._cheie()
		if cheie == "pachete":
			from Screens.ScanSetup import DefaultSatLists
			self.session.open(DefaultSatLists)
			return
		for c, _tip, modul, clasa, fel, _web in ACTIUNI:
			if c == cheie:
				import importlib
				ecran = getattr(importlib.import_module(modul), clasa)
				if fel is None:
					self.session.open(ecran)
				else:
					self.session.open(ecran, fel)
				return
