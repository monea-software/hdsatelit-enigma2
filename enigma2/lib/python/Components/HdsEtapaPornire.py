# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsEtapaPornire.py (VDU1412A, 14.12.2026; Eduard 20:32: „sa dureze mai mult pornirea ca sa incarce si sa pregateasca
# totul inainte de a aparea enigma2, sa nu mai fie incetiniri, chiar daca se adauga inca 1 minut; sa fie inca o etapa in
# care scrie: enigma a fost incarcata, dar acum optimizam pornirea”).
#
# Din 297dafced, 75fa11ced si 37bf9a230 (10.12) meniul principal (cu rezumatul afisajului mic si indexul temei) si a doua
# bara (SecondInfoBar) se pregateau in felii pe firul interfetei DUPA aparitia ei: pe Zgemma H8.2H Plus o felie a barei a
# doua a tinut firul 10,3 s, iar MENU in primele ~2 minute deschidea cadrul gol _HdsMeniuInPregatire (PRZ1412B, 14.12).
# Acum, la prima pornire a InfoBar-ului, totul se face INAINTE ca interfata sa fie aratata: InfoBar.onLayoutFinish
# (ruleaza in applySkin, inaintea execBegin/show) cheama ruleaza(), care termina pe loc ambele pregatiri. Cat tine etapa,
# bara de pornire (Components/HdsBaraPornire.py, ajutorul care deseneaza singur in /dev/fb0) ramane pe ecran cu pasul
# „optimizare” („Enigma2 s-a încărcat, pregătim interfața”) si inainteaza pe pasii HdsEtapa:*; abia la capat ajutorul
# pleaca si OSD-ul se goleste (ca inainte de runNextScreen), apoi apare interfata, fara nicio felie de pregatire.
#
# Cererea o face numai mytest.py, cand primul ecran e InfoBar (fara asistent, mod sigur sau paza de model). Pe alte cai
# (ecranul InfoBar deschis dupa asistent, MoviePlayer, o tema externa) etapa nu ruleaza si raman feliile de rezerva,
# cu terminarea pe tasta (VDU1412A 18:25). Paznicul (HdsPaznic.ocupat) stie ca firul principal lucreaza; hds-rezerva
# numara oricum timpul de procesor al lui enigma2 ca progres (RPC1312A), deci etapa nu da E305.
#
# Nu arunca: orice eroare lasa etapa la jumatate (feliile termina restul) si bara de pornire tot pleaca.
#
# VDU1412A 15.12 (nota coordonatorului 00:08): primul pas pune radacina listei de canale (ChannelSelection.hdsPregatesteLista,
# PRF0212C, pana acum la 300 s dupa pornire): pe Viper lista deschisa la 4-7 s dupa interfata dura ~1 s, pentru ca prima
# deschidere punea modul si umplea lista („lista fara mod sau fara radacina”). Timerul de 300 s ramane rezerva (nu face
# nimic daca lista are deja modul). Ruleaza inaintea lui startupService (onShown): la „ultimul canal” radacina ramane,
# la celelalte alegeri lantul de pornire isi pune singur modul si locul, ca pana acum.
# Nota 00:40 (receptoare cu un nucleu si NAND lent): dupa PLAFON_S secunde pasii ramasi nu se mai fac in etapa;
# interfata apare cu ce e gata, iar restul il fac feliile de rezerva (meniul, a doua bara) si timerul listei.
# VDU1412A 15.12 03:55: pasul „sigle” citeste pe loc indexul siglelor (Tools/PiconResolver.pregateste_index); il pornea
# prima lista de canale, iar publicarea lui o redesena (Viper: primul cadru ~250 ms, apoi schimbari pana la 0,6-1,1 s).

from time import monotonic

_stare = {"ceruta": False, "facuta": False, "opreste": None}
_CHEIE_PAZNIC = "etapa-pornire"
PLAFON_S = 90


def cere(opreste):
	"""mytest.py: primul ecran e InfoBar si bara de pornire e inca vie. opreste() pune bara deoparte si goleste OSD-ul;
	se cheama o singura data, la capatul etapei (sau de mytest, daca etapa nu a rulat)."""
	_stare["ceruta"] = True
	_stare["opreste"] = opreste


def ceruta():
	return _stare["ceruta"] and not _stare["facuta"]


def _profil(ident):
	try:
		from Tools.Profile import profile
		profile(ident)
	except Exception:
		pass


def ruleaza(infobar):
	"""Din InfoBar.onLayoutFinish (inaintea aratarii). Fara cerere nu face nimic."""
	if not ceruta():
		return False
	_stare["facuta"] = True
	inceput = _stare["inceput"] = monotonic()
	rezultate = []
	try:
		try:
			from Components import HdsPaznic
			HdsPaznic.ocupat(_CHEIE_PAZNIC, "pregatirea interfetei inaintea aratarii", 600)
		except Exception:
			HdsPaznic = None
		pasi = (
			("lista", "HdsEtapa:lista", getattr(infobar, "hdsEtapaLista", None)),
			("sigle", "HdsEtapa:sigle", _sigle),
			("meniu", "HdsEtapa:meniu", getattr(infobar, "hdsEtapaMeniu", None)),
			("bara_a_doua", "HdsEtapa:bara", getattr(infobar, "hdsEtapaSeconda", None)),
			("extensii", "HdsEtapa:extensii", _extensiiGata),
		)
		for nume, ident, functie in pasi:
			if monotonic() - inceput > PLAFON_S:
				# restul dupa interfata, pe felii (meniul, a doua bara) si pe timerul listei; ceasurile lor raman pornite
				rezultate.append("%s=sarit_plafon" % nume)
				continue
			_profil(ident)
			t = monotonic()
			try:
				ok = bool(functie()) if functie is not None else None
			except Exception as eroare:
				ok = type(eroare).__name__
			rezultate.append("%s=%s/%.0fms" % (nume, ok, (monotonic() - t) * 1000))
		_profil("HdsEtapa:gata")
	finally:
		try:
			if HdsPaznic is not None:
				HdsPaznic.liber(_CHEIE_PAZNIC)
		except Exception:
			pass
		print("[HdsEtapa] pregatirea inaintea interfetei: %s total_ms=%.0f" % (" ".join(rezultate), (monotonic() - inceput) * 1000))
		opresteBara()
	return True


# PLG1512A (15.12.2026, Eduard 11:29: lista de pluginuri in minute): pe Zgemma H8.2H Plus prima deschidere a Extensiilor
# dupa pornire astepta ~27 s prima citire a catalogului (cu ea: 15,3 s -> 2,3 s la 10 s dupa interfata). Ultimul pas al
# etapei porneste citirea pe un fir (Components/HdsExtensiiLucru.pregatesteCatalogul) si o asteapta cel mult
# TERMEN_EXTENSII_S, niciodata peste PLAFON_S de la inceputul etapei; ce nu e gata atunci se termina pe fir si se tine
# minte cand e gata. Dupa ceilalti pasi, nu in paralel cu ei: pe .133 pornita la inceput nu castiga nimic (etapa 36,7 s,
# ca 20,9 s + 17,6 s) si lungea lista (1,5 -> 5,8 s) si a doua bara (12,7 -> 19,6 s), cu riscul ca pe un receptor mai
# incet meniul sau bara sa treaca de PLAFON_S si sa ramana pe felii dupa interfata.
TERMEN_EXTENSII_S = 30


def _extensiiGata():
	from Components import HdsExtensiiLucru
	HdsExtensiiLucru.pregatesteCatalogul()
	ramas = PLAFON_S - (monotonic() - _stare.get("inceput", monotonic()))
	return HdsExtensiiLucru.asteaptaCatalogul(max(0.0, min(TERMEN_EXTENSII_S, ramas)))


def _sigle():
	from Tools.PiconResolver import pregateste_index, sigle_pornite
	if not sigle_pornite():
		return None
	gata = pregateste_index("picon")
	if not gata:
		try:
			from Tools import PiconResolver as P
			print("[HdsEtapa] sigle: indexul lipseste (generatia %s, dosare %r, fir %r)" % (P.generatie_sigle(),
				P._dosare.get("picon"), P._fire_index.get("picon")))
		except Exception as eroare:
			print("[HdsEtapa] sigle: %s" % type(eroare).__name__)
	return gata


def opresteBara():
	"""Bara de pornire pleaca o singura data (de aici sau din mytest.py, dupa runNextScreen)."""
	opreste, _stare["opreste"] = _stare["opreste"], None
	if opreste is not None:
		try:
			opreste()
		except Exception as eroare:
			print("[HdsEtapa] oprirea barei de pornire: %s" % type(eroare).__name__)
