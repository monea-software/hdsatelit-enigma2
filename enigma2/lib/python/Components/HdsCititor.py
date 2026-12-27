# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Cititorul de ecran. Numai firul GUI citește widgeturile. Motorul comun
HdsDublaj înlocuiește cererea în curs și face sinteza și redarea pe fundal.
"""
import re
from time import monotonic

from Components import HdsAsistentaControl as control


def _textVocal(parti):
	text = ""
	for parte in dict.fromkeys(filter(None, parti)):
		# O adresă de flux poate cuprinde și date de acces. Separăm
		# mesajul de răspuns ca masca să nu înghită și opțiunea Da/Nu.
		parte = re.sub(r"(?i)\b(?:https?|rtsp|rtmp|ftp)://\S+", "", parte)
		parte = control.mascheazaSecrete(parte.replace("\x86", "").replace("\x87", "")).strip()
		if parte:
			if text:
				text += " " if text.endswith((".", "!", "?")) else ". "
			text += parte
	return text


def setare():
	from Components.config import config, ConfigYesNo
	if not hasattr(config.usage, "hds_cititor"):
		config.usage.hds_cititor = ConfigYesNo(default=False)
	return config.usage.hds_cititor


def seteaza(activ):
	element = setare()
	if element.value != activ:
		element.value = activ
	element.save()
	from Components.config import configfile
	configfile.save()


def indiciu():
	return _("Ține apăsat HELP pentru a porni sau opri cititorul. Dacă alegi o voce online, textul ajunge la serviciul de voce.")


def _rand(ecran):
	# Meniul cu dale are mai multe opțiuni pe același rând.
	if "menu" in ecran and hasattr(ecran, "_intrareCurenta"):
		rand = ecran._intrareCurenta()
		return rand[0] if rand else ""
	for nume in ("config", "menu", "list", "lista", "servicelist"):
		if nume not in ecran:
			continue
		lista = ecran[nume]
		if not hasattr(lista, "getCurrent"):
			continue
		rand = lista.getCurrent()
		if not rand:
			continue
		if nume == "servicelist":
			from ServiceReference import ServiceReference
			return ServiceReference(rand).getServiceName()
		if nume == "config" and len(rand) > 1:
			nume, element = str(rand[0]), rand[1]
			if control.campParola(element, nume) or control.cheieSecreta(nume):
				return nume
			valoare = element.getText() if hasattr(element, "getText") else ""
			return ", ".join(filter(None, (nume, str(valoare or ""))))
		# ChoiceList învelește tuplul (text, rezultat) într-un rând grafic.
		while isinstance(rand, (list, tuple)) and rand:
			rand = rand[0]
		return rand if isinstance(rand, str) else control._textRand(rand)
	return ""


def continut(ecran):
	if ecran is None or getattr(ecran, "hdsSecret", False) or getattr(ecran, "hdsCampSecret", False):
		return "", "", ""
	clase = control._clase(ecran)
	if any(c in clase for c in ("PinInput", "Standby", "InfoBar", "InputBox", "VirtualKeyBoard")):
		return "", "", ""
	titlu = control._titlu(ecran)
	# gettext întoarce antetul catalogului pentru un titlu XML gol.
	if titlu.startswith("Project-Id-Version:"):
		titlu = _("Meniu principal") if "menu" in ecran else ""
	if "StepTitle" in ecran:
		titlu = control._text(ecran["StepTitle"]) or titlu
	mesaj = ""
	if "text" in ecran and ("MessageBox" in clase or "ChoiceBox" in clase):
		mesaj = control._text(ecran["text"]) or ""
	return titlu, mesaj, _rand(ecran)


class Cititor:
	def __init__(self, session):
		from enigma import eTimer
		self.session = session
		self.activ = setare()
		self.pornit = self.activ.value
		self.ascultatori = []
		self.ultima = None
		self.asteptEmisiune = False
		self.introducere = ""
		self.ceas = eTimer()
		self.ceas.callback.append(self._citeste)
		self.zap = eTimer()
		self.zap.callback.append(self._canal)
		self.salvare = eTimer()
		self.salvare.callback.append(self._salveaza)
		self.motor = None
		self.activ.addNotifier(self._schimbat, initial_call=False)

	def _salveaza(self):
		seteaza(self.activ.value)

	def comuta(self):
		self.activ.value = not self.activ.value
		# Scrierea setărilor nu intră în tratarea tastei.
		self.salvare.start(100, True)

	def _schimbat(self, element):
		if element.value == self.pornit:
			return
		self.pornit = element.value
		print("[HdsCititor] %s" % ("on" if element.value else "off"))
		self._opreste()
		self.ultima = None
		if element.value:
			self.introducere = _("Cititor de ecran pornit.")
			self._urmareste()
			self.ceas.start(1, True)
		else:
			self._dezleaga()
			self._spune(_("Cititor de ecran oprit."))
		d = self.session.current_dialog
		if d is not None and "config" in d and hasattr(d["config"], "invalidateCurrent"):
			d["config"].invalidateCurrent()

	def _opreste(self):
		self.ceas.stop()
		self.zap.stop()
		self.asteptEmisiune = False
		self.introducere = ""
		if self.motor is not None:
			try:
				self.motor.opreste(canal="cititor")
			except Exception as eroare:
				print("[HdsCititor] oprire: %s" % type(eroare).__name__)

	def _spune(self, *parti):
		try:
			text = _textVocal(parti)
			if not text:
				return
			from Components import HdsDublaj
			self.motor = HdsDublaj
			HdsDublaj.spune(text, canal="cititor", viteza=int(HdsDublaj.setari().viteza.value))
		except Exception as eroare:
			print("[HdsCititor] voce: %s" % type(eroare).__name__)

	def tasta(self, cod, flag):
		if self.activ.value and (flag == 0 or (flag == 2 and cod != 138)):
			self._opreste()
			# Înainte de acțiune încă e selectat rândul vechi.
			if cod != 138:  # HELP se decide la apăsare lungă sau eliberare
				self.ceas.start(15, True)
		return 0

	def deschis(self):
		self.ultima = None
		if self.activ.value:
			self._urmareste()
			self.ceas.start(1, True)

	def _dezleaga(self):
		for lista in self.ascultatori:
			if self._selectie in lista:
				lista.remove(self._selectie)
		self.ascultatori.clear()

	def _urmareste(self):
		self._dezleaga()
		d = self.session.current_dialog
		if d is None:
			return
		for nume in ("menu", "config", "list", "lista", "servicelist"):
			if nume in d:
				lista = getattr(d[nume], "onSelectionChanged", None)
				if isinstance(lista, list) and self._selectie not in lista:
					lista.append(self._selectie)
					self.ascultatori.append(lista)

	def _selectie(self, *args):
		self.ceas.start(15, True)

	def _citeste(self):
		if not self.activ.value:
			return
		try:
			pozitie = continut(self.session.current_dialog)
			parti = [self.introducere]
			self.introducere = ""
			if self.ultima is None or self.ultima[:2] != pozitie[:2]:
				parti.extend(pozitie)
			elif self.ultima != pozitie:
				parti.append(pozitie[2])
			self.ultima = pozitie
			if pozitie[2].startswith(pozitie[0] + ", ") and pozitie[0] in parti:
				parti.remove(pozitie[0])
			self._spune(*parti)
		except Exception as eroare:
			print("[HdsCititor] ecran: %s" % type(eroare).__name__)

	def volum(self, nivel, mut, ms):
		if self.activ.value:
			self.ceas.stop()
			self._spune(_("Sunet oprit") if mut else _("Volum %d") % nivel)

	def serviciu(self, eveniment):
		if not self.activ.value:
			return
		from enigma import iPlayableService as E
		if eveniment == E.evStart:
			self._opreste()
			self._numeSpus = False
			self.termen = monotonic() + 8
			self.asteptEmisiune = True
			self.zap.start(180, True)
		elif self.asteptEmisiune and eveniment in (E.evUpdatedEventInfo, E.evUpdatedInfo):
			if monotonic() > self.termen:
				self.asteptEmisiune = False
			elif not self.zap.isActive():
				self.zap.start(80, True)
		elif eveniment == E.evEnd:
			self.zap.stop()
			self.asteptEmisiune = False

	def _canal(self):
		if not self.activ.value:
			return
		try:
			serviciu = self.session.nav.getCurrentService()
			info = serviciu and serviciu.info()
			nume = info and info.getName()
			if not nume:
				from ServiceReference import ServiceReference
				ref = self.session.nav.getCurrentlyPlayingServiceReference()
				nume = ref and ServiceReference(ref).getServiceName()
			emisiune = info and info.getEvent(0)
			titlu = emisiune and emisiune.getEventName()
			if nume and not self._numeSpus:
				self._numeSpus = True
				self._spune(", ".join(filter(None, (nume, titlu))))
			elif titlu:
				self._spune(titlu)
			self.asteptEmisiune = not titlu
		except Exception as eroare:
			print("[HdsCititor] canal: %s" % type(eroare).__name__)


def porneste(session):
	from enigma import eActionMap
	from Components.VolumeControl import VolumeControl
	cititor = Cititor(session)
	eActionMap.getInstance().bindAction("", -0x80000000, cititor.tasta)
	VolumeControl.ascultatori.append(cititor.volum)
	session.nav.event.append(cititor.serviciu)
	session.hdsCititor = cititor
