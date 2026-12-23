# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Winding on the bar, for movies from the network (FLM2112B, Eduard 21.12.2026 11:23: "why does >> not work with fast winding too?").

A film file is wound by the engine, with pictures, by jumps between key frames. From the network every jump waits for the server
(for a home server that transforms the movie, each one starts the transformation again), so `>>` and `<<` answered only with a
message. Now they work here too, without touching the network: the movie waits on pause, a bar shows the place where it will go
on, and that place runs at the speeds used for files. Play or OK makes ONE jump there, EXIT goes on from where it was.

	>>  <<        start, then faster at each press; the other key turns back at the first speed
	1 3 4 6 7 9   move the place by the times set for jumps; pause stops the running place
	mouse         click or drag on the bar jumps there, the wheel moves the place
	picture       over the bar, when the home server has the small pictures of the movie (Components/HdsDerularePoze.py)
	web           Extensions/HdsWebControl/filme_web.py uses the same bar

Used by InfoBarSeek (Screens/InfoBarGenerics.py), so by every screen that plays, and by the YouTube player. Files on a disk,
recordings and channels keep their winding. Place() needs nothing from enigma2 (tests on PC); the screen is made on first use."""
import time

VITEZE = (2, 4, 8, 16, 32, 64, 128)
PAS_MS = 100
SFARSIT_S = 3            # the place stops this long before the end: a jump right at the end would close the movie
MINIM_S = 30             # shorter things are not wound


def N_(text):
	return text


T_MERGI = N_("Continuă de la %s")
T_RAMAI = N_("Rămâi la %s")
T_AJUTOR = N_("« »  mai repede la fiecare apăsare")


def textOra(secunde, cu_ore=False):
	s = max(0, int(secunde))
	return "%d:%02d:%02d" % (s // 3600, s % 3600 // 60, s % 60) if cu_ore or s >= 3600 else "%d:%02d" % (s // 60, s % 60)


class Tinta(object):
	"""The place where the movie will go on: from `inceput` seconds, in a movie of `lungime` seconds."""

	def __init__(self, inceput, lungime, viteze=VITEZE, intrare=2, ceas=time.monotonic):
		self.lungime = float(lungime)
		self.inceput = self._intre(inceput)
		self.tinta = self.inceput
		self.viteze = sorted(set(int(v) for v in viteze if int(v) > 1)) or list(VITEZE)
		self.intrare = max(2, int(intrare))
		self.viteza = 0            # times the normal speed; negative = back
		self._ceas = ceas
		self._ora = ceas()

	def _intre(self, s):
		return max(0.0, min(float(s), max(0.0, self.lungime - SFARSIT_S)))

	def apasa(self, directie):
		"""`>>` (1) or `<<` (-1): starts, then faster; the other direction turns back at the first speed."""
		self.pas()
		acum = self.viteza * directie
		if acum <= 0:
			self.viteza = self.intrare * directie
		else:
			self.viteza = next((v for v in self.viteze if v > acum), acum) * directie

	def pas(self):
		"""From the timer: the place runs by the clock, not by the number of ticks. -> True when it moved."""
		ora = self._ceas()
		trecut, self._ora = ora - self._ora, ora
		if not self.viteza:
			return False
		vechi, self.tinta = self.tinta, self._intre(self.tinta + self.viteza * trecut)
		if self.tinta in (0.0, self._intre(self.lungime)) and self.tinta == vechi:
			self.viteza = 0        # at one end
		return True

	def opreste(self):
		self.pas()
		self.viteza = 0

	def muta(self, secunde):
		self.opreste()
		self.tinta = self._intre(self.tinta + secunde)

	def pune(self, secunde):
		self.opreste()
		self.tinta = self._intre(secunde)

	def parte(self, secunde=None):
		"""0..1 of the movie."""
		s = self.tinta if secunde is None else secunde
		return max(0.0, min(1.0, s / self.lungime)) if self.lungime else 0.0

	def text(self, secunde=None):
		return textOra(self.tinta if secunde is None else secunde, self.lungime >= 3600)

	def semn(self):
		if not self.viteza:
			return ""
		return ("»  %dx" if self.viteza > 0 else "«  %dx") % abs(self.viteza)


# ------------------------------------------------------------------ what plays now

def pozitieAdevarata(pts):
	"""The place in the movie (PTS) for the player's position: for a movie sent as HLS by a home server they differ
	(Components/HdsTimpFilm.py). The only place where the winding asks for it."""
	try:
		from Components import HdsTimpFilm
	except ImportError:
		return pts
	return HdsTimpFilm.pozitie(pts)


def locul(sesiune):
	"""(place, length) in seconds of the movie from the network that plays now, when it accepts jumps; None for anything else (a
	channel, a file, a live stream without length, the first moments of the movie)."""
	try:
		ref = sesiune.nav.getCurrentlyPlayingServiceReference()
		if ref is None or ref.type == 1:
			return None
		from Components.HdsFilmRedare import esteFlux
		if not esteFlux((ref.getPath() or "").replace("%3a", ":").replace("%3A", ":")):
			return None
		serviciu = sesiune.nav.getCurrentService()
		seek = serviciu and serviciu.seek()
		if not seek or not seek.isCurrentlySeekable():
			return None
		pozitie, lungime = seek.getPlayPosition(), seek.getLength()
	except Exception as e:
		print("[HdsDerulare] locul: %s" % type(e).__name__)
		return None
	if not pozitie or pozitie[0] or not lungime or lungime[0] or lungime[1] < MINIM_S * 90000:
		return None
	return pozitieAdevarata(pozitie[1]) / 90000.0, lungime[1] / 90000.0


# ------------------------------------------------------------------ the screen

_clasa = []


def ecran():
	"""The class of the bar's screen: Session.open(ecran(), locul(session), direction or 0, seconds to move, pictures or None)."""
	if not _clasa:
		_clasa.append(_fa())
	return _clasa[0]


def _culoare(nume, rezerva):
	"""A colour of the HD Satelit theme by its name, else the same colour written out (other themes do not have it)."""
	try:
		import skin
		if nume in skin.colorNames:
			return nume
	except Exception:
		pass
	return rezerva


def _fa():
	from enigma import ePoint, eSize, eTimer, iPlayableService
	from Components.ActionMap import ActionMap
	from Components.Label import Label
	from Components.Pixmap import Pixmap
	from Components.ProgressBar import ProgressBar
	from Components.ServiceEventTracker import ServiceEventTracker
	from Components.config import config
	from Screens.Screen import Screen
	from Tools.LoadPixmap import LoadPixmap

	class HdsDerularePoza(Screen):
		"""The small picture, in its own window over the bar: it moves with the place."""
		MARGINE = 4

		def __init__(self, session):
			self.skin = """<screen name="HdsDerularePoza" position="0,0" size="328,188" flags="wfNoBorder" backgroundColor="%s" title="">
				<widget name="poza" position="4,4" size="320,180" /></screen>""" % _culoare("hdsText2", "#00c9d2e3")
			Screen.__init__(self, session)
			self.skinName = "HdsDerularePoza"
			self["poza"] = Pixmap()
			self.pusa = ""

		def pune(self, cale):
			px = LoadPixmap(cale)
			if not px:
				return
			self.pusa, m, l, h = cale, self.MARGINE, px.size().width(), px.size().height()
			self["poza"].instance.setPixmap(px)
			self["poza"].instance.resize(eSize(l, h))
			self.instance.resize(eSize(l + 2 * m, h + 2 * m))

		def muta(self, x, jos, stanga, dreapta):
			"""centred on x, over `jos`, between the edges of the bar"""
			s = self.instance.size()
			self.instance.move(ePoint(max(stanga, min(x - s.width() // 2, dreapta - s.width())), jos - s.height() - 8))
			self.show()

	SKIN = """
	<screen name="HdsDerulare" position="72,770" size="1776,264" resolution="1920,1080" flags="wfNoBorder" backgroundColor="%(panou)s" title="Derulare">
		<eLabel position="0,0" size="1776,2" backgroundColor="%(linie)s" zPosition="1" />
		<widget name="titlu" position="32,14" size="1340,52" font="Bold;38" noWrap="1" valign="center" foregroundColor="%(text)s" backgroundColor="%(panou)s" transparent="1" zPosition="2" />
		<widget name="viteza" position="1392,14" size="352,52" font="Bold;38" noWrap="1" halign="right" valign="center" foregroundColor="%(galben)s" backgroundColor="%(panou)s" transparent="1" zPosition="2" />
		<widget name="tinta" position="32,70" size="240,60" font="Bold;48" noWrap="1" halign="center" valign="center" foregroundColor="%(galben)s" backgroundColor="%(panou)s" transparent="1" zPosition="3" />
		<widget name="bara" position="32,136" size="1712,14" foregroundColor="%(bara)s" backgroundColor="%(sina)s" zPosition="2" />
		<widget name="semn" position="32,130" size="4,26" backgroundColor="%(text)s" zPosition="4" />
		<widget name="lungime" position="1544,156" size="200,36" font="Regular;28" halign="right" valign="center" foregroundColor="%(text2)s" backgroundColor="%(panou)s" transparent="1" zPosition="2" />
		<widget name="mergi" position="32,202" size="440,46" font="Bold;28" noWrap="1" halign="center" valign="center" foregroundColor="#00ffffff" backgroundColor="%(ales)s" zPosition="2" />
		<widget name="ramai" position="488,202" size="440,46" font="Bold;28" noWrap="1" halign="center" valign="center" foregroundColor="%(text)s" backgroundColor="%(sina)s" zPosition="2" />
		<widget name="ajutor" position="952,202" size="792,46" font="Regular;26" noWrap="1" halign="right" valign="center" foregroundColor="%(text2)s" backgroundColor="%(panou)s" transparent="1" zPosition="2" />
	</screen>"""

	class HdsDerulare(Screen):
		"""Closes with the place in seconds, None (stay) or "stop" (close the movie)."""

		def __init__(self, session, loc, directie=0, muta=0, poze=None):
			self.skin = SKIN % {
				"panou": _culoare("hdsPanel", "#2610162a"), "linie": _culoare("hdsLine", "#99ffffff"), "text": _culoare("hdsText", "#00f2f4f8"),
				"text2": _culoare("hdsText2", "#00c9d2e3"), "galben": _culoare("hdsAmber", "#00f5b83d"),
				"bara": _culoare("hdsBrandLight", "#009fb4ff"), "sina": _culoare("hdsTrack", "#002a3350"),
				"ales": _culoare("hdsBrand", "#00374ea1")}
			Screen.__init__(self, session)
			self.skinName = "HdsDerulare"
			self.setTitle(_("Derulare"))
			self.t = Tinta(loc[0], loc[1], config.seek.speeds_forward.value, config.seek.enter_forward.value)
			self._inchisa = False
			self._scris = None
			for n in ("titlu", "viteza", "tinta", "semn", "lungime", "mergi", "ramai", "ajutor"):
				self[n] = Label("")
			self["bara"] = ProgressBar()
			salt = config.seek

			def cu(secunde):
				return lambda: self.muta(secunde)
			taste = {"seekFwd": lambda: self.apasa(1), "seekBack": lambda: self.apasa(-1), "seekFwdManual": lambda: self.apasa(1),
				"seekBackManual": lambda: self.apasa(-1), "pauseService": self.opreste, "unPauseService": self.mergi,
				"playpauseService": self.mergi}
			for k, secunde in ((1, -salt.selfdefined_13.value), (3, salt.selfdefined_13.value), (4, -salt.selfdefined_46.value),
					(6, salt.selfdefined_46.value), (7, -salt.selfdefined_79.value), (9, salt.selfdefined_79.value)):
				taste["seekdef:%d" % k] = cu(secunde)
			self["taste"] = ActionMap(["InfobarSeekActions"], taste, -2)
			self["iesire"] = ActionMap(["OkCancelActions", "MediaPlayerActions"], {"ok": self.mergi, "cancel": self.renunta,
				"stop": self.opresteFilmul}, -1)
			self._urmaritor = ServiceEventTracker(screen=self, eventmap={
				iPlayableService.evStart: self.renunta, iPlayableService.evEnd: self.renunta, iPlayableService.evEOF: self.renunta})
			self._ceas = eTimer()
			self._ceas.callback.append(self._pas)
			self._poze, self._poza = poze, None
			self.onClose.append(self._laInchidere)
			if directie:
				self.t.apasa(directie)
			if muta:
				self.t.muta(muta)
			self.onLayoutFinish.append(self._pregateste)

		def _pregateste(self):
			ref = self.session.nav.getCurrentlyPlayingServiceReference()
			self["titlu"].setText(ref and ref.getName() or "")
			self["lungime"].setText(self.t.text(self.t.lungime))
			self["ramai"].setText("EXIT   " + _(T_RAMAI) % self.t.text(self.t.inceput))
			self["ajutor"].setText(_(T_AJUTOR))
			b = self["bara"].instance
			b.setRange(0, b.size().width())
			self._x, self._w = b.position().x(), b.size().width()
			s = self["semn"].instance
			s.move(ePoint(self._x + int(self._w * self.t.parte(self.t.inceput)) - s.size().width() // 2, s.position().y()))
			self._arata()
			self._ceas.start(PAS_MS, False)

		def _laInchidere(self):
			self._ceas.stop()
			if self._poze is not None:
				self._poze.inchide()
			if self._poza is not None:
				self.session.deleteDialog(self._poza)
				self._poza = None

		def _pas(self):
			if self.t.pas():
				self._arata()
			elif self._poze is not None:
				self._arataPoza()                # it can come after the place stopped

		def _arataPoza(self):
			cale = self._poze.la(self.t.tinta)
			if cale and self._poza is None:
				self._poza = self.session.instantiateDialog(HdsDerularePoza)
			p = self._poza
			if p is None:
				return
			if cale and cale != p.pusa:
				p.pune(cale)
			if p.pusa:
				o = self.instance.position()
				p.muta(o.x() + self._x + int(self._w * self.t.parte()), o.y(), o.x() + self._x, o.x() + self._x + self._w)

		def _arata(self):
			x = int(self._w * self.t.parte())
			self["bara"].setValue(x)
			text = (self.t.text(), self.t.semn())
			if text != self._scris:
				self._scris = text
				self["tinta"].setText(text[0])
				self["viteza"].setText(text[1])
				self["mergi"].setText("OK   " + _(T_MERGI) % text[0])
			e = self["tinta"].instance
			lat = e.size().width()
			e.move(ePoint(max(self._x, min(self._x + x - lat // 2, self._x + self._w - lat)), e.position().y()))
			if self._poze is not None:
				self._arataPoza()

		# ---------------------------------------------------- keys, and the same from the web page
		def apasa(self, directie):
			self.t.apasa(directie)
			self._arata()

		def muta(self, secunde):
			self.t.muta(secunde)
			self._arata()

		def pune(self, secunde):
			self.t.pune(secunde)
			self._arata()

		def opreste(self):
			self.t.opreste()
			self._arata()

		def _gata(self, rezultat):
			if self._inchisa or not self.execing or self.session.current_dialog is not self:
				return
			self._inchisa = True
			self._ceas.stop()
			self.close(rezultat)

		def mergi(self):
			self.t.opreste()
			self._gata(self.t.tinta)

		def renunta(self):
			self._gata(None)

		def opresteFilmul(self):
			self._gata("stop")

		# ---------------------------------------------------- mouse
		def hdsGestMouse(self, fel, x=None, y=None, clicuri=1, pasi=0, **kwargs):
			rez = {"facut": "nimic", "ecran": "HdsDerulare"}
			if fel == "rotita":
				self.muta(-int(pasi) * config.seek.selfdefined_13.value)
				return dict(rez, facut="derulare")
			if fel not in ("clic", "dublu", "drag", "dragend"):
				return None
			if fel == "dragend" and getattr(self, "_trage", False):
				self._trage = False
				self.mergi()
				return dict(rez, facut="bara")
			if x is None or y is None:
				return rez

			def peste(nume, marja=0):
				i = self[nume].instance
				p, s = i.getAbsolutePosition(), i.size()
				return p.x() <= x < p.x() + s.width() and p.y() - marja <= y < p.y() + s.height() + marja
			if fel == "drag" and getattr(self, "_trage", False) or peste("bara", 20):
				p = self["bara"].instance.getAbsolutePosition().x()
				self.pune(self.t.lungime * max(0.0, min(1.0, (x - p) / float(self._w))))
				if fel == "drag":
					self._trage = True
				else:
					self.mergi()
				return dict(rez, facut="bara")
			if fel in ("clic", "dublu"):
				if peste("mergi"):
					self.mergi()
					return dict(rez, facut="ok")
				if peste("ramai"):
					self.renunta()
					return dict(rez, facut="ok")
			return rez

	return HdsDerulare
