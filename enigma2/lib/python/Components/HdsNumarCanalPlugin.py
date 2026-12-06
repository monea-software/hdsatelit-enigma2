# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
# HDSatelit 0.8.0 (LCN0412A, AS422/AS254, Vu+ Duo2): numarul canalului asa cum il numara pluginurile vechi (LCD4linux
# getNumber), din memorie.
#
# Pluginurile de afisaj (LCD4linux 5.0.43, plugin.py getNumber) afla numarul canalului numarand, la FIECARE apel, toate
# serviciile din toate buchetele listei (getBouquetList), cu getNext/valid/flags/== pe fiecare, pana dau de el; cand lista
# deschisa nu e un buchet din lista buchetelor (Toate, sateliti, furnizori) sau canalul nu e acolo, le numara pe toate si dau
# None. Cu 224 de buchete si 13.402 servicii, firul interfetei statea 3-39 s la fiecare schimbare de canal (AS422, 04.12).
#
# numarCaInBuchete(ref) da ACELASI rezultat ca acea numaratoare (aceeasi ordine a buchetelor, aceeasi masca isMarker |
# isDirectory, deci fara semnele numerotate si fara alternative_number_mode, numarul cumulat peste buchete, None unde ea da
# None), dar dintr-un index facut o data: pentru fiecare buchet o singura lista din C++ (getContent "CS": cheia de egalitate
# toCompareString = type + data + path, ca eServiceReference::operator==, si textul cu flags), nu cinci apeluri pe fiecare
# canal. Indexul se reface numai cand s-a schimbat ceva de care depinde numaratoarea:
#   - versiunea buchetelor (Screens/ChannelSelection.hds_stare_numerotare_la_zi.versiune: reloadBouquets, apelurile de
#     buchete ale pluginurilor, lista editabila addService/removeService/moveService), aceeasi ca la numerele listei;
#   - radacina buchetelor (TV <-> Radio), setarea multibouquet sau alta lista de canale;
#   - fisierele buchetelor (marimea si ora scrierii, privite cel mult o data la PAUZA_FISIERE secunde): scanarea si Fast Scan
#     din C++ schimba buchetele fara versiune, dar le scriu pe disc (eBouquet::flushChanges).
# Pluginurile isi pastreaza functia lor: adaptarea lor (Components/HdsAdaptariPluginuri.py) o inlocuieste cu aceasta; unde
# indexul nu se poate face (alta lista decat ChannelSelection, referinta fara toCompareString), se cheama functia lor.

import os
import time
import weakref

MASCA = 64 | 1          # eServiceReference.isMarker | eServiceReference.isDirectory, ca in pluginuri
PAUZA_FISIERE = 2.0     # secunde intre doua priviri ale fisierelor buchetelor (un stat pe fisier; zap-urile repezi nu le refac)
_index = None           # indexul de acum (dict) sau None


def _dosarConfig():
	try:
		from Tools.Directories import resolveFilename, SCOPE_CONFIG
		return resolveFilename(SCOPE_CONFIG)
	except Exception:
		return "/etc/enigma2/"


def _fisierBuchet(cale):
	"""Fisierul unui buchet din calea lui (FROM BOUQUET "userbouquet.x.tv" ORDER BY bouquet), sau None."""
	try:
		i = cale.index('FROM BOUQUET "') + len('FROM BOUQUET "')
		j = cale.index('"', i)
	except (ValueError, AttributeError):
		return None
	nume = cale[i:j]
	return nume if nume and "/" not in nume else None


def _semnatura(fisiere):
	"""(marime, ora scrierii) pentru fiecare fisier; None pentru cele care lipsesc. Fara citirea fisierelor."""
	semn = []
	for f in fisiere:
		try:
			st = os.stat(f)
			semn.append((st.st_size, st.st_mtime_ns))
		except OSError:
			semn.append(None)
	return tuple(semn)


def _versiuneBuchete():
	from Screens.ChannelSelection import hds_stare_numerotare_la_zi
	return getattr(hds_stare_numerotare_la_zi, "versiune", 0)


def _continut(lista):
	"""[(cheia de egalitate, flags), ...] in ordinea lui getNext, oprita la prima referinta invalida (ca bucla pluginului).
	O singura lista din C++; numai daca lista nu o are, getNext pe fiecare."""
	try:
		texte = lista.getContent("CS", False)
	except Exception:
		texte = None
	rez = []
	if texte is not None:
		for c, s in texte:
			if c.startswith("-1:"):         # idInvalid: getNext ar fi dat sfarsitul listei aici
				break
			rez.append((c, int(s.split(":", 2)[1])))
		return rez
	while True:
		r = lista.getNext()
		if not r.valid():
			break
		rez.append((r.toCompareString(), r.flags))
	return rez


def _construieste(servicelist, cheie, fisierRadacina):
	from enigma import eServiceCenter, eServiceReference
	inceput = time.monotonic()
	directory = eServiceReference.isDirectory
	pe_buchet = {}          # cheia buchetului -> [ {cheia canalului: numar}, ... ] (un dictionar pentru fiecare aparitie)
	global_ = {}            # cheia canalului -> numarul primei aparitii, peste toate buchetele
	dosar = _dosarConfig()
	fisiere = [os.path.join(dosar, fisierRadacina)] if fisierRadacina else []
	bouquets = servicelist.getBouquetList()
	numar = 0
	servicii = 0
	if bouquets:
		serviceHandler = eServiceCenter.getInstance()
		for name, bouquet in bouquets:
			if not bouquet.valid():
				break
			if not (bouquet.flags & directory):
				continue
			f = _fisierBuchet(bouquet.getPath())
			if f:
				fisiere.append(os.path.join(dosar, f))
			lista = serviceHandler.list(bouquet)
			if lista is None:
				continue
			numere = {}
			for c, flags in _continut(lista):
				if not (flags & MASCA):
					numar += 1
				if c not in numere:
					numere[c] = numar
				if c not in global_:
					global_[c] = numar
				servicii += 1
			pe_buchet.setdefault(bouquet.toCompareString(), []).append(numere)
	index = {"cheie": cheie, "lista": _slab(servicelist), "are": bool(bouquets), "pe_buchet": pe_buchet,
		"global": global_, "fisiere": fisiere, "semn": _semnatura(fisiere), "privit": time.monotonic()}
	print("[HdsNumarCanalPlugin] indexul numerelor: %d buchete, %d servicii, %d ms" % (len(pe_buchet), servicii,
		int((time.monotonic() - inceput) * 1000)))
	return index


def _slab(obiect):
	"""Referinta slaba la lista de canale (indexul n-o tine in viata); obiectul insusi unde nu se poate."""
	try:
		return weakref.ref(obiect)
	except TypeError:
		return lambda: obiect


def _cheie(servicelist):
	"""Ce determina lista buchetelor: radacina ei, setarea multibouquet, versiunea buchetelor (lista de canale insasi se
	compara separat, prin referinta, nu prin id: un obiect nou poate lua adresa unuia sters)."""
	from Components.config import config
	radacina = servicelist.bouquet_root
	return (radacina.toString(), bool(config.usage.multibouquet.value), _versiuneBuchete()), \
		_fisierBuchet(radacina.getPath())


def _laZi(index, servicelist, cheie):
	"""Indexul se poate folosi: aceeasi lista de canale, aceeasi cheie, iar fisierele buchetelor (privite cel mult o data la
	PAUZA_FISIERE secunde) neschimbate."""
	if index is None or index["cheie"] != cheie or index["lista"]() is not servicelist:
		return False
	acum = time.monotonic()
	if acum - index["privit"] >= PAUZA_FISIERE:
		if _semnatura(index["fisiere"]) != index["semn"]:
			return False
		index["privit"] = acum
	return True


def numarCaInBuchete(actservice, original=None):
	"""Numarul canalului actservice (eServiceReference) cu numaratoarea pluginurilor vechi (LCD4linux getNumber), din index.
	Unde indexul nu se poate folosi, rezultatul functiei original(actservice) (None daca nu e data)."""
	global _index
	try:
		from Screens.InfoBar import InfoBar
		Servicelist = None
		if InfoBar and InfoBar.instance and InfoBar.instance.servicelist:
			Servicelist = InfoBar.instance.servicelist
		if Servicelist is None:
			return None         # pluginul: fara lista nu are buchete, deci None
		cheie_serviciu = actservice.toCompareString()
		cheie, fisierRadacina = _cheie(Servicelist)
		index = _index
		if not _laZi(index, Servicelist, cheie):
			index = _index = _construieste(Servicelist, cheie, fisierRadacina)
		if not index["are"]:
			return None
		actbouquet = Servicelist.getRoot()
		if actbouquet:
			for numere in index["pe_buchet"].get(actbouquet.toCompareString(), ()):
				n = numere.get(cheie_serviciu)
				if n is not None:
					return n
			return None
		return index["global"].get(cheie_serviciu)
	except Exception as e:
		print("[HdsNumarCanalPlugin] numaratoarea pluginului: %r" % (e,))
	return original(actservice) if original is not None else None


def uita():
	"""Indexul se reface la urmatorul apel (probe, schimbari pe care nu le vede semnatura)."""
	global _index
	_index = None
