# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsAccesSsh.py: "Receiver password" screen (Settings > Network & Connections): how to access the receiver from
# computer and phone (FTP, SSH, SFTP, Telnet, web interface) and the home network password.
#
# No password at home; only if the user wants, they set A SINGLE password (any text, even
# "123", without conditions and without re-typing) and check where requested (Components/HdsParolaLocala.py). Form, after
# second opinion: without an On/Off line; "unset" means it is not requested anywhere; "Set a password" writes it once and
# it applies everywhere; then checkboxes (All and each place, OK changes them) and "Delete password" (without question).
# While typing, the user sees it in clear (on-screen keyboard usually, empty); after saving the large line says only "set" /
# "unset", the password is not shown anywhere anymore.
#
# Top: label, "set" / "unset" (large), where it is currently requested, connection type with receiver address,
# number of SSH keys (or, in its place, with another color, an unusual status of settings files). Below, lines with
# what can be done: password, checkboxes, "Add keys from stick", a "Delete key" line for each key, "Raw text" and
# "Close". Deleting a key requires confirmation with "No" chosen beforehand. While a command is running, OK first
# says to wait, without
# question. "Raw text" (its line or blue key) shows SSH and FTP server settings files, with fixed-width letters
# (Left/Right between them, Up/Down scroll, OK or EXIT back), without /etc/shadow and without the password file.
#
# All logic is in Components/HdsAccesSsh.py and Components/HdsParolaLocala.py (the same on web page /ssh-access):
# screen reads status() every CITIRE_MS (a few small files) and starts tasks on their thread; it takes the result
# from status() at the next read. A task started from web is also seen here.
#
# Skin: made on opening according to screen size and text size chosen by user (config.osd.fontscale: skin.parseFont
# enlarges the font, so here text boxes are enlarged, and the list keeps as many lines as fit, at least 3), only with
# "Regular" and "Console" fonts and colors written directly, so it works with any skin; a <screen
# name="HdsAccesSsh"> block in skin takes precedence.

from time import time

from enigma import eTimer, getDesktop

from .Screen import Screen
from .MessageBox import MessageBox
from .VirtualKeyBoard import VirtualKeyBoard
from Components.ActionMap import ActionMap
from Components.MenuList import MenuList
from Components.ScrollLabel import ScrollLabel
from Components.Sources.StaticText import StaticText
from Components import HdsAccesSsh as A

# how often the status is read
CITIRE_MS = 1000
# how long a command result remains below the list
MESAJ_S = 12

# layout at 1920x1080 and 100 % letters: window width, margin, content width; then, from top to bottom, (name,
# height, font, spacing after, grow). With "grow", the box increases with the user-selected font size; the title
# and password (72 point letters, read from 3 m) are quite large and remain the same (the font written here
# is reduced by the percentage, and skin.parseFont increases it back). Multi-row boxes have n x 1,36 x font
# (row height in HdsRegular), so the tail of the letters on the last row is visible: about and keys 2 rows, row
# (explanation and fingerprint) and message (result and reason for refusal) 3 rows.
LATIME = 1400
MARGINE = 40
CONTINUT = 1320
SUS = 16
JOS = 12
BLOCURI = (
	("titlu", 56, 42, 6, False),
	("eticheta", 34, 26, 0, True),
	("parola", 96, 72, 4, False),
	("despre", 76, 28, 4, True),
	("cum", 40, 28, 2, True),
	("chei", 76, 28, 8, True),
	("list", None, 32, 14, True),
	("rand", 108, 26, 4, True),
	("mesaj", 108, 26, 10, True),
	("butoane", 40, 24, 0, True),
)
# list: row height, maximum and minimum number of rows, text margin
LISTA_RAND = 46
LISTA_MAX = 7
LISTA_MIN = 3
LISTA_TEXT = 16
# maximum window height at 1080 (the rest remains margin)
INALTIME_MAX = 1046
# blue button, to the right of the bottom row
BUTON_LATIME = 260
# raw text: fixed-width letters ("Console", from skin_default.xml, so in any skin)
BRUT_FONT = 22


def _procentLitere():
	"""Font size chosen in Settings (skin.getFontScalePercent), 100 without skin (PC tests)."""
	try:
		import skin
		return int(skin.getFontScalePercent())
	except Exception:
		return 100


def asezare(latime, inaltime, procent=None):
	"""Screen positions and sizes at the given resolution and font size: {name: (x, y, w, h, font)},
	plus "window" (w, h), "rows" (how many rows the list has) and "rand_lista" (its row height)."""
	if procent is None:
		procent = _procentLitere()
	f = min(inaltime / 1080.0, (latime - 40) / float(LATIME))
	m = procent / 100.0

	def px(x):
		return max(1, int(round(x * f)))

	def text(x):
		return max(1, int(round(x * f * m)))

	def inaltime(h, creste):
		return text(h) if creste else px(h)

	def font(x, creste):
		return px(x) if creste else max(1, int(round(x * f / m)))

	rand_lista = text(LISTA_RAND)
	fix = px(SUS) + px(JOS)
	for nume, h, _font, dupa, creste in BLOCURI:
		fix += px(dupa) + (inaltime(h, creste) if h is not None else 0)
	loc = px(INALTIME_MAX) - fix
	randuri = max(LISTA_MIN, min(LISTA_MAX, loc // rand_lista))
	a = {"randuri": randuri, "rand_lista": rand_lista}
	x, l = px(MARGINE), px(CONTINUT)
	y = px(SUS)
	for nume, h, fnt, dupa, creste in BLOCURI:
		h = rand_lista * randuri if h is None else inaltime(h, creste)
		a[nume] = (x, y, l, h, font(fnt, creste))
		y += h + px(dupa)
	a["fereastra"] = (px(LATIME), y + px(JOS))
	return a


def skinRezerva(latime, inaltime, procent=None):
	"""Screen skin after layout(): same layout at any resolution and font size."""
	a = asezare(latime, inaltime, procent)
	v = {"pl": a["fereastra"][0], "ph": a["fereastra"][1], "linie": max(1, a["eticheta"][4] // 13)}
	for nume in ("titlu", "eticheta", "parola", "despre", "cum", "chei", "list", "rand", "mesaj", "butoane"):
		x, y, l, h, font = a[nume]
		v[nume] = "%d,%d" % (x, y)
		v[nume + "_m"] = "%d,%d" % (l, h)
		v[nume + "_f"] = font
	v["li"] = a["rand_lista"]
	v["lo"] = max(1, LISTA_TEXT * a["eticheta"][4] // 26)
	# raw text: from the label to the end of the message
	x, y0 = a["eticheta"][0], a["eticheta"][1]
	y1 = a["mesaj"][1] + a["mesaj"][3]
	v["brut"] = "%d,%d" % (x, y0)
	v["brut_m"] = "%d,%d" % (a["eticheta"][2], y1 - y0)
	v["brut_f"] = max(1, BRUT_FONT * a["eticheta"][4] // 26)
	# bottom row: raw text hint on the left, blue button on the right
	x, y, l, h, font = a["butoane"]
	bw = max(1, BUTON_LATIME * a["eticheta"][4] // 26)
	v["albastru"] = "%d,%d" % (x + l - bw, y)
	v["albastru_m"] = "%d,%d" % (bw, h)
	v["ajutor_m"] = "%d,%d" % (max(1, l - bw - font), h)
	return """
	<screen name="HdsAccesSsh" position="center,center" size="%(pl)d,%(ph)d" flags="wfNoBorder" backgroundColor="#00101828" title="Parola receptorului">
		<eLabel position="0,0" size="%(pl)d,%(linie)d" backgroundColor="#00ffffff" zPosition="1" />
		<widget source="titlu" render="Label" position="%(titlu)s" size="%(titlu_m)s" font="Regular;%(titlu_f)d" valign="center" foregroundColor="#00f2f4f8" backgroundColor="#00101828" transparent="1" zPosition="1" />
		<widget source="eticheta" render="Label" position="%(eticheta)s" size="%(eticheta_m)s" font="Regular;%(eticheta_f)d" valign="center" foregroundColor="#009aa6bb" backgroundColor="#00101828" transparent="1" zPosition="1" />
		<widget source="parola" render="Label" position="%(parola)s" size="%(parola_m)s" font="Regular;%(parola_f)d" valign="center" foregroundColor="#00f5b83d" backgroundColor="#00101828" transparent="1" zPosition="1" />
		<widget source="despre" render="Label" position="%(despre)s" size="%(despre_m)s" font="Regular;%(despre_f)d" valign="top" foregroundColor="#00f2f4f8" backgroundColor="#00101828" transparent="1" zPosition="1" />
		<widget source="cum" render="Label" position="%(cum)s" size="%(cum_m)s" font="Regular;%(cum_f)d" valign="center" foregroundColor="#00c9d2e3" backgroundColor="#00101828" transparent="1" zPosition="1" />
		<widget source="chei" render="Label" position="%(chei)s" size="%(chei_m)s" font="Regular;%(chei_f)d" valign="top" foregroundColor="#00c9d2e3" backgroundColor="#00101828" transparent="1" zPosition="1" />
		<widget source="alarma" render="Label" position="%(chei)s" size="%(chei_m)s" font="Regular;%(chei_f)d" valign="top" foregroundColor="#00ff8a7a" backgroundColor="#00101828" transparent="1" zPosition="2" />
		<widget name="list" position="%(list)s" size="%(list_m)s" itemHeight="%(li)d" font="Regular;%(list_f)d" foregroundColor="#00f2f4f8" backgroundColor="#00101828" backgroundColorSelected="#00374ea1" foregroundColorSelected="#00ffffff" transparent="1" scrollbarMode="showOnDemand" textOffset="%(lo)d,0" zPosition="2" />
		<widget source="rand" render="Label" position="%(rand)s" size="%(rand_m)s" font="Regular;%(rand_f)d" valign="top" foregroundColor="#00f5b83d" backgroundColor="#00101828" transparent="1" zPosition="1" />
		<widget source="mesaj" render="Label" position="%(mesaj)s" size="%(mesaj_m)s" font="Regular;%(mesaj_f)d" valign="top" foregroundColor="#00f2f4f8" backgroundColor="#00101828" transparent="1" zPosition="1" />
		<widget name="brut" position="%(brut)s" size="%(brut_m)s" font="Console;%(brut_f)d" foregroundColor="#00f2f4f8" backgroundColor="#00101828" zPosition="5" />
		<widget source="ajutor" render="Label" position="%(butoane)s" size="%(ajutor_m)s" font="Regular;%(butoane_f)d" valign="center" foregroundColor="#009aa6bb" backgroundColor="#00101828" transparent="1" zPosition="6" />
		<widget source="key_blue" render="Label" position="%(albastru)s" size="%(albastru_m)s" font="Regular;%(butoane_f)d" halign="center" valign="center" foregroundColor="#00ffffff" backgroundColor="#003d7be0" transparent="0" zPosition="6" />
	</screen>""" % v


# row actions
SCHIMBA = "schimba"
STERGE_PAROLA = "sterge-parola"
UNDE = "unde"
STICK = "stick"
STERGE = "sterge"
BRUT = "brut"
INCHIDE = "inchide"
# rows that start a task (while another is running, OK says to wait first)
CU_LUCRARE = (SCHIMBA, STERGE_PAROLA, UNDE, STICK, STERGE)
# "All" checkbox (argument of the WHERE row)
TOATE = "toate"


def _da(da):
	return _("da") if da else _("nu")


def randuri(s, parola=None):
	"""List rows after status: (text, action, argument, explanation)."""
	lista = []
	if s["program"] and not s["parola_pusa"]:
		lista.append((_("Pune o parolă"), SCHIMBA, None,
			_("Numai dacă vrei. Scrii orice parolă (și 123), o singură dată; se vede cât o scrii. Apoi se cere peste tot, "
			"iar mai jos alegi unde. Până atunci, din casă intri peste tot fără parolă.")))
	elif s["program"]:
		lista.append((_("Schimbă parola"), SCHIMBA, None,
			_("Scrii altă parolă (orice text); se vede cât o scrii. Cea veche nu mai merge.")))
		lista.append((_("Șterge parola"), STERGE_PAROLA, None,
			_("OK șterge parola: în rețeaua de acasă nu se mai cere nicio parolă.")))
		unde = s.get("unde") or []
		toate = all(x in unde for x, _t in A._parolaLocala().TXT_SERVICII)
		lista.append((_("Toate: %s") % _da(toate), UNDE, TOATE,
			_("OK: parola se cere peste tot sau nicăieri.")))
		for serviciu, _t in A._parolaLocala().TXT_SERVICII:
			lista.append(("%s: %s" % (A.textUnde(serviciu), _da(serviciu in unde)), UNDE, serviciu,
				_("OK schimbă: da = aici se cere parola ta; nu = aici intri fără parolă.")))
	lista.append((_("Adaugă cheile de pe stick"), STICK, None,
		_("Pune pe stick dosarul hdsatelit/ssh cu fișierul authorized_keys sau cu cheile tale .pub, apoi apasă OK.")))
	for c in s["chei"]:
		lista.append((_("Șterge cheia: %s") % A.textCheie(c), STERGE, c["amprenta"],
			_("OK șterge cheia. Din afara casei, calculatorul cu această cheie nu mai intră.") + "\n" + c["amprenta"]))
	lista.append((_("Text brut (fișierele serverelor SSH și FTP)"), BRUT, None,
		_("OK arată fișierele de setări ale serverelor SSH și FTP, așa cum sunt pe receptor.")))
	lista.append((_("Închide"), INCHIDE, None, ""))
	return lista


class HdsAccesSsh(Screen):

	def __init__(self, session):
		marime = getDesktop(0).size()
		self.skin = skinRezerva(marime.width(), marime.height())
		Screen.__init__(self, session)
		titlu = _("Parola receptorului")
		self.setTitle(titlu)
		self["titlu"] = StaticText(titlu)
		self["eticheta"] = StaticText(_("Parola din rețeaua de acasă: una singură, pentru tot, numai dacă vrei"))
		self["parola"] = StaticText("")
		self["despre"] = StaticText("")
		self["cum"] = StaticText("")
		self["chei"] = StaticText("")
		self["alarma"] = StaticText("")
		self["list"] = MenuList([])
		self["rand"] = StaticText("")
		self["mesaj"] = StaticText("")
		self["brut"] = ScrollLabel("")
		self["ajutor"] = StaticText("")
		self["key_blue"] = StaticText(_("Text brut"))
		self._randuri = []
		self._stare = None
		self._adresa = ""
		# task started from here (its number) and the last task whose result was shown
		self._vazuta = None
		self._mesajPana = 0
		self._brut = False
		self._paginaBruta = 0
		self._textBrut = None
		# fingerprint of the key to be deleted, while the prompt is open
		self._deSters = None
		self["actiuni"] = ActionMap(["OkCancelActions", "DirectionActions", "ColorActions"], {
			"ok": self.ok,
			"cancel": self.inchide,
			"up": self.sus,
			"down": self.jos,
			"left": self.stanga,
			"right": self.dreapta,
			"blue": self.albastru,
		}, -1)
		self["list"].onSelectionChanged.append(self._randAles)
		self._ceas = eTimer()
		self._ceas.callback.append(self._citeste)
		self.onLayoutFinish.append(self._porneste)
		self.onClose.append(self._laInchidere)

	def _porneste(self):
		self["brut"].hide()
		self._adresa = A.adresaLocala()
		ultima = A.LUCRARI.stare()["ultima"]
		# result of a task finished before opening is no longer shown
		self._vazuta = ultima["id"] if ultima else None
		self._citeste()

	def _laInchidere(self):
		self._ceas.stop()

	# ------------------------------------------------------------------ reading

	def _citeste(self):
		self._ceas.stop()
		try:
			s = A.stare()
		except Exception as eroare:
			print("[HdsAccesSsh] starea: %r" % (eroare,))
			self._ceas.start(CITIRE_MS * 3, True)
			return
		self._stare = s
		self["eticheta"].setText(A.textEticheta(s))
		# PWV1: the saved value is displayed in full.
		self["parola"].setText(A.textParolaScurt(s))
		self["despre"].setText(A.textParola(s))
		self["cum"].setText(A.textCum(self._adresa, s.get("ftp")))
		alarme = A.textAlarme(s)
		# a dangerous status replaces the number of keys (keys are visible in the list anyway)
		self["alarma"].setText(alarme[0] if alarme else "")
		self["chei"].setText("" if alarme else A.textChei(s))
		self._puneRanduri(randuri(s))
		self._arataLucrarea(s["lucrare"])
		if self._brut:
			self._arataBrut(False)
		self._ceas.start(CITIRE_MS, True)

	def _puneRanduri(self, noi):
		if [r[:3] for r in noi] == [r[:3] for r in self._randuri]:
			return
		ales = self._randAlesAcum()
		self._randuri = noi
		self["list"].setList([r[0] for r in noi])
		index = 0
		if ales is not None:
			for i, r in enumerate(noi):
				if r[1] == ales[1] and (r[1] not in (STERGE, UNDE) or r[2] == ales[2]):
					index = i
					break
		self["list"].moveToIndex(index)
		self._randAles()

	def _randAlesAcum(self):
		index = self["list"].getSelectionIndex()
		if 0 <= index < len(self._randuri):
			return self._randuri[index]
		return None

	def _lucreaza(self):
		return self._stare["lucrare"]["lucreaza"] if self._stare else None

	def _randAles(self):
		r = self._randAlesAcum()
		lucreaza = self._lucreaza()
		if lucreaza:
			self["rand"].setText(A.textLucrare(lucreaza))
		else:
			self["rand"].setText(r[3] if r else "")

	def _arataLucrarea(self, l):
		ultima = l["ultima"]
		if ultima and ultima["id"] != self._vazuta:
			self._vazuta = ultima["id"]
			self["mesaj"].setText(ultima["mesaj"])
			self._mesajPana = time() + MESAJ_S
		elif self._mesajPana and time() > self._mesajPana:
			self._mesajPana = 0
			self["mesaj"].setText("")
		self._randAles()

	def _mesaj(self, text):
		self["mesaj"].setText(text)
		self._mesajPana = time() + MESAJ_S

	# ------------------------------------------------------------------ keys

	def sus(self):
		if self._brut:
			self["brut"].pageUp()
			return
		self["list"].up()

	def jos(self):
		if self._brut:
			self["brut"].pageDown()
			return
		self["list"].down()

	def stanga(self):
		if self._brut:
			self._paginaBruta -= 1
			self._arataBrut(True)
		else:
			self["list"].pageUp()

	def dreapta(self):
		if self._brut:
			self._paginaBruta += 1
			self._arataBrut(True)
		else:
			self["list"].pageDown()

	def _intreaba(self, text, cand_da):
		self.session.openWithCallback(cand_da, MessageBox, text, MessageBox.TYPE_YESNO, default=False)

	def ok(self):
		if self._brut:
			self.albastru()
			return
		r = self._randAlesAcum()
		if r is None:
			return
		actiune, argument = r[1], r[2]
		if actiune in CU_LUCRARE and self._lucreaza():
			self._mesaj(_("Așteaptă să se termine ce ai pornit înainte."))
			return
		if actiune == INCHIDE:
			self.inchide()
		elif actiune == BRUT:
			self.albastru()
		elif actiune == SCHIMBA:
			# PWV1: the saved value is displayed in full.
			self.session.openWithCallback(self._parolaScrisa, VirtualKeyBoard,
				title=_("Parola ta: orice text, se vede cât o scrii"), text=(self._stare or {}).get("parola", ""), hdsSecret=True)
		elif actiune == STERGE_PAROLA:
			# no prompt (second take): a deleted password is put back just as easily
			self._porneste_lucrare(A.pornesteStergeParola)
		elif actiune == UNDE:
			self._porneste_lucrare(lambda: A.pornesteUnde(self._undeNou(argument)))
		elif actiune == STICK:
			self._porneste_lucrare(A.pornesteStick)
		elif actiune == STERGE:
			self._deSters = argument
			cheie = [c for c in (self._stare["chei"] if self._stare else []) if c["amprenta"] == argument]
			nume = A.numeCheie(cheie[0]) if cheie else argument
			self._intreaba(_("Ștergi cheia %s?") % nume, self._confirmaSterge)

	def _undeNou(self, argument):
		"""Checkboxes after OK on a row: All (all or none) or a single location changed."""
		servicii = [x for x, _t in A._parolaLocala().TXT_SERVICII]
		unde = list((self._stare or {}).get("unde") or [])
		if argument == TOATE:
			return [] if all(x in unde for x in servicii) else servicii
		if argument in unde:
			return [x for x in unde if x != argument]
		return [x for x in servicii if x in unde or x == argument]

	def _parolaScrisa(self, text):
		"""Password typed on the keyboard (None with EXIT). Any text works; only empty changes nothing."""
		if text is None:
			return
		motiv = A.motivParola(text)
		if motiv:
			self._mesaj(motiv)
			return
		if self._lucreaza():
			self._mesaj(_("Așteaptă să se termine ce ai pornit înainte."))
			return
		self._porneste_lucrare(lambda: A.pornestePuneParola(text))

	def _confirmaSterge(self, da):
		if da:
			self._porneste_lucrare(lambda: A.pornesteSterge(self._deSters))

	def _porneste_lucrare(self, porneste):
		if porneste() is None:
			self._mesaj(_("Așteaptă să se termine ce ai pornit înainte."))
		self._citeste()

	# ------------------------------------------------------------------ raw text

	def albastru(self):
		self._brut = not self._brut
		if self._brut:
			self["key_blue"].setText(_("Pe scurt"))
			self["ajutor"].setText(_("Stânga/Dreapta: alt fișier · Sus/Jos: derulare · OK sau EXIT: înapoi"))
			self["brut"].show()
			self._arataBrut(True)
		else:
			self["brut"].hide()
			self["ajutor"].setText("")
			self["key_blue"].setText(_("Text brut"))
			self.setTitle(_("Parola receptorului"))
			self["titlu"].setText(_("Parola receptorului"))

	def _arataBrut(self, sus):
		pagini = A.paginiBrute()
		self._paginaBruta %= len(pagini)
		titlu, cale, text = pagini[self._paginaBruta]
		self.setTitle("%s: %s (%d/%d)" % (_("Parola receptorului"), cale, self._paginaBruta + 1, len(pagini)))
		self["titlu"].setText("%s  %d/%d" % (titlu, self._paginaBruta + 1, len(pagini)))
		if sus or text != self._textBrut:
			self._textBrut = text
			self["brut"].setText("%s\n\n%s" % (cale, text))

	def inchide(self):
		if self._brut:
			self.albastru()
			return
		self.close()
