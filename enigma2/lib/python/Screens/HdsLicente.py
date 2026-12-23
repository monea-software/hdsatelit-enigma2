# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsLicente.py: "Licenses" screen (Menu > System Information > Licenses, next to "About image"): programs
# in the image and their licenses, components from manufacturer packages, fonts, channel lists, image owner,
# and source code address for the version. OK on a row opens the license text (HdsLicenteText). Only arrows
# and OK: Up/Down row, Left/Right page, OK text, EXIT closes.
#
# Data and texts are in Components/HdsLicente.py (same in /licences web page). The list from the image and package
# status (installed after build, different build) are read on a thread; the screen collects them from a eTimer (until
# then "Reading...") and places new packages first in the list. A read list remains in memory.
#
# A license text is read when displayed, one by one (not all row texts at opening): a long text is split
# into parts of at most RANDURI_PARTE lines, and Left/Right navigate through parts and then through row texts.
#
# Skin: <screen name="HdsLicente"> and <screen name="HdsLicenteText"> blocks from HDSatelit skin (1920x1080).
# For other skins, the fallback skin below, created at opening based on screen size, only with "Regular"
# font and hardcoded colors.

from enigma import eTimer, getDesktop

from .Screen import Screen
from Components.ActionMap import ActionMap
from Components.MenuList import MenuList
from Components.ScrollLabel import ScrollLabel
from Components.Sources.StaticText import StaticText
from Components import HdsLicente as L

# how often the status read on the thread is collected
PAS_MS = 250

# layout from the HDSatelit skin (1920x1080), same in the fallback skin. Font size chosen by the user (80-130 %)
# increases the font, not the boxes, so boxes hold the text even
#   at 130 %: text: 2 lines of 32 px (list status; for old list only what changed), with room for 130 % letters
#     (2 lines of 42 px); author,
#   detail: one line of 26 px each (image owner, source code URL); list: 10
#   lines of 48 px; row:
#   explanation of the selected row, 4 lines of 26 px (3 at 130 %);
#   help: 1 line of 24 px.
ASEZARE = {
	"px": 120, "py": 48, "pl": 1680, "ph": 984, "linie": 2,
	"mx": 40, "cl": 1600,
	"ty": 24, "th": 60, "tf": 42,
	"xy": 88, "xh": 114, "xf": 32,
	"uy": 202, "uh": 36,
	"dy": 238, "dh": 36, "df": 26,
	"ly": 276, "lh": 480, "li": 48, "lf": 30,
	"ry": 764, "rh": 160,
	"ay": 932, "ah": 36, "af": 24,
}
RANDURI_LISTA = 10

ASEZARE_TEXT = {
	"px": 120, "py": 48, "pl": 1680, "ph": 984, "linie": 2,
	"mx": 40, "cl": 1600,
	"ty": 24, "th": 60, "tf": 42,
	"sy": 88, "sh": 40, "sf": 26,
	"xy": 140, "xh": 780, "xf": 30,
	"ay": 932, "ah": 36, "af": 24,
}


def _scalat(asezare, latime, inaltime):
	"""Same layout scaled down by a single factor (given by height, as long as the window fits in width), window
	centered."""
	f = min(inaltime / 1080.0, (latime - 40) / float(asezare["pl"]))
	return dict((k, max(1, int(round(v * f)))) for k, v in asezare.items())


def skinRezerva(latime, inaltime):
	"""List skin when the chosen skin does not have the HdsLicente block."""
	v = _scalat(ASEZARE, latime, inaltime)
	# list has exactly RANDURI_LISTA lines after rounding (otherwise the scrollbar appears earlier)
	v["lh"] = v["li"] * RANDURI_LISTA
	v["ry"] = v["ly"] + v["lh"] + max(1, int(round(8 * v["li"] / 48.0)))
	v["ay"] = v["ry"] + v["rh"] + max(1, int(round(8 * v["li"] / 48.0)))
	v["ph"] = v["ay"] + v["ah"] + max(1, int(round(16 * v["li"] / 48.0)))
	return """
	<screen name="HdsLicente" position="center,center" size="%(pl)d,%(ph)d" flags="wfNoBorder" backgroundColor="#00101828" title="Licențe">
		<eLabel position="0,0" size="%(pl)d,%(linie)d" backgroundColor="#00ffffff" zPosition="1" />
		<widget source="titlu" render="Label" position="%(mx)d,%(ty)d" size="%(cl)d,%(th)d" font="Regular;%(tf)d" valign="center" foregroundColor="#00f2f4f8" backgroundColor="#00101828" transparent="1" noWrap="1" zPosition="1" />
		<widget source="text" render="Label" position="%(mx)d,%(xy)d" size="%(cl)d,%(xh)d" font="Regular;%(xf)d" valign="top" foregroundColor="#00f2f4f8" backgroundColor="#00101828" transparent="1" zPosition="1" />
		<widget source="autor" render="Label" position="%(mx)d,%(uy)d" size="%(cl)d,%(uh)d" font="Regular;%(df)d" valign="center" foregroundColor="#00c9d2e3" backgroundColor="#00101828" transparent="1" noWrap="1" zPosition="1" />
		<widget source="detaliu" render="Label" position="%(mx)d,%(dy)d" size="%(cl)d,%(dh)d" font="Regular;%(df)d" valign="center" foregroundColor="#00c9d2e3" backgroundColor="#00101828" transparent="1" noWrap="1" zPosition="1" />
		<widget name="list" position="%(mx)d,%(ly)d" size="%(cl)d,%(lh)d" itemHeight="%(li)d" font="Regular;%(lf)d" foregroundColor="#00f2f4f8" backgroundColor="#00101828" backgroundColorSelected="#00374ea1" foregroundColorSelected="#00ffffff" transparent="1" scrollbarMode="showOnDemand" zPosition="2" />
		<widget source="rand" render="Label" position="%(mx)d,%(ry)d" size="%(cl)d,%(rh)d" font="Regular;%(df)d" valign="top" foregroundColor="#00c9d2e3" backgroundColor="#00101828" transparent="1" zPosition="1" />
		<widget source="ajutor" render="Label" position="%(mx)d,%(ay)d" size="%(cl)d,%(ah)d" font="Regular;%(af)d" valign="center" foregroundColor="#00a0a8b8" backgroundColor="#00101828" transparent="1" noWrap="1" zPosition="1" />
	</screen>""" % v


def skinRezervaText(latime, inaltime):
	"""License text skin when the chosen skin does not have the HdsLicenteText block."""
	v = _scalat(ASEZARE_TEXT, latime, inaltime)
	return """
	<screen name="HdsLicenteText" position="center,center" size="%(pl)d,%(ph)d" flags="wfNoBorder" backgroundColor="#00101828" title="Licențe">
		<eLabel position="0,0" size="%(pl)d,%(linie)d" backgroundColor="#00ffffff" zPosition="1" />
		<widget source="titlu" render="Label" position="%(mx)d,%(ty)d" size="%(cl)d,%(th)d" font="Regular;%(tf)d" valign="center" foregroundColor="#00f2f4f8" backgroundColor="#00101828" transparent="1" noWrap="1" zPosition="1" />
		<widget source="parte" render="Label" position="%(mx)d,%(sy)d" size="%(cl)d,%(sh)d" font="Regular;%(sf)d" valign="center" foregroundColor="#00c9d2e3" backgroundColor="#00101828" transparent="1" noWrap="1" zPosition="1" />
		<widget name="text" position="%(mx)d,%(xy)d" size="%(cl)d,%(xh)d" font="Regular;%(xf)d" foregroundColor="#00f2f4f8" backgroundColor="#00101828" transparent="1" zPosition="1" />
		<widget source="ajutor" render="Label" position="%(mx)d,%(ay)d" size="%(cl)d,%(ah)d" font="Regular;%(af)d" valign="center" foregroundColor="#00a0a8b8" backgroundColor="#00101828" transparent="1" noWrap="1" zPosition="1" />
	</screen>""" % v


def _nimic():
	pass


class HdsLicente(Screen):
	def __init__(self, session):
		marime = getDesktop(0).size()
		self.skin = skinRezerva(marime.width(), marime.height())
		Screen.__init__(self, session)
		titlu = _("Licențe")
		self.setTitle(titlu)
		self._lista, self._eroare, self._citit = L.listaTinuta()
		self._stare = None
		self._randuri = []
		# user moved the cursor: after a new read it stays on the same row; otherwise the cursor stays on the first row (packages
		# installed after build are at the end of the list, Components/HdsLicente.py)
		self._mutat = False
		self["titlu"] = StaticText(titlu)
		self["text"] = StaticText("")
		self["autor"] = StaticText(L.textAutor())
		self["detaliu"] = StaticText("")
		self["list"] = MenuList([])
		self["rand"] = StaticText("")
		self["ajutor"] = StaticText(_("OK: textul licenței    Stânga/Dreapta: pagina    EXIT: închide"))
		self["actiuni"] = ActionMap(["OkCancelActions", "DirectionActions"], {
			"ok": self.ok,
			"cancel": self.close,
			"up": self._sus,
			"down": self._jos,
			"left": self._paginaSus,
			"right": self._paginaJos,
			"upRepeated": self._sus,
			"downRepeated": self._jos,
			"leftRepeated": self._paginaSus,
			"rightRepeated": self._paginaJos,
			# key release: nothing to do, but bound so the log doesn't write "unknown action"
			"upUp": _nimic,
			"downUp": _nimic,
			"leftUp": _nimic,
			"rightUp": _nimic,
		}, -1)
		self["list"].onSelectionChanged.append(self._randAles)
		self._ceas = eTimer()
		self._ceas.callback.append(self._culege)
		self.onLayoutFinish.append(self._porneste)
		self.onClose.append(self._laInchidere)

	def _porneste(self):
		self._randuriMarite()
		self._arata()
		self._culege()

	def _randuriMarite(self):
		"""Scaled text (Text size over 100 %): list row (itemHeight from skin, which does not scale) grows with the percentage,
		like its font; at 130 % the selected row text went out of the band (cut off at the bottom). At 100 % nothing
		changes."""
		try:
			from Components import HdsMarireText as MT
			MT.randuriMarite(self["list"])
		except Exception as e:
			print("[HdsLicente] textul marit: %s" % e)

	def _culege(self):
		# list read by the thread is taken from memory (listaTinuta only performs a status check); while not read, it is requested from the thread
		# (a thread that is already running is not started a second time)
		schimbat = False
		if not self._citit:
			self._lista, self._eroare, self._citit = L.listaTinuta()
			schimbat = self._citit
		st, se_citeste = L.cereStare(din_nou=not self._citit)
		if st is not None and st != self._stare:
			self._stare = st
			schimbat = True
		if schimbat:
			self._arata()
		if se_citeste or not self._citit:
			self._ceas.start(PAS_MS, True)

	def _arata(self):
		if not self._citit:
			sus = {"stare": L.STARE_CITESTE}
		elif self._lista is None:
			sus = {"stare": self._eroare}
		else:
			sus = self._stare
		text, detaliu = L.texteSus(self._lista if self._citit else None, sus)
		self["text"].setText(text)
		self["detaliu"].setText(detaliu)
		ales = None
		index = self["list"].getSelectionIndex() if self._randuri else 0
		if 0 <= index < len(self._randuri):
			ales = self._randuri[index]["id"]
		noi = (self._stare or {}).get("pachete_noi") or []
		self._randuri = L.randuri(self._lista, noi)
		if self._randuri:
			self["list"].setList([r["scurt"] for r in self._randuri])
			self["ajutor"].setText(_("OK: textul licenței    Stânga/Dreapta: pagina    EXIT: închide"))
		elif self._citit:
			# missing or corrupted list: a row stating where the licenses are, instead of an empty list
			self["list"].setList([L.randFaraLista()])
			self["ajutor"].setText(_("EXIT: închide"))
		else:
			self["list"].setList([])
			self["ajutor"].setText(_("EXIT: închide"))
		if not self._mutat:
			self["list"].moveToIndex(0)
		else:
			for i, r in enumerate(self._randuri):
				if ales is not None and r["id"] == ales:
					self["list"].moveToIndex(i)
					break
		self._randAles()

	def _randAles(self):
		index = self["list"].getSelectionIndex()
		if 0 <= index < len(self._randuri):
			self["rand"].setText(self._randuri[index]["detaliu"])
		else:
			self["rand"].setText("")

	def _sus(self):
		self._mutat = True
		self["list"].up()

	def _jos(self):
		self._mutat = True
		self["list"].down()

	def _paginaSus(self):
		self._mutat = True
		self["list"].pageUp()

	def _paginaJos(self):
		self._mutat = True
		self["list"].pageDown()

	def ok(self):
		index = self["list"].getSelectionIndex()
		if 0 <= index < len(self._randuri):
			self.session.open(HdsLicenteText, self._randuri[index])

	def _laInchidere(self):
		self._ceas.stop()


class HdsLicenteText(Screen):
	"""License text of a row: each license file is a text (a long text, multiple parts). Only the shown text is
	read from the image. Left/Right move to the next part or text, Up/Down scrolls, OK or EXIT returns to the list.
	A row without texts shows its explanation (what it is, the file, the package, the license)."""

	def __init__(self, session, rand):
		marime = getDesktop(0).size()
		self.skin = skinRezervaText(marime.width(), marime.height())
		Screen.__init__(self, session)
		self._rand = rand
		titlu = ("%s %s" % (rand.get("nume") or "", rand.get("versiune") or "")).strip()
		self.setTitle(titlu)
		self._texte = L.textePentru(rand)
		self._k = 0
		self._bucati = None
		self._j = 0
		self["titlu"] = StaticText(titlu)
		self["parte"] = StaticText("")
		self["text"] = ScrollLabel("")
		self["ajutor"] = StaticText("")
		self["actiuni"] = ActionMap(["OkCancelActions", "DirectionActions"], {
			"ok": self.close,
			"cancel": self.close,
			"up": self["text"].pageUp,
			"down": self["text"].pageDown,
			"left": self._inapoi,
			"right": self._inainte,
			"upRepeated": self["text"].pageUp,
			"downRepeated": self["text"].pageDown,
			"leftRepeated": self._inapoi,
			"rightRepeated": self._inainte,
			"upUp": _nimic,
			"downUp": _nimic,
			"leftUp": _nimic,
			"rightUp": _nimic,
		}, -1)
		self.onLayoutFinish.append(self._arata)

	def _citesteTextul(self, k, ultima=False):
		"""Reads text k (only that one) and chooses the first part, or the last one when coming back."""
		self._k = k
		self._bucati = L.partiText(self._texte[k][1])
		self._j = len(self._bucati) - 1 if ultima else 0

	def _mai_multe(self):
		return len(self._texte) > 1 or len(self._bucati or []) > 1

	def _arata(self):
		if not self._texte:
			self["parte"].setText("")
			self["text"].setText(L.explicatieFaraText(self._rand))
			self["ajutor"].setText(_("OK sau EXIT: înapoi"))
			return
		if self._bucati is None:
			self._citesteTextul(self._k)
		nume = self._texte[self._k][0]
		self["parte"].setText(L.linieParte(nume, self._k, len(self._texte), self._j, len(self._bucati)))
		self["text"].setText(self._bucati[self._j])
		if self._mai_multe():
			self["ajutor"].setText(_("Sus/Jos: derulare    Stânga/Dreapta: alt text    OK sau EXIT: înapoi"))
		else:
			self["ajutor"].setText(_("Sus/Jos: derulare    OK sau EXIT: înapoi"))

	def _inapoi(self):
		if not self._texte or not self._mai_multe():
			return
		if self._j > 0:
			self._j -= 1
		else:
			self._citesteTextul((self._k - 1) % len(self._texte), ultima=True)
		self._arata()

	def _inainte(self):
		if not self._texte or not self._mai_multe():
			return
		if self._j + 1 < len(self._bucati):
			self._j += 1
		else:
			self._citesteTextul((self._k + 1) % len(self._texte))
		self._arata()
