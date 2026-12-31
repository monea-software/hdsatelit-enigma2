# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsVersiuniWindows.py (WIN1112C, 11.12.2026): „Versiunile programului” din HD Satelit Windows, in locul Multiboot (hotararea coordonatorului 16:12).
# Arata versiunile HD Satelit Windows de pe calculator (HdsActualizareWindows.versiuni_instalate), pe cea pornita acum si pe cea de dinainte; „Intoarce-te
# la versiunea de dinainte” si alegerea oricarei versiuni se aplica la urmatoarea pornire; „Cauta o versiune noua” intreaba serverul si instaleaza cu
# verificarea sumei. Datele omului (setari, liste, pluginuri) nu se ating la schimbarea versiunii.

from .Screen import Screen
from Components.ActionMap import ActionMap
from Components.MenuList import MenuList
from Components.Sources.StaticText import StaticText
from Screens.HdsPornirePC import _Baza_Ecran


class HdsVersiuniWindows(_Baza_Ecran):
	def __init__(self, session):
		_Baza_Ecran.__init__(self, session, "Versiunile programului")
		self.onFirstExecBegin.append(self.reincarca)

	def _modul(self):
		import HdsActualizareWindows as A
		return A

	def reincarca(self):
		try:
			A = self._modul()
			curenta = A.versiune_curenta()
			lista = A.versiuni_instalate()
			prec = A._citeste("precedent.txt")
		except Exception:
			self["lista"].setList([])
			self["nota"].setText(_("Nu pot citi versiunile programului de pe acest calculator."))
			return
		randuri = []
		for v in sorted(lista, key=A._cheie, reverse=True):
			text = _("Versiunea %s") % v
			if v == curenta:
				text += _("  (pornită acum)")
			elif v == prec:
				text += _("  (cea de dinainte)")
			randuri.append((text, ("alege", v)))
		if prec and prec in lista and prec != curenta:
			randuri.append((_("Întoarce-te la versiunea de dinainte (%s)") % prec, ("revino", prec)))
		randuri.append((_("Caută o versiune nouă"), ("cauta", "")))
		self["lista"].setList(randuri)
		self["key_green"].setText(_("OK"))
		self["nota"].setText(_("Schimbarea se aplică la următoarea pornire a programului. Setările, listele și pluginurile tale rămân neschimbate."))

	def alege(self):
		l = self._ales()
		if not l:
			return
		fel, v = l
		A = self._modul()
		if fel == "cauta":
			self["nota"].setText(_("Întreb serverul..."))
			self.pe_fir(lambda r: self._cauta(A, r), self._dupa_cautare)
		elif fel == "revino":
			self.intreaba(_("Te întorc la versiunea %s la următoarea pornire?") % v, lambda da: self._schimba(A, "revino", v) if da else None, True)
		elif fel == "alege" and v != A.versiune_curenta():
			self.intreaba(_("Pornești versiunea %s data viitoare?") % v, lambda da: self._schimba(A, "alege", v) if da else None, True)

	def _schimba(self, A, fel, v):
		ok = A.revino() if fel == "revino" else A.alege(v)
		self.reincarca()
		self.mesaj(_("Gata. Versiunea se schimbă la următoarea pornire a programului.") if ok else _("Nu am putut schimba versiunea."), not ok)

	def _cauta(self, A, r):
		try:
			info = A.verifica()
		except Exception:
			return (False, _("Nu pot întreba serverul acum."))
		if not info:
			return (True, _("Ai cea mai nouă versiune."))
		r["progres"] = _("Descarc versiunea %s...") % info["versiune"]
		cale = A.descarca(info, lambda f, t: r.update({"progres": _("Descarc: %d%%") % (100 * f // t if t else 0)}))
		A.instaleaza(info, cale)
		return (True, _("Versiunea %s e pusă; pornește la următoarea pornire a programului. Dacă nu merge, programul se întoarce singur la cea de dinainte.") % info["versiune"])

	def _dupa_cautare(self, valoare):
		ok, text = valoare
		self.reincarca()
		self.mesaj(text, not ok)
