# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsLocul.py (screen) - choosing antenna location on TV: location found via internet (first option, only when the receiver has
# an internet route; from ANT0712A and on motor without asking), country and city from the table, or manually entered coordinates. The location
# is held by Components/HdsLocul.py (unique USALS motor location); the screen only shows and changes it. The table is in the
# image (GeoNames, CC BY 4.0; cities in /usr/share/enigma2/hds-locuri.tsv.gz). The internet request is made by
# Components/HdsLoculInternet.py, to our server. From 0.8.0 (LOC2: default while internet is available) the internet-based
# location is the default: as long as the user hasn't manually chosen a city or coordinates, the screen finds it again at opening
# and writes it itself, with or without motor (ANT0712A, request: "Move whatever you want"; on motor, the top row says
# it is approximate). Without internet, the last known location remains.
#
# Opening it: "Antenna orientation and settings" menu > "Antenna location", Antenna rotation ("Go to satellite" with
# unset location and "Change antenna location" row), Tuner settings ("Antenna location" row), Angle calculator,
# and black screen message ("Antenna location not set", OK). Closes with True when location has changed.

from .Screen import Screen
from .MessageBox import MessageBox
from Components.ActionMap import ActionMap
from Components.ConfigList import ConfigListScreen
from Components.MenuList import MenuList
from Components.config import ConfigFloat, ConfigSelection, NoSave, getConfigListEntry
from Components.Sources.StaticText import StaticText
from Components import HdsLocul as L
from Components import HdsLoculInternet as I
from Tools.ScaledSkin import scaledSkin
from Tools.BoundFunction import boundFunction
from Tools.NumericalTextInput import NumericalTextInput
from enigma import eTimer

# releasing and holding the arrows also reaches the selection lists (keymap.xml); no effect, so the log does not
# write "unknown action" at every press (Screens/HdsDishMotor.py does the same)
TASTE_FARA_EFECT = ("leftUp", "rightUp", "upUp", "downUp", "leftRepeated", "rightRepeated", "upRepeated", "downRepeated")


def N_(text):
	return text


NOTA = N_("Motorul USALS calculează unghiul spre fiecare satelit din locul tău. Alege țara și orașul cel mai apropiat (o greșeală de câțiva kilometri nu contează) sau scrie coordonatele, dacă le știi exact.")
# how often the screen asks for the search status via internet (the request runs on its own thread)
PAS_MS = 250
# colored key labels: short, because the list above has the full texts. "Find location via internet" had 372 px
# at text size 115% (426 at 130%, 500-720 px in German, Hungarian, Portuguese) in a key of 352 px and went onto two
# cut lines; those here have at most 299 px at 130%, in all 13 languages (measured with the skin font)
TASTA_LISTA = N_("Țara și orașul")
TASTA_DE_MANA = N_("Coordonatele")
TASTA_INTERNET = N_("După internet")
NOTA_DE_MANA = N_("Sub 100 de grade, scrie 0 în față (016234 = 16,234) sau apasă DREAPTA după grade, apoi cele trei zecimale. Pentru 1,234: 001234. Alege Vest sau Sud unde este cazul.")


def _fara_efect():
	pass


# digits like on a phone, for searching in lists: 0 and 1 do not write anything in country and city names, so they write the digit
LITERE_SMS = ("0", "1", "abc2", "def3", "ghi4", "jkl5", "mno6", "pqrs7", "tuv8", "wxyz9")
MAX_CAUTARE = 30
INDICIU_CAUTARE = N_("Scrie primele litere ca să găsești mai repede: tastele 0-9 ca la SMS, Verde = tastatura.")
NIMIC_GASIT = N_("Nimic nu se potrivește. Galben șterge o literă.")


class HdsLoculAlegere(Screen):
	"""List of countries or cities, with letter search (LOC1, 26.11.2026: the table now has the whole world, ~245 countries
	and up to several hundred cities per country; lme, Canada, could not find its country). Keeps the calling method of the
	ChoiceBox used so far: title, list=[(displayed text, value)], selection; closes with the selected row (tuple from list) or
	with None. Letters: 0-9 keys like SMS, USB keyboard, Green (or TEXT) on-screen keyboard; Yellow deletes a letter,
	Red deletes everything. The list shows only the rows containing the written letters (without signs: "sao" finds "São
	Paulo", "montr" finds "Montréal")."""
	SKIN = """
	<screen name="HdsLoculAlegere" position="center,center" size="1000,640" title="Alege">
		<widget source="cautare" render="Label" position="30,15" size="940,44" font="Regular;28" backgroundColor="#2a3350" valign="center" noWrap="1" transparent="0" />
		<widget source="indiciu" render="Label" position="30,64" size="940,56" font="Regular;19" foregroundColor="#aeb9cc" />
		<widget name="lista" position="30,126" size="940,450" itemHeight="45" font="Regular;26" scrollbarMode="showOnDemand" />
		<widget source="key_red" render="Label" position="30,590" size="300,40" zPosition="1" font="Regular;20" halign="center" valign="center" noWrap="1" backgroundColor="#9f1313" transparent="0" />
		<widget source="key_green" render="Label" position="350,590" size="300,40" zPosition="1" font="Regular;20" halign="center" valign="center" noWrap="1" backgroundColor="#1f771f" transparent="0" />
		<widget source="key_yellow" render="Label" position="670,590" size="300,40" zPosition="1" font="Regular;20" halign="center" valign="center" noWrap="1" backgroundColor="#a08000" transparent="0" />
	</screen>
	"""

	def __init__(self, session, title="", list=None, selection=0, keys=None, cautaInValoare=False, **k):
		self.skin = scaledSkin(self.SKIN)
		Screen.__init__(self, session)
		self.titlu = title
		self.setTitle(title)
		# `list` is the parameter name from ChoiceBox (the caller remains the same), so this is not the list() function
		self.toate = [r for r in (list or [])]
		# cities are searched by name (row value), not by the coordinate text (otherwise "n" would find any "N")
		self.numeRand = (lambda r: r[1]) if cautaInValoare else (lambda r: r[0])
		self.text = ""
		self.inAsteptare = ""
		self.vazute = self.toate
		self.modTastatura = None
		self.sms = NumericalTextInput(nextFunc=self._literaConfirmata)
		self.sms.mapping = [x for x in LITERE_SMS]
		self["cautare"] = StaticText("")
		self["indiciu"] = StaticText(_(INDICIU_CAUTARE))
		self["lista"] = MenuList([r[0] for r in self.toate])
		self["key_red"] = StaticText(_("Șterge tot"))
		self["key_green"] = StaticText(_("Tastatură"))
		self["key_yellow"] = StaticText(_("Șterge litera"))
		self["actiuni"] = ActionMap(["OkCancelActions", "ColorActions", "DirectionActions"], {
			"ok": self.alege,
			"cancel": self.renunta,
			"red": self.stergeTot,
			"green": self.tastatura,
			"yellow": self.stergeLitera,
			"up": self._sus,
			"down": self._jos,
			"left": self._paginaSus,
			"right": self._paginaJos,
			"upRepeated": self._sus,
			"downRepeated": self._jos,
			"leftRepeated": self._paginaSus,
			"rightRepeated": self._paginaJos,
			"upUp": _fara_efect,
			"downUp": _fara_efect,
			"leftUp": _fara_efect,
			"rightUp": _fara_efect,
		}, -1)
		self["cifre"] = ActionMap(["NumberActions"], dict((str(i), boundFunction(self.cifra, i)) for i in range(10)), -1)
		self["ascii"] = ActionMap(["InputAsciiActions"], {"gotAsciiCode": self.ascii}, -1)
		self["text"] = ActionMap(["HdsCautareActions"], {"cautare": self.tastatura}, -1)
		self["sterge"] = ActionMap(["HdsTastaturaStergeActions"], {"deleteBackward": self.stergeLitera}, -1)
		self.selectieInitiala = selection if isinstance(selection, int) and 0 <= selection < len(self.toate) else 0
		self.onLayoutFinish.append(self._primaData)
		# at startup and upon returning from the on-screen keyboard (PC tests have a fake screen without onExecBegin)
		if hasattr(self, "onExecBegin"):
			self.onExecBegin.append(self._modAscii)
		self.onClose.append(self._laInchidere)
		self._arataText()

	# ---- list and search

	def _primaData(self):
		if self.toate:
			self["lista"].moveToIndex(self.selectieInitiala)

	def _textCautat(self):
		return self.text + self.inAsteptare

	def _filtreaza(self):
		"""rows containing the written letters; the cursor remains on the selected row, if still visible"""
		text = self._textCautat()
		ales = self._curent()
		self.vazute = L.filtreaza(self.toate, text, self.numeRand) if text else self.toate
		self["lista"].setList([r[0] for r in self.vazute])
		i = self.vazute.index(ales) if ales in self.vazute and not text else 0
		if self.vazute:
			self["lista"].moveToIndex(i)
		self._arataText()

	def _arataText(self):
		text = self._textCautat()
		if text and not self.vazute:
			self["indiciu"].setText(_(NIMIC_GASIT))
		else:
			self["indiciu"].setText(_(INDICIU_CAUTARE))
		self["cautare"].setText("  " + _("Caută: %s") % (text + "_"))

	def _curent(self):
		try:
			i = self["lista"].getSelectionIndex()
		except Exception:
			return None
		if 0 <= i < len(self.vazute):
			return self.vazute[i]
		return None

	def _sus(self):
		self["lista"].up()

	def _jos(self):
		self["lista"].down()

	def _paginaSus(self):
		self["lista"].pageUp()

	def _paginaJos(self):
		self["lista"].pageDown()

	def alege(self):
		self.sms.nextKey()
		ales = self._curent()
		if ales is None:
			return
		self.close(ales)

	def renunta(self):
		self.close(None)

	# ---- letters

	def cifra(self, n):
		if len(self.text) >= MAX_CAUTARE:
			return
		litera = self.sms.getKey(n)  # different key than before: old letter is confirmed (_letterConfirmed)
		if litera is None:
			return
		self.inAsteptare = litera
		if len(LITERE_SMS[n]) == 1:
			self.sms.nextChar()
		self._filtreaza()

	def _literaConfirmata(self):
		if self.inAsteptare:
			self.text = (self.text + self.inAsteptare)[:MAX_CAUTARE]
			self.inAsteptare = ""
			self._arataText()

	def ascii(self):
		"""a USB keyboard: letters enter the search; what is not a letter (Enter, Esc) proceeds (0)"""
		try:
			from enigma import getPrevAsciiCode
			cod = getPrevAsciiCode()
		except Exception:
			return 0
		if cod in (8, 127):
			self.stergeLitera()
			return 1
		ch = chr(cod)
		if not ch.isprintable():
			return 0
		self.sms.nextKey()
		self.text = (self.text + self.inAsteptare + ch)[:MAX_CAUTARE]
		self.inAsteptare = ""
		self._filtreaza()
		return 1

	def stergeLitera(self):
		if self.inAsteptare:
			self.sms.nextKey()
			self.inAsteptare = ""
		elif self.text:
			self.text = self.text[:-1]
		else:
			return 1
		self._filtreaza()
		return 1

	def stergeTot(self):
		self.sms.nextKey()
		self.text, self.inAsteptare = "", ""
		self._filtreaza()

	def tastatura(self):
		self.sms.nextKey()
		self.text += self.inAsteptare
		self.inAsteptare = ""
		from .VirtualKeyBoard import VirtualKeyBoard
		self.session.openWithCallback(self._dinTastatura, VirtualKeyBoard, title=self.titlu, text=self.text)

	def _dinTastatura(self, text=None):
		if text is None:
			return
		self.text = text.strip()[:MAX_CAUTARE]
		self.inAsteptare = ""
		self._filtreaza()

	def _modAscii(self):
		"""USB keyboard writes letters (not remote control keys) while the list is open; upon closing, the previous mode"""
		try:
			from enigma import eRCInput
			rc = eRCInput.getInstance()
			if self.modTastatura is None:
				self.modTastatura = rc.getKeyboardMode()
			rc.setKeyboardMode(rc.kmAscii)
		except Exception:
			pass

	def _laInchidere(self):
		self.sms.nextKey()
		try:
			if self.modTastatura is not None:
				from enigma import eRCInput
				eRCInput.getInstance().setKeyboardMode(self.modTastatura)
		except Exception:
			pass


class HdsLoculEcran(Screen):
	"""Current location and ways to change it, in a list: "Find location via internet" (first, only when the receiver has
	an internet route), "Choose country and city", "Enter coordinates". OK selects the row; colors are shortcuts (green
	list, yellow coordinates, blue internet). `mesaj` (e.g., refusal of a USALS move) is written above; `actualizeaza_sec`=False
	when the opener performs sec.update() itself (Tuner settings, at save). The blue key is a Label like the
	other three, without a converter: a Label under ConditionalShowHide is not created (Label requires source.text,
	and the converter does not have it); without internet its text is empty. Key labels are the short ones (KEY_*),
	on one row (noWrap); the source note has room for 3 lines (that many it has at text size 130%)."""
	SKIN = """
	<screen name="HdsLoculEcran" position="center,center" size="1000,600" title="Locul antenei">
		<widget source="mesaj" render="Label" position="30,15" size="940,60" font="Regular;22" foregroundColor="#ffc250" valign="center" />
		<widget source="loc" render="Label" position="30,80" size="940,70" font="Regular;30" halign="center" valign="center" noWrap="1" />
		<widget name="optiuni" position="30,160" size="940,150" itemHeight="50" font="Regular;26" scrollbarMode="showOnDemand" />
		<widget source="nota" render="Label" position="30,320" size="940,120" font="Regular;21" />
		<widget source="sursa" render="Label" position="30,445" size="940,92" font="Regular;17" foregroundColor="#8fa0b0" />
		<widget source="key_red" render="Label" position="30,540" size="220,40" zPosition="1" font="Regular;20" halign="center" valign="center" noWrap="1" backgroundColor="#9f1313" transparent="0" />
		<widget source="key_green" render="Label" position="265,540" size="220,40" zPosition="1" font="Regular;20" halign="center" valign="center" noWrap="1" backgroundColor="#1f771f" transparent="0" />
		<widget source="key_yellow" render="Label" position="500,540" size="220,40" zPosition="1" font="Regular;20" halign="center" valign="center" noWrap="1" backgroundColor="#a08000" transparent="0" />
		<widget source="key_blue" render="Label" position="735,540" size="235,40" zPosition="1" font="Regular;20" halign="center" valign="center" noWrap="1" backgroundColor="#18188b" transparent="0" />
	</screen>
	"""

	def __init__(self, session, mesaj=None, actualizeaza_sec=True):
		self.skin = scaledSkin(self.SKIN)
		Screen.__init__(self, session)
		self.setTitle(_("Locul antenei"))
		self.schimbat = False
		self.actualizeaza_sec = actualizeaza_sec
		self.mesajInitial = mesaj or ""
		self.cautand = False
		self._inchis = False
		# True while the search is the one started automatically at startup (no windows: only the top row)
		self.singur = False
		self._orasDorit = None
		# internet route, read locally at startup: without it the option does not appear and no request is sent
		self.cuInternet = I.retea()
		self["mesaj"] = StaticText(self._mesajRepaus())
		self["loc"] = StaticText("")
		self["optiuni"] = MenuList(self._optiuni())
		self["nota"] = StaticText(_(NOTA))
		self["sursa"] = StaticText(_(I.NOTA_SURSA) % L.ATRIBUIRE)
		self["key_red"] = StaticText(_("Închide"))
		self["key_green"] = StaticText(_(TASTA_LISTA))
		self["key_yellow"] = StaticText(_(TASTA_DE_MANA))
		self["key_blue"] = StaticText(_(TASTA_INTERNET) if self.cuInternet else "")
		self["actiuni"] = ActionMap(["OkCancelActions", "ColorActions"], {
			"ok": self.alege,
			"green": self.lista,
			"yellow": self.deMana,
			"blue": self.internet,
			"red": self.inchide,
			"cancel": self.inchide,
		}, -1)
		self.ceas = eTimer()
		self.ceas.callback.append(self._urmareste)
		self.onClose.append(self.ceas.stop)
		self.onClose.append(self._laInchidereLoc)
		# location written from elsewhere (web page) is seen here without closing the screen
		L.laSchimbare(self._locSchimbat)
		self.onClose.append(lambda: L.nuMaiAscultaLaSchimbare(self._locSchimbat))
		self._arata()
		# At startup it is found again (only while the location is the internet-based one) and written, with or without motor.
		self.onLayoutFinish.append(self._cautaSingur)

	def _mesajRepaus(self):
		"""top row when not searching: why the screen was opened, otherwise the type of location (internet-based or chosen)"""
		return self.mesajInitial or I.textFel()

	def _cautaSingur(self):
		if not self.cuInternet or self.cautand or not L.automat():
			return
		if not I.CAUTARE.porneste(scrie=True, actualizeaza_sec=self.actualizeaza_sec):
			return
		self.cautand = True
		self.singur = True
		self["mesaj"].setText(_(I.CAUT))
		self.ceas.start(PAS_MS, True)

	def _optiuni(self):
		"""list rows, in order: internet-based location (only with internet route), list, coordinates"""
		rez = []
		if self.cuInternet:
			rez.append((_(I.OPTIUNE), "internet"))
		rez.append((_("Alege țara și orașul"), "lista"))
		rez.append((_("Scrie coordonatele"), "mana"))
		return rez

	def _arata(self):
		self["loc"].setText(_("Locul antenei: %s") % L.textLoc())

	def _locSchimbat(self):
		"""location was written (HdsLocul.set) while the screen is open, e.g., from the web page: the new location is shown, and
		the opener finds out upon closing that the location has changed. The message above (why the screen was opened)
		is no longer relevant; while searching, it remains 'Finding location...'."""
		self.schimbat = True
		self.mesajInitial = ""
		if not self.cautand:
			self["mesaj"].setText(self._mesajRepaus())
		self._arata()

	def inchide(self):
		self._laInchidereLoc()
		self.close(self.schimbat)

	def _laInchidereLoc(self):
		self._inchis = True
		self.ceas.stop()

	def alege(self):
		ales = self["optiuni"].getCurrent()
		fel = ales[1] if ales else "lista"
		if fel == "internet":
			self.internet()
		elif fel == "mana":
			self.deMana()
		else:
			self.lista()

	# ---- internet-based location (Components/HdsLoculInternet.py)

	def internet(self):
		"""Explicit request: the location becomes the internet-based one again and is written, with or without motor (ANT0712A)."""
		if not self.cuInternet:
			return
		L.alegeInternet()
		if self.cautand:
			# search started automatically at startup continues; the result is now shown as for a user choice
			self.singur = False
			I.CAUTARE.porneste(scrie=True, actualizeaza_sec=self.actualizeaza_sec, la_cerere=True)
			return
		self.singur = False
		if not I.CAUTARE.porneste(scrie=True, actualizeaza_sec=self.actualizeaza_sec, la_cerere=True):
			# route disappeared in the meantime: no request; the user finds out why and receives the list
			self.cuInternet = False
			self["optiuni"].setList(self._optiuni())
			self["key_blue"].setText("")
			self._rezultat(I.CAUTARE.stare())
			return
		self.cautand = True
		self["mesaj"].setText(_(I.CAUT))
		self.ceas.start(PAS_MS, True)

	def _urmareste(self):
		if self._inchis:
			return
		st = I.CAUTARE.stare()
		if st["stare"] == I.LUCREAZA:
			self.ceas.start(PAS_MS, True)
			return
		self.cautand = False
		self["mesaj"].setText(self._mesajRepaus())
		self._rezultat(st)

	def _rezultat(self, st):
		"""Found location is already written (also on motor, ANT0712A). A refusal (antenna rotates, a recording) or an error (no
		internet, server does not respond): for the search started automatically only in the top row, for the one requested by the
		user a window, then the list, as before"""
		if self._inchis:
			return
		singur, self.singur = self.singur, False
		if st["stare"] == I.GASIT and st.get("scris") is None:
			# the user has chosen the location manually in the meantime: it remains theirs, without any window
			self._arata()
			return
		if st["stare"] == I.GASIT and st["gasit"] and st.get("scris"):
			self._arata()
			if not singur:
				self._dupa(True, "")
			return
		text = st.get("mesaj_scris") if st["stare"] == I.GASIT else st["mesaj"]
		if singur:
			self["mesaj"].setText(text or self._mesajRepaus())
			return
		if st["stare"] == I.GASIT:
			self.session.open(MessageBox, text, MessageBox.TYPE_ERROR)
			return
		self.session.openWithCallback(lambda *a: self.lista(), MessageBox, st["mesaj"], MessageBox.TYPE_INFO)

	# ---- country and city

	def lista(self, tara=None, oras=None):
		"""list of countries; `tara` and `oras` (location found via internet, refused) are pre-selected"""
		# whole world, with names in the menu language and in its order (LOC1); pre-selected: country from last time, otherwise country
		# of the menu language (it is no longer Romania for everyone)
		tari = L.tariAfisate()
		curenta = tara or L.taraImplicita()
		ales = 0
		for i, (cod, _nume) in enumerate(tari):
			if cod == curenta:
				ales = i
		self._orasDorit = (tara, oras) if tara and oras else None
		self.session.openWithCallback(self._taraAleasa, HdsLoculAlegere, title=_("Alege țara"),
			list=[(nume, cod) for cod, nume in tari], keys=[], selection=ales)

	def _taraAleasa(self, rezultat):
		if not rezultat:
			return
		cod = rezultat[1]
		orase = L.orase(cod)
		if not orase:
			return
		st = L.stare()
		dorit = st.get("oras") if st.get("tara") == cod else {"RO": u"București", "MD": u"Chișinău"}.get(cod)
		if self._orasDorit is not None and self._orasDorit[0] == cod:
			dorit = self._orasDorit[1]
		ales = 0
		for i, (nume, _lat, _lon) in enumerate(orase):
			if nume == dorit:
				ales = i
		lista = L.textOrase(orase)
		self.session.openWithCallback(lambda r: self._orasAles(cod, r), HdsLoculAlegere,
			title=_("Alege orașul (%s)") % L.numeTaraAfisat(cod), list=lista, keys=[], selection=ales, cautaInValoare=True)

	def _orasAles(self, cod, rezultat):
		if not rezultat:
			return
		loc = L.gasesteOras(cod, rezultat[1])
		if loc is None:
			self._dupa(False, _(L.MESAJ_ORAS))
			return
		self._dupa(*L.seteaza(loc[0], loc[1], cod, rezultat[1], L.SURSA_TABEL, actualizeaza_sec=self.actualizeaza_sec))

	# ---- manually written coordinates

	def deMana(self):
		self.session.openWithCallback(self._dinMana, HdsLoculDeMana, actualizeaza_sec=self.actualizeaza_sec)

	def _dinMana(self, schimbat=False, info=""):
		if schimbat:
			self._dupa(True, "", info)

	def _dupa(self, ok, text, info=""):
		if not ok:
			self.session.open(MessageBox, text, MessageBox.TYPE_ERROR)
			return
		self.schimbat = True
		self.mesajInitial = ""
		self["mesaj"].setText(self._mesajRepaus())
		self._arata()
		text = _("Locul antenei este acum: %s") % L.textLoc()
		# manually written location row (ANT0712A: automatically saved variant or possible variant), with reading time
		self.session.open(MessageBox, "%s\n%s" % (text, info) if info else text, MessageBox.TYPE_INFO, timeout=12 if info else 5)


class HdsLoculDeMana(Screen, ConfigListScreen):
	"""longitude and latitude in degrees with three decimals (remote control digits), side relative to Greenwich and relative to
	the equator. The order of rows is that of the OE-Alliance Tuner Settings (Longitude, East/West, Latitude, North/South): whoever
	comes from another image writes the numbers in the order they are used to (681415 assistance: 30 and 41 written in reverse).
	Below the rows, the location written in words ("41,000 N, 30,000 E"), updated at every change."""
	SKIN = """
	<screen name="HdsLoculDeMana" position="center,center" size="900,440" title="Coordonatele antenei">
		<widget name="config" position="30,30" size="840,200" font="Regular;24" secondfont="Regular;16" itemHeight="48" scrollbarMode="showOnDemand" />
		<widget source="scris" render="Label" position="30,236" size="840,34" font="Regular;22" foregroundColor="#ffc250" />
		<widget source="nota" render="Label" position="30,274" size="840,96" font="Regular;20" />
		<widget source="key_red" render="Label" position="30,380" size="290,40" zPosition="1" font="Regular;21" halign="center" valign="center" backgroundColor="#9f1313" transparent="0" />
		<widget source="key_green" render="Label" position="580,380" size="290,40" zPosition="1" font="Regular;21" halign="center" valign="center" backgroundColor="#1f771f" transparent="0" />
	</screen>
	"""

	def __init__(self, session, actualizeaza_sec=True):
		self.skin = scaledSkin(self.SKIN)
		Screen.__init__(self, session)
		self.setTitle(_("Coordonatele antenei"))
		self.actualizeaza_sec = actualizeaza_sec
		lat, lon = L.locul() or (0, 0)
		# degrees typed like on a calculator: "30" and "030" give 30 (Components/HdsLocul.py, campGrade; orion_bilo)
		self.lat = NoSave(L.campGrade(L.LAT_MAX // 1000, lat))
		self.nord = NoSave(ConfigSelection([("north", _("Nord")), ("south", _("Sud"))], "north" if lat >= 0 else "south"))
		self.lon = NoSave(L.campGrade(L.LON_MAX // 1000, lon))
		self.est = NoSave(ConfigSelection([("east", _("Est")), ("west", _("Vest"))], "east" if lon >= 0 else "west"))
		lista = [
			getConfigListEntry(_("Longitudinea (grade)"), self.lon),
			getConfigListEntry(_("Față de Greenwich"), self.est),
			getConfigListEntry(_("Latitudinea (grade)"), self.lat),
			getConfigListEntry(_("Față de ecuator"), self.nord),
		]
		ConfigListScreen.__init__(self, lista, session=session)
		self["scris"] = StaticText("")
		for element in (self.lon, self.est, self.lat, self.nord):
			element.addNotifier(self._arataScris, initial_call=False)
		self._arataScris()
		# note without Romania (LOC1): the image is for everyone; America is to the west, southern hemisphere to the south
		self["nota"] = StaticText(_(NOTA_DE_MANA))
		self["key_red"] = StaticText(_("Renunță"))
		self["key_green"] = StaticText(_("Salvează"))
		self["actiuni"] = ActionMap(["OkCancelActions", "ColorActions"], {
			"ok": self.salveaza,
			"green": self.salveaza,
			"red": self.renunta,
			"cancel": self.renunta,
		}, -2)

	def _valori(self):
		"""(lat_mii, lon_mii) with sign, from rows (north and east positive)"""
		lat = int(self.lat.value[0]) * 1000 + int(self.lat.value[1])
		lon = int(self.lon.value[0]) * 1000 + int(self.lon.value[1])
		return (-lat if self.nord.value == "south" else lat), (-lon if self.est.value == "west" else lon)

	def _arataScris(self, *_a):
		lat, lon = self._valori()
		self["scris"].setText(_("Locul scris: %s") % L.textCoordonate(lat, lon, 3))

	def renunta(self):
		self.close(False)

	def salveaza(self):
		lat = int(self.lat.value[0]) * 1000 + int(self.lat.value[1])
		lon = int(self.lon.value[0]) * 1000 + int(self.lon.value[1])
		if lat > L.LAT_MAX or lon > L.LON_MAX:
			self.session.open(MessageBox, _(L.MESAJ_LIMITE), MessageBox.TYPE_ERROR)
			return
		if self.nord.value == "south":
			lat = -lat
		if self.est.value == "west":
			lon = -lon
		# far from the receiver's country, but with hemispheres swapped (or latitude with longitude) almost: without
		# prompt (ANT0712A, request); the variant is saved automatically only when proven, otherwise what was written,
		# and the information row appears next to "Antenna location is now" (Components/HdsLocul.py, locScris; same in web)
		lat, lon, info = L.locScris(lat, lon)
		self._scrie(lat, lon, info)

	def _scrie(self, lat, lon, info=""):
		ok, text = L.seteaza(lat, lon, "", "", L.SURSA_MANA, actualizeaza_sec=self.actualizeaza_sec)
		if not ok:
			self.session.open(MessageBox, text, MessageBox.TYPE_ERROR)
			return
		self.close(True, info)


def deschide(session, apoi=None, mesaj=None, actualizeaza_sec=True):
	"""location selection; `apoi(schimbat)` after closing"""
	def gata(schimbat=False):
		if apoi is not None:
			apoi(bool(schimbat))
	session.openWithCallback(gata, HdsLoculEcran, mesaj=mesaj, actualizeaza_sec=actualizeaza_sec)
