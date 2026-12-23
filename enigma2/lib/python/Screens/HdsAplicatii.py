# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsAplicatii.py: "Apps" menu (0.7.5, main menu, date/menu.xml), like on smart TVs: card grid 16:9, how many
# COLUMNS per row and RANDURI_VIZIBILE rows on screen (Stitch design, interface project, "Apps (TV Smart
# Launcher)" screen). Everything at a glance: title, grid, bar with the description of the selected app (the
# row that doesn't fit scrolls) and keys. OK
#   action of the card: Start (shortcut in the image navigator, app installed via its plugin; EXIT from the app
#           returns here) or, on an uninstalled app from the feed, Install; MENU Start /
#   Update / Uninstall (apps from the feed), move card (left, right), hide it, or show hidden ones again; EXIT
#           back to menu. Store (round 2): status
#   of apps from the feed
# (Installed / Update available / Available) comes from the image's opkg catalog, read on a thread at opening
# (until then, installed ones are seen, after the plugin folder); installation, update and deletion go
# through the Extensions window (Screens/HdsExtensii.HdsExtensiiActiune: confirmation with source, version
# and size, then progress), with layouts from Components/HdsExtensiiLucru. List, order, hiding and
# moving in the grid are in Components/HdsAplicatii.py (tests on PC); web pair is /tv-apps
# (HdsWebControl/aplicatii_tv_web.py), with the same cards and same settings. Skin:
# HdsAplicatii block in the chosen theme, otherwise the one below, made according to screen size (1920x1080 or
# 1280x720), only with "Regular" font (works with any theme) and colors written directly (Classic theme's).

import os
from enigma import eTimer, getDesktop, gRGB

from Screens.Screen import Screen


def deschideExtensii(session):
	from Screens.HdsExtensii import HdsExtensii
	session.open(HdsExtensii, fila="instalate")

from Screens.ChoiceBox import ChoiceBox
from Screens.MessageBox import MessageBox
from Components.ActionMap import ActionMap
from Components.Label import Label
from Components.Pixmap import Pixmap
from Components.Sources.StaticText import StaticText
from Components import HdsAplicatii as A
from Components import HdsGrilaDerulare as GD


def N_(text):
	return text


FOND = "#00101828"
CULOARE_STARE = {A.INSTALAT: "#00a8b3c7", A.ACTUALIZARE: "#00f5b83d", A.DISPONIBIL: "#004fd18b",
	A.CERE_NAVIGATOR: "#004fd18b", A.NU_INCAPE: "#00f5b83d"}
TEXTE_ACTIUNI = {
	"porneste": N_("Pornește"),
	"instaleaza": N_("Instalează"),
	"actualizeaza": N_("Actualizează"),
	"dezinstaleaza": N_("Dezinstalează"),
	"instaleaza-widevine": N_("Instalează modulul Widevine"),
	"instaleaza-navigator": N_("Instalează navigatorul web"),
}
CHIHLIMBAR = "#00f5b83d"


def _culoare(text):
	"""#RRGGBB -> gRGB (without transparency)."""
	try:
		v = int(text.lstrip("#"), 16)
	except (AttributeError, ValueError):
		v = 0x374EA1
	return gRGB((v >> 16) & 0xFF, (v >> 8) & 0xFF, v & 0xFF)


def geometrie(latime, inaltime):
	"""Card positions (x, y, w, h) for the COLUMNS x RANDURI_VIZIBILE slots, at screen size."""
	def x(v):
		return int(round(v * latime / 1920.0))

	def y(v):
		return int(round(v * inaltime / 1080.0))
	locuri = []
	for r in range(A.RANDURI_VIZIBILE):
		for c in range(A.COLOANE):
			locuri.append((x(72 + c * (420 + 32)), y(196 + r * 318), x(420), y(236)))
	return locuri, x, y


def skinAplicatii(latime, inaltime):
	locuri, x, y = geometrie(latime, inaltime)
	b = max(2, x(5))
	w = []
	for k, (cx, cy, cl, ch) in enumerate(locuri):
		w.append('<widget name="rama%d" position="%d,%d" size="%d,%d" backgroundColor="%s" zPosition="1" />'
			% (k, cx - b, cy - b, cl + 2 * b, ch + 2 * b, CHIHLIMBAR))
		w.append('<widget name="card%d" position="%d,%d" size="%d,%d" backgroundColor="%s" zPosition="2" />'
			% (k, cx, cy, cl, ch, FOND))
		# A PNG retains its native dimensions. Fit it inside a square above the two-line caption.
		latura = min(cl, ch - y(76))
		w.append('<widget name="poza%d" position="%d,%d" size="%d,%d" scale="scaleCenter" transparent="1" alphatest="blend" zPosition="3" />'
			% (k, cx + (cl - latura) // 2, cy + y(4), latura, latura))
		w.append('<widget name="nume%d" position="%d,%d" size="%d,%d" font="Regular;%d" halign="center" valign="center" '
			'foregroundColor="#00ffffff" transparent="1" zPosition="4" />'
			% (k, cx + x(6), cy + ch - y(70), cl - x(12), y(70), y(27)))
		w.append('<widget name="stare%d" position="%d,%d" size="%d,%d" font="Regular;%d" halign="center" valign="center" '
			'noWrap="1" fontScale="width;-5" foregroundColor="#00a8b3c7" backgroundColor="%s" transparent="1" zPosition="2" />'
			% (k, cx, cy + ch + y(10), cl, y(36), y(24), FOND))
	return """
	<screen name="HdsAplicatii" position="0,0" size="%(l)d,%(i)d" flags="wfNoBorder" backgroundColor="%(fond)s" title="Aplicații">
		<widget source="titlu" render="Label" position="%(mx)d,%(ty)d" size="%(tl)d,%(th)d" font="Regular;%(tf)d" halign="left" valign="center" foregroundColor="#00f2f4f8" backgroundColor="%(fond)s" transparent="1" />
		<eLabel position="%(mx)d,%(ly)d" size="%(ll)d,%(lh)d" backgroundColor="%(chi)s" />
		<widget source="subtitlu" render="Label" position="%(sx)d,%(ty)d" size="%(sl)d,%(th)d" font="Regular;%(sf)d" halign="right" valign="center" noWrap="1" foregroundColor="#00a8b3c7" backgroundColor="%(fond)s" transparent="1" />
		%(carduri)s
		<widget name="gol" position="%(mx)d,%(gy)d" size="%(bl)d,%(gh)d" font="Regular;%(bf)d" halign="center" valign="center" foregroundColor="#00e1e7f0" backgroundColor="%(fond)s" transparent="1" zPosition="3" />
		<widget name="extensii" position="%(mx)d,%(ey)d" size="%(bl)d,%(eh)d" font="Regular;%(bf)d" halign="center" valign="center" foregroundColor="#00e1e7f0" backgroundColor="#0023344b" />
		<eLabel position="%(mx)d,%(by)d" size="%(bl)d,%(bh)d" backgroundColor="#001b2436" />
		<widget source="descriere" render="Label" position="%(dx)d,%(by)d" size="%(dl)d,%(bh)d" font="Regular;%(bf)d" halign="left" valign="center" noWrap="1" foregroundColor="#00f3e3c3" backgroundColor="#001b2436" transparent="1" zPosition="1" />
		<widget source="taste" render="Label" position="%(mx)d,%(jy)d" size="%(bl)d,%(jh)d" font="Regular;%(jf)d" halign="left" valign="center" noWrap="1" foregroundColor="#00e1e7f0" backgroundColor="%(fond)s" transparent="1" />
	</screen>""" % {
		"l": latime, "i": inaltime, "fond": FOND, "chi": CHIHLIMBAR,
		"mx": x(72), "ty": y(46), "tl": x(700), "th": y(72), "tf": y(52),
		"ly": y(122), "ll": x(110), "lh": max(2, y(5)),
		"sx": x(800), "sl": x(1048), "sf": y(26),
		"carduri": "\n\t\t".join(w),
		"gy": y(300), "gh": y(200),
		"ey": y(815), "eh": y(56),
		"by": y(887), "bl": x(1776), "bh": y(64), "bf": y(28), "dx": x(96), "dl": x(1728),
		"jy": y(974), "jh": y(50), "jf": y(26),
	}


def deschideEliminare(session, gata, plan):
	"""Same transaction window, with Yes and No."""
	from Screens.HdsExtensii import HdsExtensiiActiune

	class EliminareAplicatie(HdsExtensiiActiune):
		def _butoane(self, texte, ales=0):
			if self.faza == 'confirmare':
				texte = [_("Da"), _("Nu")]
			return HdsExtensiiActiune._butoane(self, texte, ales)

	session.openWithCallback(gata, EliminareAplicatie, plan)


class HdsAplicatii(Screen):
	"""Apps grid; `*arguments` come from the menu (date/menu.xml) and are not used."""

	def __init__(self, session, *argumente):
		s = getDesktop(0).size()
		self.skin = skinAplicatii(s.width(), s.height())
		self.latura = geometrie(s.width(), s.height())[0][0][3] - int(round(76 * s.height() / 1080.0))
		Screen.__init__(self, session)
		self.setTitle(_("Aplicații"))
		self["titlu"] = StaticText(_("Aplicații"))
		self["subtitlu"] = StaticText(_("Pe tot ecranul, cu telecomanda"))
		self["descriere"] = StaticText("")
		self["taste"] = StaticText(_("OK: deschide    MENU: mai multe    EXIT: înapoi"))
		self["gol"] = Label("")
		self["extensii"] = Label(_("Toate extensiile instalate"))
		self.peExtensii = False
		self._planInLucru = False
		self["derulare"] = GD.componenta()
		self.locuri = A.COLOANE * A.RANDURI_VIZIBILE
		for k in range(self.locuri):
			self["rama%d" % k] = Label("")
			self["card%d" % k] = Label("")
			self["poza%d" % k] = Pixmap()
			self["nume%d" % k] = Label("")
			self["stare%d" % k] = Label("")
		self.aplicatii = []
		self.ales = 0
		self.inceput = 0      # first visible row
		self.video = None     # WebKit-ul are video? (aflat la deschidere)
		self.catalog = None   # opkg catalog (Components/HdsPachete), read on a thread
		self._poze = {}       # image path -> pixmap (at card size), while the screen is open
		self.ceas = eTimer()
		self.ceas.callback.append(self._asteaptaCatalogul)
		self["actiuni"] = ActionMap(["OkCancelActions", "DirectionActions", "MenuActions"], {
			"ok": self.ok,
			"cancel": self.close,
			"up": lambda: self.misca("sus"),
			"down": lambda: self.misca("jos"),
			"left": lambda: self.misca("stanga"),
			"right": lambda: self.misca("dreapta"),
			"menu": self.meniu,
			# RUP6 (AS52): keymap.xml sends to DirectionActions and held key (upRepeated...) and release (upUp...);
			# without them ActionMap wrote "unknown action ... typo in keymap?" at every arrow. I return 0 (untreated),
			# as before: arrows move the same, nothing changes for other maps.
			"upRepeated": lambda: 0,
			"downRepeated": lambda: 0,
			"leftRepeated": lambda: 0,
			"rightRepeated": lambda: 0,
			"upUp": lambda: 0,
			"downUp": lambda: 0,
			"leftUp": lambda: 0,
			"rightUp": lambda: 0,
		}, -1)
		self.onLayoutFinish.append(self._laInceput)
		self.onClose.append(self.ceas.stop)
		# NVM: after installing the navigator (started from its card) the grid rebuilds itself: the card switches to Installed and the
		# shortcuts that start with it appear
		try:
			from Components import HdsLimbaRestaurare as _R
			_R.laNavigatorInstalat(self._dupaNavigator)
			self.onClose.append(lambda: _R.faraNavigatorInstalat(self._dupaNavigator))
		except ImportError:
			pass

	def _laInceput(self):
		self.catalog = A.catalogAcum()
		self.reumple()
		if self.catalog is None:
			self.ceas.start(400, False)

	def _dupaNavigator(self):
		self.reumple("navigator")

	def _asteaptaCatalogul(self):
		if A.catalogInLucru():
			return
		self.ceas.stop()
		self.catalog = A.catalogAcum()
		self.reumple()

	# ------------------------------------------------ drawing

	def reumple(self, id_ales=None):
		if self.video is None:
			self.video = A.areVideo()
		if id_ales is not None:
			self.peExtensii = False
		elif self.aplicatii:
			id_ales = self.aplicatii[min(self.ales, len(self.aplicatii) - 1)]["id"]
		self.aplicatii = A.listaPentruOm(catalog=self.catalog)
		ids = [a["id"] for a in self.aplicatii]
		self.ales = ids.index(id_ales) if id_ales in ids else min(self.ales, max(0, len(ids) - 1))
		self.deseneaza()

	def _titlu(self, a):
		return _(a["titlu"]) if a.get("titlu_tradus") else a["titlu"]

	def _ytNativ(self, a):
		"""YTN1: the YouTube card opens the native screen (no browser, so no note about the browser's video)"""
		if a.get("id") != "youtube":
			return False
		try:
			from Screens import HdsYouTube as YTN
			if YTN.nativDinAplicatii():
				return True
		except Exception:
			return False
		# YTN9: without the navigator with which the shortcut would start, the card opens the entire native screen
		try:
			return not os.path.exists(A.program(a, os.path.exists)[1])
		except Exception:
			return True

	def _textStare(self, a):
		s = a.get("stare")
		if self._ytNativ(a):
			return _("Instalat")
		if A.fel(a) == A.FEL_SCURTATURA and s != A.CERE_WIDEVINE:
			nota = A.stare(a, self.video)
			return _(nota) if nota else _("Instalat")
		text = _(A.TEXTE_STARE.get(s, ""))
		if s == A.CERE_NAVIGATOR:
			# NAV8: size and where it installs (internal memory or USB stick)
			text += A.sufixNavigator(s)
		if s == A.DISPONIBIL:
			p = A.pachetDinCatalog(a, self.catalog)
			if p is not None and p.marime:
				try:
					from Components.HdsPachete import marime_text
					text += " · " + marime_text(p.marime)
				except ImportError:
					pass
		return text

	def _pixmap(self, cale):
		if cale not in self._poze:
			try:
				from Tools.LoadPixmap import LoadPixmap
				ptr = None
				if os.path.dirname(cale) == A.DOSAR_POSTERE:
					import skin
					if hasattr(skin, "incarcaPixmapScalat"):
						ptr = skin.incarcaPixmapScalat(cale, self.latura, self.latura, getDesktop(0))
				self._poze[cale] = ptr or LoadPixmap(cale)
			except Exception as e:
				print("[HdsAplicatii] poza %s: %s" % (cale, e))
				self._poze[cale] = None
		return self._poze[cale]

	def deseneaza(self):
		n = len(self.aplicatii)
		self.inceput = A.primulRandVazut(self.ales, self.inceput)
		total = (n + A.COLOANE - 1) // A.COLOANE
		self.inceput = min(self.inceput, max(0, total - A.RANDURI_VIZIBILE))
		s = GD.stare(total, A.RANDURI_VIZIBILE, self.inceput)
		self.inceput = s["inceput"]
		locuri, x, y = geometrie(getDesktop(0).size().width(), getDesktop(0).size().height())
		# We measure the theme cards, if they are already positioned.
		instante = [getattr(self["card%d" % k], "instance", None) for k in range(self.locuri)]
		if all(instante):
			dreapta = max(w.position().x() + w.size().width() for w in instante)
			sus = min(w.position().y() for w in instante)
			jos = max(w.position().y() + w.size().height() for w in instante)
		else:
			dreapta = max(cx + cl for cx, cy, cl, ch in locuri)
			sus, jos = locuri[0][1], locuri[-1][1] + locuri[-1][3]
		self["derulare"].actualizeaza(total, A.RANDURI_VIZIBILE, self.inceput,
			(dreapta + x(8), sus, x(30), jos - sus))
		# Keep the last card index while the separate footer has focus.
		footer = self["extensii"].instance
		focus = self.peExtensii or not n
		if footer:
			footer.setBackgroundColor(_culoare(CHIHLIMBAR if focus else "23344b"))
			footer.setForegroundColor(_culoare(FOND if focus else "e1e7f0"))
		primul = self.inceput * A.COLOANE
		for k in range(self.locuri):
			i = primul + k
			rama, card, stare = self["rama%d" % k], self["card%d" % k], self["stare%d" % k]
			poza, nume = self["poza%d" % k], self["nume%d" % k]
			if i < n:
				a = self.aplicatii[i]
				titlu = self._titlu(a)
				if a.get("_plugin") is not None:
					from Screens.HdsExtensii import icoanaRand
					pm = icoanaRand("plugin", a["_plugin"], "extensii", 160, self.latura)
				else:
					cale = A.pozaPentru(a)
					pm = self._pixmap(cale) if cale else None
				if pm is None:
					pm = self._pixmap(A.icoanaGenerica())
				if pm is not None and poza.instance:
					poza.instance.setPixmap(pm)
					poza.show()
				else:
					poza.hide()
				nume.setText(titlu)
				nume.show()
				stare.setText(self._textStare(a))
				if stare.instance:
					stare.instance.setForegroundColor(_culoare(CULOARE_STARE.get(a.get("stare"), "#a8b3c7")[-6:]))
				card.show()
				stare.show()
				if i == self.ales and not focus:
					rama.show()
				else:
					rama.hide()
			else:
				for w in (card, stare, rama, poza, nume):
					w.hide()
		if n:
			self["gol"].setText("")
			a = self.aplicatii[self.ales]
			if focus:
				self["descriere"].setText(_("Deschizi extensiile instalate pe receptor."))
			elif self._ytNativ(a):
				from Screens import HdsYouTube as YTN
				self["descriere"].setText(_(YTN.T_DESCRIERE))
			else:
				self["descriere"].setText(A.descriereIntreaga(a, _, self.video))
		else:
			ascunse = len(A.listaPentruOm(cu_ascunse=True, catalog=self.catalog))
			self["gol"].setText(_("Toate aplicațiile sunt ascunse. MENU: arată-le din nou.") if ascunse else
				_("Nicio aplicație instalată."))
			self["descriere"].setText("")

	# ------------------------------------------------ keys

	def misca(self, directie):
		if not self.aplicatii:
			return
		if self.peExtensii:
			if directie != "sus":
				return
			self.peExtensii = False
		else:
			dest = A.misca(self.ales, len(self.aplicatii), directie)
			self.peExtensii = directie == "jos" and dest == self.ales and bool(self["extensii"].instance)
			self.ales = dest
		self.deseneaza()

	def ok(self):
		if self.peExtensii or not self.aplicatii:
			deschideExtensii(self.session)
			return
		a = self.aplicatii[self.ales]
		actiuni = A.actiuni(a, a.get("stare"))
		if actiuni:
			self.fa(actiuni[0], a)

	# ------------------------------------------------ mouse (USB and web panel, Components/HdsMouseEcran)

	def _cardSub(self, x, y):
		"""Return the visible slot, self.locuri for the footer, or None, using the active skin bounds."""
		if x is None or y is None:
			return None
		for k in range(self.locuri + 1):
			key = "extensii" if k == self.locuri else "card%d" % k
			inst = getattr(self.get(key), "instance", None)
			if inst is None:
				continue
			try:
				if not inst.isVisible():
					continue
				p, s = inst.getAbsolutePosition(), inst.size()
				if p.x() <= x < p.x() + s.width() and p.y() <= y < p.y() + s.height():
					return k
			except Exception:
				continue
		return None

	# OK on these cards starts an installation without another confirmation window (navigator from feed): with mouse, first click
	# only selects the card, second (on the chosen card) does OK, like in settings; others have their own window (Extensions,
	# Widevine license)
	DOI_PASI_MOUSE = ("instaleaza-navigator",)

	def hdsGestMouse(self, fel, x=None, y=None, clicuri=1, pasi=0, **_rest):
		"""Clicking on a card selects it and does what OK does (starts the app; installing an app from the feed
		and Widevine go through their confirmation window), like on smart TVs; on the navigator card to be installed
		(DOI_PASI_MOUSE) the first click only selects it. Clicking next to cards does nothing. Wheel, right click (EXIT)
		and wheel click (MENU) follow the usual mouse path (None): without lists, they are the grid's UP/DOWN,
		EXIT and MENU keys."""
		if fel == "rotita":
			for _i in range(min(abs(int(pasi)), 12)):
				self.misca("dreapta" if pasi > 0 else "stanga")
			return {"facut": "derulare", "ecran": type(self).__name__, "rand": self.ales}
		if fel not in ("clic", "dublu"):
			return None
		rez = {"facut": "nimic", "ecran": self.__class__.__name__}
		k = self._cardSub(x, y)
		if k == self.locuri:
			self.peExtensii = True
			self.deseneaza()
			self.ok()
			rez.update(facut="ok", nume="extensii")
			return rez
		i = None if k is None else self.inceput * A.COLOANE + k
		if i is None or i >= len(self.aplicatii):
			return rez
		a = self.aplicatii[i]
		rez.update(rand=i, nume=a["id"])
		if i != self.ales or self.peExtensii:
			self.peExtensii = False
			self.ales = i
			self.deseneaza()
			if (A.actiuni(a, a.get("stare")) or [None])[0] in self.DOI_PASI_MOUSE:
				rez["facut"] = "selectie"
				return rez
		rez["facut"] = "ok"
		self.ok()
		return rez

	def deschide(self):
		"""Starts the chosen app (OK on an installed app)."""
		if self.aplicatii:
			self.fa("porneste", self.aplicatii[self.ales])

	def fa(self, actiune, a):
		if actiune in ("porneste", "instaleaza-navigator") and self._ytNativ(a):
			# YTN1 (0.8.0): the native YouTube screen (no browser, so nothing to install on MIPS) on weak receivers,
			# or always when chosen in its MENU
			from Screens import HdsYouTube as YTN
			self.session.openWithCallback(lambda *r: self.reumple(a["id"]), YTN.HdsYouTube)
			return
		if actiune == "instaleaza-navigator":
			if A.alegeLocul(self.session, lambda: self.reumple(a["id"])):
				return
			text = A.instaleazaNavigator(self.session)
			self._mesaj(_(A.TEXT_NAVIGATOR_PORNIT) if text is None else text)
			return
		if actiune == "instaleaza-widevine":
			eroare = A.instaleazaWidevine(self.session, lambda *r: self.reumple(a["id"]))
			if eroare:
				self._mesaj(_(eroare))
			return
		if actiune == "porneste":
			if A.fel(a) == A.FEL_SCURTATURA:
				from Plugins.Extensions.HdsNavigator.ecrane import HdsNavigatorEcran
				from Plugins.Extensions.HdsNavigator import lansator as L
				self.session.openWithCallback(lambda *r: self.reumple(a["id"]), HdsNavigatorEcran, L.MOD_APLICATIE,
					a["url"], None, a)
				return
			eroare = A.porneste(self.session, a)
			if eroare:
				self._mesaj(_(eroare), MessageBox.TYPE_ERROR)
			return
		self._planOpkg(actiune, a)

	# ------------------------------------------------ installation, update, deletion (Extensions path)

	def _mesaj(self, text, fel=None):
		self.session.open(MessageBox, text, MessageBox.TYPE_INFO if fel is None else fel, timeout=8)

	def _planOpkg(self, actiune, a):
		from Components import HdsExtensiiLucru as L
		from Components.Ipkg import opkgArguments, opkgProgram
		if self.catalog is None:
			self._mesaj(_("Se citește lista extensiilor. Încearcă din nou peste câteva secunde."))
			return
		p = A.pachetDinCatalog(a, self.catalog)
		if p is None:
			self._mesaj(_("Aplicația nu e în lista extensiilor. Descarcă lista din Extensii și încearcă din nou."))
			return
		motiv = L.motivOcupat(None, opkgProgram)
		if motiv is not None:
			self._mesaj(motiv[0])
			return
		if actiune == "instaleaza":
			plan, eroare = L.planInstalare(self.catalog, p, opkgArguments, self._nota(L))
		elif actiune == "actualizeaza":
			plan, eroare = L.planActualizare(self.catalog, [p], opkgArguments, self._nota(L))
		else:
			self._cerePlanEliminare(a, L, opkgArguments)
			return
		self._arataPlan(actiune, a, plan, eroare, L)

	def _cerePlanEliminare(self, a, L, argumente):
		# EXD2212A: the plan reads the file lists of all the installed packages: seconds on a slow receiver, so on a thread
		if self._planInLucru:
			return
		self._planInLucru = True
		self["descriere"].setText(_("Se citesc fișierele..."))
		catalog, aplicatii = self.catalog, list(A.toate())

		def gata(rezultat):
			self._planInLucru = False
			if getattr(self, "session", None) is None:
				return  # closed meanwhile
			self.deseneaza()
			if not self.execing or self.session.current_dialog is not self:
				return  # the user went on to something else
			plan, eroare = rezultat
			self._arataPlan("dezinstaleaza", a, plan, eroare, L)

		def esec(motiv):
			print("[HdsAplicatii] planul de eliminare: %s" % motiv.getErrorMessage())
			gata((None, (_("Evidența opkg nu poate fi verificată: %s") % motiv.type.__name__, "rau")))
		from twisted.internet.threads import deferToThread
		deferToThread(A.planDezinstalare, a, catalog, L=L, argumente=argumente, aplicatii=aplicatii).addCallbacks(gata, esec)

	def _arataPlan(self, actiune, a, plan, eroare, L):
		if plan is None:
			if getattr(eroare, "imagine", None):
				# 0.7.6 (EX2): app requires a newer image version: same window as in Extensions, with Software
				# Update button (the whole set), nothing installed piece by piece
				from Screens.HdsExtensii import spreActualizare
				spreActualizare(self.session, eroare)
			elif eroare is not None:
				self._mesaj(eroare[0], MessageBox.TYPE_ERROR)
			return
		plan.setdefault("titluri", L.titluri(self.catalog))
		if actiune == "dezinstaleaza":
			deschideEliminare(self.session, lambda schimbat=False: self._dupaActiune(a["id"], True), plan)
			return
		from Screens.HdsExtensii import HdsExtensiiActiune
		self.session.openWithCallback(lambda schimbat=False: self._dupaActiune(a["id"], schimbat), HdsExtensiiActiune, plan)

	def _nota(self, L):
		catalog = self.catalog

		def nota(pachete):
			externe = ["„%s”" % n for n, _a in L.surseExterne(catalog, pachete)]
			if not externe:
				text = L.notaFeedExtern(catalog, pachete)
				if text:
					return text
				return _("Verificat de HD Satelit.") if L.culoareNota(catalog, pachete) == "bun" else ""
			return _("Nu este verificată de HD Satelit. Vine din feedul %s.") % ", ".join(externe)
		return nota

	def _dupaActiune(self, id_, schimbat=False):
		if not schimbat:
			return
		# opkg changed something: catalog is read again (on thread), then the grid
		self.catalog = A.catalogAcum()
		self.reumple(id_)
		if self.catalog is None:
			self.ceas.start(400, False)

	# ------------------------------------------------ MENU

	def meniu(self):
		toate = A.listaPentruOm(cu_ascunse=True, catalog=self.catalog)
		ascunse = len(toate) - len(self.aplicatii)
		lista = []
		if self.aplicatii and not self.peExtensii:
			a = self.aplicatii[self.ales]
			titlu = self._titlu(a)
			for x in A.actiuni(a, a.get("stare")):
				lista.append((_(TEXTE_ACTIUNI[x]), x))
			lista.append((_("Eliminare și spațiu..."), "info-eliminare"))
			if A.fel(a) == A.FEL_SCURTATURA:
				lista.append((_("Deschide cu..."), "browser-aplicatie"))
			if a.get("id") == "youtube":
				# YTN1: how the card opens (native screen or the youtube.com/tv page), on every receiver
				try:
					from Screens import HdsYouTube as YTN
					lista.append((_("YouTube din Aplicații: %s") % _(YTN.config.plugins.hdsyoutube.deschide.getText()), "youtube-deschide"))
				except Exception as e:
					print("[HdsAplicatii] native YouTube: %s" % e)
			if self.ales > 0:
				lista.append((_("Mută la stânga"), "stanga"))
			if self.ales < len(self.aplicatii) - 1:
				lista.append((_("Mută la dreapta"), "dreapta"))
			lista.append((_("Ascunde aplicația"), "ascunde"))
		else:
			titlu = _("Aplicații")
		if ascunse:
			lista.append((_("Arată toate aplicațiile (%d ascunse)") % ascunse, "arata"))
		if A.pluginuriPentruAplicatii():
			lista.append((_("Adaugă un plugin favorit"), "plugin-favorit"))
		if len(A.browsereDisponibile()) == 2:
			lista.append((_("Browserul aplicațiilor"), "browser-general"))
		if not any(x[1] == "instaleaza-widevine" for x in lista):
			lista.append((_(TEXTE_ACTIUNI["instaleaza-widevine"]), "widevine-direct"))
		if not lista:
			return
		self.session.openWithCallback(self._dupaMeniu, ChoiceBox, title=titlu, list=lista)

	def _dupaMeniu(self, ales=None):
		if not ales:
			return
		cheie = ales[1]
		a = self.aplicatii[self.ales] if self.aplicatii and not self.peExtensii else None
		id_ = a["id"] if a else None
		if cheie == "widevine-direct":
			eroare = A.instaleazaWidevine(self.session, lambda *r: self.reumple(id_))
			if eroare:
				self._mesaj(_(eroare))
		elif cheie in ("browser-general", "browser-aplicatie"):
			self._alegeBrowser(a if cheie == "browser-aplicatie" else None)
		elif cheie == "plugin-favorit":
			favorite = A.listaId(A.initConfig().favorite.value)
			lista = [(x["titlu"], x["id"]) for x in A.pluginuriPentruAplicatii() if x["id"] not in favorite]
			def gata(alegere=None):
				if alegere and A.salveazaPluginFavorit(alegere[1]):
					self.reumple(alegere[1])
			self.session.openWithCallback(gata, ChoiceBox, title=_("Adaugă un plugin favorit"), list=lista)
		elif cheie == "info-eliminare" and a:
			self._mesaj(A.notaEliminare(a))
		elif cheie in TEXTE_ACTIUNI and a:
			self.fa(cheie, a)
		elif cheie in ("stanga", "dreapta") and id_:
			# neighbor slot seen, even if a hidden one or one not currently shown stands between them
			vecin = self.aplicatii[self.ales + (-1 if cheie == "stanga" else 1)]["id"]
			A.schimbaSiSalveaza(id_, vecin)
			self.reumple(id_)
		elif cheie == "ascunde" and id_:
			A.ascundeSiSalveaza(id_)
			self.reumple()
		elif cheie == "arata":
			A.arataToate()
			self.reumple(id_)
		elif cheie == "youtube-deschide":
			from Screens import HdsYouTube as YTN
			element = YTN.config.plugins.hdsyoutube.deschide

			def gata(alegere=None):
				if alegere:
					element.value = alegere[1]
					element.save()
					YTN.config.plugins.hdsyoutube.save()
					self.reumple(id_)
			valori = [v for v, _t in element.choices.choices]
			self.session.openWithCallback(gata, ChoiceBox, title=_("YouTube"), list=[(_(t), v) for v, t in element.choices.choices],
				selection=valori.index(element.value) if element.value in valori else 0)

	def _alegeBrowser(self, a=None):
		if a and A.motorObligatoriu(a):
			self._mesaj(A.notaBrowser(a, _))
			return
		if a is None and len(A.browsereDisponibile()) != 2:
			return
		id_ = a["id"] if a else None
		ales = A.preferintaBrowser(id_) if a else A.browserGeneral()
		lista = [(text, motor) for motor, text in A.alegeriBrowser(a is not None, id_, _)]

		def salveaza(alegere=None):
			if alegere:
				A.salveazaBrowser(alegere[1], id_)
				self.reumple(id_)

		selectie = next((i for i, x in enumerate(lista) if x[1] == ales), 0)
		self.session.openWithCallback(salveaza, ChoiceBox,
			title=_("Deschide cu...") if a else _("Browserul aplicațiilor"), list=lista, selection=selectie)
