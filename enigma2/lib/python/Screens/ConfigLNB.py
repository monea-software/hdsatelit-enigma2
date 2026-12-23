# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# ConfigLNB.py - "LNB Configuration" screen ("Antenna orientation and settings" menu, second entry).
#
# A simpler screen for the SAME data as "Tuner settings": reads and writes config.Nims[n] (LNB type and
# oscillators, voltage, 22 kHz tone, increased voltage, DiSEqC port, DiSEqC commands at 13 V) and applies them
# to the kernel as "Tuner settings" (nimmanager.sec.update()). There is no separate file anymore: the previous
# screen wrote /etc/enigma2/hdsconfig_lnb.conf, which nothing read, so it changed nothing on the receiver.
#
# Before any write, everything that changes is visible (HdsLnbPrevizualizare); after application, the signal is
# verified on the running program, and the setting remains only if the user answers "Yes". "No", EXIT or 60
# seconds without response = return to what it was. Logic is in Components/HdsLnb.py (read, plan) and Components/HdsLnbAplicare.py
# (apply, test, return), the same for the web page.

from Screens.Screen import Screen
from Screens.MessageBox import MessageBox
from Components.ActionMap import ActionMap
from Components.ConfigList import ConfigListScreen
from Components.config import ConfigSelection, ConfigInteger, ConfigYesNo, getConfigListEntry
from Components.Label import Label
from Components.ScrollLabel import ScrollLabel
from Components.Sources.StaticText import StaticText
from Components import HdsLnb
from Components import HdsLnbAplicare
from Tools.ScaledSkin import scaledSkin

FARA_TUNER = -1


def _doarCitit(text):
	"""row that is visible, but does not change (a single choice)."""
	return ConfigSelection(choices=[("x", text)], default="x")


class ConfigLNB(Screen, ConfigListScreen):
	skinName = ["ConfigLNB", "NimSetup"]

	SKIN = """
	<screen name="ConfigLNB" position="center,center" size="1100,640" title="Configurare LNB">
		<widget name="config" position="20,16" size="1060,396" itemHeight="36" font="Regular;24" secondfont="Regular;16" scrollbarMode="showOnDemand" />
		<eLabel position="20,420" size="1060,1" backgroundColor="#4a5560" />
		<widget name="description" position="20,428" size="1060,112" font="Regular;21" foregroundColor="#b8c4ce" />
		<widget source="status" render="Label" position="20,544" size="1060,34" font="Regular;22" foregroundColor="#ffb040" noWrap="1" />
		<eLabel position="20,598" size="6,30" backgroundColor="#c02020" />
		<widget name="key_red" position="34,592" size="250,40" font="Regular;22" valign="center" />
		<eLabel position="300,598" size="6,30" backgroundColor="#20a020" />
		<widget name="key_green" position="314,592" size="250,40" font="Regular;22" valign="center" />
		<eLabel position="580,598" size="6,30" backgroundColor="#c0a000" />
		<widget name="key_yellow" position="594,592" size="250,40" font="Regular;22" valign="center" />
	</screen>
	"""

	def __init__(self, session):
		self.skin = scaledSkin(self.SKIN)
		Screen.__init__(self, session)
		# Screen.__init__ sets skinName = class name (Screen.py:21); HDSatelit skin does not have "ConfigLNB", but has
		# "NimSetup", "Tuner settings" screen, with the same elements (config, description, status, keys).
		self.skinName = ["ConfigLNB", "NimSetup"]
		self.setTitle(_("Configurare LNB"))
		self.lista = []
		ConfigListScreen.__init__(self, self.lista, session=session)

		self["description"] = Label("")
		self["status"] = StaticText("")
		self["key_red"] = Label(_("Închide"))
		self["key_green"] = Label("")
		self["key_yellow"] = Label("")

		# OkCancelActions and ColorActions, before the list (-2), like in "Tuner settings" (Satconfig.py:420-431):
		# left, right, and digits remain part of the list; all four colors have a function, so no key ends
		# up in the log as an unknown action.
		self["actions"] = ActionMap(["OkCancelActions", "ColorActions"], {
			"ok": self._salveaza,
			"cancel": self._iesire,
			"red": self._iesire,
			"green": self._salveaza,
			"yellow": self._ceEraInainte,
			"blue": self._nimic,
		}, -2)

		self._cutie = None
		self._da_primul = False
		self._aplicat_aici = False
		self._serviciu = HdsLnbAplicare.serviciulCurent()
		self._tunere = HdsLnb.tunereSatelit()
		self._incarca(self._tunere[0] if self._tunere else FARA_TUNER)

		self["config"].onSelectionChanged.append(self._randSchimbat)
		HdsLnbAplicare.laSchimbare(self._aplicareSchimbata)
		self.onClose.append(self._laInchidere)
		self.onLayoutFinish.append(self._laInceput)

	def _laInceput(self):
		# enlarged text (Text size over 100 %): the list row (36 px) increases with the percentage, like the font (from 125 % the row
		# letters were cut off at the bottom); at 100 % nothing.
		try:
			from Components import HdsMarireText as MT
			MT.randuriMarite(self["config"])
		except Exception as e:
			print("[ConfigLNB] textul marit: %s" % e)
		# the cursor starts on "LNB type": that is the only choice most people make. On a receiver with two or more
		# satellite tuners (Twin), it starts on "Tuner" so the user sees first which tuner they are configuring.
		if len(getattr(self, "_tunere", None) or ()) > 1 and "tuner" in self._chei:
			self["config"].setCurrentIndex(self._chei.index("tuner"))
		elif "tip" in self._chei:
			self["config"].setCurrentIndex(self._chei.index("tip"))
		self._randSchimbat()

	# ------------------------------------------------------------ the model and the draft.

	def _incarca(self, slot):
		self._slot = slot
		self._el = {}
		self._intrari = {}
		self._pozitii11 = None
		if slot == FARA_TUNER:
			self._model = None
			self._alegeri = None
			self._elTuner = _doarCitit(_("niciunul"))
			self["status"].setText(_("Receptorul nu are niciun tuner de satelit."))
		else:
			self._model = HdsLnb.citeste(slot)
			self._alegeri = HdsLnb.alegeriDinModel(self._model)
			alegeri_tuner = []
			for s in self._tunere:
				if s == slot:
					alegeri_tuner.append((str(s), HdsLnb.textMod(self._model)))
				else:
					alegeri_tuner.append((str(s), HdsLnb.numeTuner(s)))
			self._elTuner = ConfigSelection(choices=alegeri_tuner, default=str(slot))
			lnburi = self._model["lnburi"]
			if len(lnburi) > 1:
				self._elLnb = ConfigSelection(choices=[(l["id"], l["eticheta"]) for l in lnburi], default=lnburi[0]["id"])
			else:
				self._elLnb = None
			self._el13V = ConfigYesNo(default=bool(self._model["diseqc13V"]))
			self["status"].setText(self._model["motiv"])
		self._construieste()

	def _lnbCurent(self):
		if not self._model or not self._model["lnburi"]:
			return None
		lnb_id = self._elLnb.value if self._elLnb is not None else self._model["lnburi"][0]["id"]
		for lnb in self._model["lnburi"]:
			if lnb["id"] == lnb_id:
				return lnb
		return self._model["lnburi"][0]

	def _element(self, lnb, camp):
		cheie = (lnb["id"], camp)
		el = self._el.get(cheie)
		if el is not None:
			return el
		if camp == "tip":
			# The old cycle of types remains; the C-band oscillator has its own visible row.
			alegeri = [(t, _("Banda C") if t == HdsLnb.TIP_BANDA_C else HdsLnb.textTip(t))
				for t in HdsLnb.TIPURI_DE_ALES if t not in (HdsLnb.TIP_BANDA_C_5750, HdsLnb.TIP_BANDA_C_BANDSTACKED, HdsLnb.TIP_BANDA_C_5150_5750)]
			tip = HdsLnb.TIP_BANDA_C if lnb["tip"] in (HdsLnb.TIP_BANDA_C_5750, HdsLnb.TIP_BANDA_C_BANDSTACKED, HdsLnb.TIP_BANDA_C_5150_5750) else lnb["tip"]
			el = ConfigSelection(choices=alegeri, default=tip if tip in HdsLnb.TIPURI_DE_ALES else None)
		elif camp == "ol_c":
			implicit = "5150_5750" if lnb["tip"] == HdsLnb.TIP_BANDA_C_5150_5750 else "bandstacked" if lnb["tip"] == HdsLnb.TIP_BANDA_C_BANDSTACKED else ("5750" if lnb["tip"] == HdsLnb.TIP_BANDA_C_5750 else "5150")
			el = ConfigSelection(choices=[("5150", "5150"), ("5750", "5750"),
				("bandstacked", HdsLnb.textTip(HdsLnb.TIP_BANDA_C_BANDSTACKED)),
				("5150_5750", HdsLnb.textTip(HdsLnb.TIP_BANDA_C_5150_5750))], default=implicit)
		elif camp in ("lofl", "lofh", "prag"):
			el = ConfigInteger(default=int(lnb[camp]), limits=(0, HdsLnb.PRAG_MEREU_JOS))
		elif camp == "tensiune":
			alegeri = [(v, HdsLnb.textTensiune(v)) for v in ("polarization", "13V", "18V")]
			if lnb["tensiune"] == HdsLnb.DIFERA:
				alegeri.append((HdsLnb.DIFERA, HdsLnb.textTensiune(HdsLnb.DIFERA)))
			el = ConfigSelection(choices=alegeri, default=lnb["tensiune"])
		elif camp == "ton":
			alegeri = [(v, HdsLnb.textTon(v)) for v in ("band", "on", "off")]
			if lnb["ton"] == HdsLnb.DIFERA:
				alegeri.append((HdsLnb.DIFERA, HdsLnb.textTon(HdsLnb.DIFERA)))
			el = ConfigSelection(choices=alegeri, default=lnb["ton"])
		elif camp == "tensiune_marita":
			el = ConfigYesNo(default=bool(lnb["tensiune_marita"]))
		elif camp == "comanda":
			alegeri = HdsLnb.alegeriPort()
			if lnb["comanda"] not in [a[0] for a in alegeri]:
				alegeri.append((lnb["comanda"], HdsLnb.textPort(lnb["comanda"])))
			el = ConfigSelection(choices=alegeri, default=lnb["comanda"])
		self._el[cheie] = el
		return el

	def _citesteCiorna(self):
		"""row values in the draft (only those created; the others remained as in the tuner)."""
		if not self._model:
			return
		for (lnb_id, camp), el in self._el.items():
			if camp == "satelit":
				self._alegeri["satelit"] = el.value
			elif camp != "ol_c":
				self._alegeri["lnb"][lnb_id][camp] = el.value
		for (lnb_id, camp), el in self._el.items():
			if camp == "ol_c" and self._alegeri["lnb"][lnb_id]["tip"] == HdsLnb.TIP_BANDA_C:
				self._alegeri["lnb"][lnb_id]["tip"] = {"5150": HdsLnb.TIP_BANDA_C, "5750": HdsLnb.TIP_BANDA_C_5750,
					"bandstacked": HdsLnb.TIP_BANDA_C_BANDSTACKED, "5150_5750": HdsLnb.TIP_BANDA_C_5150_5750}[el.value]
		self._alegeri["diseqc13V"] = bool(self._el13V.value)
		self._alegeri["intrari"] = {u: el.value for u, el in self._intrari.items() if el.value}

	def _areSchimbari(self):
		if not self._model or not self._model["editabil"]:
			return False
		self._citesteCiorna()
		return HdsLnb.areSchimbari(self._model, self._alegeri)

	# ------------------------------------------------------------ rows

	def _construieste(self):
		lista = [getConfigListEntry(_("Tuner"), self._elTuner, "tuner")]
		model = self._model
		lnb = self._lnbCurent()
		if model is not None and model["mod"] in ("simple", "advanced") and lnb is not None:
			simplu = model["mod"] == "simple"
			lista.append(getConfigListEntry(_("Antena"), _doarCitit(model["antena"]), "antena"))
			if self._elLnb is not None:
				lista.append(getConfigListEntry(_("LNB"), self._elLnb, "lnb"))
			if lnb["editabil_tip"]:
				tip = self._element(lnb, "tip")
				lista.append(getConfigListEntry(_("Tipul LNB-ului"), tip, "tip"))
				if tip.value == HdsLnb.TIP_BANDA_C:
					lista.append(getConfigListEntry(_("Oscilator bandă C (MHz)"), self._element(lnb, "ol_c"), "ol_c"))
				if tip.value == HdsLnb.TIP_PERSONALIZAT:
					lista.append(getConfigListEntry(_("Oscilator jos (MHz)"), self._element(lnb, "lofl"), "lofl"))
					lista.append(getConfigListEntry(_("Oscilator sus (MHz)"), self._element(lnb, "lofh"), "lofh"))
					lista.append(getConfigListEntry(_("Prag de bandă (MHz)"), self._element(lnb, "prag"), "prag"))
			else:
				lista.append(getConfigListEntry(_("Tipul LNB-ului"), _doarCitit(HdsLnb.textTip(lnb["tip"])), "unicable"))
			if lnb["editabil_rest"] and not simplu:
				lista.append(getConfigListEntry(_("Tensiune"), self._element(lnb, "tensiune"), "tensiune"))
				lista.append(getConfigListEntry(_("Ton 22 kHz"), self._element(lnb, "ton"), "ton"))
				lista.append(getConfigListEntry(_("Tensiune mărită (cablu lung)"), self._element(lnb, "tensiune_marita"),
					"tensiune_marita"))
			else:
				lista.append(getConfigListEntry(_("Tensiune"), _doarCitit(HdsLnb.textTensiune(lnb["tensiune"])), "fix"))
				lista.append(getConfigListEntry(_("Ton 22 kHz"), _doarCitit(HdsLnb.textTon(lnb["ton"])), "fix"))
			if lnb["editabil_port"]:
				lista.append(getConfigListEntry(_("Port DiSEqC"), self._element(lnb, "comanda"), "port"))
			else:
				lista.append(getConfigListEntry(_("Port DiSEqC"), _doarCitit(HdsLnb.textDiseqc(lnb)), "fix"))
			lista.append(getConfigListEntry(_("Comenzi DiSEqC la 13 V"), self._el13V, "diseqc13V"))
			self._citesteCiorna()
			dupa = HdsLnb.lnbDupaAlegeri(model, self._alegeri, lnb["id"])
			if "satelit" in self._alegeri and HdsLnb.alegeriSatelitFix(model, _nm()):
				dupa["sateliti"] = [int(self._alegeri["satelit"])]
				model = dict(model, lnburi=[dupa])
			lista.append(getConfigListEntry(_("Probă de calcul"), _doarCitit(HdsLnb.probaDeCalcul(dupa, _nm(),
				self._serviciu, model)), "proba"))
			pozitii = HdsLnb.alegeriSatelitFix(model, _nm())
			if pozitii:
				cheie = (lnb["id"], "satelit")
				if cheie not in self._el:
					self._el[cheie] = ConfigSelection(choices=pozitii, default=str(lnb["sateliti"][0]))
				lista.append(getConfigListEntry(_("Satelit (antenă fixă)"), self._el[cheie], "satelit"))
			ocupate = {a["comanda"] for a in self._alegeri["lnb"].values()}
			if self._alegeri["intrari"] or ocupate.intersection(HdsLnb.INTRARI_11):
				if self._pozitii11 is None:
					self._pozitii11 = HdsLnb.satelitiIntrari(self._model, _nm())
				if len(self._pozitii11) > 1:
					for u in HdsLnb.INTRARI_11:
						if u in ocupate and u not in self._alegeri["intrari"]:
							continue
						if u not in self._intrari:
							self._intrari[u] = ConfigSelection(choices=self._pozitii11, default="")
						lista.append(getConfigListEntry(HdsLnb.textPort(u), self._intrari[u], "intrare11"))
		index = self["config"].getCurrentIndex() if self.lista else 0
		# ConfigList calls onSelectionChanged only for two-element rows (ConfigList.py:62-71), so the help
		# key for each row stays next to it, not in the row.
		self._chei = [r[2] for r in lista]
		lista = [(r[0], r[1]) for r in lista]
		self.lista = lista
		self["config"].list = lista
		if self.instance is not None and index:
			self["config"].setCurrentIndex(min(index, len(lista) - 1))
		self._taste()

	def _taste(self):
		faza = HdsLnbAplicare.stare()["faza"]
		if faza != HdsLnbAplicare.LIBER and self._aplicat_aici:
			# in the 3,5 s after the response (RETURN) there is nothing left to return to: red closes the screen, and the program
			# starts by itself, on the module clock.
			self["key_red"].setText(_("Închide") if faza == HdsLnbAplicare.REVENIRE else _("Revin la ce era"))
			self["key_green"].setText("")
			self["key_yellow"].setText("")
			return
		self["key_red"].setText(_("Închide"))
		editabil = bool(self._model and self._model["editabil"])
		self["key_green"].setText(_("Save") if editabil else "")
		copie = self._slot != FARA_TUNER and HdsLnbAplicare.areCopieDeDinainte(self._slot)
		self["key_yellow"].setText(_("Ce era înainte") if copie else "")

	def _cheieCurenta(self):
		index = self["config"].getCurrentIndex()
		chei = getattr(self, "_chei", [])
		return chei[index] if index is not None and 0 <= index < len(chei) else ""

	def _randSchimbat(self):
		self["description"].setText(self._ajutor(self._cheieCurenta()))

	def _ajutor(self, cheie):
		lnb = self._lnbCurent()
		tip = self._el.get((lnb["id"], "tip")) if lnb else None
		ol_c = self._el.get((lnb["id"], "ol_c")) if lnb else None
		if tip is not None and tip.value == HdsLnb.TIP_BANDA_C and ol_c is not None and ol_c.value == "5150_5750" and cheie in ("tip", "ol_c", "tensiune", "ton"):
			return HdsLnb.ajutorCircular()
		if tip is not None and tip.value == HdsLnb.TIP_BANDA_C and ol_c is not None and ol_c.value == "bandstacked" and cheie in ("tip", "ol_c", "tensiune", "ton"):
			return HdsLnb.ajutorBandstacked()
		simplu = bool(self._model and self._model["mod"] == "simple")
		if cheie == "tip":
			el = self._el.get((self._lnbCurent()["id"], "tip"))
			if simplu and el is not None and el.value != HdsLnb.TIP_UNIVERSAL:
				return _("În modul simplu, receptorul lucrează numai cu LNB universal. Dacă alegi alt tip, tunerul "
					"trece în modul avansat, cu aceiași sateliți și același motor. Vezi tot ce se schimbă înainte de salvare.")
			return _("Universal: aproape toate antenele Ku din România. Un oscilator: LNB vechi cu o singură frecvență. "
				"Banda C: antenele mari de bandă C. Personalizat: scrie valorile de pe eticheta LNB-ului.")
		if cheie in ("lofl", "lofh"):
			return _("Frecvența oscilatorului local, scrisă pe LNB, în MHz.")
		if cheie == "prag":
			return _("Peste această frecvență, receptorul folosește oscilatorul de sus și pornește tonul de 22 kHz.")
		if cheie == "tensiune":
			return _("13 V alege polarizarea verticală, 18 V pe cea orizontală. Lasă „după polarizare”, în afară de "
				"cazul în care un comutator cere altceva.")
		if cheie == "ton":
			return _("Tonul de 22 kHz alege banda de sus la LNB-ul universal sau ieșirea unui comutator de 22 kHz.")
		if cheie == "tensiune_marita":
			return _("Ridică puțin tensiunea spre LNB, pentru cabluri lungi. Cât anume, hotărăște placa tunerului.")
		if cheie == "port":
			return HdsLnb.ajutorPort()
		if cheie == "intrare11":
			return HdsLnb.ajutorIntrari()
		if cheie == "diseqc13V":
			return _("Trimite comenzile DiSEqC la 13 V. Unele comutatoare și motoare o cer.")
		if cheie == "proba":
			return _("Ce face receptorul pentru un transponder de pe acest satelit: frecvența intermediară, tensiunea "
				"și tonul.")
		if cheie == "unicable":
			return _("LNB-ul Unicable se configurează din Setări tuner.")
		if cheie in ("antena", "lnb", "fix"):
			return _("Comutatorul, sateliții și motorul se schimbă din Setări tuner.")
		if cheie == "tuner" and len(self._tunere) > 1:
			return _("Alege tunerul cu stânga și dreapta.")
		return ""

	# ------------------------------------------------------------ list keys

	def _ocupat(self):
		return self._aplicat_aici and HdsLnbAplicare.stare()["faza"] != HdsLnbAplicare.LIBER

	def keyLeft(self):
		if self._ocupat():
			return
		ConfigListScreen.keyLeft(self)
		self._dupaTasta()

	def keyRight(self):
		if self._ocupat():
			return
		ConfigListScreen.keyRight(self)
		self._dupaTasta()

	def keyNumberGlobal(self, number):
		if self._ocupat():
			return
		ConfigListScreen.keyNumberGlobal(self, number)
		self._dupaTasta()

	def _dupaTasta(self):
		cheie = self._cheieCurenta()
		if cheie == "tuner" and self._model is not None:
			nou = int(self._elTuner.value)
			if nou != self._slot:
				if self._areSchimbari():
					self._elTuner.value = str(self._slot)
					self["config"].invalidateCurrent()
					self["status"].setText(_("Salvează sau renunță întâi la schimbările de pe tunerul %s.")
						% self._model["litera"])
					return
				self._incarca(nou)
				self._randSchimbat()
			return
		self._construieste()
		self._randSchimbat()
		if self._model is not None and self._model["editabil"]:
			self["status"].setText("")

	# ------------------------------------------------------------ save, preview, apply

	def _nimic(self):
		pass

	def _salveaza(self):
		if self._ocupat() or not self._model:
			return
		if not self._model["editabil"]:
			self["status"].setText(self._model["motiv"])
			return
		self._citesteCiorna()
		if not HdsLnb.areSchimbari(self._model, self._alegeri):
			self["status"].setText(_("Nu ai schimbat nimic."))
			return
		greseala = HdsLnb.valideaza(self._model, self._alegeri)
		if greseala:
			self["status"].setText(greseala)
			return
		ocupat = HdsLnbAplicare.motivOcupat(self.session, eu=self)
		if ocupat:
			self["status"].setText(ocupat)
			return
		plan = HdsLnb.planifica(self._model, self._alegeri, _nm(), self._serviciu)
		self.session.openWithCallback(self._dupaPrevizualizare, HdsLnbPrevizualizare, plan)

	def _ceEraInainte(self):
		if self._ocupat() or self._slot == FARA_TUNER:
			return
		if self._areSchimbari():
			self["status"].setText(_("Salvează sau renunță întâi la schimbările de pe tunerul %s.") % self._model["litera"])
			return
		plan = HdsLnbAplicare.planCeEraInainte(self._slot)
		if plan is None:
			self["status"].setText(_("Nu am setări de dinainte pentru acest tuner."))
			return
		ocupat = HdsLnbAplicare.motivOcupat(self.session, eu=self)
		if ocupat:
			self["status"].setText(ocupat)
			return
		self.session.openWithCallback(self._dupaPrevizualizare, HdsLnbPrevizualizare, plan)

	def _dupaPrevizualizare(self, plan=None):
		if not plan:
			return
		self._aplicat_aici = True
		reusit, motiv = HdsLnbAplicare.aplica(plan, "televizor")
		if not reusit:
			self._aplicat_aici = False
			self["status"].setText(motiv)
			self._reciteste()
			return
		self._aplicareSchimbata()

	def _aplicareSchimbata(self):
		"""module listener: test, countdown, keep, or return."""
		st = HdsLnbAplicare.stare()
		if not self._aplicat_aici:
			# change started from the web page: the tuner shown here may be different from the current one.
			if st["faza"] == HdsLnbAplicare.LIBER and not self._areSchimbari():
				self._reciteste()
			return
		faza = st["faza"]
		if faza == HdsLnbAplicare.PROBA:
			self["status"].setText(HdsLnbAplicare.APLICARE.textProba())
		elif faza == HdsLnbAplicare.CONFIRMARE:
			# the skin message box has room for three rows (skin.xml, HdsMessageBoxBase): at the top the test result and the
			# question, and the countdown stays right on the "No" choice, so it is always visible.
			if self._cutie is None:
				# without MessageBox's timeout: upon expiration, it presses OK by itself on the chosen row (MessageBox.py:103-110);
				# the 60 s clock is the module's, which returns by itself and closes the question here.
				self._da_primul = HdsLnbAplicare.APLICARE.raspunsImplicit()
				text = "%s\n%s" % (HdsLnbAplicare.APLICARE.textProba(), _("Păstrezi noile setări?"))
				self._cutie = self.session.openWithCallback(self._raspuns, HdsLnbIntrebare, text, MessageBox.TYPE_YESNO,
					default=self._da_primul)
			if self._cutie is not None:
				self._cutie.puneAlegeri(self._alegeriIntrebare(st["secunde"]))
			self["status"].setText(HdsLnbAplicare.APLICARE.textProba())
		else:
			cutie = self._cutie
			self._cutie = None
			# it closes only if it is on top (Session.close requires this, mytest.py:361); otherwise, the response
			# to it does nothing, because keep/return have nothing left to do.
			if cutie is not None and self.session.current_dialog is cutie:
				cutie.close(None)
			if faza == HdsLnbAplicare.LIBER:
				self._aplicat_aici = False
				self._reciteste()
			self["status"].setText(st["mesaj"])
		self._taste()

	def _alegeriIntrebare(self, secunde):
		"""the same values as MessageBox (0 = yes, 1 = no, MessageBox.py:40-44 and 115-117), with the text stated in full."""
		da = (_("Da, păstrez noile setări"), 0)
		nu = (_("Nu, revin la ce era (%d s)") % max(0, secunde), 1)
		return [da, nu] if self._da_primul else [nu, da]

	def _raspuns(self, raspuns):
		if raspuns is None:
			return
		self._cutie = None
		rezultat = HdsLnbAplicare.pastreaza() if raspuns else HdsLnbAplicare.revino("om")
		if rezultat is None:
			# the question had remained under another screen (e.g., standby), and in the meantime, the module returned by
			# itself: it says what happened, nothing is kept.
			self["status"].setText(HdsLnbAplicare.stare()["mesaj"])

	def _reciteste(self):
		mesaj = self["status"].getText()
		self._serviciu = HdsLnbAplicare.serviciulCurent()
		self._incarca(self._slot)
		if mesaj and self._model and self._model["editabil"]:
			self["status"].setText(mesaj)
		self._randSchimbat()

	# ------------------------------------------------------------ output

	def _iesire(self):
		if self._ocupat():
			if HdsLnbAplicare.stare()["faza"] == HdsLnbAplicare.REVENIRE:
				# the response is given; the module starts the program by itself in at most 3,5 s, with the screen closed or not.
				self.close()
				return
			# during the test or the question, red and EXIT mean "return to what was".
			HdsLnbAplicare.revino("om")
			return
		if self._areSchimbari():
			self.session.openWithCallback(self._dupaIntrebareIesire, HdsLnbIntrebare, _("Închizi fără să salvezi?"),
				MessageBox.TYPE_YESNO, default=False)
			return
		self.close()

	def _dupaIntrebareIesire(self, raspuns):
		if raspuns:
			self.close()

	def _laInchidere(self):
		HdsLnbAplicare.faraAscultator(self._aplicareSchimbata)
		try:
			self["config"].onSelectionChanged.remove(self._randSchimbat)
		except ValueError:
			pass


def _nm():
	from Components.NimManager import nimmanager
	return nimmanager


class HdsLnbIntrebare(MessageBox):
	"""MessageBox, with the same skin, but without "unknown action ... typo in keymap?" in the log: MessageBox
	subscribes to DirectionActions (MessageBox.py:53-66), and the map also sends key releases (leftUp, rightUp,
	upUp, downUp, keymap.xml), for which it has no function."""

	def __init__(self, session, *argumente, **optiuni):
		MessageBox.__init__(self, session, *argumente, **optiuni)
		self.skinName = "MessageBox"
		actiuni = self.get("actions")
		if actiuni is not None and isinstance(getattr(actiuni, "actions", None), dict):
			for nume in ("leftUp", "rightUp", "upUp", "downUp"):
				actiuni.actions.setdefault(nume, self._nimic)

	def puneAlegeri(self, alegeri):
		"""the choices with their text, in the same order and with the same values as MessageBox; the chosen row remains."""
		self.list = alegeri
		try:
			self["list"].setList(alegeri)
		except Exception:
			pass

	def _nimic(self):
		pass


class _TextDerulat(ScrollLabel):
	"""ScrollLabel that does not pass the scrollbarMode attribute of the skin to the label: ScrollLabel puts all
	attributes on eLabel (ScrollLabel.py:19), and eLabel does not have it, so the log would receive "[Skin] eLabel: attribute
	scrollbarMode ... not applied". The scroll bar is drawn by ScrollLabel anyway."""

	def applySkin(self, desktop, parent):
		if self.skinAttributes is not None:
			self.skinAttributes = [(a, v) for (a, v) in self.skinAttributes if a != "scrollbarMode"]
		return ScrollLabel.applySkin(self, desktop, parent)


class HdsLnbPrevizualizare(Screen):
	""""What changes": the rows for the user, warnings, the reason why it cannot be applied, and at the bottom each
	path from config.Nims.N with the value before and after. Green "Apply" closes with the plan, red/EXIT without."""
	skinName = ["HdsLnbPrevizualizare", "TextBox"]

	SKIN = """
	<screen name="HdsLnbPrevizualizare" position="center,center" size="1100,640" title="Ce se schimbă">
		<widget name="text" position="20,16" size="1060,560" font="Regular;22" />
		<eLabel position="20,598" size="6,30" backgroundColor="#c02020" />
		<widget name="key_red" position="34,592" size="250,40" font="Regular;22" valign="center" />
		<eLabel position="300,598" size="6,30" backgroundColor="#20a020" />
		<widget name="key_green" position="314,592" size="250,40" font="Regular;22" valign="center" />
	</screen>
	"""

	def __init__(self, session, plan):
		self.skin = scaledSkin(self.SKIN)
		Screen.__init__(self, session)
		self.skinName = ["HdsLnbPrevizualizare", "TextBox"]
		self.plan = plan
		self.setTitle(_("Ce era înainte") if plan.get("fel") == "inainte" else _("Ce se schimbă"))
		randuri = []
		if plan.get("oprire"):
			randuri.append(plan["oprire"])
			randuri.append("")
		randuri.extend(plan.get("rezumat") or [])
		if plan.get("avertismente"):
			randuri.append("")
			randuri.extend(plan["avertismente"])
		if not plan.get("oprire"):
			randuri.append("")
			randuri.append(_("După aplicare verific semnalul pe canalul care rulează, apoi te întreb dacă păstrezi "
				"setările. Dacă nu răspunzi în %d de secunde, revin singur la ce era.") % HdsLnbAplicare.SECUNDE_CONFIRMARE)
		detalii = HdsLnb.detalii(plan)
		if detalii:
			randuri.append("")
			randuri.append(_("Detalii"))
			randuri.extend(detalii)
		self["text"] = _TextDerulat("\n".join(randuri))
		self["key_red"] = Label(_("Înapoi"))
		self["key_green"] = Label("" if plan.get("oprire") else _("Aplică"))
		fara = self._nimic
		self["actions"] = ActionMap(["OkCancelActions", "ColorActions", "DirectionActions"], {
			"ok": self._aplica,
			"cancel": self._inapoi,
			"red": self._inapoi,
			"green": self._aplica,
			"yellow": fara,
			"blue": fara,
			"up": self["text"].pageUp,
			"down": self["text"].pageDown,
			"upRepeated": self["text"].pageUp,
			"downRepeated": self["text"].pageDown,
			"left": self["text"].pageUp,
			"right": self["text"].pageDown,
			"leftRepeated": self["text"].pageUp,
			"rightRepeated": self["text"].pageDown,
			"upUp": fara,
			"downUp": fara,
			"leftUp": fara,
			"rightUp": fara,
		}, -1)

	def _nimic(self):
		pass

	def _aplica(self):
		if self.plan.get("oprire"):
			return
		self.close(self.plan)

	def _inapoi(self):
		self.close(None)
