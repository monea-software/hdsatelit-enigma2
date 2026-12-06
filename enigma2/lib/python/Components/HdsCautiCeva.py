# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsCautiCeva.py: „Cauti ceva?”, ajutorul din proprie initiativa (CAU0512A, Eduard 05.12.2026 14:40: receptorul sa
# ajute singur omul cand nu gaseste setari, functii).
#
# Cand omul intra si iese din meniuri fara sa deschida vreun ecran (PRAG_MENIURI meniuri diferite in FEREASTRA_S
# secunde, fara nicio setare sau functie deschisa intre ele), la iesirea dintr-un submeniu apare o data o fereastra mica:
# „Cauti ceva?” cu „Da, caut” (deschide „Cauta in meniu”), pana la trei scurtaturi spre raspunsurile la problemele dese
# care tin de meniurile prin care a umblat (Components/HdsCautaRaspunsuri.py), „Nu acum” si „Nu mai arata” (opreste
# optiunea). Cel mult o data la PAUZA_S; dupa doua „Nu acum” la rand, nu mai apare pana la repornirea interfetei.
#
# Optiunea Da/Nu: config.usage.hds_cauti_ceva (Components/UsageConfig.py), in Setari generale (setup.xml, cheia usage) si
# deci si in interfata web (/settings?id=usage). Pornita din fabrica, dupa a doua parere (R/CAU0512A/parere): cei care
# au nevoie de ajutor sunt tocmai cei care nu gasesc setarile, deci nici optiunea; nu schimba nicio purtare veche.
# Starea sta numai in memorie (numaratorile) si in config (optiunea): nicio cale noua pe disc.
#
# Cat ruleaza o sesiune de asistenta (Components/HdsAsistenta), fereastra nu apare si nimic nu se numara: prin meniuri
# umbla echipa, nu omul.
# Legatura: Screens/Menu.py cheama laMeniu(meniu) la fiecare onExecBegin si laIesire(meniu) la onExecEnd. Un ecran care
# nu e meniu, deschis dintr-un meniu, se vede asa: meniul A iese (onExecEnd) si tot A revine, fara alt meniu intre ele.
# Fisierul nu importa nimic din enigma2 la incarcare (probele de pe PC).

import time

PRAG_MENIURI = 4           # meniuri diferite vizitate fara nicio alegere
PRAG_INTOARCERI = 2        # si macar atatea intoarceri dintr-un submeniu (o coborare adanca urmata de un EXIT nu ajunge)
FEREASTRA_S = 90           # in atatea secunde
PAUZA_S = 30 * 60          # intre doua ferestre
REFUZURI_MAXIME = 2        # „Nu acum” la rand dupa care nu mai apare pana la repornire
MAX_SCURTATURI = 3


def _(text):
	try:
		import builtins
		f = builtins.__dict__.get("_")
		return f(text) if f else text
	except Exception:
		return text


def _jurnal(text):
	print("[HdsCautiCeva] %s" % text)


class Stare(object):
	"""Numaratorile; ceas() se poate inlocui in probe."""

	def __init__(self, ceas=time.monotonic):
		self.ceas = ceas
		self.vizite = []            # [(timp, cheia meniului)] de la ultima alegere
		self.intoarceri = []        # [timp] intoarcerile dintr-un submeniu de la ultima alegere
		self.iesit = None           # meniul (id) care tocmai a iesit, cu numarul de vizite de atunci
		self.ultimaFereastra = None
		self.refuzuri = 0
		self.oprit = False          # dupa REFUZURI_MAXIME, pana la repornire

	def _curata(self, acum):
		self.vizite = [(t, k) for t, k in self.vizite if acum - t <= FEREASTRA_S]
		self.intoarceri = [t for t in self.intoarceri if acum - t <= FEREASTRA_S]

	def alegere(self):
		"""Omul a deschis un ecran sau o functie: nu se invarte."""
		self.vizite = []
		self.intoarceri = []

	def iesire(self, ident):
		self.iesit = (ident, len(self.vizite), self.ceas())

	def intrare(self, ident, cheie, nou):
		"""Un meniu a devenit activ: nou (deschis acum) sau revenit. True cand trebuie aratata fereastra."""
		acum = self.ceas()
		if not nou and self.iesit is not None and self.iesit[0] == ident:
			# acelasi meniu revine: daca intre timp nu s-a deschis alt meniu, omul a fost intr-un ecran (o alegere)
			if len(self.vizite) == self.iesit[1]:
				self.iesit = None
				self.alegere()
				return False
		self.iesit = None
		self._curata(acum)
		self.vizite.append((acum, cheie))
		if nou:
			return False                # numai la iesirea dintr-un submeniu (omul se intoarce, n-a gasit)
		self.intoarceri.append(acum)
		diferite = len(set(k for _t, k in self.vizite))
		if diferite < PRAG_MENIURI or len(self.intoarceri) < PRAG_INTOARCERI or self.oprit:
			return False
		if self.ultimaFereastra is not None and acum - self.ultimaFereastra < PAUZA_S:
			return False
		return True

	def aratata(self):
		self.ultimaFereastra = self.ceas()
		self.vizite = []
		self.intoarceri = []

	def raspuns(self, ce):
		if ce == "nu":
			self.refuzuri += 1
			if self.refuzuri >= REFUZURI_MAXIME:
				self.oprit = True
		else:
			self.refuzuri = 0


STARE = Stare()


def _setare():
	try:
		from Components.config import config
		return config.usage.hds_cauti_ceva
	except Exception:
		return None


def pornit():
	s = _setare()
	try:
		return bool(s is not None and s.value)
	except Exception:
		return False


def _cheieNod(nod):
	return (nod.get("key") or nod.get("entryID") or nod.get("text") or "") if nod is not None else ""


def _cheie(meniu):
	return _cheieNod(getattr(meniu, "parentNode", None))


def laIesire(meniu):
	try:
		STARE.iesire(id(meniu))
	except Exception as e:
		_jurnal("iesirea: %s" % e)


def laMeniu(meniu):
	"""onExecBegin al unui meniu (Screens/Menu.py)."""
	try:
		nou = not getattr(meniu, "_hdsCautiVazut", False)
		meniu._hdsCautiVazut = True
		if _asistentaPornita():
			# cat merge o asistenta, prin meniuri umbla echipa, nu omul: nimic numarat, nicio fereastra
			STARE.alegere()
			return
		if not STARE.intrare(id(meniu), _cheie(meniu), nou) or not pornit():
			return
		_amana(meniu)
	except Exception as e:
		_jurnal("meniul: %s" % e)


def _amana(meniu):
	"""Fereastra se deschide putin dupa revenire, numai daca meniul e tot deasupra si receptorul nu e in standby."""
	from enigma import eTimer
	ceas = eTimer()

	def arata():
		try:
			sesiune = meniu.session
			if getattr(sesiune, "current_dialog", None) is not meniu or _inStandby() or _asistentaPornita():
				return
			vizitate = set(k for _t, k in list(STARE.vizite))     # inainte ca aratata() sa le uite
			STARE.aratata()
			deschide(sesiune, meniu, vizitate)
		except Exception as e:
			_jurnal("fereastra: %s" % e)
	ceas.callback.append(arata)
	meniu._hdsCautiCeas = ceas      # tinut in viata cat meniul
	ceas.start(300, True)


def _asistentaPornita():
	"""True cat o sesiune de asistenta e pornita (Components/HdsAsistenta: sesiune().activa(), adica verificare,
	inregistrare, asteptare sau conectata): echipa umbla prin meniuri si fereastra l-ar incurca pe om (coordonatorul,
	05.12 seara). Modulul se ia numai daca e deja incarcat: fara el nu poate fi nicio sesiune."""
	import sys
	A = sys.modules.get("Components.HdsAsistenta")
	if A is None:
		return False
	try:
		ses = A.sesiune()
		return bool(ses is not None and ses.activa())
	except Exception:
		return False


def _inStandby():
	try:
		from Screens import Standby
		return bool(Standby.inStandby)
	except Exception:
		return False


def scurtaturi(cheiVizitate, idx=None):
	"""Raspunsurile la problemele dese care tin de meniurile vizitate (tinta lor sta sub unul din ele): [intrare]."""
	if idx is None:
		try:
			from Components import HdsCautaSetari
			idx = HdsCautaSetari._INDEX_PREGATIT.get("index") or HdsCautaSetari._INDEX.get("index")
		except Exception:
			idx = None
	if idx is None:
		return []
	rez = []
	for i in idx.intrari:
		if i.fel != "raspuns":
			continue
		t = (i.date or {}).get("tinta")
		if t is None:
			continue
		# fara meniul principal (parintele tuturor) si fara chei goale: altfel s-ar potrivi orice raspuns
		chei = set(_cheieNod(p) for p in t.parinti[1:])
		if t.fel == "grup":
			chei.add(_cheieNod(t.nod))
		chei.discard("")
		if chei & cheiVizitate:
			rez.append(i)
			if len(rez) >= MAX_SCURTATURI:
				break
	return rez


def deschide(sesiune, meniu, vizitate=()):
	from Screens.MessageBox import MessageBox
	vizitate = (set(vizitate) | set(k for _t, k in list(STARE.vizite)) | {_cheie(meniu)}) - {""}
	alegeri = [(_("Da, caut"), "caut")]
	for i in scurtaturi(vizitate):
		alegeri.append((i.titlu, i))
	alegeri.append((_("Nu acum"), "nu"))
	alegeri.append((_("Nu mai arăta"), "niciodata"))

	def ales(ce=None):
		if ce == "liniste":
			return                  # timpul s-a scurs fara raspuns: nu e un refuz, fereastra revine dupa pauza
		if ce is None or ce is False:
			ce = "nu"               # EXIT
		STARE.raspuns(ce if isinstance(ce, str) else "da")
		if ce == "caut":
			try:
				meniu.cautaSetari()
			except Exception as e:
				_jurnal("cautarea: %s" % e)
		elif ce == "niciodata":
			s = _setare()
			if s is not None:
				s.value = False
				s.save()
				try:
					from Components.config import configfile
					configfile.save()
				except Exception:
					pass
		elif not isinstance(ce, str):
			try:
				from Components import HdsCautaSetari
				HdsCautaSetari.deschide(sesiune, ce)
			except Exception as e:
				_jurnal("scurtatura: %s" % e)

	return sesiune.openWithCallback(ales, MessageBox,
		_("Cauți ceva? Scrie ce cauți și te duc acolo. Poți scrie și problema, de exemplu „nu am sunet”."),
		MessageBox.TYPE_YESNO, list=alegeri, timeout=20, timeout_default="liniste", titlu=_("Cauți ceva?"))
