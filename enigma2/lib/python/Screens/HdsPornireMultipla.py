# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsPornireMultipla.py: list of images in the shutdown menu, for
# receivers with bootoptions or kexec installed (SystemInfo["HdsMultiboot"]).
#
# At opening, the screen searches for images installed in memory, on card, on stick, and on HDD (Components/HdsPornireMultipla.py:
# STARTUP_N from the bootoptions partition or, for Vu+ 4K with kexec, from the flash root at /boot, with Recovery as 0 location,
# the kernel and system of each location), on a separate thread so the interface does not hang, and shows them, regardless of
# the booted location, with the currently booted image marked; empty locations do not appear. OK (or GREEN) on an
# image: a short question, then STARTUP written securely and receiver reboot into it. If the receiver asks at reboot (a recording,
# a task) and you answer No, STARTUP is reset. A location that cannot be selected states why on the row, and OK shows the full
# reason. While the screen is open, the list refreshes itself when a disk is inserted or removed. RED closes. Same list and
# same selection in web: flash card from /power (HdsWebControl/alimentare_web.py).
# The note box also has room for the explanation of a failed boot, with enlarged
# letters. On receivers with the manufacturer's loader in STARTUP_RECOVERY (SF8008, Viper 4K V10 and relatives) the
# last row is "Boot into loader": a question, then a single boot into the loader (Components/HdsPornireMultipla.
# pornesteIncarcator); at No on the reboot screen, only STARTUP_ONCE is reset.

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
	stergere = False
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
		self.intern = SystemInfo.get("HdsInstalareInterna", False)
		self.usb = self.intern or SystemInfo.get("HdsPornireStick", False)
		self["key_blue"] = StaticText(_("Instalează") if self.intern else _("Imagini pe stick") if self.usb else "")
		self["lista"] = MenuList([])
		self["nota"] = StaticText(_(P.CAUT))
		self["actions"] = ActionMap(["SetupActions", "ColorActions", "InfoActions", "MenuActions"], {
			"info": lambda: _cautaImagine(self),
			"left": lambda: self["lista"].pageUp(),
			"right": lambda: self["lista"].pageDown(),
			"ok": self.alege,
			"green": self.alege,
			"yellow": self.comutaFaraDisc,
			"blue": self.sterge,
			"menu": self.deschideStick,
			"cancel": self.close,
			"red": self.close,
		}, -2)
		# YELLOW: "Hide locations without disk" setting (AS561, 06.12.2026; Components/HdsPornireMultipla.ascundeFaraDisc),
		# defined here, on the interface thread, before the first list read
		self._faraDisc = callable(getattr(P, "setareAscundeFaraDisc", None))
		if self._faraDisc:
			try:
				P.setareAscundeFaraDisc()
			except Exception as e:
				print("[HdsPornireMultipla] setarea locurilor fara disc: %r" % e)
				self._faraDisc = False
		self.refaLista = False
		self.stare = {"locuri": []}
		self.citire = None      # what the read thread returns while running
		self.semn = None        # disks inserted at the last read
		self.inchis = False
		self.reincearca = 0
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
		"""Reading the list on a thread: mounts and card reads do not keep the interface busy."""
		if self.inchis or self.stergere:
			return
		if self.citire is not None:
			# asked again while the sizes are still measured (a choice was written, the sticks were looked at): once more, right after them
			self.refaLista = self.refaLista or not verifica
			return
		self.citire = citire = {}
		semnVechi = self.semn
		stareVeche = self.stare
		reincearca = self.reincearca
		semnCompatibil = self._semnCompatibil

		def lucreaza():
			inceput = time.time()
			try:
				semn = (getattr(P, "semnLista", None) or P.semnDiscuri)() if semnCompatibil else None
				citire["semn"] = semn
				# A poll checks the signature only. Retry failed scans less often,
				# without delaying a disk change or an explicit refresh.
				if verifica and semn == semnVechi and (not reincearca or time.monotonic() < reincearca):
					citire["neschimbat"] = True
					citire["stare"] = stareVeche
					return
				if P.disponibil():
					stare = P.locuri()
					if hasattr(P, "locuriCuSpatiu"):
						# REP2512J (forum 28717, four images on an Ustym 4K PRO): the sizes take 20 to 30 s after a start; the list is shown before them
						citire["intai"] = dict(stare, locuri=[dict(l) for l in stare["locuri"]])
						P.locuriCuSpatiu(stare)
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
		if self.inchis or self.citire is None:
			return
		if "stare" not in self.citire:
			intai = self.citire.pop("intai", None)
			if intai and intai["locuri"] and not self.stare["locuri"] and not intai.get("eroare"):
				self.stare = intai
				self.arataLista()
			return
		self.ceasFir.stop()
		self.semn = self.citire.get("semn")
		neschimbat = self.citire.get("neschimbat", False)
		self.stare, self.citire = self.citire["stare"], None
		if neschimbat and not self.refaLista:
			return
		incompleta = self.stare.get("eroare") or self.stare.get("indisponibil") or self.stare.get("citire_incompleta")
		self.reincearca = time.monotonic() + 30 if incompleta else 0
		self.arataLista()
		if self.refaLista:
			self.refaLista = False
			self.semn = None
			self.citeste()
			return
		if self._semnCompatibil:
			self.ceasDiscuri.start(2000, False)

	def arataLista(self):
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

	def veziDiscurile(self):
		"""A disk was inserted or removed: the list refreshes so the user does not have to open the screen again."""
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
		# BLUE deletes an inactive slot (FAO1612B); on the other rows it opens the USB images (MBS1612A), which MENU
		# always opens too.
		if l and l.get("stergere") and not self.stergere:
			self["key_blue"].setText(_("Șterge locul"))
		else:
			self["key_blue"].setText(_("Instalează") if getattr(self, "intern", False) else _("Imagini pe stick") if getattr(self, "usb", False) else "")
		buton = P.OPRIRE_SD if l and l.get("fel") == "android-sd" else P.BUTON
		self["key_green"].setText(_(P.PASTREAZA) if l and l.get('pastreaza') else _(buton) if l and l.get("alegere") else "")
		if self._faraDisc:
			self["key_yellow"].setText(_(P.BUTON_ARATA_FARA_DISC) if P.ascundeFaraDisc() else _(P.BUTON_ASCUNDE_FARA_DISC))

	def deschideStick(self):
		if getattr(self, "usb", False) and not self.inchis and not self.stergere:
			if getattr(self, "intern", False):
				self.session.openWithCallback(lambda *_: self.citeste(), HdsPornireStick)
			else:
				self.session.open(HdsPornireStick)

	def sterge(self):
		from Screens.MessageBox import MessageBox
		l = self._ales()
		if self.inchis or self.stergere:
			return
		if not l or not l.get("stergere"):
			self.deschideStick()
			return
		# FAG1612O (AS1033): with an HDD mounted, the same question offers a copy on the HDD before deleting; EXIT cancels
		hdd = callable(getattr(P, "discCopie", None)) and P.discCopie()
		if hdd:
			from Screens.ChoiceBox import ChoiceBox
			self.session.openWithCallback(lambda a: a and self.confirmatStergere(True, l, a[1]), ChoiceBox,
				title=P.intrebareStergere(l), list=[(_(P.STERGE_DOAR), False), (_(P.STERGE_CU_COPIE), True)])
			return
		self.session.openWithCallback(lambda da: self.confirmatStergere(da, l), MessageBox,
			P.intrebareStergere(l), MessageBox.TYPE_YESNO, default=False)

	def confirmatStergere(self, da, l, copie=False):
		if not da or self.inchis or self.stergere:
			return
		self.stergere = True
		self.butoane()
		self["nota"].setText(_(P.COPIEZ) % l["loc"] if copie else _("Șterg imaginea din locul %s...") % l["loc"])
		ok, text = P.stergeLocFundal(l["loc"], l["stergere"], self.dupaStergere, copie=True) if copie else \
			P.stergeLocFundal(l["loc"], l["stergere"], self.dupaStergere)
		if not ok:
			self.dupaStergere(False, text)

	def dupaStergere(self, ok, text):
		if self.inchis:
			return
		self.stergere = False
		self.semn = None
		self.refaLista = self.citire is not None
		self.dupaBa(ok, text)

	def comutaFaraDisc(self):
		"""YELLOW: hide or show locations from disks that are not inserted; the setting is saved and the list refreshes."""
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
		if self.inchis or self.stergere:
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
				if getattr(text, "mutare", None):
					self.dupaAlegere(ok, text, l["loc"], (l.get("date"), l["imagine"]))
					return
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
		# A package update can leave the previous component in memory.
		self.session.openWithCallback(lambda da, loc=l["loc"]: self.confirmat(da, loc, asteptat), MessageBox,
			_(P.INTREBARE) % asteptat[1] if not callable(getattr(P, "intrebare", None)) else
			P.intrebare(l), MessageBox.TYPE_YESNO, default=True)

	def confirmatIncarcator(self, da, date):
		if not da or self.inchis:
			return
		# writing on a thread (Components/HdsPornireMultipla.pornesteIncarcator); an error comes back in dupaIncarcator
		ok, text = P.pornesteIncarcator(self.session, asteptat=date, rezultat=self.dupaIncarcator)
		if not ok:
			self.dupaIncarcator(ok, text)

	def dupaIncarcator(self, ok, text):
		if ok or self.inchis:
			return
		from Screens.MessageBox import MessageBox
		self.session.open(MessageBox, text, MessageBox.TYPE_ERROR, timeout=10)
		self.citeste()

	def dupaAlegere(self, ok, text, loc, asteptat):
		if self.inchis:
			return
		from Screens.MessageBox import MessageBox
		if not ok and getattr(text, "mutare", None):
			self.session.openWithCallback(lambda da: self.confirmat(da, loc, asteptat, text.mutare),
				MessageBox, str(text), MessageBox.TYPE_YESNO, default=False)
		elif ok and text == _(P.PASTRATA):
			self.session.open(MessageBox, text, MessageBox.TYPE_INFO, timeout=5)
			self.citeste()
		else:
			self.dupaIncarcator(ok, text)

	def confirmat(self, da, loc, asteptat=None, mutare=None):
		if not da or self.inchis:
			return
		if loc == "android-sd":
			if not P.opresteAndroidSD(self.session, asteptat):
				self.dupaIncarcator(False, _(P.NEGASIT))
			return
		def gata(ok, text):
			self.dupaAlegere(ok, text, loc, asteptat)
		fundal = getattr(P, "repornesteFundal", None)
		if callable(fundal):
			ok, text = fundal(self.session, loc, asteptat=asteptat, rezultat=gata, mutare=mutare)
		else:
			# Never retry a write or drop the confirmed target for an older API.
			try:
				ok, text = P.reporneste(self.session, loc, asteptat=asteptat, mutare=mutare)
			except (AttributeError, TypeError) as e:
				print("[HdsPornireMultipla] reporneste: %r" % e)
				ok, text = False, _(P.EROARE)
		if not ok:
			gata(ok, text)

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
	"""Vu+ multiboot (Kexec), from the Power menu only on Vu+ 4K booted directly from flash, without multiboot
	(SystemInfo["HdsKexecInstalabil"]). GREEN: fetches the kexec-multiboot-<machine> package from the external feed (if not
	already there), a single prompt, then Components/HdsPornireMultipla.kexecInstaleaza (checks and writing, there)
	and reboot. Same installation in web: kexec card in /power (HdsWebControl/alimentare_web.py)."""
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
		self.ceas.start(300, True)   # text appears before partition writing (a second or two)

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
			# task finished: result remains above the note, list is re-read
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
			alegeri = [(_(self.S.SURSA_ZIP), "zip")]
			if not self.stare.get("intern"):
				alegeri.append((_("Despre pregătirea discului"), "pregatire-externa"))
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
			if self.stare.get("intern") and not self.stare.get("tinte"):
				from Screens.MessageBox import MessageBox
				self.session.open(MessageBox, self.S.nota(self.stare), MessageBox.TYPE_INFO)
				return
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
