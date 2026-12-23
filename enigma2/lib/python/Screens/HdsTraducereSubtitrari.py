# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# Subtitle translation: usual settings and All settings. Settings
# are edited locally. New keys remain only in memory and are shown masked. GREEN saves
# changed settings and keys; EXIT discards local changes. A change made in the
# meantime from the web remains if that field was not edited here. A missing key opens
# the keyboard directly. An existing key can be changed or deleted. The key keyboard
# uses the common keyboard, with a masked local field. Yellow tests the
# local configuration without saving. Blue opens instructions. Booting says what is
# missing for the subtitle track, including OCR for images. Current channel row
# (under boot, with translation on): No = subtitles are no longer translated on the running channel (T.puneOpritPeCanal,
# at GREEN, like the rest); the list of stopped channels, with Remove, is on the web page. The same
# settings and actions are in HdsWebControl, /translation-subtitles.

from __future__ import absolute_import

from copy import copy, deepcopy
from threading import Event

from enigma import getDesktop, eSubtitleWidget, eTimer

from Screens.Screen import Screen
from Screens.ChoiceBox import ChoiceBox
from Screens.VirtualKeyBoard import VirtualKeyBoard
from Components.ActionMap import ActionMap
from Components.ConfigList import ConfigListScreen
from Components.config import config, configfile, getConfigListEntry, ConfigSelection, ConfigSubsection, ConfigText, \
	ConfigYesNo
from Components.GUIComponent import GUIComponent
from Components.ScrollLabel import ScrollLabel
from Components.Sources.StaticText import StaticText
from Components.Sources.CanvasSource import CanvasSource

from Components import HdsTraducereSubtitrari as T

RANDURI_VIZIBILE = 9
AJUTOR_RANDURI = 6			# help box rows (30 px at 21 font); under the panel there is room left for the subtitle test
CONTOR_MS = 2000
TELEFON_MS = 1000
FUNDAL_PANOU = 0x10141a22		# panel color (#10141a22), for the QR code location when there is no code
LENT_MS = 1000				# above this, the test says the server is too slow for timely subtitles Translator
# regions when the translation module does not have its list (T.REGIUNI_AZURE): (code, name from portal)
REGIUNI_AZURE_REZERVA = (("", "Global"), ("westeurope", "West Europe"), ("northeurope", "North Europe"),
	("germanywestcentral", "Germany West Central"), ("francecentral", "France Central"), ("swedencentral", "Sweden Central"),
	("uksouth", "UK South"), ("switzerlandnorth", "Switzerland North"))


def _titluCheie(serv, idx):
	"""Title of the selection and keyboard for the service idx key. The translation may have different specifiers than the Romanian
	text: in tr.po "%s için API anahtarı %d" put the service name in %d, TypeError at OK and the interface crashed (forum
	1589, 16.11.2026). Now, when the translation does not receive the arguments, the Romanian text is taken (gate
	verifica_limbi_complete.py stops the construction with such a translation from now on)."""
	argumente = (idx + 1, T.numeServiciu(serv))
	if serv == "propriu":
		tradus, roman = _("Valoarea antetului %d pentru %s"), "Valoarea antetului %d pentru %s"
	else:
		tradus, roman = _("Cheia API %d pentru %s"), "Cheia API %d pentru %s"
	try:
		return tradus % argumente
	except (TypeError, ValueError, KeyError):
		print("[HdsTraducereSubtitrari] traducerea titlului cheii are alte specificatoare: %s" % roman)
		return roman % argumente


def _C():
	"""Components/HdsConfigurareTraducere (configuration with test, network search), or None if missing"""
	try:
		from Components import HdsConfigurareTraducere
		return HdsConfigurareTraducere
	except Exception as e:
		print("[HdsTraducereSubtitrari] configurarea: %s" % e)
		return None


def _deseneazaQr(ecran, sursa, text, fundal=FUNDAL_PANOU):
	"""QR code of the text on the CanvasSource of `sursa` of the screen (size from widget), or empty space. -> True
	if drawn"""
	c = ecran[sursa]
	latime = inaltime = 0
	for r in getattr(ecran, "renderer", []) or []:
		if getattr(r, "source", None) is c and r.instance is not None:
			latime, inaltime = r.instance.size().width(), r.instance.size().height()
	if not latime:
		return False
	try:
		if text:
			from Components.HdsQr import deseneaza
			deseneaza(c, text, latime, inaltime)
		else:
			c.clear()
			c.fill(0, 0, latime, inaltime, fundal)
		c.flush()
		return True
	except Exception as e:
		print("[HdsTraducereSubtitrari] codul QR: %s" % e)
		return False


def _E():
	"""Components/HdsTraducereEpg.py (guide translation), or None"""
	try:
		from Components import HdsTraducereEpg
		return HdsTraducereEpg
	except Exception:
		return None


def _X():
	"""Components/HdsTraducereTexte.py (teletext and HbbTV translation), or None"""
	try:
		from Components import HdsTraducereTexte
		return HdsTraducereTexte
	except Exception:
		return None


def _camp(s, nume):
	"""setting element `nume` from config.hds_traducere, or None (ConfigSubsection gives KeyError, not AttributeError)"""
	try:
		return getattr(s, nume)
	except (KeyError, AttributeError):
		return None


def _copieSetari(original):
	"""Local copies without the notifiers that change the translation during editing."""
	rezultat = ConfigSubsection()
	for nume, element in original.dict().items():
		if isinstance(element, ConfigText):
			# A new field has its own typing functions and its own help window.
			local = ConfigText(default=element.default, fixed_size=element.fixed_size,
				visible_width=element.visible_width)
			local.value = element.value
		else:
			local = copy(element)
			local.clearNotifiers()
		if hasattr(element, "choices"):
			local.choices = deepcopy(element.choices)
			local._descr = None
		setattr(rezultat, nume, local)
	return rezultat


def _t_lipsa(text):
	"""“For own address missing: <text>.” (field texts are marked in Components/HdsTraducereSubtitrari.py)"""
	return _("Pentru %s lipsește: %s.") % (T.numeServiciu("propriu"), _(text))


def _adresaWeb():
	"""http://<receiver IP>[:port] (HdsWebControl.adresaWeb), or None"""
	try:
		from Plugins.Extensions.HdsWebControl.plugin import adresaWeb
		return adresaWeb()
	except Exception as e:
		print("[HdsTraducereSubtitrari] adresa interfetei web: %s" % e)
		return None


def _numeLocal():
	"""name from the home network (hdsatelit.local), as a reserve written under the code"""
	try:
		from Plugins.Extensions.HdsWebControl.plugin import CALE_NUME_LOCAL, NUME_LOCAL_IMPLICIT
	except Exception:
		return "hdsatelit.local"
	try:
		with open(CALE_NUME_LOCAL, encoding="utf-8", errors="replace") as f:
			n = f.read(64).strip().lower()
		if n.endswith(".local"):
			n = n[:-6]
		if n and all(c.isalnum() or c == "-" for c in n):
			return n + ".local"
	except (IOError, OSError):
		pass
	return NUME_LOCAL_IMPLICIT + ".local"


def textRezultat(st):
	"""text on TV of a configurator task (HdsConfigurareTraducere.Configurator.status()), or "" """
	if not st:
		return u""
	fel = st.get("stare")
	if fel == "lucru":
		return _("Se probează pe receptor: %s") % (st.get("pas") or u"...")
	if fel == "ok":
		if st.get("rezerva") or (not st.get("proba") and st.get("mesaj")):
			# A saved key without translation (e.g. at daily limit) does not count as a successful attempt.
			return st.get("mesaj") or u""
		p = st.get("proba") or {}
		text = _("Gata: %s merge. Proba: %s") % (st.get("serviciu_nume") or u"", p.get("traducere") or u"")
		if st.get("nota_cheie"):
			if not p:
				return st["mesaj"]
			text = st["nota_cheie"] + u" " + text
		ms = p.get("ms") if p.get("ms") is not None else st.get("ms")
		if ms is not None:
			text += u" (%s)" % _secunde(ms)
			if ms > LENT_MS:
				text += u" " + (st.get("sfat_lent") or _("Serverul e prea lent pentru subtitrări la timp. Alege un "
					"serviciu din internet (Gemini, gratuit, fără card) sau un model mai mic."))
		if st.get("nota_rezerve"):
			# the former main one entered the reserves first (configurator message, already translated)
			text += u" " + st["nota_rezerve"]
		return text
	if fel in ("eroare", "regiune"):
		return _("Nu a mers: %s") % u" ".join(x for x in (st.get("mesaj"), st.get("ce_faci")) if x)
	return u""


class ProbaSubtitrare(GUIComponent):
	"""The real eSubtitleWidget: original and test translation, drawn like subtitles"""
	GUI_WIDGET = eSubtitleWidget

	def arata(self, text):
		if self.instance is not None and hasattr(self.instance, "showSample"):
			self.instance.showSample(text)

	def arataTraducerea(self, original, traducere):
		"""original, then translation below it, in the translation color (as in the "Below original" display)"""
		if self.instance is None:
			return
		if hasattr(self.instance, "showTranslationSample"):
			self.instance.showTranslationSample(original, traducere)
		else:
			self.arata(u"%s\n%s" % (original, traducere))

	def ascunde(self):
		if self.instance is not None:
			self.instance.clearPage()


def _scala(latime, inaltime):
	x = lambda v: int(round(v * latime / 1920.0))
	y = lambda v: int(round(v * inaltime / 1080.0))
	f = lambda v: max(12, int(round(v * inaltime / 1080.0)))
	return x, y, f


def _butoane(x, y, f, sus):
	rez = []
	for i, (nume, culoare) in enumerate((("key_red", "#9f1313"), ("key_green", "#1f771f"), ("key_yellow", "#a08000"),
			("key_blue", "#18188b"))):
		rez.append('<widget source="%s" render="Label" position="%d,%d" size="%d,%d" zPosition="5" font="Regular;%d" '
			'halign="center" valign="center" foregroundColor="#00ffffff" backgroundColor="%s" transparent="0" />'
			% (nume, x(270 + i * 348), sus, x(336), y(46), f(22), culoare))
	return "\n\t\t".join(rez)


def _skin(latime, inaltime):
	x, y, f = _scala(latime, inaltime)
	panou = "#10141a22"
	return """
	<screen name="HdsTraducereSubtitrari" position="0,0" size="%(l)d,%(h)d" flags="wfNoBorder" backgroundColor="#ff000000" title="Traducerea subtitrărilor">
		<widget name="proba" position="0,0" size="%(l)d,%(h)d" zPosition="2" transparent="1" />
		<eLabel position="%(px)d,%(py)d" size="%(pl)d,%(ph)d" backgroundColor="%(panou)s" zPosition="3" />
		<widget source="Title" render="Label" position="%(cx)d,%(ty)d" size="%(cl)d,%(th)d" font="Regular;%(tf)d" foregroundColor="#00ffffff" backgroundColor="%(panou)s" transparent="1" valign="center" zPosition="4" />
		<widget name="config" position="%(cx)d,%(ly)d" size="%(cl)d,%(lh)d" itemHeight="%(ih)d" font="Regular;%(lf)d" secondfont="Regular;%(vf)d" scrollbarMode="showOnDemand" backgroundColor="%(panou)s" zPosition="4" />
		<widget source="ajutor" render="Label" position="%(cx)d,%(ay)d" size="%(cl)d,%(ah)d" font="Regular;%(af)d" foregroundColor="#00d0d8e0" backgroundColor="%(panou)s" transparent="1" valign="top" zPosition="4" />
		%(butoane)s
	</screen>""" % {
		"l": latime, "h": inaltime, "panou": panou,
		"px": x(240), "py": y(30), "pl": x(1440), "ph": y(750),
		"cx": x(270), "cl": x(1380),
		"ty": y(38), "th": y(52), "tf": f(34),
		"ly": y(96), "lh": y(RANDURI_VIZIBILE * 46), "ih": y(46), "lf": f(26), "vf": f(24),
		"ay": y(96 + RANDURI_VIZIBILE * 46 + 10), "ah": y(AJUTOR_RANDURI * 30), "af": f(21),
		"butoane": _butoane(x, y, f, y(96 + RANDURI_VIZIBILE * 46 + 10 + AJUTOR_RANDURI * 30 + 16)),
	}


def _skinInstructiuni(latime, inaltime):
	x, y, f = _scala(latime, inaltime)
	panou = "#10141a22"
	return """
	<screen name="HdsTraducereInstructiuni" position="0,0" size="%(l)d,%(h)d" flags="wfNoBorder" backgroundColor="#ff000000" title="Instrucțiuni">
		<eLabel position="%(px)d,%(py)d" size="%(pl)d,%(ph)d" backgroundColor="%(panou)s" zPosition="1" />
		<widget source="Title" render="Label" position="%(cx)d,%(ty)d" size="%(cl)d,%(th)d" font="Regular;%(tf)d" foregroundColor="#00ffffff" backgroundColor="%(panou)s" transparent="1" valign="center" zPosition="2" />
		<widget name="text" position="%(cx)d,%(sy)d" size="%(tl)d,%(sh)d" font="Regular;%(sf)d" foregroundColor="#00e8eef4" backgroundColor="%(panou)s" transparent="1" zPosition="2" />
		<widget source="qr" render="Canvas" position="%(qx)d,%(sy)d" size="%(q)d,%(q)d" zPosition="2" />
		<widget source="qr_text" render="Label" position="%(qx)d,%(qty)d" size="%(q)d,%(qth)d" font="Regular;%(qtf)d" foregroundColor="#00e8eef4" backgroundColor="%(panou)s" transparent="1" halign="center" valign="top" zPosition="2" />
		<widget source="jos" render="Label" position="%(cx)d,%(jy)d" size="%(cl)d,%(jh)d" font="Regular;%(jf)d" foregroundColor="#00a8b4c0" backgroundColor="%(panou)s" transparent="1" valign="center" zPosition="2" />
	</screen>""" % {
		"l": latime, "h": inaltime, "panou": panou,
		"px": x(160), "py": y(40), "pl": x(1600), "ph": y(1000),
		"cx": x(200), "cl": x(1520), "tl": x(1110),
		"ty": y(52), "th": y(56), "tf": f(34),
		"sy": y(120), "sh": y(840), "sf": f(27),
		"q": y(400), "qx": x(1720) - y(400), "qty": y(530), "qth": y(300), "qtf": f(22),
		"jy": y(970), "jh": y(50), "jf": f(22),
	}


def textInstructiuni(serviciu):
	"""instructions screen text (same content as in web)"""
	d = T.instructiuni(serviciu)
	randuri = []
	if d.get("avertisment"):
		randuri.extend([d["avertisment"], u""])
	for i, pas in enumerate(d["pasi"]):
		randuri.append(u"%d. %s" % (i + 1, pas))
	randuri.append(u"")
	if d["cota"]:
		randuri.append(_("Cota gratuită: %s") % d["cota"])
	if d["depasire"]:
		randuri.append(_("La depășire: %s") % d["depasire"])
	randuri.append(d["verificat"] + ((u" " + d["sursa"]) if d["sursa"] else u""))
	return u"\n".join(randuri)


class HdsTraducereInstructiuni(Screen):
	"""step-by-step instructions for a service; left/right switch to other services"""

	def __init__(self, session, serviciu):
		marime = getDesktop(0).size()
		self.skin = _skinInstructiuni(marime.width(), marime.height())
		Screen.__init__(self, session)
		self.serviciu = serviciu if serviciu in T.SERVICII else T.SERVICII[0]
		self["text"] = ScrollLabel(u"")
		self["qr"] = CanvasSource()
		self["qr_text"] = StaticText(u"")
		self.onLayoutFinish.append(self._qr)
		self["jos"] = StaticText(_("Sus și jos derulează. Stânga și dreapta: alt serviciu. OK sau Ieșire închide."))
		# DirectionActions also gives the release (*Up) and hold (*Repeated): all linked, otherwise the log
		# writes "unknown action" at every key; held down, up/down scrolls further, left/right do not skip services
		self["actiuni"] = ActionMap(["OkCancelActions", "DirectionActions"], {
			"ok": self.close,
			"cancel": self.close,
			"up": self["text"].pageUp,
			"down": self["text"].pageDown,
			"upRepeated": self["text"].pageUp,
			"downRepeated": self["text"].pageDown,
			"left": lambda: self._alt(-1),
			"right": lambda: self._alt(1),
			"leftRepeated": self._nimic,
			"rightRepeated": self._nimic,
			"upUp": self._nimic,
			"downUp": self._nimic,
			"leftUp": self._nimic,
			"rightUp": self._nimic,
		}, -2)
		self._arata()

	def _nimic(self):
		pass

	def _alt(self, pas):
		i = (T.SERVICII.index(self.serviciu) + pas) % len(T.SERVICII)
		self.serviciu = T.SERVICII[i]
		self._arata()

	def _arata(self):
		self.setTitle(T.instructiuni(self.serviciu)["titlu"])
		self["text"].setText(textInstructiuni(self.serviciu))
		self._qr()

	def _qr(self):
		"""QR code to the official key page (https addresses only), with address written below"""
		pagina = T.instructiuni(self.serviciu).get("pagina_cheie") or u""
		if not pagina.startswith("https://"):
			pagina = u""
		if _deseneazaQr(self, "qr", pagina):
			self["qr_text"].setText((_("Scanează cu telefonul: pagina oficială") + u"\n" + pagina) if pagina else u"")


def _skinTelefon(latime, inaltime):
	x, y, f = _scala(latime, inaltime)
	panou = "#10141a22"
	q = y(620)
	return """
	<screen name="HdsTraducereTelefon" position="0,0" size="%(l)d,%(h)d" flags="wfNoBorder" backgroundColor="#ff000000" title="Configurează de pe telefon">
		<eLabel position="%(px)d,%(py)d" size="%(pl)d,%(ph)d" backgroundColor="%(panou)s" zPosition="1" />
		<widget source="Title" render="Label" position="%(cx)d,%(ty)d" size="%(cl)d,%(th)d" font="Regular;%(tf)d" foregroundColor="#00ffffff" backgroundColor="%(panou)s" transparent="1" valign="center" zPosition="2" />
		<widget source="qr" render="Canvas" position="%(cx)d,%(qy)d" size="%(q)d,%(q)d" zPosition="2" />
		<widget source="pasi" render="Label" position="%(rx)d,%(qy)d" size="%(rl)d,%(pph)d" font="Regular;%(pf)d" foregroundColor="#00e8eef4" backgroundColor="%(panou)s" transparent="1" valign="top" zPosition="2" />
		<widget source="stare" render="Label" position="%(rx)d,%(sy)d" size="%(rl)d,%(sh)d" font="Regular;%(sf)d" foregroundColor="#00f5d76e" backgroundColor="%(panou)s" transparent="1" valign="top" zPosition="2" />
		<widget source="adresa" render="Label" position="%(cx)d,%(ay)d" size="%(cl)d,%(ah)d" font="Regular;%(af)d" foregroundColor="#00ffffff" backgroundColor="%(panou)s" transparent="1" valign="top" zPosition="2" />
		<widget source="jos" render="Label" position="%(cx)d,%(jy)d" size="%(cl)d,%(jh)d" font="Regular;%(jf)d" foregroundColor="#00a8b4c0" backgroundColor="%(panou)s" transparent="1" valign="center" zPosition="2" />
	</screen>""" % {
		"l": latime, "h": inaltime, "panou": panou,
		"px": x(120), "py": y(40), "pl": x(1680), "ph": y(1000),
		"cx": x(170), "cl": x(1580), "ty": y(56), "th": y(64), "tf": f(38),
		"q": q, "qy": y(140), "rx": x(170) + q + x(60), "rl": x(1750) - (x(170) + q + x(60)),
		"pph": y(300), "pf": f(29), "sy": y(450), "sh": y(320), "sf": f(30),
		"ay": y(785), "ah": y(140), "af": f(28), "jy": y(950), "jh": y(50), "jf": f(22),
	}


class HdsTraducereTelefon(Screen):
	"""QR code that opens the receiver's step-by-step page on the phone: simple address http://<IP>/translation-configuration, the same every
	time (any number of scans, any number of phones, good for favorites). In the home network the web interface asks for nothing; only
	with a password set by the user for the web does the page ask for his password. The screen shows the result of the test started
	from the phone."""
	DESTINATIE = "/translation-configuration"

	def __init__(self, session):
		marime = getDesktop(0).size()
		self.skin = _skinTelefon(marime.width(), marime.height())
		Screen.__init__(self, session)
		self.setTitle(_("Configurează de pe telefon"))
		self["qr"] = CanvasSource()
		self["pasi"] = StaticText(_("Scanează codul cu camera telefonului. Se deschide pagina receptorului, deja "
			"conectată: alegi serviciul, îți faci cheia și o lipești. Receptorul o probează pe loc."))
		self["stare"] = StaticText(u"")
		self["adresa"] = StaticText(u"")
		self["jos"] = StaticText(_("OK sau Ieșire închide."))
		self["actiuni"] = ActionMap(["OkCancelActions"], {"ok": self.close, "cancel": self.close}, -1)
		self._lucrare = None
		self._ecranInchis = False
		self._bazaWeb = object()
		self._stareRetea = u""
		self._rezultat = u""
		self._ceas = eTimer()
		self._ceas.callback.append(self._bate)
		self.onLayoutFinish.append(self._porneste)
		self.onClose.append(self._inchis)

	def _porneste(self):
		if self._ecranInchis:
			return
		C = _C()
		if C is not None:
			try:
				self._lucrare = C.configurator().stare().get("id")
			except Exception as e:
				print("[HdsTraducereSubtitrari] configurarea: %s" % e.__class__.__name__)
		self._bate()
		self._ceas.start(TELEFON_MS, False)

	def _codul(self):
		if self._ecranInchis:
			return
		baza = _adresaWeb()
		self._stareRetea = (u"" if baza else
			_("Receptorul nu are legătură în rețea, deci pagina nu se poate deschide pe telefon."))
		if baza == self._bazaWeb:
			return
		self._bazaWeb = baza
		if not baza:
			_deseneazaQr(self, "qr", u"")
			self["adresa"].setText("http://" + _numeLocal() + self.DESTINATIE)
			return
		_deseneazaQr(self, "qr", baza + self.DESTINATIE)
		gazda = baza.split("//", 1)[-1]
		port = gazda[gazda.index(":"):] if ":" in gazda else u""
		self["adresa"].setText(_("Sau scrie în browser: %s\nsau %s") % (
			"http://" + _numeLocal() + port + self.DESTINATIE, baza + self.DESTINATIE))

	def _bate(self):
		if self._ecranInchis:
			return
		self._codul()
		C = _C()
		if C is not None:
			try:
				st = C.configurator().stare()
				self._rezultat = textRezultat(st) if st.get("id") != self._lucrare else u""
			except Exception as e:
				print("[HdsTraducereSubtitrari] starea configurarii: %s" % e.__class__.__name__)
		text = u"\n".join(t for t in (self._stareRetea, self._rezultat) if t)
		if self["stare"].getText() != text:
			self["stare"].setText(text)

	def _inchis(self):
		self._ecranInchis = True
		self._ceas.stop()


class HdsTraducereSubtitrari(Screen, ConfigListScreen):
	def __init__(self, session, alege_serviciu=False):
		marime = getDesktop(0).size()
		self.skin = _skin(marime.width(), marime.height())
		Screen.__init__(self, session)
		self.setTitle(_("Traducerea subtitrărilor"))
		self._ecranInchis = False
		self._regiuneProbei = None
		self._globale = T.initConfig()
		self.setari = _copieSetari(self._globale)
		self._initiale = {n: e.value for n, e in self.setari.dict().items()}
		self._cheiNoi = []
		self._rezultatSalvarii = None
		self._toate = False
		self._cheiPuse = set()			# services with address whose key was written just now, in this screen
		self._proxiuri = {}				# id(text element) -> proxy-row that shows its value
		self._realul = {}				# id(proxy-row) -> (text element, empty value text)
		ConfigListScreen.__init__(self, [], session=session)
		self["proba"] = ProbaSubtitrare()
		self["ajutor"] = StaticText(u"")
		self["key_red"] = StaticText(_("Cancel"))
		self["key_green"] = StaticText(_("Save"))
		self["key_yellow"] = StaticText(_("Probează traducerea"))
		self["key_blue"] = StaticText(_("Instrucțiuni"))
		self["actiuni"] = ActionMap(["OkCancelActions", "ColorActions"], {
			"ok": self.ok,
			"cancel": self.iesire,
			"red": self.anuleaza,
			"green": self.salveaza,
			"yellow": self.probeaza,
			"blue": self.instructiuni,
		}, -2)
		# rows to read (single choice): key status and counter
		self.randCheie = ConfigSelection(choices=[("cheie", self._textCheie())], default="cheie")
		self.randChei = []
		self.randAdaugaCheie = ConfigSelection(choices=[("adauga", _("OK adaugă"))], default="adauga")
		self.randPlugin = ConfigSelection(choices=[("groq", "MyTranslator")], default="groq")
		self.randContor = ConfigSelection(choices=[("contor", self._textContor())], default="contor")
		self.randContorEpg = ConfigSelection(choices=[("contor", self._textContorEpg())], default="contor")
		self.randContorTexte = ConfigSelection(choices=[("contor", self._textContorTexte())], default="contor")
		# Action rows open the track list, phone setup or local server search.
		self.randPistaOcr = ConfigSelection(choices=[("pista", _("OK pentru lista de piste"))], default="pista")
		self.randTelefon = ConfigSelection(choices=[("telefon", _("OK: cod QR"))], default="telefon")
		self.randFaraCheie = ConfigSelection(choices=[("fara_cheie", "OK")], default="fara_cheie")
		self.randCauta = ConfigSelection(choices=[("cauta", _("OK caută"))], default="cauta")
		self.randRezerve = ConfigSelection(choices=[("rezerve", u"")], default="rezerve")
		self.randProba = ConfigSelection(choices=[("proba", _("OK probează"))], default="proba")
		self.randInstructiuni = ConfigSelection(choices=[("instructiuni", _("OK le deschide"))], default="instructiuni")
		self.randToate = ConfigSelection(choices=[("toate", _("OK le deschide"))], default="toate")
		# current channel row: Yes = translated on the running channel; change is saved at GREEN
		self.randCanal = None
		self._canal = None
		try:
			acum = T.stareCanale()["acum"] if hasattr(T, "stareCanale") else None
		except Exception as eroare:
			print("[HdsTraducereSubtitrari] canalul de acum: %s" % eroare.__class__.__name__)
			acum = None
		if acum:
			self._canal = dict(acum)
			self.randCanal = ConfigYesNo(default=not acum["oprit"])
		self._textProba = None
		self._textMesaj = None
		self._textLucrare = None		# result of the search or configuration started from here
		self._cautareMea = False
		self._lucrareVazuta = None
		self._probaVazuta = None
		s = self.setari
		self._propriu = tuple(e for e in (_camp(s, c) for c in ("propriu_adresa", "propriu_metoda", "propriu_corp",
			"propriu_tip_corp", "propriu_antet", "propriu_raspuns", "propriu_cale")) if e is not None)
		# Groq and Cloudflare Workers: model (chosen from the proposed list or written) and Cloudflare account ID
		self._fixe = tuple(e for e in (_camp(s, "model_groq"), _camp(s, "model_nvidia"), _camp(s, "model_cloudflare"), _camp(s, "cont_cloudflare"))
			if e is not None)
		self._elemente = (s.pornit, s.serviciu, s.limba, s.afisare, s.tarziu, s.dvb, s.regiune, s.adresa_libre,
			s.adresa_openai, s.model_gemini, s.model_openai) + self._fixe + self._propriu + tuple(
			e for e in (_camp(s, "rezerve"), _camp(s, "bara"), _camp(s, "epg"), _camp(s, "epg_lista"), _camp(s, "sincron"), _camp(s, "ritm"), _camp(s, "citire"), _camp(s, "citire_nvidia"), _camp(s, "teletext"),
				_camp(s, "teletext_mod"), _camp(s, "hbbtv"), _camp(s, "hds_fara_cheie")) if e is not None)
		self._texte = (s.regiune, s.adresa_libre, s.adresa_openai, s.model_gemini, s.model_openai) + self._fixe + tuple(
			e for e in self._propriu if not hasattr(e, "choices"))
		C = _C()
		try:
			self._lucrareVazuta = C.configurator().stare().get("id") if C is not None else None
		except Exception:
			pass
		self._probaVazuta = self._semnProba()
		self._urmarite = [self.setari.serviciu, self.setari.pornit] + [e for e in (_camp(self.setari, c) for c in
			("propriu_metoda", "propriu_raspuns")) if e is not None]
		for e in self._urmarite:
			e.addNotifier(self._randuriSchimbate, initial_call=False)
		self._ceas = eTimer()
		self._ceas.callback.append(self._improspateaza)
		self._facLista()
		self.onExecBegin.append(self._improspateaza)
		self["config"].onSelectionChanged.append(self._selectie)
		self.onLayoutFinish.append(self._pornit)
		if alege_serviciu:
			self.onLayoutFinish.append(self._laServiciu)
		getattr(self, "onLayoutFinish", []).append(self._cozileAjutorului)
		self.onClose.append(self._inchis)

	def _cozileAjutorului(self):
		"""Enlarged text (Text size over 100 %, Components/HdsMarireText): the chosen row's help (top-aligned, changes
		with the row) has room for the last row's tails, from the 16 px free below it (at 130 % they were cut).
		At 100 % nothing changes."""
		try:
			from Components import HdsMarireText as MT
			MT.locPentruCozi(self._etichetaMarita("ajutor"), 12)
		except Exception as e:
			print("[HdsTraducereSubtitrari] textul marit: %s" % e)

	def _etichetaMarita(self, nume):
		sursa = self.get(nume)
		for r in getattr(self, "renderer", ()):
			if getattr(r, "source", None) is sursa and getattr(r, "instance", None) is not None:
				return r.instance
		return getattr(sursa, "instance", None)

	# ------------------------------------------------------------------ rows
	def _randuri(self):
		s = self.setari
		serv = s.serviciu.value
		# Service: each name with where it works, according to current addresses (and those written just now in the screen)
		pune = getattr(T, "puneEticheteleServiciilor", None)
		if pune is not None:
			pune(s)
		lista = [getConfigListEntry(_("Configurează de pe telefon"), self.randTelefon)]
		if T.poateFaraCheie(s):
			eticheta = T.textFaraCheie(s)[0]
			self._puneValoare(self.randFaraCheie, "fara_cheie", self._valoareCareIncape(eticheta, _("Serviciu neoficial, fără cheie"), u"OK"))
			lista.append(getConfigListEntry(eticheta, self.randFaraCheie))
		lista.append(getConfigListEntry(_("Traducerea subtitrărilor"), s.pornit))
		if self.randCanal is not None and s.pornit.value:
			lista.append(getConfigListEntry(_("Traducerea pe canalul de acum"), self.randCanal))
		if s.pornit.value:
			lista.append(getConfigListEntry(_("Pista de subtitrare și OCR"), self.randPistaOcr))
		lista.append(getConfigListEntry(_("Serviciul"), s.serviciu))
		if getattr(T, "SERVER_FARA_CHEIE", False) and _camp(s, "hds_fara_cheie") is not None:
			lista.append(getConfigListEntry(_("HD Satelit fără cheie, ca rezervă"), s.hds_fara_cheie))
		if _camp(s, "rezerve") is not None:
			self._puneValoare(self.randRezerve, "rezerve", self._textRezerve())
			lista.append(getConfigListEntry(_("Serviciile de rezervă"), self.randRezerve))
		if serv in ("libre", "openai"):
			lista.append(getConfigListEntry(_("Caută în rețeaua de acasă"), self.randCauta))
		# Multiple keys per service: minimum 3 key rows + add key row
		lista_chei = self._listaChei(serv)
		self._semnCheilor = (serv, len(lista_chei), getattr(T.chei(), "inCurs", lambda: False)())
		n_randuri = max(3, len(lista_chei)) if self._toate else 1
		if serv in ("microsoft", "google_gratuit"):
			n_randuri = 0
		while len(self.randChei) < max(1, n_randuri):
			idx = len(self.randChei)
			self.randChei.append(ConfigSelection(choices=[("cheie", "")], default="cheie"))
		for idx in range(n_randuri):
			r = self.randChei[idx]
			txt = self._textCheieIndice(idx)
			self._puneValoare(r, "cheie", txt)
			eticheta = (_("Valoarea antetului %d") if serv == "propriu" else _("Service access key %d")) % (idx + 1)
			lista.append(getConfigListEntry(eticheta, r))
		if serv not in ("microsoft", "google_gratuit"):
			lista.append(getConfigListEntry(_("Adaugă încă o cheie"), self.randAdaugaCheie))
		if serv == "groq" and T.campGroqMyTranslator() is not None:
			lista.append(getConfigListEntry(_("Folosește cheia și în pluginurile instalate"), self.randPlugin))
		if serv == "azure":
			lista.append(getConfigListEntry(_("Azure resource region"), self._proxi(s.regiune, _("Global"))))
		if serv == "libre":
			lista.append(getConfigListEntry(_("Adresa serverului"), self._proxi(s.adresa_libre, _("lipsește (OK o scrie)"))))
		if serv == "openai":
			lista.append(getConfigListEntry(_("Adresa serverului"), self._proxi(s.adresa_openai, _("lipsește (OK o scrie)"))))
		if serv == "cloudflare" and _camp(s, "cont_cloudflare") is not None:
			lista.append(getConfigListEntry(_("ID-ul contului Cloudflare"), self._proxi(s.cont_cloudflare,
				_("lipsește (OK îl scrie)"))))
		if serv == "propriu" and self._propriu:
			for camp, eticheta in (("propriu_adresa", _("Adresa (șablon)")), ("propriu_metoda", _("Metoda")),
					("propriu_corp", _("Corpul cererii (șablon)")), ("propriu_tip_corp", _("Felul corpului")),
					("propriu_antet", _("Numele antetului (opțional)")), ("propriu_raspuns", _("Felul răspunsului")),
					("propriu_cale", _("Calea traducerii în răspuns"))):
				e = _camp(s, camp)
				metoda, raspuns = _camp(s, "propriu_metoda"), _camp(s, "propriu_raspuns")
				if e is None or (camp in ("propriu_corp", "propriu_tip_corp") and metoda is not None and metoda.value != "POST"):
					continue
				if camp == "propriu_cale" and raspuns is not None and raspuns.value != "json":
					continue
				lista.append(getConfigListEntry(eticheta, e))
		if serv == "gemini":
			lista.append(getConfigListEntry(_("Modelul"), self._proxi(s.model_gemini, _("lipsește (OK îl scrie)"))))
		if serv == "openai":
			lista.append(getConfigListEntry(_("Modelul"), self._proxi(s.model_openai, _("lipsește (OK îl scrie)"))))
		if serv in ("groq", "nvidia", "cloudflare") and _camp(s, "model_" + serv) is not None:
			lista.append(getConfigListEntry(_("Modelul"), self._proxi(_camp(s, "model_" + serv),
				_("lipsește (OK îl scrie)"))))
		lista.append(getConfigListEntry(_("Probează traducerea"), self.randProba))
		lista.append(getConfigListEntry(_("Instrucțiuni"), self.randInstructiuni))
		lista.append(getConfigListEntry(_("Limba traducerii"), s.limba))
		lista.append(getConfigListEntry(_("Afișarea"), s.afisare))
		if _camp(s, "sincron") is not None:
			lista.append(getConfigListEntry(_("Imaginea și traducerea"), s.sincron))
		if _camp(s, "ritm") is not None:
			lista.append(getConfigListEntry(_("Subtitrările live și din vorbire"), s.ritm))
		lista.append(getConfigListEntry(_("Traducerea care întârzie"), s.tarziu))
		if _camp(s, "citire") is not None:
			lista.append(getConfigListEntry(_("Timpul de citire"), s.citire))
		lista.append(getConfigListEntry(_("Și subtitrările DVB (imagini)"), s.dvb))
		lista.append(getConfigListEntry(_("Ce s-a tradus"), self.randContor))
		if _camp(s, "citire_nvidia") is not None:
			lista.append(getConfigListEntry(_("Citește subtitrările traduse cu NVIDIA"), s.citire_nvidia))
		if _camp(s, "bara") is not None:
			lista.append(getConfigListEntry(_("Tradu bara de jos"), s.bara))
		if _camp(s, "epg") is not None:
			lista.append(getConfigListEntry(_("Tradu EPG"), s.epg))
			if _camp(s, "epg_lista") is not None:
				lista.append(getConfigListEntry(_("Tradu titlurile din lista de canale"), s.epg_lista))
			lista.append(getConfigListEntry(_("Ce s-a tradus din EPG"), self.randContorEpg))
		if _camp(s, "teletext") is not None:
			lista.append(getConfigListEntry(_("Tradu teletextul"), s.teletext))
			lista.append(getConfigListEntry(_("Teletextul tradus"), s.teletext_mod))
		if _camp(s, "hbbtv") is not None:
			lista.append(getConfigListEntry(_("Tradu HbbTV"), s.hbbtv))
		if _camp(s, "teletext") is not None or _camp(s, "hbbtv") is not None:
			lista.append(getConfigListEntry(_("Ce s-a tradus din teletext și HbbTV"), self.randContorTexte))
		if not self._toate:
			vizibile = self._numeVizibile()
			elemente = [getattr(s, n) for n in vizibile if _camp(s, n) is not None]
			butoane = (self.randTelefon, self.randFaraCheie, self.randPistaOcr, self.randCauta, self.randProba, self.randChei[0],
				self.randPlugin, self.randCanal)
			lista = [r for r in lista if self._real(r[1]) in elemente or r[1] in butoane]
		ascunse = self._ascunseSchimbate()
		text = (_("%d reglaje ascunse schimbate") % ascunse) if ascunse and not self._toate else _("OK le deschide")
		self._puneValoare(self.randToate, "toate", text)
		lista.append(getConfigListEntry(_("Reglajele uzuale") if self._toate else _("Toate reglajele"), self.randToate))
		return lista

	def _numeVizibile(self):
		serv = self.setari.serviciu.value
		campuri = {"azure": ("regiune",), "libre": ("adresa_libre",),
			"openai": ("adresa_openai", "model_openai"), "gemini": ("model_gemini",),
			"groq": ("model_groq",), "nvidia": ("model_nvidia",), "cloudflare": ("cont_cloudflare", "model_cloudflare"),
			"propriu": tuple(n for n in self.setari.dict() if n.startswith("propriu_"))}
		return ("pornit", "serviciu", "limba", "afisare", "dvb", "epg") + campuri.get(serv, ())

	def _ascunseSchimbate(self):
		vizibile = self._numeVizibile()
		return sum(1 for n, e in self.setari.dict().items() if n not in vizibile and e.value != e.default)

	def _listaChei(self, serv, marcate=False):
		lista = [(v, False) for v in (T.chei().citeste_toate().get(serv) or [])]
		for schimbare in self._cheiNoi:
			if schimbare["serviciu"] != serv:
				continue
			idx, valoare = schimbare.get("indice", 0), schimbare["valoare"]
			if valoare:
				if idx < len(lista):
					lista[idx] = (valoare, True)
				elif valoare not in [v for v, noua in lista]:
					lista.append((valoare, True))
			elif idx < len(lista):
				lista.pop(idx)
		return lista if marcate else [v for v, noua in lista]

	def _cheileLocale(self):
		"""(keys, addresses they belong to), those written here and not saved yet included"""
		ok, mesaj, date, legaturi = T.chei().pregatesteMaiMulte(self._cheiNoi, s=self.setari)
		self._eroareEditarii = mesaj if not ok else u""
		return {serv: valori[0] for serv, valori in (date or {}).items() if valori}, legaturi

	def _configuratiaLocala(self):
		cheile, legaturi = self._cheileLocale()
		cfg = T.configuratia(self.setari, cheile=cheile, legaturi=legaturi)
		cfg["_temporara"] = True
		return cfg

	def _facLista(self):
		curent = self["config"].getCurrent()
		lista = self._randuri()
		self["config"].list = lista
		self["config"].l.setList(lista)
		if curent is not None and len(curent) > 1:
			for i, rand in enumerate(lista):
				if rand[1] is curent[1]:
					self["config"].setCurrentIndex(i)
					break
		self._puneValoare(self.randCheie, "cheie", self._textCheie())
		for idx, r in enumerate(self.randChei):
			self._puneValoare(r, "cheie", self._textCheieIndice(idx))
		self["ajutor"].setText(self._textAjutor())

	def _proxi(self, element, gol):
		"""row showing the value of text field `element` (`gol` when empty); OK on it works on the element"""
		p = self._proxiuri.get(id(element))
		if p is None:
			p = ConfigSelection(choices=[("valoare", u"")], default="valoare")
			self._proxiuri[id(element)] = p
			self._realul[id(p)] = (element, gol)
		self._puneValoare(p, "valoare", (element.value or u"").strip() or gol)
		return p

	def _real(self, e):
		"""setting element behind a proxy-row (or the row itself)"""
		x = self._realul.get(id(e)) if e is not None else None
		return x[0] if x is not None else e

	def _improspateazaProxiurile(self):
		for e, gol in list(self._realul.values()):
			self._proxi(e, gol)

	def _randuriSchimbate(self, element=None):
		# other service (or on/off): the previous test result is no longer its own
		self._textProba = None
		try:
			self["proba"].ascunde()
		except Exception:
			pass
		self._facLista()

	def _curent(self):
		rand = self["config"].getCurrent() if "config" in self else None
		return self._real(rand[1]) if rand is not None and len(rand) > 1 else None

	def _selectie(self):
		self._textMesaj = None
		self["ajutor"].setText(self._textAjutor())

	def _textCheie(self):
		serv = self.setari.serviciu.value
		are = bool(self._listaChei(serv))
		if getattr(T.chei(), "inCurs", lambda: False)():
			return _("Se citesc cheile salvate. Încearcă din nou în câteva clipe.")
		if are and serv in getattr(T, "CU_ADRESA", ()) and serv not in self._cheiPuse:
			try:
				if T.configuratia(self.setari).get("cheie_oprita"):
					return " / ".join(self._listaChei(serv)) + ": " + _("pusă pentru alt server (OK o pune din nou)")
			except Exception as e:
				print("[HdsTraducereSubtitrari] cheia: %s" % e)
		if are:
			return " / ".join(self._listaChei(serv)) + ": " + _("pusă (OK schimbă)")
		if "cheie" in T.CERE.get(serv, ()):
			if hasattr(T, "textCheiDinNou") and T.chei().deDinNou():
				return _("trebuie pusă din nou (OK o scrie)")
			return _("lipsește (OK o scrie)")
		return _("nu trebuie (numai dacă serverul cere)")

	def _textCheieIndice(self, idx):
		serv = self.setari.serviciu.value
		chei_s = self._listaChei(serv)
		if getattr(T.chei(), "inCurs", lambda: False)():
			return _("Se citesc cheile salvate. Încearcă din nou în câteva clipe.")
		if idx >= len(chei_s):
			return _("lipsește (OK o scrie)")
		if any(c["serviciu"] == serv and c.get("indice") in (None, idx) for c in self._cheiNoi):
			return chei_s[idx] + ": " + _("introdusă local, nesalvată (VERDE salvează)")
		stari = T.chei().stare_chei(serv)
		if idx < len(stari):
			txt_stare = stari[idx]["stare_text"]
			return chei_s[idx] + ": " + _("pusă (%s, OK schimbă)") % txt_stare
		return chei_s[idx] + ": " + _("pusă (OK schimbă)")

	@staticmethod
	def _textContor():
		c = T.instanta().stare()["contor"]
		if not c["pagini"] and not c["cereri"]:
			return _("nimic încă")
		return _("%d pagini, %d din memorie") % (c["pagini"], c["din_memorie"])

	@staticmethod
	def _textContorEpg():
		E = _E()
		if E is None:
			return u""
		st = E.instanta().stare()
		c = st["contor"]
		if not c["cereri"] and not c["deja_in_limba"]:
			return _("nimic încă") if st["pornit"] or st.get("bara_activ") else _("oprită")
		return _("%d texte, %d semne") % (c["bucati"], c["semne"])

	@staticmethod
	def _textContorTexte():
		X = _X()
		if X is None:
			return u""
		bucati = semne = cereri = 0
		pornit = False
		for fel in X.FELURI:
			st = X.stare(fel)
			pornit = pornit or st["pornit"]
			bucati += st["contor"]["bucati"]
			semne += st["contor"]["semne"]
			cereri += st["contor"]["cereri"]
		if not cereri:
			return _("nimic încă") if pornit else _("oprită")
		return _("%d texte, %d semne") % (bucati, semne)

	def _textDetaliiContorTexte(self):
		X = _X()
		if X is None:
			return u""
		parti = []
		for fel, nume in (("teletext", _("Teletextul")), ("hbbtv", u"HbbTV")):
			st = X.stare(fel)
			c = st["contor"]
			parti.append(_("%s: texte traduse %d (%d semne trimise, din cota serviciului), cereri %d, deja în limba ta %d, "
				"sărite %d.") % (nume, c["bucati"], c["semne"], c["cereri"], c["deja_in_limba"], c["sarite"]))
			if c["ultima_eroare"]:
				parti.append(_("Ultima eroare (%s): %s") % (c["ultima_eroare"]["ora"], c["ultima_eroare"]["text"]))
		parti.append(_("OK pune contorul la zero."))
		return u" ".join(parti)

	def _textDetaliiContorEpg(self):
		E = _E()
		if E is None:
			return u""
		st = E.instanta().stare()
		c = st["contor"]
		parti = [_("Ghidul: texte traduse %d (%d semne trimise, din cota serviciului), cereri %d, deja în limba ta %d, "
			"sărite %d.") % (c["bucati"], c["semne"], c["cereri"], c["deja_in_limba"], c["sarite"])]
		parti.append(_("Traduceri ținute minte: %d (%s).") % (st["memorie"], _("și pe stick sau disc") if st["pe_disc"]
			else _("numai până la repornire; cu un stick sau un disc se păstrează")))
		if c["ms_mediu"] is not None:
			parti.append(_("Timp mediu: %s.") % _secunde(c["ms_mediu"]))
		erori = sum(c["erori"].values())
		if erori:
			parti.append(_("Erori: %d.") % erori)
		if c["ultima_eroare"]:
			parti.append(_("Ultima eroare (%s): %s") % (c["ultima_eroare"]["ora"], c["ultima_eroare"]["text"]))
		parti.append(_("OK pune contorul la zero."))
		return u" ".join(parti)

	def _textDetaliiContor(self):
		s = T.instanta().stare()
		c = s["contor"]
		# first the services stopped after key refusals: what happened and what to do (same texts as in web);
		# the box has AJUTOR_RANDURI rows, so the most important stays first
		parti = [u"%s %s" % (o["text"], o["ce_faci"]) for o in s.get("oprite") or []]
		if s.get("tv_stins_text"):
			# TV off: that's why the counter stops (0.6.2; only here and in web, not as a window)
			parti.append(s["tv_stins_text"])
		parti.append(_("Pagini: %d. Din memorie: %d. Traduse după afișare: %d. Sărite: %d. Cereri: %d.") % (c["pagini"],
			c["din_memorie"], c["dupa_afisare"], c["sarite"], c["cereri"]))
		if c.get("in_asteptare") is not None:
			parti.append(_("La timp, în așteptare (fără original pe ecran): %d.") % c["in_asteptare"])
		if c["ms_mediu"] is not None:
			parti.append(_("Timp mediu: %s.") % _secunde(c["ms_mediu"]))
		erori = sum(c["erori"].values())
		if erori:
			parti.append(_("Erori: %d.") % erori)
		if c["ultima_eroare"]:
			parti.append(_("Ultima eroare (%s): %s") % (c["ultima_eroare"]["ora"], c["ultima_eroare"]["text"]))
		if s["pauza_s"]:
			parti.append(_("Pauză după erori: încă %d s.") % s["pauza_s"])
		parti.append(_("OK pune contorul la zero."))
		return u" ".join(parti)

	def _textAjutor(self):
		e = self._curent()
		s = self.setari
		if self._textMesaj:
			return self._textMesaj
		if e is self.randToate:
			return _("OK schimbă vederea. Reglajele ascunse se păstrează. VERDE salvează tot; EXIT renunță.")
		if self.randCanal is not None and e is self.randCanal:
			nume = (self._canal or {}).get("nume") or u""
			return (nume + u": " if nume else u"") + _("Nu: pe canalul acesta subtitrările nu se mai traduc și nu mai "
				"pornesc singure pentru traducere.")
		if e is self.randPistaOcr:
			return self._diagnosticPista()["mesaj"]
		if e is s.pornit and hasattr(T, "diagnosticPornire"):
			text = self._diagnosticPista()["mesaj"]
			if not s.pornit.value and T.ceLipseste(self._configuratiaLocala()):
				text += " " + _("Choose a service, add its access key from your phone, then enable translation.")
			return text
		if self._textProba is not None and e in (s.serviciu, self.randProba):
			return self._textProba
		cfg = self._configuratiaLocala()
		lipsa = self._eroareEditarii or T.textCeLipseste(cfg)
		if e is self.randProba:
			return _("OK trimite o frază de probă serviciului ales. Răspunsul apare aici, iar originalul și traducerea se văd "
				"jos, ca subtitrările.") + ((u" " + lipsa) if lipsa else u"")
		if e is self.randInstructiuni:
			return _("OK deschide pașii pentru serviciul ales: contul, cheia gratuită, cota și ce se întâmplă la depășire.")
		if e is self.randFaraCheie:
			return T.textFaraCheie(s)[1]
		if e is self.randTelefon:
			return _("OK: un cod QR pentru telefon. Pe telefon îți faci cheia și o lipești; receptorul o probează pe loc.")
		if e is s.regiune:
			return _("OK: alegi regiunea din listă. O găsești în portal, la resursa Translator: Overview › Location. "
				"Global pentru o resursă Global.") + ((u" " + lipsa) if lipsa else u"")
		if e is self.randRezerve:
			text = _("Serviciul principal: %s. Din OK îl poți schimba cu alt serviciu gata de folosit („Fă-l "
				"principal”).") % T.numeServiciu(s.serviciu.value) + u" "
			intreg = self._textRezerveIntreg()
			if intreg:
				# entire list, immediately after the main one (it can be shorter on the row, to fit): name, where it
				# works, what is missing
				text += _("Rezervele, în ordine: %s.") % intreg + u" "
			text += _("Când serviciul principal nu răspunde (prea multe cereri, cota terminată, cheie refuzată, prea "
				"lent), receptorul trece singur la următorul din listă, fără mesaj. Fiecare serviciu cu cheia lui. OK "
				"schimbă lista.")
			for c in self._rezerve():
				try:
					ce = T.textCeLipseste(T.configuratia(s, serviciu=c))
				except Exception as eroare:
					print("[HdsTraducereSubtitrari] rezerva %s: %s" % (c, eroare))
					ce = u""
				if ce:
					text += u" " + ce
			return text
		if self._textLucrare and e in (self.randCauta, s.serviciu, s.adresa_libre, s.adresa_openai, s.model_openai):
			return self._textLucrare
		if e is self.randCauta:
			return _("OK caută singur serverul din casă (LibreTranslate sau Ollama) și îl probează. Adresa se poate "
				"scrie și de mână, mai jos.")
		if e in self._propriu:
			if e is _camp(s, "propriu_cale"):
				return _("Chei și indici despărțiți prin punct, de exemplu translatedText sau data.0.text; * ia toate "
					"elementele, lipite în ordine. Albastru: exemplul.")
			return _("Locurile {text}, {sursa} și {tinta} se înlocuiesc la fiecare cerere. Albastru: exemplul. Se "
				"scrie mai ușor din pagina web.") + ((u" " + lipsa) if lipsa else u"")
		if e is self.randContor:
			return self._textDetaliiContor()
		if e is self.randContorEpg:
			return self._textDetaliiContorEpg()
		if e is self.randContorTexte:
			return self._textDetaliiContorTexte()
		if e is not None and e is _camp(s, "teletext"):
			return _("Traduce paginile de teletext pe care le deschizi (tasta TEXT) în limba traducerii, cu aceleași "
				"servicii și chei. Pagina apare întâi în original, apoi tradusă. În teletext, AUDIO arată originalul "
				"paginii, iar MENU are aceleași alegeri. Consumă din cota serviciului, de aceea din fabrică e oprită; un "
				"text tradus o dată nu se mai cere.") + ((u" " + lipsa) if lipsa else u"")
		if e is not None and e is _camp(s, "teletext_mod"):
			return _("În pagină: rândurile traduse iau locul celor originale, în cele 40 de coloane ale paginii, cu "
				"aceleași culori; ce nu încape se taie cu „…”. Într-un panou: pagina originală, mai mică, în stânga, și "
				"traducerea întreagă în dreapta.")
		if e is not None and e is _camp(s, "hbbtv"):
			return _("Traduce textele văzute din aplicațiile HbbTV (tasta ROȘIE), ca „Traduce pagina” din browsere: "
				"numai textele de pe ecran, nu adresele, codul sau câmpurile de scris. Pagina apare întâi în original. "
				"Consumă din cota serviciului, de aceea din fabrică e oprită. Aplicațiile deschise pe https rămân "
				"deocamdată în original.") + ((u" " + lipsa) if lipsa else u"")
		if e is not None and e is _camp(s, "citire_nvidia"):
			return T.notaCitireNvidia()
		if e is not None and e is _camp(s, "bara"):
			return _("Traduce titlurile emisiunii de acum și ale celei următoare de pe bara de jos, cu aceleași servicii și "
				"chei. Merge când traducerea subtitrărilor e pornită și folosește foarte puțin din cotă: fiecare titlu se "
				"cere o singură dată. INFO de pe bară arată textul original. Cu „Tradu EPG” pornită, bara se traduce "
				"oricum.") + ((u" " + lipsa) if lipsa else u"")
		if e is not None and e is _camp(s, "epg_lista"):
			return _("Cu „Tradu EPG” activată, se traduc titlurile emisiunilor în curs de pe canalele vizibile în listă. Traducerile consumă din cota serviciului.")
		if e is not None and e is _camp(s, "epg"):
			return _("Traduce automat titlurile și descrierile emisiunilor care sunt pe ecran (bara de jos, a doua bară, "
				"ghidul, detaliile emisiunii) în limba traducerii, cu aceleași servicii și chei. Consumă din cota "
				"serviciului, de aceea din fabrică e oprită. Textul deja în limba ta nu se trimite, iar o traducere ținută "
				"minte nu se mai cere. În detaliile emisiunii, INFO arată textul original.") + ((u" " + lipsa) if lipsa else u"")
		if e is self.randPlugin:
			return _("Înlocuiește cheia din MyTranslator cu prima cheie Groq salvată pe receptor.")
		if e is self.randAdaugaCheie:
			return _("OK: adaugă încă un rând pentru o cheie API suplimentară (de exemplu de pe alt cont).")
		if e is self.randCheie or e in self.randChei:
			nota = T.notaCheie() if hasattr(T, "notaCheie") and s.serviciu.value not in self._cheiPuse else u""
			din_nou = T.textCheiDinNou() if hasattr(T, "textCheiDinNou") else u""
			if din_nou and "cheie" not in T.CERE.get(s.serviciu.value, ()):
				din_nou = _("Dacă foloseai o cheie pentru acest server, pune-o din nou.")
			return _("OK: scrii o cheie nouă sau o ștergi. Cheia se păstrează pe receptor, criptată, și nu se mai arată "
				"niciodată. Albastru: cum îți faci cheia gratuită.") + ((u" " + din_nou) if din_nou else u"") + (
				(u" " + lipsa) if lipsa else u"") + ((u" " + nota) if nota else u"")
		if e is not None and e is _camp(s, "cont_cloudflare"):
			text = _("OK deschide tastatura. ID-ul contului are 32 de litere și cifre: în panoul Cloudflare, la "
				"„Account ID”.")
			return text + ((u" " + lipsa) if lipsa else u"")
		if e is not None and e in (_camp(s, "model_groq"), _camp(s, "model_nvidia"), _camp(s, "model_cloudflare")):
			implicit = getattr(T, "MODEL_NVIDIA_IMPLICIT" if e is _camp(s, "model_nvidia") else "MODEL_GROQ_IMPLICIT" if e is _camp(s, "model_groq") else "MODEL_CLOUDFLARE_IMPLICIT", u"")
			return _("OK: alegi modelul din listă (sau îl scrii). Cel din fabrică: %s.") % implicit + (
				(u" " + lipsa) if lipsa else u"")
		if e in (s.regiune, s.adresa_libre, s.adresa_openai, s.model_gemini, s.model_openai):
			text = _("OK deschide tastatura.")
			if e is s.adresa_libre:
				text += u" " + _("De exemplu http://192.168.1.50:5000")
			elif e is s.adresa_openai:
				text += u" " + _("De exemplu http://192.168.1.50:11434 (Ollama) sau http://192.168.1.50:1234 (LM Studio).")
			elif e is s.regiune:
				text += u" " + _("De exemplu westeurope. Gol pentru o resursă Global.")
			elif e is s.model_openai:
				text += u" " + _("De exemplu gemma3:4b")
			return text + ((u" " + lipsa) if lipsa else u"")
		if e is s.dvb:
			return _("Subtitrările DVB sunt imagini: textul lor se citește întâi cu recunoașterea textului (OCR), apoi se "
				"traduce.")
		if e is s.tarziu:
			return _("Originalul nu apare înaintea traducerii: până vine ea, ecranul rămâne gol. „Se pune când vine”: "
				"traducerea se așteaptă. „Rămâne originalul”: după 2 secunde apare originalul și rămâne netradus. Un rând "
				"care nu se poate traduce (eroare, prea multe cereri) apare în original, cu %s în față.") % \
				T.textNetradus()
		if e is not None and e is _camp(s, "sincron"):
			from Components import HdsImagineIntarziata as I
			return I.textExplicatie()
		if e is not None and e is _camp(s, "ritm"):
			return _("„Propoziții întregi”: la subtitrările live și la cele din vorbire, textul vine întreg, odată cu vocea dublajului, la 10-15 secunde după vorbire. „Imediat”: bucăți scurte, pe măsură ce vin. Subtitrările obișnuite, de film, vin ca înainte.")
		if e is not None and e is _camp(s, "citire"):
			return _("Cât stă cel puțin pe ecran o subtitrare tradusă, după lungimea ei. Obișnuit: cam 17 semne pe "
				"secundă, între 1,5 și 7 secunde. Mai lung și Cel mai lung: mai mult timp pentru citit. Subtitrarea "
				"tradusă stă oricum cel puțin cât ar fi stat originalul, iar următoarea apare după ea.")
		if e is s.limba:
			return _("Implicit limba meniului. O subtitrare care e deja în limba aleasă nu se trimite.")
		if e is s.afisare:
			return _("Traducerea apare în locul originalului sau sub el, cu aspectul din «Aspectul subtitrărilor».") + \
				u" " + _("Sub original, traducerea se scrie cu galben deschis, ca s-o deosebești de original.")
		text = T.textConfidentialitate()
		if lipsa:
			text = lipsa + u" " + text
		if e is s.pornit:
			text = _("Traducere automată pentru teletext, subtitrările din fișiere și subtitrările DVB.") + u" " + text
		if e is s.serviciu:
			avertisment = T.instructiuni(s.serviciu.value).get("avertisment")
			if avertisment:
				text = avertisment + u" " + text
			eticheta = (getattr(T, "ETICHETE", None) or {}).get(s.serviciu.value)
			if eticheta:
				eticheta = _(eticheta)
				text = eticheta + (u" " if eticheta.endswith((u".", u"!", u"?")) else u". ") + text
		return text

	def _puneValoare(self, element, cheie, text):
		if element.getText() != text:
			element.setChoices([(cheie, text)], default=cheie)
			element.value = cheie
			for rand in self["config"].list:
				if rand[1] is element:
					self["config"].invalidate(rand)

	def _improspateaza(self):
		if self._ecranInchis:
			return
		if self._rezultatSalvarii is not None and self._rezultatSalvarii["gata"].is_set():
			rezultat, self._rezultatSalvarii = self._rezultatSalvarii, None
			self._salvareInLucru = False
			if rezultat["bine"]:
				self._salvareConfirmata()
			else:
				self._mesaj(_("Setările nu s-au putut salva. Încearcă din nou."))
			return
		serv = self.setari.serviciu.value
		semn = (serv, len(self._listaChei(serv)), getattr(T.chei(), "inCurs", lambda: False)())
		if semn != self._semnCheilor:
			# Reading can bring more rows or confirm that there are no keys.
			self._facLista()
		self._puneValoare(self.randContor, "contor", self._textContor())
		self._puneValoare(self.randContorEpg, "contor", self._textContorEpg())
		self._puneValoare(self.randContorTexte, "contor", self._textContorTexte())
		self._puneValoare(self.randCheie, "cheie", self._textCheie())
		for idx, r in enumerate(self.randChei):
			self._puneValoare(r, "cheie", self._textCheieIndice(idx))
		if _camp(self.setari, "rezerve") is not None:
			self._puneValoare(self.randRezerve, "rezerve", self._textRezerve())
		self._improspateazaProxiurile()
		self._urmaresteLucrarile()
		text = self._textAjutor()
		if self["ajutor"].getText() != text:
			self["ajutor"].setText(text)

	# ------------------------------------------------------------------ keys
	def ok(self):
		"""OK on a row. Any error here would have crashed the interface (an exception from a key = bsodFatal), like the API key
		in Turkish (forum 1589): now its stack is written in the log as usual ("Traceback", so that sent logs and support
		can find it), but without the error message, which may contain the key; the screen remains open."""
		try:
			self._ok()
		except Exception as eroare:
			import sys
			import traceback
			print("Traceback (most recent call last):\n%s%s (mesajul nu se scrie: poate avea cheia)\n"
				"[HdsTraducereSubtitrari] OK: eroarea a ramas in ecran, interfata merge" % (
				"".join(traceback.format_list(traceback.extract_tb(sys.exc_info()[2]))), eroare.__class__.__name__))
			try:
				self._mesaj(_("Încearcă din nou."))
			except Exception:
				pass

	def _ok(self):
		e = self._curent()
		s = self.setari
		if e is self.randPistaOcr:
			self.alegePistaOcr()
			return
		if e is self.randToate:
			self._toate = not self._toate
			self._facLista()
			return
		if e is self.randContor:
			T.instanta().puneContorulLaZero()
			self._improspateaza()
			return
		if e is self.randContorEpg:
			E = _E()
			if E is not None:
				E.instanta().puneContorulLaZero()
			self._improspateaza()
			return
		if e is self.randContorTexte:
			X = _X()
			if X is not None:
				for fel in X.FELURI:
					X.instanta(fel).puneContorulLaZero()
			self._improspateaza()
			return
		if e is self.randPlugin:
			if any(c["serviciu"] == "groq" for c in self._cheiNoi):
				self._mesaj(_("Salvează mai întâi cheia Groq cu VERDE."))
			else:
				self._mesaj(T.folosesteGroqMyTranslator()[1])
			return
		if e is self.randAdaugaCheie:
			idx = len(self._listaChei(s.serviciu.value))
			self._alegereCheieIndice(idx, ("scrie", "scrie"))
			return
		if e in self.randChei:
			idx = self.randChei.index(e)
			are_cheie = idx < len(self._listaChei(s.serviciu.value))
			if not are_cheie:
				self._alegereCheieIndice(idx, (u"", "scrie"))
				return
			titlu = _titluCheie(s.serviciu.value, idx)
			optiuni = [(_("Scrie cheia nouă"), "scrie")]
			if are_cheie:
				optiuni.append((_("Șterge cheia"), "sterge"))
			self.session.openWithCallback(lambda alegere, i=idx: self._alegereCheieIndice(i, alegere), ChoiceBox, title=titlu, list=optiuni)
			return
		if e is self.randCheie:
			self.session.openWithCallback(self._alegereCheie, ChoiceBox, title=_("Cheia API pentru %s") %
				T.numeServiciu(s.serviciu.value), list=[(_("Scrie cheia nouă"), "scrie"), (_("Șterge cheia"), "sterge")])
			return
		if e is self.randFaraCheie:
			# one press: everything written here is saved with it
			T.pornesteFaraCheie(s, *self._cheileLocale())
			self.salveaza()
			return
		if e is self.randTelefon:
			self.session.open(HdsTraducereTelefon)
			return
		if e is self.randProba:
			self.probeaza()
			return
		if e is self.randInstructiuni:
			self.instructiuni()
			return
		if e is self.randCauta:
			self._cauta()
			return
		if e is self.randRezerve:
			self._alegeRezerve()
			return
		if e is s.regiune:
			self._alegeRegiunea()
			return
		if e is not None and e in (_camp(s, "model_groq"), _camp(s, "model_nvidia"), _camp(s, "model_cloudflare")):
			self._alegeModelul(e)
			return
		if e in self._texte:
			titlu = self["config"].getCurrent()[0]

			def gata(text, element=e):
				if text is None:
					return
				text = text.strip()
				serv = {id(s.adresa_libre): "libre", id(s.adresa_openai): "openai"}.get(id(element))
				C = _C()
				if serv and text and C is not None:
					text, eroare = C.normalizeazaAdresa(serv, text)
					if eroare:
						self._mesaj(eroare)
						return
				if element is _camp(s, "cont_cloudflare") and text:
					text = text.lower()
					if not T.contCloudflareBun(text):
						self._mesaj(_("Pentru %s lipsește: %s.") % (T.numeServiciu("cloudflare"),
							_("un ID de cont Cloudflare bun (32 de litere și cifre, de la Account ID)")))
						return
				if element is _camp(s, "propriu_adresa") and text and hasattr(T, "clasaAdresa") and (
						T.clasaAdresa(text) == T.RECEPTOR):
					self._mesaj(T.textMotivAdresa("adresa_receptor", text))
					return
				if element is _camp(s, "propriu_corp"):
					text = T.curataCorp(text)[:T.MAX_CORP_PROPRIU]
				elif element is _camp(s, "propriu_antet") and text and not T.numeAntetBun(text):
					self._mesaj(_t_lipsa("un nume de antet bun (litere, cifre și - _ ., de exemplu Authorization)"))
					return
				elif element is _camp(s, "propriu_cale") and text and not T.caleBuna(text):
					self._mesaj(_t_lipsa("calea traducerii în răspunsul JSON (chei și numere despărțite prin punct, de "
						"exemplu translatedText)"))
					return
				element.value = text
				self._facLista()
			self.session.openWithCallback(gata, VirtualKeyBoard, title=titlu, text=e.value)
			return
		# others: list of choices (as in ConfigListScreen)
		try:
			ConfigListScreen.keyOK(self)
		except Exception:
			pass

	def _alegereCheie(self, alegere):
		self._alegereCheieIndice(0, alegere)

	def _alegereCheieIndice(self, idx, alegere):
		if not alegere:
			return
		serv = self.setari.serviciu.value
		if alegere[1] == "sterge":
			self._cheiNoi.append({"serviciu": serv, "valoare": None, "indice": idx})
			self._mesaj(_("Ștergere pregătită. VERDE salvează; EXIT renunță."))
			return

		def gata(text):
			if text is None or not text.strip():
				return
			try:
				valoare = T.curataCheie(text, serv == "propriu")
				if not valoare:
					self._mesaj(_("Cheia are caractere care nu pot fi într-o cheie (sau e prea lungă). Nu s-a schimbat nimic."))
					return
				self._cheiNoi.append({"serviciu": serv, "valoare": valoare, "indice": idx})
				self._mesaj(_("Cheie introdusă local, încă nesalvată. VERDE salvează pe receptor; EXIT renunță."))
			except Exception as eroare:
				print("[HdsTraducereSubtitrari] inchiderea tastaturii: %s" % eroare.__class__.__name__)
				self._textMesaj = _("Cheia nu s-a putut pregăti. Încearcă din nou.")
				self["ajutor"].setText(self._textMesaj)
		try:
			titlu = _titluCheie(serv, idx)
			tastatura = self.session.openWithCallback(gata, VirtualKeyBoard, title=titlu, text=(self._listaChei(serv)[idx] if idx < len(self._listaChei(serv)) else u""), hdsSecret=True)
			# The constructor does not use locale=. The dialog API only changes its layout.
			tastatura.lang = "en_EN"
			tastatura.setLang()
			tastatura.buildVirtualKeyBoard()
		except Exception as eroare:
			print("[HdsTraducereSubtitrari] deschiderea tastaturii: %s" % eroare.__class__.__name__)
			self._mesaj(_("Tastatura nu s-a putut deschide. Încearcă din nou."))

	def _mesaj(self, text):
		try:
			self._facLista()
		except Exception as eroare:
			print("[HdsTraducereSubtitrari] refacerea listei: %s" % eroare.__class__.__name__)
		text = T.faraSecrete(text, [c["valoare"] for c in self._cheiNoi])
		self._textMesaj = text		# remains under the list until another row (the 2 s clock does not erase it)
		self["ajutor"].setText(text)

	def probeaza(self):
		cfg = self._configuratiaLocala()
		if self._eroareEditarii:
			self._mesaj(self._eroareEditarii)
			return
		self._regiuneProbei = (cfg["serviciu"], cfg.get("regiune"))
		self._textProba = _("Se probează traducerea cu %s...") % T.numeServiciu(cfg["serviciu"])
		self._textMesaj = None
		if self._curent() is not self.randProba:
			self._laServiciu()
		self["ajutor"].setText(self._textProba)
		self["proba"].ascunde()
		T.instanta().proba(self._gataProba, cfg)

	def _laServiciu(self):
		for i, rand in enumerate(self["config"].list):
			if rand[1] is self.setari.serviciu:
				self["config"].setCurrentIndex(i)
				break

	def _gataProba(self, rez):
		if self._ecranInchis:
			return
		s = self.setari
		if ("regiune_gasita" in rez and self._regiuneProbei == (s.serviciu.value, s.regiune.value)
				and s.serviciu.value == "azure"):
			s.regiune.value = rez["regiune_gasita"]
			self._improspateazaProxiurile()
		if rez.get("stare") == "ok":
			timp = _secunde(rez["ms"]) if rez.get("ms") is not None else u"?"
			self._textProba = _("Proba a mers (%s, %s): %s") % (rez.get("serviciu", u""), timp, rez["traducere"])
			if rez.get("ms") is not None and rez["ms"] > LENT_MS:
				self._textProba += u" " + _("Serverul e prea lent pentru subtitrări la timp. Alege un serviciu din "
					"internet (Gemini, gratuit, fără card) sau un model mai mic.")
			self["proba"].arataTraducerea(rez["original"], rez["traducere"])
		else:
			self._textProba = _("Proba nu a mers: %s") % rez.get("traducere", u"")
		if self._curent() in (self.setari.serviciu, self.randProba):
			self["ajutor"].setText(self._textProba)

	def instructiuni(self):
		self.session.open(HdsTraducereInstructiuni, self.setari.serviciu.value)

	def _diagnosticPista(self):
		d = dict(T.diagnosticPornire(s=self.setari))
		h = T.diagnosticServiciuHds(s=self.setari)
		if h.get("mesaj"):
			d["mesaj"] += " " + h["mesaj"]
		return d

	def alegePistaOcr(self):
		from Screens.MessageBox import MessageBox
		d = self._diagnosticPista()
		generatie = d.get("generatie")
		def ales(raspuns):
			# EXIT, timeout and a track change invalidate this request.
			if raspuns is not True or self._ecranInchis:
				return
			if T.diagnosticPornire(s=self.setari).get("generatie") != generatie:
				return
			from Screens.AudioSelection import SubtitleSelection
			self.session.open(SubtitleSelection)
		intrebare = _("Deschizi lista pentru a alege tu altă pistă? OCR citește imaginile doar dacă traducerea DVB este pornită. Alegerea actuală rămâne până alegi alta.")
		if d.get("cod") == "ocr_model":
			intrebare = _("Deschizi lista de subtitrări? Pista actuală rămâne până alegi alta.")
		self.session.openWithCallback(ales, MessageBox, d["mesaj"] + " " + intrebare,
			type=MessageBox.TYPE_YESNO, default=False, timeout=20, timeout_default=False)

	# ------------------------------------------------------------------ Azure region (from list, not by hand)
	def _alegeRegiunea(self):
		regiuni = getattr(T, "REGIUNI_AZURE", None) or REGIUNI_AZURE_REZERVA
		alegeri = []
		for r in regiuni:
			cod, nume = (r[0], r[1]) if isinstance(r, (list, tuple)) else (r, r)
			alegeri.append(((u"%s (%s)" % (nume, cod)) if cod else (nume or _("Global")), cod))
		actuala = self.setari.regiune.value or u""
		if actuala and actuala not in [a[1] for a in alegeri]:
			alegeri.append((actuala, actuala))		# an old value, written by hand, remains chosen

		def gata(alegere):
			if alegere is not None:
				self.setari.regiune.value = alegere[1]
				self._facLista()
		self.session.openWithCallback(gata, ChoiceBox, title=_("Regiunea resursei Azure: o găsești în portal, la "
			"resursa Translator, Overview › Location."), list=alegeri)

	# ------------------------------------------------------------------ Groq / Cloudflare Workers model (from list)
	def _alegeModelul(self, element):
		"""proposed models (T.MODELE_GROQ / T.MODELE_CLOUDFLARE, the first is the factory one), current value if
		different, and Write other model row (keyboard)"""
		s = self.setari
		groq = element is _camp(s, "model_groq")
		propuse = list(getattr(T, "MODELE_NVIDIA" if element is _camp(s, "model_nvidia") else "MODELE_GROQ" if groq else "MODELE_CLOUDFLARE", ()) or ())
		actual = (element.value or u"").strip()
		alegeri = [(m, m) for m in propuse]
		if actual and actual not in propuse:
			alegeri.append((actual, actual))
		alegeri.append((_("Scrie alt model"), None))

		def scris(text):
			if text is not None and text.strip():
				element.value = text.strip()
				self._facLista()

		def gata(alegere):
			if alegere is None:
				return
			if alegere[1] is None:
				self.session.openWithCallback(scris, VirtualKeyBoard, title=_("Modelul"), text=actual)
				return
			element.value = alegere[1]
			self._facLista()
		self.session.openWithCallback(gata, ChoiceBox, title=_("Modelul"), list=alegeri)

	# ------------------------------------------------------------------ reserve services (list in order)
	def _rezerve(self):
		"""codes from config.hds_traducere.reserves, in order, without main and without duplicates"""
		s = self.setari
		citeste = getattr(T, "rezerve", None)
		if citeste is not None:
			try:
				return [c for c in citeste(s) if c != s.serviciu.value]
			except Exception as e:
				print("[HdsTraducereSubtitrari] rezervele: %s" % e)
		e = _camp(s, "rezerve")
		lista = []
		for c in (e.value if e is not None else u"").split(","):
			c = c.strip()
			if c in T.SERVICII and c != s.serviciu.value and c not in lista:
				lista.append(c)
		return lista

	def _scrieRezerve(self, lista):
		pune = getattr(T, "puneRezerve", None)
		if pune is not None:
			ok, mesaj = pune(",".join(lista), self.setari)		# verified in mode; saved with Green
			if not ok:
				self._mesaj(mesaj)
				return
		else:
			e = _camp(self.setari, "rezerve")
			if e is not None:
				e.value = ",".join(lista)
		self._facLista()

	def _partiRezerve(self):
		"""[(short name, where it works, what is missing or "")] for each reserve, in order"""
		scurt = {"cheie": _("fără cheie"), "adresa": _("fără adresă"), "model": _("fără model")}
		parti = []
		for c in self._rezerve():
			nume = T.numeServiciu(c).split(u" (")[0]		# without (e.g. Ollama): value fits on the row
			loc = T.etichetaLoc(c, self.setari) if hasattr(T, "etichetaLoc") else u""
			try:
				lipsa = T.ceLipseste(T.configuratia(self.setari, serviciu=c))
			except Exception as e:
				print("[HdsTraducereSubtitrari] rezerva %s: %s" % (c, e))
				lipsa = []
			parti.append((nume, loc, scurt.get(lipsa[0], _("de completat")) if lipsa else u""))
		return parti

	@staticmethod
	def _cuParanteza(nume, *note):
		note = [x for x in note if x]
		return (u"%s (%s)" % (nume, u", ".join(note))) if note else nume

	def _textRezerveIntreg(self):
		"""entire list of reserves: name, where it works and what is missing (row help)"""
		return u" › ".join(self._cuParanteza(n, loc, lipsa) for n, loc, lipsa in self._partiRezerve())

	def _textRezerve(self):
		"""value of the Reserve services row: entire (name, where it works, what is missing) when it fits on the row,
		otherwise shorter (without where it works, then only the name, then first name and ...), so an unchosen row
		is not seen cut; entire list stays in row help"""
		parti = self._partiRezerve()
		if not parti:
			return _("niciunul (OK adaugă)")
		variante = [
			u" › ".join(self._cuParanteza(n, loc, lipsa) for n, loc, lipsa in parti),
			u" › ".join(self._cuParanteza(n, lipsa) for n, loc, lipsa in parti),
			u" › ".join(n for n, loc, lipsa in parti),
		]
		if len(parti) > 1:
			variante.append(parti[0][0] + u" › …")
		return self._valoareCareIncape(_("Serviciile de rezervă"), *variante)

	def _valoareCareIncape(self, eticheta, *variante):
		"""Value of a list row: the first of the variants (from the richest to the shortest) that fits entirely
		after the label, with the skin's list fonts and current text size, measured with
		Components/HdsLatimeText as lib/gui/elistboxcontent.cpp places it (valueStart: value location starts at 200
		px or at 20 px after the label, at most two-thirds of the row; scrollbar takes at most 27 px), so an
		unchosen row is not seen cut. When even the shortest does not fit, or the list cannot be measured yet, the
		shortest remains: the chosen row scrolls (lib/gui/elabel.h). A single variant returns as is."""
		if not variante:
			return u""
		if len(variante) == 1:
			return variante[0]
		try:
			from Components import HdsLatimeText as LT
			from Components import HdsMarireText as MT
			lista = self["config"]
			latime = lista.instance.size().width() if lista.instance is not None else 0
			atribute = dict(lista.skinAttributes or ())
			procent = MT.procent()

			def marime(nume, implicit):
				try:
					m = int(str(atribute.get(nume, "")).split(";")[1])
				except (IndexError, ValueError):
					m = implicit
				return m if procent == 100 else max(1, m * procent // 100)
			f_eticheta, f_valoare = marime("font", 26), marime("secondfont", 24)
			rand = latime - 27
			if rand <= 0:
				return variante[-1]
			inceput = max(200, min(LT.latime(eticheta, "HdsRegular", f_eticheta) + 20, rand * 2 // 3))
			loc = rand - inceput - 4
			for v in variante:
				if LT.latime(v, "HdsRegular", f_valoare) <= loc:
					return v
		except Exception as e:
			print("[HdsTraducereSubtitrari] latimea valorii: %s" % e)
		return variante[-1]

	def _alegeRezerve(self):
		"""list in order: add a service at the end, move one higher, remove one; "Make it main" for a ready
		service (T.punePrincipal); Green saves as usual. Name with where it works (T.numeCuLoc)."""
		lista = self._rezerve()
		alegeri = []
		nume = (lambda c: T.numeCuLoc(c, self.setari)) if hasattr(T, "numeCuLoc") else T.numeServiciu
		pregatite = getattr(T, "serviciiGata", None)
		if pregatite is not None and getattr(T, "punePrincipal", None) is not None:
			try:
				for c in pregatite(self.setari):
					alegeri.append((_("Fă-l principal: %s") % nume(c), ("principal", c)))
			except Exception as e:
				print("[HdsTraducereSubtitrari] serviciile gata: %s" % e)
		for c in T.SERVICII:
			if c != self.setari.serviciu.value and c not in lista:
				alegeri.append((_("Adaugă: %s") % nume(c), ("adauga", c)))
		for i, c in enumerate(lista):
			if i:
				alegeri.append((_("Mută mai sus: %s") % nume(c), ("sus", c)))
			alegeri.append((_("Scoate: %s") % nume(c), ("scoate", c)))

		def gata(alegere):
			if not alegere:
				return
			fel, c = alegere[1]
			if fel == "principal":
				ok, mesaj = T.punePrincipal(c, self.setari)		# saved with Green; Red returns it
				self._mesaj(mesaj)
				return
			noua = list(lista)
			if fel == "adauga":
				noua.append(c)
			elif fel == "scoate" and c in noua:
				noua.remove(c)
			elif fel == "sus" and c in noua:
				i = noua.index(c)
				if i:
					noua[i - 1], noua[i] = noua[i], noua[i - 1]
			self._scrieRezerve(noua)
		self.session.openWithCallback(gata, ChoiceBox, title=_("Serviciile de rezervă: când serviciul principal nu "
			"răspunde, receptorul trece singur la următorul din listă."), list=alegeri)

	# ------------------------------------------------------------------ search and configuration (HdsConfigurareTraducere)
	def _cauta(self):
		C = _C()
		if C is None:
			self._mesaj(_("Căutarea nu e în această imagine."))
			return
		ok, mesaj = C.cautare().porneste()
		self._cautareMea = bool(ok)
		# module messages come translated (HdsConfigurareTraducere, _t); search start has its text here
		self._textLucrare = _("Se caută în rețeaua de acasă...") if ok else (mesaj or u"")
		self["ajutor"].setText(self._textLucrare)

	def _gataCautarea(self, st):
		"""search started from here finished: list of found items, or why nothing was found"""
		self._cautareMea = False
		gasite = st.get("gasite") or []
		if not gasite:
			ajutor = st.get("ajutor") or []
			if not isinstance(ajutor, (list, tuple)):
				ajutor = [ajutor]
			self._textLucrare = u" ".join([_("Nu am găsit niciun server în rețeaua de acasă.")] + [_(a) for a in ajutor if a])
			self["ajutor"].setText(self._textLucrare)
			return
		lista = []
		for g in gasite:
			if g.get("fel") == "ollama":
				text = _("Ollama la %s, modelul %s") % (g.get("adresa", u""), g.get("model_ales") or u"?")
			else:
				text = _("LibreTranslate la %s") % g.get("adresa", u"")
			lista.append((text, g))
		self._textLucrare = _("Am găsit %d. Alege serverul.") % len(gasite)
		self["ajutor"].setText(self._textLucrare)
		self.session.openWithCallback(self._alegereServer, ChoiceBox, title=_("Caută în rețeaua de acasă"), list=lista)

	def _alegereServer(self, alegere):
		if not alegere:
			return
		g = alegere[1]
		C = _C()
		serv = "openai" if g.get("fel") == "ollama" else "libre"
		ok, mesaj = C.configurator().porneste_server(serv, g.get("adresa", u""), g.get("model_ales") or u"")
		self._textLucrare = _("Se probează serverul...") if ok else (mesaj or u"")
		self["ajutor"].setText(self._textLucrare)

	def _semnProba(self):
		p = T.instanta().ultima_proba or {}
		return (p.get("ora"), p.get("stare"), p.get("traducere"))

	def _urmaresteLucrarile(self):
		"""search started from here, configurator task (from here or from phone) and test done from web: the
		screen shows them alone, at the 2 s clock"""
		C = _C()
		if C is not None:
			try:
				if self._cautareMea:
					st = C.cautare().stare()
					if st.get("stare") == "gata":
						self._gataCautarea(st)
					elif st.get("stare") == "lucru":
						self._textLucrare = _("Se caută în rețeaua de acasă... %d din %d") % (st.get("progres") or 0,
							st.get("total") or 0)
				st = C.configurator().stare()
				if st.get("id") != self._lucrareVazuta and st.get("stare") in ("lucru", "ok", "eroare", "regiune"):
					self._textLucrare = textRezultat(st)
					if st.get("stare") != "lucru":
						self._lucrareVazuta = st.get("id")
						self._facLista()		# service, address, model and key can be different now
			except Exception as e:
				print("[HdsTraducereSubtitrari] cautarea / configurarea: %s" % e)
		semn = self._semnProba()
		if semn != self._probaVazuta:
			self._probaVazuta = semn
			p = T.instanta().ultima_proba or {}
			if p.get("stare") == "ok" and p.get("original") and p.get("traducere"):
				self["proba"].arataTraducerea(p["original"], p["traducere"])

	def salveaza(self):
		if getattr(self, "_salvareInLucru", False):
			return
		cfg = self._configuratiaLocala()
		if self._eroareEditarii:
			self._mesaj(self._eroareEditarii)
			return
		initiale = _copieSetari(self.setari)
		for n, v in self._initiale.items():
			getattr(initiale, n).value = v
		if T.cereProbaSalvare(T.configuratia(initiale, serviciu=cfg["serviciu"]), cfg):
			self._salvareInLucru = True
			self._mesaj(_("Checking the model and server before saving... EXIT cancels."))
			def gata(rez):
				self._salvareInLucru = False
				if self._ecranInchis:
					return
				if cfg != self._configuratiaLocala():
					self._mesaj(_("Translation settings changed during the test. Save again to check the new values."))
				elif rez.get("stare") != "ok":
					self._mesaj(_("Settings were not saved: %s") % rez.get("traducere", ""))
				else:
					self._salveazaVerificat()
			T.instanta().proba(gata, cfg)
			return
		self._salveazaVerificat()

	def _salveazaVerificat(self):
		try:
			finale = _copieSetari(self._globale)
			schimbate = {n: e.value for n, e in self.setari.dict().items() if e.value != self._initiale[n]}
			for n, valoare in schimbate.items():
				getattr(finale, n).value = valoare
			# Use the merged draft so a concurrent change to the fallback order survives.
			lista = T.faraPrincipal(finale.rezerve.value, finale.serviciu.value)
			if lista != finale.rezerve.value:
				finale.rezerve.value = schimbate["rezerve"] = lista
			if self._cheiNoi:
				servicii = {c["serviciu"] for c in self._cheiNoi}
				ok, mesaj, asteptate_chei, legaturi = T.chei().pregatesteMaiMulte(self._cheiNoi, s=finale)
				if not ok:
					self._mesaj(mesaj)
					return
				ok, mesaj = T.chei().schimbaMaiMulte(self._cheiNoi, s=finale)
				if not ok:
					self._mesaj(mesaj)
					return
				magazin = T.chei()
				citite = T.Chei(magazin.cale, identitate=magazin.identitate()).citeste_toate()
				if any(citite.get(s, []) != asteptate_chei.get(s, []) for s in servicii):
					self._mesaj(_("Cheia nu s-a putut salva pe receptor."))
					return
				# The batch was written. A subsequent error at settings must not repeat the deletions.
				self._cheiNoi[:] = []
				self._aSalvatChei = True
			for n, valoare in schimbate.items():
				e = getattr(self._globale, n)
				e.value = valoare
				e.save()
			self._salveazaCanalul()
			self._fotografieSalvata = {n: e.value for n, e in self.setari.dict().items()}
			campuri = ["config.hds_traducere." + n for n in schimbate]
			text = dict(rand.split("=", 1) for rand in config.pickle().splitlines() if "=" in rand)
			asteptate = {n: text.get(n) for n in campuri}
			if not configfile.saveInBackground():
				raise OSError("Scriere neacceptata")
			rezultat = {"gata": Event(), "bine": False}
			cale = configfile.CONFIG_FILE
			def verifica():
				try:
					# saveInBackground prepares the photo in slices on GUI
					# first. The writer might not exist yet upon call return.
					while True:
						if self._ecranInchis:
							return
						fundal = getattr(configfile, "_salvareFundal", None)
						if getattr(configfile, "_fotografie", None) is None and (fundal is None or fundal["terminat"].is_set()):
							break
						rezultat["gata"].wait(0.01)
					with open(cale, encoding="utf-8", errors="surrogateescape") as f:
						citite = dict(rand.rstrip("\n").split("=", 1) for rand in f if "=" in rand)
					rezultat["bine"] = not configfile._eroareScriere and all(citite.get(n) == v for n, v in asteptate.items())
				except Exception:
					pass
				finally:
					rezultat["gata"].set()
			from Tools.HdsFirFundal import FirFundal
			FirFundal(target=verifica, name="hds-traducere-confirmare").start()
			self._rezultatSalvarii = rezultat
			self._salvareInLucru = True
			self._mesaj(_("Se verifică salvarea pe receptor..."))
		except Exception as eroare:
			print("[HdsTraducereSubtitrari] salvarea: %s" % eroare.__class__.__name__)
			self._mesaj(_("Setările nu s-au putut salva. Încearcă din nou."))
			return

	def _salvareConfirmata(self):
		try:
			T.instanta().setariSchimbate()
			diagnostic = T.diagnosticPornire(s=self._globale) if self._globale.pornit.value and hasattr(T, "diagnosticPornire") else None
		except Exception as eroare:
			print("[HdsTraducereSubtitrari] salvarea: %s" % eroare.__class__.__name__)
			self._mesaj(_("Setările nu s-au putut salva. Încearcă din nou."))
			return
		from Screens.MessageBox import MessageBox
		mesaj = _("Cheia și setările sunt salvate pe receptor.") if getattr(self, "_aSalvatChei", False) else _("Setările sunt salvate pe receptor.")
		self._initiale.update(self._fotografieSalvata)
		if self._schimbat():
			self._mesaj(mesaj + " " + _("Ai schimbări noi nesalvate. VERDE le salvează; EXIT renunță la ele."))
			return
		if diagnostic and not diagnostic["poate_traduce"]:
			mesaj += "\n" + diagnostic["mesaj"]
		self.session.openWithCallback(lambda *raspuns: self.close(), MessageBox,
			mesaj, type=MessageBox.TYPE_INFO, timeout=8)

	def _canalSchimbat(self):
		"""current channel row says something else than the stopped channels list"""
		return self.randCanal is not None and self._canal is not None and \
			(not self.randCanal.value) != bool(self._canal.get("oprit"))

	def _salveazaCanalul(self):
		"""at GREEN: translation stopped or started again on the current channel (T.puneOpritPeCanal, saved on the spot)"""
		if not self._canalSchimbat():
			return
		oprit = not self.randCanal.value
		if T.puneOpritPeCanal(self._canal["cheie"], oprit, self._canal.get("nume") or u""):
			self._canal["oprit"] = oprit
		else:
			raise OSError("Canalul nu s-a putut salva")

	def _schimbat(self):
		"""a setting changed and unsaved, or a key written here for a server with address (links to Green)"""
		return bool(self._cheiNoi) or self._canalSchimbat() or \
			any(e.value != self._initiale[n] for n, e in self.setari.dict().items())

	def iesire(self):
		"""EXIT discards all local changes."""
		self.anuleaza()

	def anuleaza(self):
		self._cheiNoi[:] = []
		self._cheiPuse.clear()
		self.close()

	# ------------------------------------------------------------------ deschis, inchis
	def _pornit(self):
		self._ceas.start(CONTOR_MS, False)
		if _camp(self.setari, "rezerve") is not None:
			# reserve row value fits according to list width, which is known only now
			self._puneValoare(self.randRezerve, "rezerve", self._textRezerve())
		self._facLista()		# the same for the row of Google without a key
		lista = self["config"].instance
		if lista is not None:
			try:
				lista.moveSelectionTo(self["config"].getCurrentIndex())		# bar and current row width
				lista.invalidate()
			except Exception as e:
				print("[HdsTraducereSubtitrari] lista: %s" % e)

	def _inchis(self):
		self._ecranInchis = True
		self._ceas.stop()
		if self._improspateaza in self._ceas.callback:
			self._ceas.callback.remove(self._improspateaza)
		if self._improspateaza in self.onExecBegin:
			self.onExecBegin.remove(self._improspateaza)
		try:
			self["proba"].ascunde()
		except Exception:
			pass
		for e in self._urmarite:
			if self._randuriSchimbate in e.notifiers:
				e.notifiers.remove(self._randuriSchimbate)


def _secunde(ms):
	return (u"%.2f s" % (ms / 1000.0)).replace(".", ",")
