# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# ecrane.py: ecranele navigatorului web pe televizor.
#
# HdsNavigatorEcran: fereastra pe tot ecranul care tine navigatorul deschis. Pana la prima pagina arata progresul (se
# cauta interfata camului, se porneste navigatorul, se incarca pagina, cu bara); apoi navigatorul (alt proces) are
# ecranul si telecomanda (lansator.py). Ferestrele cerute de pagina sau de telecomanda le deschide tot ea, peste
# navigatorul ascuns: tastatura (VirtualKeyBoard, cu puncte in loc de litere la parole), bara de adresa,
# utilizatorul si parola, alert/confirm/prompt, lista unui <select>, meniul navigatorului, favoritele, setarile. Dupa
# fiecare, navigatorul primeste iar ecranul (Navigator.reia).
#
# Modul aplicatie (0.7.5, meniul „Aplicații”, Screens/HdsAplicatii.py): o scurtatura din Components/HdsAplicatii.py,
# pe tot ecranul, cu profilul ei, agentul si harta tastelor (lansator.MOD_APLICATIE); EXIT o inchide si intoarce grila.
#
# Doua moduri: MOD_CAM (butonul din ecranul camului: numai adresa interfetei web a camului, gasita la rulare de
# Components/HdsInterfeteCam.py, nimic pe disc) si MOD_OBISNUIT (meniul „Navigator web”: orice adresa, pagina de
# pornire, favorite, profil).
#
# Modul cam (0.2.8): butonul Albastru din „Module de acces condiționat” (Screens/CamSetup.py) si
# „Deschide pe televizor” din paginile web /conditional-access si /browser. Cand pagina camului cere utilizator si
# parola, prima data raspunde ecranul, cu datele citite pe receptor (intrare_cam.py), fara nicio fereastra; daca nu se
# gasesc sau nu merg, le scrie omul in tastatura. Fara cam pornit sau fara pagina web: numai mesajul (fara codul QR).
#
# Navigatorul (pachetul hds-navigator) vine cu imaginea. Daca totusi lipseste (de exemplu in emulator) sau nu se poate
# folosi: un mesaj, iar in modul cam rezerva, un cod QR spre pagina „Interfețe CAM” din interfata web
# (HdsNavigatorRezerva). Nu se instaleaza nimic de aici: imaginea nu are feed online.
#
# Skinurile: blocurile HdsNavigator* din skinul ales, altfel skinurile de mai jos, facute la deschidere dupa marimea
# ecranului (1920x1080 sau 1280x720), numai cu fontul „Regular” si culori scrise direct.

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

# uid-ul navigatorului in modul aplicatie (lansator.argumente: --utilizator numai in modul HbbTV, deci root)
UID_NAVIGATOR_APLICATIE = 0

TERMEN_CAUTARE_S = 10      # cautarea interfetei camului (HdsInterfeteCam: cel mult 8 s)
PAS_CAUTARE_MS = 250
_panouri_cam = {}          # o singura deschidere pe sesiune, inclusiv cat asteapta HTTP
# modul cam: motivele pentru care nu se arata codul QR spre /interfaces-cam (nu ruleaza niciun cam, camul n-are pagina
# web): acolo n-ar fi nimic de deschis, deci ramane numai mesajul, pe ecranul de progres (OK sau EXIT il inchid)
MOTIVE_FARA_REZERVA = ("fara-cam", "fara-web", "web-nu-raspunde", "modul-schimbat")


def _scara(latime, inaltime):
	def x(v):
		return int(round(v * latime / 1920.0))

	def y(v):
		return int(round(v * inaltime / 1080.0))
	return x, y


def skinEcran(latime, inaltime):
	"""Fereastra pe tot ecranul, cu cardul progresului in mijloc."""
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
	"""Codul QR spre pagina „Interfețe CAM”, cu motivul si adresa."""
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
		# valorile aproape cat etichetele (cu 16 erau greu de citit); skinul HDSatelit are ecranul lui (skin.xml)
		"pl": pl, "ph": ph, "m": x(30), "ll": pl - 2 * x(30), "lh": y(400), "f": y(30), "sf": y(28), "ih": y(56),
		"dy": y(450), "dh": y(170), "df": y(28), "ny": y(640), "nh": y(100), "nf": y(26),
	}


def _desktop():
	s = getDesktop(0).size()
	return s.width(), s.height()


def instalat(mediu=None):
	return (mediu or L.Mediu()).exista(L.CALE_LANSATOR)


def adresaCam(interfata):
	"""Adresa interfetei web a camului, deschisa chiar pe receptor: gazda anume pe care asculta camul, altfel
	127.0.0.1 (si cand asculta numai pe receptor)."""
	gazda = interfata.get("gazda") or "127.0.0.1"
	schema = interfata.get("schema") or "http"
	g = "[%s]" % gazda if ":" in gazda else gazda
	return "%s://%s:%d/" % (schema, g, int(interfata.get("port") or 0)), gazda, schema


def gazdaSimpla(gazda):
	"""Gazda fara paranteze drepte (IPv6) si cu litere mici, ca sa se poata compara."""
	return (gazda or "").strip().strip("[]").lower()


def moduleVechi(eroare, module=None):
	"""0.7.5 (NVK, Vu+ Solo 4K, 15.11.2026): Adevarat cand eroarea (KeyError sau AttributeError) vine din setari.py sau
	lansator.py ramase in memorie de la pornirea interfetei, mai vechi decat cele de pe disc: opkg a scris o versiune noua
	a imaginii fara repornirea interfetei (o extensie din Extensii care trage enigma2-hdsatelit, ca ServiceApp, sau opkg
	scris de mana), iar ecrane.py se incarca abia la deschidere, deci nou. Atunci ecrane.py nou cere chei pe care
	modulul vechi nu le are (KeyError 'agent_tv' in Setari navigator). Semnul: numele care lipseste e scris in fisierul
	.py de pe disc al unuia dintre module. Altfel (o greseala adevarata) Fals, iar eroarea merge mai departe."""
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
	s.update(S.setariChenar(c))   # stilul chenarului
	return s


class TastaturaParola(VirtualKeyBoard):
	"""Tastatura pentru campurile de parola ale paginilor. Literele se vad in clar cat le
	scrii (fara puncte), ca la orice camp; numele clasei ramane, dupa el se recunoaste un camp de parola (campuri.py)."""

	def __init__(self, session, title="", text=""):
		VirtualKeyBoard.__init__(self, session, title=title, text=text)
		self.hdsCampSecret = True
		self.skinName = "VirtualKeyBoard"


# ---------------------------------------------------------------- fereastra navigatorului

class HdsNavigatorEcran(Screen, L.Ascultator):
	"""mod: L.MOD_OBISNUIT (adresa sau pagina de pornire) sau L.MOD_CAM (cauta interfata camului; `port` o alege
	dintre mai multe)."""

	def __init__(self, session, mod=L.MOD_OBISNUIT, adresa=None, port=None, aplicatie=None):
		latime, inaltime = _desktop()
		self.skin = skinEcran(latime, inaltime)
		Screen.__init__(self, session)
		self.mod = mod
		self.adresa = adresa
		self.port = port            # modul cam: interfata cu acest port, cand camul are mai multe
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
		self.interfata = None       # modul cam: interfata deschisa (portul, schema, gazda), din HdsInterfeteCam
		self._intrare_incercata = False   # modul cam: datele de pe receptor s-au dat o data (intrare_cam.py)
		self.aplicatie = aplicatie or {}  # modul aplicatie: scurtatura (Components/HdsAplicatii)
		if mod == L.MOD_APLICATIE:
			titlu = self.aplicatie.get("titlu") or _("Aplicații")
		else:
			titlu = _("Interfața web a modulului") if mod == L.MOD_CAM else _("Navigator web")
		self.setTitle(titlu)
		self["titlu"] = StaticText(titlu)
		self["pas"] = StaticText("")
		self["nota"] = StaticText("")
		self["jos"] = StaticText(_("EXIT: renunță"))
		self["umplere"] = Label("")
		self["actiuni"] = ActionMap(["OkCancelActions"], {
			"ok": self.ok,
			"cancel": self.renunta,
		}, -1)
		self.ceas = eTimer()
		self.ceas.callback.append(self._verificaCautarea)
		# la prima intrare in executie, nu la asezare: la asezare ecranul nu e inca modal, iar o fereastra deschisa
		# atunci (rezerva camului cand navigatorul lipseste) ar fi refuzata de Session.open
		self.onFirstExecBegin.append(self._incepe)
		self.onClose.append(self._laInchidere)

	# ------------------------------------------------ progresul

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

	# ------------------------------------------------ inceputul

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
			# NAV10: navigatorul imaginii lipseste (Vu+ Solo SE pe NAND): se instaleaza acum din feed, fara alta intrebare
			if cale == L.CALE_LANSATOR and L.cereInstalareaNavigatorului():
				self._faraNavigator("se-instaleaza")
			else:
				self._faraNavigator("lipsa")
			return
		self._continua()

	def _continua(self):
		if self.mod == L.MOD_CAM:
			# interfata web a modulului se deschide si cat merge asistenta (captura e refuzata cat navigatorul e pe ecran)
			self._cautaCam()
		elif self.mod == L.MOD_APLICATIE:
			self._pornesteAplicatie()
		else:
			c = S.initConfig()
			self._pornesteObisnuit(self.adresa or S.adresaBuna(c.pagina_pornire.value) or S.PAGINA_IMPLICITA)

	# ------------------------------------------------ interfata camului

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
			# Patru reluari la 4 s, numai dupa lipsa HTTP a unui proces recent. PID-ul nu dovedeste HTTP.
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

	# ------------------------------------------------ navigatorul obisnuit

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

	# ------------------------------------------------ aplicatia (meniul „Aplicații”)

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
		# setari.py ramas din interfata dinainte de actualizare nu are agent_tv (moduleVechi): agentul implicit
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
		"""Aplicatia poate elibera canalul IPTV inainte de primul film; referinta ramane pana la iesire."""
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
		self._pas(_("Navigatorul este pe ecran."), -1, _("EXIT: închide"))
		self["jos"].setText("")

	def laEcranInapoi(self):
		# dupa fbClass.unlock() enigma2 isi redeseneaza tot ecranul: fereastra aceasta il acopera pe tot
		if self.inchis or self.instance is None:
			return
		self.hide()
		self.show()

	# ------------------------------------------------ mouse-ul (Components/HdsMouseUsb si panoul web, lansator.mouse)

	def hdsMouseMiscare(self, x, y):
		"""Mouse-ul USB s-a miscat: cat pagina se vede, sageata o deseneaza navigatorul (cursorul enigma2 nu se poate
		desena peste el). True = luat de navigator."""
		return bool(self.nav is not None and not self.inchis and self.nav.mouse("misca", x, y))

	def hdsGestMouse(self, fel, x=None, y=None, clicuri=1, pasi=0, **_rest):
		"""Clicul (si dublul clic: doua clicuri, pagina le socoteste singura), rotita si clicul dreapta (Inapoi) merg in
		pagina; clicul pe rotita (MENU, meniul navigatorului) si restul pe drumul obisnuit (None). Cat se vede ecranul
		de progres sau o fereastra a enigma2, tot drumul obisnuit."""
		nav = self.nav
		if nav is None or self.inchis or not nav.peEcran():
			return None
		rez = {"facut": "navigator", "ecran": self.__class__.__name__}
		if fel in ("clic", "dublu"):
			# "dublu" (cererea /api/mouse?fel=dublu) = doua clicuri; clicurile mouse-ului vin cate unul (clicuri=1, 2)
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
		# NAV11: navigatorul oprit cu SIGKILL cat filmul tinea decodorul -> canalul abia dupa eliberare (_decodorOpreste);
		# getattr: dupa Screen.doClose (self.__dict__ golit) un navigator care inca iesea poate chema aici
		self._dec_fortat = bool(getattr(getattr(self, "nav", None), "fortat_cu_film", False))
		if getattr(self, "inchis", True):
			return
		self.nav = None
		if motiv is None:
			self.close()
			return
		self._faraNavigator(motiv)

	# ------------------------------------------------ ferestrele peste navigator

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
		# un cuvant fara punct merge la cautarea Google (setari.adresaBuna)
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
		"""Modul cam (etapa 2): la prima cerere de utilizator si parola venita de la gazda
		interfetei, datele citite pe receptor (intrare_cam.py) se dau navigatorului fara nicio fereastra. A doua cerere
		(datele n-au mers), alta gazda sau datele negasite: tastatura, ca inainte. True daca s-a raspuns aici."""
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
		# Pagina/aplicatia a ajuns la iesirea ei; intoarcerea intermediara ramane in WPE.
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
			nav.ceresAdresa()  # raspunsul vine ca cerere „adresa”, cu adresa de acum in tastatura
			return
		if cheie == "favorite":
			self.session.openWithCallback(self._dupaFavorite, HdsNavigatorFavorite)
			return
		if cheie == "adauga":
			nav.ceresFavorit()  # raspunsul vine in laFavorit, care reia navigatorul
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
		"""Dupa Setari navigator deschise din meniul navigatorului: chenarul si stilul lui se vad pe loc (celelalte setari
		se folosesc la urmatoarea pornire), apoi navigatorul primeste iar ecranul."""
		if self.nav is None:
			return
		if salvat:
			self.nav.schimbaChenar(S.setariChenar(S.initConfig()))
		self.nav.reia()

	# ------------------------------------------------ fara navigator

	def _faraNavigator(self, motiv):
		"""Navigatorul nu se poate folosi: in modul cam rezerva cu codul QR, altfel un mesaj. Cand nu ruleaza niciun
		cam sau camul nu are interfata web, numai mesajul: pe telefon n-ar fi nimic de deschis."""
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
		print("[HdsNavigator] fara navigator: %s" % motiv)
		self.eroare = text
		if self.mod == L.MOD_CAM and motiv not in MOTIVE_FARA_REZERVA + ("asistenta",):
			local = bool(getattr(self, "interfata", None) and self.interfata.get("doar_local"))
			self.session.openWithCallback(lambda *a: self.close(), HdsNavigatorRezerva, text, local)
			return
		self._pas(text, -1)
		self["jos"].setText(_("OK sau EXIT: închide"))

	# ------------------------------------------------ taste si inchidere

	def ok(self):
		if self.eroare is not None:
			self.close()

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
				# NAV11: filmul inca tine decodorul si navigatorul inca iese: canalul nu porneste peste el. Screen.doClose
				# goleste ecranul imediat dupa, deci decodorul, serverul si canalul trec la IesireAmanata (ascultatorul
				# navigatorului si al serverului de acum), care le face la laOprit.
				print("[HdsNavigator] ecranul inchis cu filmul pe decodor: canalul dupa iesirea navigatorului")
				IesireAmanata(self, self.nav)
				return
		self._decodorOpreste()

	# ------------------------------------------------ filmele aplicatiei pe placa (Components/HdsDecodorWeb.py)
	#
	# O aplicatie pe tot ecranul (YouTube pentru televizor) reda filmele prin WebKit-ul cu video (Media Source Extensions
	# si <video>, quirk-ul hdsdvb): la primul film WebKit cere decodorul placii. Enigma2 opreste canalul (o data, pana la
	# iesirea din aplicatie), verifica memoria decodorului (HiSilicon), da dreptul pe video0/audio0 cat tine imprumutul si
	# muta fereastra video dupa dreptunghiul filmului din pagina. La "gata" dreptul se ia inapoi (urmatorul film il cere
	# din nou); la iesirea din aplicatie: serverul oprit, dispozitivele inapoi, procesele ramase cu ele oprite, imaginea pe
	# tot ecranul si canalul de dinainte pornit din nou. Mediul (sesiunea, memoria, fereastra) e cel al HbbTV. Altfel decat
	# in HbbTV, aplicatiile pornesc navigatorul ca root (fara --utilizator): serverul primeste legatura procesului root, iar
	# grupul dispozitivelor nu se schimba (root le poate deschide oricum). Fara WebKit-ul cu video serverul nu porneste.

	def _decodorPorneste(self, program=None):
		"""Serverul imprumutului pentru aplicatia de acum -> calea socketului (pentru mediul navigatorului) sau None."""
		self._dec_imprumutat = False
		self._dec_ref = None
		self._dec_server = None
		self._dec_fortat = False
		try:
			from Components import HdsHbbtvPornire as H
			from Components import HdsDecodorWeb as D
			self._dec_mediu = H.Mediu(self.session)
			# None (raspunsul nu e stiut inca, de pilda in prima secunda dupa pornirea enigma2) porneste serverul: pe un
			# WebKit fara video nu-l cere nimeni, iar pe unul cu video filmul aplicatiei ar ramane altfel fara decodor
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
		# NAV11: intai ce a mai trimis WebKit ("gata" sau legatura inchisa), cat laDecodorGata inca se poate face
		self._decodorCitesteRamase()
		self._dec_mediu = None
		s, self._dec_server = getattr(self, "_dec_server", None), None
		decodorInapoi(m, s, self._dec_ref, self._dec_imprumutat, getattr(self, "_dec_fortat", False))
		self._dec_imprumutat = False
		self._dec_ref = None
		self._dec_fortat = False

	def _decodorCitesteRamase(self):
		"""NAV11: Server.citeste_ramase (randurile si inchiderea legaturii care n-au ajuns inca la notificator)."""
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
		"""lansator.Ascultator (NAV11): True cat filmul aplicatiei tine decodorul; intai se citeste ce a ramas pe socket."""
		if getattr(self, "_dec_mediu", None) is None:
			return False
		self._decodorCitesteRamase()
		return bool(getattr(self, "_dec_imprumutat", False))

	def laDecodorCere(self):
		"""HdsDecodorWeb.Ascultator: True (decodorul e al navigatorului) sau motivul refuzului (un cuvant)."""
		m = getattr(self, "_dec_mediu", None)
		if m is None or self.inchis:
			return "aplicatie"
		if self._dec_imprumutat:
			return "ocupat"
		if not m.decodor_memorie_ok():
			print("[HdsNavigator] filmul aplicatiei: memoria decodorului lipseste, refuzat")
			return "memorie"
		if self._dec_ref is None:
			# NAV11: un canal care astepta eliberarea decodorului dupa aplicatia de dinainte nu mai porneste peste filmul
			# acesta; ramane canalul de dinainte, pornit la iesirea din aplicatia de acum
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
		# NAV11: daca navigatorul iese si astepta filmul, iesirea merge mai departe
		f = getattr(getattr(self, "nav", None), "decodorEliberat", None)
		if f is not None:
			f()


# ---------------------------------------------------------------- NAV11: canalul dupa o oprire fortata cu filmul pe decodor

# Dupa SIGKILL pe navigator cat filmul lui era pe decodor (AS262, Vu+ Solo SE, Broadcom MIPS): canalul de dinainte nu porneste
# pe loc, ci dupa cel putin CANAL_DUPA_FORTAT_MIN_S si dupa ce niciun alt proces decat enigma2 nu mai tine video0/audio0
# (HdsDecodorWeb.tinute_de_altii), verificat la CANAL_DUPA_FORTAT_PAS_MS; dupa CANAL_DUPA_FORTAT_MAX_S porneste oricum (cu un
# rand in jurnal: cine tine inca decodorul). Nimeni nu e omorat aici: procesele navigatorului au murit odata cu grupul.
CANAL_DUPA_FORTAT_MIN_S = 3
CANAL_DUPA_FORTAT_MAX_S = 10
CANAL_DUPA_FORTAT_PAS_MS = 500
_asteptari_canal = []        # ceasurile traiesc dupa inchiderea ecranului
_iesiri_amanate = []         # IesireAmanata: navigatoarele care inca ies cu filmul pe decodor, dupa inchiderea ecranului


def _numeProcese(pids):
	try:
		from Components import HdsDecodorWeb as D
		return D.nume_procese(pids)
	except Exception:
		return ",".join(str(p) for p in pids)


def decodorInapoi(m, s, ref, tinut, fortat):
	"""Sfarsitul imprumutului la iesirea din aplicatie: serverul oprit, dispozitivele inapoi (m.decodor_opreste), imaginea
	pe tot ecranul si canalul de dinainte (ref). tinut: filmul nu trimisese "gata"; fortat (NAV11): navigatorul a fost
	omorat cu SIGKILL cat filmul tinea decodorul (luat inainte de omorare: legatura inchisa de moartea procesului se citeste
	tot ca "gata"). Dupa fortat, sau cand alt proces decat enigma2 tine inca video0/audio0, canalul porneste prin
	CanalDupaEliberare, nu pe loc."""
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
			# NAV11 (AS262): procesul web omorat cu filmul pe decodor n-a facut VIDEO_STOP; canalul pornit pe loc peste el a
			# dus pe Broadcom MIPS la un Oops in driver. Canalul porneste abia dupa eliberarea dispozitivelor.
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
	"""NAV11: ecranul aplicatiei s-a inchis cat navigatorul inca iesea cu filmul pe decodor. Screen.doClose goleste
	ecranul (self.__dict__), deci mediul, serverul imprumutului si canalul de dinainte trec aici, iar obiectul acesta
	devine ascultatorul navigatorului (laDecodorTinut, laOprit) si al serverului (laDecodorGata). La laOprit: decodorInapoi."""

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
	"""Porneste canalul ref (mediu.porneste_serviciu) dupa eliberarea decodorului. ceas_nou, timp si tinute se inlocuiesc
	la probele de pe PC."""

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
		"""Fara canal: alt film a cerut intre timp decodorul (laDecodorCere ia ref-ul)."""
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


# ---------------------------------------------------------------- WEB0512A: semnalul canalului dupa iesirea din navigator

# AS470 (05.12, Novaler 4K PRO): dupa iesirea din navigator canalul de satelit a pornit fara semnal, iar reincercarile tunerului
# au fost refuzate (cod -1, reparat in lib/dvb/dvb.cpp: antena fixa); numai un zap pe alt canal si inapoi l-a adus (semnal in
# 461 ms). Aici: la SEMNAL_DUPA_S de la pornirea canalului se citeste starea tunerului. Prins, canal schimbat intre timp sau
# canal fara tuner (IPTV, fisier): nimic. Tunerul FAILED/LOSTLOCK si motorul oprit: o singura data, canalul se opreste si
# porneste din nou dupa SEMNAL_ZAP_PAUZA_MS, ca zap-ul omului (canalul pastrat in memorie de enigma2 3 s dupa oprire e
# eliberat, deci acordarea se face pe un canal nou, nu pe cel cazut). Fiecare pas lasa un rand [HdsNavigator] in jurnal.
SEMNAL_DUPA_S = 7            # prima reincercare a tunerului e la 5 s (eDVBChannel::hdsPlanificaReacordare) si prinde in ~1 s
SEMNAL_PAS_S = 2.5           # tunerul inca cauta (TUNING, motorul se misca): citesc din nou, pana la SEMNAL_MAXIM_S
SEMNAL_MAXIM_S = 25
SEMNAL_ZAP_PAUZA_MS = 3500   # eDVBResourceManager elibereaza canalul pastrat dupa 3000 ms
SEMNAL_DUPA_ZAP_S = 6
CAUTA = "cauta"              # starea_tunerului: acordarea e in curs
_verificari_semnal = []      # ceasurile traiesc dupa inchiderea ecranului


def starea_tunerului(nav=None):
	"""True (prins), False (FAILED/LOSTLOCK, motorul oprit), CAUTA (TUNING/IDLE sau motorul se misca), None (fara tuner,
	necunoscut)."""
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
	if stare == "LOCKED" or d.get("tuner_locked"):
		return True
	if stare in ("TUNING", "IDLE"):
		return CAUTA
	if stare not in ("FAILED", "LOSTLOCK"):
		return None
	try:
		from enigma import eDVBSatelliteEquipmentControl
		sec = eDVBSatelliteEquipmentControl.getInstance()
		if sec is not None and sec.isRotorMoving():
			return CAUTA
	except Exception:
		pass
	return False


class VerificareSemnal(object):
	"""Semnalul canalului ref dupa iesirea din navigator (WEB0512A). ceas_nou si stare se inlocuiesc la probele de pe PC."""

	def __init__(self, mediu, ref, ceas_nou=None, stare=None):
		self.m = mediu
		self.ref = ref
		self.stare = stare or (lambda: starea_tunerului(getattr(getattr(mediu, "session", None), "nav", None)))
		self.ceas = (ceas_nou or CanalDupaEliberare._ceasEnigma)(self._pas)
		self.etapa = "prima"
		self.gata = False
		self.trecut = 0.0          # secunde de la pornirea canalului, socotite din pasii ceasului

	def porneste(self):
		# o singura verificare odata: o iesire noua din navigator o inlocuieste pe cea veche (fara doua zap-uri suprapuse)
		for v in list(_verificari_semnal):
			v._termina()
		_verificari_semnal.append(self)
		self.trecut = float(SEMNAL_DUPA_S)
		self.ceas.start(SEMNAL_DUPA_S * 1000, True)
		return self

	def _ecranul(self):
		"""Ecranul din varf acum (session.current_dialog), ca sa stim daca omul a deschis ceva intre oprire si pornire."""
		return getattr(getattr(self.m, "session", None), "current_dialog", None)

	def _termina(self):
		self.gata = True
		self.ceas.stop()
		if self in _verificari_semnal:
			_verificari_semnal.remove(self)

	def _acelasi_canal(self):
		try:
			acum = getattr(self.m, "ref_curent", lambda: None)()
		except Exception:
			return False
		return acum == self.ref

	def _pas(self):
		if self.gata:
			return
		if self.etapa == "prima":
			if not self._acelasi_canal():
				print("[HdsNavigator] semnalul dupa iesire: alt canal ales intre timp, nu verific")
				return self._termina()
			s = self.stare()
			if s == CAUTA:
				# reincercarea tunerului (la ~5 s dupa caderea primei acordari) poate fi chiar acum in curs; altfel motorul
				if self.trecut + SEMNAL_PAS_S <= SEMNAL_MAXIM_S:
					self.trecut += SEMNAL_PAS_S
					self.ceas.start(int(SEMNAL_PAS_S * 1000), True)
					return
				print("[HdsNavigator] semnalul dupa iesire: tunerul cauta inca dupa %d s, nu schimb nimic" % SEMNAL_MAXIM_S)
				return self._termina()
			if s is None:
				print("[HdsNavigator] semnalul dupa iesire: canal fara tuner (IPTV, fisier) sau stare necunoscuta, nu schimb nimic")
				return self._termina()
			if s:
				print("[HdsNavigator] semnalul dupa iesire: tunerul a prins canalul in %.1f s" % self.trecut)
				return self._termina()
			print("[HdsNavigator] semnalul dupa iesire: fara semnal la %.1f s, canalul reporneste o data (ca un zap)" % self.trecut)
			self.ecran = self._ecranul()
			try:
				self.m.opreste_serviciu()
			except Exception as e:
				print("[HdsNavigator] semnalul dupa iesire, oprirea canalului: %s" % e)
				return self._termina()
			self.etapa = "zap"
			self.ceas.start(SEMNAL_ZAP_PAUZA_MS, True)
		elif self.etapa == "zap":
			try:
				acum = getattr(self.m, "ref_curent", lambda: None)()
			except Exception:
				acum = None
			if acum:
				print("[HdsNavigator] semnalul dupa iesire: un canal ruleaza deja (ales intre timp), nu-l schimb")
				return self._termina()
			if self._ecranul() is not getattr(self, "ecran", None):
				# in pauza omul a deschis altceva (navigatorul din nou, Media Center, asteptarea, un meniu): nu pornesc canalul
				# peste el; canalul porneste cum hotaraste ecranul acela la iesire
				print("[HdsNavigator] semnalul dupa iesire: alt ecran deschis in pauza, nu pornesc canalul peste el")
				return self._termina()
			try:
				self.m.porneste_serviciu(self.ref)
			except Exception as e:
				print("[HdsNavigator] semnalul dupa iesire, pornirea canalului: %s" % e)
				return self._termina()
			self.etapa = "dupa"
			self.ceas.start(SEMNAL_DUPA_ZAP_S * 1000, True)
		else:
			s = self.stare() if self._acelasi_canal() else None
			print("[HdsNavigator] semnalul dupa iesire, dupa repornire: %s" %
				("tunerul a prins canalul" if s is True else "tot fara semnal" if s is False else
				"tunerul cauta inca" if s == CAUTA else "stare necunoscuta"))
			self._termina()


def verificaSemnalDupa(m, ref):
	"""Porneste verificarea semnalului canalului de dinainte (WEB0512A); nicio greseala de aici nu opreste iesirea."""
	try:
		return VerificareSemnal(m, ref).porneste()
	except Exception as e:
		print("[HdsNavigator] semnalul dupa iesire: %s" % e)
		return None


# ---------------------------------------------------------------- rezerva: codul QR spre interfata web

def adresaPaginiiCam():
	"""http://<receptor>:<port>/interfaces-cam, sau None fara retea."""
	try:
		from Plugins.Extensions.HdsWebControl.plugin import adresaWeb
		baza = adresaWeb()
	except Exception as e:
		print("[HdsNavigator] adresa interfetei web: %s" % e)
		baza = None
	return baza + "/interfaces-cam" if baza else None


class HdsNavigatorRezerva(Screen):
	"""Motivul, codul QR si adresa paginii „Interfețe CAM” (butonul „Deschide” de acolo deschide interfata camului
	pe telefon). Codul nu contine nicio parola si niciun jeton: telefonul trece prin asocierea obisnuita."""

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
	"""Lista paginilor favorite. OK deschide; MENU ofera scoaterea. Intoarce adresa aleasa sau None."""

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


# ---------------------------------------------------------------- setari

class HdsNavigatorSetari(Screen, ConfigListScreen):
	"""Pagina de pornire, marirea, literele, desenul, chenarul si stilul lui (culoarea, forma, grosimea, pulsul, viteza:
	randuri care apar numai cu chenarul pornit, viteza numai cu pulsul pornit); randurile 'Favorite' si 'Șterge datele
	de navigare' se deschid cu OK. OK pe o setare salveaza si inchide (cu True); EXIT renunta."""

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
		# interfata pornita inainte de actualizare (setari.py vechi in memorie, ecrane.py nou): lista goala si intrebarea
		# de repornire, nu caderea ecranului (moduleVechi)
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
		# randurile stilului apar si dispar dupa chenar si dupa puls, cele HbbTV dupa setarea principala HbbTV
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
		# pe o inregistrare in curs TryQuitMainloop intreaba; la Nu ecranul gol se inchide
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
		"""Chenarul sau pulsul pornit / oprit: lista din nou, cu cursorul pe aceeasi setare."""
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
		"""Setarile stilului chenarului (salvate sau renuntate impreuna cu celelalte)."""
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
		if L.cedeaza() is not None:   # o aplicatie HbbTV pornita automat si nevazuta lasa locul
			self.session.open(MessageBox, _("Închide întâi navigatorul, apoi șterge datele."), MessageBox.TYPE_INFO, timeout=5)
			return
		octeti = S.stergeDatele()
		print("[HdsNavigator] datele de navigare sterse (%d octeti)" % octeti)
		self.session.open(MessageBox, _("Datele de navigare au fost șterse."), MessageBox.TYPE_INFO, timeout=4)

	def _stergeHbbtv(self, da=False):
		if not da:
			return
		nav = L.cedeaza()   # o aplicatie HbbTV pornita automat si nevazuta se opreste pe loc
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
			# HbbTV si pornirea automata se aplica pe loc (Components/HdsHbbtvPornire.setari_salvate)
			from Components import HdsHbbtvPornire
			HdsHbbtvPornire.setari_salvate()
		except Exception as e:
			print("[HdsNavigator] setarile HbbTV: %s" % e)
		self.close(True)

	def keyCancel(self):
		self._faraNotificari()   # renuntarea pune valorile vechi: lista nu se mai face din nou
		for x in (self.c.pagina_pornire, self.c.chenar, self.c.marire, self.c.font_minim, self.c.desen, self.c.hbbtv_semn,
				self.c.hbbtv_autostart, self.c.hbbtv_virtual, self.c.hbbtv, self.c.hbbtv_clar, self.c.cache_disc, self.c.pastreaza_youtube, self.c.youtube_reluare_derulare, self.c.spatial_ecran, self.c.bara_fara_animatie, self.c.hbbtv_cadre_reduse):
			x.cancel()
		for x in self._stil():
			x.cancel()
		self.close(False)
