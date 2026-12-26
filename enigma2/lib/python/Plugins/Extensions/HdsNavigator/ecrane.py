# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# ecrane.py: web browser screens on the TV.
#
# HdsNavigatorEcran: the full-screen window that keeps the browser open. Until the first page it shows progress (CAM
# interface is searched, browser starts, page loads, with bar); then the browser (another process) has the screen
# and remote control (lansator.py). Windows requested by the page or remote control are opened by it too, over
# the hidden browser: keyboard (VirtualKeyBoard, with dots instead of letters for passwords), address
# bar, user and password, alert/confirm/prompt, list of a <select>, browser menu, favorites, settings. After each,
# the browser gets the screen back (Navigator.resume).
#
# Application mode (0.7.5, "Applications" menu, Screens/HdsAplicatii.py): a shortcut from Components/HdsAplicatii.py,
# full screen, with its profile, agent and key map (launcher.MOD_APLICATIE); EXIT closes it and returns the grid.
#
# Two modes: MOD_CAM (button in the CAM screen: only the address of the CAM web interface, found at runtime
# by Components/HdsInterfeteCam.py, nothing on disk) and MOD_OBISNUIT ("Web browser" menu: any address, home
# page, favorites, profile).
#
# CAM mode (0.2.8): Blue button in "Conditional Access Modules" (Screens/CamSetup.py) and "Open on
# TV" from web pages /conditional-access and /browser. When the CAM page asks for user and password, the screen
# responds first, with data read on the receiver (intrare_cam.py), without any window; if they are not found or do not
# work, the user writes them in the keyboard. Without CAM on or without web page: only the message (without the QR code).
#
# The browser (hds-navigator package) comes with the image. If it is still missing (e.g., in the emulator) or cannot be
# used: a message, and in CAM mode reserve, a QR code to the "CAM Interfaces" page in the web interface
# (HdsNavigatorRezerva). Nothing is installed from here: the image has no online feed.
#
# Skins: HdsNavigator* blocks in the chosen skin, otherwise the skins below, rendered at startup based on screen
# size (1920x1080 or 1280x720), using only the "Regular" font and hardcoded colors.

import os

from enigma import eTimer, getDesktop, eSize

from Screens.Screen import Screen
from Screens.MessageBox import MessageBox
from Screens.ChoiceBox import ChoiceBox
from Screens.VirtualKeyBoard import VirtualKeyBoard
from Components.ActionMap import ActionMap
from Components.Label import Label
from Components.MenuList import MenuList
from Components.Sources.StaticText import StaticText
from Components.Sources.CanvasSource import CanvasSource
from Components.ConfigList import ConfigListScreen
from Components.config import getConfigListEntry, ConfigNothing

from . import lansator as L
from . import setari as S

# browser UID in application mode (lansator.argumente: --user only in HbbTV mode, so root)
UID_NAVIGATOR_APLICATIE = 0

TERMEN_CAUTARE_S = 10      # searching for CAM interface (HdsInterfeteCam: at most 8 s)
PAS_CAUTARE_MS = 250
_panouri_cam = {}          # a single opening per session, including while waiting for
# HTTP CAM mode: reasons why the QR code to /interfaces-cam is not shown (no CAM running, CAM has no web page):
# there would be nothing to open, so only the message remains, on the progress screen (OK or EXIT close it)
MOTIVE_FARA_REZERVA = ("fara-cam", "fara-web", "web-nu-raspunde", "modul-schimbat")


def _scara(latime, inaltime):
	def x(v):
		return int(round(v * latime / 1920.0))

	def y(v):
		return int(round(v * inaltime / 1080.0))
	return x, y


def skinEcran(latime, inaltime):
	"""Full-screen window, with progress card in the middle."""
	x, y = _scara(latime, inaltime)
	cl, ch = x(1200), y(470)
	cx, cy = (latime - cl) // 2, (inaltime - ch) // 2
	return """
	<screen name="HdsNavigatorEcran" position="0,0" size="%(l)d,%(i)d" flags="wfNoBorder" backgroundColor="#00101828" title="Navigator web">
		<eLabel position="%(cx)d,%(cy)d" size="%(cl)d,%(ch)d" backgroundColor="#001c2638" zPosition="1" />
		<eLabel position="%(cx)d,%(cy)d" size="%(cl)d,%(linie)d" backgroundColor="#00f5b83d" zPosition="2" />
		<widget source="titlu" render="Label" position="%(tx)d,%(ty)d" size="%(tl)d,%(th)d" font="Regular;%(tf)d" halign="center" valign="center" foregroundColor="#00f2f4f8" backgroundColor="#001c2638" transparent="1" zPosition="3" />
		<widget source="pas" render="Label" position="%(tx)d,%(py)d" size="%(tl)d,%(ph)d" font="Regular;%(pf)d" halign="center" valign="center" foregroundColor="#00e1e7f0" backgroundColor="#001c2638" transparent="1" zPosition="3" />
		<eLabel name="pista" position="%(bx)d,%(by)d" size="%(bl)d,%(bh)d" backgroundColor="#002a3350" zPosition="3" />
		<widget name="umplere" position="%(bx)d,%(by)d" size="%(bl)d,%(bh)d" backgroundColor="#00f5b83d" zPosition="4" />
		<widget source="nota" render="Label" position="%(tx)d,%(ny)d" size="%(tl)d,%(nh)d" font="Regular;%(nf)d" halign="center" valign="top" foregroundColor="#00f5b83d" backgroundColor="#001c2638" transparent="1" zPosition="3" />
		<widget source="jos" render="Label" position="%(tx)d,%(jy)d" size="%(tl)d,%(jh)d" font="Regular;%(jf)d" halign="center" valign="center" foregroundColor="#00a8b3c7" backgroundColor="#001c2638" transparent="1" zPosition="3" />
	</screen>""" % {
		"l": latime, "i": inaltime, "cx": cx, "cy": cy, "cl": cl, "ch": ch, "linie": max(2, y(4)),
		"tx": cx + x(40), "tl": cl - 2 * x(40),
		"ty": cy + y(36), "th": y(64), "tf": y(46),
		"py": cy + y(120), "ph": y(56), "pf": y(34),
		"bx": cx + x(100), "by": cy + y(200), "bl": cl - 2 * x(100), "bh": max(4, y(16)),
		"ny": cy + y(244), "nh": y(130), "nf": y(30),
		"jy": cy + ch - y(70), "jh": y(46), "jf": y(26),
	}


def skinRezerva(latime, inaltime):
	"""QR code to "CAM Interfaces" page, with reason and address."""
	x, y = _scara(latime, inaltime)
	pl, ph = x(1500), y(760)
	q = y(520)
	return """
	<screen name="HdsNavigatorRezerva" position="center,center" size="%(pl)d,%(ph)d" flags="wfNoBorder" backgroundColor="#00101828" title="Interfața web a modulului">
		<eLabel position="0,0" size="%(pl)d,%(linie)d" backgroundColor="#00f5b83d" zPosition="1" />
		<widget source="titlu" render="Label" position="%(mx)d,%(ty)d" size="%(cl)d,%(th)d" font="Regular;%(tf)d" halign="left" valign="center" foregroundColor="#00f2f4f8" backgroundColor="#00101828" transparent="1" zPosition="1" />
		<widget source="qr" render="Canvas" position="%(mx)d,%(qy)d" size="%(q)d,%(q)d" zPosition="2" />
		<widget source="motiv" render="Label" position="%(rx)d,%(qy)d" size="%(rl)d,%(mh)d" font="Regular;%(mf)d" halign="left" valign="top" foregroundColor="#00f5b83d" backgroundColor="#00101828" transparent="1" zPosition="1" />
		<widget source="pasi" render="Label" position="%(rx)d,%(py)d" size="%(rl)d,%(pph)d" font="Regular;%(pf)d" halign="left" valign="top" foregroundColor="#00e1e7f0" backgroundColor="#00101828" transparent="1" zPosition="1" />
		<widget source="adresa" render="Label" position="%(rx)d,%(ay)d" size="%(rl)d,%(ah)d" font="Regular;%(af)d" halign="left" valign="center" foregroundColor="#00ffffff" backgroundColor="#00101828" transparent="1" zPosition="1" />
		<widget source="jos" render="Label" position="%(mx)d,%(jy)d" size="%(cl)d,%(jh)d" font="Regular;%(jf)d" halign="left" valign="center" foregroundColor="#00a8b3c7" backgroundColor="#00101828" transparent="1" zPosition="1" />
	</screen>""" % {
		"pl": pl, "ph": ph, "linie": max(2, y(4)), "mx": x(50), "cl": pl - 2 * x(50),
		"ty": y(30), "th": y(70), "tf": y(46),
		"q": q, "qy": y(130),
		"rx": x(50) + q + x(50), "rl": pl - q - 3 * x(50),
		"mh": y(130), "mf": y(32),
		"py": y(270), "pph": y(250), "pf": y(30),
		"ay": y(560), "ah": y(90), "af": y(34),
		"jy": ph - y(90), "jh": y(60), "jf": y(26),
	}


def skinLista(latime, inaltime, nume):
	x, y = _scara(latime, inaltime)
	pl, ph = x(1300), y(800)
	return """
	<screen name="%(nume)s" position="center,center" size="%(pl)d,%(ph)d" title="Navigator web">
		<widget name="lista" position="%(m)d,%(m)d" size="%(ll)d,%(lh)d" font="Regular;%(f)d" itemHeight="%(ih)d" scrollbarMode="showOnDemand" />
		<widget source="nota" render="Label" position="%(m)d,%(ny)d" size="%(ll)d,%(nh)d" font="Regular;%(nf)d" halign="left" valign="top" foregroundColor="#00a8b3c7" />
	</screen>""" % {
		"nume": nume, "pl": pl, "ph": ph, "m": x(30), "ll": pl - 2 * x(30), "lh": y(620), "f": y(32), "ih": y(56),
		"ny": y(670), "nh": y(110), "nf": y(26),
	}


def skinSetari(latime, inaltime):
	x, y = _scara(latime, inaltime)
	pl, ph = x(1400), y(760)
	return """
	<screen name="HdsNavigatorSetari" position="center,center" size="%(pl)d,%(ph)d" title="Setări navigator">
		<widget name="config" position="%(m)d,%(m)d" size="%(ll)d,%(lh)d" font="Regular;%(f)d" secondfont="Regular;%(sf)d" itemHeight="%(ih)d" scrollbarMode="showOnDemand" />
		<widget source="descriere" render="Label" position="%(m)d,%(dy)d" size="%(ll)d,%(dh)d" font="Regular;%(df)d" halign="left" valign="top" foregroundColor="#00e1e7f0" />
		<widget source="nota" render="Label" position="%(m)d,%(ny)d" size="%(ll)d,%(nh)d" font="Regular;%(nf)d" halign="left" valign="top" foregroundColor="#00a8b3c7" />
	</screen>""" % {
		# values almost as large as labels (with 16 they were hard to read); HDSatelit skin has its own screen (skin.xml)
		"pl": pl, "ph": ph, "m": x(30), "ll": pl - 2 * x(30), "lh": y(400), "f": y(30), "sf": y(28), "ih": y(56),
		"dy": y(450), "dh": y(170), "df": y(28), "ny": y(640), "nh": y(100), "nf": y(26),
	}


def _desktop():
	s = getDesktop(0).size()
	return s.width(), s.height()


def instalat(mediu=None):
	return (mediu or L.Mediu()).exista(L.CALE_LANSATOR)


def adresaCam(interfata):
	"""Address of CAM web interface, opened right on the receiver: specific host the CAM listens on, otherwise
	127.0.0.1 (even when listening only on receiver)."""
	gazda = interfata.get("gazda") or "127.0.0.1"
	schema = interfata.get("schema") or "http"
	g = "[%s]" % gazda if ":" in gazda else gazda
	return "%s://%s:%d/" % (schema, g, int(interfata.get("port") or 0)), gazda, schema


def gazdaSimpla(gazda):
	"""Host without square brackets (IPv6) and lowercase, so it can be compared."""
	return (gazda or "").strip().strip("[]").lower()


def moduleVechi(eroare, module=None):
	"""0.7.5 (NVK, Vu+ Solo 4K, 15.11.2026): True when the error (KeyError or AttributeError) comes from setari.py or
	lansator.py left in memory from the interface startup, older than those on disk: opkg wrote a new version of the image
	without restarting the interface (an extension from Extensions that pulls enigma2-hdsatelit, like ServiceApp, or
	opkg written by hand), and ecrane.py loads only at opening, so it is new. Then new ecrane.py requests keys
	that the old module does not have (KeyError 'agent_tv' in Navigator settings). The sign: the missing name is written
	in the .py file on disk of one of the modules. Otherwise (a real error) False, and the error proceeds."""
	if isinstance(eroare, KeyError):
		nume = eroare.args[0] if eroare.args else None
	elif isinstance(eroare, AttributeError):
		nume = getattr(eroare, "name", None)
	else:
		return False
	if not nume or not isinstance(nume, str):
		return False
	import re
	tipar = re.compile(r"""["'.]%s\b""" % re.escape(nume))
	for m in (module if module is not None else (S, L)):
		cale = getattr(m, "__file__", None) or ""
		if cale.endswith(".pyc"):
			cale = cale[:-1]
		try:
			with open(cale, "rb") as f:
				sursa = f.read().decode("utf-8", "replace")
		except (IOError, OSError):
			continue
		if tipar.search(sursa):
			return True
	return False


def setariCurente():
	c = S.initConfig()
	s = {"marire": c.marire.value, "font_minim": c.font_minim.value, "desen": c.desen.value,
		"youtube_reluare_derulare": bool(c.youtube_reluare_derulare.value),
		"chenar": bool(c.chenar.value), "cache_disc": bool(c.cache_disc.value), "spatial_ecran": bool(c.spatial_ecran.value),
		"bara_fara_animatie": bool(c.bara_fara_animatie.value)}
	s.update(S.setariChenar(c))   # border style
	return s


class TastaturaParola(VirtualKeyBoard):
	"""Keyboard for page password fields. Letters are visible in clear while typing
	(no dots), like any field; class name remains, after it a password field is recognized (campuri.py)."""

	def __init__(self, session, title="", text=""):
		VirtualKeyBoard.__init__(self, session, title=title, text=text)
		self.hdsCampSecret = True
		self.skinName = "VirtualKeyBoard"


# ---------------------------------------------------------------- navigator window

def numeleIesirii():
	"""The keys that go back, as named on what the user holds: ["EXIT"], ["Înapoi", "B"]."""
	try:
		from Components.HdsControlere import taste_iesire
		return taste_iesire() or ["EXIT"]
	except Exception:
		return ["EXIT"]


def textIesire():
	return _("Ține %s apăsat ca să ieși") % " / ".join(numeleIesirii())


class HdsNavigatorEcran(Screen, L.Ascultator):
	"""mode: L.MOD_OBISNUIT (address or home page) or L.MOD_CAM (search for CAM interface; `port` chooses it
	among several)."""

	def __init__(self, session, mod=L.MOD_OBISNUIT, adresa=None, port=None, aplicatie=None):
		latime, inaltime = _desktop()
		self.skin = skinEcran(latime, inaltime)
		Screen.__init__(self, session)
		self.mod = mod
		self.adresa = adresa
		self.port = port            # CAM mode: interface with this port, when CAM has several
		self.nav = None
		self.cautare = None
		self.pornit_cautare = 0
		self._panou_reincercari = 0
		self._panou_reia_la = None
		self._panou_procese = None
		self._panou_generatie = None
		self.inchis = False
		self.eroare = None
		self.gata = False
		self.interfata = None       # CAM mode: open interface (port, scheme, host), from HdsInterfeteCam
		self._intrare_incercata = False   # CAM mode: data from receiver was given once (intrare_cam.py)
		self.aplicatie = aplicatie or {}  # application mode: shortcut (Components/HdsAplicatii)
		if mod == L.MOD_APLICATIE:
			titlu = self.aplicatie.get("titlu") or _("Aplicații")
		else:
			titlu = _("Interfața web a modulului") if mod == L.MOD_CAM else _("Navigator web")
		self.setTitle(titlu)
		self["titlu"] = StaticText(titlu)
		self["pas"] = StaticText("")
		self["nota"] = StaticText("")
		self["jos"] = StaticText(textIesire())
		self._reincearca = False
		self["umplere"] = Label("")
		self["actiuni"] = ActionMap(["OkCancelActions"], {
			"ok": self.ok,
			"cancel": self.renunta,
		}, -1)
		self.ceas = eTimer()
		self.ceas.callback.append(self._verificaCautarea)
		# at first execution entry, not at layout: at layout the screen is not yet modal, and a window opened
		# then (CAM fallback when browser is missing) would be refused by Session.open
		self.onFirstExecBegin.append(self._incepe)
		self.onClose.append(self._laInchidere)

	# ------------------------------------------------ progress

	def _bara(self, procent):
		try:
			w = self["umplere"]
			if procent < 0:
				w.hide()
				return
			if not hasattr(self, "_latime_bara"):
				s = w.instance.size()
				self._latime_bara, self._inaltime_bara = s.width(), s.height()
			w.instance.resize(eSize(max(1, int(self._latime_bara * min(100, procent) / 100.0)), self._inaltime_bara))
			w.show()
		except Exception as e:
			print("[HdsNavigator] bara: %s" % e)

	def _pas(self, text, procent, nota=""):
		self["pas"].setText(text)
		self["nota"].setText(nota)
		self._bara(procent)

	# ------------------------------------------------ beginning

	def _incepe(self):
		if self.mod == L.MOD_CAM:
			vechi = _panouri_cam.get(id(self.session))
			if vechi is not None and vechi is not self and not vechi.inchis:
				self.close()
				return
			_panouri_cam[id(self.session)] = self
		cale = L.CALE_LANSATOR
		if self.mod == L.MOD_APLICATIE:
			from Components import HdsAplicatii as A
			cale = A.program(self.aplicatie)[1]
			prezent = os.path.exists(cale)
		else:
			prezent = instalat()
		if not prezent:
			# NAV10: image browser missing (Vu+ Solo SE on NAND): installing now from feed, without further question
			if cale == L.CALE_LANSATOR and L.cereInstalareaNavigatorului():
				self._faraNavigator("se-instaleaza")
			else:
				self._faraNavigator("lipsa")
			return
		self._continua()

	def _continua(self):
		if self.mod == L.MOD_CAM:
			# module web interface opens even while assistance is running (capture is refused while browser is on screen)
			self._cautaCam()
		elif self.mod == L.MOD_APLICATIE:
			self._pornesteAplicatie()
		else:
			c = S.initConfig()
			self._pornesteObisnuit(self.adresa or S.adresaBuna(c.pagina_pornire.value) or S.PAGINA_IMPLICITA)

	# ------------------------------------------------ cam interface

	def _cautaCam(self):
		from Components import HdsModuleAcces as M
		self._pas(_("Se caută interfața web a modulului..."), 10)
		if self._panou_generatie is None:
			self._panou_generatie = M.generatie()
		self.cautare = M.CautarePanou()
		self._panou_reia_la = None
		self.pornit_cautare = 0
		self.ceas.start(PAS_CAUTARE_MS, False)

	def _verificaCautarea(self):
		if self.inchis or self.eroare is not None:
			self.ceas.stop()
			return
		if self._panou_generatie is not None:
			from Components import HdsModuleAcces as M
			if self._panou_generatie != M.generatie():
				self.cautare = None
				self.ceas.stop()
				self._faraNavigator("modul-schimbat")
				return
		if self._panou_reia_la is not None:
			if M._ceas_monoton() >= self._panou_reia_la:
				self._cautaCam()
			return
		if self.cautare is None:
			self.ceas.stop()
			return
		self.pornit_cautare += 1
		if not self.cautare.gata:
			if self.pornit_cautare * PAS_CAUTARE_MS > TERMEN_CAUTARE_S * 1000:
				self.ceas.stop()
				self.cautare = None
				self._faraNavigator("cautare")
			return
		self.ceas.stop()
		rezultat, self.cautare = self.cautare.rezultat or {}, None
		if rezultat.get("result") is False:
			self._faraNavigator("cautare")
			return
		procese = rezultat.get("panou_procese")
		if rezultat.get("panou_schimbat") or (self._panou_procese is not None and procese != self._panou_procese):
			self._faraNavigator("modul-schimbat")
			return
		self._panou_procese = procese
		interfete = []
		pornite = 0
		for cam in rezultat.get("cam_uri") or []:
			if cam.get("pornit"):
				pornite += 1
			for i in cam.get("interfete") or []:
				if i.get("web"):
					interfete.append((cam.get("nume") or _("Modulul"), i))
		if not interfete:
			# Four retries at 4 s, only after HTTP failure of a recent process. PID does not prove HTTP.
			if pornite and (rezultat.get("panou_recent") or self._panou_reincercari) and self._panou_reincercari < 4:
				self._panou_reincercari += 1
				self._panou_reia_la = M._ceas_monoton() + 4
				self._pas(_("Se așteaptă pornirea interfeței web a modulului..."), 10)
				self.ceas.start(PAS_CAUTARE_MS, False)
				return
			fara_raspuns = any(i.get("stare") == "nu_raspunde" for cam in rezultat.get("cam_uri") or []
				for i in cam.get("interfete") or [])
			self._faraNavigator("fara-cam" if not pornite else "web-nu-raspunde" if fara_raspuns else "fara-web")
			return
		alese = [i for _n, i in interfete if self.port and i.get("port") == self.port]
		if len(interfete) == 1 or alese:
			self._pornesteCam(alese[0] if alese else interfete[0][1])
			return
		lista = [("%s (%s %d)" % (nume, _("portul"), i["port"]), i) for nume, i in interfete]
		self.session.openWithCallback(self._alesInterfata, ChoiceBox, title=_("Alege interfața"), list=lista)

	def _alesInterfata(self, ales):
		if self.inchis:
			return
		if not ales:
			self.close()
			return
		self._pornesteCam(ales[1])

	def _pornesteCam(self, interfata):
		if self.inchis or self.nav is not None:
			return
		adresa, gazda, schema = adresaCam(interfata)
		self.interfata = interfata
		self.nav = L.Navigator(self, L.MOD_CAM, adresa, setari=setariCurente(),
			cam={"gazda": gazda, "port": interfata.get("port"), "schema": schema})
		self.nav.porneste()

	# ------------------------------------------------ standard navigator

	def _pornesteObisnuit(self, adresa):
		try:
			if not os.path.isdir(S.DOSAR_DATE):
				os.makedirs(S.DOSAR_DATE, 0o700)
		except OSError as e:
			print("[HdsNavigator] dosarul profilului: %s" % e)
		aplicatie = {}
		cale_decodor = self._decodorPorneste(L.CALE_LANSATOR)
		if cale_decodor:
			aplicatie["decodor"] = cale_decodor
		self.nav = L.Navigator(self, L.MOD_OBISNUIT, adresa, setari=setariCurente(),
			dosar_date=S.DOSAR_DATE, dosar_cache=S.DOSAR_CACHE, aplicatie=aplicatie)
		self.nav.porneste()

	# ------------------------------------------------ application ("Applications" menu)

	def _pornesteAplicatie(self):
		from Components import HdsAplicatii as A
		s = self.aplicatie
		from . import pagina_pastrata as P
		if P.preia(self):
			return
		motor, program = A.program(s)
		date, cache = A.dosareProfil(s["id"])
		try:
			if not os.path.isdir(date):
				os.makedirs(date, 0o700)
		except OSError as e:
			print("[HdsNavigator] dosarul aplicatiei: %s" % e)
		# setari.py left from the interface before the update does not have agent_tv (moduleVechi): default agent
		agent = getattr(S.initConfig(), "agent_tv", None)
		aplicatie = {"id": s["id"], "program": program, "argumente": A.argumenteAplicatie(s, A.optiuniProgram(program),
			agent_tv=agent.value if agent is not None else A.AGENT_IMPLICIT),
			"taste": s.get("taste") or "tv"}
		if program == L.CALE_LANSATOR or L.decodorChromium(program):
			cale_decodor = self._decodorPorneste(program)
			if cale_decodor:
				aplicatie["decodor"] = cale_decodor
		self.nav = L.Navigator(self, L.MOD_APLICATIE, s["url"], setari=setariCurente(), dosar_date=date,
			dosar_cache=cache, aplicatie=aplicatie)
		self._opresteIptvAplicatie()
		self.nav.porneste()

	def _opresteIptvAplicatie(self):
		"""Application can release IPTV channel before the first movie; reference remains until exit."""
		if not S.initConfig().opreste_iptv.value:
			return
		m = getattr(self, "_dec_mediu", None)
		if m is None or getattr(self, "_dec_ref", None) is not None:
			return
		ref = m.ref_curent() or ""
		parti = ref.split(":", 10)
		if len(parti) != 11 or not parti[10].lower().startswith(("http%3a", "https%3a", "rtsp%3a", "rtmp%3a", "http:", "https:", "rtsp:", "rtmp:")):
			return
		self._dec_ref = m.opreste_serviciu() or ""
		print("[HdsNavigator] canalul IPTV oprit la deschiderea aplicatiei")

	# ------------------------------------------------ Ascultator

	def laPas(self, pas, procent):
		if self.inchis:
			return
		if pas == "pornire":
			if self.mod == L.MOD_APLICATIE:
				self._pas(_("Se pornește aplicația..."), 30, _("Prima pornire poate dura aproximativ 10 secunde."))
			else:
				self._pas(_("Se pornește navigatorul..."), 30, _("Prima pornire poate dura aproximativ 10 secunde."))
		elif procent >= 0:
			self._pas(_("Se încarcă pagina... %d %%") % procent, 50 + procent // 2)
		else:
			self._pas(_("Se încarcă pagina..."), 50)

	def laAratat(self):
		if self.inchis:
			return
		self.gata = True
		self._pas(_("Navigatorul este pe ecran."), -1, textIesire())
		self["jos"].setText("")

	def laInchidereSigura(self):
		if not self.inchis:
			self._pas(_("Se închide navigatorul..."), -1)

	def laEcranInapoi(self):
		# after fbClass.unlock() enigma2 redraws the entire screen: this window covers it all
		if self.inchis or self.instance is None:
			return
		self.hide()
		self.show()

	# ------------------------------------------------ mouse (Components/HdsMouseUsb and web panel, launcher.mouse)

	def hdsMouseMiscare(self, x, y):
		"""USB mouse moved: while the page is visible, the arrow is drawn by the browser (the enigma2 cursor cannot be drawn
		over it). True = captured by the browser."""
		return bool(self.nav is not None and not self.inchis and self.nav.mouse("misca", x, y))

	def hdsGestMouse(self, fel, x=None, y=None, clicuri=1, pasi=0, **_rest):
		"""Click (and double-click: two clicks, the page counts them itself), scroll wheel, and right-click (Back) work in the
		page; middle-click (MENU, browser menu) and the rest follow the usual path (None). While the progress screen or an
		enigma2 window is visible, everything follows the usual path."""
		nav = self.nav
		if nav is None or self.inchis or not nav.peEcran():
			return None
		rez = {"facut": "navigator", "ecran": self.__class__.__name__}
		if fel in ("clic", "dublu"):
			# "double" (/api/mouse?fel=dublu request) = two clicks; mouse clicks arrive one by one (clicks=1, 2)
			for _i in range(2 if fel == "dublu" else 1):
				nav.mouse("clic", x, y)
		elif fel == "rotita":
			nav.mouse("rotita", x, y, pasi)
		elif fel == "dreapta":
			nav.mouse("inapoi")
		elif fel in ("drag", "dragend"):
			rez["facut"] = "nimic"
		else:
			return None
		return rez

	def laCerere(self, fel, date):
		if self.inchis or self.nav is None:
			return
		try:
			functie = getattr(self, "_cerere_" + fel.replace("-", "_"), None)
			if functie is None:
				self.nav.reia()
				return
			functie(date)
		except Exception as e:
			print("[HdsNavigator] fereastra %s: %s" % (fel, e.__class__.__name__))
			self.nav.reia()

	def laFavorit(self, adresa, titlu):
		if self.inchis or self.nav is None:
			return
		ok, mesaj = S.adaugaFavorit(adresa, titlu)
		self.session.openWithCallback(lambda *a: self.nav and self.nav.reia(), MessageBox, mesaj,
			MessageBox.TYPE_INFO if ok else MessageBox.TYPE_ERROR, timeout=4)

	def laOprit(self, motiv):
		# NAV11: browser killed with SIGKILL while the movie was holding the tuner -> channel starts only after release (_decodorOpreste);
		# getattr: after Screen.doClose (self.__dict__ cleared), a browser that was still exiting might call here
		self._dec_fortat = bool(getattr(getattr(self, "nav", None), "fortat_cu_film", False))
		if getattr(self, "inchis", True):
			return
		self.nav = None
		if motiv is None:
			self.close()
			return
		self._faraNavigator(motiv)

	# ------------------------------------------------ windows over navigator

	def _cerere_asistenta(self, date):
		from Components.HdsAsistentaControl import TEXT_OPRESTE_INTERFATA
		self.session.openWithCallback(lambda *a: self.nav and self.nav.reia(), MessageBox,
			_(TEXT_OPRESTE_INTERFATA), MessageBox.TYPE_INFO)

	def _cerere_video(self, date):
		url = date.get("adresa", "")
		if not isinstance(url, str) or len(url) > 16384 or not url.startswith(("https://", "http://")) or any(c in url for c in "\r\n"):
			self.nav.reia()
			return
		from Screens.InfoBar import MoviePlayer
		from enigma import eServiceReference
		self.session.openWithCallback(lambda *args: self.nav and self.nav.reia(),
			MoviePlayer, eServiceReference(4097, 0, url))

	def _cerere_tastatura(self, date):
		fel = date.get("fel")
		titluri = {
			"parola": _("Scrie parola"),
			"numar": _("Scrie numărul"),
		}
		titlu = titluri.get(fel, _("Scrie textul"))
		clasa = TastaturaParola if fel == "parola" else VirtualKeyBoard
		self.session.openWithCallback(self._dupaTastatura, clasa, title=titlu, text=date.get("valoare") or "")

	def _dupaTastatura(self, text=None):
		if self.nav is None:
			return
		if isinstance(text, str):
			self.nav.valoareCamp(text)
		self.nav.reia()

	def _cerere_adresa(self, date):
		if self.mod == L.MOD_CAM:
			self.nav.reia()
			return
		# a word without a dot goes to Google search (setari.adresaBuna)
		self.session.openWithCallback(self._dupaAdresa, VirtualKeyBoard, title=_("Adresa paginii sau cuvintele de căutat cu Google"),
			text=date.get("adresa") or "")

	def _dupaAdresa(self, text=None):
		if self.nav is None:
			return
		if isinstance(text, str) and text:
			a = S.adresaBuna(text)
			if a:
				self.nav.url(a)
		self.nav.reia()

	def _intraSingur(self, gazda, din_nou):
		"""CAM mode (stage 2): on the first username and password request from the interface
		host, data read on the receiver (intrare_cam.py) is passed to the browser without any window. Second request
		(data didn't work), different host, or data not found: keyboard, as before. True if answered here."""
		if self.mod != L.MOD_CAM or din_nou or self._intrare_incercata or not self.interfata:
			return False
		self._intrare_incercata = True
		_adresa, gazda_cam, _schema = adresaCam(self.interfata)
		if gazdaSimpla(gazda) != gazdaSimpla(gazda_cam):
			print("[HdsNavigator] intrarea in interfata camului: cererea vine de la alta gazda; se cere in tastatura")
			return False
		from . import intrare_cam
		date = intrare_cam.date_intrare(self.interfata.get("port"))
		if date is None:
			return False
		self["nota"].setText(_("Utilizator: %s. Parola: %s") % (date[0], date[1]))
		self.nav.autentificare(date[0], date[1])
		date = None
		self.nav.continuaIncarcarea()
		return True

	def _cerere_autentificare(self, date):
		gazda = date.get("gazda") or ""
		if self._intraSingur(gazda, date.get("din_nou")):
			return
		if date.get("din_nou"):
			titlu = _("Utilizatorul sau parola nu au mers. Utilizatorul pentru %s:") % gazda
		else:
			titlu = _("Pagina cere utilizator și parolă. Utilizatorul pentru %s:") % gazda
		self.session.openWithCallback(self._dupaUtilizator, VirtualKeyBoard, title=titlu, text="")

	def _dupaUtilizator(self, utilizator=None):
		if self.nav is None:
			return
		if not isinstance(utilizator, str):
			self.nav.autentificare(None, None)
			self.nav.reia()
			return
		self._utilizator = utilizator
		self.session.openWithCallback(self._dupaParola, TastaturaParola, title=_("Parola"), text="")

	def _dupaParola(self, parola=None):
		if self.nav is None:
			return
		utilizator, self._utilizator = getattr(self, "_utilizator", None), None
		if not isinstance(parola, str):
			self.nav.autentificare(None, None)
		else:
			self.nav.autentificare(utilizator or "", parola)
		self.nav.reia()

	def _cerere_dialog(self, date):
		fel = date.get("fel")
		mesaj = (date.get("mesaj") or "")[:600]
		if fel == "intrebare":
			self.session.openWithCallback(self._dupaIntrebare, VirtualKeyBoard, title=mesaj or _("Scrie răspunsul"),
				text=date.get("implicit") or "")
		elif fel == "confirmare":
			self.session.openWithCallback(self._dupaConfirmare, MessageBox, mesaj or _("Continui?"), MessageBox.TYPE_YESNO)
		elif fel == "parasire":
			self.session.openWithCallback(self._dupaConfirmare, MessageBox,
				_("Părăsești pagina? Ce ai scris în ea se poate pierde."), MessageBox.TYPE_YESNO)
		else:
			self.session.openWithCallback(lambda *a: self._dupaConfirmare(True), MessageBox, mesaj or " ",
				MessageBox.TYPE_INFO)

	def _dupaConfirmare(self, da=False):
		if self.nav is None:
			return
		self.nav.dialog(bool(da))
		self.nav.reia()

	def _dupaIntrebare(self, text=None):
		if self.nav is None:
			return
		self.nav.dialog(isinstance(text, str), text if isinstance(text, str) else None)
		self.nav.reia()

	def _cerere_alegere(self, date):
		lista = []
		ales = 0
		for i, (text, activ_, grup) in enumerate(date.get("optiuni") or []):
			if grup or not activ_:
				continue
			if i == date.get("ales"):
				ales = len(lista)
			lista.append((text or " ", i))
		if not lista:
			self.nav.alegere(-1)
			self.nav.reia()
			return
		self.session.openWithCallback(self._dupaAlegere, ChoiceBox, title=_("Alege"), list=lista, selection=ales)

	def _dupaAlegere(self, ales=None):
		if self.nav is None:
			return
		self.nav.alegere(ales[1] if ales else -1)
		self.nav.reia()

	def _meniu(self, intrebare):
		lista = [(_("Înapoi la pagină"), "pagina")]
		if self.mod == L.MOD_OBISNUIT:
			lista += [(_("Adresă nouă sau căutare Google"), "adresa"), (_("Favorite"), "favorite"),
				(_("Adaugă pagina la favorite"), "adauga"), (_("Pagina de pornire"), "acasa")]
		lista += [
			(_("Pagina de dinainte (înapoi)"), "inapoi"),
			(_("Pagina următoare (înainte)"), "inainte"),
			(_("Reîncarcă pagina"), "reincarca"),
			(_("Trimite formularul (Enter)"), "enter"),
			(_("Scrie în pagină (TEXT)"), "scrie"),
			(_("Indicatorul (ALBASTRU)"), "indicator"),
			(_("Mărește pagina"), "mareste"),
			(_("Micșorează pagina"), "micsoreaza"),
			(_("Mărirea obișnuită"), "marire0"),
			(_("Setări navigator"), "setari"),
			(_("Închide navigatorul"), "inchide"),
		]
		if self.nav is not None and self.nav.acces_site:
			lista.insert(-1, (_("Accesul la site"), "acces_site"))
		selectie = len(lista) - 1 if intrebare else 0
		titlu = _("Închizi navigatorul?") if intrebare else _("Navigator web")
		self.session.openWithCallback(self._dupaMeniu, ChoiceBox, title=titlu, list=lista, selection=selectie)

	def _cerere_meniu(self, date):
		self._meniu(False)

	def _cerere_iesire(self, date):
		# The page/application has reached its exit; the intermediate return remains in WPE.
		self._esciAplicatie()

	def _cerere_inchide(self, date):
		self.nav.opreste()

	def _cerere_favorite(self, date):
		if self.mod == L.MOD_CAM:
			self.nav.reia()
			return
		self.session.openWithCallback(self._dupaFavorite, HdsNavigatorFavorite)

	def _dupaFavorite(self, adresa=None):
		if self.nav is None:
			return
		if isinstance(adresa, str) and adresa:
			self.nav.url(adresa)
		self.nav.reia()

	def _dupaMeniu(self, ales=None):
		nav = self.nav
		if nav is None:
			return
		cheie = ales[1] if ales else "pagina"
		if cheie == "acces_site":
			self.session.openWithCallback(lambda *_a: nav.reia() if self.nav is nav else None,
				MessageBox, L.textAccesSite(nav.acces_site), MessageBox.TYPE_INFO)
			return
		if cheie == "inchide":
			nav.opreste()
			return
		if cheie == "adresa":
			nav.ceresAdresa()  # the response arrives as an "address" request, with the current address in the keyboard
			return
		if cheie == "favorite":
			self.session.openWithCallback(self._dupaFavorite, HdsNavigatorFavorite)
			return
		if cheie == "adauga":
			nav.ceresFavorit()  # the response arrives in laFavorit, which resumes the browser
			return
		if cheie == "setari":
			self.session.openWithCallback(self._dupaSetari, HdsNavigatorSetari)
			return
		if cheie == "acasa":
			nav.url(S.adresaBuna(S.initConfig().pagina_pornire.value) or S.PAGINA_IMPLICITA)
		elif cheie == "inapoi":
			nav.inapoi()
		elif cheie == "inainte":
			nav.inainte()
		elif cheie == "reincarca":
			nav.reincarca()
		elif cheie == "enter":
			nav.enter()
		elif cheie == "scrie":
			nav.scrie()
		elif cheie == "indicator":
			nav.indicator()
		elif cheie == "mareste":
			nav.marirePas(1)
		elif cheie == "micsoreaza":
			nav.marirePas(-1)
		elif cheie == "marire0":
			nav.marirePas(0)
		nav.reia()

	def _dupaSetari(self, salvat=False):
		"""After Browser Settings opened from the browser menu: its border and style are visible immediately (other settings
		are used on the next boot), then the browser receives the screen again."""
		if self.nav is None:
			return
		if salvat:
			self.nav.schimbaChenar(S.setariChenar(S.initConfig()))
		self.nav.reia()

	# ------------------------------------------------ without navigator

	def _faraNavigator(self, motiv):
		"""Browser cannot be used: in CAM mode, the QR code reserve, otherwise a message. When no CAM is running or the
		CAM has no web interface, only the message: there would be nothing to open on the phone."""
		texte = {
			"lipsa": _("Navigatorul lipsește din această imagine."),
			"cautare": _("Căutarea interfeței web a modulului nu s-a terminat la timp."),
			"fara-cam": _("Niciun modul nu rulează acum."),
			"fara-web": _("Modulul nu are interfață web."),
			"web-nu-raspunde": _("Interfața web a modulului nu răspunde."),
			"modul-schimbat": _("Modulul a fost oprit sau schimbat. Deschide din nou interfața web."),
		}
		text = texte.get(motiv) or L.textEroare(motiv, _)
		if motiv == "asistenta":
			from Components.HdsAsistentaControl import TEXT_OPRESTE_INTERFATA
			text = _(TEXT_OPRESTE_INTERFATA)
		if motiv == "lipsa" and self.mod != L.MOD_CAM:
			text = L.textLipsa() or text
		print("[HdsNavigator] fara navigator: %s" % motiv)
		self.eroare = text
		if self.mod == L.MOD_CAM and motiv not in MOTIVE_FARA_REZERVA + ("asistenta",):
			local = bool(getattr(self, "interfata", None) and self.interfata.get("doar_local"))
			self.session.openWithCallback(lambda *a: self.close(), HdsNavigatorRezerva, text, local)
			return
		self._pas(text, -1)
		self._reincearca = self.mod != L.MOD_CAM and motiv not in ("lipsa", "se-instaleaza", "asistenta")
		if self._reincearca:
			self["jos"].setText("OK: %s   ·   %s: %s" % (_("Reîncearcă"), numeleIesirii()[0], _("Închide")))
		else:
			self["jos"].setText(_("OK sau EXIT: închide"))

	# ------------------------------------------------ keys and closing

	def ok(self):
		if self.eroare is None:
			return
		if not self._reincearca:
			self.close()
			return
		self.eroare = None
		self._reincearca = False
		self.gata = False
		self["jos"].setText(textIesire())
		self._incepe()

	def renunta(self):
		if self.nav is not None and self.nav.stare != L.OPRIT:
			self._pas(_("Se închide navigatorul..."), -1)
			self._esciAplicatie()
			return
		self.close()

	def _esciAplicatie(self):
		from . import pagina_pastrata as P
		if getattr(self, '_pastreaza_in_curs', False):
			return
		if not P.poate(self):
			self.nav.opreste()
			return
		self._pastreaza_in_curs = True
		self._pas_pastrare = 0
		self._ceas_pastrare = eTimer()
		self._ceas_pastrare.callback.append(self._verificaPastrarea)
		self.nav._repaus = False
		def ascuns():
			self.nav._scrie('repaus 1')
			self._ceas_pastrare.start(100, False)
		self.nav.ascunde(ascuns)

	def _verificaPastrarea(self):
		from . import pagina_pastrata as P
		self._pas_pastrare += 1
		nav = self.nav
		if nav is None or nav.stare in (L.OPRIT, L.OPRIRE):
			self._ceas_pastrare.stop()
			return
		if getattr(nav, '_repaus', False) and not self.laDecodorTinut():
			from Components import HdsDecodorWeb as D
			if not D.tinute_de_altii() and P.poate(self):
				self._ceas_pastrare.stop()
				P.Pagina(self)
				self.close()
				return
		if self._pas_pastrare >= 50:
			self._ceas_pastrare.stop()
			nav.opreste()

	def _laInchidere(self):
		self.inchis = True
		if _panouri_cam.get(id(self.session)) is self:
			del _panouri_cam[id(self.session)]
		self._panou_reia_la = None
		if getattr(self, "_ceas_pastrare", None) is not None:
			self._ceas_pastrare.stop()
		self.ceas.stop()
		del self.ceas.callback[:]
		self.cautare = None
		if self.nav is not None and self.nav.stare != L.OPRIT:
			self.nav.opreste()
			if self.nav is not None and self.nav.stare != L.OPRIT and self.laDecodorTinut():
				# NAV11: movie still holds the tuner and browser is still exiting: channel does not start over it. Screen.doClose
				# clears the screen immediately after, so the tuner, server, and channel switch to IesireAmanata
				# (browser and server listener now), which sets them to laOprit.
				print("[HdsNavigator] ecranul inchis cu filmul pe decodor: canalul dupa iesirea navigatorului")
				IesireAmanata(self, self.nav)
				return
		self._decodorOpreste()

	# ------------------------------------------------ application movies on disk (Components/HdsDecodorWeb.py)
	#
	# A full-screen application (YouTube for TV) plays movies via the WebKit with video (Media Source Extensions and <video>,
	# hdsdvb quirk): on the first movie WebKit requests the tuner decoder. Enigma2 stops the channel (once, until exiting the
	# application), checks decoder memory (HiSilicon), grants rights on video0/audio0 for the duration of the loan, and moves
	# the video window according to the movie rectangle on the page. Upon "finish", the right is revoked (the next movie
	# requests it again); upon exiting the application: server stopped, devices returned, remaining processes with them stopped,
	# full-screen image and previous channel restarted. The environment (session, memory, window) is that of HbbTV. Unlike
	# in HbbTV, applications start the browser as root (without --user): the server receives the root process link, and the
	# device group does not change (root can open them anyway). Without the WebKit with video, the server does not start.

	def _decodorPorneste(self, program=None):
		"""Loan server for the current application -> socket path (for the browser environment) or None."""
		self._dec_imprumutat = False
		self._dec_ref = None
		self._dec_server = None
		self._dec_fortat = False
		try:
			from Components import HdsHbbtvPornire as H
			from Components import HdsDecodorWeb as D
			self._dec_mediu = H.Mediu(self.session)
			# None (response not known yet, e.g., in the first second after enigma2 boot) starts the server: on a WebKit without
			# video, no one requests it, and on one with video, the application movie would otherwise remain without a tuner
			if not L.decodorChromium(program) and D.webkit_cu_video(numai_stiut=True) is False:
				return None
			s = D.Server(self, self._dec_mediu._notificator, UID_NAVIGATOR_APLICATIE)
			cale = s.porneste()
			self._dec_server = s if cale else None
			return cale
		except Exception as e:
			print("[HdsNavigator] serverul decodorului: %s" % e)
			self._dec_mediu = None
			return None

	def _decodorOpreste(self):
		m = getattr(self, "_dec_mediu", None)
		if m is None:
			return
		# NAV11: first what WebKit sent ("done" or closed link), as long as laDecodorGata is still possible
		self._decodorCitesteRamase()
		self._dec_mediu = None
		s, self._dec_server = getattr(self, "_dec_server", None), None
		decodorInapoi(m, s, self._dec_ref, self._dec_imprumutat, getattr(self, "_dec_fortat", False))
		self._dec_imprumutat = False
		self._dec_ref = None
		self._dec_fortat = False

	def _decodorCitesteRamase(self):
		"""NAV11: Server.citeste_ramase (rows and closed link that haven't reached the notifier yet)."""
		s = getattr(self, "_dec_server", None)
		f = getattr(s, "citeste_ramase", None)
		if f is None:
			return
		try:
			f()
		except Exception as e:
			print("[HdsNavigator] decodorul, citirea ramasa: %s" % e)

	def laDecodorOpreste(self):
		s = getattr(self, "_dec_server", None)
		return s.cere_oprire() if s is not None else False

	def laDecodorTinut(self):
		"""launcher.Listener (NAV11): True while the application movie holds the tuner; first, what remains on the socket is read."""
		if getattr(self, "_dec_mediu", None) is None:
			return False
		self._decodorCitesteRamase()
		return bool(getattr(self, "_dec_imprumutat", False))

	def laDecodorCere(self):
		"""HdsDecodorWeb.Ascultator: True (decoder belongs to the browser) or the refusal reason (one word)."""
		m = getattr(self, "_dec_mediu", None)
		if m is None or self.inchis:
			return "aplicatie"
		if self._dec_imprumutat:
			return "ocupat"
		if not m.decodor_memorie_ok():
			print("[HdsNavigator] filmul aplicatiei: memoria decodorului lipseste, refuzat")
			return "memorie"
		if self._dec_ref is None:
			# NAV11: a channel waiting for tuner release after the previous application does not start over this movie; the
			# previous channel remains, started at the exit of the current application
			for c in list(_asteptari_canal):
				c.anuleaza()
				if self._dec_ref is None and c.ref:
					self._dec_ref = c.ref
					print("[HdsNavigator] canalul care astepta decodorul ramane oprit pana la iesirea aplicatiei")
		if self._dec_ref is None:
			self._dec_ref = m.opreste_serviciu() or ""
		self._dec_imprumutat = True
		print("[HdsNavigator] decodorul dat aplicatiei (filmul)")
		return True

	def laDecodorFereastra(self, argumente):
		if not getattr(self, "_dec_imprumutat", False):
			return
		from Components import HdsHbbtvPornire as H
		v = H.fereastra_valida(list(argumente))
		if v is not None:
			H.scrie_fereastra_video(H.fereastra_vmpeg(v))

	def laDecodorGata(self):
		m = getattr(self, "_dec_mediu", None)
		if m is None or not self._dec_imprumutat:
			return
		self._dec_imprumutat = False
		from Components import HdsHbbtvPornire as H
		H.scrie_fereastra_video(None)
		print("[HdsNavigator] decodorul inapoi de la aplicatie")
		# NAV11: if the browser exits and waits for the movie, the exit proceeds
		f = getattr(getattr(self, "nav", None), "decodorEliberat", None)
		if f is not None:
			f()


# ---------------------------------------------------------------- NAV11: channel after a forced stop with the movie on the decoder

# After SIGKILL on browser while its movie was on the tuner (AS262, Vu+ Solo SE, Broadcom MIPS): the previous channel does
# not start immediately, but after at least CANAL_DUPA_FORTAT_MIN_S and after no process other than enigma2 holds
# video0/audio0 (HdsDecodorWeb.tinute_de_altii), checked at CANAL_DUPA_FORTAT_PAS_MS; after CANAL_DUPA_FORTAT_MAX_S it starts
# anyway (with a log line: who still holds the tuner). No one is killed here: browser processes died with the group.
CANAL_DUPA_FORTAT_MIN_S = 3
CANAL_DUPA_FORTAT_MAX_S = 10
CANAL_DUPA_FORTAT_PAS_MS = 500
_asteptari_canal = []        # clocks live after screen closure
_iesiri_amanate = []         # IesireAmanata: browsers still exiting with movie on tuner, after screen closure


def _numeProcese(pids):
	try:
		from Components import HdsDecodorWeb as D
		return D.nume_procese(pids)
	except Exception:
		return ",".join(str(p) for p in pids)


def decodorInapoi(m, s, ref, tinut, fortat):
	"""End of loan at application exit: server stopped, devices returned (m.decodor_opreste), full-screen image and
	previous channel (ref). held: movie hadn't sent "done"; forced (NAV11): browser was killed with SIGKILL
	while movie held the tuner (taken before killing: link closed by process death is also read as "done"). After
	forced, or when a process other than enigma2 still holds video0/audio0, the channel starts via
	CanalDupaEliberare, not immediately."""
	try:
		if s is not None:
			s.opreste()
		if tinut and not fortat:
			print("[HdsNavigator] navigatorul a iesit fara \"gata\" de la film")
		m.decodor_opreste()
		if tinut or ref is not None:
			from Components import HdsHbbtvPornire as H
			H.scrie_fereastra_video(None)
		asteapta = bool(fortat)
		if ref and not asteapta:
			try:
				from Components import HdsDecodorWeb as D
				altii = D.tinute_de_altii()
			except Exception as e:
				print("[HdsNavigator] decodorul, cine il tine: %s" % e)
				altii = []
			if altii:
				asteapta = True
				print("[HdsNavigator] decodorul tinut inca de %s la iesirea aplicatiei" % _numeProcese(altii))
		if ref and asteapta:
			# NAV11 (AS262): web process killed with movie on tuner did not perform VIDEO_STOP; channel started immediately
			# over it led to an Oops in the driver on Broadcom MIPS. Channel starts only after device release.
			print("[HdsNavigator] %s: canalul porneste dupa eliberarea decodorului" %
				("navigatorul oprit fortat cu filmul pe decodor" if fortat else "decodorul inca ocupat"))
			CanalDupaEliberare(m, ref).porneste()
		elif ref:
			print("[HdsNavigator] canalul de dinainte porneste din nou")
			m.porneste_serviciu(ref)
			verificaSemnalDupa(m, ref)
	except Exception as e:
		print("[HdsNavigator] decodorul inapoi: %s" % e)


class IesireAmanata(L.Ascultator):
	"""NAV11: application screen closed while browser was still exiting with movie on tuner. Screen.doClose clears
	the screen (self.__dict__), so the environment, loan server, and previous channel switch here, and this object
	becomes the listener for the browser (laDecodorTinut, laOprit) and the server (laDecodorGata). At laOprit: decodorInapoi."""

	def __init__(self, ecran, nav):
		self.m, ecran._dec_mediu = ecran._dec_mediu, None
		self.s, ecran._dec_server = getattr(ecran, "_dec_server", None), None
		self.ref, ecran._dec_ref = ecran._dec_ref, None
		self.tinut, ecran._dec_imprumutat = bool(ecran._dec_imprumutat), False
		self.nav = nav
		nav.a = self
		if self.s is not None:
			self.s.a = self
		_iesiri_amanate.append(self)

	def _citeste(self):
		f = getattr(self.s, "citeste_ramase", None)
		if f is not None:
			try:
				f()
			except Exception as e:
				print("[HdsNavigator] decodorul, citirea ramasa: %s" % e)

	# HdsDecodorWeb.Ascultator
	def laDecodorCere(self):
		return "aplicatie"

	def laDecodorFereastra(self, argumente):
		pass

	def laDecodorGata(self):
		if not self.tinut:
			return
		self.tinut = False
		from Components import HdsHbbtvPornire as H
		H.scrie_fereastra_video(None)
		print("[HdsNavigator] decodorul inapoi de la aplicatie")
		f = getattr(self.nav, "decodorEliberat", None)
		if f is not None:
			f()

	# lansator.Ascultator
	def laDecodorOpreste(self):
		return self.s.cere_oprire() if self.s is not None else False

	def laDecodorTinut(self):
		self._citeste()
		return self.tinut

	def laOprit(self, motiv):
		fortat = bool(getattr(self.nav, "fortat_cu_film", False))
		self._citeste()
		self.nav = None
		if self in _iesiri_amanate:
			_iesiri_amanate.remove(self)
		decodorInapoi(self.m, self.s, self.ref, self.tinut, fortat)
		self.tinut = False


class CanalDupaEliberare(object):
	"""Starts ref channel (mediu.porneste_serviciu) after tuner release. ceas_nou, time, and holds are replaced
	during PC tests."""

	def __init__(self, mediu, ref, ceas_nou=None, timp=None, tinute=None):
		import time
		self.m = mediu
		self.ref = ref
		self.timp = timp or getattr(time, "monotonic", time.time)
		self.tinute = tinute
		self.ceas = (ceas_nou or self._ceasEnigma)(self._verifica)
		self.inceput = None
		self.gata = False

	@staticmethod
	def _ceasEnigma(functie):
		t = eTimer()
		t.callback.append(functie)
		return t

	def _tinute(self):
		if self.tinute is not None:
			return self.tinute()
		from Components import HdsDecodorWeb as D
		return D.tinute_de_altii()

	def porneste(self):
		self.inceput = self.timp()
		_asteptari_canal.append(self)
		self.ceas.start(CANAL_DUPA_FORTAT_PAS_MS, False)
		return self

	def anuleaza(self):
		"""No channel: another movie requested the tuner in the meantime (laDecodorCere takes the ref)."""
		self.gata = True
		self.ceas.stop()
		if self in _asteptari_canal:
			_asteptari_canal.remove(self)

	def _verifica(self):
		if self.gata:
			return
		trecut = self.timp() - self.inceput
		if trecut < CANAL_DUPA_FORTAT_MIN_S:
			return
		try:
			tinute = self._tinute()
		except Exception as e:
			print("[HdsNavigator] decodorul dupa oprirea fortata: %s" % e)
			tinute = []
		if tinute and trecut < CANAL_DUPA_FORTAT_MAX_S:
			return
		self.gata = True
		self.ceas.stop()
		if self in _asteptari_canal:
			_asteptari_canal.remove(self)
		try:
			acum = getattr(self.m, "ref_curent", lambda: None)()
		except Exception:
			acum = None
		if acum:
			print("[HdsNavigator] dupa oprirea fortata un canal ruleaza deja (ales intre timp): nu-l schimb")
			return
		if tinute:
			print("[HdsNavigator] decodorul tinut inca de %s dupa %d s: canalul porneste oricum" %
				(_numeProcese(tinute), CANAL_DUPA_FORTAT_MAX_S))
		else:
			print("[HdsNavigator] decodorul liber dupa %.1f s: canalul de dinainte porneste din nou" % trecut)
		try:
			self.m.porneste_serviciu(self.ref)
			verificaSemnalDupa(self.m, self.ref)
		except Exception as e:
			print("[HdsNavigator] canalul dupa oprirea fortata: %s" % e)


# ---------------------------------------------------------------- WEB0512A: channel signal after exiting the navigator

# AS470 (05.12, Novaler 4K PRO): after browser exit, the satellite channel started without signal, and tuner retries were
# refused (code -1, fixed in lib/dvb/dvb.cpp: fixed antenna); only a zap to another channel and back brought it (signal in
# 461 ms). Here: at SEMNAL_DUPA_S from channel start, tuner state is read. Caught, channel changed in the meantime, or
# channel without tuner (IPTV, file): nothing. Tuner FAILED/LOSTLOCK and motor stopped: once, the channel stops and
# starts again after SEMNAL_ZAP_PAUZA_MS, like a human zap (channel kept in memory by enigma2 3s after stop is
# released, so tuning is done on a new channel, not the failed one). Each step leaves a [HdsNavigator] line in the log.
SEMNAL_DUPA_S = 7            # first tuner retry is at 5s (eDVBChannel::hdsPlanificaReacordare) and catches in ~1s
SEMNAL_PAS_S = 2.5           # tuner still searching (TUNING, motor moving): read again, up to SEMNAL_MAXIM_S
SEMNAL_MAXIM_S = 25
SEMNAL_ZAP_PAUZA_MS = 3500   # eDVBResourceManager releases the kept channel after 3000 ms
SEMNAL_DUPA_ZAP_S = 6
CAUTA = "cauta"              # starea_tunerului: tuning in progress
LOCK_NECONFIRMAT = "lock_neconfirmat"
_verificari_semnal = []      # clocks live after screen closure


def starea_tunerului(nav=None):
	"""Distinguish a stale lock event from the current frontend reading."""
	try:
		if nav is None:
			import NavigationInstance
			nav = NavigationInstance.instance
		service = nav.getCurrentService() if nav is not None else None
		fe = service.frontendInfo() if service is not None else None
		d = fe.getFrontendStatus() if fe is not None else None
	except Exception:
		return None
	if not d:
		return None
	stare = str(d.get("tuner_state") or "").upper()
	if d.get("tuner_locked") or (stare == "LOCKED" and "tuner_locked" not in d):
		return True
	if stare in ("TUNING", "IDLE"):
		return CAUTA
	if stare not in ("FAILED", "LOSTLOCK", "LOCKED"):
		return None
	try:
		from enigma import eDVBSatelliteEquipmentControl
		sec = eDVBSatelliteEquipmentControl.getInstance()
		if sec is not None and sec.isRotorMoving():
			return CAUTA
	except Exception:
		pass
	return LOCK_NECONFIRMAT if stare == "LOCKED" else False


class VerificareSemnal(object):
	"""Ref channel signal after browser exit (WEB0512A). ceas_nou and state are replaced during PC tests."""

	def __init__(self, mediu, ref, ceas_nou=None, stare=None):
		self.m = mediu
		self.ref = ref
		self.stare = stare or (lambda: starea_tunerului(getattr(getattr(mediu, "session", None), "nav", None)))
		self.ceas = (ceas_nou or CanalDupaEliberare._ceasEnigma)(self._pas)
		self.etapa = "prima"
		self.generatie = self._generatie()
		self.neconfirmat = False
		self.gata = False
		self.trecut = 0.0          # seconds from channel start, counted from clock steps

	def porneste(self):
		# one check at a time: a new browser exit replaces the old one (no two overlapping zaps)
		for v in list(_verificari_semnal):
			v._termina()
		_verificari_semnal.append(self)
		self.trecut = float(SEMNAL_DUPA_S)
		self.ceas.start(SEMNAL_DUPA_S * 1000, True)
		return self

	def _ecranul(self):
		"""Screen at the top now (session.current_dialog), to know if the user opened something between stop and start."""
		return getattr(getattr(self.m, "session", None), "current_dialog", None)

	def _termina(self):
		self.gata = True
		self.ceas.stop()
		if self in _verificari_semnal:
			_verificari_semnal.remove(self)

	def _generatie(self):
		nav = getattr(getattr(self.m, "session", None), "nav", None)
		return getattr(nav, "hdsGeneratieZap", None)

	def _poate_relua(self):
		if self.generatie != self._generatie():
			return False
		nav = getattr(getattr(self.m, "session", None), "nav", None)
		if nav is None:
			return True
		try:
			from Components.HdsReincercareAcordare import _oprit
			return not _oprit(nav)
		except Exception as e:
			print("[HdsNavigator] verificarea serviciului: %s" % e)
			return False

	def _acelasi_canal(self):
		try:
			acum = getattr(self.m, "ref_curent", lambda: None)()
		except Exception:
			return False
		return acum == self.ref

	def _pas(self):
		if self.gata:
			return
		if self.etapa != "zap":
			if not self._acelasi_canal():
				print("[HdsNavigator] semnalul dupa iesire: alt canal ales intre timp, nu verific")
				return self._termina()
			s = self.stare()
			# A single status read can fail while the last frontend event still says LOCKED.
			anterior = self.neconfirmat
			self.neconfirmat = s == LOCK_NECONFIRMAT
			if s == CAUTA or (self.neconfirmat and not anterior):
				if self.trecut + SEMNAL_PAS_S <= SEMNAL_MAXIM_S:
					self.trecut += SEMNAL_PAS_S
					self.ceas.start(int(SEMNAL_PAS_S * 1000), True)
					return
				print("[HdsNavigator] semnalul dupa iesire: tunerul cauta inca dupa %d s, nu schimb nimic" % SEMNAL_MAXIM_S)
				return self._termina()
			if s is None:
				print("[HdsNavigator] semnalul dupa iesire: canal fara tuner (IPTV, fisier) sau stare necunoscuta, nu schimb nimic")
				return self._termina()
			if s is True:
				print("[HdsNavigator] semnalul dupa iesire: tunerul a prins canalul in %.1f s" % self.trecut)
				return self._termina()
			# A deferred SEC restart or a user zap can keep the same reference.
			# Observe its result, but never interrupt it with a second restart.
			if self.etapa == "dupa":
				print("[HdsNavigator] semnalul dupa iesire, dupa repornire: tot fara semnal")
				return self._termina()
			if not self._poate_relua():
				return self._termina()
			print("[HdsNavigator] semnalul dupa iesire: fara semnal la %.1f s, canalul reporneste o data (ca un zap)" % self.trecut)
			self.ecran = self._ecranul()
			try:
				self.m.opreste_serviciu()
			except Exception as e:
				print("[HdsNavigator] semnalul dupa iesire, oprirea canalului: %s" % e)
				return self._termina()
			self.etapa = "zap"
			self.generatie = self._generatie()
			self.ceas.start(SEMNAL_ZAP_PAUZA_MS, True)
		else:
			if not self._poate_relua():
				return self._termina()
			try:
				acum = getattr(self.m, "ref_curent", lambda: None)()
			except Exception:
				return self._termina()
			if acum:
				print("[HdsNavigator] semnalul dupa iesire: un canal ruleaza deja (ales intre timp), nu-l schimb")
				return self._termina()
			if self._ecranul() is not getattr(self, "ecran", None):
				# during the pause the user opened something else (browser again, Media Center, standby, a menu): do not start the
				# channel over it; channel starts as that screen decides upon exit
				print("[HdsNavigator] semnalul dupa iesire: alt ecran deschis in pauza, nu pornesc canalul peste el")
				return self._termina()
			try:
				self.m.porneste_serviciu(self.ref)
			except Exception as e:
				print("[HdsNavigator] semnalul dupa iesire, pornirea canalului: %s" % e)
				return self._termina()
			self.etapa = "dupa"
			self.neconfirmat = False
			self.trecut = float(SEMNAL_DUPA_ZAP_S)
			self.ceas.start(SEMNAL_DUPA_ZAP_S * 1000, True)


def verificaSemnalDupa(m, ref):
	"""Starts previous channel signal check (WEB0512A); no error from here stops the exit."""
	try:
		return VerificareSemnal(m, ref).porneste()
	except Exception as e:
		print("[HdsNavigator] semnalul dupa iesire: %s" % e)
		return None


# ---------------------------------------------------------------- reserve: QR code to web interface

def adresaPaginiiCam():
	"""http://<receiver>:<port>/interfaces-cam, or None without network."""
	try:
		from Plugins.Extensions.HdsWebControl.plugin import adresaWeb
		baza = adresaWeb()
	except Exception as e:
		print("[HdsNavigator] adresa interfetei web: %s" % e)
		baza = None
	return baza + "/interfaces-cam" if baza else None


class HdsNavigatorRezerva(Screen):
	"""Reason, QR code, and "CAM Interfaces" page address ("Open" button there opens the CAM interface on
	the phone). The code contains no password or token: the phone goes through the usual pairing."""

	def __init__(self, session, motiv, doar_local=False):
		latime, inaltime = _desktop()
		self.skin = skinRezerva(latime, inaltime)
		Screen.__init__(self, session)
		self.setTitle(_("Interfața web a modulului"))
		self.adresa = adresaPaginiiCam()
		self["titlu"] = StaticText(_("Interfața web a modulului pe telefon"))
		self["motiv"] = StaticText(motiv)
		if doar_local:
			pasi = _("Interfața web a modulului ascultă doar pe receptor, deci se deschide numai pe televizor.")
		elif self.adresa:
			pasi = _("Scanează codul cu telefonul (în aceeași rețea cu receptorul). Se deschide pagina „Interfețele web ale modulelor”; acolo apasă „Deschide”.")
		else:
			pasi = _("Receptorul nu are legătură în rețea, deci pagina nu se poate deschide nici pe telefon.")
		self["pasi"] = StaticText(pasi)
		self["adresa"] = StaticText(self.adresa or "")
		self["jos"] = StaticText(_("OK sau EXIT: închide"))
		self["qr"] = CanvasSource()
		self["actiuni"] = ActionMap(["OkCancelActions"], {"ok": self.close, "cancel": self.close}, -1)
		self.onLayoutFinish.append(self._deseneaza)

	def _deseneaza(self):
		c = self["qr"]
		try:
			latime = inaltime = 0
			for r in getattr(self, "renderer", []) or []:
				if getattr(r, "source", None) is c and r.instance is not None:
					latime, inaltime = r.instance.size().width(), r.instance.size().height()
			if not latime:
				return
			if self.adresa:
				from .qr import deseneaza
				deseneaza(c, self.adresa, latime, inaltime)
			else:
				c.clear()
				c.fill(0, 0, latime, inaltime, 0x00101828)
			c.flush()
		except Exception as e:
			print("[HdsNavigator] codul QR: %s" % e)


# ---------------------------------------------------------------- favorite

class HdsNavigatorFavorite(Screen):
	"""List of favorite pages. OK opens; MENU offers removal. Returns chosen address or None."""

	def __init__(self, session):
		latime, inaltime = _desktop()
		self.skin = skinLista(latime, inaltime, "HdsNavigatorFavorite")
		Screen.__init__(self, session)
		self.setTitle(_("Favorite"))
		self["lista"] = MenuList([])
		self["nota"] = StaticText("")
		self["actiuni"] = ActionMap(["OkCancelActions", "MenuActions"], {
			"ok": self.ok, "menu": self.meniu, "cancel": lambda: self.close(None)}, -1)
		self.onLayoutFinish.append(self.umple)

	def umple(self):
		self.favorite = S.citesteFavorite()
		self["lista"].setList([(x["titlu"] or x["adresa"], i) for i, x in enumerate(self.favorite)])
		if self.favorite:
			self["nota"].setText(_("OK: deschide pagina. MENU: scoate din favorite."))
		else:
			self["nota"].setText(_("Nu ai pagini favorite. În navigator: MENU, apoi „Adaugă pagina la favorite”."))

	def ok(self):
		rand = self["lista"].getCurrent()
		if rand:
			self.close(self.favorite[rand[1]]["adresa"])

	def meniu(self):
		rand = self["lista"].getCurrent()
		if not rand:
			return
		self._index = rand[1]
		self.session.openWithCallback(self._ales, ChoiceBox, title=self.favorite[self._index]["adresa"],
			list=[(_("Scoate din favorite"), "sterge")])

	def _ales(self, ales=None):
		if not ales:
			return
		S.stergeFavorit(self._index)
		self.umple()


# ---------------------------------------------------------------- settings

class HdsNavigatorSetari(Screen, ConfigListScreen):
	"""Home page, zoom, fonts, drawing, border and its style (color, shape, thickness, pulse, speed: rows
	that appear only with border on, speed only with pulse on); 'Favorites' and 'Clear browsing data'
	rows open with OK. OK on a setting saves and closes (with True); EXIT cancels."""

	def __init__(self, session):
		latime, inaltime = _desktop()
		self.skin = skinSetari(latime, inaltime)
		Screen.__init__(self, session)
		self.setTitle(_("Setări navigator"))
		self.c = S.initConfig()
		self["descriere"] = StaticText("")
		self["nota"] = StaticText(_("OK: salvează. EXIT: renunță."))
		self._favorite = ConfigNothing()
		self._sterge = ConfigNothing()
		self._sterge_hbbtv = ConfigNothing()
		# interface started before update (old setari.py in memory, new ecrane.py): empty list and restart
		# question, not screen crash (moduleVechi)
		self._vechi = False
		try:
			randuri = self._randuri()
		except (KeyError, AttributeError) as e:
			if not moduleVechi(e):
				raise
			print("[HdsNavigator] setari.py din memorie e mai vechi decat cel de pe disc (%r): cer repornirea" % e)
			randuri, self._vechi = [], True
		ConfigListScreen.__init__(self, randuri, session=session)
		self["actiuni"] = ActionMap(["SetupActions"], {
			"ok": self.ok,
			"save": self.salveaza,
			"cancel": self.keyCancel,
		}, -2)
		self["config"].onSelectionChanged.append(self._descriere)
		self.onLayoutFinish.append(self._descriere)
		# style rows appear and disappear based on border and pulse, HbbTV ones based on main HbbTV setting
		for e in (self.c.chenar, self.c.chenar_puls, self.c.hbbtv):
			e.addNotifier(self._randuriSchimbate, initial_call=False)
		self.onClose.append(self._faraNotificari)
		if self._vechi:
			self["descriere"].setText(_("Repornește interfața ca să folosești actualizarea."))
			self.onFirstExecBegin.append(self._cereRepornirea)

	def _cereRepornirea(self):
		self.session.openWithCallback(self._dupaIntrebare, MessageBox, "%s\n%s" % (
			_("Repornește interfața ca să folosești actualizarea."), _("Repornești interfața acum?")), MessageBox.TYPE_YESNO)

	def _dupaIntrebare(self, da):
		if not da:
			self.close()
			return
		from Screens.Standby import TryQuitMainloop
		# on an ongoing recording, TryQuitMainloop asks; at No, the empty screen closes
		self.session.openWithCallback(lambda *_a: self.close(), TryQuitMainloop, 3)

	def _randuri(self):
		n = len(S.citesteFavorite())
		return [
			getConfigListEntry(_(S.ETICHETE["pagina_pornire"]), self.c.pagina_pornire, "pagina_pornire"),
			getConfigListEntry(_(S.ETICHETE["marire"]), self.c.marire, "marire"),
			getConfigListEntry(_(S.ETICHETE["font_minim"]), self.c.font_minim, "font_minim"),
			getConfigListEntry(_(S.ETICHETE["desen"]), self.c.desen, "desen"),
			getConfigListEntry(_(S.ETICHETE["cache_disc"]), self.c.cache_disc, "cache_disc"),
			getConfigListEntry(_(S.ETICHETE["pastreaza_youtube"]), self.c.pastreaza_youtube, "pastreaza_youtube"),
			getConfigListEntry(_(S.ETICHETE["youtube_reluare_derulare"]), self.c.youtube_reluare_derulare, "youtube_reluare_derulare"),
			getConfigListEntry(_(S.ETICHETE["spatial_ecran"]), self.c.spatial_ecran, "spatial_ecran"),
			getConfigListEntry(_(S.ETICHETE["bara_fara_animatie"]), self.c.bara_fara_animatie, "bara_fara_animatie"),
			getConfigListEntry(_(S.ETICHETE["agent_tv"]), self.c.agent_tv, "agent_tv"),
			getConfigListEntry(_(S.ETICHETE["opreste_iptv"]), self.c.opreste_iptv, "opreste_iptv"),
			getConfigListEntry(_(S.ETICHETE["chenar"]), self.c.chenar, "chenar"),
		] + [
			getConfigListEntry(_(S.ETICHETE[k]), getattr(self.c, k), k) for k in S.randuriChenar(self.c)
		] + [
			getConfigListEntry(_(S.ETICHETE["hbbtv"]), self.c.hbbtv, "hbbtv"),
		] + [
			getConfigListEntry(_(S.ETICHETE[k]), getattr(self.c, k), k) for k in S.randuriHbbtv(self.c)
		] + [
			getConfigListEntry(_(S.ETICHETE["sterge_hbbtv"]), self._sterge_hbbtv, "sterge_hbbtv"),
			getConfigListEntry(_("Favorite (%d)") % n, self._favorite, "favorite"),
			getConfigListEntry(_("Șterge datele de navigare"), self._sterge, "sterge"),
		]

	def _randuriSchimbate(self, element=None):
		"""Border or pulse on/off: list again, with cursor on the same setting."""
		curent = self["config"].getCurrent()
		lista = self._randuri()
		self["config"].setList(lista)
		if curent is not None and len(curent) > 1:
			for i, rand in enumerate(lista):
				if rand[1] is curent[1]:
					self["config"].setCurrentIndex(i)
					break
		self._descriere()

	def _faraNotificari(self):
		for e in (self.c.chenar, self.c.chenar_puls, self.c.hbbtv):
			if self._randuriSchimbate in e.notifiers:
				e.notifiers.remove(self._randuriSchimbate)

	def _stil(self):
		"""Border style settings (saved or discarded together with the others)."""
		return tuple(getattr(self.c, k) for k in S.CHEI_STIL)

	def _cheie(self):
		r = self["config"].getCurrent()
		return r[2] if r and len(r) > 2 else None

	def _descriere(self):
		cheie = self._cheie()
		texte = {
			"favorite": _("OK: lista paginilor favorite."),
			"sterge": _("OK: șterge istoricul, cookie-urile, datele site-urilor și mărirea ținută minte."),
		}
		if cheie in S.DESCRIERI:
			self["descriere"].setText(_(S.DESCRIERI[cheie]))
		else:
			self["descriere"].setText(texte.get(cheie, ""))

	def ok(self):
		cheie = self._cheie()
		if cheie == "pagina_pornire":
			self.session.openWithCallback(self._dupaPagina, VirtualKeyBoard, title=_(S.ETICHETE["pagina_pornire"]),
				text=self.c.pagina_pornire.value)
		elif cheie == "favorite":
			self.session.openWithCallback(self._dupaFavorite, HdsNavigatorFavorite)
		elif cheie == "sterge":
			self.session.openWithCallback(self._stergeDatele, MessageBox,
				_("Ștergi datele de navigare? Se șterg cookie-urile, datele site-urilor și mărirea ținută minte. Favoritele rămân."),
				MessageBox.TYPE_YESNO)
		elif cheie == "sterge_hbbtv":
			self.session.openWithCallback(self._stergeHbbtv, MessageBox,
				_("Ștergi datele aplicațiilor HbbTV? Se șterg cookie-urile și datele salvate de aplicațiile canalelor."),
				MessageBox.TYPE_YESNO)
		else:
			self.salveaza()

	def _dupaPagina(self, text=None):
		if text is None:
			return
		a = S.adresaBuna(text)
		if not a:
			self.session.open(MessageBox, _("Adresa nu se poate deschide."), MessageBox.TYPE_ERROR, timeout=4)
			return
		self.c.pagina_pornire.value = a
		self["config"].invalidateCurrent()

	def _dupaFavorite(self, adresa=None):
		self["config"].setList(self._randuri())

	def _stergeDatele(self, da=False):
		if not da:
			return
		if L.cedeaza() is not None:   # an automatically started and unseen HbbTV application leaves the place
			self.session.open(MessageBox, _("Închide întâi navigatorul, apoi șterge datele."), MessageBox.TYPE_INFO, timeout=5)
			return
		octeti = S.stergeDatele()
		print("[HdsNavigator] datele de navigare sterse (%d octeti)" % octeti)
		self.session.open(MessageBox, _("Datele de navigare au fost șterse."), MessageBox.TYPE_INFO, timeout=4)

	def _stergeHbbtv(self, da=False):
		if not da:
			return
		nav = L.cedeaza()   # an automatically started and unseen HbbTV application stops immediately
		if nav is not None:
			text = _("Închide întâi aplicația HbbTV, apoi șterge datele.") if nav.mod == L.MOD_HBBTV else \
				_("Închide întâi navigatorul, apoi șterge datele.")
			self.session.open(MessageBox, text, MessageBox.TYPE_INFO, timeout=5)
			return
		octeti = S.stergeDateleHbbtv()
		print("[HdsNavigator] datele HbbTV sterse (%d octeti)" % octeti)
		self.session.open(MessageBox, _("Datele HbbTV au fost șterse."), MessageBox.TYPE_INFO, timeout=4)

	def salveaza(self):
		for x in (self.c.pagina_pornire, self.c.chenar, self.c.marire, self.c.font_minim, self.c.desen, self.c.hbbtv_semn,
				self.c.hbbtv_autostart, self.c.hbbtv_virtual, self.c.hbbtv, self.c.hbbtv_clar, self.c.cache_disc, self.c.pastreaza_youtube, self.c.youtube_reluare_derulare, self.c.spatial_ecran, self.c.bara_fara_animatie, self.c.hbbtv_cadre_reduse):
			x.save()
		for x in self._stil():
			x.save()
		from Components.config import configfile
		configfile.save()
		try:
			# HbbTV and automatic startup apply immediately (Components/HdsHbbtvPornire.setari_salvate)
			from Components import HdsHbbtvPornire
			HdsHbbtvPornire.setari_salvate()
		except Exception as e:
			print("[HdsNavigator] setarile HbbTV: %s" % e)
		self.close(True)

	def keyCancel(self):
		self._faraNotificari()   # discarding sets old values: list is not rebuilt
		for x in (self.c.pagina_pornire, self.c.chenar, self.c.marire, self.c.font_minim, self.c.desen, self.c.hbbtv_semn,
				self.c.hbbtv_autostart, self.c.hbbtv_virtual, self.c.hbbtv, self.c.hbbtv_clar, self.c.cache_disc, self.c.pastreaza_youtube, self.c.youtube_reluare_derulare, self.c.spatial_ecran, self.c.bara_fara_animatie, self.c.hbbtv_cadre_reduse):
			x.cancel()
		for x in self._stil():
			x.cancel()
		self.close(False)
