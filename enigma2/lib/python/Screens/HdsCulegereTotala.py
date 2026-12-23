# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsCulegereTotala.py: "Detailed Scan" screens (in code: channel-by-channel collection). Menu > Scan.
#
# HdsCulegereTotala choices (satellites, all channels or only free ones, only uncollected ones or all again), what
#                        it does and how long it takes (plan and estimate, recalculated at 300 ms after the last
#                        change), resuming a stopped pass; Green starts (or continues), Yellow restarts it.
# HdsCulegereTotalaMers progress, low on screen, over the image: channel, position, antenna rotation, time
#                        remaining, and counters; any key stops it (pass key listener), at the end the result. All
# logic (plan, judgment, stop, texts, state) is in Components/HdsCulegereTotala.py; same pair in the web interface:
# /detailed-scan and the old address /collection-channels (HdsWebControl/culegere_canale_web.py), which
# starts the pass on the TV as well, via porneste_pe_televizor below.

import time

from enigma import eTimer, getDesktop

from Screens.Screen import Screen
from Screens.MessageBox import MessageBox
from Components.ActionMap import ActionMap
from Components.ConfigList import ConfigListScreen
from Components.Label import Label
from Components.Sources.StaticText import StaticText
from Components.config import ConfigSelection, getConfigListEntry
from Components import HdsCulegereTotala as C
from Components.HdsPazaModel import LucrareFundal

TOTI = "toti"
TOATE = "toate"
FTA = "fta"
NECUNOSCUTE = "necunoscute"
DIN_NOU = "din_nou"
# The key that closes the message at the end of the pass (OK or EXIT) reaches, in the same press, the choice screen that
# just returned: OK would start the scan again, EXIT would close the screen. As long as it's after returning, OK, Green,
# Yellow, EXIT and Red do nothing.
PAUZA_INTOARCERE_S = 0.8

_ecran = {"mers": None}


def _factor():
	try:
		return getDesktop(0).size().width() / 1920.0
	except Exception:
		return 1.0


def porneste_pe_televizor(session, optiuni, de_la_capat=False):
	"""From web: progress screen on TV, with the same choices. -> None or text for the human (translated)."""
	if session is None:
		return _("Receptorul nu e gata.")
	receptor = C.Receptor(session.nav)
	motiv = C.motiv_refuz(receptor)
	if motiv:
		return _(motiv)
	refuz = refuz_motor(receptor, optiuni, de_la_capat)[1]
	if refuz:
		return refuz
	session.open(HdsCulegereTotalaMers, optiuni, de_la_capat)
	return None


def refuz_motor(receptor, optiuni, de_la_capat=False, rest=None):
	"""(type, text) when the plan has satellites towards which the antenna does not rotate (Components/HdsCulegereTotala.poarta_motor):
	"location" = USALS motor with antenna location not set, does not start; "horizon" = all plan satellites below the horizon.
	Otherwise (None, None)."""
	try:
		if rest is None:
			rest = C.plan_receptor(optiuni, de_la_capat, receptor)["rest"]
		_rest, text = C.poarta_motor(rest, receptor.refuz_pozitie)
	except Exception as e:
		print("[HdsCulegereTotala] locul antenei: %r" % (e,))
		return None, None
	if not text:
		return None, None
	try:
		from Components import HdsLocul
		return ("orizont" if HdsLocul.stabilit() else "loc"), text
	except Exception:
		return "orizont", text


def opreste_de_oriunde():
	"""From web: stopping the current pass (previous channel restored)."""
	return C.opreste(C.OPRIT_CERUT)


class HdsCulegereTotala(Screen, ConfigListScreen):
	skin = """
	<screen name="HdsCulegereTotala" resolution="1920,1080" position="72,40" size="1240,1000" title="Scanare detaliată" backgroundColor="#0D10162A" flags="wfNoBorder">
		<panel name="HdsCadru1240" />
		<widget name="config" position="32,104" size="1176,180" itemHeight="60" font="HdsRegular;32" secondfont="HdsBold;30" foregroundColor="#00F2F4F8" backgroundColor="#0D10162A" backgroundColorSelected="#00374EA1" foregroundColorSelected="#00FFFFFF" transparent="1" scrollbarMode="showOnDemand" enableWrapAround="1" zPosition="2" />
		<eLabel position="32,300" size="1176,1" backgroundColor="#D9FFFFFF" zPosition="1" />
		<widget source="plan" render="Label" position="32,316" size="1176,44" font="HdsBold;30" foregroundColor="#00F5B83D" backgroundColor="#0D10162A" transparent="1" valign="top" noWrap="1" zPosition="2" />
		<widget source="descriere" render="Label" position="32,368" size="1176,300" font="HdsRegular;28" foregroundColor="#00C9D2E3" backgroundColor="#0D10162A" transparent="1" valign="top" zPosition="2" />
		<widget source="reluare" render="Label" position="32,684" size="1176,80" font="HdsRegular;28" foregroundColor="#00F2F4F8" backgroundColor="#0D10162A" transparent="1" valign="top" zPosition="2" />
	</screen>"""

	def __init__(self, session):
		Screen.__init__(self, session)
		self.setTitle(_(C.TITLU))
		self.receptor = C.Receptor(session.nav)
		self.info = None
		self["key_red"] = StaticText(_("Închide"))
		self["key_green"] = StaticText(_(C.T_PORNESTE))
		self["key_yellow"] = StaticText("")
		# HdsCadru1240 panel shows a StaticText key (with its colored bar) only on screens with ScreenPath, and only when its
		# text is not empty (Yellow appears only on resume).
		self["ScreenPath"] = StaticText("")
		self["plan"] = StaticText(_("Se citește lista de canale…"))
		self["reluare"] = StaticText("")
		self.descriere = _(C.DESCRIERE)
		self["descriere"] = StaticText(self.descriere)
		self._citireAlegeri = None
		self._inchis = False
		self._pregatit = False
		self.onClose.append(self._inchideAlegeri)
		servicii = []
		vechi = {}
		opt = vechi.get("optiuni") if isinstance(vechi.get("optiuni"), dict) else C.optiuni_implicite()
		alegeri = [(TOTI if p is None else str(p), t) for p, t in C.alegeri_pozitii(servicii)]
		poz = str(opt.get("pozitie")) if opt.get("pozitie") is not None else TOTI
		if poz not in [a[0] for a in alegeri]:
			poz = TOTI
		self.sateliti = ConfigSelection(choices=alegeri, default=poz)
		self.canale = ConfigSelection(choices=[(TOATE, _(C.T_TOATE)), (FTA, _(C.T_NUMAI_FTA))],
			default=FTA if opt.get("fta") else TOATE)
		self.care = ConfigSelection(choices=[(NECUNOSCUTE, _(C.T_NECUNOSCUTE)), (DIN_NOU, _(C.T_DIN_NOU))],
			default=NECUNOSCUTE if opt.get("necunoscute", True) else DIN_NOU)
		self.list = [getConfigListEntry(_(C.T_SATELITI), self.sateliti), getConfigListEntry(_(C.T_CANALE), self.canale),
			getConfigListEntry(_(C.T_CARE), self.care)]
		ConfigListScreen.__init__(self, self.list, session=session)
		# OK opens row choices (like in satellite, cable, and terrestrial scanners); start only on Green, as in the bar.
		self["actions"] = ActionMap(["SetupActions", "ColorActions"], {
			"ok": self.keyAlege,
			"green": self.keyPorneste,
			"yellow": self.keyDeLaCapat,
			"cancel": self.keyInchide,
			"red": self.keyInchide,
		}, -2)
		self.intors = 0.0
		self.ceasPlan = eTimer()
		self.ceasPlan.callback.append(self.refaPlanul)
		self.onClose.append(self.ceasPlan.stop)
		self.onLayoutFinish.append(self._laLayout)

	def _laLayout(self):
		if self._inchis or self._pregatit or self._citireAlegeri is not None:
			return
		try:
			self._citireAlegeri = LucrareFundal(self._dateAlegeri, self._preiaAlegeri)
		except Exception as e:
			self._preiaAlegeri(None, type(e).__name__)

	@staticmethod
	def _dateAlegeri():
		servicii, _semn = C.servicii_curente()
		return C.alegeri_pozitii(servicii), C.citeste_stare() or {}

	def _inchideAlegeri(self):
		self._inchis = True
		self.ceasPlan.stop()
		if self._citireAlegeri is not None:
			self._citireAlegeri.opreste()
		self._citireAlegeri = None

	def _preiaAlegeri(self, rezultat, eroare):
		if self._inchis:
			return
		self._citireAlegeri = None
		if eroare:
			self["plan"].setText(_(C.T_FARA_LAMEDB))
			return
		alegeri, vechi = rezultat
		opt = vechi.get("optiuni") if isinstance(vechi.get("optiuni"), dict) else C.optiuni_implicite()
		poz = str(opt.get("pozitie")) if opt.get("pozitie") is not None else TOTI
		alegeri = [(TOTI if p is None else str(p), t) for p, t in alegeri]
		self.sateliti.setChoices(alegeri, default=poz if poz in [a[0] for a in alegeri] else TOTI)
		self.sateliti.value = poz if poz in [a[0] for a in alegeri] else TOTI
		self.canale.value = FTA if opt.get("fta") else TOATE
		self.care.value = NECUNOSCUTE if opt.get("necunoscute", True) else DIN_NOU
		for entry in self.list:
			self["config"].invalidate(entry)
		self._pregatit = True
		self.ceasPlan.start(50, True)

	def optiuni(self):
		v = self.sateliti.value
		return C.optiuni_din(None if v == TOTI else v, self.canale.value == FTA, self.care.value == NECUNOSCUTE)

	def keyLeft(self):
		if not self._pregatit:
			return
		ConfigListScreen.keyLeft(self)
		self.ceasPlan.start(300, True)

	def keyRight(self):
		if not self._pregatit:
			return
		ConfigListScreen.keyRight(self)
		self.ceasPlan.start(300, True)

	def refaPlanul(self):
		try:
			if self._inchis or not self._pregatit:
				return
			self.info = C.plan_receptor(self.optiuni(), receptor=self.receptor)
		except Exception as e:
			print("[HdsCulegereTotala] planul: %r" % (e,))
			self.info = None
			self["plan"].setText(_(C.T_FARA_LAMEDB))
			return
		self["plan"].setText(self.info["text"])
		self["reluare"].setText(self.info["text_reluare"])
		self["key_green"].setText(_(C.T_CONTINUA) if self.info["relua"] else _(C.T_PORNESTE))
		self["key_yellow"].setText(_(C.T_DE_LA_CAPAT) if self.info["relua"] else "")
		self._textMarit()

	def _eticheta(self, nume):
		sursa = self.get(nume)
		for r in getattr(self, "renderer", ()):
			if getattr(r, "source", None) is sursa and getattr(r, "instance", None) is not None:
				return r.instance
		return None

	def _textMarit(self):
		"""Enlarged text (Text size over 100 %, Components/HdsMarireText): the plan (one row), description, and resume row are
		placed one below the other, each as much as the text requires, up to above the keys (from 120 % the last row of the
		description was lost, even though there is free space below, and the plan's letter tails were cut). At 100 % nothing
		changes."""
		try:
			from Components import HdsMarireText as MT
			if not MT.marit():
				return
			if getattr(self, "_asezare", None) is None:
				self._asezare = MT.Asezare(self)
			plan, desc, rel = self._eticheta("plan"), self._eticheta("descriere"), self._eticheta("reluare")
			if None in (plan, desc, rel):
				return
			MT.potrivesteStiva(self._asezare, [(plan, lambda: MT.marimeFont(plan) * 140 // 100),
				(desc, lambda: MT.inaltimeText(desc)), (rel, lambda: MT.inaltimeText(rel))], 920, (desc, rel))
		except Exception as e:
			print("[HdsCulegereTotala] textul marit: %s" % e)

	def abiaIntors(self):
		"""True in PAUZA_INTOARCERE_S after returning from the pass (key that closed the end message)."""
		return time.time() - self.intors < PAUZA_INTOARCERE_S

	def keyAlege(self):
		"""OK: values of the highlighted row in the scanner choice window (Screens/ScanerCablu.AlegereDinLista)."""
		if self.abiaIntors() or not self._pregatit:
			return
		cur = self["config"].getCurrent()
		if not cur or len(cur) < 2 or not isinstance(cur[1], ConfigSelection):
			return
		cfg = cur[1]
		randuri = []
		for x in cfg.choices.choices:
			valoare, text = x if isinstance(x, tuple) else (x, x)
			randuri.append((text or valoare, valoare))
		if not randuri:
			return
		poz = [i for i, r in enumerate(randuri) if r[1] == cfg.value]
		from Screens.ScanerCablu import AlegereDinLista
		self._inAlegere = cfg
		self.session.openWithCallback(self._dupaAlegere, AlegereDinLista, title=cur[0], list=randuri,
			selection=poz[0] if poz else 0)

	def _dupaAlegere(self, rand=None):
		cfg, self._inAlegere = getattr(self, "_inAlegere", None), None
		if cfg is None or not rand or rand[1] is None:
			return
		cfg.value = rand[1]
		self["config"].invalidateCurrent()
		self.ceasPlan.start(300, True)

	def keyPorneste(self):
		if self.abiaIntors():
			return
		self._porneste(False)

	def keyDeLaCapat(self):
		if self.abiaIntors():
			return
		if self.info is not None and self.info["relua"]:
			self._porneste(True)

	def keyInchide(self):
		if self.abiaIntors():
			return
		self.close()

	def _porneste(self, de_la_capat):
		if self.info is None or not self.info["rest"]:
			return
		motiv = C.motiv_refuz(self.receptor)
		if motiv:
			self.session.open(MessageBox, _(motiv), MessageBox.TYPE_INFO, timeout=10)
			return
		fel, refuz = refuz_motor(self.receptor, self.optiuni(), de_la_capat,
			None if de_la_capat else self.info["rest"])
		if fel == "loc":
			# USALS motor without antenna location (289712 assistance): OK directly opens location choice (1f rule).
			self.session.openWithCallback(self._alegeLocul, MessageBox, refuz, MessageBox.TYPE_INFO)
			return
		if refuz:
			self.session.open(MessageBox, refuz, MessageBox.TYPE_ERROR)
			return
		self.session.openWithCallback(self._dupa, HdsCulegereTotalaMers, self.optiuni(), de_la_capat)

	def _alegeLocul(self, rezultat=True):
		if rezultat is False:
			return
		try:
			from Screens.HdsLocul import deschide
			deschide(self.session, lambda schimbat: self.ceasPlan.start(100, True))
		except Exception as e:
			print("[HdsCulegereTotala] alegerea locului: %r" % (e,))

	def _dupa(self, *rezultat):
		self.intors = time.time()
		self.ceasPlan.start(100, True)


class HdsCulegereTotalaMers(Screen):
	"""Pass progress, at the bottom of the screen, over the image. HDSatelit skin does not have the screen, so the one here is used."""
	skin = """
	<screen name="HdsCulegereTotalaMers" resolution="1920,1080" position="center,center" size="1240,190" title="Scanare detaliată" flags="wfNoBorder" backgroundColor="#1010162A">
		<widget name="titlu" position="24,12" size="1192,44" font="HdsBold;32" foregroundColor="#00F2F4F8" backgroundColor="#1010162A" transparent="1" valign="center" noWrap="1" />
		<widget name="stare" position="24,60" size="1192,40" font="HdsBold;28" foregroundColor="#00F5B83D" backgroundColor="#1010162A" transparent="1" valign="center" noWrap="1" />
		<widget name="detalii" position="24,104" size="1192,36" font="HdsRegular;26" foregroundColor="#00C9D2E3" backgroundColor="#1010162A" transparent="1" valign="center" noWrap="1" />
		<widget name="indiciu" position="24,146" size="1192,32" font="HdsCond;24" foregroundColor="#00AEB9CC" backgroundColor="#1010162A" transparent="1" valign="center" noWrap="1" />
	</screen>"""

	def __init__(self, session, optiuni, de_la_capat=False):
		Screen.__init__(self, session)
		self.setTitle(_(C.TITLU))
		self.optiuni = optiuni
		self.de_la_capat = de_la_capat
		self.trecere = None
		self["titlu"] = Label(_(C.TITLU))
		self["stare"] = Label(_("Se pregătește lista…"))
		self["detalii"] = Label("")
		self["indiciu"] = Label(_(C.T_INDICIU))
		self["actiuni"] = ActionMap(["OkCancelActions"], {"cancel": self.keyOpreste, "ok": self.keyOpreste}, -1)
		self.ceasPornire = eTimer()
		self.ceasPornire.callback.append(self._porneste)
		self.onLayoutFinish.append(self._laLayout)
		self.onClose.append(self._laInchidere)
		_ecran["mers"] = self

	def _laLayout(self):
		try:
			from enigma import ePoint
			d = getDesktop(0).size()
			s = self.instance.size()
			self.instance.move(ePoint((d.width() - s.width()) // 2, d.height() - s.height() - int(60 * _factor())))
		except Exception:
			pass
		# start after the screen is visible: the plan (lamedb, database) takes a moment.
		self.ceasPornire.start(200, True)

	def _porneste(self):
		self.trecere, eroare = C.porneste(self.session.nav, self.optiuni, self.de_la_capat, la_pas=self._pas,
			la_sfarsit=self._sfarsit)
		if eroare:
			self["stare"].setText(eroare)
			self.session.openWithCallback(lambda *a: self.close(None), MessageBox, eroare, MessageBox.TYPE_INFO,
				timeout=10)

	def _pas(self, stare):
		linie, detalii = C.texte_mers(stare)
		self["stare"].setText(linie)
		self["detalii"].setText(detalii)

	def _sfarsit(self, stare):
		if stare.get("motiv") == C.OPRIT_STANDBY:
			self.close(stare)
			return
		self.session.openWithCallback(lambda *a: self.close(stare), MessageBox, stare.get("text", ""),
			MessageBox.TYPE_INFO, timeout=30)

	def keyOpreste(self):
		if self.trecere is not None:
			self.trecere.opreste(C.OPRIT_CERUT)
		else:
			self.ceasPornire.stop()
			self.close(None)

	def _laInchidere(self):
		self.ceasPornire.stop()
		if _ecran["mers"] is self:
			_ecran["mers"] = None
		if self.trecere is not None and not self.trecere.gata:
			self.trecere.opreste(C.OPRIT_CERUT)
