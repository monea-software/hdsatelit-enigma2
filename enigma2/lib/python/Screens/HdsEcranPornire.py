# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsEcranPornire.py: siglele imaginii, pozele proprii si comunitatea.
# Lista locala apare imediat. Reteaua si descarcarea merg pe fire separate.
# OK pe o sigla din comunitate o descarca si o pune direct.
#
# Asezarea e aceeasi ca in pagina web (HdsWebControl/ecran_pornire_web.py): sus un rand de file cu grupele („Toate”,
# „Logo”, „Natură”, ... „Pozele mele” cand exista, la urma „Adaugă o poză”), dedesubt ecranele grupei alese in
# randuri si coloane, fiecare cu poza lui mica si numele, cel pus acum cu semnul „pus acum”. Pe fila „Adaugă o poză”
# locul grilei il ia explicatia (ce poza, de unde, cat de mare, cate) si „OK: alegi poza de pe stick”.
#
# Numai sagetile si OK: Stanga/Dreapta pe file schimba grupa, Jos intra in ecrane; in ecrane sagetile muta chenarul
# (Stanga/Dreapta trec si de la un rand la altul, Sus din primul rand urca la file). OK pe un ecran deschide o
# fereastra mica cu ce se poate face cu el: „Pune acest ecran” (primul, deci OK, OK il pune), „Șterge din galerie” sau
# „Șterge poza”, „Pune la loc ecranele șterse” cand omul a sters vreunul, „Înapoi”. OK pe fila „Adaugă o poză”
# deschide navigatorul de fisiere. Tastele colorate si MENU sunt numai scurtaturi pentru aceleasi lucruri.
#
# Ecranul nu stie nimic despre fisiere: unde stau ecranele, cum se cheama, care e pus acum, cum se pune sau se sterge
# unul, cum se face un ecran dintr-o poza stau in Components/HdsEcranePornire.py, acelasi modul ca pentru web.
# Punerea si conversia unei poze merg pe un fir separat; rezultatul il arata un eTimer pe firul enigma2.
#
# One decoder, one visible page and at most one extra decoded row.
# I/O for the next page is independent of the UI and the current download.
#
# Skinul se socoteste din marimea ecranului (1920x1080, 1280x720), ca sa arate la fel pe skinul nostru si pe altele.
# Textele de pe file, din casute si de pe taste stau pe aceeasi linie de baza: eticheta cu valign="center" se
# centreaza dupa conturul literelor (grc.cpp), deci „g” sau „j” ar ridica textul, iar „Ă” sau „Î” l-ar cobori. Aici
# fundalul e o eticheta, iar textul alta, transparenta, cu valign="top", asezata dupa marimea fontului (_textCentrat).

from __future__ import absolute_import

import os
import re
import threading
import time

from enigma import eListboxPythonMultiContent, ePicLoad, eTimer, ePoint, eSize, getDesktop, gRGB, RT_HALIGN_LEFT, RT_HALIGN_RIGHT, \
	RT_VALIGN_CENTER

from Screens.Screen import Screen
from Screens.ChoiceBox import ChoiceBox
from Screens.MessageBox import MessageBox
from Components.ActionMap import ActionMap
from Components.FileList import FileList
from Components.HdsNavigator import HdsPanouFisiere, isPictureFile
from Components.Label import Label
from Components.Language import language
from Components.MenuList import MenuList
from Components.MultiContent import MultiContentEntryText
from Components.Pixmap import Pixmap

from Components import HdsEcranePornire as ecrane
from Components import HdsMarireText as MT

TIPAR_POZE = r"(?i)^.*\.(jpeg|jpg|png)"       # doar ce stie sa verifice modulul: JPG si PNG

COLOANE = 4
RANDURI = 3
CASUTE = COLOANE * RANDURI
MAX_FILE = 12
MAX_POZE_TINUTE = CASUTE + COLOANE
# cat asteapta ecranul dupa firul de punere sau de conversie; dupa atat se elibereaza (tastele, iesirea), iar un
# raspuns venit mai tarziu nu mai atinge ecranul
TERMEN_LUCRU_S = 240

# culorile din skinul HDSatelit si rezerva pentru alt skin (0xAARRGGBB, alfa 0 = plin)
CULORI = {
	"fila": ("hdsTrack", 0x002A3350),
	"fila_aleasa": ("hdsBrand", 0x00374EA1),
	"fila_cursor": ("hdsBrandLight", 0x009FB4FF),
	"text": ("hdsText", 0x00F2F4F8),
	"text_cursor": ("hdsPanelSolid", 0x0010162A),
	"chenar": ("hdsBrandLight", 0x009FB4FF),
	"pus": ("hdsGood", 0x004FD18B),
}

def _marimeText(octeti):
	if octeti >= 1024 * 1024:
		mb = octeti / (1024.0 * 1024.0)
		if mb == int(mb):
			return "%d MB" % mb
		text = "%.1f MB" % mb
		# virgula zecimala in toate limbile imaginii, in afara de engleza
		if not str(language.getLanguage() or "").startswith("en"):
			text = text.replace(".", ",")
		return text
	return "%d KB" % (octeti // 1024)


def _culoare(cheie):
	nume, implicit = CULORI[cheie]
	try:
		import skin
		c = skin.colorNames.get(nume)
		if c is not None:
			return c
	except Exception:
		pass
	return gRGB(implicit)


def _ecran():
	try:
		d = getDesktop(0).size()
		return d.width(), d.height()
	except Exception:
		return 1920, 1080


def _scaleaza(xml, f):
	"""Skinul facut pentru 1920x1080, adus la alt ecran: pozitiile, marimile si fonturile inmultite cu f."""
	def numere(m):
		return m.group(1) + ",".join(str(int(round(int(v) * f))) for v in m.group(2).split(",")) + '"'

	xml = re.sub(r'((?:position|size)=")(\d+(?:,\d+)*)"', numere, xml)
	return re.sub(r'(font="Regular;)(\d+)"', lambda m: '%s%d"' % (m.group(1), max(14, int(round(int(m.group(2)) * f)))), xml)


class HdsAlegePoza(Screen):
	"""Navigatorul de fisiere, oprit la poze. Intoarce calea aleasa sau None."""

	# la 1920x1080; pe alt ecran se scaleaza (_scaleaza). Textul de jos are loc pentru doua randuri.
	skin = """
	<screen name="HdsAlegePoza" position="center,center" size="1440,830" title="Alege o poză">
		<widget name="hds_cale" position="24,14" size="1392,40" font="Regular;26" foregroundColor="#00ffcc66" noWrap="1" />
		<widget name="lista" position="24,62" size="1392,560" scrollbarMode="showOnDemand" />
		<widget name="hds_stare" position="24,62" size="1392,560" font="Regular;28" halign="center" valign="center" transparent="1" zPosition="2" />
		<widget name="stare" position="24,634" size="1392,96" font="Regular;26" foregroundColor="#00F2F4F8" valign="center" transparent="1" />
		<widget name="buton_rosu" position="24,748" size="340,58" backgroundColor="#009f1313" foregroundColor="#00FFFFFF" font="Regular;26" halign="center" valign="center" transparent="0" />
		<widget name="buton_verde" position="388,748" size="340,58" backgroundColor="#001f771f" foregroundColor="#00FFFFFF" font="Regular;26" halign="center" valign="center" transparent="0" />
	</screen>"""

	def __init__(self, session):
		Screen.__init__(self, session)
		l, i = _ecran()
		if (l, i) != (1920, 1080):
			self.skin = _scaleaza(HdsAlegePoza.skin, min(l / 1920.0, i / 1080.0))
		self.setTitle(_("Alege o poză"))
		self.lista = FileList(None, matchingPattern=TIPAR_POZE)
		self["lista"] = self.lista
		# bara cu calea si mesajul pentru un dosar gol (Components/HdsNavigator.py)
		self.panou = HdsPanouFisiere(self, self.lista, details=False)
		self["stare"] = Label(_("Alege poza de pe stick, apoi apasă OK. Se aduce la 1920x1080, fără deformare."))
		self["buton_rosu"] = Label(_("Înapoi"))
		self["buton_verde"] = Label(_("Alege"))
		self["actiuni"] = ActionMap(["OkCancelActions", "ColorActions"], {
			"ok": self.alege,
			"green": self.alege,
			"cancel": self.inapoi,
			"red": self.inapoi,
		}, -1)

	def inapoi(self):
		self.close(None)

	def alege(self):
		if self.lista.canDescent():
			self.lista.descent()
			return
		dosar = self.lista.getCurrentDirectory() or ""
		nume = self.lista.getFilename() or ""
		if not nume:
			return
		cale = nume if os.path.isabs(nume) else os.path.join(dosar, nume)
		if not isPictureFile(cale):
			self["stare"].setText(_("Fișierul acesta nu este o poză pe care receptorul să o poată citi."))
			return
		self.close(cale)


def _masuriMeniu():
	"""(latimea ferestrei, marginea, inaltimea randului, fontul) ferestrei mici de alegere, dupa marimea ecranului. Fontul
	e pus din cod (MT.fontCod il mareste cu Marimea textului); randul, deci si fereastra, creste odata cu el cand textul
	e marit (MT.inaltimeCod, la 100 % acelasi)."""
	l, i = _ecran()
	f = l / 1920.0
	return int(820 * f), int(20 * f), MT.inaltimeCod(int(64 * f)), max(14, int(30 * f))


def _skinMeniu(randuri):
	"""Fereastra mica de alegere: cat cere lista (cel mult 6 randuri), in mijlocul ecranului. Titlul il scrie skinul
	in bara de deasupra ferestrei (setTitle)."""
	L, p, hRand, _fRand = _masuriMeniu()
	H = 2 * p + hRand * max(1, min(6, randuri))
	return ('<screen name="HdsMeniuEcranPornire" position="center,center" size="%d,%d">'
		'<widget name="lista" position="%d,%d" size="%d,%d" itemHeight="%d" '
		'scrollbarMode="showOnDemand" transparent="1" /></screen>') % (L, H, p, p, L - 2 * p, H - 2 * p, hRand)


class HdsMeniuEcranPornire(Screen):
	"""Ce se poate face cu un ecran: o fereastra mica, cu titlul in bara ei, cat lista. Intoarce (text, cheie) sau
	None (EXIT), ca ChoiceBox."""

	def __init__(self, session, titlu, alegeri):
		Screen.__init__(self, session)
		self.skin = _skinMeniu(len(alegeri))
		self.alegeri = list(alegeri)
		# fiecare rand: textul cu o margine in stanga, centrat pe verticala; primul element e cheia (rand selectabil)
		L, p, hRand, fRand = _masuriMeniu()
		lat = L - 2 * p
		randuri = [[a[1], MultiContentEntryText(pos=(p, 0), size=(lat - 2 * p, hRand), font=0,
			flags=RT_HALIGN_LEFT | RT_VALIGN_CENTER, text=a[0])] for a in self.alegeri]
		self["lista"] = MenuList(randuri, content=eListboxPythonMultiContent)
		# fontul HD Satelit si sub un skin strain (skin.fontHds; cu HDSatelit ales ramane "Regular"), cu Marimea textului
		self["lista"].l.setFont(0, MT.fontCod("Regular", fRand))
		self["lista"].l.setItemHeight(hRand)
		self.setTitle(titlu)
		self["actiuni"] = ActionMap(["OkCancelActions", "DirectionActions"], {
			"ok": self.alege,
			"cancel": self.inapoi,
			"up": self.sus,
			"down": self.jos,
			"upRepeated": self.sus,
			"downRepeated": self.jos,
		}, -1)

	def sus(self):
		self["lista"].up()

	def jos(self):
		self["lista"].down()

	def alege(self):
		try:
			k = self["lista"].getSelectionIndex()
		except Exception:
			k = 0
		self.close(self.alegeri[k] if 0 <= k < len(self.alegeri) else None)

	def inapoi(self):
		self.close(None)


class HdsClasamentContributori(Screen):
	"""Primele zece pozitii primite de la server, in aceeasi ordine."""

	def __init__(self, session, contributori, nota=""):
		Screen.__init__(self, session)
		self.contributori = list(contributori)[:10]
		l, i = _ecran()
		f = l / 1920.0
		latime, margine = int(1560 * f), int(24 * f)
		hRand = MT.inaltimeCod(max(24, int(56 * f)))
		hAntet = MT.inaltimeCod(max(24, int(46 * f)))
		hNota = MT.inaltimeCod(max(48, int(80 * f)))
		loc = i - int(180 * f) - 2 * margine - hAntet - hNota
		vizibile = max(1, min(10, len(self.contributori), loc // hRand))
		hLista = vizibile * hRand
		inaltime = 2 * margine + hAntet + hLista + hNota
		latLista = latime - 2 * margine
		coloane = (0, int(latLista * .06), int(latLista * .56), int(latLista * .70), int(latLista * .86), latLista)
		font = max(14, int(28 * f))
		xml = ['<screen name="HdsClasamentContributori" position="center,center" size="%d,%d">' % (latime, inaltime)]
		for k in range(5):
			xml.append('<widget name="antet%d" position="%d,%d" size="%d,%d" font="Regular;%d" '
				'foregroundColor="#00AEB9CC" halign="%s" valign="center" noWrap="1" transparent="1" />' %
				(k, margine + coloane[k], margine, coloane[k + 1] - coloane[k], hAntet, font,
					"left" if k < 2 else "right"))
		xml.append('<widget name="lista" position="%d,%d" size="%d,%d" itemHeight="%d" '
			'scrollbarMode="showOnDemand" transparent="1" />' %
			(margine, margine + hAntet, latLista, hLista, hRand))
		xml.append('<widget name="nota" position="%d,%d" size="%d,%d" font="Regular;%d" '
			'valign="center" transparent="1" /></screen>' %
			(margine, margine + hAntet + hLista, latLista, hNota, max(14, int(24 * f))))
		self.skin = "\n".join(xml)
		self.setTitle(_("Clasamentul contributorilor"))
		for k, text in enumerate((_("Loc"), _("Contributor"), _("Sigle"), _("Aprecieri"), _("XP"))):
			self["antet%d" % k] = Label(text)
		randuri = []
		for k, contributor in enumerate(self.contributori):
			rand = [contributor.get("id")]
			texte = (str(k + 1), contributor.get("nume", ""), str(contributor.get("sigle", 0)),
				str(contributor.get("likes", 0)), str(contributor.get("xp", 0)))
			for j, text in enumerate(texte):
				rand.append(MultiContentEntryText(pos=(coloane[j], 0),
					size=(coloane[j + 1] - coloane[j] - max(2, int(8 * f)), hRand), font=0,
					flags=(RT_HALIGN_LEFT if j < 2 else RT_HALIGN_RIGHT) | RT_VALIGN_CENTER, text=text))
			randuri.append(rand)
		self["lista"] = MenuList(randuri, content=eListboxPythonMultiContent)
		self["lista"].l.setFont(0, MT.fontCod("Regular", font))
		self["lista"].l.setItemHeight(hRand)
		text = _("OK: vezi siglele contributorului. EXIT: înapoi.")
		self["nota"] = Label(text + ("\n" + nota if nota else ""))
		self["actiuni"] = ActionMap(["OkCancelActions", "DirectionActions"], {
			"ok": self.alege,
			"cancel": lambda: self.close(None),
			"up": self["lista"].up,
			"down": self["lista"].down,
			"upRepeated": self["lista"].up,
			"downRepeated": self["lista"].down,
		}, -1)

	def alege(self):
		try:
			k = self["lista"].getSelectionIndex()
		except Exception:
			k = 0
		self.close(self.contributori[k].get("id") if 0 <= k < len(self.contributori) else None)


def _skinEcranPornire():
	"""Skinul ecranului, socotit din marimea desktopului (1920x1080 sau 1280x720): file sus, grila 4x3 de ecrane (sau
	explicatia de la „Adaugă o poză”), randul de stare si tastele colorate jos."""

	def _textCentrat(y, h, marime):
		"""(y, inaltime) pentru o eticheta cu valign="top" care pune randul de litere mari la mijlocul cutiei y..y+h.
		Cu valign="top" linia de baza sta la y + ascendentul fontului, oricare ar fi literele, deci toate textele cu
		aceeasi marime stau la aceeasi inaltime. Fontul skinului (HdsRegular): ascendentul ~1,08 din marimea
		fontului, literele mari ~0,71 (masurat pe fisier)."""
		sus = y + h // 2 + int(round(0.71 * marime / 2.0)) - int(round(1.08 * marime))
		return sus, int(round(1.45 * marime))

	l, i = _ecran()
	f = l / 1920.0
	# sus loc pentru bara cu titlul, pe care skinul o deseneaza deasupra ferestrei
	x, y = int(60 * f), int(60 * f)
	W, H = l - 2 * x, i - y - int(24 * f)
	p = int(20 * f)
	hFila, fFila = int(52 * f), max(14, int(26 * f))
	lPoza, hPoza = int(338 * f), int(190 * f)
	gol_x, gol_y = int(28 * f), int(18 * f)
	hNume, fNume = int(42 * f), max(14, int(26 * f))
	hCasuta = hPoza + hNume
	lGrila = COLOANE * lPoza + (COLOANE - 1) * gol_x
	x0 = (W - lGrila) // 2
	yGrila = p + hFila + int(20 * f)
	hStare, fStare = int(48 * f), max(14, int(20 * f))
	hButon, fButon = int(50 * f), max(14, int(26 * f))
	yButon = H - p - hButon
	yStare = yButon - int(10 * f) - hStare
	b = max(3, int(6 * f))           # grosimea chenarului din jurul casutei alese
	hPus, fPus = int(40 * f), max(14, int(24 * f))
	r = ['<screen name="HdsEcranPornire" position="%d,%d" size="%d,%d" title="Ecran de pornire">' % (x, y, W, H)]
	yT, hT = _textCentrat(p, hFila, fFila)
	for k in range(MAX_FILE):
		# fundalul filei si textul ei (latimea si locul le pune _deseneazaFile, dupa nume)
		r.append('<widget name="fila%d" position="%d,%d" size="%d,%d" font="Regular;%d" backgroundColor="#002A3350" '
			'zPosition="2" />' % (k, p, p, 100, hFila, fFila))
		r.append('<widget name="text_fila%d" position="%d,%d" size="%d,%d" font="Regular;%d" halign="center" valign="top" '
			'foregroundColor="#00F2F4F8" noWrap="1" transparent="1" zPosition="3" />' % (k, p, yT, 100, hT, fFila))
	r.append('<widget name="chenar" position="%d,%d" size="%d,%d" backgroundColor="#009FB4FF" zPosition="1" />'
		% (x0 - b, yGrila - b, lPoza + 2 * b, hCasuta + 2 * b))
	for k in range(CASUTE):
		cx = x0 + (k % COLOANE) * (lPoza + gol_x)
		cy = yGrila + (k // COLOANE) * (hCasuta + gol_y)
		r.append('<widget name="fundal%d" position="%d,%d" size="%d,%d" backgroundColor="#000D1120" transparent="0" zPosition="2" />'
			% (k, cx, cy, lPoza, hCasuta))
		r.append('<widget name="poza%d" position="%d,%d" size="%d,%d" zPosition="3" alphatest="off" />'
			% (k, cx, cy, lPoza, hPoza))
		r.append('<widget name="fara%d" position="%d,%d" size="%d,%d" font="Regular;%d" halign="center" valign="center" '
			'foregroundColor="#00AEB9CC" backgroundColor="#000D1120" zPosition="3" />'
			% (k, cx, cy, lPoza, hPoza, fStare))
		yN, hN = _textCentrat(cy + hPoza, hNume, fNume)
		r.append('<widget name="nume%d" position="%d,%d" size="%d,%d" font="Regular;%d" halign="center" valign="top" '
			'foregroundColor="#00F2F4F8" noWrap="1" transparent="1" zPosition="3" />'
			% (k, cx + int(8 * f), yN, lPoza - int(16 * f), hN, fNume))
		r.append('<widget name="credit%d" position="%d,%d" size="%d,%d" '
			'font="Regular;%d" foregroundColor="#00F2F4F8" '
			'backgroundColor="#000D1120" transparent="0" noWrap="1" zPosition="4" />'
			% (k, cx + int(8 * f), cy + hPoza - int(68 * f),
				lPoza - int(16 * f), int(30 * f), max(12, int(18 * f))))
		r.append('<widget name="numere%d" position="%d,%d" size="%d,%d" '
			'font="Regular;%d" foregroundColor="#00F2F4F8" '
			'backgroundColor="#000D1120" transparent="0" noWrap="1" zPosition="4" />'
			% (k, cx + int(8 * f), cy + hPoza - int(34 * f),
				lPoza - int(16 * f), int(30 * f), max(12, int(18 * f))))
		# insigna „pus acum”: pe un rand (noWrap), destul de lata pentru cea mai lunga traducere; la deschidere se
		# strange dupa text (_potrivesteInsignele). valign="top": textul (litere mici, cu „p”) sta cu mijlocul literelor
		# la mijlocul insignei; centrat dupa contur urca din cauza cozii lui „p”
		r.append('<widget name="pus%d" position="%d,%d" size="%d,%d" font="Regular;%d" halign="center" valign="top" '
			'foregroundColor="#0010162A" backgroundColor="#004FD18B" noWrap="1" zPosition="4" />'
			% (k, cx + int(10 * f), cy + int(10 * f), int(200 * f), hPus, fPus))
	# fila „Adaugă o poză”: explicatia, mare, in locul grilei
	hGrila = RANDURI * hCasuta + (RANDURI - 1) * gol_y
	r.append('<widget name="site" position="%d,%d" size="%d,%d" font="Regular;%d" '
		'foregroundColor="#00AEB9CC" noWrap="1" transparent="1" />'
		% (p, yGrila + hGrila + int(8 * f), W - 2 * p, int(32 * f), fStare))
	r.append('<widget name="explicatie" position="%d,%d" size="%d,%d" font="Regular;%d" halign="center" valign="center" '
		'foregroundColor="#00F2F4F8" backgroundColor="#000D1120" zPosition="5" />'
		% (x0, yGrila, lGrila, hGrila, max(14, int(30 * f))))
	r.append('<widget name="stare" position="%d,%d" size="%d,%d" font="Regular;%d" foregroundColor="#00F2F4F8" '
		'valign="center" transparent="1" zPosition="2" />' % (p, yStare, W - 2 * p - int(300 * f), hStare, fStare))
	r.append('<widget name="pagina" position="%d,%d" size="%d,%d" font="Regular;%d" foregroundColor="#00AEB9CC" '
		'halign="right" valign="center" noWrap="1" transparent="1" zPosition="2" />'
		% (W - p - int(300 * f), yStare, int(300 * f), hStare, fStare))
	lButon = (W - 2 * p - 3 * int(16 * f)) // 4
	yBT, hBT = _textCentrat(yButon, hButon, fButon)
	for k, (nume, culoare) in enumerate((("rosu", "#009F1313"), ("verde", "#001F771F"),
			("galben", "#00A08020"), ("albastru", "#00203A7A"))):
		xB = p + k * (lButon + int(16 * f))
		r.append('<widget name="tasta_%s" position="%d,%d" size="%d,%d" backgroundColor="%s" zPosition="2" />'
			% (nume, xB, yButon, lButon, hButon, culoare))
		r.append('<widget name="buton_%s" position="%d,%d" size="%d,%d" foregroundColor="#00FFFFFF" font="Regular;%d" '
			'halign="center" valign="top" noWrap="1" transparent="1" zPosition="3" />'
			% (nume, xB + int(6 * f), yBT, lButon - int(12 * f), hBT, fButon))
	r.append("</screen>")
	return "\n".join(r)


class _Thumbnail:
	"""The UI owns the window. Workers only publish results to their original slot."""

	def __init__(self, key):
		self.key = key
		self.phase = "disk"
		self.path = None
		self.attempts = 0
		self.retry = 0

	def failed(self):
		self.retry = time.monotonic() + 2
		self.phase = "failed"


class _ThumbnailWindow:
	def __init__(self):
		self.items = {}
		self.workers = {}

	def move(self, entries):
		# Replace the entire queue, visible first. Obsolete work cannot grow a backlog.
		window = {}
		for e in entries:
			if e.get("are_poza"):
				key = self.key(e)
				window[key] = self.items.get(key) or _Thumbnail(key)
		self.items = window

	@staticmethod
	def key(e):
		return e["sursa"], e["id"], e.get("preview_tag") or e.get("cand")

	def pump(self):
		for slot in self.items.values():
			if slot.phase == "failed" and slot.attempts < 2 and time.monotonic() >= slot.retry:
				slot.phase = "disk"
		for phase in ("disk", "network"):
			worker = self.workers.get(phase)
			if worker is not None and worker.is_alive():
				continue
			if any(slot.phase == phase for slot in self.items.values()):
				worker = threading.Thread(target=self._run, args=(phase,), daemon=True)
				self.workers[phase] = worker
				worker.start()

	def _run(self, phase):
		while True:
			slot = next((s for s in self.items.values() if s.phase == phase), None)
			if slot is None:
				return
			source, ident, _tag = slot.key
			try:
				if phase == "disk":
					slot.attempts += 1
					slot.path = ecrane.caleMic(source, ident)
					if not slot.path and source == "comunitate":
						slot.phase = "network"
						continue
				else:
					slot.path = ecrane.previzualizareComunitate(ident).get("path")
				if slot.path:
					slot.phase = "ready"
				else:
					slot.failed()
			except Exception:
				slot.failed()


class HdsEcranPornire(Screen):
	"""Ecranul de pornire: galeria gata făcută și pozele proprii, în rânduri și coloane."""

	FILA_TOATE = "toate"
	FILA_ADAUGA = "adauga"
	ALEGERE_CLASAMENT = object()

	def __init__(self, session):
		Screen.__init__(self, session)
		self.skin = _skinEcranPornire()
		self.setTitle(_("Ecran de pornire"))
		self.file = []                  # [{"id", "nume"}], cu „Toate” la inceput si „Adaugă o poză” la urma
		self.ecrane = []                # toate ecranele, din galerie si proprii
		self._ordine = "implicit"
		self._contributor = None
		self._contributori = []
		self._clasament_contributori = []
		self._nota_contributori = ""
		self.activ = None               # {"sursa", "id"} sau None
		self.proprii = 0                # cate poze proprii are omul
		self.sterse = 0                 # cate ecrane din galerie a sters omul
		self.fila = 0                   # fila aleasa
		self.cursor = 0                 # ecranul ales in grupa (index in self._inGrupa())
		self.sus = 0                    # primul rand aratat
		self.zona = "grila"             # „file” sau „grila”
		self._inchis = False
		self._lucreaza = False
		self._lucrare = 0               # numarul lucrarii in curs (punere sau conversie)
		self._pornitLa = 0.0
		self._rezultat = None           # (lucrare, raspuns)
		self._laPozaNoua = None
		self._window = _ThumbnailWindow()
		self._pending = False
		self._decodeaza = None
		self._poze = {}
		self._cells = {}
		self._decodeKeys = []
		self._tabs = None
		self._group = None
		self._rezolutie = "1920x1080" if _ecran()[0] >= 1920 else "1280x720"
		self._nota_comunitate = ""
		self._comunitate_online = False
		self._comunitate_lucru = False
		self._comunitate_rezultat = None
		self._comunitate_lista_asteapta = False

		for k in range(MAX_FILE):
			self["fila%d" % k] = Label("")
			self["text_fila%d" % k] = Label("")
		self["chenar"] = Label("")
		for k in range(CASUTE):
			self["fundal%d" % k] = Label("")
			self["poza%d" % k] = Pixmap()
			self["fara%d" % k] = Label("")
			self["nume%d" % k] = Label("")
			self["credit%d" % k] = Label("")
			self["numere%d" % k] = Label("")
			self["pus%d" % k] = Label(_("pus acum"))
		self["explicatie"] = Label("")
		self["stare"] = Label("")
		self["pagina"] = Label("")
		self["site"] = Label(_("Aprecierile se dau pe site, cu contul: %s") %
			"https://stb.hdsatelit.com/sigle-de-pornire/")
		for nume in ("rosu", "verde", "galben", "albastru"):
			self["tasta_%s" % nume] = Label("")
		self["buton_rosu"] = Label(_("Închide"))
		self["buton_verde"] = Label(_("Pune ecranul"))
		self["buton_galben"] = Label(_("Ordine: implicită"))
		self["buton_albastru"] = Label(_("Contributor: %s") % _("Toți"))

		self["actiuni"] = ActionMap(
			["OkCancelActions", "ColorActions", "DirectionActions", "MenuActions"], {
				"ok": self.apasaOk,
				"cancel": self.inchide,
				"red": self.inchide,
				"green": self.pune,
				"yellow": self.schimbaOrdinea,
				"blue": self.alegeContributor,
				"menu": self.meniulEcranului,
				"up": self.sus_,
				"down": self.jos,
				"left": self.stanga,
				"right": self.dreapta,
				"upRepeated": self.sus_,
				"downRepeated": self.jos,
				"leftRepeated": self.stanga,
				"rightRepeated": self.dreapta,
			}, -1)

		self.incarcator = ePicLoad()
		try:
			self.incarcator.PictureData.get().append(self._pozaGata)
		except AttributeError:
			self._legatura_poza = self.incarcator.PictureData.connect(self._pozaGata)

		self._ceas = eTimer()
		try:
			self._ceas.callback.append(self._bate)
		except AttributeError:
			self._ceas_conn = self._ceas.timeout.connect(self._bate)

		self.onLayoutFinish.append(self._porneste)
		self.onClose.append(self._laInchidere)
		self._ceas_comunitate = eTimer()
		try:
			self._ceas_comunitate.callback.append(self._bateComunitate)
		except AttributeError:
			self._comunitate_conn = self._ceas_comunitate.timeout.connect(self._bateComunitate)

	# ------------------------------------------------------------------ viata ecranului

	def _laInchidere(self):
		# firul de conversie sau o poza decodata pot veni dupa inchidere; steagul le face inofensive
		self._inchis = True
		self._ceas.stop()
		self._ceas_comunitate.stop()
		self._window.move([])
		self._poze.clear()
		self._cells.clear()

	def _porneste(self):
		self.c = dict((k, _culoare(k)) for k in CULORI)
		try:
			marime = self["poza0"].instance.size()
			# latime, inaltime, aspectul (doua numere), memorie, felul redimensionarii, fundal
			self.incarcator.setPara((marime.width(), marime.height(), 1, 1, False, 1, "#00000000"))
		except Exception as e:
			print("[HdsEcranPornire] nu pot pregati pozele mici: %s" % e)
		self._potrivesteInsignele()
		self._reciteste(primaData=True)
		self._cereListaComunitate()
		self._ceas_comunitate.start(50, False)

	def _cereListaComunitate(self):
		self._comunitate_lista_asteapta = True
		if not self._comunitate_lucru:
			self._incepeListaComunitate()

	def _incepeListaComunitate(self):
		self._comunitate_lista_asteapta = False
		self._comunitate_lucru = True
		contributor = self._contributor
		# siglele private ale omului: dovada receptorului se citeste aici, pe firul interfetei; reteaua pe fir
		privat = ecrane.contextPrivat()
		def citeste():
			try:
				d = ecrane.lista(comunitate=True, rezolutie=self._rezolutie, contributor=contributor, privat=privat)
			except Exception:
				d = None
			self._comunitate_rezultat = (contributor, d)
		fir = threading.Thread(target=citeste)
		fir.daemon = True
		fir.start()

	def _bateComunitate(self):
		"""Numai acest ceas aduce rezultatele retelei in widgeturi."""
		if self._inchis or self._lucreaza:
			return
		if self._comunitate_rezultat is not None:
			contributor, date = self._comunitate_rezultat
			self._comunitate_rezultat = None
			self._comunitate_lucru = False
			if contributor == self._contributor:
				if not isinstance(date, dict):
					date = ecrane.lista(rezolutie=self._rezolutie, contributor=self._contributor)
					date["clasament_contributori"] = []
					date["nota_contributori"] = _("Clasamentul contributorilor apare când există rețea.")
				self._reciteste(date=date)
		if self._comunitate_lista_asteapta and not self._comunitate_lucru:
			self._incepeListaComunitate()
		if self._pending:
			self._window.pump()
			self._urmatoareaPoza()
			self._pending = any(slot.phase in ("disk", "network") or
				(key in self._decodeKeys and key not in self._poze and slot.phase != "unavailable")
				for key, slot in self._window.items.items())

	def _potrivesteInsignele(self):
		"""Insigna „pus acum” cat textul ei, plus cate o margine (textul e acelasi pe toate casutele)."""
		try:
			w = self["pus0"].instance
			lat = w.calculateSize().width()
			f = self.instance.size().width() / 1800.0
			nou = min(int(340 * f), max(int(90 * f), lat + int(32 * f)))
			if nou >= w.size().width():
				return            # latimea din skin ajunge deja
			for k in range(CASUTE):
				i = self["pus%d" % k].instance
				i.resize(eSize(nou, i.size().height()))
		except Exception as e:
			print("[HdsEcranPornire] insigna: %s" % e)

	# ------------------------------------------------------------------ datele

	def _reciteste(self, primaData=False, date=None):
		"""Reia totul de la modul: galeria, pozele proprii si care ecran e pus acum."""
		self._contributor = getattr(self, "_contributor", None)
		try:
			d = date if isinstance(date, dict) else ecrane.lista(
				rezolutie=self._rezolutie, contributor=self._contributor)
		except Exception as e:
			print("[HdsEcranPornire] nu pot citi lista: %s" % e)
			d = {"grupe": [], "ecrane": [], "proprii": [], "activ": None, "poate_converti": False}
		self._group = self._tabs = None
		self.activ = d.get("activ")
		self.proprii = len(d.get("proprii") or [])
		self.sterse = int(d.get("sterse") or 0)
		self.ecrane = d.get("lista",
			list(d.get("ecrane") or []) + list(d.get("proprii") or []))
		self._nota_comunitate = d.get("nota_comunitate", "")
		self._comunitate_online = d.get("comunitate_online", False)
		self._contributori = list(d.get("contributori") or [])
		self._clasament_contributori = list(d.get("clasament_contributori") or [])[:10]
		self._nota_contributori = d.get("nota_contributori") or ""
		if self._contributor is not None and not any(c.get("id") == self._contributor for c in self._contributori):
			self._contributor = None
			self._comunitate_lista_asteapta = True
		elif date is None and self._contributor is not None and not self._comunitate_online:
			self._comunitate_lista_asteapta = True
		self._arataContributor()
		fila_de_dinainte = self.file[self.fila]["id"] if self.file and 0 <= self.fila < len(self.file) else None
		self.file = [{"id": self.FILA_TOATE, "nume": _("Toate")}]
		self.file += [g for g in (d.get("grupe") or []) if g.get("id") != self.FILA_TOATE][:MAX_FILE - 2]
		self.file.append({"id": self.FILA_ADAUGA, "nume": _("Adaugă o poză")})
		if primaData:
			self._laEcranulPus()
		else:
			ids = [f["id"] for f in self.file]
			self.fila = ids.index(fila_de_dinainte) if fila_de_dinainte in ids else 0
			self.cursor = min(self.cursor, max(0, len(self._inGrupa()) - 1))
			self.sus = min(self.sus, max(0, (len(self._inGrupa()) - 1) // COLOANE - RANDURI + 1))
		if not self.ecrane:
			self["stare"].setText(_("Galeria de ecrane nu este instalată pe acest receptor. Poți folosi o poză proprie."))
		self._deseneaza()

	def _laEcranulPus(self):
		"""La deschidere: fila grupei ecranului pus acum si chenarul pe el (altfel prima grupa, primul ecran)."""
		self.fila, self.cursor, self.zona = 0, 0, "grila"
		if self.activ:
			for i, e in enumerate(self.ecrane):
				if self._estePus(e):
					self.cursor = i
					break
		if not self._inGrupa():
			self.zona = "file"
		self.sus = max(0, self.cursor // COLOANE - RANDURI + 1)

	def _filaAleasa(self):
		return self.file[self.fila] if 0 <= self.fila < len(self.file) else None

	def _peFilaAdauga(self):
		fila = self._filaAleasa()
		return fila is not None and fila["id"] == self.FILA_ADAUGA

	def _inGrupa(self):
		f = self._filaAleasa()
		if f is None or f["id"] == self.FILA_ADAUGA:
			return []
		group = (f["id"], self._ordine, self._contributor)
		if group == self._group:
			return self._ordered
		if f["id"] == self.FILA_TOATE:
			lista = self.ecrane
		else:
			lista = [e for e in self.ecrane if e.get("grup") == f["id"]]
		self._ordered = ecrane.ordoneaza(lista, self._ordine, self._contributor)
		self._group = group
		return self._ordered

	def _arataContributor(self):
		if "buton_albastru" not in self:
			return
		nume = next((c.get("nume") for c in self._contributori if c.get("id") == self._contributor), None)
		self["buton_albastru"].setText(_("Contributor: %s") % (nume or _("Toți")))

	def alegeContributor(self):
		if self._lucreaza:
			return
		alegeri = [(_("Toți"), None)]
		alegeri += [(_("%(nume)s (%(sigle)d)") % c, c["id"]) for c in self._contributori]
		if self._clasament_contributori:
			alegeri.append((_("Clasamentul contributorilor"), self.ALEGERE_CLASAMENT))
		ales = next((i for i, c in enumerate(alegeri) if c[1] == self._contributor), 0)
		text = _("Contributor")
		if self._nota_contributori:
			text += "\n" + self._nota_contributori
		self.session.openWithCallback(self._contributorAles, ChoiceBox, title=text, list=alegeri, selection=ales)

	def _contributorAles(self, rezultat):
		if self._inchis or not rezultat:
			return
		if rezultat[1] is self.ALEGERE_CLASAMENT:
			self.session.openWithCallback(self._dinClasament, HdsClasamentContributori,
				self._clasament_contributori, self._nota_contributori)
		else:
			self._schimbaContributor(rezultat[1])

	def _dinClasament(self, contributor):
		if not self._inchis and contributor is not None:
			self._schimbaContributor(contributor)

	def _schimbaContributor(self, contributor):
		self._contributor = contributor
		self.fila, self.cursor, self.sus, self.zona = 0, 0, 0, "grila"
		self._reciteste()
		self._cereListaComunitate()

	def schimbaOrdinea(self):
		if self._lucreaza:
			return
		ales = self._ecranAles()
		ordini = ("implicit", "likes", "downloads")
		self._ordine = ordini[(ordini.index(self._ordine) + 1) % len(ordini)]
		texte = {"implicit": _("Ordine: implicită"),
			"likes": _("Ordine: cele mai apreciate"),
			"downloads": _("Ordine: cele mai descărcate")}
		self["buton_galben"].setText(texte[self._ordine])
		lista = self._inGrupa()
		self.cursor = next((i for i, e in enumerate(lista) if ales and
			e["sursa"] == ales["sursa"] and e["id"] == ales["id"]), 0)
		self.sus = max(0, self.cursor // COLOANE - RANDURI + 1)
		self._deseneaza()

	def _ecranAles(self):
		lista = self._inGrupa()
		if self.zona != "grila" or not (0 <= self.cursor < len(lista)):
			return None
		return lista[self.cursor]

	def _estePus(self, e):
		return bool(self.activ) and self.activ.get("sursa") == e.get("sursa") and self.activ.get("id") == e.get("id")

	# ------------------------------------------------------------------ desenul

	def _deseneaza(self):
		if self._inchis:
			return
		self._deseneazaFile()
		self._deseneazaGrila()
		self._deseneazaStare()

	def _latimiFile(self, latime, f):
		"""Latimea fiecarei file: textul masurat (calculateSize pe eticheta lui) plus marginile; daca nu incap toate,
		marginile se strang intai, apoi filele se micsoreaza pe masura."""
		gol = max(6, int(12 * f))
		loc = latime - 2 * int(24 * f) - gol * (len(self.file) - 1)
		texte = []
		for k, fila in enumerate(self.file):
			w = self["text_fila%d" % k]
			w.setText(fila["nume"])
			try:
				texte.append(w.instance.calculateSize().width())
			except Exception:
				texte.append(int(len(fila["nume"]) * 14.5 * f))
		for margine in (int(44 * f), int(28 * f), int(16 * f)):
			latimi = [t + margine for t in texte]
			if sum(latimi) <= loc:
				return latimi, gol
		return [max(int(60 * f), w * loc // max(1, sum(latimi))) for w in latimi], gol

	def _deseneazaFile(self):
		"""Filele pe un rand, latimea fiecareia dupa nume; cea aleasa colorata, cea cu cursorul si mai deschisa."""
		try:
			latime = self.instance.size().width()
			f = latime / 1800.0
		except Exception:
			latime, f = 1800, 1.0
		tabs = (self.fila, self.zona, latime)
		if self._tabs == tabs:
			return
		self._tabs = tabs
		latimi, gol = self._latimiFile(latime, f)
		x = int(24 * f)
		for k in range(MAX_FILE):
			fundal, text = self["fila%d" % k], self["text_fila%d" % k]
			if k >= len(self.file):
				fundal.hide()
				text.hide()
				continue
			try:
				for w in (fundal, text):
					w.instance.move(ePoint(x, w.instance.position().y()))
					w.instance.resize(eSize(latimi[k], w.instance.size().height()))
				if k == self.fila and self.zona == "file":
					culoare, scris = self.c["fila_cursor"], self.c["text_cursor"]
				elif k == self.fila:
					culoare, scris = self.c["fila_aleasa"], self.c["text"]
				else:
					culoare, scris = self.c["fila"], self.c["text"]
				fundal.instance.setBackgroundColor(culoare)
				fundal.instance.invalidate()
				text.instance.setForegroundColor(scris)
				text.instance.invalidate()
			except Exception as e:
				print("[HdsEcranPornire] fila %d: %s" % (k, e))
			fundal.show()
			text.show()
			x += latimi[k] + gol

	def _deseneazaGrila(self):
		lista = self._inGrupa()
		first = self.sus * COLOANE
		entries = lista[first:first + 2 * CASUTE]
		self._window.move(entries)
		self._pending = bool(self._window.items)
		self._cells = {self._window.key(e): k for k, e in enumerate(entries[:CASUTE])}
		self._decodeKeys = [self._window.key(e) for e in entries[:MAX_POZE_TINUTE]]
		self._poze = {key: ptr for key, ptr in self._poze.items() if key in self._decodeKeys}
		if self._peFilaAdauga():
			self["explicatie"].setText(self._textAdauga())
			self["explicatie"].show()
		else:
			self["explicatie"].hide()
		for k in range(CASUTE):
			i = self.sus * COLOANE + k
			if i >= len(lista):
				self._clearTile(k)
				for nume in ("fundal", "poza", "fara", "nume", "pus", "credit", "numere"):
					self["%s%d" % (nume, k)].hide()
				continue
			e = lista[i]
			self["fundal%d" % k].show()
			self["nume%d" % k].setText(e.get("nume") or e.get("id"))
			self["nume%d" % k].show()
			if e.get("privata"):
				self["credit%d" % k].setText(_("Privată | %s") % ecrane.motivPrivat(e))
				self["credit%d" % k].show()
			elif e.get("grup") == "comunitate":
				self["credit%d" % k].setText(_("Din comunitate | Autor: %s") % e.get("autor", ""))
				self["credit%d" % k].show()
			else:
				self["credit%d" % k].hide()
			numere = ecrane.etichetaNumere(e)
			self["numere%d" % k].setText(numere)
			if numere:
				self["numere%d" % k].show()
			else:
				self["numere%d" % k].hide()
			if self._estePus(e):
				self["pus%d" % k].show()
			else:
				self["pus%d" % k].hide()
			key = self._window.key(e)
			if key in self._poze:
				self._punePoza(k, self._poze[key])
			else:
				self._clearTile(k)
				slot = self._window.items.get(key)
				missing = slot is None or slot.phase == "unavailable"
				self["fara%d" % k].setText(_("fără previzualizare") if missing else "")
				self["fara%d" % k].show()
		self._mutaChenarul()

	def _clearTile(self, k):
		tile = self["poza%d" % k]
		tile.hide()
		tile.instance.setPixmap(None)

	def _mutaChenarul(self):
		lista = self._inGrupa()
		k = self.cursor - self.sus * COLOANE
		if self.zona != "grila" or not lista or not (0 <= k < CASUTE):
			self["chenar"].hide()
			return
		try:
			fundal = self["fundal%d" % k].instance
			b = max(3, int(6 * self.instance.size().width() / 1800.0))
			# Dimensiunea reala include corectiile temei si ale marimii textului.
			self["chenar"].instance.resize(eSize(fundal.size().width() + 2 * b, fundal.size().height() + 2 * b))
			self["chenar"].instance.move(ePoint(fundal.position().x() - b, fundal.position().y() - b))
		except Exception as e:
			print("[HdsEcranPornire] chenarul: %s" % e)
		self["chenar"].show()

	def _deseneazaStare(self):
		lista = self._inGrupa()
		if self._peFilaAdauga():
			text = ""                   # explicatia mare de deasupra spune tot, cu „OK: alegi poza de pe stick.”
		elif self.zona == "file":
			text = _("Stânga și Dreapta schimbă grupa. Jos intri la ecrane.")
		else:
			e = self._ecranAles()
			if e is None:
				text = _("Nu este niciun ecran în această grupă.")
			elif self._estePus(e):
				text = _("„%s” este pus acum.") % e.get("nume")
			elif e.get("sursa") == "comunitate":
				text = e["eticheta"]
			elif e.get("sursa") == "propriu":
				text = _("OK: pui sau ștergi poza ta „%s”.") % e.get("nume")
			elif e.get("se_sterge"):
				text = _("OK: pui ecranul „%s” sau îl ștergi din galerie.") % e.get("nume")
			else:
				text = _("OK pune ecranul „%s”. Se vede la următoarea pornire.") % e.get("nume")
		if not self._lucreaza:
			if self._nota_comunitate:
				text += "\n" + self._nota_comunitate
			self["stare"].setText(text)
		if lista and len(lista) > CASUTE:
			ultim = min(len(lista), (self.sus + RANDURI) * COLOANE)
			self["pagina"].setText(_("%(de)d-%(pana)d din %(tot)d") % {
				"de": self.sus * COLOANE + 1, "pana": ultim, "tot": len(lista)})
		elif lista:
			self["pagina"].setText(_("Ecrane: %d") % len(lista))
		else:
			self["pagina"].setText("")

	def _textAdauga(self):
		"""Explicatia mare de pe fila „Adaugă o poză”, in locul grilei."""
		if not ecrane.pregatitDeConversie():
			return _("Deocamdată nu se poate: receptorul nu are unealta care face un ecran de pornire dintr-o poză.")
		randuri = [
			_("Pune o poză a ta ca ecran de pornire."),
			_("Poza stă pe stick: JPG sau PNG, de cel mult %s. Receptorul o aduce la 1920x1080, fără deformare.")
				% _marimeText(ecrane.MAX_POZA),
		]
		if self.proprii >= ecrane.MAX_PROPRII:
			randuri.append(_("Ai deja %d ecrane proprii. Șterge unul înainte de a pune altul.") % ecrane.MAX_PROPRII)
		else:
			randuri.append(_("Poți avea cel mult %(cate)d poze proprii; acum ai %(ai)d.") % {
				"cate": ecrane.MAX_PROPRII, "ai": self.proprii})
			randuri.append(_("OK: alegi poza de pe stick."))
		return "\n\n".join(randuri)

	# ------------------------------------------------------------------ pozele mici

	def _urmatoareaPoza(self):
		if self._decodeaza is not None or self._inchis:
			return
		for key in self._decodeKeys:
			slot = self._window.items.get(key)
			if slot is None or key in self._poze:
				continue
			if slot.phase == "failed" and slot.attempts >= 2:
				slot.phase = "unavailable"
				if key in self._cells:
					self["fara%d" % self._cells[key]].setText(_("fără previzualizare"))
			if slot.phase != "ready":
				continue
			self._decodeaza = slot
			try:
				if self.incarcator.startDecode(slot.path) == 0:
					return
			except Exception as error:
				print("[HdsEcranPornire] %s" % error)
			self._decodeaza = None
			slot.failed()

	def _pozaGata(self, info=""):
		if self._inchis:
			return
		slot, self._decodeaza = self._decodeaza, None
		try:
			ptr = self.incarcator.getData()
		except Exception:
			ptr = None
		if slot is not None and self._window.items.get(slot.key) is slot:
			if ptr is None:
				slot.failed()
			elif slot.key in self._decodeKeys:
				self._poze[slot.key] = ptr
				if slot.key in self._cells:
					self._punePoza(self._cells[slot.key], ptr)
		self._urmatoareaPoza()

	def _punePoza(self, k, ptr):
		self["fara%d" % k].hide()
		self["poza%d" % k].instance.setPixmap(ptr.__deref__())
		self["poza%d" % k].show()

	# ------------------------------------------------------------------ taste

	def _dupaMutare(self, redeseneazaGrila=False):
		lista = self._inGrupa()
		if lista:
			self.cursor = max(0, min(self.cursor, len(lista) - 1))
			rand = self.cursor // COLOANE
			sus = self.sus
			if rand < self.sus:
				self.sus = rand
			elif rand >= self.sus + RANDURI:
				self.sus = rand - RANDURI + 1
			redeseneazaGrila = redeseneazaGrila or sus != self.sus
		if redeseneazaGrila:
			self._deseneazaGrila()
		else:
			self._mutaChenarul()
		self._deseneazaFile()
		self._deseneazaStare()

	def _schimbaFila(self, pas):
		if not self.file:
			return
		self.fila = (self.fila + pas) % len(self.file)
		self.cursor, self.sus = 0, 0
		self._dupaMutare(redeseneazaGrila=True)

	def sus_(self):
		if self.zona == "grila":
			if self.cursor >= COLOANE:
				self.cursor -= COLOANE
				self._dupaMutare()
			else:
				self.zona = "file"
				self._dupaMutare()

	def jos(self):
		lista = self._inGrupa()
		if self.zona == "file":
			if lista:
				self.zona = "grila"
				self.cursor = min(self.cursor, len(lista) - 1)
				self._dupaMutare()
		elif self.cursor + COLOANE < len(lista):
			self.cursor += COLOANE
			self._dupaMutare()
		elif self.cursor // COLOANE < (len(lista) - 1) // COLOANE:
			self.cursor = len(lista) - 1         # randul de jos e mai scurt: ultimul ecran
			self._dupaMutare()

	def stanga(self):
		if self.zona == "file":
			self._schimbaFila(-1)
		elif self.cursor > 0:
			self.cursor -= 1
			self._dupaMutare()

	def dreapta(self):
		if self.zona == "file":
			self._schimbaFila(1)
		elif self.cursor + 1 < len(self._inGrupa()):
			self.cursor += 1
			self._dupaMutare()

	def apasaOk(self):
		if self._peFilaAdauga():
			self.pozaMea()
		elif self.zona == "file":
			self.jos()
		else:
			e = self._ecranAles()
			if e and e.get("sursa") == "comunitate":
				self.pune()
			else:
				self.meniulEcranului()

	def inchide(self):
		if self._lucreaza:
			return                      # cat timp se face ecranul din poza, nu se inchide pe la spate
		self.close()

	# ------------------------------------------------------------------ ce se poate face cu un ecran

	def _alegeriPentru(self, e):
		alegeri = []
		if not self._estePus(e):
			alegeri.append((_("Pune acest ecran"), "pune"))
		if e.get("se_sterge"):
			if e.get("sursa") == "propriu":
				alegeri.append((_("Șterge poza"), "sterge"))
			else:
				alegeri.append((_("Șterge din galerie"), "sterge"))
		if self.sterse and e.get("sursa") == "galerie":
			alegeri.append((_("Pune la loc ecranele șterse (%d)") % self.sterse, "laloc"))
		if alegeri:
			alegeri.append((_("Înapoi"), "inapoi"))
		return alegeri

	def meniulEcranului(self):
		"""Actiunile ecranului ales si revenirea la ecranul din fabrica, disponibila si pe o grupa goala."""
		if self._lucreaza:
			return
		e = self._ecranAles()
		alegeri = self._alegeriPentru(e) if e is not None else []
		if alegeri and alegeri[-1][1] == "inapoi":
			alegeri.pop()
		from Components import HdsSiglaAnimata
		animata = HdsSiglaAnimata.stare()
		alegeri.append((_("Sigla animată la pornire") + ": " + (_("Da") if animata["activa"] else _("Nu")), "animata"))
		alegeri += [(_("Ecranul din fabrică"), "fabrica"), (_("Înapoi"), "inapoi")]
		if e is None:
			titlu = _("Ecran de pornire")
		elif e.get("sursa") == "propriu":
			titlu = _("Poza ta „%s”") % e.get("nume")
		else:
			titlu = _("Ecranul „%s”") % e.get("nume")
		self.session.openWithCallback(lambda r: self._alegereFacuta(e, r), HdsMeniuEcranPornire, titlu, alegeri)

	def _alegereFacuta(self, e, rezultat):
		if self._inchis or not rezultat:
			return
		if rezultat[1] == "animata":
			from Components import HdsSiglaAnimata
			stare = HdsSiglaAnimata.stare()
			self.session.openWithCallback(self._animataAleasa, ChoiceBox,
				title=_("Sigla animată la pornire"),
				list=[(_("Da"), True), (_("Nu"), False)], selection=0 if stare["activa"] else 1)
		elif rezultat[1] == "fabrica":
			self.dinFabrica()
		elif rezultat[1] == "pune":
			self._puneInFir(e["sursa"], e["id"])
		elif rezultat[1] == "sterge":
			self._intreabaStergere(e)
		elif rezultat[1] == "laloc":
			self._spune(ecrane.laLoc())

	def _animataAleasa(self, rezultat):
		if self._inchis or not rezultat:
			return
		from Components import HdsSiglaAnimata
		try:
			stare = HdsSiglaAnimata.seteaza(rezultat[1])
			self._spune((True, stare["message"]))
		except OSError:
			self._spune((False, _("Nu s-a putut salva alegerea.")))

	def _intreabaStergere(self, e):
		if e.get("sursa") == "propriu":
			intrebare = _("Ștergi ecranul „%s”?") % e["nume"]
		else:
			intrebare = _("Ștergi „%s” din galerie? Îl aduci înapoi cu „Pune la loc ecranele șterse”.") % e["nume"]
		self.session.openWithCallback(
			lambda da: self._stergeConfirmat(e, da), MessageBox, intrebare, MessageBox.TYPE_YESNO, default=False)

	def _stergeConfirmat(self, e, da):
		if not da or self._inchis:
			return
		self._spune(ecrane.sterge(e["id"], e.get("sursa")))

	def _spune(self, rezultat):
		"""Arata ce a iesit si reia listele, ca „pus acum” sa fie adevarat."""
		reusit, mesaj = rezultat
		self._reciteste()
		self["stare"].setText(mesaj)
		self.session.open(MessageBox, mesaj,
			MessageBox.TYPE_INFO if reusit else MessageBox.TYPE_ERROR, timeout=8)

	# ------------------------------------------------------------------ punerea ecranului

	def pune(self):
		if self._lucreaza:
			return
		e = self._ecranAles()
		if e is None:
			return
		self._puneInFir(e["sursa"], e["id"])

	def dinFabrica(self):
		if self._lucreaza:
			return
		try:
			implicit = ecrane.implicit()
		except Exception:
			implicit = ecrane.IMPLICIT
		self._puneInFir("galerie", implicit)

	def _incepeLucrul(self, text, pas_ms):
		self._lucreaza = True
		self._lucrare += 1
		self._pornitLa = time.time()
		self._rezultat = None
		self["stare"].setText(text)
		self._ceas.start(pas_ms, False)
		return self._lucrare

	def _puneInFir(self, sursa, id_ecran):
		"""Punerea (HdsEcranePornire.aplica: temporar, verificare, os.replace) pe un fir separat, ca web-ul: firul
		enigma2 nu asteapta dupa memoria flash. Numai scrie fisierul: nu reporneste interfata, nu atinge showiframe;
		ecranul se vede la urmatoarea pornire. Rezultatul il arata _bate, pe firul enigma2."""
		mesaj = _("Se descarcă și se pune sigla. Așteaptă câteva clipe...") \
			if sursa == "comunitate" or (sursa == "galerie" and ecrane.caleEcran(sursa, id_ecran) is None) \
			else _("Se pune ecranul...")
		lucrare = self._incepeLucrul(mesaj, 100)
		fir = threading.Thread(target=self._firPunere, args=(lucrare, sursa, id_ecran))
		fir.daemon = True
		fir.start()

	def _firPunere(self, lucrare, sursa, id_ecran):
		"""Firul punerii. Nimic de aici nu atinge un widget."""
		try:
			bun, mesaj = ecrane.aplica(sursa, id_ecran, self._rezolutie)
			raspuns = {"result": bool(bun), "message": mesaj}
		except Exception as e:          # nimic nu are voie sa scape dintr-un fir
			raspuns = {"result": False, "message": _("Nu am putut pune ecranul: %s") % e}
		self._rezultat = (lucrare, raspuns)

	# ------------------------------------------------------------------ poza utilizatorului

	def pozaMea(self):
		if self._lucreaza:
			return
		if not ecrane.pregatitDeConversie():
			self.session.open(MessageBox, self._textAdauga(), MessageBox.TYPE_INFO, timeout=10)
			return
		if self.proprii >= ecrane.MAX_PROPRII:
			self.session.open(MessageBox, _("Ai deja %d ecrane proprii. Șterge unul înainte de a pune altul.")
				% ecrane.MAX_PROPRII, MessageBox.TYPE_INFO, timeout=10)
			return
		self.session.openWithCallback(self._pozaAleasa, HdsAlegePoza)

	def _pozaAleasa(self, cale=None):
		if not cale or self._inchis:
			return
		try:
			marime = os.path.getsize(cale)
		except OSError as e:
			self["stare"].setText(_("Poza nu a putut fi citită: %s") % e)
			return
		if marime > ecrane.MAX_POZA:
			self.session.open(MessageBox, _("Poza este prea mare (%(are)s). Receptorul primește cel "
				"mult %(cat)s.") % {"are": _marimeText(marime), "cat": _marimeText(ecrane.MAX_POZA)},
				MessageBox.TYPE_ERROR, timeout=10)
			return
		lucrare = self._incepeLucrul(_("Se face ecranul de pornire din poza aleasă. Durează puțin."), 300)
		fir = threading.Thread(target=self._firPoza, args=(lucrare, cale))
		fir.daemon = True
		fir.start()

	def _firPoza(self, lucrare, cale):
		"""Firul care face treaba grea. Nimic de aici nu atinge un widget."""
		try:
			with open(cale, "rb") as f:
				octeti = f.read(ecrane.MAX_POZA + 1)
			if len(octeti) > ecrane.MAX_POZA:
				raspuns = {"result": False, "message": _("Poza este prea mare.")}
			else:
				# acelasi drum ca poza urcata din interfata web: verificare dupa continut, scriere in dosarul
				# ecranelor proprii, conversie, abia apoi punerea ecranului
				raspuns = ecrane.primestePoza(octeti, os.path.basename(cale), aplica_acum=True)
		except Exception as e:          # nimic nu are voie sa scape dintr-un fir
			raspuns = {"result": False, "message": _("Ecranul nu a putut fi făcut: %s") % e}
		raspuns["poza_noua"] = bool(raspuns.get("result") and raspuns.get("id"))
		self._rezultat = (lucrare, raspuns)

	def _bate(self):
		"""Singurul loc care atinge widgeturile cat lucreaza firul: firul enigma2."""
		if self._inchis:
			return
		rezultat = self._rezultat
		if rezultat is None or rezultat[0] != self._lucrare:
			if time.time() - self._pornitLa > TERMEN_LUCRU_S:
				# firul nu s-a intors (un stick care nu mai raspunde, un codor agatat): ecranul se elibereaza, iar
				# raspunsul lui tarziu (alta lucrare) nu mai e luat in seama
				self._ceas.stop()
				self._lucreaza = False
				self._lucrare += 1
				self._reciteste()
				mesaj = _("Receptorul nu a terminat în %d de secunde. Poți închide ecranul; ce a reușit se vede "
					"când îl deschizi din nou.") % TERMEN_LUCRU_S
				self["stare"].setText(mesaj)
				self.session.open(MessageBox, mesaj, MessageBox.TYPE_ERROR, timeout=10)
			return
		self._ceas.stop()
		self._lucreaza = False
		self._rezultat = None
		_lucrare, raspuns = rezultat
		reusit = bool(raspuns.get("pus", raspuns.get("result")))
		if raspuns.get("poza_noua"):
			nou = raspuns.get("id")
			self._contributor = None
			# dupa o poza noua: fila „Pozele mele”, chenarul pe ea
			self._reciteste()
			for k, f in enumerate(self.file):
				if f["id"] == "proprii":
					self.fila, self.zona, self.sus = k, "grila", 0
					lista = self._inGrupa()
					self.cursor = ([i for i, e in enumerate(lista) if e.get("id") == nou] or [0])[0]
					self._dupaMutare(redeseneazaGrila=True)
					break
			mesaj = raspuns.get("message") or ""
			self["stare"].setText(mesaj)
			self.session.open(MessageBox, mesaj, MessageBox.TYPE_INFO if reusit else MessageBox.TYPE_ERROR, timeout=8)
		else:
			self._spune((reusit, raspuns.get("message") or ""))     # _spune reia singur listele
