# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Optional presentation of IPTV bouquets. Grid, logos and zap are common."""
import os
import time

from enigma import eTimer, eServiceReference, getDesktop
from Components import HdsIptvClasic as C
from Components.ActionMap import ActionMap, NumberActionMap
from Components.Label import Label
from Components.ProgressBar import ProgressBar
from Components.HdsIptvAspect import Desen, progres
from Components.VideoWindow import VideoWindow
from Components.HdsListaCuVideo import ListaCuVideo
from Screens.HdsGhidGrafic import HdsGhidGrafic, HdsGrila, Sigle, G, _font
from Tools.ScaledSkin import scaledSkin


def skinClasic(mini=False):
	"""1080p coordinates, scaled once by scaledSkin, in both skins."""
	fond = "hdsPanelSolid"
	try:
		from skin import getFontScalePercent
		rand = max(64, round(64 * getFontScalePercent() / 100.0))
	except (ImportError, AttributeError):
		rand = 64
	# Full rows even after rounding to 720p. The enlarged text reduces the number, does
	# not let the start of the next row under the colored buttons.
	nr = max(1, 516 // rand)
	inaltimeLista = max(nr * rand, round(nr * round(rand * 2 / 3.0) * 1.5))
	rez = ['<screen name="HdsIptvClasic" position="0,0" size="1920,1080" flags="wfNoBorder" backgroundColor="%s">' %
		("#ff000000" if mini else fond)]
	def w(n, x, y, lat, h, font=28, extra="", unRand=True):
		if n in ("grila", "grupe", "rigla", "redat", "vizionat"):
			if n != "vizionat" and "backgroundColorSelected" not in extra:
				extra += ' backgroundColorSelected="%s"' % ("#ff000000" if mini else fond)
			rez.append('<widget name="%s" position="%d,%d" size="%d,%d" backgroundColor="%s" %s />' % (n, x, y, lat, h, fond, extra))
			return
		rez.append('<widget name="%s" position="%d,%d" size="%d,%d" font="%s;%d" foregroundColor="#00F2F4F8" backgroundColor="%s" noWrap="%d" %s />' %
			(n, x, y, lat, h, _font("Regular"), font, fond, 1 if unRand else 0, extra))
	if mini:
		w("grila", 210, 772, 1500, 248, extra='itemHeight="248" scrollbarMode="showNever" transparent="1" selectionDisabled="1"')
		for n in ("buchet", "emTitlu", "emOra", "emDescriere", "rigla", "taste", "grupe", "eticheta", "data", "ceas", "gol", "key_red", "key_green", "key_yellow", "key_blue"):
			w(n, 1, 1, 1, 1, 8)
	else:
		w("eticheta", 36, 22, 290, 52, 30)
		w("buchet", 350, 22, 940, 52, 32)
		# Date next to the clock, both aligned to the right edge of the preview.
		w("data", 1300, 22, 400, 52, 26, 'halign="right" valign="center"')
		w("ceas", 1720, 22, 160, 52, 30, 'halign="right" valign="center"')
		w("emTitlu", 350, 88, 1018, 52, 34, 'valign="center"')
		w("emOra", 350, 142, 1018, 40, 26, 'valign="center"')
		rez.append('<widget name="progres" position="350,190" size="1018,6" foregroundColor="hdsBrandLight" backgroundColor="hdsTrack" borderWidth="0" />')
		# Full rows, no half-rows: the screen splits the text into pages that change automatically.
		w("emDescriere", 350, 210, 1018, 150, 26, unRand=False)
		rez.append('<eLabel position="1412,88" size="472,269" backgroundColor="hdsTrack" cornerRadius="12" />')
		w("cadruPC", 1416, 92, 464, 261, 26, 'halign="center" valign="center" zPosition="1"')
		w("vizionat", 1416, 92, 464, 261, extra='zPosition="2"')
		# Logo and name of the playing channel, in a semi-transparent band stuck to the bottom edge of the preview.
		w("redat", 1416, 305, 464, 48, extra='itemHeight="48" scrollbarMode="showNever" transparent="1" backgroundColorSelected="#ff000000" zPosition="3"')
		# Twelve full groups even after rounding to 720p (12 x 43): the thirteenth no longer appears cut above
		# the colored buttons. The rest of 6 px to 1080p falls into the top margin of the next row.
		w("grupe", 36, 138, 290, max(12 * 64, round(12 * round(64 * 2 / 3.0) * 1.5)), 27, 'itemHeight="64" scrollbarMode="showNever" selectionDisabled="1"')
		w("rigla", 350, 396, 1530, 40, extra='itemHeight="40" scrollbarMode="showNever"')
		w("grila", 350, 438, 1530, inaltimeLista, extra='itemHeight="%d" scrollbarMode="showNever" selectionDisabled="1"' % rand)
		w("gol", 350, 570, 1530, 64, 30)
		for i, n in enumerate(("key_red", "key_green", "key_yellow", "key_blue")):
			culoare = ("E5484D", "46B06A", "E8B93A", "3D7BE0")[i]
			rez.append('<eLabel position="%d,976" size="12,16" backgroundColor="#00%s" cornerRadius="3" />' % (36 + i * 465, culoare))
			w(n, 64 + i * 465, 962, 422, 44, 24)
		w("taste", 36, 1014, 1844, 42, 23)
		rez.append('<widget name="focus" position="36,92" size="290,40" font="%s;24" noWrap="1" backgroundColor="%s" />' % (_font("Regular"), fond))
	rez.append('</screen>')
	return "\n".join(rez)


class _Grila(HdsGrila):
	def postWidgetCreate(self, instance):
		HdsGrila.postWidgetCreate(self, instance)
		# Native scrolling of long titles in the selected row.
		instance.setSelectionEnable(1)

	def applySkin(self, desktop, parent):
		rez = HdsGrila.applySkin(self, desktop, parent)
		# Skin attribute applies after postWidgetCreate. We keep the scroller,
		# and the selection background is the same as the list's; cards draw it.
		if self.instance is not None:
			self.instance.setSelectionEnable(1)
		return rez


class _Grupe(_Grila):
	def setList(self, nume):
		self.l.setList([(i,) for i in range(len(nume))])

	def moveToIndex(self, i):
		if self.instance is not None:
			self.instance.moveSelectionTo(i)

	def construieste(self, i):
		return self.ecran.randGrupa(i)


class _Redat(_Grila):
	def construieste(self, i):
		return self.ecran.randRedat()


class HdsIptvClasic(ListaCuVideo, HdsGhidGrafic):
	def __init__(self, session, lista, sursa_id=None, mini=False):
		self.listaComuna, self.sursa_id, self.mini = lista, sursa_id, mini
		self.grupeIptv, self.deCitit, self._canaleGrupe = [], [], {}
		self._numereGrupe = {}
		self.grupa = 0
		loc = getattr(lista, "_hdsIptvLoc", ())
		self.felListe = loc[2] if sursa_id is None and len(loc) > 2 and loc[2] in ("buchete", "sateliti", "furnizori", "alfabet") else "buchete"
		self.alfabetCanale, self.originiAlfabet = {}, {}
		self.peGrupe = False
		self.cifre = ""
		self.cautare = ""
		self.grilaVizibila = True
		self.desen = Desen(getDesktop(0).size().width() / 1920.0, _font("Regular"))
		HdsGhidGrafic.__init__(self, session, [])
		self.memorieAcum = G.Memorie(self.epg)
		self.skinName = "HdsIptvClasicMini" if mini else "HdsIptvClasic"
		self.skin = scaledSkin(skinClasic(mini), 1920)
		self.setTitle(_("Canale"))
		self["grila"] = _Grila(self)
		self["grupe"] = _Grupe(self)
		for component in (self["grila"], self["grupe"]):
			for nr in range(5):
				component.l.setFont(nr, self.desen.fontul(nr))
		if not mini:
			size = getDesktop(0).size()
			self["vizionat"] = VideoWindow(decoder=0, fb_width=size.width(), fb_height=size.height())
			self["focus"] = Label("")
			self["progres"] = ProgressBar()
			self["cadruPC"] = Label(_("Previzualizare"))
			self["redat"] = _Redat(self)
			for nr in range(5):
				self["redat"].l.setFont(nr, self.desen.fontul(nr))
		self["eticheta"].setText(_("Canale"))
		for n, text in (("red", "Favorite"), ("green", "Recente"), ("yellow", "Caută"), ("blue", "Emisiunile trecute")):
			self["key_" + n].setText(_(text))
		self["taste"].setText(_("OK Pornește / ecran întreg   EPG Listă / grilă   MENU Mai multe   EXIT Înapoi"))
		self["actions"].setEnabled(False)
		self["iptvActions"] = ActionMap(["HdsGhidGraficActions"], {
			"ok": self.ok, "cancel": self.inchide, "up": self.sus, "down": self.jos,
			"left": self.stanga, "right": self.dreapta, "pageUp": self.paginaSus, "pageDown": self.paginaJos,
			"dayBack": self.ziInapoi, "dayForward": self.ziInainte, "info": self.detalii,
			"red": self.favorite, "green": self.recente, "yellow": self.cauta, "blue": self.arhiva,
			"menu": self.meniu, "epg": self.comutaGrila,
			# guide map is disabled here: "now" (0 in keymap) remains the screen's, like in the guide; the 0
			# remote button takes the digit map first (-3), so in the IPTV list 0 remains a channel number
			"now": self.laAcum,
		}, -2)
		self["numere"] = NumberActionMap(["NumberActions"], dict((str(i), self.numar) for i in range(10)), -3)
		self.ceasCatalog = eTimer()
		self.ceasCatalog.callback.append(self._citesteGrupa)
		self.ceasNumar = eTimer()
		self.ceasNumar.callback.append(self._numarGata)
		self.ceasIcoane = eTimer()
		self.ceasIcoane.callback.append(self._icoane)
		self.ceasDescriere = eTimer()
		self.ceasDescriere.callback.append(self._paginaUrmatoare)
		self.paginiDescriere, self.paginaDescriere, self.liniiDescriere = [""], 0, 1
		self.descriereIntreaga = None
		self.generatieIcoane = -1
		self.ceasIcoane.start(1000, False)
		from Components.config import config
		self.setareEpg = config.usage.hds_lista_culoare_epg
		self.setareEpg.addNotifier(self._culoareEpg)
		self.onClose.append(self._opreste)

	def _culoareEpg(self, element):
		from Components.HdsAspectLista import culoareTitlu
		rgb = culoareTitlu(element)
		self.titluEpg = rgb if rgb >= 0 else 0x00F2F4F8
		self.urmatorEpg = rgb if rgb >= 0 else None
		if self["grila"].instance is not None:
			self["grila"].l.invalidate()

	def laInceput(self):
		if not self.mini:
			self._randuriDescriere()
		HdsGhidGrafic.laInceput(self)
		self.sigle.opreste()
		l = self.desen.px(88 if self.mini else 48)
		self.sigle = Sigle(l, l, self.siglaVenita)
		from Tools.PiconResolver import cauta_sigla_fundal
		self.sigle.cauta = cauta_sigla_fundal
		self.col = int((500 if self.mini else 390) * getDesktop(0).size().width() / 1920.0)
		self.x0 = self.col + 4
		self.lw = self.latime - self.x0
		self["grila"].l.invalidate()
		self["rigla"].l.invalidate()
		if self.mini:
			for n in ("buchet", "emTitlu", "emOra", "emDescriere", "rigla", "taste", "grupe", "gol", "eticheta", "data", "ceas", "key_red", "key_green", "key_yellow", "key_blue"):
				self[n].hide()
		else:
			self["redat"].l.setList([(0,)])
			if os.path.exists("/proc/stb/vmpeg/0/dst_left"):
				self["cadruPC"].hide()
			else:
				self["vizionat"].hide()
		self.deCitit = list(C.grupe(self.listaComuna, self.sursa_id, self.felListe, self._numereGrupe))
		self._primaGrupaInainteDeAfisare()

	def _deschideCatalog(self):
		# Group names come from the small source manifest. Never walk the
		# service database to find the current channel in a different group.
		self._lene = self.felListe == "buchete" and any(g[2] for g in self.deCitit)
		if not self._lene:
			return False
		self.grupeIptv, self.deCitit = self.deCitit, []
		self["grupe"].setList([g[0] for g in self.grupeIptv])
		loc = getattr(self.listaComuna, "_hdsIptvLoc", ())
		root = self.listaComuna.getRoot()
		target = loc[0] if loc else (root.toString() if root else "")
		first = next(i for i, g in enumerate(self.grupeIptv) if g[2])
		self.grupa = next((i for i, g in enumerate(self.grupeIptv) if g[1].toString() == target), first)
		self._alegeGrupa()
		curent = self.session.nav.getCurrentlyPlayingServiceReference()
		ales = loc[1] if len(loc) > 1 else (G.cheie(curent) if curent else None)
		for i, (k, _s) in enumerate(self.randuri):
			if k == ales:
				self._schimbaRand(i)
				break
		return True

	def _primaGrupaInainteDeAfisare(self):
		if self._deschideCatalog():
			return
		# eServiceCenter reads the list from memory. The first group with rows
		# is put into eListbox during layout, not on a clock after PiG appears.
		# The alphabet needs all groups to be able to present the first row.
		while self.deCitit and not self.randuri:
			self._citesteGrupa()
		# Even an empty catalog goes through finalization or waits for the current source.
		self.ceasCatalog.start(10, True)

	def _citesteGrupa(self):
		if getattr(self, "_lene", False):
			if self.cautare and self.deCitit:
				nume, ref, sid = self.deCitit.pop()
				for c in C.canale(ref):
					k = G.cheie(c)
					if k not in self._originiCautare and self.cautare.casefold() in c.getName().casefold():
						self._originiCautare[k] = ref
						self._rezultate.append(c)
				if self.deCitit:
					self.ceasCatalog.start(10, True)
				if not self.deCitit or len(self.deCitit) % 25 == 0:
					self._alegeGrupa()
			return
		if not self.deCitit:
			if not self.grupeIptv:
				from Components import HdsIptvLucru as L
				if self.sursa_id and L.inLucru(self.sursa_id):
					self["emTitlu"].setText(_("Se încarcă..."))
					self.deCitit = list(C.grupe(self.listaComuna, self.sursa_id, self.felListe, self._numereGrupe))
					if not self._deschideCatalog():
						self.ceasCatalog.start(500, True)
					return
				self["emTitlu"].setText(_("Niciun canal găsit"))
			return
		nume, ref, sid = self.deCitit.pop(0)
		canale = C.canale(ref)
		if self.felListe == "alfabet":
			veche = self.grupeIptv[self.grupa][0] if self.grupeIptv else ""
			for c in canale:
				k = G.cheie(c)
				if k in self.originiAlfabet:
					continue
				self.originiAlfabet[k] = (ref, sid)
				litera = (c.getName().strip()[:1] or "#").upper()
				self.alfabetCanale.setdefault(litera, []).append(c)
			if self.deCitit:
				self["emTitlu"].setText(_("Se încarcă..."))
				self.ceasCatalog.start(10, True)
				return
			self._canaleGrupe = {}
			self.grupeIptv = [(l, ref, sid) for l in sorted(self.alfabetCanale)]
			for l, r, _sid in self.grupeIptv:
				self._canaleGrupe[self._cheieGrupa(l, r)] = sorted(self.alfabetCanale[l], key=lambda c: c.getName().casefold())
			self["grupe"].setList([g[0] for g in self.grupeIptv])
			loc = getattr(self.listaComuna, "_hdsIptvLoc", ())
			if not veche and len(loc) > 3 and loc[2] == "alfabet":
				veche = loc[3]
			self.grupa = next((i for i, g in enumerate(self.grupeIptv) if g[0] == veche), 0)
			self._alegeGrupa()
			if len(loc) > 1:
				for i, (k, _s) in enumerate(self.randuri):
					if k == loc[1]:
						self._schimbaRand(i)
						break
			self.ceasCatalog.start(10, True)
			return
		if canale:
			self._canaleGrupe[self._cheieGrupa(nume, ref)] = canale
			self.grupeIptv.append((nume, ref, sid))
			self["grupe"].setList([g[0] for g in self.grupeIptv])
			curent = self.session.nav.getCurrentlyPlayingServiceReference()
			loc = getattr(self.listaComuna, "_hdsIptvLoc", None)
			potrivit = loc and loc[0] == ref.toString()
			contine = curent is not None and any(G.cheie(c) == G.cheie(curent) for c in canale)
			if len(self.grupeIptv) == 1 or potrivit or (not loc and contine):
				self.grupa = len(self.grupeIptv) - 1
				self._alegeGrupa()
				ales = loc[1] if potrivit else G.cheie(curent)
				for i, (k, _s) in enumerate(self.randuri):
					if k == ales:
						self._schimbaRand(i)
						break
		if self.cautare:
			self._alegeGrupa()
		self.ceasCatalog.start(10, True)

	def _cheieGrupa(self, nume, ref):
		return ref.toString() + ("#" + nume if self.felListe == "alfabet" else "")

	def _vedere(self, vedere):
		self.felListe = vedere
		self._rezultate, self._originiCautare = [], {}
		self.alfabetCanale, self.originiAlfabet = {}, {}
		self.grupeIptv, self._canaleGrupe = [], {}
		self.grupa = 0
		self.cautare = ""
		self["grupe"].setList([])
		self.setServices([])
		self.deCitit = list(C.grupe(self.listaComuna, self.sursa_id, self.felListe, self._numereGrupe))
		if not self._deschideCatalog():
			self.ceasCatalog.start(10, True)

	def arataBuchete(self):
		self._vedere("buchete")

	def sateliti(self):
		self._vedere("sateliti")

	def furnizori(self):
		self._vedere("furnizori")

	def alfabet(self):
		self._vedere("alfabet")

	def _alegeGrupa(self):
		if not self.grupeIptv:
			return
		nume, ref, _sid = self.grupeIptv[self.grupa]
		self["grupe"].moveToIndex(self.grupa)
		key = self._cheieGrupa(nume, ref)
		if getattr(self, "_lene", False) and key not in self._canaleGrupe:
			self._canaleGrupe = {key: C.canale(ref)}
		canale = self._canaleGrupe[key]
		if self.cautare and getattr(self, "_lene", False):
			canale = self._rezultate
			nume = _("Caută") + ": " + self.cautare
		elif self.cautare:
			canale, vazute = [], set()
			for randuri in self._canaleGrupe.values():
				for c in randuri:
					k = G.cheie(c)
					if k not in vazute and self.cautare.casefold() in c.getName().casefold():
						vazute.add(k)
						canale.append(c)
			nume = _("Caută") + ": " + self.cautare
		self.setServices(canale, nume)
		self._focus()

	def _focus(self):
		if not self.mini:
			self["focus"].setText(_("Grupe") if self.peGrupe else _("Canale TV"))
		self["grupe"].l.invalidate()
		self._detalii()

	def sus(self):
		if self.peGrupe and self.grupeIptv:
			self.grupa = (self.grupa - 1) % len(self.grupeIptv)
			self._alegeGrupa()
		else:
			HdsGhidGrafic.sus(self)

	def jos(self):
		if self.peGrupe and self.grupeIptv:
			self.grupa = (self.grupa + 1) % len(self.grupeIptv)
			self._alegeGrupa()
		else:
			HdsGhidGrafic.jos(self)

	def stanga(self):
		if self.mini:
			self.comutaGrila()
			return
		if self.t0 <= self.minim and (not self.emisiuneAleasa() or self.emisiuneAleasa()[1] <= int(time.time())):
			self.peGrupe = True
			self._focus()
		else:
			HdsGhidGrafic.stanga(self)

	def dreapta(self):
		if self.mini:
			self.comutaGrila()
			return
		if self.peGrupe:
			self.peGrupe = False
			self._focus()
		else:
			if not self.grilaVizibila:
				self.comutaGrila()
			HdsGhidGrafic.dreapta(self)

	def _zi(self, semn):
		if self.mini:
			self.comutaGrila()
			return
		if not self.grilaVizibila:
			self.comutaGrila()
		HdsGhidGrafic._zi(self, semn)

	def ok(self):
		if self.cifre:
			self._numarGata()
			return
		if self.peGrupe:
			self.peGrupe = False
			self._focus()
			return
		_i, _ref, s = self._randCurent()
		if s is None:
			return
		e = self.emisiuneAleasa()
		if e is not None and e[1] > int(time.time()):
			self.detalii()
			return
		curent = self.session.nav.getCurrentlyPlayingServiceReference()
		if curent is not None and G.cheie(curent) == G.cheie(s):
			self.close(True)
			return
		b = self._buchetPentru(s.ref)
		from Screens.ChannelSelection import hds_cere_pin
		cere_pin = hds_cere_pin(s.ref)
		C.porneste(self.listaComuna, s.ref, b)
		if self.mini or cere_pin:      # the PIN window opens over the bar
			self.close(True)

	def _buchetPentru(self, ref):
		from Components import HdsFavorite as F
		text = G.cheie(ref)
		if self.cautare and text in getattr(self, "_originiCautare", {}):
			return self._originiCautare[text]
		if text in self.originiAlfabet:
			return self.originiAlfabet[text][0]
		if self.grupeIptv:
			nume, b, _sid = self.grupeIptv[self.grupa]
			if any(G.cheie(c) == text for c in self._canaleGrupe[self._cheieGrupa(nume, b)]):
				return b
		if F.este_in(ref.toString(), tip="tv"):
			return eServiceReference(F.ref_favorite("tv"))
		for _nume, b, _sid in self.grupeIptv:
			if any(G.cheie(c) == text for c in self._canaleGrupe.get(self._cheieGrupa(_nume, b), ())):
				return b
		for cale in self.listaComuna.history:
			if len(cale) > 1 and G.cheie(cale[-1]) == text:
				return cale[-2]
		return None

	def _descriere(self, ref, e):
		ev = self._eveniment(ref, e)
		if ev is None:
			return ""
		scurta, lunga = ev.getShortDescription() or "", ev.getExtendedDescription() or ""
		return " ".join(t for t in (scurta, lunga) if t and t != e[3]).replace("\n", " ")

	def numar(self, n):
		self.cifre = (self.cifre + str(n))[-4:]
		if 0 < int(self.cifre) <= len(self.randuri):
			self._schimbaRand(int(self.cifre) - 1)
		self.ceasNumar.start(1200, True)

	def _numarGata(self):
		self.ceasNumar.stop()
		valide = self.cifre and 0 < int(self.cifre) <= len(self.randuri)
		self.cifre = ""
		if valide:
			self.peGrupe = False
			self.laAcum()
			self.ok()

	def _temporar(self, titlu, canale):
		if getattr(self, "_lene", False):
			self.ceasCatalog.stop()
			self.cautare = ""
			self.deCitit, self._rezultate, self._originiCautare = [], [], {}
		self.peGrupe = False
		self.setServices(canale, titlu)

	def favorite(self):
		from Components import HdsFavorite as F
		self._temporar(_("Favorite"), C.canale(eServiceReference(F.ref_favorite("tv"))))

	def recente(self):
		from Components.HdsIstoricCanale import intrari
		istoric = self.listaComuna.history
		self._temporar(_("Recente"), [istoric[r["index"]][-1] for r in intrari(istoric, self.listaComuna.history_pos)
			if C.activ(ref=istoric[r["index"]][-1])])

	def cauta(self):
		from Screens.VirtualKeyBoard import VirtualKeyBoard
		self.session.openWithCallback(self._cautat, VirtualKeyBoard, title=_("Caută"), text=self.cautare)

	def _cautat(self, text=None):
		if text is not None:
			self.cautare = text.strip()[:80]
			if getattr(self, "_lene", False):
				self.ceasCatalog.stop()
				self._rezultate, self._originiCautare = [], {}
				self.deCitit = self.grupeIptv[::-1] if self.cautare else []
				if self.deCitit:
					self.ceasCatalog.start(10, True)
			self._alegeGrupa()

	def arhiva(self):
		from Screens.HdsIptvArhiva import HdsIptvArhiva, canalCuArhiva
		i, ref, s = self._randCurent()
		if s is not None and canalCuArhiva(s.ref.toString()):
			self.session.open(HdsIptvArhiva, s.ref, self._nume(i))
		else:
			self._puneDescriere(_("Canalul nu are arhivă la furnizor."))

	def semnal(self):
		from Screens.ServiceInfo import ServiceInfo
		class StareSemnal(ServiceInfo):
			def __init__(self, session):
				ServiceInfo.__init__(self, session)
				self.setTitle(_("Semnalul canalului redat"))
				self.onShown.remove(self.information)
				self.onShown.append(self.tuner)
		self.session.open(StareSemnal)

	def meniu(self):
		from Screens.ChoiceBox import ChoiceBox
		self.session.openWithCallback(self._meniuAles, ChoiceBox, title=_("Canale"), list=[
			(_("Grupe"), self._laGrupe), (_("Buchete"), self.arataBuchete), (_("Sateliți"), self.sateliti),
			(_("Furnizori"), self.furnizori), (_("A-Z"), self.alfabet), (_("Favorite"), self.favorite), (_("Recente"), self.recente),
			(_("Caută"), self.cauta), (_("Adaugă / scoate din favorite"), self.comutaFavorit),
			(_("Emisiunile trecute"), self.arhiva), (_("Filme"), self.filme), (_("Seriale"), self.seriale),
			(_("Semnalul canalului redat"), self.semnal), (_("Aspectul listei de canale"), self.setari)])

	def _meniuAles(self, ales=None):
		if ales:
			ales[1]()

	def _laGrupe(self):
		if getattr(self, "_lene", False):
			self.ceasCatalog.stop()
			self.deCitit, self._rezultate, self._originiCautare = [], [], {}
		self.cautare = ""
		self.peGrupe = True
		self._alegeGrupa()

	def comutaFavorit(self):
		from Components import HdsFavorite as F
		i, _ref, s = self._randCurent()
		if s is not None:
			text = s.ref.toString()
			F.pune(text, not F.este_in(text, tip="tv"), tip="tv", nume=self._nume(i))

	def _vod(self, sectiune):
		from Screens.IptvSetup import IptvCont, IptvSetup
		sid = self.grupeIptv[self.grupa][2] if self.grupeIptv else self.sursa_id
		if sid:
			self.session.open(IptvCont, sid, sectiune=sectiune)
		else:
			self.session.open(IptvSetup)

	def filme(self):
		self._vod("filme")

	def seriale(self):
		self._vod("seriale")

	def setari(self):
		from Screens.Setup import Setup
		self.session.open(Setup, "hds_lista_canale")

	def comutaGrila(self):
		if self.mini:
			self._retineLoc()
			self.session.openWithCallback(self._dupaLista, HdsIptvClasic, self.listaComuna, sursa_id=self.sursa_id)
			return
		self.grilaVizibila = not self.grilaVizibila
		if not self.grilaVizibila:
			self.t_cursor = int(time.time())
			self.minim = self.t0 = G.aliniaza(self.t_cursor)
			self.ales = -1
		# In the list, the ruler row shows column headers (TV Channels | Now | Next).
		self["rigla"].show()
		self._umple(True)

	def randul(self, index):
		if index >= len(self.randuri):
			return [None]
		if self.mini:
			return self.randMini(index)
		d, h = self.desen, self.inaltime
		p = d.px
		ref, _s = self.randuri[index]
		nume = self._nume(index)
		randAles = index == self.indexAles()
		ales = randAles and not self.peGrupe
		fond = d.c("hdsPanelSolid", 0x0010162A)
		accent = d.c("hdsBrandLight", 0x009FB4FF)
		marca = d.c("hdsBrand", 0x00374EA1)
		celula = d.c("hdsCell", 0x00282D3F)
		gri = 0x00C9D2E3 if randAles else 0x00AEB9CC
		rez = [None, d.drept(0, 0, self.latime, h, fond)]
		# The selected row is filled with the theme color. In the list it also has the 2 px border; in the grid the border remains on the program.
		if ales and not self.grilaVizibila:
			rez += d.card(0, p(4), self.col - p(8), h - p(8), accent, marca)
		else:
			rez += d.card(0, p(4), self.col - p(8), h - p(8), marca if randAles else celula)
		curent = self.session.nav.getCurrentlyPlayingServiceReference()
		redat = curent is not None and G.cheie(curent) == ref
		# Number of the channel currently playing, in the accent color.
		rez.append(d.text(p(8), 0, p(38), h, index + 1, 2, accent if redat else gri))
		pix = self.sigle.sigla(ref, nume) if self.sigle else None
		rez += d.sigla(p(52), (h - p(48)) // 2, p(48), pix, nume)
		rez.append(d.text(p(112), p(4), self.col - p(132), h - p(8), nume, 1, activ=ales))
		ev = self._emisiuni(ref)
		acum = int(time.time())
		if not self.grilaVizibila:
			ev = self.memorieAcum.emisiuni(ref) or []
			e = next((e for e in ev if e[1] <= acum < G.sfarsitul(e)), None)
			urm = next((v for v in ev if v[1] >= G.sfarsitul(e)), None) if e else next((v for v in ev if v[1] > acum), None)
			x, w = self.x0, self.lw - p(8)
			la = self._latimeAcum(w)
			rez += d.card(x, p(4), w, h - p(8), accent if ales else celula, marca if ales else None)
			# Now: title and progress bar below it, in the card with 8 px margins; Next: smaller and gray, after the separator.
			if e:
				# Positions follow the row height (and enlarged text): bar at 18 px from the bottom, title above it.
				rez.append(d.text(x + p(16), p(4), la - p(28), h - p(26), e[3], 0, self.titluEpg, activ=ales))
				if e[2] > 0:
					rez.append(d.bara(x + p(16), h - p(18), la - p(28), e, acum))
			else:
				rez.append(d.text(x + p(16), p(4), la - p(28), h - p(8), _("Fără program în ghid"), 2, gri, activ=ales))
			rez.append(d.drept(x + la, p(14), max(1, p(1)), h - p(28), 0x005A6488 if ales else 0x00404658))
			if urm:
				rez.append(d.text(x + la + p(16), p(4), w - la - p(32), h - p(8), G.hhmm(urm[1]) + "  " + urm[3], 2, self.urmatorEpg or gri, activ=ales))
			return rez
		bl = G.blocuri(ev, self.t0, self.t0 + self.vedere, self.x0, self.lw)
		ales_ev = self.emisiuneAleasa() if ales else None
		if not bl:
			rez += d.card(self.x0, p(4), self.lw - p(8), h - p(8), celula)
			rez.append(d.text(self.x0 + p(16), p(4), self.lw - p(32), h - p(8), _("Fără program în ghid"), 2, gri))
		for x, w, e in bl:
			w -= p(8)
			if w < p(8):
				continue
			activ = ales_ev is not None and e[:2] == ales_ev[:2]
			c = d.c("hdsBrand", 0x00374EA1) if activ else (d.c("hdsCellNow", 0x00404555) if e[1] <= acum < G.sfarsitul(e) else celula)
			rez += d.card(x, p(4), w, h - p(8), accent if activ else c, c if activ else None)
			rez.append(d.text(x + p(12), p(4), max(1, w - p(24)), h - p(8), e[3], culoare=self.titluEpg, activ=activ))
			fel = G.felTemporizator(self.marcaje, ref, e)
			if fel and w > p(40):
				rez.append(d.drept(x + w - p(8), p(8), p(4), h - p(16), 0x00E5484D if fel == "inregistrare" else 0x00F5B83D))
		xa = G.xTimp(acum, self.t0, self.t0 + self.vedere, self.x0, self.lw)
		if xa is not None:
			rez.append(d.drept(xa, p(4), p(2), h - p(8), d.c("hdsAmber", 0x00F5B83D)))
		return rez

	def randGrupa(self, index):
		if index >= len(self.grupeIptv):
			return [None]
		d = self.desen
		w, h = self["grupe"].l.getItemSize().width(), self["grupe"].l.getItemSize().height()
		ales = index == self.grupa
		c = d.c("hdsBrand", 0x00374EA1) if ales else d.c("hdsPanelSolid", 0x0010162A)
		rez = [None] + d.card(0, d.px(4), w, h - d.px(8), d.c("hdsBrandLight", 0x009FB4FF) if ales and self.peGrupe else c, c if ales and self.peGrupe else None)
		nume, ref, _sid = self.grupeIptv[index]
		# Use the stored count until the group is opened.
		rows = self._canaleGrupe.get(self._cheieGrupa(nume, ref))
		numar = str(len(rows) if rows is not None else self._numereGrupe.get(ref.toString(), ""))
		ln = d.latime(numar, 2) + d.px(4)
		rez.append(d.text(w - d.px(12) - ln, 0, ln, h, numar, 2, 0x00C9D2E3 if ales else 0x00AEB9CC, activ=True))
		rez.append(d.text(d.px(12), 0, w - d.px(32) - ln, h, nume, activ=ales and self.peGrupe))
		return rez

	def _latimeAcum(self, w):
		return int(round(w * 0.58))

	def rigla(self):
		if self.mini or self.grilaVizibila:
			return HdsGhidGrafic.rigla(self)
		# List: column headers in ruler fonts (day as in the grid, then Now | Next), with row margins.
		from enigma import eListboxPythonMultiContent, RT_HALIGN_LEFT, RT_VALIGN_CENTER
		d, p = self.desen, self.desen.px
		h = self["rigla"].l.getItemSize().height() or p(40)
		x, w = self.x0, self.lw - p(8)
		la = self._latimeAcum(w)
		def cap(x0, lat, text, font=0, culoare=0x00AEB9CC):
			return (eListboxPythonMultiContent.TYPE_TEXT, x0, 0, max(1, lat), h, font, RT_HALIGN_LEFT | RT_VALIGN_CENTER,
				text, culoare, None, None, None)
		zi = G.ziua(self.t0, int(time.time()), self.zile, _("Today"), _("Mâine"))
		return [None, cap(p(8), self.col - p(16), zi, 1, d.c("hdsAmber", 0x00F5B83D)),
			cap(x + p(16), la - p(28), _("Acum")), cap(x + la + p(16), w - la - p(32), _("Urmează"))]

	def _randuriDescriere(self):
		"""Description font and how many full rows fit in its label."""
		from enigma import eLabel, eSize
		inst = self["emDescriere"].instance
		if inst is None:
			return
		f = self.desen.fontul(0)
		inst.setFont(f)
		lat, H = inst.size().width(), inst.size().height()
		def inalt(t):
			return eLabel.calculateTextSize(f, t, eSize(lat, 10000), False).height()
		h1 = inalt("ĂÎg")
		pas = max(1, inalt("ĂÎg\nĂÎg") - h1)
		self.liniiDescriere = max(1, 1 + (H - h1) // pas) if H >= h1 else 1

	def _puneDescriere(self, text):
		"""Description on full rows. When it doesn't fit, pages change automatically at 6 s, then return to
		the first. The same text (minute, same program) keeps the page reached. The full text remains at INFO."""
		if text == self.descriereIntreaga and self.paginiDescriere:
			self["emDescriere"].setText(self.paginiDescriere[self.paginaDescriere])
			return
		self.descriereIntreaga = text
		self.ceasDescriere.stop()
		if len(text or "") > 1200:
			# At most a few pages per cursor move; the rest is read at INFO.
			text = text[:1200].rsplit(" ", 1)[0] + "…"
		pagini = [""]
		inst = self["emDescriere"].instance
		if text and inst is not None:
			linii = self.desen.linii(text, 0, max(1, inst.size().width() - self.desen.px(12)))
			n = self.liniiDescriere
			pagini = ["\n".join(linii[i:i + n]) for i in range(0, len(linii), n)] or [""]
		self.paginiDescriere, self.paginaDescriere = pagini, 0
		self["emDescriere"].setText(pagini[0])
		if len(pagini) > 1:
			self.ceasDescriere.start(6000, False)

	def _paginaUrmatoare(self):
		if len(self.paginiDescriere) > 1:
			self.paginaDescriere = (self.paginaDescriere + 1) % len(self.paginiDescriere)
			self["emDescriere"].setText(self.paginiDescriere[self.paginaDescriere])

	def randRedat(self):
		from ServiceReference import ServiceReference
		d, p = self.desen, self.desen.px
		r = self.session.nav.getCurrentlyPlayingServiceReference()
		if r is None:
			return [None]
		nume = ServiceReference(r).getServiceName() or ""
		pix = self.sigle.sigla(G.cheie(r), nume) if self.sigle else None
		rez = [None, d.drept(0, 0, p(464), p(48), 0x4010162A)]
		rez += d.sigla(p(8), 0, p(48), pix, nume)
		rez.append(d.text(p(68), 0, p(464 - 68 - 12), p(48), nume, 0, activ=True))
		return rez

	def randMini(self, index):
		d, p = self.desen, self.desen.px
		ref, _s = self.randuri[index]
		nume, acum = self._nume(index), int(time.time())
		ev = self.memorieAcum.emisiuni(ref) or []
		e = next((e for e in ev if e[1] <= acum < G.sfarsitul(e)), None)
		urm = next((v for v in ev if v[1] >= G.sfarsitul(e)), None) if e else next((v for v in ev if v[1] > acum), None)
		w, h = self.latime, self.inaltime
		rez = [None] + d.card(0, 0, w, h, 0x4010162A)
		# Rows are placed according to font height, so enlarged text isn't cut at the bottom, and centered
		# above the button row, without a large gap in the card.
		jos = h - p(8) - d.pas(2)
		bloc = d.pas(4) + p(2) + d.pas(0) + p(4) + d.px(4) + p(8) + d.pas(2)
		y1 = max(p(8), (jos - p(8) - bloc) // 2 + p(4))
		pix = self.sigle.sigla(ref, nume) if self.sigle else None
		rez += d.sigla(p(24), y1, p(88), pix, nume)
		rez.append(d.text(p(136), y1, w - p(164), d.pas(4), "%d   %s" % (index + 1, nume), 4, activ=True))
		y2 = y1 + d.pas(4) + p(2)
		rez.append(d.text(p(136), y2, w - p(164), d.pas(0), (_("Acum") + "  " + G.hhmm(e[1]) + " - " + G.hhmm(G.sfarsitul(e)) + "   " + e[3]) if e else _("Fără program în ghid"), culoare=self.titluEpg if e else 0x00F2F4F8, activ=True))
		y3 = y2 + d.pas(0) + p(4)
		if e and e[2] > 0:
			rez.append(d.bara(p(136), y3, w - p(164), e, acum))
		if urm:
			rez.append(d.text(p(136), y3 + p(8), w - p(164), d.pas(2), _("Urmează") + "  " + G.hhmm(urm[1]) + "   " + urm[3], 2, self.urmatorEpg or 0x00C9D2E3, activ=True))
		rez.append(d.text(p(24), h - p(8) - d.pas(2), w - p(48), d.pas(2), _("OK Pornește / ecran întreg   EPG Listă / grilă   MENU Mai multe   EXIT Înapoi"), 2))
		return rez

	def _detalii(self):
		HdsGhidGrafic._detalii(self)
		if not self.mini and "progres" in self:
			self["progres"].setValue(progres(self.emisiuneAleasa(), int(time.time())))
			self._puneDescriere(self["emDescriere"].getText())

	def sigleVenite(self):
		HdsGhidGrafic.sigleVenite(self)
		if not self.mini:
			self["redat"].l.invalidate()

	def _dupaLista(self, *args):
		if args and args[0]:
			self.close(True)

	def inchide(self):
		if self.peGrupe or self.cautare:
			self.peGrupe, self.cautare = False, ""
			self._alegeGrupa()
		else:
			self.close(False)

	def _umple(self, tot=False):
		acum = int(time.time())
		if self.mini or not self.grilaVizibila:
			self.memorieAcum.cere(self._refsPagina(self._sus()), G.aliniaza(acum), acum + 7200)
		HdsGhidGrafic._umple(self, tot)
		from Components.HdsIptvSigle import cereReferinte
		r = self.session.nav.getCurrentlyPlayingServiceReference()
		cereReferinte(self._refsPagina(self._sus()) + ([r.toString()] if r is not None else []))

	def _schimbaRand(self, nou):
		veche = self._sus()
		HdsGhidGrafic._schimbaRand(self, nou)
		# The base reads the grid cache directly during pagination. Now/Next has the
		# real time window, including after browsing the grid into the future.
		if self._sus() != veche and (self.mini or not self.grilaVizibila):
			self._umple(True)

	def minut(self, prima=False):
		if not prima:
			self.memorieAcum.uita()
			self._umple(True)
		HdsGhidGrafic.minut(self, prima)

	def _icoane(self):
		from Components.HdsIptvSigle import generatie
		from Tools.PiconResolver import generatie_sigle, revizie_fundal
		g = (generatie(), generatie_sigle(), revizie_fundal())
		if self.sigle is not None and g != self.generatieIcoane:
			self.generatieIcoane = g
			self.sigle.cai.clear()
			self["grila"].l.invalidate()
		if not self.mini:
			self["redat"].l.invalidate()

	def _opreste(self):
		self.setareEpg.removeNotifier(self._culoareEpg)
		self.ceasIcoane.stop()
		self.ceasCatalog.stop()
		self.ceasNumar.stop()
		self.ceasDescriere.stop()
		self.desen.masuri.clear()
		self.desen.randuri.clear()
		self._retineLoc()

	def _retineLoc(self):
		if self.grupeIptv:
			self.listaComuna._hdsIptvLoc = (self.grupeIptv[self.grupa][1].toString(), G.cheie(self._randCurent()[2]),
				self.felListe, self.grupeIptv[self.grupa][0])
