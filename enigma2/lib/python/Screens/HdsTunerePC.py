# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsTunerePC.py (PCP1312A, 15.12.2026, NOTA 12:37): ecranul „Tunere” al lui HD Satelit OS si HD Satelit Linux: placile de
# tuner gasite in calculator (producator, model, fel, driver, starea), cu
#   OK        detaliile placii (modulul, tunerele /dev/dvb, demodulatorul, firmware-ul lipsa, legatura producatorului)
#   VERDE     Trimite raportul (coada beta testerului; pleaca cand e internet)
#   GALBEN    Repara automat (numai HD Satelit Linux: o cerere pkexec cu pachetele distributiei, apoi o noua cautare)
#   ALBASTRU  Cauta din nou
# Lista se reface singura cand se baga sau se scoate o placa. Logica: Components/HdsTunerePC.py.
from enigma import eTimer

from .HdsPornirePC import _Baza_Ecran
from Components import HdsTunerePC as T
from Components.ActionMap import ActionMap
from Components.Sources.StaticText import StaticText


class HdsTunerePC(_Baza_Ecran):
	def __init__(self, session, repara=False):
		_Baza_Ecran.__init__(self, session, _("Tunerele calculatorului"))
		self.sistem = T.sistemPC() or "linux"
		self["key_green"] = StaticText(_("Trimite raportul"))
		self["key_yellow"] = StaticText(_("Repară automat") if self.sistem == "linux" else "")
		self["key_blue"] = StaticText(_("Caută din nou"))
		self["actii_tunere"] = ActionMap(["ColorActions"], {"yellow": self.repara, "blue": self.reincarca}, -3)
		self["actions"].actions["green"] = self.raport
		self.placi = []
		self.amprenta = None
		self.ceasPaza = eTimer()
		self.ceasPaza.callback.append(self.paza)
		self.onClose.append(self.ceasPaza.stop)
		self.onFirstExecBegin.append(self.reincarca)
		if repara:
			self.onFirstExecBegin.append(self.repara)

	def reincarca(self):
		self.amprenta = T.amprentaDispozitive()
		self.placi = T.gaseste()
		randuri = []
		for p in self.placi:
			nume = " ".join(x for x in (p["producator"], p["model"]) if x) or p["id"]
			randuri.append(("%s  [%s, %s]  %s" % (nume, p["fel"] or "?", p["magistrala"].upper(), T.textStare(p)), p))
		self["lista"].setList(randuri)
		if not self.placi:
			self["nota"].setText(_("Nicio placă de tuner în calculator. Bagi placa (PCI, PCIe sau USB) și lista se reface singură."))
		else:
			bune = len([p for p in self.placi if p["stare"] == T.STARE_MERGE])
			self["nota"].setText(_("%(n)d plăci găsite, %(b)d merg. OK: detalii.") % {"n": len(self.placi), "b": bune})
		self.ceasPaza.start(3000, False)

	def paza(self):
		if T.amprentaDispozitive() != self.amprenta:
			self.ceasPaza.stop()
			self["nota"].setText(_("O placă a fost băgată sau scoasă; caut din nou..."))
			self.ceasPaza.callback.remove(self.paza)
			self.ceasPaza.callback.append(self._dupaSchimbare)
			self.ceasPaza.start(T.DUPA_SCHIMBARE_MS, True)

	def _dupaSchimbare(self):
		self.ceasPaza.callback.remove(self._dupaSchimbare)
		self.ceasPaza.callback.append(self.paza)
		self.reincarca()

	# OK: detaliile placii
	def alege(self):
		p = self._ales()
		if not p:
			return
		randuri = [
			_("Producător: %s") % (p["producator"] or "?"),
			_("Model: %s") % (p["model"] or "?"),
			_("Fel: %s") % (p["fel"] or "?"),
			_("Dispozitiv: %(m)s %(id)s la %(a)s") % {"m": p["magistrala"].upper(), "id": p["id"], "a": p["adresa"]},
			_("Driver: %s") % (p["driver"] or _("niciunul")),
			_("Modulul potrivit: %s") % (p["modul"] or _("driverul producătorului (în afara nucleului)")),
			_("Tunere: %s") % (", ".join("/dev/dvb/" + t for t in p["tunere"]) or _("niciunul")),
			_("Stare: %s") % T.textStare(p)]
		if p["demodulatoare"]:
			randuri.append(_("Demodulator: %s") % ", ".join(p["demodulatoare"]))
		if p["firmware"]:
			randuri.append(_("Firmware lipsă: %s") % ", ".join(p["firmware"]))
		if p["legatura"]:
			randuri.append(_("Driverul producătorului: %s") % p["legatura"])
		self.mesaj("\n".join(randuri), durata=0)

	# VERDE: raportul
	def raport(self):
		try:
			bun, text = T.trimiteRaport(self.placi)
		except Exception as e:
			bun, text = False, _("Nu a mers: %s") % type(e).__name__
		self.mesaj(text, eroare=not bun)

	# GALBEN: repara automat
	def repara(self):
		if self.sistem != "linux":
			return self.mesaj(T.reparatie(self.placi, "os")["text"])
		r = T.reparatie(self.placi, "linux")
		if not r.get("comanda"):
			return self.mesaj(r["text"], durata=0)
		self["nota"].setText(r["text"])

		def gata(rezultat):
			bun, text = rezultat
			self.reincarca()
			if bun and not T.probleme(self.placi):
				self.mesaj(_("Gata: tunerele merg."))
			elif bun:
				self.mesaj(_("Am pus ce lipsea, dar placa tot nu e pregătită: scoate-o și bag-o din nou sau repornește calculatorul. "
					"Dacă nici atunci, apasă VERDE: raportul ajunge la echipa HD Satelit."), durata=0)
			else:
				self.mesaj(_("Nu a mers: %s") % text, eroare=True, durata=15)
		self.pe_fir(lambda rez: T.ruleazaReparatia(r), gata)
