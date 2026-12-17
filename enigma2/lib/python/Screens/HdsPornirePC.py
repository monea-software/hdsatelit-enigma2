# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsPornirePC.py (PCX1112B, 11.12.2026): ecranele HD Satelit OS pentru PC x64 (logica e in Components/HdsPornirePC.py):
#   HdsPornirePC            „Pornire”: alegi sistemul cu care porneste calculatorul (HD Satelit OS, Windows, alte sisteme) si „Reporneste in
#                           Windows” (o singura pornire), plus cele doua sloturi A/B ale lui HD Satelit OS cu „Intoarce-te la slotul X”.
#   HdsStickReceptorPC      „Pregateste un stick pentru receptor”: modelul, imaginea de pe site, stickul, scrierea cu verificarea sumei.
#   HdsScrieOsPePc          „Scrie HD Satelit OS pe un stick”: imaginea hibrida (UEFI + BIOS) scrisa si verificata pe stick.
#   HdsListaTaste           lista tastelor (tastatura, mouse, controler) care comanda HD Satelit OS.
# Aceeasi piele ca „Repornește în altă imagine” (HdsPornireMultipla): aceleasi parti „lista” si „nota”.

import threading
import time

from enigma import eTimer
from .Screen import Screen
from Components.ActionMap import ActionMap
from Components.MenuList import MenuList
from Components.Sources.StaticText import StaticText
from Components import HdsPornirePC as P
from Screens.HdsPornireMultipla import HdsPornireMultipla as _Baza


class _Baza_Ecran(Screen):
	skin = _Baza.skin

	def __init__(self, session, titlu):
		Screen.__init__(self, session)
		self.skinName = ["HdsPornireMultipla"]
		self.setTitle(_(titlu))
		self["key_red"] = StaticText(_("Close"))
		self["key_green"] = StaticText("")
		self["lista"] = MenuList([])
		self["nota"] = StaticText("")
		self["actions"] = ActionMap(["SetupActions", "ColorActions"], {
			"ok": self.alege, "green": self.alege, "cancel": self.close, "red": self.close}, -2)
		self.inchis = False
		self.fir = None
		self.rezultat = {}
		self.ceasFir = eTimer()
		self.ceasFir.callback.append(self.veziFirul)
		self.onClose.append(self.opreste)

	def opreste(self):
		self.inchis = True
		self.ceasFir.stop()

	def alege(self):
		pass

	def _ales(self):
		rand = self["lista"].getCurrent()
		return rand[1] if rand else None

	def mesaj(self, text, eroare=False, durata=10):
		from Screens.MessageBox import MessageBox
		self.session.open(MessageBox, text, MessageBox.TYPE_ERROR if eroare else MessageBox.TYPE_INFO, timeout=durata)

	def intreaba(self, text, apel, implicit=False):
		from Screens.MessageBox import MessageBox
		self.session.openWithCallback(apel, MessageBox, text, MessageBox.TYPE_YESNO, default=implicit)

	def pe_fir(self, tinta, dupa):
		"""Lucrul lung merge pe un fir (reteaua, scrierea pe stick), interfata ramane libera; `dupa(rezultat)` se cheama din interfata."""
		self.rezultat = {"gata": False}
		self.dupa = dupa

		def lucreaza():
			try:
				self.rezultat["valoare"] = tinta(self.rezultat)
			except Exception as e:  # noqa
				self.rezultat["valoare"] = (False, _("Nu a mers: %s") % type(e).__name__)
			self.rezultat["gata"] = True
		self.fir = threading.Thread(target=lucreaza, name="HdsPornirePC")
		self.fir.daemon = True
		self.fir.start()
		self.ceasFir.start(500, False)

	def veziFirul(self):
		if self.inchis:
			return
		r = self.rezultat
		if "progres" in r:
			self["nota"].setText(r["progres"])
		if r.get("gata"):
			self.ceasFir.stop()
			self.dupa(r["valoare"])


class HdsPornirePC(_Baza_Ecran):
	def __init__(self, session):
		_Baza_Ecran.__init__(self, session, P.TITLU)
		self.onFirstExecBegin.append(self.reincarca)

	def reincarca(self):
		randuri = []
		info = P.intrari_pornire()
		if "eroare" in info:
			self["nota"].setText(_(P.text_eroare(info)))
		else:
			win = P.intrare_windows(info)
			if win:
				randuri.append((_("Repornește în Windows"), ("sistem", win["id"], win["nume"])))
			for e in info["intrari"]:
				if e is win or e["fel"] == "windows":
					continue
				randuri.append(((_("Pornește în: %s") % e["nume"]) + (_("  (acum)") if e["acum"] else ""), ("sistem", e["id"], e["nume"])))
			self["nota"].setText(_("Alegi sistemul cu care pornește calculatorul data viitoare. Ordinea obișnuită de pornire rămâne neschimbată."))
		lista = P.sloturi()
		for s in lista:
			text = _("HD Satelit OS, slotul %s, versiunea %s") % (s["slot"].upper(), s["versiune"])
			if s["acum"]:
				text += _("  (pornit acum)")
			elif s["incercari"]:
				text += _("  (în probă)")
			randuri.append((text, ("slot", s["slot"], s["acum"])))
		if len(lista) == 2:
			alt = [s for s in lista if not s["acum"]][0]
			randuri.append((_("Întoarce-te la slotul %s (versiunea %s)") % (alt["slot"].upper(), alt["versiune"]), ("revino", alt["slot"], False)))
		self["lista"].setList(randuri)
		self["key_green"].setText(_("OK") if randuri else "")

	def alege(self):
		l = self._ales()
		if not l:
			return
		if l[0] == "sistem":
			self.intreaba(_("Pornești calculatorul în „%s” și repornești acum?") % l[2], lambda da, i=l[1]: self.porneste(da, i), True)
		elif l[0] == "revino":
			self.intreaba(_("Calculatorul revine la slotul %s la următoarea pornire. Repornești acum?") % l[1].upper(), self.revino, True)
		else:
			self.mesaj(_("Slotul %s: aici rulează HD Satelit OS. Actualizările se scriu în celălalt slot și revin singure dacă nu pornesc.") % l[1].upper(), durata=8)

	def _reporneste(self):
		from Screens.Standby import TryQuitMainloop
		self.session.open(TryQuitMainloop, 2)

	def porneste(self, da, ident):
		if not da or self.inchis:
			return
		ok, text = P.porneste_in(ident)
		if not ok:
			self.mesaj(_(text), True)
			return
		self._reporneste()

	def revino(self, da):
		if not da or self.inchis:
			return
		ok, text = P.revino_la_celalalt()
		if not ok:
			self.mesaj(_(text), True)
			return
		self._reporneste()


class _StickBaza(_Baza_Ecran):
	"""Pasii comuni: lista de pe site (pe fir), alegerea, stickul, scrierea (pe fir)."""

	def __init__(self, session, titlu):
		_Baza_Ecran.__init__(self, session, titlu)
		self.lista_site = None
		self.onFirstExecBegin.append(self.incarca)

	def incarca(self):
		self["nota"].setText(_("Caut imaginile pe server..."))
		self.pe_fir(lambda r: (True, P.citeste_lista()), self.listaGata)

	def listaGata(self, valoare):
		ok, lista = valoare
		if not ok or not isinstance(lista, dict):
			self["nota"].setText(_("Nu am putut citi lista imaginilor de pe server. Verifică rețeaua."))
			return
		self.lista_site = lista
		self.arata(lista)

	def arata(self, lista):
		pass

	def alege_stick(self, minim, apel):
		discuri = P.stickuri(minim=minim)
		if not discuri:
			self.mesaj(_("Nu găsesc niciun stick USB potrivit. Pune un stick (cel puțin %s) și încearcă din nou.") % P.marime_text(minim), True)
			return
		from Screens.ChoiceBox import ChoiceBox
		self.session.openWithCallback(lambda a: apel(a[1]) if a else None, ChoiceBox, title=_("Alege stickul"),
			list=[("%s  (%s)" % (d["nume"], P.marime_text(d["marime"])), d) for d in discuri])

	def dosar_descarcari(self):
		import os
		for d in ("/media/hdd/hdsatelit/descarcari", "/tmp/hdsatelit-descarcari"):
			try:
				os.makedirs(d, exist_ok=True)
				return d
			except Exception:
				continue
		return "/tmp"


class HdsStickReceptorPC(_StickBaza):
	def __init__(self, session):
		_StickBaza.__init__(self, session, P.TITLU_STICK_RECEPTOR)

	def arata(self, lista):
		modele = P.modele_receptoare(lista)
		self["lista"].setList([("%s   %s   (%s)" % (i["masina"], i["versiune"], P.marime_text(int(i.get("marime") or 0))), i) for i in modele])
		self["nota"].setText(_("Alege modelul receptorului. Imaginea se descarcă de pe site, se verifică și se scrie pe un stick pregătit pentru el."))
		self["key_green"].setText(_("OK") if modele else "")

	def alege(self):
		i = self._ales()
		if not i:
			return
		self.alege_stick(int(i.get("marime") or 0) + 256 * 1048576, lambda d: self.confirma(i, d))

	def confirma(self, i, d):
		self.intreaba(_("Tot ce e pe stickul „%s” se șterge și se pune imaginea pentru %s. Continui?") % (d["nume"], i["masina"]),
			lambda da: self.scrie(da, i, d))

	def scrie(self, da, i, d):
		if not da or self.inchis:
			return
		import os
		dest = os.path.join(self.dosar_descarcari(), i["fisier"])

		def lucru(r):
			def progres(a, b):
				r["progres"] = _("Descarc: %s din %s") % (P.marime_text(a), P.marime_text(b or int(i.get("marime") or 0)))
			ok, text = P.descarca(i["adresa"], dest, i["sha256"], int(i.get("marime") or 0), progres=progres)
			if not ok:
				return False, text
			r["progres"] = _("Scriu pe stick...")
			ok, text = P.scrie_stick_receptor(d["dev"], dest)
			if ok:
				try:
					os.remove(dest)
				except OSError:
					pass
			return ok, text
		self.pe_fir(lucru, lambda v: self.mesaj(_(v[1]), not v[0], 20))


class HdsScrieOsPePc(_StickBaza):
	def __init__(self, session):
		_StickBaza.__init__(self, session, P.TITLU_STICK_OS)

	def arata(self, lista):
		i = P.imagine_os(lista)
		if not i:
			self["nota"].setText(_("Imaginea HD Satelit OS nu e încă pe server."))
			return
		self.img = i
		self["lista"].setList([(_("HD Satelit OS %s (%s)") % (i["versiune"], P.marime_text(int(i.get("marime") or 0))), i)])
		self["nota"].setText(_("Scrii HD Satelit OS pe un stick USB (merge pe calculatoare cu UEFI și cu BIOS). Stickul se șterge."))
		self["key_green"].setText(_("OK"))

	def alege(self):
		i = self._ales()
		if not i:
			return
		self.alege_stick(max(4 * 1073741824, int(i.get("marime") or 0)), lambda d: self.confirma(i, d))

	def confirma(self, i, d):
		self.intreaba(_("Tot ce e pe stickul „%s” se șterge și se scrie HD Satelit OS. Continui?") % d["nume"], lambda da: self.scrie(da, i, d))

	def scrie(self, da, i, d):
		if not da or self.inchis:
			return
		import os
		dest = os.path.join(self.dosar_descarcari(), i["fisier"])

		def lucru(r):
			def progres(a, b):
				r["progres"] = _("Descarc: %s din %s") % (P.marime_text(a), P.marime_text(b or int(i.get("marime") or 0)))
			ok, text = P.descarca(i["adresa"], dest, i["sha256"], int(i.get("marime") or 0), progres=progres)
			if not ok:
				return False, text

			def progres2(a, b):
				r["progres"] = _("Scriu pe stick: %s") % P.marime_text(a)
			ok, text = P.scrie_os_pe_stick(d["dev"], dest, progres=progres2)
			if ok:
				try:
					os.remove(dest)
				except OSError:
					pass
			return ok, text
		self.pe_fir(lucru, lambda v: self.mesaj(_(v[1]), not v[0], 20))


class HdsListaTaste(_Baza_Ecran):
	"""Setari > Intrari > Taste: ce tasta (tastatura, mouse, controler) face ce in HD Satelit OS."""

	def __init__(self, session):
		_Baza_Ecran.__init__(self, session, _("Tastele"))
		self["lista"].setList([(_(t), None) for t in P.taste_randuri()])
		self["nota"].setText(_("Tastatura, mouse-ul și controlerul comandă HD Satelit OS ca o telecomandă. Telecomanda USB și cea din CEC merg la fel."))
