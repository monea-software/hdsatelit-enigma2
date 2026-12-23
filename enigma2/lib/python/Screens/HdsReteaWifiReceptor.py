# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Meniu > Retea & Internet > Reteaua Wi-Fi a receptorului (HSP1512A, 0.8.2): Da/Nu, numele si parola mari, codul QR
de conectare la Wi-Fi; dupa conectare telefonul deschide singur afisajul. Pereche web: /receiver-wifi
(HdsWebControl/retea_wifi_web.py). Lucrul il face Components/HdsReteaWifiReceptor.py pe firul lui."""
from Screens.Screen import Screen
from Components.ActionMap import ActionMap
from Components.Label import Label
from Components.QRCode import QRCode
from Components import HdsReteaWifiReceptor as R
from enigma import eTimer


class HdsReteaWifiReceptor(Screen):
	skin = """<screen name="HdsReteaWifiReceptor" resolution="1280,720" position="center,center" size="1200,660" title="Rețeaua Wi-Fi a receptorului">
	<widget name="stare" position="30,18" size="760,72" font="Regular;25" />
	<widget name="et_nume" position="30,96" size="760,34" font="Regular;24" />
	<widget name="nume" position="30,130" size="760,66" font="Regular;52" />
	<widget name="et_parola" position="30,206" size="760,34" font="Regular;24" />
	<widget name="parola" position="30,240" size="760,66" font="Regular;52" />
	<widget name="pasi" position="30,320" size="760,226" font="Regular;23" />
	<widget name="qr" position="830,96" size="340,340" />
	<widget name="internet" position="830,446" size="340,100" font="Regular;21" />
	<widget name="bara_red" position="30,630" size="240,5" backgroundColor="#00c81e1e" zPosition="1" />
	<widget name="bara_green" position="290,630" size="240,5" backgroundColor="#0016a34a" zPosition="1" />
	<widget name="bara_yellow" position="550,630" size="240,5" backgroundColor="#00e0b000" zPosition="1" />
	<widget name="bara_blue" position="810,630" size="350,5" backgroundColor="#002060d0" zPosition="1" />
	<widget name="key_red" position="30,580" size="250,50" font="Regular;24" />
	<widget name="key_green" position="290,580" size="250,50" font="Regular;24" />
	<widget name="key_yellow" position="550,580" size="250,50" font="Regular;24" />
	<widget name="key_blue" position="810,580" size="360,50" font="Regular;24" />
	</screen>"""

	def __init__(self, session):
		Screen.__init__(self, session)
		self.setTitle(_("Rețeaua Wi-Fi a receptorului"))
		self.deschis = True
		for nume in ("stare", "nume", "parola", "pasi", "internet", "key_green", "key_yellow", "key_blue"):
			self[nume] = Label("")
		self["et_nume"] = Label(_("Numele rețelei"))
		self["et_parola"] = Label(_("Parola"))
		self["key_red"] = Label(_("Înapoi"))
		for culoare in ("red", "green", "yellow", "blue"):
			self["bara_" + culoare] = Label("")
		self["qr"] = QRCode()
		# EXCEPTIA PAROLELOR (PRL1): parola si codul QR (care o contine) pleaca *** spre asistenta
		self["parola"].hdsSecret = True
		self["qr"].hdsSecret = True
		self["actiuni"] = ActionMap(["OkCancelActions", "ColorActions"], {
			"cancel": self.close, "red": self.close, "ok": self.comuta, "green": self.comuta,
			"yellow": lambda: self.cere("parola"), "blue": self.internet}, -1)
		self.ultim = None
		self.ceas = eTimer()
		self.ceas.callback.append(self.deseneaza)
		self.onShown.append(self.pornit)
		self.onClose.append(self.inchis)

	def pornit(self):
		R.lucrator.detectie(din_nou=True)
		self.deseneaza()
		self.ceas.start(1000, False)

	def inchis(self):
		self.deschis = False
		self.ceas.stop()

	def cere(self, actiune):
		st = R.lucrator.stare()
		if st["ocupat"] or not (st["poate"] or (st["fara_programe"] and actiune == "porneste")):
			return
		R.lucrator.cere(actiune)
		self.deseneaza()

	def comuta(self):
		st = R.lucrator.stare()
		self.cere("opreste" if st["pornita"] else "porneste")

	def internet(self):
		st = R.lucrator.stare()
		if st["internet_posibil"]:
			self.cere("internet")

	def deseneaza(self):
		if not self.deschis:
			return
		st = R.lucrator.stare()
		cheie = (st["ocupat"], st["eroare"], st["verific"], st["poate"], st["fara_programe"], st["pornita"], st["merge"], st["ssid"],
			st["parola"], st["ip"], len(st["aparate"]), st["internet"], st["internet_posibil"], st["impartit"])
		if cheie == self.ultim:
			return
		self.ultim = cheie
		self["stare"].setText(R.text(st))
		poate = st["poate"]
		self["key_green"].setText((_("Oprește") if st["pornita"] else _("Pornește")) if poate or st["fara_programe"] else "")
		self["key_yellow"].setText(_("Parolă nouă") if poate else "")
		if poate and st["internet_posibil"]:
			self["key_blue"].setText(_("Împarte internetul: %s") % (_("Yes") if st["internet"] else _("No")))
		else:
			self["key_blue"].setText("")
		for culoare in ("green", "yellow", "blue"):
			self["bara_" + culoare].setVisible(bool(self["key_" + culoare].getText()))
		arata = poate and bool(st["parola"])
		self["nume"].setText(st["ssid"] if poate else "")
		self["parola"].setText(st["parola"] if arata else (_("se face la prima pornire") if poate else ""))
		self["qr"].setText(st["qr"] if arata else "")
		if not poate:
			self["pasi"].setText("")
			self["internet"].setText("")
			return
		pasi = [_("1. Pe telefon sau tabletă scanează codul cu camera (sau alege rețeaua și scrie parola)."),
			_("2. După conectare telefonul deschide singur afișajul receptorului.")]
		if st["merge"] and st["adresa_web"]:
			pasi.append(_("Interfața web: %s") % st["adresa_web"])
		if st["client_wifi"] and not st["merge"]:
			pasi.append(_("Cât merge rețeaua receptorului, placa Wi-Fi iese din rețeaua de acasă; pe cablu receptorul rămâne legat."))
		self["pasi"].setText("\n".join(pasi))
		if st["internet_posibil"]:
			self["internet"].setText(_("Telefonul folosește internetul receptorului.") if st["impartit"] else
				_("Telefonul ia internetul din datele mobile."))
		else:
			self["internet"].setText(st["internet_motiv"])
