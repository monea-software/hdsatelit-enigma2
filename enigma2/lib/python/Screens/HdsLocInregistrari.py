# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsLocInregistrari.py: "Recording location" screen: where recordings are saved and what disks
# are connected. Opens:
# - from the red key (purpose "recording") and from timeshift (purpose "timeshift"), when the location is not a good disk,
#   and from notifications (purpose "timer": a scheduled recording that cannot start; purpose "scheduling": one just set
#   from the guide, list, or web). Here the screen works on its own, according to Components/HdsLocInregistrari.decision:
#   searches for disks; the remembered disk or the only good disk is prepared without asking (movie folder, settings),
#   with a short message, then the screen closes with True, and whoever opened it starts the recording again; with
#   multiple disks it asks once which one (name, free space, and size on the row); without any disk it says to connect a
#   stick or hard disk, and one inserted while the screen is open leads further on its own;
# - from the menu (purpose "menu"): current location or the disk that will be used for the first recording, free space,
#   and disks; does nothing on its own; remains open after a choice;
# - from the menu it also shows what each disk is (type, connection, file system, free space, from which the image
#   starts), one row in the details box; a stick put by the kernel on read-only has a repair row: a single OK, existing check;
# - only with a message (`mesaj` = (text, detail)): what the receiver chose in the background (Components/HdsLocInregistrari
#   .anuntaScurt), with "Close" row; it closes itself after MESAJ_FUNDAL_S, without any reading.
# Arrows and OK only. Logic and texts are in Components/HdsLocInregistrari.py (same in /storage web page): disk reading
# and preparation of the chosen disk run on threads, the screen collects them from a eTimer. A disk inserted or removed
# while the screen is open is seen immediately (harddiskmanager.on_partition_list_change).
#
# The screen working autonomously makes the decision only after a finished read, started after opening (or after a disk is inserted
# or removed): a previously held read might say something different than the check that opened the screen.
#
# Short messages (refusal, preparation error, "Done" from menu) remain on screen over subsequent reads, until an
# arrow, OK, or MESAJ_MS: without this, a new read started after them would overwrite them at the next clock tick. After
# a menu selection, the cursor remains on the chosen disk. From the menu, at the first display of disks, the cursor
# stays on the current location row ("saved here now") or the auto-chosen disk ("will be saved here"), never on a
# row that moves recordings to another disk: an accidental OK changes nothing.
#
# The screen working autonomously has no "Close" row while searching for disks or preparing the chosen disk, in
# the first FARA_IESIRE_S seconds: an accidental OK after the red button does not cancel recording. After that (a long
# read), the row appears so that exit can be chosen with arrows and OK; EXIT cancels anytime.
#
# Skin: <screen name="HdsLocInregistrari"> block from HDSatelit skin (1920x1080). For other skins, the fallback
# skin below, created at opening based on screen size, only with "Regular" font and hardcoded colors.

from time import time

from enigma import eTimer, getDesktop

from .Screen import Screen
from Components.ActionMap import ActionMap
from Components.MenuList import MenuList
from Components.Sources.StaticText import StaticText
from Components import HdsLocInregistrari as L

# how often disk reading or preparation of the chosen disk is collected
PAS_MS = 250
# how long "Done. ..." remains on screen before the screen closes itself
GATA_MS = 1500
# how long the message after a choice made on its own or upon asking remains on screen (where it is saved, why, where
# it changes): it reads more than "Done"; OK closes it immediately
AUTOMAT_MS = 4000
# how long a short message remains on screen (refusal, error, "Done" from menu) if no key is pressed
MESAJ_MS = 10000
# how long (seconds) the screen that works on its own does not have a "Close" row while searching or preparing a disk
FARA_IESIRE_S = 5

# layout from the HDSatelit skin (1920x1080), same in the fallback skin: text 3 lines of 34 px, detail 5 lines of
# 26 px (longest texts, in German and Russian, have 5 lines), list 5 lines of 48 px with text at 16 px from the bar
# edge, explanation of the selected row 2 lines of 26 px
ASEZARE = {
	"pl": 1200, "ph": 764, "linie": 2,
	"mx": 40, "cl": 1120,
	"ty": 24, "th": 60, "tf": 42,
	"xy": 92, "xh": 140, "xf": 34,
	"dy": 236, "dh": 180, "df": 26,
	"ly": 428, "lh": 240, "li": 48, "lf": 32, "lo": 16,
	"ry": 676, "rh": 72,
}


def skinRezerva(latime, inaltime):
	"""Skin used when the chosen skin does not have the HdsLocInregistrari block: same layout as in the HDSatelit
	skin, scaled down by a single factor for widths, heights, and fonts (texts break on the same lines as at
	1920x1080), window centered. The factor is given by height (1080 of lines), as long as the 1200 window fits in
	the screen width with 20 points on each side: at 1280x720 0,667, at 720x576 0,533 (640 window, fonts of 18 and 14
	points; with width/1920 it would have been 0,375 and fonts of 10 points)."""
	f = min(inaltime / 1080.0, (latime - 40) / 1200.0)
	valori = dict((k, max(1, int(round(v * f)))) for k, v in ASEZARE.items())
	# list has exactly 5 lines after rounding (otherwise the scrollbar appears at 5 lines), the rest is placed below it
	valori["lh"] = valori["li"] * 5
	valori["ry"] = valori["ly"] + valori["lh"] + max(1, int(round(8 * f)))
	valori["ph"] = valori["ry"] + valori["rh"] + max(1, int(round(16 * f)))
	return """
	<screen name="HdsLocInregistrari" position="center,center" size="%(pl)d,%(ph)d" flags="wfNoBorder" backgroundColor="#00101828" title="Locul înregistrărilor">
		<eLabel position="0,0" size="%(pl)d,%(linie)d" backgroundColor="#00ffffff" zPosition="1" />
		<widget source="titlu" render="Label" position="%(mx)d,%(ty)d" size="%(cl)d,%(th)d" font="Regular;%(tf)d" valign="center" foregroundColor="#00f2f4f8" backgroundColor="#00101828" transparent="1" zPosition="1" />
		<widget source="text" render="Label" position="%(mx)d,%(xy)d" size="%(cl)d,%(xh)d" font="Regular;%(xf)d" valign="top" foregroundColor="#00f2f4f8" backgroundColor="#00101828" transparent="1" zPosition="1" />
		<widget source="detaliu" render="Label" position="%(mx)d,%(dy)d" size="%(cl)d,%(dh)d" font="Regular;%(df)d" valign="top" foregroundColor="#00c9d2e3" backgroundColor="#00101828" transparent="1" zPosition="1" />
		<widget name="list" position="%(mx)d,%(ly)d" size="%(cl)d,%(lh)d" itemHeight="%(li)d" font="Regular;%(lf)d" foregroundColor="#00f2f4f8" backgroundColor="#00101828" backgroundColorSelected="#00374ea1" foregroundColorSelected="#00ffffff" transparent="1" scrollbarMode="showOnDemand" textOffset="%(lo)d,0" zPosition="2" />
		<widget source="rand" render="Label" position="%(mx)d,%(ry)d" size="%(cl)d,%(rh)d" font="Regular;%(df)d" valign="top" foregroundColor="#00f5b83d" backgroundColor="#00101828" transparent="1" zPosition="1" />
	</screen>""" % valori


def pornesteReparare(session, disc, mesaj, dupa):
	"""'Repair' row for a read-only stick: a single OK, the explanation is already on screen. Existing work
	(Components/HdsDiscuri.verifica, with the HarddiskWait wait screen); a currently used stick is not touched. `mesaj(text)`: why it
	does not start; `dupa(reusit)`: at the end (textDupaReparare). Also used by the New image on stick screen."""
	from Components import HdsDiscuri
	from Screens.HarddiskSetup import HarddiskSetup, HarddiskWait
	hdd = HdsDiscuri.discul(disc) if disc else None
	if hdd is None:
		mesaj(_("Discul ales nu mai este conectat. Alege din nou."))
		return
	if HdsDiscuri.inLucru():
		mesaj(_("Se lucrează deja la un disc. Așteaptă să se termine."))
		return
	refuz = HdsDiscuri.motiveRefuz(hdd.device, HdsDiscuri.stareInregistrari())
	if refuz:
		mesaj(refuz[0][1])
		return
	session.openWithCallback(dupa, HarddiskWait, hdd, HarddiskSetup.HARDDISK_CHECK)


def textDupaReparare(reusit):
	"""What the user is told after verification; "" when it worked."""
	if reusit is None:
		return _("Se lucrează deja la un disc. Așteaptă să se termine.")
	if not reusit:
		from Components import HdsDiscuri
		return HdsDiscuri.textLucru(HdsDiscuri.stareLucru())
	return ""


class HdsLocInregistrari(Screen):
	"""path: recording folder that didn't work (None from menu: current location); reason: what
	HdsStocare.verificaDisc said about it; purpose: one from Components.HdsLocInregistrari.PURPOSES; message: (text, detail) for
	the screen that only says what was chosen in the background."""

	def __init__(self, session, cale=None, motiv=None, scop=None, mesaj=None):
		marime = getDesktop(0).size()
		self.skin = skinRezerva(marime.width(), marime.height())
		Screen.__init__(self, session)
		if scop not in L.SCOPURI:
			scop = L.SCOP_INREGISTRARE if cale else L.SCOP_MENIU
		self._scop = scop
		# outside the menu the screen chooses on its own (remembered disk or the only good disk)
		self._singur = scop != L.SCOP_MENIU
		self._cale = cale
		self._motiv = motiv
		self._doarMesaj = mesaj
		self._cand = []
		self._necit = []
		self._randuri = []
		self._lucreaza = False
		self._ales = False
		# self-started preparation failed: from now on the user chooses (all good disks in the list)
		self._automatOprit = False
		# texts of the last read (for redisplay after a message), held message (text, detail), disk chosen with
		# OK (cursor remains on it), and the disk where it is saved now after a menu choice, while reading again
		self._ultimele = None
		self._mesaj = None
		self._punctAles = None
		self._folositAcum = None
		# user moved the cursor (from the menu, the cursor no longer places itself on the current location row); since searching
		# or preparing a disk (the "Close" row is missing for FARA_IESIRE_S seconds)
		self._mutat = False
		self._asteaptaDin = time()
		titlu = _("Locul înregistrărilor")
		self.setTitle(titlu)
		self["titlu"] = StaticText(titlu)
		self["text"] = StaticText("")
		self["detaliu"] = StaticText("")
		self["list"] = MenuList([])
		self["rand"] = StaticText("")
		# window parts from the theme (only in the HDSatelit skin)
		try:
			from Components.Label import Label
			for nume in ("felBara", "ramaDr", "ramaJos", "cardDetaliu", "semnRand"):
				self[nume] = Label("")
		except ImportError:  # tests on PC, without Label
			pass
		self["actiuni"] = ActionMap(["OkCancelActions", "DirectionActions"], {
			"ok": self.ok,
			"cancel": self.inchide,
			"up": self._sus,
			"down": self._jos,
		}, -1)
		self["list"].onSelectionChanged.append(self._randAles)
		self._ceas = eTimer()
		self._ceas.callback.append(self._verifica)
		self._ceasGata = eTimer()
		self._ceasGata.callback.append(self._inchideDupaAlegere)
		self._ceasMesaj = eTimer()
		self._ceasMesaj.callback.append(self._mesajExpirat)
		self.onLayoutFinish.append(self._porneste)
		self.onClose.append(self._laInchidere)

	# ------------------------------------------------------------------ reading

	def _loc(self):
		if self._cale:
			return self._cale
		if self._scop == L.SCOP_TIMESHIFT:
			return L.locTimeshift()
		return L.locInregistrari()

	def _discuri(self):
		self._cand = L.candidati()
		self._necit = L.necitite()

	def _porneste(self):
		# scaled text (Text size over 100 %): list row (48 px) grows with the percentage, like the font (from 120 % the row
		# letters were cut at the bottom); at 100 % nothing
		try:
			from Components import HdsMarireText as MT
			MT.randuriMarite(self["list"])
		except Exception as e:
			print("[HdsLocInregistrari] textul marit: %s" % e)
		self._asteaptaDin = time()
		if self._doarMesaj is not None:
			# what was chosen in the background: phrase, explanation, "Close"; without reads, it closes itself
			self._ales = True
			text, detaliu = self._doarMesaj
			self._puneText(text)
			self._puneDetaliu(detaliu)
			self._randuri = [{"text": _("Închide"), "actiune": L.ACT_INCHIDE, "punct": None, "detaliu": ""}]
			self["list"].setList([r["text"] for r in self._randuri])
			self._randAles()
			self._ceasGata.start(L.MESAJ_FUNDAL_S * 1000, True)
			return
		try:
			from Components.Harddisk import harddiskmanager
			harddiskmanager.on_partition_list_change.append(self._discuriSchimbate)
		except (ImportError, AttributeError):
			pass
		self._discuri()
		self._citeste(True)

	def _citeste(self, din_nou=False):
		cale = self._loc()
		stare, se_citeste = L.cereStare(self._cand, cale, din_nou)
		if stare is not None and "cand" in stare:
			self._cand = stare["cand"]
			self._necit = stare.get("necit") or []
		if self._singur and se_citeste:
			# the screen that chooses on its own waits for the new read: the held one might be from before the disk was inserted or removed
			stare = None
		if stare is not None:
			# the new read says on its own where it is saved
			self._folositAcum = None
			if self._singur and not self._automatOprit and not self._lucreaza and not self._ales:
				if self._actioneaza(stare, cale):
					return
		self._arata(L.texte(stare, self._cand, self._necit, self._scop, cale, self._motiv, se_citeste,
			self._folositAcum, automat_oprit=self._automatOprit))
		if se_citeste:
			self._ceas.start(PAS_MS, True)

	def _actioneaza(self, stare, cale):
		"""Decision after a new read, outside the menu. True if the screen did something (closed or is preparing
		a disk); False: texts are shown (question or "no disk")."""
		dec = L.decizie(stare, L.discRetinut(), self._scop)
		if dec is None:
			return False
		if dec["fel"] == L.DEC_BUN:
			# location became good (a disk inserted right then): whoever opened the screen proceeds
			if L.inchidereBunPermisa(cale):
				self.close(True)
				return True
			return False
		if dec["fel"] != L.DEC_DISC:
			return False
		d = dec["disc"]
		pornit, mesaj = L.foloseste(d["punct"], self._cand, self._scop, de_ce=dec["de_ce"])
		if not pornit:
			# another disk is being prepared right now (from the web page): it reads again after it
			self._puneText(mesaj)
			self._puneDetaliu("")
			self._ceas.start(PAS_MS * 4, True)
			return True
		self._incepeLucrul(d["punct"])
		return True

	def _incepeLucrul(self, punct):
		self._lucreaza = True
		self._punctAles = punct
		self._asteaptaDin = time()
		text, detaliu = L.textLucru(L.stareLucru())
		self._puneText(text)
		self._puneDetaliu(detaliu)
		self._randuriLucru()
		self._ceas.start(PAS_MS, True)

	def _faraIesire(self):
		"""The screen that works on its own, in the first FARA_IESIRE_S seconds of a search or preparation."""
		return self._singur and self._doarMesaj is None and time() - self._asteaptaDin < FARA_IESIRE_S

	def _randuriLucru(self):
		"""Rows of the screen that works on its own while the disk is being prepared: none at the beginning (OK does nothing),
		then "Close". From the menu, the disk rows remain, and OK waits for the preparation."""
		if not self._singur:
			return
		if self._faraIesire():
			randuri = []
		else:
			randuri = [{"text": _("Închide"), "actiune": L.ACT_INCHIDE, "punct": None, "detaliu": ""}]
		if [r["actiune"] for r in randuri] != [r["actiune"] for r in self._randuri]:
			self._randuri = randuri
			self["list"].setList([r["text"] for r in randuri])
			self._randAles()

	def _discuriSchimbate(self, *argumente):
		if self._lucreaza or self._ales:
			return
		if self._scop == L.SCOP_MENIU:
			# from the menu the location is not known until the new read (its disk might be the one removed)
			self._motiv = None
		# another disk inserted: it can be chosen again on its own
		self._automatOprit = False
		self._folositAcum = None
		self._asteaptaDin = time()
		self._discuri()
		self._citeste(True)

	def _verifica(self):
		if getattr(self, "_urmaresteNumele", False):
			rez = L.stareNumeMedia()
			if rez and rez.get("in_lucru"):
				self._ceas.start(PAS_MS, True)
				return
			self._urmaresteNumele = False
			if rez:
				self._mesajNou(rez.get("message") or _("Numele nu se poate schimba acum."))
		if self._lucreaza:
			self._urmaresteLucrul()
		else:
			self._citeste()

	# ------------------------------------------------------------------ display

	def _arata(self, t=None):
		if t is not None:
			self._ultimele = t
		t = self._ultimele
		if t is None:
			return
		text, detaliu = self._mesaj if self._mesaj is not None else (t["text"], t["detaliu"])
		if t.get("fise") and self._mesaj is None:
			# from menu: one row per disk, below the location explanations (not below a short message, which has its own detail)
			detaliu = "\n".join([detaliu] + t["fise"]) if detaliu else "\n".join(t["fise"])
		self._puneText(text)
		self._puneDetaliu(detaliu)
		index = self["list"].getSelectionIndex() if self._randuri else 0
		rand_ales = self._randuri[index] if 0 <= index < len(self._randuri) else {}
		ales = rand_ales.get("punct")
		if self._punctAles is not None:
			ales = self._punctAles
		continua = any(r["actiune"] == L.ACT_CONTINUA for r in self._randuri)
		self._randuri = t["randuri"]
		if t.get("cauta") and self._faraIesire():
			# while searching: no "Close" (OK pressed by reflex after the red button does not cancel the recording)
			self._randuri = [r for r in self._randuri if r["actiune"] != L.ACT_INCHIDE]
		self["list"].setList([r["text"] for r in self._randuri])
		if not continua and self._randuri and self._randuri[0]["actiune"] == L.ACT_CONTINUA:
			# location just became valid: "Continue" is selected, an OK leads further
			self["list"].moveToIndex(0)
		elif ales is None and not self._mutat and self._scop == L.SCOP_MENIU:
			# from menu, first display of disks: cursor on the current location or on the self-selected disk, not on a row that
			# moves recordings to another disk
			for i, r in enumerate(self._randuri):
				if r["actiune"] == L.ACT_ACTUAL or (t.get("automat") and r["punct"] == t["automat"]):
					self["list"].moveToIndex(i)
					break
		else:
			# the same disk remains selected after a new read (after a choice: the selected disk, on its "save here" row)
			for i, r in enumerate(self._randuri):
				if rand_ales.get("actiune") == L.ACT_NUME_MEDIA and self._punctAles is None:
					potrivit = r["actiune"] == L.ACT_NUME_MEDIA and r.get("dispozitiv") == rand_ales.get("dispozitiv")
				else:
					potrivit = ales is not None and r["punct"] == ales and r["actiune"] != L.ACT_NUME_MEDIA
				if potrivit:
					self["list"].moveToIndex(i)
					if r["actiune"] == L.ACT_ACTUAL:
						self._punctAles = None
					break
		self._randAles()

	def _randAles(self):
		index = self["list"].getSelectionIndex()
		if 0 <= index < len(self._randuri):
			self["rand"].setText(self._randuri[index]["detaliu"])
		else:
			self["rand"].setText("")
		self._aseaza()

	def _puneText(self, text):
		self["text"].setText(text)
		self._aseaza()

	def _puneDetaliu(self, text):
		self["detaliu"].setText(text)
		self._aseaza()

	def _instantaSursei(self, nume):
		for r in getattr(self, "renderer", []) or []:
			if getattr(r, "source", None) is self[nume] and getattr(r, "instance", None) is not None:
				return r.instance
		return None

	def _aseaza(self):
		"""Window from the skin (design-web-stitch/skin-pro/anoste/loc-inregistrari): phrase, explanation card, list and selected row,
		one below the other, as the text requires, without gaps, and the window remains centered. The skin requires it with the
		cardDetaliu widget; the backup skin remains fixed."""
		# every component has an instance; only those in the skin have attributes
		if "cardDetaliu" not in self or self["cardDetaliu"].skinAttributes is None or self.instance is None:
			return
		try:
			self._aseazaDupaText(self["cardDetaliu"].instance)
		except Exception as eroare:
			print("[HdsLocInregistrari] asezarea ferestrei: %s" % eroare)

	def _aseazaDupaText(self, card):
		from enigma import eSize, ePoint, fontRenderClass
		ecran = getDesktop(0).size().height()

		def px(v):
			return int(round(v * ecran / 1080.0))
		randare = fontRenderClass.getInstance()

		def inaltimeText(w):
			rand = int(randare.getLineHeight(w.getFont()) or 0) or px(36)
			return max(1, -(-(w.calculateSize().height() - 2) // rand)) * rand
		text, detaliu, rand = self._instantaSursei("text"), self._instantaSursei("detaliu"), self._instantaSursei("rand")
		lista = self["list"].instance
		if None in (text, detaliu, rand, lista):
			return
		spatiu = px(16)
		y = text.position().y()
		h = inaltimeText(text)
		text.resize(eSize(text.size().width(), h))
		y += h
		if self["detaliu"].getText():
			y += spatiu
			card.show()
			detaliu.show()
			card.move(ePoint(card.position().x(), y))
			detaliu.move(ePoint(detaliu.position().x(), y + px(12)))
			h = inaltimeText(detaliu)
			detaliu.resize(eSize(detaliu.size().width(), h))
			card.resize(eSize(card.size().width(), h + px(24)))
			y += h + px(24)
		else:
			card.hide()
			detaliu.hide()
		randuri = len(self._randuri)
		if randuri:
			y += spatiu
			lista.show()
			lista.move(ePoint(lista.position().x(), y))
			h = min(randuri, 5) * lista.getItemHeight()
			lista.resize(eSize(lista.size().width(), h))
			y += h
		else:
			lista.hide()
		semn = self["semnRand"].instance
		if self["rand"].getText():
			y += px(12)
			rand.show()
			semn.show()
			linie = int(randare.getLineHeight(rand.getFont()) or 0) or px(36)
			rand.move(ePoint(rand.position().x(), y))
			h = inaltimeText(rand)
			rand.resize(eSize(rand.size().width(), h))
			semn.move(ePoint(semn.position().x(), y + (linie - semn.size().height()) // 2))
			y += h
		else:
			rand.hide()
			semn.hide()
		y += px(24)
		self["felBara"].instance.resize(eSize(self["felBara"].instance.size().width(), y))
		self["ramaDr"].instance.resize(eSize(self["ramaDr"].instance.size().width(), y))
		self["ramaJos"].instance.move(ePoint(0, y - 1))
		self.instance.resize(eSize(self.instance.size().width(), y))
		self.instance.move(ePoint(self.instance.position().x(), max(0, (ecran - y) // 2)))

	def _mesajNou(self, text, detaliu=""):
		"""A message held over the reading texts until a key or MESAJ_MS."""
		self._mesaj = (text, detaliu)
		self._ceasMesaj.start(MESAJ_MS, True)
		self._puneText(text)
		self._puneDetaliu(detaliu)

	def _stergeMesaj(self):
		if self._mesaj is not None:
			self._mesaj = None
			self._ceasMesaj.stop()
			self._arata()

	def _mesajExpirat(self):
		self._mesaj = None
		self._arata()

	def _sus(self):
		# the user moves the cursor manually: no need to remain on the previously selected disk
		self._punctAles = None
		self._mutat = True
		self._stergeMesaj()
		self["list"].up()

	def _jos(self):
		self._punctAles = None
		self._mutat = True
		self._stergeMesaj()
		self["list"].down()

	# ------------------------------------------------------------------ the choice

	def ok(self):
		if self._ales:
			self._inchideDupaAlegere()
			return
		index = self["list"].getSelectionIndex()
		r = self._randuri[index] if 0 <= index < len(self._randuri) else None
		if self._lucreaza:
			# while the disk is being prepared, only "Close" (after FARA_IESIRE_S): preparation continues, but the screen
			# exits (the red button no longer starts the recording)
			if r is not None and r["actiune"] == L.ACT_INCHIDE:
				self.inchide()
			return
		self._stergeMesaj()
		if r is None:
			return
		if r["actiune"] == L.ACT_INCHIDE:
			self.inchide()
		elif r["actiune"] == L.ACT_CONTINUA:
			self.close(True)
		elif r["actiune"] == L.ACT_FORMATEAZA:
			self._formateaza(r.get("disc"))
		elif r["actiune"] == L.ACT_REPARA:
			self._repara(r.get("disc"))
		elif r["actiune"] == L.ACT_NUME_MEDIA:
			self._alegeNumeMedia(r)
		elif r["actiune"] == L.ACT_ACTUAL:
			if self._scop == L.SCOP_MENIU:
				self._mesajNou(_("Înregistrările se salvează deja aici."))
			else:
				# location is valid: like "Continue"
				self.close(True)
		elif r["actiune"] == L.ACT_FOLOSESTE:
			# outside the menu, a choice to a prompt is remembered and stated as such; from the menu, "Done"
			de_ce = None if self._scop == L.SCOP_MENIU else L.DE_CE_ALES
			pornit, mesaj = L.foloseste(r["punct"], self._cand, self._scop, de_ce=de_ce)
			if not pornit:
				# list again (the disk may have been removed), then the refusal, held over it
				self._punctAles = None
				self._discuri()
				self._citeste(True)
				self._mesajNou(mesaj)
				return
			self._incepeLucrul(r["punct"])

	def _alegeNumeMedia(self, rand):
		from Screens.ChoiceBox import ChoiceBox
		dispozitiv = rand["dispozitiv"]
		info = L.numeMedia(dispozitiv)
		alegeri = [(a[1], a[0]) for a in info.get("alegeri") or []]
		if not alegeri:
			self._mesajNou(_("Numele nu se poate schimba acum."))
			return
		index = next((i for i, a in enumerate(alegeri) if a[1] == info.get("valoare", "")), 0)
		self.session.openWithCallback(lambda alegere: self._numeMediaAles(dispozitiv, alegere, info.get("oferta", "")), ChoiceBox,
			title=_("Numele în /media pentru „%s”") % rand["nume"], list=alegeri, selection=index)

	def _numeMediaAles(self, dispozitiv, alegere=None, oferta=None):
		if alegere is None:
			return
		rez = L.alegeNumeMedia(dispozitiv, alegere[1], **({"oferta": oferta} if oferta is not None else {}))
		if rez.get("in_lucru"):
			self._urmaresteNumele = True
			self._ceas.start(PAS_MS, True)
		self._discuri()
		self._citeste(True)
		self._mesajNou(rez.get("message") or _("Numele nu se poate schimba acum."))

	def _formateaza(self, disc):
		"""'Format' row of an unreadable stick: existing formatting screen (Screens/HarddiskSetup.py) for its
		disk, with file system selection and the prompt stating what will be deleted; without the disk in the
		format list, the list of all disks. Upon return, disks are read again (a formatted stick mounts itself,
		and the screen that works automatically proceeds with it)."""
		from Screens.HarddiskSetup import HarddiskSetup, HarddiskSelection
		hdd = None
		if disc:
			try:
				from Components import HdsDiscuri
				hdd = HdsDiscuri.discul(disc)
			except Exception as e:
				print("[HdsLocInregistrari] discul %s pentru formatare: %s" % (disc, e))
		if hdd is not None:
			self.session.openWithCallback(self._dupaFormatare, HarddiskSetup, hdd, HarddiskSetup.HARDDISK_INITIALIZE)
		else:
			self.session.openWithCallback(self._dupaFormatare, HarddiskSelection)

	def _repara(self, disc):
		pornesteReparare(self.session, disc, self._mesajNou, self._dupaReparare)

	def _dupaReparare(self, reusit=None):
		text = textDupaReparare(reusit)
		if text:
			self._mesajNou(text)
		self._dupaFormatare()

	def _dupaFormatare(self, *rezultat):
		if self._lucreaza or self._ales:
			return
		self._automatOprit = False
		self._folositAcum = None
		self._asteaptaDin = time()
		self._discuri()
		self._citeste(True)

	def _urmaresteLucrul(self):
		# the module clock also performs the collection; here it is collected immediately, so the response does not wait for an extra step
		lucru = L.culege()
		if lucru is None:
			self._lucreaza = False
			self._citeste(True)
			return
		text, detaliu = L.textLucru(lucru)
		if lucru["stare"] == L.LUCRU_IN_LUCRU or (lucru["stare"] == L.LUCRU_GATA and not lucru["aplicat"]):
			self._puneText(text)
			self._randuriLucru()
			self._ceas.start(PAS_MS, True)
			return
		self._lucreaza = False
		if lucru["stare"] == L.LUCRU_GATA:
			if self._scop == L.SCOP_MENIU:
				# location is valid now, on the selected disk: while reading again, the list shows it "save here", and the
				# confirmation remains on the screen
				self._motiv = ""
				self._folositAcum = lucru.get("punct")
				self._discuri()
				self._citeste(True)
				self._mesajNou(text, detaliu)
				return
			self._ales = True
			self._puneText(text)
			self._puneDetaliu(detaliu)
			self._randuri = [{"text": _("Continuă"), "actiune": L.ACT_INCHIDE, "punct": None, "detaliu": ""}]
			self["list"].setList([r["text"] for r in self._randuri])
			self._randAles()
			# after a choice made manually or at a prompt, the text also states where the location changes: more time
			self._ceasGata.start(AUTOMAT_MS if lucru.get("de_ce") else GATA_MS, True)
			return
		# failed: list again (the disk may have been removed), with the message held over it; from now on the user chooses
		self._automatOprit = True
		self._discuri()
		self._citeste(True)
		self._punctAles = None
		self._mesajNou(text, detaliu)

	def _inchideDupaAlegere(self):
		self._ceasGata.stop()
		self.close(True)

	def inchide(self):
		self.close(self._ales)

	def _laInchidere(self):
		self._ceas.stop()
		self._ceasGata.stop()
		self._ceasMesaj.stop()
		try:
			from Components.Harddisk import harddiskmanager
			if self._discuriSchimbate in harddiskmanager.on_partition_list_change:
				harddiskmanager.on_partition_list_change.remove(self._discuriSchimbate)
		except (ImportError, AttributeError, ValueError):
			pass
