# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsImagineOnline: short window for a new version. Appears alone on the usual screen (Components/HdsImagineOnline, Check)
# or from Menu > Settings > Software, with the same logic as web page /image-online. Tells versions with their dates and
# has two buttons: GREEN (or OK) "Yes, update", RED "Not now". A single press: the rest is the receiver's, and the
# window shows only where it reached. While working RED stops (started file remains on stick), EXIT only closes the
# window. Without stick it says one sentence and remains open, so the user presses again. From menu, BLUE changes
# what is put in standby automatically, and YELLOW, when a plugin gave other teams' images, opens their list
# (HdsImagineOnlineStraine): each with status "Unverified", and at OK the warning, with "No" selected. Skin is written here,
# to look the same in any theme.

from enigma import eTimer, getDesktop
from Components.ActionMap import ActionMap
from Components.Button import Button
from Components.Label import Label
from Components.MenuList import MenuList
from Screens.Screen import Screen

try:
	from Components import HdsImagineOnline as IO
except ImportError:  # in the bridge-package, the module stays next to this file
	from . import HdsImagineOnline as IO

PAUZA_TASTE_MS = 1500
REIMPROSPATARE_MS = 500
T_TITLU = "Imagine nouă de pe internet"


def skinFereastra(latime, inaltime):
	def x(v):
		return int(round(v * latime / 1920.0))

	def y(v):
		return int(round(v * inaltime / 1080.0))
	valori = {"fl": x(1200), "fh": y(500), "m": x(40), "cl": x(1120), "ty": y(30), "th": y(190), "py": y(228), "ph": y(172),
		"f": y(34), "fp": y(28), "by": y(410), "bl": x(265), "bh": y(56), "bf": y(26), "b2": x(325), "b3": x(610), "b4": x(895)}
	return """
	<screen name="HdsImagineOnline" position="center,center" size="%(fl)d,%(fh)d" title="Imagine nouă de pe internet">
		<widget name="text" position="%(m)d,%(ty)d" size="%(cl)d,%(th)d" font="Regular;%(f)d" halign="left" valign="top" />
		<widget name="pas" position="%(m)d,%(py)d" size="%(cl)d,%(ph)d" font="Regular;%(fp)d" halign="left" valign="top" />
		<widget name="key_green" position="%(m)d,%(by)d" size="%(bl)d,%(bh)d" zPosition="1" font="Regular;%(bf)d" halign="center" valign="center" backgroundColor="#1f771f" transparent="0" />
		<widget name="key_red" position="%(b2)d,%(by)d" size="%(bl)d,%(bh)d" zPosition="1" font="Regular;%(bf)d" halign="center" valign="center" backgroundColor="#9f1313" transparent="0" />
		<widget name="key_yellow" position="%(b3)d,%(by)d" size="%(bl)d,%(bh)d" zPosition="1" font="Regular;%(bf)d" halign="center" valign="center" backgroundColor="#a08000" transparent="0" />
		<widget name="key_blue" position="%(b4)d,%(by)d" size="%(bl)d,%(bh)d" zPosition="1" font="Regular;%(bf)d" halign="center" valign="center" backgroundColor="#16427a" transparent="0" />
	</screen>
	""" % valori


class HdsImagineOnline(Screen):
	def __init__(self, session, oferta=None):
		try:
			marime = getDesktop(0).size()
			self.skin = skinFereastra(marime.width(), marime.height())
		except Exception:
			self.skin = skinFereastra(1920, 1080)
		Screen.__init__(self, session)
		self.setTitle(_(T_TITLU))
		self.io = IO.imagine_online
		self._inchis = False
		self.io.session = session
		self.oferta = oferta
		self.din_meniu = oferta is None
		self.mesaj = ""
		self.lucrez_feed = False
		self.taste_oprite = not self.din_meniu
		self["text"] = Label("")
		self["pas"] = Label("")
		self["key_green"] = Button("")
		self["key_red"] = Button("")
		self["key_yellow"] = Button("")
		self["key_blue"] = Button("")
		self["actiuni"] = ActionMap(["OkCancelActions", "ColorActions"], {
			"ok": self.da,
			"green": self.da,
			"red": self.nu,
			"yellow": self.straine,
			"blue": self.standby,
			"cancel": self.iesire,
		}, -2)
		self.ceas = eTimer()
		self.ceas_taste = eTimer()
		try:
			self._l1 = self.ceas.timeout.connect(self._arata)
			self._l2 = self.ceas_taste.timeout.connect(self._porneste_tastele)
		except AttributeError:
			self.ceas.callback.append(self._arata)
			self.ceas_taste.callback.append(self._porneste_tastele)
		self.onLayoutFinish.append(self._prima)
		self.onClose.append(self._inchide)

	def _inchide(self):
		self._inchis = True
		self.ceas.stop()
		self.ceas_taste.stop()

	def _jurnal(self, ce):
		"""IMN0512A: opening and user response in hds-imagine-online.log (in old bridge-package the function might be missing)."""
		f = getattr(IO, "jurnal_fereastra", None)
		o = getattr(self, "oferta", None)
		if f is not None and o:
			f(o, "%s (%s)" % (ce, "din meniu" if getattr(self, "din_meniu", False) else "singura"))

	def _prima(self):
		self._jurnal("deschisa")
		if self.taste_oprite:
			# window appears alone: a button pressed just then, for something else, doesn't start anything
			self.ceas_taste.start(PAUZA_TASTE_MS, True)
		if self.din_meniu and not self.io.ocupat():
			self.io.cauta(self._dupa_cautare)
		self.ceas.start(REIMPROSPATARE_MS, False)
		self._arata()

	def _porneste_tastele(self):
		if getattr(self, "_inchis", True):
			return
		self.taste_oprite = False

	def _dupa_cautare(self):
		if getattr(self, "_inchis", True):
			return
		self.oferta = self.io.oferta
		self._arata()

	def _buton(self, nume, text):
		self[nume].setText(text)
		if text:
			self[nume].show()
		else:
			self[nume].hide()

	def _loc_strain(self):
		"""True when the offer is an image and the writing location is not good; read location remains in _target_loc (its text)."""
		o = self.oferta
		self._tinta_loc = getattr(IO, "citeste_tinta_afisare", IO.citeste_tinta)() if bool(o) and o.get("fel") == "imagine" else None
		return self._tinta_loc is not None and not self._tinta_loc.get("bun")

	def _fara_buton(self):
		return getattr(IO, "motiv_fara_buton", lambda o: "")(self.oferta)

	def _text_stare(self):
		r = self.io.rezultat
		return _({IO.LA_ZI: IO.T_LA_ZI, IO.FARA_RETEA: IO.T_FARA_RETEA, IO.FARA_RASPUNS: IO.T_FARA_SERVER,
			IO.NESEMNATA: IO.T_NESEMNATA, IO.EROARE: IO.T_FARA_SERVER}.get(r, IO.P_CAUT))

	def _arata(self):
		if getattr(self, "_inchis", True):
			return
		io = self.io
		if io.faza == "model":
			if getattr(self.session, "current_dialog", self) is self and getattr(self, "_modelAfisat", "") != io.intrebare_model:
				from Screens.HdsPazaModel import HdsPazaModelIntrebare
				self._modelAfisat = io.intrebare_model
				self.session.openWithCallback(lambda da, ident=io.intrebare_model: io.raspunde_model(ident, da),
					HdsPazaModelIntrebare, io.pas, _("Ultima confirmare"), da=_("Da, instalează acum"), implicit_da=False)
			return
		if self.din_meniu and not self.oferta and io.faza == "liber":
			self.oferta = io.oferta
		if self.lucrez_feed:
			return self._arata_feed()
		text, pas, verde, rosu = "", "", "", ""
		o = self.oferta
		if io.faza == "scriu":
			text = io.pas
		elif io.faza in ("lucrez", "astept"):
			text = io.text_lucrare(o)
			pas, rosu = io.pas, _("Oprește")
		elif io.faza == "caut":
			text = io.pas
		elif self.din_meniu and not o:
			text = self._text_stare()
			pas = io.mesaj
			rosu = _("Close")
		elif o:
			if self._fara_buton():
				# kernel step, NAND memory: nothing to confirm, only what the user can do
				text, pas = io.explicatie_oferta(o) or io.text_oferta(o), self._fara_buton()
				rosu = _("Close")
			elif self._loc_strain():
				# start guard: what happened above, good location below; otherwise text so far
				t = self._tinta_loc
				text, pas = IO.text_loc(t), ""
				pas = "\n".join(x for x in (pas, getattr(io, "explicatie_oferta", lambda o: "")(o)) if x)
				rosu = _("Close")
			else:
				text = io.text_oferta(o)
				# IMN0512A: on bridge, below what menus already show the offered version
				explicatie = io.explicatie_oferta(o) if hasattr(io, "explicatie_oferta") else ""
				pas = self.mesaj or io.mesaj or explicatie
				verde, rosu = _(IO.T_DA), _(IO.T_NU)
		else:
			text = self._text_stare()
			rosu = _("Close")
		# Full offer can be hidden in favor of the feed. Its reason remains
		# visible, without preventing package updates from the feed.
		originala = io.oferta or {}
		if io.faza == "liber" and originala.get("treapta") and (o or {}).get("fel") != "imagine":
			tinta = getattr(IO, "citeste_tinta_afisare", IO.citeste_tinta)()
			if tinta is not None and not tinta.get("bun"):
				pas = "\n".join(x for x in (pas, tinta.get("text"), tinta.get("ajutor"),
					getattr(io, "explicatie_oferta", lambda o: "")(originala)) if x)
		meniu = self.din_meniu and io.faza == "liber"
		self._buton("key_yellow", _(IO.T_ALTE) if meniu and IO.imagini_straine() else "")
		if meniu and not pas:
			pas = self._text_standby()
		self["text"].setText(text)
		self["pas"].setText(pas)
		self._buton("key_green", verde)
		self._buton("key_red", rosu)
		self._buton("key_blue", _("Schimbă") if meniu else "")

	def _arata_feed(self):
		A = IO._modul("HdsActualizari").actualizari
		self["pas"].setText(A.pas or A.mesaj or "")
		self._buton("key_green", "")
		self._buton("key_red", _("Close") if not A.rapid else "")
		self._buton("key_yellow", "")
		self._buton("key_blue", "")

	def _text_standby(self):
		v = IO.config_imagine().standby.value
		return "%s: %s" % (_(IO.T_STANDBY), _(dict(IO.VALORI_STANDBY).get(v, "")))

	def da(self):
		if self.taste_oprite or self.lucrez_feed or self.io.ocupat() or not self.oferta or self._fara_buton() or self._loc_strain():
			return
		self._jurnal("omul a ales Da")
		if self.oferta.get("fel") == "feed":
			if IO.porneste_feed(self.session):
				self.lucrez_feed = True
			else:
				self.mesaj = _("Așteaptă să se termine operația de acum.")
			return self._arata()
		self.mesaj = ""
		if IO.semn_oferta(self.oferta) != IO.semn_oferta(self.io.oferta):
			self.oferta = self.io.oferta
			return self._arata()
		self.io.porneste(versiune=self.oferta.get("versiune"), oferta=IO.semn_oferta(self.oferta))
		self._arata()

	def nu(self):
		if self.taste_oprite:
			return
		if self.io.faza in ("lucrez", "astept"):
			self.io.opreste()
			return self._arata()
		if self.io.faza == "scriu":
			return
		if self.io.faza == "liber":
			self._jurnal("omul a ales Nu acum")
			IO.amana_oferta(self.oferta)
		self.close()

	def iesire(self):
		if self.io.faza == "liber" and not getattr(self, "_inchis", False):
			self._jurnal("inchisa cu EXIT")
			if self._fara_buton():
				IO.amana_oferta(self.oferta)		# read, with nothing to answer: not again at every start
		self.close()

	def straine(self):
		if self.din_meniu and self.io.faza == "liber" and IO.imagini_straine():
			self.session.open(HdsImagineOnlineStraine)

	def standby(self):
		if not self.din_meniu or self.io.faza != "liber":
			return
		valori = [v for v, _t in IO.VALORI_STANDBY]
		acum = IO.config_imagine().standby.value
		IO.seteaza_standby(valori[(valori.index(acum) + 1) % len(valori)] if acum in valori else valori[0])
		self._arata()


def skinStraine(latime, inaltime):
	def x(v):
		return int(round(v * latime / 1920.0))

	def y(v):
		return int(round(v * inaltime / 1080.0))
	valori = {"fl": x(1200), "fh": y(700), "m": x(40), "cl": x(1120), "ly": y(25), "lh": y(490), "ih": y(56), "f": y(30), "ny": y(525),
		"nh": y(80), "fn": y(24), "by": y(620), "bl": x(265), "bh": y(56), "bf": y(26), "b2": x(325)}
	return """
	<screen name="HdsImagineOnlineStraine" position="center,center" size="%(fl)d,%(fh)d" title="Alte imagini">
		<widget name="lista" position="%(m)d,%(ly)d" size="%(cl)d,%(lh)d" font="Regular;%(f)d" itemHeight="%(ih)d" scrollbarMode="showOnDemand" />
		<widget name="nota" position="%(m)d,%(ny)d" size="%(cl)d,%(nh)d" font="Regular;%(fn)d" halign="left" valign="top" />
		<widget name="key_green" position="%(m)d,%(by)d" size="%(bl)d,%(bh)d" zPosition="1" font="Regular;%(bf)d" halign="center" valign="center" backgroundColor="#1f771f" transparent="0" />
		<widget name="key_red" position="%(b2)d,%(by)d" size="%(bl)d,%(bh)d" zPosition="1" font="Regular;%(bf)d" halign="center" valign="center" backgroundColor="#9f1313" transparent="0" />
	</screen>
	""" % valori


class HdsImagineOnlineStraine(Screen):
	"""Images given by plugins (Components/HdsImagineOnline.inregistreaza_imagini), by sections, each with its status. OK or
	GREEN: warning, with "No" selected; at Yes it starts the work, and the window below shows where it reached."""

	def __init__(self, session):
		try:
			marime = getDesktop(0).size()
			self.skin = skinStraine(marime.width(), marime.height())
		except Exception:
			self.skin = skinStraine(1920, 1080)
		Screen.__init__(self, session)
		self.setTitle(_(IO.T_ALTE))
		self.io = IO.imagine_online
		self.randuri = [{"local": True}]
		randuri, sectiune = [_("Instalează o imagine de pe USB")], None
		for x in IO.imagini_straine():
			if x["sectiune"] != sectiune:
				sectiune = x["sectiune"]
				randuri.append(sectiune)
				self.randuri.append(None)
			randuri.append("   %s  ·  %s" % (_(IO.T_NEVERIFICATA), IO.numele_strainei(x)))
			self.randuri.append(x)
		self["lista"] = MenuList(randuri)
		self["nota"] = Label("")
		self["key_green"] = Button(_(IO.T_INSTALEAZA))
		self["key_red"] = Button(_("Close"))
		self.onLayoutFinish.append(self._prima)
		self["actiuni"] = ActionMap(["OkCancelActions", "ColorActions"], {
			"ok": self.alege,
			"green": self.alege,
			"red": self.close,
			"cancel": self.close,
		}, -2)

	def _prima(self):
		self["lista"].moveToIndex(0)

	def alege(self):
		i = self["lista"].getSelectionIndex()
		x = self.randuri[i] if 0 <= i < len(self.randuri) else None
		if x is None:
			return
		if x.get("local"):
			from Screens.HdsSoftwareUpdate import HdsSoftwareUpdate
			self.session.open(HdsSoftwareUpdate)
			return
		from Screens.HdsPazaModel import HdsPazaModelIntrebare
		self.session.openWithCallback(lambda raspuns, ales=dict(x): self._dupa_avertisment(raspuns, ales),
			HdsPazaModelIntrebare, IO.text_avertisment_strain(x),
			_(IO.T_STRAINA_TITLU), da=_(IO.T_STRAINA_DA), implicit_da=False, randuri_mesaj=9, randuri_tehnic=3)

	def _dupa_avertisment(self, raspuns, ales):
		if not raspuns or not getattr(self, "io", None):
			return
		if self.io.porneste_straina(ales["id"], confirmat=True):
			return self.close()
		self["nota"].setText(self.io.mesaj)
