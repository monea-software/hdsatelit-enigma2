# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
from Screens.Screen import Screen
from Components.ConfigList import ConfigListScreen
from Components.Sources.StaticText import StaticText
from Components.Sources.CanvasSource import CanvasSource
from Components.ActionMap import ActionMap
from Components.config import getConfigListEntry
from Components import HdsVorbire as V
import re


class HdsVorbire(Screen, ConfigListScreen):
	def __init__(self, session):
		self.skin = '''<screen position="center,center" size="1080,710" title="Subtitrări din vorbire">
<widget name="config" position="25,50" size="730,180" scrollbarMode="showOnDemand" font="Regular;30" secondfont="Regular;28" itemHeight="52" />
<widget source="qr" render="Canvas" position="790,50" size="260,260" />
<widget source="global.CurrentTime" render="Label" position="900,2" size="150,40" font="Regular;25" halign="right"><convert type="ClockToText">Default</convert></widget>
<widget source="stare" render="Label" position="25,236" size="730,90" font="Regular;24" foregroundColor="#00f0c674" />
<widget source="ajutor" render="Label" position="25,326" size="1030,255" font="Regular;20" />
<widget source="jos" render="Label" position="25,581" size="1030,30" font="Regular;22" />
<widget source="adresa" render="Label" position="25,611" size="1030,46" font="Regular;34" halign="center" />
<eLabel position="25,662" size="4,32" backgroundColor="#0046B06A" />
<widget source="key_green" render="Label" position="40,660" size="155,40" font="Regular;25" />
<eLabel position="200,662" size="4,32" backgroundColor="#00E8B93A" />
<widget source="key_yellow" render="Label" position="215,660" size="265,40" font="Regular;25" />
<eLabel position="490,662" size="4,32" backgroundColor="#003E90E0" />
<widget source="key_blue" render="Label" position="505,660" size="290,40" font="Regular;25" />
<widget source="key_exit" render="Label" position="800,660" size="250,40" font="Regular;25" halign="right" />
</screen>'''
		from enigma import getDesktop
		marime = getDesktop(0).size()
		scara = min(1.0, (marime.width() - 40) / 1080.0, (marime.height() - 90) / 710.0)
		self.skin = re.sub(r'(position|size)="([0-9]+),([0-9]+)"', lambda m:
			'%s="%d,%d"' % (m[1], int(int(m[2]) * scara), int(int(m[3]) * scara)), self.skin)
		self.skin = re.sub(r'Regular;([0-9]+)', lambda m:
			"Regular;%d" % max(12, int(int(m[1]) * scara)), self.skin)
		self.skin = self.skin.replace('itemHeight="52"', 'itemHeight="%d"' % max(30, int(52 * scara)))
		Screen.__init__(self, session)
		self.setTitle(_("Subtitrări din vorbire"))
		s = self.ciorna = V.ciorna()
		self.initiale = self.valori()
		self.salvare = None
		self.asteaptaCheia = False
		from enigma import eTimer
		self.timerSalvare = eTimer()
		self.timerSalvare.callback.append(self.dupaSalvare)
		self.onClose.append(self.timerSalvare.stop)
		self.timerCheie = eTimer()
		self.timerCheie.callback.append(self.verificaCheia)
		self.onClose.append(self.timerCheie.stop)
		ConfigListScreen.__init__(self, [getConfigListEntry(_("Subtitrări din vorbire"), s.pornit),
			getConfigListEntry(_("Numai pe canalele alese"), s.numai_alese),
			getConfigListEntry(_("Folosește întâi subtitrarea postului"), s.intai_postul),
			getConfigListEntry(_("Recunoașterea vorbirii"), s.recunoastere),
			getConfigListEntry(_("Serviciul care ascultă"), s.serviciu), getConfigListEntry(_("Limba textului"), s.limba),
			getConfigListEntry(_("Limba vorbirii"), s.limba_vorbirii),
			getConfigListEntry(_("Imaginea și traducerea"), s.sincron),
			getConfigListEntry(_("Subtitrările live și din vorbire"), s.ritm)], session=session)
		self["qr"] = CanvasSource()
		self["stare"] = StaticText("")
		self.ghid = "\n".join((
			_("1. Conectează telefonul prin Wi-Fi la aceeași rețea ca receptorul."),
			_("2. Scanează codul QR sau scrie adresa de mai jos în browser."),
			_("3. Apasă „Creează cheia Gemini” pe telefon și copiază cheia."),
			_("4. Revino la pagina receptorului, lipește cheia și apasă „Verifică și salvează”.")))
		self.retea = None
		self.textAjutor = V.confidentialitate()
		self["ajutor"] = StaticText(self.textAjutor)
		self["adresa"] = StaticText("")
		self["jos"] = StaticText("")
		self["key_green"] = StaticText(_("Save"))
		self["key_yellow"] = StaticText(_("Translation keys"))
		self["key_blue"] = StaticText(_("Engleză fără cheie"))
		self["key_exit"] = StaticText(_("EXIT: cancel"))
		self["actiuni"] = ActionMap(["OkCancelActions", "ColorActions"], {"ok": self.salveaza,
			"green": self.salveaza, "yellow": self.chei, "blue": self.engleza, "cancel": self.anuleaza}, -1)
		self.onLayoutFinish.append(self.qr)
		self.verificaCheia()
		self.timerCheie.start(1000)

	def qr(self):
		from Screens.HdsTraducereSubtitrari import _deseneazaQr
		from Screens.HdsWebTelefon import adresaWeb
		address = adresaWeb()
		self.retea = bool(address)
		if address:
			address = address.rstrip("/") + "/speech"
			self["adresa"].setText(address)
			_deseneazaQr(self, "qr", address)
		else:
			self["adresa"].setText(_("Conectează receptorul la rețea."))
		self.verificaCheia()

	def engleza(self):
		# Preview only. Green saves the draft and Exit discards it.
		if self.salvare:
			return
		from Components import HdsVorbireLocala as L
		if L.potrivire():
			self["jos"].setText(_("Transcrierea locală nu este disponibilă acum pe acest receptor."))
			return
		s = self.ciorna
		s.recunoastere.value = "receptor"
		s.limba_vorbirii.value = s.limba.value = "en"
		s.pornit.value = True
		self.asteaptaCheia = False
		for entry in self["config"].list:
			self["config"].invalidate(entry)
		self["jos"].setText(_("Apasă verde pentru a salva sau Ieșire pentru a renunța."))
		self.verificaCheia()

	def ajutor(self, text):
		if getattr(self, "ultimulAjutor", "") != text:
			self.ultimulAjutor = text
			self["ajutor"].setText((text + "\n" if text else "") + self.textAjutor)

	def chei(self):
		from Screens.HdsTraducereSubtitrari import HdsTraducereSubtitrari
		self.session.open(HdsTraducereSubtitrari)

	def valori(self):
		return dict((k, getattr(self.ciorna, k).value) for k in ("pornit", "numai_alese", "intai_postul", "serviciu", "limba", "recunoastere", "limba_vorbirii"))

	def areCheie(self):
		return self.ciorna.recunoastere.value not in ("internet", "automat") or any(V.cheiPuse().values()) or self.faraCheie()

	def faraCheie(self):
		"""PRP2112A: automatic, and the receiver knows some languages by itself: it works without any key"""
		from Components import HdsVorbireLocala as L
		return self.ciorna.recunoastere.value == "automat" and bool(L.limbi())

	def verificaCheia(self):
		ciorna = getattr(self, "ciorna", None)
		if ciorna is not None and ciorna.recunoastere.value not in ("internet", "automat"):
			from Components import HdsVorbireLocala as L
			from Components import HdsVorbireCasa as C
			mesaj = C.mesaj() if self.ciorna.recunoastere.value == "casa" else L.mesaj()
			self.ajutor(L.textLimbi() if ciorna.recunoastere.value == "receptor" else "")
			self["stare"].setText(mesaj or _("Motorul local pornește numai cât ceri subtitrare din vorbire."))
			return
		# The key comes from the phone page; the screen follows the key store, not the TV loop copy.
		are = self.areCheie()
		if self.asteaptaCheia and (are or V.initConfig().recunoastere.value not in ("internet", "automat")):
			self.close()
			return
		# AS461: a service with its model turned off in the account (Groq Whisper): what happened in the status line,
		# the exact step (and who listens meanwhile) in the larger help text
		m = V.modelOpritAcum() if are else None
		if m:
			T = V._traducere()
			self["stare"].setText(T.textModelOprit(m[0], m[1]))
			self.ajutor(" ".join(x for x in (T.textPasModel(m[0], m[1]), V.textAscultaAlt(m[2])) if x))
			return
		if ciorna is not None and self.faraCheie() and not any(V.cheiPuse().values()):
			from Components import HdsVorbireLocala as L
			self.ajutor(self.ghid if getattr(self, "retea", False) else "")
			self["stare"].setText(L.textLimbi())
			return
		self.ajutor(self.ghid if getattr(self, "retea", False) and not are else "")
		if are and ciorna is not None and ciorna.numai_alese.value:
			self["stare"].setText(_("Pe fiecare canal dorit, alege subtitrarea din vorbire cu tasta SUBTITLE."))
		elif are:
			self["stare"].setText(_("Cheia e pusă: subtitrările din vorbire pot porni."))
		elif getattr(self, "retea", None) is False:
			self["stare"].setText(_("Fără rețea, încearcă tasta albastră pentru transcriere în engleză pe receptor."))
		elif self.asteaptaCheia:
			self["stare"].setText(_("Lipsește cheia pentru internet. Ecranul se închide singur după salvarea cheii."))
		else:
			self["stare"].setText(_("Lipsește cheia pentru internet. Urmează pașii de mai jos sau apasă albastru pentru engleză fără cheie."))

	def salveaza(self):
		if self.salvare:
			return
		V.puneRitm(self.ciorna.ritm.value)
		if self.ciorna.sincron.isChanged():
			from Components.HdsImagineIntarziata import puneSincron
			puneSincron(self.ciorna.sincron.value)
		# Only what was changed here: the phone page may have turned speech on with the service of the new key.
		valori = dict((k, v) for k, v in self.valori().items() if v != self.initiale[k])
		if not valori:
			self.gata()
			return
		self.salvare = V.salveaza(valori)
		if self.salvare:
			self["jos"].setText(_("Se salvează setările."))
			self.timerSalvare.start(100)
		else:
			self["jos"].setText(V.stareSalvare()["mesaj_salvare"] or _("Se salvează setările."))

	def dupaSalvare(self):
		if not self.salvare or not self.salvare["gata"]:
			return
		self.timerSalvare.stop()
		if self.salvare["ok"]:
			self.salvare = None
			self.initiale = self.valori()
			self.gata()
		else:
			self.salvare = None
			self["jos"].setText(_("Setările nu s-au putut salva. Încearcă din nou."))

	def gata(self):
		# Speech on without a key: stay on the code and close by itself when the key arrives.
		if V.initConfig().pornit.value and not self.areCheie():
			self.asteaptaCheia = True
			self["jos"].setText(_("Verde: salvează. Galben: cheile traducerii. Ieșire: renunță."))
			self.verificaCheia()
			return
		self.close()

	def anuleaza(self):
		if not self.salvare:
			self.close()
