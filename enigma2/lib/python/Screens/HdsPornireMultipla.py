# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsPornireMultipla.py: lista imaginilor din meniul de oprire, pentru
# receptoare cu bootoptions sau kexec instalat (SystemInfo["HdsMultiboot"]).
#
# La deschidere ecranul cauta imaginile instalate in memorie, pe card, pe stick si pe HDD (Components/HdsPornireMultipla.py:
# STARTUP_N de pe partitia bootoptions sau, la Vu+ 4K cu kexec, de pe radacina flash de la /boot, cu Recovery ca locul 0,
# nucleul si sistemul fiecarui loc), pe un fir separat, ca interfata sa nu stea, si le arata, oricare ar fi locul pornit,
# cu imaginea pornita acum marcata; locurile goale nu apar. OK (sau VERDE) pe o imagine: o intrebare scurta, apoi
# STARTUP scris sigur si repornirea receptorului in ea. Daca la repornire receptorul intreaba (o inregistrare, o lucrare) si
# raspunzi Nu, STARTUP se pune la loc. Un loc care nu se alege spune de ce pe rand, iar OK arata motivul intreg. Cat ecranul
# e deschis, lista se reface singura cand se pune sau se scoate un disc. ROSU inchide. Aceeasi lista si aceeasi alegere in
# web: cardul flash din /power (HdsWebControl/alimentare_web.py).
# Caseta notei are loc si pentru explicatia pornirii cazute, cu litere marite.
# Pe receptoarele cu incarcatorul producatorului in STARTUP_RECOVERY (SF8008, Viper 4K V10 si inruditele) ultimul rand e
# "Porneste in incarcator": o intrebare, apoi o singura pornire in incarcator (Components/HdsPornireMultipla.
# pornesteIncarcator); la Nu pe ecranul de repornire se pune la loc numai STARTUP_ONCE.

import threading
import time

from .Screen import Screen
from Components.ActionMap import ActionMap
from Components.MenuList import MenuList
from Components.Sources.StaticText import StaticText
from Components import HdsPornireMultipla as P


def _cautaImagine(ecran):
	"""Find in the current list without changing the boot target or losing row IDs."""
	from Screens.VirtualKeyBoard import VirtualKeyBoard
	from Screens.ChoiceBox import ChoiceBox
	from Screens.MessageBox import MessageBox

	def selecteaza(ales):
		if ales:
			for i, rand in enumerate(ecran["lista"].list):
				if rand[1] is ales[1]:
					ecran["lista"].moveToIndex(i)
					return

	def cauta(text):
		q = (text or "").strip().casefold()
		if not q:
			return
		rows = ecran["lista"].list
		found = [r for r in rows if str(r[1]["loc"]) == q]
		if not found:
			found = [r for r in rows if q in r[1].get("imagine", "").casefold()]
		if len(found) == 1:
			selecteaza(found[0])
		elif found:
			ecran.session.openWithCallback(selecteaza, ChoiceBox, title=text, list=found)
		else:
			ecran.session.open(MessageBox, _("Nu am găsit imaginea."), MessageBox.TYPE_INFO, timeout=4)

	ecran.session.openWithCallback(cauta, VirtualKeyBoard, title=_("Caută după nume sau numărul locului"), text="")


class HdsPornireMultipla(Screen):
	skin = """
	<screen name="HdsPornireMultipla" resolution="1920,1080" position="72,40" size="1240,1000" backgroundColor="hdsPanelDialog" flags="wfNoBorder" title="Repornește în altă imagine">
		<panel name="HdsCadru1240" />
		<widget name="lista" position="32,104" size="1176,536" itemHeight="56" font="HdsRegular;32" foregroundColor="hdsText" backgroundColor="hdsPanelDialog" backgroundColorSelected="hdsBrand" foregroundColorSelected="white" transparent="1" scrollbarMode="showOnDemand" textOffset="16,0" zPosition="2" />
		<eLabel position="32,652" size="1176,1" backgroundColor="hdsDivider" zPosition="1" />
		<widget source="nota" render="Label" position="32,664" size="1176,252" font="HdsRegular;26" foregroundColor="hdsLabel" backgroundColor="hdsPanelDialog" transparent="1" halign="left" valign="top" zPosition="1" />
	</screen>
	"""

	def __init__(self, session):
		Screen.__init__(self, session)
		self.skinName = ["HdsPornireMultipla"]
		self.setTitle(_(P.TITLU))
		self["key_red"] = StaticText(_("Close"))
		self["key_green"] = StaticText("")
		self["key_yellow"] = StaticText("")
		from Components.SystemInfo import SystemInfo
		self.usb = SystemInfo.get("HdsPornireStick", False)
		self["key_blue"] = StaticText(_("Imagini pe stick") if self.usb else "")
		self["lista"] = MenuList([])
		self["nota"] = StaticText(_(P.CAUT))
		self["actions"] = ActionMap(["SetupActions", "ColorActions", "InfoActions"], {
			"info": lambda: _cautaImagine(self),
			"left": lambda: self["lista"].pageUp(),
			"right": lambda: self["lista"].pageDown(),
			"ok": self.alege,
			"green": self.alege,
			"yellow": self.comutaFaraDisc,
			"blue": lambda: self.usb and self.session.open(HdsPornireStick),
			"cancel": self.close,
			"red": self.close,
		}, -2)
		# GALBEN: setarea "Ascunde locurile fara disc" (AS561, 06.12.2026; Components/HdsPornireMultipla.ascundeFaraDisc),
		# definita aici, pe firul interfetei, inainte de prima citire a listei
		self._faraDisc = callable(getattr(P, "setareAscundeFaraDisc", None))
		if self._faraDisc:
			try:
				P.setareAscundeFaraDisc()
			except Exception as e:
				print("[HdsPornireMultipla] setarea locurilor fara disc: %r" % e)
				self._faraDisc = False
		self.refaLista = False
		self.stare = {"locuri": []}
		self.citire = None      # ce intoarce firul citirii cat merge
		self.semn = None        # discurile puse la ultima citire
		self.inchis = False
		self._semnCompatibil = callable(getattr(P, "semnDiscuri", None))
		self["lista"].onSelectionChanged.append(self.butoane)
		from enigma import eTimer
		self.ceas = eTimer()
		self.ceas.callback.append(self.citeste)
		self.ceasFir = eTimer()
		self.ceasFir.callback.append(self.veziFirul)
		self.ceasDiscuri = eTimer()
		self.ceasDiscuri.callback.append(self.veziDiscurile)
		self.onClose.append(self.opresteCeasurile)
		self.ceas.start(50, True)

	def opresteCeasurile(self):
		self.inchis = True
		self.citire = None
		self.ceas.stop()
		self.ceasFir.stop()
		self.ceasDiscuri.stop()

	def citeste(self, verifica=False):
		"""Citirea listei pe un fir: mounturile si citirile de pe card nu tin interfata pe loc."""
		if self.inchis or self.citire is not None:
			return
		self.citire = citire = {}
		semnVechi = self.semn
		stareVeche = self.stare
		semnCompatibil = self._semnCompatibil

		def lucreaza():
			inceput = time.time()
			try:
				semn = (getattr(P, "semnLista", None) or P.semnDiscuri)() if semnCompatibil else None
				citire["semn"] = semn
				if verifica and semn == semnVechi and not stareVeche.get("eroare") and not stareVeche.get("indisponibil"):
					citire["neschimbat"] = True
					stare = stareVeche
				elif P.disponibil():
					stare = P.locuri()
				else:
					stare = {"locuri": [], "indisponibil": True}
			except Exception as e:
				print("[HdsPornireMultipla] %s" % type(e).__name__)
				stare = {"locuri": [], "eroare": True, "verificare_esuata": True}
			print("[HdsPornireMultipla] lista: %d locuri in %d ms" % (len(stare["locuri"]), (time.time() - inceput) * 1000))
			citire["stare"] = stare

		fir = threading.Thread(target=lucreaza, name="HdsPornireMultipla")
		fir.daemon = True
		try:
			fir.start()
		except RuntimeError:
			citire["stare"] = {"locuri": [], "eroare": True, "verificare_esuata": True}
		self.ceasFir.start(100, False)

	def veziFirul(self):
		if self.inchis or self.citire is None or "stare" not in self.citire:
			return
		self.ceasFir.stop()
		self.semn = self.citire.get("semn")
		neschimbat = self.citire.get("neschimbat", False)
		self.stare, self.citire = self.citire["stare"], None
		if neschimbat:
			return
		title = (_(P.BA_BUTON) if self.stare.get("schema") == getattr(P, "FEL_BA", None) and
			self.stare.get("schema") else _(P.TITLU))
		ales = self._ales()
		randuri = [(text, l) for text, l in zip(P.randuri(self.stare), self.stare["locuri"])]
		if self.stare.get("incarcator"):
			randuri.append((self.stare["incarcator"]["imagine"], self.stare["incarcator"]))
		self["lista"].setList(randuri)
		self.setTitle(title + ("  ·  " + _("INFO: caută") if len(randuri) > 9 else ""))
		if ales:
			for i, (_text, l) in enumerate(randuri):
				if l["loc"] == ales["loc"]:
					self["lista"].moveToIndex(i)
					break
		if self._semnCompatibil and not self.stare.get("indisponibil") and not self.stare.get("verificare_esuata"):
			self["nota"].setText(P.nota(self.stare))
		else:
			nota = P.nota(self.stare)
			if self.stare.get("indisponibil"):
				nota = _("Pornirea multiplă nu este disponibilă acum.")
			elif self.stare.get("verificare_esuata"):
				nota = _("Nu am putut verifica pornirea multiplă. Nu se poate alege altă imagine acum.")
			if not self._semnCompatibil:
				nota = _("Ecranul și componenta pornirii multiple nu au aceeași versiune. Lista se poate citi, dar schimbarea discurilor nu se urmărește automat.") + "\n\n" + nota
			self["nota"].setText(nota)
		self.butoane()
		if self.refaLista:
			self.refaLista = False
			self.semn = None
			self.citeste()
			return
		if self._semnCompatibil:
			self.ceasDiscuri.start(2000, False)

	def veziDiscurile(self):
		"""S-a pus sau s-a scos un disc: lista se reface, ca omul sa nu aiba de deschis ecranul din nou."""
		if self._semnCompatibil:
			self.citeste(verifica=True)

	def _ales(self):
		rand = self["lista"].getCurrent()
		return rand[1] if rand else None

	def butoane(self):
		l = self._ales()
		if l and l.get("pregatire"):
			self["key_green"].setText(_(P.BA_BUTON))
			return
		self["key_green"].setText(_(P.PASTREAZA) if l and l.get('pastreaza') else _(P.BUTON) if l and l.get("alegere") else "")
		if self._faraDisc:
			self["key_yellow"].setText(_(P.BUTON_ARATA_FARA_DISC) if P.ascundeFaraDisc() else _(P.BUTON_ASCUNDE_FARA_DISC))

	def comutaFaraDisc(self):
		"""GALBEN: ascunde sau arata din nou locurile de pe discurile care nu sunt puse; setarea se salveaza si lista se reface."""
		if self.inchis or not self._faraDisc:
			return
		P.schimbaAscundeFaraDisc(not P.ascundeFaraDisc())
		self.butoane()
		self.semn = None
		if self.citire is not None:
			self.refaLista = True
		else:
			self.citeste()

	def alege(self):
		from Screens.MessageBox import MessageBox
		if self.inchis:
			return
		l = self._ales()
		if not l:
			return
		if l.get("fel") == getattr(P, "FEL_BA", None):
			if not l.get("pregatire"):
				self.session.open(MessageBox, P.textRefuz(l), MessageBox.TYPE_ERROR, timeout=10)
				return
			asteptat = (l.get("date"), l["imagine"])
			self.session.openWithCallback(lambda da: self.confirmatBa(da, l["loc"], asteptat), MessageBox,
				_(P.BA_INTREBARE) % l["imagine"], MessageBox.TYPE_YESNO, default=False)
			return
		if l.get("acum"):
			if l.get('pastreaza'):
				ok, text = P.reporneste(self.session, l['loc'], asteptat=(l.get('date'), l['imagine']))
				self.session.open(MessageBox, text, MessageBox.TYPE_INFO if ok else MessageBox.TYPE_ERROR, timeout=5)
				self.citeste()
				return
			self.session.open(MessageBox, _(P.DEJA), MessageBox.TYPE_INFO, timeout=5)
			return
		if not l.get("alegere"):
			self.session.open(MessageBox, P.textRefuz(l), MessageBox.TYPE_ERROR, timeout=10)
			return
		if l.get("fel") == "incarcator":
			date = l.get("date")
			self.session.openWithCallback(lambda da: self.confirmatIncarcator(da, date), MessageBox,
				_(P.INTREBARE_INCARCATOR), MessageBox.TYPE_YESNO, default=True)
			return
		asteptat = (l.get("date"), l["imagine"])
		self.session.openWithCallback(lambda da, loc=l["loc"]: self.confirmat(da, loc, asteptat), MessageBox,
			P.intrebare(l), MessageBox.TYPE_YESNO, default=True)

	def confirmatIncarcator(self, da, date):
		if not da or self.inchis:
			return
		# scrierea pe un fir (Components/HdsPornireMultipla.pornesteIncarcator); o greseala vine inapoi in dupaIncarcator
		ok, text = P.pornesteIncarcator(self.session, asteptat=date, rezultat=self.dupaIncarcator)
		if not ok:
			self.dupaIncarcator(ok, text)

	def dupaIncarcator(self, ok, text):
		if ok or self.inchis:
			return
		from Screens.MessageBox import MessageBox
		self.session.open(MessageBox, text, MessageBox.TYPE_ERROR, timeout=10)
		self.citeste()

	def confirmat(self, da, loc, asteptat=None):
		if not da or self.inchis:
			return
		ok, text = P.repornesteFundal(self.session, loc, asteptat=asteptat, rezultat=self.dupaIncarcator)
		if not ok:
			from Screens.MessageBox import MessageBox
			self.session.open(MessageBox, text, MessageBox.TYPE_ERROR, timeout=10)
			self.citeste()

	def confirmatBa(self, da, loc, asteptat):
		if not da or self.inchis:
			return
		ok, text = P.baPregatesteFundal(loc, asteptat=asteptat, rezultat=self.dupaBa)
		if not ok:
			self.dupaBa(ok, text)

	def dupaBa(self, ok, text):
		if self.inchis:
			return
		from Screens.MessageBox import MessageBox
		self.session.open(MessageBox, text, MessageBox.TYPE_INFO if ok else MessageBox.TYPE_ERROR, timeout=10)
		self.citeste()


class HdsKexecInstalare(Screen):
	"""Pornire multipla Vu+ (Kexec), din meniul Putere numai pe Vu+ 4K pornit direct din flash, fara pornire multipla
	(SystemInfo["HdsKexecInstalabil"]). VERDE: aduce pachetul kexec-multiboot-<masina> din feedul extern (daca nu e deja),
	o singura intrebare, apoi Components/HdsPornireMultipla.kexecInstaleaza (verificarile si scrierea, acolo) si
	repornirea. Aceeasi instalare in web: cardul kexec din /power (HdsWebControl/alimentare_web.py)."""
	skin = """
	<screen name="HdsKexecInstalare" resolution="1920,1080" position="center,center" size="1240,560" title="Pornire multiplă Vu+ (Kexec)">
		<widget source="nota" render="Label" position="30,25" size="1180,450" font="Regular;28" halign="left" valign="top" />
		<widget source="key_red" render="Label" position="30,505" size="260,40" zPosition="1" font="Regular;22" halign="center" valign="center" backgroundColor="#9f1313" transparent="0" />
		<widget source="key_green" render="Label" position="310,505" size="260,40" zPosition="1" font="Regular;22" halign="center" valign="center" backgroundColor="#1f771f" transparent="0" />
		<widget source="key_yellow" render="Label" position="590,505" size="350,40" zPosition="1" font="Regular;22" halign="center" valign="center" backgroundColor="#b08b00" transparent="0" />
	</screen>
	"""

	def __init__(self, session):
		Screen.__init__(self, session)
		self.setTitle(_(P.KEXEC_TITLU))
		self["key_red"] = StaticText(_("Close"))
		self["key_green"] = StaticText("")
		self["key_yellow"] = StaticText("")
		self["nota"] = StaticText("")
		self["actions"] = ActionMap(["SetupActions", "ColorActions"], {
			"ok": self.instaleaza,
			"green": self.instaleaza,
			"yellow": self.scoate,
			"cancel": self.inchide,
			"red": self.inchide,
		}, -2)
		self.lucreaza = False
		self.scoatere = False
		self.arata()

	def arata(self):
		st = P.kexecStare()
		self.stare = st
		self["key_yellow"].setText(_(P.KEXEC_SCOATE) if st.get("actualizare") and st.get("dezinstalabil") else "")
		if st["instalabil"] or st.get('actualizare') and st['aratat']:
			self["nota"].setText(_(P.KEXEC_ACT_DESPRE if st.get('actualizare') else P.KEXEC_DESPRE))
			self["key_green"].setText(_(P.KEXEC_ACTUALIZARE if st.get('actualizare') else P.KEXEC_BUTON))
		elif st.get("dezinstalabil"):
			self["nota"].setText(_(P.KEXEC_SCOATE_INTREBARE))
			self["key_green"].setText(_(P.KEXEC_SCOATE))
		else:
			self["nota"].setText(_(st["motiv"]))
			self["key_green"].setText("")

	def inchide(self):
		if not self.lucreaza:
			self.close()

	def instaleaza(self):
		from Screens.MessageBox import MessageBox
		if self.stare.get("dezinstalabil") and not self.stare.get("actualizare"):
			self.scoate()
			return
		self.scoatere = False
		if self.lucreaza or not (self.stare.get("instalabil") or self.stare.get('actualizare') and self.stare['aratat']):
			return
		intrebare = _(P.KEXEC_ACT_INTREBARE) if self.stare.get('actualizare') else _(P.KEXEC_INTREBARE)
		self.session.openWithCallback(self.confirmat, MessageBox, intrebare, MessageBox.TYPE_YESNO,
			default=False)

	def scoate(self):
		from Screens.MessageBox import MessageBox
		if self.lucreaza or not self.stare.get("dezinstalabil"):
			return
		self.scoatere = True
		self.session.openWithCallback(self.confirmat, MessageBox, _(P.KEXEC_SCOATE_INTREBARE), MessageBox.TYPE_YESNO, default=False)

	def confirmat(self, da):
		if not da:
			return
		self.lucreaza = True
		self["key_green"].setText("")
		self["key_yellow"].setText("")
		if getattr(self,"scoatere",self.stare.get("dezinstalabil",False) and not self.stare.get("actualizare")):
			self.scrie()
			return
		if P.kexecStare()["fisiere"]:
			self.scrie()
			return
		self["nota"].setText(_(P.KEXEC_DESCARC))
		from Components.Console import Console
		self.consola = Console()
		self.consola.ePopen(P.kexecComandaPachet(self.stare["masina"]), self.descarcat)

	def descarcat(self, rezultat, cod, *_a):
		print("[HdsKexecInstalare] opkg: %r" % (cod,))
		if not P.kexecStare()["fisiere"]:
			self.lucreaza = False
			self.arata()
			self["nota"].setText(_(P.KEXEC_FARA_MANIFEST if self.stare.get('actualizare') else P.KEXEC_FARA_PACHET))
			return
		self.scrie()

	def scrie(self):
		self["nota"].setText(_(P.KEXEC_SCRIU))
		from enigma import eTimer
		self.ceas = eTimer()
		self.ceas.callback.append(self.scrieAcum)
		self.ceas.start(300, True)   # textul apare inainte de scrierea partitiei (o secunda sau doua)

	def scrieAcum(self):
		if self.stare.get('actualizare') and not getattr(self,'scoatere',False):
			from twisted.internet.threads import deferToThread
			deferToThread(P.kexecActualizeaza).addCallbacks(self.actualizat,
				lambda _f: self.actualizat((False, _(P.KEXEC_EROARE))))
			return
		ok, text = P.kexecDezinstaleaza() if getattr(self,"scoatere",self.stare.get("dezinstalabil",False) and not self.stare.get("actualizare")) else P.kexecInstaleaza()
		self["nota"].setText(text)
		if not ok:
			self.lucreaza = False
			return
		if getattr(self,"scoatere",self.stare.get("dezinstalabil",False) and not self.stare.get("actualizare")):
			self.lucreaza = False
			self["key_green"].setText("")
			self.stare = {}
			return
		from Screens.Standby import TryQuitMainloop
		self.session.open(TryQuitMainloop, 2)

	def actualizat(self, rezultat):
		self.lucreaza = False
		self['nota'].setText(rezultat[1])


class HdsPornireStick(Screen):
	"""USB image manager. Each board supplies its own installer and boot policy.
	INFO finds an image, arrows page through the list and OK acts on the selected row."""
	skin = """
	<screen name="HdsPornireStick" resolution="1920,1080" position="72,40" size="1240,1000" backgroundColor="hdsPanelDialog" flags="wfNoBorder" title="Imagini pe stick">
		<panel name="HdsCadru1240" />
		<widget name="lista" position="32,104" size="1176,560" itemHeight="56" font="HdsRegular;30" foregroundColor="hdsText" backgroundColor="hdsPanelDialog" backgroundColorSelected="hdsBrand" foregroundColorSelected="white" transparent="1" scrollbarMode="showOnDemand" textOffset="16,0" zPosition="2" />
		<eLabel position="32,676" size="1176,1" backgroundColor="hdsDivider" zPosition="1" />
		<widget source="nota" render="Label" position="32,688" size="1176,228" font="HdsRegular;26" foregroundColor="hdsLabel" backgroundColor="hdsPanelDialog" transparent="1" halign="left" valign="top" zPosition="1" />
	</screen>
	"""

	def __init__(self, session):
		Screen.__init__(self, session)
		from Components.HdsPornireStick import modulPentruModel
		S = modulPentruModel()
		self.S = S
		self.skinName = ["HdsPornireStick"]
		self.setTitle(_(S.TITLU))
		self["key_red"] = StaticText(_("Close"))
		self["key_green"] = StaticText("")
		self["key_yellow"] = StaticText("")
		self["key_blue"] = StaticText("")
		self["key_menu"] = StaticText(_("Mai mult"))
		self["lista"] = MenuList([])
		self["nota"] = StaticText(_(S.CAUT))
		self["actions"] = ActionMap(["SetupActions", "ColorActions", "MenuActions", "InfoActions"], {
			"info": lambda: _cautaImagine(self),
			"left": lambda: self["lista"].pageUp(),
			"right": lambda: self["lista"].pageDown(),
			"ok": lambda: self.porneste(False),
			"green": lambda: self.porneste(False),
			"yellow": lambda: self.porneste(True),
			"blue": self.sterge,
			"menu": self.meniu,
			"cancel": self.close,
			"red": self.close,
		}, -2)
		self.stare = {"locuri": []}
		self.citire = None
		self.inchis = False
		self.lucram = False
		self.rezultat = ""
		self["lista"].onSelectionChanged.append(self.butoane)
		from enigma import eTimer
		self.ceas = eTimer()
		self.ceas.callback.append(self.veziFirul)
		self.onClose.append(self.opreste)
		if self.S.stareLucrare()["lucreaza"]:
			self.lucram = True
			self.ceas.start(500, False)
		else:
			self.citeste()

	def opreste(self):
		self.inchis = True
		self.ceas.stop()

	def citeste(self):
		if self.inchis or self.citire is not None:
			return
		self.citire = citire = {}

		def lucreaza():
			try:
				stare = vars(self.S).get("descopera", self.S.locuri)()
				citire["stare"] = self.S.listaTV(stare) if stare.get("o_data_numai") else stare
			except Exception as e:
				print("[HdsPornireStick] %r" % (e,))
				citire["stare"] = {"locuri": [], "eroare": True}
		fir = threading.Thread(target=lucreaza, name="HdsPornireStick")
		fir.daemon = True
		fir.start()
		self.ceas.start(300, False)

	def veziFirul(self):
		if self.inchis:
			return
		l = self.S.stareLucrare()
		if l["lucreaza"]:
			self.lucram = True
			self["nota"].setText(l["text"])
			return
		if self.lucram:
			# lucrarea s-a terminat: rezultatul ramane deasupra notei, lista se reciteste
			self.lucram = False
			self.rezultat = l["text"]
			self.citire = None
			self.citeste()
			return
		if self.citire is None or "stare" not in self.citire:
			return
		self.stare, self.citire = self.citire["stare"], None
		self.ceas.stop()
		ales = self._ales()
		randuri = list(zip(self.S.randuri(self.stare), self.stare["locuri"]))
		self["lista"].setList(randuri)
		self.setTitle(_(self.S.TITLU) + ("  ·  " + _("INFO: caută") if len(randuri) > 10 else ""))
		if l.get("ok") and getattr(self, "locNou", ""):
			ales = next((x for _t, x in randuri if x["loc"] == self.locNou), ales)
		self.locNou = ""
		if ales:
			for i, (_t, x) in enumerate(randuri):
				if x["loc"] == ales["loc"]:
					self["lista"].moveToIndex(i)
		nota = self.S.nota(self.stare)
		self["nota"].setText((self.rezultat + "\n" + nota) if self.rezultat else nota)
		self.rezultat = ""
		self.butoane()

	def _ales(self):
		r = self["lista"].getCurrent()
		return r[1] if r else None

	def butoane(self):
		l = self._ales() or {}
		if l.get("zip"):
			self["key_green"].setText(_("Instalează"))
			self["key_yellow"].setText("")
			self["key_blue"].setText("")
			return
		de_acum = l.get("porneste") or (l.get("acum") and not l.get("implicit") and self.stare.get("stick"))
		self["key_green"].setText(_("Pornește o singură dată") if de_acum and self.stare.get("o_data_numai") else _("Setează ca implicită") if de_acum else "")
		self["key_yellow"].setText(_("Pornește o singură dată") if l.get("porneste") and not self.stare.get("o_data_numai") else "")
		self["key_blue"].setText(_("Șterge locul") if l.get("sterge") else "")

	def porneste(self, o_data):
		from Screens.MessageBox import MessageBox
		l = self._ales()
		if not l or self.lucram:
			return
		if l.get("zip"):
			self.cuSetari({"fel":"zip", "cale":l["zip"]})
			return
		if l.get("acum") and (o_data or l.get("implicit")):
			self.session.open(MessageBox, _(self.S.DEJA), MessageBox.TYPE_INFO, timeout=5)
			return
		if not l.get("acum") and not l.get("porneste"):
			self.session.open(MessageBox, _(self.S.NU_PORNESTE) % l["loc"], MessageBox.TYPE_ERROR, timeout=8)
			return
		o_data = o_data or bool(self.stare.get("o_data_numai"))
		answers = None
		if not o_data and l.get("porneste") and l["loc"] != self.S.FLASH:
			answers = [(_("Yes"), True), (_("No"), False), (_("Pornește o singură dată"), "odata")]
		self.session.openWithCallback(lambda da: self._confirma(da, l, o_data or da == "odata"),
			MessageBox, self.S.intrebare(l, o_data), MessageBox.TYPE_YESNO, default=False, list=answers)

	def _confirma(self, da, l, o_data):
		if not da or self.lucram:
			return
		from Screens.MessageBox import MessageBox
		extra = {}
		if self.stare.get("o_data_numai"):
			if self.stare.get("stick"):
				extra["uuid"] = self.stare["stick"]["uuid"]
		else:
			extra["identitate"] = l["identitate"]
		ok, text = self.S.reporneste(self.session, l["loc"], o_data, dupa_ms=2500, **extra)
		self.session.open(MessageBox, text, MessageBox.TYPE_INFO if ok else MessageBox.TYPE_ERROR, timeout=3 if ok else 8)
		if not ok or l.get("acum"):
			self.citeste()

	def sterge(self):
		l = self._ales()
		if not l or not l.get("sterge") or self.lucram:
			return
		loc = l["loc"]
		extra = {"uuid": self.stare["stick"]["uuid"]} if self.stare.get("o_data_numai") else {}
		self._lucreaza("sterge", lambda: self.S.stergeLoc(loc, **extra))

	def _lucreaza(self, ce, functie):
		from Screens.MessageBox import MessageBox
		ok, text = self.S.pornesteLucrare(ce, functie)
		if not ok:
			self.session.open(MessageBox, text, MessageBox.TYPE_ERROR, timeout=5)
			return
		self.lucram = True
		self["nota"].setText(text)
		self.ceas.start(500, False)

	def meniu(self):
		if self.lucram:
			return
		from Screens.ChoiceBox import ChoiceBox
		alegeri = []
		if self.stare.get("bootoptions"):
			alegeri = [(_(self.S.SURSA_ZIP), "zip"), (_("Despre pregătirea discului"), "pregatire-externa")]
		if len(self.stare.get("locuri", [])) > 1:
			alegeri.append((_("Caută după nume sau numărul locului"), "cauta"))
		if self.stare.get("o_data_numai"):
			alegeri.append((_(self.S.OPTIUNE) + ": " + (_("Yes") if self.stare.get("activat") else _("No")), "activare"))
		if self.stare.get("stick"):
			alegeri += [(_(self.S.SURSA_FEED), "feed"), (_(self.S.SURSA_ZIP), "zip"), (_(self.S.SURSA_ADRESA), "adresa")]
		for d in self.stare.get("discuri", []):
			alegeri.append(("%s %s (%s, %s)" % (_("Pregătește stickul"), d["disc"], d["nume"] or "USB",
				self.S._marimeText(d["marime"])), "pregateste:" + d["disc"]))
		row = self._ales() or {}
		if row.get("sterge"):
			alegeri.append((_("Șterge locul"), "sterge"))
		if not alegeri:
			from Screens.MessageBox import MessageBox
			self.session.open(MessageBox, _(self.S.NICIUN_DISC), MessageBox.TYPE_INFO, timeout=5)
			return
		title = _(self.S.TITLU) if self.stare.get("bootoptions") or self.stare.get("o_data_numai") else _("Pune o imagine nouă / Pregătește stickul")
		self.session.openWithCallback(self.meniuAles, ChoiceBox, title=title, list=alegeri)

	def meniuAles(self, ales):
		if not ales:
			return
		from Screens.MessageBox import MessageBox
		from Screens.ChoiceBox import ChoiceBox
		ce = ales[1]
		if ce == "sterge":
			self.sterge()
			return
		if ce == "cauta":
			_cautaImagine(self)
			return
		if ce == "pregatire-externa":
			self.session.open(MessageBox, _(self.S.PREGATIRE), MessageBox.TYPE_INFO)
			return
		if ce == "activare":
			def salveazaActivarea(alegere):
				if alegere:
					self.S.seteaza(alegere[1])
					self.citeste()
			self.session.openWithCallback(salveazaActivarea, ChoiceBox, title=_(self.S.OPTIUNE),
				list=[(_("No"), "nu"), (_("Yes"), "da")])
			return
		if ce.startswith("pregateste:"):
			disc = ce.split(":", 1)[1]
			d = [x for x in self.stare.get("discuri", []) if x["disc"] == disc]
			if not d:
				return
			text = _(self.S.INTREBARE_PREGATIRE) % {"disc": ("%s %s" % (disc, d[0]["nume"])).strip(),
				"marime": self.S._marimeText(d[0]["marime"])}
			self.session.openWithCallback(lambda da: da and self._lucreaza("pregateste",
				lambda: self.S.pregatesteStick(disc)), MessageBox, text, MessageBox.TYPE_YESNO, default=False)
		elif ce == "feed":
			self.cuSetari({"fel": "feed"})
		elif ce == "zip":
			zipuri = self.S.zipuri()
			if not zipuri:
				self.session.open(MessageBox, _(self.S.NICIUN_ZIP), MessageBox.TYPE_INFO, timeout=6)
				return
			self.session.openWithCallback(lambda a: a and self.cuSetari({"fel": "zip", "cale": a[1]}), ChoiceBox,
				title=_(self.S.SURSA_ZIP), list=[("%s (%s)" % (z["nume"], z["marime"]), z["cale"]) for z in zipuri])
		elif ce == "adresa":
			from Screens.VirtualKeyBoard import VirtualKeyBoard
			self.session.openWithCallback(lambda a: a and self.cuSetari({"fel": "adresa", "adresa": a.strip()}),
				VirtualKeyBoard, title=_(self.S.SURSA_ADRESA), text="https://")

	def cuSetari(self, sursa):
		from Screens.ChoiceBox import ChoiceBox
		if self.stare.get("o_data_numai"):
			self.locNou = self.stare["liber"]
			sursa["uuid"] = self.stare["stick"]["uuid"]
			self._lucreaza("instaleaza", lambda: self.S.instaleaza(sursa, "", False))
			return
		if self.stare.get("bootoptions"):
			def tintaAleasa(alegere):
				if alegere:
					tinta = {k: alegere[1][k] for k in ("loc", "disc", "identitate")}
					cerere = dict(sursa, tinta=tinta, intentia=self.S.INTENTIE)
					self._lucreaza("instaleaza", lambda: self.S.instaleaza(cerere, tinta["loc"], False))
			self.session.openWithCallback(tintaAleasa, ChoiceBox, title=_(self.S.ALEGE),
				list=[(t["nume"], t) for t in self.stare.get("tinte", [])])
			return
		def instaleaza(alegere):
			if alegere:
				self.locNou = self.stare.get("liber", "")
				self._lucreaza("instaleaza", lambda: self.S.instaleaza(sursa, "", alegere[1]))
		self.session.openWithCallback(instaleaza, ChoiceBox, title=_(self.S.TITLU),
			list=[(_(self.S.CU_SETARI), True), (_(self.S.FARA_SETARI), False)])
