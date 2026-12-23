# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsModSigur.py (screens): safe mode message and "What happened" screen. Logic, status, and texts are in
# Components/HdsModSigur.py (same in mod_sigur_web.py web page).
#
# HdsModSigur: first screen when the interface started in safe mode (mytest.py puts it before wizards and InfoBar),
# and from Menu > System Information > Safe mode (visible only in safe mode). From top to bottom: title, message ("The
# receiver crashed multiple times at boot. Started in safe mode."), phrase with number of crashes and disabled
# extensions (first names, then "and N more"), list with the three choices, description of the choice under the cursor,
# and note with keys and web page address. Arrows select, OK makes the choice; EXIT closes the screen and the interface
# remains in safe mode. "Start normally" and "Restore previous settings" only write the request (Components/HdsModSigur)
# and, after 1,5 s during which the choice text is visible, request an interface restart as from the menu
# (TryQuitMainloop 3). If restart is refused (a recording in progress), the request is deleted and the screen says so.
# A row that cannot be chosen (no settings copy) is grayed out on the cursor band; OK on it explains why.
#
# HdsModSigurDetalii: rows by groups (crashes, last error, safe mode with one row per disabled extension),
# with label on the left and value colored by status, on the same baseline (top-aligned, same offset);
# technical clarifications on smaller rows. Raw text (crash log, error reports, counter) on BLUE key or
# OK, read on a thread; Left/Right between files, Up/Down scroll; EXIT back. Title has short filename
# and "(n/m)", path is the first line of text. From a report, only the last lines of the log are shown
# (Components/HdsModSigur.MAX_BRUT_RAPORT); the full file remains on disk.
#
# Skins: created at opening based on screen size (layout designed on 1920x1080), only with "Regular" font and
# hardcoded colors, to look the same in any skin; status colors are taken from HDSatelit skin when available.

from enigma import eListboxPythonMultiContent, getDesktop, RT_HALIGN_LEFT, RT_VALIGN_CENTER

from .Screen import Screen
from Components.ActionMap import ActionMap
from Components.MenuList import MenuList
from Components.MultiContent import MultiContentEntryText
from Components.ScrollLabel import ScrollLabel
from Components.Sources.StaticText import StaticText
from Components import HdsModSigur as M
from Components import HdsMarireText as MT

# lib/gdi/grc.h: default vertical alignment (top); with it, texts of the same size stay on the same baseline
RT_VALIGN_TOP = 0

PAGINA_WEB = "/safe-mode"
# how many letters fit in the values column (Regular font, 28 px at 1920)
MAX_VALOARE = 78
# how long the choice text is visible before restart
PAUZA_REPORNIRE_MS = 1500

# colors from the HDSatelit skin and reserve for another skin (0xRRGGBB)
CULORI = {
	"titlu": ("hdsBrandLight", 0x9FB4FF),
	"eticheta": ("hdsLabel", 0xAEB9CC),
	"cartela": ("hdsCell", 0x282D3F),
	M.NORMAL: ("hdsText", 0xF2F4F8),
	M.BUN: ("hdsGood", 0x4FD18B),
	M.ATENTIE: ("hdsAmber", 0xF5B83D),
	M.RAU: ("hdsBad", 0xFF6B5E),
	M.STINS: ("hdsDisabled", 0x8A94A6),
}
# choice rows: text on the list background and on the selected band (theme blue); the non-selectable row has its own gray
# band and light text, so it doesn't look like a valid choice when the cursor is on it
CULOARE_ALEGERE = 0xF2F4F8
CULOARE_ALEGERE_ALEASA = 0xFFFFFF
BANDA_STINSA = 0x3A4458
CULOARE_STINSA_ALEASA = 0xC9D2E3


def _culoare(cheie):
	nume, implicit = CULORI[cheie]
	try:
		import skin
		c = skin.colorNames.get(nume)
		if c is not None:
			v = c.argb()
			return v & 0xFFFFFF if (v >> 24) == 0xFF else v
	except Exception:
		pass
	return implicit


def _scara(latime, inaltime):
	def x(v):
		return int(round(v * latime / 1920.0))

	def y(v):
		return int(round(v * inaltime / 1080.0))
	return x, y


def _scurt(text, maxim):
	text = text or ""
	return text if len(text) <= maxim else text[:maxim - 1].rstrip() + u"…"


def _sus(h, px):
	"""Top offset of a text of `px` in a row of `h`, so the text stays in the middle with top alignment."""
	return max(0, (h - int(round(px * 1.2))) // 2)


def adresaWeb():
	"""http://<ip>[:port]/safe-mode, or "" while the receiver has no network address"""
	try:
		from Screens.HdsPazaModel import adresaIp, portWeb
		ip = adresaIp()
		port = portWeb()
	except Exception:
		return ""
	if not ip:
		return ""
	return "http://%s%s%s" % (ip, "" if port == 80 else ":%d" % port, PAGINA_WEB)


def textNota(adresa):
	taste = _("Săgețile aleg, OK confirmă. EXIT: rămâi în modul sigur; ecranul se deschide din nou din Meniu > "
		"Informații despre sistem > Mod sigur.")
	if adresa:
		return taste + "\n" + _("Aceleași alegeri sunt și în interfața web: %s") % adresa
	return taste + "\n" + _("Aceleași alegeri sunt și în interfața web, la pagina /safe-mode.")


def skinEcran(latime, inaltime):
	"""Full-screen message, calculated for `latime` x `inaltime` (layout on 1920x1080). The phrase below the message has
	4 rows (number of crashes, settings restored automatically, first stopped extensions)."""
	x, y = _scara(latime, inaltime)
	return """
	<screen name="HdsModSigur" position="0,0" size="%(l)d,%(h)d" flags="wfNoBorder" backgroundColor="#00101828" title="Mod sigur">
		<widget source="titlu" render="Label" position="%(mx)d,%(ty)d" size="%(cl)d,%(th)d" font="Regular;%(tf)d" halign="left" valign="center" foregroundColor="#00ffffff" backgroundColor="#00101828" transparent="1" zPosition="1" />
		<eLabel position="%(mx)d,%(ly)d" size="%(cl)d,%(linie)d" backgroundColor="#00f5b83d" zPosition="1" />
		<widget source="mesaj" render="Label" position="%(mx)d,%(my)d" size="%(cl)d,%(mh)d" font="Regular;%(mf)d" halign="left" valign="top" foregroundColor="#00ffffff" backgroundColor="#00101828" transparent="1" zPosition="1" />
		<widget source="explicatie" render="Label" position="%(mx)d,%(ey)d" size="%(cl)d,%(eh)d" font="Regular;%(ef)d" halign="left" valign="top" foregroundColor="#00d4dae4" backgroundColor="#00101828" transparent="1" zPosition="1" />
		<widget name="alegeri" position="%(mx)d,%(ay)d" size="%(al)d,%(ah)d" itemHeight="%(ai)d" backgroundColor="#00182236" backgroundColorSelected="#00374ea1" scrollbarMode="showNever" transparent="0" zPosition="1" />
		<widget source="descriere" render="Label" position="%(mx)d,%(dy)d" size="%(cl)d,%(dh)d" font="Regular;%(ef)d" halign="left" valign="top" foregroundColor="#00f2f4f8" backgroundColor="#00101828" transparent="1" zPosition="1" />
		<widget source="nota" render="Label" position="%(mx)d,%(ny)d" size="%(cl)d,%(nh)d" font="Regular;%(nf)d" halign="left" valign="top" foregroundColor="#00aab4c4" backgroundColor="#00101828" transparent="1" zPosition="1" />
	</screen>""" % {
		"l": latime, "h": inaltime, "mx": x(160), "cl": latime - 2 * x(160), "linie": max(2, y(4)),
		"ty": y(50), "th": y(80), "tf": y(56), "ly": y(140),
		"my": y(170), "mh": y(120), "mf": y(42),
		"ey": y(300), "eh": y(170), "ef": y(30),
		"ay": y(490), "ah": y(4 * 72), "al": x(980), "ai": y(72),
		"dy": y(790), "dh": y(130),
		"ny": y(930), "nh": y(110), "nf": y(26),
	}


def skinDetalii(latime, inaltime):
	""""What happened" full-screen (layout on 1920x1080): list by groups and, in the same place, raw text."""
	x, y = _scara(latime, inaltime)
	return """
	<screen name="HdsModSigurDetalii" position="0,0" size="%(l)d,%(h)d" flags="wfNoBorder" backgroundColor="#00101828" title="Ce s-a întâmplat">
		<widget source="titlu" render="Label" position="%(mx)d,%(ty)d" size="%(cl)d,%(th)d" font="Regular;%(tf)d" halign="left" valign="center" foregroundColor="#00ffffff" backgroundColor="#00101828" transparent="1" zPosition="1" noWrap="1" />
		<eLabel position="%(mx)d,%(ly)d" size="%(cl)d,%(linie)d" backgroundColor="#00f5b83d" zPosition="1" />
		<widget name="lista" position="%(mx)d,%(ey)d" size="%(cl)d,%(eh)d" itemHeight="%(ih)d" scrollbarMode="showOnDemand" backgroundColor="#00101828" backgroundColorSelected="#00101828" transparent="1" zPosition="2" />
		<widget name="brut" position="%(mx)d,%(ey)d" size="%(cl)d,%(eh)d" font="Regular;%(bf)d" foregroundColor="#00f2f4f8" backgroundColor="#00101828" transparent="1" zPosition="3" />
		<widget source="nota" render="Label" position="%(mx)d,%(ny)d" size="%(nl)d,%(nh)d" font="Regular;%(nf)d" halign="left" valign="center" foregroundColor="#00aab4c4" backgroundColor="#00101828" transparent="1" zPosition="1" />
		<widget source="key_blue" render="Label" position="%(bx)d,%(ny)d" size="%(bl)d,%(nh)d" font="Regular;%(nf)d" halign="center" valign="center" foregroundColor="#00ffffff" backgroundColor="#003d7be0" zPosition="1" />
	</screen>""" % {
		"l": latime, "h": inaltime, "mx": x(120), "cl": latime - 2 * x(120), "linie": max(2, y(4)),
		"ty": y(30), "th": y(70), "tf": y(46), "ly": y(108),
		"ey": y(130), "eh": y(820), "ih": MT.inaltimeCod(y(41)), "bf": y(27),
		"ny": y(985), "nh": y(56), "nf": y(26), "nl": latime - 2 * x(120) - x(320),
		"bx": latime - x(120) - x(290), "bl": x(290),
	}


class HdsModSigur(Screen):
	# standby stops the channel; mytest.py PowerKey requests the attribute for standby and shutdown
	ALLOW_SUSPEND = Screen.SUSPEND_STOPS

	def __init__(self, session):
		marime = getDesktop(0).size()
		self.skin = skinEcran(marime.width(), marime.height())
		Screen.__init__(self, session)
		self.setTitle(M.titlu())
		self.stare = M.stare()
		self.optiuni = M.alegeri(self.stare)
		self["titlu"] = StaticText(M.titlu())
		self["mesaj"] = StaticText(M.textMesaj())
		self["explicatie"] = StaticText(M.textExplicatie(self.stare))
		self["alegeri"] = MenuList([], content=eListboxPythonMultiContent)
		self["descriere"] = StaticText(self.optiuni[0][2])
		self["nota"] = StaticText(textNota(adresaWeb()))
		self["actiuni"] = ActionMap(["OkCancelActions", "DirectionActions"], {
			"ok": self.keyOk,
			"cancel": self.close,
			"up": self.keySus,
			"down": self.keyJos,
			"left": self.keySus,
			"right": self.keyJos,
			"upRepeated": self.keySus,
			"downRepeated": self.keyJos,
			# key release: nothing to do, but bound so the log doesn't write "unknown action"
			"upUp": self._nimic,
			"downUp": self._nimic,
			"leftUp": self._nimic,
			"rightUp": self._nimic,
			"leftRepeated": self._nimic,
			"rightRepeated": self._nimic,
		}, -1)
		# choice made, how long it waits for restart (keys no longer change anything); None after a refusal
		self.aleasa = None
		self.inchis = False
		self.onLayoutFinish.append(self._pregateste)
		self.onClose.append(self._laInchidere)
		print("[HdsModSigur] ecranul modului sigur; oprite: %s" % (", ".join(self.stare.get("oprite") or []) or "niciuna"))

	def _laInchidere(self):
		self.inchis = True

	def _pregateste(self):
		x, y = _scara(getDesktop(0).size().width(), getDesktop(0).size().height())
		lista = self["alegeri"]
		# font set from code follows Text size (Components/HdsMarireText); the 72 row also has room for the letter from 130
		# % (46 px), and the screen is laid out on the whole TV (_textEnlarged), so the row remains
		lista.l.setFont(0, MT.fontCod("Regular", y(36)))
		lista.l.setItemHeight(y(72))
		try:
			w = lista.instance.size().width()
		except Exception:
			w = x(980)
		stins = _culoare(M.STINS)
		randuri = []
		for cheie, titlu, _desc, se_poate in self.optiuni:
			rand = [cheie]
			if not se_poate:
				# gray band on the whole row, over the selected list band, only when the cursor is on it
				rand.append(MultiContentEntryText(pos=(0, 0), size=(w, y(72)), font=0, text="", backcolor_sel=BANDA_STINSA))
			rand.append(MultiContentEntryText(pos=(x(28), 0), size=(w - x(56), y(72)), font=0,
				flags=RT_HALIGN_LEFT | RT_VALIGN_CENTER, text=titlu, color=CULOARE_ALEGERE if se_poate else stins,
				color_sel=CULOARE_ALEGERE_ALEASA if se_poate else CULOARE_STINSA_ALEASA))
			randuri.append(rand)
		lista.setList(randuri)
		self._textMarit()

	def _eticheta(self, nume):
		sursa = self.get(nume)
		for r in getattr(self, "renderer", ()):
			if getattr(r, "source", None) is sursa and getattr(r, "instance", None) is not None:
				return r.instance
		return None

	def _textMarit(self):
		"""Enlarged text (Text size over 100 %, Components/HdsMarireText): the screen is laid out on the whole TV, without free
		space, and at 115 % the row with the web address in the note was cut, at 130 % the second row of the message too. Title,
		message, explanation, choices, description (the longest among the choices), and note are placed one below the other, each
		as much as the text requires, with distances between them; when they don't fit on the screen, the text font decreases by
		one pixel (not below the size of 100 %) until they fit, so no row is lost. At 100 % nothing changes."""
		try:
			from Components import HdsMarireText as MT
			if not MT.marit():
				return
			a = MT.Asezare(self)
			titlu, mesaj, expl = self._eticheta("titlu"), self._eticheta("mesaj"), self._eticheta("explicatie")
			desc, nota = self._eticheta("descriere"), self._eticheta("nota")
			if None in (titlu, mesaj, expl, desc, nota):
				return
			# line below the title (label without name in skin): descends with the title
			linie = None
			for e in a.elemente:
				if e[4] <= 6 and e[3] > 100:
					linie = e[0]
			texteDesc = [o[2] for o in self.optiuni] + [M.textNuSePoate(self.stare)]

			def nevoieDesc():
				n = 0
				for text in texteDesc:
					desc.setText(text)
					n = max(n, MT.inaltimeText(desc))
				desc.setText(self["descriere"].getText())
				return n
			blocuri = [(titlu, lambda: MT.marimeFont(titlu) * 125 // 100), (linie, None),
				(mesaj, lambda: MT.inaltimeText(mesaj)), (expl, lambda: MT.inaltimeText(expl)),
				(self["alegeri"].instance, None), (desc, nevoieDesc), (nota, lambda: MT.inaltimeText(nota))]
			MT.potrivesteStiva(a, [b for b in blocuri if b[0] is not None], getDesktop(0).size().height() - 16,
				(mesaj, expl, desc, nota))
		except Exception as e:
			print("[HdsModSigur] textul marit: %s" % e)

	def _nimic(self):
		pass

	def _descriere(self):
		i = self["alegeri"].getSelectionIndex() or 0
		self["descriere"].setText(self.optiuni[i][2])

	def keySus(self):
		if self.aleasa is not None:
			return
		self["alegeri"].up()
		self._descriere()

	def keyJos(self):
		if self.aleasa is not None:
			return
		self["alegeri"].down()
		self._descriere()

	def keyOk(self):
		if self.aleasa is not None:
			return
		i = self["alegeri"].getSelectionIndex() or 0
		cheie, _titlu, _desc, se_poate = self.optiuni[i]
		if cheie == "detalii":
			self.session.open(HdsModSigurDetalii)
			return
		if cheie == "asistenta":
			# HBC1112A: remote assistance screen (same conditions and same startup as from Menu > Settings)
			try:
				from Screens.HdsAsistenta import HdsAsistenta
				self.session.open(HdsAsistenta)
			except Exception as e:
				print("[HdsModSigur] asistenta: %s" % e)
				self["descriere"].setText(_("Asistența de la distanță nu se poate deschide acum. Folosește adresa de la capătul "
					"ecranului, în rețeaua de acasă."))
			return
		if not se_poate:
			# text other than the description under the cursor: the press is visible
			self["descriere"].setText(M.textNuSePoate(self.stare))
			return
		if cheie == "normal":
			ok, text = M.pornesteNormal()
		else:
			ok, text = M.punInapoiSetarile()
		if not ok:
			self["descriere"].setText(text)
			return
		self.aleasa = cheie
		self["descriere"].setText(text + " " + _("Interfața se repornește."))
		M.reporneste(self.session, dupa_ms=PAUZA_REPORNIRE_MS, la_refuz=self._refuzata)

	def _refuzata(self):
		self.aleasa = None
		if not self.inchis:
			self["descriere"].setText(M.textRepornireRefuzata())


class HdsModSigurDetalii(Screen):
	ALLOW_SUSPEND = Screen.SUSPEND_STOPS

	def __init__(self, session):
		marime = getDesktop(0).size()
		self.skin = skinDetalii(marime.width(), marime.height())
		self.x, self.y = _scara(marime.width(), marime.height())
		Screen.__init__(self, session)
		self.titluEcran = _("Ce s-a întâmplat")
		self.setTitle(self.titluEcran)
		self["titlu"] = StaticText(self.titluEcran)
		self["lista"] = MenuList([], content=eListboxPythonMultiContent)
		self["brut"] = ScrollLabel("")
		self["nota"] = StaticText("")
		self["key_blue"] = StaticText(_("Text brut"))
		self.brutVizibil = False
		self.citeste = False
		self.inchis = False
		self.pagina = 0
		self.pagini = []
		self["actiuni"] = ActionMap(["OkCancelActions", "DirectionActions", "ColorActions"], {
			"ok": self.keyAlbastru,
			"blue": self.keyAlbastru,
			"cancel": self.close,
			"red": self.close,
			"up": self.keySus,
			"down": self.keyJos,
			"left": self.keyStanga,
			"right": self.keyDreapta,
			"upRepeated": self.keySus,
			"downRepeated": self.keyJos,
			# held down, Left/Right do not skip files; key release is bound without effect
			"leftRepeated": self._nimic,
			"rightRepeated": self._nimic,
			"upUp": self._nimic,
			"downUp": self._nimic,
			"leftUp": self._nimic,
			"rightUp": self._nimic,
		}, -1)
		self.onLayoutFinish.append(self._pregateste)
		self.onClose.append(self._laInchidere)

	def _laInchidere(self):
		self.inchis = True

	def _pregateste(self):
		y = self.y
		lista = self["lista"]
		# fonts set from code follow Text size (Components/HdsMarireText); with enlarged text the row grows with
		# them (at 100 % the same numbers). self.fonts holds the drawn sizes, for the baseline (_top)
		baza = {0: y(30), 1: y(28), 2: y(26)}
		self.fonturi = dict((n, MT.marimeCod(px)) for n, px in baza.items())
		for n, px in baza.items():
			lista.l.setFont(n, MT.fontCod("Regular", px))
		self.rand = MT.inaltimeCod(y(41))
		lista.l.setItemHeight(self.rand)
		MT.randuriCod(lista, self.rand)
		try:
			self.latime = lista.instance.size().width()
		except Exception:
			self.latime = self.x(1680)
		self.c = dict((k, _culoare(k)) for k in CULORI)
		lista.setList(self._randuri(M.randuri(M.stare())))
		self["brut"].hide()
		self._nota()

	def _text(self, x, w, font, text, culoare):
		"""A row text, top-aligned with its font offset: texts of the same size have the same baseline
		(RT_VALIGN_CENTER centers the letter outline, so "Î" or "p" moved the text up or down)."""
		h = self.rand
		d = _sus(h, self.fonturi[font])
		return MultiContentEntryText(pos=(x, d), size=(w, h - d), font=font, flags=RT_HALIGN_LEFT | RT_VALIGN_TOP,
			text=text, color=culoare, color_sel=culoare)

	def _randuri(self, randuri):
		"""List rows: each group, from its title, stays in a card; between cards, an empty row."""
		rez = []
		for r in randuri:
			if r[0] == "titlu" and rez:
				# and the empty row can be selected: the list scrolls with Up and Down only over rows with a key
				rez.append(["spatiu"])
			rez.append(self._intrare(r))
		return rez

	def _intrare(self, r):
		c, w = self.c, self.latime
		le = int(w * 0.30)
		fond = MultiContentEntryText(pos=(0, 0), size=(w, self.rand), font=0, text="", backcolor=c["cartela"], backcolor_sel=c["cartela"])
		# first element is the row key: a row with None cannot be selected, and the list without selectable rows does not
		# scroll with pageUp/pageDown (the selected band has the background color, so it is not visible)
		if r[0] == "titlu":
			return [r[0], fond, self._text(self.x(20), w - self.x(40), 0, r[1], c["titlu"])]
		# values remain intact: a row that does not fit scrolls (lib/gui/elabel.h).
		if r[0] == "linie":
			# a list element above (a stopped extension), in the values column
			return [r[0], fond, self._text(le, w - le, 1, r[1] or "", c[M.NORMAL])]
		if r[0] == "nota":
			return [r[0], fond, self._text(le, w - le, 2, r[1] or "", c["eticheta"])]
		_fel, eticheta, valoare, ton = r
		culoare = c.get(ton, c[M.NORMAL])
		return [r[0], fond,
			self._text(self.x(36), le - self.x(44), 1, eticheta, c["eticheta"]),
			self._text(le, w - le, 1, valoare or "", culoare),
		]

	def _nota(self):
		if self.brutVizibil:
			text = _("Stânga/Dreapta: alt fișier · Sus/Jos: derulare · OK: pe scurt · EXIT: înapoi")
		else:
			text = _("Sus/Jos: derulare · OK sau ALBASTRU: textul brut · EXIT: înapoi")
		self["nota"].setText(text)

	def _arataBrut(self):
		if not self.pagini:
			self.setTitle(self.titluEcran)
			self["titlu"].setText(self.titluEcran)
			self["brut"].setText(_("Nu există niciun fișier de arătat."))
			return
		self.pagina %= len(self.pagini)
		titlu, cale, text = self.pagini[self.pagina]
		t = M.titluPagina(titlu, self.pagina + 1, len(self.pagini))
		self.setTitle(t)
		self["titlu"].setText(t)
		self["brut"].setText((_("Fișierul: %s") % cale) + "\n\n" + text)

	def keyAlbastru(self):
		if self.citeste:
			return
		self.brutVizibil = not self.brutVizibil
		if self.brutVizibil:
			self.pagina = 0
			self.pagini = []
			self["lista"].hide()
			self["brut"].show()
			self["brut"].setText(_("Se citesc fișierele..."))
			self["key_blue"].setText(_("Pe scurt"))
			# reports and log have tens of KiB: read on a thread, put on screen from thread enigma2
			self.citeste = True
			M.peFir(M.paginiBrute, self._paginiGata)
		else:
			self["brut"].hide()
			self["lista"].show()
			self["key_blue"].setText(_("Text brut"))
			self.setTitle(self.titluEcran)
			self["titlu"].setText(self.titluEcran)
		self._nota()

	def _paginiGata(self, pagini, eroare):
		self.citeste = False
		if self.inchis:
			return
		if eroare is not None:
			print("[HdsModSigur] textul brut: %s" % eroare)
		self.pagini = pagini or []
		if self.brutVizibil:
			self._arataBrut()

	def _nimic(self):
		pass

	def keySus(self):
		if self.brutVizibil:
			self["brut"].pageUp()
		else:
			self["lista"].pageUp()

	def keyJos(self):
		if self.brutVizibil:
			self["brut"].pageDown()
		else:
			self["lista"].pageDown()

	def keyStanga(self):
		if self.brutVizibil and self.pagini:
			self.pagina -= 1
			self._arataBrut()

	def keyDreapta(self):
		if self.brutVizibil and self.pagini:
			self.pagina += 1
			self._arataBrut()
